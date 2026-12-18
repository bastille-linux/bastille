"""Bastille shell — system helpers (sway IPC, status, apps). All calls are best-effort."""

import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import time

from gi.repository import Gio, GLib

LOG = os.path.join(GLib.get_user_cache_dir(), "bastille-shell.log")


def log(msg):
    """Append a line to ~/.cache/bastille-shell.log (the shell has no visible stderr)."""
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:  # noqa: BLE001
        pass


def clean_env():
    """Environment for child processes: the shell preloads gtk4-layer-shell, apps must not inherit that."""
    env = dict(os.environ)
    env.pop("LD_PRELOAD", None)
    return env


def run(cmd, timeout=3):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def spawn(cmd):
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                         env=clean_env())
        return True
    except Exception as e:  # noqa: BLE001
        log(f"spawn {cmd!r} failed: {e}")
        return False


# ── window manager adapters ──────────────────────────────────────────────────

WINDOW_MANAGERS = {"sway", "i3", "hyprland", "windowmaker"}


def _registry_wms():
    try:
        with open("/usr/share/bastille/wm/registry.json") as f:
            return {k for k in json.load(f) if not k.startswith("_")}
    except (OSError, ValueError):
        return set()


def window_manager():
    selected = os.environ.get("BASTILLE_WINDOW_MANAGER", "").lower()
    if selected in WINDOW_MANAGERS or selected in _registry_wms():
        return selected
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if os.environ.get("SWAYSOCK"):
        return "sway"
    if os.environ.get("I3SOCK"):
        return "i3"
    return "windowmaker" if os.environ.get("DISPLAY") else "sway"

def sway_tree():
    manager = window_manager()
    if manager not in ("sway", "i3"):
        return {}
    command = "i3-msg" if manager == "i3" else "swaymsg"
    try:
        args = [command, "-t", "get_tree"] + (["-r"] if manager == "sway" else [])
        return json.loads(run(args))
    except Exception:  # noqa: BLE001
        return {}


def _hypr_windows():
    try:
        data = json.loads(run(["hyprctl", "-j", "clients"]))
    except Exception:
        return []
    out = []
    for item in data if isinstance(data, list) else []:
        address = str(item.get("address", ""))
        if item.get("pid") == os.getpid():
            continue
        cls = item.get("class", "") or ""
        workspace = item.get("workspace", {}) or {}
        special = str(workspace.get("name", "")).startswith("special:")
        out.append({"app": cls, "app_id": cls, "class": cls, "instance": "",
                    "sandbox_app_id": item.get("initialClass", "") or "", "sandbox_engine": "",
                    "title": item.get("title", "") or "", "focused": bool(item.get("focusHistoryID") == 0),
                    "visible": not special, "scratchpad": special, "id": address, "pid": item.get("pid")})
    return out


def _x11_windows():
    out = []
    for line in run(["wmctrl", "-lpGx"]).splitlines():
        fields = line.split(None, 9)
        if len(fields) < 10:
            continue
        wid, _desk, pid, _x, _y, _w, _h, wm_class, _host, title = fields
        hidden = "_NET_WM_STATE_HIDDEN" in run(["xprop", "-id", wid, "_NET_WM_STATE"], timeout=1)
        inst, _, cls = wm_class.partition(".")
        if pid.isdigit() and int(pid) == os.getpid():
            continue
        out.append({"app": cls or inst, "app_id": "", "class": cls or inst, "instance": inst,
                    "sandbox_app_id": "", "sandbox_engine": "", "title": title, "focused": False,
                    "visible": not hidden, "scratchpad": hidden, "id": wid,
                    "pid": int(pid) if pid.isdigit() else 0})
    active = run(["xprop", "-root", "_NET_ACTIVE_WINDOW"]).rsplit("#", 1)[-1].strip()
    for win in out:
        win["focused"] = win["id"].lower() == active.lower()
    return out


