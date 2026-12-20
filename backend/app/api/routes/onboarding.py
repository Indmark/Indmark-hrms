from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.deps import actor_label, json_body, notify, s
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser, unusable_password_hash
from app.core.utils import full_name, now_iso, now_ms, parse_ts
from app.db.store import store
from app.repositories import core
from app.services import onboarding as onb
from app.services.invites import issue_invite, pending_token_for_user

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

SECTION_TITLES = ["Core Profile", "Emergency Details", "Employment Details", "Banking Details", "PF / ESI",
                  "Income Tax Declaration", "Insurance and Nominee", "Documents Upload"]


@router.get("/me")
async def my_onboarding(user: dict = CurrentUser):
    employee = store.employees.get(user.get("employeeId") or "")
    sub = onb.find_submission_by_user(user["_id"])
    manager = (employee or {}).get("reportingManagerName")
    if not manager and employee and employee.get("reportingManagerId"):
        mgr = store.employees.get(employee["reportingManagerId"])
        if mgr:
            manager = full_name(mgr)
    step = min(onb.TOTAL_STEPS, max(1, user.get("onboardingStep") or 1))
    out = {
        "userId": user["_id"], "onboardingCompleted": user.get("onboardingCompleted"), "currentStep": step,
        "totalSteps": onb.TOTAL_STEPS,
        "employment": {
            "employeeCode": employee.get("employeeCode"), "joiningDate": employee.get("joiningDate"),
            "employmentType": employee.get("employmentType"), "department": employee.get("department"),
            "designation": employee.get("designation"), "location": employee.get("location"), "reportingManagerName": manager or "",
        } if employee else None,
        "draft": (sub or {}).get("sectionsData") or {},
        "sections": [
            {"id": i + 1, "title": t, "completed": user.get("onboardingCompleted") if i == 7 else step > i + 1}
            for i, t in enumerate(SECTION_TITLES)
        ],
    }
    if employee:
        out["employee"] = employee
    if sub and sub.get("status"):
        out["submissionStatus"] = sub["status"]
    if sub and sub.get("rejectionRemarks"):
        out["rejectionRemarks"] = sub["rejectionRemarks"]
    return out


@router.post("/step")
async def save_step(body: dict = Depends(json_body), user: dict = CurrentUser):
    step, data = body.get("step"), body.get("data")
    if not isinstance(step, int) or isinstance(step, bool) or step < 1 or step > onb.TOTAL_STEPS:
        raise ApiError(400, f"Step must be a whole number between 1 and {onb.TOTAL_STEPS}.")
    emp = store.employees.get(user.get("employeeId") or "")
    sub = onb.ensure_submission(user, emp)
    key = onb.STEP_KEYS.get(step)
    next_step = min(onb.TOTAL_STEPS, max(user.get("onboardingStep") or 1, step + 1))
    patch = {"currentStep": next_step, "totalSteps": onb.TOTAL_STEPS}
    if key and isinstance(data, dict):
        patch["sectionsData"] = {**(sub.get("sectionsData") or {}), key: data}
        if emp and step == 1:
            fields = {k: data.get(k) for k in ("firstName", "lastName", "dob", "gender", "phone", "personalEmail", "currentAddress", "permanentAddress")}
            fields["alternatePhone"] = data.get("alternatePhone") or None
            core.update_employee(emp["_id"], {k: v for k, v in fields.items() if v is not None})
            patch.update({"personalEmail": data.get("personalEmail"), "phone": data.get("phone"),
                          "employeeName": f"{data.get('firstName')} {data.get('lastName')}"})
        if emp and step == 2:
            core.update_employee(emp["_id"], {"emergencyContact": {"name": data.get("name"), "relationship": data.get("relation"), "phone": data.get("phone")}})
    core.update_onboarding_submission(sub["_id"], patch)
    core.update_user(user["_id"], {"onboardingStep": next_step})
    return {"success": True, "stepSaved": step, "nextStep": next_step}


