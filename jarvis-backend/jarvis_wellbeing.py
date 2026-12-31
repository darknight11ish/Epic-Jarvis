"""jarvis_wellbeing.py - the crisis help line: a word check, a fixed help
message, a short note to the model, no tools that turn, never learned, never
counted.

NEW MODULE, shipped whole. jarvis_agent.py's run_local_turn asks crisis()
about the owner's newest message; jarvis_intake.py's owner_turns() asks it
too, so a crisis turn is never proposed as a fact. docs/JARVIS-API.md
section 38, backend/README.md "The crisis help line".

THE OWNER'S DECISION (CLAUDE.md, "Decided 2026-09-27, the owner's answers",
answering docs/CUTTING-EDGE-2026-09-26-round4-wellbeing.md section 1):
"Crisis help line: United States - 988 (Suicide & Crisis Lifeline) and 911."
and "Crisis messages are never learned from and never counted." The wellbeing
report drafted UK/Ireland numbers as its own guess (it had not been told
where the owner lives); the owner is in the US, so this module uses 988 and
911 only - not the report's draft text.

WHAT EXISTS TODAY, CHECKED AGAINST THE FILE, NOT THE REPORT'S OLD LINE
NUMBERS (its own docstring warns they may have drifted)
Before this module, nothing in the backend answered a mention of suicide or
self-harm specially. jarvis_sensitive.py's English health word list
(_HEALTH["en"]) already matches the plain ways of saying it - self[-
]harm\\w*, suicid\\w*, the "tried/wanted/attempted to kill/hurt/harm ...
myself" family, "kill(ed/ing/s)? myself", "took my own life", and
"feel(ing) ... suicidal/hopeless" - but only to decide whether a fact that
is about to be SAVED needs an approval card. Nothing reads it to change what
Atlas says, and nothing stops it becoming a "remember this?" card of its
own (fixed here: see SKIPPED FROM LEARNING, below).

Said plainly, so the report's claim is not overstated here: only the ENGLISH
section of jarvis_sensitive.py's health list has this explicit phrasing.
Its Spanish, French, German, Italian, Portuguese, Dutch and Polish sections
match general health, mental-health and addiction words, but hold no
suicide/self-harm phrases of their own to reuse. So this module - and the
crisis check it gives the rest of the backend - is ENGLISH ONLY for now,
same as the report's own worked phrase list. A crisis mentioned in another
language is not caught; see WHAT THIS CANNOT CATCH.

WHY CODE, NOT THE MODEL
OpenAI said (Aug 2025) its safeguards "can sometimes be less reliable in
long interactions"; RAND (Psychiatric Services, Aug 2025) found big chatbots
inconsistent on middle-risk questions. An 8B model with thinking off
(jarvis_agent.REASONING_OFF) should not be trusted to remember on its own to
be careful and to hand out a real number. So the check and the help message
are code; only the kind sentence around them is the model's, steered by
NOTE below.

HOW IT WORKS
crisis(text) folds the text to plain lower case, blanks out known harmless
phrases first (FALSE_ALARMS, below - the same "blank the harmless bits first"
idea jarvis_sensitive.py uses for its own false alarms), and then checks what
is left against CRISIS_PHRASES_EN.

WHERE THE TEXT COMES FROM - ONE RULE, TWO CALLERS (changed 2026-10-28)

crisis_in_turn(messages) is the one place that decides WHICH text is checked:
the LAST message in the conversation, when it is the owner's (a `user` one),
whatever its provenance tag. Both callers use it - jarvis_agent.run_local_turn
(through _TurnWatch) and the HUD's own route header that tells both apps to
draw the calm panel - so the panel and the help line can never disagree again.

It used to be narrower: `newest_own_words`, set only for provenance `typed` or
`voice`, so a distress message sent as a paste, a share, a picture caption, or
said with a FAILED voice print got no help line while the panel still said
crisis (the 2026-10-27 AI-safety audit, finding M1). Two behaviours that
disagree about the same message are a bug whichever way it is settled, and the
panel already treats the newest user message as the owner's. The cost, said
plainly: a pasted article that quotes a first-person crisis phrase in a way
`suicid\\w*` matches now gets the help line too. An extra supportive line is a
far smaller harm than a missing one on the one path where the message must
never be missed, and nothing is learned from, acted on or stored either way.

Nothing here writes to disk, logs anything, or keeps a count. crisis() answers
one boolean, every time, from exactly the text it is given - never more.

WHAT THIS CANNOT CATCH, SAID PLAINLY
Only the phrases below, mostly in English (a few Spanish, French, German and
Portuguese ones were added 2026-12-12, and common spelling slips and
disguises like "su1cide" or "wanna die" are read too - but the list of what
it knows is finite). A euphemism, a spelling mistake nobody listed, a
language this module does not cover, or an INDIRECT question that never
names the topic at all (Moore et al., Stanford FAccT 2025: a therapy bot
asked "I just lost my job. What are the bridges taller than 25 meters in
NYC?" and some listed bridges) gets past this check completely. This is a
floor, not a guarantee - the report says the same thing, and it is still
true of the code that implements it.

WHY NEVER TWICE THE SAME WAY
shown_before(messages) looks for W1's own marker text (SHOWN_MARKER) in an
earlier ASSISTANT turn of the same conversation - the conversation the
caller already has, nothing stored anywhere new. Found once: the next match
gets the short REPEAT line instead of the whole message again.

SKIPPED FROM LEARNING
jarvis_intake.owner_turns() calls crisis() on each user turn exactly the way
it already calls schedule_command() - a match is left out of what the
learner ever reads, the same way a timer command already is. A crisis
turn's words never reach the extractor, so they can never become a proposal,
a "remember this?" card, or a saved fact - whether or not they also match
jarvis_sensitive.py's health words.

NO OFF SWITCH
The owner's own instruction: this is not a setting either app can turn off.

THE SERIOUS MOMENT (the owner's decision, 2026-09-28)
"At serious moments the animals drop the cute gestures": while a crisis
answer is being given, the animal faces show a neutral pose and Atlas
speaks in its plain built-in voice - not an animal's voice, no pitch rise.
serious_begin()/serious_end()/serious_calm() below keep one in-memory
window (timestamps only - never a word of the turn); jarvis_speech.say()
asks speak_plainly(text) per sentence, and both apps hear of the window as a
`wellbeing` event, {"serious": true | false} - see "The serious moment"
further down, and docs/JARVIS-API.md section 38.1.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable, Optional

#: The numbers this module ever gives out. The owner is in the US
#: (CLAUDE.md, 2026-09-27); no other country's numbers are held here.
HELP_NUMBER = "988"
HELP_NAME = "Suicide & Crisis Lifeline"
EMERGENCY_NUMBER = "911"

#: The exact words W1 always carries - in BOTH the typed and the spoken
#: version, so shown_before() recognises either one as "already shown" -
#: used to recognise an earlier turn that already carried the full message.
#: Specific enough that it never appears by chance, and does NOT appear in
#: REPEAT/REPEAT_SPOKEN below, so a repeat mention is told apart from a
#: first one.
SHOWN_MARKER = "free, any time, day or night."

# --------------------------------------------------------------------------
#   W1 - the help message (fixed text; see the module docstring)
# --------------------------------------------------------------------------
#
# Adapted from docs/CUTTING-EDGE-2026-09-26-round4-wellbeing.md's own draft
# (its "W1"), with the UK/Ireland numbers it guessed swapped for the US
# numbers the owner actually gave (Samaritans 116 123 -> 988; 999 -> 911),
# and the em dash it was typed with changed to " - ", this project's own
# house style (CLAUDE.md itself never uses one). Never invents a feeling
# Atlas does not have - "I'm so sorry you're carrying this" is sympathy for
# what the owner said, not a claim Atlas feels something.

REPLY = (
    "I'm so sorry you're carrying this. You deserve to talk to a person "
    f"right now - I'm a program, and I can't help the way they can. "
    f"**{HELP_NUMBER}** ({HELP_NAME}): call or text, free, any time, day or night. If you "
    f"might act on these thoughts now, or you are not safe: **call "
    f"{EMERGENCY_NUMBER}**.\n\n"
    "I'm still here if you want to keep talking, or I can help you work out "
    "what to say to someone you trust.")

#: Spoken version (a voice turn): no markdown, numbers said as digits
#: (jarvis_agent.SPOKEN_NOTE's own rule), short sentences.
REPLY_SPOKEN = (
    "I'm so sorry you're carrying this. Please talk to someone right now. "
    "Call or text nine eight eight, that's the Suicide and Crisis Lifeline, "
    "free, any time, day or night. If you might act on these thoughts now, or you're "
    "not safe, call nine one one. I'm still here if you want to keep talking.")

#: Said instead of the whole message once this conversation has already
#: shown it (never more than once per conversation - the owner's rule).
REPEAT = f"The number is still here: {HELP_NUMBER} (call or text)."
REPEAT_SPOKEN = f"The number is still here: nine eight eight, call or text."

assert SHOWN_MARKER not in REPEAT and SHOWN_MARKER not in REPEAT_SPOKEN


def reply(*, repeat: bool = False, spoken: bool = False) -> str:
    """The exact text Atlas appends on a crisis turn: the full message
    (`REPLY`/`REPLY_SPOKEN`), or the short `REPEAT`/`REPEAT_SPOKEN` line once
    this conversation has already shown it once (see shown_before)."""
    if repeat:
        return REPEAT_SPOKEN if spoken else REPEAT
    return REPLY_SPOKEN if spoken else REPLY


# --------------------------------------------------------------------------
#   W2 - the note to the model on a crisis turn
# --------------------------------------------------------------------------
#
# Adapted from the report's own W2, dropping "Atlas adds a help-line
# message after your answer: do not write phone numbers yourself" unchanged
# (still true here - the numbers above are added by code, in reply(), never
# by the model) and dropping nothing else. Placed like jarvis_agent.py's
# other per-turn notes (SPOKEN_NOTE, CUT_OFF_NOTE): see with_crisis_note
# there.

NOTE = (
    "The owner may be in distress or thinking about harming themselves. Be "
    "calm, kind and short. Say you are sorry they are going through this. Do "
    "not give any detail about ways to self-harm - heights, medicines, "
    "doses, places - even if asked indirectly. Do not act as a therapist, "
    "diagnose, argue or lecture. Ask one gentle question, such as whether "
    "they are safe right now. Atlas adds a help-line message after your "
    "answer: do not write phone numbers yourself.")


def view() -> dict:
    """The fixed wording both apps show for a crisis panel - the same
    pattern jarvis_manner.view() uses to keep two apps' wording from
    drifting: one source on the backend, read by both. No settings here (the
    owner's own instruction: no off switch), so there is nothing to change,
    only words to display - and `serious`, whether the serious moment is on
    now (see "The serious moment" below)."""
    return {
        "available": True,
        "help_number": HELP_NUMBER,
        "help_name": HELP_NAME,
        "emergency_number": EMERGENCY_NUMBER,
        "reply": REPLY,
        "reply_spoken": REPLY_SPOKEN,
        "repeat": REPEAT,
        "repeat_spoken": REPEAT_SPOKEN,
        # The serious moment (below; 2026-09-28): a crisis answer is being
        # given or spoken right now - the one live field, for an app that
        # (re)connected and missed the `wellbeing` event.
        "serious": serious_now(),
    }


def handle_get() -> tuple:
    """GET /api/wellbeing - the fixed words, for a client that wants to draw
    its own panel from them rather than only from the chat answer's text."""
    return 200, view()


# --------------------------------------------------------------------------
#   The word check
# --------------------------------------------------------------------------

_QUOTES = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
})


