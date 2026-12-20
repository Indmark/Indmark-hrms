"""Leave, expenses, payroll, tax, policies, POSH, recruitment, assets, letters, Form 24Q and insurance
(formerly server/hrmsModulesStore.ts)."""
import calendar
from typing import List, Optional

from app.core.utils import full_name, js_round, now_iso, now_ms, parse_ts, r2, rand_id, rand_int, today_utc
from app.db.store import store
from app.services.payslip import INSURANCE_MONTHLY, WEEKDAYS, compute_payslip, working_days_in_month


# ------------------------------------------------------------------ leave
def get_leave_balance(employee_id: str) -> dict:
    if employee_id not in store.leaveBalances:
        store.leaveBalances[employee_id] = {
            "casual": {"total": 12, "used": 0, "remaining": 12},
            "sick": {"total": 10, "used": 0, "remaining": 10},
            "earned": {"total": 15, "used": 0, "remaining": 15},
            "maternity": {"total": 180, "used": 0, "remaining": 180},
            "paternity": {"total": 15, "used": 0, "remaining": 15},
            "unpaid": {"used": 0},
        }
    return store.leaveBalances[employee_id]


def get_leave_requests(user: dict, status: str = "", employee_id: str = "") -> List[dict]:
    items = list(store.leaveRequests.values())
    if user["role"] == "EMPLOYEE":
        items = [r for r in items if r.get("employeeId") == user.get("employeeId")]
    if status and status != "ALL":
        items = [r for r in items if r.get("status") == status]
    if employee_id:
        items = [r for r in items if r.get("employeeId") == employee_id]
    return sorted(items, key=lambda r: parse_ts(r.get("appliedAt")), reverse=True)


def create_leave_request(data: dict) -> dict:
    leave_id = f"leave_{now_ms()}"
    leave = {**data, "_id": leave_id, "status": "PENDING", "appliedAt": now_iso()}
    store.leaveRequests[leave_id] = leave
    return leave


def update_leave_status(leave_id: str, status: str, reviewer: str, rejection_reason: Optional[str] = None) -> Optional[dict]:
    leave = store.leaveRequests.get(leave_id)
    if not leave:
        return None
    leave.update({"status": status, "reviewedBy": reviewer, "reviewedAt": now_iso()})
    if rejection_reason:
        leave["rejectionReason"] = rejection_reason
    if status == "APPROVED":
        bal = get_leave_balance(leave["employeeId"])
        days = leave.get("daysCount") or 0
        kind = {"CASUAL": "casual", "SICK": "sick", "EARNED": "earned"}.get(leave.get("leaveType"))
        if kind:
            bal[kind]["used"] += days
            bal[kind]["remaining"] = max(0, bal[kind]["total"] - bal[kind]["used"])
        elif leave.get("leaveType") == "UNPAID":
            bal["unpaid"]["used"] += days
    return leave


# ------------------------------------------------------------------ expenses
def get_expenses(user: dict, status: str = "", category: str = "", employee_id: str = "") -> List[dict]:
    items = list(store.expenseClaims.values())
    if user["role"] == "EMPLOYEE":
        items = [e for e in items if e.get("employeeId") == user.get("employeeId")]
    if status and status != "ALL":
        items = [e for e in items if e.get("status") == status]
    if category and category != "ALL":
        items = [e for e in items if e.get("category") == category]
    if employee_id:
        items = [e for e in items if e.get("employeeId") == employee_id]
    return sorted(items, key=lambda e: parse_ts(e.get("submittedAt")), reverse=True)


def create_expense(data: dict) -> dict:
    exp_id = f"exp_{now_ms()}"
    exp = {**data, "_id": exp_id, "status": "SUBMITTED", "submittedAt": now_iso()}
    store.expenseClaims[exp_id] = exp
    return exp


def update_expense_status(exp_id: str, status: str, reviewer: str, rejection_reason: Optional[str] = None, payment_reference: Optional[str] = None) -> Optional[dict]:
    exp = store.expenseClaims.get(exp_id)
    if not exp:
        return None
    exp.update({"status": status, "reviewedBy": reviewer, "reviewedAt": now_iso()})
    if rejection_reason:
        exp["rejectionReason"] = rejection_reason
    if status == "REIMBURSED":
        exp["reimbursedAt"] = now_iso()
        exp["paymentReference"] = payment_reference or f"ACH-ZEN-EXP-{10000 + rand_int(90000)}"
    return exp


