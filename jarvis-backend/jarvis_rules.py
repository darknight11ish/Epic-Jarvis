"""jarvis_rules.py - Atlas's own rules: what each does, why, where it came from,
and whether the owner can change it.

THE OWNER'S ASK (2026-12-22): "give Atlas an awareness of all of these different
rules because I should be able to ask Atlas about them and find out their origin,
what exactly these privacy rules or other rules do". They did not remember
setting some of them. Until now every such question went to the model, which has
never been shown the record and could only guess.

THREE KINDS OF RULE, AND THIS IS THE THIRD
    jarvis_standing_rules   the owner's own "from now on, ..." rules
    jarvis_modes            "use evening mode from 9pm"
    jarvis_rules (here)     the rules Atlas itself is built to follow

HOW IT STAYS HONEST
  * Every rule carries `evidence`: a file in this repository and words that
    really stand in it. backend/test_rules.py fails when they no longer do, so
    an origin cannot be invented and cannot quietly go stale.
  * `origin` says who: "you" (the owner's decision), "picked" (chosen from
    options a session wrote) or "check" (a safety check written while building,
    with no record that the owner asked for it). It never credits the owner
    with a rule the record does not.
  * `why` is only called the reason where the record gives one (_WHY_RECORDED).
    For every other rule the answer says it is the likely reason.
  * `now` reads a switch from the module that owns it, at answer time. One that
    cannot be read says so; it is never guessed.

Read-only. It changes no rule, raises no card, and calls no model or network.
"""

from __future__ import annotations

import re
import time
from typing import Callable, Optional

#: How long "that rule" means the last one explained in the same chat.
FRESH_S = 900.0
_MAX_CHATS = 32
_LAST: dict = {}

_KEEP = "This one is fixed: no switch turns it off."
_CODE = "There is no switch for it. Changing it means changing Atlas itself."


def _learning(key: str) -> Callable[[], bool]:
    def read() -> bool:
        import jarvis_auto_learn as M
        return M.settings()[key] is True
    return read


def _history() -> bool:
    import jarvis_chat_log as M
    return M.status()["enabled"] is True


def _quiet() -> bool:
    import jarvis_smart_memory as M
    return M.enabled("quiet_recall") is True


def _r(rid, group, title, what, why, origin, when, change, evidence, topic, *,
       now=None, why_asks=""):
    return {"id": rid, "group": group, "title": title, "what": what, "why": why,
            "origin": origin, "when": when, "change": change, "evidence": evidence,
            "topic": topic, "now": now, "why_asks": why_asks}


GROUPS = (("fixed", "The fixed rules"), ("memory", "Memory and chats"),
          ("asking", "Asking you first"))

