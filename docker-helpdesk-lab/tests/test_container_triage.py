import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import container_triage as ct  # noqa: E402
import app  # noqa: E402

HEALTHY = {
    "Name": "/ticket-board",
    "RestartCount": 0,
    "State": {"Status": "running", "ExitCode": 0, "OOMKilled": False,
              "Health": {"Status": "healthy"}},
    "Config": {"Image": "ticket-board:1.0.0", "User": "app",
               "Healthcheck": {"Test": ["CMD", "true"]}},
    "HostConfig": {"Privileged": False,
                   "RestartPolicy": {"Name": "unless-stopped"},
                   "PortBindings": {"8080/tcp": [{"HostIp": "127.0.0.1"}]}},
}


def severities(container):
    return [f[0] for f in ct.triage(container)]


class TriageTests(unittest.TestCase):
    def test_healthy_container_has_no_findings(self):
        self.assertEqual(ct.triage(copy.deepcopy(HEALTHY)), [])

    def test_oom_kill_is_critical(self):
        c = copy.deepcopy(HEALTHY)
        c["State"]["OOMKilled"] = True
        self.assertIn("CRITICAL", severities(c))

    def test_nonzero_exit_is_critical_but_clean_exit_is_not(self):
        c = copy.deepcopy(HEALTHY)
        c["State"].update(Status="exited", ExitCode=1)
        self.assertIn("CRITICAL", severities(c))
        c["State"]["ExitCode"] = 0
        self.assertNotIn("CRITICAL", severities(c))

    def test_unhealthy_and_restart_loop_are_high(self):
        c = copy.deepcopy(HEALTHY)
        c["State"]["Health"]["Status"] = "unhealthy"
        c["RestartCount"] = 9
        self.assertEqual(severities(c).count("HIGH"), 2)

    def test_privileged_is_high(self):
        c = copy.deepcopy(HEALTHY)
        c["HostConfig"]["Privileged"] = True
        self.assertIn("HIGH", severities(c))

    def test_root_user_and_latest_tag_are_medium(self):
        c = copy.deepcopy(HEALTHY)
        c["Config"]["User"] = ""
        c["Config"]["Image"] = "reports:latest"
        self.assertEqual(severities(c).count("MEDIUM"), 2)

    def test_untagged_image_counts_as_unpinned(self):
        c = copy.deepcopy(HEALTHY)
        c["Config"]["Image"] = "myregistry:5000/reports"
        messages = " ".join(f[2] for f in ct.triage(c))
        self.assertIn("unpinned", messages)

    def test_wildcard_port_binding_flagged_loopback_not(self):
        c = copy.deepcopy(HEALTHY)
        c["HostConfig"]["PortBindings"] = {"9000/tcp": [{"HostIp": "0.0.0.0"}]}
        self.assertIn("MEDIUM", severities(c))
        self.assertNotIn("MEDIUM", severities(copy.deepcopy(HEALTHY)))

    def test_missing_healthcheck_and_restart_policy_are_low(self):
        c = copy.deepcopy(HEALTHY)
        del c["Config"]["Healthcheck"]
        c["HostConfig"]["RestartPolicy"] = {"Name": ""}
        self.assertEqual(severities(c).count("LOW"), 2)

    def test_findings_sorted_worst_first(self):
        bad = copy.deepcopy(HEALTHY)
        bad["Name"] = "/bad"
        bad["State"]["OOMKilled"] = True
        bad["Config"]["User"] = ""
        ordered = [f[0] for f in ct.triage_all([bad, copy.deepcopy(HEALTHY)])]
        self.assertEqual(ordered, sorted(ordered, key=ct.SEVERITY_ORDER.get))

    def test_sample_data_matches_documented_counts(self):
        path = os.path.join(os.path.dirname(__file__), "..",
                            "sample-data", "containers.json")
        with open(path, encoding="utf-8") as fh:
            findings = ct.triage_all(json.load(fh))
        counts = {}
        for severity, _, _ in findings:
            counts[severity] = counts.get(severity, 0) + 1
        self.assertEqual(counts, {"CRITICAL": 2, "HIGH": 3, "MEDIUM": 3, "LOW": 2})
        self.assertTrue(all(name == "legacy-reports" for _, name, _ in findings))


class AppTests(unittest.TestCase):
    def test_health_payload(self):
        self.assertEqual(app.health_payload()["status"], "ok")

    def test_tickets_filter_by_status(self):
        self.assertEqual(app.tickets_payload("open")["count"], 2)
        self.assertEqual(app.tickets_payload()["count"], 3)
        self.assertEqual(app.tickets_payload("closed")["count"], 0)


if __name__ == "__main__":
    unittest.main()
