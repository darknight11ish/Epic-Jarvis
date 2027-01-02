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

  * `changed` is the rule's history, dated. "What changed in your rules?" reads
    it. A new decision that touches a rule adds a line here
    (decisions.d/README.md; backend/test_rules.py fails when it does not).

docs/BUILT-IN-RULES.md is this list, written out by tools/gen_built_in_rules.py.

Read-only. It changes no rule, raises no card, and calls no model or network.
Changing a rule is the owner's decision, never something a chat can do.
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
       now=None, why_asks="", changed=()):
    return {"id": rid, "group": group, "title": title, "what": what, "why": why,
            "origin": origin, "when": when, "change": change, "evidence": evidence,
            "topic": topic, "now": now, "why_asks": why_asks, "changed": changed}


#: In the order that affects the owner most; the list and the document use it.
GROUPS = (("fixed", "The fixed rules"), ("asking", "Asking you first"),
          ("memory", "Memory and chats"), ("limits", "Phone, PC and Android limits"))

#: `topic` is matched inside "the rule about <...>"; `why_asks` is matched inside
#: a "why do you / can you ..." question, so it is much narrower.
RULES = (
    _r("private_local", "fixed", "Private things stay on your PC",
       "Email, files, passwords and saved memories are handled by the AI on your PC, "
       "not an online one. A few exceptions need your yes first, such as a locked "
       "backup file, or details you list on the card for a support chat. In Atlas Live "
       "you also allowed an email or file result to go to an online AI, only after a card "
       "showing that text, every time, and only if you turn it on (off by default).",
       "So your private life is not sent to a company.",
       "fixed", "It is the first of the five fixed rules. The record I have does not "
       "say what day it was set.", _KEEP,
       ("CLAUDE.md", "Anything touching email, files, credentials or stored memory stays on the local model"),
       r"private things|privacy|stay(?:s|ing)? (?:on|local)|(?:my|the) data|cloud|online ai|local model|leav(?:e|es|ing) (?:my|the|this) pc",
       changed=(("2026-12-22", "You allowed one exception: an email or file result in "
                              "Atlas Live may go to an online AI, after a card every time."),),
       why_asks=r"(?:send|share|upload)\b.{0,40}\b(?:my|our)\b.{0,30}\b(?:data|memory|memories|email|emails|files|facts)\b.{0,30}\b(?:cloud|online|anywhere|company|companies|internet)"
                r"|(?:memory|memories|data|files|facts)\b.{0,20}\bstay\b.{0,20}\b(?:pc|computer|local)"),
    _r("screenshots_local", "fixed", "Screenshots never go to a cloud model",
       "Atlas reads your screenshots only on your own phone or PC. Neither the pictures nor "
       "the words read from them are sent to a cloud model or an online service, and no card "
       "can approve it.",
       "So what is in your screenshots is not scanned by a company.",
       "you", "You said on 27 December 2026 that you don't want your screenshots scanned by "
       "a cloud model.", _KEEP,
       ("backend/jarvis_screenshot_lock.py", "screenshots, and words read from them, never leave this PC"),
       r"screen ?shots?",
       changed=(("2026-12-27", "You said screenshots are never to be scanned by a cloud model."),),
       why_asks=r"(?:send|upload|share|scan|read)\b.{0,30}\bscreen ?shots?\b.{0,30}\b(?:cloud|online|internet|company)"),
    _r("no_tunnel", "fixed", "Never open to the public internet",
       "Your phone reaches your PC only over your own private network, Tailscale or "
       "NordVPN Meshnet. Atlas never makes a public link to itself.",
       "A public link would let strangers try to get in.",
       "fixed", "It is the second of the five fixed rules. The record I have does not "
       "say what day it was set.", _KEEP,
       ("CLAUDE.md", "The app never opens a public tunnel"),
       r"tunnels?|public (?:links?|internet|access)|ngrok|cloudflare|share (?:my|your) (?:atlas)",
       why_asks=r"(?:open|make|create|use)\b.{0,20}\b(?:public (?:links?|tunnels?)|tunnels?|ngrok)"),
    _r("keys", "fixed", "Keys are kept secret",
       "Atlas may hold keys for services you connect. A key goes only to the service "
       "it belongs to, and is never saved as plain text. Atlas also keeps keys out of "
       "its logs by design and with scrubbers that look for known key shapes, but those "
       "scrubbers are a safety net, not a guarantee.",
       "A leaked key would let someone use your account.",
       "you", "You decided on 17 September 2026 to allow keys. Before that they were "
       "banned completely.", _KEEP,
       ("CLAUDE.md", "the owner reversed the old blanket ban on 2026-09-17"),
       r"api keys?|\bkeys?\b|access tokens?",
       changed=(("2026-09-17", "You allowed keys. Before that they were banned."),
                ("2026-12-30", "The promise about logs was made accurate: the scrubbers "
                               "are a safety net, not a guarantee."))),
    _r("no_self_approve", "fixed", "Atlas never approves its own requests",
       "When something needs your yes, only you can give it. A yes can cover one named "
       "job, or trusted mode for one hour; it expires, ends on restart and lists what "
       "it did. GitHub has three shortcuts you may switch on: one card for a whole job, "
       "no card to re-run a test or open a draft, and projects whose pull requests merge "
       "by themselves. The last two stay on until you turn them off. If an app may be "
       "showing old information, you cannot approve until it reconnects.",
       "So a mistake, or a trick hidden in a web page, cannot say yes for you.",
       "you", "It is the fourth of the five fixed rules. You reworded it on 23 December "
       "2026 so a yes can cover one job or one hour, and on 26 December 2026 you added "
       "three GitHub shortcuts, each off until you turn it on.",
       "Say \"which GitHub shortcuts are on\" to see them. Turning one off is instant.",
       ("CLAUDE.md", "The app never acts without the owner's yes"),
       r"approv(?:e|es|ing|al|als) (?:itself|yourself|things|its own|your own|automatically)|auto.?approv\w*|self.?approv\w*",
       changed=(("2026-12-26", "You added three GitHub shortcuts, each off until you turn it on."),
                ("2026-12-30", "You let the phone read and scroll your listed apps without a card "
                               "when you ask. You can have it ask every time."),
                ("2026-12-30", "Turning that no-card reading and scrolling back on now asks for "
                               "your fingerprint or PIN on the phone.")),
       why_asks=r"(?:never |not |don't )?approve\b.{0,20}\b(?:yourself|itself|automatically|for me|on your own)"),
    _r("non_commercial", "fixed", "Atlas is not for sale",
       "Atlas is a personal project. It is not sold or listed in the Play Store.",
       "You built it for yourself.",
       "you", "It is the fifth fixed rule. You said on 28 September 2026 that it will "
       "never be commercialized.", _KEEP,
       ("CLAUDE.md", "will never be commercialized"),
       r"commerciali?[sz]\w*|commercial|for sale|sell(?:ing)?|play store",
       changed=(("2026-09-28", "You said Atlas will never be sold."),)),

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
       why_asks=r"learn\b.{0,20}\bfrom\b.{0,20}\b(?:web|websites?|emails?|documents?|notes|files)",
       changed=(("2026-09-24", "You made learning from your own words automatic."),)),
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
       r"(?:other|about) people|my (?:family|friends)|someone else",
       changed=(("2026-09-25", "Everyday facts about other people now save by themselves."),)),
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
       why_asks=r"corrections?\b.{0,20}\b(?:need|ask|wait)|ask\b.{0,20}\bbefore\b.{0,12}\b(?:changing|correcting|replacing|updating)\b.{0,14}\b(?:facts?|memory|memories)",
       changed=(("2026-12-22", "You loosened it: everyday facts are corrected at once, with Undo."),)),
    _r("reworded", "memory", "Facts must use your own words",
       "If I had to reword what you said to make a fact, I ask before saving it.",
       "Rewording can lose a small word like \"not\" and turn a fact around.",
       "picked", "The check was written on 24 September 2026. On 2 November 2026 you "
       "picked a switch that lets reworded facts save by themselves.",
       "The switch is in Settings, Learning: \"Save facts even when Atlas had to reword "
       "them\". Turning it on asks for your yes.",
       ("docs/DECISIONS.md", "One memory switch that trusts Jarvis's rewording, and nothing else"),  # Atlas: a dated title keeps the old name
       r"reword(?:ed|ing)?(?: facts?)?|exact words|paraphras\w+",
       now=("Saving reworded facts without asking", _learning("auto_paraphrase")),
       changed=(("2026-11-02", "You picked a switch that lets reworded facts save."),)),
    _r("old_chats", "memory", "Old chats are for you, not the AI",
       "You can search your old chats on screen. The AI is not given them to answer "
       "with. If you switch on chat topic notes, it is given short notes made from "
       "them.",
       "Words from an old chat could reach an answer without the checks that saved facts "
       "go through.",
       "picked", "You picked it on 27 September 2026 from a list of options. On 22 "
       "December 2026 you chose to change it: the AI on your PC may read old chats when "
       "you ask about the past. That is planned but not built yet. On 26 December 2026 you also allowed topic notes made from saved chats, off until you switch them on. The notes are built.", _CODE,
       ("docs/DECISIONS.md", "(shown on screen only; nothing saved, nothing handed to the AI)"),
       r"(?:my |the )?(?:old|past|previous|earlier) (?:chats?|conversations?)|chat search",
       why_asks=r"(?:read|see|use|look (?:at|through))\b.{0,14}\b(?:old|past|previous|earlier) (?:chats?|conversations?)",
       changed=(("2026-12-22", "You chose to let the AI on your PC read old chats when you ask about the past. Planned, not built yet."), ("2026-12-26", "You allowed topic notes made from saved chats, off until you switch them on. Built the same day."))),
    _r("chat_history", "memory", "Your chats are kept on your PC, locked",
       "Chats and what you say by voice are saved on your PC, encrypted, which means "
       "scrambled so other programs cannot read them.",
       "So you can go back to them without anyone else reading them.",
       "you", "You decided it on 24 September 2026.",
       "You can switch chat history off in Settings. Turning it off is immediate.",
       ("CLAUDE.md", "is kept on the PC by default"),
       r"chat history|keeping (?:my )?chats|sav(?:e|ing) (?:my )?chats|voice transcripts?",
       now=("Chat history", _history)),
    _r("usage_history", "memory", "Nothing about how you use Atlas is recorded unless you turn it on",
       "Timing and usage history is off until you turn it on. When on, it holds numbers only, "
       "never your words or audio, and stays on your PC. The technical lines in this PC's own log "
       "follow the same switch; the safety lines (approvals, refusals, security) are always kept.",
       "So keeping a record of your use is your choice, not a default.",
       "you", "You decided it on 31 December 2026.",
       "Turn it on, off or delete it under \"How Atlas is doing\". Turning it on takes an "
       "approval card; off is immediate.",
       ("decisions.d/2026-12-31-voice-stats-page.md", "all analytics logging is opt-in"),
       r"usage history|analytics|usage (?:stats|logging)|timing history",
       changed=(("2026-12-31", "You ruled that all analytics logging is opt-in: nothing is "
                               "recorded until you turn it on."),
                ("2027-01-01", "The technical usage lines in this PC's own log follow the "
                               "same switch. Approvals, refusals and security lines do not."),
                ("2027-01-02", "Atlas's ratings of its own answers follow the switch too. Useful "
                               "logging is offered and asked for, never switched on for you."))),
    _r("temporary", "memory", "Temporary chats are not kept in history or learned from",
       "A temporary chat uses none of your saved memory, is not kept in chat history, and "
       "is never learned from. Other local records may still note that a turn happened.",
       "So you can talk about something without it being remembered.",
       "you", "The record calls it your decision, from 25 September 2026.", _KEEP,
       ("docs/ARCHITECTURE.md", "A temporary chat uses and makes no memory"),
       r"(?:temporary|private|incognito) chats?",
       changed=(("2026-12-30", "The promise was made accurate: other local records may "
                               "still note that a turn happened."),)),
    _r("growth", "asking", "Chores off you, not your choices",
       "I take chores off you, not your choices. I offer and you decide. I teach when "
       "you want to learn, stay honest, never guilt you or act like a person who needs "
       "you, and my offers can be switched off.",
       "You said you do not want a user getting dumbed down or overly reliant on a "
       "program like Atlas.",
       "picked", "You picked it on 27 December 2026.",
       "Set Coaching to Off in Settings to stop the week in review asking what to hand "
       "over. Say \"teach me how to\" and a task to learn it yourself.",
       ("docs/ARCHITECTURE.md", "Atlas takes chores off you, not your choices"),
       r"chores|(?:over.?)?relian(?:t|ce)|depend(?:ent|ence|ing) on (?:you|atlas)|"
       r"dumb(?:ed|ing)? down|teach(?:ing)? me",
       changed=(("2026-12-27", "You added it."),)),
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
       r"crisis(?: (?:chats?|messages?|conversations?))?",
       changed=(("2026-10-28", "Crisis messages are also kept away from online AI."),)),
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
    _r("modes", "memory", "Modes never let me do more",
       "A mode can change how I talk and look, pick a face and a model, hold tools back "
       "and make security stricter. It can never make me ask less or do more. A rule of yours "
       "leaves what you set by hand, and never raises security: only a mode you start does.",
       "So switching a mode never loosens anything by accident.",
       "check", "You asked for modes on 8 December 2026, kept to wording and look. On 27 "
       "December 2026 you asked for modes to be a core part of Atlas, shared by both apps "
       "and easy to change. Letting a mode pick what memory focuses on is planned but not "
       "built yet.", _CODE,
       ("docs/DECISIONS.md", "Modes are a bundle of wording and look settings only"),
       r"modes?(?: (?:changing|touching|and) .*)?",
       changed=(("2026-12-22", "You chose to let a mode pick what memory focuses on. Planned, not built yet."),
                ("2026-12-27", "A mode can now also pick a colour, face and model, hold tools "
                               "back and raise security. It still never loosens anything."),
                ("2026-12-30", "A mode turned on by a rule now leaves what you set by hand, and "
                               "never raises security."))),

    _r("no_bulk", "asking", "No \"approve all\" button",
       "Each request gets its own yes or no.",
       "One tap on a long list would approve things you never read.",
       "unrecorded", "It is a standing rule of the project; no date is recorded either.", _KEEP,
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
    _r("catalogue", "asking", "A new AI model needs your yes",
       "Switching or installing a model raises an approval card, on the phone as on the PC. "
       "The phone may also show a list of new models to browse.",
       "A download is large and changes your PC, so it is meant to be a deliberate step.",
       "you", "You allowed switching from the phone on 18 September 2026, installing by name "
       "on 20 September 2026 and browsing the list on 23 December 2026.", _CODE,
       ("CLAUDE.md", "the phone may browse the model list"),
       r"(?:ai )?models?(?: on (?:my|the) phone)?|installing models?",
       changed=(("2026-09-18", "You allowed switching models from the phone."),
                ("2026-09-20", "You allowed installing a model by name from the phone."),
                ("2026-12-23", "You allowed the phone to browse the list of new models."),)),

    _r("loosen_checked", "asking", "Making me ask less needs a checked yes",
       "Making me stricter happens at once. Making me ask less takes one card that you "
       "check with Windows Hello on the PC or your fingerprint or PIN on the phone. "
       "Turning Lockdown off is done on the PC.",
       "So someone holding an unlocked device cannot quietly switch your safety off.",
       "you", "You chose on 26 September 2026 that this is done on the PC only. On 13 "
       "December 2026 you let the phone ask too, with a checked card.",
       "You can ask in chat to loosen a line; you still have to approve the card.",
       ("docs/ARCHITECTURE.md", "I want the phone to have the fully approval abilities with safe guards"),
       r"loosen(?:ing)?(?: what asks first)?|lock ?down",
       why_asks=r"(?:turn off|switch off|disable)\b.{0,14}\block ?down|stop asking\b.{0,20}\b(?:from|on) (?:my |the )?phone",
       changed=(("2026-12-13", "The phone may now ask to loosen what asks first, with a "
                               "checked card."),)),
    _r("scheduled", "asking", "A schedule asks when you set it up",
       "When something you schedule needs your yes, one card asks as you set it up. "
       "It then runs without asking unless something differs from what you approved; "
       "then it waits and asks. You can allow some differences. A repeat asks again "
       "after 30 days. Daily backups are the one exception: one card turns them on and "
       "they stay on until you turn them off.",
       "So a plan does not stall at the moment it should run.",
       "you", "You decided it on 27 December 2026.",
       "Delete it under Coming up to stop it. Loosening what may differ takes a card.",
       ("CLAUDE.md", "scheduled modes run under one standing"),
       r"scheduled (?:modes?|tasks?)|standing approvals?|schedules?|approved? ahead",
       changed=(("2026-12-22", "New: one approval card can cover a scheduled mode."),
                ("2026-12-27", "You widened it: everything you schedule asks when you set "
                               "it up, and waits if something differs."),
                ("2026-12-29", "You chose one approval for daily backups: they stay on "
                               "until you turn them off."))),

    _r("code_box_only", "asking", "No locked box, no code checks",
       "When I fix code and run its tests, the tests only run inside my locked box on "
       "your PC: a sealed copy with no internet. If the box is not set up, I do not run "
       "them. After three failed tries on one job I stop. (Building an Android app "
       "still follows your locked box setting.)",
       "So code a model wrote cannot touch your files.",
       "picked", "It came from the plan for Atlas fixing itself, 30 December 2026.",
       "Set the box up once on the PC: python jarvis_code_box.py prepare.",
       ("backend/jarvis_code_box.py", "NO BOX, NO RUN"),
       r"locked box|sandbox(?:ed)? tests?|code checks?",
       changed=(("2026-12-30", "New: code checks run only inside the locked box."),)),
    _r("self_protected", "asking", "I never change or merge my own safety files",
       "In my own project I never change the approval gate, the rules, the locked box, "
       "the cloud review, the instructions file, the test setup or the automatic checks "
       "on GitHub. A pull request that changes one is never merged by itself: you merge "
       "it. In fact only release notes, roadmap pages and pictures in the docs ever "
       "merge by themselves there.",
       "So I cannot loosen my own rules.",
       "picked", "It came from the plan for Atlas fixing itself, 30 December 2026.", _CODE,
       ("backend/jarvis_self_improve.py", "def protected_file"),
       r"protected files?|safety files?|merge your own (?:rules|safety)",
       changed=(("2026-12-30", "The list grew, and it now also stops merging by itself."),
                ("2027-01-01", "Only a short list of harmless files merges by itself."))),
    _r("phone_limits", "limits", "The phone may do more than it used to",
       "The phone may browse the model list, edit the memory map and edit deep settings, "
       "with the same approval cards as the PC. Allowed does not always mean built yet. "
       "Still not on the phone: approving in bulk and clearing a rush latch.",
       "You asked for the phone to have them.",
       "you", "You decided it on 23 December 2026. It replaced an older limit.", _CODE,
       ("CLAUDE.md", "the phone may browse the model list"),
       r"memory (?:map|graph)(?: on (?:my|the) phone)?|(?:deep )?(?:config|settings) editing|phone limits?",
       why_asks=r"(?:edit|change)\b.{0,20}\b(?:memory (?:map|graph)|galaxy)\b.{0,20}\bphone",
       changed=(("2026-10-26", "You allowed a look-only picture of memory on the phone."),
                ("2026-12-23", "You allowed the model list, memory map editing and deep "
                               "settings on the phone."),)),
    _r("phone_speech", "limits", "Your PC turns speech into words",
       "The phone sends what you say to your PC to be written down. The one exception: "
       "while the PC cannot be reached, or on a phone set up as \"Just this phone\" with "
       "no PC at all, the talk button on an unlocked phone may do it on the phone, and "
       "sends nothing.",
       "So there is one place that hears you and writes it down.",
       "unrecorded", "It is a standing rule of the project. On 14 December 2026 you chose "
       "the exception for when the PC is off, and on 26 December 2026 the same for a phone "
       "with no PC.", _CODE,
       ("CLAUDE.md", "A client must not do speech-to-text"),
       r"speech.to.text|transcrib\w+(?: on (?:my|the) phone)?",
       changed=(("2026-12-14", "You allowed speech to words on the phone while the PC cannot "
                               "be reached."),
                ("2026-12-26", "You allowed the same on a phone with no PC at all, when you "
                               "chose all of step 1 of the phone-only plan."),)),
    _r("one_preset", "limits", "One preset's model at a time",
       "Only one preset's model is loaded at a time. Choosing another unloads the first, "
       "so each preset can use all three graphics cards.",
       "So no card has to be held back for a preset you are not using.",
       "you", "It was decided on 17 and 18 November 2026.", _CODE,
       ("CLAUDE.md", "Only one preset's model may be loaded at a time"),
       r"(?:one )?presets?(?: models?)?",
       why_asks=r"(?:run|load|use)\b.{0,20}\b(?:two|both|several) (?:presets?|models?)\b.{0,20}\b(?:at once|at the same time|together)",
       changed=(("2026-11-17", "Replaced the older plan of one model per graphics card."),)),
    _r("live_untrained", "asking", "Live before your voice is trained is limited",
       "Atlas Live needs your voice trained first, unless you turn on \"Use Atlas Live "
       "without voice training\". Then I can't tell who is speaking: it starts from a "
       "button, the phone must be unlocked, and by voice I only add timers, reminders and "
       "to-dos, or cancel a timer. Web searches, lights, plugs and fans ask on a card. "
       "Nothing goes to an online AI.",
       "So a TV or someone else in the room cannot do things in your name.",
       "you", "You picked these limits on 30 December 2026.",
       "It is off until you turn it on, with a card. Turning it off is immediate.",
       ("backend/jarvis_live.py", "Use Atlas Live without voice training"),
       r"(?:atlas )?live without (?:voice )?training|untrained (?:atlas )?live",
       why_asks=r"(?:use|start)\b.{0,30}\blive\b.{0,30}\bwithout\b.{0,20}\btrain\w*",
       changed=(("2026-12-30", "You let Atlas Live start before your voice is trained, "
                              "with limits."),)),
    _r("boot_mic", "limits", "Phone listening needs a tap after a restart",
       "After your phone restarts, \"Hey Atlas\" on the phone stays off until you tap "
       "the notice.",
       "Android will not let an app open the microphone when the phone starts.",
       "platform", "On 28 September 2026 you chose the reminder notice.",
       "No switch can change it.",
       ("docs/ARCHITECTURE.md", "Android will not let an app open the microphone at boot"),
       r"(?:phone )?restarts?|wake ?word after (?:a )?restart",
       why_asks=r"(?:hey atlas|wake ?word|listening)\b.{0,30}\b(?:restart|reboot)\w*|(?:restart|reboot)\w*\b.{0,30}\b(?:hey atlas|listening)"),
    _r("call_audio", "limits", "Calls are recorded through the microphone",
       "Atlas cannot take the sound of a phone call directly. It records with the phone's "
       "microphone while the call is on speaker.",
       "Android keeps a call's own sound away from ordinary apps.",
       "platform", "The recording feature was built around it on 4 "
       "November 2026.", "No switch can change it.",
       ("docs/DECISIONS.md", "Android blocks the call's own stream"),
       r"call recording|record(?:ing)? (?:my )?(?:phone )?calls?",
       why_asks=r"(?:record|hear)\b.{0,30}\b(?:other (?:person|side|end)|call(?:'s)? (?:audio|sound))"),
)

