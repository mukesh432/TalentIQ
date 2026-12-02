from pathlib import Path
from typing import Any, Dict, Optional
import streamlit.components.v1 as components

_COMPONENT_DIR = Path(__file__).resolve().parent
_voice_widget = components.declare_component("voice_interview_widget", path=str(_COMPONENT_DIR))


def render_voice_interview_widget(
    *,
    question_id: str,
    question_number: int,
    total_questions: int,
    question_text: str,
    interviewer_transition: str,
    question_category: str,
    difficulty_tag: str,
    is_follow_up: bool,
    persona: str,
    voice_gender: str,
    language: str,
    audio_base64: Optional[str],
    audio_mime_type: Optional[str],
    silence_duration_ms: int = 4500,
    silence_threshold: float = 0.018,
    max_record_seconds: int = 120,
    prep_seconds: int = 5,
    is_paused: bool = False,
    auto_mode: bool = True,
    theme: str = "dark",
    speaking_speed: float = 1.0,
    pitch: int = 0,
    lang_code: str = "en-US",
    voice_name_hint: str = "",
    avatar_data_uri: str = "",
    playback_volume: float = 1.0,
    personality: str = "Professional",
    error_reset_nonce: int = 0,
    retry_recording_nonce: int = 0,
    key: str = "voice_interview_widget",
) -> Optional[Dict[str, Any]]:
    """Render the automated AI Voice Interviewer + VAD Recorder bi-directional component."""
    if not avatar_data_uri:
        from frontend.components.avatar import get_avatar_data_uri
        avatar_data_uri = get_avatar_data_uri(voice_gender)

    return _voice_widget(
        question_id=question_id,
        question_number=question_number,
        total_questions=total_questions,
        question_text=question_text,
        interviewer_transition=interviewer_transition,
        question_category=question_category,
        difficulty_tag=difficulty_tag,
        is_follow_up=is_follow_up,
        persona=persona,
        voice_gender=voice_gender,
        language=language,
        audio_base64=audio_base64 or "",
        audio_mime_type=audio_mime_type or "audio/mpeg",
        silence_duration_ms=silence_duration_ms,
        silence_threshold=silence_threshold,
        max_record_seconds=max_record_seconds,
        prep_seconds=prep_seconds,
        is_paused=is_paused,
        auto_mode=auto_mode,
        theme=theme,
        speaking_speed=speaking_speed,
        pitch=pitch,
        lang_code=lang_code,
        voice_name_hint=voice_name_hint,
        avatar_data_uri=avatar_data_uri,
        playback_volume=max(0.0, min(1.0, float(playback_volume))),
        personality=personality,
        error_reset_nonce=error_reset_nonce,
        retry_recording_nonce=retry_recording_nonce,
        default=None,
        key=key,
    )
