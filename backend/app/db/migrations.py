"""
Start-up data fixes and imports, run after saved data is loaded.

Every step is safe to repeat: imports only add what is missing and never overwrite a value
someone has since changed in the app.
"""
import json
import re
from typing import Optional

from app.core.config import APP_DIR
from app.core.utils import now_iso
from app.db.store import store
from app.services.daily_wage import compute_wages
from app.services.work_locations import DEFAULT_WORK_LOCATION, LEGACY_UNIT_1_NAME, apply_work_locations

DATA_DIR = APP_DIR / "db" / "data"
ROSTER_FILE = DATA_DIR / "employee_shift_roster.json"
WEEKLY_OFF_FILE = DATA_DIR / "weekly_off_master.json"
ATTENDANCE_REGISTER_FILE = DATA_DIR / "attendance_register_2026_11.json"

# The two daily-rated operators had no shift in the roster; the attendance register shows their hours.
REGISTER_SHIFTS = {
    "IND180": {"name": "Day Shift (08:00 - 18:30)", "startTime": "08:00", "endTime": "18:30", "breakMinutes": 30},
    "IND181": {"name": "12-Hour Shift (08:00 - 20:00)", "startTime": "08:00", "endTime": "20:00", "breakMinutes": 30},
}
# PF and ESI figures entered by hand on the November 2026 sheet. IND180's PF cell on the sheet
# (17,878.50, giving a negative net pay) is a formula error, so no PF is recorded for him.
REGISTER_STATUTORY = {
    "IND180": {"pfEmployee": 0, "pfEmployer": 0},
    "IND181": {"pfEmployee": 3000, "pfEmployer": 3250, "esiEmployeeOverride": 500},
}


def _load(path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[migrations] could not read {path.name}: {exc}")
        return None


def _employee_by_code(code: str) -> Optional[dict]:
    code = code.upper()
    return next((e for e in store.employees.values() if (e.get("employeeCode") or "").upper() == code), None)


def _greenticker(text: str) -> str:
    return text.replace("Greenticker Financial Services LLP", "Indmark Group").replace("Greenticker", "Indmark Group")


# ------------------------------------------------------------------ branding & units
def apply_branding() -> None:
    for org in store.organizations.values():
        org.update({
            "name": "Indmark Group", "code": "INDMARK-HQ", "domain": "indmarkgroup.com", "contactEmail": "admin@indmarkgroup.com",
            "address": {"street": "J-Block, Plot No. 375, M.I.D.C., Bhosari", "city": "Pune", "state": "Maharashtra", "country": "India", "zipCode": "411026"},
        })

    store.locations = apply_work_locations(store.locations)
    for emp in store.employees.values():
        if emp.get("location") == LEGACY_UNIT_1_NAME:
            emp["location"] = DEFAULT_WORK_LOCATION

    for u in store.users.values():
        if u.get("email") == "omkar@greenticker.in":
            u.update({"email": "admin@indmarkgroup.com", "firstName": "Indmark", "lastName": "Admin"})

    for emp in store.employees.values():
        if "omkar@greenticker.in" in (emp.get("workEmail"), emp.get("personalEmail")) or (emp.get("firstName") == "Omkar" and emp.get("lastName") == "Despande"):
            emp.update({"firstName": "Indmark", "lastName": "Admin", "workEmail": "admin@indmarkgroup.com", "personalEmail": "admin@indmarkgroup.com"})
            if emp.get("bankInfo"):
                emp["bankInfo"]["accountHolder"] = "Indmark Admin"

    for log in store.auditLogs:
        if log.get("userEmail") == "omkar@greenticker.in":
            log["userEmail"] = "admin@indmarkgroup.com"

    for sub_id, sub in list(store.onboardingSubmissions.items()):
        raw = json.dumps(sub, ensure_ascii=False)
        if "Omkar Despande" in raw or "omkar@greenticker.in" in raw or "Greenticker" in raw:
            raw = _greenticker(raw.replace("Omkar Despande", "Indmark Admin").replace("omkar@greenticker.in", "admin@indmarkgroup.com"))
            store.onboardingSubmissions[sub_id] = json.loads(raw)

    policy = store.insurancePolicy or {}
    if "Greenticker" in (policy.get("policyName") or ""):
        policy["policyName"] = "Indmark Group Comprehensive Group Medical Insurance (GMC)"
        policy["policyNumber"] = "GMC-2025-IG-8849"
    for enr in store.insuranceEnrollments.values():
        if enr.get("employeeName") == "Omkar Despande":
            enr["employeeName"] = "Indmark Admin"

    for pol in store.policies.values():
        for key in ("title", "summary", "content"):
            if "Greenticker" in (pol.get(key) or ""):
                pol[key] = _greenticker(pol[key])


# ------------------------------------------------------------------ shift roster (Employee Shift Time.xls)
def _code_for(name: str, prefix: str) -> str:
    letters = re.sub(r"[^A-Z]", "", name.upper())[:4] or "X"
    return f"{prefix}-{letters}"


def _ensure_shift(name: str, start: str, end: str, break_minutes: int = 60) -> None:
    if any(s.get("name") == name for s in store.shifts.values()):
        return
    sh, sm = (int(x) for x in start.split(":"))
    eh, em = (int(x) for x in end.split(":"))
    gross = ((eh * 60 + em) - (sh * 60 + sm)) % (24 * 60)
    shift_id = "shift_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    store.shifts[shift_id] = {
        "_id": shift_id, "name": name, "code": f"SFT-{start.replace(':', '')}-{end.replace(':', '')}",
        "startTime": start, "endTime": end, "expectedHours": round((gross - break_minutes) / 60, 2),
        "breakMinutes": break_minutes, "gracePeriodMinutes": 15, "isNightShift": end < start,
        "departments": [], "isActive": True, "createdAt": now_iso(),
    }


