#!/usr/bin/env python3
"""
build_reports.py — periodic reports from claims_index.json.

One date-filtered aggregation (aggregate()) feeds every report; the reports
differ only in the period, the date field used and what is listed:

  MONTHLY  reports/monthly/YYYY-MM.json   grouped by PUBLICATION date
           statistics + month-on-month movement + Gemini narrative
  WEEKLY   reports/weekly/YYYY-Www.json   grouped by PUBLICATION date (day-precise only)
  DAILY    reports/daily/YYYY-MM-DD.json  grouped by PUBLICATION date (day-precise only)
           statistics + every claim (instance-level), no LLM
           Claims whose publication date is known only to the month or year cannot be
           placed in a day or week; they appear in the monthly (or no) report.

reports/index.json lists every report for the UI.

The monthly narrative adapts generate_executive_summary() and
generate_qualitative_insight() from ibee_askraj/UI/report3_t.py (same auditor
role, same analytical-neutrality rules, same model by default) to a month of
cases instead of one paper. It is cached by an input hash, so re-running a
month whose data has not changed costs nothing; --force regenerates.

Usage
-----
  python3 build_reports.py --monthly 2025-10           # one month (with narrative)
  python3 build_reports.py --all --no-llm              # every period, statistics only
  python3 build_reports.py --all --llm-since 2025-01   # narratives only from 2025-01
  python3 build_reports.py --weekly 2026-W44 --daily 2026-10-26
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
SEVERITY = ("low", "medium", "high", "severe")
MIN_CLAIMS_FOR_NARRATIVE = 3
# bump when NARRATIVE_PROMPT or the digest changes: cached narratives then count as out of date
PROMPT_VERSION = "2026-12-narratives"


# ── shared aggregation ────────────────────────────────────────────────────

def severity(score) -> str | None:
    if not isinstance(score, (int, float)):
        return None
    return "severe" if score >= 7.5 else "high" if score >= 6 else "medium" if score >= 4.5 else "low"


def _top(counter: Counter, n: int, key: str) -> list[dict]:
    return [{key: k, "n": v} for k, v in counter.most_common(n)]


def aggregate(rows: list[dict]) -> dict:
    scores = [r["score"] for r in rows if isinstance(r.get("score"), (int, float))]
    sev = Counter(severity(r.get("score")) for r in rows)
    themes = Counter(t for r in rows for t in (r["tags"] or ["unclustered"]))
    clusters = Counter(r["cluster_id"] for r in rows if r["cluster_id"])
    names = {r["cluster_id"]: r["cluster_name"] for r in rows if r["cluster_id"]}
    docs = Counter(r["source_file"] for r in rows)
    doc_rows = {r["source_file"]: r for r in rows}
    cl_scores: dict[str, list] = {}
    for r in rows:
        if r["cluster_id"] and isinstance(r.get("score"), (int, float)):
            cl_scores.setdefault(r["cluster_id"], []).append(r["score"])
    return {
        "counts": {
            "claims": len(rows),
            "documents": len(docs),
            "clusters": len(clusters),
            "unclustered_claims": sum(1 for r in rows if not r["cluster_id"]),
            "red_flags": sum(1 for r in rows if r.get("red_flag")),
            "slurs": sum(1 for r in rows if r.get("slur")),
        },
        "score": {"avg": round(sum(scores) / len(scores), 2) if scores else None,
                  "max": max(scores) if scores else None},
        "severity": {s: sev.get(s, 0) for s in SEVERITY},
        "source_types": dict(Counter(r["doc_category"] or "Unknown" for r in rows).most_common()),
        "sites": _top(Counter(r["site"] for r in rows if r["site"]), 10, "site"),
        "methods": _top(Counter(r["method"] for r in rows if r["method"]), 10, "method"),
        "harm_categories": dict(Counter(c for r in rows for c in r["categories"]).most_common()),
        "themes": dict(themes.most_common()),
        "top_clusters": [{"id": cid, "name": names[cid], "n": n,
                          "avg_score": round(sum(cl_scores.get(cid, [0])) / max(1, len(cl_scores.get(cid, []))), 2)}
                         for cid, n in clusters.most_common(8)],
        "top_documents": [{"title": doc_rows[f]["doc_title"] or f, "url": doc_rows[f]["doc_url"],
                           "source_type": doc_rows[f]["doc_category"], "claims": n,
                           "doc_score": doc_rows[f]["doc_score"]} for f, n in docs.most_common(5)],
    }


def _move(cur, prev) -> dict:
    cur, prev = cur or 0, prev or 0
    return {"cur": cur, "prev": prev, "diff": round(cur - prev, 2),
            "pct": round((cur - prev) / prev * 100, 1) if prev else None}


def compare(cur: dict, prev: dict) -> dict:
    """Period-on-period movement for every count and breakdown."""
    def dict_moves(a: dict, b: dict) -> dict:
        # (-count, name): a total order, so the digest hash is stable across runs
        return {k: _move(a.get(k), b.get(k)) for k in sorted(set(a) | set(b), key=lambda k: (-(a.get(k) or 0), str(k)))}
    themes = dict_moves(cur["themes"], prev["themes"])
    movers = sorted(((k, v) for k, v in themes.items() if k != "unclustered"), key=lambda kv: kv[1]["diff"])
    return {
        "counts": {k: _move(cur["counts"][k], prev["counts"][k]) for k in cur["counts"]},
        "avg_score": _move(cur["score"]["avg"], prev["score"]["avg"]),
        "severity": dict_moves(cur["severity"], prev["severity"]),
        "source_types": dict_moves(cur["source_types"], prev["source_types"]),
        "harm_categories": dict_moves(cur["harm_categories"], prev["harm_categories"]),
        "themes": themes,
        "rising_themes": [{"theme": k, **v} for k, v in reversed(movers) if v["diff"] > 0][:6],
        "declining_themes": [{"theme": k, **v} for k, v in movers if v["diff"] < 0][:6],
    }


def detection(r: dict) -> dict:
    """Instance-level row for daily / weekly reports."""
    keep = ("key", "sentence", "score", "method", "topic", "categories", "reasoning", "rebuttal",
            "rebuttal_source", "claim_attribution", "red_flag", "slur", "source_file", "doc_title",
            "doc_url", "doc_category", "doc_authors", "doc_score", "site", "pub_date", "pub_date_source",
            "detected_at", "detected_source", "cluster_id", "cluster_name", "tags")
    return {k: r.get(k) for k in keep} | {"severity": severity(r.get("score"))}


# ── periods ───────────────────────────────────────────────────────────────

def month_bounds(m: str) -> tuple[str, str]:
    y, mo = map(int, m.split("-"))
    return f"{y:04d}-{mo:02d}", (f"{y:04d}-{mo - 1:02d}" if mo > 1 else f"{y - 1:04d}-12")


def week_range(w: str) -> tuple[date, date]:
    y, wk = w.split("-W")
    start = date.fromisocalendar(int(y), int(wk), 1)
    return start, start + timedelta(days=6)


def iso_week(d: str) -> str:
    y, w, _ = date.fromisoformat(d).isocalendar()
    return f"{y}-W{w:02d}"


def pub_day(r: dict) -> str | None:
    """Publication date as YYYY-MM-DD when known to the day (daily / weekly basis), else None."""
    return r["pub_date"] if r.get("pub_precision") == "day" and r.get("pub_date") else None


def in_month(r: dict, m: str) -> bool:
    return r["pub_precision"] in ("month", "day") and r["pub_date"][:7] == m


# ── narrative (Gemini) ────────────────────────────────────────────────────

NARRATIVE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "headline": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "key_movements": {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {"label": {"type": "STRING"}, "detail": {"type": "STRING"}},
            "required": ["label", "detail"]}},
        "rhetorical_patterns": {"type": "STRING"},
        "watch_next": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["headline", "summary", "key_movements", "rhetorical_patterns", "watch_next"],
}

NARRATIVE_PROMPT = """You are a senior media analyst writing the monthly narrative brief for a dashboard that
tracks critical narratives about the RSS. Your reader is an informed non-specialist: they want to
understand WHAT story was being told about the RSS in {month_name}, WHO was telling it and in
response to WHICH events, not to read a table of counts back in prose.

