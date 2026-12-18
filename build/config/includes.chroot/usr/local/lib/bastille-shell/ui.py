"""Shared shell UI primitives: layer-shell windows, animated click-away overlays, dialogs."""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as LS

import icons

ALL_EDGES = {LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT}
CLOSE_MS = 150


def layer_window(app, edge_anchors, layer=LS.Layer.TOP, exclusive=0, kb=LS.KeyboardMode.NONE, margins=None):
    win = Gtk.Window(application=app)
    win.add_css_class("shell")
    win.set_decorated(False)
    display = Gdk.Display.get_default()
    backend = display.get_name().lower() if display else ""
    # Gtk4LayerShell is Wayland-only. On i3/Window Maker, keep the same panel
    # widgets as ordinary undecorated windows rather than failing to start.
    if not backend.startswith("wayland"):
        try:
            monitors = display.get_monitors() if display else None
            monitor = monitors.get_item(0) if monitors and monitors.get_n_items() else None
            geometry = monitor.get_geometry() if monitor else None
            width, height = (geometry.width, geometry.height) if geometry else (1280, 800)
        except Exception:
            width, height = 1280, 800
        try:
            win.set_keep_above(True)
        except Exception:
            pass
        win.set_resizable(False)
        try:
            win.set_type_hint(Gdk.WindowTypeHint.DOCK)
            win.set_skip_taskbar_hint(True)
            win.set_skip_pager_hint(True)
        except Exception:
            pass
        if edge_anchors == ALL_EDGES:
            win.set_default_size(width, height)
            win.set_halign(Gtk.Align.FILL)
            win.set_valign(Gtk.Align.FILL)
            return win
        if LS.Edge.TOP in edge_anchors:
            win.set_halign(Gtk.Align.FILL)
            win.set_valign(Gtk.Align.START)
            win.set_hexpand(True)
            win.set_default_size(width, max(28, exclusive))
        elif LS.Edge.BOTTOM in edge_anchors:
            win.set_halign(Gtk.Align.CENTER)
            win.set_valign(Gtk.Align.END)
            win.set_default_size(int(width * 0.88), 80)
        return win
    LS.init_for_window(win)
    LS.set_layer(win, layer)
    for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
        LS.set_anchor(win, edge, edge in edge_anchors)
    for edge, m in (margins or {}).items():
        LS.set_margin(win, edge, m)
    if exclusive:
        LS.set_exclusive_zone(win, exclusive)
    LS.set_keyboard_mode(win, kb)
    return win


def positioned_window(app, x, y, width, height, layer=LS.Layer.TOP, title="Bastille Sector"):
    """A free-floating panel at an explicit pixel position (x, y from the primary
    monitor's top-left corner) and an explicit size. Used by Shell Studio sectors,
    which — unlike the bar and dock — are not anchored to a single screen edge.

    True arbitrary placement needs Wayland layer-shell, where the surface is
    anchored top-left and nudged into place with margins. Under an X11 window
    manager this falls back to the nearest screen corner, reusing the same
    DOCK-hint technique as the bar/dock in `layer_window` above: the sector still
    appears, at the right size, but may not sit at the exact pixel position
    requested, and a tiling X11 window manager may still need a floating rule for
    its title to keep it from being tiled like an ordinary window.
    """
    win = Gtk.Window(application=app)
    win.add_css_class("shell")
    win.add_css_class("sector")
    win.set_title(title)
    win.set_decorated(False)
    win.set_default_size(max(1, int(width)), max(1, int(height)))
    display = Gdk.Display.get_default()
    backend = display.get_name().lower() if display else ""
    if not backend.startswith("wayland"):
        try:
            win.set_keep_above(True)
        except Exception:
            pass
        win.set_resizable(False)
        try:
            win.set_type_hint(Gdk.WindowTypeHint.DOCK)
            win.set_skip_taskbar_hint(True)
            win.set_skip_pager_hint(True)
        except Exception:
            pass
        try:
            monitors = display.get_monitors() if display else None
            monitor = monitors.get_item(0) if monitors and monitors.get_n_items() else None
            geometry = monitor.get_geometry() if monitor else None
            mon_w, mon_h = (geometry.width, geometry.height) if geometry else (1280, 800)
        except Exception:
            mon_w, mon_h = 1280, 800
        win.set_halign(Gtk.Align.START if x < mon_w / 2 else Gtk.Align.END)
        win.set_valign(Gtk.Align.START if y < mon_h / 2 else Gtk.Align.END)
        return win
    LS.init_for_window(win)
    LS.set_layer(win, layer)
    for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
        LS.set_anchor(win, edge, edge in (LS.Edge.TOP, LS.Edge.LEFT))
    LS.set_margin(win, LS.Edge.TOP, max(0, int(y)))
    LS.set_margin(win, LS.Edge.LEFT, max(0, int(x)))
    LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
    return win


