"""Roles and permissions (same matrix as the original server/rbac.ts)."""
from enum import Enum
from typing import Dict, Set

class Role(str, Enum):
    ADMIN = "ADMIN"
    EMPLOYEE = "EMPLOYEE"

class Permission(str, Enum):
    # Employee Management
    EMPLOYEE_VIEW_ALL = "employee:view_all"
    EMPLOYEE_VIEW_TEAM = "employee:view_team"
    EMPLOYEE_VIEW_SELF = "employee:view_self"
    EMPLOYEE_CREATE = "employee:create"
    EMPLOYEE_EDIT_ALL = "employee:edit_all"
    EMPLOYEE_EDIT_HR = "employee:edit_hr"
    EMPLOYEE_EDIT_SELF = "employee:edit_self"
    EMPLOYEE_DELETE = "employee:delete"
    EMPLOYEE_DEACTIVATE = "employee:deactivate"

    # Organization & Settings
    ORG_CONFIG = "org:configure"
    DEPARTMENT_MANAGE = "department:manage"
    DESIGNATION_MANAGE = "designation:manage"
    LOCATION_MANAGE = "location:manage"

    # Policies
    POLICY_CREATE = "policy:create"
    POLICY_EDIT = "policy:edit"
    POLICY_DELETE = "policy:delete"
    POLICY_VIEW = "policy:view"
    POLICY_ACKNOWLEDGE = "policy:acknowledge"

    # Attendance & Working Hours
    ATTENDANCE_CHECKIN_OUT = "attendance:checkin_out"
    ATTENDANCE_VIEW_SELF = "attendance:view_self"
    ATTENDANCE_VIEW_TEAM = "attendance:view_team"
    ATTENDANCE_VIEW_ALL = "attendance:view_all"
    ATTENDANCE_MANAGE = "attendance:manage"

    # Leave Management
    LEAVE_APPLY = "leave:apply"
    LEAVE_VIEW_SELF = "leave:view_self"
    LEAVE_VIEW_TEAM = "leave:view_team"
    LEAVE_VIEW_ALL = "leave:view_all"
    LEAVE_APPROVE_TEAM = "leave:approve_team"
    LEAVE_APPROVE_ALL = "leave:approve_all"
    LEAVE_CONFIG = "leave:configure"

    # Expense Management
    EXPENSE_APPLY = "expense:apply"
    EXPENSE_VIEW_SELF = "expense:view_self"
    EXPENSE_VIEW_TEAM = "expense:view_team"
    EXPENSE_VIEW_ALL = "expense:view_all"
    EXPENSE_APPROVE_TEAM = "expense:approve_team"
    EXPENSE_APPROVE_ALL = "expense:approve_all"
    EXPENSE_CONFIG = "expense:configure"

    # Payroll & Tax
    PAYROLL_VIEW_SELF = "payroll:view_self"
    PAYROLL_VIEW_ALL = "payroll:view_all"
    PAYROLL_PROCESS = "payroll:process"
    PAYROLL_CONFIG = "payroll:configure"
    TAX_VIEW_SELF = "tax:view_self"
    TAX_MANAGE_ALL = "tax:manage_all"
    FORM16_VIEW_SELF = "form16:view_self"
    FORM16_GENERATE = "form16:generate"

    # Documents & HR Letters
    DOCUMENT_VIEW_SELF = "document:view_self"
    DOCUMENT_VIEW_ALL = "document:view_all"
    DOCUMENT_VERIFY = "document:verify"
    DOCUMENT_GENERATE_LETTERS = "document:generate_letters"

    # POSH & Compliance
    POSH_VIEW_CASES = "posh:view_cases"
    POSH_MANAGE = "posh:manage"

    # AI Assistant
    AI_USE = "ai:use"
    AI_CONFIG = "ai:configure"

    # Audit & Reports
    AUDIT_VIEW = "audit:view"
    REPORT_VIEW_ALL = "report:view_all"
    REPORT_VIEW_TEAM = "report:view_team"
    REPORT_VIEW_SELF = "report:view_self"

ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.ADMIN: {perm for perm in Permission},
    
    Role.EMPLOYEE: {
        Permission.EMPLOYEE_VIEW_SELF,
        Permission.EMPLOYEE_EDIT_SELF,
        Permission.ATTENDANCE_CHECKIN_OUT,
        Permission.ATTENDANCE_VIEW_SELF,
        Permission.LEAVE_APPLY,
        Permission.LEAVE_VIEW_SELF,
        Permission.EXPENSE_APPLY,
        Permission.EXPENSE_VIEW_SELF,
        Permission.PAYROLL_VIEW_SELF,
        Permission.TAX_VIEW_SELF,
        Permission.FORM16_VIEW_SELF,
        Permission.DOCUMENT_VIEW_SELF,
        Permission.POLICY_VIEW,
        Permission.POLICY_ACKNOWLEDGE,
        Permission.AI_USE,
        Permission.REPORT_VIEW_SELF,
    },
}

def has_permission(role: str, permission: str) -> bool:
    try:
        return Permission(permission) in ROLE_PERMISSIONS.get(Role(role), set())
    except ValueError:
        return False


def role_permissions(role: str) -> list:
    """The role's permission strings, in declaration order (sent to the frontend)."""
    try:
        allowed = ROLE_PERMISSIONS.get(Role(role), set())
    except ValueError:
        return []
    return [p.value for p in Permission if p in allowed]
