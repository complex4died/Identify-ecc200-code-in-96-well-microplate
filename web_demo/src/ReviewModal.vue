<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
defineProps({title:String})
const emit=defineEmits(['close'])
const el=ref()
onMounted(()=>el.value.showModal())
onBeforeUnmount(()=>el.value?.close())
</script>

<template>
  <dialog ref="el" aria-labelledby="review-title" @cancel.prevent="emit('close')">
    <div class="top">
      <h2 id="review-title">{{title}}</h2>
      <button aria-label="关闭" @click="emit('close')"><X/></button>
    </div>
    <slot/>
    <footer><slot name="actions"/></footer>
  </dialog>
</template>

<style scoped>
dialog {border:0;padding:0 24px;border-radius:16px;width:min(820px,95vw);max-width:95vw;max-height:92dvh;overflow:auto;color:var(--text);box-shadow:0 16px 75px #0e26322e;overflow-wrap:anywhere}
dialog::backdrop {background:rgb(12 27 43 / 46%);backdrop-filter:blur(3px)}
.top,footer {display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap;background:white}
.top {padding:20px 0 8px}
.top button {color:var(--secondary);width:32px;height:32px;border-radius:6px}
.top button:hover {background:#f0f4f6}
h2 {font-size:20px}
footer {position:sticky;bottom:0;border-top:1px solid var(--line);padding:16px 0;margin-top:18px}
@media(max-width:600px){
  dialog{padding:0 14px}
  .top{padding-top:12px}
  footer{gap:8px;padding:12px 0}
  footer :deep(button){padding-inline:9px;font-size:13px}
}
</style>
