"""test_safe_file.py - settings files are not lost by being saved (2027-01-01).

    py -3 backend/test_safe_file.py

Against the real modules, in a temporary settings folder:

  * a damaged settings file (cut short, full of zeros, emptied) is never saved
    over: the bytes stay, one dated copy is kept, the owner is told once;
  * no file is still simply "nothing yet", and a good file still saves;
  * a file that could not be opened just now is not taken for an empty one;
  * a note after a heading in the main settings file does not break the next
    change, for every module that writes there;
  * a change that would leave that file unreadable is refused before the old
    file is replaced;
  * settings saved at the same instant by different modules are all kept.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import tomllib
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-safe-file-"))
for _name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
              "JARVIS_PACKS_DIR"):
    os.environ[_name] = str(_TMP)
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_safe_file.py")
import jarvis_about_card as ABOUT  # noqa: E402
import jarvis_animal as ANIMAL  # noqa: E402
import jarvis_arbiter as ARBITER  # noqa: E402
import jarvis_asks_first as ASKS  # noqa: E402
import jarvis_chatbot_taught as TAUGHT  # noqa: E402
import jarvis_checkin_list as CHECKIN  # noqa: E402
import jarvis_documents as DOCS  # noqa: E402
import jarvis_face_extras as FACE  # noqa: E402
import jarvis_handsfree as HANDSFREE  # noqa: E402
import jarvis_limits as LIMITS  # noqa: E402
import jarvis_manner as MANNER  # noqa: E402
import jarvis_modes as MODES  # noqa: E402
import jarvis_notification_styles as STYLES  # noqa: E402
import jarvis_notify_prefs as PREFS  # noqa: E402
import jarvis_packs as PACKS  # noqa: E402
import jarvis_personality_creator as DRAFTS  # noqa: E402
import jarvis_pr_worker as PRW  # noqa: E402
import jarvis_price_radar as RADAR  # noqa: E402
import jarvis_product_check as PRODUCT  # noqa: E402
import jarvis_routines as ROUTINES  # noqa: E402
import jarvis_safe_file as SF  # noqa: E402
import jarvis_spending as SPENDING  # noqa: E402
import jarvis_standing_rules as RULES  # noqa: E402
import jarvis_tutorials as TUTORIALS  # noqa: E402
import jarvis_widgets as WIDGETS  # noqa: E402

PASSED, FAILED = [], []
TOLD: list = []
SF._tell = TOLD.append


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def copies(p: Path) -> list:
    return sorted(p.parent.glob(p.name + ".corrupt-*"))


def _tutorial():
    TUTORIALS.mark(TUTORIALS.CATALOGUE[0]["id"], "in_progress", 0)


def _widgets(mod):
    store = mod.Store()
    store._write(store._read())


#: (what it is, its file, one ordinary save through the module's own code)
OWNED = [
    ("standing rules", RULES.state_path, lambda: RULES.add("always answer in metric units")),
    ("routines", ROUTINES.file_path, lambda: ROUTINES.set_enabled(True)),
    ("modes", MODES.state_path, lambda: MODES._save(MODES._load())),
    ("taught websites", TAUGHT.path, lambda: TAUGHT._save(TAUGHT.load())),
    ("check-in list", CHECKIN.settings_path, lambda: CHECKIN._write_enabled(True)),
    ("about-you card", ABOUT.path, lambda: ABOUT.set_enabled(True)),
    ("spending layouts", SPENDING.profiles_path, lambda: SPENDING.save_profile("a", {})),
    ("spending categories", SPENDING.categories_path,
     lambda: SPENDING.save_rules(SPENDING.starter_rules())),
    ("packs ledger", PACKS.ledger_path, lambda: PACKS._save_entry({"name": "x"})),
    ("face switches", ANIMAL.settings_path, lambda: ANIMAL._save("still", True)),
    ("face options", FACE.settings_path, lambda: FACE._write(away_until=0.0)),
    ("follow-through", MANNER.follow_path,
     lambda: MANNER._write_follow(MANNER._read_follow()
                                  + [{"what": "interview", "due": "2027-01-02"}])),
    ("personality drafts", DRAFTS._drafts_path, lambda: DRAFTS._put("k", {"a": 1}, "b", 1e9)),
    ("tutorials progress", TUTORIALS._state_path, _tutorial),
    ("widgets", WIDGETS.store_path, lambda: _widgets(WIDGETS)),
    ("notification styles", STYLES.store_path, lambda: _widgets(STYLES)),
]


def _save(act):
    """What an ordinary caller sees: the words of a refusal, or ""."""
    try:
        act()
    except Exception as exc:          # noqa: BLE001 - each module has its own kind
        return str(exc)
    return ""


def t_damaged_files_are_never_saved_over():
    for what, where, act in OWNED:
        p = Path(where())
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
        said = _save(act)
        check(f"{what}: with no file, an ordinary save works", p.is_file(), said)
        good = p.read_bytes()
        for how, raw in (("cut short", good[:max(1, len(good) // 2)]),
                         ("full of zeros", b"\0" * len(good)), ("emptied", b"")):
            TOLD.clear()
            p.write_bytes(raw)
            before = len(copies(p))
            _save(act)
            _save(act)
            check(f"{what}, {how}: left exactly as it was", p.read_bytes() == raw)
            new = copies(p)[before:]
            check(f"{what}, {how}: one copy kept, the owner told once",
                  len(new) == 1 and new[0].read_bytes() == raw and len(TOLD) == 1
                  and p.name in TOLD[0], (new, TOLD))
        p.write_bytes(good)
        check(f"{what}: once repaired it saves again",
              _save(act) == "" and p.read_bytes() != b"")
        p.unlink()


def t_what_the_owner_hears():
    p = RULES.state_path()
    RULES.add("always answer in metric units")
    good = p.read_bytes()
    p.write_bytes(good[:20])
    for name, said in (("adding a rule", RULES.add("explain any tech word you use")),
                       ("listing them", RULES.list_words()),
                       ("removing one", RULES.remove_number(1))):
        check(f"{name} says the file is damaged", "damaged" in said and "Got it" not in said, said)
    p.write_bytes(good)
    check("and the rule is there again after the repair", len(RULES.rules()) == 1)
    try:
        ROUTINES.file_path().write_bytes(b"{")
        ROUTINES.set_enabled(False)
        check("a routine change is refused in words", False)
    except ROUTINES.Refused as exc:
        check("a routine change is refused in words", "damaged" in str(exc), exc)
    ROUTINES.file_path().unlink()
    MODES.state_path().write_bytes(b"{")
    code, out = MODES.handle_post({"action": "start", "name": "study"})
    check("a mode is refused before it changes any setting",
          code == 503 and "damaged" in out["error"], out)
    MODES.state_path().unlink()


def t_a_read_that_failed_is_not_empty():
    p = _TMP / "held.json"
    SF.write_json(p, {"kept": 1})
    real = SF._bytes

    def held(path):
        raise PermissionError("in use")
    SF._bytes = held
    try:
        check("a held file reads as nothing", SF.read_json(p) is None)
    finally:
        SF._bytes = real
    try:
        SF.write_json(p, {})
        check("and the save that follows is refused", False)
    except SF.DamagedFile:
        check("and the save that follows is refused", SF.read_json(p) == {"kept": 1})
    SF.write_json(p, {"kept": 2})
    check("the next ordinary save works", SF.read_json(p) == {"kept": 2})


def t_the_folder_list():
    p = DOCS.settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b'{"folders": [{"pa')
    DOCS._add_now(str(_TMP))
    check("a damaged folder list may be started again, as its page says",
          DOCS.folders() == [str(_TMP)])
    check("but what was there is kept first", len(copies(p)) == 1)
    real = DOCS.load
    DOCS.load = lambda: {"folders": [], "why": "could not be read (PermissionError)"}
    try:
        _save(lambda: DOCS._add_now("/somewhere/else"))
    finally:
        DOCS.load = real
    check("a list that is only held is not started again", DOCS.folders() == [str(_TMP)])


# -- the main settings file --------------------------------------------------

TOML = """# the owner's own notes
[tools]  # what Atlas may use
web_research = true

