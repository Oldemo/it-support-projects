import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from cost_audit import audit, audit_resource  # noqa: E402

TAGGED = {"Owner": "team", "Environment": "prod"}


def rules(resource):
    return [f["rule"] for f in audit_resource(resource)]


class TestCostAudit(unittest.TestCase):
    def base(self, **kw):
        r = {"id": "r1", "service": "ec2", "monthly_cost_usd": 100.0, "tags": dict(TAGGED)}
        r.update(kw)
        return r

    def test_idle_ec2_high(self):
        f = audit_resource(self.base(state="running", cpu_avg_pct_14d=2))
        self.assertEqual(f[0]["rule"], "idle-ec2")
        self.assertEqual(f[0]["estimated_monthly_saving_usd"], 90.0)

    def test_rightsize_band(self):
        self.assertIn("rightsize-ec2", rules(self.base(state="running", cpu_avg_pct_14d=12)))

    def test_healthy_ec2_clean(self):
        self.assertEqual(rules(self.base(state="running", cpu_avg_pct_14d=55)), [])

    def test_stopped_old_ec2(self):
        self.assertIn("stopped-ec2-old",
                      rules(self.base(state="stopped", age_days=95)))

    def test_unattached_ebs_full_saving(self):
        f = audit_resource(self.base(service="ebs", attached=False, age_days=60))
        self.assertEqual(f[0]["estimated_monthly_saving_usd"], 100.0)

    def test_recent_unattached_ebs_ignored(self):
        self.assertEqual(rules(self.base(service="ebs", attached=False, age_days=2)), [])

    def test_old_snapshot_flagged_keep_tag_exempts(self):
        self.assertIn("old-snapshot", rules(self.base(service="snapshot", age_days=300)))
        keep = dict(TAGGED, Keep="true")
        self.assertEqual(rules(self.base(service="snapshot", age_days=300, tags=keep)), [])

    def test_unused_elastic_ip(self):
        self.assertIn("unused-elastic-ip",
                      rules(self.base(service="elastic-ip", attached=False)))

    def test_idle_rds_needs_zero_connections(self):
        idle = self.base(service="rds", cpu_avg_pct_14d=1, connections_avg_14d=0)
        busy = self.base(service="rds", cpu_avg_pct_14d=1, connections_avg_14d=4)
        self.assertIn("idle-rds", rules(idle))
        self.assertNotIn("idle-rds", rules(busy))

    def test_idle_load_balancer(self):
        self.assertIn("idle-load-balancer",
                      rules(self.base(service="alb", requests_14d=0)))

    def test_s3_lifecycle(self):
        self.assertIn("s3-no-lifecycle", rules(
            self.base(service="s3", has_lifecycle_policy=False, age_days=200)))
        self.assertEqual(rules(
            self.base(service="s3", has_lifecycle_policy=True, age_days=200)), [])

    def test_missing_tags_zero_saving(self):
        f = audit_resource(self.base(state="running", cpu_avg_pct_14d=55, tags={}))
        self.assertEqual(f[0]["rule"], "missing-cost-tags")
        self.assertEqual(f[0]["estimated_monthly_saving_usd"], 0.0)

    def test_audit_sorts_by_saving_and_totals(self):
        report = audit([
            self.base(id="small", service="elastic-ip", attached=False,
                      monthly_cost_usd=4.0),
            self.base(id="big", state="running", cpu_avg_pct_14d=1,
                      monthly_cost_usd=200.0),
        ])
        self.assertEqual(report["findings"][0]["resource_id"], "big")
        self.assertEqual(report["monthly_spend_usd"], 204.0)
        self.assertEqual(report["estimated_annual_saving_usd"],
                         round(report["estimated_monthly_saving_usd"] * 12, 2))

    def test_sample_data_counts(self):
        path = os.path.join(os.path.dirname(__file__), "..",
                            "sample-data", "inventory.json")
        with open(path, encoding="utf-8") as fh:
            report = audit(json.load(fh)["resources"])
        self.assertEqual(report["resources_reviewed"], 12)
        found = {f["rule"] for f in report["findings"]}
        self.assertTrue({"idle-ec2", "rightsize-ec2", "unattached-ebs",
                         "idle-rds", "idle-load-balancer"} <= found)
        self.assertGreater(report["estimated_monthly_saving_usd"], 400)


if __name__ == "__main__":
    unittest.main()
