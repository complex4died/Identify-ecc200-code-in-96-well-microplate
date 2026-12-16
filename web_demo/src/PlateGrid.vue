<script setup>
import { computed, ref, watch } from 'vue'
import { Grid3x3 } from 'lucide-vue-next'
import { rows, labels, matrixValue } from './plate'
import MatrixSwitch from './MatrixSwitch.vue'
const props = defineProps({ wells:Array, index:Number, mapped:Boolean })
const view=defineModel('view',{type:String,required:true})
const matched=computed(()=>props.wells.filter(w=>w.sampleId).length)
const coded=computed(()=>props.wells.filter(w=>w.id).length)
function cell(w) {
  if(w.empty) return '空孔'
  if(w.id && view.value==='sample' && !w.sampleId) return '未匹配'
  return matrixValue(w,view.value) || (w.kind==='conflict'?'! 异常':'待复核')
}
function title(w) {
  return [w.name,w.id && 'ECC200 ID '+w.id,w.sampleId && 'Sample ID '+w.sampleId,w.issue || w.source || labels[w.kind],w.warning].filter(Boolean).join(' · ')
}
const emit=defineEmits(['select'])
const focus = ref('')
const panel = ref()
function showSelection() {
  const cell=panel.value.querySelector('td .active')
  cell?.focus({preventScroll:true})
  cell?.scrollIntoView({inline:'center',block:'nearest'})
  panel.value.scrollIntoView({block:'start'})
}
defineExpose({showSelection})
const legend = computed(()=>Object.entries(labels).map(([kind,label])=>({
  label,kind,count:props.wells.filter(w=>w.kind===kind).length
})).filter(x=>x.count || ['pending','empty'].includes(x.kind)))
function move(e,i) {
  const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-12,ArrowDown:12}[e.key]
  if(!delta) return
  e.preventDefault()
  const item = e.target.closest('table').querySelectorAll('td button')[i+delta]
  if(item) {item.focus(); emit('select',i+delta)}
}
watch(legend,()=>{ if(!legend.value.find(l=>l.kind===focus.value && l.count)) focus.value='' })
</script>
<template>
  <section ref="panel" class="panel matrix">
    <div class="panel-head">
      <h2><Grid3x3/>孔位矩阵</h2>
      <template v-if="mapped">
        <MatrixSwitch v-model="view"/>
        <span class="dimension" :class="{missing:matched<coded}" role="status" title="已匹配管码数 / 当前有管码的孔位数">已匹配 {{matched}} / {{coded}}</span>
      </template>
      <span v-else class="dimension">ECC200 ID · 8 × 12</span>
      <div class="legend">
        <button v-for="item in legend" :key="item.kind" :class="[item.kind,{focused:item.kind===focus}]"
          :disabled="!item.count" :aria-pressed="focus===item.kind" @click="focus=focus===item.kind?'':item.kind">
          <i class="dot"></i>{{item.label}} <strong>{{item.count}}</strong>
        </button>
      </div>
    </div>
    <div class="table-wrap">
      <table :aria-label="view==='sample'?'96 孔 Sample ID 矩阵':'96 孔 ECC200 ID 矩阵'">
        <thead><tr><th></th><th v-for="n in 12" :key="n" scope="col">{{ n }}</th></tr></thead>
        <tbody>
          <tr v-for="(row,r) in rows" :key="row">
            <th scope="row">{{row}}</th>
            <td v-for="(w,c) in wells.slice(r*12,r*12+12)" :key="w.name">
              <button :class="[w.kind,{active:index===r*12+c,dimmed:focus && focus!==w.kind}]"
                      :aria-label="w.name+' '+cell(w)+' '+labels[w.kind]" :aria-pressed="index===r*12+c"
                      :title="title(w)"
                      @click="emit('select',r*12+c)" @keydown="move($event,r*12+c)">
                {{ cell(w) }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
<style scoped>
.matrix { padding:0 18px 14px; margin-top:18px; }
.matrix .panel-head { border:0; padding:6px 3px; min-height:56px; flex-wrap:wrap;gap:6px 14px }
.dimension {font-weight:500;font-size:13px;color:var(--secondary);white-space:nowrap}
.missing {color:#ad3632}
.legend {margin-left:auto;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.legend button {font-size:13px;gap:6px;color:#536579; padding:5px 4px;border-radius:5px }
.legend button:disabled{opacity:1}
.legend button:not(:disabled):hover,.legend .focused {background:var(--wash);color:var(--ink)}
.legend strong { color:var(--text); font-size:14px; font-weight:650 }
.table-wrap {overflow-x:auto; margin:0 -4px}
table {width:100%;min-width:972px;table-layout:fixed; border-spacing:6px 5px; margin-top:-5px}
th {font-weight:600;color:#617185;font-size:13px; height:21px}
th:first-child {width:25px; position:sticky; left:0;background:#fff;z-index:1}
td, th{padding:0}
td button { color:var(--ink);background:var(--wash);border:1px solid var(--border);border-radius:6px;
 width:100%; height:clamp(27px,3.42vh,38px);font-size:clamp(12px,.93vw,14px);font-weight:550;
 display:block;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;padding:0 2px; font-variant-numeric:tabular-nums }
td button:hover { border-color:var(--ink) }
td .active { background:var(--accent); border-color:var(--accent);color:white;box-shadow:0 0 0 2px #b0ece0 }
td .dimmed:not(.active){opacity:.32}
@media(max-width:1050px){.matrix{padding:0 10px 12px}.matrix .panel-head{padding:14px 6px}.legend{gap:8px}}
@media(max-width:780px){.legend{width:100%;row-gap:2px}.legend button{padding:3px 1px;font-size:12px}.legend strong{font-size:12px}}
@media(max-width:480px){.matrix .panel-head{column-gap:8px}.dimension{font-size:12px}.matrix .panel-head h2 svg{display:none}}
@media(max-width:1110px){td button{font-size:11.5px;letter-spacing:-.15px}}
@media(min-width:901px) and (max-height:935px){
  .matrix{margin-top:14px;padding-bottom:10px}
  .matrix .panel-head{min-height:48px}
  table{border-spacing:5px 4px}
}
@media(min-width:901px) and (max-height:810px){
  .matrix .panel-head{min-height:43px}
  .matrix{margin-top:12px;padding-bottom:8px}
  td button{height:clamp(25px,3.28vh,27px)}
  .legend{gap:10px}
}
</style>
