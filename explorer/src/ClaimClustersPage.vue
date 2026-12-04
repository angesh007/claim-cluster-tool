<template>
  <section ref="root" class="ccp" aria-label="Claim clusters">
    <div class="modebar wrap">
      <div class="modes" role="tablist" aria-label="View">
        <button type="button" role="tab" :aria-selected="mode === 'clusters'" :class="{ on: mode === 'clusters' }" @click="setMode('clusters')">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="6" cy="7" r="2.5" stroke="currentColor" stroke-width="2"/><circle cx="18" cy="7" r="2.5" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="17" r="2.5" stroke="currentColor" stroke-width="2"/></svg>
          Clusters
        </button>
        <button type="button" role="tab" :aria-selected="mode === 'reports'" :class="{ on: mode === 'reports' }" @click="setMode('reports')">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          Reports
        </button>
        <span class="modes__pill" :style="{ transform: `translateX(${mode === 'reports' ? 100 : 0}%)` }" aria-hidden="true"></span>
      </div>
    </div>

    <Transition name="swap" mode="out-in">
    <ReportsView
      v-if="mode === 'reports'"
      key="reports"
      :src="reportsSrc"
      :initial-type="reportType"
      :initial-period="reportPeriod"
      @change="onReportChange"
      @open-cluster="id => go({ view: 'cluster', clusterId: id, tagId: index?.clusterById[id]?.tags[0] || '' })"
      @open-tag="openTag"
    />
    <div v-else key="clusters">
    <!-- ───────────── hero band ───────────── -->
    <header class="hero">
      <div class="hero__geo" aria-hidden="true">
        <svg viewBox="0 0 500 500">
          <circle cx="250" cy="250" r="230" />
          <circle class="spin" cx="250" cy="250" r="170" stroke-dasharray="3 7" />
          <circle cx="250" cy="250" r="105" />
          <line x1="250" y1="0" x2="250" y2="500" />
          <line x1="0" y1="250" x2="500" y2="250" />
        </svg>
        <span class="orbit"><i></i></span>
      </div>

      <Transition name="swap" mode="out-in">
        <div :key="viewKey" class="hero__inner wrap">
          <!-- skeleton -->
          <div v-if="!index" class="hero__copy">
            <TricolorAccent />
            <h1>Claim <em>Clusters</em></h1>
            <p v-if="state.error" class="hero__err" role="alert">{{ state.error }}</p>
            <p v-else class="hero__lede">Loading clusters…</p>
          </div>

          <!-- level 1: themes -->
          <template v-else-if="view === 'themes'">
            <div class="hero__copy">
              <TricolorAccent />
              <h1>Claim <em>Clusters</em></h1>
              <p class="hero__lede">Recurring claims about the RSS, grouped by what they assert and traced to every document that repeats them. Pick a theme to drill into its clusters and claims.</p>
              <div class="hero__meta">
                <span class="live"><span class="live__dot" aria-hidden="true"></span>Live clusters</span>
                <span class="sep" aria-hidden="true"></span>
                <span>{{ index.tags.length }} themes</span>
                <span class="sep" aria-hidden="true"></span>
                <span>{{ index.allClaims.length }} claims</span>
              </div>
            </div>
            <aside class="glass trending" aria-labelledby="trending-h">
              <div class="glass__head">
                <span class="glass__mark" aria-hidden="true">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M3 17l6-6 4 4 8-8M15 7h6v6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </span>
                <div>
                  <h2 id="trending-h">Trending since {{ index.recentFrom }}</h2>
                  <p>Themes with the most dated claims in the last three years.</p>
                </div>
              </div>
              <ol class="trending__list">
                <li v-for="(t, i) in trending" :key="t.tag" :style="{ '--d': `${i * 70 + 200}ms` }">
                  <button type="button" @click="openTag(t.tag)">
                    <span class="trending__rank">{{ i + 1 }}</span>
                    <span class="trending__name">{{ t.label }}</span>
                    <span class="trending__bar" aria-hidden="true"><i :style="{ '--w': `${(t.momentum.recent / trendingMax) * 100}%` }"></i></span>
                    <span class="trending__n">+{{ t.momentum.recent }}</span>
                  </button>
                </li>
              </ol>
            </aside>
          </template>

          <!-- level 2: one theme -->
          <template v-else-if="view === 'theme' && activeTag">
            <div class="hero__copy">
              <nav class="crumbs" aria-label="Breadcrumb">
                <button type="button" @click="goThemes">All themes</button>
                <span aria-hidden="true">›</span>
                <span aria-current="page">{{ activeTag.label }}</span>
              </nav>
              <TricolorAccent />
              <h1>{{ activeTag.label }}</h1>
              <p class="hero__lede">{{ activeTag.blurb }}</p>
              <div class="hero__kpis">
                <div><strong><CountUp :value="activeTag.clusters.length" /></strong><span class="hk__label">clusters</span></div>
                <div><strong><CountUp :value="activeTag.claimCount" /></strong><span class="hk__label">claims</span></div>
                <div><strong><CountUp :value="activeTag.sourceCount" /></strong><span class="hk__label">sources</span></div>
                <div><strong><CountUp :value="activeTag.scoreAvg ?? 0" :decimals="1" /></strong><span class="hk__label">avg score</span></div>
              </div>
            </div>
            <aside class="glass chart" aria-label="Claims per year">
              <div class="chart__head">
                <span>Claims per year</span>
                <span class="chart__pill">{{ activeTag.momentum.dated }} dated</span>
              </div>
              <TrendLine :values="yearSeries(activeTag.years)" :labels="index.yearRange" tone="dark" axis narrow :height="120" />
              <SeverityBar class="chart__sev" :mix="activeTag.severityMix" />
              <template v-if="Object.keys(activeTag.toneMix).length">
                <span class="chart__label chart__label--tone">Tone of claims</span>
                <ToneMix :mix="activeTag.toneMix" dark legend />
              </template>
            </aside>
          </template>

          <!-- level 3: one cluster -->
          <template v-else-if="view === 'cluster' && activeCluster">
            <div class="hero__copy">
              <nav class="crumbs" aria-label="Breadcrumb">
                <button type="button" @click="goThemes">All themes</button>
                <span aria-hidden="true">›</span>
                <button type="button" @click="openTag(contextTag)">{{ tagLabel(contextTag) }}</button>
                <span aria-hidden="true">›</span>
                <span aria-current="page">{{ activeCluster.id }}</span>
              </nav>
              <TricolorAccent />
              <h1 class="h1--cluster">{{ activeCluster.name }}</h1>
              <div class="hero__tags">
                <button v-for="t in activeCluster.tags" :key="t" type="button" class="htag" :class="{ on: t === contextTag }" @click="openTag(t)">{{ tagLabel(t) }}</button>
              </div>
              <div class="hero__kpis">
                <div><strong><CountUp :value="activeCluster.claims.length" /></strong><span class="hk__label">claims</span></div>
                <div><strong><CountUp :value="activeCluster.files" /></strong><span class="hk__label">sources</span></div>
                <div><strong><CountUp :value="activeCluster.scoreMax ?? 0" /></strong><span class="hk__label">peak score</span></div>
                <div><strong :class="{ red: activeCluster.redFlags }"><CountUp :value="activeCluster.redFlags" /></strong><span class="hk__label">red flags</span></div>
              </div>
            </div>
            <aside class="glass chart" aria-label="Cluster score and trend">
              <div class="chart__score">
                <ScoreRing :score="activeCluster.scoreAvg" size="lg" dark />
                <div>
                  <span class="chart__label">Average claim score</span>
                  <span class="chart__sevname" :class="`sev-${severity(activeCluster.scoreAvg)}`">{{ severity(activeCluster.scoreAvg) }}</span>
                </div>
              </div>
              <TrendLine :values="yearSeries(activeCluster.years)" :labels="index.yearRange" tone="dark" axis narrow :height="80" />
            </aside>
          </template>
        </div>
      </Transition>
    </header>

    <!-- ───────────── body ───────────── -->
    <div class="body wrap">
      <!-- loading skeleton -->
      <div v-if="!index && !state.error" class="grid grid--themes" aria-hidden="true">
        <span v-for="n in 8" :key="n" class="skeleton"></span>
      </div>

      <Transition v-else-if="index" name="swap" mode="out-in">
        <!-- level 1 -->
        <div v-if="view === 'themes'" key="themes">
          <div class="kpis">
            <div class="kpi rise" style="--d: 0ms"><span class="kpi__label">Themes</span><strong><CountUp :value="index.tags.length" /></strong></div>
            <div class="kpi rise" style="--d: 60ms"><span class="kpi__label">Clusters</span><strong><CountUp :value="index.clusters.length" /></strong></div>
            <div class="kpi rise" style="--d: 120ms"><span class="kpi__label">Claims</span><strong><CountUp :value="index.allClaims.length" /></strong></div>
            <div class="kpi rise" style="--d: 180ms"><span class="kpi__label">Avg score</span><strong class="accent"><CountUp :value="index.scoreAvg" :decimals="1" /></strong></div>
          </div>

          <div class="toolbar">
            <div>
              <p class="eyebrow">Themes</p>
              <h2 class="toolbar__title">Where the claims concentrate</h2>
            </div>
            <div class="seg" role="group" aria-label="Sort themes">
              <button v-for="s in themeSorts" :key="s.key" type="button" :class="{ on: themeSort === s.key }" :aria-pressed="themeSort === s.key" @click="themeSort = s.key">{{ s.label }}</button>
            </div>
          </div>

          <TransitionGroup tag="div" name="list" class="grid grid--themes">
            <ThemeCard
              v-for="(t, i) in sortedTags"
              :key="t.tag"
              class="rise"
              :style="{ '--d': `${Math.min(i, 12) * 45}ms` }"
              :tag="t"
              :rank="i + 1"
              :years="index.yearRange"
              :max-claims="index.tags[0].claimCount"
              :recent-from="index.recentFrom"
              @open="openTag"
            />
          </TransitionGroup>
        </div>

        <!-- level 2 -->
        <div v-else-if="view === 'theme' && activeTag" :key="`t-${activeTag.tag}`">
          <div class="toolbar toolbar--float">
            <button type="button" class="back" @click="goThemes">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M15 6l-6 6 6 6" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
              Themes
            </button>
            <label class="search">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
              <span class="sr-only">Search clusters in this theme</span>
              <input v-model="q" type="search" placeholder="Search claims in this theme" />
            </label>
            <div class="seg" role="group" aria-label="Sort clusters">
              <button v-for="s in clusterSorts" :key="s.key" type="button" :class="{ on: clusterSort === s.key }" :aria-pressed="clusterSort === s.key" @click="clusterSort = s.key">{{ s.label }}</button>
            </div>
          </div>

          <p class="count-line"><strong>{{ themeClusters.length }}</strong> of {{ activeTag.clusters.length }} clusters</p>

          <TransitionGroup v-if="themeClusters.length" tag="div" name="list" class="rows">
            <ClusterRow
              v-for="(c, i) in themeClusters"
              :key="c.id"
              class="rise"
              :style="{ '--d': `${Math.min(i, 14) * 40}ms` }"
              :cluster="c"
              :rank="i + 1"
              :years="index.yearRange"
              :max-claims="themeMaxClaims"
              :current-tag="activeTag.tag"
              @open="openCluster"
            />
          </TransitionGroup>
          <p v-else class="empty">No clusters in this theme match “{{ q }}”.</p>
        </div>

        <!-- level 3 -->
        <div v-else-if="view === 'cluster' && activeCluster" :key="`c-${activeCluster.id}`" class="detail">
          <div class="detail__main">
            <div class="toolbar toolbar--float">
              <button type="button" class="back" @click="openTag(contextTag)">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M15 6l-6 6 6 6" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
                {{ tagLabel(contextTag) }}
              </button>
              <h2 class="toolbar__title toolbar__title--sm">{{ activeCluster.claims.length }} claims</h2>
              <div class="seg" role="group" aria-label="Sort claims">
                <button v-for="s in claimSorts" :key="s.key" type="button" :class="{ on: claimSort === s.key }" :aria-pressed="claimSort === s.key" @click="claimSort = s.key">{{ s.label }}</button>
              </div>
            </div>

            <TransitionGroup tag="div" name="list" class="timeline">
              <ClaimItem
                v-for="(x, i) in sortedClaims"
                :key="x.key"
                class="rise"
                :style="{ '--d': `${Math.min(i, 10) * 60}ms` }"
                :claim="x"
                :index="i + 1"
                :start-open="i === 0"
              />
            </TransitionGroup>
          </div>

          <aside class="side">
            <div class="panel rise" style="--d: 80ms">
              <h3>Summary</h3>
              <p class="canon">{{ activeCluster.canonical_text }}</p>
              <dl class="kv">
                <div><dt>Status</dt><dd><span class="status" :class="`status--${activeCluster.status}`">{{ activeCluster.status }}</span></dd></div>
                <div v-if="dateSpan"><dt>Published</dt><dd>{{ dateSpan }}</dd></div>
                <div v-if="activeCluster.merged_from?.length"><dt>Merged from</dt><dd>{{ activeCluster.merged_from.join(', ') }}</dd></div>
                <div v-if="activeCluster.auto?.split_from"><dt>Split from</dt><dd>{{ activeCluster.auto.split_from }}</dd></div>
              </dl>
            </div>

            <div v-if="activeCluster.sentiment" class="panel panel--tone rise" style="--d: 110ms">
              <h3>Sentiment</h3>
              <SentimentPanel :s="activeCluster.sentiment" />
            </div>

            <div class="panel rise" style="--d: 140ms">
              <h3>Severity mix</h3>
              <SeverityBar :mix="clusterSev" legend />
            </div>

            <div v-for="(b, i) in facets" :key="b.title" class="panel rise" :style="{ '--d': `${200 + i * 60}ms` }">
              <h3>{{ b.title }}</h3>
              <ul class="facet">
                <li v-for="r in b.rows" :key="r.k">
                  <span class="facet__k">{{ r.k }}</span>
                  <span class="facet__bar" aria-hidden="true"><i :style="{ '--w': `${(r.n / b.max) * 100}%` }"></i></span>
                  <strong>{{ r.n }}</strong>
                </li>
              </ul>
            </div>

            <div v-if="activeCluster.notes" class="panel rise" style="--d: 420ms">
              <h3>Review notes</h3>
              <ul class="notes"><li v-for="n in activeCluster.notes.split(' | ')" :key="n">{{ n }}</li></ul>
            </div>

            <nav class="pager" aria-label="Other clusters in this theme">
              <button v-if="neighbours.prev" type="button" class="pager__btn" @click="openCluster(neighbours.prev.id)">
                <span>‹ Previous</span>{{ neighbours.prev.name }}
              </button>
              <button v-if="neighbours.next" type="button" class="pager__btn pager__btn--next" @click="openCluster(neighbours.next.id)">
                <span>Next ›</span>{{ neighbours.next.name }}
              </button>
            </nav>
          </aside>
        </div>

        <div v-else key="missing" class="empty">
          <p>That theme or cluster is not in this data.</p>
          <button type="button" class="back" @click="goThemes">Back to themes</button>
        </div>
      </Transition>
    </div>
    </div>
    </Transition>
  </section>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import TricolorAccent from './components/TricolorAccent.vue'
