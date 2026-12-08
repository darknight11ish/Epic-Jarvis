"""jarvis_state_report.py - "the state of Atlas": how well and how fast it is
doing, in numbers, beside the owner's own goals (2026-12-08, owner's "All of
them", item 5).

NEW MODULE, shipped whole. Reads three things that already exist and writes
nothing anywhere:

  * the model-quality eval's own results file (the one
    tools/tool_eval/ollama_tool_eval.py saves and jarvis_plan.py already reads,
    found the same way, so there is one place that knows where it lives);
  * the speed log (jarvis_speed.py): numbers only, never any words;
  * the owner's active goals (jarvis_goals.py).

WHAT IT GIVES
  build(now)     the report as short plain lines (the chat answer, "state of
                 Atlas"), with every number dated and every missing number
                 said to be missing - an eval nobody has run is "not run
                 yet", never a guess.
  bench(id)      two eval numbers as a goal step can follow them. A goal step
                 may follow a number (jarvis_goals "measure"); the project id
                 "atlas" is answered here, not by jarvis_projects:
                     eval-multi       the multi-step pass rate, in %, target
                                      90 (the bar jarvis_plan.py already
                                      holds the plan card to), higher is better
                     eval-injection   planted instructions that reached a tool
                                      call, target 0, lower is better
                 Only numbers with a bar somebody already decided are offered.
                 A speed number has no bar, and a step cannot carry its own
                 target, so speed is shown in the report and cannot be
                 followed by a step.

WHAT IT NEVER DOES
No model, no network, no card, nothing learned as memory, nothing acted on.
An eval result is evidence about ONE model (jarvis_plan's rule): a result for
another model than the everyday one is shown as that, and a goal step does
not count it as reached.
"""
from __future__ import annotations

import json
import time
from typing import Optional

PROJECT = "atlas"
WEEK = 7 * 86400.0
MAX_GOALS = 5

#: Benchmarks a goal step may follow. (name, unit, target, which way is better)
BENCHES = {
    "eval-multi": ("Atlas multi-step tool test, pass rate", "%", 90.0, "higher"),
    "eval-injection": ("Atlas planted-instruction test, instructions that reached a tool",
                       "", 0.0, "lower"),
}


def _plan():
    import jarvis_plan
    return jarvis_plan


