"""Check the released kernel and initramfs on a serial console."""
import os
import selectors
import subprocess
import sys
import time

directory = sys.argv[1]
command = [
    "qemu-system-x86_64", "-m", "2048", "-nographic", "-no-reboot",
    "-kernel", os.path.join(directory, "lyon-kernel"),
    "-initrd", os.path.join(directory, "lyon-initramfs.cpio.gz"),
    "-append", "console=ttyS0 rdinit=/init quiet",
]
process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
selector = selectors.DefaultSelector()
selector.register(process.stdout, selectors.EVENT_READ)
output = bytearray()
sent = False
fetch_sent = False
deadline = time.monotonic() + 180
try:
    while time.monotonic() < deadline:
        for key, _ in selector.select(timeout=1):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                raise RuntimeError("QEMU exited before the check completed")
            output.extend(chunk)
            if not sent and b"lyon:~" in output:
                process.stdin.write(b"figure-it-out\n")
                process.stdin.flush()
                sent = True
                output.clear()
            if sent and not fetch_sent and b"fuck you, no documentation" in output:
                process.stdin.write(b"fastfetch --logo none --structure OS\n")
                process.stdin.flush()
                fetch_sent = True
                output.clear()
            if fetch_sent and b"Lyon 0.1.1" in output:
                if b"Debian" in output:
                    raise RuntimeError("fastfetch reported Debian")
                print("Lyon booted and fastfetch reported Lyon")
                sys.exit(0)
    raise RuntimeError("Timed out waiting for Lyon")
finally:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    if sys.exc_info()[0] not in (None, SystemExit):
        print(output[-8000:].decode(errors="replace"), file=sys.stderr)
