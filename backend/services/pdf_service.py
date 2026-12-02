import io
from typing import Any, Dict, List, Optional, Tuple
import fitz  # PyMuPDF for PDF validation
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.resume_service import resume_service
from backend.services.unified_analytics_service import _in_range, unified_analytics_service
from backend.utils.validators import validate_object_id

REPORT_CATEGORIES: Dict[str, Dict[str, str]] = {
    "interview": {
        "title": "Interview Performance Report",
        "description": "Detailed interview scores, Q&A breakdown, strengths, weaknesses, and improvement roadmap.",
    },
    "coding": {
        "title": "Coding Interview Report",
        "description": "Executed coding submissions, test pass/fail results, timing, errors, and AI complexity review.",
    },
    "arena": {
        "title": "AI Practice Arena Report",
        "description": "Submitted quiz scores, topic accuracy, explanations, and weak/strong areas.",
    },
    "resume": {
        "title": "Resume Intelligence Report",
        "description": "10-point quality rubric, estimated ATS compatibility review, and accepted improvements.",
    },
    "notes": {
        "title": "Notes-to-Quiz Report",
        "description": "Document-grounded quiz results with chapter, page, and source references.",
    },
    "overall": {
        "title": "Overall Preparation Report",
        "description": "Comprehensive multi-module TalentIQ summary with activity chart and priorities.",
    },
}


def _xml_esc(val: Any) -> str:
    """Escape XML entities and strip unsupported control chars for ReportLab Paragraphs."""
    s = str(val if val is not None else "")
    s = "".join(ch for ch in s if ch in ("\n", "\t") or ord(ch) >= 32)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _validate_pdf_bytes(pdf_bytes: bytes) -> int:
    """Validate generated PDF header, size, and readable page count via PyMuPDF."""
    if not pdf_bytes.startswith(b"%PDF") or len(pdf_bytes) < 200:
        raise ValueError("Generated PDF failed structural validation.")
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if len(doc) < 1:
            raise ValueError("Generated PDF contains zero pages.")
        return len(doc)


def _draw_header_footer(canvas, doc, report_title: str) -> None:
    canvas.saveState()
    w, h = A4
    canvas.setFont("Helvetica-Bold", 8.5)
    canvas.setFillColor(colors.HexColor("#4F46E5"))
    canvas.drawString(40, h - 26, f"TalentIQ  |  {report_title[:65]}")
    canvas.setStrokeColor(colors.HexColor("#E4E4E7"))
    canvas.line(40, h - 32, w - 40, h - 32)

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#71717A"))
    canvas.drawString(40, 24, f"Generated {utc_now().strftime('%Y-%m-%d %H:%M UTC')}  •  Print-Friendly Report")
    canvas.drawRightString(w - 40, 24, f"Page {doc.page}")
    canvas.restoreState()


def _make_bar_drawing(labels: List[str], values: List[float]) -> Drawing:
    drawing = Drawing(460, 155)
    bc = VerticalBarChart()
    bc.x = 40
    bc.y = 25
    bc.height = 110
    bc.width = 400
    bc.data = [values]
    bc.bars[0].fillColor = colors.HexColor("#6366F1")
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = max([10.0] + values) * 1.15
    bc.categoryAxis.categoryNames = [lbl[:12] for lbl in labels]
    bc.categoryAxis.labels.fontSize = 8
    bc.valueAxis.labels.fontSize = 8
    drawing.add(bc)
    return drawing