# ------------------------------------------------------------------ payroll
def get_payslips(user: dict, month: str = "", employee_id: str = "") -> List[dict]:
    items = list(store.payslips.values())
    if user["role"] == "EMPLOYEE":
        items = [p for p in items if p.get("employeeId") == user.get("employeeId")]
    if month:
        items = [p for p in items if p.get("month") == month]
    if employee_id and user["role"] == "ADMIN":
        items = [p for p in items if p.get("employeeId") == employee_id]
    return sorted(items, key=lambda p: p.get("month") or "", reverse=True)


def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def recalculate_payslip_totals(slip: dict) -> None:
    adjustments = slip.get("adjustments") or []
    additions = r2(sum(_n(a.get("amount")) for a in adjustments if a.get("type") == "ADDITION"))
    deductions = r2(sum(_n(a.get("amount")) for a in adjustments if a.get("type") == "DEDUCTION"))
    slip["adHocEarnings"] = additions
    slip["adHocDeductions"] = deductions
    base_earnings = r2(sum(_n(slip.get(k)) for k in (
        "basicSalary", "da", "hra", "otherAllowances", "specialAllowance", "conveyanceAllowance", "medicalAllowance",
        "performanceBonus", "educationAllowance", "lta",
    )))
    slip["grossSalary"] = r2(base_earnings + additions)
    base_deductions = r2(sum(_n(slip.get(k)) for k in ("providentFund", "insurance", "professionalTax", "mlwf", "tds", "otherDeductions")))
    slip["totalDeductions"] = r2(base_deductions + deductions)
    slip["netSalary"] = r2(max(0, slip["grossSalary"] - slip["totalDeductions"]))


def adjust_payslip(payslip_id: str, adj_type: str, label: str, amount, reason: Optional[str], added_by: str) -> Optional[dict]:
    slip = store.payslips.get(payslip_id)
    if not slip:
        return None
    slip.setdefault("adjustments", [])
    clean_amount = max(0, js_round(_n(amount) * 100) / 100)
    if clean_amount <= 0:
        return slip
    entry = {
        "id": f"adj_{now_ms()}_{rand_id(5)}",
        "type": adj_type,
        "label": (label or "").strip() or ("Ad-hoc Addition" if adj_type == "ADDITION" else "Ad-hoc Deduction"),
        "amount": clean_amount,
        "date": today_utc(),
        "addedBy": added_by,
    }
    if reason and reason.strip():
        entry["reason"] = reason.strip()
    slip["adjustments"].append(entry)
    recalculate_payslip_totals(slip)
    return slip


def delete_payslip_adjustment(payslip_id: str, adjustment_id: str) -> Optional[dict]:
    slip = store.payslips.get(payslip_id)
    if not slip:
        return None
    if not slip.get("adjustments"):
        return slip
    slip["adjustments"] = [a for a in slip["adjustments"] if a.get("id") != adjustment_id]
    recalculate_payslip_totals(slip)
    return slip


def lop_days_for_month(emp: dict, month_str: str, working_days: int, weekly_off: Optional[str]) -> float:
    """Unpaid days: working days before joining, days marked absent and approved unpaid leave."""
    year, mon = (int(x) for x in month_str.split("-")[:2])
    off_index = WEEKDAYS.index(weekly_off) if weekly_off in WEEKDAYS else None
    lop = 0.0
    joined = emp.get("joiningDate") or ""
    if joined[:7] == month_str:
        for day in range(1, int(joined[8:10] or 1)):
            if off_index is None or calendar.weekday(year, mon, day) != off_index:
                lop += 1
    absent_dates = {
        r.get("date") for r in store.attendanceRecords.values()
        if r.get("employeeId") == emp["_id"] and (r.get("date") or "").startswith(month_str) and r.get("status") == "ABSENT"
    }
    lop += len(absent_dates)
    lop += sum(
        _n(l.get("daysCount")) for l in store.leaveRequests.values()
        if l.get("employeeId") == emp["_id"] and l.get("leaveType") == "UNPAID" and l.get("status") == "APPROVED"
        and (l.get("startDate") or "").startswith(month_str)
    )
    return min(float(working_days), lop)


