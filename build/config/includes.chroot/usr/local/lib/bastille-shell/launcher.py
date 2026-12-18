"""Spotlight-style launcher: search, apps (Super+1), files (Super+2), clipboard, actions."""

import os
import re
import subprocess

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Gtk4LayerShell as LS

import icons
import system
from i18n import t
from ui import Overlay

HOME = os.path.expanduser("~")
HOSTED_APPS = {"browser", "calendar", "communications", "documents", "files", "mail", "maps",
               "messages", "music", "notes", "presentations", "settings", "sheets", "terminal", "weather"}
MODES = [("search", "search", "Search"), ("apps", "apps", "Applications"), ("files", "folder", "Files"),
         ("clipboard", "copy", "Clipboard"), ("actions", "power", "Actions")]
PANEL_W = 680


def kind_for(info):
    did = (info.get_id() or "").replace(".desktop", "")
    base = did.replace("bastille-", "")
    return base if did.startswith("bastille-") and base in icons.TILES else None


def app_icon(info, size=34):
    k = kind_for(info) or icons.system_kind(system.desktop_base(info))
    if k:
        return icons.tile(k, size)
    gi_ = info.get_icon()
    if gi_ is not None:
        # only use the themed icon if the theme actually has it, otherwise we would show a blank/broken image
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        names = gi_.get_names() if isinstance(gi_, Gio.ThemedIcon) else None
        if names is None or any(theme.has_icon(n) for n in names):
            nice = icons.fitted(gi_, size)
            if nice is not None:
                return nice
            img = Gtk.Image.new_from_gicon(gi_)
            return icons.squircle(img, size)
    # Flatpak may export a desktop entry before GTK has refreshed its icon
    # theme. AppStream keeps the upstream icon keyed by the application ID, so
    # use it as a fallback instead of replacing an installed app's identity
    # with Bastille's generic tile.
    app_id = (info.get_id() or "").removesuffix(".desktop")
    names = [app_id]
    if isinstance(gi_, Gio.ThemedIcon):
        names.extend(gi_.get_names())
    for name in dict.fromkeys(n for n in names if n):
        try:
            native = icons.native(name, size)
            if native is not None:
                return native
        except Exception:  # noqa: BLE001
            pass
    return icons.tile("generic", size)


def hosted_app_slug(info):
    base = system.desktop_base(info)
    slug = base.removeprefix("bastille-")
    return slug if base.startswith("bastille-") and slug in HOSTED_APPS else None


def hosted_app_missing(info):
    slug = hosted_app_slug(info)
    return bool(slug and not os.access(f"/usr/local/bin/bastille-{slug}", os.X_OK))


def app_subtitle(info):
    if hosted_app_missing(info):
        return t("Available in Bastille Apps")
    return info.get_description() or t("Application")


def calc(q):
    if not re.fullmatch(r"[0-9+\-*/().%^ ]+", q) or not re.search(r"[+\-*/%^]", q):
        return None
    try:
        v = eval(q.replace("^", "**"), {"__builtins__": {}}, {})  # noqa: S307 (charset-restricted)
        return str(round(v, 10)).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
    except Exception:  # noqa: BLE001
        return None