#: `topic` is matched inside "the rule about <...>"; `why_asks` is matched inside
#: a "why do you / can you ..." question, so it is much narrower.
RULES = (
    _r("private_local", "fixed", "Private things stay on your PC",
       "Email, files, passwords and saved memories are handled by the AI on your PC, "
       "not an online one. A few exceptions need your yes first, such as a locked "
       "backup file, or details you list on the card for a support chat.",
       "So your private life is not sent to a company.",
       "fixed", "It is the first of the five fixed rules. The record I have does not "
       "say what day it was set.", _KEEP,
       ("CLAUDE.md", "Anything touching email, files, credentials or stored memory stays on the local model"),
       r"private things|privacy|stay(?:s|ing)? (?:on|local)|(?:my|the) data|cloud|online ai|local model|leav(?:e|es|ing) (?:my|the|this) pc",
       why_asks=r"(?:send|share|upload)\b.{0,40}\b(?:my|our)\b.{0,30}\b(?:data|memory|memories|email|emails|files|facts)\b.{0,30}\b(?:cloud|online|anywhere|company|companies|internet)"
                r"|(?:memory|memories|data|files|facts)\b.{0,20}\bstay\b.{0,20}\b(?:pc|computer|local)"),
    _r("no_tunnel", "fixed", "Never open to the public internet",
       "Your phone reaches your PC only over your own private network, Tailscale or "
       "NordVPN Meshnet. Atlas never makes a public link to itself.",
       "A public link would let strangers try to get in.",
       "fixed", "It is the second of the five fixed rules. The record I have does not "
       "say what day it was set.", _KEEP,
       ("CLAUDE.md", "The app never opens a public tunnel"),
       r"tunnels?|public (?:links?|internet|access)|ngrok|cloudflare|share (?:my|your) (?:atlas|jarvis)",
       why_asks=r"(?:open|make|create|use)\b.{0,20}\b(?:public (?:links?|tunnels?)|tunnels?|ngrok)"),
    _r("keys", "fixed", "Keys are kept secret",
       "Atlas may hold keys for services you connect. A key goes only to the service "
       "it belongs to, is never written in a log, and is never saved as plain text.",
       "A leaked key would let someone use your account.",
       "you", "You decided on 17 September 2026 to allow keys. Before that they were "
       "banned completely.", _KEEP,
       ("CLAUDE.md", "the owner reversed the old blanket ban on 2026-09-17"),
       r"api keys?|\bkeys?\b|access tokens?"),
    _r("no_self_approve", "fixed", "Atlas never approves its own requests",
       "When something needs your yes, only you can give it. A yes can cover one named "
       "job, or trusted mode for one hour; it expires, ends on restart and lists what "
       "it did. If an app may be showing old information, you cannot approve until it "
       "reconnects.",
       "So a mistake, or a trick hidden in a web page, cannot say yes for you.",
       "you", "It is the fourth of the five fixed rules. You reworded it on 23 December "
       "2026 so a yes can cover one job or one hour.", _KEEP,
       ("CLAUDE.md", "The app never acts without the owner's yes"),
       r"approv(?:e|es|ing|al|als) (?:itself|yourself|things|its own|your own|automatically)|auto.?approv\w*|self.?approv\w*",
       why_asks=r"(?:never |not |don't )?approve\b.{0,20}\b(?:yourself|itself|automatically|for me|on your own)"),
    _r("non_commercial", "fixed", "Atlas is not for sale",
       "Atlas is a personal project. It is not sold or listed in the Play Store.",
       "You built it for yourself.",
       "you", "It is the fifth fixed rule. You said on 28 September 2026 that it will "
       "never be commercialized.", _KEEP,
       ("CLAUDE.md", "will never be commercialized"),
       r"commerciali?[sz]\w*|commercial|for sale|sell(?:ing)?|play store"),

    _r("own_words", "memory", "Atlas learns only from your own words",
       "Atlas saves everyday facts by itself, but only from what you type or say. It "
       "does not learn that way from web pages, emails, documents or tool results.",
       "Otherwise a web page could plant a false memory about you.",
       "you", "You decided it on 24 September 2026.",
       "You can switch automatic learning on or off in Settings, Learning. What it may "
       "learn from has no switch.",
       ("CLAUDE.md", "owner's own words only (never from web pages, emails, documents, notes or tool output)"),
       r"learn(?:s|ing)?(?: automatically| by (?:itself|yourself)| from.*)?|automatic learning|my own words only",
       now=("Automatic learning", _learning("auto")),
       why_asks=r"learn\b.{0,20}\bfrom\b.{0,20}\b(?:web|websites?|emails?|documents?|notes|files)"),
    _r("sensitive", "memory", "Sensitive topics ask first",
       "Health, money and private details about other people are saved only after you "
       "say yes. Answers that use one stay on screen and are not read aloud, unless "
       "you allow that in the voice settings.",
       "These do the most harm if they are wrong or overheard.",
       "you", "You decided it on 24 September 2026.",
       "You can loosen it in Settings, Learning: \"Also remember sensitive topics "
       "automatically\". Turning that on asks for your yes.",
       ("CLAUDE.md", "Sensitive topics (health, money, passwords and account details, private details about other people) still wait for the owner's yes"),
       r"sensitive(?: topics?| things| facts?)?|health|money|private details",
       now=("Remembering sensitive topics without asking", _learning("auto_sensitive")),
       why_asks=r"ask\b.{0,30}\b(?:before|to)\b.{0,20}\b(?:remember\w*|sav\w+)\b.{0,30}\b(?:health|money|sensitive|medical)"),
    _r("secrets_ask", "memory", "Passwords and ID numbers always ask",
       "A password, PIN, account number, ID number, birthday, phone number or email "
       "address is never saved as a memory without your yes, whatever your other "
       "settings are.",
       "These could be used to get into your accounts or pretend to be you.",
       "you", "It was decided on 24 September 2026, after safety research. Birthdays "
       "and contact details were added later.", _KEEP,
       ("docs/DECISIONS.md", "Passwords, PINs, account numbers and ID numbers always wait for the owner's yes"),
       r"passwords?|pins?|id numbers?|account numbers?|birthdays?|phone numbers?",
       why_asks=r"(?:passwords?|pins?|id numbers?|account numbers?)\b.{0,20}\b(?:always )?(?:ask|need|wait)"),
    _r("other_people", "memory", "Everyday facts about other people save by themselves",
       "\"My sister likes jazz\" is saved without asking. Someone's health, money, "
       "address or contact details still ask first.",
       "Everyday facts are useful and low risk; the rest is their private life.",
       "you", "It was decided on 25 September 2026.",
       "It is part of automatic learning, in Settings, Learning.",
       ("docs/DECISIONS.md", "Everyday facts about people the owner mentions save automatically"),
       r"(?:other|about) people|my (?:family|friends)|someone else"),
    _r("corrections", "memory", "Plain corrections happen at once, with Undo",
       "When you say something changed, like \"I live in Leeds now\", I update it at once, "
       "show what it was, and offer Undo. The old fact is kept as history. I still ask first "
       "when I am not sure, and for health, money, private details or a pinned fact.",
       "I could misread you and replace something true, so anything doubtful waits.",
       "check", "It was written as a safety check when automatic learning was built, on "
       "24 September 2026. I have no record of you asking for it. On 22 December 2026 you "
       "chose to loosen it: correct everyday facts at once, show you, and offer Undo.",
       "Turning automatic learning off makes every correction ask again.",
       ("docs/JARVIS-API.md", "a proposal that would replace a stored fact"),
       r"corrections?|correcting|changing (?:a|my) (?:fact|memory)|replac(?:e|ing) (?:a|my) fact",
       why_asks=r"corrections?\b.{0,20}\b(?:need|ask|wait)|ask\b.{0,20}\bbefore\b.{0,12}\b(?:changing|correcting|replacing|updating)\b.{0,14}\b(?:facts?|memory|memories)"),
    _r("reworded", "memory", "Facts must use your own words",
       "If I had to reword what you said to make a fact, I ask before saving it.",
       "Rewording can lose a small word like \"not\" and turn a fact around.",
       "picked", "The check was written on 24 September 2026. On 2 November 2026 you "
       "picked a switch that lets reworded facts save by themselves.",
       "The switch is in Settings, Learning: \"Save facts even when Jarvis had to reword "
       "them\". Turning it on asks for your yes.",
       ("docs/DECISIONS.md", "One memory switch that trusts Jarvis's rewording, and nothing else"),
       r"reword(?:ed|ing)?(?: facts?)?|exact words|paraphras\w+",
       now=("Saving reworded facts without asking", _learning("auto_paraphrase"))),
    _r("old_chats", "memory", "Old chats are for you, not the AI",
       "You can search your old chats on screen. The AI is not given them to answer "
       "with.",
       "Words from an old chat could reach an answer without the checks that saved facts "
       "go through.",
       "picked", "You picked it on 27 September 2026 from a list of options. On 22 "
       "December 2026 you chose to change it: the AI on your PC may read old chats when "
       "you ask about the past. That is planned but not built yet.", _CODE,
       ("docs/DECISIONS.md", "(shown on screen only; nothing saved, nothing handed to the AI)"),
       r"(?:my |the )?(?:old|past|previous|earlier) (?:chats?|conversations?)|chat search",
       why_asks=r"(?:read|see|use|look (?:at|through))\b.{0,14}\b(?:old|past|previous|earlier) (?:chats?|conversations?)"),
    _r("chat_history", "memory", "Your chats are kept on your PC, locked",
       "Chats and what you say by voice are saved on your PC, encrypted, which means "
       "scrambled so other programs cannot read them.",
       "So you can go back to them without anyone else reading them.",
       "you", "You decided it on 24 September 2026.",
       "You can switch chat history off in Settings. Turning it off is immediate.",
       ("CLAUDE.md", "is kept on the PC by default"),
       r"chat history|keeping (?:my )?chats|sav(?:e|ing) (?:my )?chats|voice transcripts?",
       now=("Chat history", _history)),
    _r("temporary", "memory", "Temporary chats leave nothing behind",
       "A temporary chat uses none of your memory, saves none, and is not kept in chat "
       "history.",
       "So you can talk about something without it being remembered.",
       "you", "The record calls it your decision, from 25 September 2026.", _KEEP,
       ("docs/ARCHITECTURE.md", "A temporary chat uses and makes no memory"),
       r"(?:temporary|private|incognito) chats?"),
    _r("mood", "memory", "Habits and moods are never learned",
       "What you log as a habit or a mood stays in that log. It never becomes a saved "
       "fact about you.",
       "A question about it could turn up just after a hard moment.",
       "picked", "You picked it from a list of options on 2 November 2026.", _KEEP,
       ("docs/DECISIONS.md", "Habit and mood data are excluded from learning entirely"),
       r"(?:my )?(?:moods?|habits?)(?: (?:and|or) (?:moods?|habits?))?(?: logs?)?",
       why_asks=r"(?:learn|remember|save)\b.{0,14}\b(?:moods?|habits?)"),
    _r("crisis", "memory", "Crisis conversations are never learned from",
       "If you talk about hurting yourself, nothing from it is saved as a fact or "
       "counted, and it is never sent to an online AI.",
       "It is private, and it should never come back at you later.",
       "you", "It was decided on 27 September 2026. Keeping it away from online AI was "
       "added on 28 October 2026.", _KEEP,
       ("docs/DECISIONS.md", "Crisis messages are never learned from and never counted"),
       r"crisis(?: (?:chats?|messages?|conversations?))?"),
    _r("erase", "memory", "Forget keeps a trace, Erase does not",
       "Forget stops me using a fact but keeps its history. \"Erase the words\" wipes "
       "what it said; only the dates stay. Both ask if you are sure.",
       "Erasing cannot be undone.",
       "you", "It was decided on 24 September 2026.", _KEEP,
       ("docs/DECISIONS.md", "\"Erase the words\" joins Forget"),
       r"forget(?:ting)?|eras(?:e|ing)|delet(?:e|ing) (?:a |my )?(?:facts?|memor(?:y|ies))"),
    _r("tidy", "memory", "The overnight tidy only asks",
       "At night I look for facts that are out of date or repeated, and ask you about "
       "five at most. I change nothing by myself.",
       "Only you know which of two facts is true.",
       "you", "It was decided on 26 September 2026.",
       "The tidy has its own switch in the memory settings.",
       ("docs/DECISIONS.md", "cards only, never changing memory by itself"),
       r"(?:overnight|memory|nightly) tidy(?:ing)?"),
    _r("measured", "memory", "Memory improvements are tested first",
       "A change to how I find memories stays off until a test on your PC shows it "
       "helps.",
       "A change can sound better and make the answers worse.",
       "you", "It was decided on 26 September 2026, after memory research.",
       "\"Quieter recall\" is one of these. You can turn it on by asking.",
       ("docs/DECISIONS.md", "each measured by the memory self-test"),
       r"(?:memory )?improvements?|quieter recall|memory tests?",
       now=("Quieter recall", _quiet)),
    _r("modes", "memory", "Modes change how I talk, not what I may do",
       "A mode can change wording, answer length, tone, humour and the desktop layout. "
       "It cannot change memory, privacy or what asks first.",
       "So switching a mode never loosens anything by accident.",
       "check", "You asked for modes on 8 December 2026; the limit was set while they "
       "were being built. On 22 December 2026 you chose to let a mode pick what memory "
       "focuses on. That is planned but not built yet.", _CODE,
       ("docs/DECISIONS.md", "Modes are a bundle of wording and look settings only"),
       r"modes?(?: (?:changing|touching|and) .*)?"),

    _r("no_bulk", "asking", "No \"approve all\" button",
       "Each request gets its own yes or no.",
       "One tap on a long list would approve things you never read.",
       "check", "It is a standing rule of the project. The record I have does not say "
       "who asked for it or when.", _KEEP,
       ("CLAUDE.md", "approves in bulk"),
       r"approv(?:e|ing) (?:all|everything|in bulk)|bulk(?: approval| approving)?",
       why_asks=r"approve\b.{0,14}\b(?:all|everything|in bulk|several|them all)"),
    _r("email_card", "asking", "Email drafts ask every time",
       "Before a draft goes into your Drafts folder, I show you all of it and wait for "
       "your yes.",
       "It is your name on the email.",
       "you", "You decided it on 27 September 2026.",
       "Settings, What asks first, shows what asks now.",
       ("docs/DECISIONS.md", "Email drafts: a card every time"),
       r"emails?(?: drafts?)?|draft(?:s|ing)?(?: emails?)?",
       why_asks=r"ask\b.{0,30}\b(?:before|to)\b.{0,20}\b(?:draft\w*|writ\w+|send\w*)\b.{0,14}\bemails?"),
    _r("outside_text", "asking", "I ask more after reading outside text",
       "After I read a web page, email or file, saving a note asks first, even if it "
       "normally would not.",
       "Text I read could contain hidden instructions.",
       "you", "It was decided on 24 September 2026, after safety research.", _KEEP,
       ("docs/DECISIONS.md", "Note-writing waits for a yes after outside text"),
       r"outside text|web ?pages?|hidden instructions|prompt injection|notes?"),
    _r("catalogue", "asking", "The phone cannot browse for new AI models",
       "On the phone you can switch between models you have, or type the exact name of a "
       "new one. There is no list of new models to scroll.",
       "A download is large and changes your PC, so it is meant to be a deliberate step.",
       "you", "You allowed switching on 18 September 2026 and installing by name on 20 "
       "September 2026.", _CODE,
       ("CLAUDE.md", "there is no catalogue to scroll or search"),
       r"(?:ai )?models?(?: on (?:my|the) phone)?|installing models?"),
)

