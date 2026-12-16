<script setup>
import {computed,ref,nextTick,watch} from 'vue'
import { ChevronLeft, ChevronRight, ScanLine, PencilLine, Undo2, CircleDashed, Check, ArrowRight, AlertCircle, CheckCheck, ImagePlus, ArrowLeftRight } from 'lucide-vue-next'
import { labels, remainingSamples, resolveDraft } from './plate'
import { assess, jointWells } from './review.js'
import Crop from './Crop.vue'
import Evidence from './Evidence.vue'
import SamplePicker from './SamplePicker.vue'

const props = defineProps({photo:Object, wells:Array, index:Number, pending:Array, mapping:Object, joint:Boolean})
const emit = defineEmits(['select','change','review','open'])
const well = computed(()=>props.wells[props.index])
const remaining=computed(()=>props.mapping ? remainingSamples(props.mapping,props.wells) : [])
const allocated=computed(()=>props.joint && (well.value.pending || well.value.kind==='manual') ?
  jointWells(props.wells).filter(w=>w.name!==well.value.name && w.id && w.sampleId) : [])
const field=ref('ecc200'), draft=ref(well.value.id)
const pair=computed(()=>resolveDraft(props.mapping,props.wells,well.value.name,field.value,draft.value))
const editing=computed(()=>pair.value.id!==well.value.id || pair.value.sampleId!==well.value.sampleId)
const canSave=computed(()=>editing.value && !!pair.value.id && !pair.value.issue)
const assessment=computed(()=>assess(props.wells,well.value,pair.value.id,!well.value.id && remaining.value.length===1))
function openJoint(){
  discard()
  nextTick(()=>emit('open','joint'))
}
const input=ref(), picker=ref()
function edit(key,value) {
  field.value=key
  draft.value=value
}
function discard(){
  edit('ecc200',well.value.id)
}
watch(()=>props.mapping,discard)
function focus() {
  if(picker.value && (!editing.value || field.value==='sample')) picker.value.focus()
  else input.value.focus()
}
function submit() {
  if(canSave.value) emit('change','manual',pair.value.id)
}
function clearWell(){
  emit('change','empty','')
}
function undo(){
  if(editing.value) discard()
  else emit('change','reset')
}
function go(i) {
  emit('select',i)
}
function chooseCandidate(id) {
  edit('ecc200',id)
  nextTick(()=>input.value.focus())
}
defineExpose({editing,focus})
</script>
<template>
  <section class="panel detail">
    <div class="panel-head">
      <h2><ScanLine/>孔位复核</h2>
      <div class="arrows">
        <button v-if="!photo.example" class="link supplement" @click="emit('open','supplement')" :title="photo.supplement?.filename || '用另一张照片核对孔位'"><ImagePlus/>{{photo.supplement?'更换补拍':'补拍识别'}}</button>
        <button aria-label="上一孔" title="上一孔" :disabled="index===0" @click="go(index-1)"><ChevronLeft/></button>
        <button aria-label="下一孔" title="下一孔" :disabled="index===95" @click="go(index+1)"><ChevronRight/></button>
      </div>
    </div>
    <div class="editor-wrap">
      <div class="current" :class="well.kind">
        <div class="well-head">
          <strong>{{ well.name }}</strong>
          <span class="state"><i class="dot"></i>{{ well.kind==='manual'?well.source || labels[well.kind]:labels[well.kind] }}</span>
          <button v-if="editing||(!well.empty && well.id!==well.original)" class="link" @click="undo"><Undo2/>{{editing?'取消':'还原'}}</button>
        </div>
        <div class="review-row" :class="{paired:well.extra}">
          <Evidence v-if="well.extra" :photo="photo" :well="well" :mapping="mapping" @choose="chooseCandidate"/>
          <Crop v-else :photo="photo" :well="well"/>
          <form @submit.prevent="submit">
            <SamplePicker v-if="mapping" ref="picker" :mapping="mapping" :remaining="remaining" :allocated="allocated"
              :value="field==='sample'?draft:pair.sampleId" :invalid="editing && field==='sample' && !!pair.issue"
              @edit="edit('sample',$event)" @cancel="discard"/>
            <label for="ecc200-id">ECC200 ID</label>
            <div class="input">
              <input id="ecc200-id" type="text" ref="input" :value="field==='ecc200'?draft:pair.id"
                :aria-invalid="editing && field==='ecc200' && !!pair.issue" @input="edit('ecc200',$event.target.value)"
                :placeholder="well.empty && !editing?'已确认空孔':'输入 ECC200 管码'" autocapitalize="off"
                autocomplete="off" spellcheck="false" @keydown.esc="discard">
              <PencilLine/>
            </div>
            <div v-if="editing && pair.issue" class="issue invalid" role="alert">
              <AlertCircle/>{{pair.issue}}
              <button v-if="allocated.some(w=>w.id===pair.id)" type="button" class="link" @click="openJoint">去联合复核交换</button>
            </div>
            <div v-else-if="canSave && assessment.warning" class="issue invalid" role="alert">
              <AlertCircle/>识别冲突。{{assessment.warning}}
            </div>
            <div v-else-if="canSave && assessment.source==='排除推断'" class="issue invalid">
              排除推断，仍需核实孔位。
            </div>
            <div v-else-if="well.pending && !editing" class="issue">
              <AlertCircle/>{{well.issue}}
              <button v-for="id in (well.id || well.extra?[]:well.candidates.filter(Boolean))" :key="id" type="button"
                class="text-link" @click="chooseCandidate(id)">{{mapping?.byCode.has(id)?mapping.byCode.get(id)+' · ':''}}{{id}}</button>
              <div v-if="!well.id && !well.candidates.some(Boolean) && !well.extra?.candidates?.some(Boolean) && pending.length===1 && remaining.length===1" class="last">
                排除推断 · 仅剩
                <button type="button" class="text-link" @click="chooseCandidate(remaining[0][0])">{{remaining[0][1]}} · {{remaining[0][0]}}</button>
              </div>
            </div>
            <div v-else-if="!editing && well.warning" class="issue invalid">已人工确认冲突 · {{well.warning}}</div>
            <button v-if="editing" class="primary" type="submit" :disabled="!canSave"><Check/>保存修改</button>
            <button v-else-if="well.recheck" class="outline" type="button" @click="emit('change','keep')">核对并保留原记录</button>
            <button v-else-if="well.empty" class="outline" type="button" @click="undo"><Undo2/>撤销空孔</button>
            <button v-else class="outline" type="button" @click="clearWell"><CircleDashed/>标记为空孔</button>
          </form>
        </div>
      </div>
      <div class="queue">
        <div class="queue-head">
          <h3>待复核孔位 <span>{{ pending.length }}</span></h3>
          <button v-if="joint" class="link joint" @click="emit('open','joint')"><ArrowLeftRight/>联合复核</button>
          <button class="link" v-if="pending.length" @click="emit('review')">集中复核 <ArrowRight/></button>
        </div>
        <div class="queue-list" v-if="pending.length">
          <button v-for="w in pending" :key="w.name" :class="[w.kind,{chosen:well.name===w.name}]" @click="go(w.index)">{{ w.name }}</button>
        </div>
        <div v-else class="ready"><CheckCheck/>全部孔位已处理，可以确认结果</div>
      </div>
    </div>
  </section>
