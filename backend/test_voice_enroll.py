""""Train my voice": POST /api/voice/enroll stages clips and raises ONE card.

    python3 test_voice_enroll.py

Since 2026-10-19 the same route also CLEARS the saved training with ONE card
({"mode": "clear"}), deleting nothing until that card is approved.

No pytest, no network, no microphone. Clips are synthesised WAVs. The gate
is a stand-in that answers the way jarvis_gate.check() does (a Verdict with
allowed / tier / outcome / request_id); the enrolment is the REAL
jarvis_voice.enroll() writing a real profile into a temp folder.

What it proves:
  1. Staging never enrols - with the card still unanswered, no profile
     exists and enroll() was never called.
  2. Approving enrols, from the staged clips, and then the clips are gone.
  3. Denying, a timeout, a refusal, or a verdict at the wrong tier: nothing
     is enrolled and the clips are gone.
  4. The limits: clip count, length, format, silence, base64, JSON - each a
     400 with a sentence naming the clip.
  5. One at a time: a second training while a card waits is a 409.
  6. Nothing logs audio or tokens: the audit lines, the card's text and
     detail, stdout/stderr, and the module's own source are checked.
  7. The real enrolment path picks the embedder hear() picks, and still
     works with a jarvis_voice.py from before `sample_rate` existed.
  8. With a real sherpa-onnx speaker model (JARVIS_TEST_SPEAKER_MODEL, only
     where one is available): status, enrolment and hear() all use it.
  9. voice-enroll.patch applies to what voice-503 and appearance wrote, and leaves
     test_voice_503.py's four _no_speech call sites at four.
 10. The patched jarvis_hud.py - only where it exists (the owner's PC).
 11. One voice print per microphone (2026-09-24): each trains its own, the
     old single print keeps working for both until the phone trains again,
     and each checks against its own first.
 12. "Someone else": scored and dropped, no card, nothing changed; a
     suggestion only when the owner's own clips all beat theirs.
 13. The threshold card: nothing changes until it is approved, and only
     for the microphone it names.
 14. Clearing the saved voice training (2026-10-19): ONE card of action
     change_own_config, nothing deleted until it is approved, and denied /
     timed out / refused / any tier but "ask" deletes nothing. The exact
     deletion set (per-microphone prints, "hey Jarvis" verifiers, the
     live-adaptation store and a half-written copy) and what it deliberately
     leaves alone (custom speaking voices, chat history, phone pairing, voice
     settings, synthetic self-test clips). One card at a time; a file that
     cannot be deleted is NOT reported as cleared; with nothing saved no card
     is raised; and afterwards the PC is really untrained - status,
     find_profile and verify all say so - until the owner trains again.
"""
import array
import ast
import base64
import contextlib
import io
import json
import math
import sys
import tempfile
import threading
import traceback
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, missing, explain, require_shipped  # noqa: E402

# jarvis_voice_enroll.py is OURS; jarvis_voice.py is a rebuilt module. This
# folder and rebuilt/ first, so a stale copy elsewhere cannot shadow them.
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))
require_shipped("jarvis_voice_enroll.py")
import jarvis_voice_enroll as E  # noqa: E402
import jarvis_voice as V  # noqa: E402
import _skeleton  # noqa: E402
from _voice_test import semantic_voice  # noqa: E402
from _voice_test import no_voice_models  # noqa: E402
import os
os.environ.setdefault("JARVIS_TEST_UNSEALED_FIXTURES", "1")

SRC = BACKEND / "jarvis_hud.py"
FAILED, PASSED = [], []
SKIPPED = []


def _block(text, marker):
    """The statement `marker` opens, read off the tree, not off an offset."""
    off = text.find(marker)
    if off < 0:
        return ""
    line = text.count("\n", 0, off) + 1
    best = None
    for n in ast.walk(ast.parse(text)):
        if not isinstance(n, ast.stmt):
            continue
        end = n.end_lineno or n.lineno
        if not (n.lineno <= line <= end):
            continue
        if best is None or (n.lineno, -end) > (best.lineno,
                                               -(best.end_lineno or best.lineno)):
            best = n
    return (ast.get_source_segment(text, best) or "") if best is not None else ""

# Every enrolment here, real or fake, lands in a temporary folder. Approving
# a card also rebuilds (or deletes) the "hey Jarvis" verifier that sits
# beside the voice print, and this suite, run on the owner's PC, must never
# touch theirs.
V.PROFILE_PATH = Path(tempfile.mkdtemp(prefix="jarvis-enrol-suite-")) / "owner.json"
TOKEN = "tok_SECRET_do_not_log_4471"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


# ---------------------------------------------------------------- helpers --

def wav(seconds=2.0, freq=180.0, rate=16000, chans=1, width=2, amp=0.4) -> bytes:
    n = int(seconds * rate)
    # A voice-ish signal: a fundamental plus two harmonics, slowly wobbling,
    # so the spectral fallback has something to embed.
    s = array.array("h", [
        int(amp * 32767 * (0.6 * math.sin(2 * math.pi * freq * i / rate)
                           + 0.3 * math.sin(2 * math.pi * 2 * freq * i / rate)
                           + 0.1 * math.sin(2 * math.pi * 3 * freq * i / rate))
            * (0.8 + 0.2 * math.sin(2 * math.pi * 3 * i / rate)))
        for i in range(n)])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(chans)
        w.setsampwidth(width)
        w.setframerate(rate)
        if width == 2:
            data = s.tobytes()
            if chans == 2:
                data = b"".join(data[i:i + 2] * 2 for i in range(0, len(data), 2))
            w.writeframes(data)
        else:
            w.writeframes(bytes(n * width * chans))
    return buf.getvalue()


def body(clips) -> bytes:
    return json.dumps({"clips": [base64.b64encode(c).decode() for c in clips]}).encode()


def five():
    return [wav(2.0 + i * 0.3, 170 + i * 3) for i in range(5)]


class Verdict:
    def __init__(self, allowed, tier="ask", outcome=None, rid="req-1", reason=""):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.request_id, self.reason = rid, reason


class Gate:
    """Answers like jarvis_gate.check(). Records what the card carried."""

    def __init__(self, verdict):
        self.verdict, self.calls = verdict, []

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        return self.verdict


class HeldGate(Gate):
    """A card nobody has answered yet: blocks until released."""

    def __init__(self, verdict):
        super().__init__(verdict)
        self.release = threading.Event()
        self.asked = threading.Event()

    def __call__(self, action, detail, prompt):
        self.calls.append((action, detail, prompt))
        self.asked.set()
        self.release.wait(10)
        return self.verdict


class Enrol:
    """The real jarvis_voice.enroll(), into a temp profile, counted."""

    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix="jarvis-enrol-")) / "owner.json"
        self.calls = 0
        self.seen = []

    def __call__(self, clips):
        self.calls += 1
        self.seen = [len(c) for c in clips]
        return V.enroll(clips, embedder=V.Embedder(), path=self.path, sample_rate=16000)


def run_sync(fn):
    fn()


def ask(_action):
    return "ask"


@contextlib.contextmanager
def audited():
    lines = []
    keep = E._audit
    E._audit = lambda event, detail: lines.append((event, json.dumps(detail)))
    try:
        yield lines
    finally:
        E._audit = keep


def fresh():
    E._reset_for_tests()


# ------------------------------------------------------------------ tests --

