"""Shared, dependency-free helpers for the help-desk automation lab.

Everything in this lab is dry-run by design: the scripts read exported
ticket / new-hire data and produce plans and reports. They never connect
to Active Directory, Microsoft 365, or a ticketing system, so they are
safe to run anywhere and easy to explain in an interview.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Ticket classification
# ---------------------------------------------------------------------------

# Ordered: the first matching category wins, so put specific, high-impact
# patterns (security, outages) before generic ones (how-to questions).
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("security", ("phishing", "suspicious email", "malware", "virus",
                  "compromised", "ransomware", "mfa prompt i didn't")),
    ("account-access", ("locked out", "lockout", "password reset",
                        "forgot password", "mfa", "authenticator",
                        "can't sign in", "cannot sign in", "login")),
    ("network", ("vpn", "wi-fi", "wifi", "no internet", "network",
                 "dns", "dhcp", "ethernet")),
    ("email-collaboration", ("outlook", "teams", "onedrive", "sharepoint",
                             "shared mailbox", "calendar invite")),
    ("hardware", ("printer", "monitor", "docking station", "laptop won't",
                  "battery", "keyboard", "headset")),
    ("software", ("install", "update failed", "application error",
                  "crashes", "blue screen", "bsod")),
]

URGENCY_WORDS = ("urgent", "asap", "down", "outage", "everyone",
                 "whole team", "executive", "ceo", "deadline today")

# SLA targets in hours, keyed by priority. Mirrors a typical Tier 1 queue:
# P1 same-hour response, P4 next-business-day.
SLA_HOURS = {"P1": 1, "P2": 4, "P3": 8, "P4": 24}


def classify_ticket(subject: str, description: str = "") -> str:
    """Return a category for a ticket from its text (first rule wins)."""
    text = f"{subject} {description}".lower()
    for category, keywords in CATEGORY_RULES:
        if any(keyword in text for keyword in keywords):
            return category
    return "general"


def assign_priority(subject: str, description: str, category: str,
                    requester_vip: bool = False) -> str:
    """Assign P1-P4. Security and multi-user impact outrank everything."""
    text = f"{subject} {description}".lower()
    multi_user = any(w in text for w in ("everyone", "whole team", "outage",
                                         "all users", "entire office"))
    urgent = any(word in text for word in URGENCY_WORDS)
    if category == "security" and ("compromised" in text or "ransomware" in text):
        return "P1"
    if multi_user:
        return "P1"
    if category == "security" or urgent or requester_vip:
        return "P2"
    if category in ("account-access", "network"):
        return "P3"  # user is blocked, but it is one person
    return "P4"


def sla_due(created_at: datetime, priority: str) -> datetime:
    return created_at + timedelta(hours=SLA_HOURS[priority])


def sla_state(created_at: datetime, priority: str, now: datetime) -> str:
    """'breached', 'at-risk' (less than 25% of the window left), or 'ok'."""
    due = sla_due(created_at, priority)
    if now >= due:
        return "breached"
    window = timedelta(hours=SLA_HOURS[priority])
    if due - now <= window * 0.25:
        return "at-risk"
    return "ok"


def find_duplicates(tickets: list[dict]) -> list[list[str]]:
    """Group ticket IDs that look like duplicates (same requester + category
    + near-identical subject). Returns only groups of 2+."""
    buckets: dict[tuple[str, str, str], list[str]] = {}
    for ticket in tickets:
        normalized = re.sub(r"[^a-z0-9 ]", "", ticket["subject"].lower())
        normalized = re.sub(r"\s+", " ", normalized).strip()
        key = (ticket["requester"].lower(), ticket["category"], normalized)
        buckets.setdefault(key, []).append(ticket["id"])
    return [ids for ids in buckets.values() if len(ids) > 1]


# ---------------------------------------------------------------------------
# New-hire onboarding plans
# ---------------------------------------------------------------------------

DEPARTMENT_GROUPS = {
    "sales": ["SG-AllStaff", "SG-Sales", "DL-Sales"],
    "hr": ["SG-AllStaff", "SG-HR", "DL-HR"],
    "finance": ["SG-AllStaff", "SG-Finance", "DL-Finance"],
    "operations": ["SG-AllStaff", "SG-Operations", "DL-Operations"],
    "it": ["SG-AllStaff", "SG-HelpDesk", "DL-IT"],
}


def suggest_username(first_name: str, last_name: str,
                     taken: set[str] | None = None) -> str:
    """firstinitial+lastname, ASCII-folded; append a number if taken."""
    def clean(value: str) -> str:
        folded = unicodedata.normalize("NFKD", value)
        ascii_only = folded.encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z]", "", ascii_only.lower())

    base = f"{clean(first_name)[:1]}{clean(last_name)}"
    if not base:
        raise ValueError("name produces an empty username")
    taken = {name.lower() for name in (taken or set())}
    candidate, suffix = base, 2
    while candidate in taken:
        candidate = f"{base}{suffix}"
        suffix += 1
    return candidate


def onboarding_plan(hire: dict, taken_usernames: set[str] | None = None) -> dict:
    """Build a dry-run provisioning checklist for one new hire.

    The plan is a review artifact: a human approves it before anyone
    creates accounts, which is how automation should work around identity.
    """
    department = hire["department"].strip().lower()
    groups = DEPARTMENT_GROUPS.get(department, ["SG-AllStaff"])
    username = suggest_username(hire["first_name"], hire["last_name"],
                                taken_usernames)
    steps = [
        f"Create Entra ID / AD account '{username}' (disabled until start date)",
        "Assign Microsoft 365 license (Business Premium)",
        "Add to security groups: " + ", ".join(groups),
        "Enforce MFA registration at first sign-in (Conditional Access)",
        "Enroll device in Intune; apply Windows compliance baseline",
        "Issue laptop + headset; record asset tag in inventory",
        "Send welcome email with first-day sign-in instructions",
        "Schedule day-7 check-in ticket to confirm access works",
    ]
    if hire.get("manager"):
        steps.insert(1, f"Confirm manager '{hire['manager']}' for approvals")
    warnings = []
    if department not in DEPARTMENT_GROUPS:
        warnings.append(
            f"Unknown department '{hire['department']}': only SG-AllStaff "
            "assigned - confirm groups with HR before provisioning.")
    return {
        "name": f"{hire['first_name']} {hire['last_name']}",
        "username": username,
        "department": hire["department"],
        "start_date": hire.get("start_date", ""),
        "groups": groups,
        "steps": steps,
        "warnings": warnings,
        "dry_run": True,
    }


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp; naive values are treated as UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
