"""jarvis_overnight.py - overnight research: ask tonight, read the answer in the morning.

NEW MODULE, shipped whole (2026-12-15). The owner asked: "How about overnight tasks
through Atlas?" - "tonight, research the best budget 4K monitors", and the answer is
waiting in the morning.

WHAT IT IS BUILT FROM - nothing new underneath
  * The Long Fuse job queue (jarvis_jobs.py) runs the work: a job body registered by
    name (`overnight_research`), ticked by the one heartbeat that already exists,
    its capability frozen on the row when it is created, its result held on the row
    until someone reads it. This module adds a body, not a queue.
  * The owner's own web search provider (jarvis_search.plan / run), so the web
    search switch, the password/key check and "no silent fallback" are the same as
    in a chat. SearXNG on this PC is the default provider.
  * The report writer of deep research (jarvis_deep_research.write_report), on the
    everyday LOCAL model (loopback only). Every point must quote the words it came
    from, and a quote that is not there is dropped - the same check, reused.

WHAT HAPPENS, IN PLAIN WORDS
    1. "Tonight, research X" / "overnight: X" / "by morning, find out X". Nothing
       leaves the PC and no model is asked: the search words are worked out by
       plain code from the question itself (the question, a shorter keyword form,
       and that form with this year) - never from memory, email, files or chat.
    2. ONE approval card (`overnight_research`, tier "ask") names the question, every
       set of search words in full, the provider, and that it runs tonight. Nothing
       is queued before the yes; a no, or no answer, queues nothing.
    3. The yes creates the job, due at RUN_AT (22:30 by default - at least an hour
       before the standby schedule's start, see below), with exactly one capability
       frozen on it: this action. That frozen set is the owner's yes, which is the
       queue's own rule for work that runs while nobody is there.
    4. At the next heartbeat after that time the job runs the approved searches,
       keeps each result's title, address and short description (NO page is opened),
       and asks the local model for a short answer with numbered sources.
    5. In the morning the briefing has an "Overnight results" part (counts and
       titles), and "what did you find overnight" / "read overnight result 1" in
       chat show the answers. Nothing is ever spoken: a job has no voice path.

WHY IT RUNS BEFORE STANDBY (decisions.d/2026-12-15-overnight-research-timing.md)
The standby schedule (jarvis_standby_schedule.py) unloads every model from 01:00 to
07:00 so the graphics card is free. Waking a model inside that window for a job
would break that promise, so the job is due at 22:30, or an hour before the
standby schedule's own start if that is earlier. A job asked for after that time
(or inside the window) runs at the next heartbeat. If Atlas is on Standby when it
runs, the searches still run (they need no model) and the answer is written the
first time the owner asks to read it - the model loads then, for a person who is
there, exactly as a question on Standby already does.

WHAT IT NEVER DOES
  * Never searches anything the card did not print. A provider changed since the
    card is refused at run time, not quietly used.
  * Never reads the owner's email, files, notes, memory or GitHub. A question about
    "my email" or "my GitHub issues" is refused at once, plainly: this is web
    research only.
  * Never runs while Lockdown is on, and never queues from a private chat.
  * Never speaks or pushes at night. A phone may show the queue's ordinary
    "job finished" notice; the words of the answer stay on this PC until asked for.

WHAT A RESTART LOSES
A card that is still waiting when Atlas restarts is gone, and so is the question it
carried (it was never queued). A queued job survives a restart - it is a row in
jobs.db. Which answers were already read, and an answer written at read time, are
kept in `overnight.json` beside jobs.db.

    python3 -B test_overnight.py
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

#: The job body's name and the gate action of its ONE card (tier "ask").
HANDLER = "overnight_research"
ACTION = "overnight_research"

#: When the work runs, local time, unless the standby schedule starts earlier.
RUN_AT = (22, 30)
#: How long before the standby schedule's start the work must be due.
BEFORE_STANDBY_MIN = 60
#: The earliest it is moved to, however early standby starts.
EARLIEST_RUN = (18, 0)
#: When the night ends if there is no standby schedule to say so.
MORNING_DEFAULT = (7, 0)

MAX_QUESTION = 300
MAX_QUERIES = 3
MAX_SOURCES = 6
SNIPPET_CHARS = 600
#: Questions waiting at once (cards and queued jobs together). Several may queue;
#: a ceiling keeps one sentence repeated in a loop from filling the night.
MAX_QUEUED = 5
#: How long a result stays in "what did you find overnight".
KEEP_DAYS = 3
#: How many results the briefing names.
BRIEF_ITEMS = 5

#: Search words that are filler, dropped for the shorter keyword search.
_FILLER = frozenset("""
a an the of for to in on at by and or is are was were be what which who whom whose how why
when where do does did can could should would will i me my we our you your it its this that
these those there find out about please research look into up tell best good some any
""".split())

#: The owner's OWN data: overnight research only searches the web, so a question
#: about these is refused rather than turned into a web search of their words.
_OWN_DATA = re.compile(
    r"\b(?:my|our)\s+(?:open\s+|unread\s+|new\s+|latest\s+|recent\s+)?(?:e-?mails?|inbox|mail|"
    r"files?|folders?|documents?|docs|notes?|calendar|meetings?|github|git\s*hub|issues?|"
    r"pull\s+requests?|prs?|repos?|repositories|messages?|texts?|memory|memories|photos?|"
    r"contacts?|passwords?|accounts?|chats?|conversations?)\b", re.I)

OWN_DATA_SAID = ("Overnight research only searches the web, so nothing was queued. Your own "
                 "email, files, notes, calendar, GitHub and memory stay on this PC and are not "
                 "part of it yet. Ask me about those directly instead.")

# Test seams. Each is None in production, where the real module is used.
_DEPS: dict = {"plan": None, "search": None, "model": None, "gate": None, "tier": None,
               "standby_rule": None, "on_standby": None, "lockdown": None, "stopped": None,
               "heartbeat_on": None, "state_path": None}

_LOCK = threading.RLock()
#: Cards still waiting for an answer: token -> {"question", "queries", "asked",
#: "due", "cancelled"}. In memory only (see "WHAT A RESTART LOSES").
_ASKING: dict = {}


# --------------------------------------------------------------------------
#   The question and its search words - plain code, no model
# --------------------------------------------------------------------------

def clean_question(question) -> str:
    q = "".join(ch if ch.isprintable() else " " for ch in str(question or ""))
    return " ".join(q.split()).strip(" .!?")


def plan_queries(question: str, year: Optional[int] = None) -> list:
    """Up to MAX_QUERIES sets of search words, every word taken from the question.

    The question as said; the same with filler dropped; and that with this year
    added when the question names no year (product and price questions go stale).
    Deterministic, so the card can print them before anything runs.
    """
    q = clean_question(question)[:120]
    if not q:
        return []
    out = [q]
    words = [w for w in re.findall(r"[\w'+#.-]+", q) if w.lower() not in _FILLER]
    short = " ".join(words)[:120]
    if short and short.lower() != q.lower() and len(words) >= 2:
        out.append(short)
    base = short if short and len(words) >= 2 else q
    if not re.search(r"\b(?:19|20)\d\d\b", q):
        yr = int(year or time.localtime().tm_year)
        dated = f"{base} {yr}"[:120]
        if dated.lower() not in (x.lower() for x in out):
            out.append(dated)
    return out[:MAX_QUERIES]


# --------------------------------------------------------------------------
#   When it runs
# --------------------------------------------------------------------------

def _hhmm(text, default: tuple) -> tuple:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(text or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return default
    return int(m.group(1)), int(m.group(2))


def _standby_rule() -> Optional[dict]:
    """The standby schedule's window ({"at", "until"}), or None when there is none."""
    fn = _DEPS.get("standby_rule")
    if fn is not None:
        return fn()
    try:
        import jarvis_schedule as S
        sched = S.get()
        for jid in sched.jobs_of("standby"):
            job = sched.job(jid) or {}
            rule = job.get("rule")
            if isinstance(rule, dict) and rule.get("at"):
                return rule
    except Exception:                                    # noqa: BLE001 - no schedule: defaults
        return None
    return None


