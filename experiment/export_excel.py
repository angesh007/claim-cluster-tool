#!/usr/bin/env python3
"""
export_excel.py — write the linkage experiment to experiment/linkage_experiment.xlsx
for review and sharing. Reads experiment/results/*.json (run complete_linkage.py first).

Sheets:
  Summary            headline, method, scorecard (Single vs Complete), notes
  Comparison         one row per single-linkage cluster: how complete linkage split it
  Single Linkage     one row per claim, grouped by single-linkage cluster
  Complete Linkage   one row per claim, grouped by complete-linkage cluster
  Threshold Sweep    both methods at cosine 0.88-0.96
  Review Cases       the clusters the human review had to split, and what complete linkage did

Counts on the Summary sheet are formulas over the cluster sheets; precision/recall
come from comparison.json (blue = value from the experiment, black = formula).

Usage: ~/Desktop/CodeBase/.venv/bin/python experiment/export_excel.py
"""

from __future__ import annotations

import json
import os

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
OUT = os.path.join(HERE, "linkage_experiment.xlsx")

FONT = "Arial"
NAVY, SAFFRON, WASH = "0F172A", "FF9933", "FFF8F0"
f_base = Font(name=FONT, size=10)
f_head = Font(name=FONT, size=10, bold=True, color="FFFFFF")
f_title = Font(name=FONT, size=16, bold=True, color=NAVY)
f_sub = Font(name=FONT, size=10, italic=True, color="64748B")
f_bold = Font(name=FONT, size=10, bold=True)
f_input = Font(name=FONT, size=10, color="0000FF")          # value taken from the experiment output
fill_head = PatternFill("solid", fgColor=NAVY)
fill_wash = PatternFill("solid", fgColor=WASH)
fill_alt = PatternFill("solid", fgColor="F8FAFC")
fill_bad = PatternFill("solid", fgColor="FEE2E2")
fill_good = PatternFill("solid", fgColor="DCFCE7")
thin = Side(style="thin", color="E2E8F0")
border = Border(bottom=thin)
wrap = Alignment(wrap_text=True, vertical="top")
top = Alignment(vertical="top")


def header(ws, row: int, labels: list[str], widths: list[int] | None = None) -> None:
    for i, label in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=label)
        c.font, c.fill = f_head, fill_head
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 30
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def body(ws, row: int, values: list, fmts: dict | None = None, band: bool = False, wrap_cols=()) -> None:
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        c.font = f_base
        c.border = border
        c.alignment = wrap if i in wrap_cols else top
        if band:
            c.fill = fill_alt
        if fmts and i in fmts:
            c.number_format = fmts[i]


