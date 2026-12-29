# Help Desk Automation Lab

Small, safe automations for the repetitive parts of Tier 1 support — built
following The Cloud Bootcamp program ("The Automate Challenge" theme), as my
own implementation. No course material is reproduced here; the architecture,
code, and sample data are original.

**Honest framing:** this is a lab project tested locally with synthetic data.
It does not connect to a live ticketing system, Active Directory, or
Microsoft 365. That is deliberate — see "Design decisions" below.

## What it automates

| Tool | Input | Output |
|---|---|---|
| `scripts/ticket_triage.py` | Exported tickets (JSON) | Each ticket classified, prioritized P1–P4, SLA due time computed, breached/at-risk flagged, likely duplicates grouped |
| `scripts/onboarding_planner.py` | HR new-hire export (CSV) | Dry-run provisioning checklist per hire: suggested username (collision- and accent-aware), department security groups, license/MFA/Intune steps, warnings for unknown departments |
| `scripts/daily_digest.py` | Both of the above | One morning summary: queue health, SLA risks, duplicates to merge, onboarding plans awaiting approval |

Shared logic lives in `scripts/automation_core.py` (classification rules,
priority/SLA math, username generation, onboarding plans) so each tool stays
thin and the rules are unit-tested in one place.

## Design decisions

- **Dry-run / read-only by default.** The scripts read exports and produce
  plans and reports; they never write to identity or ticketing systems.
  Automation around accounts should propose, a human should approve —
  especially for onboarding, where a wrong group assignment is a security
  issue, not just a typo.
- **Rules are explicit and ordered.** Security and multi-user impact outrank
  everything (a compromised account or a team-wide outage is P1; one person's
  lockout is P3). First matching category rule wins, so specific patterns are
  checked before generic ones. No machine learning — a Tier 1 queue needs
  decisions a technician can explain and override.
- **SLA math, not vibes.** Each priority has an hour target (P1: 1h, P2: 4h,
  P3: 8h, P4: 24h). "At-risk" means less than 25% of the window remains, so
  the digest surfaces tickets *before* they breach.
- **Exit codes as an interface.** `0` healthy, `1` attention needed,
  `2` bad input — consistent across all three tools, so cron, Task Scheduler,
  or GitHub Actions can react without parsing report text.
- **Zero dependencies.** Python 3 standard library only; runs anywhere,
  nothing to install, nothing to break on a locked-down support workstation.
- **Username collisions handled.** Accents are folded (`García` → `egarcia`),
  existing usernames are checked, and two same-initial hires in one batch get
  distinct names (`sreed`, `sreed2`).

## Usage

```bash
# Triage the sample queue as of a fixed time (reproducible)
python3 scripts/ticket_triage.py sample-data/tickets.json --now 2026-12-29T15:00:00Z

# Build onboarding checklists from the sample HR export
python3 scripts/onboarding_planner.py sample-data/new_hires.csv

# Morning digest combining both
python3 scripts/daily_digest.py sample-data/tickets.json sample-data/new_hires.csv --now 2026-12-29T15:00:00Z

# Machine-readable output for either tool
python3 scripts/ticket_triage.py sample-data/tickets.json --json

# Run the tests
python3 -m unittest discover -s tests -v
```

Sample run highlights: the team-wide sign-in outage is classified P1, the
day-old shared-mailbox ticket is flagged at-risk before its SLA breaches, the
duplicate VPN tickets from the same requester are grouped
for merging, and the "Logistics" hire produces a warning with only
`SG-AllStaff` assigned instead of guessing at group access.

## Skills demonstrated

- Python automation for IT support workflows (parsing JSON/CSV exports,
  rule-based classification, SLA computation, report generation)
- Tier 1 operations judgment: priority/SLA models, duplicate detection,
  least-privilege onboarding (group-based access, MFA, Intune compliance)
- Safe automation patterns: dry-run plans, human approval, exit-code
  contracts, synthetic test data, unit tests
- Identity basics: username conventions, collision handling, security groups

## What I would improve next

- Read from a real ticketing API (Freshservice/ServiceNow) instead of exports,
  still read-only, with write-back only behind an explicit `--apply` flag and
  an approval step.
- Business-hours SLA clocks (pause overnight/weekends) instead of wall-clock.
- Post the digest to Teams/email on a schedule and track breach trends weekly.
- A feedback loop: when a technician overrides a category/priority, log it so
  the rules can be tuned with real data.

See `docs/troubleshooting.md` for how I would debug wrong classifications,
SLA surprises, and onboarding warnings.
