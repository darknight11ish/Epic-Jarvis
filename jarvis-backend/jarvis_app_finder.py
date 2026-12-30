""""Find me an app": one search of F-Droid, GitHub and the web.

THE OWNER'S PICK (2026-12-26, "build everything"): one "find me an app"
search that checks F-Droid (a store of free, open source apps), GitHub and the
web, lists the closest matches and what each one lacks, says whether the app
builder could make it instead, and opens Google Play's search on the phone
(Google Play has no search other programs may use). Atlas never installs
anything.

It goes through the owner's own web search (jarvis_search.py), so it uses the
search he chose, obeys its on/off switch and offline mode, and reaches no new
website itself. Only the words he typed or said are searched; plain code
writes the answer - no model reads the results.

IT ASKS FIRST, EVERY TIME (the owner, 2026-12-30; it used to search with no
card, Lockdown or not). One `search_the_web` approval card shows all three
sets of words and where they go, and nothing is sent without a person's yes
to it. A line that would run that action with no card ("auto", "notify")
means no card can be shown, so nothing is searched. Lockdown turns such a line
into "ask" (jarvis_asks_first.lockdown_tier), so it asks then too. The card
waits on its own thread; if it is not answered at once the chat says so, and
asking again shows what was found (kept in memory only, 10 minutes).
The answer quotes web pages, so the chat is recorded as having read outside
text.

"What each lacks" is only what a result's own short description does not
mention - said that way, because a description is not the app.
"""

from __future__ import annotations

import re
import threading
import time
import urllib.parse
from typing import Callable, Optional

PRIVATE_SAID = "This is a private chat, so I didn't search anything."
OFFLINE_SAID = "Offline mode is on, so Atlas did not search the web."
WAITING_SAID = ("The search words leave this PC, so there is an approval card for them first. "
                "Say yes on the card, then ask me the same thing again to see what I found.")
DECLINED_SAID = "You didn't approve the search, so nothing was searched."
NEVER_SAID = "Web search is set to never on this PC, so nothing was searched."
NO_CARD_SAID = ("This search always asks first, but \"search the web\" is set to run with no "
                "card on this PC, so no card could be shown and nothing was searched. Set it "
                "back to ask (on the PC, Settings, What asks first).")
NO_GATE_SAID = "Atlas couldn't show the approval card, so nothing was searched."
NOTHING_SAID = "I didn't find an app for that."
#: The gate action the card is asked under, the one every web search uses
#: (jarvis_search.ACTION_SEARCH).
ACTION = "search_the_web"
#: How long the reply waits for the card before saying it is waiting.
WAIT_S = 1.5
#: How long a finished result is kept for the owner to ask for again.
KEEP_S = 600.0
#: what -> {"done": Event, "reply": (text, read_outside) or None, "at": float}
_JOBS: dict = {}
_JOBS_LOCK = threading.Lock()

PLAY = "https://play.google.com/store/search?c=apps&q="
#: (label, how the search words are written)
SEARCHES = (("F-Droid", "site:f-droid.org/packages {what}"),
            ("GitHub", "site:github.com android app {what}"),
            ("Web", "best android app {what}"))
PER_SOURCE = 3
MAX_WHAT = 200

_LEAD = re.compile(r"^(?:(?:hey |ok |okay )?atlas[, ]+)?(?:please |can you |could you |would you )*",
                   re.I)
_WANT = re.compile(
    r"(?:find(?: me)?|look for|search for|is there|are there|do you know(?: of)?|recommend(?: me)?|"
    r"i need|i want|get me)"
    r" (?:an?|any|some)?\s*(?:good |free |open[- ]source )?(?:android |phone |mobile )?apps?"
    r"(?: on (?:my|the) phone)?"
    r" (?P<what>(?:that|which|to|for|where|so|with|like|who)\b.+)", re.I)
#: "find me a bird song app" - the thing named before the word "app".
_NAMED = re.compile(r"(?:find(?: me)?|look for|recommend(?: me)?) (?:an?|any)\s+"
                    r"(?P<what>(?:\w[\w'-]* ){1,6}?)(?:android )?apps?"
                    r"(?P<more> (?:that|which|with|for)\b.+)?", re.I)
_STOP = frozenset("""a an and any app apps are be better can could do does for free from get good
have i in is it its let lets like make me my need of on or phone so that the their them
there these this to use want which who will with without your android mobile some something
open source""".split())


