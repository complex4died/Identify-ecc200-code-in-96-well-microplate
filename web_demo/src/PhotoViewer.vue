<script setup>
import { ref, onMounted, onBeforeUnmount, computed, watch } from 'vue'
import { Image, Minus, Plus, Maximize, Minimize } from 'lucide-vue-next'

const props = defineProps({ photo:Object, wells:Array, index:Number })
const emit = defineEmits(['select'])
const viewport = ref(null), zoom = ref(1), marked = ref(true), full = ref(false)
const size = ref({w:1,h:1}), pan = ref({x:0,y:0})
let drag, moved, observer
const bounds = computed(() => {
  const p = props.photo
  const xs = p.wells.map(w=>w.cx), ys = p.wells.map(w=>w.cy)
  const x0 = Math.max(0,Math.min(...xs)-p.radius*1.08)
  const x1 = Math.min(p.width, Math.max(...xs)+p.radius*1.08)
  const y0 = Math.max(0,Math.min(...ys)-p.radius*1.08)
  const y1 = Math.min(p.height,Math.max(...ys)+p.radius*1.08)
  return {width:x1-x0,height:y1-y0,x:(x0+x1)/2,y:(y0+y1)/2}
})
const scale = computed(() => Math.min(size.value.w/bounds.value.width,size.value.h/bounds.value.height)*zoom.value)
const pose = computed(() => {
  const { w, h } = size.value
  const { width, height } = props.photo
  const k = scale.value
  const left = Math.max(Math.min(0,w-width*k),Math.min(Math.max(0,w-width*k),w/2-bounds.value.x*k+pan.value.x))
  const top = Math.max(Math.min(0,h-height*k),Math.min(Math.max(0,h-height*k),h/2-bounds.value.y*k+pan.value.y))
  return {left,top,style:{width:width*k+'px',height:height*k+'px',left:left+'px',top:top+'px'}}
})
function recenter() {
  const w = props.wells[props.index]
  pan.value = zoom.value === 1 ? {x:0,y:0} :
    {x:(bounds.value.x-w.cx)*scale.value,y:(bounds.value.y-w.cy)*scale.value}
}
function changeZoom(n) {
  zoom.value = Math.min(4,Math.max(1,n))
  recenter()
}
function start(e) {
  moved=false
  if (zoom.value <= 1 || e.button !== 0) return
  drag = {x:e.clientX,y:e.clientY,
    px:pose.value.left-size.value.w/2+bounds.value.x*scale.value,
    py:pose.value.top-size.value.h/2+bounds.value.y*scale.value}
}
function move(e) {
  if (!drag) return
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if (Math.abs(dx)+Math.abs(dy)>4) {
    moved=true
    viewport.value.setPointerCapture(e.pointerId)
    pan.value={x:drag.px+dx,y:drag.py+dy}
  }
}
function pick(e) {
  if (moved) { moved=false; return }
  const rect=viewport.value.getBoundingClientRect()
  const x=(e.clientX-rect.left-pose.value.left)/scale.value
  const y=(e.clientY-rect.top-pose.value.top)/scale.value
  const distances = props.wells.map(w=>Math.hypot(w.cx-x,w.cy-y))
  const nearest = Math.min(...distances)
  if(nearest < props.photo.radius) {
    emit('select',distances.indexOf(nearest))
    if (full.value) full.value=false
  }
}
function onKey(e){ if(e.key==='Escape') full.value=false }
watch(()=>props.index,recenter)
onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    size.value={w:entry.contentRect.width,h:entry.contentRect.height}
    recenter()
  })
  observer.observe(viewport.value)
  window.addEventListener('keydown',onKey)
})
onBeforeUnmount(()=>{observer?.disconnect(); window.removeEventListener('keydown',onKey)})
</script>
<template>
  <section class="panel viewer" :class="{full}">
    <div class="panel-head">
      <h2><Image/>孔板照片</h2>
      <span class="filename" :title="photo.filename">{{ photo.filename }}</span>
      <span v-if="photo.example" class="example">示例</span>
      <div class="tools">
        <div class="zoombar">
          <button aria-label="缩小照片" title="缩小" :disabled="zoom<=1" @click="changeZoom(zoom-.25)"><Minus/></button>
          <button class="percent" aria-label="重置缩放" title="重置缩放" @click="changeZoom(1)">{{Math.round(zoom*100)}}%</button>
          <button aria-label="放大照片" title="放大" :disabled="zoom>=4" @click="changeZoom(zoom+.25)"><Plus/></button>
        </div>
        <button class="expand" :aria-label="full?'退出大图':'展开大图'" @click="full=!full"><Minimize v-if="full"/><Maximize v-else/></button>
      </div>
      <button class="toggle" role="switch" :aria-checked="marked" @click="marked=!marked">
        孔位标记 <i :class="{on:marked}"></i>
      </button>
    </div>
    <div class="viewport" ref="viewport" :class="{zoomed:zoom>1}"
      @pointerdown="start" @pointermove="move" @pointerup="drag=null" @pointercancel="drag=null"
      @click="pick" @wheel.ctrl.prevent="changeZoom(zoom-Math.sign($event.deltaY)*.25)">
      <div class="world" :style="pose.style">
        <img draggable="false" :src="photo.preview" alt="整板照片，左上为 A1，点击孔位查看详情">
        <template v-for="(well,i) in wells" :key="well.name">
          <div v-if="marked && (index===i || well.pending)" class="pin"
               :class="{active:index===i,bad:well.kind==='conflict'}"
               :style="{left:(100*well.cx/photo.width)+'%',top:(100*well.cy/photo.height)+'%',
               width:Math.max(17,photo.radius*1.28*scale)+'px'}">
            <span v-if="index===i">{{well.name}}</span>
            <b v-else>{{well.kind==='conflict'?'!':'?'}}</b>
          </div>
        </template>
      </div>
    </div>
  </section>
