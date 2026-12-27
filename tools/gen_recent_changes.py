#!/usr/bin/env python3
"""Generate `backend/jarvis_recent_changes.py` from the record, and check it.

    py -3 tools/gen_recent_changes.py
    py -3 tools/gen_recent_changes.py --check

WHY THIS EXISTS

The owner asked (2026-11-07, the feature self-awareness audit): *"what changed
in your last update?"* The live backend answered it with a model, which said
"I haven't changed" or invented a list. The newest real changes are written in
this repository - `CHANGELOG.md` and the newest files under `changelog.d/` -
but the folder the owner actually RUNS has neither file, so the backend cannot
read them at runtime.

So the bullets are turned into a shipped Python module
(`backend/jarvis_recent_changes.py`), the same way
`tools/gen_feature_guide_catalogue.py` turns `features/features.json` into
`backend/jarvis_feature_catalogue.py`: a module can travel to the live folder,
a file that is not copied cannot. `--check` fails when the committed module is
stale, so the answer cannot drift from the record.

WHO REGENERATES IT (the owner's ruling Q2, 2026-11-15). A pull request adds a
`changelog.d/` fragment and does NOT re-take this module. It could not: the
module is generated from the tree, so every PR that adds a fragment rewrites
the same two files (this one's output and its `jarvis-backend/` twin), and two
such PRs always rewrite the same lines. `main` owns it instead, exactly as it
owns the self-code map: `.github/workflows/self-code-map.yml` runs `--check`
after every merge and names the one command when it is behind. So a committed
module may legitimately be ONE MERGE OLD on a pull request, which is why the
required suite checks it differently there - every bullet it carries must be a
real bullet of the record **in the record's own order** (a subsequence of
`all_bullets()`, not necessarily a contiguous run, because a fragment can leave
`changelog.d/` when the changelog roll folds it in) - and byte-exact freshness
is demanded only when `JARVIS_RECENT_CHANGES_STRICT=1`. See
`backend/test_self_knowledge_honesty.py`.

The VERSION is deliberately NOT baked in: the module reads `VERSION` beside
itself at answer time (as `jarvis_self_portrait` does), so a build number on
the owner's PC can never disagree with the text.

DETERMINISTIC BY CONSTRUCTION: no clock, no environment, no ordering that a
filesystem could vary - fragments are sorted by file name (they are
date-prefixed), the CHANGELOG is read in file order, duplicates are dropped and
each title is cut to a fixed length.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CHANGELOG = REPO / "CHANGELOG.md"
FRAGMENTS = REPO / "changelog.d"
TARGET = REPO / "backend" / "jarvis_recent_changes.py"
#: The published base's copy. `backend/<file>` and `jarvis-backend/<file>` are kept
#: equal, and the self-code map's generator writes both of its copies in one run for
#: exactly that reason. This tool wrote only `TARGET` until 2026-11-16, and the cost
#: was measured: `--check` answered "ok" on a tree where `tools/check_stale_twins.py`
#: (the `audit` job) called the twin stale, so the documented refresh - run the
#: generator, open one pull request with only the generated files - could not produce
#: a green pull request without a third file copied by hand.
TWIN = REPO / "jarvis-backend" / "jarvis_recent_changes.py"

#: How many bullets the module carries. The answer shows two or three; a
#: couple more are kept so the fixed phrases have something to say without a
#: regeneration for every small bump.
KEEP = 5
#: One bullet's longest form, in characters. The answer must stay short enough
#: to read aloud in Live.
MAX_CHARS = 220

_BOLD_TITLE = re.compile(r"^-\s+\*\*(.+?)\*\*", re.MULTILINE)
_DATE_TAIL = re.compile(r"\s*\((?:19|20)\d\d(?:-\d\d){0,2}[^)]*\)\s*[.:]?\s*$")


def _clean(title: str) -> str:
    """Strip markdown and the record's trailing date; one readable line."""
    text = " ".join(str(title or "").split())
    text = _DATE_TAIL.sub("", text).strip()
    text = text.strip("*_` ").rstrip(".:; ")
    if len(text) > MAX_CHARS:
        cut = text[:MAX_CHARS].rsplit(" ", 1)[0]
        text = cut.rstrip(".:;,") + "..."
    return text


def _fragment_bullets(limit=None) -> list:
    """Titles from changelog.d fragments, newest file name first.

    `limit=None` reads EVERY fragment, which is what the honesty check needs:
    a fragment that has just left this folder for the changelog is still a real
    bullet, and a module that carries it is not lying.
    """
    out = []
    if not FRAGMENTS.is_dir():
        return out
    for path in sorted(FRAGMENTS.glob("*.md"), key=lambda p: p.name, reverse=True):
        if path.name.lower() == "readme.md":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = _BOLD_TITLE.search(text)
        if not m:
            continue
        title = _clean(m.group(1))
        if title:
            out.append(title)
        if limit is not None and len(out) >= limit:
            break
    return out


