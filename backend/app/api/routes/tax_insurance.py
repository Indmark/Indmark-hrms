from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import json_body
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import today_utc
from app.db.store import store
from app.repositories import modules

router = APIRouter(tags=["tax & insurance"])


# ------------------------------------------------------------------ tax declaration
@router.get("/tax/declaration")
async def get_declaration(employeeId: str = "", user: dict = CurrentUser):
    target = employeeId if user["role"] == "ADMIN" and employeeId else (user.get("employeeId") or "emp_admin_01")
    return {"declaration": store.taxDeclarations.get(target)}


@router.post("/tax/declaration")
async def save_declaration(body: dict = Depends(json_body), user: dict = CurrentUser):
    return {"success": True, "declaration": modules.save_tax_declaration(user.get("employeeId") or "emp_admin_01", body)}


# ------------------------------------------------------------------ Form 24Q (holds every employee's PAN and salary: HR only)
@router.get("/tax/form24q")
async def form24q(user: dict = AdminUser):
    return {"success": True, "data": store.form24QData}


@router.put("/tax/form24q/status")
async def form24q_status(body: dict = Depends(json_body), user: dict = AdminUser):
    status = body.get("status")
    if status not in ("Draft", "Filed", "Acknowledged"):
        raise ApiError(400, "Invalid status. Must be Draft, Filed, or Acknowledged.")
    return {"success": True, "form24q": modules.update_form24q_status(status, body.get("acknowledgementNumber"))}


@router.put("/tax/form24q/summary")
async def form24q_summary(body: dict = Depends(json_body), user: dict = AdminUser):
    return {"success": True, "form24q": modules.update_form24q_summary(body)}


@router.post("/tax/form24q/validate")
async def form24q_validate(user: dict = AdminUser):
    return {"success": True, "validation": modules.validate_form24q()}


@router.get("/tax/form24q/q1")
async def form24q_q1(user: dict = AdminUser):
    return {"success": True, "data": store.form24QDataQ1}


@router.get("/tax/cross-quarter-analysis")
async def cross_quarter(user: dict = AdminUser):
    return {"success": True, "analysis": modules.cross_quarter_analysis()}


@router.get("/tax/employee/{pan}/history")
async def pan_history(pan: str, user: dict = AdminUser):
    return {"success": True, "history": modules.employee_full_year_history(pan)}


@router.get("/tax/employee/{pan}/projection")
async def pan_projection(pan: str, user: dict = AdminUser):
    return {"success": True, "projection": modules.employee_projection(pan)}


# ------------------------------------------------------------------ insurance
def _own_or_admin(user: dict, requested: str) -> str:
    if user["role"] == "ADMIN" and requested:
        return requested
    return user.get("employeeId") or "emp_emp_01"


@router.get("/insurance/policy")
async def insurance_policy(user: dict = CurrentUser):
    return {"policy": store.insurancePolicy}


@router.get("/insurance/enrollment")
async def insurance_enrollment(employeeId: str = "", user: dict = CurrentUser):
    return {"enrollment": store.insuranceEnrollments.get(_own_or_admin(user, employeeId))}


@router.post("/insurance/enroll")
async def insurance_enroll(body: dict = Depends(json_body), user: dict = CurrentUser):
    target = _own_or_admin(user, body.get("employeeId") or "")
    enrollment = modules.update_insurance_enrollment(target, {k: body.get(k) for k in ("sumInsured", "dependents", "status")})
    return {"success": True, "enrollment": enrollment}


@router.get("/insurance/claims")
async def insurance_claims(status: str = "", employeeId: str = "", user: dict = CurrentUser):
    return {"claims": modules.get_insurance_claims(user, status, employeeId)}


@router.post("/insurance/claims")
async def submit_claim(body: dict = Depends(json_body), user: dict = CurrentUser):
    if not body.get("patientName") or not body.get("hospitalName") or not body.get("amountRequested"):
        raise ApiError(400, "Missing required insurance claim fields.")
    try:
        amount = float(body["amountRequested"])
    except (TypeError, ValueError):
        raise ApiError(400, "Amount requested must be a number.")
    claim = modules.submit_insurance_claim(user.get("employeeId") or "emp_emp_01", {
        "patientName": body["patientName"], "relation": body.get("relation"), "hospitalName": body["hospitalName"],
        "admissionDate": body.get("admissionDate") or today_utc(), "dischargeDate": body.get("dischargeDate"),
        "claimType": body.get("claimType") or "REIMBURSEMENT", "amountRequested": int(amount) if amount.is_integer() else amount,
        "diagnosis": body.get("diagnosis") or "General Medical Treatment", "documents": body.get("documents") or [],
    })
    return JSONResponse({"success": True, "claim": claim}, status_code=201)


@router.put("/insurance/claims/{claim_id}/status")
async def claim_status(claim_id: str, body: dict = Depends(json_body), user: dict = CurrentUser):
    if user["role"] != "ADMIN":
        raise ApiError(403, "Unauthorized to review insurance claims.")
    updated = modules.update_insurance_claim_status(claim_id, body.get("status"), body.get("tpaRemarks"), body.get("amountApproved"))
    if not updated:
        raise ApiError(404, "Insurance claim not found.")
    return {"success": True, "claim": updated}
