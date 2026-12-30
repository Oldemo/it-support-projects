# StreamGuard Alert Lab

Monitoring that pages a human only when it matters — built following The
Cloud Bootcamp program ("The StreamGuard Alert Challenge" theme), as my
own implementation. No course material is reproduced here; the
architecture, code, rules, and sample data are original.

**Honest framing:** this is a lab project. The Python engine is tested
locally with synthetic events; the Terraform is validated but was not
deployed to a live AWS account.

## The problem

Most monitoring pain is not missing alerts — it is alert fatigue: forty
identical pages for one outage, warnings nobody reads, and the silent
failure (backup job dead for two days) that no threshold ever catches.
StreamGuard is my small, explainable answer, built twice:

1. **A Python alert engine** (`scripts/streamguard.py`) that evaluates an
   exported event stream against explicit rules — the logic, testable
   anywhere, zero dependencies.
2. **The same design in AWS** (`terraform/`): CloudWatch metric alarms,
   log metric filters, a composite alarm, SNS notifications, and a
   dashboard.

## Three rule types cover most Tier 1 monitoring

| Rule type | Catches | Python example | AWS equivalent |
|---|---|---|---|
| Threshold | A metric crosses a line | CPU ≥ 80% warning, ≥ 95% critical | EC2 `CPUUtilization` alarm, 3 × 5 min |
| Rate | Too many events in a window | 5 failed sign-ins in 10 min | Log metric filter on `ERROR` + alarm |
| Heartbeat | An expected event goes missing | Daily backup silent > 25 h | `HEARTBEAT` filter + `treat_missing_data = "breaching"` |

Plus two behaviors that keep alerts trustworthy:

- **Deduplication with cooldown** — repeats of the same fingerprint are
  counted, not re-paged. One outage, one alert, with a repeat count.
- **Escalation on repetition** — a warning that keeps firing is promoted
  to critical. Persistent beats loud.

A composite alarm (`service-unhealthy`) rolls the individual alarms into
one on-call signal, while the dashboard keeps the detail one click away.

## Design decisions

- **Silence is a signal.** Missing data is treated as breaching for CPU,
  status check, and heartbeat alarms — a dead agent looks exactly like a
  healthy quiet system unless you alarm on absence. The error-burst alarm
  deliberately uses `notBreaching`, because "no errors" and "no logs"
  are different statements and the heartbeat alarm owns the second one.
- **Sustained, not spiky.** CPU must stay high for three consecutive
  5-minute periods before paging; a one-minute spike is a graph, not an
  incident.
- **Explicit rules, no ML.** Every alert names the rule, observed value,
  and threshold, so a technician can explain it, tune it, or override it.
- **Read-only engine, one notification path.** The Python tool only
  reports (exit codes: `0` quiet, `1` alerts, `2` bad input). In AWS,
  everything notifies one SNS topic, so adding email/SMS/a ticketing
  webhook later is one subscription, not five alarm edits.
- **OK actions too.** Recovery notifications close the loop, so nobody
  wonders whether the 2 a.m. page is still live.

## Usage

```bash
# Evaluate the synthetic stream against the sample rules
python3 scripts/streamguard.py sample-data/events.jsonl --rules sample-data/rules.json

# Machine-readable output for cron / ticketing integration
python3 scripts/streamguard.py sample-data/events.jsonl --rules sample-data/rules.json --json

# Run the tests
python3 -m unittest discover -s tests -v

# AWS side (validated, not deployed in this lab)
cd terraform && cp terraform.tfvars.example terraform.tfvars  # fill in instance_id
terraform init && terraform plan
```

Sample run: CPU warning on `app-srv-01` escalates to critical after
repeating, the near-full disk pages immediately, six failed VPN sign-ins
inside ten minutes trip the rate rule, and the backup that skipped a day
trips the heartbeat rule — four alerts, duplicates suppressed.

## Skills demonstrated

- Monitoring/alerting design: thresholds, rate windows, heartbeat /
  missing-data alarms, composite alarms, deduplication, escalation
- AWS CloudWatch (metric alarms, log metric filters, dashboards), SNS
  notification routing, Terraform infrastructure as code
- Python stream processing with sliding windows, unit tests, exit-code
  contracts, synthetic test data
- Operations judgment: alert fatigue, sustained-vs-spike paging,
  recovery notifications, honest lab framing

## What I would improve next

- Route SNS to a ticketing webhook so alerts open incidents with the
  runbook link attached, and auto-close on OK.
- Anomaly detection / dynamic thresholds for metrics with daily cycles,
  compared against the static rules to measure false positives.
- Maintenance-window suppression so planned patching does not page.
- Ship the Python engine as a Lambda behind EventBridge for streams
  CloudWatch filters cannot express.

See `docs/troubleshooting.md` for how I would debug a false page, a
missing alert, and a heartbeat alarm that will not clear.