def build_payslip(emp: dict, month_str: str, month_name: str, overrides: Optional[dict] = None) -> Optional[dict]:
    """One monthly salary slip in the Indmark format (services/payslip.py). None without a salary on file.

    annualSalary is the annual gross; the monthly gross is a twelfth of it."""
    annual = _n(emp.get("annualSalary"))
    if annual <= 0:
        print(f"[payroll] {emp.get('employeeCode')}: skipped - no annual salary on file.")
        return None
    weekly_off = emp.get("weeklyOff") or "Sunday"
    working_days = working_days_in_month(month_str, weekly_off)
    lop = lop_days_for_month(emp, month_str, working_days, weekly_off)
    enrollment = store.insuranceEnrollments.get(emp["_id"]) or {}
    insurance = _n(enrollment.get("monthlyPayrollDeduction")) if enrollment else INSURANCE_MONTHLY
    slip_calc = compute_payslip(float(js_round(annual / 12)), month_str, working_days - lop, working_days, insurance)
    earned, ded = slip_calc["earned"], slip_calc["deductions"]

    statutory = emp.get("statutory") or {}
    bank = emp.get("bankInfo") or {}
    account_masked = bank.get("accountNumberMasked") or (f"•••• •••• {bank['accountNumber'][-4:]}" if bank.get("accountNumber") else "")
    slip = {
        "_id": f"pay_{emp['_id']}_{month_str.replace('-', '_', 1)}",
        "slipFormat": "INDMARK",
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "designation": emp.get("designation"), "department": emp.get("department"),
        "joiningDate": emp.get("joiningDate"), "location": emp.get("location"),
        "panNumber": statutory.get("panNumber") or statutory.get("panMasked") or "",
        "pfUan": statutory.get("uanNumber") or statutory.get("uanMasked") or "",
        "esiNumber": statutory.get("esiNumber") or "",
        "bankName": bank.get("bankName") or "", "bankAccountNumber": account_masked,
        "month": month_str, "monthName": month_name, "payDate": today_utc(),
        "workingDays": working_days, "paidDays": slip_calc["paidDays"], "workedDays": slip_calc["paidDays"], "lopDays": slip_calc["lopDays"],
        "monthlyValues": slip_calc["monthly"], "monthlyGross": slip_calc["monthlyGross"], "annualCtc": annual,
        "basicSalary": earned["basic"], "da": earned["da"], "hra": earned["hra"], "otherAllowances": earned["others"],
        "specialAllowance": 0, "conveyanceAllowance": 0, "medicalAllowance": 0, "performanceBonus": 0,
        "grossSalary": slip_calc["grossEarned"],
        "providentFund": ded["pf"], "insurance": ded["insurance"], "professionalTax": ded["professionalTax"], "mlwf": ded["mlwf"],
        "tds": 0, "otherDeductions": 0,
        "totalDeductions": slip_calc["totalDeductions"], "netSalary": slip_calc["netSalary"], "status": "PAID",
        "paymentMode": "BANK_TRANSFER", "transactionId": f"TXN-IND-PAY-{month_str}-{emp.get('employeeCode')}",
    }
    slip.update(overrides or {})
    return slip


def run_monthly_payroll(month_str: str, month_name: str, processed_by: str) -> List[dict]:
    generated = []
    for emp in [e for e in store.employees.values() if e.get("status") in ("ACTIVE", "PROBATION")]:
        key = f"pay_{emp['_id']}_{month_str.replace('-', '_', 1)}"
        if key in store.payslips:
            continue
        slip = build_payslip(emp, month_str, month_name, {"_id": key, "payDate": today_utc()})
        if not slip:
            continue
        store.payslips[key] = slip
        generated.append(slip)
    return generated


# ------------------------------------------------------------------ tax declarations
def save_tax_declaration(employee_id: str, data: dict) -> dict:
    existing = store.taxDeclarations.get(employee_id)
    updated = {
        "_id": (existing or {}).get("_id") or f"tax_{employee_id}_{now_ms()}",
        "employeeId": employee_id,
        "financialYear": data.get("financialYear") or "2026-2027",
        "regime": data.get("regime") or "NEW",
        "section80C": data.get("section80C") or {"epf": 9360, "ppf": 0, "elss": 0, "lifeInsurance": 0, "taxSaverFD": 0, "total": 9360, "maxLimit": 150000},
        "section80D": data.get("section80D") or {"selfSpouseChildren": 0, "parents": 0, "total": 0},
        "hraExemption": data.get("hraExemption") or {"annualRentPaid": 0, "cityType": "METRO", "calculatedExemption": 0},
        "section80CCD_1B": data.get("section80CCD_1B") or 0,
        "homeLoanInterest80EE": data.get("homeLoanInterest80EE") or 0,
        "totalDeductionsDeclared": data.get("totalDeductionsDeclared") or 9360,
        "estimatedTaxPayable": data.get("estimatedTaxPayable") or 15000,
        "submittedAt": now_iso(),
        "status": "SUBMITTED",
    }
    store.taxDeclarations[employee_id] = updated
    return updated


