<template>
  <span class="ring" :class="[`sev-${severity(score)}`, `ring--${size}`, { 'ring--dark': dark }]" :title="`${label}: ${fmt(score)} out of 10`">
    <svg viewBox="0 0 40 40" aria-hidden="true">
      <circle class="track" cx="20" cy="20" r="16" />
      <circle class="value" cx="20" cy="20" r="16" pathLength="100" :style="{ '--to': 100 - pct }" />
    </svg>
    <span class="num">{{ fmt(score) }}</span>
    <span class="sr-only">{{ label }} {{ fmt(score) }} out of 10</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { severity, fmt } from '../../data.js'

const props = defineProps({
  score: { type: Number, default: null },
  label: { type: String, default: 'Average score' },
  size: { type: String, default: 'md' },   // sm | md | lg
  dark: { type: Boolean, default: false },
})
const pct = computed(() => Math.max(0, Math.min(100, ((props.score ?? 0) / 10) * 100)))
</script>

<style scoped>
.ring { position: relative; display: inline-grid; flex: 0 0 auto; place-items: center; width: 52px; height: 52px; }
.ring--sm { width: 40px; height: 40px; }
.ring--lg { width: 92px; height: 92px; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; transform: rotate(-90deg); }
circle { fill: none; stroke-width: 3.4; }
.track { stroke: var(--color-slate-100); }
.ring--dark .track { stroke: rgba(255, 255, 255, .12); }
.value {
  stroke: var(--sev);
  stroke-linecap: round;
  stroke-dasharray: 100;
  stroke-dashoffset: 100;
  animation: fill 1.2s cubic-bezier(.22, 1, .36, 1) .2s forwards;
}
.ring--dark .value { stroke: var(--color-saffron); }
.num { position: relative; color: var(--color-midnight); font-size: .92rem; font-weight: 800; font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.ring--sm .num { font-size: .78rem; }
.ring--lg .num { font-size: 1.6rem; }
.ring--dark .num { color: var(--color-white); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

@keyframes fill { to { stroke-dashoffset: var(--to); } }
@media (prefers-reduced-motion: reduce) {
  .value { animation: none; stroke-dashoffset: var(--to); }
}
</style>