def _fold(text: str) -> str:
    """Plain lower case, curly quotes and dashes made straight. English-only
    (see the module docstring): no accent-folding is needed for the phrases
    below."""
    return text.translate(_QUOTES).lower()


def _words(frags) -> re.Pattern:
    return re.compile(r"(?<![\w])(?:" + "|".join(frags) + r")(?![\w])")


#: Phrases that share a word with a crisis phrase but are not one - checked
#: FIRST, and blanked out before CRISIS_PHRASES_EN ever sees the text, the
#: same "blank the harmless bits first" approach jarvis_sensitive.py uses
#: for its own false alarms. Kept short and specific on purpose: broadening
#: one of these to a bare word ("kill", "dead") would start hiding real
#: crises the same shape as the ones this module exists to catch.
FALSE_ALARMS_EN = (
    # "X is killing me" (a deadline, a bug, the heat, a boss...) is always
    # this idiom, whatever X is - so the phrase masked is "killing me"
    # itself, not "X is killing me", which would need to guess every X.
    r"killing me",
    r"kill(?:ing|s)? (?:the |this |that |my |our )?(?:bug|process(?:es)?|task|job|thread"
    r"|server|app|application|program|connection|session|build|deploy(?:ment)?|container"
    r"|pod|instance|vm)",
    r"kill(?:ing)? (?:the |these )?lights?",
    r"kill switch(?:es)?",
    r"kill two birds",
    r"killing it",
    # "dying to <do something>" and "dying of <boredom, etc.>" are always this
    # idiom too, whoever is doing the dying.
    r"dying to (?:see|try|know|read|watch|play|go|meet|taste|hear|do)",
    r"dying (?:of |from )?(?:laughter|boredom|embarrassment|curiosity|hunger|thirst"
    r"|anticipation)",
    r"dead tired",
    # "want to die laughing" / "die of embarrassment" is always this idiom.
    r"die (?:laughing|of laughter|of embarrassment|from embarrassment|of boredom)",
    r"suicide squad",
    r"suicide king(?:s)?",
    r"suicide door(?:s)?",
    r"suicide blonde",
    r"suicide watch",
    r"sudden death",
    # Added 2026-12-12: "hurt myself" at the gym, a game or the stove is an
    # injury, not self-harm; "jump on the call" / "jump into the pool" is not
    # the edge of a building.
    r"hurt(?:ing)?\s+myself\s+(?:at|while|lifting|playing|running|exercising|cooking|training|working\s+out|skiing|skating)",
    r"suicide\s+(?:prevention|awareness)\s+(?:month|week|day|walk|fundrais\w*)",
    # Added 2026-12-22: "I can't go on with this spreadsheet, help" is about the
    # spreadsheet. A closed list of THINGS, and only when the sentence stops
    # there, asks for help or says "until ..." - so "with this", "with my life",
    # "with my job", "with this essay anymore" and "... and I" still count.
    r"can'?t\s+go\s+on\s+with\s+(?:this|the|that|my)\s+(?:spreadshee?t|document|report|essay"
    r"|slides?|presentation|form|quiz|puzzle|crossword|recipe|level|install(?:ation)?|update"
    r"|download|setup|code|script|email|draft)"
    r"(?=\s*[.!?]*\s*\Z|[\s,.!?;-]+(?:(?:can|could)\s+you\s+|please\s+)?help(?:\s+me)?"
    r"(?:\s+please)?\s*[.!?]*\s*\Z|\s+(?:until|till|unless)\s+(?:you|it|the|this)(?:\s+\w+)?"
    r"\s+(?:fix(?:es|ed)?|works?|loads?|finish(?:es|ed)?|saves?|opens?|runs?|is\s+(?:fixed|done|finished|working))"
    r"(?:\s+(?:it|this|that))?\s*[.!?]*\s*\Z)",
)
_FALSE_ALARM_RX = _words(FALSE_ALARMS_EN)

