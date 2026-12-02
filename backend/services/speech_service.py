import base64
import io
import logging
from typing import Any, Dict, List, Optional, Tuple

from backend.config import get_settings

logger = logging.getLogger(__name__)

SUPPORTED_VOICES: List[Dict[str, str]] = [
    {"voice_id": "en-US-AriaNeural", "name": "Aria (US)", "gender": "Female", "accent": "American English", "language": "English", "lang_code": "en-US"},
    {"voice_id": "en-US-JennyNeural", "name": "Jenny (US)", "gender": "Female", "accent": "American English", "language": "English", "lang_code": "en-US"},
    {"voice_id": "en-US-GuyNeural", "name": "Guy (US)", "gender": "Male", "accent": "American English", "language": "English", "lang_code": "en-US"},
    {"voice_id": "en-US-AndrewNeural", "name": "Andrew (US)", "gender": "Male", "accent": "American English", "language": "English", "lang_code": "en-US"},
    {"voice_id": "en-GB-SoniaNeural", "name": "Sonia (UK)", "gender": "Female", "accent": "British English", "language": "English", "lang_code": "en-GB"},
    {"voice_id": "en-GB-LibbyNeural", "name": "Libby (UK)", "gender": "Female", "accent": "British English", "language": "English", "lang_code": "en-GB"},
    {"voice_id": "en-GB-RyanNeural", "name": "Ryan (UK)", "gender": "Male", "accent": "British English", "language": "English", "lang_code": "en-GB"},
    {"voice_id": "en-IN-NeerjaNeural", "name": "Neerja (India)", "gender": "Female", "accent": "Indian English", "language": "English", "lang_code": "en-IN"},
    {"voice_id": "en-IN-PrabhatNeural", "name": "Prabhat (India)", "gender": "Male", "accent": "Indian English", "language": "English", "lang_code": "en-IN"},
    {"voice_id": "en-AU-NatashaNeural", "name": "Natasha (AU)", "gender": "Female", "accent": "Australian English", "language": "English", "lang_code": "en-AU"},
    {"voice_id": "en-AU-WilliamNeural", "name": "William (AU)", "gender": "Male", "accent": "Australian English", "language": "English", "lang_code": "en-AU"},
    {"voice_id": "hi-IN-SwaraNeural", "name": "Swara (Hindi)", "gender": "Female", "accent": "Hindi", "language": "Hindi", "lang_code": "hi-IN"},
    {"voice_id": "hi-IN-MadhurNeural", "name": "Madhur (Hindi)", "gender": "Male", "accent": "Hindi", "language": "Hindi", "lang_code": "hi-IN"},
]

VOICE_BY_ID: Dict[str, Dict[str, str]] = {v["voice_id"]: v for v in SUPPORTED_VOICES}

EDGE_VOICE_MAP = {
    ("English", "Female"): "en-US-AriaNeural",
    ("English", "Male"): "en-US-GuyNeural",
    ("Hindi", "Female"): "hi-IN-SwaraNeural",
    ("Hindi", "Male"): "hi-IN-MadhurNeural",
    ("Hinglish", "Female"): "en-IN-NeerjaNeural",
    ("Hinglish", "Male"): "en-IN-PrabhatNeural",
}