</template>
<style scoped>
.arrows { display:flex;gap:8px;margin-left:auto }
.arrows .supplement {width:auto;padding:0 8px}
.review-row.paired {grid-template-columns:minmax(0,1fr);gap:10px}
.paired :deep(figure) {grid-template-columns: minmax(56px,42%) minmax(0,1fr);align-items:center}
.paired :deep(figcaption) {text-align:left}
.paired :deep(figcaption b) {display:block}
.paired :deep(figcaption button) {text-align:left}
.paired :deep(.crop) {max-width:90px}
.joint {margin-left:auto}
.arrows button { width:30px;height:30px; border-radius:7px;border:1px solid var(--line) }
.arrows button:not(:disabled):hover { color:var(--accent);background:#eff9f7 }
.detail,.editor-wrap { display:flex;flex-direction:column;min-width:0 }
.editor-wrap { padding:0 22px;flex:1 }
.current {padding:18px 0;flex:auto;display:flex;flex-direction:column;justify-content:center}
.well-head,.queue-head,.issue,.ready {display:flex;align-items:center}
.well-head {gap:12px;margin-bottom:14px}
.well-head strong { font-size:29px;letter-spacing:-1px;font-weight:650;line-height:1.1 }
.state {background:var(--wash);color:var(--ink);padding:4px 9px;border-radius:6px;display:flex;align-items:center;gap:6px;font-size:12px;font-weight:550}
.well-head .link { margin-left:auto }
.review-row {display:grid;grid-template-columns:minmax(104px,35%) minmax(0,1fr);gap:20px;align-items:center}
.review-row .crop {width:100%; max-width:166px; justify-self:center}
form { display:flex;flex-direction:column;min-width:0 }
form label { font-size:13px;color:var(--secondary);font-weight:520;margin-bottom:7px }
form>button {margin-top:12px; height:38px; padding:0 10px; gap:7px; font-size:13px}
.input { position:relative }
form :deep(input) {width:100%;height:40px;border:1px solid #ccd6df;font-weight:550;border-radius:7px;padding:0 32px 0 12px;color:var(--text);font-size:16px}
form :deep(input::placeholder){font-size:14px;font-weight:400;color:#8591a0}
form :deep(input:focus) {outline:2px solid #b8ede1;border-color:var(--accent)}
form :deep(input[aria-invalid=true]) {border-color:#cd645e;outline-color:#ffe3df}
.input svg {position:absolute;right:11px;top:13px;color:#8192a5;pointer-events:none;width:16px;height:16px}
.issue {font-size:12px;color:var(--ink);margin-top:6px;gap:4px;flex-wrap:wrap;overflow-wrap:anywhere}
.issue svg{width:14px;height:14px}
.issue.invalid {color:#ad3632}
.last {width:100%;color:var(--secondary)}
.text-link { color:var(--accent);text-decoration:underline;overflow-wrap:anywhere;max-width:100% }
.queue {border-top:1px solid var(--line);padding:17px 0 21px}
.queue-head {justify-content:space-between;gap:8px;margin-bottom:12px;flex-wrap:wrap}
h3 { font-weight:600;margin:0;font-size:14px }
h3 span {margin-left:3px;font-size:13px;font-weight:600;color:#a85b09;}
.queue-list { display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:8px;max-height:78px;overflow:auto;padding:2px 1px;margin:-2px -1px }
.queue-list button { height:34px; border:1px solid var(--border);background:var(--wash);color:var(--ink);border-radius:6px;font-size:14px;font-weight:600 }
.queue-list button:hover,.queue-list .chosen {box-shadow:inset 0 0 0 1px currentColor}
.ready { color:var(--accent);font-size:13px;gap:7px;min-height:34px }
@media(max-width:1100px){.editor-wrap{padding:0 16px}.review-row{gap:12px}.queue-list{gap:5px}.current{padding:14px 0}}
@media(max-width:900px) and (min-width:650px){.editor-wrap{display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:center}.queue{border:0}.queue-list{grid-template-columns:repeat(3,1fr)}}
@media(max-width:440px){.queue-list{grid-template-columns:repeat(3,1fr)}.editor-wrap{padding:0 14px}.review-row{gap:10px}form>button{font-size:12px}form :deep(input){padding-left:8px;font-size:14px}form :deep(input::placeholder){font-size:12px}}
@media(min-width:901px) and (max-height:935px){
.current{padding:15px 0}.well-head{margin-bottom:11px}.review-row .crop{max-width:140px}
.queue{padding:13px 0 16px}.queue-head{margin-bottom:10px}
}
@media(min-width:901px) and (max-height:810px){
.current{padding:10px 0}.well-head{margin-bottom:8px}.review-row .crop{max-width:124px}
.queue{padding:10px 0 13px}.queue-head{margin-bottom:8px}.queue-list button{height:30px}
}
</style>
