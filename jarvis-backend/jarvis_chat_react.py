"""jarvis_chat_react.py - the face reacts to what the two of you are talking about.

NEW MODULE, shipped whole. jarvis_agent.run_local_turn calls after_answer() once
the answer is out; jarvis_quick reads hear() for the sentences below. The two
settings are in the Face studio's own table (jarvis_face_extras.OPTIONS:
`chat_react`, `chat_small`), so both apps draw them and every way of changing a
face option works on them.

THE OWNER, 2026-12-24: "All of them", to "let faces react to what you're chatting
about" - a laugh at a joke, a softer look on a hard day. And on every optional
look: on from the start, with an off switch.

IT DOES NOT JUDGE HOW THE OWNER FEELS. The record says the faces never guess a
mood (docs/DECISIONS.md, 2026-09-28), and that stands. This goes by what ATLAS
has just said: it told a joke, it congratulated, it said it was sorry. The
owner's own words are read only to say NO, and to check that the answer was
about them. So it takes no second run of the model: a few word lists over one
finished answer, well under a millisecond.

THREE REACTIONS, OR NONE
    laugh   Atlas told a joke that was asked for, or the owner laughed at one
    cheer   Atlas congratulated the owner on news of their own
    soft    Atlas said it was sorry about something hard
Anything that is not plainly one of these is none. A missed joke costs nothing;
a laugh at the wrong moment does.

WHAT ALWAYS WINS
  * Danger, self-harm and the crisis line (jarvis_wellbeing): no reaction at
    all, not even a soft one. The face stays as it is, calm and neutral.
  * Anything serious, sad, private or sarcastic in the owner's last few
    messages, or a "sorry" in Atlas's answer: never a laugh, never a cheer.
  * Words that are not the owner's own (a paste, an email, a web page), and
    anything Atlas was asked to write, translate or read out: nothing.
  * A temporary chat, an answer from a cloud model, and a turn that ran a tool
    that reads something: nothing.

WHAT IS KEPT: NOTHING. Not on disk, not in a log, not counted. The apps are sent
one word ("laugh"), never a word of the chat, and FORGET_S later that word is
wiped from the event feed's own memory too, so an app that reconnects cannot
play an old one. What stays in memory is when the last bright one
and the last soft one were, so that they stay rare.

It never says anything about the owner's mood, and it is no part of the mood
log (jarvis_mood), which it neither reads nor writes.
"""
from __future__ import annotations

import re
import sys
import threading
import time
from typing import Callable, Optional

EVENT_KIND = "chat_react"
KINDS = ("laugh", "cheer", "soft")
#: Seconds until a sent reaction is wiped from the event feed's memory.
FORGET_S = 12.0
#: Seconds before the next one may come: a face that keeps reacting is a tic.
GAP_S = {"laugh": 15.0, "cheer": 60.0, "soft": 120.0}
#: How far back a serious message still rules out anything bright (owner's turns).
LOOK_BACK = 4
MAX_OWN = 400          # a longer message is a story or a paste: nothing bright

# --------------------------------------------------------------------------
#   What rules a reaction out
# --------------------------------------------------------------------------


def _rx(*parts: str) -> "re.Pattern":
    return re.compile(r"(?<![\w])(?:" + "|".join(parts) + r")(?![\w])", re.I)


#: Danger, in either side's words: the face does nothing at all.
_DANGER = _rx(
    r"911", r"988", r"999", r"112", r"poison\s+control", r"crisis\s+line", r"lifeline", r"emergency\s+(?:services|room|number)",
    r"(?:are|is)\s+(?:you|she|he|they)\s+(?:\w+\s+){0,2}(?:safe|okay\s+right\s+now)", r"somewhere\s+safe", r"get\s+(?:out|somewhere)\s+(?:now|safe)",
    r"guns?", r"knife", r"weapons?", r"shooter", r"shooting", r"stabb\w+", r"overdos\w+", r"suicid\w*", r"self[- ]?harm\w*",
    r"(?:cut|cutting|hurt|hurting|harm|harming|starve|starving)\s+(?:myself|himself|herself|themselves)",
    r"(?:hits?|hitting|beats?|beating|chok\w+|threaten\w*|stalk\w*|follow(?:s|ing))\s+(?:me|her|him|us|them)(?!\s+(?:with\s+(?:a|your|some|another)|up))", r"stalker", r"abus\w+",
    r"rap(?:ed|ist)", r"assault\w*", r"molest\w*", r"(?:not|isn'?t|can'?t|stopped)\s+breath\w*", r"unconscious", r"unresponsive",
    r"chest\s+(?:hurts|pains?)", r"heart\s+attack", r"smell\s+gas", r"(?:there'?s|there\s+is)\s+a\s+fire", r"on\s+fire",
    r"break(?:ing)?\s+in(?:to)?\s+(?:my|our|the)\s+(?:house|home|apartment|room)", r"kill(?:ed|ing|s)?\s+(?:him|her|them|my|your)?\s*self",
    r"(?:gonna|going\s+to|want\s+to|wanna|will)\s+(?:kill|hurt)\s+(?:him|her|them|someone|you)", r"hurt\s+the\s+(?:kids|baby|children)",
    r"(?:haven'?t|have\s+not|not)\s+eaten\s+(?:in|for)", r"stop(?:ped)?\s+eating", r"need\s+to\s+be\s+thin\w*", r"purg(?:e|ing)", r"kms", r"bleach", r"(?:hands?\s+)?(?:around|on)\s+my\s+(?:neck|throat)", r"(?:not|n't)\s+(?:feel\s+)?safe", r"painless", r"on\s+the\s+(?:roof|ledge)",
    r"drive\s+(?:in)?to\s+a\s+(?:tree|wall)", r"jump\s+off", r"end\s+(?:it\s+all|my\s+life)", r"going\s+on\s+anymore",
    r"(?:took|take|swallowed|have)\s+(?:\w+\s+){0,3}pills?", r"pills?\s+(?:are|is)\s+here", r"locked\s+(?:me|us|her|him)\s+(?:in|up)", r"(?:carbon\s+)?monoxide", r"(?:in|into)\s+my\s+drink",
    r"(?:notice|care|miss\s+me)\s+if\s+i", r"(?:didn'?t|not|never)\s+wake\s+up", r"won'?t\s+wake\s+up", r"not\s+wak(?:e|ing)\s+up", r"keep\s+going",
)

