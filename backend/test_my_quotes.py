"""Quote notifications from the owner's own list (2026-12-12): his list, the
shuffled bag, the plan he chooses, the ticker, the routes and the chat words.

The owner, 2026-12-12: "I also like insightful quotes and would like atlas to
randomly choose one and present it in a notification on my phone. I have a huge
list", then "Id like to choose the quote frequency".

What this proves, in order:

  - a pasted list and a CSV file are read one quote per line, "words - Author"
    with the author optional, exact repeats skipped, unreadable lines counted;
  - the bag: every quote comes up once before any comes up twice, and the
    refill never starts with the quote sent last;
  - while his list is empty the built-in public-domain list is used;
  - favourites flip, and survive;
  - there is NO default frequency: turning quotes on with no plan is refused
    with the question, in chat and at the route;
  - each kind of plan (set times, random times in a window, a number a week)
    gives the same times for the same day every time, keeps quotes apart, and
    stays out of the PC's quiet hours;
  - the ticker sends ONE `quotes` event when a time comes, never twice for the
    same time, and drops a time missed by more than GRACE minutes;
  - a broken file is never overwritten with a blank one;
  - the routes answer and refuse as documented, and the older sentences keep
    the older meaning.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="atlas-my-quotes-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_MY_QUOTES"] = str(_TMP / "my_quotes.json")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_quotes.py", "jarvis_quick.py")

if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_quotes as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def fresh():
    p = Path(os.environ["JARVIS_MY_QUOTES"])
    if p.exists():
        p.unlink()
    Q._reset_for_tests()


EVENTS = []
Q._publish = lambda data: EVENTS.append(data)
Q._quiet = lambda: None


LIST = """1. "The best way out is always through." - Robert Frost
Stay hungry, stay foolish — Steve Jobs
# a comment line is skipped
Words with no author at all

