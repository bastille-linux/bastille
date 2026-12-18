"""Install flags for Store apps — Gentoo-style USE flags, applied as Flatpak sandbox permissions.

Each flag is a named switch with a description and a default. Apps with an entry in Lyon's flag database use
that; every other app gets the generic set below. Chosen flags become `flatpak override --user` arguments and
are remembered in ~/.config/bastille/app-flags.json so they can be shown and changed later.
"""
import json
import os
import re

STATE = os.path.expanduser("~/.config/bastille/app-flags.json")
APP_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*(\.[A-Za-z0-9_\-]+){2,}$")

# flag: (description, default, args when on, args when off)
GENERIC = {
    "network": ("Network access", True, ["--share=network"], ["--unshare=network"]),
    "wayland": ("Native Wayland display (X11 only as a fallback)", True,
                ["--socket=wayland"], ["--nosocket=wayland", "--socket=fallback-x11"]),
    "audio": ("Sound output and microphone", True, ["--socket=pulseaudio"], ["--nosocket=pulseaudio"]),
    "gpu": ("Hardware graphics acceleration", True, ["--device=dri"], ["--nodevice=dri"]),
    "home": ("Read and write your whole home folder", False, ["--filesystem=home"], ["--nofilesystem=home"]),
    "devices": ("Cameras and other hardware devices", False, ["--device=all"], ["--nodevice=all"]),
}
ORDER = ["network", "wayland", "audio", "gpu", "home", "devices"]


def _lyon_entry(app_id):
    try:
        import sys
        for p in ("/usr/local/lib",):
            if p not in sys.path:
                sys.path.insert(0, p)
        from lyon import flags as lf
        return lf.load_db().get(app_id)
    except Exception:  # noqa: BLE001
        return None


def flags_for(app_id):
    """Ordered list of {id, desc, default, on, off} for an app."""
    entry = _lyon_entry(app_id)
    out = []
    if entry:
        for fid, info in entry["flags"].items():
            if info.get("flatpak") or info.get("flatpak_off"):
                out.append({"id": fid, "desc": info.get("desc", fid), "default": bool(info.get("default", False)),
                            "on": list(info.get("flatpak", [])), "off": list(info.get("flatpak_off", []))})
        if out:
            return out
    for fid in ORDER:
        desc, default, on, off = GENERIC[fid]
        out.append({"id": fid, "desc": desc, "default": default, "on": list(on), "off": list(off)})
    return out


def defaults(app_id):
    return {f["id"]: f["default"] for f in flags_for(app_id)}


def overrides(app_id, chosen):
    """`flatpak override --user` arguments (without the app id) for the chosen {flag: bool}."""
    args = []
    for f in flags_for(app_id):
        on = chosen.get(f["id"], f["default"])
        args.extend(f["on"] if on else f["off"])
    return list(dict.fromkeys(args))


def load(path=STATE):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(app_id, chosen, path=STATE):
    if not APP_RE.match(app_id):
        raise ValueError("bad application id")
    data = load(path)
    data[app_id] = {k: bool(v) for k, v in chosen.items()}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def remembered(app_id, path=STATE):
    got = load(path).get(app_id)
    base = defaults(app_id)
    if isinstance(got, dict):
        base.update({k: bool(v) for k, v in got.items() if k in base})
    return base
