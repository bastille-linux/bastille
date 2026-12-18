#!/usr/bin/env bash
# Rice Store tests: catalog validation, checksum enforcement, path whitelist, install layout. Offline.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INC="$ROOT/build/config/includes.chroot/usr"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 -I -B - "$INC" "$TMP" <<'PY'
import hashlib, json, os, sys
inc, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, inc + "/local/lib/bastille-shell")
import rice_store as rs

ALLOWED = {".config/bastille/user.css", ".config/foot/foot.ini", ".config/kitty/kitty.conf",
           ".config/sway/config", ".config/labwc/rc.xml", ".config/openbox/rc.xml"}
builtin = inc + "/share/bastille/rice-store"
items = rs.catalog(ALLOWED, builtin_dir=builtin, remote=False)
assert len(items) == 7, [i["id"] for i in items]
assert {i["kind"] for i in items} == {"shell", "terminal", "rice"}

# every shipped file matches its checksum, and installs as a rice
for it in items:
    files = rs.fetch_files(it, builtin_dir=builtin)
    assert set(files) == set(it["files"])
root = tmp + "/rices"
it = next(i for i in items if i["id"] == "paper-shell")
rid = rs.install(it, root, rs.fetch_files(it, builtin_dir=builtin), set())
assert rid == "paper"
m = json.load(open(root + "/paper/manifest.json"))
assert m["schema"] == 1 and m["source"]["store_id"] == "paper-shell"
assert os.path.isfile(root + "/paper/home/.config/bastille/user.css")
assert rs.install(it, root, rs.fetch_files(it, builtin_dir=builtin), {"paper"}) == "paper-2"      # no clobbering

# tampered file is refused and nothing is installed
tampered = tmp + "/tampered"
import shutil
shutil.copytree(builtin, tampered)
with open(tampered + "/items/paper-shell/.config/bastille/user.css", "a") as f:
    f.write("/* evil */")
try:
    rs.fetch_files(dict(it, origin="builtin"), builtin_dir=tampered)
    raise AssertionError("tampered file accepted")
except rs.StoreError as e:
    assert "checksum" in str(e)

# validation: unsafe paths, non-whitelisted paths, bad kinds, bad digests
good = {"id": "x", "kind": "shell", "files": {".config/bastille/user.css": "a" * 64}}
rs.validate_item(good, ALLOWED)
for rel in ("../../.ssh/authorized_keys", "/etc/passwd", ".bashrc", ".config/autostart/evil.desktop", ".config/../x"):
    try:
        rs.validate_item(dict(good, files={rel: "a" * 64}), ALLOWED); raise AssertionError("accepted " + rel)
    except rs.StoreError:
        pass
for bad in (dict(good, kind="script"), dict(good, files={".config/bastille/user.css": "zz"}), dict(good, id="../x"), dict(good, files={})):
    try:
        rs.validate_item(bad, ALLOWED); raise AssertionError("accepted " + str(bad))
    except rs.StoreError:
        pass

# a local mirror acts as the online catalog; online entries override built-in ones; bad ones are skipped
mirror = tmp + "/mirror"
os.makedirs(mirror + "/items/neon/.config/bastille")
css = b".bar { background: #000; }"
open(mirror + "/items/neon/.config/bastille/user.css", "wb").write(css)
json.dump({"items": [
    {"id": "neon", "name": "Neon", "kind": "shell", "files": {".config/bastille/user.css": hashlib.sha256(css).hexdigest()}},
    {"id": "evil", "name": "Evil", "kind": "shell", "files": {".bashrc": "a" * 64}},
]}, open(mirror + "/index.json", "w"))
merged = rs.catalog(ALLOWED, builtin_dir=builtin, remote=True, base=mirror)
ids = {i["id"] for i in merged}
assert "neon" in ids and "evil" not in ids and "paper-shell" in ids
neon = next(i for i in merged if i["id"] == "neon")
assert neon["origin"] == "online" and rs.fetch_files(neon, builtin_dir=builtin, base=mirror)
# an http:// base is refused
try:
    rs._get("index.json", "http://example.com"); raise AssertionError("http accepted")
except rs.StoreError:
    pass
# mirror path escape is refused
try:
    rs._get("../../etc/passwd", mirror); raise AssertionError("escape accepted")
except rs.StoreError:
    pass
print("rice store ok")
PY
echo "Rice Store checks passed."
