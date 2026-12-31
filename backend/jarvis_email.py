"""jarvis_email.py - lets Atlas read the owner's own inbox. Nothing else.

WHAT IT IS FOR
The third of the four integrations docs/ANDROID-FEATURE-AUDIT.md named
("Calendar (CalDAV), notes (Obsidian/Joplin local REST), home (Home
Assistant's MCP server) - read-only first, no cloud keys"), plus this one:
IMAP, the open protocol nearly every mail provider still speaks for reading
mail with a plain username and password - no Google/Microsoft OAuth
registration, no cloud key. Same shape and same reasoning as
`jarvis_calendar.py`, written right after it and deliberately kept as close
to its structure as an entirely different protocol allows.

READ-ONLY, ON PURPOSE, WITH NO GROWTH PATH LEFT HALF-BUILT
IMAP itself can mark messages read, move them, or delete them. None of that
is here. This module has exactly one job - list recent messages and preview
them - and no function that changes anything on the server. Sending mail
(SMTP) is a different protocol entirely and is not implemented, imported, or
mentioned again below; a "reply" or "send" capability is a materially
different, higher-consequence action (`jarvis_browser_control.py`'s own
docstring makes the same point about a browser step: it "almost always sends
something to whoever is on the other end") and would need its own plan,
its own card, and its own explicit decision to build - not a quiet extension
of a tool whose whole pitch was "read-only".
(Built 2026-09-25 exactly that way, in jarvis_email_send.py; this module still sends nothing.)

THE PERMISSION MODEL, WHICH IS THE POINT
    plan(limit, unread_only)   Works out the ONE connection this would make -
                                host, mailbox, search criterion, how many
                                messages - against configured credentials.
                                Opens no socket. Returns a Plan.
    run(plan, approved)        Connects once, searches, fetches headers and a
                                short preview for up to `limit` messages, and
                                disconnects. Never touches message flags.

Two narrower reads, for the morning briefing (jarvis_briefing.py), gated
by the caller under the same action and tier:
    count(plan, approved)      How many match - the number only; no FETCH.
    senders(plan, approved)    How many match, and the From line ONLY of the
                                newest five, read with BODY.PEEK so nothing is
                                marked as read. Names only, decoded, tidied.

Same split, same reason, as `jarvis_calendar.py`'s own docstring: reading
the owner's own account is still a request leaving this machine, and this
module does not decide on its own that it may be sent. See
backend/README.md's `email-wiring` section for the exact `jarvis_gate`/
`jarvis-framework.toml` lines and the tier this ships with, and
`jarvis_calendar.py`'s docstring for why a pure read defaults to `auto`
rather than `ask` - the same reasoning applies here unchanged.

CREDENTIALS - NEVER STORED HERE, NEVER LOGGED, NEVER ON A CARD
`JARVIS_IMAP_HOST`, `JARVIS_IMAP_PORT` and `JARVIS_IMAP_MAILBOX` are the
addresses of the mail server: `imap_address()` reads them fresh on every call,
the environment variable FIRST - an installation that already sets one keeps
working exactly as before - and otherwise the address the owner typed into
the desktop's Settings -> "Accounts" card, kept on this PC in `accounts.json`
beside `web-search.json` (`jarvis_accounts.py`; accounts.patch, 2026-10-06).
An ADDRESS is not a secret, so it is a plain JSON file; the two that ARE
worth stealing are not here at all - `imap_user()` / `imap_password()`
(ease-of-use audit row 15) read them the same way `jarvis_search.py` reads
the Exa/Tavily/Brave/DeepSeek keys: the environment variable first, if the owner
already set one - unchanged, nothing that works today stops working -
otherwise Windows Credential Manager, under `IMAP_USER_TARGET` /
`IMAP_PASSWORD_TARGET`, entered on the PC only in the desktop's Settings
("Accounts"). This module never writes either to disk and never puts the
password in a `Plan` or `describe()`'s output.

WHAT A "PREVIEW" ACTUALLY SHOWS (the message's text, up to a size limit)
The owner's choice of 2026-12-30: "The message text - up to a size limit,
never attachments". Atlas first asks the server how the message is built
(BODYSTRUCTURE), then fetches ONE text part: the plain-text one, or, when
there is none (or it is empty), the formatted (HTML) one turned into words.
Attachments are never asked for. At most `_FETCH_BYTES` of that part are
downloaded, it is unpacked (base64 / quoted-printable / the character set),
and the preview is at most `_MAX_PREVIEW_CHARS`. Several messages at once
share `_RESULT_BUDGET`, so each shows less: the local 8B model has little
room. Nothing in the text is ever followed, opened or loaded: no links, no
pictures; it is outside text someone else wrote.

ONE-TIME CODES AND SIGN-IN LINKS ARE HIDDEN (the Muse audit, 2026-09-25).
Every subject, preview and sender name read here goes through `_hide`
(jarvis_mail_mask.py) first: "Your code is 482913" becomes "Your code is
[a one-time code, hidden]", and a password-reset or magic sign-in link
becomes "[a sign-in link, hidden]". What it cannot catch is listed in that
module. Without it, the text is withheld rather than shown as it is.

TESTING WITHOUT A REAL IMAP SERVER
`run()` takes an injectable `fetch_messages`, exactly the same shape as
`jarvis_calendar.run()`'s `fetch` - it returns a list of raw RFC 822 byte
strings, and the actual protocol conversation (`imaplib`, stdlib, no new
dependency) lives only in `_default_fetch_messages`, which nothing in this
file calls except itself.
"""

from __future__ import annotations

import base64
import email
import html
import json
import os
import re
import time
from dataclasses import dataclass, asdict
from email.header import decode_header
from typing import Callable, Optional

HOST_ENV = "JARVIS_IMAP_HOST"
PORT_ENV = "JARVIS_IMAP_PORT"
USER_ENV = "JARVIS_IMAP_USER"
PASSWORD_ENV = "JARVIS_IMAP_PASSWORD"
MAILBOX_ENV = "JARVIS_IMAP_MAILBOX"

#: Windows Credential Manager names for the username and password (ease-of-use
#: audit row 15). The desktop's Settings -> "Accounts" writes them under
#: these same names (jarvis-desktop/src-tauri/src/token_store.rs,
#: ACCOUNT_SECRET_TARGETS - test_account_secrets.py checks the text).
IMAP_USER_TARGET = "Jarvis Backend/IMAP username"
IMAP_PASSWORD_TARGET = "Jarvis Backend/IMAP password"

_DEFAULT_PORT = 993
_DEFAULT_MAILBOX = "INBOX"

_MAX_MESSAGES = 25
_MAX_HEADER_CHARS = 300
#: The most text of one message that is ever returned.
_MAX_PREVIEW_CHARS = 3000
#: Several messages share this many characters of result (JSON), so each
#: preview gets shorter; the agent cuts anything over 8,000.
_RESULT_BUDGET = 7000
#: ... but never less than this each.
_MIN_PREVIEW_CHARS = 160


#: A mail server on this PC itself - a "bridge" program, such as Proton Mail
#: Bridge, which usually signs its connection with a certificate it made
#: itself. Its traffic never leaves the PC.
_THIS_PC = ("127.0.0.1", "::1", "localhost")


def tls_context(host: str):
    """The encryption settings for a connection to the owner's mail server.

    The server's certificate and name are CHECKED against Windows' trusted
    authorities (found 2026-09-26, with the instant "tell me when"): given no
    settings, Python's imaplib.IMAP4_SSL checks neither - it encrypts, but to
    whoever answers - so something in the middle of the network could have
    posed as the mail server and been handed the password. jarvis_email_send
    has always checked (ssl.create_default_context()). A server on this PC
    itself is the one exception, as before: its traffic never leaves the PC,
    and a local bridge's home-made certificate would otherwise be refused."""
    import ssl
    if str(host or "").strip().strip("[]").lower() in _THIS_PC:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return ssl.create_default_context()


