"""test_file_cleaner.py - proves jarvis_file_cleaner's promises.

    python3 test_file_cleaner.py

The words in each picture come from a stand-in reader (Windows' reader needs
Windows), and the move to the Recycle Bin from a stand-in mover. ON WINDOWS
ONLY, one extra test moves a real temporary file to the real Recycle Bin.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

TMP = Path(tempfile.mkdtemp(prefix="file-cleaner-test-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(TMP / "config")
(TMP / "config").mkdir(parents=True, exist_ok=True)

import jarvis_documents as D          # noqa: E402
import jarvis_file_cleaner as F       # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []
OLD = time.time() - 90 * 86400


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


class Verdict:
    def __init__(self, allowed, outcome, tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier


def gate(outcome="approved", seen=None):
    def run(action, detail, prompt):
        if seen is not None:
            seen.append((action, detail, prompt))
        return Verdict(outcome == "approved", outcome)
    return run


def now_(fn):
    fn()


def picture(folder: Path, name: str, words: str, when: float = OLD) -> Path:
    p = folder / name
    p.write_bytes(words.encode("utf-8"))
    os.utime(p, (when, when))
    return p


def reader(data: bytes):
    """The stand-in: the file's bytes ARE its words; "?" means unreadable."""
    text = data.decode("utf-8")
    return None if text == "?" else text


def folders() -> tuple:
    root = TMP / "listed"
    shutil.rmtree(root, ignore_errors=True)
    pics = root / "Pictures"
    shots = pics / "Screenshots"
    shots.mkdir(parents=True)
    D._save([{"path": str(pics), "added": 1.0}])
    F._reset_for_tests()
    return pics, shots


def move_away(path: str) -> str:
    bin_ = TMP / "bin"
    bin_.mkdir(exist_ok=True)
    shutil.move(path, bin_ / os.path.basename(path))
    return ""


def propose(words, **kw):
    kw.setdefault("gate", gate())
    kw.setdefault("tier_of", lambda a: "ask")
    kw.setdefault("spawn", now_)
    kw.setdefault("mover", move_away)
    return F.ask_to_recycle(words, **kw)


# ==========================================================================

def t_off_until_turned_on():
    real = F._section
    try:
        for said, want in (({}, False), ({"enabled": False}, False), ({"enabled": True}, True),
                           ({"enabled": "maybe"}, False)):
            F._section = lambda said=said: said
            check(f"{said or 'no table'} reads as {'on' if want else 'off'}",
                  F.enabled() is want)
        F._section = lambda: {}
        folders()
        check("off: listing says so and reads nothing",
              F.scan("", reader=lambda d: (_ for _ in ()).throw(AssertionError)) == F.OFF)
        check("off: picking says so", propose("all") == F.OFF)
        check("days default to 30", F.older_than_days() == 30)
        F._section = lambda: {"older_than_days": "nonsense"}
        check("... and nonsense reads as 30", F.older_than_days() == 30)
    finally:
        F._section = real


def t_the_list():
    pics, shots = folders()
    picture(shots, "a.png", "Order number AB-12345 total $19.99 on 12 October https://shop.example/pay?x=1")
    picture(shots, "photo.png", "")
    picture(shots, "broken.png", "?")
    picture(shots, "new.png", "Order 999999", when=time.time())
    picture(shots, "notes.txt", "not a picture")
    (shots / "sub").mkdir()
    picture(shots / "sub", "deep.png", "Order number ZZ-99999")
    check("'Screenshots' finds the folder inside a listed one",
          F.find_folders("") == [str(shots)] and F.find_folders("my Screenshots folder") == [str(shots)],
          F.find_folders(""))
    check("a folder that is not on the list is not found", F.find_folders("Documents") == [])
    said = F.scan("", reader=reader)
    check("only the old picture with words is offered", "1. a.png" in said
          and "photo.png" not in said and "broken.png" not in said and "new.png" not in said
          and "deep.png" not in said and "notes.txt" not in said, said)
    check("it says what it left alone", "1 I could not read" in said and "no words" in said, said)
    check("it shows the order number, date, amount and only the site's name",
          "AB-12345" in said and "12 October" in said and "$19.99" in said
          and "shop.example" in said and "pay?x=1" not in said and "https://" not in said, said)
    check("listing touched nothing", (shots / "a.png").exists()
          and not list(shots.glob("Atlas kept*")))