def _wm_entry(manager=None):
    try:
        with open("/usr/share/bastille/wm/registry.json") as f:
            return json.load(f).get(manager or window_manager(), {})
    except (OSError, ValueError):
        return {}


def _generic_kind(manager):
    """'x11' / 'wayland' for registry window managers without a hand-written adapter, else ''."""
    if manager in ("sway", "i3", "hyprland", "windowmaker"):
        return ""
    return _wm_entry(manager).get("type", "")


def _wlr_windows():
    """Windows of a generic wlroots compositor (labwc, Wayfire) through wlrctl's foreign-toplevel client."""
    out = []
    for line in run(["wlrctl", "toplevel", "list"]).splitlines():
        app, _, title = line.partition(":")
        app = app.strip()
        if not app:
            continue
        out.append({"app": app, "app_id": app, "class": "", "instance": "", "sandbox_app_id": "",
                    "sandbox_engine": "", "title": title.strip(), "focused": False, "visible": True,
                    "scratchpad": False, "id": app, "pid": 0})
    return out


def sway_windows_full():
    """Return a common window shape for every supported window manager."""
    manager = window_manager()
    if manager == "hyprland":
        return _hypr_windows()
    if manager == "windowmaker" or _generic_kind(manager) == "x11":
        return _x11_windows()
    if _generic_kind(manager) == "wayland":
        return _wlr_windows()
    out = []

    def walk(n):
        if n.get("pid") and (n.get("app_id") or n.get("window_properties")):
            props = n.get("window_properties") or {}
            app = n.get("app_id") or props.get("class") or ""
            out.append({"app": app, "app_id": n.get("app_id") or "", "class": props.get("class") or "",
                        "instance": props.get("instance") or "", "sandbox_app_id": n.get("sandbox_app_id") or "",
                        "sandbox_engine": n.get("sandbox_engine") or "", "title": n.get("name") or "",
                        "focused": bool(n.get("focused")), "visible": bool(n.get("visible", True)),
                        "scratchpad": n.get("scratchpad_state") not in (None, "", "none"),
                        "id": n.get("id"), "pid": n.get("pid")})
        for c in n.get("nodes", []) + n.get("floating_nodes", []):
            walk(c)
    walk(sway_tree())
    out = [win for win in out if win.get("pid") != os.getpid()]
    return out


def sway_windows():
    """[(app_id, title, focused, con_id)] for every view."""
    return [(w["app"], w["title"], w["focused"], w["id"]) for w in sway_windows_full()]


def force_quit(pid):
    try:
        os.kill(int(pid), 9)
    except Exception as e:  # noqa: BLE001
        log(f"force quit {pid}: {e}")


def focused_app():
    for app, title, foc, _ in sway_windows():
        if foc:
            return app, title
    return "", ""


def sway_msg(*args):
    manager = window_manager()
    if manager == "i3":
        spawn(["i3-msg", *args])
    elif manager == "sway":
        spawn(["swaymsg", *args])
    elif manager == "hyprland":
        command = " ".join(str(arg) for arg in args)
        if command == "exit":
            spawn(["hyprctl", "dispatch", "exit"])
        elif command == "reload":
            spawn(["hyprctl", "reload"])
        elif command.startswith("[con_id="):
            match = re.match(r"\[con_id=([^]]+)\]\s+(.*)", command)
            if match and match.group(2).strip() == "focus":
                spawn(["hyprctl", "dispatch", "focuswindow", f"address:{match.group(1)}"])
            elif match and match.group(2).strip() == "move scratchpad":
                spawn(["hyprctl", "dispatch", "movetoworkspace",
                       f"special:minimized,address:{match.group(1)}"])
            elif match and match.group(2).strip() == "scratchpad show":
                spawn(["hyprctl", "dispatch", "focuswindow", f"address:{match.group(1)}"])
        else:
            log(f"unsupported Hyprland command from Sway settings adapter: {command}")
    elif manager == "windowmaker" and args and args[0] == "exit":
        spawn(["pkill", "-TERM", "-x", "wmaker"])


