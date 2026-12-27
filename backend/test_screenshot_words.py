"""test_screenshot_words.py - proves jarvis_screenshot_words' promises.

    python3 test_screenshot_words.py

The words in each picture come from a stand-in reader (Windows' reader needs
Windows): the file's bytes ARE its words, and "?" means it cannot be read.
"""
from __future__ import annotations

import ast
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

TMP = Path(tempfile.mkdtemp(prefix="screenshot-words-test-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(TMP / "config")
(TMP / "config").mkdir(parents=True, exist_ok=True)

import jarvis_documents as D              # noqa: E402
import jarvis_reading_log as RL           # noqa: E402
import jarvis_screenshot_words as S       # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []
ON = {"screenshot_search": {"enabled": True}}


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reader(data: bytes):
    text = data.decode("utf-8")
    return None if text == "?" else text


def picture(folder: Path, name: str, words: str) -> Path:
    p = folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(words.encode("utf-8"))
    return p


def world() -> tuple:
    root = TMP / "listed"
    shutil.rmtree(root, ignore_errors=True)
    shots = root / "Pictures" / "Screenshots"
    shots.mkdir(parents=True)
    D._save([{"path": str(root / "Pictures"), "added": 1.0}])
    db = TMP / "log.db"
    if db.exists():
        db.unlink()
    S._reset_for_tests()
    return shots, RL.Log(db, key_provider=lambda: b"k" * 32)


def say(do, query="", *, log, framework=ON, **kw):
    kw.setdefault("read_words", reader)
    kw.setdefault("problem", "")
    return S.chat(do, query, framework=framework, spawn=False, log=log, **kw)


# ==========================================================================

def t_off_until_turned_on():
    shots, log = world()
    picture(shots, "a.png", "parking code 4417")
    for said, want in (({}, False), ({"screenshot_search": {"enabled": False}}, False),
                       ({"screenshot_search": {"enabled": "maybe"}}, False), (ON, True)):
        check(f"{said or 'no table'} reads as {'on' if want else 'off'}", S.enabled(said) is want)
    words, quoted = say("read", log=log, framework={})
    check("off: nothing is read", words == S.OFF and not quoted and not log.entries(S.SOURCE))


def t_read_search_and_quote():
    shots, log = world()
    picture(shots, "park.png", "Level 3\nParking code 4417\nsee https://example.com/a/b?token=zz")
    picture(shots, "sub/flight.png", "Flight to Lisbon\nBooking AB-12345")
    picture(shots, "bad.png", "?")
    picture(shots, "blank.png", "")
    say("read", log=log)
    check("readable pictures are kept, the unreadable one is not",
          {e.item for e in log.entries(S.SOURCE) if e.read_at} == {"park.png", "sub/flight.png", "blank.png"},
          [e.item for e in log.entries(S.SOURCE)])
    words, quoted = say("find", "the parking code", log=log)
    check("a search finds the picture and shows the matching line",
          "park.png" in words and "Parking code 4417" in words and quoted, words)
    check("... and only that one", "flight.png" not in words, words)
    words, _q = say("find", "AB-12345", log=log)
    check("an order number is found", "sub/flight.png" in words and "AB-12345" in words, words)
    words, _q = say("find", "example", log=log)
    check("a web address is shown as the site only",
          "example.com" in words and "https://" not in words and "token" not in words, words)
    words, quoted = say("find", "zebra", log=log)
    check("no match says so and quotes nothing", "none that match" in words and not quoted, words)


def t_only_new_or_changed_and_deleted():
    shots, log = world()
    a = picture(shots, "a.png", "alpha words")
    picture(shots, "b.png", "bravo words")
    seen = []

    def counting(data):
        seen.append(data)
        return reader(data)
    say("read", log=log, read_words=counting)
    say("read", log=log, read_words=counting)
    check("an unchanged picture is not read again", len(seen) == 2, len(seen))
    picture(shots, "c.png", "charlie words")
    a.unlink()
    say("read", log=log, read_words=counting)
    check("only the new one is read", len(seen) == 3, len(seen))
    check("a deleted picture's words go",
          {e.item for e in log.entries(S.SOURCE)} == {"b.png", "c.png"})


def t_no_reader_reads_nothing_and_fails_nothing():
    shots, log = world()
    picture(shots, "a.png", "alpha")
    say("read", log=log, problem="Windows has no language for reading pictures")
    check("with no picture-text reader nothing is marked unreadable", not log.entries(S.SOURCE))
    check("... and status says why", "could not be read" in S.status(log), S.status(log))


def t_left_out_and_forget():
    shots, log = world()
    a = picture(shots, "Private/a.png", "secretword")
    say("read", log=log)
    words, _q = say("forget", log=log)
    check("forget deletes the words, not the picture",
          words.startswith("Done") and a.exists() and not log.entries(S.SOURCE), words)
    words, _q = say("find", "secretword", log=log)
    check("after forgetting there is nothing to search", words == S.NOT_READ, words)


def t_no_folder():
    shutil.rmtree(TMP / "listed", ignore_errors=True)
    D._save([])
    log = RL.Log(TMP / "nofolder.db", key_provider=lambda: b"k" * 32)
    words, _q = say("find", "anything", log=log)
    check("with no Screenshots folder on the list, it says how to add one",
          "Folders Jarvis may look in" in words, words)


def t_it_is_a_reading_log_source():
    RL.load_sources()
    check("registered for the nightly look", S.SOURCE in RL.SOURCES)


def t_the_chat_words():
    import jarvis_quick as Q

    def got(said):
        i = Q._screenshot_words_phrase(said)
        return (i.f.get("do"), i.f.get("query")) if i else None
    check("search", got("search my screenshots for the wifi password") == ("find", "the wifi password"))
    check("find the screenshot that says", got("find the screenshot that says AB-12345") == ("find", "AB-12345"))
    check("read", got("read my screenshots") == ("read", None))
    check("forget", got("forget my screenshot words") == ("forget", None))
    check("photos stay photo search's", got("find photos of the dog") is None)
    check("taking a screenshot is not a search", got("take a screenshot") is None)


def t_sorting_and_dates():
    shots, log = world()
    a = picture(shots, "receipt.png", "Corner Cafe\nTotal $12.50\nPaid by card")
    picture(shots, "park.png", "Elm Street Garage\nParking code 4417")
    picture(shots, "party.png", "Birthday party\nSaturday, March 14 at 6 pm\n12 Oak Street")
    old = 1_600_000_000
    os.utime(a, (old, old))
    say("read", log=log)
    words, quoted = say("sort", log=log)
    check("sorting counts each kind",
          "Receipts: 1" in words and "Codes: 1" in words and "Dates: 1" in words and not quoted, words)
    words, quoted = say("sort", log=log, kind="receipt")
    check("one kind lists its newest", "receipt.png" in words and "park.png" not in words and quoted, words)
    words, _q = say("sort", log=log, since_days=7)
    check("a date filter leaves the old one out", "Receipts" not in words and "Codes: 1" in words, words)
    words, _q = say("find", "corner cafe", log=log, since_days=7)
    check("... in a search too", "receipt.png" not in words, words)

    import jarvis_quick as Q

    def got(said):
        i = Q._screenshot_words_phrase(said)
        return dict(i.f) if i else None
    check("sort my screenshots", got("sort my screenshots") == {"do": "sort", "since_days": 0})
    check("show my receipt screenshots",
          got("show my receipt screenshots") == {"do": "sort", "kind": "receipt", "since_days": 0})
    check("from last week narrows a search",
          got("search my screenshots from last week for the parking code")
          == {"do": "find", "query": "the parking code", "since_days": 7})
    check("the PC's screenshots can be named",
          got("search my pc screenshots for the wifi password")
          == {"do": "find", "query": "the wifi password"})


def t_the_records_are_in_step():
    repo = HERE.parent
    for path in ("backend/_where.py", "scripts/apply-patches.ps1"):
        shipped = (repo / path).read_text(encoding="utf-8")
        check(f"{path} ships the module", shipped.count("jarvis_screenshot_words.py") == 1)
    ast.parse((repo / "jarvis-backend" / "jarvis_screenshot_words.py").read_text(encoding="utf-8"))
    check("the twin parses", True)


def main() -> int:
    tests = (t_off_until_turned_on, t_read_search_and_quote, t_only_new_or_changed_and_deleted,
             t_no_reader_reads_nothing_and_fails_nothing, t_left_out_and_forget, t_no_folder,
             t_it_is_a_reading_log_source, t_the_chat_words, t_sorting_and_dates, t_the_records_are_in_step)
    for fn in tests:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:                                     # noqa: BLE001
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
