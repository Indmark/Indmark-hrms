"""
GPS attendance geofence.

A day is WORK_FROM_OFFICE only when BOTH the check-in and the check-out fixes are within
OFFICE_RADIUS_KM of the employee's unit; otherwise WORK_FROM_HOME. If the unit has no GPS
pin yet, the work mode is left unset.

Pins come from services/work_locations.py and can be overridden without code changes
("match" is text found in the unit name):
  OFFICE_COORDS='[{"match":"unit 2","name":"Unit 2","latitude":18.0,"longitude":73.0}]'
"""
import json
import math
from typing import Any, List, Optional, TypedDict

from app.core.config import settings
from app.services.work_locations import WORK_LOCATIONS

OFFICE_RADIUS_KM = 0.5


class OfficeSite(TypedDict):
    match: str
    name: str
    latitude: float
    longitude: float


def _finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _load_overrides() -> List[OfficeSite]:
    if not settings.OFFICE_COORDS:
        return []
    try:
        parsed = json.loads(settings.OFFICE_COORDS)
    except ValueError as exc:
        print(f"[geofence] OFFICE_COORDS is not valid JSON, using the unit pins. {exc}")
        return []
    if not isinstance(parsed, list):
        return []
    return [
        {
            "match": str(o.get("match") or o.get("name") or "").lower(),
            "name": str(o.get("name") or o.get("match") or "Office"),
            "latitude": float(o["latitude"]),
            "longitude": float(o["longitude"]),
        }
        for o in parsed
        if isinstance(o, dict) and _finite(o.get("latitude")) and _finite(o.get("longitude"))
    ]


_UNIT_PINS: List[OfficeSite] = [
    {"match": loc["name"].lower(), "name": loc["name"], "latitude": loc["latitude"], "longitude": loc["longitude"]}
    for loc in WORK_LOCATIONS
    if "latitude" in loc and "longitude" in loc
]

OFFICES: List[OfficeSite] = [*_load_overrides(), *_UNIT_PINS]


def find_office_pin(location: Optional[str]) -> Optional[OfficeSite]:
    text = (location or "").lower()
    return next((o for o in OFFICES if o["match"] and o["match"] in text), None)


def find_office_for_location(employee_location: Optional[str]) -> Optional[OfficeSite]:
    """Units without a pin return None rather than being measured against another site;
    locations outside the unit list fall back to the first office."""
    pin = find_office_pin(employee_location)
    unit = next((loc for loc in WORK_LOCATIONS if loc["name"] == employee_location), None)
    if unit:
        return {**pin, "name": unit["name"]} if pin else None
    return pin or (OFFICES[0] if OFFICES else None)


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    to_rad = math.radians
    d_lat, d_lon = to_rad(lat2 - lat1), to_rad(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(to_rad(lat1)) * math.cos(to_rad(lat2)) * math.sin(d_lon / 2) ** 2
    return 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_valid_fix(g: Any) -> bool:
    return (
        isinstance(g, dict)
        and _finite(g.get("latitude"))
        and _finite(g.get("longitude"))
        and abs(g["latitude"]) <= 90
        and abs(g["longitude"]) <= 180
    )


def distance_from_office(fix: dict, employee_location: Optional[str]):
    """{'office': OfficeSite, 'km': float} for one GPS fix, or None if the unit has no pin."""
    office = find_office_for_location(employee_location)
    if not office:
        return None
    km = distance_km(fix["latitude"], fix["longitude"], office["latitude"], office["longitude"])
    return {"office": office, "km": round(km * 1000) / 1000}


def is_within_office(km: float) -> bool:
    return km <= OFFICE_RADIUS_KM