import SeverityBar from './components/SeverityBar.vue'
import ToneMix from './components/cc/ToneMix.vue'
import SentimentPanel from './components/cc/SentimentPanel.vue'
import ThemeCard from './components/cc/ThemeCard.vue'
import ClusterRow from './components/cc/ClusterRow.vue'
import ClaimItem from './components/cc/ClaimItem.vue'
import TrendLine from './components/cc/TrendLine.vue'
import ScoreRing from './components/cc/ScoreRing.vue'
import CountUp from './components/cc/CountUp.vue'
import ReportsView from './components/cc/ReportsView.vue'
import { useData, loadData, tagLabel, severity, formatDate } from './data.js'

const props = defineProps({
  // URL of clusters_meta.json (or an API route that returns it).
  src: { type: String, default: '/api/explorer' },
  // Keep ?theme= / ?cluster= in the address bar so Back and shared links work.
  syncUrl: { type: Boolean, default: true },
  // Height of any sticky app header above this page, for scroll-to-top.
  scrollOffset: { type: Number, default: 0 },
  // Folder / API route holding reports/index.json and the period reports.
  reportsSrc: { type: String, default: '/api/reports' },
})

const { state, index } = useData()
const root = ref(null)

/* ── navigation state ── */
const view = ref('themes')          // themes | theme | cluster
const tagId = ref('')
const clusterId = ref('')
const viewKey = computed(() => `${view.value}:${tagId.value}:${clusterId.value}:${!!index.value}`)

