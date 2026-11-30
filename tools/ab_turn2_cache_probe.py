#!/usr/bin/env python3
"""ab_turn2_cache_probe.py - measure WHERE the turn-2 prompt cache is lost.

Read-only experiment for the 2026-11-30 turn-2 TTFT anomaly: candidate B (router +
Truth Card) sends a 4.2x smaller turn-2 prompt yet its first token is ~2.8x slower
than candidate A's. Hypothesis: Ollama prompt-cache reuse - A's tools prefix is
unchanged between turn 1 and turn 2 (cache hit, few tokens re-evaluated), B's
per-turn selection changes the tools prefix (cache miss, whole prompt re-evaluated).

This script does not execute tools, does not touch the live backend and never
approves anything: it only sends loopback /api/chat requests to Ollama and reads
the timing counters from the response.

Usage: py -3 -B tools/ab_turn2_cache_probe.py [--prompts 4] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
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


def chat(port: int, model: str, messages: list, tools: list) -> dict:
    """One streaming /api/chat, keeping every timing counter Ollama returns."""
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
    try:
        with urllib.request.urlopen(req, timeout=240) as resp:
            for raw in resp:
                if first_at is None:
                    first_at = time.perf_counter() - started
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
                    break
    except Exception as exc:  # noqa: BLE001 - a failed call is data
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    total = time.perf_counter() - started
    pe = timers.get("prompt_eval_duration")
    return {
        "ok": True,
        "text": "".join(text).strip(),
        "tool_calls": calls,
        "ttft_ms": round((first_at if first_at is not None else total) * 1000.0, 1),
        "total_ms": round(total * 1000.0, 1),
        "prompt_eval_count": timers.get("prompt_eval_count"),
        "prompt_eval_ms": round(pe / 1e6, 1) if isinstance(pe, int) else None,
        "eval_count": timers.get("eval_count"),
        "eval_ms": round(timers["eval_duration"] / 1e6, 1)
        if isinstance(timers.get("eval_duration"), int) else None,
        "load_ms": round(timers["load_duration"] / 1e6, 1)
        if isinstance(timers.get("load_duration"), int) else None,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", type=int, default=4)
    ap.add_argument("--json", default=str(REPO / ".dsh-scratch" / "AB3" / "cache-probe.json"))
    ap.add_argument("--model", default=H.DEFAULT_MODEL)
    args = ap.parse_args(argv)

    agent, card, router, framework = H._modules(config_dir=str(LIVE))
    enabled, offered = H._enabled_and_offered(agent)
    off_tools = [str(n) for n in agent.TOOLS if str(n) not in set(offered)]
    card_msg = H.card_message(card, enabled, offered)
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    corpus = H.load_corpus()
    prompts = [p for p in corpus["prompts"] if str(p.get("id")) in TURN2][: args.prompts]

    rows = H.ps_table()
    chosen = H.find_model(args.model, rows)
    if not chosen:
        print("BLOCKED: no local Ollama port serves %r" % args.model)
        return 2
    port = int(chosen["port"])
    model = str(chosen["model"])
    print("model %s on 127.0.0.1:%d ctx=%s" % (model, port, chosen.get("context_length")))
    print("card_chars=%d, offered=%d, off=%d"
          % (len(str(card_msg.get("content") or "")), len(offered), len(off_tools)))

    out = {"model": model, "port": port, "prompts": [], "ps_start": rows}
    for prompt in prompts:
        pid = str(prompt["id"])
        question = str(prompt.get("prompt") or "")
        row = {"id": pid, "question": question, "candidates": {}}
        print("\n=== %s: %r ===" % (pid, question[:80]))
        for label in ("A", "B"):
            entry = {}
            if label == "A":
                sel1 = H.candidate_a(agent, offered, question)
                msgs1 = H.messages_for(agent, question)
            else:
                sel1 = H.candidate_b(router, agent, offered, off_tools, question)
                msgs1 = H.messages_for(agent, question, card_msg)
            tools1 = H.schemas_for(agent, sel1["tools"])
            t1 = chat(port, model, msgs1, tools1)
            entry["turn1"] = {"tools": list(sel1["tools"]), "reply": t1,
                              "tools_chars": len(json.dumps(tools1))}
            excerpt = (t1.get("text") or "")[:220]

            # Turn 2 exactly as the harness builds it.
            history = list(sel1["tools"])
            if label == "A":
                sel2 = H.candidate_a(agent, offered, "go on", history)
                msgs2 = [{"role": "system", "content": agent.LANE_SYSTEM},
                         {"role": "user", "content": question},
                         {"role": "assistant", "content": excerpt},
                         {"role": "user", "content": "go on"}]
            else:
                sel2 = H.candidate_b(router, agent, offered, off_tools, "go on", history)
                msgs2 = [{"role": "system", "content": agent.LANE_SYSTEM},
                         dict(card_msg),
                         {"role": "user", "content": question},
                         {"role": "assistant", "content": excerpt},
                         {"role": "user", "content": "go on"}]
            tools2 = H.schemas_for(agent, sel2["tools"])
            t2 = chat(port, model, msgs2, tools2)
            entry["turn2"] = {"tools": list(sel2["tools"]), "reply": t2,
                              "tools_chars": len(json.dumps(tools2))}
            # Fixed-prefix variant: send turn-2 messages with TURN-1's tools array.
            t2p = chat(port, model, msgs2, tools1)
            entry["turn2_pinned_tools"] = {"tools": list(sel1["tools"]), "reply": t2p}
            # Identical repeat of the pinned call: a second identical prefix must
            # be a cache hit if Ollama reuses the prefix at all.
            t2p2 = chat(port, model, msgs2, tools1)
            entry["turn2_pinned_repeat"] = {"reply": t2p2}
            entry["tools_same"] = (list(sel1["tools"]) == list(sel2["tools"]))
            row["candidates"][label] = entry
            print("  %s t1 ttft=%.0f pe=%s/%sms | t2 ttft=%.0f pe=%s/%sms "
                  "tools_same=%s | pinned ttft=%.0f pe=%sms | repeat ttft=%.0f pe=%sms"
                  % (label, t1.get("ttft_ms") or 0, t1.get("prompt_eval_count"),
                     t1.get("prompt_eval_ms"), t2.get("ttft_ms") or 0,
                     t2.get("prompt_eval_count"), t2.get("prompt_eval_ms"),
                     entry["tools_same"], t2p.get("ttft_ms") or 0,
                     t2p.get("prompt_eval_ms"), t2p2.get("ttft_ms") or 0,
                     t2p2.get("prompt_eval_ms")))
        out["prompts"].append(row)
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nJSON ->", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