# ------------------------------------------------------------------ policies
def acknowledge_policy(policy_id: str, employee_id: str, employee_name: str, signature: str, ip: str) -> dict:
    ack = {
        "_id": f"ack_{now_ms()}", "policyId": policy_id, "employeeId": employee_id, "employeeName": employee_name,
        "acknowledgedAt": now_iso(), "ipAddress": ip, "digitalSignature": signature,
    }
    store.policyAcknowledgements.append(ack)
    return ack


# ------------------------------------------------------------------ POSH
def create_posh_case(data: dict) -> dict:
    case_id = f"posh_case_{now_ms()}"
    case = {**data, "_id": case_id, "reportedDate": today_utc(), "stage": "PRELIMINARY_REVIEW", "status": "ACTIVE", "isConfidential": True}
    store.poshCases[case_id] = case
    return case


def update_posh_stage(case_id: str, stage: str, notes: Optional[str] = None, status: Optional[str] = None) -> Optional[dict]:
    case = store.poshCases.get(case_id)
    if not case:
        return None
    case["stage"] = stage
    if notes:
        case["actionTakenNotes"] = notes
    if status:
        case["status"] = status
    if status == "RESOLVED":
        case["resolutionDate"] = today_utc()
    return case


# ------------------------------------------------------------------ announcements, reviews
def get_announcements() -> List[dict]:
    return sorted(store.announcements.values(), key=lambda a: 1 if a.get("pinned") else 0, reverse=True)


def create_announcement(data: dict) -> dict:
    ann_id = f"ann_{now_ms()}"
    ann = {**data, "_id": ann_id, "publishedAt": now_iso()}
    store.announcements[ann_id] = ann
    return ann


def get_performance_reviews(user: dict, employee_id: str = "") -> List[dict]:
    items = list(store.performanceReviews.values())
    if user["role"] == "EMPLOYEE":
        return [r for r in items if r.get("employeeId") == user.get("employeeId")]
    if employee_id:
        return [r for r in items if r.get("employeeId") == employee_id]
    return items


# ------------------------------------------------------------------ HR service desk
def get_hr_requests(user: dict, status: str = "") -> List[dict]:
    items = list(store.hrRequests.values())
    if user["role"] == "EMPLOYEE":
        items = [r for r in items if r.get("employeeId") == user.get("employeeId")]
    if status and status != "ALL":
        items = [r for r in items if r.get("status") == status]
    return sorted(items, key=lambda r: parse_ts(r.get("createdAt")), reverse=True)


def create_hr_request(data: dict) -> dict:
    req_id = f"req_{now_ms()}"
    doc = {**data, "_id": req_id, "ticketNumber": f"HR-REQ-{1000 + rand_int(9000)}", "status": "OPEN", "createdAt": now_iso()}
    store.hrRequests[req_id] = doc
    return doc


def resolve_hr_request(req_id: str, remarks: str) -> Optional[dict]:
    item = store.hrRequests.get(req_id)
    if not item:
        return None
    item.update({"status": "RESOLVED", "resolvedAt": now_iso(), "resolutionRemarks": remarks})
    return item


# ------------------------------------------------------------------ requirements & recruitment
def get_requirements() -> List[dict]:
    return sorted(store.requirements.values(), key=lambda r: parse_ts(r.get("createdAt")), reverse=True)


def create_requirement(user: dict, data: dict) -> dict:
    req_id = f"req_{now_ms()}"
    emp = store.employees.get(user.get("employeeId") or "")
    doc = {
        "_id": req_id, "requestedById": user.get("employeeId") or "", "requestedByName": full_name(emp) if emp else user["email"],
        **{k: data.get(k) for k in (
            "title", "department", "positions", "employmentType", "experienceRequired", "skillsRequired", "priority",
            "expectedJoiningDate", "budgetRange", "location", "justification",
        )},
        "status": "SUBMITTED", "createdAt": now_iso(),
    }
    doc = {k: v for k, v in doc.items() if v is not None}
    store.requirements[req_id] = doc
    return doc