const activeTag = computed(() => index.value?.tags.find(t => t.tag === tagId.value))
const activeCluster = computed(() => index.value?.clusterById[clusterId.value])
const contextTag = computed(() => {
  const c = activeCluster.value
  if (!c) return tagId.value
  return c.tags.includes(tagId.value) ? tagId.value : c.tags[0]
})

/* ── mode: cluster drill-down or periodic reports ── */
const mode = ref('clusters')        // clusters | reports
const reportType = ref('monthly')
const reportPeriod = ref('')

function readUrl() {
  const p = new URLSearchParams(location.search)
  mode.value = p.get('mode') === 'reports' ? 'reports' : 'clusters'
  reportType.value = ['monthly', 'weekly', 'daily'].includes(p.get('report')) ? p.get('report') : 'monthly'
  reportPeriod.value = p.get('period') || ''
  tagId.value = p.get('theme') || ''
  clusterId.value = p.get('cluster') || ''
  view.value = clusterId.value ? 'cluster' : tagId.value ? 'theme' : 'themes'
}

function writeUrl(replace = false) {
  if (!props.syncUrl) return
  const p = new URLSearchParams(location.search)
  for (const k of ['mode', 'report', 'period', 'theme', 'cluster']) p.delete(k)
  if (mode.value === 'reports') {
    p.set('mode', 'reports')
    p.set('report', reportType.value)
    if (reportPeriod.value) p.set('period', reportPeriod.value)
  } else {
    if (tagId.value && view.value !== 'themes') p.set('theme', tagId.value)
    if (clusterId.value && view.value === 'cluster') p.set('cluster', clusterId.value)
  }
  const qs = p.toString()
  const url = `${location.pathname}${qs ? `?${qs}` : ''}${location.hash}`
  if (url === `${location.pathname}${location.search}${location.hash}`) return
  history[replace ? 'replaceState' : 'pushState'](history.state, '', url)
}