_BY_ID = {r["id"]: r for r in RULES}

#: The rules whose reason is written in the record itself, not worked out later.
_WHY_RECORDED = frozenset({"own_words", "corrections", "reworded", "old_chats", "mood",
                           "erase", "measured", "modes", "outside_text"})


# --------------------------------------------------------------------------
#   Words
# --------------------------------------------------------------------------

_WHO = {"check": "Not your own request, as far as my record shows. "}


def by_id(rid) -> Optional[dict]:
    return _BY_ID.get(rid)


def state_words(rule: dict) -> str:
    """The switch as it is now, read from its owner; "" when it has none."""
    if not rule["now"]:
        return ""
    label, read = rule["now"]
    try:
        return f"{label} is {'on' if read() else 'off'} right now."
    except Exception:                       # noqa: BLE001 - said, never guessed
        return f"I could not read whether {label[0].lower() + label[1:]} is on right now."


def why_words(rule: dict) -> str:
    if rule["id"] in _WHY_RECORDED:
        return rule["why"]
    return "My record does not give a reason. The likely one: " + rule["why"]


def origin_words(rule: dict) -> str:
    return _WHO.get(rule["origin"], "") + rule["when"]


def explain(rid: str, aspect: str = "all") -> str:
    """One rule in plain words. `aspect`: all | origin | why | change."""
    r = _BY_ID[rid]
    change = " ".join(w for w in (r["change"], state_words(r)) if w)
    if aspect == "origin":
        return (f"The rule \"{r['title']}\": {origin_words(r)}\n\n"
                f"It is written down in {r['evidence'][0]}.")
    if aspect == "why":
        return f"The rule \"{r['title']}\": {why_words(r)}\n\n{r['what']}"
    if aspect == "change":
        return f"The rule \"{r['title']}\": {change}"
    return (f"**{r['title']}**\n\n{r['what']}\n\n**Why:** {why_words(r)}\n\n"
            f"**Where it came from:** {origin_words(r)}\n\n**Changing it:** {change}")