def run_minute(rule: Optional[dict]) -> int:
    """Minutes after midnight the work is due: RUN_AT, or BEFORE_STANDBY_MIN before
    the standby start when that is earlier, never before EARLIEST_RUN."""
    run = RUN_AT[0] * 60 + RUN_AT[1]
    if rule and rule.get("at"):
        h, m = _hhmm(rule.get("at"), (1, 0))
        start = h * 60 + m
        if start < 12 * 60:                     # an after-midnight start belongs to tonight
            start += 24 * 60
        run = min(run, start - BEFORE_STANDBY_MIN)
    return max(run, EARLIEST_RUN[0] * 60 + EARLIEST_RUN[1])


def due_time(now: float, rule: Optional[dict] = None) -> tuple:
    """(epoch it is due, True when that is "now" - the evening time has passed)."""
    run = run_minute(rule)
    mh, mm = _hhmm((rule or {}).get("until"), MORNING_DEFAULT)
    lt = time.localtime(now)
    t = lt.tm_hour * 60 + lt.tm_min
    if t < mh * 60 + mm or t >= run:
        return now, True                        # already night: the next heartbeat
    try:
        import jarvis_schedule as S
        due = S.wall_to_epoch(lt.tm_year, lt.tm_mon, lt.tm_mday, run // 60, run % 60)
    except Exception:                                    # noqa: BLE001
        due = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, run // 60, run % 60, 0, 0, 0, -1))
    return float(due), False


def _clock(t: float) -> str:
    try:
        import jarvis_schedule as S
        return S.clock(t)
    except Exception:                                    # noqa: BLE001
        return time.strftime("%H:%M", time.localtime(t))


def when_words(due: float, now_run: bool) -> str:
    if now_run:
        return "tonight, at the next background check (within about half an hour)"
    return f"tonight at about {_clock(due)}"


# --------------------------------------------------------------------------
#   The stops
# --------------------------------------------------------------------------

def _stopped() -> str:
    """'' unless Lockdown is on or this conversation is private (deep research's rule)."""
    fn = _DEPS.get("stopped")
    if fn is not None:
        return fn()
    try:
        import jarvis_deep_research as DR
        return DR._stopped()
    except Exception:                                    # noqa: BLE001 - unreadable counts as on
        return "the private-chat latch could not be read"


def _lockdown() -> bool:
    fn = _DEPS.get("lockdown")
    if fn is not None:
        return bool(fn())
    try:
        import jarvis_asks_first as AF
        return bool(AF.lockdown_on())
    except ImportError:
        return False
    except Exception:                                    # noqa: BLE001 - anything odd reads as on
        return True


def _heartbeat_on() -> bool:
    """Whether anything will tick the queue tonight: `[initiative] enabled`."""
    fn = _DEPS.get("heartbeat_on")
    if fn is not None:
        return bool(fn())
    try:
        import jarvis_framework as fw
        sec = (fw.load_framework() or {}).get("initiative") or {}
        return sec.get("enabled", True) is not False
    except Exception:                                    # noqa: BLE001
        return True


def _on_standby() -> bool:
    fn = _DEPS.get("on_standby")
    if fn is not None:
        return bool(fn())
    try:
        import jarvis_power
        return str(jarvis_power.current()) == "standby"
    except Exception:                                    # noqa: BLE001 - unknown: let it write
        return False


def _tier() -> str:
    fn = _DEPS.get("tier")
    if fn is not None:
        return str(fn())
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(ACTION))
    except Exception as exc:                             # noqa: BLE001
        return f"unreadable ({type(exc).__name__})"


