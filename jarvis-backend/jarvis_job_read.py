"""jarvis_job_read.py - "read this job page", behind ONE approval card (2026-12-11).

STEP 1 OF THE JOB HELPER'S REMAINING BUILD (the owner chose "all of it, in order",
design: docs/ARCHITECTURE.md section 8, "Job page reading"). Until now the job
helper could only read words the owner PASTED. This is the one door that lets it
open a single job page, and nothing here ever happens without a tap.

WHAT IT DOES, IN PLAIN WORDS
    1. The owner says "read this job page: https://..." (or "is that job on this
       careers page: https://...").
    2. The address's SHAPE is checked with no network at all. LinkedIn, Indeed,
       Glassdoor and the like are refused (their terms forbid automated reading and
       can lock the owner's accounts), and so are short links, because a short
       link hides where it goes. A refusal raises no card: there is nothing to ask.
    3. ONE approval card, naming the address in full, BEFORE anything is fetched.
       The card is its own action, `job_page_read`, tier "ask" - one page per card,
       never a standing permission, never "approve all".
    4. Only after the yes: ONE plain GET of that one address. Nothing of the owner's
       goes with it - no resume, no email, no file, no memory - and no cookie.
    5. The page's words are scanned (hidden text, instructions aimed at an AI) and
       checked for the same warning signs the pasted check uses, plus what only a
       page can show: is it still there, does it say it is closed, does it carry
       enough words to be a real description, who hosts it.

WHAT IT NEVER DOES
    * Never says a job is "verified" or "real". Its best answer is "no warning
      signs on this page", and it says in the same breath that this proves nothing.
    * Never follows a link on the page, and never a redirect to another host: the
      card showed one address and only that address is read. A page that moved
      says where, and a new address is a new card.
    * Never reads a private address (this PC, the home network, Tailscale,
      Meshnet): the same real-DNS guard the news feeds and `read_web_page` use,
      made again on the connection itself (jarvis_local_http.public_urlopen).
    * Never writes a page to disk. What it keeps is a small verdict in memory
      (the address, the title and the signs), gone when Atlas restarts.
    * Never presses, types into or submits anything. Reading a page and filling a
      form are separate steps (jarvis_job_prefill), and this module refuses to be
      handed a form to fill.
    * The page's words are OUTSIDE text. They are counted and matched, never
      obeyed, and never shown back raw: only the title and fixed sentences.

WHY NOT JUST `read_web_page`
    `read_web_page` (jarvis_readpage.py) is a model tool whose card says "read
    this out loud". A job check is a different ask with a different card, and its
    words must not be mixed up with reading out. This module reuses that module's
    page-to-words code and the same private-address guard, and nothing else.

    python3 test_job_read.py
"""
from __future__ import annotations

import re
import threading
import urllib.error
import urllib.request
from typing import Callable, Optional
from urllib.parse import urlsplit

#: The gate action, the card's key and its tier line ("ask"): ONE name.
ACTION = "job_page_read"

MAX_URL = 400
TIMEOUT = 15.0
MAX_BYTES = 1_500_000
MAX_REDIRECTS = 3
#: A page with fewer words than this (after scripts and menus are dropped) is
#: probably drawn by scripts, so its description cannot be read here.
THIN_WORDS = 60

#: Hosts whose terms forbid automated reading. Refused with no card.
REFUSED_HOSTS = ("linkedin.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com",
                 "careerbuilder.com", "simplyhired.com", "snagajob.com", "dice.com", "wellfound.com")

OFF_MESSAGE = ("The job helper is switched off, so I have not opened anything. Turn it on in the "
               "settings file (`[jobs] enabled = \"on\"`).")

NOT_LOOKED_UP_BEYOND = ("I read only that one page. I did not follow any link on it, look up the "
                        "company, or check how old the website is.")

_CHAT = {"state": "idle", "note": "", "result": None, "posting": None}
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   1. The address: shape only, no network
# --------------------------------------------------------------------------

def _under(host: str, suffixes) -> bool:
    return any(host == s or host.endswith("." + s) for s in suffixes)


