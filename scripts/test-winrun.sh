#!/usr/bin/env bash
# Windows-program support and What's New: runtime choice, command building, per-app flags, launcher entries,
# PE header sniffing, checksum-verified runtime download rules, release notes, greeter without a language menu.
# Offline and display-free, so it runs anywhere and in CI.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INC="$ROOT/build/config/includes.chroot"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 -I -B - "$INC" "$TMP" <<'PY'
import json, os, struct, sys
inc, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, inc + "/usr/local/lib/bastille-shell")
os.environ["HOME"] = tmp
import winapps as wa

# names
assert wa.slug("My Game 2!.exe") == "my-game-2-exe"
assert wa.NAME_RE.match(wa.slug("日本語")) and wa.slug("日本語").startswith("app-")
assert wa.is_windows_program("/x/Setup.EXE") and not wa.is_windows_program("/x/a.txt")
assert wa.is_windows_path("C:\\Program Files\\a.exe") and not wa.is_windows_path("/home/u/a.exe")

# PE sniffing and what can run where
def pe(path, machine):
    with open(path, "wb") as f:
        f.write(b"MZ" + b"\0" * 58 + struct.pack("<I", 64) + b"PE\0\0" + struct.pack("<H", machine))
pe(tmp + "/a64.exe", 0x8664); pe(tmp + "/a86.exe", 0x14C); pe(tmp + "/aarm.exe", 0xAA64)
open(tmp + "/junk.exe", "wb").write(b"hello")
assert [wa.pe_machine(tmp + f"/{n}.exe") for n in ("a64", "a86", "aarm", "junk")] == ["x64", "x86", "arm64", None]
assert wa.can_run("x64", host="x64") and wa.can_run("x86", host="x64") and not wa.can_run("x64", host="arm64")
assert wa.can_run("x64", host="arm64", emulator=True) and wa.can_run(None, host="arm64")

# runtime preference: umu > downloaded Proton > wine > nothing
rt = tmp + "/rt"
assert wa.detect_runtime(rt, which=lambda n: None) is None
assert wa.detect_runtime(rt, which=lambda n: "/usr/bin/wine" if n == "wine" else None)["kind"] == "wine"
os.makedirs(rt + "/GE-Proton9-1"); open(rt + "/GE-Proton9-1/proton", "w").close()
os.makedirs(rt + "/GE-Proton10-2"); open(rt + "/GE-Proton10-2/proton", "w").close()
r = wa.detect_runtime(rt, which=lambda n: "/usr/bin/wine" if n == "wine" else None)
assert r["kind"] == "proton" and r["dir"].endswith("GE-Proton10-2"), r       # 10 is newer than 9
r = wa.detect_runtime(rt, which=lambda n: "/usr/bin/umu-run" if n == "umu-run" else "/usr/bin/wine")
assert r["kind"] == "umu" and r["proton"]

# commands
flags = wa.default_flags()
argv, env = wa.build_command("/home/u/Downloads/Setup.exe", [], "setup", flags, {"kind": "wine", "bin": "/usr/bin/wine"},
                             installing=True, home="/home/u", have_bwrap=True)
assert argv[0] == "bwrap" and "--tmpfs" in argv and "/home/u" in argv and "--unshare-net" not in argv, argv  # home hidden
assert "/home/u/Downloads" in argv and argv[-2:] == ["/usr/bin/wine", "/home/u/Downloads/Setup.exe"], argv
assert "WINEDLLOVERRIDES" not in env and env["WINEPREFIX"].endswith("/prefixes/setup")
argv, env = wa.build_command("/x/app.exe", ["-a"], "app", {**flags, "home": True, "network": False, "dxvk": False, "hud": True},
                             {"kind": "proton", "dir": "/rt/GE-Proton9"}, installing=False, home="/home/u", have_bwrap=True)
assert "--unshare-net" in argv and "--tmpfs" not in argv
assert argv[argv.index("--") + 1:] == ["python3", "/rt/GE-Proton9/proton", "run", "/x/app.exe", "-a"], argv
assert env["PROTON_USE_WINED3D"] == "1" and env["DXVK_HUD"] == "fps" and env["WINEDLLOVERRIDES"] == "winemenubuilder.exe=d"
assert env["STEAM_COMPAT_DATA_PATH"] == env["WINEPREFIX"]
argv, env = wa.build_command("/x/a.msi", [], "a", flags, {"kind": "umu", "bin": "/usr/bin/umu-run", "proton": "/p"},
                             have_bwrap=False)
assert argv == ["/usr/bin/umu-run", "msiexec", "/i", "/x/a.msi"] and env["PROTONPATH"] == "/p" and env["GAMEID"] == "umu-default"
assert wa.target_argv("/x/r.bat") == ["cmd", "/c", "/x/r.bat"]
assert wa.target_argv("C:\\ProgramData\\Menu\\App.lnk")[:2] == ["start", "/b"]
try:
    wa.build_command("/x/a.exe", [], "a", flags, None); raise SystemExit("no runtime must fail")
except RuntimeError:
    pass
for bad in ("../x", "A B", ""):
    try:
        wa.prefix_dir(bad); raise SystemExit("bad name accepted: %r" % bad)
    except ValueError:
        pass