def focus_window(win):
    wid = win.get("id")
    if not wid:
        return
    manager = window_manager()
    if manager in ("sway", "i3"):
        if win.get("scratchpad"):
            sway_msg(f"[con_id={wid}]", "scratchpad", "show")
        sway_msg(f"[con_id={wid}]", "focus")
    elif manager == "hyprland":
        if win.get("scratchpad"):
            spawn(["hyprctl", "dispatch", "togglespecialworkspace", "minimized"])
        spawn(["hyprctl", "dispatch", "focuswindow", f"address:{wid}"])
    elif _generic_kind(manager) == "wayland":
        spawn(["wlrctl", "toplevel", "focus", f"app_id:{wid}"])
    else:
        spawn(["wmctrl", "-ia", str(wid)])


def minimize_window(win):
    wid = win.get("id")
    if not wid:
        return
    manager = window_manager()
    if manager in ("sway", "i3"):
        sway_msg(f"[con_id={wid}]", "move", "scratchpad")
    elif manager == "hyprland":
        spawn(["hyprctl", "dispatch", "movetoworkspace", f"special:minimized,address:{wid}"])
    elif _generic_kind(manager) == "wayland":
        spawn(["wlrctl", "toplevel", "minimize", f"app_id:{wid}"])
    else:
        spawn(["wmctrl", "-ir", str(wid), "-b", "add,hidden"])


def power(action):
    """reboot | poweroff | suspend, through the one helper that works without sudo or /sbin in PATH."""
    return spawn(["/usr/local/bin/bastille-power", action])


def quit_window_manager():
    manager = window_manager()
    command = _wm_entry(manager).get("quit")
    if command:
        spawn(command)
    elif manager == "windowmaker":
        spawn(["pkill", "-TERM", "-x", "wmaker"])
    else:
        sway_msg("exit")


