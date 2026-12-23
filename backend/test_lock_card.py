"""test_lock_card.py - the approval card and Settings line for locking private
files (jarvis_lock_card.py; 2026-12-11).

    python3 backend/test_lock_card.py

What is proved, with a fake gate, a fake key store and real files in a temp folder:

  * GET /api/lock lists the six files with their state, in plain words;
  * a tap raises ONE card and changes NOTHING until the card is approved;
  * denied, timed out, refused or a gate that raises: nothing is pending;
  * a yes records the decision (ids and one word, never a key) and the file
    is still plain until Atlas starts;
  * apply_pending() (Atlas starting) then locks it, records how it went, and
    clears the decision; a file in use stays pending for the next start;
  * an unlock needs its own card and does the reverse;
  * the action must be tier "ask"; a bad file or change is a 400; a second tap
    while a card waits is "already waiting"; no library is said plainly;
  * the HTTP handler: token and origin first, GET and POST on /api/lock only.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-lockcard-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "cfg")
for _v in ("JARVIS_MEMORY_DB", "JARVIS_SCHEDULE_DB", "JARVIS_HABITS_DB", "JARVIS_MOOD_DB",
           "JARVIS_RECEIPTS_DB", "JARVIS_CORRECTIONS_DB", "JARVIS_MEMORY_ENCRYPT"):
    os.environ.pop(_v, None)

from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_lock_card.py", "jarvis_sealed_db.py", "jarvis_chat_log.py")

import jarvis_lock_card as C  # noqa: E402
import jarvis_sealed_db as S  # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []
WORD = "Quillbarrow"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, outcome, tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier
        self.reason = "x"


def now(fn):
    """Run the card's thread body at once."""
    return lambda f: f()


store = {}


class _Cred:
    def __init__(self, target):
        self.t = target

    def read(self):
        return store.get(self.t)

    def write(self, text):
        store[self.t] = text


def _fake_credential(store_factory=None, path=None):
    import jarvis_chat_log as CL
    t = S.target_for(path)
    return CL.CredentialKey(t, lambda: _Cred(t)), CL.KeyUnavailable


S._credential = _fake_credential
CFG = _TMP / "cfg"
CFG.mkdir(parents=True, exist_ok=True)


def reset():
    store.clear()
    for f in list(CFG.iterdir()):
        if f.is_file():
            f.unlink()
    C._WAITING.clear()
    C._LAST_CARD.clear()
    S._APPLIED[0] = False


def make_habits():
    import sqlite3
    p = S.path_of("habits")
    c = sqlite3.connect(p)
    c.execute("create table habits(id text, text text)")
    c.execute("insert into habits values('1', ?)", (f"practise {WORD}",))
    c.commit()
    c.close()
    return p


def raw_hits(p, needle):
    n = 0
    for suf in ("", "-wal", "-shm"):
        f = Path(str(p) + suf)
        if f.is_file():
            n += f.read_bytes().lower().count(needle.lower().encode())
    return n


def ask(file_id, change, verdict, tier="ask", spawn=None):
    asked = []

    def gate(action, detail, prompt):
        asked.append((action, detail, prompt))
        if isinstance(verdict, Exception):
            raise verdict
        return verdict

    r = C.request_change({"file": file_id, "change": change}, gate=gate, tier_of=lambda a: tier,
                         spawn=spawn or now(None))
    return r, asked


def t_the_view_lists_the_six_files():
    reset()
    v = C.view()
    ids = [f["id"] for f in v["files"]]
    check("six files, in the owner's words", ids == ["memory", "schedule", "habits", "mood", "receipts", "corrections"], str(ids))
    check("a file that does not exist yet says so and cannot be locked",
          all(f["state"] == "missing" and not f["can_lock"] for f in v["files"]))
    check("the view names what happens and when", "next time Atlas starts" in v["when"] and "OFF" in v["detail"])
    p = make_habits()
    v = C.view()
    h = [f for f in v["files"] if f["id"] == "habits"][0]
    check("a plain file says plain and can be locked", h["state"] == "plain" and h["can_lock"] is bool(S.available()), str(h))
    check("the view never carries a key or a path", "key_value" not in json.dumps(v) and str(CFG) not in json.dumps(v))


def t_a_tap_changes_nothing_until_the_yes():
    reset()
    p = make_habits()
    before = p.read_bytes()
    waits = []
    r, asked = ask("habits", "lock", Verdict(True, "approved"), spawn=lambda f: waits.append(f))
    check("a tap answers 202 waiting", r[0] == 202 and r[1].get("waiting") is True, str(r))
    check("the card has not even been raised yet (it runs off the request)", asked == [])
    check("nothing is pending, nothing changed", S.pending_changes() == {} and p.read_bytes() == before)
    check("the view says it is waiting",
          [f for f in C.view()["files"] if f["id"] == "habits"][0]["waiting"] is True)
    r2, _ = ask("habits", "lock", Verdict(True, "approved"), spawn=lambda f: None)
    check("a second tap while a card waits says so", r2[0] == 202 and "already waiting" in r2[1]["message"], str(r2))


