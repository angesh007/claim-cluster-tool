#!/usr/bin/env python3
"""
export_master.py — write the "master JSON" the RSS Watch app needs to render the
claim-cluster page: every cluster (name, themes, sentiment, stats) with its claims
and their source details.

Reads the explorer data through storage.py (database in live mode, else
clusters_meta.json) and drops what the page does not use: member_keys, review
suggestions, the members map, and local file paths (source_path).

Optionally also copies the monthly / weekly / daily reports (--reports-out), the
same files the Reports view reads: index.json and <kind>/<period>.json.

Usage:
  python3 export_master.py --out ../ibee_askraj/rss-watch-be/data/claim_clusters.json \
      --reports-out ../ibee_askraj/rss-watch-be/data/claim_cluster_reports
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import storage

CLUSTER_KEYS = ("id", "name", "canonical_text", "tags", "status", "notes", "merged_from", "meta", "sentiment")
CLAIM_KEYS = ("key", "sentence", "score", "method", "topic", "categories", "reasoning", "rebuttal", "rebuttal_source",
              "source_file", "doc_title", "doc_url", "doc_category", "doc_authors", "doc_score", "date", "date_source",
              "site", "claim_attribution", "red_flag", "slur")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="where to write the master JSON")
    ap.add_argument("--reports-out", help="folder to write the reports into (index.json + kind/period.json)")
    args = ap.parse_args()

    data = storage.load_explorer()
    if data is None:
        print(f"no explorer data in {storage.describe()}", file=sys.stderr)
        return 1
    clusters = []
    for c in data["clusters"]:
        out = {k: c[k] for k in CLUSTER_KEYS if c.get(k) not in (None, "", [])}
        if (c.get("auto") or {}).get("split_from"):
            out["auto"] = {"split_from": c["auto"]["split_from"]}
        out["claims"] = [{k: x[k] for k in CLAIM_KEYS if x.get(k) not in (None, "", [])}
                         for x in c.get("claims", []) if not x.get("excluded")]
        clusters.append(out)

    master = {
        "schema": "claim-clusters/1",
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "meta_built_at": data.get("meta_built_at"),
        "linkage": (data.get("params") or {}).get("linkage"),
        "counts": {"clusters": len(clusters), "claims": sum(len(c["claims"]) for c in clusters)},
        "tags": sorted({t for c in clusters for t in c.get("tags", [])}),
        "clusters": clusters,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(master, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {args.out}: {master['counts']} ({os.path.getsize(args.out) / 1e6:.1f} MB) from {storage.describe()}")
    if args.reports_out:
        export_reports(args.reports_out)
    return 0


def export_reports(folder: str) -> None:
    """Copy every report listed in the index, compact, keeping the kind/period layout."""
    index = storage.load_report("index")
    if index is None:
        print(f"no reports in {storage.describe()} — run build_reports.py first", file=sys.stderr)
        return
    def write(path: str, obj: dict) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    write(os.path.join(folder, "index.json"), index)
    n = 0
    for kind in storage.REPORT_KINDS:
        for item in index.get(kind, []):
            rep = storage.load_report(kind, item["period"])
            if rep is not None:
                write(os.path.join(folder, kind, f"{item['period']}.json"), rep)
                n += 1
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(folder) for f in fs)
    print(f"wrote {n} reports + index to {folder} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    sys.exit(main())