@router.post("/complete")
async def complete(body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = store.employees.get(user.get("employeeId") or "")
    sub = onb.ensure_submission(user, emp)
    missing = [k for k in onb.REQUIRED_KEYS if not (sub.get("sectionsData") or {}).get(k)]
    if missing:
        raise ApiError(400, "Please complete all sections before submitting.", missing=missing)
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    documents = data.get("documents") if isinstance(data.get("documents"), list) else []
    now = now_iso()
    docs = [{
        "id": f"doc_{sub['_id']}_{i + 1}", "category": s(d.get("category") or "GENERAL"),
        "documentName": s(d.get("documentName") or "Document"), "fileName": s(d.get("fileName")),
        "fileSize": s(d.get("fileSize")), "fileType": s(d.get("fileType")), "uploadedAt": now, "status": "PENDING",
    } for i, d in enumerate(x for x in documents if isinstance(x, dict))]
    updated = core.update_onboarding_submission(sub["_id"], {
        "status": "SUBMITTED", "submittedAt": now, "currentStep": onb.TOTAL_STEPS, "totalSteps": onb.TOTAL_STEPS,
        "documents": docs, "sectionsData": {**(sub.get("sectionsData") or {}), "documentsMeta": {"isFresher": bool(data.get("isFresher"))}},
    })
    updated.pop("rejectionRemarks", None)
    onb.sync_docs_to_repository({**sub, "documents": docs}, "PENDING")
    core.update_user(user["_id"], {"onboardingCompleted": True, "onboardingStep": onb.TOTAL_STEPS})
    core.log_audit(user, "ONBOARDING_SUBMITTED", "ONBOARDING", "OnboardingSubmission", sub["_id"], {"submittedAt": now, "documentCount": len(docs)})
    return {"success": True, "message": "Onboarding submitted for HR verification. Welcome to Indmark HRMS!", "onboardingCompleted": True}


@router.post("/employees")
async def create_onboarding_employee(request: Request, body: dict = Depends(json_body), actor: dict = AdminUser):
    required = ("firstName", "lastName", "workEmail", "employeeCode", "joiningDate", "department", "designation", "location")
    missing = [k for k in required if not s(body.get(k)).strip()]
    if missing:
        raise ApiError(400, f"Required fields missing: {', '.join(missing)}.")
    employment_type = body.get("employmentType")
    if employment_type not in ("INTERN", "FULL_TIME", "CONTRACT"):
        raise ApiError(400, "Employee type must be INTERN, FULL_TIME or CONTRACT.")
    email = s(body["workEmail"]).strip().lower()
    if core.find_user_by_email(email):
        raise ApiError(409, "An account with this work email already exists.")
    code = s(body["employeeCode"]).strip().upper()
    if any((e.get("employeeCode") or "").upper() == code for e in store.employees.values()):
        raise ApiError(409, f"Employee ID {code} is already in use.")

    manager_id = body.get("reportingManagerId")
    manager_name = "General Assignment"
    if manager_id and store.employees.get(manager_id):
        mgr = store.employees[manager_id]
        manager_name = f"{full_name(mgr)} ({mgr.get('designation')})"

    user = core.create_user({
        "email": email, "passwordHash": unusable_password_hash(), "passwordPending": True,
        "firstName": s(body["firstName"]).strip(), "lastName": s(body["lastName"]).strip(), "role": "EMPLOYEE",
        "organizationId": actor.get("organizationId"), "onboardingCompleted": False, "onboardingStep": 1, "isActive": True,
    })
    emp_data = {
        "userId": user["_id"], "organizationId": actor.get("organizationId"), "employeeCode": code,
        "firstName": user["firstName"], "lastName": user["lastName"], "gender": "", "dob": "", "bloodGroup": "",
        "personalEmail": "", "workEmail": email, "phone": "", "department": s(body["department"]).strip(),
        "designation": s(body["designation"]).strip(), "reportingManagerId": manager_id or None,
        "reportingManagerName": manager_name, "joiningDate": body["joiningDate"], "employmentType": employment_type,
        "status": "PROBATION", "shift": "Standard General (09:00 - 18:00)", "location": s(body["location"]).strip(),
    }
    emp = core.create_employee({k: v for k, v in emp_data.items() if v is not None})
    core.update_user(user["_id"], {"employeeId": emp["_id"]})
    sub = onb.ensure_submission(user, emp)
    core.update_onboarding_submission(sub["_id"], {
        "status": "IN_PROGRESS",
        "sectionsData": {**(sub.get("sectionsData") or {}), "employmentDetails": {
            "employeeCode": code, "joiningDate": body["joiningDate"], "employmentType": employment_type,
            "department": emp["department"], "designation": emp["designation"], "location": emp["location"],
            "reportingManagerName": manager_name, "filledBy": actor_label(actor),
        }},
    })
    core.log_audit(actor, "ONBOARDING_EMPLOYEE_CREATED", "ONBOARDING", "Employee", emp["_id"],
                   {"employeeCode": code, "name": full_name(user), "department": emp["department"]})
    invite = await issue_invite(request, user, emp, actor, False)
    return JSONResponse({"success": True, "employee": emp, "submissionId": sub["_id"], "loginEmail": email, "invite": invite}, status_code=201)


@router.post("/employees/{employee_id}/resend-invite")
async def resend_invite(employee_id: str, request: Request, actor: dict = AdminUser):
    emp = store.employees.get(employee_id)
    if not emp:
        raise ApiError(404, "Employee not found.")
    user = store.users.get(emp.get("userId") or "")
    if not user:
        raise ApiError(404, "User account not found.")
    if not user.get("passwordPending"):
        raise ApiError(400, "This employee has already set a password. No invite is needed.")
    return {"success": True, "invite": await issue_invite(request, user, emp, actor, True)}


@router.get("/queue")
async def queue(user: dict = AdminUser):
    submissions = []
    for sub in core.get_onboarding_submissions():
        u = store.users.get(sub.get("userId") or "")
        pending = bool(u and u.get("passwordPending") is True)
        tok = pending_token_for_user(sub["userId"]) if pending else None
        item = {**sub, "invitePending": pending, "inviteExpired": pending and (not tok or parse_ts(tok["expiresAt"]) <= now_ms())}
        if tok:
            item["inviteExpiresAt"] = tok["expiresAt"]
        submissions.append(item)
    count = lambda st: sum(1 for x in submissions if x.get("status") == st)  # noqa: E731
    stats = {"total": len(submissions), "submitted": count("SUBMITTED"), "inProgress": count("IN_PROGRESS"),
             "verified": count("VERIFIED"), "needsCorrection": count("NEEDS_CORRECTION")}
    return {"submissions": submissions, "stats": stats}


@router.get("/submissions/{sub_id}")
async def submission(sub_id: str, user: dict = AdminUser):
    sub = store.onboardingSubmissions.get(sub_id)
    if not sub:
        raise ApiError(404, "Onboarding submission not found.")
    return {"submission": sub}


@router.post("/submissions/{sub_id}/verify")
async def verify(sub_id: str, user: dict = AdminUser):
    sub = store.onboardingSubmissions.get(sub_id)
    if not sub:
        raise ApiError(404, "Submission not found.")
    updated = core.update_onboarding_submission(sub_id, {"status": "VERIFIED", "verifiedAt": now_iso(), "verifiedBy": actor_label(user)})
    updated.pop("rejectionRemarks", None)
    onb.sync_docs_to_repository(sub, "VERIFIED", verified_by=actor_label(user))
    if sub.get("userId"):
        core.update_user(sub["userId"], {"onboardingCompleted": True, "onboardingStep": onb.TOTAL_STEPS})
    emp = store.employees.get(sub.get("employeeId") or "")
    if emp and emp.get("status") == "PROBATION":
        core.update_employee(emp["_id"], {"status": "ACTIVE"})
    notify(sub.get("userId"), "Onboarding Approved & Verified", "Your onboarding profile has been approved and verified by HR. Welcome aboard!", "ONBOARDING")
    core.log_audit(user, "ONBOARDING_VERIFIED", "ONBOARDING", "OnboardingSubmission", sub_id,
                   {"candidate": sub.get("employeeName"), "employeeCode": sub.get("employeeCode")})
    return {"success": True, "submission": updated}


@router.post("/submissions/{sub_id}/request-changes")
async def request_changes(sub_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    remarks = body.get("remarks")
    if not remarks:
        raise ApiError(400, "Remarks explaining what needs correction are required.")
    sub = store.onboardingSubmissions.get(sub_id)
    if not sub:
        raise ApiError(404, "Submission not found.")
    updated = core.update_onboarding_submission(sub_id, {"status": "NEEDS_CORRECTION", "rejectionRemarks": remarks})
    onb.sync_docs_to_repository(sub, "REVISION_REQUESTED", reason=remarks, verified_by=actor_label(user))
    notify(sub.get("userId"), "Action Required: Onboarding Corrections Needed",
           f"HR reviewed your submission and requested adjustments: {remarks}", "ONBOARDING")
    core.log_audit(user, "ONBOARDING_CORRECTION_REQUESTED", "ONBOARDING", "OnboardingSubmission", sub_id, {"remarks": remarks})
    return {"success": True, "submission": updated}
