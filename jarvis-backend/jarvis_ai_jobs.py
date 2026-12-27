"""jarvis_ai_jobs.py - scheduled AI jobs (2026-12-12): "every Monday at 8,
summarize my week", "every day at 9 list my overdue to-dos".

NEW MODULE, shipped whole. No patch: it is a KIND of job on the one scheduler
(jarvis_schedule.register_kind), set up by chat and Atlas Live through
jarvis_quick.py, and listed, paused, resumed and deleted under Coming up in
both apps like every other repeating job. Its notification reaches the phone
and the desktop through the scheduler's own `schedule` event, so neither app
needed a change.

WHAT IT MAY DO, AND WHAT IT NEVER DOES
  * Setting up a REPEATING job is ONE approval card (repeatable=True: the
    scheduler's own schedule_repeat card, the same one a repeating briefing or
    quote raises). The owner's choice of 2026-12-12 (option a of the tasks and
    scheduling review): one card when it is set up, then it runs without
    asking. A one-off job needs no card, like a one-off briefing.
  * It is READ-ONLY by construction. When it goes off, plain code gathers the
    owner's own Atlas data - the Atlas calendar, the reminders and alarms, the
    to-do list and what was ticked off this week - and hands that text and the
    owner's request to the LOCAL model on this PC. The model is given no tools,
    so it can only write words: it cannot send, buy, change, delete or open
    anything, and nothing it writes is run.
  * Nothing leaves this PC except to the owner's own apps: the model must be
    on this PC (jarvis_auto_learn.check_local_model, the same check automatic
    learning uses), and the answer goes only to the apps on the private link.
  * It reads no web page, no email and no Google calendar. A request that
    needs one of those is refused when it is set up, with the feature that can
    do it named instead (see `needs_outside`).
  * When the model is not there or does not answer, the job still tells the
    owner, with a plain list of the same data and the reason.

THE ANSWER
The time's own `fired` event is silent (notify=False), because the answer is
not ready yet. When the model finishes, this module publishes a second `fired`
event for the same job with `notify: true` and the answer as `text` - the same
additive key a quote uses - so both apps show ONE notification with the answer
in it, and both hide its words behind the lock-screen line while App lock or
the hidden lists are on. The newest answer of each job is also kept in a small
file beside the scheduler's (ANSWERS_NAME), shown as the line under the job in
Coming up, and read back by chat ("what did my summarize job say").
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_schedule as S
except Exception:                                    # pragma: no cover - tests
    S = None

try:
    import jarvis_framework as fw
except Exception:                                    # pragma: no cover - tests
    fw = None

KIND = "ai_job"
NOUN = "AI job"
#: All a locked phone, or a toast while App lock is on, may show.
LOCK_SCREEN = "Atlas: a scheduled job has an answer."
CARD_NOTE = (
    "Each time, Atlas reads your Atlas calendar, reminders and to-do list on this "
    "PC and asks the AI model on this PC to answer the request. Nothing is sent "
    "anywhere except to your own apps.",
    "The model is given no tools, so the job can only write an answer. It cannot "
    "send, buy, change or delete anything.",
)

ANSWERS_NAME = "ai-job-answers.json"
#: The longest request kept, and the longest answer shown or kept.
MAX_ASK = 200
MAX_ANSWER = 1200
#: The note under the job in Coming up is a line, not the whole answer.
MAX_NOTE = 240
#: How long the local model may take, in seconds. A week's summary from an 8B
#: model is well under a minute on the owner's cards; three is the backstop.
MODEL_TIMEOUT = 180.0
#: How many words the model may write.
MODEL_TOKENS = 400
#: How far back and ahead the data reaches.
DAYS_BACK = 7
DAYS_AHEAD = 7
MAX_LINES = 40

#: What a scheduled job cannot read. Said when it is set up, never later.
_OUTSIDE = (
    (r"\b(?:weather|forecast|temperature|rain(?:ing)?|snow(?:ing)?)\b", "the weather"),
    (r"\b(?:news|headlines?)\b", "the news"),
    (r"\b(?:e-?mails?|inbox|gmail|mail)\b", "your email"),
    (r"\b(?:web|internet|online|website|page|google)\b|https?://", "the web"),
    (r"\b(?:stocks?|prices?|crypto|bitcoin|scores?)\b", "the web"),
)

OUTSIDE_SAID = {
    "the weather": 'A scheduled AI job can read your Atlas calendar, reminders and to-do '
                   'list, not the weather. Your morning briefing can include the weather: '
                   'say "set up my morning briefing for 7am".',
    "the news": 'A scheduled AI job can read your Atlas calendar, reminders and to-do list, '
                'not the news. Your morning briefing can include the news.',
    "your email": 'A scheduled AI job can read your Atlas calendar, reminders and to-do '
                  'list, not your email. Your morning briefing reads your email, and '
                  '"tell me when an email from Sam arrives" watches for one.',
    "the web": 'A scheduled AI job can read your Atlas calendar, reminders and to-do list, '
               'not the web. To check the web on a schedule, say "search once a week for '
               '..." or "tell me when this page changes".',
}


def needs_outside(ask: str) -> str:
    """The thing a request needs that a scheduled job cannot read, or ""."""
    low = str(ask or "").lower()
    for pattern, what in _OUTSIDE:
        if re.search(pattern, low):
            return what
    return ""


def clean_ask(ask: str) -> str:
    """The owner's request as it is stored: one line, at most MAX_ASK."""
    return " ".join(str(ask or "").split())[:MAX_ASK]