# remembered flags
cfg = tmp + "/windows.json"
assert wa.flags_for("setup", cfg) == flags
wa.remember("setup", {**flags, "network": False}, source="/x", path=cfg)
assert wa.flags_for("setup", cfg)["network"] is False and wa.flags_for("other", cfg)["network"] is True

# Wine shortcuts become launcher entries; foreign prefixes and unknown shapes are left alone
pre = tmp + "/prefixes"; apps = tmp + "/apps"; wine = apps + "/wine/Programs"
os.makedirs(wine); os.makedirs(pre + "/game")
open(wine + "/Game.desktop", "w").write(
    '[Desktop Entry]\nType=Application\nName=Cool Game\nExec=env WINEPREFIX="%s/game" wine C:\\\\\\\\ProgramData\\\\\\\\Menu\\\\\\\\Cool\\\\ Game.lnk\nIcon=abc_0\n' % pre)
open(wine + "/Other.desktop", "w").write("[Desktop Entry]\nName=Elsewhere\nExec=env WINEPREFIX=\"/elsewhere/p\" wine C:\\\\a.lnk\n")
open(wine + "/Odd.desktop", "w").write("[Desktop Entry]\nName=Odd\nExec=env WINEPREFIX=\"%s/game\" wine start /ProgIDOpen x\n" % pre)
open(apps + "/wine-extension-txt.desktop", "w").write("x")
out = wa.sync_launchers(wine_dir=apps + "/wine", apps_dir=apps, prefixes=pre)
assert len(out) == 1 and os.path.basename(out[0]) == "bastille-win-game-cool-game.desktop", out
txt = open(out[0]).read()
assert "Exec=bastille-winrun --prefix game -- 'C:\\ProgramData\\Menu\\Cool Game.lnk'" in txt and "Icon=abc_0" in txt, txt
assert os.path.exists(wine + "/Other.desktop") and not os.path.exists(wine + "/Game.desktop")
assert not os.path.exists(apps + "/wine-extension-txt.desktop")
wa.remove_prefix("game", base=pre, apps_dir=apps, path=cfg)
assert not os.path.exists(pre + "/game") and not os.path.exists(out[0])

# runtime download: only https from GitHub hosts; needs both tarball and checksum
for bad in ("http://github.com/x", "https://evil.example/x", "file:///etc/passwd"):
    try:
        wa._check_url(bad); raise SystemExit("allowed " + bad)
    except RuntimeError:
        pass
wa._check_url("https://github.com/GloriousEggroll/proton-ge-custom/releases/download/a/b.tar.gz")
t, s = wa.pick_assets({"assets": [{"name": "GE.tar.gz"}, {"name": "GE.sha512sum"}, {"name": "x.zip"}]})
assert t["name"] == "GE.tar.gz" and s["name"] == "GE.sha512sum"
try:
    wa.pick_assets({"assets": [{"name": "GE.tar.gz"}]}); raise SystemExit("missing checksum accepted")
except RuntimeError:
    pass

# release notes and the new apps/icons
rel = json.load(open(inc + "/usr/share/bastille/whatsnew/releases.json"))
assert rel[0]["version"] == open(inc + "/../../../VERSION").read().strip(), "newest notes must match VERSION"
sys.path.insert(0, inc + "/usr/local/lib/bastille-shell")
tiles = open(inc + "/usr/local/lib/bastille-shell/icons.py").read()
for r in rel:
    for it in r["items"]:
        assert f'"{it["icon"]}"' in tiles, "no tile for " + it["icon"]
for f in ("bastille-winrun.desktop", "bastille-windows.desktop", "bastille-whatsnew.desktop"):
    assert os.path.exists(inc + "/usr/share/applications/" + f), f
mime = open(inc + "/usr/share/applications/bastille-winrun.desktop").read()
assert "application/vnd.microsoft.portable-executable" in mime and "application/x-msi" in mime
assert "bastille-winrun.desktop" in open(inc + "/etc/xdg/mimeapps.list").read()
assert ":MZ::/usr/local/bin/bastille-winrun:" in open(inc + "/etc/binfmt.d/bastille-windows.conf").read()

# greeter: no language menu any more, still valid Python
g = open(inc + "/usr/local/bin/bastille-greeter").read()
compile(g, "bastille-greeter", "exec")
assert "lang_drop" not in g and "on_lang" not in g and "lang_choice" not in g and "LANGUAGES" not in g
print("winrun ok")
PY
for f in bastille-winrun bastille-whatsnew; do python3 -c "import ast,sys; ast.parse(open('$INC/usr/local/bin/$f').read())"; done
# the CLI end to end, on a fake Windows program
HOME="$TMP" python3 -I -B "$INC/usr/local/bin/bastille-winrun" --list >/dev/null
printf 'MZ' > "$TMP/hello.exe"
out=$(HOME="$TMP" PATH="$TMP/bin:$PATH" python3 -I -B "$INC/usr/local/bin/bastille-winrun" --dry-run "$TMP/hello.exe" 2>&1 || true)
case "$out" in *"no Windows compatibility layer"*|*'"prefix": "hello"'*) echo "cli ok" ;; *) echo "unexpected: $out"; exit 1 ;; esac
echo "test-winrun: ok"
