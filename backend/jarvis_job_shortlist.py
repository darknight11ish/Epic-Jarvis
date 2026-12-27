"""jarvis_job_shortlist.py - rank job postings against what you are looking for (2026-12-10).

TWO WAYS IN, BOTH OFF UNTIL THE OWNER PICKS (`[jobs] shortlist` in jarvis-framework.toml):
    "off"   (default) nothing here runs.
    "paste" the owner pastes postings; this ranks them and runs the "is this real" check on each.
            No network at all.
    "search" Atlas looks for jobs itself with the web search tool, ranks what it finds, and for
            each one the owner PICKS hands over to form prefill, which stops for the owner's
            approval; nothing is ever submitted without his tap. Only `search_queries` (the
            question-building) is here; the live search and the prefill are NOT connected, and
            this mode says so in plain words instead of pretending.
    "feeds" the same ranking over postings read from company career-page feeds the owner
            listed (Greenhouse, Lever, Ashby public JSON). The PARSERS and a host-locked
            fetcher are here and tested; NOTHING calls the fetcher yet, because reading a
            page must raise the usual approval card and that card is not wired. Until it is,
            "feeds" answers in plain words that it is not connected.

THE RULES IT KEEPS
    * Pure ranking: no model, no clock, no random. Same postings in, same list out.
    * Never says a job is "verified". Each line carries the job check's label
      ("no warning signs" is not a promise) and a danger label is listed as SKIP.
    * Words from a posting never become instructions: they are only counted.
    * No LinkedIn / Indeed / Glassdoor: their terms forbid automated browsing and can lock
      the owner's accounts, so those hosts are refused as feeds.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Optional
from urllib.parse import urlsplit

MODES = ("off", "paste", "feeds", "search")
MAX_POSTINGS = 20
MAX_POSTING_CHARS = 4000
MAX_SHOWN = 10

#: The only hosts a feed may be read from.
FEED_HOSTS = ("boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com")
REFUSED_HOSTS = ("linkedin.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com")

NOT_CONNECTED = ("Reading company career pages needs an approval card that is not connected yet, so "
                 "I have not fetched anything. Paste the postings instead: \"rank these jobs: ...\".")


SEARCH_NOT_CONNECTED = ("Searching for jobs on my own is switched on but not connected yet: it needs the web search "
                        "tool behind an approval card, and form prefill that stops for your tap. Until then, paste "
                        "postings with \"rank these jobs: ...\".")


def search_queries(profile: dict, place: str = "") -> list:
    """Web-search questions built ONLY from the job profile's roles and keywords (and a place the owner gave).

    Never includes the resume, name, email or any other personal detail: a search leaves this PC.
    Each query points at an employer's own career page, not at a job board.
    """
    roles = [str(r).strip() for r in (profile or {}).get("roles") or [] if str(r).strip()][:5]
    kws = [str(k).strip() for k in (profile or {}).get("keywords") or [] if str(k).strip()][:3]
    where = str(place or "").strip()[:60]
    out = []
    for r in roles:
        q = f'"{r}" jobs ' + " ".join(kws[:2]) + (f" {where}" if where else "")
        out.append((q + " careers apply -site:linkedin.com -site:indeed.com -site:glassdoor.com").replace("  ", " ").strip())
    return out


def mode(framework: Optional[dict] = None) -> str:
    """`[jobs] shortlist`: "off" (default), "paste" or "feeds". Anything else is "off"."""
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        raw = (framework.get("jobs") or {}).get("shortlist")
    except Exception:                               # noqa: BLE001 - fail closed
        return "off"
    v = str(raw if raw is not None else "").strip().lower()
    return v if v in MODES else "off"


OFF_MESSAGE = ("The job shortlist is switched off. Choose how it should work: under the "
               "`[jobs]` heading already in the settings file (never a second one), add "
               "`shortlist = \"paste\"` (you paste postings) or `shortlist = \"feeds\"` (company career "
               "pages).")


# ------------------------------------------------------------------ pasted list --

_SPLIT = re.compile(r"\n\s*(?:-{3,}|={3,}|\*{3,})\s*\n|\n{3,}")


def split_postings(text: str) -> list:
    """Cut a pasted block into postings at lines of --- or at two blank lines."""
    parts = [p.strip() for p in _SPLIT.split(str(text or "")) if p and p.strip()]
    return [p[:MAX_POSTING_CHARS] for p in parts[:MAX_POSTINGS]]


def _title(text: str) -> str:
    for line in text.splitlines():
        line = line.strip(" -*#\t")
        if line:
            return line[:90]
    return "(untitled)"


# ------------------------------------------------------------------- feed parsers --

def parse_feed(kind: str, raw: str) -> list:
    """Normalise one feed's JSON to [{title, company, location, url, text}]. Never raises."""
    try:
        data = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        out = []
        if kind == "greenhouse":
            for j in (data.get("jobs") if isinstance(data, dict) else []) or []:
                out.append({"title": j.get("title"), "location": (j.get("location") or {}).get("name"),
                            "url": j.get("absolute_url"), "text": ""})
        elif kind == "lever":
            for j in (data if isinstance(data, list) else []):
                cat = j.get("categories") or {}
                out.append({"title": j.get("text"), "location": cat.get("location"),
                            "url": j.get("hostedUrl"), "text": str(j.get("descriptionPlain") or "")})
        elif kind == "ashby":
            for j in (data.get("jobs") if isinstance(data, dict) else []) or []:
                out.append({"title": j.get("title"), "location": j.get("location"),
                            "url": j.get("jobUrl"), "text": str(j.get("descriptionPlain") or "")})
        else:
            return []
        clean = []
        for j in out:
            if isinstance(j, dict) and j.get("title"):
                clean.append({"title": str(j["title"])[:120], "location": str(j.get("location") or "")[:80],
                              "url": str(j.get("url") or "")[:300],
                              "text": str(j.get("text") or "")[:MAX_POSTING_CHARS]})
        return clean[:500]
    except Exception:                               # noqa: BLE001
        return []


