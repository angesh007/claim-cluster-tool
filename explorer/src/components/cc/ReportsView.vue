<template>
  <div class="rv">
    <!-- ───────────── hero ───────────── -->
    <header class="hero">
      <div class="hero__inner wrap">
        <TricolorAccent />
        <div class="hero__top">
          <div>
            <h1>Narrative <em>Reports</em></h1>
            <p class="lede">{{ ledes[type] }}</p>
          </div>
          <div class="seg seg--dark" role="group" aria-label="Report type">
            <button v-for="t in types" :key="t.key" type="button" :class="{ on: type === t.key }" :aria-pressed="type === t.key" @click="setType(t.key)">{{ t.label }}</button>
          </div>
        </div>

        <p v-if="error" class="err" role="alert">{{ error }}</p>

        <div v-if="periods.length" class="strip" :aria-label="`${type} report periods`">
          <div class="strip__head">
            <span>{{ type === 'monthly' ? 'Claims per publication month' : 'Claims per publication ' + (type === 'weekly' ? 'week' : 'day') }}</span>
            <span class="strip__nav">
              <button type="button" :disabled="pos <= 0" aria-label="Previous period" @click="step(-1)">‹</button>
              <select v-model="period" aria-label="Choose period">
                <option v-for="p in [...periods].reverse()" :key="p.period" :value="p.period">{{ label(p.period) }} · {{ p.claims }}</option>
              </select>
              <button type="button" :disabled="pos >= periods.length - 1" aria-label="Next period" @click="step(1)">›</button>
            </span>
          </div>
          <div ref="stripEl" class="strip__bars">
            <button
              v-for="(p, i) in periods"
              :key="p.period"
              type="button"
              class="bar"
              :class="{ on: p.period === period, 'has-narr': p.has_narrative }"
              :style="{ '--h': `${Math.max(4, (p.claims / stripMax) * 100)}%`, '--d': `${Math.min(i, 40) * 12}ms` }"
              :title="`${label(p.period)}: ${p.claims} claims${p.has_narrative ? ' · narrative' : ''}`"
              @click="period = p.period"
            ><i></i></button>
          </div>
          <div class="strip__ends"><span>{{ label(periods[0].period) }}</span><span v-if="type === 'monthly'" class="legend"><i></i> has narrative</span><span>{{ label(periods.at(-1).period) }}</span></div>
        </div>
      </div>
    </header>

    <!-- ───────────── body ───────────── -->
    <div class="body wrap">
      <div v-if="loading && !report" class="skeleton" aria-hidden="true"></div>

      <Transition name="swap" mode="out-in">
        <div v-if="report" :key="`${type}:${report.period}`">
          <div class="kpis">
            <div v-for="(k, i) in kpis" :key="k.label" class="kpi rise" :style="{ '--d': `${i * 60}ms` }">
              <span class="kpi__label">{{ k.label }}</span>
              <strong class="kpi__val"><CountUp :value="k.value ?? 0" :decimals="k.decimals || 0" /></strong>
              <span class="delta" :class="deltaClass(k.move)">
                <template v-if="k.move.prev == null && k.move.cur == null">—</template>
                <template v-else>{{ arrow(k.move.diff) }} {{ fmtDiff(k.move, k.decimals) }}</template>
                <small>vs {{ label(report.previous_period) }}</small>
              </span>
            </div>
          </div>

          <p class="basis">
            <strong>{{ label(report.period) }}</strong> · grouped by {{ report.date_basis }}
            <template v-if="report.type === 'monthly'"> · {{ report.coverage.claims_with_month }} of {{ report.coverage.claims_total }} claims in the corpus have a publication month</template>
            <template v-else-if="report.coverage"> · {{ report.coverage.claims_day_precise }} of {{ report.coverage.claims_total }} claims in the corpus have an exact publication day; the rest appear only in monthly reports</template>
          </p>

          <!-- narrative (monthly) -->
          <section v-if="report.type === 'monthly'" class="narr rise" style="--d: 120ms" aria-labelledby="narr-h">
            <template v-if="report.narrative?.summary">
              <p class="eyebrow">Narrative trend · {{ report.narrative.model }}</p>
              <h2 id="narr-h" class="narr__headline">{{ report.narrative.headline }}</h2>
              <div class="narr__grid">
                <div class="narr__summary">
                  <p v-for="(para, i) in paras(report.narrative.summary)" :key="i">{{ para }}</p>
                </div>
                <div class="narr__moves">
                  <div v-for="(m, i) in report.narrative.key_movements" :key="i" class="move" :style="{ '--d': `${200 + i * 80}ms` }">
                    <strong>{{ m.label }}</strong>
                    <span>{{ m.detail }}</span>
                  </div>
                </div>
              </div>
              <div class="narr__patterns">
                <h3>Rhetorical patterns</h3>
                <p v-for="(para, i) in paras(report.narrative.rhetorical_patterns)" :key="i">{{ para }}</p>
              </div>
              <div v-if="report.narrative.watch_next?.length" class="narr__watch">
                <h3>Watch next month</h3>
                <ul><li v-for="w in report.narrative.watch_next" :key="w">{{ w }}</li></ul>
              </div>
              <p class="narr__foot">Generated {{ report.narrative.generated_at?.replace('T', ' ') }} from this month's statistics and highest-scoring claims.</p>
            </template>
            <template v-else>
              <p class="eyebrow">Narrative trend</p>
              <h2 id="narr-h" class="narr__headline narr__headline--muted">No narrative for this month</h2>
              <p class="muted">{{ report.narrative?.skipped || report.narrative?.error || 'Generate it with:' }}</p>
              <code v-if="!report.narrative?.skipped">python3 build_reports.py --monthly {{ report.period }}</code>
            </template>
          </section>

          <!-- breakdowns -->
          <div class="cols">
            <section class="panel rise" style="--d: 160ms">
              <h3>Severity distribution</h3>
              <ul class="cmp">
                <li v-for="s in sevRows" :key="s.k" :class="`sev-${s.k}`">
                  <span class="cmp__k">{{ s.name }}</span>
                  <span class="cmp__bars">
                    <i class="cur" :style="{ '--w': `${(s.cur / sevMax) * 100}%` }"></i>
                    <i class="prev" :style="{ '--w': `${(s.prev / sevMax) * 100}%` }"></i>
                  </span>
                  <strong>{{ s.cur }}</strong>
                  <em :class="deltaClass(s)">{{ arrow(s.diff) }}{{ Math.abs(s.diff) || '' }}</em>
                </li>
              </ul>
              <p class="cmp__legend"><i class="cur"></i> {{ label(report.period) }} <i class="prev"></i> {{ label(report.previous_period) }}</p>
            </section>

            <section class="panel rise" style="--d: 220ms">
              <h3>Source breakdown</h3>
              <ul class="cmp">
                <li v-for="s in sourceRows" :key="s.k">
                  <span class="cmp__k">{{ s.k }}</span>
                  <span class="cmp__bars">
                    <i class="cur" :style="{ '--w': `${(s.cur / sourceMax) * 100}%` }"></i>
                    <i class="prev" :style="{ '--w': `${(s.prev / sourceMax) * 100}%` }"></i>
                  </span>
                  <strong>{{ s.cur }}</strong>
                  <em :class="deltaClass(s)">{{ arrow(s.diff) }}{{ Math.abs(s.diff) || '' }}</em>
                </li>
              </ul>
              <h4>Top sites</h4>
              <div class="chips"><span v-for="s in report.stats.sites.slice(0, 8)" :key="s.site" class="chip">{{ s.site }} <b>{{ s.n }}</b></span></div>
              <p v-if="!report.stats.sites.length" class="muted small">No site recorded for these documents.</p>
            </section>

            <section v-if="report.type === 'monthly'" class="panel rise" style="--d: 280ms">
              <h3>12-month volume</h3>
              <TrendLine :values="report.trend.map(t => t.claims)" :labels="report.trend.map(t => t.period.slice(2).replace('-', '/'))" axis :height="110" />
            </section>
          </div>

          <!-- theme movement -->
          <section class="panel movers rise" style="--d: 320ms" aria-labelledby="movers-h">
            <h3 id="movers-h">Theme movement vs {{ label(report.previous_period) }}</h3>
            <div class="movers__cols">
              <div>
                <h4 class="up">Rising</h4>
                <button v-for="m in report.movement.rising_themes" :key="m.theme" type="button" class="mover" @click="$emit('open-tag', m.theme)">
                  <span>{{ tagLabel(m.theme) }}</span>
                  <span class="mover__bar up"><i :style="{ '--w': `${(m.diff / moverMax) * 100}%` }"></i></span>
                  <strong>{{ m.cur }}</strong><em class="up">▲{{ m.diff }}</em>
                </button>
                <p v-if="!report.movement.rising_themes.length" class="muted small">No theme grew.</p>
              </div>
              <div>
                <h4 class="down">Declining</h4>
                <button v-for="m in report.movement.declining_themes" :key="m.theme" type="button" class="mover" @click="$emit('open-tag', m.theme)">
                  <span>{{ tagLabel(m.theme) }}</span>
                  <span class="mover__bar down"><i :style="{ '--w': `${(-m.diff / moverMax) * 100}%` }"></i></span>
                  <strong>{{ m.cur }}</strong><em class="down">▼{{ -m.diff }}</em>
                </button>
                <p v-if="!report.movement.declining_themes.length" class="muted small">No theme declined.</p>
              </div>
            </div>
          </section>

          <div class="cols cols--2">
            <section class="panel rise" style="--d: 360ms">
              <h3>Top clusters</h3>
              <button v-for="c in report.stats.top_clusters" :key="c.id" type="button" class="li" @click="$emit('open-cluster', c.id)">
                <span class="li__id">{{ c.id }}</span><span class="li__name">{{ c.name }}</span><strong>{{ c.n }}</strong>
              </button>
              <p v-if="!report.stats.top_clusters.length" class="muted small">All claims in this period are unclustered.</p>
            </section>
            <section class="panel rise" style="--d: 400ms">
              <h3>Top documents</h3>
              <a v-for="d in report.stats.top_documents" :key="d.title" class="li" :href="d.url || undefined" target="_blank" rel="noopener noreferrer">
                <span class="li__id">{{ d.source_type }}</span><span class="li__name">{{ d.title }}</span><strong>{{ d.claims }}</strong>
              </a>
            </section>
          </div>

          <!-- detections (daily / weekly) -->
          <section v-if="report.type !== 'monthly' && report.detections" class="det" aria-labelledby="det-h">
            <div class="det__bar">
              <h2 id="det-h">{{ report.detections.length }} claims</h2>
              <label class="search">
                <span class="sr-only">Filter claims</span>
                <input v-model="q" type="search" placeholder="Filter by text, source or cluster" />
              </label>
              <div class="seg" role="group" aria-label="Severity filter">
                <button v-for="s in sevFilters" :key="s.key" type="button" :class="{ on: sev === s.key }" :aria-pressed="sev === s.key" @click="sev = s.key">{{ s.label }}</button>
              </div>
            </div>
            <div class="timeline">
              <div v-for="(d, i) in shownDetections" :key="d.key" class="det__item rise" :style="{ '--d': `${Math.min(i, 10) * 50}ms` }">
                <button v-if="d.cluster_id" type="button" class="det__cluster" @click="$emit('open-cluster', d.cluster_id)">
                  {{ d.cluster_id }} · {{ d.cluster_name }} ›
                </button>
                <span v-else class="det__cluster det__cluster--none">Unclustered</span>
                <ClaimItem :claim="asClaim(d)" :index="i + 1" />
              </div>
            </div>
            <p v-if="!filteredDetections.length" class="muted">No claims match.</p>
            <div v-if="shownDetections.length < filteredDetections.length" class="more">
              <button type="button" class="back" @click="limit += 30">Show {{ Math.min(30, filteredDetections.length - shownDetections.length) }} more</button>
            </div>
          </section>
        </div>
      </Transition>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import TricolorAccent from '../TricolorAccent.vue'
