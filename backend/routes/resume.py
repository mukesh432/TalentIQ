from typing import Any, Dict, List
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status

from backend.config import get_settings
from backend.services.gemini_service import GeminiServiceError
from backend.services.resume_service import resume_service
from backend.utils.rate_limiter import rate_limit_ai
from backend.utils.security import get_current_user
from backend.utils.validators import validate_and_read_resume
from shared.schemas.auth import MessageResponse
from shared.schemas.resume import (
    JobMatchRequest,
    JobMatchResult,
    ResumeExportRequest,
    ResumeResponse,
    ResumeVersionSaveRequest,
)

router = APIRouter(prefix="/api/resume", tags=["Resume"])


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
async def upload_resume(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    settings = get_settings()
    safe_name, file_type, content = await validate_and_read_resume(file, max_size_mb=settings.MAX_RESUME_SIZE_MB)
    try:
        return resume_service.save_and_analyze(
            user_id=current_user["id"],
            filename=safe_name,
            file_type=file_type,
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/", response_model=List[Dict[str, Any]])
def list_resumes(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return resume_service.list_user_resumes(current_user["id"])


@router.get("/{resume_id}")
def get_resume(resume_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    doc = resume_service.get_resume(current_user["id"], resume_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return doc


@router.delete("/{resume_id}", response_model=MessageResponse)
def delete_resume(resume_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> MessageResponse:
    deleted = resume_service.delete_resume(current_user["id"], resume_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return MessageResponse(message="Resume deleted successfully.")


@router.get("/{resume_id}/studio")
def get_resume_studio(resume_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    try:
        return resume_service.get_studio_payload(current_user["id"], resume_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{resume_id}/match-jd", response_model=JobMatchResult)
def match_resume_to_jd(
    resume_id: str,
    payload: JobMatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return resume_service.match_job_description(current_user["id"], resume_id, payload.job_description)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{resume_id}/versions", status_code=status.HTTP_201_CREATED)
def save_resume_version(
    resume_id: str,
    payload: ResumeVersionSaveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return resume_service.save_version(current_user["id"], resume_id, payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{resume_id}/export")
def export_revised_resume(
    resume_id: str,
    payload: ResumeExportRequest,
    fmt: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    try:
        content, mime, filename = resume_service.export_resume(
            current_user["id"], resume_id, payload.model_dump(), fmt=fmt
        )
        return Response(
            content=content,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
