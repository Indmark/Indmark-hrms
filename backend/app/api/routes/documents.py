from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app.api.deps import actor_label, json_body
from app.core.errors import ApiError
from app.core.security import AdminUser, CurrentUser
from app.core.utils import full_name, now_iso
from app.db.store import store
from app.repositories import core
from app.services.uploads import DOCUMENTS, format_bytes, save_upload, stored_path

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("")
async def list_documents(category: str = "", status: str = "", employeeId: str = "", user: dict = CurrentUser):
    docs = core.get_documents_for_user(user, category, status, employeeId)
    return {"total": len(docs), "documents": docs}


@router.post("")
async def upload_document(
    file: UploadFile = File(None),
    category: str = Form("IDENTITY"),
    title: str = Form(""),
    employeeId: str = Form(""),
    expiryDate: str = Form(None),
    fileName: str = Form(None),
    fileType: str = Form(None),
    fileSize: str = Form(None),
    user: dict = CurrentUser,
):
    if not title and file is not None and file.filename:
        title = Path(file.filename).stem
    if not title:
        raise ApiError(400, "Document title is required.")
    target_id = employeeId if user["role"] == "ADMIN" and employeeId else user.get("employeeId")
    if not target_id:
        raise ApiError(400, "Target employee record not identified.")
    emp = store.employees.get(target_id)
    if not emp:
        raise ApiError(404, "Target employee not found.")

    saved = await save_upload(file, DOCUMENTS, 25 * 1024 * 1024, "File too large. Maximum size is 25 MB.") if file is not None else None
    name = saved["originalName"] if saved else (fileName or "document_scan.pdf")
    is_admin = user["role"] == "ADMIN"
    data = {
        "employeeId": emp["_id"], "employeeName": full_name(emp), "employeeCode": emp.get("employeeCode"),
        "department": emp.get("department"), "category": category or "IDENTITY", "title": title, "fileName": name,
        "fileType": saved["contentType"] if saved else (fileType or "application/pdf"),
        "fileSize": format_bytes(saved["size"]) if saved else (fileSize or "1.5 MB"),
        "fileUrl": f"/api/documents/files/{saved['storedName']}" if saved else f"/api/documents/demo/{name}",
        "expiryDate": expiryDate, "uploadedBy": actor_label(user), "uploadedAt": now_iso(),
        "status": "VERIFIED" if is_admin else "PENDING",
        "verifiedBy": f"{user.get('firstName')} {user.get('lastName')}" if is_admin else None,
        "verifiedAt": now_iso() if is_admin else None,
    }
    doc = core.create_document({k: v for k, v in data.items() if v is not None})
    if saved:
        doc["storedFileName"] = saved["storedName"]
    core.log_audit(user, "DOCUMENT_UPLOADED", "DOCUMENTS", "Document", doc["_id"],
                   {"title": title, "category": doc["category"], "employeeCode": emp.get("employeeCode")})
    return JSONResponse({"success": True, "document": doc}, status_code=201)


def _can_access(doc: dict, user: dict) -> bool:
    return user["role"] == "ADMIN" or doc.get("employeeId") == user.get("employeeId")


@router.get("/{doc_id}/download")
async def download(doc_id: str, user: dict = CurrentUser):
    doc = store.documents.get(doc_id)
    if not doc or not _can_access(doc, user):
        raise ApiError(404, "Document record not found.")
    path = stored_path(DOCUMENTS, doc.get("storedFileName"))
    if path:
        return FileResponse(path, filename=doc.get("fileName"), media_type=doc.get("fileType") or None)
    content = (
        "%PDF-1.4\n% Indmark HRMS Document Vault\n"
        f"Document: {doc.get('title')}\nEmployee: {doc.get('employeeName')} ({doc.get('employeeCode')})\n"
        f"Department: {doc.get('department')}\nCategory: {doc.get('category')}\nStatus: {doc.get('status')}\n"
        f"Verified By: {doc.get('verifiedBy') or 'Pending'}\nTimestamp: {doc.get('uploadedAt')}\n"
    )
    return Response(content.encode("utf-8"), media_type=doc.get("fileType") or "application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{doc.get("fileName")}"'})


@router.post("/{doc_id}/verify")
async def verify(doc_id: str, user: dict = AdminUser):
    updated = core.update_document(doc_id, {"status": "VERIFIED", "verifiedBy": actor_label(user), "verifiedAt": now_iso()})
    if not updated:
        raise ApiError(404, "Document not found.")
    updated.pop("rejectionReason", None)
    core.log_audit(user, "DOCUMENT_VERIFIED", "DOCUMENTS", "Document", doc_id, {"title": updated.get("title")})
    return {"success": True, "document": updated}


@router.post("/{doc_id}/reject")
async def reject(doc_id: str, body: dict = Depends(json_body), user: dict = AdminUser):
    reason = body.get("reason")
    if not reason:
        raise ApiError(400, "Rejection reason is required.")
    updated = core.update_document(doc_id, {"status": "REJECTED", "rejectionReason": reason, "verifiedBy": actor_label(user), "verifiedAt": now_iso()})
    if not updated:
        raise ApiError(404, "Document not found.")
    core.log_audit(user, "DOCUMENT_REJECTED", "DOCUMENTS", "Document", doc_id, {"title": updated.get("title"), "reason": reason})
    return {"success": True, "document": updated}


@router.delete("/{doc_id}")
async def delete(doc_id: str, user: dict = CurrentUser):
    doc = store.documents.get(doc_id)
    if not doc:
        raise ApiError(404, "Document not found.")
    if not _can_access(doc, user):
        raise ApiError(403, "Unauthorized to delete this document.")
    path = stored_path(DOCUMENTS, doc.get("storedFileName"))
    if path:
        try:
            path.unlink()
        except OSError:
            pass
    store.documents.pop(doc_id, None)
    core.log_audit(user, "DOCUMENT_DELETED", "DOCUMENTS", "Document", doc_id, {"title": doc.get("title")})
    return {"success": True, "message": "Document deleted successfully."}