def t_staging_never_enrols():
    fresh()
    gate, enrol = HeldGate(Verdict(True, outcome="approved")), Enrol()
    code, out = E.stage(body(five()), gate=gate, tier_of=ask, enroll=enrol)
    check("staging answers 202", code == 202, f"{code} {out}")
    check("and says a card is waiting", out.get("pending") is True and out.get("clips") == 5, f"{out}")
    check("the card was raised", gate.asked.wait(5))
    check("with the change_own_config action", gate.calls and gate.calls[0][0] == "change_own_config")
    st = E.state()
    check("status shows it pending", st["pending"] is True and st["clips"] == 5, f"{st}")
    check("NOTHING enrolled while the card waits", enrol.calls == 0 and not enrol.path.exists())
    gate.verdict = Verdict(False, outcome="denied")
    gate.release.set()
    for _ in range(100):
        if not E.state()["pending"]:
            break
        threading.Event().wait(0.05)
    check("a denial after waiting still enrols nothing", enrol.calls == 0 and not enrol.path.exists())


def t_approve_enrols_and_drops_the_clips():
    fresh()
    gate, enrol = Gate(Verdict(True, outcome="approved")), Enrol()
    captured = {}
    real_decide = E._decide

    def spy(pid, **kw):
        captured["list"] = E._PENDING["clips"]      # the staged list object itself
        return real_decide(pid, **kw)
    E._decide = spy
    try:
        with audited() as lines:
            code, out = E.stage(body(five()), gate=gate, tier_of=ask, enroll=enrol,
                                spawn=run_sync)
    finally:
        E._decide = real_decide
    check("202", code == 202, f"{code} {out}")
    check("enroll ran once, on the five staged clips", enrol.calls == 1 and len(enrol.seen) == 5,
          f"{enrol.calls} {enrol.seen}")
    check("a real profile was written", enrol.path.is_file())
    prof = V.load_profile(enrol.path)
    check("it loads, with five samples", prof is not None and prof.samples == 5, f"{prof}")
    check("the staged clips are GONE (the list is emptied)", captured.get("list") == [],
          f"{len(captured.get('list') or [])} left")
    st = E.state()
    check("nothing pending afterwards", st["pending"] is False, f"{st}")
    check("and the last outcome is 'enrolled', 5 samples",
          st.get("last", {}).get("outcome") == "enrolled" and st["last"].get("samples") == 5, f"{st}")
    check("the audit says staged and decided, nothing more",
          [e for e, _ in lines] == ["voice.training.staged", "voice.training.decided"], f"{lines}")


def t_every_other_answer_drops_the_clips():
    cases = [("denied", Verdict(False, outcome="denied"), "denied"),
             ("timed out", Verdict(False, outcome="timed_out"), "timed_out"),
             ("refused by the gate", Verdict(False, outcome="refused", reason="no queue"), "refused"),
             ("allowed at tier auto, nobody asked", Verdict(True, tier="auto", outcome="auto"), "refused"),
             ("allowed at tier notify", Verdict(True, tier="notify", outcome="notify"), "refused"),
             ("an old gate: allowed but no outcome, tier ask", Verdict(True, outcome=None), "enrolled"),
             ("an old gate: not allowed, no outcome", Verdict(False, outcome=None), "refused")]
    for label, verdict, want in cases:
        fresh()
        enrol = Enrol()
        E.stage(body(five()), gate=Gate(verdict), tier_of=ask, enroll=enrol, spawn=run_sync)
        st = E.state()
        got = st.get("last", {}).get("outcome")
        check(f"{label}: outcome {want}", got == want, f"{st}")
        if want != "enrolled":
            check(f"{label}: nothing enrolled", enrol.calls == 0 and not enrol.path.exists())
        check(f"{label}: nothing left staged", st["pending"] is False and E._PENDING is None)

    fresh()

    def boom(action, detail, prompt):
        raise RuntimeError("queue locked")
    enrol = Enrol()
    E.stage(body(five()), gate=boom, tier_of=ask, enroll=enrol, spawn=run_sync)
    check("a gate that raises refuses, enrols nothing, keeps nothing",
          E.state()["last"]["outcome"] == "refused" and enrol.calls == 0 and E._PENDING is None)

    fresh()

    def bad_enrol(clips):
        raise ValueError("no usable audio in those clips")
    E.stage(body(five()), gate=Gate(Verdict(True, outcome="approved")), tier_of=ask,
            enroll=bad_enrol, spawn=run_sync)
    last = E.state()["last"]
    check("an enrolment that fails says why, and keeps nothing",
          last["outcome"] == "failed" and "no usable audio" in last["reason"] and E._PENDING is None,
          f"{last}")


def t_the_tier_must_be_ask():
    for tier in ("auto", "notify", "never"):
        fresh()
        gate = Gate(Verdict(True, tier=tier, outcome="auto"))
        code, out = E.stage(body(five()), gate=gate, tier_of=lambda a, t=tier: t,
                            enroll=Enrol(), spawn=run_sync)
        check(f"tier {tier}: 409 before any card", code == 409 and not gate.calls, f"{code} {out}")
        check(f"tier {tier}: it says what to change", "'ask'" in out.get("error", ""), f"{out}")
        check(f"tier {tier}: nothing staged", E._PENDING is None)


def t_the_limits():
    fresh()
    bad = [
        ("two clips (too few)", body(five()[:2]), "between 3 and 12"),
        ("thirteen clips (too many)", body([wav()] * 13), "between 3 and 12"),
        ("twelve 7-second clips (84 s in all, over 80)", body([wav(7.0)] * 12),
         "84 seconds in all"),
        ("a clip under a second", body([wav(), wav(0.5), wav()]), "clip 2 is too short"),
        ("a clip over ten seconds", body([wav(), wav(), wav(10.5)]), "clip 3 is longer"),
        ("44.1 kHz", body([wav(), wav(rate=44100), wav()]), "clip 2 must be 16 kHz"),
        ("stereo", body([wav(chans=2), wav(), wav()]), "clip 1 must be 16 kHz, 16-bit, mono"),
        ("silence", body([wav(), wav(), wav(amp=0.0)]), "clip 3 is silent"),
        ("an empty clip", json.dumps({"clips": ["", base64.b64encode(wav()).decode(),
                                                base64.b64encode(wav()).decode()]}).encode(),
         "clip 1 is empty"),
        ("not base64", json.dumps({"clips": ["%%%", "a", "b"]}).encode(), "clip 1 is not valid base64"),
        ("not a WAV", body([b"RIFFnonsense" * 20, wav(), wav()]), "clip 1 is not a WAV"),
        ("not JSON", b"\x00\x01 raw audio", "send {\"clips\""),
        ("JSON without clips", b'{"audio": []}', "send {\"clips\""),
        ("a number where a clip should be", b'{"clips": [1, 2, 3]}', "clip 1 is not base64 text"),
        ("empty body", b"", "send {\"clips\""),
    ]
    for label, b, want in bad:
        gate = Gate(Verdict(True, outcome="approved"))
        code, out = E.stage(b, gate=gate, tier_of=ask, enroll=Enrol(), spawn=run_sync)
        check(f"{label}: 400 '{want}'", code == 400 and want in out.get("error", ""),
              f"{code} {out}")
        check(f"{label}: no card, nothing staged", not gate.calls and E._PENDING is None)

    # An oversized clip is refused on its TEXT length, before decoding.
    huge = "A" * (E.MAX_CLIP_BYTES * 2)
    decoded = []
    keep = base64.b64decode
    base64.b64decode = lambda *a, **k: decoded.append(1) or keep(*a, **k)
    try:
        code, out = E.stage(json.dumps({"clips": [huge, "a", "b"]}).encode(),
                            gate=Gate(None), tier_of=ask, enroll=Enrol(), spawn=run_sync)
    finally:
        base64.b64decode = keep
    check("an oversized clip is refused before it is decoded",
          code == 400 and "clip 1 is longer" in out["error"] and not decoded, f"{code} {out}")

    code, out = E.stage(body([wav(1.0), wav(9.9), wav(5.0)]), gate=Gate(Verdict(False, outcome="denied")),
                        tier_of=ask, enroll=Enrol(), spawn=run_sync)
    check("the edges are inside the limits (1 s and 9.9 s)", code == 202, f"{code} {out}")
    check("twelve clips is fine", E.stage(body([wav()] * 12), gate=Gate(Verdict(False, outcome="denied")),
                                          tier_of=ask, enroll=Enrol(), spawn=run_sync)[0] == 202)


