"""jarvis_product_check.py - the wiring for the product check: ONE card, one
read-only browser read, and the reasons report back in plain words.

WHY THIS EXISTS (2026-11-04, the owner's choice: "wire the existing product
check"). The engine (`jarvis_product_research.py`), the read half
(`jarvis_product_read.py`) and the capture seam (`jarvis_product_capture.py`)
shipped between 2026-10-25 and 2026-10-26, and **nothing imported them**: no
route, no chat tool, no approval card, no Settings row and no app screen. So
the owner could not ask Jarvis to check a product at all. This module is the
door, and nothing else: it adds no new analysis, no new rule and no new
network code.

WHAT THE OWNER GETS
  1. They give Jarvis one Amazon product link.
  2. ONE approval card names the page in full and says exactly what happens:
     "Read this product page in your own browser session? Read-only; nothing
     is bought or added to a cart." The card is PC-only (it is this PC's
     signed-in browser window), and the apps hold Approve on a stale link like
     every card.
  3. Only after that yes, ONE page is opened in the owner's own visible,
     signed-in Chromium (`jarvis_browser_control.read_page_html`, the browser
     module's public read seam) and read.
  4. The engine's report comes back: the sample caveat FIRST, the listing
     facts, the eight signals with their counts and examples, every set-aside
     review with its reasons, the verdict in words, and what could not be
     checked.

WHAT IT NEVER DOES, AND WHY EACH IS A RULE RATHER THAN A HOPE
  * **No trust score and no per-review fake/real verdict.** The engine has no
    field for either, and this module adds none: people and LLMs are at chance
    telling AI-written reviews from real ones (the design contract's measured
    reason), so a number or a label would be false precision. The report shows
    patterns, counts and reasons.
  * **Nothing is removed from the sample.** A set-aside review stays in every
    count and is listed with its reasons; the owner can overrule any flag.
  * **Never buys, orders, signs in, types or clicks.** The URL is checked
    against the read-only policy BEFORE a card; the browser seam does one
    navigation and one read; a cart/checkout/order/account/payment/sign-in
    address is refused by shape.
  * **Never solves a CAPTCHA and never retries one.** A challenge page raises
    `ChallengeDetected` and the owner is told to open the page themselves.
  * **Never opens a second page.** The read is one address, no links followed.
  * **Nothing is stored.** No file, no cache, no database, no log of the page:
    the report lives in the answer (and in the route's response) and nowhere
    else. The one thing kept is the browser's own sign-in profile, in the
    config folder, which is what makes the one-time login work.
  * **Off by default.** `[product_check] enabled = false` in both shipped
    settings copies; a missing section reads as OFF (fail closed). The tool is
    not even offered to the model while it is off, and the route answers "off".

THE ACTION AND THE TIER
The tool asks the gate under its OWN action name, `product_check`, whose
shipped tier is "ask" (`[autonomy.tiers]` in both settings copies). The action
is in `jarvis_owner_check.PC_ONLY_ACTIONS`, so only this PC can approve it,
with Windows Hello - the browser window and the signed-in profile are here, so
a phone's yes would promise a read nothing on the phone can perform. A model
call can ask for that card and never decide it (`jarvis_agent.NEEDS_A_PERSON`).

THE ROUTE
POST /api/product/check  {"url": "..."} -> the JSON report (200), after the
same ONE card. PC-only, refused from another device before the body is read.
The route WAITS for the card, because the desktop is the only caller and the
card is on its screen; a denial or a lapse returns 403 with plain words and
nothing is read. The chat tool is the other door to the same plan/run code.

    py -3 -B backend/test_product_check_wiring.py
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import tempfile
import threading
import time
import uuid as _uuid
from pathlib import Path
from typing import Callable, Optional

import jarvis_product_capture as CAPTURE
import jarvis_product_read as READ
import jarvis_product_research as ENGINE

#: The settings-file section. Same shape as `[price_radar]`: a hand-edited
#: line, off in both shipped copies, missing-as-off.
SWITCH_SECTION = "product_check"

#: The model-facing tool name and the gate action. One name for both, which is
#: `Tool`'s own default when no `gate_lookup_name` is given.
TOOL_NAME = "product_check"
ACTION = "product_check"

#: The one route. See the module docstring.
PATH = "/api/product/check"

#: The question on the card, word for word (the owner's brief, 2026-11-04).
CARD_QUESTION = ("Read this product page in your own browser session? "
                 "Read-only; nothing is bought or added to a cart.")

#: What the tool/route says when the switch is off. Read fresh every time.
#: Plain words on purpose: the zero-jargon scanner counts a settings key named
#: in a user-facing sentence as developer jargon (`tools/check_zero_jargon.py`,
#: "config key"), and this sentence is shown to the owner.
OFF_WORDS = ("The product check is switched off. Turn it on in Jarvis's settings "
             "file on this PC, then try again. Nothing was opened and nothing "
             "was read.")

#: What the route says to a caller that is not this PC.
PC_ONLY_WORDS = ("The product check reads this PC's own signed-in browser "
                 "window, so only the PC can run it. Nothing was opened and "
                 "nothing was read.")

#: The tool description the model reads lives in `jarvis_agent` beside the
#: Tool entry (PRODUCT_CHECK_DESCRIPTION): it is measured with every other
#: tool's text by `backend/test_tool_text.py`, and a second copy here would be
#: a copy that can drift. Nothing in this module shows words to the model.


#: One line per signal, for the plain-words answer. The engine's own names are
#: code names; these are the words a person reads.
SIGNAL_WORDS = {
    "verified_purchase_share": "Verified Purchase badges",
    "vine_share": "Vine reviews",
    "incentive_language": "Incentive wording in the reviews",
    "near_duplicate_wording": "Near-duplicate wording",
    "date_burstiness": "Bursts of reviews on one day",
    "rating_histogram": "The rating shape",
    "stylometry": "Generic-sounding prose (a weak cue)",
    "review_product_mismatch": "Reviews that do not match this product",
}

#: The closing line of every answer. The report must never be read as a score.
NO_SCORE_LINE = ("No trust score and no fake/real verdict for any review: these "
                 "are patterns with counts and reasons, not proof.")

#: The sentence a page that cannot be read gets. It names the one-time login
#: and says what to do, never a credential.
LOGIN_HINT = ("If Amazon asks you to sign in, sign in once in the browser window "
              "that just opened; Jarvis never sees or types the password. Then "
              "ask for the check again.")

#: How many characters of one snippet the plain answer shows.
SNIPPET_CHARS = 160


class CheckRefused(Exception):
    """Nothing was opened and nobody was asked; `why` is in plain words."""

    def __init__(self, why: str, *, kind: str = "refused") -> None:
        super().__init__(why)
        self.why = str(why)
        self.kind = str(kind or "refused")


class ProductPagePlan:
    """One address to read, decided before the card. No network, no browser."""

    def __init__(self, url: str) -> None:
        self.url = url

    def __repr__(self) -> str:                       # pragma: no cover - debugging
        return f"ProductPagePlan({self.url!r})"


# --------------------------------------------------------------------------
#   The switch
# --------------------------------------------------------------------------

def enabled() -> bool:
    """`[product_check] enabled`, read fresh. False when it cannot be read.

    Fail closed: a missing settings file, a missing section, a broken file or a
    value that is not a real `true` all mean off - the same rule
    `jarvis_price_radar.enabled()` uses, and the reason a fresh install reads
    exactly the shipped `false` line."""
    try:
        import jarvis_framework as fw
        section = (fw.load_framework() or {}).get(SWITCH_SECTION) or {}
        return section.get("enabled") is True
    except Exception:
        return False


# --------------------------------------------------------------------------
#   The ONE-card switch (2026-12-03, the owner's choice: "Switch + paste")
# --------------------------------------------------------------------------
# `[product_check] enabled` used to be reachable only by editing the settings
# file by hand. The owner asked for the shape every other switch has: ONE
# approval card to turn it ON, and OFF at once with no card. The card's action
# is `product_check_enable` ("ask" in both shipped `[autonomy.tiers]` copies;
# its `_RISK` row is "yes"/"local", so it is a normal card and not the gate's
# unclassified fallback). It is NOT in `PC_ONLY_ACTIONS`: the card writes one
# line in a settings file and reads nothing, so the phone may say yes too. The
# CHECK itself (`product_check`) stays PC-only - it needs this PC's browser.
#
# The shape is `jarvis_price_radar.request_enabled`, copied rather than
# imported so this drop-in stays one module: ON answers 202 {"waiting": true}
# and the card is decided on its own thread; only a gate answer at tier "ask"
# with outcome "approved" writes the setting. Denied, timed out, refused or
# turned off while the card waited: nothing is written.

SWITCH_ACTION = "product_check_enable"
SWITCH_KEY = "enabled"
CONFIG_NAME = "jarvis-framework.toml"

SWITCH_CARD_TEXT = "\n".join([
    "Turn on the product check.",
    "",
    "While it is on, you can ask Atlas to check a product's reviews. Atlas "
    "reads reviews you paste in, or one Amazon product page you give it, and "
    "shows the patterns it finds - counts, examples and the reasons for each.",
    "",
    "It is read-only. It never buys anything, adds to a cart, signs in, types "
    "or clicks, and it gives no trust score and no fake/real verdict for one "
    "review.",
    "",
    "Reading a product page asks you again, on your PC, each time. Pasted "
    "reviews are checked on this PC and go nowhere.",
    "",
    "Nothing is read until you approve this card. Turning it off is instant, "
    "from either app, and never asks.",
    "",
    "If you say no: nothing changes and the product check stays off.",
])

SWITCH_LAST_WORDS = {
    "enabled": "You approved the card, so the product check is on.",
    "denied": "The card was turned down, so the product check stayed off.",
    "timed_out": "Nobody answered the card in time, so the product check stayed off.",
    "refused": "Your PC's settings do not let this be approved, so the product "
               "check stayed off.",
    "withdrawn": "You turned the product check off while the card waited, so "
                 "approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so the "
              "product check stayed off.",
}
SWITCH_GATE_FAILED_WORDS = ("The approval card could not be raised, so the "
                            "product check stayed off.")
SWITCH_WAITING_WORDS = ("Waiting for your approval. The product check turns on "
                        "only if you approve the card, on your PC or phone.")
SWITCH_ALREADY_WORDS = "The product check is already on."
SWITCH_OFF_WORDS = "The product check is off. Nothing will be read."

_SWITCH_LOCK = threading.Lock()
_SWITCH_PENDING: dict = {}          # {"id", "since"} while an ON card waits
_SWITCH_WITHDRAWN: set = set()
_SWITCH_LAST: dict = {}             # {"outcome", "why", "at", "message"}
_SWITCH_LATEST: dict = {}           # {"id"} - only the newest card sets _LAST
#: Held from an approved card's "was it withdrawn?" check through
#: `set_enabled(True)`, and from OFF's withdrawing through `set_enabled(False)`.
_SWITCH_APPLY = threading.Lock()


class SwitchRefused(Exception):
    """The setting could not be saved, so nothing is claimed about it."""


def _fw():
    try:
        import jarvis_framework as fw
        return fw
    except Exception:
        return None


def _config_dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    fw = _fw()
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    return Path(os.path.expanduser("~")) / ".openjarvis"


def framework_path() -> Path:
    """The owner's `jarvis-framework.toml`, found the way the backend finds it."""
    fw = _fw()
    if fw is not None:
        try:
            got = fw.config_path()
            if got is not None:
                return Path(got)
        except Exception:
            pass
    return _config_dir() / CONFIG_NAME


