# Bastille OS 1.4.0 “Hyena”

A visual and usability release: a new look for the wallpaper, login screen, launcher and menu bar, system languages, and a fix for Restart.

## New look

- **Wallpaper:** a black-and-white hyena is now the default wallpaper and also appears on the lock screen.
- **Login screen:** redesigned to match the Bastille apps — full-screen wallpaper, a large clock, a flat sign-in card with your avatar, a language picker, and clean Restart / Power off buttons.
- **Launcher (Super+Space):** replaced the Spotlight-style pill with a flat command palette. It has tabs for Search, Applications, Files, Clipboard and Actions, shows recent apps before you type, marks each result as an app, file or action, and has a keyboard-hint footer. The Applications tab is a clean icon grid.
- **Menu bar:** the status icons are now one tidy group — language, network, and battery with a redrawn control-centre icon. The status icons now actually update (a bug stopped the battery and control-centre icons from ever being filled in).
- **fastfetch:** a new hyena-mask logo and a cleaner layout, including your language.

## System languages

- Choose a language in **Settings → Language & Region**, or on the login screen. Available: English, Deutsch, Français, Español, Italiano, Português, Polski, Lietuvių, Русский, Українська, 简体中文, 日本語 and 한국어.
- The desktop menus, launcher, login screen and power dialogs are translated; dates and number formats follow the language. Individual Bastille apps keep English labels for now.
- The image now ships all of these locales and Noto CJK fonts. A language chosen on the login screen is remembered for your account.

## Restart and power

- **Restart now works** from the launcher, the Apple menu, Settings and the installer. Power actions go through one helper (`bastille-power`) that uses logind, then `loginctl`, then polkit — it no longer depends on `/sbin` being in the PATH or on `sudo`.
- Sleep now really suspends (after locking the screen).

## Also in this release

- Terminal opens at a compact size; the Terminal launcher no longer reopens a second window.
- Intel microcode is installed on amd64 images; GRUB theme cleanup.