def list_words(group: str = "") -> str:
    parts = []
    for gid, name in GROUPS:
        if group and gid != group:
            continue
        rows = [f"- {r['title']}" for r in RULES if r["group"] == gid]
        parts.append(f"**{name}**\n" + "\n".join(rows))
    return ("These are the main rules I am built to follow.\n\n" + "\n\n".join(parts)
            + "\n\nAsk about any of them, like \"where did the rule about old chats come "
              "from?\" For the rules you gave me yourself, say \"show my rules\".")


def changeable_words() -> str:
    can = [r for r in RULES if r["now"]]
    return ("These have a switch you can change:\n"
            + "\n".join(f"- {r['title']}: {state_words(r)}" for r in can)
            + "\n\nThe other rules have no switch of their own here. Ask about one to hear "
              "why, or see Settings, What asks first, for what needs your yes.")


# --------------------------------------------------------------------------
#   Which rule a sentence means
# --------------------------------------------------------------------------

def _norm(text) -> str:
    s = re.sub(r"\s+", " ", str(text or "").replace("\u2019", "'").strip().lower())
    s = re.sub(r"^(?:(?:hey |ok |okay )?(?:atlas|jarvis)[, ]+|(?:please|so|and|but) )+", "", s)
    s = re.sub(r"[?.! ]+$", "", s)
    return re.sub(r"[, ]+(?:please|atlas|jarvis)$", "", s)


