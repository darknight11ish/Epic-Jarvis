"""jarvis_quiz_tool.py - "quiz me" in chat and in Atlas Live (the owner's ask of
2026-12-02: "ask for a quiz in chat or through Atlas live and get one and then
get it scored based on what notes I ask it to make it on or YouTube video or
more").

WIRED as the model's `quiz_me` tool (jarvis_agent.py): decided under the notes
read's own card-free action (`_TOOL_ACTIONS["quiz_me"] = "notes_search"`, base +
repair tool), with its own Tools-page switch, off until the owner turns it on. It
adds no route and no card of its own; a YouTube source raises jarvis_youtube's.

WHAT IT IS, IN PLAIN WORDS
The quiz itself already exists (`jarvis_quiz.py`): the local model writes
questions tied to a short passage, marks each answer against THAT passage only
("got it" / "partly" / "not yet", one sentence), checks every answer for a crisis
first, keeps nothing on disk and learns nothing. It had screens but no voice or
chat door. This module is that door, so a spoken or typed "quiz me on my notes
about memory" works, one question at a time:

  start    one source, exactly one of:
             notes  - words that say what the notes are about; the vault is
                      searched by meaning (`vault_read op=find`) and up to three
                      notes are read
             video  - a YouTube link; `jarvis_youtube` raises its OWN card
                      before anything is fetched, so this answers "waiting for
                      your tap" and `status` picks the quiz up afterwards
             text   - words pasted into the chat
  answer   the owner's answer to the question being asked; the mark comes back
           with the next question, or the summary after the last one
  skip     leave the question for now (it is listed in the summary)
  status   the video quiz's progress, or which question is next
  finish   the summary now: how many got it, partly, not yet, and what to look
           at again

TEACHING (2026-12-09). The same tool with `mode: "teach"` hands the lesson to
`jarvis_tutor.py` (explain a small piece, ask the owner to say it back, strict
two-pass marking, hints before answers). It shares this tool's card-free
permission and Tools-page switch; `topic` (no source, marks labelled unchecked)
is an extra source. While a lesson is open, answer / skip / status / finish are
the lesson's. A YouTube link (`video`, its own card first) or a pasted `transcript` can be
taught from too.

Every result carries `say`: one short, plain, speech-ready sentence or two, with
no Markdown, because in Atlas Live it is read aloud as it stands.

THE RULES IT KEEPS
  * Marking is `jarvis_quiz`'s alone. No line here looks at the words of an answer
    to decide a mark, and no number, streak or grade is made up here.
  * Notes and captions are outside text for the model: they go into the quiz's
    own fenced, marker-stripped calls, and `jarvis_quiz` marks an outside quiz
    so the apps can say so. A quiz from notes saved from the web carries that
    mark (`source_taint`) through.
  * A crisis answer gets the chat's help wording and nothing else: no mark, no
    next question, nothing kept.
  * Nothing is written to disk and nothing is learned from a quiz. The one thing
    kept here is the id of the quiz being asked, in memory, gone with the quiz -
    and the text behind the last one, in memory, so notes can be made from it. The
    captions of a video watched together go soon after it stops (video_ended).
"""
from __future__ import annotations

import contextvars

import threading
import time
from typing import Any, Optional

MAX_NOTES = 3
SOURCES = ("notes", "video", "text")
OPS = ("start", "answer", "skip", "status", "finish", "notes")
LENGTHS = ("quick", "normal", "deep")

WORDS = {
    "no_source": "Say what to quiz you on: your notes about something, a YouTube "
                 "link, or the text itself.",
    "two_sources": "Pick one thing to quiz you on: notes, a video, or pasted text.",
    "no_notes": "I could not find notes about that to quiz you on.",
    "too_short": "That is too short to quiz you on. Give me a longer text or a note with more in it.",
    "no_quiz": "There is no quiz open. Ask me to quiz you on your notes, a video or a text.",
    "no_answer": "Say your answer and I will mark it.",
    "unavailable": "I cannot write quiz questions right now because the local model is not answering.",
}

