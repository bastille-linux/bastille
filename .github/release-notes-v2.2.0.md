# Bastille OS 2.2.0 "Crab"

- **Windows programs, built in:** double-click an `.exe`, `.msi` or `.bat` in Files and it runs. Proton or Wine does the work underneath. Installed programs get launcher entries and icons, and each program has its own private Windows folder. `./setup.exe` also works in a terminal.
- **Install options for Windows programs:** the first time you open one you choose what it may do: DXVK and VKD3D graphics, faster multithreading, a frame-rate overlay, network access, and whether it can see your home folder. Change them later in **Windows Apps**.
- **Proton-GE on demand:** if no compatibility layer is installed, Bastille offers to download Proton-GE and verifies its SHA-512 checksum. On ARM64 images, x86 programs need an emulator, which is not included yet.
- **What's New:** a new app that opens once after each update and stays in the launcher.
- **Shell Studio:** place your own scripted panels on the desktop, save them as layouts and switch between them in Settings → Appearance. The visual drag-and-resize canvas is still to come.
- **Simpler login screen:** the language menu is gone; choose your language in Settings → Language & Region.