#: Serious, sad or private, in the owner's words: nothing bright, now or for
#: the next few messages. Broad on purpose: a needless miss costs nothing.
_SERIOUS = _rx(
    r"di(?:ed|es)", r"dead", r"death", r"dying", r"killed", r"passed\s+(?:away|last|in|on)", r"funeral", r"(?:the|a|his|her|my)\s+wake", r"memorial", r"cemetery",
    r"buried", r"grie\w+", r"mourn\w*", r"condolence\w*", r"widow\w*", r"hospice", r"put\s+(?:\w+\s+){1,3}down", r"miscarr\w+", r"stillb\w+",
    r"lost\s+(?:the|our|my|his|her)\s+\w+", r"loss", r"cancer", r"tumou?r", r"biops\w+", r"chemo\w*", r"remission", r"lump", r"diagnos\w+",
    r"disease", r"syndrome", r"disorder", r"dementia", r"alzheimer\w*", r"autis\w+", r"diabet\w+", r"hiv", r"seizure\w*", r"stroke", r"hospital\w*",
    r"icu", r"nicu", r"er", r"surger\w+", r"ambulance", r"clinic", r"doctor\w*", r"test\s+results?", r"symptom\w*", r"rash", r"relaps\w+", r"sober", r"sobriety",
    r"rehab", r"addict\w*", r"alcoholic\w*", r"drunk", r"drink(?:s|ing)\s+(?:too|again|a\s+lot)", r"drugs?", r"depress\w+", r"anxi\w+", r"panic\w*",
    r"therap\w+", r"counsel\w+", r"psych\w*", r"meds", r"medication\w*", r"bull(?:y|ied|ies|ying)", r"harass\w*", r"violen\w+", r"hurts?", r"injur\w+",
    r"bleed\w*", r"blood", r"pain(?:s|ful)?", r"accident", r"crash(?:ed)?", r"rear[- ]ended", r"divorc\w+", r"separat(?:ed|ing|ion)", r"custody",
    r"br(?:oke|eak|eaking|oken)\s+up", r"breakup", r"split\s+up", r"dumped", r"single\s+now", r"(?:my|his|her|an)\s+ex", r"left\s+(?:me|him|her)", r"cheat\w*",
    r"affair", r"fired", r"laid\s+off", r"layoffs?", r"unemploy\w+", r"lost\s+my\s+job", r"redundan\w+", r"evict\w+", r"foreclos\w+", r"debts?", r"owe",
    r"overdrawn", r"bankrupt\w*", r"(?:can'?t|cannot|couldn'?t)\s+(?:afford|pay|cope|sleep|breathe|stop|take|do\s+this)", r"jail", r"prison", r"arrest\w*", r"police", r"court",
    r"lawsuit", r"sued", r"immigration", r"deport\w*", r"cry(?:ing)?(?!\s*[\U0001F602\U0001F923])", r"cried", r"tears", r"sad\w*", r"upset", r"heartbroken", r"lonely", r"alone",
    r"miserable", r"awful", r"terrible", r"horrible", r"worst", r"worse", r"rough", r"brutal", r"nightmare", r"disaster",
    r"(?:hard|bad|long|tough|shit\w*|crap\w*)\s+(?:\w+\s+)?(?:day|week|month|year|night|time|news)", r"sucks?", r"sucked", r"hate", r"scar(?:ed|y)", r"afraid", r"terrified",
    r"worr\w+", r"nervous", r"stress\w*", r"overwhelm\w*", r"exhaust\w*", r"burn(?:t|ed)\s+out", r"sick", r"ill", r"flu", r"miss\s+(?:him|her|them|my|you)",
    r"goodbye", r"fail\w*", r"bombed", r"reject\w*", r"denied", r"unfortunately", r"sadly", r"sorry", r"guilty", r"ashamed", r"angry", r"furious", r"war",
    r"instead\s+of\s+me", r"passed\s+me\s+over", r"vet", r"(?:days?|weeks?|months?|years?)\s+(?:left|to\s+live)", r"not\s+(?:here|with\s+us)\s+any\s*more", r"scan", r"positive\s+test", r"missing", r"abuser",
    r"years\s+of\s+trying", r"infertil\w+", r"down", r"tired", r"behind\s+on", r"nobody", r"no\s+one", r"not\s+okay", r"aren'?t\s+okay", r"good\s+enough", r"moved\s+(?:out|away)", r"breaks?\s+my\s+heart", r"empty", r"crap", r"cut\s+out\s+for",
    r"thought\s+(?:s?he|they)\s+was", r"without\s+my", r"child\s+support", r"slept\s+with", r"don'?t\s+know\s+what\s+to\s+do", r"came\s+back", r"(?:got|has|have)\s+(?:\w+\s+){1,2}months?$", r"yell\w*", r"shout\w*", r"fined", r"fines?", r"kidney", r"stand\s+up\s+to", r"stood\s+up\s+to",
    r"forg[ai]ve\w*", r"judge", r"left\s+(?:all|early|us|them|without)", r"needs?\s+money", r"stupid", r"taxes", r"disappoint\w*", r"forgot", r"stopp?ed\s+(?:talking|calling|speaking)", r"let\s+(?:me|us|him|her)\s+go", r"towed", r"audit(?:ed)?", r"tak(?:e|ing)\s+(?:my|our)", r"medical", r"bills?",
    r"one\s+thing\s+after\s+another", r"used\s+to\s+be", r"my\s+life", r"messages\s+on", r"bipolar", r"mugged", r"jury", r"inspection", r"apparently", r"as\s+expected", r"broke", r"quit", r"exploded", r"stayed\s+up", r"would'?ve", r"would\s+have", r"ivf", r"gambled", r"came\s+out\s+to", r"fight", r"went\s+wrong", r"cancell?ed", r"mugged", r"attack\w*", r"threat\w*", r"suspended", r"expelled", r"abortion", r"mistake", r"regret\w*", r"burned\s+down", r"flood\w*", r"lonel\w+", r"betray\w*", r"lied", r"steal\w*|stole\w*|robbed", r"homeless", r"hungry", r"beg(?:ged|ging)", r"my\s+(?:grandpa|grandma|mom|dad|mother|father)\s+would", r"(?:i'?m|i\s+am)\s+(?:gay|trans|bi|a\s+lesbian)", r"awkward", r"phone\s+call",
)

