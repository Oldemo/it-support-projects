#!/usr/bin/env python3
"""Read-only AWS cost-waste audit over an exported inventory file.

Input is a JSON list of resources (or {"resources": [...]}) exported from
whatever inventory tool you use. Each resource needs at least:
  id, service, monthly_cost_usd
Optional signals the rules use when present:
  state, attached, age_days, cpu_avg_pct_14d, connections_avg_14d,
  requests_14d, has_lifecycle_policy, tags {Owner, Environment, ...}

The tool never calls AWS and never deletes anything. It ranks likely
waste by estimated monthly saving and attaches a guardrail to every
finding, because the expensive mistake is deleting the wrong thing.
Exit codes: 0 = no findings, 1 = findings, 2 = bad input.
"""
import json
import sys

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
REQUIRED_TAGS = ("Owner", "Environment")


def finding(resource, severity, rule, saving_fraction, action, guardrail):
    cost = float(resource.get("monthly_cost_usd", 0))
    return {
        "resource_id": resource.get("id", "<unknown>"),
        "service": resource.get("service", "<unknown>"),
        "severity": severity,
        "rule": rule,
        "monthly_cost_usd": round(cost, 2),
        "estimated_monthly_saving_usd": round(cost * saving_fraction, 2),
        "action": action,
        "guardrail": guardrail,
    }


def audit_resource(r):
    """Return all findings for one resource. Pure function, unit-tested."""
    out = []
    service = str(r.get("service", "")).lower()
    state = str(r.get("state", "")).lower()
    cpu = r.get("cpu_avg_pct_14d")
    age = r.get("age_days", 0) or 0

    if service == "ec2" and state == "running" and cpu is not None:
        if cpu < 5:
            out.append(finding(r, "HIGH", "idle-ec2", 0.90,
                "Confirm owner, then stop or terminate; EBS cost remains if stopped",
                "Snapshot volumes first; check for scheduled/month-end jobs a 14-day average hides"))
        elif cpu < 20:
            out.append(finding(r, "MEDIUM", "rightsize-ec2", 0.40,
                "Rightsize one instance family step down and watch for a week",
                "Check memory and peak CPU, not just the average, before downsizing"))

    if service == "ec2" and state == "stopped" and age > 30:
        out.append(finding(r, "MEDIUM", "stopped-ec2-old", 0.50,
            "Ask owner to justify keeping it; snapshot and terminate if unclaimed",
            "A stopped instance still bills for EBS; confirm no license/compliance hold"))

    if service == "ebs" and r.get("attached") is False and age > 7:
        out.append(finding(r, "HIGH", "unattached-ebs", 1.00,
            "Snapshot if data may matter, then delete the volume",
            "Confirm it is not a detached-for-recovery volume; tag the snapshot with the source id"))

    if service == "snapshot" and age > 90 and (r.get("tags") or {}).get("Keep") != "true":
        out.append(finding(r, "MEDIUM", "old-snapshot", 1.00,
            "Delete snapshots past the retention need, or tag Keep=true with a reason",
            "Check backup policy / legal hold before deleting the only restore point"))

    if service == "elastic-ip" and r.get("attached") is False:
        out.append(finding(r, "HIGH", "unused-elastic-ip", 1.00,
            "Release the address",
            "Check DNS records and allowlists that may still point at it"))

    if service == "rds" and cpu is not None and cpu < 5 \
            and (r.get("connections_avg_14d") or 0) == 0:
        out.append(finding(r, "HIGH", "idle-rds", 0.80,
            "Take a final snapshot, then stop (7-day limit) or delete",
            "Confirm no reporting/ETL job connects monthly; snapshot is the undo button"))

    if service in ("alb", "elb", "load-balancer") and (r.get("requests_14d") or 0) == 0:
        out.append(finding(r, "HIGH", "idle-load-balancer", 1.00,
            "Delete the load balancer if no target group serves traffic",
            "Check Route 53 alias records and any failover role first"))

    if service == "s3" and r.get("has_lifecycle_policy") is False and age > 90:
        out.append(finding(r, "LOW", "s3-no-lifecycle", 0.30,
            "Add a lifecycle rule: infrequent-access, then archive/expire by data class",
            "Agree retention with the data owner; lifecycle deletes are hard to undo"))

    tags = r.get("tags") or {}
    missing = [t for t in REQUIRED_TAGS if not tags.get(t)]
    if missing:
        out.append(finding(r, "LOW", "missing-cost-tags", 0.0,
            f"Tag {'/'.join(missing)} so cost can be charged back to a team",
            "Untagged spend has no owner to ask before cleanup — fix tags first"))

    return out


def audit(resources):
    findings = []
    for r in resources:
        findings.extend(audit_resource(r))
    findings.sort(key=lambda f: (-f["estimated_monthly_saving_usd"],
                                 SEVERITY_ORDER[f["severity"]],
                                 f["resource_id"]))
    total = round(sum(float(r.get("monthly_cost_usd", 0)) for r in resources), 2)
    saving = round(sum(f["estimated_monthly_saving_usd"] for f in findings), 2)
    return {
        "resources_reviewed": len(resources),
        "monthly_spend_usd": total,
        "estimated_monthly_saving_usd": saving,
        "estimated_annual_saving_usd": round(saving * 12, 2),
        "saving_pct_of_spend": round(100 * saving / total, 1) if total else 0.0,
        "findings": findings,
    }


def load(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    resources = data["resources"] if isinstance(data, dict) else data
    if not isinstance(resources, list) or not all(isinstance(r, dict) for r in resources):
        raise ValueError("expected a JSON list of resources or {\"resources\": [...]}")
    for r in resources:
        if "id" not in r or "service" not in r or "monthly_cost_usd" not in r:
            raise ValueError(f"resource missing id/service/monthly_cost_usd: {r!r}")
    return resources


def main(argv):
    if len(argv) != 2:
        print("usage: cost_audit.py <inventory.json>", file=sys.stderr)
        return 2
    try:
        report = audit(load(argv[1]))
    except (OSError, ValueError, KeyError) as exc:
        print(f"bad input: {exc}", file=sys.stderr)
        return 2
    print(f"Reviewed {report['resources_reviewed']} resources, "
          f"${report['monthly_spend_usd']:.2f}/month")
    print(f"Estimated saving: ${report['estimated_monthly_saving_usd']:.2f}/month "
          f"(${report['estimated_annual_saving_usd']:.2f}/year, "
          f"{report['saving_pct_of_spend']}% of spend)\n")
    for f in report["findings"]:
        print(f"[{f['severity']}] {f['resource_id']} ({f['service']}) {f['rule']}: "
              f"save ~${f['estimated_monthly_saving_usd']:.2f}/mo of "
              f"${f['monthly_cost_usd']:.2f}/mo")
        print(f"    action:    {f['action']}")
        print(f"    guardrail: {f['guardrail']}")
    if not report["findings"]:
        print("No waste findings. Keep the budget alarms on anyway.")
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
