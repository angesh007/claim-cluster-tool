# Periodic reports

Monthly narrative-trend reports and daily/weekly instance-level reports, shown in the
explorer under **Reports** (`/explorer/?mode=reports`).

## Pipeline (manual for now)

```bash
python3 build_meta.py              # clusters.json -> clusters_meta.json (cluster names/tags)
python3 build_sentiment.py         # Gemini: one sentiment profile per cluster -> clusters_meta.json
python3 backfill_pub_dates.py      # Gemini: publication date for undated files -> pub_dates.json
python3 build_claims_index.py      # every claim in every file -> claims_index.json
python3 build_reports.py --all     # -> reports/{monthly,weekly,daily}/*.json + reports/index.json
```

Each step only redoes what changed:

- `backfill_pub_dates.py` skips files that are already answered (`--redo` retries null or low-confidence answers).
- `build_reports.py` reuses a month's narrative when that month's input is unchanged (`--force` regenerates).

## What each report contains

| | Monthly | Weekly / Daily |
|---|---|---|
| Date basis | publication date (month or day known) | publication date (exact day known) |
| Statistics | counts, severity, source types, sites, methods, harm categories, themes, top clusters and documents | same |
| Movement | vs previous month (absolute and %), rising and declining themes, 12-month volume | vs previous week or day |
| Narrative | Gemini: headline, summary, key movements, rhetorical patterns, watch-next | — |
| Instances | — | every claim with score, rebuttal, source, cluster |

All three use the same `aggregate()` and `compare()` in `build_reports.py`; only the period and the date field differ.

## Dates

- **Publication date** comes from the first of these that exists:
  1. `meta.published_date`
  2. a date in the file name
  3. a date in the URL path
  4. a "Published …" line at the top of the body
  5. a Gemini answer from `pub_dates.json`, used only when its confidence is high or medium

  Each claim records where its date came from in `pub_date_source`.
- **Weekly and daily reports** use the publication date too, so only claims whose publication date is known to
  the day are placed in a week or day; month-only and year-only dates appear in monthly reports (or none).
  `build_reports.py --all` also deletes weekly/daily reports (files and database rows) for periods that no longer
  have claims.
- **Detection date** (`detected_at` / `processed_at` in the entity file, otherwise the file's modification time)
  is still recorded on every claim in `claims_index.json` and the report rows, but no report groups by it.

## Narrative

The monthly narrative is written for a reader, not an analyst: it leads with the month's named narratives (the
rubric topic of each claim, e.g. "Infiltrates in all areas, including judiciary, army…"), who voiced them and the
articles or events that triggered them, and keeps numbers to a minimum (no internal terms such as clusters, scores
or coverage). The prompt gets, per narrative, its share of the month and example claims with speaker/outlet;
readable theme labels from `themes.json`; and the month's main article titles. When the previous month has fewer
than 10 claims (a collection gap), it is told not to describe the month as a surge. `key_movements` holds the
3-5 key narratives. Changing the prompt: edit `NARRATIVE_PROMPT` and bump `PROMPT_VERSION`.

It started from `generate_executive_summary()` / `generate_qualitative_insight()` in `ibee_askraj/UI/report3_t.py`
(same neutrality rules and model, `gemini-2.5-pro`); the rhetorical-patterns section keeps that analytical style.
Months with fewer than 3 dated claims get no narrative.

Options:

- `--no-llm`: statistics only
- `--llm-since YYYY-MM`: narratives only from that month on
- `--model`, `--thinking-budget`: cost controls

`GEMINI_API_KEY` is read from `.env`.

## Cluster sentiment

`build_sentiment.py` asks `gemini-2.5-flash` to read all of a cluster's claims together and stores one profile
per cluster as `cluster["sentiment"]` in `clusters_meta.json`:

- `tone` (hostile, alarmist, accusatory, mocking, critical-analytical, neutral-reporting)
- `tone_mix`: how many of the cluster's claims carry each tone
- `emotion`: fear, anger, contempt or none
- `intensity`: 1 restrained, 2 pointed, 3 inflammatory
- `voice`: own, reported or mixed
- `summary` and `confidence`

Answers are cached in `cluster_sentiment.json` by cluster and claim text, so only new or changed clusters
are sent again. `build_meta.py` re-applies the cache when it rebuilds `clusters_meta.json`.
Polarity is not used: every claim here is already flagged as critical, so tone is what differs.