def t_one_at_a_time():
    fresh()
    gate = HeldGate(Verdict(False, outcome="denied"))
    code, _ = E.stage(body(five()), gate=gate, tier_of=ask, enroll=Enrol())
    gate.asked.wait(5)
    code2, out2 = E.stage(body(five()), gate=Gate(Verdict(True, outcome="approved")),
                          tier_of=ask, enroll=Enrol(), spawn=run_sync)
    check("a second training while a card waits is 409", code == 202 and code2 == 409, f"{code2} {out2}")
    check("and says a card is waiting, with how long is left",
          out2.get("pending") is True and isinstance(out2.get("expires_in"), int), f"{out2}")
    check("the waiting clips were not replaced", E._PENDING is not None and E._PENDING["count"] == 5)
    gate.release.set()
    for _ in range(100):
        if E._PENDING is None:
            break
        threading.Event().wait(0.05)
    check("once answered, a new one is accepted",
          E.stage(body(five()), gate=Gate(Verdict(False, outcome="denied")), tier_of=ask,
                  enroll=Enrol(), spawn=run_sync)[0] == 202)


def t_a_waiting_cards_time_left_ignores_a_clock_change():
    import time
    fresh()
    gate = HeldGate(Verdict(False, outcome="denied"))
    code, _ = E.stage(body(five()), gate=gate, tier_of=ask, enroll=Enrol())
    gate.asked.wait(5)
    check("the waiting card carries a monotonic start", "since_m" in (E._PENDING or {}))
    real = time.time
    time.time = lambda: real() + 7200               # the PC's clock jumped forward two hours
    try:
        code2, out2 = E.stage(body(five()), gate=Gate(Verdict(True, outcome="approved")),
                              tier_of=ask, enroll=Enrol(), spawn=run_sync)
    finally:
        time.time = real
    check("a clock jump does not shorten the card's time left (it was 0 before)",
          code2 == 409 and out2.get("expires_in", 0) > 0, f"{code2} {out2}")
    gate.release.set()
    for _ in range(100):
        if E._PENDING is None:
            break
        threading.Event().wait(0.05)
    # the same helper in the two other modules that keep a waiting card
    import jarvis_speech as SP
    import jarvis_voices as VS
    for mod in (E, SP, VS):
        rec = {"since": time.time() - 100000, "since_m": time.monotonic() - 10, "timeout": 300}
        check(f"{mod.__name__}: the time left comes from the monotonic clock",
              abs(mod._left_s(rec) - 290) < 2, mod._left_s(rec))
        old = {"since": time.time() - 10, "timeout": 300}
        check(f"{mod.__name__}: a record with no monotonic start falls back to the wall clock",
              abs(mod._left_s(old) - 290) < 2)


def t_nothing_logs_audio_or_tokens():
    fresh()
    clips = five()
    b64 = [base64.b64encode(c).decode() for c in clips]
    gate = Gate(Verdict(True, outcome="approved"))
    out_buf, err_buf = io.StringIO(), io.StringIO()
    with audited() as lines, contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        E.stage(body(clips), gate=gate, tier_of=ask, enroll=Enrol(), spawn=run_sync)
        E.stage(b"not json " + TOKEN.encode(), gate=gate, tier_of=ask, enroll=Enrol(),
                spawn=run_sync)
    printed = out_buf.getvalue() + err_buf.getvalue()
    check("nothing is printed", printed == "", printed[:200])
    blob = json.dumps(lines)
    check("the audit carries no audio (no base64 of any clip)",
          not any(s[:40] in blob for s in b64), blob[:300])
    check("the audit carries counts only", all(len(d) < 200 for _, d in lines), blob[:300])
    _, detail, prompt = gate.calls[0]
    card = json.dumps(detail) + prompt
    check("the card carries no audio", not any(s[:40] in card for s in b64))
    check("the card says how many clips and what it replaces",
          "5 clips" in prompt and "Replace the voice Jarvis listens for" in prompt, prompt)
    check("the card says what refusing costs", "If you say no" in prompt)
    check("no token anywhere", TOKEN not in blob + card + printed)
    st = json.dumps(E.state())
    # A clip is ~85,000 characters of base64; the status is counts and
    # words only. The 2026-10-18 redesign added the training plan (balanced
    # phrases, free-speech prompts and the four condition labels) to status,
    # so the length budget grew with it - still words, never audio.
    check("status carries no audio either",
          not any(s[:40] in st for s in b64) and len(st) < 9000, len(st))

    # The module's source: no print, no logging, no file writes. The clips
    # live in memory only - "never written to disk" is checked, not claimed.
    # ONE write is allowed, and pinned: _wake_verifier saves the "hey
    # Jarvis" verifier - json.dumps of build_verifier's doc, weights and
    # counts, never audio (what that doc holds is checked in
    # test_wakeword.py's verifier tests).
    tree = ast.parse((HERE / "jarvis_voice_enroll.py").read_text(encoding="utf-8"))
    saver = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name == "_wake_verifier")
    saver_nodes = {id(n) for n in ast.walk(saver)}
    # wave.open(io.BytesIO(...)) reads a clip that is already in memory;
    # every other open() would be a file.
    calls = {getattr(n.func, "id", None) or getattr(n.func, "attr", None)
             for n in ast.walk(tree) if isinstance(n, ast.Call) and id(n) not in saver_nodes
             and not (isinstance(n.func, ast.Attribute) and n.func.attr == "open"
                      and getattr(n.func.value, "id", "") == "wave"
                      and n.args and isinstance(n.args[0], ast.Call)
                      and getattr(n.args[0].func, "attr", "") == "BytesIO")}
    bad = calls & {"print", "open", "write_bytes", "write_text", "mkstemp", "NamedTemporaryFile",
                   "info", "debug", "warning", "exception", "error"}
    check("jarvis_voice_enroll.py has no print, logging or file write", not bad, f"{bad}")
    if hasattr(ast, "unparse"):
        writes = [ast.unparse(n) for n in ast.walk(saver) if isinstance(n, ast.Call)
                  and getattr(n.func, "attr", "") in ("write_text", "write_bytes", "open")]
        check("...and the verifier is written through the sealed voice-file helper, "
              "with no direct file write here",
              writes == [] and "write_biometric_json" in ast.unparse(saver), writes)
    else:
        writes = [getattr(n.func, "attr", "") for n in ast.walk(saver) if isinstance(n, ast.Call)
                  and getattr(n.func, "attr", "") in ("write_text", "write_bytes", "open")]
        check("...and the verifier is written through the sealed voice-file helper, "
              "with no direct file write here", writes == [], writes)
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
               for a in n.names} | {n.module for n in ast.walk(tree)
                                    if isinstance(n, ast.ImportFrom) and n.module}
    check("and does not import logging or tempfile", not imports & {"logging", "tempfile"},
          f"{imports}")