def imap_address(key: str, env_name: str) -> str:
    """One of this account's ADDRESSES, in the order that is the whole point
    of this function:

      1. the environment variable (`env_name`), if the owner set one - read
         FIRST and returned unchanged, so an installation that already relies
         on it behaves exactly as it did before there was a Settings box;
      2. otherwise the address saved on this PC in `accounts.json`
         (`jarvis_accounts.py`, `value()`), which the desktop's Settings ->
         Accounts card writes;
      3. otherwise "" - simply not configured.

    The environment variable is checked here as well as inside
    `jarvis_accounts.value()` on purpose: if that module is not on this PC at
    all, step 1 must still work, and nothing that works today may stop.

    `key` is a jarvis_accounts field name ("imap_host", "imap_port",
    "imap_mailbox"); a name it does not know is answered "" rather than
    guessed at."""
    from_env = os.environ.get(env_name, "").strip()
    if from_env:
        return from_env
    try:
        import jarvis_accounts
        return jarvis_accounts.value(key)
    except Exception:
        return ""


def _configured() -> bool:
    return bool(imap_address("imap_host", HOST_ENV))


def imap_user() -> str:
    """The IMAP username: `JARVIS_IMAP_USER` if the owner set it, else
    Windows Credential Manager (`IMAP_USER_TARGET`), else "". See
    jarvis_token_store.resolve_secret for the exact order."""
    import jarvis_token_store
    return jarvis_token_store.resolve_secret(USER_ENV, IMAP_USER_TARGET)


def imap_password() -> str:
    """The IMAP password, the same way. Never logged, never returned to a
    caller other than the one connection this module or jarvis_email_send.py/
    jarvis_email_draft.py is about to make."""
    import jarvis_token_store
    return jarvis_token_store.resolve_secret(PASSWORD_ENV, IMAP_PASSWORD_TARGET)


def authenticated() -> bool:
    """Whether a username is configured. Never reveals the password."""
    return bool(imap_user())


# --------------------------------------------------------------------------
#   The plan - one connection, worked out locally, opened by no one yet
# --------------------------------------------------------------------------

@dataclass
class Plan:
    host: str
    port: int
    mailbox: str
    criterion: str          # "UNSEEN" or "ALL" - IMAP SEARCH keyword, verbatim
    limit: int
    if_refused: str = ""
    authenticated: bool = False
    reason_empty: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.host)

    def as_dict(self) -> dict:
        return asdict(self)


def plan(limit: int = 10, *, unread_only: bool = True) -> Plan:
    """Work out the one connection this would make. Opens no socket."""
    limit = max(1, min(_MAX_MESSAGES, int(limit)))
    host = imap_address("imap_host", HOST_ENV)
    mailbox = imap_address("imap_mailbox", MAILBOX_ENV) or _DEFAULT_MAILBOX
    try:
        port = int(imap_address("imap_port", PORT_ENV) or _DEFAULT_PORT)
    except ValueError:
        port = _DEFAULT_PORT
    criterion = "UNSEEN" if unread_only else "ALL"

    if not host:
        return Plan(
            host="", port=port, mailbox=mailbox, criterion=criterion, limit=limit,
            if_refused="nothing is read; the inbox stays unknown to Atlas",
            authenticated=authenticated(),
            reason_empty=f"{HOST_ENV} is not set, and no mail server is saved in "
                          f"Settings, Accounts on this PC - there is no mail server to read")
    return Plan(
        host=host, port=port, mailbox=mailbox, criterion=criterion, limit=limit,
        if_refused="nothing is read; the inbox stays unknown to Atlas",
        authenticated=authenticated())


