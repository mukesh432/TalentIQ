import base64
from typing import Optional
import streamlit as st

from frontend.api_client import ApiClientError, api_client


def render_tts_audio_player(
    audio_base64: Optional[str],
    mime_type: Optional[str] = "audio/mpeg",
    autoplay: bool = True,
) -> None:
    """Play synthesized AI interviewer speech audio using native Streamlit audio player."""
    if not audio_base64:
        st.caption("Voice audio unavailable (Mock AI or offline TTS mode). Read the question above.")
        return

    try:
        audio_bytes = base64.b64decode(audio_base64)
        st.audio(audio_bytes, format=mime_type or "audio/mpeg", autoplay=autoplay)
    except Exception as exc:
        st.warning(f"Could not play audio: {exc}")


def render_voice_recorder(token: str, language: str, question_id: str) -> Optional[str]:
    """Browser microphone recorder using Streamlit's native audio_input + backend STT."""
    st.markdown("**Record Spoken Answer (Browser Microphone)**")
    try:
        audio_file = st.audio_input("Click microphone to record / stop", key=f"mic_{question_id}")
    except Exception as exc:
        st.warning(f"Microphone component unavailable in this browser: {exc}. Use text input below.")
        return None

    if audio_file is not None:
        audio_bytes = audio_file.getvalue()
        st.audio(audio_bytes, format="audio/wav")
        if st.button("Transcribe Voice Recording", key=f"transcribe_{question_id}", use_container_width=True):
            with st.spinner("Transcribing your voice answer..."):
                try:
                    transcript = api_client.transcribe_audio(
                        token=token,
                        filename=audio_file.name or "answer.wav",
                        audio_bytes=audio_bytes,
                        language=language,
                    )
                    st.success("Transcription complete! Review or edit your answer below before submitting.")
                    return transcript
                except ApiClientError as exc:
                    st.error(f"Speech-to-Text failed: {exc}")
    return None
