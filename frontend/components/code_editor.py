import streamlit as st


def render_code_editor(
    starter_code: str,
    language: str,
    key: str = "code_editor_area",
    height: int = 360,
) -> str:
    """Render a clean monospace code editor with Reset and Expanded View controls."""
    c_info, c_exp, c_rst = st.columns([3, 1.1, 1])
    with c_info:
        st.caption(f"Language: **{language.upper()}** — Read from `stdin`, write to `stdout`.")
    with c_exp:
        expanded = st.checkbox("Expand", value=False, key=f"{key}_expand")
    with c_rst:
        if st.button("Reset Code", key=f"{key}_reset", use_container_width=True):
            st.session_state[key] = starter_code
            st.rerun()

    st.markdown(
        """
        <style>
        textarea[aria-label="Solution Code"] {
            font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace) !important;
            font-size: 0.9rem !important;
            line-height: 1.5 !important;
            tab-size: 4 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    return st.text_area(
        "Solution Code",
        value=starter_code,
        height=560 if expanded else height,
        key=key,
        help="Write your complete solution and use Run Sample Tests or Submit Solution.",
    )
