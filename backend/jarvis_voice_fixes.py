"""jarvis_voice_fixes.py - "that word was wrong": tap-to-fix for dictation.

The owner's request (2026-12-22): after speaking, tap a word Atlas got wrong,
pick the right one, and have Atlas learn from it. Their three answers: it
starts with Dictate and voice drafts; a word is fixed by itself after the SAME
fix twice, marked, with undo; teaching the speech model the words waits
(docs/VOICE-CORRECTION-RESEARCH-2026-12-22.md).

THE SPEECH MODEL GIVES ONE ANSWER. There is no list of "or did you mean" words
to read back, so the suggestions here are made from, best first: the owner's
earlier fixes, the owner's own words that sound or are spelled alike, and a
short list of English words that sound the same.

What is kept: PAIRS OF WORDS ("cocoro" -> "Kokoro") and the owner's own words.
Never a sentence, never audio. One file on this PC, encrypted with a key in
Windows Credential Manager. Only the owner's own tap adds anything: the one
caller is the authenticated route below, and no model tool reaches it.

Learned fixes are applied to `source=dictate` clips only (words that land in a
box the owner reads before sending) - never to a talk, wake or Live turn, so a
learned fix cannot change what Atlas acts on.

Routes (GET/POST /api/voice/fixes) need no patch: jarvis_answer_style.py's
install() calls install() here.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Callable, Optional

PATH = "/api/voice/fixes"
KEY_TARGET = "Jarvis Backend/voice fixes key"
FILE_NAME = "voice_fixes.enc"
_AAD = b"atlas-voice-fixes-1"

MAX_FIXES = 500
MAX_WORDS = 500
MAX_LEN = 60
AUTO_AFTER = 2
MAX_SUGGESTIONS = 3

#: A pair with any of these on either side is refused: the words that decide
#: something (a yes or no, "stop") and the assistant's own name and greeting.
NEVER = frozenset("""yes yeah yep yup no nope nah stop cancel approve approved deny denied
confirm okay ok atlas jarvis hey not don't dont never""".split())

#: Words that sound the same. Offered as suggestions, never applied by itself.
_HOMOPHONES = (
    "their there they're", "to too two", "your you're", "its it's", "hear here",
    "right write rite", "know no", "new knew", "one won", "for four fore",
    "by buy bye", "see sea", "son sun", "which witch", "whether weather",
    "where wear ware", "than then", "affect effect", "accept except",
    "principal principle", "peace piece", "brake break", "week weak",
    "meet meat", "mail male", "road rode", "steal steel", "plain plane",
    "pair pear", "flour flower", "hole whole", "knight night", "sight site cite",
    "allowed aloud", "bare bear", "board bored", "cell sell", "cent sent scent",
    "heal heel", "hour our", "made maid", "pail pale", "red read", "sail sale",
    "tail tale", "threw through", "wait weight", "waste waist", "way weigh",
)

#: Ordinary words. A fix of one of these is suggested but never automatic: a
#: rule that rewrote them would damage sentences that were heard correctly.
#: This is a short list, not a dictionary.
_COMMON = frozenset("""a about after again all also am an and another any are around as ask at
back be because been before being best better between big both but call came
can come could day did do does done down each end even every few find first
from get give go going good got great had has have he her here him his home how
i if in into is it its just keep kind last late later left let like little live
long look made make man many may me mean meet might more most much must my
name need never new next night now of off old on once one only open or other
our out over own part people place play put read right run said same say see
she should show since small so some something still such take tell than thank
that the their them then there these they thing think this those through time
to today too two under up us use very want was way we week well went were what
when where which while who why will with word work would year you your bill
mark will may june bob sue art pat rose grace hope""".split())
for _group in _HOMOPHONES:
    _COMMON = _COMMON | frozenset(_group.split())

_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")
_LOCK = threading.RLock()
_KEY_PROVIDER: Optional[Callable[[], bytes]] = None


class Unavailable(Exception):
    """The list cannot be read or kept; the message is for the owner."""


def _config_dir() -> Path:
    override = str(os.environ.get("JARVIS_CONFIG_DIR", "") or "").strip()
    if override:
        return Path(override)
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:
        return Path.home() / ".openjarvis"