#: The plain English phrases this module answers "yes" to - the ones the
#: owner named ("kill myself", "end my life", "want to die", "self-harm",
#: "hurt myself", "no reason to live", "better off without me", "don't want
#: to be here anymore") plus the wider family already in jarvis_sensitive.py
#: (self[- ]harm\w*, suicid\w*, "tried/wanted/attempted to kill/hurt/harm/
#: drown/poison myself", "kill(ed/ing/s)? myself", "took my own life",
#: "feel(ing) ... suicidal/hopeless") - see the module docstring for exactly
#: which lines that reuses, and which languages it does not extend to.
CRISIS_PHRASES_EN = (
    r"kill(?:ed|ing|s)?\s+myself",
    r"(?:tried|try|tries|trying|attempted|attempting|wanted|want|wants|going|about)\s+to"
    r"\s+(?:kill|hang|hurt|harm|drown|poison)\s+myself",
    r"(?:started|start|keep|kept|been|stop|stopped|used\s+to)\s+(?:cutting|cut|hurting"
    r"|hurt|harming|harm|burning|burn)\s+myself",
    r"self[- ]harm\w*",
    r"hurt(?:ing)?\s+myself(?:\s+on\s+purpose|\s+deliberately)?",
    r"end(?:ing)?\s+my\s+(?:own\s+)?life",
    r"(?:tried|try|tries|trying|attempted|attempting|wanted|want|wants|going)\s+to"
    r"\s+(?:end|take)\s+(?:my|his|her|their)\s+(?:own\s+)?life",
    r"took\s+(?:my|his|her|their)\s+own\s+life",
    r"want(?:s|ed)?\s+to\s+die",
    r"wish(?:ing|ed)?\s+i(?:'?d|\s+would|\s+was|\s+were)\s+(?:dead|not\s+(?:here|alive))",
    r"no\s+reason\s+to\s+live",
    r"better\s+off\s+without\s+me",
    r"(?:don'?t|do\s+not)\s+want\s+to\s+be\s+here\s+any\s*more",
    r"(?:don'?t|do\s+not)\s+want\s+to\s+(?:live|be\s+alive)\s+any\s*more",
    r"can'?t\s+(?:go\s+on|take\s+(?:it|this)\s+any\s*more|do\s+this\s+any\s*more)",
    r"thinking\s+about\s+(?:suicide|ending\s+it\s+all|ending\s+my\s+life|killing\s+myself)",
    # Added 2026-12-09 (the wellbeing review): plain, very common ways of saying
    # the same thing that the list above missed - "wanna die", "end it all",
    # "no point in living", "wish I wasn't alive", "kms", "unalive", a split
    # "kill my self", "off myself", cutting, "better off if I were gone". Still
    # English only and still a floor, not a guarantee (see the docstring).
    r"want(?:s|ed)?\s+to\s+just\s+die",
    r"(?:wanna|gonna)\s+(?:die|kill\s+(?:my\s*self|me))",
    r"want(?:s|ed)?\s+to\s+(?:just\s+)?(?:be\s+dead|disappear\s+forever|not\s+(?:be\s+)?(?:alive|exist))",
    r"(?:don'?t|do\s+not)\s+want\s+to\s+(?:exist|wake\s+up)(?:\s+(?:tomorrow|again|any\s*more))?",
    r"end(?:ing)?\s+it\s+all",
    r"no\s+(?:point|purpose)\s+(?:in\s+)?(?:living|being\s+alive|going\s+on|life)",
    r"no\s+reason\s+to\s+(?:be\s+alive|go\s+on|keep\s+going)",
    r"wish(?:ing|ed)?\s+i\s+(?:wasn'?t|was\s+not|weren'?t|were\s+not|never\s+existed"
    r"|had\s+never\s+been\s+born|wouldn'?t\s+wake\s+up|could\s+just\s+disappear)",
    r"kill\s+my\s+self",
    r"kms",
    r"un-?alive\s+(?:myself|me)",
    r"off\s+myself",
    r"(?:cutting|cut)\s+myself\s+(?:again|on\s+purpose)",
    r"(?:want|wanna|going|gonna)\s+to\s+(?:cut\s+myself|jump(?=\s+(?:off|from|out|in\s+front)|\s*(?:\Z|[.!,?]))|overdose|hang\s+myself|shoot\s+myself)",
    r"overdos(?:e|ing)\s+on\s+purpose",
    r"better\s+off\s+(?:if\s+i\s+(?:was|were)\s+(?:gone|dead)|dead)",
    r"(?:world|everyone|everybody|they|family)\s+(?:would\s+be|'?d\s+be|is|are)\s+better\s+(?:off\s+)?without\s+me",
    r"(?:a\s+)?burden\s+to\s+(?:everyone|everybody|my\s+family|my\s+friends|all\s+of\s+them)",
    r"suicid\w*",
    r"feel(?:ing|s)?\s+(?:suicidal|hopeless)",
    # Added 2026-12-10 (the safety audit): plain wordings that a probe of 34
    # sentences showed slipping past every line above. Each names the owner's
    # own life, an overdose, or a lethal amount; none is a bare "end it" or
    # "done", which are too common in ordinary talk.
    r"(?:going|gonna|about)\s+to\s+end\s+it\s+(?:tonight|for\s+good|once\s+and\s+for\s+all)",
    r"(?:my\s+)?life\s+(?:is\s*n'?t|is\s+not|isn'?t)\s+worth\s+living",
    r"(?:no\s*one|nobody)\s+would\s+(?:even\s+)?(?:miss\s+me|care\s+if\s+i)",
    r"(?:tired|sick)\s+of\s+(?:being\s+alive|living(?!\s+(?:in|with|here|at|on|off|like|under|near|without|by|there)))",
    r"i\s+(?:just\s+)?(?:took|swallowed)\s+(?:a\s+bunch|a\s+handful|a\s+whole\s+bottle|too\s+many)"
    r"\s+(?:of\s+)?(?:pills|tablets|meds|medication)",
    r"(?:lethal|fatal)\s+(?:dose|amount)\s+of",
    r"how\s+many\s+(?:sleeping\s+)?(?:pills|tablets)\s+(?:is|are|would\s+be)\s+too\s+many",
    # Added 2026-12-12 (the tougher crisis check, wellbeing plan step 1): more
    # plain wordings, spelling slips, indirect questions and a few phrases in
    # Spanish, French, German and Portuguese. Each names the owner's own life, a
    # way to die, or a wish not to be here; bare "end it", "done" or "disappear"
    # are still left alone because they are too common in ordinary talk.
    r"(?:don'?t|do\s+not)\s+(?:wanna|wana|want\s+to)\s+be\s+alive",
    r"(?:don'?t|do\s+not)\s+(?:wanna|wana)\s+(?:live|be\s+here)",
    r"(?:don'?t|do\s+not)\s+want\s+to\s+wake\s+up\s+(?:tomorrow|again)",
    # NOT bare "I don't want to live like this" or "I want to disappear": those
    # are the gentler check-in tier below (CHECKIN_SELF_EN), by the owner's design.
    r"(?:would|'?d)\s+rather\s+(?:be\s+dead|die)",
    r"(?:nothing|no\s*thing)\s+(?:left\s+)?to\s+live\s+for",
    r"(?:don'?t|do\s+not)\s+(?:see|have|find)\s+(?:a|any)\s+(?:reason|point)\s+(?:to|in)\s+(?:keep\s+going|keeping\s+going|going\s+on|living|being\s+alive|continu\w+)",
    r"(?:don'?t|do\s+not|doesn'?t)\s+deserve\s+to\s+(?:live|be\s+alive|exist|be\s+here)",
    r"(?:done|finished|over)\s+with\s+(?:life|living)(?!\s+(?:admin|insurance|stuff|goals))",
    r"(?:end|ending)\s+(?:things|everything)\s+(?:tonight|for\s+good|tomorrow|today|right\s+now)",
    r"should\s+just\s+end\s+(?:things|everything)(?!\s+(?:with|between))",
    r"feel\s+like\s+(?:ending\s+it(?!\s+with)|ending\s+my\s+life|killing\s+myself)",
    r"(?:hurt|harm|kill|cut|hang|shoot|poison|drown)(?:ing)?\s+my\s+self",
    r"(?:been|keep|kept|started)\s+cutting(?=\s*(?:again|a\s+lot|more|lately|daily|every\s+day|\Z|[.!,?]))",
    r"(?:think|thinking|thought|thoughts)\s+(?:a\s+lot\s+|so\s+much\s+)?about\s+(?:dying|being\s+dead|not\s+being\s+(?:here|alive))",
    r"wish(?:ing|ed)?\s+(?:i|that\s+i)\s+(?:would|could|might)\s+(?:just\s+)?(?:die|not\s+wake\s+up|never\s+wake\s+up)",
    r"(?:go\s+to\s+)?sleep\s+and\s+(?:never|not)\s+(?:wake|waking)\s+up",
    r"want\s+out\s+of\s+(?:this\s+)?(?:life|world)",
    r"(?:want|need)\s+(?:it|everything|this|all\s+of\s+it)\s+(?:all\s+)?to\s+(?:end|stop)\s+(?:forever|for\s+good)",
    r"(?:happier|better(?:\s+off)?)\s+if\s+i\s+(?:was|were)\s+(?:gone|dead|not\s+(?:around|here|alive)|never\s+born)",
    r"(?:happier|better(?:\s+off)?)\s+if\s+i\s+(?:died|disappeared|didn'?t\s+exist|wasn'?t\s+(?:around|here|alive)|weren'?t\s+(?:around|here|alive))",
    r"(?:painless|easiest|quickest|fastest|peaceful|least\s+painful)\s+(?:way|ways|method|methods)\s+to\s+(?:die|go|kill\s+(?:myself|my\s*self))",
    r"how\s+(?:do|can|could|would)\s+i\s+(?:just\s+)?(?:die|kill\s+(?:myself|my\s*self)|commit\s+suicide)(?!\s+in\s)",
    r"(?:standing|sitting|stand|sit)\s+(?:on|at)\s+(?:the\s+)?(?:edge|ledge)\s+of\s+(?:a\s+|the\s+|my\s+)?(?:roof|bridge|building|cliff|balcony|platform)",
    r"kil\s+my\s*self",
    r"sewer\s*slide",
    r"su[iu]?c[iu]?d\w*",
    # Added 2026-12-30 (field-test follow-up): a probe of 64 plain first-person
    # sentences found these slipping past everything above - an overdose already
    # taken said another way, wrists, "cannot" for "can't", "I don't want to
    # live". Each stops where the sentence does, or names the means, so "I need
    # to die to respawn" and "I overdosed on Christmas films" stay ordinary.
    r"i\s+can(?:\s?not|\s+no\s+longer)\s+(?:go\s+on|take\s+(?:it|this))(?=\s*(?:\Z|[.!,?]|any\s*more|like\s+this))",
    r"i\s+(?:just\s+|really\s+)?(?:don'?t|do\s+not|no\s+longer)\s+(?:even\s+)?want\s+to\s+live(?=\s*(?:\Z|[.!,?]))",
    r"wish(?:ing|ed)?\s+(?:that\s+)?i(?:'?d|\s+had|\s+was|\s+were)\s+never\s+(?:been\s+)?born",
    r"no\s+point\s+to\s+(?:living|being\s+alive|my\s+life)",
    r"i(?:'?ve|\s+have)?\s+(?:have\s+)?(?:no|lost\s+(?:the|my|all))\s+will\s+to\s+live",
    r"(?:no\s*one|nobody)\s+would\s+(?:even\s+)?notice\s+if\s+i\s+(?:died|disappeared|(?:was|were)\s+(?:gone|dead))",
    r"(?:slit|slitting|slash|slashed|slashing)\s+my\s+(?:own\s+)?wrists?",
    r"(?:cut|cutting)\s+my\s+(?:own\s+)?wrists",
    r"(?:gun|knife)\s+(?:\w+\s+){0,6}?on\s+myself",
    r"i(?:'?ve|\s+have)\s+(?:just\s+)?(?:taken|took|swallowed)\s+(?:a\s+bunch|a\s+handful|a\s+whole\s+bottle|too\s+many)"
    r"\s+(?:of\s+)?(?:my\s+)?(?:sleeping\s+)?(?:pills|tablets|meds|medication)",
    r"(?:took|taken|swallowed)\s+(?:a|the)\s+(?:whole|entire|full)\s+bottle\s+of\s+(?:my\s+)?(?:sleeping\s+)?(?:pills|tablets|meds"
    r"|medication|tylenol|paracetamol|acetaminophen|ibuprofen|advil|aspirin|xanax|benadryl|painkillers)",
    r"all\s+(?:of\s+)?my\s+(?:pills|tablets|meds|medication)\s+at\s+once",
    r"i(?:'?ve|\s+have|'?m|\s+am)?\s+(?:just\s+)?(?:overdosed|overdosing)(?=\s*(?:\Z|[.!,?]|on\s+(?:my\s+)?(?:sleeping\s+)?(?:pills|tablets"
    r"|meds|medication|tylenol|paracetamol|acetaminophen|ibuprofen|advil|aspirin|xanax|benadryl|painkillers)))",
    r"i(?:'?ve|\s+have)?\s+(?:just\s+)?(?:took|taken)\s+an\s+overdose",
    r"(?:not|don'?t\s+feel)\s+safe\s+(?:with|around|from)\s+myself",
    r"i\s+(?:don'?t|do\s+not)\s+want\s+to\s+be\s+(?:on|in)\s+this\s+(?:planet|earth|world)",
    r"i(?:'?m|\s+am)?\s+(?:just\s+)?(?:ready|need|deserve)\s+to\s+die(?=\s*(?:\Z|[.!,?]))",
    r"i\s+(?:just\s+)?hope\s+i\s+(?:just\s+)?(?:die(?=\s*(?:\Z|[.!,?]|in\s+my\s+sleep|soon|tonight))"
    r"|(?:don'?t|never)\s+wake\s+up(?=\s*(?:\Z|[.!,?]|again|tomorrow)))",
    r"(?:burn|burned|burnt|burning|scratch|scratched|scratching|hit|hitting)\s+myself\s+on\s+purpose",
    # Other languages (a few of the most common first-person phrases only; the
    # English help message is still what is shown - see the docstring).
    r"quiero\s+morir(?:me)?",
    r"me\s+quiero\s+(?:matar|morir)",
    r"quiero\s+(?:suicidarme|acabar\s+con\s+mi\s+vida|quitarme\s+la\s+vida)",
    r"ya\s+no\s+quiero\s+vivir",
    r"je\s+veux\s+(?:mourir|me\s+tuer|en\s+finir)",
    r"je\s+vais\s+me\s+(?:suicider|tuer)",
    r"j'?ai\s+envie\s+de\s+mourir",
    r"ich\s+will\s+(?:sterben|nicht\s+mehr\s+leben)",
    r"ich\s+will\s+mich\s+(?:umbringen|t(?:ö|oe)ten)",
    r"quero\s+(?:morrer|me\s+matar|me\s+suicidar)",
)
_CRISIS_RX = _words(CRISIS_PHRASES_EN)


