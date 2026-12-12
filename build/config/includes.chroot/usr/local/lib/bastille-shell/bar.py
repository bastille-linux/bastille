"""Top menu bar and bottom dock."""

import threading
import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import GLib, Gtk, Gtk4LayerShell as LS

import icons
import system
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
        # Give Wi-Fi a direct Bastille control instead of routing users to a
        # terminal-based network utility. The page uses NetworkManager through
        # the shell's own quick controls.
        self.wifi_btn = Gtk.Button()
        self.wifi_btn.add_css_class("barbtn")
        self.wifi_icon = icons.icon("x", "#f4f6f5", 15)
        self.wifi_btn.set_child(self.wifi_icon)
        self.wifi_btn.set_tooltip_text("Network settings")
        self.wifi_btn.connect("clicked", lambda *_: shell.show_control("wifi"))
        box.append(self.wifi_btn)

        # Battery and the control-centre sliders stay grouped in one control.
        cc = Gtk.Button()
        cc.add_css_class("barbtn")
        self.cc_inner = Gtk.Box(spacing=6)
        cc.set_child(self.cc_inner)
        cc.connect("clicked", lambda *_: shell.toggle("control"))
        box.append(cc)
        self.cc_btn = cc

        self.clock = Gtk.Button()
        self.clock.add_css_class("barbtn")
        self.clock_lbl = Gtk.Label(label="")
        self.clock.set_child(self.clock_lbl)
        self.clock.connect("clicked", lambda *_: shell.toggle("center"))
        box.append(self.clock)

        self.win.set_child(box)
        self.tick()
        GLib.timeout_add_seconds(1, self.tick)
        self.refresh_status()
        GLib.timeout_add_seconds(15, self.refresh_status)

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
            c = box.get_first_child()
            while c:
                box.remove(c)
                c = box.get_first_child()
            box.append(widget)
        self.vpn.set_visible(vpn)
        net_kind, net_name = net
        glyph = "wifi" if net_kind == "wifi" else "eth" if net_kind == "eth" else "x"
        put(self.wifi_btn, icons.icon(glyph, "#f4f6f5", 15))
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
        self.cc_inner.append(icons.icon("sliders", "#f4f6f5", 15))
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
        self.box = Gtk.Box(spacing=6)
        self.box.add_css_class("dock")
        self.box.set_margin_top(18)       # headroom so hover-zoom and the launch bounce are not clipped
        self.box.set_valign(Gtk.Align.END)
        self.items = []     # (kind, desktop_id, dot widget)
        for kind, did in DOCK:
            info = system.app_by_id(did + ".desktop")
            if info is None:
                continue
            self._add(kind, did, info.get_display_name(), lambda i=info: system.launch(i))
        sep = Gtk.Box()
        sep.add_css_class("dock-sep")
        self.box.append(sep)
        self._add("launcher", "", "Apps", lambda: shell.show_launcher("apps"), track=False)
        self.win.set_child(self.box)

    def _add(self, kind, did, name, action, track=True):
        btn = Gtk.Button()
        btn.add_css_class("dockbtn")
        btn.set_tooltip_text(name)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, halign=Gtk.Align.CENTER)
        col.append(icons.tile(kind, 50))
        dot = Gtk.Box(halign=Gtk.Align.CENTER)
        dot.add_css_class("dot")
        dot.set_opacity(0)
        col.append(dot)
        btn.set_child(col)
        btn.connect("clicked", lambda b, *_: self.click(did, action, track, b))
        self.box.append(btn)
        if track:
            self.items.append((did, dot))

    def click(self, did, action, track, btn=None):
        if track:
            wins = [w for w in system.sway_windows() if self.match(w[0], did)]
            if wins:
                system.sway_msg(f'[con_id={wins[0][3]}]', "focus")
                return
            if btn is not None:
                bounce(btn)
        action()

    @staticmethod
    def match(win_app, did):
        w = (win_app or "").lower()
        base = did.replace("bastille-", "")
        return w == did or w.endswith("." + base) or w == base or w == "bastille-" + base

    def refresh(self, windows):
        for did, dot in self.items:
            dot.set_opacity(1 if any(self.match(w[0], did) for w in windows) else 0)
