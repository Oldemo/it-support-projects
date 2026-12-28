#!/usr/bin/env bash
# system_health_report.sh — read-only first-look report for a Linux ticket.
#
# Answers the questions I ask first on any "the server is slow / down" ticket:
# how long has it been up, is a disk full, is memory exhausted, is load high,
# and are any systemd units in a failed state? It changes nothing and needs
# no sudo, so it is safe to run on a production host during triage.
#
# Usage:
#   ./system_health_report.sh [--disk-warn PERCENT] [--output FILE]
# Exit codes: 0 = no warnings, 1 = at least one warning, 2 = bad usage.

set -u

DISK_WARN=85
OUTPUT=""
WARNINGS=0

usage() {
    echo "Usage: $0 [--disk-warn PERCENT] [--output FILE]"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --disk-warn)
            [ $# -ge 2 ] || { usage >&2; exit 2; }
            DISK_WARN="$2"; shift 2 ;;
        --output)
            [ $# -ge 2 ] || { usage >&2; exit 2; }
            OUTPUT="$2"; shift 2 ;;
        -h|--help)
            usage; exit 0 ;;
        *)
            echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
done

case "$DISK_WARN" in
    ''|*[!0-9]*) echo "--disk-warn must be a whole number 1-100" >&2; exit 2 ;;
esac
if [ "$DISK_WARN" -lt 1 ] || [ "$DISK_WARN" -gt 100 ]; then
    echo "--disk-warn must be a whole number 1-100" >&2; exit 2
fi

# Send everything to the output file as well as stdout when requested.
if [ -n "$OUTPUT" ]; then
    exec > >(tee -a "$OUTPUT") 2>&1
fi

warn() {
    echo "WARNING: $1"
    WARNINGS=$((WARNINGS + 1))
}

section() {
    echo
    echo "== $1 =="
}

echo "Linux system health report"
echo "Host: $(hostname 2>/dev/null || echo unknown)"
echo "Date (UTC): $(date -u '+%Y-%m-%d %H:%M:%S')"
echo "Kernel: $(uname -srm 2>/dev/null || echo unknown)"

section "Uptime and load"
if [ -r /proc/uptime ]; then
    awk '{printf "Uptime: %.1f hours\n", $1/3600}' /proc/uptime
fi
if [ -r /proc/loadavg ]; then
    awk '{printf "Load average (1/5/15 min): %s %s %s\n", $1, $2, $3}' /proc/loadavg
    CORES="$(nproc 2>/dev/null || echo 1)"
    awk -v cores="$CORES" '{ if ($1 > cores) exit 1 }' /proc/loadavg \
        || warn "1-minute load exceeds CPU count ($CORES) — check top processes"
fi

section "Memory"
if [ -r /proc/meminfo ]; then
    awk '
        /^MemTotal:/     { total = $2 }
        /^MemAvailable:/ { avail = $2 }
        /^SwapTotal:/    { swap_total = $2 }
        /^SwapFree:/     { swap_free = $2 }
        END {
            if (total > 0) {
                used_pct = (total - avail) * 100 / total
                printf "RAM: %.1f GiB total, %.1f GiB available (%.0f%% used)\n", \
                    total/1048576, avail/1048576, used_pct
                if (used_pct >= 90) print "WARNING: RAM usage at or above 90%"
            }
            if (swap_total > 0)
                printf "Swap: %.1f GiB total, %.1f GiB free\n", \
                    swap_total/1048576, swap_free/1048576
            else
                print "Swap: none configured"
        }' /proc/meminfo
    # Re-check the same threshold here so the exit code reflects it.
    awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2}
         END { if (t > 0 && (t-a)*100/t >= 90) exit 1 }' /proc/meminfo \
        || WARNINGS=$((WARNINGS + 1))
else
    echo "Memory info unavailable (/proc/meminfo not readable)"
fi

section "Disk usage (warn at ${DISK_WARN}%)"
# Real filesystems only; skip tmpfs/devtmpfs noise a ticket rarely needs,
# and skip single-file bind mounts (e.g. /etc/hosts in a container) that
# always report 100% and would cry wolf on every run.
while read -r _fs _size _used _avail pct mount; do
    [ -d "$mount" ] || continue
    pct_num="${pct%\%}"
    echo "${mount}: ${pct} used"
    case "$pct_num" in
        ''|*[!0-9]*) ;;
        *) if [ "$pct_num" -ge "$DISK_WARN" ]; then
               warn "${mount} is ${pct} full (threshold ${DISK_WARN}%)"
           fi ;;
    esac
done <<EOF
$(df -P -x tmpfs -x devtmpfs -x squashfs 2>/dev/null | tail -n +2)
EOF

section "Failed systemd units"
if command -v systemctl >/dev/null 2>&1; then
    FAILED="$(systemctl --failed --no-legend --no-pager 2>/dev/null || true)"
    if [ -n "$FAILED" ]; then
        echo "$FAILED"
        warn "one or more systemd units are in a failed state (see above)"
    else
        echo "None reported (or systemd is not the init system here)."
    fi
else
    echo "systemctl not available on this host."
fi

section "Top processes by CPU"
ps -eo pid,user,%cpu,%mem,comm --sort=-%cpu 2>/dev/null | head -n 6 \
    || echo "ps output unavailable"

echo
if [ "$WARNINGS" -gt 0 ]; then
    echo "Result: $WARNINGS warning(s) — attach this report to the ticket."
    exit 1
fi
echo "Result: no warnings at the configured thresholds."
exit 0
