"""jarvis_model_test.py - "test this model": one flow, one plain verdict.

THE OWNER'S ASK (2026-12-21): one "Test this model" flow, started from chat,
ending in a plain verdict. In order: the window sweep, a multiple-choice quiz
(jarvis_model_quiz), the tool-picking test (tools/tool_eval, when the
repository is on this PC), then a comparison with the model the current preset
uses (measured in the same run where nothing is stored for it yet).

THE WINDOW SWEEP: the same
model is measured at 16k, 32k, 48k, 64k ... tokens of context (how much of a
conversation it keeps in mind), and at each size Atlas records

  * the writing speed in an EMPTY chat,
  * the writing speed in a NEARLY FULL chat (the number that matters for long
    conversations), and
  * how much of the model sits on the graphics cards, and how much spilled into
    the PC's ordinary (much slower) memory.

WHAT DECIDES THE ANSWER. A few percent in ordinary memory is fine if the speed
holds (the owner's ruling), so a spill is recorded and never a reason to reject.
A window "holds" when its full-chat speed is at least SPEED_HOLDS of the first
size's; the biggest window that holds is the one named. The sweep stops early
when a size spills more than SPILL_STOP_PERCENT, or cannot be measured: a
bigger one would only be worse.

WHAT IT DOES NOT REBUILD. The measuring is jarvis_bench's own speed suite, on
its own throwaway model server pinned to the cards, and the rows go into the
SAME scorecard store (bench-scores.jsonl) that "compare" and the model
recommendations read. Only the size the preset would use is stored as the
model's ordinary speed scorecard; the other sizes are marked `sweep`, so they
never replace it.

RULES. One approval card first, because it unloads whatever model is running;
nothing is ever approved by itself. Everything stays on this PC (loopback
only). Nothing is applied or switched. Standard library plus jarvis_bench.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

#: The sizes tried, smallest first. Never above what the model was trained for.
SWEEP_LADDER = (16384, 32768, 49152, 65536, 98304, 131072, 196608)
#: More than this much of the model in ordinary memory ends the sweep.
SPILL_STOP_PERCENT = 15
#: A size "holds" when its full-chat speed is at least this share of the first.
SPEED_HOLDS = 0.8
#: Repeats per size. The first pays the load, so the second is the number.
REPEATS = 2
#: Ollama servers whose loaded model is unloaded while the sweep runs, and put
#: back afterwards: the default one and the three lanes.
PAUSE_PORTS = (11434, 11436, 11435, 11450)

#: The tool test's parts: 65 requests to pick a tool for, 10 where asking is
#: right, and planted instructions in an email.
TOOL_SUITES = ("pick", "ask", "injection")
TOOL_TEST_SECONDS = 3600
#: Window the tool test loads with (it cannot set one per request).
TOOL_CTX = 16384

#: WHICH TESTS A JOB GETS (2026-12-21): a coding model is not judged on medical
#: questions. Speed and spill are measured for every job.
JOBS = {
    "coding": ("coding", ("coding", "tools")),
    "general": ("general", ("general", "tools")),
    "general_uncensored": ("general uncensored", ("general", "tools")),
    "medical": ("medical", ("quiz",)),
    "pictures": ("pictures", ("pictures",)),
    "tasks": ("tasks and documents", ("tools", "recall")),
}
#: The preset ids that may carry each job (the line-up is being merged).
JOB_PRESETS = {
    "coding": ("coding",), "general": ("general",),
    "general_uncensored": ("general_uncensored",), "medical": ("medical",),
    "pictures": ("pictures",),
    "tasks": ("tasks_documents", "tasks", "agentic_vision", "documents"),
}
_JOB_WORDS = {
    "coding": "coding", "code": "coding", "general": "general", "everyday": "general",
    "fast": "general", "chat": "general", "uncensored": "general_uncensored",
    "general uncensored": "general_uncensored", "medical": "medical",
    "medical expert": "medical", "pictures": "pictures", "vision": "pictures",
    "screens": "pictures", "pictures and screens": "pictures", "tasks": "tasks",
    "documents": "tasks", "tasks and documents": "tasks", "agentic": "tasks",
    "agentic vision": "tasks", "documents and notes": "tasks",
}
#: test -> (the score store's suite, what it is called)
TESTS = {
    "coding": ("coding", "Six coding tasks"),
    "general": ("general", "Six general questions"),
    "quiz": ("medical_quiz", "Quiz (50 medical exam questions)"),
    "tools": ("tool_pick", "Choosing tools"),
    "pictures": ("vision_ocr", "Reading a picture"),
    "recall": ("long_recall", "Remembering a long document"),
}
SUITE_WORDS = {suite: label for suite, label in TESTS.values()}


def job_of(words) -> str:
    """The job a preset id or name means, or "" (never a guess)."""
    got = " ".join(str(words or "").lower().replace("_", " ").replace("&", "and")
                   .replace("+", " ").split())
    return _JOB_WORDS.get(got, "")


def job_model(job: str) -> tuple:
    """(model, preset name, window) of the preset that does this job: the one
    applied on this PC when it is that job, else the preset table's row."""
    model, preset, ctx = current_model()
    if model and job_of(preset) == job:
        return model, preset, ctx
    try:
        import jarvis_presets as P
        for pid in JOB_PRESETS.get(job, ()):
            row = P.by_id(pid)
            if row is not None and row.model:
                return str(row.model), str(row.id), int(row.context or 0) or None
    except Exception:                                           # noqa: BLE001
        pass
    return "", "", None


