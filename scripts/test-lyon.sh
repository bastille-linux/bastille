#!/usr/bin/env bash
# Lyon tests: spec validation, USE-flag resolution, planning for every backend, generations and rollback,
# source-build helpers, and the CLI. A recording runner replaces apt/flatpak/rc-service: nothing real runs.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INC="$ROOT/build/config/includes.chroot/usr"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

python3 -I - "$INC" "$TMP" <<'PY'
import os, sys, json
inc, tmp = sys.argv[1], sys.argv[2]
sys.path.insert(0, inc + "/local/lib")
from lyon import spec as sp, flags as fl, engine as en

DB = fl.load_db(inc + "/share/lyon/flags")
assert "mpv" in DB and "org.mozilla.firefox" in DB

# ── spec validation ──
def bad(text, needle):
    try:
        sp.parse(text)
    except sp.SpecError as e:
        assert needle in str(e), (needle, str(e))
        return
    raise AssertionError("accepted bad spec: " + text)
bad('[lyon]\nbackend="nix"', "backend")
bad('[packages."Bad Name"]', "package name")
bad('[packages.vim]\nflags=["a b"]', "bad flag")
bad('[mystery]\nx=1', "unknown section")
bad('[lyon]\ncflags="$(rm -rf /)"', "cflags")
bad('[services]\nenable=["tor"]\ndisable=["tor"]', "both")
bad('[packages.foo]\nbackend="flatpak"', "Flatpak")
bad("not = [valid", "TOML")
s = sp.parse('[lyon]\nbackend="coded"\n[use]\nflags=["wayland","-x11"]\n[packages.mpv]\nflags=["+vulkan"]\n')
assert sp.parse(sp.dump(s)) == s, "dump/parse round trip"

# ── flags ──
r, unk = fl.resolve("mpv", ["wayland", "-x11", "vulkan"], ["-vulkan", "cdda"], DB)
assert r == {"wayland": True, "x11": False, "vulkan": False, "pipewire": True, "cdda": True}, r
r2, _ = fl.resolve("mpv", ["-wayland"], [], DB)
assert r2["wayland"] is False and r2["pipewire"] is True
_, unk = fl.resolve("mpv", [], ["nonsense"], DB)
assert unk == ["nonsense"]
_, unk = fl.resolve("mpv", ["nonsense"], [], DB)          # unknown global flags are ignored silently
assert unk == []
eff = fl.effects("mpv", r, DB)
assert "-Dvulkan=disabled" in eff["configure"] and "-Dcdda=enabled" in eff["configure"]
assert "libcdio-paranoia-dev" in eff["build_depends"]

# ── planning ──
empty = en.load_state(tmp + "/none")
spec_bin = sp.parse('[packages.vim]\n[packages.htop]\n')
acts = en.plan(spec_bin, empty, DB)
assert [a["op"] for a in acts] == ["install", "install"] and {a["backend"] for a in acts} == {"binary"}

# hybrid: default flags → binary; a non-default flag → source
h_default = sp.parse('[lyon]\nbackend="hybrid"\n[packages.mpv]\n')
assert en.plan(h_default, empty, DB)[0]["backend"] == "binary"
h_custom = sp.parse('[lyon]\nbackend="hybrid"\n[packages.mpv]\nflags=["+vulkan"]\n')
assert en.plan(h_custom, empty, DB)[0]["backend"] == "source"

# source: flag change → rebuild, same flags → nothing
src = sp.parse('[lyon]\nbackend="source"\n[packages.mpv]\nflags=["+vulkan"]\n')
want = en.desired(src, DB)["mpv"]
state = {"generation": 1, "packages": {"mpv": {"backend": "source", "sig": want["sig"], "pin": None}},
         "services": {"enabled": [], "disabled": []}}
assert en.plan(src, state, DB) == []
src2 = sp.parse('[lyon]\nbackend="source"\n[packages.mpv]\nflags=["-vulkan"]\n')
a = en.plan(src2, state, DB)
assert a[0]["op"] == "rebuild" and "flags changed" in a[0]["why"]

# prune: coded removes what is no longer in the spec; binary does not unless asked
state2 = {"generation": 1, "packages": {"old": {"backend": "binary", "sig": "", "pin": None}},
          "services": {"enabled": [], "disabled": []}}
