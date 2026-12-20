from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.deps import actor_label, client_ip, json_body
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import js_round, today_utc
from app.db.store import store
from app.repositories import core
from app.services.geofence import OFFICE_RADIUS_KM, is_valid_fix

router = APIRouter(tags=["attendance"])


def _location_text(location) -> str:
    if isinstance(location, dict) and isinstance(location.get("latitude"), (int, float)) and not isinstance(location.get("latitude"), bool):
        return (f"Lat: {location['latitude']:.4f}, Lng: {float(location.get('longitude') or 0):.4f} "
                f"(±{js_round(location.get('accuracy') or 10):.0f}m)")
    if isinstance(location, str):
        return location
    return "Office Location"


def _target_employee(user: dict, body: dict, action: str) -> str:
    emp_id = body.get("employeeId") if user["role"] == "ADMIN" and body.get("employeeId") else user.get("employeeId")
    if not emp_id:
        raise ApiError(400, f"No associated employee record found for {action}.")
    if emp_id not in store.employees:
        raise ApiError(404, "Employee not found.")
    return emp_id


@router.get("/attendance")
async def list_attendance(date: str = "", month: str = "", employeeId: str = "", status: str = "", user: dict = CurrentUser):
    records = core.get_attendance_for_user(user, date, month, employeeId, status)
    today = [r for r in records if r.get("date") == today_utc()]
    total = lambda key: js_round(sum(r.get(key) or 0 for r in records) * 100) / 100  # noqa: E731
    stats = {
        "totalRecords": len(records),
        "todayPresent": sum(1 for r in today if r.get("status") in ("PRESENT", "WORK_FROM_HOME")),
        "todayCheckedInNow": sum(1 for r in today if r.get("checkInTime") and not r.get("checkOutTime")),
        "todayLate": sum(1 for r in today if r.get("status") == "LATE"),
        "totalOvertimeHours": total("overtimeHours"),
        "totalExtraDayCredit": total("extraDayCredit"),
        "totalWorkedHours": total("effectiveWorkingHours"),
    }
    return {"records": records, "stats": stats, "userRole": user["role"]}


@router.post("/attendance/check-in")
async def check_in(request: Request, body: dict = Depends(json_body), user: dict = CurrentUser):
    emp_id = _target_employee(user, body, "check-in")
    location = body.get("location")
    text = _location_text(location)
    geo = location if is_valid_fix(location) else None
    record = core.check_in(emp_id, text, client_ip(request), geo, body.get("clientTime"))
    core.log_audit(user, "ATTENDANCE_CHECK_IN", "ATTENDANCE", "AttendanceRecord", record["_id"], {
        k: v for k, v in {"time": record.get("checkInTime"), "location": text, "workMode": record.get("workMode"),
                          "distanceKm": record.get("checkInDistanceKm")}.items() if v is not None})
    km = record.get("checkInDistanceKm") or 0
    if record.get("workMode") == "WORK_FROM_OFFICE":
        mode = f" You are {js_round(km * 1000):.0f} m from the office (within {OFFICE_RADIUS_KM * 1000:g} m) - marked Work From Office."
    elif record.get("workMode") == "WORK_FROM_HOME":
        mode = f" You are {km:.2f} km from the office (outside {OFFICE_RADIUS_KM:g} km) - marked Work From Home."
    else:
        mode = " Your unit has no GPS pin yet, so office / home was not marked."
    return {"success": True, "message": f"Checked in successfully at {record.get('checkInTime')}.{mode}", "record": record}


@router.post("/attendance/check-out")
async def check_out(body: dict = Depends(json_body), user: dict = CurrentUser):
    emp_id = _target_employee(user, body, "check-out")
    location = body.get("location")
    text = _location_text(location)
    geo = location if is_valid_fix(location) else None
    record = core.check_out(emp_id, text, geo, body.get("clientTime"))
    core.log_audit(user, "ATTENDANCE_CHECK_OUT", "ATTENDANCE", "AttendanceRecord", record["_id"], {
        k: v for k, v in {
            "time": record.get("checkOutTime"), "effectiveHours": record.get("effectiveWorkingHours"),
            "overtimeHours": record.get("overtimeHours"), "extraDayCredit": record.get("extraDayCredit"),
            "extraPayTier": record.get("extraPayTier"), "workMode": record.get("workMode"), "distanceKm": record.get("checkOutDistanceKm"),
        }.items() if v is not None})
    credit = record.get("extraDayCredit")
    credit_text = f" Extra pay earned: +{credit:g} day{'' if credit == 1 else 's'}." if credit else " No extra pay for this shift."
    mode = {
        "WORK_FROM_OFFICE": " Day marked Work From Office (check-in and check-out both within 0.5 km of the office).",
        "WORK_FROM_HOME": " Day marked Work From Home (check-in or check-out was more than 0.5 km from the office).",
    }.get(record.get("workMode"), "")
    hours = js_round((record.get("totalMinutesWorked") or 0) / 60 * 100) / 100
    return {"success": True, "message": f"Checked out successfully at {record.get('checkOutTime')}. Total time: {hours:g}h (break included).{credit_text}{mode}", "record": record}


@router.post("/attendance/{rec_id}/regularize")
async def regularize(rec_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    reason = str(body.get("reason") or "").strip()
    if not reason:
        raise ApiError(400, "A justification reason is required for regularization.")
    updates = {"checkInTime": body.get("checkInTime"), "checkOutTime": body.get("checkOutTime"), "status": body.get("status"), "regularizationReason": reason}
    updated = core.regularize_attendance(rec_id, updates, actor_label(user))
    if not updated:
        raise ApiError(404, "Attendance record not found.")
    core.log_audit(user, "ATTENDANCE_REGULARIZED", "ATTENDANCE", "AttendanceRecord", rec_id,
                   {k: v for k, v in {**updates, "reason": reason}.items() if k != "regularizationReason" and v is not None})
    return {"success": True, "record": updated}


# ------------------------------------------------------------------ shifts
@router.get("/shifts")
async def shifts(user: dict = CurrentUser):
    return {"shifts": list(store.shifts.values())}


@router.post("/shifts")
async def create_shift(body: dict = Depends(json_body), user: dict = AdminUser):
    name, start, end = body.get("name"), body.get("startTime"), body.get("endTime")
    if not name or not start or not end:
        raise ApiError(400, "Shift name, start time, and end time are required.")
    try:
        expected = float(body.get("expectedHours") or 0) or 8
    except (TypeError, ValueError):
        expected = 8
    shift = core.create_shift({
        "name": name, "code": body.get("code") or str(name)[:4].upper(), "startTime": start, "endTime": end,
        "expectedHours": expected, "breakMinutes": body.get("breakMinutes") or 60,
        "gracePeriodMinutes": body.get("gracePeriodMinutes") or 15, "isNightShift": bool(body.get("isNightShift")),
        "departments": body["departments"] if isinstance(body.get("departments"), list) else ["All"],
        "isActive": bool(body["isActive"]) if body.get("isActive") is not None else True,
    })
    return JSONResponse({"success": True, "shift": shift}, status_code=201)


@router.put("/shifts/{shift_id}")
async def update_shift(shift_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    updated = core.update_shift(shift_id, {k: v for k, v in body.items() if k != "_id"})
    if not updated:
        raise ApiError(404, "Shift not found.")
    return {"success": True, "shift": updated}


@router.delete("/shifts/{shift_id}")
async def delete_shift(shift_id: str, user: dict = AdminUser):
    if store.shifts.pop(shift_id, None) is None:
        raise ApiError(404, "Shift not found.")
    return {"success": True, "message": "Shift deleted successfully."}