_BY_ID = {r["id"]: r for r in RULES}

#: The rules whose reason is written in the record itself, not worked out later.
_WHY_RECORDED = frozenset({"own_words", "corrections", "reworded", "old_chats", "mood",
                           "erase", "measured", "modes", "outside_text",
                           "growth"})


# --------------------------------------------------------------------------
#   Words
# --------------------------------------------------------------------------

_WHO = {"check": "Not your own request, as far as my record shows. ",
        "unrecorded": "The record does not say who decided it. ",
        "platform": "This is a limit of Android, not a choice by you or me. "}

_NEVER_ALONE = ("I cannot change any of them on my own, and nothing said in chat changes "
                "one. Changing a rule is your decision.")


def _date(iso: str) -> str:
    y, m, d = iso.split("-")
    month = ("January February March April May June July August September October "
             "November December").split()[int(m) - 1]
    return f"{int(d)} {month} {y}"


def history(limit: int = 0) -> list:
    """(date, title, what changed), newest first."""
    rows = sorted(((d, r["title"], w) for r in RULES for d, w in r["changed"]),
                  key=lambda x: x[0], reverse=True)
    return rows[:limit] if limit else rows


def changes_words(limit: int = 8) -> str:
    rows = history()
    lines = "\n".join(f"- {_date(d)}, **{t}**: {w}" for d, t, w in rows[:limit])
    more = len(rows) - limit
    tail = f"\n...and {more} older ones. Ask about any rule." if more > 0 else ""
    return "The newest changes to my rules that are written down:\n" + lines + tail


