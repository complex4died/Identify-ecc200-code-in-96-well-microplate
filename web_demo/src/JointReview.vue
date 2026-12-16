<script setup>
import { computed, ref } from 'vue'
import { ArrowLeftRight, Check, ImagePlus, Undo2 } from 'lucide-vue-next'
import { remainingSamples } from './plate.js'
import { assess, draftAssignment, jointPool, jointWells, prepareAssignments } from './review.js'
import ReviewModal from './ReviewModal.vue'
import Evidence from './Evidence.vue'
import SupplementReview from './SupplementReview.vue'

const props=defineProps({photo:Object,wells:Array,mapping:Object})
const emit=defineEmits(['apply','close','supplement'])
const comparing=ref(false)
const edits=ref({}), checked=ref(false), error=ref(''), query=ref('')
const group=computed(()=>jointWells(props.wells))
const pool=computed(()=>jointPool(props.mapping,props.wells))
const value=w=>edits.value[w.name]?.id ?? w.id
const owners=computed(()=>new Map(group.value.filter(w=>value(w)).map(w=>[value(w),w.name])))
const free=computed(()=>remainingSamples(props.mapping,props.wells.map(w=>({...w,id:value(w),empty:false}))))
const options=computed(()=>{
  if(pool.value.length<=100) return pool.value
  const term=query.value.trim().toLowerCase()
  const matches=pool.value.filter(pair=>pair.some(id=>id.toLowerCase().includes(term))).slice(0,100)
  return [...new Map([...matches,...pool.value.filter(([code])=>owners.value.has(code))])]
})
const rows=computed(()=>group.value.map(w=>{
  const id=value(w)
  const result=assess(props.wells,w,id,id===w.id ? w.source==='排除推断' : edits.value[w.name]?.inferred)
  if(w.empty && !id) result.source='已标为空孔'
  return {well:w,id,...result}
}))
const plan=computed(()=>{
  try {
    return {changes:prepareAssignments(props.wells,props.mapping,edits.value)}
  } catch(e) {return {changes:[],error:e.message}}
})
const flagged=computed(()=>plan.value.changes.filter(w=>w.warning || w.source==='排除推断'))
const dirty=computed(()=>!!plan.value.changes.length || !!plan.value.error)
defineExpose({dirty})
function supplement(result) {
  comparing.value=false
  checked.value=false
  error.value=''
  emit('supplement',result)
}
function assign(w,id,ask=true) {
  error.value=''
  try {
    const proposal=draftAssignment(props.wells,props.mapping,edits.value,w.name,id)
    if(ask && proposal.prompt && !window.confirm(proposal.prompt)) return
    edits.value=proposal.edits
    checked.value=false
  } catch(e) {error.value=e.message}
}
function select(w,event) {
  const id=event.target.value
  event.target.value=value(w)
  assign(w,id)
}
function swap() {
  const [a,b]=group.value
  if(value(b)) assign(a,value(b),false)
  else if(value(a)) assign(b,value(a),false)
}
function keep(w,accepted) {
  edits.value={...edits.value,[w.name]:{id:w.id,keep:accepted}}
  checked.value=false
  error.value=''
}
function reset() {
  edits.value={}
  checked.value=false
  error.value=query.value=''
}
function close() {
  if(!dirty.value || window.confirm('放弃本次未确认的分配吗？')) emit('close')
}
function apply() {
  if(!plan.value.changes.length || (flagged.value.length && !checked.value)) return
  emit('apply',plan.value.changes,checked.value)
}
</script>
<template>
  <SupplementReview v-if="comparing" :photo="photo" :mapping="mapping" @apply="supplement" @close="comparing=false"/>
  <ReviewModal v-else title="样本联合复核" @close="close">
    <div class="tools">
      <span role="status">复核 {{rows.length}} 孔 · 未分配样本 {{free.length}} 个</span>
      <button v-if="!photo.example" class="link" @click="comparing=true"><ImagePlus/>{{photo.supplement?'更换补拍':'补拍识别'}}</button>
      <button v-if="rows.length===2" class="outline" :disabled="!rows.some(row=>row.id)" @click="swap">
        <ArrowLeftRight/>交换 {{rows[0].well.name}} 和 {{rows[1].well.name}}
      </button>
    </div>
    <p>点击图下的管码或选择样本。选中已分配的样本可以交换孔位。无法确定时请留空。</p>
    <p v-if="photo.supplement?.flipped" class="alignment">补拍已旋转 180° 对齐。图下标注补拍时的孔号，导出沿用原图孔号。</p>
    <input v-if="pool.length>100" v-model="query" type="search" aria-label="搜索样本或管码" placeholder="搜索样本或管码，显示前 100 个匹配项">
    <div class="cards">
      <article v-for="{well:w,id,source,warning} in rows" :key="w.name" :class="{danger:warning}">
        <div class="head"><h3>{{w.name}}</h3><span>{{warning?'识别冲突 · ':''}}{{source}}</span></div>
        <Evidence :photo="photo" :well="w" :mapping="mapping" @choose="assign(w,$event)"/>
        <div class="assignment">
          <label :for="'joint-'+w.name">Sample ID</label>
          <select :id="'joint-'+w.name" :aria-label="w.name+' Sample ID'" :value="id" @change="select(w,$event)">
            <option value="">{{w.empty?'空孔（需核对）':'暂不分配'}}</option>
            <option v-if="id && !mapping.byCode.has(id)" :value="id" disabled>表中未匹配 · {{id}}</option>
            <option v-for="[code,sample] in options" :key="code" :value="code">
              {{sample}} · {{code}}{{owners.has(code) && owners.get(code)!==w.name?' · 已分配至 '+owners.get(code):''}}
            </option>
          </select>
          <div class="code">ECC200 ID <b>{{id || '—'}}</b></div>
        </div>
        <div v-if="warning" class="warning" role="alert">{{warning}}</div>
        <div v-else-if="source==='排除推断'" class="warning">仅剩此样本，仍需核实实际孔位。</div>
        <div v-if="w.recheck && id===w.id" class="warning">
          {{w.recheck}}
          <label class="keep"><input type="checkbox" :checked="!!edits[w.name]?.keep" @change="keep(w,$event.target.checked)">保留原{{w.empty?'空孔判断':'编号'}}</label>
        </div>
      </article>
    </div>
    <div v-if="error || plan.error" class="warning" role="alert">{{error || plan.error}}</div>
    <label class="ack" v-if="flagged.length">
      <input type="checkbox" v-model="checked">我已核实 {{flagged.map(w=>w.name).join('、')}} 的识别冲突或排除推断，确认分配正确
    </label>
    <template #actions>
      <button class="link" @click="reset"><Undo2/>重置分配</button>
      <button class="outline defer" @click="close">暂不处理</button>
      <button class="primary" @click="apply" :disabled="!plan.changes.length || (!!flagged.length && !checked)"><Check/>确认分配</button>
    </template>
  </ReviewModal>
