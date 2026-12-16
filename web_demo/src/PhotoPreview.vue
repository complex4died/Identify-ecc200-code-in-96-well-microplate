<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { ArrowRight, FileSpreadsheet, ImageUp, RefreshCw, RotateCcw, RotateCw, TriangleAlert, X } from 'lucide-vue-next'
import ReviewModal from './ReviewModal.vue'
import GridAlignment from './GridAlignment.vue'
import { requestPhoto, readPlate, readSampleInfo } from './plate.js'

const props=defineProps({file:File,table:Object,supplement:Boolean,resume:Object})
const emit=defineEmits(['ready','close'])
const file=shallowRef(props.file), picker=ref(), image=shallowRef()
// Apply preview changes only after successful recognition. Cancel keeps the current task intact.
const table=shallowRef(props.table), sheetPicker=ref(), readingSheet=ref(false)
async function chooseSheet(csv) {
  if(!csv || readingSheet.value || busy.value) return
  readingSheet.value=true
  error.value=''
  try {
    table.value=await readSampleInfo(csv)
  } catch(e) {
    error.value=e.message+(table.value?' 仍使用原样本表。':'')
  } finally { readingSheet.value=false }
}
const rotation=ref(0), busy=ref(false), error=ref('')
const alignment=shallowRef(null), grid=ref()
const fileSize=computed(()=>file.value.size<1024**2 ? Math.ceil(file.value.size/1024)+' KB' :
  (file.value.size/1024**2).toFixed(2)+' MB')
const format=ref('')
const controller=new AbortController()
const {signal}=controller
const size=computed(()=>{
  const {width,height}=image.value
  return rotation.value%180 ? {w:height,h:width} : {w:width,h:height}
})
function turn(delta) {
  rotation.value=(rotation.value+delta+360)%360
  error.value=''
}
function back() {
  alignment.value=null
  error.value=''
}
async function preview(selected) {
  if(!selected || busy.value) return
  back()
  file.value=selected
  image.value=null
  format.value=''
  rotation.value=0
  await run(false)
}
async function run(recognize,assist=false) {
  if(busy.value || readingSheet.value || (recognize && !image.value)) return
  if(alignment.value && !grid.value?.ready) return
  busy.value=true
  error.value=''
  try {
    if(!recognize) {
      image.value=await requestPhoto('preview',file.value,signal)
      format.value=image.value.format
      return
    }
    if(assist) {
      alignment.value=await requestPhoto('recognize?assist=1&rotation='+rotation.value,file.value,signal)
      return
    }
    const corners=grid.value?.points
    const result=await readPlate(file.value,rotation.value,signal,corners)
    if(corners && !props.supplement) {
      result.calibration={file:file.value,image:image.value,rotation:rotation.value,
        alignment:{hits:alignment.value.hits,corners}}
    }
    if(signal.aborted) URL.revokeObjectURL(result.preview)
    else emit('ready',result,table.value)
  } catch(e) {
    if(!signal.aborted && e.alignment && !alignment.value) {
      alignment.value=e.alignment
      return
    }
    if(!image.value) format.value=e.format || ''
    if(!signal.aborted) error.value=e instanceof TypeError || e instanceof SyntaxError ?
      '未能连接识别服务，请检查网络后重试。' : e.message
  } finally { busy.value=false }
}
onMounted(()=>{
  if(!props.resume) return preview(props.file)
  image.value=props.resume.image
  format.value=image.value.format
  rotation.value=props.resume.rotation
  alignment.value=props.resume.alignment
})
onBeforeUnmount(()=>controller.abort())
</script>

<template>
  <ReviewModal class="photo-preview" :class="{aligning:alignment}" :title="alignment?'辅助定位':supplement?'补拍照片预览':'照片预览'" @close="emit('close')">
    <div class="meta" v-show="!alignment">
      <div class="info">
        <span :title="file.name">{{file.name}}</span>
        <div class="specs">
          <span v-if="format">{{format==='WEBP'?'WebP':format}}{{image?.primaryOnly?' 主图':''}}</span>
          <span v-if="image">{{size.w}} × {{size.h}}</span>
          <span>{{fileSize}}</span>
          <span v-if="image?.fallback">备用解码</span>
        </div>
      </div>
      <button class="link" :disabled="busy || readingSheet" @click="picker.click()"><ImageUp/>换一张</button>
      <input ref="picker" type="file" hidden accept="image/*" @change="preview($event.target.files[0]);$event.target.value=''">
    </div>
    <GridAlignment v-if="alignment" ref="grid" :size="size" :image="image" :rotation="rotation" :alignment="alignment" :busy="busy"/>
    <div v-else-if="image" class="orientation">
      <div class="frame">
        <svg role="img" aria-label="待识别的整板照片" :viewBox="[-size.w/2,-size.h/2,size.w,size.h].join(' ')">
          <image :href="image.preview" :width="image.width" :height="image.height"
            :x="-image.width/2" :y="-image.height/2" :transform="'rotate('+rotation+')'"/>
        </svg>
      </div>
      <div class="toolbar">
        <button class="outline" :disabled="busy" @click="turn(-90)"><RotateCcw/>左转 90°</button>
        <button class="outline" :disabled="busy" @click="turn(90)"><RotateCw/>右转 90°</button>
        <button class="link" :disabled="busy || !rotation" @click="turn(-rotation)">还原</button>
      </div>
      <div class="hint" role="status">
        <div class="direction" aria-hidden="true"><b>A1</b><ArrowRight/>A12</div>
        <span><strong v-if="size.h>size.w">当前是竖图。</strong>请让 12 列横向排列，{{supplement?'方向尽量与主图一致。':'A1 位于左上角。'}}</span>
      </div>
      <div v-if="!supplement" class="sheet">
        <input ref="sheetPicker" hidden type="file" accept=".csv" @change="chooseSheet($event.target.files[0]);$event.target.value=''">
        <button class="link" :title="table?.name" :disabled="busy || readingSheet" @click="sheetPicker.click()">
          <FileSpreadsheet/><span>{{readingSheet?'读取中…':table?.name || '导入样本表（可选）'}}</span>
        </button>
        <template v-if="table">
          <span>{{table.byCode.size}} 条记录</span>
          <button aria-label="移除样本表" :disabled="busy || readingSheet" @click="table=null;error=''"><X/></button>
        </template>
      </div>
    </div>
    <div v-else-if="busy" class="waiting" role="status"><RefreshCw class="spin"/>正在读取照片并生成预览…</div>
    <div v-if="error" class="alert" role="alert"><TriangleAlert/>{{error}}</div>
    <template #actions>
      <button v-if="alignment" class="outline" :disabled="busy" @click="back">返回预览</button>
      <button v-else class="outline" @click="emit('close')">取消</button>
      <button v-if="image && !alignment" class="link" :disabled="busy || readingSheet" @click="run(true,true)">辅助定位</button>
      <button class="primary" :disabled="busy || readingSheet || (!!alignment && !grid?.ready)" @click="run(!!image)">
        <RefreshCw v-if="busy" class="spin"/>{{busy?(image?'正在识别…':'读取中…'):alignment?'确认网格并识别':image?'开始识别':'重试预览'}}
      </button>
    </template>
  </ReviewModal>
