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
    plain 400, a bad token with 401, and leaves an unrelated route alone.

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
    quick = (HERE / "jarvis_quick.py").read_text(encoding="utf-8")
    check("jarvis_quick never imports the workout module by name",
          "import jarvis_workout" not in quick and "jarvis_workout." not in quick)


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
             t_the_plugin_folder_installs_it]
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