def _bare(s: str) -> str:
    return re.sub(r"^(?:the|your|my|a|an|atlas's)\s+", "", s)


#: "the rule about [saving] passwords": words that may stand before the subject.
_FILLER = re.compile(r"^(?:(?:not|never|always|you|me|asking|saving|remembering|reading|using"
                     r"|searching|sending|storing|sharing|touching|having|before|about|for|with"
                     r"|my|your|the|a|an|any)\s+)+")


def find(words, loose: bool = False) -> Optional[str]:
    """The rule a short topic names ("old chats", "saving passwords"), or None.
    The topic must BE the subject: "money laundering" is not the money rule.
    `loose` lets extra words stand around it, for the model's tool only, where
    the question is already known to be about Atlas's rules. A tie is None."""
    s = _bare(_norm(words))
    if not s:
        return None
    for r in RULES:
        if s == _bare(_norm(r["title"])):
            return r["id"]
    short = _FILLER.sub("", s)
    found = [r["id"] for r in RULES
             if any(re.fullmatch(r["topic"], t) for t in {s, short})]
    if not found and loose:
        best = 0
        for r in RULES:
            size = max((len(m.group(0)) for m in
                        re.finditer(rf"(?<!\w)(?:{r['topic']})(?!\w)", s)), default=0)
            if size and size >= best:
                found = [r["id"]] if size > best else found + [r["id"]]
                best = size
    return found[0] if len(found) == 1 else None


