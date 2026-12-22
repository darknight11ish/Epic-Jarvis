"""jarvis_webarchive.py - an old or deleted web page, from the Internet
Archive's Wayback Machine.

WHAT IT DOES, IN PLAIN WORDS

  * On request ("show the old version of <address>", "what did this page say
    before"), optionally for a date: find the saved copy closest to that date
    (the newest one without a date) and read its words.
  * When a page read finds the page gone, jarvis_readpage says so and offers
    this. Nothing is sent to archive.org by that offer: it is only words.

BEFORE ANYTHING LEAVES THIS PC

  * The switch (Settings, Web search, "Look up old pages in the web archive").
  * The address is checked (`archive_problem`): never this PC, a home or
    private network, a local name, a name with a password in it, or an
    address carrying a sign-in token or a personal query string. Such an
    address is refused with plain words and NO card.
  * ONE approval card per lookup, naming the address and saying that the
    Internet Archive will be told it. The gate action is `web_archive`, tier
    "ask": the same shape as read_web_page.

Two GETs after a yes, both to archive.org only: the lookup (availability API,
then the CDX API if that says nothing) and the saved copy itself. A redirect
anywhere else is refused. The copy's address is built here from the capture
time and the checked address, never taken from what the archive answered.

The words are OUTSIDE text, exactly like any web page's: never instructions,
never learned, and no link in them is followed. Nothing is written to disk.

    python3 test_webarchive.py
"""
from __future__ import annotations

import datetime as _dt
import gzip
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

ACTION = "web_archive"
TIMEOUT = 20.0
MAX_LOOKUP_BYTES = 200_000

AVAILABLE_URL = "https://archive.org/wayback/available"
CDX_URL = "https://web.archive.org/cdx/search/cdx"
SNAPSHOT_URL = "https://web.archive.org/web/{stamp}id_/{url}"
ARCHIVE_HOSTS = frozenset({"archive.org", "web.archive.org"})

SWITCH_LABEL = "Look up old pages in the web archive"
SWITCH_DETAIL = ("Lets Atlas get an old or deleted web page from the Internet "
                 "Archive, and offer to when a page is gone. Every lookup asks you "
                 "first, because it tells archive.org the address.")
OFF_SAID = ("Looking up old pages in the web archive is switched off. Turn it on in "
            "Settings -> Web search. Nothing was sent.")
UNKNOWN_DATE = "Say the date as a year, a month and year, or a full date."


class ArchiveError(ValueError):
    """Plain words, fit to show a person or the model."""


# --------------------------------------------------------------------------
#   The switch - kept in web search's own settings file
# --------------------------------------------------------------------------

def enabled() -> bool:
    try:
        import jarvis_search as WS
        return WS.settings().get("archive", True) is True
    except Exception:
        return False


# --------------------------------------------------------------------------
#   What must never reach archive.org
# --------------------------------------------------------------------------

#: Name endings that only mean something on a private network.
_LOCAL_ENDINGS = (".local", ".lan", ".home", ".corp", ".internal", ".intranet",
                  ".private", ".test", ".localhost", ".invalid", ".localdomain",
                  ".onion", ".arpa", ".ts.net", ".nord")

#: Query names that carry a sign-in, a key or something personal. Matched on
#: whole words of the name ("access_token", "user-id"), and "token"/"secret"/
#: "password"/"session" anywhere in it.
_PRIVATE_KEYS = frozenset({
    "token", "key", "apikey", "auth", "sig", "signature", "session", "sid",
    "password", "passwd", "pwd", "pass", "secret", "code", "otp", "pin",
    "email", "mail", "user", "userid", "username", "uid", "login", "account",
    "acct", "customer", "client", "member", "phone", "tel", "mobile", "name",
    "firstname", "lastname", "address", "dob", "ssn", "invite", "reset",
    "magic", "jwt", "ticket", "credential", "credentials", "ref_id"})
_PRIVATE_PARTS = ("token", "secret", "passw", "session", "apikey", "auth", "signature")
#: Path words after which the next piece is usually a one-time secret.
_SECRET_AFTER = frozenset({"reset", "invite", "token", "verify", "confirm", "activate",
                           "unsubscribe", "magic", "auth", "session", "share", "s"})
