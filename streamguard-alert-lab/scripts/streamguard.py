#!/usr/bin/env python3
"""StreamGuard: a small, explainable alert engine for event streams.

Reads timestamped events (JSON Lines) and a rules file (JSON), then emits
deduplicated alerts. Three rule types cover most Tier 1 monitoring pain:

- threshold : a numeric metric crosses a warning / critical line
              (CPU at 92%, disk at 95%, queue depth exploding)
- rate      : too many matching events inside a sliding window
              (5 failed sign-ins in 10 minutes, error burst from one host)
- heartbeat : an expected periodic event goes missing
              (backup job silent for 2 hours, agent stopped reporting)

Design choices, on purpose:
- Read-only. It evaluates an exported stream and prints alerts; it never
  pages anyone, restarts anything, or writes to a monitoring system.
- Deduplication with a cooldown. The same fingerprint inside the cooldown
  window is counted, not re-alerted, so one outage is one alert with a
  repeat count instead of forty identical pages (alert fatigue is how
  real incidents get missed).
- Escalation on repetition. A warning that keeps firing past the
  escalation count is promoted to critical: persistent beats loud.
- Explicit rules, no ML. Every alert names the rule, the observed value,
  and the threshold, so a technician can explain and override it.
- Exit codes as an interface: 0 = no alerts, 1 = alerts fired,
  2 = bad input. Cron / Task Scheduler / CI can react without parsing.

Zero dependencies: Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}


def parse_ts(raw: str) -> datetime:
    """Parse an ISO-8601 timestamp; a trailing Z means UTC."""
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


@dataclass
class Alert:
    rule_id: str
    severity: str
    fingerprint: str
    first_seen: datetime
    last_seen: datetime
    message: str
    count: int = 1
    escalated: bool = False

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "fingerprint": self.fingerprint,
            "first_seen": self.first_seen.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last_seen": self.last_seen.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "count": self.count,
            "escalated": self.escalated,
            "message": self.message,
        }


@dataclass
class Rule:
    rule_id: str
    kind: str
    match: dict
    warning: float | None = None
    critical: float | None = None
    window_minutes: float = 10
    max_events: int = 5
    max_gap_minutes: float = 60
    cooldown_minutes: float = 30
    escalate_after: int = 3
    description: str = ""

    @classmethod
    def from_dict(cls, raw: dict) -> "Rule":
        kind = raw.get("kind")
        if kind not in ("threshold", "rate", "heartbeat"):
            raise ValueError(f"rule {raw.get('id')!r}: unknown kind {kind!r}")
        return cls(
            rule_id=raw["id"],
            kind=kind,
            match=raw.get("match", {}),
            warning=raw.get("warning"),
            critical=raw.get("critical"),
            window_minutes=raw.get("window_minutes", 10),
            max_events=raw.get("max_events", 5),
            max_gap_minutes=raw.get("max_gap_minutes", 60),
            cooldown_minutes=raw.get("cooldown_minutes", 30),
            escalate_after=raw.get("escalate_after", 3),
            description=raw.get("description", ""),
        )


def event_matches(event: dict, match: dict) -> bool:
    """Every key in the rule's match block must equal the event's value."""
    return all(event.get(key) == value for key, value in match.items())


def fingerprint(rule: Rule, event: dict) -> str:
    """Stable identity for dedup: rule + source + metric/event name."""
    source = event.get("source", "unknown")
    subject = event.get("metric") or event.get("event") or "event"
    return f"{rule.rule_id}:{source}:{subject}"


class AlertEngine:
    def __init__(self, rules: list[Rule]):
        self.rules = rules
        self.alerts: dict[str, Alert] = {}
        self.suppressed = 0
        self._rate_windows: dict[str, deque] = defaultdict(deque)
        self._last_heartbeat: dict[str, datetime] = {}
        self._heartbeat_source: dict[str, dict] = {}

    # -- alert bookkeeping -------------------------------------------------
    def _fire(self, rule: Rule, event: dict, severity: str,
              when: datetime, message: str) -> None:
        fp = fingerprint(rule, event)
        existing = self.alerts.get(fp)
        if existing is not None:
            gap = when - existing.last_seen
            if gap <= timedelta(minutes=rule.cooldown_minutes):
                existing.count += 1
                existing.last_seen = when
                self.suppressed += 1
                if (existing.count >= rule.escalate_after
                        and existing.severity == "warning"):
                    existing.severity = "critical"
                    existing.escalated = True
                return
        self.alerts[fp] = Alert(
            rule_id=rule.rule_id, severity=severity, fingerprint=fp,
            first_seen=when, last_seen=when, message=message)

    # -- rule evaluation ---------------------------------------------------
    def _threshold(self, rule: Rule, event: dict, when: datetime) -> None:
        value = event.get("value")
        if not isinstance(value, (int, float)):
            return
        if rule.critical is not None and value >= rule.critical:
            severity, line = "critical", rule.critical
        elif rule.warning is not None and value >= rule.warning:
            severity, line = "warning", rule.warning
        else:
            return
        unit = event.get("unit", "")
        self._fire(rule, event, severity, when,
                   f"{event.get('metric')}={value}{unit} crossed "
                   f"{severity} threshold {line}{unit} on "
                   f"{event.get('source', 'unknown')}")

    def _rate(self, rule: Rule, event: dict, when: datetime) -> None:
        fp = fingerprint(rule, event)
        window = self._rate_windows[fp]
        window.append(when)
        horizon = when - timedelta(minutes=rule.window_minutes)
        while window and window[0] < horizon:
            window.popleft()
        if len(window) >= rule.max_events:
            self._fire(rule, event, "critical", when,
                       f"{len(window)} x {event.get('event')} from "
                       f"{event.get('source', 'unknown')} within "
                       f"{rule.window_minutes:g} min "
                       f"(limit {rule.max_events})")

    def _heartbeat(self, rule: Rule, event: dict, when: datetime) -> None:
        fp = fingerprint(rule, event)
        previous = self._last_heartbeat.get(fp)
        if previous is not None:
            gap_minutes = (when - previous).total_seconds() / 60
            if gap_minutes > rule.max_gap_minutes:
                self._fire(rule, event, "critical", when,
                           f"heartbeat gap {gap_minutes:.0f} min from "
                           f"{event.get('source', 'unknown')} "
                           f"(max {rule.max_gap_minutes:g} min) — job or "
                           f"agent may have stopped reporting")
        self._last_heartbeat[fp] = when
        self._heartbeat_source[fp] = event

    def process(self, events: list[dict]) -> list[Alert]:
        ordered = sorted(events, key=lambda e: parse_ts(e["ts"]))
        for event in ordered:
            when = parse_ts(event["ts"])
            for rule in self.rules:
                if not event_matches(event, rule.match):
                    continue
                if rule.kind == "threshold":
                    self._threshold(rule, event, when)
                elif rule.kind == "rate":
                    self._rate(rule, event, when)
                else:
                    self._heartbeat(rule, event, when)
        return sorted(
            self.alerts.values(),
            key=lambda a: (-SEVERITY_RANK[a.severity], a.first_seen))


def load_events(path: str) -> list[dict]:
    events = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                parse_ts(event["ts"])
            except (json.JSONDecodeError, KeyError, ValueError) as exc:
                raise ValueError(f"{path}:{number}: bad event ({exc})") from exc
            events.append(event)
    return events


def load_rules(path: str) -> list[Rule]:
    with open(path, encoding="utf-8") as handle:
        raw = json.load(handle)
    return [Rule.from_dict(item) for item in raw["rules"]]


def render(alerts: list[Alert], suppressed: int, total_events: int) -> str:
    lines = [f"StreamGuard: {total_events} events evaluated, "
             f"{len(alerts)} alert(s), {suppressed} duplicate(s) suppressed"]
    if not alerts:
        lines.append("All quiet. No rule fired.")
    for alert in alerts:
        tag = alert.severity.upper()
        if alert.escalated:
            tag += " (escalated: kept firing)"
        lines.append(
            f"[{tag}] {alert.first_seen:%H:%M}Z {alert.message} "
            f"(x{alert.count}, last {alert.last_seen:%H:%M}Z)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("events", help="JSON Lines event stream")
    parser.add_argument("--rules", required=True, help="rules JSON file")
    parser.add_argument("--json", action="store_true",
                        help="machine-readable output")
    args = parser.parse_args(argv)
    try:
        events = load_events(args.events)
        rules = load_rules(args.rules)
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    engine = AlertEngine(rules)
    alerts = engine.process(events)
    if args.json:
        print(json.dumps({
            "events_evaluated": len(events),
            "duplicates_suppressed": engine.suppressed,
            "alerts": [a.to_dict() for a in alerts],
        }, indent=2))
    else:
        print(render(alerts, engine.suppressed, len(events)))
    return 1 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
