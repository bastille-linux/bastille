"""Desktop widgets for the notification centre.

The set mirrors what macOS offers (clocks, calendar, weather, batteries, music, notes, reminders,
shortcuts, mail/messages, tips …) using only local data, plus Open-Meteo for weather.

Performance rules (the shell must be quick on a 4 GB DDR3 laptop):
  * widgets are flat, opaque Gtk boxes — no images, no blur, no animation;
  * a widget only ticks while it is mapped (the panel is open) and never more often than it needs to;
  * anything slow (network, subprocess) runs in a thread and updates labels on the main loop.
"""

import datetime
import json
import math
import os
import shutil
import subprocess
import threading
import time
import urllib.request

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk

import icons
import system
from i18n import t
from ui import button, lab, pill

HOME = os.path.expanduser("~")

# kind -> (title, category, size)   size: "s" = one column, "m" = two columns
WIDGETS = {
    "clock": ("Clock", "Clock", "s"),
    "clock_digital": ("Digital Clock", "Clock", "s"),
    "world_clock": ("World Clock", "Clock", "m"),
    "timer": ("Timer", "Clock", "s"),
    "stopwatch": ("Stopwatch", "Clock", "s"),
    "calendar": ("Calendar", "Calendar", "m"),
    "date": ("Date", "Calendar", "s"),
    "events": ("Up Next", "Calendar", "m"),
    "weather": ("Weather", "Weather", "s"),
    "forecast": ("Forecast", "Weather", "m"),
    "moon": ("Moon", "Weather", "s"),
    "music": ("Now Playing", "Music", "m"),
    "note": ("Quick Note", "Notes", "m"),
    "sticky": ("Stickies", "Notes", "s"),
    "todo": ("Reminders", "Notes", "m"),
    "battery": ("Battery", "System", "s"),
    "system": ("System", "System", "m"),
    "storage": ("Storage", "System", "s"),
    "network": ("Network", "System", "s"),
    "mail": ("Mail", "Communication", "s"),
    "messages": ("Messages", "Communication", "s"),
    "shortcuts": ("Shortcuts", "Tools", "m"),
    "clipboard": ("Clipboard", "Tools", "m"),
    "tips": ("Tips", "Tools", "m"),
}
CATEGORIES = ["Suggestions", "Clock", "Calendar", "Weather", "Music", "Notes", "System", "Communication", "Tools"]
SUGGESTED = ["clock", "calendar", "weather", "events", "battery", "system", "music", "todo", "shortcuts", "tips"]
DEFAULT_WIDGETS = ["clock", "weather", "calendar", "events", "battery", "system"]

TIPS = [
    ("Super + Space", "Open the launcher to search apps, files, the clipboard and actions."),
    ("Lock instantly", "Press Super + Esc to lock the screen. Your duress PIN works there too."),
    ("Tor tabs", "Press Ctrl + Shift + T in the Browser for a tab that goes through Tor."),
    ("Encrypt a file", "Select a file in Files and choose Encrypt — age keeps it safe at rest."),
    ("Change language", "Settings → Language & Region switches the desktop and the login screen."),
    ("Edit widgets", "Open the clock, then Edit Widgets to add, remove and reorder widgets."),
    ("Control Center", "Click the toggles icon in the menu bar for Wi-Fi, Bluetooth, VPN and sound."),
    ("Back up", "Run a home backup from Settings → Persistence before you update."),
    ("New circuit", "In the Browser, open Tor Circuit and choose New Circuit for a fresh identity."),
    ("Wallpaper", "Settings → Appearance has a wallpaper gallery — pick one and it applies at once."),
]


# ── helpers ───────────────────────────────────────────────────────────────────

def every(widget, seconds, fn):
    """Call fn now and every `seconds` while `widget` stays on screen."""
    fn()
    GLib.timeout_add_seconds(max(1, int(seconds)), lambda: (fn(), widget.get_mapped())[1])


def card(preview=False, tone=""):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.add_css_class("widget")
    if tone:
        box.add_css_class(tone)
    box.set_hexpand(True)
    if preview:
        box.set_size_request(210, 150)
        box.set_overflow(Gtk.Overflow.HIDDEN)
        box.set_halign(Gtk.Align.CENTER)
    return box


def title_row(text, glyph=None, color="#898781"):
    row = Gtk.Box(spacing=5)
    if glyph:
        row.append(icons.icon(glyph, color, 12, 2.0))
    row.append(lab(text.upper(), "wtitle"))
    return row


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def bar(fraction, tone=""):
    pb = Gtk.ProgressBar()
    pb.set_fraction(max(0.0, min(1.0, fraction)))
    pb.add_css_class("wbar")
    if tone:
        pb.add_css_class(tone)
    return pb


