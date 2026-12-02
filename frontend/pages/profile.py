import base64
import html
from typing import Any, Dict, List
import streamlit as st

from frontend.api_client import ApiClientError, api_client
from frontend.components.cards import render_page_header, render_pills


def _csv_to_list(text: str) -> List[str]:
    return [item.strip() for item in text.split(",") if item.strip()]


def _compute_completion(profile: Dict[str, Any]) -> tuple[int, List[str]]:
    checks = [
        ("Full Name", bool((profile.get("full_name") or "").strip())),
        ("Target Role", bool((profile.get("target_role") or "").strip())),
        ("Education", bool((profile.get("education") or "").strip())),
        ("College / University", bool((profile.get("college") or "").strip())),
        ("Degree", bool((profile.get("degree") or "").strip())),
        ("Specialization", bool((profile.get("specialization") or "").strip())),
        ("Skills", bool(profile.get("skills"))),
        ("Preferred Job Roles", bool(profile.get("preferred_job_roles"))),
        ("Career Interests", bool(profile.get("career_interests"))),
        ("Career Objective", bool((profile.get("career_objective") or "").strip())),
        ("Bio", bool((profile.get("bio") or "").strip())),
        ("Profile Photo", bool(profile.get("profile_photo_base64"))),
    ]
    done = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    pct = int(round((done / len(checks)) * 100))
    return pct, missing


def _initials(name: str) -> str:
    parts = [p[0].upper() for p in name.split() if p]
    return "".join(parts[:2]) or "TI"


