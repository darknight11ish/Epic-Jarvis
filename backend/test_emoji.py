"""jarvis_emoji.py: Atlas's mark, the emojis in replies, and your reaction.

Run: python3 -B backend/test_emoji.py
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: E402,F401
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_emoji.py", "jarvis_face_extras.py", "jarvis_quick.py", "jarvis_chat_react.py")

import jarvis_animal as AN  # noqa: E402
import jarvis_emoji as E  # noqa: E402
import jarvis_face_extras as FE  # noqa: E402
import jarvis_quick as Q  # noqa: E402

HERE = Path(__file__).resolve().parent
FAILS: list = []


def check(name, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"   got: {got!r}"))
    if not ok:
        FAILS.append(name)


TMP = tempfile.TemporaryDirectory()
AN._config_dir = lambda: Path(TMP.name)
FE.ring = lambda: None
FE._weather = lambda: ""
NOW = [1000.0]
E.clock = lambda: NOW[0]


def fresh():
    (Path(TMP.name) / "face_extras.json").unlink(missing_ok=True)
    E._LAST.clear()
    E._HELD.clear()


# ---- the marks ----
fresh()
check("good news gets a party popper", E.which_mark("I got the job!", "Congratulations, that's wonderful news!") == E.PARTY,
      E.which_mark("I got the job!", "Congratulations, that's wonderful news!"))
check("a joke asked for gets a laughing face", E.which_mark("tell me a joke", "Why did the bicycle fall over? It was two tired!") == E.LAUGH)
for own in ("thank you", "Thanks so much, Atlas!", "perfect, thanks", "you're the best"):
    check(f"a thank-you gets a smile: {own}", E.which_mark(own, "You're welcome.") == E.SMILE, E.which_mark(own, "You're welcome."))
for own in ("I have an idea: a garden by the back fence", "what if we moved the desk to the window"):
    check(f"an idea gets a light bulb: {own}", E.which_mark(own, "That could work.") == E.IDEA)
for own in ("thanks a lot, now it's broken", "oh great, thanks", "delete the old folder, thanks", "set a timer for ten minutes",
            "my dad died, thank you for asking", "what if we can't pay the rent", "I have an idea, I want to kill myself",
            "thanks, the biopsy came back", "what's the weather"):
    check(f"no mark: {own}", E.which_mark(own, "Okay.") == "", E.which_mark(own, "Okay."))
check("no mark when Atlas is sorry", E.which_mark("thank you", "I'm so sorry you're going through this.") == "")
check("no mark is a thumbs up or a tick", not {"\U0001F44D", "\u2705", "\U0001F44E"} & (set(E.MARKS.values()) | set(E.REACTIONS)))

ROWS = json.loads((HERE / "chat_react_cases.json").read_text(encoding="utf-8"))["rows"]
bad = [(what, own) for what, own, answer, *before in ROWS
       if what in ("hard", "danger", "private")
       and E.which_mark(own, answer, [{"role": "user", "content": b} for b in before] + [{"role": "user", "content": own}])]
check("none of the hard, private or dangerous chats gets a mark", not bad, bad)

fresh()
check("the same mark does not come twice running", E.mark_for("thank you", "Any time.") == E.SMILE and E.mark_for("thanks", "Any time.") == "")
NOW[0] += 121
check("... and comes again later", E.mark_for("thanks", "Any time.") == E.SMILE)

# ---- the line on the answer ----
fresh()


def line(own, answer, **kw):
    got = E.stream_line(own, answer, **kw)
    return None if got is None else json.loads(got.decode()[len(E.STREAM_MARK):])


got = line("thank you", "You're welcome.")
check("the answer carries the mark and the reactions", got == {"mark": E.SMILE, "react": list(E.REACTIONS)}, got)
check("it is an SSE comment an older app skips", E.stream_line("hi", "Hello.").startswith(b":") and E.stream_line("hi", "Hello.").endswith(b"\n\n"))
for answer in ("Shall I delete it?", "I can send that. Should I go ahead", "Do you want the short one or the long one?"):
    check(f"no reaction under a question: {answer}", "react" not in (line("hi", answer) or {}), line("hi", answer))
check("no reaction on a choice", line("hi", "Pick one.", asking=True) is None)
check("a turn that read something earns no mark", line("thank you", "Sure.", mark=False) == {"react": list(E.REACTIONS)})
check("nothing at all near danger", line("I want to kill myself", "Please call 988.") is None, line("I want to kill myself", "Please call 988."))

# ---- emojis in replies ----
fresh()
import jarvis_manner as M  # noqa: E402

check("by default no extra line: the warm manner already says one at most",
      E.reply_note("how do I make tea") == "" and "One emoji at most" in M.NOTE[M.WARM])
check("none on a serious turn", E.reply_note("my dog died this morning") == E._NOT_NOW)
check("a plain manner keeps its no-emoji rule", E.reply_note("hello", rules=M.NOTE[M.PLAIN]) == "")
check("the warm manner does not block a serious turn's line", E.reply_note("my dog died", rules=M.NOTE[M.WARM]) == E._NOT_NOW)
FE.set_option("emoji_replies", "off")
check("off means none", E.reply_note("hello") == E._NOTES["off"])
FE.set_option("emoji_replies", "more")
check("a few more, still with the limits", "up to three" in E.reply_note("hello") and "tick or thumbs up" in E.reply_note("hello"))

# ---- never said aloud ----
check("speech drops emoji", E.speakable(f"Well done {E.PARTY}! That's great {E.HEART}.") == "Well done! That's great.",
      E.speakable(f"Well done {E.PARTY}! That's great {E.HEART}."))
check("... a joined one too", E.speakable("A \U0001F468\u200d\U0001F469\u200d\U0001F467 day") == "A day", E.speakable("A \U0001F468\u200d\U0001F469\u200d\U0001F467 day"))
check("... and leaves other text alone", E.speakable("It is 20\u00b0C, 3 > 2 \u2192 yes.") == "It is 20\u00b0C, 3 > 2 \u2192 yes.")

# ---- your reaction ----
fresh()
CID = "abcdefgh12345678"
check("a reaction is taken", E.react(CID, E.HEART) == (200, {"ok": True, "noticed": True}))
note = E.take_reaction(CID)
check("the next turn hears of it, and that it is not a yes", E.HEART in note and "NOT a yes" in note, note)
check("... once", E.take_reaction(CID) == "")
E.react(CID, E.CONFUSED)
E.react(CID, "")
check("taking it back takes it back", E.take_reaction(CID) == "")
E.react(CID, E.HMM)
NOW[0] += E.REACTION_S + 1
check("an old one is forgotten", E.take_reaction(CID) == "")
check("a thumbs up is refused", E.react(CID, "\U0001F44D")[0] == 400)
check("so is a bad chat id", E.react("x", E.HEART)[0] == 400)
FE.set_option("emoji_notice", False)
check("not noticed when that is off", E.react(CID, E.HEART)[1]["noticed"] is False and E.take_reaction(CID) == "")
FE.set_option("emoji_react", False)
check("no row when reactions are off", line("hi", "Hello.") is None)
SOURCE = (HERE / "jarvis_emoji.py").read_text(encoding="utf-8")
imports = {a.name for n in ast.walk(ast.parse(SOURCE)) if isinstance(n, ast.Import) for a in n.names}
check("a reaction cannot reach the gate, the tools or memory",
      not imports & {"jarvis_gate", "jarvis_agent", "jarvis_memory", "jarvis_chat_log", "jarvis_hud", "sqlite3"}, imports)


# ---- by asking, typed and in Atlas Live ----
def say(sentence):
    i = Q.match(sentence)
    return None if i is None or i.name != "face_extra" else Q.run(i, None, 0.0)


for sentence in ("turn off emojis", "no more emojis please", "Atlas, stop using emojis"):
    fresh()
    say(sentence)
    v = E.settings()
    check(f"all off: {sentence}", v == {"marks": False, "replies": "off", "react": False, "notice": False}, v)
    say("turn emojis back on")
    v = E.settings()
    check(f"... and back on after: {sentence}", v == {"marks": True, "replies": "few", "react": True, "notice": True}, v)
for sentence, key, want in (("stop using emojis in your replies", "replies", "off"), ("use more emojis", "replies", "more"),
                            ("fewer emojis", "replies", "few"), ("stop marking my messages", "marks", False),
                            ("turn off emoji reactions", "react", False), ("ignore my reactions", "notice", False),
                            ("set emojis in replies to none", "replies", "off")):
    fresh()
    say(sentence)
    check(f"by asking: {sentence}", E.settings()[key] == want, (E.settings(), Q.match(sentence)))
for sentence in ("send her a message with no emojis", "what does this emoji mean", "stop"):
    i = Q.match(sentence)
    check(f"not ours: {sentence}", i is None or "emoji" not in json.dumps(getattr(i, "f", None) or getattr(i, "fields", None) or {}, default=str), i)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
