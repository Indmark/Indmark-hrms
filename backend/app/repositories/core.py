"""Users, employees, documents, lifecycle, onboarding, shifts and attendance (formerly server/db.ts)."""
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.core.config import settings
from app.core.security import hash_password
from app.core.utils import full_name, js_round, local_hhmm, now_iso, now_ms, parse_ts, rand_int, today_utc
from app.db.store import store
from app.services.geofence import distance_from_office, is_valid_fix, is_within_office
from app.services.overtime import compute_shift_credit, gross_minutes_between
from app.services.work_locations import DEFAULT_WORK_LOCATION

# Demo accounts, recreated on login if missing.
DEMO_ACCOUNTS = {
    "admin@indmarkgroup.com": ("ADMIN", "Indmark", "Admin", "Admin@12345", "RHA-001", "Executive Board", "Chief Executive Officer"),
    "omkar@greenticker.in": ("ADMIN", "Indmark", "Admin", "Admin@12345", "RHA-001", "Executive Board", "Chief Executive Officer"),
    "hr@anusyuti.com": ("ADMIN", "Aditya", "Kapoor", "HR@12345", "RHA-008", "People Operations & HR", "Senior HR Operations Lead"),
    "manager@anusyuti.com": ("ADMIN", "Arjun", "Khanna", "Manager@12345", "RHA-012", "Engineering & Technology", "Engineering Manager"),
    "employee@anusyuti.com": ("EMPLOYEE", "Rohan", "Verma", "Employee@12345", "RHA-101", "Engineering & Technology", "Senior Software Engineer"),
    "newhire@anusyuti.com": ("EMPLOYEE", "Ishita", "Iyer", "NewHire@12345", "RHA-201", "Product & Design", "Product Designer"),
}


def demo_password(email: str) -> Optional[str]:
    """Demo passwords keep working in development only."""
    if settings.is_production:
        return None
    cfg = DEMO_ACCOUNTS.get(email)
    return cfg[3] if cfg else None


# ------------------------------------------------------------------ users & employees
def find_user_by_email(email: str) -> Optional[dict]:
    if not email:
        return None
    clean = email.strip().lower()
    for u in store.users.values():
        if (u.get("email") or "").strip().lower() == clean:
            return u
    if settings.is_production:
        return None

    cfg = DEMO_ACCOUNTS.get(clean)
    if not cfg:
        return None
    role, first, last, password, emp_code, dept, desig = cfg
    org_id = next(iter(store.organizations), "org_zenith_hq")
    user_id, emp_id = f"usr_{role.lower()}_auto", f"emp_{role.lower()}_auto"
    is_new_hire = role == "EMPLOYEE" and clean == "newhire@anusyuti.com"
    user = {
        "_id": user_id, "email": clean, "passwordHash": hash_password(password), "firstName": first, "lastName": last,
        "role": role, "organizationId": org_id, "employeeId": emp_id, "onboardingCompleted": not is_new_hire,
        "onboardingStep": 1 if is_new_hire else 9, "orgSetupCompleted": True, "orgSetupStep": 4, "isActive": True,
        "createdAt": now_iso(), "updatedAt": now_iso(),
    }
    store.users[user_id] = user
    if emp_id not in store.employees:
        store.employees[emp_id] = {
            "_id": emp_id, "userId": user_id, "organizationId": org_id, "employeeCode": emp_code, "firstName": first,
            "lastName": last, "gender": "Other", "dob": "1990-01-01", "bloodGroup": "B+",
            "personalEmail": f"{first.lower()}.{last.lower()}@gmail.com", "workEmail": clean, "phone": "+91 98450 11111",
            "department": dept, "designation": desig, "joiningDate": "2023-01-01", "employmentType": "FULL_TIME",
            "status": "ACTIVE", "shift": "Standard General (09:00 - 18:00)", "location": DEFAULT_WORK_LOCATION,
            "annualSalary": 1500000,
        }
    return user


def find_employee_by_user_id(user_id: str) -> Optional[dict]:
    return next((e for e in store.employees.values() if e.get("userId") == user_id), None)


