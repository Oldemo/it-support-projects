# LinuxOps Help Desk Lab — Read-Only Triage Toolkit

**Olumide Boyowa** · Help Desk / IT Support Analyst (Dallas–Fort Worth, remote US) ·
[LinkedIn](https://linkedin.com/in/olumide-boyowa-ob) · oluboyowa@gmail.com

> Lab project, built following The Cloud Bootcamp program ("The LinuxOps
> Challenge"). This is my own implementation and write-up — no course
> material is reproduced here. The scripts were built and tested locally
> against synthetic fixtures and this workstation; I am not claiming they
> ran against a production fleet.

## The support problem this solves

Plenty of Tier 1/2 tickets touch a Linux box: *"the file server is slow,"*
*"the app service won't start,"* *"can this contractor still log in?"*,
*"someone keeps trying to sign in."* The first move on each is the same —
gather facts **before changing anything**. Restarting a service destroys
the logs that explain why it failed; granting sudo to "fix" access skips
the question of who already has it.

So this toolkit is deliberately **read-only**: four small tools that answer
the first-look questions, print a report you can paste into the ticket,
and exit non-zero when something needs attention (so they can also run
from cron).

## The tools

| Script | Ticket it answers | What it checks |
|---|---|---|
| `scripts/system_health_report.sh` | "The server is slow / down" | Uptime, load vs CPU count, RAM/swap, disk usage vs a threshold (default 85%), failed systemd units, top processes |
| `scripts/service_triage.sh` | "The app service is down" | Unit active? Enabled at boot? Status summary + last journal entries — without restarting anything |
| `scripts/user_access_audit.sh` | "Who can log in / who has sudo?" | Second UID 0 accounts, human login accounts, service accounts with a login shell, sudo/wheel/admin group members |
| `scripts/log_triage.py` | "Something weird in the logs" | Classifies auth/syslog lines (root sign-in, failed logins, sudo use/denied, service failures, disk/OOM), sorts worst-first, flags repeated failed sign-ins from one source |

## Usage

```bash
chmod +x scripts/*.sh scripts/*.py

./scripts/system_health_report.sh                 # add --output report.txt to save
./scripts/system_health_report.sh --disk-warn 90
./scripts/service_triage.sh sshd                  # or nginx, app-worker.service
./scripts/user_access_audit.sh
python3 scripts/log_triage.py sample-logs/auth-sample.log
python3 scripts/log_triage.py /var/log/auth.log --min-severity HIGH
```

Exit codes are part of the design: `0` clean, `1` findings/warnings,
`2` bad usage or unreadable input — the same convention across all four
tools, so a wrapper script or cron job can react without parsing text.

`sample-logs/auth-sample.log` is synthetic (documentation IP ranges,
fictional users) and tells a small story: a normal morning sign-in and
service restart, six failed `admin` sign-ins from one address, a denied
sudo attempt, a worker service failing, a disk-full error, a new account
created with a login shell, and a direct root sign-in. Triage output:
1 CRITICAL / 10 HIGH / 2 MEDIUM / 2 INFO, plus a brute-force pattern flag.

## Design decisions

- **Read-only, no sudo.** Every tool runs as a normal user and changes
  nothing. Triage that mutates the system is how a small ticket becomes
  an outage — and how evidence disappears.
- **Facts before fixes.** `service_triage.sh` refuses to restart anything;
  it surfaces the journal so the *first* error gets read, not the last.
  `docs/troubleshooting.md` maps each finding to the next step.
- **Least-privilege review, Linux edition.** The access audit is the
  `/etc/passwd` version of the group-based access in my
  [IAM lab](../aws-iam-roles-vs-users-policies/): humans get named
  accounts, service accounts get `nologin`, only root is UID 0, and sudo
  membership is a short, known list.
- **No crying wolf.** The health report skips tmpfs and single-file bind
  mounts (a container's `/etc/hosts` always reads 100% full), and the log
  triage only flags a brute-force pattern at 5+ failures from one
  user/source pair. Alerts nobody trusts get ignored.
- **Testable without a sacrificial server.** The audit reads
  `PASSWD_FILE`/`GROUP_FILE` overrides, so tests run against fixtures
  with a planted second UID 0 account; the log triage is pure Python
  over a file. Nothing in the test suite touches the real system.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 10 tests
bash tests/run_shell_tests.sh              # 12 checks
```

Shell tests cover syntax, argument validation (including rejecting shell
metacharacters in a service name), fixture-based audit findings, and a
live health-report run. Python tests cover classification precedence
(a denied sudo line also contains `COMMAND=` — the worse rule must win),
severity ordering, brute-force detection, and the sample log's expected
counts.

## Skills demonstrated

Linux administration (users/groups, UID/GID, login shells, sudo) ·
systemd unit states and journal triage · disk/memory/load diagnosis from
`/proc` and `df` · Bash scripting with strict argument handling and exit
codes · Python log parsing with unit tests · security review habits
(UID 0, brute-force patterns, root sign-in) · Tier 1/2 troubleshooting
method: gather, classify, then change.

## Validation

- `bash -n` on all scripts — passed.
- Python: `py_compile` passed; 10/10 unit tests passed.
- Shell test suite: 12/12 checks passed, including the fixture audit
  correctly flagging the planted UID 0 and service-shell findings.
- Health report and log triage run live during development; sample log
  triaged as 1 CRITICAL / 10 HIGH / 2 MEDIUM / 2 INFO with the
  brute-force flag raised.
- Not run against a production fleet; `service_triage.sh` needs a
  systemd host for live unit data and says so when systemctl is absent.
