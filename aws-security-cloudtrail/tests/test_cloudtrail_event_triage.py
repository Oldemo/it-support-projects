"""Unit tests for the CloudTrail triage script (synthetic events only)."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from cloudtrail_event_triage import classify, load_events, summarize, triage

SAMPLE = os.path.join(os.path.dirname(__file__), "..", "sample-events", "events.json")


def event(**overrides):
    base = {
        "eventTime": "2026-12-27T14:00:00Z",
        "eventSource": "ec2.amazonaws.com",
        "eventName": "DescribeInstances",
        "sourceIPAddress": "203.0.113.10",
        "userIdentity": {"type": "IAMUser", "userName": "helpdesk.alex"},
    }
    base.update(overrides)
    return base


class ClassifyTests(unittest.TestCase):
    def test_root_use_is_critical(self):
        severity, _ = classify(event(userIdentity={"type": "Root"}))
        self.assertEqual(severity, "CRITICAL")

    def test_stopping_the_trail_is_critical(self):
        severity, _ = classify(
            event(eventSource="cloudtrail.amazonaws.com", eventName="StopLogging")
        )
        self.assertEqual(severity, "CRITICAL")

    def test_signin_with_mfa_is_info(self):
        severity, _ = classify(
            event(
                eventName="ConsoleLogin",
                additionalEventData={"MFAUsed": "Yes"},
                responseElements={"ConsoleLogin": "Success"},
            )
        )
        self.assertEqual(severity, "INFO")

    def test_signin_without_mfa_is_high(self):
        severity, _ = classify(
            event(
                eventName="ConsoleLogin",
                additionalEventData={"MFAUsed": "No"},
                responseElements={"ConsoleLogin": "Success"},
            )
        )
        self.assertEqual(severity, "HIGH")

    def test_failed_signin_is_high(self):
        severity, _ = classify(
            event(
                eventName="ConsoleLogin",
                additionalEventData={"MFAUsed": "Yes"},
                responseElements={"ConsoleLogin": "Failure"},
            )
        )
        self.assertEqual(severity, "HIGH")

    def test_iam_policy_attach_is_high(self):
        severity, _ = classify(
            event(eventSource="iam.amazonaws.com", eventName="AttachUserPolicy")
        )
        self.assertEqual(severity, "HIGH")

    def test_open_security_group_is_high(self):
        severity, _ = classify(
            event(
                eventName="AuthorizeSecurityGroupIngress",
                requestParameters={
                    "ipPermissions": {
                        "items": [
                            {"ipRanges": {"items": [{"cidrIp": "0.0.0.0/0"}]}}
                        ]
                    }
                },
            )
        )
        self.assertEqual(severity, "HIGH")

    def test_scoped_security_group_is_not_flagged(self):
        severity, _ = classify(
            event(
                eventName="AuthorizeSecurityGroupIngress",
                requestParameters={
                    "ipPermissions": {
                        "items": [
                            {"ipRanges": {"items": [{"cidrIp": "203.0.113.10/32"}]}}
                        ]
                    }
                },
            )
        )
        self.assertEqual(severity, "INFO")

    def test_access_denied_is_medium(self):
        severity, _ = classify(event(eventName="GetObject", errorCode="AccessDenied"))
        self.assertEqual(severity, "MEDIUM")

    def test_plain_read_is_info(self):
        severity, _ = classify(event())
        self.assertEqual(severity, "INFO")


class SampleFileTests(unittest.TestCase):
    def test_sample_events_triage_and_summary(self):
        rows = triage(load_events(SAMPLE))
        summary = summarize(rows)
        self.assertEqual(summary["total"], 8)
        self.assertEqual(summary["by_severity"]["CRITICAL"], 2)  # StopLogging + root
        self.assertEqual(summary["by_severity"]["HIGH"], 3)
        self.assertEqual(summary["by_severity"]["MEDIUM"], 1)
        self.assertEqual(rows[0]["severity"], "CRITICAL")

    def test_sample_file_is_valid_json_with_records(self):
        with open(SAMPLE, encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertIn("Records", data)


if __name__ == "__main__":
    unittest.main()
