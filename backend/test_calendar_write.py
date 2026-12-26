"""test_calendar_write.py - the `calendar_write` chat tool (2026-12-26).

    python3 backend/test_calendar_write.py

The owner approved creating and changing calendar events by asking in chat,
with an approval card. This suite proves:

  * the plan writes nothing, and its card shows every value that will be saved;
  * a yes does exactly what the card showed, and nothing else does it;
  * an event that changed while the card waited is left alone;
  * nothing to approve (calendar off, a time that has passed, no event or
    several) raises no card at all;
  * through the real `_one_call`: a denied card writes nothing, a loosened
    tier still cannot write with nobody asked, and event titles named back to
    the model are marked as calendar reading.

Hermetic: a temporary settings folder, a recording gate, no model, no network.
The owner's `~/.openjarvis` is never read or written.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)

TMP = Path(tempfile.mkdtemp(prefix="jarvis-cal-write-"))
CFG = TMP / "config"
CFG.mkdir(parents=True, exist_ok=True)
(TMP / "logs").mkdir(parents=True, exist_ok=True)
os.environ["JARVIS_CONTENT_RISK_STATE"] = str(TMP / "content-risk.json")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CFG)
os.environ["JARVIS_CONFIG_DIR"] = str(CFG)
os.environ["JARVIS_LOG_DIR"] = str(TMP / "logs")

sys.path.append(str(HERE / "rebuilt"))
sys.path.append(str(HERE.parent / "jarvis-backend"))

import jarvis_agent as AG  # noqa: E402
import jarvis_framework as FW  # noqa: E402
import jarvis_local_calendar as LC  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (("\n      " + str(detail)) if (detail and not cond) else ""))


def day(n: int) -> str:
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


def stored() -> list:
    return [LC._view(r) for r in LC._all_rows()]


def wipe() -> None:
    for ev in stored():
        LC.handle_act({"id": ev["id"], "do": "delete"})


def tiers(value: str) -> None:
    toml = CFG / "jarvis-framework.toml"
    os.environ["JARVIS_FRAMEWORK_TOML"] = str(toml)
    toml.write_text('[autonomy]\nunknown_action_tier = "ask"\n\n[autonomy.tiers]\n'
                    f'calendar_write = "{value}"\n', encoding="utf-8")
    FW.reload_framework()


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.action, self.request_id, self.reason = None, None, f"tier is {tier}"


class Gate:
    def __init__(self, allowed=True, tier="ask", outcome="approved", before=None):
        self.answer = (allowed, tier, outcome)
        self.before = before
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append({"action": action, "text": (detail or {}).get("text", ""),
                           "prompt": prompt, "stored": len(stored())})
        if self.before:
            self.before()
        return Verdict(*self.answer)


class Out:
    gone = False

    def set_status(self, status):
        pass

    def card_answered(self, verdict):
        return None


def drive(args, *, gate=None, watch=None):
    gate = gate or Gate()
    watch = watch or AG._TurnWatch()
    convo, steps = [], []
    AG._one_call({"id": "1", "function": {"name": "calendar_write",
                                          "arguments": json.dumps(args)}},
                 ["calendar_write"], convo, steps, gate, None, Out(),
                 lambda *a, **k: None, watch=watch)
    sent = json.loads(convo[0]["content"]) if convo else {}
    return gate, sent, watch


def t_the_plan_writes_nothing_and_shows_everything():
    wipe()
    state, card = Q.calendar_write_plan(
        {"do": "add", "title": "Dentist", "date": day(3), "time": "15:00", "minutes": 45,
         "place": "Main Street", "notes": "Bring the form", "remind_minutes": 30,
         "repeat": "weekly"})
    check("a plan stores nothing", stored() == [], stored())
    for words in ("Dentist", "15:00 to 15:45", "Main Street", "Bring the form",
                  "30 minutes before", "every week", "not Google",
                  "Nothing changes unless you approve it"):
        check(f"the card shows {words!r}", words in card, card)
    out = Q.calendar_write_run(state)
    ev = stored()[0] if stored() else {}
    check("running the plan saves exactly those values",
          out.get("ok") and ev.get("title") == "Dentist" and ev.get("date") == day(3)
          and ev.get("time") == "15:00" and ev.get("end_time") == "15:45"
          and ev.get("place") == "Main Street" and ev.get("notes") == "Bring the form"
          and ev.get("remind_minutes") == 30 and ev.get("recurrence") == "weekly",
          (out, ev))


def t_words_for_the_time_and_empty_arguments():
    wipe()
    state, _ = Q.calendar_write_plan({"do": "add", "title": "Study", "when": "tomorrow at 3pm",
                                      "place": "", "end_time": "", "notes": ""})
    check("\"tomorrow at 3pm\" is read",
          state.get("body", {}).get("date") == day(1) and state["body"].get("time") == "15:00",
          state)
    check("empty strings a model sends are not values",
          not ({"place", "end_time", "notes"} & set(state.get("body", {}))), state)
    state, card = Q.calendar_write_plan({"do": "add", "title": "Holiday", "date": day(5)})
    check("no time means all day", state.get("body", {}).get("all_day") is True
          and "all day" in card, (state, card))


def t_twelve_is_noon():
    wipe()
    state, card = Q.calendar_write_plan({"do": "add", "title": "Lunch", "date": day(2),
                                         "time": "12:00", "end_time": "13:00"})
    check("\"12:00\" is noon, not midnight",
          state.get("body", {}).get("time") == "12:00"
          and state["body"].get("end_time") == "13:00", (state, card))


def t_change_and_remove():
    wipe()
    LC.handle_add({"title": "Dentist", "date": day(3), "time": "15:00", "end_time": "16:00"})
    state, card = Q.calendar_write_plan({"do": "change", "title": "dentist", "date": day(8)})
    check("a move shows before and after", "Now:" in card and "After:" in card, card)
    check("... and stores nothing yet", stored()[0]["date"] == day(3))
    out = Q.calendar_write_run(state)
    ev = stored()[0]
    check("a move keeps the time and the length",
          out.get("ok") and (ev["date"], ev["time"], ev["end_time"]) == (day(8), "15:00", "16:00"),
          (out, ev))
    state, card = Q.calendar_write_plan({"do": "change", "title": "dentist",
                                         "new_title": "Dentist checkup", "time": "09:30"})
    out = Q.calendar_write_run(state)
    ev = stored()[0]
    check("a new name and start time, same length",
          (ev["title"], ev["time"], ev["end_time"]) == ("Dentist checkup", "09:30", "10:30"),
          (out, ev))
    state, card = Q.calendar_write_plan({"do": "remove", "title": "dentist"})
    check("a removal says it cannot be undone", "cannot be undone" in card, card)
    check("... and removes nothing yet", len(stored()) == 1)
    out = Q.calendar_write_run(state)
    check("... and removes it after the yes", out.get("ok") and stored() == [], out)


def t_nothing_to_approve():
    wipe()
    LC.handle_add({"title": "Sam lunch", "date": day(2), "time": "12:00"})
    LC.handle_add({"title": "Sam call", "date": day(4), "time": "10:00"})
    for name, args in (
            ("a time that has passed", {"do": "add", "title": "Old", "date": "2020-01-01"}),
            ("a day that cannot be read", {"do": "add", "title": "X", "date": "soon"}),
            ("no matching event", {"do": "remove", "title": "dentist"}),
            ("several matching events", {"do": "remove", "title": "sam"}),
            ("a change to what is already there",
             {"do": "change", "title": "sam lunch", "time": "12:00"}),
            ("an unknown verb", {"do": "wipe", "title": "sam"})):
        state, _card = Q.calendar_write_plan(args)
        check(f"{name}: a problem, not a plan", bool(state.get("problem")), state)
        check(f"... and running it does nothing", not Q.calendar_write_run(state).get("ok"))
    state, _ = Q.calendar_write_plan({"do": "remove", "title": "sam", "on": day(4)})
    check("`on` picks one of several", state.get("do") == "remove", state)
    check("... and nothing was removed by any of this", len(stored()) == 2, stored())
    LC.set_on(False)
    state, _ = Q.calendar_write_plan({"do": "add", "title": "Y", "date": day(2)})
    check("the calendar switched off: a problem", bool(state.get("problem")), state)
    LC.set_on(True)


def t_an_event_that_changed_while_the_card_waited_is_left_alone():
    wipe()
    LC.handle_add({"title": "Gym", "date": day(2), "time": "07:00"})
    state, _ = Q.calendar_write_plan({"do": "remove", "title": "gym"})
    time.sleep(0.01)
    LC.handle_act({"id": state["id"], "do": "update", "time": "08:00"})
    out = Q.calendar_write_run(state)
    check("a changed event is not removed", not out.get("ok") and len(stored()) == 1, out)


def t_through_the_agent_a_card_every_time():
    tiers("ask")
    wipe()
    args = {"do": "add", "title": "Study", "date": day(1), "time": "14:00"}
    gate, sent, _w = drive(args)
    check("one card, under the tool's own action",
          [c["action"] for c in gate.calls] == ["calendar_write"], gate.calls)
    check("... showing the plan's own words, nothing saved yet",
          gate.calls and "Add this event" in gate.calls[0]["text"]
          and gate.calls[0]["stored"] == 0, gate.calls)
    check("... and after the yes the event is there",
          sent.get("ok") and [e["title"] for e in stored()] == ["Study"], sent)

    wipe()
    gate, sent, _w = drive(args, gate=Gate(allowed=False, outcome="denied"))
    check("a denied card writes nothing", stored() == [] and not sent.get("ok"), sent)

    tiers("auto")
    gate, sent, _w = drive(args, gate=Gate(allowed=True, tier="auto", outcome="auto"))
    check("a loosened tier still writes nothing with nobody asked",
          stored() == [] and not sent.get("ok"), sent)
    tiers("ask")

    wipe()
    watch = AG._TurnWatch(tainted=True)
    gate, sent, _w = drive(args, watch=watch)
    check("after outside text the card says so, about the calendar and not notes",
          gate.calls and "read outside text" in gate.calls[0]["text"]
          and "changing your calendar" in gate.calls[0]["text"]
          and "notes" not in gate.calls[0]["text"].split("read outside text")[1], gate.calls)


def t_no_card_when_there_is_nothing_to_approve():
    tiers("ask")
    wipe()
    LC.handle_add({"title": "Sam lunch", "date": day(2), "time": "12:00"})
    LC.handle_add({"title": "Sam call", "date": day(4), "time": "10:00"})
    gate, sent, watch = drive({"do": "remove", "title": "sam"})
    check("several events: no card", gate.calls == [], gate.calls)
    check("... the model is told which fit", "Sam lunch" in json.dumps(sent)
          and "Sam call" in json.dumps(sent), sent)
    check("... and that is marked as calendar reading", "calendar_read" in watch.read,
          watch.read)
    gate, sent, watch = drive({"do": "add", "title": "Old", "date": "2020-01-01"})
    check("a passed time: no card, and nothing marked as read",
          gate.calls == [] and watch.read == {} and "passed" in json.dumps(sent), sent)


def t_it_is_covered_by_the_standing_rules():
    check("the tool is a calendar write the outside-text rule covers",
          AG.CALENDAR_WRITE_TOOL in AG.NOTE_WRITES)
    check("... and only ever runs on a person's yes",
          AG.CALENDAR_WRITE_TOOL in AG.NEEDS_A_PERSON)
    import jarvis_gate as JG
    check("the gate knows the action",
          JG.action_for_tool("calendar_write", {})[0] == "calendar_write")


def main() -> int:
    for t in (t_the_plan_writes_nothing_and_shows_everything,
              t_words_for_the_time_and_empty_arguments,
              t_twelve_is_noon,
              t_change_and_remove,
              t_nothing_to_approve,
              t_an_event_that_changed_while_the_card_waited_is_left_alone,
              t_through_the_agent_a_card_every_time,
              t_no_card_when_there_is_nothing_to_approve,
              t_it_is_covered_by_the_standing_rules):
        try:
            t()
        except Exception as exc:                            # noqa: BLE001
            check(f"{t.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