# --------------------------------------------------------------------------
#   The one card
# --------------------------------------------------------------------------

def card_text(question: str, queries: list, provider: str, host: str, when: str) -> str:
    """The card. The question and the search words come FIRST (the gate keeps only
    the first 500 characters)."""
    words = " ; ".join(f"{i}) “{w}”" for i, w in enumerate(queries, 1))
    where = f"{provider} ({host})" if host else provider
    return (f"Research this overnight? “{question}”. Searches: {words} . Sent to {where}, "
            f"{when}. Atlas reads only the results' titles and short descriptions - no page is "
            "opened - and the AI model on this PC writes a short answer for the morning. Only these "
            "search words leave this PC: no memory, email, files or chat. Nothing is queued if you say no.")


def _ask(detail: dict, prompt: str) -> dict:
    """The approval gate, asked once. Only a person's yes on an "ask" card counts:
    a tier of "auto" or "notify" is refused, never taken as a yes (rule 4)."""
    tier = _tier()
    if tier != "ask":
        return {"allowed": False, "why": f"its approval setting must be \"ask\" (it reads {tier})"}
    gate = _DEPS.get("gate")
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)    # noqa: E731
        v = gate(ACTION, detail, prompt)
    except Exception as exc:                             # noqa: BLE001 - a gate that cannot answer is a no
        return {"allowed": False, "why": f"the approval gate could not answer ({type(exc).__name__})"}
    get = (lambda k, d=None: v.get(k, d)) if isinstance(v, dict) else (lambda k, d=None: getattr(v, k, d))
    allowed = get("allowed", False) is True
    if allowed and get("tier", None) != "ask":
        # Allowed on "auto" or "notify", or by a verdict that does not say, is not a
        # person saying yes on a card (the scheduler's own rule for its cards).
        return {"allowed": False, "why": "the card was not answered by a person"}
    return {"allowed": allowed, "why": str(get("reason", "") or "")}


