"""
Offer letter PDF, laid out after the Indmark offer letter template ("OFFER LETTER - <name>.pdf"):
cover page, appointment letter, KRA / salary / sign-off page, Annexure I (salary structure)
and the joining-documents annexure.

Coordinates below are measured from the TOP of the page (as in the template); `_Page`
converts them for reportlab, whose origin is the bottom-left corner.
"""
import io
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple, Union

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.core.config import APP_DIR
from app.services.salary_structure import compute_salary_structure

# Signs every letter.
OFFER_SIGNATORY = {"name": "Mr. Siddesh Meher", "title": "CEO"}

ASSETS = APP_DIR / "assets" / "offer-letter"
LOGOS = {"indmark formtech pvt ltd": ASSETS / "logo-formtech.jpg"}
WATERMARK = ASSETS / "watermark.jpg"

NAVY = HexColor("#1f3864")
TEXT = HexColor("#404040")
LINK = HexColor("#2e5597")
SERIF, SERIF_BOLD, SANS_BOLD = "Times-Roman", "Times-Bold", "Helvetica-Bold"

PAGE_W, PAGE_H = LETTER  # 612 x 792
LEFT, RIGHT = 93.0, 531.0
WIDTH = RIGHT - LEFT
BODY_SIZE = 11.5
LINE_GAP = 3.2

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]


@dataclass
class OfferLetterData:
    salutation: str  # Mr. / Ms. / Mrs. / Dr.
    candidate_name: str
    designation: str
    company_name: str
    work_address: str  # full deputation address, without the company name
    joining_date: str  # YYYY-MM-DD
    letter_date: str  # YYYY-MM-DD
    training_months: int
    annual_ctc: float
    role_focus: Optional[str] = None  # suffix for the subject line, e.g. "Earthing Material"


def _parts(iso: str) -> Tuple[int, int, int]:
    y, m, d = (int(p) for p in iso.split("-"))
    return y, m, d


def long_date(iso: str) -> str:
    """2026-06-08 -> "08th June 2026" """
    y, m, d = _parts(iso)
    suffix = "st" if d % 10 == 1 and d != 11 else "nd" if d % 10 == 2 and d != 12 else "rd" if d % 10 == 3 and d != 13 else "th"
    return f"{d:02d}{suffix} {MONTHS[m - 1]} {y}"


def short_date(iso: str) -> str:
    """2026-04-20 -> "20/04/2026" """
    y, m, d = _parts(iso)
    return f"{d:02d}/{m:02d}/{y}"


def _money(n: float) -> str:
    whole, frac = f"{abs(float(n)):.2f}".split(".")
    if len(whole) > 3:
        whole = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", whole[:-3]) + "," + whole[-3:]
    return f"{'-' if n < 0 else ''}{whole}.{frac}"


Run = Tuple[str, bool]  # (text, bold)


