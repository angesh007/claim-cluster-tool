#!/usr/bin/env python3
"""
run_pipeline.py — run every step, in order, for a new set of entity JSON files.

  1. build_clusters.py       Hybrid A clustering (0.90 / floor 0.85) (only with --recluster)
     ── review clusters in the browser (python3 review_server.py) before going on ──
  2. build_cluster_names.py  Gemini names + theme tags for NEW clusters
  3. build_meta.py           clusters_meta.json (drops singletons, adds source metadata)
  4. build_sentiment.py      Gemini tone profile for NEW / changed clusters
  5. backfill_pub_dates.py   Gemini publication date for NEW undated files
  6. build_claims_index.py   claims_index.json (every claim, dates, cluster join)
  7. build_reports.py        monthly (Gemini narrative) / weekly / daily reports

Every Gemini step caches its answers, so a re-run only pays for new data.
Where the final explorer data goes is set by database_root in .env (see storage.py):
local = local files only; live / unset = local files AND PostgreSQL (the app reads the database).
GEMINI_API_KEY is read from .env.

Usage
-----
  python3 run_pipeline.py                      # steps 2-7 on the reviewed clusters.json
  python3 run_pipeline.py --recluster          # also rebuild clusters from the source folder first
  python3 run_pipeline.py --no-llm             # skip every Gemini call (statistics only)
  python3 run_pipeline.py --llm-since 2025-01  # monthly narratives only from this month on
  python3 run_pipeline.py --from build_meta    # resume from a step
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recluster", action="store_true", help="run build_clusters.py first (keeps your review state)")
    ap.add_argument("--root", help="entity JSON folder for --recluster (default: source_dir in clusters.json)")
    ap.add_argument("--no-llm", action="store_true", help="skip all Gemini steps")
    ap.add_argument("--llm-since", metavar="YYYY-MM", help="monthly narratives only from this month on")
    ap.add_argument("--from", dest="start", metavar="STEP", help="start at this step (e.g. build_meta)")
    ap.add_argument("--threshold", type=float, default=0.90, help="clustering link threshold (cosine)")
    ap.add_argument("--floor", type=float, default=0.85, help="hybrid cohesion floor")
    ap.add_argument("--python", default=os.path.expanduser("~/Desktop/CodeBase/.venv/bin/python"),
                    help="interpreter with numpy + psycopg2, used for every step")
    args = ap.parse_args()

    root = args.root
    if args.recluster and not root:
        root = json.load(open(os.path.join(HERE, "clusters.json"), encoding="utf-8"))["source_dir"]

    reports = ["build_reports.py", "--all"] + (["--no-llm"] if args.no_llm else []) + \
              (["--llm-since", args.llm_since] if args.llm_since else [])
    steps = [
        # Hybrid A (chosen 2026-11-25, see experiment/README.md): single linkage at cosine 0.90
        # with a 0.85 cohesion floor; reviewed clusters are kept exactly as reviewed.
        ("build_clusters", ["build_clusters.py", "--root", root or "", "--out", "clusters.json", "--embed",
                            "--semantic-merge", str(args.threshold), "--floor", str(args.floor), "--keep-review"],
         args.recluster),
        ("build_cluster_names", ["build_cluster_names.py"], not args.no_llm),
        ("build_meta", ["build_meta.py"], True),
        ("build_sentiment", ["build_sentiment.py"], not args.no_llm),
        ("backfill_pub_dates", ["backfill_pub_dates.py"], not args.no_llm),
        ("build_claims_index", ["build_claims_index.py"], True),
        ("build_reports", reports, True),
    ]
    names = [s[0] for s in steps]
    if args.start and args.start not in names:
        print(f"unknown step {args.start}; choose from {', '.join(names)}", file=sys.stderr)
        return 2
    start = names.index(args.start) if args.start else 0

    for i, (name, cmd, enabled) in enumerate(steps):
        if i < start or not enabled:
            print(f"── skip {name}")
            continue
        print(f"\n── {name}: python3 {' '.join(cmd)}")
        t0 = time.time()
        # the venv has numpy (clustering) and psycopg2 (database_root=live); fall back to this Python
        py = args.python if os.path.exists(args.python) else sys.executable
        rc = subprocess.call([py, os.path.join(HERE, cmd[0]), *cmd[1:]], cwd=HERE)
        if rc:
            print(f"!! {name} failed (exit {rc}); fix it and resume with --from {name}", file=sys.stderr)
            return rc
        print(f"   done in {time.time() - t0:.0f}s")
        if name == "build_clusters":
            print("\n   Clusters rebuilt. Review them first: python3 review_server.py  (then Save),")
            print("   and continue with: python3 run_pipeline.py --from build_cluster_names")
            return 0
    print("\nAll steps done. Start the app: python3 review_server.py  ->  http://127.0.0.1:8777/explorer/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
