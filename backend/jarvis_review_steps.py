"""jarvis_review_steps.py - what the self-review looks at (2026-12-21).

STEP "gap": new tools and features against what chat understands. NO MODEL:
it reads the code's own lists and asks jarvis_quick how it would read a
sentence. Nothing is run, sent or changed.

  * A phrase the feature guide tells the owner to say ("Say, for example: ...")
    that has no instant answer AND no tool whose own words match it: the model
    is left to guess, so chat may well not understand it.
  * A tool with no words that make chat pick it (jarvis_agent.TOOL_HINTS).
  * A tool or feature that is new since the last review, with whether chat
    understands it. The first review only remembers what is there.
"""
from __future__ import annotations

import re

import re

import jarvis_review_runner as R


def _match(phrase: str):
    import jarvis_quick
    return jarvis_quick.match(phrase)


def _tool_names() -> list:
    import jarvis_agent
    return sorted(jarvis_agent.TOOLS)


def _hinted(phrase: str) -> list:
    """The tools whose own words match this sentence."""
    import jarvis_agent
    hit = []
    for tool, pats in jarvis_agent.TOOL_HINTS.items():
        pats = (pats,) if isinstance(pats, str) else pats
        if any(re.search(p, phrase, re.I) for p in pats):
            hit.append(tool)
    return hit


def _phrases() -> dict:
    import jarvis_feature_guide
    return dict(jarvis_feature_guide.EXAMPLE_PHRASES)


def _features() -> list:
    import jarvis_feature_guide
    return jarvis_feature_guide.features()


def _hints() -> set:
    import jarvis_agent
    return set(jarvis_agent.TOOL_HINTS)


def gap(ctx: R.Context, *, phrases=None, features=None, tools=None, match=None, hinted=None,
        hints=None) -> list:
    phrases = _phrases() if phrases is None else phrases
    features = _features() if features is None else features
    tools = _tool_names() if tools is None else tools
    match = match or _match
    hinted = hinted or _hinted
    hints = _hints() if hints is None else hints
    titles = {str(r.get("id")): str(r.get("title")) for r in features}
    understood: dict = {}

    def knows(phrase: str) -> bool:
        if phrase not in understood:
            understood[phrase] = match(phrase) is not None or bool(hinted(phrase))
        return understood[phrase]

    out = []
    for fid, phrase in sorted(phrases.items()):
        if ctx.stop():
            return out
        if not knows(phrase):
            title = titles.get(fid, fid)
            out.append({"key": "phrase:" + fid,
                        "title": f"Chat may not understand \"{phrase}\"",
                        "detail": (f"Atlas tells you to say this for \"{title}\", but it has no "
                                   "instant answer and no tool word matches it."),
                        "suggestion": f"Teach chat the sentence \"{phrase}\"."})
    for tool in tools:
        if tool not in hints:
            out.append({"key": "tool:" + tool,
                        "title": f"No words pick the tool {tool.replace('_', ' ')}",
                        "detail": "Chat has nothing that points a sentence at this tool.",
                        "suggestion": f"Give chat some words for {tool.replace('_', ' ')}."})

    before_tools = set(ctx.seen.get("tools") or [])
    before_rows = set(ctx.seen.get("features") or [])
    ctx.keep.update(tools=list(tools), features=sorted(titles))
    if ctx.seen:
        for tool in sorted(set(tools) - before_tools):
            out.append({"key": "new-tool:" + tool, "stays": True,
                        "title": f"New tool: {tool.replace('_', ' ')}",
                        "detail": ("Added since the last review. "
                                   + ("Chat has words for it." if tool in hints
                                      else "Chat has no words for it yet.")),
                        "suggestion": "Try it, or ask to be walked through it."})
        for fid in sorted(set(titles) - before_rows):
            phrase = phrases.get(fid)
            says = (f"Say \"{phrase}\" to try it." if phrase
                    else f"Ask \"what is {titles[fid]}\".")
            out.append({"key": "new-feature:" + fid, "stays": True,
                        "title": f"New feature: {titles[fid]}",
                        "detail": "Added since the last review.",
                        "suggestion": says})
    return out


R.register_step("gap", "New features against what chat understands", gap, order=10)


# --------------------------------------------------------------------------
#   STEP "chats": recent chats and failures. NO MODEL.
# --------------------------------------------------------------------------
# Counts only. A finding never quotes a chat or names one: both apps hide chat
# history while locked, and the self-review list is not hidden by that. The
# deep look at ONE chat stays the owner's own ask ("review this conversation").

CHAT_DAYS = 7
CHAT_LIMIT = 60
#: At least this many of one kind in the window before it is worth a line.
CHAT_MIN = 2

_FAILURES = (
    ("could_not", "said it could not do something",
     re.compile(r"\b(?:i can'?t|i cannot|i couldn'?t|i could not|i'?m unable|i am unable)\b", re.I)),
    ("not_set_up", "said a feature is not set up or is switched off",
     re.compile(r"not set up|isn'?t set up|not on this pc|no module|apply-patches|"
                r"switched off|isn'?t turned on", re.I)),
    ("did_not_work", "said something failed",
     re.compile(r"did not work|didn'?t work|something went wrong|\bfailed\b", re.I)),
    ("did_not_know", "said it did not know",
     re.compile(r"\bi (?:don'?t|do not) know\b|\bi'?m not sure\b", re.I)),
)
_CORRECTION = re.compile(r"^\s*(?:no\b|nope\b|that'?s (?:not|wrong)|wrong\b|actually\b|"
                         r"i meant\b|not what i)", re.I)