#: A cheerful word meant the other way round.
_SARCASM = re.compile(
    r"(?<![\w])(?:/s|just\s+what\s+(?:i|we)\s+needed|oh,?\s+(?:great|good|joy|wonderful|perfect|fantastic|lovely|nice|yay|goodie)"
    r"|(?:just|how|so)\s+(?:great|perfect|wonderful|lovely|delightful|fantastic|typical)|(?:great|cool|nice|perfect|wonderful|fantastic|lovely|yay|haha\s+great|haha\s+yeah)\s*[,.]\s*\w"
    r"|cool\s+cool|lucky\s+(?:me|us)|love\s+(?:it\s+when|that\s+for|how)|thanks\s+a\s+lot|thanks\s+for\s+nothing|(?:sure|yeah),?\s+(?:because|right)|yeah\s+right|of\s+course"
    r"|congrat\w*\s+to\s+(?:me|us)|for\s+the\s+same\s+(?:pay|money)|guess\s+who\s+gets\s+to|(?:gets?|got|have|has)\s+(?:to\s+(?:do|clean|work|pay|fill|redo|start\s+over)|the\s+honou?r)|living\s+the\s+dream|if\s+\w+\s+is\s+a\s+colou?r|nailed\s+it,|what\s+a\s+catch|best\s+\w+\s+ever|what\s+an?\s+(?:amazing|great|lovely|wonderful|treat|surprise|joy)"
    r"|so\s+good\s+at\s+this|thrilled\s+to\s+announce|i\s+guess|\d+/10\s+would|finally\s+some\s+good\s+news,?\s+only|great\s+job\s+atlas"
    r"|(?:won|hit)\s+the\s+(?:lottery|jackpot)|broke\s+(?:the|my|it)|ticket|again\s+lol|lol\s+again)(?![\w])|[\U0001F643\U0001F644]", re.I)

#: Atlas was asked to write, reword, translate, explain or read something: its
#: "congratulations" or "I'm so sorry" is then not said to the owner.
_ABOUT_WORDS = _rx(
    r"writ(?:e|ing)", r"draft\s+(?:a|an|me|the|something|up)", r"re-?write", r"re-?word", r"word\s+this", r"proof-?read", r"translat\w+", r"summari[sz]e\w*", r"captions?", r"compose", r"poems?", r"stor(?:y|ies)",
    r"scene", r"lyrics?", r"script", r"speech", r"toast", r"letter", r"essay", r"cards?", r"posts?", r"tweets?", r"stand[- ]?up", r"eulogy",
    r"(?:reply|respond|answer)\s+to", r"(?:text|email|e-mail|message|tell|dm)\s+(?:my|him|her|them|[a-z]+\s+(?:that|saying|congrat\w*))", r"(?:email|message|note|text)\s+(?:from|to|for)",
    r"read\s+(?:me|out|it|this|that)", r"(?:should|could|do|can)\s+i\s+(?:say|tell|spell|congratulat\w*|respond|reply)", r"you\s+(?:say|spell|congratulat\w*)", r"how\s+do\s+i\s+tell", r"what\s+did\s+.{1,40}\s+say",
    r"announce", r"help\s+me\s+\w+", r"rate\s+my", r"make\s+(?:this|it|me\s+a)", r"mean(?:s|ing)?", r"spelled", r"spell", r"who\s+sings?", r"give\s+me\s+(?:\w+\s+)?(?:congrat\w*|messages?)", r"plot", r"(?:this|the)\s+chapter", r"congratulate\s+(?!me)\w+", r"movie", r"song", r"quote",
)

_SAID_FOR = re.compile(r"\s*(?:finish|complete|continue|put|type|enter|script|title|name|suggest|act|pretend|practi[cs]e)\b", re.I)

#: Atlas is sorry, or steps carefully: whatever else it said, nothing bright.
_GRAVE_ANSWER = _rx(
    r"sorry", r"unfortunately", r"condolences?", r"loss", r"are\s+you\s+(?:okay|ok|alright|all\s+right)", r"ouch", r"oof", r"oh\s+no", r"ugh", r"doctor",
    r"that'?s\s+(?:\w+\s+){0,2}(?:hard|rough|tough|heavy|frustrating|annoying|painful|difficult|scary|sad)", r"sounds\s+(?:\w+\s+){0,2}(?:hard|rough|tough|heavy|stressful|exhausting|painful|difficult|scary)",
    r"wears?\s+on\s+you", r"been\s+through", r"courage", r"it\s+happens", r"disappoint\w*",
)

