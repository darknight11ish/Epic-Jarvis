"""jarvis_anki.py - Anki bridge: export a review deck, and send it to Anki
(the owner's ask of 2026-12-23; JARVIS-API section 263).

NEW MODULE, shipped whole. It needs no patch: jarvis_decks.py's own handler
(installed by decks.patch) answers these routes and calls in here.

TWO THINGS, BOTH FROM ONE DECK
  * Export: an .apkg file Anki and AnkiDroid can open (genanki, MIT). The
    file holds the cards' words UNSEALED, so it is the owner's own tap, on the
    desktop only (the same named exception as the support-chat export). The
    package is built in memory: genanki's own write_to_file leaves a plain
    SQLite copy in the temp folder, so it is not used.
  * Send to Anki: the live link, through the AnkiConnect add-on the owner
    installs in Anki (GPL-3.0; nothing of it or of Anki, which is AGPL-3.0, is
    copied here - this is plain HTTP). One approval card per send, tier "ask",
    listing every card in full: the words leave Atlas, and Anki may sync them
    to AnkiWeb.

WHERE IT TALKS
  Only http://127.0.0.1:8765. Every other address is refused by check_url():
  no other host, no other port, no name such as "localhost", no redirects and
  no proxy. An AnkiConnect API key, when the owner set one in the add-on, is
  typed on the desktop only, kept in Credential Manager
  ("Jarvis Backend/AnkiConnect key"), sent only to that address, never logged
  and never returned by any route.

WHAT IT NEVER DOES
  Nothing is read back from Anki but the add-on's version and the names Anki
  itself reports. No card text from Anki is stored, learned, shown to the model
  or acted on. There is no model-callable tool and no voice command: only an
  app's tap starts a send.
"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import itertools
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import zipfile
from typing import Callable, Optional

#: The one address. check_url() refuses anything else.
ANKI_HOST, ANKI_PORT = "127.0.0.1", 8765
ANKI_URL = f"http://{ANKI_HOST}:{ANKI_PORT}"
API_VERSION = 6
#: AnkiConnect's replies here are tiny; a larger one is not believed.
MAX_REPLY = 1_000_000
TIMEOUT_S = 10.0
KEY_TARGET = "Jarvis Backend/AnkiConnect key"
KEY_MAX = 200
ACTION = "anki_add_cards"

#: Where cards go in Anki, and the note type made for them (its own, so a
#: translated "Basic" note type in a non-English Anki cannot break the send).
DECK_PREFIX = "Atlas::"
MODEL_NAME = "Atlas card"
MODEL_ID = 1_739_211_004          # fixed, so a re-import updates, not copies
CSS = ".card { font-family: sans-serif; font-size: 20px; text-align: center; }"
FRONT_TEMPLATE = "{{Front}}"
BACK_TEMPLATE = "{{FrontSide}}<hr id=answer>{{Back}}"
TAG = "atlas"
CARD_WAIT_S = 600.0

CLOSED = ("Anki is not answering. Open Anki on this PC (with the AnkiConnect add-on "
          "installed) and try again.")
KEY_WRONG = ("Anki refused the key. Put the same API key in Atlas as the one in the "
             "AnkiConnect add-on's settings.")


class AnkiError(Exception):
    def __init__(self, code: str, message: str, status: int = 503):
        super().__init__(code)
        self.code, self.message, self.status = code, message, status


def check_url(url: str) -> str:
    """The one address, or an AnkiError. Exactly scheme http, host 127.0.0.1,
    port 8765, and nothing else in the address."""
    if url not in (ANKI_URL, ANKI_URL + "/"):
        raise AnkiError("anki_address_refused",
                        "Atlas only talks to Anki at 127.0.0.1:8765 on this PC.", 400)
    return url


# --------------------------------------------------------------------------
#   The API key
# --------------------------------------------------------------------------

def _store():
    import jarvis_token_store as ts
    return ts.WindowsStore(target=KEY_TARGET)


def read_key(store=None) -> str:
    """The saved key, or "" (none saved, or nowhere to keep one)."""
    try:
        got = (store or _store()).read()
    except Exception:
        return ""
    if isinstance(got, bytes):
        got = got.decode("utf-8", "replace")
    return got or ""


def set_key(value, store=None) -> dict:
    """Save the key, or remove it when `value` is empty."""
    if not isinstance(value, str):
        raise AnkiError("bad_key", "Type the key from the AnkiConnect add-on, or leave it "
                        "empty to remove it.", 400)
    value = value.strip()
    if len(value) > KEY_MAX or any(ord(ch) < 32 for ch in value):
        raise AnkiError("bad_key", f"A key is at most {KEY_MAX} characters on one line.", 400)
    try:
        s = store or _store()
        if value:
            s.write(value)
        else:
            s.delete()
    except Exception as exc:
        raise AnkiError("key_store_unavailable", "The key could not be saved in Credential "
                        f"Manager ({type(exc).__name__}). Nothing was changed.")
    return {"ok": True, "key_set": bool(value)}


# --------------------------------------------------------------------------
#   Talking to AnkiConnect
# --------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _open(req, timeout: float):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    return opener.open(req, timeout=timeout)


def invoke(action: str, params: Optional[dict] = None, *, key: Optional[str] = None,
           url: str = ANKI_URL, opener: Optional[Callable] = None):
    """One AnkiConnect action: its `result`, or an AnkiError in plain words.
    Errors never carry the request body, so the key cannot leak into them."""
    check_url(url)
    body = {"action": action, "version": API_VERSION, "params": params or {}}
    key = read_key() if key is None else key
    if key:
        body["key"] = key
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with (opener or _open)(req, TIMEOUT_S) as res:
            raw = res.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AnkiError("anki_key_refused", KEY_WRONG, 409)
        raise AnkiError("anki_error", f"Anki answered with an error ({exc.code}).")
    except OSError:                       # refused, timed out, reset: Anki is closed
        raise AnkiError("anki_closed", CLOSED)
    if len(raw) > MAX_REPLY:
        raise AnkiError("anki_error", "Anki's answer was far too large, so it was ignored.")
    try:
        got = json.loads(raw.decode("utf-8"))
        error = got["error"]
        result = got["result"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise AnkiError("anki_error", "What answered on 127.0.0.1:8765 was not AnkiConnect.")
    if error:
        if "api key" in str(error).lower():
            raise AnkiError("anki_key_refused", KEY_WRONG, 409)
        clean = re.sub(r"\s+", " ", str(error))[:200]
        if key:
            clean = clean.replace(key, "...")
        raise AnkiError("anki_error", f"Anki said: {clean}")
    return result


# --------------------------------------------------------------------------
#   A deck's cards, as Anki fields
# --------------------------------------------------------------------------

def _field(text: str) -> str:
    """Plain text as an Anki field (Anki reads a field as HTML, so every
    character is escaped and only line breaks become <br>)."""
    return html.escape(str(text or ""), quote=True).replace("\r\n", "\n").replace("\n", "<br>")


def fields_of(card: dict) -> list:
    back = str(card.get("back") or "").strip()
    passage = str(card.get("passage") or "").strip()
    parts = [_field(back)] if back else []
    if passage:
        parts.append("<i>" + _field(passage) + "</i>")
    return [_field(card.get("front")), "<br><br>".join(parts)]


def _deck_number(deck_id: str) -> int:
    return (1 << 30) + int(hashlib.sha256(deck_id.encode("utf-8")).hexdigest()[:7], 16)


def _anki_name(name: str) -> str:
    """A deck name that stays one level under "Atlas" in Anki (`::` nests)."""
    clean = re.sub(r"[\x00-\x1f]", " ", str(name or "")).replace("::", ": ").strip()
    return DECK_PREFIX + (clean or "Deck")


def build_apkg(deck: dict, cards: list, *, now: Optional[float] = None) -> bytes:
    """The .apkg bytes for one deck. Built entirely in memory."""
    try:
        import genanki
    except Exception:
        raise AnkiError("export_unavailable", "Anki export needs the genanki package. Install "
                        "it with: py -3 -m pip install -r backend\\requirements.txt")
    model = genanki.Model(MODEL_ID, MODEL_NAME,
                          fields=[{"name": "Front"}, {"name": "Back"}],
                          templates=[{"name": "Card 1", "qfmt": FRONT_TEMPLATE,
                                      "afmt": BACK_TEMPLATE}], css=CSS)
    out = genanki.Deck(_deck_number(str(deck["id"])), _anki_name(deck["name"]))
    for card in cards:
        out.add_note(genanki.Note(model=model, fields=fields_of(card), tags=[TAG],
                                  guid=genanki.guid_for("atlas", str(card["id"]))))
    now = time.time() if now is None else now
    db = sqlite3.connect(":memory:")
    try:
        cur = db.cursor()
        genanki.Package(out).write_to_db(cur, now, itertools.count(int(now * 1000)))
        db.commit()
        raw = db.serialize()
    finally:
        db.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("collection.anki2", raw)
        z.writestr("media", "{}")
    return buf.getvalue()


def file_name(deck_name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", str(deck_name or "")).strip("-").lower()[:40]
    return f"atlas-{slug or 'deck'}.apkg"


def _deck_and_cards(deck_id: str, decks=None) -> tuple:
    """(deck, cards) from the sealed store, or the store's own plain-words error."""
    import jarvis_decks
    got = (decks or jarvis_decks.get()).deck_cards(deck_id)
    if not got["cards"]:
        raise AnkiError("nothing_to_send", "That deck has no cards yet.", 400)
    return got["deck"], got["cards"]


