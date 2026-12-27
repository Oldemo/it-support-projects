#!/usr/bin/env python3
"""Triage CloudTrail events the way a support tech reads a ticket queue.

CloudTrail answers "who did what, when, from where, and did it work?"
This script reads an exported event file (the {"Records": [...]} shape
CloudTrail writes to S3, or a plain JSON list) and sorts events into
CRITICAL / HIGH / MEDIUM / INFO with a one-line reason for each, so the
first thing you look at is the first thing that matters.

No AWS calls, no credentials: it only reads a local JSON file, which
makes it safe to run against sample data or an export from your account.

Usage:
    python3 scripts/cloudtrail_event_triage.py sample-events/events.json
    python3 scripts/cloudtrail_event_triage.py events.json --json
    python3 scripts/cloudtrail_event_triage.py events.json --min-severity HIGH
"""

import argparse
import json
import sys
from collections import Counter

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "INFO": 3}

# Events that change who is allowed to do what. In support terms: someone
# edited the permissions, so verify it was approved before anything else.
IAM_PERMISSION_EVENTS = {
    "AttachUserPolicy",
    "AttachRolePolicy",
    "DetachUserPolicy",
    "DetachRolePolicy",
    "PutUserPolicy",
    "PutRolePolicy",
    "CreatePolicy",
    "DeletePolicy",
    "CreateUser",
    "CreateAccessKey",
    "UpdateAssumeRolePolicy",
}

# Turning off the audit trail is the one event you never want to miss:
# everything after it would be invisible.
TRAIL_TAMPER_EVENTS = {"StopLogging", "DeleteTrail", "UpdateTrail"}


def actor_of(event):
    """Best human-readable identity for an event."""
    identity = event.get("userIdentity") or {}
    if identity.get("type") == "Root":
        return "root"
    arn = identity.get("arn") or ""
    if arn:
        return arn.rsplit("/", 1)[-1]
    return identity.get("userName") or identity.get("principalId") or "unknown"


def opens_to_the_internet(event):
    """True if a security-group change added a 0.0.0.0/0 or ::/0 rule."""
    params = event.get("requestParameters") or {}
    permissions = (params.get("ipPermissions") or {}).get("items") or []
    for permission in permissions:
        for rng in (permission.get("ipRanges") or {}).get("items") or []:
            if rng.get("cidrIp") == "0.0.0.0/0":
                return True
        for rng in (permission.get("ipv6Ranges") or {}).get("items") or []:
            if rng.get("cidrIpv6") == "::/0":
                return True
    return False


def classify(event):
    """Return (severity, reason) for one CloudTrail event."""
    name = event.get("eventName", "")
    source = event.get("eventSource", "")
    identity = event.get("userIdentity") or {}
    error = event.get("errorCode") or ""

    if source == "cloudtrail.amazonaws.com" and name in TRAIL_TAMPER_EVENTS:
        return "CRITICAL", f"Audit trail change ({name}) - verify immediately"

    if identity.get("type") == "Root" and event.get("eventType") != "AwsServiceEvent":
        return "CRITICAL", "Root account used - root should stay locked away"

    if name == "ConsoleLogin":
        mfa = (event.get("additionalEventData") or {}).get("MFAUsed")
        failed = (event.get("responseElements") or {}).get("ConsoleLogin") == "Failure"
        if failed:
            return "HIGH", "Failed console sign-in - check for password guessing"
        if mfa != "Yes":
            return "HIGH", "Console sign-in without MFA"
        return "INFO", "Console sign-in with MFA"

    if source == "iam.amazonaws.com" and name in IAM_PERMISSION_EVENTS:
        return "HIGH", f"IAM permission change ({name}) - was this approved?"

    if name == "AuthorizeSecurityGroupIngress" and opens_to_the_internet(event):
        return "HIGH", "Security group opened to the whole internet (0.0.0.0/0 or ::/0)"

    if error:
        if "AccessDenied" in error or "UnauthorizedOperation" in error:
            return "MEDIUM", f"Denied call ({name}: {error}) - probing or missing permission?"
        return "MEDIUM", f"Failed call ({name}: {error})"

    return "INFO", f"{name} by {actor_of(event)}"


def load_events(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and isinstance(data.get("Records"), list):
        return data["Records"]
    if isinstance(data, list):
        return data
    raise ValueError("Expected a CloudTrail file: {\"Records\": [...]} or a JSON list")


def triage(events):
    """Classify and sort events, most severe first, then newest first."""
    rows = []
    for event in events:
        severity, reason = classify(event)
        rows.append(
            {
                "severity": severity,
                "reason": reason,
                "event_time": event.get("eventTime", ""),
                "event_name": event.get("eventName", ""),
                "actor": actor_of(event),
                "source_ip": event.get("sourceIPAddress", ""),
                "region": event.get("awsRegion", ""),
                "error_code": event.get("errorCode") or "",
            }
        )
    rows.sort(key=lambda r: (SEVERITY_ORDER[r["severity"]], _neg_time(r["event_time"])))
    return rows


def _neg_time(value):
    # Sort ISO timestamps descending within a severity by inverting digits.
    return "".join(chr(255 - ord(c)) if c.isdigit() else c for c in value)


def summarize(rows):
    counts = Counter(row["severity"] for row in rows)
    actors = Counter(row["actor"] for row in rows)
    return {
        "total": len(rows),
        "by_severity": {level: counts.get(level, 0) for level in SEVERITY_ORDER},
        "top_actors": actors.most_common(5),
        "failed_calls": sum(1 for row in rows if row["error_code"]),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="CloudTrail JSON export (Records shape or list)")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    parser.add_argument(
        "--min-severity",
        choices=list(SEVERITY_ORDER),
        default="INFO",
        help="Only show events at or above this severity",
    )
    args = parser.parse_args(argv)

    try:
        events = load_events(args.path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Could not read events: {exc}", file=sys.stderr)
        return 2

    rows = triage(events)
    summary = summarize(rows)
    cutoff = SEVERITY_ORDER[args.min_severity]
    shown = [row for row in rows if SEVERITY_ORDER[row["severity"]] <= cutoff]

    if args.json:
        print(json.dumps({"summary": summary, "events": shown}, indent=2))
        return 0

    print(f"Triaged {summary['total']} event(s): " +
          ", ".join(f"{k}={v}" for k, v in summary["by_severity"].items()))
    print(f"Failed calls: {summary['failed_calls']}  Top actors: " +
          ", ".join(f"{name} ({n})" for name, n in summary["top_actors"]))
    print()
    for row in shown:
        print(f"[{row['severity']:<8}] {row['event_time']}  {row['actor']:<16} "
              f"{row['event_name']:<32} {row['source_ip']}")
        print(f"           {row['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