def t_the_real_enrolment_path():
    """E._enroll, the default: the same embedder choice hear() makes, a real
    profile, and it still works with a jarvis_voice.py from before
    `sample_rate` existed (the PC may hold that one).

    THE STATE IS BUILT, NOT ASSUMED. Every number below is about a PC whose
    voice check is the basic (spectral) one, and `_embedder()` decides that by
    BUILDING `jarvis_voice.EcapaEmbedder`, whose own __init__ reads
    `~/.openjarvis/voice-models/speaker/model.onnx`. The owner's PC has it, so
    this test measured the owner's install instead: with the sherpa-onnx model,
    enrolling the suite's five synthetic tones drops one as an outlier (measured
    2026-10-10 - 5 clips in, `samples=4`, `outliers=[0]`, with AND without
    `sample_rate`, so it is the model's own outlier rule and not a defect in the
    older-signature path). `prof.samples == 5` is a claim about the basic check,
    which is the state this test is about. It is green on a CI runner only
    because a runner has no `~/.openjarvis`. `no_voice_models` builds the state
    (_voice_test.py) and the premise check below pins it, so the pair can no
    longer pass or fail for a reason the test did not choose."""
    with no_voice_models(V):
        check("this run looks like a PC with no voice-ID model - the state the "
              "two checks below (and the older-signature call) are about",
              E._model_missing() != "",
              f"_model_missing() says {E._model_missing()!r}, so the real speaker "
              f"model is visible and this test would measure the owner's install")
        tmp = Path(tempfile.mkdtemp(prefix="jarvis-enrol-real-")) / "owner.json"
        keep = V.PROFILE_PATH
        V.PROFILE_PATH = tmp
        try:
            pcm = [E._read_clip(i + 1, c)[0] for i, c in enumerate(five())]
            prof = E._enroll(pcm)
            check("the default enrolment writes a profile hear() can use",
                  tmp.is_file() and V.load_profile(tmp) is not None and prof.samples == 5, f"{prof}")
            expected = "spectral-v1"
            try:
                expected = V.EcapaEmbedder().name
            except Exception:
                pass
            check("made with the same embedder hear() would pick", prof.embedder == expected,
                  f"{prof.embedder} vs {expected}")

            real = V.enroll
            seen = {}

            def old_enroll(clips, embedder=None, path=None):     # no sample_rate
                seen["n"] = len(clips)
                return real(clips, embedder=embedder, path=path)
            V.enroll = old_enroll
            try:
                prof = E._enroll(pcm)
            finally:
                V.enroll = real
            check("an older jarvis_voice.enroll (no sample_rate) still works", seen.get("n") == 5
                  and prof.samples == 5)
        finally:
            V.PROFILE_PATH = keep


def t_with_the_better_model():
    """Only where a sherpa-onnx speaker model is available to the test:
    set JARVIS_TEST_SPEAKER_MODEL to the .onnx file. Proves the whole path -
    status reports it, enrolment uses it, and the voice that trained passes
    the check in jarvis_speech.hear()."""
    import os
    model = os.environ.get("JARVIS_TEST_SPEAKER_MODEL", "")
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:
        return skip("sherpa_onnx is not installed here")
    if not model or not Path(model).is_file():
        return skip("set JARVIS_TEST_SPEAKER_MODEL to a sherpa-onnx speaker model")
    import jarvis_speech as SP
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-model-"))
    keep_cfg, keep_path = V._cfg, V.PROFILE_PATH
    V._cfg = lambda k, d=None: {"speaker_model": model, "enabled": True,
                                "mode": "owner", "threshold": 0.35}.get(k, d)
    V.PROFILE_PATH = tmp / "owner.json"
    try:
        st = V.status()
        check("status reports the speaker model", st["speaker_model"] is True
              and st["embedder"].startswith("sherpa-onnx:"), f"{st}")
        clips = five()
        prof = E._enroll([E._read_clip(i + 1, c)[0] for i, c in enumerate(clips)])
        check("enrolment used it", prof.embedder == st["embedder"], prof.embedder)
        heard = SP.hear(clips[0])
        check("the voice that trained passes the check", heard.is_owner is True, heard.reason)
        check("and says so on both clients' fields",
              heard.as_dict()["owner"] is True and heard.as_dict()["is_owner"] is True)
    finally:
        V._cfg, V.PROFILE_PATH = keep_cfg, keep_path


def _stand_in() -> str:
    """The stretch of jarvis_hud.py this patch touches, as the patches before
    it leave it: voice-503's end of the /api/voice/say branch, followed by
    the models tuple as appearance.patch left it (it adds "/api/appearance"
    to that tuple). The two hunks share their `if route in (...` line, so
    they are joined there - that is how the real file reads, and it gives
    the patch three lines of real context on each side, which GNU `patch`
    (the script's fallback) needs to apply it without fuzz."""
    base = _skeleton.build("voice-503.patch")
    app = next(lines for _, lines in _skeleton.hunks("appearance.patch")
               if any(l.strip() == '"/api/appearance",' for l in lines))
    anchor = next(l for l in app if l.strip().startswith('if route in ("/api/models/install"'))
    i = base.index(anchor + "\n")
    tail = app[app.index(anchor):]
    return base[:i] + "\n".join(tail) + "\n" + base[i + len(anchor) + 1:]


def _rehearse():
    """(ok, patched text or error). ok is None without git - a skip."""
    import shutil
    import subprocess
    git = shutil.which("git")
    if not git:
        return None, "git is not installed, so the rehearsal could not run"
    d = Path(tempfile.mkdtemp(prefix="jarvis-enrol-skel-"))
    try:
        with open(d / "jarvis_hud.py", "w", encoding="utf-8", newline="\n") as f:
            f.write(_stand_in())
        lf = d / "new.patch"
        lf.write_bytes((HERE / "voice-enroll.patch").read_bytes().replace(b"\r\n", b"\n"))
        for args in (["apply", "--check"], ["apply"], ["apply", "--check", "--reverse"]):
            r = subprocess.run([git] + args + [str(lf)], cwd=d, capture_output=True, text=True)
            if r.returncode != 0:
                return False, f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}"
        return True, (d / "jarvis_hud.py").read_text(encoding="utf-8")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _added_lines(patch: str) -> str:
    return "\n".join(l[1:] for l in (HERE / patch).read_text(encoding="utf-8").splitlines()
                     if l.startswith("+") and not l.startswith("+++"))


def t_the_patch():
    added = _added_lines("voice-enroll.patch")
    check("the route checks origin and token before reading the body",
          added.index("_origin_ok(self)") < added.index("_read_body(self)")
          and added.index("_token_ok(self)") < added.index("_read_body(self)"))
    check("the route logs nothing and reads no header",
          "print(" not in added and "log" not in added.replace("logged", "")
          and "self.headers" not in added, added)
    check("a failure is named, never quoted (no str(exc) in a reply)",
          "str(exc)" not in added and "{exc}" not in added)
    check("it calls jarvis_voice_enroll.stage and nothing that enrols",
          "jarvis_voice_enroll.stage(raw)" in added and "enroll(" not in added.replace(
              "voice_enroll", ""))
    check("it does not add a _no_speech call (test_voice_503 counts four)",
          "_no_speech(" not in added)

    ok, out = _rehearse()
    if ok is None:
        return skip(out)
    check("voice-enroll.patch applies to what voice-503 and appearance wrote, and reverses",
          ok is True, out)
    if ok:
        check("the route sits after /api/voice/say and before the models tuple",
              out.index('ctype="audio/wav"') < out.index('route == "/api/voice/enroll"')
              < out.index('if route in ("/api/models/install"'))
        check("still exactly four _no_speech call sites", out.count("_no_speech(") - 1 == 4,
              f"{out.count('_no_speech(')} including the def")