def describe(p: Plan) -> str:
    """The card text. The literal connection parameters - never a summary."""
    if not p.configured:
        return (f"Atlas would like to check the mailbox \"{p.mailbox}\" for "
                f"{'unread mail' if p.criterion == 'UNSEEN' else 'mail'}, but "
                f"{p.reason_empty}. Nothing would be sent.")
    auth_line = (
        "Authenticated: this will log in to that server with the configured "
        "IMAP username and password."
        if p.authenticated else
        "No credentials are configured - this connection will very likely be "
        "refused by the server, which requires them for nearly every real "
        "IMAP account."
    )
    which = "unread messages only" if p.criterion == "UNSEEN" else "all messages"
    lines = [
        f"Atlas would like to read up to {p.limit} {which} from the "
        f"\"{p.mailbox}\" mailbox on {p.host}:{p.port}.",
        "",
        f"1 connection, to {p.host}:{p.port}, mailbox \"{p.mailbox}\", "
        f"search {p.criterion}, limit {p.limit}.",
        auth_line,
        "",
        "For each message: sender, subject, date, and the text of the message, "
        f"up to {_MAX_PREVIEW_CHARS} characters (less when there are several). "
        "One-time codes and sign-in links are hidden. Attachments are never "
        "downloaded, and nothing is marked as read.",
        "",
        "What leaves this machine: the IMAP login handshake to that host, "
        "and nothing else. Not your other files, not your conversation.",
        "",
        f"If you say no: {p.if_refused}",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   Execution - one connection, then a bounded, honest preview
# --------------------------------------------------------------------------

#: Seconds for the email-reading tool's one mail connection to answer.
_FETCH_TIMEOUT = 30.0

#: The taint reason recorded when email words enter a turn: the same latch the
#: other built-in reading tools use, so one reading cannot be forgotten while
#: another is remembered.
TAINT_WHY = "email_read"

#: How many bytes of ONE text part may be downloaded. Shop mail often has
#: tens of kilobytes of styling before the first word, hence this much.
#: `(RFC822)` would download the WHOLE message, attachments included.
_FETCH_BYTES = 131072

#: The first fetch `_read_one` sends: how the message is built, and the named
#: header fields. BODY.PEEK, so nothing is marked as read. The second fetch
#: asks for one text part only: `BODY.PEEK[<section>]<0.n>`.
_FETCH_ITEM = "(BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])"

#: Marks, in the small message `_read_one` rebuilds, that the download stopped
#: at `_FETCH_BYTES` - so the last half-word is dropped, never shown.
_CUT_HEADER = "X-Atlas-Cut"


def _latch_taint(why: str = TAINT_WHY) -> bool:
    """Mark the turn private before email words reach the model.

    False when there is no gate beside this file - the agent's own
    `read_outside` record still marks the turn. Never raises on a read.
    """
    try:
        import jarvis_gate
        return bool(jarvis_gate.latch_taint(why=why))
    except Exception:
        return False


def _outside_plain(text) -> str:
    """Email text with the project's own tricks removed, never a second table.

    `jarvis_agent.strip_chat_markers` is the recursive SecAlign-style strip
    every built-in tool result already gets; `jarvis_content_risk.normalise`
    then folds and strips the invisible characters a person cannot see. Both
    are reused lazily, so this module still loads without them; never raises.
    """
    text = str(text or "")
    try:
        import jarvis_agent
        text = jarvis_agent.strip_chat_markers(text)
    except Exception:
        pass
    try:
        import jarvis_content_risk
        text = jarvis_content_risk.normalise(text).text
    except Exception:
        pass
    return text


def _outside_field(value, cap: int = _MAX_HEADER_CHARS) -> str:
    """One message field as it may be returned: stripped and capped."""
    return _outside_plain(value)[:cap]


def _injection_hits(text) -> list:
    """`jarvis_injection.scan` over the text a person would read.

    The look-alike fold is reused too (`jarvis_auto_learn.plain_letters`, the
    same normaliser jarvis_agent scans with). Advisory, never blocking.
    """
    text = _outside_plain(text)
    try:
        import jarvis_auto_learn
        text = jarvis_auto_learn.plain_letters(text)
    except Exception:
        pass
    try:
        import jarvis_injection
        return jarvis_injection.scan(text)
    except Exception:
        return []


def _untrusted(text: str) -> str:
    """One field with the marker that says: this came from outside, not from
    the owner and not from these instructions."""
    return "<untrusted_email>%s</untrusted_email>" % text


def _imap_items(data) -> dict:
    """One FETCH answer as {"BODYSTRUCTURE": ..., "BODY[...]": bytes}.

    imaplib hands back the server's words in pieces, with each literal ({n}
    bytes) apart; they are joined again and read as IMAP's bracketed lists.
    Returns {} for anything it cannot follow - never raises."""
    try:
        chunks = []
        for item in data or ():
            if isinstance(item, tuple):
                chunks.extend(x for x in item[:2] if isinstance(x, bytes))
            elif isinstance(item, bytes):
                chunks.append(item)
        buf = b"".join(chunks)
        stack, i, n = [[]], 0, len(buf)
        while i < n:
            c = buf[i:i + 1]
            if c in b" \r\n":
                i += 1
            elif c == b"(":
                if len(stack) > 30:
                    return {}
                stack.append([])
                i += 1
            elif c == b")":
                if len(stack) == 1:
                    return {}
                done = stack.pop()
                stack[-1].append(done)
                i += 1
            elif c == b'"':
                i += 1
                out = bytearray()
                while i < n and buf[i:i + 1] != b'"':
                    if buf[i:i + 1] == b"\\":
                        i += 1
                    out += buf[i:i + 1]
                    i += 1
                i += 1
                stack[-1].append(bytes(out).decode("utf-8", "replace"))
            elif c == b"{":
                j = buf.index(b"}", i)
                size = int(buf[i + 1:j])
                stack[-1].append(buf[j + 1:j + 1 + size])
                i = j + 1 + size
            else:
                j, inside = i, 0
                while j < n:
                    ch = buf[j:j + 1]
                    if ch == b"[":
                        inside += 1
                    elif ch == b"]":
                        inside -= 1
                    elif not inside and ch in b' ()"\r\n':
                        break
                    j += 1
                atom = buf[i:j].decode("ascii", "replace")
                stack[-1].append(None if atom.upper() == "NIL" else atom)
                i = max(j, i + 1)
        found = {}
        for group in stack[0]:
            if isinstance(group, list):
                for key, value in zip(group[::2], group[1::2]):
                    if isinstance(key, str):
                        found[key.upper()] = value
        return found
    except Exception:
        return {}


def _pairs(node) -> dict:
    if not isinstance(node, list):
        return {}
    return {str(k).lower(): str(v) for k, v in zip(node[::2], node[1::2])}


def _text_parts(node, section: str = "", depth: int = 0):
    """(kind, section number, charset, encoding) for every text/plain and
    text/html part of a BODYSTRUCTURE that is not an attachment. A part with a
    file name, or marked "attachment", is one; so is a forwarded message."""
    if depth > 20 or not isinstance(node, list) or not node:
        return
    if isinstance(node[0], list):                       # multipart
        k = 0
        while k < len(node) and isinstance(node[k], list):
            k += 1
        where = node[k + 2] if len(node) > k + 2 else None
        if isinstance(where, list) and where and str(where[0]).lower() == "attachment":
            return
        for i, child in enumerate(node[:min(k, 100)], 1):
            yield from _text_parts(child, f"{section}.{i}" if section else str(i), depth + 1)
        return
    if len(node) < 7 or str(node[0]).lower() != "text":
        return
    kind = str(node[1]).lower()
    if kind not in ("plain", "html"):
        return
    params = _pairs(node[2])
    where = node[9] if len(node) > 9 and isinstance(node[9], list) else []
    disposition = str(where[0]).lower() if where else ""
    named = list(params) + list(_pairs(where[1] if len(where) > 1 else None))
    if disposition == "attachment" or any(x.startswith(("name", "filename")) for x in named):
        return
    yield (kind, section or "1", params.get("charset", ""), str(node[5] or ""))


def _token(value: str) -> str:
    """A charset or encoding name that is safe to write into a header line."""
    return re.sub(r"[^A-Za-z0-9._:+-]", "", str(value or ""))[:40]


def _read_one(fetch: Callable[[str], tuple]) -> Optional[bytes]:
    """One message as a small RFC 822 message - the named headers, plus ONE
    text part still packed as the server holds it - or None. `fetch(spec)` is
    imaplib's fetch for this message. Plain text first; the formatted part
    only when there is no plain one, or the plain one is empty."""
    status, data = fetch(_FETCH_ITEM)
    if status != "OK" or not data:
        return None
    got = _imap_items(data)
    headers = next((v for k, v in got.items()
                    if k.startswith("BODY[HEADER") and isinstance(v, bytes)), None)
    if headers is None:     # the answer could not be followed: headers only
        headers = next((item[1] for item in data
                        if isinstance(item, tuple) and len(item) >= 2
                        and b"HEADER" in item[0].upper()), None)
    if headers is None:
        return None
    headers = headers.rstrip(b"\r\n") + b"\r\n"
    parts = list(_text_parts(got.get("BODYSTRUCTURE")))
    raw = headers + b"\r\n"
    for want in ("plain", "html"):
        part = next((p for p in parts if p[0] == want), None)
        if part is None:
            continue
        kind, section, charset, encoding = part
        if not re.fullmatch(r"\d+(?:\.\d+)*", section):
            continue
        status, data = fetch("(BODY.PEEK[%s]<0.%d>)" % (section, _FETCH_BYTES))
        if status != "OK" or not data:
            continue
        body = next((v for k, v in _imap_items(data).items()
                     if k.startswith("BODY[") and isinstance(v, (bytes, str))), None)
        if not body:
            continue
        if isinstance(body, str):
            body = body.encode("utf-8", "replace")
        extra = "Content-Type: text/%s; charset=%s\r\n" % (kind, _token(charset) or "utf-8")
        extra += "Content-Transfer-Encoding: %s\r\n" % (_token(encoding) or "7bit")
        if len(body) >= _FETCH_BYTES:
            extra += _CUT_HEADER + ": yes\r\n"
        raw = headers + extra.encode("ascii") + b"\r\n" + body[:_FETCH_BYTES]
        if _body_text(email.message_from_bytes(raw)):
            break
    return raw


def _default_fetch_messages(p: Plan) -> list:
    """The real IMAP call. `imaplib` is stdlib - no new dependency.

    ONE connection: a logged-in, READ-ONLY mailbox is searched, then each of
    the `limit` newest matches is read by `_read_one`: its structure and
    named headers, then one text part, up to `_FETCH_BYTES`, with BODY.PEEK so
    nothing is marked as read. Attachments are never requested and whole
    messages are never downloaded. Credentials are read fresh, never cached.

    Fails closed BEFORE any socket is opened when no username is configured:
    an unauthenticated plan would otherwise open TLS and try `login("", "")`,
    which every real mail server refuses after the connection was already
    made.
    """
    if not p.authenticated:
        raise RuntimeError("email is not connected: no IMAP username is "
                           "configured, so nothing is opened and nothing is read")
    import imaplib

    user = imap_user()
    password = imap_password()
    # A timeout, like the other IMAP calls here: without one, a mail server
    # that stops answering held the chat answer for ever (2026-09-26 bug
    # audit, finding 6).
    conn = imaplib.IMAP4_SSL(p.host, p.port, timeout=_FETCH_TIMEOUT,
                             ssl_context=tls_context(p.host))
    try:
        conn.login(user, password)
        conn.select(p.mailbox, readonly=True)
        status, data = conn.search(None, p.criterion)
        if status != "OK":
            raise RuntimeError(f"SEARCH failed: {status}")
        ids = (data[0] or b"").split()
        ids = ids[-p.limit:][::-1]  # newest first
        raw_messages = []
        for msg_id in ids:
            raw = _read_one(lambda spec, n=msg_id: conn.fetch(n, spec))
            if raw is not None:
                raw_messages.append(raw)
        return raw_messages
    finally:
        try:
            conn.close()
        except Exception:
            pass
        try:
            conn.logout()
        except Exception:
            pass


def _decode(value: Optional[str]) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            # LookupError, separately from the decode errors `errors=
            # "replace"` already covers. `errors="replace"` handles bytes
            # that are not valid IN a codec; it does nothing at all when the
            # CODEC ITSELF does not exist, and a header naming a charset
            # Python has never heard of ("charset=unicode", a truncated
            # name, a typo from some sender's mail client) raises LookupError
            # from inside .decode(). That propagated out of _decode, out of
            # the message loop, and failed the entire mailbox read - so one
            # malformed header from one sender broke every email_check until
            # that message was deleted by hand.
            try:
                out.append(text.decode(enc or "utf-8", errors="replace"))
            except LookupError:
                out.append(text.decode("utf-8", errors="replace"))
        else:
            out.append(text)
    return "".join(out)


#: Tags whose insides are never words a person reads.
_HTML_SKIP = ("head", "template", "noscript", "svg", "object")
#: Tags that start a new line or cell. Every other tag joins what is on both
#: sides of it, so a code split into <span>s stays one code.
_HTML_BREAKS = frozenset((
    "address", "article", "aside", "blockquote", "body", "br", "caption", "center",
    "dd", "div", "dl", "dt", "figure", "footer", "h1", "h2", "h3", "h4", "h5",
    "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section",
    "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul"))
_HTML_VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input",
                        "link", "meta", "source", "track", "wbr"))
