#!/usr/bin/env bash
# Boot a Bastille ISO headless in QEMU with the in-guest self-test enabled and judge the result.
#
#   scripts/test-boot-iso.sh path/to/bastille-live-ARCH.iso [--timeout SECONDS] [--keep DIR]
#
# Works on macOS (HVF), Linux with KVM, and plain emulation (slow). Needs qemu and either xorriso or bsdtar.
# Exit 0 = every self-test check passed. Screenshots and the serial log are kept in --keep DIR.
set -euo pipefail

ISO=${1:?usage: test-boot-iso.sh ISO [--timeout S] [--keep DIR]}
shift
TIMEOUT=900
KEEP=""
while [ $# -gt 0 ]; do
    case "$1" in
        --timeout) TIMEOUT=$2; shift 2 ;;
        --keep) KEEP=$2; shift 2 ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
    esac
done
[ -f "$ISO" ] || { echo "no such ISO: $ISO" >&2; exit 2; }

WORK=$(mktemp -d)
trap 'kill "$QPID" 2>/dev/null || true; [ -n "$KEEP" ] && mkdir -p "$KEEP" && cp -f "$WORK"/serial.log "$WORK"/*.png "$WORK"/qemu.log "$KEEP"/ 2>/dev/null || true; rm -rf "$WORK"' EXIT
QPID=""

case "$ISO" in
    *arm64*|*aarch64*) ARCH=arm64 ;;
    *) ARCH=amd64 ;;
esac

# ── kernel + initrd out of the ISO (so we can add our own kernel command line) ──
extract() {
    if command -v xorriso >/dev/null; then
        xorriso -osirrox on -indev "$ISO" -extract "/live/$1" "$WORK/$2" >/dev/null 2>&1
    else
        bsdtar -xOf "$ISO" "live/$1" > "$WORK/$2"
    fi
}
list_live() {
    if command -v xorriso >/dev/null; then xorriso -indev "$ISO" -find /live -maxdepth 1 -type f 2>/dev/null | tr -d "'" | sed 's|.*/||'
    else bsdtar -tf "$ISO" | grep '^live/[^/]*$' | sed 's|live/||'; fi
}
VMLINUZ=$(list_live | grep '^vmlinuz' | head -n 1)
INITRD=$(list_live | grep '^initrd' | head -n 1)
[ -n "$VMLINUZ" ] && [ -n "$INITRD" ] || { echo "could not find the kernel in the ISO" >&2; exit 2; }
extract "$VMLINUZ" vmlinuz; extract "$INITRD" initrd.img

# ── machine ──
# HVF only accelerates the host's own CPU architecture (e.g. arm64 on Apple Silicon).
# Booting an ISO of the other architecture there must fall back to tcg (slow, but correct) —
# qemu-system-x86_64 on an Apple Silicon Mac has no hvf accelerator at all.
HOST_ARCH=$(uname -m)
case "$(uname -s)/$HOST_ARCH/$ARCH" in
    Darwin/arm64/arm64)  ACCEL="-accel hvf" ;;
    Darwin/x86_64/amd64) ACCEL="-accel hvf" ;;
    Darwin/*)             ACCEL="-accel tcg" ;;
    */*) if [ -w /dev/kvm ]; then ACCEL="-accel kvm"; else ACCEL="-accel tcg"; fi ;;
esac
CPU="-cpu max"; [ "$ACCEL" = "-accel hvf" ] && CPU="-cpu host"; [ "$ACCEL" = "-accel kvm" ] && CPU="-cpu host"
SERIAL="$WORK/serial.log"
# Keep in sync with build/auto/config's --bootappend-live hardening flags: this harness
# boots the extracted kernel+initrd directly (so it can add bastille.selftest), bypassing
# the ISO's own bootloader entry — which means none of the real cmdline reaches the kernel
# unless we add it here too. persistence/persistence-encryption are left out: no USB media.
CMDLINE="boot=live components username=user net.ifnames=0 biosdevname=0 bastille.selftest=poweroff \
apparmor=1 security=apparmor lockdown=confidentiality mitigations=auto,nosmt spectre_v2=on \
spec_store_bypass_disable=on init_on_alloc=1 init_on_free=1 slab_nomerge page_alloc.shuffle=1 \
module.sig_enforce=1 vsyscall=none ipv6.disable=1"

