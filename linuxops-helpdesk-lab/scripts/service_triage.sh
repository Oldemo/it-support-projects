#!/usr/bin/env bash
# service_triage.sh — read-only first look at one systemd service.
#
# For the "the app / file share / print service is down" ticket: is the
# unit active, is it enabled at boot, when did it last fail, and what did
# it log most recently? Deliberately does NOT restart anything — restarting
# is a change, and the logs you need most are the ones from before it.
#
# Usage: ./service_triage.sh SERVICE [--lines N]
# Exit codes: 0 = active, 1 = not active / unknown, 2 = bad usage.

set -u

SERVICE=""
LINES=30

usage() {
    echo "Usage: $0 SERVICE [--lines N]"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --lines)
            [ $# -ge 2 ] || { usage >&2; exit 2; }
            LINES="$2"; shift 2 ;;
        -h|--help)
            usage; exit 0 ;;
        -*)
            echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
        *)
            if [ -n "$SERVICE" ]; then
                echo "Only one service at a time" >&2; exit 2
            fi
            SERVICE="$1"; shift ;;
    esac
done

if [ -z "$SERVICE" ]; then
    usage >&2; exit 2
fi

# Unit names are letters, digits and a small set of punctuation. Anything
# else is a typo (or worse) — refuse rather than pass it to systemctl.
case "$SERVICE" in
    *[!A-Za-z0-9@._-]*)
        echo "Invalid service name: $SERVICE" >&2; exit 2 ;;
esac
case "$LINES" in
    ''|*[!0-9]*) echo "--lines must be a whole number" >&2; exit 2 ;;
esac

# Accept "sshd" and "sshd.service" alike.
case "$SERVICE" in
    *.service|*.socket|*.timer|*.target) UNIT="$SERVICE" ;;
    *) UNIT="${SERVICE}.service" ;;
esac

echo "Service triage: $UNIT"
echo "Host: $(hostname 2>/dev/null || echo unknown)  Date (UTC): $(date -u '+%Y-%m-%d %H:%M:%S')"

if ! command -v systemctl >/dev/null 2>&1; then
    echo "systemctl is not available on this host — cannot triage systemd units."
    exit 1
fi

ACTIVE="$(systemctl is-active "$UNIT" 2>/dev/null || true)"
ENABLED="$(systemctl is-enabled "$UNIT" 2>/dev/null || true)"
echo "Active state : ${ACTIVE:-unknown}"
echo "Enabled at boot: ${ENABLED:-unknown}"

echo
echo "== Unit status (first lines) =="
systemctl status "$UNIT" --no-pager --lines=0 2>&1 | head -n 12 || true

echo
echo "== Recent journal entries (last $LINES) =="
if command -v journalctl >/dev/null 2>&1; then
    journalctl -u "$UNIT" -n "$LINES" --no-pager 2>&1 | tail -n "$LINES" \
        || echo "Journal not readable (may need sudo or systemd-journal group)."
else
    echo "journalctl not available."
fi

echo
if [ "$ACTIVE" = "active" ]; then
    echo "Result: $UNIT is active. If users still report a problem, check the"
    echo "application port and dependencies next — the unit itself is up."
    exit 0
fi
echo "Result: $UNIT is '${ACTIVE:-unknown}', not active. Read the journal"
echo "entries above before restarting; note the first error, not the last."
exit 1
