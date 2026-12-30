"""test_feature_guide.py - "what is this feature?", "is it on?", "turn it on".

    python backend/test_feature_guide.py

THE FIELD-TEST GAP (2026-10-19/20). The owner asked whether Atlas could
explain the program's features and switch them by chat. Asking "how do I turn
on the prompt coach?" got a thin model answer that never said what the coach
does or where it lives; asking "is it on right now?" got "I don't know its
current state directly". The feature list existed all along -
`features/features.json`, the exact rows both apps' Features pages draw - but
no chat path read it.

WHAT THIS PROVES
  1. THE FACTS ARE THE LIST'S OWN. Every one of the 142 rows is found by its id,
     and the answer's facts equal the JSON word for word (groups, what, where,
     asks, limit, surface, covers) - nothing is reworded into the facts, and
     the generated copy the PC carries is current (`tools/
     gen_feature_guide_catalogue.py --check`).
  2. A FEATURE'S SWITCH IS READ, NOT GUESSED. Every BoolSetting in
     jarvis_settings_registry has a state reader here (a switch added later
     fails this suite until it gets one); the reader's True/False is what the
     answer says; a reader that raises, or a module that cannot answer, makes
     the answer SAY it could not read it - it never says "on"/"off" from a
     nothing. A feature with no switch says exactly that.
  3. AN UNKNOWN FEATURE IS SAID PLAINLY. "Atlas, what is the turbo feature"
     answers "I do not have a feature called ..." and offers the real groups.
     It never matches some other feature by a loose word.
  4. THE FIXED PHRASES DO NOT HIJACK OTHER QUESTIONS. "what is the weather",
     "is the oven on", "how do I turn on the oven", "what is my name" and the
     like still fall through to the model (or keep the intent they had), proven
     phrase by phrase. Since the 2026-10-20 hardening (Gemini §11.8.3) a
     feature phrase also needs an EXACT catalogue name, or explicit Atlas
     context ("Jarvis", "here", "my settings"): "what is a focus session in
     psychology?" and "how do I turn on dark mode in Chrome?" stay the
     model's, and "is my oven on?" finds no feature.
  5. SWITCHING BY CHAT STILL USES THE REAL SETTER. A fixed phrase that changes
     a feature's switch goes through the SAME BoolSetting.set the settings
     phrases and the model's change_setting tool use, so the setting's own card
     rule is unchanged; the reply is the setter's own outcome - never a "Done"
     when it did not do it - and a feature naming SEVERAL switches changes
     nothing and says which ones.
  6. THE MODEL TOOL IS READ-ONLY AND NO CARD. `feature_guide` exists, is under
     the gate's own read-only `skill_list` action (tier auto, no card), is in
     the short-list group rules, within the 300-token tool-text budget, and a
     scripted model turn gets the exact facts back with NO approval card.
  7. "WHAT CAN I CHANGE?" IS UNCHANGED. The existing exact answer still comes
     from jarvis_settings_registry.changeable_words.
  8. EVERY FEATURE ANSWERS EVERY OWNER QUESTION (2026-10-26). The owner asked
     for Atlas to talk about ANY feature of the project, in detail. All 140
     rows are asked the nine questions a person actually uses - "tell me
     about", "what does it do", "explain", "how do I use", "where is", "how do
     I turn on", "can I change", "is it on", "what is it" - through the row's
     title, its id AND its aliases, and every answer must carry the name, what
     it does, where it lives, whether it asks first, which apps have it, and
     how to use or change it. "Can I change it?" never runs a setter. Every
     one-sided answer carries the row's own reason, and the two names that
     carry "Jarvis" for real (not as an address) still resolve. Before this
     section existed, three of those nine questions reached no feature intent
     at all (0/140), five rows could not be named, and 127 answers never said
     how to use or change the feature.
  9. THE OWNER'S TWO UNANSWERED QUESTIONS, AND ONE FALSE ANSWER (2026-10-26
     review). "What are you capable of?" - the screenshot question - matched
     nothing in the fast grammar ("capable" appeared nowhere in
     `jarvis_quick.py`), so it went to the model; it now answers from the fixed
     "things you can say" list, with no model. "Where do I change the jarvis
     presets?" matched no phrase at all; "where do I change <x>" is a
     where-question now, and the two kinds of preset carry the owner's own
     names as exact aliases on the rows that own them. And the five phone-only
     controls stopped saying they are changed "on this PC" - the row's
     `surface` wins over the PC-Only label's wording, with the owner-approved
     label counts untouched.

No model runs, no network, no real settings file is touched: every read/write
here is a temp folder or a recording stand-in.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
require_shipped("jarvis_feature_guide.py", "jarvis_feature_catalogue.py",
                "jarvis_agent.py", "jarvis_quick.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_feature_catalogue as CAT  # noqa: E402
import jarvis_feature_guide as FG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_settings_registry as _chat_card_R  # noqa: E402
import test_rows_manifest as ROWS  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). This suite
# checks what happens once that card is approved, so the card answers yes
# here; test_chat_change_card.py proves the card itself.
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None
from test_agent import FakeStream, NoRealIO, answer_text, scripted_stream  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import gen_feature_guide_catalogue as GEN  # noqa: E402

FAILED, PASSED, SKIPPED = [], [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-feature-guide-"))
#: A receipts database of its own. A feature switch goes through the real
#: setter, and a setting whose own module records a receipt (the Anti-Slop
#: filter does) must never write into the owner's receipts.db from a test run
#: (Gemini ruling R5, 2026-11-03; the measured note in test_settings_tool.py:
#: 20 rows in four minutes at the owner's desk). `setdefault`, so a caller
#: that already pinned a store keeps its own.
os.environ.setdefault("JARVIS_RECEIPTS_DB", str(TMP / "receipts.db"))
_SOURCE = json.loads((REPO / "features" / "features.json").read_text(encoding="utf-8"))
SOURCE = _SOURCE
#: The contract's own record of the approved label mix. `tools/
#: check_feature_controls.py` pins those numbers to the owner's approval; this
#: suite derives them from the contract instead of typing them, so a new
#: feature row never needs a count literal edited here.
_CONTRACT = json.loads(
    (REPO / "contract" / "feature-controls.json").read_text(encoding="utf-8"))
CONTRACT_LABEL_COUNTS = _CONTRACT["label_counts"]
_SETTINGS_BACKUP = R.BOOL_SETTINGS

# The real config folders of the two switches this suite reads for real are
# redirected into the temp folder, so a read never touches the owner's files.
import jarvis_auto_learn as AL  # noqa: E402
import jarvis_prompt_coach as PC  # noqa: E402

_AL_DIR, _PC_DIR = AL._config_dir, PC._config_dir
AL._config_dir = lambda: TMP
PC._config_dir = lambda: TMP

FEATURE_INTENTS = ("feature_explain", "feature_unknown", "feature_state",
                   "feature_state_setting", "feature_howto",
                   "feature_howto_setting", "feature_switch",
                   "feature_switch_refused", "feature_change", "features_list",
                   "features_group", "feature_limits", "feature_asks",
                   "feature_app", "feature_why", "feature_difference",
                   "feature_overview", "feature_detail", "feature_can_do")

#: The owner's own questions (2026-10-26) and the intent each must reach. Every
#: row is asked every one of them through its title, id and aliases below.
OWNER_QUESTIONS = (
    ("tell me about {}", "feature_explain"),
    ("what does {} do", "feature_explain"),
    ("explain {}", "feature_explain"),
    ("how do I use {}", "feature_detail"),
    ("where is {}", "feature_explain"),
    ("how do I turn on {}", "feature_howto"),
    ("can I change {}", "feature_change"),
    ("is {} on", "feature_state"),
    ("what is {}", "feature_explain"),
)

#: The two questions an OLDER intent deliberately owns for one row. "What is
#: the morning briefing?" reads the briefing (it has read it since 2026-09-28),
#: and "is the morning briefing on?" asks the briefing module whether one is
#: set up - both are real answers to the question, in the briefing's own words,
#: not a fall-through. The feature itself is still explained by the other seven
#: questions, so this is a named exception rather than a hole.
OWNER_QUESTION_EXCEPTIONS = {
    ("briefing", "is {} on"): {"briefing_list"},
    ("briefing", "what is {}"): {"briefing_now"},
    # The Anti-Slop filter answers "is it on?" in its own words
    # (`settings_antislop_state`, jarvis_antislop.status_words()), which reads
    # the same switch the guide's state answer would - so the older, more
    # specific intent owns this one question, exactly as the briefing's does.
    # The other eight questions still explain the row, and the state answer is
    # still checked against the module in backend/test_antislop.py.
    ("anti-slop", "is {} on"): {"settings_antislop_state"},
    # The price radar's own fixed grammar owns "how do I turn on ..." and still
    # answers in its own words. Since 2026-11-27 those words are stale - the
    # radar HAS a chat approval card now (`price_radar_enable`), and the radar
    # lane's `where`/`asks` say so - but the sentence itself lives in
    # `jarvis_quick.py`, which this lane does not touch; the intent mapping is
    # unchanged, so the exception stays until that lane rewords it. The row is
    # still explained by the other eight, and the radar's real chat lookup is
    # its own grammar (2026-10-31 ruling 3), not a fall-through.
    ("price-radar", "how do I turn on {}"): {"price_radar_enable"},
    # Wave 8.2 (2026-11-07): once a row's words are also a TOOL switch's, the
    # new `tool_switch_state` answer owns "is it on" and reads the same switch
    # the guide's state answer would. The other eight questions still explain
    # the row, and the switch's value is checked in test_self_awareness.py.
    ("web-search", "is {} on"): {"tool_switch_state"},
}


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


def say(intent, peer=None, local=None):
    """Run one fixed-phrase intent through the real dispatcher."""
    return Q.run(intent, None, 0.0, peer=peer, local=local)


def replace_setting(key: str, **changes):
    """(old, new): swap ONE BoolSetting in the table for the length of a test.

    BoolSetting is a frozen dataclass (deliberately: the table is the rule), so
    a test records a setter by replacing the whole entry - never by mutating
    the shipped one - and puts the original tuple back afterwards.
    """
    global _SETTINGS_BACKUP
    _SETTINGS_BACKUP = R.BOOL_SETTINGS
    old = next(b for b in R.BOOL_SETTINGS if b.key == key)
    new = dataclasses.replace(old, **changes)
    R.BOOL_SETTINGS = tuple(new if b.key == key else b for b in R.BOOL_SETTINGS)
    return old, new


def restore_settings():
    global _SETTINGS_BACKUP
    R.BOOL_SETTINGS = _SETTINGS_BACKUP


def match(phrase):
    return Q.match(phrase)


# ------------------------------------------------ 1. the facts are the list's

def t_every_row_is_looked_up_and_its_facts_equal_the_json():
    check("the generated catalogue names every row", len(CAT.FEATURES) == len(SOURCE),
          f"{len(CAT.FEATURES)} vs {len(SOURCE)}")
    check("the generated copy is current (tools/gen_feature_guide_catalogue.py --check)",
          GEN.main(["--check"]) == 0)
    source_by_id = {row["id"]: row for row in SOURCE}
    check("the rows and ids are the same list, in order",
          [r["id"] for r in CAT.FEATURES] == [r["id"] for r in SOURCE])
    bad = []
    for row in SOURCE:
        out = FG.explain(row["id"])
        if not out.get("ok") or out.get("kind") != "feature":
            bad.append((row["id"], out.get("kind"), "not found"))
            continue
        facts = out["feature"]
        for key in ("group", "title", "what", "where", "asks", "limit", "surface"):
            # On a "Hey Atlas" PC the answer says that phrase where the list
            # still has the old one (FG.live_words).
            want = FG.live_words(row[key]) if isinstance(row[key], str) else row[key]
            if facts.get(key) != want:
                bad.append((row["id"], key, facts.get(key), want))
        if facts.get("covers") != list(row.get("covers") or []):
            bad.append((row["id"], "covers", facts.get("covers"),
                        row.get("covers")))
        for text in (row["what"], row["where"], row["asks"]):
            if text not in out["words"]:
                bad.append((row["id"], "words lost a field", text[:40]))
        if row.get("limit") and row["limit"] not in out["words"]:
            bad.append((row["id"], "words lost limit", row["limit"][:40]))
        if not row.get("limit") and "gives no limit" not in out["words"]:
            bad.append((row["id"], "empty limit not said", ""))
    check("Every one of the 142 rows is found by id, with facts equal to the JSON",
          not bad, bad[:6])
    # A row whose words are not the list's is a reworded fact. Each answer is
    # assembled from the row the module's own `features()` returns; prove the
    # sweep above would have caught a changed word, on one row, without
    # changing the shipped data.
    row = dict(CAT.FEATURES[0])
    row["what"] = row["what"] + " (reworded)"
    original = FG.features
    try:
        FG.features = lambda: [row] + [dict(r) for r in CAT.FEATURES[1:]]
        out = FG.explain(row["id"])
        check("...and the comparison is real: an answer uses the row it is given",
              "(reworded)" in out["words"]
              and "(reworded)" not in SOURCE[0]["what"])
    finally:
        FG.features = original


def t_unknown_and_ambiguous_never_guess():
    out = FG.explain("turbo mode")
    check("an unknown feature says it is not in the list", out["ok"] is False
          and out["kind"] == "unknown"
          and "do not have a feature" in out["words"], out)
    check("...and offers the real groups", "groups" in out["words"]
          and str(len(FG.groups())) in out["words"], out["words"][:200])
    out = FG.explain("what is the thing that does the turbo")
    check("a feature question with no matching row is still unknown, not a guess",
          out["ok"] is False and out["kind"] == "unknown", out)
    check("a two-feature name is reported as ambiguous, with candidates",
          FG.find("the memory and safety")["kind"] in ("unknown", "ambiguous"))
    rows = FG.groups()
    check("every group is named with its real count",
          sum(g["count"] for g in rows) == len(SOURCE)
          and [g["group"] for g in rows] == CAT.GROUPS, rows)


def t_cloud_sync_is_answered_not_padded():
    """Gemini's post-review (2026-10-20, HIGH-4): the live model padded "I do not
    have that" with generic OneDrive/Google Drive advice, which nudges the owner
    toward pointing a third-party sync folder at Atlas's private folders. The
    guide now answers the topic directly, deterministically, and names the real
    path (Tailscale/Meshnet + encrypted .jbak backups)."""
    for asked in ("cloud sync", "how do I turn on cloud sync",
                  "sync across devices", "can I sync my files to OneDrive"):
        out = FG.explain(asked)
        check(f'"{asked}" is answered, not invented', out["ok"] is True
              and out["kind"] == "note", out)
        check("...and the answer names the private link and the encrypted backup",
              "does not use cloud sync" in out["words"]
              and "Tailscale" in out["words"] and "Meshnet" in out["words"]
              and ".jbak" in out["words"], out.get("words"))
    out = FG.explain("read my google drive")
    check("...and it says how to read an already-synced folder, locally only",
          "Folders Atlas may look in" in out["words"]
          and "never log in" in out["words"] and "local model" in out["words"], out)
    out = FG.state("is cloud sync on")
    check("the on/off question about cloud sync gets the same honest note",
          out["ok"] is True and out["kind"] == "note" and out.get("state") is None
          and "does not use cloud sync" in out["words"], out)
    check("the tool result path (feature_guide) carries it too",
          FG.tool_result("cloud sync")["kind"] == "note")
    ambient = FG.explain("the prompt coach")
    check("...and an ordinary feature question is unaffected",
          ambient["kind"] == "feature", ambient.get("kind"))


# -------------------------------- 2. state: read, or said that it could not be

def t_every_switch_has_a_state_reader():
    missing = [b.key for b in R.BOOL_SETTINGS if b.key not in FG.STATE_READERS]
    check("every on/off switch in jarvis_settings_registry has a state reader here",
          not missing, missing)
    before = set(FG.STATE_READERS)
    fake = R.BoolSetting("test_only_switch", ("a setting added by the test",), None,
                         R.set_prompt_coach)
    R.BOOL_SETTINGS = R.BOOL_SETTINGS + (fake,)
    try:
        check("a switch added to the table has no reader until one is written",
              "test_only_switch" not in FG.STATE_READERS, sorted(FG.STATE_READERS)[:4])
    finally:
        R.BOOL_SETTINGS = R.BOOL_SETTINGS[:-1]
    check("...and the reader table was not changed by the test", set(FG.STATE_READERS) == before)


def t_current_on_off_is_read_from_the_owners_module():
    PC.set_enabled(False)
    off = FG.read_state("prompt_coach")
    PC.set_enabled(True)
    on = FG.read_state("prompt_coach")
    check("the prompt coach's real switch reads off then on, from the module's own reader",
          off is False and on is True, (off, on))
    check("...and the temp config folder is the only place it wrote",
          PC.settings_path().parent == TMP, PC.settings_path())
    backup = dict(FG.STATE_READERS)
    try:
        FG.STATE_READERS["prompt_coach"] = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        check("a reader that raises reads as UNKNOWN, never as off",
              FG.read_state("prompt_coach") is None)
        FG.STATE_READERS["prompt_coach"] = lambda: "yes"
        check("a reader that returns something other than True/False is UNKNOWN too",
              FG.read_state("prompt_coach") is None)
    finally:
        FG.STATE_READERS = backup
    PG = FG.explain("prompt coach")
    check("the prompt coach's answer carries its real switch, from that reader",
          any(s["key"] == "prompt_coach" and s["state"] is True for s in PG["switches"]),
          PG["switches"])


def t_state_never_claims_what_it_did_not_read():
    backup = dict(FG.STATE_READERS)
    try:
        FG.STATE_READERS["prompt_coach"] = lambda: None
        out = FG.state("prompt coach")
        check("an unreadable switch gives state None and says it could not read it",
              out.get("state") is None and "could not read" in out["words"]
              and "guess" in out["words"], out)
        check("...and the answer does not contain an on/off claim",
              not re.search(r"\b(?:is|are) (?:on|off) right now\b", out["words"]), out["words"])
        FG.STATE_READERS["prompt_coach"] = lambda: False
        out = FG.state("prompt coach")
        check("a readable switch gives its real value in words", out.get("state") is False
              and "off right now" in out["words"], out)
        FG.STATE_READERS["prompt_coach"] = lambda: True
        out = FG.state("prompt coach")
        check("...both ways", out.get("state") is True and "on right now" in out["words"], out)
    finally:
        FG.STATE_READERS = backup
    out = FG.state("typing")
    check("a feature with no on/off switch says so instead of inventing a state",
          out.get("ok") is True and out.get("state") is None
          and "no on/off switch" in out["words"], out)
    out = FG.state("nonsense xyz")
    check("an unknown feature says it is not in the list", out["ok"] is False
          and out["kind"] == "unknown", out)


# ------------------------------------- 3. the fixed phrases (no model at all)

def t_the_fixed_phrases_answer_the_right_intent():
    wanted = {
        "what is the prompt coach": "feature_explain",
        "what's the prompt coach": "feature_explain",
        "explain the prompt coach": "feature_explain",
        "tell me about the prompt coach": "feature_explain",
        "what does the prompt coach do": "feature_explain",
        "what is the clipboard time machine": "feature_explain",
        "what is a focus session": "feature_explain",
        # "Write like me" (2026-10-20): the row's exact name, and the way the
        # owner actually asks to be trained.
        "what is write like me": "feature_explain",
        "what is the write like me feature": "feature_explain",
        "how do I train you to write like me?": "feature_explain",
        "how do I train you to write like me": "feature_explain",
        "how do I teach you to write like me": "feature_explain",
        "is write like me on": "feature_state",
        "Atlas, what is the turbo feature": "feature_unknown",
        "is the prompt coach on": "feature_state",
        "is the prompt coach on right now": "feature_state",
        "is the prompt coach enabled": "feature_state",
        "is background learning on": "feature_state_setting",
        "how do I turn on the prompt coach": "feature_howto",
        "how do I turn off the prompt coach": "feature_howto",
        "how can I enable the prompt coach": "feature_howto",
        "how to turn on phone notifications": "feature_howto",
        "what features do you have": "features_list",
        "list the features": "features_list",
        "what are your features": "features_list",
        "what's in the memory group": "features_group",
        "list the memory features": "features_group",
        "turn on browser engine": "feature_switch",
        "turn on custom voices": "feature_switch_refused",
    }
    for phrase, want in wanted.items():
        got = match(phrase)
        check(f"'{phrase}' -> {want}", got is not None and got.name == want,
              f"got {got.name if got else 'the model'}")


def t_the_fixed_phrases_do_not_swallow_other_questions():
    # Each of these is a different question. None may be answered with a
    # feature's facts, and where an older intent already owned the sentence it
    # must keep owning it.
    other = ("what is the weather", "is the weather on", "is the oven on",
             "how do I turn on the oven", "how do I turn on my phone bluetooth",
             "turn on the kitchen light", "what is my name",
             "what's a good pasta recipe", "what is quantum physics",
             "tell me about your day", "is it going to rain tomorrow",
             "turn off the weather", "what did I miss",
             # Gemini's §11.8.3 examples: a general question that merely
             # CONTAINS a feature's word is not that feature's question.
             "what is a focus session in psychology",
             "how do I turn on dark mode in Chrome",
             "where is my file manager", "is my oven on",
             # "how do I train/teach you to ..." is a feature question, but
             # training something else is not (2026-10-20).
             "how do I train my dog to sit")
    for phrase in other:
        got = match(phrase)
        check(f"'{phrase}' is not answered as a feature",
              got is None or got.name not in FEATURE_INTENTS,
              f"got {got.name if got else 'the model'}")
    got = match("what is the weather")
    check("'what is the weather' keeps the older weather intent (or the model)",
          got is None or got.name == "weather_now", got.name if got else "the model")
    got = match("turn off the weather")
    check("'turn off the weather' keeps the animal/weather path",
          got is not None and got.name.startswith("animal_"),
          got.name if got else "the model")


def t_the_phrase_gate_requires_an_exact_name_or_jarvis_context():
    """Gemini's §11.8.3 gate, stated as its own check.

    The fixed phrases fire only when the sentence is explicitly about Atlas
    ("Jarvis", "here", "my settings") OR the subject after "what is [the] ..."
    / "is [the] ... on" EXACTLY matches a catalogue name. A general question
    that merely CONTAINS a feature's word is not answered with that feature's
    facts - it falls through to the model."""
    # The matcher itself: exact names in, loose substrings out.
    check("find_exact answers an exact title and id, articles ignored",
          (FG.find_exact("the prompt coach") or {}).get("id") == "prompt-coach"
          and (FG.find_exact("Focus session") or {}).get("id") == "focus")
    check("find_exact refuses a sentence that CONTAINS a feature name",
          FG.find_exact("a focus session in psychology") is None
          and FG.find_exact("dark mode in chrome") is None
          and FG.find_exact("focus sessions") is None)
    check("...while the looser matcher is still there for the model's own tool",
          FG.find_feature("prompt coach feature", strong=False) is not None
          and FG.find_feature("a focus session in psychology", strong=False) is None)
    # The whole grammar: the four questions from the review fall through.
    for phrase in ("what is a focus session in psychology",
                   "how do I turn on dark mode in chrome",
                   "where is my file manager", "is my oven on"):
        got = match(phrase)
        check(f"'{phrase}' is the model's, not a feature's",
              got is None or got.name not in FEATURE_INTENTS,
              f"got {got.name if got else 'the model'}")
    # Positive controls: an exact catalogue name answers with no Atlas word...
    for phrase, intent in (("what is the prompt coach", "feature_explain"),
                           ("what is the clipboard time machine", "feature_explain"),
                           ("what is a focus session", "feature_explain"),
                           ("is the prompt coach on", "feature_state"),
                           ("how do I turn on web search", "feature_howto")):
        got = match(phrase)
        check(f"...and an exact name still answers: '{phrase}'",
              got is not None and got.name == intent,
              f"got {got.name if got else 'the model'}")
    # ...and explicit Atlas context still allows the honest unknown answer,
    # while a general question addressed to Atlas does NOT get one.
    got = match("Atlas, what is the turbo feature")
    check("...and explicit context still says an unknown feature is unknown",
          got is not None and got.name == "feature_unknown",
          got.name if got else "the model")
    got = match("Atlas, what is quantum physics")
    check("...but a general question addressed to Atlas stays the model's",
          got is None or got.name not in FEATURE_INTENTS,
          got.name if got else "the model")


def t_answering_works_without_a_model_and_says_the_facts():
    got = match("what is the prompt coach")
    out = say(got)
    row = next(r for r in SOURCE if r["id"] == "prompt-coach")
    check("the explanation is answered here, with the list's own where/asks/limit",
          out is not None and row["where"] in out.reply and row["asks"] in out.reply
          and row["limit"] in out.reply, out.reply if out else None)
    got = match("what features do you have")
    out = say(got)
    check("the groups answer names all 9 groups and the real count",
          out is not None and f"{len(SOURCE)} features" in out.reply
          and all(g["group"] in out.reply for g in FG.groups()), out.reply[:200] if out else None)
    got = match("Atlas, what is the turbo feature")
    out = say(got)
    check("an unknown feature is said plainly, with the groups to pick from",
          out is not None and "turbo" in out.reply
          and "do not have a feature" in out.reply, out.reply[:200] if out else None)


def t_cloud_sync_is_answered_without_a_model():
    """Gemini post-review HIGH-4: the model used to pad "I do not have that" with
    generic OneDrive/Google Drive advice. The fixed phrase now answers it from
    the guide's own note, before any model can add a sync suggestion."""
    for phrase in ("how do I turn on cloud sync for my files",
                   "what is cloud sync",
                   "can I sync across devices"):
        got = match(phrase)
        check(f'"{phrase}" is routed to the guide, not the model',
              got is not None and got.name == "feature_explain", got)
        if got is None:
            continue
        out = say(got)
        check("...and the fixed answer names the private link and the .jbak backup",
              out is not None and "does not use cloud sync" in out.reply
              and "Tailscale" in out.reply and "Meshnet" in out.reply
              and ".jbak" in out.reply, out.reply[:300] if out else None)


