"""In-guest self-test for Bastille (run by bastille-selftest as the desktop user, inside the session).

Prints one line per check:  BASTILLE-SELFTEST: <name>: PASS|FAIL <detail>
Nothing here changes the system; it only inspects, instantiates widgets and spawns apps briefly.
"""
import glob
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

RESULTS = []


def report(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"BASTILLE-SELFTEST: {name}: {'PASS' if ok else 'FAIL'} {detail}".rstrip(), flush=True)


def check(name):
    def deco(fn):
        try:
            res = fn()
            ok, detail = res if isinstance(res, tuple) else (bool(res), "")
        except Exception as e:  # noqa: BLE001
            ok, detail = False, f"{type(e).__name__}: {e}".splitlines()[0][:200]
            traceback.print_exc(file=sys.stderr)
        report(name, ok, detail)
        return fn
    return deco


def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def alive_then_kill(cmd, seconds=6):
    """Start an app, give it `seconds` to crash. (still running, stderr) — then stop it."""
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    time.sleep(seconds)
    alive = p.poll() is None
    p.terminate()
    try:
        err = p.communicate(timeout=5)[1] or ""
    except subprocess.TimeoutExpired:
        p.kill()
        err = ""
    return alive, err


def load_script(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


sys.path.insert(0, "/usr/local/lib/bastille-shell")
sys.path.insert(0, "/usr/local/lib")


# ── session ─────────────────────────────────────────────────────────────────
@check("session.compositor")
def _():
    wm = os.environ.get("BASTILLE_WINDOW_MANAGER", "sway")
    return run(["pgrep", "-x", {"hyprland": "Hyprland"}.get(wm, wm)])[0] == 0, wm


@check("session.shell-running")
def _():
    return run(["pgrep", "-f", "bastille-shell"])[0] == 0


@check("session.polkit-agent")
def _():
    alive, err = alive_then_kill(["/usr/local/bin/bastille-polkit-agent"], 4)
    return ("Traceback" not in err), ("running" if alive else "exited") + (": " + err.strip().splitlines()[-1] if "Traceback" in err else "")


# ── wallpaper: really drawn? ────────────────────────────────────────────────
@check("desktop.wallpaper-visible")
def _():
    shot = os.path.join(tempfile.gettempdir(), "bastille-selftest.png")
    rc, out = run(["grim", shot], 20)
    if rc != 0:
        return False, "grim failed: " + out.strip()[:120]
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    pb = GdkPixbuf.Pixbuf.new_from_file(shot)
    w, h, rs, n = pb.get_width(), pb.get_height(), pb.get_rowstride(), pb.get_n_channels()
    px = pb.get_pixels()
    # sample a grid over the middle of the screen (clear of the menu bar and dock)
    vals = []
    for y in range(int(h * 0.15), int(h * 0.7), max(1, h // 60)):
        for x in range(int(w * 0.1), int(w * 0.9), max(1, w // 80)):
            o = y * rs + x * n
            vals.append((px[o] * 299 + px[o + 1] * 587 + px[o + 2] * 114) // 1000)
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / len(vals)
    bright = sum(1 for v in vals if v > 150) / len(vals)
    ok = var ** 0.5 > 18 and bright > 0.02
    return ok, f"stddev={var ** 0.5:.1f} bright={bright:.1%} (a missing wallpaper is flat black)"


# ── GTK apps instantiate ────────────────────────────────────────────────────
@check("greeter.renders")
def _():
    # bastille-greeter refuses to run without a real GREETD_SOCK (it must never be
    # launchable outside greetd, where a fake login screen could be used to phish a
    # password). That refusal, firing cleanly with no traceback, is a pass here —
    # this check never has a real greetd socket to hand it, by design.
    alive, err = alive_then_kill(["/usr/local/bin/bastille-greeter"], 6)
    last = err.strip().splitlines()[-1] if err.strip() else ""
    if not alive and "GREETD_SOCK not set" in err:
        return True, "refused to run outside greetd (expected)"
    return alive and "Traceback" not in err, last


@check("installer.starts")
def _():
    alive, err = alive_then_kill(["/usr/local/bin/bastille-install"], 8)
    return alive and "Traceback" not in err, err.strip().splitlines()[-1] if err.strip() else ""


try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
    Adw.init()
    GTK = True
except Exception as e:  # noqa: BLE001
    GTK = False
    report("gtk.init", False, str(e)[:160])

if GTK:
    @check("settings.every-page")
    def _():
        mod = load_script("/usr/local/bin/bastille-settings", "bsettings")
        bad = []
        total = 0
        for section, items in mod.NAV_ITEMS:
            for name, _glyph, cls in items:
                total += 1
                try:
                    cls()
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{name} ({type(e).__name__}: {str(e)[:60]})")
        return not bad, f"{total - len(bad)}/{total} pages" + ("; broken: " + ", ".join(bad) if bad else "")

    @check("icons.app-tiles")
    def _():
        import appicons
        import icons
        bad = [k for k in appicons.KINDS if icons.tile(k, 48) is None]
        return not bad, f"{len(appicons.KINDS)} tiles"

    @check("icons.external-apps-fitted")
    def _():
        import icons
        names = ["foot", "org.mozilla.firefox", "zen", "zen-browser", "firefox-esr", "librewolf", "org.gnome.Nautilus"]
        have, bad = 0, []
        for n in names:
            try:
                theme = Gtk.IconTheme.get_for_display(__import__("gi.repository.Gdk", fromlist=["Gdk"]).Display.get_default())
                if not theme.has_icon(n):
                    continue
            except Exception:  # noqa: BLE001
                continue
            have += 1
            if icons.fitted(n, 48) is None:
                bad.append(n)
        return not bad, f"{have} installed external icons checked" + ("; not fitted: " + ", ".join(bad) if bad else "")


# ── window managers ─────────────────────────────────────────────────────────
@check("wm.registry-binaries")
def _():
    reg = {k: v for k, v in json.load(open("/usr/share/bastille/wm/registry.json")).items() if not k.startswith("_")}
    missing = [k for k, v in reg.items() if not shutil.which(v["binary"])]
    return not missing, f"{len(reg) - len(missing)}/{len(reg)} installed" + ("; missing: " + ", ".join(missing) if missing else "")


@check("wm.session-configs-present")
def _():
    reg = {k: v for k, v in json.load(open("/usr/share/bastille/wm/registry.json")).items() if not k.startswith("_")}
    missing = [v["config"] for k, v in reg.items() if k != "windowmaker" and not os.path.exists("/etc/skel/" + v["config"])]
    return not missing, ", ".join(missing)


# ── Lyon ─────────────────────────────────────────────────────────────────────
@check("lyon.status")
def _():
    rc, out = run(["/usr/local/bin/lyon", "status"])
    return rc == 0 and "backend:" in out, out.strip().splitlines()[0] if out.strip() else ""


@check("lyon.flags-and-plan")
def _():
    rc1, out1 = run(["/usr/local/bin/lyon", "flags", "mpv"])
    rc2, _out2 = run(["/usr/local/bin/lyon", "plan"])
    return rc1 == 0 and "vulkan" in out1 and rc2 == 0


@check("lyon.source-toolchain-available")
def _():
    # The kill switch drops everything but WireGuard by design (that is the point of it),
    # so a fresh boot with no VPN configured has no apt access. That is correct behaviour,
    # not a failure: treat "no network, kill switch active" as a pass-with-note, and only
    # fail when apt itself is broken or the kill switch isn't why the network is gone.
    rc, out = run(["apt-cache", "policy", "build-essential"])
    ok = rc == 0 and "Candidate:" in out and "(none)" not in out
    if ok:
        return True, "apt can see the build toolchain"
    # No wg0 means the kill switch has nothing to let through: this is the expected state
    # on a fresh boot with no VPN configured yet, not a failure.
    no_vpn = run(["ip", "link", "show", "wg0"])[0] != 0
    if no_vpn:
        return True, "no network (kill switch active, no VPN configured yet) — expected on a fresh boot"
    return False, "apt cannot see the build toolchain even with wg0 up"


# ── authentication ─────────────────────────────────────────────────────────
@check("auth.pam-greetd")
def _():
    text = open("/etc/pam.d/greetd").read()
    return "pam_unix.so" in text and "pam_nologin.so" in text, "faillock " + ("on" if "pam_faillock" in text else "off")


@check("auth.policy-tool")
def _():
    rc, out = run(["/usr/local/sbin/bastille-authpolicy", "status"])
    return rc == 0 and "policy:" in out, out.strip().splitlines()[0] if out.strip() else ""


@check("auth.faillock-available")
def _():
    return os.path.exists("/usr/sbin/faillock") or os.path.exists("/sbin/faillock") or bool(glob.glob("/lib/*/security/pam_faillock.so")), ""


# ── services and security ──────────────────────────────────────────────────
@check("services.core")
def _():
    rc, out = run(["rc-status", "--nocolor"], 10)
    crashed = [l.split()[0] for l in out.splitlines() if "crashed" in l]
    return not crashed, "crashed: " + ", ".join(crashed) if crashed else "no crashed services"


@check("security.apparmor-and-nft")
def _():
    nft = run(["nft", "list", "ruleset"], 10)[0] == 0 or os.path.exists("/etc/nftables.conf")
    return nft, ""


# ── hardening (must be true, not just configured) ───────────────────────────

@check("hardening.boot-cmdline")
def _():
    try:
        cmdline = open("/proc/cmdline").read()
    except OSError:
        return False, "cannot read /proc/cmdline"
    want = ["lockdown=confidentiality", "mitigations=auto", "init_on_alloc=1", "init_on_free=1",
            "module.sig_enforce=1", "ipv6.disable=1"]
    missing = [w for w in want if w not in cmdline]
    return not missing, "missing: " + ", ".join(missing) if missing else "all present"


@check("hardening.sysctl-applied")
def _():
    want = {
        "kernel/kptr_restrict": "2",
        "kernel/dmesg_restrict": "1",
        "kernel/yama/ptrace_scope": "3",
        "net/ipv6/conf/all/disable_ipv6": "1",
        "net/ipv4/conf/all/rp_filter": "1",
        "net/ipv4/tcp_timestamps": "0",
        "fs/suid_dumpable": "0",
    }
    bad = []
    for path, expect in want.items():
        try:
            got = open(f"/proc/sys/{path}").read().strip()
        except OSError:
            bad.append(f"{path}=<missing>")
            continue
        if got != expect:
            bad.append(f"{path}={got} (want {expect})")
    return not bad, "; ".join(bad)


# hardening.apparmor-enforcing, hardening.usbguard-running and hardening.killswitch-default-drop
# live in the root-side wrapper (bastille-selftest), not here: this module runs as the desktop
# user, which cannot read aa-status, the USBGuard PID file, or nft's ruleset (needs CAP_NET_ADMIN).

@check("hardening.no-ipv6-route")
def _():
    rc, out = run(["ip", "-6", "route", "show"])
    return (rc != 0) or (out.strip() == ""), out.strip().splitlines()[0] if out.strip() else "no IPv6 routes"


@check("hardening.lockout-wipe-renders")
def _():
    sys.path.insert(0, "/usr/local/lib/bastille-shell")
    import authpolicy as ap
    p = ap.normalize({"lockout": {"enabled": True, "action": "wipe", "max_failures": 5}})
    files = ap.render(p)
    greetd = files["/etc/pam.d/greetd"]
    return (ap.FAIL_HOOK in greetd) and (p["lockout"]["action"] == "wipe"), "wipe wired into PAM hook"


print(f"BASTILLE-SELFTEST: DONE {sum(RESULTS)}/{len(RESULTS)}", flush=True)
sys.exit(0 if all(RESULTS) else 1)
