<template>
  <figure class="trend" :class="[`trend--${tone}`, { 'trend--axis': axis }]">
    <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" :aria-label="ariaLabel">
      <defs>
        <linearGradient :id="gid" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" class="stop-a" />
          <stop offset="100%" class="stop-b" />
        </linearGradient>
      </defs>
      <g v-if="axis" class="grid">
        <line v-for="g in 3" :key="g" x1="0" :x2="W" :y1="(H - PAD) * (g / 3)" :y2="(H - PAD) * (g / 3)" />
      </g>
      <path class="area" :d="area" :fill="`url(#${gid})`" />
      <path class="line" :d="line" pathLength="1" vector-effect="non-scaling-stroke" />
    </svg>
    <span
      v-if="last"
      class="pulse"
      :style="{ left: `${(last.x / W) * 100}%`, top: `${(last.y / H) * 100}%` }"
      aria-hidden="true"
    ></span>
    <figcaption v-if="axis" class="axis">
      <span v-for="(y, i) in labels" :key="y" :class="{ on: values[i] }">
        <strong v-if="values[i]">{{ values[i] }}</strong>
        <template v-if="values[i] || i === 0 || i === labels.length - 1">{{ narrow ? `'${y.slice(2)}` : y }}</template>
      </span>
    </figcaption>
  </figure>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  values: { type: Array, default: () => [] },
  labels: { type: Array, default: () => [] },
  tone: { type: String, default: 'light' },   // light | dark
  axis: { type: Boolean, default: false },
  height: { type: Number, default: 48 },
  narrow: { type: Boolean, default: false },  // 2-digit year labels
})

const W = 300
const PAD = 4
const H = computed(() => props.height)
const gid = `tl-${Math.random().toString(36).slice(2, 9)}`

const pts = computed(() => {
  const n = props.values.length
  const max = Math.max(1, ...props.values)
  return props.values.map((v, i) => ({
    x: n === 1 ? W / 2 : (i / (n - 1)) * W,
    y: PAD + (1 - v / max) * (H.value - PAD * 2),
  }))
})

// Monotone-ish smoothing: cubic segments with horizontal tangents.
const line = computed(() => pts.value.reduce((d, p, i, a) => {
  if (!i) return `M${p.x},${p.y}`
  const prev = a[i - 1]
  const mx = (prev.x + p.x) / 2
  return `${d} C${mx},${prev.y} ${mx},${p.y} ${p.x},${p.y}`
}, ''))
const area = computed(() => (pts.value.length ? `${line.value} L${W},${H.value} L0,${H.value} Z` : ''))

const last = computed(() => {
  for (let i = props.values.length - 1; i >= 0; i--) if (props.values[i]) return pts.value[i]
  return null
})

const ariaLabel = computed(() => {
  const on = props.labels.map((l, i) => [l, props.values[i]]).filter(([, v]) => v)
  return on.length ? `Dated claims per year: ${on.map(([l, v]) => `${l} ${v}`).join(', ')}` : 'No dated claims'
})
</script>

<style scoped>
.trend { position: relative; margin: 0; }
svg { display: block; width: 100%; height: v-bind('`${height}px`'); overflow: visible; }

.stop-a { stop-color: var(--color-saffron); stop-opacity: .38; }
.stop-b { stop-color: var(--color-saffron); stop-opacity: 0; }
.trend--dark .stop-a { stop-opacity: .45; }

.line {
  fill: none;
  stroke: var(--color-saffron-action);
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
  animation: draw 1.4s cubic-bezier(.22, 1, .36, 1) .15s forwards;
}
.trend--dark .line { stroke: var(--color-saffron); }
.area { opacity: 0; animation: fade .9s ease .55s forwards; }
.grid line { stroke: var(--color-slate-200); stroke-dasharray: 2 4; }
.trend--dark .grid line { stroke: rgba(255, 255, 255, .1); }

.pulse {
  position: absolute;
  width: 8px;
  height: 8px;
  margin: -4px 0 0 -4px;
  border-radius: 50%;
  background: var(--color-saffron);
  box-shadow: 0 0 0 0 rgba(255, 153, 51, .55);
  opacity: 0;
  animation: fade .3s ease 1.3s forwards, ping 2.2s ease-out 1.6s infinite;
}

.axis { display: flex; margin-top: 8px; }
.axis span { flex: 1; display: grid; justify-items: center; color: var(--color-slate-400); font-size: .68rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.axis span.on { color: var(--color-slate-600); }
.axis strong { color: var(--color-midnight); font-size: .8rem; }
.trend--dark .axis span { color: rgba(255, 255, 255, .35); }
.trend--dark .axis span.on { color: rgba(255, 255, 255, .7); }
.trend--dark .axis strong { color: var(--color-white); }

@keyframes draw { to { stroke-dashoffset: 0; } }
@keyframes fade { to { opacity: 1; } }
@keyframes ping {
  0% { box-shadow: 0 0 0 0 rgba(255, 153, 51, .55); }
  80%, 100% { box-shadow: 0 0 0 10px rgba(255, 153, 51, 0); }
}

@media (max-width: 640px) {
  .axis span { font-size: .56rem; }
  .axis strong { font-size: .66rem; }
}
@media (prefers-reduced-motion: reduce) {
  .line { animation: none; stroke-dashoffset: 0; }
  .area, .pulse { animation: none; opacity: 1; }
}
</style>
