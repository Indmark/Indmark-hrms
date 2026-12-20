import asyncio
import re
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app.api.deps import json_body, s
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import now_iso, now_ms, today_ist, today_utc
from app.db.store import store
from app.repositories import core, modules
from app.services.mailer import (
    Attachment, Mail, build_interview_email, build_offer_email, build_rejection_email, send_mail,
)
from app.services.offer_letter import OfferLetterData, build_offer_letter_pdf
from app.services.uploads import RESUMES, save_upload, stored_path

router = APIRouter(prefix="/recruitment", tags=["recruitment"])

EMAIL_SIMPLE = re.compile(r"^\S+@\S+\.\S+$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
OFFER_SALUTATIONS = ("Mr.", "Ms.", "Mrs.", "Dr.")


def _hr_name(user: dict) -> str:
    return f"{user.get('firstName', '')} {user.get('lastName', '')}".strip()


def _mail_status(result: dict) -> str:
    return "SENT" if result.get("delivered") else "SIMULATED" if result.get("simulated") else "FAILED"


def _candidate(cand_id: str) -> dict:
    cand = store.jobCandidates.get(cand_id)
    if not cand:
        raise ApiError(404, "Candidate not found.")
    return cand


# ------------------------------------------------------------------ jobs & candidates
@router.get("/jobs")
async def jobs(user: dict = CurrentUser):
    return {"jobs": list(store.jobOpenings.values())}


@router.post("/jobs")
async def create_job(body: dict = Depends(json_body), user: dict = AdminUser):
    title, department = body.get("title"), body.get("department")
    if not title or not department:
        raise ApiError(400, "Job title and department are required.")
    job_id = f"job_{now_ms()}"
    skills = body.get("skillsRequired", [])
    try:
        openings = float(body.get("openingsCount", 1))
    except (TypeError, ValueError):
        openings = 1
    job = {
        "_id": job_id, "title": s(title).strip(), "department": s(department).strip(),
        "location": body.get("location") or "Unit 1 Cable Tray, Bhosari", "type": body.get("type") or "FULL_TIME",
        "experienceRequired": body.get("experienceRequired") or "2-4 years", "openingsCount": int(openings) if openings.is_integer() else openings,
        "status": "OPEN", "postedDate": today_utc(), "description": body.get("description") or "",
        "skillsRequired": skills if isinstance(skills, list) else [],
    }
    store.jobOpenings[job_id] = job
    return JSONResponse({"success": True, "job": job}, status_code=201)


@router.get("/candidates")
async def candidates(jobId: str = "", user: dict = AdminUser):
    items = list(store.jobCandidates.values())
    if jobId:
        items = [c for c in items if c.get("jobId") == jobId]
    return {"candidates": items}


@router.put("/candidates/{cand_id}/stage")
async def candidate_stage(cand_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    cand = _candidate(cand_id)
    cand["stage"] = body.get("stage")
    return {"success": True, "candidate": cand}


# ------------------------------------------------------------------ manpower requirements
@router.get("/requirements")
async def requirements(user: dict = AdminUser):
    return {"requirements": modules.get_requirements()}


@router.post("/requirements")
async def create_requirement(body: dict = Depends(json_body), user: dict = AdminUser):
    title, justification = s(body.get("title")).strip(), s(body.get("justification")).strip()
    try:
        positions = float(body.get("positions"))
    except (TypeError, ValueError):
        positions = float("nan")
    my_emp = store.employees.get(user.get("employeeId") or "") or {}
    department = s(body.get("department") or my_emp.get("department") or "").strip()
    if not title:
        raise ApiError(400, "Role / position title is required.")
    if not department:
        raise ApiError(400, "Department is required.")
    if positions != positions or not positions.is_integer() or positions < 1 or positions > 100:
        raise ApiError(400, "Number of positions must be a whole number between 1 and 100.")
    if not justification:
        raise ApiError(400, "Please describe your requirement / justification.")
    skills = body["skillsRequired"] if isinstance(body.get("skillsRequired"), list) else s(body.get("skillsRequired")).split(",")
    requirement = modules.create_requirement(user, {
        "title": title, "department": department, "positions": int(positions),
        "employmentType": body.get("employmentType") if body.get("employmentType") in ("FULL_TIME", "PART_TIME", "CONTRACT") else "FULL_TIME",
        "experienceRequired": s(body.get("experienceRequired")).strip() or "Not specified",
        "skillsRequired": [s(x).strip() for x in skills if s(x).strip()],
        "priority": body.get("priority") if body.get("priority") in ("LOW", "MEDIUM", "HIGH", "URGENT") else "MEDIUM",
        "expectedJoiningDate": s(body["expectedJoiningDate"]) if body.get("expectedJoiningDate") else None,
        "budgetRange": s(body["budgetRange"]).strip() if body.get("budgetRange") else None,
        "location": s(body["location"]).strip() if body.get("location") else None,
        "justification": justification,
    })
    core.log_audit(user, "REQUIREMENT_SUBMITTED", "RECRUITMENT", "Requirement", requirement["_id"],
                   {"title": title, "department": department, "positions": int(positions), "priority": requirement["priority"]})
    return JSONResponse({"success": True, "requirement": requirement}, status_code=201)


@router.put("/requirements/{req_id}/review")
async def review_requirement(req_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    decision = s(body.get("decision"))
    if decision not in ("APPROVED", "REJECTED"):
        raise ApiError(400, "Decision must be APPROVED or REJECTED.")
    result = modules.review_requirement(req_id, decision, _hr_name(user), s(body["note"]).strip() if body.get("note") else None)
    if not result:
        raise ApiError(404, "Requirement not found.")
    details = {"title": result["requirement"].get("title")}
    if result.get("job"):
        details["jobCreated"] = result["job"]["_id"]
    core.log_audit(user, f"REQUIREMENT_{decision}", "RECRUITMENT", "Requirement", result["requirement"]["_id"], details)
    return {"success": True, **result}


# ------------------------------------------------------------------ interviews & feedback
@router.post("/candidates/{cand_id}/schedule-interview")
async def schedule_interview(cand_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    cand = _candidate(cand_id)
    if cand.get("stage") in ("HIRED", "REJECTED"):
        raise ApiError(400, f"Cannot schedule an interview for a candidate who is {cand['stage'].lower()}.")
    if not EMAIL_SIMPLE.match(cand.get("email") or ""):
        raise ApiError(400, "This candidate does not have a valid e-mail address.")
    date, time = s(body.get("date")), s(body.get("time"))
    interviewer = s(body.get("interviewer")).strip()
    mode = body.get("mode") if body.get("mode") in ("IN_PERSON", "VIDEO", "PHONE") else "VIDEO"
    location = s(body.get("locationOrLink")).strip()
    try:
        duration = int(float(body.get("durationMinutes") or 0)) or 45
    except (TypeError, ValueError):
        duration = 45
    if not ISO_DATE.match(date):
        raise ApiError(400, "Interview date is required.")
    if not re.match(r"^\d{2}:\d{2}$", time):
        raise ApiError(400, "Interview time is required.")
    try:
        when = datetime.fromisoformat(f"{date}T{time}:00")
    except ValueError:
        raise ApiError(400, "Interview date is required.")
    if when.timestamp() < datetime.now().timestamp() - 60:
        raise ApiError(400, "Interview date and time must be in the future.")
    if not interviewer:
        raise ApiError(400, "Interviewer name is required.")
    if not location:
        raise ApiError(400, {"IN_PERSON": "Venue is required.", "VIDEO": "Meeting link is required."}.get(mode, "Contact number is required."))

    hr = _hr_name(user)
    notes = s(body["notes"]).strip() if body.get("notes") else None
    mail = build_interview_email({
        "candidateName": cand.get("fullName"), "jobTitle": cand.get("jobTitle"), "date": date, "time": time,
        "durationMinutes": duration, "mode": mode, "locationOrLink": location, "interviewer": interviewer, "notes": notes, "hrName": hr,
    })
    result = await send_mail(Mail(to=cand["email"], subject=mail["subject"], html=mail["html"], text=mail["text"]))
    interview = {
        "date": date, "time": time, "durationMinutes": duration, "mode": mode, "locationOrLink": location,
        "interviewer": interviewer, "notes": notes, "emailSentAt": now_iso(), "emailStatus": _mail_status(result), "scheduledBy": hr,
    }
    updated = modules.set_candidate_interview(cand["_id"], {k: v for k, v in interview.items() if v is not None})
    core.log_audit(user, "INTERVIEW_SCHEDULED", "RECRUITMENT", "Candidate", cand["_id"], {
        "candidate": cand.get("fullName"), "date": date, "time": time, "mode": mode, "email": {"SENT": "sent", "SIMULATED": "simulated"}.get(_mail_status(result), "failed")})
    ok = result.get("delivered") or result.get("simulated")
    return {"success": True, "candidate": updated, "email": result,
            "message": f"Interview scheduled and invitation e-mailed to {cand['email']}." if ok else f"Interview scheduled, but the e-mail could not be sent: {result.get('error')}"}


@router.post("/candidates/{cand_id}/feedback")
async def feedback(cand_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    cand = _candidate(cand_id)
    comments = s(body.get("comments")).strip()
    if not comments:
        raise ApiError(400, "Feedback comments are required.")
    try:
        rating = float(body.get("rating") or 0) or 4
    except (TypeError, ValueError):
        rating = 4
    recommendation = "REJECT" if body.get("recommendation") == "REJECT" else "NEXT_ROUND"
    hr = _hr_name(user)
    fb = {"round": body.get("round") or "TECHNICAL_INTERVIEW", "rating": int(rating) if float(rating).is_integer() else rating,
          "comments": comments, "recommendation": recommendation, "submittedAt": now_iso(), "submittedBy": hr}
    email = None
    if recommendation == "REJECT" and EMAIL_SIMPLE.match(cand.get("email") or ""):
        try:
            mail = build_rejection_email({"candidateName": cand.get("fullName"), "jobTitle": cand.get("jobTitle") or "Open Position", "hrName": hr})
            email = await send_mail(Mail(to=cand["email"], subject=mail["subject"], html=mail["html"], text=mail["text"]))
        except Exception as exc:  # noqa: BLE001
            print(f"[Recruitment] Rejection email error: {exc}")
    return {"success": True, "candidate": modules.add_candidate_feedback(cand["_id"], fb), "email": email}


@router.post("/candidates/{cand_id}/reject")
async def reject(cand_id: str, user: dict = AdminUser):
    cand = _candidate(cand_id)
    if cand.get("stage") == "HIRED":
        raise ApiError(400, "Cannot reject a candidate who has already been hired.")
    hr = _hr_name(user)
    email = None
    try:
        if EMAIL_SIMPLE.match(cand.get("email") or ""):
            mail = build_rejection_email({"candidateName": cand.get("fullName"), "jobTitle": cand.get("jobTitle") or "Open Position", "hrName": hr})
            email = await send_mail(Mail(to=cand["email"], subject=mail["subject"], html=mail["html"], text=mail["text"]))
    except Exception as exc:  # noqa: BLE001
        print(f"[Recruitment] Rejection email error: {exc}")
    cand["stage"] = "REJECTED"
    details = {"candidate": cand.get("fullName")}
    if email is not None:
        details["emailDelivered"] = email.get("delivered")
    core.log_audit(user, "CANDIDATE_REJECTED", "RECRUITMENT", "Candidate", cand["_id"], details)
    return {"success": True, "candidate": cand, "email": email}


# ------------------------------------------------------------------ offer letters
def _workplace(location: str) -> tuple:
    unit = next((l for l in store.locations.values() if l.get("name") == location and l.get("companyName")), None)
    if not unit:
        return "Indmark Formtech Pvt Ltd", location
    city_line = ", ".join(x for x in (unit.get("city"), " ".join(x for x in (unit.get("state"), unit.get("zipCode")) if x)) if x)
    return unit["companyName"], ", ".join(x for x in (unit.get("street"), city_line) if x)


def _offer_file_name(name: str) -> str:
    clean = re.sub(r"[^\w .-]+", "", name or "").strip() or "Candidate"
    return f"OFFER LETTER - {clean}.pdf"


def _parse_offer(cand: dict, b: dict) -> tuple:
    try:
        ctc = float(b.get("annualCtc"))
    except (TypeError, ValueError):
        ctc = float("nan")
    joining, valid_till = s(b.get("joiningDate")), s(b.get("validTill"))
    designation = s(b.get("designation") or cand.get("jobTitle")).strip()
    job = store.jobOpenings.get(cand.get("jobId") or "") or {}
    location = s(b.get("location") or job.get("location") or "Head Office").strip()
    salutation = s(b.get("salutation")).strip()
    role_focus = s(b["roleFocus"]).strip()[:80] if b.get("roleFocus") else None
    raw_months = b.get("trainingMonths")
    try:
        months = 6 if raw_months in (None, "") else float(raw_months)
    except (TypeError, ValueError):
        months = float("nan")

    if ctc != ctc or ctc < 100000 or ctc > 100000000:
        raise ApiError(400, "Enter the annual CTC in rupees (between 1,00,000 and 10,00,00,000).")
    if not ISO_DATE.match(joining):
        raise ApiError(400, "Date of joining is required.")
    if not ISO_DATE.match(valid_till):
        raise ApiError(400, "Offer validity date is required.")
    if valid_till >= joining:
        raise ApiError(400, "Offer must expire before the date of joining.")
    if not designation:
        raise ApiError(400, "Designation is required.")
    if salutation not in OFFER_SALUTATIONS:
        raise ApiError(400, "Choose how to address the candidate (Mr. / Ms. / Mrs. / Dr.).")
    if months != months or not float(months).is_integer() or months < 1 or months > 24:
        raise ApiError(400, "Training period must be between 1 and 24 months.")

    months = int(months)
    ctc_value = int(ctc) if ctc.is_integer() else ctc
    issued = today_ist()
    company, address = _workplace(location)
    offer = {
        "annualCtc": ctc_value, "designation": designation, "joiningDate": joining, "validTill": valid_till, "location": location,
        "salutation": salutation, "roleFocus": role_focus, "trainingMonths": months, "companyName": company, "issuedOn": issued,
        "reportingTo": s(b["reportingTo"]).strip() if b.get("reportingTo") else None,
        "notes": s(b["notes"]).strip() if b.get("notes") else None,
    }
    letter = OfferLetterData(
        salutation=salutation, candidate_name=cand.get("fullName") or "", designation=designation, company_name=company,
        work_address=address, joining_date=joining, letter_date=issued, training_months=months, annual_ctc=ctc, role_focus=role_focus,
    )
    return {k: v for k, v in offer.items() if v is not None}, letter


def _pdf_response(name: str, pdf: bytes, download: bool) -> Response:
    disposition = "attachment" if download else "inline"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'{disposition}; filename="{_offer_file_name(name)}"'})


@router.post("/candidates/{cand_id}/offer-letter/preview")
async def preview_offer(cand_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    cand = _candidate(cand_id)
    _, letter = _parse_offer(cand, body)
    pdf = await asyncio.to_thread(build_offer_letter_pdf, letter)
    return _pdf_response(cand.get("fullName"), pdf, False)


@router.get("/candidates/{cand_id}/offer-letter")
async def download_offer(cand_id: str, user: dict = AdminUser):
    cand = store.jobCandidates.get(cand_id)
    if not cand or not cand.get("offer"):
        raise ApiError(404, "No offer has been extended to this candidate.")
    o = cand["offer"]
    company, address = _workplace(o.get("location") or "")
    letter = OfferLetterData(
        salutation=o.get("salutation") or "", candidate_name=cand.get("fullName") or "", designation=o.get("designation") or "",
        company_name=o.get("companyName") or company, work_address=address, joining_date=o.get("joiningDate"),
        letter_date=o.get("issuedOn") or s(o.get("emailSentAt"))[:10] or today_ist(), training_months=o.get("trainingMonths") or 6,
        annual_ctc=float(o.get("annualCtc") or 0), role_focus=o.get("roleFocus"),
    )
    pdf = await asyncio.to_thread(build_offer_letter_pdf, letter)
    return _pdf_response(cand.get("fullName"), pdf, True)


@router.post("/candidates/{cand_id}/extend-offer")
async def extend_offer(cand_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    cand = _candidate(cand_id)
    if cand.get("stage") not in ("TECHNICAL_INTERVIEW", "HR_INTERVIEW", "OFFERED"):
        raise ApiError(400, "An offer can only be extended to a candidate who has reached the interview stage.")
    if not EMAIL_SIMPLE.match(cand.get("email") or ""):
        raise ApiError(400, "This candidate does not have a valid e-mail address.")
    offer, letter = _parse_offer(cand, body)
    hr = _hr_name(user)
    pdf = await asyncio.to_thread(build_offer_letter_pdf, letter)
    mail = build_offer_email({
        "candidateName": cand.get("fullName"), "jobTitle": offer["designation"], "companyName": offer["companyName"],
        "annualCtc": offer["annualCtc"], "joiningDate": offer["joiningDate"], "validTill": offer["validTill"],
        "location": offer["location"], "reportingTo": offer.get("reportingTo"), "notes": offer.get("notes"), "hrName": hr,
    })
    result = await send_mail(Mail(to=cand["email"], subject=mail["subject"], html=mail["html"], text=mail["text"],
                                  attachments=[Attachment(_offer_file_name(cand.get("fullName")), pdf, "application/pdf")]))
    updated = modules.set_candidate_offer(cand["_id"], {**offer, "emailSentAt": now_iso(), "emailStatus": _mail_status(result), "extendedBy": hr})
    core.log_audit(user, "OFFER_EXTENDED", "RECRUITMENT", "Candidate", cand["_id"], {
        "candidate": cand.get("fullName"), "designation": offer["designation"], "joiningDate": offer["joiningDate"],
        "email": {"SENT": "sent", "SIMULATED": "simulated"}.get(_mail_status(result), "failed")})
    ok = result.get("delivered") or result.get("simulated")
    return {"success": True, "candidate": updated, "email": result,
            "message": f"Offer letter e-mailed to {cand['email']}." if ok else f"Offer recorded, but the e-mail could not be sent: {result.get('error')}"}


# ------------------------------------------------------------------ referrals
@router.get("/referrals")
async def referrals(user: dict = CurrentUser):
    return {"referrals": modules.get_referrals(user)}


@router.post("/referrals")
async def create_referral(
    resume: UploadFile = File(None),
    fullName: str = Form(""), email: str = Form(""), city: str = Form(""), experienceYears: str = Form(""),
    phone: str = Form(None), jobId: str = Form(None), relationship: str = Form(None), notes: str = Form(None),
    user: dict = CurrentUser,
):
    name, mail, city = fullName.strip(), email.strip(), city.strip()
    try:
        years = float(experienceYears)
    except ValueError:
        years = float("nan")
    if not name or not city or not mail:
        raise ApiError(400, "Name, email and city are required.")
    if not EMAIL_SIMPLE.match(mail):
        raise ApiError(400, "Please enter a valid email address.")
    if years != years or years < 0 or years > 60:
        raise ApiError(400, "Years of experience must be a number between 0 and 60.")
    if resume is None:
        raise ApiError(400, "Please attach the candidate's resume.")
    saved = await save_upload(resume, RESUMES, 5 * 1024 * 1024, "Resume must be 5 MB or smaller.",
                              {".pdf", ".doc", ".docx"}, "Resume must be a PDF, DOC or DOCX file.")
    job = store.jobOpenings.get(jobId) if jobId else None
    referral = modules.create_referral(user, {
        "fullName": name, "email": mail, "phone": phone.strip() if phone else None, "city": city,
        "experienceYears": int(years) if years.is_integer() else years, "jobId": job and job["_id"], "jobTitle": job and job.get("title"),
        "relationship": relationship.strip() if relationship else None, "notes": notes.strip() if notes else None,
        "resumeFileName": saved["originalName"], "storedFileName": saved["storedName"],
    })
    core.log_audit(user, "REFERRAL_SUBMITTED", "RECRUITMENT", "Referral", referral["_id"],
                   {"candidate": name, "city": city, "experienceYears": referral.get("experienceYears"), "job": (job or {}).get("title") or "General"})
    return JSONResponse({"success": True, "referral": {"_id": referral["_id"]}}, status_code=201)


@router.get("/referrals/{ref_id}/resume")
async def referral_resume(ref_id: str, user: dict = CurrentUser):
    r = store.referrals.get(ref_id)
    if not r or not r.get("storedFileName"):
        raise ApiError(404, "Resume not found.")
    if user["role"] != "ADMIN" and r.get("referredById") not in (user["_id"], user.get("employeeId")):
        raise ApiError(403, "Only HR or the referrer can view this resume.")
    path = await asyncio.to_thread(stored_path, RESUMES, r["storedFileName"])
    if not path:
        raise ApiError(404, "Resume file is missing on the server.")
    return FileResponse(path, filename=r.get("resumeFileName") or "resume.pdf")


@router.put("/referrals/{ref_id}/status")
async def referral_status(ref_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    status = body.get("status")
    if status not in ("SUBMITTED", "IN_REVIEW", "SHORTLISTED", "HIRED", "NOT_SELECTED"):
        raise ApiError(400, "Invalid referral status.")
    r = store.referrals.get(ref_id)
    if not r:
        raise ApiError(404, "Referral not found.")
    r["status"] = status
    return {"success": True}


@router.post("/referrals/{ref_id}/convert")
async def convert_referral(ref_id: str, user: dict = AdminUser):
    candidate = modules.convert_to_candidate(ref_id)
    if not candidate:
        raise ApiError(404, "Referral not found.")
    return {"success": True, "candidate": candidate}
