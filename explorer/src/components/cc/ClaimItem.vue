<template>
  <article class="claim" :class="`sev-${severity(claim.score)}`">
    <span class="claim__dot" aria-hidden="true"></span>

    <header class="claim__head">
      <span class="claim__date" :title="claim.date_source ? `Date from ${claim.date_source}` : 'No date in the source file'">
        {{ formatDate(claim.date) || 'Undated' }}
      </span>
      <span class="score"><strong>{{ fmt(claim.score) }}</strong>/10</span>
      <span v-if="claim.red_flag" class="flag">Red flag</span>
      <span v-if="claim.slur" class="flag flag--slur">Slur</span>
      <span class="claim__no">#{{ index }}</span>
    </header>

    <blockquote class="claim__text">“{{ claim.sentence }}”</blockquote>

    <dl class="claim__class">
      <div v-if="claim.method"><dt>Method</dt><dd>{{ claim.method }}</dd></div>
      <div v-if="claim.topic"><dt>Topic</dt><dd>{{ claim.topic }}</dd></div>
      <div v-if="claim.categories?.length"><dt>Harm</dt><dd class="cats"><span v-for="c in claim.categories" :key="c">{{ c }}</span></dd></div>
      <div v-if="claim.reasoning"><dt>Flagged</dt><dd>{{ claim.reasoning }}</dd></div>
    </dl>

    <div v-if="claim.rebuttal" class="rebuttal" :class="{ open }">
      <button type="button" class="rebuttal__toggle" :aria-expanded="open" @click="open = !open">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3l8 4v5c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V7l8-4z" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M8.5 12l2.5 2.5 4.5-5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
        Rebuttal
        <svg class="chev" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </button>
      <div class="rebuttal__panel">
        <div>
          <p>{{ claim.rebuttal }}</p>
          <p v-if="claim.rebuttal_source" class="rebuttal__src">
            Source:
            <a v-if="isUrl(claim.rebuttal_source)" :href="claim.rebuttal_source" target="_blank" rel="noopener noreferrer">{{ host(claim.rebuttal_source) }}</a>
            <span v-else>{{ claim.rebuttal_source }}</span>
          </p>
        </div>
      </div>
    </div>

    <footer class="src">
      <span class="src__cat">{{ claim.doc_category || 'Source' }}<template v-if="claim.site"> · {{ claim.site }}</template></span>
      <a v-if="claim.doc_url" :href="claim.doc_url" target="_blank" rel="noopener noreferrer" class="src__title">{{ claim.doc_title || claim.source_file }}</a>
      <span v-else class="src__title">{{ claim.doc_title || claim.source_file }}</span>
      <span class="src__line">
        <template v-if="claim.doc_authors?.length">{{ claim.doc_authors.join(', ') }}</template>
        <template v-if="claim.doc_score != null"> · document score {{ fmt(claim.doc_score) }}/10</template>
        <template v-if="claim.claim_attribution?.length"> · attributed to {{ claim.claim_attribution.join(', ') }}</template>
      </span>
      <span class="src__file" :title="claim.source_path">{{ claim.source_file }} · ref {{ claim.key.split('::').at(-1) }}<template v-if="claim.date_source"> · date from {{ claim.date_source }}</template></span>
    </footer>
  </article>
</template>

<script setup>
import { ref } from 'vue'
import { severity, formatDate, fmt } from '../../data.js'

const props = defineProps({
  claim: { type: Object, required: true },
  index: { type: Number, default: 1 },
  startOpen: { type: Boolean, default: false },
})
const open = ref(props.startOpen)
const isUrl = s => /^https?:\/\//.test(s)
const host = s => { try { return new URL(s).hostname.replace(/^www\./, '') } catch { return s } }
</script>

<style scoped>
.claim {
  position: relative;
  display: grid;
  gap: 14px;
  padding: 22px 24px;
  border: 1px solid var(--color-slate-200);
  border-radius: var(--radius-card);
  background: var(--color-white);
  box-shadow: 0 2px 10px rgba(15, 23, 42, .04);
  transition: box-shadow .3s ease, border-color .3s ease;
}
.claim:hover { border-color: var(--color-slate-300); box-shadow: 0 12px 30px rgba(15, 23, 42, .08); }

