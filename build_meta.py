#!/usr/bin/env python3
"""
build_meta.py — write clusters_meta.json: clusters.json enriched with cluster
names/tags and per-claim source metadata pulled from the entity JSON files.

clusters.json itself is never modified.

Usage
-----
  python3 build_meta.py
  python3 build_meta.py --data clusters.json --names cluster_names.tsv \
      --root /path/to/Entity_with_rebuttal --out clusters_meta.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime

MONTHS = ("jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april"
          "|june|july|august|september|october|november|december")
_FILE_DATE_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)")
_URL_DATE_RE = re.compile(r"/((?:19|20)\d{2})[/-](0[1-9]|1[0-2])(?:[/-](0[1-9]|[12]\d|3[01]))?/")
_PUB_LINE_RE = re.compile(r"\b(?:first published|published|updated|posted)(?: on)?:?\s+(.{6,40})", re.I)
_TEXT_DATE_RES = [
    re.compile(rf"\b({MONTHS})\.?\s+(\d{{1,2}}),?\s+((?:19|20)\d{{2}})\b", re.I),   # Jan 5, 2020
    re.compile(rf"\b(\d{{1,2}})\s+({MONTHS})\.?,?\s+((?:19|20)\d{{2}})\b", re.I),   # 5 January 2020
]


def _month(s: str) -> int:
    return datetime.strptime(s[:3].title(), "%b").month


def _iso(y, m, d=None) -> str:
    return f"{int(y):04d}-{int(m):02d}" + (f"-{int(d):02d}" if d else "")


def parse_text_date(s: str):
    if not s:
        return None
    for i, rx in enumerate(_TEXT_DATE_RES):
        m = rx.search(s)
        if m:
            g = m.groups()
            mon, day, yr = (g[0], g[1], g[2]) if i == 0 else (g[1], g[0], g[2])
            try:
                return _iso(yr, _month(mon), day)
            except ValueError:
                continue
    return None


def find_date(doc: dict, rel: str):
    """Return (iso_date, source) using the most reliable signal available."""
    meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
    pd = meta.get("published_date")
    if pd:
        return parse_text_date(str(pd)) or str(pd), "meta.published_date"
    m = _FILE_DATE_RE.search(os.path.basename(rel))
    if m:
        return _iso(*m.groups()), "filename"
    m = _URL_DATE_RE.search(meta.get("url") or "")
    if m:
        return _iso(*m.groups()), "url"
    # body dates are usually event dates, so only trust an explicit publish line
    m = _PUB_LINE_RE.search((meta.get("body") or "")[:800])
    d = parse_text_date(m.group(1)) if m else None
    if d:
        return d, "body (published line)"
    return None, None


def load_names(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return {r["id"]: {"name": r["name"],
                          "tags": [t for t in r["tags"].split(";") if t]}
                for r in csv.DictReader(fh, delimiter="\t")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="clusters.json")
    ap.add_argument("--names", default="cluster_names.tsv")
    ap.add_argument("--root", help="entity JSON folder (default: source_dir in --data)")
    ap.add_argument("--out", default="clusters_meta.json")
    ap.add_argument("--min-size", type=int, default=2,
                    help="drop clusters with fewer claims (singletons by default) and their claims")
    args = ap.parse_args()

    data = json.load(open(args.data, encoding="utf-8"))
    root = args.root or data["source_dir"]
    names = load_names(args.names)

    # clusters.json may contain singletons again after build_clusters.py reruns
    before = len(data["clusters"])
    excluded = {k for k, m in data["members"].items() if m.get("excluded")}
    for c in data["clusters"]:               # claims removed in review never come back
        c["member_keys"] = [k for k in c["member_keys"] if k not in excluded]
    data["clusters"] = [c for c in data["clusters"] if len(c["member_keys"]) >= args.min_size
                        and c.get("status") != "rejected"]
    used = {k for c in data["clusters"] for k in c["member_keys"]}
    data["members"] = {k: m for k, m in data["members"].items() if k in used}
    if len(data["clusters"]) != before:
        print(f"kept {len(data['clusters'])} of {before} clusters (min size {args.min_size}, rejected dropped)")
    members = data["members"]

    docs: dict[str, dict] = {}
    missing_files = set()
    for key, m in members.items():
        rel = m["file"]
        if rel not in docs:
            path = os.path.join(root, rel)
            try:
                docs[rel] = json.load(open(path, encoding="utf-8"))
            except (OSError, ValueError):
                docs[rel] = None
                missing_files.add(rel)
        doc = docs[rel]
        m["source_path"] = os.path.join(root, rel)
        if not doc:
            m["source_found"] = False
            continue
        meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
        refs = doc.get("refs") or []
        ref = refs[m["ref_index"]] if m["ref_index"] < len(refs) else {}
        if str(ref.get("id", "")) != m["ref_id"]:
            ref = next((r for r in refs if str(r.get("id", "")) == m["ref_id"]), {})
        date, date_src = find_date(doc, rel)
        m.update({
            "source_found": bool(ref),
            "date": date,
            "date_source": date_src,
            "published_date_raw": meta.get("published_date"),
            "site": meta.get("site") or "",
            "doc_attribution": meta.get("attribution") or [],
            "doc_summary": (doc.get("executive_summary") or {}).get("text", ""),
            "claim_attribution": ref.get("attribution") or [],
            "attribution_inherited": ref.get("attribution_inherited"),
            "red_flag": ref.get("red_flag"),
            "slur": ref.get("slur"),
        })

    for c in data["clusters"]:
        n = names.get(c["id"])
        if n:
            c["name"] = n["name"]
            c["tags"] = sorted(set(c.get("tags") or []) | set(n["tags"]))
        ms = [members[k] for k in c["member_keys"]]
        scores = [m["score"] for m in ms if isinstance(m.get("score"), (int, float))]
        dates = sorted(m["date"] for m in ms if m.get("date") and re.match(r"\d{4}", m["date"]))
        c["meta"] = {
            "claims": len(ms),
            "files": len({m["file"] for m in ms}),
            "score_max": max(scores) if scores else None,
            "score_avg": round(sum(scores) / len(scores), 2) if scores else None,
            "date_first": dates[0] if dates else None,
            "date_last": dates[-1] if dates else None,
            "doc_categories": sorted({m["doc_category"] for m in ms if m.get("doc_category")}),
            "methods": sorted({f'{m["method_code"]} {m["method_name"]}'.strip()
                               for m in ms if m.get("method_code")}),
            "topics": sorted({f'{m["topic_id"]} {m["topic_name"][:80]}'.strip()
                              for m in ms if m.get("topic_id")}),
            "sites": sorted({m["site"] for m in ms if m.get("site")}),
            "red_flags": sum(1 for m in ms if m.get("red_flag")),
        }
        c["claims"] = [{
            "key": m["key"],
            "sentence": m["text"],
            "score": m.get("score"),
            "method": f'{m.get("method_code", "")} {m.get("method_name", "")}'.strip(),
            "topic": f'{m.get("topic_id", "")} {m.get("topic_name", "")}'.strip(),
            "categories": m.get("category_labels", []),
            "reasoning": m.get("reasoning", ""),
            "rebuttal": m.get("rebuttal", ""),
            "rebuttal_source": m.get("rebuttal_source", ""),
            "source_file": m["file"],
            "source_path": m["source_path"],
            "doc_title": m.get("doc_title", ""),
            "doc_url": m.get("doc_url", ""),
            "doc_category": m.get("doc_category", ""),
            "doc_authors": m.get("doc_authors", []),
            "doc_score": m.get("doc_score"),
            "date": m.get("date"),
            "date_source": m.get("date_source"),
            "site": m.get("site", ""),
            "claim_attribution": m.get("claim_attribution", []),
            "red_flag": m.get("red_flag"),
            "slur": m.get("slur"),
            "excluded": m.get("excluded", False),
        } for m in ms]

    data["tags"] = sorted({t for c in data["clusters"] for t in c.get("tags") or []})
    data["meta_built_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    data["meta_source"] = {"data": os.path.abspath(args.data), "names": os.path.abspath(args.names),
                           "root": root, "missing_files": sorted(missing_files)}

    # keep cluster sentiment from build_sentiment.py (only where the claims are unchanged)
    sentiment_cache = os.path.join(os.path.dirname(os.path.abspath(args.out)), "cluster_sentiment.json")
    if os.path.exists(sentiment_cache):
        from build_sentiment import apply as apply_sentiment
        n = apply_sentiment(data, json.load(open(sentiment_cache, encoding="utf-8")))
        print(f"re-applied sentiment to {n} cluster(s) from {sentiment_cache}")

    import storage                       # local file always; also the database when database_root is live
    storage.save_explorer(data, os.path.abspath(args.out))

    dated = sum(1 for m in members.values() if m.get("date"))
    unnamed = [c["id"] for c in data["clusters"] if "name" not in c]
    print(f"wrote {args.out} [{storage.describe()}]: {len(data['clusters'])} clusters, {len(members)} claims, "
          f"{dated} dated, {len(missing_files)} missing files, unnamed={unnamed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