# --------------------------------------------------------------------------
#   Queueing from chat
# --------------------------------------------------------------------------

def _search_mod():
    import jarvis_search as JS
    return JS


def _plan(words):
    fn = _DEPS.get("plan")
    if fn is not None:
        return fn(words)
    return _search_mod().plan(words)


def _provider_name(p) -> str:
    try:
        return _search_mod().name(p.provider)
    except Exception:                                    # noqa: BLE001
        return str(getattr(p, "label", "") or getattr(p, "provider", "") or "your web search")


def queue(question, *, now: Optional[float] = None, spawn: bool = True) -> str:
    """What to say when the owner asks for overnight research. Raises the ONE card on
    a thread of its own; nothing is queued before the yes."""
    now = time.time() if now is None else now
    q = clean_question(question)
    if len(q) < 3:
        return ("Tell me what to research overnight, for example \"tonight, research the best "
                "budget 4K monitors\".")
    if len(q) > MAX_QUESTION:
        return f"That question is longer than {MAX_QUESTION} characters. Ask it in fewer words."
    if _OWN_DATA.search(q):
        return OWN_DATA_SAID
    stop = _stopped()
    if stop:
        return f"Nothing was queued: {stop}."
    if not _heartbeat_on():
        return ("Nothing was queued: the background heartbeat is switched off ([initiative] enabled "
                "in the settings file), so a job queued now would never run.")
    waiting = queued(now)
    if len(waiting) >= MAX_QUEUED:
        return (f"There are already {len(waiting)} questions waiting for tonight, which is the most "
                "I keep at once. Say \"what's queued for tonight\" to see them, or cancel one first.")
    if any(w["question"].lower() == q.lower() for w in waiting):
        return "That question is already waiting for tonight. Say \"what's queued for tonight\" to see it."
    queries = plan_queries(q)
    plans = []
    for words in queries:
        p = _plan(words)
        if getattr(p, "problem", ""):
            if getattr(p, "state", "") not in ("empty", "secret"):
                offer = getattr(p, "offer", "") or ""
                return f"Nothing was queued: {p.problem}" + (f" {offer}" if offer else "")
            continue
        plans.append(p)
    if not plans:
        return ("Nothing was queued: none of the search words could be sent (too long, or they "
                "looked like they held a password or key).")
    due, now_run = due_time(now, _standby_rule())
    when = when_words(due, now_run)
    provider = getattr(plans[0], "provider", "") or ""
    text = card_text(q, [p.query for p in plans], _provider_name(plans[0]),
                     getattr(plans[0], "host", "") or "", when)
    token = uuid.uuid4().hex[:10]
    entry = {"token": token, "question": q, "queries": [p.query for p in plans],
             "provider": provider, "searxng_url": getattr(plans[0], "searxng_url", "") or "",
             "asked": now, "due": due, "cancelled": False}
    with _LOCK:
        _ASKING[token] = entry
    work = lambda: _decide(token, text)                  # noqa: E731
    if spawn:
        threading.Thread(target=work, name="atlas-overnight-card", daemon=True).start()
    else:
        work()
    return (f"I've put one approval card in front of you for “{q}”. It shows the {len(plans)} "
            f"search(es) I would run {when}. Nothing is queued until you approve it. In the morning, "
            "say \"what did you find overnight\".")


def _decide(token: str, text: str) -> None:
    """Ask the card; on a yes create the job with the one capability frozen on it."""
    with _LOCK:
        entry = dict(_ASKING.get(token) or {})
    if not entry:
        return
    detail = {"question": entry["question"], "queries": list(entry["queries"]),
              "provider": entry["provider"], "when": entry["due"], "leaves_this_pc": True}
    v = _ask(detail, text)
    with _LOCK:
        cur = _ASKING.pop(token, None)
    if not v["allowed"] or cur is None or cur.get("cancelled"):
        _audit("overnight.card", {"outcome": "approved_but_cancelled" if (v["allowed"] and cur)
                                  else "not_approved"})
        return
    try:
        import jarvis_jobs as J
        register_job()
        J.create(HANDLER,
                 params={"question": entry["question"], "queries": entry["queries"],
                         "provider": entry["provider"], "searxng_url": entry["searxng_url"],
                         "approved_at": time.time()},
                 label="Overnight research: " + entry["question"][:160],
                 caps=[ACTION], when=entry["due"])
        _audit("overnight.card", {"outcome": "approved"})
    except Exception as exc:                             # noqa: BLE001
        _audit("overnight.queue_failed", {"why": type(exc).__name__})