def _changelog_bullets(limit=None) -> list:
    """Bullets the rolled changelog itself carries, in file order.

    `limit=None` reads the whole roll, so a bullet that has dropped below the
    newest few is still recognisable as the record's own.
    """
    out = []
    try:
        text = CHANGELOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for m in _BOLD_TITLE.finditer(text):
        title = _clean(m.group(1))
        if title:
            out.append(title)
        if limit is not None and len(out) >= limit:
            break
    return out


def all_bullets() -> list:
    """EVERY bullet the record carries, newest first, no duplicates.

    The module ships only the newest `KEEP` of these, but the check that
    supervises the module reads this whole list: a pull request that adds a
    fragment slides the committed module down by exactly one, so the module is
    a contiguous WINDOW of this list and stays honest while it does. Callers
    that want what the module carries want `bullets()`, not this.
    """
    seen, out = set(), []
    for title in _fragment_bullets() + _changelog_bullets():
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(title)
    return out


def bullets() -> list:
    """The newest user-visible bullets, newest first, no duplicates."""
    return all_bullets()[:KEEP]


#: How many dated entries the module carries for "what is new since ..." and
#: for the facts the model is given (jarvis_atlas_facts.py).
KEEP_ENTRIES = 160
#: One entry's detail, in characters, after its title.
DETAIL_CHARS = 420
_DATE = re.compile(r"20\d\d-\d\d-\d\d")
_ENTRY = re.compile(r"^-\s+\*\*(.+?)\*\*(.*?)(?=^-\s|^#|\Z)", re.MULTILINE | re.DOTALL)


def _detail(text: str) -> str:
    """An entry's words after its title, plain and cut at a sentence."""
    words = " ".join(str(text or "").replace("`", "").replace("**", "").split())
    words = _DATE_TAIL.sub("", words).strip(" :.-")
    if len(words) <= DETAIL_CHARS:
        return words
    cut = words[:DETAIL_CHARS]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[: end + 1] if end > DETAIL_CHARS // 2 else cut.rsplit(" ", 1)[0] + "..."


def _entry(m, date: str = "") -> tuple:
    if not date:
        found = _DATE.search(m.group(1)) or _DATE.search(m.group(2)[:400])
        date = found.group(0) if found else ""
    return (date, _clean(m.group(1)), _detail(m.group(2)))


def entries() -> list:
    """(date, title, detail) for the newest changes, newest first. The date is
    the fragment's own file name, or one written in the rolled bullet; ""
    when the record gives none."""
    got = []
    if FRAGMENTS.is_dir():
        for path in sorted(FRAGMENTS.glob("*.md"), key=lambda p: p.name, reverse=True):
            found = _DATE.match(path.name)
            if not found:
                continue
            m = _ENTRY.search(path.read_text(encoding="utf-8", errors="replace"))
            if m:
                got.append(_entry(m, found.group(0)))
    try:
        rolled = CHANGELOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        rolled = ""
    got.extend(_entry(m) for m in _ENTRY.finditer(rolled))
    seen, out = set(), []
    for row in got:
        if row[1] and row[1].lower() not in seen:
            seen.add(row[1].lower())
            out.append(row)
    return out[:KEEP_ENTRIES]


# A pop-up after an update lists new features first and bug fixes below. The
# entry says which it is inside its date, "(2026-12-27, fix)" or
# "(2026-12-27, feature)". An entry written before that has no word there, so
# its title is read instead; that is a guess and only decides which of the two
# lists the line sits under.
_TAG = re.compile(r"\((?:19|20)\d\d(?:-\d\d){0,2},\s*(fix|feature)\b", re.IGNORECASE)
_FIX_WORDS = re.compile(r"\b(fix|fixes|fixed|bug|broken|fails?|failed|no longer)\b", re.IGNORECASE)


def _is_fix(raw_title: str, body: str) -> bool:
    tag = _TAG.search(raw_title) or _TAG.search(body[:400])
    if tag:
        return tag.group(1).lower() == "fix"
    return bool(_FIX_WORDS.search(_clean(raw_title)))


def fixes(dated: list | None = None) -> list:
    """The titles among [entries] that are bug fixes, in the same order."""
    kinds: dict = {}
    texts = []
    if FRAGMENTS.is_dir():
        for path in sorted(FRAGMENTS.glob("*.md"), key=lambda p: p.name, reverse=True):
            if _DATE.match(path.name):
                m = _ENTRY.search(path.read_text(encoding="utf-8", errors="replace"))
                if m:
                    texts.append(m)
    try:
        rolled = CHANGELOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        rolled = ""
    texts.extend(_ENTRY.finditer(rolled))
    for m in texts:
        kinds.setdefault(_clean(m.group(1)).lower(), _is_fix(m.group(1), m.group(2)))
    rows = entries() if dated is None else dated
    return [row[1] for row in rows if kinds.get(row[1].lower())]


