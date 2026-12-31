"""jarvis_scheduled_modes.py - scheduled modes: "every day at 9am switch to
the coding preset", "every day at 11pm turn off web search" (2026-12-22).

NEW MODULE, shipped whole. No patch, no route: a KIND of job on the one
scheduler (jarvis_schedule.register_kind), so both apps already list, pause,
resume and delete it under Coming up, and chat does the same.
Design: docs/SCHEDULED-MODES.md.

THE OWNER'S DECISION (2026-12-22, decisions.d): ONE approval card when the
mode is set up, listing every step; after that the listed steps run by
themselves. A step that uses the Internet in a way that could expose private
information asks with its own card every time.

CHANGED 2026-12-27 (the owner): the set-up card covers those Internet steps
too, until something differs; and a step that does not work stops the ones
after it until he says (unless he lets it carry on).

A STEP IS ONE OF THE OWNER'S OWN SENTENCES that jarvis_quick answers with no
AI model - the routines' rule (jarvis_routines.py). What a step may be is a
CLOSED LIST (`classify`), and anything not on it is refused when the mode is
set up and again when it runs:

  RUN    covered by the one card: a preset on this PC, turning a listed
         setting or a tool OFF, lockdown ON, quiet time, a timer, a to-do.
  CARD   turning a listed setting ON: that setting's own card still appears,
         every time. The one card does not cover it.
  ASK    reaches the Internet (weather, news, the briefing): covered by the
         set-up card since 2026-12-27 (the owner: get the yes when it is
         scheduled, pause if something differs). It asks with its own card
         when the news feeds or weather source changed, the 30 days ran out or
         Lockdown is on. A mode set up before that asks every time, as before.

So nothing here can send, buy, publish or delete, approve anything, or do a
thing that needs a fingerprint or Windows Hello: none of those is on the list.

EDITING: a mode cannot be edited (the scheduler refuses an `edit` of a kind
with its own `add`). Delete it and set it up again, which raises a new card.

LATE: a time missed because the PC was off or asleep is SKIPPED, never run
hours later - "offline at 11pm" must not happen at breakfast.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Optional

try:
    import jarvis_schedule as S
except Exception:                                    # pragma: no cover - tests
    S = None

try:
    import jarvis_framework as fw
except Exception:                                    # pragma: no cover - tests
    fw = None

KIND = "mode"
NOUN = "scheduled mode"
LOCK_SCREEN = "Atlas: a scheduled mode ran."
MAX_STEPS = 6
#: A step's card answered later than this runs nothing.
CARD_LATE = 3600.0
REPORT_NAME = "scheduled-modes.json"
MAX_NOTE = 240
#: The conversation id a step runs under, so "cancel that" in a chat can
#: never take back a step's timer.
CONVERSATION = "scheduled-mode"

RUN, CARD, ASK = "run", "card", "ask"

#: Notices and sounds: either direction is only about noise on this PC.
_EITHER = frozenset({"pc_quiet_hours", "pc_alarm_sounds", "pc_reminder_sounds",
                     "pc_briefing_notification"})
#: OFF only makes Atlas do, read or send less.
_OFF = frozenset({
    "web_search", "web_archive", "screen_picture", "headless_browser", "sandbox_exec",
    "big_coder", "big_model", "background_learning", "learn_sensitive_topics",
    "learn_paraphrase", "phone_notifications", "smartwatch_notifications",
    "lights_without_card", "forms_after_search", "website_logins", "pay_saved_card",
    "background_web_jobs", "auto_tools", "live_view", "price_radar", "media_index",
    "pictures", "app_control_pc",
})
#: ON raises that setting's OWN card, so the one card does not turn it on.
_ON_OWN_CARD = frozenset({"web_search", "screen_picture", "headless_browser",
                          "background_learning"})
_RUN_INTENTS = frozenset({"lockdown_on", "quiet_time_start", "quiet_time_end",
                          "timer_set", "todo_add"})
_ASK_INTENTS = {"weather_now": "asks a weather service on the Internet, which learns "
                               "roughly where you are",
                "news_read": "fetches news from the Internet",
                "briefing_now": "reads your calendar and email if they are set up, and "
                                "may ask services on the Internet"}
#: A sentence must have one of these to be a mode at all, so a plain timer,
#: reminder or weather sentence keeps the meaning it had.
_SWITCHES = frozenset({"preset_switch", "settings_bool", "settings_tool",
                       "settings_choice", "lockdown_on", "quiet_time_start",
                       "quiet_time_end"})

NOT_ALLOWED = ('A scheduled mode cannot do "{step}". It can switch to a preset on this PC, '
               "turn settings or tools off, turn lockdown or quiet time on, set a timer, "
               "add a to-do, and (asking each time) the weather, news or your briefing.")
CARD_NEVER = ("Nothing in a scheduled mode can send, buy, publish or delete anything, "
              "approve another card, or do anything that needs your fingerprint or "
              "Windows Hello.")


_EXTRA = re.compile(r"\b(?:and|then)\b|\bat\s+\d", re.I)


class Refused(ValueError):
    """A mode that was not set up, in words."""


def is_switch(intent) -> bool:
    n, f = getattr(intent, "name", ""), getattr(intent, "f", None) or {}
    if n == "settings_choice":
        return f.get("key") == "focus_preset"
    return n in _SWITCHES


def _preset_for(intent) -> Optional[dict]:
    """The preset on this PC a step names, or None (the cloud is not one)."""
    f = intent.f or {}
    name = f.get("name") if intent.name == "preset_switch" else f.get("value")
    try:
        import jarvis_model_knowledge as K
        got = K.preset_by_name(name)
    except Exception:
        return None
    return got if got and got.get("id") != "cloud" else None


def classify(intent) -> Optional[str]:
    """RUN, CARD, ASK, or None: not something a scheduled mode may do."""
    n, f = getattr(intent, "name", ""), getattr(intent, "f", None) or {}
    if n == "preset_switch" or (n == "settings_choice" and f.get("key") == "focus_preset"):
        return RUN if _preset_for(intent) else None
    if n == "settings_bool":
        key, on = f.get("key"), f.get("on")
        if key in _EITHER:
            return RUN
        if on is False and key in _OFF:
            return RUN
        if on is True and key in _ON_OWN_CARD:
            return CARD
        return None
    if n == "settings_tool":
        return RUN if f.get("on") is False else None
    if n in _RUN_INTENTS:
        return RUN
    if n in _ASK_INTENTS:
        return ASK
    return None


def split_text(text: str) -> list:
    return [s.strip() for s in str(text or "").split(";") if s.strip()]


def check_steps(steps: list, now: Optional[float] = None) -> list:
    """[(sentence, intent, how)] for every step, or Refused naming the one
    that is not allowed."""
    import jarvis_quick
    if not steps:
        raise Refused("A scheduled mode needs at least one step.")
    if len(steps) > MAX_STEPS:
        raise Refused(f"A scheduled mode can have up to {MAX_STEPS} steps.")
    out = []
    for step in steps:
        try:
            intent = jarvis_quick.match(step, now)
        except Exception:
            intent = None
        how = classify(intent) if intent is not None and ";" not in step else None
        if intent is not None and is_switch(intent) and _EXTRA.search(step):
            # The fast path can read "turn off web search and email Sam" as the
            # first half alone. A step says one thing, and no time of its own.
            how = None
        if how is None:
            raise Refused(NOT_ALLOWED.format(step=step))
        out.append((step, intent, how))
    return out


def does_words(intent) -> str:
    """What the step will really do, read from what was understood - never
    only the owner's sentence."""
    n, f = intent.name, intent.f or {}
    if n in ("preset_switch", "settings_choice"):
        got = _preset_for(intent) or {}
        return (f"loads the \"{got.get('title')}\" preset and ends the one that is "
                "loaded")
    if n == "settings_bool":
        name = str(f.get("key") or "").replace("pc_", "").replace("_", " ")
        return f"turns {name} {'ON' if f.get('on') else 'OFF'}"
    if n == "settings_tool":
        return f"turns the {str(f.get('tool') or '').replace('_', ' ')} tool OFF"
    return {"lockdown_on": "turns lockdown ON",
            "quiet_time_start": "starts quiet time",
            "quiet_time_end": "ends quiet time",
            "timer_set": "sets a timer",
            "todo_add": "adds to your list",
            "weather_now": "gets the weather",
            "news_read": "reads the news",
            "briefing_now": "puts your briefing together"}[n]


