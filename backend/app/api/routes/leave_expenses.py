from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import actor_label, json_body
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import full_name
from app.db.store import store
from app.repositories import modules

router = APIRouter(tags=["leave & expenses"])


def _linked_employee(user: dict) -> dict:
    emp = store.employees.get(user.get("employeeId") or "")
    if not emp:
        raise ApiError(400, "No employee record linked to current user.")
    return emp


# ------------------------------------------------------------------ leave
@router.get("/leave/balance")
async def leave_balance(employeeId: str = "", user: dict = CurrentUser):
    target = employeeId if user["role"] == "ADMIN" and employeeId else (user.get("employeeId") or "emp_admin_01")
    return {"balance": modules.get_leave_balance(target)}


@router.get("/leave/requests")
async def leave_requests(status: str = "", employeeId: str = "", user: dict = CurrentUser):
    requests = modules.get_leave_requests(user, status, employeeId)
    balance = modules.get_leave_balance(user["employeeId"]) if user.get("employeeId") else None
    return {"requests": requests, "balance": balance}


@router.post("/leave/apply")
async def apply_leave(body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = _linked_employee(user)
    leave_type, start, end, reason = body.get("leaveType"), body.get("startDate"), body.get("endDate"), body.get("reason")
    if not leave_type or not start or not end or not reason:
        raise ApiError(400, "leaveType, startDate, endDate, and reason are required.")
    try:
        days = abs((date.fromisoformat(str(end)[:10]) - date.fromisoformat(str(start)[:10])).days) + 1
    except ValueError:
        raise ApiError(400, "startDate and endDate must be dates (YYYY-MM-DD).")
    if body.get("isHalfDay"):
        days = 0.5
    data = {
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "leaveType": leave_type, "startDate": start, "endDate": end,
        "daysCount": days, "isHalfDay": bool(body.get("isHalfDay")), "halfDaySession": body.get("halfDaySession"),
        "reason": reason, "documentUrl": body.get("documentUrl"),
    }
    leave = modules.create_leave_request({k: v for k, v in data.items() if v is not None})
    if user["role"] == "ADMIN":
        modules.update_leave_status(leave["_id"], "APPROVED", f"{user.get('firstName')} {user.get('lastName')} ({user['role']} Auto-approved)")
    return JSONResponse({"success": True, "leave": leave}, status_code=201)


@router.put("/leave/{leave_id}/status")
async def leave_status(leave_id: str, body: dict = Depends(json_body), user: dict = CurrentUser):
    status = body.get("status")
    if status not in ("APPROVED", "REJECTED", "CANCELLED"):
        raise ApiError(400, "Invalid status.")
    leave = store.leaveRequests.get(leave_id)
    if not leave:
        raise ApiError(404, "Leave request not found.")
    is_admin = user["role"] == "ADMIN"
    is_owner = leave.get("employeeId") == user.get("employeeId")
    # Only HR approves or rejects; the employee may cancel their own request.
    if status in ("APPROVED", "REJECTED") and not is_admin:
        raise ApiError(403, "Only HR can approve or reject leave requests.")
    if status == "CANCELLED" and not (is_admin or is_owner):
        raise ApiError(403, "You can only cancel your own leave requests.")
    if leave.get("status") == status:
        return {"success": True, "leave": leave}
    if status == "APPROVED" and leave.get("status") != "PENDING":
        raise ApiError(400, f"Only pending requests can be approved (this one is {leave.get('status')}).")
    updated = modules.update_leave_status(leave_id, status, actor_label(user), body.get("rejectionReason"))
    return {"success": True, "leave": updated}


# ------------------------------------------------------------------ expenses
@router.get("/expenses")
async def expenses(status: str = "", category: str = "", employeeId: str = "", user: dict = CurrentUser):
    return {"claims": modules.get_expenses(user, status, category, employeeId)}


@router.post("/expenses")
async def create_expense(body: dict = Depends(json_body), user: dict = CurrentUser):
    emp = _linked_employee(user)
    title, category, amount = body.get("title"), body.get("category"), body.get("amount")
    if not title or not category or not amount or not body.get("expenseDate") or not body.get("description"):
        raise ApiError(400, "Missing required expense fields.")
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        raise ApiError(400, "Amount must be a number.")
    data = {
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "title": title, "category": category,
        "amount": int(amount) if amount.is_integer() else amount, "currency": body.get("currency") or "INR",
        "expenseDate": body["expenseDate"], "description": body["description"], "receiptName": body.get("receiptName"),
    }
    claim = modules.create_expense({k: v for k, v in data.items() if v is not None})
    return JSONResponse({"success": True, "claim": claim}, status_code=201)


@router.put("/expenses/{exp_id}/status")
async def expense_status(exp_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    updated = modules.update_expense_status(exp_id, body.get("status"), actor_label(user), body.get("rejectionReason"), body.get("paymentReference"))
    if not updated:
        raise ApiError(404, "Expense claim not found.")
    return {"success": True, "claim": updated}
