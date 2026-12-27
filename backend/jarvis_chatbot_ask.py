"""jarvis_chatbot_ask.py - "ask Gemini what ...": a chatbot conversation started
from the chat or Atlas Live, and the few sentences that go with it.

NEW MODULE, shipped whole (2026-12-26, "Start it by chat or Live", one of the
three the owner chose). jarvis_quick.py calls parse() on the owner's OWN
message and handle() on a match. No model is involved.

NOTHING NEW CAN HAPPEN FROM HERE
  Starting goes through the same door as the apps' Start button
  (jarvis_chatbot_routes, POST /api/chatbot/start): the same last check on the
  words, the same ONE approval card showing them in full, the same limits. A
  private chat, or a chat that added up the owner's bank spending, starts
  nothing. Teaching a website stays on the PC's command line (the owner clicks
  in the window), so from chat it only says which line to run. Forgetting a
  taught website is at once. Switching the terms warning off raises one card.

THE SENTENCES (whole sentences only; anything else goes to the model)
  ask Gemini what ... / ask ChatGPT about ... / talk to Claude about ... /
  ask Copilot to ... / ask Perplexity: ... / chat with <a website you taught>
  about ...         - add "on the website" or "with the API" to choose
  teach a chatbot website at https://...   /  forget the <name> chatbot
  turn off (or on) the chatbot terms warning [for <name>]
  what do the chatbots' terms say

Standard library only. No I/O at import.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

#: What the owner calls each chatbot, and its ids: official routes first (no
#: terms problem), then the website.
NAMES = {
    "gemini": ("gemini_api", "gemini_web"),
    "google gemini": ("gemini_api", "gemini_web"),
    "chatgpt": ("chatgpt_plan", "openai_api", "chatgpt_web"),
    "chat gpt": ("chatgpt_plan", "openai_api", "chatgpt_web"),
    "claude": ("anthropic_api", "claude_web"),
    "copilot": ("copilot_web",),
    "microsoft copilot": ("copilot_web",),
    "perplexity": ("perplexity_web",),
    "deepseek": ("deepseek_api", "deepseek_web"),
    "deep seek": ("deepseek_api", "deepseek_web"),
    "grok": ("xai_api", "grok_web"),
    "le chat": ("mistral_api", "lechat_web"),
    "mistral": ("mistral_api", "lechat_web"),
    "meta ai": ("metaai_web",),
    "poe": ("poe_api",),
    "openrouter": ("openrouter_api",),
    "open router": ("openrouter_api",),
    "groq": ("groq_api",),
}

_LEAD = (r"^\s*(?:(?:hey|ok|okay)\s+)?(?:(?:atlas|jarvis)\b[\s,:]*)?"
         r"(?:(?:can|could|would|will)\s+you\s+|please\s+)*")
_VERB = (r"(?:ask|chat\s+with|talk\s+to|talk\s+with|start\s+a\s+(?:chat|conversation)\s+with|"
         r"have\s+a\s+(?:chat|conversation)\s+with)\s+(?:the\s+)?")
_HOW = r"(?P<how>\s+(?:on|through|with|using|via)\s+(?:the\s+|its\s+)?(?:website|web\s+page|api))?"
_SEP = (r"(?P<sep>\s*[:,]\s*|\s+(?:about|to|for|what|how|why|whether|if|when|who|where|which|"
        r"is|are|can|does|do)\b)")
#: Words that point at something only Jarvis can see: the model handles those.
_POINTS_HERE = re.compile(
    r"^(?:review|check|look\s+at|read|summari[sz]e|fix)\b"
    r"|^(?:explain|translate|rewrite|improve|finish)\s+(?:this|that|it|these|those)\b"
    r"|^(?:tell\s+me\s+about|give\s+me)\s+(?:it|that\s+one)\s*[.?!]*$"
    r"|\b(?:this|that|these|those)\s*[.?!]*$", re.IGNORECASE)

_TEACH = re.compile(
    _LEAD + r"(?:teach\s+(?:yourself|atlas|jarvis)?\s*|learn\s+|add\s+)"
    r"(?:a|the|this|another|a\s+new)?\s*(?:new\s+)?chat\s?bot(?:\s+(?:web\s?site|site))?"
    r"(?:\s+(?:at\s+)?(?P<url>https?://\S+?))?[\s.!?]*$", re.IGNORECASE)
_FORGET = re.compile(
    _LEAD + r"(?:forget|remove|delete)\s+(?:the\s+)?(?P<name>.{1,40}?)\s+chat\s?bot"
    r"(?:\s+(?:web\s?site|site))?[\s.!?]*$", re.IGNORECASE)
_WARNING = re.compile(
    _LEAD + r"(?:turn|switch)\s+(?:(?P<a>on|off)\s+)?(?:the\s+)?(?:chat\s?bot\s+)?terms\s+"
    r"warnings?(?:\s+(?P<b>on|off))?(?:\s+for\s+(?P<name>.{1,40}?))?[\s.!?]*$", re.IGNORECASE)
_TERMS_SAY = re.compile(
    _LEAD + r"(?:what\s+do\s+(?:the\s+)?chat\s?bots?'?s?\s+terms\s+say"
    r"|which\s+chat\s?bots?'?\s+(?:terms\s+)?(?:forbid|allow)\s+(?:this|automation|it))"
    r"[\s.!?]*$", re.IGNORECASE)


def _taught_names() -> dict:
    try:
        import jarvis_chatbot_taught as T
        return {r["name"].lower(): (T.chatbot_id(r["slug"]),) for r in T.load()}
    except Exception:
        return {}


def _custom_names() -> dict:
    try:
        import jarvis_chatbot as CB
        info = CB.ADAPTERS.get("custom_api")
        if info is not None:
            return {info.name.replace(" (your own address)", "").lower(): ("custom_api",)}
    except Exception:
        pass
    return {}


def _names() -> dict:
    out = dict(NAMES)
    out.update(_custom_names())
    out.update(_taught_names())
    return out


def _ids_for(name: str) -> tuple:
    return _names().get(" ".join(str(name or "").lower().split()), ())


def goal_from(sep: str, rest: str) -> str:
    """The words that will be sent: what was asked, as a sentence of its own.
    The card shows them before anything is sent."""
    sep = " ".join(sep.split()).lower()
    rest = re.sub(r"[\s,]+(?:please|thanks|thank\s+you)\s*[.!]?\s*$", "", rest.strip(),
                  flags=re.IGNORECASE).strip()
    if not rest:
        return ""
    if sep == "about":
        text = "Tell me about " + rest
    elif sep in ("if", "whether"):
        text = f"Tell me {sep} {rest}"
    elif sep == "for":
        text = "Give me " + rest
    elif sep in (":", ",", "to"):
        text = rest
    else:
        text = f"{sep} {rest}"
    return text[0].upper() + text[1:]


def parse(text) -> Optional[dict]:
    """The owner's sentence as a command, or None when it is not one of these."""
    s = " ".join(str(text or "").split())
    if not s or len(s) > 1200:
        return None
    m = _TEACH.match(s)
    if m:
        return {"do": "teach", "url": (m.group("url") or "").rstrip(".,!?")}
    m = _WARNING.match(s)
    if m and bool(m.group("a")) != bool(m.group("b")):
        name = (m.group("name") or "").strip()
        if name and name.lower() not in ("all", "every chatbot", "all chatbots"):
            if not _ids_for(name):
                return None
        else:
            name = ""
        return {"do": "warning", "on": (m.group("a") or m.group("b")).lower() == "on",
                "name": name}
    if _TERMS_SAY.match(s):
        return {"do": "terms"}
    m = _FORGET.match(s)
    if m and m.group("name").strip().lower() in _taught_names():
        return {"do": "forget", "name": m.group("name").strip()}
    names = "|".join(re.escape(n).replace(r"\ ", r"\s+")
                     for n in sorted(_names(), key=len, reverse=True))
    m = re.match(_LEAD + _VERB + r"(?P<name>" + names + r")\b" + _HOW + _SEP
                 + r"(?P<rest>.*)$", s, re.IGNORECASE)
    if not m:
        return None
    goal = goal_from(m.group("sep").strip() or ":", m.group("rest"))
    if not goal or _POINTS_HERE.search(goal):
        return None
    how = (m.group("how") or "").lower()
    return {"do": "ask", "name": " ".join(m.group("name").split()), "goal": goal,
            "how": "api" if "api" in how else ("website" if how else "")}


