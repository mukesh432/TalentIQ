import html
from typing import List, Optional
import streamlit as st
from frontend.styles.tokens import BRAND_NAME, BRAND_TAGLINE


def render_brand_lockup(compact: bool = False) -> None:
    """Render the TalentIQ brand mark, name, and optional tagline."""
    tagline_html = "" if compact else f'<div class="tiq-brand-tagline">{html.escape(BRAND_TAGLINE)}</div>'
    st.markdown(
        f"""
        <div class="tiq-brand-lockup">
            <div class="tiq-brand-mark">IQ</div>
            <div>
                <div class="tiq-brand-name">{html.escape(BRAND_NAME)}</div>
                {tagline_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(
    title: str,
    subtitle: str = "",
    badge: Optional[str] = None,
    badge_variant: str = "primary",
) -> None:
    """Render a consistent TalentIQ page header card with optional status badge."""
    safe_title = title.replace("<", "&lt;").replace(">", "&gt;")
    safe_sub = html.escape(subtitle)
    badge_cls = f"tiq-badge tiq-badge-{html.escape(badge_variant)}" if badge_variant != "primary" else "tiq-badge"
    badge_html = f'<span class="{badge_cls}">{html.escape(badge)}</span>' if badge else ""
    sub_html = f'<p class="tiq-page-sub">{safe_sub}</p>' if subtitle else ""
    st.markdown(
        f"""
        <div class="tiq-page-header">
            <div>
                <h2 class="tiq-page-title">{safe_title}</h2>
                {sub_html}
            </div>
            {badge_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    icon: str = "",
    trend: str = "",
) -> None:
    """Render a polished TalentIQ KPI / metric card."""
    safe_label = html.escape(label)
    safe_value = html.escape(value)
    safe_sub = html.escape(subtitle)
    icon_html = f'<span style="margin-right:0.35rem;">{html.escape(icon)}</span>' if icon else ""
    trend_html = (
        f'<span class="tiq-badge" style="margin:0 0 0 0.4rem; padding:0.12rem 0.5rem; font-size:0.7rem;">'
        f'{html.escape(trend)}</span>'
        if trend
        else ""
    )
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{icon_html}{safe_label}</div>
            <div class="kpi-value">{safe_value}</div>
            <div class="kpi-sub">{safe_sub}{trend_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, variant: str = "primary", inline: bool = False) -> None:
    """Render a semantic status badge (primary, success, warning, error, neutral)."""
    cls = "tiq-badge" if variant == "primary" else f"tiq-badge tiq-badge-{html.escape(variant)}"
    markup = f'<span class="{cls}">{html.escape(label)}</span>'
    if not inline:
        st.markdown(markup, unsafe_allow_html=True)


def render_pills(items: List[str], empty_text: str = "None") -> None:
    """Render a wrapped row of themed topic/skill pills."""
    if not items:
        st.caption(empty_text)
        return
    pills_html = "".join(f'<span class="pill-badge">{html.escape(str(item))}</span>' for item in items)
    st.markdown(pills_html, unsafe_allow_html=True)


def render_progress_indicator(label: str, current: int, total: int, helper: str = "") -> None:
    """Render a themed progress bar with step counter and optional helper caption."""
    safe_total = max(1, int(total))
    pct = min(1.0, max(0.0, float(current) / safe_total))
    c_left, c_right = st.columns([3, 1])
    with c_left:
        st.markdown(f"**{html.escape(label)}**")
    with c_right:
        st.markdown(
            f"<div style='text-align:right; color:var(--text-muted); font-size:0.85rem;'>"
            f"{int(current)} / {int(total)}</div>",
            unsafe_allow_html=True,
        )
    st.progress(pct)
    if helper:
        st.caption(helper)


def render_empty_state(title: str, description: str, icon: str = "✨", use_illustration: bool = True) -> None:
    """Render a centered, themed empty state card with optional illustration asset."""
    from frontend.components.avatar import get_asset_data_uri

    illus_uri = get_asset_data_uri("empty_state_illustration.webp") if use_illustration else ""
    if illus_uri:
        visual_html = (
            f'<img src="{illus_uri}" alt="TalentIQ empty state illustration" '
            f'width="180" height="101" '
            f'style="border-radius:12px; margin-bottom:0.85rem; object-fit:cover; border:1px solid var(--border-color);" '
            f'onerror="this.style.display=\'none\';" />'
        )
    else:
        visual_html = f'<div style="font-size: 1.75rem; margin-bottom: 0.45rem;">{html.escape(icon)}</div>'

    st.markdown(
        f"""
        <div class="saas-card" style="text-align:center; padding: 2rem 1.5rem;">
            {visual_html}
            <h4 style="margin: 0 0 0.4rem 0;">{html.escape(title)}</h4>
            <p style="color: var(--text-muted); margin: 0; font-size: 0.92rem;">{html.escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_loading_state(message: str = "Loading...") -> None:
    """Render a themed loading placeholder card."""
    st.markdown(
        f"""
        <div class="tiq-card" style="display:flex; align-items:center; gap:0.75rem; padding:1rem 1.25rem;">
            <span class="tiq-badge">Working</span>
            <span style="color:var(--text-muted); font-size:0.92rem;">{html.escape(message)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_skeleton_cards(count: int = 4) -> None:
    """Render lightweight themed loading skeleton cards."""
    cols = st.columns(max(1, min(6, count)))
    for col in cols:
        with col:
            st.markdown(
                """
                <div class="kpi-card" aria-hidden="true" style="opacity:0.65;">
                    <div style="height:10px; width:55%; background:var(--bg-elevated); border-radius:6px; margin-bottom:0.7rem;"></div>
                    <div style="height:26px; width:42%; background:var(--bg-elevated); border-radius:8px; margin-bottom:0.5rem;"></div>
                    <div style="height:10px; width:70%; background:var(--bg-elevated); border-radius:6px;"></div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_coming_soon_state(
    title: str,
    description: str,
    cta_label: Optional[str] = None,
    cta_page: Optional[str] = None,
) -> None:
    """Render a clear, honest Coming Soon state for future TalentIQ modules."""
    render_page_header(title, description, badge="Coming Soon", badge_variant="warning")
    render_empty_state(
        f"{title} is Under Development",
        "This module is scheduled for an upcoming TalentIQ milestone. In the meantime, you can use all active interview, coding, and analytics workflows.",
        icon="🚀",
    )
    if cta_label and cta_page:
        if st.button(cta_label, type="primary", key=f"cs_cta_{cta_page}"):
            st.session_state["nav_page"] = cta_page
            st.rerun()


def render_error_message(message: str, title: str = "Action Required") -> None:
    """Render a themed error banner."""
    st.markdown(
        f"""
        <div class="tiq-error-banner" role="alert">
            <strong>{html.escape(title)}:</strong> {html.escape(message)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_confirmation_dialog(
    confirm_key: str,
    title: str,
    message: str,
    confirm_label: str = "Confirm",
    cancel_label: str = "Cancel",
) -> Optional[bool]:
    """
    Render an inline themed confirmation panel controlled by `st.session_state[confirm_key]`.
    Returns True if confirmed, False if cancelled, or None while awaiting user choice.
    """
    if not st.session_state.get(confirm_key):
        return None
    st.markdown(
        f"""
        <div class="tiq-card" style="border-color: var(--error); margin-top: 0.5rem;">
            <strong style="color: var(--error);">{html.escape(title)}</strong>
            <p style="margin: 0.35rem 0 0 0; color: var(--text-muted); font-size: 0.9rem;">{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button(confirm_label, key=f"{confirm_key}_yes", type="primary", use_container_width=True):
            st.session_state[confirm_key] = False
            return True
    with c2:
        if st.button(cancel_label, key=f"{confirm_key}_no", use_container_width=True):
            st.session_state[confirm_key] = False
            return False
    return None