def tone_for(pct):
    return "red" if pct >= 90 else ("amber" if pct >= 75 else "")


def clock_prefs():
    return system.state_load("clock.json", {})


# ── clocks ────────────────────────────────────────────────────────────────────

def analog_clock(size=100):
    area = Gtk.DrawingArea()
    area.set_content_width(size)
    area.set_content_height(size)
    area.set_halign(Gtk.Align.CENTER)
    area.set_valign(Gtk.Align.CENTER)

    def draw(_a, cr, w, h):
        cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 3
        cr.set_source_rgb(0.043, 0.043, 0.043)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.14)
        cr.set_line_width(1)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        for i in range(12):
            a = i * math.pi / 6
            big = i % 3 == 0
            r1 = r - (8 if big else 4)
            cr.set_source_rgba(0.94, 0.94, 0.93, 0.9 if big else 0.4)
            cr.set_line_width(2 if big else 1)
            cr.move_to(cx + r1 * math.sin(a), cy - r1 * math.cos(a))
            cr.line_to(cx + (r - 2) * math.sin(a), cy - (r - 2) * math.cos(a))
            cr.stroke()
        now = time.localtime()
        for ang, ln, wd, col in (((now.tm_hour % 12 + now.tm_min / 60) * math.pi / 6, 0.5, 3.4, (0.94, 0.94, 0.93)),
                                 ((now.tm_min + now.tm_sec / 60) * math.pi / 30, 0.78, 2.4, (0.94, 0.94, 0.93)),
                                 (now.tm_sec * math.pi / 30, 0.86, 1.2, (0.165, 0.47, 0.84))):
            cr.set_source_rgb(*col)
            cr.set_line_width(wd)
            cr.set_line_cap(1)
            cr.move_to(cx, cy)
            cr.line_to(cx + r * ln * math.sin(ang), cy - r * ln * math.cos(ang))
            cr.stroke()
        cr.set_source_rgb(0.165, 0.47, 0.84)
        cr.arc(cx, cy, 3, 0, 2 * math.pi)
        cr.fill()
    area.set_draw_func(draw)
    return area


def w_clock(preview):
    box = card(preview)
    box.set_halign(Gtk.Align.FILL)
    clk = analog_clock(84 if preview else 92)
    clk.set_halign(Gtk.Align.CENTER)
    box.append(clk)
    when = lab("", "wsub", xalign=0.5)
    box.append(when)
    if not preview:
        GLib.timeout_add_seconds(1, lambda: (clk.queue_draw(), clk.get_mapped())[1])

    def upd():
        p = clock_prefs()
        when.set_text(time.strftime(("%a " if p.get("weekday", True) else "") + ("%-d %b" if p.get("day_first", True) else "%b %-d")))
    every(when, 600, upd) if not preview else upd()
    return box


def w_clock_digital(preview):
    box = card(preview, "accent")
    box.append(title_row("Clock", "clock", "#7ab8f5"))
    big = lab("", "wbig")
    sub = lab("", "wsub")
    box.append(big)
    box.append(sub)

    def upd():
        p = clock_prefs()
        fmt = ("%H:%M" if p.get("h24", True) else "%-I:%M") + (":%S" if p.get("seconds") else "") \
            + ("" if p.get("h24", True) else " %p")
        big.set_text(time.strftime(fmt))
        sub.set_text(time.strftime("%A, %-d %B"))
    every(big, 1 if clock_prefs().get("seconds") else 15, upd) if not preview else upd()
    return box


WORLD_DEFAULT = [("London", "Europe/London"), ("New York", "America/New_York"), ("Tokyo", "Asia/Tokyo")]


