FROM debian:trixie-slim AS build
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    bash gcc libc6-dev binutils nasm bwbasic fastfetch python3 cpio gzip linux-image-amd64 \
    && rm -rf /var/lib/apt/lists/*
COPY src /src
RUN gcc -static -Os -s -o /init /src/init.c && python3 /src/rootfs.py
RUN mkdir -p /out && cp /boot/vmlinuz-* /out/lyon-kernel \
    && cd /rootfs && find . -print0 | cpio --null -o --format=newc | gzip -n -9 > /out/lyon-initramfs.cpio.gz
FROM scratch AS export
COPY --from=build /out/ /
