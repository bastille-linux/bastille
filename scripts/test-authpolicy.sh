#!/usr/bin/env bash
# Tests for the authentication policy: renderer output, validation, apply/rollback/disable.
# Runs entirely inside a temp directory (--root); never touches the real /etc.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
LIB="$ROOT/build/config/includes.chroot/usr/local/lib/bastille-shell"
CLI="$ROOT/build/config/includes.chroot/usr/local/sbin/bastille-authpolicy"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

python3 -I - "$LIB" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import authpolicy as ap

d = ap.normalize({})
assert d["lockout"]["max_failures"] == 5 and d["sudo"]["minutes"] == 5

# clamping and unknown keys
p = ap.normalize({"lockout": {"max_failures": 0, "window_s": 10**9, "action": "explode"}, "evil": 1})
assert p["lockout"]["max_failures"] == 3, p
assert p["lockout"]["window_s"] == 86400
assert p["lockout"]["action"] == "lock-account"
assert "evil" not in p
assert ap.normalize("garbage") == d and ap.normalize(None) == d

# greetd stack: faillock wraps pam_unix, duress stays first, pam_unix always present
g = ap.render_greetd_pam(d)
lines = [l for l in g.splitlines() if l.startswith("auth")]
assert "pam_faillock.so preauth" in lines[0]
assert "pam_thl_duress.so" in lines[1]
assert "pam_unix.so" in lines[2] and "success=1" in lines[2]
assert any("authfail" in l for l in lines) and any("authsucc" in l for l in lines)
assert "pam_exec" not in g  # lock-account needs no hook

# machine-level actions add the hook and skip two modules on success
for act in ("logout", "reboot", "poweroff", "wipe"):
    g = ap.render_greetd_pam(ap.normalize({"lockout": {"action": act}}))
    assert "pam_exec.so quiet /usr/local/sbin/bastille-authfail" in g
    assert "success=2" in g

# wipe is opt-in and must warn loudly; it must never be reachable from an unknown action
w = ap.warnings(ap.normalize({"lockout": {"action": "wipe"}}))
assert any("irreversible" in x for x in w)
assert ap.normalize({"lockout": {"action": "not-a-real-action"}})["lockout"]["action"] != "not-a-real-action"

# password-only removes duress; lockout off is the stock stack
assert "pam_thl_duress" not in ap.render_greetd_pam(ap.normalize({"login": {"method": "password"}}))
off = ap.render_greetd_pam(ap.normalize({"lockout": {"enabled": False}}))
assert "faillock" not in off and "pam_unix.so nullok" in off
assert off == ap.stock_pam_greetd()

# sudo reprompt mapping
assert "timestamp_timeout=0" in ap.render_sudoers(ap.normalize({"sudo": {"reprompt": "always"}}))
assert "timestamp_timeout=-1" in ap.render_sudoers(ap.normalize({"sudo": {"reprompt": "session"}}))
assert "timestamp_timeout=15" in ap.render_sudoers(ap.normalize({"sudo": {"reprompt": "minutes", "minutes": 15}}))

# polkit mapping
assert "AUTH_ADMIN_KEEP" in ap.render_polkit_rules(ap.normalize({"admin": {"reprompt": "keep"}}))
r = ap.render_polkit_rules(ap.normalize({"admin": {"reprompt": "always"}}))
assert "AUTH_ADMIN;" in r and "KEEP" not in r

# faillock conf
fc = ap.render_faillock_conf(ap.normalize({"lockout": {"max_failures": 7, "unlock_s": 120, "include_root": True}}))
assert "deny = 7" in fc and "unlock_time = 120" in fc and "even_deny_root" in fc
assert "unlock_time = 30" in ap.render_faillock_conf(ap.normalize({"lockout": {"action": "delay"}}))

# warnings
assert ap.warnings(ap.normalize({"lockout": {"enabled": False}}))
assert not ap.warnings(d)
print("renderer ok")
PY

# CLI in a sandbox root: set -> apply -> files exist -> disable -> stock -> enable -> apply again
mkdir -p "$TMP/root"
echo '{"lockout":{"max_failures":4,"action":"logout"},"sudo":{"reprompt":"always"}}' \
    | python3 -I "$CLI" --root "$TMP/root" set -
python3 -I "$CLI" --root "$TMP/root" apply
grep -q 'bastille-authfail' "$TMP/root/etc/pam.d/greetd"
grep -q 'deny = 4' "$TMP/root/etc/security/faillock.conf"
grep -q 'timestamp_timeout=0' "$TMP/root/etc/sudoers.d/bastille-auth"
[ "$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777)[2:])' "$TMP/root/etc/sudoers.d/bastille-auth")" = 440 ]

python3 -I "$CLI" --root "$TMP/root" disable
! grep -q faillock "$TMP/root/etc/pam.d/greetd"
grep -q 'pam_unix.so' "$TMP/root/etc/pam.d/greetd"
python3 -I "$CLI" --root "$TMP/root" enable
python3 -I "$CLI" --root "$TMP/root" apply
grep -q faillock "$TMP/root/etc/pam.d/greetd"
ls "$TMP/root/var/lib/bastille/auth-backups" | grep -q .

# a broken policy file falls back to safe defaults, never a broken stack
echo 'not json' > "$TMP/root/etc/bastille/auth-policy.json"
python3 -I "$CLI" --root "$TMP/root" apply
grep -q 'pam_unix.so' "$TMP/root/etc/pam.d/greetd"

# the hook must never raise, even outside PAM
python3 -I "$ROOT/build/config/includes.chroot/usr/local/sbin/bastille-authfail"

echo "Authentication policy checks passed."
