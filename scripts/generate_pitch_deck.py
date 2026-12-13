#!/usr/bin/env python3
"""Generate docs/TAX-02_Pitch_Deck.pptx (10 slides, 16:9) with python-pptx.

Edit the CONTENT constants below and re-run:
    pip install python-pptx
    python scripts/generate_pitch_deck.py
All impact figures on slide 8 are ILLUSTRATIVE ASSUMPTIONS for a pilot, not official statistics.
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

OUT = Path(__file__).resolve().parent.parent / "docs" / "TAX-02_Pitch_Deck.pptx"

NAVY = RGBColor(0x0B, 0x25, 0x45)
NAVY2 = RGBColor(0x13, 0x31, 0x5C)
TEAL = RGBColor(0x0F, 0x9D, 0x8A)
TEAL_LIGHT = RGBColor(0xD7, 0xF2, 0xEE)
GOLD = RGBColor(0xC9, 0xA2, 0x27)
INK = RGBColor(0x1B, 0x26, 0x33)
MUTED = RGBColor(0x5B, 0x6B, 0x7C)
LINE = RGBColor(0xD5, 0xDE, 0xE8)
BG = RGBColor(0xF5, 0xF8, 0xFB)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"
AR_FONT = "Arial"

W, H = Inches(13.333), Inches(7.5)
MX = 0.6  # side margin (in)
REPO = "github.com/Mohamed-Ibrahim183/tax-02"
TEST_SUMMARY = "52 automated tests incl. Playwright browser UI"


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.08
    return s


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         font=FONT, rtl=False, spacing=4):
    """runs: str | list[str] (one paragraph each) | list[list[(text, {opts})]]"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.RIGHT if rtl else align
        p.space_after = Pt(spacing)
        if rtl:
            p._pPr.set("rtl", "1") if p._pPr is not None else p._p.get_or_add_pPr().set("rtl", "1")
        items = [(para, {})] if isinstance(para, str) else para
        for t, o in items:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.color.rgb = o.get("color", color)
    return tb


def bullets(slide, x, y, w, h, items, size=15, color=INK, marker="▪", marker_color=TEAL, spacing=7):
    paras = [[(marker + "  ", {"color": marker_color, "bold": True}), (it, {})] for it in items]
    return text(slide, x, y, w, h, paras, size=size, color=color, spacing=spacing)


def header(slide, n, kicker, title):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    rect(slide, 0, 0, 13.333, 0.12, NAVY)
    rect(slide, 0, 0.12, 13.333, 0.04, TEAL)
    text(slide, MX, 0.36, 9, 0.3, kicker.upper(), size=12, color=TEAL, bold=True)
    text(slide, MX, 0.7, 12.1, 0.95, title, size=27, color=NAVY, bold=True)
    text(slide, MX, 7.02, 8, 0.3, "TAX-02 · AI for Public Finance Hackathon 2026 · ITIDA × Ministry of Finance", size=10, color=MUTED)
    text(slide, 11.9, 7.02, 0.85, 0.3, "%02d / 10" % n, size=10, color=MUTED, align=PP_ALIGN.RIGHT)


def card(slide, x, y, w, h, title, body, accent=TEAL, title_size=16, body_size=13, fill=WHITE):
    rect(slide, x, y, w, h, fill, line=LINE)
    rect(slide, x, y, 0.07, h, accent)
    text(slide, x + 0.22, y + 0.14, w - 0.35, 0.45, title, size=title_size, color=NAVY, bold=True)
    if isinstance(body, list):
        bullets(slide, x + 0.22, y + 0.6, w - 0.35, h - 0.7, body, size=body_size, spacing=4)
    else:
        text(slide, x + 0.22, y + 0.6, w - 0.35, h - 0.7, body, size=body_size, color=INK)


