"""Package sets (@name): the Gentoo idea of adding a group of packages at once. Pure apart from load_db."""
import glob
import os
import tomllib

from . import flags as fl
from . import spec as sp

SET_DIR = os.path.join(os.path.dirname(fl.FLAG_DIR), "sets")


def load_db(set_dir=SET_DIR):
    """{name: {"description": str, "packages": [str]}}; unreadable files and bad entries are skipped."""
    db = {}
    for path in sorted(glob.glob(os.path.join(set_dir, "*.toml"))):
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for name, body in data.items():
            pkgs = body.get("packages") if isinstance(body, dict) else None
            if isinstance(pkgs, list) and all(isinstance(p, str) and sp.PKG_RE.match(p) for p in pkgs):
                db[name] = {"description": body.get("description", ""), "packages": pkgs}
    return db


def members(name, db):
    name = name.lstrip("@")
    if name not in db:
        raise sp.SpecError(f"no set called @{name} (see: lyon sets)")
    return db[name]["packages"]


def add(spec, name, db, backend=""):
    """Spec with every member of the set in it. Entries the user already has are left as they are."""
    backend = backend or spec["lyon"]["backend"]
    if backend == "flatpak":          # sets name Debian packages
        backend = "binary"
    pkgs = dict(spec["packages"])
    for p in members(name, db):
        pkgs.setdefault(p, {"backend": backend, "flags": []})
    return sp.normalize({**spec, "packages": pkgs})


def remove(spec, name, db):
    """(spec without the set, names kept because the user gave them flags or a version pin)."""
    pkgs, kept = dict(spec["packages"]), []
    for p in members(name, db):
        entry = pkgs.get(p)
        if entry is None:
            continue
        if entry["flags"] or entry.get("version"):
            kept.append(p)
        else:
            del pkgs[p]
    return sp.normalize({**spec, "packages": pkgs}), kept
