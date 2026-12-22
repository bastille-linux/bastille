"""Richer Settings pages (Updates, Appearance, Power, Notifications, Language & Region,
Accessibility, Keyboard, Mouse & Touchpad, Sound, Display).

Everything here changes real state: sway fragments in ~/.config/bastille/*.sway (loaded by
the sway config's `include ~/.config/bastille/*.sway`), shell preferences in the Bastille
state dir, gsettings, wpctl, swaymsg, or polkit-gated helpers.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk

import bdesign as bd
import i18n
import system
from bdesign import Page, Row, badge, bg, button, label, read, section, select, sh, slider, toggle
from bset_pages import CONFIG_DIR, logview, pk, swaymsg, write_sway_input

CFG = os.path.expanduser("~/.config")
UPDATER = "/usr/local/sbin/bastille-update"
APPS = "/usr/local/sbin/bastille-apps"


# ── persisted preferences (small JSON per page) ───────────────────────────────

def prefs_load(name, default=None):
    try:
        with open(os.path.join(CONFIG_DIR, name + ".json")) as f:
            return {**(default or {}), **json.load(f)}
    except (OSError, ValueError):
        return dict(default or {})


def prefs_save(name, data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, name + ".json"), "w") as f:
        json.dump(data, f)


def gget(schema, key, default=""):
    return sh(["gsettings", "get", schema, key]) or default


def gset(schema, key, val):
    bg(lambda: sh(["gsettings", "set", schema, key, str(val)]))


def choice(row, options, current, on_change):
    """Append a dropdown of (label, value) pairs to a row, preselecting `current`."""
    vals = [v for _l, v in options]
    row.append(select([l for l, _v in options], vals.index(current) if current in vals else 0,
                      lambda i: on_change(vals[i])))
    return row


def switch_row(glyph, tone, title, desc, active, on_change):
    r = Row(glyph, tone, title, desc)
    r.append(toggle(active, on_change))
    return r


# ── Sway Rices: named, reversible bundles of the supported desktop config ────

RICE_ROOT = os.path.join(CONFIG_DIR, "rices")
RICE_ACTIVE = os.path.join(CONFIG_DIR, "active-rice.json")
RICE_BACKUPS = os.path.join(CONFIG_DIR, "rice-backups")
def _load_wm_registry():
    """(label, config path under $HOME, binary, session kind) per window manager, from the shared registry."""
    fallback = {
        "sway": ("Sway", ".config/sway/config", "sway", "wayland"),
        "i3": ("i3", ".config/i3/config", "i3", "x11"),
        "hyprland": ("Hyprland", ".config/hypr/hyprland.lua", "Hyprland", "wayland"),
        "windowmaker": ("Window Maker", "GNUstep/Defaults/WindowMaker", "wmaker", "x11"),
    }
    try:
        with open("/usr/share/bastille/wm/registry.json") as f:
            raw = json.load(f)
        reg = {k: (v["label"], v["config"], v["binary"], v["type"]) for k, v in raw.items() if not k.startswith("_")}
        return reg or fallback, {k: v for k, v in raw.items() if not k.startswith("_")}
    except (OSError, ValueError, KeyError):
        return fallback, {}


RICE_WMS, WM_REGISTRY = _load_wm_registry()
RICE_HOME_FILES = tuple(dict.fromkeys(
    [v[1] for v in RICE_WMS.values()] + [
        ".config/sxhkd/sxhkdrc",
        ".icewm/keys",
        ".fluxbox/keys",
        ".config/foot/foot.ini",
        ".config/alacritty/alacritty.toml",
        ".config/kitty/kitty.conf",
        ".config/swaylock/config",
        ".config/bastille/user.css",
        ".config/bastille/appearance.json",
    ]))
RICE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _rice_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _rice_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(temp, path)


def _rice_id(name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "rice"
    candidate, n = base, 2
    while os.path.exists(os.path.join(RICE_ROOT, candidate)):
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def _rice_profile(rice_id):
    if not RICE_ID_RE.fullmatch(rice_id or ""):
        return None
    root = os.path.join(RICE_ROOT, rice_id)
    manifest = _rice_json(os.path.join(root, "manifest.json"))
    if not isinstance(manifest, dict) or manifest.get("schema") != 1:
        return None
    manifest.setdefault("window_manager", "sway")
    manifest.setdefault("terminal", "foot")
    if manifest["window_manager"] not in RICE_WMS:
        manifest["window_manager"] = "sway"
    return {"id": rice_id, "root": root, **manifest}


def _rice_profiles():
    os.makedirs(RICE_ROOT, exist_ok=True)
    out = []
    for rice_id in sorted(os.listdir(RICE_ROOT)):
        profile = _rice_profile(rice_id)
        if profile:
            out.append(profile)
    return out


def _rice_active_id():
    state = _rice_json(RICE_ACTIVE, {})
    return state.get("id", "") if isinstance(state, dict) else ""


def _rice_home_path(relative):
    return os.path.join(os.path.expanduser("~"), relative)


def _rice_store_home(source_home, profile_home):
    os.makedirs(profile_home, exist_ok=True)
    for relative in RICE_HOME_FILES:
        source = os.path.join(source_home, relative)
        if relative == ".config/sway/config" and not os.path.isfile(source):
            source = "/etc/skel/.config/sway/config"
        elif relative == ".config/i3/config" and not os.path.isfile(source):
            source = "/etc/skel/.config/i3/config"
        elif relative == ".config/hypr/hyprland.lua" and not os.path.isfile(source):
            source = "/etc/skel/.config/hypr/hyprland.lua"
        target = os.path.join(profile_home, relative)
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
        else:
            try:
                os.remove(target)
            except FileNotFoundError:
                pass
    fragments = os.path.join(source_home, ".config", "bastille")
    fragment_target = os.path.join(profile_home, ".config", "bastille", "fragments")
    if os.path.isdir(fragment_target):
        shutil.rmtree(fragment_target)
    os.makedirs(fragment_target, exist_ok=True)
    if os.path.isdir(fragments):
        for path in sorted(os.listdir(fragments)):
            if path.endswith(".sway") and os.path.isfile(os.path.join(fragments, path)):
                shutil.copy2(os.path.join(fragments, path), os.path.join(fragment_target, path))


def _rice_snapshot(rice_id, home=None):
    home = home or os.path.expanduser("~")
    profile_root = os.path.join(RICE_ROOT, rice_id)
    profile_home = os.path.join(profile_root, "home")
    _rice_store_home(home, profile_home)


def _rice_create(name, source_id=None):
    name = " ".join((name or "").split())
    if not name or len(name) > 48:
        raise ValueError("Enter a name between 1 and 48 characters.")
    rice_id = _rice_id(name)
    root = os.path.join(RICE_ROOT, rice_id)
    os.makedirs(root)
    try:
        source = _rice_profile(source_id) if source_id else None
        if source:
            shutil.copytree(os.path.join(source["root"], "home"), os.path.join(root, "home"),
                            dirs_exist_ok=True)
        else:
            _rice_store_home(os.path.expanduser("~"), os.path.join(root, "home"))
        _rice_write_json(os.path.join(root, "manifest.json"),
                         {"schema": 1, "name": name, "created": int(time.time()), "updated": int(time.time()),
                          "window_manager": source.get("window_manager", "sway") if source else "sway",
                          "terminal": source.get("terminal", "foot") if source else "foot"})
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    return rice_id


def _rice_save(rice_id):
    profile = _rice_profile(rice_id)
    if not profile:
        raise ValueError("Select a valid rice first.")
    _rice_snapshot(rice_id)
    profile["updated"] = int(time.time())
    profile.pop("id", None)
    profile.pop("root", None)
    _rice_write_json(os.path.join(RICE_ROOT, rice_id, "manifest.json"), profile)


def _rice_validate(rice_id, override_config=None, manager_override=None):
    """Validate the selected window-manager config before activating a rice."""
    profile = _rice_profile(rice_id)
    if not profile:
        return False, "The selected rice is missing or damaged."
    manager = manager_override or profile.get("window_manager", "sway")
    if manager not in RICE_WMS:
        return False, "This rice names an unsupported window manager."
    if not shutil.which(RICE_WMS[manager][2]):
        return False, f"{RICE_WMS[manager][0]} is not installed in this system."
    home = os.path.join(profile["root"], "home")
    config = os.path.join(home, RICE_WMS[manager][1])
    if override_config is not None:
        text = override_config
    elif os.path.isfile(config):
        try:
            with open(config) as f:
                text = f.read()
        except OSError as e:
            return False, f"Could not read the {RICE_WMS[manager][0]} config: {e}"
    else:
        text = read(os.path.join("/etc/skel", RICE_WMS[manager][1]))
    try:
        if manager == "windowmaker":
            return True, "Window Maker preferences are ready to load at next login."
        check = WM_REGISTRY.get(manager, {}).get("check")
        if check:
            return _generic_wm_check(manager, check, text)
        with tempfile.TemporaryDirectory(prefix="bastille-rice-") as temp:
            config_check = os.path.join(temp, "config")
            with open(config_check, "w") as f:
                f.write(text)
            if manager == "sway":
                fragments = os.path.join(temp, "fragments")
                os.makedirs(fragments, exist_ok=True)
                profile_fragments = os.path.join(home, ".config", "bastille", "fragments")
                if os.path.isdir(profile_fragments):
                    for path in os.listdir(profile_fragments):
                        if path.endswith(".sway") and os.path.isfile(os.path.join(profile_fragments, path)):
                            shutil.copy2(os.path.join(profile_fragments, path), os.path.join(fragments, path))
                include = f"include {fragments}/*.sway"
                pattern = r"(?m)^\s*include\s+[\"']?~/.config/bastille/\*\.sway[\"']?(?:\s+#.*)?\s*$"
                if re.search(pattern, text):
                    text = re.sub(pattern, include, text)
                elif os.listdir(fragments):
                    text += "\n" + include + "\n"
                with open(config_check, "w") as f:
                    f.write(text)
                command = ["sway", "-C", "-c", config_check]
            elif manager == "i3":
                command = ["i3", "-C", "-c", config_check]
            else:
                command = ["Hyprland", "--verify-config", "-c", config_check]
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"Could not validate the {RICE_WMS[manager][0]} config: {e}"
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        return False, (detail[-1][:240] if detail else f"{RICE_WMS[manager][0]} rejected this config.")
    return True, f"{RICE_WMS[manager][0]} config is valid."


def _generic_wm_check(manager, check, text):
    """Syntax checks for the registry window managers that have no built-in `--check` mode."""
    label = RICE_WMS[manager][0]
    try:
        if check == "xml":
            import xml.etree.ElementTree as ET
            ET.fromstring(text)
        elif check == "ini":
            import configparser
            configparser.ConfigParser().read_string(text)
        elif check == "sh":
            r = subprocess.run(["sh", "-n"], input=text, capture_output=True, text=True, timeout=10)
            if r.returncode:
                return False, (r.stderr.strip().splitlines() or [f"{label} script has a syntax error."])[-1][:240]
        elif check == "awesome":
            with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as tmp:
                tmp.write(text)
            try:
                r = subprocess.run(["awesome", "-k", "-c", tmp.name], capture_output=True, text=True, timeout=15)
            finally:
                os.remove(tmp.name)
            if r.returncode:
                return False, ((r.stderr or r.stdout).strip().splitlines() or [f"{label} rejected this config."])[-1][:240]
    except Exception as e:  # noqa: BLE001
        return False, f"{label} config is not valid: {str(e)[:200]}"
    return True, f"{label} config is valid."


def _rice_make_backup(label="before-apply"):
    os.makedirs(RICE_BACKUPS, exist_ok=True)
    backup_id = f"{time.time_ns()}-{os.getpid()}-{label}"
    backup_root = os.path.join(RICE_BACKUPS, backup_id)
    os.makedirs(backup_root)
    try:
        _rice_store_home(os.path.expanduser("~"), os.path.join(backup_root, "home"))
        _rice_write_json(os.path.join(backup_root, "state.json"), {"active_id": _rice_active_id()})
    except Exception:
        shutil.rmtree(backup_root, ignore_errors=True)
        raise
    backups = sorted((os.path.join(RICE_BACKUPS, p) for p in os.listdir(RICE_BACKUPS)
                      if os.path.isfile(os.path.join(RICE_BACKUPS, p, "state.json"))),
                     key=os.path.getmtime, reverse=True)
    for old in backups[5:]:
        shutil.rmtree(old, ignore_errors=True)
    return backup_root


def _rice_install_home(profile_home):
    home = os.path.expanduser("~")
    for relative in RICE_HOME_FILES:
        source = os.path.join(profile_home, relative)
        if relative == ".config/sway/config" and not os.path.isfile(source):
            source = "/etc/skel/.config/sway/config"
        elif relative == ".config/i3/config" and not os.path.isfile(source):
            source = "/etc/skel/.config/i3/config"
        elif relative == ".config/hypr/hyprland.lua" and not os.path.isfile(source):
            source = "/etc/skel/.config/hypr/hyprland.lua"
        target = os.path.join(home, relative)
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
    config_dir = os.path.join(home, ".config", "bastille")
    os.makedirs(config_dir, exist_ok=True)
    for path in os.listdir(config_dir):
        full = os.path.join(config_dir, path)
        if path.endswith(".sway") and os.path.isfile(full):
            os.remove(full)
    fragments = os.path.join(profile_home, ".config", "bastille", "fragments")
    if os.path.isdir(fragments):
        for path in os.listdir(fragments):
            if path.endswith(".sway") and os.path.isfile(os.path.join(fragments, path)):
                shutil.copy2(os.path.join(fragments, path), os.path.join(config_dir, path))


def _rice_reload(manager):
    if manager not in RICE_WMS:
        raise ValueError(f"Unsupported window manager: {manager}")
    command = (WM_REGISTRY.get(manager) or {}).get("reload")
    if command is None:
        # Wayfire reloads its ini by itself; spectrwm applies it at next login.
        result = subprocess.CompletedProcess([], 0, "", "")
    else:
        result = subprocess.run(command, capture_output=True, text=True, timeout=12)
    if result.returncode or "error" in (result.stdout + result.stderr).lower():
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(detail[-1][:240] if detail else f"{RICE_WMS[manager][0]} did not accept the reload command.")
    appearance = _rice_json(os.path.join(os.path.expanduser("~"), ".config", "bastille", "appearance.json"), {})
    scheme = appearance.get("colour_scheme", 0) if isinstance(appearance, dict) else 0
    schemes = ["'prefer-dark'", "'prefer-light'", "'default'"]
    if isinstance(scheme, int) and 0 <= scheme < len(schemes):
        subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", schemes[scheme]],
                       capture_output=True, text=True, timeout=5)
        Adw.StyleManager.get_default().set_color_scheme(
            [Adw.ColorScheme.FORCE_DARK, Adw.ColorScheme.FORCE_LIGHT, Adw.ColorScheme.DEFAULT][scheme])
    font = appearance.get("font") if isinstance(appearance, dict) else None
    mono = appearance.get("mono_font") if isinstance(appearance, dict) else None
    for key, value in (("font-name", font), ("monospace-font-name", mono)):
        if isinstance(value, str) and value:
            subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", key, f"'{value}'"],
                           capture_output=True, text=True, timeout=5)
    subprocess.Popen(["sh", "-c", "pkill -x bastille-shell >/dev/null 2>&1 || true; "
                      "sleep 0.35; setsid bastille-shell >/dev/null 2>&1 < /dev/null &"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _rice_apply(rice_id, validated=False):
    if not validated:
        ok, detail = _rice_validate(rice_id)
        if not ok:
            raise ValueError(detail)
    active_id = _rice_active_id()
    if active_id and active_id != rice_id and _rice_profile(active_id):
        ok, detail = _rice_validate(active_id)
        if not ok:
            raise ValueError(f"Fix the active {RICE_WMS[_rice_profile(active_id).get('window_manager', 'sway')][0]} setup before switching profiles: {detail}")
        _rice_save(active_id)
    backup = _rice_make_backup()
    target = _rice_profile(rice_id)
    manager = target.get("window_manager", "sway")
    current_manager = system.window_manager()
    try:
        _rice_install_home(os.path.join(RICE_ROOT, rice_id, "home"))
        _rice_write_json(RICE_ACTIVE, {"id": rice_id, "window_manager": manager})
        if manager == current_manager:
            _rice_reload(manager)
    except Exception:
        _rice_install_home(os.path.join(backup, "home"))
        state = _rice_json(os.path.join(backup, "state.json"), {})
        _rice_write_json(RICE_ACTIVE, {"id": state.get("active_id", "")})
        try:
            _rice_reload(current_manager)
        except Exception:
            pass
        raise
    return backup


def _rice_rollback():
    candidates = sorted((os.path.join(RICE_BACKUPS, p) for p in os.listdir(RICE_BACKUPS)
                         if os.path.isfile(os.path.join(RICE_BACKUPS, p, "state.json"))),
                        key=os.path.getmtime, reverse=True) if os.path.isdir(RICE_BACKUPS) else []
    if not candidates:
        raise ValueError("There is no saved rice backup to restore yet.")
    target = candidates[0]
    current = _rice_make_backup("before-rollback")
    try:
        _rice_install_home(os.path.join(target, "home"))
        state = _rice_json(os.path.join(target, "state.json"), {})
        profile_id = state.get("active_id", "")
        profile = _rice_profile(profile_id)
        manager = profile.get("window_manager", "sway") if profile else "sway"
        if manager == system.window_manager():
            _rice_reload(manager)
        _rice_write_json(RICE_ACTIVE, {"id": profile_id, "window_manager": manager})
    except Exception:
        _rice_install_home(os.path.join(current, "home"))
        state = _rice_json(os.path.join(current, "state.json"), {})
        _rice_write_json(RICE_ACTIVE, {"id": state.get("active_id", "")})
        try:
            _rice_reload(system.window_manager())
        except Exception:
            pass
        raise
    return target


def _rice_ensure_default():
    profiles = _rice_profiles()
    active = _rice_active_id()
    if not profiles:
        active = _rice_create("Current Sway setup")
        _rice_write_json(RICE_ACTIVE, {"id": active})
        return active
    if not _rice_profile(active):
        active = profiles[0]["id"]
        _rice_write_json(RICE_ACTIVE, {"id": active})
    return active


# ── Updates: everything from inside Settings, no terminal ─────────────────────

class UpdatesPage(Page):
    def __init__(self):
        super().__init__("Bastille Updates", "Check, download and install new Bastille releases — no terminal needed")
        self.prefs = prefs_load("updates", {"auto_check": True, "update_apps": True})
        self.installed = read("/etc/bastille/version", "unknown")
        codename = read("/etc/bastille/codename", "")
        self.latest = None
        self.busy = False

        self.r_ver = Row("download", "bl", "Installed version", f"{self.installed}" + (f"  “{codename}”" if codename else ""))
        self.status = badge("Not checked", "off")
        self.r_ver.append(self.status)
        self.r_check = Row("refresh", "", "Check for updates", "Compares this system with the newest GitHub release")
        self.b_check = button("Check now", self.check)
        self.r_check.append(self.b_check)
        self.r_install = Row("download", "gn", "Install update", "Downloads, verifies the SHA256 and applies it in place")
        self.b_install = button("Install", self.install, "pri")
        self.b_install.set_sensitive(False)
        self.r_install.append(self.b_install)
        self.section("Bastille OS", self.r_ver, self.r_check, self.r_install)

        # progress area (hidden until something runs)
        self.prog_label = label("", "b2-desc", wrap=True)
        self.prog_bar = Gtk.ProgressBar()
        self.prog_bar.set_visible(False)
        self.log = Gtk.TextView()
        self.log.set_editable(False)
        self.log.set_monospace(True)
        self.log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.log_sw = Gtk.ScrolledWindow()
        self.log_sw.set_min_content_height(180)
        self.log_sw.set_child(self.log)
        self.log_sw.add_css_class("b2-card")
        self.log_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.log_box.append(self.prog_label)
        self.log_box.append(self.prog_bar)
        self.log_box.append(self.log_sw)
        self.log_box.set_visible(False)
        self.add(self.log_box)

        self.restart_row = Row("power", "am", "Restart to finish", "The update is installed. Restart so every app uses it.")
        self.restart_row.append(button("Restart now", lambda: system.power("reboot"), "pri"))
        self.restart_card = bd.section("", self.restart_row)
        self.restart_card.set_visible(False)
        self.add(self.restart_card)

        auto = switch_row("clock", "", "Check automatically", "Look for a new release each time Settings opens",
                          self.prefs["auto_check"], lambda on: self._pref("auto_check", on))
        apps = switch_row("apps", "", "Also update Bastille apps",
                          "Mail, Calendar, Notes… are refreshed from the Bastille apps repository",
                          self.prefs["update_apps"], lambda on: self._pref("update_apps", on))
        self.section("Preferences", auto, apps)
        self.section("How it works",
                     Row("shield", "gn", "Verified downloads", "Every release is checked against its published SHA256 before anything changes"),
                     Row("layers", "bl", "Recovery point", "A snapshot is taken first, so a bad update can be rolled back"))
        if self.prefs["auto_check"]:
            GLib.timeout_add(600, lambda: (self.check(quiet=True), False)[1])

    def _pref(self, key, val):
        self.prefs[key] = val
        prefs_save("updates", self.prefs)

    def _show_log(self, text=None):
        self.log_box.set_visible(True)
        if text is not None:
            self.log.get_buffer().set_text(text)

    def _append(self, line):
        buf = self.log.get_buffer()
        buf.insert(buf.get_end_iter(), line + "\n")
        mark = buf.create_mark(None, buf.get_end_iter(), False)
        self.log.scroll_mark_onscreen(mark)

    def check(self, quiet=False):
        if self.busy:
            return
        self.b_check.set_sensitive(False)
        self.status.set_text("Checking…")

        def work():
            r = subprocess.run(["pkexec", UPDATER, "check"], capture_output=True, text=True, timeout=90)
            return r.returncode, ((r.stdout or "") + (r.stderr or "")).replace("bastille-update: ", "").strip()

        def done(res):
            self.b_check.set_sensitive(True)
            rc, out = res if res else (1, "Could not run the updater")
            m = re.search(r"Latest:\s*(\S+)", out) or re.search(r"(v\d+\.\d+\.\d+)\s*$", out)
            self.latest = m.group(1) if m else None
            for cls in ("ok", "warn", "off", "crit"):
                self.status.remove_css_class(cls)
            if rc == 0:
                self.status.set_text("Up to date")
                self.status.add_css_class("ok")
                self.r_install.set_desc("You already have the newest release")
                self.b_install.set_sensitive(False)
            elif rc == 2:
                self.status.set_text("Update available")
                self.status.add_css_class("warn")
                self.r_install.set_desc(f"{self.installed} → {self.latest or 'newer release'}" if self.latest else out.splitlines()[-1] if out else "")
                self.b_install.set_sensitive(True)
            else:
                self.status.set_text("Check failed")
                self.status.add_css_class("crit")
                if not quiet:
                    self._show_log(out or "No output from the updater.")

        bg(work, done)

    def install(self):
        if self.busy:
            return
        self.busy = True
        self.b_install.set_sensitive(False)
        self.b_check.set_sensitive(False)
        self.restart_card.set_visible(False)
        self._show_log("")
        self.prog_bar.set_visible(True)
        self.prog_label.set_text("Starting…")
        self.prog_bar.pulse()
        pulser = GLib.timeout_add(250, lambda: (self.prog_bar.pulse(), self.busy)[1])
        steps = [[UPDATER, "apply"]]
        if self.prefs.get("update_apps", True) and os.path.exists(APPS):
            steps.append([APPS, "update"])

        def run():
            failed = False
            for cmd in steps:
                GLib.idle_add(self._append, "$ " + " ".join(cmd))
                try:
                    p = subprocess.Popen(["pkexec", *cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    buf = b""
                    while True:
                        chunk = os.read(p.stdout.fileno(), 4096)
                        if not chunk:
                            break
                        buf += chunk
                        parts = re.split(rb"[\r\n]", buf)
                        buf = parts.pop()
                        for raw in parts:
                            self._line(raw.decode("utf-8", "replace").strip())
                    p.wait()
                    if p.returncode != 0:
                        failed = True
                        GLib.idle_add(self._append, f"(exit status {p.returncode})")
                        break
                except Exception as e:  # noqa: BLE001
                    failed = True
                    GLib.idle_add(self._append, f"Could not run: {e}")
                    break
            GLib.idle_add(self._finished, failed)

        threading.Thread(target=run, daemon=True).start()
        return pulser

    def _line(self, text):
        if not text:
            return
        text = text.replace("bastille-update: ", "")
        if "%" in text and ("#" in text or text.endswith("%")):      # curl progress bar
            m = re.search(r"(\d+(?:\.\d+)?)%", text)
            if m:
                GLib.idle_add(self._progress, float(m.group(1)) / 100, "Downloading… " + m.group(1) + "%")
            return
        GLib.idle_add(self._append, text)
        GLib.idle_add(self.prog_label.set_text, text[:120])

    def _progress(self, frac, text):
        self.prog_bar.set_fraction(frac)
        self.prog_label.set_text(text)

    def _finished(self, failed):
        self.busy = False
        self.b_check.set_sensitive(True)
        self.prog_bar.set_visible(False)
        if failed:
            self.prog_label.set_text("The update did not finish. Nothing was lost; you can try again.")
            self.b_install.set_sensitive(True)
        else:
            self.prog_label.set_text("Update installed.")
            self.restart_card.set_visible(True)
            self.status.set_text("Restart needed")
            for cls in ("ok", "warn", "off", "crit"):
                self.status.remove_css_class(cls)
            self.status.add_css_class("run")
            self.installed = read("/etc/bastille/version", self.installed)


# ── Appearance: theme, windows, wallpaper and a built-in config editor ────────

CONFIG_FILES = [
    # label, path, default source, how to apply
    ("Sway (window manager)", "~/.config/sway/config", "/etc/skel/.config/sway/config", "sway"),
    ("i3 (window manager)", "~/.config/i3/config", "/etc/skel/.config/i3/config", "i3"),
    ("Hyprland (window manager)", "~/.config/hypr/hyprland.lua", "/etc/skel/.config/hypr/hyprland.lua", "hyprland"),
    ("Window Maker preferences", "~/GNUstep/Defaults/WindowMaker", None, "windowmaker"),
    *[(f"{v[0]} (window manager)", "~/" + v[1], "/etc/skel/" + v[1], k)
      for k, v in RICE_WMS.items() if k not in ("sway", "i3", "hyprland", "windowmaker")],
    ("Terminal (foot)", "~/.config/foot/foot.ini", None, "none"),
    ("Terminal (Alacritty)", "~/.config/alacritty/alacritty.toml", None, "none"),
    ("Terminal (Kitty)", "~/.config/kitty/kitty.conf", None, "none"),
    ("Shell style (CSS)", "~/.config/bastille/user.css", None, "shell"),
    ("Screen lock", "~/.config/swaylock/config", "/etc/skel/.config/swaylock/config", "none"),
]

USER_CSS_HELP = """/* Your own styling for the menu bar, dock and panels. Restart the shell to apply:
   Settings → Appearance → Restart shell. Example:

   .bar { background: rgba(10, 10, 14, 0.80); }
*/
"""

ACCENTS = [("Bastille Blue", "#4f8fd4"), ("Red", "#e5534b"), ("Green", "#3fb950"),
           ("Purple", "#a371f7"), ("Orange", "#f0883e"), ("Pink", "#e56fb2"), ("Graphite", "#8b949e")]


class RicesPanel(Gtk.Box):
    """Manage named profile bundles across the shipped window-manager adapters."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.active_id = _rice_ensure_default()
        self.selected_id = self.active_id
        self.on_selected = None
        self.on_applied = None
        self._syncing = False
        self.picker = Gtk.DropDown.new_from_strings(["Loading profiles…"])
        self.picker.set_hexpand(True)
        self.picker.connect("notify::selected", self._picked)
        row = Gtk.Box(spacing=8)
        row.append(self.picker)
        row.append(button("New", self.new_profile, "pri"))
        row.append(button("Duplicate", self.duplicate_profile))
        self.append(row)

        wm_row = Gtk.Box(spacing=8)
        wm_row.append(label("Window manager", "b2-desc"))
        self.manager_pick = select([item[0] for item in RICE_WMS.values()], 0, self._manager_changed)
        wm_row.append(self.manager_pick)
        self.append(wm_row)
        term_row = Gtk.Box(spacing=8)
        term_row.append(label("Terminal", "b2-desc"))
        self.terminals = [("Foot", "foot"), ("Alacritty", "alacritty"), ("Kitty", "kitty")]
        self.terminal_pick = select([item[0] for item in self.terminals], 0, self._terminal_changed)
        term_row.append(self.terminal_pick)
        self.append(term_row)

        actions = Gtk.Box(spacing=8)
        actions.append(button("Save active setup", self.save_active))
        actions.append(button("Apply selected", self.apply_selected, "pri"))
        actions.append(button("Roll back", self.rollback))
        self.append(actions)
        self.status = label("", "b2-desc", wrap=True)
        self.append(self.status)
        self.refresh()

    def _profiles(self):
        return _rice_profiles()

    def _manager_changed(self, index):
        if self._syncing:
            return
        managers = list(RICE_WMS)
        if index >= len(managers):
            return
        self._update_manifest("window_manager", managers[index])

    def _terminal_changed(self, index):
        if not self._syncing and index < len(self.terminals):
            self._update_manifest("terminal", self.terminals[index][1])

    def _update_manifest(self, key, value):
        profile = _rice_profile(self.selected_id)
        if not profile:
            return
        manifest = {k: v for k, v in profile.items() if k not in ("id", "root")}
        manifest[key] = value
        manifest["updated"] = int(time.time())
        _rice_write_json(os.path.join(profile["root"], "manifest.json"), manifest)
        self.refresh_status(f"{key.replace('_', ' ').title()} saved in {profile['name']}. Apply this rice when ready.")

    def _picked(self, dropdown, _prop):
        profiles = self._profiles()
        index = dropdown.get_selected()
        if index < len(profiles):
            self.selected_id = profiles[index]["id"]
            self.refresh_status()
            if self.on_selected:
                self.on_selected()

    def refresh(self, selected_id=None):
        profiles = self._profiles()
        self.active_id = _rice_active_id()
        if not _rice_profile(self.active_id) and profiles:
            self.active_id = profiles[0]["id"]
            _rice_write_json(RICE_ACTIVE, {"id": self.active_id})
        if selected_id:
            self.selected_id = selected_id
        if not _rice_profile(self.selected_id):
            self.selected_id = self.active_id
        names = [p["name"] + ("  ·  Active" if p["id"] == self.active_id else "") for p in profiles]
        self.picker.set_model(Gtk.StringList.new(names or ["No profiles"]))
        index = next((i for i, p in enumerate(profiles) if p["id"] == self.selected_id), 0)
        self.picker.set_selected(index)
        profile = _rice_profile(self.selected_id)
        manager_ids = list(RICE_WMS)
        terminal_ids = [item[1] for item in self.terminals]
        self._syncing = True
        self.manager_pick.set_selected(manager_ids.index(profile.get("window_manager", "sway")) if profile else 0)
        self.terminal_pick.set_selected(terminal_ids.index(profile.get("terminal", "foot")) if profile else 0)
        self._syncing = False
        self.refresh_status()

    def refresh_status(self, message=None):
        selected = _rice_profile(self.selected_id)
        active = _rice_profile(_rice_active_id())
        if message:
            self.status.set_text(message)
        elif selected:
            active_name = active["name"] if active else "Unknown"
            manager = RICE_WMS[selected.get("window_manager", "sway")][0]
            terminal = selected.get("terminal", "foot")
            self.status.set_text(f"Active: {active_name}. Selected: {selected['name']} · {manager} · {terminal}. Same-manager changes reload now; changing to an X11/Wayland session takes effect at next login because running windows cannot move between display servers.")
        else:
            self.status.set_text("Create a profile to save a named desktop setup.")

    def config_path(self, index):
        selected = _rice_profile(self.selected_id)
        if not selected:
            return _rice_home_path(CONFIG_FILES[index][1].replace("~/", ""))
        relative = CONFIG_FILES[index][1].replace("~/", "")
        return os.path.join(selected["root"], "home", relative)

    def save_active(self, silent=False):
        try:
            self.active_id = _rice_active_id()
            _rice_save(self.active_id)
            if not silent:
                self.refresh_status("Saved the current desktop setup to its active rice.")
        except Exception as e:
            self.refresh_status(f"Could not save the active setup: {e}")

    def _name_dialog(self, heading, body, default, on_accept):
        dlg = Adw.MessageDialog.new(self.get_root())
        dlg.set_heading(heading)
        dlg.set_body(body)
        entry = Gtk.Entry()
        entry.set_text(default)
        entry.set_placeholder_text("For example: Focused work")
        entry.set_activates_default(True)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("save", "Create")
        dlg.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def response(dialog, response_id):
            if response_id == "save":
                try:
                    on_accept(entry.get_text())
                except Exception as e:
                    self.refresh_status(f"Could not create profile: {e}")
            dialog.close()

        dlg.connect("response", response)
        dlg.present()
        entry.grab_focus()

    def new_profile(self):
        self.save_active(silent=True)
        self._name_dialog("Create a rice", "Start with a copy of the active desktop setup.", "New setup",
                          lambda name: self._create_from_active(name))

    def _create_from_active(self, name):
        self.active_id = _rice_active_id()
        rice_id = _rice_create(name, self.active_id)
        self.refresh(rice_id)
        self.refresh_status("Profile created. Choose its window manager and terminal, then apply when ready.")
        if self.on_selected:
            self.on_selected()

    def duplicate_profile(self):
        selected = _rice_profile(self.selected_id)
        if not selected:
            self.refresh_status("Select a profile to duplicate.")
            return
        self._name_dialog("Duplicate rice", f"Copy {selected['name']} into a separate profile.",
                          selected["name"] + " Copy", lambda name: self._duplicate_as(name, selected["id"]))

    def _duplicate_as(self, name, source_id):
        rice_id = _rice_create(name, source_id)
        self.refresh(rice_id)
        self.refresh_status("Profile duplicated. The active desktop has not changed.")
        if self.on_selected:
            self.on_selected()

    def apply_selected(self):
        try:
            _rice_apply(self.selected_id)
            self.active_id = self.selected_id
            self.refresh(self.selected_id)
            profile = _rice_profile(self.selected_id)
            if profile.get("window_manager", "sway") == system.window_manager():
                self.refresh_status("Applied. The window manager and shell reloaded; the previous setup is saved for rollback.")
            else:
                self.refresh_status("Saved for next login. The current session stays open so its running apps are not closed.")
            if self.on_applied and profile.get("window_manager", "sway") == system.window_manager():
                self.on_applied()
        except Exception as e:
            self.refresh_status(f"Could not apply profile: {e}")

    def rollback(self):
        try:
            _rice_rollback()
            self.active_id = _rice_active_id()
            self.refresh(self.active_id)
            self.refresh_status("Restored the previous setup. Roll back again to return to the setup you just left.")
            if self.on_applied:
                self.on_applied()
        except Exception as e:
            self.refresh_status(f"Could not roll back: {e}")


