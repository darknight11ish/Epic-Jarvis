"""jarvis_egress_gate.py - one decision, asked before any word leaves this PC.

WHAT THIS IS, IN PLAIN WORDS
Jarvis answers most things on this PC with a model in Ollama. A few features
instead ask a company's AI service on the internet. Each of those senders used
to decide for itself whether it was allowed to. This module is the single
question they ask before they open a socket:

    check_egress(caller, target_url, payload, surface, local_only=None)

It answers with a `Decision`: `allowed` (True or False), a machine-readable
`reason` ("loopback", "escalate_off", "lockdown", "money_limit", ...), and
`words` - one plain sentence for the owner. For a refusal, `Decision.token` is
also "EGRESS_BLOCKED:<reason>", so a caller that wants a code has one.

WHAT IT DECIDES
  * A LOOPBACK address (127.0.0.1, anything in 127.0.0.0/8, localhost, ::1) is
    this PC talking to itself. It is ALWAYS allowed and needs no file read.
  * Any other address needs ALL THREE of these to say yes:
      1. Cloud help is not "Off" (the owner's one main choice, 2026-12-27,
         jarvis_cloud_kinds; it replaced the old "escalate" switch).
         Unreadable or corrupt is Off. Read through
         jarvis_presets.escalate_on(), not read again here.
      2. Lockdown is OFF. Read by jarvis_asks_first.lockdown_on(), whose own
         reading already fails closed (a damaged file reads as ON).
      3. The monthly money cap in chatbot/api-money.json is readable, set for
         the service that address belongs to, and not yet reached. Read by
         jarvis_chatbot_api.money_check(), the same check that driver already
         makes before it sends.
  * A caller may pass local_only=True for something that must stay on this PC
    (email, files, credentials, stored memory: rule 1). That refuses a
    non-loopback address without reading any setting.
  * A non-loopback address that belongs to no service this PC has settings for
    is refused: its money cap cannot be read, so the answer cannot be yes.
  * ONE NAMED EXCEPTION: a web page with nothing to cap (2026-11-16). The
    browser chatbot drivers type into a company's own web page. There is no API
    key and no monthly money cap on this PC for such a page, so the money
    question above can never answer yes and those drivers would be refused for
    ever. The owner's decision: they may go out when the standing cloud switch
    is ON and Lockdown is OFF - the switch being on is their yes - because a
    web page has no money to cap. A caller may therefore pass
    `no_money_cap="<its own name>"`, a claim that says "there is no money to cap
    here". It is deliberately narrow:
      - accepted ONLY from the callers named in NO_MONEY_CAP_CALLERS (today
        exactly one: jarvis_chatbot_web, the module every website driver sends
        through), and only when the claim is that caller's own name;
      - consulted ONLY where the address belongs to no service this PC has
        settings for - the one case the money question cannot answer at all. It
        can never bypass a real monthly cap;
      - it skips neither Lockdown nor the standing switch: both run first,
        every time, and a refusal from either still wins;
      - a caller that is not named, or that claims under another caller's name,
        is refused exactly as it was before.
    It is written down here, and in decisions.d/2026-11-16-egress-second-round.md,
    so the next reader cannot mistake it for a general bypass. If this shape is
    ever needed by a second kind of caller, that is a new decision, not a new
    name in the list.
    (2026-12-25, decisions.d: a second name, jarvis_live_gemini - Google's free
    Live voice, which has no charge and so no cap either. Before that day it
    asked this gate nothing at all, so the name only tightens it.)

FAIL CLOSED, AND WHAT "CLOSED" MEANS HERE
Closed means REFUSED. A missing switch file is off; an unreadable or corrupt
one is off too. A damaged Lockdown file is on. A money file that cannot be
read, a service with no limit or no price, and a host that names no service all
refuse. None of those can return an allow, and an unexpected failure inside
this module is converted into a refusal with reason "config_unreadable".
The only way to an allow is an explicit yes from every reader, plus an
explicit ON from the standing switch.

WHAT IT NEVER DOES
  * It NEVER RAISES. Every path returns a Decision; a broken cloud setting
    becomes a refusal, never an exception a local caller has to catch.
  * It opens no socket, sends nothing and writes nothing.
  * It does not read the words of `payload`. The payload is only measured
    (its length is carried on the decision for the record); whether the words
    are private is decided by the existing checks in each sender, before this
    question is asked.
"""
from __future__ import annotations

import contextlib
import contextvars
import ipaddress
import json
import urllib.parse
from dataclasses import dataclass
from typing import Optional