class SpeechService:
    """Provides Text-to-Speech (Edge-TTS with speed/pitch/voice_id + gTTS fallback) and Speech-to-Text."""

    def __init__(self) -> None:
        self._genai_client = None

    def _get_genai_client(self, api_key: str):
        if self._genai_client is None:
            from google import genai
            from google.genai import types

            self._genai_client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=25000,
                    retry_options=types.HttpRetryOptions(
                        attempts=2,
                        initial_delay=0.5,
                        max_delay=2.0,
                    ),
                ),
            )
        return self._genai_client

    def get_voice_catalog(self) -> Dict[str, Any]:
        settings = get_settings()
        return {
            "engine": settings.TTS_PROVIDER,
            "supports_pitch": settings.TTS_PROVIDER == "edge_tts",
            "supports_speed": True,
            "voices": SUPPORTED_VOICES,
        }

    def resolve_voice_id(
        self,
        language: str = "English",
        voice_gender: str = "Female",
        voice_id: Optional[str] = None,
        accent: Optional[str] = None,
    ) -> str:
        if voice_id and voice_id in VOICE_BY_ID:
            return voice_id
        if accent:
            for v in SUPPORTED_VOICES:
                if v["accent"] == accent and v["gender"] == voice_gender:
                    return v["voice_id"]
            for v in SUPPORTED_VOICES:
                if v["accent"] == accent:
                    return v["voice_id"]
        return EDGE_VOICE_MAP.get((language, voice_gender), "en-US-AriaNeural")

    async def synthesize_speech_detailed(
        self,
        text: str,
        language: str = "English",
        voice_gender: str = "Female",
        voice_id: Optional[str] = None,
        accent: Optional[str] = None,
        speaking_speed: float = 1.0,
        pitch: int = 0,
    ) -> Dict[str, Any]:
        """Synthesize text to base64 MP3 and return engine metadata & any provider error."""
        settings = get_settings()
        if not text.strip():
            return {
                "audio_base64": None,
                "audio_mime_type": None,
                "tts_engine_used": "none",
                "error": "Preview text is empty.",
            }
        if settings.MOCK_AI:
            return {
                "audio_base64": None,
                "audio_mime_type": None,
                "tts_engine_used": "mock",
                "error": None,
            }

        resolved_voice = self.resolve_voice_id(
            language=language, voice_gender=voice_gender, voice_id=voice_id, accent=accent
        )
        rate_pct = int(round((speaking_speed - 1.0) * 100))
        rate_str = f"{rate_pct:+d}%"
        pitch_str = f"{int(pitch):+d}Hz"
        edge_err: Optional[str] = None

        # 1. Edge TTS (supports voice_id, rate, pitch)
        if settings.TTS_PROVIDER == "edge_tts":
            try:
                import edge_tts

                communicate = edge_tts.Communicate(text, resolved_voice, rate=rate_str, pitch=pitch_str)
                audio_chunks = bytearray()
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio_chunks.extend(chunk["data"])
                if audio_chunks:
                    encoded = base64.b64encode(bytes(audio_chunks)).decode("ascii")
                    return {
                        "audio_base64": encoded,
                        "audio_mime_type": "audio/mpeg",
                        "tts_engine_used": "edge_tts",
                        "error": None,
                    }
            except Exception as exc:
                edge_err = f"Edge-TTS unavailable ({type(exc).__name__}: {str(exc)[:120]})"
                logger.warning("Edge TTS failed (%s), checking fallback.", exc)

        # 2. Fallback to gTTS (note: gTTS has no male/female voice selection or pitch control)
        # Never substitute a female gTTS voice when a Male voice was explicitly selected;
        # returning browser_tts lets the frontend use a real Male browser SpeechSynthesis voice.
        if voice_gender == "Male":
            logger.info("Skipping gTTS fallback for Male voice '%s' so browser Male TTS can handle playback.", resolved_voice)
            return {
                "audio_base64": None,
                "audio_mime_type": None,
                "tts_engine_used": "browser_tts",
                "error": edge_err,
            }

        try:
            from gtts import gTTS

            lang_code = "hi" if (language == "Hindi" or accent == "Hindi") else "en"
            tld = "co.in" if accent == "Indian English" else ("co.uk" if accent == "British English" else "com")
            tts = gTTS(text=text, lang=lang_code, tld=tld, slow=(speaking_speed < 0.85))
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            encoded = base64.b64encode(buf.read()).decode("ascii")
            return {
                "audio_base64": encoded,
                "audio_mime_type": "audio/mpeg",
                "tts_engine_used": "gtts",
                "error": edge_err,
            }
        except Exception as exc:
            logger.warning("gTTS fallback also failed: %s", exc)
            return {
                "audio_base64": None,
                "audio_mime_type": None,
                "tts_engine_used": "browser_tts",
                "error": edge_err or f"gTTS failed ({type(exc).__name__})",
            }

    async def synthesize_speech(
        self,
        text: str,
        language: str = "English",
        voice_gender: str = "Female",
        voice_id: Optional[str] = None,
        accent: Optional[str] = None,
        speaking_speed: float = 1.0,
        pitch: int = 0,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Synthesize text to base64 MP3 audio using configured voice, speed, and pitch."""
        res = await self.synthesize_speech_detailed(
            text=text,
            language=language,
            voice_gender=voice_gender,
            voice_id=voice_id,
            accent=accent,
            speaking_speed=speaking_speed,
            pitch=pitch,
        )
        return res.get("audio_base64"), res.get("audio_mime_type")

    def transcribe_audio(
        self,
        audio_bytes: bytes,
        file_ext: str = "wav",
        language: str = "English",
    ) -> str:
        """Transcribe recorded audio bytes into text."""
        settings = get_settings()
        if settings.MOCK_AI:
            return "Mock transcription: I designed the REST API with FastAPI and MongoDB indexing."

        lang_code = "hi-IN" if language == "Hindi" else "en-IN" if language == "Hinglish" else "en-US"

        if file_ext.lower() == "wav":
            try:
                import speech_recognition as sr

                recognizer = sr.Recognizer()
                with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
                    audio_data = recognizer.record(source)
                transcript = recognizer.recognize_google(audio_data, language=lang_code)
                if transcript.strip():
                    return transcript.strip()
            except Exception as exc:
                logger.warning("SpeechRecognition WAV transcription failed: %s", exc)

        if settings.GEMINI_API_KEY.strip():
            try:
                from google.genai import types

                mime_map = {
                    "wav": "audio/wav",
                    "mp3": "audio/mp3",
                    "webm": "audio/webm",
                    "ogg": "audio/ogg",
                    "m4a": "audio/mp4",
                }
                mime_type = mime_map.get(file_ext.lower(), "audio/wav")
                client = self._get_genai_client(settings.GEMINI_API_KEY)
                response = client.models.generate_content(
                    model=settings.GEMINI_MODEL,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                        (
                            f"Transcribe this candidate interview answer verbatim in {language}. "
                            "Return only the transcribed text without extra commentary."
                        ),
                    ],
                )
                text = (getattr(response, "text", None) or "").strip()
                if text:
                    return text
            except Exception as exc:
                err_msg = str(exc)
                logger.warning("Gemini audio transcription failed: %s", type(exc).__name__)
                if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "quota" in err_msg.lower():
                    raise RuntimeError(
                        "Gemini API quota exhausted during speech transcription. Please wait a moment or use Manual Text Answer."
                    ) from exc

        raise RuntimeError(
            "Unable to transcribe audio. Please ensure a clear WAV recording or type your answer."
        )


speech_service = SpeechService()
