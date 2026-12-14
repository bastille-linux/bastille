"""Bastille app design kit — the flat dark "Settings" look shared by Bastille apps.

Palette and metrics follow the Settings mockup: near-black surfaces, 8px cards,
icon-chip rows, uppercase section titles, status badges, blue accent.

    import bdesign
    bdesign.install()                    # once the Gtk display exists
    bdesign.enable_maximize(window)      # double-click the top bar to fill the screen
"""

import json
import os
import subprocess
import threading

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, GLib, Gtk

try:
    import icons
except ImportError:  # pragma: no cover - icons live beside this module
    icons = None

# tone -> (chip background, glyph colour)
TONES = {
    "gn": ("rgba(0,147,0,0.12)", "#3fb950"),
    "bl": ("rgba(42,120,214,0.14)", "#6aa8f0"),
    "am": ("rgba(250,178,25,0.12)", "#fab219"),
    "rd": ("rgba(208,59,59,0.12)", "#f47070"),
    "pu": ("rgba(147,51,234,0.16)", "#b57bff"),
    "":   ("rgba(255,255,255,0.06)", "#a9a79f"),
}

CSS = """
window.b2, window.b2.background, window.bapp.b2 { background: #0b0b0b; color: #f0efec; }
.b2 label { color: #f0efec; }
.b2 .muted, .b2 .dim, .b2 .dim-label { color: #898781; }
.b2 headerbar { background: #151515; border-bottom: 1px solid rgba(255,255,255,0.10);
                box-shadow: none; min-height: 40px; color: #898781; }
.b2 .b2-titlebar { background: #151515; border-bottom: 1px solid rgba(255,255,255,0.10); min-height: 40px; }
.b2 .b2-title { font-size: 13px; font-weight: 500; color: #898781; }

.b2 windowcontrols { padding: 0; }
.b2 windowcontrols > button, .b2 windowcontrols button.titlebutton {
    min-width: 12px; min-height: 12px; padding: 0; margin: 0 4px; border-radius: 50%;
    background-image: none; border: 1px solid rgba(0,0,0,0.25); box-shadow: none; outline: none; }
.b2 windowcontrols > button > image, .b2 windowcontrols button.titlebutton > image {
    opacity: 0; -gtk-icon-size: 8px; min-width: 0; min-height: 0; margin: 0; padding: 0; }
.b2 windowcontrols > button.close { background: #ff5f57; }
.b2 windowcontrols > button.minimize { background: #febc2e; }
.b2 windowcontrols > button.maximize { background: #28c840; }

.b2-nav { background: #151515; border-right: 1px solid rgba(255,255,255,0.10); padding: 10px 8px; }
.b2-nav scrolledwindow, .b2-nav viewport, .b2-nav list { background: transparent; }
.b2-search { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10); border-radius: 6px;
             min-height: 30px; box-shadow: none; color: #f0efec; }
.b2-navlabel { font-size: 10px; font-weight: 600; letter-spacing: 0.06em; color: #898781;
               padding: 12px 8px 4px 8px; }
.b2-navitem { border-radius: 8px; padding: 0; margin: 1px 0; background: transparent; }
.b2-navitem:hover { background: #1a1a19; }
.b2-navitem:selected, .b2-navitem.active { background: rgba(42,120,214,0.14); }
.b2-navitem label { font-size: 13px; color: #c3c2b7; }
.b2-navitem:selected label { color: #f0efec; }

.b2-panel { background: #0b0b0b; }
/* pages still on libadwaita widgets get the same flat cards/rows/labels as the design kit */
.b2-panel preferencespage, .b2-panel scrolledwindow, .b2-panel viewport { background: transparent; }
.b2-panel preferencesgroup > box > box > label.title, .b2-panel preferencesgroup > box > label.title,
.b2-panel preferencesgroup .heading { font-size: 11px; font-weight: 600; letter-spacing: 0.06em; color: #898781; }
.b2-panel preferencesgroup .description, .b2-panel preferencesgroup > box > box > label.description { font-size: 12px; color: #898781; }
.b2-panel list.boxed-list, .b2-panel .boxed-list { background: #151515; border: 1px solid rgba(255,255,255,0.10);
    border-radius: 8px; box-shadow: none; }
.b2-panel list.boxed-list > row, .b2-panel .boxed-list > row { background: transparent; min-height: 52px;
    border-bottom: 1px solid rgba(255,255,255,0.10); box-shadow: none; }
.b2-panel list.boxed-list > row:last-child { border-bottom: none; }
.b2-panel list.boxed-list > row:hover { background: #1a1a19; }
.b2-panel row label.title { font-size: 13px; font-weight: 500; color: #f0efec; }
.b2-panel row label.subtitle { font-size: 11px; color: #898781; }
.b2-panel switch { background: #1e1e1d; border: 1px solid rgba(255,255,255,0.10); border-radius: 11px; min-width: 38px; min-height: 22px; }
.b2-panel switch:checked { background: #009300; border-color: #009300; }
.b2-panel switch slider { background: #ffffff; border-radius: 8px; min-width: 16px; min-height: 16px; margin: 2px; box-shadow: none; }
.b2-panel button { box-shadow: none; background-image: none; border-radius: 6px; background: #1a1a19; color: #f0efec;
    border: 1px solid rgba(255,255,255,0.10); min-height: 28px; padding: 0 14px; font-size: 13px; }
.b2-panel button:hover { background: #222221; }
.b2-panel button.suggested-action { background: #2a78d6; border-color: #2a78d6; color: #fff; }
.b2-panel button.destructive-action { background: rgba(208,59,59,0.14); border-color: rgba(208,59,59,0.30); color: #f47070; }
.b2-panel entry, .b2-panel row.entry, .b2-panel spinbutton { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10);
    border-radius: 6px; color: #f0efec; box-shadow: none; min-height: 30px; }
.b2-panel textview, .b2-panel textview text { background: #0f0f0f; color: #d6d5cf; }
.b2-panel stackswitcher.b2-seg { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; padding: 2px; }
.b2-panel stackswitcher.b2-seg button { border: none; background: transparent; border-radius: 6px; min-height: 24px; padding: 0 22px;
    color: #898781; font-weight: 600; }
.b2-panel stackswitcher.b2-seg button:checked { background: #2a2a29; color: #f0efec; }
.b2-panel-header { padding: 20px 0 16px 0; border-bottom: 1px solid rgba(255,255,255,0.10); }
.b2-panel-title { font-size: 18px; font-weight: 600; color: #f0efec; }
.b2-panel-sub { font-size: 12px; color: #898781; }
.b2-section-title { font-size: 11px; font-weight: 600; letter-spacing: 0.06em; color: #898781; }
.b2-editor-toolbar { background: #151515; border-bottom: 1px solid rgba(255,255,255,0.10); min-height: 38px; }
.b2 button.b2-tool-button { background: transparent; border: 1px solid transparent; border-radius: 5px;
                             min-height: 27px; padding: 0 8px; color: #c3c2b7; font-size: 11px; }
.b2 button.b2-tool-button:hover { background: #1e1e1d; border-color: rgba(255,255,255,0.10); }
.b2-editor-body { background: #0b0b0b; }
.b2-editor-sidebar, .b2-slides-panel { background: #151515; border-right: 1px solid rgba(255,255,255,0.10); padding: 8px; }
.b2-note-list-pane { background: #0b0b0b; border-right: 1px solid rgba(255,255,255,0.10); }
.b2-note-list row { border-bottom: 1px solid rgba(255,255,255,0.08); }
.b2-note-list row:selected { background: rgba(42,120,214,0.14); }
.b2-note-row { padding: 2px 0; }
.b2-note-title { color: #f0efec; font-size: 12px; font-weight: 600; }
.b2-note-preview { color: #898781; font-size: 10px; }
.b2-note-encrypted { color: #3fb950; }
.b2-outline row { background: transparent; border-radius: 5px; }
.b2-outline row:hover { background: #1e1e1d; }
.b2-doc-canvas { background: #0b0b0b; padding: 24px; }
.b2-doc-encryption { color: #7dcf93; font-size: 11px; background: rgba(42,120,214,0.08);
                      border-left: 3px solid #2a78d6; padding: 8px 12px; }
.b2-doc-title { background: transparent; border: none; box-shadow: none; font-size: 24px; font-weight: 700;
                color: #f0efec; }
.b2-doc-meta { color: #898781; font-size: 11px; }
.b2-doc-page { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 6px;
               min-width: 700px; min-height: 450px; padding: 12px; }
.b2-doc-editor, .b2-doc-editor text { background: transparent; color: #c3c2b7; font-size: 13px; }
.b2-doc-saved { color: #898781; font-size: 11px; }
.b2-doc-saved.saved { color: #3fb950; }
.b2-formula-bar { background: #151515; border-bottom: 1px solid rgba(255,255,255,0.10); padding: 4px; }
.b2-cell-ref { background: #1e1e1d; border: 1px solid rgba(255,255,255,0.12); padding: 3px 8px; color: #c3c2b7; }
.b2-sheet-grid { background: #0b0b0b; }
.b2-grid-header { background: #151515; color: #c3c2b7; border: 1px solid rgba(255,255,255,0.10);
                   min-width: 105px; min-height: 28px; font-size: 10px; font-weight: 600; }
.b2-row-number { background: #151515; color: #898781; border: 1px solid rgba(255,255,255,0.10);
                 min-width: 36px; min-height: 28px; font-size: 10px; }
.b2-grid-cell { background: #0b0b0b; border: 1px solid rgba(255,255,255,0.08); border-radius: 0;
                min-width: 105px; min-height: 27px; padding: 0 6px; color: #c3c2b7; font-size: 11px; }
.b2-grid-cell:focus { background: rgba(42,120,214,0.10); border-color: #2a78d6; }
.b2-grid-cell.b2-selected-column { background: rgba(42,120,214,0.045); }
.b2-grid-cell.b2-selected-cell { border: 2px solid #2a78d6; background: rgba(42,120,214,0.08); }
.b2-grid-cell.b2-cve-id { color: #6aa8f0; }
.b2-grid-cell.b2-status-patched { color: #3fb950; background: rgba(0,147,0,0.09); }
.b2-grid-cell.b2-status-open { color: #fab219; background: rgba(250,178,25,0.09); }
.b2-grid-cell.b2-auto-ok { color: #3fb950; }
.b2-grid-cell.b2-auto-warn { color: #fab219; }
.b2-grid-cell.b2-severity-critical { color: #f47070; background: rgba(208,59,59,0.13); }
.b2-grid-cell.b2-severity-high { color: #fab219; background: rgba(250,178,25,0.10); }
.b2-grid-cell.b2-severity-medium { color: #6aa8f0; background: rgba(42,120,214,0.10); }
.b2-grid-cell.b2-severity-low { color: #898781; }
.b2-sheet-tabs { background: #151515; border-top: 1px solid rgba(255,255,255,0.10); }
.b2 button.b2-sheet-tab { background: transparent; border-radius: 4px 4px 0 0; padding: 4px 12px;
                          color: #898781; font-size: 11px; }
.b2 button.b2-sheet-tab:checked { background: #0b0b0b; color: #f0efec; border-top: 2px solid #2a78d6; }
.b2-slide-area { background: #0b0b0b; }
.b2-slide-canvas { background: #0d1117; border: 1px solid rgba(255,255,255,0.12); border-radius: 4px; padding: 30px; }
.b2-slide-canvas.theme-green { background: #101820; }
.b2-slide-canvas.theme-purple { background: #1b1524; }
.b2-slide-label { color: #6aa8f0; font-size: 11px; font-weight: 600; }
.b2-slide-title { background: transparent; border: none; box-shadow: none; color: #f0efec; font-size: 28px; font-weight: 700; }
.b2-slide-subtitle { background: transparent; border: none; box-shadow: none; color: #c3c2b7; font-size: 13px; }
.b2-slide-bullets, .b2-slide-bullets text { background: transparent; color: #c3c2b7; font-size: 13px; }
.b2-slide-shape { background: #2a78d6; border-radius: 4px; }
.b2-slide-properties { background: #151515; border-left: 1px solid rgba(255,255,255,0.10); padding: 14px; }
.b2-property-row { padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.07); color: #898781; font-size: 11px; }
.b2-color-swatch { background: #2a78d6; border-radius: 3px; }
.b2-slide-thumb { background: #0d1117; border: 1px solid rgba(255,255,255,0.10); border-radius: 5px;
                  min-height: 84px; padding: 6px; }
.b2-slide-thumb.active { border: 2px solid #2a78d6; }
.b2-slide-thumb-title { color: #f0efec; font-size: 11px; }
.b2-slide-number { color: #898781; font-size: 9px; }
.b2-calendar-day { color: #c3c2b7; font-size: 11px; }
.b2-calendar-time { color: #898781; font-size: 10px; padding: 6px 6px 0 0; }
.b2-calendar-hour { min-width: 76px; border-top: 1px solid rgba(255,255,255,0.10); padding: 2px; }
.b2-calendar-hour.today { background: rgba(42,120,214,0.035); }
.b2 button.b2-calendar-event { background: rgba(42,120,214,0.18); border: 1px solid rgba(42,120,214,0.55);
                               border-radius: 5px; padding: 3px 4px; min-height: 36px;
                               color: #f0efec; font-size: 10px; }
.b2 button.b2-calendar-event:hover { background: rgba(42,120,214,0.30); }
.b2 button.b2-view-toggle { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10);
                             border-radius: 5px; padding: 2px 9px; min-height: 24px; font-size: 10px; }
.b2 button.b2-view-toggle:checked { background: rgba(42,120,214,0.28); border-color: rgba(42,120,214,0.6); }

.b2-card { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; }
.b2-row { padding: 11px 14px; border-bottom: 1px solid rgba(255,255,255,0.10); }
.b2-row:last-child { border-bottom: none; }
.b2-row.click:hover { background: #1a1a19; }
.b2-chip { border-radius: 6px; min-width: 28px; min-height: 28px; }
.chip-gn { background: rgba(0,147,0,0.12); } .chip-bl { background: rgba(42,120,214,0.14); }
.chip-am { background: rgba(250,178,25,0.12); } .chip-rd { background: rgba(208,59,59,0.12); }
.chip-pu { background: rgba(147,51,234,0.16); } .chip-n { background: rgba(255,255,255,0.06); }
.b2-label { font-size: 13px; color: #f0efec; }
.b2-desc { font-size: 11px; color: #898781; }
.b2-mono { font-family: monospace; }

.b2-badge { font-size: 10px; font-weight: 600; padding: 2px 7px; border-radius: 4px; }
.b2-badge.ok   { background: rgba(0,147,0,0.14);    color: #3fb950; border: 1px solid rgba(0,147,0,0.25); }
.b2-badge.warn { background: rgba(250,178,25,0.14); color: #fab219; border: 1px solid rgba(250,178,25,0.25); }
.b2-badge.off  { background: rgba(255,255,255,0.07); color: #898781; border: 1px solid rgba(255,255,255,0.10); }
.b2-badge.crit { background: rgba(208,59,59,0.14);  color: #f47070; border: 1px solid rgba(208,59,59,0.30); }
.b2-badge.run  { background: rgba(42,120,214,0.14); color: #6aa8f0; border: 1px solid rgba(42,120,214,0.30); }

.b2 switch { background: #1e1e1d; border: 1px solid rgba(255,255,255,0.10); border-radius: 11px;
             min-width: 40px; min-height: 22px; box-shadow: none; outline: none; }
.b2 switch:checked { background: #009300; border-color: #009300; }
.b2 switch slider { background: #ffffff; border-radius: 8px; min-width: 16px; min-height: 16px;
                    margin: 2px; border: none; box-shadow: none; }

.b2 button.b2-btn { min-height: 28px; padding: 0 14px; border-radius: 6px; background: #1a1a19;
                    border: 1px solid rgba(255,255,255,0.10); color: #f0efec; font-size: 12px;
                    font-weight: 500; box-shadow: none; background-image: none; }
.b2 button.b2-btn:hover { background: #222221; }
.b2 button.b2-btn.pri { background: #2a78d6; border-color: #2a78d6; color: #ffffff; }
.b2 button.b2-btn.pri:hover { background: #3385e3; }
.b2 button.b2-btn.dng { background: rgba(208,59,59,0.14); border-color: rgba(208,59,59,0.30); color: #f47070; }
.b2 button.b2-btn:disabled { opacity: 0.45; }

.b2 dropdown > button, .b2 dropdown button.toggle { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10);
                                                    border-radius: 6px; min-height: 28px; box-shadow: none;
                                                    background-image: none; color: #f0efec; font-size: 12px; }
.b2 entry, .b2 passwordentry, .b2 spinbutton { background: #1a1a19; color: #f0efec; border-radius: 6px;
                                                border: 1px solid rgba(255,255,255,0.10); box-shadow: none;
                                                min-height: 28px; }
.b2 entry:focus-within { border-color: #2a78d6; }
.b2 scale trough { background: #1e1e1d; border-radius: 4px; min-height: 6px; }
.b2 scale highlight { background: #2a78d6; border-radius: 4px; }
.b2 scale slider { background: #ffffff; min-width: 16px; min-height: 16px; border-radius: 8px; box-shadow: none; }
.b2 progressbar trough { background: #1e1e1d; border-radius: 4px; min-height: 6px; }
.b2 progressbar progress { background: #2a78d6; border-radius: 4px; min-height: 6px; }
.b2 textview, .b2 textview text { background: #1a1a19; color: #f0efec; font-family: monospace; font-size: 12px; }
.b2 scrolledwindow, .b2 viewport { background: transparent; }

/* libadwaita pages that have not been rebuilt yet pick up the same card look */
.b2 list.boxed-list, .b2 .boxed-list, .b2 list.card { background: #151515; border-radius: 8px;
                                                        border: 1px solid rgba(255,255,255,0.10); box-shadow: none; }
.b2 list.boxed-list > row { background: transparent; }
.b2 list.boxed-list > row:not(:last-child) { border-bottom: 1px solid rgba(255,255,255,0.10); }
.b2 preferencesgroup > box > label.heading { font-size: 11px; font-weight: 600; letter-spacing: 0.06em;
                                              color: #898781; }
.b2 row.activatable:hover { background: #1a1a19; }

/* ── libadwaita apps (Mail, Calendar, Notes, Messages, Music, Weather, Maps, Office launchers) ── */
.badw navigation-view, .badw .sidebar-pane, .badw .content-pane, .badw toolbarview, .badw .view, .badw stack { background: #0b0b0b; }
.badw .sidebar-pane { background: #151515; border-right: 1px solid rgba(255,255,255,0.10); }
.badw list.navigation-sidebar, .badw .navigation-sidebar { background: transparent; padding: 6px 8px; }
.badw .navigation-sidebar > row, .badw list.navigation-sidebar > row { border-radius: 8px; margin: 1px 0; padding: 3px 4px; background: transparent; }
.badw .navigation-sidebar > row:hover { background: #1a1a19; }
.badw .navigation-sidebar > row:selected, .badw .navigation-sidebar > row:selected:hover { background: rgba(42,120,214,0.14); color: #f0efec; }
.badw row, .badw row.activatable { background: transparent; color: #f0efec; }
.badw row .title, .badw row .heading { color: #f0efec; font-size: 13px; font-weight: 500; }
.badw row .subtitle { color: #898781; font-size: 11px; }
.badw list { background: transparent; }
.badw list > row { border-bottom: 1px solid rgba(255,255,255,0.06); }
.badw list > row:last-child { border-bottom: none; }
.badw list > row:selected { background: rgba(42,120,214,0.14); }
.badw .card { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; box-shadow: none; }
.badw .card.accent, .badw .accent { color: #6aa8f0; }
.badw .title-1, .badw .title-2, .badw .title-3, .badw .title-4, .badw .heading { color: #f0efec; font-weight: 600; }
.badw .caption, .badw .caption-heading { color: #898781; font-size: 11px; }
.badw button { box-shadow: none; background-image: none; border-radius: 6px; min-height: 28px; padding: 0 12px;
             background: #1a1a19; border: 1px solid rgba(255,255,255,0.10); color: #f0efec; font-size: 12px; font-weight: 500; }
.badw button:hover { background: #222221; }
.badw button.flat, .badw button.image-button.flat { background: transparent; border-color: transparent; }
.badw button.flat:hover { background: #1a1a19; }
.badw button.suggested-action { background: #2a78d6; border-color: #2a78d6; color: #fff; }
.badw button.suggested-action:hover { background: #3385e3; }
.badw button.destructive-action { background: rgba(208,59,59,0.14); border-color: rgba(208,59,59,0.30); color: #f47070; }
.badw button.circular { border-radius: 50%; min-width: 28px; padding: 0; }
.badw windowcontrols > button, .badw windowcontrols button.titlebutton { min-height: 12px; padding: 0; }
.badw searchentry, .badw entry, .badw .search { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10); border-radius: 6px; color: #f0efec; box-shadow: none; }
.badw popover > contents, .badw popover.menu > contents { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; color: #f0efec; }
.badw modelbutton:hover { background: #1a1a19; }
.badw calendar { background: #151515; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; color: #f0efec; padding: 6px; }
.badw calendar:selected { background: #2a78d6; color: #fff; border-radius: 6px; }
.badw calendar.header, .badw calendar > header { background: transparent; }
.badw separator { background: rgba(255,255,255,0.10); min-height: 1px; min-width: 1px; }
.badw tabbar, .badw tabbar tabbox { background: #151515; }
.badw scrollbar slider { background: rgba(255,255,255,0.18); border-radius: 6px; min-width: 6px; min-height: 6px; }
.badw statuspage > scrolledwindow > viewport > box > .title { color: #f0efec; }
.badw listview, .badw columnview, .badw gridview { background: transparent; color: #f0efec; }
.badw listview > row:selected { background: rgba(42,120,214,0.14); }
.badw .toolbar, .badw actionbar > revealer > box { background: #151515; border-top: 1px solid rgba(255,255,255,0.10); }
.badw infobar, .badw banner { background: #151515; color: #f0efec; }
"""

