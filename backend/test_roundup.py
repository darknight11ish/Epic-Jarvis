"""The daily roundup (2026-12-13): a `roundup` kind on the one scheduler whose
words are the day's counts, and the model-free chat path.

What this proves:
  - the counts read what went off since local midnight (minus the roundup
    itself), and the words are plain numbers, never contents;
  - a quiet day still says so;
  - chat understands "send me a daily roundup every day at 8 pm", "when is my
    roundup", "stop my daily roundup" and "give me my roundup", and leaves
    unrelated sentences alone;
  - the kind is registered the repo's way: listed, repeatable, no words of its
    own, a fixed lock-screen line, loaded before the loop;
  - a repeating roundup raises ONE schedule_repeat card; a one-off none;
  - firing sends one event whose text is that day's counts;
  - the two-file rule and both apps' words.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-roundup-"))
# Before anything imports jarvis_framework: its CONFIG_DIR is read once.
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_roundup.py", "jarvis_schedule.py", "jarvis_quick.py")

if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_schedule as S  # noqa: E402
import jarvis_roundup as R  # noqa: E402
import jarvis_quick as K  # noqa: E402

PASSED, FAILED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def local(y, mo, d, hh, mm):
    return S.wall_to_epoch(y, mo, d, hh, mm)


class World:
    """A scheduler with a hand-moved clock, a gate that records, the bus
    captured. Nothing opens a socket and nothing needs a model."""

    def __init__(self, t, *, answer="approved", tier="ask", name="w"):
        self.clock = Clock(t)
        self.events, self.cards = [], []
        self.answer, self.tier = answer, tier
        path = _TMP / f"{name}-{len(os.listdir(_TMP))}.db"
        self.s = S.Scheduler(path, clock=self.clock, gate=self.gate, tier_of=lambda a: self.tier,
                             spawn=lambda fn: fn(), publish=lambda k, d: self.events.append((k, d)))

    def gate(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        if self.answer == "approved":
            return Verdict(True, "ask", "approved")
        return Verdict(False, "ask", self.answer)

    def fired(self):
        return [d for k, d in self.events if k == "schedule" and d.get("state") == "fired"]



# --------------------------------------------------------------------------
#   The words
# --------------------------------------------------------------------------

def t_the_words_are_counts_and_a_quiet_day_says_so():
    check("a quiet day says so", R.words({}) == R.NOTHING, R.words({}))
    c = {"went_off": 3, "matched": 1, "timed_out": 0, "facts": 2, "waiting": 1}
    w = R.words(c)
    check("the counts are plain sentences",
          w == "Today: 3 things went off, 1 watch matched and 2 facts saved automatically. "
               "1 decision is waiting for your yes.", w)
    check("only waiting still makes a roundup",
          R.words({"waiting": 2}) == "2 decisions are waiting for your yes.", R.words({"waiting": 2}))
    check("an unreadable source is left out, not guessed",
          R.words({"went_off": None, "facts": 1}) == "Today: 1 fact saved automatically.")


def t_counts_read_what_went_off_today_but_not_the_roundup_itself():
    w = World(local(2026, 12, 13, 7, 0), name="counts")
    w.s.add_at("reminder", local(2026, 12, 13, 9, 0), "call the vet")
    w.s.add_at("reminder", local(2026, 12, 13, 10, 0), "water plants")
    w.s.add_at(R.KIND, local(2026, 12, 13, 20, 0))
    w.clock.t = local(2026, 12, 13, 20, 0) + 1
    w.s.tick()
    c = R.counts(w.s, w.clock.t)
    check("two reminders went off today, and the roundup is not counted",
          c["went_off"] == 2, str(c))
    w.clock.t = local(2026, 12, 14, 8, 0)
    c2 = R.counts(w.s, w.clock.t)
    check("yesterday's are not today's", c2["went_off"] == 0, str(c2))
    check("the day starts at local midnight",
          R.day_start(local(2026, 12, 13, 20, 0)) == local(2026, 12, 13, 0, 0))


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------

def t_chat_sets_up_lists_stops_and_reads_the_roundup():
    now = local(2026, 12, 13, 9, 0)
    got = K.match("send me a daily roundup every day at 8 pm", now)
    check("a repeating roundup is one sentence",
          got is not None and got.name == "roundup_set" and got.f["when"].rule is not None, str(got))
    one = K.match("set up a roundup tomorrow at 9 pm", now)
    check("a one-off roundup is understood too",
          one is not None and one.name == "roundup_set" and one.f["when"].rule is None, str(one))
    bare = K.match("turn on the daily roundup", now)
    check("turning it on with no time asks for one",
          bare is not None and bare.name == "roundup_set" and bare.f["when"] is None, str(bare))
    for words, name in (("when is my roundup", "roundup_list"),
                        ("is my daily roundup set up", "roundup_list"),
                        ("stop my daily roundup", "roundup_cancel"),
                        ("turn off the roundup", "roundup_cancel"),
                        ("give me my roundup", "roundup_now"),
                        ("what's my daily roundup", "roundup_now")):
        i = K.match(words, now)
        check(f"{words!r} is {name}", i is not None and i.name == name, str(i))
    for words in ("round up the numbers", "a roundup of the news from the web", "rodeo roundup"):
        i = K.match(words, now)
        check(f"{words!r} is NOT the roundup", i is None or not i.name.startswith("roundup_"), str(i))
    res = K.answer("turn on the daily roundup", now=now)
    check("... and the reply says how", res is not None and "every day at 8 pm" in res.reply,
          "" if res is None else res.reply)


# --------------------------------------------------------------------------
#   The schedule kind
# --------------------------------------------------------------------------

def t_the_kind_is_registered_the_repo_s_way():
    k = S.KINDS.get(R.KIND)
    check("roundup is a kind of job on the one scheduler", k is not None and k.name == R.KIND)
    check("... listed in Coming up, repeatable, with no words of its own",
          k is not None and k.owner_listed and k.repeatable and not k.has_text and not k.plain_repeat)
    check("... and says this firing's words", k is not None and k.say is not None)
    check("get() imports the module before the loop first runs", "jarvis_roundup" in S.KIND_MODULES)
    check("... the lock-screen words say only that it is ready, and say Atlas",
          k is not None and k.lock_screen == R.LOCK_SCREEN and "Atlas" in k.lock_screen
          and "Jarvis" not in k.lock_screen)


def t_a_repeating_roundup_raises_one_card():
    w = World(local(2026, 12, 13, 9, 0), name="card")
    j = w.s.add_repeat(R.KIND, {"every": "day", "at": "20:00"})
    check("a repeating roundup waits for ONE card", j["state"] == "waiting" and len(w.cards) == 1,
          f"{j.get('state')}, {len(w.cards)} card(s)")
    action, detail, prompt = w.cards[0]
    check("... raised by the scheduler's own schedule_repeat action",
          action == "schedule_repeat" and "roundup" in str(detail.get("what") or ""), str(detail))
    check("... which says only numbers are sent and no model writes it",
          "Only the numbers are sent" in prompt and "no AI model" in prompt, prompt)
    check("a roundup job has no words of its own", w.s.job(j["id"])["text"] == "")
    n = len(w.cards)
    one = w.s.add_at(R.KIND, local(2026, 12, 13, 21, 0))
    check("a one-off roundup needs no card", len(w.cards) == n and one["state"] == "active")


def t_firing_sends_one_event_with_the_day_s_counts():
    w = World(local(2026, 12, 13, 7, 0), name="fire")
    S._SCHED = w.s
    w.s.add_at("reminder", local(2026, 12, 13, 8, 0), "stretch")
    due = local(2026, 12, 13, 20, 0)
    job = w.s.add_at(R.KIND, due)
    w.clock.t = due + 1
    w.s.tick()
    events = [e for e in w.fired() if e.get("kind") == R.KIND]
    check("it goes off once", len(events) == 1 and events[0].get("id") == job["id"], str(events))
    text = str(events[0].get("text") if events else "")
    check("its body is the day's counts", text.startswith("Today: 1 thing went off"), text)
    S._SCHED = None


# --------------------------------------------------------------------------
#   The two-file rule, and both apps
# --------------------------------------------------------------------------

def t_the_module_travels_and_both_apps_name_the_kind():
    import _where
    check("the module is on the SHIPPED list", "jarvis_roundup.py" in _where.SHIPPED)
    ours, theirs = HERE / "jarvis_roundup.py", REPO / "jarvis-backend" / "jarvis_roundup.py"
    check("jarvis-backend/jarvis_roundup.py is this repository's own bytes",
          theirs.is_file() and theirs.read_bytes() == ours.read_bytes())
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8", errors="replace")
    check("scripts/apply-patches.ps1 ships the module too", "'jarvis_roundup.py'" in ps1)
    js = (REPO / "jarvis-desktop" / "src" / "coming-up.js").read_text(encoding="utf-8")
    rs = (REPO / "jarvis-desktop" / "src-tauri" / "src" / "brain" / "schedule.rs").read_text(encoding="utf-8")
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "net" / "Schedule.kt").read_text(encoding="utf-8")
    for name, text in (("coming-up.js", js), ("schedule.rs", rs), ("Schedule.kt", kt)):
        check(f"{name} names the roundup \"Daily roundup\"",
              "Daily roundup" in text and "roundup" in text)
    check("the lock-screen words agree in all three",
          R.LOCK_SCREEN in rs and R.LOCK_SCREEN in kt)


def main():
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        if S._SCHED is not None:
            S._SCHED.stop()
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