def review_requirement(req_id: str, decision: str, reviewer: str, note: Optional[str] = None) -> Optional[dict]:
    req = store.requirements.get(req_id)
    if not req:
        return None
    req.update({"status": decision, "reviewedBy": reviewer, "reviewedAt": now_iso()})
    if note is not None:
        req["reviewNote"] = note
    else:
        req.pop("reviewNote", None)
    job = None
    if decision == "APPROVED":
        job_id = f"job_{now_ms()}"
        job = {
            "_id": job_id, "title": req.get("title"), "department": req.get("department"),
            "location": req.get("location") or "Head Office", "type": req.get("employmentType"),
            "experienceRequired": req.get("experienceRequired"), "openingsCount": req.get("positions"),
            "description": req.get("justification"), "skillsRequired": req.get("skillsRequired"),
            "status": "OPEN", "postedDate": today_utc(),
        }
        store.jobOpenings[job_id] = job
        req["jobId"] = job_id
    result = {"requirement": req}
    if job:
        result["job"] = job
    return result


def set_candidate_interview(cand_id: str, data: dict) -> Optional[dict]:
    cand = store.jobCandidates.get(cand_id)
    if not cand:
        return None
    cand["stage"] = data.get("round") or "TECHNICAL_INTERVIEW"
    cand["interview"] = data
    return cand


def add_candidate_feedback(cand_id: str, feedback: dict) -> Optional[dict]:
    cand = store.jobCandidates.get(cand_id)
    if not cand:
        return None
    cand.setdefault("interviewFeedbacks", []).append(feedback)
    if feedback.get("recommendation") == "NEXT_ROUND":
        if feedback.get("round") == "TECHNICAL_INTERVIEW":
            cand["stage"] = "HR_INTERVIEW"
        elif feedback.get("round") == "HR_INTERVIEW":
            cand["stage"] = "OFFERED"
    elif feedback.get("recommendation") == "REJECT":
        cand["stage"] = "REJECTED"
    return cand


def set_candidate_offer(cand_id: str, data: dict) -> Optional[dict]:
    cand = store.jobCandidates.get(cand_id)
    if not cand:
        return None
    cand["stage"] = "OFFERED"
    cand["offer"] = {k: v for k, v in data.items() if v is not None}
    return cand


def get_referrals(user: dict) -> List[dict]:
    is_admin = user["role"] == "ADMIN"
    out = []
    for r in store.referrals.values():
        mine = r.get("referredById") == user.get("employeeId")
        can_view = is_admin or mine
        item = {**r, "isMine": mine, "canViewPrivate": can_view, "email": r.get("email") if can_view else "••••••••@••••.com",
                "hasResume": bool(r.get("storedFileName"))}
        item.pop("storedFileName", None)
        if not can_view:
            item.pop("phone", None)
            item.pop("notes", None)
        out.append(item)
    return sorted(out, key=lambda r: parse_ts(r.get("createdAt")), reverse=True)


def create_referral(user: dict, data: dict) -> dict:
    ref_id = f"ref_{now_ms()}"
    emp = store.employees.get(user.get("employeeId") or "")
    doc = {
        "_id": ref_id,
        **{k: data.get(k) for k in (
            "fullName", "email", "phone", "city", "experienceYears", "jobId", "jobTitle", "relationship", "notes",
            "resumeFileName", "storedFileName",
        )},
        "status": "SUBMITTED", "referredById": user.get("employeeId") or user["_id"],
        "referredByName": full_name(emp) if emp else user["email"], "referredByRole": user["role"], "createdAt": now_iso(),
    }
    doc = {k: v for k, v in doc.items() if v is not None}
    store.referrals[ref_id] = doc
    return doc


def convert_to_candidate(referral_id: str) -> Optional[dict]:
    ref = store.referrals.get(referral_id)
    if not ref:
        return None
    ref["status"] = "SHORTLISTED"
    target = ref.get("jobId")
    if not target or target not in store.jobOpenings:
        first = next(iter(store.jobOpenings.values()), None)
        target = first["_id"] if first else "job_eng_01"
    job = store.jobOpenings.get(target)
    cand_id = f"cand_ref_{now_ms()}"
    cand = {
        "_id": cand_id, "jobId": target, "jobTitle": (job or {}).get("title") or "Open Position", "fullName": ref.get("fullName"),
        "email": ref.get("email"), "phone": ref.get("phone") or "", "experienceYears": ref.get("experienceYears"),
        "currentCompany": "Referred Candidate", "stage": "SCREENING", "rating": 4,
        "notes": f"Referred by {ref.get('referredByName')} ({ref.get('relationship') or 'Referral'}). {ref.get('notes') or ''}",
        "appliedDate": today_utc(),
    }
    store.jobCandidates[cand_id] = cand
    return cand


