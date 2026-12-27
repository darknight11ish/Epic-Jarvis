#!/usr/bin/env python3
"""Report how tangled the backend is. It reports and never blocks.

    python3 tools/report_tangle.py                the summary
    python3 tools/report_tangle.py --list         every wrong-way link as well
    python3 tools/report_tangle.py --json         the same facts for a program

WHY

Atlas is being separated into a safety floor, a core and add-ons, step by step.
`tools/addon_map.json` is the draft map of which is which. This tool reads that
map and the code and says where the code does not match it yet, so the numbers
can be watched going down. It is not wired into CI and no finding fails it.

WHAT IT COUNTS, in `jarvis-backend/*.py` without the tests

  * map gaps: features or files the map does not name, or names and are gone;
  * loops: files that can reach each other through imports, both counting every
    import and counting only those made when a file is first loaded;
  * wrong-way links: a safety-floor file using the core or an add-on, a core
    file using an add-on, or one add-on group using another;
  * twins: files that are identical in `backend/` and `jarvis-backend/`;
  * the biggest files.

WHAT IT CANNOT SEE

It reads the source and runs none of it. It sees `import`, `from ... import`,
and `_module("jarvis_x")`, `import_module("jarvis_x")` or `__import__` with the
name written out. A name built at run time is missed, so the true numbers can
only be higher. It does not look at the desktop or phone apps.

EXIT CODES: 0 it reported, whatever it found. 3 not checked (the map or the
code could not be read), because a report that read nothing is not a clean one.
"""
from __future__ import annotations

import argparse
import ast
import collections
import json
import sys
import warnings
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAP = Path("tools") / "addon_map.json"
BASE = "jarvis-backend"
PATCHES = "backend"
LOADERS = {"_module", "import_module", "__import__"}


class NotChecked(Exception):
    pass