def w_world_clock(preview):
    box = card(preview)
    box.append(title_row("World Clock", "globe"))
    cities = system.state_load("worldclock.json", {}).get("cities", WORLD_DEFAULT)
    rows = []
    try:
        from zoneinfo import ZoneInfo
    except ImportError:
        ZoneInfo = None
    grid = Gtk.Grid(column_spacing=12, row_spacing=4)
    box.append(grid)
    items = [("Local", None)] + [tuple(c) for c in cities[:3]]
    for i, (name, tz) in enumerate(items):
        nm = lab(name, "wrow")
        nm.set_hexpand(True)
        off = lab("", "wsub")
        tm = lab("", "wmid", xalign=1)
        grid.attach(nm, 0, i, 1, 1)
        grid.attach(off, 1, i, 1, 1)
        grid.attach(tm, 2, i, 1, 1)
        rows.append((tz, off, tm))

    def upd():
        now = datetime.datetime.now().astimezone()
        for tz, off, tm in rows:
            try:
                local = now if tz is None else now.astimezone(ZoneInfo(tz))
            except Exception:  # noqa: BLE001
                local = now
            tm.set_text(local.strftime("%H:%M"))
            d = (local.utcoffset() - now.utcoffset()).total_seconds() / 3600 if tz else 0
            day = "Today" if local.date() == now.date() else ("Tomorrow" if local.date() > now.date() else "Yesterday")
            off.set_text("" if tz is None else f"{day}, {d:+.0f}h".replace("+0h", "same"))
    every(box, 20, upd) if not preview else upd()
    return box


_TIMER = {"end": None, "left": 0.0, "total": 0.0}


def w_timer(preview):
    box = card(preview, "amber")
    box.append(title_row("Timer", "clock", "#fab219"))
    disp = lab("5:00", "wbig")
    box.append(disp)
    btns = Gtk.Box(spacing=6)
    box.append(btns)

    def fmt(sec):
        sec = max(0, int(math.ceil(sec)))
        return f"{sec // 60}:{sec % 60:02d}"

    def left():
        return (_TIMER["end"] - time.time()) if _TIMER["end"] else _TIMER["left"]

    def draw_buttons():
        c = btns.get_first_child()
        while c:
            btns.remove(c)
            c = btns.get_first_child()
        if preview:
            return
        running = _TIMER["end"] is not None
        if running or _TIMER["left"] > 0:
            btns.append(button(Gtk.Label(label="Pause" if running else "Resume"), "wbtn", on_click=toggle))
            btns.append(button(Gtk.Label(label="Reset"), "wbtn", on_click=reset))
        else:
            for m in (5, 10, 25):
                btns.append(button(Gtk.Label(label=f"{m}m"), "wbtn", on_click=lambda m=m: start(m * 60)))

    def start(sec):
        _TIMER.update(end=time.time() + sec, left=0.0, total=sec)
        draw_buttons()
        tick()

    def toggle():
        if _TIMER["end"]:
            _TIMER.update(left=left(), end=None)
        else:
            _TIMER.update(end=time.time() + _TIMER["left"], left=0.0)
        draw_buttons()
        tick()

    def reset():
        _TIMER.update(end=None, left=0.0, total=0.0)
        draw_buttons()
        tick()

    def tick():
        if preview:
            return
        rem = left()
        if _TIMER["end"] and rem <= 0:
            _TIMER.update(end=None, left=0.0)
            draw_buttons()
            system.spawn(["notify-send", "-a", "Timer", "Timer finished", "Your timer is done."])
            rem = 0
        disp.set_text(fmt(rem) if (_TIMER["end"] or _TIMER["left"]) else "5:00")
    draw_buttons()
    if not preview:
        every(box, 1, tick)
    return box


_STOP = {"start": None, "acc": 0.0}


def w_stopwatch(preview):
    box = card(preview, "violet")
    box.append(title_row("Stopwatch", "clock", "#a78bfa"))
    disp = lab("0:00.0", "wbig")
    box.append(disp)
    btns = Gtk.Box(spacing=6)
    box.append(btns)

    def elapsed():
        return _STOP["acc"] + ((time.time() - _STOP["start"]) if _STOP["start"] else 0)

    def tick():
        e = elapsed()
        disp.set_text(f"{int(e // 60)}:{int(e % 60):02d}.{int((e * 10) % 10)}")

    def schedule():
        # 4 Hz is plenty for tenths and costs almost nothing; it stops itself when paused or hidden
        GLib.timeout_add(250, lambda: (tick(), box.get_mapped() and _STOP["start"] is not None)[1])

    def draw_buttons():
        c = btns.get_first_child()
        while c:
            btns.remove(c)
            c = btns.get_first_child()
        if preview:
            return
        running = _STOP["start"] is not None
        btns.append(button(Gtk.Label(label="Stop" if running else "Start"), "wbtn", on_click=toggle))
        btns.append(button(Gtk.Label(label="Reset"), "wbtn", on_click=reset))

    def toggle():
        if _STOP["start"]:
            _STOP.update(acc=elapsed(), start=None)
        else:
            _STOP["start"] = time.time()
            schedule()
        draw_buttons()
        tick()

    def reset():
        _STOP.update(start=None, acc=0.0)
        draw_buttons()
        tick()
    draw_buttons()
    if not preview:
        tick()
        if _STOP["start"]:
            schedule()
    return box


