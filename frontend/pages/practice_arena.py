from datetime import datetime, timezone
import html
from typing import Any, Dict, List
import plotly.graph_objects as go
import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import (
    render_confirmation_dialog,
    render_empty_state,
    render_error_message,
    render_kpi_card,
    render_page_header,
    render_pills,
    render_progress_indicator,
)
from frontend.components.code_editor import render_code_editor
from frontend.styles.tokens import get_chart_palette


def _elapsed_seconds(started_at_str: str) -> int:
    try:
        dt = datetime.fromisoformat(str(started_at_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    except Exception:
        return 0


def _render_question_input(q: Dict[str, Any], attempt_id: str, saved_ans: Any) -> Any:
    qid = q["id"]
    qtype = q["question_type"]
    wkey = f"arena_in_{attempt_id}_{qid}"

    if qtype in ("single_mcq", "true_false"):
        opts = q.get("options") or (["True", "False"] if qtype == "true_false" else [])
        idx = opts.index(saved_ans) if saved_ans in opts else None
        return st.radio("Select one option:", opts, index=idx, key=wkey)

    if qtype == "multi_mcq":
        opts = q.get("options") or []
        default_vals = saved_ans if isinstance(saved_ans, list) else []
        default_vals = [v for v in default_vals if v in opts]
        return st.multiselect("Select all that apply:", opts, default=default_vals, key=wkey)

    if qtype == "fill_blank":
        return st.text_input("Your Answer:", value=str(saved_ans or ""), key=wkey, placeholder="Type the missing term...")

    if qtype == "matching":
        left_items = q.get("left_items") or []
        right_items = q.get("right_items") or []
        curr_map = saved_ans if isinstance(saved_ans, dict) else {}
        out_map: Dict[str, str] = {}
        for item in left_items:
            c1, c2 = st.columns([1.2, 1.8])
            with c1:
                st.markdown(f"**{html.escape(item)}**")
            with c2:
                prev_r = curr_map.get(item)
                r_idx = right_items.index(prev_r) if prev_r in right_items else 0
                out_map[item] = st.selectbox(
                    f"Match for {item}",
                    right_items,
                    index=r_idx,
                    key=f"{wkey}_m_{item}",
                    label_visibility="collapsed",
                )
        return out_map

    if qtype == "descriptive":
        return st.text_area(
            "Your Detailed Explanation:",
            value=str(saved_ans or ""),
            height=150,
            key=wkey,
            placeholder="Explain the concept, trade-offs, and a concrete example...",
        )

    if qtype in ("coding", "debugging"):
        initial = str(saved_ans) if saved_ans is not None else q.get("starter_code", "")
        return render_code_editor(
            starter_code=q.get("starter_code", ""),
            language=q.get("language", "python"),
            key=wkey,
            height=280,
        ) if saved_ans is None else st.text_area("Solution Code", value=initial, height=280, key=wkey)

    return st.text_input("Answer", value=str(saved_ans or ""), key=wkey)


def _render_results_view(attempt: Dict[str, Any]) -> None:
    res = attempt.get("results") or {}
    st.markdown("### Assessment Results")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Total Score", f"{res.get('total_score', 0):.2f} / {res.get('max_score', 0):.0f}", f"{res.get('percentage', 0):.1f}%", icon="🏆")
    with c2:
        render_kpi_card("Correct", str(res.get("correct_count", 0)), "Full credit", icon="✅")
    with c3:
        render_kpi_card("Incorrect / Unanswered", f"{res.get('incorrect_count', 0)} / {res.get('unanswered_count', 0)}", "Review below", icon="📝")
    with c4:
        secs = int(res.get("time_taken_seconds", 0))
        render_kpi_card("Time Taken", f"{secs // 60:02d}:{secs % 60:02d}", f"Limit: {attempt.get('time_limit_minutes', 15)}m", icon="⏱️")

    pal = get_chart_palette(st.session_state.get("ui_theme", "dark"))
    topic_bd = res.get("topic_breakdown") or {}
    if topic_bd:
        topics = list(topic_bd.keys())
        pcts = [round((v["score"] / max(1.0, v["max"])) * 100.0, 1) for v in topic_bd.values()]
        fig = go.Figure(data=[go.Bar(x=topics, y=pcts, marker_color=pal["primary"], text=[f"{p}%" for p in pcts], textposition="auto")])
        fig.update_layout(
            title="Topic-Wise Accuracy (%)",
            yaxis=dict(range=[0, 100], gridcolor=pal["grid"]),
            font=dict(color=pal["text"]),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=280,
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig, use_container_width=True)

    wc1, wc2 = st.columns(2)
    with wc1:
        st.markdown("**Strong Areas**")
        render_pills(res.get("strong_areas", []), empty_text="Complete more questions to identify strong areas.")
    with wc2:
        st.markdown("**Weak Areas & Recommended Next Practice**")
        render_pills(res.get("weak_areas", []), empty_text="No weak areas flagged.")
        for rec in res.get("recommended_next", []):
            st.caption(f"• {rec}")

    st.markdown("### Question-by-Question Review")
    q_map = {q["id"]: q for q in attempt.get("questions", [])}
    for idx, qr in enumerate(res.get("question_results", []), start=1):
        q_obj = q_map.get(qr["question_id"], {})
        icon = "✅" if qr["is_correct"] else ("⚪" if qr["is_unanswered"] else "❌")
        with st.expander(f"{icon} Q{idx} ({qr['question_type']}) — Score: {qr['score']}/{qr['max_score']}"):
            st.markdown(q_obj.get("question_text", ""))
            st.write(f"**Your Answer:** `{qr.get('user_answer')}`")
            st.write(f"**Expected / Reference:** `{qr.get('correct_answer')}`")
            if qr.get("explanation"):
                st.info(qr["explanation"])
            if qr.get("execution_results"):
                for tc in qr["execution_results"]:
                    tc_icon = "✅" if tc["passed"] else "❌"
                    st.caption(f"{tc_icon} Sandbox Case {tc['case_number']}: expected `{tc['expected_output']}`, got `{tc['actual_output']}`")

    if st.button("🔄 Start New Practice Quiz", type="primary", key="arena_retry_new"):
        st.session_state.pop("active_arena_attempt", None)
        st.session_state["arena_q_idx"] = 0
        st.rerun()


def render_practice_arena_page(token: str) -> None:
    render_page_header(
        "AI Practice Arena",
        "Multi-format technical, aptitude, coding, and debugging assessments in Learning or Exam Mode.",
        badge="Practice Arena",
    )

    try:
        catalog = api_client.get_arena_catalog(token)
    except ApiClientError as exc:
        render_error_message(str(exc), title="Arena Unavailable")
        return

    subjects_map: Dict[str, List[str]] = catalog.get("subjects", {})
    formats_list: List[Dict[str, str]] = catalog.get("formats", [])

    tabs = st.tabs(["⚡ Arena Workspace", "🎯 Setup New Quiz", "🕒 History & Recommendations"])

    # ── TAB 2: Setup New Quiz ──────────────────────────────────────────────
    with tabs[1]:
        s1, s2, s3 = st.columns(3)
        with s1:
            cat = st.selectbox("Category", list(subjects_map.keys()))
            subj_opts = subjects_map.get(cat, ["Python"])
            subject = st.selectbox("Subject", subj_opts)
            if subject == "Custom Subject":
                subject = st.text_input("Custom Subject Name", value="Distributed Systems")
        with s2:
            topic = st.text_input("Topic", value=subject)
            difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
        with s3:
            mode_lbl = st.radio("Mode", ["Learning Mode", "Exam Mode"], horizontal=True)
            mode = "exam" if mode_lbl == "Exam Mode" else "learning"
            negative_marking = st.checkbox("Enable Negative Marking (-0.25)", value=False)

        c1, c2, c3 = st.columns(3)
        with c1:
            q_cnt_choice = st.selectbox("Number of Questions", ["5", "10", "15", "20", "Custom"])
            if q_cnt_choice == "Custom":
                num_questions = int(st.number_input("Custom Question Count", min_value=1, max_value=30, value=6))
            else:
                num_questions = int(q_cnt_choice)
        with c2:
            time_limit = int(st.slider("Time Limit (Minutes)", min_value=5, max_value=90, value=15, step=5))
        with c3:
            prog_lang = st.selectbox("Coding Language (if applicable)", ["python", "javascript", "java", "cpp"])

        fmt_opts = {"Mixed (All 8 Formats)": "mixed", **{f["label"]: f["id"] for f in formats_list}}
        chosen_fmts = st.multiselect("Question Formats", list(fmt_opts.keys()), default=["Mixed (All 8 Formats)"])
        api_fmts = [fmt_opts[f] for f in chosen_fmts] if chosen_fmts else ["mixed"]

        if st.button("🚀 Start Practice Session", type="primary", use_container_width=True, key="arena_start_btn"):
            with st.spinner("Generating assessment questions..."):
                try:
                    att = api_client.start_arena_attempt(
                        token,
                        {
                            "subject": subject.strip() or "Python",
                            "topic": topic.strip() or "General",
                            "difficulty": difficulty,
                            "num_questions": num_questions,
                            "question_formats": api_fmts,
                            "time_limit_minutes": time_limit,
                            "programming_language": prog_lang,
                            "mode": mode,
                            "negative_marking": negative_marking,
                        },
                    )
                    st.session_state["active_arena_attempt"] = att
                    st.session_state["arena_q_idx"] = 0
                    st.toast("Practice session started!", icon="⚡")
                    st.rerun()
                except ApiClientError as exc:
                    render_error_message(str(exc), title="Could not start quiz")

    # ── TAB 1: Active Arena Workspace ──────────────────────────────────────
    with tabs[0]:
        att = st.session_state.get("active_arena_attempt")
        if not att:
            render_empty_state(
                "No Active Practice Session",
                "Open the 'Setup New Quiz' tab to pick a subject, topic, and Learning or Exam Mode.",
                use_illustration=False,
            )
        elif att.get("status") == "completed":
            _render_results_view(att)
        else:
            aid = att["id"]
            questions = att.get("questions", [])
            total_q = len(questions)
            q_idx = max(0, min(total_q - 1, int(st.session_state.get("arena_q_idx", 0))))
            curr_q = questions[q_idx]
            qid = curr_q["id"]
            answers = att.get("answers", {})
            marked_set = set(att.get("marked_for_review", []))

            # Countdown & Auto-Submit Check (Exam Mode)
            limit_sec = int(att.get("time_limit_minutes", 15)) * 60
            elapsed = _elapsed_seconds(att.get("started_at", ""))
            remaining = max(0, limit_sec - elapsed)
            if att.get("mode") == "exam" and remaining <= 0:
                with st.spinner("Time expired — automatically submitting your exam..."):
                    try:
                        att = api_client.submit_arena_attempt(token, aid)
                        st.session_state["active_arena_attempt"] = att
                        st.rerun()
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Auto-submit failed")

            # Header Bar
            hb1, hb2, hb3 = st.columns([2.5, 1.5, 1.2])
            with hb1:
                render_progress_indicator(
                    f"{att['subject']} • {att['topic']} ({att['mode'].title()} Mode)",
                    len(answers),
                    total_q,
                )
            with hb2:
                st.metric("Time Remaining", f"{remaining // 60:02d}:{remaining % 60:02d}")
            with hb3:
                if st.button("Finish & Submit", type="primary", use_container_width=True, key=f"arena_fin_{aid}"):
                    st.session_state[f"confirm_arena_sub_{aid}"] = True

            if render_confirmation_dialog(
                f"confirm_arena_sub_{aid}",
                "Submit Assessment?",
                f"Answered {len(answers)}/{total_q} questions. Marked for review: {len(marked_set)}.",
                confirm_label="Yes, Submit Now",
                cancel_label="Keep Reviewing",
            ) is True:
                with st.spinner("Evaluating all responses..."):
                    try:
                        att = api_client.submit_arena_attempt(token, aid)
                        st.session_state["active_arena_attempt"] = att
                        st.rerun()
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Submission failed")

            # Question Palette
            pal_cols = st.columns(min(10, max(1, total_q)))
            for i, q_item in enumerate(questions[:10]):
                qid_i = q_item["id"]
                sym = "🔵" if i == q_idx else ("🔖" if qid_i in marked_set else ("✅" if qid_i in answers else "⚪"))
                with pal_cols[i]:
                    if st.button(f"{sym}{i + 1}", key=f"pal_{aid}_{i}", use_container_width=True):
                        st.session_state["arena_q_idx"] = i
                        st.rerun()

            st.markdown(f"#### Question {q_idx + 1} of {total_q} ({curr_q['question_type']})")
            st.markdown(curr_q["question_text"])

            user_val = _render_question_input(curr_q, aid, answers.get(qid))
            mark_chk = st.checkbox("🔖 Mark for Review", value=(qid in marked_set), key=f"mrk_{aid}_{qid}")

            nav1, nav2, nav3, nav4 = st.columns(4)
            with nav1:
                if st.button("⬅️ Previous", disabled=(q_idx == 0), use_container_width=True, key=f"prev_{aid}"):
                    try:
                        api_client.save_arena_answer(token, aid, qid, user_val, mark_chk)
                        att["answers"][qid] = user_val
                    except ApiClientError:
                        pass
                    st.session_state["arena_q_idx"] = q_idx - 1
                    st.rerun()
            with nav2:
                if st.button("💾 Save Answer", use_container_width=True, key=f"save_{aid}"):
                    try:
                        api_client.save_arena_answer(token, aid, qid, user_val, mark_chk)
                        att["answers"][qid] = user_val
                        if mark_chk:
                            marked_set.add(qid)
                        else:
                            marked_set.discard(qid)
                        att["marked_for_review"] = list(marked_set)
                        st.session_state["active_arena_attempt"] = att
                        st.toast("Answer autosaved!", icon="💾")
                    except ApiClientError as exc:
                        render_error_message(str(exc), title="Save failed")
            with nav3:
                if att.get("mode") == "learning":
                    if st.button("✅ Check Answer", type="primary", use_container_width=True, key=f"chk_{aid}"):
                        try:
                            chk = api_client.check_arena_answer(token, aid, qid, user_val)
                            att.setdefault("checked_results", {})[qid] = chk
                            att["answers"][qid] = user_val
                            st.session_state["active_arena_attempt"] = att
                        except ApiClientError as exc:
                            render_error_message(str(exc), title="Check failed")
            with nav4:
                if st.button("Next ➡️", disabled=(q_idx >= total_q - 1), use_container_width=True, key=f"next_{aid}"):
                    try:
                        api_client.save_arena_answer(token, aid, qid, user_val, mark_chk)
                        att["answers"][qid] = user_val
                    except ApiClientError:
                        pass
                    st.session_state["arena_q_idx"] = q_idx + 1
                    st.rerun()

            # Learning Mode Instant Feedback
            if att.get("mode") == "learning":
                chk_res = (att.get("checked_results") or {}).get(qid)
                if chk_res:
                    if chk_res["is_correct"]:
                        st.success(f"Correct! Score: {chk_res['score']}/{chk_res['max_score']}")
                    else:
                        st.error(f"Incorrect (Score: {chk_res['score']}/{chk_res['max_score']}). Correct Answer: {chk_res.get('correct_answer')}")
                    if chk_res.get("explanation"):
                        st.info(f"**Explanation:** {chk_res['explanation']}")
                    if chk_res.get("option_feedback"):
                        with st.expander("Why other options are incorrect"):
                            for opt, why in chk_res["option_feedback"].items():
                                st.caption(f"• **{opt}:** {why}")

    # ── TAB 3: History & Personalized Recommendations ───────────────────────
    with tabs[2]:
        try:
            recs = api_client.get_arena_recommendations(token)
            history = api_client.list_arena_attempts(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load Arena history")
            return

        if recs.get("weak_topics") or recs.get("suggestions"):
            st.markdown("#### Personalized Practice Recommendations")
            if recs.get("weak_topics"):
                render_pills(recs["weak_topics"])
            for sug in recs.get("suggestions", []):
                st.info(sug)

        st.markdown("#### Past Practice Attempts")
        if not history:
            render_empty_state("No Practice Attempts Yet", "Start a quiz in the Setup tab to build your practice history.", use_illustration=False)
        else:
            for h in history[:15]:
                h_res = h.get("results") or {}
                score_str = f"{h_res.get('percentage', 0):.1f}%" if h.get("status") == "completed" else "In Progress"
                hc1, hc2 = st.columns([4, 1])
                with hc1:
                    st.markdown(
                        f"""
                        <div class="tiq-card" style="padding:0.75rem 1rem; margin-bottom:0.45rem;">
                            <strong>{html.escape(h['subject'])} • {html.escape(h['topic'])}</strong> ({html.escape(h['difficulty'])} • {html.escape(h['mode'].title())})<br>
                            <span style="font-size:0.8rem; color:var(--text-muted);">{html.escape(str(h.get('started_at', ''))[:16])} • {html.escape(score_str)}</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with hc2:
                    if st.button("Open", key=f"arena_open_{h['id']}", use_container_width=True):
                        try:
                            st.session_state["active_arena_attempt"] = api_client.get_arena_attempt(token, h["id"])
                            st.session_state["arena_q_idx"] = 0
                            st.rerun()
                        except ApiClientError as exc:
                            render_error_message(str(exc), title="Could not open attempt")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_practice_arena_page, "AI Practice Arena")