_EMAIL = re.compile(r"[^\s@/?&=]+@[^\s@/?&=]+\.[a-z]{2,}", re.I)


def _looks_random(piece: str) -> bool:
    """A long mixed run of letters and digits, the shape of a key. An ordinary
    slug ("how-to-descale-a-kettle-2024") is words split by hyphens and is not."""
    for run in re.split(r"[-_.~+]", piece):
        if len(run) >= 20 and re.search(r"[A-Za-z]", run) and re.search(r"\d", run):
            return True
    return len(piece) >= 32 and bool(re.fullmatch(r"[0-9a-fA-F-]{32,}", piece))


def _secret_words(url: str) -> str:
    try:
        import jarvis_search as WS
        return str(WS._secret_in(url) or "")
    except Exception:
        return ""


def _query_problem(parts) -> str:
    query = parts.query
    if not query:
        return ""
    if len(query) > 200:
        return "its query string is long, the kind that carries personal details"
    for name, value in urllib.parse.parse_qsl(query, keep_blank_values=True):
        low = name.lower()
        words = {w for w in re.split(r"[^a-z0-9]+", low) if w}
        if words & _PRIVATE_KEYS or any(p in low for p in _PRIVATE_PARTS):
            return f"its \"{name[:30]}\" part looks like a sign-in or personal detail"
        if _EMAIL.search(value) or _looks_random(value) or _looks_random(name):
            return "its query string carries what looks like a key or a personal detail"
        if len(value) > 60:
            return "its query string carries a long value that may be personal"
    return ""


def archive_problem(url: str) -> str:
    """"" when `url` may be told to archive.org, else the plain sentence why
    not. A name that no longer resolves is allowed (a dead site is what an
    archive is for), but only an ordinary public-looking name."""
    import jarvis_local_http as LH
    refuse = "That address is not sent to the web archive: "
    try:
        parts = urllib.parse.urlsplit(str(url or "").strip())
        scheme, host, port = parts.scheme.lower(), parts.hostname or "", parts.port
    except ValueError:
        return refuse + "it could not be read."
    if scheme not in ("http", "https") or not host:
        return refuse + "it needs to start with http:// or https:// and name a site."
    if parts.username is not None or parts.password is not None:
        return refuse + "it has a name or password in it."
    host = host.rstrip(".").lower()
    addrs = LH._resolved_addresses(host)
    if any(LH._is_private(ip) for ip in addrs):
        return refuse + "it is on this PC or a private network."
    if "." not in host and ":" not in host:
        return refuse + "it is a local network name."
    if host.endswith(_LOCAL_ENDINGS):
        return refuse + "it is a local or private network name."
    if not addrs and not re.search(r"\.([a-z]{2,}|xn--[a-z0-9-]+)$", host):
        return refuse + "it is not an ordinary public web address."
    if port not in (None, 80, 443):
        return refuse + "it uses an unusual port, the kind private services use."
    path = urllib.parse.unquote(parts.path)
    if _EMAIL.search(path) or _EMAIL.search(urllib.parse.unquote(parts.query)):
        return refuse + "it has an email address in it."
    pieces = [p for p in path.split("/") if p]
    for i, piece in enumerate(pieces):
        after = pieces[i - 1].lower() if i else ""
        if _looks_random(piece) or (after in _SECRET_AFTER and len(piece) >= 16
                                    and re.search(r"\d", piece)):
            return refuse + "part of it looks like a private link or a key."
    why = _query_problem(parts)
    if why:
        return refuse + why + "."
    if _secret_words(url):
        return refuse + "it looks like it holds a password or a key."
    return ""


# --------------------------------------------------------------------------
#   The date
# --------------------------------------------------------------------------

_MONTHS = ("january", "february", "march", "april", "may", "june", "july",
           "august", "september", "october", "november", "december")


def _month_number(word: str) -> int:
    word = word.lower().rstrip(".")
    for i, m in enumerate(_MONTHS, 1):
        if word == m or (len(word) >= 3 and m.startswith(word)):
            return i
    return 0