# ------------------------------------------- 11. one print per microphone --

def _mic_body(clips, mic, **extra):
    return json.dumps({"mic": mic, **extra,
                       "clips": [base64.b64encode(c).decode() for c in clips]}).encode()


def _voice(freq):
    """Clips that the spectral check tells apart by pitch."""
    return [wav(2.0 + i * 0.2, freq + i) for i in range(4)]


def _pcm(clip):
    return E._read_clip(1, clip)[0]


def t_one_print_per_microphone():
    # A speaker model that separates voices (_voice_test.py): since
    # 2026-09-24 the basic check lets nobody in, so it cannot show which
    # print decided.
    with semantic_voice(V) as voiceish:
        _one_print_per_microphone(voiceish)


def _one_print_per_microphone(voiceish):
    fresh()
    keep = V.PROFILE_PATH
    d = Path(tempfile.mkdtemp(prefix="jarvis-mics-"))
    V.PROFILE_PATH = d / "owner.json"
    try:
        emb = voiceish()
        # Before this change: one print, made from the phone.
        V.enroll([_pcm(c) for c in _voice(180)], embedder=emb, path=V.PROFILE_PATH,
                 sample_rate=16000)
        for mic in ("phone", "desktop", ""):
            v = V.verify(_pcm(wav(2.0, 181)), emb, sample_rate=16000, mic=mic)
            check(f"the old single print still decides for mic={mic!r}",
                  v.voice_print == "general" and v.threshold > 0, v)

        gate = Gate(Verdict(True, outcome="approved"))
        code, out = E.stage(_mic_body(_voice(300), "desktop"), gate=gate, tier_of=ask,
                            spawn=run_sync, wake_check=lambda c, m: f"skipped {m}")
        check("a desktop training is staged and approved", code == 202
              and E.state()["last"]["outcome"] == "enrolled", (code, out, E.state()))
        check("its card names this PC's microphone",
              "this PC's microphone" in gate.calls[0][2] and gate.calls[0][1]["mic"] == "desktop",
              gate.calls[0][2])
        check("it made owner-desktop.json and left the old print alone",
              (d / "owner-desktop.json").is_file() and V.PROFILE_PATH.is_file())
        check("the verifier was built for that microphone",
              E.state()["last"].get("wake_check") == "skipped desktop", E.state()["last"])
        v_desk = V.verify(_pcm(wav(2.0, 301)), emb, sample_rate=16000, mic="desktop")
        v_phone = V.verify(_pcm(wav(2.0, 181)), emb, sample_rate=16000, mic="phone")
        check("a desktop clip is checked against the desktop's print",
              v_desk.voice_print == "desktop", v_desk)
        check("a phone clip is still checked against the old print",
              v_phone.voice_print == "general", v_phone)

        fresh()
        gate = Gate(Verdict(True, outcome="approved"))
        code, _ = E.stage(_mic_body(_voice(220), "phone"), gate=gate, tier_of=ask,
                          spawn=run_sync, wake_check=lambda c, m: "skipped")
        check("a phone training makes owner-phone.json and REPLACES the old print",
              code == 202 and (d / "owner-phone.json").is_file()
              and not V.PROFILE_PATH.exists(), sorted(p.name for p in d.iterdir()))
        check("its card names the phone's microphone",
              "your phone's microphone" in gate.calls[0][2], gate.calls[0][2])
        order = {m: V.verify(_pcm(wav(2.0, 221)), emb, sample_rate=16000, mic=m).voice_print
                 for m in ("phone", "desktop", "", "tablet")}
        check("each microphone reads its own print; no microphone named reads the phone's",
              order == {"phone": "phone", "desktop": "desktop", "": "phone", "tablet": "phone"},
              order)
        st = V.status()
        check("status lists the prints per microphone",
              st["prints"]["phone"]["trained"] and st["prints"]["desktop"]["trained"]
              and not st["prints"]["general"]["trained"], st["prints"])
        prof = V.load_profile(d / "owner-phone.json")
        check("each print keeps its own training clips' scores (numbers, for the check)",
              len(prof.self_scores) == 4 and all(0 < s <= 1 for s in prof.self_scores)
              and prof.mic == "phone", prof)
    finally:
        V.PROFILE_PATH = keep


# --------------------------------------------------- 12. someone else --

def t_someone_else():
    with semantic_voice(V) as voiceish:
        _someone_else(voiceish)


def _someone_else(voiceish):
    fresh()
    keep = V.PROFILE_PATH
    d = Path(tempfile.mkdtemp(prefix="jarvis-check-"))
    V.PROFILE_PATH = d / "owner.json"
    try:
        check("no print yet: said, not guessed",
              E.stage(_mic_body([wav(2.0, 500)], "phone", mode="calibrate"))[0] == 409)
        V.enroll([_pcm(c) for c in _voice(180)], embedder=voiceish(), mic="phone",
                 sample_rate=16000)
        gate = Gate(Verdict(True, outcome="approved"))
        before = (d / "owner-phone.json").read_text()
        with audited() as lines:
            code, out = E.stage(_mic_body([wav(2.0, 900), wav(2.0, 950)], "phone",
                                          mode="calibrate"), gate=gate, tier_of=ask,
                                spawn=run_sync)
        check("the check answers at once: 200, no card, nothing staged",
              code == 200 and not gate.calls and E._PENDING is None, (code, out))
        check("...with a score per clip and the bar in use",
              len(out["scores"]) == 2 and out["threshold"] > 0 and out["print"] == "phone", out)
        check("...and changes nothing", (d / "owner-phone.json").read_text() == before)
        check("the audit line carries counts, never audio",
              lines and all(len(x) < 120 for _, x in lines), lines)
        s = V.suggest_threshold([0.8, 0.7, 0.75], [0.3, 0.5])
        check("apart: the suggestion is halfway between them", s["separated"]
              and s["suggested"] == 0.6, s)
        s = V.suggest_threshold([0.8, 0.45], [0.3, 0.5])
        check("overlapping: no suggestion, and it says why", not s["separated"]
              and s["suggested"] is None and "refuse you too" in s["why"], s)
        s = V.suggest_threshold([0.99, 0.98], [0.97])
        check("never above 0.9", s["suggested"] <= V.MAX_SUGGESTED, s)
        check("the check needs 1 to 5 clips",
              E.stage(_mic_body([wav()] * 6, "phone", mode="calibrate"))[0] == 400)
        check("an unknown mode is refused", E.stage(_mic_body([wav()] * 3, "phone",
                                                                 mode="upload"))[0] == 400)
        st = E.state()
        check("the status says this PC understands the check", st["calibrate"] is True, st)
    finally:
        V.PROFILE_PATH = keep


# ---------------------------------------------------- 13. the bar card --

