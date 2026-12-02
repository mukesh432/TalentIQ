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


_TEMPLATES = [
    "Fresher",
    "Software Developer",
    "Data Scientist",
    "AI/ML Engineer",
    "Experienced Professional",
]


def render_resume_studio_page(token: str) -> None:
    render_page_header(
        "Resume Intelligence Studio",
        "Analyze resume quality, review estimated ATS compatibility, match job descriptions, edit improvements, and export PDF/DOCX.",
        badge="AI Studio",
    )

    # ── 1. Upload / Replace Resume ─────────────────────────────────────────
    with st.expander("Upload or Replace Resume (PDF / DOCX)", expanded=False):
        uploaded = st.file_uploader("Drag and drop your resume (Max 5 MB)", type=["pdf", "docx"], key="studio_uploader")
        if uploaded is not None:
            if st.button("Upload & Analyze in Studio", type="primary", key="studio_upload_btn"):
                mime = (
                    "application/pdf"
                    if uploaded.name.lower().endswith(".pdf")
                    else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
                with st.spinner("Extracting text and running AI analysis..."):
                    try:
                        res = api_client.upload_resume(token, uploaded.name, uploaded.getvalue(), mime)
                        st.session_state["selected_resume_id"] = res["id"]
                        st.toast("Resume uploaded and analyzed!", icon="📄")
                        st.rerun()
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Upload Failed")

    try:
        resumes = api_client.list_resumes(token)
    except ApiClientError as exc:
        render_error_message(str(exc), title="Could not load resumes")
        return

    if not resumes:
        render_empty_state(
            "No Resume Uploaded Yet",
            "Upload a PDF or DOCX resume above to unlock quality scoring, ATS compatibility checks, JD matching, and PDF/DOCX export.",
        )
        return

    res_map = {
        f"{r['filename']} ({str(r.get('uploaded_at', ''))[:16].replace('T', ' ')})": r["id"]
        for r in resumes
    }
    labels = list(res_map.keys())
    pre_id = st.session_state.get("selected_resume_id")
    default_idx = next((i for i, lbl in enumerate(labels) if res_map[lbl] == pre_id), 0)
    chosen_lbl = st.selectbox("Active Resume", labels, index=default_idx, key="studio_active_resume")
    resume_id = res_map[chosen_lbl]
    st.session_state["selected_resume_id"] = resume_id

    try:
        studio = api_client.get_resume_studio(token, resume_id)
    except ApiClientError as exc:
        render_error_message(str(exc), title="Studio Load Error")
        return

    resume_doc = studio.get("resume", {})
    analysis = resume_doc.get("analysis", {})
    quality = studio.get("quality_report", {})
    ats = studio.get("ats_assessment", {})
    improvements = studio.get("improvements", [])
    versions = studio.get("versions", [])
    extracted_text = studio.get("extracted_text", "")

    # ── Top KPIs ───────────────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Quality Score", f"{quality.get('overall_score', 0):.1f} / 100", "10-point transparent rubric", icon="📊")
    with k2:
        render_kpi_card("Est. ATS Compatibility", f"{ats.get('estimated_score', 0):.1f} / 100", ats.get("assessment_label", ""), icon="🔍")
    with k3:
        render_kpi_card("Detected Skills", str(len(analysis.get("technical_skills", []))), "Extracted from text", icon="⚡")
    with k4:
        render_kpi_card("Saved Versions", str(len(versions)), "Non-destructive drafts", icon="🕒")

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    tabs = st.tabs([
        "📊 Quality & ATS",
        "🎯 Job Match",
        "✏️ Before / After Editor",
        "📤 Templates & Export",
        "🕒 Versions & Interview",
    ])

    # ── TAB 1: Quality & ATS ───────────────────────────────────────────────
    with tabs[0]:
        st.caption(quality.get("methodology_note", ""))
        sec_scores = quality.get("section_scores", [])
        for i in range(0, len(sec_scores), 2):
            cols = st.columns(2)
            for j, col in enumerate(cols):
                if i + j >= len(sec_scores):
                    continue
                sec = sec_scores[i + j]
                with col:
                    st.markdown(
                        f"""
                        <div class="tiq-card" style="padding:0.95rem 1.1rem; margin-bottom:0.65rem;">
                            <div style="display:flex; justify-content:space-between; align-items:center;">
                                <strong>{html.escape(sec['section_name'])}</strong>
                                <span class="tiq-badge" style="margin:0;">{sec['score']:.1f} / {sec['max_score']:.0f}</span>
                            </div>
                            <div style="font-size:0.8rem; color:var(--secondary); margin-top:0.25rem;">Evidence: {html.escape(sec['evidence'])}</div>
                            <div style="font-size:0.84rem; color:var(--text-muted); margin-top:0.25rem;">{html.escape(sec['explanation'])}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        st.markdown("#### Estimated ATS Compatibility Review")
        st.info(ats.get("disclaimer", "Estimated compatibility assessment only."))
        for chk in ats.get("checks", []):
            badge_cls = "tiq-badge-success" if chk["status"] == "pass" else ("tiq-badge-warning" if chk["status"] == "warning" else "tiq-badge-error")
            st.markdown(
                f"""
                <div class="tiq-card" style="padding:0.7rem 1rem; margin-bottom:0.45rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
                    <div><strong>{html.escape(chk['check_name'])}</strong><br><span style="font-size:0.84rem; color:var(--text-muted);">{html.escape(chk['detail'])}</span></div>
                    <span class="tiq-badge {badge_cls}" style="margin:0;">{html.escape(chk['status'].upper())}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with st.expander("Extracted Resume Text Preview", expanded=False):
            st.text_area("Extracted Text", value=extracted_text, height=220, disabled=True, label_visibility="collapsed")

    # ── TAB 2: Job Description Matching ────────────────────────────────────
    with tabs[1]:
        st.markdown("#### Compare Resume Against Target Job Description")
        jd_file = st.file_uploader("Upload JD (.txt) or paste below", type=["txt"], key="studio_jd_file")
        jd_default = jd_file.getvalue().decode("utf-8", errors="ignore") if jd_file else ""
        jd_text = st.text_area(
            "Paste Job Description",
            value=jd_default,
            height=160,
            placeholder="Paste the job requirements, skills, and responsibilities here...",
            key="studio_jd_text",
        )
        if st.button("Analyze Job Match", type="primary", key="studio_match_btn"):
            if len(jd_text.strip()) < 20:
                st.warning("Please provide at least 20 characters of job description text.")
            else:
                try:
                    match_res = api_client.match_resume_jd(token, resume_id, jd_text.strip())
                    st.session_state[f"jd_match_{resume_id}"] = match_res
                except ApiClientError as exc:
                    render_error_message(str(exc), title="JD Match Failed")

        match_res = st.session_state.get(f"jd_match_{resume_id}")
        if match_res:
            st.metric("Estimated Match Score", f"{match_res.get('match_score', 0):.1f} / 100")
            st.caption(match_res.get("criteria_note", ""))
            mc1, mc2 = st.columns(2)
            with mc1:
                st.markdown("**Matched Skills**")
                render_pills(match_res.get("matched_skills", []), empty_text="No exact keyword matches found.")
                st.markdown("**Partially Matched**")
                render_pills(match_res.get("partially_matched_skills", []), empty_text="None")
            with mc2:
                st.markdown("**Missing Skills (Add only if genuinely possessed)**")
                render_pills(match_res.get("missing_skills", []), empty_text="No missing JD skills detected.")
                st.markdown("**Relevant Projects**")
                for proj in match_res.get("relevant_projects", []):
                    st.caption(f"• {proj}")
            st.info(match_res.get("experience_alignment", ""))
            for sug in match_res.get("suggested_improvements", []):
                st.write(f"• {sug}")

    # ── TAB 3: Interactive Before/After Editor ─────────────────────────────
    with tabs[2]:
        st.markdown("#### Interactive Before / After Improvement Editor")
        st.caption("Edit suggestions before accepting. Original resume data is never overwritten.")
        decision_key = f"imp_decisions_{resume_id}"
        if decision_key not in st.session_state:
            st.session_state[decision_key] = {}
        decisions: Dict[str, Dict[str, Any]] = st.session_state[decision_key]

        for imp in improvements:
            iid = imp["id"]
            with st.expander(f"{imp['section']} — Recommended Improvement", expanded=True):
                b1, b2 = st.columns(2)
                with b1:
                    st.markdown("**Before (Original)**")
                    st.text_area("Original", value=imp["original_text"], height=100, disabled=True, key=f"orig_{resume_id}_{iid}")
                with b2:
                    st.markdown("**After (Editable Suggestion)**")
                    edited = st.text_area(
                        "Improved",
                        value=decisions.get(iid, {}).get("suggested_text", imp["suggested_text"]),
                        height=100,
                        key=f"edit_{resume_id}_{iid}",
                    )
                st.caption(f"**Why:** {imp['reason']}")
                if imp.get("metric_prompt"):
                    st.warning(imp["metric_prompt"])

                a_col, r_col, s_col = st.columns([1, 1, 2])
                with a_col:
                    if st.button("✅ Accept", key=f"acc_{resume_id}_{iid}", use_container_width=True):
                        decisions[iid] = {"section": imp["section"], "suggested_text": edited, "status": "accepted"}
                        st.session_state[decision_key] = decisions
                with r_col:
                    if st.button("❌ Reject", key=f"rej_{resume_id}_{iid}", use_container_width=True):
                        decisions[iid] = {"section": imp["section"], "suggested_text": imp["original_text"], "status": "rejected"}
                        st.session_state[decision_key] = decisions
                with s_col:
                    curr_status = decisions.get(iid, {}).get("status", "pending")
                    st.caption(f"Status: **{curr_status.upper()}**")

    # ── TAB 4: Templates & Export ──────────────────────────────────────────
    with tabs[3]:
        st.markdown("#### Professional Resume Templates & Export")
        template = st.selectbox("Select Layout Template", _TEMPLATES, index=1, key="studio_template")
        accepted_list = [
            v for v in st.session_state.get(f"imp_decisions_{resume_id}", {}).values()
            if v.get("status") == "accepted"
        ]
        export_payload = {
            "template": template,
            "accepted_improvements": accepted_list,
        }
        e1, e2 = st.columns(2)
        with e1:
            if st.button("Generate PDF Export", type="primary", use_container_width=True, key="studio_gen_pdf"):
                try:
                    pdf_bytes = api_client.export_resume_file(token, resume_id, "pdf", export_payload)
                    st.session_state[f"export_pdf_{resume_id}"] = pdf_bytes
                except ApiClientError as exc:
                    render_error_message(str(exc), title="PDF Export Error")
            if st.session_state.get(f"export_pdf_{resume_id}"):
                st.download_button(
                    "⬇️ Download Revised PDF",
                    data=st.session_state[f"export_pdf_{resume_id}"],
                    file_name=f"TalentIQ_Resume_{template.replace(' ', '_')}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
        with e2:
            if st.button("Generate DOCX Export", type="primary", use_container_width=True, key="studio_gen_docx"):
                try:
                    docx_bytes = api_client.export_resume_file(token, resume_id, "docx", export_payload)
                    st.session_state[f"export_docx_{resume_id}"] = docx_bytes
                except ApiClientError as exc:
                    render_error_message(str(exc), title="DOCX Export Error")
            if st.session_state.get(f"export_docx_{resume_id}"):
                st.download_button(
                    "⬇️ Download Revised DOCX",
                    data=st.session_state[f"export_docx_{resume_id}"],
                    file_name=f"TalentIQ_Resume_{template.replace(' ', '_')}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                )

    # ── TAB 5: Version History & Resume-Based Interview ────────────────────
    with tabs[4]:
        st.markdown("#### Resume Version History")
        v_label = st.text_input("Version Label", value="Tailored Draft", key="studio_ver_label")
        if st.button("💾 Save Current Draft Snapshot", key="studio_save_ver"):
            accepted_list = [
                v for v in st.session_state.get(f"imp_decisions_{resume_id}", {}).values()
                if v.get("status") == "accepted"
            ]
            try:
                api_client.save_resume_version(
                    token,
                    resume_id,
                    {
                        "label": v_label.strip() or "Revised Draft",
                        "template": st.session_state.get("studio_template", "Software Developer"),
                        "summary": analysis.get("candidate_summary", ""),
                        "accepted_improvements": accepted_list,
                    },
                )
                st.toast("Version snapshot saved!", icon="💾")
                st.rerun()
            except ApiClientError as exc:
                render_error_message(str(exc), title="Could not save version")

        if versions:
            for ver in reversed(versions):
                st.markdown(
                    f"""
                    <div class="tiq-card" style="padding:0.75rem 1rem; margin-bottom:0.45rem; display:flex; justify-content:space-between; align-items:center;">
                        <div><strong>{html.escape(ver.get('label', 'Draft'))}</strong> • {html.escape(ver.get('template', ''))}<br>
                        <span style="font-size:0.78rem; color:var(--text-muted);">{html.escape(str(ver.get('saved_at', ''))[:19])} • {len(ver.get('accepted_improvements', []))} accepted edits</span></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No saved draft versions yet. Save a snapshot above to track revisions.")

        st.markdown("---")
        st.markdown("#### Resume-Based Interview Questions & Practice")
        for q in analysis.get("likely_interview_questions", []):
            st.markdown(f"• {q}")
        if st.button("🎙️ Start Resume-Based Mock Interview", type="primary", use_container_width=True, key="studio_start_int"):
            st.session_state["selected_resume_id"] = resume_id
            st.session_state["preset_interview_type"] = "Project-Based"
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_resume_studio_page, "Resume Intelligence Studio")
