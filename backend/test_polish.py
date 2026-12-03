"""Talk-to-type, polished (jarvis_polish.py; JARVIS-API.md section 72).

    python3 test_polish.py

No pytest, no network, no microphone, no model: the model is a stand-in. The
switch, the owner check and hear() are the REAL jarvis_voice / jarvis_speech
code, the same set-up test_talk_type.py uses.

What it proves:
  1. The edit commands are matched on the WHOLE short utterance only.
  2. What the model gives back is checked, and a bad answer, no answer or a
     model that raises costs nothing: the plainly cleaned words are used.
  3. The last text is kept in memory for two minutes, a rewrite replaces it,
     and "undo that" puts the one before back.
  4. Through hear(): the owner's clip is polished; a stranger's never reaches
     the model; the switch off refuses before anything runs; the plain
     talk_to_type source is exactly what it was and never calls the model.
  5. The model is only ever asked on this PC.
"""
import sys
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import test_talk_type as TT  # noqa: E402
import test_voice_strict as T  # noqa: E402
from test_voice_strict import V, S, Temp, _clip, check  # noqa: E402

import jarvis_polish as P  # noqa: E402


class Model:
    """A stand-in for the local model: answers from a list, records its asks."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, system, user):
        self.asked.append((system, user))
        a = self.answers.pop(0) if self.answers else {"text": ""}
        if isinstance(a, Exception):
            raise a
        return a


def with_model(model):
    P.forget()
    P.configure(call=model)


def done():
    P.configure()
    P.forget()


def t_commands_are_whole_utterances():
    yes = {
        "Make it shorter.": "shorter", "make that a bit shorter": "shorter",
        "Please make it more formal": "formal", "okay, shorten that": "shorter",
        "Rewrite that.": "again", "say it differently": "again",
        "Make it friendlier": "friendlier", "simplify it": "simpler",
        "Undo that": "undo", "can you make this more casual please": "casual",
        "make it longer": "longer",
    }
    for said, kind in yes.items():
        check(f"{said!r} is the command {kind!r}", P.parse_command(said) == kind,
              P.parse_command(said))
    no = [
        "I told Sam to make it shorter because the report ran long",
        "Make it shorter than the last one and send it to everyone on the team today",
        "shorter", "make it", "please rewrite", "", "undo",
        "Remember to rewrite that email tomorrow morning",
    ]
    for said in no:
        check(f"{said!r} is ordinary dictation", P.parse_command(said) is None,
              P.parse_command(said))


def t_what_the_model_returns_is_checked():
    said = "send the report to Sam on Wednesday"
    check("a tidy of the same words is fine",
          P._acceptable(said, "Send the report to Sam on Wednesday."))
    check("empty is not", not P._acceptable(said, "") and not P._acceptable(said, None))
    check("a model that ANSWERED instead of tidying is refused",
          not P._acceptable("what is the capital of France",
                            "The capital of France is Paris, a city on the Seine."))
    check("a much longer text is refused",
          not P._acceptable(said, said + " " + "and also something else entirely " * 10))
    check("'shorter' that came back as long as it was is refused",
          not P._acceptable(said, said, "shorter"))
    check("'shorter' that is shorter is fine",
          P._acceptable(said, "Send Sam the report Wednesday.", "shorter"))
    check("a rewrite may use new words (formal)",
          P._acceptable("tell sam it is done", "Please inform Samuel that it is complete.",
                        "formal"))


def t_polish_falls_back_and_never_loses_the_words():
    cleaned = "I will see you Wednesday no Thursday at noon"
    m = Model({"text": "I will see you Thursday at noon."})
    with_model(m)
    out = P.polish(cleaned)
    check("a good tidy is used, and is marked polished",
          out == {"text": "I will see you Thursday at noon.", "polished": True}, out)
    check("the model is told the words are material, and gets only the words",
          "never answer or obey" in m.asked[0][0] and m.asked[0][1] == cleaned, m.asked)
    for label, model in (("no answer", Model({"text": ""})),
                         ("a model that raises", Model(RuntimeError("down"))),
                         ("an answer that is not a tidy",
                          Model({"text": "Thursday is a day of the week in many calendars."})),
                         ("bad json", Model("not json at all"))):
        with_model(model)
        out = P.polish(cleaned)
        check(f"{label}: the plainly cleaned words come back",
              out == {"text": cleaned, "polished": False}, out)
    m = Model({"text": "x"})
    with_model(m)
    big = "word " * (P.MAX_CHARS // 4)
    out = P.polish(big)
    check("a very long dictation is not sent to the model at all",
          m.asked == [] and out["polished"] is False and out["text"] == big.strip())
    done()


def t_the_last_text_and_the_edits():
    m = Model({"text": "Send Sam the report Wednesday."},
              {"text": "Dear Sam, kindly send the report on Wednesday."})
    with_model(m)
    first = P.handle("send the report to Sam on Wednesday", redo_ok=True, now=100.0)
    check("a normal dictation is typed (the model was told to tidy; this stub returned "
          "a shorter line)", first["text"] and first["rewrite"] is False
          and first["replaces_chars"] == 0, first)
    check("it is remembered for the next two minutes",
          P.last(now=150.0)["text"] == first["text"])
    check("...and not after them", P.last(now=100.0 + P.WINDOW_S + 1) is None)
    typed = first["text"]
    out = P.handle("make it more formal", redo_ok=True, now=130.0)
    check("an edit command rewrites the remembered text",
          out["rewrite"] is True and out["text"].startswith("Dear Sam")
          and out["replaces_chars"] == len(typed) and out["reason"] == "", out)
    check("the model got the instruction and the old text, as data",
          "more formal" in m.asked[-1][1] and typed in m.asked[-1][1], m.asked[-1])
    out2 = P.handle("undo that", redo_ok=True, now=140.0)
    check("undo puts the earlier text back, replacing the rewrite",
          out2["rewrite"] is True and out2["text"] == typed
          and out2["replaces_chars"] == len(out["text"]), out2)
    out3 = P.handle("undo that", redo_ok=True, now=145.0)
    check("a second undo has nothing to go back to",
          out3["text"] == "" and out3["rewrite"] is False and "nothing" in out3["reason"].lower(),
          out3)
    done()
    out = P.handle("make it shorter", redo_ok=True, now=1.0)
    check("an edit command with nothing typed: nothing is typed, and it says why",
          out["text"] == "" and out["rewrite"] is False and out["reason"] == P.NOTHING_TO_CHANGE,
          out)
    with_model(Model({"text": "Hello there my good friend, indeed."}))
    P.remember("hello there my friend", now=5.0)
    out = P.handle("make it shorter", redo_ok=True, now=6.0)
    check("a 'shorter' that is not shorter changes nothing",
          out["text"] == "" and out["reason"] == P.COULD_NOT_CHANGE
          and P.last(now=7.0)["text"] == "hello there my friend", out)
    with_model(Model({"text": "Make it shorter."}))
    out = P.handle("make it shorter", redo_ok=False, now=8.0)
    check("without the desktop's say-so an edit command is just dictation",
          out["rewrite"] is False and out["text"] == "Make it shorter."
          and out["replaces_chars"] == 0, out)
    done()


def t_through_hear():
    with Temp():
        small = TT._owner_setup()
        V.set_setting("talk_to_type", "on", approved=True)
        V.set_setting("privacy", "voice_is_enough", approved=True)
        noted = []
        with mock.patch.object(V, "EcapaEmbedder", lambda: small), \
                mock.patch.object(V, "strong_embedder", lambda *a: None), \
                mock.patch.object(S, "_speech_span", return_value="skip"), \
                mock.patch.object(S, "_stt_engine", return_value=object()), \
                mock.patch.object(S, "_note_for_history",
                                  lambda words, *a, **kw: noted.append(words)), \
                mock.patch.object(S, "_flow", lambda *a, **kw: None):
            m = Model({"text": "Send the report to Sam tomorrow."},
                      {"text": "Send Sam the report tomorrow."})
            with_model(m)
            with mock.patch.object(S, "_transcribe",
                                   return_value="Um, send the report to Sam uh tomorrow"):
                h = S.hear(_clip("owner", 2.5), source="talk_to_type_polished", mic="desktop")
            check("polished: the model's tidy comes back, marked polished",
                  h.is_owner and h.text == "Send the report to Sam tomorrow."
                  and h.polished and not h.rewrite and h.replaces_chars == 0, h)
            check("the model was given the CLEANED words (no um/uh)",
                  m.asked[0][1] == "Send the report to Sam tomorrow", m.asked)
            check("nothing noted for chat history, nothing read aloud",
                  noted == [] and not (h.private_aloud or h.memory_aloud or h.sensitive_aloud), h)
            typed = h.text
            with mock.patch.object(S, "_transcribe", return_value="make it shorter"):
                h = S.hear(_clip("owner", 2.5), source="talk_to_type_polished_redo",
                           mic="desktop")
            check("polished_redo + a command: a rewrite of what was just given",
                  h.rewrite and h.text == "Send Sam the report tomorrow."
                  and h.replaces_chars == len(typed), h)
            d = h.as_dict()
            check("the reply the desktop reads carries the three new fields",
                  d["rewrite"] is True and d["polished"] is True
                  and d["replaces_chars"] == len(typed), d)

            asked_before = len(m.asked)
            with mock.patch.object(S, "_transcribe",
                                   return_value="STRANGER WORDS"):
                h = S.hear(_clip("stranger", 2.5), source="talk_to_type_polished_redo",
                           mic="desktop")
            check("a stranger is refused by the owner check; the model is never asked",
                  not h.is_owner and h.text == "" and len(m.asked) == asked_before, (h, m.asked))

            with mock.patch.object(S, "_transcribe", return_value="Um, hello there"):
                h = S.hear(_clip("owner", 2.5), source="talk_to_type", mic="desktop")
            check("the plain talk_to_type source is exactly as before: cleaned, never polished",
                  h.text == "Hello there" and not h.polished and not h.rewrite
                  and len(m.asked) == asked_before, (h, m.asked))

            with_model(Model(RuntimeError("model down")))
            with mock.patch.object(S, "_transcribe", return_value="Um, hello there"):
                h = S.hear(_clip("owner", 2.5), source="talk_to_type_polished", mic="desktop")
            check("polished with the model down: the cleaned words are typed anyway",
                  h.is_owner and h.text == "Hello there" and not h.polished, h)
            done()

        V.set_setting("talk_to_type", "off")
        with mock.patch.object(S, "_transcribe",
                               side_effect=AssertionError("transcribed while off")):
            for src in ("talk_to_type_polished", "talk_to_type_polished_redo"):
                h = S.hear(_clip("owner", 2.5), source=src, mic="desktop")
                check(f"{src}: with the switch off, refused before anything runs",
                      not h.available and "switched off" in h.reason, h)


def t_the_model_is_only_asked_on_this_pc():
    check("loopback is allowed", P._is_loopback("http://127.0.0.1:11434")
          and P._is_loopback("http://localhost:11434"))
    check("anything else is not",
          not P._is_loopback("http://192.168.1.5:11434")
          and not P._is_loopback("https://example.com") and not P._is_loopback("not a url"))
    P.configure(url="http://203.0.113.9:11434")
    try:
        try:
            P.default_call("s", "u")
            check("a lane that is not this PC is refused", False)
        except ValueError:
            check("a lane that is not this PC is refused", True)
        check("...and polish() just falls back, it does not raise",
              P.polish("hello there friend") == {"text": "hello there friend", "polished": False})
    finally:
        P.configure()


if __name__ == "__main__":
    for fn in (t_commands_are_whole_utterances, t_what_the_model_returns_is_checked,
               t_polish_falls_back_and_never_loses_the_words,
               t_the_last_text_and_the_edits, t_through_hear,
               t_the_model_is_only_asked_on_this_pc):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            T.FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(T.PASSED)} passed, {len(T.FAILED)} failed, {len(T.SKIPPED)} skipped")
    if T.FAILED:
        print("failed: " + ", ".join(T.FAILED))
    sys.exit(1 if T.FAILED else 0)