TASK — return JSON with:
- headline: one sentence (max 18 words) naming the month's dominant narrative and, if there is
  one, the event or debate that drove it. No numbers.
- summary: 2-3 short paragraphs (150-220 words in total), separated by a blank line.
  Paragraph 1: the month's central story: the two or three narratives that defined it, what each
  asserts about the RSS, and the events, publications or debates that triggered them (use the
  article titles below to identify those events).
  Paragraph 2: who carried them: the outlets, writers and politicians, and how the framing
  differed between them.
  Optional paragraph 3: how this compares with the previous month in plain words (new, growing,
  fading), only if the comparison is meaningful (see VOLUME CONTEXT).
- key_movements: the 3-5 key narratives of the month. label: a short narrative name (max 6 words,
  e.g. "RSS absent from freedom struggle"); detail: one or two sentences on what the narrative
  claims and who voiced it, where. At most one number per detail.
- rhetorical_patterns: a structured academic analysis (120-200 words) of how the month's
  narratives are constructed: framing and labeling strategies, escalation patterns,
  justification of exclusion or harm, fear amplification, tone. Reference the speaker or
  outlet where it clarifies the pattern, but analyse the rhetoric, not the person.
- watch_next: 2-4 short items: narrative developments worth watching next month (a debate that
  may continue, a framing that is spreading to new outlets). Never data-processing tasks.

