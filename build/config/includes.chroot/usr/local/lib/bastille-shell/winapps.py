"""Windows apps on Bastille: .exe files that behave like native programs.

Bastille runs them through Proton (via umu-run or a Proton-GE download) or plain Wine underneath, but the person only
sees a normal app: double-click an .exe in Files, it opens; installed programs get launcher entries and icons; each
program lives in its own prefix (its own fake C: drive), so one app cannot read another's data.

This module is pure logic (paths, flags, command building, desktop entries) so it can be tested without Wine.
The window and the runner live in /usr/local/bin/bastille-winrun.
"""
import glob
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import tarfile
import tempfile
import urllib.request

ROOT = os.path.expanduser("~/.local/share/bastille/windows")
PREFIXES = os.path.join(ROOT, "prefixes")
RUNTIMES = os.path.join(ROOT, "runtimes")
CONFIG = os.path.expanduser("~/.config/bastille/windows.json")
APPS_DIR = os.path.expanduser("~/.local/share/applications")
WINE_MENU_DIR = os.path.join(APPS_DIR, "wine")

EXTENSIONS = (".exe", ".msi", ".bat", ".cmd", ".lnk", ".com")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,47}$")
PROTON_API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases/latest"
DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
                  "api.github.com")

# flag: description, default, env when on, env when off, sandbox (needs bubblewrap)
FLAGS = {
    "dxvk": ("Faster Direct3D 9-11 graphics through Vulkan", True, {}, {"PROTON_USE_WINED3D": "1"}, False),
    "vkd3d": ("Direct3D 12 graphics through Vulkan", True, {}, {"PROTON_NO_D3D12": "1"}, False),
    "esync": ("Faster multithreading (esync and fsync)", True, {"WINEESYNC": "1"},
              {"WINEESYNC": "0", "WINEFSYNC": "0", "PROTON_NO_ESYNC": "1", "PROTON_NO_FSYNC": "1"}, False),
    "hud": ("Show a frame-rate overlay", False, {"DXVK_HUD": "fps"}, {}, False),
    "network": ("Network access", True, {}, {}, True),
    "home": ("Let the app see your home folder", False, {}, {}, True),
}
ORDER = ["dxvk", "vkd3d", "esync", "hud", "network", "home"]
SANDBOX_FLAGS = [f for f in ORDER if FLAGS[f][4]]


# ── names and files ──────────────────────────────────────────────────────────

def slug(text):
    """A safe prefix name from any text."""
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:48].strip("-")
    return s if NAME_RE.match(s or "") else "app-" + hashlib.sha1(str(text).encode()).hexdigest()[:8]


def is_windows_program(path):
    return str(path).lower().endswith(EXTENSIONS)


def is_windows_path(text):
    return bool(re.match(r"^[A-Za-z]:[\\/]", text)) or "\\" in text


def pe_machine(path):
    """'x86', 'x64', 'arm64' or None (not a PE file) from the PE header."""
    try:
        with open(path, "rb") as f:
            head = f.read(64)
            if head[:2] != b"MZ" or len(head) < 64:
                return None
            f.seek(int.from_bytes(head[60:64], "little"))
            sig = f.read(6)
    except OSError:
        return None
    if sig[:4] != b"PE\0\0":
        return None
    return {0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(int.from_bytes(sig[4:6], "little"))


def host_arch():
    m = platform.machine().lower()
    return "arm64" if m in ("aarch64", "arm64") else ("x64" if m in ("x86_64", "amd64") else m)


def can_run(arch, host=None, emulator=False):
    """Can a program of this PE architecture run here? Unknown architectures are given the benefit of the doubt."""
    host = host or host_arch()
    if arch is None or host == arch or emulator:
        return True
    return host == "x64" and arch == "x86"


# ── config: per-prefix flags and bookkeeping ─────────────────────────────────

def load(path=CONFIG):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data.setdefault("prefixes", {})
    return data


def save(data, path=CONFIG):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def default_flags():
    return {f: FLAGS[f][1] for f in ORDER}


def flags_for(name, path=CONFIG):
    chosen = default_flags()
    stored = load(path)["prefixes"].get(name, {}).get("flags", {})
    chosen.update({k: bool(v) for k, v in stored.items() if k in FLAGS})
    return chosen


def remember(name, chosen, source=None, path=CONFIG):
    if not NAME_RE.match(name):
        raise ValueError("bad prefix name")
    data = load(path)
    entry = data["prefixes"].setdefault(name, {})
    entry["flags"] = {k: bool(chosen.get(k, FLAGS[k][1])) for k in ORDER}
    if source:
        entry["source"] = source
    save(data, path)


def prefix_dir(name, base=PREFIXES):
    if not NAME_RE.match(name):
        raise ValueError("bad prefix name")
    return os.path.join(base, name)


def list_prefixes(base=PREFIXES):
    try:
        return sorted(n for n in os.listdir(base) if NAME_RE.match(n) and os.path.isdir(os.path.join(base, n)))
    except OSError:
        return []


def remove_prefix(name, base=PREFIXES, apps_dir=APPS_DIR, path=CONFIG):
    """Delete a prefix, its launcher entries and its remembered flags."""
    target = prefix_dir(name, base)
    if os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)
    for f in glob.glob(os.path.join(apps_dir, f"bastille-win-{name}-*.desktop")):
        try:
            os.unlink(f)
        except OSError:
            pass
    data = load(path)
    if data["prefixes"].pop(name, None) is not None:
        save(data, path)


