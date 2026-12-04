#!/usr/bin/env python3
"""
complete_linkage.py — EXPERIMENT: re-cluster the same claims with COMPLETE
linkage and compare it with the existing SINGLE-linkage result.

Nothing is recomputed upstream: it reads the original claims and their
single-linkage clusters (the pre-review backup), the cached Gemini embeddings
(clusters.embcache.json) and the human-reviewed clusters (clusters.json).
No API calls. Results go to experiment/results/ only; no project file changes.

Same link rule as build_clusters.py, so only the linkage differs:
  two distinct texts are LINKED when
    word-trigram Jaccard >= 0.55, or containment >= 0.80 (>= 3 trigrams), or
    embedding cosine >= THRESHOLD (0.92)
  single linkage   : a cluster = any chain of links (connected component)
  complete linkage : a cluster = a group where EVERY pair is linked
                     (agglomerative: repeatedly merge the two groups whose
                      weakest cross pair is strongest, while it is >= THRESHOLD)

Pair similarity used for complete linkage: 1.0 for a lexical link (same
sentence, re-quoted or cut), otherwise the embedding cosine.

Complete linkage only ever SPLITS single-linkage clusters (a group where every
pair links is always inside one chain). A claim still belongs to one cluster,
but "also_fits" lists other complete-linkage clusters it would ALSO fully
qualify for (linked to every member) — the overlap the method can see.

Outputs (experiment/results/):
  complete_linkage_clusters.json   clusters with 2+ claims, cohesion, origin, also_fits
  single_linkage_clusters.json     the original clusters with the same cohesion stats
  comparison.json                  metrics, threshold sweep, review-case check

Usage (needs numpy — use the CodeBase venv):
  ~/Desktop/CodeBase/.venv/bin/python experiment/complete_linkage.py
  ~/Desktop/CodeBase/.venv/bin/python experiment/complete_linkage.py --threshold 0.90
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import time
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from build_clusters import shingles, text_hash  # noqa: E402  (same trigram + hash rules)

BASELINE = os.path.join(ROOT, "clusters.json.backups", "clusters-before-review-20261029.json")
REVIEWED = os.path.join(ROOT, "clusters.json")
EMBEDDINGS = os.path.join(ROOT, "clusters.embcache.json")
OUT = os.path.join(HERE, "results")
SWEEP = (0.88, 0.90, 0.92, 0.94, 0.96)


# ── similarity graph ───────────────────────────────────────────────────────

def lexical_links(uniq: list[str], jac_th: float, cont_th: float) -> set[tuple[int, int]]:
    """Every pair passing the build_clusters.py word-trigram rule (exhaustive, no sampling)."""
    sh = [shingles(u.split()) for u in uniq]
    index = defaultdict(list)
    for i, s in enumerate(sh):
        for g in s:
            index[g].append(i)
    inter = Counter()
    for ids in index.values():
        for a, b in itertools.combinations(ids, 2):
            inter[(a, b)] += 1
    links = set()
    for (a, b), n in inter.items():
        la, lb = len(sh[a]), len(sh[b])
        if n / (la + lb - n) >= jac_th or (n / min(la, lb) >= cont_th and min(la, lb) >= 3):
            links.add((a, b))
    return links


def components(n: int, edges) -> list[list[int]]:
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


def complete_linkage(nodes: list[int], sim: np.ndarray, th: float) -> list[list[int]]:
    """Agglomerative complete linkage inside one connected component."""
    groups = [[i] for i in nodes]
    while len(groups) > 1:
        best, pair = -1.0, None
        for x in range(len(groups)):
            for y in range(x + 1, len(groups)):
                link = float(sim[np.ix_(groups[x], groups[y])].min())   # weakest cross pair
                if link > best:
                    best, pair = link, (x, y)
        if best < th:
            break
        x, y = pair
        groups[x] = sorted(groups[x] + groups[y])
        del groups[y]
    return groups


def cohesion(nodes: list[int], cos: np.ndarray) -> dict:
    if len(nodes) < 2:          # one distinct text repeated across files: identical claims
        return {"min_cosine": 1.0, "mean_cosine": 1.0}
    sub = cos[np.ix_(nodes, nodes)]
    vals = sub[np.triu_indices(len(nodes), 1)]
    return {"min_cosine": round(float(vals.min()), 4), "mean_cosine": round(float(vals.mean()), 4)}


# ── evaluation against the human-reviewed clusters ─────────────────────────

def pair_scores(pred: dict, gold: dict) -> dict:
    """Pairwise precision/recall over claims present in the reviewed set."""
    keys = [k for k in gold if k in pred]
    c2 = lambda n: n * (n - 1) // 2
    cells, pg, gg = Counter(), Counter(), Counter()
    for k in keys:
        cells[(pred[k], gold[k])] += 1
        pg[pred[k]] += 1
        gg[gold[k]] += 1
    tp = sum(c2(n) for n in cells.values())
    pp = sum(c2(n) for n in pg.values())
    gp = sum(c2(n) for n in gg.values())
    p = tp / pp if pp else 0.0
    r = tp / gp if gp else 0.0
    exact = 0
    gold_sets = defaultdict(set)
    pred_sets = defaultdict(set)
    for k in keys:
        gold_sets[gold[k]].add(k)
        pred_sets[pred[k]].add(k)
    pred_frozen = {frozenset(s) for s in pred_sets.values()}
    exact = sum(1 for s in gold_sets.values() if frozenset(s) in pred_frozen)
    mixed = sum(1 for s in pred_sets.values() if len({gold[k] for k in s}) > 1)
    return {"claims_evaluated": len(keys), "precision": round(p, 4), "recall": round(r, 4),
            "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
            "reviewed_clusters_reproduced_exactly": exact, "reviewed_clusters_total": len(gold_sets),
            "predicted_clusters_mixing_reviewed_clusters": mixed}


def size_stats(groups: list[list[str]]) -> dict:
    multi = [len(g) for g in groups if len(g) > 1]
    return {"clusters": len(groups), "clusters_2plus": len(multi),
            "singletons": sum(1 for g in groups if len(g) == 1),
            "claims_in_2plus": sum(multi), "largest": max(multi, default=0),
            "size_histogram": dict(sorted(Counter(min(s, 10) for s in multi).items()))}


# ── main ──────────────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--threshold", type=float, default=None, help="cosine link threshold (default: baseline's 0.92)")
    args = ap.parse_args()
    t0 = time.time()

    base = json.load(open(BASELINE, encoding="utf-8"))
    params = base["params"]
    th = args.threshold if args.threshold is not None else params["semantic_merge"]
    members = base["members"]
    reviewed = json.load(open(REVIEWED, encoding="utf-8"))
    gold = {k: c["id"] for c in reviewed["clusters"] for k in c["member_keys"]}
    cache = json.load(open(EMBEDDINGS, encoding="utf-8"))

    # distinct normalised texts, exactly as build_clusters.py groups them
    by_norm = defaultdict(list)
    for k, m in members.items():
        by_norm[m["norm"]].append(k)
    uniq = sorted(by_norm)
    n = len(uniq)
    vec = np.asarray([cache[text_hash(u)] for u in uniq], dtype="float32")
    vec /= np.linalg.norm(vec, axis=1, keepdims=True) + 1e-9
    cos = vec @ vec.T
    lex = lexical_links(uniq, params["jaccard"], params["containment"])
    print(f"{n} distinct texts ({len(members)} claims) · {len(lex)} lexical links · threshold {th}")

    def run(threshold: float):
        sim = cos.copy()
        for a, b in lex:
            sim[a, b] = sim[b, a] = 1.0
        np.fill_diagonal(sim, 1.0)
        iu = np.argwhere(np.triu(sim >= threshold, 1))
        comps = components(n, iu.tolist())
        complete = []
        for comp in comps:
            complete.extend(complete_linkage(comp, sim, threshold) if len(comp) > 1 else [comp])
        return sim, comps, complete

    expand = lambda groups: [sorted(k for i in g for k in by_norm[uniq[i]]) for g in groups]
    base_groups = [c["member_keys"] for c in base["clusters"]]
    base_of = {k: c["id"] for c in base["clusters"] for k in c["member_keys"]}

    # ── sweep: how both linkages behave at several thresholds ──
    sweep = []
    for t in sorted(set(SWEEP) | {th}):
        _, comps, complete = run(t)
        s_lab = {k: i for i, g in enumerate(expand(comps)) for k in g}
        c_lab = {k: i for i, g in enumerate(expand(complete)) for k in g}
        sweep.append({"threshold": t,
                      "single": {**size_stats(expand(comps)), **pair_scores(s_lab, gold)},
                      "complete": {**size_stats(expand(complete)), **pair_scores(c_lab, gold)}})
        print(f"  t={t}: single {sweep[-1]['single']['clusters_2plus']} clusters "
              f"F1 {sweep[-1]['single']['f1']} · complete {sweep[-1]['complete']['clusters_2plus']} clusters "
              f"F1 {sweep[-1]['complete']['f1']}")

    # ── main run at the chosen threshold ──
    sim, comps, complete = run(th)
    # 2+ CLAIMS (a single distinct text repeated across files is a real cluster too)
    multi = sorted([g for g in complete if sum(len(by_norm[uniq[i]]) for i in g) > 1],
                   key=lambda g: (-sum(len(by_norm[uniq[i]]) for i in g), g[0]))
    node_cluster = {}
    for ci, g in enumerate(multi):
        for i in g:
            node_cluster[i] = ci
    comp_of = {i: ci for ci, comp in enumerate(comps) for i in comp}

    def claim(k: str) -> dict:
        m = members[k]
        return {"key": k, "text": m["text"], "file": m["file"], "score": m.get("score"),
                "doc_title": m.get("doc_title", ""), "doc_category": m.get("doc_category", ""),
                "single_cluster": base_of.get(k), "reviewed_cluster": gold.get(k)}

    out_clusters = []
    for ci, g in enumerate(multi):
        keys = sorted(k for i in g for k in by_norm[uniq[i]])
        # other complete clusters this cluster's texts would ALSO fully qualify for
        also = []
        for i in g:
            for cj, h in enumerate(multi):
                if cj != ci and comp_of[h[0]] == comp_of[i] and float(sim[i, h].min()) >= th:
                    also.append({"text": members[by_norm[uniq[i]][0]]["text"], "also_fits": f"CL{cj + 1:05d}",
                                 "weakest_link": round(float(sim[i, h].min()), 4)})
        weakest = float(sim[np.ix_(g, g)][np.triu_indices(len(g), 1)].min()) if len(g) > 1 else 1.0
        out_clusters.append({
            "id": f"CL{ci + 1:05d}",
            "size": len(keys),
            "distinct_texts": len(g),
            "weakest_link": round(weakest, 4),
            **cohesion(g, cos),
            "single_clusters": sorted({base_of[k] for k in keys if k in base_of}),
            "reviewed_clusters": sorted({gold[k] for k in keys if k in gold}),
            "also_fits": also,
            "claims": [claim(k) for k in keys],
        })

    # single-linkage clusters (original output) with the same cohesion stats + their complete split
    norm_idx = {u: i for i, u in enumerate(uniq)}
    key_cl = {k: c["id"] for c in out_clusters for k in (x["key"] for x in c["claims"])}
    single_out = []
    for c in base["clusters"]:
        if len(c["member_keys"]) < 2:
            continue
        nodes = sorted({norm_idx[members[k]["norm"]] for k in c["member_keys"]})
        single_out.append({
            "id": c["id"], "size": len(c["member_keys"]), "distinct_texts": len(nodes),
            "label": c.get("label") or c.get("canonical_text", ""), **cohesion(nodes, cos),
            "complete_clusters": sorted({key_cl.get(k, "singleton") for k in c["member_keys"]}),
            "reviewed_clusters": sorted({gold[k] for k in c["member_keys"] if k in gold}),
            "claims": [claim(k) for k in sorted(c["member_keys"])],
        })

    # review cases: what complete linkage did with the clusters the human review had to split
    review_cases = []
    for sid in ("C00001", "C00002", "C00006"):
        sc = next((c for c in single_out if c["id"] == sid), None)
        if not sc:
            continue
        parts = defaultdict(list)
        for x in sc["claims"]:
            parts[key_cl.get(x["key"], "singleton")].append(x["reviewed_cluster"])
        review_cases.append({"single_cluster": sid, "size": sc["size"],
                             "reviewed_into": sc["reviewed_clusters"],
                             "complete_split": {p: dict(Counter(v)) for p, v in sorted(parts.items())}})

    c_lab = {x["key"]: c["id"] for c in out_clusters for x in c["claims"]}
    s_lab = {k: c["id"] for c in base["clusters"] for k in c["member_keys"]}
    for k in members:            # singletons count as their own cluster
        c_lab.setdefault(k, f"single:{k}")
    comparison = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "threshold": th,
        "link_rule": {"jaccard": params["jaccard"], "containment": params["containment"], "cosine": th},
        "inputs": {"claims": len(members), "distinct_texts": n, "lexical_links": len(lex),
                   "baseline": os.path.relpath(BASELINE, ROOT), "reviewed": os.path.relpath(REVIEWED, ROOT)},
        "gold_note": ("Reviewed clusters (clusters.json) are the reference: the single-linkage output after "
                      "the 2026-10-29 human review. They cover only the 866 claims kept in 2+ claim clusters, "
                      "and start from single-linkage boundaries, so they favour single linkage on recall."),
        "single_original": {**size_stats(base_groups), **pair_scores(s_lab, gold),
                            "mean_min_cosine": round(float(np.mean([c["min_cosine"] for c in single_out])), 4),
                            "clusters_min_cosine_below_0_80": sum(1 for c in single_out if c["min_cosine"] < 0.80)},
        "complete": {**size_stats(expand(complete)), **pair_scores(c_lab, gold),
                     "mean_min_cosine": round(float(np.mean([c["min_cosine"] for c in out_clusters])), 4),
                     "clusters_min_cosine_below_0_80": sum(1 for c in out_clusters if c["min_cosine"] < 0.80),
                     "claims_that_also_fit_another_cluster": len({a["text"] for c in out_clusters for a in c["also_fits"]})},
        "single_clusters_split_by_complete": sum(1 for c in single_out if len(c["complete_clusters"]) > 1),
        "reproduction_check": {"single_clusters_recomputed": size_stats(expand(comps))["clusters_2plus"],
                               "single_clusters_original": sum(1 for g in base_groups if len(g) > 1)},
        "review_cases": review_cases,
        "sweep": sweep,
    }

    os.makedirs(OUT, exist_ok=True)
    for name, obj in (("complete_linkage_clusters.json", {"threshold": th, "clusters": out_clusters}),
                      ("single_linkage_clusters.json", {"clusters": single_out}),
                      ("comparison.json", comparison)):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
    s, c = comparison["single_original"], comparison["complete"]
    print(f"single  : {s['clusters_2plus']} clusters, largest {s['largest']}, P {s['precision']} R {s['recall']} F1 {s['f1']}")
    print(f"complete: {c['clusters_2plus']} clusters, largest {c['largest']}, P {c['precision']} R {c['recall']} F1 {c['f1']}")
    print(f"wrote experiment/results/ in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
