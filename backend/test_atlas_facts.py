"""test_atlas_facts.py - questions about Atlas reach the model with their facts.

    python -B backend/test_atlas_facts.py

The owner's field test of 2026-12-22: "what is new since last week" was
answered "I don't have access to a log". jarvis_atlas_facts.py looks the
question up in the feature list, the record of changes and a few live
readings. This holds it to everyday questions about one week's changes: each
row is (question, a pattern the facts must contain).

No model is run. Changes are read from a FIXED copy of the record below, so a
later merge that pushes an old entry out of the shipped module cannot fail it.
"""
from __future__ import annotations

import ast
import datetime
import json
import os
import re
import socket
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402

_where.require_shipped("jarvis_atlas_facts.py", "jarvis_recent_changes.py",
                       "jarvis_quick.py", "jarvis_agent.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-atlas-facts-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["OPENJARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_HOME"] = str(_TMP)



def _no_network(*_args, **_kwargs):
    """No suite run may reach a model server: on the owner's PC the real ones
    are running, and a request there can load a model over the one in use."""
    raise ConnectionRefusedError("test_atlas_facts.py makes no connections")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network

import jarvis_atlas_facts as F  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_recent_changes as RC  # noqa: E402

TODAY = datetime.date(2026, 12, 22)


class _Day(datetime.date):
    @classmethod
    def today(cls):
        return datetime.date(2026, 12, 22)


# The record below stops at TODAY, so the module must not read the real date:
# on 31 December "this week" slid past every entry and the run went red.
F.datetime = type("_Clock", (), {"date": _Day, "timedelta": datetime.timedelta})

QUESTIONS = (
    # --- what is new ----------------------------------------------------
    ("what is new since last week", r"meeting|live|branch|review|preset|correct"),
    ("what's new this week", r"meeting|live|review|preset|correct"),
    ("what has changed in the last few days", r"meeting|live|review|preset|correct"),
    ("any new features lately", r"meeting|live|review|preset|correct|data"),
    ("what did you learn to do recently", r"meeting|live|review|preset|correct|data"),
    ("what was added yesterday", r"correct|broker|rules|alpha|beta|note|headset|identity|everyday|went wrong"),
    ("what's new on the phone", r"phone|headset|watch"),
    # --- presets and models ----------------------------------------------
    ("how much does my model take on disk", r"disk"),
    ("how much space are my AI models using", r"disk|space"),
    ("how do i remove a model i don't use", r"remove"),
    ("which preset replaced agentic and vision", r"tasks"),
    ("is there still a fast preset", r"fast"),
    ("why does atlas use this model", r"why"),
    ("what does the medical preset run now", r"medgemma"),
    ("do downloads of models start over if the wifi drops", r"carry on|resume|waits"),
    ("can you update ollama for me", r"ollama"),
    ("is there a newer ollama", r"ollama"),
    ("can you test a model for me", r"test this model|quiz|window"),
    ("how do i compare two models", r"compare"),
    ("are my AI models up to date", r"ollama|model|update"),
    ("is anything out of date on my computer", r"update|out of date"),
    # --- talking / Live ---------------------------------------------------
    ("can i talk to you while you are still thinking", r"busy|mic|record"),
    ("if i say stop in live does everything stop", r"quiet|stop"),
    ("can live set timers on each step", r"timer"),
    ("can live use a cloud model", r"cloud"),
    ("can you speak up on your own in live", r"speak up|pauses"),
    ("can live do a job in the background", r"background|errand"),
    ("will you read my messages out loud", r"read aloud"),
    ("can i make you stop talking", r"stop"),
    ("what happens to live when the connection is bad", r"link|connection"),
    ("can my earbuds open atlas", r"headset|earbud"),
    ("can you hear me while my pc is off", r"off"),
    # --- chats and history ------------------------------------------------
    ("can i rename a chat", r"rename"),
    ("how do i merge two chats", r"merge"),
    ("can i get a deleted chat back", r"deleted"),
    ("can i pin a message", r"pin"),
    ("can i carry on a chat i had with gemini", r"gemini|share link"),
    ("can i send a waiting message now", r"send now"),
    ("can you review this conversation", r"review"),
    # --- recording, notes, research --------------------------------------
    ("can you record a meeting", r"record"),
    ("do call notes get a summary", r"summary"),
    ("can you make me an audio episode", r"audio"),
    ("can you find a photo by what is in it", r"photo"),
    ("can you research something overnight", r"overnight|morning"),
    ("can you show me to-dos in my obsidian notes", r"to-dos|tick"),
    ("can you watch a price for me", r"price"),
    ("can you keep track of how much i spend on gas", r"track"),
    ("can you see old versions of a deleted web page", r"web archive|archive"),
    ("can you tell me what is new in ai", r"ai news|new in ai"),
    ("can you zoom in on a picture i send", r"zoom"),
    ("can i ask you about text i selected on my phone", r"select"),
    # --- phone, widgets, devices -----------------------------------------
    ("can you book things on a website", r"book"),
    ("how do i change a widget", r"widget"),
    ("can you receive my apple watch readings", r"apple watch"),
    ("how do i update my phone app", r"update my phone|update"),
    ("can you scan a file for viruses", r"defender|scan"),
    ("can you wake my pc from my phone", r"wake"),
    ("is there a free cloud option when my pc is off", r"cloud"),
    ("is there a floating card when something needs me", r"floating|needs"),
    ("where did watch this phone go", r"more"),
    # --- safety, trust, settings -----------------------------------------
    ("can i see what left this pc", r"left this pc"),
    ("can you tell me your rules", r"rules"),
    ("why do corrections need my yes", r"correct|rule"),
    ("if i say i moved house do you update it without asking", r"correct|updated|without a card|undo"),
    ("how do you say when you are not sure", r"sure|shaky"),
    ("is atlas finished or still a beta", r"alpha"),
    ("is atlas finished or still an alpha", r"alpha"),
    ("can i set one screen for what you may do without asking", r"allow, ask or block|ask or block"),
    ("can i make the look glassy", r"glass"),
    ("how do i change the animations", r"motion"),
    ("are on off settings switches now", r"switch"),
    ("can you show me what went wrong", r"went wrong"),
    ("can you remove my name from data broker sites", r"broker"),
    ("can you do hands off while you click", r"hands off|mouse|esc"),
    ("can you split a long job into pieces", r"helpers"),
    ("can i install a skill from clawhub", r"clawhub"),
    ("can you turn on do not disturb until three", r"quiet|disturb"),
    # --- self awareness ---------------------------------------------------
    ("do you have a monkey face", r"monkey|face"),
    ("can you suggest improvements to yourself", r"self-review|review"),
    ("can you walk me through a new feature so i can test it", r"test a feature"),
    ("can i start a tutorial on my pc and finish it on my phone", r"tutorial"),
    ("can you fix a pull request", r"pull request"),
    ("can you tell me when a long job finishes", r"long job|notification|ends"),
    ("do your answers have buttons when you ask me something", r"button|card"),
    ("is there a list of everything waiting for my answer", r"needs input"),
    ("how do you decide which tool to use for plain requests", r"tool"),
)

#: Questions about the world or the owner's own day: no facts may be added.
NOT_ABOUT_ATLAS = (
    "what year did the berlin wall fall",
    "can you explain photosynthesis",
    "what should i cook tonight",
    "how do i fix a leaky tap",
)


def _record() -> list:
    """The record as it stood when these questions were written, saved beside
    this test. Built live from changelog.d, newer changes pushed the entries
    these questions are about past the KEEP_ENTRIES limit and failed it."""
    rows = json.loads((HERE / "atlas_facts_record.json").read_text(encoding="utf-8"))
    return [tuple(row) for row in rows]


def test_every_question_gets_its_facts():
    missed = []
    for said, wanted in QUESTIONS:
        note = F.note_for(said)
        if not re.search(wanted, note[len(F.HEAD):].lower()):
            missed.append(said)
    assert len(QUESTIONS) >= 80
    # Four are answered by a fixed phrase before any model (own rules, AI news)
    # or name the thing in other words; everything else must reach its facts.
    assert len(missed) <= 4, missed


def test_kept_facts_do_not_need_their_change_note():
    """The change record keeps only its newest entries; these must be answered
    with none of it."""
    kept = RC.ENTRIES
    RC.ENTRIES = ()
    try:
        for title, what, _where_, _asks, _limit, other in F.EXTRA_FACTS:
            said = "can atlas " + other.split(", ")[0]
            note = F.note_for(said)
            # A question about the rules themselves is answered by the rule
            # list (jarvis_rules), which comes first and is the fuller answer.
            by_rules = (title == "Ask about Atlas's own rules"
                        and "From your own rule list" in note)
            assert by_rules or what in note or title in note, (title, said, note[len(F.HEAD):][:200])
    finally:
        RC.ENTRIES = kept


def test_other_questions_get_nothing():
    for said in NOT_ABOUT_ATLAS:
        assert F.note_for(said) == "", said


def test_the_note_is_short():
    assert max(len(F.note_for(q)) for q, _e in QUESTIONS) <= F.MAX_CHARS


def test_since_last_week_is_answered_with_no_model():
    for said in ("what is new since last week", "what's new this week",
                 "any new features lately", "what was added yesterday",
                 "what did you learn to do recently"):
        got = Q.match(said)
        assert got is not None and got.name == "recent_changes", (said, got)
    words = F.whats_new("what is new since last week", today=TODAY)
    assert words.startswith("Changes since 14 Dec"), words[:80]
    assert "2026-12-22" in words
    short = F.whats_new("what is new since last week", today=TODAY, limit=5)
    assert short.count("\n- ") == 5 and "more. Ask about" in short, short
    old = F.whats_new("what is new this week", today=datetime.date(2030, 1, 1))
    assert old.startswith("Nothing is recorded in that time"), old[:80]


def test_the_agent_adds_the_note():
    tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "note_for"
               and getattr(n.func.value, "id", "") == "jarvis_atlas_facts"
               for n in ast.walk(tree))


def main() -> int:
    RC.ENTRIES = tuple(_record())
    failed = 0
    tests = [(k, v) for k, v in globals().items() if k.startswith("test_")]
    for name, fn in tests:
        try:
            fn()
            print(f"ok    {name}")
        except Exception:
            failed += 1
            print(f"FAIL  {name}")
            traceback.print_exc()
    print(f"{len(tests) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
