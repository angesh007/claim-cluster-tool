#!/usr/bin/env python3
"""
build_sentiment.py — one sentiment profile per CLUSTER, written into
clusters_meta.json as cluster["sentiment"].

Gemini reads all of a cluster's claims together and returns:
  tone        dominant tone of the cluster (see TONES)
  tone_mix    how many of the cluster's claims carry each tone (sums to the claim count)
  emotion     emotion the cluster's language appeals to (see EMOTIONS)
  intensity   1 restrained · 2 pointed · 3 inflammatory
  voice       own (authors' own assertion) · reported (quoting / attributing others) · mixed
  summary     one sentence on how the claim is expressed
  confidence  high · medium · low

All claims in this corpus are already flagged as critical of the RSS, so plain
positive/negative polarity would be "negative" everywhere; tone and emotion are
what actually differ between clusters.

Results are cached in cluster_sentiment.json, keyed by cluster id and a hash of
its claim texts. Re-running only sends clusters that are new or whose claims
changed. build_meta.py re-applies the cache, so rebuilding clusters_meta.json
keeps the sentiment.

Usage
-----
  python3 build_sentiment.py                 # new / changed clusters only
  python3 build_sentiment.py --limit 10      # try a few first
  python3 build_sentiment.py --force         # re-classify every cluster
  python3 build_sentiment.py --model gemini-2.5-pro
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from gemini_rest import Gemini

HERE = os.path.dirname(os.path.abspath(__file__))
TONES = ["hostile", "alarmist", "accusatory", "mocking", "critical-analytical", "neutral-reporting"]
EMOTIONS = ["fear", "anger", "contempt", "none"]
MAX_CLAIM_CHARS = 500
BATCH_CHARS = 9000          # rough prompt budget of claim text per call

ITEM_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "id": {"type": "STRING"},
        "tone": {"type": "STRING", "enum": TONES},
        "tone_mix": {"type": "OBJECT", "properties": {t: {"type": "INTEGER"} for t in TONES},
                     "required": TONES},
        "emotion": {"type": "STRING", "enum": EMOTIONS},
        "intensity": {"type": "INTEGER", "description": "1 restrained, 2 pointed, 3 inflammatory"},
        "voice": {"type": "STRING", "enum": ["own", "reported", "mixed"]},
        "summary": {"type": "STRING", "description": "one sentence, max 30 words"},
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": ["id", "tone", "tone_mix", "emotion", "intensity", "voice", "summary", "confidence"],
}
SCHEMA = {"type": "ARRAY", "items": ITEM_SCHEMA}

PROMPT = """You are analyzing rhetorical tone in critical narratives about the RSS.
Each CLUSTER below groups statements from different documents that make the same claim.
For every cluster, judge HOW the claim is expressed across its statements — not whether it is true,
and not how severe the claim is.

Return one JSON object per cluster, in the same order, with:
- id: the cluster id as given.
- tone: the dominant tone, one of:
    hostile             openly antagonistic, demonising or dehumanising language
    alarmist            frames a danger or threat to provoke fear or urgency
    accusatory          asserts wrongdoing or guilt as fact
    mocking             ridicule, sarcasm, derision
    critical-analytical argued criticism in a scholarly or measured register
    neutral-reporting   reports or attributes the claim with little evaluative language
- tone_mix: for each tone, how many of the cluster's statements carry it as their main tone.
  The counts MUST add up exactly to the number of statements given for that cluster.
- emotion: the main emotion the language appeals to: fear, anger, contempt or none.
- intensity: 1 restrained, 2 pointed, 3 inflammatory.
- voice: own = the authors assert it themselves; reported = they quote or attribute it to
  someone else (a politician, a book, an organisation); mixed = both occur.
- summary: one neutral sentence (max 30 words) describing how the claim is expressed.
- confidence: high, medium or low.

RULES: analyse language, not people; do not speculate about motives, identity or community;
judge only from the statements given.

CLUSTERS:
{clusters}
"""


def claim_hash(cluster: dict) -> str:
    texts = sorted(x["sentence"] for x in cluster["claims"] if not x.get("excluded"))
    return hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def render(cluster: dict) -> str:
    claims = [x for x in cluster["claims"] if not x.get("excluded")]
    lines = [f"### {cluster['id']} — {cluster.get('name') or cluster['canonical_text'][:80]} "
             f"({len(claims)} statements)"]
    for i, x in enumerate(claims, 1):
        who = ", ".join(x.get("claim_attribution") or x.get("doc_authors") or []) or "unattributed"
        lines.append(f"{i}. [{x.get('doc_category') or 'source'}; {who}] {x['sentence'][:MAX_CLAIM_CHARS]}")
    return "\n".join(lines)


def fix_mix(mix: dict, n: int, tone: str) -> dict:
    """Make tone_mix integers that sum to n (largest remainder), keeping the model's proportions."""
    mix = {t: max(0, int(mix.get(t) or 0)) for t in TONES}
    total = sum(mix.values())
    if total == n:
        return mix
    if total == 0:
        return {t: (n if t == tone else 0) for t in TONES}
    raw = {t: mix[t] * n / total for t in TONES}
    out = {t: int(raw[t]) for t in TONES}
    for t in sorted(TONES, key=lambda t: raw[t] - out[t], reverse=True)[: n - sum(out.values())]:
        out[t] += 1
    return out