def _rewrite_bool(text: str, section: str, key: str, value: bool) -> str:
    """`[section] key = <value>` added or replaced, nothing else touched -
    comments, order and every other line survive (the same function
    `jarvis_handsfree.py` and `jarvis_price_radar.py` use)."""
    want = "true" if value else "false"
    lines = text.splitlines(keepends=True)
    head = f"[{section}]"
    start = None
    for i, line in enumerate(lines):
        if line.strip() == head:
            start = i
            break
    if start is None:
        sep = "" if not text or text.endswith("\n") else "\n"
        return f"{text}{sep}\n{head}\n{key} = {want}\n"
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith("[") and s.endswith("]"):
            end = j
            break
    for j in range(start + 1, end):
        s = lines[j].strip()
        if s.startswith("#") or "=" not in s:
            continue
        if s.split("=", 1)[0].strip() == key:
            indent = lines[j][:len(lines[j]) - len(lines[j].lstrip())]
            lines[j] = f"{indent}{key} = {want}\n"
            return "".join(lines)
    if end > 0 and not lines[end - 1].endswith("\n"):
        lines[end - 1] = lines[end - 1] + "\n"
    lines.insert(end, f"{key} = {want}\n")
    return "".join(lines)


def _read_back(p: Path):
    """The value the file itself now holds, or None when it cannot be parsed."""
    try:
        import tomllib
        doc = tomllib.loads(Path(p).read_text(encoding="utf-8-sig"))
        return (doc.get(SWITCH_SECTION) or {}).get(SWITCH_KEY) is True
    except Exception:
        return None