# --------------------------------------------------------------------------
#   The answers kept
# --------------------------------------------------------------------------

_LOCK = threading.Lock()


def answers_path() -> Path:
    env = os.environ.get("JARVIS_AI_JOBS_FILE")
    if env:
        return Path(os.path.expanduser(env))
    base = None
    if fw is not None:
        try:
            base = Path(fw.CONFIG_DIR)
        except Exception:
            base = None
    if base is None:
        env_dir = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
        base = Path(os.path.expanduser(env_dir)) if env_dir else \
            Path(os.path.expanduser("~")) / ".openjarvis"
    return base / ANSWERS_NAME


def _read_all() -> dict:
    try:
        got = json.loads(answers_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    return got if isinstance(got, dict) else {}


def last_answer(job_id: str) -> Optional[dict]:
    """{"at", "answer", "ok", "late"} for ONE job's newest run, or None."""
    with _LOCK:
        got = _read_all().get(str(job_id))
    return got if isinstance(got, dict) and isinstance(got.get("answer"), str) else None


def _keep(job_id: str, row: dict, sched=None) -> None:
    """Keep ONE job's newest answer, and forget the answers of jobs that are
    no longer known to the scheduler (deleted, or gone after FIRED_KEEP)."""
    with _LOCK:
        everything = _read_all()
        everything[str(job_id)] = row
        if sched is not None:
            for jid in list(everything):
                if jid != str(job_id):
                    try:
                        if sched.job(jid) is None:
                            everything.pop(jid, None)
                    except Exception:
                        pass
        path = answers_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(everything), encoding="utf-8")
            os.replace(tmp, path)
        except Exception:
            pass


def forget(job_id: str) -> None:
    with _LOCK:
        everything = _read_all()
        if everything.pop(str(job_id), None) is None:
            return
        try:
            path = answers_path()
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(everything), encoding="utf-8")
            os.replace(tmp, path)
        except Exception:
            pass


def _note(job_id: str) -> str:
    """The line under the job in Coming up: its newest answer, shortened."""
    got = last_answer(job_id)
    if not got:
        return ""
    when = ""
    try:
        when = S.clock(float(got.get("at") or 0)) if S is not None else ""
    except Exception:
        when = ""
    words = " ".join(str(got["answer"]).split())
    if len(words) > MAX_NOTE:
        words = words[:MAX_NOTE - 3].rstrip() + "..."
    return (f"Last answer ({when}): " if when else "Last answer: ") + words