</template>

<style scoped>
.aligning :deep(footer) {margin-top:12px;z-index:1}
.aligning :deep(.top) {padding-top:12px}
.aligning :deep(footer) button {min-height:40px}
@media(max-width:360px) {
  .photo-preview :deep(footer) {gap:4px}
  .photo-preview :deep(footer) button {padding-inline:6px}
}
.meta,.sheet,.toolbar,.hint,.direction,.waiting {display:flex;align-items:center;gap:10px}
.meta,.sheet {color:var(--secondary);font-size:13px;margin:0 0 12px}
.info {min-width:0}
.info>span {display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;color:var(--text);font-weight:550}
.specs {display:flex;align-items:center;flex-wrap:wrap;gap:4px 0;margin-top:4px;font-variant-numeric:tabular-nums}
.specs span {white-space:nowrap}
.specs span+span::before {content:'·';margin:0 6px}
.meta button {flex:none;margin-left:auto;min-height:32px}
.sheet {gap:6px;color:var(--dark);margin:8px 0 0;justify-content:center}
.sheet button {min-height:34px;min-width:32px}
.sheet button span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.sheet>span {flex:none}
.photo-preview:not(.aligning) :deep(footer) {margin-top:8px}
.sheet svg {width:15px}
.frame {background:#18232e;border-radius:10px;overflow:hidden}
.frame svg {width:100%;height:clamp(180px,46dvh,460px);stroke:none}
.toolbar {justify-content:center;margin:15px 0}
.toolbar button {min-height:42px}
.toolbar .link {min-width:45px}
.hint {line-height:1.6;color:#42556a;justify-content:center}
.hint strong {color:#99520b;font-weight:600}
.direction {flex:none;background:#e8f6f2;padding:4px 9px;border-radius:6px;color:var(--dark);font-size:13px;gap:5px}
.direction svg {width:16px}
.waiting {color:var(--dark);min-height:180px;justify-content:center}
.alert {margin:12px 0 0;line-height:1.5}
@media(max-width:600px) {
  .toolbar {gap:7px;margin:12px 0}
  .toolbar .outline {padding:0 10px;gap:5px;font-size:13px}
  .hint {font-size:13px}
  .meta,.sheet {font-size:12px;gap:7px;margin-bottom:8px}
  .frame svg {height:clamp(170px,42dvh,95vw)}
}
@media(max-width:360px) {
  .meta {display:grid;grid-template-columns:minmax(0,1fr) auto;row-gap:0}
  .info {display:contents}
  .meta button {grid-row:1;grid-column:2}
  .specs {grid-column:1/-1;margin-top:0}
}
@media(max-height:650px) and (orientation:portrait) {
  .frame svg {height:clamp(135px,calc(92dvh - 352px),42dvh)}
  .toolbar {margin-block:8px}
  .sheet {margin:4px 0 0}
}
@media(min-width:540px) and (max-height:520px) {
  .info,.specs {display:flex;align-items:center;margin-top:0}
  .info>span {margin-right:12px}
  .specs {flex:none}
  .photo-preview :deep(.top) {padding:6px 0 0}
  .photo-preview :deep(footer) {position:static;padding:8px 0;margin-top:8px}
  .meta {margin:0 0 6px}
  .frame svg {height:clamp(130px,calc(92dvh - 146px),320px)}
  .toolbar {margin:8px 0}
  .orientation {display:grid;grid-template-columns:1fr minmax(270px,40%);gap:0 14px}
  .sheet {grid-column:2;margin:0}
  .frame {grid-row:span 2}
  .orientation:has(.sheet) .frame {grid-row:span 3}
  .toolbar {align-self:end;gap:6px}
  .toolbar .outline {padding:0 9px;font-size:13px}
  .hint {align-self:start;flex-direction:column;gap:5px;text-align:center;font-size:13px}
}
</style>