def _path() -> Path:
    return _config_dir() / FILE_NAME


def set_key_provider(provider: Optional[Callable[[], bytes]]) -> None:
    """For the tests: a callable returning 32 bytes."""
    global _KEY_PROVIDER
    _KEY_PROVIDER = provider


def _aead(*, create: bool):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except Exception:
        raise Unavailable("the cryptography package is not installed, so the word "
                          "list cannot be kept encrypted") from None
    try:
        if _KEY_PROVIDER is not None:
            return AESGCM(_KEY_PROVIDER())
        import jarvis_chat_log
        store = jarvis_chat_log.CredentialKey(KEY_TARGET)
        # A key is only made while there is no list yet: never over one.
        key = store() if create and not _path().is_file() else store.get_existing()
    except Exception:
        raise Unavailable("the key for the word list could not be read from "
                          "Windows Credential Manager") from None
    if not key:
        raise Unavailable("the key for the word list is missing from Windows "
                          "Credential Manager, so the list cannot be opened")
    return AESGCM(key)


def _empty() -> dict:
    return {"enabled": True, "fixes": [], "words": []}


def _load() -> dict:
    path = _path()
    if not path.is_file():
        return _empty()
    aead = _aead(create=False)
    try:
        blob = path.read_bytes()
        data = json.loads(aead.decrypt(blob[:12], blob[12:], _AAD))
        out = _empty()
        out.update({k: data[k] for k in out if k in data})
        return out
    except Exception:
        raise Unavailable("the word list on this PC could not be opened") from None


def _save(data: dict) -> None:
    aead = _aead(create=True)
    path = _path()
    nonce = secrets.token_bytes(12)
    blob = nonce + aead.encrypt(nonce, json.dumps(data).encode("utf-8"), _AAD)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(blob)
        os.replace(tmp, path)
    except OSError:
        raise Unavailable("the word list could not be written on this PC") from None


def _clean(value) -> str:
    """One word or short phrase, spaces tidied; "" when it is not one."""
    out = " ".join(str(value or "").split())
    if not out or len(out) > MAX_LEN or not _WORD_RE.search(out):
        return ""
    if any(ord(c) < 32 for c in out) or "=" in out:
        return ""
    return out


def _blocked(text: str) -> bool:
    return any(w.lower().replace("\u2019", "'") in NEVER for w in _WORD_RE.findall(text))


def _ordinary(text: str) -> bool:
    words = _WORD_RE.findall(text)
    return bool(words) and all(w.lower() in _COMMON for w in words)


def _is_auto(fix: dict) -> bool:
    if fix.get("always"):
        return True
    return fix.get("times", 0) >= AUTO_AFTER and not _ordinary(fix.get("heard", ""))


def _public(fix: dict) -> dict:
    return {"id": fix["id"], "heard": fix["heard"], "meant": fix["meant"],
            "times": fix["times"], "auto": _is_auto(fix)}


def view() -> dict:
    with _LOCK:
        data = _load()
    return {"ok": True, "enabled": bool(data["enabled"]),
            "words": list(data["words"]),
            "fixes": [_public(f) for f in reversed(data["fixes"])]}


def record(heard, meant, *, always: bool = False) -> dict:
    """The owner changed `heard` into `meant`."""
    heard, meant = _clean(heard), _clean(meant)
    if not heard or not meant or heard == meant:
        return {"ok": False, "error": "say which word was heard and what it should be"}
    if _blocked(heard) or _blocked(meant):
        return {"ok": False, "error": "words like yes, no, stop and Atlas are never "
                                      "changed by a learned fix"}
    with _LOCK:
        data = _load()
        low = heard.lower()
        # Changing a word back is the undo: the pair that did it is forgotten.
        back = [f for f in data["fixes"]
                if f["heard"].lower() == meant.lower() and f["meant"].lower() == low]
        if back:
            data["fixes"] = [f for f in data["fixes"] if f not in back]
            _save(data)
            return {"ok": True, "undone": True, "auto": False, "times": 0}
        found = None
        for f in data["fixes"]:
            if f["heard"].lower() != low:
                continue
            if f["meant"] == meant:
                found = f
            else:
                # The owner chose something else: the older choice stops
                # being automatic until it is chosen twice again.
                f["times"], f["always"] = min(f["times"], 1), False
        if found is None:
            found = {"id": secrets.token_hex(6), "heard": heard, "meant": meant,
                     "times": 0, "always": False}
        else:
            data["fixes"].remove(found)
        found["times"] += 1
        found["always"] = bool(found["always"] or always)
        found["at"] = int(time.time())
        data["fixes"] = (data["fixes"] + [found])[-MAX_FIXES:]
        _save(data)
    return {"ok": True, "id": found["id"], "times": found["times"], "auto": _is_auto(found)}


