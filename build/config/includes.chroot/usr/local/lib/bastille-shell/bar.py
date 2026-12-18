"""Top menu bar and bottom dock."""

import threading
import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import GLib, Gtk, Gtk4LayerShell as LS

import icons
import system
from i18n import current, t
from ui import bounce, layer_window  # noqa: F401  (layer_window re-exported for older imports)

DOCK = [("files", "bastille-files"), ("browser", "bastille-browser"), ("terminal", "bastille-terminal"),
        ("communications", "bastille-communications"), ("notes", "bastille-notes"),
        ("calendar", "bastille-calendar"), ("music", "bastille-music"), ("weather", "bastille-weather"),
        ("store", "bastille-store"), ("settings", "bastille-settings")]


def pretty_app(app_id):
    if not app_id:
        return "Desktop"
    known = system.app_name_for(app_id)
    if known:
        return known
    name = app_id.split(".")[-1]
    name = name.replace("bastille-", "").replace("-", " ")
    return name[:1].upper() + name[1:]


class Bar:
    def __init__(self, app, shell):
        self.shell = shell
        self.win = layer_window(app, {LS.Edge.TOP, LS.Edge.LEFT, LS.Edge.RIGHT}, exclusive=28)
        self.win.set_title("Bastille Menu Bar")
        box = Gtk.Box(spacing=2)
        box.add_css_class("bar")

        logo = Gtk.Button()
        logo.add_css_class("barbtn")
        logo.set_child(icons.icon("shield", "#f4f6f5", 15, 2.0))
        logo.set_tooltip_text("Bastille")
        logo.connect("clicked", lambda *_: shell.toggle("apple"))
        box.append(logo)

        self.app_label = Gtk.Label(label="Desktop")
        self.app_label.add_css_class("app")
        self.app_label.set_margin_start(6)
        self.app_label.set_margin_end(10)
        box.append(self.app_label)
        # Keep these compact and functional.  They used to be labels that looked
        # like menu items but swallowed clicks without doing anything.
        for name, action in ((
                ("File", lambda: shell.show_launcher("files")),
                ("Edit", lambda: shell.show_launcher("actions")),
                ("View", lambda: shell.toggle("center")),
                ("Window", lambda: shell.toggle("control")))):
            menu = Gtk.Button(label=name)
            menu.add_css_class("barbtn")
            menu.add_css_class("dim")
            menu.set_margin_start(2)
            menu.set_margin_end(2)
            menu.connect("clicked", lambda _button, action=action: action())
            box.append(menu)

        spacer = Gtk.Box(hexpand=True)
        box.append(spacer)

        self.vpn = icons.icon("vpn", "#f4f6f5", 15)
        self.vpn.set_margin_start(6)
        self.vpn.set_margin_end(6)
        box.append(self.vpn)
        self.vpn.set_visible(False)
        # One tidy group on the right: language · network · battery + control centre.
        group = Gtk.Box(spacing=0)
        group.add_css_class("sysgroup")
        self.lang_btn = Gtk.Button()
        self.lang_btn.add_css_class("barbtn")
        self.lang_lbl = Gtk.Label(label=current().upper())
        self.lang_btn.set_child(self.lang_lbl)
        self.lang_btn.set_tooltip_text(t("Language"))
        self.lang_btn.connect("clicked", lambda *_: system.spawn(["bastille-settings", "--page", "language"]))
        group.append(self.lang_btn)
        group.append(self._vsep())
        # Shortcut into the Network page inside Settings; quick toggles live in the Control Center.
        self.wifi_btn = Gtk.Button()
        self.wifi_btn.add_css_class("barbtn")
        self.wifi_icon = icons.icon("x", "#e6e5e0", 15)
        self.wifi_btn.set_child(self.wifi_icon)
        self.wifi_btn.set_tooltip_text(t("Network settings"))
        self.wifi_btn.connect("clicked", lambda *_: system.spawn(["bastille-settings", "--page", "network"]))
        group.append(self.wifi_btn)
        group.append(self._vsep())
        # Battery and the control-centre toggles stay grouped in one control.
        cc = Gtk.Button()
        cc.add_css_class("barbtn")
        self.cc_inner = Gtk.Box(spacing=6)
        cc.set_child(self.cc_inner)
        cc.connect("clicked", lambda *_: shell.toggle("control"))
        group.append(cc)
        self.cc_btn = cc
        box.append(group)

        self.clock = Gtk.Button()
        self.clock.add_css_class("barbtn")
        self.clock.add_css_class("clockbtn")
        self.clock_lbl = Gtk.Label(label="")
        self.clock.set_child(self.clock_lbl)
        self.clock.connect("clicked", lambda *_: shell.toggle("center"))
        box.append(self.clock)

        self.win.set_child(box)
        self.tick()
        GLib.timeout_add_seconds(1, self.tick)
        self.refresh_status()
        GLib.timeout_add_seconds(15, self.refresh_status)

    @staticmethod
    def _vsep():
        sep = Gtk.Box()
        sep.add_css_class("sep-v")
        return sep

    def status_button(self, box, page, spacing=0):
        """Flat bar button that opens control-centre `page`; returns the inner Box to fill with an icon."""
        inner = Gtk.Box(spacing=spacing)
        b = Gtk.Button()
        b.add_css_class("barbtn")
        b.set_child(inner)
        b.connect("clicked", lambda *_: self.shell.show_control(page))
        box.append(b)
        inner.btn = b
        return inner

    def tick(self):
        c = system.state_load("clock.json", {})
        fmt = ("%a " if c.get("weekday", True) else "") + ("%-d %b" if c.get("day_first", True) else "%b %-d")
        fmt += "  " + (("%H:%M" if c.get("h24", True) else "%-I:%M") + (":%S" if c.get("seconds") else "")
                       + ("" if c.get("h24", True) else " %p"))
        self.clock_lbl.set_text(time.strftime(fmt))
        return True

    def set_focused(self, app_id):
        self.app_label.set_text(pretty_app(app_id) if app_id else "Desktop")

    def refresh_status(self):
        def work():
            net = system.network()
            vol = system.volume()
            bat = system.battery()
            vpn = system.vpn_active()
            bt = system.bt_state()
            GLib.idle_add(self.apply, net, vol, bat, vpn, bt)
        threading.Thread(target=work, daemon=True).start()
        return True

    def apply(self, net, vol, bat, vpn, bt="blocked"):
        def put(box, widget):
            if isinstance(box, Gtk.Button):       # a button holds exactly one child
                box.set_child(widget)
                return
            c = box.get_first_child()
            while c:
                box.remove(c)
                c = box.get_first_child()
            box.append(widget)
        self.vpn.set_visible(vpn)
        net_kind, net_name = net
        glyph = "wifi" if net_kind == "wifi" else "eth" if net_kind == "eth" else "x"
        put(self.wifi_btn, icons.icon(glyph, "#e6e5e0", 15, 1.7))
        if net_kind == "wifi":
            net_tip = f"Wi-Fi · {net_name}" if net_name else "Wi-Fi connected"
        elif net_kind == "eth":
            net_tip = f"Ethernet · {net_name}" if net_name else "Ethernet connected"
        else:
            net_tip = "Not connected · Network settings"
        self.wifi_btn.set_tooltip_text(net_tip)
        c = self.cc_inner.get_first_child()
        while c:
            self.cc_inner.remove(c)
            c = self.cc_inner.get_first_child()
        if bat:
            pct, charging = bat
            row = Gtk.Box(spacing=3)
            if charging:
                row.append(icons.icon("bolt", "#5dd68a", 13, 2.0))
            row.append(Gtk.Label(label=f"{pct}%"))
            self.cc_inner.append(row)
        self.cc_inner.append(icons.icon("controls", "#e6e5e0", 16, 1.7))
        tip = ["Bluetooth " + ("on" if bt == "on" else "off"),
               "Sound muted" if vol[1] else f"Volume {vol[0]}%"]
        if bat:
            tip.append(f"Battery {bat[0]}%" + (" (charging)" if bat[1] else ""))
        self.cc_btn.set_tooltip_text(" · ".join(tip))
        return False


