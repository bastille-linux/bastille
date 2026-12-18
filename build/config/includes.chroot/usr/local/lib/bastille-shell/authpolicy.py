"""Bastille authentication policy: what is asked, when, how often, and what happens after failures.

One JSON policy (/etc/bastille/auth-policy.json) is the single source of truth. `render()` turns a
policy into the real config files (PAM, sudoers, polkit rules, faillock); it is pure so it can be
unit-tested anywhere. `bastille-authpolicy apply` writes the files with backup + rollback.

Safety rules baked in:
  * /etc/pam.d/login (TTY login) and /etc/pam.d/su are never touched: that is the recovery path.
  * Creating /etc/bastille/auth-policy.disabled makes `apply` restore the stock stacks.
  * Values are validated and clamped; unknown keys are dropped.
"""

import json
import os

POLICY_PATH = "/etc/bastille/auth-policy.json"
DISABLED_FLAG = "/etc/bastille/auth-policy.disabled"
FAIL_HOOK = "/usr/local/sbin/bastille-authfail"

# ── schema ────────────────────────────────────────────────────────────────────

DEFAULT_POLICY = {
    "version": 1,
    # What is asked at sign-in: "pin-or-password" keeps the existing PIN/duress module in front of
    # the password; "password" removes it from the login stack.
    "login": {"method": "pin-or-password"},
    # Administrator prompts for terminal sudo.  reprompt: always | minutes | session
    "sudo": {"reprompt": "minutes", "minutes": 5},
    # Administrator prompts from graphical apps (Settings, Store, Software Update): polkit.
    # reprompt: always | keep   (polkit's "keep" window is fixed at about five minutes)
    "admin": {"reprompt": "keep"},
    # Failure handling for sign-in and sudo.
    # action: delay | lock-account | logout | reboot | poweroff | wipe
    "lockout": {
        "enabled": True,
        "max_failures": 5,
        "window_s": 900,
        "unlock_s": 600,
        "action": "lock-account",
        "include_root": False,
    },
}

REPROMPT_SUDO = ("always", "minutes", "session")
REPROMPT_ADMIN = ("always", "keep")
LOGIN_METHODS = ("pin-or-password", "password")
LOCKOUT_ACTIONS = ("delay", "lock-account", "logout", "reboot", "poweroff", "wipe")
# Actions that act on the machine rather than only the account. They need a hook.
HOOK_ACTIONS = ("logout", "reboot", "poweroff", "wipe")
# "wipe" destroys key material (not the hardware) via the same script the duress PIN
# uses, then powers off. It is a data-destruction tier only: opt-in, never the default.
WIPE_SCRIPT = "/etc/bastille/actions/wipe-keys.sh"

LIMITS = {"minutes": (1, 240), "max_failures": (3, 20), "window_s": (60, 86400), "unlock_s": (30, 86400)}


def _clamp(value, key):
    lo, hi = LIMITS[key]
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = lo
    return max(lo, min(hi, value))


def _pick(value, allowed, default):
    return value if value in allowed else default


def normalize(raw):
    """Merge `raw` over the defaults, dropping unknown keys and clamping every value."""
    raw = raw if isinstance(raw, dict) else {}
    d = DEFAULT_POLICY
    login = raw.get("login") if isinstance(raw.get("login"), dict) else {}
    sudo = raw.get("sudo") if isinstance(raw.get("sudo"), dict) else {}
    admin = raw.get("admin") if isinstance(raw.get("admin"), dict) else {}
    lock = raw.get("lockout") if isinstance(raw.get("lockout"), dict) else {}
    dl = d["lockout"]
    return {
        "version": 1,
        "login": {"method": _pick(login.get("method"), LOGIN_METHODS, d["login"]["method"])},
        "sudo": {
            "reprompt": _pick(sudo.get("reprompt"), REPROMPT_SUDO, d["sudo"]["reprompt"]),
            "minutes": _clamp(sudo.get("minutes", d["sudo"]["minutes"]), "minutes"),
        },
        "admin": {"reprompt": _pick(admin.get("reprompt"), REPROMPT_ADMIN, d["admin"]["reprompt"])},
        "lockout": {
            "enabled": bool(lock.get("enabled", dl["enabled"])),
            "max_failures": _clamp(lock.get("max_failures", dl["max_failures"]), "max_failures"),
            "window_s": _clamp(lock.get("window_s", dl["window_s"]), "window_s"),
            "unlock_s": _clamp(lock.get("unlock_s", dl["unlock_s"]), "unlock_s"),
            "action": _pick(lock.get("action"), LOCKOUT_ACTIONS, dl["action"]),
            "include_root": bool(lock.get("include_root", dl["include_root"])),
        },
    }


