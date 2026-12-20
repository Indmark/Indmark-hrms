"""Passwords, JWTs and the FastAPI dependencies that authenticate requests."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, Request

from app.core.config import settings
from app.core.errors import ApiError
from app.core.rbac import has_permission
from app.db.store import store


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(10)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        # bcryptjs writes $2a$/$2b$ hashes; both verify here.
        return bcrypt.checkpw(plain.encode("utf-8"), (hashed or "").encode("utf-8"))
    except ValueError:
        return False


def unusable_password_hash() -> str:
    """A random hash so an account cannot be logged into until a password is set."""
    return hash_password(secrets.token_hex(32))


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_token(user: dict) -> str:
    payload = {
        "userId": user["_id"],
        "email": user["email"],
        "role": user["role"],
        "organizationId": user.get("organizationId"),
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def get_current_user(request: Request) -> dict:
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError(401, "Authentication required. No token provided.")
    payload = decode_token(header.split(" ", 1)[1])
    if not payload:
        raise ApiError(401, "Invalid or expired authentication token.")
    user = store.users.get(payload.get("userId", ""))
    if not user or not user.get("isActive"):
        raise ApiError(401, "User not found or account deactivated.")
    return user


def require_role(*roles: str):
    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in roles:
            raise ApiError(403, f"Access Denied. Requires one of [{', '.join(roles)}]. Current role: {user.get('role')}")
        return user

    return dependency


def require_permission(permission: str):
    def dependency(user: dict = Depends(get_current_user)) -> dict:
        if not has_permission(user.get("role", ""), permission):
            raise ApiError(403, f"Access Denied. Role '{user.get('role')}' lacks permission: '{permission}'")
        return user

    return dependency


CurrentUser = Depends(get_current_user)
AdminUser = Depends(require_role("ADMIN"))
