#!/usr/bin/env python3
"""check_patch_health.py - say, patch by patch, how much of it the base already has.

WHY THIS EXISTS (2026-12-11, option A of the owner's patch-setup choice)

`scripts/apply-patches.ps1` applies about 180 patches, in order, to the owner's
backend. The published base (`jarvis-backend/`) is re-taken from a patched
backend, so most patches' lines are already in it, and nobody could say which.
This tool answers that, read-only, from files in this repository:

  folded   90% or more of the patch's added code lines are already in the base
  partly   50% to 90%
  carries  under 50%: the patch still holds real content the base lacks
  no-code  the patch adds no code line (comments or blank lines only)

It also keeps a STAMP per patch in `backend/patch-stamps.json`: the band it was
measured in, and a fingerprint of the base files it touches. The stamp is
written by this tool (`--write`), never by hand, so it cannot drift on purpose.

WHAT IT DOES AND DOES NOT DO
  * Default run: reads, prints a table, prints WARNINGS, exits 0.
  * It exits 1 only for a patch that is in the apply list and has no stamp
    (a new patch must be stamped with `--write`), or a stamp file that is not
    valid. A band that moved, or a base that changed since the stamp, is only a
    warning: it means "look again", not "broken".
  * It NEVER removes or edits a patch. Retiring a patch is a separate, reviewed
    change, because many suites read the patch files themselves.
  * "Already in the base" is a line count, not a proof the patch would apply.
    Whether a patch applies to the owner's live files can only be measured on
    that PC, by running `apply-patches.ps1`.

USAGE
  python3 tools/check_patch_health.py            # table + warnings
  python3 tools/check_patch_health.py --write    # (re)write backend/patch-stamps.json
  python3 tools/check_patch_health.py --report   # markdown table on stdout
Standard library only.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PS1 = ROOT / "scripts" / "apply-patches.ps1"
PATCH_DIR = ROOT / "backend"
BASE_DIR = ROOT / "jarvis-backend"
STAMPS = PATCH_DIR / "patch-stamps.json"
MIN_LINE = 12  # shorter added lines ("return x", "}") match anywhere and prove nothing


def patch_names(ps1_text: str) -> list:
    """The patch file names in `$PATCHES`, in order."""
    block = re.search(r"\$PATCHES\s*=\s*@\((.*?)\n\)", ps1_text, re.S)
    if not block:
        raise ValueError("could not find the $PATCHES list in apply-patches.ps1")
    return re.findall(r"^\s*'([^']+\.patch)'", block.group(1), re.M)


def added_lines(patch_text: str) -> dict:
    """{target file: [added code lines]} for one patch (comments and short lines dropped)."""
    out, current = {}, None
    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:].strip()
            out.setdefault(current, [])
        elif current and line.startswith("+") and not line.startswith("+++"):
            text = line[1:].strip()
            if len(text) >= MIN_LINE and not text.startswith("#"):
                out[current].append(text)
    return out


def band(total: int, found: int) -> str:
    if total == 0:
        return "no-code"
    ratio = found / total
    return "folded" if ratio >= 0.9 else "partly" if ratio >= 0.5 else "carries"


def fingerprint(files, base_dir: Path) -> str:
    """Short hash of the base files a patch touches (a missing file counts as empty)."""
    h = hashlib.sha256()
    for name in sorted(files):
        p = base_dir / name
        h.update(name.encode() + b"\0")
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:12]


def measure(patch_path: Path, base_dir: Path) -> dict:
    per_file = added_lines(patch_path.read_text(encoding="utf-8", errors="replace"))
    total = found = 0
    for name, lines in per_file.items():
        p = base_dir / name
        have = (set(s.strip() for s in p.read_text(encoding="utf-8", errors="replace").splitlines())
                if p.exists() else set())
        total += len(lines)
        found += sum(1 for s in lines if s in have)
    return {"band": band(total, found), "added": total, "in_base": found,
            "files": sorted(per_file), "fingerprint": fingerprint(per_file, base_dir)}


def measure_all(ps1=PS1, patch_dir=PATCH_DIR, base_dir=BASE_DIR) -> dict:
    result = {}
    for name in patch_names(Path(ps1).read_text(encoding="utf-8")):
        path = Path(patch_dir) / name
        if path.exists():
            result[name] = measure(path, Path(base_dir))
    return result


def compare(measured: dict, stamps: dict) -> tuple:
    """(errors, warnings) of the measurement against the stored stamps."""
    errors, warnings = [], []
    stamped = stamps.get("patches", {}) if isinstance(stamps, dict) else {}
    for name, m in measured.items():
        s = stamped.get(name)
        if not isinstance(s, dict):
            errors.append(f"{name}: no stamp - run `python3 tools/check_patch_health.py --write`")
            continue
        if s.get("band") != m["band"]:
            warnings.append(f"{name}: was '{s.get('band')}' when stamped, is '{m['band']}' now")
        elif s.get("fingerprint") != m["fingerprint"]:
            warnings.append(f"{name}: the base files it touches changed since it was stamped - look again")
    for name in stamped:
        if name not in measured:
            warnings.append(f"{name}: stamped but no longer in the apply list or on disk - drop its stamp")
    return errors, warnings


def stamp_document(measured: dict) -> dict:
    return {"note": "Written by tools/check_patch_health.py --write. Do not edit by hand.",
            "patches": {n: {"band": m["band"], "fingerprint": m["fingerprint"]}
                        for n, m in measured.items()}}


def report(measured: dict) -> str:
    lines = ["| Patch | Band | Added | In base | Files |", "|--|--|--|--|--|"]
    for n, m in measured.items():
        lines.append(f"| {n} | {m['band']} | {m['added']} | {m['in_base']} | {', '.join(m['files'])} |")
    return "\n".join(lines)


def main(argv) -> int:
    measured = measure_all()
    if "--report" in argv:
        print(report(measured))
        return 0
    if "--write" in argv:
        STAMPS.write_text(json.dumps(stamp_document(measured), indent=1, sort_keys=True) + "\n",
                          encoding="utf-8")
        print(f"wrote {STAMPS.relative_to(ROOT)} ({len(measured)} patches)")
        return 0
    counts = {}
    for m in measured.values():
        counts[m["band"]] = counts.get(m["band"], 0) + 1
    print("patch health:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())),
          f"({len(measured)} patches)")
    try:
        stamps = json.loads(STAMPS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR the stamp file is missing or not valid JSON: {exc}")
        return 1
    errors, warnings = compare(measured, stamps)
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    if not errors:
        print("ok    every patch in the apply list has a stamp")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
