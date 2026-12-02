from pathlib import Path
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status

from backend.services.notes_service import ALLOWED_NOTE_EXTENSIONS, MAX_NOTE_SIZE_MB, notes_service
from backend.utils.rate_limiter import rate_limit_ai
from backend.utils.security import get_current_user
from backend.utils.validators import sanitize_filename, validate_file_signature
from shared.schemas.notes import NoteDocumentOut, NotesQuizGenerateRequest

router = APIRouter(prefix="/api/notes", tags=["Notes to Quiz"])


@router.post("/upload", response_model=NoteDocumentOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
async def upload_study_document(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file must have a filename.")
    safe_name = sanitize_filename(file.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_NOTE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format '{ext}'. Allowed: PDF, DOCX, TXT.",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded document is empty.")
    if len(content) > MAX_NOTE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Document exceeds maximum allowed size of {MAX_NOTE_SIZE_MB} MB.",
        )
    validate_file_signature(ext, content)
    try:
        return notes_service.upload_and_process(current_user["id"], safe_name, ext, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/", response_model=List[Dict[str, Any]])
def list_study_documents(current_user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    return notes_service.list_documents(current_user["id"])


@router.get("/{doc_id}")
def get_study_document(doc_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    doc = notes_service.get_document(current_user["id"], doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study document not found.")
    return doc


@router.delete("/{doc_id}")
def delete_study_document(doc_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    deleted = notes_service.delete_document(current_user["id"], doc_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study document not found.")
    return {"message": "Study document deleted safely. Past quiz history was preserved."}


@router.post("/generate-quiz", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_ai)])
def generate_quiz_from_notes(
    payload: NotesQuizGenerateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return notes_service.generate_quiz_from_document(current_user["id"], payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/attempts/{attempt_id}/pdf")
def download_notes_quiz_pdf(attempt_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Response:
    try:
        pdf_bytes = notes_service.export_attempt_pdf(current_user["id"], attempt_id)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="notes_quiz_report_{attempt_id}.pdf"'},
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
