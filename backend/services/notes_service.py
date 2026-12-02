import io
import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import fitz  # PyMuPDF
from docx import Document
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.config import get_settings
from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.services.arena_service import ALL_FORMATS, ArenaService, arena_service
from backend.services.gemini_service import gemini_service
from backend.utils.validators import sanitize_filename, validate_object_id
from shared.schemas.notes import NotesQuizGenerateRequest

logger = logging.getLogger(__name__)

ALLOWED_NOTE_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_NOTE_SIZE_MB = 10
MAX_NOTE_CHARS = 80000


class _SourceQuestionListAI(BaseModel):
    questions: List[Dict[str, Any]] = Field(default_factory=list)


def _xml_esc(txt: Any) -> str:
    return str(txt).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class NotesService:
    """Document extraction, chapter/topic segmentation, source-grounded quiz generation, and PDF report."""

    def extract_document(self, content: bytes, ext: str) -> Tuple[str, int, List[Dict[str, Any]]]:
        """Extract text with page boundaries and chapter segmentation. Raises ValueError on invalid/scanned/encrypted files."""
        clean_ext = ext.lower().lstrip(".")
        pages: List[Tuple[int, str]] = []

        if clean_ext == "pdf":
            try:
                with fitz.open(stream=content, filetype="pdf") as doc:
                    if doc.is_encrypted:
                        raise ValueError("Password-protected PDFs are not supported. Please unlock the PDF first.")
                    if len(doc) == 0:
                        raise ValueError("Uploaded PDF contains zero pages.")
                    for idx, page in enumerate(doc, start=1):
                        txt = (page.get_text("text") or "").strip()
                        if txt:
                            pages.append((idx, txt))
            except ValueError:
                raise
            except Exception as exc:
                raise ValueError(f"Corrupted or unreadable PDF file: {exc}") from exc

            if not pages:
                raise ValueError(
                    "No extractable text found (likely a scanned/image PDF). "
                    "OCR is not available in this environment; please upload a text-based PDF, DOCX, or TXT."
                )

        elif clean_ext == "docx":
            try:
                doc = Document(io.BytesIO(content))
            except Exception as exc:
                raise ValueError(f"Corrupted or unreadable DOCX file: {exc}") from exc
            parts: List[str] = []
            for p in doc.paragraphs:
                if p.text.strip():
                    parts.append(p.text.strip())
            for tbl in doc.tables:
                for row in tbl.rows:
                    rt = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if rt:
                        parts.append(rt)
            full = "\n".join(parts).strip()
            if len(full) < 20:
                raise ValueError("DOCX document contains insufficient readable text.")
            pages = [(1, full)]

        elif clean_ext == "txt":
            try:
                full = content.decode("utf-8")
            except UnicodeDecodeError:
                full = content.decode("latin-1", errors="replace")
            full = full.strip()
            if len(full) < 20:
                raise ValueError("TXT document contains insufficient readable text.")
            pages = [(1, full)]

        else:
            raise ValueError(f"Unsupported document format '.{clean_ext}'. Allowed: PDF, DOCX, TXT.")

        full_text = "\n\n".join(f"[Page {pnum}]\n{ptxt}" for pnum, ptxt in pages)[:MAX_NOTE_CHARS]
        chapters = self._segment_chapters(pages)
        return full_text, len(pages), chapters

    def _segment_chapters(self, pages: List[Tuple[int, str]]) -> List[Dict[str, Any]]:
        """Detect chapters/sections by markdown headings, 'Chapter ...', numbered headings, or short title lines."""
        chapters: List[Dict[str, Any]] = []
        current_title = "Introduction / General"
        current_page = pages[0][0] if pages else 1
        current_lines: List[str] = []

        heading_re = re.compile(
            r"^(?:#{1,3}\s+.+|(?:chapter|section|unit|module)\s+\d+[:.\s-]*.*|\d+(?:\.\d+)?\s+[A-Z][A-Za-z0-9 ,:/-]{2,60})$",
            re.IGNORECASE,
        )

        for pnum, ptxt in pages:
            for raw_line in ptxt.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                is_heading = bool(heading_re.match(line)) or (
                    len(line) <= 55 and line.istitle() and not line.endswith(".")
                )
                if is_heading and len(current_lines) >= 1:
                    chapters.append(self._make_chapter(len(chapters) + 1, current_title, current_page, current_lines))
                    current_title = line.lstrip("#").strip()[:80]
                    current_page = pnum
                    current_lines = []
                elif is_heading and not current_lines:
                    current_title = line.lstrip("#").strip()[:80]
                    current_page = pnum
                else:
                    current_lines.append(line)

        if current_lines or not chapters:
            chapters.append(
                self._make_chapter(len(chapters) + 1, current_title, current_page, current_lines or ["(Section content)"])
            )
        return chapters

    def _make_chapter(self, idx: int, title: str, page_num: int, lines: List[str]) -> Dict[str, Any]:
        body = "\n".join(lines)
        # Extract candidate topic terms
        words = re.findall(r"\b[A-Z][A-Za-z0-9+#.-]{2,24}\b", body)
        topics = []
        for w in words:
            if w not in topics and w.lower() not in {"the", "this", "that", "for", "with", "page"}:
                topics.append(w)
            if len(topics) >= 6:
                break
        return {
            "chapter_id": f"ch_{idx}",
            "title": title,
            "page_number": page_num,
            "text": body[:8000],
            "preview": body[:280],
            "topics": topics or [title],
        }

    def upload_and_process(self, user_id: str, filename: str, ext: str, content: bytes) -> Dict[str, Any]:
        settings = get_settings()
        safe_name = sanitize_filename(filename)
        full_text, page_count, chapters = self.extract_document(content, ext)

        upload_root = Path(settings.UPLOAD_DIR) / "notes" / user_id
        upload_root.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}_{safe_name}"
        stored_path = upload_root / stored_name
        stored_path.write_bytes(content)

        all_topics: List[str] = []
        for ch in chapters:
            for t in ch.get("topics", []):
                if t not in all_topics:
                    all_topics.append(t)

        defs_count = len(re.findall(r"\b(?:is defined as|refers to|means)\b|:\s+[A-Z]", full_text))
        ex_count = len(re.findall(r"\b(?:for example|e\.g\.|example:)\b", full_text, re.IGNORECASE))

        doc = {
            "user_id": user_id,
            "filename": safe_name,
            "stored_path": str(stored_path),
            "file_type": ext.lower().lstrip("."),
            "file_size_bytes": len(content),
            "page_count": page_count,
            "char_count": len(full_text),
            "status": "processed",
            "chapters": chapters,
            "detected_topics": all_topics[:20],
            "definitions_count": defs_count,
            "examples_count": ex_count,
            "raw_text": full_text,
            "raw_text_preview": full_text[:700],
            "uploaded_at": utc_now(),
        }
        res = get_collection("study_documents").insert_one(doc)
        doc["_id"] = res.inserted_id
        serialized = serialize_doc(doc)
        assert serialized is not None
        serialized.pop("raw_text", None)
        serialized.pop("stored_path", None)
        return serialized

    def list_documents(self, user_id: str) -> List[Dict[str, Any]]:
        docs = serialize_docs(get_collection("study_documents").find({"user_id": user_id}).sort("uploaded_at", -1))
        for d in docs:
            d.pop("raw_text", None)
            d.pop("stored_path", None)
        return docs

    def get_document(self, user_id: str, doc_id: str) -> Optional[Dict[str, Any]]:
        oid = validate_object_id(doc_id, "document_id")
        doc = get_collection("study_documents").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            return None
        serialized = serialize_doc(doc)
        if serialized:
            serialized.pop("stored_path", None)
        return serialized

    def delete_document(self, user_id: str, doc_id: str) -> bool:
        """Delete user's document safely without removing past Arena quiz attempts."""
        oid = validate_object_id(doc_id, "document_id")
        doc = get_collection("study_documents").find_one({"_id": oid, "user_id": user_id})
        if not doc:
            return False
        sp = doc.get("stored_path")
        if sp and os.path.exists(sp):
            try:
                os.remove(sp)
            except OSError:
                pass
        res = get_collection("study_documents").delete_one({"_id": oid, "user_id": user_id})
        return res.deleted_count > 0

    # ── Source-Grounded Quiz Generation (Reuses Arena Attempt Storage) ─────
    def generate_quiz_from_document(self, user_id: str, req: NotesQuizGenerateRequest) -> Dict[str, Any]:
        doc = self.get_document(user_id, req.document_id)
        if not doc:
            raise KeyError("Study document not found.")

        if req.format_distribution:
            total_dist = sum(max(0, int(v)) for v in req.format_distribution.values())
            if total_dist != req.num_questions:
                raise ValueError(
                    f"Question distribution sum ({total_dist}) must equal requested total ({req.num_questions})."
                )

        chapters = doc.get("chapters", [])
        if req.selected_chapters:
            chosen_chs = [
                c for c in chapters
                if c.get("chapter_id") in req.selected_chapters or c.get("title") in req.selected_chapters
            ]
        else:
            chosen_chs = chapters
        if not chosen_chs:
            chosen_chs = chapters

        source_text = "\n\n".join(c.get("text", "") for c in chosen_chs).strip() or doc.get("raw_text", "")
        if len(source_text.strip()) < 20:
            raise ValueError("Selected chapters do not contain enough text to generate questions.")

        # Determine requested format list
        requested_formats: List[str] = []
        if req.format_distribution:
            for fmt_id, cnt in req.format_distribution.items():
                if fmt_id in ALL_FORMATS and int(cnt) > 0:
                    requested_formats.extend([fmt_id] * int(cnt))
        if not requested_formats:
            non_code = ["single_mcq", "multi_mcq", "fill_blank", "matching", "true_false", "descriptive"]
            if "mixed" in req.question_formats:
                requested_formats = [non_code[i % len(non_code)] for i in range(req.num_questions)]
            else:
                valid = [f for f in req.question_formats if f in ALL_FORMATS] or ["single_mcq"]
                requested_formats = [valid[i % len(valid)] for i in range(req.num_questions)]

        # Enforce source-grounding for coding/debugging formats
        has_code_signals = bool(re.search(r"\b(def |class |function |import |SELECT |for |while |return )\b", source_text))
        if any(f in ("coding", "debugging") for f in requested_formats) and not has_code_signals:
            raise ValueError(
                "The selected study material does not appear to contain code examples or programming syntax "
                "to support coding/debugging questions. Choose conceptual formats instead."
            )

        questions = self._build_source_questions(doc, chosen_chs, requested_formats, req)

        attempt_doc = {
            "user_id": user_id,
            "subject": f"Notes: {doc['filename'][:40]}",
            "topic": ", ".join(req.selected_topics[:3]) if req.selected_topics else (chosen_chs[0]["title"][:40] if chosen_chs else "Notes"),
            "difficulty": req.difficulty if req.difficulty != "Mixed" else "Medium",
            "mode": req.mode.value,
            "negative_marking": req.negative_marking,
            "time_limit_minutes": req.time_limit_minutes,
            "programming_language": req.programming_language,
            "question_formats": requested_formats,
            "source_document_id": doc["id"],
            "source_document_name": doc["filename"],
            "selected_chapters": [c["title"] for c in chosen_chs],
            "status": "in_progress",
            "questions": questions,
            "answers": {},
            "marked_for_review": [],
            "checked_results": {},
            "results": None,
            "started_at": utc_now(),
            "completed_at": None,
        }
        res = get_collection("arena_attempts").insert_one(attempt_doc)
        attempt_doc["_id"] = res.inserted_id
        serialized = serialize_doc(attempt_doc)
        assert serialized is not None
        return arena_service._mask_attempt_for_client(serialized)

    def _build_source_questions(
        self,
        doc: Dict[str, Any],
        chapters: List[Dict[str, Any]],
        formats: List[str],
        req: NotesQuizGenerateRequest,
    ) -> List[Dict[str, Any]]:
        if not gemini_service.is_mock:
            try:
                ctx = "\n\n".join(
                    f"[Chapter: {c['title']} | Page {c['page_number']}]\n{c['text'][:2500]}"
                    for c in chapters[:5]
                )
                sys_inst = (
                    "Generate practice questions STRICTLY from the provided source notes. "
                    "Do NOT introduce external facts not present in the notes. "
                    "Include chapter, page_number, and source_excerpt for every question."
                )
                prompt = (
                    f"Difficulty: {req.difficulty}\nTopics: {json.dumps(req.selected_topics)}\n"
                    f"Formats in order: {json.dumps(formats)}\n\nSOURCE NOTES:\n{ctx[:14000]}"
                )
                ai_res = gemini_service._generate_structured(prompt, _SourceQuestionListAI, sys_inst, temperature=0.2)
                if len(ai_res.questions) >= len(formats):
                    out: List[Dict[str, Any]] = []
                    for i, raw in enumerate(ai_res.questions[: len(formats)]):
                        raw["id"] = f"nq_{uuid.uuid4().hex[:8]}"
                        raw["question_number"] = i + 1
                        raw["source_document_id"] = doc["id"]
                        raw.setdefault("chapter", chapters[i % len(chapters)]["title"])
                        raw.setdefault("page_number", chapters[i % len(chapters)]["page_number"])
                        out.append(raw)
                    return out
            except Exception as exc:
                logger.warning("Gemini Notes-to-Quiz fallback triggered: %s", exc)

        # Deterministic source-grounded question builder (MOCK_AI=true or fallback)
        questions: List[Dict[str, Any]] = []
        for idx, qtype in enumerate(formats, start=1):
            ch = chapters[(idx - 1) % len(chapters)]
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", ch.get("text", "")) if len(s.strip()) >= 25]
            excerpt = sentences[(idx - 1) % len(sentences)] if sentences else ch.get("preview", ch["title"])
            topic_lbl = (req.selected_topics[0] if req.selected_topics else (ch.get("topics") or [ch["title"]])[0])

            base = {
                "id": f"nq_{idx}_{uuid.uuid4().hex[:6]}",
                "question_number": idx,
                "question_type": qtype,
                "topic": topic_lbl,
                "difficulty": req.difficulty if req.difficulty != "Mixed" else ["Easy", "Medium", "Hard"][(idx - 1) % 3],
                "source_document_id": doc["id"],
                "chapter": ch["title"],
                "page_number": ch["page_number"],
                "source_excerpt": excerpt[:220],
                "concept_tag": f"{ch['title']} (Page {ch['page_number']})",
            }

            if qtype == "single_mcq":
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}', p.{ch['page_number']}] Which statement matches your uploaded notes?",
                    "options": [
                        excerpt[:140],
                        "This concept is unrelated to the uploaded section.",
                        "The document states the exact opposite of this claim.",
                        "No supporting statement exists in this chapter.",
                    ],
                    "correct_answer": excerpt[:140],
                    "explanation": f"Directly supported by {ch['title']} (Page {ch['page_number']}): \"{excerpt[:160]}\"",
                })
            elif qtype == "multi_mcq":
                t_list = ch.get("topics") or [ch["title"]]
                opt1 = f"Covers {t_list[0]} in {ch['title']}"
                opt2 = f"Located on Page {ch['page_number']} of {doc['filename']}"
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}'] Select ALL statements supported by this section:",
                    "options": [opt1, opt2, "Requires external unverified assumptions"],
                    "correct_answer": [opt1, opt2],
                    "explanation": f"Both selected facts come directly from {ch['title']} (Page {ch['page_number']}).",
                })
            elif qtype == "fill_blank":
                tokens = [w for w in re.findall(r"\b[A-Za-z]{4,16}\b", excerpt)]
                ans_word = tokens[-1] if tokens else ch["title"].split()[0]
                blanked = excerpt.replace(ans_word, "____", 1) if ans_word in excerpt else f"{ch['title']}: ____"
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}', p.{ch['page_number']}] Fill in the blank: {blanked}",
                    "accepted_answers": [ans_word.lower()],
                    "correct_answer": ans_word,
                    "explanation": f"From source excerpt: \"{excerpt[:160]}\"",
                })
            elif qtype == "matching":
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}'] Match the section elements from your notes:",
                    "left_items": ["Section Title", "Primary Topic"],
                    "right_items": [topic_lbl, ch["title"]],
                    "correct_pairs": {"Section Title": ch["title"], "Primary Topic": topic_lbl},
                    "correct_answer": {"Section Title": ch["title"], "Primary Topic": topic_lbl},
                    "explanation": f"Verified against section '{ch['title']}' (Page {ch['page_number']}).",
                })
            elif qtype == "true_false":
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}', p.{ch['page_number']}] True or False: Your notes state — \"{excerpt[:140]}\"",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                    "explanation": f"Verified directly in {ch['title']} (Page {ch['page_number']}).",
                })
            elif qtype == "descriptive":
                kws = [w.lower() for w in re.findall(r"\b[A-Za-z]{4,16}\b", excerpt)][:5] or [topic_lbl.lower()]
                questions.append({
                    **base,
                    "question_text": f"[From '{ch['title']}', p.{ch['page_number']}] Summarize the key idea regarding {topic_lbl} based on your notes.",
                    "rubric_keywords": kws,
                    "correct_answer": excerpt,
                    "explanation": f"Reference excerpt ({ch['title']}, Page {ch['page_number']}): {excerpt}",
                })
            else:
                # coding / debugging when source genuinely has code signals
                questions.append({
                    **base,
                    "language": req.programming_language,
                    "question_text": f"[From '{ch['title']}'] Implement/verify the logic referenced in your notes (read space-separated ints from stdin and print their sum).",
                    "starter_code": "import sys\nnums = list(map(int, sys.stdin.read().split()))\nprint(sum(nums))\n",
                    "test_cases": [
                        {"input_data": "2 3\n", "expected_output": "5", "is_hidden": False},
                        {"input_data": "10 -2\n", "expected_output": "8", "is_hidden": True},
                    ],
                    "correct_answer": "print(sum(nums))",
                    "explanation": f"Grounded in code section '{ch['title']}' (Page {ch['page_number']}).",
                })

        return questions

    # ── Validated PDF Report for Notes Quiz Attempt ────────────────────────
    def export_attempt_pdf(self, user_id: str, attempt_id: str) -> bytes:
        att = arena_service.get_attempt(user_id, attempt_id)
        if not att:
            raise KeyError("Quiz attempt not found.")
        if att.get("status") != "completed" or not att.get("results"):
            raise ValueError("Complete and submit the quiz before exporting the PDF report.")

        res = att["results"]
        buf = io.BytesIO()
        pdf = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("NTitle", parent=styles["Heading1"], fontSize=17, textColor=colors.HexColor("#18181B"), spaceAfter=6)
        h2 = ParagraphStyle("NH2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#4F46E5"), spaceBefore=10, spaceAfter=4)
        body = ParagraphStyle("NBody", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=colors.HexColor("#27272A"))

        elements: List[Any] = [
            Paragraph("TalentIQ — Notes & Document Quiz Report", h1),
            Paragraph(
                f"<b>Document:</b> {_xml_esc(att.get('source_document_name', att.get('subject', 'Notes')))} | "
                f"<b>Chapters:</b> {_xml_esc(', '.join(att.get('selected_chapters', [])) or 'All')}<br/>"
                f"<b>Mode:</b> {_xml_esc(att.get('mode', 'learning').title())} | "
                f"<b>Difficulty:</b> {_xml_esc(att.get('difficulty', 'Medium'))} | "
                f"<b>Score:</b> {res.get('total_score', 0):.2f} / {res.get('max_score', 0):.0f} ({res.get('percentage', 0):.1f}%)",
                body,
            ),
            Spacer(1, 10),
        ]

        topic_bd = res.get("topic_breakdown") or {}
        if topic_bd:
            elements.append(Paragraph("Topic-Wise Performance", h2))
            for tp, vals in topic_bd.items():
                elements.append(Paragraph(f"• <b>{_xml_esc(tp)}:</b> {vals['score']:.2f} / {vals['max']:.0f}", body))

        elements.append(Paragraph("Questions, Answers & Source References", h2))
        q_map = {q["id"]: q for q in att.get("questions", [])}
        for idx, qr in enumerate(res.get("question_results", []), start=1):
            q_obj = q_map.get(qr["question_id"], {})
            src_ref = f"{q_obj.get('chapter', 'N/A')} (Page {q_obj.get('page_number', 'N/A')})"
            elements.append(
                Paragraph(
                    f"<b>Q{idx} [{_xml_esc(qr['question_type'])}] — Score {qr['score']}/{qr['max_score']}:</b> "
                    f"{_xml_esc(q_obj.get('question_text', ''))}",
                    body,
                )
            )
            elements.append(
                Paragraph(
                    f"<i>Your Answer:</i> {_xml_esc(qr.get('user_answer'))} | "
                    f"<i>Correct:</i> {_xml_esc(qr.get('correct_answer'))}<br/>"
                    f"<i>Source:</i> {_xml_esc(src_ref)}<br/>"
                    f"<i>Explanation:</i> {_xml_esc(qr.get('explanation', ''))}",
                    body,
                )
            )
            elements.append(Spacer(1, 6))

        pdf.build(elements)
        buf.seek(0)
        out = buf.read()
        if not out.startswith(b"%PDF") or len(out) < 100:
            raise ValueError("Generated PDF failed validation.")
        return out


notes_service = NotesService()
