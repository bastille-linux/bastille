"""Lyon engine: plan what has to change, run it through a backend, remember each result as a generation."""
import datetime
import fcntl
import hashlib
import json
import os
import re
import subprocess

from . import flags as fl
from . import spec as sp

STATE_DIR = "/var/lib/lyon"
KEEP_GENERATIONS = 20


# ── command runner (real or recording) ───────────────────────────────────────

class Runner:
    """Runs commands, or just records them (dry_run) so a plan can be shown and tested."""

    def __init__(self, dry_run=False, log=print):
        self.dry_run, self.log, self.history = dry_run, log, []
        self.real = not dry_run          # False: commands are only recorded, so files must not be touched either

    def run(self, cmd, cwd=None, env=None, check=True):
        self.history.append(list(cmd))
        self.log("+ " + " ".join(cmd))
        if self.dry_run:
            return 0
        full_env = {**os.environ, **(env or {})}
        r = subprocess.run(cmd, cwd=cwd, env=full_env)
        if check and r.returncode:
            raise RuntimeError(f"command failed ({r.returncode}): {' '.join(cmd)}")
        return r.returncode

    def out(self, cmd):
        if self.dry_run:
            return ""
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            return ""


# ── state ────────────────────────────────────────────────────────────────────

def _path(root, *parts):
    return os.path.join(root, *parts) if root else os.path.join(STATE_DIR, *parts)


def load_state(root=""):
    try:
        with open(_path(root, "state.json")) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st.setdefault("generation", 0)
    st.setdefault("packages", {})
    st.setdefault("services", {"enabled": [], "disabled": []})
    return st


def save_state(st, root=""):
    os.makedirs(_path(root), exist_ok=True)
    tmp = _path(root, "state.json.new")
    with open(tmp, "w") as f:
        json.dump(st, f, indent=2, sort_keys=True)
    os.replace(tmp, _path(root, "state.json"))


class Lock:
    def __init__(self, root=""):
        os.makedirs(_path(root), exist_ok=True)
        self.f = open(_path(root, "lock"), "w")

    def __enter__(self):
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("another lyon run is in progress")
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


# ── planning ─────────────────────────────────────────────────────────────────

def effective_backend(name, entry, resolved, db):
    """hybrid = binary unless a flag differs from the database default (then it must be built)."""
    b = entry["backend"]
    if b != "hybrid":
        return b
    known = db.get(name, {"flags": {}})["flags"]
    for flag, on in resolved.items():
        if on != bool(known.get(flag, {}).get("default", False)):
            return "source"
    return "binary"


def desired(spec, db):
    """{name: {backend, flags(resolved), sig, version, requested_backend}} from the spec."""
    out = {}
    for name, entry in spec["packages"].items():
        resolved, unknown = fl.resolve(name, spec["use"]["flags"], entry["flags"], db)
        backend = effective_backend(name, entry, resolved, db)
        out[name] = {"backend": backend, "requested": entry["backend"], "flags": resolved,
                     "sig": fl.signature(resolved), "version": entry.get("version"), "unknown_flags": unknown}
    return out


def plan(spec, state, db, prune=False):
    """Ordered list of actions that turn `state` into `spec`. Pure."""
    want = desired(spec, db)
    prune = prune or spec["lyon"]["backend"] == "coded"
    actions = []
    for name, d in sorted(want.items()):
        cur = state["packages"].get(name)
        if cur is None:
            actions.append({"op": "install", "name": name, "backend": d["backend"], "sig": d["sig"],
                            "version": d["version"], "why": "not installed by Lyon yet"})
        elif cur["backend"] != d["backend"]:
            actions.append({"op": "install", "name": name, "backend": d["backend"], "sig": d["sig"],
                            "version": d["version"], "why": f"backend {cur['backend']} → {d['backend']}"})
        elif d["backend"] in ("source", "flatpak") and cur.get("sig") != d["sig"]:
            actions.append({"op": "rebuild" if d["backend"] == "source" else "reconfigure", "name": name,
                            "backend": d["backend"], "sig": d["sig"], "version": d["version"],
                            "why": f"flags changed: {cur.get('sig', '')} → {d['sig']}"})
        elif d["version"] and cur.get("pin") != d["version"]:
            actions.append({"op": "install", "name": name, "backend": d["backend"], "sig": d["sig"],
                            "version": d["version"], "why": f"pinned to {d['version']}"})
    if prune:
        for name, cur in sorted(state["packages"].items()):
            if name not in want:
                actions.append({"op": "remove", "name": name, "backend": cur["backend"],
                                "why": "no longer in the spec"})
    en = set(spec["services"]["enable"])
    dis = set(spec["services"]["disable"])
    for svc in sorted(en - set(state["services"]["enabled"])):
        actions.append({"op": "enable", "name": svc, "backend": "service", "why": "enabled in spec"})
    for svc in sorted(dis - set(state["services"]["disabled"])):
        actions.append({"op": "disable", "name": svc, "backend": "service", "why": "disabled in spec"})
    return actions


# ── source builds: pure helpers ──────────────────────────────────────────────