def _reload() -> None:
    fw = _fw()
    try:
        if fw is not None:
            fw.reload_framework()
    except Exception:
        pass


def _audit(event: str, detail: dict) -> None:
    fw = _fw()
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def set_enabled(on: bool, *, path: Optional[Path] = None) -> dict:
    """Write `[product_check] enabled` atomically, then read it back.

    Raises :class:`SwitchRefused` when the file cannot be read or written, or
    when the write is not read back as the value asked for: a switch that says
    it is on and is not is worse than one that says it failed. `path` exists
    for the suite; the real caller writes the owner's live settings file."""
    on = bool(on)
    p = Path(path) if path is not None else framework_path()
    if not p.is_file():
        raise SwitchRefused("Atlas could not find your settings file "
                            f"({CONFIG_NAME}), so nothing was changed.")
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise SwitchRefused("Your settings file could not be read "
                            f"({type(exc).__name__}), so nothing was changed.")
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    except UnicodeDecodeError:
        raise SwitchRefused("Your settings file is not valid UTF-8 text, so "
                            "nothing was changed.")
    new = _rewrite_bool(text, SWITCH_SECTION, SWITCH_KEY, on)
    changed = new != text
    if changed:
        data = (b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, p)
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise SwitchRefused("Your settings file could not be written "
                                f"({type(exc).__name__}), so nothing was changed.")
    _reload()
    got = _read_back(p)
    if got is not None and got != on:
        raise SwitchRefused("The setting was written but is not being read back "
                            f"as {'on' if on else 'off'}, so nothing is claimed.")
    if path is None and enabled() != on:
        raise SwitchRefused("The setting was written but the backend is not reading "
                            f"it as {'on' if on else 'off'}, so nothing is claimed.")
    _audit("product_check.switch", {"enabled": on, "changed": changed})
    return {"ok": True, "enabled": on, "changed": changed}


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    fw = _fw()
    try:
        if fw is not None:
            return str(fw.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"
    return "unreadable (no jarvis_framework)"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-product-check-card", daemon=True).start()


def _finish(pid: str, outcome: str, why: str = "", message: Optional[str] = None) -> None:
    with _SWITCH_LOCK:
        if _SWITCH_PENDING.get("id") == pid:
            _SWITCH_PENDING.clear()
        _SWITCH_WITHDRAWN.discard(pid)
        if _SWITCH_LATEST.get("id") not in (None, pid):
            return
        _SWITCH_LAST.clear()
        _SWITCH_LAST.update(outcome=outcome, why=why, at=time.time(),
                            message=message or SWITCH_LAST_WORDS.get(outcome, ""))
    _audit("product_check.card", {"outcome": outcome})


def _decide(pid: str, apply: Callable[[bool], dict], gate: Callable,
            tier_of: Callable[[str], str]) -> None:
    """Decide ONE waiting ON card. Only "approved" at tier "ask" writes."""
    try:
        v = gate(SWITCH_ACTION, {"text": SWITCH_CARD_TEXT,
                                 "what": "turn the read-only product check on",
                                 "leaves_this_pc": False}, SWITCH_CARD_TEXT)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})",
                       SWITCH_GATE_FAILED_WORDS)
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(SWITCH_ACTION) != "ask":
        return _finish(pid, "refused",
                       f"the gate answered at tier {vtier!r}, which is not a person "
                       "saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused")))
    with _SWITCH_APPLY:
        with _SWITCH_LOCK:
            withdrawn = pid in _SWITCH_WITHDRAWN
        if withdrawn:
            return _finish(pid, "withdrawn",
                           "you turned the product check off while the card was waiting")
        try:
            out = apply(True) or {}
        except SwitchRefused as exc:
            return _finish(pid, "failed", str(exc))
        except Exception as exc:
            return _finish(pid, "failed", f"{type(exc).__name__}")
        if out.get("ok") is False:
            return _finish(pid, "failed", str(out.get("error", "")))
        _finish(pid, "enabled")