assert en.plan(sp.parse('[lyon]\nbackend="coded"\n'), state2, DB)[0]["op"] == "remove"
assert en.plan(sp.parse('[lyon]\nbackend="binary"\n'), state2, DB) == []
assert en.plan(sp.parse('[lyon]\nbackend="binary"\n'), state2, DB, prune=True)[0]["op"] == "remove"

# services
sv = sp.parse('[services]\nenable=["tor"]\ndisable=["sshd"]\n')
ops = {(a["op"], a["name"]) for a in en.plan(sv, empty, DB)}
assert ops == {("enable", "tor"), ("disable", "sshd")}

# ── source build helpers ──
rules = "#!/usr/bin/make -f\n%:\n\tdh $@\n"
out = en.inject_configure(rules, ["-Dvulkan=enabled"])
assert "override_dh_auto_configure:\n\tdh_auto_configure -- -Dvulkan=enabled" in out
rules2 = "%:\n\tdh $@\n\noverride_dh_auto_configure:\n\tdh_auto_configure -- -Dfoo=bar\n\noverride_dh_auto_test:\n\ttrue\n"
out2 = en.inject_configure(rules2, ["-Dvulkan=enabled"])
assert "-Dfoo=bar -Dvulkan=enabled" in out2 and out2.count("override_dh_auto_configure:") == 1
assert "override_dh_auto_test:\n\ttrue" in out2
assert en.inject_configure(rules, []) == rules
cl = "mpv (0.37.0-1) unstable; urgency=medium\n\n  * x\n\n -- A <a@b>  Mon, 01 Jan 2024 00:00:00 +0000\n"
new, ver = en.bump_changelog(cl, "+vulkan")
assert ver == "0.37.0-1+lyon1" and new.startswith("mpv (0.37.0-1+lyon1)")
new2, ver2 = en.bump_changelog(new, "-vulkan")
assert ver2 == "0.37.0-1+lyon2"

# ── execution, generations, rollback (recording runner, real state files) ──
class Fake(en.Runner):
    def __init__(self):
        super().__init__(); self.real = False
    def run(self, cmd, cwd=None, env=None, check=True):
        self.history.append(list(cmd)); return 0
    def out(self, cmd): return ""
root = tmp + "/sys"
r1 = Fake()
acts, n1 = en.switch('[lyon]\nbackend="coded"\n[packages.vim]\n[packages.htop]\n', r1, DB, root=root)
assert n1 == 1 and ["apt-get", "install", "-y", "--no-install-recommends", "vim"] in r1.history
assert set(en.load_state(root)["packages"]) == {"vim", "htop"}
r2 = Fake()
acts, n2 = en.switch('[lyon]\nbackend="coded"\n[packages.vim]\n[packages.nano]\n', r2, DB, root=root)
assert n2 == 2 and ["apt-get", "remove", "-y", "htop"] in r2.history
assert set(en.load_state(root)["packages"]) == {"vim", "nano"}
r3 = Fake()
acts, n3 = en.rollback(1, r3, DB, root=root)
assert n3 == 3 and ["apt-get", "remove", "-y", "nano"] in r3.history
assert set(en.load_state(root)["packages"]) == {"vim", "htop"}
assert [g["n"] for g in en.list_generations(root)] == [1, 2, 3]
try:
    en.rollback(99, Fake(), DB, root=root); raise AssertionError("rollback to missing generation")
except RuntimeError:
    pass
# nothing to do → no new generation
assert en.switch('[lyon]\nbackend="coded"\n[packages.vim]\n[packages.htop]\n', Fake(), DB, root=root)[1] is None

# dry-run never writes state
droot = tmp + "/dry"
en.switch('[packages.vim]\n', en.Runner(dry_run=True, log=lambda *_: None), DB, root=droot)
assert not os.path.exists(droot + "/state.json")

# source backend produces the full build pipeline in order
rs = Fake()
en.switch('[lyon]\nbackend="source"\n[packages.mpv]\nflags=["+vulkan"]\n', rs, DB, root=tmp + "/src")
joined = [" ".join(c) for c in rs.history]
order = [next(i for i, c in enumerate(joined) if c.startswith(p)) for p in
         ("apt-get build-dep -y mpv", "apt-get source mpv", "dpkg-buildpackage", "lyon-repo add", "apt-get update", "apt-get install -y --no-install-recommends mpv")]