def export(deck_id: str, *, decks=None) -> dict:
    deck, cards = _deck_and_cards(deck_id, decks)
    data = build_apkg(deck, cards)
    return {"ok": True, "filename": file_name(deck["name"]), "cards": len(cards),
            "data": base64.b64encode(data).decode("ascii")}


# --------------------------------------------------------------------------
#   Send to Anki: one card, then the adds
# --------------------------------------------------------------------------

_LOCK = threading.Lock()
#: The latest send: {"state": "waiting" | "sending" | "done" | "refused" |
#: "failed", "words", "deck"}. Never holds a card's words.
_JOB: Optional[dict] = None


def _set(state: str, words: str, deck: str) -> None:
    global _JOB
    with _LOCK:
        _JOB = {"state": state, "words": words, "deck": deck, "at": time.time()}


def job() -> Optional[dict]:
    with _LOCK:
        j = dict(_JOB) if _JOB else None
    if j:
        j.pop("at", None)
    return j


def card_prompt(deck: dict, cards: list) -> str:
    """The approval card: every word that will leave Atlas, in full."""
    name = _anki_name(deck["name"])
    lines = [f"Add {len(cards)} card{'s' if len(cards) != 1 else ''} to Anki on this PC, "
             f"in the deck \"{name}\".",
             "Anki keeps them unencrypted, and if Anki syncs to AnkiWeb they go to "
             "Ankitects' servers too. Cards already there are skipped.",
             "If you say no: nothing is sent, and the deck stays in Atlas as it is.",
             ""]
    for i, c in enumerate(cards, 1):
        lines.append(f"{i}. Front: {c.get('front', '')}")
        lines.append(f"   Back: {c.get('back', '')}")
        if c.get("passage"):
            lines.append(f"   Passage: {c['passage']}")
    return "\n".join(lines)