def request(on, apply: Optional[Callable[[bool], dict]] = None, *,
            gate: Optional[Callable] = None,
            tier_of: Optional[Callable[[str], str]] = None,
            spawn: Optional[Callable] = None) -> tuple:
    """Ask for the switch to change. Returns (http code, body).

    ON is never applied here: it raises ONE normal approval card and answers
    202 {"waiting": true}. OFF is immediate (200), withdraws a waiting card and
    never asks. A gate that cannot be asked, a tier that is not "ask", or a
    setting that cannot be saved changes nothing and says so."""
    apply = apply or set_enabled
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": 'need {"enabled": true|false}'}
    if not on:
        with _SWITCH_APPLY:
            with _SWITCH_LOCK:
                if _SWITCH_PENDING:
                    _SWITCH_WITHDRAWN.add(_SWITCH_PENDING["id"])
                    _SWITCH_PENDING.clear()
            try:
                out = dict(apply(False) or {})
            except SwitchRefused as exc:
                return 409, {"ok": False, "enabled": True, "waiting": False,
                             "error": str(exc)}
        out.setdefault("ok", True)
        out.update(enabled=False, waiting=False, message=SWITCH_OFF_WORDS)
        _audit("product_check.switch.off", {})
        return 200, out
    if enabled():
        return 200, {"ok": True, "enabled": True, "waiting": False,
                     "message": SWITCH_ALREADY_WORDS}
    tier = tier_of(SWITCH_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "enabled": False, "waiting": False,
                     "error": (f"{SWITCH_ACTION} is tier {tier!r} in the settings "
                               "file; turning the product check on needs a person "
                               "to say yes, so it must be 'ask'")}
    with _SWITCH_LOCK:
        if _SWITCH_PENDING:
            return 202, {"ok": True, "enabled": False, "waiting": True,
                         "message": "A card to turn on the product check is "
                                    "already waiting for your approval."}
        pid = _uuid.uuid4().hex
        _SWITCH_PENDING.update(id=pid, since=time.time())
        _SWITCH_LATEST["id"] = pid
    _audit("product_check.switch.asked", {})
    try:
        spawn(lambda: _decide(pid, apply, gate, tier_of))
    except Exception:
        with _SWITCH_LOCK:
            _SWITCH_PENDING.clear()
        return 503, {"ok": False, "enabled": False, "waiting": False,
                     "error": "could not raise the approval card, so nothing changed"}
    return 202, {"ok": True, "enabled": False, "waiting": True,
                 "message": SWITCH_WAITING_WORDS}


def request_enabled(on, *, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None) -> tuple:
    """The settings registry's own entry point: OFF at once, ON one card.

    It is `request` with this module's real writer, so the chat phrase, the
    Settings row and any route all reach ONE implementation."""
    return request(on, set_enabled, gate=gate, tier_of=tier_of, spawn=spawn)


def switch_state() -> dict:
    """{"enabled", "waiting", "last"} - the switch, as a status view reports it."""
    with _SWITCH_LOCK:
        last = dict(_SWITCH_LAST)
        waiting = bool(_SWITCH_PENDING)
    return {"enabled": enabled(), "waiting": waiting, "last": last or None}


# --------------------------------------------------------------------------
#   Plan (before the card) and run (after the yes)
# --------------------------------------------------------------------------

def plan(url) -> ProductPagePlan:
    """Decide one address is a readable Amazon product page, or refuse.

    Runs BEFORE any card and BEFORE any browser: a bad shape, a non-Amazon
    host, a product URL without an ASIN or a cart/checkout/order/account/
    payment/sign-in address raises `CheckRefused` in plain words, and nobody is
    asked about something that cannot happen."""
    if not isinstance(url, str) or not url.strip():
        raise CheckRefused("Give the product page's full address, starting with "
                           "https:// - nothing was opened and nobody was asked.")
    cleaned = url.strip()
    problem = CAPTURE.product_address_problem(cleaned)
    if problem:
        raise CheckRefused(problem)
    return ProductPagePlan(cleaned)


def card_text(plan_obj: ProductPagePlan) -> str:
    """The words on the ONE card: the offer, the address in full, and what the
    read does and does not do. No secrets, no page content - it is written
    before anything is opened."""
    if isinstance(plan_obj, ProductPastePlan):
        return paste_card_text(plan_obj)
    return (
        CARD_QUESTION + "\n\n"
        "Page: " + plan_obj.url + "\n\n"
        "Jarvis opens that one page in its own visible browser window, using the "
        "signed-in profile you used once for Amazon. It reads the page and builds "
        "a reasons report. Nothing is typed, clicked, bought, ordered, added to a "
        "cart, saved or sent anywhere; no CAPTCHA is solved and no second page is "
        "opened. The page's words are outside text: never learned, never acted on.\n\n"
        "The report shows what Amazon chose to show, with counts, examples and "
        "every review set aside and why - never a trust score and never a "
        "fake/real verdict for one review.")


