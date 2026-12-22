"""Lyon — Bastille's declarative package and setup layer.

Backends: binary (Arch-like), source (Gentoo-like, USE flags), coded (Nix-like: one spec, generations,
rollback), hybrid (binary by default, source only where flags demand it) and flatpak (sandboxed apps
with permission flags). All of them share one spec file and one flag vocabulary.
"""
__version__ = "0.2.0"
BACKENDS = ("binary", "source", "coded", "hybrid", "flatpak")
