"""
Phase 8: Build polished multi-page PDF report using ReportLab.
Page 1 is a standalone 1-page CFO Memo (M6).
Pages 2+ cover M1 (Data Quality), M3 (12 Questions), M2 (Unit Economics),
M4 (Experiment Readout), Bonus (Halo & Forecast), and M7 (AI Judgment).
"""

from pathlib import Path
import json
import re
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path("outputs")
CHARTS = OUT / "charts"
REPORT_DIR = Path("report")
REPORT_DIR.mkdir(parents=True, exist_ok=True)
PDF_PATH = REPORT_DIR / "Zippto_Night_Owl_Report.pdf"

# Brand palette
NAVY = colors.HexColor("#0F172A")
BLUE = colors.HexColor("#2563EB")
TEAL = colors.HexColor("#0D9488")
RED = colors.HexColor("#DC2626")
AMBER = colors.HexColor("#D97706")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BLUE_BG = colors.HexColor("#EFF6FF")
AMBER_BG = colors.HexColor("#FFFBEB")
BORDER = colors.HexColor("#CBD5E1")
GRID = colors.HexColor("#E2E8F0")


def make_styles():
    ss = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle("kicker", fontName="Helvetica-Bold", fontSize=8, textColor=BLUE, spaceAfter=2, leading=10),
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=19, textColor=NAVY, spaceAfter=4, leading=22),
        "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=9.5, textColor=SLATE, spaceAfter=8, leading=12.5),
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=12.5, textColor=NAVY, spaceBefore=6, spaceAfter=3.5, leading=15),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=9.6, textColor=BLUE, spaceBefore=5.5, spaceAfter=2.5, leading=12.5),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=8.35, textColor=NAVY, spaceAfter=3.5, leading=11.3),
        "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.4, textColor=SLATE, spaceAfter=3, leading=9.8),
        "callout": ParagraphStyle("callout", fontName="Helvetica", fontSize=8.6, textColor=NAVY, leading=12),
        "th": ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7.3, textColor=colors.white, leading=9),
        "td": ParagraphStyle("td", fontName="Helvetica", fontSize=7.2, textColor=NAVY, leading=9.2),
        "td_b": ParagraphStyle("td_b", fontName="Helvetica-Bold", fontSize=7.2, textColor=NAVY, leading=9.2),
    }


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.2)
    canvas.setFillColor(SLATE)
    canvas.drawString(1.5 * cm, 1.0 * cm, "Zippto Night Owl Analytics Report  ·  India AI Open Round 2 (Data Analyst)")
    canvas.drawRightString(A4[0] - 1.5 * cm, 1.0 * cm, f"Page {doc.page}")
    # Subtle top accent bar
    canvas.setFillColor(BLUE)
    canvas.rect(0, A4[1] - 3.5 * mm, A4[0], 3.5 * mm, fill=1, stroke=0)
    canvas.restoreState()


def styled_table(data, col_widths, st_map, align_right=None, header_color=NAVY):
    align_right = set(align_right or [])
    rows = []
    for r_idx, row in enumerate(data):
        out_r = []
        for c_idx, cell in enumerate(row):
            if r_idx == 0:
                p_style = st_map["th"]
                cell_html = str(cell)
            else:
                cell_html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(cell))
                p_style = st_map["td"]
            p = Paragraph(cell_html, p_style)
            out_r.append(p)
        rows.append(out_r)
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), header_color),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
    ]
    for ci in align_right:
        cmds.append(("ALIGN", (ci, 0), (ci, -1), "RIGHT"))
    t.setStyle(TableStyle(cmds))
    return t


