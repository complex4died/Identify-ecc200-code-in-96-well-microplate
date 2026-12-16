<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { X, Check, Download, ArrowLeft, List, Grid3x3, CircleCheck, PencilLine, Info } from 'lucide-vue-next'
import Crop from './Crop.vue'
import MatrixSwitch from './MatrixSwitch.vue'
import { canBatchEmpty, makeFiles } from './plate'
const props = defineProps({ photo:Object, wells:Array, pending:Array, help:Boolean, downloads:Boolean, mapping:Object, joint:Boolean })
const view=defineModel('view',{type:String,required:true})
const matrixName=computed(()=>view.value==='sample'?'Sample ID':'ECC200 ID')
const filename=name=>props.photo?.example?'demo_'+name:name
const emit = defineEmits(['close','select','confirm','back','reset','download','joint'])
const reviewed = computed(()=>props.wells.filter(w=>w.kind==='manual' || w.warning))
const el=ref(null)
const chosen=ref([])
const attested=ref(false)
const completed=ref(props.downloads)
const urls=ref({})
const emptyCount = computed(()=>props.wells.filter(w=>w.empty).length)
const unassigned = computed(()=>props.photo?.unassigned || [])
const selectable = computed(()=>props.pending.filter(canBatchEmpty).map(w=>w.name))
const allSelected = computed(()=>selectable.value.length>0 && chosen.value.length===selectable.value.length)
function toggleAll(checked) {
  chosen.value = checked ? [...selectable.value] : []
}
function release() {
  Object.values(urls.value).forEach(url=>URL.revokeObjectURL(url))
  urls.value={}
}
function build() {
  const files = makeFiles(props.wells,props.mapping,view.value)
  release()
  for (const [name, content] of Object.entries(files)) {
    urls.value[name] = URL.createObjectURL(new Blob([content], {type:'text/csv;charset=utf-8'}))
  }
  completed.value=true
}
function confirm() {
  if(props.pending.length) {
    emit('confirm',chosen.value)
    chosen.value=[]
  } else if(attested.value) {
    build()
    emit('confirm',null)
  }
}
onMounted(()=>{
  if(props.downloads) build()
  el.value.showModal()
})
watch(view,()=>{if(completed.value) build()})
onBeforeUnmount(()=>{release();el.value?.close()})
</script>
<template>
  <dialog ref="el" @cancel.prevent="emit('close')" aria-labelledby="dialog-title" :class="{wide:!help&&!completed&&pending.length}">
    <button class="close" aria-label="关闭" @click="emit('close')"><X/></button>
    <template v-if="help">
      <h2 id="dialog-title">如何复核孔板</h2>
      <ol>
        <li>选择整板照片（支持 HEIF、HEIC）。在预览中左右旋转 90°，让 12 列横向排列、A1 在左上方，再点「开始识别」。仅上传照片即可查看 ECC200 ID 矩阵。</li>
        <li>未排满时，自动定位失败会进入「辅助定位」。核对 A1、A12、H12、H1 和样本位置，必要时拖动四角或平移网格。确认后逐孔补读。网格外的编号需单独核对，未读孔不一定为空。</li>
        <li>可在首页、照片预览或复核时导入 UTF-8 CSV 样本表，包含 ecc200_id 和 sample_id 两列。导入后默认显示 Sample ID，可切换到 ECC200 ID 查看原管码。</li>
        <li>点击孔位查看局部原图。仅上传照片时可补录 ECC200 ID。导入样本表后，输入任一编号即可匹配另一项，也可按样本编号或管码搜索剩余样本。请核对后点「保存修改」。</li>
        <li>在「集中复核」中核对局部图。确认所有可勾选的孔都为空后，可点「全选」，再点「标记 N 个空孔」。疑似有标签、有候选管码或异常的孔会跳过。</li>
        <li>导入样本表后可在「联合复核」中一起核对多个孔、交换样本、重置草稿。排除推断和识别冲突需要再次核实。没有把握可暂不分配。</li>
        <li>「补拍识别」可使用同一块板的第二张照片。先核对方向，再点「加入复核」，点击对应线索并确认分配。补拍无法确认原图 A1 位置。</li>
        <li>确认后可下载位置明细和当前选中的矩阵。切换矩阵可分别下载，两个矩阵使用相同的文件名。刷新或关闭页面会清除本次任务。</li>
        <li>首页的「体验 Demo」使用内置照片和虚构的样本编号。点击示例表旁的 × 可体验仅照片模式。导入自己的数据或使用补拍前请先退出 Demo。</li>
      </ol>
      <button class="primary" @click="emit('close')">知道了</button>
    </template>
    <template v-else-if="completed">
      <div class="success"><CircleCheck/></div>
      <h2 id="dialog-title">{{photo.example?'Demo · 复核完成':'复核完成'}}</h2>
      <p>有效管码 {{96-emptyCount}} 个，空孔 {{emptyCount}} 个。{{mapping?'切换后可分别下载两种矩阵，保存时请注意同名文件。':'选择需要的 CSV 文件下载。'}}</p>
      <div v-if="mapping" class="download-view"><span>下载矩阵</span><MatrixSwitch v-model="view"/></div>
      <a v-for="(url,name) in urls" :key="name" :href="url" :download="filename(name)" @click="emit('download')">
        <List v-if="name==='plate.csv'"/><Grid3x3 v-else/>
        <span><strong>{{filename(name)}}</strong><small>{{name==='plate.csv'?(mapping?'孔位、管码与样本编号 · 96 行':'孔位与管码 · 96 行'):matrixName+' 矩阵 · 8 行 × 12 列'}}</small></span>
        <Download/>
      </a>
      <footer><button class="link" @click="emit('back')"><ArrowLeft/>返回修改</button><button class="primary" @click="emit('reset')">{{photo.example?'退出 Demo':'下一块孔板'}}</button></footer>
    </template>
    <template v-else-if="pending.length">
      <h2 id="dialog-title">复核 {{pending.length}} 个孔位</h2>
      <div class="batch-tools">
        <p v-if="selectable.length">只勾选确定为空的孔位。{{selectable.length<pending.length?'全选会跳过 '+(pending.length-selectable.length)+' 个需单独复核的孔位。':'有标签时请录入或核对管码。'}}</p>
        <p v-else>请逐孔核对管码。{{mapping?'如有未匹配的管码，也可返回更换样本表。':''}}</p>
        <label v-if="selectable.length" class="select-all">
          <input type="checkbox" :checked="allSelected" :indeterminate="chosen.length>0 && !allSelected"
            @change="toggleAll($event.target.checked)">
          {{allSelected?'取消全选':'全选'}}
        </label>
      </div>
      <div class="batch">
        <article v-for="w in pending" :key="w.name" :class="{checked:chosen.includes(w.name),separate:!canBatchEmpty(w)}">
          <label>
            <Crop :photo="photo" :well="w"/>
            <strong>{{w.name}}</strong><small>{{ w.issue }}</small>
            <span v-if="canBatchEmpty(w)"><input type="checkbox" v-model="chosen" :value="w.name" :aria-label="w.name+' 确认为空孔'">确认为空孔</span>
            <span v-else>单独复核{{w.id?' · '+w.id:''}}</span>
          </label>
          <button class="link" @click="emit('select',w.index,chosen)"><PencilLine/>{{w.id?'核对管码':'录入编号'}}</button>
        </article>
      </div>
      <footer>
        <button class="outline" @click="emit('close')">返回</button>
        <button v-if="joint" class="link" :disabled="!!chosen.length" @click="emit('joint')">联合复核</button>
        <button v-if="selectable.length" class="primary" @click="confirm" :disabled="!chosen.length"><Check/>标记 {{chosen.length}} 个空孔</button>
      </footer>
    </template>
    <template v-else>
      <h2 id="dialog-title">{{photo.example?'Demo · 确认复核结果':'确认复核结果'}}</h2>
      <p>{{ photo.filename }} · 共 96 孔<br v-if="mapping"><template v-if="mapping">{{mapping.name}} · 已匹配 {{96-emptyCount}} 条，共 {{mapping.byCode.size}} 条记录</template></p>
      <div class="summary">
        <span>有效管码 <b>{{96-emptyCount}}</b></span>
        <span>人工修改 <b>{{wells.filter(w=>w.kind==='manual').length}}</b></span>
        <span>确认空孔 <b>{{emptyCount}}</b></span>
      </div>
      <p v-if="unassigned.length" class="warn"><Info/>网格外读到 {{unassigned.length}} 个编号，未自动分配。请核对 {{ unassigned.join('、') }}</p>
      <div v-if="reviewed.length" class="reviewed">
        <div v-for="w in reviewed" :key="w.name" :class="{warn:w.warning || w.source==='排除推断'}">
          <b>{{w.name}}</b> {{w.sampleId}} {{w.empty?'空孔':w.id}} · {{w.source || '人工核实'}}{{w.warning?' · 已确认冲突':''}}
        </div>
      </div>
      <button v-if="joint" class="link" @click="emit('joint')">返回联合复核</button>
      <label class="approve"><input type="checkbox" v-model="attested">我已核对 A1 方向、{{mapping?'管码与样本对应关系':'管码'}}和空孔位置{{unassigned.length?'，已处理网格外编号':''}}</label>
      <footer>
        <button class="outline" @click="emit('close')">返回检查</button>
        <button class="primary" :disabled="!attested" @click="confirm"><Check/>确认并生成 CSV</button>
      </footer>
    </template>
  </dialog>