def _audit(event: str, detail: dict) -> None:
    """Shape only - never the question, the search words or a result."""
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:                                    # noqa: BLE001
        pass


# --------------------------------------------------------------------------
#   The job body - runs at night, unattended, inside its frozen capability
# --------------------------------------------------------------------------

def _search(p) -> dict:
    fn = _DEPS.get("search")
    if fn is not None:
        return fn(p)
    return _search_mod().run(p, approved=True)


def _model():
    return _DEPS.get("model")


def _sources_from(results: list) -> list:
    """Titles, addresses and short descriptions, one per address, at most MAX_SOURCES."""
    out, seen = [], set()
    for r in results:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or "").strip()[:400]
        if not url.startswith(("https://", "http://")) or url in seen:
            continue
        seen.add(url)
        title = " ".join(str(r.get("title") or "").split())[:160]
        text = " ".join(str(r.get("snippet") or "").split())[:SNIPPET_CHARS] or title
        if not text:
            continue
        out.append({"url": url, "title": title, "text": text})
        if len(out) >= MAX_SOURCES:
            break
    return out


def write_answer(question: str, sources: list) -> Optional[dict]:
    """Deep research's checked report, written by the local model from the snippets.
    None when the model could not write one."""
    try:
        import jarvis_deep_research as DR
        rep = DR.write_report(question, sources, _model())
    except Exception:                                    # noqa: BLE001
        return None
    return rep if isinstance(rep, dict) and rep.get("ok") else None


def run_job(ctx, params: dict) -> dict:
    """The body. Everything it may do was decided on the card; the frozen capability
    is checked first, and nothing outside the printed search words is sent."""
    ctx.require(ACTION)
    params = params or {}
    q = clean_question(params.get("question"))
    queries = [str(w)[:120] for w in (params.get("queries") or []) if str(w).strip()][:MAX_QUERIES]
    base = {"ok": False, "question": q, "queries": queries, "sources": [], "report": None,
            "searched_at": time.time()}
    if not q or not queries or not params.get("approved_at"):
        return dict(base, note="This job has no approved question, so nothing was searched.")
    if _lockdown():
        return dict(base, note="Lockdown was on when it was time to run, so nothing was searched.")
    results, problems, ran = [], [], 0
    for i, words in enumerate(queries):
        ctx.progress(i / (len(queries) + 1), note=f"search {i + 1} of {len(queries)}")
        p = _plan(words)
        if getattr(p, "problem", ""):
            problems.append(str(p.problem))
            continue
        if (getattr(p, "provider", "") or "") != (params.get("provider") or "") or (
                getattr(p, "provider", "") == "searxng"
                and (getattr(p, "searxng_url", "") or "") != (params.get("searxng_url") or "")):
            problems.append("The web search settings changed after you approved this, so the "
                            "searches were not sent.")
            break
        out = _search(p) or {}
        if out.get("ok"):
            ran += 1
            results += list(out.get("results") or [])
        elif out.get("state") != "no_results":
            problems.append(str(out.get("error") or "A search did not work."))
    sources = _sources_from(results)
    if not sources:
        note = problems[0] if problems else "The searches found nothing."
        return dict(base, note=note, searched=ran)
    report = None
    if not _on_standby():
        ctx.progress(len(queries) / (len(queries) + 1), note="writing")
        report = write_answer(q, sources)
    return dict(base, ok=True, sources=sources, report=report, searched=ran,
                problems=problems[:3], written_at=time.time() if report else None)


_REGISTERED = False


def register_job() -> bool:
    """Make the body runnable by name. Called at start-up (jarvis_watch.register_job,
    the one start-up call jobs-routes.patch makes) and before a job is created.
    Registering starts nothing."""
    global _REGISTERED
    try:
        import jarvis_jobs as J
        J.register(HANDLER, run_job)
        _REGISTERED = True
        return True
    except Exception:                                    # noqa: BLE001
        return False


# --------------------------------------------------------------------------
#   What is waiting, and what was found
# --------------------------------------------------------------------------

def _jobs_mod():
    import jarvis_jobs as J
    return J


