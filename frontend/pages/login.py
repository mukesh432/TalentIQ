import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_brand_lockup, render_page_header


def render_login_page() -> None:
    render_brand_lockup()
    render_page_header(
        "Welcome Back",
        "Sign in to continue your TalentIQ AI-powered interview preparation.",
        badge="TalentIQ",
    )

    with st.form("login_form"):
        email = st.text_input("Email Address", placeholder="you@example.com")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

    if submitted:
        if not email or not password:
            st.error("Please enter both email and password.")
            return
        with st.spinner("Authenticating..."):
            try:
                res = api_client.login(email=email.strip(), password=password)
                st.session_state["auth_token"] = res["access_token"]
                st.session_state["user_email"] = res["email"]
                st.session_state["user_name"] = res["full_name"]
                st.session_state["user_id"] = res["user_id"]
                st.session_state["nav_page"] = "Dashboard"
                st.toast("Logged in successfully!", icon="✅")
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Login failed: {exc}")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Create an Account", use_container_width=True):
            st.session_state["auth_view"] = "register"
            st.rerun()
    with col2:
        if st.button("Forgot Password?", use_container_width=True):
            st.session_state["auth_view"] = "forgot"
            st.rerun()


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_auth_page

    run_standalone_auth_page(render_login_page, "Sign In")