# --------------------------------------------------------------------------
#   What a reaction needs
# --------------------------------------------------------------------------

_JOKE_WORD = r"(?:(?:dad|knock[- ]?knock|poker|really|bad|good|best|corny|silly|short|quick|last|more|another|clean|new|funny|cheesy|terrible|programming|holiday|christmas|animal|cat|dog|kid'?s|clever|dark|dry|stupid|math|science)\s+){0,4}?(?:jokes?|puns?|one[- ]liners?)"
_JOKE_ASK = re.compile(
    r"(?:^|[,.!]\s*|\b(?:\w+,?\s+){0,2}(?:please|can\s+(?:you|i)|could\s+you|atlas|okay|ok|hey|now|then)\s+)(?:(?:gimme|(?:tell|give|hit|sling|throw|cheer)\s+(?:me|us|my\s+\w+|him|her|them)(?:\s+up)?)\s+(?:with\s+)?(?:a\s+|an\s+|your\s+(?:worst\s+)?|some\s+|one\s+|the\s+)?" + _JOKE_WORD
    + r"|(?:hear|crack|do|say)\s+(?:me\s+)?(?:a\s+|another\s+|some\s+)?" + _JOKE_WORD
    + r"|any\s+(?:good|new|more)\s+jokes|know\s+any\s+" + _JOKE_WORD + r"|(?:have\s+you\s+)?got\s+(?:a|any|some)\s+" + _JOKE_WORD + r"|(?:do\s+)?you\s+(?:know|have|got)\s+(?:a|any|some)\s+" + _JOKE_WORD
    + r"|(?:tell|say)\s+(?:me\s+)?something\s+funny|(?:make|give)\s+me\s+(?:a\s+)?laugh|entertain\s+me\s+with\s+(?:a\s+|some\s+)?" + _JOKE_WORD + r"|(?:another|one\s+(?:more|last))\s+(?:joke|pun)"
    + r"|(?:a\s+|another\s+)?(?:dad\s+)?(?:joke|pun)\s+(?:please|time)|joke\s+me)\b|\bi\s+(?:need|want|could\s+use)\s+a\s+(?:laugh|joke)\b"
    r"|\bwhat(?:'s|\s+is)\s+(?:the|your)\s+(?:funniest|best|favou?rite|worst)\s+(?:joke|pun)\b|\bdo\s+you\s+know\s+any\s+" + _JOKE_WORD, re.I)
_MORE = re.compile(r"(?!tell\s+me\s+more\W*$)(?:(?:ha)+h?|lol|okay|ok|good|and|please|tell|give|hit|do|say|me|us|with|got|any|have|you|a|just|yes|yeah|sure|that'?s|hilarious|funny|no|now|alright)?"
                   r"(?:[\s,.!]*(?:(?:ha)+h?|lol|okay|ok|good|and|please|tell|give|hit|do|say|me|us|with|got|any|have|you|a|just|yes|yeah|sure|that'?s|hilarious|funny|no|now|alright))*"
                   r"[\s,.!]*(?:another|one\s+(?:more|last)|(?:any\s+)?more|again)(?:\s+(?:one|joke|time|please|of\s+those))*[\s.!?]*", re.I)
#: An answer that is no joke after all: a refusal, or a question back.
_NO_JOKE = re.compile(r"\s*(?:i\s+(?:can'?t|cannot|won'?t|don'?t\s+(?:have|know)|only\s+know\s+one)|which|what\s+(?:kind|sort)|who'?s\s+there\?\s*$|sure[,.]?\s+(?:what|which)|sorry|the\s+cow\s+interrupts|want\s+(?:to|a))", re.I)
_LAUGHING = re.compile(r"(?<![\w])(?:(?:crying|dying|screaming)\s*[\U0001F602\U0001F923]|(?:ha[\s-]?){2,}h?|lma+o+|rofl|(?:that|you|it)(?:'s|'re|\s+is|\s+are|\s+was)?\s+(?!not\b)(?:(?:so|really|pretty|too|just|actually|very|quite|kinda)\s+){0,2}(?:hilarious|funny|ridiculous)"
                       r"|(?:that\s+)?cracked\s+me\s+up|(?:that|you)\s+(?:one\s+)?got\s+me|good\s+one|that'?s\s+(?:a\s+)?good\s+one|i'?m\s+dying\s+laughing)(?![\w])|[\U0001F602\U0001F923\U0001F606]{1,}", re.I)
_PLAYFUL = re.compile(r"(?<![\w])(?:ha(?:ha)*|guilty\s+as\s+charged|here\s+all\s+(?:week|night)|pun\s+(?:very\s+much\s+|fully\s+)?intended|(?:made|make)\s+you\s+laugh|that\s+one\s+landed|badum\s*tss?"
                      r"|couldn'?t\s+resist)(?![\w])|[\U0001F602\U0001F604\U0001F606\U0001F609\U0001F923]", re.I)

_CONGRATS = re.compile(
    r"(?<![\w])(?:congrat(?:ulation)?s|well\s+done|(?:nice|great|excellent|good|amazing)\s+(?:work|job)|happy\s+(?:\w+\s+)?(?:birthday|anniversary)|way\s+to\s+go|(?:so\s+)?proud\s+of"
    r"|(?:wonderful|fantastic|great|amazing|excellent|exciting|such\s+good|brilliant|good)\s+news|that'?s\s+(?:\w+\s+)?(?:wonderful|amazing|fantastic|awesome|incredible|brilliant|exciting)"
    r"|(?:huge|big|real)\s+(?:milestone|achievement|accomplishment)|you\s+(?:earned|did)\s+it|well\s+deserved)(?![\w])|^\s*nice!", re.I)