_installed = False


def apply(win):
    """One call that gives any Adw/Gtk app window the Bastille Settings look.

        import bdesign; bdesign.apply(self)      # in the window's __init__
    """
    try:
        import gi
        gi.require_version('Adw', '1')
        from gi.repository import Adw
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    except Exception:  # noqa: BLE001
        pass
    install()
    win.add_css_class("bapp")
    win.add_css_class("b2")
    win.add_css_class("badw")
    enable_maximize(win)


def install():
    """Load the design kit stylesheet (idempotent) and force the dark scheme."""
    global _installed
    if _installed:
        return
    css = Gtk.CssProvider()
    try:
        css.load_from_string(CSS)
    except AttributeError:
        css.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                              Gtk.STYLE_PROVIDER_PRIORITY_USER + 10)
    _installed = True


# ── widgets ───────────────────────────────────────────────────────────────────

def label(text, *classes, wrap=False, xalign=0.0):
    l = Gtk.Label(label=text, xalign=xalign, wrap=wrap)
    for c in classes:
        l.add_css_class(c)
    return l


def badge(text, kind="off"):
    b = Gtk.Label(label=text)
    b.add_css_class("b2-badge")
    b.add_css_class(kind)
    b.set_valign(Gtk.Align.CENTER)
    return b


def button(text, on_click=None, kind=""):
    b = Gtk.Button(label=text)
    b.add_css_class("b2-btn")
    if kind:
        b.add_css_class(kind)
    b.set_valign(Gtk.Align.CENTER)
    if on_click:
        b.connect("clicked", lambda *_: on_click())
    return b


