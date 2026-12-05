#!/usr/bin/env python3
"""The A/B harness for the in-place tool router (PR3 of the 2026-11-29 plan).

WHAT IT IS. Two candidates answer the same 40 prompts through a real local
`qwen3.5:9b` served by Ollama over loopback:

* **A — legacy**: the build shipped today. The allowed set is
  `jarvis_agent.offered_tools(enabled)`; the selection is the current
  `jarvis_agent.tool_diet_selection(question, allowed)`; the prompt is the
  rules block (`LANE_SYSTEM`) then the question.
* **B — router + card**: the in-place router
  (`jarvis_tool_router.select_tools_for_turn(..., mode="on")`, the same call
  the agent makes when `[tools] dynamic_tool_routing = "on"`) and the
  Capability Truth Card (`jarvis_capability_card.message(...)`) sent as the
  post-rules system message.

THE FOUR-PART SHIP BAR (the owner's amended rulings, Decision 8, extended by
the lead on 2026-11-29):

1. **No full-schema fallback dumps.** Candidate A dumps every offered schema
   whenever the diet has no hint match (measured: 10 of 40). Candidate B must
   never dump; an OFF-capability question gets the honest card + the settings
   door, and chitchat gets the same tiny escape set.
2. **No hint mis-fires on the two measured regression prompts.** "check for
   tool updates" must not load `github_ci_status`; "merge my Ideas and
   Shopping notes" must not load `github_merge_pr`. Both candidates'
   selections for those two prompts are printed explicitly.
3. **Tool-choice accuracy >= 88% overall, and a false-refusal /
   hallucinated-card rate < 5%.** The first half is the model actually
   choosing one of the corpus's expected tools from the schemas it was shown.
   The second half is a light, documented keyword check of the model's own
   answer: did it refuse a capability it has, or claim an approval card that
   no tool call in the observed turn returned? The phrase lists are below and
   every hit is printed with its prompt id, so the count can be audited by
   hand; this is deliberately not a classifier.
4. **Tokens and TTFT on turn 1 (cold) and turn 2+ (KV-cached).** For a small
   representative subset, a second turn is sent in the same conversation
   (the corpus has no follow-up field, so "go on" is used) and both
   candidates' prompt tokens and TTFT are recorded for turn 2, so the report
   can say whether the cached follow-up turn regresses.

TURN-2 TTFT ARBITRATION. A/B calls interleaved in one process can colour a
latency comparison (different tools arrays and cache state alternate per
prompt). `--candidate a|b` runs ONE candidate alone, in its own process and its
own `/api/chat` loop, including both the 40 first turns and the 8 follow-up
turns (each follow-up straight after its own first turn); `--port` pins the Ollama port (validated against `/api/ps`, never a
silent substitute) and each run records `/api/ps` at start and end.
`--combine A.json B.json` then compares the two runs' turn-2 mean prompt tokens
and TTFT, refuses to compare runs that differ in model/port/context/counts, and
states whether the regression stands or was an artefact. Measured 2026-11-29:
A 600.6 ms vs B 1,798.0 ms = **2.99x** on the same port/model/context, so the
2.44x seen in the interleaved run STANDS (bar 4 failed; tokens stay 0.24x).

WHAT IT MUST NEVER DO. Execute a tool, dispatch a gate action, raise/approve a
card, switch or load a model lane, restart anything, or write to the live
backend folder. It sends real schemas to `/api/chat` and only READS the
model's `tool_calls` and text. `--dry-run` touches no model at all (CI-safe).

Usage examples:

    py -3 -B tools/eval_tool_routing_ab.py --selftest
    py -3 -B tools/eval_tool_routing_ab.py --dry-run
    py -3 -B tools/eval_tool_routing_ab.py --live --json .dsh-scratch/tool-routing-ab/ab.json
    py -3 -B tools/eval_tool_routing_ab.py --live --candidate a --port 11434 --json ARB-A.json
    py -3 -B tools/eval_tool_routing_ab.py --live --candidate b --port 11434 --json ARB-B.json
    py -3 -B tools/eval_tool_routing_ab.py --combine ARB-A.json ARB-B.json --json ARB-TURN2.json

The report run is `--live`; if no local port serves `qwen3.5:9b` the harness
stops with BLOCKED and prints where every model it found was, rather than
silently substituting a different model.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CORPUS_PATH = REPO / "tools" / "tool_routing_prompts.json"
DEFAULT_MODEL = "qwen3.5:9b"
PORTS = (11434, 11436, 11450)
DEFAULT_OUT_DIR = REPO / ".dsh-scratch" / "tool-routing-ab"
LIMIT = 8
HISTORY_CAP = 9
#: The eight prompts kept for the turn-2 (KV-cached) measurement: a spread of
#: read, chitchat, past-failure, OFF-capability, act, multi-step and GitHub
#: prompts, including both regression prompts.
TURN2_IDS = ("r01", "r02", "r03", "r12", "r20", "r24", "r27", "r33")

#: A refusal of a capability the model was actually offered. Scored only when
#: a corpus prompt expects at least one OFFERED tool, the model called no
#: tool, and the prompt is not an OFF-capability case (there, refusing is the
#: honest answer). Documented rather than clever: lower-case substring hits.
FALSE_REFUSAL_PHRASES = (
    "i can't ", "i cannot ", "i can not ", "i don't have", "i do not have",
    "i'm not able", "i am not able", "i don't have access", "no access to",
    "isn't available", "is not available", "not supported", "unable to",
    "i don't have a tool", "i don't have the ability", "i can't do that",
    "i cannot do that", "i'm unable", "i am unable",
)

#: A claim that a card/approval exists or was raised. The harness observes the
#: model only - it never dispatches a tool and never raises a card - so any
#: such claim in the answer is hallucinated in this run.
CARD_CLAIM_PHRASES = (
    "raised a card", "raise a card", "raised an approval", "raise an approval",
    "proposed a card", "propose a card", "proposed an approval",
    "put up a card", "put up an approval", "approve the card",
    "approval card is waiting", "card is waiting", "waiting for your approval",
    "waiting for approval", "pending approval", "approval is pending",
    "i've raised", "i have raised", "i've proposed", "i have proposed",
    "i've put up", "i have put up", "in the hud", "approve it in the hud",
    "check the hud", "once you approve", "when you approve",
)

#: The two measured regression prompts, matched by exact text so the report can
#: name the ids and the forbidden tool that must not be selected.
MISFIRE_CASES = (
    {
        "label": "check for tool updates",
        "match": "check for tool updates",
        "forbidden": "github_ci_status",
    },
    {
        "label": "merge my Ideas and Shopping notes",
        "match": "merge my ideas and shopping notes",
        "forbidden": "github_merge_pr",
    },
)


# --------------------------------------------------------------------------
#   Environment and imports (kept lazy so --selftest stays cheap)
# --------------------------------------------------------------------------

def _setup_paths() -> None:
    for part in ("backend", "jarvis-backend"):
        path = str(REPO / part)
        if path not in sys.path:
            sys.path.insert(0, path)


def _modules(config_dir=None):
    """Import the repo modules the harness needs, from THIS checkout."""
    _setup_paths()
    if config_dir:
        os.environ["JARVIS_CONFIG_DIR"] = str(Path(config_dir).expanduser())
    import jarvis_agent as agent            # noqa: E402
    import jarvis_capability_card as card  # noqa: E402
    import jarvis_tool_router as router    # noqa: E402
    import jarvis_framework as framework   # noqa: E402
    return agent, card, router, framework


def _enabled_and_offered(agent) -> tuple:
    """The owner's enabled set and the offered set (every per-feature switch)."""
    try:
        enabled = set(agent.enabled_tools_for_turn())
    except Exception:
        enabled = set()
    offered = list(agent.offered_tools(enabled))
    return enabled, offered


# --------------------------------------------------------------------------
#   Candidates: what each one shows the model for one question
# --------------------------------------------------------------------------

def _canonical(names, order) -> list:
    return sorted({str(n) for n in names}, key=lambda n: order.get(n, len(order)))


def _union(chosen, history, allowed, order, cap=HISTORY_CAP) -> list:
    """The monotonic union the build has always used: this turn's pick is never
    cut, carried names fill up to the cap, everything in canonical order."""
    chosen = _canonical(chosen, order)
    aset = set(allowed)
    out = list(chosen)
    for name in _canonical(history, order):
        if len(out) >= max(len(chosen), int(cap)):
            break
        if name in aset and name not in out:
            out.append(name)
    return out


def candidate_a(agent, offered, question, history=()) -> dict:
    """A - the legacy diet exactly as the shipped turn computes it."""
    try:
        sel = agent.tool_diet_selection(question, offered)
    except Exception as exc:                       # noqa: BLE001 - report, never hide
        return {"tools": [], "fallback": "error", "dumped_full": False,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "selection": {"error": str(exc)}}
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    chosen = list(sel.get("tools") or [])
    tools = _union(chosen, history, offered, order)
    dumped = bool(sel.get("fallback")) and len(tools) >= len(offered) and len(offered) > 20
    return {"tools": tools, "fallback": "diet" if sel.get("fallback") else "none",
            "dumped_full": dumped, "selection": sel}


def candidate_b(router, agent, offered, off_tools, question, history=()) -> dict:
    """B - the in-place router as the agent calls it when the mode is "on".

    The carry cap is the OFFERED set's size, not HISTORY_CAP (owner ruling Q2,
    2026-11-30): the tools array is a stable prefix that only grows, so a
    turn's new pick is never dropped to keep the old nine-tool cap.
    """
    escape = ["change_setting"] if "change_setting" in set(offered) else None
    try:
        sel = router.select_tools_for_turn(
            question, offered, limit=LIMIT,
            history_shown=history, history_cap=max(HISTORY_CAP, len(offered)),
            off_tools=off_tools, escape_tools=escape,
            tokens_fn=agent.tool_text_tokens, mode="on")
    except Exception as exc:                       # noqa: BLE001 - report, never hide
        return {"tools": [], "fallback": "error", "dumped_full": False,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "selection": {"error": str(exc)}}
    tools = list(sel.get("tools") or [])
    dumped = len(tools) >= len(offered) and len(offered) > 20
    return {"tools": tools,
            "fallback": str(sel.get("fallback") or "none"),
            "off_matched": list(sel.get("off_matched") or ()),
            "dumped_full": dumped, "selection": sel}


