<template>
  <button type="button" class="theme" @click="$emit('open', tag.tag)">
    <span class="theme__glow" aria-hidden="true"></span>

    <span class="theme__top">
      <span class="theme__rank">{{ String(rank).padStart(2, '0') }}</span>
      <span v-if="tag.momentum.recent" class="momentum" :title="`${tag.momentum.recent} of ${tag.momentum.dated} dated claims since ${recentFrom}`">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 16l6-6 4 4 6-7M14 7h6v6" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
        {{ tag.momentum.recent }} since {{ recentFrom }}
      </span>
      <span v-else class="momentum momentum--flat">No recent dates</span>
    </span>

    <span class="theme__body">
      <span class="theme__copy">
        <span class="theme__label">{{ tag.label }}</span>
        <span class="theme__blurb">{{ tag.blurb }}</span>
      </span>
      <ScoreRing :score="tag.scoreAvg" label="Average claim score" />
    </span>

    <span class="theme__nums">
      <span class="big"><CountUp :value="tag.claimCount" /><small>claims</small></span>
      <span><strong>{{ tag.clusters.length }}</strong> clusters</span>
      <span><strong>{{ tag.sourceCount }}</strong> sources</span>
    </span>

    <span class="share" aria-hidden="true"><i :style="{ '--w': `${share * 100}%` }"></i></span>

    <TrendLine :values="series" :labels="years" :height="44" />

    <span class="theme__foot">
      <span>{{ years[0] }}</span>
      <span class="theme__cta">View clusters <span aria-hidden="true">→</span></span>
      <span>{{ years.at(-1) }}</span>
    </span>
  </button>
</template>

<script setup>
import { computed } from 'vue'
import ScoreRing from './ScoreRing.vue'
import CountUp from './CountUp.vue'
import TrendLine from './TrendLine.vue'

const props = defineProps({
  tag: { type: Object, required: true },
  rank: { type: Number, default: 1 },
  years: { type: Array, default: () => [] },
  maxClaims: { type: Number, default: 1 },
  recentFrom: { type: String, default: '' },
})
defineEmits(['open'])

const series = computed(() => props.years.map(y => props.tag.years[y] || 0))
const share = computed(() => props.tag.claimCount / Math.max(1, props.maxClaims))
</script>

<style scoped>
.theme {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 100%;
  overflow: hidden;
  padding: 22px 22px 18px;
  border: 1px solid var(--color-slate-200);
  border-radius: var(--radius-card);
  background: var(--color-white);
  box-shadow: var(--shadow-card);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: transform .35s cubic-bezier(.22, 1, .36, 1), box-shadow .35s ease, border-color .35s ease;
}
.theme::before {
  position: absolute;
  top: 0;
  left: 22px;
  width: 36px;
  height: 3px;
  border-radius: 0 0 3px 3px;
  background: linear-gradient(90deg, var(--color-saffron), var(--color-india-green));
  content: "";
  transition: width .45s cubic-bezier(.22, 1, .36, 1);
}
.theme:hover, .theme:focus-visible { transform: translateY(-4px); border-color: var(--color-saffron-border); box-shadow: 0 18px 40px rgba(15, 23, 42, .12); }
.theme:hover::before, .theme:focus-visible::before { width: calc(100% - 44px); }

.theme__glow {
  position: absolute;
  top: -60px;
  right: -60px;
  width: 180px;
  height: 180px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(255, 153, 51, .16), transparent 70%);
  opacity: 0;
  transition: opacity .4s ease, transform .6s ease;
  pointer-events: none;
}
.theme:hover .theme__glow { opacity: 1; transform: translate(-20px, 20px); }

.theme__top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.theme__rank { color: var(--color-slate-300); font-size: 1.3rem; font-weight: 800; letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
.momentum {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
  background: #ecfdf3;
  color: #15803d;
  font-size: .7rem;
  font-weight: 800;
  white-space: nowrap;
}
.momentum--flat { background: var(--color-slate-100); color: var(--color-slate-500); }

.theme__body { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.theme__copy { display: grid; gap: 4px; min-width: 0; }
.theme__label { color: var(--color-midnight); font-size: 1.12rem; font-weight: 800; line-height: 1.25; letter-spacing: -.015em; }
.theme__blurb { color: var(--color-slate-500); font-size: .84rem; line-height: 1.5; }

.theme__nums { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 14px; color: var(--color-slate-500); font-size: .8rem; font-weight: 600; }
.theme__nums strong { color: var(--color-midnight); font-variant-numeric: tabular-nums; }
.big { display: flex; flex-basis: 100%; align-items: baseline; gap: 6px; color: var(--color-midnight); font-size: 2rem; font-weight: 800; line-height: 1; letter-spacing: -.035em; }
.big small { color: var(--color-slate-500); font-size: .78rem; font-weight: 700; letter-spacing: 0; }

.share { display: block; height: 4px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.share i { display: block; width: var(--w); height: 100%; border-radius: inherit; background: linear-gradient(90deg, var(--color-saffron), var(--color-saffron-action)); transform-origin: left; animation: grow 1s cubic-bezier(.22, 1, .36, 1) .2s both; }

.theme__foot { display: flex; align-items: center; justify-content: space-between; color: var(--color-slate-400); font-size: .68rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.theme__cta { color: var(--color-saffron-action); font-size: .78rem; font-weight: 800; opacity: .0; transform: translateY(4px); transition: opacity .3s ease, transform .3s ease; }
.theme:hover .theme__cta, .theme:focus-visible .theme__cta { opacity: 1; transform: none; }
.theme__cta span { display: inline-block; transition: transform .3s ease; }
.theme:hover .theme__cta span { transform: translateX(4px); }

@keyframes grow { from { transform: scaleX(0); } }
@media (hover: none) { .theme__cta { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) {
  .theme, .theme::before, .theme__glow, .theme__cta { transition: none; }
  .share i { animation: none; }
}
</style>