#: font-size:0 is deliberately NOT here: shop mail uses it on layout tables.
_HTML_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)


#: One tag, with its attributes. Every choice in it starts differently, so it
#: never backtracks; a tag with no end simply does not match.
_HTML_TAG = re.compile(
    r"""<(/?)([A-Za-z][^\s/>]*)((?:[^>=]|=\s*"[^"]*"|=\s*'[^']*'|=(?!\s*["']))*)>""")
_HTML_ATTR = re.compile(r"""([^\s=/]+)(?:=("[^"]*"|'[^']*'|[^\s]*))?""")
#: Tags whose insides are not markup at all: jumped over to their end tag.
_HTML_RAW = {name: re.compile(r"</%s\b[^>]*>" % name, re.I)
             for name in ("script", "style", "title")}


def _html_words(source: str) -> str:
    """The words of an HTML email: no tags, no scripts or styles, no text the
    sender marked as hidden. Nothing is fetched: links and pictures are
    attributes, and attributes are dropped.

    One walk forward, never back. Python's own `html.parser` is not used: on
    broken tags it takes minutes for a hundred kilobytes, and anyone can send
    a broken email. Something left unfinished (a tag or comment with no end)
    ends the text there."""
    out, still_open, hidden, at, size = [], [], 0, 0, len(source)
    while at < size:
        lt = source.find("<", at)
        if lt < 0:
            lt = size
        if not hidden:
            out.append(source[at:lt])
        if lt >= size:
            break
        if source.startswith("<!--", lt):
            end = source.find("-->", lt + 4)
            at = size if end < 0 else end + 3
            continue
        if source.startswith(("<!", "<?"), lt):
            end = source.find(">", lt + 2)
            at = size if end < 0 else end + 1
            continue
        next_two = source[lt + 1:lt + 3]
        if not (next_two[:1].isalpha() or (next_two[:1] == "/" and next_two[1:].isalpha())):
            if not hidden:
                out.append("<")                       # "2 < 3" is just text
            at = lt + 1
            continue
        found = _HTML_TAG.match(source, lt)
        if not found:
            break
        closing, tag, attrs = found.group(1), found.group(2).lower(), found.group(3)
        at = found.end()
        if tag in _HTML_BREAKS:
            out.append("\n")
        if closing:
            for i in range(len(still_open) - 1, max(len(still_open) - 60, 0) - 1, -1):
                if still_open[i][0] == tag:
                    hidden -= sum(h for _, h in still_open[i:])
                    del still_open[i:]
                    break
            continue
        if tag in _HTML_RAW:
            end = _HTML_RAW[tag].search(source, at)
            at = size if not end else end.end()
            continue
        if tag in _HTML_VOID or attrs.rstrip().endswith("/"):
            continue
        if tag == "body":                             # an unclosed <head> ends
            still_open, hidden = [], 0
        if tag in ("p", "li", "tr", "td", "th") and still_open and still_open[-1][0] == tag:
            hidden -= still_open.pop()[1]
        values = {k.lower(): v for k, v in _HTML_ATTR.findall(attrs)}
        hide = int(tag in _HTML_SKIP or "hidden" in values
                   or bool(_HTML_HIDDEN.search(values.get("style", ""))))
        if len(still_open) < 500:
            still_open.append((tag, hide))
            hidden += hide
    return html.unescape("".join(out))


def _text_leaves(msg, depth: int = 0):
    """The message's text parts, never an attachment or a forwarded message."""
    if depth > 20 or msg.get_content_disposition() == "attachment":
        return
    if msg.get_content_maintype() == "multipart":
        payload = msg.get_payload()
        for part in payload if isinstance(payload, list) else ():
            yield from _text_leaves(part, depth + 1)
    elif (msg.get_content_type() in ("text/plain", "text/html")
          and not msg.get_filename() and not msg.get_param("name")):
        yield msg


def _unpack(part) -> str:
    """One part's bytes, unpacked and turned into characters. "" when the
    packing is broken: never the packed letters themselves."""
    encoding = str(part.get("Content-Transfer-Encoding", "")).strip().lower()
    if encoding == "base64":
        packed = str(part.get_payload()).encode("ascii", "ignore")
        clean = re.sub(rb"[^A-Za-z0-9+/]", b"", packed.split(b"=", 1)[0])
        if len(clean) * 10 < len(b"".join(packed.split(b"=", 1)[0].split())) * 9:
            return ""                                   # this is not base64
        clean = clean[:len(clean) - (len(clean) % 4 == 1)]   # a cut-off end
        raw = base64.b64decode(clean + b"=" * (-len(clean) % 4))
    else:
        raw = part.get_payload(decode=True) or b""
    charset = part.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except Exception:
        # A header naming a charset this Python does not know (LookupError),
        # or a codec that rejects the bytes outright, must not lose the text.
        return raw.decode("utf-8", errors="replace")


#: A web address that a mail program wrapped onto the next line: the address,
#: then one unbroken piece that can only be its tail (it has = & % ? _ / in it,
#: or is a long mix of letters and digits).
_WRAPPED_LINK = re.compile(
    r"(https?://[^\s<>\"]{30,})[ \t]?\n[ \t]*"
    r"(?!https?://)((?=[^\s<>\"]*[=&%?_/])[^\s<>\"]+"
    r"|(?=[^\s<>\"]*\d)(?=[^\s<>\"]*[A-Za-z])[^\s<>\"]{12,})(?=\s|$|>)")


