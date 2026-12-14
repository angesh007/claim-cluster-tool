# Claim cluster pipeline

Turns the entity JSON files (`Entity_with_rebuttal/`) into clusters, themes, sentiment and periodic
reports for the explorer UI. Every step is a Python script in this folder. Every Gemini call is code
with its prompt in the script, and every answer is cached, so new data only pays for what is new.

## Run it

```bash
python3 run_pipeline.py --recluster    # new files arrived: rebuild clusters, then stop for review
python3 review_server.py               # review clusters at http://127.0.0.1:8777/ and Save
python3 run_pipeline.py                # name, enrich, classify, date, index, report
python3 review_server.py               # explorer at http://127.0.0.1:8777/explorer/
```

Other options:

- `--no-llm`: no Gemini calls at all
- `--llm-since 2025-01`: monthly narratives only from that month on
- `--from build_meta`: resume from a step

`GEMINI_API_KEY` is read from `.env`.

## Steps

| # | Script | What it does | Gemini? | Prompt (in the script) | Cache / output |
|---|---|---|---|---|---|
| 1 | `build_clusters.py` | Groups claims with **Hybrid A** (since 2026-11-25): single linkage on word overlap and `gemini-embedding-001` similarity (cosine ≥ 0.90), but a join is refused if two claims in the cluster would be less similar than the 0.85 floor. `--keep-review` keeps every reviewed cluster exactly as reviewed. Needs numpy (`~/Desktop/CodeBase/.venv`). The old single-linkage outputs are in `single_linkage_approach/`. | Embeddings only | — | `clusters.embcache.json` → `clusters.json` |
| — | `review_server.py` + `review.html` | **Human review**: approve, split, merge or exclude clusters. | No | — | `clusters.json` |
| 2 | `build_cluster_names.py` | Short name + 1–3 theme tags for each new cluster. Names are remembered by member claims, so they survive ID renumbering, and manual edits in the TSV are never overwritten. | `gemini-2.5-flash` | `PROMPT` | `cluster_names.json` → `cluster_names.tsv` |
| 3 | `build_meta.py` | Drops singleton and rejected clusters; adds source metadata, dates and names; re-applies sentiment. | No | — | `clusters_meta.json` |
| 4 | `build_sentiment.py` | One tone profile per cluster: tone, tone mix, emotion, intensity, voice, summary. | `gemini-2.5-flash` | `PROMPT` | `cluster_sentiment.json` → `clusters_meta.json` |
| 5 | `backfill_pub_dates.py` | Publication date for files with no date in their metadata, URL or text. | `gemini-2.5-flash` | `PROMPT` | `pub_dates.json` |
| 6 | `build_claims_index.py` | Every claim in every file, with publication and detection dates and its cluster/themes. | No | — | `claims_index.json` |
| 7 | `build_reports.py` | Monthly, weekly and daily statistics and movement, all by publication date (weekly/daily only for claims dated to the day). The monthly report adds a narrative adapted from `report3_t.py`. | `gemini-2.5-pro` (monthly only) | `NARRATIVE_PROMPT` | `reports/…` (narratives are cached in each monthly report by input hash) |

Shared pieces:

- `gemini_rest.py`: the Gemini client. Standard library only, with retries, JSON-schema replies and token/cost tracking.
- `themes.json`: the theme list used for tagging. Keep it in sync with `TAG_INFO` in `explorer/src/data.js`.

## Editing prompts

Each prompt is a plain string constant at the top of its script:

- `PROMPT` in `build_cluster_names.py`, `build_sentiment.py` and `backfill_pub_dates.py`
- `NARRATIVE_PROMPT` in `build_reports.py`

The JSON shape Gemini must return is the `SCHEMA` / `NARRATIVE_SCHEMA` next to it.

The caches don't notice a prompt change. To redo results with a new prompt:

- **Cluster names:** `python3 build_cluster_names.py --rename <IDs>`
- **Sentiment:** `python3 build_sentiment.py --force`
- **Publication dates:** `python3 backfill_pub_dates.py --redo`
- **Monthly narratives:** `python3 build_reports.py --all --force`
  (or bump `PROMPT_VERSION` in `build_reports.py`: every cached narrative then counts as out of date;
  regenerate one month with `python3 build_reports.py --monthly 2026-11 --force`)

## What is still manual

- **Cluster review**: deciding that two statements really are the same claim. The tool helps; a person decides.
- **Theme list**: adding a theme means editing `themes.json` and `TAG_INFO` in `explorer/src/data.js`.
- **Detection date**: comes from the file's modification time unless the source pipeline writes `detected_at`. It is recorded per claim but no report groups by it.

## UI

`explorer/` holds the Vue page (`ClaimClustersPage.vue`). Rebuild it with `cd explorer && npm run build`
after UI changes. `review_server.py` serves it at `/explorer/`, with its data at `/api/explorer` and `/api/reports/…`.

## Where the data lives: local or database (`database_root`)

`storage.py` decides, using `database_root` in `.env`:

| `database_root` | Pipeline writes | App and scripts read |
|---|---|---|
| `local` | local files only | local files |
| `live`, or not set | local files **and** PostgreSQL | PostgreSQL |

Only the **final explorer data** goes to the database, in schema `DB_SCHEMA` (connection: `DB_HOST`, `DB_PORT`,
`DB_NAME`, `DB_USER`, `DB_PASSWORD`):

| Table | Holds |
|---|---|
| `claim_cluster_meta` | top-level explorer fields, one row with key `explorer` |
| `claim_cluster_clusters` | one row per cluster: id, position, name, tags, claim count, full data |
| `claim_cluster_reports` | one row per report: kind (`index` / `monthly` / `weekly` / `daily`), period, data |

`clusters.json`, the caches, `claims_index.json` and `experiment/` stay local.

Commands:

- **First setup / re-push:** `~/Desktop/CodeBase/.venv/bin/python migrate_db.py` creates the tables if missing,
  pushes `clusters_meta.json` and `reports/`, then verifies the database against the local files.
  `--check` only compares.
- **Live mode needs psycopg2,** so run the app and the pipeline with the venv:
  `~/Desktop/CodeBase/.venv/bin/python review_server.py`. `run_pipeline.py` already uses it for every step.
- **Caching:** the server warms the explorer data at start-up and re-checks the database at most once a minute.