function scrollToTop() {
  const top = (root.value?.getBoundingClientRect().top ?? 0) + window.scrollY - props.scrollOffset
  if (window.scrollY > top) window.scrollTo({ top, behavior: 'smooth' })
}

function setMode(m) {
  if (m === mode.value) return
  mode.value = m
  writeUrl()
  scrollToTop()
}

// Period changes replace the URL, so Back leaves the reports instead of stepping through periods.
function onReportChange({ type, period }) {
  reportType.value = type
  reportPeriod.value = period
  writeUrl(true)
}

// Read the URL before the first render so a shared link opens straight on its view.
if (props.syncUrl && typeof window !== 'undefined') readUrl()

async function go(next) {
  mode.value = 'clusters'
  view.value = next.view
  tagId.value = next.tagId ?? tagId.value
  clusterId.value = next.clusterId ?? ''
  q.value = ''
  writeUrl()
  await nextTick()
  scrollToTop()
}

const goThemes = () => go({ view: 'themes', tagId: '', clusterId: '' })
const openTag = t => go({ view: 'theme', tagId: t, clusterId: '' })
const openCluster = id => go({ view: 'cluster', clusterId: id, tagId: tagId.value || index.value?.clusterById[id]?.tags[0] })

function onKey(e) {
  if (e.key !== 'Escape' || mode.value !== 'clusters' || e.target.closest?.('input, textarea, select')) return
  if (view.value === 'cluster') openTag(contextTag.value)
  else if (view.value === 'theme') goThemes()
}

onMounted(() => {
  if (props.syncUrl) window.addEventListener('popstate', readUrl)
  window.addEventListener('keydown', onKey)
  if (!state.raw) loadData(props.src)
})
onBeforeUnmount(() => {
  window.removeEventListener('popstate', readUrl)
  window.removeEventListener('keydown', onKey)
})

/* ── level 1: themes ── */
const themeSort = ref('claims')
const themeSorts = [
  { key: 'claims', label: 'Most claims' },
  { key: 'trending', label: 'Trending' },
  { key: 'score', label: 'Highest score' },
  { key: 'name', label: 'A–Z' },
]
const byTrend = (a, b) => b.momentum.recent - a.momentum.recent || b.momentum.share - a.momentum.share
const sortedTags = computed(() => {
  const ts = [...(index.value?.tags || [])]
  if (themeSort.value === 'trending') return ts.sort(byTrend)
  if (themeSort.value === 'score') return ts.sort((a, b) => (b.scoreAvg ?? 0) - (a.scoreAvg ?? 0))
  if (themeSort.value === 'name') return ts.sort((a, b) => a.label.localeCompare(b.label))
  return ts.sort((a, b) => b.claimCount - a.claimCount)
})
const trending = computed(() => [...(index.value?.tags || [])].filter(t => t.tag !== 'low-value').sort(byTrend).slice(0, 5))
const trendingMax = computed(() => Math.max(1, ...trending.value.map(t => t.momentum.recent)))
const yearSeries = years => index.value.yearRange.map(y => years[y] || 0)

