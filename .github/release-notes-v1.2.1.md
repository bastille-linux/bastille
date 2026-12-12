# Bastille OS 1.2.1 “Hyena”

## Dock and app discovery

- The dock now discovers open windows dynamically, including apps installed from the App Store and Flatpak.
- Saved favorites stay visible; open, unpinned apps appear temporarily and group by app. Right-click an app to keep or remove it from the dock and choose among its windows.
- Right-click a running window to minimize it into the dock. Minimized windows have their own section and restore to the existing window when selected.
- Flatpak IDs, desktop IDs, startup window classes, and sandbox app IDs are used to find the correct app icon and launcher.
- Trash opens from a fixed dock item. Dock favorites persist across shell restarts.

## Rices and sessions

- Added profile adapters and shipped configurations for Sway, i3, Hyprland, and Window Maker, with per-rice terminal selections for Foot, Alacritty, and Kitty.
- Configs are validated where the window manager provides a validator. Profile apply and rollback retain a recoverable copy.
- Applying a rice using the current window manager reloads it. Switching between X11 and Wayland is activated at the next login; applications cannot be moved between separate compositor sessions, so the current session stays open until then.

## Downloads

| Architecture | ISO | Live system image |
| --- | --- | --- |
| x86_64 | `bastille-live-amd64.iso` | `bastille-live-amd64.squashfs` |
| ARM64 | `bastille-live-arm64.iso` | `bastille-live-arm64.squashfs` |

Each architecture has a matching `SHA256SUMS-*` asset. Verify the ISO and squashfs with `sha256sum -c SHA256SUMS-amd64` or `sha256sum -c SHA256SUMS-arm64` from the directory containing the corresponding files.

To update an installed Bastille image, run `bastille-update apply`.
