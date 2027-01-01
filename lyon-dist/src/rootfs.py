"""Assemble the x86-64 initramfs from the Debian build environment."""
import os
from pathlib import Path
import re
import shutil
import subprocess

root = Path("/rootfs")
root.mkdir(exist_ok=True)
for directory in ("usr/bin", "usr/lib", "usr/lib64", "etc", "dev", "proc", "sys", "tmp", "root"):
    (root / directory).mkdir(parents=True, exist_ok=True)
for name, target in (("bin", "usr/bin"), ("lib", "usr/lib"), ("lib64", "usr/lib64")):
    (root / name).symlink_to(target)


def copy_file(source, dest=None):
    source = Path(source)
    dest = root / str(dest or source).lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Copy the contents even when the source is a symlink.
    shutil.copy2(source, dest, follow_symlinks=True)


def copy_tree(path):
    path = Path(path)
    if path.exists():
        shutil.copytree(path, root / str(path).lstrip("/"), symlinks=False, dirs_exist_ok=True)


for source, dest in (
    ("/init", "/init"),
    ("/src/lyonrc", "/etc/lyonrc"),
    ("/usr/bin/bash", "/usr/bin/bash"),
    ("/usr/bin/gcc", "/usr/bin/gcc"),
    ("/usr/bin/as", "/usr/bin/as"),
    ("/usr/bin/ld", "/usr/bin/ld"),
    ("/usr/bin/nasm", "/usr/bin/asm"),
    ("/usr/bin/bwbasic", "/usr/bin/basic"),
    ("/usr/bin/fastfetch", "/usr/bin/fastfetch"),
):
    copy_file(source, dest)

(root / "etc/os-release").write_text(
    'NAME="Lyon"\nPRETTY_NAME="Lyon 0.1.1"\nID=lyon\nVERSION="0.1.1"\nVERSION_ID=0.1.1\n'
)

subprocess.run(["gcc", "-static", "-Os", "-s", "/src/figure-it-out.c",
                "-o", str(root / "usr/bin/figure-it-out")], check=True)

# GCC needs its internal programs, startup objects, headers and linker scripts.
for directory in ("/usr/lib/gcc", "/usr/libexec/gcc", "/usr/include"):
    copy_tree(directory)
multi = Path("/usr/lib/x86_64-linux-gnu")
for pattern in ("*.so*", "*.o", "*.a"):
    for path in multi.glob(pattern):
        if path.is_file():
            copy_file(path)

# Include the dynamic loader and libraries required by the retained programs.
# ldd is used only on binaries installed from the distribution's packages.
programs = [Path("/usr/bin") / n for n in ("bash", "gcc", "as", "ld", "nasm", "bwbasic", "fastfetch")]
for directory in (Path("/usr/lib/gcc"), Path("/usr/libexec/gcc")):
    if directory.exists():
        programs.extend(p for p in directory.rglob("*") if p.is_file() and os.access(p, os.X_OK))
seen = set()
while programs:
    program = programs.pop()
    if program in seen:
        continue
    seen.add(program)
    result = subprocess.run(["ldd", str(program)], capture_output=True, text=True)
    for lib in re.findall(r"(/[^\s()]+)", result.stdout):
        path = Path(lib)
        if path.is_file():
            # Normalize merged /lib paths to the actual rootfs layout.
            resolved = path.resolve()
            copy_file(resolved)
            if str(path) != str(resolved):
                copy_file(resolved, path)
            programs.append(resolved)