def _how_words(intent, how: str) -> str:
    if how == ASK:
        return (f"Runs by itself: it {_ASK_INTENTS[intent.name]}. This card covers it, "
                "and it asks again if your news feeds or weather source change.")
    if how == CARD:
        return "Its own approval card appears each time; this card does not cover it."
    return "Runs by itself."


def pin_now() -> dict:
    """Where the Internet steps go, as a fingerprint: the news feeds and the
    weather source. A change makes those steps ask again."""
    import jarvis_preapproval as PA
    try:
        import jarvis_news
        news = PA.digest(sorted(jarvis_news.feeds()))
    except Exception:
        news = "none"
    try:
        import jarvis_home
        weather = PA.digest(str(jarvis_home.weather_entity()))
    except Exception:
        weather = "none"
    return {"news": news, "weather": weather}


def card_text(rule: dict, text: str, now: float) -> str:
    lines = ["Set up a scheduled mode.", "", f"When: {S.rule_words(rule)}.", "",
             "The steps, in this order:"]
    for n, (step, intent, how) in enumerate(check_steps(split_text(text), now), 1):
        lines += [f"{n}. {step}", f"   This {does_words(intent)}.",
                  f"   {_how_words(intent, how)}"]
    lines += ["", "The next three times it will run:"]
    lines += [f"  - {S.long_date(t)}" for t in S.next_runs(rule, now)]
    lines += [
        "",
        "If you say yes, the steps marked \"Runs by itself\" do so every time, with no "
        "more cards. This is a standing approval for exactly these steps. For an Internet "
        "step it lasts 30 days, then it asks again.",
        "If a step does not work, the steps after it wait for you (you can let it carry "
        "on, under Coming up).",
        CARD_NEVER,
        "A time missed because the PC was off or asleep is skipped.",
        "To change the steps or times, delete it and set it up again: that is a new card. "
        "Pausing or deleting it is immediate, from either app or by chat.",
        "",
        "If you say no: nothing is set up.",
    ]
    return "\n".join(lines)


