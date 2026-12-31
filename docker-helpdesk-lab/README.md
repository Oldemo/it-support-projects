# Docker Help Desk Lab — containers you can support, not just start

Built following The Cloud Bootcamp program ("Docker: Installation to
Orchestration"); this is my own implementation and write-up, not course
material. Honest framing: a lab I built and tested locally — the triage tool
and app logic are unit-tested; treat the image/Compose files as the deployable
artifact to run on any Docker host.

## Why this project

More of the software a help desk supports now ships as containers. When a user
says "the app is down," the fix starts with reading container state correctly —
exit code, health, restart count, OOM kills — instead of restarting first and
destroying the evidence. This lab covers both sides: building a hardened image
and orchestrating it with Compose, plus a read-only triage tool for the ticket.

## What's here

| Path | What it does |
|---|---|
| `app/app.py` | Tiny ticket status board (Python stdlib only): `GET /health`, `GET /tickets?status=open` |
| `app/Dockerfile` | Pinned Alpine base, non-root user, `HEALTHCHECK` against `/health` |
| `compose.yaml` | One hardened service: loopback-only port, read-only rootfs, all capabilities dropped, `no-new-privileges`, CPU/memory limits, log rotation, `unless-stopped` restart |
| `scripts/container_triage.py` | Read-only triage of a `docker inspect` export, findings worst-first |
| `sample-data/containers.json` | Synthetic export: one healthy service, one crash-looping legacy container |
| `tests/` | 13 unit tests (triage rules + app payloads) |
| `docs/troubleshooting.md` | Tier 1/2 container playbook: exit codes, crash loops, unhealthy-but-running, disk, networking |

## Design decisions

- **Pinned everything.** `python:3.12.7-alpine3.20` and `ticket-board:1.0.0`,
  never `latest` — a floating tag means Tuesday's rebuild is not Monday's app.
- **Non-root, read-only, capability-free.** The app needs none of root, a
  writable filesystem, or Linux capabilities, so it gets none of them. A
  compromise lands in a small, unprivileged box.
- **Health is not "process running."** The healthcheck calls `/health`, so
  Compose can report `(healthy)` vs merely `Up` — the exact distinction behind
  "unhealthy but running" tickets.
- **Loopback-only publishing in the lab.** `127.0.0.1:8080:8080` keeps the
  service off the LAN until exposure is a deliberate decision.
- **Triage is read-only and explainable.** Explicit rules over an inspect
  export (OOM kill, non-zero exit, unhealthy, restart loop ≥5, privileged,
  root user, unpinned image, wildcard port, missing healthcheck/restart
  policy), each finding carrying its next step. Exit codes: 0 clean,
  1 findings, 2 bad input.

## Run it

```bash
docker compose up --build -d
curl localhost:8080/health          # {"status": "ok", "tickets": 3}
curl "localhost:8080/tickets?status=open"
docker compose ps                   # STATUS shows (healthy)
docker compose down

# Triage any host's containers without touching them:
docker inspect $(docker ps -aq) > containers.json
python3 scripts/container_triage.py containers.json

# Or against the synthetic sample (1 healthy, 1 legacy):
python3 scripts/container_triage.py sample-data/containers.json
```

## Validation

- Python compile passed for app, triage script, and tests.
- Unit tests: 13/13 passed, including the sample-data counts
  (2 CRITICAL / 3 HIGH / 3 MEDIUM / 2 LOW, all on the legacy container).
- `compose.yaml` parsed as YAML and checked for the hardening settings above.
- Not run on a live Docker host in this environment (no Docker daemon here);
  the image build is the first step on a Docker machine, per the commands above.

## Skills demonstrated

Docker image authoring (pinning, non-root, healthchecks, `.dockerignore`),
Compose orchestration (networks, restart policy, resource limits, log
rotation, hardening flags), container troubleshooting (exit codes, OOM,
crash loops, health vs liveness), Python tooling with tests, and documenting
for the next technician.