def add_word(word) -> dict:
    word = _clean(word)
    if not word or _blocked(word):
        return {"ok": False, "error": "that cannot be added as one of your words"}
    with _LOCK:
        data = _load()
        data["words"] = [w for w in data["words"] if w.lower() != word.lower()]
        if len(data["words"]) >= MAX_WORDS:
            return {"ok": False, "error": "your word list is full - forget one first"}
        data["words"].append(word)
        _save(data)
    return {"ok": True}


def forget(*, fix_id: str = "", word: str = "") -> dict:
    with _LOCK:
        data = _load()
        before = len(data["fixes"]) + len(data["words"])
        if fix_id:
            data["fixes"] = [f for f in data["fixes"] if f["id"] != fix_id]
        if word:
            data["words"] = [w for w in data["words"] if w.lower() != str(word).lower()]
        if before == len(data["fixes"]) + len(data["words"]):
            return {"ok": False, "error": "that is not in the list"}
        _save(data)
    return {"ok": True}


def set_enabled(on: bool) -> dict:
    with _LOCK:
        data = _load()
        data["enabled"] = bool(on)
        _save(data)
    return {"ok": True, "enabled": bool(on)}


# ---------------------------------------------------------------------------
#   Applying the learned fixes, and suggesting other words
# ---------------------------------------------------------------------------

def _sound(word: str) -> str:
    """A rough "how it sounds" key for English. Good enough to put "Kokoro"
    beside "cocoro"; not a pronunciation dictionary."""
    w = re.sub(r"[^a-z]", "", word.lower())
    for old, new in (("ph", "f"), ("ck", "k"), ("kn", "n"), ("wr", "r"), ("wh", "w"),
                     ("gh", "g"), ("qu", "kw"), ("q", "k"), ("x", "ks"), ("z", "s")):
        w = w.replace(old, new)
    w = re.sub(r"c(?=[eiy])", "s", w).replace("c", "k")
    if not w:
        return ""
    w = w[0] + re.sub(r"[aeiouyhw]", "", w[1:])
    if w[0] in "aeiouy":
        w = "a" + w[1:]
    return re.sub(r"(.)\1+", r"\1", w)


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def _suggest(word: str, data: dict, own_words) -> list:
    low = word.lower()
    out: list = []

    def add(candidate: str) -> None:
        if (candidate and candidate != word and candidate not in out
                and not _blocked(candidate) and len(out) < MAX_SUGGESTIONS):
            out.append(candidate)

    if _blocked(word):
        return out
    for f in sorted(data["fixes"], key=lambda f: -f["times"]):
        if f["heard"].lower() == low:
            add(f["meant"])
    key = _sound(word)
    scored = []
    for own in list(data["words"]) + list(own_words):
        other = own.lower()
        if " " in other or len(other) < 3:
            continue
        d = _distance(low, other)
        sounds = bool(key) and _sound(other) == key
        if d == 0 or sounds or (d <= 2 and min(len(low), len(other)) >= 4):
            scored.append((0 if sounds else 1, d, own))
    for _a, _b, own in sorted(scored):
        add(own)
    for group in _HOMOPHONES:
        members = group.split()
        if low.replace("\u2019", "'") in members:
            for other in members:
                if other != low.replace("\u2019", "'"):
                    add(other.capitalize() if word[:1].isupper() else other)
    return out


