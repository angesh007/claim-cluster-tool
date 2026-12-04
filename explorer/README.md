# Claim clusters page

One embeddable Vue 3 page, `src/ClaimClustersPage.vue`, that renders `clusters_meta.json`
in the RSS Watch look (tokens, tricolor accent, navy hero, saffron accents). No header and no router.

Drill-down, all on one page:

1. **Themes**: trending panel, count-up totals and animated theme cards (trend line, score ring, share bar).
2. **Theme → clusters**: theme chart and KPIs, then ranked cluster rows you can search and sort.
3. **Cluster → claims**: a claim timeline with score, method, topic, harm, reasoning, an expandable rebuttal,
   source title/URL/authors/site/date/file, plus side panels (summary, severity mix, methods, sites, review notes).

Back/forward and shared links work through `?theme=` and `?cluster=`. Escape goes up one level.
All motion respects `prefers-reduced-motion`.

## Props

| prop | default | |
|---|---|---|
| `src` | `/api/explorer` | URL that returns `clusters_meta.json` |
| `syncUrl` | `true` | keep `?theme=` / `?cluster=` in the address bar |
| `scrollOffset` | `0` | height of a sticky app header (RSS Watch's is about 75) |

## Preview standalone

```bash
cd explorer && npm install && npm run build
cd .. && python3 review_server.py      # http://127.0.0.1:8777/explorer/
```

For live editing, run `python3 review_server.py --no-open` and `npm run dev` (port 5173 proxies `/api`).

## Drop into rss-watch-fe (Nuxt)

1. Copy `src/ClaimClustersPage.vue`, `src/data.js`, `src/components/cc/`, `src/components/SeverityBar.vue`
   into the app (for example `app/components/claim-clusters/`) and fix the relative imports.
   `TricolorAccent.vue` and `tokens.css` already exist there.
2. Put `clusters_meta.json` in `public/data/` (or serve it from a server route).
3. Add a page:

```vue
<!-- app/pages/claim-clusters.vue -->
<template>
  <ClientOnly><ClaimClustersPage src="/data/clusters_meta.json" :scroll-offset="75" /></ClientOnly>
</template>
```

`syncUrl` uses `history.pushState` with query params only. If it conflicts with Nuxt routing,
pass `:sync-url="false"`.
