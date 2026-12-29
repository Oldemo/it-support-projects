"""Unit tests for the help-desk automation lab (synthetic data only)."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from automation_core import (assign_priority, classify_ticket,  # noqa: E402
                             find_duplicates, onboarding_plan, sla_state,
                             suggest_username)
from daily_digest import build_digest  # noqa: E402
from onboarding_planner import build_plans  # noqa: E402
from ticket_triage import triage  # noqa: E402

NOW = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)


class ClassificationTests(unittest.TestCase):
    def test_security_beats_generic(self):
        self.assertEqual(
            classify_ticket("Phishing email about password reset"), "security")

    def test_lockout_is_account_access(self):
        self.assertEqual(classify_ticket("Locked out, MFA not prompting"),
                         "account-access")

    def test_unknown_is_general(self):
        self.assertEqual(classify_ticket("How do I book a room?"), "general")

    def test_multi_user_is_p1(self):
        self.assertEqual(
            assign_priority("Whole team cannot sign in", "outage",
                            "account-access"), "P1")

    def test_compromised_account_is_p1(self):
        self.assertEqual(
            assign_priority("Account compromised", "", "security"), "P1")

    def test_single_lockout_is_p3(self):
        self.assertEqual(
            assign_priority("Locked out", "", "account-access"), "P3")

    def test_vip_bumps_to_p2(self):
        self.assertEqual(
            assign_priority("Printer jam", "", "hardware",
                            requester_vip=True), "P2")


class SlaTests(unittest.TestCase):
    def test_breached(self):
        created = NOW - timedelta(hours=2)
        self.assertEqual(sla_state(created, "P1", NOW), "breached")

    def test_at_risk_inside_last_quarter(self):
        created = NOW - timedelta(minutes=50)  # 10 min left of a 1h window
        self.assertEqual(sla_state(created, "P1", NOW), "at-risk")

    def test_ok(self):
        self.assertEqual(sla_state(NOW, "P4", NOW), "ok")


class DuplicateTests(unittest.TestCase):
    def test_same_requester_same_subject_groups(self):
        tickets = [
            {"id": "INC-1", "requester": "r.patel", "category": "network",
             "subject": "VPN drops!"},
            {"id": "INC-2", "requester": "r.patel", "category": "network",
             "subject": "VPN drops"},
            {"id": "INC-3", "requester": "a.nguyen", "category": "network",
             "subject": "VPN drops"},
        ]
        self.assertEqual(find_duplicates(tickets), [["INC-1", "INC-2"]])


class UsernameTests(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(suggest_username("Priya", "Sharma"), "psharma")

    def test_accent_folded(self):
        self.assertEqual(suggest_username("Elena", "García"), "egarcia")

    def test_collision_gets_suffix(self):
        self.assertEqual(
            suggest_username("Priya", "Sharma", {"psharma"}), "psharma2")
        self.assertEqual(
            suggest_username("Priya", "Sharma", {"psharma", "psharma2"}),
            "psharma3")


class OnboardingTests(unittest.TestCase):
    def test_known_department_groups_and_dry_run(self):
        plan = onboarding_plan(
            {"first_name": "Marcus", "last_name": "Lee", "department": "IT",
             "start_date": "2027-01-05", "manager": "A. Nguyen"})
        self.assertIn("SG-HelpDesk", plan["groups"])
        self.assertTrue(plan["dry_run"])
        self.assertEqual(plan["warnings"], [])

    def test_unknown_department_warns_and_limits_groups(self):
        plan = onboarding_plan(
            {"first_name": "Tom", "last_name": "Becker",
             "department": "Logistics"})
        self.assertEqual(plan["groups"], ["SG-AllStaff"])
        self.assertEqual(len(plan["warnings"]), 1)

    def test_batch_avoids_self_collision(self):
        hires = [{"first_name": "Sam", "last_name": "Reed",
                  "department": "Sales"},
                 {"first_name": "Sue", "last_name": "Reed",
                  "department": "Sales"}]
        plans = build_plans(hires, set())
        self.assertEqual([p["username"] for p in plans], ["sreed", "sreed2"])


class EndToEndTests(unittest.TestCase):
    TICKETS = [
        {"id": "INC-1", "requester": "d.williams",
         "subject": "Whole team cannot sign in",
         "created_at": "2026-12-29T14:50:00Z"},
        {"id": "INC-2", "requester": "s.brown",
         "subject": "How do I set an out-of-office reply?",
         "created_at": "2026-12-29T12:00:00Z"},
    ]

    def test_triage_sorts_breached_first(self):
        report = triage(self.TICKETS, NOW + timedelta(hours=2))
        self.assertEqual(report["tickets"][0]["id"], "INC-1")
        self.assertEqual(report["summary"]["breached"], 1)

    def test_digest_flags_attention(self):
        digest, attention = build_digest(
            self.TICKETS,
            [{"first_name": "Tom", "last_name": "Becker",
              "department": "Logistics"}],
            set(), NOW + timedelta(hours=2))
        self.assertTrue(attention)
        self.assertIn("Action needed", digest)


if __name__ == "__main__":
    unittest.main()