import TrendLine from './TrendLine.vue'
import CountUp from './CountUp.vue'
import ClaimItem from './ClaimItem.vue'
import { tagLabel } from '../../data.js'

const props = defineProps({
  src: { type: String, default: '/api/reports' },
  initialType: { type: String, default: 'monthly' },
  initialPeriod: { type: String, default: '' },
})
const emit = defineEmits(['open-cluster', 'open-tag', 'change'])

const types = [
  { key: 'monthly', label: 'Monthly' },
  { key: 'weekly', label: 'Weekly' },
  { key: 'daily', label: 'Daily' },
]
const ledes = {
  monthly: 'Monthly statistics and narrative trends, grouped by when each document was published, with month-on-month movement and a Gemini-written trend commentary.',
  weekly: 'Every claim published in the week, with severity, source and theme breakdowns and the change from the previous week.',
  daily: 'Every claim published on the day, instance by instance, with its score, rebuttal and source.',
}

const index = ref(null)
const report = ref(null)
const type = ref(props.initialType)
const period = ref(props.initialPeriod)
const loading = ref(false)
const error = ref('')
const stripEl = ref(null)
const cache = new Map()

const periods = computed(() => index.value?.[type.value] || [])
const pos = computed(() => periods.value.findIndex(p => p.period === period.value))
const stripMax = computed(() => Math.max(1, ...periods.value.map(p => p.claims)))