def sway_subscribe(callback):
    """Call callback() on window/workspace events (debounced by the caller)."""
    try:
        command = "i3-msg" if window_manager() == "i3" else "swaymsg"
        p = subprocess.Popen([command, "-t", "subscribe", "-m", '["window","workspace"]'],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except Exception:  # noqa: BLE001
        return
    ch = GLib.IOChannel.unix_new(p.stdout.fileno())

    def on_io(_ch, _cond):
        try:
            p.stdout.readline()
        except Exception:  # noqa: BLE001
            return False
        callback()
        return True
    GLib.io_add_watch(ch, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, on_io)
    sway_subscribe.proc = p


# ── applications ──────────────────────────────────────────────────────────────

def is_live():
    try:
        return os.path.isdir("/run/live/medium") or "boot=live" in open("/proc/cmdline").read()
    except Exception:  # noqa: BLE001
        return False


def desktop_base(info):
    did = info.get_id() or ""
    return did[:-8] if did.endswith(".desktop") else did


def all_apps():
    """Apps the user actually has: Bastille's own apps plus anything installed from the App Store
    (Flatpak) or into ~/.local. Distro leftovers (foot, htop, vim, firefox-esr ...) are hidden."""
    out = []
    for a in Gio.AppInfo.get_all():
        if not a.should_show():
            continue
        base = desktop_base(a)
        path = getattr(a, "get_filename", lambda: "")() or ""
        if base.startswith("bastille-"):
            if base == "bastille-setup" or (base == "bastille-install" and not is_live()):
                continue
            # On the live image, Mail and Messages remain separately discoverable
            # app-catalog entries. Installed systems use Communications instead;
            # the app updater removes the legacy desktop entries after migration.
            if base in ("bastille-mail", "bastille-messages") and not is_live():
                continue
            out.append(a)
        elif "/flatpak/exports/" in path or "/.local/share/applications/" in path:
            out.append(a)
    out.sort(key=lambda a: a.get_display_name().lower())
    return out


def app_by_id(desktop_id):
    try:
        return Gio.DesktopAppInfo.new(desktop_id)
    except TypeError:
        return None


_names = {}


def app_name_for(app_id):
    """Human name for a sway app_id (org.bastilleos.Files -> Files), or '' when unknown."""
    if not app_id:
        return ""
    key = app_id.lower()
    if key in _names:
        return _names[key]
    tail = key.split(".")[-1]
    name = ""
    for a in Gio.AppInfo.get_all():
        base = desktop_base(a).lower()
        wm = (getattr(a, "get_startup_wm_class", lambda: "")() or "").lower()
        if key in (base, wm) or base in ("bastille-" + tail, tail):
            name = a.get_display_name()
            break
    _names[key] = name
    return name


def _strip_codes(cmd):
    return re.sub(r"\s%[a-zA-Z]", "", cmd).replace("%%", "%").strip()


def launch(info):
    """Start an application reliably (clean environment, terminal apps in foot). True if started."""
    base = desktop_base(info)
    try:
        recent = state_load("recent.json", {}).get("apps", [])
        recent = [base] + [r for r in recent if r != base]
        state_save("recent.json", {"apps": recent[:10]})
    except Exception:  # noqa: BLE001
        pass
    try:
        cmdline = _strip_codes(info.get_commandline() or "")
        if getattr(info, "get_boolean", lambda k: False)("Terminal") and cmdline:
            terminal = "foot"
            active = state_load("active-rice.json", {})
            rice_id = active.get("id", "") if isinstance(active, dict) else ""
            manifest = os.path.join(STATE_DIR, "rices", rice_id, "manifest.json") if rice_id else ""
            profile = read_text(manifest)
            if profile:
                try:
                    terminal = json.loads(profile).get("terminal", "foot")
                except ValueError:
                    pass
            terminal_commands = {"foot": ["foot", "-e"], "alacritty": ["alacritty", "-e"],
                                 "kitty": ["kitty"]}
            command = terminal_commands.get(terminal, terminal_commands["foot"])
            if not shutil.which(command[0]):
                command = terminal_commands["foot"]
            return spawn([*command, *shlex.split(cmdline)])
        ctx = Gio.AppLaunchContext()
        ctx.unsetenv("LD_PRELOAD")
        if info.launch([], ctx):
            return True
        log(f"Gio launch of {base} returned False, falling back to Exec")
    except Exception as e:  # noqa: BLE001
        log(f"Gio launch of {base} failed: {e}")
    try:
        return spawn(shlex.split(_strip_codes(info.get_commandline() or "")))
    except Exception as e:  # noqa: BLE001
        log(f"fallback launch of {base} failed: {e}")
        return False


def open_path(path):
    """Folders open in Files, everything else through the default handler."""
    if os.path.isdir(path):
        return spawn(["bastille-files", path])
    return spawn(["xdg-open", path])


def recent_apps(n=5):
    out = []
    for did in state_load("recent.json", {}).get("apps", []):
        info = app_by_id(did + ".desktop")
        if info is not None and info.should_show():
            out.append(info)
        if len(out) >= n:
            break
    return out


def about_info():
    d = {"version": read_text("/etc/bastille/version", "dev"), "codename": read_text("/etc/bastille/codename", ""), "kernel": os.uname().release,
         "host": os.uname().nodename, "arch": os.uname().machine}
    cpu = ""
    try:
        for line in open("/proc/cpuinfo"):
            k, _, v = line.partition(":")
            if k.strip() in ("model name", "Hardware", "Model", "Processor") and v.strip():
                cpu = v.strip()
                break
    except Exception:  # noqa: BLE001
        pass
    d["cpu"] = cpu or os.uname().machine
    try:
        kb = int(next(l for l in open("/proc/meminfo") if l.startswith("MemTotal")).split()[1])
        d["memory"] = f"{kb / 1048576:.1f} GB"
    except Exception:  # noqa: BLE001
        d["memory"] = "—"
    return d


def read_text(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:  # noqa: BLE001
        return default


# ── network / battery / audio / brightness ────────────────────────────────────

def network():
    """('wifi'|'eth'|'none', ssid_or_iface)"""
    out = run(["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device"])
    for line in out.splitlines():
        t, s, c = (line.split(":") + ["", "", ""])[:3]
        if s == "connected":
            return ("wifi" if t == "wifi" else "eth"), c
    return "none", ""


def wifi_enabled():
    return run(["nmcli", "radio", "wifi"]) == "enabled"


def set_wifi(on):
    run(["nmcli", "radio", "wifi", "on" if on else "off"], timeout=5)


def wifi_networks(rescan="auto", timeout=8):
    """[(ssid, signal, in_use, secured)], strongest first, one row per SSID."""
    out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", rescan],
              timeout=timeout)
    nets = {}
    for line in out.splitlines():
        parts = line.replace("\\:", "\x00").split(":")
        if len(parts) < 4 or not parts[1]:
            continue
        ssid = parts[1].replace("\x00", ":")
        try:
            sig = int(parts[2] or 0)
        except ValueError:
            sig = 0
        row = (ssid, sig, parts[0] == "*", bool(parts[3].strip()))
        if ssid not in nets or row[2] or (not nets[ssid][2] and sig > nets[ssid][1]):
            nets[ssid] = row
    return sorted(nets.values(), key=lambda n: (not n[2], -n[1], n[0].lower()))


def wifi_known():
    out = run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"])
    known = set()
    for line in out.splitlines():
        name, _, typ = line.rpartition(":")
        if typ in ("802-11-wireless", "wifi"):
            known.add(name.replace("\\:", ":"))
    return known


def _nm_message(text):
    """Turn nmcli's stderr into something a person can act on."""
    low = text.lower()
    if "secrets were required" in low or "no secrets" in low or "802-1x" in low and "secret" in low:
        return "NEED_PASSWORD"
    if "no network with ssid" in low:
        return "Network not in range"
    if "timeout" in low or "timed out" in low:
        return "Timed out. Check the password and signal"
    lines = [l for l in text.strip().splitlines() if l.strip() and not l.lower().startswith("hint")]
    return lines[-1].replace("Error: ", "") if lines else "Could not connect"


def wifi_device():
    for line in run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"]).splitlines():
        dev, _, typ = line.partition(":")
        if typ == "wifi":
            return dev
    return ""


def _nm_delete(ssid):
    subprocess.run(["nmcli", "connection", "delete", "id", ssid], capture_output=True, timeout=10)


def wifi_connect(ssid, password=None):
    """(ok, message). Known networks reuse their saved profile.

    A failed attempt must not leave its half-made profile behind, and a saved
    profile that no longer fits this machine (wrong interface, stale key) is
    dropped and rebuilt from scratch on the real Wi-Fi device.
    Message "NEED_PASSWORD" asks the UI for one.
    """
    try:
        dev = wifi_device()
        ifn = ["ifname", dev] if dev else []
        if password is None and ssid in wifi_known():
            r = subprocess.run(["nmcli", "connection", "up", "id", ssid] + ifn,
                               capture_output=True, text=True, timeout=45)
            if r.returncode == 0:
                return True, ""
            _nm_delete(ssid)          # stale or mismatched profile: start clean below
        elif ssid in wifi_known():
            _nm_delete(ssid)
        cmd = ["nmcli", "device", "wifi", "connect", ssid] + (["password", password] if password else []) + ifn
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if r.returncode == 0:
            return True, ""
        msg = _nm_message(r.stderr or r.stdout)
        _nm_delete(ssid)
        return False, ("Wrong password" if msg == "NEED_PASSWORD" and password else msg)
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def wifi_disconnect():
    for line in run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device"]).splitlines():
        dev, typ, state = (line.split(":") + ["", "", ""])[:3]
        if typ == "wifi" and state == "connected":
            run(["nmcli", "device", "disconnect", dev], timeout=10)


def battery():
    """(percent, charging) or None when there is no battery."""
    plugged = False
    for a in glob.glob("/sys/class/power_supply/A*"):     # AC / ADP1 / ACAD
        try:
            plugged = plugged or open(a + "/online").read().strip() == "1"
        except Exception:  # noqa: BLE001
            continue
    for d in glob.glob("/sys/class/power_supply/BAT*"):
        try:
            pct = int(open(d + "/capacity").read())
            st = open(d + "/status").read().strip()
            # "Charging", "Full", or "Not charging" with the charger connected all
            # mean mains power is present, so show the charging bolt.
            return pct, st in ("Charging", "Full") or plugged
        except Exception:  # noqa: BLE001
            continue
    return None


def volume():
    """(0..100, muted)"""
    out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    if out.startswith("Volume:"):
        try:
            return int(float(out.split()[1]) * 100), "MUTED" in out
        except Exception:  # noqa: BLE001
            pass
    return 50, False


def set_volume(pct):
    spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{max(0, min(100, int(pct)))}%"])


def toggle_mute():
    spawn(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])


