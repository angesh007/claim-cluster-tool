# Linkage experiment: complete vs single linkage

Tests whether **complete-linkage clustering** gives better clusters than the **single-linkage** method in
`build_clusters.py`. It only re-clusters. It reuses the existing claims, the cached Gemini embeddings and the
link rule, calls no API, and writes only to `experiment/results/`.

## Run

```bash
~/Desktop/CodeBase/.venv/bin/python experiment/complete_linkage.py                   # cosine 0.92, as in production
~/Desktop/CodeBase/.venv/bin/python experiment/complete_linkage.py --threshold 0.90  # try another threshold
python3 review_server.py                                                             # view at http://127.0.0.1:8777/experiment
```

The default `python3` has no numpy, so use the CodeBase venv. A run takes about 2.5 minutes, mostly the
threshold sweep.

## Inputs (read only)

| File | Used for |
|---|---|
| `clusters.json.backups/clusters-before-review-20261029.json` | the 3,573 claims and their original single-linkage clusters |
| `clusters.embcache.json` | Gemini `gemini-embedding-001` vectors, one per distinct text (3,317) |
| `clusters.json` | the human-reviewed clusters (370 clusters, 866 claims), used as the reference |

## Method

Two distinct texts are **linked** with exactly the `build_clusters.py` rule:

- word-trigram Jaccard ≥ 0.55,
- or containment ≥ 0.80 (with at least 3 trigrams),
- or embedding cosine ≥ the threshold (0.92).

The two methods differ only in how links become clusters:

- **Single linkage** (existing): a cluster is any chain of links. A–B and B–C puts A, B and C together.
- **Complete linkage** (experiment): a cluster is a group in which **every** pair is linked. It works
  agglomeratively: repeatedly merge the two groups whose weakest cross pair is strongest, while that pair
  is still ≥ the threshold. A lexical link counts as similarity 1.0; otherwise the cosine is used.

Every complete-linkage group lies inside one single-linkage chain, so complete linkage can only **split**
single-linkage clusters, never merge them.

Each claim still belongs to exactly one cluster. `also_fits` lists claims that would *also* fully qualify
for another complete-linkage cluster (linked to every member there): the overlap this method can detect.

## Evaluation

Results are compared against the human-reviewed clusters using pairwise **precision** (claims put together
that the review also kept together) and **recall** (review pairs that the method also put together), on the
866 reviewed claims.

Caveat: the review started from single-linkage output and includes 12 manual merges that neither method
can make. The reference therefore favours single linkage on recall.

## Results at cosine 0.92 (2026-11-19)

| Measure | Single | Complete |
|---|---|---|
| Clusters with 2+ claims | 382 | 397 |
| Largest cluster | 22 | 5 |
| Precision | 82.9% | **99.8%** |
| Recall | **82.5%** | 62.6% |
| F1 | **0.827** | 0.769 |
| Reviewed clusters reproduced exactly (of 370) | **355** | 342 |
| Clusters mixing reviewed clusters | 2 | **1** |
| Clusters with a pair below cosine 0.80 | 4 | **0** |

The recomputed single linkage gives 383 clusters against the original 382, which confirms the setup
reproduces the baseline.

Threshold sweep (F1, largest cluster):

| Cosine | Single | Complete |
|---|---|---|
| 0.88 | 0.035 (937) | **0.791** (9) |
| 0.90 | 0.357 (163) | **0.793** (6) |
| 0.92 | **0.827** (22) | 0.769 (5) |
| 0.94 | **0.776** (11) | 0.700 (5) |
| 0.96 | **0.709** (6) | 0.675 (5) |

## What it shows

- **Complete linkage removes chaining.** No cluster has a weak pair, and almost nothing is grouped
  wrongly. C00001 (22 claims) breaks into 6 groups plus 4 single claims. The "Patel banned the RSS" claims
  separate cleanly from "Godse was an RSS member", as the review did by hand.