# --------------------------------------------------------------------------
#   Pasted reviews (2026-12-03, the owner's choice: "Switch + paste")
# --------------------------------------------------------------------------
# The owner can paste a product's reviews into chat instead of giving a page
# address. Nothing is opened, nothing is read from the web and nothing is
# stored: the words the owner pasted are read on this PC by the same offline
# engine. It still asks ONE card (the `product_check` action, PC-only), so the
# switch, the card and the report are the same for both ways in.

#: Caps, so a huge paste cannot stall the PC. Over either cap the extra is not
#: read and the report says so.
PASTE_MAX_CHARS = 60000
PASTE_MAX_REVIEWS = 120

PASTE_CAVEAT = ("This is only the reviews you pasted, not all of a product's "
                "reviews. Whoever picked them may have left some out, so the "
                "sample can be missing reviews in ways this report cannot see.")
PASTE_CARD_QUESTION = "Check these pasted reviews on this PC?"

_SEPARATOR = re.compile(r"^\s*(?:-{3,}|={3,}|\*{3,}|_{3,})\s*$", re.M)
_RATING_LINE = re.compile(r"[0-5](?:\.\d+)?\s*out\s+of\s+5", re.I)
_GLYPH_RATING = re.compile(r"^\s*([\u2605]{1,5})[\u2606]{0,4}\s*(.*)$")
_PLAIN_RATING = re.compile(
    r"^\s*(?:rating\s*:?\s*)?([1-5](?:\.\d+)?)\s*(?:/\s*5|stars?)\b[:\s-]*(.*)$", re.I)
_META_LINE = re.compile(
    r"^\s*(?:verified\s+purchase|vine\s+customer\s+review.*|helpful|report|"
    r"report\s+abuse|reviewed\s+in\b.*|\d[\d,]*\s+(?:people|person|others?)\s+found.*|"
    r"one\s+person\s+found.*)\s*$", re.I)
_VARIANT_LINE = re.compile(r"^\s*(?:size|colou?r|style|pattern|format|edition)\s*:.*$", re.I)


class ProductPastePlan:
    """The reviews the owner pasted, decided before the card. No network."""

    def __init__(self, text: str, records: list, warnings: list) -> None:
        self.text = text
        self.records = records
        self.warnings = warnings

    @property
    def url(self) -> str:
        return ""

    def __repr__(self) -> str:                       # pragma: no cover - debugging
        return f"ProductPastePlan({len(self.records)} review(s))"


def _split_reviews(text: str) -> list:
    """Blocks of lines, one per review: split on a line of --- / === / ***, or,
    when the paste is one run, at each "N out of 5 stars" line (Amazon's own
    copy), dropping a short name line just above it."""
    blocks = [b for b in _SEPARATOR.split(text) if b.strip()]
    if len(blocks) > 1:
        return [b.strip("\n").split("\n") for b in blocks]
    lines = text.strip("\n").split("\n")
    starts = [i for i, ln in enumerate(lines) if _RATING_LINE.search(ln)]
    if len(starts) < 2:
        return [lines] if any(ln.strip() for ln in lines) else []
    out = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        if n + 1 < len(starts):
            above = lines[end - 1].strip()
            if above and len(above) <= 40 and not above.endswith((".", "!", "?")):
                end -= 1                              # the next reviewer's name
        out.append(lines[start:end])
    return out


def _record_from_block(lines: list):
    rating = None
    title = ""
    date = ""
    verified = None
    vine = None
    helpful = None
    variant = ""
    body = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            body.append("")
            continue
        if rating is None and _RATING_LINE.search(line):
            rating = READ._extract_rating(line)
            tail = _RATING_LINE.sub("", line, count=1)
            tail = re.sub(r"^\s*stars?\b[:\s-]*", "", tail, flags=re.I).strip()
            if tail and not title:
                title = tail
            continue
        glyph = _GLYPH_RATING.match(line) if rating is None else None
        if glyph:
            rating = float(len(glyph.group(1)))
            if glyph.group(2).strip() and not title:
                title = glyph.group(2).strip()
            continue
        plain = _PLAIN_RATING.match(line) if rating is None else None
        if plain:
            rating = float(plain.group(1))
            if plain.group(2).strip() and not title:
                title = plain.group(2).strip()
            continue
        low = line.lower()
        if low.startswith("verified purchase"):
            verified = True
            continue
        if low.startswith("vine customer review"):
            vine = True
            continue
        if low.startswith("reviewed in") or low.startswith("reviewed on"):
            date = READ._extract_date(line) or date
            continue
        count = READ._helpful_count(line)
        if count is not None and _META_LINE.match(line):
            helpful = count
            continue
        if _META_LINE.match(line):
            continue
        if _VARIANT_LINE.match(line) and not variant:
            variant = line
            continue
        body.append(line)
    while body and not body[0]:
        body.pop(0)
    while body and not body[-1]:
        body.pop()
    if not title and body:
        title = body.pop(0)
    text = " ".join(part for part in body if part)
    if rating is None and len((title + " " + text).strip()) < 15:
        return None          # a few words with no stars are not a review
    return {"rating": rating, "date": date or None, "verified": verified,
            "vine": vine, "title": title, "text": text, "helpful": helpful,
            "variant": variant or None, "_content": True}


