"""jarvis_email.py - lets Jarvis read the owner's own inbox. Nothing else.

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

WHAT A "PREVIEW" ACTUALLY SHOWS, AND WHY IT IS SHORT
The full body of an email can be arbitrarily large and can carry attachments,
tracking pixels, and HTML nobody asked Jarvis to render. `_preview` takes
only the first text/plain part, strips it to plain characters, and caps it
at `_MAX_PREVIEW_CHARS` - short enough to say "here is roughly what this
is about", never long enough to be the whole message. Providers text the
model reads should say what a message needs, not reproduce it.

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

import email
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
_MAX_PREVIEW_CHARS = 400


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
            if_refused="nothing is read; the inbox stays unknown to Jarvis",
            authenticated=authenticated(),
            reason_empty=f"{HOST_ENV} is not set, and no mail server is saved in "
                          f"Settings, Accounts on this PC - there is no mail server to read")
    return Plan(
        host=host, port=port, mailbox=mailbox, criterion=criterion, limit=limit,
        if_refused="nothing is read; the inbox stays unknown to Jarvis",
        authenticated=authenticated())


def describe(p: Plan) -> str:
    """The card text. The literal connection parameters - never a summary."""
    if not p.configured:
        return (f"Jarvis would like to check the mailbox \"{p.mailbox}\" for "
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
        f"Jarvis would like to read up to {p.limit} {which} from the "
        f"\"{p.mailbox}\" mailbox on {p.host}:{p.port}.",
        "",
        f"1 connection, to {p.host}:{p.port}, mailbox \"{p.mailbox}\", "
        f"search {p.criterion}, limit {p.limit}.",
        auth_line,
        "",
        "For each message: sender, subject, date, and a short plain-text "
        f"preview capped at {_MAX_PREVIEW_CHARS} characters. Full message "
        "bodies and attachments are never read.",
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

#: How many bytes of the TEXT part a preview read may ask for. `(RFC822)`
#: downloads the WHOLE message, attachments included, into this process's
#: memory; `BODY.PEEK[TEXT]<0.n>` asks for the first n bytes of the text part
#: only, and PEEK means the message is never marked `\Seen`.
_PREVIEW_BYTES = 2048

#: The ONE fetch item `_default_fetch_messages` sends: named header fields
#: plus at most `_PREVIEW_BYTES` bytes of text, every part with BODY.PEEK so
#: nothing is marked as read and no attachment is ever downloaded.
_FETCH_ITEM = ("(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)] "
               "BODY.PEEK[TEXT]<0.%d>)" % _PREVIEW_BYTES)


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


def _default_fetch_messages(p: Plan) -> list:
    """The real IMAP call. `imaplib` is stdlib - no new dependency.

    ONE connection: a logged-in, READ-ONLY mailbox is searched, then each of
    the `limit` newest matches is fetched with `_FETCH_ITEM` - named header
    fields plus at most `_PREVIEW_BYTES` bytes of the text part, with
    BODY.PEEK so nothing is marked as read. Attachments are never requested
    and whole messages are never downloaded. The two parts are joined into one
    small RFC 822 message per match, the same shape the parser below already
    reads. Credentials are read fresh, never cached.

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
            status, msg_data = conn.fetch(msg_id, _FETCH_ITEM)
            if status != "OK" or not msg_data:
                continue
            parts = []
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                    parts.append(item[1])
            if not parts:
                continue
            headers = parts[0]
            body = parts[1] if len(parts) > 1 else b""
            if b"\r\n\r\n" not in headers and b"\n\n" not in headers:
                headers = headers + b"\r\n\r\n"
            raw_messages.append(headers + body)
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


def _preview(msg: "email.message.Message") -> str:
    """The first text/plain part, stripped and capped. HTML-only messages
    get no preview rather than raw markup - showing tags is worse than
    showing nothing, and rendering HTML is not this module's job."""
    part = None
    if msg.is_multipart():
        for candidate in msg.walk():
            if candidate.get_content_type() == "text/plain":
                part = candidate
                break
    elif msg.get_content_type() == "text/plain":
        part = msg
    if part is None:
        return ""
    try:
        raw = part.get_payload(decode=True) or b""
        charset = part.get_content_charset() or "utf-8"
        try:
            text = raw.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            # A header naming a charset this Python does not know (LookupError)
            # or a codec that rejects the bytes outright must not lose the whole
            # preview: fall back to UTF-8 with replacement, exactly as
            # `_decode` already does for headers.
            text = raw.decode("utf-8", errors="replace")
    except Exception:
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    # Codes and sign-in links hidden BEFORE the cut, so a link the cut would
    # have split is still recognised; the subject tells it whether the
    # message carries a code.
    return _hide(text, _decode(msg.get("Subject")), cap=_MAX_PREVIEW_CHARS)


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

    def fetch_full(self, uid: str, limit: int) -> Optional[bytes]:
        """One whole message, at most `limit` bytes, without marking it read
        (the search copy, jarvis_index)."""
        status, msg_data = self.conn.uid("FETCH", uid, "(BODY.PEEK[]<0.%d>)" % int(limit))
        if status != "OK" or not msg_data:
            return None
        parts = [item[1] for item in msg_data
                 if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes)]
        return b"".join(parts) or None

    def fetch(self, uid: str) -> Optional[bytes]:
        """Headers and a short preview of one message, or None."""
        status, msg_data = self.conn.uid("FETCH", uid, _FETCH_ITEM)
        if status != "OK" or not msg_data:
            return None
        parts = [item[1] for item in msg_data
                 if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes)]
        if not parts:
            return None
        headers = parts[0]
        body = parts[1] if len(parts) > 1 else b""
        if b"\r\n\r\n" not in headers and b"\n\n" not in headers:
            headers = headers + b"\r\n\r\n"
        return headers + body


def _parse_message(raw: bytes) -> dict:
    msg = email.message_from_bytes(raw)
    return {
        "from": _hide(_decode(msg.get("From"))),
        "subject": _hide(_decode(msg.get("Subject"))),
        "date": _decode(msg.get("Date"))[:_MAX_HEADER_CHARS],
        "preview": _preview(msg),
    }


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

    parsed = [_parse_message(raw) for raw in raw_messages[:p.limit]]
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
    return {"ok": True, "messages": messages, "mailbox": p.mailbox,
            "criterion": p.criterion, "tainted": _latch_taint(),
            "injection": inj[:20]}
