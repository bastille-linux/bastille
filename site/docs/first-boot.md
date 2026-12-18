# Install and first boot

## Try the live system

1. Download the amd64 or arm64 ISO from [GitHub Releases](https://github.com/bastille-linux/bastille/releases).
2. Read the release notes and verify the ISO against its published SHA-256 checksum.
3. Write the ISO to a USB drive with an image writer. This erases the selected USB drive.
4. Boot the USB from your computer's boot menu. The live desktop starts Sway.

The live session is temporary. Files saved only in the session are lost at
shutdown. Connect to a network if setup or optional app installation needs it.

## Install to disk

Back up any files on the destination disk first. The installer repartitions and
erases the selected disk. Disable Secure Boot before installing; the current
release does not use a signed bootloader. The installer also refuses disks
smaller than 8 GiB, the disk Bastille is running from, or disks with mounted
partitions.

Open the installer from the desktop, select the destination disk, and review
its name carefully. Choose a username, account password, and disk passphrase
(at least 8 characters). Review apps and optional setup choices before
confirming the install. The installer creates EFI and boot partitions plus a
LUKS2-encrypted ext4 root partition.

When installation finishes, shut down, remove the USB, and boot from the
installed disk. Enter the disk passphrase when prompted, then sign in with the
account created in the installer.

See the [Pages installation guide](../../docs/first-boot.html) for the full
walkthrough, and the [threat model](threat-model.md) for security limits.