def toggle(active=False, on_change=None):
    sw = Gtk.Switch()
    sw.set_valign(Gtk.Align.CENTER)
    sw.set_active(bool(active))
    if on_change:
        sw.connect("state-set", lambda s, state: (on_change(state), False)[1])
    return sw


def select(options, active=0, on_change=None):
    dd = Gtk.DropDown.new_from_strings(list(options))
    dd.set_selected(max(0, min(active, len(options) - 1)))
    dd.set_valign(Gtk.Align.CENTER)
    if on_change:
        dd.connect("notify::selected", lambda d, _p: on_change(d.get_selected()))
    return dd


def slider(value, lo=0, hi=100, on_change=None, width=180):
    sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
    sc.set_value(value)
    sc.set_draw_value(False)
    sc.set_size_request(width, -1)
    sc.set_valign(Gtk.Align.CENTER)
    if on_change:
        sc.connect("value-changed", lambda s: on_change(int(s.get_value())))
    return sc


def chip(glyph, tone=""):
    _, fg = TONES.get(tone, TONES[""])
    box = Gtk.Box()
    box.add_css_class("b2-chip")
    box.add_css_class("chip-" + (tone or "n"))
    box.set_size_request(28, 28)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    box.set_hexpand(False)
    if icons is not None:
        ic = icons.icon(glyph, fg, 15, 1.9)
        ic.set_halign(Gtk.Align.CENTER)   # centre inside the fixed 28px chip without expanding the row
        ic.set_valign(Gtk.Align.CENTER)
        box.append(ic)
    return box