/* timeline node, positioned on the list's rail */
.claim__dot {
  position: absolute;
  top: 26px;
  left: -33px;
  width: 14px;
  height: 14px;
  border: 3px solid var(--color-cloud);
  border-radius: 50%;
  background: var(--sev);
  box-shadow: 0 0 0 1px var(--sev);
}

.claim__head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; }
.claim__date { color: var(--color-midnight); font-size: .82rem; font-weight: 800; }
.score { padding: 2px 9px; border-radius: var(--radius-pill); background: var(--sev-wash); color: var(--sev); font-size: .72rem; font-weight: 700; }
.score strong { font-size: .9rem; font-weight: 800; }
.flag { padding: 3px 9px; border-radius: var(--radius-pill); background: var(--color-danger-wash); color: var(--color-danger-deep); font-size: .66rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
.flag--slur { background: var(--color-midnight); color: var(--color-white); }
.claim__no { margin-left: auto; color: var(--color-slate-300); font-size: .8rem; font-weight: 800; font-variant-numeric: tabular-nums; }

.claim__text { margin: 0; padding-left: 16px; border-left: 3px solid var(--color-saffron); color: var(--color-midnight); font-size: 1.04rem; font-weight: 500; line-height: 1.65; }

.claim__class { display: grid; gap: 6px; margin: 0; font-size: .85rem; line-height: 1.55; }
.claim__class div { display: grid; grid-template-columns: 74px minmax(0, 1fr); gap: 10px; }
.claim__class dt { padding-top: 2px; color: var(--color-slate-400); font-size: .64rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
.claim__class dd { margin: 0; color: var(--color-slate-700); }
.cats { display: flex; flex-wrap: wrap; gap: 6px; }
.cats span { padding: 1px 9px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-pill); color: var(--color-slate-600); font-size: .74rem; font-weight: 700; }

.rebuttal { border: 1px solid #bbf7d0; border-radius: var(--radius-lg); background: #f0fdf4; }
.rebuttal__toggle { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 44px; padding: 10px 14px; border: 0; background: none; color: #166534; font: inherit; font-size: .88rem; font-weight: 800; cursor: pointer; }
.chev { margin-left: auto; transition: transform .35s cubic-bezier(.22, 1, .36, 1); }
.rebuttal.open .chev { transform: rotate(180deg); }
.rebuttal__panel { display: grid; grid-template-rows: 0fr; transition: grid-template-rows .45s cubic-bezier(.22, 1, .36, 1); }
.rebuttal.open .rebuttal__panel { grid-template-rows: 1fr; }
.rebuttal__panel > div { overflow: hidden; }
.rebuttal p { margin: 0; padding: 0 16px 14px; color: #14532d; font-size: .9rem; line-height: 1.65; }
.rebuttal__src { font-size: .8rem !important; }
.rebuttal__src a { color: #15803d; font-weight: 700; word-break: break-all; }

.src { display: grid; gap: 3px; padding-top: 14px; border-top: 1px dashed var(--color-slate-200); }
.src__cat { color: var(--color-saffron-ink); font-size: .64rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
.src__title { color: var(--color-midnight); font-size: .92rem; font-weight: 700; line-height: 1.4; text-decoration: none; overflow-wrap: anywhere; }
a.src__title:hover { color: var(--color-saffron-action); text-decoration: underline; }
.src__line { color: var(--color-slate-500); font-size: .8rem; }
.src__file { overflow: hidden; color: var(--color-slate-400); font-size: .74rem; text-overflow: ellipsis; white-space: nowrap; }

@media (max-width: 640px) {
  .claim { padding: 18px; }
  .claim__dot { left: -27px; width: 12px; height: 12px; }
  .claim__class div { grid-template-columns: 1fr; gap: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .chev, .rebuttal__panel { transition: none; }
}
</style>