class Launcher:
    def __init__(self, app, shell):
        self.shell = shell
        self.mode = "search"
        self.rows = []
        self.sel = 0
        self.apps = []
        self._deb = 0

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        col.add_css_class("lp")
        col.set_size_request(PANEL_W, -1)

        head = Gtk.Box(spacing=12)
        head.add_css_class("lp-head")
        head.append(icons.icon("search", "#898781", 18, 2.0))
        self.entry = Gtk.Entry(hexpand=True, placeholder_text=t("Search apps, files and actions…"), has_frame=False)
        self.entry.connect("changed", lambda *_: self.refresh_soon())
        self.entry.connect("activate", lambda *_: self.activate())
        head.append(self.entry)
        esc = Gtk.Label(label="esc", valign=Gtk.Align.CENTER)
        esc.add_css_class("lp-kbd")
        head.append(esc)
        col.append(head)

        tabs = Gtk.Box(spacing=4)
        tabs.add_css_class("lp-tabs")
        self.mode_btns = {}
        for key, glyph, label in MODES:
            b = Gtk.Button()
            b.add_css_class("lp-tab")
            inner = Gtk.Box(spacing=6)
            inner.append(icons.icon(glyph, "#898781", 13, 2.0))
            inner.append(Gtk.Label(label=t(label)))
            b.set_child(inner)
            b.connect("clicked", lambda _b, k=key: self.set_mode(k))
            self.mode_btns[key] = b
            tabs.append(b)
        col.append(tabs)

        self.results_wrap = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                               max_content_height=440)
        self.results_wrap.add_css_class("lp-results")
        self.results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.results_wrap.set_child(self.results)
        col.append(self.results_wrap)

        foot = Gtk.Box(spacing=16)
        foot.add_css_class("lp-foot")
        for key, label in (("↑↓", t("Navigate")), ("↵", t("Open")), ("esc", t("Close"))):
            h = Gtk.Box(spacing=6)
            k = Gtk.Label(label=key, valign=Gtk.Align.CENTER)
            k.add_css_class("lp-kbd")
            h.append(k)
            h.append(Gtk.Label(label=label))
            foot.append(h)
        foot.append(Gtk.Box(hexpand=True))
        self.count = Gtk.Label(label="")
        foot.append(self.count)
        col.append(foot)

        self.ov = Overlay(app, col, Gtk.Align.CENTER, Gtk.Align.START, (120, 0, 0, 0))
        self.win = self.ov.win
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.win.add_controller(keys)

    # ── show / hide ───────────────────────────────────────────────────────────
    def visible(self):
        return self.ov.visible()

    def show(self, mode="search"):
        self.entry.set_text("")
        self.apps = system.all_apps()
        self.ov.show()
        self.set_mode(mode)
        self.entry.grab_focus()

    def hide(self):
        self.ov.hide()

    def set_mode(self, mode):
        self.mode = mode
        for k, b in self.mode_btns.items():
            (b.add_css_class if k == mode else b.remove_css_class)("on")
        self.entry.set_placeholder_text(t({"search": "Search apps, files and actions…", "apps": "Search applications",
                                           "files": "Search files", "clipboard": "Search clipboard",
                                           "actions": "Actions"}[mode]))
        self.refresh()
        self.entry.grab_focus()

    def refresh_soon(self):
        """Debounce typing: the file search shells out to find."""
        if self._deb:
            GLib.source_remove(self._deb)
        self._deb = GLib.timeout_add(90, self._refresh_now)

    def _refresh_now(self):
        self._deb = 0
        self.refresh()
        return False

    # ── keys ─────────────────────────────────────────────────────────────────
    def on_key(self, _c, keyval, _code, state):
        if keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        if self._deb and keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            GLib.source_remove(self._deb)
            self._refresh_now()
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Tab) or (ctrl and keyval == Gdk.KEY_n):
            self.move(1)
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab) or (ctrl and keyval == Gdk.KEY_p):
            self.move(-1)
            return True
        return False

    def move(self, d):
        if not self.rows:
            return
        self.sel = (self.sel + d) % len(self.rows)
        self.mark()

    def mark(self):
        for i, (w, _a) in enumerate(self.rows):
            (w.add_css_class if i == self.sel else w.remove_css_class)("sel")
        if self.rows:
            w = self.rows[self.sel][0]
            adj = self.results_wrap.get_vadjustment()
            ok, pt = w.compute_point(self.results, __import__("gi").repository.Graphene.Point.zero()) \
                if hasattr(w, "compute_point") else (False, None)
            if ok and adj:
                top, bottom = pt.y, pt.y + w.get_height()
                if top < adj.get_value():
                    adj.set_value(max(0, top - 30))
                elif bottom > adj.get_value() + adj.get_page_size():
                    adj.set_value(bottom - adj.get_page_size() + 8)

    def activate(self):
        if self.rows:
            self.rows[self.sel][1]()

    # ── results ──────────────────────────────────────────────────────────────
    def clear(self):
        c = self.results.get_first_child()
        while c:
            self.results.remove(c)
            c = self.results.get_first_child()
        self.rows = []
        self.sel = 0

    def row(self, img, title, sub, action, close=True, tag=""):
        b = Gtk.Button()
        b.add_css_class("lp-row")
        h = Gtk.Box(spacing=12)
        h.append(img)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        ttl = Gtk.Label(label=title, xalign=0, ellipsize=3)
        ttl.add_css_class("lp-title")
        v.append(ttl)
        if sub:
            sb = Gtk.Label(label=sub, xalign=0, ellipsize=3)
            sb.add_css_class("lp-sub")
            v.append(sb)
        h.append(v)
        if tag:
            tg = Gtk.Label(label=tag, valign=Gtk.Align.CENTER)
            tg.add_css_class("lp-tag")
            h.append(tg)
        b.set_child(h)

        def go(*_):
            if close:
                self.hide()
            action()
        b.connect("clicked", go)
        self.results.append(b)
        self.rows.append((b, go))

    def section(self, text):
        l = Gtk.Label(label=text.upper(), xalign=0)
        l.add_css_class("lp-sec")
        self.results.append(l)

    def refresh(self):
        q = self.entry.get_text().strip()
        self.clear()
        {"search": self.r_search, "apps": self.r_apps, "files": self.r_files,
         "clipboard": self.r_clip, "actions": self.r_actions}[self.mode](q)
        if not self.rows and (q or self.mode in ("clipboard",)):
            if q:
                e = Gtk.Label(label="No results for “%s”" % q)
                e.add_css_class("lp-empty")
                self.results.append(e)
        elif not self.rows and self.mode == "search":
            self.r_home()
        self.results_wrap.set_visible(bool(self.rows) or self.mode == "apps" or bool(q))
        self.count.set_text(f"{len(self.rows)}" if self.rows else "")
        self.mark()

    def r_home(self):
        """Empty search: show recent apps so the palette is useful before typing."""
        recent = system.state_load("recent.json", {}).get("apps", [])
        by_base = {system.desktop_base(a): a for a in self.apps}
        apps = [by_base[r] for r in recent if r in by_base][:5]
        if apps:
            self.section(t("Recent"))
            self.add_app_rows(apps)

    def match_apps(self, q):
        ql = q.lower()
        out = []
        for a in self.apps:
            name = a.get_display_name().lower()
            if name.startswith(ql):
                out.append((0, a))
            elif ql in name or ql in (a.get_generic_name() or "").lower() or ql in (a.get_keywords() and " ".join(a.get_keywords()).lower() or ""):
                out.append((1, a))
        out.sort(key=lambda x: (x[0], x[1].get_display_name().lower()))
        return [a for _s, a in out]

    def add_app_rows(self, apps):
        for a in apps:
            self.row(app_icon(a, 32), a.get_display_name(), app_subtitle(a),
                     lambda a=a: system.launch(a), tag=t("App"))

    def r_search(self, q):
        if not q:
            return
        c = calc(q)
        if c is not None:
            self.row(self.glyph("grid"), c, f"{q} =", lambda: self.copy(c), tag="=")
        apps = self.match_apps(q)[:6]
        if apps:
            self.section(t("Applications"))
            self.add_app_rows(apps)
        files = self.find_files(q, 5)
        if files:
            self.section(t("Files"))
            self.add_file_rows(files)
        acts = [a for a in self.action_list() if q.lower() in a[0].lower() or q.lower() in a[3].lower()]
        if acts:
            self.section(t("Actions"))
            for name, glyph, fn, _en in acts:
                self.row(self.glyph(glyph), name, "", fn, tag=t("Action"))

    def glyph(self, name, color="#c3c2b7"):
        """A flat 32px icon plate used for files, actions and clipboard rows."""
        plate = Gtk.Box()
        plate.add_css_class("sq")
        plate.set_size_request(32, 32)
        plate.set_halign(Gtk.Align.CENTER)
        plate.set_valign(Gtk.Align.CENTER)
        plate.set_overflow(Gtk.Overflow.HIDDEN)
        ic = icons.icon(name, color, 16, 1.9)
        ic.set_halign(Gtk.Align.CENTER)      # centre inside the plate without expanding the row
        ic.set_valign(Gtk.Align.CENTER)
        ic.set_margin_start(8); ic.set_margin_end(8); ic.set_margin_top(8); ic.set_margin_bottom(8)
        plate.append(ic)
        return plate

    def r_apps(self, q):
        apps = self.match_apps(q) if q else self.apps
        grid = Gtk.FlowBox(max_children_per_line=6, min_children_per_line=6, selection_mode=Gtk.SelectionMode.NONE,
                           homogeneous=True, column_spacing=2, row_spacing=2)
        for a in apps:
            b = Gtk.Button()
            b.add_css_class("lp-tile")
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, halign=Gtk.Align.CENTER)
            v.append(app_icon(a, 48))
            l = Gtk.Label(label=a.get_display_name(), ellipsize=3, max_width_chars=11)
            v.append(l)
            if hosted_app_missing(a):
                available = Gtk.Label(label=t("Get in Store"), ellipsize=3, max_width_chars=13)
                available.add_css_class("lp-sub")
                v.append(available)
            b.set_child(v)
            b.connect("clicked", lambda _b, a=a: (self.hide(), system.launch(a)))
            grid.append(b)
            self.rows.append((b, lambda a=a: (self.hide(), system.launch(a))))
        self.results.append(grid)

    def find_files(self, q, n):
        try:
            out = subprocess.run(["find", HOME, "-maxdepth", "4", "-not", "-path", "*/.*", "-iname", f"*{q}*"],
                                 capture_output=True, text=True, timeout=1.0).stdout.splitlines()
        except Exception:  # noqa: BLE001
            out = []
        return out[:n]

    def add_file_rows(self, paths):
        for p in paths:
            isdir = os.path.isdir(p)
            self.row(self.glyph("folder" if isdir else "doc", "#7ab8f5" if isdir else "#c3c2b7"),
                     os.path.basename(p), os.path.dirname(p).replace(HOME, "~"),
                     lambda p=p: system.open_path(p), tag=t("File"))

    def r_files(self, q):
        if q:
            self.add_file_rows(self.find_files(q, 12))
            return
        self.section(t("Home"))
        try:
            entries = sorted(e for e in os.listdir(HOME) if not e.startswith("."))
        except Exception:  # noqa: BLE001
            entries = []
        self.add_file_rows([os.path.join(HOME, e) for e in entries[:14]])

    def r_clip(self, q):
        out = system.run(["cliphist", "list"], timeout=2)
        lines = [l for l in out.splitlines() if l.strip()]
        if q:
            lines = [l for l in lines if q.lower() in l.lower()]
        if not lines:
            e = Gtk.Label(label=t("Clipboard history is empty"))
            e.add_css_class("lp-empty")
            self.results.append(e)
        for l in lines[:14]:
            cid, _, text = l.partition("\t")
            self.row(self.glyph("copy"), text[:80], "", lambda cid=cid: self.paste(cid), tag=t("Clipboard"))

    def paste(self, cid):
        try:
            data = subprocess.run(["cliphist", "decode", cid], capture_output=True, timeout=2).stdout
            subprocess.run(["wl-copy"], input=data, timeout=2)
        except Exception:  # noqa: BLE001
            pass

    def copy(self, text):
        try:
            subprocess.run(["wl-copy"], input=text.encode(), timeout=2)
        except Exception:  # noqa: BLE001
            pass

    def action_list(self):
        """(label, icon, callback, english name for matching)"""
        s = self.shell
        return [(t("Lock Screen"), "lock", lambda: system.spawn(["bastille-lock"]), "Lock Screen"),
                (t("Do Not Disturb"), "moon", lambda: s.toggle_dnd(), "Do Not Disturb"),
                (t("Control Center"), "sliders", lambda: s.toggle("control"), "Control Center"),
                (t("Settings"), "gear", lambda: system.spawn(["bastille-settings"]), "Settings"),
                (t("Language"), "globe", lambda: system.spawn(["bastille-settings", "--page", "language"]), "Language"),
                (t("App Store"), "store", lambda: system.spawn(["bastille-store"]), "App Store"),
                (t("Force Quit…"), "x", lambda: s.show_force_quit(), "Force Quit"),
                (t("Log Out"), "x", lambda: system.quit_window_manager(), "Log Out"),
                (t("Restart"), "restart", lambda: system.power("reboot"), "Restart"),
                (t("Power Off"), "power", lambda: system.power("poweroff"), "Power Off")]

    def r_actions(self, q):
        for name, glyph, fn, en in self.action_list():
            if q.lower() in name.lower() or q.lower() in en.lower():
                self.row(self.glyph(glyph), name, "", fn, tag=t("Action"))
