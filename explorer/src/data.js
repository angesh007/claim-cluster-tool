import { reactive, computed } from 'vue'

// Served by review_server.py from clusters_meta.json (see --meta).
const DATA_URL = '/api/explorer'

export const TAG_INFO = {
  'adityanath-up': ['Adityanath & UP', 'Yogi Adityanath, his militia and policing in Uttar Pradesh.'],
  'anti-muslim-minorities': ['Anti-Muslim & minorities', 'RSS framed as targeting Muslims, Christians and other minorities.'],
  'ayodhya-mosques': ['Ayodhya & mosques', 'Babri demolition, Ayodhya mobilisation and mosque claims.'],
  'caste-brahminism': ['Caste & Brahminism', 'Upper-caste dominance, Dalit and OBC politics.'],
  'citizenship-caa': ['Citizenship & CAA', 'NRC / CAA framed as second-class citizenship.'],
  'communal-violence': ['Communal violence', 'Riots, lynchings and organised violence.'],
  'conversion': ['Conversion', 'Forced-conversion and reconversion narratives.'],
  'cow-protection': ['Cow protection', 'Gau rakshaks, beef bans and cow vigilantism.'],
  'diaspora-abroad': ['Diaspora & abroad', 'HAF, US / UK Sangh groups, textbooks and lobbying.'],
  'electoral-polarisation': ['Electoral polarisation', 'Riots and religion used for votes.'],
  'extremist-label': ['Extremist label', 'RSS described as extremist, militant or radical.'],
  'flag-constitution': ['Flag & Constitution', 'Tricolour, anthem and Constitution claims.'],
  'freedom-struggle-british': ['Freedom struggle & British', 'Role in independence and alleged British collaboration.'],
  'gandhi-assassination': ['Gandhi assassination', 'Godse, the 1948 ban and the assassination.'],
  'golwalkar-savarkar': ['Golwalkar & Savarkar', 'Claims built on the early ideologues.'],
  'gujarat-2002': ['Gujarat 2002', 'The 2002 riots and Modi as Chief Minister.'],
  'gurus-guruship': ['Gurus & guruship', 'Guru figures, bhakts and the Raj Guru framing.'],
  'hindu-rashtra': ['Hindu Rashtra', 'A de facto or de jure Hindu state.'],
  'hindu-supremacy': ['Hindu supremacy', 'Hindutva defined as supremacy or exclusion.'],
  'history-distortion': ['History distortion', 'Rewriting history and textbooks.'],
  'institutions-capture': ['Institutions capture', 'Judiciary, police, media and bureaucracy "captured".'],
  'islamist-comparison': ['Islamist comparison', 'RSS likened to ISIS, Taliban or Muslim Brotherhood.'],
  'love-jihad': ['Love jihad', 'Anti-Romeo squads and interfaith marriage.'],
  'low-value': ['Low value', 'Fragments or citations with little standalone meaning.'],
  'majoritarianism-ethnic-democracy': ['Majoritarianism', 'Ethnic democracy and second-class minorities.'],
  'media-trolls': ['Media & trolls', 'Media capture, troll armies and online abuse.'],
  'modi': ['Modi', 'Claims centred on Narendra Modi.'],
  'nazi-fascist-comparison': ['Nazi / fascist comparison', 'RSS likened to Nazis, fascists or Mussolini.'],
  'parallel-deep-state': ['Parallel / deep state', 'RSS as a shadow or deep state.'],
  'political-attack': ['Political attack', 'Insults and accusations by politicians.'],
  'sangh-network': ['Sangh network', 'Affiliates, charities and organisation structure.'],
  'vigilantes-militias': ['Vigilantes & militias', 'Bajrang Dal, cultural policing and militias.'],
  'victimhood-narrative': ['Victimhood narrative', 'Hindu grievance, "dying race" and Hinduphobia.'],
}

// Cluster sentiment (build_sentiment.py), warm = more charged, cool = more measured.
export const TONES = [
  { key: 'hostile', label: 'Hostile', color: '#b91c1c' },
  { key: 'alarmist', label: 'Alarmist', color: '#ea580c' },
  { key: 'accusatory', label: 'Accusatory', color: '#d97706' },
  { key: 'mocking', label: 'Mocking', color: '#a16207' },
  { key: 'critical-analytical', label: 'Critical-analytical', color: '#0f766e' },
  { key: 'neutral-reporting', label: 'Neutral reporting', color: '#64748b' },
]
export const toneInfo = k => TONES.find(t => t.key === k) || { key: k, label: k, color: '#94a3b8' }
export const EMOTION_LABEL = { fear: 'Fear', anger: 'Anger', contempt: 'Contempt', none: 'No strong emotion' }
export const VOICE_LABEL = { own: "Author's own claim", reported: 'Reported / quoted', mixed: 'Own and reported' }
export const INTENSITY_LABEL = { 1: 'Restrained', 2: 'Pointed', 3: 'Inflammatory' }

export const tagLabel = t => (TAG_INFO[t] || [t.replace(/-/g, ' ')])[0]
export const tagBlurb = t => (TAG_INFO[t] || [, ''])[1]

export function severity(score) {
  if (score == null) return 'none'
  if (score >= 7.5) return 'severe'
  if (score >= 6) return 'high'
  if (score >= 4.5) return 'medium'
  return 'low'
}

export const yearOf = d => (d && /^\d{4}/.test(d) ? d.slice(0, 4) : null)

export const fmt = (n, d = 1) => (n == null || Number.isNaN(n) ? '–' : Number(n).toFixed(d).replace(/\.0+$/, ''))

