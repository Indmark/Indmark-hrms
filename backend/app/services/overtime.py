"""Shift length and extra-pay rules."""
SHIFT_MINUTES = 8 * 60  # standard shift, break included


def _to_minutes(hhmm: str) -> int:
    parts = (hhmm or "").split(":")
    try:
        h = int(parts[0]) if parts[0] else 0
        m = int(parts[1]) if len(parts) > 1 and parts[1] else 0
    except ValueError:
        return 0
    return h * 60 + m


def gross_minutes_between(check_in: str, check_out: str) -> int:
    """If check-out is earlier than check-in, the shift crossed midnight."""
    start, end = _to_minutes(check_in), _to_minutes(check_out)
    return end - start if end >= start else end + 24 * 60 - start


def compute_shift_credit(gross_minutes: int, is_night_shift: bool) -> dict:
    """Extra-day credit is currently switched off; minutes beyond the shift are informational."""
    return {"extraDayCredit": 0, "tier": "NONE", "extraMinutes": max(0, gross_minutes - SHIFT_MINUTES)}
