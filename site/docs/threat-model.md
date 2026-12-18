# Bastille threat model

Bastille includes controls that reduce specific risks. It does not make a
computer safe from every attacker. Protection depends on the hardware, the
configuration, and whether the system is running live or installed.

## What Bastille provides

- **Network:** a WireGuard network guard and encrypted DNS. These depend on a
  valid VPN configuration and a working connection.
- **Stored data:** the installer creates a LUKS2-encrypted root filesystem.
  Home backups can be encrypted with age.
- **USB devices:** USBGuard provides device authorization and whitelisting.
- **System access:** AppArmor policies restrict some process access; OpenRC
  manages services.
- **Coercion and hardware tools:** optional duress actions, firmware utilities,
  and Device Stress Mode are available. They require setup and hardware support.

## Limits and assumptions

- The current installer requires Secure Boot to be disabled because its
  bootloader is not signed.
- A live session is temporary, but this does not guarantee that RAM, firmware,
  or external devices leave no trace.
- Encryption protects data at rest when the device is powered off and locked;
  it does not protect an unlocked session from malware or someone using it.
- Duress actions and Device Stress Mode can destroy data or firmware. Their
  behavior depends on setup and hardware. Do not treat them as a recovery
  method or enable them without understanding the consequences.
- Network and USB controls can be misconfigured or bypassed by vulnerabilities
  in software, firmware, or connected devices.
- Local recovery points cover selected system configuration only. They do not
  back up home files or replace an external backup.
- Hardware compatibility varies. Test required features on hardware you
  control before relying on them.

Bastille is not a substitute for reviewing code, updates, physical security,
and your own recovery plan. Read the [installation](../../docs/first-boot.html),
[updates](../../docs/updates.html), and [recovery](../../docs/recovery.html)
guides before using it for important data.
