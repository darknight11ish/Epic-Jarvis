"""test_vault_graph.py - the vault reader (jarvis_vault_graph.py).

    python3 backend/test_vault_graph.py

Offline and stdlib-only. Every vault here is MADE UP in a temp folder: no real
note of the owner's is ever read. The reader is read-only, and a test proves it.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_BEFORE = set(sys.modules)
import jarvis_vault_graph as V  # noqa: E402
_NEW = set(sys.modules) - _BEFORE

PASSED, FAILED = [], []
TMP: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def vault(files: dict) -> Path:
    holder = tempfile.TemporaryDirectory(prefix="jarvis-vg-")
    TMP.append(holder)
    root = Path(holder.name)
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


BASE = {
    "Home.md": "# Home\nSee [[Plan]] and [[Ideas|my ideas]] and [[Missing Note]].\n",
    "Plan.md": "---\ntags: [project, work/q1]\naliases: [The Plan, roadmap]\n---\n# Plan\n## Steps\nBack to [[Home]]. Uses [[Ideas#Later]]. #todo\n",
    "Ideas.md": "# Ideas\n## Later\nNothing links out. Tagged #Project\n",
    "Lonely.md": "# Lonely\nNo links at all.\n",
    "sub/Deep.md": "# Deep\nLinks [[roadmap]] and [[Home]] and [[sub/Deep]].\n",
    ".obsidian/workspace.md": "[[Plan]] hidden\n",
    "notes.txt": "[[Plan]] not markdown\n",
}


def t_reads_the_notes_and_skips_hidden_and_non_markdown():
    g = V.build(vault(BASE))
    check("four visible notes plus the nested one", sorted(g.notes) ==
          ["Home.md", "Ideas.md", "Lonely.md", "Plan.md", "sub/Deep.md"], str(sorted(g.notes)))
    check("the .obsidian folder is never read", ".obsidian/workspace.md" not in g.notes)
    check("a .txt file is not a note", "notes.txt" not in g.notes)
    check("title is the file name without .md", g.notes["sub/Deep.md"].title == "Deep")


def t_frontmatter_aliases_and_tags():
    g = V.build(vault(BASE))
    p = g.notes["Plan.md"]
    check("aliases come from frontmatter", p.aliases == ("The Plan", "roadmap"), str(p.aliases))
    check("frontmatter and inline tags are merged, lower case",
          set(p.tags) == {"project", "work/q1", "todo"}, str(p.tags))
    check("inline tag case is folded (#Project == project)", "project" in g.notes["Ideas.md"].tags)
    check("headings are read with their level", p.headings == ((1, "Plan"), (2, "Steps")), str(p.headings))


def t_frontmatter_block_list_and_odd_input():
    g = V.build(vault({
        "A.md": "---\ntags:\n  - alpha\n  - \"beta\"\naliases: Solo\n---\nbody\n",
        "B.md": "---\nnot yaml at all : : [\n---\ntext #ok\n",
        "C.md": "---\ntitle: never closed\ntext\n",
        "D.md": "﻿# bom note\n[[A]]\n",
    }))
    check("a block list of tags is read", set(g.notes["A.md"].tags) == {"alpha", "beta"}, str(g.notes["A.md"].tags))
    check("a single alias string is read", g.notes["A.md"].aliases == ("Solo",))
    check("odd frontmatter does not stop the vault from being read", "B.md" in g.notes and "ok" in g.notes["B.md"].tags)
    check("an unclosed frontmatter block is just text", "C.md" in g.notes)
    check("a byte-order mark is tolerated", g.notes["D.md"].links == ("A.md",))


def t_links_resolve_by_name_alias_and_path():
    g = V.build(vault(BASE))
    check("[[Plan]] and [[Ideas|shown]] resolve", g.notes["Home.md"].links == ("Plan.md", "Ideas.md"), str(g.notes["Home.md"].links))
    check("a heading link points at the note", "Ideas.md" in g.notes["Plan.md"].links)
    check("an alias resolves ([[roadmap]] -> Plan)", "Plan.md" in g.notes["sub/Deep.md"].links)
    check("a folder path link resolves", g.find("sub/Deep") == "sub/Deep.md")
    check("find() takes a name, an alias and a [[link]]", g.find("plan") == "Plan.md" and g.find("The Plan") == "Plan.md" and g.find("[[Home|h]]") == "Home.md")
    check("find() of nothing is None", g.find("nothing here") is None and g.find("") is None)


def t_ambiguous_names_pick_the_shortest_path_every_time():
    files = {"a/Note.md": "x", "b/deeper/Note.md": "y", "Note.md": "z", "Link.md": "[[Note]]"}
    g = V.build(vault(files))
    check("the top-level note wins", g.notes["Link.md"].links == ("Note.md",))
    g2 = V.build(vault({"b/deeper/Note.md": "y", "a/Note.md": "x", "Link.md": "[[Note]]"}))
    check("then the shorter path", g2.notes["Link.md"].links == ("a/Note.md",))


def t_broken_links_and_attachments():
    g = V.build(vault({**BASE, "Pics.md": "![[photo.png]] and [[scan.PDF]] and [[nowhere]]\n"}))
    broken = g.broken_links()
    check("a link to no note is broken", ("Home.md", "Missing Note") in broken, str(broken))
    check("an image or PDF embed is not broken", not any(t in ("photo.png", "scan.PDF") for _, t in broken))
    check("a plain missing name is broken", ("Pics.md", "nowhere") in broken)


def t_code_is_ignored():
    g = V.build(vault({
        "Code.md": "Real [[Real]]\n```\n[[Fake]]\n# not a heading\n#nottag\n```\nand `[[AlsoFake]]`\n~~~\n[[Tilde]]\n~~~\n",
        "Real.md": "r",
    }))
    n = g.notes["Code.md"]
    check("links in fenced code are ignored", n.links == ("Real.md",) and not n.unresolved, f"{n.links} {n.unresolved}")
    check("headings and tags in code are ignored", not n.headings and not n.tags, f"{n.headings} {n.tags}")


def t_tags_are_not_confused_with_other_hashes():
    g = V.build(vault({"T.md": "C# and a#b and #123 and http://x/#anchor and #real and #nest/ed\n# Heading words\n"}))
    check("only real tags are found", set(g.notes["T.md"].tags) == {"real", "nest/ed"}, str(g.notes["T.md"].tags))
    check("a heading is a heading and not a tag", g.notes["T.md"].headings == ((1, "Heading words"),))


def t_backlinks_orphans_isolated():
    g = V.build(vault(BASE))
    check("backlinks of Plan", g.backlinks("Plan.md") == ["Home.md", "sub/Deep.md"], str(g.backlinks("Plan.md")))
    check("a note never counts as its own backlink", "sub/Deep.md" not in g.backlinks("sub/Deep.md"))
    check("orphans have no links in", g.orphans() == ["Lonely.md", "sub/Deep.md"], str(g.orphans()))
    check("isolated has none in or out", g.isolated() == ["Lonely.md"], str(g.isolated()))
    check("outgoing of Ideas is empty", g.outgoing("Ideas.md") == [])
    check("unknown path gives empty answers", g.backlinks("x.md") == [] and g.outgoing("x.md") == [])


def t_tags_lookup_includes_nested():
    g = V.build(vault(BASE))
    check("by_tag finds the tag", g.by_tag("#project") == ["Ideas.md", "Plan.md"], str(g.by_tag("project")))
    check("a parent tag finds nested ones", g.by_tag("work") == ["Plan.md"])
    check("a prefix of a word is not a parent tag", g.by_tag("proj") == [])
    check("all_tags counts, most used first", list(g.all_tags())[0] == "project" and g.all_tags()["project"] == 2)


def t_stale_uses_the_modified_time():
    root = vault({"Old.md": "o", "New.md": "n"})
    old = time.time() - 400 * 86400
    os.utime(root / "Old.md", (old, old))
    g = V.build(root)
    check("a year-old note is stale at 180 days", g.stale(180) == ["Old.md"], str(g.stale(180)))
    check("nothing is stale at 1000 days", g.stale(1000) == [])
    check("an injected clock is used", g.stale(1, now=time.time() + 5 * 86400) == ["Old.md", "New.md"])


def t_related_by_links_is_explainable_and_stable():
    g = V.build(vault({
        "A.md": "[[X]] [[Y]]", "B.md": "[[X]] [[Y]]", "C.md": "[[Z]]",
        "X.md": "x", "Y.md": "y", "Z.md": "z",
    }))
    r = g.related("A.md")
    check("a note sharing both targets ranks first", r and r[0] == ("B.md", 4), str(r))
    check("a note sharing nothing is absent", "C.md" not in dict(r))
    check("the note itself is never listed", "A.md" not in dict(r))
    check("limit is honoured", len(g.related("A.md", limit=1)) == 1)
    check("unknown note gives empty", g.related("nope.md") == [])


def t_bad_input_is_counted_not_raised():
    root = vault({"Good.md": "g"})
    (root / "Bin.md").write_bytes(b"\xff\xfe\x00bad")
    big = root / "Big.md"
    big.write_text("x" * 100, encoding="utf-8")
    old = V.MAX_NOTE_BYTES
    V.MAX_NOTE_BYTES = 50
    try:
        g = V.build(root)
    finally:
        V.MAX_NOTE_BYTES = old
    check("a non-utf8 note is skipped and counted", g.skipped["not_utf8"] == 1 and "Bin.md" not in g.notes, str(g.skipped))
    check("a note over the size cap is skipped and counted", g.skipped["too_big"] >= 1)
    check("the good note is still read", "Good.md" in g.notes)
    check("a missing folder gives an empty graph", V.build(root / "nope").notes == {})


def t_a_symlink_out_of_the_vault_is_not_followed():
    root = vault({"In.md": "i"})
    outside = vault({"Secret.md": "secret [[In]]"})
    try:
        os.symlink(outside / "Secret.md", root / "Link.md")
    except (OSError, NotImplementedError, AttributeError):
        print("SKIPPED  the symlink check - this system cannot make a symlink. It did NOT run, and it did NOT pass.")
        return
    g = V.build(root)
    check("a file symlinked from outside is skipped", "Link.md" not in g.notes and g.skipped["outside_vault"] == 1, str(g.skipped))


def t_it_never_writes():
    root = vault(BASE)
    before = {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
              for p in root.rglob("*") if p.is_file()}
    g = V.build(root)
    g.related("Home.md"); g.stale(1); g.broken_links(); g.orphans()
    after = {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
             for p in root.rglob("*") if p.is_file()}
    check("every file is byte-for-byte and time-for-time unchanged", before == after)
    src = (HERE / "jarvis_vault_graph.py").read_text(encoding="utf-8")
    check("the source has no write, delete or network call",
          not any(w in src for w in ("write_text", "write_bytes", "open(", "unlink", "rmtree", "rename(",
                                      "urllib", "socket", "requests", "subprocess")))


def t_it_is_stdlib_only_and_ascii():
    check("it imports nothing outside the standard library",
          not [m for m in _NEW if m.split(".")[0] in ("requests", "numpy", "yaml", "httpx", "ollama")], str(sorted(_NEW)[:8]))
    src = (HERE / "jarvis_vault_graph.py").read_bytes()
    check("the module is plain ASCII", all(b < 128 for b in src))


def t_the_same_vault_gives_the_same_answers():
    r = vault(BASE)
    a, b = V.build(r), V.build(r)
    check("two builds agree", [(p, n.links, n.tags) for p, n in sorted(a.notes.items())] ==
          [(p, n.links, n.tags) for p, n in sorted(b.notes.items())])


def t_the_protection_hook_keeps_blocked_notes_unopened():
    root = vault({"Open.md": "# Open\nhello\n", "Hidden/Secret.md": "# Secret\nno\n", "Also.md": "# Also\n[[Secret]]\n"})
    asked = []

    def blocked(p):
        asked.append(Path(p).name)
        return Path(p).name == "Hidden"
    g = V.build(root, blocked)
    check("a blocked folder's notes are not in the graph", sorted(g.notes) == ["Also.md", "Open.md"], str(sorted(g.notes)))
    check("it is counted as protected, and a link into it is broken, not followed",
          g.skipped["protected"] == 1 and list(g.notes["Also.md"].unresolved) == ["Secret"], str((g.skipped, g.notes["Also.md"].unresolved)))

    def breaks(p):
        raise RuntimeError("list unreadable")
    check("a check that cannot answer blocks everything (fails closed)", V.build(root, breaks).notes == {})
    check("with no check the reader behaves as before", len(V.build(root).notes) == 3)


def main() -> int:
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    print(f"FAIL {name} raised\n{traceback.format_exc()}")
    finally:
        for holder in TMP:
            holder.cleanup()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