#: What "quiz me" can be asked of, injected by the suite. None = the real one.
QUIZ = None
YOUTUBE = None
VAULT = None
TUTOR = None

_STATE: dict = {"qid": None, "rid": None}

#: The words behind the last quiz or lesson, so "save study notes" can be offered at
#: its end. In memory only; a new start replaces it, a video or topic start empties it.
_LAST_SOURCE: dict = {}

#: When a video watched together stops, the captions in _LAST_SOURCE go too (jarvis_watch_along
#: says "dropped when you stop"): at once, or - so notes can still be asked for - this long
#: after the stop, or after the quiz or lesson that is still open ends, and never past the most.
NOTES_HOLD_S = 600.0
NOTES_HOLD_MOST_S = 3600.0
_HOLD: dict = {"until": 0.0, "most": 0.0, "timer": None}

#: The answered questions of the last VIDEO quiz, so "keep questions 1 and 3" still works
#: once the quiz has ended. In memory only, for KEEP_S; a new quiz empties it.
_ENDED: dict = {"cards": [], "at": 0.0}
KEEP_S = 1800.0

_LEVEL_WORDS = {"got_it": "Got it.", "partly": "Partly.", "not_yet": "Not yet."}


# ----------------------------------------------------------------- the doors ----

def _quiz():
    if QUIZ is not None:
        return QUIZ
    import jarvis_quiz
    return jarvis_quiz


def _youtube():
    if YOUTUBE is not None:
        return YOUTUBE
    import jarvis_youtube
    return jarvis_youtube


def _vault():
    if VAULT is not None:
        return VAULT
    import jarvis_vault_tools
    return jarvis_vault_tools


def _tutor():
    if TUTOR is not None:
        return TUTOR
    import jarvis_tutor
    return jarvis_tutor


def reset() -> None:
    """Forget the quiz being asked (tests, and a restart does this anyway)."""
    _STATE["qid"] = None
    _STATE["rid"] = None
    _STATE["lrid"] = None
    _STATE["lesson_args"] = None


def video_cards() -> list:
    """The answered questions of the open video quiz, or of the one that just ended."""
    if _STATE.get("qid"):
        try:
            return _quiz().answered_cards(_STATE["qid"])
        except Exception:  # noqa: BLE001 - closed, or an older jarvis_quiz
            return []
    return list(_ENDED["cards"]) if time.monotonic() - _ENDED["at"] < KEEP_S else []


def _fail(why: str, **more: Any) -> dict:
    return {"ok": False, "say": why, "why": why, **more}


def _quiz_error(exc: Exception) -> dict:
    code = str(getattr(exc, "code", "") or "")
    if code == "model_unavailable":
        return _fail(WORDS["unavailable"], error=code)
    if code in ("text_too_short",):
        return _fail(WORDS["too_short"], error=code)
    words = str(getattr(exc, "message", "") or "")
    return _fail(words or "That quiz could not be made.", error=code or "quiz_failed")


# ------------------------------------------------------------------ the start ----

def _length(args: dict) -> str:
    """quick | normal | deep: the words said now, else the Settings -> Teaching choice."""
    said = str((args or {}).get("length") or "").strip().lower()
    if said in LENGTHS:
        return said
    try:
        import jarvis_tutor_prefs
        saved = str(jarvis_tutor_prefs.current().get("length") or "").lower()
    except Exception:  # noqa: BLE001 - no prefs file or module: the middle choice
        saved = ""
    return saved if saved in LENGTHS else "normal"


def _count(args: dict) -> int:
    """Questions: an explicit `count` wins; else the length (quick 3, normal 5, deep 10)."""
    if str(args.get("count") or "").strip():
        try:
            n = int(args.get("count"))
        except (TypeError, ValueError):
            n = 5
        return max(1, min(n, 10))
    return {"quick": 3, "normal": 5, "deep": 10}[_length(args)]


def _remember(title: str, text: str, tainted: bool = False, video: bool = False) -> None:
    """`video`: the captions of a video being watched together, which go when it stops."""
    _LAST_SOURCE.clear()
    _HOLD.update(until=0.0, most=0.0)
    if text and str(text).strip():
        _LAST_SOURCE.update(title=str(title or "your text")[:120], text=str(text),
                            tainted=bool(tainted), video=bool(video))


