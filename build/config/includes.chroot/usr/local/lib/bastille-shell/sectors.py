"""Shell Studio: user-defined desktop sectors.

A *sector* is one on-screen panel placed, sized and scripted by the user from
Settings -> Appearance -> Shell Studio, separate from the built-in menu bar and
dock. Geometry is stored as fractions (0..1) of the primary monitor so one
layout fits any screen size.

Layouts live under STUDIO_DIR, one directory per named layout, each holding
layout.json (the sector list) and one <script>.py file per sector. Exactly one
layout is active at a time (active.json names it); switching layouts tears
down and rebuilds every sector without restarting the rest of the shell.

A sector script is executed in-process, with the same privileges as the
desktop shell. This is a deliberate choice (see docs/appearance.md), not an
oversight: it is what makes a sector able to do anything a bar module can,
at the cost of being able to misbehave like one too. Every call into a
script (building it, and its periodic tick) is wrapped so a bad script shows
an inline error on its own sector instead of crashing the bar, the dock, or
any other sector. This is a safety net against mistakes and hangs; it is not
a security sandbox, and a sector script could do anything the signed-in user
could do from a terminal.
"""

import json
import os
import shutil
import time
import traceback

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, GLib, Gtk

import icons
import system
from ui import positioned_window

STUDIO_DIR = os.path.expanduser("~/.config/bastille/shell-studio")
ACTIVE_FILE = os.path.join(STUDIO_DIR, "active.json")
DEFAULT_LAYOUT = "default"

SECTOR_TEMPLATE = '''"""Sector script.

build(ctx) runs once, when the sector is (re)loaded, and must return a widget.
tick(ctx, widget) is optional: define it and set `interval` (seconds) to have
it called on a timer to refresh the widget it was given.

ctx gives you:
  ctx.shell     the running Shell application (same object the bar/dock use)
  ctx.system    bastille's system helpers: system.battery(), system.network(), ...
  ctx.icons     bastille's icon helpers: icons.icon("wifi", "#fff", 16)
  ctx.sector    this sector's own spec (ctx.sector.id, .title, .w, .h, .rotation)
"""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


def build(ctx):
    label = Gtk.Label(label=ctx.sector.title or "New sector")
    label.add_css_class("sector-placeholder")
    return label


# Uncomment to refresh the sector periodically:
# interval = 5
#
# def tick(ctx, widget):
#     pass
'''


def _clamp(value, low, high, default):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return low if value < low else high if value > high else value


class SectorSpec:
    """One sector's geometry and script reference. x/y/w/h are fractions (0..1)
    of the primary monitor, so a layout is resolution-independent."""

    __slots__ = ("id", "title", "x", "y", "w", "h", "rotation", "enabled", "script")

    def __init__(self, id, title="Sector", x=0.3, y=0.3, w=0.2, h=0.12, rotation=0,
                 enabled=True, script=None):
        self.id = id
        self.title = title or "Sector"
        self.x = _clamp(x, 0.0, 0.98, 0.3)
        self.y = _clamp(y, 0.0, 0.98, 0.3)
        self.w = _clamp(w, 0.02, 1.0, 0.2)
        self.h = _clamp(h, 0.02, 1.0, 0.12)
        # Rendering an arbitrary angle needs a custom GTK4 widget (see module
        # docstring in the follow-up notes); for now rotation is recorded in
        # 90-degree steps so the on-disk format does not need to change later.
        self.rotation = int(round((rotation or 0) / 90.0)) % 4 * 90
        self.enabled = bool(enabled)
        self.script = script or f"{id}.py"

    def to_json(self):
        return {"id": self.id, "title": self.title, "x": self.x, "y": self.y, "w": self.w,
                "h": self.h, "rotation": self.rotation, "enabled": self.enabled, "script": self.script}

    @classmethod
    def from_json(cls, d):
        return cls(d.get("id") or "sector", d.get("title", "Sector"), d.get("x", 0.3), d.get("y", 0.3),
                    d.get("w", 0.2), d.get("h", 0.12), d.get("rotation", 0), d.get("enabled", True),
                    d.get("script"))


