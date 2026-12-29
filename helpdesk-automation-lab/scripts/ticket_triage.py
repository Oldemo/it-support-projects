#!/usr/bin/env python3
"""Triage an exported ticket queue: classify, prioritize, flag SLA risk.

Usage:
    python3 scripts/ticket_triage.py sample-data/tickets.json
    python3 scripts/ticket_triage.py tickets.json --now 2026-12-29T15:00:00Z
    python3 scripts/ticket_triage.py tickets.json --json

Input: a JSON list of tickets with id, requester, subject, created_at
(ISO-8601) and optional description / requester_vip. Read-only: nothing
is written back to any ticketing system.

Exit codes: 0 = queue healthy, 1 = breached/at-risk tickets found,
2 = bad input. That convention lets cron or a scheduler react without
parsing the report text.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from automation_core import (assign_priority, classify_ticket,  # noqa: E402
                             find_duplicates, parse_timestamp, sla_due,
                             sla_state)

PRIORITY_ORDER = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
STATE_ORDER = {"breached": 0, "at-risk": 1, "ok": 2}


def triage(tickets: list[dict], now: datetime) -> dict:
    enriched = []
    for ticket in tickets:
        category = classify_ticket(ticket["subject"],
                                   ticket.get("description", ""))
        priority = assign_priority(ticket["subject"],
                                   ticket.get("description", ""), category,
                                   bool(ticket.get("requester_vip")))
        created = parse_timestamp(ticket["created_at"])
        enriched.append({
            "id": ticket["id"],
            "requester": ticket["requester"],
            "subject": ticket["subject"],
            "category": category,
            "priority": priority,
            "sla_due": sla_due(created, priority).isoformat(),
            "sla_state": sla_state(created, priority, now),
        })
    enriched.sort(key=lambda t: (STATE_ORDER[t["sla_state"]],
                                 PRIORITY_ORDER[t["priority"]], t["sla_due"]))
    summary = {
        "total": len(enriched),
        "breached": sum(1 for t in enriched if t["sla_state"] == "breached"),
        "at_risk": sum(1 for t in enriched if t["sla_state"] == "at-risk"),
        "by_priority": {p: sum(1 for t in enriched if t["priority"] == p)
                        for p in ("P1", "P2", "P3", "P4")},
        "duplicate_groups": find_duplicates(enriched),
    }
    return {"summary": summary, "tickets": enriched}


def render_text(report: dict) -> str:
    s = report["summary"]
    lines = [
        "Ticket queue triage",
        f"  total {s['total']} | breached {s['breached']} | "
        f"at-risk {s['at_risk']} | " +
        " ".join(f"{p}:{n}" for p, n in s["by_priority"].items()),
        "",
    ]
    for t in report["tickets"]:
        lines.append(f"[{t['sla_state'].upper():8}] {t['priority']} "
                     f"{t['category']:20} {t['id']}  {t['subject']} "
                     f"(due {t['sla_due']})")
    for group in s["duplicate_groups"]:
        lines.append(f"Possible duplicates: {', '.join(group)} "
                     "- merge before working both.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file of exported tickets")
    parser.add_argument("--now", help="ISO-8601 'now' for reproducible runs")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)

    try:
        tickets = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(tickets, list):
            raise ValueError("input must be a JSON list of tickets")
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        report = triage(tickets, now)
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2) if args.json else render_text(report))
    return 1 if report["summary"]["breached"] or report["summary"]["at_risk"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
