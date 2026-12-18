#!/usr/bin/env python3
"""Generate the built-in Rice Store catalog (usr/share/bastille/rice-store): item files + index.json with sha256s.

Run after editing an item below:  python3 scripts/gen-rice-store.py
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INC = os.path.join(ROOT, "build/config/includes.chroot")
OUT = os.path.join(INC, "usr/share/bastille/rice-store")


def skel(rel):
    with open(os.path.join(INC, "etc/skel", rel)) as f:
        return f.read()


PAPER = """/* Paper — a light menu bar and dock. Restart the shell to apply. */
.bar { background: rgba(244,244,242,0.92); border-bottom: 1px solid rgba(0,0,0,0.10); }
.bar label { color: #1c1c1e; }
.bar .app { color: #000000; }
.barbtn:hover, .barbtn.active { background: rgba(0,0,0,0.08); }
.dock { background: rgba(244,244,242,0.80); border: 1px solid rgba(0,0,0,0.12); }
.dockbtn:hover { background: rgba(0,0,0,0.08); }
.dot { background: #1c1c1e; }
"""
GLASS = """/* Glass — a translucent, floating dock and slim bar. Restart the shell to apply. */
.bar { background: rgba(11,11,11,0.55); border-bottom: none; min-height: 26px; }
.dock { background: rgba(21,21,21,0.45); border: 1px solid rgba(255,255,255,0.20); border-radius: 26px; padding: 8px 14px; }
.dockbtn { border-radius: 18px; }
.dockbtn:hover { background: rgba(255,255,255,0.12); }
"""
FOOT_SOLAR = """# Solarized Dark for foot
[main]
font=monospace:size=11
pad=10x8

[colors]
background=002b36
foreground=839496
regular0=073642
regular1=dc322f
regular2=859900
regular3=b58900
regular4=268bd2
regular5=d33682
regular6=2aa198
regular7=eee8d5
bright0=002b36
bright1=cb4b16
bright2=586e75
bright3=657b83
bright4=839496
bright5=6c71c4
bright6=93a1a1
bright7=fdf6e3
"""
KITTY_NORD = """# Nord for kitty
font_size 11.0
window_padding_width 8
background #2e3440
foreground #d8dee9
selection_background #4c566a
color0 #3b4252
color1 #bf616a
color2 #a3be8c
color3 #ebcb8b
color4 #81a1c1
color5 #b48ead
color6 #88c0d0
color7 #e5e9f0
"""
sway = skel(".config/sway/config")
QUIET = (sway.replace("gaps inner 8", "gaps inner 0").replace("gaps outer 6", "gaps outer 0")
         .replace("default_border pixel 1", "default_border pixel 2")
         .replace("# Bastille OS — Sway config", "# Bastille OS — Sway config (Quiet: no gaps, thicker borders)"))

ITEMS = [
    {"id": "paper-shell", "name": "Paper", "kind": "shell", "author": "Bastille",
     "description": "A light menu bar and dock for the Bastille shell.",
     "files": {".config/bastille/user.css": PAPER}},
    {"id": "glass-shell", "name": "Glass", "kind": "shell", "author": "Bastille",
     "description": "A translucent floating dock and a slim bar.",
     "files": {".config/bastille/user.css": GLASS}},
    {"id": "foot-solarized", "name": "foot · Solarized Dark", "kind": "terminal", "author": "Bastille", "terminal": "foot",
     "description": "Solarized Dark colours for the foot terminal.",
     "files": {".config/foot/foot.ini": FOOT_SOLAR}},
    {"id": "kitty-nord", "name": "Kitty · Nord", "kind": "terminal", "author": "Bastille", "terminal": "kitty",
     "description": "Nord colours for Kitty.",
     "files": {".config/kitty/kitty.conf": KITTY_NORD}},
    {"id": "sway-quiet", "name": "Sway · Quiet", "kind": "rice", "author": "Bastille", "window_manager": "sway",
     "description": "Bastille's Sway setup with no gaps and thicker borders.",
     "files": {".config/sway/config": QUIET}},
    {"id": "labwc-default", "name": "labwc · Default", "kind": "rice", "author": "Bastille", "window_manager": "labwc",
     "description": "Bastille's labwc setup: a stacking Wayland compositor with the same keys as Sway.",
     "files": {".config/labwc/rc.xml": skel(".config/labwc/rc.xml")}},
    {"id": "openbox-default", "name": "Openbox · Default", "kind": "rice", "author": "Bastille", "window_manager": "openbox",
     "description": "Bastille's Openbox setup: a classic lightweight X11 window manager.",
     "files": {".config/openbox/rc.xml": skel(".config/openbox/rc.xml")}},
]

index = {"version": 1, "items": []}
for item in ITEMS:
    entry = {k: v for k, v in item.items() if k != "files"}
    entry["files"] = {}
    for rel, text in item["files"].items():
        path = os.path.join(OUT, "items", item["id"], rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        entry["files"][rel] = hashlib.sha256(text.encode()).hexdigest()
    index["items"].append(entry)
with open(os.path.join(OUT, "index.json"), "w") as f:
    json.dump(index, f, indent=2)
    f.write("\n")
print(f"wrote {len(ITEMS)} items to {os.path.relpath(OUT, ROOT)}")