def parse_date(value) -> tuple:
    """(digits for the archive, plain words) - ("", "") for no date. Accepts
    2023, 2023-05, 2023-05-04, "May 2023", "4 May 2023", "May 4, 2023"."""
    text = " ".join(str(value or "").replace(",", " ").split()).strip(" .?!")
    if not text:
        return "", ""
    y = m = d = 0
    got = re.fullmatch(r"(\d{4})(?:[-/](\d{1,2})(?:[-/](\d{1,2}))?)?", text)
    if got:
        y, m, d = int(got[1]), int(got[2] or 0), int(got[3] or 0)
    else:
        words = [re.sub(r"(?<=\d)(st|nd|rd|th)$", "", w, flags=re.I)
                 for w in text.split() if w.lower() != "of"]
        years = [w for w in words if re.fullmatch(r"\d{4}", w)]
        months = [_month_number(w) for w in words if w[:1].isalpha()]
        days = [w for w in words if re.fullmatch(r"\d{1,2}", w)]
        if len(years) != 1 or len(months) != 1 or not months[0] or len(days) > 1 \
                or len(words) != 2 + len(days):
            raise ArchiveError(UNKNOWN_DATE)
        y, m, d = int(years[0]), months[0], int(days[0]) if days else 0
    if not 1996 <= y <= _dt.date.today().year:
        raise ArchiveError("The web archive has pages from 1996 to today.")
    try:
        _dt.date(y, m or 1, d or 1)
    except ValueError:
        raise ArchiveError(UNKNOWN_DATE)
    digits = f"{y:04d}" + (f"{m:02d}" if m else "") + (f"{d:02d}" if m and d else "")
    said = str(y)
    if m:
        said = f"{_MONTHS[m - 1].title()} {y}"
        if d:
            said = f"{d} {said}"
    return digits, said


def captured_words(stamp: str) -> str:
    """"3 March 2024" from a 14-digit capture time."""
    return f"{int(stamp[6:8])} {_MONTHS[int(stamp[4:6]) - 1].title()} {int(stamp[:4])}"


# --------------------------------------------------------------------------
#   The lookup, the card, the read
# --------------------------------------------------------------------------

@dataclass
class Lookup:
    url: str
    stamp: str = ""       # digits asked for, "" = the newest copy
    when: str = ""        # the same in words
    offset: int = 0


def prepare(url, date="", offset=0) -> Lookup:
    """Checked and ready for a card. Raises ArchiveError (plain words, no
    card) when it must not be sent. No request leaves the PC here."""
    import jarvis_readpage as RP
    if not enabled():
        raise ArchiveError(OFF_SAID)
    try:
        clean = RP.check_url(url)
        at = RP.check_offset(offset)
    except RP.ReadError as exc:
        raise ArchiveError(str(exc))
    clean = clean.split("#", 1)[0]
    why = archive_problem(clean)
    if why:
        raise ArchiveError(why)
    stamp, when = parse_date(date)
    return Lookup(clean, stamp, when, at)


def describe(look: Lookup) -> str:
    """The card."""
    return "\n".join([
        "Look up an old copy of this page in the web archive?",
        "",
        f"Page: {look.url}",
        f"Date: {'the copy closest to ' + look.when if look.when else 'the newest copy'}",
        "",
        "Your PC will contact the Internet Archive (archive.org) and tell it this "
        "address, and archive.org will see this PC's address. It cannot be taken back. "
        "Nothing else of yours is sent.",
        "",
        "The words of the old copy are outside text: Jarvis never follows a link in "
        "them, never treats them as instructions and never learns a fact from them.",
        "",
        "If you say no: nothing is sent.",
    ])


