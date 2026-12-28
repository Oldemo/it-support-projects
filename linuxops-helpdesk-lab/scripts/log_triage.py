#!/usr/bin/env python3
"""Triage a Linux auth/syslog-style log export, worst events first.

Help-desk habit applied to Linux logs: instead of reading a log top to
bottom, classify each line (failed sign-in, sudo use, service failure,
disk pressure, kernel error...) and print a severity-sorted summary with
counts, so the line that matters is read first. Read-only; works on an
exported file, no root or live host needed.

Usage:
    python3 log_triage.py /var/log/auth.log
    python3 log_triage.py sample-logs/auth-sample.log --min-severity HIGH
"""

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}

# (category, severity, pattern, plain-English reason)
RULES = [
    ("root-login", "CRITICAL",
     re.compile(r"Accepted .* for root\b|session opened for user root\b"),
     "Direct root sign-in/session — should be rare and explained"),
    ("failed-login", "HIGH",
     re.compile(r"Failed password|authentication failure|Invalid user"),
     "Failed sign-in attempt"),
    ("sudo-denied", "HIGH",
     re.compile(r"sudo:.*NOT in sudoers|sudo:.*command not allowed"),
     "User tried sudo without permission"),
    ("service-failed", "HIGH",
     re.compile(r"Failed to start|entered failed state|Main process exited.*status=[1-9]"),
     "A systemd service failed"),
    ("disk-pressure", "HIGH",
     re.compile(r"No space left on device|filesystem.*\b9[0-9]%|I/O error"),
     "Disk full or storage error"),
    ("sudo-use", "MEDIUM",
     re.compile(r"sudo:.*COMMAND="),
     "Sudo command executed (verify it was expected)"),
    ("account-change", "MEDIUM",
     re.compile(r"useradd|usermod|userdel|groupadd|password changed for"),
     "Account or group changed"),
    ("oom-killer", "CRITICAL",
     re.compile(r"Out of memory|oom-kill|Killed process"),
     "Kernel killed a process for memory pressure"),
    ("successful-login", "INFO",
     re.compile(r"Accepted (password|publickey) for"),
     "Successful sign-in"),
    ("service-started", "INFO",
     re.compile(r"Started .*\.service|session opened for user (?!root)"),
     "Service or user session started"),
]


@dataclass
class Event:
    severity: str
    category: str
    reason: str
    line: str


def classify(line: str) -> Event | None:
    """Return the highest-severity rule matching a line, or None."""
    matches = [
        Event(severity, category, reason, line.strip())
        for category, severity, pattern, reason in RULES
        if pattern.search(line)
    ]
    if not matches:
        return None
    return min(matches, key=lambda e: SEVERITY_ORDER[e.severity])


def triage(lines) -> list[Event]:
    events = [e for e in (classify(line) for line in lines) if e]
    # Stable sort: severity first, original log order within a severity.
    return sorted(events, key=lambda e: SEVERITY_ORDER[e.severity])


def repeated_failures(events: list[Event], threshold: int = 5) -> list[str]:
    """Flag source IPs / users with many failed sign-ins (brute-force sign)."""
    sources = Counter()
    for event in events:
        if event.category != "failed-login":
            continue
        ip = re.search(r"from (\d{1,3}(?:\.\d{1,3}){3})", event.line)
        user = re.search(r"for (?:invalid user )?(\S+) from", event.line)
        key = (user.group(1) if user else "?", ip.group(1) if ip else "?")
        sources[key] += 1
    return [
        f"{count} failed sign-ins for user '{user}' from {ip} — possible brute force"
        for (user, ip), count in sources.most_common()
        if count >= threshold
    ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logfile", help="Path to a log export to triage")
    parser.add_argument(
        "--min-severity", default="INFO", choices=list(SEVERITY_ORDER),
        help="Only show events at or above this severity (default INFO)",
    )
    args = parser.parse_args(argv)

    try:
        with open(args.logfile, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        print(f"Cannot read {args.logfile}: {exc}", file=sys.stderr)
        return 2

    events = triage(lines)
    counts = Counter(e.severity for e in events)
    cutoff = SEVERITY_ORDER[args.min_severity]
    shown = [e for e in events if SEVERITY_ORDER[e.severity] <= cutoff]

    print(f"Triaged {len(lines)} lines from {args.logfile}: "
          f"{len(events)} notable event(s)")
    print("Counts: " + ", ".join(
        f"{sev} {counts.get(sev, 0)}" for sev in SEVERITY_ORDER))
    print()
    for event in shown:
        print(f"[{event.severity}] {event.category} — {event.reason}")
        print(f"    {event.line}")

    alerts = repeated_failures(events)
    if alerts:
        print()
        print("Patterns worth a ticket:")
        for alert in alerts:
            print(f"  ! {alert}")

    # Non-zero exit when something needs attention, so this can gate a cron job.
    return 1 if counts.get("CRITICAL") or counts.get("HIGH") else 0


if __name__ == "__main__":
    raise SystemExit(main())
