from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, status

from backend.services.arena_service import arena_service
from backend.services.gemini_service import GeminiServiceError
from backend.utils.rate_limiter import rate_limit_ai
from backend.utils.security import get_current_user
from shared.schemas.arena import (
    ArenaAnswerSaveRequest,
    ArenaAttemptOut,
    ArenaCheckRequest,
    ArenaQuizConfig,
)

router = APIRouter(prefix="/api/arena", tags=["AI Practice Arena"])


@router.get("/catalog")
def get_arena_catalog(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return arena_service.get_catalog()


@router.post("/start", response_model=ArenaAttemptOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
def start_arena_attempt(
    config: ArenaQuizConfig,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return arena_service.start_attempt(current_user["id"], config)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/attempts", response_model=List[Dict[str, Any]])
def list_arena_attempts(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return arena_service.list_attempts(current_user["id"])


@router.get("/attempts/{attempt_id}", response_model=ArenaAttemptOut)
def get_arena_attempt(attempt_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    att = arena_service.get_attempt(current_user["id"], attempt_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Practice attempt not found.")
    return att


@router.post("/attempts/{attempt_id}/save")
def save_arena_answer(
    attempt_id: str,
    payload: ArenaAnswerSaveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return arena_service.save_answer(
            user_id=current_user["id"],
            attempt_id=attempt_id,
            question_id=payload.question_id,
            answer=payload.answer,
            marked_for_review=payload.marked_for_review,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/attempts/{attempt_id}/check")
def check_arena_answer(
    attempt_id: str,
    payload: ArenaCheckRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return arena_service.check_learning_answer(
            user_id=current_user["id"],
            attempt_id=attempt_id,
            question_id=payload.question_id,
            answer=payload.answer,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/attempts/{attempt_id}/submit", response_model=ArenaAttemptOut)
def submit_arena_attempt(
    attempt_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return arena_service.submit_attempt(current_user["id"], attempt_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/recommendations")
def get_arena_recommendations(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return arena_service.get_recommendations(current_user["id"])