def lesson_open() -> bool:
    try:
        return bool(_tutor().status().get("open"))
    except Exception:  # noqa: BLE001 - no tutor module: quizzes work as before
        return False


def video_held() -> bool:
    """Is a STOPPED video's text still here, for notes?"""
    return bool(_LAST_SOURCE.get("video")) and _HOLD["until"] > 0


def video_ended(hold: bool = True) -> bool:
    """The video that was watched together has stopped. Its captions are dropped now, or held
    a short while when nothing was made into notes yet. True: held."""
    if not _LAST_SOURCE.get("video"):
        return False
    if not hold or _LAST_SOURCE.get("noted"):
        _remember("", "")
        return False
    now = time.monotonic()
    _HOLD.update(until=now + NOTES_HOLD_S, most=now + NOTES_HOLD_MOST_S)
    _hold_again()
    return True


def _hold_again() -> None:
    t = threading.Timer(30.0, hold_tick)
    t.daemon = True
    _HOLD["timer"] = t
    t.start()


def hold_tick(again: bool = True) -> None:
    """Every half minute while a stopped video's captions are held: drop them when it is time."""
    if threading.current_thread() is not _HOLD["timer"] and again:
        return                                          # an older one, already replaced
    if not video_held():
        return
    now = time.monotonic()
    if _STATE.get("qid") or lesson_open():              # still learning from it
        _HOLD["until"] = min(_HOLD["most"], now + NOTES_HOLD_S)
    if now >= _HOLD["until"]:
        _remember("", "")
    elif again:
        _hold_again()


def _offer(out: dict) -> dict:
    """At the end of a quiz or lesson, offer study notes when there is text to make them from."""
    if not isinstance(out, dict) or not out.get("ok") or not _LAST_SOURCE:
        return out
    out["offers"] = list(out.get("offers") or []) + [{"kind": "save_study_notes", "needs_tap": True}]
    out["say"] = (str(out.get("say") or "").rstrip() + " Want me to make study notes from this? "
                  "Each point comes with a quote I check against the text, and I only save "
                  "them after you approve.").strip()
    return out


def notes(args: Optional[dict] = None) -> dict:
    """`op: notes`: study notes from the text of the quiz or lesson just done. Nothing is
    saved here: the answer carries `notes_id` and the words, and `vault_write` with
    `study_notes_id` saves them under its usual approval card."""
    args = args or {}
    if not _LAST_SOURCE:
        return _fail("I have no quiz or lesson text to make notes from. Ask me after a quiz "
                     "or lesson on your notes or on some text you gave me.")
    try:
        import jarvis_study_notes as SN
        out = SN.make_notes(_LAST_SOURCE["text"], _quiz()._ask, length=_length(args),
                            source_label=_LAST_SOURCE["title"])
    except Exception as exc:  # noqa: BLE001
        return _fail("I could not make notes right now.", error=type(exc).__name__)
    if not out.get("ok"):
        return _fail(str(out.get("message") or "I could not make notes."),
                     error=str(out.get("reason") or ""), dropped=out.get("dropped_count", 0))
    kept, dropped, tainted = out["kept_count"], out["dropped_count"], _LAST_SOURCE.get("tainted")
    said = f"I made {kept} study note{'s' if kept != 1 else ''}, each with a quote I found in the text."
    if dropped:
        said += f" I left out {dropped} I could not find a quote for."
    said += " To save them I will ask for your approval first."
    if not out.get("covered_all", True):
        said += " The text was long, so they cover the first part."
    _LAST_SOURCE["noted"] = True
    if video_held():
        _remember("", "")                               # what they were held for is done
    res = {"ok": True, "notes_id": out["proposal_id"], "path": out["suggested_path"],
           "title": out["title"], "kept": kept, "dropped": dropped,
           "preview": out["markdown_preview"], "say": said,
           "next": "Next: create the note with the vault writer, passing this id as the study notes id."}
    if tainted:
        res["outside_text"] = True
    return res