# --------------------------------------------------------------------------
#   The data a job reads - plain code, the owner's own Atlas data only
# --------------------------------------------------------------------------

def _day_words(t: float) -> str:
    return time.strftime("%a %d %b", time.localtime(t))


def gather(sched, now: float) -> list:
    """The lines the model is given. Every line is the owner's own data."""
    lines: list = []
    lines.append("Now: " + time.strftime("%A %d %B %Y, %H:%M", time.localtime(now)))
    # The Atlas calendar, a week back and a week ahead.
    try:
        import datetime
        import jarvis_local_calendar as LC
        if LC.is_on():
            today = datetime.date.fromtimestamp(now)
            start = today - datetime.timedelta(days=DAYS_BACK)
            end = today + datetime.timedelta(days=DAYS_AHEAD + 1)
            events = []
            for row in LC._all_rows():
                events.extend(LC._occurrences(LC._view(row), start, end))
            events.sort(key=lambda e: (e["date"], e.get("time") or ""))
            cal = []
            for ev in events[:MAX_LINES]:
                d = datetime.date.fromisoformat(ev["date"])
                when = d.strftime("%a %d %b")
                if ev.get("time") and not ev.get("all_day"):
                    when += " " + ev["time"]
                    if ev.get("end_time") and ev.get("end_date") == ev["date"]:
                        when += "-" + ev["end_time"]
                else:
                    when += " (all day)"
                where = f" at {ev['place']}" if ev.get("place") else ""
                past = " (past)" if d < today else ""
                cal.append(f"- {when}: {ev['title']}{where}{past}")
            lines.append("Calendar, last 7 days and next 7 days:")
            lines.extend(cal or ["- nothing"])
    except Exception:
        lines.append("Calendar: could not be read.")
    if sched is None:
        return lines
    # Reminders and alarms still to come in the next week.
    try:
        rows = []
        for j in sched.listed():
            if j.get("kind") not in ("reminder", "alarm") or j.get("state") != "active":
                continue
            due = j.get("due")
            if not isinstance(due, (int, float)) or due > now + DAYS_AHEAD * 86400:
                continue
            again = " (repeats)" if j.get("repeats") else ""
            rows.append((due, f"- {_day_words(due)} {S.clock(due)}: "
                              f"{' '.join(str(j.get('text') or j['kind']).split())[:120]}{again}"))
        rows.sort(key=lambda r: r[0])
        lines.append("Reminders and alarms, next 7 days:")
        lines.extend([r[1] for r in rows[:MAX_LINES]] or ["- none"])
    except Exception:
        lines.append("Reminders: could not be read.")
    # The to-do list: what is open, and what was ticked off this week.
    try:
        todo = []
        for t in sched.todos():
            words = " ".join(str(t.get("text") or "").split())[:120]
            due = t.get("due")
            late = ""
            if isinstance(due, (int, float)):
                late = f" (due {_day_words(due)}{', overdue' if due < now else ''})"
            where = f" [{t['list']}]" if t.get("list") else ""
            todo.append(f"- {words}{where}{late}")
        lines.append("To-do list, open items:")
        lines.extend(todo[:MAX_LINES] or ["- none"])
    except Exception:
        lines.append("To-do list: could not be read.")
    try:
        done = done_since(sched, now - DAYS_BACK * 86400)
        lines.append("Ticked off in the last 7 days:")
        lines.extend([f"- {w}" for w in done[:MAX_LINES]] or ["- nothing"])
    except Exception:
        pass
    return lines