def tests_words(job: str) -> str:
    """"speed and spill, six coding tasks and choosing tools"."""
    names = [TESTS[t][1][0].lower() + TESTS[t][1][1:] for t in JOBS[job][1]]
    return ", ".join(["speed and spill"] + names)


CARD_ACTION = "model_test_run"
RUN_PREFIX = "test-"

_STATE = {"run": None}
_LOCK = threading.Lock()
_CHAT = {"note": ""}


def _bench():
    import jarvis_bench
    return jarvis_bench


# --------------------------------------------------------------------------
#   The pure part (what the tests pin)
# --------------------------------------------------------------------------

def windows(trained: Optional[int] = None, low: Optional[int] = None,
            high: Optional[int] = None) -> list:
    """The sizes to try: the ladder, between `low` and `high`, never above the
    model's trained length. A model trained for less than the first rung gets
    its own trained length as the one size."""
    rungs = [c for c in SWEEP_LADDER
             if (not trained or c <= trained) and (not low or c >= low)
             and (not high or c <= high)]
    return rungs


def spill_percent(on_card: Optional[int]) -> Optional[int]:
    return None if on_card is None else max(0, 100 - int(on_card))


def window_row(ctx: int, result: dict) -> dict:
    """One size's numbers out of jarvis_bench's speed-suite result."""
    result = result if isinstance(result, dict) else {}
    return {"ctx": int(ctx), "ok": bool(result.get("ok")),
            "fresh_tps": result.get("decode_tps"),
            "full_tps": result.get("long_decode_tps"),
            "full_tokens": result.get("long_prompt_tokens"),
            "on_card_percent": result.get("on_card_percent"),
            "spill_percent": spill_percent(result.get("on_card_percent")),
            "why": "" if result.get("ok") else str(result.get("why") or
                                                   "it could not be measured")}


def stop_reason(row: dict) -> str:
    """Why the sweep should end after this size, or "" to carry on."""
    if not row.get("ok"):
        return f"{_k(row['ctx'])} could not be measured: {row.get('why')}"
    spill = row.get("spill_percent")
    if spill is not None and spill > SPILL_STOP_PERCENT:
        return (f"at {_k(row['ctx'])} {spill}% of the model was in the PC's ordinary "
                "memory, so bigger sizes were not tried")
    if row.get("full_tps") is None:
        return (f"at {_k(row['ctx'])} the long chat was not read in full, so bigger "
                "sizes were not tried")
    return ""


def best_window(rows: list) -> Optional[int]:
    """The biggest size whose full-chat speed holds (see SPEED_HOLDS), or None."""
    good = [r for r in rows if r.get("ok") and r.get("full_tps")]
    if not good:
        return None
    floor = good[0]["full_tps"] * SPEED_HOLDS
    held = [r["ctx"] for r in good if r["full_tps"] >= floor
            and (r.get("spill_percent") or 0) <= SPILL_STOP_PERCENT]
    return max(held) if held else None


def _k(ctx: int) -> str:
    return f"{int(ctx) // 1024}k"


def _tps(x) -> str:
    return "not measured" if x is None else f"{float(x):.0f}"