def get_employees_for_user(user: dict, search: str = "", department: str = "", status: str = "") -> List[dict]:
    if user["role"] == "ADMIN":
        items = list(store.employees.values())
    else:
        items = [e for e in store.employees.values() if e.get("userId") == user["_id"]]
    if department and department != "ALL":
        items = [e for e in items if department.lower() in (e.get("department") or "").lower()]
    if status and status != "ALL":
        items = [e for e in items if e.get("status") == status]
    if search:
        q = search.lower()
        fields = ("firstName", "lastName", "employeeCode", "workEmail", "designation")
        items = [e for e in items if any(q in (e.get(f) or "").lower() for f in fields)]
    return items


def create_user(data: dict) -> dict:
    user_id = f"usr_{now_ms()}_{rand_int(1000)}"
    now = now_iso()
    user = {"orgSetupCompleted": True, "orgSetupStep": 4, **data, "_id": user_id, "createdAt": now, "updatedAt": now}
    store.users[user_id] = user
    return user


def create_employee(data: dict) -> dict:
    emp_id = f"emp_{now_ms()}_{rand_int(1000)}"
    emp = {**data, "_id": emp_id}
    store.employees[emp_id] = emp
    return emp


def update_employee(emp_id: str, partial: dict) -> Optional[dict]:
    emp = store.employees.get(emp_id)
    if not emp:
        return None
    updated = {**emp, **partial}
    store.employees[emp_id] = updated
    return updated


def update_user(user_id: str, partial: dict) -> Optional[dict]:
    user = store.users.get(user_id)
    if not user:
        return None
    updated = {**user, **partial, "updatedAt": now_iso()}
    store.users[user_id] = updated
    return updated


def log_audit(actor: dict, action: str, module: str, entity: str, entity_id: str, details: Optional[dict] = None, ip: Optional[str] = None) -> None:
    entry = {
        "userId": actor["_id"], "userEmail": actor["email"], "role": actor["role"], "action": action,
        "module": module, "entity": entity, "entityId": entity_id, "details": details or {},
        "_id": f"aud_{now_ms()}_{rand_int(1000)}", "timestamp": now_iso(),
    }
    if ip:
        entry["ipAddress"] = ip
    store.auditLogs.insert(0, entry)


# ------------------------------------------------------------------ documents
def get_documents_for_user(user: dict, category: str = "", status: str = "", employee_id: str = "") -> List[dict]:
    docs = list(store.documents.values())
    if user["role"] == "ADMIN":
        if employee_id:
            docs = [d for d in docs if d.get("employeeId") == employee_id]
    else:
        docs = [d for d in docs if d.get("employeeId") == user.get("employeeId")]
    if category and category != "ALL":
        docs = [d for d in docs if d.get("category") == category]
    if status and status != "ALL":
        if status == "REVISION_REQUESTED":
            docs = [d for d in docs if d.get("status") in ("REVISION_REQUESTED", "REJECTED")]
        else:
            docs = [d for d in docs if d.get("status") == status]
    return sorted(docs, key=lambda d: parse_ts(d.get("uploadedAt")), reverse=True)


def create_document(data: dict) -> dict:
    doc_id = f"doc_{now_ms()}_{rand_int(1000)}"
    doc = {**data, "_id": doc_id}
    store.documents[doc_id] = doc
    return doc


def update_document(doc_id: str, partial: dict) -> Optional[dict]:
    doc = store.documents.get(doc_id)
    if not doc:
        return None
    updated = {**doc, **partial}
    store.documents[doc_id] = updated
    return updated


# ------------------------------------------------------------------ lifecycle
def get_lifecycle_events_for_user(user: dict, event_type: str = "", employee_id: str = "") -> List[dict]:
    events = list(store.lifecycleEvents)
    if user["role"] == "ADMIN":
        if employee_id:
            events = [e for e in events if e.get("employeeId") == employee_id]
    else:
        events = [e for e in events if e.get("employeeId") == user.get("employeeId")]
    if event_type and event_type != "ALL":
        events = [e for e in events if e.get("eventType") == event_type]
    return sorted(events, key=lambda e: parse_ts(e.get("effectiveDate")), reverse=True)


