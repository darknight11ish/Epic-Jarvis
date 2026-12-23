"""test_anki.py - the Anki bridge (jarvis_anki.py, JARVIS-API section 264).

    python3 backend/test_anki.py      (needs `cryptography`, `fsrs` and `genanki`)

What it proves:
  - only 127.0.0.1:8765 is ever spoken to: every other address is refused
    before a socket is opened, redirects and proxies are off;
  - the key goes in the request body and nowhere else: no error message, no
    status reply and no audit words carry it;
  - a closed Anki, a wrong key and a reply that is not AnkiConnect each give a
    plain-words message;
  - the .apkg is a zip holding a readable Anki collection with every card, the
    card's words escaped (no HTML or script survives as markup), no temporary
    plain-text file left behind, and a re-export keeps the same note ids;
  - send: no card unless the tier is "ask" and Anki answers; one card listing
    every card in full; nothing is added on a no; on a yes only new notes are
    added, under Atlas::<deck>, with their own note type;
  - the routes: export and the key are refused from anywhere but this PC.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sqlite3
import sys
import tempfile
import urllib.error
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_anki.py", "jarvis_decks.py")

import jarvis_anki as A  # noqa: E402
import jarvis_decks as D  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-anki-"))
KEY = b"k" * 32


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def raises(code, fn):
    try:
        fn()
    except A.AnkiError as e:
        return e.code == code, e
    except Exception as e:
        return False, e
    return False, None


DECK = {"id": "d1", "name": "Spanish :: verbs"}
CARDS = [{"id": "c1", "front": "What is <script>alert(1)</script>?", "back": "a & b\nsecond",
          "passage": "From <img src=x onerror=y>"},
         {"id": "c2", "front": "dos", "back": "", "passage": "two"}]


class Resp:
    def __init__(self, raw):
        self.raw = raw

    def read(self, n=-1):
        return self.raw if n < 0 else self.raw[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def answering(obj, seen=None):
    def open_(req, timeout):
        if seen is not None:
            seen.append((req.full_url, json.loads(req.data.decode())))
        return Resp(obj if isinstance(obj, bytes) else json.dumps(obj).encode())
    return open_


def t_address():
    for url in ("http://localhost:8765", "http://127.0.0.1:8766", "https://127.0.0.1:8765",
                "http://127.0.0.1.evil.example:8765", "http://192.168.1.5:8765",
                "http://127.0.0.1:8765/api", "http://user@127.0.0.1:8765", ""):
        opened = []
        ok, _ = raises("anki_address_refused",
                       lambda: A.invoke("version", key="", url=url,
                                        opener=lambda *a: opened.append(1)))
        check(f"refused and never dialled: {url or '(empty)'}", ok and not opened)
    check("the one address is allowed", A.check_url(A.ANKI_URL) == A.ANKI_URL)
    check("a redirect is not followed",
          A._NoRedirect().redirect_request(None, None, 302, "", {}, "http://x") is None)


def t_key_and_errors():
    secret = "s3cret-anki-key"
    seen = []
    out = A.invoke("version", key=secret, opener=answering({"result": 6, "error": None}, seen))
    check("the answer's result comes back", out == 6)
    check("the key is in the body only, and the address has none",
          seen[0][1]["key"] == secret and secret not in seen[0][0])
    seen.clear()
    A.invoke("version", key="", opener=answering({"result": 6, "error": None}, seen))
    check("no key saved: none is sent", "key" not in seen[0][1])

    def closed(req, timeout):
        raise urllib.error.URLError(ConnectionRefusedError())
    ok, e = raises("anki_closed", lambda: A.invoke("version", key=secret, opener=closed))
    check("Anki closed says to open it", ok and "Open Anki" in e.message)
    ok, e = raises("anki_key_refused", lambda: A.invoke(
        "version", key=secret,
        opener=answering({"result": None, "error": "valid api key must be provided"})))
    check("a wrong key is named", ok and secret not in e.message)
    ok, e = raises("anki_error", lambda: A.invoke(
        "x", key=secret, opener=answering({"result": None, "error": f"bad {secret} here"})))
    check("Anki's own error never echoes the key", ok and secret not in e.message)
    ok, _ = raises("anki_error", lambda: A.invoke("x", key="", opener=answering(b"<html>")))
    check("not AnkiConnect is said, not crashed", ok)
    ok, _ = raises("anki_error", lambda: A.invoke(
        "x", key="", opener=answering(b" " * (A.MAX_REPLY + 10))))
    check("a huge reply is refused", ok)

    class Store:
        v = None

        def read(self):
            return self.v

        def write(self, v):
            self.v = v

        def delete(self):
            self.v = None
    s = Store()
    check("a key is saved", A.set_key("  abc  ", s)["key_set"] and A.read_key(s) == "abc")
    check("an empty key removes it", not A.set_key("", s)["key_set"] and A.read_key(s) == "")
    ok, _ = raises("bad_key", lambda: A.set_key("a\nb", s))
    check("a two-line key is refused", ok)
    st = A.status(call=lambda a, p: 6, key_reader=lambda: secret)
    check("status says a key is set, never what it is",
          st["key_set"] and secret not in json.dumps(st))


def t_export():
    before = set(os.listdir(tempfile.gettempdir()))
    data = A.build_apkg(DECK, CARDS, now=1_800_000_000.0)
    check("no plain-text file is left in the temp folder",
          set(os.listdir(tempfile.gettempdir())) <= before)
    z = zipfile.ZipFile(io.BytesIO(data))
    check("the package holds a collection and a media list",
          set(z.namelist()) == {"collection.anki2", "media"})
    raw = _TMP / "col.anki2"
    raw.write_bytes(z.read("collection.anki2"))
    c = sqlite3.connect(str(raw))
    rows = c.execute("SELECT guid, flds, tags FROM notes ORDER BY id").fetchall()
    decks = c.execute("SELECT decks FROM col").fetchone()[0]
    c.close()
    check("every card is a note", len(rows) == 2)
    flds = "".join(r[1] for r in rows)
    check("no markup survives from a card's words",
          "<script" not in flds and "<img" not in flds and "&lt;script&gt;" in flds)
    check("line breaks become <br>", "a &amp; b<br>second" in flds)
    check("the deck is under Atlas and cannot nest", "Atlas::Spanish : verbs" in decks
          or "Atlas::Spanish :  verbs" in decks, decks[:200])
    again = A.build_apkg(DECK, CARDS, now=1_800_000_100.0)
    raw.write_bytes(zipfile.ZipFile(io.BytesIO(again)).read("collection.anki2"))
    c = sqlite3.connect(str(raw))
    check("a re-export keeps the same ids, so Anki updates rather than copies",
          [r[0] for r in c.execute("SELECT guid FROM notes ORDER BY id")] == [r[0] for r in rows])
    c.close()
    check("a plain file name", A.file_name("Spanish :: verbs!") == "atlas-spanish-verbs.apkg")


class Decks:
    def deck_cards(self, did):
        if did != "d1":
            raise D.DeckError("deck_not_found")
        return {"ok": True, "deck": DECK, "cards": CARDS}


class FakeAnki:
    def __init__(self, have=()):
        self.calls, self.have = [], set(have)

    def __call__(self, action, params):
        self.calls.append((action, params))
        if action == "modelNames":
            return ["Basic"]
        if action == "canAddNotes":
            return [n["fields"]["Front"] not in self.have for n in params["notes"]]
        if action == "addNotes":
            return list(range(1, len(params["notes"]) + 1))
        return None


class Verdict:
    def __init__(self, ok):
        self.allowed = ok


def t_send():
    asked = []

    def run(verdict, anki, tier="ask"):
        A.reset_for_tests()
        return A.send("d1", decks=Decks(), call=anki, tier_of=lambda a: tier,
                      spawn=lambda fn: fn(),
                      gate=lambda a, d, p: (asked.append((a, d, p)), Verdict(verdict))[1])

    for tier in ("auto", "notify", "never"):
        anki = FakeAnki()
        ok, _ = raises("anki_tier", lambda: run(True, anki, tier))
        check(f"tier {tier}: refused before anything", ok and not anki.calls)

    def closed(a, p):
        raise A.AnkiError("anki_closed", A.CLOSED)
    asked.clear()
    ok, _ = raises("anki_closed", lambda: run(True, closed))
    check("Anki closed: no card is raised", ok and not asked)

    asked.clear()
    anki = FakeAnki()
    run(False, anki)
    check("a no adds nothing", [a for a, _ in anki.calls] == ["version"]
          and A.job()["state"] == "refused")
    action, detail, prompt = asked[0]
    check("the card is anki_add_cards and lists every card in full",
          action == "anki_add_cards" and CARDS[0]["front"] in prompt and "dos" in prompt
          and "two" in prompt and "AnkiWeb" in prompt and "If you say no" in prompt)
    check("the gate's detail holds counts, not words",
          detail == {"cards": 2, "deck": "Atlas::Spanish : verbs"}
          or detail["cards"] == 2 and "alert" not in json.dumps(detail))

    anki = FakeAnki()
    code, out = run(True, anki)
    by = dict(anki.calls)
    check("a yes: deck, note type, then only the new notes",
          code == 202 and [a for a, _ in anki.calls]
          == ["version", "createDeck", "modelNames", "createModel", "canAddNotes", "addNotes"]
          and len(by["addNotes"]["notes"]) == 2)
    check("the job says how many", A.job() and A.job()["state"] == "done"
          and "Added 2 cards" in A.job()["words"])
    check("no card words in the job", "alert" not in json.dumps(A.job()))
    notes = by["addNotes"]["notes"]
    check("duplicates are off and the fields are escaped",
          not notes[0]["options"]["allowDuplicate"] and "<script" not in notes[0]["fields"]["Front"])

    anki = FakeAnki(have={A.fields_of(CARDS[0])[0]})
    run(True, anki)
    check("a card already in Anki is skipped", "1 already there" in A.job()["words"])

    A.reset_for_tests()
    A.send("d1", decks=Decks(), call=FakeAnki(), tier_of=lambda a: "ask", spawn=lambda fn: None,
           gate=lambda *a: Verdict(True))
    ok, _ = raises("anki_busy", lambda: A.send(
        "d1", decks=Decks(), call=FakeAnki(), tier_of=lambda a: "ask", spawn=lambda fn: None))
    check("a second send waits for the first card", ok)
    A.reset_for_tests()


def t_routes():
    check("status, key, send and export are the decks handler's",
          D.owns("GET", "/api/anki") and D.owns("POST", "/api/anki/key")
          and D.owns("POST", "/api/anki/send") and D.owns("POST", "/api/decks/d1/export"))
    check("the key and the export are this PC only; sending is not",
          D.pc_only("POST", "/api/anki/key") and D.pc_only("POST", "/api/decks/d1/export")
          and not D.pc_only("POST", "/api/anki/send"))

    class H:
        client_address = ("100.100.5.5", 1)

        class connection:
            @staticmethod
            def getsockname():
                return ("100.100.9.9", 2)
    check("another device is not this PC", not D._from_this_pc(H()))
    H.client_address = ("127.0.0.1", 1)
    check("this PC is", D._from_this_pc(H()))


def t_export_route():
    store = D.Decks(_TMP / "study.db", lambda: KEY, fuzz=False)
    did = store.create_deck("Nouns")["id"]
    store.keep({"deck": did}, [{"front": "casa", "back": "house", "passage": "la casa"}])
    out = A.export(did, decks=store)
    check("the export reads the sealed deck",
          out["cards"] == 1 and out["filename"] == "atlas-nouns.apkg"
          and base64.b64decode(out["data"])[:2] == b"PK")
    empty = store.create_deck("Empty")["id"]
    ok, _ = raises("nothing_to_send", lambda: A.export(empty, decks=store))
    check("an empty deck has nothing to export", ok)


for fn in (t_address, t_key_and_errors, t_export, t_send, t_routes, t_export_route):
    try:
        fn()
    except Exception as exc:
        import traceback
        traceback.print_exc()
        check(f"{fn.__name__} ran", False, type(exc).__name__)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