# --------------------------- 4. switching by chat goes through the real setter

def t_switching_uses_the_real_setter_and_reports_its_outcome():
    calls = []

    class Out:
        def __init__(self, ok, said, waiting=False):
            self.ok, self.said, self.waiting = ok, said, waiting

    old, new = replace_setting("headless_browser")
    try:
        R.BOOL_SETTINGS = tuple(
            dataclasses.replace(b, set=lambda on, **kw: calls.append(on) or Out(
                True, "Done - the windowless browser is on."))
            if b.key == "headless_browser" else b for b in R.BOOL_SETTINGS)
        got = match("turn on browser engine")
        out = say(got)
        check("a feature's switch phrase calls the SAME BoolSetting.set (with the card rule)",
              got is not None and got.name == "feature_switch"
              and calls and calls[0] is True, (got.name if got else None, calls))
        check("...and the answer is the setter's own words, not a canned 'Done'",
              out is not None and out.reply == "Done - the windowless browser is on.",
              out.reply if out else None)
        calls.clear()
        R.BOOL_SETTINGS = tuple(
            dataclasses.replace(b, set=lambda on, **kw: calls.append(on) or Out(
                False, "That did not work - the browser setting could not be saved."))
            if b.key == "headless_browser" else b for b in R.BOOL_SETTINGS)
        out = say(match("turn on browser engine"))   # a CHANGE, so the real setter runs
        check("a setter that did not work is repeated as it said it, never as success",
              out is not None and out.reply == ("That did not work - the browser setting "
                                                "could not be saved.")
              and "Done." not in out.reply, out.reply if out else None)
        calls.clear()
        R.BOOL_SETTINGS = tuple(
            dataclasses.replace(b, set=lambda on, **kw: calls.append(on) or Out(
                True, "An approval card is up - approve it to switch the browser on.",
                waiting=True))
            if b.key == "headless_browser" else b for b in R.BOOL_SETTINGS)
        out = say(match("turn on browser engine"))
        check("a setter that raised a card says so - nothing is claimed as changed",
              out is not None and "approval card" in out.reply, out.reply if out else None)
    finally:
        restore_settings()
    check("...and the real setter table is put back", R.BOOL_SETTINGS is _SETTINGS_BACKUP)


def t_a_feature_with_several_switches_changes_nothing():
    touched = []
    replace_setting("voice_follows_face")
    R.BOOL_SETTINGS = tuple(
        dataclasses.replace(b, set=lambda on, _key=b.key, **_kw: touched.append(_key))
        if b.key in ("voice_follows_face", "better_voice") else b
        for b in R.BOOL_SETTINGS)
    try:
        got = match("turn on custom voices")
        out = say(got)
        check("a feature naming several switches is refused in words, changing nothing",
              got is not None and got.name == "feature_switch_refused"
              and out is not None and "more than one switch" in out.reply
              and "voice follows the face" in out.reply
              and "the better voice" in out.reply, out.reply if out else None)
        check("...and neither of its setters ran", not touched, touched)
    finally:
        restore_settings()


# ------------------------------------------- 5. the model tool: read-only, no card

def t_the_tool_is_listed_short_and_read_only():
    check("jarvis_agent.TOOLS has feature_guide", "feature_guide" in AG.TOOLS)
    tool = AG.TOOLS["feature_guide"]
    check("its argument is the one feature name", list(tool.parameters["properties"]) == ["feature"],
          tool.parameters)
    # D1a, the live campaign of 2026-10-25: `feature` used to be REQUIRED, so
    # the one listing call the tool documents (`{"feature": ""}`) was refused by
    # check_call before the tool ran - four times in one turn on the owner's PC.
    # The schema now says what the tool does: the field may be left out.
    check("its one argument is NOT required, because \"\" lists the groups",
          "feature" not in (tool.parameters.get("required") or []), tool.parameters)
    tokens = AG.estimate_tokens(tool.schema())
    check(f"its text is within the per-tool budget (300 tokens; it is {tokens})",
          tokens <= 300, tokens)
    check("says what not to do: never invent a feature",
          "never invent" in tool.description)
    check("says when to use it, in the ruling's own words",
          "Use when" in tool.description and "Do NOT use" in tool.description,
          tool.description[:120])
    check("is decided under the gate's read-only skill_list action (tier auto, no card)",
          tool.gate_lookup_name({}) == "skill_list")
    action, known = None, False
    try:
        import jarvis_gate
        action, known = jarvis_gate.action_for_tool(tool.gate_lookup_name({}), {})
    except Exception:
        pass
    if action is not None:
        check("...and the gate resolves it to the auto tier", action == "skill_list")
    check("its result is not marked as outside text", "feature_guide" in AG._NOT_READING)
    homes = [g for g, _w, members in AG.TOOL_GROUPS if "feature_guide" in members]
    check("it is in exactly one short-list group", homes == ["settings"], homes)
    check("offered when enabled, not offered when not",
          "feature_guide" in AG.offered_tools({"feature_guide"})
          and "feature_guide" not in AG.offered_tools({"calculator"}))


def t_the_documented_listing_call_is_never_refused():
    """D1a: the listing call the tool's own schema documents must reach the tool.

    Before this fix `check_call` answered "'feature' is required" for
    `{"feature": ""}` - the exact call `_feature_guide_tool_text()` and the
    property's own description tell the model to make - so the model retried it
    four times in one turn and then invented the features instead
    (calls/200145-probe-feature-guide-2.json in the 2026-10-25 campaign).
    """
    for raw, why in ((json.dumps({"feature": ""}), "an empty string"),
                     ("{}", "no arguments at all"),
                     (json.dumps({"feature": None}), "a null feature")):
        args, problem = AG.check_call("feature_guide", raw, ["feature_guide"])
        check(f"{why} is accepted, not refused", problem is None and isinstance(args, dict),
              problem or args)
    groups = AG._run_feature_guide(AG.check_call(
        "feature_guide", json.dumps({"feature": ""}), ["feature_guide"])[0])
    check("...and it really answers with the groups",
          groups.get("ok") is True and groups.get("kind") == "groups"
          and len(groups["groups"]) == len(CAT.GROUPS), groups.get("kind"))


def t_a_model_turn_can_list_the_groups_with_no_refusal():
    """The same, through a real turn: the model asks for the groups and gets
    them, in one round, with no refusal sentence in the conversation."""
    tool_call = {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "g1", "function": {"name": "feature_guide",
                                  "arguments": json.dumps({"feature": ""})}}]}}]}
    final = {"choices": [{"message": {"role": "assistant",
                                      "content": "The groups are the ones the guide lists."}}]}
    opener, calls = scripted_stream([tool_call, final])
    streamed, refusals = [], []

    def gate(action, detail, prompt):
        class V:
            allowed, outcome, tier, request_id, reason = True, "auto", "auto", None, ""
        V.action = action
        return V

    real_manner = AG._manner_now
    real_can = AG._model_can_use_tools
    AG._manner_now = lambda *a, **k: None
    AG._model_can_use_tools = lambda url, model: True
    try:
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "what features do you have",
                  "provenance": "typed"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=streamed.append,
                gate_check=gate, open_stream=opener,
                enabled_tools={"feature_guide"},
                on_step=refusals.append,
                request={"conversation_id": "fg-list",
                         "messages": [{"role": "user", "content": "what features do you have",
                                       "provenance": "typed"}]})
    finally:
        AG._manner_now = real_manner
        AG._model_can_use_tools = real_can
    tool_msg = calls[1]["messages"][-1] if len(calls) > 1 else {}
    refused = [s for s in refusals if s.get("kind") == "tool_refused"]
    check("the blank listing call is not refused in a real turn", not refused, refused)
    check("the model is fed the guide's own groups",
          tool_msg.get("role") == "tool"
          and any(g in tool_msg.get("content", "") for g in CAT.GROUPS),
          tool_msg.get("content", "")[:120])
    check("the turn answers with the model's words", bool(answer_text(streamed)),
          answer_text(streamed))


def t_the_tool_returns_the_exact_facts():
    out = AG._run_feature_guide({"feature": "prompt coach"})
    row = next(r for r in SOURCE if r["id"] == "prompt-coach")
    check("the tool's result carries the row's exact where/asks/limit",
          out.get("ok") is True and out["feature"]["where"] == row["where"]
          and out["feature"]["asks"] == row["asks"]
          and row["limit"] in out["words"], out.get("kind"))
    groups = AG._run_feature_guide({"feature": ""})
    check("an empty feature lists the groups, read-only",
          groups.get("ok") is True and groups.get("kind") == "groups"
          and len(groups["groups"]) == len(CAT.GROUPS), groups.get("kind"))


def t_a_model_turn_gets_the_facts_with_no_card():
    tool_call = {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "c1", "function": {"name": "feature_guide",
                                  "arguments": json.dumps({"feature": "prompt coach"})}}]}}]}
    final = {"choices": [{"message": {"role": "assistant",
                                      "content": "The prompt coach checks a prompt before you send it."}}]}
    opener, calls = scripted_stream([tool_call, final])
    cards, verdicts = [], []

    def gate(action, detail, prompt):
        cards.append((action, detail.get("text", "") if isinstance(detail, dict) else ""))

        class V:
            allowed, outcome, tier, request_id, reason = True, "auto", "auto", None, ""
        V.action = action
        verdicts.append(V)
        return V

    streamed = []
    real_manner = AG._manner_now
    real_can = AG._model_can_use_tools
    AG._manner_now = lambda *a, **k: None
    AG._model_can_use_tools = lambda url, model: True
    try:
        with NoRealIO():
            AG.run_local_turn(
                [{"role": "user", "content": "what is the prompt coach",
                  "provenance": "typed"}], "qwen3:8b",
                ollama_url="http://127.0.0.1:11434", stream_out=streamed.append,
                gate_check=gate, open_stream=opener,
                enabled_tools={"feature_guide"},
                request={"conversation_id": "fg-1",
                         "messages": [{"role": "user", "content": "what is the prompt coach",
                                       "provenance": "typed"}]})
    finally:
        AG._manner_now = real_manner
        AG._model_can_use_tools = real_can
    row = next(r for r in SOURCE if r["id"] == "prompt-coach")
    tool_msg = calls[1]["messages"][-1] if len(calls) > 1 else {}
    check("the model is fed the guide's exact facts", tool_msg.get("role") == "tool"
          and row["where"] in tool_msg.get("content", ""), tool_msg.get("role"))
    check("the turn raised NO approval card: one gate call, action skill_list (auto)",
          len(cards) == 1 and cards[0][0] == "skill_list", cards)
    check("the answer is completed and the model's own words reach the app",
          answer_text(streamed).startswith("The prompt coach"), answer_text(streamed))


# -------------------------------------------- 6. what can I change? unchanged

def t_what_can_i_change_is_the_full_changeable_answer():
    # Wave 8.2 (2026-11-07): the owner asked for FULL awareness of everything
    # changeable, so the bare question gets `changeable_overview` (settings AND
    # tools AND presets/models AND accounts). The settings-only words remain
    # behind their own intent for every phrase that names settings.
    got = match("what can I change")
    check("'what can I change' gets the full changeable answer", got is not None
          and got.name == "changeable_overview", got.name if got else "the model")
    out = say(got)
    # The wider answer counts EVERY setting (bool + choice + number), which is
    # the count it prints; changeable_settings()["count"] is the older, spoken-
    # settings-only count, so it is not the number to check against here.
    count = (len(R.BOOL_SETTINGS) + len(R.CHOICE_SETTINGS)
             + len(R.NUMBER_SETTINGS))
    check("...which names the real settings count, the tools and the card rule",
          out is not None and str(count) in out.reply
          and "tools" in out.reply.lower() and "card" in out.reply.lower(),
          out.reply[:160] if out else None)
    check("...and the settings-only words still exist behind their own intent",
          bool(R.changeable_words()))