</template>
<style scoped>
.tools,.head,.code,.ack {display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:space-between}
.tools {font-weight:550;color:var(--dark);min-height:34px}
.tools button {height:34px;padding:0 12px;font-size:13px}
.tools .link {margin-left:auto;padding:0 6px}
p,.code,label {font-size:13px;color:#536579;line-height:1.55}
p{margin:8px 0 14px}
.cards {display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
article {display:flex;flex-direction:column;gap:12px;padding:16px;border-radius:12px;border:1px solid var(--line);background:#fbfcfd}
article.danger {border-color:#e9ada9;background:#fff9f8}
.head span {color:var(--dark);font-weight:550;font-size:13px}
h3 {margin:0;font-size:22px}
select,input[type=search]{width:100%;padding:9px 10px;border-radius:7px;border:1px solid #c9d6dd;background:white;font:inherit;color:var(--text);text-overflow:ellipsis;margin:4px 0 10px}
select:focus-visible{outline:2px solid var(--accent)}
.assignment {margin-top:auto}
.code b {font-weight:550;color:var(--text)}
.warning,.danger .head span,.ack {color:#a23b25}
.warning {font-size:13px;line-height:1.55}
.alignment {color:var(--dark);margin-top:-6px}
.keep {display:flex;gap:6px;align-items:center;margin-top:6px;cursor:pointer}
.ack {justify-content:start;flex-wrap:nowrap;margin-top:14px;cursor:pointer}
input[type=checkbox] {width:16px;height:16px;flex:none;accent-color:var(--accent)}
.defer {margin-left:auto}
@media(max-width:580px){.cards{grid-template-columns:1fr;gap:10px}article{padding:12px;gap:8px}.defer{margin-left:0}.cards :deep(.crop){max-width:112px}}
</style>