#: The reasons a Decision can carry. A refusal's reason is the part after
#: "EGRESS_BLOCKED:" in its token.
LOOPBACK = "loopback"
ALLOWED = "allowed"
LOCAL_ONLY = "local_only"
LOCKDOWN = "lockdown"
OFFLINE = "offline"
ESCALATE_OFF = "escalate_off"
#: A word on the owner's never-send list is in the words (2026-12-27).
NEVER_SEND = "never_send"
NO_DECISION = "no_router_decision"
MONEY_LIMIT = "money_limit"
UNKNOWN_SERVICE = "unknown_service"
BAD_TARGET = "bad_target"
CONFIG_UNREADABLE = "config_unreadable"

#: The ONE callers allowed to claim `no_money_cap`. A browser chatbot driver
#: reaches a company's own web page: no API key, no monthly cap, and no service
#: settings on this PC for it. Only the shared adapter in
#: `jarvis_chatbot_web.py` asks with this claim (it is the module every website
#: driver sends through); a caller not named here is refused exactly as if it
#: had never asked. Adding a name here is a decision, not an edit.
NO_MONEY_CAP_CALLERS = frozenset({"jarvis_chatbot_web",
                                  # Gemini's FREE Live voice (2026-12-25)
                                  "jarvis_live_gemini"})

#: The ONE caller allowed to claim `plan_usage`, and the only addresses that
#: claim covers. "Sign in with ChatGPT" (2026-12-26) spends the owner's own
#: ChatGPT plan, so there is no money per message for the monthly cap to read;
#: OpenAI's weekly per-app limit is the cap. api.openai.com is also the OpenAI
#: API preset's host, so the claim is checked BEFORE the money step, and only
#: for this caller. Lockdown, offline mode and the cloud switch still apply.
PLAN_USAGE_CALLERS = frozenset({"jarvis_chatbot_chatgpt_plan"})
PLAN_USAGE_HOSTS = frozenset({"api.openai.com", "auth.openai.com"})

#: A named free caller whose own host is ALSO a paid API preset's host
#: (2026-12-26: the Gemini API preset joined Gemini's free Live voice on one
#: host). For that caller and that host only, `no_money_cap` answers before
#: the money step; the paid preset keeps its monthly limit.
FREE_TIER_HOSTS = {"jarvis_live_gemini": frozenset({"generativelanguage.googleapis.com"})}

#: A refusal's plain words when the module itself could not finish the check.
_CANNOT_READ = ("Nothing was sent: Jarvis could not read the cloud settings on this PC, "
                "and it never sends anything when it cannot check.")


@dataclass(frozen=True)
class Decision:
    """The answer to one egress question.

    `allowed` is the decision; `reason` is the machine-readable code; `words`
    is the sentence a person can read ("" when the answer is yes). A refusal
    also carries `token` = "EGRESS_BLOCKED:<reason>". The rest is the record
    of what was asked, kept so a caller can log or show it without guessing.
    `no_money_cap` is the accepted claim (the caller that said "there is no
    money to cap here"), and is "" when no such exception was taken.
    """

    allowed: bool
    reason: str
    words: str = ""
    caller: str = ""
    surface: str = ""
    target: str = ""
    payload_chars: int = 0
    no_money_cap: str = ""

    @property
    def token(self) -> str:
        """The one-code form of a refusal: "EGRESS_BLOCKED:<reason>"."""
        return "" if self.allowed else "EGRESS_BLOCKED:" + self.reason

    def __bool__(self) -> bool:
        return self.allowed


# ---------------------------------------------------------------------------
#   The main chat's cloud lane (2026-12-25)
#
# The chat route sends a question to a cloud lane only when the router
# (jarvis_router.choose) decided "escalate" for THIS turn: the standing switch,
# the owner's tap for this one question, their yes for this session, or Atlas
# Live's own setting. The router writes that down here; the gate reads it back.
# A sender cannot claim it for itself: nothing but the router calls
# note_router_yes (test_cloud_one_check.py proves it). No note means no send.
# ---------------------------------------------------------------------------
_ROUTER_YES: contextvars.ContextVar = contextvars.ContextVar("jarvis_router_yes", default="")


def note_router_yes(lane: str) -> None:
    """Called by jarvis_router only: it decided this turn may use `lane`."""
    _ROUTER_YES.set(str(lane or ""))


def clear_router_yes() -> None:
    """Called by jarvis_router at the start of every decision."""
    _ROUTER_YES.set("")


def router_yes() -> str:
    """The lane the router allowed for this turn, or ""."""
    return _ROUTER_YES.get()


@contextlib.contextmanager
def keep_router_yes():
    """For a caller that asks the router "what WOULD you allow" and sends
    nothing (jarvis_auto_router's advice): the question must not leave a yes
    behind, or take away the turn's own."""
    before = _ROUTER_YES.get()
    try:
        yield
    finally:
        _ROUTER_YES.set(before)