# ── runtime: Proton (umu / Proton-GE) first, Wine as the fallback ────────────

def installed_proton(runtimes=RUNTIMES):
    """Newest Proton-GE directory we downloaded, or None."""
    dirs = [d for d in glob.glob(os.path.join(runtimes, "GE-Proton*")) if os.path.isfile(os.path.join(d, "proton"))]
    def key(d):
        return [int(x) if x.isdigit() else 0 for x in re.findall(r"\d+", os.path.basename(d))]
    return max(dirs, key=key) if dirs else None


def detect_runtime(runtimes=RUNTIMES, which=shutil.which):
    """{'kind': 'umu'|'proton'|'wine', ...} or None when nothing can run Windows programs."""
    proton = installed_proton(runtimes)
    umu = which("umu-run")
    if umu:
        return {"kind": "umu", "bin": umu, "proton": proton}
    if proton:
        return {"kind": "proton", "dir": proton}
    wine = which("wine") or which("wine64")
    if wine:
        return {"kind": "wine", "bin": wine}
    return None


def target_argv(target, args=()):
    """The program part of the command: what to hand to wine/proton for this file."""
    low = target.lower()
    if low.endswith(".msi"):
        return ["msiexec", "/i", target, *args]
    if low.endswith((".bat", ".cmd")):
        return ["cmd", "/c", target, *args]
    if low.endswith(".lnk") or (is_windows_path(target) and not low.endswith((".exe", ".com"))):
        return ["start", "/b" if is_windows_path(target) else "/unix", target, *args]
    return [target, *args]


def build_command(target, args, name, flags, runtime, installing=False, home=None, have_bwrap=False):
    """(argv, env) to run a program. Pure: nothing is started or created."""
    if runtime is None:
        raise RuntimeError("no Windows runtime installed")
    home = home or os.path.expanduser("~")
    pfx = prefix_dir(name)
    env = {"WINEDEBUG": "-all", "WINEPREFIX": pfx}
    # shortcuts and file associations are only wanted while installing; later runs must not recreate them
    if not installing:
        env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
    for fid in ORDER:
        _d, default, on, off, _sb = FLAGS[fid]
        env.update(on if flags.get(fid, default) else off)
    prog = target_argv(target, args)
    kind = runtime["kind"]
    if kind == "umu":
        env.update({"GAMEID": "umu-default", "STORE": "none"})
        if runtime.get("proton"):
            env["PROTONPATH"] = runtime["proton"]
        argv = [runtime["bin"], *prog]
    elif kind == "proton":
        env.update({"STEAM_COMPAT_DATA_PATH": pfx, "STEAM_COMPAT_CLIENT_INSTALL_PATH": runtime["dir"]})
        argv = ["python3", os.path.join(runtime["dir"], "proton"), "run", *prog]
    else:
        argv = [runtime["bin"], *prog]
    # sandbox flags (bubblewrap): no network, and no view of the home folder
    want_net = flags.get("network", True)
    want_home = flags.get("home", False)
    if have_bwrap and (not want_net or not want_home):
        sb = ["bwrap", "--bind", "/", "/", "--dev-bind", "/dev", "/dev", "--proc", "/proc", "--die-with-parent"]
        if not want_net:
            sb.append("--unshare-net")
        if not want_home:
            sb += ["--tmpfs", home, "--bind", ROOT, ROOT]
            xa = os.environ.get("XAUTHORITY")
            if xa and xa.startswith(home):
                sb += ["--ro-bind", xa, xa]
            if not is_windows_path(target):
                folder = os.path.dirname(os.path.abspath(target))
                if folder.startswith(home + os.sep):
                    sb += ["--ro-bind", folder, folder]
        argv = sb + ["--", *argv]
    return argv, env


# ── launcher entries for installed programs ──────────────────────────────────

def _desktop_fields(text):
    out = {}
    in_entry = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"
        elif in_entry and "=" in line:
            k, v = line.split("=", 1)
            out.setdefault(k, v)
    return out


