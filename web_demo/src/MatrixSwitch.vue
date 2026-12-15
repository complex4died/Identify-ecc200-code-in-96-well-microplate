<script setup>
const view=defineModel({type:String, required:true})
</script>
<template>
  <div class="matrix-switch" role="group" aria-label="矩阵内容">
    <button type="button" :aria-pressed="view==='sample'" @click="view='sample'">Sample ID</button>
    <button type="button" :aria-pressed="view==='ecc200'" @click="view='ecc200'">ECC200 ID</button>
  </div>
</template>
<style scoped>
.matrix-switch {display:inline-flex;align-items:center;padding:3px;gap:2px;border-radius:8px;background:#edf2f5}
button {padding:0 12px;height:27px;color:#506276;font-size:13px;font-weight:550;border-radius:6px;white-space:nowrap}
button:hover {color:var(--accent)}
button[aria-pressed=true] {background:white;color:var(--dark);box-shadow:0 1px 4px #112f4626}
@media(max-width:480px){button{padding:0 7px;font-size:12px;min-height:30px}}
</style>
