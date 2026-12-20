"""
In-memory data store.

Every collection lives in memory as a dict (keyed by id, in insertion order) or a list.
`db.persistence` loads them at start-up and saves changed documents after each write
request, to data/hrms_store.json and, when configured, to MongoDB.
"""
import json
from dataclasses import dataclass
from typing import Any, Dict, List

from app.core.config import APP_DIR

SEED_FILE = APP_DIR / "db" / "seed_data.json"


@dataclass(frozen=True)
class Collection:
    name: str
    kind: str  # "map" | "list"
    newest_first: bool = False  # lists only: new items are inserted at index 0
    persisted: bool = True


COLLECTIONS: List[Collection] = [
    # core
    Collection("users", "map"),
    Collection("employees", "map"),
    Collection("organizations", "map"),
    Collection("departments", "map"),
    Collection("designations", "map"),
    Collection("locations", "map"),
    Collection("onboardingSubmissions", "map"),
    Collection("passwordSetupTokens", "map"),
    Collection("documents", "map"),
    Collection("shifts", "map"),
    Collection("attendanceRecords", "map"),
    Collection("lifecycleEvents", "list", newest_first=True),
    Collection("auditLogs", "list", newest_first=True),
    Collection("notifications", "list", newest_first=True),
    # modules
    Collection("leaveBalances", "map"),
    Collection("leaveRequests", "map"),
    Collection("expenseClaims", "map"),
    Collection("payslips", "map"),
    Collection("taxDeclarations", "map"),
    Collection("policies", "map"),
    Collection("policyAcknowledgements", "list"),
    Collection("poshCases", "map"),
    Collection("holidays", "map"),
    Collection("announcements", "map"),
    Collection("performanceReviews", "map"),
    Collection("jobOpenings", "map"),
    Collection("jobCandidates", "map"),
    Collection("requirements", "map"),
    Collection("referrals", "map"),
    Collection("assets", "map"),
    Collection("hrRequests", "map"),
    Collection("fullFinalSettlements", "map"),
    Collection("letterTemplates", "map"),
    Collection("insuranceEnrollments", "map"),
    Collection("insuranceClaims", "map"),
    Collection("wageRegisters", "map"),  # daily-rated workers: monthly attendance + wage sheet
]

# Reference data kept as a single object, reset from the seed on every start.
OBJECTS = ["insurancePolicy", "form24QData", "form24QDataQ1"]


class Store:
    def __init__(self) -> None:
        for c in COLLECTIONS:
            setattr(self, c.name, {} if c.kind == "map" else [])
        for name in OBJECTS:
            setattr(self, name, {})

    # typed accessors used throughout the code
    users: Dict[str, dict]
    employees: Dict[str, dict]
    organizations: Dict[str, dict]
    departments: Dict[str, dict]
    designations: Dict[str, dict]
    locations: Dict[str, dict]
    onboardingSubmissions: Dict[str, dict]
    passwordSetupTokens: Dict[str, dict]
    documents: Dict[str, dict]
    shifts: Dict[str, dict]
    attendanceRecords: Dict[str, dict]
    lifecycleEvents: List[dict]
    auditLogs: List[dict]
    notifications: List[dict]
    leaveBalances: Dict[str, dict]
    leaveRequests: Dict[str, dict]
    expenseClaims: Dict[str, dict]
    payslips: Dict[str, dict]
    taxDeclarations: Dict[str, dict]
    policies: Dict[str, dict]
    policyAcknowledgements: List[dict]
    poshCases: Dict[str, dict]
    holidays: Dict[str, dict]
    announcements: Dict[str, dict]
    performanceReviews: Dict[str, dict]
    jobOpenings: Dict[str, dict]
    jobCandidates: Dict[str, dict]
    requirements: Dict[str, dict]
    referrals: Dict[str, dict]
    assets: Dict[str, dict]
    hrRequests: Dict[str, dict]
    fullFinalSettlements: Dict[str, dict]
    letterTemplates: Dict[str, dict]
    insuranceEnrollments: Dict[str, dict]
    insuranceClaims: Dict[str, dict]
    wageRegisters: Dict[str, dict]
    insurancePolicy: Dict[str, Any]
    form24QData: Dict[str, Any]
    form24QDataQ1: Dict[str, Any]

    def container(self, name: str):
        return getattr(self, name)

    def load_seed(self) -> None:
        """Demo / starting data, used for anything not found in saved data."""
        seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
        parts = {**seed["core"], **seed["modules"], "passwordSetupTokens": seed["passwordSetupTokens"]}
        for name, entry in parts.items():
            if not hasattr(self, name):
                continue
            if entry["kind"] == "map":
                setattr(self, name, {item["key"]: item["value"] for item in entry["items"]})
            elif entry["kind"] == "list":
                setattr(self, name, list(entry["items"]))
            else:
                setattr(self, name, entry["value"])


store = Store()