class Dock:
    def __init__(self, app, shell):
        self.shell = shell
        self.win = layer_window(app, {LS.Edge.BOTTOM}, exclusive=80, margins={LS.Edge.BOTTOM: 6})
        self.win.set_title("Bastille Dock")
        self.box = Gtk.Box(spacing=6)
        self.box.add_css_class("dock")
        self.box.set_margin_top(18)       # headroom so hover-zoom and the launch bounce are not clipped
        self.box.set_valign(Gtk.Align.END)
        self.box.set_halign(Gtk.Align.CENTER)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.scroll.set_overlay_scrolling(True)
        try:
            monitors = self.win.get_display().get_monitors()
            monitor = monitors.get_item(0) if monitors.get_n_items() else None
            width = monitor.get_geometry().width if monitor else 1200
        except Exception:
            width = 1200
        self.scroll.set_size_request(max(420, int(width * 0.88)), 80)
        self.scroll.set_child(self.box)
        self.pins = self._load_pins()
        self._signature = None
        self._dots = {}
        self._draw([], [], [])
        self.win.set_child(self.scroll)

    @staticmethod
    def _load_pins():
        saved = system.state_load("dock.json", None)
        if isinstance(saved, dict) and isinstance(saved.get("pinned"), list):
            return list(dict.fromkeys(str(x) for x in saved["pinned"] if isinstance(x, str)))
        return [did for _kind, did in DOCK]

    def _save_pins(self):
        system.state_save("dock.json", {"pinned": self.pins})

    @staticmethod
    def _token(value):
        value = (value or "").strip().lower()
        return value[:-8] if value.endswith(".desktop") else value

    def _match_info(self, win, apps):
        tokens = {self._token(win.get(k, "")) for k in ("app_id", "class", "instance", "sandbox_app_id", "app")}
        tokens.discard("")
        exact = []
        suffix = []
        # Flatpak's sandbox app ID and desktop file ID are the strongest match;
        # StartupWMClass and X11 class cover browsers with non-package app IDs.
        for info in apps:
            base = self._token(system.desktop_base(info))
            if not base:
                continue
            names = {base}
            for getter in ("get_startup_wm_class",):
                try:
                    value = getattr(info, getter)() or ""
                    names.add(self._token(value.rsplit("/", 1)[-1]))
                except Exception:
                    pass
            for key in ("X-Flatpak", "StartupWMClass"):
                try:
                    value = info.get_string(key) or ""
                    names.add(self._token(value))
                except Exception:
                    pass
            names.discard("")
            if tokens & names:
                exact.append(info)
                continue
            # Some Wayland clients use a short app ID while the desktop entry
            # contains its reverse-DNS name. Only accept a unique final component.
            suffixes = {n.rsplit(".", 1)[-1].replace("_", "-") for n in names}
            if any(t.rsplit(".", 1)[-1].replace("_", "-") in suffixes for t in tokens):
                suffix.append(info)
        return exact[0] if exact else (suffix[0] if len(suffix) == 1 else None)

    def _app_name(self, win, info):
        if info:
            return info.get_display_name()
        return pretty_app(win.get("sandbox_app_id") or win.get("app_id") or win.get("class") or win.get("app"))

    def _icon(self, info, fallback, size=48):
        if info:
            kind = icons.system_kind(system.desktop_base(info))
            if kind:
                return icons.tile(kind, size)
        else:
            kind = icons.system_kind(fallback)      # no desktop entry (e.g. a bare foot window): same system tiles
            if kind:
                return icons.tile(kind, size)
        if info:
            try:
                gicon = info.get_icon()
                if gicon:
                    nice = icons.fitted(gicon, size)
                    if nice is not None:
                        return nice
                    image = Gtk.Image.new_from_gicon(gicon)
                    image.set_pixel_size(size)
                    return icons.squircle(image, size)
            except Exception as e:
                system.log(f"dock icon lookup failed for {system.desktop_base(info)}: {e}")
        try:
            theme = Gtk.IconTheme.get_for_display(self.win.get_display())
            for name in (fallback, "application-x-executable"):
                if name and theme.has_icon(name):
                    image = Gtk.Image.new_from_icon_name(name)
                    image.set_pixel_size(size)
                    return icons.squircle(image, size)
        except Exception:
            pass
        return icons.tile("generic", size)

    def _separator(self):
        sep = Gtk.Box()
        sep.add_css_class("dock-sep")
        self.box.append(sep)

    def _popover(self, button, rows):
        pop = Gtk.Popover()
        pop.add_css_class("menu")
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for title, action in rows:
            if title == "—":
                col.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
                continue
            item = Gtk.Button(label=title)
            item.add_css_class("menuitem")
            item.set_halign(Gtk.Align.FILL)
            item.connect("clicked", lambda _b, fn=action, p=pop: (p.popdown(), fn()))
            col.append(item)
        pop.set_child(col)
        pop.set_parent(button)
        pop.connect("closed", lambda p: p.unparent())
        pop.popup()

    def _context(self, button, did, name, windows, pinned):
        rows = []
        if did:
            if pinned:
                rows.append(("Remove from Dock", lambda: self.unpin(did)))
            else:
                rows.append(("Keep in Dock", lambda: self.pin(did)))
        if windows:
            rows.append(("—", lambda: None))
            for win in windows:
                title = (win.get("title") or name).strip() or name
                if len(title) > 38:
                    title = title[:35] + "…"
                state = "Restore · " if win.get("scratchpad") else "Focus · "
                rows.append((state + title, lambda w=win: self.focus(w)))
                if not win.get("scratchpad"):
                    rows.append(("Minimize · " + title, lambda w=win: self.minimize(w)))
        if rows:
            self._popover(button, rows)

    def _button(self, info, name, did, windows, pinned, kind=None, action=None):
        btn = Gtk.Button()
        btn.add_css_class("dockbtn")
        btn.set_tooltip_text(name)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, halign=Gtk.Align.CENTER)
        if kind:
            col.append(icons.tile(kind, 48))
        else:
            app_id = system.desktop_base(info) if info else ""
            if not app_id and windows:
                w = windows[0]          # a window with no desktop entry still tells us what it is
                app_id = (w.get("app_id") or w.get("class") or w.get("app") or "").strip()
            col.append(self._icon(info, app_id or "application-x-executable"))
        dot = Gtk.Box(halign=Gtk.Align.CENTER)
        dot.add_css_class("dot")
        dot.set_opacity(1 if windows else 0)
        col.append(dot)
        btn.set_child(col)
        if action:
            btn.connect("clicked", lambda b, *_: (bounce(b), action()))
        elif kind == "launcher":
            btn.connect("clicked", lambda *_: self.shell.show_launcher("apps"))
        else:
            btn.connect("clicked", lambda b, *_: self.activate(info, windows, b))
            gesture = Gtk.GestureClick()
            gesture.set_button(3)
            gesture.connect("pressed", lambda _g, *_: self._context(btn, did, name, windows, pinned))
            btn.add_controller(gesture)
        self.box.append(btn)
        return btn, dot

    @staticmethod
    def focus(win):
        system.focus_window(win)

    @staticmethod
    def minimize(win):
        system.minimize_window(win)

    def refresh(self, windows):
        apps = system.all_apps()
        pinned_infos = {}
        for info in apps:
            base = system.desktop_base(info)
            if base:
                pinned_infos.setdefault(base, info)

        grouped = {}
        minimized = []
        for win in windows:
            info = self._match_info(win, apps)
            key = system.desktop_base(info) if info else self._token(
                win.get("sandbox_app_id") or win.get("app_id") or win.get("class") or win.get("app"))
            key = key or f"window-{win.get('id', '')}"
            win = dict(win, _did=key, _info=info)
            if win.get("scratchpad"):
                minimized.append(win)
            else:
                grouped.setdefault(key, {"info": info, "name": self._app_name(win, info), "windows": []})["windows"].append(win)

        pinned_set = set(self.pins)
        pinned = []
        for kind, did in DOCK:
            if did in pinned_set:
                info = pinned_infos.get(did)
                if info:
                    pinned.append((did, kind, info, [w for w in grouped.get(did, {}).get("windows", [])]))
        for did in self.pins:
            if did in {d for _k, d in DOCK}:
                continue
            info = pinned_infos.get(did)
            if info:
                pinned.append((did, None, info, grouped.get(did, {}).get("windows", [])))

        open_apps = [(did, data) for did, data in grouped.items() if did not in pinned_set]
        open_apps.sort(key=lambda pair: pair[1]["name"].casefold())
        minimized.sort(key=lambda w: (self._app_name(w, w.get("_info")).casefold(), w.get("title", "").casefold()))
        signature = (tuple((did, tuple(w.get("id") for w in wins)) for did, _kind, _info, wins in pinned),
                     tuple((did, tuple(w.get("id") for w in d["windows"])) for did, d in open_apps),
                     tuple((w.get("id"), w.get("title")) for w in minimized), tuple(self.pins))
        if signature == self._signature:
            return
        self._signature = signature
        self._draw(pinned, open_apps, minimized)

    def activate(self, info, windows, btn=None):
        if windows:
            active = next((w for w in windows if w.get("focused")), windows[0])
            self.focus(active)
            return
        if info:
            if btn:
                bounce(btn)
            system.launch(info)

    def pin(self, did):
        if did and did not in self.pins:
            self.pins.append(did)
            self._save_pins()
            self._signature = None
            self.refresh(system.sway_windows_full())

    def unpin(self, did):
        self.pins = [item for item in self.pins if item != did]
        self._save_pins()
        self._signature = None
        self.refresh(system.sway_windows_full())

    def _draw(self, pinned, open_apps, minimized):
        child = self.box.get_first_child()
        while child:
            following = child.get_next_sibling()
            self.box.remove(child)
            child = following
        self._dots = {}
        for did, kind, info, wins in pinned:
            btn, dot = self._button(info, info.get_display_name(), did, wins, True, kind)
            self._dots[did] = dot
        # Keep the application launcher readily available after pinned apps.
        self._separator()
        self._button(None, "Apps", "", [], False, "launcher")
        if open_apps:
            self._separator()
            for did, data in open_apps:
                btn, _dot = self._button(data["info"], data["name"], did, data["windows"], False)
                self._dots[did] = _dot
        self._separator()
        for win in minimized:
            info = win.get("_info")
            name = self._app_name(win, info)
            title = (win.get("title") or name).strip() or name
            btn, _dot = self._button(info, title, win.get("_did", ""), [win], False)
            btn.add_css_class("dock-minimized")
            btn.connect("clicked", lambda _b, w=win: self.focus(w))
            gesture = Gtk.GestureClick()
            gesture.set_button(3)
            gesture.connect("pressed", lambda _g, _n, _x, _y, b=btn, w=win, nm=name:
                            self._context(b, w.get("_did", ""), nm, [w], w.get("_did") in self.pins))
            btn.add_controller(gesture)
