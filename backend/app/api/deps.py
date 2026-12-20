"""Helpers shared by the route modules."""
import time
from collections import defaultdict
from typing import Any, Dict, List

from fastapi import Request

from app.core.errors import ApiError
from app.core.utils import now_iso, now_ms
from app.db.store import store


async def json_body(request: Request) -> Dict[str, Any]:
    """The JSON request body as a dict ({} when missing), like express.json()."""
    raw = await request.body()
    if not raw:
        return {}
    try:
        import json

        data = json.loads(raw)
    except ValueError:
        raise ApiError(400, "Request body is not valid JSON.")
    return data if isinstance(data, dict) else {}


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def actor_label(user: dict) -> str:
    return f"{user.get('firstName', '')} {user.get('lastName', '')} ({user.get('role')})"


def notify(recipient_user_id: str, title: str, message: str, kind: str = "SYSTEM") -> None:
    store.notifications.insert(0, {
        "_id": f"notif_{now_ms()}", "recipientUserId": recipient_user_id, "title": title, "message": message,
        "type": kind, "isRead": False, "createdAt": now_iso(),
    })


def truthy(v: Any) -> bool:
    """JavaScript truthiness (empty lists and objects are truthy)."""
    if isinstance(v, (list, dict)):
        return True
    return bool(v)


def s(v: Any) -> str:
    """String(v ?? '') as JavaScript would print it."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


class RateLimiter:
    """Tiny per-IP limiter for the public invite endpoints."""

    def __init__(self, max_hits: int, window_s: float):
        self.max_hits, self.window_s = max_hits, window_s
        self.buckets: Dict[str, List[float]] = defaultdict(list)

    def __call__(self, request: Request) -> None:
        key = "/".join(request.url.path.split("/")[:4]) + "|" + client_ip(request)
        now = time.monotonic()
        hits = [t for t in self.buckets[key] if now - t < self.window_s]
        if len(hits) >= self.max_hits:
            raise ApiError(429, "Too many attempts. Please try again in a few minutes.")
        hits.append(now)
        self.buckets[key] = hits
        if len(self.buckets) > 5000:
            for k in [k for k, v in self.buckets.items() if all(now - t >= self.window_s for t in v)]:
                del self.buckets[k]


invite_rate_limit = RateLimiter(10, 15 * 60)
