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
from frontend.components.code_editor import render_code_editor

_TOPICS = [
    "Arrays",
    "Strings",
    "Hashing",
    "Two Pointers",
    "Sliding Window",
    "Binary Search",
    "Sorting",
    "Recursion",
    "Backtracking",
    "Linked Lists",
    "Stacks",
    "Queues",
    "Trees",
    "Graphs",
    "Heaps",
    "Greedy",
    "Dynamic Programming",
]


def render_coding_interview_page(token: str) -> None:
    render_page_header(
        "Coding Interview Sandbox",
        "Solve algorithmic & debugging challenges in an isolated execution sandbox with real test validation and AI review.",
        badge="Coding & Debug Lab",
    )

    tabs = st.tabs(["💻 Coding & Debugging Lab", "🕒 Submission History", "📊 Coding Analytics"])

    # ── TAB 1: Coding & Debugging Lab ──────────────────────────────────────
    with tabs[0]:
        try:
            lang_items = api_client.get_coding_languages(token)
            available_langs = [l["language"] for l in lang_items if l.get("available")]
        except ApiClientError:
            available_langs = ["python"]
        if not available_langs:
            available_langs = ["python"]

        c1, c2, c3, c4, c5 = st.columns([1.4, 1.3, 1.1, 1.5, 1.3])
        with c1:
            mode_label = st.selectbox("Mode", ["Standard Coding", "Debugging Mode"])
            mode = "debugging" if mode_label == "Debugging Mode" else "standard"
        with c2:
            language = st.selectbox("Language", available_langs)
        with c3:
            difficulty = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
        with c4:
            topic = st.selectbox("Topic", _TOPICS)
        with c5:
            job_role = st.text_input("Target Role", value="Software Engineer")

        if st.button("Generate Challenge", type="primary", use_container_width=True, key="coding_gen_btn"):
            with st.spinner("Generating challenge..."):
                try:
                    problem = api_client.generate_coding_problem(
                        token, language, difficulty, job_role.strip() or "Software Engineer", topic=topic, mode=mode
                    )
                    st.session_state["active_coding_problem"] = problem
                    st.session_state["coding_result"] = None
                    st.session_state["coding_hint_level"] = 0
                    st.session_state["coding_reveal_solution"] = False
                    st.rerun()
                except ApiClientError as exc:
                    render_error_message(str(exc), title="Problem Generation Failed")

        problem = st.session_state.get("active_coding_problem")
        if not problem:
            render_empty_state(
                "Ready to Code",
                "Select a mode, supported language, difficulty, and topic above, then click Generate Challenge.",
                use_illustration=False,
            )
        else:
            pid = problem["id"]
            left, right = st.columns([1.05, 1.25])
            with left:
                st.markdown(f"### {problem['title']}")
                render_pills([
                    problem.get("difficulty", "Medium"),
                    problem.get("topic", "Arrays"),
                    "Debugging" if problem.get("mode") == "debugging" else "Algorithmic",
                ])
                if problem.get("mode") == "debugging":
                    st.info("Debugging Mode: Inspect the buggy starter code, identify the defect, fix it, and validate with test cases.")
                st.markdown(problem["problem_statement"])

                if problem.get("input_format"):
                    st.caption(f"**Input Format:** {problem['input_format']}")
                if problem.get("output_format"):
                    st.caption(f"**Output Format:** {problem['output_format']}")

                if problem.get("examples"):
                    st.markdown("**Examples**")
                    for ex in problem["examples"]:
                        st.code(ex, language="text")

                if problem.get("constraints"):
                    st.markdown("**Constraints**")
                    for con in problem["constraints"]:
                        st.markdown(f"- `{con}`")

                # Progressive Hints
                hints = problem.get("hints", [])
                if hints:
                    h_lvl = int(st.session_state.get("coding_hint_level", 0))
                    hc1, hc2 = st.columns(2)
                    with hc1:
                        if h_lvl < len(hints):
                            if st.button(f"💡 Reveal Hint {h_lvl + 1}/{len(hints)}", key=f"hint_btn_{pid}", use_container_width=True):
                                st.session_state["coding_hint_level"] = h_lvl + 1
                                st.rerun()
                    with hc2:
                        if problem.get("bug_explanation") and not st.session_state.get("coding_reveal_solution"):
                            if st.button("🔎 Reveal Bug Explanation", key=f"bug_btn_{pid}", use_container_width=True):
                                st.session_state["coding_reveal_solution"] = True
                                st.rerun()

                    for idx in range(min(h_lvl, len(hints))):
                        st.info(hints[idx])

                    if st.session_state.get("coding_reveal_solution") and problem.get("bug_explanation"):
                        st.warning(problem["bug_explanation"])

            with right:
                code = render_code_editor(
                    starter_code=problem.get("starter_code", ""),
                    language=problem.get("language", language),
                    key=f"code_{pid}",
                )
                st.text_input(
                    "Explain Your Approach (Interview Mode — Optional)",
                    placeholder="Briefly describe your algorithm and time/space trade-offs...",
                    key=f"approach_{pid}",
                )

                b_run, b_sub = st.columns(2)
                with b_run:
                    if st.button("▶️ Run Sample Tests", use_container_width=True, key=f"run_btn_{pid}"):
                        with st.spinner("Executing sample test cases in sandbox..."):
                            try:
                                res = api_client.run_sample_code(token, pid, problem.get("language", language), code)
                                res["is_sample_run"] = True
                                st.session_state["coding_result"] = res
                                st.rerun()
                            except ApiClientError as exc:
                                render_error_message(str(exc), title="Run Failed")
                with b_sub:
                    if st.button("✅ Submit Solution", type="primary", use_container_width=True, key=f"sub_btn_{pid}"):
                        with st.spinner("Running all tests (including hidden) & generating AI review..."):
                            try:
                                res = api_client.submit_code(token, pid, problem.get("language", language), code)
                                res["is_sample_run"] = False
                                st.session_state["coding_result"] = res
                                if problem.get("bug_explanation"):
                                    st.session_state["coding_reveal_solution"] = True
                                st.rerun()
                            except ApiClientError as exc:
                                render_error_message(str(exc), title="Submission Failed")

            result = st.session_state.get("coding_result")
            if result:
                st.markdown("---")
                passed = result["passed_cases"]
                total = result["total_cases"]
                run_tag = "Sample Run" if result.get("is_sample_run") else "Full Submission"
                if result["all_passed"]:
                    st.success(f"{run_tag}: All {passed}/{total} test cases passed!")
                else:
                    st.warning(f"{run_tag}: Passed {passed}/{total} test cases.")

                st.caption("Memory usage: Not measured in isolated subprocess sandbox.")
                for tc in result.get("results", []):
                    icon = "✅" if tc["passed"] else "❌"
                    tag = " [Hidden]" if tc.get("is_hidden") else ""
                    with st.expander(f"{icon} Test Case {tc['case_number']}{tag} ({tc['execution_time_ms']} ms)"):
                        st.code(
                            f"Input:\n{tc['input_data']}\nExpected:\n{tc['expected_output']}\nActual:\n{tc['actual_output']}",
                            language="text",
                        )
                        if tc.get("error"):
                            st.error(tc["error"])

                fb = result.get("ai_feedback")
                if fb:
                    st.markdown("### AI Code Review & Complexity Analysis")
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Time Complexity", fb.get("time_complexity", "N/A"))
                    m2.metric("Space Complexity", fb.get("space_complexity", "N/A"))
                    m3.metric("Code Quality", f"{fb.get('code_quality_score', 0):.1f} / 10")
                    if fb.get("overall_feedback"):
                        st.info(fb["overall_feedback"])
                    if fb.get("improvements"):
                        for imp in fb["improvements"]:
                            st.write(f"• {imp}")

    # ── TAB 2: Submission History ──────────────────────────────────────────
    with tabs[1]:
        try:
            history = api_client.get_coding_history(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load submission history")
            history = []

        if not history:
            render_empty_state("No Coding Submissions Yet", "Submit a solution in the Coding Lab to track your history.", use_illustration=False)
        else:
            for sub in history[:20]:
                status_txt = "Passed" if sub.get("all_passed") else f"{sub.get('passed_cases', 0)}/{sub.get('total_cases', 0)}"
                badge_cls = "tiq-badge-success" if sub.get("all_passed") else "tiq-badge-warning"
                st.markdown(
                    f"""
                    <div class="tiq-card" style="padding:0.8rem 1.1rem; margin-bottom:0.5rem; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
                        <div>
                            <strong>{html.escape(sub.get('problem_title', 'Coding Problem'))}</strong>
                            <div style="font-size:0.8rem; color:var(--text-muted);">
                                {html.escape(str(sub.get('language', '')).upper())} • {html.escape(sub.get('difficulty', 'Medium'))} • {html.escape(sub.get('topic', 'Arrays'))} • {html.escape(str(sub.get('submitted_at', ''))[:16])}
                            </div>
                        </div>
                        <span class="tiq-badge {badge_cls}" style="margin:0;">{html.escape(status_txt)}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # ── TAB 3: Real Coding Analytics ───────────────────────────────────────
    with tabs[2]:
        try:
            ca = api_client.get_coding_analytics(token)
        except ApiClientError as exc:
            render_error_message(str(exc), title="Could not load coding analytics")
            return

        a1, a2, a3, a4 = st.columns(4)
        with a1:
            render_kpi_card("Total Submissions", str(ca.get("total_submissions", 0)), "Evaluated runs", icon="📝")
        with a2:
            render_kpi_card("Problems Attempted", str(ca.get("unique_problems_attempted", 0)), "Unique challenges", icon="🎯")
        with a3:
            render_kpi_card("Problems Solved", str(ca.get("unique_problems_solved", 0)), "All test cases passed", icon="✅")
        with a4:
            render_kpi_card("Success Rate", f"{ca.get('success_rate', 0):.1f}%", "Submission pass rate", icon="📈")

        by_diff = ca.get("by_difficulty", {})
        by_topic = ca.get("by_topic", {})
        if by_diff or by_topic:
            dc1, dc2 = st.columns(2)
            with dc1:
                st.markdown("#### Difficulty Breakdown")
                for d_name, stats in by_diff.items():
                    st.write(f"**{d_name}:** {stats['solved']} solved / {stats['attempted']} submissions")
            with dc2:
                st.markdown("#### Topic Breakdown")
                for t_name, stats in by_topic.items():
                    st.write(f"**{t_name}:** {stats['solved']} solved / {stats['attempted']} submissions")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_coding_interview_page, "Coding Interview")