# ------------------------------------------------------------------ assets
def get_assets(user: dict, employee_id: str = "") -> dict:
    items = list(store.assets.values())
    if employee_id:
        items = [a for a in items if a.get("employeeId") == employee_id]
    enriched = []
    for a in items:
        if not a.get("history"):
            history = [{
                "action": "ALLOCATED", "date": a.get("issuedDate") or "2026-01-01", "employeeName": a.get("employeeName"),
                "employeeCode": a.get("employeeCode"), "performedBy": a.get("allocatedBy") or "HR Admin",
                "notes": a.get("notes") or "Initial allocation",
            }]
            if a.get("status") == "RETURNED":
                history.append({
                    "action": "RETURNED", "date": a.get("returnedDate") or a.get("issuedDate") or "2026-01-01",
                    "employeeName": a.get("employeeName"), "employeeCode": a.get("employeeCode"),
                    "performedBy": "HR Admin", "notes": "Returned by employee",
                })
            enriched.append({**a, "history": history})
        else:
            enriched.append(a)
    enriched.sort(key=lambda a: parse_ts(a.get("issuedDate")), reverse=True)
    return {"assets": enriched, "canManage": user["role"] == "ADMIN"}


def allocate_asset(data: dict) -> dict:
    asset_id = f"ast_{now_ms()}"
    emp = store.employees.get(data.get("employeeId") or "")
    name = full_name(emp) if emp else "Employee"
    code = emp.get("employeeCode") if emp else "EMP"
    t = data.get("type")
    category = data.get("category") or (
        "VEHICLES" if t in ("CAR", "BIKE") else "SOFTWARE_LICENSES" if t in ("SOFTWARE_LICENSE", "SUBSCRIPTION")
        else "FURNITURE" if t in ("CHAIR", "DESK", "CABINET") else "ELECTRONICS"
    )
    doc = {
        "_id": asset_id, "employeeId": data.get("employeeId"), "employeeName": name, "employeeCode": code,
        "department": emp.get("department") if emp else "General", "designation": emp.get("designation") if emp else "Staff",
        "category": category, "type": t, "name": data.get("name"), "assetTag": data.get("assetTag"),
        "serialNumber": data.get("serialNumber"), "issuedDate": data.get("issuedDate"), "status": "ALLOCATED",
        "notes": data.get("notes"), "allocatedBy": data.get("allocatedBy"),
        "history": [{
            "action": "ALLOCATED", "date": data.get("issuedDate"), "employeeName": name, "employeeCode": code,
            "performedBy": data.get("allocatedBy") or "HR Admin", "notes": data.get("notes") or "Asset allocation",
        }],
    }
    doc = {k: v for k, v in doc.items() if v is not None}
    store.assets[asset_id] = doc
    return doc


def return_asset(asset_id: str) -> Optional[dict]:
    a = store.assets.get(asset_id)
    if not a:
        return None
    a["status"] = "RETURNED"
    ret = today_utc()
    a["returnedDate"] = ret
    a.setdefault("history", []).append({
        "action": "RETURNED", "date": ret, "employeeName": a.get("employeeName"), "employeeCode": a.get("employeeCode"),
        "performedBy": "HR Admin", "notes": "Asset marked as returned",
    })
    return a


# ------------------------------------------------------------------ letter templates
def get_letter_templates(org_id: str) -> List[dict]:
    return [t for t in store.letterTemplates.values() if t.get("organizationId") == org_id or not t.get("organizationId")]


def create_letter_template(data: dict) -> dict:
    tmpl_id = f"tmpl_{now_ms()}_{rand_id(4)}"
    now = now_iso()
    tmpl = {**data, "_id": tmpl_id, "createdAt": now, "updatedAt": now}
    store.letterTemplates[tmpl_id] = tmpl
    return tmpl


def update_letter_template(tmpl_id: str, data: dict) -> Optional[dict]:
    tmpl = store.letterTemplates.get(tmpl_id)
    if not tmpl:
        return None
    for key in ("title", "category", "subject", "content"):
        if data.get(key) is not None:
            tmpl[key] = data[key]
    tmpl["updatedAt"] = now_iso()
    return tmpl


def _en_number(n: float) -> str:
    """Number.prototype.toLocaleString() in an en-US runtime."""
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,.3f}".rstrip("0").rstrip(".")