def parse_pasted_reviews(text) -> tuple:
    """(records, warnings) from reviews the owner pasted. Never raises.

    Tolerant on purpose: a field that cannot be read is left unknown (the
    engine counts it as unknown), never guessed. Records go through the
    ENGINE's own normaliser, so there is one review schema."""
    warnings = []
    raw = str(text or "")
    if len(raw) > PASTE_MAX_CHARS:
        raw = raw[:PASTE_MAX_CHARS]
        warnings.append({"code": "paste_too_long",
                         "words": f"The paste was longer than {PASTE_MAX_CHARS:,} "
                                  "characters, so the rest was not read."})
    records = []
    try:
        for lines in _split_reviews(raw.replace("\r\n", "\n").replace("\r", "\n")):
            item = _record_from_block(lines)
            if item is None:
                continue
            if len(records) >= PASTE_MAX_REVIEWS:
                warnings.append({"code": "too_many_reviews",
                                 "words": f"Only the first {PASTE_MAX_REVIEWS} reviews "
                                          "were read."})
                break
            norm = ENGINE.normalize_review(item, index=len(records))
            records.append(norm)
    except Exception:                                    # noqa: BLE001
        warnings.append({"code": "paste_unreadable",
                         "words": "Part of the paste could not be read."})
    return records, warnings


def plan_paste(text) -> ProductPastePlan:
    """Decide the paste holds at least one review, or refuse in plain words.

    Runs BEFORE the card, so nobody is asked about something that cannot work."""
    if not isinstance(text, str) or not text.strip():
        raise CheckRefused("Paste the reviews you want checked, or give a product "
                           "page address. Nothing was read and nobody was asked.")
    records, warnings = parse_pasted_reviews(text)
    if not records:
        raise CheckRefused("I could not find any reviews in that paste. Paste them "
                           "straight from the page, or put a line of --- between "
                           "reviews. Nothing was read and nobody was asked.",
                           kind="no_reviews")
    return ProductPastePlan(text, records, warnings)


def paste_card_text(plan_obj: ProductPastePlan) -> str:
    n = len(plan_obj.records)
    return (
        PASTE_CARD_QUESTION + "\n\n"
        f"Reviews pasted: {n}\n\n"
        "Atlas reads only the words you pasted, on this PC. Nothing is opened, "
        "bought, saved or sent anywhere, and nothing is fetched from the web. "
        "The report shows counts, examples and the reasons for each - never a "
        "trust score and never a fake/real verdict for one review.")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def run(plan_obj: ProductPagePlan, *, driver=None) -> dict:
    """Read the page in the owner's own browser and return the report.

    `driver` is the capture seam's injection point; omitted, it is the real
    browser-session driver (`jarvis_product_capture.real_driver`). Every
    refusal is a `CheckRefused` carrying the plain sentence the owner reads -
    this function never raises a bare exception for a page it could not read."""
    if isinstance(plan_obj, ProductPastePlan):
        try:
            report = ENGINE.build_report(plan_obj.records, listing={})
        except Exception as exc:
            raise CheckRefused(
                "The reviews were read but the report could not be built "
                f"({type(exc).__name__}). Nothing was stored; try the check again.",
                kind="report_failed") from exc
        report = dict(report or {})
        report["ok"] = True
        report["source_url"] = None
        report["listing"] = {}
        report["warnings"] = list(plan_obj.warnings)
        report["pasted"] = True
        report["capture"] = {"browser": "none - the reviews were pasted",
                             "read_only": True, "stored": False, "network": False}
        return report
    if not isinstance(plan_obj, ProductPagePlan):
        raise CheckRefused("There is no product page to read. Nothing was opened.",
                           kind="no_plan")
    html = _capture(plan_obj.url, driver)
    try:
        assembled = READ.assemble_report(html, source_url=plan_obj.url,
                                         captured_at=_now())
        report = assembled["report"]
        return _public_report(report, assembled)
    except Exception as exc:
        raise CheckRefused(
            "The page was read but the report could not be built "
            f"({type(exc).__name__}). Nothing was stored; try the check again.",
            kind="report_failed") from exc


def _capture(url: str, driver=None) -> str:
    use = driver if driver is not None else CAPTURE.real_driver()
    try:
        return CAPTURE.capture_page(url, driver=use)
    except CAPTURE.OwnerLoginRequired as exc:
        raise CheckRefused(str(exc) + " " + LOGIN_HINT, kind="owner_login_required") from exc
    except CAPTURE.ChallengeDetected as exc:
        raise CheckRefused(str(exc), kind="challenge") from exc
    except CAPTURE.CaptureUnavailable as exc:
        raise CheckRefused(str(exc), kind="unavailable") from exc


def _public_report(report: dict, assembled: dict) -> dict:
    """The report the route returns and the answer is rendered from.

    The engine's report, unchanged, plus the honest capture block and the
    read-half's listing/warnings. The raw review records are deliberately NOT
    included: nothing needs them, and this way a page's words never ride out
    of the process inside a debug field."""
    report = dict(report or {})
    report["ok"] = True
    report["source_url"] = assembled.get("source_url")
    report["listing"] = dict(assembled.get("listing") or {})
    report["warnings"] = list(assembled.get("warnings") or [])
    report["capture"] = {
        "browser": "the owner's own signed-in browser session, one page",
        "read_only": True,
        "stored": False,
        "network": False,
    }
    return report


# --------------------------------------------------------------------------
#   The chat answer, in plain words
# --------------------------------------------------------------------------

def _short(text, limit: int = SNIPPET_CHARS) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[:limit - 1].rstrip() + "…"


