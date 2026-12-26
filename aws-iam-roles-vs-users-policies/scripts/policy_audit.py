#!/usr/bin/env python3
"""Audit IAM policy JSON files for common least-privilege mistakes.

Checks (deliberately simple and explainable):
  1. No Allow statement grants Action "*" or a whole service ("s3:*").
  2. No Allow statement pairs a write-like action with Resource "*".
     Read-only Describe/List/Get actions often cannot be resource-scoped
     in AWS, so those are allowed on "*" but reported as notes.
  3. A deny-without-MFA statement exists somewhere in the set
     (aws:MultiFactorAuthPresent condition on a Deny).
  4. Every statement has a Sid, so CloudTrail/console review stays readable.

Usage: python3 scripts/policy_audit.py policies/
Exit code 0 = clean, 1 = findings.
"""

import json
import sys
from pathlib import Path

READ_ONLY_PREFIXES = ("Describe", "List", "Get", "Head", "Filter")


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def is_read_only(action: str) -> bool:
    verb = action.split(":", 1)[-1]
    return verb.startswith(READ_ONLY_PREFIXES)


def audit_policy(name: str, policy: dict) -> tuple[list[str], list[str], bool]:
    """Return (errors, notes, has_mfa_deny)."""
    errors, notes = [], []
    has_mfa_deny = False
    for stmt in policy.get("Statement", []):
        sid = stmt.get("Sid", "<missing Sid>")
        if "Sid" not in stmt:
            errors.append(f"{name}: statement without a Sid")
        actions = as_list(stmt.get("Action"))
        resources = as_list(stmt.get("Resource"))
        if stmt.get("Effect") == "Deny":
            condition = json.dumps(stmt.get("Condition", {}))
            if "MultiFactorAuthPresent" in condition:
                has_mfa_deny = True
            continue
        for action in actions:
            if action == "*" or action.endswith(":*"):
                errors.append(f"{name} [{sid}]: wildcard action '{action}'")
        if "*" in resources:
            write_actions = [a for a in actions if not is_read_only(a)]
            if write_actions:
                errors.append(
                    f"{name} [{sid}]: write action(s) {write_actions} on Resource '*'"
                )
            elif actions:
                notes.append(
                    f"{name} [{sid}]: read-only actions on '*' "
                    "(normal for Describe/List APIs that cannot be scoped)"
                )
    return errors, notes, has_mfa_deny


def main(argv: list[str]) -> int:
    target = Path(argv[1]) if len(argv) > 1 else Path("policies")
    files = sorted(target.glob("*.json")) if target.is_dir() else [target]
    if not files:
        print(f"No policy JSON found at {target}")
        return 1
    all_errors, all_notes, mfa_gate = [], [], False
    for path in files:
        policy = json.loads(path.read_text())
        errors, notes, has_mfa_deny = audit_policy(path.name, policy)
        all_errors += errors
        all_notes += notes
        mfa_gate = mfa_gate or has_mfa_deny
    if not mfa_gate:
        all_errors.append("policy set: no Deny statement gated on MFA presence")
    for note in all_notes:
        print(f"NOTE  {note}")
    for error in all_errors:
        print(f"ERROR {error}")
    if all_errors:
        print(f"\n{len(all_errors)} finding(s) across {len(files)} policies.")
        return 1
    print(f"\nClean: {len(files)} policies, no wildcard grants, MFA gate present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
