<template>
  <button type="button" class="row" :class="`sev-${severity(cluster.scoreAvg)}`" @click="$emit('open', cluster.id)">
    <span class="row__rank">{{ String(rank).padStart(2, '0') }}</span>

    <span class="row__main">
      <span class="row__meta">
        <span class="row__id">{{ cluster.id }}</span>
        <span v-if="tone" class="row__tone" :style="{ '--tone': tone.color }" :title="`Sentiment: ${tone.label}, intensity ${cluster.sentiment.intensity}/3`">
          <i aria-hidden="true"></i>{{ tone.label }}
        </span>
        <span v-for="t in otherTags" :key="t" class="row__tag">{{ tagLabel(t) }}</span>
      </span>
      <span class="row__name">{{ cluster.name }}</span>
      <span class="row__quote">“{{ quote }}”</span>
    </span>

    <span class="row__stats">
      <span class="vol">
        <span class="vol__num"><strong>{{ cluster.claims.length }}</strong> claims · {{ cluster.files }} sources</span>
        <span class="vol__bar" aria-hidden="true"><i :style="{ '--w': `${(cluster.claims.length / maxClaims) * 100}%` }"></i></span>
      </span>
      <TrendLine class="row__trend" :values="series" :labels="years" :height="30" />
    </span>

    <ScoreRing :score="cluster.scoreAvg" label="Average claim score" />
    <span class="row__go" aria-hidden="true">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M9 6l6 6-6 6" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </span>
  </button>
</template>

<script setup>
import { computed } from 'vue'
import ScoreRing from './ScoreRing.vue'
import TrendLine from './TrendLine.vue'
import { severity, tagLabel, toneInfo } from '../../data.js'

const props = defineProps({
  cluster: { type: Object, required: true },
  rank: { type: Number, default: 1 },
  years: { type: Array, default: () => [] },
  maxClaims: { type: Number, default: 1 },
  currentTag: { type: String, default: '' },
})
defineEmits(['open'])

const tone = computed(() => (props.cluster.sentiment ? toneInfo(props.cluster.sentiment.tone) : null))
const otherTags = computed(() => props.cluster.tags.filter(t => t !== props.currentTag))
const series = computed(() => props.years.map(y => props.cluster.years[y] || 0))
const quote = computed(() => {
  const texts = props.cluster.claims.map(x => x.sentence)
  const best = texts.reduce((a, b) => (b.length > a.length ? b : a), texts[0] || '')
  return best.length > 180 ? `${best.slice(0, 177).trimEnd()}…` : best
})
</script>

<style scoped>
.row {
  position: relative;
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) 220px auto 24px;
  align-items: center;
  gap: 18px;
  width: 100%;
  padding: 18px 20px 18px 18px;
  border: 1px solid var(--color-slate-200);
  border-radius: var(--radius-card);
  background: var(--color-white);
  box-shadow: 0 2px 10px rgba(15, 23, 42, .04);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: transform .3s cubic-bezier(.22, 1, .36, 1), box-shadow .3s ease, border-color .3s ease;
}
.row::before {
  position: absolute;
  top: 14px;
  bottom: 14px;
  left: 0;
  width: 4px;
  border-radius: 0 4px 4px 0;
  background: var(--sev);
  content: "";
  transition: top .3s ease, bottom .3s ease;
}
.row:hover, .row:focus-visible { transform: translateX(4px); border-color: var(--color-saffron-border); box-shadow: 0 12px 30px rgba(15, 23, 42, .1); }
.row:hover::before { top: 0; bottom: 0; }

.row__rank { color: var(--color-slate-300); font-size: 1.5rem; font-weight: 800; letter-spacing: -.04em; font-variant-numeric: tabular-nums; }
.row__main { display: grid; gap: 4px; min-width: 0; }
.row__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.row__id { color: var(--color-slate-400); font-size: .7rem; font-weight: 800; letter-spacing: .1em; }
.row__tone { display: inline-flex; align-items: center; gap: 5px; padding: 1px 8px; border-radius: var(--radius-pill); background: color-mix(in srgb, var(--tone) 12%, white); color: var(--tone); font-size: .68rem; font-weight: 800; }
.row__tone i { width: 6px; height: 6px; border-radius: 50%; background: var(--tone); }
.row__tag { padding: 1px 8px; border-radius: var(--radius-pill); background: var(--color-slate-100); color: var(--color-slate-600); font-size: .68rem; font-weight: 700; }
.row__name { color: var(--color-midnight); font-size: 1.04rem; font-weight: 800; line-height: 1.3; letter-spacing: -.012em; }
.row__quote { display: -webkit-box; overflow: hidden; color: var(--color-slate-500); font-size: .84rem; line-height: 1.55; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }

.row__stats { display: grid; gap: 8px; }
.vol { display: grid; gap: 5px; }
.vol__num { color: var(--color-slate-500); font-size: .76rem; font-weight: 600; }
.vol__num strong { color: var(--color-midnight); font-size: .92rem; font-variant-numeric: tabular-nums; }
.vol__bar { height: 4px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.vol__bar i { display: block; width: var(--w); height: 100%; border-radius: inherit; background: var(--sev); transform-origin: left; animation: grow .9s cubic-bezier(.22, 1, .36, 1) .25s both; }

.row__go { display: grid; place-items: center; color: var(--color-slate-300); transition: color .3s ease, transform .3s ease; }
.row:hover .row__go { color: var(--color-saffron-action); transform: translateX(3px); }

@keyframes grow { from { transform: scaleX(0); } }

@media (max-width: 900px) {
  .row { grid-template-columns: 34px minmax(0, 1fr) auto; gap: 12px 14px; }
  .row__rank { font-size: 1.2rem; align-self: start; }
  .row__stats { grid-column: 2 / -1; grid-row: 2; }
  .row__go { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .row, .row::before, .row__go { transition: none; }
  .vol__bar i { animation: none; }
}
</style>