def t_one_card_then_the_note_then_the_bin():
    pics, shots = folders()
    a = picture(shots, "a.png", "Order number AB-12345 keep this sentence")
    b = picture(shots, "b.png", "Tracking number 1Z999AA10123456784")
    c = picture(shots, "c.png", "Meeting 2026-10-02")
    F.scan("", reader=reader)
    cards = []
    said = propose("1 and 2", gate=gate(seen=cards))
    check("one card, under the clean-up action", len(cards) == 1
          and cards[0][0] == "file_cleanup_recycle", cards)
    check("the card names every chosen file and no other",
          "a.png" in cards[0][2] and "b.png" in cards[0][2] and "c.png" not in cards[0][2])
    check("the two are moved and the third stays", not a.exists() and not b.exists()
          and c.exists(), said)
    notes = list(shots.glob("Atlas kept details*.md"))
    check("a new note holds every word read from the moved pictures",
          len(notes) == 1 and "keep this sentence" in notes[0].read_text(encoding="utf-8")
          and "1Z999AA10123456784" in notes[0].read_text(encoding="utf-8")
          and "Meeting" not in notes[0].read_text(encoding="utf-8"), notes)
    check("the list is used up", propose("1") == F.NOTHING_LISTED)


def t_no_means_nothing():
    pics, shots = folders()
    a = picture(shots, "a.png", "Order number AB-12345")
    F.scan("", reader=reader)
    said = propose("all", gate=gate("denied"))
    check("a no moves nothing and writes no note", a.exists()
          and not list(shots.glob("Atlas kept*")) and "nothing was moved" in said, said)
    F.scan("", reader=reader)
    check("a looser tier than ask is refused", propose("all", tier_of=lambda x: "auto")
          == F.NOT_ASKED and a.exists())
    said = propose("7")
    check("a number not on the list asks again", "1 to 1" in said and a.exists(), said)


def t_changed_files_and_a_failed_note_stay():
    pics, shots = folders()
    a = picture(shots, "a.png", "Order number AB-12345")
    b = picture(shots, "b.png", "Order number CD-67890")
    F.scan("", reader=reader)

    def change_then_yes(action, detail, prompt):
        picture(shots, "a.png", "different words now")
        return Verdict(True, "approved")

    said = propose("all", gate=change_then_yes)
    check("a file that changed after the list stays", a.exists() and not b.exists()
          and "changed" in said, said)

    pics, shots = folders()
    a = picture(shots, "a.png", "Order number AB-12345")
    F.scan("", reader=reader)
    real = F._write_note
    F._write_note = lambda *x: (_ for _ in ()).throw(OSError("full"))
    try:
        said = propose("all")
    finally:
        F._write_note = real
    check("if the note cannot be written, nothing moves", a.exists() and "note" in said, said)


def t_a_mover_that_refuses_keeps_the_file():
    pics, shots = folders()
    a = picture(shots, "a.png", "Order number AB-12345")
    F.scan("", reader=reader)
    said = propose("all", mover=lambda p: "that drive has no Recycle Bin")
    check("a refusal is said and the file stays", a.exists() and "no Recycle Bin" in said, said)


def t_secrets_are_hidden_before_anything_keeps_them():
    import jarvis_ocr
    pics, shots = folders()
    real = jarvis_ocr.read_text
    jarvis_ocr.read_text = lambda data: {"ok": True, "text": "", "lines": [
        {"text": "Order number AB-12345"}, {"text": "password: hunter2xyz"}]}
    try:
        got = F._read_words(b"x")
    finally:
        jarvis_ocr.read_text = real
    check("a password is hidden before the words are listed or saved",
          got is not None and "hunter2xyz" not in got and "AB-12345" in got, got)


