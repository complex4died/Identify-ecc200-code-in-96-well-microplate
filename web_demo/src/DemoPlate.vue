<template>
  <svg viewBox="0 0 320 196" aria-hidden="true" fill="none">
    <defs>
      <pattern id="guide" width="14" height="14" patternUnits="userSpaceOnUse">
        <circle cx="7" cy="7" r=".92" fill="#abd2c9"/>
      </pattern>
      <g id="well" stroke-width=".9">
        <circle r="5.6" fill="currentColor" stroke="#5caaa0"/>
        <path d="M-4.4 1a4.6 4.6 0 0 1 8.8-2" stroke="#1a7069"/>
        <circle r="3.7" fill="#f4fffb" opacity=".53"/>
      </g>
    </defs>
    <rect x="3" y="3" width="314" height="190" fill="url(#guide)" opacity=".65"/>
    <g stroke-linejoin="round" stroke-width="1.25">
      <g transform="matrix(1.05 .404 -.82 .54 115 19)">
        <rect x="25" y="32" width="174" height="118" rx="8" fill="#a6cfc7" opacity=".38"/>
      </g>
      <path d="M18 81v18q0 4 6 6l169 65q8 3 15-1l85-56q5-3 5-7V88Z" fill="#abdcd2" stroke="#338b81"/>
      <path d="M201 153v18l7-2 85-56q5-3 5-7V88Z" fill="#76beb3" stroke="#338b81"/>
      <path d="M25 99l166 64m18-1 82-54" stroke="#e4fbf5"/>
      <g transform="matrix(1.05 .404 -.82 .54 115 19)">
        <rect width="174" height="118" rx="8" fill="#fbfffe" stroke="#287f76" stroke-width="1.65"/>
        <g v-for="r in 8" :key="r" :transform="'translate(10 '+(10+14*(r-1))+')'">
          <use v-for="c in 12" :key="c" href="#well" :x="14*(c-1)"
            :color="r===8 && c>6 ? '#f1f8f6' : '#94d4c5'"/>
        </g>
        <circle cx="10" cy="10" r="6" fill="#007766" stroke="#056156"/>
        <circle cx="10" cy="10" r="3" fill="#56e8c5"/>
      </g>
      <path d="M116 28 89 13H69" stroke="#087c6a" stroke-linecap="round"/>
      <rect x="34" y="1" width="36" height="24" rx="5" fill="#087c6a"/>
      <text x="52" y="18" font-size="14" font-weight="600" fill="white" text-anchor="middle">A1</text>
    </g>
  </svg>
</template>

<style scoped>
svg {width:100%;height:auto}
</style>