/* ── level 2: clusters in a theme ── */
const q = ref('')
const clusterSort = ref('size')
const clusterSorts = [
  { key: 'size', label: 'Most claims' },
  { key: 'score', label: 'Highest score' },
  { key: 'trending', label: 'Trending' },
  { key: 'sources', label: 'Most sources' },
]
const themeClusters = computed(() => {
  if (!activeTag.value) return []
  const needle = q.value.trim().toLowerCase()
  const cs = activeTag.value.clusters.filter(c => !needle
    || [c.id, c.name, ...c.claims.map(x => `${x.sentence} ${x.doc_title}`)].join(' ').toLowerCase().includes(needle))
  const by = {
    size: (a, b) => b.claims.length - a.claims.length || (b.scoreAvg ?? 0) - (a.scoreAvg ?? 0),
    score: (a, b) => (b.scoreAvg ?? 0) - (a.scoreAvg ?? 0) || b.claims.length - a.claims.length,
    trending: byTrend,
    sources: (a, b) => b.files - a.files || b.claims.length - a.claims.length,
  }[clusterSort.value]
  return [...cs].sort(by)
})
const themeMaxClaims = computed(() => Math.max(1, ...(activeTag.value?.clusters.map(c => c.claims.length) || [1])))

/* ── level 3: one cluster ── */
const claimSort = ref('score')
const claimSorts = [
  { key: 'score', label: 'Score' },
  { key: 'date', label: 'Newest' },
  { key: 'source', label: 'Source' },
]
watch(clusterId, () => { claimSort.value = 'score' })

const sortedClaims = computed(() => {
  const xs = [...(activeCluster.value?.claims || [])]
  if (claimSort.value === 'date') return xs.sort((a, b) => (b.date || '').localeCompare(a.date || ''))
  if (claimSort.value === 'source') return xs.sort((a, b) => (a.doc_title || a.source_file).localeCompare(b.doc_title || b.source_file))
  return xs.sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
})

const tally = (xs, fn) => {
  const m = {}
  for (const x of xs) for (const k of [].concat(fn(x) ?? [])) if (k) m[k] = (m[k] || 0) + 1
  return Object.entries(m).sort((a, b) => b[1] - a[1]).map(([k, n]) => ({ k, n }))
}
const clusterSev = computed(() => Object.fromEntries(tally(activeCluster.value?.claims || [], x => severity(x.score)).map(r => [r.k, r.n])))
const facets = computed(() => {
  const xs = activeCluster.value?.claims || []
  return [
    { title: 'Methods', rows: tally(xs, x => x.method) },
    { title: 'Harm categories', rows: tally(xs, x => x.categories) },
    { title: 'Source types', rows: tally(xs, x => x.doc_category) },
    { title: 'Sites', rows: tally(xs, x => x.site) },
  ].filter(b => b.rows.length).map(b => ({ ...b, max: b.rows[0].n }))
})
const dateSpan = computed(() => {
  const ds = (activeCluster.value?.claims || []).map(x => x.date).filter(Boolean).sort()
  if (!ds.length) return ''
  const a = formatDate(ds[0]); const b = formatDate(ds.at(-1))
  return a === b ? a : `${a} – ${b}`
})
const neighbours = computed(() => {
  const tag = index.value?.tags.find(t => t.tag === contextTag.value)
  if (!tag || !activeCluster.value) return {}
  const list = [...tag.clusters].sort((a, b) => b.claims.length - a.claims.length || a.id.localeCompare(b.id))
  const i = list.findIndex(c => c.id === activeCluster.value.id)
  return { prev: list[i - 1], next: list[i + 1] }
})
</script>

