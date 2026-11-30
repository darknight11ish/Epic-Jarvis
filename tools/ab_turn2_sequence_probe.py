#!/usr/bin/env python3
"""ab_turn2_sequence_probe.py - replicate the harness ORDER and explain BTFT.

The harness measures turn 2 like this: all 8 first turns, THEN all 8 turn-2
follow-ups. The quick probe (each turn-2 right after its own turn 1) measured
candidate B turn-2 at ~250 ms; the harness order measures it at ~1,800 ms. This
script reproduces the harness order and records Ollama's own counters per call:

* prompt_eval_count / prompt_eval_duration - tokens evaluated and prefill time
  (a prompt-cache hit shows a short duration for the same count),
* load_duration - a model reload,
* ttft - time to first streamed byte,
so "slow because it re-evaluates the prompt" can be told apart from "slow
because it waited" and "slow because the model was reloaded".

Usage: py -3 -B tools/ab_turn2_sequence_probe.py --candidates ab [--json out.json]
Read-only: loopback /api/chat only, no tools executed, no live writes.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
import eval_tool_routing_ab as H  # noqa: E402

LIVE = Path(r"C:\Users\pcadmin\Documents\Claude\Open jarvis files\Desktop program")
TURN2 = ("r01", "r02", "r03", "r12", "r20", "r24", "r27", "r33")


def chat(port: int, model: str, messages: list, tools: list, timeout: float = 240.0) -> dict:
    payload = {"model": model, "messages": messages, "stream": True,
               "options": {"temperature": 0.0}}
    if tools:
        payload["tools"] = tools
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:%d/api/chat" % port, data=body,
                                 headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    first_at = None
    text = []
    calls = []
    timers = {}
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
                msg = chunk.get("message") or {}
                if msg.get("content"):
                    text.append(str(msg["content"]))
                for call in msg.get("tool_calls") or ():
                    name = str(((call or {}).get("function") or {}).get("name") or "")
                    if name:
                        calls.append(name)
                for key in ("prompt_eval_count", "prompt_eval_duration",
                            "eval_count", "eval_duration", "load_duration",
                            "total_duration"):
                    if key in chunk:
                        timers[key] = chunk[key]
                if chunk.get("done"):
                    if chunk.get("done_reason"):
                        timers["done_reason"] = chunk["done_reason"]
                    break
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                "timed_out": timed_out}
    total = time.perf_counter() - started

    def ms(key):
        v = timers.get(key)
        return round(v / 1e6, 1) if isinstance(v, int) else None

    return {
        "ok": not timed_out, "timed_out": timed_out,
        "text": "".join(text).strip(), "tool_calls": calls,
        "ttft_ms": round((first_at if first_at is not None else total) * 1000.0, 1),
        "total_ms": round(total * 1000.0, 1),
        "prompt_eval_count": timers.get("prompt_eval_count"),
        "prompt_eval_ms": ms("prompt_eval_duration"),
        "eval_count": timers.get("eval_count"),
        "eval_ms": ms("eval_duration"),
        "load_ms": ms("load_duration"),
        "done_reason": timers.get("done_reason"),
    }


def gpu_line() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu",
                              "--format=csv,noheader"], capture_output=True, text=True,
                             timeout=10)
        return "; ".join(out.stdout.splitlines())
    except Exception as exc:  # noqa: BLE001
        return "gpu query failed: %s" % type(exc).__name__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default="ab")
    ap.add_argument("--json", default=str(REPO / ".dsh-scratch" / "AB3" / "sequence-probe.json"))
    args = ap.parse_args(argv)

    agent, card, router, framework = H._modules(config_dir=str(LIVE))
    enabled, offered = H._enabled_and_offered(agent)
    off_tools = [str(n) for n in agent.TOOLS if str(n) not in set(offered)]
    card_msg = H.card_message(card, enabled, offered)
    corpus = H.load_corpus()
    prompts = [p for p in corpus["prompts"] if str(p.get("id")) in TURN2]
    rows = H.ps_table()
    chosen = H.find_model(H.DEFAULT_MODEL, rows)
    if not chosen:
        print("BLOCKED: no local Ollama port serves the model")
        return 2
    port = int(chosen["port"])
    model = str(chosen["model"])
    print("model %s port %d ctx=%s enabled=%d offered=%d off=%d card_chars=%d"
          % (model, port, chosen.get("context_length"), len(enabled), len(offered),
             len(off_tools), len(str(card_msg.get("content") or ""))))

    out = {"model": model, "port": port, "enabled": len(enabled),
           "offered": len(offered), "off": len(off_tools),
           "card_chars": len(str(card_msg.get("content") or "")), "candidates": {}}

    for label in args.candidates.upper():
        if label not in ("A", "B"):
            continue
        print("\n### candidate %s - harness order (all first turns, then all follow-ups) ###" % label)
        built = []
        for prompt in prompts:
            pid = str(prompt["id"])
            question = str(prompt.get("prompt") or "")
            if label == "A":
                sel1 = H.candidate_a(agent, offered, question)
                msgs1 = H.messages_for(agent, question)
            else:
                sel1 = H.candidate_b(router, agent, offered, off_tools, question)
                msgs1 = H.messages_for(agent, question, card_msg)
            built.append({"id": pid, "question": question, "sel1": sel1,
                          "msgs1": msgs1, "tools1": H.schemas_for(agent, sel1["tools"])})
        # Phase 1: every first turn, in corpus order, exactly like run_live.
        for item in built:
            item["t1"] = chat(port, model, item["msgs1"], item["tools1"])
            print("  t1 %s ttft=%5.0f pe=%5s/%6sms load=%5sms"
                  % (item["id"], item["t1"].get("ttft_ms") or -1,
                     item["t1"].get("prompt_eval_count"),
                     item["t1"].get("prompt_eval_ms"), item["t1"].get("load_ms")))
        gpu_after_t1 = gpu_line()
        # Phase 2: every follow-up, immediately after the last first turn - the
        # harness's order (the cache holds the LAST first-turn prefix, not each
        # prompt's own).
        turn2 = []
        for item in built:
            pid = item["id"]
            history = list(item["sel1"]["tools"])
            if label == "A":
                sel2 = H.candidate_a(agent, offered, "go on", history)
                msgs2 = [{"role": "system", "content": agent.LANE_SYSTEM},
                         {"role": "user", "content": item["question"]},
                         {"role": "assistant", "content": (item["t1"].get("text") or "")[:220]},
                         {"role": "user", "content": "go on"}]
            else:
                sel2 = H.candidate_b(router, agent, offered, off_tools, "go on", history)
                msgs2 = [{"role": "system", "content": agent.LANE_SYSTEM},
                         dict(card_msg),
                         {"role": "user", "content": item["question"]},
                         {"role": "assistant", "content": (item["t1"].get("text") or "")[:220]},
                         {"role": "user", "content": "go on"}]
            tools2 = H.schemas_for(agent, sel2["tools"])
            t2 = chat(port, model, msgs2, tools2)
            # Phase 3: the SAME follow-up again - a second identical prefix must
            # be a cache hit if caching works at all.
            t2b = chat(port, model, msgs2, tools2)
            turn2.append({"id": pid, "tools": list(sel2["tools"]),
                          "tools_same": list(item["sel1"]["tools"]) == list(sel2["tools"]),
                          "turn2": t2, "turn2_repeat": t2b})
            print("  t2 %s ttft=%5.0f pe=%5s/%6sms load=%5sms | repeat ttft=%5.0f pe=%6sms"
                  % (pid, t2.get("ttft_ms") or -1, t2.get("prompt_eval_count"),
                     t2.get("prompt_eval_ms"), t2.get("load_ms"),
                     t2b.get("ttft_ms") or -1, t2b.get("prompt_eval_ms")))
        out["candidates"][label] = {"first_turns": [
            {"id": it["id"], "reply": it["t1"], "tools": list(it["sel1"]["tools"]),
             "tools_chars": len(json.dumps(it["tools1"]))}
            for it in built], "turn2": turn2, "gpu_after_t1": gpu_after_t1,
            "gpu_end": gpu_line(), "ps_end": H.ps_table()}
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nJSON ->", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