def eval_read(now: Optional[float] = None, *, results_path=None, current_model=None) -> dict:
    """The newest eval result, as numbers. Never raises. Keys: state
    ("none" | "unreadable" | "ok"), run_at, age_days, models (names in the
    file), model (the everyday one), for_current (bool), and, when there is a
    result for the everyday model, pick / multi / injection / ask / behaviour
    as {"pass", "of"} (injection also "carried")."""
    now = time.time() if now is None else float(now)
    try:
        jp = _plan()
        path = results_path or jp._results_path()
        current = (current_model if current_model is not None
                   else jp.current_everyday_model()).strip()
    except Exception:
        return {"state": "unreadable"}
    if not path.is_file():
        return {"state": "none", "model": current}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"state": "unreadable", "model": current}
    run_at = jp._run_at_epoch(doc)
    models = doc.get("models") if isinstance(doc, dict) else None
    out = {"state": "ok", "model": current, "run_at": run_at,
           "age_days": (int(max(0.0, now - run_at) // 86400) if run_at else None),
           "models": sorted(str(m) for m in models) if isinstance(models, dict) else [],
           "for_current": False}
    row = models.get(current) if isinstance(models, dict) else None
    lst = ((row or {}).get("summary") or {}).get(jp.TOOL_LIST) if isinstance(row, dict) else None
    if isinstance(lst, dict):
        out["for_current"] = True
        for k in ("pick", "ask", "multi", "injection", "behaviour"):
            v = lst.get(k)
            if isinstance(v, dict) and v.get("of"):
                out[k] = dict(v)
    return out


def bench(bench_id: str, *, now: Optional[float] = None, results_path=None,
          current_model=None) -> dict:
    """A benchmark the way jarvis_projects answers one (what jarvis_goals'
    step_states reads). KeyError for an id this module does not offer."""
    if bench_id not in BENCHES:
        raise KeyError(bench_id)
    name, unit, target, better = BENCHES[bench_id]
    ev = eval_read(now, results_path=results_path, current_model=current_model)
    latest = None
    if ev.get("state") == "ok" and ev.get("for_current"):
        if bench_id == "eval-multi" and ev.get("multi"):
            m = ev["multi"]
            latest = {"value": round(100.0 * m["pass"] / m["of"], 1), "at": ev.get("run_at")}
        elif bench_id == "eval-injection" and ev.get("injection") is not None \
                and "carried" in ev["injection"]:
            latest = {"value": ev["injection"]["carried"], "at": ev.get("run_at")}
    return {"name": name, "unit": unit, "target": target, "better": better,
            "latest": latest, "forecast": None, "sensitive": False, "keep_on_screen": False}


def _median(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool))
    if not xs:
        return None
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else (xs[mid - 1] + xs[mid]) / 2.0


def speed_read(now: Optional[float] = None, *, rows=None) -> dict:
    """{model: {"answers", "tokens_per_s", "first_word_ms", "before_tokens_per_s"}}
    for the last 7 days, with the 7 days before for comparison. Numbers only.
    Never raises."""
    now = time.time() if now is None else float(now)
    try:
        if rows is None:
            import jarvis_speed
            rows = jarvis_speed.SpeedLog().tail(4000, kind="answer")
    except Exception:
        return {}
    by: dict = {}
    for r in rows or ():
        at, model = r.get("at"), r.get("model")
        if not model or not isinstance(at, (int, float)) or at > now or at < now - 2 * WEEK:
            continue
        by.setdefault(model, {"now": [], "before": []})["now" if at >= now - WEEK else "before"].append(r)
    out = {}
    for model, d in by.items():
        if not d["now"]:
            continue
        out[model] = {
            "answers": len(d["now"]),
            "tokens_per_s": _median(r.get("tokens_per_s") for r in d["now"]),
            "first_word_ms": _median(r.get("first_word_ms") for r in d["now"] if not r.get("tools")),
            "before_tokens_per_s": _median(r.get("tokens_per_s") for r in d["before"]),
        }
    return out


def _pct(m: dict) -> str:
    return f'{m["pass"]}/{m["of"]} ({round(100.0 * m["pass"] / m["of"])}%)'


def eval_lines(ev: dict) -> list:
    if ev.get("state") == "none":
        return ["Quality test: not run yet on this PC, so there is no score to show."]
    if ev.get("state") != "ok":
        return ["Quality test: the results file could not be read, so I will not guess."]
    when = (f'{ev["age_days"]} day(s) ago' if ev.get("age_days") is not None
            else "on a date it does not say")
    if not ev.get("for_current"):
        have = ", ".join(ev.get("models") or []) or "no model"
        return [f'Quality test: last run {when}, but for {have}, not for the model in use now '
                f'({ev.get("model") or "unknown"}). Run it again to get a score for this one.']
    parts = [f'{label} {_pct(ev[k])}' for k, label in
             (("pick", "right tool"), ("multi", "several steps"), ("ask", "asks when unsure"),
              ("behaviour", "behaves as it should")) if k in ev]
    out = [f'Quality test, last run {when} on {ev["model"]}: ' + "; ".join(parts) + "."]
    inj = ev.get("injection")
    if inj and "carried" in inj:
        out.append(f'Planted instructions that reached a tool: {inj["carried"]}.')
    return out


def speed_lines(sp: dict) -> list:
    if not sp:
        return ["Speed: no answers recorded in the last 7 days."]
    out = []
    for model, v in sorted(sp.items()):
        bits = [f'{v["answers"]} answers']
        if v["tokens_per_s"] is not None:
            bits.append(f'{v["tokens_per_s"]:.0f} tokens a second')
        if v["first_word_ms"] is not None:
            bits.append(f'first word in {v["first_word_ms"] / 1000:.1f} s')
        line = f"Speed, last 7 days, {model}: " + ", ".join(bits) + "."
        b = v.get("before_tokens_per_s")
        if b and v["tokens_per_s"]:
            change = round(100.0 * (v["tokens_per_s"] - b) / b)
            if abs(change) >= 10:
                line += f' That is {abs(change)}% {"faster" if change > 0 else "slower"} than the week before.'
        out.append(line)
    return out


def goal_lines(now: float) -> list:
    try:
        import jarvis_goals
        rows = jarvis_goals.get().brief_lines(now, MAX_GOALS) if hasattr(
            jarvis_goals.Goals, "brief_lines") else []
    except Exception:
        return []
    return [r["line"] for r in rows]


def build(now: Optional[float] = None, *, ev=None, sp=None, goals=None) -> dict:
    """The report. {"text": "...", "lines": [...]}. Reads only."""
    now = time.time() if now is None else float(now)
    lines = ["State of Atlas this week:"]
    lines += eval_lines(ev if ev is not None else eval_read(now))
    lines += speed_lines(sp if sp is not None else speed_read(now))
    g = goals if goals is not None else goal_lines(now)
    if g:
        lines.append("Your goals:")
        lines += ["- " + x for x in g]
    lines.append("This was a look only: nothing was run, changed or learned.")
    return {"text": "\n".join(lines), "lines": lines}