<!-- severity tokens shared by every child of the page -->
<style>
.ccp .sev-low { --sev: #64748b; --sev-wash: #f1f5f9; }
.ccp .sev-medium { --sev: #b45309; --sev-wash: #fff7ed; }
.ccp .sev-high { --sev: #c2410c; --sev-wash: #ffedd5; }
.ccp .sev-severe { --sev: #b91c1c; --sev-wash: #fef2f2; }
.ccp .sev-none { --sev: #94a3b8; --sev-wash: #f1f5f9; }
</style>

<style scoped>
.ccp { --ease: cubic-bezier(.22, 1, .36, 1); position: relative; min-height: 100vh; background: var(--color-cloud); color: var(--color-slate-900); font-family: var(--font-sans); line-height: 1.6; }
.wrap { width: 100%; max-width: var(--container-max); margin: 0 auto; padding: 0 var(--container-gutter); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

/* ── mode switch (floats over both heroes) ── */
.modebar { position: absolute; top: 18px; right: 0; left: 0; z-index: 5; display: flex; justify-content: flex-end; pointer-events: none; }
.modes { position: relative; display: inline-grid; grid-template-columns: 1fr 1fr; padding: 4px; border: 1px solid rgba(255, 255, 255, .18); border-radius: 12px; background: rgba(15, 23, 42, .55); backdrop-filter: blur(8px); pointer-events: auto; }
.modes button { position: relative; z-index: 1; display: inline-flex; align-items: center; justify-content: center; gap: 7px; min-height: 36px; padding: 6px 16px; border: 0; background: none; color: rgba(255, 255, 255, .72); font: inherit; font-size: .86rem; font-weight: 700; cursor: pointer; transition: color .3s ease; }
.modes button.on { color: var(--color-midnight); }
.modes__pill { position: absolute; top: 4px; bottom: 4px; left: 4px; width: calc(50% - 4px); border-radius: 9px; background: var(--color-saffron); box-shadow: 0 4px 14px rgba(255, 153, 51, .35); transition: transform .45s var(--ease); }

/* ── hero ── */
.hero {
  position: relative;
  overflow: hidden;
  isolation: isolate;
  color: var(--color-white);
  background: linear-gradient(125deg, var(--color-midnight) 0%, #17263b 68%, #203348 100%);
}
.hero::after {
  position: absolute;
  inset: 0;
  z-index: -1;
  background: radial-gradient(circle at 82% 44%, rgba(255, 153, 51, .14), transparent 28%), radial-gradient(circle at 16% 16%, rgba(19, 136, 8, .08), transparent 26%);
  content: "";
}
.hero__geo { position: absolute; top: 50%; right: -60px; width: 520px; height: 520px; transform: translateY(-50%); opacity: .55; pointer-events: none; }
.hero__geo svg { width: 100%; height: 100%; fill: none; stroke: rgba(255, 153, 51, .18); }
.hero__geo .spin { transform-origin: 250px 250px; animation: spin 60s linear infinite; }
.orbit { position: absolute; inset: 0; animation: spin 24s linear infinite; }
.orbit i { position: absolute; top: calc(50% - 175px); left: 50%; width: 10px; height: 10px; margin-left: -5px; border: 2px solid var(--color-saffron); border-radius: 50%; box-shadow: 0 0 14px rgba(255, 153, 51, .6); }

.hero__inner { position: relative; display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(300px, .78fr); gap: clamp(36px, 6vw, 96px); align-items: center; min-height: 440px; padding-top: 72px; padding-bottom: 120px; }
.hero__copy { position: relative; z-index: 1; min-width: 0; }
h1 { max-width: 720px; margin: 0 0 18px; color: var(--color-white); font-size: 3.25rem; font-weight: 800; line-height: 1.08; letter-spacing: -.035em; overflow-wrap: anywhere; }
h1 em { color: var(--color-saffron); font-style: normal; }
.h1--cluster { font-size: 2.5rem; }
.hero__lede { max-width: 620px; margin: 0; color: rgba(255, 255, 255, .78); font-size: 1.1rem; line-height: 1.75; }
.hero__err { margin: 0; color: #fecaca; font-weight: 700; }
.hero__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 30px; color: rgba(255, 255, 255, .64); font-size: .85rem; font-weight: 600; }
.live { display: inline-flex; align-items: center; gap: 8px; color: var(--color-white); }
.live__dot { width: 9px; height: 9px; border-radius: 50%; background: var(--color-india-green); animation: live 2s ease-out infinite; }
.sep { width: 1px; height: 14px; background: rgba(255, 255, 255, .18); }

.crumbs { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 18px; color: rgba(255, 255, 255, .5); font-size: .85rem; font-weight: 600; }
.crumbs button { padding: 0; border: 0; background: none; color: var(--color-saffron); font: inherit; cursor: pointer; }
.crumbs button:hover { color: #ffb366; text-decoration: underline; }
.crumbs [aria-current] { color: rgba(255, 255, 255, .8); }

.hero__tags { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 4px; }
.htag { min-height: 32px; padding: 4px 12px; border: 1px solid rgba(255, 255, 255, .2); border-radius: var(--radius-pill); background: rgba(255, 255, 255, .06); color: rgba(255, 255, 255, .85); font: inherit; font-size: .8rem; font-weight: 700; cursor: pointer; transition: background .25s ease, border-color .25s ease; }
.htag:hover, .htag.on { border-color: var(--color-saffron); background: rgba(255, 153, 51, .16); color: var(--color-white); }

.hero__kpis { display: flex; flex-wrap: wrap; gap: 14px 34px; margin-top: 26px; }
.hero__kpis div { display: grid; gap: 2px; }
.hero__kpis strong { color: var(--color-white); font-size: 2rem; font-weight: 800; line-height: 1; letter-spacing: -.03em; }
.hero__kpis strong.red { color: #fca5a5; }
.hk__label { color: rgba(255, 255, 255, .55); font-size: .7rem; font-weight: 800; letter-spacing: .13em; text-transform: uppercase; }

.glass {
  position: relative;
  z-index: 1;
  overflow: hidden;
  padding: 24px;
  border: 1px solid rgba(255, 255, 255, .18);
  border-radius: var(--radius-feature);
  background: linear-gradient(145deg, rgba(255, 255, 255, .11), rgba(255, 255, 255, .045));
  box-shadow: 0 22px 50px rgba(0, 0, 0, .2), inset 0 1px 0 rgba(255, 255, 255, .08);
  backdrop-filter: blur(6px);
}
.glass::before { position: absolute; top: 0; right: 24px; left: 24px; height: 2px; background: linear-gradient(90deg, var(--color-saffron), rgba(255, 153, 51, .18), transparent); content: ""; }
.glass__head { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 14px; margin-bottom: 18px; }
.glass__mark { display: grid; width: 44px; height: 44px; place-items: center; border: 1px solid rgba(255, 153, 51, .54); border-radius: 14px; color: var(--color-saffron); background: rgba(255, 153, 51, .1); }
.glass h2 { margin: 0 0 4px; color: var(--color-white); font-size: 1.08rem; font-weight: 800; line-height: 1.25; }
.glass p { margin: 0; color: rgba(255, 255, 255, .66); font-size: .84rem; line-height: 1.5; }

.trending__list { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.trending__list li { opacity: 0; animation: slide .6s var(--ease) var(--d) forwards; }
.trending__list button { display: grid; grid-template-columns: 18px minmax(0, 1fr) 70px 34px; align-items: center; gap: 10px; width: 100%; min-height: 40px; padding: 6px 8px; border: 0; border-radius: 10px; background: none; color: rgba(255, 255, 255, .86); font: inherit; font-size: .86rem; font-weight: 700; text-align: left; cursor: pointer; transition: background .25s ease; }
.trending__list button:hover { background: rgba(255, 255, 255, .08); }
.trending__rank { color: rgba(255, 255, 255, .4); font-variant-numeric: tabular-nums; }
.trending__name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trending__bar { height: 6px; overflow: hidden; border-radius: var(--radius-pill); background: rgba(255, 255, 255, .1); }
.trending__bar i { display: block; width: var(--w); height: 100%; border-radius: inherit; background: linear-gradient(90deg, var(--color-saffron), #ffcc99); transform-origin: left; animation: grow 1s var(--ease) calc(var(--d) + 200ms) both; }
.trending__n { color: #86efac; font-size: .8rem; text-align: right; font-variant-numeric: tabular-nums; }

.chart__head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; color: rgba(255, 255, 255, .7); font-size: .72rem; font-weight: 800; letter-spacing: .13em; text-transform: uppercase; }
.chart__pill { padding: 2px 9px; border-radius: var(--radius-pill); background: rgba(255, 255, 255, .1); letter-spacing: .04em; text-transform: none; }
.chart__sev { margin-top: 16px; }
.chart__label--tone { margin: 16px 0 8px; }
.panel--tone { border-top: 3px solid var(--color-saffron); }
.chart__score { display: flex; align-items: center; gap: 18px; margin-bottom: 16px; }
.chart__label { display: block; color: rgba(255, 255, 255, .6); font-size: .7rem; font-weight: 800; letter-spacing: .13em; text-transform: uppercase; }
.chart__sevname { display: inline-block; margin-top: 6px; padding: 3px 12px; border-radius: var(--radius-pill); background: var(--sev-wash); color: var(--sev); font-size: .78rem; font-weight: 800; text-transform: capitalize; }

/* ── body ── */
.body { position: relative; z-index: 2; padding-bottom: 80px; }

.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-top: -64px; }
.kpi { display: grid; gap: 4px; padding: 20px 22px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); box-shadow: var(--shadow-card); }
.kpi__label { color: var(--color-slate-500); font-size: .7rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
.kpi strong { color: var(--color-midnight); font-size: 2.1rem; font-weight: 800; line-height: 1.05; letter-spacing: -.03em; }
.kpi strong.accent { color: var(--color-saffron-action); }

.toolbar { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 14px 20px; margin: 48px 0 22px; }
.toolbar--float { align-items: center; margin-top: -60px; margin-bottom: 18px; padding: 14px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); box-shadow: var(--shadow-card); }
.eyebrow { margin: 0 0 4px; color: var(--color-saffron-ink); font-size: .72rem; font-weight: 800; letter-spacing: .15em; text-transform: uppercase; }
.toolbar__title { margin: 0; color: var(--color-midnight); font-size: 1.6rem; font-weight: 800; line-height: 1.2; letter-spacing: -.02em; }
.toolbar__title--sm { margin-right: auto; font-size: 1.15rem; }

.seg { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 4px; border: 1px solid var(--color-slate-200); border-radius: 12px; background: var(--color-slate-100); }
.seg button { min-height: 36px; padding: 6px 14px; border: 0; border-radius: 9px; background: none; color: var(--color-slate-600); font: inherit; font-size: .84rem; font-weight: 700; cursor: pointer; transition: background .25s ease, color .25s ease, box-shadow .25s ease; }
.seg button:hover { color: var(--color-midnight); }
.seg button.on { background: var(--color-white); color: var(--color-saffron-action); box-shadow: 0 1px 4px rgba(15, 23, 42, .12); }

.back { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 8px 14px; border: 1px solid var(--color-slate-200); border-radius: 10px; background: var(--color-white); color: var(--color-midnight); font: inherit; font-size: .86rem; font-weight: 700; cursor: pointer; transition: border-color .25s ease, background .25s ease, color .25s ease; }
.back:hover { border-color: var(--color-saffron-border); background: var(--color-saffron-wash); color: var(--color-saffron-ink); }
.back svg { transition: transform .25s ease; }
.back:hover svg { transform: translateX(-3px); }

.search { display: flex; flex: 1 1 240px; align-items: center; gap: 8px; min-height: 40px; padding: 0 12px; border: 1px solid var(--color-slate-200); border-radius: 10px; color: var(--color-slate-500); transition: border-color .2s ease, box-shadow .2s ease; }
.search:focus-within { border-color: var(--color-saffron); box-shadow: 0 0 0 3px rgba(255, 153, 51, .2); }
.search input { flex: 1; min-width: 0; border: 0; outline: none; background: transparent; color: var(--color-midnight); font: inherit; font-size: .9rem; }

.count-line { margin: 0 0 14px; color: var(--color-slate-500); font-size: .88rem; }
.count-line strong { color: var(--color-midnight); }

.grid { display: grid; gap: 20px; }
.grid--themes { grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
.rows { display: grid; gap: 12px; }

/* claim timeline */
.detail { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 28px; align-items: start; }
.timeline { position: relative; display: grid; gap: 18px; padding-left: 40px; }
.timeline::before { position: absolute; top: 10px; bottom: 10px; left: 13px; width: 2px; border-radius: 2px; background: linear-gradient(var(--color-saffron), var(--color-slate-200) 30%, var(--color-slate-200) 80%, transparent); content: ""; transform-origin: top; animation: grow-y 1.1s var(--ease) both; }

.side { position: sticky; top: calc(20px + v-bind('`${scrollOffset}px`')); display: grid; gap: 14px; margin-top: -60px; max-height: calc(100vh - 40px); overflow: auto; padding-bottom: 4px; scrollbar-width: thin; }
.panel { padding: 18px 20px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); box-shadow: var(--shadow-card); }
.panel h3 { margin: 0 0 12px; color: var(--color-slate-600); font-size: .68rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
.canon { margin: 0 0 12px; color: var(--color-midnight); font-size: .92rem; font-weight: 600; line-height: 1.55; }
.kv { display: grid; gap: 8px; margin: 0; font-size: .84rem; }
.kv div { display: grid; grid-template-columns: 96px minmax(0, 1fr); gap: 8px; }
.kv dt { color: var(--color-slate-400); font-weight: 700; }
.kv dd { margin: 0; color: var(--color-slate-700); }
.status { padding: 2px 9px; border-radius: var(--radius-pill); background: var(--color-slate-100); color: var(--color-slate-600); font-size: .74rem; font-weight: 800; text-transform: capitalize; }
.status--approved { background: #dcfce7; color: #166534; }
.status--rejected { background: var(--color-danger-wash); color: var(--color-danger-deep); }

.facet { display: grid; gap: 10px; margin: 0; padding: 0; list-style: none; }
.facet li { display: grid; grid-template-columns: minmax(0, 1fr) 26px; gap: 4px 10px; align-items: center; font-size: .82rem; line-height: 1.4; }
.facet__k { color: var(--color-slate-700); }
.facet__bar { grid-column: 1; height: 4px; overflow: hidden; border-radius: var(--radius-pill); background: var(--color-slate-100); }
.facet__bar i { display: block; width: var(--w); height: 100%; border-radius: inherit; background: var(--color-saffron); transform-origin: left; animation: grow .9s var(--ease) .3s both; }
.facet strong { grid-column: 2; grid-row: 1 / 3; color: var(--color-saffron-ink); text-align: right; font-variant-numeric: tabular-nums; }
.notes { display: grid; gap: 8px; margin: 0; padding-left: 18px; color: var(--color-slate-600); font-size: .82rem; line-height: 1.5; }

.pager { display: grid; gap: 10px; }
.pager__btn { display: grid; gap: 4px; padding: 14px 16px; border: 1px solid var(--color-slate-200); border-radius: var(--radius-card); background: var(--color-white); color: var(--color-midnight); font: inherit; font-size: .86rem; font-weight: 700; line-height: 1.4; text-align: left; cursor: pointer; transition: transform .3s var(--ease), border-color .3s ease, box-shadow .3s ease; }
.pager__btn:hover { transform: translateY(-2px); border-color: var(--color-saffron-border); box-shadow: var(--shadow-card-hover); }
.pager__btn span { color: var(--color-saffron-action); font-size: .7rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; }
.pager__btn--next { text-align: right; }

.empty { display: grid; justify-items: center; gap: 14px; padding: 60px 20px; color: var(--color-slate-500); text-align: center; }
.skeleton { height: 300px; margin-top: 40px; border-radius: var(--radius-card); background: linear-gradient(100deg, var(--color-slate-100) 30%, var(--color-white) 50%, var(--color-slate-100) 70%) 0 0 / 300% 100%; animation: shimmer 1.4s linear infinite; }

/* ── motion ── */
.rise { animation: rise .6s var(--ease) var(--d, 0ms) both; }
.swap-enter-active { transition: opacity .45s var(--ease), transform .45s var(--ease); }
.swap-leave-active { transition: opacity .2s ease, transform .2s ease; }
.swap-enter-from { opacity: 0; transform: translateY(18px); }
.swap-leave-to { opacity: 0; transform: translateY(-8px); }
.list-move { transition: transform .5s var(--ease); }

@keyframes rise { from { opacity: 0; transform: translateY(22px) scale(.985); } }
@keyframes slide { from { opacity: 0; transform: translateX(16px); } to { opacity: 1; transform: none; } }
@keyframes grow { from { transform: scaleX(0); } }
@keyframes grow-y { from { transform: scaleY(0); } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes shimmer { to { background-position: -300% 0; } }
@keyframes live {
  0% { box-shadow: 0 0 0 0 rgba(19, 136, 8, .55); }
  80%, 100% { box-shadow: 0 0 0 9px rgba(19, 136, 8, 0); }
}

/* ── responsive ── */
@media (max-width: 1000px) {
  .hero__inner { grid-template-columns: 1fr; gap: 28px; padding-top: 76px; padding-bottom: 100px; min-height: 0; }
  .hero__geo { right: -200px; opacity: .3; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .detail { grid-template-columns: 1fr; }
  .side { position: static; max-height: none; overflow: visible; margin-top: 0; grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .hero__inner { padding-top: 72px; padding-bottom: 88px; }
  h1 { font-size: 2.15rem; }
  .h1--cluster { font-size: 1.8rem; }
  .hero__lede { font-size: 1rem; }
  .hero__meta .sep { display: none; }
  .hero__kpis { gap: 12px 24px; }
  .hero__kpis strong { font-size: 1.6rem; }
  .hero__geo { display: none; }
  .glass { padding: 18px; }
  .kpi { padding: 16px; }
  .kpi strong { font-size: 1.7rem; }
  .toolbar__title { font-size: 1.3rem; }
  .seg { width: 100%; }
  .seg button { flex: 1; padding: 6px 8px; }
  .side { grid-template-columns: 1fr; }
  .timeline { padding-left: 30px; }
  .timeline::before { left: 9px; }
}

@media (prefers-reduced-motion: reduce) {
  .rise, .trending__list li, .trending__bar i, .facet__bar i, .timeline::before, .hero__geo .spin, .orbit, .live__dot, .skeleton { animation: none; opacity: 1; }
  .swap-enter-active, .swap-leave-active, .list-move { transition: none; }
}
</style>
