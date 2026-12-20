"""Salary slip PDF in the Indmark format (one bordered table on a Letter page)."""
from dataclasses import dataclass
from io import BytesIO
from typing import Optional

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.services.offer_letter import LOGOS
from app.services.payslip import COMPONENTS, rupees_in_words

BOLD, REGULAR = "Times-Bold", "Helvetica"
PAGE_W, PAGE_H = letter
L, R = 33.0, 564.0
C1, C2, C3, C4 = 171.0, 276.0, 372.0, 477.0  # column edges
ROW = 21.9


@dataclass
class PayslipPdfData:
    company_name: str
    company_address: str
    month_label: str  # "June -2026"
    employee_code: str
    employee_name: str  # with salutation, e.g. "Ms. Aarti Aabasaheb Chavan"
    department: str
    joining_date: str  # dd/mm/yyyy
    designation: str
    pf_uan: str
    esi_number: str
    working_days: float
    paid_days: float
    lop_days: float
    monthly: dict  # component key -> monthly value
    earned: dict  # component key -> amount for the month
    deductions: dict  # pf, insurance, professionalTax, mlwf
    total_deductions: float
    net_salary: float
    extra_earnings: list = None  # [(label, amount)] one-off additions
    extra_deductions: list = None  # [(label, amount)] one-off deductions


def _num(v: float, decimals: int = 2) -> str:
    return f"{v:.{decimals}f}"


def _days(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


class _Page:
    def __init__(self, c: canvas.Canvas):
        self.c = c

    def y(self, top: float) -> float:
        return PAGE_H - top

    def hline(self, top: float, x1: float = L, x2: float = R, w: float = 0.96) -> None:
        self.c.setLineWidth(w)
        self.c.line(x1, self.y(top), x2, self.y(top))

    def vline(self, x: float, top: float, bottom: float, w: float = 0.96) -> None:
        self.c.setLineWidth(w)
        self.c.line(x, self.y(top), x, self.y(bottom))

    def text(self, s: str, x: float, baseline_top: float, font: str = BOLD, size: float = 11, align: str = "left", width: float = 0) -> None:
        self.c.setFont(font, size)
        yy = self.y(baseline_top)
        if align == "right":
            self.c.drawRightString(x, yy, s)
        elif align == "center":
            self.c.drawCentredString(x + width / 2, yy, s)
        else:
            self.c.drawString(x, yy, s)


def build_payslip_pdf(d: PayslipPdfData) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle(f"Salary Slip {d.month_label} - {d.employee_code}")
    c.setAuthor(d.company_name)
    p = _Page(c)

    # outer frame and header
    logo = LOGOS.get(d.company_name.lower())
    if logo and logo.exists():
        c.drawImage(str(logo), 38, p.y(65), 133.4, 29.4)
    p.text(d.company_name.upper().rstrip(".") + ".", C1, 48.5, BOLD, 15.9, "center", R - C1)
    p.hline(53.3, C1 if logo and logo.exists() else L)
    p.text(d.company_address, C1, 64.5, BOLD, 9.9, "center", R - C1)
    p.hline(68.4, w=1.9)
    p.text("SALARY SLIP", L, 79.8, BOLD, 11, "center", C2 - L)
    p.text(f"Month of  {d.month_label}", C2, 79.8, BOLD, 11, "center", R - C2)
    p.vline(C2, 68.4, 83.5)
    p.hline(83.5, w=1.9)

    # employee details
    info = [
        ("Employee number", d.employee_code, "PF UAN", d.pf_uan or "NA"),
        ("Employee Name", d.employee_name, "ESI No.", d.esi_number or "NA"),
        ("Department", d.department, "No. Of Days", _days(d.working_days)),
        ("D.O.J", d.joining_date, "Paid Days", _days(d.paid_days)),
        ("Designation", d.designation, "LOP", _days(d.lop_days)),
    ]
    top = 83.5
    for label, value, label2, value2 in info:
        base = top + 15.5
        p.text(label, L + 1.5, base)
        p.text(value, C1 + 2, base)
        p.text(label2, C3 + 2.5, base)
        p.text(value2, R - 2.5, base, align="right")
        top += ROW
        p.hline(top, w=0.96 if top < 190 else 1.9)
    p.vline(C3, 83.5, 193.7, 1.9)
    p.vline(C4, 83.5, 193.7, 1.9)

    # earnings and deductions
    earnings = [(c["label"], _num(d.monthly[c["key"]]), _num(d.earned[c["key"]], 0)) for c in COMPONENTS]
    earnings += [(label, "", _num(amount, 0)) for label, amount in (d.extra_earnings or [])]
    deductions = [
        ("PF", d.deductions.get("pf", 0)),
        ("Insurance", d.deductions.get("insurance", 0)),
        ("Profession Tax", d.deductions.get("professionalTax", 0)),
        ("MLWF", d.deductions.get("mlwf", 0)),
    ] + list(d.extra_deductions or [])
    rows = [("Earnings", "Monthly Value", "Amount", "Deductions", "Amount")]
    for i in range(max(len(earnings), len(deductions))):
        a, b, cc = earnings[i] if i < len(earnings) else ("", "", "")
        dd, dv = deductions[i] if i < len(deductions) else ("", None)
        rows.append((a, b, cc, dd, _num(dv) if dv is not None else ""))
    total_earned = sum(d.earned.values()) + sum(a for _, a in (d.extra_earnings or []))
    rows.append(("Total Earnings", _num(sum(d.monthly.values())), _num(total_earned, 0), "Total Deductions", _num(d.total_deductions)))
    top = 193.7
    for i, (a, b, cc, dd, e) in enumerate(rows):
        base = top + 15.5
        p.text(a, L + 1.5, base)
        if i == 0:
            p.text(b, C1 + 2, base)
            p.text(cc, C2 + 2, base)
            p.text(e, R - 2.5, base, align="right")
        else:
            p.text(b, C2 - 2.5, base, align="right")
            p.text(cc, C3 - 2.5, base, align="right")
            p.text(e, R - 2.5, base, align="right")
        p.text(dd, C3 + 2.5, base)
        top += 21.8 if i < len(rows) - 1 else 19.5
        p.hline(top, w=0.96 if i < len(rows) - 1 else 1.9)
    p.vline(C2, 193.7, top)
    p.vline(C3, 193.7, top)
    p.vline(C4, 193.7, top)

    # net pay
    p.hline(top + 10.3)
    p.text("Net Salary", L + 1.5, top + 26.5)
    p.text(_num(d.net_salary, 0), C1 + 2, top + 26.5)
    p.hline(top + 33.2)
    p.text("Net Pay in words", L + 1.5, top + 48.3)
    p.text(rupees_in_words(d.net_salary), C1 + 2, top + 48.3)
    p.vline(C1, 83.5, top + 56.4, 1.9)
    p.hline(top + 56.4, w=1.9)
    p.text("This is the system's generated salary slip and does not required a signature", L, top + 76, REGULAR, 9.5, "center", R - L)

    c.setLineWidth(1.9)
    c.rect(L, p.y(top + 86), R - L, top + 86 - 32.1)  # outer frame
    c.showPage()
    c.save()
    return buf.getvalue()


def month_label(month: str) -> str:
    import calendar

    year, mon = month.split("-")[:2]
    return f"{calendar.month_name[int(mon)]} -{year}"


def ddmmyyyy(iso: Optional[str]) -> str:
    if not iso or len(iso) < 10:
        return ""
    y, m, dd = iso[:10].split("-")
    return f"{dd}/{m}/{y}"