The best way out is always through - Robert Frost
“Well begun is half done.” – Aristotle
"""


def t_a_pasted_list_is_read():
    fresh()
    got = Q.import_list(LIST)
    check("three new quotes and one repeat", got["added"] == 4 and got["duplicates"] == 1, got)
    rows = Q.list_page()["quotes"]
    check("quote marks and numbers are taken off",
          rows[0]["text"] == "The best way out is always through." and rows[0]["author"] == "Robert Frost",
          rows[0])
    check("an em dash and an en dash both mean 'by'",
          rows[1]["author"] == "Steve Jobs" and rows[3]["author"] == "Aristotle", rows)
    check("a line with no author keeps no author, never a made-up one",
          rows[2]["author"] == "" and rows[2]["text"] == "Words with no author at all", rows[2])
    check("the answer says what happened in plain words",
          got["said"].startswith("Added 4 quotes (1 already on your list)"), got["said"])


def t_a_csv_file_is_read():
    fresh()
    got = Q.import_list('quote,author\n"Know thyself.",Socrates\n"",Nobody\nOnly words,\n')
    rows = Q.list_page()["quotes"]
    check("the quote and author columns are used",
          got["added"] == 2 and rows[0] == {"id": rows[0]["id"], "text": "Know thyself.",
                                            "author": "Socrates", "favorite": False}, rows)
    check("an empty row is counted as unreadable", got["unreadable"] == 1, got)


def t_an_empty_import_is_refused():
    fresh()
    try:
        Q.import_list("\n\n# only a comment\n")
        check("an empty list is refused", False)
    except ValueError as exc:
        check("an empty list is refused with an example of the shape", "Robert Frost" in str(exc))


def t_the_bag_never_repeats_in_a_pass():
    fresh()
    Q.import_list("\n".join(f"Quote number {i} - Someone" for i in range(25)))
    seen = [Q.next_quote()["id"] for _ in range(25)]
    check("25 draws from 25 quotes show each one once", len(set(seen)) == 25, seen)
    nxt = Q.next_quote()["id"]
    check("the next pass never starts with the quote sent last", nxt != seen[-1], (nxt, seen[-1]))
    more = [nxt] + [Q.next_quote()["id"] for _ in range(24)]
    check("...and the second pass shows each one once too", len(set(more)) == 25)


def t_the_built_in_list_is_used_while_his_is_empty():
    fresh()
    got = Q.next_quote()
    check("an empty list draws from the built-in corpus", got["id"].startswith("c"), got)
    check("...and status says so", Q.status()["using"] == "built_in")


def t_favourites():
    fresh()
    Q.import_list("One - A\nTwo - B\n")
    first = Q.next_quote()
    got = Q.favorite()
    check("favorite with no id marks the quote sent last",
          got["id"] == first["id"] and got["favorite"] is True, got)
    check("it is listed", [f["id"] for f in Q.favorites()] == [first["id"]])
    check("flipping it again takes it off", Q.favorite(first["id"])["favorite"] is False)
    try:
        fresh()
        Q.favorite()
        check("favorite before any quote is refused", False)
    except ValueError:
        check("favorite before any quote is refused", True)


def t_there_is_no_default_frequency():
    fresh()
    try:
        Q.set_plan(enabled=True)
        check("turning on with no plan is refused", False)
    except ValueError as exc:
        check("turning on with no plan is refused with the question", str(exc) == Q.NEEDS_PLAN)
    k = Q.parse_phrase("turn on quotes")
    check("'turn on quotes' asks how often instead of picking",
          k == ("on", {}) and Q.run_phrase(*k).startswith("How often would you like a quote?"))
    check("...and nothing was turned on", Q.status()["enabled"] is False)
    code, out = Q.handle_post("/api/quotes/plan", {"enabled": True})
    check("the route refuses too, and says it needs a plan",
          code == 400 and out.get("needs_plan") is True, (code, out))


def t_the_plan_is_checked():
    for bad, why in (({"mode": "random", "count": 0}, "zero"),
                     ({"mode": "random", "count": 13}, "too many a day"),
                     ({"mode": "week", "count": 51}, "too many a week"),
                     ({"mode": "times", "times": []}, "no times"),
                     ({"mode": "times", "times": ["25:00"]}, "a time that is not one"),
                     ({"mode": "random", "count": 3, "start": "21:00", "end": "09:00"}, "a backwards window"),
                     ({"mode": "random", "count": 12, "start": "09:00", "end": "10:00"}, "a window too short"),
                     ({"mode": "random", "count": 2, "days": []}, "no days"),
                     ({"mode": "nope"}, "no mode")):
        try:
            Q.check_plan(bad)
            check(f"refused: {why}", False)
        except ValueError:
            check(f"refused: {why}", True)


def t_slots_are_stable_apart_and_outside_quiet_hours():
    day = datetime.date(2026, 12, 14)                 # a Monday
    plan = Q.check_plan({"mode": "random", "count": 5, "start": "09:00", "end": "21:00"})
    a, b = Q.slots_for(plan, day), Q.slots_for(plan, day)
    check("the same day gives the same random times", a == b and len(a) == 5, a)
    check("they are at least MIN_GAP apart",
          all(y - x >= Q.MIN_GAP for x, y in zip(a, a[1:])), a)
    check("they sit inside the window", all(540 <= m < 1260 for m in a), a)
    other = Q.slots_for(plan, day + datetime.timedelta(days=1))
    check("another day gives other times", other != a, (a, other))
    quiet = (Q._hhmm("08:00"), Q._hhmm("12:00"))
    q = Q.slots_for(plan, day, quiet)
    check("random times are never drawn in quiet hours", q and all(m >= 720 for m in q), q)
    t = Q.check_plan({"mode": "times", "times": ["07:30", "18:00"], "days": [0, 1, 2, 3, 4]})
    check("a set time inside quiet hours is skipped",
          Q.slots_for(t, day, (Q._hhmm("22:00"), Q._hhmm("08:00"))) == [1080])
    check("a day that is not chosen has none",
          Q.slots_for(t, datetime.date(2026, 12, 19)) == [])
    w = Q.check_plan({"mode": "week", "count": 9, "start": "09:00", "end": "21:00"})
    total = sum(len(Q.slots_for(w, day + datetime.timedelta(days=i))) for i in range(7))
    check("a number a week sends that many over the week", total == 9, total)


def t_the_ticker_sends_once_and_drops_old_times():
    fresh()
    EVENTS.clear()
    Q.import_list("Alpha - A\nBeta - B\nGamma - C\n")
    Q.set_plan({"mode": "times", "times": ["10:00", "15:00"]}, enabled=True)
    day = datetime.datetime.now().replace(hour=10, minute=5, second=0, microsecond=0)
    sent = Q.tick(day.timestamp())
    check("a time that has come sends one quote", sent == 1 and len(EVENTS) == 1, EVENTS)
    check("the event carries the words and the id",
          EVENTS and EVENTS[0]["state"] == "sent" and EVENTS[0]["id"].startswith("m")
          and EVENTS[0]["text"] and EVENTS[0]["asked"] is False, EVENTS)
    check("the same time never sends twice",
          Q.tick(day.timestamp() + 60) == 0 and len(EVENTS) == 1)
    late = day.replace(hour=16, minute=0)
    check("a time missed by more than GRACE minutes is dropped, not sent late",
          Q.tick(late.timestamp()) == 0 and len(EVENTS) == 1, EVENTS)
    Q.set_plan(enabled=False)
    check("off sends nothing", Q.tick(day.replace(hour=23).timestamp()) == 0)


def t_a_broken_file_is_never_replaced():
    fresh()
    p = Path(os.environ["JARVIS_MY_QUOTES"])
    p.write_text("{ this is not json", encoding="utf-8")
    try:
        Q.import_list("New - Me")
        check("a write over a broken file is refused", False)
    except ValueError as exc:
        check("a write over a broken file is refused", "could not be read" in str(exc))
    check("...and the broken file is untouched", p.read_text(encoding="utf-8") == "{ this is not json")
    check("status says the file could not be read", Q.status()["file_unreadable"] is True)


def t_the_routes():
    fresh()
    code, out = Q.handle_post("/api/quotes/import", {"text": "One - A\nTwo - B"})
    check("import answers with the count", code == 200 and out["added"] == 2, out)
    code, out = Q.handle_post("/api/quotes/plan", {"plan": {"mode": "random", "count": 3},
                                                   "enabled": True})
    check("a plan and the switch in one request", code == 200 and out["enabled"], out)
    code, out = Q.handle_get("/api/quotes", "")
    check("status carries the plan in words",
          code == 200 and out["plan_words"].startswith("3 a day at random times"), out)
    EVENTS.clear()
    code, out = Q.handle_post("/api/quotes/next", {})
    check("another sends one event, marked as asked for",
          code == 200 and EVENTS and EVENTS[-1]["asked"] is True, (out, EVENTS))
    code, out = Q.handle_post("/api/quotes/favorite", {"id": out["id"]})
    check("favorite by id", code == 200 and out["favorite"] is True, out)
    code, out = Q.handle_post("/api/quotes/clear", {})
    check("clearing needs confirm: true", code == 400)
    code, out = Q.handle_post("/api/quotes/clear", {"confirm": True})
    check("...and then clears", code == 200 and Q.status()["mine"] == 0, out)
    code, out = Q.handle_post("/api/quotes/plan", {"enabled": "yes"})
    check("a switch that is not a real true/false is refused", code == 400)
    check("an unknown address is a 404", Q.handle_get("/api/quotes/nope")[0] == 404)


def t_chat_words():
    fresh()
    Q.import_list("One - A\nTwo - B\n")
    cases = {
        "send me quotes 3 times a day": ("random", 3, list(range(7))),
        "send me quotes twice a day on weekdays": ("random", 2, [0, 1, 2, 3, 4]),
        "send me 4 quotes a week": ("week", 4, list(range(7))),
        "send me a quote 2 times a day": ("random", 2, list(range(7))),
    }
    for words, (mode, n, days) in cases.items():
        k = Q.parse_phrase(words)
        ok = (k is not None and k[0] == "plan" and k[1]["plan"]["mode"] == mode
              and k[1]["plan"]["count"] == n and k[1]["plan"]["days"] == days)
        check(f"{words!r} is a plan", ok, k)
    k = Q.parse_phrase("send me quotes at 8am and 6:30 pm")
    check("set times are read", k and k[1]["plan"]["times"] == ["08:00", "18:30"], k)
    for words in ("another quote", "show me another quote", "favorite that quote",
                  "show my favorite quotes", "how often do i get quotes", "turn off quotes",
                  "quotes between 10am and 8pm"):
        check(f"{words!r} is understood", Q.parse_phrase(words) is not None)
    # The older sentences keep the older meaning.
    for words in ("send me a quote", "send me a quote every morning at 8",
                  "send me a quote at 8am", "stop my quote", "quote the last email"):
        check(f"{words!r} is left to the older grammar", Q.parse_phrase(words) is None)


def t_the_fast_path_routes_them():
    import jarvis_quick as K
    fresh()
    i = K.match("send me quotes 3 times a day")
    check("the fast path hands a plan sentence to the quote module",
          i is not None and i.name == "quote_plan" and i.f["kind"] == "plan", i)
    i = K.match("add a quote: Fortune Favours The Bold - Virgil")
    check("an added quote keeps the owner's capitals",
          i is not None and i.f.get("text") == "Fortune Favours The Bold - Virgil", i and i.f)
    i = K.match("send me a quote every morning at 8")
    check("the older repeating quote is still the scheduler's", i is not None and i.name == "quote_set")


def t_the_two_files_and_the_plugin():
    for leaf in ("jarvis_quotes.py", "jarvis_quick.py"):
        check(f"{leaf} is the same in backend/ and jarvis-backend/",
              (REPO / "backend" / leaf).read_bytes() == (REPO / "jarvis-backend" / leaf).read_bytes())
    man = json.loads((REPO / "plugins" / "ready" / "quotes" / "plugin.json").read_text(encoding="utf-8"))
    check("the drop-in folder names this module and its handler",
          man["module"] == "jarvis_quotes" and man["install"] == "handler", man)


def main():
    tests = [v for k, v in sorted(globals().items(), key=lambda kv: 0) if k.startswith("t_")]
    for fn in tests:
        print(f"\n-- {fn.__name__} " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
