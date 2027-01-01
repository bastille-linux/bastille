# Lyon

Lyon is a deliberately bare Linux From Scratch style starting point. The only
Lyon command is `figure-it-out`, which prints exactly:

    fuck you, no documentation

The language tools are Bash, BASIC (Bywater BASIC), x86-64 assembly (NASM),
and C (GCC). No standalone core utilities, package manager, Git, network
client, or editor are installed. Fastfetch is included to report system identity. GCC also needs its assembler and linker
(`as` and `ld`). Bash itself has shell builtins; common interactive helpers
are disabled in the initial shell, but users can re-enable them or start a
fresh Bash. This is a challenge environment, not a security boundary.

## Build and boot

Requires Docker with Buildx. Run `./build.sh` from this directory. The output
contains a Debian Linux kernel and a compressed initramfs. Boot with:

    qemu-system-x86_64 -m 1024 -kernel out/lyon-kernel \
      -initrd out/lyon-initramfs.cpio.gz -append 'console=ttyS0 rdinit=/init' -nographic

The root filesystem lives in RAM and changes disappear on reboot. There is no
installer or persistent disk setup yet. Users must create their own tools,
network setup and persistence. Hardware drivers are not bundled in the
initramfs; the distribution kernel has many drivers as modules. For networking
or disk access, users also need to supply matching kernel modules or build a
kernel with the required drivers built in.

A complete kernel plus Bash, GCC, libc headers and toolchain cannot realistically
fit in one megabyte. This build prioritizes having the four languages available.
The kernel and initramfs sizes depend on the Debian packages used. Build on
amd64 or use Buildx emulation on ARM hosts.

This standalone Lyon distribution is separate from Bastille's existing
`lyon` package manager. Its build dependencies are supplied by Debian and
retain their respective licenses.