class Row(Gtk.Box):
    """Icon chip + label/description + any number of suffix widgets."""

    def __init__(self, glyph, tone, title, desc="", *suffix, on_click=None):
        super().__init__(spacing=12)
        self.add_css_class("b2-row")
        self.append(chip(glyph, tone))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self.title_lbl = label(title, "b2-label", wrap=True)
        text.append(self.title_lbl)
        self.desc_lbl = label(desc, "b2-desc", wrap=True)
        self.desc_lbl.set_visible(bool(desc))
        text.append(self.desc_lbl)
        self.append(text)
        for w in suffix:
            self.append(w)
        if on_click:
            self.add_css_class("click")
            g = Gtk.GestureClick()
            g.connect("released", lambda *_: on_click())
            self.add_controller(g)
            if icons is not None:
                self.append(icons.icon("chev", "#898781", 14))

    def set_desc(self, text):
        self.desc_lbl.set_text(text)
        self.desc_lbl.set_visible(bool(text))


class Card(Gtk.Box):
    def __init__(self, *rows):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.add_css_class("b2-card")
        self.set_overflow(Gtk.Overflow.HIDDEN)
        for r in rows:
            self.append(r)


def section(title, *rows):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    if title:
        box.append(label(title.upper(), "b2-section-title"))
    box.append(Card(*rows) if rows and not isinstance(rows[0], Card) else rows[0])
    return box