def done_since(sched, since: float) -> list:
    """The to-do items ticked off since `since`, newest first, as words."""
    out = []
    with sched._lock, sched._db() as c:
        # A ticked item is state 'done' with `fired_at` set when it was ticked.
        rows = c.execute("SELECT text FROM jobs WHERE kind = 'todo' AND state = 'done' "
                         "AND COALESCE(fired_at, changed) >= ? "
                         "ORDER BY COALESCE(fired_at, changed) DESC", (float(since),)).fetchall()
    for r in rows:
        words = " ".join(str(r["text"] or "").split())[:120]
        if words:
            out.append(words)
    return out


# --------------------------------------------------------------------------
#   The local model
# --------------------------------------------------------------------------

def prompt_for(ask: str, lines: list) -> str:
    return (
        "You are Atlas, a personal assistant, running a job the owner scheduled. "
        "Answer the owner's request using ONLY the information below. Write plain "
        "sentences or a short list, under 150 words, with no headings and no "
        "markdown. If the information does not hold what the request needs, say so "
        "plainly. Never make up an event, a reminder or a to-do.\n\n"
        "INFORMATION (the owner's own calendar, reminders and to-do list):\n"
        + "\n".join(lines)
        + "\n\nTHE OWNER'S REQUEST: " + clean_ask(ask) + "\n\nANSWER:"
    )


def _model_caller(url: str, model: str, timeout: float = MODEL_TIMEOUT) -> Callable:
    """ask(prompt) -> text or None, from THIS PC's Ollama, never through a
    proxy (jarvis_local_http). Plain text, no tools, no format."""
    def ask(text: str) -> Optional[str]:
        import urllib.error
        import urllib.request
        body = {"model": model, "prompt": text, "stream": False, "think": False,
                "options": {"temperature": 0.2, "num_predict": MODEL_TOKENS}}
        for attempt in (1, 2):
            req = urllib.request.Request(
                str(url).rstrip("/") + "/api/generate",
                data=json.dumps(body).encode("utf-8"), method="POST",
                headers={"Content-Type": "application/json"})
            try:
                try:
                    import jarvis_local_http
                    resp = jarvis_local_http.urlopen(req, timeout)
                except ImportError:
                    resp = urllib.request.build_opener(
                        urllib.request.ProxyHandler({})).open(req, timeout=timeout)
                with resp as r:
                    out = json.loads(r.read(400_000).decode("utf-8") or "{}")
            except urllib.error.HTTPError as exc:
                if attempt == 1 and exc.code == 400 and "think" in body:
                    body.pop("think", None)
                    continue
                return None
            except Exception:
                return None
            got = out.get("response") if isinstance(out, dict) else None
            return got if isinstance(got, str) else None
        return None
    return ask


def default_ask() -> tuple:
    """(ask, None) for this PC's own model, or (None, why) in plain words."""
    try:
        import jarvis_sensitive
        url, model = jarvis_sensitive.learner_model()
    except Exception:
        url, model = None, None
    if not url or not model:
        return None, "no AI model is set up on this PC"
    try:
        import jarvis_auto_learn
        why = jarvis_auto_learn.check_local_model(url, model)
    except Exception:
        why = "the AI model could not be checked"
    if why:
        return None, why
    return _model_caller(url, model), None


#: Replaceable, so the tests ask no model.
ASK_FACTORY: Callable[[], tuple] = default_ask


def tidy_answer(text: str) -> str:
    """The model's words as a notification shows them: no markdown marks, no
    runs of blank lines, at most MAX_ANSWER characters."""
    out = str(text or "").replace("\r", "")
    out = re.sub(r"^\s{0,3}#{1,6}\s*", "", out, flags=re.M)
    out = out.replace("**", "").replace("__", "")
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    if len(out) > MAX_ANSWER:
        out = out[:MAX_ANSWER - 3].rstrip() + "..."
    return out


def plain_list(lines: list) -> str:
    """The data itself, for when the model cannot answer."""
    keep = [ln for ln in lines[1:] if ln.strip()]
    return tidy_answer("\n".join(keep))


# --------------------------------------------------------------------------
#   Going off
# --------------------------------------------------------------------------

def _publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