class _Page:
    """Drawing helpers in top-down coordinates."""

    def __init__(self, c: Canvas):
        self.c = c
        self.y = 0.0

    def text(self, s: str, x: float, y_top: float, font: str, size: float, color=TEXT, align: str = "left", width: float = 0) -> None:
        ascent, _ = getAscentDescent(font, size)
        if align != "left":
            w = stringWidth(s, font, size)
            x = x + (width - w) / 2 if align == "center" else x + width - w
        self.c.setFont(font, size)
        self.c.setFillColor(color)
        self.c.drawString(x, PAGE_H - y_top - ascent, s)

    def image(self, path, x: float, y_top: float, w: float, h: float) -> None:
        self.c.drawImage(str(path), x, PAGE_H - y_top - h, w, h)

    def rect(self, x: float, y_top: float, w: float, h: float, fill=None, stroke=None, line_width: float = 0.5) -> None:
        self.c.setLineWidth(line_width)
        if fill is not None:
            self.c.setFillColor(fill)
        if stroke is not None:
            self.c.setStrokeColor(stroke)
        self.c.rect(x, PAGE_H - y_top - h, w, h, stroke=1 if stroke is not None else 0, fill=1 if fill is not None else 0)

    def line(self, x1: float, y1: float, x2: float, y2: float, color, width: float) -> None:
        self.c.setStrokeColor(color)
        self.c.setLineWidth(width)
        self.c.line(x1, PAGE_H - y1, x2, PAGE_H - y2)

    @staticmethod
    def line_height() -> float:
        ascent, descent = getAscentDescent(SERIF, BODY_SIZE)
        return ascent - descent + LINE_GAP

    def para(self, runs: Union[str, Sequence[Run]], gap: float = 0.9, align: str = "justify", x: float = LEFT, width: float = WIDTH) -> None:
        """A paragraph that may mix regular and bold text, justified like the template."""
        run_list: List[Run] = [(runs, False)] if isinstance(runs, str) else list(runs)

        def font_of(bold: bool) -> str:
            return SERIF_BOLD if bold else SERIF

        def measure(t: str, bold: bool) -> float:
            return stringWidth(t, font_of(bold), BODY_SIZE)

        space = measure(" ", False)
        # Words are lists of (text, bold) segments; "BR" forces a line break.
        words: List[Union[str, Tuple[List[Run], float]]] = []
        current: Optional[Tuple[List[Run], float]] = None
        for text, bold in run_list:
            for piece in re.split(r"(\s+)", text):
                if not piece:
                    continue
                if piece.isspace():
                    if current:
                        words.append(current)
                    current = None
                    words.extend(["BR"] * piece.count("\n"))
                    continue
                segs, w = current if current else ([], 0.0)
                segs.append((piece, bold))
                current = (segs, w + measure(piece, bold))
        if current:
            words.append(current)

        lines: List[Tuple[list, bool]] = []
        line: list = []
        line_w = 0.0
        for w in words:
            if w == "BR":
                lines.append((line, True))
                line, line_w = [], 0.0
                continue
            extra = space + w[1] if line else w[1]
            if line and line_w + extra > width:
                lines.append((line, False))
                line, line_w = [w], w[1]
            else:
                line.append(w)
                line_w += extra
        lines.append((line, True))

        lh = self.line_height()
        y = self.y
        for i, (ws, hard_end) in enumerate(lines):
            is_last = i == len(lines) - 1 or hard_end
            used = sum(w[1] for w in ws)
            gap_w = (width - used) / (len(ws) - 1) if align == "justify" and not is_last and len(ws) > 1 else space
            cx = x
            for segs, w_width in ws:
                sx = cx
                for t, bold in segs:
                    self.text(t, sx, y, font_of(bold), BODY_SIZE)
                    sx += measure(t, bold)
                cx += w_width + gap_w
            y += lh
        self.y = y + gap * lh