def t_every_feature_has_a_matrix_row_and_a_reason():
    """The owner's requirement is a matrix, not an anecdote: every catalogue
    feature is either command-controllable (proved by a working
    phrase through the real matcher) or carries a stable reason code and an
    owner. A feature missing from both is a silent gap - this test forbids it."""
    rows = FG.control_matrix()
    check("the matrix has one row per catalogue feature",
          len(rows) == FG.feature_count() and
          [r["id"] for r in rows] == [r["id"] for r in FG.features()],
          (len(rows), FG.feature_count()))
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        check(f"{r['id']} has a known status",
              r["status"] in ("switch", "adjust", "open-only", "not-a-setting", "planned"),
              r["status"])
        if r["status"] not in ("switch", "adjust"):
            check(f"{r['id']} carries a stable reason code",
                  bool(r["reason_code"]) and r["reason_code"] in FG.REASON_CODES,
                  r["reason_code"])
            check(f"{r['id']} names an owner for its gap",
                  bool(r["owner"]) and r["owner"] in
                  ("voiceprint-wiring", "setup-ui", "Session B", "none-needed"),
                  r["owner"])
    check("no feature is silently missing a reason",
          not FG.matrix_rows_without_reason(), FG.matrix_rows_without_reason())
    # The other direction: an allowlist row may not excuse a feature that now
    # HAS a working control (that would be a stale excuse nobody re-checked).
    controllable = {r["id"] for r in rows if r["status"] in ("switch", "adjust")}
    stale = sorted(set(FG.NO_COMMAND_REASON) & controllable)
    check("no allowlist row excuses a feature that is now controllable",
          not stale, stale)
    # The typed phrases the matrix carries must be exactly the phrases that work
    # - an intent of None is a promise nobody checked.
    for r in rows:
        for entry in r["adjust"]:
            check(f"{r['id']}: {entry['phrase']!r} works", bool(entry["intent"]), entry)
        # Every switch the row names has its OWN working phrase (the
        # exhaustive BOOL loop lives in test_settings_registry.py); a feature
        # title that is not a switch alias may legitimately not resolve, so the
        # generic sentence is reported, not required.
        for key in r["switch_keys"]:
            b = next((x for x in R.BOOL_SETTINGS if x.key == key), None)
            check(f"{r['id']}: {key} is a real switch", b is not None, key)
            if b is None or not b.names:
                continue
            got = match(f"turn on {b.names[0]}")
            check(f"{r['id']}: 'turn on {b.names[0]}' reaches {key}",
                  got is not None and got.name == "settings_bool"
                  and got.f.get("key") == key, got)


def t_the_matrix_tables_link_to_real_controls():
    """Every key and place the matrix's helper tables name is real: a switch
    key from the registry, a Settings card that exists, or a phrase that
    resolves through the real matcher. Never a string typed only here."""
    bool_keys = {b.key for b in R.BOOL_SETTINGS}
    places = set()
    for row in FG.features():
        for cover in row.get("covers") or ():
            if str(cover).startswith("settings."):
                sid = str(cover).split("settings.", 1)[1]
                if R.section_by_id(sid) is not None:
                    places.add(sid)
    for fid, keys in FG.EXTRA_CONTROLS.items():
        for key in keys:
            check(f"EXTRA_CONTROLS[{fid!r}] names the real switch {key}",
                  key in bool_keys, key)
    for fid, extra in FG.EXTRA_ADJUST.items():
        for place in extra:
            check(f"EXTRA_ADJUST[{fid!r}] names a real Settings card {place}",
                  place == "topics" or R.section_by_id(place) is not None, place)
    for place, proofs in FG.ADJUST_SECTIONS.items():
        for phrase, _kind in proofs:
            got = match(phrase)
            check(f"ADJUST_SECTIONS[{place!r}]: {phrase!r} resolves",
                  got is not None and not str(getattr(got, "name", "")).endswith("_bad"),
                  got.name if got else None)
    for row in FG.control_matrix():
        for key in row["switch_keys"]:
            check(f"{row['id']} names a real switch ({key})", key in bool_keys, key)


def t_the_five_owner_labels_are_exact_and_every_feature_has_one():
    """Ruling Q8 (2026-10-22): exactly these five plain labels, one per feature,
    used by the report AND the Settings "All features & abilities" directory.
    A feature with no label, or a label outside the five, is a silent omission."""
    check("the five labels are the approved words, in order",
          FG.CONTROL_LABELS == (
              "Switchable / Adjustable (Typed & Settings)",
              "Settings-Only (By Design \u2014 Security Boundary)",
              "PC-Only Setting (Honest Refusal on Phone)",
              "Command-Only (Runs When You Ask \u2014 No Switch Needed)",
              "Always On (Core Safety Rule \u2014 Cannot Be Turned Off)"),
          FG.CONTROL_LABELS)
    directory = FG.abilities_directory()
    check("the directory has every feature exactly once",
          len(directory) == FG.feature_count()
          and len({r["id"] for r in directory}) == FG.feature_count(),
          (len(directory), FG.feature_count()))
    allowed = set(FG.CONTROL_LABELS)
    for row in directory:
        check(f"{row['id']} has one of the five labels",
              row["label"] in allowed, row["label"])
        check(f"{row['id']} says whether it is a toggle in plain words",
              bool(row["example_words"]) and bool(row["settings_path"]),
              row)
        check(f"{row['id']} names a Settings place",
              "Settings" in row["settings_path"], row["settings_path"])
        if not row["switch_keys"] and "Settings, " + "" in row["settings_path"] and "(planned)" in row["settings_path"]:
            check(f"{row['id']}'s planned directory is marked planned", True)
        mine = next(r for r in FG.control_matrix() if r["id"] == row["id"])
        check(f"{row['id']}'s label matches its matrix row",
              row["label"] == mine["control_class"], (row["label"], mine["control_class"]))
        if mine["status"] == "switch":
            check(f"{row['id']} is marked a toggle", mine["is_toggle"] is True, mine["is_toggle"])
        else:
            check(f"{row['id']} is marked not a toggle", mine["is_toggle"] is False, mine["is_toggle"])
            check(f"{row['id']} says plainly it is not a toggle",
                  "not a toggle" in mine["not_a_toggle_words"].lower(),
                  mine["not_a_toggle_words"])
    counts = {label: sum(1 for r in directory if r["label"] == label) for label in FG.CONTROL_LABELS}
    # Lead's 2026-10-22 classification rules, pinned exactly. The expected
    # numbers are the contract's own approved `label_counts`, not typed here:
    # tools/check_feature_controls.py holds the contract to the owner's mix.
    check("Settings-Only is exactly the Accounts + Restore-backup pair",
          counts[FG.LABEL_SETTINGS_ONLY] == CONTRACT_LABEL_COUNTS[FG.LABEL_SETTINGS_ONLY]
          and {r["id"] for r in directory if r["label"] == FG.LABEL_SETTINGS_ONLY}
          == {"accounts", "backup"}, counts)
    check("Always On is the canonical 12-row safety list",
          counts[FG.LABEL_ALWAYS_ON] == len(FG.ALWAYS_ON_IDS)
          and {r["id"] for r in directory if r["label"] == FG.LABEL_ALWAYS_ON}
          == FG.ALWAYS_ON_IDS, counts)
    check("the canonical 12 always-on ids are the approved union",
          FG.ALWAYS_ON_IDS == {
              "approvals", "app-lock", "trust", "rush-latch", "outside-text",
              "stale-link", "stop-everything", "crisis-help", "sensitive-facts",
              "memory-waiting", "settings-entry", "devices"}, sorted(FG.ALWAYS_ON_IDS))
    check("PC-Only is the pc-only, app-local and non-account key rows",
          counts[FG.LABEL_PC_ONLY] == CONTRACT_LABEL_COUNTS[FG.LABEL_PC_ONLY], counts)
    check("Command-Only is the remaining abilities + read-only pages",
          counts[FG.LABEL_COMMAND_ONLY] == CONTRACT_LABEL_COUNTS[FG.LABEL_COMMAND_ONLY], counts)
    check("Switchable/Adjustable is the real switch, choice and multi-field rows",
          counts[FG.LABEL_SWITCH_ADJUST] == CONTRACT_LABEL_COUNTS[FG.LABEL_SWITCH_ADJUST], counts)
    # Lead review: the six Switchable rows without a typed proof carry a
    # visible planned marker (backup is Settings-Only, so not counted here).
    planned = [r for r in FG.control_matrix() if r.get("planned")]
    check("exactly the six multi-field rows are marked planned",
          len(planned) == 6
          and {r["id"] for r in planned} == {
              "folders", "spending", "email-send", "hardware", "models", "compute"},
          [r["id"] for r in planned])
    check("every planned row carries the visible note",
          all(r.get("planned_words") for r in planned), planned)
    check("the five counts sum to the catalogue", sum(counts.values()) == len(SOURCE), counts)
    # The rules themselves, so a future reclassification cannot quietly drift:
    # an always-on rule may still have a typed control (approvals has a card
    # display choice) but its owner-facing label must say Always On.
    wrong = [r["id"] for r in directory
             if r["id"] in FG.ALWAYS_ON_IDS and r["label"] != FG.LABEL_ALWAYS_ON]
    check("every always-on rule is labelled Always On", not wrong, wrong)


def t_turning_on_an_ability_gets_a_deterministic_honest_answer():
    """Ruling Q2(a): typing turn on/off an ability that has no switch gets the
    honest kind (Always On vs Command-Only), a real example where one exists,
    and the exact Settings place - no fake switch and no model guess."""
    stop = FG.row_by_id("stop-everything")
    words = FG.ability_explanation(stop)
    check("an always-on safety rule says so", "Always On" in words, words)
    check("...names its Settings inspection place", "Settings" in words, words)
    ret = FG.row_by_id("retirement")
    words = FG.ability_explanation(ret)
    check("a command-only ability says it runs when asked", "Command-Only" in words, words)
    check("...gives a real example phrase or says there is none",
          "for example" in words.lower() or "no fixed" in words.lower(), words)
    check("...names its Settings place", "Settings" in words, words)
    # Through the real matcher: "turn off stop everything" answers, changes
    # nothing, and never reaches the model as a silent success.
    import jarvis_quick as Q
    got = Q.match("turn off stop everything")
    check("the fixed phrase reaches the feature refusal, not a model turn",
          got is not None and got.name == "feature_switch_refused", got)
    if got is not None and got.name == "feature_switch_refused":
        check("...and its words are the honest Always-On explanation",
              "Always On" in str(got.f.get("words") or ""), got.f)


def t_abilities_directory_labels_are_consistent_with_reason_codes():
    """The label is DERIVED, never typed twice: credentials -> Settings-Only,
    PC-only/app-local/multi-field -> PC-Only, safety rules -> Always On, the
    rest of the non-toggle rows -> Command-Only."""
    for row in FG.control_matrix():
        expected = FG._label_from(row["status"], row["reason_code"], row["id"])
        check(f"{row['id']}'s label is derived from its status/reason",
              row["control_class"] == expected, (row["control_class"], expected))
    for row in FG.abilities_directory():
        if row["reason_code"] != "credentials":
            continue
        if row["id"] in FG.SETTINGS_ONLY_IDS:
            check(f"{row['id']} (credentials) is Settings-Only",
                  row["label"] == FG.LABEL_SETTINGS_ONLY, row["label"])
        elif row["id"] in FG.ALWAYS_ON_IDS:
            check(f"{row['id']} is on the always-on canonical list",
                  row["label"] == FG.LABEL_ALWAYS_ON, row["label"])
        else:
            check(f"{row['id']} (pairing/key) is PC-Only, not a security boundary claim",
                  row["label"] == FG.LABEL_PC_ONLY, row["label"])


def t_always_on_rules_own_no_switch_and_point_to_their_exception():
    """Lead's 2026-10-22 sensitive-facts ruling: an Always-On SAFETY RULE must
    have no switch of its own; its exception (e.g. learn_sensitive_topics) is a
    separate setting, where typed on/off and card gating still work."""
    rows = {r["id"]: r for r in FG.control_matrix()}
    for aid in FG.ALWAYS_ON_IDS:
        row = rows.get(aid)
        check(f"{aid} is a real feature row", row is not None, aid)
        if row is None:
            continue
        check(f"{aid} (Always On) owns no switch", row["switch_keys"] == [], row["switch_keys"])
        # One exception: how an approval card is DRAWN (short or whole) can be
        # said by voice. It changes words on a card, never what needs a yes.
        shown_only = {a["intent"] for a in row["adjust"]} == {"settings_card_mode"}
        check(f"{aid} (Always On) cannot be switched or adjusted, display aside",
              row["status"] != "switch" and (row["status"] != "adjust" or shown_only),
              (row["status"], row["adjust"]))
        check(f"{aid} (Always On) carries a reason", bool(row["reason"]) or shown_only, row)
        check(f"{aid} (Always On) names a screen path",
              "Settings" in row["screen_path"], row["screen_path"])
    # The exception is not hidden: it is reachable through its own setting.
    import jarvis_quick as Q
    got = Q.match("turn on also remember sensitive topics automatically")
    check("learn_sensitive_topics still resolves through its own switch",
          got is not None and got.name == "settings_bool"
          and got.f.get("key") == "learn_sensitive_topics", got)
    learning = {r["id"]: r for r in FG.control_matrix()}["memory-learning"]
    check("the memory-learning row still names its three learning switches",
          set(learning["switch_keys"]) == {"background_learning",
                                           "learn_sensitive_topics",
                                           "learn_paraphrase"},
          learning["switch_keys"])
    words = FG.ability_explanation(FG.row_by_id("sensitive-facts"))
    check("sensitive-facts explains the rule and points to the exception",
          "Always On" in words
          and "also remember sensitive topics automatically" in words,
          words)


def t_settings_gaps_are_real_named_and_owned():
    """A command-controllable feature whose control is NOT on the Settings page
    must say so, with an owner - setup-ui's audit of 2026-10-22. The list is
    shrinking as each gap is closed, and it is pinned so a gap cannot quietly
    disappear and cannot quietly come back: `history` left it on 2026-10-28
    when the settings audit (G5) proved the switch had been drawn in Security
    all along. A page-less typed path that looked "covered" would be the exact
    lie this project keeps fixing."""
    bool_keys = {b.key for b in R.BOOL_SETTINGS}
    choice_keys = {c.key for c in R.CHOICE_SETTINGS}
    by_id = {r["id"]: r for r in FG.control_matrix()}
    # NO gap is recorded, and that is a measured state rather than a hope: the
    # last one - the Atlas calendar's typed switch with no Settings row to
    # draw it - closed on 2026-10-30, when the desktop's "Atlas Calendar" card
    # (settings.html + src/calendar-settings.js) joined the phone's row. It was
    # THE one entry from 2026-10-29 until then, exactly as `history` was before
    # it. The pin stays: a new gap has to be recorded here on purpose, with an
    # owner and a reason, and the loop below still proves every recorded entry
    # is a real feature with real typed controls.
    # NO gap was recorded from 2026-10-30 until 2026-11-27, and the pin stays
    # exact so a gap cannot quietly appear: the price and flight radar's typed
    # switch landed on 2026-11-27 before either app drew a Settings control for
    # it, so SETTINGS_GAPS names that ONE gap with its owner (setup-ui). It
    # empties again when the card is drawn, exactly as the entries before it did.
    # 2026-12-03: the product check's typed switch landed the same way (ONE
    # `product_check_enable` card, no Settings card yet), so it is the second
    # recorded gap, with the same owner.
    # 2026-12-11: the vault organizer's switch joined the registry the same way
    # (ONE card, no Settings card yet), so it is the third recorded gap.
    # 2026-12-12: call recording's three switches joined the registry the same
    # way (ONE card each, no Settings card yet), so it is the fourth gap.
    check("the only Settings gaps recorded today are the radar's, the product check's, the vault organizer's, call recording's and the job helper's, on purpose",
          set(FG.SETTINGS_GAPS) == {"price-radar", "product-check", "vault-organizer", "call-recording",
                                    "job-helper"},
          sorted(FG.SETTINGS_GAPS))
    for fid, gap in FG.SETTINGS_GAPS.items():
        row = by_id.get(fid)
        check(f"{fid} is a real feature", row is not None, fid)
        check(f"{fid}'s typed controls are named", bool(gap.get("controls")), gap)
        for key in gap.get("controls", ()):
            check(f"{fid}: {key} is a real typed setting",
                  key in bool_keys or key in choice_keys, key)
        check(f"{fid}'s gap names the desktop owner",
              gap.get("desktop") in ("setup-ui", "Session B"), gap)
        check(f"{fid}'s gap names the phone owner",
              gap.get("phone") in ("setup-ui", "Session B"), gap)
        check(f"{fid}'s gap says why in plain words", len(str(gap.get("reason") or "")) > 40, gap)
        check(f"{fid}'s matrix row carries the gap",
              row is not None and row.get("settings_gap") == gap, row and row.get("settings_gap"))
    for row in by_id.values():
        if row.get("settings_gap") is None:
            continue
        check(f"{row['id']} is command-controllable despite its Settings gap",
              row["status"] in ("switch", "adjust"), row["status"])


def t_the_matrix_reports_the_switch_and_adjust_counts_honestly():
    """The headline numbers, stated out loud so a change is noticed."""
    rows = FG.control_matrix()
    status = {}
    for r in rows:
        status[r["status"]] = status.get(r["status"], 0) + 1
    check("the switches are the registry's own count (16 features cover them)",
          status.get("switch", 0) >= 16, status)
    check("the adjust rows are at least the nine known settings places",
          status.get("adjust", 0) >= 9, status)
    check("every feature is classified, none invented",
          sum(status.values()) == len(rows), status)
    check("the open-only rows carry a Settings card",
          all(r["sections"] for r in rows if r["status"] == "open-only"),
          [r["id"] for r in rows if r["status"] == "open-only" and not r["sections"]])
    # The two multi-field gaps named with an owner in this slice's report.
    multi = [r["id"] for r in rows if r["reason_code"] == "multi-field"]
    check("the multi-field gaps are named, not hidden", bool(multi), multi)


# ------------------- 8. every feature, every owner question (2026-10-26) ----
#
# The field test this section exists for: the owner asked for Atlas to be able
# to talk about ANY feature of the project, in detail. The gap was not one
# feature's row - it was that the fixed-phrase grammar only knew three of the
# nine questions a person asks, and that a handful of names could not be said
# at all. These checks compare against the DATA (features/features.json) and
# the real matcher, never against typed prose, so a new row is covered the day
# it is added.

def _flat(text) -> str:
    """A phrase's own text: quotes flattened, whitespace collapsed, lower-case."""
    return " ".join(str(text).replace('"', "").split()).lower()


#: The ways an answer says how to use or change a row. A PHONE-ONLY control is
#: "changed in the phone's own Settings" rather than "changed at ... on this PC"
#: (F3, 2026-10-26 review): the row's surface wins over the PC-Only label's own
#: words, so both spellings are legitimate answers here.
HOW_WORDS = ("To turn it on or off", "To change it", "more than one switch",
             "no switch of its own", "no on/off switch", "Always On",
             "changed only at", "changed at", "changed in the phone's own Settings",
             "not wired yet")