</template>
<style scoped>
.viewer { display:flex; flex-direction:column; min-width:0; overflow:hidden }
.viewer.full { position:fixed; z-index:20; inset:3vh 3vw; box-shadow:0 0 0 99vmax #0a1d31bf; height:auto }
.filename { font-size:13px; color:var(--secondary); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; padding-left:14px; border-left:1px solid var(--line); margin-left:14px }
.example { color:#526479; background:#f0f4f7; border-radius:5px; padding:2px 7px; font-size:12px; margin-left:8px; white-space:nowrap }
.toggle { margin-left:10px; border-left:1px solid var(--line); gap:9px; font-size:13px; color:#536377; padding-left:12px; white-space:nowrap }
.toggle i { display:flex; align-items:center; padding:2px; width:32px; height:18px; border-radius:20px; background:#8696a6 }
.toggle i:after {content:"";width:14px;height:14px;border-radius:50%;background:white;transition:transform .16s}
.toggle i.on { background:var(--accent) }
.toggle .on:after { transform:translateX(14px) }
.viewport { background:#22272c; overflow:hidden; position:relative; flex:1; cursor:crosshair; user-select:none }
.viewport.zoomed {cursor:grab;touch-action:none}
.viewport.zoomed:active {cursor:grabbing}
.world,img,.pin { position:absolute; pointer-events:none }
.world img { width:100%;height:100% }
.pin { transform:translate(-50%,-50%);aspect-ratio:1; border:2px solid #ffba42; border-radius:18%; background:#ffb32328; box-shadow:0 0 0 1px #192d4d55;display:grid;place-items:center;color:#763b00 }
.pin b { background:#ffd483;display:grid;place-items:center;border-radius:50%;width:18px;height:18px;font-size:13px }
.pin.bad {border-color:#ff8477}
.pin.active { border:3px solid #49ffe0;box-shadow:0 0 0 1px #0a615c,0 0 0 5px #12cea535; background:transparent }
.pin span { font-weight:700; background:#49ffe0;color:#0e443b;font-size:12px;position:absolute;bottom:calc(100% - 2px);left:50%;transform:translateX(-50%);padding:2px 6px;border-radius:4px }
.tools,.zoombar{ display:flex; align-items:center }
.tools {margin-left:auto;padding-left:8px;color:#46586b;gap:5px}
.zoombar button,.expand {height:30px;width:29px;border-radius:5px}
.tools svg {width:16px;height:16px}
.zoombar button:hover:not(:disabled),.expand:hover{background:#eff5f7;color:var(--accent)}
.zoombar .percent {font-size:12px;font-weight:600;width:45px}
@media(max-width:1100px) and (min-width:901px){.example{display:none}}
@media(max-width:570px){.toggle{font-size:0!important;gap:0!important}.zoombar button,.expand{width:24px}.tools{gap:0}.example{display:none}.zoombar .percent{width:36px;font-size:11px}}
@media(max-width:900px){ .viewport{min-height:clamp(205px,58vw,460px)} }
@media(max-width:570px){.filename{display:none}.example{margin-left:6px}.toggle{font-size:12px;gap:5px} }
</style>