def build_offer_letter_pdf(d: OfferLetterData) -> bytes:
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=LETTER)
    c.setTitle(f"Offer Letter - {d.candidate_name}")
    c.setAuthor(d.company_name)
    p = _Page(c)

    full_name = f"{d.salutation} {d.candidate_name}".strip()
    first_name = d.candidate_name.strip().split()[0] if d.candidate_name.strip() else ""
    company = d.company_name
    logo = LOGOS.get(company.lower())
    months = max(1, round(d.training_months))
    months_text = f"{months} ({NUMBER_WORDS[months] if months < len(NUMBER_WORDS) else months}) month{'' if months == 1 else 's'}"
    started = [False]

    def new_page() -> None:
        if started[0]:
            c.showPage()
        started[0] = True
        if WATERMARK.exists():
            p.image(WATERMARK, (PAGE_W - 237.6) / 2, 350, 237.6, 81)
        if logo and logo.exists():
            p.image(logo, 332, 27, 202, 38)
        else:
            p.text(company.upper(), LEFT, 38, SERIF_BOLD, 15, NAVY, align="right", width=WIDTH)
        p.line(75, 755, 537, 755, HexColor("#7f7f7f"), 0.6)
        url = "www.indmarkgroup.com"
        p.text(url, 77, 763, SANS_BOLD, 9.5, LINK)
        w = stringWidth(url, SANS_BOLD, 9.5)
        p.line(77, 774.5, 77 + w, 774.5, LINK, 0.6)
        c.linkURL("https://www.indmarkgroup.com", (77, PAGE_H - 776, 77 + w, PAGE_H - 763), relative=0)

    # ---------------------------------------------------------------- page 1: cover
    new_page()
    p.rect(LEFT, 124, 219, 3, fill=NAVY)
    p.text("OFFER LETTER", LEFT, 150, SERIF, 25, NAVY)
    p.text(full_name, LEFT + 2, 222, SERIF, 25, NAVY)
    p.text("Congratulations!", LEFT, 280, SANS_BOLD, 13)
    p.y = 306
    p.para([(company, True), (" welcomes you as our next ", False), (f"{d.designation}!", True)])
    p.para([
        ("With great pleasure, we invite you to be an integral part of ", False),
        (f"{company}.", True),
        (" Concerning your recent application and the subsequent interviews you had with us, we are pleased to confirm our offer of employment to you as a ", False),
        (f"{d.designation}.", True),
    ])
    p.para("In this document, you will find highlights of your offer. To understand the terms of your employment, we recommend that you read this and return a signed copy.")
    p.para("Our Vision")
    p.para('"Our vision is to empower our clients in the Mega projects, Government and Commercial sectors, by utilizing 100% of our capacity across all units by encouraging sustainable growth and innovation for a better tomorrow."')
    p.para("Our Values")
    p.para("Core Values – Integrity, Innovation, Customer Focus\nCultural Values – Trust, Transparency, Teamwork\nOperational Values – Quality, Sustainability, Safety", align="left")
    p.para("Our Mission")
    p.para('"At Indmark, our mission is to deliver top-grade solutions that reduce on-site work, ensure timely delivery, and optimize costs by fostering a culture of integrity and dedication, prioritizing our people, and promoting continuous improvement in everything we do."')

    # ---------------------------------------------------------------- page 2: appointment
    new_page()
    p.text("OFFER LETTER", LEFT, 106, SERIF_BOLD, 17, align="center", width=WIDTH)
    p.text(f"Ref No. {company} /{_parts(d.letter_date)[0]}", LEFT - 3, 180, SERIF_BOLD, 10.5)
    p.text(f"Date: {short_date(d.letter_date)}", LEFT, 180, SERIF_BOLD, 10.5, align="right", width=WIDTH)
    p.text("To,", LEFT - 3, 218, SERIF_BOLD, BODY_SIZE)
    p.text(f"{full_name}.", LEFT - 2, 246, SERIF_BOLD, BODY_SIZE)
    p.y = 246 + p.line_height() + 16
    subject = f"Your appointment as {d.designation}{f' (For -{d.role_focus})' if d.role_focus else ''}"
    p.para([("Subject: ", False), (subject, True)], align="left")
    p.y += 6
    p.para([(f"Dear {first_name},", True)])
    p.para([
        ("Based on our discussions and the representations made by you in your curriculum vitae, we are pleased to offer you the position of ", False),
        (d.designation, True),
        (f" at {company}. You will be on board from ", False),
        (f"{long_date(d.joining_date)}.", True),
        (" Your deputation will be at ", False),
        (f"{company}, {d.work_address}.", True),
    ])
    p.para("During your employment and wherever applicable, after the termination of your employment with the Company, you will be covered by the Key Terms and Conditions of Employment (Manual) attached to this letter of appointment.")
    p.para("You agree to abide by all the rules and regulations in force in the Company and revisions or modifications thereof that may be made from time to time, including Standing Orders.")
    p.para("TRAINING PERIOD")
    p.para(f"Your appointment will initially be for training for a period of {months_text}. Your confirmation will depend on your performance. You will continue to be on the training period till you are confirmed in writing. During your period of training, the Company reserves the right to terminate your services at any time without any notice and without assigning any reasons thereof. You shall not be entitled to any Paid leaves, facilities, or perks during the Working period.")

    # ---------------------------------------------------------------- page 3: KRA, salary, sign-off
    new_page()
    p.y = 140
    p.para("KEY RESPONSIBILITY AREAS (KRA):")
    p.para("Your KRA would include, as per the KRA sheet shared with you. The Company may add to or amend your KRA as needed to meet business requirements.", gap=2.2)
    p.para("SALARY: ANNEXURE I")
    p.para("You will receive a Salary and all other benefits forming part of your remuneration package, subject to and after deduction of tax at source in accordance with applicable law.")
    p.para("Kindly acknowledge the receipt of acceptance of this appointment on the terms and conditions enumerated in the Manual by signing a duplicate copy of this letter and submitting it to the Company.")
    p.para("Please sign the Non-Disclosure and Non-Compete Agreement that is annexed to this Appointment Letter. Please read all documents carefully before signing this letter. We appreciate the interest you have shown in our organization and wish you a very bright future with us.")
    p.para("Thank you,")
    p.para(f"For {company}", gap=0)
    sign_y = p.y + 48  # space for the handwritten signature
    p.text("Authorized signatory", LEFT + 4, sign_y, SERIF, 10)
    p.text(OFFER_SIGNATORY["name"], LEFT - 2, sign_y + 13, SERIF_BOLD, BODY_SIZE)
    name_w = stringWidth(OFFER_SIGNATORY["name"], SERIF_BOLD, BODY_SIZE)
    p.text(OFFER_SIGNATORY["title"], LEFT - 2, sign_y + 27, SERIF_BOLD, BODY_SIZE, align="center", width=name_w)

    # ---------------------------------------------------------------- Annexure I: salary
    new_page()
    s = compute_salary_structure(d.annual_ctc)
    p.text("Annexure I", LEFT, 110, SERIF_BOLD, 17, align="center", width=WIDTH)
    p.text("Salary Structure", LEFT, 134, SERIF, BODY_SIZE, align="center", width=WIDTH)
    p.y = 172
    p.para([("Employee Name: ", False), (f"{full_name}.", True)], align="left", gap=0.3)
    p.para([("Designation: ", False), (d.designation, True)], align="left", gap=0.3)
    p.para([("Annual CTC: ", False), (f"Rs. {_money(s['totalCtc']['yearly'])}", True)], align="left", gap=1)

    cols, col_w, row_h = [LEFT, LEFT + 228, LEFT + 333], [228, 105, 105], 19
    y = p.y

    def row(cells: List[str], style: str) -> None:
        nonlocal y
        if style != "normal":
            p.rect(LEFT, y, WIDTH, row_h, fill=NAVY if style == "head" else HexColor("#e8edf5"))
        for i, cell in enumerate(cells):
            p.rect(cols[i], y, col_w[i], row_h, stroke=HexColor("#b4bccb"))
            font = SERIF if style == "normal" else SERIF_BOLD
            color = HexColor("#ffffff") if style == "head" else TEXT
            if i == 0:
                p.text(cell, cols[i] + 6, y + 5.5, font, 10, color)
            else:
                p.text(cell, cols[i] + 6, y + 5.5, font, 10, color, align="right", width=col_w[i] - 12)
        y += row_h

    row(["Component", "Monthly", "Yearly"], "head")
    for ln in s["wages"]:
        row([ln["label"], _money(ln["monthly"]), _money(ln["yearly"])], "normal")
    row([s["totalWages"]["label"], _money(s["totalWages"]["monthly"]), _money(s["totalWages"]["yearly"])], "total")
    for ln in s["allowances"]:
        row([ln["label"], _money(ln["monthly"]), _money(ln["yearly"])], "normal")
    row([s["totalAllowances"]["label"], _money(s["totalAllowances"]["monthly"]), _money(s["totalAllowances"]["yearly"])], "total")
    row(["TOTAL CTC", _money(s["totalCtc"]["monthly"]), _money(s["totalCtc"]["yearly"])], "total")
    p.y = y + 14
    p.para("All amounts are in Indian Rupees. Salary is subject to deduction of tax at source and statutory deductions in accordance with applicable law.", align="left")

    # ---------------------------------------------------------------- Annexure: documents
    new_page()
    p.text("Annexure", LEFT, 122, SERIF_BOLD, 17, align="center", width=WIDTH)
    p.y = 180
    p.para([("Employee Name: ", False), (f"{full_name}.", True)], align="left", x=LEFT + 6, gap=1.2)
    p.para("The following documents are to be submitted on the date of joining -", align="left", x=LEFT + 8, gap=0.6)
    for item in [
        "Two Passport Size Photographs.",
        "Original proof of age (Birth Certificate OR School Leaving certificate)",
        "Original Highest Degree/Diploma certificate along with the mark sheets.",
        "Original Appointment/Offer Letter from your last employer.",
        "Original Release Letter from your last employer.",
        "Salary slips in the last three months from your last employer & Bank statement.",
        "Original PAN Card, Aadhar card",
        "Original Passport",
        "Bank Details/Cancelled cheque.",
    ]:
        c.setFillColor(TEXT)
        c.circle(LEFT + 25, PAGE_H - (p.y + 6.5), 2, stroke=0, fill=1)
        p.para(item, align="left", x=LEFT + 40, width=WIDTH - 40, gap=0.75)
    p.y += 2
    p.para("Please bring photocopies of all the above-mentioned documents along with the originals. The originals will be returned to you immediately after the verification.", x=LEFT - 7, width=WIDTH + 7, align="left")
    p.para("Sincerely,\nAgreed and accepted", align="left", x=LEFT - 7, gap=3)
    p.para([(f"{full_name}.", True)], align="left", x=LEFT - 10, gap=1.6)
    p.para("Signatory\nDate:", align="left", x=LEFT - 7)

    c.showPage()
    c.save()
    return buf.getvalue()