async function getJson(path) {
  if (cache.has(path)) return cache.get(path)
  const res = await fetch(`${props.src}/${path}`)
  if (!res.ok) throw new Error(`${res.status} ${path}`)
  const json = await res.json()
  cache.set(path, json)
  return json
}

onMounted(async () => {
  try {
    index.value = await getJson('index.json')
    if (!periods.value.some(p => p.period === period.value)) period.value = defaultPeriod()
    else load()
  } catch (e) {
    error.value = `Reports are not built yet (${e.message}). Run: python3 build_reports.py --all`
  }
})

// Default to the latest period that has a narrative (monthly) or any data.
function defaultPeriod() {
  const ps = periods.value
  const withNarr = type.value === 'monthly' ? [...ps].reverse().find(p => p.has_narrative) : null
  return (withNarr || ps.at(-1))?.period || ''
}

function setType(t) {
  if (t === type.value) return
  type.value = t
  period.value = defaultPeriod()
}
const step = d => { const p = periods.value[pos.value + d]; if (p) period.value = p.period }

async function load() {
  if (!period.value) { report.value = null; return }
  loading.value = true
  error.value = ''
  try {
    report.value = await getJson(`${type.value}/${period.value}.json`)
    q.value = ''; sev.value = 'all'; limit.value = 30
  } catch (e) {
    error.value = `Could not load ${type.value} report ${period.value}: ${e.message}`
  } finally {
    loading.value = false
  }
  emit('change', { type: type.value, period: period.value })
  await nextTick()
  stripEl.value?.querySelector('.bar.on')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
}
watch(period, load)

