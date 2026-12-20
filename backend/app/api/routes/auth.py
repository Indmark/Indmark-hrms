from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.deps import invite_rate_limit, json_body, s
from app.core.config import settings
from app.core.errors import ApiError
from app.core.rbac import role_permissions
from app.core.security import create_token, get_current_user, hash_password, verify_password
from app.core.utils import now_iso, now_ms, rand_id, rand_int, today_utc
from app.db.store import store
from app.repositories import core
from app.services.invites import EMAIL_RE, PASSWORD_RE, check_setup_token, mask_email, revoke_active_tokens
from app.services.work_locations import DEFAULT_WORK_LOCATION

router = APIRouter(prefix="/auth", tags=["auth"])


def session_user(user: dict, employee=None, **override) -> dict:
    """The user object the frontend keeps after login."""
    if employee is None and user.get("employeeId"):
        employee = store.employees.get(user["employeeId"])
    out = {
        "id": user["_id"], "email": user["email"], "firstName": user.get("firstName"), "lastName": user.get("lastName"),
        "role": user["role"], "organizationId": user.get("organizationId"),
        "onboardingCompleted": user.get("onboardingCompleted"), "onboardingStep": user.get("onboardingStep"),
        "orgSetupCompleted": user.get("orgSetupCompleted") is not False,
        "orgSetupStep": user.get("orgSetupStep") if user.get("orgSetupStep") is not None else 4,
        "permissions": role_permissions(user["role"]),
    }
    out.update(override)
    if employee is not None:
        out["employee"] = employee
    return out


def token_response(user: dict, **override) -> dict:
    return {"accessToken": create_token(user), "tokenType": "bearer", "user": session_user(user, **override)}


@router.post("/login")
async def login(body: dict = Depends(json_body)):
    email = s(body.get("email")).strip().lower()
    password = s(body.get("password")).strip()
    if not email or not password:
        raise ApiError(400, "Email and password are required.")

    user = core.find_user_by_email(email)
    valid = verify_password(password, user.get("passwordHash", "")) if user else False
    if not valid and user:
        demo = core.demo_password(email)
        if demo and password == demo:
            user["passwordHash"] = hash_password(password)
            valid = True

    if user and user.get("passwordPending"):
        raise ApiError(403, "Your account is not activated yet. Please use the setup link sent to your email, or ask HR to resend it.")
    if not user or not valid:
        raise ApiError(401, "Invalid email or password.")
    if not user.get("isActive"):
        raise ApiError(403, "Account has been deactivated. Please contact HR.")

    core.log_audit(user, "USER_LOGIN", "AUTH", "User", user["_id"], {"onboardingCompleted": user.get("onboardingCompleted")})
    return token_response(user)


@router.get("/setup-link/{token}", dependencies=[Depends(invite_rate_limit)])
async def setup_link(token: str):
    check = check_setup_token(token)
    if not check["ok"]:
        return {"valid": False, "reason": check["reason"]}
    user = check["user"]
    return {"valid": True, "firstName": user.get("firstName"), "email": mask_email(user["email"]), "expiresAt": check["token"]["expiresAt"]}


@router.post("/setup-password", dependencies=[Depends(invite_rate_limit)])
async def setup_password(body: dict = Depends(json_body)):
    password = s(body.get("password")).strip()
    confirm = s(body.get("confirmPassword")).strip()
    check = check_setup_token(body.get("token"))
    if not check["ok"]:
        messages = {
            "EXPIRED": "This link has expired. Please ask HR to send you a new invite.",
            "USED": "This link has already been used. Please sign in with your password.",
            "REPLACED": "This link has been replaced by a newer invite. Please use the latest email.",
        }
        raise ApiError(400, messages.get(check["reason"], "This link is invalid."), reason=check["reason"])
    if not PASSWORD_RE.match(password):
        raise ApiError(400, "Password must be at least 8 characters and include a letter and a number.")
    if password != confirm:
        raise ApiError(400, "Passwords do not match.")

    now = now_iso()
    user = core.update_user(check["user"]["_id"], {"passwordHash": hash_password(password), "passwordPending": False, "passwordSetAt": now})
    check["token"]["usedAt"] = now
    revoke_active_tokens(user["_id"])
    core.log_audit(user, "PASSWORD_SET_VIA_INVITE", "AUTH", "User", user["_id"], {})
    return token_response(user)


