"""Unit tests for scripts/policy_audit.py — run: python3 -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from policy_audit import audit_policy  # noqa: E402


class AuditPolicyTests(unittest.TestCase):
    def test_wildcard_action_is_error(self):
        policy = {"Statement": [{"Sid": "Bad", "Effect": "Allow",
                                 "Action": "*", "Resource": "*"}]}
        errors, _, _ = audit_policy("bad.json", policy)
        self.assertTrue(any("wildcard" in e for e in errors))

    def test_service_wildcard_is_error(self):
        policy = {"Statement": [{"Sid": "Bad", "Effect": "Allow",
                                 "Action": ["s3:*"], "Resource": "arn:aws:s3:::b/*"}]}
        errors, _, _ = audit_policy("bad.json", policy)
        self.assertTrue(errors)

    def test_write_on_star_resource_is_error(self):
        policy = {"Statement": [{"Sid": "Bad", "Effect": "Allow",
                                 "Action": ["ec2:StopInstances"], "Resource": "*"}]}
        errors, _, _ = audit_policy("bad.json", policy)
        self.assertTrue(any("write action" in e for e in errors))

    def test_readonly_on_star_is_note_not_error(self):
        policy = {"Statement": [{"Sid": "Ok", "Effect": "Allow",
                                 "Action": ["ec2:DescribeInstances"], "Resource": "*"}]}
        errors, notes, _ = audit_policy("ok.json", policy)
        self.assertEqual(errors, [])
        self.assertTrue(notes)

    def test_scoped_write_is_clean(self):
        policy = {"Statement": [{"Sid": "Ok", "Effect": "Allow",
                                 "Action": ["s3:GetObject"],
                                 "Resource": "arn:aws:s3:::bucket/reports/*"}]}
        errors, _, _ = audit_policy("ok.json", policy)
        self.assertEqual(errors, [])

    def test_mfa_deny_detected(self):
        policy = {"Statement": [{"Sid": "Gate", "Effect": "Deny",
                                 "NotAction": ["iam:GetUser"], "Resource": "*",
                                 "Condition": {"BoolIfExists":
                                               {"aws:MultiFactorAuthPresent": "false"}}}]}
        _, _, has_mfa_deny = audit_policy("mfa.json", policy)
        self.assertTrue(has_mfa_deny)

    def test_missing_sid_is_error(self):
        policy = {"Statement": [{"Effect": "Allow",
                                 "Action": ["ec2:DescribeInstances"], "Resource": "*"}]}
        errors, _, _ = audit_policy("bad.json", policy)
        self.assertTrue(any("Sid" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