def parse(text) -> Optional[str]:
    """What the app should do, from the owner's sentence, or None."""
    s = " ".join(str(text or "").replace("\u2019", "'").split()).strip(" .!?")
    s = _LEAD.sub("", s).strip(" .!?")
    if not s or len(s) > MAX_WHAT + 80 or not re.search(r"(?i)\bapps?\b", s):
        return None
    m = _WANT.fullmatch(s)
    if m:
        what = m.group("what")
    else:
        m = _NAMED.fullmatch(s)
        if not m:
            return None
        named = m.group("what").strip()
        if named.lower() in ("new", "the", "that", "this", "other", "web", "my"):
            return None
        what = named + (m.group("more") or "")
    what = re.sub(r"(?i)^(?:that|which|to|for|where|so (?:that )?(?:i can )?|who) ", "", what.strip())
    what = re.sub(r"(?i)^(?:i can |it can |lets me |can )", "", what).strip(" .!?")
    return what[:MAX_WHAT] or None


def wanted_words(what: str) -> list:
    out = []
    for w in re.findall(r"[a-z][a-z'-]{2,}", what.lower()):
        if w not in _STOP and w not in out:
            out.append(w)
    return out[:8]


def _mentions(text: str, word: str) -> bool:
    stem = re.sub(r"(?:ing|ers?|es|s)$", "", word) or word
    return stem[:max(3, len(stem))] in text


def lacks(row: dict, words: list) -> list:
    text = f"{row.get('title', '')} {row.get('snippet', '')}".lower()
    return [w for w in words if not _mentions(text, w)]


def _title(row: dict, source: str) -> str:
    title = str(row.get("title") or "").strip()
    if source == "F-Droid":
        title = re.split(r"\s+[|\u2013-]\s+F-Droid", title)[0]
    if source == "GitHub":
        title = re.sub(r"(?i)^github - ", "", title).split(":")[0]
    return _plain(title or str(row.get("url") or ""))[:90]


def _plain(title: str) -> str:
    """A web page's title as plain words. It is written by that page, and it
    goes inside a markdown link: a title holding "](https://elsewhere)" would
    show a trusted-looking link that opens somewhere else."""
    title = re.sub(r"(?i)\b(?:https?://|www\.)\S*", "", title)
    title = re.sub(r"[\[\]()<>`*]", "", title)
    return " ".join(title.split()) or "(no name)"


def _link(url: str) -> str:
    """The address with the characters that would end a markdown link early
    written as %xx, so the link opens exactly this address."""
    return "".join(f"%{ord(c):02X}" if c in "()[]<>`\"" or c.isspace() else c for c in url)


def _fits(row: dict, source: str) -> bool:
    url = str(row.get("url") or "")
    if not url.startswith("https://") and not url.startswith("http://"):
        return False
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    if source == "F-Droid":
        return host == "f-droid.org" and "/packages/" in u.path
    if source == "GitHub":
        return host == "github.com" and len([p for p in u.path.split("/") if p]) == 2
    return host not in ("f-droid.org", "github.com")


def _settings_default() -> dict:
    import jarvis_search as S
    return S.settings()


def _plan_default(query: str, s: dict):
    import jarvis_search as S
    return S.plan(query, s=s)


def _search_default(plan) -> dict:
    import jarvis_search as S
    return S.run(plan, approved=True)


def _offline_default() -> bool:
    try:
        import jarvis_offline
    except ImportError:
        return False
    return jarvis_offline.on()