def parse_wine_exec(exec_line):
    """(wineprefix, windows target) from a Wine-written Exec= line, or None when it is a shape we don't know."""
    # a .desktop value escapes backslashes ("\\\\" is "\\"), then Exec= quoting rules apply on top
    try:
        parts = shlex.split(exec_line.replace("\\\\", "\\"))
    except ValueError:
        return None
    prefix = None
    rest = []
    for p in parts:
        if p.startswith("WINEPREFIX="):
            prefix = p.split("=", 1)[1]
        else:
            rest.append(p)
    if rest and rest[0] == "env":
        rest = rest[1:]
    if not prefix or len(rest) < 2 or os.path.basename(rest[0]) not in ("wine", "wine64"):
        return None
    if "/ProgIDOpen" in rest:
        return None                                     # a file-type opener, not a program
    tail = [r for r in rest[1:] if not r.startswith("/")] or rest[1:]
    if not tail:
        return None
    return prefix, tail[-1]


def entry_text(name, display, target, icon, comment=""):
    cmd = "bastille-winrun --prefix %s -- %s" % (name, shlex.quote(target))
    lines = ["[Desktop Entry]", "Type=Application", "Name=" + display, "Exec=" + cmd, "Terminal=false",
             "Categories=Wine;Application;", "X-Bastille-Windows=" + name]
    if comment:
        lines.append("Comment=" + comment)
    if icon:
        lines.append("Icon=" + icon)
    return "\n".join(lines) + "\n"


def sync_launchers(wine_dir=WINE_MENU_DIR, apps_dir=APPS_DIR, prefixes=PREFIXES):
    """Turn the shortcuts Wine wrote for installed programs into Bastille launcher entries. Returns the new files."""
    written = []
    files = sorted(glob.glob(os.path.join(wine_dir, "**", "*.desktop"), recursive=True))
    for path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                fields = _desktop_fields(f.read())
        except OSError:
            continue
        parsed = parse_wine_exec(fields.get("Exec", ""))
        if not parsed or not fields.get("Name"):
            continue
        pfx, target = parsed
        if os.path.dirname(os.path.normpath(pfx)) != os.path.normpath(prefixes):
            continue                                    # not one of our prefixes: leave it alone
        name = os.path.basename(os.path.normpath(pfx))
        if not NAME_RE.match(name):
            continue
        out = os.path.join(apps_dir, f"bastille-win-{name}-{slug(fields['Name'])}.desktop")
        os.makedirs(apps_dir, exist_ok=True)
        with open(out, "w") as f:
            f.write(entry_text(name, fields["Name"], target, fields.get("Icon", ""), fields.get("Comment", "")))
        written.append(out)
        try:
            os.unlink(path)
        except OSError:
            pass
    # Wine also registers itself as the opener of every file type the program claims; Bastille owns that
    for junk in glob.glob(os.path.join(apps_dir, "wine-extension-*.desktop")) + \
            glob.glob(os.path.join(apps_dir, "wine-protocol-*.desktop")):
        try:
            os.unlink(junk)
        except OSError:
            pass
    return written


# ── downloading the Proton runtime (only when the person asks) ───────────────

def _check_url(url):
    import urllib.parse
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in DOWNLOAD_HOSTS:
        raise RuntimeError("refusing to download from " + (u.hostname or "an unknown host"))


def _get(url, timeout=60):
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "bastille-winrun"})
    return urllib.request.urlopen(req, timeout=timeout)


def pick_assets(release):
    """(tarball, checksum) asset dicts from a GitHub release JSON."""
    tar = sum_ = None
    for a in release.get("assets", []):
        n = a.get("name", "")
        if n.endswith(".tar.gz"):
            tar = a
        elif n.endswith(".sha512sum"):
            sum_ = a
    if not tar or not sum_:
        raise RuntimeError("the release has no tarball and checksum")
    return tar, sum_


def install_proton(progress=lambda done, total: None, runtimes=RUNTIMES):
    """Download, verify (SHA-512) and unpack the newest Proton-GE. Returns its directory."""
    with _get(PROTON_API) as r:
        release = json.load(r)
    tar_a, sum_a = pick_assets(release)
    with _get(sum_a["browser_download_url"]) as r:
        want = ""
        for line in r.read().decode().splitlines():
            if line.split()[-1:] == [tar_a["name"]]:
                want = line.split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{128}", want):
        raise RuntimeError("no checksum published for " + tar_a["name"])
    os.makedirs(runtimes, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtimes) as tmp:
        tgz = os.path.join(tmp, "proton.tar.gz")
        h = hashlib.sha512()
        total = int(tar_a.get("size") or 0)
        done = 0
        with _get(tar_a["browser_download_url"], timeout=120) as r, open(tgz, "wb") as out:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
                out.write(chunk)
                done += len(chunk)
                progress(done, total)
        if h.hexdigest() != want:
            raise RuntimeError("checksum mismatch: the download was corrupted or tampered with")
        with tarfile.open(tgz) as t:
            t.extractall(tmp, filter="data")
        found = [d for d in glob.glob(os.path.join(tmp, "GE-Proton*")) if os.path.isfile(os.path.join(d, "proton"))]
        if not found:
            raise RuntimeError("the archive did not contain Proton")
        dest = os.path.join(runtimes, os.path.basename(found[0]))
        if os.path.exists(dest):
            shutil.rmtree(dest)
        shutil.move(found[0], dest)
    return dest
