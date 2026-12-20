"""
Wages for daily-rated workers, as in the monthly attendance sheet ("Attendance Sheet Excel").

    hourly rate     = daily rate / 8
    paid days       = days present (P) + paid holidays (PH); weekly offs (WO) and absences (A) are unpaid
    earning         = paid days x daily rate + OT hours x hourly rate + arrears
    ESI             employee 0.75 % and employer 3.25 % of the earning (an amount set on the
                    register replaces the employee figure)
    PT              Rs. 200 (Rs. 300 in February)
    PF              entered per register (employee and employer), as on the sheet
    net             = earning - PF - ESI - PT
    CTC             = earning + employer PF + employer ESI

Overtime on the sheet is whole hours beyond 8 a day, counted from in-time to out-time
(e.g. 08:00-20:00 = 12 h -> 4 h OT); the register keeps the sheet's hours as entered.
"""
import math
from typing import Optional

from app.core.utils import r2
from app.services.salary_structure import professional_tax_for_month

HOURS_PER_DAY = 8
ESI_EMPLOYEE_RATE = 0.0075
ESI_EMPLOYER_RATE = 0.0325


def overtime_hours(gross_hours: float) -> float:
    return float(max(0, math.floor(gross_hours - HOURS_PER_DAY)))


def compute_wages(register: dict) -> dict:
    rate = float(register.get("dailyRate") or 0)
    hourly = r2(rate / HOURS_PER_DAY)
    days = register.get("days") or []
    present = sum(1 for d in days if d.get("status") == "P")
    holidays = sum(1 for d in days if d.get("status") == "PH")
    paid_days = present + holidays
    ot_hours = sum(float(d.get("otHours") or 0) for d in days)
    basic = r2(paid_days * rate)
    ot_amount = r2(ot_hours * hourly)
    arrears = float(register.get("arrears") or 0)
    earning = r2(basic + ot_amount + arrears)

    override: Optional[float] = register.get("esiEmployeeOverride")
    esi_employee = r2(override) if override is not None else r2(earning * ESI_EMPLOYEE_RATE)
    esi_employer = r2(earning * ESI_EMPLOYER_RATE)
    pf_employee = float(register.get("pfEmployee") or 0)
    pf_employer = float(register.get("pfEmployer") or 0)
    pt = professional_tax_for_month(register.get("month") or "") if earning > 0 else 0
    net = r2(earning - pf_employee - esi_employee - pt)
    return {
        "dailyRate": rate, "hourlyRate": hourly,
        "presentDays": present, "paidHolidays": holidays, "paidDays": paid_days,
        "weeklyOffs": sum(1 for d in days if d.get("status") == "WO"),
        "absentDays": sum(1 for d in days if d.get("status") == "A"),
        "basicEarning": basic, "otHours": ot_hours, "otAmount": ot_amount, "arrears": arrears, "earning": earning,
        "pfEmployee": pf_employee, "esiEmployee": esi_employee, "professionalTax": pt, "netPay": net,
        "pfEmployer": pf_employer, "esiEmployer": esi_employer, "ctc": r2(earning + pf_employer + esi_employer),
    }