def inject_configure(rules, args):
    """Add configure `args` to debian/rules. Extends an existing dh_auto_configure override, else adds one."""
    if not args:
        return rules
    extra = " ".join(args)
    lines = rules.splitlines()
    out, changed, in_override = [], False, False
    for line in lines:
        if re.match(r"^override_dh_auto_configure:", line):
            in_override = True
        elif line and not line.startswith(("\t", " ")):
            in_override = False
        if in_override and line.startswith("\t") and "dh_auto_configure" in line and not changed:
            line = line.rstrip()
            line = line + (" " + extra if re.search(r"--\s", line + " ") else " -- " + extra)
            changed = True
        out.append(line)
    text = "\n".join(out)
    if not changed:
        if not text.endswith("\n"):
            text += "\n"
        text += f"\noverride_dh_auto_configure:\n\tdh_auto_configure -- {extra}\n"
    return text if text.endswith("\n") else text + "\n"


def bump_changelog(changelog, flag_sig, now=None, maintainer="Lyon <lyon@localhost>"):
    """Prepend a changelog entry whose version sorts above the archive's, so apt prefers the local build."""
    m = re.match(r"^(\S+) \(([^)]+)\) (\S+);", changelog)
    if not m:
        raise ValueError("unrecognised debian/changelog")
    pkg, ver, dist = m.groups()
    base = re.sub(r"\+lyon\d+$", "", ver)
    n = int(re.search(r"\+lyon(\d+)$", ver).group(1)) + 1 if re.search(r"\+lyon\d+$", ver) else 1
    new_ver = f"{base}+lyon{n}"
    now = now or datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%a, %d %b %Y %H:%M:%S +0000")
    entry = (f"{pkg} ({new_ver}) {dist}; urgency=medium\n\n  * Rebuilt by Lyon with flags: {flag_sig or 'none'}\n\n"
             f" -- {maintainer}  {stamp}\n\n")
    return entry + changelog, new_ver


# ── backends ─────────────────────────────────────────────────────────────────

APT_INSTALL = ["apt-get", "install", "-y", "--no-install-recommends"]
FLATPAK = "/usr/local/bin/flatpak"


def _jobs(spec):
    return spec["lyon"]["jobs"] or (os.cpu_count() or 1)


def do_binary_install(r, name, version):
    r.run(APT_INSTALL + [f"{name}={version}" if version else name])


def do_flatpak(r, name, effect_args, install=True):
    if install:
        r.run([FLATPAK, "install", "-y", "--noninteractive", "flathub", name])
    for a in effect_args:
        r.run([FLATPAK, "override", "--system", a, name])


def do_source_build(r, spec, name, eff, sig, workdir, repo):
    """Build `name` from Debian source with the resolved flags, publish it to the local signed repo, install it."""
    r.run(APT_INSTALL + ["build-essential", "dpkg-dev", "fakeroot", "apt-utils", "gnupg"])
    if eff["build_depends"]:
        r.run(APT_INSTALL + eff["build_depends"])
    r.run(["apt-get", "build-dep", "-y", name])
    r.run(["apt-get", "source", name], cwd=workdir)
    src = r.out(["sh", "-c", f"ls -d {workdir}/{name}-*/ 2>/dev/null | head -n 1"]).strip()
    if not src and r.real:
        raise RuntimeError(f"could not unpack the source of {name}")
    src = src or f"{workdir}/{name}-SRC/"
    if r.real:
        rules = os.path.join(src, "debian", "rules")
        with open(rules) as f:
            text = f.read()
        with open(rules, "w") as f:
            f.write(inject_configure(text, eff["configure"]))
        cl = os.path.join(src, "debian", "changelog")
        with open(cl) as f:
            new, _ver = bump_changelog(f.read(), sig)
        with open(cl, "w") as f:
            f.write(new)
    jobs = _jobs(spec)
    env = {"DEB_BUILD_OPTIONS": f"nocheck parallel={jobs}", "DEB_CFLAGS_APPEND": spec["lyon"]["cflags"],
           "DEB_CXXFLAGS_APPEND": spec["lyon"]["cflags"]}
    r.run(["dpkg-buildpackage", "-us", "-uc", "-b", f"-j{jobs}"], cwd=src, env=env)
    r.run(["lyon-repo", "add", workdir, repo])
    r.run(["apt-get", "update"])
    r.run(APT_INSTALL + [name])


