#!/usr/bin/env python3
"""
build_cluster_names.py — give every multi-claim cluster a short name and 1-3
theme tags, and write cluster_names.tsv (read by build_meta.py).

Names are remembered by the cluster's MEMBER CLAIMS, not its ID, because
build_clusters.py renumbers cluster IDs (by size) every time it rebuilds.
A current cluster reuses a remembered name when it shares at least
--min-overlap of its claims with a remembered cluster; otherwise Gemini names it.

Memory lives in cluster_names.json. Manual edits are respected:
  - edit a name or tags in cluster_names.tsv, then run this script before
    rebuilding clusters; rows that differ from memory are saved as "manual"
    and are never overwritten by Gemini.

Themes come from themes.json (keep it in sync with TAG_INFO in explorer/src/data.js).

Usage
-----
  python3 build_cluster_names.py              # name new clusters only
  python3 build_cluster_names.py --dry-run    # show what would be sent, no Gemini calls
  python3 build_cluster_names.py --rename C00012 C00030   # ask Gemini again for these IDs
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time

from gemini_rest import Gemini

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_CLAIM_CHARS = 400
BATCH = 15

PROMPT = """You are cataloguing recurring claims about the RSS made in news articles, academic texts
and political statements. Each CLUSTER below groups statements that make the same claim.

For every cluster return:
- id: the cluster id as given.
- name: a short, neutral title that states the claim itself (3-8 words, sentence case, no quotes,
  no full stop), e.g. "Godse was an RSS member", "RSS didn't hoist Tricolour for 52 years".
  Describe what is claimed; do not judge whether it is true.
- tags: 1 to 3 theme keys from the list below, most relevant first. Use "low-value" only when
  the statements are fragments or citations with no standalone claim.

THEMES (key: meaning):
{themes}