# ── calendar ──────────────────────────────────────────────────────────────────

def w_calendar(preview):
    import calendar as pycal
    box = card(preview)
    now = datetime.date.today()
    head = Gtk.Box()
    head.append(lab(now.strftime("%B %Y").upper(), "wtitle", hexpand=True))
    box.append(head)
    first = {"sun": 6, "sat": 5}.get(clock_prefs().get("week", "mon"), 0)
    cal = pycal.Calendar(firstweekday=first)
    grid = Gtk.Grid(column_homogeneous=True, row_spacing=1)
    names = [pycal.day_abbr[(first + i) % 7][:2].upper() for i in range(7)]
    for i, n in enumerate(names):
        grid.attach(lab(n, "calday", "dow", xalign=0.5), i, 0, 1, 1)
    weeks = cal.monthdatescalendar(now.year, now.month)
    if preview:
        weeks = weeks[:3]
    for r, week in enumerate(weeks):
        for c, d in enumerate(week):
            cell = lab(str(d.day), "calday", xalign=0.5)
            if d.month != now.month:
                cell.add_css_class("off")
            if d == now:
                cell.add_css_class("today")
            cell.set_halign(Gtk.Align.CENTER)
            grid.attach(cell, c, r + 1, 1, 1)
    box.append(grid)
    return box


def w_date(preview):
    box = card(preview, "accent")
    now = datetime.date.today()
    box.append(lab(now.strftime("%A").upper(), "wtitle"))
    box.append(lab(str(now.day), "wbig"))
    box.append(lab(now.strftime("%B %Y"), "wsub"))
    return box


def upcoming_events(limit=3):
    ev = read_json(os.path.join(HOME, ".local/share/bastille-calendar/events.json"), {})
    today = datetime.date.today().isoformat()
    out = []
    for day in sorted(k for k in ev if k >= today):
        for e in sorted(ev[day], key=lambda x: x.get("time", "")):
            out.append((day, e))
    return out[:limit]


def w_events(preview):
    box = card(preview)
    box.append(title_row("Up Next", "cal"))
    items = [] if preview else upcoming_events()
    if preview:
        items = [("", {"title": "Team sync", "time": "10:00"}), ("", {"title": "Key rotation", "time": "14:30"})]
    if not items:
        box.append(lab("No upcoming events", "wsub"))
    today = datetime.date.today()
    for day, e in items:
        row = Gtk.Box(spacing=8)
        dot = Gtk.Box()
        dot.add_css_class("evbar")
        dot.set_valign(Gtk.Align.CENTER)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        col.append(lab(e.get("title", ""), "wrow", ellipsize=3, max_width_chars=28))
        when = ""
        if day:
            d = datetime.date.fromisoformat(day)
            when = "Today" if d == today else ("Tomorrow" if d == today + datetime.timedelta(days=1) else d.strftime("%a %-d %b"))
        when = (when + "  " + e.get("time", "")).strip()
        col.append(lab(when, "wsub"))
        row.append(dot)
        row.append(col)
        box.append(row)
    return box


# ── weather ───────────────────────────────────────────────────────────────────

WMO = {0: ("Clear", "☀️"), 1: ("Mostly clear", "🌤"), 2: ("Partly cloudy", "⛅"), 3: ("Overcast", "☁️"),
       45: ("Fog", "🌫"), 48: ("Fog", "🌫"), 51: ("Drizzle", "🌦"), 53: ("Drizzle", "🌦"), 55: ("Drizzle", "🌧"),
       61: ("Rain", "🌦"), 63: ("Rain", "🌧"), 65: ("Heavy rain", "🌧"), 71: ("Snow", "🌨"), 73: ("Snow", "🌨"),
       75: ("Heavy snow", "❄️"), 80: ("Showers", "🌦"), 81: ("Showers", "🌧"), 82: ("Showers", "🌧"),
       95: ("Thunderstorm", "⛈"), 96: ("Thunderstorm", "⛈"), 99: ("Thunderstorm", "⛈")}
_WX_LOCK = threading.Lock()


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "bastille-shell"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def weather_cached():
    return system.state_load("weather_widget.json", {})