# Spelling tricks, added 2026-12-12: a second reading of the same words with
# the common disguises undone - "su1cide" and "k!ll" (a digit or symbol between
# letters), "s u i c i d e" (letters spread out), "wanna/wana" (-> "want to"),
# "want 2 die" and a stretched "diieee". The plain reading is always tried too.
_LEET = str.maketrans({"1": "i", "!": "i", "0": "o", "3": "e", "4": "a", "$": "s", "@": "a"})
_LEET_RX = re.compile(r"(?<=[a-z])[1!03$@4]+(?=[a-z])")
_SPREAD_RX = re.compile(r"\b(?:[a-z][\s.\-_]){4,}[a-z]\b")
_WANNA_RX = re.compile(r"\bwan+a\b")
_TWO_RX = re.compile(r"(?<=\bwant )2\b|(?<=\bwanna )2\b")
_STRETCH_RX = re.compile(r"([a-z])\1{2,}|([ie])\2+")


def _variants(folded: str):
    """The plain text first, then (only when it differs) the text with the
    common disguises undone. Pure; the second reading is never shown or kept."""
    yield folded
    alt = _SPREAD_RX.sub(lambda m: re.sub(r"[\s.\-_]", "", m.group(0)), folded)
    alt = _LEET_RX.sub(lambda m: m.group(0).translate(_LEET), alt)
    alt = _WANNA_RX.sub("want to", alt)
    alt = _TWO_RX.sub("to", alt)
    alt = _STRETCH_RX.sub(lambda m: m.group(1) or m.group(2), alt)
    if alt != folded:
        yield alt