def _audit(event: str, detail: dict) -> None:
    # Ids and outcomes only. Never the request or the answer.
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


#: Replaceable, so the tests publish into a list.
PUBLISH: Callable[[str, dict], None] = _publish


def run(job_id: str, sched=None, now: Optional[float] = None, *, late_words: str = "") -> dict:
    """Run ONE job now: gather, ask the local model, keep and send the answer.

    Used by the scheduler when the job goes off (`_on_fire`) and by "run my
    ... job now" in chat. Returns {"ok", "answer", "why"?}."""
    sched = sched or (S.get() if S is not None else None)
    if sched is None:
        return {"ok": False, "answer": "", "why": "the scheduler is not running"}
    job = sched.job(job_id)
    if job is None or job.get("kind") != KIND:
        return {"ok": False, "answer": "", "why": "that job is gone"}
    now = sched.now() if now is None else now
    started = sched.now()
    ask = clean_ask(job.get("text") or "")
    outside = needs_outside(ask)
    if not ask or outside:
        # Stored by an older build or another way in: refuse now, say so once.
        answer = OUTSIDE_SAID.get(outside) or "This job has no request to answer."
        ok, why = False, "refused"
    else:
        lines = gather(sched, now)
        ask_fn, why = ASK_FACTORY()
        got = None
        if ask_fn is not None:
            try:
                got = ask_fn(prompt_for(ask, lines))
            except Exception:
                got = None
            if not (got and got.strip()):
                why = "the AI model did not answer"
        if got and got.strip():
            answer, ok, why = tidy_answer(got), True, ""
        else:
            answer = tidy_answer(f"I could not answer \"{ask}\" because {why}. "
                                 "Here is what I can see instead:\n" + plain_list(lines))
            ok = False
    if late_words:
        answer = tidy_answer(f"({late_words}) {answer}")
    _keep(job_id, {"at": now, "answer": answer, "ok": ok, "late": bool(late_words)}, sched)
    _audit("ai_job.ran", {"id": job_id, "ok": ok, "late": bool(late_words)})
    try:
        import jarvis_task_control
        jarvis_task_control.record_scheduled(job_id, ok, started, sched.now())
    except Exception:
        pass        # history is not worth failing the job over
    # Through the scheduler's own publish when it has one (the same event bus in
    # production; a list in the tests), else straight to the bus.
    publish = getattr(sched, "_publish", None)
    (publish if callable(publish) else PUBLISH)(
        "schedule", {"id": job_id, "kind": KIND, "state": "fired", "notify": True,
                     "text": answer, "fired_at": now, "late": False})
    out = {"ok": ok, "answer": answer}
    if why:
        out["why"] = why
    return out


def _on_fire(job_id: str) -> None:
    """register_kind's on_fire: runs on its own thread, after the silent
    `fired` event. A job that went off late because the PC was asleep says
    so at the front of its answer."""
    sched = S.get() if S is not None else None
    if sched is None:
        return
    job = sched.job(job_id) or {}
    late_words = ""
    if job.get("missed"):
        late_words = f"{job['missed']}, the PC was off or asleep"
    run(job_id, sched, late_words=late_words)


def setups(sched=None) -> list:
    """The AI jobs on the list (active, paused, or waiting for a card)."""
    sched = sched or (S.get() if S is not None else None)
    if sched is None:
        return []
    return [j for j in sched.listed() if j.get("kind") == KIND]


if S is not None:
    S.register_kind(KIND, NOUN, LOCK_SCREEN, has_text=True, owner_listed=True,
                    repeatable=True, card_note=CARD_NOTE, notify=False,
                    on_fire=lambda job_id: _on_fire(job_id), note=_note,
                    about=("An AI job reads your Atlas calendar, reminders and to-do "
                           "list and asks the AI model on this PC to answer one request.",
                           "Its answer arrives as one notification on your phone and PC, "
                           "and the newest one shows under the job in Coming up."))