CLUSTERS:
{clusters}
"""

SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "id": {"type": "STRING"},
            "name": {"type": "STRING"},
            "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
        },
        "required": ["id", "name", "tags"],
    },
}


def load_tsv(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return {r["id"]: {"name": r["name"], "tags": [t for t in r["tags"].split(";") if t]}
                for r in csv.DictReader(fh, delimiter="\t")}


def write_tsv(path: str, rows: dict) -> None:
    with open(path + ".tmp", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["id", "name", "tags"])
        for cid in sorted(rows):
            w.writerow([cid, rows[cid]["name"], ";".join(rows[cid]["tags"])])
    os.replace(path + ".tmp", path)


def overlap(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "clusters.json"), help="reviewed clusters (build_clusters.py output)")
    ap.add_argument("--prev-meta", default=os.path.join(HERE, "clusters_meta.json"),
                    help="last clusters_meta.json; maps the current TSV IDs to their claims for manual-edit sync")
    ap.add_argument("--tsv", default=os.path.join(HERE, "cluster_names.tsv"))
    ap.add_argument("--memory", default=os.path.join(HERE, "cluster_names.json"))
    ap.add_argument("--themes", default=os.path.join(HERE, "themes.json"))
    ap.add_argument("--model", default="gemini-2.5-flash")
    ap.add_argument("--min-overlap", type=float, default=0.5)
    ap.add_argument("--rename", nargs="*", default=[], metavar="ID", help="force Gemini to re-name these cluster IDs")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    themes = json.load(open(args.themes, encoding="utf-8"))["themes"]
    data = json.load(open(args.data, encoding="utf-8"))
    members = data["members"]
    clusters = [c for c in data["clusters"] if len(c["member_keys"]) >= 2]
    memory: list[dict] = json.load(open(args.memory, encoding="utf-8")) if os.path.exists(args.memory) else []

    # 1. Sync the TSV into memory. Its IDs belong to the previous build, so resolve
    #    them through the previous clusters_meta.json. The first run bootstraps memory
    #    from the hand-written TSV; later runs pick up manual edits.
    tsv = load_tsv(args.tsv)
    import storage
    prev = storage.load_explorer(os.path.abspath(args.prev_meta)) or {"clusters": []}
    prev_keys = {c["id"]: c["member_keys"] for c in prev["clusters"]}
    synced = 0
    for cid, row in tsv.items():
        keys = set(prev_keys.get(cid, []))
        if not keys:
            continue
        hit = max(memory, key=lambda m: overlap(keys, set(m["member_keys"])), default=None)
        if hit and overlap(keys, set(hit["member_keys"])) >= args.min_overlap:
            if hit["name"] != row["name"] or hit["tags"] != row["tags"]:
                hit.update(name=row["name"], tags=row["tags"], source="manual",
                           at=time.strftime("%Y-%m-%dT%H:%M:%S"))
                synced += 1
        else:
            memory.append({"member_keys": sorted(keys), "name": row["name"], "tags": row["tags"],
                           "source": "manual", "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
            synced += 1
    if synced:
        print(f"synced {synced} name(s) from {os.path.basename(args.tsv)} into memory")

    # 2. Match current clusters to memory by claim overlap.
    out, todo = {}, []
    for c in clusters:
        keys = set(c["member_keys"])
        hit = max(memory, key=lambda m: overlap(keys, set(m["member_keys"])), default=None)
        if c["id"] not in args.rename and hit and overlap(keys, set(hit["member_keys"])) >= args.min_overlap:
            out[c["id"]] = {"name": hit["name"], "tags": hit["tags"]}
            if hit.get("source") != "manual":
                hit["member_keys"] = sorted(keys)   # follow the cluster as it grows
        else:
            todo.append(c)
    print(f"{len(clusters)} clusters: {len(out)} named from memory, {len(todo)} need a name")

    # 3. Ask Gemini for the rest.
    if todo and args.dry_run:
        for c in todo[:20]:
            print(f"  would name {c['id']}: {c.get('canonical_text', '')[:90]}")
    elif todo:
        llm = Gemini(args.model, thinking_budget=0 if "flash" in args.model else None)
        theme_lines = "\n".join(f"{k}: {v['label']} — {v['description']}" for k, v in themes.items())
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            blocks = []
            for c in batch:
                lines = [f"### {c['id']} ({len(c['member_keys'])} statements)"]
                for j, k in enumerate(c["member_keys"][:12], 1):
                    lines.append(f"{j}. {members[k]['text'][:MAX_CLAIM_CHARS]}")
                blocks.append("\n".join(lines))
            try:
                answers = llm.generate_json(PROMPT.format(themes=theme_lines, clusters="\n\n".join(blocks)),
                                            SCHEMA, temperature=0.2)
            except Exception as exc:  # noqa: BLE001
                print(f"  ! batch {i // BATCH + 1} failed: {exc}", file=sys.stderr)
                continue
            by_id = {c["id"]: c for c in batch}
            for a in answers if isinstance(answers, list) else []:
                c = by_id.get(str(a.get("id", "")).strip())
                if not c:
                    continue
                tags = [t for t in a.get("tags", []) if t in themes][:3] or ["low-value"]
                name = " ".join(str(a.get("name", "")).split()).rstrip(".") or c.get("canonical_text", c["id"])[:60]
                out[c["id"]] = {"name": name, "tags": tags}
                # replace whatever memory described this cluster (manual names only on --rename)
                memory = [m for m in memory
                          if overlap(set(c["member_keys"]), set(m["member_keys"])) < args.min_overlap
                          or (m.get("source") == "manual" and c["id"] not in args.rename)]
                memory.append({"member_keys": sorted(c["member_keys"]), "name": name, "tags": tags,
                               "source": args.model, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        missing = [c["id"] for c in todo if c["id"] not in out]
        if missing:
            print(f"  ! no name for {len(missing)} cluster(s): {', '.join(missing[:10])} — re-run to retry", file=sys.stderr)
        print(f"usage: {json.dumps(llm.usage_report())}")

    if args.dry_run:
        return 0
    with open(args.memory + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(memory, fh, ensure_ascii=False, indent=1)
    os.replace(args.memory + ".tmp", args.memory)
    write_tsv(args.tsv, out)
    print(f"wrote {len(out)} name(s) to {args.tsv}; memory holds {len(memory)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