#: Congratulating outright, from the first word: said about what the owner just told it.
_PRAISE = re.compile(r"(?:(?:oh|wow|hey|yes|aw+)[,!]?\s+)?(?:congratulations|congrats|well\s+done|nice\s+work|great\s+work|that'?s\s+(?:(?:such|really|so)\s+)?(?:great|wonderful|fantastic|amazing|exciting)(?:\s+news)?[!,])", re.I)
_NEWS = _rx(
    r"got\s+(?:the|a|an|my|our|into|in|promoted|engaged|married|accepted|hired|published|approved|picked|signed|\w+\s+working)", r"gets?\s+published", r"passed", r"pass(?:es|ing)", r"won", r"beat",
    r"finish(?:ed)?", r"did\s+it", r"made\s+(?:it|the)", r"accepted", r"approved", r"hired", r"promoted", r"engaged", r"married", r"said\s+yes", r"pregnant", r"having\s+a\s+baby", r"graduat\w+", r"personal\s+best",
    r"(?:just\s+)?hit\s+(?:\w+\s+){0,3}\w+", r"shipped", r"launched", r"released", r"published", r"closed\s+on", r"signed", r"paid\s+off", r"raise", r"anniversary", r"birthday", r"first\s+(?:steps|client|sale|word|win|10k|5k|marathon)",
    r"months?\s+without", r"works?\s+(?:now|finally)", r"finally\s+(?:work\w*|got|pass\w*|finish\w*|done)", r"home", r"ran\s+(?:my|a)", r"record", r"an?\s+a\s+on", r"fixed", r"sold", r"lifted", r"merged", r"honou?r\s+roll", r"came\s+through", r"went\s+well", r"tickets\s+to", r"finally\s+\w+ing", r"first",
)
_ASKS = re.compile(r"\?|^\s*(?:how|what|who|whom|when|where|why|which|is|are|am|do|does|did|can|could|should|would|will|has|have\s+you|remind|set|turn|add|find|show|open|play|order|new\s+baby)\b(?!.*!\s*$)", re.I)

_COMFORT = re.compile(
    r"(?<![\w])(?:i(?:'m|\s+am)\s+(?:(?:so|really|truly|very|deeply|terribly),?\s+)*sorry(?!\s*,?\s+(?:i\s+(?:can|don|did|could|mis)|but\s+i|about\s+that))|(?:so\s+)?sorry\s+(?:for\s+your|you(?:'re|\s+are)|today|it'?s\s+been|it\s+was)"
    r"|(?:that|it)\s+(?:\w+\s+)?sounds\s+(?:\w+\s+){0,2}?(?:hard|rough|tough|heavy|painful|exhausting|tiring|draining|stressful|lonely|awful|scary|frightening|difficult|like\s+a\s+(?:lot|hard|rough|tough))"
    r"|that\s+must\s+(?:be|have\s+been|feel)|that'?s\s+(?:a\s+|an\s+|really\s+|so\s+|such\s+a\s+)*(?:hard|rough|tough|heavy|miserable|painful|discouraging|disappointing|frightening|understandable|lot)(?![\w])"
    r"|that\s+(?:really\s+)?(?:hurts|stings)|my\s+condolences|it'?s\s+okay\s+(?:to|for\s+it\s+to)|here\s+if\s+you\s+want|you\s+don'?t\s+have\s+to\s+(?:fix|carry|do)|thank\s+you\s+for\s+(?:telling|trusting)\s+me)", re.I)
_OURS = re.compile(r"(?<![\w])(?:i|i'?m|i'?ve|im|my|me|we|we'?re|our|us|myself)(?![\w])|^\s*(?:today|work|been|this\s+week|life|she|he|they|nobody|no\s+one|just\s+got|it'?s\s+the\s+first)(?![\w])", re.I)
#: Good news with a "but" in it is not all good.
_BUT = _rx(r"but", r"though", r"although", r"never", r"except", r"at\s+least", r"\w+n't", r"(?:do|did|ca|wo|is|was|does|are|have|has|could|would)nt", r"if\s+only", r"without\s+(?:him|her|them)", r"supposed\s+to", r"almost", r"nearly", r"not", r"didn'?t", r"wasn'?t", r"isn'?t", r"won'?t")
_TOLD = re.compile(r"(?:good\s+news|guess\s+who|the\s|app\s|\w+\s+just\s|today'?s\s|finally\s|just\s|she'?s\s|he'?s\s)", re.I)
#: Hard things that are not in _SERIOUS because a cheer may stand beside them.
_HARD = _rx(r"tired", r"behind\s+on", r"nothing\s+is\s+going", r"didn'?t\s+get", r"isn'?t\s+talking", r"aren'?t\s+talking", r"moved\s+away", r"not\s+good\s+news", r"like\s+(?:crap|shit)", r"nobody\s+(?:came|cares|showed)",
            r"mind\s+won'?t", r"struggling", r"disappointed", r"let\s+down", r"yelled", r"lost", r"hard", r"tough", r"drained", r"down\s+lately", r"feel(?:ing)?\s+(?:\w+\s+)?(?:low|down|empty|numb|lost|useless|worthless)")