def execute(actions, spec, db, runner, root="", state=None):
    """Run the actions; returns the new state (not saved)."""
    st = state if state is not None else load_state(root)
    st = json.loads(json.dumps(st))
    want = desired(spec, db)
    workdir = _path(root, "build")
    repo = _path(root, "repo")
    if not runner.dry_run:
        os.makedirs(workdir, exist_ok=True)
    for a in actions:
        name, op = a["name"], a["op"]
        if op in ("install", "rebuild", "reconfigure"):
            d = want[name]
            eff = fl.effects(name, d["flags"], db)
            b = d["backend"]
            if b in ("binary", "coded"):
                do_binary_install(runner, name, d["version"])
            elif b == "source":
                do_source_build(runner, spec, name, eff, d["sig"], workdir, repo)
            elif b == "flatpak":
                do_flatpak(runner, name, eff["flatpak"], install=(op == "install"))
            if eff["runtime"] and b != "flatpak":
                runner.run(APT_INSTALL + eff["runtime"])
            st["packages"][name] = {"backend": b, "sig": d["sig"], "pin": d["version"], "flags": d["flags"]}
        elif op == "remove":
            if a["backend"] == "flatpak":
                runner.run([FLATPAK, "uninstall", "-y", "--noninteractive", name])
            else:
                runner.run(["apt-get", "remove", "-y", name])
            st["packages"].pop(name, None)
        elif op == "enable":
            runner.run(["rc-update", "add", name, "default"])
            runner.run(["rc-service", name, "start"], check=False)
            st["services"]["enabled"] = sorted(set(st["services"]["enabled"]) | {name})
            st["services"]["disabled"] = [s for s in st["services"]["disabled"] if s != name]
        elif op == "disable":
            runner.run(["rc-service", name, "stop"], check=False)
            runner.run(["rc-update", "del", name, "default"], check=False)
            st["services"]["disabled"] = sorted(set(st["services"]["disabled"]) | {name})
            st["services"]["enabled"] = [s for s in st["services"]["enabled"] if s != name]
    return st


# ── generations ──────────────────────────────────────────────────────────────

def record_generation(spec_text, state, root=""):
    gdir = _path(root, "generations")
    os.makedirs(gdir, exist_ok=True)
    state["generation"] += 1
    n = state["generation"]
    entry = {"n": n, "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "spec": spec_text, "spec_sha256": hashlib.sha256(spec_text.encode()).hexdigest(),
             "packages": state["packages"]}
    with open(os.path.join(gdir, f"{n}.json"), "w") as f:
        json.dump(entry, f, indent=2)
    gens = sorted(int(x[:-5]) for x in os.listdir(gdir) if x.endswith(".json") and x[:-5].isdigit())
    for old in gens[:-KEEP_GENERATIONS]:
        os.remove(os.path.join(gdir, f"{old}.json"))
    return n


def list_generations(root=""):
    gdir = _path(root, "generations")
    out = []
    try:
        for x in sorted(os.listdir(gdir), key=lambda s: int(s[:-5]) if s[:-5].isdigit() else 0):
            if x.endswith(".json"):
                with open(os.path.join(gdir, x)) as f:
                    g = json.load(f)
                out.append({"n": g["n"], "time": g["time"], "packages": len(g["packages"])})
    except OSError:
        pass
    return out


def load_generation(n, root=""):
    try:
        with open(os.path.join(_path(root, "generations"), f"{n}.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        raise RuntimeError(f"generation {n} does not exist")


def switch(spec_text, runner, db, root="", prune=False, spec_path=None):
    """Apply a spec: plan, execute, save state, record a generation. Returns (actions, generation|None)."""
    spec = sp.parse(spec_text)
    with Lock(root) if not runner.dry_run else _NoLock():
        state = load_state(root)
        actions = plan(spec, state, db, prune=prune)
        if not actions:
            return actions, None
        new_state = execute(actions, spec, db, runner, root, state)
        if runner.dry_run:
            return actions, None
        n = record_generation(spec_text, new_state, root)
        save_state(new_state, root)
        if spec_path:
            os.makedirs(os.path.dirname(spec_path), exist_ok=True)
            with open(spec_path, "w") as f:
                f.write(spec_text)
        return actions, n


class _NoLock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def rollback(n, runner, db, root="", spec_path=None):
    """Go back to generation n by switching to the spec it recorded (with pruning)."""
    g = load_generation(n, root)
    return switch(g["spec"], runner, db, root=root, prune=True, spec_path=spec_path)


def diff_generations(a, b, root=""):
    """Lines describing what changed from generation a to generation b."""
    old, new = load_generation(a, root)["packages"], load_generation(b, root)["packages"]
    out = []
    for name in sorted(set(old) | set(new)):
        o, n = old.get(name), new.get(name)
        if o is None:
            out.append(f"+ {name} [{n['backend']}]")
        elif n is None:
            out.append(f"- {name} [{o['backend']}]")
        else:
            changes = [f"{label}: {o.get(k) or 'none'} → {n.get(k) or 'none'}"
                       for k, label in (("backend", "backend"), ("sig", "flags"), ("pin", "version"))
                       if o.get(k) != n.get(k)]
            if changes:
                out.append(f"~ {name}  " + "; ".join(changes))
    return out


# ── verification ─────────────────────────────────────────────────────────────

def verify(spec, state, db, runner=None):
    """Differences between spec, Lyon's records and the machine. Empty list = in sync."""
    problems = []
    for a in plan(spec, state, db, prune=True):
        problems.append(f"{a['op']} {a['name']}: {a['why']}")
    if runner is not None and not runner.dry_run:
        for name, cur in state["packages"].items():
            if cur["backend"] == "flatpak":
                continue
            r = subprocess.run(["dpkg", "--verify", name], capture_output=True, text=True)
            if r.returncode or r.stdout.strip():
                problems.append(f"files of {name} differ from the package ({r.stdout.strip().splitlines()[:1] or 'dpkg error'})")
    return problems
