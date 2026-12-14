#!/usr/bin/env python3
"""Write the Apple-style icon art (appicons.py) into each app's icon.svg in the sibling apps repo.
usage: python3 scripts/gen-app-icons.py [../apps]"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "build/config/includes.chroot/usr/local/lib/bastille-shell"))
import appicons  # noqa: E402

apps = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "..", "apps"))
for kind in appicons.KINDS:
    d = os.path.join(apps, kind)
    if os.path.isdir(d):
        svg = appicons.svg(kind, 512, day=17 if kind == "calendar" else None).replace(
            'width="512" height="512" viewBox', 'viewBox', 1)
        if kind == "calendar":
            svg = svg.replace(">DEC<", ">JUL<")
        open(os.path.join(d, "icon.svg"), "w").write(svg + "\n")
        print("wrote", kind)
