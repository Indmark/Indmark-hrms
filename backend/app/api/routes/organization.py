from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from app.api.deps import json_body, s
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import full_name, now_iso, now_ms
from app.db.store import store
from app.repositories import core
from app.services.geofence import find_office_pin
from app.services.mailer import Mail, esc, send_mail
from app.services.uploads import LOGOS, save_upload

router = APIRouter(tags=["organization"])


@router.get("/departments")
async def departments(user: dict = CurrentUser):
    emps = list(store.employees.values())
    out = []
    for d in store.departments.values():
        name = (d.get("name") or "").lower()
        count = sum(1 for e in emps if name in (e.get("department") or "").lower() or (e.get("department") or "").lower() in name)
        out.append({**d, "memberCount": count})
    return {"departments": out}


@router.post("/departments")
async def create_department(body: dict = Depends(json_body), user: dict = AdminUser):
    name, code = body.get("name"), body.get("code")
    if not name or not code:
        raise ApiError(400, "Name and code are required.")
    head_id = body.get("headEmployeeId")
    head = store.employees.get(head_id) if head_id else None
    dept_id = f"dept_{now_ms()}"
    dept = {
        "_id": dept_id, "name": name, "code": s(code).upper(), "headEmployeeId": head_id,
        "headName": f"{head['firstName']} {head['lastName']}" if head else None,
        "description": body.get("description") or "", "createdAt": now_iso(),
    }
    dept = {k: v for k, v in dept.items() if v is not None}
    store.departments[dept_id] = dept
    core.log_audit(user, "DEPARTMENT_CREATED", "ORGANIZATION", "Department", dept_id, {"name": name, "code": code})
    return JSONResponse({"success": True, "department": dept}, status_code=201)


@router.get("/designations")
async def designations(user: dict = CurrentUser):
    emps = list(store.employees.values())
    return {"designations": [{**d, "memberCount": sum(1 for e in emps if e.get("designation") == d.get("title"))} for d in store.designations.values()]}


@router.get("/locations")
async def locations(user: dict = CurrentUser):
    out = []
    for loc in store.locations.values():
        pin = find_office_pin(loc.get("name"))
        item = {**loc}
        item.pop("latitude", None)
        item.pop("longitude", None)
        if pin:
            item["latitude"], item["longitude"] = pin["latitude"], pin["longitude"]
        out.append(item)
    return {"locations": out}


@router.post("/locations")
async def create_location(body: dict = Depends(json_body), user: dict = AdminUser):
    if not body.get("name"):
        raise ApiError(400, "Location name is required.")
    loc_id = f"loc_{now_ms()}"
    loc = {
        "_id": loc_id, "name": body["name"], "street": body.get("street") or "", "city": body.get("city") or "Pune",
        "state": body.get("state") or "Maharashtra", "country": body.get("country") or "India",
        "zipCode": body.get("zipCode") or "411026", "isHeadquarters": bool(body.get("isHeadquarters")),
    }
    if loc["isHeadquarters"]:
        for other in store.locations.values():
            other["isHeadquarters"] = False
    store.locations[loc_id] = loc
    return JSONResponse({"location": loc}, status_code=201)


@router.get("/organization/hierarchy")
async def hierarchy(user: dict = CurrentUser):
    emps = list(store.employees.values())
    top = next((e for e in emps if not e.get("reportingManagerId") or "Chief Executive" in (e.get("designation") or "")), None)

    def subtree(emp: dict, seen: frozenset) -> dict:
        reports = [e for e in emps if e.get("reportingManagerId") == emp["_id"] and e["_id"] not in seen]
        return {
            "employeeId": emp["_id"], "employeeCode": emp.get("employeeCode"), "name": full_name(emp),
            "designation": emp.get("designation"), "department": emp.get("department"), "status": emp.get("status"),
            "avatarInitials": f"{(emp.get('firstName') or ' ')[0]}{(emp.get('lastName') or ' ')[0]}",
            "reports": [subtree(r, seen | {r["_id"]}) for r in reports],
        }

    return {"hierarchy": subtree(top, frozenset({top["_id"]})) if top else None}


@router.get("/organization/profile")
async def org_profile(user: dict = CurrentUser):
    org = store.organizations.get(user.get("organizationId") or "")
    if not org:
        raise ApiError(404, "Organization not found.")
    return {"organization": org}


@router.put("/organization/profile")
async def update_org_profile(body: dict = Depends(json_body), user: dict = AdminUser):
    org = store.organizations.get(user.get("organizationId") or "")
    if not org:
        raise ApiError(404, "Organization not found.")
    for key in ("name", "code", "domain", "contactEmail", "phone", "taxIdentificationNumber"):
        if body.get(key):
            org[key] = s(body[key]).strip()
    address = body.get("address")
    if isinstance(address, dict):
        current = org.get("address") or {}
        org["address"] = {k: address.get(k) or current.get(k) or "" for k in ("street", "city", "state", "country", "zipCode")}
    return {"success": True, "organization": org}


@router.post("/organization/logo")
async def upload_logo(logo: UploadFile = File(None), user: dict = AdminUser):
    org = store.organizations.get(user.get("organizationId") or "")
    if not org:
        raise ApiError(404, "Organization not found.")
    if logo is None:
        raise ApiError(400, "No logo file uploaded.")
    saved = await save_upload(logo, LOGOS, 2 * 1024 * 1024, "Logo file size cannot exceed 2MB.",
                              {".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif"}, "Logo must be an image file.")
    org["logoUrl"] = f"/uploads/logos/{saved['storedName']}"
    return {"success": True, "logoUrl": org["logoUrl"], "organization": org}


@router.post("/organization/complete-setup")
async def complete_setup(user: dict = AdminUser):
    user["orgSetupCompleted"] = True
    safe = {k: v for k, v in user.items() if k != "passwordHash"}
    return {"success": True, "user": {**safe, "orgSetupCompleted": True}}


@router.post("/organization/contact-manager")
async def contact_manager(body: dict = Depends(json_body), user: dict = CurrentUser):
    message = s(body.get("message"))
    manager = store.employees.get(s(body.get("managerEmployeeId")))
    if not manager:
        raise ApiError(404, "Manager not found.")
    manager_email = manager.get("workEmail") or manager.get("personalEmail")
    manager_name = full_name(manager)
    if not manager_email:
        raise ApiError(400, f"{manager_name} has no email address on file.")
    if not message:
        raise ApiError(400, "Message is required.")
    sender = f"{user.get('firstName')} {user.get('lastName')}"
    to_name = manager_name or "Manager"
    try:
        result = await send_mail(Mail(
            to=s(manager_email),
            subject=body.get("subject") or f"Inquiry regarding Indmark HRMS from {sender}",
            html=(
                '<div style="font-family:sans-serif;padding:20px;border:1px solid #e2e8f0;border-radius:12px;">'
                f'<h2 style="color:#023b77;margin-top:0;">Message for {esc(to_name)}</h2>'
                f"<p>{esc(message).replace(chr(10), '<br/>')}</p>"
                '<hr style="border:none;border-top:1px solid #e2e8f0;margin:16px 0;" />'
                f'<p style="font-size:12px;color:#64748b;">Sent via Indmark HRMS by {esc(sender)} ({esc(user["email"])})</p></div>'
            ),
            text=f"Message for {to_name}:\n\n{message}\n\nSent by {sender} ({user['email']})",
        ))
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "Failed to send email.", details=str(exc))
    return {"success": True, "result": result, "message": f"Email successfully sent to {manager_name or manager_email}."}