def callout_box(text, bg, border_col, st_map, width=18 * cm):
    t = Table([[Paragraph(text, st_map["callout"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, border_col),
        ("BOX", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def kpi_strip(items, width=18 * cm):
    cw = width / len(items)
    cells = []
    for label, val, sub in items:
        html = f'<font size="6.7" color="#475569"><b>{label}</b></font><br/><font size="12.5" color="#0F172A"><b>{val}</b></font><br/><font size="6.5" color="#64748B">{sub}</font>'
        cells.append(Paragraph(html, ParagraphStyle("k", leading=12.5, alignment=1)))
    t = Table([cells], colWidths=[cw] * len(items))
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def build():
    audit = json.loads((OUT / "data_quality_audit.json").read_text(encoding="utf-8"))
    analysis = json.loads((OUT / "analysis_results.json").read_text(encoding="utf-8"))
    q12 = json.loads((OUT / "q12_answers.json").read_text(encoding="utf-8"))

    S = make_styles()
    doc = SimpleDocTemplate(
        str(PDF_PATH), pagesize=A4,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        topMargin=1.1 * cm, bottomMargin=1.25 * cm,
        title="Zippto Night Owl Analytics Report",
    )
    W = A4[0] - 3.0 * cm  # 18 cm usable width
    story = []

    # =========================================================================
    # PAGE 1: STANDALONE 1-PAGE CFO MEMO (M6)
    # =========================================================================
    story.append(Paragraph("EXECUTIVE MEMORANDUM  ·  REQUIREMENT M6 (1 PAGE)", S["kicker"]))
    story.append(Paragraph("Zippto Night Owl: Fix It, Don't Kill It", S["title"]))
    story.append(Paragraph(
        "<b>To:</b> Chief Financial Officer &amp; VP Growth &nbsp;|&nbsp; "
        "<b>From:</b> Data Analytics &nbsp;|&nbsp; "
        "<b>Period:</b> 28 Sep – 22 Nov 2026 (8 weeks since launch) &nbsp;|&nbsp; "
        "<b>Scope:</b> 4 cities, 173,726 cleaned delivered orders",
        S["subtitle"],
    ))
    story.append(callout_box(
        "<b>DECISION: KEEP NIGHT OWL RUNNING — END FREE DELIVERY IMMEDIATELY &amp; CONSOLIDATE HYDERABAD / GURUGRAM FROM 4 TO 2 NIGHT STORES.</b><br/>"
        "The CFO is right that nights <i>currently</i> burn cash (<b>-INR 6.32 Lakh</b> over 8 weeks, <b>-INR 21.52/order</b>). "
        "However, individual night orders are structurally healthy (<b>+INR 48.71 variable margin</b> before store fixed costs; <b>+INR 61.99</b> with the INR 25 fee). "
        "Executing both levers turns Night Owl from <b>-INR 6.32 Lakh</b> to an estimated <b>+INR 1.47 Lakh</b> per 8 weeks (<b>+INR 7.79 Lakh swing</b>).",
        BLUE_BG, BLUE, S, W,
    ))
    story.append(Spacer(1, 5))
    story.append(kpi_strip([
        ("NIGHT ORDERS (W9–W16)", "29,343", "16.89% of post-launch orders"),
        ("NIGHT CM / ORDER", "-INR 21.52", "Day CM: +INR 97.17 / order"),
        ("VAR. CM (INR 25 FEE)", "+INR 61.99", "Breakeven: ~46–48 orders/sn"),
        ("WEEK-8 FREE-DEL LIFT", "-0.03%", "p = 0.99 (novelty vanished)"),
        ("EST. 8-WK TURNAROUND", "+INR 1.47 L", "+INR 7.79 L swing vs. current"),
    ], W))
    story.append(Spacer(1, 4))

    story.append(Paragraph("Three Pieces of Evidence", S["h1"]))
    story.append(Paragraph(
        "<b>1. Losses come from store density, not bad unit economics.</b> "
        "Every night order earns <b>+INR 113.71</b> net revenue minus <b>INR 58.00</b> rider and <b>INR 7.00</b> packaging = <b>+INR 48.71 variable margin</b>. "
        "The <b>INR 2,300/store-night</b> fixed cost requires ~<b>47 orders/store-night</b> to break even. "
        "<b>Bengaluru</b> (45.0 orders/store-night, <b>-INR 1.77/order</b>) is already near breakeven, and <b>Mumbai</b> (40.1, -INR 9.41) is close. "
        "In contrast, <b>Hyderabad</b> (22.6, <b>-INR 52.14/order</b>) and <b>Gurugram</b> (23.4, <b>-INR 50.65/order</b>) run at half breakeven density — driving <b>84% (-INR 5.29 Lakh)</b> of total night losses.",
        S["body"],
    ))
    story.append(Paragraph(
        "<b>2. The free-delivery subsidy destroyed INR 2.63 Lakh for a temporary novelty spike.</b> "
        "The 50/50 randomized test (42,000 users; SRM p = 0.34) shows a pooled <b>+14.85%</b> lift in night orders/user (0.7467 vs 0.6501, p &lt; 10<sup>-9</sup>). "
        "<i>That pooled number is misleading:</i> weekly lift decayed sharply at <b>-4.26 pp/week</b> (R<super>2</super> = 0.81, p = 0.0022), "
        "falling from <b>+36.6%</b> in Launch Week 1 to <b>+7.5%</b> (p = 0.062) in Week 7 and <b>-0.03% (p = 0.994)</b> in Week 8. "
        "Conversion (+0.35 pp, p = 0.38) and AOV (+INR 0.99, p = 0.71) did not move — yet waiving the INR 25 fee cut variable margin by <b>-INR 12.48/assigned user</b> (p &lt; 10<sup>-47</sup>).",
        S["body"],
    ))
    story.append(Paragraph(
        "<b>3. Growth's 'habit &amp; halo' claim is unsupported by causal evidence.</b> "
        "While night repeat rate looks high (<b>85.72%</b>), free delivery did not create lasting incremental orders by Week 8. "
        "There is also <b>zero positive day halo</b>: a Difference-in-Differences comparison of night vs. non-night users (pre vs. post launch) yields <b>-0.053 day orders/user</b> (p = 0.089), "
        "and the exogenous A/B test shows <b>+0.033 day orders/user</b> (p = 0.275, not significant). Night orders are also 17% smaller (INR 475 vs INR 575 AOV) with 1.5x higher refund rate (2.72% vs 1.81%).",
        S["body"],
    ))

    story.append(Paragraph("Projected 8-Week Turnaround (Zero-Lift Steady State, INR 25 Fee for All Users)", S["h2"]))
    ta_data = [
        ["City", "Night Stores", "Est. Orders (8w)", "Var CM / Order", "Current CM (8w)", "Projected CM (8w)", "Swing vs. Current"],
        ["Bengaluru", "4 (keep)", "9,552", "INR 61.83", "-INR 17,816", "**+INR 75,430**", "+INR 93,246"],
        ["Mumbai", "4 (keep)", "8,220", "INR 61.93", "-INR 84,422", "**-INR 6,086**", "+INR 78,336"],
        ["Gurugram", "2 (from 4)", "4,727", "INR 61.08", "-INR 265,380", "**+INR 31,098**", "+INR 296,478"],
        ["Hyderabad", "2 (from 4)", "4,809", "INR 63.28", "-INR 263,896", "**+INR 46,729**", "+INR 310,625"],
        ["**TOTAL**", "**12 (from 16)**", "**27,308**", "**INR 62.03**", "**-INR 631,513**", "**+INR 147,171**", "**+INR 778,684**"],
    ]
    story.append(styled_table(ta_data, [2.4*cm, 2.3*cm, 2.4*cm, 2.3*cm, 2.8*cm, 2.9*cm, 2.9*cm], S, align_right=[2,3,4,5,6]))
    story.append(Paragraph("<i>Note: Control-group orders &amp; variable margin scaled to 100% of users reflects Week-8 zero-lift steady state. Closing 2 stores each in Hyderabad and Gurugram saves INR 5.15 Lakh per 8 weeks; even with a 10% demand loss from longer delivery radii, both cities remain within ~INR 32k of breakeven (-INR 6.9/order vs -INR 51+).</i>", S["small"]))

    story.append(Paragraph("Key Risks &amp; Mitigations", S["h1"]))
    risk_data = [
        ["Risk", "Impact", "Mitigation / Guardrail"],
        ["Longer delivery radius after consolidating Hyd/Gur stores", "Higher late deliveries (night SLA currently 80.3% on 15-min promise) &amp; potential churn.", "Pick 2 highest-density central hubs per city; monitor delivery time &amp; refund rate weekly; consider 18-min SLA during pilot."],
        ["Customer backlash from ending free delivery", "Short-term dip among frequent night buyers who anchored on INR 0 fee.", "Grandfather with 2-week notice or targeted 1x/month night coupon (INR 25 max) rather than blanket waiver."],
        ["Demand softens slightly (-7.4 orders/week trend)", "Lower density erodes store fixed-cost leverage over next 4 weeks.", "Track 4-week forecast band (W17–W20: ~3,281–3,436/wk). Re-evaluate Mumbai 4→3 stores if density stays &lt; 42/sn."],
        ["Refund accounting excludes COGS loss", "True margin is INR 2.84–12.92/order lower than gross-GMV formula.", "Fix night refund drivers (currently 2.72% vs 1.81% day) — especially wrong/missing items &amp; cold-chain handling."],
    ]
    story.append(styled_table(risk_data, [4.6*cm, 5.7*cm, 7.7*cm], S))

    story.append(Spacer(1, 5))
    story.append(callout_box(
        "<b>30-DAY ACTION PLAN:</b>  (1) End blanket free night delivery on Week 17 Day 1 (save ~INR 2.6 L / 8 wks).  "
        "(2) Pilot 4→2 store consolidation in Hyderabad &amp; Gurugram (save ~INR 5.2 L / 8 wks).  "
        "(3) Keep Bengaluru &amp; Mumbai open (test Mumbai 4→3 only if night density stalls below 40 orders/store-night).  "
        "(4) Audit night refund root causes to close the 0.91 pp gap vs. day.",
        AMBER_BG, AMBER, S, W,
    ))

    # =========================================================================
    # PAGE 2: DATA QUALITY AUDIT (M1) & UTC / REFUND TRAPS
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("SECTION 1  ·  DATA QUALITY AUDIT (M1)", S["kicker"]))
    story.append(Paragraph("Cleaning Summary: 340,249 Raw Rows to 316,981 Delivered Orders", S["title"]))
    story.append(Paragraph(
        "Every raw table was profiled prior to transformation. Raw files remain untouched in <i>data/raw/</i>; "
        "all fixes are reproducible via <i>src/clean_data.py</i>, exporting compact Parquet files and DuckDB database.",
        S["subtitle"],
    ))

    dq_rows = [["Issue", "Raw Rows", "Before Cleaning", "After Cleaning", "Fix Rule"]]
    for iss in audit["issues"]:
        dq_rows.append([
            f"**{iss['name']}**",
            f"{iss['raw_rows_affected']:,}",
            iss["before"],
            iss["after"],
            iss["exact_rule"],
        ])
    story.append(styled_table(dq_rows, [3.2*cm, 1.8*cm, 4.3*cm, 3.8*cm, 4.9*cm], S, align_right=[1]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Two Subtle Traps That Would Silently Corrupt Results", S["h2"]))
    ui = audit["utc_night_impact"]
    story.append(callout_box(
        f"<b>Trap 1 — Mixed UTC &amp; IST Timestamps (102,224 raw rows, 30.04%):</b> "
        f"All <i>legacy_pos</i> rows end in <i>Z</i> (UTC, 5h 30m behind IST). Without conversion, <b>{ui['total_misclassified']:,} delivered orders</b> "
        f"since launch switch between Day and Night (<b>{ui['missed_night_orders']:,}</b> missed night orders + <b>{ui['false_night_orders']:,}</b> false night orders), "
        f"under-reporting night volume as <b>{ui['naive_night_orders_since_launch']:,}</b> instead of <b>{ui['fixed_night_orders_since_launch']:,}</b>. "
        f"Additionally, <b>2,569 of the 3,702 duplicates</b> are cross-system or spelling-variant pairs missed by naive <i>drop_duplicates()</i>!",
        BLUE_BG, BLUE, S, W,
    ))
    story.append(Spacer(1, 6))
    story.append(callout_box(
        "<b>Trap 2 — Refund Timestamps Are Always +6 Hours After the Order:</b> "
        "Refund rows use a <i>-R</i> suffix on <i>order_id</i> (e.g., <i>O0306630-R</i> → <i>O0306630</i>) and carry a timestamp <b>exactly 21,600 seconds (+6h)</b> "
        "after the delivered order. Classifying refunds by their own timestamp instead of linking via base <i>order_id</i> "
        "would misclassify <b>4,303 refunds</b> — turning <b>all 1,357 night refunds</b> into fake day refunds and making 2,946 evening day refunds appear nocturnal!",
        AMBER_BG, AMBER, S, W,
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Exact Row Reconciliation Funnel", S["h2"]))
    fc = audit["final_counts"]
    rec_rows = [
        ["Pipeline Stage", "Row Count", "Change", "Notes"],
        ["Raw <i>orders.csv</i>", f"{fc['raw_rows']:,}", "—", "16 weeks (3 Aug – 22 Nov 2026)"],
        ["After deduplicating on <i>order_id</i>", f"{fc['after_dedup']:,}", "-3,702", "1,133 exact + 2,569 cross-system/variant (3,477 del, 123 ref, 102 can)"],
        ["After removing <i>is_test=True</i>", f"{fc['after_test_removal']:,}", "-900", "All belong to <i>C_TEST_QA</i> (917 raw incl. 17 dupes)"],
        ["Separate REFUNDED (<i>-R</i> rows)", f"{fc['orders_delivered'] + fc['orders_cancelled']:,}", f"-{fc['refunds_clean']:,}", "100% matched to delivered orders; joined as <i>refund_gmv</i>"],
        ["Exclude CANCELLED orders", f"**{fc['orders_delivered']:,}**", f"-{fc['orders_cancelled']:,}", "Final clean delivered orders (143,255 pre + 173,726 post-launch)"],
    ]
    story.append(styled_table(rec_rows, [4.6*cm, 2.5*cm, 2.1*cm, 8.8*cm], S, align_right=[1, 2]))

    # =========================================================================
    # PAGE 3: THE 12 BUSINESS QUESTIONS ANSWER TABLE (M3)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("SECTION 2  ·  THE 12 BUSINESS QUESTIONS (M3)", S["kicker"]))
    story.append(Paragraph("Verified Answer Table (DuckDB SQL Queries in sql/12_questions.sql)", S["title"]))

    q_summary = [
        ["#", "Question", "Verified Answer", "Key SQL Logic"],
        ["Q1", "Delivered orders after cleaning (all 16 wks)", "**316,981**", "<i>COUNT(*) FROM orders_delivered</i>"],
        ["Q2", "Net GMV by city since launch (ranked)", "**1. Bengaluru:** INR 32,123,771.74<br/>**2. Mumbai:** INR 29,164,027.49<br/>**3. Gurugram:** INR 17,017,372.66<br/>**4. Hyderabad:** INR 16,815,852.52", "<i>SUM(gmv - refund_gmv) GROUP BY city</i>"],
        ["Q3", "Share of orders since launch that are night", "**16.89%** (29,343 / 173,726)", "<i>AVG(is_night) WHERE since_launch</i>"],
        ["Q4", "Average order value (GMV) night vs day", "**Night:** INR 475.08 &nbsp;|&nbsp; **Day:** INR 575.30", "<i>AVG(gmv) GROUP BY day_or_night</i>"],
        ["Q5", "On-time % (within promised min) night vs day", "**Night:** 80.31% (12.51/15m)<br/>**Day:** 66.58% (9.12/10m)", "<i>AVG(delivered_min &lt;= promised_min)</i>"],
        ["Q6", "Contribution margin / order (incl. 0-order store-nights)", "**Night:** -INR 21.52 (-INR 631,513)<br/>**Day:** +INR 97.17 (+INR 14,030,314)", "<i>CROSS JOIN</i> 16 stores x 56 nights x INR 2,300"],
        ["Q7", "Most negative city CM per night order", "**Hyderabad:** -INR 52.14 / order<br/>(Gur -50.65, Mum -9.41, Blr -1.77)", "City store cost / city night orders"],
        ["Q8", "Night repeat rate (2+ night orders)", "**85.72%** (7,687 / 8,968 buyers)", "Customer-level night order count &gt;= 2"],
        ["Q9", "Refund rate (refunded GMV / GMV)", "**Night:** 2.72% &nbsp;|&nbsp; **Day:** 1.81%", "<i>SUM(refund_gmv) / SUM(gmv)</i> (-R linked)"],
        ["Q10", "Duplicate order rows removed", "**3,702** (340,249 − 336,547)", "<i>COUNT(*) - COUNT(DISTINCT order_id)</i>"],
        ["Q11", "Raw rows stamped in UTC", "**102,224** (30.04% of raw)", "<i>SUM(is_utc) FROM raw_orders</i>"],
        ["Q12", "Experiment: night orders/user &amp; % lift", "**Free del:** 0.7467 (15,754 / 21,098)<br/>**Control:** 0.6501 (13,589 / 20,902)<br/>**Lift:** **+14.85%**", "LEFT JOIN orders to <i>experiment_assignment</i>"],
    ]
    story.append(styled_table(q_summary, [0.8*cm, 5.2*cm, 6.2*cm, 5.8*cm], S))
    story.append(Paragraph("<i>Every full standalone SQL query is available in <b>sql/12_questions.sql</b>, in <b>outputs/q12_answers.md</b>, and interactively inside Tab 4 of the live Streamlit dashboard.</i>", S["small"]))

    # =========================================================================
    # PAGE 4: UNIT ECONOMICS DEEP DIVE (M2)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("SECTION 3  ·  UNIT ECONOMICS DEEP DIVE (M2)", S["kicker"]))
    story.append(Paragraph("Are Night Orders Margin-Positive? Waterfall, Hour Bands &amp; Store Density", S["title"]))

    if (CHARTS / "night_waterfall.png").exists():
        story.append(Image(str(CHARTS / "night_waterfall.png"), width=16.5*cm, height=8.8*cm))
        story.append(Spacer(1, 6))

    story.append(Paragraph("Contribution Margin by Hour Band (Since Launch, W9–W16)", S["h2"]))
    hb_rows = [["Hour Band", "Orders", "GMV/Ord", "Net Rev", "Rider", "Pkg", "Store Cost", "CM/Ord", "Total CM (INR)"]]
    for r in analysis["m2_unit_economics"]["by_hour_band"]:
        hb_rows.append([
            f"**{r['hour_band']}**", f"{r['orders']:,}", f"INR {r['gmv_per_order']:.1f}",
            f"INR {r['net_rev_per_order']:.1f}", f"INR {r['rider_cost_per_order']:.0f}",
            f"INR {r['packaging_per_order']:.0f}", f"INR {r['store_cost_per_order']:.2f}",
            f"**INR {r['cm_per_order']:.2f}**", f"{r['total_cm_inr']:,.0f}",
        ])
    story.append(styled_table(hb_rows, [2.8*cm, 1.6*cm, 1.7*cm, 1.7*cm, 1.4*cm, 1.2*cm, 2.0*cm, 2.2*cm, 3.4*cm], S, align_right=[1,2,3,4,5,6,7,8]))
    story.append(Spacer(1, 6))

    if (CHARTS / "city_night_economics.png").exists():
        story.append(Image(str(CHARTS / "city_night_economics.png"), width=17.4*cm, height=7.4*cm))
        story.append(Spacer(1, 4))

    story.append(Paragraph("Refund-Adjusted Sensitivity Check (Night vs. Day)", S["h2"]))
    ne = analysis["m2_unit_economics"]["day_vs_night"]["Night"]
    de = analysis["m2_unit_economics"]["day_vs_night"]["Day"]
    sens_rows = [
        ["Margin Definition", "Night CM / Order", "Day CM / Order", "Note"],
        ["**Base (cost_sheet.json formula)**", f"INR {ne['cm_per_order']:.2f}", f"INR {de['cm_per_order']:.2f}", "22% of (GMV − discount) + fee − rider − pkg − store"],
        ["Less 22% goods margin on refunds", f"INR {ne['cm_after_refund_margin_hit']:.2f}", f"INR {de['cm_after_refund_margin_hit']:.2f}", "Assumes refunded goods lose their gross margin"],
        ["Less 100% write-off of refunded GMV", f"INR {ne['cm_after_full_refund_hit']:.2f}", f"INR {de['cm_after_full_refund_hit']:.2f}", "Worst-case perishable/spoiled goods write-off"],
    ]
    story.append(styled_table(sens_rows, [5.4*cm, 2.8*cm, 2.8*cm, 7.0*cm], S, align_right=[1,2]))

    # =========================================================================
    # PAGE 5: EXPERIMENT READOUT (M4)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("SECTION 4  ·  FREE-DELIVERY EXPERIMENT READOUT (M4)", S["kicker"]))
    story.append(Paragraph("Randomization Check, Causal Effects &amp; Novelty Decay", S["title"]))

    srm = analysis["m4_experiment"]["srm"]
    bal = analysis["m4_experiment"]["balance"]
    story.append(callout_box(
        f"<b>Randomization &amp; Balance Audit:</b> "
        f"<b>SRM PASSED</b> — {srm['free_delivery_users']:,} free_delivery ({srm['treatment_share_pct']:.2f}%) vs. {srm['control_users']:,} control "
        f"(χ² = {srm['chi2']}, <b>p = {srm['p_value']}</b>). "
        f"City split (p = {bal['city_p_value']:.3f}), pre-launch orders/user (T=3.408 vs C=3.414, <b>p = {bal['pre_launch_orders_per_user']['p_value']:.3f}</b>), "
        f"and pre-launch GMV/user (T=INR 1,962 vs C=INR 1,973, <b>p = {bal['pre_launch_gmv_per_user']['p_value']:.3f}</b>) are balanced. "
        f"Signup date differs by only <b>2.95 days</b> (p = 0.0088 due to large N=42,000; practically negligible).",
        BLUE_BG, BLUE, S, W,
    ))
    story.append(Spacer(1, 6))

    exp_rows = [["Outcome Metric", "Free Delivery", "Control", "Diff", "95% CI", "Lift %", "p-value"]]
    labels = [
        ("night_conversion", "Night Conversion (1+ order)"),
        ("night_repeat_among_all_assigned", "Night Repeat (2+ ord, all users)"),
        ("night_repeat_among_night_buyers", "Night Repeat (2+ ord, buyers)"),
        ("night_orders_per_user", "Night Orders / Assigned User"),
        ("night_orders_per_buyer", "Night Orders / Night Buyer"),
        ("night_aov_per_order", "Night AOV (INR / order)"),
        ("night_cm_var_per_order", "Night Var Margin / Order (INR)"),
        ("night_cm_var_per_user", "Night Var Margin / User (INR)"),
        ("day_orders_per_user", "Day Orders / User (Spillover)"),
        ("total_cm_per_user", "Total CM / User (Night+Day, INR)"),
    ]
    for k, lbl in labels:
        v = analysis["m4_experiment"]["metrics"][k]
        if "treatment_rate" in v:
            exp_rows.append([
                f"**{lbl}**", f"{v['treatment_rate']*100:.2f}%", f"{v['control_rate']*100:.2f}%",
                f"{v['diff_pp']:+.2f} pp", f"[{v['ci_low_pp']:+.2f}, {v['ci_high_pp']:+.2f}]",
                f"{v['rel_lift_pct']:+.2f}%", f"{v['p_value']:.3g}",
            ])
        else:
            exp_rows.append([
                f"**{lbl}**", f"{v['treatment_mean']:.3f}", f"{v['control_mean']:.3f}",
                f"{v['diff']:+.3f}", f"[{v['ci_low']:+.3f}, {v['ci_high']:+.3f}]",
                f"{v['rel_lift_pct']:+.2f}%", f"{v['p_value']:.3g}",
            ])
    story.append(styled_table(exp_rows, [4.6*cm, 2.2*cm, 2.0*cm, 2.1*cm, 3.0*cm, 2.0*cm, 2.1*cm], S, align_right=[1,2,3,4,5,6]))
    story.append(Spacer(1, 6))

    if (CHARTS / "experiment_novelty.png").exists():
        story.append(Image(str(CHARTS / "experiment_novelty.png"), width=16.8*cm, height=8.2*cm))
        story.append(Spacer(1, 4))

    nt = analysis["m4_experiment"]["novelty_trend"]
    story.append(Paragraph(
        f"<b>Why the Experiment Could Still Mislead (Walkthrough Key Point):</b> "
        f"(1) <b>Novelty decay:</b> Pooled +14.85% lift mixes Week 1's +36.6% surge with Week 8's <b>-0.03% (p = 0.994)</b>; linear trend = <b>{nt['slope_pp_per_week']:.2f} pp/week</b> (R<super>2</super> = {nt['r_squared']}, p = {nt['p_value']}). "
        f"(2) <b>Rider capacity / interference (SUTVA):</b> Both groups share the same 16 dark stores and riders, so extra Week-1 demand from free delivery could marginally slow or crowd out control orders. "
        f"(3) <b>Short 8-week horizon:</b> Cannot rule out very slow multi-quarter retention — though Week 8 convergence makes that unlikely for a pure fee waiver.",
        S["body"],
    ))

    story.append(Paragraph("Heterogeneous Experiment Effects by City", S["h2"]))
    ce_rows = [["City", "T Users", "C Users", "T Orders/User", "C Orders/User", "Lift %", "p-value", "Inc. Var CM/User"]]
    for r in analysis["m4_experiment"]["by_city"]:
        ce_rows.append([
            f"**{r['city']}**", f"{r['t_users']:,}", f"{r['c_users']:,}",
            f"{r['t_opu']:.4f}", f"{r['c_opu']:.4f}", f"{r['lift_pct']:+.2f}%",
            f"{r['p_value']:.4f}", f"INR {r['inc_var_cm_per_user']:+.2f}",
        ])
    story.append(styled_table(ce_rows, [2.6*cm, 1.8*cm, 1.8*cm, 2.3*cm, 2.3*cm, 2.0*cm, 2.0*cm, 3.2*cm], S, align_right=[1,2,3,4,5,6,7]))

    # =========================================================================
    # PAGE 6: BONUS (HALO + FORECAST) & AI JUDGMENT (M7)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("SECTION 5  ·  BONUS ANALYSES (+30 PTS)", S["kicker"]))
    story.append(Paragraph("Day Halo Effect &amp; 4-Week Night Demand Forecast", S["title"]))

    halo = analysis["bonus_halo"]
    story.append(Paragraph(
        f"<b>Bonus 1 — Do Night Users Order More During the Day?</b> "
        f"Using <b>Difference-in-Differences (DiD)</b> comparing W1–W8 (pre-launch) vs. W9–W16 (post-launch): "
        f"night buyers shifted from <b>{halo['night_users_pre_day_mean']:.3f} → {halo['night_users_post_day_mean']:.3f}</b> day orders/user, "
        f"while non-night users shifted from <b>{halo['non_night_pre_day_mean']:.3f} → {halo['non_night_post_day_mean']:.3f}</b>. "
        f"<b>Net DiD = {halo['did_delta_day_orders']['diff']:+.3f} day orders/user (p = {halo['did_delta_day_orders']['p_value']:.3f})</b> — "
        f"confirming <b>no positive day halo effect</b> (consistent with the exogenous A/B test result of +0.033, p = 0.275).",
        S["body"],
    ))

    if (CHARTS / "night_forecast.png").exists():
        story.append(Image(str(CHARTS / "night_forecast.png"), width=17.0*cm, height=7.9*cm))
        story.append(Spacer(1, 4))

    fcm = analysis["bonus_forecast"]
    fc_rows = [["Forecast Week", "Projected Night Orders", "95% Lower", "95% Upper", "Avg Orders / Store-Night (16 stores)"]]
    for r in fcm["weekly_forecast"]:
        fc_rows.append([
            f"**{r['week_label']}**", f"{r['forecast_orders']:,.1f}",
            f"{r['lower_95']:,.1f}", f"{r['upper_95']:,.1f}", f"{r['orders_per_store_night_avg']:.2f}",
        ])
    story.append(styled_table(fc_rows, [3.3*cm, 3.8*cm, 2.8*cm, 2.8*cm, 5.3*cm], S, align_right=[1,2,3,4]))
    story.append(Paragraph(f"<i>Model: {fcm['model']}. Slope = {fcm['weekly_trend_slope']:+.1f} orders/week, residual SD = {fcm['residual_sd']:.1f} orders/day.</i>", S["small"]))

    story.append(Spacer(1, 8))
    story.append(Paragraph("SECTION 6  ·  AI JUDGMENT (M7)", S["kicker"]))
    story.append(Paragraph("Where AI Helped, How We Verified It &amp; Where It Was Wrong", S["h1"]))
    ai_rows = [
        ["Dimension", "Specific, Honest Evidence From This Project"],
        ["**Where AI Helped**", "Accelerated raw data profiling (<i>profile_data.py</i>, <i>profile_deep.py</i>), wrote clean DuckDB SQL with explicit <i>CROSS JOIN</i> store-night calendars for zero-order nights, computed Welch t-tests, confidence intervals &amp; novelty regression, built the 7-tab Streamlit dashboard with in-memory DuckDB chat, and generated this PDF report."],
        ["**How We Checked AI's Work**", "(1) Automated assertions in <i>clean_data.py</i> (0 unmatched refunds, 0 negative GMV in delivered orders, 0 duplicate <i>order_id</i>s, 0 test rows, exact allocation check 16×56×INR 2,300 = INR 20,60,800).<br/>(2) Cross-checked raw duplicate pairs manually (<i>O0000129</i>: app IST vs legacy_pos UTC+05:30).<br/>(3) Smoke-tested the Streamlit dashboard via <i>AppTest</i> (0 exceptions).<br/>(4) Audited every covariate balance check &amp; weekly novelty slice instead of trusting the pooled +14.85% lift."],
        ["**One Specific Place AI Was Wrong (Caught &amp; Fixed)**", "In the <b>first pass of <i>src/profile_data.py</i></b>, AI assumed refund rows shared the exact <i>order_id</i> of delivered orders and joined on <i>order_id = order_id</i> — returning <b>0 / 10,128 matched refunds</b> and <i>nan</i> refund ratios. Inspecting raw sample rows exposed that refunds append a <b><i>-R</i> suffix</b> (<i>O0306630-R</i> → <i>O0306630</i>). Stripping <i>-R</i> matched <b>100.0% (10,005/10,005)</b> and uncovered a second critical trap: refund timestamps are always <b>+6 hours after the order</b>, which would have misclassified <b>4,303 refunds (including all 1,357 night refunds)</b> if joined incorrectly. <i>Lesson: never trust an AI join that produces unexpected zeros — always inspect raw rows first.</i>"],
        ["**Additional Small Fixes Caught**", "Replaced <i>df.to_markdown()</i> (failed due to missing optional <i>tabulate</i> package) with a zero-dependency helper; replaced deprecated Streamlit <i>use_container_width=True</i> with <i>width='stretch'</i> after running <i>AppTest</i>."],
    ]
    story.append(styled_table(ai_rows, [4.2*cm, 13.8*cm], S))

    story.append(Spacer(1, 8))
    story.append(Paragraph("Bonus 3 — 'Ask the Data' Chat &amp; Interactive Dashboard", S["h2"]))
    story.append(Paragraph(
        "The live Streamlit dashboard includes Tab 7 (<b>Ask the Data</b>), powered by an in-memory DuckDB SQL engine. "
        "Stakeholders can ask plain-English questions (e.g., <i>'Which city has the worst night margin?'</i>, <i>'Show experiment lift by week'</i>, <i>'Refund rate by city'</i>) "
        "or execute custom read-only <i>SELECT</i> queries with instant SQL transparency and result tables — zero paid API key required.",
        S["body"],
    ))

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    print(f"Generated {PDF_PATH} ({PDF_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build()
