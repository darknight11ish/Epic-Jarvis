"""test_protection_every_door.py - "Protected from Atlas" at the doors that the
folder list alone does not guard.

    python -B backend/test_protection_every_door.py

test_protection.py proves the check and the eleven doors it was built with.
This one (2026-12-30) drives the modules that open or write the OWNER's files
another way - a folder named in the settings file, a walk with its own rules,
a write into a folder that may only be read - each against a real protected
folder with a marker in it, and each once more with the protection off, so a
silent stand-in cannot pass. Its last part is a list: a new module that takes
its files from one of the owner's folders fails until it is written down here.

Real files in a temporary folder; no model, no network, no card.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import tempfile
import tokenize
import traceback
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_protection.py", "jarvis_documents.py", "jarvis_photo_search.py",
                "jarvis_screenshot_words.py", "jarvis_spending.py", "jarvis_office.py",
                "jarvis_transcripts.py", "jarvis_story_desk.py", "jarvis_notion_obsidian.py")

TMP = Path(os.path.realpath(tempfile.mkdtemp(prefix="jarvis-every-door-")))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["OPENJARVIS_HOME"] = str(TMP / "config")
os.environ["JARVIS_PROTECTION_STORE"] = str(TMP / "config" / "protected-items.json")
(TMP / "config").mkdir()
sys.path.append(str(HERE / "rebuilt"))

import jarvis_documents as DOCS  # noqa: E402
import jarvis_notion_obsidian as NOTION  # noqa: E402
import jarvis_office as OFFICE  # noqa: E402
import jarvis_photo_search as PHOTOS  # noqa: E402
import jarvis_protection as P  # noqa: E402
import jarvis_reading_log as LOG  # noqa: E402
import jarvis_screenshot_words as SHOTS  # noqa: E402
import jarvis_spending as MONEY  # noqa: E402
import jarvis_story_desk as DESK  # noqa: E402
import jarvis_transcripts as TR  # noqa: E402

PASSED, FAILED = [], []
MARK = "ZEBRAMARK"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {str(detail)[:900]}" if detail and not cond else ""))


def protect(*rows) -> None:
    """The list is exactly these (path, mode) rows."""
    P._reset_for_tests()
    P.save([{"id": f"prot_{i}", "kind": "folder" if Path(p).is_dir() else "file",
             "target": str(p), "mode": mode, "added": "2026-12-30T00:00:00Z",
             "added_by": "owner"} for i, (p, mode) in enumerate(rows)])


def folder(name: str) -> Path:
    d = TMP / name
    d.mkdir(parents=True)
    return d


# ------------------------------------------- photos and screenshots (pictures)

def t_photo_search_skips_what_is_blocked():
    root = folder("Photos")
    (root / "open").mkdir()
    (root / "private").mkdir()
    (root / "open" / "beach.jpg").write_bytes(b"open picture")
    (root / "open" / "one.jpg").write_bytes(b"one secret picture")
    (root / "private" / "scan.jpg").write_bytes(b"secret picture")
    log = LOG.Log(TMP / "photos.db", lambda: b"k" * 32)
    looked: list = []

    def index():
        looked.clear()
        PHOTOS._STATE.update(stop=False)
        PHOTOS.build_index(root, clean=lambda data: data, log=log, reader="stand-in",
                           describe=lambda data, *a, **k: looked.append(data) or f"a {MARK} thing",
                           settings=TMP / "none.json")

    protect((root / "private", "blocked"), (root / "open" / "one.jpg", "blocked"))
    index()
    check("photo search never opens a photo in a blocked folder, nor a blocked photo",
          looked == [b"open picture"], looked)
    check("... and lists neither", PHOTOS.list_photos(root) == ["open/beach.jpg"],
          PHOTOS.list_photos(root))
    protect()
    index()
    check("unblocked, both are read (so the check above could fail)", len(looked) == 2, looked)

    framework = {"photo_search": {"enabled": True, "folder": str(root)}}
    ask = lambda: PHOTOS.chat("find", MARK, framework=framework, log=log)  # noqa: E731
    check("its description can be found while it is not protected", "scan.jpg" in ask(), ask())
    protect((root / "private", "blocked"))
    check("a photo blocked AFTER it was indexed is no longer described in chat",
          "scan.jpg" not in ask() and "beach.jpg" in ask(), ask())
    protect((root, "blocked"))
    check("a blocked photos folder is not used at all, and it says why",
          PHOTOS.folder(framework) is None and "Protected from Atlas" in ask(), ask())
    protect()


def t_a_folder_protected_during_a_long_run_is_not_read():
    """The list of files is made first; describing them can take an hour."""
    root = folder("LongRun")
    (root / "later").mkdir()
    (root / "a.jpg").write_bytes(b"first")
    (root / "later" / "b.jpg").write_bytes(b"second")
    seen = []

    def clean(data):
        seen.append(data)
        protect((root / "later", "blocked"))
        return data

    try:
        PHOTOS._STATE.update(stop=False)
        PHOTOS.build_index(root, clean=clean, log=LOG.Log(TMP / "long.db", lambda: b"k" * 32),
                           reader="stand-in", describe=lambda _d: "a picture")
        check("a folder blocked while photos are being described is not read", seen == [b"first"], seen)
    finally:
        protect()


def t_screenshot_words_skip_what_is_blocked():
    root = folder("Screenshots")
    (root / "private").mkdir()
    (root / "a.png").write_bytes(b"open")
    (root / "private" / "b.png").write_bytes(b"secret")
    log = LOG.Log(TMP / "shots.db", lambda: b"k" * 32)
    seen: list = []

    def read():
        seen.clear()
        SHOTS._STATE.update(stop=False)
        SHOTS.build(root, read_words=lambda data: seen.append(data) or f"bill {MARK}",
                    log=log, problem="", settings=TMP / "none.json")

    protect((root / "private", "blocked"))
    read()
    check("the words in a blocked screenshot are never read", seen == [b"open"], seen)
    protect()
    read()
    check("unblocked, they are", seen == [b"secret"], seen)
    real = SHOTS.folder
    SHOTS.folder = lambda *_a, **_k: root
    try:
        ask = lambda: SHOTS.chat("find", MARK, framework={"screenshot_search": {"enabled": True}},  # noqa: E731
                                 log=log, settings=TMP / "none.json")[0]
        check("they can be found in chat", "private/b.png" in ask(), ask())
        protect((root / "private", "blocked"))
        check("... and not once the folder is blocked",
              "private/b.png" not in ask() and "a.png" in ask(), ask())
    finally:
        SHOTS.folder = real
        protect()


# ----------------------------------------------------------------- bank files

def t_the_bank_file_picker():
    root = folder("Bank")
    (root / "Taxes").mkdir()
    (root / "open.csv").write_text("Date,Amount\n2026-01-01,5\n", encoding="utf-8")
    secret = root / "Taxes" / f"{MARK}.csv"
    secret.write_text("Date,Amount\n2026-01-01,99\n", encoding="utf-8")
    peeked: list = []
    real = MONEY._peek_keys
    MONEY._peek_keys = lambda path, ext: peeked.append(os.path.basename(path)) or real(path, ext)
    try:
        protect((root / "Taxes", "blocked"))
        rows = MONEY.bank_files([str(root)], {})
        check("a blocked bank file is neither opened nor offered by the picker",
              peeked == ["open.csv"] and [r["name"] for r in rows] == ["open.csv"], (peeked, rows))
        check("... nor named to the model", MARK not in json.dumps(MONEY.list_files([str(root)])))
        protect()
        check("unblocked it is offered, without waiting for the list to be rebuilt",
              len(MONEY.bank_files([str(root)], {})) == 2)
        protect((secret, "blocked"))
        check("blocked again, it is gone at once",
              len(MONEY.bank_files([str(root)], {})) == 1)
    finally:
        MONEY._peek_keys = real
        protect()


# ------------------------------------------------------ writes into a folder

def t_office_files():
    out = folder("Papers")
    framework = {"office": {"enabled": True, "folder": str(out)}}
    plan = OFFICE.plan("document", "Report", [{"type": "text", "text": "hello"}],
                       framework=framework)
    check("an Office file can be planned there", plan.get("ok") is True, plan)
    for mode in ("readonly", "blocked"):
        protect((out, mode))
        got = OFFICE.create(plan, approved=True, framework=framework)
        check(f"... but is not written once the folder is {mode}, even after the yes",
              got["ok"] is False and "Protected from Atlas" in got["message"]
              and not list(out.iterdir()), got)
    protect()
    got = OFFICE.create(plan, approved=True, framework=framework)
    check("not protected, the same plan is written", got["ok"] is True, got)


def t_transcripts():
    root = folder("Recordings")
    recording = root / "talk.wav"
    recording.write_bytes(b"sound")
    output = root / "talk.transcript.md"
    decoded: list = []
    job = {"id": "j1", "recording": str(recording), "output": str(output)}

    def run():
        decoded.clear()
        TR._save_jobs([dict(job, state="waiting")])
        return TR.transcribe_job(
            job, decode=lambda src, _wav: decoded.append(src) or 1.0,
            transcribe=lambda _wav: {"segments": [], "why": ""},
            labels=lambda _s, _w: {"lines": [{"start": 0, "speaker": "A", "text": MARK}],
                                   "speakers": ["A"]})

    for mode in ("blocked", "readonly"):
        protect((root, mode))
        got = run()
        check(f"a queued recording whose folder became {mode} is not transcribed",
              decoded == [] and not output.exists() and got.get("state") == "failed"
              and "Protected from Atlas" in str(got.get("message")), (decoded, got))
    protect()
    got = run()
    check("not protected, the same job writes its transcript",
          decoded == [str(recording)] and MARK in output.read_text(encoding="utf-8"), got)

    protect((root, "readonly"))
    before = output.read_bytes()
    for name, act in (("a clean copy", lambda: TR._write_clean(str(root / "c.md"), "x", str(output))),
                      ("a new transcript", lambda: TR.write_new(str(root / "n.md"), "x"))):
        try:
            act()
            refused = ""
        except TR.Refused as exc:
            refused = str(exc)
        check(f"{name} is not written into a read-only folder", "Read-only" in refused, refused)
    import hashlib
    got = TR.run_names({"transcript": str(output), "pairs": [["A", "Ann"]],
                        "sha256": hashlib.sha256(before).hexdigest()},
                       snapshot=lambda _p: {"ok": True})
    check("speaker names are not written into a read-only transcript",
          got["ok"] is False and output.read_bytes() == before, got)
    protect()


def t_story_desk():
    base = folder("Family")
    DESK._SEAMS["folders"] = lambda: [str(base)]
    DESK._SEAMS["allowed"] = lambda path: DOCS.allowed_path(path, [str(base)])
    DESK._SEAMS["snapshot"] = lambda _path, _why: {"ok": True}

    def refused(act) -> str:
        try:
            act()
        except DESK.Refused as exc:
            return str(exc)
        return ""

    try:
        protect((base, "readonly"))
        why = refused(lambda: DESK.setup(0))
        check("the Story desk makes no folder inside a read-only one",
              "Read-only" in why and not list(base.iterdir()), why)
        protect()
        DESK.setup(0)
        person = DESK.person_add({"name": "Rosa"})["person"]
        tree = lambda: sorted((str(p), p.read_bytes() if p.is_file() else b"")  # noqa: E731
                              for p in base.rglob("*"))
        before = tree()
        protect((base, "readonly"))
        for name, act in (
                ("a new page", lambda: DESK.page_new({"person": person, "title": "School"})),
                ("a new person", lambda: DESK.person_add({"name": "Leo"}))):
            why = refused(act)
            check(f"{name} is refused in a read-only desk", "Read-only" in why, why)
        check("... and nothing in it changed", tree() == before)
        protect()
        page = DESK.page_new({"person": person, "title": "School"})["page"]
        check("not protected, the page is made", tree() != before)

        # 2026-12-30 review: saving a page wrote into a read-only folder (the
        # backup it takes first is skipped for ten minutes after the last one),
        # and a cut-off recording stopped the person's page opening.
        sha = DESK._page_text(next((base / DESK.DESK_FOLDER / "Rosa" / DESK.WRITING).glob("*.md")))[1]
        sha = DESK.page_save({"person": person, "page": page, "was": sha,
                              "text": "# School\n\nFirst day.\n"})["sha"]
        # The same for the two other places that save over the owner's words: a
        # corrected typed page, and one line of a transcript.
        import jarvis_story_people as PEOPLE
        import jarvis_story_typing as TYPING
        rosa = base / DESK.DESK_FOLDER / "Rosa"
        (rosa / PEOPLE.FILES).mkdir(exist_ok=True)
        (rosa / PEOPLE.FILES / "letter.jpg").write_bytes(b"x")
        typed = rosa / PEOPLE.FILES / "letter - typed.txt"
        typed.write_text("Dear Mum.\n", encoding="utf-8")
        notes = DESK._notes(rosa)
        notes["files"].setdefault("letter.jpg", {})["typed"] = typed.name
        DESK._save_notes(rosa, notes)
        (rosa / DESK.RECORDINGS / "talk.wav").write_bytes(b"x")
        said = rosa / DESK.RECORDINGS / "talk.txt"
        said.write_text("[00:00:01] Rosa: helo\n", encoding="utf-8")
        real_transcript = DESK._transcript
        DESK._transcript = lambda _f, _p: (said, said.read_text(encoding="utf-8"), said.read_bytes())
        try:
            typed_sha = DESK._page_text(typed)[1]
            before = tree()
            protect((base, "readonly"))
            for name, act in (
                    ("a typed page", lambda: TYPING.typed_save(
                        {"person": person, "file": DESK._id("x", "letter.jpg"),
                         "was": typed_sha, "text": "Dear Dad.\n"})),
                    ("a transcript line", lambda: DESK.fix_line(
                        {"person": person, "rec": DESK._id("r", "talk.wav"), "line": 0,
                         "was": "helo", "words": "hello"}))):
                why = refused(act)
                check(f"{name} is not saved in a read-only desk",
                      "Read-only" in why and tree() == before, why)
        finally:
            DESK._transcript = real_transcript
            protect()

        # A recording coming in when the desk is made read-only takes no more
        # pieces; a read-only transcript keeps its recording where it is.
        up = DESK.upload_start({"person": person, "name": "more.wav"})["upload"]
        protect((base, "readonly"))
        before = tree()
        why = refused(lambda: DESK.upload_chunk({"upload": up, "seq": 1, "data": "aGVsbG8="}))
        check("a piece of a recording is not written into a read-only desk",
              "Read-only" in why and tree() == before, why)
        protect()
        DESK.upload_finish({"upload": up, "cancel": True})
        said = said.with_suffix(".md")
        said.write_text("---\nrecording: talk.wav\n---\n", encoding="utf-8")
        T, real_is, real_head = DESK._tr(), DESK._tr()._is_transcript, DESK._tr()._head_value
        T._is_transcript = lambda _h: True
        T._head_value = lambda _h, _k: "talk.wav"
        try:
            protect((said, "readonly"))
            before = tree()
            why = refused(lambda: DESK.recording_aside(
                {"person": person, "rec": DESK._id("r", "talk.wav")}))
            check("a read-only transcript is not moved with its recording",
                  "Read-only" in why and tree() == before, why)
        finally:
            T._is_transcript, T._head_value = real_is, real_head
            protect()

        left = base / DESK.DESK_FOLDER / "Rosa" / DESK.RECORDINGS / ".coming-u_cut.wav"
        left.write_bytes(b"half a recording")
        old_time = left.stat().st_mtime - DESK.UPLOAD_IDLE_S - 60
        os.utime(left, (old_time, old_time))
        before = tree()
        protect((base, "readonly"))
        why = refused(lambda: DESK.page_save({"person": person, "page": page, "was": sha,
                                              "text": "# School\n\nFirst day. More.\n"}))
        check("a page is not saved in a read-only desk, though a copy was just taken",
              "Read-only" in why and tree() == before, why)
        why = refused(lambda: DESK.person_view(person))
        check("a read-only person's page still opens, and nothing moves",
              why == "" and tree() == before, why)
    finally:
        DESK._SEAMS["folders"] = DESK._SEAMS["allowed"] = DESK._SEAMS["snapshot"] = None
        protect()


def t_notion_import():
    export = folder("Export")
    (export / "private").mkdir()
    (export / "Open.md").write_text("# Open\n\nfine\n", encoding="utf-8")
    (export / "private" / "Secret.md").write_text(f"# Secret\n\n{MARK}\n", encoding="utf-8")
    vault = folder("Vault")
    (vault / ".obsidian").mkdir()

    def why(act) -> str:
        try:
            act()
        except Exception as exc:                            # noqa: BLE001 - its own refusals
            return str(exc)
        return ""

    protect((export, "blocked"))
    check("a Notion export in a blocked place is not opened",
          "Protected from Atlas" in why(lambda: NOTION.plan_import(str(export), str(vault))))
    check("... nor for a sync",
          "Protected from Atlas" in why(lambda: NOTION.plan_sync(str(export), str(vault))))
    protect((vault, "readonly"))
    check("nothing is imported into a read-only vault",
          "Read-only" in why(lambda: NOTION.plan_import(str(export), str(vault))))
    protect()
    plan = NOTION.plan_import(str(export), str(vault))
    protect((vault, "readonly"))
    check("... not even with a plan made, and a yes given, before it was protected",
          "Read-only" in why(lambda: NOTION.run_import(plan, approved=True, record=False))
          and sorted(p.name for p in vault.iterdir()) == [".obsidian"])

    protect((export / "private", "blocked"))
    plan = NOTION.plan_import(str(export), str(vault), today="2026-12-30")
    got = NOTION.run_import(plan, approved=True, record=False)
    text = "".join(p.read_text(encoding="utf-8") for p in vault.rglob("*.md"))
    check("a blocked folder inside the export is left out; the rest comes in",
          got.get("ok") is True and "fine" in text and MARK not in text, got)

    # Sync: a note the owner made read-only is not replaced by Notion's version.
    protect()
    two = folder("Vault2")
    (two / ".obsidian").mkdir()
    note = two / "Open.md"
    note.write_text("# Open\n\nmy own words\n", encoding="utf-8")
    plan = NOTION.plan_sync(str(export), str(two))
    differs = [it for it in plan.items if it.status == "differs"]
    check("the sync sees the changed note", [it.vault_rel for it in differs] == ["Open.md"],
          plan.as_dict())
    protect((note, "readonly"))
    choice = {it.key: "notion" for it in differs}
    NOTION.run_sync(plan, choice, approved=True, record=False)
    check("a read-only note is not replaced by a sync", "my own words" in
          note.read_text(encoding="utf-8"))
    protect()
    note2 = folder("Vault3") / "Open.md"
    (note2.parent / ".obsidian").mkdir()
    note2.write_text("# Open\n\nmy own words\n", encoding="utf-8")
    plan = NOTION.plan_sync(str(export), str(note2.parent))
    NOTION.run_sync(plan, {it.key: "notion" for it in plan.items if it.status == "differs"},
                    approved=True, record=False)
    check("not protected, the same choice replaces it",
          "my own words" not in note2.read_text(encoding="utf-8"))
    pack = TMP / "export.zip"
    with zipfile.ZipFile(pack, "w") as zf:
        zf.writestr("Open.md", "# Open\n")
    protect((pack, "blocked"))
    check("a blocked zip is not opened",
          "Protected from Atlas" in why(lambda: NOTION.extract(str(pack), str(folder("unzip")))))
    protect()


# -------------------------------------------------------- a check that breaks

def t_a_broken_check_refuses():
    root = folder("Broken")
    (root / "a.jpg").write_bytes(b"x")
    real, real_many = P.path_refusal, P.path_checker
    P.path_refusal = lambda *_a, **_k: 1 / 0
    P.path_checker = lambda *_a, **_k: (lambda _path: 1 / 0)
    try:
        check("a protection check that breaks refuses the path",
              DOCS.off_limits(str(root)) != "" and PHOTOS.list_photos(root) == [])
    finally:
        P.path_refusal, P.path_checker = real, real_many
    # 2026-12-30 review: the list was read again for every file of a search.
    for i in range(20):
        (root / f"more{i}.jpg").write_bytes(b"x")
    protect((folder("Elsewhere"), "blocked"), (root / "a.jpg", "blocked"))
    reads, real_load = [], P.load
    P.load = lambda: (reads.append(1), real_load())[1]
    try:
        found = PHOTOS.list_photos(root)
    finally:
        P.load = real_load
        protect()
    check("a walk over 21 files reads the list once, and still leaves out the blocked one",
          len(reads) == 1 and len(found) == 20 and "a.jpg" not in found, (len(reads), found[:3]))
    for i in range(20):
        (root / f"more{i}.jpg").unlink()
    check("working again, the path is allowed", DOCS.off_limits(str(root)) == ""
          and PHOTOS.list_photos(root) == ["a.jpg"])


# --------------------------------------------- the list of doors, kept honest

#: Where a module can learn one of the OWNER's own folders.
OWNER_FOLDERS = re.compile(
    r"\bobsidian_vault\(|\bvault_root\(|\b(?:docs|DOCS|DOC|D|jarvis_documents|_docs\(\))\.folders\("
    r"|\b_?folder\(framework|\blisted_folders\(|\boutput_folder\(|\b_allowed_folders\(")
#: The names a module asks the protection list by.
ASKS = re.compile(r"path_refusal|blocked_path|protected_path|program_refusal"
                  r"|allowed_path|off_limits|\bfile_guardian|snapshot_vault_before_write")
#: A module that names one of the owner's folders and asks nothing itself, and
#: why that is right. Read on 2026-12-30.
NOT_A_DOOR = {
    "accounts": "says whether a vault is set up; opens nothing in it",
    "call_notes": "writes only through the notes editor; lists the names in Calls/",
    "projects": "keeps a project's folder by name; notes go through the notes editor",
    "quick": "reads notes only as jarvis_notes._vault_notes lists them, which asks",
    "reach": "says whether a vault is set up; opens nothing in it",
}


def _code(path: Path) -> str:
    lines: dict = {}
    for tok in tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline):
        if tok.type not in (tokenize.COMMENT, tokenize.STRING):
            lines.setdefault(tok.start[0], []).append(tok.string)
    return "\n".join("".join(parts) for parts in lines.values())


def t_every_door_asks_or_is_written_down():
    silent, asks = [], 0
    for path in sorted(HERE.glob("jarvis_*.py")):
        code = _code(path)
        if OWNER_FOLDERS.search(code):
            if ASKS.search(code):
                asks += 1
            else:
                silent.append(path.stem[len("jarvis_"):])
    check("the scan finds the modules that ask", asks >= 14, asks)
    check("a module that takes files from the owner's folders asks the protection "
          "list, or says here why it need not", silent == sorted(NOT_A_DOOR), silent)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("t_") and callable(_fn):
            print(f"\n--- {_name} ---")
            try:
                _fn()
            except Exception:                               # noqa: BLE001
                FAILED.append(_name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