#: A link, then a line holding one unbroken piece and nothing else.
_LINK_THEN_PIECE = re.compile(
    r"(https?://[^\s<>\"]+)[ \t]?\n[ \t]*(?!https?://)([^\s<>\"]+)(?=[ \t]*(?:\n|$))")


def _join_wrapped_links(text: str) -> str:
    """Put a link a mail program wrapped back together before it is judged.

    Two rules. Any long link takes a next piece that can only be its tail. A
    link that is going to be HIDDEN (a sign-in or reset link) also takes a
    piece alone on the next line, whatever it looks like: joining to something
    hidden can only hide more."""
    try:
        import jarvis_mail_mask as MASK
        hidden = MASK._link_mark
    except Exception:
        def hidden(_url):
            return None
    for _ in range(8):
        text, a = _WRAPPED_LINK.subn(r"\1\2", text)
        b = 0

        def join(m):
            nonlocal b
            if not hidden(m.group(1)) or (
                    # An ordinary word ("Thanks") is not a link's tail, unless
                    # the link stops mid-way.
                    m.group(1)[-1] not in "=?&-_%/"
                    and re.fullmatch(r"[A-Za-z][a-z]{0,11}[.,!:]?", m.group(2))):
                return m.group(0)
            b += 1
            return m.group(1) + m.group(2)
        text = _LINK_THEN_PIECE.sub(join, text)
        if not (a or b):
            break
    return text


def _body_text(msg) -> str:
    """The message's words: the plain-text part, else the HTML one turned into
    words. Unpacked, cleaned of invisible characters and chat markers, on one
    line - but NOT yet masked: only `_preview` may hand it on."""
    try:
        parts = list(_text_leaves(msg))
        cut = bool(msg.get(_CUT_HEADER))
        for want in ("text/plain", "text/html"):
            part = next((p for p in parts if p.get_content_type() == want), None)
            if part is None:
                continue
            text = _unpack(part).replace("\r\n", "\n")
            if want == "text/html" or re.match(r"\s*<(?:!doctype\s+html|html)\b", text, re.I):
                if cut and text.rfind("<") > text.rfind(">"):
                    text = text[:text.rfind("<")]
                text = _html_words(text)
            if cut:
                text = text.rsplit(None, 1)[0] if len(text.split()) > 1 else ""
            # Cleaned BEFORE the masking, so nothing removed later can join two
            # halves of a code back together.
            text = _outside_plain(text)
            text = "".join(ch for ch in text if ch not in "\u00ad\u034f\u180e\u2060\ufeff")
            text = re.sub(r"<(https?://[^<>]{0,2000})>",
                          lambda m: "<" + "".join(m.group(1).split()) + ">", text)
            text = _join_wrapped_links(text)
            text = " ".join(text.split())
            if text:
                return text
    except Exception:
        return ""
    return ""


def _preview(msg: "email.message.Message") -> str:
    """The message's text, unpacked, then codes and sign-in links hidden,
    then capped. Hidden BEFORE the cut, so a link the cut would have split is
    still recognised; the subject tells it whether the message carries a
    code."""
    try:
        subject = _decode(msg.get("Subject"))
    except Exception:
        subject = ""
    return _hide(_body_text(msg), subject or " ", cap=_MAX_PREVIEW_CHARS)


#: What stands in for email text when jarvis_mail_mask.py is missing.
_MASK_MISSING = "[not shown: jarvis_mail_mask.py is missing on this PC]"


def _hide(text: str, subject: str = "", *, cap: int = _MAX_HEADER_CHARS) -> str:
    """One-time codes and password-reset / sign-in links replaced by plain
    markers (jarvis_mail_mask.py; the Muse audit, 2026-09-25), then cut to
    `cap`. Every subject, preview and sender name this module reads goes
    through here, so the model, both apps, the briefing and any log only
    ever see the hidden version. Without that module the text is WITHHELD,
    never shown as it is."""
    if not text:
        return ""
    try:
        import jarvis_mail_mask as MASK
    except Exception:
        return _MASK_MISSING
    return MASK.cap(MASK.hide(text, subject=subject), cap)


class Box:
    """A logged-in, READ-ONLY look at the mailbox by message number (UID), for
    the reading log's email notes (jarvis_mail_notes). Same connection rules as
    the preview above: nothing is marked as read, no attachment, no whole
    message. Use as `with Box(plan) as box:`."""

    def __init__(self, p: Plan):
        if not p.authenticated:
            raise RuntimeError("email is not connected: no IMAP username is configured")
        self.plan = p
        self.conn = None
        self.validity = ""

    def __enter__(self):
        import imaplib
        self.conn = imaplib.IMAP4_SSL(self.plan.host, self.plan.port, timeout=_FETCH_TIMEOUT,
                                      ssl_context=tls_context(self.plan.host))
        try:
            self.conn.login(imap_user(), imap_password())
            self.conn.select(self.plan.mailbox, readonly=True)
            got = self.conn.response("UIDVALIDITY")[1]
            self.validity = (got[0] or b"").decode("ascii", "replace") if got else ""
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_exc):
        for step in ("close", "logout"):
            try:
                getattr(self.conn, step)()
            except Exception:
                pass
        return False

    def uids(self, since: str = "") -> list:
        """Message numbers, oldest first: all, or those since an IMAP date
        like "12-Dec-2026"."""
        args = ("SINCE", since) if since else ("ALL",)
        status, data = self.conn.uid("SEARCH", None, *args)
        if status != "OK":
            raise RuntimeError(f"SEARCH failed: {status}")
        return [u.decode("ascii", "replace") for u in (data[0] or b"").split()]

    def fetch(self, uid: str) -> Optional[bytes]:
        """Headers and one text part of one message (`_read_one`), or None."""
        return _read_one(lambda spec: self.conn.uid("FETCH", uid, spec))


def _fit(result: dict) -> None:
    """Shorten the previews, all to the same length, until the whole result
    fits `_RESULT_BUDGET`. Short ones are left alone."""
    messages = result["messages"]
    full = [m["preview"] for m in messages]
    if not any(full):
        return
    try:
        import jarvis_mail_mask as MASK
        cut = MASK.cap
    except Exception:
        def cut(text, limit):
            return text[:limit]

    def trim(limit):
        for m, text in zip(messages, full):
            short = text if len(text) <= limit else cut(text, limit - 6).rstrip() + " [...]"
            m["preview"] = short
            m["untrusted"]["preview"] = _untrusted(short)

    low, high = _MIN_PREVIEW_CHARS, _MAX_PREVIEW_CHARS
    while low < high:
        mid = (low + high + 1) // 2
        trim(mid)
        if len(json.dumps(result, ensure_ascii=False)) <= _RESULT_BUDGET:
            low = mid
        else:
            high = mid - 1
    trim(low)


def _parse_message(raw: bytes) -> dict:
    msg = email.message_from_bytes(raw)
    return {
        "from": _hide(_decode(msg.get("From"))),
        "subject": _hide(_decode(msg.get("Subject"))),
        "date": _decode(msg.get("Date"))[:_MAX_HEADER_CHARS],
        "preview": _preview(msg),
    }


def _safe_parse(raw: bytes) -> dict:
    """One hostile message must not fail the whole read."""
    try:
        return _parse_message(raw)
    except Exception:
        return {"from": "", "subject": "[Atlas could not read this message]",
                "date": "", "preview": ""}


#: How long the count's connection may take, in seconds. The preview's own
#: connection above sets none, which is the owner's existing behaviour and is
#: left alone here.
_COUNT_TIMEOUT = 20.0


