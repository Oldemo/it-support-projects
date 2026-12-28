#!/usr/bin/env bash
# user_access_audit.sh — read-only account review for a Linux host.
#
# The Linux version of an access review ticket: who can actually log in,
# who has sudo, is there a second UID 0 account, and do login users still
# have a home directory? Reads only /etc/passwd and /etc/group (override
# with PASSWD_FILE / GROUP_FILE for testing); changes nothing, no sudo.
#
# Usage: ./user_access_audit.sh
# Exit codes: 0 = no findings, 1 = findings to review, 2 = input unreadable.

set -u

PASSWD_FILE="${PASSWD_FILE:-/etc/passwd}"
GROUP_FILE="${GROUP_FILE:-/etc/group}"
FINDINGS=0

for f in "$PASSWD_FILE" "$GROUP_FILE"; do
    if [ ! -r "$f" ]; then
        echo "Cannot read $f" >&2
        exit 2
    fi
done

finding() {
    echo "FINDING: $1"
    FINDINGS=$((FINDINGS + 1))
}

echo "Linux user access audit"
echo "passwd: $PASSWD_FILE   group: $GROUP_FILE"

echo
echo "== Accounts with UID 0 (full root equivalence) =="
# More than one UID 0 account is a classic backdoor / leftover-admin sign.
UID0_COUNT=0
while IFS=: read -r user _pw uid _gid _gecos _home _shell; do
    if [ "$uid" = "0" ]; then
        echo "  $user"
        UID0_COUNT=$((UID0_COUNT + 1))
    fi
done < "$PASSWD_FILE"
if [ "$UID0_COUNT" -gt 1 ]; then
    finding "$UID0_COUNT accounts have UID 0; only root should"
fi

echo
echo "== Human login accounts (UID >= 1000, real shell) =="
while IFS=: read -r user _pw uid _gid _gecos home shell; do
    case "$uid" in ''|*[!0-9]*) continue ;; esac
    [ "$uid" -ge 1000 ] || continue
    case "$shell" in
        */nologin|*/false|"") continue ;;
    esac
    echo "  $user (uid $uid, shell $shell, home $home)"
    # Only check the home directory when auditing the real system files;
    # fixture files in tests point at homes that do not exist here.
    if [ "$PASSWD_FILE" = "/etc/passwd" ] && [ ! -d "$home" ]; then
        finding "$user has a login shell but home directory $home is missing"
    fi
done < "$PASSWD_FILE"

echo
echo "== Service accounts with a login shell (review each) =="
# Daemons should be nologin/false. A service account with bash is a
# foothold if that service is ever compromised.
while IFS=: read -r user _pw uid _gid _gecos _home shell; do
    case "$uid" in ''|*[!0-9]*) continue ;; esac
    [ "$uid" -gt 0 ] && [ "$uid" -lt 1000 ] || continue
    case "$shell" in
        */nologin|*/false|"") continue ;;
    esac
    echo "  $user (uid $uid, shell $shell)"
    finding "service account $user has login shell $shell"
done < "$PASSWD_FILE"

echo
echo "== Sudo-capable groups (sudo / wheel / admin) =="
for grp in sudo wheel admin; do
    line="$(grep -E "^${grp}:" "$GROUP_FILE" || true)"
    if [ -n "$line" ]; then
        members="$(echo "$line" | cut -d: -f4)"
        echo "  $grp: ${members:-<no listed members>}"
    fi
done

echo
if [ "$FINDINGS" -gt 0 ]; then
    echo "Result: $FINDINGS finding(s) to review with the system owner."
    exit 1
fi
echo "Result: no findings."
exit 0
