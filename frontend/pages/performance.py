import html
from typing import Any, Dict, List, Optional
import plotly.graph_objects as go
import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import (
    render_empty_state,
    render_error_message,
    render_kpi_card,
    render_page_header,
    render_pills,
)
from frontend.styles.tokens import get_chart_palette


def _bar_fig(title: str, x: List[str], y: List[float], pal: Dict[str, str], y_title: str = "Score") -> go.Figure:
    fig = go.Figure(data=[go.Bar(x=x, y=y, marker_color=pal["primary"], text=[f"{v:.1f}" for v in y], textposition="auto")])
    fig.update_layout(
        title=title,
        yaxis=dict(title=y_title, gridcolor=pal["grid"]),
        font=dict(color=pal["text"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=300,
        margin=dict(l=20, r=20, t=42, b=20),
    )
    return fig


def render_performance_page(token: str) -> None:
    render_page_header(
        "AI Performance Reports",
        "Unified preparation intelligence across Interviews, Coding Lab, Practice Arena, Notes-to-Quiz, and Resume Studio.",
        badge="Unified Intelligence",
    )

    # ── Global Date Filter ─────────────────────────────────────────────────
    f1, f2, f3 = st.columns([2, 1.5, 1.5])
    with f1:
        range_choice = st.selectbox(
            "Date Range",
            ["All time", "Last 7 days", "Last 30 days", "Last 90 days", "Custom date range"],
            key="perf_date_filter",
        )
    days_arg: Optional[int] = None
    start_arg: Optional[str] = None
    end_arg: Optional[str] = None
    if range_choice == "Last 7 days":
        days_arg = 7
    elif range_choice == "Last 30 days":
        days_arg = 30
    elif range_choice == "Last 90 days":
        days_arg = 90
    elif range_choice == "Custom date range":
        with f2:
            s_val = st.date_input("Start Date", key="perf_start_dt")
            start_arg = s_val.isoformat() if s_val else None
        with f3:
            e_val = st.date_input("End Date", key="perf_end_dt")
            end_arg = e_val.isoformat() if e_val else None

    try:
        unified = api_client.get_unified_analytics(token, days=days_arg, start_date=start_arg, end_date=end_arg)
    except ApiClientError as exc:
        render_error_message(str(exc), title="Unified Analytics Unavailable")
        unified = None

    pal = get_chart_palette(st.session_state.get("ui_theme", "dark"))

    tabs = st.tabs([
        "🌐 Overview",
        "🎙️ Interview Reports & PDF",
        "💻 Coding",
        "⚡ Practice & Notes",
        "📄 Resume",
        "🧠 AI Insights & Plan",
        "📑 PDF Report Studio",
    ])

    # ── TAB 1: Unified Overview ────────────────────────────────────────────
    with tabs[0]:
        if not unified:
            render_empty_state("Analytics Unavailable", "Reconnect to the backend to load unified metrics.", use_illustration=False)
        else:
            ov = unified["overview"]
            r1 = st.columns(4)
            with r1[0]:
                render_kpi_card("Interviews Completed", str(ov["interviews_completed"]), "Evaluated sessions", icon="🎙️")
            with r1[1]:
                render_kpi_card("Coding Attempted / Solved", f"{ov['coding_attempted']} / {ov['coding_solved']}", "Unique solved", icon="💻")
            with r1[2]:
                avg_p = ov.get("average_practice_score")
                render_kpi_card("Practice Assessments", str(ov["practice_assessments_completed"]), f"Avg: {avg_p:.1f}%" if avg_p is not None else "No completed quizzes", icon="⚡")
            with r1[3]:
                render_kpi_card("Resumes & Notes Quizzes", f"{ov['resume_analyses_completed']} / {ov['notes_quizzes_completed']}", f"Total activity: {ov['total_activity']}", icon="📄")

            act = unified.get("activity_distribution", {})
            if sum(act.values()) > 0:
                fig_act = _bar_fig("Preparation Activity Distribution", list(act.keys()), [float(v) for v in act.values()], pal, y_title="Count")
                st.plotly_chart(fig_act, use_container_width=True)
            else:
                render_empty_state("No Activity in Selected Range", "Complete an interview, coding challenge, or quiz to populate unified charts.", use_illustration=False)

    # ── TAB 2: Interview Analytics & Existing PDF Reports ──────────────────
    with tabs[1]:
        if unified:
            ia = unified["interview_analytics"]
            ic1, ic2, ic3, ic4 = st.columns(4)
            with ic1:
                render_kpi_card("Overall Avg", f"{ia['overall_avg']:.1f}" if ia["overall_avg"] is not None else "—", "/ 100")
            with ic2:
                render_kpi_card("Technical Avg", f"{ia['technical_avg']:.1f}" if ia["technical_avg"] is not None else "—", "/ 100")
            with ic3:
                render_kpi_card("HR Avg", f"{ia['hr_avg']:.1f}" if ia["hr_avg"] is not None else "—", "/ 100")
            with ic4:
                render_kpi_card("Communication Avg", f"{ia['communication_avg']:.1f}" if ia["communication_avg"] is not None else "—", "/ 100")

            trend = ia.get("trend", [])
            if trend:
                fig_t = go.Figure(data=[go.Scatter(x=[t["date"] for t in trend], y=[t["score"] for t in trend], mode="lines+markers", line=dict(color=pal["primary"], width=3))])
                fig_t.update_layout(title="Interview Score Trend", yaxis=dict(range=[0, 100], gridcolor=pal["grid"]), font=dict(color=pal["text"]), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=280)
                st.plotly_chart(fig_t, use_container_width=True)

        # Preserved Interview Report Selector & PDF Download
        try:
            reports = api_client.list_reports(token)
        except ApiClientError as exc:
            st.error(f"Failed to load reports: {exc}")
            reports = []

        if not reports:
            render_empty_state("No Performance Reports Yet", "Complete an interview session to generate your first AI report.")
        else:
            options = {
                f"{r['job_role']} ({r['interview_type']}) — {r['overall_score']:.1f}/100 — {str(r['created_at'])[:10]}": r["interview_id"]
                for r in reports
            }
            preselected_id = st.session_state.get("selected_report_interview_id")
            default_idx = next((i for i, iid in enumerate(options.values()) if iid == preselected_id), 0)
            chosen_label = st.selectbox("Select Interview Report", list(options.keys()), index=default_idx)
            interview_id = options[chosen_label]
            report = next(r for r in reports if r["interview_id"] == interview_id)

            c1, c2, c3, c4, c5 = st.columns(5)
            with c1:
                render_kpi_card("Overall", f"{report['overall_score']:.1f}", "/ 100")
            with c2:
                render_kpi_card("Technical", f"{report['technical_knowledge_score']:.1f}", "/ 100")
            with c3:
                render_kpi_card("Communication", f"{report['communication_score']:.1f}", "/ 100")
            with c4:
                render_kpi_card("Problem Solving", f"{report['problem_solving_score']:.1f}", "/ 100")
            with c5:
                render_kpi_card("HR Score", f"{report['hr_performance_score']:.1f}", "/ 100")

            try:
                pdf_bytes = api_client.download_report_pdf(token, interview_id)
                st.download_button(
                    label="Download Full PDF Report",
                    data=pdf_bytes,
                    file_name=f"interview_report_{interview_id}.pdf",
                    mime="application/pdf",
                    type="primary",
                )
            except ApiClientError as exc:
                st.warning(f"PDF export unavailable: {exc}")

            col1, col2 = st.columns(2)
            with col1:
                st.markdown("### Strengths")
                for s in report.get("strengths", []):
                    st.success(f"• {s}")
                st.markdown("### Recommended Topics")
                render_pills(report.get("recommended_topics", []))
            with col2:
                st.markdown("### Weaknesses & Gaps")
                for w in report.get("weaknesses", []):
                    st.warning(f"• {w}")
                st.markdown("### Personalized Improvement Roadmap")
                for step in report.get("improvement_roadmap", []):
                    st.info(step)

    # ── TAB 3: Coding Analytics ────────────────────────────────────────────
    with tabs[2]:
        if unified:
            ca = unified["coding_analytics"]
            cc1, cc2, cc3 = st.columns(3)
            with cc1:
                render_kpi_card("Submissions", str(ca["attempted"]), "Executed runs", icon="📝")
            with cc2:
                render_kpi_card("Solved (Unique)", str(ca["solved_unique"]), "All tests passed", icon="✅")
            with cc3:
                render_kpi_card("Success Rate", f"{ca['success_rate']:.1f}%" if ca["success_rate"] is not None else "—", "Pass rate", icon="📈")
            if ca["by_topic"]:
                topics = list(ca["by_topic"].keys())
                rates = [round((v["solved"] / max(1, v["attempted"])) * 100.0, 1) for v in ca["by_topic"].values()]
                st.plotly_chart(_bar_fig("Coding Topic Success Rate (%)", topics, rates, pal, y_title="%"), use_container_width=True)
            if ca["error_categories"]:
                st.markdown("**Recorded Error Categories**")
                render_pills([f"{k}: {v}" for k, v in ca["error_categories"].items()])

    # ── TAB 4: Practice Arena & Notes Analytics ────────────────────────────
    with tabs[3]:
        if unified:
            aa = unified["arena_analytics"]
            na = unified["notes_analytics"]
            pa1, pa2, pa3 = st.columns(3)
            with pa1:
                render_kpi_card("Arena Completed", str(aa["completed"]), f"Avg: {aa['average_score']:.1f}%" if aa["average_score"] is not None else "—")
            with pa2:
                render_kpi_card("Notes Docs / Quizzes", f"{na['documents_uploaded']} / {na['quizzes_completed']}", "Completed notes quizzes")
            with pa3:
                lve = aa.get("learning_vs_exam", {})
                render_kpi_card("Learning vs Exam", f"{lve.get('learning', '—')} / {lve.get('exam', '—')}", "Avg % by mode")
            if aa["subject_averages"]:
                st.plotly_chart(
                    _bar_fig("Subject-Wise Average (%)", list(aa["subject_averages"].keys()), list(aa["subject_averages"].values()), pal, y_title="%"),
                    use_container_width=True,
                )

    # ── TAB 5: Resume Analytics ────────────────────────────────────────────
    with tabs[4]:
        if unified:
            ra = unified["resume_analytics"]
            rc1, rc2, rc3, rc4 = st.columns(4)
            with rc1:
                render_kpi_card("Analyses", str(ra["analyses_completed"]), "Uploaded resumes")
            with rc2:
                render_kpi_card("Latest Quality", f"{ra['latest_quality_score']:.1f}" if ra["latest_quality_score"] is not None else "—", "/ 100 rubric")
            with rc3:
                render_kpi_card("Est. ATS Score", f"{ra['latest_ats_score']:.1f}" if ra["latest_ats_score"] is not None else "—", "Heuristic estimate")
            with rc4:
                render_kpi_card("Versions / Edits", f"{ra['versions_saved']} / {ra['accepted_improvements']}", "Saved revisions")
            st.caption(ra["methodology_note"])

    # ── TAB 6: AI Insights & Preparation Plan ──────────────────────────────
    with tabs[5]:
        st.markdown("#### Personalized AI Insights")
        if st.button("✨ Generate Insights from My Data", type="primary", key="perf_gen_insights"):
            try:
                st.session_state["perf_insights"] = api_client.get_ai_insights(
                    token, days=days_arg, start_date=start_arg, end_date=end_arg
                )
            except ApiClientError as exc:
                render_error_message(str(exc), title="Insights Failed")

        ins = st.session_state.get("perf_insights")
        if ins:
            st.caption(f"{ins.get('summary_note', '')} (Engine: {ins.get('source', 'deterministic')})")
            if ins.get("focus_areas"):
                st.markdown("**Focus Areas**")
                render_pills(ins["focus_areas"])
            for rec in ins.get("recommended_next_practice", []):
                st.info(f"• {rec}")

        st.markdown("---")
        st.markdown("#### Personalized Preparation Plan")
        try:
            plan_tasks = api_client.get_prep_plan(token).get("tasks", [])
        except ApiClientError:
            plan_tasks = []

        for t in plan_tasks:
            done_val = st.checkbox(
                f"[{t.get('priority', 'Medium')}] {t['topic']} — {t['practice_type']}",
                value=bool(t.get("completed", False)),
                key=f"prep_task_{t['id']}",
            )
            if done_val != bool(t.get("completed", False)):
                try:
                    api_client.toggle_prep_plan_task(token, t["id"], done_val)
                    st.rerun()
                except ApiClientError:
                    pass

    # ── TAB 7: Advanced PDF Report Studio ──────────────────────────────────
    with tabs[6]:
        st.markdown("#### TalentIQ PDF Report Center")
        try:
            cats = api_client.get_report_catalog(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load Report Studio catalog")
            cats = []

        avail_cats = [c for c in cats if c.get("has_data")]
        if not avail_cats:
            render_empty_state(
                "No Report Data Available Yet",
                "Complete an interview, coding challenge, quiz, or resume analysis to generate PDF reports.",
                use_illustration=False,
            )
        else:
            cat_map = {c["title"]: c for c in avail_cats}
            chosen_title = st.selectbox("Select Report Category", list(cat_map.keys()), key="studio_rep_cat")
            chosen_cat = cat_map[chosen_title]
            st.caption(chosen_cat["description"])

            if st.button("📄 Generate & Preview PDF Report", type="primary", key="studio_rep_gen"):
                try:
                    meta = api_client.generate_studio_report(
                        token,
                        {
                            "report_type": chosen_cat["type"],
                            "days": days_arg,
                            "start_date": start_arg,
                            "end_date": end_arg,
                        },
                    )
                    st.session_state["last_studio_report"] = meta
                    st.toast("Report generated and validated!", icon="📑")
                except ApiClientError as exc:
                    render_error_message(str(exc), title="Report Generation Failed")

            last_rep = st.session_state.get("last_studio_report")
            if last_rep:
                st.markdown(
                    f"""
                    <div class="tiq-card" style="padding:0.9rem 1.1rem; margin-top:0.5rem;">
                        <strong>{html.escape(last_rep['title'])}</strong><br>
                        <span style="font-size:0.84rem; color:var(--text-muted);">
                            Range: {html.escape(last_rep.get('date_range_label', 'All time'))} •
                            {last_rep.get('page_count', 1)} page(s) • {last_rep.get('size_bytes', 0) / 1024:.1f} KB •
                            Sections: {html.escape(', '.join(last_rep.get('included_sections', [])))}
                        </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                try:
                    pdf_data = api_client.download_studio_report_pdf(token, last_rep["id"])
                    st.download_button(
                        "⬇️ Download Validated PDF Report",
                        data=pdf_data,
                        file_name=f"TalentIQ_{last_rep['report_type']}_report.pdf",
                        mime="application/pdf",
                        type="primary",
                        key="studio_rep_dl",
                    )
                except ApiClientError as exc:
                    render_error_message(str(exc), title="Download Error")

        st.markdown("---")
        st.markdown("#### Generated Report History")
        try:
            rep_hist = api_client.list_report_history(token)
        except ApiClientError:
            rep_hist = []
        if not rep_hist:
            st.caption("No generated reports yet.")
        else:
            for rh in rep_hist[:10]:
                rh_id = rh["id"]
                rc_l, rc_r = st.columns([3.5, 1.2])
                with rc_l:
                    st.markdown(
                        f"""
                        <div class="tiq-card" style="padding:0.65rem 1rem; margin-bottom:0.4rem;">
                            <strong>{html.escape(rh['title'])}</strong> ({html.escape(rh.get('date_range_label', 'All time'))})<br>
                            <span style="font-size:0.78rem; color:var(--text-muted);">{html.escape(str(rh.get('generated_at', ''))[:19])} • {rh.get('page_count', 1)} page(s)</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with rc_r:
                    if st.button("Prepare PDF", key=f"hist_prep_{rh_id}", use_container_width=True):
                        try:
                            st.session_state[f"hist_pdf_{rh_id}"] = api_client.download_studio_report_pdf(token, rh_id)
                        except ApiClientError as exc:
                            render_error_message(str(exc), title="Download failed")
                    if st.session_state.get(f"hist_pdf_{rh_id}"):
                        st.download_button(
                            "⬇️ PDF",
                            data=st.session_state[f"hist_pdf_{rh_id}"],
                            file_name=f"TalentIQ_{rh['report_type']}_{rh_id}.pdf",
                            mime="application/pdf",
                            key=f"hist_dl_{rh_id}",
                            use_container_width=True,
                        )


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_performance_page, "Performance Reports")
