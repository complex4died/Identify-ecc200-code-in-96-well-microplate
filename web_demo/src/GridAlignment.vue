<script setup>
import { computed, ref, shallowRef } from 'vue'
import { Minus, Plus, RotateCcw, Move, ChevronDown, ScanLine } from 'lucide-vue-next'
import { cornerNames, defaultCorners, validCorners, transformation, matchHits, resizeGrid, templateFor } from './alignment.js'

const props=defineProps({image:Object,rotation:Number,size:Object,alignment:Object,busy:Boolean})
const initial=props.alignment.corners || defaultCorners(props.size)
const points=shallowRef(initial), checked=ref(false), stage=ref(), selected=ref(-1)
const valid=computed(()=>validCorners(points.value,props.size))
const transform=computed(()=>valid.value ? transformation(points.value) : null)
const nodes=computed(()=>transform.value ? Array.from({length:96},(_,i)=>transform.value.project(i%12,Math.floor(i/12))) : [])
const matches=computed(()=>transform.value ? matchHits(props.alignment.hits,transform.value) : [])
const issues=computed(()=>matches.value.filter(m=>m.issue))
const outside=computed(()=>issues.value.filter(m=>!m.name))
const allOutside=computed(()=>matches.value.length>0 && outside.value.length===matches.value.length)
const ready=computed(()=>valid.value && !allOutside.value && checked.value)
defineExpose({points,ready})
function at([x,y]) {
  return {left:100*x/props.size.w+'%',top:100*y/props.size.h+'%'}
}
function update(next) {
  checked.value=false
  points.value=next
  message.value=''
}
function scale(factor) {
  const next=resizeGrid(points.value,factor)
  if(validCorners(next,props.size)) update(next)
}
function move(original,i,dx,dy) {
  const {w,h}=props.size
  const picked=i<0 ? original : [original[i]]
  const clamp=(delta,axis,limit)=>Math.max(-Math.min(...picked.map(p=>p[axis])),
    Math.min(delta,limit-1-Math.max(...picked.map(p=>p[axis]))))
  const x=clamp(dx,0,w), y=clamp(dy,1,h)
  update(original.map(([u,v],j)=>i===j || i<0 ? [u+x,v+y] : [u,v]))
}
let drag
function start(e,i) {
  if(props.busy || e.button!==0 || drag) return
  stage.value.setPointerCapture(e.pointerId)
  drag={id:e.pointerId,i,x:e.clientX,y:e.clientY,original:points.value}
}
function slide(e) {
  if(!drag || drag.id!==e.pointerId || props.busy) return
  const rect=stage.value.getBoundingClientRect()
  move(drag.original,drag.i,(e.clientX-drag.x)*props.size.w/rect.width,(e.clientY-drag.y)*props.size.h/rect.height)
}
function nudge(e,i) {
  const step=(e.shiftKey ? 10 : 2)*props.size.w/stage.value.clientWidth
  const direction={ArrowLeft:[-step,0],ArrowRight:[step,0],ArrowUp:[0,-step],ArrowDown:[0,step]}[e.key]
  if(!direction || props.busy) return
  e.preventDefault()
  move(points.value,i,...direction)
}

// A fixed camera template contains only geometry. Never restore it silently.
const key='matrixmap.grid.v1'
const template=shallowRef(null),message=ref('')
try { template.value=JSON.parse(localStorage.getItem(key)) } catch {}
const saved=computed(()=>templateFor(template.value,props.size))
function save(clear=false) {
  try {
    const value=clear?null:{...props.size,points:points.value}
    if(clear) localStorage.removeItem(key)
    else localStorage.setItem(key,JSON.stringify(value))
    template.value=value
    message.value=clear?'已清除模板。':'已保存到本机浏览器。'
  } catch {message.value='当前浏览器无法保存模板。'}
}
function restore() {
  update(saved.value)
  message.value='已套用模板，请核对本次拍摄有无偏移。'
}
</script>

