"""test_token_report.py - "how many tokens did this chat use?" answered by code.

    python3 -B test_token_report.py

Each answer's token counts were already in the speed record, but with no chat
id, so there was no per-chat total, and nothing to ask. Now a row also carries
the conversation id and the NAMES of the tools it ran (a random handle and code
words, never conversation text), `jarvis_speed.usage_report` adds them up, and
the quick path answers the question with numbers from that code, not the model.

Since LOG-02 (2026-12-30) answer rows are no longer written: `token_report`
can only add up legacy rows already on file, and its answer says so.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_quick as Q  # noqa: E402
import jarvis_speed as S  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


NOW = time.mktime((2026, 12, 6, 15, 0, 0, 0, 0, -1))
TODAY = time.mktime((2026, 12, 6, 9, 0, 0, 0, 0, -1))
YEST = TODAY - 86400


def row(at, conv, p, c, model="qwen3", tools=None, src="usage"):
    return {"kind": "answer", "at": at, "conversation": conv, "model": model,
            "prompt_tokens": p, "completion_tokens": c, "tokens": c,
            "token_source": src, "tools_used": tools or []}


ROWS = [row(TODAY, "chat-a", 1000, 200, tools=["github_list"]),
        row(TODAY + 60, "chat-a", 500, 100),
        row(TODAY + 120, "chat-b", 300, 50),
        row(YEST, "chat-a", 700, 70),
        {"kind": "answer", "at": TODAY + 5, "conversation": "chat-a", "model": "qwen3"}]

# --- the record keeps only handles and code words
c = S._clean({"kind": "answer", "conversation": "abc-123_X", "tools_used": ["github_list", "x y", 5]})
check("a conversation id and tool names are kept",
      c.get("conversation") == "abc-123_X" and c.get("tools_used") == ["github_list"])
c = S._clean({"kind": "answer", "conversation": "has spaces and words", "tools_used": ["Send Email"]})
check("anything that looks like words is dropped",
      "conversation" not in c and "tools_used" not in c)

# --- the totals
r = S.usage_report(ROWS, conversation="chat-a")
check("one chat adds up its own answers",
      r["prompt_tokens"] == 2200 and r["completion_tokens"] == 370 and r["answers"] == 4)
check("an answer with no count is said, not added",
      r["uncounted"] == 1 and r["total_tokens"] == 2570)
check("tokens are credited to the tools an answer ran", r["by_tool"] == {"github_list": 1200})
r = S.usage_report(ROWS, since=TODAY - 1)
check("a day window cuts yesterday off", r["total_tokens"] == 1200 + 600 + 350)
r = S.usage_report(ROWS, since=YEST - 1, until=TODAY - 1)
check("yesterday alone", r["total_tokens"] == 770)

# --- routing
check("'how many tokens did this chat use' reaches the report",
      getattr(Q._self_answers("how many tokens did this chat use"), "name", "") == "token_report")
check("'show my token usage' reaches the report",
      getattr(Q._self_answers("show my token usage"), "name", "") == "token_report")
check("'how many tokens have i used today' reaches the report",
      getattr(Q._self_answers("how many tokens have i used today"), "name", "") == "token_report")
check("tokens per second still means speed",
      getattr(Q._self_answers("how many tokens per second"), "name", "") == "how_fast")
check("an unrelated sentence is untouched", Q._self_answers("how many tokens does a haiku have") is None)

# --- the words
say = Q._token_report_words("how many tokens did this chat use", "chat-a", NOW, rows=ROWS, cloud={})
check("the chat answer names its total and the split",
      "This chat: 2,570 tokens over 4 answers (2,200 read, 370 written)." in say)
check("... and says per-answer token history is no longer kept",
      "no longer keeps per-answer token history" in say)
check("it names the tool that took the tokens and the missing count",
      "github_list (1,200)" in say and "at least this much" in say)
say = Q._token_report_words("how many tokens today", None, NOW, rows=ROWS,
                            cloud={"deepseek_api": {"prompt_tokens": 40, "completion_tokens": 2}})
check("a day answer adds the cloud month, kept by service not chat",
      say.startswith("Today: 2,150 tokens") and "deepseek_api 42 tokens" in say
      and "not by chat" in say)
say = Q._token_report_words("how many tokens did this chat use", None, NOW, rows=ROWS, cloud={})
check("a chat question with no chat id says so, no guess", "inside that chat" in say)
say = Q._token_report_words("how many tokens did this chat use", "chat-zzz", NOW, rows=ROWS, cloud={})
check("a chat with no counted answers says so plainly", "no counted answers yet" in say)
say = Q._token_report_words("how many tokens today", None, NOW, rows=[], cloud={})
check("an empty history says why, not just 'yet'",
      "no counted answers yet" in say and "no longer keeps per-answer token history" in say)
check("token_report is read-only (cancel-that keeps its record)", "token_report" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