/* labels and deltas */
function label(p) {
  if (!p) return ''
  if (/^\d{4}-W\d{2}$/.test(p)) return `Week ${+p.slice(6)}, ${p.slice(0, 4)}`
  const [y, m, d] = p.split('-')
  const mon = new Date(Date.UTC(+y, +m - 1, 1)).toLocaleString('en', { month: 'short', timeZone: 'UTC' })
  return d ? `${+d} ${mon} ${y}` : `${mon} ${y}`
}
const arrow = d => (d > 0 ? '▲' : d < 0 ? '▼' : '•')
const deltaClass = m => (m.diff > 0 ? 'up' : m.diff < 0 ? 'down' : 'flat')
function fmtDiff(m, decimals = 0) {
  if (!m.diff) return 'no change'
  const abs = Math.abs(m.diff ?? 0).toFixed(decimals).replace(/\.0+$/, '')
  return m.pct != null ? `${abs} (${Math.abs(m.pct)}%)` : m.prev ? abs : `${abs} new`
}
const paras = t => (t || '').split(/\n{2,}|\n/).map(s => s.trim()).filter(Boolean)

const kpis = computed(() => {
  const r = report.value
  if (!r) return []
  const mv = r.movement
  return [
    { label: 'Claims', value: r.stats.counts.claims, move: mv.counts.claims },
    { label: 'Documents', value: r.stats.counts.documents, move: mv.counts.documents },
    { label: 'Avg score', value: r.stats.score.avg, move: mv.avg_score, decimals: 1 },
    { label: 'Red flags', value: r.stats.counts.red_flags, move: mv.counts.red_flags },
  ]
})