[arbiter]   # how often it speaks
spoken_per_day = 3

[notifications] # mine
quiet_hours = false

[handsfree]  # note
enabled = false
[price_radar]  # note
enabled = false
[product_check]  # note
enabled = false
[pr_worker]  # note
enabled = false

[[mcp.servers]]  # a list of tables
name = "one"

[autonomy.tiers]  # note
email_read = "ask"
"""


def _toml_file(text="") -> Path:
    p = _TMP / "jarvis-framework.toml"
    p.write_text(text or TOML + f"[{_a_limit()[0].section}]  # note\n", encoding="utf-8")
    return p


def _a_limit():
    """One limit that lives in the settings file, with a value that differs."""
    row = next(r for r in LIMITS.LIMITS if not r.source and r.kind == "int"
               and not r.choices and f"[{r.section}]" not in TOML)
    return row, (row.low if LIMITS.value_of(row) != row.low else row.high)


def _writers(p):
    row, value = _a_limit()
    return [
        ("limits", lambda: LIMITS.set_limit(row.key, value, path=p),
         lambda d: d[row.section][row.name] == value),
        ("notifications", lambda: PREFS.write({next(iter(PREFS.DEFAULTS)): _flip()}, path=p),
         lambda d: d[PREFS.SECTION][next(iter(PREFS.DEFAULTS))] == _flip()),
        ("how often it speaks", lambda: ARBITER.set_spoken_per_day(5, path=p),
         lambda d: d["arbiter"]["spoken_per_day"] == 5),
        ("what asks first", lambda: ASKS.set_tier("email_read", "never", path=p),
         lambda d: d["autonomy"]["tiers"]["email_read"] == "never"),
        ("hands-free", lambda: HANDSFREE.set_enabled(True, path=p),
         lambda d: d["handsfree"]["enabled"] is True),
        ("price radar", lambda: RADAR.set_enabled(True, path=p),
         lambda d: d["price_radar"]["enabled"] is True),
        ("product check", lambda: PRODUCT.set_enabled(True, path=p),
         lambda d: d["product_check"]["enabled"] is True),
        ("pull request worker", lambda: PRW.set_enabled(True, path=p),
         lambda d: d["pr_worker"]["enabled"] is True),
        ("pull request order", lambda: PRW.set_priority([12, 7], path=p),
         lambda d: list(map(int, d["pr_worker"]["priority"])) == [12, 7]),
    ]


def _flip():
    v = next(iter(PREFS.DEFAULTS.values()))
    return (not v) if isinstance(v, bool) else "09:15"


def t_a_note_after_a_heading():
    for name, _act, _ok in _writers(_toml_file()):
        p = _toml_file()
        act, ok = next((a, o) for n, a, o in _writers(p) if n == name)
        said = _save(act)
        try:
            doc = tomllib.loads(p.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            check(f"{name}: the file still reads", False, exc)
            continue
        check(f"{name}: the file still reads and holds the change", ok(doc), said)
        check(f"{name}: the notes and the other tables are as they were",
              "[tools]  # what Atlas may use" in p.read_text(encoding="utf-8")
              and doc["mcp"] == {"servers": [{"name": "one"}]})


def t_checked_before_the_old_file_goes():
    p = _toml_file("[tools]\nweb_research = tru\n")
    before = p.read_bytes()
    row, value = _a_limit()
    try:
        LIMITS.set_limit(row.key, value, path=p)
        check("a file with a mistake in it is not rewritten", False)
    except LIMITS.SettingsFileError as exc:
        check("a file with a mistake in it is not rewritten",
              p.read_bytes() == before and "mistake" in str(exc), exc)
    for what, new in (("unreadable", "[a]\nx = 1\n[a]\nx = 2\n"),
                      ("changed somewhere else", "[a]\nx = 2\ny = 9\n")):
        try:
            SF.check_toml("[a]\nx = 1\ny = 2\n", new, [("a", "x")])
            check(f"a result that is {what} is refused", False)
        except SF.TomlRefused:
            check(f"a result that is {what} is refused", True)
    check("nothing is left lying around", not list(_TMP.glob("*.tmp")))


def t_saved_at_the_same_instant():
    lost = []
    for _round in range(25):
        p = _toml_file()
        jobs = _writers(p)
        gate = threading.Barrier(len(jobs))
        errors = []

        def run(act):
            gate.wait()
            said = _save(act)
            if said:
                errors.append(said)
        threads = [threading.Thread(target=run, args=(a,)) for _n, a, _o in jobs]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        doc = tomllib.loads(p.read_text(encoding="utf-8"))
        lost += [n for n, _a, ok in jobs if not ok(doc)] + errors
    check("nine settings saved together, 25 times: none lost", not lost, lost[:5])


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"\n--- {name} ---")
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    traceback.print_exc()
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