# ============================================================================
#   Doing it
# ============================================================================

def _not_ready(info) -> str:
    import jarvis_chatbot as CB
    return CB._not_ready(info)


def choose(name: str, how: str) -> tuple:
    """(chatbot id, "") for the first route that can be used now, else
    ("", why not)."""
    import jarvis_chatbot as CB
    infos = [CB.ADAPTERS[i] for i in _ids_for(name) if i in CB.ADAPTERS]
    if how:
        infos = [i for i in infos if i.kind == how]
    if not infos:
        return "", (f"Atlas has no {'API' if how == 'api' else 'website'} route for "
                    f"{name}." if how else f"Atlas has no chatbot called {name}.")
    for info in infos:
        if not _not_ready(info):
            return info.id, ""
    # None is set up: say what the website needs (it costs nothing to use), or
    # the only route's own words.
    first = next((i for i in infos if i.kind == "website"), infos[0])
    words = f"{first.name} is not set up yet. {_not_ready(first)}"
    other = [i for i in infos if i.kind == "api" and i is not first]
    if other:
        words += f" There is also an official route, {other[0].name}."
    return "", words


def _cloud_off(chatbot: str) -> bool:
    try:
        import jarvis_chatbot as CB
        if not CB.goes_out(chatbot):
            return False
        import jarvis_presets
        return not jarvis_presets.escalate_on()
    except Exception:
        return False