const SEV = [['severe', 'Severe 8+'], ['high', 'High 6–7'], ['medium', 'Medium 5'], ['low', 'Low 2–4']]
const sevRows = computed(() => SEV.map(([k, name]) => ({ k, name, ...(report.value?.movement.severity[k] || { cur: 0, prev: 0, diff: 0 }) })))
const sevMax = computed(() => Math.max(1, ...sevRows.value.flatMap(s => [s.cur, s.prev])))
const sourceRows = computed(() => Object.entries(report.value?.movement.source_types || {}).map(([k, v]) => ({ k, ...v })))
const sourceMax = computed(() => Math.max(1, ...sourceRows.value.flatMap(s => [s.cur, s.prev])))
const moverMax = computed(() => {
  const m = report.value?.movement
  return Math.max(1, ...(m?.rising_themes || []).map(x => x.diff), ...(m?.declining_themes || []).map(x => -x.diff))
})

/* detections */
const q = ref('')
const sev = ref('all')
const limit = ref(30)
const sevFilters = [
  { key: 'all', label: 'All' }, { key: 'severe', label: 'Severe' },
  { key: 'high', label: 'High' }, { key: 'medium', label: 'Medium' }, { key: 'low', label: 'Low' },
]
const filteredDetections = computed(() => {
  const needle = q.value.trim().toLowerCase()
  return (report.value?.detections || []).filter(d =>
    (sev.value === 'all' || d.severity === sev.value)
    && (!needle || [d.sentence, d.doc_title, d.site, d.cluster_name, d.cluster_id].join(' ').toLowerCase().includes(needle)))
})
const shownDetections = computed(() => filteredDetections.value.slice(0, limit.value))
watch([q, sev], () => { limit.value = 30 })

const asClaim = d => ({ ...d, date: d.pub_date, date_source: d.pub_date_source, source_path: d.source_file })
</script>