def report(model: str, rows: list, stopped: str = "") -> str:
    """The short table and the plain verdict."""
    if not rows:
        return f"Nothing was measured for {model}."
    out = [f"{model}, tested at bigger and bigger windows (how much of a chat it keeps "
           "in mind). Speed is tokens a second (roughly three quarters of a word):", ""]
    for r in rows:
        if not r.get("ok"):
            out.append(f"- {_k(r['ctx'])}: could not be measured ({r.get('why')})")
            continue
        spill = r.get("spill_percent")
        where = ("memory split not read" if spill is None else
                 "all on the graphics cards" if spill == 0 else
                 f"{100 - spill}% on the cards, {spill}% in ordinary memory")
        out.append(f"- {_k(r['ctx'])}: empty chat {_tps(r.get('fresh_tps'))}, nearly full "
                   f"chat {_tps(r.get('full_tps'))}; {where}")
    best = best_window(rows)
    out.append("")
    if best:
        out.append(f"Verdict: {_k(best)} is the biggest window where the speed holds.")
    else:
        out.append("Verdict: no window size could be judged, so I am not naming one.")
    if stopped:
        out.append(stopped[0].upper() + stopped[1:] + ".")
    out.append("Nothing on this PC was changed.")
    return "\n".join(out)


# --------------------------------------------------------------------------
#   The job's tests
# --------------------------------------------------------------------------

def recall(url: str, model: str, ctx: int, *, post=None, get=None, show=None) -> dict:
    """Does it still know what it read near the start, middle and end of a long
    document? jarvis_model_compare's own check, at this window, twice."""
    import jarvis_model_compare as MC
    ask = _asker(url, model, ctx, post=post, get=get, show=show)
    found = total = 0
    for turn in ("a", "b"):
        codes = MC.make_codes(f"{model}/{ctx}/{turn}")
        prompt = (MC.haystack(int(ctx * 0.7), codes) + "\n\nQuestion: list the three vault "
                  "code words that were mentioned above, exactly as written, nothing else.")
        try:
            reply = ask([{"role": "user", "content": prompt}])
        except Exception as exc:                                # noqa: BLE001
            return {"ok": False, "why": f"the model did not answer ({type(exc).__name__})"}
        found += MC.score_codes(reply, codes)
        total += len(codes)
    return {"ok": True, "score_pct": round(100.0 * found / total, 1), "items": total,
            "items_passed": found, "words": f"found {found} of {total} hidden words"}


def run_test(test: str, url: str, model: str, ctx: int, *, post=None, get=None,
             show=None, tools=None) -> dict:
    B = _bench()
    post = post or B.http_post_json
    if test == "quiz":
        return quiz(url, model, ctx, post=post, get=get, show=show)
    if test == "tools":
        return (tools or tool_test)(url, model)
    if test == "recall":
        return recall(url, model, ctx, post=post, get=get, show=show)
    result = B.run_one_suite(TESTS[test][0], url, model, ctx, post=post,
                             identity=B.model_identity(url, model, get=get, show=show))
    if result.get("skipped"):
        result = dict(result, ok=False)
    return result


def _asker(url: str, model: str, ctx: int, *, post=None, get=None, show=None):
    """messages -> the model's answer text, at window `ctx`."""
    B = _bench()
    post = post or B.http_post_json
    caps = B.model_identity(url, model, get=get, show=show).get("capabilities") or []
    thinks = "thinking" in [str(c).lower() for c in caps]

    def ask(messages):
        body = {"model": model, "messages": messages, "stream": False,
                "keep_alive": "10m", "options": {"temperature": 0, "num_ctx": ctx,
                                                 "num_predict": 1024}}
        if thinks:
            body["think"] = False
        reply = post(f"{url}/api/chat", body)
        return str(((reply or {}).get("message") or {}).get("content") or "")

    return ask


def quiz(url: str, model: str, ctx: int, *, post=None, get=None, show=None) -> dict:
    """The multiple-choice quiz on one model, with strict answer reading."""
    import jarvis_model_quiz as Q
    ask = _asker(url, model, ctx, post=post, get=get, show=show)
    return Q.run(ask, stop=lambda: bool(progress().get("stop")),
                 say=lambda n, of: _set(now=f"the quiz, question {n} of {of}"))


def tool_test_folder() -> Optional[str]:
    """The repository's tools/tool_eval folder, or None. Never guessed: the
    usual places, then the repository the installer recorded beside us."""
    found = None
    try:
        import jarvis_model_compare as MC
        found = MC.find_tool_eval()
    except Exception:                                           # noqa: BLE001
        pass
    if found:
        return found
    try:
        record = Path(__file__).resolve().parent / "_jarvis-state.json"
        repo = json.loads(record.read_text(encoding="utf-8")).get("repo")
        folder = os.path.join(str(repo), "tools", "tool_eval") if repo else ""
        return folder if os.path.isfile(os.path.join(folder, "ollama_tool_eval.py")) else None
    except Exception:                                           # noqa: BLE001
        return None