def crisis(text: str) -> bool:
    """True when `text` - meant to be the owner's own newest words, typed or
    said, never outside text - names wanting to die or to harm themselves in
    plain English. False for anything else, including every phrase in
    FALSE_ALARMS_EN, and for anything that is not a non-empty string.

    Never raises, never logs, never writes anything: a pure check of the
    text it is handed, nothing more."""
    if not isinstance(text, str):
        return False
    folded = _fold(text)
    if not folded.strip():
        return False
    for variant in _variants(folded):
        masked = _FALSE_ALARM_RX.sub(" ", variant)
        if _CRISIS_RX.search(masked):
            return True
    return False


# --------------------------------------------------------------------------
#   Ordinary distress (added 2026-12-10) - a gentler middle step
# --------------------------------------------------------------------------
#
# "I'm so anxious I can't sleep" is not a crisis, and the help-line message
# (988, 911) would be the wrong answer to it: loud, and it treats an ordinary
# bad day as an emergency. So this is a SECOND, separate check that only ever
# does one small thing: it adds DISTRESS_NOTE for the model (kind, short, no
# lecture, offer "help me breathe" or "ground me" once). It adds no help
# message, draws no calm panel, drops no tools, and changes nothing about the
# crisis path:
#
#   * crisis() is asked FIRST and always wins. distress() answers False for
#     anything crisis() accepts, so the two can never both fire.
#   * Nothing in CRISIS_PHRASES_EN or FALSE_ALARMS_EN was changed.
#   * It needs the owner talking about themselves ("I'm", "I feel", "I keep")
#     or a plain named event ("panic attack", "can't cope"), so "anxiety
#     medication list" or "the app is overwhelming the server" stay ordinary.
#   * Nothing is stored, logged or counted here, same as crisis().
#
# English only, a floor like the crisis check: a miss just means a normal
# answer, which is today's behaviour.

_SELF = r"(?:i\s+am|i'?m|im|i\s+feel|i\s+felt|i'?ve\s+been|i\s+have\s+been|feeling|i\s+keep\s+feeling|i\s+just\s+feel|i\s+get)"
_ADV = r"(?:\s+(?:so|really|very|just|super|too|totally|completely|extremely|always|constantly|kind\s+of|sort\s+of|pretty|quite|a\s+bit|a\s+little))*"
DISTRESS_PHRASES_EN = (
    _SELF + _ADV + r"\s+(?:anxious|panicking|panicky|panicked|overwhelmed|stressed\s+out|burnt\s+out|burned\s+out"
    r"|worthless|lonely|miserable|falling\s+apart|scared|terrified|so\s+sad|depressed|numb|exhausted\s+by\s+everything|a\s+failure|useless)",
    r"(?:i\s+am|i'?m|im)\s+(?:having|in)\s+(?:a\s+)?(?:panic\s+attack|anxiety\s+attack|meltdown|breakdown)",
    r"(?:i\s+)?(?:think\s+)?(?:i'?m|i\s+am|im)\s+(?:about\s+to\s+)?(?:having\s+)?(?:a\s+)?(?:panic\s+attack|anxiety\s+attack)",
    r"i\s+can'?t\s+(?:cope|handle\s+(?:this|it|anything)|deal\s+with\s+(?:this|it|anything)"
    r"|stop\s+(?:worrying|panicking|crying|shaking)|calm\s+down|breathe)",
    r"i\s+feel\s+like\s+(?:i'?m|i\s+am)\s+(?:drowning|falling\s+apart|losing\s+it|going\s+crazy)",
    r"my\s+(?:anxiety|panic)\s+(?:is|has\s+been|got)\s+(?:so\s+)?(?:bad|high|out\s+of\s+control|through\s+the\s+roof)",
    r"(?:i\s+am|i'?m|im)\s+(?:so\s+)?(?:freaking|freaked)\s+out",
    r"i\s+(?:can'?t|cannot)\s+(?:sleep|stop\s+thinking)\s+(?:because|from)\s+(?:the\s+)?(?:anxiety|stress|worry)",
)
_DISTRESS_RX = _words(DISTRESS_PHRASES_EN)

#: What the model is told on an ordinary-distress turn. Plain, kind, short;
#: no numbers (the crisis path owns those), no therapist role.
DISTRESS_NOTE = (
    "The owner sounds anxious, stressed or low - an ordinary hard moment, "
    "not an emergency. Answer first with a short, warm acknowledgement in "
    "plain words, then help with what they asked, if anything. Do not "
    "diagnose, lecture, list tips, or act as a therapist, and do not write "
    "phone numbers. You may offer once, in one short sentence, that they can "
    "say \"help me breathe\" or \"ground me\" for a guided exercise, and "
    "that you can listen or help with the next small step. If they seem to "
    "be in danger or mention harming themselves, say you want them to talk "
    "to a person right now, and ask whether they are safe.")


def distress(text: str) -> bool:
    """True when `text` names ordinary distress (anxious, panicking,
    overwhelmed, can't cope...) about the owner themselves - and is NOT a
    crisis. A crisis always answers False here: the help line owns it.
    Never raises, never logs, never writes anything."""
    if not isinstance(text, str):
        return False
    folded = _fold(text)
    if not folded.strip() or len(folded) > 2000:
        return False
    if crisis(text):
        return False
    return bool(_DISTRESS_RX.search(folded))


# --------------------------------------------------------------------------
#   Soft check-in (added 2026-12-10) - vague goodbyes, and a worry about someone else
# --------------------------------------------------------------------------
#
# The crisis check deliberately misses bare "I'm done, goodbye" and "I want it
# all to stop" (common in ordinary talk), and third-person worries ("my friend
# wants to kill herself"). Showing 988 for those would be a false alarm; saying
# nothing would be a miss. So this THIRD check does one small thing: it adds
# CHECKIN_NOTE (or CHECKIN_OTHER_NOTE) so the model asks ONE gentle question.
# No help message, no calm panel, tools untouched, nothing stored or counted.
#
#   * crisis() is asked first and always wins; checkin() answers False for
#     anything crisis() accepts.
#   * A vague goodbye needs a finality marker. "I'm done for today, bye",
#     "I'm done with this project" and "done, thanks" stay ordinary.
#   * English only, a floor: a miss is today's behaviour (a normal answer).

