import io
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import fitz  # PyMuPDF
from docx import Document
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.config import get_settings
from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.gemini_service import gemini_service
from backend.utils.validators import validate_object_id

logger = logging.getLogger(__name__)

_ACTION_VERBS = {
    "architected", "automated", "built", "created", "delivered", "designed", "developed",
    "engineered", "implemented", "improved", "increased", "launched", "led", "optimized",
    "reduced", "refactored", "scaled", "streamlined", "tested",
}

_COMMON_TECH_TERMS = [
    "python", "java", "javascript", "typescript", "c++", "go", "rust", "sql",
    "fastapi", "django", "flask", "react", "next.js", "node.js", "express",
    "mongodb", "postgresql", "mysql", "redis", "docker", "kubernetes", "aws",
    "gcp", "azure", "git", "ci/cd", "pytorch", "tensorflow", "scikit-learn",
    "pandas", "numpy", "nlp", "llm", "rest", "graphql", "linux", "streamlit",
]

_TEMPLATE_ORDER: Dict[str, List[str]] = {
    "Fresher": ["Summary", "Education", "Skills", "Projects", "Experience", "Certifications"],
    "Software Developer": ["Summary", "Skills", "Experience", "Projects", "Education", "Certifications"],
    "Data Scientist": ["Summary", "Skills", "Projects", "Experience", "Education", "Certifications"],
    "AI/ML Engineer": ["Summary", "Skills", "Projects", "Experience", "Certifications", "Education"],
    "Experienced Professional": ["Summary", "Experience", "Skills", "Projects", "Education", "Certifications"],
}


