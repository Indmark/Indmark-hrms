"""Policies, POSH, holidays, announcements, reviews, HR desk, assets, letters, notifications, AI assistant."""
import asyncio
import re

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from app.api.deps import actor_label, client_ip, json_body, s
from app.core.config import settings
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import full_name, now_iso, now_ms, rand_id, rand_int, today_utc
from app.db.store import store
from app.repositories import core, modules
from app.services.uploads import POLICIES, save_upload

router = APIRouter(tags=["company"])

ASSET_TYPES = ("LAPTOP", "PHONE", "CHARGER", "TABLET", "HEADSET", "CHAIR", "DESK", "CABINET",
               "SOFTWARE_LICENSE", "SUBSCRIPTION", "CAR", "BIKE", "OTHER")


# ------------------------------------------------------------------ policies
@router.get("/policies")
async def policies(user: dict = CurrentUser):
    acks = store.policyAcknowledgements
    if user.get("employeeId"):
        acks = [a for a in acks if a.get("employeeId") == user["employeeId"]]
    return {"policies": list(store.policies.values()), "acknowledgements": acks}


@router.post("/policies")
async def create_policy(body: dict = Depends(json_body), user: dict = AdminUser):
    title, category, content = body.get("title"), body.get("category"), body.get("content")
    if not title or not category or not content:
        raise ApiError(400, "title, category, and content are required.")
    pol_id, now = f"pol_{now_ms()}", now_iso()
    policy = {
        "_id": pol_id, "title": s(title).strip(), "category": category, "version": body.get("version") or "1.0",
        "summary": body.get("summary") or "", "content": s(content).strip(), "mandatory": bool(body.get("mandatory")),
        "effectiveDate": body.get("effectiveDate") or now[:10], "lastUpdated": now, "status": "ACTIVE",
    }
    store.policies[pol_id] = policy
    return JSONResponse({"success": True, "policy": policy}, status_code=201)


@router.post("/policies/upload")
async def upload_policy(
    policyPdf: UploadFile = File(None), title: str = Form(None), category: str = Form(None), version: str = Form(None),
    effectiveDate: str = Form(None), summary: str = Form(None), mandatory: str = Form(None), user: dict = AdminUser,
):
    if policyPdf is None:
        raise ApiError(400, "No PDF file uploaded.")
    saved = await save_upload(policyPdf, POLICIES, 10 * 1024 * 1024, "Policy PDF size cannot exceed 10MB.", {".pdf"}, "Policy must be a PDF file.")
    pol_id = f"pol_{now_ms()}"
    policy = {
        "_id": pol_id, "title": title or saved["originalName"], "category": category or "GENERAL", "version": version or "v1.0",
        "summary": summary or "", "content": f"Uploaded PDF Policy Document: {saved['originalName']}",
        "fileUrl": f"/uploads/policies/{saved['storedName']}", "fileName": saved["originalName"], "fileSize": saved["size"],
        "mandatory": mandatory == "true", "effectiveDate": effectiveDate or today_utc(), "lastUpdated": today_utc(),
    }
    store.policies[pol_id] = policy
    return JSONResponse({"success": True, "policy": policy}, status_code=201)


@router.delete("/policies/{pol_id}")
async def delete_policy(pol_id: str, user: dict = AdminUser):
    if store.policies.pop(pol_id, None) is None:
        raise ApiError(404, "Policy not found.")
    return {"success": True, "message": "Policy deleted successfully."}