def clear_children(box):
    c = box.get_first_child()
    while c:
        box.remove(c)
        c = box.get_first_child()


def lab(text, *classes, xalign=0.0, **kw):
    l = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in classes:
        l.add_css_class(c)
    return l


def button(child=None, *classes, on_click=None, **kw):
    b = Gtk.Button(**kw)
    for c in classes:
        b.add_css_class(c)
    if child is not None:
        b.set_child(child)
    if on_click:
        b.connect("clicked", lambda *_: on_click())
    return b


def pill(text, *classes, on_click=None):
    b = Gtk.Button(label=text)
    b.add_css_class("pill")
    for c in classes:
        b.add_css_class(c)
    if on_click:
        b.connect("clicked", lambda *_: on_click())
    return b


def bounce(widget, ms=700):
    """Play the dock-style launch bounce once."""
    widget.add_css_class("bounce")
    GLib.timeout_add(ms, lambda: (widget.remove_css_class("bounce"), False)[1])


class Overlay:
    """Full-screen click-away layer with one animated panel.

    The panel and the click-away backdrop are *siblings* in a Gtk.Overlay, so a
    click on the panel can never reach the backdrop — buttons inside the panel
    always work, whatever gestures they or their parents use.
    """

    def __init__(self, app, panel, halign, valign, margins, on_hide=None, dim=False):
        self.win = layer_window(app, ALL_EDGES, layer=LS.Layer.OVERLAY, kb=LS.KeyboardMode.EXCLUSIVE, exclusive=-1)
        self.win.add_css_class("catcher")
        if dim:
            self.win.add_css_class("dim")
        self.on_hide = on_hide
        self.panel = panel
        self._tok = 0
        self._closing = False

        root = Gtk.Overlay()
        backdrop = Gtk.Box(hexpand=True, vexpand=True)
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_: self.hide())
        backdrop.add_controller(click)
        root.set_child(backdrop)

        panel.set_halign(halign)
        panel.set_valign(valign)
        panel.set_margin_top(margins[0])
        panel.set_margin_end(margins[1])
        panel.set_margin_bottom(margins[2])
        panel.set_margin_start(margins[3])
        root.add_overlay(panel)
        self.win.set_child(root)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.win.add_controller(keys)

    def _on_key(self, _c, keyval, *_):
        if keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def visible(self):
        return self.win.get_visible() and not self._closing

    def show(self):
        self._tok += 1
        self._closing = False
        self.panel.remove_css_class("closing")
        self.panel.remove_css_class("popin")
        self.win.present()

    def hide(self):
        # No fade-out: animating a translucent layer is the most expensive thing the shell used to do
        # on software-rendered machines. Closing is instant.
        if self.win.get_visible():
            self.hide_now()

    def hide_now(self):
        self._tok += 1
        self._finish(self._tok)

    def _finish(self, tok):
        if tok != self._tok:
            return False        # re-opened while the fade-out was running
        self._closing = False
        self.win.set_visible(False)
        self.panel.remove_css_class("closing")
        self.panel.remove_css_class("popin")
        if self.on_hide:
            self.on_hide()
        return False


class Dialog:
    """Centered modal card (confirmations, About, Force Quit). Reuses one Overlay."""

    def __init__(self, app):
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.card.add_css_class("dialog")
        self.card.set_size_request(380, -1)
        self.overlay = Overlay(app, self.card, Gtk.Align.CENTER, Gtk.Align.CENTER, (0, 0, 0, 0), dim=True)

    def visible(self):
        return self.overlay.visible()

    def hide(self):
        self.overlay.hide()

    def _reset(self, width=380):
        clear_children(self.card)
        self.card.set_size_request(width, -1)

    def _buttons(self, row_items):
        row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        for it in row_items:
            row.append(it)
        self.card.append(row)

    def confirm(self, title, body, label, action, destructive=False, glyph="power"):
        self._reset()
        head = Gtk.Box(spacing=14)
        head.append(icons.icon(glyph, "#f4f6f5", 30, 1.8))
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        v.append(lab(title, "title", wrap=True))
        v.append(lab(body, "dim", wrap=True, max_width_chars=38))
        head.append(v)
        self.card.append(head)
        self._buttons([
            pill("Cancel", on_click=self.hide),
            pill(label, "danger" if destructive else "pri",
                 on_click=lambda: (self.hide(), GLib.idle_add(lambda: (action(), False)[1]))),
        ])
        self.overlay.show()

    def content(self, widget, buttons=(), width=380):
        self._reset(width)
        self.card.append(widget)
        if buttons:
            self._buttons(buttons)
        self.overlay.show()