class ConfigEditor(Gtk.Box):
    """Edit a config file in place, validate (sway), save, apply, reset to the shipped default."""

    def __init__(self, rices=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.rices = rices
        self.idx = 0
        top = Gtk.Box(spacing=8)
        self.picker = select([c[0] for c in CONFIG_FILES], 0, self._pick)
        top.append(self.picker)
        self.path_lbl = label("", "b2-desc")
        self.path_lbl.set_hexpand(True)
        top.append(self.path_lbl)
        self.append(top)
        self.tv = Gtk.TextView()
        self.tv.set_monospace(True)
        self.tv.set_top_margin(10)
        self.tv.set_bottom_margin(10)
        self.tv.set_left_margin(12)
        self.tv.set_right_margin(12)
        self.tv.set_wrap_mode(Gtk.WrapMode.NONE)
        self.sw = Gtk.ScrolledWindow()
        self.sw.set_min_content_height(360)
        self.sw.set_child(self.tv)
        self.sw.add_css_class("b2-card")
        self.append(self.sw)
        bar = Gtk.Box(spacing=8)
        self.msg = label("", "b2-desc")
        self.msg.set_hexpand(True)
        bar.append(self.msg)
        bar.append(button("Reset to default", self.reset, "dng"))
        bar.append(button("Revert", self.load))
        bar.append(button("Save & apply", self.save, "pri"))
        self.append(bar)
        self.load()

    @property
    def spec(self):
        return CONFIG_FILES[self.idx]

    def _path(self):
        if self.rices:
            return self.rices.config_path(self.idx)
        return os.path.expanduser(self.spec[1])

    def _pick(self, i):
        self.idx = i
        self.load()

    def load(self, *_):
        p = self._path()
        self.path_lbl.set_text(self.spec[1])
        try:
            with open(p) as f:
                text = f.read()
        except OSError:
            text = USER_CSS_HELP if self.spec[3] == "shell" else ""
            if self.rices:
                try:
                    with open(os.path.expanduser(self.spec[1])) as f:
                        text = f.read()
                except OSError:
                    pass
            if self.spec[2] and os.path.exists(self.spec[2]):
                text = text or read(self.spec[2])
        self.tv.get_buffer().set_text(text)
        self.msg.set_text("")

    def _text(self):
        b = self.tv.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), True)

    def save(self, *_):
        text = self._text()
        p = self._path()
        kind = self.spec[3]
        if self.rices and kind in RICE_WMS:
            ok, detail = _rice_validate(self.rices.selected_id, override_config=text, manager_override=kind)
            if not ok:
                self.msg.set_text(f"Not saved — {RICE_WMS[kind][0]} rejects this config: " + detail)
                return
        elif kind == "sway":
            tmp = os.path.join(CONFIG_DIR, ".sway-check")
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(tmp, "w") as f:
                f.write(text)
            r = subprocess.run(["sway", "-C", "-c", tmp], capture_output=True, text=True)
            os.remove(tmp)
            if r.returncode != 0:
                self.msg.set_text("Not saved — sway rejects this config: " + ((r.stderr or r.stdout).strip().splitlines() or ["error"])[-1][:160])
                return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.exists(p):
            shutil.copy2(p, p + ".bak")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        if self.rices:
            try:
                _rice_apply(self.rices.selected_id)
                self.rices.active_id = self.rices.selected_id
                self.rices.refresh(self.rices.selected_id)
                self.msg.set_text("Saved and applied. Previous setup is available with Roll back.")
                if self.rices.on_applied:
                    self.rices.on_applied()
            except Exception as e:
                self.msg.set_text(f"Saved to this profile but not applied: {e}")
            return
        if kind == "sway":
            swaymsg("reload")
            self.msg.set_text("Saved and reloaded. The previous version is kept as config.bak.")
        elif kind == "shell":
            self.msg.set_text("Saved. Use “Restart shell” above to apply it.")
        else:
            self.msg.set_text("Saved. Takes effect the next time the program starts.")

    def reset(self, *_):
        src = self.spec[2]
        if src and os.path.exists(src):
            self.tv.get_buffer().set_text(read(src))
            self.msg.set_text("Default loaded — press Save & apply to keep it.")
        else:
            self.tv.get_buffer().set_text(USER_CSS_HELP if self.spec[3] == "shell" else "")
            self.msg.set_text("Cleared — press Save & apply to keep it.")