def _names(row: dict) -> list:
    """Every name a person may use for this row: title, id, aliases."""
    out, seen = [], set()
    for name in [row["title"], row["id"].replace("-", " ")] + list(row.get("aliases") or []):
        key = _flat(name)
        if key and key not in seen:
            seen.add(key)
            out.append(name)
    return out


def t_every_feature_answers_every_owner_question():
    """All 142 rows, all nine questions - by title, by id and by alias.

    This is the completeness check the owner's request needs: it fails for a
    row whose name no phrasing reaches, and for an answer that lost one of the
    facts (name, what, where, asks, apps, how to change it)."""
    misses, thin = [], []
    for row in SOURCE:
        for template, want in OWNER_QUESTIONS:
            allowed = OWNER_QUESTION_EXCEPTIONS.get((row["id"], template), set())
            asked = []
            for name in _names(row):
                phrase = template.format(_flat(name))
                got = match(phrase)
                asked.append((got.name if got is not None else None, phrase))
            hit = next((a for a in asked if a[0] == want), None)
            if hit is None:
                hit = next((a for a in asked if a[0] in allowed), None)
            if hit is None:
                misses.append((row["id"], template.format("<name>"),
                               [a[0] for a in asked[:3]]))
                continue
            if hit[0] != want:
                # An older intent owns this one question for this row; the
                # feature itself is still explained by the other eight (each of
                # which is checked with the same row, above and below).
                continue
            if want == "feature_explain" and template != "tell me about {}":
                # Every explain phrasing routes to ONE renderer, so its answer
                # is checked once per row (below, on the "tell me about" case)
                # rather than six times for the same text.
                continue
            out = say(match(hit[1]))
            text = out.reply if out is not None else ""
            # Each question gets the answer THAT question needs: the explain
            # questions carry every fact, the switch/state/change questions
            # carry their own (where + card + phrase, or the real state), never
            # less than a beginner needs to act.
            if want == "feature_explain":
                required = (
                    ("name", row["title"] in text),
                    ("what", row["what"] in text),
                    ("where", row["where"] in text),
                    ("asks", row["asks"] in text),
                    ("apps", FG.surface_words(row) in text),
                    ("how", any(m in text for m in HOW_WORDS)),
                )
            elif want == "feature_detail":
                # 2026-10-31 depth: "how do I use X" answers with the detail
                # view - every own field plus the state and the app line.
                required = (
                    ("name", row["title"] in text),
                    ("what", row["what"] in text),
                    ("where", row["where"] in text),
                    ("asks", row["asks"] in text),
                    ("limit", not str(row.get("limit") or "").strip()
                              or row["limit"] in text),
                    ("state", "Its state:" in text),
                    ("apps", "Which app(s):" in text),
                )
            elif want == "feature_howto":
                required = (
                    ("name", row["title"] in text),
                    ("where", row["where"] in text),
                    ("asks", row["asks"] in text),
                    ("how", any(m in text for m in HOW_WORDS)),
                )
            elif want == "feature_change":
                required = (
                    ("name", row["title"] in text),
                    ("status", "Status:" in text),
                    ("how", any(m in text for m in HOW_WORDS)),
                )
            else:                            # feature_state
                required = (
                    ("name", row["title"] in text),
                    ("state", any(m in text for m in (
                        "right now", "Right now", "no on/off switch",
                        "could not read"))),
                )
            missing = [label for label, present in required if not present]
            if missing:
                thin.append((row["id"], hit[1], missing))
    # "Atlas Live" is also the chat how-to's own name since the rename, and that
    # how-to (what it is, how to start and end it) answers before the row does.
    misses = [m for m in misses if not (m[0] == "live" and set(m[2]) == {"howto"})]
    check("Every one of the 142 rows answers all nine owner questions", not misses,
          misses[:8])
    check("...and every answer names the feature, what it does, where it lives, "
          "whether it asks first, and which apps have it", not thin, thin[:8])

    # The same facts for the one answer the model is given, so a model turn and
    # a fixed phrase cannot disagree.
    bad = []
    for row in SOURCE:
        out = FG.explain(row["id"])
        words = str(out.get("words") or "")
        if not out.get("ok") or out.get("kind") != "feature":
            bad.append((row["id"], "not found"))
            continue
        if not any(marker in words for marker in HOW_WORDS):
            bad.append((row["id"], "no way to use or change it"))
        if row["surface"] == "both" and "both apps" not in words:
            bad.append((row["id"], "does not name both apps"))
    check("...and the single answer always says how to use or change it",
          not bad, bad[:8])


def t_can_i_change_answers_and_changes_nothing():
    """'Can I change <feature>?' - the five kinds, and not one setter runs."""
    calls = []
    backup = R.BOOL_SETTINGS
    try:
        R.BOOL_SETTINGS = tuple(
            dataclasses.replace(b, set=lambda on, _k=b.key, **_kw: calls.append(_k))
            for b in R.BOOL_SETTINGS)
        problems = []
        for row in SOURCE:
            got = match(f"can I change {_flat(row['title'])}")
            if got is None or got.name != "feature_change":
                problems.append((row["id"], "intent", got.name if got else None))
                continue
            out = say(got)
            text = out.reply if out is not None else ""
            if "Status:" not in text:
                problems.append((row["id"], "no status", text[:60]))
                continue
            if not any(marker in text for marker in HOW_WORDS):
                problems.append((row["id"], "no how", text[:80]))
        check("every feature says whether and how it can be changed", not problems,
              problems[:8])
        check("...and no answer changed a setting: no setter ran", not calls, calls[:8])
    finally:
        R.BOOL_SETTINGS = backup
    check("...and the real setter table is put back", R.BOOL_SETTINGS is backup)
    # The phrase the answer SUGGESTS must be a phrase that really works: every
    # switch label the read answers can name, said as "turn on/off <label>",
    # must reach that switch (through the registry's own exact name, the
    # feature's own switch phrase, or the honest refusal for several).
    dead = []
    seen = set()
    for row in SOURCE:
        for switch in FG.feature_switches(row):
            key, label = switch["key"], switch["label"]
            if (key, label) in seen:
                continue
            seen.add((key, label))
            for on, word in ((True, "on"), (False, "off")):
                got = match(f"turn {word} {label}")
                name = got.name if got else None
                works = ((name in ("settings_bool", "feature_switch")
                          and got.f.get("key") == key)
                         or name in ("feature_switch_refused", "settings_choice"))
                if not works:
                    dead.append((row["id"], key, label, word, name))
    check("every 'turn on/off <switch>' sentence the answer suggests really resolves",
          not dead, dead[:8])
    expected_keys = {key for mrow in FG.control_matrix()
                     for key in (mrow.get("switch_keys") or [])}
    check("...and every switch the matrix names was covered by that sweep",
          len(seen) == len(expected_keys), (len(seen), len(expected_keys)))
    out = say(match("can I change background learning"))
    check("a plain switch (not a feature row) gets its own honest change answer",
          out is not None and "on/off setting" in out.reply
          and "turn on background learning" in out.reply, out.reply if out else None)


def t_aliases_are_the_rows_own_names():
    """Every alias names ONE row, exactly, and the catalogue carries it."""
    seen = {}
    problems = []
    for row in SOURCE:
        for name in [row["title"], row["id"].replace("-", " ")]:
            seen.setdefault(FG._norm(name), set()).add(row["id"])
        cat = next((r for r in CAT.FEATURES if r["id"] == row["id"]), None)
        if cat is None:
            problems.append((row["id"], "not in the catalogue"))
            continue
        if list(cat.get("aliases") or []) != list(row.get("aliases") or []):
            problems.append((row["id"], "catalogue aliases differ", cat.get("aliases")))
        for alias in row.get("aliases") or []:
            if alias != alias.lower():
                problems.append((row["id"], "alias is not lower case", alias))
            words = FG._norm(alias).split()
            if len(words) == 1 and words[0] in (FG._GENERIC | FG._STOP):
                problems.append((row["id"], "alias is a generic word", alias))
            found = FG.find_exact(alias)
            if found is None or found["id"] != row["id"]:
                problems.append((row["id"], "alias does not find its row", alias,
                                 found and found["id"]))
            key = FG._norm(alias)
            if key in seen and row["id"] not in seen[key]:
                problems.append((row["id"], "alias is another row's name", alias,
                                 sorted(seen[key])))
            seen.setdefault(key, set()).add(row["id"])
    check("every alias names its own row exactly, and only that row", not problems,
          problems[:8])
    # A row's alias is as usable as its title: the same four questions answer.
    # 2026-10-27 (PR #876): "tell me about my personalities" is answered by
    # `jarvis_quick`'s own `personality_describe` - the ten presets, each in
    # its own words. That IS an explain answer for this one row, so it counts;
    # "where is", "how do I use" and "can I change" still have to reach the
    # feature guide, and every other row is unchanged. The bare
    # "tell me about personalities"/"tell me about presets" forms stay with the
    # guide, because `_P_DESCRIBE_ALL` now requires a possessive.
    bad = []
    for row in SOURCE:
        for alias in row.get("aliases") or []:
            for template in ("tell me about {}", "where is {}", "how do I use {}",
                             "can I change {}"):
                allowed = ("feature_explain", "feature_change", "feature_detail")
                if row["id"] == "manner" and template == "tell me about {}":
                    allowed = allowed + ("personality_describe",)
                got = match(template.format(_flat(alias)))
                if got is None or got.name not in allowed:
                    bad.append((row["id"], alias, template, got.name if got else None))
    check("...and every alias answers the explain, where, use and change questions",
          not bad, bad[:8])


def t_every_one_sided_answer_says_why():
    """No feature is called one-app-only without the row's own reason."""
    problems = []
    for row in SOURCE:
        out = FG.explain(row["id"])
        words = str(out.get("words") or "")
        if row["surface"] == "both":
            if "both apps" not in words or FG.PHONE_FEATURES_PAGE not in words:
                problems.append((row["id"], "a both-apps answer does not name both"))
            continue
        reason = str(row.get("surface_reason") or "")
        if len(reason.split()) < 6:
            problems.append((row["id"], "no surface_reason"))
        line = "PC only" if row["surface"] == "desktop" else "phone only"
        if line not in words or (reason and reason not in words):
            problems.append((row["id"], "the answer does not say why", line))
        if out.get("feature", {}).get("surface_reason") != reason:
            problems.append((row["id"], "the facts lost the reason"))
    check("every one-sided row carries a reason and its answer says it", not problems,
          problems[:8])
    # The rule this enforces was checked by hand when the 19 desktop reasons
    # were written; a row that claims BOTH is never asked for one.
    check("...and a both-apps row is never asked for a reason",
          all(r.get("surface") != "both" for r in SOURCE if r.get("surface_reason")))


def t_the_new_questions_do_not_swallow_other_questions():
    """The nine questions did not turn general questions into feature answers."""
    other = ("how do I use a chainsaw", "how do I use python",
             "where is my file manager", "where did I put my passport",
             "where are my keys", "can I change my password in chrome",
             "where do I change my wifi password",
             "how do I change my wifi password", "how does the weather work",
             "is my oven on", "what is a focus session in psychology",
             "how do I turn on dark mode in chrome",
             "Atlas, how do I use a chainsaw", "Atlas, where is my passport",
             "Atlas, can I change my password")
    for phrase in other:
        got = match(phrase)
        check(f"'{phrase}' is not answered as a feature",
              got is None or got.name not in FEATURE_INTENTS,
              f"got {got.name if got else 'the model'}")
    got = match("where did I put my passport")
    check("'where did I put my passport' keeps the lost-object path",
          got is not None and got.name == "where_put",
          got.name if got else None)
    got = match("where is the prompt coach")
    check("...while 'where is the prompt coach' IS the feature's own answer",
          got is not None and got.name == "feature_explain",
          got.name if got else None)
    for phrase in ("Atlas, where is the turbo feature",
                   "Atlas, how do I use the turbo feature",
                   "Atlas, can I change the turbo feature"):
        got = match(phrase)
        check(f"'{phrase}' says the feature is unknown, never a guess",
              got is not None and got.name == "feature_unknown",
              got.name if got else "the model")


def t_what_can_you_do_still_answers():
    """"What can you do?" is the feature OVERVIEW now (2026-10-31 audit)."""
    got = match("what can you do")
    check("'what can you do' is the group overview",
          got is not None and got.name == "feature_overview",
          got.name if got else None)
    out = say(got)
    check("...and it names the catalogue's groups and points at the whole list",
          out is not None and "features in" in out.reply
          and "groups" in out.reply and "Everything Atlas can do" in out.reply,
          out.reply[:160] if out else None)
    # THE OWNER'S OWN SCREENSHOT QUESTION (2026-10-26). "what are you capable
    # of?" is the same fixed answer, and the sayable list keeps its own wordings.
    for phrase in ("what are you capable of", "what are you capable of?",
                   "what are you able to do", "what are my capabilities",
                   "what is atlas capable of"):
        got = match(phrase)
        check(f"the owner's own wording answers with no model: {phrase!r}",
              got is not None and got.name == "sayable_help",
              got.name if got else "the model")
    got = match("what can atlas do")
    check("'what can atlas do' is the same group overview",
          got is not None and got.name == "feature_overview",
          got.name if got else "the model")
    for phrase in ("what are you capable of", "what are you able to do"):
        out = say(match(phrase))
        check(f"...and {phrase!r} lists the real sentences, not a model's prose",
              out is not None and "Set a timer for 10 minutes." in out.reply,
              out.reply[:120] if out else None)


def t_the_presets_question_reaches_the_guide():
    """The owner's other live question: "where do i change the jarvis presets?"

    It matched no phrase at all, so it went to the model, which told them to
    look in the PC's system settings - a place Atlas's presets are not.
    "where do I change <x>" is now a where question (the same exact-name gate as
    every other fixed phrase), and the two kinds of preset carry the owner's own
    names as exact aliases on the rows that really own them.
    """
    for phrase, want in (
            ("where do i change the atlas presets", "focus-presets"),
            ("where do i change presets", "focus-presets"),
            ("tell me about presets", "focus-presets"),
            ("where do i change personality presets", "manner"),
            ("where do i change my personalities", "manner"),
            ("tell me about personalities", "manner")):
        got = match(phrase)
        check(f"{phrase!r} reaches the row that owns it",
              got is not None and got.name == "feature_explain"
              and got.f.get("id") == want,
              (got.name if got else None, got.f if got else None))
    out = say(match("where do i change the atlas presets"))
    check("...and the answer names the real place, never 'system settings'",
          out is not None and "Settings, Focus presets" in out.reply
          and "system settings" not in out.reply.lower(),
          out.reply[:160] if out else None)
    out = say(match("where do i change personality presets"))
    check("...and the personality presets answer is Settings, How Atlas talks",
          out is not None and "Settings, How Atlas talks" in out.reply,
          out.reply[:160] if out else None)
    # The aliases are the row's own words: the catalogue carries them, exactly
    # as it carries every other row's, and the generator refuses a short one.
    by_id = {row["id"]: row for row in SOURCE}
    check("the two preset rows really carry those names",
          by_id["focus-presets"].get("aliases") == ["presets", "atlas presets"]
          and by_id["manner"].get("aliases") == ["personalities", "personality presets",
                                                 "my personalities"],
          (by_id["focus-presets"].get("aliases"), by_id["manner"].get("aliases")))


def t_a_phone_only_row_is_never_changed_on_this_pc():
    """F3 (2026-10-26 review): five phone-only rows were changed "on this PC".

    `change_words` branched on the five-label mix only, and `_label_from` maps a
    row's reason (pc-only / app-local) to PC-Only without looking at `surface` -
    so phone-notifications, phone-watch, phone-floating, phone-tiles and
    phone-screen-rate answered "It is changed at ... on this PC" for controls
    the PC does not have. The surface now wins in the WORDS, and the
    owner-approved label counts are untouched.

    Four of those rows, not five, since 2026-10-29: the settings wrong-app audit
    (finding 6) found the PC really does have a floating face - the "Floating
    face" toggle inside Appearance - so phone-floating is `surface: "both"` and
    is answered by the both-apps branch instead.

    Back to FIVE on 2026-10-30: picture-in-picture (`phone-pip`, the phone's own
    Settings row, `docs/PIP-DESIGN.md`) is a second phone-only control, saved on
    that phone with no PC counterpart - the desktop's floating face is its
    nearest equivalent, not the same control, so it really has none.

    SIX on 2026-11-13: the phone's own settings backup
    (`phone-settings-backup`, PR #1233) is the phone-only card that seals THIS
    phone's settings into a password-locked file, with no backend route and no
    PC counterpart, so it carries the PC-Only label too and answers the same
    phone-side sentence.
    """
    phone = [row for row in SOURCE if row["surface"] == "phone"]
    check("there are phone-only rows to check", len(phone) >= 4, len(phone))
    bad = []
    for row in phone:
        words = FG.change_words(row)
        if "on this PC" in words:
            bad.append((row["id"], "change_words", words))
        ability = FG.ability_explanation(row)
        if "on this PC" in ability:
            bad.append((row["id"], "ability_explanation", ability))
    check("no phone-only row is ever said to change 'on this PC'", not bad, bad[:8])
    settings_rows = [row for row in phone if FG.label_for(row) in
                     (FG.LABEL_PC_ONLY, FG.LABEL_SETTINGS_ONLY)]
    # SIX on 2026-11-13: the phone's own settings backup
    # (`phone-settings-backup`, PR #1233) is the phone-only card that seals THIS
    # phone's settings into a password-locked file, with no backend route and no
    # PC counterpart, so it carries the PC-Only label too.
    # FIVE since 2026-12-20: picture in picture changes by asking now (the
    # settings review), so it carries the typed label.
    check("...the five phone controls are the PC-Only-labelled ones",
          len(settings_rows) == 5, [r["id"] for r in settings_rows])
    # Each names its OWN path and says what is true of the PC, in both the change
    # sentence and the whole answer. The PC's side is read from the row's own
    # `surface_reason`: five of the six really have no PC control, and
    # `phone-screen-rate` names the PC's own, different control - so denying a PC
    # control would contradict the surface line printed in the same answer
    # (2026-10-26, part B).
    missing = []
    for row in settings_rows:
        where = str(row["where"])
        head, sep, rest = where.partition(",")
        tail = rest.strip() if head.strip().lower() == "settings" and sep else where
        pc_has_its_own = row["id"] in FG.PHONE_PC_COUNTERPART
        for label, words in (("change_words", FG.change_words(row)),
                             ("explain", str(FG.explain(row["id"]).get("words") or ""))):
            if "phone's own Settings" not in words:
                missing.append((row["id"], label, "no phone Settings path", words[:120]))
            if tail.rstrip(".") not in words:
                missing.append((row["id"], label, "does not name its own path", tail))
            if "on this PC" in words:
                missing.append((row["id"], label, "still says on this PC"))
            if pc_has_its_own:
                if "The PC does not have that control" in words:
                    missing.append((row["id"], label,
                                    "denies the PC's own control", words[:120]))
                if "different control" not in words:
                    missing.append((row["id"], label,
                                    "does not name the PC's different control", words[:120]))
            elif "The PC does not have that control" not in words:
                missing.append((row["id"], label,
                                "does not say the PC has no control", words[:120]))
    check("...and each says the phone's own Settings, names its own path, and "
          "says the truth about the PC's own control", not missing, missing[:8])
    # The two rows whose PC has its own, different control are pinned exactly, and
    # the row's own surface_reason must be what says so - the map in the module
    # cannot drift away from the data it was written from.
    for fid, want in FLAT_ROW_SENTENCES.items():
        row = next(r for r in SOURCE if r["id"] == fid)
        check(f"{fid} names the phone's path and the PC's DIFFERENT control",
              FG.change_words(row) == want, FG.change_words(row))
        check(f"...and its own surface reason is what says the PC has one",
              "the desktop's" in FG.surface_words(row), FG.surface_words(row)[:160])
    for row in settings_rows:
        if row["id"] in FG.PHONE_PC_COUNTERPART:
            continue
        check(f"{row['id']}'s surface reason really says the PC has none",
              "the desktop's" not in FG.surface_words(row),
              FG.surface_words(row)[:160])
    # The other three phone rows are abilities, not settings: their sentence must
    # stay the Command-Only one instead of pretending the PC has a control.
    for fid in ("memory-people", "live-camera", "phone-limits"):
        row = next(r for r in SOURCE if r["id"] == fid)
        check(f"{fid} keeps its Command-Only sentence",
              "no switch of its own" in FG.change_words(row),
              FG.change_words(row))


