import base64
from functools import lru_cache
import html
from pathlib import Path
from typing import Literal, Optional
import streamlit as st

AvatarState = Literal["idle", "listening", "speaking", "thinking"]
AVATAR_STATES = ("idle", "listening", "speaking", "thinking")

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

_MIME_BY_EXT = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


@lru_cache(maxsize=16)
def get_asset_data_uri(filename: str) -> str:
    """Return a cached base64 data URI for an image inside frontend/assets, or '' if missing."""
    try:
        path = (_ASSETS_DIR / filename).resolve()
        if not path.is_file() or _ASSETS_DIR.resolve() not in path.parents:
            return ""
        mime = _MIME_BY_EXT.get(path.suffix.lower(), "application/octet-stream")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    except Exception:
        return ""


def get_avatar_data_uri(voice_gender: str = "Female") -> str:
    """Return the portrait data URI for Male or Female AI interviewer."""
    is_male = str(voice_gender).strip().lower() == "male"
    filename = "interviewer_male.webp" if is_male else "interviewer_female.webp"
    return get_asset_data_uri(filename)


def _normalize_state(state: Optional[str], is_speaking: bool) -> str:
    if state:
        cleaned = state.strip().lower()
        if cleaned in AVATAR_STATES:
            return cleaned
    return "speaking" if is_speaking else "idle"


