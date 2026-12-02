from datetime import datetime, timezone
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
    render_skeleton_cards,
)
from frontend.components.charts import (
    render_comparison_bar_chart,
    render_hr_vs_technical_chart,
    render_skill_radar_chart,
    render_weekly_progress_chart,
)


def _safe_list(fn, token: str) -> List[Dict[str, Any]]:
    try:
        data = fn(token)
        return data if isinstance(data, list) else []
    except ApiClientError:
        return []


def render_dashboard_page(token: str) -> None:
    render_page_header(
        "Candidate Performance Dashboard",
        "Real-time analytics persisted in MongoDB Atlas across all your mock interviews.",
        badge="Live Analytics",
        badge_variant="success",
    )

    loader = st.empty()
    with loader.container():
        render_skeleton_cards(4)

    try:
        analytics = api_client.get_dashboard_analytics(token)
    except ApiClientError as exc:
        loader.empty()
        render_error_message(
            f"{exc} Verify that the FastAPI backend and MongoDB Atlas are reachable.",
            title="Analytics Unavailable",
        )
        return

    sessions = _safe_list(api_client.list_interviews, token)
    resumes = _safe_list(api_client.list_resumes, token)
    reports = _safe_list(api_client.list_reports, token)
    loader.empty()

    user_name = html.escape(str(st.session_state.get("user_name", "Candidate")))
    in_progress = next((s for s in sessions if s.get("status") == "in_progress"), None)

    # ── Welcome Hero Section ───────────────────────────────────────────────
    st.markdown(
        f"""
        <div class="tiq-card" style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:1rem;">
            <div>
                <h3 style="margin:0; font-size:1.3rem;">Welcome back, {user_name}</h3>
                <p style="margin:0.25rem 0 0 0; color:var(--text-muted); font-size:0.92rem;">
                    Your journey to interview success continues.
                </p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    w_col1, w_col2, _ = st.columns([1.2, 1.2, 2.6])
    with w_col1:
        if st.button("Start New Interview", type="primary", use_container_width=True, key="dash_cta_new"):
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()
    with w_col2:
        cont_label = "Resume Active Interview" if in_progress else "Continue Practice"
        if st.button(cont_label, use_container_width=True, key="dash_cta_cont"):
            if in_progress:
                try:
                    st.session_state["active_interview"] = api_client.get_interview(token, in_progress["id"])
                except ApiClientError:
                    pass
                st.session_state["nav_page"] = "Live Interview"
            else:
                st.session_state["nav_page"] = "Coding Interview"
            st.rerun()

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    # ── KPI Cards (100% Real DB-Backed) ────────────────────────────────────
    total_int = int(analytics.get("total_interviews", 0))
    completed_int = int(analytics.get("completed_interviews", 0))
    avg_score = float(analytics.get("average_score", 0.0))
    best_score = float(analytics.get("highest_score", 0.0))
    recent = analytics.get("recent_interviews", [])

    # Compute trend strictly from real historical reports if >= 2 exist
    avg_trend = ""
    if len(recent) >= 2:
        delta = float(recent[0].get("overall_score", 0)) - float(recent[1].get("overall_score", 0))
        sign = "+" if delta >= 0 else ""
        avg_trend = f"{sign}{delta:.1f} last"

    # Resume KPI: show numeric score only if backend provides one; otherwise honest status
    if resumes:
        latest_resume = resumes[0]
        analysis = latest_resume.get("analysis", {})
        raw_r_score = analysis.get("ats_score") or analysis.get("resume_score")
        if raw_r_score is not None:
            resume_val = f"{float(raw_r_score):.0f} / 100"
            resume_sub = latest_resume.get("filename", "Latest resume")[:24]
        else:
            skill_cnt = len(analysis.get("technical_skills", []))
            resume_val = "Analyzed"
            resume_sub = f"{skill_cnt} skills detected"
    else:
        resume_val = "Not Uploaded"
        resume_sub = "Upload in Interview Setup"

    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi_card("Total Interviews", str(total_int), "All recorded sessions", icon="🎯")
    with k2:
        render_kpi_card("Completed Interviews", str(completed_int), "With evaluated reports", icon="✅")
    with k3:
        render_kpi_card(
            "Average Score",
            f"{avg_score:.1f} / 100" if completed_int else "—",
            "Across completed rounds" if completed_int else "No completed rounds yet",
            icon="📊",
            trend=avg_trend,
        )

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    k4, k5, k6 = st.columns(3)
    with k4:
        render_kpi_card(
            "Best Interview Score",
            f"{best_score:.1f} / 100" if completed_int else "—",
            "Personal best" if completed_int else "Complete a round to unlock",
            icon="🏆",
        )
    with k5:
        coding_sessions = [s for s in sessions if s.get("interview_type") == "Coding"]
        render_kpi_card(
            "Coding Practice",
            f"{len(coding_sessions)} rounds" if coding_sessions else "Sandbox Ready",
            "Coding interview rounds" if coding_sessions else "No tracked coding history yet",
            icon="💻",
        )
    with k6:
        render_kpi_card("Resume Status", resume_val, resume_sub, icon="📄")

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)

    # ── Quick Actions ──────────────────────────────────────────────────────
    st.markdown("### Quick Actions")
    qa1, qa2, qa3, qa4 = st.columns(4)
    with qa1:
        if st.button("🗣️ Start HR Interview", use_container_width=True, key="qa_hr"):
            st.session_state["preset_interview_type"] = "HR"
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()
    with qa2:
        if st.button("🧠 Start Technical Interview", use_container_width=True, key="qa_tech"):
            st.session_state["preset_interview_type"] = "Technical"
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()
    with qa3:
        if st.button("💻 Start Coding Interview", use_container_width=True, key="qa_code"):
            st.session_state["nav_page"] = "Coding Interview"
            st.rerun()
    with qa4:
        if st.button("📄 Analyze Resume", use_container_width=True, key="qa_res"):
            st.session_state["nav_page"] = "Interview Setup"
            st.rerun()

    st.markdown("<div style='height:0.75rem'></div>", unsafe_allow_html=True)

    # ── Performance Analytics Charts ───────────────────────────────────────
    ana_h1, ana_h2 = st.columns([3, 1.3])
    with ana_h1:
        st.markdown("### Performance Analytics")
    with ana_h2:
        if st.button("Unified Intelligence →", use_container_width=True, key="dash_open_unified"):
            st.session_state["nav_page"] = "Performance Reports"
            st.rerun()
    if completed_int == 0:
        render_empty_state(
            "No Completed Interviews Yet",
            "Complete your first AI Interview to unlock performance trends, HR vs Technical breakdowns, and competency radar charts.",
        )
    else:
        c_left, c_right = st.columns(2)
        with c_left:
            render_weekly_progress_chart(analytics.get("weekly_progress", []))
        with c_right:
            render_skill_radar_chart(analytics)

        c_left2, c_right2 = st.columns(2)
        with c_left2:
            render_hr_vs_technical_chart(analytics)
        with c_right2:
            render_comparison_bar_chart(recent)

    # ── Practice Recommendations & Daily Goals ─────────────────────────────
    rec_col, goal_col = st.columns([1.4, 1])
    with rec_col:
        st.markdown("### Personalized Recommendations")
        weak_skills = [
            m["skill_name"]
            for m in analytics.get("skill_metrics", [])
            if completed_int > 0 and float(m.get("score", 0)) < 70.0
        ]
        resume_gaps: List[str] = []
        if resumes:
            ra = resumes[0].get("analysis", {})
            resume_gaps = list(ra.get("weak_areas", [])) + list(ra.get("missing_technical_concepts", []))

        if weak_skills or resume_gaps or analytics.get("recommended_topics"):
            if weak_skills:
                st.markdown("**Weak Skills (< 70/100)**")
                render_pills(weak_skills)
            if analytics.get("recommended_topics"):
                st.markdown("**Recommended Focus Topics**")
                render_pills(analytics.get("recommended_topics", []))
            if resume_gaps:
                st.markdown("**Resume Skill Gaps**")
                render_pills(resume_gaps[:6])

            # Suggested next step grounded in weakest skill
            if weak_skills:
                weakest = weak_skills[0]
                if "HR" in weakest or "Communication" in weakest:
                    st.info("Suggested Practice: Run a **10-min HR / Behavioral** interview to strengthen delivery.")
                else:
                    st.info(f"Suggested Practice: Focus on **{weakest}** in a Technical or Coding round.")
        else:
            render_empty_state(
                "No Recommendations Yet",
                "Upload a resume or complete an interview to generate tailored skill recommendations.",
                use_illustration=False,
            )

    with goal_col:
        st.markdown("### Daily Practice Goals")
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        done_today = any(str(r.get("created_at", ""))[:10] == today_str for r in reports)
        goals = [
            ("Upload & analyze a resume", len(resumes) > 0),
            ("Complete an interview today", done_today),
            ("Generate a performance report", completed_int > 0),
        ]
        for label, is_done in goals:
            badge_cls = "tiq-badge-success" if is_done else "tiq-badge-neutral"
            status_txt = "Completed" if is_done else "Pending"
            st.markdown(
                f"""
                <div class="tiq-card" style="padding:0.75rem 1rem; margin-bottom:0.55rem; display:flex; justify-content:space-between; align-items:center;">
                    <span style="font-size:0.9rem; font-weight:500;">{html.escape(label)}</span>
                    <span class="tiq-badge {badge_cls}" style="margin:0;">{status_txt}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ── Recent Activity ────────────────────────────────────────────────────
    st.markdown("### Recent Activity")
    if not sessions:
        render_empty_state(
            "No Practice Activity Yet",
            "Your recent interviews, evaluations, and reports will appear here once you start practicing.",
            use_illustration=False,
        )
    else:
        for sess in sessions[:5]:
            sid = sess["id"]
            role = html.escape(str(sess.get("job_role", "Developer")))
            itype = html.escape(str(sess.get("interview_type", "Mixed")))
            s_status = str(sess.get("status", "in_progress"))
            date_str = html.escape(str(sess.get("started_at", ""))[:10])
            score = sess.get("overall_score")
            score_txt = f"{score:.1f} / 100" if score is not None else "In Progress"
            badge_cls = "tiq-badge-success" if s_status == "completed" else "tiq-badge-warning"

            a1, a2 = st.columns([4, 1])
            with a1:
                st.markdown(
                    f"""
                    <div class="tiq-card" style="padding:0.85rem 1.1rem; margin-bottom:0.5rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
                        <div>
                            <strong style="font-size:0.95rem;">{role} • {itype}</strong>
                            <div style="font-size:0.8rem; color:var(--text-muted);">{date_str} • Score: {html.escape(score_txt)}</div>
                        </div>
                        <span class="tiq-badge {badge_cls}" style="margin:0;">{html.escape(s_status)}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with a2:
                if s_status == "completed":
                    if st.button("Report", key=f"dash_rep_{sid}", use_container_width=True):
                        st.session_state["selected_report_interview_id"] = sid
                        st.session_state["nav_page"] = "Performance Reports"
                        st.rerun()
                else:
                    if st.button("Resume", key=f"dash_res_{sid}", use_container_width=True):
                        try:
                            st.session_state["active_interview"] = api_client.get_interview(token, sid)
                        except ApiClientError:
                            pass
                        st.session_state["nav_page"] = "Live Interview"
                        st.rerun()


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_dashboard_page, "Dashboard")
