import sys
from pathlib import Path
from typing import Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from frontend.styles.theme import inject_theme_css


def run_standalone_page(render_fn: Callable[[str], None], page_title: str) -> None:
    """Allow a page inside frontend/pages/ to render properly if accessed directly by URL."""
    st.set_page_config(page_title=f"{page_title} — AI Interview Prep", page_icon="🎯", layout="wide")
    inject_theme_css(st.session_state.get("ui_theme", "dark"))
    token = st.session_state.get("auth_token")
    if not token:
        st.warning("Please sign in from the main application page to access this section.")
        if st.button("Go to Sign In", type="primary"):
            st.switch_page("app.py")
        return
    render_fn(token)


def run_standalone_auth_page(render_fn: Callable[[], None], page_title: str) -> None:
    """Allow an auth page inside frontend/pages/ to render properly if accessed directly by URL."""
    st.set_page_config(page_title=f"{page_title} — AI Interview Prep", page_icon="🎯", layout="wide")
    inject_theme_css(st.session_state.get("ui_theme", "dark"))
    render_fn()