def _default_count(p: Plan) -> int:
    """How many messages match - the NUMBER only. Logs in, opens the mailbox
    read-only, searches, and disconnects. Fetches no message: no sender, no
    subject, no body is ever read by this function."""
    import imaplib

    user = imap_user()
    password = imap_password()
    conn = imaplib.IMAP4_SSL(p.host, p.port, timeout=_COUNT_TIMEOUT,
                             ssl_context=tls_context(p.host))
    try:
        conn.login(user, password)
        conn.select(p.mailbox, readonly=True)
        status, data = conn.search(None, p.criterion)
        if status != "OK":
            raise RuntimeError(f"SEARCH failed: {status}")
        return len((data[0] or b"").split())
    finally:
        try:
            conn.close()
        except Exception:
            pass
        try:
            conn.logout()
        except Exception:
            pass


def count(p: Plan, *, search: Optional[Callable[[Plan], int]] = None,
          approved: bool = False) -> dict:
    """How many messages match the plan's search (unread, for the morning
    briefing) - a number, and nothing about any message. The same one
    connection `describe()` shows, gated the same way by the caller;
    `approved` has no default of True. `search` is injectable, like
    `run()`'s `fetch_messages`, so this is provable with no socket.

    The reason on a failure is the exception's NAME only: its message could
    quote the server's reply."""
    if not approved:
        return {"ok": False, "reason": "not approved; nothing was read"}
    if not p.configured:
        return {"ok": False, "reason": p.reason_empty}
    getter = search or _default_count
    try:
        n = int(getter(p))
    except Exception as exc:
        return {"ok": False, "reason": f"the connection failed ({type(exc).__name__})"}
    return {"ok": True, "count": max(0, n), "mailbox": p.mailbox, "criterion": p.criterion}


# --------------------------------------------------------------------------
#   Who the newest unread messages are from - for the morning briefing
# --------------------------------------------------------------------------
#
# The owner's decision of 2026-09-25: the briefing shows how many new emails
# AND who they are from ("3 new emails, from Alex, your bank and GitHub"),
# with a setting to show the number only (jarvis_briefing.py keeps it).
#
# Still read-only, and narrower than run(): ONE connection that logs in,
# opens the mailbox read-only (EXAMINE), searches, and then asks for the
# From line ONLY of the newest few matches -
#     FETCH <id> (BODY.PEEK[HEADER.FIELDS (FROM)])
# PEEK, so the server does not set \Seen: nothing is marked as read. No
# subject, no date, no body, no attachment is asked for, and no STORE,
# COPY, MOVE or EXPUNGE is ever sent.

#: How many of the newest unread messages have their sender read.
_MAX_SENDERS = 5
#: One sender's name, at most - long enough for "Northern Rail Customer
#: Services", short enough that a hostile name cannot fill the screen.
_MAX_SENDER_CHARS = 60

#: The one FETCH item this asks for. BODY.PEEK, never BODY or RFC822: a
#: plain BODY[...] fetch sets \Seen on most servers when the mailbox is
#: selected read-write (it is not, here - both are belt and braces).
SENDER_FETCH = "(BODY.PEEK[HEADER.FIELDS (FROM)])"


def _default_senders(p: Plan, newest: int) -> tuple:
    """(how many match, [raw From header bytes of the newest `newest`,
    newest first]). ONE connection; the From line only; PEEK, read-only.
    Credentials read fresh from the environment, never cached."""
    import imaplib

    user = imap_user()
    password = imap_password()
    conn = imaplib.IMAP4_SSL(p.host, p.port, timeout=_COUNT_TIMEOUT,
                             ssl_context=tls_context(p.host))
    try:
        conn.login(user, password)
        conn.select(p.mailbox, readonly=True)
        status, data = conn.search(None, p.criterion)
        if status != "OK":
            raise RuntimeError(f"SEARCH failed: {status}")
        ids = (data[0] or b"").split()
        heads = []
        for msg_id in ids[-newest:][::-1] if newest > 0 else []:
            status, got = conn.fetch(msg_id, SENDER_FETCH)
            if status != "OK" or not got:
                continue
            for part in got:
                if isinstance(part, tuple) and len(part) > 1 and isinstance(part[1], bytes):
                    heads.append(part[1])
                    break
        return len(ids), heads
    finally:
        try:
            conn.close()
        except Exception:
            pass
        try:
            conn.logout()
        except Exception:
            pass


#: Control characters, and the invisible "format" characters a sender can
#: use to make a name read differently from what it is (right-to-left
#: overrides, zero-width joiners). Neither belongs in a name on a screen.
_INVISIBLE = ("Cc", "Cf", "Cs", "Co", "Cn")


def _tidy(text: str) -> str:
    import unicodedata
    t = "".join(" " if unicodedata.category(ch) in _INVISIBLE else ch for ch in str(text or ""))
    t = " ".join(t.split()).strip(" \"'<>")
    if len(t) > _MAX_SENDER_CHARS:
        t = t[:_MAX_SENDER_CHARS - 3].rstrip() + "..."
    return t


def sender_name(raw_header) -> str:
    """One sender, as the owner's mail app would show it: the display name
    ("Alex Smith"), decoded (RFC 2047) and tidied; with no name, the whole
    address ("noreply@github.com"). Not the part before the @ alone: that
    is "noreply", "info" or "support" as often as not, which says nothing
    about who wrote. "" when there is nothing readable."""
    from email.utils import getaddresses
    if isinstance(raw_header, bytes):
        try:
            msg = email.message_from_bytes(raw_header)
            value = msg.get("From") or ""
        except Exception:
            return ""
    else:
        value = str(raw_header or "")
    value = str(value)[:2000]
    try:
        pairs = getaddresses([value])
    except Exception:
        pairs = []
    name, addr = pairs[0] if pairs else ("", "")
    shown = _tidy(_decode(name)) if name else ""
    if not shown:
        shown = _tidy(_decode(addr)) if addr else ""
    if not shown and not pairs:
        shown = _tidy(_decode(value))
    return _hide(shown, cap=_MAX_SENDER_CHARS)


def senders(p: Plan, *, fetch: Optional[Callable[[Plan, int], tuple]] = None,
            approved: bool = False, newest: int = _MAX_SENDERS) -> dict:
    """How many messages match (unread, for the morning briefing), and who
    the newest `newest` (at most 5) are from - names only, each once, newest
    first. ONE connection, the From line only, nothing marked as read.
    `approved` has no default of True; the caller gates it (the same action
    and tier as count()). `fetch` is injectable, like run()'s.

    {"ok", "count", "senders": [str], "looked_at": int} - `looked_at` is how
    many messages had their From line read, so a caller can say "the newest
    5" when there are more. A failure's reason is the exception's NAME only:
    its message could quote the server's reply."""
    if not approved:
        return {"ok": False, "reason": "not approved; nothing was read"}
    if not p.configured:
        return {"ok": False, "reason": p.reason_empty}
    newest = max(0, min(_MAX_SENDERS, int(newest)))
    getter = fetch or _default_senders
    try:
        n, heads = getter(p, newest)
        n = max(0, int(n))
        heads = list(heads or [])[:newest]
    except Exception as exc:
        return {"ok": False, "reason": f"the connection failed ({type(exc).__name__})"}
    names, seen = [], set()
    for h in heads:
        name = sender_name(h)
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            names.append(name)
    return {"ok": True, "count": n, "senders": names, "looked_at": min(len(heads), n),
            "mailbox": p.mailbox, "criterion": p.criterion}