def t_the_threshold_card():
    fresh()
    keep = V.PROFILE_PATH
    d = Path(tempfile.mkdtemp(prefix="jarvis-bar-"))
    V.PROFILE_PATH = d / "owner.json"
    try:
        def bar(value, verdict, tier="ask"):
            fresh()
            gate = Gate(verdict)
            code, out = E.stage(json.dumps({"mode": "threshold", "mic": "phone",
                                            "threshold": value}).encode(),
                                gate=gate, tier_of=lambda a: tier, spawn=run_sync)
            return code, out, gate
        code, out, gate = bar(0.5, Verdict(True, outcome="approved"))
        check("no print yet: 409, no card", code == 409 and not gate.calls, (code, out))
        V.enroll([_pcm(c) for c in _voice(180)], embedder=V.Embedder(), mic="phone",
                 sample_rate=16000)
        V.enroll([_pcm(c) for c in _voice(300)], embedder=V.Embedder(), mic="desktop",
                 sample_rate=16000)
        start = V.load_profile(d / "owner-phone.json").threshold
        desk = V.load_profile(d / "owner-desktop.json").threshold

        code, out, gate = bar(0.52, Verdict(False, outcome="denied"))
        check("a card is raised, and says what the number does, both ways",
              code == 202 and gate.calls and "stricter" in gate.calls[0][2]
              and f"From {start:.2f} to 0.52" in gate.calls[0][2]
              and "If you say no: nothing changes" in gate.calls[0][2], gate.calls[:1])
        check("denied: nothing changes",
              V.load_profile(d / "owner-phone.json").threshold == start
              and E.state()["last"]["outcome"] == "denied")
        code, out, gate = bar(0.52, Verdict(True, tier="auto", outcome="approved"))
        check("a verdict at the wrong tier: nothing changes",
              V.load_profile(d / "owner-phone.json").threshold == start
              and E.state()["last"]["outcome"] == "refused")
        code, out, gate = bar(0.52, Verdict(True, outcome="approved"), tier="auto")
        check("tier not 'ask': 409 before any card", code == 409 and not gate.calls, out)
        code, out, gate = bar(0.52, Verdict(True, outcome="approved"))
        check("approved: the phone's print uses 0.52, the desktop's is untouched",
              V.load_profile(d / "owner-phone.json").threshold == 0.52
              and V.load_profile(d / "owner-desktop.json").threshold == desk
              and E.state()["last"]["outcome"] == "threshold_set"
              and E.state()["last"]["threshold"] == 0.52, E.state()["last"])
        for silly in (0.01, 0.99, "0.5", True, None):
            code, out, gate = bar(silly, Verdict(True, outcome="approved"))
            check(f"{silly!r} is refused without a card", code == 400 and not gate.calls,
                  (code, out))
    finally:
        V.PROFILE_PATH = keep


# --------------------------- 14. clearing the saved voice training --
#
# The owner asked for a way to clear previous voice training, with ONE approval
# card, in Settings (2026-10-19). These checks prove: the card carries the exact
# promise; nothing is deleted until it is approved; denied/timed out/refused
# deletes nothing; the deletion set is exactly the saved voice files and not the
# custom speaking voices, chat history, phone pairing, voice settings or the
# synthetic self-test clips; one card at a time; a file that cannot be deleted
# is not reported as cleared; and after a clear the PC really is untrained
# (status, find_profile and verify all agree) until the owner trains again.

def _clear_world(*, real=False):
    """A temp home holding what a clear deletes, plus files it must not touch.

    Returns (dir, adapt_dir, untouched, restore). `real=True` makes the three
    prints with the REAL enrolment, so the before/after status and the voice
    check are exercised; the lighter default writes stand-in files, which is
    all the card and the deletion rules need.
    """
    d = Path(tempfile.mkdtemp(prefix="jarvis-clear-"))
    adapt = d / "adapt"
    adapt.mkdir()
    keep_path = V.PROFILE_PATH
    keep_adapt = os.environ.get("JARVIS_VOICE_TRAINING_DIR")
    keep_fixture = os.environ.get("JARVIS_TEST_UNSEALED_FIXTURES")
    os.environ["JARVIS_TEST_UNSEALED_FIXTURES"] = "1"
    V.PROFILE_PATH = d / "owner.json"
    os.environ["JARVIS_VOICE_TRAINING_DIR"] = str(adapt)
    if real:
        # Order matters: a phone enrolment replaces the old single print, so
        # the general one is made last. This is the real per-mic layout.
        for freq, mic in ((200, "phone"), (230, "desktop"), (170, "")):
            V.enroll([_pcm(c) for c in _voice(freq)], embedder=V.Embedder(),
                     mic=mic, sample_rate=16000)
    else:
        for name in ("owner.json", "owner-phone.json", "owner-desktop.json"):
            (d / name).write_text("{}", encoding="utf-8")
    for name in ("wake-verifier.json", "wake-verifier-phone.json",
                 "wake-verifier-desktop.json"):
        (d / name).write_text('{"version": 2}', encoding="utf-8")
    (adapt / "voice-adapt.json").write_text('{"version": 1, "counts": {}}',
                                            encoding="utf-8")
    # jarvis_voice writes a voice file through `<name>.tmp` and renames it
    # (its own _atomic_write): a crash between those two leaves a copy of a
    # biometric file, and a clear must not leave it behind.
    (d / "owner-phone.json.tmp").write_text("{}", encoding="utf-8")
    untouched = {
        "custom speaking voice": d / "voices" / "seb" / "clip.wav",
        "chat history": d / "chat-history.db",
        "phone pairing": d / "devices" / "owner-phone.json",
        "voice settings": d / "voice-settings.json",
        "synthetic self-test": d / "voice" / "self-test.wav",
    }
    for path in untouched.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("not the owner's voice", encoding="utf-8")

    def restore():
        V.PROFILE_PATH = keep_path
        for var, old in (("JARVIS_VOICE_TRAINING_DIR", keep_adapt),
                         ("JARVIS_TEST_UNSEALED_FIXTURES", keep_fixture)):
            if old is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = old

    return d, adapt, untouched, restore


def _clear_body(**extra):
    return json.dumps({"mode": "clear", **extra}).encode()


def _wait_done(seconds=10.0):
    """Wait for the card's own thread to finish, then return the last outcome."""
    for _ in range(int(seconds / 0.05)):
        if not E.state()["pending"]:
            break
        threading.Event().wait(0.05)
    return E.state()["last"]


def t_clear_nothing_to_clear():
    fresh()
    keep_path = V.PROFILE_PATH
    keep_adapt = os.environ.get("JARVIS_VOICE_TRAINING_DIR")
    d = Path(tempfile.mkdtemp(prefix="jarvis-clear-none-"))
    adapt = d / "adapt"
    adapt.mkdir()
    V.PROFILE_PATH = d / "owner.json"
    os.environ["JARVIS_VOICE_TRAINING_DIR"] = str(adapt)
    try:
        gate = Gate(Verdict(True, outcome="approved"))
        code, out = E.stage(_clear_body(), gate=gate, tier_of=ask, spawn=run_sync)
        check("nothing trained: 200, said plainly, not a card",
              code == 200 and out.get("cleared") is False and out.get("trained") is False,
              (code, out))
        check("nothing trained: it says there is nothing to clear",
              "nothing to clear" in out.get("message", "").lower(), out)
        check("nothing trained: NO card was raised", not gate.calls, gate.calls)
        check("nothing trained: no file was made or deleted",
              sorted(p.name for p in d.iterdir()) == ["adapt"], sorted(p.name for p in d.iterdir()))
        check("nothing trained: nothing left pending", E._PENDING is None)
        check("the status says this PC understands the clear mode",
              E.state().get("clear") is True, E.state())
        # A half-written copy of a voice file is still a biometric file: it is
        # not "nothing", so it gets the card rather than being left behind.
        (d / "owner.json.tmp").write_text("{}", encoding="utf-8")
        gate = Gate(Verdict(False, outcome="denied"))
        code, out = E.stage(_clear_body(), gate=gate, tier_of=ask, spawn=run_sync)
        check("a lone half-written copy is still a card, not 'nothing to clear'",
              code == 202 and gate.calls and out.get("files") == 1
              and "last saved voice files" in gate.calls[0][2], (code, out))
        check("...and denying it leaves the copy alone", (d / "owner.json.tmp").is_file())
    finally:
        V.PROFILE_PATH = keep_path
        if keep_adapt is None:
            os.environ.pop("JARVIS_VOICE_TRAINING_DIR", None)
        else:
            os.environ["JARVIS_VOICE_TRAINING_DIR"] = keep_adapt


