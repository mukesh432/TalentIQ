"""
Unit tests for TalentIQ AI Interviewer visual assets and 4-state avatar component.
"""

from pathlib import Path
from frontend.components.avatar import (
    AVATAR_STATES,
    get_asset_data_uri,
    get_avatar_data_uri,
    render_interviewer_avatar,
)


def test_visual_assets_exist_and_load():
    assets_dir = Path(__file__).resolve().parents[2] / "frontend" / "assets"
    expected = [
        "interviewer_male.webp",
        "interviewer_female.webp",
        "neural_network_bg.webp",
        "empty_state_illustration.webp",
    ]
    for name in expected:
        assert (assets_dir / name).is_file(), f"Missing asset: {name}"
        uri = get_asset_data_uri(name)
        assert uri.startswith("data:image/webp;base64,"), f"Invalid data URI for {name}"


def test_male_and_female_avatar_selection():
    male_uri = get_avatar_data_uri("Male")
    female_uri = get_avatar_data_uri("Female")
    assert male_uri.startswith("data:image/webp;base64,")
    assert female_uri.startswith("data:image/webp;base64,")
    assert male_uri != female_uri


def test_missing_asset_graceful_fallback():
    assert get_asset_data_uri("does_not_exist_123.webp") == ""
    assert get_asset_data_uri("../secrets.txt") == ""


def test_render_interviewer_avatar_all_states(monkeypatch):
    captured = []
    monkeypatch.setattr("streamlit.markdown", lambda body, **kw: captured.append(body))

    for state in AVATAR_STATES:
        captured.clear()
        render_interviewer_avatar(
            persona="AI Technical Interviewer",
            voice_gender="Male",
            state=state,
        )
        assert len(captured) == 1
        html_out = captured[0]
        assert "TalentIQ Male AI Interviewer" in html_out
        assert f"tiq-av-{state}" in html_out
        assert "prefers-reduced-motion: reduce" in html_out
