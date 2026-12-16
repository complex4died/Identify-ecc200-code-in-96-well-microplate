<script setup>
import { ref, computed, shallowRef, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import { CloudUpload, CircleHelp, Check, FileDown, RefreshCw, TriangleAlert, X, ArrowLeft, FileSpreadsheet, Grid3x3 } from 'lucide-vue-next'
import StartPanel from './StartPanel.vue'
import PhotoViewer from './PhotoViewer.vue'
import PlateGrid from './PlateGrid.vue'
import WellReview from './WellReview.vue'
import ReviewDialog from './ReviewDialog.vue'
import JointReview from './JointReview.vue'
import SupplementReview from './SupplementReview.vue'
import PhotoPreview from './PhotoPreview.vue'
import { readDemo, readSampleInfo, classify, canBatchEmpty, remainingSamples, resolveDraft, demoSheetUrl } from './plate'
import { assess, commitAssignments, jointWells } from './review.js'

const photo=shallowRef(null), index=ref(0), operation=ref(''), error=ref(''), dialog=ref('')
const busy=computed(()=>!!operation.value)
const demo=computed(()=>!!photo.value?.example)
// A personal sheet selected on the start page never enters the demo.
const prepared=shallowRef(null)
const picker=ref(), editor=ref(), dragging=ref(false), confirmed=ref(false), downloaded=ref(false)
const csvPicker=ref(), mapping=shallowRef(null), view=ref('ecc200'), jointEditor=ref()
const upload=shallowRef(null)
const matrix=ref(null)
const touch=window.matchMedia('(pointer: coarse)').matches
const wells=computed(()=>classify(photo.value?.wells || [],mapping.value))
const pending=computed(()=>wells.value.map((w,i)=>({...w,index:i})).filter(w=>w.pending))
const joint=computed(()=>!!mapping.value && jointWells(wells.value).length>=2)
const dirty=computed(()=>editor.value?.editing || jointEditor.value?.dirty || (!downloaded.value && photo.value &&
  (!photo.value.example || photo.value.supplement || confirmed.value || photo.value.wells.some(w=>w.empty || w.id!==w.original))))
function allowClear() {
  return !dirty.value || window.confirm('当前结果还没有下载。确定放弃这次任务吗？')
}
const draftWarning='请先保存或取消正在编辑的编号。'
watch(()=>editor.value?.editing,editing=>{
  if(!editing && error.value===draftWarning) error.value=''
})
function noDraft() {
  if(!editor.value?.editing) return true
  error.value=draftWarning
  editor.value.focus()
  return false
}
function select(i,focus=false) {
  if(!noDraft()) return
  index.value=i
  error.value=''
  if(focus) nextTick(()=>editor.value.focus())
  if (window.innerWidth<=900) document.querySelector('.detail')?.scrollIntoView({block:'nearest'})
}
function revoke() {
  if (photo.value) URL.revokeObjectURL(photo.value.preview)
  if (photo.value?.supplement) URL.revokeObjectURL(photo.value.supplement.preview)
}
function setMapping(table) {
  mapping.value=table
  view.value=table ? 'sample' : 'ecc200'
  confirmed.value=downloaded.value=false
  error.value=''
}
function removeMapping() {
  if(noDraft()) setMapping(null)
}
function closePreview() {
  upload.value=null
  dialog.value=''
}
function realign() {
  if(!noDraft()) return
  if((photo.value.supplement || confirmed.value || photo.value.wells.some(w=>w.empty || w.id!==w.original)) &&
    !window.confirm('重新识别成功后会重置当前修改、补拍和复核进度。继续调整网格吗？')) return
  const resume=photo.value.calibration
  upload.value={file:resume.file,table:mapping.value,resume}
  dialog.value='preview'
}
function usePhoto(result,table) {
  revoke()
  if(!result.example) prepared.value=null
  photo.value=result
  setMapping(table)
  index.value=result.example ? 0 : (pending.value[0]?.index ?? 0)
  closePreview()
  goToTop()
}
function goToTop() {
  nextTick(()=>{
    window.scrollTo(0,0)
    document.querySelector('main')?.focus({preventScroll:true})
  })
}
async function startDemo() {
  if(busy.value || dialog.value || photo.value) return
  operation.value='demo'
  error.value=''
  try {
    const result=await readDemo()
    usePhoto(result,result.demoTable)
  } catch {
    error.value='暂时无法加载示例，请重试或上传自己的照片。'
  } finally { operation.value='' }
}
async function load(file,csv) {
  const tableOnly=!file
  if(tableOnly ? !noDraft() : !allowClear()) return
  operation.value=csv?'table':'photo'
  error.value=''
  try {
    const table=csv ? await readSampleInfo(csv) : prepared.value
    if(tableOnly) {
      if(photo.value) setMapping(table)
      else prepared.value=table
    } else {
      upload.value={file,table}
      dialog.value='preview'
    }
  } catch(e) {
    error.value=e.message+(photo.value?' 当前结果未变。':'')
  } finally { operation.value='' }
}
function files(list,tableOnly=false) {
  if(!list?.length || busy.value || dialog.value) return
  if(demo.value) { error.value='请先退出 Demo，再导入自己的照片或样本表。';return }
  if(list.length>2) { error.value='一次可上传一张照片和一份 CSV 样本表。';return }
  const csv=[...list].filter(file=>/\.csv$/i.test(file.name))
  const photos=[...list].filter(file=>!csv.includes(file))
  if(tableOnly && !csv.length) { error.value='请选择 CSV 格式的样本表。';return }
  if(photos.length>1 || csv.length>1) { error.value='一次可上传一张照片和一份 CSV 样本表。';return }
  load(photos[0],csv[0])
}
function changed() {
  confirmed.value=downloaded.value=false
  error.value=''
  photo.value={...photo.value}
}
function setWell(action,value='') {
  const w=photo.value.wells[index.value]
  const current=wells.value[index.value]
  if(action==='manual') {
    if(!value || resolveDraft(mapping.value,wells.value,w.name,'ecc200',value).issue) return
    const inferred=mapping.value && !w.id && remainingSamples(mapping.value,wells.value).length===1
    const {source,warning}=assess(wells.value,w,value,inferred)
    if((warning || source==='排除推断') && !window.confirm(w.name+' 将使用 '+value+'。'+
      (warning ? '识别冲突。'+warning : '仅凭剩余样本无法确定孔位')+'。已核对实物或其他照片，仍要保存吗？')) return
    Object.assign(w,{source,warning})
  } else if(action==='keep') {
    if(!w.recheck || !window.confirm(w.name+' 的补拍线索与现有记录冲突。已核对实物，确认保留原记录吗？')) return
    w.warning=w.recheck
    w.recheck=''
    changed()
    return
  } else {
    if(action==='empty' && !canBatchEmpty(current)) {
      const reason=w.id ? '将清除当前编号 '+w.id : current.issue
      if(!window.confirm(w.name+' '+reason+'。请核对原图和补拍，确定将该孔标记为空孔吗？')) return
    }
    w.source=w.warning=''
  }
  w.id=action==='reset'?w.original:value
  w.empty=action==='empty'
  w.recheck=''
  changed()
}
function open(mode) {
  if(noDraft()) dialog.value=mode
}
function applyJoint(changes,checked) {
  photo.value.wells=commitAssignments(photo.value.wells,changes,checked)
  changed()
  dialog.value=''
  index.value=pending.value[0]?.index ?? wells.value.findIndex(w=>w.name===changes[0].name)
}
function applySupplement(result) {
  if(photo.value.supplement) URL.revokeObjectURL(photo.value.supplement.preview)
  photo.value=result
  changed()
  index.value=pending.value.find(w=>w.recheck || w.extra?.candidates?.length)?.index ?? pending.value[0]?.index ?? index.value
  dialog.value=joint.value && pending.value.length?'joint':''
}
function review() {
  if(confirmed.value) open('downloads')
  else open(joint.value && pending.value.length && !pending.value.some(canBatchEmpty)?'joint':'review')
}
function picked(names) {
  if(names===null){confirmed.value=true;return}
  for(const w of pending.value) {
    if(canBatchEmpty(w) && names.includes(w.name)) Object.assign(photo.value.wells[w.index],{id:'',empty:true,source:'',warning:''})
  }
  changed()
  if(pending.value.length) {
    index.value=pending.value[0].index
    dialog.value=joint.value && !pending.value.some(canBatchEmpty)?'joint':''
  }
}
function manual(i,choices){
  if(choices.length && !window.confirm('返回录入编号会取消本次勾选，是否继续？')) return
  dialog.value=''
  select(i,true)
}
function reset(){
  if(!allowClear()) return
  revoke()
  photo.value=null
  dialog.value=error.value=''
  setMapping(null)
  goToTop()
}
function beforeClose(e){if(dirty.value){e.preventDefault();e.returnValue=true}}
function drop(e){dragging.value=false; files(e.dataTransfer.files)}
function drag(e){if(!dialog.value && !busy.value && e.dataTransfer.types.includes('Files')) dragging.value=true}
function leave(e){if(!e.relatedTarget) dragging.value=false}
onMounted(()=>window.addEventListener('beforeunload',beforeClose))
onBeforeUnmount(()=>{window.removeEventListener('beforeunload',beforeClose);revoke()})
</script>

<template>
  <div class="shell" @dragover.prevent="drag" @dragleave="leave" @drop.prevent="drop">
    <header>
      <div class="container bar" :class="{welcome:!photo}">
        <div class="brand">
          <svg viewBox="0 0 36 36" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#087d6e"/>
            <g fill="#fff"><circle v-for="n in 9" :key="n" :cx="10+8*((n-1)%3)" :cy="10+8*Math.floor((n-1)/3)" :r="n===5?3.7:2.45" :opacity="(n===3 || n===7) ? .58 : 1"/></g>
          </svg>
          MatrixMap
        </div>
        <h1>96 孔板识别与复核</h1>
        <button v-if="photo" class="link jump-matrix" @click="matrix.showSelection()"><Grid3x3/>查看矩阵</button>
        <div class="actions">
          <button class="help" aria-label="操作说明" :disabled="busy" @click="dialog='help'"><CircleHelp/><span>操作说明</span></button>
          <template v-if="!demo">
            <input type="file" ref="picker" hidden :multiple="!touch" :accept="touch?'image/*':'image/*,.heic,.heif,.hif,.jpg,.jpeg,.mpo,.webp,.avif,.png,.bmp,.tiff,.tif,.csv'" @change="files($event.target.files);$event.target.value=''">
            <input type="file" ref="csvPicker" hidden accept=".csv" @change="files($event.target.files,true);$event.target.value=''">
          </template>
          <template v-if="photo">
            <button v-if="demo" class="outline upload" @click="reset"><ArrowLeft/>退出 Demo</button>
            <button v-else class="outline upload" @click="picker.click()" :disabled="busy" :title="touch?'从相册或文件中选择一张照片':'可同时选择一张照片和一份 CSV 样本表'"><CloudUpload/>上传照片</button>
            <div class="attach" :class="{linked:mapping}">
              <a v-if="demo && mapping" class="attach-file" :href="demoSheetUrl" download="sample_info.csv" title="下载示例表">
                <FileDown/><span>{{mapping.name}}</span>
              </a>
              <button v-else-if="demo" class="attach-file" @click="noDraft() && setMapping(photo.demoTable)"><FileSpreadsheet/>加载示例表</button>
              <button v-else :disabled="busy" class="attach-file" @click="csvPicker.click()"
                :aria-label="mapping?'替换样本表':'导入样本表（可选）'" :title="mapping?mapping.name+' · 点击替换':'导入 sample_info.csv（可选）'">
                <FileSpreadsheet/><span v-if="mapping">{{mapping.name}}</span><span v-else>样本表<small>（可选）</small></span>
              </button>
              <button v-if="mapping" class="remove" title="移除样本表" aria-label="移除样本表" :disabled="busy" @click="removeMapping"><X/></button>
            </div>
            <button v-if="confirmed" class="primary" @click="review" :disabled="busy"><FileDown/>下载结果</button>
            <button v-else class="primary" @click="review" :disabled="busy"><Check/>确认结果</button>
          </template>
        </div>
      </div>
    </header>
    <main class="container" :class="{start:!photo}" tabindex="-1">
      <div v-if="error" class="alert" role="alert"><TriangleAlert/>{{error}}<button aria-label="关闭提示" @click="error=''"><X/></button></div>
      <StartPanel v-if="!photo" :table="prepared" :touch="touch" :busy="busy" :loading-demo="operation==='demo'"
        @photo="picker.click()" @table="csvPicker.click()" @remove="prepared=null;error=''" @demo="startDemo"/>
      <div v-else :inert="busy">
        <div class="calibration-note" v-if="photo.calibration || photo.unassigned.length">
          <span v-if="photo.calibration">辅助定位 · 原图读到 {{photo.calibration.alignment.hits.length}} 个管码</span>
          <span v-if="photo.unassigned.length" class="outside">网格外编号未自动分配 · {{photo.unassigned.join('、')}}</span>
          <button v-if="photo.calibration" class="link" @click="realign">重新定位</button>
        </div>
        <div class="workbench">
          <PhotoViewer :key="photo.preview" :photo="photo" :wells="wells" :index="index" @select="select"/>
          <WellReview ref="editor" :key="photo.preview+index+wells[index].kind+wells[index].id" :photo="photo" :wells="wells" :pending="pending" :index="index" :mapping="mapping" :joint="joint" @select="select" @review="open('review')" @open="open" @change="setWell"/>
        </div>
        <PlateGrid ref="matrix" :key="photo.preview" v-model:view="view" :mapped="!!mapping" :wells="wells" :index="index" @select="select"/>
        <div class="note">
          <template v-if="demo">
            <span>Demo · 样本编号为虚构数据。退出后可上传自己的照片。</span>
            <span>{{mapping?'点击表名下载示例表，点 × 体验仅照片模式。':'点击「加载示例表」恢复 Sample ID 矩阵。'}}</span>
          </template>
          <template v-else>
            <span>{{mapping?'可输入任一编号，或从剩余样本中选择。核对两个编号后保存。':'仅上传照片可查看 ECC200 ID。导入样本表可切换至 Sample ID。'}}</span>
            <button class="link" @click="reset"><ArrowLeft/>返回首页</button>
          </template>
        </div>
      </div>
    </main>
    <div class="cover" v-if="dragging || (busy && photo)" role="status">
      <div v-if="dragging"><CloudUpload/>{{demo?'请先退出 Demo，再导入自己的文件':'松开导入照片、CSV 样本表或两者'}}</div>
      <div v-else><RefreshCw class="spin"/>正在读取样本表…</div>
    </div>
    <PhotoPreview v-if="dialog==='preview'" :file="upload.file" :resume="upload.resume" :table="upload.table" @ready="usePhoto" @close="closePreview"/>
    <JointReview v-else-if="dialog==='joint'" ref="jointEditor" :photo="photo" :wells="wells" :mapping="mapping" @apply="applyJoint" @supplement="applySupplement" @close="dialog=''"/>
    <SupplementReview v-else-if="dialog==='supplement'" :photo="photo" :mapping="mapping" @apply="applySupplement" @close="dialog=''"/>
    <ReviewDialog v-else-if="dialog" v-model:view="view" :mapping="mapping" :joint="joint" :help="dialog==='help'" :downloads="dialog==='downloads'" :photo="photo" :wells="wells" :pending="pending" @select="manual" @joint="open('joint')" @close="dialog=''" @confirm="picked" @download="downloaded=true" @reset="reset" @back="confirmed=false;dialog=''"/>
  </div>
</template>

<style scoped>
.calibration-note {display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;color:var(--dark);background:#e6f6f1;border-radius:10px;margin-bottom:12px;padding:8px 14px;font-size:13px;line-height:1.5}
.calibration-note button {margin-left:auto;min-height:30px}
.outside {color:#9d4612;overflow-wrap:anywhere}
</style>