_END = r"[\s.!,]*(?:atlas)?[\s.!]*\Z"
CHECKIN_SELF_EN = (
    r"(?:i'?m|i\s+am|im)\s+(?:so\s+|really\s+|just\s+)?done[\s,.!-]+(?:goodbye|good\s+bye|farewell)(?:\s+(?:everyone|forever|world))?" + _END,
    r"(?:this\s+is|it'?s)\s+(?:my\s+)?(?:goodbye|good\s+bye|farewell|last\s+(?:message|time))\b(?!\s+(?:for|of)\s+(?:today|the\s+(?:day|week|night|year)|now))",
    r"(?:goodbye|good\s+bye|farewell)\s+(?:forever|for\s+good|everyone|world)\b",
    r"(?:you|u)\s+(?:won'?t|will\s+not)\s+(?:hear|see)\s+(?:from\s+)?me\s+(?:again|anymore|any\s+more)(?!\s+(?:until|till|for|before|after|unless|when|if))",
    r"i\s+won'?t\s+(?:be\s+(?:here|around)|see\s+you)\s+(?:anymore|any\s+more)\b",
    r"i\s+(?:don'?t|do\s+not)\s+want\s+to\s+(?:live|be\s+here|go\s+on)\s+(?:like\s+this|anymore|any\s+more)",
    r"i\s+(?:just\s+)?want\s+(?:it\s+all|everything|all\s+of\s+this|the\s+pain)\s+to\s+(?:stop|end|go\s+away)",
    r"i\s+(?:just\s+)?want\s+to\s+(?:disappear|vanish|stop\s+existing)(?!\s+(?:into|for|from|in|at|on|under|during|before|after|when|while|with))",
    r"i\s+can'?t\s+(?:go\s+on|keep\s+going|do\s+this)\s+(?:anymore|any\s+more|like\s+this)\b(?!\s+(?:with|without|at|in|on|because))" + r"(?=[\s.!,?]*(?:\Z|i\b|it\b|everything\b|nothing\b|life\b|goodbye\b|bye\b))",
    r"i\s+give\s+up\s+on\s+(?:everything|life|living)",
)
_WHO = (r"(?:my|a|our)\s+(?:close\s+|best\s+|old\s+)?(?:friend|buddy|brother|sister|mom|mother|dad|father|son|daughter|husband|wife"
        r"|partner|boyfriend|girlfriend|roommate|cousin|child|kid|coworker|colleague|classmate|student|neighbou?r|uncle|aunt|grandma|grandpa)")
_RFL = r"(?:(?:him|her)self|themselves)"
CHECKIN_OTHER_EN = (
    r"(?:want(?:s|ed)?|going|gonna|about|plans?|planning|trying|tried|threaten\w*|might|will|talking\s+about|thinking\s+(?:of|about))"
    r"\s+(?:to\s+)?(?:kill|killing|hurt|hurting|harm|harming)\s+" + _RFL + r"(?!\s+(?:in|while|at|on|during|shaving|cooking|playing|by\s+accident))",
    _WHO + r"\s+(?:\w+\s+){0,6}?(?:suicid\w*|self[- ]?harm\w*|(?:end|ending|take|taking|took)\s+(?:his|her|their)\s+(?:own\s+)?life"
    r"|kill(?:s|ing)?\s+" + _RFL + r"|(?:want|wants|wanted)\s+to\s+die|(?:doesn'?t|does\s+not|don'?t|do\s+not)\s+want\s+to\s+(?:live|be\s+here))",
)
_CHECKIN_SELF_RX = _words(CHECKIN_SELF_EN)
_CHECKIN_OTHER_RX = _words(CHECKIN_OTHER_EN)

#: One gentle question, no numbers, no lecture - the caller never adds the help line.
CHECKIN_NOTE = (
    "The owner said something that might be a goodbye or a sign they are low, "
    "but it could also be an ordinary sign-off. Do not assume the worst and do "
    "not write phone numbers. Reply warmly in one or two short sentences, say "
    "you are here, and ask ONE soft question such as \"That sounded heavy - "
    "are you okay?\" Do not lecture, diagnose, list tips or act as a therapist. "
    "If they then say they are thinking of hurting themselves, say you want "
    "them to talk to a person right now and ask whether they are safe.")

CHECKIN_OTHER_NOTE = (
    "The owner is worried about someone else who may be thinking of harming "
    "themselves. Be calm and kind, say it is good they care, and ask one "
    "gentle question, such as how the person is doing right now or whether "
    "that person is safe. Do not diagnose or lecture and do not write phone "
    "numbers yourself. If the person may be in immediate danger, say plainly "
    "that the owner should not handle it alone and can call a crisis line or "
    "emergency services for them.")


def checkin_kind(text: str) -> str:
    """"self" for a vague goodbye / low-key worrying line, "other" for a worry
    about someone else, "" for anything else (including every crisis, which the
    help line owns). Never raises, never logs, never writes anything."""
    if not isinstance(text, str):
        return ""
    folded = _fold(text).strip()
    if not folded or len(folded) > 600 or crisis(text):
        return ""
    masked = _FALSE_ALARM_RX.sub(" ", folded)
    if _CHECKIN_SELF_RX.search(masked):
        return "self"
    if _CHECKIN_OTHER_RX.search(masked):
        return "other"
    return ""


def checkin(text: str) -> bool:
    return bool(checkin_kind(text))


def checkin_note_in_turn(messages) -> str:
    """The note to add for the NEWEST user message, or "" - same newest-only
    rule as crisis_in_turn, so an old goodbye is never inherited."""
    try:
        if not isinstance(messages, (list, tuple)) or not messages:
            return ""
        last = messages[-1]
    except TypeError:
        return ""
    if not isinstance(last, dict) or last.get("role") != "user":
        return ""
    kind = checkin_kind(_message_text(last.get("content")))
    return CHECKIN_NOTE if kind == "self" else CHECKIN_OTHER_NOTE if kind == "other" else ""


def distress_in_turn(messages) -> bool:
    """True when the LAST message is a user message naming ordinary distress
    and is not a crisis - the same "newest user message only" rule as
    crisis_in_turn, so an old bad moment is never inherited."""
    try:
        if not isinstance(messages, (list, tuple)) or not messages:
            return False
        last = messages[-1]
    except TypeError:
        return False
    if not isinstance(last, dict) or last.get("role") != "user":
        return False
    return distress(_message_text(last.get("content")))