def _payload_words(payload) -> str:
    """Every text value in the payload (the JSON is decoded, so escaped names
    are found too), or the payload itself."""
    text = (bytes(payload).decode("utf-8", "replace")
            if isinstance(payload, (bytes, bytearray)) else str(payload or ""))
    try:
        doc = json.loads(text)
    except ValueError:
        return text
    found: list = []
    stack = [doc]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return "\n".join(found)


def _never_refusal(payload) -> str:
    """"" or why the never-send list stops this payload. Never raises."""
    if not payload:
        return ""
    try:
        import jarvis_cloud_kinds as CK
        hit = CK.never_hit(_payload_words(payload))
        return CK.never_reason(hit) if hit else ""
    except Exception:
        return "your never-send list could not be checked"


def _cloud_help_saved_off() -> bool:
    """A saved "Off" (or a saved choice that cannot be read). The main chat
    already has the router's yes, so only that stops it here."""
    try:
        import jarvis_cloud_kinds as CK
        return CK.saved_off()
    except Exception:
        return True


def _refuse(reason: str, words: str, **where) -> Decision:
    return Decision(False, reason, words, **where)


def _is_loopback(host: str) -> bool:
    """Is `host` this PC? 127.0.0.0/8, ::1 and localhost all are."""
    h = (host or "").strip().strip("[]").rstrip(".").lower()
    if not h:
        return False
    if h == "localhost" or h.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def _service_for(url: str):
    """(preset id, preset) whose base address names the same host, else (None, None).

    The monthly money cap is kept per service in chatbot/api-money.json, so
    this is how a target address is tied to the cap that applies to it. The
    two senders this gate serves both use `jarvis_chatbot_api.PRESETS`.
    """
    import jarvis_chatbot_api as API
    host = (urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".")
    for pid, preset in API.PRESETS.items():
        base = urllib.parse.urlsplit(str(getattr(preset, "base_url", "") or ""))
        base_host = (base.hostname or "").lower().rstrip(".")
        if base_host and base_host == host:
            return pid, preset
    return None, None


def _money_refusal(pid: str, chars: int, **where) -> Optional[Decision]:
    """The cap's answer for one service, as a refusal or None.

    `money_check(..., next_messages=0)` is the driver's own monthly-cap check:
    it reads the same file, answers the driver's own plain words for an
    unreadable file, no limit, no price or a reached limit, and needs no
    answer-length arithmetic. The next message's worst case stays where it
    already lives - in the sender, before it builds the request.
    """
    import jarvis_chatbot_api as API
    try:
        model = API.model_for(pid)[0]
    except Exception:
        model = ""
    why, _cap = API.money_check(pid, model, next_chars=chars, next_messages=0)
    if not why:
        return None
    return _refuse(MONEY_LIMIT, "Nothing was sent. " + str(why), **where)