class Page(Gtk.ScrolledWindow):
    """Panel: header (title + subtitle) and a vertical stack of sections."""

    def __init__(self, title="", sub=""):
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.add_css_class("b2-panel")
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self.body.set_margin_start(24)
        self.body.set_margin_end(24)
        self.body.set_margin_bottom(24)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        head.add_css_class("b2-panel-header")
        head.append(label(title, "b2-panel-title"))
        if sub:
            head.append(label(sub, "b2-panel-sub", wrap=True))
        self.body.append(head)
        self.set_child(self.body)

    def add(self, widget):
        self.body.append(widget)
        return widget

    def section(self, title, *rows):
        return self.add(section(title, *rows))


# ── background work ───────────────────────────────────────────────────────────

def sh(cmd, timeout=6):
    """Run a command (list or shell string); returns stdout stripped, '' on any failure."""
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def bg(work, done=None):
    """Run work() in a thread and deliver its result to done(result) on the main loop."""
    def run():
        try:
            res = work()
        except Exception:  # noqa: BLE001
            res = None
        if done:
            GLib.idle_add(lambda: (done(res), False)[1])
    threading.Thread(target=run, daemon=True).start()


# ── double-click the top bar to maximise (fill the usable screen, not fullscreen) ─

_NO_TOGGLE = (Gtk.Button, Gtk.Editable, Gtk.Switch, Gtk.Scale, Gtk.DropDown, Gtk.TextView,
              Gtk.SpinButton, Gtk.ListBoxRow, Gtk.Popover)


