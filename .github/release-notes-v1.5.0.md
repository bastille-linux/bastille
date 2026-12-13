# Bastille OS 1.5.0 “Hyena”

Fixes for what 1.4.0 got wrong, a much lighter desktop shell, and a bigger widget set.

## Fixes

- **App Store “couldn’t reach bastille-linux/apps”:** the Store ran a root-only helper as a normal user, so every listing failed. `bastille-apps list` now runs unprivileged, and the Store shows the real reason if something does go wrong.
- **Wallpaper:** updating an installed system now also refreshes the wallpapers and the portal settings (previously only scripts were updated, so the old gradient stayed). Settings → Appearance has a thumbnail wallpaper gallery that applies on click, with five bundled wallpapers (hyena, hyena mask, light hyena, spots, graphite). The GTK file-picker portal is now installed, which also fixes “Choose file…” and the file dialogs in the Bastille apps.
- Languages are generated on first use after an update, so the language picker works on installed systems too.

## Faster, flatter shell

- Notification centre, widgets, Control Center, launcher, menus, dock and dialogs are now fully opaque and flat: no translucency, blur, shadows, transitions or animations. Panels open and close instantly, which matters most on software-rendered, low-memory machines (tested design target: a 4 GB DDR3 laptop).
- The screens were redesigned to match the Bastille apps.

## Widgets

24 widgets, modelled on what macOS offers: Clock, Digital Clock, World Clock, Timer, Stopwatch, Calendar, Date, Up Next (calendar events), Weather, Forecast, Moon, Now Playing, Quick Note, Stickies, Reminders, Battery, System (CPU, memory, uptime), Storage, Network, Mail, Messages, Shortcuts, Clipboard and Tips. Widgets only update while the panel is open.