@router.post("/policies/{pol_id}/acknowledge")
async def acknowledge_policy(pol_id: str, request: Request, body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = store.employees.get(user.get("employeeId") or "")
    name = full_name(emp) if emp else f"{user.get('firstName')} {user.get('lastName')}"
    ack = modules.acknowledge_policy(pol_id, user.get("employeeId") or "emp_01", name, body.get("signature") or f"{name} (Digital)",
                                     client_ip(request) or "127.0.0.1")
    return {"success": True, "acknowledgement": ack}


# ------------------------------------------------------------------ POSH (HR only)
@router.get("/posh/cases")
async def posh_cases(user: dict = AdminUser):
    return {"cases": list(store.poshCases.values())}


@router.post("/posh/cases")
async def create_posh_case(body: dict = Depends(json_body), user: dict = AdminUser):
    if not body.get("respondentName") or not body.get("description"):
        raise ApiError(400, "Missing required POSH case fields.")
    anonymous = bool(body.get("isAnonymous"))
    case = modules.create_posh_case({
        "caseNumber": f"POSH-2026-{100 + rand_int(900)}", "incidentDate": body.get("incidentDate") or today_utc(),
        "complainantName": "Protected Anonymous" if anonymous else (body.get("complainantName") or "Anonymous"),
        "complainantCode": "CONFIDENTIAL" if anonymous else (body.get("complainantCode") or "CONFIDENTIAL"),
        "isAnonymous": anonymous, "respondentName": body["respondentName"],
        "respondentDesignation": body.get("respondentDesignation") or "Unspecified",
        "respondentDepartment": body.get("respondentDepartment") or "Unspecified", "description": body["description"],
        "committeeAssigned": body.get("committeeAssigned") or "Internal Complaints Committee Lead",
    })
    return JSONResponse({"success": True, "case": case}, status_code=201)


@router.put("/posh/cases/{case_id}/stage")
async def posh_stage(case_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    updated = modules.update_posh_stage(case_id, body.get("stage"), body.get("notes"), body.get("status"))
    if not updated:
        raise ApiError(404, "POSH case not found.")
    return {"success": True, "case": updated}


# ------------------------------------------------------------------ holidays, announcements, reviews
@router.get("/holidays")
async def holidays(user: dict = CurrentUser):
    return {"holidays": sorted(store.holidays.values(), key=lambda h: h.get("date") or "")}


@router.get("/announcements")
async def announcements(user: dict = CurrentUser):
    return {"announcements": modules.get_announcements()}


@router.post("/announcements")
async def create_announcement(body: dict = Depends(json_body), user: dict = AdminUser):
    if not body.get("title") or not body.get("content"):
        raise ApiError(400, "Title and content are required.")
    data = {
        "title": body["title"], "content": body["content"], "category": body.get("category") or "GENERAL",
        "priority": body.get("priority") or "NORMAL", "publishedBy": actor_label(user), "pinned": bool(body.get("pinned")),
        "targetDepartment": body.get("targetDepartment"),
    }
    ann = modules.create_announcement({k: v for k, v in data.items() if v is not None})
    return JSONResponse({"success": True, "announcement": ann}, status_code=201)


@router.get("/performance/reviews")
async def reviews(employeeId: str = "", user: dict = CurrentUser):
    return {"reviews": modules.get_performance_reviews(user, employeeId)}


# ------------------------------------------------------------------ HR service desk, F&F, audit
@router.get("/hr-requests")
async def hr_requests(status: str = "", user: dict = CurrentUser):
    return {"requests": modules.get_hr_requests(user, status)}


@router.post("/hr-requests")
async def create_hr_request(body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = store.employees.get(user.get("employeeId") or "")
    if not emp:
        raise ApiError(400, "No employee record linked to current user.")
    if not body.get("subject") or not body.get("description"):
        raise ApiError(400, "Subject and description are required.")
    doc = modules.create_hr_request({
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "category": body.get("category") or "GENERAL", "subject": body["subject"],
        "description": body["description"], "priority": body.get("priority") or "MEDIUM",
    })
    return JSONResponse({"success": True, "request": doc}, status_code=201)


@router.put("/hr-requests/{req_id}/resolve")
async def resolve_hr_request(req_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    if not body.get("remarks"):
        raise ApiError(400, "Resolution remarks are required.")
    updated = modules.resolve_hr_request(req_id, body["remarks"])
    if not updated:
        raise ApiError(404, "HR request ticket not found.")
    return {"success": True, "request": updated}


@router.get("/full-final")
async def full_final(user: dict = AdminUser):
    return {"settlements": list(store.fullFinalSettlements.values())}


@router.get("/audit-logs")
async def audit_logs(user: dict = AdminUser):
    return {"logs": store.auditLogs[:200]}


# ------------------------------------------------------------------ assets
@router.get("/assets")
async def assets(employeeId: str = "", user: dict = CurrentUser):
    if user["role"] != "ADMIN":
        employeeId = user.get("employeeId") or "__none__"
    result = modules.get_assets(user, employeeId)
    return {"assets": result["assets"], "canManage": user["role"] == "ADMIN"}


@router.post("/assets")
async def allocate_asset(body: dict = Depends(json_body), user: dict = AdminUser):
    emp_id, asset_type = s(body.get("employeeId")), s(body.get("type")).upper()
    category, name, tag = s(body.get("category")).upper(), s(body.get("name")).strip(), s(body.get("assetTag")).strip()
    if emp_id not in store.employees:
        raise ApiError(400, "Select a valid employee.")
    if asset_type not in ASSET_TYPES:
        raise ApiError(400, "Invalid asset type selected.")
    if not name:
        raise ApiError(400, "Asset name / model is required.")
    if not tag:
        raise ApiError(400, "Asset tag / ID is required.")
    if any((a.get("assetTag") or "").lower() == tag.lower() and a.get("status") == "ALLOCATED" for a in store.assets.values()):
        raise ApiError(409, f"Asset tag {tag} is already allocated to another employee.")
    issued = s(body.get("issuedDate"))
    asset = modules.allocate_asset({
        "employeeId": emp_id, "type": asset_type, "category": category or None, "name": name, "assetTag": tag,
        "serialNumber": s(body["serialNumber"]).strip() if body.get("serialNumber") else None,
        "issuedDate": issued if re.match(r"^\d{4}-\d{2}-\d{2}$", issued) else today_utc(),
        "notes": s(body["notes"]).strip() if body.get("notes") else None,
        "allocatedBy": f"{user.get('firstName', '')} {user.get('lastName', '')}".strip(),
    })
    core.log_audit(user, "ASSET_ALLOCATED", "ASSETS", "Asset", asset["_id"],
                   {"type": asset_type, "name": name, "assetTag": tag, "employee": asset.get("employeeName")})
    return JSONResponse({"success": True, "asset": asset}, status_code=201)


@router.put("/assets/{asset_id}/return")
async def return_asset(asset_id: str, user: dict = AdminUser):
    asset = modules.return_asset(asset_id)
    if not asset:
        raise ApiError(404, "Asset not found.")
    core.log_audit(user, "ASSET_RETURNED", "ASSETS", "Asset", asset["_id"],
                   {"type": asset.get("type"), "assetTag": asset.get("assetTag"), "employee": asset.get("employeeName")})
    return {"success": True, "asset": asset}


# ------------------------------------------------------------------ letter templates
@router.get("/letter-templates")
async def letter_templates(user: dict = CurrentUser):
    return {"templates": modules.get_letter_templates(user.get("organizationId"))}


@router.post("/letter-templates")
async def create_letter_template(body: dict = Depends(json_body), user: dict = AdminUser):
    if not body.get("title") or not body.get("content"):
        raise ApiError(400, "Title and content are required.")
    tmpl = modules.create_letter_template({
        "organizationId": user.get("organizationId"), "title": body["title"], "category": body.get("category") or "OTHER",
        "subject": body.get("subject") or body["title"], "content": body["content"],
    })
    return JSONResponse({"success": True, "template": tmpl}, status_code=201)


@router.put("/letter-templates/{tmpl_id}")
async def update_letter_template(tmpl_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    updated = modules.update_letter_template(tmpl_id, body)
    if not updated:
        raise ApiError(404, "Template not found.")
    return {"success": True, "template": updated}


@router.delete("/letter-templates/{tmpl_id}")
async def delete_letter_template(tmpl_id: str, user: dict = AdminUser):
    if store.letterTemplates.pop(tmpl_id, None) is None:
        raise ApiError(404, "Template not found.")
    return {"success": True}


@router.post("/letter-templates/{tmpl_id}/preview")
async def preview_letter_template(tmpl_id: str, body: dict = Depends(json_body), user: dict = CurrentUser):
    employee_id = body.get("employeeId") if user["role"] == "ADMIN" else user.get("employeeId")
    preview = modules.preview_letter_template(tmpl_id, employee_id, user.get("organizationId"))
    if not preview:
        raise ApiError(404, "Template not found.")
    return {"success": True, **preview}


# ------------------------------------------------------------------ notifications
def _mine(n: dict, user: dict) -> bool:
    return n.get("recipientUserId") in (user["_id"], "ALL")


@router.get("/notifications")
async def notifications(user: dict = CurrentUser):
    return {"notifications": [n for n in store.notifications if _mine(n, user)]}


@router.post("/notifications/mark-all-read")
async def mark_all_read(user: dict = CurrentUser):
    for n in store.notifications:
        if _mine(n, user):
            n["isRead"] = True
    return {"success": True}


@router.post("/notifications/{notif_id}/read")
async def mark_read(notif_id: str, user: dict = CurrentUser):
    notif = next((n for n in store.notifications if n.get("_id") == notif_id and _mine(n, user)), None)
    if notif:
        notif["isRead"] = True
    return {"success": True}


# ------------------------------------------------------------------ AI assistant (Gemini)
def _generate(api_key: str, prompt: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return response.text or ""


@router.post("/ai/chat")
async def ai_chat(body: dict = Depends(json_body), user: dict = CurrentUser):
    prompt = s(body.get("prompt") or body.get("message")).strip()
    if not prompt:
        raise ApiError(400, "Prompt is required.")
    if not settings.GEMINI_API_KEY:
        raise ApiError(500, "GEMINI_API_KEY is not configured on the server.")
    context = "\n".join(
        f"Title: {p.get('title')}\nCategory: {p.get('category')}\nSummary: {p.get('summary')}\nContent/Details: {p.get('summary') or p.get('title')}\n---"
        for p in store.policies.values()
    )
    full_prompt = f"""You are the VetanAI HR Assistant for Indmark Group, running on VetanAI HRMS.
Here is the complete list of official company policies currently registered in the organization:
{context or 'No company policies uploaded yet.'}

Employee Query: "{prompt}"

Instructions:
1. Answer the employee's query accurately using the company policies provided above.
2. Carefully evaluate whether the policies cover this query. If there are NO company policies regarding this specific query, you MUST start your response with the exact token "[NO_POLICY_FOUND]" and explain that while no specific policy was found, an automated HR Support Ticket has been logged for HR review.
3. Be professional, helpful, and concise."""
    try:
        raw = await asyncio.to_thread(_generate, settings.GEMINI_API_KEY, full_prompt)
    except Exception as exc:  # noqa: BLE001
        print(f"AI chat error: {exc!r}")
        raise ApiError(500, "AI request failed.", details=str(exc))

    reply, ticket_number = raw, None
    if "[NO_POLICY_FOUND]" in raw:
        reply = raw.replace("[NO_POLICY_FOUND]", "", 1).strip()
        emp = store.employees.get(user.get("employeeId") or "") or {}
        ticket = modules.create_hr_request({
            "employeeId": user.get("employeeId") or "emp_system", "employeeName": f"{user.get('firstName')} {user.get('lastName')}",
            "employeeCode": emp.get("employeeCode") or "RHA-EMP", "department": emp.get("department") or "General",
            "subject": f"Policy Query Ticket: {prompt[:45]}...",
            "description": f'Automated ticket generated because no existing company policy matched the employee inquiry: "{prompt}".',
            "category": "GENERAL", "priority": "MEDIUM",
        })
        ticket_number = ticket["ticketNumber"]
        reply += f"\n\n📌 [Automated HR Desk Ticket Created: {ticket_number}]"
        for hr in [u for u in store.users.values() if u.get("role") == "ADMIN"]:
            store.notifications.insert(0, {
                "_id": f"notif_{now_ms()}_{rand_id(5)}", "recipientUserId": hr["_id"],
                "title": f"New Policy Inquiry Ticket ({ticket_number})",
                "message": f'Employee {user.get("firstName")} {user.get("lastName")} asked: "{prompt}". No matching policy was found, so ticket {ticket_number} was automatically created in the HR Service Desk.',
                "type": "POLICY", "isRead": False, "createdAt": now_iso(),
            })
    out = {"reply": reply, "ticketCreated": ticket_number is not None}
    if ticket_number:
        out["ticketNumber"] = ticket_number
    return out
