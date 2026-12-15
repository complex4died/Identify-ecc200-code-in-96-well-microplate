<script setup>
import {computed,ref,nextTick} from 'vue'
import { ChevronLeft, ChevronRight, ScanLine, PencilLine, Undo2, CircleDashed, Check, ArrowRight, AlertCircle, CheckCheck } from 'lucide-vue-next'
import { labels } from './plate'
import Crop from './Crop.vue'

const props = defineProps({photo:Object, wells:Array, index:Number, pending:Array, mapping:Object})
const emit = defineEmits(['select','change','review'])
const well = computed(()=>props.wells[props.index])
const draft = ref(well.value.id)
const editing = computed(()=>draft.value.trim() !== well.value.id)
const sample = computed(()=>props.mapping?.byCode.get(draft.value.trim()))
const input=ref()
function submit() {
  if (!draft.value.trim()) { input.value.focus(); return }
  emit('change', 'manual',draft.value.trim())
}
function clearWell(){
  emit('change','empty','')
}
function undo(){
  if(editing.value) draft.value=well.value.id
  else emit('change','reset')
}
function go(i) {
  emit('select',i)
}
function chooseCandidate(id) {
  draft.value=id
  nextTick(()=>input.value.focus())
}
defineExpose({editing, focus:()=>input.value?.focus()})
</script>
<template>
  <section class="panel detail">
    <div class="panel-head">
      <h2><ScanLine/>孔位复核</h2>
      <div class="arrows">
        <button aria-label="上一孔" title="上一孔" :disabled="index===0" @click="go(index-1)"><ChevronLeft/></button>
        <button aria-label="下一孔" title="下一孔" :disabled="index===95" @click="go(index+1)"><ChevronRight/></button>
      </div>
    </div>
    <div class="editor-wrap">
      <div class="current" :class="well.kind">
        <div class="well-head">
          <strong>{{ well.name }}</strong>
          <span class="state"><i class="dot"></i>{{ labels[well.kind] }}</span>
          <button v-if="editing||(!well.empty && well.id!==well.original)" class="link" @click="undo"><Undo2/>{{editing?'取消':'还原'}}</button>
        </div>
        <div class="review-row">
          <Crop :photo="photo" :well="well"/>
          <form @submit.prevent="submit">
            <div v-if="mapping" class="sample" aria-live="polite">
              <span>Sample ID{{editing?'（预览）':''}}</span>
              <strong :class="{unknown:draft.trim()&&!sample}">{{sample || (draft.trim()?'未匹配':well.empty?'空孔':'待识别')}}</strong>
            </div>
            <label for="ecc200-id">ECC200 ID</label>
            <div class="input">
              <input id="ecc200-id" type="text" ref="input" v-model="draft" :placeholder="well.empty?'已确认空孔':'输入 ECC200 管码'" autocapitalize="off" autocomplete="off" spellcheck="false" @keydown.esc="draft=well.id">
              <PencilLine/>
            </div>
            <div v-if="well.pending && !editing" class="issue">
              <AlertCircle/>{{well.issue}}
              <button v-for="id in (well.id?[]:well.candidates.filter(Boolean))" type="button" class="text-link" @click="chooseCandidate(id)">{{id}}</button>
            </div>
            <button v-if="editing" class="primary" type="submit" :disabled="!draft.trim()"><Check/>保存修改</button>
            <button v-else-if="well.empty" class="outline" type="button" @click="undo"><Undo2/>撤销空孔</button>
            <button v-else class="outline" type="button" @click="clearWell"><CircleDashed/>标记为空孔</button>
          </form>
        </div>
      </div>
      <div class="queue">
        <div class="queue-head">
          <h3>待复核孔位 <span>{{ pending.length }}</span></h3>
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
.sample {display:flex;align-items:baseline;gap:8px 12px;flex-wrap:wrap;padding:0 0 9px;margin-bottom:9px;border-bottom:1px solid var(--line);font-size:13px;color:var(--secondary)}
.sample strong {font-size:16px;font-weight:625;color:var(--dark);overflow-wrap:anywhere}
.sample strong.unknown {color:#ad3632}
form label { font-size:13px;color:var(--secondary);font-weight:520;margin-bottom:7px }
form button:not(.text-link) {margin-top:12px; height:38px; padding:0 10px; gap:7px; font-size:13px}
.input { position:relative }
input {width:100%;height:42px;border:1px solid #ccd6df;font-weight:550;border-radius:7px;padding:0 32px 0 12px;color:var(--text);font-size:16px}
input::placeholder{font-size:14px;font-weight:400;color:#8591a0}
input:focus {outline:2px solid #b8ede1;border-color:var(--accent)}
.input svg {position:absolute;right:11px;top:13px;color:#8192a5;pointer-events:none;width:16px;height:16px}
.issue {font-size:12px;color:var(--ink);margin-top:6px;gap:4px;flex-wrap:wrap;overflow-wrap:anywhere}
.issue svg{width:14px;height:14px}
.text-link { color:var(--accent);text-decoration:underline;overflow-wrap:anywhere;max-width:100% }
.queue {border-top:1px solid var(--line);padding:17px 0 21px}
.queue-head {justify-content:space-between;gap:8px;margin-bottom:12px}
h3 { font-weight:600;margin:0;font-size:14px }
h3 span {margin-left:3px;font-size:13px;font-weight:600;color:#a85b09;}
.queue-list { display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:8px;max-height:78px;overflow:auto;padding:2px 1px;margin:-2px -1px }
.queue-list button { height:34px; border:1px solid var(--border);background:var(--wash);color:var(--ink);border-radius:6px;font-size:14px;font-weight:600 }
.queue-list button:hover,.queue-list .chosen {box-shadow:inset 0 0 0 1px currentColor}
.ready { color:var(--accent);font-size:13px;gap:7px;min-height:34px }
@media(max-width:1100px){.editor-wrap{padding:0 16px}.review-row{gap:12px}.queue-list{gap:5px}.current{padding:14px 0}}
@media(max-width:900px) and (min-width:650px){.editor-wrap{display:grid;grid-template-columns:1.3fr 1fr;gap:20px;align-items:center}.queue{border:0}.queue-list{grid-template-columns:repeat(3,1fr)}}
@media(max-width:440px){.queue-list{grid-template-columns:repeat(3,1fr)}.editor-wrap{padding:0 14px}.review-row{gap:10px}form button:not(.text-link){font-size:12px}input{padding-left:8px;font-size:14px}}
@media(min-width:901px) and (max-height:935px){
.current{padding:15px 0}.well-head{margin-bottom:11px}.review-row .crop{max-width:140px}
.queue{padding:13px 0 16px}.queue-head{margin-bottom:10px}
}
@media(min-width:901px) and (max-height:810px){
.current{padding:10px 0}.well-head{margin-bottom:8px}.review-row .crop{max-width:124px}
.queue{padding:10px 0 13px}.queue-head{margin-bottom:8px}.queue-list button{height:30px}
}
</style>