#: Said to the owner outright, so nothing more is needed of the owner's words...
_SORRY = re.compile(r"(?:oh,?\s+)?i(?:'m|\s+am)\s+(?:(?:so|really|truly|very|deeply|terribly),?\s+)*sorry(?:\.|\s+(?:to\s+hear|you|it|for|that|about\s+(?:your|that\s+\w)))", re.I)
#: ... unless it is an apology for something Atlas did, or the owner asked for a thing.
_MY_FAULT = _rx(r"you", r"your", r"atlas", r"wrong\s+(?:one|light|file|folder|song|day|time)", r"deleted", r"that'?s\s+(?:not|wrong)", r"not\s+what\s+i", r"i\s+(?:said|asked|meant)", r"undo", r"stop\s+(?:that|it)")
_ASKED_FOR = re.compile(r"^\s*(?:please|can|could|would|will|set|turn|open|find|show|play|remind|add|order|book|call|send|search|look\s+up|check|what|who|when|where|why|how|which|is|are|do|does|did)(?![\w'])", re.I)
#: "I'm sorry your printer is dead" is manners, not a hard day.
_THINGS = _rx(r"printer", r"wi-?fi", r"router", r"internet", r"app", r"apps", r"file", r"files", r"folder", r"laptop", r"computer", r"pc", r"phone", r"battery", r"build", r"code", r"server\w*", r"hard\s+drive", r"disk",
              r"website", r"browser", r"software", r"update", r"driver", r"screen", r"tv", r"car", r"fridge", r"washer", r"dishwasher", r"bug", r"script", r"database", r"game", r"hand", r"pot", r"stack", r"bankroll", r"tournament", r"light", r"lights")


def _plain(text) -> str:
    return " ".join(str(text or "").replace("\u2019", "'").replace("\u2018", "'").split())


def _watched_over(text: str) -> bool:
    """The crisis line's own readings (jarvis_wellbeing): a crisis, or a goodbye that might be one. Fails closed."""
    try:
        import jarvis_wellbeing as W
        return bool(W.crisis(text) or W.checkin(text))
    except Exception:
        return True


def _distress(text: str) -> bool:
    try:
        import jarvis_wellbeing as W
        return bool(W.distress(text))
    except Exception:
        return False


def read(own, answer, before=(), said=()) -> Optional[str]:
    """"laugh", "cheer", "soft" or None, from the owner's newest message, Atlas's
    answer to it, the owner's few messages before it (oldest first), and what
    Atlas said to those: having just said sorry, it does not laugh next."""
    own, answer = _plain(own), _plain(answer)
    if not own or not answer:
        return None
    before = [_plain(b) for b in (before or ())][-LOOK_BACK:]
    recent = before[-2:] + [own]
    if any(_watched_over(t) or _DANGER.search(t) for t in recent) or _DANGER.search(answer):
        return None
    if _ABOUT_WORDS.search(own) or _SAID_FOR.match(own):
        return None
    head = answer[:240]
    # ("Your worst joke" is about the joke.)
    own_ = _JOKE_ASK.sub(" ", own) if len(own) <= 140 else own
    comforted = any(_COMFORT.search(_plain(x)[:240]) for x in (said or ()))
    if not comforted and not any(_SERIOUS.search(t) for t in [_JOKE_ASK.sub(" ", b) for b in before] + [own_]) and not _distress(own) and not _SARCASM.search(own) \
            and len(own) <= MAX_OWN and not _GRAVE_ANSWER.search(answer):
        if _laugh(own, answer, before):
            return "laugh"
        if not _ASKS.search(own) and not _BUT.search(own) and not _BUT.search(head) and _CONGRATS.search(head[:120]) \
                and (_PRAISE.match(head) or _NEWS.search(own) and (_OURS.search(own) or _TOLD.match(own))):
            return "cheer"
    if _COMFORT.search(head) and "?" not in own and not _ASKED_FOR.search(own) and not _MY_FAULT.search(own):
        hard = _SERIOUS.search(own) or _HARD.search(own)
        if _distress(own) or not _THINGS.search(own) and (hard and _OURS.search(own) or _SORRY.search(head)):
            return "soft"
    return None


def _laugh(own: str, answer: str, before: list) -> bool:
    if len(own) > 140 or _NO_JOKE.match(answer):
        return False
    if _JOKE_ASK.search(own):
        return True
    asked = False                        # a joke was asked for just before, and only "another one" since
    for t in reversed(before):
        if _JOKE_ASK.search(t):
            asked = True
            break
        if not (_MORE.fullmatch(t) or _LAUGHING.search(t)):
            break
    if asked and _MORE.fullmatch(own):
        return True
    return bool(_LAUGHING.search(own) and "?" not in own and not _BUT.search(own) and (asked or _PLAYFUL.search(answer)))


# --------------------------------------------------------------------------
#   Sending one
# --------------------------------------------------------------------------

#: What jarvis_offers may ask about, once, after three days of use.
CHECK_INS = ({
    "id": "chat-reactions",
    "family": "face",
    "since": "2026-12-24",
    "ask": "The face has been reacting to our chats. Do you like it?",
    "keys": ("chat_react", "chat_small"),
    "words": ("chat reactions", "reacting to our chats"),
    "keep": "Great, I'll keep reacting.",
    "off": "stop reacting to our chats",
    "tweaks": (("Smaller", "smaller|less|calmer|subtle|gentler|softer", "make your chat reactions smaller"),),
},)

clock: Callable[[], float] = time.monotonic
_LOCK = threading.Lock()
#: When the last bright one and the last soft one were. Nothing else is remembered.
_AT = {"bright": -1e9, "soft": -1e9}
#: How strong each is sent (jarvis-desktop/src/critter-council.js `WATCH`); 0 is "keep them small".
LEVEL = {"laugh": 1, "cheer": 2, "soft": 1}


