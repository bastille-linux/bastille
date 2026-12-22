"""lyon command line."""
import json
import os
import sys

from . import __version__, BACKENDS
from . import engine, flags as fl, sets as st, spec as sp

HELP = """lyon — declarative packages with USE flags

  lyon status                      backend, generation, what Lyon manages
  lyon plan                        what `switch` would do (no changes)
  lyon switch [--prune]            make the system match /etc/lyon/lyon.toml
  lyon install PKG [+flag -flag…]  add a package (and its flags) to the spec, then switch
  lyon remove PKG                  drop a package from the spec, then switch
  lyon sets                        list package sets
  lyon install @SET                add every package in a set, then switch
  lyon remove @SET                 drop a set (keeps members you gave flags or a version)
  lyon search TERM                 find packages with flags, and sets
  lyon info PKG                    spec entry, installed state and flags of a package
  lyon use [+flag -flag…]          show or change global flags
  lyon flags PKG                   what each flag does for PKG, and its current value
  lyon backend [NAME]              show or set the default backend
  lyon generations                 list saved generations
  lyon diff A [B]                  what changed between generations (B: the current one)
  lyon rollback [N]                go back to generation N (default: the previous one)
  lyon verify                      report drift between spec, records and the machine
  lyon init [--backend NAME]       write a starter spec

Options: --dry-run (print commands only)  --root DIR (use DIR for state; tests)  --spec FILE
"""


def _spec_path(args):
    if args.spec:
        return args.spec
    return os.path.join(args.root, sp.SPEC_PATH.lstrip("/")) if args.root else sp.SPEC_PATH


def _read_spec(args):
    path = _spec_path(args)
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return sp.dump(sp.normalize({}))


def _need_root(args):
    if not args.dry_run and not args.root and os.geteuid() != 0:
        print("lyon: this needs administrator rights (use: pkexec lyon …)", file=sys.stderr)
        sys.exit(1)


def _db(args):
    d = os.path.join(args.root, "usr/share/lyon/flags") if args.root else fl.FLAG_DIR
    if args.root and not os.path.isdir(d):
        d = fl.FLAG_DIR
    return fl.load_db(d)


def _sets(args):
    d = os.path.join(args.root, "usr/share/lyon/sets") if args.root else st.SET_DIR
    return st.load_db(d if os.path.isdir(d) else st.SET_DIR)


def _show_actions(actions):
    if not actions:
        print("Nothing to do: the system already matches the spec.")
    for a in actions:
        print(f"  {a['op']:<11} {a['name']:<32} [{a['backend']}]  {a['why']}")


def _save_spec(args, spec):
    path = _spec_path(args)
    if args.dry_run:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(sp.dump(spec))


class Args:
    def __init__(self):
        self.dry_run = False
        self.prune = False
        self.help = False
        self.root = ""
        self.spec = ""
        self.backend = ""
        self.cmd = None


def parse_args(argv):
    """Options may appear anywhere; every other word (including +flag / -flag) is positional."""
    a, words, i = Args(), [], 0
    while i < len(argv):
        w = argv[i]
        if w == "--dry-run":
            a.dry_run = True
        elif w == "--prune":
            a.prune = True
        elif w in ("-h", "--help"):
            a.help = True
        elif w in ("--root", "--spec", "--backend"):
            if i + 1 >= len(argv):
                raise RuntimeError(f"{w} needs a value")
            setattr(a, w[2:], argv[i + 1])
            i += 1
        else:
            words.append(w)
        i += 1
    a.cmd = words[0] if words else None
    return a, words[1:]


def main(argv):
    try:
        args, rest = parse_args(argv)
        if args.help or not args.cmd:
            print(HELP)
            return 0 if args.help else 2
        return _run(args, rest)
    except (sp.SpecError, RuntimeError) as e:
        print(f"lyon: {e}", file=sys.stderr)
        return 1