def check_egress(caller, target_url, payload, surface,
                 local_only: Optional[bool] = None,
                 no_money_cap: str = "",
                 chat_lane: Optional[str] = None,
                 plan_usage: str = "") -> Decision:
    """May this request leave this PC? A Decision; never an exception.

    `caller` and `surface` are names for the record ("jarvis_chatbot_api",
    "quiz_cloud"); `target_url` is the exact address the sender is about to
    open; `payload` is what would be sent (its size is recorded, and its words are
    checked against the never-send list);
    `local_only=True` means the caller already knows the words must stay here.

    `no_money_cap` is the ONE named exception (see the module docstring): pass
    your own caller name to claim "this address has no money to cap here" - it
    is the browser drivers' way past a money question that can never answer
    yes for a company's web page. It is accepted only from a caller named in
    NO_MONEY_CAP_CALLERS and only when it equals `caller`, it is consulted only
    where the address belongs to no service this PC has settings for, and it
    skips neither Lockdown nor the standing switch. A caller not named there is
    refused exactly as it would be without the claim.

    `chat_lane` is given by ONE sender, the main chat's lane resolver
    (jarvis_chatbot_api.lane_state). It changes step 4 and nothing else: instead
    of reading the standing switch, the router's own decision for that lane in
    this turn must be on record (the router only decides "escalate" with the
    switch on or the owner's own yes). No record, or a different lane, refuses.

    The order below is the order a person would ask:
      1. Is this PC itself (loopback)? Then yes, always.
      2. Has the caller declared that this stays on the PC? Then no.
      3. Is Lockdown on? Then no.
      4. Is Cloud help anything but Off (the owner's one main choice)? If not, no.
      5. Does the monthly cap for the service allow it? If not, no.
    Every step after the first must say yes; the first no is the answer.
    """
    caller = str(caller or "")
    surface = str(surface or "")
    target = str(target_url or "")
    where = {"caller": caller, "surface": surface, "target": target}
    try:
        size = len(payload) if isinstance(payload, (str, bytes, bytearray)) else 0
        where["payload_chars"] = size
        try:
            parts = urllib.parse.urlsplit(target)
            host = (parts.hostname or "").lower().rstrip(".")
        except ValueError:
            return _refuse(BAD_TARGET, "Nothing was sent: that address is not a web "
                                        "address Jarvis can check.", **where)
        if parts.scheme not in ("http", "https") or not host:
            return _refuse(BAD_TARGET, "Nothing was sent: that address is not a web "
                                        "address Jarvis can check.", **where)
        if _is_loopback(host):
            return Decision(True, LOOPBACK, "", **where)
        # The owner's never-send list, over every word of the payload. An
        # unreadable list stops everything (fail closed).
        never = _never_refusal(payload)
        if never:
            return _refuse(NEVER_SEND, f"Nothing was sent: {never}.", **where)
        try:
            import jarvis_offline
        except ImportError:
            jarvis_offline = None
        if jarvis_offline is not None and jarvis_offline.on():
            return _refuse(OFFLINE, "Nothing was sent: offline mode is on.", **where)
        if local_only is None:
            # The caller did not say. A private chat's own fence answers
            # for it (DEF-090); any doubt reading it counts as private.
            try:
                import jarvis_private_chat as _pc
                local_only = bool(_pc.in_private_turn())
            except ImportError:
                local_only = False
            except Exception:
                local_only = True
        if local_only:
            return _refuse(LOCAL_ONLY, "Nothing was sent: this is something that stays "
                                        "on this PC.", **where)

        # 3. Lockdown. Its own reader fails closed, so a damaged file is ON.
        try:
            import jarvis_asks_first as asks
            locked = bool(asks.lockdown_on())
        except Exception:
            return _refuse(CONFIG_UNREADABLE, _CANNOT_READ, **where)
        if locked:
            return _refuse(LOCKDOWN, "Nothing was sent: Lockdown is on, so Jarvis is not "
                                      "using a cloud service.", **where)

        # 4. The main chat: the router's decision for this lane, this turn.
        if chat_lane is not None:
            if not chat_lane or router_yes() != chat_lane:
                return _refuse(NO_DECISION,
                               "Nothing was sent: Jarvis has no record that this question "
                               "was allowed to use the cloud, so it stays on this PC.",
                               **where)
            on = True
        else:
            on = None
        # 4. "Cloud help" (the owner's one main choice, 2026-12-27): Off, or
        # unreadable, stops every send, the main chat's included.
        # The main chat already has the router's yes for this turn (on), so
        # only "Off" can stop it here; every other sender asks the switch.
        try:
            if on:
                help_on = not _cloud_help_saved_off()
            else:
                import jarvis_presets as presets
                help_on = bool(presets.escalate_on())
        except Exception:
            return _refuse(CONFIG_UNREADABLE, _CANNOT_READ, **where)
        if not help_on:
            return _refuse(ESCALATE_OFF,
                           "Nothing was sent: Cloud help is Off, or cannot be read, on "
                           "this PC. You can change it in Settings, under Cloud help.",
                           **where)

        # The owner's own ChatGPT plan: no money per message (see
        # PLAN_USAGE_CALLERS), over https only.
        if (plan_usage and plan_usage == caller and caller in PLAN_USAGE_CALLERS
                and parts.scheme == "https" and host in PLAN_USAGE_HOSTS):
            return Decision(True, ALLOWED, "", **where)

        claim = str(no_money_cap or "")
        if claim and claim == caller and host in FREE_TIER_HOSTS.get(claim, ()):
            where["no_money_cap"] = claim
            return Decision(True, ALLOWED, "", **where)

        # 5. The monthly cap for the service this address belongs to.
        try:
            pid, preset = _service_for(target)
        except Exception:
            return _refuse(CONFIG_UNREADABLE, _CANNOT_READ, **where)
        if pid is None:
            # A web page the browser drivers use has no service settings here and
            # so no cap to read: the ONE named claim may answer that question in
            # its place. It is accepted only from the caller it names; any other
            # caller, or a host that does not claim it, is refused as before.
            claim = str(no_money_cap or "")
            if claim and claim == caller and claim in NO_MONEY_CAP_CALLERS:
                where["no_money_cap"] = claim
                return Decision(True, ALLOWED, "", **where)
            return _refuse(UNKNOWN_SERVICE,
                           "Nothing was sent: Jarvis has no cloud service settings for "
                           f"{host}, so it cannot check whether this may leave the PC.",
                           **where)
        try:
            no = _money_refusal(pid, size, **where)
        except Exception:
            return _refuse(CONFIG_UNREADABLE, _CANNOT_READ, **where)
        if no is not None:
            return no
        return Decision(True, ALLOWED, "", **where)
    except Exception:  # the belt over every brace above: never raise outward
        return _refuse(CONFIG_UNREADABLE, _CANNOT_READ, **where)