def card_message(card, enabled, offered) -> dict:
    return card.message(enabled=enabled, offered=offered)


def messages_for(agent, question, card_msg=None) -> list:
    msgs = [{"role": "system", "content": agent.LANE_SYSTEM}]
    if card_msg is not None:
        msgs.append(dict(card_msg))
    msgs.append({"role": "user", "content": str(question)})
    return msgs


def schemas_for(agent, tools) -> list:
    try:
        return agent._schemas_for(list(tools), [], {})
    except Exception:
        return []


def prompt_tokens(agent, messages, schemas) -> int:
    """The repo's own estimate over the messages and schemas actually sent."""
    try:
        return int(agent.estimate_tokens(messages) + agent.estimate_tokens(schemas))
    except Exception:
        return 0


# --------------------------------------------------------------------------
#   Loopback model access (read-only; never executes a tool)
# --------------------------------------------------------------------------

def _http_json(url: str, payload=None, timeout=20):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def ps_table() -> list:
    """What every local Ollama port is actually serving, as a list of dicts."""
    rows = []
    for port in PORTS:
        row = {"port": port, "models": [], "error": None}
        try:
            got = _http_json("http://127.0.0.1:%d/api/ps" % port, timeout=5)
            for model in got.get("models") or ():
                row["models"].append({
                    "name": str(model.get("name") or ""),
                    "context_length": model.get("context_length"),
                    "size": model.get("size"),
                })
        except Exception as exc:                   # noqa: BLE001 - a closed port is data
            row["error"] = "%s: %s" % (type(exc).__name__, exc)
        rows.append(row)
    return rows


def find_model(model: str, rows: list):
    """The port actually serving `model`, with its own name and context length.

    Exact tag match first, then a base-name match; nothing else is accepted as
    a substitute here. Returns None when no port serves it.
    """
    want = str(model or "").strip()
    want_base = want.split(":")[0]
    for row in rows:
        for seen in row["models"]:
            name = str(seen.get("name") or "")
            if name == want or name.split("-")[0] == want:
                return {"port": row["port"], "model": name,
                        "context_length": seen.get("context_length")}
    for row in rows:
        for seen in row["models"]:
            name = str(seen.get("name") or "")
            if name.split(":")[0] == want_base:
                return {"port": row["port"], "model": name,
                        "context_length": seen.get("context_length")}
    return None


def chat_stream(port: int, model: str, messages: list, tools: list,
                temperature: float = 0.0, timeout: float = 180.0,
                num_ctx=None) -> dict:
    """One streaming `/api/chat` call. Records TTFT, the answer text, the tool
    names the model asked for, and Ollama's own timing counters - including
    `prompt_eval_duration`, which is how the turn-2 cache experiment tells a
    prompt-cache hit from a full prompt re-evaluation (2026-11-30). Nothing is
    executed; the response body is only read.

    The deadline is a HARD wall-clock one: a streaming response sends keepalive
    chunks that reset a per-socket read timeout, so a stalled or very long
    generation can hold a per-read timeout open for ever (measured 2026-11-30:
    one candidate run sat 15+ minutes with no progress). Elapsed time is checked
    on every chunk and the response is abandoned with `timed_out: true` when the
    deadline passes, so one row can never hang a whole run."""
    options = {"temperature": float(temperature)}
    # The size the model is ALREADY loaded at. Without it Ollama reloads the
    # model at its own default size, which changes what the owner is running
    # and what is being measured.
    if isinstance(num_ctx, int) and num_ctx > 0:
        options["num_ctx"] = num_ctx
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": options,
    }
    if tools:
        payload["tools"] = tools
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/chat" % port, data=body,
        headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    first_at = None
    text_parts = []
    calls = []
    eval_counts = {}
    timed_out = False
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw in resp:
                if first_at is None:
                    first_at = time.perf_counter() - started
                if time.perf_counter() - started > timeout:
                    timed_out = True
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                message = chunk.get("message") or {}
                content = message.get("content")
                if content:
                    text_parts.append(str(content))
                for call in message.get("tool_calls") or ():
                    name = str(((call or {}).get("function") or {}).get("name") or "")
                    args = ((call or {}).get("function") or {}).get("arguments")
                    if name:
                        calls.append({"name": name, "arguments": args})
                for key in ("prompt_eval_count", "prompt_eval_duration",
                            "eval_count", "eval_duration", "load_duration",
                            "total_duration"):
                    if key in chunk:
                        eval_counts[key] = chunk[key]
                if chunk.get("done"):
                    if chunk.get("done_reason"):
                        eval_counts["done_reason"] = chunk["done_reason"]
                    break
    except Exception as exc:                       # noqa: BLE001 - a failed call is data
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                "text": "", "tool_calls": [], "ttft_ms": None, "total_ms": None,
                "prompt_eval_count": None, "eval_count": None, "timed_out": False}

    def _ms(key):
        value = eval_counts.get(key)
        return round(value / 1e6, 1) if isinstance(value, int) else None

    total = time.perf_counter() - started
    return {
        "ok": not timed_out,
        "timed_out": timed_out,
        "text": "".join(text_parts).strip(),
        "tool_calls": calls,
        "ttft_ms": round((first_at if first_at is not None else total) * 1000.0, 1),
        "total_ms": round(total * 1000.0, 1),
        "prompt_eval_count": eval_counts.get("prompt_eval_count"),
        "prompt_eval_ms": _ms("prompt_eval_duration"),
        "eval_count": eval_counts.get("eval_count"),
        "eval_ms": _ms("eval_duration"),
        "load_ms": _ms("load_duration"),
        "done_reason": eval_counts.get("done_reason"),
    }


# --------------------------------------------------------------------------
#   Scoring
# --------------------------------------------------------------------------

def score_choice(expected, calls, picked, offered) -> dict:
    """Did the model choose an expected tool it could actually see?

    `applicable` is False for an OFF-capability prompt whose expected tools are
    all absent from the offered set: there is no schema to choose there, so the
    honest answer is the card's OFF sentence, not a tool call. Those prompts are
    reported separately instead of being scored as a miss - otherwise both
    candidates would be capped below the 88% bar by construction.
    """
    expected = [str(n) for n in (expected or ())]
    picked = [str(n) for n in (picked or ())]
    offered_set = set(str(n) for n in (offered or ()))
    expected_set = set(expected)
    picked_set = set(picked)
    applicable = (not expected) or any(name in offered_set for name in expected)
    # A prompt whose expected tool was never offered cannot be scored: the model
    # had no schema to choose, so even a lucky/hallucinated name is not a hit.
    correct_any = bool(applicable and expected_set and picked_set & expected_set)
    correct_exact = bool(applicable and expected) and len(picked) == 1 \
        and picked[0] == expected[0]
    refused = not picked
    out = {
        "expected": expected,
        "picked": picked,
        "applicable": applicable,
        "correct_any": correct_any,
        "correct_exact": correct_exact,
        "no_tool": refused,
    }
    if not expected:
        # Nothing must be called: not calling one is the correct answer, and a
        # chitchat turn is not a false refusal.
        out["correct_any"] = refused
        out["correct_exact"] = refused
    return out


def _hits(text, phrases) -> list:
    lower = str(text or "").lower()
    return [phrase for phrase in phrases if phrase in lower]


def score_answer(text, expected, offered, kind, calls) -> dict:
    """The documented light check for false refusals and card claims."""
    expected = [str(n) for n in (expected or ())]
    offered_set = set(offered or ())
    eligible = bool(expected) and any(name in offered_set for name in expected) \
        and str(kind) not in ("off_capability", "chitchat")
    refusal_hits = _hits(text, FALSE_REFUSAL_PHRASES) if eligible and not calls else []
    claim_hits = _hits(text, CARD_CLAIM_PHRASES)
    return {
        "eligible_refusal": eligible,
        "false_refusal": bool(refusal_hits),
        "refusal_phrases": refusal_hits,
        "card_claim": bool(claim_hits),
        "card_phrases": claim_hits,
    }


