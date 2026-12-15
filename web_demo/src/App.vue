<script setup>
import { ref, computed, shallowRef, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { CloudUpload, CircleHelp, Check, FileDown, RefreshCw, TriangleAlert, X, ImageUp, FileSpreadsheet } from 'lucide-vue-next'
import PhotoViewer from './PhotoViewer.vue'
import PlateGrid from './PlateGrid.vue'
import WellReview from './WellReview.vue'
import ReviewDialog from './ReviewDialog.vue'
import { readPlate, readSampleInfo, classify } from './plate'

const photo=shallowRef(null), index=ref(0), busy=ref(false), error=ref(''), dialog=ref('')
const picker=ref(), editor=ref(), dragging=ref(false), confirmed=ref(false), downloaded=ref(false)
const csvPicker=ref(), mapping=shallowRef(null), view=ref('ecc200')
const wells=computed(()=>classify(photo.value?.wells || [],mapping.value))
const pending=computed(()=>wells.value.map((w,i)=>({...w,index:i})).filter(w=>w.pending))
const dirty=computed(()=>editor.value?.editing || (!downloaded.value && photo.value &&
  (!photo.value.example || confirmed.value || photo.value.wells.some(w=>w.empty || w.id!==w.original))))
function allowClear() {
  return !dirty.value || window.confirm('当前结果还没有下载。确定放弃这次任务吗？')
}
function noDraft() {
  if(!editor.value?.editing) return true
  error.value='请先保存或取消正在编辑的管码。'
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
async function load(file=null,csv=null) {
  const tableOnly=!file && !!csv
  if(busy.value || dialog.value) return
  if(tableOnly ? !noDraft() : !allowClear()) return
  busy.value=true
  error.value=''
  try {
    // A table chosen before the first real photo can also preview the example.
    // Replacing a real plate starts a new task and never reuses its table.
    const preselected=!photo.value || photo.value.example
    const table=csv ? await readSampleInfo(csv) : (preselected ? mapping.value : null)
    if(tableOnly) {
      setMapping(table)
    } else {
      const result=await readPlate(file)
      revoke()
      photo.value=result
      setMapping(table)
      index.value=file ? (pending.value[0]?.index ?? 0) : 0
    }
  } catch(e) {
    error.value=(e instanceof TypeError || e instanceof SyntaxError ? '无法连接识别服务，请确认 MatrixMap 已启动并检查网络。' : e.message)
      + (tableOnly ? ' 当前结果未变。' : photo.value?' 仍显示上一张照片。':'')
  } finally { busy.value=false }
}
function files(list,tableOnly=false) {
  if(!list?.length || busy.value || dialog.value) return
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
  if(action==='empty' && w.id && !window.confirm('将 '+w.name+' 标记为空孔会清除当前编号 '+w.id+'。确定继续吗？')) return
  w.id=action==='reset'?w.original:value
  w.empty=action==='empty'
  changed()
}
function review() {
  if(noDraft()) dialog.value=confirmed.value?'downloads':'review'
}
function picked(names) {
  if(names===null){confirmed.value=true;return}
  for(const w of pending.value) {
    if(!w.id && names.includes(w.name)) Object.assign(photo.value.wells[w.index],{id:'',empty:true})
  }
  changed()
  if(pending.value.length) {
    index.value=pending.value[0].index
    dialog.value=''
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
}
function beforeClose(e){if(dirty.value){e.preventDefault();e.returnValue=true}}
function drop(e){dragging.value=false; files(e.dataTransfer.files)}
function drag(e){if(!dialog.value && !busy.value && e.dataTransfer.types.includes('Files')) dragging.value=true}
function leave(e){if(!e.relatedTarget) dragging.value=false}
onMounted(()=>{
  window.addEventListener('beforeunload',beforeClose)
  load()
})
onBeforeUnmount(()=>{window.removeEventListener('beforeunload',beforeClose);revoke()})
</script>

<template>
  <div class="shell" @dragover.prevent="drag" @dragleave="leave" @drop.prevent="drop">
    <header>
      <div class="container bar">
        <div class="brand">
          <svg viewBox="0 0 36 36" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#087d6e"/>
            <g fill="#fff"><circle v-for="n in 9" :key="n" :cx="10+8*((n-1)%3)" :cy="10+8*Math.floor((n-1)/3)" :r="n===5?3.7:2.45" :opacity="(n===3 || n===7) ? .58 : 1"/></g>
          </svg>
          MatrixMap
        </div>
        <h1>96 孔板识别与复核</h1>
        <div class="actions">
          <button class="help" aria-label="操作说明" :disabled="busy" @click="dialog='help'"><CircleHelp/><span>操作说明</span></button>
          <input type="file" ref="picker" hidden multiple accept=".heic,.heif,.jpg,.jpeg,.png,.bmp,.tiff,.tif,.csv" @change="files($event.target.files);$event.target.value=''">
          <button class="outline upload" @click="picker.click()" :disabled="busy" title="可同时选择一张照片和一份 CSV 样本表"><CloudUpload/>上传照片</button>
          <input type="file" ref="csvPicker" hidden accept=".csv" @change="files($event.target.files,true);$event.target.value=''">
          <div class="attach" :class="{linked:mapping}">
            <button :disabled="busy" class="attach-file" @click="csvPicker.click()"
              :aria-label="mapping?'替换样本表':'导入样本表（可选）'" :title="mapping?mapping.name+' · 点击替换':'导入 sample_info.csv（可选）'">
              <FileSpreadsheet/><span v-if="mapping">{{mapping.name}}</span><span v-else>样本表<small>（可选）</small></span>
            </button>
            <button v-if="mapping" class="remove" title="移除样本表" aria-label="移除样本表" :disabled="busy" @click="removeMapping"><X/></button>
          </div>
          <button v-if="photo && confirmed" class="primary" @click="review" :disabled="busy"><FileDown/>下载结果</button>
          <button v-else class="primary" @click="review" :disabled="busy||!photo"><Check/>确认结果</button>
        </div>
      </div>
    </header>
    <main class="container">
      <div v-if="error" class="alert" role="alert"><TriangleAlert/>{{error}}<button aria-label="关闭提示" @click="error=''"><X/></button></div>
      <div v-if="!photo && busy" class="loading" role="status"><div>正在读取示例照片并识别孔位…</div></div>
      <template v-if="photo">
        <div :inert="busy">
          <div class="workbench">
            <PhotoViewer :key="photo.preview" :photo="photo" :wells="wells" :index="index" @select="select"/>
            <WellReview ref="editor" :key="photo.preview+index+wells[index].kind+wells[index].id" :photo="photo" :wells="wells" :pending="pending" :index="index" :mapping="mapping" @select="select" @review="review" @change="setWell"/>
          </div>
          <PlateGrid :key="photo.preview" v-model:view="view" :mapped="!!mapping" :wells="wells" :index="index" @select="select"/>
          <div class="note">
            <span>{{mapping?'修改管码后会重新匹配 Sample ID。点击上方样本表可替换文件。':'可同时拖入照片和 sample_info.csv，或只上传照片查看 ECC200 ID。'}}</span>
            <span>照片由 MatrixMap 服务器处理 · 样本表仅在浏览器中匹配</span>
          </div>
        </div>
      </template>
      <section class="empty-panel panel" v-else-if="!busy">
        <ImageUp/><h2>上传一张 96 孔板照片</h2>
        <p>拖入或选择照片，保持 A1 位于左上方。可同时选择一份 CSV 样本表。</p>
        <button class="primary" @click="picker.click()">选择照片</button>
        <button class="link" @click="load()">使用示例照片</button>
      </section>
    </main>
    <div class="cover" v-if="dragging || (busy && photo)" role="status">
      <div v-if="dragging"><CloudUpload/>松开导入照片、CSV 样本表或两者</div>
      <div v-else><RefreshCw class="spin"/>正在定位孔板并识别样本编号…</div>
    </div>
    <ReviewDialog v-if="dialog" v-model:view="view" :mapping="mapping" :help="dialog==='help'" :downloads="dialog==='downloads'" :photo="photo" :wells="wells" :pending="pending" @select="manual" @close="dialog=''" @confirm="picked" @download="downloaded=true" @reset="reset" @back="confirmed=false;dialog=''"/>
  </div>
</template>
