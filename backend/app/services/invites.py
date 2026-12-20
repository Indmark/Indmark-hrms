"""Onboarding invite links: one-time, 48-hour password-setup tokens sent by e-mail."""
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request

from app.core.config import settings
from app.core.security import sha256_hex
from app.core.utils import now_iso, now_ms, parse_ts, rand_int
from app.db.store import store
from app.repositories import core
from app.services.mailer import Mail, build_onboarding_invite_email, send_mail

INVITE_TTL_HOURS = 48
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$")
_TOKEN_RE = re.compile(r"^[a-f0-9]{64}$", re.I)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def create_setup_token(user_id: str, employee_id: str, token_hash: str, created_by: str) -> dict:
    now = datetime.now(timezone.utc)
    tok_id = f"pst_{now_ms()}_{rand_int(100000)}"
    doc = {
        "_id": tok_id, "userId": user_id, "employeeId": employee_id, "tokenHash": token_hash, "purpose": "ONBOARDING_INVITE",
        "expiresAt": _iso(now + timedelta(hours=INVITE_TTL_HOURS)), "createdBy": created_by, "createdAt": _iso(now),
    }
    store.passwordSetupTokens[tok_id] = doc
    return doc


def find_token_by_hash(token_hash: str) -> Optional[dict]:
    return next((t for t in store.passwordSetupTokens.values() if t.get("tokenHash") == token_hash), None)


def pending_token_for_user(user_id: str) -> Optional[dict]:
    live = [t for t in store.passwordSetupTokens.values() if t.get("userId") == user_id and not t.get("usedAt") and not t.get("revokedAt")]
    return max(live, key=lambda t: t.get("createdAt") or "", default=None)


def revoke_active_tokens(user_id: str) -> None:
    now = now_iso()
    for t in store.passwordSetupTokens.values():
        if t.get("userId") == user_id and not t.get("usedAt") and not t.get("revokedAt"):
            t["revokedAt"] = now


def check_setup_token(raw) -> dict:
    """{'ok': True, 'token', 'user'} or {'ok': False, 'reason'}.

    Unknown tokens are refused; the old server mapped them to the first pending user."""
    if not isinstance(raw, str) or not _TOKEN_RE.match(raw):
        return {"ok": False, "reason": "INVALID"}
    tok = find_token_by_hash(sha256_hex(raw.lower()))
    if not tok:
        return {"ok": False, "reason": "INVALID"}
    if tok.get("usedAt"):
        return {"ok": False, "reason": "USED"}
    if tok.get("revokedAt"):
        return {"ok": False, "reason": "REPLACED"}
    if parse_ts(tok.get("expiresAt")) <= now_ms():
        return {"ok": False, "reason": "EXPIRED"}
    user = store.users.get(tok["userId"])
    if not user or not user.get("isActive"):
        return {"ok": False, "reason": "INVALID"}
    return {"ok": True, "token": tok, "user": user}


def app_base_url(request: Request) -> str:
    configured = settings.APP_URL.strip().rstrip("/")
    if configured:
        return configured
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{host}"


async def issue_invite(request: Request, user: dict, emp: dict, actor: dict, resend: bool) -> dict:
    """Fresh setup link (older ones revoked), e-mailed to the employee. Never raises for mail problems."""
    revoke_active_tokens(user["_id"])
    raw = secrets.token_hex(32)
    tok = create_setup_token(user["_id"], emp["_id"], sha256_hex(raw), actor["_id"])

    setup_link = f"{app_base_url(request)}/setup-password?token={raw}"
    personal = (emp.get("personalEmail") or "").strip()
    sent_to = personal if EMAIL_RE.match(personal) else user["email"]
    mail = build_onboarding_invite_email({
        "firstName": user.get("firstName"), "setupLink": setup_link, "expiresAt": tok["expiresAt"],
        "loginEmail": user["email"], "hrName": f"{actor.get('firstName', '')} {actor.get('lastName', '')}".strip(),
    })

    status = "FAILED"
    try:
        result = await send_mail(Mail(to=sent_to, subject=mail["subject"], html=mail["html"], text=mail.get("text")))
        status = "SENT" if result.get("delivered") else "SIMULATED" if result.get("simulated") else "FAILED"
    except Exception as exc:  # noqa: BLE001
        print(f"[invite] mail send threw: {exc}")
    if status == "SENT":
        tok["emailSentAt"] = now_iso()

    core.log_audit(actor, "ONBOARDING_INVITE_RESENT" if resend else "ONBOARDING_INVITE_SENT", "ONBOARDING", "Employee", emp["_id"],
                   {"sentTo": sent_to, "emailStatus": status, "expiresAt": tok["expiresAt"], "validForHours": INVITE_TTL_HOURS})

    info = {"sentTo": sent_to, "expiresAt": tok["expiresAt"], "emailStatus": status}
    if status != "SENT" and not settings.is_production:
        info["devInviteLink"] = setup_link
    return info


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}" if domain else "***"