def add(steps: list, rule, sched=None, source: str = "quick") -> dict:
    """Check the steps, then add the job, which WAITS for its one card."""
    sched = sched or S.get()
    check_steps(steps, sched.now())
    import jarvis_preapproval as PA
    record = PA.new_record("mode", pin_now(), "", PA.default_allow())
    return sched.add_repeat(KIND, rule, "; ".join(steps), source=source, record=record)


def add_route(body: dict) -> tuple:
    """POST /api/schedule/add {"kind": "mode", "text": "a; b", "repeat": {...}}."""
    if not isinstance(body.get("repeat"), dict):
        return 400, {"ok": False, "error": "A scheduled mode repeats: give it a repeat."}
    sched = S.get()
    try:
        job = add(split_text(body.get("text")), body.get("repeat"), sched, source="app")
    except OverflowError as exc:
        return 409, {"ok": False, "error": S._sentence(exc)}
    except (ValueError, TypeError) as exc:
        return 400, {"ok": False, "error": S._sentence(exc)}
    return S._repeat_answer(job, sched.now())


def setups(sched=None) -> list:
    sched = sched or S.get()
    return [j for j in sched.listed() if j.get("kind") == KIND]


# --------------------------------------------------------------------------
#   What happened last time
# --------------------------------------------------------------------------

_LOCK = threading.Lock()


def report_path() -> Path:
    env = os.environ.get("JARVIS_SCHEDULED_MODES_FILE")
    if env:
        return Path(os.path.expanduser(env))
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR) / REPORT_NAME
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    base = Path(os.path.expanduser(env)) if env else Path(os.path.expanduser("~")) / ".openjarvis"
    return base / REPORT_NAME


def _reports() -> dict:
    try:
        got = json.loads(report_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    return got if isinstance(got, dict) else {}


def _keep(jid: str, at: float, words: str) -> None:
    with _LOCK:
        everything = _reports()
        everything[jid] = {"at": at, "words": words}
        path = report_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(everything), encoding="utf-8")
            os.replace(tmp, path)
        except Exception:
            pass


def _note(jid: str) -> str:
    got = _reports().get(str(jid))
    if not isinstance(got, dict) or not got.get("words"):
        return ""
    words = " ".join(str(got["words"]).split())
    if len(words) > MAX_NOTE:
        words = words[:MAX_NOTE - 3].rstrip() + "..."
    return f"Last run ({S.clock(float(got.get('at') or 0))}): {words}"


# --------------------------------------------------------------------------
#   Going off
# --------------------------------------------------------------------------

#: (job id, step number) of the cards waiting now, so one is never stacked on
#: another.
_ASKING: set = set()


