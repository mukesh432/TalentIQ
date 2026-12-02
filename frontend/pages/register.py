import streamlit as st
from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_brand_lockup, render_page_header


def render_register_page() -> None:
    render_brand_lockup()
    render_page_header(
        "Create Your Account",
        "Set up your TalentIQ candidate profile for personalized AI interviews.",
        badge="New Candidate",
    )

    with st.form("register_form"):
        full_name = st.text_input("Full Name", placeholder="Rakesh Kumar")
        email = st.text_input("Email Address", placeholder="you@example.com")
        col1, col2 = st.columns(2)
        with col1:
            target_role = st.selectbox(
                "Target Job Role",
                [
                    "Full Stack Developer",
                    "Python Developer",
                    "AI/ML Engineer",
                    "Data Scientist",
                    "Backend Developer",
                    "Java Developer",
                    "Frontend Developer",
                ],
            )
        with col2:
            experience_level = st.selectbox("Experience Level", ["Fresher", "Intermediate", "Experienced"])

        password = st.text_input("Password (min 8 chars)", type="password")
        confirm_password = st.text_input("Confirm Password", type="password")
        submitted = st.form_submit_button("Register & Start", type="primary", use_container_width=True)

    if submitted:
        if not full_name or not email or not password:
            st.error("All fields are required.")
            return
        if len(password) < 8:
            st.error("Password must be at least 8 characters long.")
            return
        if password != confirm_password:
            st.error("Passwords do not match.")
            return

        with st.spinner("Creating your account..."):
            try:
                res = api_client.register(
                    full_name=full_name.strip(),
                    email=email.strip(),
                    password=password,
                    target_role=target_role,
                    experience_level=experience_level,
                )
                st.session_state["auth_token"] = res["access_token"]
                st.session_state["user_email"] = res["email"]
                st.session_state["user_name"] = res["full_name"]
                st.session_state["user_id"] = res["user_id"]
                st.session_state["nav_page"] = "Dashboard"
                st.toast("Account created successfully!", icon="🎉")
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Registration failed: {exc}")

    if st.button("Already have an account? Sign In", use_container_width=True):
        st.session_state["auth_view"] = "login"
        st.rerun()


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_auth_page

    run_standalone_auth_page(render_register_page, "Register")
