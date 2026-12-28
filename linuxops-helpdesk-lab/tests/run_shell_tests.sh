#!/usr/bin/env bash
# Shell-level checks for the three bash tools. Run from anywhere:
#   bash tests/run_shell_tests.sh
set -u
cd "$(dirname "$0")/.." || exit 2
FAIL=0

check() {  # check "description" expected_exit actual_exit
    if [ "$2" = "$3" ]; then
        echo "PASS: $1"
    else
        echo "FAIL: $1 (expected exit $2, got $3)"
        FAIL=1
    fi
}

for script in scripts/*.sh; do
    bash -n "$script"
    check "syntax: $script" 0 $?
done

bash scripts/system_health_report.sh --help >/dev/null
check "health report --help" 0 $?

bash scripts/system_health_report.sh --disk-warn banana >/dev/null 2>&1
check "health report rejects non-numeric threshold" 2 $?

bash scripts/system_health_report.sh --bogus >/dev/null 2>&1
check "health report rejects unknown flag" 2 $?

OUT="$(mktemp)"
bash scripts/system_health_report.sh --disk-warn 100 --output "$OUT" >/dev/null
code=$?
# 0 (clean) or 1 (some other warning) are both valid on a real host; 2 is not.
if [ "$code" -le 1 ] && grep -q "Disk usage" "$OUT"; then
    echo "PASS: health report runs and writes report file"
else
    echo "FAIL: health report run (exit $code)"
    FAIL=1
fi
rm -f "$OUT"

# Fixture passwd has a second UID 0 account and a service account with bash.
PASSWD_FILE=tests/fixtures/passwd.sample GROUP_FILE=tests/fixtures/group.sample \
    bash scripts/user_access_audit.sh > /tmp/audit.out 2>&1
check "access audit flags fixture findings" 1 $?
grep -q "backdoor" /tmp/audit.out && grep -q "legacyapp" /tmp/audit.out \
    && grep -q "sudo: olu,amara" /tmp/audit.out
check "access audit names the right accounts" 0 $?

PASSWD_FILE=/nonexistent GROUP_FILE=tests/fixtures/group.sample \
    bash scripts/user_access_audit.sh >/dev/null 2>&1
check "access audit rejects unreadable input" 2 $?

bash scripts/service_triage.sh >/dev/null 2>&1
check "service triage requires a service name" 2 $?

bash scripts/service_triage.sh 'bad;name' >/dev/null 2>&1
check "service triage rejects shell metacharacters" 2 $?

bash scripts/service_triage.sh --help >/dev/null
check "service triage --help" 0 $?

echo
if [ "$FAIL" = 0 ]; then
    echo "All shell tests passed."
else
    echo "Some shell tests FAILED."
fi
exit "$FAIL"