def warnings(policy):
    """Human-readable cautions for settings that weaken or endanger the machine."""
    p = normalize(policy)
    out = []
    if p["login"]["method"] == "password":
        out.append("Password-only sign-in removes the PIN and duress PIN from the login screen.")
    if p["sudo"]["reprompt"] == "session":
        out.append("sudo will not ask again for the whole terminal session.")
    if not p["lockout"]["enabled"]:
        out.append("With lockout off, passwords can be guessed without limit.")
    if p["lockout"]["include_root"]:
        out.append("Locking root can lock you out of administration: keep a recovery USB handy.")
    if p["lockout"]["action"] in ("reboot", "poweroff"):
        out.append("Anyone who can type wrong passwords can force this machine to shut down or restart.")
    if p["lockout"]["action"] == "wipe":
        out.append(
            "Anyone who can type wrong passwords can trigger key destruction (WireGuard/GPG/profile "
            "keys, duress config) — this is irreversible and makes encrypted data unrecoverable. "
            "It does not touch the hardware or the disk's bulk data, only key material."
        )
    return out


# ── renderers ─────────────────────────────────────────────────────────────────

def render_faillock_conf(p):
    lo = p["lockout"]
    lines = [
        "# Generated by bastille-authpolicy — edit via Settings → Security → Sign-in & Lockout.",
        f"deny = {lo['max_failures']}",
        f"fail_interval = {lo['window_s']}",
        # `delay` means: no lasting lock, only a pause (a short unlock time).
        f"unlock_time = {30 if lo['action'] == 'delay' else lo['unlock_s']}",
        "audit",
        "silent",
    ]
    if lo["include_root"]:
        lines += ["even_deny_root", f"root_unlock_time = {lo['unlock_s']}"]
    return "\n".join(lines) + "\n"


def _needs_hook(p):
    return p["lockout"]["enabled"] and p["lockout"]["action"] in HOOK_ACTIONS


def render_greetd_pam(p):
    """The sign-in stack. Without lockout it is the stock Bastille stack."""
    lo = p["lockout"]
    duress = [] if p["login"]["method"] == "password" else ["auth    sufficient  pam_thl_duress.so"]
    if not lo["enabled"]:
        auth = duress + ["auth    required    pam_unix.so nullok", "auth    required    pam_nologin.so"]
    else:
        hook = []
        skip = 1
        if _needs_hook(p):
            hook = [f"auth    [default=ignore]  pam_exec.so quiet {FAIL_HOOK}"]
            skip = 2
        auth = (["auth    required    pam_faillock.so preauth"] + duress
                + [f"auth    [success={skip} default=bad]  pam_unix.so nullok"] + hook
                + ["auth    [default=die]  pam_faillock.so authfail",
                   "auth    required    pam_faillock.so authsucc",
                   "auth    required    pam_nologin.so"])
    account = ["account required    pam_faillock.so"] if lo["enabled"] else []
    account += ["account required    pam_unix.so", "account required    pam_nologin.so"]
    session = ["session required    pam_unix.so", "session optional    pam_elogind.so"]
    return "\n".join(auth + [""] + account + [""] + session) + "\n"


def render_sudoers(p):
    s = p["sudo"]
    if s["reprompt"] == "always":
        timeout = 0
    elif s["reprompt"] == "session":
        timeout = -1
    else:
        timeout = s["minutes"]
    return ("# Generated by bastille-authpolicy.\n"
            f"Defaults timestamp_timeout={timeout}\n"
            "Defaults timestamp_type=tty\n")


def render_polkit_rules(p):
    keep = p["admin"]["reprompt"] == "keep"
    result = "AUTH_ADMIN_KEEP" if keep else "AUTH_ADMIN"
    # Only administrator-class prompts are changed; "no prompt needed" actions stay that way.
    return ("// Generated by bastille-authpolicy.\n"
            "polkit.addRule(function(action, subject) {\n"
            "    var mine = action.id === \"org.freedesktop.policykit.exec\" ||\n"
            "               action.id.indexOf(\"io.bastille.\") === 0;\n"
            "    if (mine && subject.local && subject.active && subject.isInGroup(\"sudo\")) {\n"
            f"        return polkit.Result.{result};\n"
            "    }\n"
            "});\n")


def render(policy):
    """Return {absolute path: file content} for the given policy."""
    p = normalize(policy)
    files = {
        "/etc/pam.d/greetd": render_greetd_pam(p),
        "/etc/sudoers.d/bastille-auth": render_sudoers(p),
        "/etc/polkit-1/rules.d/49-bastille-auth.rules": render_polkit_rules(p),
    }
    if p["lockout"]["enabled"]:
        files["/etc/security/faillock.conf"] = render_faillock_conf(p)
    return files


def stock_pam_greetd():
    """What /etc/pam.d/greetd looked like before any policy (used by --disable)."""
    d = normalize({"lockout": {"enabled": False}})
    return render_greetd_pam(d)


# ── load / save ───────────────────────────────────────────────────────────────

def load(path=POLICY_PATH):
    try:
        with open(path) as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize({})