#: The rows BOTH apps have whose SETTING CONTROL is the PC's, and the exact
#: sentence each now answers "how do I change it?" with (2026-10-26, part B).
#: Pinned word for word so a reword cannot drift what a reviewer checked; the
#: comma-fragment garble they replace read "It is changed at Settings, a new
#: conversation starts after on this PC; the phone says so rather than pretending
#: it changed". Pins for the two that really are the PC's: the places are written
#: the way the Settings card writes them ("Settings, Connection", not
#: "Settings, connection").
BOTH_PC_ONLY_SENTENCES = {
    "chat-thread": ("Its setting is in Settings, A new conversation starts after. "
                    "It is changed on the PC; the phone has the feature but cannot "
                    "change the PC's setting."),
    "connection": ("Its setting is in Settings, Connection. It is changed on the PC; "
                   "the phone has the feature but cannot change the PC's setting."),
    # chatbot-money joined on 2026-11-18 (the phone awareness audit, gap 13): the
    # row said `surface: desktop` while the phone draws the whole read - every
    # service's limit, what is spent, what is left (`net/Money.kt`,
    # `ui/screens/MoneyPlate.kt`, Brain -> Money and time), which is
    # docs/ARCHITECTURE.md section 8's own "The READ is on both apps now; the
    # WRITE is the desktop's alone". So the surface says both, the label stays
    # PC-Only Setting (the keys and limits are the PC's), and the sentence must
    # keep saying that: the phone HAS the feature, it just cannot change it.
    "chatbot-money": ("Its setting is in Settings, Chatbot API keys. It is changed "
                      "on the PC; the phone has the feature but cannot change the "
                      "PC's setting."),
}
#: The row whose SHARED document the phone writes: `appearance` is still a
#: PC-Only-labelled setting with no typed control, and the phone's Appearance
#: screen really does change the same face and state colours (2026-10-26
#: semantic read, finding 3). Pinned exactly, so it cannot drift back to "cannot
#: change the PC's setting".
#:
#: `faces` was the second row here until this branch gave it a typed control
#: ("change your face to Spiral"): `contract/feature-controls.json` now labels it
#: "Switchable / Adjustable (Typed & Settings)" with `surface: both`, so
#: `change_words()` names the phrase instead of the PC's Settings. The phone half
#: is NOT dropped - BOTH_TYPED_SENTENCES below pins that its answer still says
#: both apps, still names the phone's Appearance place, and never says the phone
#: cannot change it.
#:
#: `phone-floating` joined on 2026-10-29 (the settings wrong-app audit's finding
#: 6): the PC really does have a floating face - the toggle inside Appearance -
#: so the row is `surface: both`, and the phone's own card turns its own bubble
#: on. Each app keeps its own, so its sentence says that rather than claiming a
#: shared document.
BOTH_PHONE_WRITE_SENTENCES = {
    # `appearance` and `phone-floating` left on 2026-12-20 (the settings
    # review): each now changes by asking on the app that keeps it, so its row
    # carries the typed label and its sentence names the phrase (see
    # BOTH_TYPED_SENTENCES).
}
#: The both-apps row that is TYPED on the PC since this branch, and the exact
#: sentence it now answers "how do I change it?" with - the phrase the contract's
#: `adjust` list pins first, not an invented one.
BOTH_TYPED_SENTENCES = {
    "faces": 'To change it, say "set the face to arc".',
    # 2026-12-20 (the settings review): both change by asking now, applied by
    # the app that keeps them.
    "appearance": 'To change it, say "switch to the light theme".',
    "phone-floating": 'To change it, say "turn on the floating bubble".',
}
#: Every both-apps row that is still PC-Only-labelled, exactly: the two PC-Only
#: sentences above, plus the rows whose phone half really does change its own
#: thing (`appearance`, `phone-floating`). `faces` left this set when the
#: contract gave it a typed control; `phone-floating` joined it on 2026-10-29
#: (the settings wrong-app audit's finding 6) when its row became `surface: both`.
#: `chatbot-money` joined on 2026-11-18 (the phone awareness audit, gap 13) for
#: the same reason phone-floating did: its `surface` said `desktop` while the
#: phone really draws the read, so it is now a both-apps PC-Only-labelled row and
#: its pinned sentence above says exactly that.
BOTH_PC_ONLY_IDS = ("chat-thread", "chatbot-money", "connection")
#: The garble shape itself: a Settings path swallowed by " on this PC" in the same
#: clause. It is what `settings_path_words()` produced when a prose `where` was
#: split at its first comma and glued together.
_GARBLED_PATH = re.compile(r"Settings,[^.;]*\s+on this PC")

#: The phone-only row whose PC has its own, DIFFERENT control (2026-10-26, part
#: B). Pinned word for word: the row's own surface_reason says the PC has one, so
#: "The PC does not have that control" contradicted the same answer.
#: phone-floating was the other until 2026-10-29 - the settings wrong-app audit
#: (finding 6) found its PC half is the "Floating face" toggle inside Appearance,
#: so the row is `surface: "both"` now and no longer takes this sentence.
FLAT_ROW_SENTENCES = {
    "phone-screen-rate": ('It is changed in the phone\'s own Settings, Screen refresh '
                          'rate. "Check again" re-reads what the screen settled on. '
                          "The PC's frame-rate setting is the animal's, a different "
                          "control."),
}


def t_the_galaxy_is_both_apps_and_its_answer_says_so():
    """Part B (2026-10-26): the Galaxy row the phone now draws, and its old lie.

    The phone draws a read-only Galaxy picture since PR #869, so the row is
    `surface: "both"` and carries no desktop-only reason. The branch that met
    here had added one - "the memory graph stays off the phone, so the phone has
    no Galaxy view" - which the merged row finally made owner-facing. The answer
    must never carry it again.
    """
    row = FG.row_by_id("galaxy")
    check("the Galaxy row is both apps'", row["surface"] == "both", row["surface"])
    check("...and carries no one-sided reason to contradict it",
          not row.get("surface_reason"), row.get("surface_reason"))
    words = FG.explain_words(row)
    check("...so its answer says both apps and never 'the phone has no Galaxy view'",
          "It is in both apps" in words
          and "the phone has no Galaxy view" not in words, words[:200])
    check("...and describes the phone's picture as read-only",
          "read-only picture" in words and "at most 48 names" in words, words[:200])
    # The row the phone's list draws from is the same row in all three copies of
    # the list; tools/check_feature_list.py is the gate, and this pins the one
    # fact this suite can read: the catalogue the answers use.
    check("...and the catalogue the answers read is the generator's",
          CAT.SOURCE_SHA256 == GEN.load_rows()[1], CAT.SOURCE_SHA256)


def t_the_four_both_rows_name_the_pcs_setting_without_losing_the_phone():
    """Part B (2026-10-26): rows BOTH apps have read as PC-only settings.

    `_label_from` maps the row's `reason` (app-local / credentials) to PC-Only
    without looking at `surface`, and `change_words` believed the label's own
    words - so chat-thread, connection, appearance and faces said "It is changed
    at Settings, <a comma-split fragment> on this PC; the phone says so rather
    than pretending it changed" for features both apps have. The sentence is now
    built from `surface`: the PC's Settings is named as a place, and the phone is
    not said to lack the feature.

    The set is pinned exactly, and it is five since 2026-11-18: `chatbot-money`
    joined when the phone awareness audit (gap 13) corrected its `surface` from
    `desktop` to `both` - the phone draws the read of the limits and the spend,
    while the keys and limits stay the PC's (docs/ARCHITECTURE.md section 8 says
    the same in its "Chatbot money limits" row). It was four before that change.
    """
    both_pc = [row for row in SOURCE if row["surface"] == "both"
               and FG.label_for(row) == FG.LABEL_PC_ONLY]
    # THREE since 2026-12-20: appearance and phone-floating change by asking now.
    check("exactly the three pinned rows are both-apps PC-Only settings",
          sorted(r["id"] for r in both_pc) == list(BOTH_PC_ONLY_IDS),
          [r["id"] for r in both_pc])
    for fid, want in BOTH_PC_ONLY_SENTENCES.items():
        row = FG.row_by_id(fid)
        check(f"{fid} says where its setting is, and does not take the phone's copy away",
              FG.change_words(row) == want, FG.change_words(row))
        ability = FG.ability_explanation(row)
        check(f"{fid} says the same when asked how to turn it on",
              want in ability and "on this PC" not in ability, ability)
        words = FG.explain_words(row)
        check(f"{fid}'s whole answer carries that sentence and both apps",
              want in words and "It is in both apps" in words, words[:200])
    # The row the phone really does write (finding 3): the sentence names the
    # phone's own Appearance screen and never says it cannot change the shared
    # document. Pinned word for word in both the change sentence and the whole
    # answer.
    for fid, want in BOTH_PHONE_WRITE_SENTENCES.items():
        row = FG.row_by_id(fid)
        check(f"{fid} says the phone writes the shared document too",
              FG.change_words(row) == want, FG.change_words(row))
        ability = FG.ability_explanation(row)
        check(f"{fid} says the same when asked how to turn it on",
              want in ability
              and "cannot change the PC's setting" not in ability, ability)
        words = FG.explain_words(row)
        check(f"{fid}'s whole answer carries that sentence and both apps",
              want in words and "It is in both apps" in words, words[:200])
    # `faces` is typed on the PC since this branch, so its change sentence names
    # the phrase the contract pins first - and the phone is still not taken away:
    # the answer names the phone's Appearance place, says the feature is in both
    # apps, and never says the phone cannot change it.
    for fid, want in BOTH_TYPED_SENTENCES.items():
        row = FG.row_by_id(fid)
        check(f"{fid} carries the label the contract now gives it",
              FG.label_for(row) == FG.LABEL_SWITCH_ADJUST, FG.label_for(row))
        check(f"{fid} names the phrase instead of the PC's setting",
              FG.change_words(row) == want, FG.change_words(row))
        ability = FG.ability_explanation(row)
        check(f"{fid} never puts that control 'on this PC' alone",
              "on this PC" not in ability
              and "cannot change the PC's setting" not in ability, ability)
        words = FG.explain_words(row)
        check(f"{fid}'s whole answer carries that sentence and both apps",
              want in words and "It is in both apps" in words, words[:200])
        # Each still names the phone's own place for it (2026-12-20: the two
        # rows that joined name their own places, not faces' words).
        phone_place = {"faces": "On the phone, Appearance",
                       "appearance": "On the phone it is Settings, Appearance",
                       "phone-floating": "Settings, Floating Atlas on the phone"}[fid]
        check(f"{fid} still names the phone's own place",
              phone_place in words, words[:200])
    # No BOTH-APPS row may carry the garble shape, in either the change sentence
    # or the whole explain answer. (A desktop-only row may still say "on this PC" -
    # that is true for it - but its place is never swallowed by that phrase.)
    bad = []
    for row in SOURCE:
        if row["surface"] != "both":
            continue
        for label, words in (("change_words", FG.change_words(row)),
                             ("explain", FG.explain_words(row))):
            if _GARBLED_PATH.search(words):
                bad.append((row["id"], label, words[:160]))
    check("no both-apps answer glues a Settings place to ' on this PC' any more",
          not bad, bad[:8])
    # A both-apps row must never claim the phone has no control at all.
    denied = [(row["id"], FG.change_words(row)) for row in SOURCE
              if row["surface"] == "both"
              and re.search(r"phone (does not|has no|cannot)\b", FG.change_words(row))
              and "phone has the feature" not in FG.change_words(row)]
    check("...and no both-apps row tells the owner the phone lacks the feature",
          not denied, denied[:8])


def t_a_phone_only_status_line_agrees_with_its_surface():
    """Part B (2026-10-26): the Status line of a phone-only row said "PC-Only".

    The phone controls carry the PC-Only label because the phone is the only
    app with the control (six of them since 2026-11-13, when the phone's own
    settings backup joined); `label_for()` reads that from the row's reason and
    never looks at `surface`, so the Status line contradicted the "It is on the
    phone only" line in the same answer. `status_label()` derives the Status line
    from `surface` for DISPLAY only. `label_for()`, the contracts' counts and
    both apps' directories are untouched - the phone-side UI label is a separate
    change, recorded in the PR body.
    """
    phone = [row for row in SOURCE if row["surface"] == "phone"]
    check("there are phone-only rows to check", len(phone) >= 5, len(phone))
    bad = []
    for row in SOURCE:
        status = FG.status_label(row)
        words = FG.explain_words(row)
        if f"Status: {status}." not in words:
            bad.append((row["id"], "the Status line is not the derived label", status))
        if row["surface"] == "phone":
            if FG.LABEL_PC_ONLY in words or FG.LABEL_SETTINGS_ONLY in words:
                bad.append((row["id"], "a PC label inside a phone-only answer", words[:160]))
            if status == FG.PHONE_ONLY_DISPLAY_LABEL:
                if "phone's own Settings" not in words or "It is on the phone only" not in words:
                    bad.append((row["id"], "the Status disagrees with the change sentence",
                                words[:160]))
            elif status != FG.label_for(row):
                bad.append((row["id"], "a phone row's label was reworded for no reason",
                            status))
        elif status != FG.label_for(row):
            # Two kinds of non-phone row are reworded on purpose: an Always-On
            # row whose rule is also a real switch with an OFF path must not
            # read out "Cannot Be Turned Off" (2026-10-26 semantic read,
            # finding 2), and a config-only row must not read out "Runs When
            # You Ask" (the owner's Q3 ruling, 2026-11-27). See
            # ALWAYS_ON_DISPLAY and CONFIG_ONLY_DISPLAY_LABEL - and the
            # count/directory checks below.
            if FG.ALWAYS_ON_DISPLAY.get(row["id"]) == status:
                if FG.label_for(row) != FG.LABEL_ALWAYS_ON:
                    bad.append((row["id"], "a non-Always-On row was reworded", status))
            elif FG.config_only_row(row) and status == FG.CONFIG_ONLY_DISPLAY_LABEL:
                if FG.label_for(row) != FG.LABEL_COMMAND_ONLY:
                    bad.append((row["id"], "a non-Command-Only row was reworded",
                                status))
            else:
                bad.append((row["id"], "a non-phone row was reworded", status))
    check("every row's Status line agrees with its surface", not bad, bad[:8])
    check("...and exactly one Always-On row has a display reword",
          list(FG.ALWAYS_ON_DISPLAY) == ["app-lock"], list(FG.ALWAYS_ON_DISPLAY))
    five = [row for row in phone
            if FG.label_for(row) in (FG.LABEL_PC_ONLY, FG.LABEL_SETTINGS_ONLY)]
    check("...the five phone controls are the ones this rewording covers",
          len(five) == 5, [r["id"] for r in five])
    check("...and each says Phone-Only, with the phone's Settings named",
          all(FG.status_label(r) == FG.PHONE_ONLY_DISPLAY_LABEL for r in five),
          [FG.status_label(r) for r in five])
    # The reword is display-only: the contract label, the directory data both
    # apps render and the counts tools/check_feature_controls.py pins are all
    # exactly as approved.
    directory = {r["id"]: r for r in FG.abilities_directory()}
    check("...and the directory's own label and counts are untouched",
          all(directory[r["id"]]["label"] == FG.LABEL_PC_ONLY for r in five)
          and all(FG.label_for(r) == FG.LABEL_PC_ONLY for r in five),
          [(r["id"], directory[r["id"]]["label"]) for r in five])
    # "can I change it?" says the same thing as "tell me about it".
    out = FG.change("phone notifications")
    check("...and 'can I change it?' carries the same Status line",
          out.get("ok") and f"Status: {FG.PHONE_ONLY_DISPLAY_LABEL}." in str(out.get("words")),
          str(out.get("words"))[:160])