def queued(now: Optional[float] = None) -> list:
    """Cards still waiting, then queued jobs, oldest card / soonest job first.
    Each: {"kind": "card"|"job", "question", "due", "id"}."""
    out = []
    with _LOCK:
        for e in sorted(_ASKING.values(), key=lambda x: x["asked"]):
            if not e.get("cancelled"):
                out.append({"kind": "card", "question": e["question"], "due": e["due"],
                            "id": e["token"]})
    try:
        J = _jobs_mod()
        rows = [r for r in J.jobs(limit=200)
                if r.get("handler") == HANDLER and r.get("state") in ("queued", "running",
                                                                     "waiting_approval")]
    except Exception:                                    # noqa: BLE001
        rows = []
    for r in sorted(rows, key=lambda x: (float(x.get("due") or 0), float(x.get("created") or 0))):
        out.append({"kind": "job", "question": clean_question((r.get("params") or {}).get("question")),
                    "due": float(r.get("due") or 0), "id": r["id"], "state": r.get("state")})
    return out


def queued_words(now: Optional[float] = None) -> str:
    now = time.time() if now is None else now
    items = queued(now)
    if not items:
        return ("Nothing is queued for tonight. Say \"tonight, research\" and your question to "
                "add one.")
    lines = [f"Queued for tonight ({len(items)}):"]
    for i, it in enumerate(items, 1):
        if it["kind"] == "card":
            how = "waiting for your yes on its approval card"
        elif it.get("state") == "running":
            how = "running now"
        elif it.get("state") == "waiting_approval":
            how = "waiting for your answer on a card"
        elif it["due"] <= now:
            how = "runs at the next background check"
        else:
            how = f"runs at about {_clock(it['due'])}"
        lines.append(f"{i}. {it['question']} - {how}")
    lines.append("To drop one, say \"cancel tonight's job\" and its number.")
    return "\n".join(lines)


def cancel_words(n: int, now: Optional[float] = None) -> str:
    items = queued(now)
    if not 1 <= int(n) <= len(items):
        return (f"There is no tonight's job {n}. " + ("Nothing is queued for tonight." if not items
                else f"Say \"what's queued for tonight\" to see the {len(items)} that are."))
    it = items[int(n) - 1]
    if it["kind"] == "card":
        with _LOCK:
            e = _ASKING.get(it["id"])
            if e is not None:
                e["cancelled"] = True
        return (f"Cancelled: “{it['question']}”. Its card may still be showing; approving it now "
                "queues nothing.")
    try:
        ok = _jobs_mod().cancel(it["id"], by="chat")
    except Exception:                                    # noqa: BLE001
        ok = False
    if not ok:
        return f"“{it['question']}” could not be cancelled - it may have just finished."
    return f"Cancelled: “{it['question']}”. Nothing will be searched for it."


def _state_path() -> Path:
    p = _DEPS.get("state_path")
    if p is not None:
        return Path(p)
    return Path(_jobs_mod().DB_PATH).parent / "overnight.json"


def _load_state() -> dict:
    try:
        got = json.loads(_state_path().read_text(encoding="utf-8"))
        if isinstance(got, dict):
            got.setdefault("seen", {})
            got.setdefault("written", {})
            return got
    except Exception:                                    # noqa: BLE001 - missing or unreadable: start empty
        pass
    return {"seen": {}, "written": {}}


def _save_state(st: dict, keep_ids) -> None:
    keep = set(keep_ids)
    st = {"seen": {k: v for k, v in (st.get("seen") or {}).items() if k in keep},
          "written": {k: v for k, v in (st.get("written") or {}).items() if k in keep}}
    try:
        path = _state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st), encoding="utf-8")
        tmp.replace(path)
    except Exception:                                    # noqa: BLE001 - a lost mark only repeats a line
        pass


def results(now: Optional[float] = None) -> list:
    """Finished overnight research from the last KEEP_DAYS days, newest first."""
    now = time.time() if now is None else now
    try:
        rows = [r for r in _jobs_mod().jobs(limit=200)
                if r.get("handler") == HANDLER and r.get("state") in ("done", "failed")
                and float(r.get("finished") or 0) >= now - KEEP_DAYS * 86400]
    except Exception:                                    # noqa: BLE001
        return []
    rows.sort(key=lambda r: float(r.get("finished") or 0), reverse=True)
    st = _load_state()
    out = []
    for r in rows:
        res = r.get("result") if isinstance(r.get("result"), dict) else {}
        out.append({"id": r["id"], "state": r.get("state"),
                    "question": clean_question(res.get("question")
                                               or (r.get("params") or {}).get("question")),
                    "result": res, "error": r.get("error") or "",
                    "finished": float(r.get("finished") or 0),
                    "seen": r["id"] in st["seen"],
                    "report": st["written"].get(r["id"]) or res.get("report")})
    return out