def _in_private_chat() -> bool:
    try:
        import jarvis_private_chat
        return bool(jarvis_private_chat.in_private_turn())
    except ImportError:
        return False
    except Exception:
        return True


def _start(command: dict, conversation, private: bool, start: Optional[Callable]) -> str:
    if private or _in_private_chat():
        return ("This is a private chat, so nothing from it goes to a chatbot. Ask me from "
                "a normal chat.")
    chatbot, why = choose(command["name"], command.get("how", ""))
    if why:
        return why
    if _cloud_off(chatbot):
        return ("The cloud switch is off on your PC, so Atlas cannot reach a chatbot. Turn "
                "it on in the Presets menu, under Cloud, then ask again.")
    import jarvis_chatbot as CB
    import jarvis_chatbot_routes as ROUTES
    body = {"chatbot": chatbot, "goal": command["goal"]}
    if conversation:
        body["conversation_id"] = conversation
    code, out = (start or (lambda b: ROUTES.handle_post(ROUTES.START_ROUTE, b)))(body)
    if code >= 300:
        return str(out.get("error") or "Nothing was started.")
    name = CB.ADAPTERS[chatbot].name
    return (f"I've put up an approval card to ask {name}: \"{command['goal']}\" Nothing is "
            "sent until you approve it.")


def _warning(command: dict, spawn: Optional[Callable]) -> str:
    import jarvis_chatbot as CB
    import jarvis_chatbot_terms as TERMS
    everyone = [i.id for i in CB.ADAPTERS.values() if not i.test_only]
    name = command.get("name", "")
    if not name:
        return TERMS.set_warning(command["on"], "all", everyone=everyone, spawn=spawn)
    ids = [i for i in _ids_for(name) if i in CB.ADAPTERS
           and CB.ADAPTERS[i].kind == "website"]
    if not ids:
        return f"{name} is an official route, so its card carries no terms warning."
    return TERMS.set_warning(command["on"], ids[0], CB.ADAPTERS[ids[0]].name,
                             everyone=everyone, spawn=spawn)


def _terms_words() -> str:
    import jarvis_chatbot as CB
    import jarvis_chatbot_terms as TERMS
    groups: dict = {}
    for info in CB.ADAPTERS.values():
        if info.test_only or info.kind == "local":
            continue
        groups.setdefault(TERMS.label_of(info.id, info.kind), []).append(info.name)
    lines = [f"Read on {TERMS.READ_ON}; terms change, and this is not legal advice."]
    for key in ("forbids", "unsaid", "unchecked", "official"):
        if groups.get(key):
            lines.append(f"{TERMS.LABELS[key].capitalize()}: {', '.join(groups[key])}.")
    return "\n".join(lines)


def handle(command: dict, *, conversation=None, private: bool = False,
           start: Optional[Callable] = None, spawn: Optional[Callable] = None) -> str:
    """Do what parse() found, and say what happened. `start` and `spawn` are
    for the tests."""
    do = (command or {}).get("do")
    if do == "ask":
        return _start(command, conversation, private, start)
    if do == "teach":
        url = command.get("url") or "https://the-chat-address"
        if command.get("url"):
            import jarvis_chatbot_taught as T
            why = T.url_problem(url)
            if why:
                return f"Atlas cannot learn that address: {why}."
        return ("You teach a chatbot website on the PC, because you click in its window. Run "
                "this one line in PowerShell in Atlas's folder, with your own name for it "
                f"at the end:\n    py -3 jarvis_chatbot_taught.py teach {url} \"My chatbot\"")
    if do == "forget":
        import jarvis_chatbot_taught as T
        return T.forget(command["name"])
    if do == "warning":
        return _warning(command, spawn)
    if do == "terms":
        return _terms_words()
    return "Nothing was changed."
