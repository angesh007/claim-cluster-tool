#!/usr/bin/env python3
"""
migrate_db.py — initial push of the FINAL explorer data from local files into PostgreSQL.

  1. creates the tables (if missing) in DB_SCHEMA:
       claim_cluster_meta      top-level explorer fields (one row, key 'explorer')
       claim_cluster_clusters  one row per cluster (id, position, name, tags, claim_count, data)
       claim_cluster_reports   one row per report (kind, period): index / monthly / weekly / daily
  2. pushes clusters_meta.json and every reports/**/*.json
  3. reads everything back and checks it matches the local files

Only explorer data is pushed; clusters.json, caches, claims_index.json and experiment/
stay local. Safe to re-run: rows are replaced (upsert), nothing else in the schema is touched.
Runs regardless of database_root (it always targets the database in .env).

Usage (needs psycopg2 — the CodeBase venv):
  ~/Desktop/CodeBase/.venv/bin/python migrate_db.py              # create tables + push + verify
  ~/Desktop/CodeBase/.venv/bin/python migrate_db.py --tables-only
  ~/Desktop/CodeBase/.venv/bin/python migrate_db.py --check      # compare DB with local, change nothing
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import storage


def local_reports() -> list[tuple[str, str, str]]:
    out = []
    idx = os.path.join(storage.REPORTS_DIR, "index.json")
    if os.path.exists(idx):
        out.append(("index", "", idx))
    for kind in storage.REPORT_KINDS:
        folder = os.path.join(storage.REPORTS_DIR, kind)
        for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if fn.endswith(".json"):
                out.append((kind, fn[:-5], os.path.join(folder, fn)))
    return out


def same(a, b) -> bool:
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def verify(meta: dict, reports: list) -> bool:
    ok = True
    db_meta = storage._db_load_explorer()
    if db_meta is None or not same(db_meta, meta):
        print("  ✗ explorer data differs from clusters_meta.json")
        ok = False
    else:
        print(f"  ✓ explorer data matches ({len(db_meta['clusters'])} clusters)")
    bad = [f"{k}/{p}" for k, p, path in reports if not same(storage._db_load_report(k, p), json.load(open(path, encoding="utf-8")))]
    if bad:
        print(f"  ✗ {len(bad)} report(s) differ: {', '.join(bad[:8])}")
        ok = False
    else:
        print(f"  ✓ all {len(reports)} reports match")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables-only", action="store_true", help="create the tables, push nothing")
    ap.add_argument("--check", action="store_true", help="only compare the database with the local files")
    args = ap.parse_args()

    target = f"{os.environ.get('DB_NAME', '?')} / schema {storage.schema()}"
    meta = json.load(open(storage.DEFAULT_META, encoding="utf-8"))
    reports = local_reports()
    print(f"database: {target}   (database_root={os.environ.get('database_root') or 'unset'})")
    print(f"local:    clusters_meta.json ({len(meta['clusters'])} clusters) + {len(reports)} report files")

    if args.check:
        return 0 if verify(meta, reports) else 1

    t0 = time.time()
    storage.create_tables()
    print("✓ tables ready: claim_cluster_meta, claim_cluster_clusters, claim_cluster_reports")
    if args.tables_only:
        return 0

    storage._db_save_explorer(meta)
    print(f"✓ pushed explorer data: {len(meta['clusters'])} clusters")
    for i, (kind, period, path) in enumerate(reports, 1):
        storage._db_save_report(kind, period, json.load(open(path, encoding="utf-8")))
        if i % 25 == 0 or i == len(reports):
            print(f"  reports {i}/{len(reports)}")
    print(f"✓ pushed {len(reports)} reports in {time.time() - t0:.0f}s")
    print("verifying…")
    return 0 if verify(meta, reports) else 1


if __name__ == "__main__":
    sys.exit(main())