def _xml_escape(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class ResumeService:
    """Handles PDF/DOCX text extraction, regex pre-parsing, Gemini analysis, Studio scoring, and export."""

    def extract_text(self, content: bytes, file_type: str) -> str:
        ext = file_type.lower().lstrip(".")
        if ext == "pdf":
            return self._extract_pdf(content)
        if ext == "docx":
            return self._extract_docx(content)
        raise ValueError(f"Unsupported resume file type: {file_type}")

    def _extract_pdf(self, content: bytes) -> str:
        text_parts: List[str] = []
        try:
            with fitz.open(stream=content, filetype="pdf") as doc:
                for page in doc:
                    page_text = page.get_text("text")
                    if page_text:
                        text_parts.append(page_text.strip())
        except Exception as exc:
            raise ValueError(f"Corrupted or unreadable PDF file: {exc}") from exc
        return "\n".join(text_parts).strip()

    def _extract_docx(self, content: bytes) -> str:
        try:
            doc = Document(io.BytesIO(content))
        except Exception as exc:
            raise ValueError(f"Corrupted or unreadable DOCX file: {exc}") from exc
        parts: List[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts).strip()

    def extract_regex_hints(self, text: str) -> Dict[str, Any]:
        email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        phone_match = re.search(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\+?\d{10,13}", text)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        candidate_name = lines[0][:80] if lines and len(lines[0].split()) <= 5 else None
        return {
            "name": candidate_name,
            "email": email_match.group(0) if email_match else None,
            "phone": phone_match.group(0) if phone_match else None,
        }

    def save_and_analyze(
        self,
        user_id: str,
        filename: str,
        file_type: str,
        content: bytes,
    ) -> Dict[str, Any]:
        settings = get_settings()
        raw_text = self.extract_text(content, file_type)
        if len(raw_text.strip()) < 20:
            raise ValueError("Could not extract readable text from the uploaded resume.")

        # Save file securely on disk with UUID prefix
        upload_root = Path(settings.UPLOAD_DIR) / user_id
        upload_root.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}_{filename}"
        stored_path = upload_root / stored_name
        stored_path.write_bytes(content)

        hints = self.extract_regex_hints(raw_text)
        analysis = gemini_service.analyze_resume(raw_text, regex_hints=hints)

        doc = {
            "user_id": user_id,
            "filename": filename,
            "stored_path": str(stored_path),
            "file_type": file_type,
            "file_size_bytes": len(content),
            "raw_text": raw_text[:30000],
            "raw_text_preview": raw_text[:600],
            "analysis": analysis.model_dump(),
            "versions": [],
            "uploaded_at": utc_now(),
        }
        result = get_collection("resumes").insert_one(doc)
        doc["_id"] = result.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        serialized.pop("raw_text", None)
        serialized.pop("stored_path", None)
        return serialized

    def list_user_resumes(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = get_collection("resumes").find({"user_id": user_id}).sort("uploaded_at", -1)
        docs = serialize_docs(cursor)
        for d in docs:
            d.pop("raw_text", None)
            d.pop("stored_path", None)
        return docs

    def get_resume(self, user_id: str, resume_id: str) -> Optional[Dict[str, Any]]:
        oid = validate_object_id(resume_id, "resume_id")
        doc = get_collection("resumes").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            return None
        serialized = serialize_doc(doc)
        if serialized:
            serialized.pop("stored_path", None)
        return serialized

    def delete_resume(self, user_id: str, resume_id: str) -> bool:
        oid = validate_object_id(resume_id, "resume_id")
        doc = get_collection("resumes").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            return False
        stored_path = doc.get("stored_path")
        if stored_path and os.path.exists(stored_path):
            try:
                os.remove(stored_path)
            except OSError as exc:
                logger.warning("Failed to remove resume file '%s': %s", stored_path, exc)
        res = get_collection("resumes").delete_one({"_id": oid, "user_id": user_id})
        return res.deleted_count > 0

    # ── Studio: Quality Scoring (10 Transparent Criteria = 100 pts) ─────────
    def compute_quality_report(self, raw_text: str, analysis: Dict[str, Any]) -> Dict[str, Any]:
        words = raw_text.split()
        word_count = len(words)
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        lowered = raw_text.lower()

        summary = str(analysis.get("candidate_summary") or "").strip()
        skills = analysis.get("technical_skills") or []
        langs = analysis.get("programming_languages") or []
        edu = analysis.get("education") or []
        projects = analysis.get("projects") or []
        exp = (analysis.get("work_experience") or []) + (analysis.get("internship_experience") or [])

        metrics_hits = re.findall(r"\b\d+(?:\.\d+)?%|\b\d+x\b|\$\d+|\b\d+\+\b", raw_text)
        verb_hits = [v for v in _ACTION_VERBS if re.search(rf"\b{v}\b", lowered)]
        bullet_lines = [ln for ln in lines if ln.startswith(("-", "•", "*"))]

        sections = [
            {
                "section_name": "Professional Summary",
                "score": 9.0 if len(summary) >= 60 else (6.0 if summary else 2.0),
                "max_score": 10.0,
                "evidence": f"{len(summary)} chars extracted" if summary else "No summary detected",
                "explanation": "Clear summary positioning target role and core strengths."
                if len(summary) >= 60 else "Add a concise 2–3 sentence professional summary at the top.",
            },
            {
                "section_name": "Skills",
                "score": min(10.0, round(3.0 + len(set(skills + langs)) * 0.9, 1)) if (skills or langs) else 2.0,
                "max_score": 10.0,
                "evidence": f"{len(skills)} technical skills, {len(langs)} languages",
                "explanation": "Well-represented technical skill inventory."
                if len(skills) >= 5 else "Group skills by category (Languages, Frameworks, Tools) for clarity.",
            },
            {
                "section_name": "Education",
                "score": 9.0 if edu else 2.0,
                "max_score": 10.0,
                "evidence": f"{len(edu)} education record(s)" if edu else "None detected",
                "explanation": "Education background is clearly listed." if edu else "Include degree, institution, and graduation year.",
            },
            {
                "section_name": "Projects",
                "score": min(10.0, 4.0 + len(projects) * 2.5) if projects else 2.0,
                "max_score": 10.0,
                "evidence": f"{len(projects)} project(s) identified",
                "explanation": "Projects demonstrate applied engineering." if projects else "Add 2–3 technical projects with tech stack and outcome.",
            },
            {
                "section_name": "Work Experience",
                "score": min(10.0, 5.0 + len(exp) * 2.0) if exp else 4.0,
                "max_score": 10.0,
                "evidence": f"{len(exp)} experience/internship entry(s)",
                "explanation": "Relevant experience entries present." if exp else "Highlight internships, open-source work, or capstone roles.",
            },
            {
                "section_name": "Achievements & Impact",
                "score": min(10.0, round(3.0 + len(metrics_hits) * 1.5 + min(len(verb_hits), 4) * 0.8, 1)),
                "max_score": 10.0,
                "evidence": f"{len(metrics_hits)} quantified metric(s), {len(verb_hits)} action verb(s)",
                "explanation": "Quantified results strengthen impact." if metrics_hits else "Add measurable outcomes (e.g., latency reduced, users served) where accurate.",
            },
            {
                "section_name": "Formatting & Readability",
                "score": 9.0 if 120 <= word_count <= 1200 and len(lines) >= 8 else 6.0,
                "max_score": 10.0,
                "evidence": f"{word_count} words across {len(lines)} lines",
                "explanation": "Concise, scannable document length." if 120 <= word_count <= 1200 else "Aim for 250–800 words for optimal single/two-page scannability.",
            },
            {
                "section_name": "Grammar & Spelling",
                "score": 8.5 if "  " not in raw_text and len(lines) > 3 else 7.0,
                "max_score": 10.0,
                "evidence": "Clean text extraction without severe spacing artifacts",
                "explanation": "Maintain consistent tense (past for prior roles, present for current).",
            },
            {
                "section_name": "Clarity & Relevance",
                "score": 8.5 if bullet_lines or len(skills) >= 3 else 6.5,
                "max_score": 10.0,
                "evidence": f"{len(bullet_lines)} bullet line(s) detected",
                "explanation": "Structured bullets improve recruiter scan speed." if bullet_lines else "Use concise bullet points instead of dense paragraphs.",
            },
            {
                "section_name": "Consistency",
                "score": 8.5 if (analysis.get("email") and analysis.get("candidate_name")) else 6.5,
                "max_score": 10.0,
                "evidence": f"Name={'Yes' if analysis.get('candidate_name') else 'No'}, Email={'Yes' if analysis.get('email') else 'No'}",
                "explanation": "Contact header and section structure are consistent." if analysis.get("email") else "Ensure name, email, and phone appear consistently in the header.",
            },
        ]

        overall = round(sum(s["score"] for s in sections), 1)
        strengths = [f"{s['section_name']}: {s['evidence']}" for s in sections if s["score"] >= 8.0][:4]
        issues = [f"{s['section_name']}: {s['explanation']}" for s in sections if s["score"] < 7.0][:4]
        return {
            "overall_score": overall,
            "section_scores": sections,
            "strengths": strengths,
            "issues": issues,
            "methodology_note": "Deterministic 100-point rubric (10 criteria × 10 pts) computed directly from extracted resume text and structured analysis.",
        }

    # ── Studio: Estimated ATS Compatibility Assessment ─────────────────────
    def compute_ats_assessment(self, raw_text: str, file_type: str, analysis: Dict[str, Any]) -> Dict[str, Any]:
        lowered = raw_text.lower()
        std_headers = [h for h in ("experience", "education", "skills", "projects", "summary") if h in lowered]
        pipe_lines = sum(1 for ln in raw_text.splitlines() if "|" in ln)
        non_ascii = len(re.findall(r"[^\x00-\x7F]", raw_text))
        has_contact = bool(analysis.get("email") or analysis.get("phone"))
        kw_count = len(analysis.get("technical_skills") or [])

        checks = [
            {
                "check_name": "File Format",
                "status": "pass" if file_type.lower() in ("pdf", "docx") else "warning",
                "detail": f"Uploaded as .{file_type.lower()} (standard ATS-readable format).",
            },
            {
                "check_name": "Standard Section Headings",
                "status": "pass" if len(std_headers) >= 3 else "warning",
                "detail": f"Detected standard headings: {', '.join(std_headers) if std_headers else 'none'}.",
            },
            {
                "check_name": "Contact Information Placement",
                "status": "pass" if has_contact else "issue",
                "detail": "Email/phone detected in extracted text." if has_contact else "Missing clear email/phone in main body text.",
            },
            {
                "check_name": "Tables & Multi-Column Indicators",
                "status": "warning" if pipe_lines >= 3 else "pass",
                "detail": f"{pipe_lines} table-like row(s) detected; single-column layouts parse most reliably."
                if pipe_lines >= 3 else "No complex table parsing artifacts detected.",
            },
            {
                "check_name": "Special Characters / Symbols",
                "status": "warning" if non_ascii > 15 else "pass",
                "detail": f"{non_ascii} non-ASCII character(s) found." if non_ascii > 15 else "Minimal non-ASCII symbols.",
            },
            {
                "check_name": "Keyword Coverage",
                "status": "pass" if kw_count >= 5 else "warning",
                "detail": f"{kw_count} technical keywords extracted.",
            },
        ]

        score = 55.0
        score += min(15.0, len(std_headers) * 3.5)
        score += 10.0 if has_contact else 0.0
        score += min(12.0, kw_count * 1.5)
        if pipe_lines < 3:
            score += 5.0
        if non_ascii <= 15:
            score += 3.0
        score = round(min(98.0, score), 1)

        label = "Strong Estimated Compatibility" if score >= 80 else ("Moderate Compatibility" if score >= 65 else "Needs Formatting Improvements")
        warnings = [c["detail"] for c in checks if c["status"] != "pass"]
        return {
            "estimated_score": score,
            "assessment_label": label,
            "disclaimer": "Estimated compatibility assessment based on text-extraction heuristics. This is NOT an employer ATS score and does not guarantee ATS acceptance.",
            "checks": checks,
            "warnings": warnings,
        }

    # ── Studio: Job Description Matching ───────────────────────────────────
    def match_job_description(self, user_id: str, resume_id: str, jd_text: str) -> Dict[str, Any]:
        doc = self.get_resume(user_id, resume_id)
        if not doc:
            raise KeyError("Resume not found.")
        raw_text = doc.get("raw_text", "") or doc.get("raw_text_preview", "")
        analysis = doc.get("analysis", {})
        res_lower = raw_text.lower()
        jd_lower = jd_text.lower()

        res_skills = set(s.lower() for s in (analysis.get("technical_skills") or []) + (analysis.get("programming_languages") or []))
        for term in _COMMON_TECH_TERMS:
            if re.search(rf"\b{re.escape(term)}\b", res_lower):
                res_skills.add(term)

        jd_terms = [term for term in _COMMON_TECH_TERMS if re.search(rf"\b{re.escape(term)}\b", jd_lower)]
        if not jd_terms:
            # Extract meaningful capitalized/alpha keywords from JD
            jd_words = set(re.findall(r"\b[A-Za-z][A-Za-z0-9+#.-]{2,20}\b", jd_text))
            stop = {"the", "and", "for", "with", "that", "this", "from", "will", "have", "your", "are", "you", "our", "role", "work"}
            jd_terms = sorted(w.lower() for w in jd_words if w.lower() not in stop)[:12]

        matched = sorted({t for t in jd_terms if t in res_skills or t in res_lower})
        partial = sorted({t for t in jd_terms if t not in matched and any(t[:4] in rs for rs in res_skills if len(t) >= 4)})
        missing = sorted({t for t in jd_terms if t not in matched and t not in partial})

        projects = analysis.get("projects") or []
        rel_projects = [p for p in projects if any(m in p.lower() for m in matched)] or projects[:2]

        total_req = max(1, len(jd_terms))
        match_score = round(min(100.0, ((len(matched) + 0.5 * len(partial)) / total_req) * 100.0), 1)

        exp_entries = (analysis.get("work_experience") or []) + (analysis.get("internship_experience") or [])
        exp_align = (
            f"Resume lists {len(exp_entries)} experience/internship entry(s) and {len(projects)} project(s)."
            if (exp_entries or projects)
            else "No formal work experience entries extracted; emphasize relevant projects."
        )

        suggestions = []
        if missing:
            suggestions.append(f"Only if you genuinely have experience with them, highlight: {', '.join(missing[:5])}.")
        if matched:
            suggestions.append(f"Emphasize concrete outcomes using {', '.join(matched[:4])} in your top project/experience bullets.")
        if not suggestions:
            suggestions.append("Tailor your summary to mirror the target role's core responsibilities.")

        return {
            "match_score": match_score,
            "matched_skills": matched,
            "partially_matched_skills": partial,
            "missing_skills": missing,
            "relevant_keywords": jd_terms[:15],
            "relevant_projects": rel_projects,
            "experience_alignment": exp_align,
            "missing_qualifications": [f"JD keyword not found in resume: {m}" for m in missing[:5]],
            "suggested_improvements": suggestions,
            "criteria_note": "Match score = (exact matched JD keywords + 0.5 × partial matches) / total detected JD keywords. Only skills evidenced in your resume are marked matched.",
        }

    # ── Studio: Before/After Improvement Suggestions ───────────────────────
    def generate_improvements(self, raw_text: str, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        summary = str(analysis.get("candidate_summary") or "").strip()
        skills = analysis.get("technical_skills") or []
        projects = analysis.get("projects") or []

        items.append({
            "id": "imp_summary",
            "section": "Professional Summary",
            "original_text": summary or "(No professional summary extracted)",
            "suggested_text": (
                f"Results-driven candidate skilled in {', '.join(skills[:4]) or 'software development'}, "
                "focused on building reliable, maintainable applications and delivering measurable impact."
            ),
            "reason": "Leads with verified technical strengths and clear role positioning without fabricating credentials.",
            "metric_prompt": "Optional: Add years of experience or key domain focus if applicable.",
        })

        if projects:
            orig_proj = str(projects[0])
            items.append({
                "id": "imp_project_1",
                "section": "Projects",
                "original_text": orig_proj,
                "suggested_text": f"Engineered and deployed {orig_proj} using {', '.join(skills[:3]) or 'modern tools'}, improving reliability and user workflow.",
                "reason": "Starts with a strong action verb ('Engineered') and clarifies technical ownership.",
                "metric_prompt": "Provide your own real metric if available (e.g., response time ms, users, accuracy %).",
            })

        if skills:
            items.append({
                "id": "imp_skills",
                "section": "Skills",
                "original_text": ", ".join(skills),
                "suggested_text": f"Core Technical Skills: {', '.join(skills)}",
                "reason": "Groups verified skills into a clean, ATS-scannable line.",
                "metric_prompt": None,
            })

        return items

    # ── Studio: Combined Payload & Version History ─────────────────────────
    def get_studio_payload(self, user_id: str, resume_id: str) -> Dict[str, Any]:
        doc = self.get_resume(user_id, resume_id)
        if not doc:
            raise KeyError("Resume not found.")
        raw_text = doc.get("raw_text", "") or doc.get("raw_text_preview", "")
        analysis = doc.get("analysis", {})
        return {
            "resume": {k: v for k, v in doc.items() if k != "raw_text"},
            "extracted_text": raw_text,
            "quality_report": self.compute_quality_report(raw_text, analysis),
            "ats_assessment": self.compute_ats_assessment(raw_text, doc.get("file_type", "pdf"), analysis),
            "improvements": self.generate_improvements(raw_text, analysis),
            "versions": doc.get("versions", []),
        }

    def save_version(self, user_id: str, resume_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        oid = validate_object_id(resume_id, "resume_id")
        doc = get_collection("resumes").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            raise KeyError("Resume not found.")

        version_entry = {
            "version_id": uuid.uuid4().hex[:10],
            "label": payload.get("label", "Revised Draft"),
            "template": payload.get("template", "Software Developer"),
            "summary": payload.get("summary", ""),
            "accepted_improvements": payload.get("accepted_improvements", []),
            "saved_at": utc_now().isoformat(),
        }
        get_collection("resumes").update_one(
            {"_id": oid, "user_id": user_id},
            {"$push": {"versions": version_entry}},
        )
        return version_entry

    # ── Studio: Validated PDF / DOCX Export ────────────────────────────────
    def export_resume(self, user_id: str, resume_id: str, payload: Dict[str, Any], fmt: str = "pdf") -> Tuple[bytes, str, str]:
        doc = self.get_resume(user_id, resume_id)
        if not doc:
            raise KeyError("Resume not found.")
        analysis = doc.get("analysis", {})

        template = payload.get("template") or "Software Developer"
        order = _TEMPLATE_ORDER.get(template, _TEMPLATE_ORDER["Software Developer"])

        name = payload.get("candidate_name") or analysis.get("candidate_name") or "Candidate"
        email = payload.get("email") or analysis.get("email") or ""
        phone = payload.get("phone") or analysis.get("phone") or ""
        summary = payload.get("summary") or analysis.get("candidate_summary") or ""
        skills = payload.get("skills") if payload.get("skills") is not None else (analysis.get("technical_skills") or [])
        exp = payload.get("experience") if payload.get("experience") is not None else (
            (analysis.get("work_experience") or []) + (analysis.get("internship_experience") or [])
        )
        projects = payload.get("projects") if payload.get("projects") is not None else (analysis.get("projects") or [])
        edu = payload.get("education") if payload.get("education") is not None else (analysis.get("education") or [])
        certs = payload.get("certifications") if payload.get("certifications") is not None else (analysis.get("certifications") or [])

        # Apply accepted improvements non-destructively to export fields
        for imp in payload.get("accepted_improvements") or []:
            sec = str(imp.get("section", "")).lower()
            txt = str(imp.get("suggested_text", "")).strip()
            if not txt:
                continue
            if "summary" in sec:
                summary = txt
            elif "project" in sec:
                projects = [txt] + [p for p in projects[1:]]
            elif "experience" in sec:
                exp = [txt] + [e for e in exp[1:]]

        section_data: Dict[str, List[str]] = {
            "Summary": [summary] if summary else [],
            "Skills": [", ".join(skills)] if skills else [],
            "Experience": exp,
            "Projects": projects,
            "Education": edu,
            "Certifications": certs,
        }

        fmt_clean = fmt.lower().strip()
        if fmt_clean == "docx":
            out = self._build_docx(name, email, phone, order, section_data)
            # Validate DOCX readable
            Document(io.BytesIO(out))
            return out, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"resume_{template.lower().replace(' ', '_')}.docx"

        out = self._build_pdf(name, email, phone, order, section_data)
        if not out.startswith(b"%PDF") or len(out) < 100:
            raise ValueError("Generated PDF failed validation.")
        return out, "application/pdf", f"resume_{template.lower().replace(' ', '_')}.pdf"

    def _build_pdf(self, name: str, email: str, phone: str, order: List[str], section_data: Dict[str, List[str]]) -> bytes:
        buf = io.BytesIO()
        pdf = SimpleDocTemplate(buf, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=40, bottomMargin=40)
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("RName", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#18181B"), spaceAfter=4)
        sub = ParagraphStyle("RSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#52525B"), spaceAfter=12)
        h2 = ParagraphStyle("RSec", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#4F46E5"), spaceBefore=10, spaceAfter=4)
        body = ParagraphStyle("RBody", parent=styles["Normal"], fontSize=10, leading=14, textColor=colors.HexColor("#27272A"))

        elements: List[Any] = [Paragraph(_xml_escape(name), h1)]
        contact = " | ".join(p for p in (email, phone) if p)
        if contact:
            elements.append(Paragraph(_xml_escape(contact), sub))

        for sec_name in order:
            items = section_data.get(sec_name) or []
            if not items:
                continue
            elements.append(Paragraph(_xml_escape(sec_name.upper()), h2))
            for item in items:
                prefix = "" if sec_name in ("Summary", "Skills") else "• "
                elements.append(Paragraph(f"{prefix}{_xml_escape(item)}", body))
            elements.append(Spacer(1, 4))

        pdf.build(elements)
        buf.seek(0)
        return buf.read()

    def _build_docx(self, name: str, email: str, phone: str, order: List[str], section_data: Dict[str, List[str]]) -> bytes:
        doc = Document()
        doc.add_heading(name, level=0)
        contact = " | ".join(p for p in (email, phone) if p)
        if contact:
            doc.add_paragraph(contact)
        for sec_name in order:
            items = section_data.get(sec_name) or []
            if not items:
                continue
            doc.add_heading(sec_name, level=1)
            for item in items:
                if sec_name in ("Summary", "Skills"):
                    doc.add_paragraph(str(item))
                else:
                    doc.add_paragraph(str(item), style="List Bullet")
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.read()


resume_service = ResumeService()
