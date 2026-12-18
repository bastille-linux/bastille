#!/usr/bin/env bash
# Window-manager registry checks: every supported WM has a config, a package, a quit command and
# valid session wiring. Static (no display needed), so it runs anywhere and in CI.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INC="$ROOT/build/config/includes.chroot"
PKGS="$ROOT/build/config/package-lists/bastille-base.list.chroot"

python3 -I - "$INC" "$PKGS" <<'PY'
import json, os, re, subprocess, sys, configparser
import xml.etree.ElementTree as ET
inc, pkgs = sys.argv[1], sys.argv[2]
reg = {k: v for k, v in json.load(open(f"{inc}/usr/share/bastille/wm/registry.json")).items() if not k.startswith("_")}
assert len(reg) >= 13, f"expected at least 13 window managers, found {len(reg)}"
listed = {l.split("/")[0].strip() for l in open(pkgs) if l.strip() and not l.startswith("#")}
# package that provides each binary when the names differ
PKG = {"Hyprland": "hyprland", "wmaker": "wmaker", "i3": "i3-wm", "spectrwm": "spectrwm"}
bad = []
for wm, e in reg.items():
    for key in ("label", "type", "binary", "config", "quit"):
        if key not in e:
            bad.append(f"{wm}: missing {key}")
    if e.get("type") not in ("wayland", "x11"):
        bad.append(f"{wm}: bad type")
    pkg = PKG.get(e["binary"], e["binary"])
    if pkg not in listed:
        bad.append(f"{wm}: package '{pkg}' not in package list")
    if not e.get("builtin") and "exec" not in e:
        bad.append(f"{wm}: no exec")
    skel = f"{inc}/etc/skel/{e['config']}"
    if wm != "windowmaker" and not os.path.isfile(skel):
        bad.append(f"{wm}: no default config at /etc/skel/{e['config']}")
        continue
    if not os.path.isfile(skel):
        continue
    text = open(skel).read()
    chk = e.get("check")
    try:
        if chk == "xml":
            ET.fromstring(text)
        elif chk == "ini":
            configparser.ConfigParser().read_string(text)
        elif chk == "sh":
            r = subprocess.run(["sh", "-n"], input=text, text=True, capture_output=True)
            assert r.returncode == 0, r.stderr
    except Exception as ex:  # noqa: BLE001
        bad.append(f"{wm}: config does not parse: {ex}")
    # every default config must give the core bindings
    companion = {"bspwm": ".config/sxhkd/sxhkdrc", "icewm": ".icewm/keys", "fluxbox": ".fluxbox/keys"}.get(wm)
    if companion:
        cpath = f"{inc}/etc/skel/{companion}"
        if not os.path.isfile(cpath):
            bad.append(f"{wm}: missing keybinding file {companion}")
            continue
        text += open(cpath).read()
    if wm not in ("windowmaker", "awesome") and "bastille-open-terminal" not in text:
        bad.append(f"{wm}: default config has no terminal binding")
if bad:
    print("\n".join(bad)); sys.exit(1)
print(f"registry ok: {len(reg)} window managers")
PY

for f in usr/local/bin/bastille-session usr/local/bin/bastille-x11-session usr/local/bin/bastille-launch-services \
         usr/local/bin/bastille-wayland-start; do
    sh -n "$INC/$f" || { echo "syntax error in $f"; exit 1; }
done
# the generic branch must exist in both session scripts and honour the registry
grep -q 'registry.json' "$INC/usr/local/bin/bastille-session"
grep -q 'registry.json' "$INC/usr/local/bin/bastille-x11-session"
grep -q 'swaybg' "$INC/usr/local/bin/bastille-launch-services"
python3 -I -m py_compile "$INC/usr/local/lib/bastille-shell/system.py" "$INC/usr/local/lib/bastille-shell/bset_extra.py"
echo "Window manager checks passed."