</template>
<style scoped>
dialog {border:0;padding:30px;border-radius:16px;width:min(490px,94vw);max-width:94vw;max-height:92dvh;overflow:auto;color:var(--text);box-shadow:0 16px 75px #0e26322e}
dialog.wide {width:min(742px,94vw)}
dialog::backdrop {background:rgb(12 27 43 / 46%);backdrop-filter:blur(3px)}
.close {position:absolute;right:18px;top:18px;color:var(--secondary);width:30px;height:30px;border-radius:6px}
.close:hover{background:#f0f4f6}
h2 {font-size:20px}
p,ol {font-size:14px;color:#55677a;line-height:1.6;margin:10px 0 20px;overflow-wrap:anywhere}
ol{padding-left:20px}li+li{margin-top:10px}
footer { display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:24px }
.batch-tools {display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 2px 12px}
.batch-tools p {margin:0}
.select-all {display:flex;align-items:center;gap:8px;min-height:34px;min-width:calc(4em + 24px);flex:none;cursor:pointer;color:var(--accent);font-weight:550}
.select-all input {cursor:pointer}
.batch {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;max-height:60dvh;overflow:auto;padding:2px}
article {padding:10px;border-radius:10px;border:1px solid var(--line);display:grid;align-content:start;gap:9px;}
article.checked {border-color:var(--accent);background:#effbf6}
article label {cursor:pointer;display:grid;grid-template-columns:auto 1fr;gap:8px;align-items:center}
article .crop {grid-column:1/-1;max-height:clamp(84px,14vh,158px);margin:auto;width:min(100%,clamp(84px,14vh,158px))}
article label span,.approve {font-size:14px;display:flex;align-items:center;gap:8px;grid-column:1/-1;cursor:pointer}
article.separate {border-color:#f3d8a4;background:#fffbf2}
article.separate label,article.separate span {cursor:default}
article.separate span {overflow-wrap:anywhere;color:#94520b;font-weight:550}
@media(min-width:740px) {
  dialog.wide:has(article:nth-child(7)) {width:min(840px,94vw)}
  .batch:has(article:nth-child(7)) {grid-template-columns:repeat(4,minmax(0,1fr));max-height:63dvh}
}
.download-view {display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px}
input {margin:0;width:16px;height:16px;accent-color:var(--accent)}
article button.link{justify-content:flex-start;padding-top:9px;border-top:1px solid var(--line)}
.summary {display:flex;gap:12px;border:1px solid var(--line);border-radius:8px;padding:16px;margin:16px auto;justify-content:space-around}
.summary span {color:var(--secondary);font-size:13px}
.summary b {display:block;font-weight:600;font-size:22px;margin-top:4px;color:var(--text)}
.warn {color:#995509}
.reviewed {margin:12px 0;max-height:24dvh;overflow:auto;font-size:13px;line-height:1.8;overflow-wrap:anywhere}
.reviewed b {display:inline-block;min-width:34px}
.approve {margin-top:12px}
.success svg {color:var(--accent);width:36px;height:36px;margin-bottom:10px}
a {display:flex;align-items:center;gap:14px;border:1px solid var(--line);border-radius:10px;padding:16px;text-decoration:none;color:var(--text);margin-top:10px}
a:hover{background:#f1fbf9;border-color:var(--accent)}
a svg {color:var(--accent);width:22px;height:22px}
a svg:last-child{margin-left:auto}
a strong {font-size:15px;overflow-wrap:anywhere}small {font-size:12px;color:var(--secondary)}
a small {display:block;margin-top:5px}
@media(max-width:600px){dialog{padding:22px 16px}.batch{grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}article{padding:8px}article label{gap:4px}article label span,.approve{font-size:13px}footer{flex-wrap:wrap}}
</style>