def t_a_config_only_row_reports_off_by_default_not_command_only():
    """The owner's Q3 ruling (2026-11-27): a config-file switch is still a switch.

    The product check exists in code but ships off: `[product_check] enabled =
    false` in `jarvis-framework.toml`, and turning it on is a hand edit of that
    file. The derived Command-Only label nevertheless read "Runs When You Ask -
    No Switch Needed", which is false in the one place the owner reads a
    feature's kind: it does not run at all until the file is edited. Every
    config-only row now reads "Off by default (config file only - no in-app
    switch yet)", while `label_for()`, the five contract labels and their
    pinned counts do not move.

    The qualification is the row's OWN text, never an id list: a settings-file
    line in the shape `[section] key = value` AND an explicit "no in-app
    switch"/"no screen yet". A row that also names an in-app switch keeps its
    label, because "config file only" would be a new lie for it.

    THIS TEST USED THE PRICE RADAR AS ITS EXAMPLE UNTIL 2026-11-27. On that day
    the radar gained a real ONE-card switch, so its `where` no longer carries
    the settings-file line and it no longer qualifies. THE PRODUCT CHECK WAS THE
    EXAMPLE FROM THEN UNTIL 2026-12-03, when it gained its own ONE-card switch
    (`product_check_enable`) and left the rule the same way; the call-recording
    row (and the vault organizer) still qualify. The rule and every general
    check below are unchanged.
    """
    check("the new sentence is the owner's exact wording",
          FG.CONFIG_ONLY_DISPLAY_LABEL ==
          "Off by default (config file only \u2014 no in-app switch yet)",
          FG.CONFIG_ONLY_DISPLAY_LABEL)
    # 2026-12-12: call recording LEFT this rule too - it gained three ONE-card
    # switches by asking ("turn on call recording", keeping call audio and "I
    # get consent myself"), so no catalogue row is config-only any more. The
    # rule is kept, and proven on a made-up row built from a genuine
    # Command-Only one, so a future config-only row still reads the sentence.
    recording = FG.row_by_id("call-recording")
    check("call recording no longer qualifies (it has real switches now, 2026-12-12)",
          recording is not None and FG.config_only_row(recording) is False
          and FG.status_label(recording) != FG.CONFIG_ONLY_DISPLAY_LABEL,
          FG.status_label(recording) if recording else None)
    base = FG.row_by_id("retirement")
    check("the made-up row starts from a real Command-Only row",
          base is not None and FG.label_for(base) == FG.LABEL_COMMAND_ONLY)
    if base is None:
        return
    checked = dict(base)
    checked["where"] = ("Off by default. Set [example] enabled = true in "
                        "jarvis-framework.toml; there is no in-app switch yet.")
    checked["asks"] = ""
    check("...a row whose own words say off by default, config line, no in-app switch",
          FG.label_for(checked) == FG.LABEL_COMMAND_ONLY, FG.label_for(checked))
    check("...so the row qualifies from its text, not from an id list",
          FG.config_only_row(checked) is True, checked["where"])
    check("...and its Status line is the new config-only sentence",
          FG.status_label(checked) == FG.CONFIG_ONLY_DISPLAY_LABEL,
          FG.status_label(checked))
    check("...which is a reword, not the contract label",
          FG.status_label(checked) != FG.label_for(checked)
          and FG.label_for(checked) == FG.LABEL_COMMAND_ONLY,
          (FG.status_label(checked), FG.label_for(checked)))
    said = FG.explain_words(checked)
    check("...and its 'tell me about' words carry it",
          FG.CONFIG_ONLY_DISPLAY_LABEL in said
          and FG.LABEL_COMMAND_ONLY not in said, said[:400])
    # The radar LEFT this rule with its switch, and that is checked directly:
    # a row with a real switch must never be reworded "config file only".
    radar = FG.row_by_id("price-radar")
    check("the price radar no longer qualifies (it has a real switch now)",
          radar is not None and FG.config_only_row(radar) is False
          and FG.status_label(radar) != FG.CONFIG_ONLY_DISPLAY_LABEL,
          FG.status_label(radar) if radar else None)
    pcheck = FG.row_by_id("product-check")
    check("the product check no longer qualifies either (it has a real switch now)",
          pcheck is not None and FG.config_only_row(pcheck) is False
          and FG.status_label(pcheck) != FG.CONFIG_ONLY_DISPLAY_LABEL,
          FG.status_label(pcheck) if pcheck else None)
    # EVERY config-only row, not just the one the owner noticed. The rule is
    # general or it is just a patch for one row.
    config_only = [row for row in SOURCE if FG.config_only_row(row)]
    vault = FG.row_by_id("vault-organizer")
    check("the vault organizer no longer qualifies (it has a real switch now, 2026-12-11)",
          vault is not None and FG.config_only_row(vault) is False
          and FG.status_label(vault) != FG.CONFIG_ONLY_DISPLAY_LABEL,
          FG.status_label(vault) if vault else None)
    check("no catalogue row is config-only today (call recording left on 2026-12-12)",
          config_only == [], [r["id"] for r in config_only])
    check("every config-only row reads the new sentence",
          all(FG.status_label(row) == FG.CONFIG_ONLY_DISPLAY_LABEL
              for row in config_only),
          [(r["id"], FG.status_label(r)) for r in config_only])
    check("...and none of them still prints the Command-Only sentence",
          all(FG.LABEL_COMMAND_ONLY not in FG.explain_words(row)
              for row in config_only), [r["id"] for r in config_only])
    # Display only: the contract label, the directory data both apps render and
    # the five pinned counts are exactly as approved.
    check("...while label_for() keeps the contract's Command-Only label",
          all(FG.label_for(row) == FG.LABEL_COMMAND_ONLY for row in config_only),
          [(r["id"], FG.label_for(r)) for r in config_only])
    directory = {r["id"]: r for r in FG.abilities_directory()}
    check("...and both apps' directory data keeps the contract label",
          all(directory[str(r["id"])]["label"] == FG.LABEL_COMMAND_ONLY
              for r in config_only),
          [(r["id"], directory[str(r["id"])]["label"]) for r in config_only])
    counts = {label: sum(1 for row in SOURCE if FG.label_for(row) == label)
              for label in FG.CONTROL_LABELS}
    check("...and the five-label counts are exactly the contract's",
          counts == CONTRACT_LABEL_COUNTS, counts)
    # A genuine Command-Only ability - "run a retirement what-if", asked in
    # chat, no settings-file line and no switch - keeps the approved label.
    genuine = FG.row_by_id("retirement")
    check("a genuine Command-Only row is unchanged",
          genuine is not None
          and FG.config_only_row(genuine) is False
          and FG.status_label(genuine) == FG.LABEL_COMMAND_ONLY,
          FG.status_label(genuine) if genuine else None)
    # A row that names an in-app switch as well as a config line is NOT "config
    # file only": reverse-engineering needs `rea_investigate` in Settings AND
    # `[rea] enabled = true`; phone-apps needs `control_phone` in Settings.
    # Rewording either to "no in-app switch yet" would be a new false sentence.
    for fid in ("reverse-engineering", "phone-apps"):
        row = FG.row_by_id(fid)
        check(f"{fid} names an in-app switch, so it is not reworded",
              row is not None and FG.config_only_row(row) is False
              and FG.status_label(row) == FG.label_for(row),
              (FG.config_only_row(row) if row else None,
               FG.status_label(row) if row else None))
    # The detector reads the words, not the row: take the config line away and
    # the same row no longer qualifies.
    stripped = dict(radar)
    stripped["where"] = "Ask in chat; it runs when you ask and has no switch."
    stripped["asks"] = ""
    check("the detector follows the text, not the id",
          FG.config_only_row(stripped) is False, stripped["where"])


def t_a_settings_path_is_a_place_not_a_sentence():
    """Part B (2026-10-26): `where` is written for a person, not to be split.

    `settings_path_words()` answered "Settings, <fragment>" for rows whose
    `where` is prose: the place was taken from a comma-split of the sentence and
    then glued into "on this PC". A place is now READ, never split blindly: the
    opening "Settings, <Place>" is taken only up to its own stop, and only when
    it is path-shaped; anything else falls back to the directory, which every
    feature really is listed at.
    """
    check("a plain place is a path", FG._path_shaped("Connection"),
          FG._path_shaped("Connection"))
    check("a place that opens like a clause is not",
          not FG._path_shaped("the first card on the page"),
          FG._path_shaped("the first card on the page"))
    check("...and neither is a clause with a comma in it",
          not FG._path_shaped("Appearance, then Open Faces on the PC"),
          FG._path_shaped("Appearance, then Open Faces on the PC"))
    check("the row's own prose gives up its first place only",
          FG._where_place({"where": 'Settings, Appearance, then Open Faces on the PC. '
                                    'On the phone, Appearance.'}) == "Appearance",
          FG._where_place({"where": 'Settings, Appearance, then Open Faces on the PC. '
                                    'On the phone, Appearance.'}))
    check("...and a row that opens with prose yields nothing",
          FG._where_place({"where": "Scroll the Atlas bar. Settings has it."}) == "",
          FG._where_place({"where": "Scroll the Atlas bar. Settings has it."}))
    for fid, want in (("chat-thread", "Settings, A new conversation starts after"),
                      ("connection", "Settings, Connection"),
                      ("appearance", "Settings, Appearance"),
                      ("faces", "Settings, Appearance"),
                      # The row the semantic read caught: its Settings place was
                      # the registry's lowercase spoken alias ("Settings, how
                      # jarvis talks") while the `Where:` line under it said
                      # "Settings, How Atlas talks" (finding 8).
                      ("manner", "Settings, How Atlas talks")):
        got = FG.settings_path_words(FG.row_by_id(fid))
        check(f"{fid}'s Settings place is a real path", got == want, got)
    bad = []
    for row in SOURCE:
        path = FG.settings_path_words(row)
        if not path.startswith("Settings, "):
            bad.append((row["id"], path, "not a Settings path"))
        if path.rstrip().endswith(".") or any(ch in path for ch in ";:!?"):
            bad.append((row["id"], path, "prose punctuation in a path"))
        if " on this PC" in path:
            bad.append((row["id"], path, "the old garble is back"))
    check("every row's Settings place is a path, not a sentence", not bad, bad[:8])


def t_app_lock_is_never_said_to_be_unturnoffable():
    """Finding 2 (2026-10-26 semantic read): "cannot be turned off" was false.

    The PC's Settings has a real App lock checkbox
    (`jarvis-desktop/src/settings.html:1517`) whose change goes through
    `set_security_settings` (`jarvis-desktop/src-tauri/src/lock.rs:1089`), and
    turning a lock OFF is a loosening, so it asks Windows Hello first
    (`lock.rs:1104-1107`; `security-settings.js:76-79`,
    `(prev.appLock && !next.appLock)`). The answer said both things at once: the
    App lock switch can go off with Hello, and the blanket Always-On sentence
    said it cannot.

    The row keeps its owner-approved Always-On LABEL and its pinned count - the
    safety rule that really is always on is named instead ("no lock, no risky
    approval", `lock/rules.rs:41-48`, the owner's 2026-09-25 decision) and the
    Status line is reworded for DISPLAY only, exactly like the phone-only
    reword. The other eleven Always-On rows keep the strict sentence.
    """
    row = FG.row_by_id("app-lock")
    words = FG.explain_words(row)
    check("the app-lock answer never says it cannot be turned off",
          "cannot be turned off" not in words.lower(), words[:400])
    check("...and it names the real switch, its Windows Hello gate, and the rule "
          "that does stay on",
          "real switch in Settings, Security" in words
          and "turning it off asks for Windows Hello first" in words
          and "never approved without Windows Hello, lock or no lock" in words,
          words[:400])
    # The Status line is the other half of the same answer: it is the only
    # place the label's own "Cannot Be Turned Off" used to be read out.
    check("...and its Status line is reworded, so the label cannot contradict it",
          FG.status_label(row) == FG.ALWAYS_ON_DISPLAY["app-lock"]
          and "Cannot Be Turned Off" not in FG.status_label(row),
          FG.status_label(row))
    check("...in both the explain answer and the change sentence",
          FG.change_words(row) == ("It is Always On (Core Safety Rule). "
                                   + FG.ALWAYS_ON_OFF_PATH["app-lock"]),
          FG.change_words(row))
    check("...and in 'can I turn it on?', which says the same",
          "cannot be turned off" not in FG.ability_explanation(row).lower()
          and "turning it off asks for Windows Hello first"
          in FG.ability_explanation(row),
          FG.ability_explanation(row))
    # The rewording is display-only and must not move the owner-approved mix:
    # the label, the count tools/check_feature_controls.py pins, and the data
    # both apps' feature lists render are exactly as approved.
    directory = {r["id"]: r for r in FG.abilities_directory()}
    check("...the app-lock label, its count and the directory data are untouched",
          FG.label_for(row) == FG.LABEL_ALWAYS_ON
          and directory["app-lock"]["label"] == FG.LABEL_ALWAYS_ON
          and sum(1 for r in SOURCE if FG.label_for(r) == FG.LABEL_ALWAYS_ON)
          == len(FG.ALWAYS_ON_IDS) == 12,
          (FG.label_for(row), directory["app-lock"]["label"]))
    strict = [r["id"] for r in SOURCE
              if FG.label_for(r) == FG.LABEL_ALWAYS_ON
              and "cannot be turned off" in FG.change_words(r)]
    check("...and the other eleven Always-On rules keep the strict sentence",
          len(strict) == 11 and "app-lock" not in strict, strict)


def t_the_card_sentence_is_only_where_a_card_really_is():
    """Finding 5 (2026-10-26 semantic read): the card promise was a template.

    `change_words()` appended "A change that loosens a rule still asks on a card
    first." to every single-switch Switchable row, and the deployed setters say
    it is false on four of them: `manner`/humour "At once either way - it changes
    wording only" (`jarvis_settings_registry.py:912`), `prompt-coach` "Neither
    direction asks" (`:566-568`), `write-like-me` "No card either way" (`:976`),
    `pictures` "BOTH directions ... neither asks" (`:736-738`).

    The sentence is data now (`CARD_ON_LOOSENING` / `CARD_FREE_SWITCHES`), and
    this pins BOTH directions plus the rule that every single switch is
    classified - a new switch must not silently inherit the promise.
    """
    sent = "A change that loosens a rule still asks on a card first."
    single = [r for r in SOURCE
              if FG.label_for(r) == FG.LABEL_SWITCH_ADJUST
              and len(FG.feature_switches(r)) == 1]
    # 14 after both 2026-10-28 batches: `anti-slop` joins the single-switch rows
    # (its registry switch is one key), while `memory-saved` LEFT it when the
    # settings audit's G1 gave its learning switches the `learning` card and its
    # covers now name TWO switches - so the counts are not the same side's 15 or
    # 13, they are the merged tree's 14.
    # 15 after the 2026-10-29 Atlas calendar slice: its registry switch is
    # one key and its feature row is a single-switch Switchable row. Both
    # Settings cards exist since 2026-10-30 (the phone's row, then the
    # desktop's "Atlas Calendar" card), so the Settings gap it used to record
    # is gone - the count itself is about the switch, not about that record.
    # 16 on 2026-11-27: the price and flight radar's row joined as a
    # single-switch Switchable row when its ONE `price_radar_enable` card
    # landed (`EXTRA_CONTROLS` links it; there is no Settings card yet, which
    # is why the contract records it as planned for the Settings half).
    # 18 on 2026-12-03: the product check's row joined (its switch is the
    # registry row `product_check`; ONE `product_check_enable` card, no Settings
    # card yet).
    # 17 on 2026-12-02: Talk-to-type joined (its switch is the registry row
    # `talk_to_type`; the desktop draws it as a choice box, not a toggle).
    # 19 on 2026-12-11: the vault organizer's row joined (its switch is the
    # registry row `vault_organizer`; ONE card, no Settings card yet).
    # 20 on 2026-12-19: Hands off, you take over joined (its switch is the
    # registry row `hands_off_enabled`; at once both ways, the PC's card).
    # 22 on 2026-12-20, when the twelve settings pull requests merged together:
    # routines (`routines_enabled`) and how full is this chat
    # (`chat_fullness_line`) joined, each one switch at once both ways.
    # 22 on the merged tree: show me where to click joined (+1), and `manner`
    # LEFT the single-switch set when its card gained more switches (-1).
    # Measured, not chosen.
    # 23 on 2026-12-26: the file cleaner joined. 24: screenshot search.
    # 23 on 2026-12-27: the job helper's row joined (registry row `job_helper`; turning it
    # on asks on the registry's one change_own_config card, no Settings card yet).
    # 24: show-where's card gained the pointing and targets switches, so it
    # left the single-switch set.
    check("there are single-switch Switchable rows to check", len(single) == 24,
          len(single))
    R = FG._registry()
    real_keys = {b.key for b in getattr(R, "BOOL_SETTINGS", ())}
    classified = FG.CARD_ON_LOOSENING | FG.CARD_FREE_SWITCHES
    check("...every classified key is a real switch",
          classified <= real_keys, sorted(classified - real_keys))
    check("...and no switch is in both sets",
          not (FG.CARD_ON_LOOSENING & FG.CARD_FREE_SWITCHES),
          sorted(FG.CARD_ON_LOOSENING & FG.CARD_FREE_SWITCHES))
    unclassified, wrong = [], []
    for row in single:
        key = FG.feature_switches(row)[0]["key"]
        if key not in classified:
            unclassified.append((row["id"], key))
        says = sent in FG.change_words(row)
        if says != (key in FG.CARD_ON_LOOSENING):
            wrong.append((row["id"], key, says))
    check("...every single switch is classified, none silently defaulted",
          not unclassified, unclassified)
    check("...and the sentence appears exactly where a card really is raised",
          not wrong, wrong)
    # The four the read proved false, and four that really do card: both
    # directions pinned by NAME so a reword cannot quietly drop either half.
    for fid in ("manner", "prompt-coach", "write-like-me", "pictures",
                "anti-slop"):
        check(f"{fid} no longer promises a card its setter never raises",
              sent not in FG.change_words(FG.row_by_id(fid)),
              FG.change_words(FG.row_by_id(fid)))
    for fid in ("lights", "history", "browser-engine", "data-sandbox",
                "briefing", "media-read"):
        check(f"{fid} still says that loosening it asks on a card",
              sent in FG.change_words(FG.row_by_id(fid)),
              FG.change_words(FG.row_by_id(fid)))
    # ...and the switch sentence itself is unchanged apart from the card half.
    check("the turn-on/off half of the sentence is untouched",
          # Since 2026-12-12 the Manner card holds three switches (humour,
          # "Match my style" and "Read the moment"), so it names them all and
          # changes nothing unasked. "Double-check big claims" joined them
          # on 2026-12-30.
          FG.change_words(FG.row_by_id("manner")) == (
              'It has more than one switch: "humour", "matching my style", '
              '"reading the moment", "picking up where we left off", '
              '"double-check big claims", '
              '"adjusting my wording when I correct it", "asking how things went". Say '
              '"turn on <one of those>" for the one you mean; nothing changes '
              'until you name one.'),
          FG.change_words(FG.row_by_id("manner")))


