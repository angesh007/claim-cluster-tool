<template>
  <div class="sevbar">
    <div class="sevbar__track" role="img" :aria-label="label">
      <span
        v-for="s in parts"
        :key="s.key"
        :class="`sev-${s.key}`"
        :style="{ flexGrow: s.n }"
        :title="`${s.name}: ${s.n}`"
      ></span>
    </div>
    <div v-if="legend" class="sevbar__legend">
      <span v-for="s in parts" :key="s.key" :class="`sev-${s.key}`">
        <i aria-hidden="true"></i>{{ s.name }} <strong>{{ s.n }}</strong>
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  mix: { type: Object, default: () => ({}) },
  legend: { type: Boolean, default: false },
})

const ORDER = [['low', 'Low 2–4'], ['medium', 'Medium 5'], ['high', 'High 6–7'], ['severe', 'Severe 8+']]
const parts = computed(() => ORDER.map(([key, name]) => ({ key, name, n: props.mix[key] || 0 })).filter(p => p.n))
const label = computed(() => `Claim severity: ${parts.value.map(p => `${p.name} ${p.n}`).join(', ')}`)
</script>

<style scoped>
.sevbar__track { display: flex; gap: 2px; height: 8px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.sevbar__track span { min-width: 4px; background: var(--sev); }
.sevbar__legend { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; color: var(--color-slate-600); font-size: .78rem; font-weight: 600; }
.sevbar__legend span { display: inline-flex; align-items: center; gap: 6px; }
.sevbar__legend i { width: 9px; height: 9px; border-radius: 3px; background: var(--sev); }
.sevbar__legend strong { color: var(--color-midnight); font-variant-numeric: tabular-nums; }
</style>