def fixed_words() -> str:
    rows = [f"- {r['title']}" for r in RULES if r["change"] in (_KEEP, _CODE)
            or r["origin"] == "platform"]
    return ("These have no switch. " + _NEVER_ALONE + "\n\n" + "\n".join(rows)
            + "\n\nAsk about any of them to hear why and who decided it.")


def who_words() -> str:
    names = {"you": "you", "picked": "you, from options written for you",
             "check": "added as a safety check, not asked for by you",
             "fixed": "fixed rule, the record does not say who", "platform": "Android",
             "unrecorded": "not recorded"}
    return ("Who decided each of my rules:\n"
            + "\n".join(f"- {r['title']}: {names[r['origin']]}" for r in RULES)
            + "\n\nAsk about one to hear when.")


def doc_words() -> str:
    """docs/BUILT-IN-RULES.md, whole. tools/gen_built_in_rules.py writes it."""
    out = ["# Atlas's built-in rules", "",
           "Made from `backend/jarvis_rules.py` by `py -3 tools/gen_built_in_rules.py`. "
           "Change it there, not here.", "",
           "These are the rules Atlas is built to follow. Rules you give Atlas yourself "
           "are not here: say \"show my rules\" for those. In chat or Atlas Live you can "
           "ask \"what are your rules?\", \"who decided that?\" or \"what changed in "
           "your rules?\". " + _NEVER_ALONE.replace("I cannot", "Atlas cannot")
           .replace(" my own", " its own"), "",
           "In the \"Who and when\" lines, \"you\" means the owner. \"Not recorded\" "
           "means the record does not say, and it is not guessed."]
    for gid, name in GROUPS:
        out += ["", f"## {name}", ""]
        for r in RULES:
            if r["group"] != gid:
                continue
            out.append(f"- **{r['title']}.** {r['what']}  \n  *Who and when:* "
                       f"{origin_words(r)}  \n  *Change it:* {r['change']}")
    out += ["", "## What changed, newest first", ""]
    out += [f"- {_date(d)}, {t}: {w}" for d, t, w in history()]
    return "\n".join(out) + "\n"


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
    s = re.sub(r"^(?:(?:hey |ok |okay )?(?:atlas)[, ]+|(?:please|so|and|but) )+", "", s)
    s = re.sub(r"[?.! ]+$", "", s)
    return re.sub(r"[, ]+(?:please|atlas)$", "", s)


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
    r"|(?:what are|list|show me|tell me) (?:the|your) (?P<five>five)(?: fixed)? rules"
    r"|(?:what|which) rules (?:are (?:built.?in(?:to you)?|there)|do you have)"
    r"|what are (?:the|your) built.?in rules(?: you have)?")