def _named(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [a.name.split(".")[0] for a in node.names]
    if isinstance(node, ast.ImportFrom) and node.module and not node.level:
        return [node.module.split(".")[0]]
    if isinstance(node, ast.Call) and node.args:
        func = node.func
        name = getattr(func, "id", getattr(func, "attr", ""))
        first = node.args[0]
        if name in LOADERS and isinstance(first, ast.Constant) and isinstance(first.value, str):
            return [first.value.split(".")[0]]
    return []


def _walk_at_load(node: ast.AST):
    """Everything that runs when the file is loaded: not function bodies."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        yield child
        yield from _walk_at_load(child)


def read_code(root: Path):
    files = sorted(p for p in (root / BASE).glob("*.py") if not p.name.startswith("test_"))
    if not files:
        raise NotChecked(f"no Python files under {BASE}/")
    names = {p.stem for p in files}
    every, at_load, lines = {}, {}, {}
    for path in files:
        try:
            source = path.read_text(encoding="utf-8")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(source)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            raise NotChecked(f"could not read {path.name}: {exc}") from exc
        me = path.stem
        lines[me] = source.count("\n")
        every[me] = {n for node in ast.walk(tree) for n in _named(node) if n in names and n != me}
        at_load[me] = {n for node in _walk_at_load(tree) for n in _named(node) if n in names and n != me}
    return every, at_load, lines


def loops(graph: dict) -> list[list[str]]:
    """Groups of files that can all reach each other (Tarjan, without recursion)."""
    index, low, stack, on_stack, found = {}, {}, [], set(), []
    for start in sorted(graph):
        if start in index:
            continue
        work = [(start, iter(sorted(graph[start])))]
        index[start] = low[start] = len(index)
        stack.append(start)
        on_stack.add(start)
        while work:
            node, rest = work[-1]
            for nxt in rest:
                if nxt not in index:
                    index[nxt] = low[nxt] = len(index)
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(sorted(graph[nxt]))))
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    group = []
                    while True:
                        member = stack.pop()
                        on_stack.discard(member)
                        group.append(member)
                        if member == node:
                            break
                    if len(group) > 1:
                        found.append(sorted(group))
    return sorted(found, key=len, reverse=True)


def wrong_way(every: dict, layers: dict) -> dict:
    kinds = {"floor uses core": [], "floor uses add-on": [], "core uses add-on": [],
             "add-on uses another add-on": []}
    for user, used_set in sorted(every.items()):
        for used in sorted(used_set):
            a, b = layers.get(user), layers.get(used)
            if a is None or b is None or a == b or b == "floor":
                continue
            if a == "floor":
                kinds["floor uses core" if b == "core" else "floor uses add-on"].append((user, used))
            elif a == "core" and b != "core":
                kinds["core uses add-on"].append((user, used))
            elif a != "core" and b != "core":
                kinds["add-on uses another add-on"].append((user, used))
    return kinds


def twins(root: Path) -> dict:
    same = differ = 0
    for path in (root / BASE).glob("*"):
        other = root / PATCHES / path.name
        if path.is_file() and other.is_file():
            if path.read_bytes() == other.read_bytes():
                same += 1
            else:
                differ += 1
    return {"identical": same, "different": differ}


def build(root: Path) -> dict:
    try:
        plan = json.loads((root / MAP).read_text(encoding="utf-8"))
        layers, feature_map, groups = plan["modules"], plan["features"], plan["groups"]
        features = json.loads((root / "features" / "features.json").read_text(encoding="utf-8"))
        ids = {f["id"] for f in features}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise NotChecked(f"could not read the map or the feature list: {exc!r}") from exc
    every, at_load, lines = read_code(root)
    known = {"floor", "core", *groups}
    all_loops, load_loops = loops(every), loops(at_load)
    links = wrong_way(every, layers)
    return {
        "map": {
            "features not in the map": sorted(ids - set(feature_map)),
            "features the map names that are gone": sorted(set(feature_map) - ids),
            "files not in the map": sorted(set(every) - set(layers)),
            "files the map names that are gone": sorted(set(layers) - set(every)),
            "labels that are no layer or group": sorted(
                (set(layers.values()) | set(feature_map.values())) - known),
        },
        "files": len(every),
        "lines": sum(lines.values()),
        "layers": dict(sorted(collections.Counter(layers.get(m, "not in the map") for m in every).items())),
        "largest loop, every import": len(all_loops[0]) if all_loops else 0,
        "largest loop, imports at load": len(load_loops[0]) if load_loops else 0,
        "wrong-way links": links,
        "twins": twins(root),
        "biggest files": sorted(lines.items(), key=lambda kv: (-kv[1], kv[0]))[:10],
    }


def show(report: dict, every_link: bool) -> str:
    out = ["TANGLE REPORT (information only: nothing here blocks anything)", ""]
    out.append(f"Backend files: {report['files']}, lines: {report['lines']}")
    out.append(f"Largest loop, counting every import:    {report['largest loop, every import']} files")
    out.append(f"Largest loop, counting imports at load: {report['largest loop, imports at load']} files")
    t = report["twins"]
    out.append(f"Twin files in {PATCHES}/ and {BASE}/: {t['identical']} identical, {t['different']} different")
    out += ["", "Wrong-way links (the draft map's rule: use your own layer or one below):"]
    for kind, pairs in report["wrong-way links"].items():
        out.append(f"  {kind}: {len(pairs)}")
        if every_link:
            out += [f"      {a} -> {b}" for a, b in pairs]
    worst = collections.Counter(a for pairs in report["wrong-way links"].values() for a, _ in pairs)
    out.append("  files with the most: " + ", ".join(f"{m} {n}" for m, n in worst.most_common(8)))
    out += ["", "Biggest files (lines):"]
    out += [f"  {n:>7}  {m}" for m, n in report["biggest files"]]
    out += ["", "Map gaps (label new things in tools/addon_map.json):"]
    for what, items in report["map"].items():
        out.append(f"  {what}: {len(items)}" + (f" ({', '.join(items[:12])}"
                   + (", ..." if len(items) > 12 else "") + ")" if items else ""))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Report how tangled the backend is. Never blocks.")
    ap.add_argument("--list", action="store_true", help="print every wrong-way link")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--root", type=Path, default=REPO, help="the repository to read")
    args = ap.parse_args(argv)
    try:
        report = build(args.root)
    except NotChecked as exc:
        print(f"not checked: {exc}")
        return 3
    print(json.dumps(report, indent=1) if args.json else show(report, args.list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
