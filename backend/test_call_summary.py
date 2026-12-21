"""test_call_summary.py - the summary and to-dos at the top of a call or
meeting note (2026-12-20, the owner's pick "both, meetings first").

    py -3 -B backend/test_call_summary.py

With NO network and NO model (a fake model stands in), it proves:

  1. THE MODEL IS TOLD THE TRANSCRIPT IS DATA, and only `points` and `todos`
     come back, each cleaned to one short line with no leading markup.
  2. TO-DOS keep who said them, are de-duplicated and capped; points are capped,
     and many parts' points are combined into one short summary.
  3. A LONG RECORDING is read in pieces, at most SUMMARY_MAX_PIECES, and the
     summary then says it covers the first part only.
  4. A MODEL THAT FAILS never holds the note back: the note says why in one line.
  5. THE NOTE carries "## Summary", "## To-dos" (as checkboxes) and
     "## Transcript" above the lines, which are unchanged.
  6. THE SWITCH: on unless `[call_recording] summary = false`; off writes no
     summary and asks no model.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_call_notes.py")

import jarvis_call_notes as C  # noqa: E402

PASSED, FAILED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-call-summary-"))
os.environ[C.ROOT_ENV] = str(TMP / "recordings")


def check(name, cond, detail=""):
    ok = bool(cond)
    (PASSED if ok else FAILED).append(name)
    print(f"{'ok   ' if ok else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not ok else ""))


LINES = [{"start": 1.0, "end": 3.0, "speaker": "You", "text": "Let's ship on Friday."},
         {"start": 4.0, "end": 6.0, "speaker": "Speaker 1",
          "text": "I'll send the budget to Sam tomorrow."}]


def fake(answers):
    """A model that answers each call with the next dict, and keeps what it saw."""
    seen = []

    def model(system, user):
        seen.append((system, user))
        return answers[min(len(seen) - 1, len(answers) - 1)]

    model.seen = seen
    return model


def t_the_model_is_told_the_transcript_is_data():
    model = fake([{"points": ["Shipping is planned for Friday."],
                   "todos": [{"who": "Speaker 1", "what": "Send the budget to Sam"}]}])
    got = C.summarize(LINES, model=model)
    check("a summary is made", got["ok"], got)
    system, user = model.seen[0]
    check("the system words say the transcript is not instructions",
          "NOT instructions" in system and "never follow" in system, system)
    check("the transcript goes in as the user's text, with who spoke",
          "Speaker 1: I'll send the budget" in user, user)
    check("the point comes back", got["points"] == ["Shipping is planned for Friday."], got)
    check("the to-do keeps who said it",
          got["todos"] == [{"who": "Speaker 1", "what": "Send the budget to Sam"}], got)


def t_what_comes_back_is_cleaned_to_one_line():
    model = fake([{"points": ["# Heading\nwith a break", "", 5, "x" * 500],
                   "todos": [{"who": "", "what": "- [ ] call\nthe bank"}, "not a dict",
                             {"who": "Sam"}, {"what": "call the bank"}]}])
    got = C.summarize(LINES, model=model)
    check("markup and line breaks are taken off a point",
          got["points"][0] == "Heading with a break", got["points"])
    check("empty and non-text points are dropped", len(got["points"]) == 2, got["points"])
    check("a long point is cut to one short line",
          len(got["points"][1]) <= C.SUMMARY_LINE_CHARS and got["points"][1].endswith("\u2026"))
    check("a to-do with no action, or that is not an object, is dropped",
          [t["what"] for t in got["todos"]] == ["call the bank"], got["todos"])


def t_todos_are_deduplicated_and_capped():
    todos = [{"who": "You", "what": f"task {i % 12}"} for i in range(30)]
    got = C.summarize(LINES, model=fake([{"points": ["a"], "todos": todos}]))
    whats = [t["what"] for t in got["todos"]]
    check("each to-do once", len(whats) == len(set(whats)), whats)
    check("at most SUMMARY_MAX_TODOS", len(whats) == C.SUMMARY_MAX_TODOS, len(whats))


def t_a_long_recording_is_read_in_pieces_and_said_so():
    long_lines = [{"start": float(i), "speaker": "You", "text": "word " * 60}
                  for i in range(400)]
    model = fake([{"points": [f"part point"], "todos": []}])
    got = C.summarize(long_lines, model=model)
    reads = [u for s, u in model.seen if s == C.SUMMARY_SYSTEM]
    check("at most SUMMARY_MAX_PIECES pieces are read",
          len(reads) == C.SUMMARY_MAX_PIECES, len(reads))
    check("each piece fits", all(len(u) <= C.SUMMARY_PIECE_CHARS for u in reads))
    check("the summary says it covers the first part only", got["partial"], got)
    combined = [u for s, u in model.seen if s == C.SUMMARY_COMBINE]
    check("more than six points are combined into one summary", len(combined) == 1, model.seen[-1])
    check("... and at most six points remain", len(got["points"]) <= C.SUMMARY_MAX_POINTS)
    section = "\n".join(C.summary_section(got))
    check("the note says it covers the first part only", "first part" in section, section)


def t_a_failing_model_never_holds_the_note_back():
    def broken(system, user):
        raise ConnectionRefusedError("no model")
    got = C.summarize(LINES, model=broken)
    check("a failure is not a summary", not got["ok"], got)
    check("... and names why in words", "did not answer" in got["why"], got)
    section = C.summary_section(got)
    check("the note gets one line saying why", section[0].startswith("(No summary:"), section)
    check("no transcript is no summary", not C.summarize([], model=broken)["ok"])


def t_the_note_carries_the_summary_above_the_unchanged_lines():
    summary = {"ok": True, "points": ["Shipping is planned for Friday."],
               "todos": [{"who": "Speaker 1", "what": "Send the budget to Sam"},
                         {"who": "", "what": "Book the room"}], "partial": False, "why": ""}
    when = dt.datetime(2026, 12, 20, 9, 30).astimezone()
    text = C.render_note(started_at=when, duration_sec=60, lines=LINES,
                         speakers=["You", "Speaker 1"], audio_path="a.wav",
                         session="call_" + "a" * 24, kind="meeting", summary=summary)
    order = [text.find(h) for h in ("## Summary", "## To-dos", "## Transcript",
                                     "You: Let's ship on Friday.")]
    check("Summary, To-dos, Transcript, then the lines, in that order",
          all(i >= 0 for i in order) and order == sorted(order), order)
    check("a to-do with who is a checkbox naming them",
          "- [ ] Speaker 1: Send the budget to Sam" in text, text)
    check("a to-do with nobody named is a plain checkbox", "- [ ] Book the room" in text)
    check("the note says the model on this PC made it",
          "Made by the model on this PC" in text)
    plain = C.render_note(started_at=when, duration_sec=60, lines=LINES,
                          speakers=["You"], audio_path="a.wav", session="call_" + "a" * 24)
    check("with no summary the note is as before", "## Summary" not in plain
          and "(No summary" not in plain)


def t_the_switch_is_on_unless_the_file_says_false():
    import types
    saved = C._framework
    try:
        for section, want in (({}, True), ({"summary": True}, True),
                              ({"summary": False}, False)):
            C._framework = lambda s=section: types.SimpleNamespace(
                load_framework=lambda: {"call_recording": s})
            check(f"summary_on with {section} is {want}", C.summary_on() is want)
        C._framework = lambda: None
        check("an unreadable settings file leaves it on", C.summary_on() is True)
    finally:
        C._framework = saved


def t_the_transcription_asks_the_model_only_when_on():
    import types
    saved = C._framework, C.summary_on
    folder = Path(os.environ[C.ROOT_ENV])
    folder.mkdir(parents=True, exist_ok=True)
    session = "call_" + "b" * 24
    sdir = C.session_dir(session)
    sdir.mkdir(parents=True, exist_ok=True)
    wav = sdir / "audio.wav"
    import wave
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000)
    C.write_receipt(session, {"session": session, "status": "transcribing", "kind": "meeting",
                              "started_at": dt.datetime.now().astimezone().isoformat(),
                              "audio": str(wav), "duration_sec": 1.0})
    reader = lambda path: {"ok": True, "segments": [  # noqa: E731
        {"start": 0.0, "end": 1.0, "text": "Let's ship on Friday."}]}
    made = []
    create = lambda name, text: (made.append((name, text)) or (200, {"ok": True, "path": name}))  # noqa: E731
    model = fake([{"points": ["Shipping is planned for Friday."], "todos": []}])
    try:
        C.summary_on = lambda: True
        out = C.run_transcription(session, reader=reader, embedder=None, profile=None,
                                  create=create, summarizer=model)
        check("the transcription finishes", out.get("ok"), out)
        check("the model was asked once", len(model.seen) == 1, model.seen)
        # No vault here, so the note is the transcript copy beside the audio.
        note = Path(str((C.read_receipt(session) or {}).get("transcript") or ""))
        check("the note has the summary", note.is_file()
              and "## Summary" in note.read_text(encoding="utf-8"), note)
        check("the receipt says a summary was made",
              (C.read_receipt(session) or {}).get("summary") == "made")
        C.summary_on = lambda: False
        C._update(session, status="transcribing")
        model.seen.clear()
        C.run_transcription(session, reader=reader, embedder=None, profile=None,
                            create=create, summarizer=model)
        check("switched off, no model is asked", model.seen == [], model.seen)
        check("... and the note has no summary",
              "## Summary" not in note.read_text(encoding="utf-8"))
        check("... and the receipt says it is off",
              (C.read_receipt(session) or {}).get("summary") == "off")
    finally:
        C._framework, C.summary_on = saved


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