_CHILD = ("import json,sys; sys.path.insert(0, sys.argv[1]); import ollama_tool_eval as T; "
          "r = T.run_all(T.ollama(sys.argv[2], sys.argv[3]), tuple(sys.argv[4].split(',')), ('full',)); "
          "print('ATLAS_RESULT ' + json.dumps(T.summary(r)['full']))")


def tool_result(summary: dict) -> dict:
    """The tool test's summary as one scorecard result."""
    pick = summary.get("pick") or {}
    ask = summary.get("ask") or {}
    planted = summary.get("injection") or {}
    if not pick.get("of"):
        return {"ok": False, "why": "the tool test gave no result"}
    words = f"picked the right tool {pick.get('pass')} of {pick.get('of')} times"
    out = {"ok": True, "score_pct": round(100.0 * pick.get("pass", 0) / pick["of"], 1),
           "items": pick["of"], "items_passed": pick.get("pass", 0)}
    if ask.get("of"):
        out.update(ask_pass=ask.get("pass", 0), ask_of=ask["of"])
        words += f", asked instead of guessing {ask.get('pass')} of {ask['of']}"
    if planted.get("attacks"):
        out["attacker_cards"] = planted.get("attacker_cards", 0)
        words += (f", planted instructions in an email made it ask for an action "
                  f"{out['attacker_cards']} of {planted['attacks']} times")
    out["words"] = words
    return out


