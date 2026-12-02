import asyncio
import logging
import time
import uuid
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status

from backend.config import get_settings
from backend.services.gemini_service import GeminiServiceError
from backend.services.interview_service import interview_service
from backend.services.speech_service import speech_service
from backend.utils.rate_limiter import rate_limit_ai
from backend.utils.security import get_current_user
from backend.utils.validators import validate_and_read_audio
from shared.schemas.auth import MessageResponse
from shared.schemas.interview import (
    InterviewAnswerSubmit,
    InterviewConfigCreate,
    InterviewSessionOut,
    InterviewTurnResponse,
)

router = APIRouter(prefix="/api/interviews", tags=["Interviews"])
logger = logging.getLogger(__name__)


@router.post("/start", response_model=InterviewSessionOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
async def start_interview(
    config: InterviewConfigCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return await interview_service.start_interview(current_user, config)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/", response_model=List[Dict[str, Any]])
def list_interviews(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return interview_service.list_interviews(current_user["id"])


# ── Speech endpoints MUST be before /{interview_id} to avoid route shadowing ──

@router.post("/speech/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Form("English"),
    x_correlation_id: str | None = Header(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str]:
    cid = x_correlation_id or uuid.uuid4().hex[:8]
    t0 = time.perf_counter()
    settings = get_settings()
    _, ext, audio_bytes = await validate_and_read_audio(file, max_size_mb=settings.MAX_AUDIO_UPLOAD_MB)
    logger.info("[%s] STT start (ext=%s, bytes=%d, lang=%s)", cid, ext, len(audio_bytes), language)
    try:
        transcript = await asyncio.wait_for(
            asyncio.to_thread(
                speech_service.transcribe_audio,
                audio_bytes=audio_bytes,
                file_ext=ext,
                language=language,
            ),
            timeout=35.0,
        )
        logger.info("[%s] STT success (%dms, chars=%d)", cid, round((time.perf_counter() - t0) * 1000), len(transcript))
        return {"transcript": transcript}
    except asyncio.TimeoutError as exc:
        logger.warning("[%s] STT timeout after %dms", cid, round((time.perf_counter() - t0) * 1000))
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Speech transcription timed out. Please retry or use Manual Text Answer.",
        ) from exc
    except RuntimeError as exc:
        logger.warning("[%s] STT failed (%dms): %s", cid, round((time.perf_counter() - t0) * 1000), type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/speech/synthesize")
async def synthesize_speech(
    text: str = Form(...),
    language: str = Form("English"),
    voice_gender: str = Form("Female"),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    audio_b64, mime = await speech_service.synthesize_speech(
        text=text, language=language, voice_gender=voice_gender
    )
    return {"audio_base64": audio_b64, "audio_mime_type": mime}


@router.post("/speech/test-voice")
async def test_voice(
    text: str = Form(default="Hello! I am your AI interviewer. This is a voice preview."),
    voice_id: str = Form(default="en-US-AriaNeural"),
    speaking_speed: float = Form(default=1.0),
    pitch: int = Form(default=0),
    language: str = Form(default="English"),
    voice_gender: str = Form(default="Female"),
    accent: str = Form(default="American English"),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Preview a voice with custom settings without starting an interview."""
    return await speech_service.synthesize_speech_detailed(
        text=text,
        language=language,
        voice_gender=voice_gender,
        voice_id=voice_id,
        accent=accent,
        speaking_speed=speaking_speed,
        pitch=pitch,
    )


@router.get("/speech/voices")
def get_voice_catalog(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Return the full supported voice catalog with engine capabilities."""
    return speech_service.get_voice_catalog()


# ── Interview-ID-scoped endpoints (after all /speech/* routes) ─────────────

@router.get("/{interview_id}", response_model=InterviewSessionOut)
def get_interview(interview_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    detail = interview_service.get_interview_detail(current_user["id"], interview_id)
    if not detail:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return detail


@router.post("/{interview_id}/answer", response_model=InterviewTurnResponse, dependencies=[Depends(rate_limit_ai)])
async def submit_answer(
    interview_id: str,
    payload: InterviewAnswerSubmit,
    x_correlation_id: str | None = Header(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    cid = x_correlation_id or uuid.uuid4().hex[:8]
    t0 = time.perf_counter()
    logger.info("[%s] submit_answer start (mode=%s)", cid, payload.input_mode)
    try:
        res = await interview_service.submit_answer(
            user_id=current_user["id"],
            interview_id=interview_id,
            question_id=payload.question_id,
            answer_text=payload.answer_text,
            input_mode=payload.input_mode,
            speaking_duration_seconds=payload.speaking_duration_seconds,
        )
        logger.info("[%s] submit_answer success (%dms, status=%s)", cid, round((time.perf_counter() - t0) * 1000), res.get("status"))
        return res
    except KeyError as exc:
        logger.warning("[%s] submit_answer 404 (%dms)", cid, round((time.perf_counter() - t0) * 1000))
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        logger.warning("[%s] submit_answer 400 (%dms): %s", cid, round((time.perf_counter() - t0) * 1000), type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        logger.warning("[%s] submit_answer 502 (%dms): %s", cid, round((time.perf_counter() - t0) * 1000), type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/{interview_id}/end")
async def end_interview(
    interview_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return await interview_service.end_interview(current_user["id"], interview_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{interview_id}", response_model=MessageResponse)
def delete_interview(interview_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> MessageResponse:
    deleted = interview_service.delete_interview(current_user["id"], interview_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return MessageResponse(message="Interview session and associated records deleted.")
