#!/usr/bin/env python3
"""
backfill_pub_dates.py — ask Gemini for the publication date of every entity
file that has no deterministic date, and store the answers in pub_dates.json.

Only files without a date from build_meta.find_date() are sent. Answers are
cached per file, so re-running only processes new files (use --redo to retry
null / low-confidence answers). build_claims_index.py uses an answer only when
its confidence is high or medium.

The model sees the title, URL, site, authors and the start and end of the
body, and is told to report the date the DOCUMENT was published, never the
date of an event it describes.

Usage
-----
  python3 backfill_pub_dates.py --limit 20        # try a sample first
  python3 backfill_pub_dates.py                   # all remaining files
  python3 backfill_pub_dates.py --model gemini-2.5-flash --workers 6
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from build_clusters import iter_json_files
from build_claims_index import precision
from build_meta import find_date
from gemini_rest import Gemini

HERE = os.path.dirname(os.path.abspath(__file__))
HEAD_CHARS, TAIL_CHARS = 3000, 800

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "date": {"type": "STRING", "nullable": True,
                 "description": "YYYY-MM-DD, YYYY-MM or YYYY; null if not determinable"},
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
        "evidence": {"type": "STRING", "description": "short quote or reason, max 25 words"},
    },
    "required": ["date", "confidence", "evidence"],
}

PROMPT = """You are a careful research librarian. Determine when THIS DOCUMENT was published
(the article, paper, chapter, interview or statement itself).

RULES:
- Report the publication date of the document, NOT dates of events it discusses
  (e.g. "the 1966 order", "in 2002", "after the 2019 election" are events).
- Valid evidence: an explicit "Published", "Updated", "Posted", dateline, copyright or
  journal citation line; a date in the URL; or an unambiguous statement such as
  "this week's 2024 election results". If you can only infer a year, return "YYYY".
- Numeric article IDs in URLs (e.g. article34302321.ece, /12345678/) are NOT dates.
  Only a literal /YYYY/MM/DD/ or /YYYY-MM-DD/ path segment counts as a URL date.
- confidence = high only for an explicit publication line or URL date;
  medium for a strong contextual inference; low otherwise.
- If it cannot be determined, return date = null, confidence = "low".

TITLE: {title}
URL: {url}
SITE: {site}
AUTHORS: {authors}
CATEGORY: {category}

BODY (start):
{head}

BODY (end):
{tail}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="entity JSON folder (default: source_dir in clusters_meta.json)")
    ap.add_argument("--out", default=os.path.join(HERE, "pub_dates.json"))
    ap.add_argument("--model", default="gemini-2.5-flash")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="process at most N files (0 = all)")
    ap.add_argument("--redo", action="store_true", help="retry files whose cached answer is null / low")
    args = ap.parse_args()

    root = args.root or json.load(open(os.path.join(HERE, "clusters_meta.json"), encoding="utf-8"))["source_dir"]
    cache = json.load(open(args.out, encoding="utf-8")) if os.path.exists(args.out) else {}

    todo = []
    for path in iter_json_files(root):
        rel = os.path.relpath(path, root)
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict) or not doc.get("refs"):
            continue  # files without claims never reach a report
        if precision(find_date(doc, rel)[0]):
            continue
        prev = cache.get(rel)
        if prev and not (args.redo and (not prev.get("date") or prev.get("confidence") == "low")):
            continue
        todo.append((rel, doc))
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} file(s) to date with {args.model} ({len(cache)} cached)")
    if not todo:
        return 0

    llm = Gemini(args.model, thinking_budget=0 if "flash" in args.model else None)
    lock = threading.Lock()

    def ask(rel: str, doc: dict) -> tuple[str, dict]:
        meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
        body = meta.get("body") or ""
        prompt = PROMPT.format(
            title=meta.get("title") or rel, url=meta.get("url") or "(none)", site=meta.get("site") or "(unknown)",
            authors=", ".join(meta.get("authors") or []) or "(unknown)", category=doc.get("category") or "",
            head=body[:HEAD_CHARS], tail=body[-TAIL_CHARS:] if len(body) > HEAD_CHARS else "")
        try:
            ans = llm.generate_json(prompt, SCHEMA, temperature=0, max_output_tokens=400)
        except ValueError:  # reply was not valid JSON (e.g. cut off); cache as undated, --redo retries
            ans = {"date": None, "confidence": "low", "evidence": "unparseable model reply"}
        if isinstance(ans, list):  # the model occasionally wraps the object in a list
            ans = ans[0] if ans and isinstance(ans[0], dict) else {"date": None, "confidence": "low", "evidence": ""}
        if ans.get("date") and not precision(ans["date"]):
            ans = {**ans, "date": None, "confidence": "low"}
        return rel, {**ans, "model": args.model, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}

    done = failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(ask, rel, doc) for rel, doc in todo]
        for fut in as_completed(futures):
            try:
                rel, ans = fut.result()
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"  ! {exc}", file=sys.stderr)
                continue
            with lock:
                cache[rel] = ans
                done += 1
                if done % 25 == 0 or done == len(todo):
                    with open(args.out + ".tmp", "w", encoding="utf-8") as fh:
                        json.dump(cache, fh, ensure_ascii=False, indent=1)
                    os.replace(args.out + ".tmp", args.out)
                    print(f"  {done}/{len(todo)} done")

    with open(args.out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False, indent=1)
    os.replace(args.out + ".tmp", args.out)
    conf = {}
    for v in cache.values():
        k = v["confidence"] if v.get("date") else "none"
        conf[k] = conf.get(k, 0) + 1
    print(f"saved {args.out}: {done} new, {failed} failed; answers by confidence {conf}")
    print(f"usage: {json.dumps(llm.usage_report())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