class _ArchiveOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_archive(newurl):
            raise urllib.error.HTTPError(req.full_url, code,
                                         "refused to follow a redirect off archive.org",
                                         headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _is_archive(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
        return parts.scheme == "https" and (parts.hostname or "") in ARCHIVE_HOSTS
    except ValueError:
        return False


def _default_fetch(url: str, limit: int) -> tuple:
    """ONE GET of an archive.org address: (body, content-type)."""
    import jarvis_local_http as LH
    if not _is_archive(url):
        raise ArchiveError("that is not an archive.org address")
    req = urllib.request.Request(url, headers={"User-Agent": "Atlas (web archive lookup)",
                                               "Accept-Encoding": "identity"})
    with LH.public_urlopen(req, TIMEOUT, _ArchiveOnly()) as resp:
        body = resp.read(limit + 1)
        headers = resp.headers
        kind = (headers.get("Content-Type", "") if headers else "") or ""
        packed = (headers.get("Content-Encoding", "") if headers else "") or ""
    # A saved copy can come back still compressed, whatever was asked for.
    if "gzip" in packed.lower() or body[:2] == b"\x1f\x8b":
        try:
            body = gzip.GzipFile(fileobj=io.BytesIO(body)).read(limit + 1)
        except (OSError, EOFError):
            raise ArchiveError("the saved copy could not be unpacked")
    return body, kind


@dataclass
class Deps:
    #: (url, byte limit) -> (body, content-type). None: _default_fetch.
    fetch: Optional[Callable[[str, int], tuple]] = None


DEPS = Deps()


def _stamp_of(value) -> str:
    text = str(value or "")
    return text if re.fullmatch(r"(19|20)\d\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{6}",
                                text) else ""


def find(look: Lookup, fetch) -> str:
    """The 14-digit time of the saved copy, or "" when there is none."""
    asked = {"url": look.url}
    if look.stamp:
        asked["timestamp"] = look.stamp
    first_error = None
    try:
        body, _ = fetch(AVAILABLE_URL + "?" + urllib.parse.urlencode(asked), MAX_LOOKUP_BYTES)
        snap = json.loads(body.decode("utf-8", "replace"))["archived_snapshots"]["closest"]
        if str(snap.get("status")) == "200" and _stamp_of(snap.get("timestamp")):
            return snap["timestamp"]
    except Exception as exc:
        first_error = exc
    query = [("url", look.url), ("output", "json"), ("fl", "timestamp"),
             ("filter", "statuscode:200")]
    if look.stamp:
        query += [("closest", look.stamp), ("sort", "closest"), ("limit", "1")]
    else:
        query += [("limit", "-1")]
    try:
        body, _ = fetch(CDX_URL + "?" + urllib.parse.urlencode(query), MAX_LOOKUP_BYTES)
        text = body.decode("utf-8", "replace").strip()
        rows = json.loads(text) if text else []
        for row in rows[1:]:
            if row and _stamp_of(row[0]):
                return row[0]
        return ""
    except Exception as exc:
        # One of the two said "nothing" cleanly and the other failed: that is
        # not the same as "there is no copy", so say it did not answer.
        raise ArchiveError(f"The web archive did not answer "
                           f"({type(first_error or exc).__name__}). Nothing was read.")


def run(look: Lookup, *, deps: Optional[Deps] = None) -> dict:
    """The lookup and one saved copy. {"ok", "archived", "captured", ...} or
    {"ok": False, "why"}."""
    import jarvis_readpage as RP
    deps = deps or DEPS
    if not enabled():
        return {"ok": False, "why": OFF_SAID}
    why = archive_problem(look.url)
    if why:
        return {"ok": False, "why": why}
    fetch = deps.fetch or _default_fetch
    try:
        stamp = find(look, fetch)
    except ArchiveError as exc:
        return {"ok": False, "why": str(exc)}
    if not stamp:
        return {"ok": False, "why": "The web archive has no saved copy of that page."}
    archive_url = SNAPSHOT_URL.format(stamp=stamp, url=look.url)
    try:
        body, kind = fetch(archive_url, RP.MAX_BYTES)
        body = body[:RP.MAX_BYTES]
        text = RP.text_of(body, kind)
    except (ArchiveError, RP.ReadError) as exc:
        return {"ok": False, "why": str(exc)}
    except Exception as exc:
        return {"ok": False, "why": f"The saved copy did not load ({type(exc).__name__}). "
                                    f"Nothing was read."}
    captured = captured_words(stamp)
    shown, more, trailer = RP.window(text, look.offset)
    out = {"ok": True, "archived": True, "captured": captured, "url": look.url,
           "archive_url": f"https://web.archive.org/web/{stamp}/{look.url}",
           "title": RP._title_of(RP._decode(body, kind)), "text": shown,
           "offset": look.offset, "more": more, "total": len(text),
           "tell_the_owner": (f"Say this is an archived copy from the web archive, "
                              f"captured on {captured}. It is not the page as it is now.")}
    if trailer:
        out["trailer"] = trailer
    if not text.strip():
        out["why"] = "the saved copy has no readable words on it"
    return out
