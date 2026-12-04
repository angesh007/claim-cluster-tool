#!/usr/bin/env python3
"""
make_method_pdf.py — writes docs/Hybrid_Clustering_Method.pdf, a plain-language
explanation of how claims are clustered with the hybrid method.

Usage: ~/Desktop/CodeBase/.venv/bin/python docs/make_method_pdf.py   (needs reportlab)
"""

import os

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Hybrid_Clustering_Method.pdf")

FONTS = "/System/Library/Fonts/Supplemental/"
pdfmetrics.registerFont(TTFont("Arial", FONTS + "Arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", FONTS + "Arial Bold.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", FONTS + "Arial Italic.ttf"))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")

NAVY = colors.HexColor("#0F172A")
SAFFRON = colors.HexColor("#FF9933")
INK = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")
LINE = colors.HexColor("#CBD5E1")
WASH = colors.HexColor("#FFF8F0")
GREEN = colors.HexColor("#15803D")
GREEN_WASH = colors.HexColor("#DCFCE7")
RED = colors.HexColor("#B91C1C")
BLUE_WASH = colors.HexColor("#E0F2FE")

ss = {
    "title": ParagraphStyle("title", fontName="Arial-Bold", fontSize=22, leading=27, textColor=NAVY, spaceAfter=6),
    "sub": ParagraphStyle("sub", fontName="Arial", fontSize=10.5, leading=15, textColor=MUTED, spaceAfter=14),
    "h1": ParagraphStyle("h1", fontName="Arial-Bold", fontSize=15, leading=19, textColor=NAVY, spaceBefore=18, spaceAfter=6, keepWithNext=1),
    "h2": ParagraphStyle("h2", fontName="Arial-Bold", fontSize=11.5, leading=15, textColor=INK, spaceBefore=10, spaceAfter=4, keepWithNext=1),
    "body": ParagraphStyle("body", fontName="Arial", fontSize=10, leading=14.5, textColor=INK, spaceAfter=6, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Arial", fontSize=8.5, leading=12, textColor=MUTED, spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="Arial", fontSize=9, leading=12, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Arial-Bold", fontSize=9, leading=12, textColor=colors.white),
    "box": ParagraphStyle("box", fontName="Arial", fontSize=10, leading=14.5, textColor=INK),
}
P = lambda t, s="body": Paragraph(t, ss[s])


def bullets(items):
    return [Paragraph(f"•&nbsp;&nbsp;{t}", ParagraphStyle("b", parent=ss["body"], leftIndent=12, firstLineIndent=-9))
            for t in items]


