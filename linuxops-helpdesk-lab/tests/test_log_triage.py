"""Unit tests for scripts/log_triage.py (synthetic data only)."""

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "log_triage", ROOT / "scripts" / "log_triage.py")
log_triage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(log_triage)


class ClassifyTests(unittest.TestCase):
    def test_root_login_is_critical(self):
        event = log_triage.classify(
            "sshd[1]: Accepted password for root from 192.0.2.10 port 22 ssh2")
        self.assertEqual(event.severity, "CRITICAL")
        self.assertEqual(event.category, "root-login")

    def test_normal_login_is_info(self):
        event = log_triage.classify(
            "sshd[1]: Accepted publickey for olu from 192.0.2.10 port 22 ssh2")
        self.assertEqual(event.severity, "INFO")

    def test_failed_login_is_high(self):
        event = log_triage.classify(
            "sshd[1]: Failed password for invalid user admin "
            "from 198.51.100.23 port 40211 ssh2")
        self.assertEqual(event.severity, "HIGH")

    def test_sudo_denied_beats_sudo_use(self):
        # A denied sudo line also contains COMMAND=; the worse rule must win.
        event = log_triage.classify(
            "sudo: temptech : user NOT in sudoers ; COMMAND=/bin/bash")
        self.assertEqual(event.category, "sudo-denied")
        self.assertEqual(event.severity, "HIGH")

    def test_unmatched_line_is_none(self):
        self.assertIsNone(log_triage.classify("CRON[1]: (root) CMD (/bin/true)"))

    def test_oom_is_critical(self):
        event = log_triage.classify("kernel: Out of memory: Killed process 42 (java)")
        self.assertEqual(event.severity, "CRITICAL")


class TriageTests(unittest.TestCase):
    def test_sorted_worst_first(self):
        lines = [
            "sshd[1]: Accepted publickey for olu from 192.0.2.10 port 22 ssh2",
            "sshd[2]: Accepted password for root from 192.0.2.10 port 22 ssh2",
            "sudo: olu : COMMAND=/usr/bin/systemctl restart nginx",
        ]
        severities = [e.severity for e in log_triage.triage(lines)]
        self.assertEqual(severities, ["CRITICAL", "MEDIUM", "INFO"])

    def test_repeated_failures_flagged(self):
        lines = [
            f"sshd[{i}]: Failed password for invalid user admin "
            "from 198.51.100.23 port 40211 ssh2"
            for i in range(6)
        ]
        alerts = log_triage.repeated_failures(log_triage.triage(lines))
        self.assertEqual(len(alerts), 1)
        self.assertIn("198.51.100.23", alerts[0])

    def test_few_failures_not_flagged(self):
        lines = [
            "sshd[1]: Failed password for olu from 192.0.2.10 port 22 ssh2",
            "sshd[2]: Failed password for olu from 192.0.2.10 port 22 ssh2",
        ]
        self.assertEqual(log_triage.repeated_failures(log_triage.triage(lines)), [])

    def test_sample_log_story(self):
        sample = ROOT / "sample-logs" / "auth-sample.log"
        events = log_triage.triage(sample.read_text().splitlines())
        counts = {}
        for event in events:
            counts[event.severity] = counts.get(event.severity, 0) + 1
        self.assertEqual(counts.get("CRITICAL"), 1)   # root sign-in
        self.assertEqual(counts.get("HIGH"), 10)      # 6 fails, sudo-denied, svc x2, disk
        self.assertTrue(log_triage.repeated_failures(events))


if __name__ == "__main__":
    unittest.main()