def weather_refresh(done):
    """Fetch in a thread (at most once every 30 min); done(data_or_None) runs on the main loop."""
    c = weather_cached()
    if c and time.time() - c.get("ts", 0) < 1800:
        done(c)
        return

    def work():
        with _WX_LOCK:
            c2 = weather_cached()
            if c2 and time.time() - c2.get("ts", 0) < 1800:
                GLib.idle_add(lambda: (done(c2), False)[1])
                return
            try:
                st = read_json(os.path.join(HOME, ".local/share/bastille-weather/state.json"), {})
                cities = st.get("cities") or [{"name": "Palanga"}]
                cities = [c if isinstance(c, dict) else {"name": c} for c in cities]
                city = next((c for c in cities if c["name"] == st.get("last")), cities[0])
                if "lat" not in city:
                    g = _http_json("https://geocoding-api.open-meteo.com/v1/search?name=%s&count=1&format=json"
                                   % urllib.request.quote(city["name"]))["results"][0]
                    city = {"name": city["name"], "lat": g["latitude"], "lon": g["longitude"]}
                d = _http_json("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto&forecast_days=5"
                               "&current=temperature_2m,weather_code,is_day&daily=weather_code,temperature_2m_max,temperature_2m_min"
                               % (city["lat"], city["lon"]))
                data = {"ts": time.time(), "name": city["name"], "temp": d["current"]["temperature_2m"],
                        "code": d["current"]["weather_code"], "day": d["current"]["is_day"],
                        "hi": d["daily"]["temperature_2m_max"], "lo": d["daily"]["temperature_2m_min"],
                        "codes": d["daily"]["weather_code"], "dates": d["daily"]["time"]}
                system.state_save("weather_widget.json", data)
            except Exception:  # noqa: BLE001
                data = c or None
        GLib.idle_add(lambda: (done(data), False)[1])
    threading.Thread(target=work, daemon=True).start()


def w_weather(preview):
    box = card(preview, "accent")
    city = lab("", "wtitle")
    box.append(city)
    temp = lab("", "wbig")
    box.append(temp)
    cond = lab("", "wsub")
    hl = lab("", "wsub")
    box.append(cond)
    box.append(hl)

    def fill(d):
        if not d:
            city.set_text("WEATHER")
            temp.set_text("—")
            cond.set_text("Offline — open Weather")
            return
        label, emoji = WMO.get(d["code"], ("—", "❓"))
        city.set_text(d["name"].upper())
        temp.set_text(f"{round(d['temp'])}°")
        cond.set_text(f"{emoji} {label}")
        hl.set_text(f"H:{round(d['hi'][0])}°  L:{round(d['lo'][0])}°")
    if preview:
        fill({"name": "Palanga", "temp": 6, "code": 1, "hi": [10], "lo": [5]})
    else:
        fill(weather_cached() or None)
        weather_refresh(fill)
    return box


def w_forecast(preview):
    box = card(preview)
    box.append(title_row("Forecast", "cloud"))
    row = Gtk.Box(spacing=0, homogeneous=True)
    box.append(row)

    def fill(d):
        c = row.get_first_child()
        while c:
            row.remove(c)
            c = row.get_first_child()
        if not d:
            row.append(lab("Offline", "wsub"))
            return
        for i in range(min(5, len(d["dates"]))):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            day = datetime.date.fromisoformat(d["dates"][i])
            col.append(lab("Today" if i == 0 else day.strftime("%a"), "wsub", xalign=0.5))
            col.append(lab(WMO.get(d["codes"][i], ("", "❓"))[1], "wmid", xalign=0.5))
            col.append(lab(f"{round(d['hi'][i])}°", "wrow", xalign=0.5))
            col.append(lab(f"{round(d['lo'][i])}°", "wsub", xalign=0.5))
            row.append(col)
    if preview:
        fill({"dates": [(datetime.date.today() + datetime.timedelta(days=i)).isoformat() for i in range(5)],
              "codes": [1, 3, 61, 2, 0], "hi": [9, 8, 7, 9, 11], "lo": [4, 3, 3, 5, 6]})
    else:
        fill(weather_cached() or None)
        weather_refresh(fill)
    return box


def moon_phase():
    jd = time.time() / 86400.0 + 2440587.5
    f = ((jd - 2451550.1) / 29.530588853) % 1
    names = ["New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous", "Full Moon", "Waning Gibbous",
             "Last Quarter", "Waning Crescent"]
    return f, names[int(f * 8 + 0.5) % 8], (1 - math.cos(2 * math.pi * f)) / 2