def _listing_lines(report: dict) -> list:
    listing = report.get("listing") or {}
    lines = []
    title = listing.get("title")
    lines.append("Product: " + (str(title) if title else "(the page did not show a title)"))
    rating = listing.get("star_rating")
    count = listing.get("rating_count")
    facts = []
    if rating is not None:
        facts.append(f"{rating} out of 5 stars")
    if isinstance(count, int):
        facts.append(f"{count:,} ratings on the page")
    if listing.get("asin"):
        facts.append("ASIN " + str(listing["asin"]))
    lines.append("Listing: " + (", ".join(facts) if facts else
                                "the page did not show a star rating or a count"))
    lines.append("Address: " + str(report.get("source_url") or ""))
    return lines


def _signal_lines(report: dict) -> list:
    signals = report.get("signals") or {}
    if isinstance(signals, dict):
        # The engine's own fixed order, by name: the report's `signals` is a
        # mapping, never a list, and the order is part of the report contract.
        ordered = [signals[name] for name in ENGINE.SIGNAL_NAMES if signals.get(name)]
    else:
        ordered = list(signals)
    lines = []
    for signal in ordered:
        name = signal.get("signal") or "signal"
        label = SIGNAL_WORDS.get(name, name.replace("_", " "))
        if not signal.get("available"):
            lines.append(f"- {label}: not checked - {_short(signal.get('why'), 220)}")
            continue
        counts = signal.get("counts") or {}
        shown = ", ".join(f"{key.replace('_', ' ')} {value}"
                          for key, value in counts.items())
        line = f"- {label}: {shown or 'no counts were possible'}"
        examples = []
        for example in (signal.get("examples") or [])[:2]:
            if isinstance(example, dict):
                bits = [str(value) for key, value in example.items()
                        if key in ("why", "reviewer", "reviewers", "snippet",
                                   "value", "date") and value]
                if bits:
                    examples.append(_short(" - ".join(bits), 120))
            elif example:
                examples.append(_short(example, 120))
        if examples:
            line += " Examples: " + " | ".join(examples)
        if signal.get("note"):
            line += " Note: " + _short(signal["note"], 200)
        lines.append(line)
    return lines


def _set_aside_lines(report: dict) -> list:
    block = report.get("set_aside") or {}
    items = block.get("reviews") or []
    if not items:
        return ["No review was set aside by the engine's rules."]
    lines = []
    for item in items:
        bits = [str(item.get("reviewer") or "a review")]
        if item.get("rating") is not None:
            bits.append(f"{item['rating']} stars")
        if item.get("date"):
            bits.append(str(item["date"]))
        head = " - ".join(bits)
        reasons = "; ".join(str(r) for r in (item.get("reasons") or []))
        snippet = item.get("snippet")
        line = f"- {head}: {_short(reasons, 240)}"
        if snippet:
            line += f'  ("{_short(snippet, 90)}")'
        lines.append(line)
    more = int(block.get("more") or 0)
    if more:
        lines.append(f"({more} more set-aside review(s) are counted above but not "
                     "listed here, because the report shows at most "
                     f"{len(items) + more} rows at once.)")
    return lines


def chat_answer(report: dict) -> str:
    """The report the owner reads, in plain words.

    The engine's SAMPLE caveat is the FIRST line, always; then the listing
    facts, what each rule counted, every set-aside review with its reasons,
    what could not be checked and the verdict in words. It ends with the
    no-score line, so the answer can never be read as a trust rating."""
    if not isinstance(report, dict) or not report.get("ok"):
        return "The product check did not finish, so there is no report."
    sample = report.get("sample") or {}
    words = report.get("plain_words") or {}
    if report.get("pasted"):
        lines = [PASTE_CAVEAT, ""]
    else:
        lines = [str(sample.get("caveat") or ENGINE.SAMPLE_CAVEAT), ""]
        lines += _listing_lines(report)
    if sample:
        lines.append(
            f"Sample: {sample.get('readable', 0)} readable review(s) of "
            f"{sample.get('raw', 0)} read from "
            f"{'your paste' if report.get('pasted') else 'the page'}; "
            f"{sample.get('with_text', 0)} have review text, "
            f"{sample.get('dated', 0)} have dates.")
        if isinstance(sample.get("listing_review_count"), int):
            lines.append(f"The page's own review count: "
                         f"{sample['listing_review_count']:,}.")
    warnings = report.get("warnings") or []
    if warnings:
        lines.append("")
        lines.append("How well your paste could be read:" if report.get("pasted")
                     else "How well the page could be read:")
        lines += [f"- {_short(w.get('words') or w.get('code'), 220)}"
                  for w in warnings]
    lines.append("")
    lines.append("What the rules counted (evidence, never proof):")
    lines += _signal_lines(report)
    lines.append("")
    lines.append("What buyers said, as the local model read it (quotes are checked "
                 "against the page; none may be invented):")
    for key, label in (("agreed", "Agree"), ("complained", "Complain"),
                       ("mixed", "Mixed")):
        for text in (words.get(key) or []):
            lines.append(f"- {text}" if str(text).startswith(("Not checked", "No ")) else
                         f"- {label}: {text}")
    lines.append("")
    lines.append("Reviews set aside, and why (none was removed from the counts):")
    lines += _set_aside_lines(report)
    lines.append("")
    lines.append("What could not be checked:")
    for item in (report.get("could_not_check") or []):
        lines.append(f"- {_short(item, 300)}")
    lines.append("")
    verdict = report.get("verdict") or {}
    lines.append("What all this adds up to: " + str(verdict.get("words") or ""))
    for item in verdict.get("what_would_change_it") or []:
        lines.append(f"- What would change it: {_short(item, 240)}")
    lines.append("")
    lines.append(NO_SCORE_LINE)
    return "\n".join(line for line in lines if line is not None)


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------

