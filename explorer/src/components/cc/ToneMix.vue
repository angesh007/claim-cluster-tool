<template>
  <div class="tm" :class="{ 'tm--dark': dark }">
    <div class="tm__track" role="img" :aria-label="label">
      <span
        v-for="(p, i) in parts"
        :key="p.key"
        :style="{ flexGrow: p.n, background: p.color, '--d': `${i * 80}ms` }"
        :title="`${p.label}: ${p.n} (${p.pct}%)`"
      ></span>
    </div>
    <ul v-if="legend" class="tm__legend">
      <li v-for="p in parts" :key="p.key">
        <i :style="{ background: p.color }" aria-hidden="true"></i>{{ p.label }} <strong>{{ p.pct }}%</strong>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { TONES } from '../../data.js'

const props = defineProps({
  mix: { type: Object, default: () => ({}) },
  legend: { type: Boolean, default: false },
  dark: { type: Boolean, default: false },
})

const total = computed(() => Object.values(props.mix).reduce((a, b) => a + (b || 0), 0))
const parts = computed(() => TONES
  .map(t => ({ ...t, n: props.mix[t.key] || 0 }))
  .filter(p => p.n)
  .map(p => ({ ...p, pct: Math.round((p.n / Math.max(1, total.value)) * 100) })))
const label = computed(() => `Tone mix: ${parts.value.map(p => `${p.label} ${p.pct}%`).join(', ') || 'not classified'}`)
</script>

<style scoped>
.tm__track { display: flex; gap: 2px; height: 8px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.tm--dark .tm__track { background: rgba(255, 255, 255, .1); }
.tm__track span { min-width: 4px; transform-origin: left; animation: grow .8s cubic-bezier(.22, 1, .36, 1) var(--d) both; }
.tm__legend { display: flex; flex-wrap: wrap; gap: 6px 14px; margin: 10px 0 0; padding: 0; list-style: none; color: var(--color-slate-600); font-size: .78rem; font-weight: 600; }
.tm--dark .tm__legend { color: rgba(255, 255, 255, .72); }
.tm__legend li { display: inline-flex; align-items: center; gap: 6px; }
.tm__legend i { width: 9px; height: 9px; border-radius: 3px; }
.tm__legend strong { color: var(--color-midnight); font-variant-numeric: tabular-nums; }
.tm--dark .tm__legend strong { color: var(--color-white); }
@keyframes grow { from { transform: scaleX(0); } }
@media (prefers-reduced-motion: reduce) { .tm__track span { animation: none; } }
</style>