def render_profile_page(token: str) -> None:
    render_page_header(
        "Candidate Profile",
        "Manage your personal details, academic background, skills, and career goals.",
        badge="Profile",
        badge_variant="neutral",
    )

    try:
        profile = api_client.get_profile(token)
    except ApiClientError as exc:
        st.error(f"Could not load profile: {exc}")
        return

    full_name_val = str(profile.get("full_name") or "Candidate")
    email_val = str(profile.get("email") or "")
    pct, missing_fields = _compute_completion(profile)

    # ── Profile Overview Card ──────────────────────────────────────────────
    ov1, ov2 = st.columns([1.2, 2.8])
    with ov1:
        photo_b64 = profile.get("profile_photo_base64")
        photo_mime = profile.get("profile_photo_mime") or "image/png"
        if photo_b64:
            st.markdown(
                f"""
                <div class="tiq-card" style="text-align:center; padding:1.25rem;">
                    <img src="data:{html.escape(photo_mime)};base64,{photo_b64}"
                         alt="Profile Photo"
                         style="width:128px; height:128px; border-radius:50%; object-fit:cover; border:3px solid var(--primary); margin-bottom:0.75rem;" />
                    <div style="font-weight:700; font-size:1.05rem; color:var(--text-primary);">{html.escape(full_name_val)}</div>
                    <div style="font-size:0.82rem; color:var(--text-muted); word-break:break-all;">{html.escape(email_val)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            initials = html.escape(_initials(full_name_val))
            st.markdown(
                f"""
                <div class="tiq-card" style="text-align:center; padding:1.25rem;">
                    <div style="
                        width:112px; height:112px; border-radius:50%; margin:0 auto 0.75rem auto;
                        display:flex; align-items:center; justify-content:center;
                        background:linear-gradient(135deg, var(--primary), var(--accent));
                        color:#FFFFFF; font-size:2rem; font-weight:800; letter-spacing:1px;
                    ">{initials}</div>
                    <div style="font-weight:700; font-size:1.05rem; color:var(--text-primary);">{html.escape(full_name_val)}</div>
                    <div style="font-size:0.82rem; color:var(--text-muted); word-break:break-all;">{html.escape(email_val)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with ov2:
        st.markdown("#### Profile Completion & Summary")
        st.progress(pct / 100.0, text=f"Profile Completion: {pct}%")
        if missing_fields:
            st.caption("Complete for better personalization: " + ", ".join(missing_fields[:5]))
        else:
            st.caption("Your TalentIQ profile is 100% complete.")

        s1, s2, s3 = st.columns(3)
        with s1:
            st.markdown(f"**Target Role**\n\n{profile.get('target_role') or 'Not specified'}")
            st.markdown(f"**Experience Level**\n\n{profile.get('experience_level') or 'Not specified'}")
        with s2:
            edu_line = profile.get("degree") or profile.get("education") or "Not specified"
            st.markdown(f"**Education / Degree**\n\n{edu_line}")
            st.markdown(f"**College / University**\n\n{profile.get('college') or 'Not specified'}")
        with s3:
            st.markdown(f"**Specialization**\n\n{profile.get('specialization') or 'Not specified'}")
            grad_yr = profile.get("graduation_year")
            st.markdown(f"**Graduation Year**\n\n{grad_yr if grad_yr else 'Not specified'}")

        if profile.get("skills"):
            st.markdown("**Technical Skills**")
            render_pills(profile["skills"])
        if profile.get("preferred_job_roles"):
            st.markdown("**Preferred Job Roles**")
            render_pills(profile["preferred_job_roles"])
        if profile.get("career_interests"):
            st.markdown("**Career Interests**")
            render_pills(profile["career_interests"])

    st.markdown("---")

    # ── Profile Photo Management ───────────────────────────────────────────
    with st.expander("📸 Profile Photo (Upload, Crop/Resize, Replace, or Remove)", expanded=False):
        st.caption("Private to your account. Supported formats: PNG, JPG, WEBP (max 2 MB). Auto-cropped and resized to 256×256.")
        pc1, pc2 = st.columns([2, 1])
        with pc1:
            uploaded_photo = st.file_uploader(
                "Choose a profile image",
                type=["png", "jpg", "jpeg", "webp"],
                key="profile_photo_uploader",
            )
            if uploaded_photo is not None:
                photo_bytes = uploaded_photo.getvalue()
                if len(photo_bytes) == 0:
                    st.error("Selected file is empty.")
                elif len(photo_bytes) > 2 * 1024 * 1024:
                    st.error("Image exceeds the 2 MB maximum size.")
                else:
                    st.image(photo_bytes, caption="Preview before upload", width=160)
                    if st.button("Upload & Save Photo", type="primary", key="save_photo_btn"):
                        mime_map = {
                            "png": "image/png",
                            "jpg": "image/jpeg",
                            "jpeg": "image/jpeg",
                            "webp": "image/webp",
                        }
                        ext = uploaded_photo.name.rsplit(".", 1)[-1].lower() if "." in uploaded_photo.name else "png"
                        try:
                            api_client.upload_profile_photo(
                                token,
                                uploaded_photo.name,
                                photo_bytes,
                                mime_map.get(ext, "image/png"),
                            )
                            st.toast("Profile photo updated!", icon="📸")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(f"Photo upload failed: {exc}")
        with pc2:
            if profile.get("profile_photo_base64"):
                if st.button("🗑️ Remove Current Photo", type="secondary", use_container_width=True, key="remove_photo_btn"):
                    try:
                        api_client.delete_profile_photo(token)
                        st.toast("Profile photo removed.", icon="🗑️")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(f"Could not remove photo: {exc}")
            else:
                st.info("No profile photo uploaded yet. Showing initials avatar.")

    # ── Personal & Career Information Form ─────────────────────────────────
    st.markdown("### Edit Personal & Academic Information")
    with st.form("profile_form"):
        c_top1, c_top2 = st.columns(2)
        with c_top1:
            full_name = st.text_input("Full Name *", value=profile.get("full_name", ""))
            target_role = st.text_input("Primary Target Role", value=profile.get("target_role", "Full Stack Developer"))
            phone = st.text_input("Phone", value=profile.get("phone") or "")
        with c_top2:
            exp_levels = ["Fresher", "Intermediate", "Experienced"]
            curr_exp = profile.get("experience_level", "Fresher")
            exp_idx = exp_levels.index(curr_exp) if curr_exp in exp_levels else 0
            experience_level = st.selectbox("Experience Level", exp_levels, index=exp_idx)
            skills_str = st.text_input("Technical Skills (comma-separated)", value=", ".join(profile.get("skills", [])))
            preferred_roles_str = st.text_input(
                "Preferred Job Roles (comma-separated)",
                value=", ".join(profile.get("preferred_job_roles", [])),
                placeholder="Backend Engineer, AI Engineer, Full Stack Developer",
            )

        st.markdown("#### Education & Academic Background")
        ed1, ed2, ed3, ed4 = st.columns(4)
        with ed1:
            education = st.text_input("Education Level", value=profile.get("education", ""), placeholder="e.g. Bachelor's")
        with ed2:
            college = st.text_input("College / University", value=profile.get("college", ""), placeholder="e.g. IIT Delhi")
        with ed3:
            degree = st.text_input("Degree", value=profile.get("degree", ""), placeholder="e.g. B.Tech")
        with ed4:
            specialization = st.text_input("Specialization", value=profile.get("specialization", ""), placeholder="e.g. Computer Science")

        ed5, ed6 = st.columns([1, 3])
        with ed5:
            existing_yr = profile.get("graduation_year")
            has_grad_yr = st.checkbox("Set Graduation Year", value=existing_yr is not None)
            graduation_year = st.number_input(
                "Graduation Year",
                min_value=1970,
                max_value=2040,
                value=int(existing_yr) if existing_yr else 2025,
                step=1,
                disabled=not has_grad_yr,
            )
        with ed6:
            career_interests_str = st.text_input(
                "Career Interests (comma-separated)",
                value=", ".join(profile.get("career_interests", [])),
                placeholder="Distributed Systems, Applied AI, Cloud Architecture",
            )

        career_objective = st.text_area(
            "Career Objective",
            value=profile.get("career_objective", ""),
            height=75,
            placeholder="Describe your near-term career goals and target impact...",
        )
        bio = st.text_area("Bio / Professional Summary", value=profile.get("bio", ""), height=90)

        c3, c4 = st.columns(2)
        with c3:
            linkedin_url = st.text_input("LinkedIn URL", value=profile.get("linkedin_url") or "")
        with c4:
            github_url = st.text_input("GitHub URL", value=profile.get("github_url") or "")

        save_btn = st.form_submit_button("Save Profile", type="primary", use_container_width=True)

    if save_btn:
        cleaned_name = full_name.strip()
        if len(cleaned_name) < 2:
            st.error("Full Name must be at least 2 characters.")
            return
        for label, url_val in [("LinkedIn URL", linkedin_url.strip()), ("GitHub URL", github_url.strip())]:
            if url_val and not (url_val.startswith("http://") or url_val.startswith("https://")):
                st.error(f"{label} must start with http:// or https://")
                return

        payload: Dict[str, Any] = {
            "full_name": cleaned_name,
            "target_role": target_role.strip() or "Full Stack Developer",
            "experience_level": experience_level,
            "skills": _csv_to_list(skills_str),
            "preferred_job_roles": _csv_to_list(preferred_roles_str),
            "career_interests": _csv_to_list(career_interests_str),
            "education": education.strip(),
            "college": college.strip(),
            "degree": degree.strip(),
            "specialization": specialization.strip(),
            "graduation_year": int(graduation_year) if has_grad_yr else None,
            "career_objective": career_objective.strip(),
            "bio": bio.strip(),
            "phone": phone.strip() or None,
            "linkedin_url": linkedin_url.strip() or None,
            "github_url": github_url.strip() or None,
        }
        try:
            updated = api_client.update_profile(token, payload)
            st.session_state["user_name"] = updated["full_name"]
            st.toast("Profile updated!", icon="✅")
            st.rerun()
        except ApiClientError as exc:
            st.error(f"Update failed: {exc}")


if __name__ == "__main__":
    from frontend.page_bootstrap import run_standalone_page

    run_standalone_page(render_profile_page, "Profile")