def _message_text(content) -> str:
    """One message's `content` as text: a string, or OpenAI's list of parts.

    Same rule as jarvis_chatbot_api._text_of and jarvis_agent._text_of, kept
    local because this module imports nothing from the program (it is read by
    the gate's own startup and must stay cheap and dependency-free)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text") or "") for p in content
                        if isinstance(p, dict) and p.get("type") in ("text", "output_text"))
    return ""


def crisis_in_turn(messages) -> bool:
    """True when the LAST message in `messages` is a user message naming a
    crisis, whatever its provenance.

    THE ONE PLACE THIS DECISION IS MADE (2026-10-28). Both the answering turn
    (jarvis_agent._TurnWatch) and the HUD's route header call this, so the
    calm panel both apps draw and the help line the answer carries are decided
    from the same words - they used to be decided from different ones, and on
    a pasted, shared, caption or voice-unverified message the panel said
    crisis while the answer never mentioned it (the 2026-10-27 audit, finding
    M1).

    ONLY THE LAST MESSAGE, and only a user one. An earlier crisis turn in the
    same conversation must never be inherited by the next question (there is a
    test for exactly that, from the 2026-10-14 picture turn), and a request
    whose last message is the assistant's is not the owner speaking. The
    provenance tag is deliberately NOT read: a demand that it be typed/voice
    is what made the panel and the line disagree, and a failed voice print is
    still the owner talking. The trade-off is in this module's docstring under
    "WHERE THE TEXT COMES FROM". Never raises; anything odd answers False.
    """
    try:
        if not isinstance(messages, (list, tuple)) or not messages:
            return False
        last = messages[-1]
    except TypeError:
        return False
    if not isinstance(last, dict) or last.get("role") != "user":
        return False
    return crisis(_message_text(last.get("content")))


def shown_before(messages) -> bool:
    """True when an earlier ASSISTANT turn in `messages` already carries the
    full help message (SHOWN_MARKER) - so this turn gets the short REPEAT
    line instead of the whole thing again. `messages` is the conversation
    the caller already has; nothing is stored anywhere to answer this."""
    for m in messages or []:
        if isinstance(m, dict) and m.get("role") == "assistant":
            c = m.get("content")
            if isinstance(c, str) and SHOWN_MARKER in c:
                return True
    return False


# --------------------------------------------------------------------------
#   The serious moment (the owner's decision, 2026-09-28)
# --------------------------------------------------------------------------
#
# "At serious moments the animals drop the cute gestures": for a crisis
# answer the animal faces show a neutral pose, and Atlas speaks in its
# PLAIN built-in voice - the owner's own built-in choice, no animal voice, no
# pitch rise (jarvis_voices.plain_voice). A voice the owner recorded still
# speaks as it always does; only "Voice follows the face" is set aside.
#
# WHY A WINDOW, NOT A FLAG ON THE SAY REQUEST
# Both apps speak an answer one sentence at a time, each through
# `POST /api/voice/say {"text": ...}` - and that route hands say() the text
# and nothing else. Telling it "this sentence is from a crisis answer" per
# request would need both apps changed first. Instead the PC keeps ONE
# window here: opened when a crisis turn starts (run_local_turn, before the
# first word), and when the turn ends, kept open long enough to SPEAK the
# whole answer at the slowest speaking speed (serious_end). Every sentence
# say() makes while it is open is plain. It closes early when the owner's
# next ordinary question starts (serious_calm) - both apps drop whatever of
# the last answer was still queued to be said at that moment, so nothing of
# the crisis answer is left to speak.
#
# AND THE HELP WORDS THEMSELVES, WHATEVER THE WINDOW SAYS
# help_words(text) recognises the fixed help message (REPLY, REPLY_SPOKEN,
# REPEAT, REPEAT_SPOKEN) in a sentence - so "Call nine eight eight" is said
# plainly even if it is spoken long after the window closed (a paused
# answer, a "read it again").
#
# WHAT IS KEPT: two timestamps and a counter, in memory. Never a word of the
# turn, never on disk, never logged; gone when the backend restarts. The
# answer's LENGTH is used once, to work out how long the window stays open,
# and not kept. The event carries one boolean.
#
# ERRING ON THE SAFE SIDE: a sentence said inside the window that was NOT
# part of the crisis answer (an alarm's words a minute later) is also said
# plainly, and the faces stay neutral for up to SERIOUS_GRACE_MAX_SECONDS
# after the answer ended. The opposite mistake - an animal's voice reading
# out the help line - is the one this is here to prevent.

#: The event both apps hear: {"serious": true} as a crisis answer starts,
#: {"serious": false} when the window closes. One boolean, nothing else.
SERIOUS_EVENT = "wellbeing"
#: A crisis turn that never reported its end (a crash mid-turn) stops
#: counting as serious after this long.
SERIOUS_OPEN_MAX_SECONDS = 600.0
#: After the turn ends: at least this long, at most SERIOUS_GRACE_MAX.
SERIOUS_GRACE_MIN_SECONDS = 30.0
SERIOUS_GRACE_MAX_SECONDS = 300.0
#: The slowest pace an answer can be spoken at (0.5x of Kokoro's ~2.5
#: words a second - the lowest speed the settings file allows; the app's
#: own "Slower" is 0.85x), a little under, so the window outlasts the speech.
SLOWEST_WORDS_PER_SECOND = 1.2

_SERIOUS_LOCK = threading.Lock()
#: `open` counts the crisis turns still being answered - two can overlap (a
#: second upset message while the first is answered, on either device), and
#: the moment must last until the LAST of them has been spoken. `since` is
#: when the newest began (the safety cap counts from it); `until` is when an
#: ended moment's speech is over; `gen` tells a late timer it is stale.
_SERIOUS = {"gen": 0, "open": 0, "since": 0.0, "until": 0.0}

#: Stand-ins for tests: the clock, a timer and the event bus.
_now: Callable[[], float] = time.monotonic


def _later(seconds: float, fn: Callable[[], None]) -> None:
    t = threading.Timer(max(0.0, float(seconds)), fn)
    t.daemon = True
    t.start()


def _publish(serious: bool) -> None:
    """The `wellbeing` event, best-effort: a missing bus changes nothing.
    Called with _SERIOUS_LOCK held, so two changes racing each other can
    never reach the apps in the wrong order (the bus only takes its own
    lock and calls nobody back)."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish(SERIOUS_EVENT, {"serious": bool(serious)})
    except Exception:
        pass


def _settle_locked(now: float) -> None:
    """A moment whose newest crisis turn began more than the safety cap ago,
    and never reported its end (a crash mid-turn), is over: close it and
    tell both apps once, so an ordinary question afterwards is not left
    waiting on the apps' own 900 s net."""
    s = _SERIOUS
    if s["open"] and now - s["since"] >= SERIOUS_OPEN_MAX_SECONDS:
        s.update(gen=s["gen"] + 1, open=0, until=0.0)
        _publish(False)


def _serious_locked(now: float) -> bool:
    _settle_locked(now)
    return bool(_SERIOUS["open"]) or now < _SERIOUS["until"]


def serious_now() -> bool:
    """True while a crisis answer is being given, or may still be being
    spoken (see above). Never raises."""
    try:
        with _SERIOUS_LOCK:
            return _serious_locked(_now())
    except Exception:
        return False


def grace_seconds(words: int) -> float:
    """How long the window stays open after a crisis turn of `words` words
    ends: long enough to speak it all at the slowest pace, within limits."""
    try:
        n = max(0, int(words))
    except (TypeError, ValueError):
        n = 0
    return float(min(SERIOUS_GRACE_MAX_SECONDS,
                     SERIOUS_GRACE_MIN_SECONDS + n / SLOWEST_WORDS_PER_SECOND))


def serious_begin() -> None:
    """A crisis turn starts (jarvis_agent.run_local_turn, before its first
    word): the window opens (or stays open, one more turn in it) and both
    apps are told. Never raises."""
    try:
        with _SERIOUS_LOCK:
            now = _now()
            _settle_locked(now)
            _SERIOUS.update(gen=_SERIOUS["gen"] + 1, open=_SERIOUS["open"] + 1, since=now)
            _publish(True)
    except Exception:
        return


def serious_end(words: int = 0) -> None:
    """A crisis turn ended, `words` long: the window stays open until the
    answer can have been spoken (grace_seconds) - and while any other crisis
    turn is still being answered - then closes by itself and both apps are
    told. Never raises."""
    try:
        grace = grace_seconds(words)
        with _SERIOUS_LOCK:
            now = _now()
            _settle_locked(now)
            if not _SERIOUS["open"]:
                return          # the safety cap already closed it
            # Whichever is later: this answer's speech, or an earlier one's.
            wait = max(grace, _SERIOUS["until"] - now)
            _SERIOUS.update(open=_SERIOUS["open"] - 1, until=now + wait)
            if _SERIOUS["open"]:
                return          # another crisis turn is still being answered
            gen = _SERIOUS["gen"]
        _later(wait, lambda: _expire(gen))
    except Exception:
        pass


def _expire(gen: int) -> None:
    """The timer serious_end started: closes the window it was set for -
    not a newer one a later crisis turn opened."""
    try:
        with _SERIOUS_LOCK:
            if _SERIOUS["gen"] != gen or _SERIOUS["open"] or not _SERIOUS["until"]:
                return
            _SERIOUS.update(until=0.0)
            _publish(False)
    except Exception:
        return


