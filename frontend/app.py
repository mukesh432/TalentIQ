import html
import sys
from pathlib import Path

# Ensure project root is on sys.path when Streamlit runs frontend/app.py directly
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv()

import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_brand_lockup, render_coming_soon_state, render_confirmation_dialog
from frontend.pages.coding_interview import render_coding_interview_page
from frontend.pages.dashboard import render_dashboard_page
from frontend.pages.forgot_password import render_forgot_password_page
from frontend.pages.interview_history import render_interview_history_page
from frontend.pages.interview_setup import render_interview_setup_page
from frontend.pages.live_interview import render_live_interview_page
from frontend.pages.login import render_login_page
from frontend.pages.notes_to_quiz import render_notes_to_quiz_page
from frontend.pages.performance import render_performance_page
from frontend.pages.practice_arena import render_practice_arena_page
from frontend.pages.profile import render_profile_page
from frontend.pages.register import render_register_page
from frontend.pages.resume_studio import render_resume_studio_page
from frontend.pages.settings import render_settings_page
from frontend.styles.theme import inject_theme_css
from frontend.styles.tokens import BRAND_NAME, BRAND_TAGLINE

st.set_page_config(
    page_title=f"{BRAND_NAME} — {BRAND_TAGLINE}",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main() -> None:
    token = st.session_state.get("auth_token")

    # On first authenticated load, fetch persisted theme & voice prefs BEFORE injecting CSS to avoid theme flash
    if token and not st.session_state.get("_prefs_loaded"):
        try:
            profile = api_client.get_profile(token)
            prefs = profile.get("preferences", {})
            if prefs.get("theme") in ("dark", "light"):
                st.session_state["ui_theme"] = prefs["theme"]
            st.session_state["voice_prefs"] = prefs
        except ApiClientError:
            pass
        st.session_state["_prefs_loaded"] = True

    theme = st.session_state.get("ui_theme", "dark")
    inject_theme_css(theme)

    # Unauthenticated view
    if not token:
        with st.sidebar:
            render_brand_lockup()
            st.markdown("---")
            if st.button("Sign In", use_container_width=True):
                st.session_state["auth_view"] = "login"
                st.rerun()
            if st.button("Register", use_container_width=True):
                st.session_state["auth_view"] = "register"
                st.rerun()
            if st.button("Forgot Password", use_container_width=True):
                st.session_state["auth_view"] = "forgot"
                st.rerun()

            st.markdown("---")
            anon_toggle = st.toggle("Dark Mode", value=(theme == "dark"), key="anon_theme_toggle")
            new_anon_theme = "dark" if anon_toggle else "light"
            if new_anon_theme != theme:
                st.session_state["ui_theme"] = new_anon_theme
                st.rerun()

        col_l, col_mid, col_r = st.columns([1, 2.2, 1])
        with col_mid:
            auth_view = st.session_state.get("auth_view", "login")
            if auth_view == "register":
                render_register_page()
            elif auth_view == "forgot":
                render_forgot_password_page()
            else:
                render_login_page()
        return

    # Authenticated Sidebar Navigation
    nav_items = [
        "Dashboard",
        "Interview Setup",
        "Live Interview",
        "Coding Interview",
        "Resume Intelligence Studio",
        "AI Practice Arena",
        "Notes to Quiz",
        "Interview History",
        "Performance Reports",
        "Profile",
        "Settings",
    ]
    nav_labels = {
        "Dashboard": "📊  Dashboard",
        "Interview Setup": "🎯  Interview Setup",
        "Live Interview": "🎙️  Live Interview",
        "Coding Interview": "💻  Coding Interview",
        "Resume Intelligence Studio": "📄  Resume Intelligence Studio",
        "AI Practice Arena": "⚡  AI Practice Arena",
        "Notes to Quiz": "📝  Notes to Quiz",
        "Interview History": "🕒  Interview History",
        "Performance Reports": "📈  Performance Reports",
        "Profile": "👤  Profile",
        "Settings": "⚙️  Settings",
    }
    current_page = st.session_state.get("nav_page", "Dashboard")
    if current_page not in nav_items:
        current_page = "Dashboard"

    with st.sidebar:
        render_brand_lockup()
        st.markdown("---")

        selected = st.radio(
            "Navigation",
            nav_items,
            index=nav_items.index(current_page),
            format_func=lambda name: nav_labels.get(name, name),
            label_visibility="collapsed",
        )
        if selected != current_page:
            st.session_state["nav_page"] = selected
            st.rerun()

        st.markdown("---")
        user_name = html.escape(str(st.session_state.get("user_name", "Candidate")))
        user_email = html.escape(str(st.session_state.get("user_email", "")))
        st.markdown(
            f"""
            <div class="tiq-card" style="padding:0.75rem 0.9rem; margin-bottom:0.65rem;">
                <div style="font-weight:600; font-size:0.88rem; color:var(--text-primary);">{user_name}</div>
                <div style="font-size:0.75rem; color:var(--text-muted); word-break:break-all;">{user_email}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        theme_toggle = st.toggle("Dark Mode", value=(theme == "dark"))
        new_theme = "dark" if theme_toggle else "light"
        if new_theme != theme:
            st.session_state["ui_theme"] = new_theme
            # Persist theme preference to MongoDB
            try:
                _prefs = dict(st.session_state.get("voice_prefs", {}))
                _prefs["theme"] = new_theme
                api_client.update_profile(token, {"preferences": _prefs})
                st.session_state["voice_prefs"] = _prefs
            except ApiClientError:
                pass  # Non-critical — UI still updates
            st.rerun()

        if st.button("Sign Out", use_container_width=True):
            st.session_state["confirm_logout"] = True

        logout_choice = render_confirmation_dialog(
            "confirm_logout",
            "Sign out of TalentIQ?",
            "Your current session will be closed.",
            confirm_label="Yes, Sign Out",
            cancel_label="Stay",
        )
        if logout_choice is True:
            try:
                api_client.logout(token)
            except ApiClientError:
                pass
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()

    # Route to selected page
    page_map = {
        "Dashboard": render_dashboard_page,
        "Interview Setup": render_interview_setup_page,
        "Live Interview": render_live_interview_page,
        "Coding Interview": render_coding_interview_page,
        "Resume Intelligence Studio": render_resume_studio_page,
        "AI Practice Arena": render_practice_arena_page,
        "Notes to Quiz": render_notes_to_quiz_page,
        "Interview History": render_interview_history_page,
        "Performance Reports": render_performance_page,
        "Profile": render_profile_page,
        "Settings": render_settings_page,
    }

    try:
        page_fn = page_map.get(selected, render_dashboard_page)
        page_fn(token)
    except ApiClientError as exc:
        if exc.status_code == 401:
            st.warning("Your session has expired. Please sign in again.")
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()
        st.error(f"API Error: {exc}")
    except Exception as exc:
        st.error(f"An unexpected error occurred while rendering {selected}: {exc}")


if __name__ == "__main__":
    main()