def _styled_table(rows: List[List[Any]], col_widths: List[int]) -> Table:
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle("TCell", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#18181B"))
    hdr_style = ParagraphStyle("THdr", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.white, fontName="Helvetica-Bold")

    wrapped = []
    for r_idx, row in enumerate(rows):
        st = hdr_style if r_idx == 0 else cell_style
        wrapped.append([Paragraph(_xml_esc(c), st) for c in row])

    tbl = Table(wrapped, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    return tbl


# ── Preserved Legacy Single-Interview PDF Export ──────────────────────────────
def generate_interview_pdf(
    candidate_name: str,
    session: Dict[str, Any],
    report: Dict[str, Any],
    qa_pairs: List[Dict[str, Any]],
) -> bytes:
    """Generate a clean, structured PDF performance report using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=46, bottomMargin=42)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ReportTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1E293B"), spaceAfter=8)
    h2_style = ParagraphStyle("SectionHeader", parent=styles["Heading2"], fontSize=13, textColor=colors.HexColor("#0F172A"), spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("BodyTextCustom", parent=styles["Normal"], fontSize=10, leading=14, textColor=colors.HexColor("#334155"))

    elements: List[Any] = [
        Paragraph("TalentIQ — Performance Report", title_style),
        Paragraph(
            f"<b>Candidate:</b> {_xml_esc(candidate_name)} &nbsp;|&nbsp; "
            f"<b>Role:</b> {_xml_esc(session.get('job_role', 'N/A'))} &nbsp;|&nbsp; "
            f"<b>Type:</b> {_xml_esc(session.get('interview_type', 'N/A'))} ({_xml_esc(session.get('difficulty', 'Medium'))})",
            body_style,
        ),
        Spacer(1, 12),
        _styled_table(
            [
                ["Metric", "Score (/100)"],
                ["Overall Score", f"{report.get('overall_score', 0):.1f}"],
                ["Technical Knowledge", f"{report.get('technical_knowledge_score', 0):.1f}"],
                ["Communication Skills", f"{report.get('communication_score', 0):.1f}"],
                ["Problem Solving", f"{report.get('problem_solving_score', 0):.1f}"],
                ["HR Performance", f"{report.get('hr_performance_score', 0):.1f}"],
            ],
            [300, 160],
        ),
        Spacer(1, 12),
    ]

    def add_bullet_section(heading: str, items: List[str]) -> None:
        if not items:
            return
        elements.append(Paragraph(_xml_esc(heading), h2_style))
        for item in items:
            elements.append(Paragraph(f"• {_xml_esc(item)}", body_style))

    add_bullet_section("Key Strengths", report.get("strengths", []))
    add_bullet_section("Areas for Improvement", report.get("weaknesses", []))
    add_bullet_section("Recommended Topics", report.get("recommended_topics", []))
    add_bullet_section("Personalized Improvement Roadmap", report.get("improvement_roadmap", []))

    if report.get("final_interviewer_feedback"):
        elements.append(Paragraph("Final AI Interviewer Feedback", h2_style))
        elements.append(Paragraph(_xml_esc(report["final_interviewer_feedback"]), body_style))

    if qa_pairs:
        elements.append(Paragraph("Question & Answer Breakdown", h2_style))
        for idx, qa in enumerate(qa_pairs, start=1):
            score = qa.get("score", "N/A")
            elements.append(Paragraph(f"<b>Q{idx} (Score: {score}/10):</b> {_xml_esc(qa.get('question_text', ''))}", body_style))
            elements.append(Paragraph(f"<i>Answer:</i> {_xml_esc(qa.get('answer_text', '(No answer)'))}", body_style))
            elements.append(Spacer(1, 6))

    doc.build(elements)
    buf.seek(0)
    return buf.read()


# ── Step 14: Advanced PDF Report Studio Service ───────────────────────────────
class ReportStudioService:
    """Generates, validates, tracks, and serves all 6 TalentIQ PDF report categories."""

    def get_catalog(self, user_id: str) -> List[Dict[str, Any]]:
        unified = unified_analytics_service.get_unified_analytics(user_id)
        ov = unified["overview"]
        avail = {
            "interview": ov["interviews_completed"] > 0,
            "coding": ov["coding_attempted"] > 0,
            "arena": ov["practice_assessments_completed"] > 0,
            "resume": ov["resume_analyses_completed"] > 0,
            "notes": ov["notes_quizzes_completed"] > 0,
            "overall": ov["total_activity"] > 0,
        }
        return [
            {"type": k, **v, "has_data": avail[k]}
            for k, v in REPORT_CATEGORIES.items()
        ]

    def _build_pdf(
        self,
        title: str,
        user: Dict[str, Any],
        date_label: str,
        sections: List[Tuple[str, List[Any]]],
        include_toc: bool = False,
    ) -> Tuple[bytes, int]:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=46, bottomMargin=42)
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("STitle", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#18181B"), spaceAfter=4)
        sub = ParagraphStyle("SSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#52525B"), spaceAfter=10)
        h2 = ParagraphStyle("SH2", parent=styles["Heading2"], fontSize=12.5, textColor=colors.HexColor("#4F46E5"), spaceBefore=10, spaceAfter=5)
        body = ParagraphStyle("SBody", parent=styles["Normal"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#27272A"))

        elements: List[Any] = [
            Paragraph(_xml_esc(title), h1),
            Paragraph(
                f"<b>Candidate:</b> {_xml_esc(user.get('full_name', 'Candidate'))} "
                f"({_xml_esc(user.get('email', ''))}) &nbsp;|&nbsp; "
                f"<b>Date Range:</b> {_xml_esc(date_label)}",
                sub,
            ),
        ]

        if include_toc and len(sections) > 2:
            elements.append(Paragraph("Table of Contents", h2))
            for idx, (sec_name, _) in enumerate(sections, start=1):
                elements.append(Paragraph(f"{idx}. {_xml_esc(sec_name)}", body))
            elements.append(Spacer(1, 8))

        for sec_name, flowables in sections:
            elements.append(Paragraph(_xml_esc(sec_name), h2))
            elements.extend(flowables)
            elements.append(Spacer(1, 6))

        def _on_page(canvas, d):
            _draw_header_footer(canvas, d, title)

        doc.build(elements, onFirstPage=_on_page, onLaterPages=_on_page)
        buf.seek(0)
        out = buf.read()
        pages = _validate_pdf_bytes(out)
        return out, pages

    def generate_report_pdf(
        self,
        user: Dict[str, Any],
        report_type: str,
        days: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        target_id: Optional[str] = None,
    ) -> Tuple[bytes, Dict[str, Any]]:
        if report_type not in REPORT_CATEGORIES:
            raise ValueError(f"Unsupported report type: {report_type}")

        user_id = user["id"]
        s_dt, e_dt = unified_analytics_service._resolve_range(days, start_date, end_date)
        date_label = f"Last {days} days" if days else (f"{start_date or '...'} to {end_date or '...'}" if (start_date or end_date) else "All time")

        styles = getSampleStyleSheet()
        body = ParagraphStyle("RBody2", parent=styles["Normal"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#27272A"))
        sections: List[Tuple[str, List[Any]]] = []

        if report_type == "interview":
            reports = [
                r for r in serialize_docs(get_collection("evaluation_reports").find({"user_id": user_id}).sort("created_at", -1))
                if _in_range(r.get("created_at"), s_dt, e_dt)
            ]
            if not reports:
                raise ValueError("No completed interview reports found in the selected date range.")
            rep = next((r for r in reports if r["interview_id"] == target_id), reports[0])
            sections.append((
                "Interview Score Summary",
                [_styled_table([
                    ["Metric", "Score (/100)"],
                    ["Overall Score", f"{rep.get('overall_score', 0):.1f}"],
                    ["Technical Knowledge", f"{rep.get('technical_knowledge_score', 0):.1f}"],
                    ["Communication", f"{rep.get('communication_score', 0):.1f}"],
                    ["Problem Solving", f"{rep.get('problem_solving_score', 0):.1f}"],
                    ["HR Performance", f"{rep.get('hr_performance_score', 0):.1f}"],
                ], [280, 180])],
            ))
            sections.append((
                "Strengths & Weaknesses",
                [Paragraph(f"• Strength: {_xml_esc(s)}", body) for s in rep.get("strengths", [])]
                + [Paragraph(f"• Gap: {_xml_esc(w)}", body) for w in rep.get("weaknesses", [])],
            ))
            if rep.get("final_interviewer_feedback"):
                sections.append(("Interviewer Summary", [Paragraph(_xml_esc(rep["final_interviewer_feedback"]), body)]))

        elif report_type == "coding":
            subs = [
                c for c in serialize_docs(get_collection("coding_submissions").find({"user_id": user_id}).sort("submitted_at", -1))
                if _in_range(c.get("submitted_at"), s_dt, e_dt)
            ]
            if not subs:
                raise ValueError("No coding submissions found in the selected date range.")
            rows = [["Problem", "Language", "Difficulty", "Result", "Complexity"]]
            for c in subs[:15]:
                rows.append([
                    c.get("problem_title", "Coding Problem"),
                    str(c.get("language", "")).upper(),
                    c.get("difficulty", "Medium"),
                    f"{c.get('passed_cases', 0)}/{c.get('total_cases', 0)} ({'Passed' if c.get('all_passed') else 'Failed'})",
                    f"Time: {c.get('ai_feedback', {}).get('time_complexity', 'N/A')}",
                ])
            sections.append(("Coding Submissions Summary", [_styled_table(rows, [140, 65, 65, 95, 95])]))

        elif report_type == "arena":
            atts = [
                a for a in serialize_docs(get_collection("arena_attempts").find({"user_id": user_id, "status": "completed"}).sort("completed_at", -1))
                if not a.get("source_document_id") and _in_range(a.get("started_at"), s_dt, e_dt)
            ]
            if not atts:
                raise ValueError("No completed Practice Arena assessments found in the selected date range.")
            rows = [["Subject & Topic", "Mode", "Difficulty", "Score", "Percentage"]]
            for a in atts[:15]:
                res = a.get("results") or {}
                rows.append([
                    f"{a.get('subject')} — {a.get('topic')}",
                    a.get("mode", "learning").title(),
                    a.get("difficulty", "Medium"),
                    f"{res.get('total_score', 0):.2f} / {res.get('max_score', 0):.0f}",
                    f"{res.get('percentage', 0):.1f}%",
                ])
            sections.append(("Practice Arena Attempts", [_styled_table(rows, [160, 70, 70, 80, 80])]))

        elif report_type == "resume":
            resumes = [
                r for r in serialize_docs(get_collection("resumes").find({"user_id": user_id}).sort("uploaded_at", -1))
                if _in_range(r.get("uploaded_at"), s_dt, e_dt)
            ]
            if not resumes:
                raise ValueError("No resume analyses found in the selected date range.")
            latest = resumes[0]
            raw_t = latest.get("raw_text", "") or latest.get("raw_text_preview", "")
            q_rep = resume_service.compute_quality_report(raw_t, latest.get("analysis", {}))
            ats_rep = resume_service.compute_ats_assessment(raw_t, latest.get("file_type", "pdf"), latest.get("analysis", {}))
            rows = [["Section", "Score", "Evidence"]]
            for s in q_rep["section_scores"]:
                rows.append([s["section_name"], f"{s['score']:.1f}/{s['max_score']:.0f}", s["evidence"]])
            sections.append((
                f"Resume Quality ({q_rep['overall_score']:.1f}/100) & Estimated ATS ({ats_rep['estimated_score']:.1f}/100)",
                [Paragraph(_xml_esc(ats_rep["disclaimer"]), body), Spacer(1, 6), _styled_table(rows, [130, 70, 260])],
            ))

        elif report_type == "notes":
            atts = [
                a for a in serialize_docs(get_collection("arena_attempts").find({"user_id": user_id, "status": "completed"}).sort("completed_at", -1))
                if a.get("source_document_id") and _in_range(a.get("started_at"), s_dt, e_dt)
            ]
            if not atts:
                raise ValueError("No completed Notes-to-Quiz attempts found in the selected date range.")
            rows = [["Document", "Chapters", "Mode", "Score", "Percentage"]]
            for a in atts[:15]:
                res = a.get("results") or {}
                rows.append([
                    a.get("source_document_name", a.get("subject", "Notes")),
                    ", ".join(a.get("selected_chapters", []))[:50] or "All",
                    a.get("mode", "learning").title(),
                    f"{res.get('total_score', 0):.2f} / {res.get('max_score', 0):.0f}",
                    f"{res.get('percentage', 0):.1f}%",
                ])
            sections.append(("Notes-to-Quiz Results", [_styled_table(rows, [120, 120, 65, 80, 75])]))

        else:  # overall
            unified = unified_analytics_service.get_unified_analytics(user_id, days=days, start_date=start_date, end_date=end_date)
            ov = unified["overview"]
            if ov["total_activity"] == 0:
                raise ValueError("No preparation activity found in the selected date range.")
            act = unified["activity_distribution"]
            sections.append((
                "Overall Preparation Overview",
                [
                    _styled_table([
                        ["Module", "Metric", "Value"],
                        ["Interviews", "Completed", str(ov["interviews_completed"])],
                        ["Coding Lab", "Attempted / Solved", f"{ov['coding_attempted']} / {ov['coding_solved']}"],
                        ["Practice Arena", "Completed / Avg %", f"{ov['practice_assessments_completed']} / {ov['average_practice_score'] if ov['average_practice_score'] is not None else 'N/A'}"],
                        ["Resume Studio", "Latest Quality Score", str(unified["resume_analytics"]["latest_quality_score"] or "N/A")],
                        ["Notes-to-Quiz", "Completed Quizzes", str(ov["notes_quizzes_completed"])],
                    ], [140, 160, 160]),
                    Spacer(1, 8),
                    _make_bar_drawing(list(act.keys()), [float(v) for v in act.values()]),
                ],
            ))
            insights = unified_analytics_service.generate_ai_insights(unified)
            sections.append((
                "Personalized Priorities",
                [Paragraph(f"• {_xml_esc(r)}", body) for r in insights.get("recommended_next_practice", [])],
            ))

        title = REPORT_CATEGORIES[report_type]["title"]
        pdf_bytes, page_count = self._build_pdf(
            title=title,
            user=user,
            date_label=date_label,
            sections=sections,
            include_toc=(report_type == "overall"),
        )
        meta = {
            "report_type": report_type,
            "title": title,
            "date_range_label": date_label,
            "days": days,
            "start_date": start_date,
            "end_date": end_date,
            "target_id": target_id,
            "included_sections": [s[0] for s in sections],
            "page_count": page_count,
            "size_bytes": len(pdf_bytes),
        }
        return pdf_bytes, meta

    def create_and_record_report(
        self,
        user: Dict[str, Any],
        report_type: str,
        days: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        target_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        _, meta = self.generate_report_pdf(user, report_type, days=days, start_date=start_date, end_date=end_date, target_id=target_id)
        doc = {
            "user_id": user["id"],
            **meta,
            "generated_at": utc_now(),
        }
        res = get_collection("generated_reports").insert_one(doc)
        doc["_id"] = res.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        return serialized

    def list_history(self, user_id: str) -> List[Dict[str, Any]]:
        return serialize_docs(get_collection("generated_reports").find({"user_id": user_id}).sort("generated_at", -1))

    def download_recorded_report(self, user: Dict[str, Any], report_id: str) -> Tuple[bytes, str]:
        oid = validate_object_id(report_id, "report_id")
        doc = get_collection("generated_reports").find_one({"_id": oid, "user_id": user["id"]})
        if not doc:
            raise KeyError("Generated report not found.")
        pdf_bytes, _ = self.generate_report_pdf(
            user=user,
            report_type=doc["report_type"],
            days=doc.get("days"),
            start_date=doc.get("start_date"),
            end_date=doc.get("end_date"),
            target_id=doc.get("target_id"),
        )
        filename = f"TalentIQ_{doc['report_type']}_report_{report_id}.pdf"
        return pdf_bytes, filename


report_studio_service = ReportStudioService()