def _add(deck: dict, cards: list, call: Callable) -> tuple:
    """(added, skipped). Makes the deck and the note type when missing."""
    name = _anki_name(deck["name"])
    call("createDeck", {"deck": name})
    if MODEL_NAME not in (call("modelNames", {}) or []):
        call("createModel", {"modelName": MODEL_NAME, "inOrderFields": ["Front", "Back"],
                             "css": CSS, "cardTemplates": [
                                 {"Name": "Card 1", "Front": FRONT_TEMPLATE,
                                  "Back": BACK_TEMPLATE}]})
    notes = []
    for card in cards:
        front, back = fields_of(card)
        notes.append({"deckName": name, "modelName": MODEL_NAME,
                      "fields": {"Front": front, "Back": back}, "tags": [TAG],
                      "options": {"allowDuplicate": False, "duplicateScope": "deck"}})
    fresh = call("canAddNotes", {"notes": notes})
    if not isinstance(fresh, list) or len(fresh) != len(notes):
        raise AnkiError("anki_error", "Anki's answer about the cards did not add up, so "
                        "nothing was added.")
    todo = [n for n, ok in zip(notes, fresh) if ok]
    added = 0
    if todo:
        ids = call("addNotes", {"notes": todo})
        added = sum(1 for i in (ids or []) if i)
    return added, len(notes) - added


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier_of(action: str) -> str:
    import jarvis_framework
    return str(jarvis_framework.action_tier(action))