def batches(clusters: list[dict]) -> list[list[dict]]:
    out, cur, size = [], [], 0
    for c in clusters:
        block = len(render(c))
        if cur and size + block > BATCH_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(c)
        size += block
    return out + ([cur] if cur else [])


def lookup(cache: dict, c: dict) -> dict | None:
    """Cached sentiment for a cluster with the same claims, even if build_clusters.py renumbered its ID."""
    h = claim_hash(c)
    hit = cache.get(c["id"])
    if hit and hit.get("claims_hash") == h:
        return hit
    return next((v for v in cache.values() if v.get("claims_hash") == h), None)


def apply(meta: dict, cache: dict) -> int:
    """Copy cached sentiment onto clusters whose claims still match."""
    n = 0
    for c in meta["clusters"]:
        hit = lookup(cache, c)
        if hit:
            c["sentiment"] = hit
            n += 1
        else:
            c.pop("sentiment", None)
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--meta", default=os.path.join(HERE, "clusters_meta.json"))
    ap.add_argument("--cache", default=os.path.join(HERE, "cluster_sentiment.json"))
    ap.add_argument("--model", default="gemini-2.5-flash")
    ap.add_argument("--thinking-budget", type=int, default=1024)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="classify at most N clusters (0 = all)")
    ap.add_argument("--force", action="store_true", help="re-classify every cluster")
    args = ap.parse_args()

    import storage
    meta = storage.load_explorer(os.path.abspath(args.meta))
    if meta is None:
        print(f"no explorer data in {storage.describe()} — run build_meta.py first", file=sys.stderr)
        return 1
    cache = json.load(open(args.cache, encoding="utf-8")) if os.path.exists(args.cache) else {}

    # re-key matches found under an old ID, so the cache follows renumbered clusters
    for c in meta["clusters"]:
        hit = lookup(cache, c)
        if hit and cache.get(c["id"]) is not hit:
            cache[c["id"]] = hit
    todo = [c for c in meta["clusters"] if args.force or not lookup(cache, c)]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} of {len(meta['clusters'])} cluster(s) to classify with {args.model}")

    if todo:
        llm = Gemini(args.model, thinking_budget=args.thinking_budget)
        by_id = {c["id"]: c for c in todo}

        def run(batch: list[dict]) -> list[dict]:
            prompt = PROMPT.format(clusters="\n\n".join(render(c) for c in batch))
            return llm.generate_json(prompt, SCHEMA, temperature=0.2)

        failed = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(run, b): b for b in batches(todo)}
            for fut in as_completed(jobs):
                batch = jobs[fut]
                try:
                    answers = fut.result()
                except Exception as exc:  # noqa: BLE001
                    failed += len(batch)
                    print(f"  ! batch of {len(batch)} failed: {exc}", file=sys.stderr)
                    continue
                for a in answers if isinstance(answers, list) else []:
                    c = by_id.get(str(a.get("id", "")).strip())
                    if not c:
                        continue
                    n = sum(1 for x in c["claims"] if not x.get("excluded"))
                    cache[c["id"]] = {
                        "tone": a["tone"],
                        "tone_mix": fix_mix(a.get("tone_mix") or {}, n, a["tone"]),
                        "emotion": a["emotion"],
                        "intensity": max(1, min(3, int(a.get("intensity") or 1))),
                        "voice": a["voice"],
                        "summary": a.get("summary", "").strip(),
                        "confidence": a.get("confidence", "low"),
                        "claims": n,
                        "claims_hash": claim_hash(c),
                        "model": args.model,
                        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    }
                missing = [c["id"] for c in batch if (cache.get(c["id"]) or {}).get("claims_hash") != claim_hash(c)]
                failed += len(missing)
                if missing:
                    print(f"  ! no answer for {', '.join(missing)}", file=sys.stderr)
        with open(args.cache + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(cache, fh, ensure_ascii=False, indent=1)
        os.replace(args.cache + ".tmp", args.cache)
        print(f"cached {len(cache)} cluster(s) in {args.cache}; {failed} failed (re-run to retry)")
        print(f"usage: {json.dumps(llm.usage_report())}")

    applied = apply(meta, cache)
    meta["sentiment_built_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    storage.save_explorer(meta, os.path.abspath(args.meta))
    print(f"wrote sentiment for {applied} of {len(meta['clusters'])} cluster(s) into {args.meta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