def _sway(*args):
    try:
        r = subprocess.run(["swaymsg", *args], capture_output=True, text=True, timeout=3)
        return r.stdout
    except Exception:  # noqa: BLE001
        return ""


def _find_own(node, pid):
    """Best sway container for this process: the focused one, else the first match."""
    found = []

    def walk(n):
        if n.get("pid") == pid and n.get("type") in ("con", "floating_con") and not n.get("nodes"):
            found.append(n)
        for c in n.get("nodes", []) + n.get("floating_nodes", []):
            walk(c)
    walk(node)
    return next((n for n in found if n.get("focused")), found[0] if found else None)


def toggle_maximize(win):
    try:
        tree = json.loads(_sway("-t", "get_tree", "-r") or "{}")
        node = _find_own(tree, os.getpid())
        if node is None:
            return
        ws = next((w for w in json.loads(_sway("-t", "get_workspaces", "-r") or "[]") if w.get("focused")), None)
        if ws is None:
            return
        area, rect = ws["rect"], node["rect"]
        full = abs(rect["width"] - area["width"]) <= 4 and abs(rect["height"] - area["height"]) <= 4
        sel = f"[con_id={node['id']}]"
        if full:
            x, y, w, h = getattr(win, "_b2_prev", (area["x"] + 60, area["y"] + 40,
                                                      int(area["width"] * 0.7), int(area["height"] * 0.75)))
            _sway(sel, f"floating enable, resize set {w} {h}, move absolute position {x} {y}")
        else:
            win._b2_prev = (rect["x"], rect["y"], rect["width"], rect["height"])
            _sway(sel, f"floating enable, move absolute position {area['x']} {area['y']}, "
                       f"resize set {area['width']} {area['height']}")
    except Exception:  # noqa: BLE001
        pass


def enable_maximize(win, zone=48):
    """Double-clicking empty space in the top `zone` px toggles maximise/restore."""
    g = Gtk.GestureClick()
    g.set_button(1)
    g.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

    def pressed(gesture, n_press, x, y):
        if n_press != 2 or y > zone:
            return
        w = win.pick(x, y, Gtk.PickFlags.DEFAULT)
        while w is not None and w is not win:
            if isinstance(w, _NO_TOGGLE):
                return
            w = w.get_parent()
        GLib.idle_add(lambda: (toggle_maximize(win), False)[1])

    g.connect("pressed", pressed)
    win.add_controller(g)