def _first_line(item: dict) -> str:
    res = item["result"]
    if item["state"] != "done":
        return "could not finish"
    if not res.get("ok"):
        return " ".join(str(res.get("note") or "found nothing").split())[:160]
    rep = item.get("report") or {}
    if rep.get("summary"):
        return " ".join(str(rep["summary"]).split())[:200]
    if rep:
        return "the sources did not back up a short answer; the sources are listed"
    return "the answer is written when you open it"


def found_words(now: Optional[float] = None) -> tuple:
    """(what to say, whether outside text is in it). Marks every listed result read."""
    now = time.time() if now is None else now
    items = results(now)
    if not items:
        return ("Nothing came back from overnight research in the last few days. Say \"tonight, "
                "research\" and a question to queue one."), False
    new = sum(1 for it in items if not it["seen"])
    lines = [f"Overnight research ({len(items)}" + (f", {new} new" if new else "") + "):"]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. {it['question']} - {_first_line(it)}")
    lines.append("Say \"read overnight result\" and its number for the full answer and its sources.")
    st = _load_state()
    for it in items:
        st["seen"].setdefault(it["id"], now)
    _save_state(st, [it["id"] for it in items])
    return "\n".join(lines), any(it["result"].get("ok") for it in items)


def read_words(n: int, now: Optional[float] = None) -> tuple:
    """(the full answer, whether outside text is in it). Writes the answer now, on the
    local model, if the night could not (Atlas was on Standby)."""
    now = time.time() if now is None else now
    items = results(now)
    if not 1 <= int(n) <= len(items):
        return ((f"There is no overnight result {n}. " + ("Nothing came back from overnight "
                 "research in the last few days." if not items else
                 f"Say \"what did you find overnight\" to see the {len(items)} there are.")), False)
    it = items[int(n) - 1]
    st = _load_state()
    st["seen"].setdefault(it["id"], now)
    res = it["result"]
    if it["state"] != "done" or not res.get("ok"):
        _save_state(st, [x["id"] for x in items])
        why = res.get("note") or it["error"] or "it stopped with a problem"
        return f"Overnight research: {it['question']}\nIt did not finish: {' '.join(str(why).split())}", False
    sources = list(res.get("sources") or [])
    report = it.get("report")
    if not report:
        report = write_answer(it["question"], sources)
        if report:
            st["written"][it["id"]] = report
    _save_state(st, [x["id"] for x in items])
    return render(it["question"], sources, report, it["finished"]), True


def render(question: str, sources: list, report: Optional[dict], finished: float) -> str:
    """The answer in plain words. Never raises."""
    try:
        head = f"Overnight research: {question}"
        if report:
            import jarvis_deep_research as DR
            body = DR.render(question, sources, report).split("\n", 1)
            text = head + ("\n" + body[1] if len(body) > 1 else "")
        else:
            lines = [head, "", "I could not write a short answer (the AI model on this PC did not "
                     "answer). Here is what the searches found:", ""]
            for i, s in enumerate(sources, 1):
                lines.append(f"[{i}] {s.get('title') or 'Untitled'} - {s['url']}")
                lines.append(f"   {s.get('text') or ''}")
            text = "\n".join(lines)
        return (text + "\n- I read only the search results' short descriptions, not the pages "
                f"themselves. Searched at {_clock(finished)}.")
    except Exception:                                    # noqa: BLE001
        return f"Overnight research: {question}\nThe answer could not be put together."


def briefing_section(now: Optional[float] = None) -> Optional[dict]:
    """The morning briefing's "Overnight results" part: counts and the questions, never
    the answers' words. None when nothing new came back."""
    now = time.time() if now is None else now
    items = results(now)
    new = [it for it in items if not it["seen"]]
    if not new:
        return None
    done = sum(1 for it in new if it["state"] == "done" and it["result"].get("ok"))
    lines = []
    for i, it in enumerate(items, 1):
        if it["seen"] or len(lines) >= BRIEF_ITEMS:
            continue
        ok = it["state"] == "done" and it["result"].get("ok")
        lines.append(f"{i}. {it['question']}" + ("" if ok else " (did not finish)"))
    summary = (f"{done} of {len(new)} answer(s) ready from overnight research. "
               if len(new) != done else f"{done} answer(s) ready from overnight research. ")
    summary += "Say \"read overnight result 1\" to open one."
    return {"key": "overnight", "title": "Overnight results", "summary": summary, "items": lines}


# --------------------------------------------------------------------------
#   The chat door (jarvis_quick.py calls parse and handle)
# --------------------------------------------------------------------------