STYLE AND RULES:
- Lead with meaning, not measurement. Use at most three figures in the whole summary, and prefer
  proportions in words ("about half of the month's claims") to raw counts.
- Never mention internal or technical terms: cluster, cluster IDs, unclustered, score, severity
  scale numbers, red flags, method codes such as "A7.1", corpus coverage, lower bound, dataset.
- Treat the narrative names and theme labels below as the vocabulary of the brief: name the
  narratives specifically ("the claim that the RSS stayed out of the freedom struggle"), not
  generically ("historical criticisms").
- Neutral, analytical tone: describe the narratives as claims made by their sources, never as
  facts. Attribute statements to the correct speaker or outlet where attribution is given.
- Do not speculate about motives, identity, community or background.
- Do not invent facts, events or numbers; use only what is provided below.
- No bullet characters or markdown inside strings.

VOLUME CONTEXT:
{volume_note}

NARRATIVES THIS MONTH (most frequent first; each with its share of the month's claims, the
previous month's count, and example claims as [speaker/outlet] text):
{narratives}

THEMES (readable labels; claims this month, previous month):
{themes}

MAIN ARTICLES THIS MONTH (title, outlet, author, claims found):
{documents}

OUTLETS: {outlets}
"""


THEMES_PATH = os.path.join(HERE, "themes.json")


def _theme_labels() -> dict:
    try:
        return {k: v.get("label", k) for k, v in json.load(open(THEMES_PATH, encoding="utf-8"))["themes"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def _narrative_name(topic: str | None) -> str | None:
    """Rubric topic ("2.6 Infiltrates in all areas, ...") -> short narrative name, or None."""
    t = (topic or "").strip()
    if not t or t.upper().startswith("N/A"):
        return None
    t = re.sub(r"^\d+(\.\d+)*\s*", "", t)                  # drop the rubric number
    t = re.split(r"\s+-\s+|:\s", t, maxsplit=1)[0]          # drop the example list after " - "
    return (t[:140].rsplit(" ", 1)[0] + "…") if len(t) > 140 else t


def _who(r: dict) -> str:
    who = ", ".join(r.get("claim_attribution") or r.get("doc_authors") or [])
    site = r.get("site") or r.get("doc_category") or ""
    return ", ".join(x for x in (who, site) if x) or "unattributed"


def build_digest(month: str, prev: str, rows: list[dict], prev_rows: list[dict],
                 stats: dict, moves: dict) -> tuple[str, str]:
    n = len(rows)
    # narratives: rubric topics (present on every claim, clustered or not)
    by_nar: dict[str, list] = {}
    for r in rows:
        name = _narrative_name(r.get("topic"))
        if name:
            by_nar.setdefault(name, []).append(r)
    prev_nar = Counter(_narrative_name(r.get("topic")) for r in prev_rows)
    nar_lines = []
    for name, rs in sorted(by_nar.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]:
        ex, seen = [], set()
        for r in sorted(rs, key=lambda r: (-(r.get("score") or 0), r["key"])):
            if r["sentence"][:80] in seen:
                continue
            seen.add(r["sentence"][:80])
            ex.append(f'    [{_who(r)}] {r["sentence"][:260]}')
            if len(ex) >= 3:
                break
        nar_lines.append(f"- {name}  ({round(100 * len(rs) / n)}% of claims; previous month {prev_nar.get(name, 0)})\n"
                         + "\n".join(ex))
    labels = _theme_labels()
    theme_lines = [f"- {labels.get(k, k)}: {v['cur']} (previous {v['prev']})"
                   for k, v in moves["themes"].items() if k != "unclustered" and v["cur"]][:10]
    docs = Counter(r["source_file"] for r in rows)
    first = {}
    for r in rows:
        first.setdefault(r["source_file"], r)
    doc_lines = []
    for f, c in sorted(docs.items(), key=lambda kv: (-kv[1], kv[0]))[:15]:
        r = first[f]
        doc_lines.append(f'- "{r["doc_title"] or f}" ({r.get("site") or r.get("doc_category") or "source"}'
                         f'{"; " + ", ".join(r["doc_authors"]) if r.get("doc_authors") else ""}): {c}')
    pc = len(prev_rows)
    if pc < 10:
        volume_note = (f"{month} has {n} claims from {len(docs)} articles. The previous month ({prev}) has only "
                       f"{pc} claims in the collection, which reflects collection gaps rather than a real change, "
                       f"so do NOT describe this month as a surge, rise or increase; skip the comparison paragraph.")
    else:
        pct = round((n - pc) / pc * 100)
        volume_note = (f"{month} has {n} claims from {len(docs)} articles; {prev} had {pc} ({pct:+d}%). "
                       f"Mention the change in words only if it is large (beyond ±30%).")
    month_name = date.fromisoformat(f"{month}-01").strftime("%B %Y")
    outlets = ", ".join(f'{s["site"]}' for s in stats["sites"][:6]) or "not recorded"
    prompt = NARRATIVE_PROMPT.format(month_name=month_name, volume_note=volume_note,
                                     narratives="\n".join(nar_lines) or "(none recorded)",
                                     themes="\n".join(theme_lines) or "(none)",
                                     documents="\n".join(doc_lines), outlets=outlets)
    # Hash only this month's own inputs (and the prompt text), so dating a file in some other
    # month does not invalidate every cached narrative, but a prompt change does.
    key = json.dumps([PROMPT_VERSION, month, prev, volume_note, nar_lines, theme_lines, doc_lines], ensure_ascii=False)
    return prompt, hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


# ── writers ───────────────────────────────────────────────────────────────

def _main_dir(out_dir: str) -> bool:
    import storage
    return os.path.abspath(out_dir) == storage.REPORTS_DIR


def save_report(out_dir: str, kind: str, period: str, obj: dict) -> None:
    """The main reports/ folder goes through storage (local + database in live mode); other folders stay local."""
    if _main_dir(out_dir):
        import storage
        storage.save_report(kind, period, obj)
    else:
        write_json(os.path.join(out_dir, "index.json") if kind == "index" else os.path.join(out_dir, kind, f"{period}.json"), obj)


def load_report(out_dir: str, kind: str, period: str) -> dict | None:
    if _main_dir(out_dir):
        import storage
        return storage.load_report(kind, period)
    return read_json(os.path.join(out_dir, kind, f"{period}.json"))


def prune_reports(out_dir: str, kind: str, keep: set) -> int:
    """Delete `kind` reports whose period is not in `keep`; returns how many local files went."""
    folder = os.path.join(out_dir, kind)
    gone = 0
    for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if fn.endswith(".json") and fn[:-5] not in keep:
            os.remove(os.path.join(folder, fn))
            gone += 1
    if _main_dir(out_dir):
        import storage
        storage.prune_reports(kind, keep)
    return gone


def write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def read_json(path: str) -> dict | None:
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def monthly_report(month, rows, coverage, out_dir, llm, force) -> dict:
    month, prev = month_bounds(month)
    cur_rows = [r for r in rows if in_month(r, month)]
    prev_rows = [r for r in rows if in_month(r, prev)]
    stats, prev_stats = aggregate(cur_rows), aggregate(prev_rows)
    moves = compare(stats, prev_stats)

    # last 12 months of volume for the trend line
    series, m = [], month
    for _ in range(12):
        series.append({"period": m, "claims": sum(1 for r in rows if in_month(r, m))})
        m = month_bounds(m)[1]
    series.reverse()

    narrative = None
    if len(cur_rows) >= MIN_CLAIMS_FOR_NARRATIVE:
        prompt, h = build_digest(month, prev, cur_rows, prev_rows, stats, moves)
        old = (load_report(out_dir, "monthly", month) or {}).get("narrative") or {}
        if old.get("input_hash") == h and not force and old.get("summary"):
            narrative = old
        elif llm:
            try:
                before = dict(llm.usage)
                body = llm.generate_json(prompt, NARRATIVE_SCHEMA, temperature=0.4)
                narrative = {**body, "input_hash": h, "model": llm.model,
                             "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                             "usage": {k: llm.usage[k] - before.get(k, 0) for k in llm.usage}}
            except Exception as exc:  # noqa: BLE001
                print(f"  ! narrative {month}: {exc}", file=sys.stderr)
                narrative = {"error": str(exc), "input_hash": h}
        elif old.get("summary"):
            # no LLM this run: keep the old narrative, flagged if its data has moved on
            narrative = {**old, "stale": True}
    else:
        narrative = {"skipped": f"fewer than {MIN_CLAIMS_FOR_NARRATIVE} dated claims"}

    report = {
        "type": "monthly", "period": month, "previous_period": prev, "date_basis": "publication date",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "coverage": coverage,
        "stats": stats, "previous": {"counts": prev_stats["counts"], "score": prev_stats["score"]},
        "movement": moves, "trend": series, "narrative": narrative,
    }
    save_report(out_dir, "monthly", month, report)
    return report


def instance_report(kind, period, rows, coverage, out_dir) -> dict:
    if kind == "daily":
        start = end = date.fromisoformat(period)
        prev = (start - timedelta(days=1)).isoformat()
    else:
        start, end = week_range(period)
        prev = iso_week((start - timedelta(days=7)).isoformat())
    lo, hi = start.isoformat(), end.isoformat()
    cur_rows = [r for r in rows if pub_day(r) and lo <= pub_day(r) <= hi]
    plo, phi = ((start - timedelta(days=1)).isoformat(),) * 2 if kind == "daily" else \
        tuple(d.isoformat() for d in week_range(prev))
    prev_rows = [r for r in rows if pub_day(r) and plo <= pub_day(r) <= phi]
    stats = aggregate(cur_rows)
    report = {
        "type": kind, "period": period, "previous_period": prev, "range": [lo, hi],
        "date_basis": "publication date", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "coverage": coverage,
        "pub_date_source": dict(Counter(r["pub_date_source"] for r in cur_rows)),
        "stats": stats, "movement": compare(stats, aggregate(prev_rows)),
        "detections": [detection(r) for r in sorted(cur_rows, key=lambda r: (-(r.get("score") or 0), r["source_file"]))],
    }
    save_report(out_dir, kind, period, report)
    return report


def write_index(out_dir: str, coverage: dict) -> dict:
    idx = {"built_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "coverage": coverage}
    for kind in ("monthly", "weekly", "daily"):
        items = []
        folder = os.path.join(out_dir, kind)
        for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            rep = read_json(os.path.join(folder, fn))
            if not rep or not fn.endswith(".json"):
                continue
            n = rep.get("narrative") or {}
            items.append({"period": rep["period"], "claims": rep["stats"]["counts"]["claims"],
                          "documents": rep["stats"]["counts"]["documents"],
                          "avg_score": rep["stats"]["score"]["avg"],
                          "red_flags": rep["stats"]["counts"]["red_flags"],
                          "diff": rep["movement"]["counts"]["claims"]["diff"],
                          "headline": n.get("headline"), "has_narrative": bool(n.get("summary"))})
        idx[kind] = items
    save_report(out_dir, "index", "", idx)
    return idx


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", default=os.path.join(HERE, "claims_index.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "reports"))
    ap.add_argument("--monthly", action="append", default=[], metavar="YYYY-MM")
    ap.add_argument("--weekly", action="append", default=[], metavar="YYYY-Www")
    ap.add_argument("--daily", action="append", default=[], metavar="YYYY-MM-DD")
    ap.add_argument("--all", action="store_true", help="every month / week / day that has claims")
    ap.add_argument("--no-llm", action="store_true", help="statistics only, no Gemini narrative")
    ap.add_argument("--llm-since", metavar="YYYY-MM", help="with --all: narratives only from this month on")
    ap.add_argument("--force", action="store_true", help="regenerate cached narratives")
    ap.add_argument("--model", default="gemini-2.5-pro")
    ap.add_argument("--thinking-budget", type=int, default=2048)
    args = ap.parse_args()

    data = read_json(args.index)
    if not data:
        print(f"{args.index} missing — run build_claims_index.py first", file=sys.stderr)
        return 1
    rows = data["claims"]
    c = data["counts"]
    coverage = {"claims_total": c["claims"], "claims_with_month": c["claims_pub_month"],
                "claims_day_precise": sum(1 for r in rows if pub_day(r)),
                "claims_year_only": c["claims_pub_year_only"],
                "claims_undated": c["claims"] - c["claims_pub_month"] - c["claims_pub_year_only"],
                "documents_total": c["files"], "documents_dated": c["files_with_pub_date"],
                "documents_dated_by_gemini": c["files_dated_by_gemini"], "index_built_at": data["built_at"]}

    months, weeks, days = list(args.monthly), list(args.weekly), list(args.daily)
    if args.all:
        months += sorted({r["pub_date"][:7] for r in rows if r["pub_precision"] in ("month", "day")})
        days += sorted({pub_day(r) for r in rows if pub_day(r)})
        weeks += sorted({iso_week(pub_day(r)) for r in rows if pub_day(r)})

    llm = None
    if months and not args.no_llm:
        from gemini_rest import Gemini
        llm = Gemini(args.model, thinking_budget=args.thinking_budget)

    for m in dict.fromkeys(months):
        use = llm if (not args.llm_since or m >= args.llm_since) else None
        rep = monthly_report(m, rows, coverage, args.out, use, args.force)
        n = rep["narrative"] or {}
        tag = "narrative" if n.get("summary") else n.get("skipped") or n.get("error") or "no narrative"
        print(f"  monthly {m}: {rep['stats']['counts']['claims']} claims ({tag})")
    for w in dict.fromkeys(weeks):
        rep = instance_report("weekly", w, rows, coverage, args.out)
        print(f"  weekly  {w}: {len(rep['detections'])} claims")
    for d in dict.fromkeys(days):
        rep = instance_report("daily", d, rows, coverage, args.out)
        print(f"  daily   {d}: {len(rep['detections'])} claims")
    if args.all:
        # drop weekly / daily reports for periods that no longer have claims (e.g. ones
        # left over from the old detection-date basis), locally and in the database
        for kind, keep in (("weekly", set(weeks)), ("daily", set(days))):
            gone = prune_reports(args.out, kind, keep)
            if gone:
                print(f"  removed {gone} stale {kind} report(s)")

    idx = write_index(args.out, coverage)
    print(f"index: {len(idx['monthly'])} monthly, {len(idx['weekly'])} weekly, {len(idx['daily'])} daily")
    if llm:
        print(f"usage: {json.dumps(llm.usage_report())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