def preview_letter_template(tmpl_id: str, employee_id: Optional[str] = None, org_id: Optional[str] = None) -> Optional[dict]:
    tmpl = store.letterTemplates.get(tmpl_id)
    if not tmpl:
        return None
    emp = store.employees.get(employee_id) if employee_id else next(iter(store.employees.values()), None)
    org = store.organizations.get(org_id) if org_id else next(iter(store.organizations.values()), None)
    address = (org or {}).get("address")
    tokens = {
        "{{employee_name}}": full_name(emp) if emp else "John Doe",
        "{{employee_code}}": emp.get("employeeCode") if emp else "EMP-001",
        "{{department}}": emp.get("department") if emp else "Engineering",
        "{{designation}}": emp.get("designation") if emp else "Software Engineer",
        "{{joining_date}}": emp.get("joiningDate") if emp else today_utc(),
        "{{company_name}}": org.get("name") if org else "Indmark Group",
        "{{company_address}}": f"{address['street']}, {address['city']}, {address['state']} {address['zipCode']}" if org and address else "Global HQ",
        "{{salary}}": f"₹{_en_number(emp.get('salary') or 1200000)}" if emp else "₹12,00,000",
    }
    content = tmpl.get("content") or ""
    for token, value in tokens.items():
        content = content.replace(token, str(value or ""))
    return {"title": tmpl.get("title"), "content": content}


# ------------------------------------------------------------------ Form 24Q (TDS)
def update_form24q_status(status: str, acknowledgement_number: Optional[str] = None) -> dict:
    summary = store.form24QData["filingSummary"]
    summary["status"] = status
    if acknowledgement_number is not None:
        summary["acknowledgementNumber"] = acknowledgement_number
    if status == "Filed" and not summary.get("filedDate"):
        summary["filedDate"] = today_utc()
    return store.form24QData


def update_form24q_summary(summary: dict) -> dict:
    store.form24QData["filingSummary"] = {**store.form24QData["filingSummary"], **summary}
    return store.form24QData


def validate_form24q() -> dict:
    data = store.form24QData
    total_tds = sum(e.get("tdsDeducted") or 0 for e in data["employees"])
    target = data["filingSummary"]["totalTaxDeposited"]
    discrepancy = abs(total_tds - target)
    valid = discrepancy == 0
    message = (
        f"Employee-level TDS deductions perfectly match total tax deposited in challans (₹{target})."
        if valid
        else f"Discrepancy detected: Employee total TDS (₹{total_tds}) differs from deposited tax (₹{target}) by ₹{discrepancy}."
    )
    return {
        "isValid": valid, "totalEmployeeTds": total_tds, "totalChallanDeposited": target,
        "totalDeductees": data["filingSummary"]["totalDeductees"], "challanCount": len(data["challans"]),
        "discrepancy": discrepancy, "messages": [message],
    }


def cross_quarter_analysis() -> dict:
    q4, q1 = store.form24QData["employees"], store.form24QDataQ1["employees"]
    q4_pans = {e["PAN"].upper().strip() for e in q4}
    q4_map = {e["PAN"].upper(): e for e in q4}
    anomalies = []
    for e in q1:
        pan = e["PAN"].upper()
        prev = q4_map.get(pan)
        if prev and (e["salaryPaid"] / 3 > prev["salaryPaid"] / 3 * 1.35 or e["tdsDeducted"] > prev["tdsDeducted"] * 1.5):
            anomalies.append({"pan": pan, "name": e["name"], "type": "TDS_SPIKE_OR_BONUS", "description": f"Significant increase in TDS/salary for {e['name']} in Q1."})
    return {
        "newEmployees": [e for e in q1 if e["PAN"].upper().strip() not in q4_pans],
        "anomalies": anomalies,
        "q4TotalTds": store.form24QData["filingSummary"]["totalTaxDeposited"],
        "q1TotalTds": store.form24QDataQ1["filingSummary"]["totalTaxDeposited"],
    }


def employee_full_year_history(pan: str) -> dict:
    clean = pan.upper().strip()
    q4 = next((e for e in store.form24QData["employees"] if e["PAN"].upper() == clean), None) or {}
    q1 = next((e for e in store.form24QDataQ1["employees"] if e["PAN"].upper() == clean), None) or {}
    return {
        "pan": clean,
        "name": q1.get("name") or q4.get("name") or "Unknown",
        "records": [
            {"quarter": "Q4 FY 2025-26", "salaryPaid": q4.get("salaryPaid", 0), "tdsDeducted": q4.get("tdsDeducted", 0)},
            {"quarter": "Q1 FY 2026-27", "salaryPaid": q1.get("salaryPaid", 0), "tdsDeducted": q1.get("tdsDeducted", 0)},
        ],
        "totalSalaryYtd": q4.get("salaryPaid", 0) + q1.get("salaryPaid", 0),
        "totalTdsYtd": q4.get("tdsDeducted", 0) + q1.get("tdsDeducted", 0),
    }