def feed_kind_and_url(link: str) -> Optional[tuple]:
    """Turn a career-page link the owner pasted into (kind, api_url), or None if it is not one of the three."""
    try:
        u = urlsplit(str(link or "").strip())
        host, parts = (u.hostname or "").lower(), [p for p in u.path.split("/") if p]
        if u.scheme != "https" or not parts:
            return None
        if host in ("boards.greenhouse.io", "job-boards.greenhouse.io"):
            return "greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{parts[0]}/jobs"
        if host == "jobs.lever.co":
            return "lever", f"https://api.lever.co/v0/postings/{parts[0]}?mode=json"
        if host == "jobs.ashbyhq.com":
            return "ashby", f"https://api.ashbyhq.com/posting-api/job-board/{parts[0]}"
    except Exception:                               # noqa: BLE001
        return None
    return None


def fetch_feed(link: str, get: Callable[[str], str]) -> list:
    """Read one feed through `get(url) -> text`. Host-locked. NOT CALLED by anything yet (see module note)."""
    got = feed_kind_and_url(link)
    if got is None:
        return []
    kind, api = got
    if (urlsplit(api).hostname or "") not in FEED_HOSTS:
        return []
    return parse_feed(kind, get(api))


# ---------------------------------------------------------------------- ranking --

def _hit(term: str, text: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(term.lower()) + r"(?![A-Za-z0-9])", text.lower()))


def rank(postings: list, profile: dict) -> list:
    """Score each posting ({"title","text","url"?}) against the profile; returns a sorted list.

    Each result: {"title", "score", "why": [...], "skip": bool, "label": job-check label, "url"}.
    Avoided words drop a posting to the bottom with the word named. A "danger" check is a skip.
    """
    roles = [t for t in (profile or {}).get("roles") or []]
    kws = [t for t in (profile or {}).get("keywords") or []]
    avoid = [t for t in (profile or {}).get("avoid") or []]
    try:
        import jarvis_job_check as JC
    except Exception:                               # noqa: BLE001
        JC = None
    seen, out = set(), []
    for p in postings or []:
        title = str(p.get("title") or _title(str(p.get("text") or "")))
        text = str(p.get("text") or "")
        key = (str(p.get("url") or "").lower() or title.lower())
        if key in seen:
            continue
        seen.add(key)
        score, why = 0, []
        for r in roles:
            if _hit(r, title):
                score += 3
                why.append(f"title matches \"{r}\"")
            elif _hit(r, text):
                score += 1
                why.append(f"mentions \"{r}\"")
        for k in kws:
            if _hit(k, title + "\n" + text):
                score += 1
                why.append(f"mentions \"{k}\"")
        skip = False
        for a in avoid:
            if _hit(a, title + "\n" + text):
                skip = True
                why.append(f"contains \"{a}\", which you said to avoid")
        label = "unchecked"
        if JC is not None:
            label = JC.check(title + "\n" + text + ("\n" + str(p.get("url") or "")))["label"]
            if label == "danger":
                skip = True
                why.append("the job check found a serious warning sign")
        out.append({"title": title, "score": score, "why": why[:4], "skip": skip, "label": label,
                    "url": str(p.get("url") or "")})
    out.sort(key=lambda r: (r["skip"], -r["score"], r["title"].lower()))
    return out


_LABEL_WORDS = {"no_signs": "no warning signs found (this proves nothing)", "caution": "check carefully",
                "danger": "serious warning signs", "nothing": "too little to check", "unchecked": "not checked"}


def render(ranked: list) -> str:
    if not ranked:
        return "I found no postings to rank. Paste them after the colon, with a line of --- between each."
    lines = [f"Here is your shortlist ({len(ranked)} posting{'s' if len(ranked) != 1 else ''}), best first:"]
    for i, r in enumerate(ranked[:MAX_SHOWN], 1):
        tag = "SKIP - " if r["skip"] else ""
        lines.append(f"{i}. {tag}{r['title']} [{_LABEL_WORDS.get(r['label'], r['label'])}]")
        if r["why"]:
            lines.append("   " + "; ".join(r["why"]))
    if len(ranked) > MAX_SHOWN:
        lines.append(f"...and {len(ranked) - MAX_SHOWN} more.")
    lines.append("I have not opened any link or applied to anything. Say \"track job: <role> at <company>\" to follow one.")
    return "\n".join(lines)