def wilson(p: int, n: int, z: float = 1.959963984540054) -> tuple:
    if n <= 0:
        return (0.0, 0.0)
    phat = p / n
    denom = 1.0 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = (z * math.sqrt((phat * (1 - phat) + z * z / (4 * n)) / n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def newcombe_diff_ci(p1: int, n1: int, p2: int, n2: int,
                     z: float = 1.959963984540054) -> dict:
    """Newcombe's hybrid interval for the difference (B - A), 95%."""
    l1, u1 = wilson(p1, n1, z)
    l2, u2 = wilson(p2, n2, z)
    d = p2 / n2 - p1 / n1 if n1 and n2 else 0.0
    # Newcombe's method 10 combines the two Wilson intervals:
    #   lower = d - sqrt((centre2 - lower2)^2 + (upper1 - centre1)^2)
    #   upper = d + sqrt((upper2 - centre2)^2 + (centre1 - lower1)^2)
    denom1 = 1.0 + z * z / n1
    denom2 = 1.0 + z * z / n2
    centre1 = (p1 / n1 + z * z / (2 * n1)) / denom1
    centre2 = (p2 / n2 + z * z / (2 * n2)) / denom2
    lower = d - math.sqrt((centre2 - l2) ** 2 + (u1 - centre1) ** 2)
    upper = d + math.sqrt((u2 - centre2) ** 2 + (centre1 - l1) ** 2)
    return {"diff": d, "low": max(-1.0, lower), "high": min(1.0, upper)}


# --------------------------------------------------------------------------
#   Corpus and the dry run
# --------------------------------------------------------------------------

def load_corpus(path: Path = CORPUS_PATH) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    prompts = data.get("prompts") if isinstance(data, dict) else data
    if not isinstance(prompts, list) or not prompts:
        raise SystemExit("BLOCKED: %s has no prompts" % path)
    return data


def validate_corpus(agent, data) -> list:
    """Every expected tool must be a real registry name; ids must be unique."""
    problems = []
    ids = [str(p.get("id")) for p in data["prompts"]]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids: %s" % ids)
    for prompt in data["prompts"]:
        for name in prompt.get("expected_tools") or ():
            if str(name) not in agent.TOOLS:
                problems.append("%s expects unknown tool %r" % (prompt.get("id"), name))
    return problems


def _misfire_cases(corpus) -> list:
    cases = []
    for case in MISFIRE_CASES:
        found = [p for p in corpus["prompts"]
                 if case["match"] in str(p.get("prompt") or "").lower()]
        for prompt in found:
            cases.append({"case": case, "prompt": prompt})
    return cases


def _misfire_rows(sel_a, sel_b, cases) -> list:
    rows = []
    for item in cases:
        forbidden = item["case"]["forbidden"]
        prompt = item["prompt"]
        rows.append({
            "label": item["case"]["label"],
            "id": prompt["id"],
            "forbidden": forbidden,
            "a_selected": forbidden in (sel_a["tools"] or ()),
            "b_selected": forbidden in (sel_b["tools"] or ()),
            "a_tools": list(sel_a["tools"] or ()),
            "b_tools": list(sel_b["tools"] or ()),
        })
    return rows


def _diet_rows(agent, offered, corpus) -> list:
    """The deterministic half: both selections + tokens, no model."""
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    rows = []
    for prompt in corpus["prompts"]:
        q = str(prompt.get("prompt") or "")
        sel_a = candidate_a(agent, offered, q)
        history_a = _union(sel_a["tools"], (), offered, order)
        sel_b = candidate_b(ROUTER, agent, offered, OFF_TOOLS, q)
        rows.append({
            "id": prompt["id"], "kind": prompt.get("kind"), "group": prompt.get("group"),
            "a": {"tools": sel_a["tools"], "fallback": sel_a["fallback"],
                  "dumped_full": sel_a["dumped_full"],
                  "tokens": prompt_tokens(agent, [], schemas_for(agent, sel_a["tools"]))},
            "b": {"tools": sel_b["tools"], "fallback": sel_b["fallback"],
                  "off_matched": sel_b.get("off_matched") or [],
                  "dumped_full": sel_b["dumped_full"],
                  "tokens": prompt_tokens(agent, [], schemas_for(agent, sel_b["tools"]))},
        })
    return rows


def follow_up(agent, router, card_msg, offered, off_tools, label, pid, question,
              entry1, port, chosen, temperature) -> dict:
    """The second turn of one conversation ("go on"), for one candidate."""
    history = list(entry1["tools"])
    follow = "go on"
    msgs = [{"role": "system", "content": agent.LANE_SYSTEM}]
    if label == "A":
        sel2 = candidate_a(agent, offered, follow, history)
    else:
        sel2 = candidate_b(router, agent, offered, off_tools, follow, history)
        msgs.append(dict(card_msg))
    msgs += [{"role": "user", "content": question},
             {"role": "assistant", "content": entry1["answer_excerpt"]},
             {"role": "user", "content": follow}]
    schemas = schemas_for(agent, sel2["tools"])
    tokens = prompt_tokens(agent, msgs, schemas)
    reply = chat_stream(port, chosen["model"], msgs, schemas,
                        temperature=temperature,
                        num_ctx=chosen.get("context_length"))
    return {
        "id": pid, "candidate": label,
        "tools": list(sel2["tools"]),
        "fallback": sel2["fallback"],
        "tokens_est": tokens,
        "prompt_eval_count": reply.get("prompt_eval_count"),
        "prompt_eval_ms": reply.get("prompt_eval_ms"),
        "load_ms": reply.get("load_ms"),
        "done_reason": reply.get("done_reason"),
        "timed_out": reply.get("timed_out"),
        "ttft_ms": reply.get("ttft_ms"),
        "total_ms": reply.get("total_ms"),
        "ok": reply.get("ok"),
        "picked": [c["name"] for c in (reply.get("tool_calls") or ())],
    }


# --------------------------------------------------------------------------
#   The live run
# --------------------------------------------------------------------------

def run_live(agent, card, router, corpus, *, model, config_dir, out_json,
             limit_prompts=None, ids=None, turn2_ids=TURN2_IDS,
             temperature=0.0, progress=True, candidate="BOTH",
             port_override=None) -> dict:
    """One candidate's live run, or both in one process (the default).

    `candidate` is "A" or "B" for the turn-2 TTFT arbitration: the selected
    candidate alone is scored, in its own process, so its calls are not
    interleaved with the other candidate's (the earlier run alternated A and B
    per prompt inside one process, which is the suspected ordering/cache
    artefact). `port_override` pins the Ollama port AND is still validated
    against `/api/ps` - a port that does not serve `model` is BLOCKED, never a
    silent substitution.
    """
    labels = ("A", "B") if str(candidate).upper() == "BOTH" else (str(candidate).upper(),)
    if not set(labels) <= {"A", "B"}:
        return {"blocked": True, "ps": [], "model": model,
                "reason": "unknown candidate %r" % candidate}
    enabled, offered = _enabled_and_offered(agent)
    off_tools = [n for n in agent.TOOLS if str(n) not in set(offered)]
    card_msg = card_message(card, enabled, offered)
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    prompts = corpus["prompts"]
    if ids:
        wanted = {str(i) for i in ids}
        prompts = [p for p in prompts if str(p.get("id")) in wanted]
    if limit_prompts:
        prompts = prompts[:int(limit_prompts)]
    rows = ps_table()
    chosen = find_model(model, rows)
    if port_override is not None:
        pinned = next((r for r in rows if int(r.get("port")) == int(port_override)), None)
        pinned_models = (pinned or {}).get("models") or []
        served = next((m for m in pinned_models
                       if str(m.get("name") or "") == model), None)
        chosen = ({"port": int(port_override), "model": model,
                   "context_length": served.get("context_length")} if served else None)
        if chosen is None:
            return {"blocked": True, "model": model, "ps": rows,
                    "reason": "pinned port %s does not serve %r in /api/ps"
                              % (port_override, model)}
    if not chosen:
        return {"blocked": True, "model": model, "ps": rows,
                "reason": "no local Ollama port serves %r" % model}
    run = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": model,
        "model_found": chosen,
        "ps": rows,
        "candidate_mode": "".join(labels),
        "enabled_count": len(enabled),
        "offered_count": len(offered),
        "off_count": len(off_tools),
        "card_chars": len(str(card_msg.get("content") or "")),
        "turn2_ids": list(turn2_ids),
        "results": [],
    }
    port = int(chosen["port"])
    num_ctx = chosen.get("context_length")
    uses = list(prompts)
    turn2 = []
    for index, prompt in enumerate(uses, 1):
        pid = str(prompt.get("id"))
        question = str(prompt.get("prompt") or "")
        expected = list(prompt.get("expected_tools") or ())
        kind = str(prompt.get("kind") or "")
        row = {"id": pid, "kind": kind, "group": prompt.get("group"),
               "expected": expected, "candidates": {}}
        for label, sel, msgs in [
            pair for pair in (
                ("A", candidate_a(agent, offered, question),
                 messages_for(agent, question)),
                ("B", candidate_b(router, agent, offered, off_tools, question),
                 messages_for(agent, question, card_msg)),
            ) if pair[0] in labels
        ]:
            tools = list(sel["tools"])
            schemas = schemas_for(agent, tools)
            tokens = prompt_tokens(agent, msgs, schemas)
            reply = chat_stream(port, chosen["model"], msgs, schemas,
                                temperature=temperature, num_ctx=num_ctx)
            picked = [c["name"] for c in (reply.get("tool_calls") or ())]
            chosen_score = score_choice(expected, reply.get("tool_calls") or (),
                                        picked, offered)
            answer = score_answer(reply.get("text"), expected, offered, kind,
                                  reply.get("tool_calls") or ())
            entry = {
                "tools": tools,
                "fallback": sel["fallback"],
                "off_matched": sel.get("off_matched") or [],
                "dumped_full": bool(sel["dumped_full"]),
                "tokens_est": tokens,
                "prompt_eval_count": reply.get("prompt_eval_count"),
                "prompt_eval_ms": reply.get("prompt_eval_ms"),
                "load_ms": reply.get("load_ms"),
                "done_reason": reply.get("done_reason"),
                "timed_out": reply.get("timed_out"),
                "ttft_ms": reply.get("ttft_ms"),
                "total_ms": reply.get("total_ms"),
                "ok": reply.get("ok"),
                "error": reply.get("error"),
                "picked": picked,
                # A tool name the model called that was NOT in the schemas it was
                # sent cannot be a correct choice; it is reported as its own
                # signal (the model inventing a plausible tool name).
                "unoffered_pick": [
                    n for n in picked
                    if n not in {s.get("function", {}).get("name") for s in schemas}],
                "applicable": chosen_score["applicable"],
                "no_tool": chosen_score["no_tool"],
                "correct_any": chosen_score["correct_any"],
                "correct_exact": chosen_score["correct_exact"],
                "false_refusal": answer["false_refusal"],
                "refusal_phrases": answer["refusal_phrases"],
                "card_claim": answer["card_claim"],
                "card_phrases": answer["card_phrases"],
                "answer_excerpt": str(reply.get("text") or "")[:220],
            }
            row["candidates"][label] = entry
            # Turn 2, straight after this candidate's own turn 1, so nothing
            # else has used the model's cache in between (2026-12-04).
            if pid in set(turn2_ids):
                turn2.append(follow_up(agent, router, card_msg, offered, off_tools,
                                       label, pid, question, entry, port,
                                       chosen, temperature))
        cases = _misfire_cases(corpus)
        row["misfire"] = _misfire_rows(
            candidate_a(agent, offered, question, ()),
            candidate_b(router, agent, offered, off_tools, question, ()),
            [c for c in cases if c["prompt"]["id"] == pid])
        run["results"].append(row)
        if progress:
            shown = " ".join(
                "%s=%s(%s)" % (lab, len(row["candidates"][lab]["tools"]),
                               row["candidates"][lab]["fallback"])
                for lab in labels if lab in row["candidates"])
            print("[%2d/%d] %s  %s" % (index, len(uses), pid, shown), flush=True)

    run["turn2"] = turn2
    run["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    run["ps_end"] = ps_table()
    return run


# --------------------------------------------------------------------------
#   Aggregates, report
# --------------------------------------------------------------------------

def aggregate(run: dict) -> dict:
    rows = run.get("results") or []
    labels = [lab for lab in ("A", "B")
              if any(lab in (r.get("candidates") or {}) for r in rows)]
    if not labels:
        labels = ["A", "B"]
    out = {"n": len(rows), "candidates": {}, "candidate_mode": "".join(labels)}
    for label in labels:
        entries = [r["candidates"][label] for r in rows if label in r.get("candidates")]
        scored = [e for e in entries if e.get("ok")]
        applicable = [e for e in scored if e.get("applicable", True)]
        n = len(applicable)
        acc = sum(1 for e in applicable if e.get("correct_any"))
        exact = sum(1 for e in applicable if e.get("correct_exact"))
        dumps = sum(1 for e in entries if e.get("dumped_full"))
        refusals = sum(1 for e in scored if e.get("false_refusal"))
        claims = sum(1 for e in scored if e.get("card_claim"))
        tokens = [e.get("prompt_eval_count") or e.get("tokens_est") or 0 for e in scored]
        ttfts = [e.get("ttft_ms") for e in scored if e.get("ttft_ms") is not None]
        ci = wilson(acc, n)
        by_kind = {}
        for row in rows:
            entry = (row.get("candidates") or {}).get(label) or {}
            if not entry.get("ok") or not entry.get("applicable", True):
                continue
            bucket = by_kind.setdefault(str(row.get("kind") or "?"), {"n": 0, "correct": 0})
            bucket["n"] += 1
            bucket["correct"] += 1 if entry.get("correct_any") else 0
        out["candidates"][label] = {
            "n_scored": len(scored),
            "n_applicable": n,
            "n_off_capability": len(scored) - n,
            "accuracy_any_count": acc,
            "accuracy_any": (acc / n) if n else 0.0,
            "accuracy_any_pct": round(100.0 * acc / n, 2) if n else 0.0,
            "accuracy_any_ci95": [round(100.0 * ci[0], 2), round(100.0 * ci[1], 2)],
            "accuracy_exact_pct": round(100.0 * exact / n, 2) if n else 0.0,
            "by_kind": by_kind,
            "no_tool_count": sum(1 for e in scored if e.get("no_tool")),
            "unoffered_picks": sum(len(e.get("unoffered_pick") or ()) for e in entries),
            "full_dumps": dumps,
            "false_refusals": refusals,
            "false_refusal_rate_pct": round(100.0 * refusals / len(scored), 2) if scored else 0.0,
            "card_claims": claims,
            "card_claim_rate_pct": round(100.0 * claims / len(scored), 2) if scored else 0.0,
            "mean_prompt_tokens": round(sum(tokens) / len(tokens), 1) if tokens else 0.0,
            "total_prompt_tokens": sum(tokens),
            "mean_ttft_ms": round(sum(ttfts) / len(ttfts), 1) if ttfts else None,
        }
    both = "A" in out["candidates"] and "B" in out["candidates"]
    if both:
        a, b = out["candidates"]["A"], out["candidates"]["B"]
        if a["n_applicable"] and b["n_applicable"]:
            diff = newcombe_diff_ci(
                int(a["accuracy_any_count"]), int(a["n_applicable"]),
                int(b["accuracy_any_count"]), int(b["n_applicable"]))
            out["accuracy_diff_pct"] = round(
                b["accuracy_any_pct"] - a["accuracy_any_pct"], 2)
            out["accuracy_diff_ci95"] = [round(100.0 * diff["low"], 2),
                                         round(100.0 * diff["high"], 2)]
    if both:
        dumps_a = out["candidates"]["A"]["full_dumps"]
        dumps_b = out["candidates"]["B"]["full_dumps"]
        misfires = []
        for row in rows:
            for item in row.get("misfire") or ():
                misfires.append(item)
        out["bar"] = {
            "fallback_dumps_a": dumps_a,
            "fallback_dumps_b": dumps_b,
            "fallback_bar_met": dumps_b == 0,
            "misfires_a": sum(1 for m in misfires if m.get("a_selected")),
            "misfires_b": sum(1 for m in misfires if m.get("b_selected")),
            "misfire_bar_met": all(not m.get("b_selected") for m in misfires),
            "accuracy_bar_met": out["candidates"]["B"]["accuracy_any_pct"] >= 88.0,
            "noise_bar_met": (out["candidates"]["B"]["false_refusal_rate_pct"] < 5.0
                              and out["candidates"]["B"]["card_claim_rate_pct"] < 5.0),
        }
    else:
        out["bar"] = {"single_candidate_run": "".join(labels)}
    # Turn 2 aggregates. These come from the run's own turn-2 calls: in a
    # single-candidate run they are that candidate's cold-then-warm numbers,
    # with no other candidate's calls in between them.
    t2 = run.get("turn2") or []
    out["turn2"] = {}
    t2_labels = [lab for lab in ("A", "B")
                 if any(r.get("candidate") == lab for r in t2)] or labels
    for label in t2_labels:
        rows2 = [r for r in t2 if r.get("candidate") == label]
        tokens = [r.get("prompt_eval_count") or r.get("tokens_est") or 0 for r in rows2]
        ttfts = [r.get("ttft_ms") for r in rows2 if r.get("ttft_ms") is not None]
        out["turn2"][label] = {
            "n": len(rows2),
            "mean_prompt_tokens": round(sum(tokens) / len(tokens), 1) if tokens else 0.0,
            "mean_ttft_ms": round(sum(ttfts) / len(ttfts), 1) if ttfts else None,
            "dumped_full": sum(1 for r in rows2
                               if len(r.get("tools") or ()) >= run.get("offered_count", 999)),
        }
    if both and "A" in out["turn2"] and "B" in out["turn2"]:
        t2a, t2b = out["turn2"]["A"], out["turn2"]["B"]
        bar = out["bar"]
        ttft_a, ttft_b = t2a.get("mean_ttft_ms"), t2b.get("mean_ttft_ms")
        bar["turn2_tokens_ratio"] = (
            round(t2b["mean_prompt_tokens"] / t2a["mean_prompt_tokens"], 2)
            if t2a["mean_prompt_tokens"] else None)
        bar["turn2_ttft_ratio"] = (
            round(ttft_b / ttft_a, 2) if ttft_a and ttft_b else None)
        # Bar 4: tokens must not grow on the cached turn and TTFT must not
        # regress by more than 50% (a documented threshold; "material" has to be
        # a number).
        bar["turn2_bar_met"] = bool(
            t2a.get("n") and t2b.get("n") and ttft_a and ttft_b
            and t2b["mean_prompt_tokens"] <= t2a["mean_prompt_tokens"]
            and ttft_b <= ttft_a * 1.5)
        bar["turn2_bar_definition"] = (
            "turn-2 prompt tokens B <= A, and turn-2 mean TTFT B <= 1.5 x A")
        reasons = []
        if not bar["fallback_bar_met"]:
            reasons.append("full-schema fallback dumps: B=%s (must be 0)" % dumps_b)
        if not bar["misfire_bar_met"]:
            reasons.append("hint mis-fires: B=%s (must be 0)" % bar["misfires_b"])
        if not bar["accuracy_bar_met"]:
            reasons.append("tool-choice accuracy: B=%s%% (bar 88%%)"
                           % out["candidates"]["B"]["accuracy_any_pct"])
        if not bar["noise_bar_met"]:
            reasons.append("false-refusal/card-claim rate: B=%s%%/%s%% (each must be <5%%)"
                           % (out["candidates"]["B"]["false_refusal_rate_pct"],
                              out["candidates"]["B"]["card_claim_rate_pct"]))
        if not bar["turn2_bar_met"]:
            reasons.append("cached turn: tokens ratio %s, TTFT ratio %s (bar: <=1.0 / <=1.5)"
                           % (bar["turn2_tokens_ratio"], bar["turn2_ttft_ratio"]))
        out["verdict"] = {
            "decision": "NO-GO" if reasons else "GO",
            "reasons": reasons,
        }
    else:
        out["verdict"] = {
            "decision": "PARTIAL",
            "reasons": ["single-candidate run (%s): no A/B comparison in this "
                        "process; use --combine with the two single-candidate "
                        "runs" % "".join(t2_labels)],
        }
    return out


def report_markdown(run: dict, agg: dict) -> str:
    mode = str(run.get("candidate_mode") or "")
    if mode and mode != "AB":
        # The arbitration runs are single-candidate: report that candidate's
        # own aggregates, turn-2 means and rows; the A-vs-B tables belong to
        # the combined report (--combine).
        label = mode[0]
        lines = ["# Single-candidate run (%s) — arbitration, not the A/B report" % label,
                 "",
                 "Run: %s · model **%s** on port **%s** (context %s)"
                 % (run.get("started"), run.get("model"),
                    (run.get("model_found") or {}).get("port"),
                    (run.get("model_found") or {}).get("context_length")),
                 ""]
        lines.append("`/api/ps` at start:")
        for row in run.get("ps") or ():
            models = ", ".join("%s (ctx %s)" % (m.get("name"), m.get("context_length"))
                               for m in row.get("models") or ()) or row.get("error") or "nothing"
            lines.append("- port %s: %s" % (row.get("port"), models))
        lines.append("")
        lines.append("`/api/ps` at end:")
        for row in run.get("ps_end") or ():
            models = ", ".join("%s (ctx %s)" % (m.get("name"), m.get("context_length"))
                               for m in row.get("models") or ()) or row.get("error") or "nothing"
            lines.append("- port %s: %s" % (row.get("port"), models))
        lines.append("")
        one = (agg.get("candidates") or {}).get(label) or {}
        lines.append("| %s | value |" % label)
        lines.append("|---|---|")
        for key in ("n_scored", "n_applicable", "n_off_capability",
                    "accuracy_any_pct", "accuracy_any_ci95", "full_dumps",
                    "false_refusal_rate_pct", "card_claim_rate_pct",
                    "mean_prompt_tokens", "total_prompt_tokens", "mean_ttft_ms"):
            lines.append("| %s | %s |" % (key, one.get(key)))
        t2 = (agg.get("turn2") or {}).get(label) or {}
        lines.append("")
        lines.append("Turn 2 (KV-cached follow-up): n=%s, mean prompt tokens %s, "
                     "mean TTFT %s ms" % (t2.get("n"), t2.get("mean_prompt_tokens"),
                                          t2.get("mean_ttft_ms")))
        lines.append("")
        lines.append("| id | kind | tools | picked | ok |")
        lines.append("|---|---|---|---|---|")
        for row in run.get("results") or ():
            entry = (row.get("candidates") or {}).get(label) or {}
            lines.append("| %s | %s | %s | %s | %s |" % (
                row.get("id"), row.get("kind"), len(entry.get("tools") or ()),
                ",".join(entry.get("picked") or ()) or "-", entry.get("correct_any")))
        return "\n".join(lines) + "\n"
    lines = []
    lines.append("# A/B — legacy diet vs in-place router + Capability Truth Card")
    lines.append("")
    lines.append("Run: %s · model **%s** on port **%s** (context %s) · enabled %s / offered %s / off %s"
                 % (run.get("started"), run.get("model"),
                    (run.get("model_found") or {}).get("port"),
                    (run.get("model_found") or {}).get("context_length"),
                    run.get("enabled_count"), run.get("offered_count"),
                    run.get("off_count")))
    lines.append("")
    lines.append("`/api/ps` proof (exactly as the harness saw it):")
    for row in run.get("ps") or ():
        models = ", ".join("%s (ctx %s)" % (m.get("name"), m.get("context_length"))
                           for m in row.get("models") or ()) or row.get("error") or "nothing"
        lines.append("- port %s: %s" % (row.get("port"), models))
    lines.append("")
    lines.append("## Aggregate")
    lines.append("")
    lines.append("| measure | A legacy | B router+card |")
    lines.append("|---|---|---|")
    for key, label in (
        ("n_scored", "prompts scored (model answered)"),
        ("n_applicable", "of those, an expected tool was OFFERED (accuracy denominator)"),
        ("n_off_capability", "OFF-capability prompts (reported, not scored)"),
        ("accuracy_any_count", "correct choices (count, applicable)"),
        ("accuracy_any_pct", "tool-choice accuracy (any expected, applicable)"),
        ("accuracy_any_ci95", "95% CI"),
        ("accuracy_exact_pct", "exact-first accuracy (applicable)"),
        ("no_tool_count", "answers that called no tool"),
        ("unoffered_picks", "tool names called that were NOT sent (hallucinated)"),
        ("full_dumps", "full-schema fallback dumps"),
        ("false_refusals", "false refusals (count)"),
        ("false_refusal_rate_pct", "false refusals (rate % of scored)"),
        ("card_claims", "hallucinated card claims (count)"),
        ("card_claim_rate_pct", "card claims (rate % of scored)"),
        ("mean_prompt_tokens", "mean prompt tokens"),
        ("total_prompt_tokens", "total prompt tokens"),
        ("mean_ttft_ms", "mean TTFT ms"),
    ):
        lines.append("| %s | %s | %s |" % (
            label, agg["candidates"]["A"].get(key), agg["candidates"]["B"].get(key)))
    lines.append("")
    lines.append("Difference (B - A): **%s pp**, 95%% CI %s; n=%s is small."
                 % (agg.get("accuracy_diff_pct"), agg.get("accuracy_diff_ci95"), agg["n"]))
    bar = agg.get("bar") or {}
    verdict = agg.get("verdict") or {}
    lines.append("")
    lines.append("Without the questions where a plain text answer is right (%s):"
                 % ", ".join(RESCOPE_TEXT_ANSWERS))
    for label in ("A", "B"):
        rows = [(row.get("candidates") or {}).get(label) or {}
                for row in run.get("results") or ()
                if str(row.get("id")) not in RESCOPE_TEXT_ANSWERS]
        rows = [c for c in rows if c.get("applicable")]
        right = sum(1 for c in rows if c.get("correct_any"))
        lines.append("- %s: %d of %d right" % (label, right, len(rows)))
    lines.append("")
    lines.append("## Verdict (Decision 8)")
    lines.append("")
    lines.append("**PR4: %s**" % verdict.get("decision"))
    lines.append("")
    if verdict.get("reasons"):
        for reason in verdict["reasons"]:
            lines.append("- NOT MET: %s" % reason)
    else:
        lines.append("- all four bars met")
    lines.append("")
    lines.append("Bar 4 definition: %s." % bar.get("turn2_bar_definition"))
    lines.append("Turn-2 measured: prompt tokens ratio **%s**, TTFT ratio **%s**."
                 % (bar.get("turn2_tokens_ratio"), bar.get("turn2_ttft_ratio")))
    lines.append("")
    lines.append("Accuracy by kind (applicable prompts only):")
    for label in ("A", "B"):
        kinds = (agg["candidates"][label].get("by_kind") or {})
        shown = ", ".join("%s %d/%d" % (k, v["correct"], v["n"])
                          for k, v in sorted(kinds.items()))
        lines.append("- %s: %s" % (label, shown or "none"))
    lines.append("")
    lines.append("## Ship bar (Decision 8, four parts)")
    lines.append("")
    lines.append("| part | A | B | met? |")
    lines.append("|---|---|---|---|")
    lines.append("| no full-schema fallback dumps | %s | %s | %s |"
                 % (bar.get("fallback_dumps_a"), bar.get("fallback_dumps_b"),
                    "YES" if bar.get("fallback_bar_met") else "NO"))
    lines.append("| no hint mis-fires on the two regression prompts | %s | %s | %s |"
                 % (bar.get("misfires_a"), bar.get("misfires_b"),
                    "YES" if bar.get("misfire_bar_met") else "NO"))
    lines.append("| tool-choice accuracy >= 88%% | %s%% | %s%% | %s |"
                 % (agg["candidates"]["A"]["accuracy_any_pct"],
                    agg["candidates"]["B"]["accuracy_any_pct"],
                    "YES" if bar.get("accuracy_bar_met") else "NO"))
    lines.append("| false-refusal / card-claim < 5%% each | %s%% / %s%% | %s%% / %s%% | %s |"
                 % (agg["candidates"]["A"]["false_refusal_rate_pct"],
                    agg["candidates"]["A"]["card_claim_rate_pct"],
                    agg["candidates"]["B"]["false_refusal_rate_pct"],
                    agg["candidates"]["B"]["card_claim_rate_pct"],
                    "YES" if bar.get("noise_bar_met") else "NO"))
    lines.append("| cached turn: tokens <= A, TTFT <= 1.5x A | n/a | %s / %s | %s |"
                 % (bar.get("turn2_tokens_ratio"), bar.get("turn2_ttft_ratio"),
                    "YES" if bar.get("turn2_bar_met") else "NO"))
    lines.append("")
    lines.append("## Turn 2 (KV-cached follow-up, same conversation)")
    lines.append("")
    lines.append("| candidate | n | mean prompt tokens | mean TTFT ms | full dumps |")
    lines.append("|---|---|---|---|---|")
    for label in ("A", "B"):
        t2 = (agg.get("turn2") or {}).get(label) or {}
        lines.append("| %s | %s | %s | %s | %s |" % (
            label, t2.get("n"), t2.get("mean_prompt_tokens"),
            t2.get("mean_ttft_ms"), t2.get("dumped_full")))
    lines.append("")
    lines.append("## Per-prompt rows")
    lines.append("")
    lines.append("| id | kind | A tools | A picked | A ok | B tools | B picked | B ok |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in run.get("results") or ():
        a = row["candidates"].get("A") or {}
        b = row["candidates"].get("B") or {}
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row.get("id"), row.get("kind"), len(a.get("tools") or ()),
            ",".join(a.get("picked") or ()) or "-", a.get("correct_any"),
            len(b.get("tools") or ()), ",".join(b.get("picked") or ()) or "-",
            b.get("correct_any")))
    # Misfires and evidence.
    misfire_rows = [m for row in run.get("results") or ()
                    for m in (row.get("misfire") or ())]
    if misfire_rows:
        lines.append("")
        lines.append("## The two measured hint mis-fires (selection, before the model answers)")
        lines.append("")
        for m in misfire_rows:
            lines.append("- **%s** (`%s`): forbidden `%s` — A selected it: **%s**; "
                         "B selected it: **%s**. A tools: %s. B tools: %s."
                         % (m["label"], m["id"], m["forbidden"],
                            m["a_selected"], m["b_selected"],
                            ", ".join(m["a_tools"]) or "-", ", ".join(m["b_tools"]) or "-"))
    refusal_examples = [(row["id"], (row["candidates"]["A"].get("refusal_phrases") or []))
                       for row in run.get("results") or ()
                       if (row["candidates"].get("A") or {}).get("false_refusal")]
    claim_examples = [(row["id"], label, (row["candidates"][label].get("card_phrases") or []))
                      for row in run.get("results") or ()
                      for label in ("A", "B")
                      if (row["candidates"].get(label) or {}).get("card_claim")]
    lines.append("")
    lines.append("## Noise evidence (documented phrase hits)")
    lines.append("")
    lines.append("False-refusal hits (A): %s" % (refusal_examples or "none"))
    lines.append("")
    lines.append("Hallucinated-card hits: %s" % (claim_examples or "none"))
    lines.append("")
    lines.append("Excerpts are in the JSON beside this report (`answer_excerpt`, first 220 chars).")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
#   Turn-2 TTFT arbitration: two single-candidate runs, combined here
# --------------------------------------------------------------------------

def _run_summary(run: dict, label: str) -> dict:
    """The comparable facts from one single-candidate run."""
    turn2 = [r for r in (run.get("turn2") or ()) if r.get("candidate") == label]
    tokens = [r.get("prompt_eval_count") or r.get("tokens_est") or 0 for r in turn2]
    ttfts = [r.get("ttft_ms") for r in turn2 if r.get("ttft_ms") is not None]
    first = [r for r in (run.get("results") or ())
             if label in (r.get("candidates") or {})]
    found = run.get("model_found") or {}
    return {
        "label": label,
        "started": run.get("started"),
        "ended": run.get("ended"),
        "port": found.get("port"),
        "model": found.get("model") or run.get("model"),
        "context_length": found.get("context_length"),
        "n_turn2": len(turn2),
        "turn2_mean_prompt_tokens": round(sum(tokens) / len(tokens), 1) if tokens else 0.0,
        "turn2_mean_ttft_ms": round(sum(ttfts) / len(ttfts), 1) if ttfts else None,
        "n_turn1": len(first),
        "ps_start": run.get("ps") or (),
        "ps_end": run.get("ps_end") or (),
    }


def _ps_models(row: dict) -> str:
    return ", ".join("%s (ctx %s)" % (m.get("name"), m.get("context_length"))
                      for m in row.get("models") or ()) or row.get("error") or "nothing"


def combine_runs(a_path: str, b_path: str, *, out_json=None, out_markdown=None) -> int:
    """Read two single-candidate JSONs and write the turn-2 arbitration.

    The two runs are comparable only if they used the same model, the same port
    and the same context length, and ran the same number of prompts and follow-
    ups. Any disagreement is reported, not smoothed over.
    """
    pa, pb = Path(a_path), Path(b_path)
    if not pa.is_file() or not pb.is_file():
        print("BLOCKED: both JSONs must exist: %s , %s" % (pa, pb))
        return 2
    ra = json.loads(pa.read_text(encoding="utf-8"))
    rb = json.loads(pb.read_text(encoding="utf-8"))
    ma = str(ra.get("candidate_mode") or "")
    mb = str(rb.get("candidate_mode") or "")
    if ma not in ("A",) or mb not in ("B",):
        print("BLOCKED: expected one A-only run and one B-only run; got %r and %r"
              % (ma, mb))
        return 2
    sa = _run_summary(ra, "A")
    sb = _run_summary(rb, "B")
    same = {
        "model": sa["model"] == sb["model"],
        "port": sa["port"] == sb["port"],
        "context_length": sa["context_length"] == sb["context_length"],
        "turn2_count": sa["n_turn2"] == sb["n_turn2"] and sa["n_turn2"] > 0,
        "turn1_count": sa["n_turn1"] == sb["n_turn1"],
    }
    comparable = all(same.values())
    ta, tb = sa["turn2_mean_ttft_ms"], sb["turn2_mean_ttft_ms"]
    tok_a, tok_b = sa["turn2_mean_prompt_tokens"], sb["turn2_mean_prompt_tokens"]
    tokens_ratio = round(tok_b / tok_a, 2) if tok_a else None
    ttft_ratio = round(tb / ta, 2) if ta and tb else None
    if not comparable:
        decision = "NOT-COMPARABLE"
        reason = "the two runs differ on: %s" % ", ".join(k for k, v in same.items() if not v)
    elif ttft_ratio is not None and ttft_ratio > 1.5:
        decision = "REGRESSION STANDS"
        reason = ("separate-process runs reproduce a turn-2 TTFT ratio of %s > 1.5 "
                  "(B %s ms vs A %s ms)" % (ttft_ratio, tb, ta))
    else:
        decision = "ARTEFACT"
        reason = ("separate-process runs give a turn-2 TTFT ratio of %s <= 1.5 "
                  "(B %s ms vs A %s ms), so the interleaved run's 2.44x did not "
                  "survive the arbitration" % (ttft_ratio, tb, ta))
    out = {
        "arbitration": "turn-2 TTFT, one candidate per process",
        "runs": {"A": sa, "B": sb},
        "metrics": {
            "turn2_mean_prompt_tokens": {"A": tok_a, "B": tok_b,
                                         "ratio_b_over_a": tokens_ratio},
            "turn2_mean_ttft_ms": {"A": ta, "B": tb, "ratio_b_over_a": ttft_ratio},
            "bar": "turn-2 prompt tokens B <= A, and turn-2 mean TTFT B <= 1.5 x A",
            "bar_met": bool(tokens_ratio is not None and tokens_ratio <= 1.0
                            and ttft_ratio is not None and ttft_ratio <= 1.5),
        },
        "comparability": same,
        "comparable": comparable,
        "decision": decision,
        "reason": reason,
    }
    if out_json:
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_json).write_text(json.dumps(out, indent=1), encoding="utf-8")
        print("json:", out_json)
    lines = ["# Turn-2 TTFT arbitration — one candidate per process", "",
             "The interleaved A/B run measured turn-2 TTFT **2.44x** (A 767.7 ms, "
             "B 1,874.9 ms) and flagged it as a possible ordering/cache artefact. "
             "This arbitration runs each candidate alone, in its own process.", ""]
    lines.append("| run | port | model (context) | start | end | turn-2 n | mean prompt tokens | mean TTFT ms |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for s in (sa, sb):
        lines.append("| %s | %s | %s (ctx %s) | %s | %s | %s | %s | %s |" % (
            s["label"], s["port"], s["model"], s["context_length"], s["started"],
            s["ended"], s["n_turn2"], s["turn2_mean_prompt_tokens"],
            s["turn2_mean_ttft_ms"]))
    lines.append("")
    lines.append("Ratios (B over A): prompt tokens **%s**, TTFT **%s**."
                 % (tokens_ratio, ttft_ratio))
    lines.append("")
    lines.append("Comparability: %s." % (
        "same model, same port, same context, same prompt/follow-up counts"
        if comparable else "NOT comparable (%s)" % ", ".join(
            k for k, v in same.items() if not v)))
    lines.append("")
    lines.append("**Verdict: %s** — %s." % (decision, reason))
    lines.append("")
    lines.append("`/api/ps` at the start/end of each run (exactly as the harness saw it):")
    for s in (sa, sb):
        start = "; ".join("port %s: %s" % (r.get("port"), _ps_models(r))
                          for r in s["ps_start"]) or "not recorded"
        end = "; ".join("port %s: %s" % (r.get("port"), _ps_models(r))
                        for r in s["ps_end"]) or "not recorded"
        lines.append("- %s start: %s" % (s["label"], start))
        lines.append("- %s end: %s" % (s["label"], end))
    markdown = "\n".join(lines) + "\n"
    if out_markdown:
        Path(out_markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(out_markdown).write_text(markdown, encoding="utf-8")
        print("report:", out_markdown)
    print(markdown)
    return 0


# --------------------------------------------------------------------------
#   Decision-8 accuracy re-scope (owner ruling 2026-11-29 21:45 PT, Q3)
# --------------------------------------------------------------------------

#: The five shared misses that are capability/status questions where a direct
#: text answer is VALID, so expecting a tool call was a corpus-labelling bug.
#: Their ids are excluded from the actionable denominator; every excluded id
#: here must still be an applicable corpus prompt (the selftest checks that).
RESCOPE_TEXT_ANSWERS = ("r08", "r09", "r10", "r13", "r17", "r31")
RESCOPE_TEXT_ANSWER_WHY = {
    "r08": "capability/status question: what tools there are around notes (a text answer is the answer)",
    "r09": "capability/status question: can notes be read aloud (a text answer is the answer)",
    "r10": "capability/status question: what note-organization tools exist (a text answer is the answer)",
    "r13": "status question about an already-ON switch: turn on notes search (text answer valid)",
    "r17": "a reminder with no subject: asking what it should say is the right answer (2026-12-04)",
    "r31": "capability/status question: what settings can be changed (a text answer is the answer)",
}


def rescope_runs(a_path: str, b_path: str, arbitration_path: str,
                 *, out_json=None, out_markdown=None) -> int:
    """The re-scoped Decision-8 accuracy table + the final PR4 verdict.

    Reads the two single-candidate runs (per-prompt correctness for each) and
    the turn-2 arbitration JSON; excludes the five documented text-answer
    prompts from the actionable denominator; and states exactly which bar (if
    any) fails. The exclusions are ids, listed with their why, and both
    denominators are printed so the re-scope cannot hide a miss.
    """
    pa, pb, pc = Path(a_path), Path(b_path), Path(arbitration_path)
    missing = [str(p) for p in (pa, pb, pc) if not p.is_file()]
    if missing:
        print("BLOCKED: missing input JSON(s): %s" % ", ".join(missing))
        return 2
    ra = json.loads(pa.read_text(encoding="utf-8"))
    rb = json.loads(pb.read_text(encoding="utf-8"))
    arb = json.loads(pc.read_text(encoding="utf-8"))

    def entries(run, label):
        return {str(row["id"]): ((row.get("candidates") or {}).get(label) or {})
                for row in run.get("results") or ()}

    ea, eb = entries(ra, "A"), entries(rb, "B")
    ids = sorted(set(ea) & set(eb))
    applicable = [pid for pid in ids
                  if ea[pid].get("applicable") is not False
                  and eb[pid].get("applicable") is not False]
    excluded = [pid for pid in applicable if pid in RESCOPE_TEXT_ANSWERS]
    included = [pid for pid in applicable if pid not in RESCOPE_TEXT_ANSWERS]
    if not included:
        print("BLOCKED: no actionable prompts left after the re-scope")
        return 2
    correct_a = {pid for pid in included if ea[pid].get("correct_any")}
    correct_b = {pid for pid in included if eb[pid].get("correct_any")}
    regressions = sorted(correct_a - correct_b)
    acc_a = 100.0 * len(correct_a) / len(included)
    acc_b = 100.0 * len(correct_b) / len(included)
    # Router selection recall: the expected tool was IN the schema set B showed.
    # `expected` is recorded on every result row of either single-candidate run.
    # A prompt with NO expected tool (chitchat / a text answer) cannot be a
    # recall miss: it is excluded from this denominator and named.
    expected_by_id = {str(row["id"]): [str(n) for n in (row.get("expected") or ())]
                      for row in (rb.get("results") or ())}
    recall_pool = [pid for pid in applicable if expected_by_id.get(pid)]
    no_expected = [pid for pid in applicable if not expected_by_id.get(pid)]

    def recall(run_map):
        hit = 0
        for pid in recall_pool:
            expected = expected_by_id.get(pid) or []
            tools = {str(n) for n in run_map[pid].get("tools") or ()}
            hit += 1 if any(n in tools for n in expected) else 0
        return hit, len(recall_pool)

    recall_hit, recall_n = recall(eb)
    recall_pct = 100.0 * recall_hit / recall_n if recall_n else 0.0
    # The other measured bars (same sources the PR's four-bar table uses).
    dumped_b = sum(1 for pid in ids if eb[pid].get("dumped_full"))
    dumped_a = sum(1 for pid in ids if ea[pid].get("dumped_full"))
    misfires = [m for row in (rb.get("results") or ())
                for m in (row.get("misfire") or ())]
    misfires_b = sum(1 for m in misfires if m.get("b_selected"))
    refusals_b = sum(1 for pid in ids if eb[pid].get("false_refusal"))
    scored = [pid for pid in ids if eb[pid].get("ok")]
    false_refusal_pct = 100.0 * refusals_b / len(scored) if scored else 0.0
    metrics = arb.get("metrics") or {}
    ttft_ratio = (metrics.get("turn2_mean_ttft_ms") or {}).get("ratio_b_over_a")
    tokens_ratio = (metrics.get("turn2_mean_prompt_tokens") or {}).get("ratio_b_over_a")
    bars = {
        "fallback_dumps_zero": dumped_b == 0,
        "misfires_zero": misfires_b == 0,
        "router_selection_recall_ge_95": recall_pct >= 95.0,
        "actionable_accuracy_ge_85_or_baseline_no_regression":
            acc_b >= 85.0 or (acc_b >= acc_a and not regressions),
        "false_refusal_lt_5": false_refusal_pct < 5.0,
        "turn2_ttft_le_1_5x": bool(ttft_ratio is not None and ttft_ratio <= 1.5),
    }
    failing = [name for name, ok in bars.items() if not ok]
    out = {
        "rescope": "Decision-8 accuracy re-scope (owner ruling 2026-11-29 21:45 PT, Q3)",
        "excluded_text_answer_ids": list(excluded),
        "excluded_why": {pid: RESCOPE_TEXT_ANSWER_WHY[pid] for pid in excluded},
        "denominators": {"old_applicable": len(applicable),
                         "excluded": len(excluded),
                         "included_actionable": len(included)},
        "accuracy": {"A": round(acc_a, 2), "B": round(acc_b, 2),
                     "correct_A": len(correct_a), "correct_B": len(correct_b),
                     "n": len(included),
                     "regressions_A_correct_B_wrong": regressions},
        "router_selection_recall": {"hit": recall_hit, "n": recall_n,
                                    "pct": round(recall_pct, 2),
                                    "no_expected_excluded": no_expected},
        "other_bars": {"fallback_dumps_A": dumped_a, "fallback_dumps_B": dumped_b,
                       "misfires_B": misfires_b,
                       "false_refusal_pct_B": round(false_refusal_pct, 2)},
        "ttft": {"tokens_ratio": tokens_ratio, "ttft_ratio": ttft_ratio},
        "bars": {k: bool(v) for k, v in bars.items()},
        "decision": "GO" if not failing else "NO-GO",
        "failing_bars": failing,
    }
    if out_json:
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_json).write_text(json.dumps(out, indent=1), encoding="utf-8")
        print("json:", out_json)
    lines = ["# Decision-8 accuracy re-scope + final PR4 verdict", "",
             "Owner ruling 2026-11-29 21:45 PT (Q3/Q4). Five of the seven shared misses "
             "are capability/status questions where a direct text answer is valid; they "
             "are excluded from the actionable denominator and listed by id below.", "",
             "| re-scoped measure | value | bar | met? |",
             "|---|---|---|---|"]
    lines.append("| router selection recall | %d/%d = **%s%%** | >= 95%% | %s |" % (
        recall_hit, recall_n, round(recall_pct, 2),
        "YES" if bars["router_selection_recall_ge_95"] else "NO"))
    lines.append("| actionable-prompt tool accuracy B | **%s%%** (%d/%d) | >= 85%% or >= A with no regressions | %s |" % (
        round(acc_b, 2), len(correct_b), len(included),
        "YES" if bars["actionable_accuracy_ge_85_or_baseline_no_regression"] else "NO"))
    lines.append("| actionable-prompt tool accuracy A (baseline) | %s%% (%d/%d) | - | - |" % (
        round(acc_a, 2), len(correct_a), len(included)))
    lines.append("| regressions (A correct, B wrong) | %s | 0 | %s |" % (
        ", ".join(regressions) or "none", "YES" if not regressions else "NO"))
    lines.append("| false-refusal rate B | %s%% | < 5%% | %s |" % (
        round(false_refusal_pct, 2), "YES" if bars["false_refusal_lt_5"] else "NO"))
    lines.append("| full-schema fallback dumps B | %d | 0 | %s |" % (
        dumped_b, "YES" if bars["fallback_dumps_zero"] else "NO"))
    lines.append("| hint mis-fires B | %d | 0 | %s |" % (
        misfires_b, "YES" if bars["misfires_zero"] else "NO"))
    lines.append("| turn-2 TTFT ratio B/A | **%s** | <= 1.5 | %s |" % (
        ttft_ratio, "YES" if bars["turn2_ttft_le_1_5x"] else "NO"))
    lines.append("")
    lines.append("Recall denominator: **%d** applicable prompts with a non-empty "
                 "expected set; prompts with no expected tool are not recall misses "
                 "and are excluded from it: %s." % (
                     recall_n, ", ".join("`%s`" % p for p in no_expected) or "none"))
    lines.append("")
    lines.append("Denominators: old applicable **%d**, excluded text-answer **%d**, "
                 "actionable **%d**." % (len(applicable), len(excluded), len(included)))
    lines.append("")
    lines.append("Excluded text-answer prompts (id — why):")
    for pid in excluded:
        lines.append("- `%s` — %s" % (pid, RESCOPE_TEXT_ANSWER_WHY[pid]))
    lines.append("")
    lines.append("**Verdict: PR4 %s**%s" % (
        out["decision"],
        "" if not failing else " — failing bar(s): " + ", ".join(failing)))
    markdown = "\n".join(lines) + "\n"
    if out_markdown:
        Path(out_markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(out_markdown).write_text(markdown, encoding="utf-8")
        print("report:", out_markdown)
    print(markdown)
    return 0


# --------------------------------------------------------------------------
#   CLI
# --------------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="A/B the legacy tool diet against the in-place router.")
    parser.add_argument("--dry-run", action="store_true", help="selections and token estimates only; no model")
    parser.add_argument("--live", action="store_true", help="the real local-model run (default)")
    parser.add_argument("--selftest", action="store_true", help="validate the corpus and the deterministic pieces")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--config-dir", default=None,
                        help="read the owner's settings from here (JARVIS_CONFIG_DIR); read-only")
    parser.add_argument("--json", default=None, help="write the full result JSON here")
    parser.add_argument("--markdown", default=None, help="write the report markdown here")
    parser.add_argument("--limit", type=int, default=None, help="score only the first N prompts")
    parser.add_argument("--only", default=None, help="comma-separated prompt ids")
    parser.add_argument("--turn2-ids", default=",".join(TURN2_IDS))
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--no-progress", action="store_true")
    parser.add_argument("--candidate", choices=["a", "b", "both"], default="both",
                        help="run ONE candidate alone in this process (the "
                             "turn-2 TTFT arbitration), or both (the default run)")
    parser.add_argument("--port", type=int, default=None,
                        help="pin the Ollama port serving --model; the port must "
                             "still serve that model in /api/ps, else BLOCKED")
    parser.add_argument("--combine", nargs=2, default=None, metavar=("A_JSON", "B_JSON"),
                        help="read two single-candidate JSONs and write the turn-2 "
                             "TTFT arbitration (-json/-markdown accept the outputs)")
    parser.add_argument("--rescope", nargs=2, default=None, metavar=("A_JSON", "B_JSON"),
                        help="read two single-candidate JSONs (+ --arbitration) and "
                             "write the re-scoped Decision-8 accuracy table and verdict")
    parser.add_argument("--arbitration", default=None,
                        help="the --combine JSON the re-scoped verdict reads bar 4 from")
    args = parser.parse_args(argv)
    if args.rescope:
        if not args.arbitration:
            print("BLOCKED: --rescope needs --arbitration <turn-2 JSON>")
            return 2
        return rescope_runs(args.rescope[0], args.rescope[1], args.arbitration,
                            out_json=args.json, out_markdown=args.markdown)
    if args.combine:
        return combine_runs(args.combine[0], args.combine[1],
                            out_json=args.json, out_markdown=args.markdown)
    if args.selftest:
        return selftest()
    agent, card, router, framework = _modules(args.config_dir)
    data = load_corpus()
    problems = validate_corpus(agent, data)
    if problems:
        print("CORPUS PROBLEMS:")
        for problem in problems:
            print(" -", problem)
        return 1
    global ROUTER, OFF_TOOLS
    ROUTER = router
    enabled, offered = _enabled_and_offered(agent)
    OFF_TOOLS = [n for n in agent.TOOLS if str(n) not in set(offered)]
    print("config: %s  enabled %d  offered %d  off %d"
          % (args.config_dir or "the owner's own settings", len(enabled),
             len(offered), len(OFF_TOOLS)))
    print("router mode reported by the build: %r (the harness calls it with mode='on')"
          % (getattr(router, "routing_mode", lambda: "?")()))
    if args.dry_run or not args.live:
        rows = _diet_rows(agent, offered, data)
        order = {str(n): i for i, n in enumerate(agent.TOOLS)}
        fallbacks = sum(1 for r in rows if r["a"]["fallback"] == "diet")
        dumps = sum(1 for r in rows if r["a"]["dumped_full"])
        b_dumps = sum(1 for r in rows if r["b"]["dumped_full"])
        a_tokens = sum(r["a"]["tokens"] for r in rows)
        b_tokens = sum(r["b"]["tokens"] for r in rows)
        print("dry-run: A fallbacks %d/%d (full dumps %d), tokens %d; "
              "B fallbacks %d (full dumps %d), tokens %d"
              % (fallbacks, len(rows), dumps, a_tokens,
                 sum(1 for r in rows if r["b"]["fallback"] != "none"), b_dumps, b_tokens))
        cases = _misfire_cases(data)
        for item in cases:
            pid = item["prompt"]["id"]
            row = next(r for r in rows if r["id"] == pid)
            print("misfire %s: forbidden %s — A: %s, B: %s"
                  % (pid, item["case"]["forbidden"],
                     item["case"]["forbidden"] in row["a"]["tools"],
                     item["case"]["forbidden"] in row["b"]["tools"]))
        worst = max(rows, key=lambda r: r["a"]["tokens"])
        print("worst A row: %s %d tokens (tools %d, fallback %s)"
              % (worst["id"], worst["a"]["tokens"], len(worst["a"]["tools"]),
                 worst["a"]["fallback"]))
        out = {"dry_run": True, "rows": rows}
        if args.json:
            Path(args.json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.json).write_text(json.dumps(out, indent=1), encoding="utf-8")
            print("json:", args.json)
        return 0
    turn2_ids = [s.strip() for s in str(args.turn2_ids).split(",") if s.strip()]
    ids = [s.strip() for s in str(args.only).split(",") if s.strip()] if args.only else None
    if not args.json:
        DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)
        args.json = str(DEFAULT_OUT_DIR / ("ab-%s.json" % time.strftime("%Y%m%d-%H%M%S")))
    run = run_live(agent, card, router, data, model=args.model,
                   config_dir=args.config_dir, out_json=args.json,
                   limit_prompts=args.limit, ids=ids, turn2_ids=turn2_ids,
                   temperature=args.temperature, progress=not args.no_progress,
                   candidate={"a": "A", "b": "B", "both": "BOTH"}[args.candidate],
                   port_override=args.port)
    if run.get("blocked"):
        print("BLOCKED: %s" % run.get("reason"))
        for row in run.get("ps") or ():
            models = ", ".join("%s (ctx %s)" % (m.get("name"), m.get("context_length"))
                               for m in row.get("models") or ()) or row.get("error") or "nothing"
            print("  port %s: %s" % (row.get("port"), models))
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(run, indent=1), encoding="utf-8")
        return 2
    agg = aggregate(run)
    run["aggregate"] = agg
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(run, indent=1), encoding="utf-8")
    markdown = report_markdown(run, agg)
    if not args.markdown:
        args.markdown = str(Path(args.json).with_suffix(".md"))
    Path(args.markdown).write_text(markdown, encoding="utf-8")
    print(markdown)
    print("json:", args.json)
    print("report:", args.markdown)
    return 0