assert order == sorted(order), order

# flatpak backend: install + permission overrides
rf = Fake()
en.switch('[packages."org.mozilla.firefox"]\nbackend="flatpak"\nflags=["-network"]\n', rf, DB, root=tmp + "/fp")
j = [" ".join(c) for c in rf.history]
assert any(c.endswith("install -y --noninteractive flathub org.mozilla.firefox") for c in j)
assert any("--unshare=network" in c for c in j) and not any("--share=network" in c for c in j)
# ── sets ──
from lyon import sets as st
SETS = st.load_db(inc + "/share/lyon/sets")
assert {"music", "privacy", "media", "dev"} <= set(SETS)
assert "nicotine" in st.members("@music", SETS)
base = sp.parse('[lyon]\nbackend="flatpak"\n[packages.mpv]\nbackend="source"\nflags=["+vulkan"]\n')
added = st.add(base, "@music", SETS)
assert added["packages"]["nicotine"]["backend"] == "binary"
assert added["packages"]["mpv"] == base["packages"]["mpv"], "a set must not overwrite the user's entry"
left, kept = st.remove(added, "@music", SETS)
assert kept == ["mpv"] and set(left["packages"]) == {"mpv"}
try:
    st.add(base, "@nope", SETS); raise AssertionError("unknown set accepted")
except sp.SpecError:
    pass

# ── generation diff (uses the generations recorded above) ──
assert en.diff_generations(1, 2, root) == ["- htop [coded]", "+ nano [coded]"]
assert en.diff_generations(1, 3, root) == []
print("lyon engine ok")
PY

# ── installer backend writes a valid spec and rejects hostile flags ──
python3 -I -B - "$INC" <<'PY'
import importlib.machinery, importlib.util, sys
inc = sys.argv[1]
sys.path.insert(0, inc + "/local/lib")
loader = importlib.machinery.SourceFileLoader("ibackend", inc + "/local/sbin/bastille-install-backend")
spec = importlib.util.spec_from_loader("ibackend", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
cls = next(v for v in vars(mod).values() if isinstance(v, type) and hasattr(v, "lyon_spec_text"))
from lyon import spec as sp
good = cls.lyon_spec_text({"enabled": True, "backend": "source", "flags": "wayland -x11 pipewire"})
parsed = sp.parse(good)
assert parsed["lyon"]["backend"] == "source" and parsed["use"]["flags"] == ["wayland", "-x11", "pipewire"]
for evil in ('x"]\n[packages.evil]', "a b; rm -rf /", '$(id)'):
    try:
        sp.parse(cls.lyon_spec_text({"enabled": True, "backend": "binary", "flags": evil}))
    except sp.SpecError:
        continue
    raise AssertionError("hostile flags accepted: " + evil)
for bad_backend in ('nix"\n[x]', "../etc"):
    try:
        sp.parse(cls.lyon_spec_text({"enabled": True, "backend": bad_backend, "flags": ""}))
    except sp.SpecError:
        continue
    raise AssertionError("hostile backend accepted: " + bad_backend)
print("installer backend lyon spec ok")
PY

# ── CLI, sandboxed ──
L="python3 -I $INC/local/lib/lyon/../../bin/lyon"
LY() { sh "$INC/local/bin/lyon" --root "$TMP/cli" "$@"; }
mkdir -p "$TMP/cli"
LY init --backend hybrid | grep -q hybrid
LY status | grep -q 'backend:     hybrid'
LY use +wayland -x11 >/dev/null
LY use | grep -q -- '-x11'
LY flags mpv | grep -q 'vulkan'
LY install --dry-run mpv +vulkan 2>&1 | grep -q 'source'
LY --dry-run plan | grep -q 'Nothing to do\|install\|rebuild'
! LY backend nix 2>/dev/null
! LY frobnicate >/dev/null 2>&1
LY version | grep -q '^0\.'
LY sets | grep -q '@music'
LY search soulseek | grep -q '@music'
LY info mpv | grep -q '@media'
! LY search zzzznothing >/dev/null
! LY diff x 2>/dev/null
LY install --dry-run @music 2>&1 | grep -q 'nicotine'
! LY install --dry-run @nope 2>/dev/null
echo "Lyon checks passed."
