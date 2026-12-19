"""Apple-style app icons: a continuous-corner squircle, a light-to-deep vertical gradient, a soft top
highlight and a bold, simple white (or coloured) subject. One source of truth: the dock/launcher render
these directly and scripts/gen-app-icons.py writes the same art to each app's icon.svg."""
import datetime
import math


def _squircle(cx=50, cy=50, r=47, n=5.0, steps=96):
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        c, s = math.cos(a), math.sin(a)
        x = cx + r * math.copysign(abs(c) ** (2 / n), c)
        y = cy + r * math.copysign(abs(s) ** (2 / n), s)
        pts.append(f"{x:.2f},{y:.2f}")
    return "M" + " L".join(pts) + "Z"


SQ = _squircle()

# (top, bottom) gradient per app
GRAD = {
    "files": ("#5cb6ff", "#1763e0"), "browser": ("#5fd0ff", "#1a6fe8"), "terminal": ("#4b4f58", "#0e0f12"),
    "settings": ("#c9ccd4", "#7a7f8a"), "mail": ("#5db8ff", "#1f66e6"), "messages": ("#67e486", "#17a944"),
    "communications": ("#5bc0ff", "#2459d8"), "notes": ("#fff3b0", "#ffe066"), "calendar": ("#ffffff", "#ececee"),
    "music": ("#ff7b8c", "#f2203e"), "weather": ("#4fb4ff", "#2467d8"), "maps": ("#8fe0a0", "#3fb06a"),
    "documents": ("#5aa9ff", "#1d5fdc"), "sheets": ("#4fe08e", "#119048"), "presentations": ("#ffb15c", "#ec6a10"),
    "store": ("#46beff", "#1b52e8"), "update": ("#9a96ff", "#4c45dc"), "install": ("#9a96ff", "#4c45dc"),
    "setup": ("#c9ccd4", "#7a7f8a"), "launcher": ("#7b7f88", "#34373d"), "generic": ("#8b9099", "#51555d"),
    "trash": ("#aab0ba", "#59606b"),
    "windows": ("#5cb6ff", "#1763e0"), "whatsnew": ("#ffd25c", "#f26a1b"),
}

W = "#ffffff"


def _gear(cx, cy, ro, ri, teeth=8):
    pts = []
    for i in range(teeth * 4):
        a = 2 * math.pi * i / (teeth * 4) - math.pi / (teeth * 4)
        rad = ro if (i % 4) in (1, 2) else ri
        pts.append(f"{cx + rad * math.cos(a):.2f},{cy + rad * math.sin(a):.2f}")
    return "M" + " L".join(pts) + "Z"