def _peer_local(handler) -> tuple:
    """(the address the request came from, the address it was made to) - the
    pair `jarvis_owner_check.from_this_pc` reads. The same two lines other
    route modules use."""
    peer = (getattr(handler, "client_address", None) or ("",))[0]
    try:
        local = handler.connection.getsockname()[0]
    except Exception:
        local = None
    return peer, local


def _from_this_pc(peer, local) -> bool:
    """True when the request came from this PC. Fails CLOSED: a peer that
    cannot be placed is not this PC."""
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        return False


def _person_said_yes(v) -> bool:
    """The gate's own reading (jarvis_quiz_cloud.py's helper): allowed, at the
    "ask" tier, with the outcome "approved". Anything else - including an
    auto-tier pass - is NOT a person saying yes."""
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _gate_card():
    """The real gate, built here because a drop-in module is handed only the
    core's origin/token/body callbacks. Returns (gate, tier_of)."""
    def gate(action: str, detail=None, text: str = ""):
        import jarvis_gate
        return jarvis_gate.check(action, detail=detail if isinstance(detail, dict) else {},
                                 prompt=str(text or ""))

    def tier_of(action: str) -> str:
        try:
            import jarvis_gate
            return str(jarvis_gate._tiers().get(action, "unknown"))
        except Exception:
            return "unknown"

    return gate, tier_of


def handle_post(body, *, here: bool = False, gate=None, tier_of=None,
                driver=None) -> tuple:
    """POST /api/product/check -> (HTTP status, body).

    `here` is whether the request came from this PC (the install wrapper
    computes it; the suites pass it). PC-only, off-by-default, one card, then
    the report. `gate`/`tier_of`/`driver` are the tests' injection points; the
    real ones are the gate and the browser-session driver."""
    if not here:
        return 403, {"ok": False, "error": PC_ONLY_WORDS, "pc_only": True}
    if not enabled():
        return 503, {"ok": False, "error": OFF_WORDS, "enabled": False}
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "need a JSON object with one product address"}
    try:
        if body.get("reviews") not in (None, ""):
            plan_obj = plan_paste(body.get("reviews"))
        else:
            plan_obj = plan(body.get("url"))
    except CheckRefused as exc:
        return 400, {"ok": False, "error": exc.why, "kind": exc.kind}
    if gate is None or tier_of is None:
        built_gate, built_tier = _gate_card()
        gate = gate or built_gate
        tier_of = tier_of or built_tier
    # A settings file that loosened the action raises no card and reads
    # nothing: checked BEFORE the gate, so the refusal is ours and not a
    # confusing "allowed without asking" from a card that was never shown.
    if tier_of(ACTION) != "ask":
        return 503, {"ok": False,
                     "error": "the product check's action is not at the \"ask\" tier "
                              "in this settings file, so no card could be raised and "
                              "nothing was opened"}
    text = card_text(plan_obj)
    detail = {"url": plan_obj.url, "text": text, "leaves_this_pc": False}
    if isinstance(plan_obj, ProductPastePlan):
        detail["pasted_reviews"] = len(plan_obj.records)
    try:
        verdict = gate(ACTION, detail, text)
    except Exception as exc:
        return 503, {"ok": False,
                     "error": f"the approval card could not be raised "
                              f"({type(exc).__name__}), so nothing was opened"}
    tier = str(getattr(verdict, "tier", "") or "")
    if tier != "ask":
        return 503, {"ok": False,
                     "error": "the product check's action is not at the \"ask\" tier "
                              "in this settings file, so no card could be raised and "
                              "nothing was opened"}
    if not _person_said_yes(verdict):
        why = ("You said no, so nothing was opened and nothing was read."
               if getattr(verdict, "outcome", "") == "denied" else
               "The card was not approved, so nothing was opened and nothing was "
               "read.")
        return 403, {"ok": False, "error": why,
                     "kind": str(getattr(verdict, "outcome", "") or "not_approved")}
    try:
        report = run(plan_obj, driver=driver)
    except CheckRefused as exc:
        return 502, {"ok": False, "error": exc.why, "kind": exc.kind}
    return 200, report


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap the core's Handler so POST /api/product/check is answered here.

    After the server's own origin and token checks - the same pair every other
    route uses - and PC-ONLY: a caller over the mesh gets 403 before the body
    is read. Installed by the drop-in folder `plugins/ready/product-check`, so
    this feature adds no patch to `jarvis_hud.py`. Every other request goes
    straight to the original handler."""
    post0 = handler_cls.do_POST
    if getattr(post0, "_jarvis_product_check", False):
        return "  product    Product check from one Amazon page (already on)"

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

    def do_POST(self):
        from urllib.parse import urlsplit
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != PATH:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        try:
            code, out = handle_post(body, here=_from_this_pc(*_peer_local(self)))
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_POST._jarvis_product_check = True
    handler_cls.do_POST = do_POST
    return "  product    Product check: one Amazon page, read-only (one card)"


def _reset_for_tests() -> None:
    """Nothing is cached in this module by design; kept so a suite can say so
    explicitly, the same shape the drop-in modules use. It also clears the
    switch's own in-memory state."""
    with _SWITCH_LOCK:
        _SWITCH_PENDING.clear()
        _SWITCH_WITHDRAWN.clear()
        _SWITCH_LAST.clear()
        _SWITCH_LATEST.clear()
    return None