class RiceStorePanel(Gtk.Box):
    """Browse and download shell themes, terminal colour schemes and window-manager setups."""

    def __init__(self, rices):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.rices = rices
        import rice_store
        self.rs = rice_store
        self.msg = label("Looking for items…", "b2-desc", wrap=True)
        self.append(self.msg)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.append(self.list)
        bg(lambda: self.rs.catalog(set(RICE_HOME_FILES)), self._show)

    def _show(self, items):
        child = self.list.get_first_child()
        while child:
            self.list.remove(child)
            child = self.list.get_first_child()
        if not items:
            self.msg.set_text("The store has nothing to show right now.")
            return
        self.msg.set_text("Items install as a new, inactive profile. Review it, then apply it from the list above. "
                          "Window-manager setups can run commands: install only ones you trust.")
        labels = {"shell": "Shell themes", "terminal": "Terminal colours", "rice": "Window-manager setups"}
        for kind in ("shell", "terminal", "rice"):
            rows = []
            for it in items:
                if it["kind"] != kind:
                    continue
                online = it.get("origin") == "online"
                row = Row({"shell": "sparkle", "terminal": "term", "rice": "layers"}.get(kind, "apps"), "bl", it["name"],
                          f"{it['description']}" + (f"  ·  by {it['author']}" if it["author"] else "") +
                          ("  ·  online" if online else ""),
                          button("Get", lambda i=it: self._get(i), "pri"))
                rows.append(row)
            if rows:
                self.list.append(section(labels[kind], *rows))

    def _get(self, item):
        self.msg.set_text(f"Downloading {item['name']}…")

        def work():
            files = self.rs.fetch_files(item)
            existing = {p["id"] for p in _rice_profiles()}
            return self.rs.install(item, RICE_ROOT, files, existing)

        def done(rid):
            if rid:
                self.msg.set_text(f"Added “{item['name']}” as a new profile. Select it in the list above to review and apply.")
                try:
                    self.rices.refresh(rid)
                except Exception:  # noqa: BLE001
                    pass
            else:
                self.msg.set_text(f"Could not install {item['name']}: checksum or download problem. Nothing was changed.")
        bg(work, done)


