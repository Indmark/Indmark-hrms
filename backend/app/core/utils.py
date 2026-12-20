"""Small helpers that keep values identical to what the original Node backend produced."""
import math
import random
import time
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

IST_OFFSET_MINUTES = 330


def now_ms() -> int:
    """Milliseconds since the epoch (JavaScript Date.now())."""
    return int(time.time() * 1000)


def now_iso() -> str:
    """UTC timestamp like 2026-12-20T13:55:27.729Z (JavaScript toISOString())."""
    dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def today_ist() -> str:
    return datetime.fromtimestamp(time.time() + IST_OFFSET_MINUTES * 60, tz=timezone.utc).strftime("%Y-%m-%d")


def local_hhmm() -> str:
    return datetime.now().strftime("%H:%M")


def rand_int(n: int) -> int:
    """Math.floor(Math.random() * n)"""
    return random.randrange(n)


def rand_id(length: int = 5) -> str:
    """Math.random().toString(36).substring(2, 2 + length)"""
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    return "".join(random.choice(alphabet) for _ in range(length))


def js_round(n: float, digits: int = 0) -> float:
    """Math.round semantics (half up), optionally to a number of decimals."""
    q = Decimal(1).scaleb(-digits)
    v = Decimal(repr(float(n))).quantize(q, rounding=ROUND_HALF_UP)
    return int(v) if digits == 0 else float(v)


def r2(n: float) -> float:
    """Round to 2 decimals the way the TypeScript code did: Math.round((n + EPSILON) * 100) / 100."""
    return math.floor((float(n) + 2.220446049250313e-16) * 100 + 0.5) / 100


def num(v: Any, default: float = 0) -> float:
    """Number(v) || default"""
    try:
        f = float(v)
        return f if math.isfinite(f) and f != 0 else default
    except (TypeError, ValueError):
        return default


def clean_number(v: Any) -> Any:
    """Store whole numbers as int so JSON matches the old data (3 rather than 3.0)."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def parse_ts(value: Any) -> float:
    """new Date(value).getTime() for sorting; unparseable values sort as 0."""
    if not value:
        return 0.0
    s = str(value)
    try:
        if len(s) == 10:
            return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1000
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp() * 1000
    except ValueError:
        return 0.0


def clean_str(v: Any) -> str:
    return str(v).strip() if v is not None else ""


def opt_str(v: Any) -> Optional[str]:
    s = clean_str(v)
    return s or None


def drop_none(d: dict) -> dict:
    """JSON.stringify drops undefined values; mirror that for stored documents."""
    return {k: v for k, v in d.items() if v is not None}


def full_name(emp: Optional[dict]) -> str:
    return f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip() if emp else ""


def is_iso_date(v: Any) -> bool:
    try:
        date.fromisoformat(str(v))
        return len(str(v)) == 10
    except ValueError:
        return False
