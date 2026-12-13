#!/usr/bin/env python3
"""tool_prefix_check.py - does a chat's tool list stay the same from turn to turn?

WHY. The tool descriptions sit at the start of the prompt, ahead of the whole
conversation. Ollama reuses what it has already read only while the next prompt
starts with the same bytes. If turn N's `tools` array is not turn N-1's array
with something added at its end, everything after the first changed byte - the
rest of the tools AND every earlier message of the chat - is read again before
the first word of the answer (the Atlas tool review, change 2, 2026-12-12).

WHAT THIS COUNTS. It plays chats through `jarvis_agent._fill_offer`, the same
call a real turn makes, with every built-in tool allowed, and for each turn after
the first asks one question: does this turn's serialized tool array START WITH
the previous turn's array (the closing bracket aside)? A "kept" turn reuses the
earlier read; a "broken" turn reads the earlier conversation again.

THE CHATS, so nothing is written twice:
  * every multi-turn case in tools/tool_exam_cases.json (the follow-ups), and
  * the tool exam's requests that go to the model, in their file order, cut into
    chats of CHAT_LENGTH turns - unrelated questions in a row, the hard case.

It calls NO model, opens no socket and runs no tool. It cannot say how many
seconds a broken turn costs on the owner's PC: that depends on how long the
chat already is and on the PC (docs/TURN2-TTFT-CACHE-2026-11-30.md measured it
there, and found the effect smaller and noisier than expected).

USAGE (from the repository root, with JARVIS_BACKEND cleared):

    py -3 -B tools/tool_prefix_check.py
    py -3 -B tools/tool_prefix_check.py --json out.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
BASE = REPO / "jarvis-backend"
TOOLS_DIR = REPO / "tools"

#: Turns in one made-up chat of unrelated exam requests.
CHAT_LENGTH = 6
PICKERS = ("today", "new")
MODE_OF = {"today": "off", "new": "on"}


def chats(cases: list, quick, now: float) -> list:
    """[(chat id, [request, ...])]: the follow-up cases, then the exam's
    model-bound single requests cut into chats of CHAT_LENGTH."""
    out = [(c["id"], list(c["turns"])) for c in cases if len(c["turns"]) > 1]
    singles = [c["turns"][0] for c in cases
               if len(c["turns"]) == 1 and quick.match(c["turns"][0], now=now) is None]
    for start in range(0, len(singles) - 1, CHAT_LENGTH):
        part = singles[start:start + CHAT_LENGTH]
        if len(part) > 1:
            out.append((f"mixed-{start // CHAT_LENGTH + 1:02d}", part))
    return out


def play(agent, picker: str, chat_id: str, turns: list) -> list:
    """One row per turn: shown names, schema bytes, whether the prefix held."""
    mode = MODE_OF[picker]
    before = agent.tool_routing_mode
    agent.tool_routing_mode = lambda: mode
    conversation = f"prefix-check-{picker}-{chat_id}"
    agent.reset_sticky_tools(conversation)
    rows, last = [], None
    try:
        names = list(agent.TOOLS)
        for turn in turns:
            offer = agent._new_offer(names)
            agent._fill_offer(offer, names, question=turn, conversation_id=conversation)
            sent = json.dumps(offer["schemas"], sort_keys=False)
            row = {"request": turn,
                   "shown": [n for n in offer["shown"] if n != agent.MORE_TOOLS],
                   "tokens": agent.estimate_tokens(offer["schemas"])}
            if last is not None:
                row["kept"] = sent.startswith(last[:-1])
            rows.append(row)
            last = sent
        return rows
    finally:
        agent.tool_routing_mode = before
        agent.reset_sticky_tools(conversation)


def run(agent, quick, cases: list, now: float) -> dict:
    result = {"chat_length": CHAT_LENGTH}
    plays = chats(cases, quick, now)
    result["chats"] = len(plays)
    for picker in PICKERS:
        per_chat = []
        for chat_id, turns in plays:
            per_chat.append({"id": chat_id, "turns": play(agent, picker, chat_id, turns)})
        later = [t for c in per_chat for t in c["turns"][1:]]
        result[picker] = {
            "chats": per_chat,
            "later_turns": len(later),
            "kept": sum(t["kept"] for t in later),
            "average_tools": round(sum(len(t["shown"]) for c in per_chat
                                       for t in c["turns"]) /
                                   max(1, sum(len(c["turns"]) for c in per_chat)), 1),
            "average_tokens": round(sum(t["tokens"] for c in per_chat for t in c["turns"]) /
                                    max(1, sum(len(c["turns"]) for c in per_chat))),
        }
    return result


def report(result: dict) -> str:
    lines = ["TOOL PREFIX CHECK - does each turn's tool list start with the last turn's?",
             "(no model is called; the tokens are estimate_tokens, characters / 3)", "",
             f"{result['chats']} chats (follow-up cases, then unrelated requests in "
             f"chats of {result['chat_length']})", ""]
    for picker in PICKERS:
        data = result[picker]
        lines.append(f"{picker:<6} kept {data['kept']}/{data['later_turns']} later turns   "
                     f"average {data['average_tools']} tools, {data['average_tokens']} tokens a turn")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Count turns whose tool list keeps the last one's bytes.")
    parser.add_argument("--json", default="", help="write the full result here")
    args = parser.parse_args(argv)
    scratch = tempfile.TemporaryDirectory(prefix="jarvis-prefix-check-")
    os.environ["JARVIS_CONFIG_DIR"] = scratch.name
    os.environ["OPENJARVIS_CONFIG_DIR"] = scratch.name
    for path in (BASE, BACKEND, TOOLS_DIR):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    try:
        import jarvis_agent as agent
        import jarvis_quick as quick
        import tool_exam
        result = run(agent, quick, tool_exam.load_cases(), tool_exam.NOW)
        print(report(result))
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        return 0
    finally:
        scratch.cleanup()


if __name__ == "__main__":
    sys.exit(main())