def table(slide, x, y, w, rows, col_w, size=12, row_h=0.42, head_fill=NAVY):
    shp = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows)))
    tbl = shp.table
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = head_fill if i == 0 else (WHITE if i % 2 else BG)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = ""
            r = p.add_run()
            r.text = val
            r.font.name = FONT
            r.font.size = Pt(size)
            r.font.bold = i == 0 or j == 0
            r.font.color.rgb = WHITE if i == 0 else (NAVY if j == 0 else INK)
    return shp


def arrow(slide, x, y, w=0.38, h=0.32, color=TEAL):
    s = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = color
    s.line.fill.background()
    return s


# ----------------------------------------------------------------------------- slides
def s01_title(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = NAVY
    rect(s, 0, 0, 0.35, 7.5, TEAL)
    rect(s, 0.35, 0, 0.08, 7.5, GOLD)
    text(s, 1.1, 1.0, 11, 0.4, "ITIDA IMPACT HACKATHON 2026 · AI FOR PUBLIC FINANCE · TRACK TAX-02", size=14, color=GOLD, bold=True)
    text(s, 1.1, 1.65, 11.2, 1.7, "A grounded bilingual AI assistant that helps taxpayers use Egypt's tax facilitations",
         size=38, color=WHITE, bold=True)
    text(s, 1.1, 3.55, 11.2, 0.7, "مساعد ذكي ثنائي اللغة للتيسيرات الضريبية — للممولين والمستثمرين وموظفي مصلحة الضرائب",
         size=22, color=TEAL_LIGHT, font=AR_FONT, rtl=True)
    rect(s, 1.1, 4.55, 5.2, 0.03, TEAL)
    text(s, 1.1, 4.75, 11, 1.1, ["Egyptian colloquial Arabic + English · text, voice and scanned documents",
                                 "Every answer cited, dated and privacy-safe (Law No. 151 of 2020)"], size=16, color=WHITE)
    text(s, 1.1, 6.35, 11, 0.4, "Working MVP: " + REPO, size=13, color=GOLD)


def s02_problem(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 2, "Problem & current bottlenecks", "Facilitations exist, yet taxpayers miss them and staff repeat the same answers")
    card(s, MX, 1.85, 5.95, 3.55, "Taxpayers & investors", [
        "Many laws, decrees and guides that change often",
        "Hard to tell which package applies and its exact conditions",
        "Time-bound windows are missed (e.g. settlement deadlines)",
        "Answers depend on call-center / office hours and visits"], accent=GOLD)
    card(s, MX + 6.25, 1.85, 5.95, 3.55, "ETA Investor Services staff", [
        "The same eligibility questions all day, by phone and in person",
        "Searching scattered PDFs during live interviews",
        "Inconsistent wording across channels and officers",
        "No visibility into what confuses taxpayers most"], accent=TEAL)
    rect(s, MX, 5.65, 12.2, 1.05, WHITE, line=LINE)
    text(s, MX + 0.25, 5.75, 11.8, 0.9, [[("Result: ", {"bold": True, "color": NAVY}),
         ("slow responses, missed deadlines and operational pressure on ETA, the exact gaps named in the TAX-02 track brief.", {})]],
         size=15, anchor=MSO_ANCHOR.MIDDLE)


def s03_solution(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 3, "Solution overview", "One grounded knowledge base, two tracks: a 24/7 public assistant and a staff copilot")
    card(s, MX, 1.95, 3.9, 3.7, "External track (24/7)", [
        "Chat for taxpayers and investors on web and mobile",
        "Understands Egyptian colloquial Arabic and English",
        "Text, voice clip, PDF / scanned page / photo",
        "Replies in simplified MSA or English"], accent=GOLD, body_size=14)
    rect(s, 4.85, 2.25, 3.63, 3.1, NAVY)
    text(s, 5.0, 2.4, 3.33, 0.5, "Shared core", size=18, color=GOLD, bold=True, align=PP_ALIGN.CENTER)
    text(s, 5.0, 2.95, 3.33, 2.3, ["Official ETA documents + curated facilitation entries",
                                  "Hybrid vector + BM25 retrieval", "Citation, date & expiry checks",
                                  "PII guard before anything is stored"], size=13, color=WHITE, align=PP_ALIGN.CENTER, spacing=8)
    arrow(s, 4.47, 3.65, 0.34)
    s2 = arrow(s, 8.52, 3.65, 0.34)
    s2.rotation = 180
    card(s, 8.93, 1.95, 3.8, 3.7, "Internal track (ETA staff)", [
        "Decree summary with reference and dates",
        "Eligibility & scope bullets",
        "Suggested reply script + one-click copy",
        "Same sources as the public answer"], accent=TEAL, body_size=14)


def s04_capabilities(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 4, "Key capabilities & guardrails", "Answers are only as strong as their sources, so every reply carries its evidence")
    items = [
        ("Source citation + effective date", "Reference and link to the official PDF on every answer."),
        ("Expiry alerts", "Warns when a facilitation window has closed or ends within 30 days."),
        ("Law 151/2020 PII guard", "Masks 14-digit National IDs and 9-digit tax numbers before storage or AI."),
        ("3 follow-up questions", "Context-aware next questions after every answer."),
        ("Human escalation", "Apology + clarifying question + handoff summary ticket for an officer."),
        ("Advisory disclaimer", "States clearly that the answer is guidance, not a binding tax ruling."),
    ]
    cw, ch, gx, gy = 3.9, 1.9, 0.25, 0.3
    for i, (t, b) in enumerate(items):
        col, row = i % 3, i // 3
        card(s, MX + col * (cw + gx), 1.9 + row * (ch + gy), cw, ch, t, b, accent=GOLD if i in (2, 4) else TEAL,
             title_size=16, body_size=14)


def s05_architecture(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 5, "System architecture", "Every input is masked, normalized and grounded before an answer is composed")
    steps = [("Multi-modal input", "Text · voice (Whisper) · PDF / scan / photo (Tesseract OCR ara+eng)"),
             ("PII guard", "Masks IDs (Law 151/2020) before logs, analytics or any model"),
             ("Hybrid retrieval", "Dense vectors (multilingual embeddings) + BM25 + phrase bonus"),
             ("Grounded answer", "Citations, dates, expiry check, disclaimer, 3 follow-ups"),
             ("Channels", "Web/mobile UI · embed widget · staff copilot · CRM handoff")]
    bw, gap = 2.15, 0.36
    for i, (t, b) in enumerate(steps):
        x = MX + i * (bw + gap)
        rect(s, x, 1.95, bw, 2.0, NAVY if i == 2 else WHITE, line=None if i == 2 else LINE)
        text(s, x + 0.12, 2.05, bw - 0.24, 0.6, t, size=15, bold=True, color=GOLD if i == 2 else NAVY)
        text(s, x + 0.12, 2.68, bw - 0.24, 1.55, b, size=12, color=WHITE if i == 2 else INK)
        if i < len(steps) - 1:
            arrow(s, x + bw + 0.02, 2.8, 0.32, 0.3)
    rect(s, MX, 4.3, 12.2, 1.85, WHITE, line=LINE)
    text(s, MX + 0.25, 4.42, 5, 0.4, "Knowledge & data layer", size=15, bold=True, color=TEAL)
    bullets(s, MX + 0.25, 4.85, 5.9, 1.25, ["16 official ETA PDFs ingested (text layer + OCR)",
                                          "Curated facilitation entries with dates & follow-ups",
                                          "Passage embeddings stored per chunk (SQLite → pgvector)"], size=13, spacing=3)
    bullets(s, MX + 6.3, 4.85, 5.7, 1.25, ["Zero-rebuild admin hot-add → embedded instantly",
                                         "FAQ analytics: topics, language, mode, escalations",
                                         "Runs offline / on-prem: sovereign deployment ready"], size=13, spacing=3)


def s06_data(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 6, "Data model & zero-rebuild updates", "A new decree becomes searchable in seconds, with no redeploy and no retraining")
    rows = [["Entity", "Key fields"],
            ["FacilitationPackage", "titles AR/EN, category, summary, details, keywords, source (curated / official / custom)"],
            ["LegalCitation", "reference AR/EN, official URL, effective date, expiry date"],
            ["DocumentChunk", "passage text, language, embedding vector + model"],
            ["ChatSession / ChatTurn", "masked content only, matched entries, escalation flag"],
            ["EscalationTicket", "reason, handoff summary (no personal data), CRM reference"],
            ["FaqAnalyticsEvent", "topic, language, mode, escalated, expired-deadline hit"]]
    table(s, MX, 1.9, 7.6, rows, [2.35, 5.25], size=12, row_h=0.62)
    x0 = 8.55
    text(s, x0, 1.9, 4.2, 0.4, "Hot-add flow (Admin Console)", size=15, bold=True, color=TEAL)
    flow = ["Officer adds a decree (or ingests a PDF via CLI)", "Split into passages", "Passages embedded + indexed",
            "Answerable immediately in chat"]
    for i, t in enumerate(flow):
        y = 2.45 + i * 1.08
        rect(s, x0, y, 4.2, 0.78, NAVY if i == 3 else WHITE, line=None if i == 3 else LINE)
        text(s, x0 + 0.15, y, 3.9, 0.78, "%d. %s" % (i + 1, t), size=14, color=WHITE if i == 3 else INK, anchor=MSO_ANCHOR.MIDDLE,
             bold=i == 3)


def s07_demo(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 7, "Live 4-minute judging demo", "Six moments show grounding, guardrails and operations end to end")
    steps = [("0:00", "Hook", "Taxpayers miss time-bound facilitations; staff answer the same questions."),
             ("0:30", "Colloquial Arabic", "Voice or text question → simplified MSA answer, citation, date, 3 follow-ups."),
             ("1:15", "Guardrails", "Expired-window warning; a typed National ID is masked with the Law 151 notice."),
             ("1:50", "English + scan", "Upload a scanned PDF → OCR → grounded English answer for an investor."),
             ("2:30", "Staff copilot", "Internal mode script; an off-topic question escalates with a summary."),
             ("3:05", "Zero rebuild", "Add a decree live, ask about it, close on the FAQ analytics dashboard.")]
    rect(s, MX + 0.55, 2.2, 0.05, 4.55, TEAL)
    for i, (tm, t, b) in enumerate(steps):
        y = 1.95 + i * 0.8
        rect(s, MX, y + 0.1, 1.15, 0.5, NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(s, MX, y + 0.1, 1.15, 0.5, tm, size=14, color=GOLD, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        text(s, MX + 1.45, y + 0.1, 2.6, 0.5, t, size=16, color=NAVY, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, MX + 4.1, y + 0.1, 8.1, 0.55, b, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)


def s08_impact(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 8, "Expected impact (illustrative projections)", "Value is measured in the pilot, so every figure below is a stated assumption")
    rows = [["Indicator", "Illustrative pilot assumption", "How the pilot measures it"],
            ["Repetitive inquiries answered automatically", "30–50% of facilitation questions", "Answered without escalation (analytics)"],
            ["Staff time per investor interview", "-20–30% search time", "Timed sessions with vs. without copilot"],
            ["Missed facilitation windows", "Fewer late applications", "Expiry-alert hits vs. late requests"],
            ["Answer consistency", "One cited source per answer", "Audit sample of answers vs. official text"],
            ["Insight for policy", "Top-confusion topics monthly", "FAQ dashboard by topic and channel"]]
    table(s, MX, 1.9, 12.2, rows, [3.9, 3.6, 4.7], size=13, row_h=0.62)
    rect(s, MX, 5.95, 12.2, 0.8, WHITE, line=GOLD)
    text(s, MX + 0.2, 5.95, 11.8, 0.8, "These are planning assumptions for a Ministry of Finance / ETA pilot, NOT measured results or "
         "official statistics. Baselines will be agreed with ETA before the pilot starts.", size=13, color=INK, anchor=MSO_ANCHOR.MIDDLE)


def s09_roadmap(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, 9, "Implementation roadmap", "From a working MVP to a sovereign Ministry of Finance pilot in three steps")
    phases = [("Now · Hackathon MVP", ["Bilingual chat, staff copilot, admin console", "Hybrid vector + BM25 RAG, OCR, Whisper ASR",
                                       "16 official ETA PDFs indexed", TEST_SUMMARY], GOLD),
              ("Stages 2–4 · Hardening", ["Ingest the Stage-2 Technical Support Guide", "Legal review of answers + red-teaming",
                                          "Larger Whisper / embedding models, pgvector", "Live presentation & evaluation"], TEAL),
              ("Pilot · MoF / ETA", ["On-prem / sovereign cloud deployment", "SSO for staff, audit logs, CRM / call-center API",
                                     "Website + contact-center integration", "KPI baseline and monthly reports"], NAVY2)]
    pw, gap = 3.9, 0.25
    for i, (t, items, col) in enumerate(phases):
        x = MX + i * (pw + gap)
        rect(s, x, 1.95, pw, 0.7, col)
        text(s, x + 0.2, 1.95, pw - 0.3, 0.7, t, size=16, color=WHITE, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        rect(s, x, 2.65, pw, 3.9, WHITE, line=LINE)
        bullets(s, x + 0.2, 2.85, pw - 0.35, 3.6, items, size=14, spacing=10)
        if i < 2:
            arrow(s, x + pw - 0.05, 2.12, 0.33, 0.34, GOLD)


def s10_close(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = NAVY
    rect(s, 0, 0, 0.35, 7.5, TEAL)
    rect(s, 0.35, 0, 0.08, 7.5, GOLD)
    text(s, 1.1, 0.9, 11, 0.4, "TEAM & NEXT STEPS", size=14, color=GOLD, bold=True)
    text(s, 1.1, 1.4, 11.2, 1.0, "Ready to demo today, and built to be piloted with ETA tomorrow", size=34, color=WHITE, bold=True)
    text(s, 1.1, 2.75, 5.4, 0.4, "Team (3–5 members)", size=17, color=TEAL_LIGHT, bold=True)
    bullets(s, 1.1, 3.2, 5.4, 2.6, ["Team lead: Mohamed Soltan: AI & backend",
                                    "Member 2: [name, role]", "Member 3: [name, role]", "Members 4–5 (optional): [names]"],
            size=15, color=WHITE, marker_color=GOLD)
    text(s, 7.0, 2.75, 5.6, 0.4, "Next steps", size=17, color=TEAL_LIGHT, bold=True)
    bullets(s, 7.0, 3.2, 5.6, 2.6, ["Register before 17 December 2026", "Submit form + technical proposal + this deck",
                                    "Stage 2: ingest the Technical Support Guide", "Agree pilot KPIs with ETA Investor Services"],
            size=15, color=WHITE, marker_color=GOLD)
    rect(s, 1.1, 6.05, 11.4, 0.03, TEAL)
    text(s, 1.1, 6.25, 11.4, 0.5, "Code & demo: " + REPO + "  ·  docs/STAGE1_PROPOSAL.md", size=14, color=GOLD)


def build(out: Path = OUT) -> Path:
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    for fn in (s01_title, s02_problem, s03_solution, s04_capabilities, s05_architecture, s06_data, s07_demo,
               s08_impact, s09_roadmap, s10_close):
        fn(prs)
    prs.core_properties.title = "TAX-02 Smart Bilingual Tax Facilitation Assistant: Pitch Deck"
    prs.core_properties.author = "TAX-02 team"
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out


if __name__ == "__main__":
    print(build())
