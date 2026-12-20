from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.deps import actor_label, json_body, notify, s
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser, unusable_password_hash
from app.core.utils import full_name, rand_int, today_utc
from app.db.store import store
from app.repositories import core
from app.services.invites import issue_invite
from app.services.onboarding import ensure_submission
from app.services.work_locations import DEFAULT_WORK_LOCATION

router = APIRouter(tags=["employees"])

SELF_EDITABLE = ("personalEmail", "phone", "alternatePhone", "bio", "currentAddress", "emergencyContact")


def _sanitize(emp: dict, user: dict) -> dict:
    """Salary, bank and statutory details only for admins and the employee."""
    if user["role"] == "ADMIN" or emp.get("userId") == user["_id"]:
        return emp
    return {k: v for k, v in emp.items() if k not in ("annualSalary", "bankInfo", "statutory", "dailyRate")}


@router.get("/employees")
async def list_employees(search: str = "", department: str = "", status: str = "", user: dict = CurrentUser):
    employees = [_sanitize(e, user) for e in core.get_employees_for_user(user, search, department, status)]
    return {"total": len(employees), "employees": employees, "userRole": user["role"]}


@router.get("/employees/{emp_id}")
async def get_employee(emp_id: str, user: dict = CurrentUser):
    emp = store.employees.get(emp_id)
    if not emp:
        raise ApiError(404, "Employee record not found.")
    is_self = emp.get("userId") == user["_id"]
    if user["role"] == "EMPLOYEE" and not is_self:
        raise ApiError(403, "Access Denied: Employees can view their own profile only.")
    return {"employee": _sanitize(emp, user), "accessLevel": "SELF" if is_self else user["role"]}


@router.post("/employees")
async def create_employee(request: Request, body: dict = Depends(json_body), actor: dict = AdminUser):
    first, last, work_email = body.get("firstName"), body.get("lastName"), body.get("workEmail")
    department, designation = body.get("department"), body.get("designation")
    if not first or not last or not work_email or not department or not designation:
        raise ApiError(400, "Required fields missing (firstName, lastName, workEmail, department, designation).")
    clean = s(work_email).strip().lower()
    if core.find_user_by_email(clean):
        raise ApiError(409, "An account with this work email already exists.")

    user = core.create_user({
        "email": clean, "passwordHash": unusable_password_hash(), "passwordPending": True,
        "firstName": s(first).strip(), "lastName": s(last).strip(), "role": "EMPLOYEE",
        "organizationId": actor.get("organizationId"), "onboardingCompleted": False, "onboardingStep": 1, "isActive": True,
    })
    manager_id = body.get("reportingManagerId")
    manager_name = None
    if manager_id and store.employees.get(manager_id):
        mgr = store.employees[manager_id]
        manager_name = f"{full_name(mgr)} ({mgr.get('designation')})"

    code = f"ZEN-{100 + rand_int(900)}"
    personal = body.get("personalEmail")
    emp_data = {
        "userId": user["_id"], "organizationId": actor.get("organizationId"), "employeeCode": code,
        "firstName": user["firstName"], "lastName": user["lastName"], "gender": body.get("gender") or "Unspecified",
        "dob": body.get("dob") or "1995-01-01", "bloodGroup": body.get("bloodGroup") or "O+",
        "personalEmail": s(personal).strip().lower() if personal else clean, "workEmail": clean,
        "phone": body.get("phone") or "+91 98000 00000", "department": s(department).strip(), "designation": s(designation).strip(),
        "reportingManagerId": manager_id, "reportingManagerName": manager_name,
        "joiningDate": body.get("joiningDate") or today_utc(), "employmentType": body.get("employmentType") or "FULL_TIME",
        "status": "PROBATION", "shift": body.get("shift") or "Standard General (09:00 - 18:00)",
        "location": s(body.get("location") or DEFAULT_WORK_LOCATION).strip(),
        "annualSalary": float(body["annualSalary"]) if body.get("annualSalary") not in (None, "") else 120000,
        "currentAddress": {"line": "Pending Employee Update", "city": "", "state": "", "country": "India", "postalCode": ""},
    }
    emp = core.create_employee({k: v for k, v in emp_data.items() if v is not None})
    core.update_user(user["_id"], {"employeeId": emp["_id"]})

    sub = ensure_submission(user, emp)
    core.update_onboarding_submission(sub["_id"], {
        "status": "IN_PROGRESS",
        "sectionsData": {**sub.get("sectionsData", {}), "employmentDetails": {
            "employeeCode": code, "joiningDate": emp["joiningDate"], "employmentType": emp["employmentType"],
            "department": emp["department"], "designation": emp["designation"], "location": emp["location"],
            "reportingManagerName": emp.get("reportingManagerName") or "", "filledBy": actor_label(actor),
        }},
    })
    core.log_audit(actor, "EMPLOYEE_CREATED", "EMPLOYEE", "Employee", emp["_id"],
                   {"employeeCode": code, "name": full_name(emp), "department": emp["department"]})
    invite = await issue_invite(request, user, emp, actor, False)
    return JSONResponse({
        "success": True, "message": "Employee record created and onboarding invite link sent.", "employee": emp,
        "submissionId": sub["_id"], "loginEmail": clean, "invite": invite,
    }, status_code=201)