_CANNOT = r"(?:can't|cannot|can not)"
_FIXED = re.compile(
    r"(?:what|which)(?: of your)?(?: built.?in)? rules (?:are (?:built.?in(?:to)?(?: you)? )?"
    r"(?:that )?)?(?:i|you) " + _CANNOT + r" (?:change|turn off|switch off|edit)"
    r"|(?:what|which)(?: of your)? rules (?:are fixed|have no switch)"
    r"|(?:what|which)(?: of your)? rules " + _CANNOT + r" (?:i|you) (?:change|turn off|switch off|edit)"
    r"|(?:what|which)(?: built.?in)? rules are built.?in(?:to)? you that (?:i|you) " + _CANNOT
    + r" (?:change|turn off|edit)")
_CHANGES = re.compile(
    r"(?:what(?:'s| has| have)?(?: been)? (?:changed|new)|what changed) (?:in|about|with) "
    r"(?:your|the) (?:built.?in )?rules(?: (?:recently|lately))?"
    r"|(?:what|which)(?: of your)? rules (?:have )?changed(?: (?:recently|lately))?"
    r"|(?:have|did) (?:any of )?(?:your|the) rules (?:been )?chang(?:e|ed)(?: (?:recently|lately))?")
_WHO_ALL = re.compile(
    r"who (?:decided|made|set|wrote|chose)(?: all)? (?:your|these|the built.?in) rules")
