#!/usr/bin/env bash
# Store install flags: generic set, Lyon database overrides, flatpak override arguments, remembered choices.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INC="$ROOT/build/config/includes.chroot/usr"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 -I -B - "$INC" "$TMP" <<'PY'
import sys
inc, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, inc + "/local/lib/bastille-shell")
sys.path.insert(0, inc + "/local/lib")
import appflags as af
from lyon import flags as lf
lf.FLAG_DIR = inc + "/share/lyon/flags"
_orig = lf.load_db
lf.load_db = lambda d=None: _orig(inc + "/share/lyon/flags")

# generic app: six flags, sensible defaults
g = af.flags_for("org.example.Unknown")
assert [f["id"] for f in g] == af.ORDER
d = af.defaults("org.example.Unknown")
assert d["network"] and d["wayland"] and d["audio"] and d["gpu"] and not d["home"] and not d["devices"]
args = af.overrides("org.example.Unknown", d)
assert "--share=network" in args and "--nofilesystem=home" in args and "--nodevice=all" in args
assert "--filesystem=home" not in args
args2 = af.overrides("org.example.Unknown", {**d, "home": True, "network": False})
assert "--filesystem=home" in args2 and "--unshare=network" in args2 and "--share=network" not in args2

# an app in Lyon's database uses its own flag list
fx = af.flags_for("org.mozilla.firefox")
assert {f["id"] for f in fx} == {"network", "wayland", "home", "audio"}, [f["id"] for f in fx]

# remembered choices
p = tmp + "/flags.json"
assert af.remembered("org.example.Unknown", p) == d
af.save("org.example.Unknown", {"home": True}, p)
r = af.remembered("org.example.Unknown", p)
assert r["home"] is True and r["network"] is True
for bad in ("../x", "not an id", "a.b"):
    try:
        af.save(bad, {}, p); raise AssertionError("accepted " + bad)
    except ValueError:
        pass
# unknown flag names in saved data are ignored
import json
json.dump({"org.example.Unknown": {"evil": True, "home": False}}, open(p, "w"))
assert "evil" not in af.remembered("org.example.Unknown", p)
print("appflags ok")
PY
echo "App flag checks passed."