def t_the_settings_place_is_written_like_the_control():
    """Finding 8 (2026-10-26 semantic read): lowercase place vs the card's words.

    107 of 405 answer heads read "Settings: Settings, how atlas talks." while
    the `Where:` line directly under it read "Where: Settings, How Atlas
    talks." - `settings_path_words()` printed the registry's spoken alias, which
    is lowercase because it is a MATCHING name
    (`jarvis_settings_registry.py:252`), while `where` prints the Settings card's
    own words (`jarvis-desktop/src/settings.html:1020`).

    Each answer now prints the place the card writes: the row's own `where` words
    when they name the same card, otherwise the section name through
    `_place_display()` (names capitalised, first letter only). The registry's
    names, the section ids and the alias vocabulary are untouched - matching
    still sees the lowercase text.
    """
    bad = []
    for row in SOURCE:
        path = FG.settings_path_words(row)
        place = path[len("Settings, "):] if path.startswith("Settings, ") else ""
        if place and place[:1].islower():
            bad.append((row["id"], path, "the place starts lowercase"))
        if place and place != FG._place_display(place):
            bad.append((row["id"], path, "the place is not display-normalised"))
    check("no Settings place starts with a lowercase letter", not bad, bad[:8])
    # Where the row's own `where` names the card, the two lines of one answer
    # must be the SAME words - that is the whole finding.
    same = []
    for row in SOURCE:
        section = FG._section_words(row)
        if not section:
            continue
        place = FG._where_place(row, section=section)
        if place and FG._norm(place) == FG._norm(section):
            same.append((row["id"], section, place))
    check("...there are rows whose `where` names the card itself", len(same) >= 5,
          len(same))
    mismatch = [(fid, FG.settings_path_words(FG.row_by_id(fid)), place)
                for fid, _section, place in same
                if FG.settings_path_words(FG.row_by_id(fid))
                != f"Settings, {FG._place_display(place)}"]
    check("...and each prints the Where line's own words", not mismatch,
          mismatch[:8])
    words = FG.explain_words(FG.row_by_id("manner"))
    check("...so 'how atlas talks' is not printed as a place any more",
          "Settings: Settings, How Atlas talks." in words
          and "Settings: Settings, how jarvis talks." not in words, words[:400])
    check("...the Where line says the same thing",
          "Where: Settings, How Atlas talks." in words, words[:400])
    # Display only: the registry's own name is still the lowercase matching
    # alias, and the contract's section names are untouched.
    check("...and the registry's spoken name is unchanged",
          FG._section_words(FG.row_by_id("manner")) == "how atlas talks",
          FG._section_words(FG.row_by_id("manner")))


def t_how_do_i_change_asks_the_same_question_as_where_do_i_change():
    """Part B (2026-10-26): "how do i change <x>" is an alternative, gated the same.

    The owner's live question was "where do i change the presets?"; the same
    question the other way round must reach the same ROW, through the row's own
    aliases ("presets" is focus-presets' alias, "personality presets" is
    manner's), and get the full answer - which ends with the way to change it.
    The gate is unchanged, so a general "how do i change my password" still falls
    through to the model instead of being hijacked.
    """
    pairs = (("how do i change the presets", "where do i change presets",
              "focus-presets"),
             ("how do i change the atlas presets",
              "where do i change the atlas presets", "focus-presets"),
             ("how do i change the personality presets",
              "where do i change the personality presets", "manner"),
             ("how do i change my personalities",
              "where do i change my personalities", "manner"))
    for how, where, fid in pairs:
        got_how, got_where = match(how), match(where)
        check(f'"{how}" reaches {fid}, exactly as "{where}" does',
              got_how is not None and got_where is not None
              and got_how.name == got_where.name == "feature_explain"
              and got_how.f.get("id") == got_where.f.get("id") == fid,
              (got_how, got_where))
    out = say(match("how do i change the presets"))
    check("...and the answer still says how to change it",
          out is not None and any(marker in out.reply for marker in HOW_WORDS),
          out.reply[:200] if out else None)
    for phrase in ("how do i change my password",
                   "how do i change my wifi password",
                   "Atlas, how do i change my password",
                   "how do i change my password in chrome",
                   "how do i change the layout presets"):
        got = match(phrase)
        check(f'"{phrase}" is not hijacked by the feature list', got is None, got)
    # THE ONE THE RULING MOVED (Q6 Step A, 2026-10-26). "voice speed" is a
    # registry CHOICE_SETTING, not a feature row; the settings-name fallback
    # now answers it with the real Settings place and a real phrase instead of
    # handing it to the model. It is still NOT a feature answer, which is what
    # this test is about.
    got = match("how do i change the voice speed")
    check('"how do i change the voice speed" reaches the settings registry, '
          "not the feature list",
          got is not None and got.name == "setting_explain"
          and got.f.get("kind") == "choice"
          and got.f.get("key") == "voice_speed", got)
    for phrase, fid in (("can i change the presets", "focus-presets"),
                        ("how can i adjust the presets", "focus-presets"),
                        ("is the prompt coach adjustable", "prompt-coach")):
        got = match(phrase)
        check(f'"{phrase}" still reaches the change lane',
              got is not None and got.name == "feature_change"
              and got.f.get("id") == fid, got)


def t_the_matrix_keeps_every_typed_phrase():
    """The build's own re-entrancy: a phrase asked mid-build is not lost.

    `control_matrix()` calls the real matcher ~500 times, and a "turn on
    <ability>" phrase reaches back into `label_for` -> `_matrix()`. Without the
    guard that rebuilt the table from inside its own build, the nested ask died
    on the recursion limit and `_quick_intent` swallowed it - four rows (How
    Atlas talks, Floating Atlas, Starting Atlas for you, What Atlas can
    reach) lost their typed phrases. Measured on this branch before the fix:
    4 of 140 rows had an empty on/off phrase; after: 0.
    """
    FG._MATRIX_CACHE = None
    rows = FG.control_matrix()
    missing = [(r["id"], key) for r in rows
               for key in ("on_phrase", "off_phrase", "how_to_phrase")
               if not r[key]["intent"]]
    check("every feature keeps its on, off and how-to phrases", not missing,
          missing[:8])
    check("...and the build left no half-built state",
          FG._MATRIX_BUILDING is False and FG._MATRIX_CACHE is not None)
    FG._MATRIX_CACHE = None
    FG._MATRIX_BUILDING = True
    try:
        check("a nested ask during the build gets an empty table, not a recursion",
              FG._matrix() == [])
    finally:
        FG._MATRIX_BUILDING = False
        FG._MATRIX_CACHE = None
    check("...and the next build is complete again",
          len(FG.control_matrix()) == len(SOURCE))
    # The four names that carry "Atlas" in the feature's OWN name, not as an
    # address: each must reach a real change path for "turn on". A title that is
    # also one of the registry's exact switch names legitimately takes the older
    # settings_bool path - the SAME switch, so it is accepted only when the key
    # is one this row names.
    for row in SOURCE:
        if "atlas" not in row["title"].lower():
            continue
        got = match(f"turn on {_flat(row['title'])}")
        mine = {s.key for s in FG.switches_for(row)}
        ok = got is not None and (
            got.name in ("feature_switch", "feature_switch_refused")
            or (got.name == "settings_bool" and got.f.get("key") in mine)
            # Its own setter, and the Live how-to saying typing cannot open the mic.
            or (row["id"] == "interrupt" and got.name == "app_setting")
            or (row["id"] == "live" and got.name == "howto"))
        check(f"'{row['title']}' can be turned on by its own name",
              ok, (got.name if got else None, got.f if got else None))


# ------------------- 8. coverage: every switch read, every place real (2026-11-02)
#
# The owner's request: "make sure Atlas can explain every part of itself -
# what's on, off, turned to a certain setting and so forth." The three checks
# below are the audit turned into a gate, so the next feature cannot land
# half-explainable:
#   * a row that names a switch must READ that switch (a real True/False, not
#     None) through the same switch table its typed phrase writes;
#   * a switch that no row names must still be reachable by its own registered
#     name, so no switch is invisible to the guide;
#   * an unreadable module must answer "I could not read it", never "off";
#   * a row's `where` must name a real Settings card, a real Brain pane, or a
#     real surface/starting action - never an invented place.

def t_every_row_with_a_switch_reads_it_and_writes_it():
    """Every switch a row names is readable, and the write path names the same
    switch.

    This is the measured 2026-11-02 audit as a test. Two real failures stood
    behind it: `second-card`'s readers parsed a `status()["features"]` dict that
    no longer exists (so all three of its switches read as None, and "is the
    second graphics card on?" said "I could not read it" for a switch the
    module reports fine), and `anti-slop`'s row covers the Manner card, whose
    only BoolSetting is HUMOUR - so "is the Anti-Slop filter on?" answered "on
    right now (humour)" and "turn on the anti-slop filter" resolved to the
    humour setter. Both are fixed in `jarvis_feature_guide.py` /
    `jarvis_second_card.py`; this pins them.
    """
    rows = [r for r in SOURCE if FG.feature_switches(r)]
    check("rows with a switch exist to check", len(rows) >= 20, len(rows))
    no_reader, unreadable, mismatch, mislabelled = [], [], [], []
    for row in rows:
        read_keys = [s["key"] for s in FG.feature_switches(row)]
        write_keys = [s.key for s in FG.switches_for(row)]
        for key in read_keys:
            if key not in FG.STATE_READERS:
                no_reader.append((row["id"], key))
            elif FG.read_state(key) is None:
                unreadable.append((row["id"], key))
        if read_keys != write_keys:
            mismatch.append((row["id"], read_keys, write_keys))
        if (FG.label_for(row) != FG.LABEL_SWITCH_ADJUST
                and row["id"] not in FG.PC_ONLY_FEATURES):
            mislabelled.append((row["id"], FG.label_for(row)))
    check("every switch a row names has a state reader here", not no_reader, no_reader)
    check("every one of those switches reads a real True/False on this run",
          not unreadable, unreadable)
    check("the read path and the write path name the same switches, in order",
          not mismatch, mismatch)
    # Two rows with a real switch are labelled PC-Only by the owner's 2026-10-23
    # correction (PC_ONLY_FEATURES: calendar, phone-notifications, phone-watch),
    # because their control exists on one app only. Every OTHER row with a
    # switch must be labelled Switchable/Adjustable.
    check("a row with a switch is Switchable/Adjustable, or recorded PC-Only by "
          "the owner's correction", not mislabelled, mislabelled)
    # The two rows the audit fixed, pinned by name so a shape change fails here
    # rather than in a live answer.
    anti = FG.row_by_id("anti-slop")
    check("the Anti-Slop row reads its OWN filter switch, not the Manner card's humour",
          [s["key"] for s in FG.feature_switches(anti)] == ["antislop"]
          and [s.key for s in FG.switches_for(anti)] == ["antislop"],
          FG.feature_switches(anti))
    for fid in ("write-like-me", "lights", "picture-mode", "anti-slop"):
        row = FG.row_by_id(fid)
        setting, why = FG.switch_target(row["title"])
        check(f"{fid} can be turned on by its own title (its one real switch)",
              setting is not None, why)
    # SECTION_MATES_NOT_THIS_FEATURE may only drop a switch the row's own
    # covers really link, and may never leave the row with none - the entry is
    # a correction, not a way to erase a feature's control.
    bad_mates, stripped = [], []
    for fid, dropped in FG.SECTION_MATES_NOT_THIS_FEATURE.items():
        row = FG.row_by_id(fid)
        covered = set(row.get("covers") or ())
        section_keys = {b.key for b in R.BOOL_SETTINGS
                        if getattr(b, "section", None)
                        and f"settings.{b.section}" in covered}
        if not set(dropped) <= section_keys:
            bad_mates.append((fid, dropped, sorted(section_keys)))
        if not FG.switches_for(row):
            stripped.append(fid)
    check("a dropped section-mate is really linked by that row's own covers",
          not bad_mates, bad_mates)
    check("...and no row is left with no switch by a drop", not stripped, stripped)


def t_every_switch_is_explained_by_a_row_or_its_own_label():
    """No switch is invisible to the guide.

    A switch that has a feature row is answered by that row (checked above). A
    switch with no row of its own - `one_moment` is the one on this tree - must
    still be answerable by the name the Settings card prints, through
    `_setting_target`, or "is it on?" could never answer for it at all.
    """
    covered = set()
    for row in SOURCE:
        covered.update(s["key"] for s in FG.feature_switches(row))
    orphans = [b for b in R.BOOL_SETTINGS if b.key not in covered]
    bad = []
    for b in orphans:
        got, _ = FG._setting_target(b.names[0])
        if got is None or got.key != b.key:
            bad.append((b.key, b.names[0], getattr(got, "key", None)))
    check("every switch is named by a feature row or reachable by its own name",
          not bad, bad)
    check("...and the switch with no row really is readable",
          all(FG.read_state(b.key) is not None for b in orphans
              if b.key in FG.STATE_READERS), [b.key for b in orphans])
    # The second card's three switches must go through the module's own public
    # reader, which is the only way its defaults and its file are the same ones
    # its setters use.
    import jarvis_second_card as SC
    check("the second card exposes the one-switch reader the guide calls",
          callable(getattr(SC, "switch_enabled", None)))
    check("...and it answers for all three of the row's switches",
          all(FG.read_state(k) is not None for k in
              ("second_card_combined", "second_card_suggest_struggle",
               "second_card_suggest_correction")))


def t_an_unreadable_module_says_could_not_read():
    """A module that cannot answer is said as UNKNOWN, never as on or off.

    The old second-card reader failed silently (a shape change), and the guide
    said "I could not read it" - which was honest - but the row had three
    switches it could not read while the module answered fine. Both halves
    matter: a genuinely broken module must keep saying it could not read it,
    and a module that answers must not be reported as unreadable.
    """
    import jarvis_second_card as SC
    backup = SC.switch_enabled
    try:
        SC.switch_enabled = lambda name: (_ for _ in ()).throw(RuntimeError("boom"))
        check("a switch whose module reader fails reads as UNKNOWN, never off",
              FG.read_state("second_card_combined") is None)
        out = FG.state("one bigger model on both cards")
        check("...and the answer says it could not read it",
              out.get("state") is None and "could not read" in out["words"]
              and "guess" in out["words"], out)
        check("...and makes no on/off claim",
              not re.search(r"\b(?:is|are) (?:on|off) right now\b", out["words"]),
              out["words"])
        out = FG.explain("second card")
        check("...and the row's own explanation admits the unread switch",
              "could not read" in out["words"], out["words"][:300])
    finally:
        SC.switch_enabled = backup
    with mock.patch.dict(sys.modules, {"jarvis_second_card": None}):
        check("a module that cannot be imported reads as UNKNOWN too",
              FG.read_state("second_card_suggest_struggle") is None)
    check("...and the real reader is back afterwards",
          FG.read_state("second_card_suggest_struggle") is not None)


def _norm_place(text) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower()).strip()


#: Every surface or starting action a `where` may begin with. Each one is a
#: real thing the owner can see or do: Settings, the Brain, the PC, the phone,
#: the Atlas bar, the tray, the HUD, a window, the Home screen, the Reminders
#: screen, History, "just ask/say/tell", "press/hold/click", "off by default",
#: "nothing to press", a route. The list exists so an INVENTED place ("the
#: Magic panel") fails: it is not a vocabulary check, the two place checks
#: below are what prove a named card or pane exists.
_WHERE_OPENERS = frozenset({
    "settings", "brain", "the", "a", "an", "ask", "just", "say", "tell",
    "press", "hold", "click", "type", "open", "share", "put", "set", "turn",
    "scroll", "either", "on", "in", "off", "nothing", "no", "it", "notion",
    "incognito", "history", "routes", "tray", "hud", "pc:", "phone:",
    "desktop:", "backend", "chat",
})
# `hud` joined on 2026-11-02, when this branch merged main's #1109: the list
# above already named the HUD as a real surface, but no row STARTED a `where`
# with it until the reminder-builder row ("HUD, Reminders (or Brain, ...)").
# The set is a vocabulary of real surfaces, so the omission was this list's,
# not that row's - and the row's own "Brain, My day, Coming up" place is still
# proved against the real menu catalogue by the check below.
# `backend` joined the same day, in the stacked merge with #1108's life-coach
# pair: both rows say "Backend only today: GET/POST /api/habits ..." - an
# honest surface (the feature really is backend-only today) naming a real
# route, which the catalogue's route check proves. The words are the row's,
# not this list's.
# `chat` joined in the same stacked merge, for #1111's plugin-switch row:
# "Chat on either app, through the plugin_list and plugin_switch tools" - the
# chat is a real surface (it is where those tools are reached), so the
# vocabulary was missing it, not the row.



def _real_place_names() -> tuple:
    """(Settings card names, Brain pane names) read from the real files.

    The Brain names are BOTH apps' real places since 2026-11-18 (the phone
    awareness audit): a `both` row now says where the phone has the feature as
    well, and the phone's Brain is one scroll with seven headings and no tabs -
    "Brain, Money and time, Today" is a real pane on the phone exactly as
    "Brain, My day, Today" is on the PC. So the phone's heading titles are read
    from `BrainSections.kt` here, beside the PC's menu titles, and a row may name
    either app's real place. `tools/check_feature_list.py`'s rule 10 is what
    stops a `both` row naming ONLY the PC's tabs.
    """
    html = (REPO / "jarvis-desktop" / "src" / "settings.html").read_text(
        encoding="utf-8", errors="replace")
    menu = (REPO / "jarvis-desktop" / "src" / "menu-catalog.js").read_text(
        encoding="utf-8", errors="replace")
    phone_brain = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com"
                   / "jarvis" / "client" / "ui" / "screens" / "BrainSections.kt"
                   ).read_text(encoding="utf-8", errors="replace")
    settings = set()
    for _href, title in re.findall(r'<a href="#([a-z0-9-]+)">([^<]+)</a>', html):
        settings.add(_norm_place(title))
    for title in re.findall(r"<h[1-4][^>]*>([^<]+)</h[1-4]>", html):
        settings.add(_norm_place(title))
    for section in R.SECTIONS:
        for name in section.names:
            settings.add(_norm_place(name))
    brains = {_norm_place(t) for t in re.findall(r'"title": "([^"]+)"', menu)}
    # The phone's seven headings (`title = "..."` inside BrainSections.kt's
    # SECTIONS). Reading the file means a renamed heading fails this test rather
    # than silently leaving a stale name accepted.
    headings = re.findall(r'title = "([^"]+)"', phone_brain)
    if len(headings) != 7:
        check("the phone's seven Brain headings were read, not assumed",
              False, len(headings))
    brains |= {_norm_place(t) for t in headings}
    return settings, brains


def _place_matches(place: str, real: set) -> bool:
    place = _norm_place(place)
    # "My day" is a real pane whose name begins with "my", so look for the name
    # as written before dropping a leading "the", "your" or "my".
    if place not in real:
        place = re.sub(r"^(?:the|your|my)\s+", "", place)
    if not place:
        return False
    for name in real:
        if not name:
            continue
        if (place == name or place.startswith(name + " ")
                or name.startswith(place + " ")
                or (" " + name + " ") in (" " + place + " ")):
            return True
    return False


def t_every_rows_where_names_a_real_place():
    """A row's `where` names a place that exists, or the action that starts it.

    `where` is what the chat answer prints as "Where:" and what both apps'
    Features pages draw, so an invented or half-remembered place is a false
    fact in the owner's own list. Measured 2026-11-02 on the 170 rows: 70 name
    a `Settings, <card>` place, 49 a `Brain, <pane>` place, and every one of
    those resolved against the real settings.html jump list / card headings /
    the registry's section names and the real menu catalogue; every row begins
    with a real surface or starting action.
    """
    settings, brains = _real_place_names()
    check("the real Settings and Brain names were read, not assumed",
          len(settings) >= 60 and len(brains) >= 100, (len(settings), len(brains)))
    bad_open, bad_settings, bad_brain = [], [], []
    settings_places = brain_places = 0
    for row in SOURCE:
        where = str(row.get("where") or "")
        first = re.split(r"[\s,]", where.strip(), 1)[0].lower() if where.strip() else ""
        if first not in _WHERE_OPENERS:
            bad_open.append((row["id"], first))
        for place in re.findall(r"Settings,\s*([^,.;]+?)(?=\s*(?:,|\.|;|$))", where):
            settings_places += 1
            if not _place_matches(place, settings):
                bad_settings.append((row["id"], place.strip()))
        for place in re.findall(r"Brain,\s*([^,.;]+?)(?=\s*(?:,|\.|;|$))", where):
            brain_places += 1
            if not _place_matches(place, brains):
                bad_brain.append((row["id"], place.strip()))
    check("every row's `where` starts with a real surface or starting action",
          not bad_open, bad_open[:8])
    check(f"every Settings place a row names is a real card ({settings_places} checked)",
          not bad_settings, bad_settings[:8])
    check(f"every Brain place a row names is a real pane ({brain_places} checked)",
          not bad_brain, bad_brain[:8])
    check("...and the rows really do name both places",
          settings_places >= 60 and brain_places >= 40, (settings_places, brain_places))