def _live(sched, jid: str) -> Optional[dict]:
    """The job, only while it may still run: on the list, not paused, repeating."""
    job = sched.job(jid)
    if job is None or job.get("kind") != KIND or job.get("state") != "active" \
            or not job.get("repeats"):
        return None
    return job


def _was_late(sched, jid: str) -> bool:
    with sched._lock, sched._db() as c:
        row = sched._row(c, jid)
    return bool(row is not None and row["late"])


def mode_names_preset(jid: str, preset_id: str, sched=None) -> bool:
    """True only while this mode is approved, not paused, and one of its own
    steps names this preset (jarvis_presets.apply_for_scheduled_mode asks)."""
    job = _live(sched or S.get(), jid)
    if job is None:
        return False
    import jarvis_quick
    for step in split_text(job.get("text")):
        intent = jarvis_quick.match(step)
        if intent is not None and classify(intent) == RUN \
                and intent.name in ("preset_switch", "settings_choice") \
                and _preset_for(intent).get("id") == preset_id:
            return True
    return False


def _do(sched, intent, how: str, jid: str) -> tuple:
    """Run one step through the code the owner's own words or tap reach.
    (did it work, the words for it)."""
    if how == RUN and intent.name in ("preset_switch", "settings_choice"):
        got = _preset_for(intent)
        import jarvis_presets
        # The road a tap on the apps' preset buttons takes (no switch_model
        # card): the mode's own approved card stands for that tap.
        code, out = jarvis_presets.apply_for_scheduled_mode(got["id"], jid)
        if code in (200, 202) and out.get("ok") is True:
            return True, f"Switched to the {got['title']} preset."
        return False, str(out.get("error") or out.get("message")
                          or "The preset was not applied.")
    import jarvis_quick
    result = jarvis_quick.run(intent, sched, sched.now(), conversation=CONVERSATION)
    if result is None:
        return False, "Atlas could not do this step."
    return True, str(result.reply or "Done.").strip()


def _covered(sched, jid: str) -> list:
    """Why this mode's Internet steps must ask this time; [] when its set-up
    card still covers them (2026-12-27, jarvis_preapproval.py)."""
    import jarvis_preapproval as PA
    record = sched.approval(jid)
    if not record:
        return ["It was set up before Internet steps could be approved ahead."]
    why = PA.deviations(record, now=sched.now(), due=None, fp=record.get("fp", ""),
                        facts=pin_now(), lockdown=S._lockdown())
    return [sentence for _code, sentence in why]


def _repin(sched, jid: str) -> None:
    """A yes to an Internet step's card after a change covers it from now."""
    import jarvis_preapproval as PA
    record = sched.approval(jid)
    if not record or record.get("damaged"):
        return
    fresh = PA.approved(dict(record, pin=pin_now()), now=sched.now(), due=None,
                        repeats=True)
    sched._keep_approval(jid, fresh)


def _approved(sched, jid: str, n: int, step: str, intent, why: list) -> str:
    """"" when the owner said yes to this run of an ASK step, else why not."""
    if (jid, n) in _ASKING:
        return "skipped: its last card is still waiting"
    text = "\n".join([
        "A scheduled mode wants to do one step that uses the Internet.",
        "",
        f"Step: {step}",
        f"What it does: it {_ASK_INTENTS[intent.name]}.",
        "Why it asks: " + " ".join(why),
        "",
        "If you say yes, it runs once, now. If you say no, only this step is skipped.",
    ])
    if sched._tier_of(S.ACTION_SCHEDULE) != "ask":
        return "skipped: your settings do not let a card be asked for it"
    asked = sched.now()
    _ASKING.add((jid, n))
    try:
        v = sched._gate(S.ACTION_SCHEDULE, {"text": text, "what": "run a scheduled step",
                                            "leaves_this_pc": True, "job": jid}, text)
    except Exception:
        return "skipped: the card could not be raised"
    finally:
        _ASKING.discard((jid, n))
    if not (getattr(v, "allowed", False) is True and getattr(v, "tier", "") == "ask"
            and getattr(v, "outcome", None) in (None, "approved")):
        return "skipped: not approved"
    if sched.now() - asked > CARD_LATE:
        return "skipped: the card was answered more than an hour later"
    return ""


