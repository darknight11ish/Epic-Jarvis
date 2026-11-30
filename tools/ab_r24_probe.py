#!/usr/bin/env python3
"""ab_r24_probe.py - is the r24 turn-2 prefill slow because of the prompt, or transient?

Read-only. Builds candidate A's and B's r24 turn-2 prompts exactly as the harness
does and sends each 5 times, recording ttft and Ollama's prompt_eval counters.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
import eval_tool_routing_ab as H  # noqa: E402
import ab_turn2_sequence_probe as P  # noqa: E402

LIVE = Path(r"C:\Users\pcadmin\Documents\Claude\Open jarvis files\Desktop program")
ID = "r24"


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--order", default="ab", help="candidate order, e.g. ba")
    ap.add_argument("--bust", action="store_true",
                    help="append a marker to the system message so the first call "
                         "is a genuine COLD prefill of this prompt")
    args = ap.parse_args()
    agent, card, router, framework = H._modules(config_dir=str(LIVE))
    enabled, offered = H._enabled_and_offered(agent)
    off_tools = [str(n) for n in agent.TOOLS if str(n) not in set(offered)]
    card_msg = H.card_message(card, enabled, offered)
    corpus = H.load_corpus()
    prompt = next(p for p in corpus["prompts"] if str(p.get("id")) == ID)
    question = str(prompt.get("prompt") or "")
    rows = H.ps_table()
    chosen = H.find_model(H.DEFAULT_MODEL, rows)
    port, model = int(chosen["port"]), str(chosen["model"])

    for label in args.order.upper():
        if label == "A":
            sel1 = H.candidate_a(agent, offered, question)
            msgs1 = H.messages_for(agent, question)
        else:
            sel1 = H.candidate_b(router, agent, offered, off_tools, question)
            msgs1 = H.messages_for(agent, question, card_msg)
        tools1 = H.schemas_for(agent, sel1["tools"])
        t1 = P.chat(port, model, msgs1, tools1)
        excerpt = (t1.get("text") or "")[:220]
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
        if args.bust:
            msgs2 = [dict(m) for m in msgs2]
            msgs2[0] = {"role": "system",
                        "content": msgs2[0]["content"] + "\n[cache-bust-%s]" % label}
        est = H.prompt_tokens(agent, msgs2, tools2)
        print("\n%s r24: tools=%d est_tokens=%d tools_chars=%d"
              % (label, len(sel2["tools"]), est, len(json.dumps(tools2))))
        for k in range(5):
            r = P.chat(port, model, msgs2, tools2)
            print("  %s #%d ttft=%7.1f pe=%6s pe_ms=%8s load=%5s done=%s"
                  % (label, k + 1, r.get("ttft_ms") or -1, r.get("prompt_eval_count"),
                     r.get("prompt_eval_ms"), r.get("load_ms"), r.get("done_reason")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
