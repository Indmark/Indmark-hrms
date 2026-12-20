from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.api.deps import json_body
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import full_name, js_round
from app.db.store import store
from app.repositories import modules
from app.services.daily_wage import compute_wages
from app.services.payslip import COMPONENTS, component_percentages, split_monthly_gross
from app.services.payslip_pdf import PayslipPdfData, build_payslip_pdf, ddmmyyyy, month_label
from app.services.salary_structure import compute_salary_structure

router = APIRouter(prefix="/payroll", tags=["payroll"])


def _inr(n: float) -> str:
    """toLocaleString('en-IN') for whole or 2-decimal amounts."""
    whole, _, frac = f"{n:.2f}".partition(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join([head] + groups if head else groups) + "," + tail
    out = whole if frac == "00" else f"{whole}.{frac.rstrip('0')}"
    return f"-{out}" if neg else out


@router.get("/payslips")
async def payslips(month: str = "", employeeId: str = "", user: dict = CurrentUser):
    slips = modules.get_payslips(user, month, employeeId)
    total = lambda key: sum(p.get(key) or 0 for p in slips)  # noqa: E731
    return {"payslips": slips, "summary": {
        "totalSlips": len(slips), "totalDisbursed": total("grossSalary"),
        "totalDeductions": total("totalDeductions"), "netPayout": total("netSalary"),
    }}


@router.post("/run")
async def run_payroll(body: dict = Depends(json_body), user: dict = AdminUser):
    month, month_name = body.get("month"), body.get("monthName")
    if not month or not month_name:
        raise ApiError(400, "Month (YYYY-MM) and monthName are required.")
    generated = modules.run_monthly_payroll(month, month_name, f"{user.get('firstName')} {user.get('lastName')}")
    return {"success": True, "message": f"Payroll run completed for {month_name}. Generated {len(generated)} payslips.", "generatedCount": len(generated)}


@router.post("/payslips/{slip_id}/adjust")
async def adjust(slip_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    adj_type, label, reason = body.get("type"), body.get("label"), body.get("reason")
    if adj_type not in ("ADDITION", "DEDUCTION"):
        raise ApiError(400, "Type must be ADDITION or DEDUCTION.")
    try:
        amount = float(body.get("amount"))
    except (TypeError, ValueError):
        amount = 0
    if not amount or amount <= 0 or amount != amount:
        raise ApiError(400, "Adjustment amount must be a positive number greater than 0.")
    if not isinstance(label, str) or not label.strip():
        raise ApiError(400, "Adjustment label/name is required.")
    slip = modules.adjust_payslip(slip_id, adj_type, label.strip(), amount, reason.strip() if isinstance(reason, str) else None,
                                  f"{user['role']} ({user.get('firstName')} {user.get('lastName')})")
    if not slip:
        raise ApiError(404, "Payslip not found.")
    word = "Addition" if adj_type == "ADDITION" else "Deduction"
    return {"success": True, "message": f"{word} of ₹{_inr(amount)} applied to {slip.get('employeeName')}'s payslip.", "payslip": slip}


@router.delete("/payslips/{slip_id}/adjustments/{adj_id}")
async def delete_adjustment(slip_id: str, adj_id: str, user: dict = AdminUser):
    slip = modules.delete_payslip_adjustment(slip_id, adj_id)
    if not slip:
        raise ApiError(404, "Payslip not found.")
    return {"success": True, "message": "Adjustment removed from payslip.", "payslip": slip}


def _company_for(emp: dict) -> tuple:
    loc = next((l for l in store.locations.values() if l.get("name") == emp.get("location")), None)
    if not loc:
        loc = next((l for l in store.locations.values() if l.get("isHeadquarters")), {}) or {}
    company = loc.get("companyName") or "Indmark Formtech Pvt Ltd"
    address = ", ".join(x for x in (loc.get("street"), f"{loc.get('city', '')} {loc.get('zipCode', '')}".strip()) if x)
    return company, address


def _salutation(emp: dict) -> str:
    gender = (emp.get("gender") or "").lower()
    return "Ms. " if gender.startswith("f") else "Mr. " if gender.startswith("m") else ""


@router.get("/payslips/{slip_id}/pdf")
async def payslip_pdf(slip_id: str, user: dict = CurrentUser):
    slip = store.payslips.get(slip_id)
    if not slip or (user["role"] != "ADMIN" and slip.get("employeeId") != user.get("employeeId")):
        raise ApiError(404, "Payslip not found.")
    emp = store.employees.get(slip.get("employeeId") or "") or {}
    company, address = _company_for(emp)

    if slip.get("slipFormat") == "INDMARK":
        monthly = slip["monthlyValues"]
        earned = {"basic": slip.get("basicSalary", 0), "da": slip.get("da", 0), "hra": slip.get("hra", 0), "others": slip.get("otherAllowances", 0)}
        deductions = {k: slip.get(src, 0) for k, src in (("pf", "providentFund"), ("insurance", "insurance"), ("professionalTax", "professionalTax"), ("mlwf", "mlwf"))}
        working, paid, lop = slip.get("workingDays", 26), slip.get("paidDays", 26), slip.get("lopDays", 0)
    else:  # slips made before the Indmark format: show their figures in the same layout
        base = slip.get("basicSalary", 0)
        hra = slip.get("hra", 0)
        others = (slip.get("grossSalary", 0) - (slip.get("adHocEarnings") or 0)) - base - hra
        earned = {"basic": base, "da": 0, "hra": hra, "others": others}
        monthly = dict(earned)
        deductions = {"pf": slip.get("providentFund", 0), "insurance": 0, "professionalTax": slip.get("professionalTax", 0), "mlwf": 0}
        working = (slip.get("workedDays") or 0) + (slip.get("lopDays") or 0)
        paid, lop = slip.get("workedDays") or 0, slip.get("lopDays") or 0
    adjustments = slip.get("adjustments") or []
    extra_earn = [(a["label"], a["amount"]) for a in adjustments if a.get("type") == "ADDITION"]
    extra_ded = [(a["label"], a["amount"]) for a in adjustments if a.get("type") == "DEDUCTION"]
    if slip.get("tds"):
        extra_ded.insert(0, ("TDS", slip["tds"]))
    if slip.get("otherDeductions"):
        extra_ded.insert(0, ("Other Deductions", slip["otherDeductions"]))

    statutory = emp.get("statutory") or {}
    pdf = build_payslip_pdf(PayslipPdfData(
        company_name=company, company_address=address, month_label=month_label(slip["month"]),
        employee_code=slip.get("employeeCode") or "", employee_name=_salutation(emp) + " ".join(
            x for x in (emp.get("firstName"), emp.get("middleName"), emp.get("lastName")) if x) if emp else slip.get("employeeName", ""),
        department=slip.get("department") or "", joining_date=ddmmyyyy(emp.get("joiningDate") or slip.get("joiningDate")),
        designation=slip.get("designation") or "", pf_uan=slip.get("pfUan") or statutory.get("uanNumber") or "",
        esi_number=slip.get("esiNumber") or statutory.get("esiNumber") or "", working_days=working, paid_days=paid, lop_days=lop,
        monthly=monthly, earned=earned, deductions=deductions, total_deductions=slip.get("totalDeductions", 0),
        net_salary=slip.get("netSalary", 0), extra_earnings=extra_earn, extra_deductions=extra_ded,
    ))
    filename = f"Salary Slip {month_label(slip['month']).replace(' -', ' ')} - {slip.get('employeeCode')}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/salary-structure")
async def salary_structure(employeeId: str = "", user: dict = CurrentUser):
    can_see_all = user["role"] == "ADMIN"
    target = employeeId if can_see_all and employeeId else user.get("employeeId")
    emp = store.employees.get(target or "")
    if not emp:
        raise ApiError(404, "No employee record found for salary structure.")
    annual = emp.get("annualSalary") or 0
    out = {
        "employee": {"_id": emp["_id"], "name": full_name(emp), "employeeCode": emp.get("employeeCode"),
                     "designation": emp.get("designation"), "department": emp.get("department")},
        "annualCtc": annual,
        "structure": compute_salary_structure(annual),
        # Monthly salary-slip split (Indmark slip format): share of the monthly gross.
        "payslipComponents": [{**c, "monthly": split_monthly_gross(float(js_round(annual / 12)))[c["key"]]} for c in component_percentages()],
        "canEditCtc": can_see_all,
    }
    if can_see_all:
        out["employees"] = [{"_id": e["_id"], "name": full_name(e), "employeeCode": e.get("employeeCode"), "annualCtc": e.get("annualSalary") or 0}
                            for e in store.employees.values()]
    return out


@router.get("/payslip-components")
async def payslip_components(user: dict = CurrentUser):
    return {"components": component_percentages()}


# ------------------------------------------------------------------ daily-rated workers
@router.get("/wage-register")
async def wage_register(month: str = "", employeeId: str = "", user: dict = CurrentUser):
    registers = list(store.wageRegisters.values())
    if user["role"] != "ADMIN":
        registers = [r for r in registers if r.get("employeeId") == user.get("employeeId")]
    elif employeeId:
        registers = [r for r in registers if r.get("employeeId") == employeeId]
    if month:
        registers = [r for r in registers if r.get("month") == month]
    out = [{**r, "totals": compute_wages(r)} for r in sorted(registers, key=lambda r: (r.get("month") or "", r.get("employeeCode") or ""))]
    months = sorted({r.get("month") for r in store.wageRegisters.values() if r.get("month")}, reverse=True)
    return {"registers": out, "months": months}
