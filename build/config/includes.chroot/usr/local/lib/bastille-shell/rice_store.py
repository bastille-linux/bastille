"""Rice Store: download shell themes and known-good configs, verified, into Bastille's Rice profiles.

Safety: https only (or a local mirror for tests), every file's sha256 comes from the catalog and is checked
before anything is written, files may only land on a whitelist of config paths, and nothing is applied here:
installing creates an inactive Rice that goes through Settings' normal validate / apply / roll-back flow.
"""
import hashlib
import json
import os
import re
import time
import urllib.request

BUILTIN_DIR = "/usr/share/bastille/rice-store"
REMOTE_BASE = os.environ.get("BASTILLE_RICE_BASE", "https://raw.githubusercontent.com/bastille-linux/rices/main")
MAX_FILE = 1024 * 1024
KINDS = ("shell", "terminal", "rice")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
PATH_RE = re.compile(r"^[A-Za-z0-9._/\-]+$")


class StoreError(Exception):
    pass


def _read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _get(rel, base):
    """Read `rel` from a store base: a local mirror directory (tests, offline copies) or an https URL."""
    if os.path.isdir(base):
        root = os.path.realpath(base)
        path = os.path.realpath(os.path.join(root, rel))
        if not path.startswith(root + os.sep):
            raise StoreError("path escapes the mirror")
        with open(path, "rb") as f:
            return f.read(MAX_FILE + 1)
    if not base.startswith("https://"):
        raise StoreError("refusing a non-https source")
    req = urllib.request.Request(base.rstrip("/") + "/" + rel, headers={"User-Agent": "bastille-rice-store"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(MAX_FILE + 1)


def validate_item(item, allowed_paths):
    """Return a cleaned catalog item or raise StoreError. `allowed_paths` is the whitelist of $HOME-relative files."""
    if not isinstance(item, dict):
        raise StoreError("bad catalog entry")
    if not ID_RE.match(str(item.get("id", ""))):
        raise StoreError("bad item id")
    if item.get("kind") not in KINDS:
        raise StoreError(f"{item['id']}: unknown kind")
    files = item.get("files")
    if not isinstance(files, dict) or not files:
        raise StoreError(f"{item['id']}: no files")
    clean = {}
    for rel, digest in files.items():
        if not PATH_RE.match(rel) or rel.startswith("/") or ".." in rel.split("/"):
            raise StoreError(f"{item['id']}: unsafe path {rel!r}")
        if rel not in allowed_paths:
            raise StoreError(f"{item['id']}: {rel} is not a config location a store item may write")
        if not re.fullmatch(r"[0-9a-f]{64}", str(digest)):
            raise StoreError(f"{item['id']}: bad checksum for {rel}")
        clean[rel] = digest
    return {"id": item["id"], "name": str(item.get("name", item["id"]))[:60], "kind": item["kind"],
            "author": str(item.get("author", ""))[:60], "description": str(item.get("description", ""))[:240],
            "window_manager": item.get("window_manager", "sway"), "terminal": item.get("terminal", "foot"),
            "files": clean}


def catalog(allowed_paths, builtin_dir=BUILTIN_DIR, remote=True, base=REMOTE_BASE):
    """Built-in items, overlaid with the online catalog when reachable. Invalid items are skipped."""
    items = {}
    for src, origin in ((_read_json(os.path.join(builtin_dir, "index.json")), "builtin"),):
        for raw in (src or {}).get("items", []):
            try:
                it = validate_item(raw, allowed_paths)
                it["origin"] = origin
                items[it["id"]] = it
            except StoreError:
                continue
    if remote:
        try:
            data = json.loads(_get("index.json", base))
            for raw in data.get("items", []):
                try:
                    it = validate_item(raw, allowed_paths)
                    it["origin"] = "online"
                    items[it["id"]] = it
                except StoreError:
                    continue
        except Exception:  # noqa: BLE001  offline is normal
            pass
    return sorted(items.values(), key=lambda i: (i["kind"], i["name"].lower()))


def fetch_files(item, builtin_dir=BUILTIN_DIR, base=REMOTE_BASE):
    """{relative path: bytes}, each verified against the catalog checksum. Raises StoreError on any mismatch."""
    out = {}
    for rel, digest in item["files"].items():
        data = None
        local = os.path.join(builtin_dir, "items", item["id"], rel)
        if item.get("origin") == "builtin" and os.path.isfile(local):
            with open(local, "rb") as f:
                data = f.read(MAX_FILE + 1)
        else:
            data = _get(f"items/{item['id']}/{rel}", base)
        if len(data) > MAX_FILE:
            raise StoreError(f"{rel} is too large")
        if hashlib.sha256(data).hexdigest() != digest:
            raise StoreError(f"{rel} does not match its checksum; nothing was installed")
        out[rel] = data
    return out


def install(item, rice_root, files, existing_ids):
    """Write `files` as a new inactive Rice under rice_root; returns the new Rice id."""
    base = re.sub(r"[^a-z0-9]+", "-", item["name"].lower()).strip("-") or "rice"
    rid, n = base, 2
    while rid in existing_ids or os.path.exists(os.path.join(rice_root, rid)):
        rid = f"{base}-{n}"
        n += 1
    root = os.path.join(rice_root, rid)
    home = os.path.join(root, "home")
    try:
        for rel, data in files.items():
            target = os.path.join(home, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(data)
        manifest = {"schema": 1, "name": item["name"], "created": int(time.time()), "updated": int(time.time()),
                    "window_manager": item["window_manager"], "terminal": item["terminal"],
                    "source": {"store_id": item["id"], "kind": item["kind"], "author": item["author"]}}
        with open(os.path.join(root, "manifest.json"), "w") as f:
            json.dump(manifest, f, indent=2)
    except Exception:
        import shutil
        shutil.rmtree(root, ignore_errors=True)
        raise
    return rid
