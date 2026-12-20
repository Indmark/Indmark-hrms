"""
Monthly salary slip: the Indmark "SALARY SLIP" format (Payment Slip June 2026).

Salary components, as a share of the monthly gross, worked out from that slip
(Rs. 47,500 gross = 15,000 + 5,000 + 2,000 + 25,500, i.e. 30 : 10 : 4 : 51):

    Basic Salary        30/95 = 31.58 %
    DA                  10/95 = 10.53 %
    HRA                  4/95 =  4.21 %
    Others Allowances   51/95 = 53.68 %   (takes the rounding remainder)

Each earning is paid for the days worked: monthly value x paid days / working days,
where working days are the days of the month less the weekly offs (26 for June 2026).

Deductions, as on the slip:
    PF              12 % of Basic + DA, on at most Rs. 15,000 (the statutory wage ceiling),
                    taken on the full monthly value, as the slip does
    Insurance       the employee's group-medical deduction (Rs. 500)
    Profession Tax  Rs. 200 (Rs. 300 in February)
    MLWF            Rs. 25 in June and December (Maharashtra Labour Welfare Fund)
"""
import calendar
from typing import Dict, List, Optional

from app.services.salary_structure import professional_tax_for_month

COMPONENTS: List[dict] = [
    {"key": "basic", "label": "Basic Salary", "share": 30 / 95},
    {"key": "da", "label": "DA", "share": 10 / 95},
    {"key": "hra", "label": "HRA", "share": 4 / 95},
    {"key": "others", "label": "Others Allowances", "share": 51 / 95},
]
PF_RATE = 0.12
PF_WAGE_CEILING = 15000
INSURANCE_MONTHLY = 500
MLWF_EMPLOYEE = 25
MLWF_MONTHS = (6, 12)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def component_percentages() -> List[dict]:
    return [{"key": c["key"], "label": c["label"], "percent": round(c["share"] * 100, 2)} for c in COMPONENTS]


def _half_up(n: float) -> int:
    return int(n + 0.5) if n >= 0 else -int(-n + 0.5)


def split_monthly_gross(monthly_gross: float) -> Dict[str, float]:
    """Monthly value of each component; Others takes the remainder so they add up exactly."""
    values: Dict[str, float] = {}
    for c in COMPONENTS[:-1]:
        values[c["key"]] = float(_half_up(monthly_gross * c["share"]))
    values[COMPONENTS[-1]["key"]] = round(monthly_gross - sum(values.values()), 2)
    return values


def working_days_in_month(month: str, weekly_off: Optional[str] = "Sunday") -> int:
    year, mon = (int(x) for x in month.split("-")[:2])
    days = calendar.monthrange(year, mon)[1]
    if weekly_off not in WEEKDAYS:
        return days
    off = WEEKDAYS.index(weekly_off)
    return days - sum(1 for d in range(1, days + 1) if calendar.weekday(year, mon, d) == off)


def mlwf_for_month(month: str) -> int:
    return MLWF_EMPLOYEE if int(month.split("-")[1]) in MLWF_MONTHS else 0


def compute_payslip(monthly_gross: float, month: str, paid_days: float, working_days: int, insurance: float = INSURANCE_MONTHLY) -> dict:
    """Earnings and deductions for one month in the salary-slip format."""
    paid_days = max(0.0, min(float(paid_days), float(working_days)))
    monthly = split_monthly_gross(monthly_gross)
    earned = {k: float(_half_up(v * paid_days / working_days)) if working_days else 0.0 for k, v in monthly.items()}
    total_earned = sum(earned.values())

    pf = round(PF_RATE * min(PF_WAGE_CEILING, monthly["basic"] + monthly["da"]), 2) if paid_days > 0 else 0.0
    pt = professional_tax_for_month(month) if total_earned > 0 else 0
    mlwf = mlwf_for_month(month) if total_earned > 0 else 0
    deductions = {"pf": pf, "insurance": float(insurance if total_earned > 0 else 0), "professionalTax": float(pt), "mlwf": float(mlwf)}
    total_deductions = round(sum(deductions.values()), 2)
    net = round(max(0.0, total_earned - total_deductions), 2)
    return {
        "monthly": monthly,
        "monthlyGross": round(sum(monthly.values()), 2),
        "earned": earned,
        "grossEarned": total_earned,
        "deductions": deductions,
        "totalDeductions": total_deductions,
        "netSalary": net,
        "workingDays": working_days,
        "paidDays": paid_days,
        "lopDays": round(working_days - paid_days, 2),
    }


# ------------------------------------------------------------------ amount in words (Indian system)
_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def _three(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = [f"{_ONES[hundreds]} Hundred"] if hundreds else []
    if rest:
        parts.append(_two(rest))
    return " ".join(parts)


def rupees_in_words(amount: float) -> str:
    """28533 -> 'Twenty-Eight Thousand Five Hundred Thirty-Three Rupees only'."""
    n = _half_up(amount)
    if n == 0:
        return "Zero Rupees only"
    parts = []
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand")):
        if n >= size:
            count, n = divmod(n, size)
            parts.append(f"{_three(count) if count < 1000 else rupees_in_words(count)[:-12]} {name}")
    if n:
        parts.append(_three(n))
    return " ".join(parts) + " Rupees only"