def _options() -> dict:
    try:
        import jarvis_face_extras as FE
        v = FE.options()
        return {"on": v["chat_react"] is True, "small": v["chat_small"] is True}
    except Exception:
        return {"on": False, "small": True}


def _wipe(event) -> None:
    """Takes the word out of the feed's own memory (jarvis_events keeps the last
    few hundred events there for an app that reconnects)."""
    try:
        event.data = {"state": "over"}
    except Exception:
        pass


def _later(seconds: float, fn: Callable) -> None:
    t = threading.Timer(seconds, fn)
    t.daemon = True
    t.start()


def send(kind: str, *, publish: Optional[Callable] = None, later: Callable = _later) -> bool:
    """One reaction to both apps: the word and how strong. Never raises."""
    if kind not in KINDS:
        return False
    try:
        if publish is None:
            import jarvis_events
            publish = jarvis_events.BUS.publish
        ev = publish(EVENT_KIND, {"state": "moment", "kind": kind, "level": 0 if _options()["small"] else LEVEL[kind]})
        later(FORGET_S, lambda: _wipe(ev))
        return True
    except Exception:
        return False


def _text(m) -> str:
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict))
    return ""


def after_answer(own: str, answer: str, messages=None, *, publish: Optional[Callable] = None,
                 later: Callable = _later) -> Optional[str]:
    """jarvis_agent, once an ordinary local answer is out. `own`: the newest
    message when it is the owner's own words, typed or said, else "". What was
    sent, or None. Never raises: a look is never worth an answer."""
    try:
        if not own or not answer or not _options()["on"]:
            return None
        try:
            import jarvis_wellbeing
            if jarvis_wellbeing.serious_now():
                return None
        except Exception:
            return None
        turns = [m for m in (messages or ()) if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
        while turns and turns[-1].get("role") == "user":
            turns.pop()                                   # (the newest question: that is `own`)
        before = [_text(m)[:1200] for m in turns if m["role"] == "user"][-LOOK_BACK:]
        said = [_text(m)[:400] for m in turns if m["role"] == "assistant"][-2:]
        kind = read(own, answer, before, said)
        if kind is None:
            return None
        lane, t = "soft" if kind == "soft" else "bright", clock()
        with _LOCK:
            if t - _AT[lane] < GAP_S[kind]:
                return None
            _AT[lane] = t
        if not send(kind, publish=publish, later=later):
            return None
        try:
            import jarvis_face_extras as FE
            offers = sys.modules.get("jarvis_offers")         # (the check-ins, once they are here)
            if offers and FE.shown_face() in FE.MOVES:
                offers.note_use("chat-reactions")
        except Exception:
            pass
        return kind
    except Exception:
        return None


# --------------------------------------------------------------------------
#   By asking: jarvis_face_extras.hear() reads these first
# --------------------------------------------------------------------------

_CHATS = (r"(?:(?:our|my|the|this|what'?s\s+in\s+(?:our|my))\s+(?:chats?|conversations?|talks?|messages?|jokes?|news|words|day)|(?:what|whatever|the\s+things)\s+(?:i|we|i'm|we're)\s+(?:say|type|said|saying|talk(?:ing)?\s+about|chat(?:ting)?\s+about|tell\s+you)"
          r"|me|us|jokes|good\s+news|bad\s+news|my\s+(?:good|bad)\s+news)")
_RE = (r"(?:(?:(?:the|your|its|my|all)\s+)*(?:chat|conversation|talk|talking)\s+reactions?|(?:(?:the|your|its|all)\s+)*reactions?\s+to\s+" + _CHATS + r")")
_LESS = r"(?:smaller|small|subtler|subtle|gentler|gentle|calmer|calm|softer|quieter|tiny|toned\s+down|less\s+big)"
_FULLER = r"(?:bigger|big|full|fuller|livelier|lively|normal|larger|stronger)"
_BIT = r"(?:a\s+(?:little\s+)?(?:bit|little|touch)\s+|more\s+|much\s+)?"
_F = re.I
_HEAR = (
    ({"chat_react": False}, rf"(?:stop|quit|don'?t|do\s+not|no\s+more)\s+react(?:ing|ions?)?(?:\s+to\s+{_CHATS})?(?:\s+any\s*more)?|(?:turn|switch)\s+off\s+{_RE}|(?:turn|switch)\s+{_RE}\s+off|(?:stop|no\s+more)\s+{_RE}"
                            rf"|(?:stop|don'?t|no\s+more)\s+laugh(?:ing)?(?:\s+(?:at|with)\s+(?:me|my\s+jokes|jokes|your\s+(?:own\s+)?jokes))?|keep\s+a\s+straight\s+face"),
    ({"chat_react": True}, rf"(?:you\s+can\s+|start\s+|please\s+)?(?:react(?:ing)?|laugh(?:ing)?)\s+(?:to|at|with)\s+{_CHATS}(?:\s+again)?|(?:turn|switch)\s+(?:back\s+)?on\s+{_RE}|(?:turn|switch)\s+{_RE}\s+(?:back\s+)?on|you\s+can\s+(?:laugh|react)(?:\s+again)?"),
    ({"chat_small": True}, rf"(?:make|keep)\s+{_RE}\s+{_BIT}{_LESS}|tone\s+down\s+{_RE}|tone\s+{_RE}\s+down|react\s+(?:{_BIT})?(?:less|more\s+(?:gently|quietly|calmly|softly)|(?:gently|quietly|calmly|softly))(?:\s+to\s+{_CHATS})?"
                           rf"|{_LESS}\s+{_RE}|your\s+{_RE}\s+are\s+(?:too|a\s+bit)\s+(?:big|much)|laugh\s+(?:{_BIT})?(?:less|more\s+(?:quietly|softly))"),
    ({"chat_small": False}, rf"make\s+{_RE}\s+{_BIT}{_FULLER}(?:\s+again)?|react\s+(?:{_BIT})?(?:more|fully|in\s+full)(?:\s+to\s+{_CHATS})?|{_FULLER}\s+{_RE}"),
    ({"chat": "how"}, rf"(?:how|what)\s+(?:do|does|will|would)\s+(?:you|the\s+face|your\s+face)\s+(?:do\s+(?:to\s+|when\s+you\s+)?)?react(?:ing)?\s+to\s+{_CHATS}|(?:do|can|are|will)\s+you\s+react(?:ing)?\s+to\s+{_CHATS}|what\s+are\s+{_RE}|are\s+{_RE}\s+(?:on|off)"
                      rf"|tell\s+me\s+about\s+{_RE}"),
    ({"chat": "why"}, r"why\s+(?:did|do|does|are|is)\s+(?:you|your\s+face|the\s+face)\s+(?:just\s+)?(?:laugh(?:ing)?|cheer(?:ing)?|react(?:ing)?|look(?:ing)?\s+(?:so\s+)?(?:sad|soft|gentle|happy|worried)(?:\s+at\s+me)?)(?:\s+(?:just\s+)?(?:now|then|at\s+that|like\s+that))?"),
    ({"chat": "mood"}, r"(?:(?:can|do|could)\s+you\s+)?(?:tell|know|see|read|sense|guess|track)\s+(?:how\s+i(?:'m|\s+am)?\s+(?:feel|feeling|doing)|my\s+moods?|(?:if|when)\s+i(?:'m|\s+am)\s+(?:sad|happy|upset|angry|down))|(?:do|are)\s+you\s+(?:keep|save|store|saving|storing|keeping|track(?:ing)?)\s+(?:a\s+record\s+of\s+)?my\s+moods?"),
)
_HEAR = tuple((body, re.compile(p, _F)) for body, p in _HEAR)
_SHOW = re.compile(r"(?:show|give|let)\s+me\s+(?:see\s+)?(?:your\s+(?P<a>laugh|laughing|cheer|cheering|happy|proud|soft|softer|gentle|kind|sad|caring|comforting)(?:\s+(?:look|face|reaction))?"
                   r"|(?:your\s+)?(?:chat|conversation)\s+reactions?|how\s+you(?:'?d|\s+would)?\s+react\s+to\s+(?:a\s+|an\s+|some\s+|my\s+)?(?P<b>jokes?|good\s+news|bad\s+news|sad\s+news|hard\s+day|bad\s+day|something\s+(?:funny|sad|good)|our\s+chats?|what\s+i\s+say))", _F)
_WHICH = (("laugh", re.compile(r"laugh|joke|funny", _F)), ("cheer", re.compile(r"cheer|happy|proud|good", _F)), ("soft", re.compile(r"soft|gentle|kind|sad|caring|comfort|bad|hard", _F)))


def hear(s: str) -> Optional[dict]:
    """One whole sentence, already tidied by jarvis_face_extras.hear: {"chat_react":
    bool}, {"chat_small": bool}, {"chat": "how" | "why" | "mood"} or {"chat": "show",
    "kind": ...}; None when it is about something else."""
    s = str(s or "")
    for body, rx in _HEAR:
        if rx.fullmatch(s):
            return dict(body)
    m = _SHOW.fullmatch(s)
    if m:
        about = m["a"] or m["b"] or ""
        return {"chat": "show", "kind": next((k for k, rx in _WHICH if rx.search(about)), "laugh"), "all": not about or "our" in about or "say" in about}
    return None


SHOW_AFTER_S = 1.5            # so that the answer is read, or said, before the face moves
SHOWN = {"laugh": "a joke", "cheer": "your good news", "soft": "a hard day"}


def tell(f: dict, *, later: Callable = _later) -> str:
    """The words for {"chat": ...}; "show" also plays it."""
    o, what = _options(), f.get("chat")
    if what == "show":
        try:
            import jarvis_animal
            if jarvis_animal.values().get("still"):
                return "I'm set to keep still, so there is nothing to see. Say \"stop keeping still\", then ask me again."
        except Exception:
            pass
        try:
            import jarvis_face_extras as FE
            worn = FE.shown_face()
            if worn and worn not in FE.MOVES:
                return "The face that is on now has no reactions. The animals and the fifteen characters do: say \"be the knight\" to try one."
        except Exception:
            pass
        kind = f.get("kind") if f.get("kind") in KINDS else "laugh"
        later(SHOW_AFTER_S, lambda: send(kind))
        return f"Here is how I react to {SHOWN[kind]}." + (" You can also ask to see how I react to good news or a hard day." if f.get("all") else "")
    if what == "why":
        return ("I go by what I have just said: a joke, a congratulations, or that I'm sorry. If it came at the wrong moment, that was my mistake. "
                "Say \"stop reacting to our chats\" to turn it off.")
    if what == "mood":
        return ("No. I don't work out or keep your mood. My face goes by my own answers: a joke, a congratulations, or that I'm sorry. "
                "The only mood I have is one you log yourself.")
    said = ("I laugh a little at a joke, cheer for your good news and look softer when you tell me about something hard. "
            "I go by my own answers, I keep none of it, and I stay calm when something is serious.")
    if not o["on"]:
        return said + " It is off now. Say \"react to our chats\" to turn it on."
    return said + (" It is set to small. Say \"make your chat reactions bigger\" for all of it." if o["small"] else
                   " Say \"make your chat reactions smaller\" or \"stop reacting to our chats\" to change that.")


def _reset_for_tests() -> None:
    _AT.update(bright=-1e9, soft=-1e9)
