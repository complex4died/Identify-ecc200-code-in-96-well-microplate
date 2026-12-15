<script setup>
import { computed } from 'vue'
const props = defineProps({ photo:Object, well:Object })
const placement = computed(() => {
  const { photo:p, well:w } = props
  const size = p.radius * 1.66
  return {
    width: p.width / size * 100 + '%',
    left:(.5 - w.cx / size) * 100 + '%',
    top:(.5 - w.cy / size) * 100 + '%'
  }
})
</script>
<template>
  <div class="crop"><img :src="photo.preview" :style="placement" :alt="well.name+' 局部原图'" draggable="false"></div>
</template>
<style scoped>
.crop { background:#e9eef1; border-radius:9px; overflow:hidden; position:relative; aspect-ratio:1; }
img { position:absolute; max-width:none; height:auto }
</style>
