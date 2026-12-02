import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_empty_state, render_page_header


def render_interview_history_page(token: str) -> None:
    render_page_header(
        "Interview History",
        "Review past sessions, inspect individual Q&A evaluations, download PDF reports, or manage history.",
        badge="Session Archive",
        badge_variant="neutral",
    )

    try:
        sessions = api_client.list_interviews(token)
    except ApiClientError as exc:
        st.error(f"Failed to load interview history: {exc}")
        return

    if not sessions:
        render_empty_state("No Interview History Found", "Your completed and in-progress interviews will appear here.")
        return

    for sess in sessions:
        sid = sess["id"]
        score_str = f"{sess['overall_score']:.1f}/100" if sess.get("overall_score") is not None else "In Progress"
        started_str = str(sess.get("started_at") or "")[:10]
        title = f"{sess['job_role']} • {sess['interview_type']} ({sess['difficulty']}) — {score_str} • {started_str}"

        with st.expander(title, expanded=False):
            c1, c2, c3, c4 = st.columns(4)
            c1.write(f"**Status:** `{sess['status']}`")
            c2.write(f"**Questions:** {sess.get('questions_answered', 0)}/{sess.get('total_questions', 0)}")
            c3.write(f"**Language:** {sess.get('language', 'English')}")
            c4.write(f"**Level:** {sess.get('experience_level', 'Fresher')}")

            b1, b2, b3 = st.columns(3)
            with b1:
                if st.button("Inspect Q&A Details", key=f"inspect_{sid}", use_container_width=True):
                    try:
                        detail = api_client.get_interview(token, sid)
                        st.session_state[f"detail_{sid}"] = detail
                    except ApiClientError as exc:
                        st.error(str(exc))
            with b2:
                if sess["status"] == "completed":
                    if st.button("Open Full Report", key=f"rep_{sid}", use_container_width=True):
                        st.session_state["selected_report_interview_id"] = sid
                        st.session_state["nav_page"] = "Performance Reports"
                        st.rerun()
            with b3:
                if st.button("Delete Session", key=f"del_{sid}", use_container_width=True):
                    try:
                        api_client.delete_interview(token, sid)
                        st.toast("Interview deleted.", icon="🗑️")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(str(exc))

            detail = st.session_state.get(f"detail_{sid}")
            if detail:
                ans_map = {a["question_id"]: a for a in detail.get("answers", [])}
                for q in detail.get("questions", []):
                    ans = ans_map.get(q["id"])
                    st.markdown(f"**Q{q['question_number']}:** {q['question_text']}")
                    if ans:
                        st.write(f"*Your Answer ({ans.get('input_mode', 'text')}):* {ans['answer_text']}")
                        st.caption(f"Score: {ans.get('score', 0):.1f}/10 | Status: {ans.get('answer_status', 'N/A')}")
                    else:
                        st.caption("No answer submitted.")
                    st.markdown("---")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_interview_history_page, "Interview History")