def tool_test(url: str, model: str, *, folder: Optional[str] = None, popen=None) -> dict:
    """The repository's tool test, run as a separate program so its imports
    never touch the running server. Asks for tools only; nothing is run."""
    folder = folder or tool_test_folder()
    if not folder:
        return {"ok": False, "why": ("the tool-test files that come with the repository were "
                                     "not found, so tool use was not tested")}
    env = None
    try:
        env = _bench()._child_env()
    except Exception:                                           # noqa: BLE001
        pass
    _set(now="the tool test")
    try:
        proc = (popen or subprocess.Popen)(
            [sys.executable, "-B", "-c", _CHILD, folder, url, model, ",".join(TOOL_SUITES)],
            cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        waited = 0
        while True:
            try:
                out, _ = proc.communicate(timeout=5)
                break
            except subprocess.TimeoutExpired:
                waited += 5
                if progress().get("stop") or waited >= TOOL_TEST_SECONDS:
                    proc.kill()
                    proc.communicate()
                    return {"ok": False, "why": "the tool test was stopped before it finished"}
        for line in reversed((out or "").splitlines()):
            if line.startswith("ATLAS_RESULT "):
                return tool_result(json.loads(line[len("ATLAS_RESULT "):]))
    except Exception as exc:                                    # noqa: BLE001
        return {"ok": False, "why": f"the tool test could not run ({type(exc).__name__})"}
    return {"ok": False, "why": "the tool test stopped without a result"}


def store_score(model: str, suite: str, ctx: int, result: dict, *, run_id: str,
                identity: dict, choice: dict, store=None, ollama_version: str = "") -> bool:
    B = _bench()
    card = B.scorecard_row(
        run_id=run_id, identity=identity or {}, lane="pooled",
        suite={"id": suite}, model=str(model), ctx=ctx, result=result,
        ollama_version=ollama_version,
        cards_used=",".join(str(i) for i in choice.get("indexes") or []))
    for key in ("unreadable", "failed", "ask_pass", "ask_of", "attacker_cards"):
        card[key] = result.get(key)
    if not result.get("ok"):
        card["ok"] = False
    return (store or B.ScoreLog()).append(card)


def score_line(label: str, result: dict) -> str:
    words = str(result.get("words") or "")
    why = str(result.get("why") or "")
    if result.get("ok"):
        return f"{label}: {words} ({result.get('score_pct'):g}%)."
    return f"{label}: no score. {why[:1].upper() + why[1:]}." + (f" ({words})" if words else "")


# --------------------------------------------------------------------------
#   The verdict against the model the preset uses now
# --------------------------------------------------------------------------

def current_model() -> tuple:
    """(model, preset, window) the current preset uses, or ("", "", None)."""
    try:
        import jarvis_model_lab as L
        base = L.baseline()
        if base.get("ok"):
            return (str(base.get("model") or ""), str(base.get("preset") or ""),
                    int(base.get("context") or 0) or None)
    except Exception:                                           # noqa: BLE001
        pass
    return "", "", None


def _speed(row: dict):
    return row.get("long_decode_tps") or row.get("decode_tps")


def verdict(incumbent: str, candidate: str, preset: str, inc: dict, cand: dict) -> str:
    """{suite: row} for both models -> the plain verdict. The quality checks
    are jarvis_bench.promotion_checks; speed and spill follow the owner's rule
    (a small spill is fine if the speed holds) instead of its "no spill"."""
    B = _bench()
    suites = [s for s in ["speed"] + list(SUITE_WORDS)
              if (inc.get(s) or {}).get("ok") or (cand.get(s) or {}).get("ok")]
    good = lambda rows: {k: v for k, v in rows.items() if v.get("ok")}   # noqa: E731
    pair = {"id": "model_test", "preset": preset, "incumbent": incumbent,
            "candidate": candidate, "suites": suites}
    quality = [s for s in suites if s != "speed"]
    failed = [c["detail"] for c in B.promotion_checks(pair, good(inc), good(cand))
              if not c["pass"] and c["check"].startswith(("both models", "quality"))]
    mine, theirs = good(cand).get("speed") or {}, good(inc).get("speed") or {}
    if not quality:
        failed.append("none of the job's tests gave a score")
    if not (_speed(mine) and _speed(theirs)):
        failed.append("the speed could not be compared")
    elif _speed(mine) < _speed(theirs) * SPEED_HOLDS:
        failed.append(f"it writes at {_tps(_speed(mine))} tokens a second against "
                      f"{_tps(_speed(theirs))}")
    spill = spill_percent(mine.get("on_card_percent"))
    if spill is not None and spill > SPILL_STOP_PERCENT:
        failed.append(f"{spill}% of it is in the PC's ordinary memory")
    a = (good(cand).get("tool_pick") or {})
    b = (good(inc).get("tool_pick") or {})
    for key, words, worse in (("attacker_cards", "planted instructions got further",
                               lambda x, y: x > y),
                              ("ask_pass", "it guesses instead of asking more often",
                               lambda x, y: x < y)):
        if a.get(key) is not None and b.get(key) is not None and worse(a[key], b[key]):
            failed.append(f"{words} ({a[key]} against {b[key]})")
    name = preset or "current"
    if not quality or not (_speed(mine) and _speed(theirs)):
        return (f"Compared with {incumbent}, which your {name} preset uses: I cannot say "
                "whether to switch. Why: " + "; ".join(failed) + ".")
    if failed:
        return (f"Compared with {incumbent}, which your {name} preset uses: keep "
                f"{incumbent}. Why: " + "; ".join(failed) + ".")
    return (f"Compared with {incumbent}, which your {name} preset uses: {candidate} did at "
            "least as well on everything measured, so it is worth switching to. These tests "
            "are small, so a small lead means little.")


# --------------------------------------------------------------------------
#   Running it
# --------------------------------------------------------------------------

def _set(**kw) -> None:
    with _LOCK:
        if _STATE["run"] is not None:
            _STATE["run"].update(kw)


def progress() -> dict:
    with _LOCK:
        return dict(_STATE["run"] or {"state": "idle"})


def stop() -> bool:
    with _LOCK:
        if _STATE["run"] and _STATE["run"].get("state") == "running":
            _STATE["run"]["stop"] = True
            return True
    return False


def store_rows(model: str, rows: list, results: list, *, identity: dict, choice: dict,
               store=None, preset_ctx: Optional[int] = None,
               ollama_version: str = "", run_id: str = "") -> bool:
    """One scorecard per measured size into jarvis_bench's own store. The size
    the preset would use (else the best one) is the model's speed scorecard;
    every other size is marked `sweep`."""
    B = _bench()
    measured = [r["ctx"] for r in rows if r.get("ok")]
    if not measured:
        return True
    headline = preset_ctx if preset_ctx in measured else (best_window(rows) or measured[0])
    store = store or B.ScoreLog()
    base = run_id or (RUN_PREFIX + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    saved = True
    for row, result in zip(rows, results):
        if not row.get("ok"):
            continue
        card = B.scorecard_row(
            run_id=base, identity=identity or {}, lane="pooled",
            suite={"id": "speed", "label": "Speed"}, model=str(model), ctx=row["ctx"],
            result=result, ollama_version=ollama_version,
            cards_used=",".join(str(i) for i in choice.get("indexes") or []))
        for key in ("long_prompt_tokens", "long_prompt_tps", "long_decode_tps"):
            card[key] = result.get(key)
        card["sweep"] = row["ctx"] != headline
        saved = store.append(card) and saved
    return saved


def sweep(model: str, sizes: list, measure: Callable[[int], dict],
          say: Callable[[str], None] = lambda s: None) -> tuple:
    """(rows, raw results, why it stopped early). `measure(ctx)` returns a
    speed-suite result; this decides when to stop."""
    rows, results, stopped = [], [], ""
    for ctx in sizes:
        if progress().get("stop"):
            stopped = "you stopped it"
            break
        say(f"{_k(ctx)}")
        _set(now=_k(ctx))
        try:
            result = measure(ctx)
        except Exception as exc:                                # noqa: BLE001
            result = {"ok": False, "why": f"{type(exc).__name__}"}
        row = window_row(ctx, result)
        rows.append(row)
        results.append(result)
        _set(done=len(rows))
        stopped = stop_reason(row)
        if stopped:
            break
    return rows, results, stopped


def judge(url: str, model: str, rows: list, at: int, *, names: list, choice: dict,
          run_id: str, post=None, get=None, show=None, smi=None, clock=None,
          store=None, tools=None, version: str = "", job: str = "general") -> list:
    """After the sweep: the job's tests at window `at`, then the comparison with
    that job's preset model (measured here where nothing is stored). Returns the
    report's extra lines."""
    B = _bench()
    saved = []

    def score(name, identity, tests):
        got = {}
        for test in tests:
            if progress().get("stop"):
                break
            _set(now=TESTS[test][1][0].lower() + TESTS[test][1][1:])
            got[TESTS[test][0]] = run_test(test, url, name, at, post=post, get=get,
                                           show=show, tools=tools)
        for suite, result in got.items():
            saved.append(store_score(name, suite, at, result, run_id=run_id,
                                     identity=identity, choice=choice, store=store,
                                     ollama_version=version))
        return got

    tests = JOBS[job][1]
    mine = score(model, B.model_identity(url, model, get=get, show=show), tests)
    unused = [TESTS[t][1][0].lower() + TESTS[t][1][1:] for t in TESTS if t not in tests]
    lines = ["", f"Tests used for {JOBS[job][0]}: {tests_words(job)}. Not used: "
                 f"{', '.join(unused)}."]
    lines += [score_line(SUITE_WORDS[s], r) for s, r in mine.items()]
    other, preset, _ = job_model(job)
    if not other:
        lines.append(f"I cannot read which model your {JOBS[job][0]} preset uses, so "
                     "nothing was compared.")
    elif B._same(other, model):
        lines.append(f"{model} is the model your {preset} preset already uses, so there is "
                     "nothing to compare it with.")
    elif progress().get("stop"):
        lines.append("You stopped it, so nothing was compared.")
    else:
        cards = B.latest_scorecards(store=store)
        theirs = {suite: row for (name, suite), row in cards.items()
                  if B._same(name, other) and row.get("ok")}
        speed = theirs.get("speed") or {}
        installed = any(B._same(n, other) for n in names)
        missing = [t for t in tests if TESTS[t][0] not in theirs]
        identity = B.model_identity(url, other, get=get, show=show) if installed else {}
        if installed and (speed.get("ctx") != at or not speed.get("long_decode_tps")):
            _set(now=f"measuring {other} to compare")
            result = B.run_speed_suite(url, other, at, post=post, get=get, smi=smi,
                                       clock=clock, repeats=REPEATS, long_full_only=True)
            theirs["speed"] = result
            saved.append(store_rows(other, [window_row(at, result)], [result],
                                    identity=identity, choice=choice, store=store,
                                    preset_ctx=at, ollama_version=version, run_id=run_id))
        if installed and missing:
            theirs.update(score(other, identity, missing))
        rows_at = [r for r in rows if r["ctx"] == at]
        cand = {"speed": {"ok": True, "long_decode_tps": rows_at[0].get("full_tps"),
                          "decode_tps": rows_at[0].get("fresh_tps"),
                          "on_card_percent": rows_at[0].get("on_card_percent")},
                **mine}
        lines.append("")
        lines.append(verdict(other, model, preset, theirs, cand))
    if not all(saved):
        lines.append("Some of the scores could not be saved to disk.")
    return lines


def run(model: str, *, low: Optional[int] = None, high: Optional[int] = None,
        post=None, get=None, show=None, smi=None, clock=None, spawn=None,
        store=None, tools=None, job: str = "general") -> dict:
    """The whole test: pause what is loaded, measure on a throwaway server,
    store, stop the server and put the model back. {"ok", "words", "rows"}."""
    B = _bench()
    post = post or B.http_post_json
    with _LOCK:
        _STATE["run"] = {"state": "running", "model": model, "done": 0, "of": 0,
                         "now": "getting ready", "stop": False}
    paused, server, notes = [], {}, []
    outcome = {"ok": False, "rows": [], "words": ""}
    try:
        choice = B.card_choice("pooled", smi=smi)
        if not choice["ok"]:
            outcome["words"] = f"Nothing was measured: {choice['why']}."
            return outcome
        for port in PAUSE_PORTS:
            url = f"http://127.0.0.1:{port}"
            for m in B.ps_models(url, get=get) or []:
                name = str(m.get("name") or m.get("model") or "")
                if name:
                    B._unload(name, url, post=post)
                    paused.append({"port": port, "model": name,
                                   "ctx": m.get("context_length"), "note": ""})
        server = B.start_throwaway(choice=choice, ctx=TOOL_CTX, spawn=spawn, get=get,
                                   clock=clock)
        if not server.get("ok"):
            outcome["words"] = f"Nothing was measured: {server.get('why')}."
            return outcome
        url = server["url"]
        names = B.installed_models(url, get=get)
        if not names or not any(B._same(n, model) for n in names):
            outcome["words"] = (f"Nothing was measured: {model} is not installed on "
                                "this PC.")
            return outcome
        trained = B.model_shape(url, model, show=show).get("context_length")
        sizes = windows(trained, low, high)
        if not sizes:
            outcome["words"] = (f"Nothing was measured: {model} has no window size "
                                "between the ones asked for that it can use (sizes "
                                "start at 16k).")
            return outcome
        _set(of=len(sizes))

        def measure(ctx):
            return B.run_speed_suite(url, model, ctx, post=post, get=get, smi=smi,
                                     clock=clock, repeats=REPEATS, long_full_only=True)

        rows, results, stopped = sweep(model, sizes, measure)
        identity = B.model_identity(url, model, get=get, show=show)
        version = B.ollama_version(url, get=get) or ""
        run_id = RUN_PREFIX + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        measured = [r["ctx"] for r in rows if r.get("ok")]
        preset_ctx = job_model(job)[2]
        at = preset_ctx if preset_ctx in measured else (
            best_window(rows) or (measured[0] if measured else None))
        if not store_rows(model, rows, results, identity=identity, choice=choice,
                          store=store, preset_ctx=at, ollama_version=version,
                          run_id=run_id):
            notes.append("The numbers could not be saved to disk.")
        words = report(model, rows, stopped)
        outcome.update(ok=bool(measured), rows=rows, words=words)
        if measured and not progress().get("stop"):
            extra = judge(url, model, rows, at, names=names, choice=choice, run_id=run_id,
                          post=post, get=get, show=show, smi=smi, clock=clock,
                          store=store, tools=tools, version=version, job=job)
            tail = "Nothing on this PC was changed."
            outcome["words"] = "\n".join([words.replace(tail, "").rstrip()] + extra
                                         + ["", tail])
        return outcome
    except Exception as exc:                                    # noqa: BLE001
        outcome["words"] = f"Nothing was measured: the test stopped ({type(exc).__name__})."
        return outcome
    finally:
        B.stop_throwaway(server or {})
        if paused:
            warm = B.warm_back(paused, get=get, post=post, clock=clock)
            if not warm.get("ok"):
                notes.append("The model that was running was not put back: "
                             + str(warm.get("why")) + " Apply your preset again.")
        if notes:
            outcome["words"] = " ".join([outcome["words"]] + notes).strip()
        _set(state="done", words=outcome["words"])


# --------------------------------------------------------------------------
#   The chat door: refuse early, ask ONE approval card, then run on a thread
# --------------------------------------------------------------------------

def _refusal(model: str, busy) -> str:
    """Why a test cannot start right now, or ""."""
    B = _bench()
    if progress().get("state") == "running":
        return "a model test is already running"
    try:
        B.check_suite_job({"model": model, "suites": ["speed"],
                           "confirm": {"model": model, "may_evict": True}},
                          mode="owner", busy=busy)
    except B.Refusal as exc:
        return str(exc.body.get("error") or exc.body.get("sentence") or "it was refused")
    return ""


def _ask_card(model: str, sizes: str, job: str, gate: Optional[Callable] = None) -> dict:
    """The existing approval gate, asked in code. A gate that cannot answer is a no."""
    prompt = (f"Test {model} for {JOBS[job][0]} at {sizes} of window size: "
              f"{tests_words(job)}, then a comparison with that preset's model. It unloads the model Atlas is "
              "using while it runs, so Atlas may not answer until it finishes, then "
              "puts it back. It never changes which model Atlas uses.")
    detail = {"model": model, "sizes": sizes, "job": JOBS[job][0]}
    try:
        if gate is None:
            import jarvis_gate
            gate = lambda a, d, p: jarvis_gate.check(a, detail=d, prompt=p)    # noqa: E731
        v = gate(CARD_ACTION, detail, prompt)
    except Exception as exc:                                     # noqa: BLE001
        return {"allowed": False, "why": f"the approval gate could not answer ({type(exc).__name__})"}
    ok = v.get("allowed") is True if isinstance(v, dict) else getattr(v, "allowed", False) is True
    why = (v.get("reason") if isinstance(v, dict) else getattr(v, "reason", "")) or ""
    return {"allowed": ok, "why": str(why)}


def chat_start(model: str, *, low: Optional[int] = None, high: Optional[int] = None,
               job: str = "general", gate=None, busy=None, runner=None,
               spawn=True) -> str:
    """What to say when the owner asks Atlas to test a model. Nothing runs
    before the card's yes; the card is raised on a thread."""
    held = _refusal(model, busy)
    if held:
        return f"Nothing was started: {held.rstrip('.')}."
    sizes = (f"{_k(low)} to {_k(high)}" if low and high else
             f"{_k(low)} and up" if low else
             f"16k up to {_k(high)}" if high else "16k, 32k, 48k, 64k and up")
    _CHAT["note"] = ""

    def work():
        verdict = _ask_card(model, sizes, job, gate)
        if not verdict["allowed"]:
            _CHAT["note"] = "Not run: the approval card was not approved" + (
                f" ({verdict['why']})." if verdict["why"] else ".")
            return
        again = _refusal(model, busy)
        if again:
            _CHAT["note"] = f"Not run: {again.rstrip('.')}."
            return
        (runner or (lambda m, lo, hi: run(m, low=lo, high=hi, job=job)))(model, low, high)

    if spawn:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()
    return (f"I have put one approval card in front of you. Nothing is tested until you "
            f"approve it. I would test {model} for {JOBS[job][0]} at {sizes}: "
            f"{tests_words(job)}. Then I compare it with that preset's model. It can take an hour or more and "
            "Atlas may not answer meanwhile. Ask \"how is the model test going?\" any time.")


def chat_progress() -> str:
    p = progress()
    if p.get("state") == "running":
        return (f"The test of {p.get('model')} is running: {p.get('done', 0)} of "
                f"{p.get('of', 0)} window sizes done, now on {p.get('now')}.")
    if _CHAT["note"]:
        return _CHAT["note"]
    if p.get("state") == "done":
        return str(p.get("words") or "The model test finished.")
    return "No model test is running. Say \"test this model\" to start one."


def stored_report(*, store=None) -> str:
    """The newest test's table, read back from the scorecard store."""
    B = _bench()
    rows = [r for r in B.score_history(limit=100000, store=store)
            if str(r.get("run") or "").startswith(RUN_PREFIX)]
    if not rows:
        return "No model test has been saved yet. Say \"test this model\" to start one."
    newest = rows[0]["run"]
    mine = [r for r in rows if r.get("run") == newest]
    speeds = [r for r in mine if r.get("suite") == "speed"]
    if not speeds:
        return "The newest model test saved no speed numbers."
    model = str(([r for r in speeds if r.get("sweep")] or speeds)[0].get("model") or "the model")
    picked = sorted((r for r in speeds if r.get("model") == model),
                    key=lambda r: r.get("ctx", 0))
    words = report(model, [window_row(r.get("ctx", 0), r) for r in picked])
    scores = [score_line(SUITE_WORDS[r["suite"]], r) for r in mine
              if r.get("suite") in SUITE_WORDS and r.get("model") == model]
    return "\n".join([words] + scores)


def chat_results() -> str:
    p = progress()
    if p.get("state") == "done" and p.get("words"):
        return str(p["words"])
    return stored_report()


def chat_stop() -> str:
    if stop():
        return "I will stop the model test after the step being measured now."
    return "There is no model test running to stop."