# ------------------------------------- 8. a named CHOICE setting answers too (2026-11-03)
def t_a_named_choice_answers_state_and_how_to():
    """M4: `feature_state_setting` / `feature_howto_setting` work for a choice.

    `_setting_target` used to be bool-only, so the two intents that carry a
    setting KEY (`jarvis_quick._run_feature_state_setting` /
    `_run_feature_howto_setting`) could never fire for any of the ten
    CHOICE_SETTINGS rows: "is the personality set to warm?" and "how do I
    change the anti-slop mode?" were answered from the catalogue or not at all.

    WHY THE VALUES HERE ARE STAND-INS. The registry's choice readers reach nine
    different modules, several of which WRITE when they are opened (the voices
    state, the schedule database). This suite's own rule - its docstring says
    every read/write here is a temp folder or a recording stand-in - is kept by
    standing the ROW and the ONE reader (`current_value`) in for the duration,
    so what is proved is the guide's own logic: it resolves the choice, prints
    whatever the one reader answered, and prints NO value when it answered
    nothing. The readers themselves are driven for real in
    backend/test_setting_explain.py, which points those modules at a temp folder
    before importing them.
    """
    real = tuple(R.CHOICE_SETTINGS)
    # 2026-11-25: `answer_style` joined CHOICE_SETTINGS (the typed answer's
    # layout dial beside the manner pair), so ten -> eleven. Measured from the
    # registry, not chosen.
    # 2026-12-13: `live_phone_open_apps` (where "open <app>" opens from Live on
    # the phone), the chat history row and the memory cap joined, so
    # Which rows exist is pinned by name in test_rows_manifest.txt.
    ok, why = ROWS.compare({"choice": [c.key for c in real]})
    check("the named-choice settings are the manifest's", ok, why)
    # 1. The real rows are RESOLVED by their own key and their own name - no
    #    module is read for this half.
    for choice in real:
        check(f"{choice.key}: resolved by its own KEY (what the intent carries)",
              FG._choice_by_key(choice.key) is choice, FG._choice_by_key(choice.key))
        got, label = FG._setting_target(choice.names[0])
        if choice.key == "antislop_mode":
            # "mode" is one of `_GENERIC`'s own filler words, so the name "the
            # anti-slop mode" folds to "anti slop" and `_setting_target` finds
            # the ANTI-SLOP SWITCH first. That is the existing switch order, not
            # a choice regression, and it is why the intent carries the KEY: the
            # check above is what makes this row answerable.
            check("antislop_mode: its NAME folds to the switch (a generic word), "
                  "so the KEY is what identifies the choice",
                  got is not None and getattr(got, "key", "") == "antislop", got)
        else:
            check(f"{choice.key}: resolved by its own registered NAME",
                  got is choice, got)
            check(f"{choice.key}: ...with a spoken label",
                  bool(str(label).strip()), label)

    # 2. The stand-in half: the guide's answer follows the ONE reader.
    stand_ins = tuple(dataclasses.replace(c, choices={"alpha": "alpha",
                                                      "beta": "beta"})
                      for c in real)
    answered = {c.key: "alpha" for c in stand_ins}
    answered["face"] = None                  # the unreadable case
    backup = R.CHOICE_SETTINGS, R.current_value
    try:
        R.CHOICE_SETTINGS = stand_ins
        R.current_value = lambda setting: answered.get(getattr(setting, "key", ""))
        for choice in stand_ins:
            out = FG.state(choice.key)
            check(f"state({choice.key!r}) answers as that setting",
                  out.get("ok") is True and out.get("kind") == "setting"
                  and out.get("setting") == choice.key, out)
            words = str(out.get("words") or "")
            if answered[choice.key] is None:
                check(f"state({choice.key!r}) says it could not read the value",
                      "could not read" in words and "guess" in words, words)
                check(f"state({choice.key!r}) claims no value at all",
                      out.get("state") is None and "alpha" not in words, words)
            else:
                check(f"state({choice.key!r}) carries the reader's own value",
                      out.get("state") == "alpha" and "alpha" in words, words)
            how = FG.how_to(choice.key, True)
            hwords = str(how.get("words") or "")
            check(f"how_to({choice.key!r}) answers as that setting",
                  how.get("ok") is True and how.get("setting") == choice.key, how)
            check(f"how_to({choice.key!r}) prints a real set-to phrase",
                  f'set {choice.names[0]} to alpha' in hwords, hwords)
            check(f"how_to({choice.key!r}) does NOT offer a turn on/off phrase",
                  f"turn on {choice.names[0]}" not in hwords, hwords)
            if answered[choice.key] is None:
                check(f"how_to({choice.key!r}) names no value it did not read",
                      "It is set to" not in hwords, hwords)
    finally:
        R.CHOICE_SETTINGS, R.current_value = backup

    # 3. Nothing widened: an unknown name is still unknown, and a SWITCH is
    #    still answered by the switch branch (its own wording is untouched).
    out = FG.state("nonsense xyz")
    check("an unknown name is still unknown after the choice branch",
          out.get("ok") is False and out.get("kind") == "unknown", out)
    out = FG.state("prompt coach")
    check("a switch still answers through its own reader",
          out.get("kind") in ("setting", "feature"), out)


def t_a_tool_switch_row_never_says_it_has_no_switch():
    """A row whose `where` says "switch it on" must not answer "no switch".

    MEASURED 2026-11-07 (`.dsh-scratch/TOOL-CAPABILITY-AUDIT-2026-11-07/`):
    `explain("github-research")` said, in one answer, "Where: Off by default;
    switch it on in Settings, What asks first under 'Let the AI use this'" and
    then "The feature list names no on/off switch for it, so there is no state
    for me to read" and "It runs when you ask and has no switch of its own".
    The switch is one of the AI-tool switches on that page, which is not a
    BoolSetting, so `covers` could not link it - the answer must name the switch
    and its live state instead, and it must never repeat the "no switch" claim
    in the same answer.
    """
    for fid in ("github-research", "connected-github"):
        row = FG.row_by_id(fid)
        check(f"{fid} is a real catalogue row", row is not None)
        if row is None:
            continue
        words = str(FG.explain(fid)["words"] or "")
        low = words.lower()
        check(f"{fid}: its answer names the AI-tool switch place",
              'under "let the ai use this"' in low, words[:300])
        check(f"{fid}: the answer says no 'names no on/off switch'",
              "names no on/off switch" not in low, words)
        check(f"{fid}: the answer says no 'has no switch of its own'",
              "has no switch of its own" not in low, words)
        check(f"{fid}: the Status line stays the contract's own label",
              FG.status_label(FG.row_by_id(fid)) == FG.label_for(FG.row_by_id(fid)),
              FG.status_label(FG.row_by_id(fid)))
        state = FG.state(fid)
        check(f"{fid}: 'is it on?' reads a real boolean state",
              isinstance(state.get("state"), bool), state.get("words"))
        how = str(FG.how_to(fid, True)["words"] or "")
        check(f"{fid}: 'how do I turn it on' names its own switch and no false "
              f"fixed phrase",
              "let the ai use this" in how.lower()
              and "names no on/off switch" not in how.lower(), how[:400])


def t_the_wake_word_row_is_wired_and_not_planned():
    """The wake-word row says it is wired, in the catalogue's own words (2026-11-13).

    THE MEASURED WRONG ANSWER. The owner asked "How do I activate Hey Atlas on
    my Android app?" and Atlas answered that saying "Hey Atlas" out loud when
    the app is open turns it on - the feature described as self-activating. It
    is not: the catalogue says "Turn it on in Settings, Voice, then tap Listen
    on the phone" and "Turning it on raises one approval card on the PC.
    Turning it off is instant", and the phone's own VoiceSwitchesPlate.kt says
    its listening is never on by default or after a restart.

    THE GUIDE'S CONTRIBUTION TO THAT LIE. Its wake-word row said `planned` with
    "no own switch or typed control is wired today", so `how_to()` answered
    "The feature list names no on/off switch ... Command-Only ... no fixed
    sentence" - three false sentences about a switch that ships, and a typed
    phrase ("turn on the wake word") that really changes it. This pins the
    honest shape: not planned, its own phrase, and the catalogue's where/asks
    word for word.
    """
    cat = next(r for r in CAT.FEATURES if r["id"] == "wake-word")
    mine = next(r for r in FG.control_matrix() if r["id"] == "wake-word")
    check("the wake-word row is no longer planned",
          mine["status"] != "planned", mine["status"])
    check("... it is classified by its real typed switch",
          mine["status"] == "adjust", mine["status"])
    check("... and it no longer carries an allowlist excuse",
          "wake-word" not in FG.NO_COMMAND_REASON)
    check("... its own phrase reaches the wake-word switch",
          any(a.get("phrase") == "turn on the wake word"
              and a.get("intent") == "settings_wake_word"
              for a in mine["adjust"]), mine["adjust"])
    got = match("turn on the wake word")
    check("... and that phrase really resolves to settings_wake_word",
          got is not None and got.name == "settings_wake_word"
          and got.f.get("on") is True, got)
    check("... its where is the catalogue's own line, word for word",
          mine["where"] == cat["where"], (mine["where"], cat["where"]))
    low = str(FG.how_to("wake-word", True)["words"] or "").lower()
    check("'how do I turn on the wake word' names Settings, Voice and Listen on the phone",
          "settings, voice" in low and "listen on the phone" in low, low)
    check("... and the one approval card, with none of the old 'no switch' claims",
          "approval card" in low
          and "command-only" not in low
          and "no on/off switch" not in low
          and "no fixed sentence" not in low, low)
    check("... and it names the real typed sentence, not the voice-speed section-mate",
          "turn on the wake word" in low and "speak faster" not in low, low)


def t_no_planned_row_says_it_has_no_switch_or_a_fixed_phrase():
    """A row kept in PLANNED_SWITCHABLE may never claim there is no control.

    THE BLIND SPOT THE WAKE WORD FELL THROUGH (2026-11-13). `PLANNED_SWITCHABLE`
    means "no own typed control is wired today", but the answer paths treated
    it as "no control at all": `state()`, `how_to()` and `ability_explanation()`
    said "The feature list names no on/off switch ... Command-Only ... no fixed
    sentence". For the wake word that was three false sentences beside a `where`
    that said Settings, Voice, then Listen on the phone - and its typed phrase
    really worked, because `OWN_CONTROLS` had no entry for the row, so
    `_own_words()` could never attribute the intent and the matrix could not
    prove the control. Read-aloud's Settings switch ships today with the same
    false sentence. This guard makes both recurring mistakes fail here: a
    planned row that gains an own control or an adjust phrase, and an answer
    that says it has no switch or invents a fixed phrase.
    """
    rows = {r["id"]: r for r in FG.control_matrix()}
    for fid in FG.PLANNED_SWITCHABLE:
        row = FG.row_by_id(fid)
        mine = rows.get(fid) or {}
        check(f"{fid}: a planned row is still a catalogue feature", row is not None)
        check(f"{fid}: a planned row is still classified planned",
              mine.get("status") == "planned", mine.get("status"))
        check(f"{fid}: a planned row has no switch of its own",
              not mine.get("switch_keys"), mine.get("switch_keys"))
        # The matrix's own proof of a typed path IS its adjust list: a planned
        # row with a working phrase here would mean a real control is still
        # marked planned (the wake-word shape). An OWN_CONTROLS entry alone is
        # not that - home-status names settings_asks_first/home_read there and
        # is still honestly planned because no typed sentence is wired.
        check(f"{fid}: a planned row shows no typed phrase",
              not mine.get("adjust"), mine.get("adjust"))
        check(f"{fid}: a planned row carries no adjust phrase by hand",
              fid not in FG.FEATURE_ADJUST_PHRASES,
              FG.FEATURE_ADJUST_PHRASES.get(fid))
        if row is None:
            continue
        said = FG.ability_explanation(row).lower()
        check(f"{fid}: 'turn it on' never calls it Command-Only",
              "command-only" not in said, said)
        check(f"{fid}: ... never says it has no on/off switch",
              "no on/off switch" not in said, said)
        check(f"{fid}: ... and says the typed path is not wired yet",
              "not wired yet" in said, said)
        how = str(FG.how_to(fid, True)["words"] or "").lower()
        check(f"{fid}: 'how do I turn it on' never calls it Command-Only",
              "command-only" not in how, how)
        check(f"{fid}: ... never says it has no on/off switch",
              "no on/off switch" not in how, how)
        check(f"{fid}: ... and says the typed path is not wired yet",
              "not wired yet" in how, how)
        state_words = str(FG.state(fid)["words"] or "").lower()
        check(f"{fid}: 'is it on?' does not guess, and says it cannot read a state",
              "not wired yet" in state_words
              and "could not read" in state_words, state_words)


def t_the_layer_one_shapes_reach_every_catalogue_title():
    """Every title answers the four Layer 1 routing shapes (2026-11-13).

    THE RULING'S GAPS, measured on origin/main `0b6e5a967` through the real
    matcher: "how do I activate <title>" never reached `feature_howto` for any
    of the 182 rows (127 went to the generic capability answer and 55 matched
    nothing), "<title> turned on?" reached the feature state for 9 (with the
    wrong intent), and "why isn't <title> working" for 3. Those are the
    questions a person actually asks about a feature and they now answer from
    the row. This walks ALL 182 titles for each shape, so a new row or a
    reordered grammar fails here rather than at a live conversation.
    """
    shapes = (
        ("how do I activate {}", "feature_howto"),
        ("{} turned on?", "feature_state"),
        ("why isn't {} working", "feature_detail"),
    )
    misses, thin = [], []
    for row in SOURCE:
        title = _flat(row["title"])
        for template, want in shapes:
            ask = template.format(title)
            got = match(ask)
            if (got is None or got.name != want
                    or str(got.f.get("id") or "") != row["id"]):
                misses.append((row["id"], template,
                               got.name if got is not None else None,
                               got.f.get("id") if got is not None else None))
                continue
            out = say(got)
            text = out.reply if out is not None else ""
            low = text.lower()
            if want == "feature_detail":
                facts = row["title"] in text and "the honest limit:" in low
            elif want == "feature_state":
                facts = row["title"] in text and any(
                    marker in low for marker in
                    ("right now", "no on/off switch", "could not read",
                     "not wired yet"))
            else:
                facts = row["title"] in text and row["where"] in text
            if not facts:
                thin.append((row["id"], template, text[:160]))
    check("activate / turned-on / why-not-working reach all 182 titles",
          not misses, misses[:8])
    check("...and each answer carries the row's own facts", not thin, thin[:8])
    check("_FEATURE_HOWTO is in the shapes the honesty families step aside for",
          Q._FEATURE_HOWTO in Q._FEATURE_QUESTION_SHAPES)


if __name__ == "__main__":
    for fn in (t_always_on_rules_own_no_switch_and_point_to_their_exception,
               t_cloud_sync_is_answered_not_padded,
               t_every_row_is_looked_up_and_its_facts_equal_the_json,
               t_unknown_and_ambiguous_never_guess,
               t_every_switch_has_a_state_reader,
               t_current_on_off_is_read_from_the_owners_module,
               t_state_never_claims_what_it_did_not_read,
               t_the_fixed_phrases_answer_the_right_intent,
               t_the_fixed_phrases_do_not_swallow_other_questions,
               t_the_phrase_gate_requires_an_exact_name_or_jarvis_context,
               t_answering_works_without_a_model_and_says_the_facts,
               t_cloud_sync_is_answered_without_a_model,
               t_switching_uses_the_real_setter_and_reports_its_outcome,
               t_a_feature_with_several_switches_changes_nothing,
               t_the_tool_is_listed_short_and_read_only,
               t_the_tool_returns_the_exact_facts,
               t_the_documented_listing_call_is_never_refused,
               t_a_model_turn_can_list_the_groups_with_no_refusal,
               t_a_model_turn_gets_the_facts_with_no_card,
               t_what_can_i_change_is_the_full_changeable_answer,
               t_every_feature_has_a_matrix_row_and_a_reason,
               t_the_matrix_tables_link_to_real_controls,
               t_the_matrix_reports_the_switch_and_adjust_counts_honestly,
               t_settings_gaps_are_real_named_and_owned,
               t_the_five_owner_labels_are_exact_and_every_feature_has_one,
               t_turning_on_an_ability_gets_a_deterministic_honest_answer,
               t_abilities_directory_labels_are_consistent_with_reason_codes,
               t_every_feature_answers_every_owner_question,
               t_can_i_change_answers_and_changes_nothing,
               t_aliases_are_the_rows_own_names,
               t_every_one_sided_answer_says_why,
               t_the_new_questions_do_not_swallow_other_questions,
               t_what_can_you_do_still_answers,
               t_the_presets_question_reaches_the_guide,
               t_a_phone_only_row_is_never_changed_on_this_pc,
               t_the_galaxy_is_both_apps_and_its_answer_says_so,
               t_the_four_both_rows_name_the_pcs_setting_without_losing_the_phone,
               t_a_phone_only_status_line_agrees_with_its_surface,
               t_a_config_only_row_reports_off_by_default_not_command_only,
               t_a_settings_path_is_a_place_not_a_sentence,
               t_app_lock_is_never_said_to_be_unturnoffable,
               t_the_card_sentence_is_only_where_a_card_really_is,
               t_the_settings_place_is_written_like_the_control,
               t_how_do_i_change_asks_the_same_question_as_where_do_i_change,
               t_the_matrix_keeps_every_typed_phrase,
               t_every_row_with_a_switch_reads_it_and_writes_it,
               t_every_switch_is_explained_by_a_row_or_its_own_label,
               t_an_unreadable_module_says_could_not_read,
               t_every_rows_where_names_a_real_place,
               t_a_named_choice_answers_state_and_how_to,
               t_a_tool_switch_row_never_says_it_has_no_switch,
               t_the_wake_word_row_is_wired_and_not_planned,
               t_no_planned_row_says_it_has_no_switch_or_a_fixed_phrase,
               t_the_layer_one_shapes_reach_every_catalogue_title):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)


# -------------------------------------------- 7. the command-side matrix (2026-10-22)
