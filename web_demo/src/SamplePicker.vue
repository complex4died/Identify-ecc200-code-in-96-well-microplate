<script setup>
import {computed, nextTick, ref} from 'vue'
import {ChevronDown} from 'lucide-vue-next'

const props = defineProps({mapping:Object, remaining:Array, allocated:Array, value:String, invalid:Boolean})
const emit = defineEmits(['edit','cancel'])
const input=ref(), list=ref(), open=ref(false), active=ref(-1), query=ref('')
const matches = computed(()=>{
  const term=query.value.trim().toLowerCase()
  const pairs=[...props.remaining,...props.allocated.map(w=>[w.id,w.sampleId,w.name])]
  return term ? pairs.filter(pair=>pair.some(id=>id.toLowerCase().includes(term))) : pairs
})
// Keep large sample sheets out of the DOM. Searching still covers the entire sheet.
const options = computed(()=>matches.value.slice(0,50))
function show(filter='') {
  query.value=filter
  active.value=-1
  open.value=!!options.value.length
  if(open.value) nextTick(()=>{ if(list.value) list.value.scrollTop=0 })
}
function toggle() {
  input.value.focus()
  if(open.value) open.value=false
  else show()
}
function edit(value) {
  emit('edit',value)
  if(props.mapping.bySample.has(value.trim())) open.value=false
  else show(value)
}
function choose(sample) {
  open.value=false
  emit('edit',sample)
  input.value.focus()
}
function navigate(delta) {
  if(!open.value) show()
  if(!open.value) return
  const n=options.value.length
  active.value=active.value<0 ? (delta>0?0:n-1) : (active.value+delta+n)%n
  nextTick(()=>list.value?.children[active.value]?.scrollIntoView({block:'nearest'}))
}
function enter(event) {
  if(event.isComposing || !open.value || active.value<0) return
  event.preventDefault()
  choose(options.value[active.value][1])
}
function escape() {
  if(open.value) open.value=false
  else emit('cancel')
}
defineExpose({focus:()=>input.value.focus()})
</script>

<template>
  <div class="picker">
    <div class="heading">
      <label for="sample-id">Sample ID</label>
      <button type="button" :disabled="!remaining.length && !allocated.length" @mousedown.prevent @click="toggle"
        aria-controls="sample-options" :aria-expanded="open" title="查看剩余样本和可交换的分配">剩余 {{remaining.length}}</button>
    </div>
    <div class="field">
      <input id="sample-id" ref="input" type="text" :value="value" role="combobox"
        aria-autocomplete="list" aria-controls="sample-options" :aria-expanded="open"
        :aria-activedescendant="open && active>=0?'option-'+active:undefined" :aria-invalid="invalid && !open"
        placeholder="输入或选择样本" autocomplete="off" autocapitalize="off" spellcheck="false"
        @input="edit($event.target.value)" @click="show()" @blur="open=false"
        @keydown.down.prevent="navigate(1)" @keydown.up.prevent="navigate(-1)"
        @keydown.enter="enter" @keydown.esc.prevent="escape">
      <button type="button" tabindex="-1" aria-label="展开剩余样本" :disabled="!remaining.length && !allocated.length"
        @mousedown.prevent @click="toggle"><ChevronDown/></button>
      <div v-show="open" class="menu">
        <div class="hint">按样本编号或管码搜索</div>
        <ul ref="list" role="listbox" id="sample-options" aria-label="剩余样本" @mousedown.prevent>
          <li v-for="([code,sample,owner],i) in options" :id="'option-'+i" :key="code" role="option"
            :aria-selected="active===i" @click="choose(sample)">
            <strong>{{sample}}</strong><span>{{code}}</span>
            <span v-if="owner">已分配至 {{owner}}</span>
          </li>
        </ul>
        <div v-if="matches.length>options.length" class="hint">仅显示前 {{options.length}} 项，请继续输入</div>
      </div>
    </div>
  </div>
</template>
<style scoped>
.picker {margin-bottom:10px}
.heading {display:flex;align-items:center;justify-content:space-between;gap:3px;margin-bottom:6px;flex-wrap:wrap}
label {font-size:13px;color:var(--secondary);font-weight:520}
.heading button {color:var(--accent);font-size:12px;font-weight:550}
.heading button:hover:not(:disabled) {text-decoration:underline}
.field {position:relative}
.field>button {position:absolute;right:0;top:0;height:100%;width:34px;color:var(--accent)}
.menu {position:absolute;top:calc(100% + 4px);right:0;z-index:5;width:100%;padding:4px;border:1px solid #cbdad9;background:white;border-radius:9px;box-shadow:0 5px 18px #1f464425}
.hint {padding:5px 8px;font-size:12px;color:var(--secondary)}
ul {margin:0;list-style:none;padding:0;max-height:min(185px,30dvh);overflow:auto;overscroll-behavior:contain}
li {display:flex;gap:4px 10px;flex-wrap:wrap;justify-content:space-between;align-items:center;overflow-wrap:anywhere;cursor:pointer;font-size:13px;padding:10px 8px;border-radius:5px}
li strong {font-weight:600;color:var(--dark)}
li span {color:#526679}
li:hover, li[aria-selected=true] {background:#e6f6f2}
@media(max-width:380px){.hint,li{padding-inline:4px}}
</style>