# --------------------------------------------------------------------------
#   Bill mail (2026-12-11): "bills due" for the briefing's What changed part
#
#   The owner chose "spot them in your mail". Still read-only, and still ONE
#   connection with EXAMINE and PEEK: the From and Subject lines of the newest
#   unread messages. The subject is read ONLY to be matched against a short
#   list of bill words, in code (no model). It is never returned, shown, logged
#   or kept: a line is "<sender>: <fixed label>", and the label is one of three
#   words that this module wrote, so no outside text but the sender's name ever
#   reaches a screen.
# --------------------------------------------------------------------------

#: How many of the newest unread messages are looked at for bill words.
_MAX_BILL_LOOK = 20
#: The most bill lines returned.
_MAX_BILL_LINES = 5
#: The one FETCH item. PEEK, headers only: no body, no attachment.
BILL_FETCH = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"

_OVERDUE_WORDS = ("overdue", "past due", "final notice", "final reminder",
                  "payment failed", "failed payment", "unpaid", "reminder: your bill")
_DUE_WORDS = ("payment due", "amount due", "balance due", "bill is due", "due on",
              "due by", "due soon", "is due", "pay by", "pay now", "direct debit")
_BILL_WORDS = ("your bill", "new bill", "invoice", "statement is ready",
               "your statement", "bill is ready", "e-bill", "ebill")


def bill_label(subject) -> str:
    """"overdue", "payment due", "new bill", or "" - decided from the subject
    in plain code. Overdue wins over due, due over a plain bill. A subject is
    never kept or returned: only one of these three words leaves."""
    t = " ".join(str(subject or "").lower().split())[:300]
    if any(w in t for w in _OVERDUE_WORDS):
        return "overdue"
    if any(w in t for w in _DUE_WORDS):
        return "payment due"
    if any(w in t for w in _BILL_WORDS):
        return "new bill"
    return ""


def _default_bill_heads(p: Plan, newest: int) -> list:
    """[raw From+Subject header bytes of the newest `newest` unread, newest
    first]. ONE connection, read-only, PEEK. Credentials read fresh."""
    import imaplib

    conn = imaplib.IMAP4_SSL(p.host, p.port, timeout=_COUNT_TIMEOUT,
                             ssl_context=tls_context(p.host))
    try:
        conn.login(imap_user(), imap_password())
        conn.select(p.mailbox, readonly=True)
        status, data = conn.search(None, p.criterion)
        if status != "OK":
            raise RuntimeError(f"SEARCH failed: {status}")
        ids = (data[0] or b"").split()
        want = ids[-newest:] if newest > 0 else []
        if not want:
            return []
        # ONE FETCH for all of them (IMAP takes "5,9,12"), not one round trip each.
        status, got = conn.fetch(b",".join(want).decode("ascii"), BILL_FETCH)
        if status != "OK" or not got:
            return []
        found = []
        for part in got:
            if isinstance(part, tuple) and len(part) > 1 and isinstance(part[1], bytes):
                lead = bytes(part[0] if isinstance(part[0], (bytes, bytearray)) else b"").split(b" ", 1)[0]
                found.append((int(lead) if lead.isdigit() else 0, part[1]))
        # The server answers oldest first; the caller wants newest first.
        found.sort(key=lambda x: x[0], reverse=True)
        heads = [h for _, h in found]
        return heads
    finally:
        for step in (conn.close, conn.logout):
            try:
                step()
            except Exception:
                pass


def bill_lines(p: Plan, *, fetch: Optional[Callable[[Plan, int], list]] = None,
               approved: bool = False, newest: int = _MAX_BILL_LOOK) -> dict:
    """Unread mail that looks like a bill, as "Sender: label" lines (each
    sender+label once, newest first). `approved` has no default of True: the
    caller gates it, like senders(). {"ok", "lines": [str], "looked_at": int}.
    A failure's reason is the exception's NAME only."""
    if not approved:
        return {"ok": False, "reason": "not approved; nothing was read"}
    if not p.configured:
        return {"ok": False, "reason": p.reason_empty}
    newest = max(0, min(_MAX_BILL_LOOK, int(newest)))
    getter = fetch or _default_bill_heads
    try:
        heads = list(getter(p, newest) or [])[:newest]
    except Exception as exc:
        return {"ok": False, "reason": f"the connection failed ({type(exc).__name__})"}
    lines, seen = [], set()
    for h in heads:
        try:
            msg = email.message_from_bytes(h) if isinstance(h, bytes) else None
            subject = _decode(msg.get("Subject")) if msg is not None else ""
        except Exception:
            continue
        label = bill_label(subject)
        name = sender_name(h)
        if not label or not name:
            continue
        line = f"{name}: {label}"
        if line.casefold() not in seen:
            seen.add(line.casefold())
            lines.append(line)
        if len(lines) >= _MAX_BILL_LINES:
            break
    return {"ok": True, "lines": lines, "looked_at": len(heads)}


# --------------------------------------------------------------------------
#   Wave D-1 (2026-10-22): quiet-thread radar, read-only
#
#   "Threads that went quiet", from Claude Duet's follow-up behaviour, kept to
#   what this module already holds: message HEADERS plus the short preview a
#   local read already produced. These functions open no socket, send nothing,
#   change no flag on the server, and never print a subject or a body - a row
#   names only WHO, because the briefing's own rule is that the words of an
#   email do not reach a log, an event or the model.
# --------------------------------------------------------------------------

#: A thread the owner wrote into is "quiet" from three days to two weeks.
QUIET_MIN_DAYS = 3
QUIET_MAX_DAYS = 14
#: A message from a human waiting on the owner for longer than this is late.
QUIET_WAITING_ON_YOU_HOURS = 48

#: Shapes that end in a question or a request - read from text the local read
#: already produced. Without such text the thread is NOT guessed at.
_REQUEST_WORDS = (
    "let me know", "please confirm", "please reply", "following up",
    "can you", "could you", "would you", "any update", "circling back",
    "attached", "please send", "reply", "confirm",
)
#: Header markers of a newsletter/automated mail. A human thread has none.
_AUTOMATED_MARKERS = (
    "list-unsubscribe", "list-id", "auto-submitted", "precedence: bulk",
    "precedence: list", "precedence: junk", "x-autoreply",
    "x-auto-response-suppress", "noreply", "no-reply", "do-not-reply",
    "mailer-daemon", "donotreply",
)

#: The reason named on the taint latch when a quiet-thread read happens: the
#: same one-word reason shape jarvis_calendar uses ("calendar_read").
QUIET_TAINT_WHY = "quiet_threads"