_LIST = re.compile(
    r"(?:what(?: are|'s|'re)?|list|show me|tell me|name|explain)(?: all)?(?: of)? your"
    r"(?: own| main| built-?in)?(?: (?P<g>privacy|memory|approval|fixed))? rules"
    r"|(?:what|which)(?: (?P<g2>privacy|memory|approval|fixed))? rules do you (?:follow|have|obey|work by)"
    r"|(?:what are|list|show me|tell me) (?:the|your) (?P<five>five)(?: fixed)? rules")
_CHANGEABLE = re.compile(
    r"(?:which|what)(?: of your)? rules can (?:i|you) (?:change|turn off|switch off|loosen|edit)"
    r"|(?:which|what) of your rules (?:can i|are able to be) (?:change|changed)")

_RULE_ABOUT = r"(?:a |the |your |that |this )?rules?(?: (?:about|on|for|that says|against) )(?P<{n}>.{{2,80}})"
_RULE_NAMED = r"(?:the |your )(?P<{n}>.{{2,60}}?) rule"


def _shape(before: str, after: str = "") -> tuple:
    return tuple(re.compile(before + "(?:" + body.format(n="t") + ")" + after)
                 for body in (_RULE_ABOUT, _RULE_NAMED))


_ABOUT = tuple(
    (aspect, rx) for aspect, group in (
        ("origin", (_shape(r"where (?:did|does) ", r" (?:come from|start)"),
                    _shape(r"(?:who|when) (?:made|set|decided|wrote|added|created|chose) "),
                    _shape(r"when (?:was|were) ", r" (?:made|set|decided|added|created|written)"),
                    _shape(r"when did (?:i|we) (?:make|set|decide|choose|pick|add) "),
                    _shape(r"what(?:'s| is) the (?:origin|history|source) of "))),
        ("change", (_shape(r"(?:can|could|how (?:do|can)) i (?:change|turn off|switch off|loosen|remove|edit) "),)),
        ("why", (_shape(r"why (?:do (?:you|we|i) have|is there|did (?:i|you|we) (?:make|set|add|choose)) "),)),
        ("all", (_shape(r"(?:tell me(?: more)? about|explain|describe|what(?:'s| is)) "),
                 _shape(r"what (?:does|do) ", r" (?:do|mean|say|cover)"))),
    ) for pair in group for rx in pair)