if [ "$ARCH" = arm64 ]; then
    FW=""
    for f in /opt/homebrew/share/qemu/edk2-aarch64-code.fd /usr/share/qemu-efi-aarch64/QEMU_EFI.fd /usr/share/AAVMF/AAVMF_CODE.fd; do
        [ -f "$f" ] && FW=$f && break
    done
    [ -n "$FW" ] || { echo "no aarch64 UEFI firmware found" >&2; exit 2; }
    cp "$FW" "$WORK/code.fd"; truncate -s 64m "$WORK/code.fd"; truncate -s 64m "$WORK/vars.fd"
    MACHINE=(qemu-system-aarch64 -machine virt,highmem=on $ACCEL $CPU
             -drive if=pflash,format=raw,file="$WORK/code.fd",readonly=on -drive if=pflash,format=raw,file="$WORK/vars.fd"
             -device virtio-gpu-pci)
    CONSOLE=ttyAMA0
else
    MACHINE=(qemu-system-x86_64 -machine q35 $ACCEL $CPU -device virtio-vga)
    CONSOLE=ttyS0
fi
MON="$WORK/mon.sock"
"${MACHINE[@]}" -smp 4 -m 4096 \
    -kernel "$WORK/vmlinuz" -initrd "$WORK/initrd.img" -append "$CMDLINE console=$CONSOLE" \
    -device qemu-xhci -device usb-kbd -device usb-mouse \
    -drive file="$ISO",format=raw,media=cdrom,if=none,id=cd -device usb-storage,drive=cd \
    -nic user -display none -monitor unix:"$MON",server,nowait -serial file:"$SERIAL" \
    >"$WORK/qemu.log" 2>&1 &
QPID=$!

shot() {
    python3 - "$MON" "$WORK/$1.ppm" <<'PY' 2>/dev/null || true
import socket, sys, time
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); time.sleep(.3); s.recv(65536)
s.send(f"screendump {sys.argv[2]}\n".encode()); time.sleep(1.5)
PY
    if [ -f "$WORK/$1.ppm" ]; then
        if command -v sips >/dev/null; then sips -s format png "$WORK/$1.ppm" --out "$WORK/$1.png" >/dev/null 2>&1
        elif command -v convert >/dev/null; then convert "$WORK/$1.ppm" "$WORK/$1.png" 2>/dev/null
        else cp "$WORK/$1.ppm" "$WORK/$1.png"; fi
        rm -f "$WORK/$1.ppm"
    fi
}

echo "Booting $(basename "$ISO") ($ARCH, $ACCEL) — waiting up to ${TIMEOUT}s for the self-test…"
start=$(date +%s); last=0; done_line=""
while true; do
    sleep 5
    now=$(date +%s); el=$((now - start))
    done_line=$(grep -a 'BASTILLE-SELFTEST: DONE' "$SERIAL" 2>/dev/null | tail -n 1 || true)
    [ -n "$done_line" ] && break
    kill -0 "$QPID" 2>/dev/null || { echo "QEMU exited before the self-test finished"; break; }
    [ "$el" -ge "$TIMEOUT" ] && { echo "timed out after ${TIMEOUT}s"; break; }
    if [ $((el - last)) -ge 60 ]; then last=$el; echo "  …${el}s"; shot progress; fi
done
sleep 3
shot final

echo "---- self-test output ----"
grep -a 'BASTILLE-SELFTEST:' "$SERIAL" 2>/dev/null | sed 's/^.*BASTILLE-SELFTEST: /  /' || true
echo "--------------------------"
if [ -z "$done_line" ]; then
    echo "RESULT: FAIL — the self-test never finished. Last console lines:"
    tail -n 15 "$SERIAL" 2>/dev/null | sed 's/^/  | /'
    exit 1
fi
if grep -a 'BASTILLE-SELFTEST: .*: FAIL' "$SERIAL" >/dev/null 2>&1 || grep -a 'came-up: FAIL' "$SERIAL" >/dev/null 2>&1; then
    echo "RESULT: FAIL — ${done_line##*DONE }"
    exit 1
fi
echo "RESULT: PASS — ${done_line##*DONE } checks"