def t_clear_card_and_approval():
    fresh()
    d, adapt, untouched, restore = _clear_world(real=True)
    try:
        files = 8      # 3 prints + 3 verifiers + 1 adaptation store + 1 half-written copy
        gate = HeldGate(Verdict(True, outcome="approved"))
        with audited() as lines:
            code, out = E.stage(_clear_body(), gate=gate, tier_of=ask)
            check("a clear with saved files answers 202 and says a card is up",
                  code == 202 and out.get("pending") is True, (code, out))
            check("...and says how many saved files it will delete, by kind",
                  out.get("files") == files and out.get("prints") == 3
                  and out.get("verifiers") == 3 and out.get("adaptation") == 1, out)
            check("the card was raised", gate.asked.wait(5))
            st = E.state()
            check("the status shows a clear card waiting, with its file count",
                  st["pending"] is True and st["kind"] == "clear" and st.get("files") == files, st)
            action, detail, prompt = gate.calls[0]
            check("ONE card, action change_own_config", action == "change_own_config"
                  and len(gate.calls) == 1, (action, len(gate.calls)))
            check("the card says what is deleted (prints, the hey Jarvis check, Live notes)",
                  "voice print" in prompt and '"hey Jarvis" check' in prompt
                  and "learning your voice in Live" in prompt, prompt)
            check("the card says what is NOT deleted",
                  "custom speaking voices" in prompt and "chat history" in prompt
                  and "phone pairing" in prompt, prompt)
            check("the card says Jarvis will not recognise the voice until trained again",
                  "will not recognise your voice" in prompt
                  and "again in Settings, Voice" in prompt, prompt)
            check("the card says nothing is deleted until it is approved",
                  "Nothing is deleted until you say yes" in prompt, prompt)
            check("the card says what refusing costs", "If you say no: nothing changes" in prompt,
                  prompt)
            check("the card carries no path and no audio - counts only",
                  str(d) not in json.dumps(detail) and str(adapt) not in json.dumps(detail)
                  and detail["files"] == files, detail)
            check("no audio is held on the clear card", E._PENDING is not None
                  and E._PENDING.get("clips") == [])
            check("NOTHING is deleted while the card waits",
                  (d / "owner.json").is_file() and (d / "owner-phone.json").is_file()
                  and (d / "owner-desktop.json").is_file()
                  and (d / "wake-verifier.json").is_file()
                  and (adapt / "voice-adapt.json").is_file()
                  and all(p.is_file() for p in untouched.values()),
                  sorted(p.name for p in d.iterdir()))
            g2 = Gate(Verdict(True, outcome="approved"))
            code2, out2 = E.stage(_clear_body(), gate=g2, tier_of=ask, spawn=run_sync)
            check("one at a time: a second clear while the card waits is 409",
                  code2 == 409 and out2.get("pending") is True and not g2.calls, (code2, out2))
            code3, out3 = E.stage(body(five()), gate=g2, tier_of=ask, enroll=Enrol(),
                                  spawn=run_sync)
            check("one at a time: a training while the clear card waits is also 409",
                  code3 == 409, (code3, out3))
            gate.release.set()
            last = _wait_done()          # inside the audit capture: its lines come from the thread
        check("approved: the card's own thread deleted every saved voice file",
              not (d / "owner.json").exists() and not (d / "owner-phone.json").exists()
              and not (d / "owner-desktop.json").exists()
              and not (d / "wake-verifier.json").exists()
              and not (d / "wake-verifier-phone.json").exists()
              and not (d / "wake-verifier-desktop.json").exists()
              and not (d / "owner-phone.json.tmp").exists()
              and not (adapt / "voice-adapt.json").exists(),
              sorted(p.name for p in d.iterdir()))
        check("...and left the custom voices, chat history, phone pairing, settings and "
              "self-test clips alone",
              all(p.is_file() for p in untouched.values()), untouched)
        check("the outcome is 'cleared' with the real count",
              last["outcome"] == "cleared" and last["removed"] == files
              and last["prints"] == 3 and last["verifiers"] == 3
              and last["adaptation"] == 1, last)
        check("the audit says staged, cleared, decided - counts only",
              [e for e, _ in lines] == ["voice.training.clear.staged",
                                        "voice.training.cleared",
                                        "voice.training.decided"]
              and all(len(x) < 200 for _, x in lines), lines)
        # AFTER: the owner's voice really is untrained, and voice checks refuse.
        vst = V.status()
        check("after the clear, /api/voice/status's source says not enrolled",
              vst["enrolled"] is False and vst["samples"] == 0, vst)
        check("after the clear, every microphone's print is untrained",
              all(not p["trained"] for p in vst["prints"].values()), vst["prints"])
        import jarvis_wakeword as W
        check("after the clear, the 'hey Jarvis' check is not trained",
              W.verifier_status()["trained"] is False, W.verifier_status())
        found, label = V.find_profile("")
        check("after the clear, there is no print to check against", found is None,
              (found, label))
        verdict = V.verify(_pcm(wav(2.0, 180)), V.Embedder(), sample_rate=16000)
        check("after the clear, a voice clip is refused and says to enrol first",
              verdict.is_owner is False and "no enrolled voice profile" in verdict.reason,
              verdict.reason)
        import jarvis_voice_training as TRAIN
        check("after the clear, the live-adaptation counters are empty",
              TRAIN.read_state()["total"] == 0, TRAIN.read_state())
        check("the next training is accepted again - the route is not left stuck",
              E.stage(body(five()), gate=Gate(Verdict(False, outcome="denied")),
                      tier_of=ask, enroll=Enrol(), spawn=run_sync)[0] == 202)
    finally:
        restore()


def t_clear_other_answers_delete_nothing():
    cases = [("denied", Verdict(False, outcome="denied"), "denied"),
             ("timed out", Verdict(False, outcome="timed_out"), "timed_out"),
             ("refused by the gate", Verdict(False, outcome="refused", reason="no queue"),
              "refused"),
             ("allowed at tier auto, nobody asked",
              Verdict(True, tier="auto", outcome="auto"), "refused"),
             ("allowed at tier notify, nobody asked",
              Verdict(True, tier="notify", outcome="notify"), "refused"),
             ("an old gate: allowed but no outcome, tier ask",
              Verdict(True, outcome=None), "cleared"),
             ("an old gate: not allowed, no outcome", Verdict(False, outcome=None),
              "refused")]
    for label, verdict, want in cases:
        fresh()
        d, adapt, _untouched, restore = _clear_world()
        try:
            with audited() as lines:
                E.stage(_clear_body(), gate=Gate(verdict), tier_of=ask, spawn=run_sync)
            last = E.state()["last"]
            check(f"{label}: outcome {want}", last["outcome"] == want, last)
            still = ((d / "owner.json").is_file() and (d / "wake-verifier.json").is_file()
                     and (adapt / "voice-adapt.json").is_file())
            if want == "cleared":
                check(f"{label}: the files were deleted", not still)
            else:
                check(f"{label}: nothing is deleted", still)
                check(f"{label}: no 'cleared' audit line",
                      "voice.training.cleared" not in [e for e, _ in lines], lines)
            check(f"{label}: nothing left pending", E._PENDING is None)
        finally:
            restore()

    fresh()
    d, adapt, _untouched, restore = _clear_world()

    def boom(action, detail, prompt):
        raise RuntimeError("queue locked")
    try:
        E.stage(_clear_body(), gate=boom, tier_of=ask, spawn=run_sync)
        last = E.state()["last"]
        check("a gate that raises refuses, and deletes nothing",
              last["outcome"] == "refused" and (d / "owner.json").is_file(), last)
        check("a gate that raises leaves nothing pending", E._PENDING is None)
        gate = Gate(Verdict(True, tier="auto", outcome="auto"))
        code, out = E.stage(_clear_body(), gate=gate, tier_of=lambda a: "auto",
                            spawn=run_sync)
        check("tier not 'ask': 409 BEFORE any card", code == 409 and not gate.calls,
              (code, out))
        check("tier not 'ask': it says what to change", "'ask'" in out.get("error", ""), out)
        check("tier not 'ask': nothing is deleted", (d / "owner.json").is_file())
    finally:
        restore()