def t_api_keys_are_hidden_too():
    import jarvis_ocr
    folders()
    # made-up keys, put together here so no scanner takes this file for a leak
    fakes = ["sk-" + "ant-api03-" + "Q" * 40, "sk-" + "proj-" + "R" * 40,
             "AKIA" + "QWERTYUIOPASDFGH", "ghp_" + "Z" * 36]
    real = jarvis_ocr.read_text
    for fake in fakes:
        jarvis_ocr.read_text = lambda data, fake=fake: {"ok": True, "text": "", "lines": [
            {"text": "Your new key"}, {"text": fake}]}
        try:
            got = F._read_words(b"x")
        finally:
            jarvis_ocr.read_text = real
        check(f"a key starting {fake[:8]} is hidden",
              got is not None and fake not in got and "Your new key" in got, got)


def t_the_chat_words():
    import jarvis_quick as Q
    def intent(said):
        return Q._file_cleaner_phrase(said)
    folders()
    check("'clean up my screenshots folder' lists", intent("clean up my screenshots folder")
          and intent("clean up my screenshots folder").f == {"do": "scan", "words": ""})
    got = intent("Clear out old pictures in Holiday folder")
    check("'clear out old pictures in X' names the folder", got and got.f["words"] == "Holiday",
          got and got.f)
    for other in ("clean up my temp files", "clean up my room", "clean up my inbox",
                  "clean up all of them"):
        check(f"'{other}' is not the file cleaner's without a list", intent(other) is None,
              intent(other))
    pics, shots = folders()
    picture(shots, "a.png", "Order number AB-12345")
    F.scan("", reader=reader)
    for said in ("clean up all of them", "clean up 1 and 3", "recycle 1"):
        check(f"'{said}' picks from the list", intent(said) is not None
              and intent(said).f["do"] == "pick", said)


def t_the_real_recycle_bin():
    if sys.platform != "win32":
        check("off Windows the mover refuses", F.recycle(str(TMP / "x")) == F.NOT_HERE)
        skip("the real Recycle Bin needs Windows")
        return
    folder = Path(tempfile.mkdtemp(prefix="atlas-bin-", dir=str(Path.home())))
    try:
        p = folder / "old.png"
        p.write_bytes(b"x" * 100)
        why = F.recycle(str(p))
        if why:
            skip(f"this PC's Recycle Bin cannot be used: {why}")
            check("... and the file is still there when it refuses", p.exists(), why)
        else:
            check("the file left the folder by way of the Recycle Bin", not p.exists())
    finally:
        # This folder is under the home folder, so no tree delete here
        # (tools/check_safe_rmtree.py): only the one file made above, then the
        # empty folder.
        (folder / "old.png").unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass


def t_the_records_are_in_step():
    repo = HERE.parent
    for path in ("backend/_where.py", "scripts/apply-patches.ps1"):
        check(f"{path} ships the module",
              "jarvis_file_cleaner.py" in (repo / path).read_text(encoding="utf-8"))
    # the two twins that only live whole under jarvis-backend/, read as code
    import ast
    tree = ast.parse((repo / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8"))
    keys = {k.value for n in ast.walk(tree) if isinstance(n, ast.Dict)
            for k in n.keys if isinstance(k, ast.Constant)}
    check("the gate has the card's risk row", "file_cleanup_recycle" in keys)
    import jarvis_asks_first as A
    check("the action is in both never-loosen lists",
          "file_cleanup_recycle" in A.HARD_LIMITS and "file_cleanup_recycle" in A.MUST_ASK)


def main() -> int:
    tests = (t_off_until_turned_on, t_the_list, t_one_card_then_the_note_then_the_bin,
             t_no_means_nothing, t_changed_files_and_a_failed_note_stay,
             t_a_mover_that_refuses_keeps_the_file,
             t_secrets_are_hidden_before_anything_keeps_them, t_api_keys_are_hidden_too,
             t_the_chat_words,
             t_the_real_recycle_bin, t_the_records_are_in_step)
    on = F.enabled
    for fn in tests:
        print(f"\n--- {fn.__name__} ---")
        F.enabled = on if fn is t_off_until_turned_on else (lambda: True)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