<template>
  <div class="alignment" :inert="busy">
    <div class="summary" role="status">
      <strong>已读 {{alignment.hits.length}} 个管码</strong>
      <span v-if="!valid" class="warn">请调整四角</span>
      <span v-else-if="!matches.length" class="warn">确认网格后逐孔补读</span>
      <span v-else>对齐 {{matches.length-issues.length}} 个 <b v-if="issues.length">· 待核对 {{issues.length}} 个</b></span>
    </div>
    <p><strong v-if="size.h>size.w" class="warn">若 12 列竖排，请先返回预览旋转。</strong>{{alignment.corners?'已估算网格，请核对管码与孔位。':'未找到完整网格，请手动对齐。'}}拖动四角对准角孔中心，拖画面可平移网格。以管盖高度为准，空孔可能略有偏移。</p>
    <div class="board">
      <div class="stage" ref="stage" :style="{aspectRatio:size.w+'/'+size.h,'--aspect':size.w/size.h}"
        @pointerdown.prevent="start($event,-1)" @pointermove="slide" @lostpointercapture="drag=null"
        @pointerup="drag=null" @pointercancel="drag=null">
        <svg :viewBox="'0 0 '+size.w+' '+size.h" role="img" aria-label="96 孔定位网格与管码位置">
          <image :href="image.preview" :width="image.width" :height="image.height" :x="-image.width/2" :y="-image.height/2"
            :transform="'translate('+size.w/2+' '+size.h/2+') rotate('+rotation+')'"/>
          <g v-if="valid" class="lines">
            <line v-for="(_,i) in 8" :key="'r'+i" :x1="nodes[i*12][0]" :y1="nodes[i*12][1]" :x2="nodes[i*12+11][0]" :y2="nodes[i*12+11][1]"/>
            <line v-for="(_,i) in 12" :key="'c'+i" :x1="nodes[i][0]" :y1="nodes[i][1]" :x2="nodes[i+84][0]" :y2="nodes[i+84][1]"/>
            <circle v-for="([x,y],i) in nodes" :key="i" :cx="x" :cy="y" :r="size.w/285"/>
          </g>
          <circle v-for="(hit,i) in alignment.hits" :key="i" :cx="hit.x" :cy="hit.y" :r="size.w/(selected===i?43:85)"
            class="hit" :class="{bad:!valid||matches[i].issue,selected:selected===i}"/>
        </svg>
        <button v-for="(point,i) in points" :key="i" class="handle" :style="at(point)" :aria-label="'调整 '+cornerNames[i]"
          @pointerdown.prevent.stop="start($event,i)" @keydown="nudge($event,i)">
          <span :class="{below:i>1,flip:i%3===0}">{{cornerNames[i]}}</span>
        </button>
      </div>
    </div>
    <div class="controls">
      <button class="outline" aria-label="缩小网格" :disabled="!valid" @click="scale(.99)"><Minus/></button>
      <span><Move/>网格</span>
      <button class="outline" aria-label="放大网格" :disabled="!valid" @click="scale(1.01)"><Plus/></button>
      <button class="link" @click="update(initial)"><RotateCcw/>重置</button>
    </div>
    <p v-if="!valid" role="alert" class="warn">请保持 12 列横向，四角依次为左上、右上、右下、左下。可重置后再调整。</p>
    <p v-else-if="allOutside" role="alert" class="warn">所有管码都在网格外，请调整网格或返回预览检查拍摄方向。</p>
    <p v-else-if="outside.length" role="alert" class="warn">网格外的 {{outside.length}} 个编号不会自动写入矩阵，请调整网格或逐一核实。</p>
    <p v-else-if="issues.length" class="warn">橙色标记需单独核对，未确认的编号会保留为候选。</p>
    <details v-if="matches.length" class="readings" @toggle="selected=-1">
      <summary><ChevronDown/>查看 {{matches.length}} 个管码与预估孔位</summary>
      <div class="list">
        <button v-for="(hit,i) in matches" :key="i" :class="{warn:hit.issue,active:selected===i}" @click="selected=i">
          <b>{{hit.name||'—'}}</b><span>{{hit.id}}</span><small>{{hit.issue}}</small>
        </button>
      </div>
    </details>
    <details class="template">
      <summary><ScanLine/>固定机位模板{{saved?' · 可用':''}}</summary>
      <p>只在本机浏览器保存四角和照片尺寸。相同机位、方向和尺寸可套用，仍须核对位置。</p>
      <div>
        <button v-if="saved" class="link" @click="restore">套用模板</button>
        <button class="link" :disabled="!valid || !checked" @click="save()">{{template?'更新模板':'保存模板'}}</button>
        <button v-if="template" class="link" @click="save(true)">清除模板</button>
      </div>
      <p v-if="template && !saved">模板与当前照片尺寸不符。</p>
      <p v-if="message" role="status">{{message}}</p>
    </details>
    <label><input v-model="checked" :disabled="!valid || allOutside" type="checkbox">我已核对 A1 在左上方，网格与样本位置一致</label>
  </div>
