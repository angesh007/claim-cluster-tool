# Claim Cluster Tool

Clusters fact-check claims into topics (Hybrid A: single linkage + cohesion floor 0.85,
Jaccard/containment on word trigrams or Gemini-embedding cosine ≥ 0.90), names and themes them,
and builds monthly / weekly / daily reports. The **explorer** (Vue, `explorer/`) shows it all:
themes → clusters → claims, plus the reports.

## Deploy to Render (explorer only)

The repo includes `render.yaml`, so:

1. Render dashboard → **New → Blueprint** → pick this repository → **Apply**.
   (Or **New → Web Service** by hand: runtime Python, build `pip install -r requirements.txt`,
   start `python review_server.py --host 0.0.0.0 --no-open`, env `EXPLORER_ONLY=1`,
   `database_root=local`.)
2. Open the service URL — `/` redirects to `/explorer/`.

What the deployment serves (`EXPLORER_ONLY=1`):

| Path | |
|---|---|
| `/explorer/` | the explorer app (built files in `explorer/dist`, committed) |
| `/api/explorer` | cluster data (`clusters_meta.json`) |
| `/api/reports/...` | reports (`reports/`) |
| `/healthz` | health check |

Everything else (review tool, saving, experiment pages) returns 404 / 403 — it is read-only.

**Data source.** `database_root=local` serves the JSON files in this repo. To read from
PostgreSQL instead, set `database_root=live` and fill `DB_HOST`, `DB_NAME`, `DB_USER`,
`DB_PASSWORD` (and `DB_PORT`, `DB_SCHEMA`) in the Render environment. To update a `local`
deployment, rerun the pipeline locally, commit `clusters_meta.json` + `reports/`, and push.

## Run locally

```bash
cp .env.example .env    # fill in GEMINI_API_KEY (pipeline) and DB_* (live mode)
python3 review_server.py                       # review tool at /, explorer at /explorer/
EXPLORER_ONLY=1 database_root=local python3 review_server.py   # same as the Render deployment
```

Explorer development: `cd explorer && npm install && npm run dev` (then `npm run build` to
refresh `explorer/dist` before committing).

## Pipeline

See [PIPELINE.md](PIPELINE.md) and [REPORTS.md](REPORTS.md). `run_pipeline.py` runs every step
(needs `numpy`, a Gemini key, and the source claims). Method write-up:
[docs/Hybrid_Clustering_Method.pdf](docs/Hybrid_Clustering_Method.pdf); linkage experiments in
[experiment/](experiment/README.md).
