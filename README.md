# Bastille OS

Bastille is a Debian 13 live and installable desktop for amd64 and arm64. You can
run it from USB or install it to an encrypted disk.

## Get Bastille

Download an image from [GitHub Releases](https://github.com/bastille-linux/bastille/releases).
Check the release notes and SHA256 checksums before writing the image to USB.

Boot the USB and complete the first-boot setup. To keep files across sessions,
install Bastille to disk. The installer currently requires Secure Boot to be
disabled.

## Update Bastille

Open **Software Update** from the desktop menu, or run:

```sh
pkexec /usr/local/sbin/bastille-update apply
```

The command asks Polkit for permission to run the updater with administrator
rights. `sudo bastille-update apply` does not use that Polkit authorization path.

On a live USB, the updater downloads and verifies the latest image, then replaces
the image on the USB. Reboot to use it. It keeps the prior image for rollback;
from the live session, run `pkexec /usr/local/sbin/bastille-update rollback`
before rebooting to restore it.

On an installed system, the updater fetches and verifies Bastille system files,
creates a local recovery point, then updates Debian packages. Log out or reboot
after it finishes. The installed system does not use the live USB rollback
command.

## What is included

- Sway desktop with OpenRC
- WireGuard network guard and encrypted DNS
- AppArmor and USBGuard
- Graphical installer with a LUKS2-encrypted root filesystem
- Bastille recovery and age-encrypted home backup tools
- Optional duress features; see the threat model before enabling destructive actions

Hardware support and security protections depend on the device and its
configuration. Read the [threat model](docs/threat-model.html) for scope and
limitations.

## Project documentation

- [Documentation index](docs/documentation.html)
- [What's New and release notes](docs/whats-new.html)
- [Installation and first boot](docs/first-boot.html)
- [Update instructions](docs/updates.html)
- [Backups and recovery](docs/recovery.html)
- [Features](docs/features.html)
- [Build and CI](docs/build.html)
- [Threat model](docs/threat-model.html)

## Build from source

Local builds require Docker with privileged container support.

```sh
# amd64
bash build-amd64-local.sh

# arm64 (Apple Silicon or ARM host)
bash build-arm64-local.sh
```

The scripts place the ISO in `build/` and its checksum in `output/`.

## Repository layout

```text
build/                  live-build configuration, hooks, and included system files
src/                    source code for Bastille security tools
scripts/                build validation and utility scripts
docs/                   GitHub Pages site and HTML guides
site/docs/               Markdown guides
.github/workflows/       amd64 and arm64 build workflows
```

## Contributing

Open a pull request for general changes. Report security issues through a
[private GitHub security advisory](https://github.com/bastille-linux/bastille/security/advisories/new).
