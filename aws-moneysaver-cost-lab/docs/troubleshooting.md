# Cost spike playbook — "why is the bill high?"

For the ticket every cloud team eventually gets. Work top-down; do not
delete anything until an owner confirms.

## 1. Scope the spike before touching resources
- Cost Explorer: group by service, then by usage type, daily granularity.
  Note the exact day the step-change starts — that date is your best clue.
- Compare against change history: deploys, load tests, migrations,
  new regions. A spike with a matching change ticket is usually explained.
- Check whether it is usage or rate: same usage at a higher price means a
  discount/reservation expired, not a runaway resource.

## 2. Usual suspects, in order
| Symptom in Cost Explorer | Likely cause | First check |
|---|---|---|
| EC2-Other jumps | EBS volumes/snapshots, NAT gateway data | Unattached volumes; NAT bytes (a chatty app in a private subnet) |
| Data transfer jumps | Cross-AZ/region traffic, egress | Which service, which region pair |
| RDS jumps | Storage autoscaling, backup retention, Multi-AZ left on in dev | Instance list vs who owns each |
| S3 jumps | Versioning without lifecycle, many small objects, requests | Bucket metrics + lifecycle rules |
| Brand-new service line | Someone launched something new — or a key leaked | CloudTrail: who created it, from where |

## 3. Rule out compromise early
An unexplained spike in a new region or a GPU instance type is a security
event until proven otherwise: check CloudTrail for CreateInstances /
RunInstances by unusual principals, disable suspect keys, then clean up.
Cost anomaly alerts (see `terraform/`) exist to start this clock early.

## 4. Clean up safely
- Snapshot before delete; tag the snapshot with source id and date.
- Stop before terminate when unsure — a stopped week proves nobody
  screams, and it is reversible.
- Release unused Elastic IPs only after checking DNS/allowlists.
- Rightsize on peak + memory, not average CPU alone.
- Record owner, action, and estimated saving in the ticket; re-check
  Cost Explorer in 7 days to confirm the saving actually landed.

## 5. Prevent the repeat
- Owner/Environment tags on everything; untagged spend gets a weekly nag.
- Budgets at 80/100/forecast and anomaly alerts (this repo's Terraform).
- Lifecycle policies on buckets and snapshot retention by default.
- Dev/test schedules: stop non-prod nights and weekends.