def t_denied_timed_out_refused_and_a_broken_gate_change_nothing():
    for name, v in (("denied", Verdict(False, "denied")), ("timed out", Verdict(False, "timed_out")),
                    ("refused", Verdict(False, "refused")), ("a gate that raises", RuntimeError("x")),
                    ("allowed without a person (tier notify)", Verdict(True, None, tier="notify"))):
        reset()
        p = make_habits()
        before = p.read_bytes()
        r, asked = ask("habits", "lock", v)
        check(f"{name}: nothing pending", S.pending_changes() == {})
        check(f"{name}: file untouched", p.read_bytes() == before)
        check(f"{name}: the card was asked exactly once, for this action",
              len(asked) == 1 and asked[0][0] == C.ACTION)
        check(f"{name}: the waiting flag is cleared", "habits" not in C._WAITING)
    reset()
    make_habits()
    ask("habits", "lock", Verdict(False, "denied"))
    row = [f for f in C.view()["files"] if f["id"] == "habits"][0]
    check("a denial is shown in plain words", "turned down" in (row["last"] or {}).get("message", ""), str(row))


def t_the_card_says_what_it_does():
    reset()
    make_habits()
    _, asked = ask("habits", "lock", Verdict(False, "denied"))
    text = asked[0][2]
    check("the lock card names the file and the key's home", "Lock habits?" in text and "Credential Manager" in text)
    check("it says when and that nothing is lost", "next time Atlas starts" in text and "put back" in text)
    check("it says what a denial does", "If you say no: nothing changes." in text)
    check("it carries no key and no path", str(CFG) not in text and "key=" not in text)
    check("the detail says it leaves nothing on the PC", asked[0][1].get("leaves_this_pc") is False)
    check("the unlock card is its own words", "Unlock habits?" in C.card_text("habits", "unlock"))


def t_a_yes_records_then_the_next_start_locks():
    if not S.available():
        SKIPPED.append("sqlcipher3 missing")
        print("skip  sqlcipher3 is not installed: the apply step was not exercised")
        return
    reset()
    p = make_habits()
    r, asked = ask("habits", "lock", Verdict(True, "approved"))
    check("a yes records the decision", S.pending_changes() == {"habits": "lock"}, str(S.pending_changes()))
    raw = (CFG / S.PENDING_NAME).read_text()
    check("the record holds ids and a word, no key", set(json.loads(raw)) == {"habits"} and "key" not in raw)
    check("the file is STILL plain until Atlas starts", S.state(p) == "plain" and raw_hits(p, WORD) > 0)
    row = [f for f in C.view()["files"] if f["id"] == "habits"][0]
    check("the Settings line says it will lock at the next start", "next starts" in row["said"], row["said"])
    done = S.apply_pending(force=True)
    check("starting Atlas locks it", len(done) == 1 and done[0][1].get("ok") and S.state(p) == "locked", str(done))
    check("no word of it is left in the file", raw_hits(p, WORD) == 0)
    check("the decision is cleared and the result recorded",
          S.pending_changes() == {} and S.last_results()["habits"]["ok"] is True)
    row = [f for f in C.view()["files"] if f["id"] == "habits"][0]
    check("the Settings line now says locked", row["locked"] and row["can_unlock"] and not row["can_lock"], str(row))
    check("a second start does nothing more", S.apply_pending(force=True) == [])
    # unlock needs its own card
    r2, asked2 = ask("habits", "unlock", Verdict(False, "denied"))
    check("an unlock card is raised and a denial changes nothing", len(asked2) == 1 and S.state(p) == "locked")
    ask("habits", "unlock", Verdict(True, "approved"))
    check("the unlock yes is recorded, the file still locked", S.pending_changes() == {"habits": "unlock"} and S.state(p) == "locked")
    S.apply_pending(force=True)
    check("the next start unlocks it", S.state(p) == "plain" and raw_hits(p, WORD) > 0)


def t_a_file_in_use_stays_pending():
    if not S.available():
        print("skip  sqlcipher3 is not installed")
        return
    reset()
    p = make_habits()
    ask("habits", "lock", Verdict(True, "approved"))
    real = os.replace

    def busy(a, b):
        # only the database is "in use": Windows refuses to move an open file
        # away AND to put another file in its place
        if "habits.db" in (Path(str(a)).name, Path(str(b)).name):
            raise PermissionError("in use")
        return real(a, b)
    os.replace = busy
    try:
        S.apply_pending(force=True)
    finally:
        os.replace = real
    check("a file in use is not locked and not lost", S.state(p) == "plain" and raw_hits(p, WORD) > 0)
    check("the decision is kept for the next start", S.pending_changes() == {"habits": "lock"})
    check("the failure is told in plain words", "in use" in S.last_results()["habits"]["message"])
    S.apply_pending(force=True)
    check("the next start does it", S.state(p) == "locked")


