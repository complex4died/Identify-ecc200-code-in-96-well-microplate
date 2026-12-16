<script setup>
import Crop from './Crop.vue'
import {clues} from './review.js'
import {issues,labels} from './plate.js'
defineProps({photo:Object,well:Object,mapping:Object,disabled:Boolean})
const emit=defineEmits(['choose'])
</script>
<template>
  <div class="evidence">
    <figure v-for="(item,i) in (well.extra ? [well,well.extra] : [well])" :key="i">
      <Crop :photo="i?photo.supplement:photo" :well="item" :class="{rotated:i && photo.supplement.flipped}"/>
      <figcaption>
        <b>{{i?'补拍':'原图'}}{{i&&item.name!==well.name?' '+item.name:''}}</b>
        <span>{{item.state==='unread' && item.hint==='possible_label'?'疑似有标签':issues[item.state]||labels[item.state]}}</span>
        <button v-for="id in clues(item)" :key="id" type="button" class="link" :disabled="disabled"
          @click="emit('choose',id)">{{mapping?.byCode.has(id)?mapping.byCode.get(id)+' · ':''}}{{id}}</button>
      </figcaption>
    </figure>
  </div>
</template>
<style scoped>
.evidence {display:flex;gap:10px;align-items:start;justify-content:center;min-width:0}
figure {flex:1;display:grid;justify-items:center;margin:0;gap:8px;min-width:0;text-align:center}
.crop {width:100%;max-width:144px}
.rotated {transform:rotate(180deg)}
figcaption {font-size:12px;color:#536579;line-height:1.55;overflow-wrap:anywhere;max-width:100%;min-width:0}
b{color:var(--text);margin-right:4px;font-weight:600}
button {display:block;width:100%;overflow-wrap:anywhere}
button:disabled {opacity:1;color:var(--text)}
</style>
