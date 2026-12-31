#!/usr/bin/env python3
"""Read-only triage of a `docker inspect` export.

Support reality: a user says "the app is down" and the app is a container.
Before restarting anything (which destroys the evidence), export the facts:

    docker inspect $(docker ps -aq) > containers.json
    python3 scripts/container_triage.py containers.json

Findings are sorted worst-first so the first line is the first thing to fix.
Exit codes: 0 = no findings, 1 = findings present, 2 = bad input.
"""
import json
import sys

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
RESTART_LOOP_THRESHOLD = 5


def _name(container):
    return (container.get("Name") or container.get("Id", "?")[:12]).lstrip("/")


def triage(container):
    """Return a list of (severity, container, message) findings."""
    findings = []
    name = _name(container)
    state = container.get("State") or {}
    config = container.get("Config") or {}
    host = container.get("HostConfig") or {}

    if state.get("OOMKilled"):
        findings.append(("CRITICAL", name,
                         "killed by the OOM killer - raise the memory limit or fix the leak, "
                         "then check dmesg / docker events for the kill time"))
    if state.get("Status") == "exited" and state.get("ExitCode") not in (0, None):
        findings.append(("CRITICAL", name,
                         f"exited with code {state['ExitCode']} - read the last log lines "
                         "before restarting (docker logs --tail 100)"))
    health = (state.get("Health") or {}).get("Status")
    if health == "unhealthy":
        findings.append(("HIGH", name,
                         "healthcheck failing while the process runs - the app is up but not "
                         "answering; check the health endpoint from inside the container"))
    restarts = container.get("RestartCount") or 0
    if restarts >= RESTART_LOOP_THRESHOLD:
        findings.append(("HIGH", name,
                         f"restarted {restarts} times - likely a crash loop; fix the first "
                         "error in the logs instead of letting the restart policy retry"))
    if host.get("Privileged"):
        findings.append(("HIGH", name,
                         "running privileged - it has host-level access; remove --privileged "
                         "unless a documented hardware need requires it"))
    if not config.get("User"):
        findings.append(("MEDIUM", name,
                         "no USER set, so it runs as root in the container - add a non-root "
                         "user to the image"))
    image = config.get("Image") or ""
    if image.endswith(":latest") or (":" not in image.rsplit("/", 1)[-1]):
        findings.append(("MEDIUM", name,
                         f"image '{image or '?'}' is unpinned (latest) - pin a version tag or "
                         "digest so rebuilds are reproducible"))
    if not (config.get("Healthcheck") or {}).get("Test"):
        findings.append(("LOW", name,
                         "no healthcheck defined - the orchestrator can only see the process, "
                         "not whether the app answers"))
    for port, bindings in (host.get("PortBindings") or {}).items():
        for binding in bindings or []:
            if (binding or {}).get("HostIp") in ("", "0.0.0.0", "::"):
                findings.append(("MEDIUM", name,
                                 f"port {port} published on all interfaces - bind to "
                                 "127.0.0.1 unless LAN/internet access is intended"))
    if not (host.get("RestartPolicy") or {}).get("Name"):
        findings.append(("LOW", name,
                         "no restart policy - it will not come back after a host reboot"))
    return findings


def triage_all(containers):
    findings = [f for c in containers for f in triage(c)]
    return sorted(findings, key=lambda f: (SEVERITY_ORDER[f[0]], f[1], f[2]))


def main(argv):
    if len(argv) != 2:
        print("usage: container_triage.py <docker-inspect.json>", file=sys.stderr)
        return 2
    try:
        with open(argv[1], encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read inspect export: {exc}", file=sys.stderr)
        return 2
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        print("expected a JSON array from `docker inspect`", file=sys.stderr)
        return 2

    findings = triage_all(data)
    counts = {level: 0 for level in SEVERITY_ORDER}
    for severity, name, message in findings:
        counts[severity] += 1
        print(f"[{severity}] {name}: {message}")
    summary = " / ".join(f"{counts[k]} {k}" for k in SEVERITY_ORDER)
    print(f"\n{len(data)} container(s) checked, {len(findings)} finding(s): {summary}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