def render(items: list, dated: list | None = None) -> str:
    """The whole module's text, deterministic byte for byte."""
    header = (
        '"""jarvis_recent_changes.py - "what changed in your last update?",\n'
        "answered from the project's own record.\n"
        "\n"
        "GENERATED by tools/gen_recent_changes.py from CHANGELOG.md and the newest\n"
        "changelog.d fragments. DO NOT HAND-EDIT. The live backend folder carries\n"
        "neither of those files, so the newest user-visible bullets travel as data,\n"
        "exactly like jarvis_feature_catalogue.py carries the feature list.\n"
        "\n"
        "The VERSION is NOT baked in: it is read beside this module at answer time,\n"
        "so a build number can never disagree with the text.\n"
        "\n"
        "Regenerate with:  py -3 tools/gen_recent_changes.py\n"
        "Check it is current:  py -3 tools/gen_recent_changes.py --check\n"
        '"""\n'
        "from __future__ import annotations\n"
        "\n"
        "from pathlib import Path\n"
        "\n"
    )
    body = ["#: The newest user-visible changes on record, newest first. Each is the\n",
            "#: record's own bold title, with its trailing date removed.\n",
            "BULLETS = (\n"]
    for item in items:
        body.append(f"    {item!r},\n")
    body.append(")\n")
    body.append("\n#: (date, title, detail) for the newest changes, newest first: \"what is\n"
                "#: new since last week\", and the facts jarvis_atlas_facts.py hands\n"
                "#: the model.\n")
    body.append("ENTRIES = (\n")
    for row in (entries() if dated is None else dated):
        body.append(f"    {tuple(row)!r},\n")
    body.append(")\n")
    body.append("\n#: The titles in ENTRIES that are bug fixes. The rest are features.\n")
    body.append("FIXES = (\n")
    for title in fixes(dated):
        body.append(f"    {title!r},\n")
    body.append(")\n")
    tail = (
        "\n\n"
        "#: One fixed sentence for a record that carries nothing - never an\n"
        "#: invented list and never the model's guess.\n"
        "NO_RECORD_WORDS = (\n"
        '    "The newest changes are not written down beside the program on this PC, "\n'
        '    "so I will not guess.")\n'
        "\n\n"
        "def version() -> str:\n"
        '    """The VERSION beside this module, or "" when this PC has none."""\n'
        "    try:\n"
        '        text = (Path(__file__).resolve().parent / "VERSION").read_text(\n'
        '            encoding="utf-8", errors="replace").strip()\n'
        "    except OSError:\n"
        '        return ""\n'
        "    return text if text else \"\"\n"
        "\n\n"
        "def bullets(limit: int = 3) -> list:\n"
        '    """The newest bullets, at most `limit`, never a guess."""\n'
        "    try:\n"
        "        n = int(limit)\n"
        "    except (TypeError, ValueError):\n"
        "        n = 3\n"
        "    return [b for b in BULLETS if b][: max(0, n)]\n"
        "\n\n"
        "def answer(limit: int = 3) -> str:\n"
        '    """What changed in the last update: the version, then the real bullets."""\n'
        "    got = version()\n"
        "    lead = (f\"This PC runs Jarvis {got}.\" if got\n"
        '            else "The version is not written down beside the program on this PC.")\n'
        "    items = bullets(limit)\n"
        "    if not items:\n"
        "        return lead + \" \" + NO_RECORD_WORDS\n"
        "    listed = \"; \".join(item.rstrip(\".;\") for item in items)\n"
        "    return lead + \" The newest changes on record are: \" + listed + \".\"\n"
    )
    return header + "".join(body) + tail


def current_text(path=TARGET) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="fail when the committed module is stale; write nothing")
    ap.add_argument("--print", dest="show", action="store_true",
                    help="print the bullets found, one per line")
    args = ap.parse_args(argv)
    found = bullets()
    if args.show:
        for item in found:
            print(item)
        return 0
    text = render(found)
    if args.check:
        stale = [path for path in (TARGET, TWIN) if current_text(path) != text]
        if stale:
            for path in stale:
                print(f"OUT OF DATE: {path.relative_to(REPO).as_posix()} - "
                      "run python3 tools/gen_recent_changes.py", file=sys.stderr)
            return 1
        print(f"ok - {TARGET.relative_to(REPO).as_posix()} and its jarvis-backend/ "
              f"twin carry {len(found)} newest bullets")
        return 0
    for path in (TARGET, TWIN):
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(REPO).as_posix()} with {len(found)} newest bullets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