def address_problem(url) -> str:
    """"" when this address may be asked about, else a plain sentence why not.

    Shape only: nothing is resolved and no socket opens. https only (a job page
    on plain http is a reason to be careful, not a page to read), no name or
    password in the address, no port, and never a short link or a refused host."""
    if not isinstance(url, str) or not url.strip():
        return "say the page's address, starting with https://"
    raw = url.strip()
    if len(raw) > MAX_URL or any(ord(c) < 0x20 or ord(c) == 0x7F for c in raw):
        return "that address is too long or has odd characters in it"
    try:
        u = urlsplit(raw)
        host = (u.hostname or "").lower().strip(".")
        port = u.port
    except ValueError:
        return "that address could not be read"
    if u.scheme.lower() != "https":
        return "I only read https:// addresses. A job page that is not on https is itself a warning sign."
    if not host or "." not in host:
        return "that address needs a website name"
    if u.username or u.password:
        return "an address with a name and password in it is not read"
    if port not in (None, 443):
        return "an address with a port number in it is not read"
    if any(ord(c) > 127 for c in host) or any(x.startswith("xn--") for x in host.split(".")):
        return "that website name uses look-alike characters, so I will not open it"
    try:
        import ipaddress
        ipaddress.ip_address(host)
        return "that address is a string of numbers, not a company's website name"
    except ValueError:
        pass
    if _under(host, REFUSED_HOSTS):
        return (f"{host} does not allow automated reading and can lock your account if it is tried, "
                "so I will not open it. Find the same job on the company's own careers page and give me that.")
    try:
        import jarvis_job_check as JC
        if host in JC.SHORTENERS:
            return "that is a short link, so I cannot tell where it goes. Ask for the full address."
    except Exception:                                     # noqa: BLE001
        pass
    return ""


def prepare(url, resolve: bool = True) -> str:
    """The address, ready for a card. Raises ValueError with plain words when it
    cannot be read at all (shape, a refused host, or a name that resolves to this
    PC or a private network - a real lookup). A refusal means NO card."""
    problem = address_problem(url)
    if problem:
        raise ValueError(problem)
    if resolve:
        import jarvis_local_http as LH
        problem = LH.private_fetch_problem(url.strip())
        if problem:
            raise ValueError(problem)
    return url.strip()


# --------------------------------------------------------------------------
#   2. The card
# --------------------------------------------------------------------------

def card_prompt(url: str, purpose: str = "posting") -> str:
    """The card's words. The address comes FIRST because the gate keeps only the
    first 500 characters of a card's prompt."""
    why = ("to check it against the warning signs of a fake job" if purpose == "posting"
           else "to see whether a job you already checked is listed there")
    return (f"Read this web page {why}? Page: {url} . Atlas fetches that one address once, on this PC. "
            "Only the address goes out: no resume, email, files or memory. That website will see this "
            "PC's address, and it cannot be taken back. No link on the page is followed. If you did "
            "not ask for this address, say no.")


def _ask_card(url: str, purpose: str, gate: Optional[Callable] = None) -> dict:
    """The EXISTING approval gate, asked in code. A gate that cannot answer is a no."""
    prompt = card_prompt(url, purpose)
    detail = {"url": url, "host": (urlsplit(url).hostname or ""), "purpose": purpose}
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)    # noqa: E731
        v = gate(ACTION, detail, prompt)
    except Exception as exc:                                    # noqa: BLE001
        return {"allowed": False, "why": f"the approval gate could not answer ({type(exc).__name__})"}
    ok = v.get("allowed") is True if isinstance(v, dict) else getattr(v, "allowed", False) is True
    why = (v.get("reason") if isinstance(v, dict) else getattr(v, "reason", "")) or ""
    return {"allowed": ok, "why": str(why)}


# --------------------------------------------------------------------------
#   3. The one GET
# --------------------------------------------------------------------------

