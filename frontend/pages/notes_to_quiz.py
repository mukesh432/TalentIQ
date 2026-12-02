import html
from typing import Any, Dict, List
import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import (
    render_empty_state,
    render_error_message,
    render_kpi_card,
    render_page_header,
    render_pills,
)


def render_notes_to_quiz_page(token: str) -> None:
    render_page_header(
        "AI Notes & Document to Quiz Studio",
        "Upload PDF, DOCX, or TXT study notes and generate source-grounded assessments in Learning or Exam Mode.",
        badge="Notes Studio",
    )

    tabs = st.tabs(["📄 Upload & Library", "🎯 Chapters & Quiz Config", "📊 Notes Quiz History & PDF"])

    # ── TAB 1: Document Upload & Library ───────────────────────────────────
    with tabs[0]:
        uploaded = st.file_uploader(
            "Upload Study Notes (PDF, DOCX, TXT — Max 10 MB)",
            type=["pdf", "docx", "txt"],
            key="notes_uploader",
        )
        if uploaded is not None:
            st.caption(f"Selected: **{uploaded.name}** ({len(uploaded.getvalue()) / 1024:.1f} KB)")
            if st.button("Process & Extract Chapters", type="primary", key="notes_upload_btn"):
                ext = uploaded.name.lower().rsplit(".", 1)[-1]
                mime_map = {
                    "pdf": "application/pdf",
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "txt": "text/plain",
                }
                with st.spinner("Extracting text, page boundaries, and chapters..."):
                    try:
                        doc = api_client.upload_study_document(
                            token, uploaded.name, uploaded.getvalue(), mime_map.get(ext, "application/octet-stream")
                        )
                        st.session_state["active_note_doc_id"] = doc["id"]
                        st.toast("Study document processed!", icon="📄")
                        st.rerun()
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Document Processing Failed")

        try:
            docs = api_client.list_study_documents(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load study documents")
            docs = []

        if not docs:
            render_empty_state(
                "No Study Documents Uploaded",
                "Upload your lecture notes, textbooks, or technical PDFs above to generate source-grounded quizzes.",
            )
        else:
            st.markdown("#### Saved Document Library")
            for d in docs:
                did = d["id"]
                dc1, dc2, dc3 = st.columns([3.5, 1, 1])
                with dc1:
                    st.markdown(
                        f"""
                        <div class="tiq-card" style="padding:0.75rem 1rem; margin-bottom:0.45rem;">
                            <strong>{html.escape(d['filename'])}</strong> ({html.escape(d['file_type'].upper())} • {d.get('page_count', 1)} page(s))<br>
                            <span style="font-size:0.8rem; color:var(--text-muted);">
                                {len(d.get('chapters', []))} chapters • {d.get('char_count', 0)} chars • {html.escape(str(d.get('uploaded_at', ''))[:16])}
                            </span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with dc2:
                    if st.button("Select", key=f"note_sel_{did}", use_container_width=True):
                        st.session_state["active_note_doc_id"] = did
                        st.toast(f"Selected {d['filename']}", icon="✅")
                with dc3:
                    if st.button("Delete", key=f"note_del_{did}", use_container_width=True):
                        try:
                            api_client.delete_study_document(token, did)
                            if st.session_state.get("active_note_doc_id") == did:
                                st.session_state.pop("active_note_doc_id", None)
                            st.rerun()
                        except ApiClientError as exc:
                            render_error_message(str(exc), title="Delete failed")

    # ── TAB 2: Chapters, Topics & Quiz Config ──────────────────────────────
    with tabs[1]:
        try:
            docs = api_client.list_study_documents(token)
        except ApiClientError:
            docs = []

        if not docs:
            render_empty_state("No Document Selected", "Upload a PDF, DOCX, or TXT document in Tab 1 first.", use_illustration=False)
        else:
            doc_map = {f"{d['filename']} ({len(d.get('chapters', []))} chapters)": d for d in docs}
            labels = list(doc_map.keys())
            pre_id = st.session_state.get("active_note_doc_id")
            def_idx = next((i for i, k in enumerate(labels) if doc_map[k]["id"] == pre_id), 0)
            chosen_lbl = st.selectbox("Source Study Document", labels, index=def_idx, key="notes_cfg_doc")
            active_doc = doc_map[chosen_lbl]
            st.session_state["active_note_doc_id"] = active_doc["id"]

            k1, k2, k3 = st.columns(3)
            with k1:
                render_kpi_card("Pages", str(active_doc.get("page_count", 1)), "Extracted pages", icon="📑")
            with k2:
                render_kpi_card("Chapters / Sections", str(len(active_doc.get("chapters", []))), "Detected sections", icon="📚")
            with k3:
                render_kpi_card("Definitions / Examples", f"{active_doc.get('definitions_count', 0)} / {active_doc.get('examples_count', 0)}", "Detected signals", icon="💡")

            with st.expander("Extracted Text Preview", expanded=False):
                st.text_area("Preview", value=active_doc.get("raw_text_preview", ""), height=160, disabled=True, label_visibility="collapsed")

            chapters = active_doc.get("chapters", [])
            ch_titles = [c["title"] for c in chapters]
            sel_all = st.checkbox("Select All Chapters", value=True, key="notes_sel_all_ch")
            selected_chapters = ch_titles if sel_all else st.multiselect("Choose Chapters", ch_titles, default=ch_titles[:1])

            detected_topics = active_doc.get("detected_topics", [])
            selected_topics = st.multiselect("Detected Topics (Optional)", detected_topics)
            manual_topic = st.text_input("Or Enter Manual Topic Focus (Optional)", placeholder="e.g., Normalization, Backpropagation")
            if manual_topic.strip():
                selected_topics = list(selected_topics) + [manual_topic.strip()]

            c1, c2, c3 = st.columns(3)
            with c1:
                difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard", "Mixed"], index=1, key="notes_diff")
                mode_lbl = st.radio("Mode", ["Learning Mode", "Exam Mode"], horizontal=True, key="notes_mode")
                mode = "exam" if mode_lbl == "Exam Mode" else "learning"
            with c2:
                q_choice = st.selectbox("Number of Questions", ["5", "10", "15", "20", "Custom"], key="notes_q_cnt")
                num_questions = int(st.number_input("Custom Count", 1, 30, 6)) if q_choice == "Custom" else int(q_choice)
                time_limit = int(st.slider("Time Limit (Minutes)", 5, 90, 15, step=5, key="notes_time"))
            with c3:
                neg_mark = st.checkbox("Negative Marking (-0.25)", value=False, key="notes_neg")
                prog_lang = st.selectbox("Coding Language (if code in notes)", ["python", "javascript", "java", "cpp"], key="notes_lang")

            fmt_map = {
                "Mixed (Conceptual)": "mixed",
                "Single-Correct MCQ": "single_mcq",
                "Multiple-Select MCQ": "multi_mcq",
                "Fill in the Blanks": "fill_blank",
                "Matching": "matching",
                "True / False": "true_false",
                "Descriptive": "descriptive",
                "Coding (if code in notes)": "coding",
                "Debugging (if code in notes)": "debugging",
            }
            chosen_fmt_labels = st.multiselect("Question Formats", list(fmt_map.keys()), default=["Mixed (Conceptual)"], key="notes_fmts")
            api_fmts = [fmt_map[f] for f in chosen_fmt_labels] if chosen_fmt_labels else ["mixed"]

            use_dist = st.checkbox("Customize Exact Question Distribution", value=False, key="notes_use_dist")
            dist_dict = None
            if use_dist:
                d1, d2, d3, d4, d5 = st.columns(5)
                dist_dict = {
                    "single_mcq": int(d1.number_input("MCQ", 0, 30, min(num_questions, 2))),
                    "fill_blank": int(d2.number_input("Fill Blank", 0, 30, 1 if num_questions >= 3 else 0)),
                    "matching": int(d3.number_input("Matching", 0, 30, 1 if num_questions >= 4 else 0)),
                    "true_false": int(d4.number_input("True/False", 0, 30, 1 if num_questions >= 5 else 0)),
                    "descriptive": int(d5.number_input("Descriptive", 0, 30, max(0, num_questions - 5))),
                }
                dist_sum = sum(dist_dict.values())
                if dist_sum != num_questions:
                    st.warning(f"Distribution sum ({dist_sum}) must equal total questions ({num_questions}).")

            if st.button("🚀 Generate Quiz from Notes", type="primary", use_container_width=True, key="notes_gen_quiz"):
                with st.spinner("Generating source-grounded quiz..."):
                    try:
                        att = api_client.generate_notes_quiz(
                            token,
                            {
                                "document_id": active_doc["id"],
                                "selected_chapters": selected_chapters,
                                "selected_topics": selected_topics,
                                "difficulty": difficulty,
                                "num_questions": num_questions,
                                "question_formats": api_fmts,
                                "format_distribution": dist_dict,
                                "mode": mode,
                                "time_limit_minutes": time_limit,
                                "negative_marking": neg_mark,
                                "programming_language": prog_lang,
                            },
                        )
                        st.session_state["active_arena_attempt"] = att
                        st.session_state["arena_q_idx"] = 0
                        st.session_state["nav_page"] = "AI Practice Arena"
                        st.toast("Source-grounded quiz ready in AI Practice Arena!", icon="⚡")
                        st.rerun()
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Quiz Generation Failed")

    # ── TAB 3: Notes Quiz History & PDF Reports ────────────────────────────
    with tabs[2]:
        try:
            all_attempts = api_client.list_arena_attempts(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load quiz history")
            all_attempts = []

        note_attempts = [a for a in all_attempts if a.get("source_document_id")]
        if not note_attempts:
            render_empty_state("No Notes Quizzes Yet", "Generate and complete a quiz from your notes to view results and download PDF reports.", use_illustration=False)
        else:
            for att in note_attempts[:15]:
                aid = att["id"]
                res = att.get("results") or {}
                score_str = f"{res.get('percentage', 0):.1f}%" if att.get("status") == "completed" else "In Progress"
                hc1, hc2, hc3 = st.columns([3.2, 1, 1.2])
                with hc1:
                    st.markdown(
                        f"""
                        <div class="tiq-card" style="padding:0.75rem 1rem; margin-bottom:0.45rem;">
                            <strong>{html.escape(att.get('source_document_name', att.get('subject', 'Notes')))}</strong><br>
                            <span style="font-size:0.8rem; color:var(--text-muted);">
                                {html.escape(att.get('mode', 'learning').title())} • {html.escape(att.get('difficulty', 'Medium'))} • {html.escape(score_str)}
                            </span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with hc2:
                    if st.button("Open", key=f"nq_open_{aid}", use_container_width=True):
                        try:
                            st.session_state["active_arena_attempt"] = api_client.get_arena_attempt(token, aid)
                            st.session_state["arena_q_idx"] = 0
                            st.session_state["nav_page"] = "AI Practice Arena"
                            st.rerun()
                        except ApiClientError as exc:
                            render_error_message(str(exc), title="Open failed")
                with hc3:
                    if att.get("status") == "completed":
                        if st.button("Prepare PDF", key=f"nq_pdf_{aid}", use_container_width=True):
                            try:
                                st.session_state[f"nq_pdf_bytes_{aid}"] = api_client.download_notes_quiz_pdf(token, aid)
                            except ApiClientError as exc:
                                render_error_message(str(exc), title="PDF failed")
                        if st.session_state.get(f"nq_pdf_bytes_{aid}"):
                            st.download_button(
                                "⬇️ PDF",
                                data=st.session_state[f"nq_pdf_bytes_{aid}"],
                                file_name=f"TalentIQ_Notes_Quiz_{aid}.pdf",
                                mime="application/pdf",
                                key=f"nq_dl_{aid}",
                                use_container_width=True,
                            )


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_notes_to_quiz_page, "Notes to Quiz")