def main() -> int:
    cmp = json.load(open(os.path.join(RES, "comparison.json"), encoding="utf-8"))
    cl = json.load(open(os.path.join(RES, "complete_linkage_clusters.json"), encoding="utf-8"))["clusters"]
    sl = json.load(open(os.path.join(RES, "single_linkage_clusters.json"), encoding="utf-8"))["clusters"]
    th = cmp["threshold"]
    wb = Workbook()

    # ── Single Linkage (claim level) ──
    ws_s = wb.active
    ws_s.title = "Single Linkage"
    header(ws_s, 1, ["Single cluster", "Cluster size (claims)", "Weakest cosine in cluster", "Claim",
                     "Document", "Source file", "Claim score", "Reviewed cluster", "Complete-linkage cluster"],
           [14, 12, 13, 80, 40, 30, 10, 14, 16])
    key_cl = {x["key"]: c["id"] for c in cl for x in c["claims"]}
    r = 2
    for gi, c in enumerate(sorted(sl, key=lambda c: (-c["size"], c["id"]))):
        for x in c["claims"]:
            body(ws_s, r, [c["id"], c["size"], c["min_cosine"], x["text"], x["doc_title"], x["file"], x["score"],
                           x["reviewed_cluster"] or "not kept", key_cl.get(x["key"], "singleton")],
                 {3: "0.000"}, band=gi % 2 == 1, wrap_cols=(4, 5))
            r += 1
    s_last = r - 1
    ws_s.freeze_panes = "B2"
    ws_s.auto_filter.ref = f"A1:I{s_last}"
    ws_s.conditional_formatting.add(f"C2:C{s_last}", CellIsRule(operator="lessThan", formula=["0.8"], fill=fill_bad))

    # ── Complete Linkage (claim level) ──
    ws_c = wb.create_sheet("Complete Linkage")
    header(ws_c, 1, ["Complete cluster", "Cluster size (claims)", "Weakest link (every pair at least this)",
                     "Weakest cosine in cluster", "Mean cosine", "Claim", "Document", "Source file", "Claim score",
                     "Single cluster it came from", "Reviewed cluster", "Also fits cluster"],
           [14, 12, 15, 13, 11, 80, 40, 30, 10, 14, 14, 14])
    r = 2
    for gi, c in enumerate(cl):
        also = {a["text"]: a["also_fits"] for a in c["also_fits"]}
        for x in c["claims"]:
            body(ws_c, r, [c["id"], c["size"], c["weakest_link"], c["min_cosine"], c["mean_cosine"], x["text"],
                           x["doc_title"], x["file"], x["score"], x["single_cluster"] or "",
                           x["reviewed_cluster"] or "not kept", also.get(x["text"], "")],
                 {3: "0.000", 4: "0.000", 5: "0.000"}, band=gi % 2 == 1, wrap_cols=(6, 7))
            r += 1
    c_last = r - 1
    ws_c.freeze_panes = "B2"
    ws_c.auto_filter.ref = f"A1:L{c_last}"
    ws_c.conditional_formatting.add(f"D2:D{c_last}", CellIsRule(operator="lessThan", formula=["0.8"], fill=fill_bad))

    # ── Comparison (one row per single-linkage cluster) ──
    ws_m = wb.create_sheet("Comparison", 0)
    header(ws_m, 1, ["Single cluster", "Representative claim", "Claims", "Distinct texts",
                     "Weakest cosine (single)", "Complete-linkage parts", "Complete clusters",
                     "Reviewed clusters", "Outcome"],
           [14, 70, 9, 10, 13, 12, 34, 28, 22])
    rows = sorted(sl, key=lambda c: (-(len(c["complete_clusters"]) > 1), -c["size"], c["id"]))
    for i, c in enumerate(rows, 2):
        parts = len(c["complete_clusters"])
        body(ws_m, i, [c["id"], c["label"], c["size"], c["distinct_texts"], c["min_cosine"], parts,
                       ", ".join(c["complete_clusters"]), ", ".join(c["reviewed_clusters"]) or "not kept",
                       f'=IF(F{i}>1,"Split into "&F{i}&" parts","Kept whole")'],
             {5: "0.000"}, wrap_cols=(2, 7, 8))
    m_last = len(rows) + 1
    ws_m.freeze_panes = "B2"
    ws_m.auto_filter.ref = f"A1:I{m_last}"
    ws_m.conditional_formatting.add(f"F2:F{m_last}", CellIsRule(operator="greaterThan", formula=["1"], fill=fill_wash))
    ws_m.conditional_formatting.add(f"E2:E{m_last}", CellIsRule(operator="lessThan", formula=["0.8"], fill=fill_bad))

    # ── Threshold Sweep ──
    ws_t = wb.create_sheet("Threshold Sweep")
    header(ws_t, 1, ["Cosine threshold", "Single: clusters", "Single: largest", "Single: precision", "Single: recall",
                     "Single: F1", "Complete: clusters", "Complete: largest", "Complete: precision",
                     "Complete: recall", "Complete: F1", "Better F1"], [12, 11, 11, 11, 11, 10, 12, 12, 12, 12, 11, 11])
    for i, s in enumerate(cmp["sweep"], 2):
        a, b = s["single"], s["complete"]
        body(ws_t, i, [s["threshold"], a["clusters_2plus"], a["largest"], a["precision"], a["recall"],
                       f"=IF(D{i}+E{i}=0,0,2*D{i}*E{i}/(D{i}+E{i}))", b["clusters_2plus"], b["largest"],
                       b["precision"], b["recall"], f"=IF(I{i}+J{i}=0,0,2*I{i}*J{i}/(I{i}+J{i}))",
                       f'=IF(F{i}>K{i},"Single","Complete")'],
             {1: "0.00", 4: "0.0%", 5: "0.0%", 6: "0.000", 9: "0.0%", 10: "0.0%", 11: "0.000"})
        for col in (2, 3, 4, 5, 7, 8, 9, 10):
            ws_t.cell(row=i, column=col).font = f_input
        if s["threshold"] == th:
            for col in range(1, 13):
                ws_t.cell(row=i, column=col).fill = fill_wash
    t_last = len(cmp["sweep"]) + 1
    ws_t.cell(row=t_last + 2, column=1, value=f"Highlighted row = production threshold ({th}). Blue = value from "
              "experiment/results/comparison.json; F1 and 'Better F1' are formulas.").font = f_sub

    # ── Review Cases ──
    ws_r = wb.create_sheet("Review Cases")
    header(ws_r, 1, ["Single cluster", "Claims", "Human review split it into", "Complete-linkage part",
                     "Claims per reviewed cluster in this part", "Part agrees with review?"], [14, 9, 30, 22, 40, 18])
    r = 2
    for case in cmp["review_cases"]:
        for part, counts in case["complete_split"].items():
            kinds = [k for k in counts if k not in ("null", None)]
            body(ws_r, r, [case["single_cluster"], case["size"], ", ".join(case["reviewed_into"]), part,
                           ", ".join(f"{k}: {n}" for k, n in counts.items()),
                           "n/a (left alone)" if part == "singleton" else ("Yes" if len(kinds) <= 1 else "No, mixes")],
                 wrap_cols=(5,))
            r += 1

    # ── Summary (first sheet) ──
    ws = wb.create_sheet("Summary", 0)
    ws.column_dimensions["A"].width = 46
    for col in "BCD":
        ws.column_dimensions[col].width = 16
    ws.column_dimensions["E"].width = 60
    ws["A1"] = "Linkage experiment: complete vs single linkage"
    ws["A1"].font = f_title
    ws["A2"] = (f"Generated {cmp['generated_at'].replace('T', ' ')} · {cmp['inputs']['claims']} claims · "
                f"{cmp['inputs']['distinct_texts']} distinct texts · link rule: word Jaccard ≥ {cmp['link_rule']['jaccard']}, "
                f"containment ≥ {cmp['link_rule']['containment']}, cosine ≥ {th}")
    ws["A2"].font = f_sub
    s, k = cmp["single_original"], cmp["complete"]
    ws["A4"] = (f"Result: complete linkage is almost perfectly precise ({k['precision']:.1%} vs {s['precision']:.1%}) and "
                f"removes chaining (largest cluster {k['largest']} vs {s['largest']} claims), but it splits "
                f"{1 - k['recall']:.0%} of same-claim pairs apart, so at cosine {th} its F1 is lower "
                f"({k['f1']:.3f} vs {s['f1']:.3f}). It is far more stable at lower thresholds, where single linkage "
                f"collapses into one giant chain.")
    ws["A4"].font = f_bold
    ws["A4"].alignment = wrap
    ws.merge_cells("A4:E4")
    ws.row_dimensions[4].height = 58

    ws["A6"] = "Method"
    ws["A6"].font = f_bold
    method = [
        "Same claims, same cached Gemini embeddings, same link rule; only how links become clusters differs.",
        "Single linkage (current): a cluster is any chain of links (A–B and B–C puts A, B, C together).",
        "Complete linkage (experiment): every pair inside a cluster must be linked; groups merge only while their weakest pair is still above the threshold.",
        "Reference: the human-reviewed clusters (866 claims). They started from single-linkage output, so they favour single linkage on recall.",
    ]
    for i, line in enumerate(method, 7):
        ws.cell(row=i, column=1, value=f"• {line}").font = f_base
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=5)

    hr = 12
    for col, label in enumerate(["Measure", "Single", "Complete", "Better", "How it is computed"], 1):
        c = ws.cell(row=hr, column=col, value=label)
        c.font, c.fill = f_head, fill_head
    S, C = "'Single Linkage'", "'Complete Linkage'"
    sA, sB, sC = f"{S}!$A$2:$A${s_last}", f"{S}!$B$2:$B${s_last}", f"{S}!$C$2:$C${s_last}"
    cA, cB, cD = f"{C}!$A$2:$A${c_last}", f"{C}!$B$2:$B${c_last}", f"{C}!$D$2:$D${c_last}"
    metrics = [
        # label, single, complete, better ("high"/"low"/None), note, number format, input?
        ("Clusters with 2+ claims", f"=SUMPRODUCT(1/COUNTIF({sA},{sA}))", f"=SUMPRODUCT(1/COUNTIF({cA},{cA}))",
         None, "distinct cluster IDs on each cluster sheet", "0", False),
        ("Claims in those clusters", f"=COUNTA({sA})", f"=COUNTA({cA})", None, "rows on each cluster sheet", "#,##0", False),
        ("Largest cluster (claims)", f"=MAX({sB})", f"=MAX({cB})", "low", "max of Cluster size", "0", False),
        ("Clusters with a pair below cosine 0.80", f"=SUMPRODUCT(({sC}<0.8)/COUNTIF({sA},{sA}))",
         f"=SUMPRODUCT(({cD}<0.8)/COUNTIF({cA},{cA}))", "low", "clusters whose weakest cosine < 0.80 (chaining sign)", "0", False),
        ("Precision vs review", s["precision"], k["precision"], "high", "grouped pairs the review also grouped (comparison.json)", "0.0%", True),
        ("Recall vs review", s["recall"], k["recall"], "high", "review pairs the method also grouped (comparison.json)", "0.0%", True),
        ("F1", f"=IF(B17+B18=0,0,2*B17*B18/(B17+B18))", f"=IF(C17+C18=0,0,2*C17*C18/(C17+C18))", "high",
         "2 × precision × recall / (precision + recall)", "0.000", False),
        ("Reviewed clusters reproduced exactly (of 370)", s["reviewed_clusters_reproduced_exactly"],
         k["reviewed_clusters_reproduced_exactly"], "high", "comparison.json", "0", True),
        ("Clusters mixing two reviewed clusters", s["predicted_clusters_mixing_reviewed_clusters"],
         k["predicted_clusters_mixing_reviewed_clusters"], "low", "comparison.json", "0", True),
        ("Single clusters split by complete linkage", None, f"=COUNTIF(Comparison!$F$2:$F${m_last},\">1\")", None,
         "rows on Comparison with more than 1 complete part", "0", False),
        ("Claims that also fit a second cluster", None, f"=COUNTIF({C}!$L$2:$L${c_last},\"?*\")", None,
         "complete linkage only; see 'Also fits cluster'", "0", False),
    ]
    for i, (label, a, b, better, note, fmt, is_input) in enumerate(metrics, hr + 1):
        ws.cell(row=i, column=1, value=label).font = f_base
        for col, v in ((2, a), (3, b)):
            c = ws.cell(row=i, column=col, value=v if v is not None else "—")
            c.font = f_input if is_input else f_base
            c.number_format = fmt
            c.alignment = Alignment(horizontal="right")
        if better:
            op = ">" if better == "high" else "<"
            ws.cell(row=i, column=4, value=f'=IF(B{i}=C{i},"Tie",IF(B{i}{op}C{i},"Single","Complete"))').font = f_bold
        ws.cell(row=i, column=5, value=note).font = f_sub
        for col in range(1, 6):
            ws.cell(row=i, column=col).border = border
    last_metric = hr + len(metrics)
    ws.conditional_formatting.add(f"D{hr + 1}:D{last_metric}", CellIsRule(operator="equal", formula=['"Complete"'], fill=fill_good))
    ws.conditional_formatting.add(f"D{hr + 1}:D{last_metric}", CellIsRule(operator="equal", formula=['"Single"'], fill=fill_wash))
    ws.cell(row=hr + 5, column=2).comment = Comment("Pairwise precision against clusters.json (human review), "
                                                    "from experiment/results/comparison.json", "experiment")

    n = last_metric + 2
    notes = [
        ("Sheets", ""),
        ("Comparison", "one row per single-linkage cluster: how many parts complete linkage split it into"),
        ("Single Linkage / Complete Linkage", "every claim with its cluster, document, score and reviewed cluster; filter by cluster ID"),
        ("Threshold Sweep", "both methods at cosine 0.88–0.96 (complete linkage is best at 0.90, F1 0.793)"),
        ("Review Cases", "C00001, C00002, C00006: the clusters the human review had to split"),
        ("Colour key", "blue = value from the experiment output · black = formula · red fill = weakest cosine below 0.80"),
        ("Source", "experiment/complete_linkage.py → experiment/results/*.json → this workbook (export_excel.py)"),
    ]
    for j, (a, b) in enumerate(notes):
        ws.cell(row=n + j, column=1, value=a).font = f_bold if not b or j == 0 else f_base
        ws.cell(row=n + j, column=2, value=b).font = f_sub
        ws.merge_cells(start_row=n + j, start_column=2, end_row=n + j, end_column=5)
    ws.freeze_panes = "A3"

    for sheet in wb.worksheets:
        sheet.sheet_view.showGridLines = sheet.title != "Summary"
    wb.save(OUT)
    print(f"wrote {OUT}: Single {s_last - 1} claim rows, Complete {c_last - 1} claim rows, Comparison {m_last - 1} clusters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