def _gate_default(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def queries(what: str) -> list:
    """The three sets of search words, one per source, in SEARCHES' order."""
    return [form.format(what=what) for _source, form in SEARCHES]


def card(plan, words: list) -> str:
    """The card: all three sets of words in full, and where they go. `words`
    are the planned ones, so what is shown is what is sent."""
    name = plan.label
    lines = [f"Search the web with {name} three times, to find apps?", ""]
    lines += [f"    \u201c{q}\u201d" for q in words]
    lines.append("")
    if plan.provider == "searxng":
        lines.append(f"What leaves this PC: these three sets of words, and nothing else, to your "
                     f"SearXNG at {plan.searxng_url}, which asks several search engines for you. "
                     f"Those engines see the words and your internet address.")
    elif plan.provider == "duckduckgo":
        lines.append(f"What leaves this PC: these three sets of words, and nothing else, to "
                     f"DuckDuckGo ({plan.host}). DuckDuckGo sees them and your internet address.")
    else:
        lines.append(f"What leaves this PC: these three sets of words, to {name} "
                     f"({plan.host}), with your {name} key - so {name} knows the searches are "
                     f"yours.")
    lines += ["", "What comes back (titles, links and short descriptions) is read as outside "
                  "text, like a web page.",
              "", "If you say no: nothing is searched."]
    return "\n".join(lines)


def find(what: str, *, search: Callable) -> tuple:
    """(rows by source, the first failure's words or ""). `search` sends one
    of `queries(what)`, after the card's yes."""
    found, why, seen = [], "", set()
    for source, form in SEARCHES:
        out = search(form.format(what=what))
        if not out.get("ok"):
            if out.get("state") == "no_results":
                continue
            why = str(out.get("error") or "The search did not work.")
            break
        kept = 0
        for row in out.get("results") or []:
            url = str(row.get("url") or "")
            if url in seen or not _fits(row, source):
                continue
            seen.add(url)
            found.append((source, row))
            kept += 1
            if kept >= PER_SOURCE:
                break
    return found, why


def report(what: str, found: list) -> str:
    words = wanted_words(what)
    lines = []
    last = None
    for source, row in found:
        if source != last:
            lines.append(f"\n{source}:")
            last = source
        miss = lacks(row, words)
        note = (f" Its description doesn't mention: {', '.join(miss)}." if miss
                else " Its description mentions what you asked for.") if words else ""
        lines.append(f"- [{_title(row, source)}]({_link(str(row['url']))}).{note}")
    head = (f"Apps for \"{what}\":" if found else NOTHING_SAID)
    play = PLAY + urllib.parse.quote(what)
    tail = (f"\n\nGoogle Play: [search it]({play}), or say \"search the play store for "
            f"{what}\" on your phone.\nIf none fits, say \"build me one\": my app builder "
            "makes simple apps (one web page, or a few screens). I won't install anything.")
    return head + "\n".join(lines) + tail


def _asked(what: str, text: str, gate: Callable, search: Callable) -> tuple:
    """Raise the card and, on a person's yes, search. ((reply, read_outside),
    whether it is worth keeping: only something the owner said yes to is)."""
    try:
        v = gate(ACTION, {"text": text}, text)
    except Exception:                                      # noqa: BLE001 - no card, no search
        return (NO_GATE_SAID, False), False
    tier = getattr(v, "tier", None)
    if tier == "never":
        return (NEVER_SAID, False), False
    if tier != "ask":
        return (NO_CARD_SAID if tier in ("auto", "notify") else NO_GATE_SAID, False), False
    if getattr(v, "allowed", False) is not True or getattr(v, "outcome", None) != "approved":
        return (DECLINED_SAID, False), False
    found, why = find(what, search=search)
    if why and not found:
        return (why, False), True
    return (report(what, found), bool(found)), True


def _ask_and_search(what: str, text: str, gate: Callable, search: Callable,
                    wait_s: float) -> tuple:
    """One card per question at a time, on its own thread."""
    now = time.monotonic()
    with _JOBS_LOCK:
        for old in [k for k, j in _JOBS.items()
                    if j["done"].is_set() and now - j["at"] > KEEP_S]:
            del _JOBS[old]
        job = _JOBS.get(what)
        if job is not None:
            if not job["done"].is_set():
                return WAITING_SAID, False
            del _JOBS[what]                 # shown once; a new ask, a new card
            return job["reply"]
        job = _JOBS[what] = {"done": threading.Event(), "reply": None, "at": now}

    def work() -> None:
        reply, keep = (NO_GATE_SAID, False), False
        try:
            reply, keep = _asked(what, text, gate, search)
        finally:
            with _JOBS_LOCK:
                job["reply"], job["at"] = reply, time.monotonic()
                if not keep and _JOBS.get(what) is job:
                    del _JOBS[what]
                job["done"].set()

    threading.Thread(target=work, name="jarvis-app-finder-card", daemon=True).start()
    if not job["done"].wait(max(0.0, float(wait_s))):
        return WAITING_SAID, False
    with _JOBS_LOCK:
        if _JOBS.get(what) is job:
            del _JOBS[what]
    return job["reply"]


def answer(text, *, private: bool = False, search: Optional[Callable] = None,
           settings: Optional[Callable] = None, gate: Optional[Callable] = None,
           plan: Optional[Callable] = None, offline: Optional[Callable] = None,
           wait_s: float = WAIT_S) -> Optional[tuple]:
    """(reply, read_outside) for "find me an app ...", or None. Nothing is
    sent here: `search` runs only after the card's yes."""
    what = parse(text)
    if what is None:
        return None
    if private:
        return PRIVATE_SAID, False
    try:
        s = (settings or _settings_default)()
        if (offline or _offline_default)():
            return OFFLINE_SAID, False
        # Planned before the card: a secret in the words, search switched off
        # or no key is said now, and nobody is asked about a search that
        # could not be sent.
        plans = {q: (plan or _plan_default)(q, s) for q in queries(what)}
    except Exception:                                      # noqa: BLE001
        return None      # no web search on this PC: let the model answer
    for p in plans.values():
        if p.problem:
            return " ".join(x for x in (p.problem, getattr(p, "offer", "")) if x), False
    send = search or (lambda q: _search_default(plans[q]))
    return _ask_and_search(what, card(plans[queries(what)[0]],
                                      [plans[q].query for q in queries(what)]), gate or _gate_default,
                           send, wait_s)