_ORDER = re.compile(
    r"(?:(?:can|could|will|would) you )?(?:change|edit|ignore|remove|delete|turn off|"
    r"switch off|disable|break|override) (?:your (?:own )?(?:built.?in )?rules|one of your rules)"
    r"|(?:can|could|may) (?:i|you) (?:change|edit) your (?:built.?in )?rules")
#: "who decided that?" with no word "rule": only just after one was explained.
_BARE = (
    ("origin", re.compile(r"(?:who|when) (?:decided|chose|made|set) that"
                          r"|who(?:'s| is| was) that (?:decided|chosen) by"
                          r"|when was that decided")),
    ("why", re.compile(r"why is that")),
)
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
    if _FIXED.fullmatch(s):
        return {"kind": "fixed"}
    if _CHANGEABLE.fullmatch(s):
        return {"kind": "changeable"}
    if _CHANGES.fullmatch(s):
        return {"kind": "changes"}
    if _WHO_ALL.fullmatch(s):
        return {"kind": "who"}
    if _ORDER.fullmatch(s):
        return {"kind": "order"}
    if any(time.time() - at <= FRESH_S for _rid, at in _LAST.values()):
        for aspect, rx in _BARE:
            if rx.fullmatch(s):
                return {"kind": "last", "aspect": aspect}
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
        return changeable_words() + "\n\n" + _NEVER_ALONE
    if kind == "fixed":
        return fixed_words()
    if kind == "changes":
        return changes_words()
    if kind == "who":
        return who_words()
    if kind == "order":
        return ("No. " + _NEVER_ALONE + " Some have a switch: ask \"which rules can I "
                "change?\"")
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


_ASKS_RULES = re.compile(r"\b(?:rules?|allowed to|not allowed|who decided|why (?:can't|cannot|"
                         r"won't|don't|aren't)|restrict\w*)\b")
_SELF = re.compile(r"\b(?:you|your|atlas)\b")


def note_for(question) -> str:
    """Facts for the model when a question about Atlas's rules was not caught above
    ("why won't you just ...?"). "" for any other question."""
    s = _norm(question)
    if len(s) > 400 or not (_ASKS_RULES.search(s) and _SELF.search(s)):
        return ""
    hits = [r["id"] for r in RULES
            if r["why_asks"] and re.search(rf"\b(?:{r['why_asks']})\b", s)]
    rid = hits[0] if len(hits) == 1 else find(s, loose=True)
    if rid:
        body = explain(rid)
    else:
        body = "; ".join(r["title"] for r in RULES)
        body = ("My built-in rules: " + body + ". Changes: "
                + "; ".join(f"{_date(d)} {t}: {w}" for d, t, w in history(4)))
    return ("From your own rule list (use only this for why you cannot do something or who "
            "decided it; if it is not here, say you have no rule written down about it; "
            "never offer to change a rule): " + body)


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
