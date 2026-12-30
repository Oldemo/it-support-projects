import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from streamguard import AlertEngine, Rule, event_matches, parse_ts  # noqa: E402


def rule(**overrides):
    base = {"id": "r1", "kind": "threshold", "match": {"metric": "cpu_percent"},
            "warning": 80, "critical": 95}
    base.update(overrides)
    return Rule.from_dict(base)


def cpu(ts, value, source="app-01"):
    return {"ts": ts, "source": source, "metric": "cpu_percent",
            "value": value, "unit": "%"}


class ThresholdTests(unittest.TestCase):
    def test_below_warning_is_quiet(self):
        engine = AlertEngine([rule()])
        self.assertEqual(engine.process([cpu("2026-12-30T08:00:00Z", 50)]), [])

    def test_warning_fires(self):
        alerts = AlertEngine([rule()]).process(
            [cpu("2026-12-30T08:00:00Z", 85)])
        self.assertEqual(alerts[0].severity, "warning")

    def test_critical_outranks_warning(self):
        alerts = AlertEngine([rule()]).process(
            [cpu("2026-12-30T08:00:00Z", 99)])
        self.assertEqual(alerts[0].severity, "critical")

    def test_non_numeric_value_ignored(self):
        event = {"ts": "2026-12-30T08:00:00Z", "source": "a",
                 "metric": "cpu_percent", "value": "high"}
        self.assertEqual(AlertEngine([rule()]).process([event]), [])


class DedupTests(unittest.TestCase):
    def test_repeats_suppressed_and_counted(self):
        engine = AlertEngine([rule()])
        alerts = engine.process([
            cpu("2026-12-30T08:00:00Z", 99),
            cpu("2026-12-30T08:05:00Z", 99),
            cpu("2026-12-30T08:10:00Z", 99),
        ])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].count, 3)
        self.assertEqual(engine.suppressed, 2)

    def test_persistent_warning_escalates(self):
        alerts = AlertEngine([rule(escalate_after=3)]).process([
            cpu("2026-12-30T08:00:00Z", 85),
            cpu("2026-12-30T08:05:00Z", 86),
            cpu("2026-12-30T08:10:00Z", 87),
        ])
        self.assertEqual(alerts[0].severity, "critical")
        self.assertTrue(alerts[0].escalated)

    def test_different_sources_are_separate_alerts(self):
        alerts = AlertEngine([rule()]).process([
            cpu("2026-12-30T08:00:00Z", 99, source="app-01"),
            cpu("2026-12-30T08:01:00Z", 99, source="app-02"),
        ])
        self.assertEqual(len(alerts), 2)


class RateTests(unittest.TestCase):
    def rate_rule(self):
        return Rule.from_dict({
            "id": "signins", "kind": "rate",
            "match": {"event": "sign_in_failed"},
            "window_minutes": 10, "max_events": 5})

    def fails(self, minutes):
        return [{"ts": f"2026-12-30T09:{m:02d}:00Z", "source": "vpn-01",
                 "event": "sign_in_failed"} for m in minutes]

    def test_burst_fires(self):
        alerts = AlertEngine([self.rate_rule()]).process(
            self.fails([0, 2, 4, 6, 8]))
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].severity, "critical")

    def test_spread_out_failures_do_not_fire(self):
        alerts = AlertEngine([self.rate_rule()]).process(
            self.fails([0, 15, 30, 45, 59]))
        self.assertEqual(alerts, [])


class HeartbeatTests(unittest.TestCase):
    def heartbeat_rule(self):
        return Rule.from_dict({
            "id": "backup", "kind": "heartbeat",
            "match": {"event": "backup_completed"},
            "max_gap_minutes": 1500})

    def test_missing_backup_fires(self):
        alerts = AlertEngine([self.heartbeat_rule()]).process([
            {"ts": "2026-12-28T02:00:00Z", "source": "bkp-01",
             "event": "backup_completed"},
            {"ts": "2026-12-30T02:10:00Z", "source": "bkp-01",
             "event": "backup_completed"},
        ])
        self.assertEqual(len(alerts), 1)
        self.assertIn("heartbeat gap", alerts[0].message)

    def test_daily_backup_is_quiet(self):
        alerts = AlertEngine([self.heartbeat_rule()]).process([
            {"ts": "2026-12-29T02:00:00Z", "source": "bkp-01",
             "event": "backup_completed"},
            {"ts": "2026-12-30T02:05:00Z", "source": "bkp-01",
             "event": "backup_completed"},
        ])
        self.assertEqual(alerts, [])


class PlumbingTests(unittest.TestCase):
    def test_parse_ts_z_and_offset(self):
        self.assertEqual(parse_ts("2026-12-30T08:00:00Z"),
                         parse_ts("2026-12-30T03:00:00-05:00"))

    def test_match_requires_all_keys(self):
        self.assertTrue(event_matches({"a": 1, "b": 2}, {"a": 1}))
        self.assertFalse(event_matches({"a": 1}, {"a": 1, "b": 2}))

    def test_unknown_rule_kind_rejected(self):
        with self.assertRaises(ValueError):
            Rule.from_dict({"id": "x", "kind": "magic", "match": {}})

    def test_alerts_sorted_critical_first(self):
        alerts = AlertEngine([rule()]).process([
            cpu("2026-12-30T08:00:00Z", 85, source="warn-host"),
            cpu("2026-12-30T08:01:00Z", 99, source="crit-host"),
        ])
        self.assertEqual(alerts[0].severity, "critical")


if __name__ == "__main__":
    unittest.main()
