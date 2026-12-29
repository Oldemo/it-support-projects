#!/usr/bin/env python3
"""Turn an HR new-hire CSV export into dry-run provisioning checklists.

Usage:
    python3 scripts/onboarding_planner.py sample-data/new_hires.csv
    python3 scripts/onboarding_planner.py new_hires.csv --json

CSV columns: first_name,last_name,department,start_date,manager
Optional: existing_usernames.txt next to the CSV (one per line) is used to
avoid username collisions. Nothing is created anywhere: the output is a
plan a human reviews and approves before provisioning - identity changes
should never be fully unattended.

Exit codes: 0 = clean plans, 1 = warnings need human review, 2 = bad input.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from automation_core import onboarding_plan  # noqa: E402

REQUIRED_COLUMNS = {"first_name", "last_name", "department"}


def load_hires(csv_path: Path) -> list[dict]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(
                {name.strip() for name in reader.fieldnames}):
            raise ValueError(
                f"CSV must contain columns: {sorted(REQUIRED_COLUMNS)}")
        return [{k.strip(): (v or "").strip() for k, v in row.items()}
                for row in reader if any((v or "").strip() for v in row.values())]


def load_taken_usernames(csv_path: Path) -> set[str]:
    sidecar = csv_path.with_name("existing_usernames.txt")
    if not sidecar.exists():
        return set()
    return {line.strip().lower()
            for line in sidecar.read_text(encoding="utf-8").splitlines()
            if line.strip()}


def build_plans(hires: list[dict], taken: set[str]) -> list[dict]:
    plans = []
    for hire in hires:
        plan = onboarding_plan(hire, taken)
        taken.add(plan["username"])  # two same-name hires in one batch
        plans.append(plan)
    return plans


def render_text(plans: list[dict]) -> str:
    lines = [f"Onboarding plans (dry run): {len(plans)} new hire(s)", ""]
    for plan in plans:
        lines.append(f"{plan['name']} -> {plan['username']} "
                     f"({plan['department']}, starts {plan['start_date'] or 'TBD'})")
        lines.extend(f"  [ ] {step}" for step in plan["steps"])
        lines.extend(f"  WARNING: {warning}" for warning in plan["warnings"])
        lines.append("")
    return "\n".join(lines).rstrip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="CSV file of new hires from HR")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)

    csv_path = Path(args.input)
    try:
        plans = build_plans(load_hires(csv_path), load_taken_usernames(csv_path))
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(plans, indent=2) if args.json else render_text(plans))
    return 1 if any(plan["warnings"] for plan in plans) else 0


if __name__ == "__main__":
    raise SystemExit(main())
