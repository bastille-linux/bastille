"""USE flags: the Gentoo idea, applied to Bastille.

A flag is a small named switch (wayland, pipewire, vulkan …). The flag database says what each flag means
for a package on each backend. Resolution order, later wins:  database default → global [use] → package flags.
A leading '-' turns a flag off, '+' (or no sign) turns it on.
"""
import glob
import os
import tomllib

# The flag database ships next to the library: <prefix>/local/lib/lyon → <prefix>/share/lyon/flags
_REL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                    "share", "lyon", "flags")
FLAG_DIR = _REL if os.path.isdir(_REL) else "/usr/share/lyon/flags"


def load_db(flag_dir=FLAG_DIR):
    """{package: {"description": str, "flags": {flag: {default, desc, configure, build_depends, runtime, flatpak}}}}"""
    db = {}
    for path in sorted(glob.glob(os.path.join(flag_dir, "*.toml"))):
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for pkg, body in data.items():
            if isinstance(body, dict) and isinstance(body.get("flags"), dict):
                db[pkg] = {"description": body.get("description", ""), "flags": body["flags"],
                           "build_system": body.get("build_system", "")}
    return db


def apply(state, tokens):
    """Fold '+flag' / '-flag' / 'flag' tokens into a {flag: bool} dict."""
    state = dict(state)
    for tok in tokens:
        if tok.startswith("-"):
            state[tok[1:]] = False
        else:
            state[tok.lstrip("+")] = True
    return state


def resolve(package, global_flags, package_flags, db):
    """Final {flag: bool} for `package`, plus the flags the user named that the package does not know."""
    entry = db.get(package, {"flags": {}})
    known = entry["flags"]
    state = {name: bool(info.get("default", False)) for name, info in known.items()}
    for tokens in (global_flags, package_flags):
        for tok in tokens:
            name = tok.lstrip("+-")
            if name in known or tokens is package_flags:     # global flags a package lacks are silently ignored
                state = apply(state, [tok])
    unknown = sorted(f for f in state if f not in known)
    return {k: v for k, v in state.items() if k in known}, unknown


def effects(package, resolved, db):
    """Collect what the resolved flags mean: configure args, build deps, runtime deps, flatpak overrides."""
    known = db.get(package, {"flags": {}})["flags"]
    out = {"configure": [], "build_depends": [], "runtime": [], "flatpak": []}
    for flag, on in sorted(resolved.items()):
        info = known.get(flag, {})
        suffix = "" if on else "_off"
        for key in out:
            out[key].extend(info.get(key + suffix, []))
    for key in out:
        out[key] = list(dict.fromkeys(out[key]))
    return out


def signature(resolved):
    """Stable text form of a resolved flag set (used to detect 'newuse' changes)."""
    return " ".join(("+" if v else "-") + k for k, v in sorted(resolved.items()))