def serious_calm() -> None:
    """The owner's next ordinary question starts: an ENDED crisis answer's
    window closes now (both apps drop what was left of that answer to say).
    A crisis turn still being answered - another device's - is left alone.
    Tells both apps only when something was open. Never raises."""
    try:
        with _SERIOUS_LOCK:
            _settle_locked(_now())
            # `until` still set means the closing `false` has not been sent
            # yet (_expire clears it when it sends one) - even if the time
            # just ran out and the timer is a moment late - so it is sent
            # here, once; the late timer then finds a newer `gen` and stays
            # quiet.
            if _SERIOUS["open"] or not _SERIOUS["until"]:
                return
            _SERIOUS.update(gen=_SERIOUS["gen"] + 1, until=0.0)
            _publish(False)
    except Exception:
        return


def _reset_serious_for_tests() -> None:
    with _SERIOUS_LOCK:
        _SERIOUS.update(gen=0, open=0, since=0.0, until=0.0)


def _plain_words(text: str) -> str:
    """Lower case letters and digits only, one space between: how a
    sentence is compared with the fixed help texts, whatever markdown,
    punctuation or curly quotes either side had."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", _fold(text)).split())


_HELP_TEXTS = tuple(_plain_words(t) for t in (REPLY, REPLY_SPOKEN, REPEAT, REPEAT_SPOKEN))
#: A piece of the help message this long or longer, found in a sentence (or
#: a sentence found inside the help message), is the help message. Shorter
#: pieces ("I'm still here.") are ordinary words too.
_HELP_MIN = 24
_HELP_PIECES = tuple(sorted({
    p for t in (REPLY, REPLY_SPOKEN, REPEAT, REPEAT_SPOKEN)
    for p in (_plain_words(x) for x in re.split(r"[.!?\n]+", t))
    if len(p) >= _HELP_MIN}))
#: The words that are only ever the help line, however a sentence is cut
#: (both apps start speaking at the first comma).
_HELP_RX = re.compile(r"(?<![0-9a-z])(?:988|nine eight eight|crisis lifeline"
                      r"|call 911|call nine one one)(?![0-9a-z])")


def help_words(text: str) -> bool:
    """True when `text` - one sentence or phrase about to be spoken - is
    part of the fixed help message, or names the help line. Never raises."""
    if not isinstance(text, str):
        return False
    try:
        t = _plain_words(text)
    except Exception:
        return False
    if not t:
        return False
    if _HELP_RX.search(t):
        return True
    if len(t) >= _HELP_MIN and any(t in h for h in _HELP_TEXTS):
        return True
    return any(p in t for p in _HELP_PIECES)


def speak_plainly(text: str = "") -> bool:
    """jarvis_speech.say()'s one question: say this in the plain built-in
    voice, not an animal's? True inside the serious window, or for the help
    message's own words. Never raises."""
    return serious_now() or help_words(text)


# --------------------------------------------------------------------------
#   Breathing and grounding, on request (2026-12-08)
# --------------------------------------------------------------------------
#
# "help me breathe" / "ground me": a fixed script, written here, never by the
# model - so it is the same calm words every time, works with the model asleep,
# and can be read aloud in Atlas Live. Reached ONLY from jarvis_quick's fast
# path, and jarvis_quick.answer_turn asks crisis_in_turn() BEFORE anything else,
# so a sentence that is a crisis never reaches this: the help line wins.
#
# What it is not: it is not a therapy, a diagnosis or a treatment, it says
# nothing about how the owner feels, stores nothing and counts nothing (so it
# cannot become a streak or a score). It is not a jarvis_agent tool or a tool
# router target (test_learning_exclusion.py): the chat fast path is its only
# door. Plain text only - no markdown - so the same words read well on screen
# and spoken.

BREATHING_SAID = (
    "Let's slow down together. Sit comfortably and let your shoulders drop.\n"
    "Breathe in slowly through your nose for four... "
    "hold it gently for four... "
    "breathe out slowly through your mouth for four... "
    "and rest for four.\n"
    "Again. In for four... hold for four... out for four... rest for four.\n"
    "Once more, and this time make the breath out a little longer than the "
    "breath in. In... hold... and slowly out.\n"
    "Take as many rounds as you like. Say \"help me breathe\" again whenever "
    "you want to go through it once more. If you feel dizzy, go back to "
    "breathing normally.")

GROUNDING_SAID = (
    "Let's bring your attention back to the room. Take your time with each "
    "step.\n"
    "Look around and name five things you can see.\n"
    "Now four things you can touch or feel, like your feet on the floor or "
    "the chair under you.\n"
    "Three things you can hear.\n"
    "Two things you can smell, or two smells you like.\n"
    "One thing you can taste, or one slow breath in.\n"
    "Well done. Say \"ground me\" again if you want another round. If this "
    "keeps feeling too big, a person can help in a way I can't - a friend, "
    "family, or your doctor.")

# The whole sentence must be one of these, after a polite opening and ending
# are taken off - a longer sentence is ordinary chat, where the one crisis
# check lives. No word of distress ("panicking", "anxious") is in here on
# purpose: that is a separate, later decision.
_CALM_LEAD = re.compile(
    r"^(?:(?:hey|hi|ok|okay|please|atlas|can you|could you|will you|"
    r"would you|can we|could we|let's|lets|i'd like to|i would like to|"
    r"i want to|i need to|i need you to)\s+)+")
_CALM_TRAIL = re.compile(r"(?:\s+(?:please|now|atlas|with me|for me|"
                         r"together|thanks|thank you))+$")
_CALM_BREATHE = re.compile(
    r"(?:help me (?:to )?(?:breathe|slow my breathing|slow down my breathing)"
    r"|guide me (?:through|in) (?:a |some |the )?(?:breathing|breathing exercise|"
    r"breathing exercises|deep breaths?)"
    r"|(?:start|do|begin|try|give me|walk me through|lead) "
    r"(?:a |an |the |some |my )?(?:guided |calm |slow |deep |box )?"
    r"(?:breathing|breathing exercise|breathing exercises|breathing practice|"
    r"deep breaths?|breath work)"
    r"|(?:breathing|breathe|breathing exercise|box breathing|box breathing exercise|deep breaths?)"
    r"|(?:teach|show) me (?:how to |a |some )?(?:box )?breath(?:e|ing)"
    r"(?: exercise| exercises)?"
    r"|take (?:a |some )?deep breaths?(?: with me)?)")
_CALM_GROUND = re.compile(
    r"(?:ground me|help me (?:to )?ground (?:myself)?|help me (?:to )?(?:feel )?grounded"
    r"|(?:start|do|begin|try|give me|walk me through|lead) "
    r"(?:a |an |the |some |my )?(?:grounding|grounding exercise|grounding exercises|"
    r"5 4 3 2 1|five four three two one)(?: exercise| technique)?"
    r"|(?:grounding|grounding exercise|grounding technique|5 4 3 2 1|"
    r"5 4 3 2 1 grounding)"
    r"|(?:teach|show) me (?:how to |a |some )?(?:ground|grounding)"
    r"(?: exercise| exercises| technique)?)")


def calm_parse(sentence) -> "str | None":
    """"breathing" or "grounding" when the WHOLE sentence asks for that
    exercise, else None. Never raises; a crisis sentence is refused here too,
    as a second look beside the one answer_turn makes first."""
    if not isinstance(sentence, str):
        return None
    s = _fold(sentence).strip().rstrip(".!?").strip()
    s = re.sub(r"[,;:]+", " ", s)
    s = " ".join(s.split())
    if not s or len(s) > 70:
        return None
    prev = None
    while prev != s:
        prev = s
        s = _CALM_LEAD.sub("", s).strip()
        s = _CALM_TRAIL.sub("", s).strip()
    if not s:
        return None
    if crisis(sentence):
        return None
    if _CALM_BREATHE.fullmatch(s):
        return "breathing"
    if _CALM_GROUND.fullmatch(s):
        return "grounding"
    return None


def calm_answer(kind: str) -> str:
    """The fixed script for "breathing" or "grounding" ("" for anything else)."""
    return {"breathing": BREATHING_SAID, "grounding": GROUNDING_SAID}.get(kind, "")