- **But it over-splits.** One claim worded several ways becomes several small clusters (C00001's Godse
  claim lands in 5 pieces), so recall falls and F1 at 0.92 is lower than single linkage.
- **It is far more robust to the threshold.** Single linkage collapses into one 937-claim chain at 0.88.
  Complete linkage stays near F1 0.79 from 0.88 to 0.92, with its best F1 (0.793) at 0.90.
- **Possible next step:** complete linkage at about 0.90, or a hybrid (single linkage, but refuse a merge
  whose weakest pair falls below about 0.80). Either may beat both methods; this experiment does not test
  them yet.

## Outputs (`experiment/results/`)

- `complete_linkage_clusters.json`: complete-linkage clusters with their weakest link, cohesion, source
  single/reviewed clusters, `also_fits` and the claims.
- `single_linkage_clusters.json`: the original clusters with the same cohesion measures, and the
  complete-linkage parts each was split into.
- `comparison.json`: all metrics, the sweep, and the review-case check (C00001, C00002, C00006).

---

# Experiment 2: hybrid linkage (2026-11-23)

Keeps **single linkage as the main method** and uses the complete-linkage idea only to stop bad chains,
so clusters don't shrink to the 2–5 claims complete linkage produces.

```bash
~/Desktop/CodeBase/.venv/bin/python experiment/hybrid_linkage.py                 # grid + best setting (~2.5 min)
~/Desktop/CodeBase/.venv/bin/python experiment/hybrid_linkage.py --threshold 0.92 --floor 0.85
python3 review_server.py                                                         # http://127.0.0.1:8777/experiment/hybrid
```

**Hybrid A, "single linkage with a floor" (main candidate).** Claims join through chains as before,
strongest link first. A merge is refused only when the merged cluster would contain a pair whose
similarity is below the **floor**.

**Hybrid B, "split weak clusters".** Run single linkage, then re-cluster with complete linkage only the
clusters whose weakest pair is below the floor.

Grid tested: link threshold 0.88 / 0.90 / 0.92 × floor 0.70 / 0.75 / 0.80 / 0.85. The best was
Hybrid A at **threshold 0.90, floor 0.85**.

| Measure | Single 0.92 | Complete 0.92 | **Hybrid A 0.90 / 0.85** | Hybrid B 0.90 / 0.85 |
|---|---|---|---|---|
| F1 vs review | 0.827 | 0.769 | **0.861** | 0.804 |
| Precision | 82.9% | 99.8% | 91.2% | 95.3% |
| Recall | 82.5% | 62.6% | 81.6% | 69.5% |
| Claims grouped | 871 | 852 | **1,137** | 1,108 |
| Largest cluster | 22 | 5 | 16 | 7 |
| Clusters of 5–9 / 10+ claims | 7 / 2 | 2 / 0 | **25 / 4** | 15 / 0 |
| Clusters with a pair below cosine 0.80 | 4 | 0 | 0 | 0 |
| Clusters mixing reviewed clusters | 2 | 1 | 9 | 6 |

The safer alternative keeps the production threshold: **Hybrid A at 0.92 / 0.85** gives F1 0.854,
precision 96.3%, recall 76.8% and a largest cluster of 14, but groups fewer claims (864).

**Takeaways**

- Hybrid A is the first method to beat single linkage. It is more precise, recall barely drops, and it
  keeps large clusters while removing every weak chain (18 chains were cut).
- It groups **266 more claims** than single linkage at 0.92, because it can safely use the lower 0.90
  threshold. Those claims were never reviewed, so the scores don't cover them; check them in the
  **"New, unreviewed"** tab.
- It also mixes 9 pairs of reviewed clusters, against 2 for single linkage. Some of these may be the same
  claims the human review merged by hand.
- Hybrid B over-splits, like complete linkage.

Outputs: `results/hybrid_clusters.json` (clusters plus the cut chains with their parts) and
`results/hybrid_comparison.json` (grid, scorecard, size buckets).