def _notes_text(query: str) -> tuple:
    """(title, text, tainted) from the notes that are about `query`, or ("", "", False)."""
    vault = _vault()
    found = vault.read({"op": "find", "query": query, "limit": MAX_NOTES})
    if not isinstance(found, dict) or not found.get("ok"):
        return "", "", False
    parts, title, tainted, seen = [], "", False, set()
    for hit in list(found.get("results") or []):
        path = str((hit or {}).get("path") or "").strip()
        if not path or path in seen:
            continue            # one note comes back once per matching heading
        seen.add(path)
        if len(seen) > MAX_NOTES:
            break
        got = vault.read({"op": "read", "path": path})
        if not isinstance(got, dict) or not got.get("ok"):
            continue
        body = str(got.get("text") or "").strip()
        if not body:
            continue
        name = str((hit or {}).get("title") or path).strip()
        title = title or name
        tainted = tainted or bool(got.get("source_taint") or hit.get("source_taint"))
        parts.append(f"{name}\n{body}")
    return title, "\n\n".join(parts), tainted


def _first_question(quiz_view: dict, intro: str) -> dict:
    """The reply for a quiz that is open: its id and the first question."""
    _STATE["qid"] = quiz_view.get("id")
    _STATE["rid"] = None
    _ENDED.update(cards=[], at=0.0)
    qs = list(quiz_view.get("questions") or [])
    total = len(qs)
    if not total:
        return _fail("The quiz had no questions.")
    first = qs[0]
    say = (f"{intro} {total} question{'s' if total != 1 else ''}. "
           f"Question 1: {first.get('prompt')}")
    out = {"ok": True, "quiz_id": quiz_view.get("id"), "total": total, "n": 1,
           "prompt": first.get("prompt"), "say": say}
    if quiz_view.get("provenance") == "outside":
        out["outside_text"] = True
    if quiz_view.get("injection"):
        out["warning"] = str(quiz_view["injection"])
        out["say"] += " " + str(quiz_view["injection"])
    return out


def start(args: dict) -> dict:
    if not isinstance(args, dict):
        return _fail(WORDS["no_source"])
    given = [k for k, v in (("notes", args.get("notes")), ("video", args.get("video")),
                            ("text", args.get("text"))) if str(v or "").strip()]
    if not given:
        return _fail(WORDS["no_source"])
    if len(given) > 1:
        return _fail(WORDS["two_sources"])
    source = given[0]
    count = _count(args)
    Q = _quiz()
    try:
        if source == "text":
            view = Q.start({"text": str(args["text"]), "count": count,
                            "title": "Quiz from your text"})
            _remember("Quiz from your text", str(args["text"]))
            return _first_question(view, "Here is a quiz on your text.")
        if source == "notes":
            title, text, tainted = _notes_text(str(args["notes"]).strip())
            if not text:
                return _fail(WORDS["no_notes"])
            label = f"Quiz on your notes: {title}"[:80]
            if tainted:
                view = Q.start_outside(text, count, label, "notes")
            else:
                view = Q.start({"text": text, "count": count, "title": label})
            _remember(title, text, tainted)
            return _first_question(view, f"Here is a quiz on your notes about {title}.")
    except Exception as exc:  # noqa: BLE001 - jarvis_quiz.QuizError carries a .code
        return _quiz_error(exc)
    # video: the YouTube module raises its own card; nothing is fetched before a yes.
    _remember("", "")
    code, body = _youtube().start({"url": str(args["video"]).strip(), "count": count})
    if not isinstance(body, dict) or not body.get("ok"):
        words = str((body or {}).get("message") or "That video could not be started.")
        return _fail(words, error=str((body or {}).get("error") or ""))
    rid = str((body.get("request") or {}).get("id") or "")
    _STATE["rid"], _STATE["qid"] = rid, None
    return {"ok": True, "waiting": True, "request_id": rid,
            "say": "I need your tap on the approval card before I read that video's "
                   "captions. Tell me when you have tapped it."}


# ---------------------------------------------------------------- the quiz run ----

_SKIPPED: dict = {}