def _ensure_department(name: str) -> None:
    if any((d.get("name") or "").lower() == name.lower() for d in store.departments.values()):
        return
    dept_id = "dept_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    store.departments[dept_id] = {
        "_id": dept_id, "name": name, "code": _code_for(name, "IND"), "description": "", "createdAt": now_iso(),
    }


def _ensure_designation(title: str, department: str) -> None:
    if any((d.get("title") or "").lower() == title.lower() for d in store.designations.values()):
        return
    desig_id = "desig_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    store.designations[desig_id] = {"_id": desig_id, "title": title, "departmentName": department, "level": ""}


def import_shift_roster() -> None:
    data = _load(ROSTER_FILE)
    if not data:
        return
    for s in data["shifts"]:
        _ensure_shift(s["name"], s["startTime"], s["endTime"])
    org_id = next(iter(store.organizations), "")
    added = 0
    for r in data["employees"]:
        _ensure_department(r["department"])
        _ensure_designation(r["designation"], r["department"])
        if _employee_by_code(r["employeeCode"]):
            continue
        emp_id = f"emp_{r['employeeCode'].lower()}"
        emp = {
            "_id": emp_id, "userId": "", "organizationId": org_id, "employeeCode": r["employeeCode"],
            "firstName": r["firstName"], "lastName": r["lastName"], "gender": r.get("gender") or "",
            "dob": "", "bloodGroup": "", "personalEmail": "", "workEmail": "", "phone": "",
            "department": r["department"], "designation": r["designation"], "joiningDate": r["joiningDate"],
            "employmentType": "FULL_TIME", "status": "ACTIVE", "shift": r.get("shift") or "",
            "location": r["location"],
        }
        if r.get("middleName"):
            emp["middleName"] = r["middleName"]
        store.employees[emp_id] = emp
        added += 1
    if added:
        print(f"[migrations] shift roster: added {added} employees.")


# ------------------------------------------------------------------ weekly offs (Weekly Off Master File.xlsx)
def import_weekly_offs() -> None:
    data = _load(WEEKLY_OFF_FILE)
    if not data:
        return
    for row in data["weeklyOffs"]:
        emp = _employee_by_code(row["employeeCode"])
        if emp and not emp.get("weeklyOff"):
            emp["weeklyOff"] = row["weeklyOff"]


# ------------------------------------------------------------------ attendance register (Attendance Sheet Excel)
def import_attendance_register() -> None:
    data = _load(ATTENDANCE_REGISTER_FILE)
    if not data:
        return
    month = data["month"]
    for entry in data["employees"]:
        code = entry["employeeCode"]
        emp = _employee_by_code(code)
        if not emp:
            continue
        shift = REGISTER_SHIFTS.get(code)
        if shift:
            _ensure_shift(shift["name"], shift["startTime"], shift["endTime"], shift["breakMinutes"])
            if not emp.get("shift"):
                emp["shift"] = shift["name"]
        if not emp.get("wageType"):
            emp["wageType"] = "DAILY"
            emp["dailyRate"] = entry["dailyRate"]

        register_id = f"wage_{code.lower()}_{month.replace('-', '_')}"
        if register_id not in store.wageRegisters:
            register = {
                "_id": register_id, "employeeId": emp["_id"], "employeeCode": code,
                "employeeName": " ".join(x for x in (emp.get("firstName"), emp.get("middleName"), emp.get("lastName")) if x),
                "department": emp.get("department"), "designation": emp.get("designation"), "location": emp.get("location"),
                "month": month, "dailyRate": entry["dailyRate"], "arrears": entry["sheetTotals"].get("arrears") or 0,
                **REGISTER_STATUTORY.get(code, {}),
                "days": entry["days"], "source": data["source"], "createdAt": now_iso(),
            }
            register["totals"] = compute_wages(register)
            store.wageRegisters[register_id] = register

        for day in entry["days"]:
            if day["status"] not in ("P", "A"):
                continue  # weekly offs and holidays are not attendance records
            rec_id = f"att_reg_{code.lower()}_{day['date'].replace('-', '')}"
            if rec_id in store.attendanceRecords:
                continue
            record = {
                "_id": rec_id, "employeeId": emp["_id"],
                "employeeName": " ".join(x for x in (emp.get("firstName"), emp.get("lastName")) if x),
                "employeeCode": code, "department": emp.get("department"), "date": day["date"],
                "shiftName": emp.get("shift") or "", "shiftExpectedHours": 8, "totalMinutesWorked": 0, "breakMinutes": 0,
                "effectiveWorkingHours": 0, "overtimeMinutes": 0, "overtimeHours": 0, "isNightShift": False,
                "extraDayCredit": 0, "extraPayTier": "NONE", "status": "ABSENT",
                "location": emp.get("location") or "", "source": "ATTENDANCE_REGISTER",
            }
            if day["status"] == "P" and day.get("in"):
                gross = round(day["grossHours"] * 60)
                record.update({
                    "status": "PRESENT", "checkInTime": day["in"], "checkOutTime": day["out"], "totalMinutesWorked": gross,
                    "breakMinutes": round(day["lunchHours"] * 60), "effectiveWorkingHours": day["workHours"],
                    "overtimeMinutes": round(day["otHours"] * 60), "overtimeHours": day["otHours"],
                    "workMode": "WORK_FROM_OFFICE",
                })
            store.attendanceRecords[rec_id] = record


def apply_migrations() -> None:
    steps = (apply_branding, import_shift_roster, import_weekly_offs, import_attendance_register)
    for step in steps:
        try:
            step()
        except Exception as exc:  # a bad import must not stop the server from starting
            print(f"[migrations] {step.__name__} failed: {exc!r}")