#: A chat Atlas keeps apart is never read here.
_SKIP_TITLES = ("a difficult moment",)


def _chat_log():
    import jarvis_chat_log
    return jarvis_chat_log._log()


def scan(log, now: float, ctx=None) -> dict:
    """{"chats": n, "corrections": (times, chats), "failures": {key: (times, chats)}}."""
    since = now - CHAT_DAYS * 86400.0
    out = {"chats": 0, "corrections": [0, 0], "failures": {k: [0, 0] for k, _l, _r in _FAILURES}}
    rows = (log.list(limit=CHAT_LIMIT).get("conversations") or [])
    for row in rows:
        if ctx is not None and ctx.stop():
            break
        if (row.get("updated") or 0) < since:
            continue
        if str(row.get("title") or "").strip().lower() in _SKIP_TITLES:
            continue
        got = log.get(row.get("id"))
        turns = [t for t in ((got or {}).get("turns") or [])
                 if t.get("role") in ("user", "assistant") and t.get("text")]
        if not turns:
            continue
        out["chats"] += 1
        hit_fail = {k: 0 for k in out["failures"]}
        hit_corr = 0
        for i, turn in enumerate(turns):
            if turn["role"] == "assistant":
                for key, _label, rx in _FAILURES:
                    if rx.search(turn["text"]):
                        hit_fail[key] += 1
            elif i and turns[i - 1]["role"] == "assistant" and _CORRECTION.match(turn["text"]):
                hit_corr += 1
        for key, n in hit_fail.items():
            if n:
                out["failures"][key][0] += n
                out["failures"][key][1] += 1
        if hit_corr:
            out["corrections"][0] += hit_corr
            out["corrections"][1] += 1
    return out


def chats(ctx: R.Context, *, log=None, now=None) -> list:
    import time as _time
    now = _time.time() if now is None else now
    try:
        log = log or _chat_log()
        found = scan(log, now, ctx)
    except Exception:                                   # noqa: BLE001 - history off or locked
        return []
    out = []
    labels = {k: label for k, label, _r in _FAILURES}
    for key, (times, in_chats) in found["failures"].items():
        if times >= CHAT_MIN:
            out.append({"key": "failure:" + key,
                        "title": f"Atlas {labels[key]} {times} times this week",
                        "detail": f"That was in {in_chats} chat{'s' if in_chats != 1 else ''} "
                                  f"out of {found['chats']} from the last {CHAT_DAYS} days.",
                        "suggestion": "Say \"review today's chat\" (or a date) to see what went "
                                      "wrong in one of them."})
    try:
        import jarvis_quick
        missed = len(jarvis_quick.missed_commands())
    except Exception:                                   # noqa: BLE001 - no list, no line
        missed = 0
    if missed:
        out.append({"key": "missed-commands",
                    "title": f"Atlas missed {missed} command{'s' if missed != 1 else ''} "
                             "you then reworded",
                    "detail": "Noted in memory since Atlas last started.",
                    "suggestion": "Say \"what commands did you miss\" to see them."})
    times, in_chats = found["corrections"]
    if times >= CHAT_MIN:
        out.append({"key": "corrections",
                    "title": f"You corrected Atlas {times} times this week",
                    "detail": f"In {in_chats} chat{'s' if in_chats != 1 else ''}: replies that "
                              "started \"no\", \"actually\" or \"I meant\".",
                    "suggestion": "Say \"turn on the playbook\" so corrections become lessons "
                                  "you can keep, or \"review today's chat\"."})
    return out


R.register_step("chats", "Recent chats and failures (counts only)", chats, order=20)


# --------------------------------------------------------------------------
#   STEP "tidy": the overnight memory tidy, as one step of the review.
# --------------------------------------------------------------------------
# It needs the model (the conflict and double-check halves), so on standby it is
# skipped by the runner and never wakes a model. Pressed from "Run now" it looks
# again today; run by itself it keeps the tidy's own once-a-day, back-off and idle
# rules. Either way it only raises the tidy's cards and changes no fact.

_TIDY_CARDS = ("until_cards", "conflict_cards", "words_cards", "duplicate_cards",
               "worth_cards", "unused_cards")


def tidy(ctx: R.Context, *, night=None) -> list:
    import jarvis_tidy
    if not jarvis_tidy.enabled():
        return [{"key": "tidy-off", "title": "Overnight memory tidying is off",
                 "detail": "While it is off, Atlas never asks whether an old or repeated fact "
                           "should stay.",
                 "suggestion": "Say \"turn on overnight memory tidying\" if you want it."}]
    out = (night or jarvis_tidy.run_night)(asked=ctx.trigger == "asked")
    cards = sum(int(out.get(k) or 0) for k in _TIDY_CARDS)
    if cards:
        return [{"key": "tidy-last", "title": f"Memory tidy asked {cards} "
                 f"question{'s' if cards != 1 else ''}",
                 "detail": "They are waiting with your other cards. Nothing was changed.",
                 "suggestion": "Open your cards to answer them."}]
    return []


R.register_step("tidy", "Memory tidy questions", tidy, needs_model=True, order=30)
