"""jarvis_model_test.py - "test this model": how big a window can it really use?

THE OWNER'S ASK (2026-12-21): one "Test this model" flow, started from chat,
ending in a plain verdict. This is its first step, the WINDOW SWEEP: the same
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

import contextlib
import threading
import time
import uuid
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


def _preset_context(model: str) -> Optional[int]:
    """The window the current preset would give this model, when it is the
    preset's model; else None."""
    try:
        import jarvis_model_lab as L
        base = L.baseline()
        if base.get("ok") and _bench()._same(str(base.get("model") or ""), model):
            return int(base.get("context") or 0) or None
    except Exception:                                           # noqa: BLE001
        pass
    return None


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


def run(model: str, *, low: Optional[int] = None, high: Optional[int] = None,
        post=None, get=None, show=None, smi=None, clock=None, spawn=None,
        store=None) -> dict:
    """The whole sweep: pause what is loaded, measure on a throwaway server,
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
        server = B.start_throwaway(choice=choice, spawn=spawn, get=get, clock=clock)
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
        if not store_rows(model, rows, results, identity=identity, choice=choice,
                          store=store, preset_ctx=_preset_context(model),
                          ollama_version=B.ollama_version(url, get=get) or ""):
            notes.append("The numbers could not be saved to disk.")
        outcome.update(ok=any(r["ok"] for r in rows), rows=rows,
                       words=report(model, rows, stopped))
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


def _ask_card(model: str, sizes: str, gate: Optional[Callable] = None) -> dict:
    """The existing approval gate, asked in code. A gate that cannot answer is a no."""
    prompt = (f"Test {model} at {sizes} of window size. It unloads the model Atlas is "
              "using while it runs, so Atlas may not answer until it finishes, then "
              "puts it back. It never changes which model Atlas uses.")
    detail = {"model": model, "sizes": sizes}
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


def _listed():
    """Show the test in the progress list with its size count, if this PC has one."""
    def read():
        p = progress()
        return {"step": int(p.get("done") or 0) + 1, "of": p.get("of"), "timed": True}
    try:
        import jarvis_task_control as TC
        return TC.busy("model_test", "Testing a model", read=read)
    except Exception:                                           # noqa: BLE001
        return contextlib.nullcontext()


def chat_start(model: str, *, low: Optional[int] = None, high: Optional[int] = None,
               gate=None, busy=None, runner=None, spawn=True) -> str:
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
        verdict = _ask_card(model, sizes, gate)
        if not verdict["allowed"]:
            _CHAT["note"] = "Not run: the approval card was not approved" + (
                f" ({verdict['why']})." if verdict["why"] else ".")
            return
        again = _refusal(model, busy)
        if again:
            _CHAT["note"] = f"Not run: {again.rstrip('.')}."
            return
        with _listed():
            (runner or (lambda m, lo, hi: run(m, low=lo, high=hi)))(model, low, high)

    if spawn:
        threading.Thread(target=work, daemon=True).start()
    else:
        work()
    return (f"I have put one approval card in front of you. Nothing is tested until you "
            f"approve it. I would test {model} at {sizes}, writing speed in an empty and "
            "a nearly full chat, and how much fits on the graphics cards. It can take a "
            "long while and Atlas may not answer meanwhile. Ask \"how is the model test "
            "going?\" any time.")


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
    picked = sorted((r for r in rows if r.get("run") == newest), key=lambda r: r.get("ctx", 0))
    table = [window_row(r.get("ctx", 0), r) for r in picked]
    return report(str(picked[0].get("model") or "the model"), table)


def chat_results() -> str:
    p = progress()
    if p.get("state") == "done" and p.get("words"):
        return str(p["words"])
    return stored_report()


def chat_stop() -> str:
    if stop():
        return "I will stop the model test after the size being measured now."
    return "There is no model test running to stop."
