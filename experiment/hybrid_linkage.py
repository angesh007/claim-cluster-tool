#!/usr/bin/env python3
"""
hybrid_linkage.py — EXPERIMENT 2: keep SINGLE linkage as the main method and
use the complete-linkage idea only where it helps: to stop bad chains.

Same inputs and link rule as complete_linkage.py (no API calls, results only in
experiment/results/). Two hybrids are tested:

  Hybrid A — "single linkage with a floor"  (the main candidate)
      Claims still join through chains of links (single linkage), strongest
      links first. A merge is REFUSED only if it would put two claims in one
      cluster whose similarity is below FLOOR. Large paraphrase clusters
      survive; only chains that drift to a different claim are cut.

  Hybrid B — "split weak clusters with complete linkage"
      Run single linkage; any cluster whose weakest pair is below FLOOR is
      re-clustered with complete linkage. Other clusters are left as they are.

Similarity of a pair = 1.0 for a lexical link (same sentence re-quoted or cut),
otherwise the embedding cosine — the same as in complete_linkage.py.

A grid of THRESHOLD (link) × FLOOR (cohesion) is evaluated against the
human-reviewed clusters; the best Hybrid A setting is written out in full.

Outputs (experiment/results/):
  hybrid_clusters.json     clusters of the chosen Hybrid A setting, with parts per single cluster
  hybrid_comparison.json   grid, scorecard (single / complete / hybrid A / hybrid B), size buckets

Usage (needs numpy — the CodeBase venv):
  ~/Desktop/CodeBase/.venv/bin/python experiment/hybrid_linkage.py
  ~/Desktop/CodeBase/.venv/bin/python experiment/hybrid_linkage.py --threshold 0.92 --floor 0.80
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from complete_linkage import (BASELINE, EMBEDDINGS, OUT, REVIEWED, cohesion, complete_linkage,  # noqa: E402
                              components, lexical_links, pair_scores, size_stats, text_hash)

THRESHOLDS = (0.88, 0.90, 0.92)
FLOORS = (0.70, 0.75, 0.80, 0.85)
SIZE_BUCKETS = (("2", 2, 2), ("3-4", 3, 4), ("5-9", 5, 9), ("10+", 10, 10**9))


def floor_linkage(nodes: list[int], sim: np.ndarray, th: float, floor: float) -> list[list[int]]:
    """Hybrid A inside one single-linkage component: single-link merges, strongest
    link first, refused when the merged group would hold a pair below `floor`."""
    if len(nodes) == 1:
        return [nodes]
    sub = sim[np.ix_(nodes, nodes)]
    ii, jj = np.where(np.triu(sub >= th, 1))
    order = np.argsort(-sub[ii, jj], kind="stable")
    group = {n: [n] for n in nodes}          # node -> its group's member list (shared object)
    for k in order:
        a, b = nodes[ii[k]], nodes[jj[k]]
        ga, gb = group[a], group[b]
        if ga is gb:
            continue
        if float(sim[np.ix_(ga, gb)].min()) < floor:   # would join two clearly different claims
            continue
        merged = ga + gb
        for n in merged:
            group[n] = merged
    seen, out = set(), []
    for n in nodes:
        g = group[n]
        if id(g) not in seen:
            seen.add(id(g))
            out.append(sorted(g))
    return out


def buckets(groups: list[list[str]]) -> dict:
    sizes = [len(g) for g in groups if len(g) > 1]
    return {name: sum(1 for s in sizes if lo <= s <= hi) for name, lo, hi in SIZE_BUCKETS}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--threshold", type=float, help="write out this link threshold (default: best F1 in the grid)")
    ap.add_argument("--floor", type=float, help="write out this floor (default: best F1 in the grid)")
    args = ap.parse_args()
    t0 = time.time()

    base = json.load(open(BASELINE, encoding="utf-8"))
    params, members = base["params"], base["members"]
    reviewed = json.load(open(REVIEWED, encoding="utf-8"))
    gold = {k: c["id"] for c in reviewed["clusters"] for k in c["member_keys"]}
    cache = json.load(open(EMBEDDINGS, encoding="utf-8"))

    by_norm = defaultdict(list)
    for k, m in members.items():
        by_norm[m["norm"]].append(k)
    uniq = sorted(by_norm)
    n = len(uniq)
    vec = np.asarray([cache[text_hash(u)] for u in uniq], dtype="float32")
    vec /= np.linalg.norm(vec, axis=1, keepdims=True) + 1e-9
    cos = vec @ vec.T
    sim = cos.copy()
    for a, b in lexical_links(uniq, params["jaccard"], params["containment"]):
        sim[a, b] = sim[b, a] = 1.0
    np.fill_diagonal(sim, 1.0)
    expand = lambda groups: [sorted(k for i in g for k in by_norm[uniq[i]]) for g in groups]
    claims_of = lambda g: sum(len(by_norm[uniq[i]]) for i in g)

    def labels(groups) -> dict:
        lab = {k: i for i, g in enumerate(expand(groups)) for k in g}
        return lab

    def evaluate(groups) -> dict:
        ex = expand(groups)
        multi = [g for g in groups if claims_of(g) > 1]
        weak = sum(1 for g in multi if cohesion(g, cos)["min_cosine"] < 0.80)
        return {**size_stats(ex), **pair_scores(labels(groups), gold), "size_buckets": buckets(ex),
                "clusters_min_cosine_below_0_80": weak}

    comp_cache: dict[float, list] = {}
    cl_cache: dict[tuple, list] = {}

    def complete_of(c: list[int], th: float) -> list[list[int]]:
        key = (th, tuple(c))                  # complete linkage does not depend on the floor
        if key not in cl_cache:
            cl_cache[key] = complete_linkage(c, sim, th) if len(c) > 1 else [c]
        return cl_cache[key]

    def run(th: float, floor: float | None):
        """single, complete, hybrid A, hybrid B at one threshold (A/B need a floor)."""
        if th not in comp_cache:
            comp_cache[th] = components(n, np.argwhere(np.triu(sim >= th, 1)).tolist())
        comps = comp_cache[th]
        out = {"single": comps}
        if floor is None:
            out["complete"] = [g for c in comps for g in complete_of(c, th)]
            return out
        out["hybrid_a"] = [g for c in comps for g in floor_linkage(c, sim, th, floor)]
        hb = []
        for c in comps:
            weakest = float(sim[np.ix_(c, c)].min()) if len(c) > 1 else 1.0
            hb.extend(complete_of(c, th) if weakest < floor else [c])
        out["hybrid_b"] = hb
        return out

    # ── grid ──
    grid, baselines = [], {}
    for th in THRESHOLDS:
        base_runs = run(th, None)
        baselines[th] = {"single": evaluate(base_runs["single"]), "complete": evaluate(base_runs["complete"])}
        for fl in FLOORS:
            r = run(th, fl)
            grid.append({"threshold": th, "floor": fl, "hybrid_a": evaluate(r["hybrid_a"]),
                         "hybrid_b": evaluate(r["hybrid_b"])})
            print(f"  t={th} floor={fl}: A F1 {grid[-1]['hybrid_a']['f1']} largest {grid[-1]['hybrid_a']['largest']} · "
                  f"B F1 {grid[-1]['hybrid_b']['f1']} · single F1 {baselines[th]['single']['f1']}")

    best = max(grid, key=lambda g: (g["hybrid_a"]["f1"], g["threshold"]))
    th = args.threshold if args.threshold is not None else best["threshold"]
    fl = args.floor if args.floor is not None else best["floor"]
    print(f"writing Hybrid A at threshold {th}, floor {fl}")

    # ── chosen setting, written out in full ──
    r = run(th, fl)
    hyb = sorted([g for g in r["hybrid_a"] if claims_of(g) > 1], key=lambda g: (-claims_of(g), g[0]))
    single_t = r["single"]
    hid = {}
    for i, g in enumerate(hyb):
        for x in g:
            hid[x] = f"HY{i + 1:05d}"
    base_of = {k: c["id"] for c in base["clusters"] for k in c["member_keys"]}

    def claim(k: str) -> dict:
        m = members[k]
        return {"key": k, "text": m["text"], "file": m["file"], "score": m.get("score"),
                "doc_title": m.get("doc_title", ""), "single_cluster": base_of.get(k),
                "reviewed_cluster": gold.get(k)}

    clusters = []
    for i, g in enumerate(hyb):
        keys = sorted(k for x in g for k in by_norm[uniq[x]])
        weakest = float(sim[np.ix_(g, g)][np.triu_indices(len(g), 1)].min()) if len(g) > 1 else 1.0
        clusters.append({"id": f"HY{i + 1:05d}", "size": len(keys), "distinct_texts": len(g),
                         "weakest_link": round(weakest, 4), **cohesion(g, cos),
                         "single_clusters": sorted({base_of[k] for k in keys if k in base_of}),
                         "reviewed_clusters": sorted({gold[k] for k in keys if k in gold}),
                         "claims": [claim(k) for k in keys]})

    # single-linkage chains (at this threshold) that the hybrid cut, with their parts
    changed = []
    for comp in single_t:
        if claims_of(comp) < 2:
            continue
        parts = defaultdict(list)
        for x in comp:
            parts[hid.get(x, "singleton")].extend(by_norm[uniq[x]])
        if len(parts) > 1:
            keys = sorted(k for x in comp for k in by_norm[uniq[x]])
            changed.append({"single_clusters": sorted({base_of[k] for k in keys if k in base_of}),
                            "size": len(keys), **cohesion(comp, cos),
                            "label": members[keys[0]]["text"][:160],
                            "parts": [{"id": p, "claims": [claim(k) for k in sorted(ks)]}
                                      for p, ks in sorted(parts.items(), key=lambda kv: (kv[0] == "singleton", -len(kv[1])))]})
    changed.sort(key=lambda c: -c["size"])

    chosen = next(g for g in grid if g["threshold"] == th and g["floor"] == fl)
    comparison = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "chosen": {"threshold": th, "floor": fl, "picked_by": "argument" if args.threshold or args.floor else "best Hybrid A F1"},
        "production_threshold": params["semantic_merge"],
        "scorecard": {
            "single_0_92": baselines[params["semantic_merge"]]["single"],
            "complete_0_92": baselines[params["semantic_merge"]]["complete"],
            "hybrid_a": chosen["hybrid_a"],
            "hybrid_b": chosen["hybrid_b"],
        },
        "chains_cut": len(changed),
        "grid": grid,
        "baselines": {str(k): v for k, v in baselines.items()},
        "gold_note": ("Reference = human-reviewed clusters (866 claims), which started from single-linkage output "
                      "at 0.92 and favour it on recall."),
    }
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "hybrid_clusters.json"), "w", encoding="utf-8") as fh:
        json.dump({"threshold": th, "floor": fl, "clusters": clusters, "changed": changed}, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "hybrid_comparison.json"), "w", encoding="utf-8") as fh:
        json.dump(comparison, fh, ensure_ascii=False, indent=1)
    s, a = comparison["scorecard"]["single_0_92"], comparison["scorecard"]["hybrid_a"]
    print(f"single@0.92 : {s['clusters_2plus']} clusters, largest {s['largest']}, P {s['precision']} R {s['recall']} F1 {s['f1']}")
    print(f"hybrid A    : {a['clusters_2plus']} clusters, largest {a['largest']}, P {a['precision']} R {a['recall']} F1 {a['f1']} "
          f"(t={th}, floor={fl}); {len(changed)} chains cut")
    print(f"done in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