def table(rows, widths, head=True, zebra=True, highlight_row=None):
    data = [[Paragraph(str(c), ss["cellb"] if head and r == 0 else ss["cell"]) for c in row]
            for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if head:
        style.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    if zebra:
        for r in range(1 if head else 0, len(rows)):
            if r % 2 == 0:
                style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F8FAFC")))
    if highlight_row is not None:
        style.append(("BACKGROUND", (0, highlight_row), (-1, highlight_row), WASH))
    t.setStyle(TableStyle(style))
    t.spaceAfter = 8
    return t


def callout(text, color=WASH, border=SAFFRON):
    t = Table([[Paragraph(text, ss["box"])]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color), ("LINEBEFORE", (0, 0), (0, -1), 3, border),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


# ── drawings ──────────────────────────────────────────────────────────────

def flow_diagram():
    """Vertical pipeline: JSON → links → joining → review → outputs."""
    steps = [
        ("1  Read the JSON files", "1,124 analysed articles · every flagged claim in refs[] · 3,573 claims"),
        ("2  Clean and group identical text", "lower-case, remove punctuation · identical sentences = 1 text · 3,317 texts"),
        ("3  FIRST CHAIN: find links between claims", "same words (word overlap)  or  same meaning (Gemini embedding, similarity ≥ 0.90)"),
        ("4  NEXT CHAIN: join links into clusters", "strongest link first · refuse a join if any two claims would be < 0.85 alike"),
        ("5  Bring back the human review", "reviewed clusters kept exactly · manual splits / merges / removals re-applied"),
        ("6  FINAL OUTPUT", "447 clusters · 1,139 claims → names & themes → sentiment → reports"),
    ]
    w, bh, gap = 480, 40, 14
    h = len(steps) * (bh + gap)
    d = Drawing(w, h)
    for i, (title, sub) in enumerate(steps):
        y = h - (i + 1) * (bh + gap) + gap
        key = i in (2, 3)
        d.add(Rect(10, y, w - 20, bh, rx=6, ry=6, fillColor=WASH if key else colors.white,
                   strokeColor=SAFFRON if key else LINE, strokeWidth=1.6 if key else 0.8))
        d.add(String(22, y + bh - 15, title, fontName="Arial-Bold", fontSize=10.5, fillColor=NAVY))
        d.add(String(22, y + 8, sub, fontName="Arial", fontSize=8.6, fillColor=MUTED))
        if i < len(steps) - 1:
            x = w / 2
            d.add(Line(x, y, x, y - gap + 2, strokeColor=MUTED, strokeWidth=1))
            d.add(PolyLine([x - 4, y - gap + 7, x, y - gap + 2, x + 4, y - gap + 7], strokeColor=MUTED, strokeWidth=1))
    return d


def graph(nodes, edges, groups, width=230, height=120, title=None):
    """nodes: {name: (x, y)}; edges: (a, b, label, kind) kind = join | refused | weak;
    groups: list of node-name lists drawn as shaded result clusters."""
    d = Drawing(width, height)
    if title:
        d.add(String(4, height - 12, title, fontName="Arial-Bold", fontSize=9, fillColor=NAVY))
    for g in groups:
        xs = [nodes[n][0] for n in g]
        ys = [nodes[n][1] for n in g]
        d.add(Rect(min(xs) - 20, min(ys) - 20, max(xs) - min(xs) + 40, max(ys) - min(ys) + 40, rx=14, ry=14,
                   fillColor=GREEN_WASH, strokeColor=GREEN, strokeWidth=0.8))
    for a, b, label, kind, *via in edges:
        (x1, y1), (x2, y2) = nodes[a], nodes[b]
        col = {"join": GREEN, "refused": RED, "weak": MUTED}[kind]
        pts = [(x1, y1), *(via[0] if via else []), (x2, y2)]
        for (px, py), (qx, qy) in zip(pts, pts[1:]):
            ln = Line(px, py, qx, qy, strokeColor=col, strokeWidth=1.8 if kind == "join" else 1.1)
            if kind != "join":
                ln.strokeDashArray = [3, 3]
            d.add(ln)
        k = len(pts) // 2
        mx, my = (pts[k - 1][0] + pts[k][0]) / 2, (pts[k - 1][1] + pts[k][1]) / 2
        d.add(Rect(mx - 15, my - 6, 30, 12, fillColor=colors.white, strokeColor=None))
        d.add(String(mx, my - 3, label, fontName="Arial-Bold" if kind == "join" else "Arial", fontSize=8,
                     fillColor=col, textAnchor="middle"))
    for name, (x, y) in nodes.items():
        d.add(Circle(x, y, 11, fillColor=colors.white, strokeColor=NAVY, strokeWidth=1.2))
        d.add(String(x, y - 4, name, fontName="Arial-Bold", fontSize=11, fillColor=NAVY, textAnchor="middle"))
    return d


def legend():
    d = Drawing(480, 34)
    rows = [[(GREEN, False, "solid green = linked and joined"), (RED, True, "dashed red = linked, but the join is refused by the floor")],
            [(MUTED, True, "dashed grey = not linked (below 0.90)"), (None, None, "= final cluster")]]
    for r, items in enumerate(rows):
        y, x = 24 - r * 16, 0
        for col, dash, text in items:
            if col is None:
                d.add(Rect(x, y - 6, 18, 12, rx=4, ry=4, fillColor=GREEN_WASH, strokeColor=GREEN, strokeWidth=0.8))
            else:
                ln = Line(x, y, x + 22, y, strokeColor=col, strokeWidth=1.6)
                if dash:
                    ln.strokeDashArray = [3, 3]
                d.add(ln)
            d.add(String(x + 27, y - 3, text, fontName="Arial", fontSize=8, fillColor=INK))
            x += 230
    return d


def side_by_side(*drawings):
    t = Table([list(drawings)], colWidths=[85 * mm] * len(drawings))
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return t


# ── page decoration ───────────────────────────────────────────────────────

def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(SAFFRON)
    canvas.rect(18 * mm, A4[1] - 12 * mm, 10 * mm, 1.2 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor("#138808"))
    canvas.rect(30 * mm, A4[1] - 12 * mm, 3 * mm, 1.2 * mm, stroke=0, fill=1)
    canvas.setFont("Arial", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "Claim clustering · Hybrid method explained")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


# ── content ───────────────────────────────────────────────────────────────

def build():
    s = []
    s += [P("How claims are grouped: the Hybrid method", "title"),
          P("A plain-language guide to the current clustering method (Hybrid A), from the raw JSON files to the "
            "final clusters, with worked examples. November 2026.", "sub")]

    s.append(callout(
        "<b>In one sentence:</b> claims are joined into a cluster when they are clearly about the same thing, "
        "and claims may join through a chain of similar claims, <b>but a cluster may never end up holding two "
        "claims that are clearly different from each other</b>."))
    s.append(Spacer(1, 10))

    s.append(P("Important terms", "h1"))
    s.append(table([
        ["Term", "What it means here"],
        ["Claim", "One flagged sentence from an article (one entry in the JSON <i>refs</i> list)."],
        ["Embedding", "A list of 768 numbers that Gemini (<i>gemini-embedding-001</i>) makes for a sentence. "
                      "Sentences with similar meaning get similar numbers."],
        ["Similarity score", "How alike two claims are, from 0 (unrelated) to 1 (the same). Measured as the "
                             "<b>cosine similarity</b> of their embeddings; claims sharing most of their words count as 1.0."],
        ["Link", "Two claims are <b>linked</b> when their similarity is at least the <b>threshold (0.90)</b>, "
                 "or they share most of their words."],
        ["Floor", "The safety limit, <b>0.85</b>. No two claims inside one cluster may be less alike than this."],
        ["Chain", "A–B linked and B–C linked: C reaches A through B even if A and C are not linked themselves."],
        ["Single linkage", "The old method: any chain is enough to put claims in one cluster."],
        ["Hybrid A", "The current method: chains are allowed, but every join is checked against the floor."],
        ["Cluster", "A group of claims that make the same claim. Each claim is in exactly one cluster (or alone)."],
    ], [32 * mm, 138 * mm]))

    s.append(P("The process, step by step", "h1"))
    s.append(P("The whole run takes about one second for clustering itself, because the Gemini embeddings are "
               "cached from earlier runs. Only new sentences need a call to Gemini."))
    s.append(flow_diagram())
    s.append(Spacer(1, 6))

    s.append(P("Step 1: Read the JSON files", "h2"))
    s.append(P("The program (<i>build_clusters.py</i>) opens every analysed file in the <i>Entity_with_rebuttal</i> "
               "folder. Each file is one article, paper or statement, and its <i>refs</i> list holds the flagged claims: "
               "the sentence, its score, method, topic, rebuttal and so on. Every claim gets a fixed key "
               "(file name + claim number) so it can be found again later. Claims shorter than 5 words are skipped. "
               "Result: <b>3,573 claims</b> from 1,124 files."))
    s.append(P("Step 2: Clean the text and group identical sentences", "h2"))
    s.append(P("Each sentence is <b>normalised</b>: lower-case, punctuation and accents removed. Sentences that become "
               "exactly the same (the same quote in different articles) are treated as one text from here on. "
               "Result: <b>3,317 distinct texts</b>."))
    s.append(P("Step 3: The first chain of work — find the links", "h2"))
    s.append(P("Every pair of texts is tested. A pair becomes a <b>link</b> in either of two ways:"))
    s += bullets([
        "<b>Same words.</b> The sentences are cut into 3-word pieces. If more than 55% of all pieces are shared "
        "(<b>Jaccard ≥ 0.55</b>), or 80% of the shorter sentence's pieces appear in the longer one "
        "(<b>containment ≥ 0.80</b>, which catches a short quote inside a longer sentence), they are linked with score 1.0.",
        "<b>Same meaning.</b> The two Gemini embeddings are compared. If their <b>cosine similarity is at least 0.90</b>, "
        "they are linked with that score, even if the words are different.",
    ])
    s.append(P("To avoid comparing all 5.5 million pairs word by word, the program first picks likely pairs "
               "(shared rare words and <b>MinHash LSH</b>, a fast \"looks similar\" filter). This only saves time; it "
               "does not change which pairs link."))
    s.append(P("Step 4: The next chain of work — join the links into clusters (the hybrid part)", "h2"))
    s += bullets([
        "Every claim starts alone in its own group.",
        "The links are sorted from <b>strongest to weakest</b>, so the most obvious matches are joined first.",
        "For each link, the program imagines joining the two groups and checks <b>every pair</b> in the combined group.",
        "If all pairs are at least <b>0.85</b> alike (the floor), the groups are joined. If even one pair is below 0.85, "
        "the join is <b>refused</b> and the two groups stay separate.",
        "When the list is finished, each group is a cluster. On the current data, 434 joins were kept and "
        "<b>153 were refused</b> (chains that would have mixed different claims).",
    ])
    s.append(P("Step 5: Bring back the human review", "h2"))
    s.append(P("The earlier review of all 370 clusters is kept exactly (<i>--keep-review</i>): reviewed clusters come back "
               "as approved, manual splits and merges are re-applied, and removed claims stay removed. Because the program "
               "renumbers clusters on every run, each reviewed cluster is matched to its new cluster by its claims, never by "
               "its old number. The hybrid method therefore only decides where the other, not-yet-reviewed claims go."))
    s.append(P("Step 6: The final output", "h2"))
    s += bullets([
        "<b>clusters.json</b>: 447 clusters with 2 or more claims, holding 1,139 claims (273 of them newly grouped).",
        "<b>Names and themes</b>: Gemini (<i>gemini-2.5-flash</i>) gives each new cluster a short title and 1–3 themes; "
        "reviewed clusters keep their existing names (<i>build_cluster_names.py</i>).",
        "<b>clusters_meta.json</b>: single-claim clusters are dropped and source details (document, author, date, "
        "rebuttal) are added (<i>build_meta.py</i>).",
        "<b>Sentiment</b>: Gemini rates the tone of each cluster (<i>build_sentiment.py</i>).",
        "<b>Reports</b>: the claims index and the monthly, weekly and daily reports are rebuilt on the new clusters.",
    ])

    s.append(P("How the method was tested", "h1"))
    s.append(P("The methods were compared on the same claims against the <b>human-reviewed clusters</b> (866 claims), "
               "used as the answer key. Two scores were measured:"))
    s += bullets([
        "<b>Precision</b>: of the claims a method put together, how many the review also put together "
        "(high = few wrong groupings).",
        "<b>Recall</b>: of the claims the review put together, how many the method also found "
        "(high = few missed groupings).",
        "<b>F1</b>: one number combining both (higher is better).",
    ])
    s.append(table([
        ["Method", "Precision", "Recall", "F1", "Largest cluster", "Verdict"],
        ["Single linkage (old)", "82.9%", "82.5%", "0.827", "22", "Good, but lets some wrong chains through"],
        ["Complete linkage", "99.8%", "62.6%", "0.769", "5", "Very clean, but breaks clusters into tiny pieces"],
        ["<b>Hybrid A (current)</b>", "<b>91.2%</b>", "<b>81.6%</b>", "<b>0.861</b>", "16", "<b>Best overall: clean and keeps big clusters</b>"],
        ["Hybrid B", "95.3%", "69.5%", "0.804", "7", "Splits too much, like complete linkage"],
    ], [38 * mm, 20 * mm, 17 * mm, 15 * mm, 22 * mm, 58 * mm], highlight_row=3))
    s.append(P("Hybrid A was tested at link thresholds 0.88, 0.90 and 0.92 with floors 0.70, 0.75, 0.80 and 0.85. "
               "The best result was threshold 0.90 with floor 0.85, which is the setting in use now. A lower threshold "
               "finds more paraphrases, and the floor stops them from forming wrong chains: plain single linkage at 0.90 "
               "collapses into one 163-claim chain, while Hybrid A keeps its largest cluster at 16.", "body"))
    s.append(P("Note: the review started from single-linkage results, so the answer key slightly favours single linkage. "
               "Newly grouped claims that were never reviewed are not counted in these scores and should be spot-checked.",
               "small"))

    s.append(P("Worked examples", "h1"))
    s.append(P("These examples were run through the same joining code that builds the real clusters. "
               "Threshold = 0.90 (needed for a link), floor = 0.85 (needed between every pair in a cluster)."))
    s.append(legend())
    s.append(Spacer(1, 4))

    s.append(P("Case 1: A is linked to B, and B is linked to C", "h2"))
    s.append(P("A and C are not linked to each other directly. Whether all three form one cluster depends on "
               "<b>how alike A and C still are</b>."))
    tri = {"A": (40, 40), "B": (115, 85), "C": (190, 40)}
    g1 = graph(tri, [("A", "B", "0.95", "join"), ("B", "C", "0.92", "join"), ("A", "C", "0.88", "weak")],
               [["A", "B", "C"]], title="1a · A–C = 0.88 (above the floor)")
    g2 = graph(tri, [("A", "B", "0.95", "join"), ("B", "C", "0.92", "refused"), ("A", "C", "0.80", "weak")],
               [["A", "B"], ["C"]], title="1b · A–C = 0.80 (below the floor)")
    s.append(KeepTogether([side_by_side(g1, g2)]))
    s.append(table([
        ["", "What happens", "Result"],
        ["1a", "A–B (0.95) is joined first. Then B–C (0.92): the combined group {A, B, C} has weakest pair A–C = 0.88, "
               "which is above 0.85, so the join is allowed.", "<b>One cluster {A, B, C}</b>"],
        ["1b", "A–B (0.95) is joined first. Then B–C (0.92): the combined group would contain A–C = 0.80, below 0.85, "
               "so the join is refused.", "<b>Two: {A, B} and {C}</b>"],
        ["1c", "Same as 1b, but B–C is the stronger link (0.95) and A–B the weaker (0.92). B–C is joined first; "
               "A–B is then refused.", "<b>Two: {B, C} and {A}</b>"],
    ], [10 * mm, 112 * mm, 48 * mm]))
    s.append(P("So the strongest link decides who B ends up with. The old single linkage would have put A, B and C "
               "together in all three cases, because the chain A–B–C is enough for it.", "body"))

    line = {"A": (30, 62), "B": (90, 92), "C": (150, 62), "D": (210, 92)}
    g3 = graph(line, [("A", "B", "0.95", "join"), ("C", "D", "0.93", "join"), ("B", "C", "0.91", "refused"),
                      ("A", "D", "0.80", "weak", [(30, 22), (210, 22)])],
               [["A", "B"], ["C", "D"]], width=240, height=130, title="2a · A–D = 0.80 (below the floor)")
    g4 = graph(line, [("A", "B", "0.95", "join"), ("C", "D", "0.93", "join"), ("B", "C", "0.91", "join"),
                      ("A", "D", "0.87", "weak", [(30, 22), (210, 22)])],
               [["A", "B", "C", "D"]], width=240, height=130, title="2b · A–D = 0.87 (above the floor)")
    s.append(KeepTogether([P("Case 2: A is linked to B, B is linked to C, and D is linked to C", "h2"),
                           P("Four claims in a line: A–B–C–D. The question is whether the whole line becomes one cluster."),
                           side_by_side(g3, g4)]))
    s.append(table([
        ["Order", "Link", "Group it would create", "Weakest pair inside", "Decision (2a)"],
        ["1", "A–B 0.95", "{A, B}", "A–B 0.95", "Join"],
        ["2", "C–D 0.93", "{C, D}", "C–D 0.93", "Join"],
        ["3", "B–C 0.91", "{A, B, C, D}", "A–D 0.80", "<b>Refuse</b> (0.80 < 0.85)"],
    ], [14 * mm, 22 * mm, 38 * mm, 36 * mm, 60 * mm]))
    s.append(P("Other similarities used in this example: A–C 0.88, B–D 0.86. In <b>2a</b> the two ends of the line (A and D) "
               "are too different, so the result is <b>two clusters, {A, B} and {C, D}</b>. In <b>2b</b>, where A–D is 0.87, "
               "every pair is at least 0.85, so all four form <b>one cluster {A, B, C, D}</b>. Single linkage would always "
               "give one cluster of four, however different A and D are."))

    s.append(P("Can one claim be in more than one cluster?", "h1"))
    s.append(callout(
        "<b>No. Each claim belongs to exactly one cluster, or stays on its own.</b> When two groups are joined they become "
        "one group; when a join is refused, both groups simply stay as they are. Claims are never copied, so a claim "
        "that fits two places goes with whichever link was stronger (see case 1c)."))
    s.append(Spacer(1, 6))
    s.append(P("What <b>can</b> appear in several places is a <b>cluster</b>: each cluster has 1 to 3 themes "
               "(for example <i>Gandhi assassination</i> and <i>Nazi / fascist comparison</i>), so its claims show up under "
               "each of those themes in the explorer. The chain of ownership is: "
               "<b>one claim → one cluster → one or more themes</b>."))

    s.append(P("Settings and files at a glance", "h1"))
    s.append(table([
        ["Setting / file", "Value or role"],
        ["Link threshold (--semantic-merge)", "0.90 cosine similarity, or shared wording (Jaccard ≥ 0.55 / containment ≥ 0.80)"],
        ["Floor (--floor)", "0.85: no two claims in a cluster may be less alike"],
        ["Keep review (--keep-review)", "reviewed clusters stay exactly as approved"],
        ["build_clusters.py", "steps 1–5: reads JSON, finds links, joins with the floor, re-applies the review"],
        ["build_cluster_names.py, build_meta.py, build_sentiment.py", "step 6: names and themes, source details, tone"],
        ["run_pipeline.py", "runs every step in order with these settings"],
        ["single_linkage_approach/", "the previous single-linkage results, kept for comparison or rollback"],
        ["experiment/", "the tests behind this choice (complete linkage, hybrid A and B)"],
    ], [62 * mm, 108 * mm]))
    return s


def main():
    doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title="How claims are grouped: the Hybrid method",
                            author="Claim cluster tool", subject="Hybrid A clustering method explained")
    doc.build(build(), onFirstPage=on_page, onLaterPages=on_page)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
