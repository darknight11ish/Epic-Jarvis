"""test_workout.py - the workout coach (the owner's request of 2026-12-12,
"Build all 7"; backend/jarvis_workout.py).

    python3 backend/test_workout.py

What it proves, on REAL SQLite files in a temporary folder and a stand-in
Handler (no server, no gate, no model, no network):

  - the style profile is ONE row: a save changes only the fields it names, and
    every other field keeps its value;
  - every setting is checked: units lb/kg, days 0-7 or none, rest 15-600
    seconds, progress weight/reps/feel/off, and the two free-text fields are
    capped rather than silently cut; a bad value refuses the whole change;
  - "clear" puts every setting back to its starting value at once;
  - the chat sentences are WHOLE sentences: the style keeps the owner's own
    capitals, the settings land, and longer or nearby sentences ("use kg",
    "rest 90 seconds", "add to my workout log that ...") are left alone;
  - the chat fast path reaches them through the scheduler's seam and answers
    privately;
  - the module is not learned and cannot learn: it imports no learner, holds no
    SQL against the facts table, opens only workout.db, does not import the
    gate or the sensitive-topics module, and no learner or the agent names it;
  - no network client, no model call and no crisis logic of its own;
  - the route answers the shape both apps read, refuses a bad value with a
    plain 400, a bad token with 401, and leaves an unrelated route alone;
  - step 2, the workout log: an entry keeps only the numbers it was given,
    every value is checked, delete and undo remove one entry, the chat and
    voice sentences (number words included) log at once and privately, nearby
    sentences ("log 2 glasses of water", "log 41 against tests") are left
    alone, and GET/POST /api/workout/log answer the shape both apps read.

Every check fails on the code before this feature: jarvis_workout.py did not
exist.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_workout.py")

import jarvis_workout as W  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-workout-"))
_N = [0]

#: The coach never praises, diagnoses or pushes - not in any sentence it owns.
BANNED = ("streak", "score", "diagnos", "symptom", "well done", "great job", "you seem",
          "you are", "push harder", "no pain", "beast", "crush")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh() -> str:
    _N[0] += 1
    path = _TMP / f"workout-{_N[0]}.db"
    os.environ["JARVIS_WORKOUT_DB"] = str(path)
    W._reset_for_tests()
    return str(path)


def _raises(exc_type, fn, *a, **kw) -> bool:
    try:
        fn(*a, **kw)
        return False
    except exc_type:
        return True


def _handler_class():
    class Handler:
        def __init__(self, path="/api/workout/profile", body=b"{}"):
            self.path = path
            self.body = body
            self.sent = None

        def do_GET(self):
            return "original-get"

        def do_POST(self):
            return "original-post"

        def _send(self, code, out):
            self.sent = (code, out)
            return self.sent

    return Handler


SRC = (HERE / "jarvis_workout.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)


def _imports(tree) -> set:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name)
                out.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module)
            out.add(node.module.split(".")[0])
    return out


def _attrs(tree) -> set:
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}


# --------------------------------------------------------------------------
#   The profile
# --------------------------------------------------------------------------

def t_no_profile_means_the_starting_values():
    fresh()
    p = W.profile()
    check("with nothing saved, the profile says so", p["set"] is False, str(p))
    check("... and holds the starting values",
          p["units"] == "lb" and p["rest_seconds"] == 90 and p["progress"] == "feel"
          and p["days_per_week"] is None and p["words"] == "" and p["avoid"] == "", str(p))


def t_a_save_changes_only_the_fields_it_names():
    fresh()
    out = W.save({"words": "Heavy singles, then bag rounds by feel."})
    check("saving the words works and says so", out["ok"] and out["said"] == W.WORDS["saved"])
    check("... the words are kept as written",
          out["profile"]["words"] == "Heavy singles, then bag rounds by feel.")
    out = W.save({"units": "kg", "rest_seconds": 120})
    p = out["profile"]
    check("a second save changes only its own fields",
          p["units"] == "kg" and p["rest_seconds"] == 120
          and p["words"] == "Heavy singles, then bag rounds by feel."
          and p["progress"] == "feel", str(p))
    check("... and the profile is marked as set", p["set"] is True)
    check("the free text is tidied of extra spaces, not reworded",
          W.save({"avoid": "  deep   squats \n"})["profile"]["avoid"] == "deep squats")


def t_every_setting_is_checked():
    fresh()
    check("units other than lb or kg are refused", _raises(ValueError, W.save, {"units": "stone"}))
    check("'kilos' means kg", W.save({"units": "kilos"})["profile"]["units"] == "kg")
    check("days above 7 are refused", _raises(ValueError, W.save, {"days_per_week": 8}))
    check("days below 0 are refused", _raises(ValueError, W.save, {"days_per_week": -1}))
    check("True is not a number of days", _raises(ValueError, W.save, {"days_per_week": True}))
    check("days can be cleared back to none",
          W.save({"days_per_week": None})["profile"]["days_per_week"] is None)
    check("rest under 15 seconds is refused", _raises(ValueError, W.save, {"rest_seconds": 5}))
    check("rest over 600 seconds is refused", _raises(ValueError, W.save, {"rest_seconds": 900}))
    check("a fraction of a second is refused", _raises(ValueError, W.save, {"rest_seconds": 90.5}))
    check("progress must be weight, reps, feel or off",
          _raises(ValueError, W.save, {"progress": "max"}))
    check("too many words are refused, never cut",
          _raises(ValueError, W.save, {"words": "x" * (W.MAX_WORDS + 1)}))
    check("too long an avoid list is refused",
          _raises(ValueError, W.save, {"avoid": "x" * (W.MAX_AVOID + 1)}))
    check("a body with nothing to change is refused", _raises(ValueError, W.save, {"other": 1}))
    W.save({"rest_seconds": 60})
    _raises(ValueError, W.save, {"rest_seconds": 75, "units": "stone"})
    check("a bad value refuses the WHOLE change - nothing else moved",
          W.profile()["rest_seconds"] == 60, str(W.profile()))


def t_clear_puts_everything_back():
    fresh()
    W.save({"words": "hill sprints", "units": "kg", "progress": "off"})
    out = W.clear()
    check("clear removes the row", out["removed"] is True and out["said"] == W.WORDS["cleared"])
    p = W.profile()
    check("... and every setting is back to the start",
          p["set"] is False and p["units"] == "lb" and p["progress"] == "feel", str(p))
    check("clearing twice is harmless", W.clear()["removed"] is False)


def t_describe_reads_back_without_judging():
    fresh()
    W.save({"words": "Kettlebells and sparring", "days_per_week": 4, "avoid": "overhead press"})
    text = W.describe()
    check("the read-back quotes the owner's words", '"Kettlebells and sparring"' in text, text)
    check("... and every setting", "Days a week: 4." in text and "Weights in lb." in text
          and "1 minute 30 seconds" in text and "overhead press" in text, text)
    check("rest is said in plain words",
          W.rest_words(120) == "2 minutes" and W.rest_words(45) == "45 seconds"
          and W.rest_words(61) == "1 minute 1 second")


# --------------------------------------------------------------------------
#   Chat
# --------------------------------------------------------------------------

def t_the_chat_sentences():
    fresh()
    raw = "My workout style is Heavy Singles then BAG rounds"
    got = W.parse_phrase(raw.lower(), raw)
    check("'my workout style is ...' is the words, in the owner's own capitals",
          got == ("words", {"words": "Heavy Singles then BAG rounds"}), str(got))
    check("... and running it saves them",
          "Saved your workout style" in W.run_phrase(*got)
          and W.profile()["words"] == "Heavy Singles then BAG rounds")
    cases = {
        "show my workout style": ("show", {}),
        "what's my training style": ("show", {}),
        "clear my workout style": ("clear", {}),
        "use kilos for my workouts": ("set", {"units": "kg"}),
        "set my gym weights to lb": ("set", {"units": "lb"}),
        "i train 4 days a week": ("set", {"days_per_week": 4}),
        "i work out three times a week": ("set", {"days_per_week": 3}),
        "i train every day": ("set", {"days_per_week": 7}),
        "rest 90 seconds between sets": ("set", {"rest_seconds": 90}),
        "set my rest between sets to 2 minutes": ("set", {"rest_seconds": 120}),
        "progress me by adding reps": ("set", {"progress": "reps"}),
        "progress my workouts by feel": ("set", {"progress": "feel"}),
        "no workout suggestions": ("set", {"progress": "off"}),
        "avoid in my workouts: jumping": ("avoid", {"avoid": "jumping"}),
    }
    for s, want in cases.items():
        got = W.parse_phrase(s)
        check(f"'{s}' -> {want[0]}", got == want, str(got))
    for s in ("use kg", "rest 90 seconds", "how do i train", "my workout",
              "add to my workout log that i did light cardio",
              "open my workout log", "make a workout note",
              "what is a good workout style for beginners",
              "i train my dog every day"):
        check(f"'{s}' is not a workout-style command", W.parse_phrase(s) is None,
              str(W.parse_phrase(s)))
    check("an out-of-range rest is answered in words, not saved",
          "15 to 600" in W.run_phrase("set", {"rest_seconds": 700}))


def t_the_fast_path_reaches_it_through_the_seam():
    fresh()
    import jarvis_quick as Q
    intent = Q._match("My workout style is Mostly bag work and pull-ups", 1793505565.0)
    check("the fast path matches the sentence", intent is not None
          and intent.name == "workout_phrase", str(intent))
    check("... with the owner's capitals kept",
          intent is not None and intent.f.get("words") == "Mostly bag work and pull-ups",
          str(intent and intent.f))
    res = Q._run_workout_phrase(intent)
    check("... running it saves and answers privately",
          res.private is True and "Saved your workout style" in res.reply, str(res))
    intent = Q._match("Rest 2 minutes between sets.", 1793505565.0)
    check("a settings sentence matches too", intent is not None
          and intent.name == "workout_phrase" and intent.f.get("rest_seconds") == 120,
          str(intent))


# --------------------------------------------------------------------------
#   Not learned, no card, no network, no model, no crisis logic
# --------------------------------------------------------------------------

def t_it_is_not_learned_and_cannot_learn():
    import test_learning_exclusion as LE
    srcs = LE.sources()
    learner = {rel: text for rel, text in LE.learners(srcs).items()
               if rel != "jarvis_workout.py"}
    check("the learner set was found at all", len(learner) >= 5, str(sorted(learner)))
    bad = [rel for rel, text in learner.items()
           if "jarvis_workout" in text or "workout.db" in text]
    check("no learner module names jarvis_workout or workout.db", not bad, str(bad))
    names = _imports(TREE)
    learner_mods = {rel.split("/")[-1][:-3] for rel in learner}
    check("jarvis_workout imports none of the learner modules",
          not (names & learner_mods), str(sorted(names & learner_mods)))
    check("jarvis_workout holds no SQL against the facts table",
          not LE.holds_facts_sql(TREE))
    dbs = {n.value for n in ast.walk(TREE) if isinstance(n, ast.Constant)
           and isinstance(n.value, str) and len(n.value) < 40
           and re.match(r"^[A-Za-z0-9_.\-]+\.db$", n.value)}
    check("it opens its own one store file and no other", dbs == {"workout.db"}, str(dbs))
    check("it does not import jarvis_sensitive or jarvis_gate (no card can be raised)",
          "jarvis_sensitive" not in names and "jarvis_gate" not in names, str(sorted(names)))
    check("jarvis_agent.py never names it - no model tool can reach it",
          "jarvis_workout" not in srcs.get("jarvis_agent.py", "x"))
    check("jarvis_sensitive.py never names it",
          "jarvis_workout" not in srcs.get("jarvis_sensitive.py", ""))


def t_no_network_no_model_no_crisis_logic():
    names = _imports(TREE)
    for word in ("requests", "socket", "ssl", "ftplib", "http", "subprocess"):
        check(f"no {word} import", word not in names, str(sorted(names)))
    check("no urllib client (only urllib.parse)",
          not any(m.startswith("urllib.") and m != "urllib.parse" for m in names))
    attrs = _attrs(TREE)
    for call in ("open_stream", "run_local_turn", "chat_once", "generate", "urlopen"):
        check(f"never calls {call}", call not in attrs)
    check("imports no wellbeing module", "jarvis_wellbeing" not in names)
    for word in ("988", "911", "suicide", "self-harm", "hotline"):
        check(f"holds no crisis word of its own ({word})", word not in SRC)


def t_no_banned_word_in_any_sentence():
    texts = list(W.WORDS.values()) + list(W.PROGRESS_WORDS.values())
    fresh()
    W.save({"words": "x"})
    texts += [W.describe(), W.run_phrase("set", {"progress": "weight"})]
    low = " ".join(texts).lower()
    hit = [b for b in BANNED if b in low]
    check("no praise, diagnosis or pushing word in what the coach says", not hit, str(hit))
    check("the safety sentence says to stop and check with a doctor or physio",
          "stop" in W.WORDS["safety"] and "doctor" in W.WORDS["safety"])
    check("no user-facing sentence says Jarvis", "jarvis" not in low)


# --------------------------------------------------------------------------
#   The route
# --------------------------------------------------------------------------

def t_the_route_answers_the_shapes_both_apps_read():
    fresh()
    Handler = _handler_class()
    W.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: h.body)
    code, out = Handler().do_GET()
    check("GET answers the profile, limits, choices and words",
          code == 200 and out["profile"]["set"] is False and out["limits"]["rest_max"] == 600
          and out["choices"] == W.PROGRESS_WORDS and out["words"] == W.WORDS, str(out)[:240])
    body = json.dumps({"words": "Bag rounds", "days_per_week": 5}).encode()
    code, out = Handler(body=body).do_POST()
    check("POST saves and answers the new profile",
          code == 200 and out["profile"]["words"] == "Bag rounds"
          and out["profile"]["days_per_week"] == 5, str(out)[:240])
    code, out = Handler(body=json.dumps({"rest_seconds": 2}).encode()).do_POST()
    check("a bad value is a plain 400", code == 400 and "15" in out["error"], f"{code} {out}")
    code, out = Handler(body=json.dumps({"clear": "false"}).encode()).do_POST()
    check("a clear that is not strictly true does NOT wipe the profile",
          code == 400 and W.profile()["words"] == "Bag rounds", f"{code} {out}")
    code, out = Handler(body=json.dumps({"clear": True}).encode()).do_POST()
    check("clear: true wipes it", code == 200 and out["removed"] is True, str(out))
    code, out = Handler(body=b"{nope").do_POST()
    check("a body that is not JSON is refused", code == 400 and out["ok"] is False)
    code, out = Handler(path="/api/workout/other").do_GET()
    check("an unknown workout address is a 404", code == 404)
    check("an unrelated GET is left to the original",
          Handler(path="/api/chat").do_GET() == "original-get")
    check("an unrelated POST is left to the original",
          Handler(path="/api/chat").do_POST() == "original-post")
    check("installing twice wraps once",
          "already on" in W.install(Handler, origin_ok=lambda h: True,
                                    token_ok=lambda h: True, read_body=lambda h: h.body))

    seen = {}
    Spying = _handler_class()
    real = Spying._send

    def _send(self, code, out):
        seen["code"] = code
        return real(self, code, out)

    Spying._send = _send
    W.install(Spying, origin_ok=lambda h: True, token_ok=lambda h: False,
              read_body=lambda h: b"{}")
    check("a bad token is refused with 401",
          Spying().do_GET() is None and seen.get("code") == 401, str(seen))


def t_the_plugin_folder_installs_it():
    row = json.loads((ROOT / "plugins/ready/workout/plugin.json").read_text(encoding="utf-8"))
    check("the plugin folder names this module",
          row["module"] == "jarvis_workout" and row["install"] == "handler", str(row))
    check("it replaces no patch", "replaces_patch" not in row, str(row))


# --------------------------------------------------------------------------
#   Step 2: the workout log
# --------------------------------------------------------------------------

NOW = 1793505565.0   # a fixed moment, so "today" is the same day every run


def t_a_log_entry_keeps_only_what_was_said():
    fresh()
    out = W.log_entry({"exercise": "Bench press", "sets": 3, "reps": 8, "weight": 135},
                      now=NOW)
    e = out["entry"]
    check("an entry keeps the numbers given", e["sets"] == 3 and e["reps"] == 8
          and e["weight"] == 135.0, str(e))
    check("... a weight with no unit takes the profile's units (lb to start)",
          e["unit"] == "lb", str(e))
    check("... and nothing it was not given", e["minutes"] is None and e["rounds"] is None
          and e["feel"] is None and e["note"] == "", str(e))
    check("the summary is one plain line", e["summary"] == "Bench press: 3 sets of 8 at 135 lb.",
          e["summary"])
    W.save({"units": "kg"})
    e = W.log_entry({"exercise": "squat", "reps": 5, "weight": 100}, now=NOW)["entry"]
    check("after switching to kg a new weight is kg", e["unit"] == "kg", str(e))
    e = W.log_entry({"exercise": "bag", "rounds": 5, "feel": "tough"}, now=NOW)["entry"]
    check("a bodyweight or bag entry needs no weight, and 'tough' reads as hard",
          e["weight"] is None and e["unit"] is None and e["feel"] == "hard"
          and e["summary"] == "Bag: 5 rounds, felt hard.", str(e))
    e = W.log_entry({"note": "Easy mobility day"}, now=NOW)["entry"]
    check("a note alone is an entry named Workout", e["exercise"] == "Workout"
          and e["note"] == "Easy mobility day", str(e))
    rows = W.log_entries(30, now=NOW)
    check("the log reads newest first", [r["exercise"] for r in rows][:2]
          == ["Workout", "bag"], str([r["exercise"] for r in rows]))


def t_every_log_value_is_checked():
    fresh()
    bad = [{"sets": 3}, {"exercise": "x", "sets": 0}, {"exercise": "x", "sets": 51},
           {"exercise": "x", "reps": True}, {"exercise": "x", "weight": -5},
           {"exercise": "x", "weight": 2001}, {"exercise": "x", "minutes": "a lot"},
           {"exercise": "x", "rounds": 101}, {"exercise": "x", "feel": "amazing"},
           {"exercise": "x", "unit": "stone", "weight": 10},
           {"exercise": "x" * (W.MAX_EXERCISE + 1)},
           {"exercise": "x", "note": "y" * (W.MAX_NOTE + 1)},
           {"exercise": "x", "day": "2099-01-01"}, {"exercise": "x", "day": "yesterday"},
           {"exercise": "x", "day": "2001-01-01"}]
    for f in bad:
        check(f"refused: {str(f)[:60]}", _raises(ValueError, W.log_entry, f, now=NOW))
    check("nothing was stored by any refused entry", W.log_entries(366, now=NOW) == [])
    e = W.log_entry({"exercise": "row", "day": "2026-11-01"}, now=NOW)["entry"]
    check("a past day inside the year is accepted", e["day"] == "2026-11-01", str(e))


def t_delete_and_undo():
    fresh()
    a = W.log_entry({"exercise": "a", "reps": 1}, now=NOW)["entry"]
    W.log_entry({"exercise": "b", "reps": 2}, now=NOW + 1)
    out = W.undo_last()
    check("undo removes the newest entry", out["removed"] is True and "B: 2 reps" in out["said"]
          and [r["exercise"] for r in W.log_entries(30, now=NOW)] == ["a"], str(out))
    out = W.delete_entry(a["id"])
    check("delete removes one entry by id", out["removed"] is True
          and W.log_entries(30, now=NOW) == [], str(out))
    check("deleting it again says it was already gone", W.delete_entry(a["id"])["removed"]
          is False)
    check("undo on an empty log says so", W.undo_last()["removed"] is False)
    check("a bad id is refused", _raises(ValueError, W.delete_entry, "x"))
    check("clearing the style does not touch the log",
          W.log_entry({"exercise": "c", "reps": 3}, now=NOW) and W.clear()
          and len(W.log_entries(30, now=NOW)) == 1)


def t_the_log_sentences():
    fresh()
    P = W.parse_log_phrase
    cases = {
        "log bench press 3 sets of 8 at 135": {"exercise": "bench press", "sets": 3,
                                               "reps": 8, "weight": 135.0},
        "Log bench press three sets of eight at one thirty five.":
            {"exercise": "bench press", "sets": 3, "reps": 8, "weight": 135.0},
        "log 3x8 bench at 60 kg": {"exercise": "bench", "sets": 3, "reps": 8,
                                   "weight": 60.0, "unit": "kg"},
        "I did 20 push ups, felt easy": {"exercise": "push ups", "reps": 20, "feel": "easy"},
        "i just did twenty five sit ups": {"exercise": "sit ups", "reps": 25},
        "log 5 rounds on the bag": {"exercise": "bag", "rounds": 5},
        "log 3 rounds of 3 minutes on the heavy bag": {"exercise": "heavy bag", "rounds": 3,
                                                       "minutes": 9.0},
        "log 30 minutes of bag work, felt hard": {"exercise": "bag work", "minutes": 30.0,
                                                  "feel": "hard"},
        "log a 20 minute run": {"exercise": "run", "minutes": 20.0},
        "log deadlift one hundred and five": None,
    }
    for sentence, want in cases.items():
        got = P(sentence, sentence)
        check(f"{sentence!r} -> {want}", (got is None and want is None)
              or (got is not None and got[0] == "log" and got[1] == want), str(got))
    got = P("log workout: Pyramid day, 10 down to 1", "Log workout: Pyramid day, 10 down to 1")
    check("a free note keeps the owner's capitals", got == ("log", {
        "exercise": "Workout", "note": "Pyramid day, 10 down to 1"}), str(got))
    for sentence, kind in (("show my workout history", "log_show"),
                           ("show today's workout", "log_today"),
                           ("undo my last workout entry", "log_undo"),
                           ("delete the set i just logged", "log_undo")):
        got = P(sentence)
        check(f"{sentence!r} is {kind}", got is not None and got[0] == kind, str(got))
    for sentence in ("log 2 glasses of water", "log 5 km run", "log 2 hours of work",
                     "i did the dishes", "log my mood as 4", "log 41 against tests",
                     "log my weight as 72 kg", "log 10,000 steps", "log out of github",
                     "add to my workout log that it was hard", "delete the last entry",
                     # The owner's own note is called "workout log": these stay the notes lanes'.
                     "show my workout log", "read my workout log", "my workout log",
                     "delete my last workout log", "undo my last workout log"):
        check(f"{sentence!r} is not a workout log sentence", P(sentence) is None,
              str(P(sentence)))


def t_logging_through_the_fast_path():
    fresh()
    import jarvis_quick as Q
    intent = Q._match("Log bench press 3 sets of 8 at 135.", NOW)
    check("the fast path matches a log sentence", intent is not None
          and intent.name == "workout_log", str(intent))
    res = Q._run_workout_log(intent)
    check("... it is logged at once and answered privately", res.private is True
          and res.reply == "Logged. Bench press: 3 sets of 8 at 135 lb.", str(res))
    check("... and the entry is marked as from chat",
          W.log_entries(30)[0]["source"] == "chat")
    intent = Q._match("log 5 rounds on the bag", NOW)
    check("'log 5 rounds on the bag' is the workout log, not a project benchmark",
          intent is not None and intent.name == "workout_log", str(intent))
    intent = Q._match("log 41 against tests", NOW)
    check("'log 41 against tests' still goes to the project lane",
          intent is None or intent.name != "workout_log", str(intent))
    res = Q._run_workout_log(Q._match("show today's workout", time.time()))
    check("reading today's log lists the entries", "Bench press" in res.reply, res.reply)
    res = Q._run_workout_log(Q._match("undo my last workout entry", NOW))
    check("undo by chat removes the newest", "Removed your last workout entry" in res.reply,
          res.reply)


def t_the_log_route():
    fresh()
    Handler = _handler_class()
    W.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: h.body)
    body = json.dumps({"exercise": "Pull ups", "sets": 4, "reps": 6, "feel": "ok",
                       "note": "slow down"}).encode()
    code, out = Handler(path="/api/workout/log", body=body).do_POST()
    check("POST /api/workout/log adds an entry from the app", code == 200
          and out["entry"]["source"] == "app" and out["entry"]["note"] == "slow down",
          str(out)[:240])
    code, out = Handler(path="/api/workout/log", body=json.dumps(
        {"exercise": "x", "source": "chat"}).encode()).do_POST()
    check("the app cannot claim an entry came from chat",
          code == 200 and out["entry"]["source"] == "app", str(out)[:200])
    code, out = Handler(path="/api/workout/log?days=7").do_GET()
    check("GET answers entries, units, limits and words", code == 200
          and len(out["entries"]) == 2 and out["days"] == 7 and out["units"] == "lb"
          and out["limits"]["feels"] == ["easy", "ok", "hard"]
          and out["words"] == W.LOG_WORDS, str(out)[:240])
    code, out = Handler(path="/api/workout/log?days=0").do_GET()
    check("a bad days is a plain 400", code == 400, str(out))
    first = W.log_entries(30)[-1]["id"]
    code, out = Handler(path="/api/workout/log",
                        body=json.dumps({"delete": first}).encode()).do_POST()
    check("delete removes one entry", code == 200 and out["removed"] is True, str(out))
    code, out = Handler(path="/api/workout/log",
                        body=json.dumps({"sets": 3}).encode()).do_POST()
    check("an entry with no name is a plain 400", code == 400 and out["ok"] is False, str(out))


# --------------------------------------------------------------------------
#   Step 3: progress - history and bests per exercise
# --------------------------------------------------------------------------

#: 2026-12-10, after every seeded day (NOW is 2026-11-01).
LATER = 1797019200.0


def _seed():
    fresh()
    for f in ({"exercise": "Bench press", "sets": 3, "reps": 8, "weight": 135, "day": "2026-11-20"},
              {"exercise": "bench press", "sets": 3, "reps": 5, "weight": 155, "day": "2026-11-27"},
              {"exercise": "Bench Press", "sets": 3, "reps": 8, "weight": 155, "day": "2026-12-04"},
              {"exercise": "push-up", "reps": 20, "day": "2026-12-04"},
              {"exercise": "Push ups", "reps": 25, "day": "2026-12-05"},
              {"exercise": "bag", "rounds": 5, "feel": "hard", "day": "2026-12-05"},
              {"exercise": "squat", "sets": 3, "reps": 5, "weight": 80, "unit": "kg", "day": "2026-12-05"},
              {"exercise": "squat", "sets": 3, "reps": 8, "weight": 175, "unit": "lb", "day": "2026-12-06"}):
        W.log_entry(dict(f), source="app", now=LATER)


def t_progress_keeps_only_what_was_logged():
    _seed()
    check("names that differ only in case, spaces or a plural are one exercise",
          W.exercise_key("Push ups") == W.exercise_key("push-up") == W.exercise_key("pushups")
          and W.exercise_key("Bench Press") == W.exercise_key("bench press")
          and W.exercise_key("press") == "press")
    p = W.progress(90, now=LATER)
    names = {g["key"]: g for g in p["exercises"]}
    bench = names[W.exercise_key("bench press")]
    check("bench: three sessions grouped as one", bench["times"] == 3, str(bench)[:200])
    check("... the heaviest is a logged number, and the tie goes to more reps",
          bench["best"]["weight"] == {"weight": 155.0, "unit": "lb", "reps": 8, "day": "2026-12-04"},
          str(bench["best"]))
    check("... history newest first", bench["history"][0]["day"] == "2026-12-04"
          and bench["first_day"] == "2026-11-20", str(bench["history"]))
    pu = names[W.exercise_key("push ups")]
    check("push ups: most reps 25 from two spellings", pu["best"]["reps"] == 25 and pu["times"] == 2)
    sq = names[W.exercise_key("squat")]
    check("kg and lb are compared fairly: 80 kg beats 175 lb",
          sq["best"]["weight"]["weight"] == 80.0 and sq["best"]["weight"]["unit"] == "kg",
          str(sq["best"]))
    check("rounds count as a best too", names["bag"]["best"]["rounds"] == 5)
    check("no estimate is invented: no one-rep max, no score",
          all(set(g["best"]) <= {"weight", "reps", "rounds", "minutes"} for g in p["exercises"]))
    check("days trained is counted, never a streak", p["days_trained"] == 5
          and "streak" not in json.dumps(p).lower(), str(p["days_trained"]))
    one = W.progress(90, exercise="push-ups", now=LATER)
    check("asking for one exercise gives only that one",
          [g["key"] for g in one["exercises"]] == [W.exercise_key("push ups")])


def t_progress_in_words():
    _seed()
    said = W.describe_progress(90, now=LATER)
    check("the overview names each exercise's best in plain words",
          "Bench press: heaviest 155 lb for 8" in said and "most rounds 5" in said, said)
    check("... and says rest days count", W.PROGRESS_WORDS_TEXT["rest"] in said, said)
    one = W.describe_exercise("bench press", 90, now=LATER)
    check("one exercise: times, since when, best and recent",
          one.startswith("Bench press: logged 3 times since 2026-11-20.")
          and "Best: heaviest 155 lb for 8" in one, one)
    fresh()
    check("an empty log says how to start, and never scolds",
          W.describe_progress(90, now=LATER) == W.PROGRESS_WORDS_TEXT["empty"])
    all_words = " ".join(W.PROGRESS_WORDS_TEXT.values()).lower()
    for bad in ("streak", "score", "great job", "well done", "push harder", "jarvis", "failed"):
        check(f"no {bad!r} in the progress words", bad not in all_words)


def t_progress_sentences():
    _seed()
    P = W.parse_progress_phrase
    for sentence in ("show my workout progress", "my workout bests", "what are my personal records",
                     "show my prs", "how is my training going"):
        check(f"{sentence!r} is the overview", P(sentence) == ("progress", {}), str(P(sentence)))
    check("'show my workout progress on squats' names one",
          P("show my workout progress on squats") == ("progress_one", {"exercise": "squats"}))
    import unittest.mock as mock
    with mock.patch.object(time, "time", return_value=LATER):
        check("'my best bench press' names a logged exercise",
              P("what's my best bench press") == ("progress_one", {"exercise": "bench press"}),
              str(P("what's my best bench press")))
        check("'how am I doing on push ups' names a logged exercise",
              P("how am i doing on push ups") == ("progress_one", {"exercise": "push ups"}))
        for sentence in ("how am i doing on my goals", "what's my best time", "my best friend",
                         "show my progress on atlas", "my progress on the house move"):
            check(f"{sentence!r} is not ours (nothing logged by that name)", P(sentence) is None,
                  str(P(sentence)))
        import jarvis_quick as Q
        intent = Q._match("what's my best bench press?", LATER)
        check("the fast path matches a progress sentence", intent is not None
              and intent.name == "workout_progress", str(intent))
        res = Q._run_workout_progress(intent)
        check("... read only, answered privately", res.private is True
              and res.reply.startswith("Bench press: logged 3 times"), res.reply)
        res = Q._run_workout_progress(Q._match("show my workout progress on curls", LATER))
        check("an exercise with nothing logged says so plainly",
              res.reply == "I have nothing logged for curls in the last 90 days.", res.reply)


def t_the_progress_route():
    _seed()
    Handler = _handler_class()
    W.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: h.body)
    import unittest.mock as mock
    with mock.patch.object(time, "time", return_value=LATER):
        code, out = Handler(path="/api/workout/progress").do_GET()
        check("GET /api/workout/progress answers every exercise, newest first",
              code == 200 and out["days"] == 90 and out["exercises"][0]["last_day"] == "2026-12-06"
              and out["words"] == W.PROGRESS_WORDS_TEXT, str(out)[:240])
        check("... each with a best line both apps can show",
              all("best_line" in g and "history" in g for g in out["exercises"]))
        code, out = Handler(path="/api/workout/progress?exercise=Bench%20Press&days=30").do_GET()
        check("?exercise= narrows to one", code == 200 and len(out["exercises"]) == 1
              and out["exercises"][0]["times"] == 3, str(out)[:200])
        code, out = Handler(path="/api/workout/progress?days=999").do_GET()
        check("a bad days is a plain 400", code == 400, str(out))
        code, out = Handler(path="/api/workout/progress", body=b"{}").do_POST()
        check("progress is read-only: POST is not a route", code == 404, str(out))


# --------------------------------------------------------------------------
#   Step 4: next-session ideas
# --------------------------------------------------------------------------

def _seed_ideas(progress_mode="feel", days_per_week=None):
    fresh()
    W.save({"progress": progress_mode, "days_per_week": days_per_week})
    for f in ({"exercise": "bench press", "sets": 3, "reps": 8, "weight": 135, "feel": "easy", "day": "2026-12-01"},
              {"exercise": "Bench press", "sets": 3, "reps": 8, "weight": 140, "feel": "easy", "day": "2026-12-08"},
              {"exercise": "squat", "sets": 3, "reps": 5, "weight": 80, "unit": "kg", "feel": "easy", "day": "2026-12-08"},
              {"exercise": "bag", "rounds": 5, "feel": "hard", "day": "2026-12-09"},
              {"exercise": "push ups", "reps": 20, "day": "2026-12-09"},
              {"exercise": "Workout", "note": "easy walk", "day": "2026-12-09"}):
        W.log_entry(dict(f), source="app", now=LATER)


def t_ideas_come_from_the_owners_own_sessions():
    _seed_ideas("weight")
    got = W.ideas(now=LATER)
    by = {i["exercise"]: i for i in got["ideas"]}
    check("one idea per exercise done lately, no new exercise, no note-only entry",
          set(by) == {"Bench press", "Squat", "Bag", "Push ups"}, str(list(by)))
    check("'Add weight' + felt easy: one small step from the LAST session (140 -> 145 lb)",
          by["Bench press"]["idea"] == "Bench press: 3 sets of 8 at 145 lb.", by["Bench press"]["idea"])
    check("... a kg lift steps 2.5 kg", by["Squat"]["idea"] == "Squat: 3 sets of 5 at 82.5 kg.",
          by["Squat"]["idea"])
    check("felt hard never gets more", by["Bag"]["idea"] == "Bag: 5 rounds." and "hard" in by["Bag"]["why"],
          str(by["Bag"]))
    check("no feel given: nothing changes", by["Push ups"]["idea"] == "Push ups: 20 reps.")
    check("every answer says the owner decides", got["decide"] == W.IDEA_WORDS["decide"])
    _seed_ideas("reps")
    by = {i["exercise"]: i for i in W.ideas(now=LATER)["ideas"]}
    check("'Add reps' + felt easy: one rep more, same weight",
          by["Bench press"]["idea"] == "Bench press: 3 sets of 9 at 140 lb.", by["Bench press"]["idea"])
    _seed_ideas("feel")
    by = {i["exercise"]: i for i in W.ideas(now=LATER)["ideas"]}
    check("'By feel': numbers stay the same even after an easy session",
          by["Bench press"]["idea"] == "Bench press: 3 sets of 8 at 140 lb.", by["Bench press"]["idea"])
    _seed_ideas("off")
    got = W.ideas(now=LATER)
    check("'Off': no ideas at all", got["off"] is True and got["ideas"] == []
          and got["said"] == W.IDEA_WORDS["off"])


def t_ideas_never_push_harder_when_easier():
    _seed_ideas("weight")
    by = {i["exercise"]: i for i in W.ideas(easier=True, now=LATER)["ideas"]}
    check("an easier day takes a set off, never adds weight",
          by["Bench press"]["idea"] == "Bench press: 2 sets of 8 at 140 lb.", by["Bench press"]["idea"])
    check("... a round off the bag", by["Bag"]["idea"] == "Bag: 4 rounds.", by["Bag"]["idea"])
    for i in by.values():
        check(f"{i['exercise']}: no number goes up on an easier day",
              "145" not in i["idea"] and "82.5" not in i["idea"], i["idea"])


def t_ideas_say_rest_counts():
    _seed_ideas("feel", days_per_week=2)
    got = W.ideas(now=LATER)
    check("once the usual days are done this week, a rest day is named as progress",
          "rest day counts as progress" in got["rest"], got["rest"])
    said = W.describe_ideas(now=LATER)
    check("the chat answer lists ideas and says the owner decides",
          said.startswith("Ideas for next time") and W.IDEA_WORDS["decide"] in said, said)
    fresh()
    check("an empty log says how to start", W.describe_ideas(now=LATER) == W.IDEA_WORDS["none"])
    words = " ".join(W.IDEA_WORDS.values()).lower()
    for bad in ("streak", "score", "great job", "well done", "push harder", "jarvis", "must", "failed"):
        check(f"no {bad!r} in the idea words", bad not in words)


def t_ideas_sentences_and_route():
    _seed_ideas("weight")
    P = W.parse_ideas_phrase
    for sentence in ("what should i do next workout", "next workout ideas", "workout ideas",
                     "what should I lift next time?", "give me ideas for my next session"):
        check(f"{sentence!r} asks for ideas", P(sentence) == ("ideas", {}), str(P(sentence)))
    for sentence in ("what should i do today", "ideas for dinner", "what should i do next"):
        check(f"{sentence!r} is not ours", P(sentence) is None)
    import unittest.mock as mock
    import jarvis_quick as Q
    with mock.patch.object(time, "time", return_value=LATER):
        intent = Q._match("What should I do next workout?", LATER)
        check("the fast path matches", intent is not None and intent.name == "workout_ideas", str(intent))
        res = Q._run_workout_ideas(intent)
        check("... answered privately, ideas only", res.private is True
              and "145 lb" in res.reply and W.IDEA_WORDS["decide"] in res.reply, res.reply)
        Handler = _handler_class()
        W.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True,
                  read_body=lambda h: h.body)
        code, out = Handler(path="/api/workout/ideas").do_GET()
        check("GET /api/workout/ideas answers the ideas both apps show",
              code == 200 and out["ok"] and len(out["ideas"]) == 4
              and {"exercise", "last", "idea", "why"} <= set(out["ideas"][0]), str(out)[:240])
        code, out = Handler(path="/api/workout/ideas", body=b"{}").do_POST()
        check("ideas are read-only: POST is not a route", code == 404)


def main():
    tests = [t_no_profile_means_the_starting_values,
             t_a_save_changes_only_the_fields_it_names,
             t_every_setting_is_checked,
             t_clear_puts_everything_back,
             t_describe_reads_back_without_judging,
             t_the_chat_sentences,
             t_the_fast_path_reaches_it_through_the_seam,
             t_it_is_not_learned_and_cannot_learn,
             t_no_network_no_model_no_crisis_logic,
             t_no_banned_word_in_any_sentence,
             t_the_route_answers_the_shapes_both_apps_read,
             t_the_plugin_folder_installs_it,
             t_a_log_entry_keeps_only_what_was_said,
             t_every_log_value_is_checked,
             t_delete_and_undo,
             t_the_log_sentences,
             t_logging_through_the_fast_path,
             t_the_log_route,
             t_progress_keeps_only_what_was_logged,
             t_progress_in_words,
             t_progress_sentences,
             t_the_progress_route,
             t_ideas_come_from_the_owners_own_sessions,
             t_ideas_never_push_harder_when_easier,
             t_ideas_say_rest_counts,
             t_ideas_sentences_and_route]
    for fn in tests:
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    for name in FAILED:
        print("  FAIL:", name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