def brightness():
    out = run(["brightnessctl", "-m"])
    try:
        return int(out.split(",")[3].rstrip("%"))
    except Exception:  # noqa: BLE001
        return None


def set_brightness(pct):
    spawn(["brightnessctl", "set", f"{max(1, min(100, int(pct)))}%"])


def vpn_active():
    return "wg" in run(["ip", "-o", "link", "show", "type", "wireguard"]) or \
        "tun" in run(["ip", "-o", "link", "show", "type", "tun"])


def bluetooth_blocked():
    return bt_state() in ("blocked", "none")


def bt_tools():
    return shutil.which("bluetoothctl") is not None


def bt_state():
    """'none' (no adapter / no bluez), 'blocked' (rfkill, Bastille's default), 'off', 'on'."""
    rf = run(["rfkill", "list", "bluetooth"])
    if not rf:
        return "none"
    if re.search(r"(Soft|Hard) blocked: yes", rf):
        return "blocked"
    if not bt_tools():
        return "none"
    return "on" if "Powered: yes" in run(["bluetoothctl", "show"], timeout=4) else "off"


def set_bluetooth(on):
    if on:
        run(["rfkill", "unblock", "bluetooth"], timeout=5)
        if bt_tools():
            run(["bluetoothctl", "power", "on"], timeout=6)
    else:
        if bt_tools():
            run(["bluetoothctl", "power", "off"], timeout=6)
        run(["rfkill", "block", "bluetooth"], timeout=5)