@router.post("/signup")
async def signup(body: dict = Depends(json_body)):
    email, password = body.get("email"), body.get("password")
    first, last = body.get("firstName"), body.get("lastName")
    if not email or not password or not first or not last:
        raise ApiError(400, "All fields (email, password, firstName, lastName) are required.")
    if not EMAIL_RE.match(s(email)):
        raise ApiError(400, "Invalid email address format.")
    if len(s(password)) < 6:
        raise ApiError(400, "Password must be at least 6 characters.")
    clean = s(email).strip().lower()
    if core.find_user_by_email(clean):
        raise ApiError(409, "An account with this email already exists.")

    # Self sign-up always creates an employee account (the old server took the role from the request).
    user = core.create_user({
        "email": clean, "passwordHash": hash_password(s(password)), "firstName": s(first).strip(), "lastName": s(last).strip(),
        "role": "EMPLOYEE", "organizationId": next(iter(store.organizations), "org_zenith_hq"),
        "onboardingCompleted": False, "onboardingStep": 1, "isActive": True,
    })
    emp_id = f"emp_{now_ms()}"
    store.employees[emp_id] = {
        "_id": emp_id, "userId": user["_id"], "organizationId": user["organizationId"],
        "employeeCode": f"ZEN-{100 + rand_int(900)}", "firstName": user["firstName"], "lastName": user["lastName"],
        "gender": "Unspecified", "dob": "1995-01-01", "bloodGroup": "Unspecified", "personalEmail": clean, "workEmail": clean,
        "phone": "", "department": "Engineering & Technology", "designation": "Associate Engineer", "joiningDate": today_utc(),
        "employmentType": "FULL_TIME", "status": "PROBATION", "shift": "Standard General (09:00 - 18:00)",
        "location": DEFAULT_WORK_LOCATION,
    }
    user = core.update_user(user["_id"], {"employeeId": emp_id})
    core.log_audit(user, "USER_SIGNUP", "AUTH", "User", user["_id"], {"role": user["role"], "onboardingCompleted": False})
    return JSONResponse(token_response(user), status_code=201)


@router.post("/register-company")
async def register_company(body: dict = Depends(json_body)):
    first, last = s(body.get("firstName")).strip(), s(body.get("lastName")).strip()
    email, password = s(body.get("email")).strip().lower(), s(body.get("password"))
    company = s(body.get("companyName")).strip()
    if not first or not last or not email or not password or not company:
        raise ApiError(400, "firstName, lastName, email, password and companyName are required.")
    if not EMAIL_RE.match(email):
        raise ApiError(400, "Invalid email address format.")
    if len(password) < 8:
        raise ApiError(400, "Password must be at least 8 characters.")
    if len(company) < 2 or len(company) > 100:
        raise ApiError(400, "Company name must be between 2 and 100 characters.")
    if core.find_user_by_email(email):
        raise ApiError(409, "An account with this email already exists.")

    import re

    base = re.sub(r"[^A-Z0-9]", "", company.upper())[:6] or "ORG"
    used = {o.get("code") for o in store.organizations.values()}
    code, n = base, 1
    while code in used:
        n += 1
        code = f"{base}{n}"
    org_id = f"org_{now_ms()}_{rand_id(6)}"
    store.organizations[org_id] = {
        "_id": org_id, "name": company, "code": code, "domain": email.split("@")[1],
        "address": {"street": "", "city": "", "state": "", "country": "", "zipCode": ""},
        "contactEmail": email, "phone": "", "taxIdentificationNumber": "", "createdAt": now_iso(),
    }
    user = core.create_user({
        "email": email, "passwordHash": hash_password(password), "firstName": first, "lastName": last, "role": "ADMIN",
        "organizationId": org_id, "onboardingCompleted": True, "onboardingStep": 9, "orgSetupCompleted": False,
        "orgSetupStep": 1, "isActive": True,
    })
    core.log_audit(user, "USER_SIGNUP", "AUTH", "User", user["_id"], {"role": "ADMIN", "organizationId": org_id, "companyName": company})
    return JSONResponse(token_response(user, orgSetupCompleted=False, orgSetupStep=1), status_code=201)


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {"user": session_user(user)}


@router.post("/switch-role")
async def switch_role(body: dict = Depends(json_body)):
    """Demo helper: sign in as the demo admin or employee. Not available in production."""
    if settings.is_production:
        raise ApiError(404, "Not found.")
    target = body.get("targetRole")
    email = {"ADMIN": "admin@indmarkgroup.com", "EMPLOYEE": "employee@anusyuti.com"}.get(target, "admin@indmarkgroup.com")
    user = core.find_user_by_email(email)
    if not user:
        raise ApiError(404, f"Demo user for role {target} not found.")
    return token_response(user)