def _next_say(view: dict, lead: str) -> dict:
    qid = view.get("id")
    skipped = _SKIPPED.get(qid, set())
    left = [q for q in view.get("questions") or []
            if not q.get("mark") and q.get("n") not in skipped]
    if not left:
        return finish({"quiz_id": qid, "_lead": lead})
    q = left[0]
    total = len(view.get("questions") or [])
    return {"ok": True, "quiz_id": qid, "n": q["n"], "total": total, "prompt": q["prompt"],
            "answered": view.get("answered", 0),
            "say": f"{lead} Question {q['n']} of {total}: {q['prompt']}".strip()}


def _current(args: dict) -> Optional[str]:
    return str(args.get("quiz_id") or _STATE.get("qid") or "") or None


def open_prompt() -> str:
    """The question the open quiz is waiting on, or "". Reads only."""
    qid = _STATE.get("qid")
    if not qid:
        return ""
    try:
        view = _quiz().show(qid)
    except Exception:  # noqa: BLE001 - closed: no question
        return ""
    skipped = _SKIPPED.get(qid, set())
    for q in view.get("questions") or []:
        if not q.get("mark") and q.get("n") not in skipped:
            return str(q.get("prompt") or "")
    return ""


def status(args: Optional[dict] = None) -> dict:
    args = args or {}
    # A video quiz waiting on its card: pick it up when it is ready.
    if not _STATE.get("qid") and _STATE.get("rid"):
        code, body = _youtube().show(_STATE["rid"])
        req = (body or {}).get("request") or {}
        state = str(req.get("state") or "")
        if state == "ready" and isinstance(req.get("quiz"), dict):
            return _first_question(req["quiz"], "Here is a quiz on that video.")
        if state in ("waiting", "fetching", "writing"):
            return {"ok": True, "waiting": True, "state": state,
                    "say": str(req.get("message") or "Still working on the video.")}
        _STATE["rid"] = None
        return _fail(str(req.get("message") or "That video quiz did not happen."), state=state)
    qid = _current(args)
    if not qid:
        return _fail(WORDS["no_quiz"])
    try:
        view = _quiz().show(qid)
    except Exception as exc:  # noqa: BLE001
        reset()
        return _quiz_error(exc) if getattr(exc, "code", "") != "not_found" else _fail(WORDS["no_quiz"])
    return _next_say(view, "")


def answer(args: dict) -> dict:
    args = args if isinstance(args, dict) else {}
    qid = _current(args)
    if not qid and _STATE.get("rid"):
        picked = status(args)
        if not picked.get("ok") or picked.get("waiting"):
            return picked
        qid = _current(args)
    if not qid:
        return _fail(WORDS["no_quiz"])
    text = str(args.get("answer") or "").strip()
    if not text:
        return _fail(WORDS["no_answer"])
    Q = _quiz()
    try:
        view = Q.show(qid)
    except Exception:  # noqa: BLE001
        reset()
        return _fail(WORDS["no_quiz"])
    n = args.get("n")
    if not isinstance(n, int) or isinstance(n, bool):
        skipped = _SKIPPED.get(qid, set())
        left = [q for q in view.get("questions") or [] if not q.get("mark") and q.get("n") not in skipped]
        if not left:
            return finish({"quiz_id": qid})
        n = left[0]["n"]
    try:
        res = Q.answer(qid, {"n": n, "answer": text})
    except Exception as exc:  # noqa: BLE001
        return _quiz_error(exc)
    if res.get("crisis"):
        # The chat's own help wording; no mark, the question stays open.
        return {"ok": True, "crisis": True, "say": str(res.get("message") or "")}
    mark = res.get("mark") or {}
    lead = f"{_LEVEL_WORDS.get(mark.get('level'), '')} {mark.get('comment') or ''}".strip()
    out = _next_say(res.get("quiz") or view, lead)
    out["mark"] = {"level": mark.get("level"), "comment": mark.get("comment")}
    return out