_FOLLOW = (
    ("origin", re.compile(
        r"where (?:did|does) (?:that|this|the) rule come from"
        r"|(?:who|when) (?:made|set|decided|wrote|added) (?:that|this|the) rule"
        r"|when was (?:that|this|the) rule (?:made|set|decided|added|written)"
        r"|when did (?:i|we) (?:decide|set|make|choose|pick) (?:that|this) rule"
        r"|what(?:'s| is) the origin of (?:that|this) rule")),
    ("why", re.compile(r"why (?:is (?:that|this) (?:a|the) rule|do you have (?:that|this) rule"
                       r"|is there (?:that|this) rule|does (?:that|this) rule exist)")),
    ("change", re.compile(r"(?:can|could|how (?:do|can)) i (?:change|turn off|loosen|remove)"
                          r" (?:that|this) rule")),
    ("all", re.compile(r"(?:tell me more about|explain) (?:that|this) rule"
                       r"|what does (?:that|this) rule (?:do|mean)")),
)
#: A question about how Atlas behaves, never an order. "Can you save my mood as
#: happy" and "can you send my email to Sam" are orders and must stay so: the
#: only "can you" taken here is the bare one about old chats.
_WHY_OPEN = re.compile(r"^(?:why (?:do|does|don't|can't|cannot|can|won't|are|is|must)\b"
                       r"|(?:do|are) you\b)")