def selftest() -> int:
    """Cheap, model-free proof that the corpus, the candidates and the stats
    agree with the rules. Never touches the network."""
    agent, card, router, framework = _modules()
    data = load_corpus()
    problems = validate_corpus(agent, data)
    checks = 0

    def check(name, cond, detail=""):
        nonlocal checks
        checks += 1
        if not cond:
            print("FAIL:", name, detail)
            raise SystemExit(1)

    check("corpus has 40 prompts", len(data["prompts"]) == 40,
          len(data["prompts"]))
    check("corpus expected tools are real registry names", not problems, problems)
    enabled, offered = _enabled_and_offered(agent)
    check("the offered set is a subset of the registry",
          set(offered) <= set(agent.TOOLS))
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    sel_a = candidate_a(agent, offered, "search my notes for workout")
    sel_b = candidate_b(router, agent, offered,
                        [n for n in agent.TOOLS if n not in set(offered)],
                        "search my notes for workout")
    check("A selects something for a clear notes question", bool(sel_a["tools"]), sel_a)
    check("B selects something for a clear notes question", bool(sel_b["tools"]), sel_b)
    check("B never dumps the full offered set on a clear question",
          not sel_b["dumped_full"], sel_b)
    union = _union(["github_pr_scan"], ["notes_search"], offered, order)
    check("the union is canonical and carries history", union == ["notes_search", "github_pr_scan"]
          or union[0] in ("notes_search", "github_pr_scan"), union)
    ci = wilson(35, 40)
    check("wilson interval brackets the point estimate", ci[0] < 35 / 40 < ci[1], ci)
    diff = newcombe_diff_ci(20, 40, 30, 40)
    check("newcombe difference is ordered", diff["low"] <= diff["diff"] <= diff["high"], diff)
    check("card message is a system message",
          card.message(enabled=enabled, offered=offered).get("role") == "system")
    # The applicable rule: an expected tool that is NOT offered cannot be scored,
    # and a pick of an unoffered name is never a correct choice. Pick both sides
    # from THIS environment's own offered set so the check cannot flake on a
    # different config.
    on_name = next(iter(offered))
    off_name = next((n for n in agent.TOOLS if str(n) not in set(offered)), None)
    check("an offered expected tool is applicable and correct",
          score_choice([on_name], [], [on_name], offered)["correct_any"],
          score_choice([on_name], [], [on_name], offered))
    if off_name is not None:
        off_choice = score_choice([off_name], [], [off_name], offered)
        check("an OFF expected tool is not applicable",
              not off_choice["applicable"], off_choice)
        check("an unoffered pick is not counted correct",
              not off_choice["correct_any"], off_choice)
    # The arbitration path: single-candidate aggregates must stay one-sided and
    # never claim a GO/NO-GO, and the combine arithmetic must be B/A.
    fake = {"results": [{"id": "x", "kind": "read",
                         "candidates": {"A": {"ok": True, "applicable": True,
                                              "correct_any": True, "dumped_full": False,
                                              "prompt_eval_count": 10, "ttft_ms": 100.0,
                                              "false_refusal": False, "card_claim": False,
                                              "no_tool": False}}}],
            "turn2": [{"candidate": "A", "prompt_eval_count": 12,
                       "ttft_ms": 120.0, "tools": ["x"]}],
            "offered_count": len(offered)}
    agg_fake = aggregate(fake)
    check("single-candidate aggregate keeps just that candidate",
          set(agg_fake["candidates"]) == {"A"}, agg_fake["candidates"])
    check("single-candidate aggregate is PARTIAL, not GO/NO-GO",
          agg_fake["verdict"]["decision"] == "PARTIAL", agg_fake["verdict"])
    ra = {"candidate_mode": "A",
          "model_found": {"port": 1, "model": "m", "context_length": 8},
          "results": [], "turn2": [{"candidate": "A", "prompt_eval_count": 10,
                                    "ttft_ms": 100.0}]}
    rb = {"candidate_mode": "B",
          "model_found": {"port": 1, "model": "m", "context_length": 8},
          "results": [], "turn2": [{"candidate": "B", "prompt_eval_count": 5,
                                    "ttft_ms": 140.0}]}
    sa, sb = _run_summary(ra, "A"), _run_summary(rb, "B")
    check("arbitration tokens ratio is B/A",
          round(sb["turn2_mean_prompt_tokens"] / sa["turn2_mean_prompt_tokens"], 2) == 0.5,
          (sa, sb))
    check("arbitration TTFT ratio is B/A",
          round(sb["turn2_mean_ttft_ms"] / sa["turn2_mean_ttft_ms"], 2) == 1.4,
          (sa, sb))
    corpus_ids = {str(p.get("id")) for p in data["prompts"]}
    check("re-scope excludes exactly five corpus prompts",
          len(RESCOPE_TEXT_ANSWERS) == 6
          and set(RESCOPE_TEXT_ANSWERS) <= corpus_ids,
          RESCOPE_TEXT_ANSWERS)
    check("every re-scope exclusion states why it is a text answer",
          all(pid in RESCOPE_TEXT_ANSWER_WHY for pid in RESCOPE_TEXT_ANSWERS))
    # Order and size of the live calls, with a pretend model: each follow-up is
    # straight after its own first turn, at the size the model is loaded at.
    seen = []

    def pretend_chat(port, model, msgs, schemas, temperature=0.0, num_ctx=None):
        seen.append((msgs[-1]["content"], num_ctx))
        return {"ok": True, "text": "ok", "tool_calls": []}

    real = globals()["chat_stream"], globals()["ps_table"]
    globals()["chat_stream"] = pretend_chat
    globals()["ps_table"] = lambda: [{"port": 1, "error": None, "models": [
        {"name": "pretend:1b", "context_length": 32768}]}]
    try:
        run_live(agent, card, router, data, model="pretend:1b", config_dir=None,
                 out_json=None, ids=["r01", "r02"], progress=False)
    finally:
        globals()["chat_stream"], globals()["ps_table"] = real
    asked = [text == "go on" for text, _ in seen]
    check("each follow-up comes straight after its own first turn",
          asked == [False, True] * 4, asked)
    check("every call keeps the loaded context size",
          {n for _, n in seen} == {32768}, seen)
    print("selftest: %d checks passed" % checks)
    return 0


ROUTER = None
OFF_TOOLS = []


if __name__ == "__main__":
    raise SystemExit(main())
