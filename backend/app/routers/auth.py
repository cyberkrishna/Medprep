from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..core.deps import get_current_user
from ..core.security import create_access_token, verify_google_token, verify_password
from ..database import get_db
from ..models.schemas import (
    DevLoginRequest,
    GoogleLoginRequest,
    PasswordLoginRequest,
    TokenResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def _login_user(email: str, name: str, profile_image: str) -> TokenResponse:
    """Upsert the user and issue a JWT. Role comes from ADMIN_EMAILS."""
    settings = get_settings()
    db = get_db()

    email = email.lower()
    role = "admin" if email in settings.admin_email_set else "student"

    update = {
        "$set": {
            "name": name,
            "profile_image": profile_image,
            "role": role,
            "last_login": datetime.now(timezone.utc),
        },
        "$setOnInsert": {
            "email": email,
            "created_at": datetime.now(timezone.utc),
        },
    }
    await db.users.update_one({"email": email}, update, upsert=True)
    user = await db.users.find_one({"email": email})
    user_id = str(user["_id"])

    token = create_access_token(user_id, email, role)
    return TokenResponse(
        access_token=token,
        user={
            "user_id": user_id,
            "name": user.get("name", ""),
            "email": email,
            "profile_image": user.get("profile_image", ""),
            "role": role,
        },
    )


@router.post("/google", response_model=TokenResponse)
async def google_login(body: GoogleLoginRequest):
    """Exchange a Google ID token for a MedPrep JWT. Creates the user on first login."""
    claims = verify_google_token(body.credential)
    return await _login_user(
        claims["email"], claims.get("name", ""), claims.get("picture", "")
    )


@router.post("/dev", response_model=TokenResponse)
async def dev_login(body: DevLoginRequest):
    """Dev-only login without Google. Returns 404 unless AUTH_DEV_MODE=true."""
    if not get_settings().auth_dev_mode:
        raise HTTPException(404, "Not found.")
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Enter a valid email address.")
    return await _login_user(email, body.name.strip() or email.split("@")[0], "")


@router.post("/password", response_model=TokenResponse)
async def password_login(body: PasswordLoginRequest):
    """Email + password login against a pre-created account. Returns 404 unless
    AUTH_PASSWORD_MODE=true. Accounts are seeded via scripts/create_users.py."""
    if not get_settings().auth_password_mode:
        raise HTTPException(404, "Not found.")

    email = body.email.strip().lower()
    db = get_db()
    user = await db.users.find_one({"email": email})
    # Same error whether the email is unknown or the password is wrong, so the
    # endpoint doesn't reveal which emails exist.
    if not user or not verify_password(body.password, user.get("password_hash", "")):
        raise HTTPException(401, "Incorrect email or password.")

    settings = get_settings()
    role = "admin" if email in settings.admin_email_set else user.get("role", "student")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"role": role, "last_login": datetime.now(timezone.utc)}},
    )
    user_id = str(user["_id"])
    token = create_access_token(user_id, email, role)
    return TokenResponse(
        access_token=token,
        user={
            "user_id": user_id,
            "name": user.get("name", ""),
            "email": email,
            "profile_image": user.get("profile_image", ""),
            "role": role,
        },
    )


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {
        "user_id": user["_id"],
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "profile_image": user.get("profile_image", ""),
        "role": user.get("role", "student"),
    }
