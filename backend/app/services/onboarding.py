"""Onboarding submissions (8-section flow) and their link to Document Management."""
from typing import Optional

from app.core.utils import now_iso, now_ms, rand_int
from app.db.store import store
from app.repositories import core

TOTAL_STEPS = 8
STEP_KEYS = {1: "core", 2: "emergencyDetails", 4: "banking", 5: "pfEsi", 6: "incomeTax", 7: "insuranceNominee"}
REQUIRED_KEYS = ["core", "emergencyDetails", "banking", "pfEsi", "incomeTax", "insuranceNominee"]
DOC_CATEGORY_MAP = {"IDENTITY": "IDENTITY", "TAX": "TAX", "EDUCATION": "EDUCATION", "EMPLOYMENT": "EMPLOYMENT", "BANKING": "EMPLOYMENT", "SIGNATURE": "LEGAL"}


def find_submission_by_user(user_id: str) -> Optional[dict]:
    return next((s for s in core.get_onboarding_submissions() if s.get("userId") == user_id), None)


def ensure_submission(user: dict, emp: Optional[dict] = None) -> dict:
    sub = find_submission_by_user(user["_id"])
    if sub:
        return sub
    now = now_iso()
    sub_id = f"sub_{now_ms()}_{rand_int(1000)}"
    emp = emp or {}
    sub = {
        "_id": sub_id, "userId": user["_id"], "employeeId": emp.get("_id", ""), "employeeCode": emp.get("employeeCode", ""),
        "employeeName": f"{user.get('firstName')} {user.get('lastName')}", "department": emp.get("department", ""),
        "designation": emp.get("designation", ""), "workEmail": user["email"], "personalEmail": emp.get("personalEmail", ""),
        "phone": emp.get("phone", ""), "currentStep": 1, "totalSteps": TOTAL_STEPS, "status": "IN_PROGRESS",
        "sectionsData": {}, "documents": [], "policyAcknowledgements": [], "createdAt": now, "updatedAt": now,
    }
    store.onboardingSubmissions[sub_id] = sub
    return sub


def sync_docs_to_repository(sub: dict, status: str, reason: Optional[str] = None, verified_by: Optional[str] = None) -> None:
    """Mirror a submission's documents into Document Management with the same status."""
    emp = store.employees.get(sub.get("employeeId") or "")
    if not emp:
        return
    now = now_iso()
    mapped = "REVISION_REQUESTED" if status == "REJECTED" else status
    patch = {
        "status": mapped,
        "rejectionReason": reason if mapped in ("REJECTED", "REVISION_REQUESTED") else None,
        "verifiedBy": None if mapped == "PENDING" else verified_by,
        "verifiedAt": None if mapped == "PENDING" else now,
    }
    for d in sub.get("documents") or []:
        repo_id = f"onb_{d.get('id')}"
        if repo_id in store.documents:
            doc = store.documents[repo_id]
            for k, v in patch.items():
                if v is None:
                    doc.pop(k, None)
                else:
                    doc[k] = v
        else:
            doc = {
                "_id": repo_id, "employeeId": emp["_id"], "employeeName": f"{emp.get('firstName')} {emp.get('lastName')}",
                "employeeCode": emp.get("employeeCode"), "department": emp.get("department"),
                "category": DOC_CATEGORY_MAP.get(d.get("category"), "EMPLOYMENT"), "title": d.get("documentName") or "Onboarding Document",
                "fileName": d.get("fileName") or "document", "fileType": d.get("fileType") or "", "fileSize": d.get("fileSize") or "",
                "fileUrl": f"/api/documents/demo/{d.get('fileName') or 'document'}",
                "uploadedBy": f"{sub.get('employeeName') or emp.get('firstName')} (Onboarding)", "uploadedAt": d.get("uploadedAt") or now,
                "onboardingDocId": d.get("id"),
                **{k: v for k, v in patch.items() if v is not None},
            }
            store.documents[repo_id] = doc