def bt_devices():
    """[dict(mac, name, connected, paired, battery, kind)] for known devices."""
    if not bt_tools():
        return []
    devs = []
    for line in run(["bluetoothctl", "devices"], timeout=5).splitlines():
        parts = line.split(" ", 2)
        if len(parts) < 3 or parts[0] != "Device":
            continue
        mac, name = parts[1], parts[2]
        info = run(["bluetoothctl", "info", mac], timeout=4)
        bat = re.search(r"Battery Percentage: 0x[0-9a-fA-F]+ \((\d+)\)", info)
        kind = re.search(r"Icon: (\S+)", info)
        devs.append({"mac": mac, "name": name, "connected": "Connected: yes" in info,
                     "paired": "Paired: yes" in info, "battery": int(bat.group(1)) if bat else None,
                     "kind": kind.group(1) if kind else ""})
    devs.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return devs


def bt_connect(mac, on=True):
    out = run(["bluetoothctl", "connect" if on else "disconnect", mac], timeout=15)
    return ("successful" in out.lower()) if on else True


# ── DND (shared with the notification daemon) ─────────────────────────────────

STATE_DIR = os.path.join(GLib.get_user_config_dir(), "bastille")


def state_load(name, default):
    try:
        with open(os.path.join(STATE_DIR, name)) as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def state_save(name, data):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(os.path.join(STATE_DIR, name), "w") as f:
            json.dump(data, f)
    except Exception:  # noqa: BLE001
        pass
