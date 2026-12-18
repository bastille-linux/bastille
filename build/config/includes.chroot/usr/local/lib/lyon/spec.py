"""The Lyon spec (/etc/lyon/lyon.toml): parsing, validation and defaults. Pure, no side effects."""
import re
import tomllib

from . import BACKENDS

SPEC_PATH = "/etc/lyon/lyon.toml"
PKG_RE = re.compile(r"^[a-z0-9][a-z0-9+.\-]*$")          # Debian package names
FLATPAK_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*(\.[A-Za-z0-9_\-]+){2,}$")
FLAG_RE = re.compile(r"^[+\-]?[a-z0-9][a-z0-9_\-]*$")
SERVICE_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-@]*$")


class SpecError(ValueError):
    pass


DEFAULT = {
    "lyon": {"backend": "binary", "jobs": 0, "cflags": "-O2 -pipe"},
    "use": {"flags": []},
    "packages": {},
    "services": {"enable": [], "disable": []},
}


def _flags(value, where):
    if not isinstance(value, list):
        raise SpecError(f"{where}: flags must be a list")
    out = []
    for f in value:
        if not isinstance(f, str) or not FLAG_RE.match(f):
            raise SpecError(f"{where}: bad flag {f!r}")
        out.append(f)
    return out


def parse(text):
    """Parse and validate TOML text into a normalised spec dict."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SpecError(f"not valid TOML: {e}") from e
    return normalize(raw)


def normalize(raw):
    spec = {"lyon": dict(DEFAULT["lyon"]), "use": {"flags": []}, "packages": {},
            "services": {"enable": [], "disable": []}}
    unknown = set(raw) - {"lyon", "use", "packages", "services"}
    if unknown:
        raise SpecError("unknown section(s): " + ", ".join(sorted(unknown)))
    lyon = raw.get("lyon", {})
    backend = lyon.get("backend", "binary")
    if backend not in BACKENDS:
        raise SpecError(f"[lyon] backend must be one of {', '.join(BACKENDS)}")
    spec["lyon"]["backend"] = backend
    jobs = lyon.get("jobs", 0)
    if not isinstance(jobs, int) or not 0 <= jobs <= 256:
        raise SpecError("[lyon] jobs must be 0 (auto) to 256")
    spec["lyon"]["jobs"] = jobs
    cflags = lyon.get("cflags", spec["lyon"]["cflags"])
    if not isinstance(cflags, str) or not re.fullmatch(r"[A-Za-z0-9 =_\-.,/+]*", cflags):
        raise SpecError("[lyon] cflags has characters that are not allowed")
    spec["lyon"]["cflags"] = cflags
    spec["use"]["flags"] = _flags(raw.get("use", {}).get("flags", []), "[use]")
    pkgs = raw.get("packages", {})
    if not isinstance(pkgs, dict):
        raise SpecError("[packages] must be a table")
    for name, body in pkgs.items():
        body = body or {}
        if not isinstance(body, dict):
            raise SpecError(f"[packages.{name}] must be a table")
        pb = body.get("backend", backend)
        if pb not in BACKENDS:
            raise SpecError(f"[packages.{name}] unknown backend {pb!r}")
        if pb == "flatpak":
            if not FLATPAK_RE.match(name):
                raise SpecError(f"{name!r} is not a Flatpak application ID")
        elif not PKG_RE.match(name):
            raise SpecError(f"{name!r} is not a valid package name")
        version = body.get("version")
        if version is not None and not (isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9.+:~\-]+", version)):
            raise SpecError(f"[packages.{name}] bad version")
        spec["packages"][name] = {"backend": pb, "flags": _flags(body.get("flags", []), f"[packages.{name}]"),
                                  "version": version}
    for key in ("enable", "disable"):
        vals = raw.get("services", {}).get(key, [])
        if not isinstance(vals, list) or not all(isinstance(v, str) and SERVICE_RE.match(v) for v in vals):
            raise SpecError(f"[services] {key} must be a list of service names")
        spec["services"][key] = list(vals)
    clash = set(spec["services"]["enable"]) & set(spec["services"]["disable"])
    if clash:
        raise SpecError("services both enabled and disabled: " + ", ".join(sorted(clash)))
    return spec


def dump(spec):
    """Serialise a normalised spec back to TOML (stable order, comments dropped)."""
    out = ["[lyon]", f'backend = "{spec["lyon"]["backend"]}"', f'jobs = {spec["lyon"]["jobs"]}',
           f'cflags = "{spec["lyon"]["cflags"]}"', "", "[use]",
           "flags = [" + ", ".join(f'"{f}"' for f in spec["use"]["flags"]) + "]", ""]
    for name in sorted(spec["packages"]):
        p = spec["packages"][name]
        out.append(f'[packages."{name}"]')
        out.append(f'backend = "{p["backend"]}"')
        out.append("flags = [" + ", ".join(f'"{f}"' for f in p["flags"]) + "]")
        if p.get("version"):
            out.append(f'version = "{p["version"]}"')
        out.append("")
    out += ["[services]",
            "enable = [" + ", ".join(f'"{s}"' for s in spec["services"]["enable"]) + "]",
            "disable = [" + ", ".join(f'"{s}"' for s in spec["services"]["disable"]) + "]", ""]
    return "\n".join(out)