@router.put("/employees/{emp_id}")
async def update_employee(emp_id: str, body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = store.employees.get(emp_id)
    if not emp:
        raise ApiError(404, "Employee not found.")
    is_self = emp.get("userId") == user["_id"]
    if user["role"] == "EMPLOYEE" and not is_self:
        raise ApiError(403, "Unauthorized to modify other employee records.")
    if user["role"] == "ADMIN":
        allowed = {k: v for k, v in body.items() if k not in ("_id", "userId")}
    else:
        allowed = {k: body[k] for k in SELF_EDITABLE if body.get(k)}
    updated = core.update_employee(emp_id, allowed)
    core.log_audit(user, "EMPLOYEE_UPDATED", "EMPLOYEE", "Employee", emp_id, {"updatedFields": list(allowed)})
    return {"success": True, "employee": updated}


@router.patch("/employees/{emp_id}/status")
async def update_employee_status(emp_id: str, body: dict = Depends(json_body), admin: dict = AdminUser):
    emp = store.employees.get(emp_id)
    if not emp:
        raise ApiError(404, "Employee not found.")
    status, is_active = body.get("status"), body.get("isActive")
    updated = core.update_employee(emp_id, {"status": status or emp.get("status")})
    if isinstance(is_active, bool) and emp.get("userId"):
        core.update_user(emp["userId"], {"isActive": is_active})
    core.log_audit(admin, "EMPLOYEE_DEACTIVATED" if is_active is False else "EMPLOYEE_STATUS_CHANGED", "EMPLOYEE", "Employee", emp_id,
                   {k: v for k, v in {"newStatus": status, "isActive": is_active}.items() if v is not None})
    return {"success": True, "employee": updated}


# ------------------------------------------------------------------ career lifecycle
@router.get("/lifecycle/events")
async def lifecycle_events(eventType: str = "", employeeId: str = "", user: dict = CurrentUser):
    events = core.get_lifecycle_events_for_user(user, eventType, employeeId)
    return {"total": len(events), "events": events}


@router.post("/lifecycle/events")
async def create_lifecycle_event(body: dict = Depends(json_body), user: dict = AdminUser):
    emp_id, event_type, effective = body.get("employeeId"), body.get("eventType"), body.get("effectiveDate")
    new_value, reason = body.get("newValue"), body.get("reason")
    if not emp_id or not event_type or not effective or not new_value or not reason:
        raise ApiError(400, "employeeId, eventType, effectiveDate, newValue, and reason are required.")
    emp = store.employees.get(emp_id)
    if not emp:
        raise ApiError(404, "Employee not found.")
    event_data = {
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "eventType": event_type, "effectiveDate": effective,
        "previousValue": body.get("previousValue") or "Current", "newValue": new_value, "reason": reason,
        "initiatedBy": actor_label(user), "approvalStatus": "APPROVED", "notes": body.get("notes"),
    }
    event = core.create_lifecycle_event({k: v for k, v in event_data.items() if v is not None})
    field = {"PROMOTION": "designation", "DESIGNATION_CHANGE": "designation", "TRANSFER": "department", "STATUS_CHANGE": "status"}.get(event_type)
    if field:
        core.update_employee(emp["_id"], {field: new_value})
    elif event_type == "CONFIRMATION":
        core.update_employee(emp["_id"], {"status": "ACTIVE"})
    if emp.get("userId"):
        notify(emp["userId"], f"Career Lifecycle Update: {event_type}", f"Your profile has been updated ({event_type}): {new_value}. Effective {effective}.")
    core.log_audit(user, f"LIFECYCLE_{event_type}", "LIFECYCLE", "Employee", emp["_id"],
                   {k: v for k, v in {"previousValue": body.get("previousValue"), "newValue": new_value, "effectiveDate": effective, "reason": reason}.items() if v is not None})
    return JSONResponse({"success": True, "event": event, "updatedEmployee": store.employees.get(emp["_id"])}, status_code=201)