def w_moon(preview):
    box = card(preview, "violet")
    f, name, illum = moon_phase()
    box.append(title_row("Moon", "moon", "#a78bfa"))
    area = Gtk.DrawingArea()
    area.set_content_width(54)
    area.set_content_height(54)
    area.set_halign(Gtk.Align.START)

    def draw(_a, cr, w, h):
        cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 2
        lit, dark = (0.86, 0.86, 0.9), (0.1, 0.1, 0.14)
        cr.set_source_rgb(*dark)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()
        cr.save()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.clip()
        k = math.cos(2 * math.pi * f)                 # +1 new … -1 full
        cr.set_source_rgb(*lit)
        if f < 0.5:                                    # waxing: right side lit
            cr.arc(cx, cy, r, -math.pi / 2, math.pi / 2)
        else:                                          # waning: left side lit
            cr.arc(cx, cy, r, math.pi / 2, 3 * math.pi / 2)
        cr.close_path()
        cr.fill()
        cr.save()
        cr.translate(cx, cy)
        cr.scale(max(abs(k), 0.001), 1)
        cr.arc(0, 0, r, 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgb(*(lit if k < 0 else dark))   # gibbous: terminator bulges into the dark half
        cr.fill()
        cr.restore()
    area.set_draw_func(draw)
    box.append(area)
    box.append(lab(name, "wmid"))
    box.append(lab(f"{round(illum * 100)}% illuminated", "wsub"))
    return box


# ── music ─────────────────────────────────────────────────────────────────────

def playerctl(*args, timeout=2):
    exe = shutil.which("playerctl")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def w_music(preview):
    box = card(preview, "violet")
    box.append(title_row("Now Playing", "music", "#a78bfa"))
    ttl = lab("Nothing playing", "wmid", ellipsize=3, max_width_chars=30)
    sub = lab("", "wsub", ellipsize=3, max_width_chars=34)
    box.append(ttl)
    box.append(sub)
    ctl = Gtk.Box(spacing=6)
    ctl.set_margin_top(4)
    play_icon = icons.icon("chev", "#f0efec", 14, 2.2)
    for glyph, cmd in (("back", "previous"), ("music", "play-pause"), ("chev", "next")):
        b = button(icons.icon(glyph, "#f0efec", 14, 2.0), "wbtn",
                   on_click=lambda c=cmd: threading.Thread(target=lambda: playerctl(c), daemon=True).start())
        ctl.append(b)
    box.append(ctl)

    def poll():
        def work():
            out = playerctl("metadata", "--format", "{{title}}\t{{artist}}\t{{status}}")
            GLib.idle_add(show, out)
        threading.Thread(target=work, daemon=True).start()

    def show(out):
        if out is None:
            ttl.set_text("Music")
            sub.set_text("Install playerctl to control players")
        elif not out:
            ttl.set_text("Nothing playing")
            sub.set_text("Open Music to start something")
        else:
            title, artist, status = (out.split("\t") + ["", "", ""])[:3]
            ttl.set_text(title or "Unknown")
            sub.set_text((artist + (" · " if artist else "") + status.lower()).strip())
        return False
    if preview:
        ttl.set_text("Cipher")
        sub.set_text("Arca · playing")
    else:
        every(box, 3, poll)
    return box


# ── notes & reminders ─────────────────────────────────────────────────────────

def w_note(preview):
    box = card(preview)
    box.append(title_row("Quick Note", "notes"))
    tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
    tv.set_size_request(-1, 70)
    buf = tv.get_buffer()
    buf.set_text(system.state_load("quicknote.json", {}).get("text", "") if not preview else "Write a note…")
    if not preview:
        buf.connect("changed", lambda b: system.state_save(
            "quicknote.json", {"text": b.get_text(b.get_start_iter(), b.get_end_iter(), False)}))
    box.append(tv)
    return box


def w_sticky(preview):
    box = card(preview, "amber")
    box.append(title_row("Stickies", "edit", "#fab219"))
    tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
    tv.set_size_request(-1, 70)
    buf = tv.get_buffer()
    buf.set_text(system.state_load("sticky.json", {}).get("text", "") if not preview else "Remember…")
    if not preview:
        buf.connect("changed", lambda b: system.state_save(
            "sticky.json", {"text": b.get_text(b.get_start_iter(), b.get_end_iter(), False)}))
    box.append(tv)
    return box


def w_todo(preview):
    box = card(preview, "green")
    box.append(title_row("Reminders", "check", "#3fb950"))
    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    box.append(holder)
    items = system.state_load("todo.json", {}).get("items", []) if not preview else \
        [{"t": "Rotate LUKS passphrase", "d": False}, {"t": "Back up home", "d": True}]

    def save():
        system.state_save("todo.json", {"items": items})

    def render():
        c = holder.get_first_child()
        while c:
            holder.remove(c)
            c = holder.get_first_child()
        if not items:
            holder.append(lab("Nothing to do", "wsub"))
        for i, it in enumerate(items[:5]):
            row = Gtk.Box(spacing=8)
            chk = Gtk.Button()
            chk.add_css_class("wchk")
            if it["d"]:
                chk.add_css_class("on")
                chk.set_child(icons.icon("check", "#ffffff", 10, 3.0))
            chk.set_valign(Gtk.Align.CENTER)
            chk.connect("clicked", lambda _b, it=it: (it.__setitem__("d", not it["d"]), save(), render()))
            row.append(chk)
            row.append(lab(it["t"], "wrow", ellipsize=3, max_width_chars=30, hexpand=True))
            rm = button(icons.icon("x", "#898781", 10, 2.4), "barbtn",
                        on_click=lambda i=i: (items.pop(i), save(), render()))
            row.append(rm)
            holder.append(row)
    render()
    if not preview:
        entry = Gtk.Entry(placeholder_text="Add a reminder…")

        def add(e):
            txt = e.get_text().strip()
            if txt:
                items.append({"t": txt, "d": False})
                e.set_text("")
                save()
                render()
        entry.connect("activate", add)
        box.append(entry)
    return box


# ── system ────────────────────────────────────────────────────────────────────

_CPU = {"last": None}


def cpu_percent():
    try:
        with open("/proc/stat") as f:
            parts = [int(x) for x in f.readline().split()[1:]]
        idle, total = parts[3] + parts[4], sum(parts)
        last = _CPU["last"]
        _CPU["last"] = (idle, total)
        if not last or total == last[1]:
            return 0
        return max(0, min(100, int(100 * (1 - (idle - last[0]) / (total - last[1])))))
    except Exception:  # noqa: BLE001
        return 0


def w_battery(preview):
    box = card(preview, "green")
    b = system.battery() if not preview else (82, True)
    if b:
        pct, charging = max(0, min(100, int(b[0]))), b[1]
        low = pct <= 20 and not charging
        box.append(title_row("Battery", "bolt" if charging else "battery", "#3fb950"))
        box.append(lab(f"{pct}%", "wbig"))
        box.append(bar(pct / 100, "red" if low else "green"))
        box.append(lab("Charging" if charging else ("Low battery" if low else "On battery"), "wsub"))
    else:
        box.append(title_row("Power", "bolt", "#3fb950"))
        box.append(lab("AC power", "wmid"))
        box.append(lab("No battery detected", "wsub"))
    return box


def w_system(preview):
    box = card(preview)
    box.append(title_row("System", "cpu"))
    cpu_l, cpu_b = lab("CPU", "wrow"), bar(0)
    mem_l, mem_b = lab("Memory", "wrow"), bar(0)
    up = lab("", "wsub")
    box.append(cpu_l)
    box.append(cpu_b)
    box.append(mem_l)
    box.append(mem_b)
    box.append(up)

    def upd():
        c = cpu_percent()
        try:
            mem = {k: int(v.split()[0]) for k, v in (l.split(":", 1) for l in open("/proc/meminfo"))}
            used = 100 - int(100 * mem["MemAvailable"] / mem["MemTotal"])
            gb = (mem["MemTotal"] - mem["MemAvailable"]) / 1048576
            tot = mem["MemTotal"] / 1048576
            secs = float(open("/proc/uptime").read().split()[0])
        except Exception:  # noqa: BLE001
            used, gb, tot, secs = 0, 0, 0, 0
        cpu_l.set_text(f"CPU  {c}%")
        cpu_b.set_fraction(c / 100)
        mem_l.set_text(f"Memory  {gb:.1f} / {tot:.1f} GB")
        mem_b.set_fraction(used / 100)
        for cl, p in (("amber", 75), ("red", 90)):
            pass
        up.set_text("Up %dh %02dm" % (secs // 3600, (secs % 3600) // 60))
    every(box, 3, upd) if not preview else upd()
    return box


def w_storage(preview):
    box = card(preview)
    try:
        du = shutil.disk_usage("/")
        pct, free = int(100 * du.used / du.total), du.free / 1e9
    except Exception:  # noqa: BLE001
        pct, free = 0, 0.0
    box.append(title_row("Storage", "hdd"))
    box.append(lab(f"{pct}%", "wbig"))
    box.append(bar(pct / 100, tone_for(pct)))
    box.append(lab(f"{free:.1f} GB free", "wsub"))
    return box


def w_network(preview):
    box = card(preview)
    net = system.network() if not preview else ("wifi", "Bastille")
    connected = net[0] != "none"
    box.append(title_row("Network", "wifi" if net[0] == "wifi" else ("eth" if net[0] == "eth" else "vpn")))
    box.append(lab({"wifi": "Wi-Fi", "eth": "Ethernet"}.get(net[0], "Offline"), "wmid"))
    box.append(lab(net[1] if connected else "No connection", "wsub", ellipsize=3, max_width_chars=18))
    vpn = system.vpn_active() if not preview else False
    box.append(lab("VPN on" if vpn else "VPN off", "wsub"))
    return box


# ── communication ─────────────────────────────────────────────────────────────

def w_mail(preview):
    box = card(preview, "accent")
    box.append(title_row("Mail", "mail", "#7ab8f5"))
    n = 0
    if not preview:
        msgs = read_json(os.path.join(HOME, ".local/share/bastille-mail/messages.json"), {})
        n = sum(1 for m in msgs.get("inbox", []) if not m.get("read"))
    else:
        n = 3
    box.append(lab(str(n), "wbig"))
    box.append(lab("unread" if n != 1 else "unread message", "wsub"))
    return _open_button(box, preview, "Open", ["bastille-communications", "mail"])


def w_messages(preview):
    box = card(preview, "green")
    box.append(title_row("Messages", "msg", "#3fb950"))
    n = 0
    if not preview:
        convs = read_json(os.path.join(HOME, ".local/share/bastille-messages/conversations.json"), {})
        n = sum(int(c.get("unread", 0)) for c in convs.values())
    else:
        n = 2
    box.append(lab(str(n), "wbig"))
    box.append(lab("unread" if n != 1 else "unread message", "wsub"))
    return _open_button(box, preview, "Open", ["bastille-communications", "messages"])


def _open_button(box, preview, label, cmd):
    if not preview:
        b = pill(label, on_click=lambda: system.spawn(cmd))
        b.set_halign(Gtk.Align.START)
        box.append(b)
    return box


# ── tools ─────────────────────────────────────────────────────────────────────

SHORTCUT_APPS = [("files", "bastille-files"), ("browser", "bastille-browser"), ("terminal", "bastille-terminal"),
                 ("notes", "bastille-notes"), ("music", "bastille-music"), ("settings", "bastille-settings")]


def w_shortcuts(preview):
    box = card(preview)
    box.append(title_row("Shortcuts", "apps"))
    grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
    for i, (kind, cmd) in enumerate(SHORTCUT_APPS):
        b = Gtk.Button()
        b.add_css_class("gridbtn")
        b.set_child(icons.tile(kind, 34))
        b.set_tooltip_text(kind.title())
        if not preview:
            b.connect("clicked", lambda _b, c=cmd: system.spawn([c]))
        grid.attach(b, i % 3, i // 3, 1, 1)
    box.append(grid)
    return box


def w_clipboard(preview):
    box = card(preview)
    box.append(title_row("Clipboard", "copy"))
    out = system.run(["cliphist", "list"], timeout=1) if not preview else "1\tssh-ed25519 AAAA…\n2\tcryptsetup luksFormat"
    lines = [l for l in out.splitlines() if l.strip()][:3]
    if not lines:
        box.append(lab("Clipboard history is empty", "wsub"))
    for l in lines:
        _cid, _, txt = l.partition("\t")
        box.append(lab(txt[:60], "wrow", ellipsize=3, max_width_chars=34))
    return box


def w_tips(preview):
    box = card(preview, "accent")
    box.append(title_row("Tip", "sparkle", "#7ab8f5"))
    head, body = TIPS[datetime.date.today().toordinal() % len(TIPS)]
    box.append(lab(head, "wmid"))
    box.append(lab(body, "wsub", wrap=True, max_width_chars=40))
    return box


BUILDERS = {
    "clock": w_clock, "clock_digital": w_clock_digital, "world_clock": w_world_clock, "timer": w_timer,
    "stopwatch": w_stopwatch, "calendar": w_calendar, "date": w_date, "events": w_events, "weather": w_weather,
    "forecast": w_forecast, "moon": w_moon, "music": w_music, "note": w_note, "sticky": w_sticky, "todo": w_todo,
    "battery": w_battery, "system": w_system, "storage": w_storage, "network": w_network, "mail": w_mail,
    "messages": w_messages, "shortcuts": w_shortcuts, "clipboard": w_clipboard, "tips": w_tips,
}


def make_widget(kind, preview=False):
    return BUILDERS[kind](preview)