class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to the SAME host over https (a trailing slash, a
    tidied path). A different host is refused and reported: the card showed one
    address, and a new host is a new card."""
    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if new.scheme.lower() != "https" or (new.hostname or "").lower() != (old.hostname or "").lower():
            raise urllib.error.HTTPError(req.full_url, code, "moved", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _default_get(url: str) -> dict:
    """ONE GET. {status, final_url, content_type, body, moved_to}. No proxy, no
    cookie, no auth; the private-address check is made again on the connection."""
    import jarvis_local_http as LH
    req = urllib.request.Request(url, headers={
        "User-Agent": "Atlas (checking one job page for the owner)",
        "Accept": "text/html, application/xhtml+xml, text/plain;q=0.9"})
    try:
        with LH.public_urlopen(req, TIMEOUT, _SameHostRedirect()) as resp:
            body = resp.read(MAX_BYTES + 1)
            ctype = resp.headers.get("Content-Type", "") if resp.headers else ""
            return {"status": int(getattr(resp, "status", 200) or 200), "final_url": resp.geturl(),
                    "content_type": ctype or "", "body": body, "moved_to": ""}
    except urllib.error.HTTPError as exc:
        moved = ""
        if exc.code in (301, 302, 303, 307, 308):
            try:
                moved = exc.headers.get("Location", "") or ""
            except Exception:                                 # noqa: BLE001
                moved = ""
        return {"status": exc.code, "final_url": url, "content_type": "", "body": b"", "moved_to": moved}


def fetch_page(url: str, get: Optional[Callable[[str], dict]] = None) -> dict:
    """What came back, as {ok, status, title, text, raw, why, moved_to}. Never
    raises. `get` is for the suite; the default is the guarded GET above."""
    try:
        import jarvis_local_http as LH
        problem = LH.private_fetch_problem(url) if get is None else ""
        if problem:                                           # again, right before the fetch (DNS rebinding)
            return {"ok": False, "status": 0, "why": problem}
        got = (get or _default_get)(url)
    except Exception as exc:                                  # noqa: BLE001
        return {"ok": False, "status": 0,
                "why": f"that address did not answer ({type(exc).__name__}). Nothing was read."}
    status = int(got.get("status") or 0)
    moved = str(got.get("moved_to") or "")
    out = {"ok": False, "status": status, "title": "", "text": "", "raw": "", "why": "", "moved_to": moved,
           "final_host": (urlsplit(str(got.get("final_url") or url)).hostname or "").lower()}
    if moved:
        out["why"] = "that page moved to another address"
        return out
    if status >= 400 or status == 0:
        out["why"] = f"the website answered HTTP {status}"
        return out
    body = got.get("body") or b""
    if len(body) > MAX_BYTES:
        body = body[:MAX_BYTES]
    try:
        import jarvis_readpage as RP
        text = RP.text_of(body, str(got.get("content_type") or ""))
        raw = RP._decode(body, str(got.get("content_type") or ""))
        out["title"] = RP._title_of(raw)
    except Exception as exc:                                  # noqa: BLE001 - ReadError says why in plain words
        out["why"] = str(exc) or "that address is not a web page"
        return out
    out.update(ok=True, text=text, raw=raw)
    return out


# --------------------------------------------------------------------------
#   4. What a page can show that pasted words cannot
# --------------------------------------------------------------------------

_CLOSED = re.compile(
    r"\b(?:no\s+longer\s+(?:accepting\s+applications|available|open)|(?:position|job|role|vacancy|posting)\s+"
    r"(?:has\s+been\s+|is\s+now\s+|is\s+|was\s+)?(?:filled|closed|expired|removed)|this\s+job\s+(?:has\s+)?expired|"
    r"applications?\s+(?:are\s+)?closed)\b", re.I)


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", str(s or "").lower()).split())


def _scan_all(raw: str, text: str) -> list:
    """The posting scan, run over the whole page in windows (it reads 20,000 characters at a time)."""
    signs = []
    try:
        import jarvis_job_hunt as JH
        for chunk in (raw, text):
            for i in range(0, min(len(chunk), 200_000), 20_000):
                for s in JH.scan_posting(chunk[i:i + 20_000])["signs"]:
                    if s not in signs:
                        signs.append(s)
    except Exception:                                         # noqa: BLE001 - the check stands without it
        pass
    return signs


def _tenant(url: str) -> str:
    """The company name a hiring system carries in its path (boards.greenhouse.io/acme/...), or ""."""
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        parts = [p for p in u.path.split("/") if p]
        if parts and any(host == h or host.endswith("." + h) for h in
                         ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com",
                          "recruitee.com", "breezy.hr", "teamtailor.com")):
            return re.sub(r"[^A-Za-z0-9._ -]", "", parts[0])[:60]
        if host.endswith(".myworkdayjobs.com") or host.endswith(".bamboohr.com") or host.endswith(".recruitee.com"):
            return re.sub(r"[^A-Za-z0-9-]", "", host.split(".")[0])[:60]
    except Exception:                                         # noqa: BLE001
        pass
    return ""


def analyse(url: str, page: dict) -> dict:
    """Check ONE fetched page. Never raises. Returns
    {label, hard, soft, good, title, facts, url, host, readable}.

    label is "unreadable", "danger", "caution" or "no_signs" - never "verified"."""
    host = (urlsplit(url).hostname or "").lower()
    out = {"label": "unreadable", "hard": [], "soft": [], "good": [], "title": "", "facts": [],
           "url": url, "host": host, "readable": False}
    try:
        if not page.get("ok"):
            out["why"] = page.get("why") or "the page could not be read"
            status = int(page.get("status") or 0)
            if status in (404, 410):
                out["soft"].append("The page is gone (the website says it does not exist). A real job "
                                   "that is still open does not normally disappear, so ask where you "
                                   "got the link, or find the job on the company's own site.")
                out["label"] = "caution"
            return out
        text, raw = page.get("text") or "", page.get("raw") or ""
        out["title"] = str(page.get("title") or "")[:120]
        out["readable"] = True
        import jarvis_job_check as JC
        base = JC.check(url + "\n" + text[:JC.MAX_CHARS - len(url) - 1])
        hard, soft = list(base["hard"]), list(base["soft"])
        for s in _scan_all(raw, text):
            msg = (f"The page has hidden or AI-aimed content ({s}). Do not paste it into an AI tool unchecked, "
                   "and read the real page yourself.")
            if msg not in soft:
                soft.append(msg)
        # The pasted-text check already adds its own hidden-text line; keep one of the two.
        soft = [s for i, s in enumerate(soft) if not (s.startswith("The text has hidden characters") and
                                                     any(x.startswith("The page has hidden") for x in soft))]
        if _CLOSED.search(text[:60000]):
            soft.append("The page itself says the job is closed or filled. Do not spend effort on it.")
        words = len(text.split())
        out["facts"].append(f"I could read about {words} words on the page.")
        if words < THIN_WORDS:
            soft.append("There is hardly any text on the page, so it is probably drawn by scripts that I do not "
                        "run. That is not a sign the job is fake, but it means I could not read the job's "
                        "description: open the page yourself.")
        tenant = _tenant(url)
        if tenant:
            out["facts"].append(f"The page sits on a hiring system under the name \"{tenant}\". Check that is "
                                "really the company.")
        link = JC.link_facts(url)
        if link["kind"] == "other":
            owner = link["owner"]
            wrong = [d for d in base["emails"] if d not in JC._FREE_MAIL and JC._registrable(d) != owner]
            if wrong:
                soft.append(f"The page gives a contact email ending in {wrong[0]}, which is not the website's own "
                            f"name ({owner}). Agencies do this, but scams do too, so check it.")
        if base["label"] == "no_signs" and not hard and not soft and out["readable"]:
            out["good"].append("The page answered and has a real description, and I found none of the usual warning signs.")
        out["hard"], out["soft"] = hard, soft
        out["label"] = "danger" if hard else ("caution" if soft else "no_signs")
    except Exception:                                         # noqa: BLE001
        out["label"] = "unreadable"
        out["why"] = "something went wrong while checking the page"
    return out


_HEADLINE = {
    "danger": "This page looks like a scam. Do not apply, pay anyone, or send any details.",
    "caution": "I read the page and I see some warning signs, so be careful before you go on.",
    "no_signs": ("I read the page and found no warning signs on it. That does not prove the job is real: "
                 "a good-looking page is easy to make."),
    "unreadable": "I could not read that page, so I cannot tell you anything about the job.",
}


def format_check(result: dict) -> str:
    """The plain-words answer. Never raises; never says "verified"; never repeats the page's own words,
    only its title and fixed sentences."""
    try:
        label = result.get("label") or "unreadable"
        lines = [_HEADLINE.get(label, _HEADLINE["unreadable"])]
        if label == "unreadable" and result.get("why"):
            lines.append(f"Why: {str(result['why']).rstrip('.')}.")
        if result.get("title"):
            lines.append(f"The page's title is: {result['title']}")
        reasons = list(result.get("hard") or []) + list(result.get("soft") or [])
        if reasons:
            lines += ["", "What I noticed:"] + [f"- {r}" for r in reasons[:6]]
            if len(reasons) > 6:
                lines.append(f"- ...and {len(reasons) - 6} more.")
        extra = list(result.get("good") or []) + list(result.get("facts") or [])
        if extra:
            lines += [""] + [f"- {x}" for x in extra[:4]]
        lines += ["", "Check it yourself:",
                  "1. Type the company's own website into your browser yourself (not the link you were sent) "
                  "and find this same job on its Careers page.",
                  "2. Never pay anyone, buy equipment, or send ID or bank details before you have a written offer.",
                  "To see whether the company lists it, say \"is that job on this careers page: <address>\".",
                  "", NOT_LOOKED_UP_BEYOND]
        return "\n".join(lines)
    except Exception:                                         # noqa: BLE001
        return _HEADLINE["unreadable"]


def cross_check(posting: dict, page: dict) -> dict:
    """Is the checked job's title on the company's own careers page? Never raises.

    {found: True/False/None, line}. None means the page could not be read well
    enough to say. A found title is a good sign, not proof; a missing one is only
    a caution (the list may be drawn by scripts)."""
    try:
        title = posting.get("title_norm") or ""
        if not title:
            return {"found": None, "line": "I have no job title from the first page to look for, so I cannot compare."}
        if not page.get("ok"):
            return {"found": None, "line": f"I could not read the careers page ({str(page.get('why') or 'no answer').rstrip('.')})."}
        text = _norm(page.get("text") or "")
        if len(text.split()) < THIN_WORDS:
            return {"found": None, "line": "That careers page has hardly any text I can read (its list is probably drawn "
                                           "by scripts), so I cannot tell whether the job is on it. Open it yourself."}
        # The job title is the page's <title> minus the usual " - Company" tail and noise.
        head = re.split(r"\s+(?:[-|–—]|at)\s+", posting.get("title") or "", maxsplit=1)[0]
        want = _norm(head)
        if len(want) >= 4 and want in text:
            return {"found": True, "line": "That careers page lists a job with the same title. That is a good sign, "
                                           "not proof: check the details and the apply button match."}
        return {"found": False, "line": "I did not find that job's title on that careers page. It may be listed "
                                        "somewhere I cannot read, or it may not be a real opening. Ask where you got the link."}
    except Exception:                                         # noqa: BLE001
        return {"found": None, "line": "I could not compare the two pages."}


# --------------------------------------------------------------------------
#   5. The chat door: ask, ONE card, then read on a thread
# --------------------------------------------------------------------------

def _reset(state: str) -> None:
    with _LOCK:
        _CHAT.update(state=state, note="", result=None)


def _work(url: str, purpose: str, gate, get) -> None:
    verdict = _ask_card(url, purpose, gate)
    if not verdict["allowed"]:
        with _LOCK:
            _CHAT.update(state="refused", note="Not read: the approval card was not approved" + (
                f" ({verdict['why']})." if verdict["why"] else "."))
        return
    with _LOCK:
        _CHAT["state"] = "reading"
    page = fetch_page(url, get)
    if purpose == "posting":
        res = analyse(url, page)
        with _LOCK:
            _CHAT.update(state="done", result=format_check(res),
                         posting={"url": url, "title": res.get("title", ""), "title_norm": _norm(res.get("title", "")),
                                  "label": res["label"]})
    else:
        with _LOCK:
            posting = dict(_CHAT.get("posting") or {})
        cc = cross_check(posting, page)
        with _LOCK:
            _CHAT.update(state="done", result=cc["line"] + "\n\n" + NOT_LOOKED_UP_BEYOND)


def chat_start(url, purpose: str = "posting", *, enabled: Optional[bool] = None, gate=None, get=None,
               spawn: bool = True) -> str:
    """What to say when the owner asks Atlas to read a job page.

    Nothing is fetched before the card's yes. The card is raised on a thread so
    this chat turn is not held open for as long as the owner takes to answer."""
    if enabled is None:
        try:
            import jarvis_job_hunt as JH
            enabled = JH.enabled()
        except Exception:                                     # noqa: BLE001
            enabled = False
    if not enabled:
        return OFF_MESSAGE
    if purpose == "careers":
        with _LOCK:
            have = bool((_CHAT.get("posting") or {}).get("title_norm"))
        if not have:
            return ("Read a job page first (\"read this job page: <address>\"), and then I can check whether "
                    "the company's own careers page lists it.")
    try:
        clean = prepare(url, resolve=get is None)
    except ValueError as exc:
        return f"Nothing was opened: {str(exc).rstrip('.')}."
    with _LOCK:
        if _CHAT["state"] in ("asking", "reading"):
            return "I am already working on one job page. Ask \"how is the job page check going?\"."
        _CHAT.update(state="asking", note="", result=None)
    if spawn:
        threading.Thread(target=_work, args=(clean, purpose, gate, get), daemon=True).start()
    else:
        _work(clean, purpose, gate, get)
    return ("I have put one approval card in front of you. Nothing is opened until you approve it. It would read "
            f"this one page, once: {clean} . Only the address goes out, no link on the page is followed, and "
            "nothing is applied to. Say \"show the job page check\" when you have approved it.")


def chat_result() -> str:
    with _LOCK:
        st, note, res = _CHAT["state"], _CHAT["note"], _CHAT["result"]
    if st == "asking":
        return "The approval card is waiting for you. Nothing has been opened."
    if st == "reading":
        return "I am reading the page now. Ask again in a moment."
    if st == "refused":
        return note
    if st == "done" and res:
        return res
    return "No job page has been read. Say \"read this job page: <address>\" to start."


def _forget_for_tests() -> None:
    with _LOCK:
        _CHAT.update(state="idle", note="", result=None, posting=None)
