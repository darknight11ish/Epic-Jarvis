"""jarvis_screenshot_lock.py - screenshots, and words read from them, never leave this PC.

NEW MODULE, shipped whole. The owner's words, 2026-12-27: "I don't want my
screenshots to be scanned by a cloud model".

WHAT IT IS, IN PLAIN WORDS
Every time Atlas reads the words in a screenshot, it remembers fingerprints of
them here (never the words themselves, only hashes, in memory). Before anything
goes to a cloud model or an internet service, the text is checked against those
fingerprints. A match is refused, and no card can approve it.

WHERE IT IS ASKED
    * jarvis_egress_gate.check_egress   - every cloud AI sender and web search
    * jarvis_router.choose              - the main chat's cloud lane
    * jarvis_live_cloud / _tools        - Atlas Live's cloud route and its cards
The pictures themselves never leave: a turn with a picture stays local already.

LIMITS, SAID PLAINLY
    * A run of six words, or a short line holding a number, is what is matched.
      A single word, or words the owner types again from memory, are the
      owner's own words and are not recognised.
    * Only words Atlas itself read are known. Text the owner copies out of a
      screenshot by hand is judged by the ordinary private-topic checks.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import urllib.parse
from collections import OrderedDict

#: The words a refusal says.
WORDS = ("Nothing was sent: that holds words read from your screenshots, and those never "
         "leave this PC.")

#: How many words in a row count as a match.
RUN = 6
#: A shorter line (this many words or more) counts when it holds a number: a code,
#: a total, an order number.
SHORT = 3
#: How many fingerprints are kept, newest first to stay.
MAX_PRINTS = 200_000

_LOCK = threading.RLock()
_PRINTS: "OrderedDict[bytes, None]" = OrderedDict()
_SEEDED = False

_TOKEN = re.compile(r"[a-z0-9]+")
#: A file in a screenshots folder, or named like one (Screenshot_2026..., "Screen Shot 1").
_FILE = re.compile(r"(?i)\bscreen[ _-]?shots?[\\/]|[\\/]screen[ _-]?shots?\b|\bscreen[ _-]?shot[ _-]?\d")


def _tokens(text: str) -> list:
    return _TOKEN.findall(str(text or "").casefold())


def _print(words: list) -> bytes:
    return hashlib.blake2b(" ".join(words).encode("utf-8"), digest_size=8).digest()


def _add(words: list) -> None:
    key = _print(words)
    _PRINTS[key] = None
    _PRINTS.move_to_end(key)
    while len(_PRINTS) > MAX_PRINTS:
        _PRINTS.popitem(last=False)


def remember(text: str) -> None:
    """Fingerprint the words read from one screenshot."""
    if not text:
        return
    with _LOCK:
        everything = _tokens(text)
        for i in range(len(everything) - RUN + 1):
            _add(everything[i:i + RUN])
        for line in str(text).splitlines():
            words = _tokens(line)
            if SHORT <= len(words) < RUN and any(c.isdigit() for w in words for c in w):
                _add(words)


def _seed() -> None:
    """Once a process: fingerprint what screenshot search read before a restart."""
    global _SEEDED
    if _SEEDED:
        return
    try:
        import jarvis_screenshot_words as SW
        import jarvis_reading_log as RL
        if not SW.enabled():
            return                      # nothing to seed yet; asked again later
        entries = RL.get_log().entries(SW.SOURCE)
    except Exception:                                         # noqa: BLE001 - asked again later
        return
    for e in sorted(entries, key=lambda e: float(e.extra.get("taken") or 0)):
        remember(e.text)
    _SEEDED = True


def _strings(value) -> list:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _strings(v)]
    return []


def _readable(payload) -> str:
    """What `payload` says: a JSON body is taken apart, a web address unquoted."""
    if isinstance(payload, (bytes, bytearray)):
        payload = bytes(payload).decode("utf-8", "replace")
    if isinstance(payload, str):
        head = payload.lstrip()[:1]
        if head in ("{", "["):
            try:
                return "\n".join(_strings(json.loads(payload)))
            except ValueError:
                pass
        return urllib.parse.unquote_plus(payload) if "%" in payload or "+" in payload else payload
    return "\n".join(_strings(payload))


def carries(payload) -> bool:
    """True when `payload` holds words Atlas read from one of the owner's screenshots."""
    with _LOCK:
        _seed()
        if not _PRINTS:
            return False
        words = _tokens(_readable(payload))
        for size in range(SHORT, RUN + 1):
            for i in range(len(words) - size + 1):
                if _print(words[i:i + size]) in _PRINTS:
                    return True
    return False


def from_screenshot_file(text: str) -> bool:
    """True when `text` names a screenshot file or folder (a file tool's result or path)."""
    return bool(_FILE.search(str(text or "")))


def _reset_for_tests() -> None:
    global _SEEDED
    with _LOCK:
        _PRINTS.clear()
        _SEEDED = False
