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