def _run(args, rest):
    cmd = args.cmd
    db = _db(args)
    runner = engine.Runner(dry_run=args.dry_run)
    if cmd == "version":
        print(__version__)
        return 0
    if cmd == "init":
        _need_root(args)
        if os.path.exists(_spec_path(args)) and not args.dry_run:
            print("lyon: a spec already exists; edit it instead", file=sys.stderr)
            return 1
        backend = args.backend or "binary"
        spec = sp.normalize({"lyon": {"backend": backend}})
        _save_spec(args, spec)
        print(f"wrote {_spec_path(args)} (backend: {backend})")
        return 0
    spec_text = _read_spec(args)
    spec = sp.parse(spec_text)
    state = engine.load_state(args.root)

    if cmd == "status":
        print(f"backend:     {spec['lyon']['backend']}")
        print(f"generation:  {state['generation']}")
        print(f"global flags: {' '.join(spec['use']['flags']) or '(none)'}")
        print(f"packages:    {len(state['packages'])} managed, {len(spec['packages'])} in spec")
        for n, p in sorted(state["packages"].items()):
            print(f"  {n:<32} [{p['backend']}] {p.get('sig', '')}")
        return 0
    if cmd == "plan":
        _show_actions(engine.plan(spec, state, db, prune=args.prune))
        return 0
    if cmd == "apply-spec":
        # Settings hands over a candidate spec: validate it, install it as the system spec, then switch.
        _need_root(args)
        if not rest:
            print("lyon apply-spec: name a spec file", file=sys.stderr)
            return 2
        with open(rest[0]) as f:
            text = f.read()
        sp.parse(text)                                   # reject before anything is written
        try:
            os.remove(os.path.join(args.root, "var/lib/lyon/first-switch-pending") if args.root
                      else "/var/lib/lyon/first-switch-pending")
        except FileNotFoundError:
            pass
        actions, n = engine.switch(text, runner, db, root=args.root, prune=args.prune, spec_path=_spec_path(args))
        _show_actions(actions)
        if n:
            print(f"Generation {n} saved.")
        return 0
    if cmd == "switch":
        _need_root(args)
        actions, n = engine.switch(spec_text, runner, db, root=args.root, prune=args.prune)
        _show_actions(actions)
        if n:
            print(f"Generation {n} saved.")
        return 0
    if cmd in ("install", "remove"):
        _need_root(args)
        if not rest:
            print(f"lyon {cmd}: name a package", file=sys.stderr)
            return 2
        name, toks = rest[0], rest[1:]
        if name.startswith("@"):
            if toks:
                print("lyon: flags apply to single packages, not sets", file=sys.stderr)
                return 2
            if cmd == "install":
                spec = st.add(spec, name, _sets(args), args.backend)
            else:
                spec, kept = st.remove(spec, name, _sets(args))
                if kept:
                    print("lyon: kept (you set flags or a version): " + " ".join(kept))
        elif cmd == "install":
            backend = args.backend or spec["lyon"]["backend"]
            raw = {"lyon": spec["lyon"], "use": spec["use"], "services": spec["services"],
                   "packages": {**spec["packages"], name: {"backend": backend, "flags": toks}}}
            spec = sp.normalize(raw)
            _, unknown = fl.resolve(name, spec["use"]["flags"], spec["packages"][name]["flags"], db)
            for u in unknown:
                print(f"lyon: note: {name} has no flag '{u}' in the flag database", file=sys.stderr)
        else:
            spec["packages"].pop(name, None)
        _save_spec(args, spec)
        actions, n = engine.switch(sp.dump(spec), runner, db, root=args.root, prune=(cmd == "remove" or args.prune))
        _show_actions(actions)
        if n:
            print(f"Generation {n} saved.")
        return 0
    if cmd == "sets":
        for name, s in sorted(_sets(args).items()):
            print(f"  @{name:<10} {s['description']}\n              {' '.join(s['packages'])}")
        return 0
    if cmd == "search":
        if not rest:
            print("lyon search: give a word to look for", file=sys.stderr)
            return 2
        term = rest[0].lower()
        hits = [(n, e["description"]) for n, e in sorted(db.items())
                if term in f"{n} {e['description']} {' '.join(e['flags'])}".lower()]
        hits += [("@" + n, s["description"]) for n, s in sorted(_sets(args).items())
                 if term in f"{n} {s['description']} {' '.join(s['packages'])}".lower()]
        for name, desc in hits:
            print(f"  {name:<32} {desc}")
        if not hits:
            print("No flag entry or set matches. Any Debian package can still be installed by name.")
        return 0 if hits else 1
    if cmd == "info":
        if not rest:
            print("lyon info: name a package", file=sys.stderr)
            return 2
        name = rest[0]
        entry, cur = spec["packages"].get(name), state["packages"].get(name)
        in_sets = [f"@{n}" for n, s in sorted(_sets(args).items()) if name in s["packages"]]
        print(name + (f" — {db[name]['description']}" if name in db else ""))
        print("spec:      " + (f"{entry['backend']}, flags: {' '.join(entry['flags']) or 'default'}" if entry else "not listed"))
        print("installed: " + (f"by Lyon [{cur['backend']}] {cur.get('sig', '')}".rstrip() if cur else "not managed by Lyon"))
        print("sets:      " + (" ".join(in_sets) or "none"))
        resolved, _ = fl.resolve(name, spec["use"]["flags"], entry["flags"] if entry else [], db)
        if resolved:
            print("flags:     " + fl.signature(resolved))
        return 0
    if cmd == "diff":
        if not rest or not all(w.isdigit() for w in rest[:2]):
            print("lyon diff: give one or two generation numbers", file=sys.stderr)
            return 2
        a = int(rest[0])
        b = int(rest[1]) if len(rest) > 1 else state["generation"]
        lines = engine.diff_generations(a, b, args.root)
        print("\n".join("  " + x for x in lines) if lines else f"Generations {a} and {b} hold the same packages.")
        return 0
    if cmd == "use":
        if not rest:
            print(" ".join(spec["use"]["flags"]) or "(no global flags)")
            return 0
        _need_root(args)
        state_flags = fl.apply({}, spec["use"]["flags"])
        state_flags = fl.apply(state_flags, rest)
        spec["use"]["flags"] = [("" if v else "-") + k for k, v in sorted(state_flags.items())]
        sp.normalize({"use": spec["use"]})
        _save_spec(args, spec)
        print("flags: " + " ".join(spec["use"]["flags"]) + "\nRun `lyon switch` to apply (source packages rebuild).")
        return 0
    if cmd == "flags":
        if not rest:
            print("lyon flags: name a package", file=sys.stderr)
            return 2
        name = rest[0]
        if name not in db:
            print(f"{name}: no flag information (a package without flags just uses the binary backend)")
            return 0
        entry = spec["packages"].get(name, {"flags": []})
        resolved, _ = fl.resolve(name, spec["use"]["flags"], entry["flags"], db)
        print(f"{name} — {db[name]['description']}")
        for flag, info in sorted(db[name]["flags"].items()):
            mark = "+" if resolved.get(flag) else "-"
            print(f"  {mark}{flag:<12} {info.get('desc', '')}  (default {'on' if info.get('default') else 'off'})")
        return 0
    if cmd == "backend":
        if not rest:
            print(spec["lyon"]["backend"])
            return 0
        if rest[0] not in BACKENDS:
            print("lyon: backend must be one of " + ", ".join(BACKENDS), file=sys.stderr)
            return 2
        _need_root(args)
        spec["lyon"]["backend"] = rest[0]
        _save_spec(args, spec)
        print("default backend: " + rest[0])
        return 0
    if cmd == "generations":
        for g in engine.list_generations(args.root):
            print(f"  {g['n']:>3}  {g['time']}  {g['packages']} packages")
        return 0
    if cmd == "rollback":
        _need_root(args)
        gens = engine.list_generations(args.root)
        if not gens:
            print("lyon: no generations yet", file=sys.stderr)
            return 1
        target = int(rest[0]) if rest else (gens[-2]["n"] if len(gens) > 1 else gens[-1]["n"])
        actions, n = engine.rollback(target, runner, db, root=args.root, spec_path=_spec_path(args) if not args.dry_run else None)
        _show_actions(actions)
        if n:
            print(f"Rolled back to the contents of generation {target}; saved as generation {n}.")
        return 0
    if cmd == "verify":
        problems = engine.verify(spec, state, db, None if args.dry_run or args.root else runner)
        if not problems:
            print("In sync: spec, records and installed files agree.")
            return 0
        print("Drift found:")
        for p in problems:
            print("  " + p)
        return 3
    print(HELP)
    return 2