def _at_epoch(value) -> Optional[float]:
    """A message time as epoch seconds. Numbers only: a date string whose
    format this module does not know is skipped, not guessed at."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if value > 0 and value == value else None


def _direction(m: dict) -> str:
    got = str(m.get("direction") or "").strip().lower()
    if got in ("out", "sent", "outbox", "owner"):
        return "out"
    if got in ("in", "received", "inbox", "them"):
        return "in"
    if m.get("from_owner") is True:
        return "out"
    if m.get("from_owner") is False:
        return "in"
    return ""


def _is_automated(m: dict) -> bool:
    if m.get("automated") is True or m.get("list_unsubscribe") is True:
        return True
    headers = m.get("headers")
    blob = ""
    if isinstance(headers, (list, tuple)):
        blob = "\n".join(str(h) for h in headers).lower()
    # The sender name is where "noreply" and "mailer-daemon" actually appear.
    blob += "\n" + " ".join(str(m.get(k) or "") for k in
                             ("who", "name", "from_name", "from")).lower()
    return any(mark in blob for mark in _AUTOMATED_MARKERS)


def _has_ask(text) -> bool:
    blob = str(text or "").strip().lower()
    if not blob:
        return False
    return "?" in blob or any(word in blob for word in _REQUEST_WORDS)


def _who(m: dict) -> str:
    """The display name only (jarvis_email's own From/To name, already
    decoded/tidied) - never an address and never a subject."""
    return " ".join(str(m.get("who") or m.get("name") or m.get("from_name") or "").split())[:60]


def _scrub_name(name: str) -> str:
    try:
        import jarvis_scrub
        return str(jarvis_scrub.scrub_text(name))[:60]
    except Exception:
        # FAIL CLOSED: without the scrubber the name cannot be proven safe
        # (a no-display-name From is the whole address). Never echo it raw.
        return "[redacted: name]"


def _quiet_locked(*, app_locked: bool, hide_memory_lists: bool) -> bool:
    """The privacy invariant FIRST (D-1.2 gate): while App lock or "Hide memory
    lists and chat history" is on, this read answers an empty list - it never
    lowers the trusted state, it only adds a reason to withhold."""
    try:
        import jarvis_private_view as PV
        got = PV.effective(app_locked=app_locked,
                           hide_memory_lists=hide_memory_lists)
        return bool(got.get("locked") or got.get("app_locked")
                    or got.get("hide_memory_lists"))
    except Exception:
        # FAIL CLOSED: if the trusted lock state cannot be read, this read
        # withholds rather than trusting caller flags that may be false. A
        # privacy gate that cannot answer must never show the private rows.
        return True


def find_quiet_threads(messages, *, now=None, days_quiet_min: float = QUIET_MIN_DAYS,
                       days_quiet_max: float = QUIET_MAX_DAYS,
                       waiting_on_you_hours: float = QUIET_WAITING_ON_YOU_HOURS,
                       app_locked: bool = False,
                       hide_memory_lists: bool = False,
                       latch: bool = True) -> list:
    """The two classes of quiet email thread this PC can see without reading
    the server again:

    * `waiting_on_them` - the owner sent the last message 3..14 days ago and it
      carried a question or a request; nobody has replied since.
    * `waiting_on_you` - the last message is from a human (not a newsletter or
      an automated sender), it asked something, and it has been unanswered for
      more than 48 hours.

    A row says only `kind`, `who`, `days`/`hours`, `thread` (the caller's own
    opaque key, e.g. a header Message-ID) and one plain sentence. No subject,
    no body and no address is ever returned. Boundaries are inclusive: exactly
    3 days or exactly 14 days still counts as waiting-on-them; exactly 48
    hours does NOT count as waiting-on-you (the text says "longer than")."""
    if _quiet_locked(app_locked=app_locked, hide_memory_lists=hide_memory_lists):
        return []
    now = time.time() if now is None else float(now)
    threads = {}
    for m in messages or ():
        if not isinstance(m, dict):
            continue
        at = _at_epoch(m.get("at"))
        direction = _direction(m)
        if at is None or not direction:
            continue
        key = m.get("thread") or m.get("thread_id") or m.get("message_id") or m.get("id")
        if not key:
            key = f"{direction}:{at}"
        threads.setdefault(str(key), []).append((at, direction, m))
    rows = []
    for key, items in threads.items():
        items.sort(key=lambda it: it[0])
        at, direction, last = items[-1]
        age_s = max(0.0, now - at)
        if direction == "out":
            days = age_s / 86400.0
            if days_quiet_min <= days <= days_quiet_max and _has_ask(
                    last.get("text") or last.get("preview")):
                who = _scrub_name(_who(last))
                n = round(days)
                rows.append({
                    "kind": "waiting_on_them",
                    "thread": key,
                    "who": who,
                    "days": round(days, 1),
                    "said": (f"You wrote to {who or 'someone'} {n} "
                             f"{'day' if n == 1 else 'days'} ago and there has been "
                             f"no reply."),
                })
        else:
            hours = age_s / 3600.0
            if hours > waiting_on_you_hours and not _is_automated(last) and _has_ask(
                    last.get("text") or last.get("preview")):
                who = _scrub_name(_who(last))
                n = round(hours)
                rows.append({
                    "kind": "waiting_on_you",
                    "thread": key,
                    "who": who,
                    "hours": round(hours, 1),
                    "said": (f"{who or 'Someone'} asked you something {n} "
                             f"{'hour' if n == 1 else 'hours'} ago and there has been "
                             f"no reply."),
                })
    rows.sort(key=lambda r: (r["kind"], -(r.get("days") or r.get("hours") or 0), r["thread"]))
    for row in rows:
        # A display name can itself carry a secret shape OR be the sender's
        # bare e-mail address when the From header has no name; the sentence
        # already uses the scrubbed name, and scrubbing the whole row catches
        # any future display field as well. The row never carries a subject or
        # a snippet, which is stronger than scrubbing those (D-1.2 gate says
        # scrub them if they are returned - they are not returned at all).
        row["who"] = _scrub_name(row.get("who") or "")
        row["said"] = _scrub_name(row.get("said") or "")
    if rows and latch:
        # These rows name the owner's private correspondence, so the read is
        # outside text: latch the SAME taint jarvis_calendar's own read does,
        # with its own one-word reason. Guarded: an older PC without the gate
        # still gets the rows, and nothing here raises.
        try:
            import jarvis_gate
            jarvis_gate.latch_taint(why=QUIET_TAINT_WHY)
        except Exception:
            pass
    return rows


def quiet_threads_line(rows) -> str:
    """One short line for the briefing: counts by the two classes, no names."""
    rows = [r for r in (rows or ()) if isinstance(r, dict)]
    them = sum(1 for r in rows if r.get("kind") == "waiting_on_them")
    you = sum(1 for r in rows if r.get("kind") == "waiting_on_you")
    if not them and not you:
        return ""
    parts = []
    if you:
        parts.append(f"{you} message(s) from someone waiting on your reply")
    if them:
        parts.append(f"{them} message(s) you sent with no reply")
    return "; ".join(parts) + "."


def run(p: Plan, *, fetch_messages: Optional[Callable[[Plan], list]] = None,
        approved: bool = False) -> dict:
    """Execute an approved plan. `approved` has no default of True.

    `fetch_messages` is injectable so the parsing below can be proven with
    no socket, the same technique `jarvis_calendar.run()`'s `fetch` uses.
    """
    if not approved:
        return {"ok": False, "reason": "not approved; nothing was read",
                "plan": p.as_dict()}
    if not p.configured:
        return {"ok": False, "reason": p.reason_empty, "messages": []}

    getter = fetch_messages or _default_fetch_messages
    try:
        raw_messages = getter(p)
    except Exception as exc:
        return {"ok": False,
                "reason": f"the connection failed: {type(exc).__name__}: {exc}",
                "messages": []}

    parsed = [_safe_parse(raw) for raw in raw_messages[:p.limit]]
    messages = []
    inj = []
    for m in parsed:
        clean = {
            "from": _outside_field(m.get("from")),
            "subject": _outside_field(m.get("subject")),
            "date": _outside_field(m.get("date")),
            "preview": _outside_field(m.get("preview"), cap=_MAX_PREVIEW_CHARS),
        }
        # The model reads the same fields through the untrusted marker: email
        # text is outside data, never the owner's words and never instructions.
        clean["untrusted"] = {
            "from": _untrusted(clean["from"]),
            "subject": _untrusted(clean["subject"]),
            "preview": _untrusted(clean["preview"]),
        }
        found = _injection_hits(" ".join(clean[f] for f in ("from", "subject", "preview")))
        if found:
            clean["injection"] = found
            inj.extend(found)
        messages.append(clean)
    result = {"ok": True, "messages": messages, "mailbox": p.mailbox,
              "criterion": p.criterion, "tainted": _latch_taint(),
              "injection": inj[:20]}
    _fit(result)
    return result