def create_lifecycle_event(data: dict) -> dict:
    event = {**data, "_id": f"lc_{now_ms()}_{rand_int(1000)}", "initiatedAt": now_iso()}
    store.lifecycleEvents.insert(0, event)
    return event


# ------------------------------------------------------------------ onboarding queue
def get_onboarding_submissions() -> List[dict]:
    return sorted(store.onboardingSubmissions.values(), key=lambda s: parse_ts(s.get("updatedAt")), reverse=True)


def update_onboarding_submission(sub_id: str, partial: dict) -> Optional[dict]:
    sub = store.onboardingSubmissions.get(sub_id)
    if not sub:
        return None
    updated = {**sub, **partial, "updatedAt": now_iso()}
    store.onboardingSubmissions[sub_id] = updated
    return updated


# ------------------------------------------------------------------ shifts & attendance
_WINDOW = re.compile(r"(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})")


def resolve_shift(shift_name: Optional[str]) -> Optional[dict]:
    """Employee shift strings don't always equal shift names: match by name/code, then by the time window."""
    if not shift_name:
        return None
    n = shift_name.strip().lower()
    shifts = list(store.shifts.values())
    exact = next((s for s in shifts if s["name"].lower() == n or s.get("code", "").lower() == n), None)
    if exact:
        return exact
    window = _WINDOW.search(shift_name)
    if window:
        by_time = next((s for s in shifts if s.get("startTime") == window[1] and s.get("endTime") == window[2]), None)
        if by_time:
            return by_time
    return next((s for s in shifts if s["name"].lower() in n or n in s["name"].lower()), None)


def is_night_shift_by_name(shift_name: Optional[str]) -> bool:
    shift = resolve_shift(shift_name)
    if shift:
        return bool(shift.get("isNightShift"))
    window = _WINDOW.search(shift_name or "")
    return window[2] < window[1] if window else False


def apply_shift_hours(record: dict) -> None:
    """Turns check-in/out times into hours worked and extra-day credit."""
    record["isNightShift"] = is_night_shift_by_name(record.get("shiftName"))
    if not record.get("checkInTime") or not record.get("checkOutTime"):
        record["extraDayCredit"] = record.get("extraDayCredit", 0) or 0
        record["extraPayTier"] = record.get("extraPayTier") or "NONE"
        return
    gross = gross_minutes_between(record["checkInTime"], record["checkOutTime"])
    record["totalMinutesWorked"] = gross
    net = max(0, gross - (record.get("breakMinutes") or 60))
    record["effectiveWorkingHours"] = js_round(net / 60 * 100) / 100
    credit = compute_shift_credit(gross, record["isNightShift"])
    record["overtimeMinutes"] = credit["extraMinutes"]
    record["overtimeHours"] = js_round(credit["extraMinutes"] / 60 * 100) / 100
    record["extraDayCredit"] = credit["extraDayCredit"]
    record["extraPayTier"] = credit["tier"]


def get_attendance_for_user(user: dict, date: str = "", month: str = "", employee_id: str = "", status: str = "") -> List[dict]:
    records = list(store.attendanceRecords.values())
    if user["role"] == "ADMIN":
        if employee_id:
            records = [r for r in records if r.get("employeeId") == employee_id]
    else:
        records = [r for r in records if r.get("employeeId") == user.get("employeeId")]
    if date:
        records = [r for r in records if r.get("date") == date]
    if month:
        records = [r for r in records if (r.get("date") or "").startswith(month)]
    if status and status != "ALL":
        records = [r for r in records if r.get("status") == status]
    return sorted(records, key=lambda r: parse_ts(r.get("date")), reverse=True)


def _set_or_drop(d: dict, key: str, value) -> None:
    if value is None:
        d.pop(key, None)
    else:
        d[key] = value


