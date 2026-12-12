# Bastille OS 1.2.0 “Hyena”

This release makes the desktop more cohesive and adds named appearance profiles.

## Desktop changes

- Added a standalone Bastille Terminal launcher with its own app icon.
- Combined Mail and Messages into the Communications app. Existing mail and messaging data stays in place.
- Expanded App Store search to the Flathub catalog. Apps install per-user from the verified Flathub remote and use their installed icons in search and launch results.
- Added a Bastille-styled Wi-Fi control to the top bar and improved the clock, battery, network and calendar panels.
- Added named, duplicateable Sway appearance profiles with config validation, safe apply and rollback. Theme, terminal, keybinding, panel and shell settings can be kept per profile. Switching to another window manager still requires a separate compatible session and is not supported by this initial Sway adapter.

## Downloads

| Architecture | ISO | Live system image |
| --- | --- | --- |
| x86_64 | `bastille-live-amd64.iso` | `bastille-live-amd64.squashfs` |
| ARM64 | `bastille-live-arm64.iso` | `bastille-live-arm64.squashfs` |

Each architecture has its own `SHA256SUMS-*` file. Verify downloads with `sha256sum -c SHA256SUMS-amd64` or `sha256sum -c SHA256SUMS-arm64` from the directory containing the corresponding files.

To update an installed Bastille image, run `bastille-update apply`.