def _slugify(text, fallback):
    base = "".join(c if c.isalnum() else "-" for c in (text or "").strip().lower()).strip("-")
    return base or fallback


class StudioPanel(Gtk.Box):
    """Shell Studio: user-scripted desktop sectors, saved as named layouts you
    can switch between live. A plain, list-based editor for now — geometry as
    numeric fields and a script per sector — ahead of the visual drag/resize
    canvas; the data it writes (layout.json + one script per sector under
    sectors.STUDIO_DIR) is exactly what that canvas will read and write too."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        import sectors
        self.sec = sectors
        self.sec.ensure_default_layout()
        self.layout_name = self.sec.active_layout_name()
        self.layout = self.sec.Layout.load(self.layout_name)
        self.selected_id = None
        self._geo_t = None

        row = Gtk.Box(spacing=8)
        self.layout_picker = Gtk.DropDown.new_from_strings(["Loading layouts…"])
        self.layout_picker.set_hexpand(True)
        self.layout_picker.connect("notify::selected", self._layout_picked)
        row.append(self.layout_picker)
        row.append(button("New", self.new_layout, "pri"))
        row.append(button("Duplicate", self.duplicate_layout))
        row.append(button("Delete", self.delete_layout, "dng"))
        self.append(row)

        actions = Gtk.Box(spacing=8)
        actions.append(button("Use this layout", self.use_layout, "pri"))
        self.append(actions)

        self.status = label("", "b2-desc", wrap=True)
        self.append(self.status)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(self.list_box)
        self.append(button("Add sector", self.add_sector, "pri"))

        self.editor_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.append(self.editor_box)

        self._refresh_layout_picker()
        self._refresh_list()
        self._status()

    # layouts -----------------------------------------------------------------
    def _layouts(self):
        return self.sec.list_layouts()

    def _refresh_layout_picker(self, select_name=None):
        names = self._layouts()
        active = self.sec.active_layout_name()
        if select_name:
            self.layout_name = select_name
        if self.layout_name not in names:
            self.layout_name = active if active in names else (names[0] if names else self.sec.DEFAULT_LAYOUT)
        display = [n + ("  ·  Active" if n == active else "") for n in names]
        self.layout_picker.set_model(Gtk.StringList.new(display or ["No layouts"]))
        idx = names.index(self.layout_name) if self.layout_name in names else 0
        self.layout_picker.set_selected(idx)
        self.layout = self.sec.Layout.load(self.layout_name)

    def _layout_picked(self, dropdown, _prop):
        names = self._layouts()
        idx = dropdown.get_selected()
        if idx < len(names) and names[idx] != self.layout_name:
            self.layout_name = names[idx]
            self.layout = self.sec.Layout.load(self.layout_name)
            self.selected_id = None
            self._refresh_list()
            self._refresh_editor()
            self._status()

    def _status(self, message=None):
        if message:
            self.status.set_text(message)
            return
        active = self.sec.active_layout_name()
        tag = "active now" if self.layout_name == active else "not active — Use this layout to switch to it live"
        self.status.set_text(f"Editing “{self.layout_name}” ({tag}).")

    def use_layout(self):
        try:
            self.sec.set_active_layout_name(self.layout_name)
            system.spawn(["bastille-shell", "--switch-layout", self.layout_name])
            self._refresh_layout_picker(self.layout_name)
            self._status("Switched the live desktop to this layout.")
        except Exception as e:
            self._status(f"Could not switch layout: {e}")

    def _name_dialog(self, heading, body, default, on_accept):
        dlg = Adw.MessageDialog.new(self.get_root())
        dlg.set_heading(heading)
        dlg.set_body(body)
        entry = Gtk.Entry()
        entry.set_text(default)
        entry.set_activates_default(True)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "OK")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def response(dialog, response_id):
            if response_id == "ok":
                try:
                    on_accept(entry.get_text())
                except Exception as e:
                    self._status(f"Could not complete: {e}")
            dialog.close()

        dlg.connect("response", response)
        dlg.present()
        entry.grab_focus()

    def _unique_layout_name(self, wanted):
        base = _slugify(wanted, "layout")
        names = self._layouts()
        candidate, n = base, 1
        while candidate in names:
            n += 1
            candidate = f"{base}-{n}"
        return candidate

    def new_layout(self):
        self._name_dialog("Create a layout", "Starts empty — add sectors once it is created. "
                          "Letters, numbers and dashes only; anything else is dropped.",
                          "New layout", self._create_layout)

    def _create_layout(self, name):
        candidate = self._unique_layout_name(name)
        self.sec.Layout(candidate, []).save()
        self._refresh_layout_picker(candidate)
        self.selected_id = None
        self._refresh_list()
        self._refresh_editor()
        self._status(f"Created “{candidate}”. Add sectors, then Use this layout when ready.")

    def duplicate_layout(self):
        self._name_dialog("Duplicate layout", f"Copy “{self.layout_name}” into a new layout.",
                          self.layout_name + "-copy", self._do_duplicate)

    def _do_duplicate(self, name):
        candidate = self._unique_layout_name(name)
        self.sec.duplicate_layout(self.layout_name, candidate)
        self._refresh_layout_picker(candidate)
        self.selected_id = None
        self._refresh_list()
        self._refresh_editor()
        self._status(f"Duplicated into “{candidate}”.")

    def delete_layout(self):
        if self.layout_name == self.sec.DEFAULT_LAYOUT:
            self._status("The default layout can’t be deleted.")
            return
        try:
            self.sec.delete_layout(self.layout_name)
            self._refresh_layout_picker(self.sec.DEFAULT_LAYOUT)
            self.selected_id = None
            self._refresh_list()
            self._refresh_editor()
            self._status("Layout deleted.")
        except Exception as e:
            self._status(f"Could not delete layout: {e}")

    # sectors -------------------------------------------------------------------
    def _spec(self):
        return next((s for s in self.layout.sectors if s.id == self.selected_id), None)

    def _refresh_list(self):
        child = self.list_box.get_first_child()
        while child:
            self.list_box.remove(child)
            child = self.list_box.get_first_child()
        if not self.layout.sectors:
            self.list_box.append(label("No sectors yet in this layout.", "b2-desc"))
            return
        for spec in self.layout.sectors:
            row = Row("layers", "" if spec.enabled else "dng", spec.title,
                      f"x={spec.x:.2f} y={spec.y:.2f} w={spec.w:.2f} h={spec.h:.2f} · rotation {spec.rotation}°"
                      + ("" if spec.enabled else " · disabled"))
            row.append(toggle(spec.enabled, lambda on, s=spec: self._toggle_sector(s, on)))
            row.append(button("Edit", lambda _b=None, s=spec: self._select(s.id)))
            row.append(button("Remove", lambda _b=None, s=spec: self._remove_sector(s.id), "dng"))
            self.list_box.append(row)

    def _toggle_sector(self, spec, on):
        spec.enabled = bool(on)
        self.layout.save()
        self._maybe_reload_layout()
        self._refresh_list()

    def _remove_sector(self, sector_id):
        self.layout.remove_sector(sector_id)
        self.layout.save()
        if self.selected_id == sector_id:
            self.selected_id = None
            self._refresh_editor()
        self._refresh_list()
        self._maybe_reload_layout()

    def add_sector(self):
        self._name_dialog("Add a sector", "A sector is a scripted desktop panel. You can edit its "
                          "position and script right after creating it.", "New sector", self._create_sector)

    def _create_sector(self, title):
        spec = self.layout.add_sector(title=title.strip() or "Sector")
        self.layout.save()
        self._refresh_list()
        self._select(spec.id)
        self._maybe_reload_layout()
        self._status(f"Added “{spec.title}”. Edit its position and script below.")

    def _select(self, sector_id):
        self.selected_id = sector_id
        self._refresh_editor()

    # per-sector editor -----------------------------------------------------
    def _refresh_editor(self):
        child = self.editor_box.get_first_child()
        while child:
            self.editor_box.remove(child)
            child = self.editor_box.get_first_child()
        spec = self._spec()
        if not spec:
            return
        self.editor_box.append(label(f"EDITING: {spec.title}".upper(), "b2-section-title"))
        self.editor_box.append(label("Position and size as fractions of your monitor (0.00–1.00). "
                                     "Rotation is stored now and will render once a future update adds it.",
                                     "b2-desc", wrap=True))

        geo = Gtk.Box(spacing=12)
        fields = [("X", "x", spec.x, 0.0, 0.98), ("Y", "y", spec.y, 0.0, 0.98),
                  ("W", "w", spec.w, 0.02, 1.0), ("H", "h", spec.h, 0.02, 1.0)]
        for title, field, value, lo, hi in fields:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.append(label(title, "b2-desc"))
            box.append(self._geo_spin(value, lo, hi, field))
            geo.append(box)
        rot_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rot_box.append(label("Rotation", "b2-desc"))
        rotations = [0, 90, 180, 270]
        rot_box.append(select([f"{r}°" for r in rotations], rotations.index(spec.rotation),
                              lambda i: self._set_geo("rotation", rotations[i])))
        geo.append(rot_box)
        self.editor_box.append(geo)

        self.script_tv = Gtk.TextView()
        self.script_tv.set_monospace(True)
        self.script_tv.set_top_margin(10)
        self.script_tv.set_bottom_margin(10)
        self.script_tv.set_left_margin(12)
        self.script_tv.set_right_margin(12)
        sw = Gtk.ScrolledWindow()
        sw.set_min_content_height(280)
        sw.set_child(self.script_tv)
        sw.add_css_class("b2-card")
        self.editor_box.append(sw)
        self._load_script()

        bar = Gtk.Box(spacing=8)
        self.editor_msg = label("", "b2-desc")
        self.editor_msg.set_hexpand(True)
        bar.append(self.editor_msg)
        bar.append(button("Revert", self._load_script))
        bar.append(button("Save & reload", self._save_script, "pri"))
        self.editor_box.append(bar)

    def _geo_spin(self, value, lo, hi, field):
        adj = Gtk.Adjustment(value=value, lower=lo, upper=hi, step_increment=0.01, page_increment=0.1)
        sp = Gtk.SpinButton(adjustment=adj, digits=2, climb_rate=0.01)
        sp.set_valign(Gtk.Align.CENTER)
        sp.connect("value-changed", lambda s: self._set_geo(field, s.get_value()))
        return sp

    def _set_geo(self, field, value):
        spec = self._spec()
        if not spec:
            return
        kwargs = dict(title=spec.title, x=spec.x, y=spec.y, w=spec.w, h=spec.h,
                      rotation=spec.rotation, enabled=spec.enabled, script=spec.script)
        kwargs[field] = value
        idx = self.layout.sectors.index(spec)
        self.layout.sectors[idx] = self.sec.SectorSpec(spec.id, **kwargs)
        self._debounce_geo()

    def _debounce_geo(self):
        if self._geo_t:
            GLib.source_remove(self._geo_t)

        def commit():
            self.layout.save()
            self._refresh_list()
            # A geometry change needs the sector's window rebuilt at its new
            # position/size, not just its script re-run — reload_sector()
            # only does the latter, so this needs the whole-layout reload.
            self._maybe_reload_layout()
            self._geo_t = None
            return False
        self._geo_t = GLib.timeout_add(350, commit)

    def _script_path(self):
        spec = self._spec()
        return self.layout.script_path(spec) if spec else None

    def _load_script(self, *_):
        path = self._script_path()
        if not path:
            return
        try:
            with open(path) as f:
                text = f.read()
        except OSError:
            text = self.sec.SECTOR_TEMPLATE
        self.script_tv.get_buffer().set_text(text)
        self.editor_msg.set_text("")

    def _save_script(self, *_):
        path = self._script_path()
        spec = self._spec()
        if not path or not spec:
            return
        b = self.script_tv.get_buffer()
        text = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
        try:
            compile(text, path, "exec")
        except SyntaxError as e:
            self.editor_msg.set_text(f"Not saved — syntax error: {e}")
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            shutil.copy2(path, path + ".bak")
        with open(path, "w") as f:
            f.write(text)
        self._maybe_reload_layout(spec.id)
        if self.layout_name == self.sec.active_layout_name():
            self.editor_msg.set_text("Saved and reloaded on the live desktop. Previous version kept as .bak.")
        else:
            self.editor_msg.set_text("Saved. Use “Use this layout” to see it live.")

    def _maybe_reload_layout(self, sector_id=None):
        if self.layout_name != self.sec.active_layout_name():
            return
        cmd = ["bastille-shell", "--reload-sectors"]
        if sector_id:
            cmd.append(sector_id)
        system.spawn(cmd)


class AppearancePage(Page):
    def __init__(self):
        super().__init__("Appearance", "Colours, windows, wallpaper and your own config files")
        self.rices = RicesPanel()
        self._syncing = False
        self.p = prefs_load("appearance", {"accent": "#4f8fd4", "gaps_inner": 8, "gaps_outer": 6, "border": 1,
                                            "wallpaper": "", "font": "Inter 10", "mono_font": "Monospace 11",
                                            "colour_scheme": 0})

        # Theme
        def scheme(i):
            from gi.repository import Adw
            Adw.StyleManager.get_default().set_color_scheme(
                [Adw.ColorScheme.FORCE_DARK, Adw.ColorScheme.FORCE_LIGHT, Adw.ColorScheme.DEFAULT][i])
            gset("org.gnome.desktop.interface", "color-scheme", ["'prefer-dark'", "'prefer-light'", "'default'"][i])
            self.p["colour_scheme"] = i
            prefs_save("appearance", self.p)
            self.rices.save_active(silent=True)

        r1 = Row("moon", "pu", "Colour scheme", "Dark is the Bastille look; Light and System apply to apps that support them")
        self.scheme_pick = select(["Dark", "Light", "System"], self.p.get("colour_scheme", 0),
                                  lambda i: scheme(i) if not self._syncing else None)
        r1.append(self.scheme_pick)
        r2 = Row("sparkle", "bl", "Accent colour", "Window borders and highlights")
        cur = next((i for i, a in enumerate(ACCENTS) if a[1] == self.p["accent"]), 0)
        self.accent_pick = select([a[0] for a in ACCENTS], cur,
                                  lambda i: self._accent(i) if not self._syncing else None)
        r2.append(self.accent_pick)
        fonts = ["Inter 10", "Inter 11", "IBM Plex Sans 10", "IBM Plex Sans 11", "Noto Sans 10", "DejaVu Sans 10", "Cantarell 11"]
        r3 = Row("edit", "", "Interface font", "Used by window titles and GTK apps")
        self.font_pick = select(fonts, fonts.index(self.p["font"]) if self.p["font"] in fonts else 0,
                                lambda i: self._font(fonts)(i) if not self._syncing else None)
        r3.append(self.font_pick)
        mono = ["Monospace 11", "DejaVu Sans Mono 11", "IBM Plex Mono 11", "Noto Sans Mono 11"]
        r4 = Row("term", "", "Monospace font", "Terminal and code editors")
        self.mono_pick = select(mono, mono.index(self.p["mono_font"]) if self.p["mono_font"] in mono else 0,
                                lambda i: self._mono(mono[i]) if not self._syncing else None)
        r4.append(self.mono_pick)
        self.section("Theme", r1, r2, r3, r4)

        # Windows
        self.gaps_inner_slider = slider(self.p["gaps_inner"], 0, 32,
                                        lambda v: self._win("gaps_inner", v) if not self._syncing else None)
        self.gaps_outer_slider = slider(self.p["gaps_outer"], 0, 32,
                                        lambda v: self._win("gaps_outer", v) if not self._syncing else None)
        self.border_slider = slider(self.p["border"], 0, 6,
                                    lambda v: self._win("border", v) if not self._syncing else None)
        g1 = Row("layers", "", "Gap between windows", "Pixels", self.gaps_inner_slider)
        g2 = Row("layers", "", "Gap to screen edge", "Pixels", self.gaps_outer_slider)
        g3 = Row("display", "", "Border thickness", "Pixels", self.border_slider)
        self.smart_toggle = toggle(self.p.get("smart", True),
                                   lambda on: self._win("smart", on) if not self._syncing else None)
        smart = Row("grid", "", "Hide borders when a window is alone", "Smart borders and gaps", self.smart_toggle)
        self.section("Windows", g1, g2, g3,
                     smart)

        # Wallpaper — a thumbnail gallery that applies on click (no file-picker portal needed)
        walls = self._wall_list()
        self.walls = walls
        r5 = Row("display", "bl", "Wallpaper", self.p["wallpaper"] or "Bastille default")
        self.wall_row = r5
        self.wall_pick = None
        r5.append(button("Choose file…", self._choose_wall))
        self.section("Wallpaper", r5)
        self.wall_flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                     max_children_per_line=4, min_children_per_line=2,
                                     column_spacing=10, row_spacing=10, valign=Gtk.Align.START)
        self.wall_btns = {}
        for w in walls:
            self.wall_flow.append(self._wall_thumb(w))
        self.add(self.wall_flow)
        self._mark_wall()

        # Shell
        restart = Row("refresh", "", "Restart shell", "Reloads the menu bar and dock (needed after editing the shell style)")
        restart.append(button("Restart", lambda: bg(lambda: sh("pkill -x bastille-shell; sleep 0.5; setsid bastille-shell >/dev/null 2>&1 &"))))
        self.section("Shell", restart)

        # Shell Studio: user-placed, user-scripted desktop sectors, saved as
        # named layouts you can switch live. Sits alongside Rices rather than
        # replacing it — Rices still covers the window manager, terminal and
        # raw config files a layout runs on top of.
        self.add(label("SHELL STUDIO", "b2-section-title"))
        self.add(label("Add your own scripted panels to the desktop — a clock, a system monitor, anything you "
                       "can write — and arrange them as named layouts you can switch between on demand. "
                       "A sector's script runs with the same access as the shell itself, so only add sectors "
                       "you wrote or trust.", "b2-desc", wrap=True))
        self.add(StudioPanel())

        # Rices
        rices_title = label("RICES", "b2-section-title")
        self.add(rices_title)
        self.add(label("Create independent desktop profiles for Sway, i3, Hyprland and Window Maker. Same-session changes reload now; switching between X11 and Wayland is applied at next login so your running apps stay in their current session.",
                       "b2-desc", wrap=True))
        self.add(self.rices)

        # Store: shells and known-good configs
        self.add(label("STORE", "b2-section-title"))
        self.add(label("Download shell themes, terminal colour schemes and window-manager setups. Every file is "
                       "checked against a checksum before it is saved.", "b2-desc", wrap=True))
        self.add(RiceStorePanel(self.rices))

        # The editor writes into the selected profile and applies only after
        # validating Sway's configuration, leaving a rollback point first.
        ed_title = label("CONFIG FILES", "b2-section-title")
        self.add(ed_title)
        self.add(label("Edit the selected profile's Sway, terminal and shell files. Saving validates Sway, applies the profile, and keeps a rollback copy.",
                       "b2-desc", wrap=True))
        self.config_editor = ConfigEditor(self.rices)
        self.rices.on_selected = self.config_editor.load
        self.rices.on_applied = self._sync_from_active_rice
        self.add(self.config_editor)

    # apply helpers -----------------------------------------------------------
    def _save_fragment(self):
        p = self.p
        lines = [f"gaps inner {p['gaps_inner']}", f"gaps outer {p['gaps_outer']}",
                 f"default_border pixel {p['border']}", f"default_floating_border pixel {p['border']}",
                 f"smart_gaps {'on' if p.get('smart', True) else 'off'}",
                 f"smart_borders {'on' if p.get('smart', True) else 'off'}",
                 f"font pango:{p['font']}"]
        a = p["accent"]
        lines += [f"client.focused {a} #161b22 #c9d1d9 {a} {a}"]
        if p["wallpaper"]:
            lines.append(f"output * bg \"{p['wallpaper']}\" fill")
        write_sway_input("appearance", lines)
        prefs_save("appearance", p)
        swaymsg("reload")
        self.rices.save_active(silent=True)

    def _mono(self, font):
        self.p["mono_font"] = font
        prefs_save("appearance", self.p)
        gset("org.gnome.desktop.interface", "monospace-font-name", f"'{font}'")
        self.rices.save_active(silent=True)

    def _sync_from_active_rice(self):
        self.p = prefs_load("appearance", {"accent": "#4f8fd4", "gaps_inner": 8, "gaps_outer": 6,
                                            "border": 1, "wallpaper": "", "font": "Inter 10",
                                            "mono_font": "Monospace 11", "colour_scheme": 0})
        self._syncing = True
        try:
            self.scheme_pick.set_selected(max(0, min(int(self.p.get("colour_scheme", 0)), 2)))
            self.accent_pick.set_selected(next((i for i, a in enumerate(ACCENTS) if a[1] == self.p["accent"]), 0))
            fonts = ["Inter 10", "Inter 11", "IBM Plex Sans 10", "IBM Plex Sans 11", "Noto Sans 10", "DejaVu Sans 10", "Cantarell 11"]
            mono = ["Monospace 11", "DejaVu Sans Mono 11", "IBM Plex Mono 11", "Noto Sans Mono 11"]
            self.font_pick.set_selected(fonts.index(self.p["font"]) if self.p["font"] in fonts else 0)
            self.mono_pick.set_selected(mono.index(self.p["mono_font"]) if self.p["mono_font"] in mono else 0)
            self.gaps_inner_slider.set_value(int(self.p["gaps_inner"]))
            self.gaps_outer_slider.set_value(int(self.p["gaps_outer"]))
            self.border_slider.set_value(int(self.p["border"]))
            self.smart_toggle.set_active(bool(self.p.get("smart", True)))
            self.wall_row.set_desc(os.path.basename(self.p["wallpaper"]) if self.p["wallpaper"] else "Bastille default")
            self._mark_wall()
        finally:
            self._syncing = False

    def _accent(self, i):
        self.p["accent"] = ACCENTS[i][1]
        self._save_fragment()

    def _font(self, fonts):
        def cb(i):
            self.p["font"] = fonts[i]
            gset("org.gnome.desktop.interface", "font-name", f"'{fonts[i]}'")
            self._save_fragment()
        return cb

    def _win(self, key, val):
        if self._syncing:
            return
        self.p[key] = val
        self._debounce()

    def _debounce(self):
        if getattr(self, "_t", None):
            GLib.source_remove(self._t)
        self._t = GLib.timeout_add(350, lambda: (self._save_fragment(), setattr(self, "_t", None), False)[2])

    @staticmethod
    def _wall_list():
        dirs = ("/usr/share/backgrounds/bastille", os.path.expanduser("~/Pictures"),
                os.path.expanduser("~/.local/share/backgrounds"))
        out = []
        for d in dirs:
            if os.path.isdir(d):
                out += sorted(os.path.join(d, f) for f in os.listdir(d)
                              if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
        # Bastille's own first (default.jpg leads), then the user's pictures; cap the gallery for low-RAM machines
        out.sort(key=lambda p: (not p.startswith("/usr/share"), not p.endswith("default.jpg"), p))
        return out[:24]

    def _wall_thumb(self, path):
        btn = Gtk.Button()
        btn.add_css_class("b2-btn")
        btn.set_tooltip_text(os.path.basename(path))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        try:    # small decoded thumbnail, not the full 1920×1200 image (keeps memory low)
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 168, 105, True)
            pic = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(pb))
            pic.set_size_request(168, 105)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            box.append(pic)
        except Exception:  # noqa: BLE001
            box.append(Gtk.Label(label="?"))
        name = os.path.splitext(os.path.basename(path))[0].replace("-", " ").replace("_", " ").title()
        box.append(Gtk.Label(label=name))
        btn.set_child(box)
        btn.connect("clicked", lambda *_: self._wall(path))
        self.wall_btns[path] = btn
        return btn

    def _mark_wall(self):
        cur = self.p.get("wallpaper") or "/usr/share/backgrounds/bastille/default.jpg"
        for path, b in self.wall_btns.items():
            (b.add_css_class if path == cur else b.remove_css_class)("pri")

    def _wall(self, path):
        if self._syncing:
            return
        self.p["wallpaper"] = path
        self.wall_row.set_desc(os.path.basename(path))
        self._mark_wall()
        self._save_fragment()

    def _choose_wall(self):
        dlg = Gtk.FileDialog()
        f = Gtk.FileFilter()
        f.set_name("Images")
        for m in ("image/jpeg", "image/png", "image/webp"):
            f.add_mime_type(m)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f)
        dlg.set_filters(store)

        def done(d, res):
            try:
                gf = d.open_finish(res)
            except GLib.Error as e:
                if "ismissed" not in str(e) and "ancel" not in str(e):   # a real failure (e.g. no portal)
                    self._wall_path_dialog()
                return
            if gf:
                self._wall(gf.get_path())
        dlg.open(self.get_root(), None, done)

    def _wall_path_dialog(self):
        """Fallback when the system file picker is unavailable: type or paste a path."""
        dlg = Adw.MessageDialog.new(self.get_root(), "Choose a wallpaper",
                                    "The file picker isn’t available. Enter the path of a JPEG, PNG or WebP image.")
        entry = Gtk.Entry(placeholder_text="~/Pictures/photo.jpg")
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Use image")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        def resp(d, r):
            path = os.path.expanduser(entry.get_text().strip())
            if r == "ok" and os.path.isfile(path):
                self._wall(path)
        dlg.connect("response", resp)
        dlg.present()


# ── Power ─────────────────────────────────────────────────────────────────────

LOCK_OPTS = [("1 minute", 60), ("2 minutes", 120), ("3 minutes", 180), ("5 minutes", 300), ("10 minutes", 600),
             ("15 minutes", 900), ("30 minutes", 1800), ("Never", 0)]
OFF_OPTS = [("2 minutes", 120), ("5 minutes", 300), ("10 minutes", 600), ("15 minutes", 900),
            ("30 minutes", 1800), ("Never", 0)]
LID_OPTS = [("Lock the screen", "lock"), ("Lock and turn the screen off", "off"), ("Do nothing", "none")]


class PowerPage(Page):
    def __init__(self):
        super().__init__("Power", "Battery, sleep, screen lock and performance mode")
        self.p = prefs_load("power", {"lock": 180, "off": 600, "lid": "lock"})
        bat = system.battery()
        rows = []
        if bat:
            state = "Charging" if bat[1] else "On battery"
            rows.append(Row("cpu", "gn" if bat[1] else "am", f"Battery {bat[0]}%", state,
                            badge("Charging" if bat[1] else "Discharging", "ok" if bat[1] else "warn")))
            import glob
            for b in glob.glob("/sys/class/power_supply/BAT0"):
                cycles = read(b + "/cycle_count")
                full = read(b + "/energy_full") or read(b + "/charge_full")
                design = read(b + "/energy_full_design") or read(b + "/charge_full_design")
                if full.isdigit() and design.isdigit() and int(design):
                    rows.append(Row("info", "", "Battery health", f"{100 * int(full) // int(design)}% of design capacity"
                                    + (f" · {cycles} cycles" if cycles else "")))
                tech = read(b + "/technology")
                if tech:
                    rows.append(Row("info", "", "Battery type", tech))
        else:
            rows.append(Row("power", "", "Power source", "AC power — no battery detected"))
        self.section("Battery", *rows)

        disp = []
        br = system.brightness()
        if br is not None:
            disp.append(Row("sparkle", "am", "Brightness", "", slider(br, 1, 100, system.set_brightness)))
        disp.append(choice(Row("clock", "bl", "Lock screen after", "Idle time before the Bastille keyguard locks"),
                           LOCK_OPTS, self.p["lock"], lambda v: self._set("lock", v)))
        disp.append(choice(Row("display", "", "Turn screen off after", "Display power-off while idle"),
                           OFF_OPTS, self.p["off"], lambda v: self._set("off", v)))
        disp.append(choice(Row("power", "bl", "When the lid is closed", ""),
                           LID_OPTS, self.p["lid"], lambda v: self._set("lid", v)))
        self.section("Screen & sleep", *disp)

        if shutil.which("powerprofilesctl"):
            cur = sh(["powerprofilesctl", "get"]) or "balanced"
            profiles = [("Power saver", "power-saver"), ("Balanced", "balanced"), ("Performance", "performance")]
            self.section("Performance mode",
                         choice(Row("cpu", "bl", "Power profile", "Trade speed against battery life"), profiles, cur,
                                lambda v: bg(lambda: sh(["powerprofilesctl", "set", v]))))
        row = Row("power", "rd", "Power off or restart", "")
        row.append(button("Restart", lambda: system.power("reboot")))
        row.append(button("Power off", lambda: pk("/sbin/poweroff"), "dng"))
        self.section("System", row)

    def _set(self, key, val):
        self.p[key] = val
        prefs_save("power", self.p)
        lock, off = self.p["lock"], self.p["off"]
        parts = ["swayidle", "-w"]
        if lock:
            parts += ["timeout", str(lock), "'/usr/local/sbin/bastille-lock'"]
        if off:
            parts += ["timeout", str(off), "\"swaymsg 'output * power off'\"", "resume", "\"swaymsg 'output * power on'\""]
        parts += ["before-sleep", "'/usr/local/sbin/bastille-lock'"]
        lines = ["exec_always --no-startup-id sh -c \"pkill -x swayidle; exec " + " ".join(parts).replace('"', '\\"') + "\""]
        lid = self.p["lid"]
        if lid == "lock":
            lines.append("bindswitch lid:on exec /usr/local/sbin/bastille-lock")
        elif lid == "off":
            lines.append("bindswitch lid:on exec sh -c \"/usr/local/sbin/bastille-lock; swaymsg 'output * power off'\"")
            lines.append("bindswitch lid:off exec swaymsg 'output * power on'")
        write_sway_input("power", lines)
        swaymsg("reload")


# ── Notifications ─────────────────────────────────────────────────────────────

class NotificationsPage(Page):
    def __init__(self):
        super().__init__("Notifications", "Banners, Do Not Disturb and sounds")
        self.n = system.state_load("notify.json", {"duration": 6, "sound": False})
        dnd = system.state_load("dnd.json", {}).get("on", False)
        self.section("Focus", switch_row("bell", "rd", "Do Not Disturb",
                                         "Silences banners; they still collect in the notification centre", dnd,
                                         lambda _on: bg(lambda: sh(["bastille-shell", "--dnd"]))))
        dur = [("3 seconds", 3), ("6 seconds", 6), ("10 seconds", 10), ("20 seconds", 20), ("1 minute", 60)]
        self.section("Banners",
                     choice(Row("bell", "bl", "Show banners for", "How long a notification stays on screen"),
                            dur, int(self.n.get("duration", 6)), lambda v: self._set("duration", v)),
                     switch_row("speaker", "", "Play a sound", "A short chime when a notification arrives",
                                bool(self.n.get("sound")), lambda on: self._set("sound", on)))
        test = Row("bell", "bl", "Send a test notification", "Check how banners look and sound")
        test.append(button("Send", lambda: sh(["bastille-shell", "--notify", "Bastille", "This is a test notification"])))
        clear = Row("trash", "", "Clear notification history", "Removes everything from the notification centre")
        clear.append(button("Clear", lambda: sh(["bastille-shell", "--notifications"]) and None))
        self.section("Try it", test)

    def _set(self, key, val):
        self.n[key] = val
        system.state_save("notify.json", self.n)


# ── Language & Region ─────────────────────────────────────────────────────────

class LanguagePage(Page):
    def __init__(self):
        super().__init__("Language & Region", "System language, time zone, clock and formats")
        self.c = system.state_load("clock.json", {"h24": True, "seconds": False, "weekday": True, "day_first": True})
        self.code = i18n.current()
        tz = read("/etc/timezone") or os.path.basename(os.path.realpath("/etc/localtime"))
        langs = [(n if n == e else f"{n} — {e}", c) for c, n, e, _l in i18n.LANGUAGES]
        self.note = Row("info", "am", "Restart the session to apply", "")
        self.note.set_visible(False)
        self.note.append(button("Log out now", lambda: system.quit_window_manager(), "pri"))
        self.section("Language",
                     choice(Row("globe", "bl", "System language",
                                "Desktop, login screen, dates and number formats"), langs, self.code, self._lang),
                     self.note,
                     Row("info", "", "Apps",
                         "Menus and dialogs of the desktop, launcher and login screen are translated; "
                         "individual apps keep English labels until they ship translations"))
        self.section("Region",
                     Row("clock", "bl", "Time zone", tz or "UTC"),
                     Row("clock", "", "Time now", sh("date '+%A %-d %B %Y, %H:%M %Z'")))
        self.section("Menu bar clock",
                     switch_row("clock", "", "24-hour time", "Off shows 1:30 PM style", self.c.get("h24", True),
                                lambda on: self._set("h24", on)),
                     switch_row("clock", "", "Show seconds", "", self.c.get("seconds", False),
                                lambda on: self._set("seconds", on)),
                     switch_row("cal", "", "Show the weekday", "Mon 15 Nov", self.c.get("weekday", True),
                                lambda on: self._set("weekday", on)),
                     switch_row("cal", "", "Day before month", "15 Nov instead of Nov 15", self.c.get("day_first", True),
                                lambda on: self._set("day_first", on)))
        units = [("Metric (km, °C)", "metric"), ("Imperial (mi, °F)", "imperial")]
        wk = [("Monday", "mon"), ("Sunday", "sun"), ("Saturday", "sat")]
        self.section("Formats",
                     choice(Row("globe", "", "Measurement units", "Used by Weather and Maps"), units,
                            self.c.get("units", "metric"), lambda v: self._set("units", v)),
                     choice(Row("cal", "", "Week starts on", "Used by Calendar"), wk,
                            self.c.get("week", "mon"), lambda v: self._set("week", v)))

    def _lang(self, code):
        if code == self.code:
            return
        self.code = code
        loc = i18n.save(code)                       # this user: applied at next login
        # Also make it the system default (login screen, TTYs) — polkit-gated, no prompt for the active user.
        pk("/usr/local/sbin/bastille-set-locale", loc)
        self.note.set_visible(True)

    def _set(self, key, val):
        self.c[key] = val
        system.state_save("clock.json", self.c)


# ── Accessibility ─────────────────────────────────────────────────────────────

class AccessibilityPage(Page):
    def __init__(self):
        super().__init__("Accessibility", "Vision, pointer and motion")
        self.a = prefs_load("access", {"cursor_theme": "Adwaita", "cursor_size": 24})
        I = "org.gnome.desktop.interface"
        try:
            scale = float(gget(I, "text-scaling-factor", "1"))
        except ValueError:
            scale = 1.0
        vals = [0.9, 1.0, 1.25, 1.5, 2.0]
        sizes = [("Small (0.9×)", 0.9), ("Normal (1.0×)", 1.0), ("Large (1.25×)", 1.25),
                 ("Extra large (1.5×)", 1.5), ("Huge (2×)", 2.0)]
        cur = min(vals, key=lambda v: abs(v - scale))
        vision = [
            choice(Row("access", "bl", "Text size", "Applies to newly opened apps"), sizes, cur,
                   lambda v: gset(I, "text-scaling-factor", v)),
            switch_row("sparkle", "am", "Reduce motion", "Turns off animations", gget(I, "enable-animations", "true") == "false",
                       lambda on: gset(I, "enable-animations", "false" if on else "true")),
            switch_row("display", "", "High contrast", "Stronger borders and text colours",
                       gget("org.gnome.desktop.a11y.interface", "high-contrast", "false") == "true",
                       lambda on: gset("org.gnome.desktop.a11y.interface", "high-contrast", "true" if on else "false")),
            switch_row("info", "", "Underline links and use bold labels", "Easier to spot controls",
                       False, lambda on: gset(I, "toolkit-accessibility", "true" if on else "false")),
        ]
        self.section("Vision", *vision)
        cs = [("Normal (24)", 24), ("Large (32)", 32), ("Larger (48)", 48), ("Huge (64)", 64)]
        themes = ["Adwaita", "default"]
        self.section("Pointer",
                     choice(Row("access", "", "Cursor size", "Applies to the desktop and new apps"), cs,
                            int(self.a.get("cursor_size", 24)), self._cursor),
                     switch_row("access", "", "Locate pointer with a ring", "Shake or press Ctrl to find the pointer (when supported)",
                                False, lambda on: None))
        orca = shutil.which("orca")
        sr = Row("speaker", "pu", "Screen reader (Orca)", "Reads the interface aloud" if orca else "Not installed on this system")
        if orca:
            sr.append(toggle(bool(sh(["pgrep", "-x", "orca"])),
                             lambda on: bg(lambda: sh("orca --replace >/dev/null 2>&1 &" if on else "pkill -x orca"))))
        else:
            sr.append(badge("Unavailable", "off"))
        self.section("Hearing & speech", sr)

    def _cursor(self, v):
        self.a["cursor_size"] = v
        prefs_save("access", self.a)
        gset("org.gnome.desktop.interface", "cursor-size", v)
        write_sway_input("cursor", [f"seat * xcursor_theme {self.a['cursor_theme']} {v}"])
        swaymsg("seat", "*", "xcursor_theme", self.a["cursor_theme"], str(v))


# ── Keyboard ──────────────────────────────────────────────────────────────────

LAYOUTS = [("US English", "us", ""), ("UK English", "gb", ""), ("German", "de", ""), ("French", "fr", ""),
           ("Spanish", "es", ""), ("Italian", "it", ""), ("Lithuanian", "lt", ""), ("Polish", "pl", ""),
           ("Swedish", "se", ""), ("Norwegian", "no", ""), ("Danish", "dk", ""), ("Finnish", "fi", ""),
           ("Czech", "cz", ""), ("Dutch", "nl", ""), ("Portuguese", "pt", ""), ("Russian", "ru", ""),
           ("Ukrainian", "ua", ""), ("US Dvorak", "us", "dvorak"), ("US Colemak", "us", "colemak")]


class KeyboardPage(Page):
    def __init__(self):
        super().__init__("Keyboard", "Layouts, repeat rate and special keys")
        self.k = prefs_load("keyboard", {"l1": 0, "l2": -1, "delay": 300, "rate": 40, "caps": "", "compose": "",
                                          "numlock": "disabled", "switch": "grp:alt_shift_toggle"})
        names = [l[0] for l in LAYOUTS]
        second = ["None"] + names
        self.section("Layouts",
                     choice(Row("keyboard", "bl", "Primary layout", "Applied immediately and kept for next login"),
                            [(n, i) for i, n in enumerate(names)], self.k["l1"], lambda v: self._set("l1", v)),
                     choice(Row("keyboard", "", "Second layout", "Switch between them with the shortcut below"),
                            [(n, i - 1) for i, n in enumerate(second)], self.k["l2"], lambda v: self._set("l2", v)),
                     choice(Row("keyboard", "", "Switch layouts with", ""),
                            [("Alt + Shift", "grp:alt_shift_toggle"), ("Super + Space", "grp:win_space_toggle"),
                             ("Ctrl + Shift", "grp:ctrl_shift_toggle"), ("Caps Lock", "grp:caps_toggle")],
                            self.k["switch"], lambda v: self._set("switch", v)))
        self.section("Typing",
                     Row("clock", "", "Repeat delay", "Milliseconds before a held key repeats",
                         slider(self.k["delay"], 150, 800, lambda v: self._set("delay", v))),
                     Row("keyboard", "", "Repeat rate", "Characters per second",
                         slider(self.k["rate"], 10, 80, lambda v: self._set("rate", v))))
        self.section("Special keys",
                     choice(Row("keyboard", "bl", "Caps Lock key acts as", ""),
                            [("Caps Lock", ""), ("Escape", "caps:escape"), ("Control", "ctrl:nocaps"),
                             ("Disabled", "caps:none")], self.k["caps"], lambda v: self._set("caps", v)),
                     choice(Row("keyboard", "", "Compose key", "Type é ñ ü with a key sequence"),
                            [("None", ""), ("Right Alt", "compose:ralt"), ("Menu key", "compose:menu"),
                             ("Caps Lock", "compose:caps")], self.k["compose"], lambda v: self._set("compose", v)),
                     choice(Row("keyboard", "", "Num Lock at login", "Off is safer on laptops with an embedded keypad"),
                            [("Off", "disabled"), ("On", "enabled")], self.k["numlock"], lambda v: self._set("numlock", v)))

    def _set(self, key, val):
        self.k[key] = val
        if getattr(self, "_t", None):
            GLib.source_remove(self._t)
        self._t = GLib.timeout_add(300, self._apply)

    def _apply(self):
        self._t = None
        k = self.k
        a = LAYOUTS[k["l1"]]
        lays, vars_ = [a[1]], [a[2]]
        if k["l2"] >= 0:
            b = LAYOUTS[k["l2"]]
            lays.append(b[1])
            vars_.append(b[2])
        opts = ",".join(o for o in (k["switch"] if len(lays) > 1 else "", k["caps"], k["compose"]) if o)
        lines = [f"input type:keyboard xkb_layout {','.join(lays)}",
                 f"input type:keyboard xkb_variant \"{','.join(vars_)}\"",
                 f"input type:keyboard xkb_options \"{opts}\"",
                 f"input type:keyboard xkb_numlock {k['numlock']}",
                 f"input type:keyboard repeat_delay {k['delay']}",
                 f"input type:keyboard repeat_rate {k['rate']}"]
        prefs_save("keyboard", k)
        write_sway_input("keyboard", lines)
        for ln in lines:
            swaymsg(*ln.replace('"', "").split())
        swaymsg("input", "type:keyboard", "xkb_variant", ",".join(vars_) if any(vars_) else '""')
        return False


# ── Mouse & Touchpad ──────────────────────────────────────────────────────────

class MousePage(Page):
    def __init__(self):
        super().__init__("Mouse & Touchpad", "Pointer speed, tapping, scrolling and buttons")
        self.s = prefs_load("pointer", {"tap": "enabled", "natural_scroll": "enabled", "dwt": "enabled",
                                         "speed": 0.0, "scroll_factor": 1.0, "accel_profile": "adaptive",
                                         "left_handed": "disabled", "click_method": "clickfinger",
                                         "middle_emulation": "disabled", "tap_button_map": "lrm",
                                         "events": "enabled"})
        S = self.s
        self.section("Touchpad",
                     self._tog("Tap to click", "tap", "Tap with one, two and three fingers"),
                     self._tog("Natural scrolling", "natural_scroll", "Content follows your fingers"),
                     self._tog("Disable while typing", "dwt", "Avoids accidental palm touches"),
                     choice(Row("sliders", "", "Click method", "How the touchpad decides left or right click"),
                            [("By finger count", "clickfinger"), ("Button areas", "button_areas")],
                            S["click_method"], lambda v: self._set("click_method", v, "touchpad")),
                     choice(Row("sliders", "", "Tap buttons", "Which click a 2- and 3-finger tap gives"),
                            [("Left · Right · Middle", "lrm"), ("Left · Middle · Right", "lmr")],
                            S["tap_button_map"], lambda v: self._set("tap_button_map", v, "touchpad")),
                     choice(Row("sliders", "", "Touchpad when a mouse is plugged in", ""),
                            [("Keep on", "enabled"), ("Turn off", "disabled_on_external_mouse")],
                            S["events"], lambda v: self._set("events", v, "touchpad")))
        self.section("Pointer",
                     Row("sliders", "bl", "Pointer speed", "Applies to touchpad and mouse",
                         slider(int((S["speed"] + 1) * 50), 0, 100, self._speed)),
                     Row("sliders", "", "Scroll speed", "1× is normal",
                         slider(int(S["scroll_factor"] * 10), 3, 40, lambda v: self._set("scroll_factor", v / 10))),
                     choice(Row("sliders", "", "Acceleration", "Adaptive speeds up fast movements; Flat keeps them 1:1"),
                            [("Adaptive", "adaptive"), ("Flat", "flat")], S["accel_profile"],
                            lambda v: self._set("accel_profile", v)),
                     self._tog("Left-handed buttons", "left_handed", "Swap the primary and secondary buttons"),
                     self._tog("Emulate a middle click", "middle_emulation", "Press both buttons together"))

    def _tog(self, title, key, desc=""):
        r = Row("sliders", "bl", title, desc)
        r.append(toggle(self.s[key] == "enabled", lambda on, k=key: self._set(k, "enabled" if on else "disabled")))
        return r

    def _speed(self, v):
        self._set("speed", round(v / 50 - 1, 2))

    def _set(self, key, val, only=None):
        self.s[key] = val
        prefs_save("pointer", self.s)
        lines = []
        for t in ("touchpad", "pointer"):
            for k, v in self.s.items():
                if k == "speed":
                    lines.append(f"input type:{t} pointer_accel {v}")
                elif k in ("tap", "dwt", "tap_button_map", "click_method", "events") and t != "touchpad":
                    continue
                else:
                    lines.append(f"input type:{t} {k} {v}")
        write_sway_input("pointer", lines)
        for ln in lines:
            swaymsg(*ln.split())


# ── Sound ─────────────────────────────────────────────────────────────────────

def wp_devices(section):
    """[(id, name, is_default)] for 'Sinks' or 'Sources' from `wpctl status`."""
    grab, res = False, []
    for line in sh(["wpctl", "status"]).splitlines():
        clean = re.sub(r"^[\s\u2502\u251c\u2514\u2500\-|`]+", "", line)
        if clean.rstrip() == section + ":":
            grab = True
            continue
        if not grab:
            continue
        m = re.match(r"^[\s\u2502|]*(\*?)\s*(\d+)\.\s+(.+?)\s*(?:\[vol|$)", line)
        if m:
            res.append((int(m.group(2)), m.group(3).strip(), bool(m.group(1))))
        elif clean.endswith(":"):
            break
    return res


class SoundPage(Page):
    def __init__(self):
        super().__init__("Sound", "Output, input and volume")
        v, muted = system.volume()
        sinks, sources = wp_devices("Sinks"), wp_devices("Sources")
        out = [Row("speaker", "bl", "Output volume", "", slider(v, 0, 100, system.set_volume)),
               switch_row("speaker", "", "Mute output", "Silence the default output", muted, lambda on: system.toggle_mute())]
        if sinks:
            out.insert(0, choice(Row("speaker", "bl", "Output device", "Speakers, headphones, HDMI…"),
                                 [(n, i) for i, n, _d in sinks], next((i for i, _n, d in sinks if d), sinks[0][0]),
                                 lambda i: bg(lambda: sh(["wpctl", "set-default", str(i)]))))
        self.section("Output", *out)
        inp = [Row("camera", "", "Input volume", "",
                   slider(self._vol("@DEFAULT_AUDIO_SOURCE@"), 0, 100,
                          lambda p: bg(lambda: sh(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", f"{p / 100:.2f}"])))),
               switch_row("camera", "rd", "Mute microphone", "Mute the default input",
                          "MUTED" in sh(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"]),
                          lambda on: bg(lambda: sh(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if on else "0"])))]
        if sources:
            inp.insert(0, choice(Row("camera", "", "Input device", "Built-in or external microphone"),
                                 [(n, i) for i, n, _d in sources], next((i for i, _n, d in sources if d), sources[0][0]),
                                 lambda i: bg(lambda: sh(["wpctl", "set-default", str(i)]))))
        self.section("Input", *inp)
        test = Row("speaker", "", "Play a test sound", "")
        test.append(button("Play", lambda: bg(lambda: sh("paplay /usr/share/sounds/freedesktop/stereo/bell.oga || speaker-test -t sine -l 1 -c 2"))))
        self.section("Test", test)

    @staticmethod
    def _vol(target):
        m = re.search(r"([\d.]+)", sh(["wpctl", "get-volume", target]))
        return int(float(m.group(1)) * 100) if m else 50


# ── Display ───────────────────────────────────────────────────────────────────

class DisplayPage(Page):
    def __init__(self):
        super().__init__("Display", "Resolution, scale, rotation and night light")
        self.d = prefs_load("display", {})
        try:
            outs = json.loads(sh(["swaymsg", "-t", "get_outputs", "-r"]) or "[]")
        except ValueError:
            outs = []
        if not outs:
            self.section("", Row("display", "am", "No display information", "Settings must run inside the Bastille desktop"))
        for o in outs:
            name = o.get("name", "?")
            cur = o.get("current_mode") or {}
            modes = sorted({(m["width"], m["height"], round(m["refresh"] / 1000)) for m in o.get("modes", [])},
                           key=lambda m: (-m[0] * m[1], -m[2]))[:14]
            labels = [f"{w}×{h} @ {r} Hz" for w, h, r in modes]
            cur_i = next((i for i, m in enumerate(modes) if m[0] == cur.get("width") and m[1] == cur.get("height")
                          and m[2] == round(cur.get("refresh", 0) / 1000)), 0)
            rows = []
            if modes:
                rows.append(choice(Row("display", "bl", "Resolution & refresh rate", f"{o.get('make', '')} {o.get('model', '')}".strip()),
                                   [(l, i) for i, l in enumerate(labels)], cur_i,
                                   lambda i, n=name, ms=modes: self._mode(n, ms[i])))
            scales = [("100%", 1.0), ("125%", 1.25), ("150%", 1.5), ("175%", 1.75), ("200%", 2.0)]
            cs = o.get("scale", 1.0)
            rows.append(choice(Row("display", "", "Scale", "Make everything larger or smaller"), scales,
                               min((s for _l, s in scales), key=lambda s: abs(s - cs)),
                               lambda v, n=name: self._set(n, "scale", v)))
            rows.append(choice(Row("display", "", "Rotation", ""),
                               [("Normal", "normal"), ("90°", "90"), ("180°", "180"), ("270°", "270")],
                               o.get("transform", "normal"), lambda v, n=name: self._set(n, "transform", v)))
            self.section(name, *rows)
        if shutil.which("wlsunset"):
            self.n = prefs_load("night", {"on": False, "temp": 4000})
            self.section("Night light",
                         switch_row("sparkle", "am", "Warmer colours in the evening", "Reduces blue light after sunset",
                                    self.n["on"], lambda on: self._night("on", on)),
                         choice(Row("sparkle", "", "Warmth", ""),
                                [("Slightly warm", 5000), ("Warm", 4000), ("Very warm", 3000)], self.n["temp"],
                                lambda v: self._night("temp", v)))
        else:
            self.section("Night light", Row("sparkle", "am", "Night light", "Available in the next system image (needs wlsunset)",
                                            badge("Soon", "off")))

    def _set(self, name, key, val):
        self.d.setdefault(name, {})[key] = val
        self._save()

    def _mode(self, name, m):
        self.d.setdefault(name, {})["mode"] = f"{m[0]}x{m[1]}@{m[2]}Hz"
        self._save()

    def _save(self):
        lines = []
        for name, v in self.d.items():
            parts = [f"output {name}"]
            if "mode" in v:
                parts.append(f"mode {v['mode']}")
            if "scale" in v:
                parts.append(f"scale {v['scale']}")
            if "transform" in v:
                parts.append(f"transform {v['transform']}")
            lines.append(" ".join(parts))
        prefs_save("display", self.d)
        write_sway_input("display", lines)
        for ln in lines:
            swaymsg(*ln.split())

    def _night(self, key, val):
        self.n[key] = val
        prefs_save("night", self.n)
        sh("pkill -x wlsunset")
        lines = []
        if self.n["on"]:
            cmd = f"wlsunset -t {self.n['temp']} -T 6500 -S 07:00 -s 19:30"
            lines = [f"exec_always --no-startup-id sh -c \"pkill -x wlsunset; exec {cmd}\""]
            bg(lambda: sh(f"setsid {cmd} >/dev/null 2>&1 &"))
        write_sway_input("night", lines or ["# night light off"])


# ── Sign-in & Lockout (what is asked, when, how often, what happens after failures) ──────────

class SignInLockoutPage(Page):
    """Edits /etc/bastille/auth-policy.json through bastille-authpolicy (polkit admin prompt on Apply)."""

    MINUTES = [("1 minute", 1), ("5 minutes", 5), ("10 minutes", 10), ("15 minutes", 15),
               ("30 minutes", 30), ("1 hour", 60), ("4 hours", 240)]
    TRIES = [("3 attempts", 3), ("5 attempts", 5), ("7 attempts", 7), ("10 attempts", 10)]
    WINDOWS = [("5 minutes", 300), ("15 minutes", 900), ("1 hour", 3600), ("24 hours", 86400)]
    LOCKS = [("30 seconds", 30), ("10 minutes", 600), ("1 hour", 3600), ("24 hours", 86400)]
    ACTIONS = [("Pause sign-in briefly", "delay"), ("Lock the account for a while", "lock-account"),
               ("Log the user out", "logout"), ("Restart the computer", "reboot"),
               ("Power off the computer", "poweroff"),
               ("Destroy keys and power off (irreversible)", "wipe")]

    def __init__(self):
        super().__init__("Sign-in & Lockout", "What Bastille asks for, how often, and what happens after wrong passwords")
        import authpolicy
        self.ap = authpolicy
        self.p = authpolicy.load()
        self.dirty = False

        self.section("Sign-in",
                     choice(Row("lock", "bl", "Login screen asks for", "The PIN option keeps the duress PIN working"),
                            [("PIN or password", "pin-or-password"), ("Password only", "password")],
                            self.p["login"]["method"], lambda v: self._set("login", "method", v)))

        sudo_rows = [
            choice(Row("key", "am", "Terminal administrator prompts (sudo)", "How often sudo asks for your password"),
                   [("Every time", "always"), ("After a timeout", "minutes"), ("Once per terminal session", "session")],
                   self.p["sudo"]["reprompt"], lambda v: self._set("sudo", "reprompt", v)),
            choice(Row("clock", "", "Remember sudo password for", "Used when the setting above is “After a timeout”"),
                   self.MINUTES, self.p["sudo"]["minutes"], lambda v: self._set("sudo", "minutes", v)),
            choice(Row("shield", "bl", "App administrator prompts", "Settings, Store, Updates and other apps (Bastille keeps it for about 5 minutes)"),
                   [("Every time", "always"), ("Remember briefly", "keep")],
                   self.p["admin"]["reprompt"], lambda v: self._set("admin", "reprompt", v)),
        ]
        self.section("Administrator prompts", *sudo_rows)

        lo = self.p["lockout"]
        self.section("After failed attempts",
                     switch_row("shield", "rd", "Limit wrong passwords", "Count failures at sign-in and for sudo",
                                lo["enabled"], lambda a: self._set("lockout", "enabled", a)),
                     choice(Row("lock", "", "Allow", "Wrong attempts before the action below"),
                            self.TRIES, lo["max_failures"], lambda v: self._set("lockout", "max_failures", v)),
                     choice(Row("clock", "", "Counted within", "Older failures are forgotten after this long"),
                            self.WINDOWS, lo["window_s"], lambda v: self._set("lockout", "window_s", v)),
                     choice(Row("power", "rd", "Then", "What happens when the limit is reached"),
                            self.ACTIONS, lo["action"], lambda v: self._set("lockout", "action", v)),
                     choice(Row("clock", "", "Account stays locked for", "Used by “Lock the account” and a brief pause"),
                            self.LOCKS, lo["unlock_s"], lambda v: self._set("lockout", "unlock_s", v)),
                     switch_row("user", "am", "Include the root account", "Risky: root can also be locked out",
                                lo["include_root"], lambda a: self._set("lockout", "include_root", a)))

        self.warn = label("", "b2-desc", wrap=True)
        self.add(self.warn)
        self.status = label("", "b2-desc", wrap=True)
        self.add(self.status)
        actions = Row("check", "gn", "Apply these rules", "Asks for an administrator password",
                      button("Apply", self._apply, "pri"), button("Restore stock rules", self._restore))
        self.section("", actions)
        self._refresh_warnings()

    def _set(self, group, key, val):
        self.p[group][key] = val
        self.p = self.ap.normalize(self.p)
        self.dirty = True
        self._refresh_warnings()
        self.status.set_text("Changes not applied yet.")

    def _refresh_warnings(self):
        w = self.ap.warnings(self.p)
        self.warn.set_text("\n".join("⚠ " + x for x in w))
        self.warn.set_visible(bool(w))

    def _run(self, *args, on_done=None):
        def work():
            r = subprocess.run(["pkexec", "/usr/local/sbin/bastille-authpolicy", *args],
                               capture_output=True, text=True, timeout=120)
            GLib.idle_add(on_done, r.returncode, (r.stdout + r.stderr).strip())
        bg(work)

    def _apply(self):
        fd, path = tempfile.mkstemp(prefix="bastille-auth-", suffix=".json")
        with os.fdopen(fd, "w") as f:
            json.dump(self.p, f)
        os.chmod(path, 0o644)

        def done(rc, out):
            os.remove(path)
            self.dirty = rc != 0
            self.status.set_text("Applied." if rc == 0 else "Not applied: " + (out or "cancelled or failed"))
        self._run("save-apply", path, on_done=done)

    def _restore(self):
        def done(rc, out):
            self.status.set_text("Stock rules restored." if rc == 0 else "Failed: " + (out or "cancelled"))
        self._run("disable", on_done=done)


# ── Lyon: backends, USE flags, generations ────────────────────────────────────

LYON = "/usr/local/bin/lyon"
LYON_BACKENDS = [("Binary (fast, Arch-like)", "binary"), ("Source (Gentoo-like)", "source"),
                 ("Coded (declarative, Nix-like)", "coded"), ("Hybrid (binary + flagged source)", "hybrid"),
                 ("Flatpak first", "flatpak")]


def _entry(text="", placeholder="", width=260):
    e = Gtk.Entry(text=text, placeholder_text=placeholder)
    e.set_size_request(width, -1)
    e.set_valign(Gtk.Align.CENTER)
    return e


class LyonPage(Page):
    """The Lyon package layer: pick a backend, set USE flags, see the plan, apply, roll back."""

    def __init__(self):
        super().__init__("Lyon", "Declarative packages with USE flags and rollbackable generations")
        import sys as _sys
        _sys.path.insert(0, "/usr/local/lib")
        from lyon import spec as lspec, engine as lengine, sets as lsets
        self.lspec, self.lengine, self.lsets = lspec, lengine, lsets
        try:
            with open(lspec.SPEC_PATH) as f:
                self.spec = lspec.parse(f.read())
        except (OSError, lspec.SpecError):
            self.spec = lspec.normalize({})
        self.state = lengine.load_state()
        self.dirty = False

        pending = os.path.exists("/var/lib/lyon/first-switch-pending")
        if pending:
            self.section("", Row("info", "am", "Your Lyon setup has not been applied yet",
                                 "The installer wrote your spec. Press Apply to install it now.",
                                 button("Apply now", self._apply, "pri")))
        self.section("Status",
                     Row("info", "bl", f"Generation {self.state['generation']}",
                         f"{len(self.state['packages'])} packages managed by Lyon"),
                     choice(Row("layers", "pu", "Default backend", "How new packages are installed unless one says otherwise"),
                            LYON_BACKENDS, self.spec["lyon"]["backend"], self._backend))

        self.flags = _entry(" ".join(self.spec["use"]["flags"]), "wayland pipewire -x11", 300)
        self.flags.connect("changed", lambda e: self._edit_flags(e.get_text()))
        self.flag_err = label("", "b2-desc", wrap=True)
        self.section("USE flags",
                     Row("sliders", "bl", "Global flags", "Space-separated; a leading - turns a flag off", self.flags),
                     self.flag_err)

        self.pkg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(self.pkg_card)
        self._rebuild_packages()

        self.new_name = _entry("", "package or Flatpak ID", 200)
        self.new_flags = _entry("", "+flag -flag", 160)
        self.new_backend = select([l for l, _v in LYON_BACKENDS], 0)
        self.section("Add a package",
                     Row("plus", "gn", "Package", "Debian name, or a Flatpak application ID for the Flatpak backend",
                         self.new_name, self.new_backend),
                     Row("sliders", "", "Flags for this package", "Overrides the global flags", self.new_flags,
                         button("Add", self._add, "pri")))

        self.sets = lsets.load_db()
        set_rows = [Row("apps", "pu", f"@{n}", f"{s['description']}: {', '.join(s['packages'])}",
                        button("Add", lambda n=n: self._add_set(n))) for n, s in sorted(self.sets.items())]
        if set_rows:
            self.section("Package sets", *set_rows)

        self.out = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.msg = label("", "b2-desc", wrap=True)
        self.section("Apply",
                     Row("check", "gn", "Plan, apply and verify",
                         "Plan shows what would change. Apply makes the system match the spec.",
                         button("Plan", self._plan), button("Apply", self._apply, "pri"), button("Verify", self._verify)))
        self.add(self.msg)
        self.add(self.out)

        gens = lengine.list_generations()
        rows = [Row("clock", "", f"Generation {g['n']}", f"{g['time']} · {g['packages']} packages",
                    button("Roll back to this", lambda n=g["n"]: self._rollback(n))) for g in reversed(gens[-8:])]
        if rows:
            self.section("Generations", *rows)

    # -- editing -------------------------------------------------------------
    def _backend(self, value):
        self.spec["lyon"]["backend"] = value
        self.dirty = True

    def _edit_flags(self, text):
        toks = text.split()
        try:
            self.lspec.normalize({"use": {"flags": toks}})
            self.flag_err.set_text("")
            self.spec["use"]["flags"] = toks
            self.dirty = True
        except self.lspec.SpecError as e:
            self.flag_err.set_text("⚠ " + str(e))

    def _rebuild_packages(self):
        child = self.pkg_card.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.pkg_card.remove(child)
            child = nxt
        rows = []
        for name, p in sorted(self.spec["packages"].items()):
            rows.append(Row("apps", "bl", name, f"{p['backend']}  ·  flags: {' '.join(p['flags']) or 'default'}",
                            button("Remove", lambda n=name: self._remove(n), "dng")))
        self.pkg_card.append(section("Packages in the spec", *rows) if rows else
                             section("Packages in the spec", Row("info", "", "No packages yet", "Add one below")))

    def _add_set(self, name):
        self.spec = self.lsets.add(self.spec, name, self.sets)
        self.dirty = True
        self._rebuild_packages()

    def _remove(self, name):
        self.spec["packages"].pop(name, None)
        self.dirty = True
        self._rebuild_packages()

    def _add(self):
        name = self.new_name.get_text().strip()
        if not name:
            return
        backend = LYON_BACKENDS[self.new_backend.get_selected()][1]
        raw = {"lyon": self.spec["lyon"], "use": self.spec["use"], "services": self.spec["services"],
               "packages": {**self.spec["packages"], name: {"backend": backend, "flags": self.new_flags.get_text().split()}}}
        try:
            self.spec = self.lspec.normalize(raw)
        except self.lspec.SpecError as e:
            self.msg.set_text("⚠ " + str(e))
            return
        self.dirty = True
        self.new_name.set_text("")
        self.new_flags.set_text("")
        self.msg.set_text(f"Added {name}. Press Apply to install it.")
        self._rebuild_packages()

    # -- running lyon ----------------------------------------------------------
    def _save_to_temp(self):
        fd, path = tempfile.mkstemp(prefix="lyon-", suffix=".toml")
        with os.fdopen(fd, "w") as f:
            f.write(self.lspec.dump(self.spec))
        os.chmod(path, 0o644)
        return path

    def _show(self, text):
        child = self.out.get_first_child()
        while child:
            self.out.remove(child)
            child = self.out.get_first_child()
        self.out.append(logview(text, 220))

    def _run(self, args, privileged, title):
        self.msg.set_text(title + "…")

        def work():
            cmd = (["pkexec", LYON] if privileged else [LYON]) + args
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)
            return r.returncode, (r.stdout + r.stderr).strip()

        def done(res):
            rc, text = res if res else (1, "Could not run lyon.")
            self.msg.set_text(("Done." if rc == 0 else "Finished with problems (see below).") if title != "Verifying" else
                              ("In sync." if rc == 0 else "Drift found."))
            self._show(text or "(no output)")
        bg(work, done)

    def _plan(self):
        path = self._save_to_temp()
        self._run(["--spec", path, "plan"], False, "Planning")

    def _apply(self):
        # the privileged helper reads the temp spec, installs it as /etc/lyon/lyon.toml, then switches
        path = self._save_to_temp()
        self._run(["--spec", "/etc/lyon/lyon.toml", "apply-spec", path], True, "Applying")

    def _verify(self):
        self._run(["verify"], False, "Verifying")

    def _rollback(self, n):
        self._run(["rollback", str(n)], True, "Rolling back")