def t_clear_a_file_that_cannot_be_deleted_is_said():
    fresh()
    d, adapt, _untouched, restore = _clear_world()
    try:
        gate = HeldGate(Verdict(True, outcome="approved"))
        with audited() as lines:
            E.stage(_clear_body(), gate=gate, tier_of=ask)
            check("the card is up before the file is made undeletable", gate.asked.wait(5))
            held = d / "wake-verifier-phone.json"
            held.unlink()
            held.mkdir()                       # unlink() now raises OSError, like Windows' "in use"
            gate.release.set()
            last = _wait_done()          # inside the audit capture: its lines come from the thread
        check("a file that cannot be deleted is NOT reported as cleared",
              last["outcome"] == "failed" and "could not delete" in last.get("reason", ""),
              last)
        check("...and the outcome says how much was really removed",
              last.get("removed") == 7, last)
        check("...and how many could not be", "1 of 8" in last.get("reason", ""), last)
        check("...and the files that could be deleted are gone",
              not (d / "owner.json").exists() and not (d / "wake-verifier.json").exists()
              and not (adapt / "voice-adapt.json").exists())
        check("...and it is audited as a failure, with counts only",
              "voice.training.clear.failed" in [e for e, _ in lines]
              and all(len(x) < 200 for _, x in lines), lines)
        check("...and the reason names no path", str(held) not in json.dumps(last), last)
    finally:
        restore()


def t_clear_mode_and_one_at_a_time():
    fresh()
    d, adapt, _untouched, restore = _clear_world()
    try:
        gate = HeldGate(Verdict(False, outcome="denied"))
        code, _ = E.stage(body(five()), gate=gate, tier_of=ask, enroll=Enrol())
        check("a training card is waiting", code == 202 and gate.asked.wait(5))
        g2 = Gate(Verdict(True, outcome="approved"))
        code2, out2 = E.stage(_clear_body(), gate=g2, tier_of=ask, spawn=run_sync)
        check("a clear while a TRAINING card waits is 409, no second card",
              code2 == 409 and not g2.calls and out2.get("expires_in", 0) > 0,
              (code2, out2))
        check("...and nothing was deleted", (d / "owner.json").is_file()
              and (d / "wake-verifier.json").is_file())
        gate.release.set()
        _wait_done()
        check("unknown modes are still refused - clear is one exact name",
              E.stage(json.dumps({"mode": "wipe"}).encode())[0] == 400)
        check("clear needs no clips at all: {\"mode\": \"clear\"} alone is a card",
              E.stage(_clear_body(), gate=Gate(Verdict(False, outcome="denied")),
                      tier_of=ask, spawn=run_sync)[0] == 202)
        fresh()
        gate = Gate(Verdict(False, outcome="denied"))
        code, out = E.stage(json.dumps({"mode": "CLEAR"}).encode(), gate=gate,
                            tier_of=ask, spawn=run_sync)
        check("the mode name is read case-insensitively, like every other mode",
              code == 202 and gate.calls and out.get("files") == 8, (code, out))
    finally:
        restore()


def t_the_real_file():
    if missing("jarvis_hud.py"):
        return skip(explain())
    src = SRC.read_text(encoding="utf-8")
    if "/api/voice/enroll" not in src:
        return check("voice-enroll.patch is applied to jarvis_hud.py", False,
                     "run scripts/apply-patches.ps1 first")
    ast.parse(src)
    # `seg = src[i:i + 2500]` counted characters from the route header and
    # hoped the staging call and the token check were inside the next 2500 of
    # them. The AST statement travels with the edit; a window has to be
    # re-measured by hand (2026-10-03).
    seg = _block(src, 'route == "/api/voice/enroll"')
    check("the voice-enroll route is still there to check", bool(seg))
    check("the patched route is there and stages through jarvis_voice_enroll",
          "jarvis_voice_enroll.stage(raw)" in seg)
    read_at = seg.find("_read_body")
    check("and checks the token",
          "_token_ok(self)" in seg
          and -1 < seg.find("_token_ok(self)") < (read_at if read_at != -1 else len(seg)))


def t_a_clear_evicts_the_loaded_verifier_cache():
    """#625 (2026-10-20): deleting the files is not enough for a running process.

    jarvis_voice reads the owner's print from disk on every verify(), so that
    half already refuses immediately. jarvis_wakeword keeps the last loaded
    "hey Jarvis" verifier - a speaker model - in `_VER_CACHE`; a clear must
    drop it as well, or the process that had loaded it keeps the old voice in
    memory after the owner asked for it to be gone."""
    fresh()
    d, adapt, _untouched, restore = _clear_world()
    try:
        import jarvis_wakeword as W
        # What a running listener would have loaded before the clear.
        W._VER_CACHE[("old-verifier", 1, 1)] = object()
        check("a verifier is loaded in memory before the clear", bool(W._VER_CACHE))
        code, out = E.stage(_clear_body(), gate=Gate(Verdict(True, outcome="approved")),
                            tier_of=ask, spawn=run_sync)
        check("the approved clear says it cleared", code == 202
              and (E.state().get("last") or {}).get("outcome") == "cleared",
              (code, out, E.state().get("last")))
        check("... and the in-memory verifier cache is EVICTED",
              W._VER_CACHE == {}, W._VER_CACHE)
        check("... so no verifier can be loaded from the deleted files",
              W.load_verifier("") is None)
        check("... and the module exposes the one door that does it",
              callable(getattr(W, "forget_verifiers", None)))
        verdict = V.verify(_pcm(wav(2.0, 180)), V.Embedder(), sample_rate=16000)
        check("... the owner print is refused in the same process too",
              verdict.is_owner is False and "no enrolled voice profile" in verdict.reason,
              verdict.reason)
    finally:
        restore()


if __name__ == "__main__":
    for fn in (t_a_waiting_cards_time_left_ignores_a_clock_change,
               t_staging_never_enrols, t_approve_enrols_and_drops_the_clips,
               t_every_other_answer_drops_the_clips, t_the_tier_must_be_ask, t_the_limits,
               t_one_at_a_time, t_nothing_logs_audio_or_tokens, t_the_real_enrolment_path,
               t_with_the_better_model, t_the_patch, t_one_print_per_microphone,
               t_someone_else, t_the_threshold_card, t_clear_nothing_to_clear,
               t_clear_card_and_approval, t_clear_other_answers_delete_nothing,
               t_clear_a_file_that_cannot_be_deleted_is_said,
               t_clear_mode_and_one_at_a_time, t_a_clear_evicts_the_loaded_verifier_cache,
               t_the_real_file):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
