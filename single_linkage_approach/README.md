# Single-linkage approach (archived 2026-11-25)

The project's outputs as they were with the original **single-linkage** clustering, kept before the switch
to the hybrid method (single linkage with a cohesion floor). Nothing here is used by the app any more;
it is a frozen copy for comparison and rollback.

| File | What it is |
|---|---|
| `clusters.json` | reviewed single-linkage clusters (370 clusters, 866 claims) |
| `clusters_meta.json` | the explorer's data: names, themes, sentiment, claim details |
| `cluster_names.tsv`, `cluster_names.json` | cluster names and themes |
| `cluster_sentiment.json` | Gemini sentiment per cluster |
| `claims_index.json` | every claim with dates and its single-linkage cluster |
| `reports/` | monthly, weekly and daily reports built on these clusters |

To roll back, copy these files back to the project folder and restart `review_server.py`.