def render_interviewer_avatar(
    persona: str,
    is_speaking: bool = False,
    voice_gender: str = "Female",
    state: Optional[str] = None,
    size: int = 68,
) -> None:
    """
    Render the TalentIQ AI Interviewer Avatar card supporting 4 states:
    idle, listening, speaking, thinking — with theme awareness, reduced-motion
    support, descriptive alt text, and graceful fallback if the image fails.
    """
    resolved_state = _normalize_state(state, is_speaking)
    gender_label = "Male" if str(voice_gender).strip().lower() == "male" else "Female"
    data_uri = get_avatar_data_uri(gender_label)
    safe_persona = html.escape(persona or "AI Interviewer")

    state_meta = {
        "idle": ("Ready", "tiq-av-idle", "Awaiting next prompt", "tiq-badge-neutral"),
        "listening": ("Listening", "tiq-av-listening", "Listening to your response...", "tiq-badge-success"),
        "speaking": ("Speaking", "tiq-av-speaking", "Speaking interview question...", "tiq-badge"),
        "thinking": ("Thinking", "tiq-av-thinking", "Analyzing response & preparing next step...", "tiq-badge-warning"),
    }[resolved_state]
    badge_text, ring_cls, status_label, badge_cls = state_meta

    alt_text = html.escape(
        f"TalentIQ {gender_label} AI Interviewer ({persona or 'AI Interviewer'}) portrait — {badge_text}"
    )

    if resolved_state == "speaking":
        indicator_html = (
            '<span class="tiq-av-waves" aria-hidden="true">'
            "<span></span><span></span><span></span><span></span>"
            "</span>"
        )
    elif resolved_state == "thinking":
        indicator_html = (
            '<span class="tiq-av-dots" aria-hidden="true">'
            "<span></span><span></span><span></span>"
            "</span>"
        )
    elif resolved_state == "listening":
        indicator_html = '<span class="tiq-av-mic-dot" aria-hidden="true"></span>'
    else:
        indicator_html = ""

    if data_uri:
        media_html = (
            f'<img src="{data_uri}" alt="{alt_text}" width="{size}" height="{size}" '
            f'class="tiq-av-img" '
            f'onerror="this.style.display=\'none\'; this.nextElementSibling.style.display=\'flex\';" />'
            f'<div class="tiq-av-fallback" style="display:none;">IQ</div>'
        )
    else:
        media_html = f'<div class="tiq-av-fallback" aria-label="{alt_text}">IQ</div>'

    st.markdown(
        f"""
        <style>
        .tiq-av-card {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            flex-wrap: wrap;
            background: var(--bg-surface, #11111B);
            border: 1px solid var(--border-color, #272738);
            border-radius: 16px;
            padding: 0.95rem 1.25rem;
            margin-bottom: 1rem;
            box-shadow: var(--shadow-sm, 0 2px 10px rgba(0,0,0,0.2));
        }}
        .tiq-av-left {{
            display: flex;
            align-items: center;
            gap: 0.95rem;
            min-width: 0;
        }}
        .tiq-av-frame {{
            position: relative;
            width: {size}px;
            height: {size}px;
            border-radius: 50%;
            flex-shrink: 0;
            padding: 3px;
            background: var(--border-color, #272738);
            transition: box-shadow 0.25s ease, transform 0.25s ease;
        }}
        .tiq-av-img {{
            width: 100%;
            height: 100%;
            border-radius: 50%;
            object-fit: cover;
            display: block;
        }}
        .tiq-av-fallback {{
            width: 100%;
            height: 100%;
            border-radius: 50%;
            background: linear-gradient(135deg, var(--primary, #8B5CF6), var(--accent, #6366F1));
            color: #FFFFFF;
            font-weight: 700;
            font-size: 1.15rem;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .tiq-av-idle {{
            box-shadow: 0 0 0 3px var(--accent-glow, rgba(139,92,246,0.18));
            animation: tiqIdleBreath 3.2s infinite ease-in-out;
        }}
        .tiq-av-speaking {{
            background: linear-gradient(135deg, var(--primary, #8B5CF6), var(--accent, #6366F1));
            box-shadow: 0 0 0 5px var(--accent-glow, rgba(139,92,246,0.28));
            animation: tiqSpeakPulse 1.4s infinite ease-in-out;
        }}
        .tiq-av-listening {{
            background: var(--success, #10B981);
            box-shadow: 0 0 0 5px var(--success-soft, rgba(16,185,129,0.22));
            animation: tiqListenPulse 1.6s infinite ease-in-out;
        }}
        .tiq-av-thinking {{
            background: conic-gradient(from 0deg, var(--warning, #F59E0B), var(--primary, #8B5CF6), var(--warning, #F59E0B));
            box-shadow: 0 0 0 4px var(--warning-soft, rgba(245,158,11,0.2));
        }}
        .tiq-av-waves {{
            display: inline-flex;
            align-items: center;
            gap: 2.5px;
            height: 14px;
            margin-left: 6px;
        }}
        .tiq-av-waves span {{
            width: 3px;
            height: 5px;
            border-radius: 2px;
            background: currentColor;
            animation: tiqWaveBar 0.85s infinite ease-in-out;
        }}
        .tiq-av-waves span:nth-child(2) {{ animation-delay: 0.14s; }}
        .tiq-av-waves span:nth-child(3) {{ animation-delay: 0.28s; }}
        .tiq-av-waves span:nth-child(4) {{ animation-delay: 0.42s; }}
        .tiq-av-dots {{
            display: inline-flex;
            align-items: center;
            gap: 3px;
            margin-left: 6px;
        }}
        .tiq-av-dots span {{
            width: 5px;
            height: 5px;
            border-radius: 50%;
            background: currentColor;
            animation: tiqDotPulse 1.1s infinite ease-in-out;
        }}
        .tiq-av-dots span:nth-child(2) {{ animation-delay: 0.2s; }}
        .tiq-av-dots span:nth-child(3) {{ animation-delay: 0.4s; }}
        .tiq-av-mic-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--success, #10B981);
            display: inline-block;
            margin-left: 6px;
            animation: tiqDotPulse 1.1s infinite ease-in-out;
        }}
        @keyframes tiqIdleBreath {{
            0%, 100% {{ transform: scale(1); }}
            50% {{ transform: scale(1.02); }}
        }}
        @keyframes tiqSpeakPulse {{
            0%, 100% {{ transform: scale(1); }}
            50% {{ transform: scale(1.045); }}
        }}
        @keyframes tiqListenPulse {{
            0%, 100% {{ box-shadow: 0 0 0 3px var(--success-soft, rgba(16,185,129,0.18)); }}
            50% {{ box-shadow: 0 0 0 7px var(--success-soft, rgba(16,185,129,0.30)); }}
        }}
        @keyframes tiqWaveBar {{
            0%, 100% {{ height: 4px; }}
            50% {{ height: 14px; }}
        }}
        @keyframes tiqDotPulse {{
            0%, 100% {{ opacity: 0.35; transform: scale(0.85); }}
            50% {{ opacity: 1; transform: scale(1.15); }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            .tiq-av-idle, .tiq-av-speaking, .tiq-av-listening,
            .tiq-av-waves span, .tiq-av-dots span, .tiq-av-mic-dot {{
                animation: none !important;
            }}
        }}
        @media (max-width: 600px) {{
            .tiq-av-card {{ padding: 0.85rem 1rem; }}
        }}
        </style>
        <div class="tiq-av-card" role="region" aria-label="AI Interviewer Status">
            <div class="tiq-av-left">
                <div class="tiq-av-frame {ring_cls}">
                    {media_html}
                </div>
                <div>
                    <div style="font-weight:700; font-size:1.02rem; color:var(--text-primary, #F8FAFC);">
                        {safe_persona}
                    </div>
                    <div style="font-size:0.84rem; color:var(--text-muted, #A1A1AA);">
                        TalentIQ Voice Interviewer • {gender_label} Voice
                    </div>
                    <div style="font-size:0.8rem; color:var(--secondary, #A78BFA); margin-top:2px;">
                        {html.escape(status_label)}
                    </div>
                </div>
            </div>
            <span class="tiq-badge {badge_cls}">
                {html.escape(badge_text)} {indicator_html}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