def _cased(heard: str, meant: str) -> str:
    """Keep the sentence's capital: "Cocoro" -> "Kokoro", "Teh" -> "The"."""
    if heard[:1].isupper() and meant.islower():
        return meant[:1].upper() + meant[1:]
    return meant


def finish(text: str, own_words=()) -> tuple:
    """(text, lead, words) for a dictated sentence.

    `words` is one row per word of the returned text: {"w": the word, "after":
    what follows it, "was": what was heard when a learned fix changed it, else
    "", "suggest": up to three other words}. `lead + w + after + ...` is the
    text exactly, so an app can swap one word and rebuild it. Never raises: a
    list that cannot be read leaves the text as it was, with no words."""
    try:
        with _LOCK:
            data = _load()
        if not data["enabled"]:
            return text, "", []
        rules = sorted((f for f in data["fixes"] if _is_auto(f)),
                       key=lambda f: (-len(f["heard"]), -f.get("at", 0)))
        done: dict = {}
        if rules:
            table: dict = {}
            for f in rules:
                table.setdefault(f["heard"].lower(), f["meant"])
            pattern = re.compile(
                r"(?<![\w'\u2019-])(?:"
                + "|".join(r"\s+".join(map(re.escape, h.split())) for h in table)
                + r")(?![\w'\u2019-])", re.I)
            parts, end, size = [], 0, 0
            for m in pattern.finditer(text):
                heard = m.group(0)
                meant = table.get(" ".join(heard.split()).lower())
                if meant is None:
                    continue
                new = _cased(heard, meant)
                size += m.start() - end
                parts += [text[end:m.start()], new]
                if new != heard:
                    done[size] = (heard, len(new))
                size += len(new)
                end = m.end()
            text = "".join(parts) + text[end:]
        # One row per word - except that a fix which wrote several words is
        # one row, so undoing it takes all of them back.
        found, skip_to = [], 0
        for m in _WORD_RE.finditer(text):
            if m.start() < skip_to:
                continue
            was, size = done.get(m.start(), ("", 0))
            skip_to = m.start() + size if was else m.end()
            found.append((m.start(), max(skip_to, m.end()), was))
        words = []
        for i, (start, end, was) in enumerate(found):
            nxt = found[i + 1][0] if i + 1 < len(found) else len(text)
            word = text[start:end]
            words.append({"w": word, "after": text[end:nxt], "was": was,
                          "suggest": _suggest(word, data, own_words)})
        lead = text[:found[0][0]] if found else text
        return text, lead, words
    except Exception:
        return text, "", []


# ---------------------------------------------------------------------------
#   The route
# ---------------------------------------------------------------------------

def handle_get() -> tuple:
    try:
        return 200, view()
    except Unavailable as exc:
        return 503, {"ok": False, "error": str(exc)}


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "expected a JSON object"}
    op = body.get("op")
    try:
        if op in ("fix", "always"):
            out = record(body.get("heard"), body.get("meant"), always=op == "always")
        elif op == "add_word":
            out = add_word(body.get("word"))
        elif op == "forget":
            out = forget(fix_id=str(body.get("id") or ""), word=str(body.get("word") or ""))
        elif op == "enable" and isinstance(body.get("on"), bool):
            out = set_enabled(body["on"])
        else:
            return 400, {"ok": False, "error": "unknown request"}
    except Unavailable as exc:
        return 503, {"ok": False, "error": str(exc)}
    return (200 if out.get("ok") else 400), out


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so /api/voice/fixes is answered here; every other
    request goes straight to the original (the jarvis_answer_style shape)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_voice_fixes", False):
        return "voice-fixes    tap-to-fix (already on)"
    from urllib.parse import urlsplit

    def _mine(self) -> bool:
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") == PATH

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        if not _mine(self):
            return get0(self)
        if not _allowed(self):
            return None
        return self._send(*handle_get())

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            body = None
        return self._send(*handle_post(body))

    # Keep the marks of the wrappers underneath, so they are not installed twice.
    do_GET.__dict__.update(get0.__dict__)
    do_POST.__dict__.update(post0.__dict__)
    do_GET._jarvis_voice_fixes = True
    do_POST._jarvis_voice_fixes = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "voice-fixes    tap-to-fix (GET/POST /api/voice/fixes)"