def _subject(kind, day):
    if kind == "files":
        return (f'<path d="M20 34a5 5 0 015-5h15l6 6h29a5 5 0 015 5v27a5 5 0 01-5 5H25a5 5 0 01-5-5z" fill="{W}"/>'
                f'<path d="M20 44h60v23a5 5 0 01-5 5H25a5 5 0 01-5-5z" fill="#cfe6ff"/>')
    if kind == "browser":
        return (f'<circle cx="50" cy="50" r="33" fill="none" stroke="{W}" stroke-width="4"/>'
                + "".join(f'<line x1="50" y1="19" x2="50" y2="{23 + (2 if i % 3 else 0)}" stroke="{W}" stroke-width="2.4" '
                          f'stroke-linecap="round" transform="rotate({i * 30} 50 50)"/>' for i in range(12))
                + f'<path d="M50 50 L62 38 L58 62Z" fill="#ff4b4b" transform="rotate(8 50 50)"/>'
                  f'<path d="M50 50 L38 62 L42 38Z" fill="{W}" transform="rotate(8 50 50)"/>')
    if kind == "terminal":
        return (f'<path d="M26 34l20 16-20 16" fill="none" stroke="{W}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
                f'<line x1="52" y1="68" x2="76" y2="68" stroke="{W}" stroke-width="7" stroke-linecap="round"/>')
    if kind in ("settings", "setup"):
        return (f'<path d="{_gear(50, 50, 31, 24)}" fill="{W}"/><circle cx="50" cy="50" r="11" fill="#8a8f9a"/>')
    if kind == "mail":
        return (f'<rect x="18" y="27" width="64" height="46" rx="8" fill="{W}"/>'
                f'<path d="M20 33l30 22 30-22" fill="none" stroke="#2f7be8" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>')
    if kind == "messages":
        return (f'<path d="M50 23c-17 0-31 10.5-31 23.5 0 7 4 13.2 10.5 17.5-.8 4.5-3.2 8.2-6.5 11 6.5-.4 12-2.6 16.2-6 3.4.9 7 1.4 10.8 1.4 17 0 31-10.5 31-23.5S67 23 50 23z" fill="{W}"/>')
    if kind == "communications":
        return (f'<path d="M40 24c-13 0-23 8-23 18 0 5.3 2.9 10 7.8 13.2-.6 3.4-2.4 6.2-4.8 8.3 5-.3 9-2 12.2-4.5 2.6.7 5.2 1 7.8 1 13 0 23-8 23-18S53 24 40 24z" fill="{W}"/>'
                f'<path d="M62 44c12 0 21 7 21 16 0 4.6-2.4 8.7-6.4 11.5.5 3 2 5.4 4 7.2-4.2-.2-7.6-1.7-10.4-3.8-2.6.7-5.3 1-8.2 1-8 0-14.8-2.8-18.2-7" fill="#d6ecff"/>')
    if kind == "notes":
        lines = "".join(f'<line x1="22" y1="{y}" x2="78" y2="{y}" stroke="#d9d9de" stroke-width="2.2"/>' for y in (48, 60, 72, 84))
        return (f'<rect x="3" y="3" width="94" height="94" fill="#ffffff" clip-path="url(#clip)"/>'
                f'<rect x="3" y="3" width="94" height="26" fill="#ffd43b" clip-path="url(#clip)"/>'
                f'<line x1="3" y1="29" x2="97" y2="29" stroke="#e6b800" stroke-width="1.5"/>{lines}')
    if kind == "calendar":
        d = str(day or datetime.date.today().day)
        mon = datetime.date.today().strftime("%b").upper() if day is None else "DEC"
        return (f'<text x="50" y="30" font-family="Inter, Helvetica, Arial, sans-serif" font-size="12.5" font-weight="700" '
                f'fill="#ff3b30" text-anchor="middle" letter-spacing="1.2">{mon}</text>'
                f'<text x="50" y="76" font-family="Inter, Helvetica, Arial, sans-serif" font-size="46" font-weight="500" '
                f'fill="#1c1c1e" text-anchor="middle">{d}</text>')
    if kind == "music":
        return (f'<path d="M40 66V30l30-7v36" fill="none" stroke="{W}" stroke-width="6" stroke-linejoin="round"/>'
                f'<ellipse cx="33" cy="68" rx="10" ry="8" fill="{W}"/><ellipse cx="63" cy="61" rx="10" ry="8" fill="{W}"/>'
                f'<path d="M40 30l30-7v11l-30 7z" fill="{W}"/>')
    if kind == "weather":
        return (f'<circle cx="38" cy="38" r="14" fill="#ffd43b"/>'
                f'<path d="M30 72a13 13 0 011-26 18 18 0 0135 3 11.5 11.5 0 01-1 23z" fill="{W}"/>')
    if kind == "maps":
        return (f'<path d="M18 70L38 28l24 12 20-24" fill="none" stroke="{W}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" opacity="0.85"/>'
                f'<path d="M50 78s17-14 17-28a17 17 0 00-34 0c0 14 17 28 17 28z" fill="#ff453a"/><circle cx="50" cy="50" r="6.5" fill="{W}"/>')
    if kind == "documents":
        return (f'<path d="M30 20h26l16 16v40a5 5 0 01-5 5H30a5 5 0 01-5-5V25a5 5 0 015-5z" fill="{W}"/>'
                f'<path d="M56 20v13a3 3 0 003 3h13z" fill="#bcd8ff"/>'
                + "".join(f'<line x1="34" y1="{y}" x2="{x}" y2="{y}" stroke="#2f7be8" stroke-width="4" stroke-linecap="round"/>' for y, x in ((50, 66), (60, 66), (70, 54))))
    if kind == "sheets":
        return (f'<rect x="21" y="24" width="58" height="52" rx="7" fill="{W}"/>'
                f'<path d="M21 40h58M21 56h58M42 24v52" stroke="#1ba557" stroke-width="3.2" fill="none"/>'
                f'<rect x="21" y="24" width="58" height="16" rx="7" fill="#c9f2da"/><path d="M21 40h58M42 24v52" stroke="#1ba557" stroke-width="3.2" fill="none"/>')
    if kind == "presentations":
        return (f'<rect x="20" y="24" width="60" height="42" rx="6" fill="{W}"/>'
                f'<rect x="30" y="46" width="7" height="12" rx="2" fill="#f07a1a"/><rect x="43" y="38" width="7" height="20" rx="2" fill="#f07a1a"/>'
                f'<rect x="56" y="31" width="7" height="27" rx="2" fill="#f07a1a"/>'
                f'<path d="M50 66v10M38 78h24" stroke="{W}" stroke-width="5" stroke-linecap="round"/>')
    if kind == "store":
        return (f'<path d="M26 38h48l3 36a5 5 0 01-5 5H28a5 5 0 01-5-5z" fill="{W}"/>'
                f'<path d="M38 44v-6a12 12 0 0124 0v6" fill="none" stroke="#1f5fe8" stroke-width="5" stroke-linecap="round" transform="translate(0 -2)"/>'
                f'<path d="M38 36v-4a12 12 0 0124 0v4" fill="none" stroke="{W}" stroke-width="5" stroke-linecap="round"/>')
    if kind in ("update", "install"):
        return (f'<path d="M50 22v38M34 46l16 16 16-16" fill="none" stroke="{W}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
                f'<path d="M24 72h52" stroke="{W}" stroke-width="7" stroke-linecap="round"/>')
    if kind == "windows":
        return "".join(f'<rect x="{x}" y="{y}" width="24" height="24" rx="4" fill="{W}"/>'
                       for x in (22, 54) for y in (22, 54))
    if kind == "whatsnew":
        return (f'<path d="M50 18l8 22 22 8-22 8-8 22-8-22-22-8 22-8z" fill="{W}"/>'
                f'<circle cx="76" cy="26" r="5" fill="{W}" opacity="0.9"/>')
    if kind == "trash":
        return (f'<path d="M30 34h40l-3 40a5 5 0 01-5 4.5H38a5 5 0 01-5-4.5z" fill="{W}"/>'
                f'<path d="M26 32h48M42 32v-5a3 3 0 013-3h10a3 3 0 013 3v5" fill="none" stroke="{W}" stroke-width="5" stroke-linecap="round"/>'
                f'<path d="M43 44v26M57 44v26" stroke="#8a919c" stroke-width="3.2" stroke-linecap="round"/>')
    # launcher / generic: 3×3 grid
    cells = "".join(f'<rect x="{x}" y="{y}" width="14" height="14" rx="4" fill="{W}"/>'
                    for x in (24, 43, 62) for y in (24, 43, 62))
    return cells


def svg(kind, size=256, day=None):
    c1, c2 = GRAD.get(kind, GRAD["generic"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 100 100">'
        f'<defs>'
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
        f'<linearGradient id="hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.38"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.55"/><stop offset="1" stop-color="#000" stop-opacity="0.25"/></linearGradient>'
        f'<filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="1.6" stdDeviation="1.6" flood-color="#000" flood-opacity="0.28"/></filter>'
        f'<clipPath id="clip"><path d="{SQ}"/></clipPath>'
        f'</defs>'
        f'<path d="{SQ}" fill="url(#bg)"/>'
        f'<path d="{SQ}" fill="url(#hi)"/>'
        f'<g filter="url(#sh)">{_subject(kind, day)}</g>'
        f'<path d="{SQ}" fill="none" stroke="url(#rim)" stroke-width="0.9"/>'
        f'</svg>')


KINDS = sorted(GRAD)
