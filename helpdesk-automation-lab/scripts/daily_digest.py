#!/usr/bin/env python3
"""Combine ticket triage + onboarding plans into one morning digest.

This is the piece you would schedule (cron / Task Scheduler / GitHub
Actions) so the queue state is waiting in the inbox or chat at shift
start instead of someone remembering to check three systems.

Usage:
    python3 scripts/daily_digest.py sample-data/tickets.json \
        sample-data/new_hires.csv --now 2026-12-29T15:00:00Z

Exit codes match the other tools: 0 healthy, 1 attention needed, 2 bad input.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from automation_core import parse_timestamp  # noqa: E402
from onboarding_planner import build_plans, load_hires, load_taken_usernames  # noqa: E402
from ticket_triage import triage  # noqa: E402
import json  # noqa: E402


def build_digest(tickets: list[dict], hires: list[dict], taken: set[str],
                 now: datetime) -> tuple[str, bool]:
    report = triage(tickets, now)
    plans = build_plans(hires, taken)
    s = report["summary"]
    attention = bool(s["breached"] or s["at_risk"]
                     or any(p["warnings"] for p in plans))

    lines = [f"Help desk daily digest - {now.date().isoformat()}", ""]
    lines.append(f"Queue: {s['total']} open, {s['breached']} breached, "
                 f"{s['at_risk']} at risk "
                 f"(P1:{s['by_priority']['P1']} P2:{s['by_priority']['P2']} "
                 f"P3:{s['by_priority']['P3']} P4:{s['by_priority']['P4']})")
    for t in report["tickets"]:
        if t["sla_state"] != "ok":
            lines.append(f"  [{t['sla_state'].upper()}] {t['priority']} "
                          f"{t['id']} {t['subject']}")
    for group in s["duplicate_groups"]:
        lines.append(f"  Duplicates to merge: {', '.join(group)}")
    lines.append("")
    lines.append(f"Onboarding: {len(plans)} plan(s) awaiting approval")
    for plan in plans:
        flag = " (WARNINGS - review)" if plan["warnings"] else ""
        lines.append(f"  {plan['name']} -> {plan['username']} "
                     f"starts {plan['start_date'] or 'TBD'}{flag}")
    lines.append("")
    lines.append("Action needed today." if attention
                 else "No SLA risk or onboarding warnings. Queue is healthy.")
    return "\n".join(lines), attention


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tickets", help="JSON file of exported tickets")
    parser.add_argument("new_hires", help="CSV file of new hires from HR")
    parser.add_argument("--now", help="ISO-8601 'now' for reproducible runs")
    args = parser.parse_args(argv)

    try:
        tickets = json.loads(Path(args.tickets).read_text(encoding="utf-8"))
        hires_path = Path(args.new_hires)
        hires = load_hires(hires_path)
        taken = load_taken_usernames(hires_path)
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        digest, attention = build_digest(tickets, hires, taken, now)
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(digest)
    return 1 if attention else 0


if __name__ == "__main__":
    raise SystemExit(main())
