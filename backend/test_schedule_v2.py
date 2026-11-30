#!/usr/bin/env python3
"""test_schedule_v2.py - PR-S1: the schedule tool schemas and the operations
the scheduler engine already had.

    python -B backend/test_schedule_v2.py

WHAT THIS PROVES, against the real modules (no fakes where the engine is the
authority):
  * `set_reminder`'s schema carries `when_iso`, `repeat.every` includes
    `"month"` and `repeat.day_of_month` exists; a repeating call needs no
    `when` (the repeat itself is the time);
  * `when_iso` takes STRICT precedence over a plain-English `when`, and an
    invalid `when_iso` is a refusal that never falls back to the words;
  * a monthly rule reaches the engine as its own rule key `day`;
  * `todo_add` stores a named list, a due date and a priority in the engine's
    existing `extra` column, and `coming_up` filters by list and kind;
  * `snooze_scheduled` and `edit_scheduled` run the engine's EXISTING
    `snoozed`/`edit`/`pause`/`resume` verbs, one job at a time, ambiguous
    words change nothing;
  * `SNOOZE_SHOWN == FIRED_KEEP` (a missed thing still shown can be snoozed);
  * both new tools are real tools in `TOOLS`, dispatched as scheduler tools,
    and carry the "failed write" honesty entries.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jarvis_agent as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

NOW = S.wall_to_epoch(2026, 11, 30, 12, 0)
PASS = 0
FAIL = 0


def check(name: str, cond, detail="") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print("ok    %s" % name)
    else:
        FAIL += 1
        print("FAIL  %s%s" % (name, ("  (%s)" % (detail,)) if detail else ""))


class FakeSched:
    """The engine surface `_schedule_run` uses, with every call recorded."""

    def __init__(self):
        self.at = []
        self.repeats = []
        self.acts = []
        self.todo_calls = []
        self.jobs = {}
        self.listed_rows = []
        self.todo_rows = []
        self.fired_rows = []

    def add_at(self, kind, at, text, source="x", **kw):
        self.at.append({"kind": kind, "at": at, "text": text})
        return {"id": "j-at", "text": text, "state": "active"}

    def add_repeat(self, kind, rule, text, source="x", **kw):
        self.repeats.append({"kind": kind, "rule": rule, "text": text})
        return {"id": "j-rep", "text": text, "state": "active", "rule": rule,
                "kind": kind, "due": None, "next": []}

    def add_todo(self, text, source="x", list_name=None, due=None, priority=None):
        item = {"id": "j-todo", "kind": "todo", "text": text, "state": "active",
                "list_name": list_name or "", "due_date": due or "",
                "priority": priority or ""}
        self.jobs["j-todo"] = item
        self.todo_rows.append(item)
        return item

    def job(self, jid):
        return self.jobs.get(str(jid))

    def listed(self):
        return list(self.listed_rows)

    def todos(self, list_name=None):
        self.todo_calls.append(list_name)
        if list_name is None:
            return list(self.todo_rows)
        return [t for t in self.todo_rows if t.get("list_name") == list_name]

    def went_off(self, now=None):
        return list(self.fired_rows)

    def act(self, jid, do, seconds=None, fields=None):
        self.acts.append({"id": jid, "do": do, "seconds": seconds, "fields": fields})
        return 200, {"ok": True, "said": "%s done" % do}


def t_set_reminder_schema():
    params = A.TOOLS["set_reminder"].parameters
    props = params.get("properties") or {}
    check("set_reminder has a when_iso property", "when_iso" in props)
    check("set_reminder requires text (a time is required by the tool itself, "
          "because a repeat supplies it)",
          params.get("required") == ["text"])
    every = ((props.get("repeat") or {}).get("properties") or {}).get("every") or {}
    check("repeat.every can be month", "month" in (every.get("enum") or []))
    check("repeat has day_of_month",
          "day_of_month" in (((props.get("repeat") or {}).get("properties") or {})))


def t_when_iso_wins():
    sched = FakeSched()
    out = A._schedule_run("set_reminder",
                          {"text": "pay rent", "when": "tomorrow at 6pm",
                           "when_iso": "2026-12-01T09:30"}, sched, NOW)
    check("a reminder with when_iso is set", out.get("ok") is True, out)
    want = S.wall_to_epoch(2026, 12, 1, 9, 30)
    check("when_iso wins over the plain-English when",
          sched.at and sched.at[0]["at"] == want, sched.at)
    bad = FakeSched()
    out = A._schedule_run("set_reminder",
                          {"text": "pay rent", "when": "tomorrow at 6pm",
                           "when_iso": "2026-13-40T99:99"}, bad, NOW)
    check("an invalid when_iso is a refusal, not a fall back", out.get("ok") is False)
    check("... and the words were not used", not bad.at)


def t_repeat_month():
    sched = FakeSched()
    out = A._schedule_run("set_reminder",
                          {"text": "pay rent", "when": "whenever",
                           "repeat": {"every": "month", "at": "09:00",
                                      "day_of_month": 1}}, sched, NOW)
    check("a monthly reminder is set", out.get("ok") is True, out)
    check("day_of_month reaches the engine as its own rule key `day`",
          sched.repeats and sched.repeats[0]["rule"] ==
          {"every": "month", "at": "09:00", "day": 1}, sched.repeats)
    sched2 = FakeSched()
    out = A._schedule_run("set_reminder",
                          {"text": "water plants",
                           "repeat": {"every": "week", "at": "09:00", "days": [0]}},
                          sched2, NOW)
    check("a repeating reminder needs no `when` (the repeat is the time)",
          out.get("ok") is True and sched2.repeats, out)
    sched3 = FakeSched()
    out = A._schedule_run("set_reminder", {"text": "nothing"}, sched3, NOW)
    check("a one-off reminder with no time at all is refused", out.get("ok") is False)
    check("... with the plain sentence", "say when" in str(out.get("error")), out)


def t_engine_month_rule():
    rule = S.check_rule({"every": "month", "at": "09:00", "day": 1}, now=NOW)
    check("the engine accepts a monthly rule", rule ==
          {"every": "month", "at": "09:00", "day": 1}, rule)
    nxt = S.next_run(rule, NOW)
    check("the monthly rule's next run is the 1st of a month",
          S.clock(nxt) != "" and S.wall_to_epoch(2026, 12, 1, 9, 0) == nxt, S.clock(nxt))


def t_todo_extras():
    sched = FakeSched()
    out = A._schedule_run("todo_add",
                          {"text": "milk", "list_name": "shopping",
                           "due": "2026-12-05", "priority": "high"}, sched, NOW)
    check("todo_add with extras is added", out.get("ok") is True, out)
    item = sched.todo_rows[-1] if sched.todo_rows else {}
    check("... on the named list", item.get("list_name") == "shopping", item)
    check("... with the due date", item.get("due_date") == "2026-12-05", item)
    check("... with the priority", item.get("priority") == "high", item)
    check("... and the confirmation says the list", "shopping" in str(out.get("said")))

    sched = FakeSched()
    out = A._schedule_run("coming_up",
                          {"filter": "todos", "list_name": "shopping"}, sched, NOW)
    check("coming_up(filter=todos) lists only to-dos", out.get("ok") is True and
          out.get("coming_up") == [] and out.get("todo") is not None, out)
    check("... and asks the engine for that one list", sched.todo_calls == ["shopping"],
          sched.todo_calls)

    sched = FakeSched()
    out = A._schedule_run("coming_up", {"filter": "nonsense"}, sched, NOW)
    check("an unknown coming_up filter is refused", out.get("ok") is False)


def t_snooze():
    sched = FakeSched()
    sched.fired_rows = [{"id": "f1", "kind": "reminder", "text": "water the plants",
                         "state": "fired", "when": "an hour ago"}]
    out = A._schedule_run("snooze_scheduled", {"text": "water the plants",
                                               "minutes": 15}, sched, NOW)
    check("a missed reminder can be snoozed by its words", out.get("ok") is True, out)
    check("... through the engine's own snooze verb for 15 minutes",
          sched.acts and sched.acts[-1]["do"] == "snooze"
          and sched.acts[-1]["seconds"] == 900, sched.acts)
    sched.fired_rows = [{"id": "f1", "kind": "reminder", "text": "alpha bravo"},
                        {"id": "f2", "kind": "reminder", "text": "alpha charlie"}]
    out = A._schedule_run("snooze_scheduled", {"text": "alpha"}, sched, NOW)
    check("an ambiguous words match snoozes nothing", out.get("ok") is False and
          len(sched.acts) == 1, out)
    out = A._schedule_run("snooze_scheduled", {"text": "alpha", "minutes": 0}, sched, NOW)
    check("a snooze shorter than a minute is refused", out.get("ok") is False)


def t_edit():
    sched = FakeSched()
    job = {"id": "r1", "kind": "reminder", "text": "dentist", "state": "active"}
    sched.listed_rows = [job]
    sched.jobs["r1"] = job
    out = A._schedule_run("edit_scheduled", {"text": "dentist", "action": "pause"},
                          sched, NOW)
    check("a job can be paused by its words", out.get("ok") is True and
          sched.acts[-1]["do"] == "pause", (out, sched.acts))
    out = A._schedule_run("edit_scheduled",
                          {"id": "r1", "new_text": "dentist, 3pm"}, sched, NOW)
    check("a job can be renamed through the engine's edit verb",
          out.get("ok") is True and sched.acts[-1]["fields"] == {"text": "dentist, 3pm"},
          sched.acts)
    out = A._schedule_run("edit_scheduled",
                          {"id": "r1", "new_when_iso": "2026-12-02T15:00"}, sched, NOW)
    check("a job can be rescheduled with an exact time",
          out.get("ok") is True and sched.acts[-1]["fields"] ==
          {"when": S.wall_to_epoch(2026, 12, 2, 15, 0)}, sched.acts)
    out = A._schedule_run("edit_scheduled", {"id": "r1"}, sched, NOW)
    check("an edit with nothing to change is refused", out.get("ok") is False)
    out = A._schedule_run("edit_scheduled", {"text": "not there"}, sched, NOW)
    check("no matching job changes nothing", out.get("ok") is False)


def t_engine_todo_extras():
    with tempfile.TemporaryDirectory() as tmp:
        sched = S.Scheduler(Path(tmp) / "schedule.db", clock=lambda: NOW)
        item = sched.add_todo("milk", source="test", list_name="shopping",
                              due="2026-12-05", priority="high")
        plain = sched.add_todo("call the dentist", source="test")
        view = sched.job(item["id"])
        check("the engine stores list_name", view.get("list_name") == "shopping", view)
        check("the engine stores the due date", view.get("due_date") == "2026-12-05", view)
        check("the engine stores the priority", view.get("priority") == "high", view)
        check("a plain to-do's view is unchanged (no list/priority keys)",
              "list_name" not in sched.job(plain["id"])
              and "priority" not in sched.job(plain["id"]), sched.job(plain["id"]))
        check("todos(list_name=...) filters to one list",
              [t["id"] for t in sched.todos(list_name="shopping")] == [item["id"]])
        check("todos() returns both", len(sched.todos()) == 2)
        try:
            sched.add_todo("bad", source="test", due="not-a-date")
            bad_due = False
        except ValueError:
            bad_due = True
        check("a due date that is not YYYY-MM-DD is refused", bad_due)
        try:
            sched.add_todo("bad", source="test", priority="urgent")
            bad_pri = False
        except ValueError:
            bad_pri = True
        check("an unknown priority is refused", bad_pri)


def t_tools_registered():
    for name in ("snooze_scheduled", "edit_scheduled"):
        check("%s is a real tool with a schema" % name, name in A.TOOLS and
              isinstance(A.TOOLS[name].parameters, dict))
        check("%s runs through the scheduler tools path" % name, name in A.SCHEDULE_TOOLS)
        check("%s counts as a write for the honesty rule" % name,
              name in A.SCHEDULE_WRITE_TOOLS)
        check("%s has its not-done sentence" % name, name in A.SCHEDULE_NOT_DONE)


def t_snooze_window():
    check("SNOOZE_SHOWN equals FIRED_KEEP (a shown missed thing can move)",
          S.SNOOZE_SHOWN == S.FIRED_KEEP == 24 * 3600.0,
          (S.SNOOZE_SHOWN, S.FIRED_KEEP))


def main() -> int:
    global PASS, FAIL
    for fn in (t_set_reminder_schema, t_when_iso_wins, t_repeat_month,
               t_engine_month_rule, t_todo_extras, t_snooze, t_edit,
               t_engine_todo_extras, t_tools_registered, t_snooze_window):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a raised check is a failed check
            FAIL += 1
            print("FAIL  %s raised %s: %s" % (fn.__name__, type(exc).__name__, exc))
    print("\nPASS %d  FAIL %d" % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
