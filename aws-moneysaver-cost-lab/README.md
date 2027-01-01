# AWS MoneySaver Cost Lab — find the waste, guard the delete key

Built following The Cloud Bootcamp program ("The MoneySaver Challenge");
this is my own implementation and write-up, not course material. Honest
framing: a lab with synthetic inventory data; the Terraform is validated,
not deployed to a live account.

## Why this project

"Why is the AWS bill so high?" lands on support long before it lands on
finance. The skill is not deleting things — it is ranking likely waste by
dollars, proving each candidate is really idle, and attaching a guardrail
so cleanup never becomes an outage. This lab does that in two halves:
find the waste you already have, and alarm so new waste gets caught early.

## What's here

| Path | What it does |
|---|---|
| `scripts/cost_audit.py` | Read-only audit of an exported inventory JSON: idle/rightsize EC2, stopped-old instances, unattached EBS, old snapshots, unused Elastic IPs, idle RDS, idle load balancers, S3 without lifecycle, missing Owner/Environment tags — ranked by estimated monthly saving, each with action + guardrail |
| `sample-data/inventory.json` | Synthetic 12-resource inventory: healthy production next to forgotten waste |
| `terraform/` | Monthly AWS Budget (alerts at 80% actual, 100% actual, 100% forecast) + Cost Anomaly Detection per service, email alerts |
| `tests/` | 14 unit tests, including the Keep=true snapshot exemption and zero-connection RDS rule |
| `docs/troubleshooting.md` | Cost-spike playbook: scope in Cost Explorer, usual suspects, compromise check, safe cleanup, prevention |

## Design decisions

- **Ranked by dollars, not by count.** Ten $3 findings matter less than
  one idle $220 database. Findings sort by estimated monthly saving.
- **Every finding carries a guardrail.** Snapshot before delete, check
  DNS before releasing an IP, check month-end jobs a 14-day CPU average
  hides. The expensive mistake is deleting the wrong thing confidently.
- **Estimates are labeled estimates.** Stopping EC2 saves compute, not
  EBS, so idle-EC2 saving is modeled at 90%, idle RDS at 80%, rightsizing
  at 40% — honest fractions instead of pretending the whole line vanishes.
- **Exemptions are explicit.** A snapshot tagged `Keep=true` (legal hold)
  is never flagged; recent unattached volumes get a 7-day grace period
  because detach-then-reattach is a normal recovery move.
- **Tags are a cost control.** Missing Owner/Environment is a finding
  with $0 saving — untagged spend has nobody to ask before cleanup.
- **Two alarm speeds.** The budget catches the slow creep monthly;
  anomaly detection catches the sudden spike (runaway job, leaked key)
  within a day.

## Run it

```bash
python3 scripts/cost_audit.py sample-data/inventory.json
# Reviewed 12 resources, $935.65/month
# Estimated saving: $542.65/month ($6511.80/year, 58.0% of spend)
# [HIGH] db-idle-reports (rds) idle-rds: save ~$176.00/mo ...
# exit code 1 = findings, 0 = clean, 2 = bad input

python3 -m unittest discover -s tests -v

cd terraform
cp terraform.tfvars.example terraform.tfvars   # set alert_email + budget
terraform init && terraform plan               # review before any apply
```

To audit a real account, export your inventory (id, service,
monthly_cost_usd, plus state/cpu/attached/age/tags where you have them)
into the same JSON shape. The script makes no AWS calls.

## Validation

- Python compile passed for the audit script and tests.
- Unit tests: 14/14 passed.
- Sample run: 12 resources, $935.65/month spend, 10 findings,
  $542.65/month estimated saving (58.0%), worst first.
- Terraform: `terraform fmt -check` and `terraform validate` passed
  (Terraform 1.9.8). Not deployed; no live account was billed.

## Skills demonstrated

AWS cost management (Budgets, Cost Anomaly Detection, Cost Explorer
triage), idle-resource identification across EC2/EBS/snapshots/RDS/ALB/
S3/Elastic IP, rightsizing judgment, tagging for chargeback, safe-cleanup
guardrails, Terraform, and Python tooling with tests — documented for the
next technician who gets the "bill is high" ticket.
