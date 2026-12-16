<script setup>
import { CloudUpload, FileSpreadsheet, FileCheck2, ArrowRight, Download, ShieldCheck, X, Plus, RefreshCw } from 'lucide-vue-next'
import DemoPlate from './DemoPlate.vue'
import { demoSheetUrl } from './plate'

defineProps({ table:Object, touch:Boolean, busy:Boolean, loadingDemo:Boolean })
defineEmits(['photo','table','remove','demo'])
</script>

<template>
  <section aria-labelledby="start-title">
    <h2 id="start-title">新建识别任务</h2>
    <p class="intro">识别 96 孔板上的 ECC200 管码，复核后导出矩阵。</p>
    <div class="start-layout">
      <div class="panel inputs">
        <button class="drop-zone" :disabled="busy" aria-label="上传照片" aria-describedby="photo-format" @click="$emit('photo')">
          <CloudUpload class="cloud"/>
          <strong>{{touch?'拍照或从相册选择':'拖放孔板照片到这里'}}</strong>
          <span id="photo-format">支持 JPEG、HEIC、HEIF、PNG 等格式，单张 ≤ 32 MB</span>
          <span class="primary">上传照片</span>
        </button>
        <div class="sheet" :class="{selected:table}">
          <div class="sheet-title">
            <FileCheck2 v-if="table"/><FileSpreadsheet v-else/>
            <h3>样本表<span>（可选）</span></h3>
            <a class="link" :href="demoSheetUrl" download="sample_info.csv"><Download/>下载示例表</a>
          </div>
          <div class="sheet-body">
            <div v-if="table" class="file-info" role="status">
              <strong :title="table.name">{{table.name}}</strong>
              <span>{{table.byCode.size}} 条记录</span>
              <button :disabled="busy" aria-label="移除样本表" title="移除样本表" @click="$emit('remove')"><X/></button>
            </div>
            <p v-else>导入 sample_info.csv 可查看 Sample ID 矩阵。</p>
            <button class="outline" :disabled="busy" @click="$emit('table')">
              <Plus v-if="!table"/>{{table?'更换样本表':'选择 CSV'}}
            </button>
          </div>
        </div>
      </div>
      <aside class="panel demo">
        <DemoPlate/>
        <div class="demo-info">
          <h3>示例孔板</h3>
          <p>用内置照片和 90 条虚构样本记录，试试切换矩阵、复核孔位和导出 CSV。</p>
          <button class="outline" :disabled="busy" @click="$emit('demo')">
            <RefreshCw v-if="loadingDemo" class="spin"/>{{loadingDemo?'正在加载示例…':'体验 Demo'}}<ArrowRight v-if="!loadingDemo"/>
          </button>
        </div>
      </aside>
    </div>
    <p class="privacy"><ShieldCheck/>照片由 MatrixMap 服务器处理，样本表仅在浏览器中匹配。</p>
  </section>
</template>

<style scoped>
h2 {font-size:clamp(23px,2vw,28px);font-weight:650;line-height:1.4}
h3,p {margin:0}
h3 {font-weight:600;font-size:16px}
p,#photo-format,h3 span {line-height:1.65;color:#56697c}
.intro {font-size:15px;margin:8px 0 24px;text-wrap:balance}
.start-layout {display:grid;grid-template-columns:minmax(0,2fr) minmax(288px,1fr);gap:20px}
.inputs {display:flex;flex-direction:column;padding:26px;gap:26px}
.drop-zone {flex-direction:column;flex:1;min-height:260px;border-radius:10px;border:1.5px dashed #97bcb6;background:#f7fbfa;padding:24px 16px;gap:8px}
.cloud {width:40px;height:40px;color:var(--accent);stroke-width:1.65;margin-bottom:6px}
.drop-zone strong {font-size:18px;font-weight:600}
#photo-format {font-size:13px;text-wrap:balance}
.drop-zone .primary {display:flex;justify-content:center;align-items:center;min-width:140px;height:42px;margin-top:12px;font-size:15px}
.drop-zone:hover:not(:disabled) {background:#f0faf6;border-color:var(--accent)}
.drop-zone:hover:not(:disabled) .primary {background:var(--dark)}
.sheet-title,.sheet-body,.file-info,.privacy,.link {display:flex;align-items:center;gap:8px}
.sheet-title>svg {color:var(--accent);width:20px;height:20px}
h3 span {font-size:14px;font-weight:400}
.sheet-title .link {margin-left:auto;min-height:32px;gap:5px;text-decoration:none;color:var(--dark)}
.sheet-title .link:hover {text-decoration:underline}
.sheet-body {gap:14px;margin-top:6px;justify-content:space-between}
.sheet-body .outline {min-width:108px;flex:none}
.sheet-body .outline svg {width:16px}
.file-info {min-width:0;flex:1;background:#edf9f5;padding:4px 4px 4px 12px;border-radius:7px;color:var(--dark);font-size:13px}
.file-info strong {white-space:nowrap;text-overflow:ellipsis;overflow:hidden;min-width:0}
.file-info span {flex:none}
.file-info button {margin-left:auto;min-width:32px;height:32px}
.file-info button:hover {color:#ad3632}
.demo {display:flex;flex-direction:column;justify-content:center;gap:18px;padding:24px 28px 28px;background:#e9f5f2;border-color:#cde4df}
.demo svg {max-width:100%}
.demo h3 {font-size:19px}
.demo p {margin:9px 0 20px;color:#405e60;text-wrap:pretty}
.demo .outline {gap:12px;color:var(--dark);border-color:#a7ccc3;min-height:42px}
.privacy {font-size:13px;margin-top:16px;color:#5c6e80}
.privacy svg {width:16px}
@media(max-width:960px){
  .inputs {padding:20px;gap:18px}
  .start-layout {gap:14px;grid-template-columns:minmax(0,1.8fr) minmax(250px,1fr)}
  .demo {padding:20px}
  .sheet-body {font-size:13px}
  .selected .sheet-body {display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px}
  .file-info {padding-left:7px}
}
@media(max-width:720px){
  .start-layout {grid-template-columns:minmax(0,1fr)}
  .intro {font-size:14px;margin:5px 0 16px}
  .inputs {padding:16px;gap:16px}
  .drop-zone {min-height:208px;padding:18px 10px;gap:6px}
  .drop-zone strong {font-size:16px}
  .drop-zone .primary {margin-top:8px}
  .cloud {width:32px;height:32px;margin-bottom:3px}
  .sheet-body {gap:10px}
  .sheet-body .outline {font-size:13px;min-width:0;padding:0 12px}
  .demo {flex-direction:row-reverse;align-items:center;justify-content:space-between;gap:4px;padding:18px}
  .demo h3 {font-size:16px}
  .demo p {font-size:13px;margin:5px 0 12px}
  .demo .outline {font-size:13px;min-height:38px}
  .demo>svg {width:32%;max-width:165px}
  .privacy {font-size:12px;margin:14px 0;align-items:flex-start}
  .privacy svg {margin-top:2px}
}
@media(max-width:440px){
  .inputs {padding:14px;gap:12px}
  .sheet-body,.selected .sheet-body {display:flex;flex-direction:column;align-items:stretch;margin-top:2px}
  .sheet-body p {text-wrap:pretty}
  .demo {padding:16px}
  .demo>svg {width:31%}
}
@media(max-width:360px){
  .demo>svg {display:none}
  #photo-format,.sheet-title .link {font-size:12px}
  .sheet-title {gap:4px}
}
</style>
