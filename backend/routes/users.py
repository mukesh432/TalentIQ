import base64
import io
from datetime import datetime, timezone
from typing import Any, Dict
from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from PIL import Image, UnidentifiedImageError

from backend.config import get_settings
from backend.database.connection import get_collection
from backend.database.models import serialize_doc, serialize_docs, utc_now
from backend.utils.security import decode_access_token, get_current_user
from shared.schemas.auth import MessageResponse
from shared.schemas.user import UserProfile, UserProfileUpdate

router = APIRouter(prefix="/api/users", tags=["Users"])

_MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB
_ALLOWED_PHOTO_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}


def _process_profile_photo(raw_bytes: bytes, content_type: str) -> tuple[str, str]:
    """Validate, center-crop, resize (256x256), and encode profile image as PNG base64."""
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image file is empty.")
    if len(raw_bytes) > _MAX_PHOTO_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Profile photo exceeds 2 MB limit.")
    if content_type.lower() not in _ALLOWED_PHOTO_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed formats: PNG, JPG, WEBP.",
        )
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img_check:
            img_check.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
            w, h = img.size
            if w < 16 or h < 16:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image dimensions are too small.")
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            cropped = img.crop((left, top, left + side, top + side))
            resized = cropped.resize((256, 256), Image.Resampling.LANCZOS)
            out_buf = io.BytesIO()
            resized.save(out_buf, format="PNG", optimize=True)
            encoded = base64.b64encode(out_buf.getvalue()).decode("ascii")
            return encoded, "image/png"
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file.",
        ) from exc


@router.get("/me", response_model=UserProfile)
def get_my_profile(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return current_user


@router.put("/me", response_model=UserProfile)
def update_my_profile(
    payload: UserProfileUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    update_fields = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if "preferences" in update_fields and payload.preferences is not None:
        existing_prefs = dict(current_user.get("preferences") or {})
        sent_prefs = payload.preferences.model_dump(exclude_unset=True)
        existing_prefs.update(sent_prefs)
        update_fields["preferences"] = existing_prefs

    update_fields["updated_at"] = utc_now()
    user_oid = ObjectId(current_user["id"])
    get_collection("users").update_one({"_id": user_oid}, {"$set": update_fields})

    updated = get_collection("users").find_one({"_id": user_oid})
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    serialized = serialize_doc(updated)
    assert serialized is not None
    serialized.pop("password_hash", None)
    return serialized


@router.post("/me/photo", response_model=UserProfile)
async def upload_profile_photo(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    raw_bytes = await file.read()
    encoded, mime = _process_profile_photo(raw_bytes, file.content_type or "")
    user_oid = ObjectId(current_user["id"])
    get_collection("users").update_one(
        {"_id": user_oid},
        {"$set": {"profile_photo_base64": encoded, "profile_photo_mime": mime, "updated_at": utc_now()}},
    )
    updated = get_collection("users").find_one({"_id": user_oid})
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    serialized = serialize_doc(updated)
    assert serialized is not None
    serialized.pop("password_hash", None)
    return serialized


@router.delete("/me/photo", response_model=UserProfile)
def delete_profile_photo(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    user_oid = ObjectId(current_user["id"])
    get_collection("users").update_one(
        {"_id": user_oid},
        {"$set": {"profile_photo_base64": None, "profile_photo_mime": None, "updated_at": utc_now()}},
    )
    updated = get_collection("users").find_one({"_id": user_oid})
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    serialized = serialize_doc(updated)
    assert serialized is not None
    serialized.pop("password_hash", None)
    return serialized


@router.get("/me/session")
def get_session_info(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Return safe session metadata for the authenticated user without exposing tokens or hashes."""
    settings = get_settings()
    token = current_user.get("_token", "")
    claims = decode_access_token(token) if token else {}
    iat_ts = claims.get("iat")
    exp_ts = claims.get("exp")
    return {
        "user_id": current_user["id"],
        "email": current_user["email"],
        "auth_method": "Bearer JWT",
        "issued_at": datetime.fromtimestamp(iat_ts, tz=timezone.utc).isoformat() if isinstance(iat_ts, (int, float)) else None,
        "expires_at": datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat() if isinstance(exp_ts, (int, float)) else None,
        "session_ttl_minutes": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
    }


@router.get("/me/export")
def export_my_data(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Export the authenticated user's own profile and activity records."""
    user_id = current_user["id"]
    profile_copy = {
        k: v
        for k, v in current_user.items()
        if k not in {"_token", "password_hash", "profile_photo_base64"}
    }
    collections = (
        "resumes",
        "interviews",
        "evaluation_reports",
        "coding_submissions",
        "arena_attempts",
        "study_documents",
        "generated_reports",
        "prep_plans",
    )
    activity: Dict[str, Any] = {}
    for col in collections:
        docs = list(get_collection(col).find({"user_id": user_id}))
        activity[col] = serialize_docs(docs)

    return {
        "exported_at": utc_now().isoformat(),
        "profile": profile_copy,
        "activity": activity,
    }


@router.delete("/me", response_model=MessageResponse)
def delete_my_account(
    confirm: bool = Query(default=True, description="Explicit confirmation required to delete account."),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> MessageResponse:
    """Securely delete the authenticated user's account and all associated data."""
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account deletion requires explicit confirmation (confirm=true).",
        )
    user_id = current_user["id"]
    user_oid = ObjectId(user_id)

    for col in (
        "resumes",
        "interviews",
        "interview_questions",
        "interview_answers",
        "evaluation_reports",
        "user_progress",
        "coding_problems",
        "coding_submissions",
        "arena_attempts",
        "study_documents",
        "prep_plans",
        "generated_reports",
        "password_resets",
        "revoked_tokens",
    ):
        get_collection(col).delete_many({"user_id": user_id})

    get_collection("users").delete_one({"_id": user_oid})
    return MessageResponse(message="Account and all associated interview data deleted permanently.")
