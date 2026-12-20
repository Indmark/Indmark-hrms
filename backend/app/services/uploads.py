"""Saving uploaded files under backend/uploads."""
import secrets
from pathlib import Path
from typing import Iterable, Optional

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import ApiError
from app.core.utils import now_ms

DOCUMENTS = "documents"  # employee documents: private, served only through the API
RESUMES = "resumes"  # referral resumes: private, served only through the API
LOGOS = "logos"  # company logos: public, served at /uploads/logos
POLICIES = "policies"  # policy PDFs: served at /uploads/policies


def folder(kind: str) -> Path:
    path = settings.UPLOADS_DIR / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_upload(
    file: UploadFile, kind: str, max_bytes: int, too_big: str, allowed_ext: Optional[Iterable[str]] = None, bad_type: str = ""
) -> dict:
    """Writes the file with a random name; returns storedName, originalName, size, contentType."""
    original = Path(file.filename or "file").name
    ext = Path(original).suffix.lower()
    if allowed_ext is not None and ext not in allowed_ext:
        raise ApiError(400, bad_type)
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(400, too_big)
    stored = f"{now_ms()}_{secrets.token_hex(4)}{ext}"
    (folder(kind) / stored).write_bytes(data)
    return {"storedName": stored, "originalName": original, "size": len(data), "contentType": file.content_type or "application/octet-stream"}


def stored_path(kind: str, stored_name: Optional[str]) -> Optional[Path]:
    """Path of a stored upload, refusing anything outside its folder."""
    if not stored_name or Path(stored_name).name != stored_name:
        return None
    path = folder(kind) / stored_name
    return path if path.is_file() else None


def format_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"