</template>

<style scoped>
.alignment {font-size:14px;color:#45596d;line-height:1.55}
.summary,.controls,.controls span,summary,.template div,label {display:flex;align-items:center;gap:8px}
.summary {justify-content:space-between;color:var(--dark);font-variant-numeric:tabular-nums}
.summary strong {font-size:16px}
p {margin:5px 0 11px}
.warn,.summary b {color:#a44c0c}
.board {background:#17232d;border-radius:10px;padding:8px;overflow:hidden}
.stage {width:min(100%,calc(52dvh * var(--aspect)));position:relative;margin:auto;cursor:move;user-select:none;touch-action:none;-webkit-user-select:none}
.stage svg {width:100%;height:100%;pointer-events:none}
.stage svg * {vector-effect:non-scaling-stroke}
.lines {stroke:#093d4ee0;stroke-width:1;fill:#b1fbef}
.lines line {stroke:#004c53a8}
.hit {stroke:#30ffcd;fill:#054f493d;stroke-width:2}
.hit.bad {stroke:#ffac2f;fill:#ffac2f55}
.hit.selected {stroke:white;fill:#006a6266;stroke-width:3}
.handle {width:42px;height:42px;position:absolute;transform:translate(-50%,-50%);cursor:grab;touch-action:none}
.handle:active {cursor:grabbing}
.handle:before {content:'';width:13px;height:13px;border:2px solid white;box-shadow:0 0 0 1px #075969,0 1px 6px #001c2959;border-radius:50%;background:#008571b5}
.handle span {position:absolute;bottom:calc(50% + 10px);right:10px;font-size:12px;line-height:1.55;color:white;font-weight:650;background:#006b60;padding:0 5px;border-radius:4px;pointer-events:none;white-space:nowrap}
.handle span.below {bottom:auto;top:calc(50% + 10px)}
.handle span.flip {left:10px;right:auto}
.controls {justify-content:center;margin:10px 0;gap:12px}
.controls button {height:36px;padding:0 12px}
.controls span {gap:5px;font-size:13px}
.controls span svg,summary svg {width:16px;height:16px}
details {border-top:1px solid var(--line);font-size:13px}
summary {color:var(--dark);cursor:pointer;min-height:37px;font-weight:550}
summary::-webkit-details-marker {display:none}
.readings[open] summary svg {transform:rotate(180deg)}
.list {max-height:155px;overflow:auto;margin-bottom:8px}
.list button {width:100%;justify-content:flex-start;gap:12px;padding:7px 10px;text-align:left}
.list b {min-width:30px}
.list small {margin-left:auto;flex:none}
.list button.active,.list button:hover {background:#e6f7f4}
.template div {gap:18px;margin:4px 0 10px}
label {cursor:pointer;font-weight:550;color:var(--text);margin-top:6px}
input {margin:0;flex:none;width:17px;height:17px;accent-color:var(--accent)}
@media(max-width:600px){
  .alignment {font-size:13px}
  .summary strong {font-size:14px}
  .board {padding:5px}
  .handle:before {width:10px;height:10px}
  .handle span {font-size:11px}
  .hit {stroke-width:1.6}
  .controls {gap:8px;margin:8px 0}
  .controls button {height:38px}
  label {align-items:flex-start}
  input {margin-top:2px}
}
@media(min-width:540px) and (max-height:520px) {
  .alignment {display:grid;grid-template-columns:minmax(0,1fr) minmax(230px,40%);column-gap:14px;font-size:12px}
  .board {grid-column:1;grid-row:1/8;align-self:start;padding:4px;position:sticky;top:6px}
  .stage {width:min(100%,calc(72dvh * var(--aspect)))}
  .alignment>:not(.board) {grid-column:2}
  .summary strong,label {font-size:12px}
  .controls {gap:4px;margin:3px 0 6px}
  summary {min-height:32px}
  p {margin-bottom:4px}
}
</style>
