#!/usr/bin/env python3
"""
build_claims_index.py — flatten EVERY claim in the entity JSON folder into
claims_index.json, the input for build_reports.py.

clusters_meta.json only holds clustered claims; reports need all of them.
Each row carries:
  - the claim (sentence, score, method, topic, categories, reasoning, rebuttal)
  - document metadata (title, url, site, category, authors, doc score)
  - pub_date      when the document was published (drives MONTHLY trends)
  - detected_at   when the pipeline produced the file (drives DAILY/WEEKLY reports)
  - cluster_id / cluster_name / tags, joined from clusters_meta.json (null if unclustered)

Publication date, best signal first:
  meta.published_date > YYYYMMDD in file name > /YYYY/MM/DD/ in URL >
  "Published: …" line at the top of the body > Gemini backfill (pub_dates.json,
  high/medium confidence only — see backfill_pub_dates.py).

Detection date: a detected_at / processed_at field in the file if present,
otherwise the file's modification time.

Usage
-----
  python3 build_claims_index.py
  python3 build_claims_index.py --root /path/to/Entity_with_rebuttal --meta clusters_meta.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

from build_clusters import clean_text, normalize_text, iter_json_files
from build_meta import find_date

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_TOKENS = 5  # must match build_clusters.py --min-tokens so keys line up
_ISO_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$")


def precision(d: str | None) -> str | None:
    m = _ISO_RE.match(d or "")
    if not m:
        return None
    return "day" if m.group(3) else "month" if m.group(2) else "year"


def detected_at(doc: dict, path: str) -> tuple[str, str]:
    meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
    for src, val in (("detected_at", doc.get("detected_at")), ("meta.detected_at", meta.get("detected_at")),
                     ("processed_at", doc.get("processed_at")), ("meta.processed_at", meta.get("processed_at"))):
        if isinstance(val, str) and _ISO_RE.match(val[:10]):
            return val[:10], src
    ts = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc).astimezone()
    return ts.strftime("%Y-%m-%d"), "file_mtime"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--meta", default=os.path.join(HERE, "clusters_meta.json"))
    ap.add_argument("--root", help="entity JSON folder (default: source_dir in --meta)")
    ap.add_argument("--pub-dates", default=os.path.join(HERE, "pub_dates.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "claims_index.json"))
    args = ap.parse_args()

    import storage
    meta = storage.load_explorer(os.path.abspath(args.meta))
    if meta is None:
        print(f"no explorer data in {storage.describe()} — run build_meta.py first", file=sys.stderr)
        return 1
    root = args.root or meta["source_dir"]
    key_to_cluster = {k: c for c in meta["clusters"] for k in c["member_keys"]}
    backfill = json.load(open(args.pub_dates, encoding="utf-8")) if os.path.exists(args.pub_dates) else {}

    rows, files, dated_files, used_backfill = [], 0, 0, 0
    for path in iter_json_files(root):
        rel = os.path.relpath(path, root)
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("refs"), list):
            continue
        files += 1
        dmeta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
        cats = doc.get("categories") if isinstance(doc.get("categories"), dict) else {}

        pub, pub_src = find_date(doc, rel)
        if not precision(pub):
            pub, pub_src = None, None
            bf = backfill.get(rel)
            if bf and bf.get("confidence") in ("high", "medium") and precision(bf.get("date")):
                pub, pub_src = bf["date"], f"gemini ({bf['confidence']})"
                used_backfill += 1
        dated_files += bool(pub)
        det, det_src = detected_at(doc, path)

        doc_info = {
            "source_file": rel,
            "source_path": path,
            "doc_title": dmeta.get("title") or "",
            "doc_url": dmeta.get("url") or "",
            "doc_category": doc.get("category") or "",
            "doc_authors": dmeta.get("authors") or [],
            "doc_score": (doc.get("executive_summary") or {}).get("final_score"),
            "site": dmeta.get("site") or "",
            "pub_date": pub,
            "pub_precision": precision(pub),
            "pub_date_source": pub_src,
            "detected_at": det,
            "detected_source": det_src,
        }

        seen = set()
        for i, ref in enumerate(doc["refs"]):
            if not isinstance(ref, dict):
                continue
            text = clean_text(ref.get("text", ""))
            if not text:
                continue
            ref_id = str(ref.get("id", "")) or f"#{i}"
            short = len(normalize_text(text).split()) < MIN_TOKENS
            key = f"{rel}::{ref_id}"
            if short or key in seen:            # mirrors build_clusters.py key rules
                key = f"{rel}::{ref_id}#{i}"
            seen.add(key)
            c = key_to_cluster.get(key)
            rc = ref.get("categories") or []
            rows.append({
                "key": key,
                "sentence": text,
                "score": ref.get("score"),
                "method": f"{ref.get('method_code', '')} {ref.get('method_name', '')}".strip(),
                "topic": f"{ref.get('topic_id', '')} {ref.get('topic_name', '')}".strip(),
                "categories": [cats.get(str(x), str(x)) for x in rc] if isinstance(rc, list) else [],
                "reasoning": ref.get("reasoning", ""),
                "rebuttal": ref.get("rebuttal", ""),
                "rebuttal_source": ref.get("rebuttal_source", ""),
                "claim_attribution": ref.get("attribution") or [],
                "red_flag": ref.get("red_flag"),
                "slur": ref.get("slur"),
                **doc_info,
                "cluster_id": c["id"] if c else None,
                "cluster_name": (c.get("name") or c.get("canonical_text")) if c else None,
                "tags": c.get("tags", []) if c else [],
            })

    out = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source_dir": root,
        "counts": {
            "files": files,
            "files_with_pub_date": dated_files,
            "files_dated_by_gemini": used_backfill,
            "claims": len(rows),
            "claims_clustered": sum(1 for r in rows if r["cluster_id"]),
            "claims_pub_month": sum(1 for r in rows if r["pub_precision"] in ("month", "day")),
            "claims_pub_year_only": sum(1 for r in rows if r["pub_precision"] == "year"),
        },
        "claims": rows,
    }
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, args.out)
    print(f"wrote {args.out}: {json.dumps(out['counts'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
