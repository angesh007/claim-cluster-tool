<template>
  <span class="count">{{ shown }}</span>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  decimals: { type: Number, default: 0 },
  duration: { type: Number, default: 1100 },
})

const current = ref(0)
let raf = 0
const shown = computed(() => current.value.toFixed(props.decimals))

function run(from, to) {
  cancelAnimationFrame(raf)
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { current.value = to; return }
  const t0 = performance.now()
  const tick = now => {
    const p = Math.min(1, (now - t0) / props.duration)
    const eased = 1 - (1 - p) ** 4
    current.value = from + (to - from) * eased
    if (p < 1) raf = requestAnimationFrame(tick)
  }
  raf = requestAnimationFrame(tick)
}

onMounted(() => run(0, props.value ?? 0))
watch(() => props.value, (to, from) => run(from ?? 0, to ?? 0))
onBeforeUnmount(() => cancelAnimationFrame(raf))
</script>

<style scoped>
.count { font-variant-numeric: tabular-nums; }
</style>
