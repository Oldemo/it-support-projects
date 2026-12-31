# Container troubleshooting playbook (Tier 1/2)

Rule zero: **read before you restart.** A restart destroys the exit code, the
last log lines, and the restart count that explain the failure.

## "The app is down" (containerised service)

1. `docker compose ps` / `docker ps -a` — running, exited, restarting, unhealthy?
2. `docker inspect <name>` — exit code, OOMKilled, restart count, health status.
   Or export and triage: `docker inspect $(docker ps -aq) > c.json` then
   `python3 scripts/container_triage.py c.json`.
3. `docker logs --tail 100 <name>` — first error, not the last repeated one.
4. `docker stats --no-stream` — pinned CPU/memory points at limits or a leak.
5. Only then restart once, and watch it come up healthy.

## Exit codes worth memorising

| Code | Usually means |
|---|---|
| 0 | Clean exit — the process finished or was stopped on purpose |
| 1 | Application error — read the logs |
| 126 / 127 | Command not executable / not found — wrong entrypoint or missing file in image |
| 137 | SIGKILL — often the OOM killer (check `OOMKilled`) or `docker kill` |
| 139 | Segfault in the application |
| 143 | SIGTERM — normal `docker stop` shutdown |

## Common tickets

- **Crash loop / Restarting**: first log error is the cause (missing env var,
  cannot reach DB, bad config). Fix the cause; the restart policy only retries.
- **Unhealthy but running**: process alive, app not answering — check the
  health endpoint, port, and dependencies from inside the container
  (`docker exec <name> wget -qO- localhost:8080/health` or the app's own tool).
- **Port already allocated**: something else owns the host port
  (`ss -tlnp | grep 8080`); change the host side of the mapping, not the app.
- **Works on my machine, image differs**: unpinned `latest` tag — pin versions,
  compare `docker images` digests between hosts.
- **Disk full on the Docker host**: `docker system df` first; prune only with
  approval — `docker system prune -a` deletes images someone may still need,
  and volumes hold data.
- **Container cannot reach another service**: same Compose network? Use the
  service name as hostname, not `localhost` (inside a container, localhost is
  the container itself).
- **Data gone after recreate**: it was in the container's writable layer, not a
  volume. Containers are disposable; volumes are the persistence boundary.

## Escalate with facts

Attach to the ticket: container name/image tag, status + exit code, restart
count, last 50 log lines, host disk/memory, and what changed recently. That is
the difference between "it's down" and a five-minute fix.