def skip(args: Optional[dict] = None) -> dict:
    args = args or {}
    qid = _current(args)
    if not qid:
        return _fail(WORDS["no_quiz"])
    try:
        view = _quiz().show(qid)
    except Exception:  # noqa: BLE001
        reset()
        return _fail(WORDS["no_quiz"])
    skipped = _SKIPPED.setdefault(qid, set())
    left = [q for q in view.get("questions") or [] if not q.get("mark") and q.get("n") not in skipped]
    if left:
        skipped.add(left[0]["n"])
    return _next_say(view, "Skipped.")


def finish(args: Optional[dict] = None) -> dict:
    args = args or {}
    qid = _current(args)
    if not qid:
        return _fail(WORDS["no_quiz"])
    lead = str(args.get("_lead") or "").strip()
    cards = video_cards() if qid == _STATE.get("qid") else []
    try:
        view = _quiz().show(qid)
        res = _quiz().finish(qid)
    except Exception as exc:  # noqa: BLE001
        reset()
        return _fail(WORDS["no_quiz"]) if getattr(exc, "code", "") == "not_found" else _quiz_error(exc)
    reset()
    _SKIPPED.pop(qid, None)
    counts = res.get("counts") or {}
    total = len(view.get("questions") or [])
    got, part, no = (int(counts.get(k, 0)) for k in ("got_it", "partly", "not_yet"))
    said = f"That is the end. You got {got} of {total}"
    if part:
        said += f", {part} partly"
    if no:
        said += f", and {no} not yet"
    said += "."
    again = list(res.get("again") or [])
    prompts = {q["n"]: q["prompt"] for q in view.get("questions") or []}
    look = [{"n": n, "prompt": prompts.get(n, "")} for n in again]
    if look:
        said += " Worth another look: " + "; ".join(
            f"question {x['n']}, {x['prompt']}" for x in look[:3]) + "."
    if cards:
        _ENDED.update(cards=cards, at=time.monotonic())
        said += " To make study cards, say which to keep, like \"keep question 1\"."
    return _offer({"ok": True, "finished": True, "counts": counts, "total": total,
                   "again": look, "say": (lead + " " + said).strip()})


def _lesson_args(args: dict) -> dict:
    return {k: args.get(k) for k in ("chunk", "hints", "depth", "length", "voice") if args.get(k) is not None}


def _pickup_video_lesson(T) -> Optional[dict]:
    """A video lesson waiting on its card: start it when the captions are ready.
    None when no video lesson is pending."""
    rid = _STATE.get("lrid")
    if not rid:
        return None
    code, body = _youtube().show(rid)
    req = (body or {}).get("request") or {}
    state = str(req.get("state") or "")
    if state in ("waiting", "fetching", "writing"):
        return {"ok": True, "waiting": True, "state": state,
                "say": str(req.get("message") or "Still working on the video.")}
    got = _youtube().take_lesson(rid) if state == "ready" else None
    lesson = dict(_STATE.get("lesson_args") or {})
    _STATE["lrid"], _STATE["lesson_args"] = None, None
    if not got:
        return _fail(str(req.get("message") or "That video lesson did not happen."), state=state)
    text, title, warning = got
    lesson.update(text=text, title=title, tainted=True, video=True, kind="transcript")
    out = T.start(lesson)
    if warning and out.get("ok"):
        out["warning"] = warning
    return out


def _teach(args: dict, op: str) -> dict:
    """`mode: "teach"`, and every step of a lesson that is open: jarvis_tutor's."""
    out = _teach_step(args, op)
    if isinstance(out, dict) and (out.get("finished") or out.get("phase") == "done"):
        out = _offer(out)
    return out