def _spawn(fn: Callable) -> None:
    threading.Thread(target=fn, name="jarvis-anki-send", daemon=True).start()


def send(deck_id: str, *, decks=None, gate: Optional[Callable] = None,
         call: Optional[Callable] = None, tier_of: Optional[Callable] = None,
         spawn: Optional[Callable] = None) -> tuple:
    """POST /api/anki/send: check Anki is open, raise ONE card, return at once."""
    call = call or invoke
    deck, cards = _deck_and_cards(deck_id, decks)
    try:
        tier = (tier_of or _tier_of)(ACTION)
    except Exception as exc:
        tier = f"unreadable ({type(exc).__name__})"
    if tier != "ask":
        raise AnkiError("anki_tier", f"{ACTION} is tier {tier!r} in jarvis-framework.toml; "
                        "sending cards to Anki needs your yes, so it must be 'ask'. "
                        "Nothing was sent.", 409)
    call("version", {})                  # closed Anki or a wrong key: say so before a card
    name = deck["name"]
    global _JOB
    with _LOCK:                          # checked and taken in one step
        if _JOB and _JOB["state"] in ("waiting", "sending") \
                and time.time() - _JOB["at"] < CARD_WAIT_S:
            raise AnkiError("anki_busy", "A send to Anki is already waiting. Answer its "
                            "approval card first.", 409)
        _JOB = {"state": "waiting", "words": "Waiting for your yes on the approval card.",
                "deck": name, "at": time.time()}

    def run() -> None:
        try:
            verdict = (gate or _gate)(ACTION, {"cards": len(cards), "deck": _anki_name(name)},
                                      card_prompt(deck, cards))
            if not getattr(verdict, "allowed", False):
                _set("refused", "Not approved, so nothing was sent to Anki.", name)
                return
            _set("sending", "Sending to Anki.", name)
            added, skipped = _add(deck, cards, call)
            words = f"Added {added} card{'s' if added != 1 else ''} to Anki."
            if skipped:
                words += f" {skipped} already there or not accepted."
            _set("done", words, name)
        except AnkiError as exc:
            _set("failed", exc.message, name)
        except Exception as exc:
            _set("failed", f"Sending failed ({type(exc).__name__}).", name)

    (spawn or _spawn)(run)
    return 202, {"ok": True, "pending": True, "job": job()}


def status(*, call: Optional[Callable] = None, key_reader: Optional[Callable] = None) -> dict:
    """GET /api/anki: is Anki there, is a key saved, and how the last send went."""
    out = {"ok": True, "available": True, "why": "", "key_set": bool((key_reader or read_key)()),
           "job": job(), "address": f"{ANKI_HOST}:{ANKI_PORT}"}
    try:
        (call or invoke)("version", {})
    except AnkiError as exc:
        out["available"], out["why"] = False, exc.message
    return out


def reset_for_tests() -> None:
    global _JOB
    with _LOCK:
        _JOB = None