def employee_projection(pan: str) -> dict:
    history = employee_full_year_history(pan)
    ytd_salary, ytd_tds = history["totalSalaryYtd"], history["totalTdsYtd"]
    months_done, months_left = 6, 6
    annualized = ytd_salary + (ytd_salary / months_done) * months_left
    taxable = max(0, annualized - 75000 - 150000)
    tax = 0.0
    if taxable > 700000:
        if taxable <= 1000000:
            tax = (taxable - 700000) * 0.10 + 20000
        elif taxable <= 1200000:
            tax = (taxable - 1000000) * 0.15 + 50000
        elif taxable <= 1500000:
            tax = (taxable - 1200000) * 0.20 + 80000
        else:
            tax = (taxable - 1500000) * 0.30 + 140000
    projected = js_round(tax * 1.04)
    remaining = max(0, projected - ytd_tds)
    return {
        "pan": history["pan"], "name": history["name"], "annualizedSalary": js_round(annualized), "taxableIncome": js_round(taxable),
        "projectedAnnualTax": projected, "tdsAlreadyDeducted": ytd_tds, "remainingTdsToBeDeducted": remaining,
        "monthsRemaining": months_left, "monthlyTdsRecommended": js_round(remaining / months_left),
    }


# ------------------------------------------------------------------ insurance
def update_insurance_enrollment(employee_id: str, data: dict) -> dict:
    enr = store.insuranceEnrollments.get(employee_id)
    emp = store.employees.get(employee_id)
    if not enr:
        enr = {
            "_id": f"ins_enr_{now_ms()}", "employeeId": employee_id, "employeeName": full_name(emp) if emp else "Employee",
            "employeeCode": emp.get("employeeCode") if emp else "EMP-000", "grade": "Staff", "sumInsured": 500000,
            "premiumAnnual": 6000, "monthlyPayrollDeduction": 500, "dependents": [],
            "eCardNumber": f"MA-GMC-2025-{100000 + rand_int(900000)}", "status": "ACTIVE",
        }
    for key in ("sumInsured", "dependents", "status"):
        if data.get(key) is not None:
            enr[key] = data[key]
    store.insuranceEnrollments[employee_id] = enr
    return enr


def get_insurance_claims(user: dict, status: str = "", employee_id: str = "") -> List[dict]:
    claims = list(store.insuranceClaims.values())
    if user["role"] != "ADMIN":
        claims = [c for c in claims if c.get("employeeId") == user.get("employeeId")]
    elif employee_id:
        claims = [c for c in claims if c.get("employeeId") == employee_id]
    if status:
        claims = [c for c in claims if c.get("status") == status]
    return sorted(claims, key=lambda c: parse_ts(c.get("submittedAt")), reverse=True)


def submit_insurance_claim(employee_id: str, data: dict) -> dict:
    emp = store.employees.get(employee_id)
    claim = {
        "_id": f"ins_clm_{now_ms()}", "employeeId": employee_id,
        "employeeName": full_name(emp) if emp else data.get("employeeName") or "Employee",
        "employeeCode": emp.get("employeeCode") if emp else data.get("employeeCode") or "EMP-000",
        "patientName": data.get("patientName") or "Patient", "relation": data.get("relation") or "Self",
        "hospitalName": data.get("hospitalName") or "Hospital", "admissionDate": data.get("admissionDate") or today_utc(),
        "dischargeDate": data.get("dischargeDate"), "claimType": data.get("claimType") or "REIMBURSEMENT",
        "amountRequested": data.get("amountRequested") or 0, "status": "SUBMITTED",
        "diagnosis": data.get("diagnosis") or "General Treatment", "submittedAt": now_iso(), "documents": data.get("documents") or [],
    }
    claim = {k: v for k, v in claim.items() if v is not None}
    store.insuranceClaims[claim["_id"]] = claim
    return claim


def update_insurance_claim_status(claim_id: str, status: str, tpa_remarks: Optional[str] = None, amount_approved=None) -> Optional[dict]:
    claim = store.insuranceClaims.get(claim_id)
    if not claim:
        return None
    claim["status"] = status
    if tpa_remarks is not None:
        claim["tpaRemarks"] = tpa_remarks
    if amount_approved is not None:
        claim["amountApproved"] = amount_approved
    return claim