def t_refusals_and_bad_input():
    reset()
    make_habits()
    r, _ = ask("habits", "lock", Verdict(True, "approved"), tier="auto")
    check("a looser line than ask is refused, no card", r[0] == 503 and "must be 'ask'" in r[1]["error"], str(r))
    check("... and nothing is pending", S.pending_changes() == {})
    for body in (None, [], {"file": "nope", "change": "lock"}, {"file": "habits", "change": "burn"}, {}):
        code, out = C.request_change(body, gate=lambda *a: Verdict(True, "approved"), tier_of=lambda a: "ask", spawn=now(None))
        check(f"bad input {body!r} is a 400", code == 400 and out["ok"] is False)
    code, out = C.request_change({"file": "mood", "change": "lock"}, gate=lambda *a: None, tier_of=lambda a: "ask", spawn=now(None))
    check("a file that does not exist yet is said plainly", code == 200 and "nothing to lock" in out["message"], str(out))
    code, out = C.request_change({"file": "habits", "change": "unlock"}, gate=lambda *a: None, tier_of=lambda a: "ask", spawn=now(None))
    check("unlocking a plain file is said plainly", code == 200 and "not locked" in out["message"], str(out))
    lib = S._cipher
    S._cipher = None
    try:
        code, out = C.request_change({"file": "habits", "change": "lock"}, gate=lambda *a: None, tier_of=lambda a: "ask", spawn=now(None))
        check("no library: said plainly, no card", code == 503 and "not installed" in out["error"], str(out))
    finally:
        S._cipher = lib


def t_the_http_handler():
    reset()
    sent = []

    class H:
        path = "/api/lock"

        def _send(self, code, body):
            sent.append((code, body))

        def do_GET(self):
            sent.append(("orig-get", None))

        def do_POST(self):
            sent.append(("orig-post", None))

    ok = {"origin": True, "token": True}
    msg = C.install(H, origin_ok=lambda s: ok["origin"], token_ok=lambda s: ok["token"],
                    read_body=lambda s: b'{"file": "nope", "change": "lock"}')
    check("install says what it did", "/api/lock" in msg)
    check("a second install is a no-op", "already on" in C.install(H, origin_ok=None, token_ok=None, read_body=None))
    h = H()
    h.do_GET()
    check("GET /api/lock answers the view", sent[-1][0] == 200 and sent[-1][1]["title"] == C.TITLE)
    ok["token"] = False
    h.do_GET()
    check("a missing token is a 401 and nothing else", sent[-1][0] == 401)
    ok["token"], ok["origin"] = True, False
    h.do_POST()
    check("a foreign origin is a 403", sent[-1][0] == 403)
    ok["origin"] = True
    h.do_POST()
    check("POST with a bad file is a 400", sent[-1][0] == 400)
    h.path = "/api/other"
    h.do_GET()
    h.do_POST()
    check("any other route goes to the original handler", sent[-2][0] == "orig-get" and sent[-1][0] == "orig-post")


def t_the_shipped_rows():
    toml = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    twin = (REPO / "jarvis-backend" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("both settings files carry the ask line",
          'lock_private_file        = "ask"' in toml and 'lock_private_file        = "ask"' in twin)
    import importlib.util
    spec = importlib.util.spec_from_file_location("base_gate_for_lock_card",
                                                  str(REPO / "jarvis-backend" / "jarvis_gate.py"))
    gate = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(REPO / "jarvis-backend"))
    sys.modules[spec.name] = gate
    try:
        spec.loader.exec_module(gate)
    finally:
        sys.modules.pop(spec.name, None)
        sys.path.remove(str(REPO / "jarvis-backend"))
    row = gate._RISK.get("lock_private_file")
    check("the base gate carries the risk row and the no-standing-rule entry",
          row is not None and row[0] == "yes" and row[1] == "local"
          and "lock_private_file" in gate._NO_RULE_FROM_DENIAL, row)
    plug = json.loads((REPO / "plugins" / "ready" / "lock-settings" / "plugin.json").read_text(encoding="utf-8"))
    check("the plug-in names this module", plug["module"] == "jarvis_lock_card" and plug["install"] == "handler")


TESTS = [t_the_view_lists_the_six_files, t_a_tap_changes_nothing_until_the_yes,
         t_denied_timed_out_refused_and_a_broken_gate_change_nothing, t_the_card_says_what_it_does,
         t_a_yes_records_then_the_next_start_locks, t_a_file_in_use_stays_pending,
         t_refusals_and_bad_input, t_the_http_handler, t_the_shipped_rows]


def main() -> int:
    for t in TESTS:
        print(f"\n--- {t.__name__} ---")
        try:
            t()
        except Exception:                                  # noqa: BLE001
            traceback.print_exc()
            check(f"{t.__name__} ran without raising", False)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