def check_in(employee_id: str, location: Optional[str] = None, ip: Optional[str] = None, geo: Optional[dict] = None, client_time: Optional[str] = None) -> dict:
    emp = store.employees.get(employee_id)
    if not emp:
        raise ValueError("Employee not found")
    today = today_utc()
    now_time = client_time or local_hhmm()

    work_mode: Optional[str] = "WORK_FROM_HOME"
    office_name = distance = None
    if geo and is_valid_fix(geo):
        d = distance_from_office(geo, emp.get("location"))
        if not d:
            work_mode = None  # this unit has no GPS pin yet, so don't guess
        else:
            office_name, distance = d["office"]["name"], d["km"]
            if is_within_office(d["km"]):
                work_mode = "WORK_FROM_OFFICE"

    existing = next((r for r in store.attendanceRecords.values() if r.get("employeeId") == employee_id and r.get("date") == today), None)
    if existing:
        existing["checkInTime"] = now_time
        existing["status"] = "PRESENT"
        _set_or_drop(existing, "workMode", work_mode)
        _set_or_drop(existing, "checkInOffice", office_name)
        _set_or_drop(existing, "checkInDistanceKm", distance)
        if location:
            existing["location"] = location
        return existing

    rec_id = f"att_{now_ms()}_{rand_int(1000)}"
    record = {
        "_id": rec_id, "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "date": today, "shiftName": emp.get("shift") or "Standard Corporate Shift",
        "shiftExpectedHours": 8, "checkInTime": now_time, "totalMinutesWorked": 0, "breakMinutes": 60,
        "effectiveWorkingHours": 0, "overtimeMinutes": 0, "overtimeHours": 0,
        "isNightShift": is_night_shift_by_name(emp.get("shift")), "extraDayCredit": 0, "extraPayTier": "NONE",
        "status": "PRESENT", "location": location or "Headquarters WiFi", "ipAddress": ip or "198.51.100.1",
    }
    _set_or_drop(record, "workMode", work_mode)
    _set_or_drop(record, "checkInOffice", office_name)
    _set_or_drop(record, "checkInDistanceKm", distance)
    store.attendanceRecords[rec_id] = record
    return record


def check_out(employee_id: str, location: Optional[str] = None, geo: Optional[dict] = None, client_time: Optional[str] = None) -> dict:
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    now_time = client_time or local_hhmm()

    records = list(store.attendanceRecords.values())
    record = next((r for r in records if r.get("employeeId") == employee_id and r.get("date") == today), None)
    # Night shifts: checked in yesterday, checking out after midnight.
    if not record or not record.get("checkInTime") or record.get("checkOutTime"):
        open_yesterday = next(
            (r for r in records if r.get("employeeId") == employee_id and r.get("date") == yesterday
             and r.get("isNightShift") is True and r.get("checkInTime") and not r.get("checkOutTime")),
            None,
        )
        if open_yesterday:
            record = open_yesterday
    if not record:
        record = check_in(employee_id)
        record["checkInTime"] = "09:00"

    record["checkOutTime"] = now_time
    if location:
        record["checkOutLocation"] = location
    if geo and is_valid_fix(geo):
        emp = store.employees.get(record["employeeId"]) or {}
        d = distance_from_office(geo, emp.get("location"))
        _set_or_drop(record, "checkOutDistanceKm", d["km"] if d else None)
        if not d:
            record.pop("workMode", None)
        elif record.get("workMode") == "WORK_FROM_OFFICE" and is_within_office(d["km"]):
            record["workMode"] = "WORK_FROM_OFFICE"
        else:
            record["workMode"] = "WORK_FROM_HOME"
    apply_shift_hours(record)
    return record


def regularize_attendance(rec_id: str, updates: dict, regularized_by: str) -> Optional[dict]:
    record = store.attendanceRecords.get(rec_id)
    if not record:
        return None
    record.update({k: v for k, v in updates.items() if v is not None})
    record["isRegularized"] = True
    record["regularizedBy"] = regularized_by
    apply_shift_hours(record)
    return record


def create_shift(data: dict) -> dict:
    shift_id = f"shift_{now_ms()}"
    shift = {**data, "isNightShift": bool(data.get("isNightShift")) or data["endTime"] < data["startTime"], "_id": shift_id, "createdAt": now_iso()}
    store.shifts[shift_id] = shift
    return shift


def update_shift(shift_id: str, updates: dict) -> Optional[dict]:
    shift = store.shifts.get(shift_id)
    if not shift:
        return None
    updated = {**shift, **updates}
    if updated.get("endTime", "") < updated.get("startTime", ""):
        updated["isNightShift"] = True
    store.shifts[shift_id] = updated
    return updated
