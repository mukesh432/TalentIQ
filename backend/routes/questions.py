from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.services.coding_service import coding_service
from backend.services.gemini_service import GeminiServiceError
from backend.utils.rate_limiter import rate_limit_ai
from backend.utils.security import get_current_user
from shared.schemas.coding import CodeExecutionResult, CodeSubmissionRequest, CodingLanguage, CodingProblemOut

router = APIRouter(prefix="/api/coding", tags=["Coding Interview"])


@router.get("/languages")
def get_supported_languages(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"languages": coding_service.get_supported_languages()}


@router.post("/problem", response_model=CodingProblemOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
def generate_coding_problem(
    language: CodingLanguage = Query(default=CodingLanguage.PYTHON),
    difficulty: str = Query(default="Medium"),
    job_role: str = Query(default="Software Engineer"),
    topic: str = Query(default="Arrays"),
    mode: str = Query(default="standard"),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return coding_service.generate_problem(
            user_id=current_user["id"],
            language=language,
            difficulty=difficulty,
            job_role=job_role,
            topic=topic,
            mode=mode,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/run", dependencies=[Depends(rate_limit_ai)])
def run_sample_code(
    payload: CodeSubmissionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return coding_service.run_sample_tests(
            user_id=current_user["id"],
            problem_id=payload.problem_id,
            language=payload.language,
            source_code=payload.source_code,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/submit", response_model=CodeExecutionResult, dependencies=[Depends(rate_limit_ai)])
def submit_code(
    payload: CodeSubmissionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return coding_service.evaluate_submission(
            user_id=current_user["id"],
            problem_id=payload.problem_id,
            language=payload.language,
            source_code=payload.source_code,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/history", response_model=List[Dict[str, Any]])
def get_coding_history(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return coding_service.get_submission_history(current_user["id"])


@router.get("/analytics")
def get_coding_analytics(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return coding_service.get_coding_analytics(current_user["id"])
