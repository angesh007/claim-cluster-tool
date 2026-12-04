<template>
  <div class="sp">
    <div class="sp__head">
      <span class="tone" :style="{ '--tone': tone.color }">
        <i aria-hidden="true"></i>{{ tone.label }}
      </span>
      <span class="intensity" :title="`Intensity ${s.intensity} of 3`">
        <span v-for="n in 3" :key="n" :class="{ on: n <= s.intensity }" :style="{ '--tone': tone.color, '--d': `${n * 120}ms` }" aria-hidden="true"></span>
        {{ INTENSITY_LABEL[s.intensity] }}
      </span>
    </div>

    <p class="sp__summary">{{ s.summary }}</p>

    <dl class="sp__kv">
      <div><dt>Emotion</dt><dd>{{ EMOTION_LABEL[s.emotion] || s.emotion }}</dd></div>
      <div><dt>Voice</dt><dd>{{ VOICE_LABEL[s.voice] || s.voice }}</dd></div>
    </dl>

    <h4>Tone across {{ s.claims }} claim{{ s.claims === 1 ? '' : 's' }}</h4>
    <ToneMix :mix="s.tone_mix" legend />

    <p class="sp__foot">{{ s.model }} · {{ s.confidence }} confidence</p>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import ToneMix from './ToneMix.vue'
import { toneInfo, EMOTION_LABEL, VOICE_LABEL, INTENSITY_LABEL } from '../../data.js'

const props = defineProps({ s: { type: Object, required: true } })
const tone = computed(() => toneInfo(props.s.tone))
</script>

<style scoped>
.sp { display: grid; gap: 12px; }
.sp__head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.tone {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 12px 4px 10px;
  border: 1px solid color-mix(in srgb, var(--tone) 35%, transparent);
  border-radius: var(--radius-pill);
  background: color-mix(in srgb, var(--tone) 10%, white);
  color: var(--tone);
  font-size: .86rem;
  font-weight: 800;
}
.tone i { width: 8px; height: 8px; border-radius: 50%; background: var(--tone); }
.intensity { display: inline-flex; align-items: center; gap: 3px; color: var(--color-slate-500); font-size: .74rem; font-weight: 700; }
.intensity span { width: 6px; height: 14px; margin-right: 1px; border-radius: 2px; background: var(--color-slate-200); }
.intensity span.on { background: var(--tone); animation: pop .5s cubic-bezier(.22, 1, .36, 1) var(--d) both; }
.intensity span:last-of-type { margin-right: 6px; }
.sp__summary { margin: 0; color: var(--color-slate-700); font-size: .86rem; line-height: 1.55; }
.sp__kv { display: grid; gap: 6px; margin: 0; font-size: .82rem; }
.sp__kv div { display: grid; grid-template-columns: 70px minmax(0, 1fr); gap: 8px; }
.sp__kv dt { color: var(--color-slate-400); font-weight: 700; }
.sp__kv dd { margin: 0; color: var(--color-slate-700); font-weight: 600; }
h4 { margin: 4px 0 0; color: var(--color-slate-500); font-size: .66rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
.sp__foot { margin: 0; color: var(--color-slate-400); font-size: .72rem; }
@keyframes pop { from { transform: scaleY(0); } }
@media (prefers-reduced-motion: reduce) { .intensity span.on { animation: none; } }
</style>
