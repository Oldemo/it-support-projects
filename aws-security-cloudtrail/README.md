# AWS Security with CloudTrail — Audit Logging & Alerting Lab

**Olumide Boyowa** · Help Desk / IT Support Analyst (Dallas–Fort Worth, remote US) ·
[LinkedIn](https://linkedin.com/in/olumide-boyowa-ob) · oluboyowa@gmail.com

> Lab project, built following The Cloud Bootcamp program. This is my own
> implementation and write-up of the architecture — no course material is
> reproduced here. It is a lab design, validated locally; I am not claiming
> it ran in a production account.

## The support problem this solves

A ticket lands: *"Someone changed permissions yesterday and now a shared
folder is exposed — who did it?"* Or: *"A former contractor's account just
signed in."* Without audit logging, the honest answer is "we can't tell."
CloudTrail is AWS's answer: it records API activity — who did what, when,
from which IP, and whether it succeeded — so support can reconstruct an
incident instead of guessing.

## Architecture

```
                 ┌────────────────────────────────────────────┐
 AWS account     │  CloudTrail trail (multi-region)           │
 activity  ─────►│  • global service events (IAM, sign-in)    │
 (console, CLI,  │  • log file validation (tamper evidence)  │
  SDK, services) │  • KMS-encrypted delivery                  │
                 └──────────────┬─────────────────────────────┘
                                │
              ┌─────────────────┴──────────────────┐
              ▼                                    ▼
   S3 bucket (archive)                  CloudWatch Logs group
   • private, versioned                 • 30-day retention
   • KMS encryption, TLS-only           • metric filters:
   • lifecycle expiry                     root use / no-MFA sign-in /
   • only CloudTrail may write            IAM changes / trail tampering /
                                          denied API calls
                                                    │
                                                    ▼
                                          CloudWatch alarms ──► SNS ──► email
```

Two delivery paths on purpose: S3 is the long-term, tamper-evident archive
you dig through during an investigation; CloudWatch Logs is the fast path
that turns the five scariest event types into alarms within minutes.

## Design decisions

- **Multi-region + global service events.** Attackers and mistakes don't
  stay in your home region, and IAM/sign-in events only appear if global
  events are included. One trail sees everything.
- **Log file validation on.** CloudTrail writes signed digest files, so
  edited or deleted log files can be detected. An audit log you can quietly
  rewrite is not an audit log.
- **KMS encryption with a scoped key policy.** Only this account's trail
  (matched by encryption context) can use the key to encrypt; key rotation
  is on. The bucket is private, versioned, TLS-only, and its policy lets
  only CloudTrail from this account write, only under `AWSLogs/<account>/`.
- **Five alarms, not fifty.** Root use, console sign-in without MFA, IAM
  permission changes, trail tampering, and denied API calls. Each maps to a
  concrete support/security action (see `docs/troubleshooting.md`); alert
  fatigue is how real incidents get ignored.
- **`force_destroy = false` on the log bucket.** Tearing down the lab should
  never silently delete the audit archive — emptying it is a deliberate step.
- **No account IDs or emails in the repo.** The account ID is read at apply
  time; the alert email is an optional variable in a gitignored tfvars file.

## Triage script

`scripts/cloudtrail_event_triage.py` reads a CloudTrail JSON export (no AWS
credentials needed) and sorts events CRITICAL → INFO with a plain-English
reason — the same "most urgent ticket first" habit from help-desk triage.
`sample-events/events.json` is synthetic data (documentation IP ranges,
example account ID) telling a small story: a normal morning, an approved
policy attach, an SSH port opened to the world, denied reads, a failed
sign-in, an attempt to stop logging, and root use.

```bash
python3 scripts/cloudtrail_event_triage.py sample-events/events.json
python3 scripts/cloudtrail_event_triage.py sample-events/events.json --min-severity HIGH
python3 -m unittest discover -s tests -v
```

## Deploying it (your own AWS account)

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set alert_email if wanted
terraform init
terraform plan
terraform apply
```

Then confirm the SNS subscription email, or alarms notify nobody. Verify:
sign in to the console, wait a few minutes, and search the CloudWatch log
group (or `aws cloudtrail lookup-events`) for your `ConsoleLogin`. Test an
alarm safely by attempting an action your user is denied and watching the
`unauthorized-api-calls` alarm. **Cleanup:** `terraform destroy`, then
manually empty and delete the log bucket (deliberate, see above). Cost note:
a trail's first copy of management events is free; S3 storage, KMS, and
CloudWatch Logs/alarms are small but not zero — destroy the lab when done.

## Skills demonstrated

AWS CloudTrail (multi-region trails, global events, log validation) ·
CloudWatch Logs metric filters & alarms · SNS alerting · S3 bucket policies
and lifecycle · KMS key policies and encryption context · IAM roles for
service delivery · Terraform · Python log triage with unit tests ·
incident-response thinking for Tier 1/2 support.

## Validation

- `terraform fmt -check` and `terraform validate` — passed (see commit history).
- Python triage script: 12 unit tests passed, including the synthetic
  incident sample (2 CRITICAL / 3 HIGH / 1 MEDIUM / 2 INFO).
- Not deployed to a live account as part of this lab write-up; `terraform
  plan` requires your own AWS credentials.