_WHEN = r"(?:tonight|overnight|over\s*night|by\s+(?:the\s+)?morning|by\s+tomorrow(?:\s+morning)?)"
_VERB = (r"(?:research|look\s+into|look\s+up|find\s+out(?:\s+about)?|dig\s+into|read\s+up\s+on|"
         r"summari[sz]e|compare|check\s+out)")
_Q = r"(.{3,300}?)"
_VERB_AFTER = r"(?:research|look\s+into|dig\s+into|read\s+up\s+on)"
_QUEUE = re.compile(
    r"^\W*(?:please\s+)?(?:"
    + _WHEN + r"\s*[,:;-]?\s*(?:(?:please|can\s+you|could\s+you)\s+)?" + _VERB + r"\s+" + _Q
    + r"|(?:tonight|overnight)\s*:\s*" + _Q
    + r"|(?:(?:can|could)\s+you\s+)?" + _VERB_AFTER + r"\s+" + _Q + r"\s*,?\s+" + _WHEN
    + r")\s*(?:for\s+me)?\s*(?:please)?\s*[.!?]*$", re.I | re.S)
_LIST = re.compile(
    r"^\W*(?:what(?:'s|\s+is|\s+have\s+i\s+got|\s+do\s+i\s+have)\s+(?:queued|lined\s+up|planned|"
    r"waiting|on)\s+(?:for\s+)?(?:tonight|overnight)|what(?:'s|\s+is)\s+tonight's\s+(?:queue|"
    r"research|jobs?)|(?:show|list)(?:\s+me)?\s+(?:tonight's|the\s+overnight|my\s+overnight)\s+"
    r"(?:jobs?|research|queue)|what\s+(?:overnight\s+(?:jobs|research)|research)\s+(?:is|are|do\s+i\s+have)"
    r"\s+(?:queued|waiting)(?:\s+for\s+tonight)?)\s*[?.!]*$", re.I)
_CANCEL = re.compile(
    r"^\W*(?:cancel|stop|drop|remove|delete)\s+(?:tonight's|the\s+overnight|overnight)\s+"
    r"(?:job|research|question)\s+(?:number\s+|#\s*)?(\d{1,3})\s*[.!]*$", re.I)
_FOUND = re.compile(
    r"^\W*(?:what\s+did\s+you\s+find\s+(?:out\s+)?(?:overnight|last\s+night)|"
    r"(?:show|read|give)(?:\s+me)?\s+(?:the\s+|my\s+)?overnight\s+(?:results?|research|answers?)|"
    r"(?:any\s+)?overnight\s+(?:results?|answers?)|"
    r"what\s+did\s+(?:the\s+)?overnight\s+research\s+find|"
    r"what\s+came\s+back\s+(?:overnight|from\s+(?:the\s+)?overnight\s+research))\s*[?.!]*$", re.I)
_READ = re.compile(
    r"^\W*(?:read|open|show)(?:\s+me)?\s+overnight\s+(?:result|answer|research)\s+"
    r"(?:number\s+|#\s*)?(\d{1,3})\s*[?.!]*$", re.I)


def parse(text) -> Optional[dict]:
    """The owner's sentence as an act, or None. Whole sentences only."""
    try:
        s = str(text or "").strip()
        if not s or len(s) > 400:
            return None
        if _FOUND.match(s):
            return {"do": "found"}
        m = _READ.match(s)
        if m:
            return {"do": "read", "n": int(m.group(1))}
        if _LIST.match(s):
            return {"do": "list"}
        m = _CANCEL.match(s)
        if m:
            return {"do": "cancel", "n": int(m.group(1))}
        m = _QUEUE.match(s)
        if m:
            q = next((g for g in m.groups() if g), "").strip()
            if q and not re.fullmatch(r"(?:job|jobs|research|results?)\b.*", q, re.I):
                return {"do": "queue", "question": q}
    except Exception:                                    # noqa: BLE001
        return None
    return None


def handle(act: dict, now: Optional[float] = None) -> tuple:
    """(what to say, whether the answer quotes outside text)."""
    act = act or {}
    do = act.get("do")
    if do == "queue":
        return queue(act.get("question"), now=now), False
    if do == "list":
        return queued_words(now), False
    if do == "cancel":
        return cancel_words(int(act.get("n") or 0), now), False
    if do == "found":
        return found_words(now)
    if do == "read":
        return read_words(int(act.get("n") or 0), now)
    return "I did not catch what to do with overnight research.", False


def _forget_for_tests() -> None:
    with _LOCK:
        _ASKING.clear()