<style scoped>
.rv { --ease: cubic-bezier(.22, 1, .36, 1); }
.wrap { width: 100%; max-width: var(--container-max); margin: 0 auto; padding: 0 var(--container-gutter); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.muted { color: var(--color-slate-500); }
.small { font-size: .82rem; }

/* hero */
.hero { position: relative; overflow: hidden; isolation: isolate; color: var(--color-white); background: linear-gradient(125deg, var(--color-midnight) 0%, #17263b 68%, #203348 100%); }
.hero::after { position: absolute; inset: 0; z-index: -1; background: radial-gradient(circle at 80% 30%, rgba(255, 153, 51, .14), transparent 30%), radial-gradient(circle at 12% 18%, rgba(19, 136, 8, .08), transparent 26%); content: ""; }
.hero__inner { padding-top: 72px; padding-bottom: 110px; }
.hero__top { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 20px 32px; }
h1 { margin: 0 0 14px; color: var(--color-white); font-size: 3.25rem; font-weight: 800; line-height: 1.08; letter-spacing: -.035em; }
h1 em { color: var(--color-saffron); font-style: normal; }
.lede { max-width: 620px; margin: 0; color: rgba(255, 255, 255, .78); font-size: 1.05rem; line-height: 1.7; }
.err { margin: 20px 0 0; color: #fecaca; font-weight: 700; }

.seg { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 4px; border: 1px solid var(--color-slate-200); border-radius: 12px; background: var(--color-slate-100); }
.seg button { min-height: 36px; padding: 6px 14px; border: 0; border-radius: 9px; background: none; color: var(--color-slate-600); font: inherit; font-size: .84rem; font-weight: 700; cursor: pointer; transition: background .25s ease, color .25s ease; }
.seg button.on { background: var(--color-white); color: var(--color-saffron-action); box-shadow: 0 1px 4px rgba(15, 23, 42, .12); }
.seg--dark { border-color: rgba(255, 255, 255, .16); background: rgba(255, 255, 255, .07); }
.seg--dark button { color: rgba(255, 255, 255, .75); }
.seg--dark button:hover { color: var(--color-white); }
.seg--dark button.on { background: var(--color-saffron); color: var(--color-midnight); }

.strip { margin-top: 34px; padding: 18px 20px 14px; border: 1px solid rgba(255, 255, 255, .16); border-radius: var(--radius-feature); background: linear-gradient(145deg, rgba(255, 255, 255, .09), rgba(255, 255, 255, .03)); }
.strip__head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; color: rgba(255, 255, 255, .62); font-size: .7rem; font-weight: 800; letter-spacing: .13em; text-transform: uppercase; }
.strip__nav { display: inline-flex; align-items: center; gap: 6px; letter-spacing: 0; text-transform: none; }
.strip__nav button { width: 34px; height: 34px; border: 1px solid rgba(255, 255, 255, .2); border-radius: 9px; background: rgba(255, 255, 255, .06); color: var(--color-white); font-size: 1.1rem; cursor: pointer; }
.strip__nav button:disabled { opacity: .35; cursor: default; }
.strip__nav select { min-height: 34px; max-width: 220px; padding: 4px 10px; border: 1px solid rgba(255, 255, 255, .2); border-radius: 9px; background: #1b2a40; color: var(--color-white); font: inherit; font-size: .84rem; font-weight: 700; }
.strip__bars { display: flex; align-items: flex-end; gap: 3px; height: 96px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: thin; }
.bar { position: relative; flex: 1 0 12px; height: 100%; min-width: 12px; padding: 0; border: 0; border-radius: 4px; background: transparent; cursor: pointer; }
.bar i { position: absolute; right: 1px; bottom: 0; left: 1px; height: var(--h); border-radius: 4px 4px 2px 2px; background: rgba(255, 153, 51, .38); transform-origin: bottom; animation: rise-y .7s var(--ease) var(--d) both; transition: background .2s ease; }
.bar.has-narr i { box-shadow: inset 0 2px 0 var(--color-india-green); }
.bar:hover i { background: rgba(255, 153, 51, .7); }
.bar.on i { background: var(--color-saffron); box-shadow: 0 0 16px rgba(255, 153, 51, .55); }
.strip__ends { display: flex; justify-content: space-between; margin-top: 8px; color: rgba(255, 255, 255, .45); font-size: .72rem; font-weight: 700; }
.legend { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 12px; height: 3px; background: var(--color-india-green); }

/* body */
.body { position: relative; z-index: 2; padding-bottom: 80px; }
.skeleton { height: 120px; margin-top: -60px; border-radius: var(--radius-card); background: linear-gradient(100deg, var(--color-slate-100) 30%, var(--color-white) 50%, var(--color-slate-100) 70%) 0 0 / 300% 100%; animation: shimmer 1.4s linear infinite; }

.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-top: -60px; }
.kpi { display: grid; gap: 4px; padding: 20px 22px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); box-shadow: var(--shadow-card); }
.kpi__label { color: var(--color-slate-500); font-size: .7rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
.kpi__val { color: var(--color-midnight); font-size: 2.1rem; font-weight: 800; line-height: 1.05; letter-spacing: -.03em; }
.delta { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 8px; font-size: .82rem; font-weight: 800; }
.delta small { color: var(--color-slate-400); font-size: .72rem; font-weight: 600; }
.up { color: var(--color-danger-deep); }
.down { color: #15803d; }
.flat { color: var(--color-slate-500); }

.basis { margin: 18px 0 22px; color: var(--color-slate-500); font-size: .86rem; }
.basis strong { color: var(--color-midnight); }
.eyebrow { margin: 0 0 6px; color: var(--color-saffron-ink); font-size: .72rem; font-weight: 800; letter-spacing: .15em; text-transform: uppercase; }

.narr { position: relative; overflow: hidden; margin-bottom: 20px; padding: 28px 30px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-feature); background: linear-gradient(160deg, var(--color-white) 60%, var(--color-saffron-wash)); box-shadow: var(--shadow-card); }
.narr::before { position: absolute; top: 0; left: 30px; width: 120px; height: 3px; background: linear-gradient(90deg, var(--color-saffron), var(--color-india-green)); content: ""; }
.narr__headline { max-width: 900px; margin: 0 0 20px; color: var(--color-midnight); font-size: 1.65rem; font-weight: 800; line-height: 1.25; letter-spacing: -.02em; }
.narr__headline--muted { color: var(--color-slate-500); font-size: 1.2rem; }
.narr code { display: inline-block; margin-top: 6px; padding: 4px 10px; border-radius: 6px; background: var(--color-slate-100); font-size: .85rem; }
.narr__grid { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 24px 32px; }
.narr__summary p, .narr__patterns p { margin: 0 0 12px; color: var(--color-slate-700); font-size: .96rem; line-height: 1.75; }
.narr__moves { display: grid; align-content: start; gap: 10px; }
.move { display: grid; gap: 3px; padding: 12px 14px; border: 1px solid var(--color-slate-200); border-left: 3px solid var(--color-saffron); border-radius: var(--radius-lg); background: var(--color-white); animation: slide .6s var(--ease) var(--d) both; }
.move strong { color: var(--color-midnight); font-size: .9rem; }
.move span { color: var(--color-slate-600); font-size: .84rem; line-height: 1.5; }
.narr__patterns { margin-top: 10px; padding-top: 18px; border-top: 1px dashed var(--color-slate-200); }
.narr h3, .panel h3 { margin: 0 0 12px; color: var(--color-slate-600); font-size: .7rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
.narr__watch ul { display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; }
.narr__watch li { padding: 6px 12px; border: 1px solid var(--color-saffron-border); border-radius: var(--radius-pill); background: var(--color-white); color: var(--color-saffron-ink); font-size: .84rem; font-weight: 700; }
.narr__foot { margin: 18px 0 0; color: var(--color-slate-400); font-size: .76rem; }

.cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 16px; }
.cols--2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.panel { padding: 20px 22px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); box-shadow: var(--shadow-card); }
.panel h4 { margin: 16px 0 8px; color: var(--color-slate-500); font-size: .68rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }

.cmp { display: grid; gap: 10px; margin: 0; padding: 0; list-style: none; }
.cmp li { display: grid; grid-template-columns: 92px minmax(0, 1fr) 34px 40px; align-items: center; gap: 10px; font-size: .84rem; }
.cmp__k { color: var(--color-slate-700); font-weight: 600; }
.cmp__bars { display: grid; gap: 3px; }
.cmp__bars i { display: block; width: var(--w); height: 7px; border-radius: var(--radius-pill); transform-origin: left; animation: grow .9s var(--ease) .2s both; }
.cmp__bars .cur, .cmp__legend .cur { background: var(--sev, var(--color-saffron)); }
.cmp__bars .prev, .cmp__legend .prev { background: var(--color-slate-200); }
.cmp strong { color: var(--color-midnight); text-align: right; font-variant-numeric: tabular-nums; }
.cmp em { font-size: .76rem; font-style: normal; font-weight: 800; }
.cmp__legend { display: flex; align-items: center; gap: 6px; margin: 12px 0 0; color: var(--color-slate-500); font-size: .74rem; }
.cmp__legend i { width: 14px; height: 6px; border-radius: 3px; }
.cmp__legend .prev { margin-left: 8px; }

.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { padding: 3px 10px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-pill); background: var(--color-cloud); color: var(--color-slate-700); font-size: .76rem; font-weight: 600; }
.chip b { color: var(--color-saffron-ink); }

.movers { margin-bottom: 16px; }
.movers__cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 32px; }
.movers h4 { margin: 0 0 8px; font-size: .74rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; }
.mover { display: grid; grid-template-columns: minmax(0, 1fr) 90px 30px 44px; align-items: center; gap: 10px; width: 100%; min-height: 38px; padding: 4px 8px; border: 0; border-radius: 9px; background: none; color: var(--color-slate-700); font: inherit; font-size: .86rem; font-weight: 600; text-align: left; cursor: pointer; transition: background .2s ease; }
.mover:hover { background: var(--color-saffron-wash); }
.mover strong { color: var(--color-midnight); text-align: right; }
.mover em { font-size: .78rem; font-style: normal; font-weight: 800; }
.mover__bar { height: 6px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.mover__bar i { display: block; width: var(--w); height: 100%; border-radius: inherit; transform-origin: left; animation: grow .9s var(--ease) .3s both; }
.mover__bar.up i { background: var(--color-danger); }
.mover__bar.down i { background: #22c55e; }

.li { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px; width: 100%; min-height: 40px; padding: 6px 8px; border: 0; border-radius: 9px; background: none; color: var(--color-slate-700); font: inherit; font-size: .86rem; text-align: left; text-decoration: none; cursor: pointer; transition: background .2s ease; }
.li:hover { background: var(--color-saffron-wash); color: var(--color-slate-900); }
.li__id { color: var(--color-slate-400); font-size: .68rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
.li__name { overflow: hidden; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.li strong { color: var(--color-saffron-ink); font-variant-numeric: tabular-nums; }

.det { margin-top: 28px; }
.det__bar { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 18px; }
.det__bar h2 { margin: 0 auto 0 0; color: var(--color-midnight); font-size: 1.35rem; font-weight: 800; letter-spacing: -.02em; }
.search { display: flex; flex: 0 1 300px; align-items: center; min-height: 40px; padding: 0 12px; border: 1px solid var(--color-slate-200); border-radius: 10px; background: var(--color-white); }
.search:focus-within { border-color: var(--color-saffron); box-shadow: 0 0 0 3px rgba(255, 153, 51, .2); }
.search input { flex: 1; min-width: 0; border: 0; outline: none; background: transparent; font: inherit; font-size: .9rem; }
.timeline { position: relative; display: grid; gap: 18px; padding-left: 40px; }
.timeline::before { position: absolute; top: 10px; bottom: 10px; left: 13px; width: 2px; background: linear-gradient(var(--color-saffron), var(--color-slate-200) 30%, var(--color-slate-200) 80%, transparent); content: ""; }
.det__item { display: grid; gap: 6px; }
.det__cluster { justify-self: start; padding: 2px 10px; border: 1px solid var(--color-saffron-border); border-radius: var(--radius-pill); background: var(--color-saffron-wash); color: var(--color-saffron-ink); font: inherit; font-size: .74rem; font-weight: 800; cursor: pointer; }
.det__cluster--none { border-color: var(--color-slate-200); background: var(--color-slate-100); color: var(--color-slate-500); cursor: default; }
.det__item :deep(.claim__dot) { top: 56px; }
.more { display: flex; justify-content: center; margin-top: 24px; }
.back { min-height: 40px; padding: 8px 16px; border: 1px solid var(--color-slate-200); border-radius: 10px; background: var(--color-white); color: var(--color-midnight); font: inherit; font-weight: 700; cursor: pointer; }
.back:hover { border-color: var(--color-saffron-border); background: var(--color-saffron-wash); }

/* motion */
.rise { animation: rise .6s var(--ease) var(--d, 0ms) both; }
.swap-enter-active { transition: opacity .45s var(--ease), transform .45s var(--ease); }
.swap-leave-active { transition: opacity .2s ease, transform .2s ease; }
.swap-enter-from { opacity: 0; transform: translateY(18px); }
.swap-leave-to { opacity: 0; transform: translateY(-8px); }
@keyframes rise { from { opacity: 0; transform: translateY(22px) scale(.985); } }
@keyframes rise-y { from { transform: scaleY(0); } }
@keyframes grow { from { transform: scaleX(0); } }
@keyframes slide { from { opacity: 0; transform: translateX(14px); } }
@keyframes shimmer { to { background-position: -300% 0; } }

@media (max-width: 1000px) {
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .narr__grid { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .hero__inner { padding-top: 72px; padding-bottom: 88px; }
  h1 { font-size: 2.15rem; }
  .lede { font-size: .98rem; }
  .seg { width: 100%; }
  .seg button { flex: 1; padding: 6px 8px; }
  .strip { padding: 14px; }
  .strip__nav { width: 100%; }
  .strip__nav select { flex: 1; max-width: none; }
  .kpi { padding: 16px; }
  .kpi__val { font-size: 1.7rem; }
  .narr { padding: 22px 18px; }
  .narr__headline { font-size: 1.3rem; }
  .cols--2, .movers__cols { grid-template-columns: 1fr; }
  .cmp li { grid-template-columns: 76px minmax(0, 1fr) 30px 36px; gap: 8px; }
  .mover { grid-template-columns: minmax(0, 1fr) 60px 26px 40px; }
  .timeline { padding-left: 30px; }
  .timeline::before { left: 9px; }
  .search { flex-basis: 100%; }
}
@media (prefers-reduced-motion: reduce) {
  .rise, .bar i, .cmp__bars i, .mover__bar i, .move, .skeleton { animation: none; }
  .swap-enter-active, .swap-leave-active { transition: none; }
}
</style>