class Layout:
    """A named, saveable set of sectors: one directory under STUDIO_DIR."""

    def __init__(self, name, sectors=None):
        self.name = name
        self.sectors = sectors or []

    @property
    def dir(self):
        return os.path.join(STUDIO_DIR, self.name)

    def script_path(self, sector):
        return os.path.join(self.dir, sector.script)

    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "layout.json"), "w") as f:
            json.dump({"sectors": [s.to_json() for s in self.sectors]}, f, indent=2)
        for s in self.sectors:
            path = self.script_path(s)
            if not os.path.exists(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(SECTOR_TEMPLATE)

    @classmethod
    def load(cls, name):
        try:
            with open(os.path.join(STUDIO_DIR, name, "layout.json")) as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {"sectors": []}
        sectors = [SectorSpec.from_json(d) for d in data.get("sectors", []) if isinstance(d, dict)]
        return cls(name, sectors)

    def add_sector(self, **kw):
        base_source = kw.pop("id", None) or kw.get("title") or "sector"
        base = "".join(c if c.isalnum() else "-" for c in base_source.strip().lower()).strip("-") or "sector"
        existing = {s.id for s in self.sectors}
        sid, n = base, 1
        while sid in existing:
            n += 1
            sid = f"{base}-{n}"
        spec = SectorSpec(sid, **kw)
        self.sectors.append(spec)
        return spec

    def remove_sector(self, sector_id):
        removed = [s for s in self.sectors if s.id == sector_id]
        self.sectors = [s for s in self.sectors if s.id != sector_id]
        for s in removed:
            try:
                os.remove(self.script_path(s))
            except OSError:
                pass


def list_layouts():
    try:
        return sorted(n for n in os.listdir(STUDIO_DIR)
                       if os.path.isfile(os.path.join(STUDIO_DIR, n, "layout.json")))
    except OSError:
        return []


def active_layout_name():
    try:
        with open(ACTIVE_FILE) as f:
            name = json.load(f).get("name")
    except (OSError, ValueError):
        name = None
    names = list_layouts()
    return name if name in names else DEFAULT_LAYOUT


def set_active_layout_name(name):
    os.makedirs(STUDIO_DIR, exist_ok=True)
    with open(ACTIVE_FILE, "w") as f:
        json.dump({"name": name}, f)


def ensure_default_layout():
    if DEFAULT_LAYOUT not in list_layouts():
        Layout(DEFAULT_LAYOUT, []).save()


def duplicate_layout(source_name, new_name):
    src = Layout.load(source_name)
    dst = Layout(new_name, [SectorSpec.from_json(s.to_json()) for s in src.sectors])
    dst.save()
    for s in src.sectors:
        try:
            with open(src.script_path(s)) as f:
                code = f.read()
        except OSError:
            continue
        with open(dst.script_path(s), "w") as f:
            f.write(code)
    return dst


def delete_layout(name):
    if name == DEFAULT_LAYOUT:
        raise ValueError("The default layout cannot be deleted.")
    if name == active_layout_name():
        set_active_layout_name(DEFAULT_LAYOUT)
    shutil.rmtree(os.path.join(STUDIO_DIR, name), ignore_errors=True)


class _Ctx:
    """What a sector script can see. Deliberately a short, named list rather
    than the raw Shell object's every attribute, so a script's dependency on
    the shell's internals is visible at a glance in its own imports."""

    __slots__ = ("shell", "system", "icons", "sector")

    def __init__(self, shell, sector):
        self.shell = shell
        self.system = system
        self.icons = icons
        self.sector = sector


def _error_widget(sector, message):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.add_css_class("sector-error")
    title = Gtk.Label(label=f"Sector \u201c{sector.title}\u201d failed", xalign=0.0)
    title.add_css_class("sector-error-title")
    detail = Gtk.Label(label=message, xalign=0.0, wrap=True)
    detail.add_css_class("sector-error-detail")
    box.append(title)
    box.append(detail)
    return box


class SectorWindow:
    """One sector's live panel: a positioned_window plus whatever its script built."""

    def __init__(self, app, shell, layout, spec, monitor_geo):
        self.shell = shell
        self.layout = layout
        self.spec = spec
        self._tick_id = 0
        self._tick_fn = None
        self._tick_widget = None
        mon_w = monitor_geo.width or 1280
        mon_h = monitor_geo.height or 800
        width = max(1, int(spec.w * mon_w))
        height = max(1, int(spec.h * mon_h))
        x = int(spec.x * mon_w)
        y = int(spec.y * mon_h)
        self.win = positioned_window(app, x, y, width, height, title=f"Bastille Sector: {spec.id}")
        self.win.set_size_request(width, height)
        self.reload()
        self.win.present()

    def reload(self):
        """Re-execute this sector's script and replace its widget. Any failure
        (a syntax error, a missing build(), an exception inside it) is shown
        on the sector itself rather than raised to the caller."""
        if self._tick_id:
            GLib.source_remove(self._tick_id)
            self._tick_id = 0
        ctx = _Ctx(self.shell, self.spec)
        try:
            path = self.layout.script_path(self.spec)
            with open(path) as f:
                source = f.read()
            module = {"__name__": f"sector_{self.spec.id}", "__file__": path}
            exec(compile(source, path, "exec"), module)  # noqa: S102 - deliberate, see module docstring
            build = module.get("build")
            if not callable(build):
                raise ValueError("script has no build(ctx) function")
            widget = build(ctx)
            if not isinstance(widget, Gtk.Widget):
                raise TypeError(f"build(ctx) returned {type(widget).__name__}, not a widget")
            tick = module.get("tick")
            interval = module.get("interval")
            if callable(tick) and isinstance(interval, (int, float)) and interval > 0:
                self._tick_fn = tick
                self._tick_widget = widget
                self._tick_id = GLib.timeout_add_seconds(max(1, int(interval)), self._run_tick)
        except Exception as e:  # noqa: BLE001 - a broken sector script must never take down the shell
            system.log(f"sector {self.spec.id} failed to load: {e}\n{traceback.format_exc()}")
            widget = _error_widget(self.spec, str(e))
        self.win.set_child(widget)

    def _run_tick(self):
        try:
            self._tick_fn(_Ctx(self.shell, self.spec), self._tick_widget)
        except Exception as e:  # noqa: BLE001 - same containment as build(), see reload()
            system.log(f"sector {self.spec.id} tick failed: {e}\n{traceback.format_exc()}")
            self.win.set_child(_error_widget(self.spec, str(e)))
            return False
        return True

    def destroy(self):
        if self._tick_id:
            GLib.source_remove(self._tick_id)
            self._tick_id = 0
        self.win.destroy()


class SectorHost:
    """Owns every live sector window for the active layout. Created once by the
    shell, alongside the bar and dock; `reload()` tears everything down and
    rebuilds it, used both for hot-reloading one script and for switching to a
    different saved layout."""

    def __init__(self, app, shell):
        self.app = app
        self.shell = shell
        self.windows = []
        ensure_default_layout()

    def _monitor_geo(self):
        try:
            display = Gdk.Display.get_default()
            monitors = display.get_monitors() if display else None
            monitor = monitors.get_item(0) if monitors and monitors.get_n_items() else None
            return monitor.get_geometry() if monitor else None
        except Exception:
            return None

    def start(self):
        self.reload()

    def reload(self, layout_name=None):
        for w in self.windows:
            w.destroy()
        self.windows = []
        name = layout_name or active_layout_name()
        layout = Layout.load(name)
        geo = self._monitor_geo()

        class _Geo:
            width = getattr(geo, "width", 1280)
            height = getattr(geo, "height", 800)
        geo = geo or _Geo()
        for spec in layout.sectors:
            if not spec.enabled:
                continue
            try:
                self.windows.append(SectorWindow(self.app, self.shell, layout, spec, geo))
            except Exception as e:  # noqa: BLE001 - one bad sector must not stop the rest from loading
                system.log(f"sector {spec.id} window failed to create: {e}\n{traceback.format_exc()}")

    def switch_layout(self, name):
        set_active_layout_name(name)
        self.reload(name)

    def reload_sector(self, sector_id):
        for w in self.windows:
            if w.spec.id == sector_id:
                w.reload()
                return True
        return False