export function formatDate(d) {
  if (!d) return null
  const [y, m, day] = d.split('-')
  if (!m) return y
  const mon = new Date(Date.UTC(+y, +m - 1, 1)).toLocaleString('en', { month: 'short', timeZone: 'UTC' })
  return day ? `${+day} ${mon} ${y}` : `${mon} ${y}`
}

const avg = xs => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)

const state = reactive({ loading: true, error: null, raw: null })

function countBy(items, fn) {
  const out = {}
  for (const it of items) for (const k of [].concat(fn(it) ?? [])) if (k) out[k] = (out[k] || 0) + 1
  return out
}

function buildIndex(raw) {
  const clusters = raw.clusters.map(c => {
    const claims = (c.claims || []).filter(x => !x.excluded)
    const scores = claims.map(x => x.score).filter(x => typeof x === 'number')
    return {
      ...c,
      name: c.name || c.canonical_text,
      claims,
      tags: c.tags || [],
      scoreAvg: c.meta?.score_avg ?? avg(scores),
      scoreMax: c.meta?.score_max ?? (scores.length ? Math.max(...scores) : null),
      files: c.meta?.files ?? new Set(claims.map(x => x.source_file)).size,
      years: countBy(claims, x => yearOf(x.date)),
      docCategories: countBy(claims, x => x.doc_category),
      redFlags: claims.filter(x => x.red_flag).length,
    }
  })

  const allClaims = clusters.flatMap(c => c.claims.map(x => ({ ...x, clusterId: c.id })))
  const years = Object.keys(countBy(allClaims, x => yearOf(x.date))).sort()
  const yearRange = years.length
    ? Array.from({ length: +years.at(-1) - +years[0] + 1 }, (_, i) => String(+years[0] + i))
    : []

  const tagMap = {}
  for (const c of clusters) {
    for (const t of c.tags) {
      const e = (tagMap[t] ||= { tag: t, label: tagLabel(t), blurb: tagBlurb(t), clusters: [] })
      e.clusters.push(c)
    }
  }
  const tags = Object.values(tagMap).map(e => {
    const claims = e.clusters.flatMap(c => c.claims)
    const scores = claims.map(x => x.score).filter(x => typeof x === 'number')
    return {
      ...e,
      claimCount: claims.length,
      sourceCount: new Set(claims.map(x => x.source_file)).size,
      scoreAvg: avg(scores),
      scoreMax: scores.length ? Math.max(...scores) : null,
      years: countBy(claims, x => yearOf(x.date)),
      severityMix: countBy(claims, x => severity(x.score)),
      // claim-weighted tone mix across the theme's clusters
      toneMix: e.clusters.reduce((m, c) => {
        for (const [t, n] of Object.entries(c.sentiment?.tone_mix || {})) m[t] = (m[t] || 0) + n
        return m
      }, {}),
      top: [...e.clusters].sort((a, b) => b.claims.length - a.claims.length).slice(0, 3),
    }
  }).sort((a, b) => b.claimCount - a.claimCount)

  const docMap = {}
  for (const x of allClaims) {
    const d = (docMap[x.source_file] ||= {
      file: x.source_file, path: x.source_path, title: x.doc_title || x.source_file,
      url: x.doc_url, site: x.site, date: x.date, dateSource: x.date_source,
      category: x.doc_category, authors: x.doc_authors || [], docScore: x.doc_score,
      claims: [], clusterIds: new Set(),
    })
    d.claims.push(x)
    d.clusterIds.add(x.clusterId)
  }
  const docs = Object.values(docMap).map(d => ({
    ...d,
    clusterIds: [...d.clusterIds],
    scoreAvg: avg(d.claims.map(x => x.score).filter(x => typeof x === 'number')),
  }))

  // "Recent" = the last three years that have any dated claim.
  const recentFrom = yearRange.length ? String(+yearRange.at(-1) - 2) : null
  const momentum = years => {
    const dated = Object.values(years).reduce((a, b) => a + b, 0)
    const recent = Object.entries(years).filter(([y]) => recentFrom && y >= recentFrom).reduce((a, [, n]) => a + n, 0)
    return { dated, recent, share: dated ? recent / dated : 0 }
  }
  for (const c of clusters) c.momentum = momentum(c.years)
  for (const t of tags) t.momentum = momentum(t.years)

  const clusterById = Object.fromEntries(clusters.map(c => [c.id, c]))

  return {
    raw, clusters, clusterById, tags, docs, allClaims, yearRange, recentFrom,
    claimYears: countBy(allClaims, x => yearOf(x.date)),
    datedClaims: allClaims.filter(x => yearOf(x.date)).length,
    harmCategories: countBy(allClaims, x => x.categories),
    docCategories: countBy(allClaims, x => x.doc_category),
    severityMix: countBy(allClaims, x => severity(x.score)),
    scoreAvg: avg(allClaims.map(x => x.score).filter(x => typeof x === 'number')),
    redFlags: allClaims.filter(x => x.red_flag).length,
    builtAt: raw.meta_built_at || raw.saved_at || raw.generated_at,
  }
}

const index = computed(() => (state.raw ? buildIndex(state.raw) : null))

export async function loadData(url = DATA_URL) {
  state.loading = true
  state.error = null
  try {
    const res = await fetch(url)
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
    state.raw = await res.json()
  } catch (e) {
    state.error = `Could not load ${url}: ${e.message}`
  } finally {
    state.loading = false
  }
}

export function useData() {
  return { state, index }
}