def _teach_step(args: dict, op: str) -> dict:
    T = _tutor()
    try:
        if op == "start":
            given = [k for k in ("notes", "text", "topic", "video", "transcript")
                     if str(args.get(k) or "").strip()]
            if len(given) != 1:
                return _fail("Say what to teach you: your notes about something, a YouTube "
                             "link, a transcript, some text, or a topic.")
            lesson = _lesson_args(args)
            if given[0] == "video":
                _remember("", "")
                # The YouTube module raises its OWN card; nothing is fetched before a yes.
                code, body = _youtube().start({"url": str(args["video"]).strip(),
                                               "purpose": "lesson"})
                if not isinstance(body, dict) or not body.get("ok"):
                    return _fail(str((body or {}).get("message") or "That video could not be started."),
                                 error=str((body or {}).get("error") or ""))
                _STATE["lrid"], _STATE["lesson_args"] = str(
                    (body.get("request") or {}).get("id") or ""), lesson
                return {"ok": True, "waiting": True, "request_id": _STATE["lrid"],
                        "say": "I need your tap on the approval card before I read that video's "
                               "captions. Tell me when you have tapped it."}
            if given[0] == "notes":
                title, text, tainted = _notes_text(str(args["notes"]).strip())
                if not text:
                    return _fail(WORDS["no_notes"])
                lesson.update(text=text, title=title, tainted=tainted)
                _remember(title, text, tainted)
            elif given[0] in ("text", "transcript"):
                lesson["text"] = str(args[given[0]])
                if given[0] == "transcript":
                    lesson.update(kind="transcript", tainted=True)
                _remember("Lesson from your text", lesson["text"], given[0] == "transcript")
            else:
                lesson["topic"] = str(args["topic"])
                _remember("", "")
            return T.start(lesson)
        if op in ("status", "answer", "skip", "finish") and _STATE.get("lrid"):
            if not T.status().get("open"):
                picked = _pickup_video_lesson(T)
                if picked is not None:
                    return picked
        if op == "answer":
            if not str(args.get("answer") or "").strip():
                return _fail(WORDS["no_answer"])
            return T.turn(str(args["answer"]))
        if op == "skip":
            return T.turn("skip")
        if op == "finish":
            return T.turn("stop")
        st = T.status()
        return {"ok": True, **st, "say": ("A lesson is open." if st.get("open")
                                         else "There is no lesson open.")}
    except Exception as exc:  # noqa: BLE001 - never a stack trace into speech
        return _fail(str(getattr(exc, "message", "") or "That lesson step failed."),
                     error=str(getattr(exc, "code", "") or "teach_failed"))


# ---------------------------------------------------- study cards from chat ----
# The owner's choice of 2026-12-24: chat may make study cards, after ONE approval
# card that shows every card in full. The words are the model's; the request has
# to be the owner's own (the agent sets `owner_asked`, never the model).

CARDS_DECK = "From chat"
CARDS_MAX = 20
CARDS_CHARS_MAX = 6000
CARD_ACTION = "change_own_config"
#: Stand-ins for the gate (a test's). None = jarvis_gate.
CARD_GATE: Optional[Callable] = None
CARD_TIER: Optional[Callable] = None
_CARDS_LOCK = threading.Lock()
_CARDS_THREAD: dict = {"t": None}


def _card_tier(action: str) -> str:
    if CARD_TIER is not None:
        return CARD_TIER(action)
    try:
        import jarvis_gate
        return str(jarvis_gate.tier_of(action))
    except Exception:  # noqa: BLE001 - unreadable tier: no card, nothing saved
        return "unknown"


def _card_gate(action: str, detail: dict, prompt: str):
    if CARD_GATE is not None:
        return CARD_GATE(action, detail, prompt)
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def wait_for_cards(seconds: float) -> None:
    t = _CARDS_THREAD["t"]
    if t is not None:
        t.join(seconds)


def _clean_cards(raw) -> Optional[list]:
    import jarvis_decks as D
    if not isinstance(raw, list) or not 1 <= len(raw) <= CARDS_MAX:
        return None
    out = []
    for c in raw:
        if not isinstance(c, dict):
            return None
        front, back = str(c.get("front") or "").strip(), str(c.get("back") or "").strip()
        if not front or not back or len(front) > D.FRONT_MAX or len(back) > D.BACK_MAX:
            return None
        out.append({"front": front, "back": back, "passage": "", "key_source": "model"})
    if sum(len(c["front"]) + len(c["back"]) for c in out) > CARDS_CHARS_MAX:
        return None
    return out


def _save_cards(name: str, cards: list) -> None:
    import jarvis_decks as D
    decks = D.get().list_decks()["decks"]
    did = next((d["id"] for d in decks if d["name"].strip().lower() == name.lower()), None)
    D.get().keep({"deck": did} if did else {"new_deck": name}, cards)