def _stopped(sched, jid: str, failed_at: int, rest: list) -> bool:
    """A step did not work: ask before running the steps after it. True for yes."""
    if sched._tier_of(S.ACTION_SCHEDULE) != "ask" or (jid, "rest") in _ASKING:
        return False
    text = "\n".join([
        f"A scheduled mode stopped: step {failed_at} did not work.",
        "",
        "Still to do:",
        *[f"{n}. {step}" for n, step in rest],
        "",
        "If you say yes, they run once, now. If you say no, they are skipped.",
    ])
    asked = sched.now()
    _ASKING.add((jid, "rest"))
    try:
        v = sched._gate(S.ACTION_SCHEDULE, {"what": "run the rest of a scheduled mode",
                                            "leaves_this_pc": True, "job": jid}, text)
    except Exception:
        return False
    finally:
        _ASKING.discard((jid, "rest"))
    return (getattr(v, "allowed", False) is True and getattr(v, "tier", "") == "ask"
            and getattr(v, "outcome", None) in (None, "approved")
            and sched.now() - asked <= CARD_LATE)


def run(jid: str, sched=None) -> list:
    """Run one firing of one mode. A mode approved ahead (2026-12-27) runs
    its steps in order and stops at one that does not work. Returns
    [(step, words)]."""
    sched = sched or S.get()
    job = _live(sched, jid)
    if job is None:
        return []
    now = sched.now()
    if _was_late(sched, jid):
        _finish(sched, jid, now, "Skipped: the PC was off or asleep at its time.")
        return []
    try:
        import jarvis_quick
    except Exception:
        return []
    done = []
    later = []
    steps = list(enumerate(split_text(job.get("text")), 1))
    record = sched.approval(jid)
    stop_on_fail = bool(record) and not (record.get("allow") or {}).get("keep_going")
    stopped = False

    def one(n, step, intent, how) -> bool:
        try:
            ok, words = _do(sched, intent, how, jid)
        except Exception as exc:
            ok, words = False, f"failed ({type(exc).__name__})"
        done.append((n, step, words))
        return ok

    def after_failure(n: int) -> bool:
        """True when the rest may run."""
        rest = [(m, text) for m, text in steps if m > n]
        if not rest or _stopped(sched, jid, n, rest):
            return True
        done.extend((m, text, f"waited: step {n} did not work") for m, text in rest)
        return False

    for n, step in steps:
        if _live(sched, jid) is None or stopped:
            break
        try:
            # Checked again at every run: what is allowed is today's list.
            _, intent, how = check_steps([step], sched.now())[0]
        except Exception:
            done.append((n, step, "skipped: this can no longer be scheduled"))
            continue
        if how == ASK and not record:
            later.append((n, step, intent))     # an older mode: asks, last
            continue
        if how == ASK:
            why = _covered(sched, jid)
            if why:
                refused = _approved(sched, jid, n, step, intent, why)
                if not refused and _live(sched, jid) is None:
                    refused = "skipped: the mode was paused or deleted"
                if refused:
                    done.append((n, step, refused))
                    continue
                _repin(sched, jid)
        if not one(n, step, intent, how) and stop_on_fail:
            stopped = not after_failure(n)
    for n, step, intent in later:
        if _live(sched, jid) is None:
            break
        why = _approved(sched, jid, n, step, intent,
                        [f"it {_ASK_INTENTS[intent.name]}."])
        if not why and _live(sched, jid) is None:
            why = "skipped: the mode was paused or deleted"
        if why:
            done.append((n, step, why))
            continue
        one(n, step, intent, ASK)
    done.sort(key=lambda d: d[0])
    if done:
        _finish(sched, jid, now, " ".join(f"{n}. {step}: {words}" for n, step, words in done))
    return [(step, words) for _, step, words in done]


def _finish(sched, jid: str, at: float, words: str) -> None:
    _keep(jid, at, words)
    try:
        if fw is not None:
            fw.audit_log("scheduled_mode.ran", {"id": jid})
    except Exception:
        pass
    sched._publish("schedule", {"id": jid, "kind": KIND, "state": "fired", "notify": True,
                                "text": words[:600], "fired_at": at, "late": False})


def _on_fire(jid: str) -> None:
    run(jid)


if S is not None:
    S.register_kind(KIND, NOUN, LOCK_SCREEN, has_text=True, repeatable=True, notify=False,
                    card=card_text, add=add_route, on_fire=_on_fire, note=_note,
                    what="set up a scheduled mode (a standing approval for its steps)")
