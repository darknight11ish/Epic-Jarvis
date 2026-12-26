""""Find me an app": one search of F-Droid, GitHub and the web.

THE OWNER'S PICK (2026-12-26, "build everything"): one "find me an app"
search that checks F-Droid (a store of free, open source apps), GitHub and the
web, lists the closest matches and what each one lacks, says whether the app
builder could make it instead, and opens Google Play's search on the phone
(Google Play has no search other programs may use). Atlas never installs
anything.

It goes through the owner's own web search (jarvis_search.py), so it uses the
search he chose, obeys its on/off switch, offline mode and "ask before every
web search", and reaches no new website itself. Only the words he typed or
said are searched; plain code writes the answer - no model reads the results.
The answer quotes web pages, so the chat is recorded as having read outside
text.

"What each lacks" is only what a result's own short description does not
mention - said that way, because a description is not the app.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Callable, Optional

PRIVATE_SAID = "This is a private chat, so I didn't search anything."
ASK_FIRST_SAID = ("\"Ask before every web search\" is on, so I didn't search. Ask "
                  "\"search the web for an app: {what}\" and you'll get the card first.")
NOTHING_SAID = "I didn't find an app for that."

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


def _search_default(query: str) -> dict:
    import jarvis_search as S
    return S.run(S.plan(query), approved=True)


def _settings_default() -> dict:
    import jarvis_search as S
    return S.settings()


def find(what: str, *, search: Optional[Callable] = None) -> tuple:
    """(rows by source, the first failure's words or "")."""
    found, why, seen = [], "", set()
    for source, form in SEARCHES:
        out = (search or _search_default)(form.format(what=what))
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


def answer(text, *, private: bool = False, search: Optional[Callable] = None,
           settings: Optional[Callable] = None) -> Optional[tuple]:
    """(reply, read_outside) for "find me an app ...", or None."""
    what = parse(text)
    if what is None:
        return None
    if private:
        return PRIVATE_SAID, False
    try:
        s = (settings or _settings_default)()
    except Exception:                                      # noqa: BLE001
        return None      # no web search on this PC: let the model answer
    if s.get("ask_every_time"):
        return ASK_FIRST_SAID.format(what=what), False
    found, why = find(what, search=search)
    if why and not found:
        return why, False
    return report(what, found), bool(found)
