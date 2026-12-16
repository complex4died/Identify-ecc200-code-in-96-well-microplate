<script setup>
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { Check, ImageUp } from 'lucide-vue-next'
import ReviewModal from './ReviewModal.vue'
import Evidence from './Evidence.vue'
import PhotoPreview from './PhotoPreview.vue'
import { clues, comparePhotos, withSupplement } from './review.js'

const props=defineProps({photo:Object,mapping:Object})
const emit=defineEmits(['apply','close'])
const picker=ref(), file=shallowRef(), result=shallowRef(), error=ref(''), checked=ref(false)
const extra=computed(()=>result.value?.supplement)
const changes=computed(()=>result.value?.wells.filter(w=>w.recheck || (!w.id && !w.empty &&
  (w.extra.original || clues(w.extra).some(id=>!clues(w).includes(id)) ||
    w.extra.hint==='possible_label' && w.hint!=='possible_label'))) || [])
function release() {
  if(extra.value) URL.revokeObjectURL(extra.value.preview)
  result.value=null
}
onBeforeUnmount(release)
function compare(raw) {
  file.value=null
  release()
  error.value=''
  checked.value=false
  try {
    result.value=withSupplement(props.photo,comparePhotos(props.photo,raw))
  } catch(e) {
    URL.revokeObjectURL(raw.preview)
    error.value=e.message+' 原结果未变。'
  }
}
function apply() {
  if(!checked.value || !extra.value || !changes.value.length) return
  const next=result.value
  result.value=null
  emit('apply',next)
}
</script>
<template>
  <PhotoPreview v-if="file" :file="file" supplement @ready="compare" @close="file=null"/>
  <ReviewModal v-else title="补拍识别" @close="emit('close')">
    <p>请选同一块孔板的另一张整板照片，保证样本没有移动。以原图 {{photo.filename}} 的孔位为准，未确认的分配会保留在草稿中。</p>
    <p v-if="photo.supplement">当前补拍为 {{photo.supplement.filename}}。确认后将替换补拍线索，已保存的编号保留。</p>
    <input ref="picker" type="file" hidden accept="image/*"
      @change="file=$event.target.files[0];$event.target.value=''">
    <button class="outline upload-extra" @click="picker.click()">
      <ImageUp/>{{extra?'另选一张':'选择补拍照片'}}
    </button>
    <p v-if="error" role="alert" class="warning">{{error}}</p>
    <template v-if="extra">
      <div class="report" role="status">
        <strong>{{extra.filename}} · {{extra.flipped?'旋转 180° 后对齐':'与原图同向'}}</strong>
        <span>{{extra.matches}} 个共同管码位置吻合 · {{changes.length}} 个孔需核对</span>
      </div>
      <p v-if="!changes.length">没有可补充的线索。请尝试其他照片。</p>
      <div v-else class="compare">
        <section v-for="w in changes" :key="w.name">
          <h3>{{w.name}} <small v-if="w.recheck" class="warning">{{w.recheck}}</small></h3>
          <Evidence :photo="result" :well="w" :mapping="mapping" disabled/>
          <p v-if="w.recheck">当前记录为 {{w.empty?'空孔':w.id}}</p>
        </section>
      </div>
      <label v-if="changes.length"><input type="checkbox" v-model="checked">我已核对是同一块板，方向和孔位对应正确。仅加入复核线索，逐孔确认后再采用编号。</label>
    </template>
    <template #actions>
      <button class="outline" @click="emit('close')">取消</button>
      <button class="primary" :disabled="!checked || !changes.length" @click="apply"><Check/>加入复核</button>
    </template>
  </ReviewModal>
</template>
<style scoped>
p,label {color:#536579;line-height:1.6;margin:6px 0 12px}
.warning{color:#a23b25}
.report{background:#effaf6;color:var(--dark);padding:14px;display:flex;gap:8px;justify-content:space-between;flex-wrap:wrap;border-radius:8px;margin:16px 0}
.compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
section{border:1px solid var(--line);border-radius:10px;padding:14px}
h3{display:flex;align-items:center;gap:10px;margin:0 0 12px;font-size:20px}
small{font-size:13px}
label{display:flex;align-items:center;gap:8px;margin:16px 0 0;cursor:pointer}
input{flex:none;accent-color:var(--accent);width:16px;height:16px}
@media(max-width:600px){.compare{grid-template-columns:1fr}.compare :deep(.crop){max-width:112px}}
</style>
