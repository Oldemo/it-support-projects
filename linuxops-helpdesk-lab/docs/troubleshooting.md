# Linux Triage Playbook — From Finding to Next Step

The toolkit gathers facts; this page is what to do with them. Golden rule
for every row: note the finding in the ticket **before** changing anything,
and make one change at a time so you know what fixed it.

## "The server is slow" — `system_health_report.sh`

| Finding | Likely cause | Next step |
|---|---|---|
| Disk ≥ 85–90% | Logs, old kernels, a runaway app writing files | `du -sh` down the big mount; check `/var/log` first. Never delete blindly — rotate/compress, and find *what* is filling it or it refills |
| Load > CPU count, low CPU idle | Too many runnable processes, or processes stuck in uninterruptible sleep (D state — usually disk/NFS) | `top`, then `ps` for D-state processes; check storage health before killing anything |
| RAM ≥ 90%, swap in use | Memory leak or an undersized box | Top processes by `%mem`; check the journal for OOM-killer entries (`log_triage.py` flags them CRITICAL) |
| Failed systemd units | A dependency died, config error after an update | `service_triage.sh <unit>` and read the first journal error |
| Recently rebooted (short uptime) | Patching, power, crash | Ask what changed; check `journalctl -b -1` for the previous boot's last words |

## "The service is down" — `service_triage.sh`

1. **Active = failed:** read the journal top-down for the *first* error —
   config syntax, missing file, port already in use, and permission denied
   are the usual four. Fix that, then `systemctl restart`, then verify.
2. **Active = inactive, enabled = disabled:** it was never set to start at
   boot. If it should run, `systemctl enable --now` after confirming with
   the owner — this is a change, ticket it.
3. **Active but users still can't connect:** the unit is up, so move outward —
   is it listening on the expected port (`ss -tlnp`), is the firewall open,
   is DNS resolving to this host, is a dependency (database, NFS) down?
4. **Flapping (restarting repeatedly):** check `systemctl status` restart
   counter and the journal timestamps; a service that starts and dies on a
   timer usually has a bad config or an expired credential/secret.

## "Who has access?" — `user_access_audit.sh`

| Finding | Why it matters | Next step |
|---|---|---|
| Second UID 0 account | Full root equivalence under another name — backdoor or forgotten admin | Escalate to the system owner/security before touching it; check last login and who created it |
| Service account with `/bin/bash` | If that service is compromised, the attacker gets a shell | Confirm with the app owner, then set `nologin` via `usermod -s` in a change window |
| Unknown name in sudo group | Standing full-admin access | Verify against the current team roster; remove leavers promptly (`gpasswd -d`) |
| Login user with missing home | Broken profile, failed provisioning, or a half-deleted account | Check whether the person still needs access; recreate home or disable the account properly |

## "Something in the logs" — `log_triage.py`

| Finding | Next step |
|---|---|
| Repeated failed sign-ins, one source | Confirm whether the account exists and whether any attempt *succeeded* after the failures; consider fail2ban / key-only SSH / source allow-listing; escalate if a success follows |
| Direct root sign-in | Verify who and why; normal path is named user + sudo (auditable). Disable root SSH login (`PermitRootLogin no`) once confirmed safe |
| Sudo denied | Often a new starter or a script running as the wrong user; grant via group membership, never by editing sudoers for one person ad hoc |
| Account created | Match it to a ticket/change. Unmatched account creation is an incident until explained |
| OOM killer / disk full | See the health-report rows above; both are capacity tickets, not mysteries |

## Escalate instead of fixing when

- A UID 0 account or root sign-in can't be explained by the owner.
- Failed sign-ins are followed by a success from the same source.
- The fix needs a reboot, a kernel change, or downtime on a shared service.
- You don't have a rollback. "Restart and hope" is not a plan.
