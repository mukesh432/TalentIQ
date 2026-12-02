import secrets
from datetime import timedelta
from typing import Any, Dict
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from backend.config import get_settings
from backend.database.connection import get_collection
from backend.database.models import utc_now
from backend.services.email_service import email_service
from backend.utils.rate_limiter import rate_limit_auth
from backend.utils.security import create_access_token, get_current_user, hash_password, verify_password
from shared.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    MessageResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
)
from shared.schemas.user import UserPreferences

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def register(payload: UserRegisterRequest) -> TokenResponse:
    settings = get_settings()
    email = payload.email.lower().strip()
    users = get_collection("users")

    if users.find_one({"email": email}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = utc_now()
    user_doc = {
        "full_name": payload.full_name.strip(),
        "email": email,
        "password_hash": hash_password(payload.password),
        "target_role": payload.target_role.strip(),
        "experience_level": payload.experience_level.strip(),
        "skills": [],
        "bio": "",
        "phone": None,
        "linkedin_url": None,
        "github_url": None,
        "preferences": UserPreferences().model_dump(),
        "created_at": now,
        "updated_at": now,
    }
    try:
        res = users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    user_id = str(res.inserted_id)
    token = create_access_token(user_id=user_id, email=email)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user_id=user_id,
        email=email,
        full_name=user_doc["full_name"],
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(payload: UserLoginRequest) -> TokenResponse:
    settings = get_settings()
    email = payload.email.lower().strip()
    user = get_collection("users").find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user_id = str(user["_id"])
    token = create_access_token(user_id=user_id, email=email)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user_id=user_id,
        email=email,
        full_name=user["full_name"],
    )


@router.post("/logout", response_model=MessageResponse)
def logout(current_user: Dict[str, Any] = Depends(get_current_user)) -> MessageResponse:
    token = current_user.get("_token")
    if token:
        get_collection("revoked_tokens").insert_one(
            {
                "token": token,
                "user_id": current_user["id"],
                "revoked_at": utc_now(),
            }
        )
    return MessageResponse(message="Logged out successfully.")


@router.post("/forgot-password", response_model=MessageResponse, dependencies=[Depends(rate_limit_auth)])
def forgot_password(payload: ForgotPasswordRequest) -> MessageResponse:
    settings = get_settings()
    email = payload.email.lower().strip()
    user = get_collection("users").find_one({"email": email})
    if not user:
        return MessageResponse(
            message="If an account exists for this email, a password reset link/token has been issued."
        )

    reset_token = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES)
    get_collection("password_resets").insert_one(
        {
            "user_id": str(user["_id"]),
            "email": email,
            "token": reset_token,
            "used": False,
            "expires_at": expires_at,
            "created_at": utc_now(),
        }
    )

    sent = email_service.send_password_reset_email(email, reset_token)
    return MessageResponse(
        message="Password reset instructions have been processed.",
        detail="Email sent via SMTP." if sent else "SMTP disabled; use the generated reset token in development mode.",
        reset_token=None if settings.SMTP_ENABLED else reset_token,
    )


@router.post("/reset-password", response_model=MessageResponse, dependencies=[Depends(rate_limit_auth)])
def reset_password(payload: ResetPasswordRequest) -> MessageResponse:
    resets = get_collection("password_resets")
    record = resets.find_one({"token": payload.token, "used": False})
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    now = utc_now()
    expires_at = record["expires_at"]
    if expires_at.tzinfo is None:
        from datetime import timezone
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user_oid = ObjectId(record["user_id"])
    get_collection("users").update_one(
        {"_id": user_oid},
        {"$set": {"password_hash": hash_password(payload.new_password), "updated_at": now}},
    )
    resets.update_one({"_id": record["_id"]}, {"$set": {"used": True, "used_at": now}})
    return MessageResponse(message="Password has been reset successfully. You can now log in.")


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> MessageResponse:
    user_oid = ObjectId(current_user["id"])
    user = get_collection("users").find_one({"_id": user_oid})
    if not user or not verify_password(payload.current_password, user.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

    get_collection("users").update_one(
        {"_id": user_oid},
        {"$set": {"password_hash": hash_password(payload.new_password), "updated_at": utc_now()}},
    )
    return MessageResponse(message="Password updated successfully.")