def make_cards(args: dict) -> dict:
    if args.get("owner_asked") is not True:
        return _fail("I only make study cards when you ask for them in your own words. "
                     "Nothing was saved.", error="not_asked")
    try:
        import jarvis_private_chat
        if jarvis_private_chat.in_private_turn() or jarvis_private_chat.in_incognito_turn():
            return _fail("This chat keeps nothing, so no study cards were saved.", error="private")
    except ImportError:
        pass
    cards = _clean_cards(args.get("cards"))
    if cards is None:
        return _fail(f"Study cards need a front and a back each, 1 to {CARDS_MAX} of them, "
                     "and short enough to read on one approval card. Nothing was saved.",
                     error="bad_cards")
    name = " ".join(str(args.get("deck") or "").split())[:60] or CARDS_DECK
    try:
        if _card_tier(CARD_ACTION) != "ask":
            return _fail("Study cards are saved only after an approval card, and this PC is "
                         "not set to show one. Nothing was saved.", error="no_card")
    except Exception:  # noqa: BLE001 - no gate, no card, no save
        return _fail("I could not put the study cards on an approval card, so nothing was "
                     "saved.", error="no_card")
    with _CARDS_LOCK:
        running = _CARDS_THREAD["t"]
        if running is not None and running.is_alive():
            return _fail("A card with study cards is already waiting. Answer that one first.",
                         error="waiting")
        lines = [f"Save these {len(cards)} study cards in your \"{name}\" deck?"]
        if args.get("outside"):
            lines.append("Atlas read outside text in this conversation, so check them.")
        lines += [f"{i}. {c['front']}\n   Answer: {c['back']}" for i, c in enumerate(cards, 1)]
        lines.append("Nothing is saved until you approve it.")
        prompt = "\n".join(lines)
        detail = {"text": prompt, "what": "study cards", "cards": len(cards),
                  "asked_in_chat": True, "leaves_this_pc": False}

        def ask() -> None:
            try:
                verdict = _card_gate(CARD_ACTION, detail, prompt)
                import jarvis_limits
                if jarvis_limits._person_said_yes(verdict):
                    _save_cards(name, cards)
            except Exception as exc:  # noqa: BLE001 - nothing kept, and said on the PC
                print(f"  quiz       study cards were not saved ({type(exc).__name__})")

        t = threading.Thread(target=contextvars.copy_context().run, args=(ask,),
                             daemon=True, name="jarvis-study-cards")
        _CARDS_THREAD["t"] = t
        t.start()
    return {"ok": True, "waiting": True,
            "say": f"I've put {len(cards)} study cards on an approval card. Nothing is saved "
                   "until you approve it."}


def run(args: dict) -> dict:
    """The one entry the tool will call: `op` picks the step (default: start when a
    source is given, else answer when an answer is given, else status)."""
    args = args if isinstance(args, dict) else {}
    op = str(args.get("op") or "").strip().lower()
    if not op:
        if any(str(args.get(k) or "").strip() for k in SOURCES + ("topic",)):
            op = "start"
        elif str(args.get("answer") or "").strip():
            op = "answer"
        else:
            op = "status"
    if op == "cards":
        return make_cards(args)
    if op not in OPS:
        return _fail("The quiz step must be one of: " + ", ".join(OPS) + ".")
    # Teaching (2026-12-09): `mode: "teach"` starts a lesson; once one is open, answer,
    # skip, status and finish are the lesson's. A quiz cannot start over a lesson.
    mode = str(args.get("mode") or "").strip().lower()
    in_lesson = lesson_open()
    if mode == "teach" or (in_lesson and op != "start") or (_STATE.get("lrid") and not _STATE.get("qid") and op != "start"):
        return _teach(args, op)
    if in_lesson and op == "start":
        return _fail("A lesson is open. Say stop to end it, then I can start a quiz.")
    return {"start": start, "answer": answer, "skip": skip,
            "status": status, "finish": finish, "notes": notes}[op](args)
