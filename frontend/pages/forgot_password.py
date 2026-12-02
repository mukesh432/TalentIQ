import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_brand_lockup, render_page_header


def render_forgot_password_page() -> None:
    render_brand_lockup()
    render_page_header(
        "Password Recovery",
        "Request a password reset token or reset your password using an issued token.",
        badge="Account Security",
        badge_variant="neutral",
    )

    tab1, tab2 = st.tabs(["1. Request Reset Token", "2. Reset Password"])

    with tab1:
        with st.form("forgot_form"):
            email = st.text_input("Registered Email", placeholder="you@example.com")
            req_btn = st.form_submit_button("Send Reset Instructions", type="primary", use_container_width=True)
        if req_btn:
            if not email:
                st.error("Please enter your registered email.")
            else:
                try:
                    res = api_client.forgot_password(email.strip())
                    st.success(res.get("message", "Reset request processed."))
                    if res.get("reset_token"):
                        st.info(f"Development Reset Token (copy & paste in Tab 2): `{res['reset_token']}`")
                except ApiClientError as exc:
                    st.error(f"Error: {exc}")

    with tab2:
        with st.form("reset_form"):
            token = st.text_input("Reset Token")
            new_pw = st.text_input("New Password (min 8 chars)", type="password")
            confirm_pw = st.text_input("Confirm New Password", type="password")
            rst_btn = st.form_submit_button("Reset Password", type="primary", use_container_width=True)
        if rst_btn:
            if not token or len(new_pw) < 8 or new_pw != confirm_pw:
                st.error("Provide a valid token and matching passwords (min 8 chars).")
            else:
                try:
                    res = api_client.reset_password(token.strip(), new_pw)
                    st.success(res.get("message", "Password reset successful!"))
                except ApiClientError as exc:
                    st.error(f"Reset failed: {exc}")

    if st.button("Back to Sign In", use_container_width=True):
        st.session_state["auth_view"] = "login"
        st.rerun()


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_auth_page

    run_standalone_auth_page(render_forgot_password_page, "Forgot Password")
