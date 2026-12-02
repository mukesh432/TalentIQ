import os
import re
from pathlib import Path
from bson import ObjectId
from fastapi import HTTPException, UploadFile, status


ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".webm", ".ogg", ".m4a"}


def validate_object_id(id_str: str, label: str = "ID") -> ObjectId:
    """Validate and convert a string into a MongoDB ObjectId."""
    try:
        return ObjectId(id_str)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} format.",
        ) from exc


def sanitize_filename(filename: str) -> str:
    """Strip path traversal characters, leading dots, and keep a safe filename."""
    base = os.path.basename(filename or "upload")
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".")
    return clean[:120] or "upload"


def validate_file_signature(ext: str, content: bytes) -> None:
    """Verify file magic bytes match the declared document extension."""
    norm_ext = ext if ext.startswith(".") else f".{ext}"
    norm_ext = norm_ext.lower()
    if norm_ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file signature. File content does not match .pdf format.",
            )
    elif norm_ext == ".docx":
        if not (content.startswith(b"PK\x03\x04") or content.startswith(b"PK\x05\x06")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid DOCX file signature. File content does not match .docx format.",
            )
    elif norm_ext == ".txt":
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid text file content (binary bytes detected).",
            )


async def validate_and_read_resume(file: UploadFile, max_size_mb: int = 5) -> tuple[str, str, bytes]:
    """Validate resume file extension, size, and magic bytes, returning (safe_name, ext, content)."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a filename.",
        )
    safe_name = sanitize_filename(file.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported resume format '{ext}'. Only PDF and DOCX files are allowed.",
        )
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded resume file is empty.",
        )
    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Resume file exceeds maximum allowed size of {max_size_mb} MB.",
        )
    validate_file_signature(ext, content)
    return safe_name, ext.lstrip("."), content


async def validate_and_read_audio(file: UploadFile, max_size_mb: int = 15) -> tuple[str, str, bytes]:
    """Validate uploaded audio file extension and size."""
    safe_name = sanitize_filename(file.filename or "recording.wav")
    ext = Path(safe_name).suffix.lower() or ".wav"
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
        )
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )
    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio file exceeds maximum allowed size of {max_size_mb} MB.",
        )
    return safe_name, ext.lstrip("."), content