_CAN_OLD_CHATS = re.compile(
    r"(?:can|can't|could|do) you (?:read|see|look (?:at|through)|use) (?:all )?(?:of )?my"
    r" (?:old|past|previous|earlier) (?:chats?|conversations?)")


def parse(text) -> Optional[dict]:
    """{"kind": "list" | "changeable" | "rule" | "last", ...} or None. Whole
    sentences only. A topic Atlas has no rule about is None, so "what's the rule
    about offside" stays an ordinary question."""
    s = _norm(text)
    if not s or len(s) > 160 or "\n" in str(text or "").strip():
        return None
    m = _LIST.fullmatch(s)
    if m:
        g = "fixed" if m.group("five") else (m.group("g") or m.group("g2") or "")
        return {"kind": "list", "group": {"approval": "asking"}.get(g, g)}
    if _CHANGEABLE.fullmatch(s):
        return {"kind": "changeable"}
    for aspect, rx in _FOLLOW:
        if rx.fullmatch(s):
            return {"kind": "last", "aspect": aspect}
    for aspect, rx in _ABOUT:
        m = rx.fullmatch(s)
        if m:
            rid = find(m.group("t"))
            if rid:
                return {"kind": "rule", "id": rid, "aspect": aspect}
    if _CAN_OLD_CHATS.fullmatch(s):
        return {"kind": "rule", "id": "old_chats", "aspect": "all"}
    # Two things asked at once ("... and read my email") is not a rule question.
    if _WHY_OPEN.match(s) and " and " not in s:
        hits = [r["id"] for r in RULES
                if r["why_asks"] and re.search(rf"\b(?:{r['why_asks']})\b", s)]
        if len(hits) == 1:
            return {"kind": "rule", "id": hits[0], "aspect": "all"}
    return None


def answer(got: dict, chat: str = "", now: Optional[float] = None) -> str:
    """The reply. Remembers which rule was last explained in this chat (its id
    and a time, in memory only) so "where did that rule come from?" works."""
    now = time.time() if now is None else now
    kind = got.get("kind")
    if kind == "list":
        g = got.get("group") or ""
        if g == "privacy":
            return (list_words("fixed").split("\n\nAsk about any")[0] + "\n\n"
                    + "\n\n".join(list_words("memory").split("\n\n")[1:]))
        return list_words(g)
    if kind == "changeable":
        return changeable_words()
    rid = got.get("id")
    if kind == "last":
        last = _LAST.get(str(chat or ""))
        if not chat or not last or now - last[1] > FRESH_S:
            return ("Which rule do you mean? Say its subject, like \"where did the rule about "
                    "old chats come from?\", or ask \"what are your rules?\"")
        rid = last[0]
    if rid not in _BY_ID:
        return "I have no rule by that name."
    if chat:
        _LAST.pop(str(chat), None)
        _LAST[str(chat)] = (rid, now)
        while len(_LAST) > _MAX_CHATS:
            _LAST.pop(next(iter(_LAST)))
    return explain(rid, got.get("aspect") or "all")


def tool_result(words) -> Optional[dict]:
    """For the model's feature_guide tool: "rule: old chats", or "rules" for the
    list. None when the words do not ask for a rule."""
    s = _norm(words)
    m = re.fullmatch(r"(?:your )?rules?(?:\s*:\s*|\s+(?:about|on|for)\s+)?(?P<t>.*)", s)
    if not m:
        return None
    topic = m.group("t").strip()
    if not topic:
        return {"ok": True, "kind": "rules", "words": list_words()}
    rid = find(topic, loose=True)
    if rid is None:
        return {"ok": True, "kind": "rules", "words":
                "There is no rule in my list about that. Say so; do not guess.\n\n" + list_words()}
    return {"ok": True, "kind": "rule", "id": rid, "words": explain(rid)}
