"""jarvis_face_ask.py - changing and reading the face in everyday words.

NEW MODULE, shipped whole. No patch: jarvis_quick.match() asks hear() when no
other reader claimed a sentence, jarvis_quick runs what it answers, and
jarvis_agent's change_setting tool asks named() for a face option it was given
by name. Typed chat and Atlas Live both come through jarvis_quick, so both get
every word here.

THE OWNER, 2026-12-24: "make sure you update atlas's tool understanding of all
these different face studio features and small adjustments ... Me being able to
adjust Atlas through chat and Atlas live are very important".

WHAT IT ADDS to the exact names jarvis_face_extras.hear and jarvis_quick._animal
already read:
  * small steps and everyday words: "move a bit less", "be livelier", "one more
    helper", "stay still", "stop doing tricks", "next face", "run at 120";
  * colors: "make your color purple", "glow green when you're listening",
    "a bit darker while you think", "go back to your normal colors";
  * questions (the list of faces itself is jarvis_self_catalogue's): what any
    face option is set to, what it can be, what a face can wear, where it can go, what can be changed about it.

IT OWNS NO SETTING. Every option and its words come from the module that keeps
it: OPTIONS (jarvis_face_extras), SWITCHES and the per-device words
(jarvis_animal), the faces (jarvis_settings_registry) and the saved colors
(jarvis_hud's own _appearance_view and _appearance_save, so its checks and the
flash limit always apply). Nothing here goes online, raises a card or approves
one, and nothing here is asked first in Settings either.

LEFT ALONE ON PURPOSE: the colors for "waiting for your yes" and for an error.
They are how a card or a fault is noticed, so a misheard word never changes
them; the Faces window does.
"""
from __future__ import annotations

import random
import re
from typing import Optional

#: What the face may be called in a sentence said TO it.
_ANIMALS = ("animal", "red panda", "panda", "pygmy owl", "owl", "sea otter", "otter", "monkey", "robot", "cat", "penguin",
            "axolotl", "dragon")
_PEOPLE = ("steward", "archivist", "navigator", "oracle", "prism", "knight", "breakwater", "keystone", "diver", "whiz",
           "moon herald", "rainmaker", "headliner", "olympian", "vanguard")
#: ("My face" is the owner's own, never Atlas's.)
_NAMED = (r"(?:(?:(?:the|my|your)\s+)?(?:" + "|".join((*_ANIMALS, *_PEOPLE)) + r")"
          r"|(?:(?:the|your)\s+)?(?:(?:atlas(?:'s)?\s+)?face|avatar|character))")
#: ... or the one being talked to.
_YOU = r"(?:you|yourself|" + _NAMED + r")"
_BIT = r"(?:(?:just\s+)?(?:a\s+(?:little\s+|tiny\s+)?bit|a\s+little|a\s+touch|a\s+tad|slightly|somewhat|way|much|a\s+lot|even)\s+)?"
_AGAIN = r"(?:\s+(?:again|now|more|then|from\s+now\s+on|as\s+(?:usual|normal|before)|normally))?"
_MAKE = r"(?:make|have|let|get)\s+" + _YOU + r"\s+(?:be\s+|look\s+|seem\s+|act\s+)?"
_BE = r"(?:be|get|act|look)\s+"

# --- how much it moves ----------------------------------------------------
_LESS = re.compile("|".join((
    r"(?:you(?:'re|\s+are)\s+|" + _NAMED + r"(?:'s|\s+is)\s+|stop\s+)?(?:moving|bouncing|swaying|wiggling|fidgeting)\s+(?:around\s+)?(?:too|so|quite\s+so)\s+much",
    r"(?:you|" + _NAMED + r")\s+(?:move|moves|bounce|bounces|sway|sways|fidget|fidgets)\s+(?:around\s+)?(?:too|so)\s+much",
    r"(?:you(?:'re|\s+are)|" + _NAMED + r"(?:'s|\s+is))\s+(?:a\s+bit\s+|a\s+little\s+)?(?:too|so)\s+(?:lively|jumpy|bouncy|fidgety|restless|wiggly|active)",
    r"(?:(?:that's|that\s+is|there's|it's)\s+)?(?:a\s+bit\s+)?too\s+much\s+(?:movement|motion|moving\s+around|swaying|bouncing)",
    r"(?:(?:i\s+(?:want|would\s+like|'d\s+like)|give\s+me|can\s+i\s+have|with|use)\s+)?" + _BIT + r"(?:less|not\s+so\s+much)\s+(?:body\s+)?(?:movement|motion|moving(?:\s+around)?|swaying|bouncing)(?:\s+(?:from|on|for|in)\s+" + _YOU + r")?",
    r"(?:tone|turn|dial|bring|calm)\s+(?:down\s+)?(?:the|your|its)\s+(?:body\s+)?(?:movements?|motion|moving|swaying)(?:\s+down)?(?:\s+a\s+(?:little\s+)?(?:bit|little|touch))?",
    r"(?:tone|turn|dial|bring)\s+down\s+(?:the|your|its)\s+(?:body\s+)?(?:movements?|motion|moving|swaying)(?:\s+a\s+(?:little\s+)?(?:bit|little|touch))?",
    r"(?:reduce|lower|decrease|soften|halve)\s+(?:the|your|its)\s+(?:body\s+)?(?:movements?|motion)",
    r"(?:(?:use|switch\s+to|change\s+to|go\s+(?:back\s+)?(?:to|with)|set\s+it\s+to|put\s+it\s+on|i\s+(?:want|prefer))\s+)?(?:the\s+)?" + _BIT + r"(?:gentle|gentler|half|softer|smaller|subtler|more\s+subtle)\s+(?:movements?|motion)",
    r"(?:" + _BE + r"|" + _MAKE + r")" + _BIT + r"(?:less\s+(?:lively|jumpy|bouncy|fidgety|restless|wiggly|animated|active)|(?:more\s+)?subtler?)" + r"(?:\s+a\s+bit)?",
    r"(?:make|have|let)\s+" + _YOU + r"\s+(?:move\s+)?" + _BIT + r"(?:gentler|more\s+gentle|more\s+gently|less)",
    r"(?:move|sway|bounce)\s+(?:around\s+)?" + _BIT + r"(?:less|more\s+gently|gentler|gently|softly|more\s+softly|half\s+as\s+much)" + r"(?:\s+(?:please|a\s+bit|than\s+(?:that|this)))?",
    r"(?:make|have|let)\s+(?:the|your)\s+(?:movements?|motion)\s+(?:be\s+)?" + _BIT + r"(?:gentler|gentle|smaller|softer|subtler|more\s+subtle|less)",
    r"half\s+(?:the|your|as\s+much)\s+(?:movements?|motion)|animate\s+(?:yourself\s+)?" + _BIT + r"less",
)))
_MORE = re.compile("|".join((
    r"(?:you(?:'re|\s+are)|" + _NAMED + r"(?:'s|\s+is))\s+(?:a\s+bit\s+|a\s+little\s+)?(?:too|so)\s+(?:still|static|lifeless|frozen|motionless)",
    _NAMED + r"(?:'s|\s+is)\s+(?:a\s+bit\s+|a\s+little\s+)?(?:too|so)\s+stiff",   # (said of Atlas itself, "stiff" is how it talks)
    r"(?:you|" + _NAMED + r")\s+(?:hardly|barely|don't\s+really|doesn't\s+really|never)\s+(?:move|moves)(?:\s+at\s+all)?",
    r"(?:you|" + _NAMED + r")\s+(?:don't|do\s+not|doesn't|does\s+not)\s+move\s+(?:enough|(?:very\s+)?much)",
    r"(?:(?:i\s+(?:want|would\s+like|'d\s+like)|give\s+me|can\s+i\s+have|with|use)\s+)?" + _BIT + r"more\s+(?:body\s+)?(?:movement|motion)(?:\s+(?:from|on|for|in)\s+" + _YOU + r")?",
    r"(?:turn|bring|dial)\s+(?:up\s+)?(?:the|your|its)\s+(?:body\s+)?(?:movements?|motion)(?:\s+(?:back\s+)?up)?(?:\s+a\s+(?:little\s+)?(?:bit|little|touch))?",
    r"(?:increase|raise|double)\s+(?:the|your|its)\s+(?:body\s+)?(?:movements?|motion)",
    r"(?:(?:use|switch\s+to|change\s+to|go\s+(?:back\s+)?(?:to|with)|set\s+it\s+to|put\s+it\s+on|i\s+(?:want|prefer))\s+)?(?:the\s+)?(?:full|fuller|bigger|usual|normal|regular|more)\s+(?:movements?|motion)" + r"(?:\s+again)?",
    r"(?:" + _BE + r"|" + _MAKE + r")" + _BIT + r"(?:more\s+(?:lively|alive|animated|bouncy|fluid|dynamic)|livelier|lively|bouncier|animated|alive)",
    r"liven\s+(?:up|" + _YOU + r"\s+up)(?:\s+a\s+(?:bit|little))?",
    r"(?:make|have|let)\s+" + _YOU + r"\s+(?:move\s+)" + _BIT + r"(?:more|fully|freely)",
    r"(?:move|sway|bounce)\s+(?:around\s+)?" + _BIT + r"(?:more|fully)(?:\s+(?:please|than\s+(?:that|this)))?",
    r"(?:make|have|let)\s+(?:the|your)\s+(?:movements?|motion)\s+(?:be\s+)?" + _BIT + r"(?:bigger|fuller|full|more)",
    r"animate\s+(?:yourself\s+)?" + _BIT + r"more",
)))
_STILL = re.compile(
    r"(?:keep|stay|be|sit|hold|stand|lie)\s+(?:completely\s+|very\s+|perfectly\s+|really\s+)?still(?:\s+(?:please|for\s+me|for\s+now))?"
    r"|(?:keep|hold)\s+(?:yourself|" + _NAMED + r")\s+still|(?:stop|quit|no\s+more)\s+(?:moving|fidgeting|wiggling|swaying|bouncing)(?:\s+(?:around|about|completely|altogether|at\s+all))?"
    r"|(?:don't|do\s+not)\s+(?:move|fidget)(?:\s+(?:at\s+all|around))?|(?:no|zero)\s+(?:movement|motion)(?:\s+at\s+all)?")
_UNSTILL = re.compile(
    r"(?:you\s+can|you\s+may|you're\s+allowed\s+to|feel\s+free\s+to|(?:it's\s+)?ok(?:ay)?\s+to|start)\s+(?:mov(?:e|ing))(?:\s+(?:again|now|around(?:\s+again)?|as\s+usual|normally))?"
    r"|(?:stop|don't|do\s+not|quit)\s+(?:being|staying|keeping|sitting|holding|be|stay|keep|sit|hold)\s+(?:so\s+)?still|move\s+(?:again|as\s+usual|normally|like\s+(?:normal|before))|unfreeze")

# --- the other switches, as people say them -------------------------------
_SWITCH_SAID = (
    ("sleepy", False, r"(?:stop|quit|no\s+more)\s+(?:dozing|napping|falling\s+asleep|sleeping|nodding\s+off)(?:\s+off)?(?:\s+(?:at\s+night|in\s+(?:my\s+|the\s+)?quiet\s+hours|when\s+it's\s+quiet))?"
                      r"|(?:don't|do\s+not)\s+(?:doze|nap|fall\s+asleep|nod\s+off|sleep)(?:\s+off)?(?:\s+(?:at\s+night|in\s+(?:my\s+|the\s+)?quiet\s+hours))"
                      r"|stay\s+awake\s+(?:at\s+night|in\s+(?:my\s+|the\s+)?quiet\s+hours)"),
    ("sleepy", True, r"you\s+(?:can|may)\s+(?:doze|nap|sleep|fall\s+asleep)(?:\s+off)?(?:\s+(?:at\s+night|in\s+(?:my\s+|the\s+)?quiet\s+hours))?(?:\s+again)?"
                     r"|(?:doze|nap|sleep|fall\s+asleep)\s+(?:at\s+night|in\s+(?:my\s+|the\s+)?quiet\s+hours)(?:\s+again)?"),
    ("nods", False, r"(?:stop|quit|no\s+more)\s+nodding(?:\s+(?:at\s+me|when\s+i(?:'m|\s+am)?\s+(?:talk|talking|speak|speaking)|while\s+i(?:'m|\s+am)?\s+(?:talk|talking)))?|don't\s+nod(?:\s+at\s+me)?"),
    ("nods", True, r"(?:nod|you\s+can\s+nod)\s+(?:when|while)\s+i(?:'m|\s+am)?\s+(?:talk|talking|speak|speaking)|you\s+can\s+nod(?:\s+again)?"),
    ("cute_moments", False, r"(?:stop\s+(?:being|acting)|don't\s+be|be\s+less)\s+(?:so\s+)?cute|no\s+(?:more\s+)?cute\s+(?:stuff|moments|things)"),
    ("cute_moments", True, r"you\s+can\s+be\s+cute(?:\s+again)?|(?:be\s+cute(?:r)?|be\s+more\s+cute)(?:\s+again)?"),
    ("petting", False, r"(?:i\s+)?(?:don't|do\s+not)\s+(?:want\s+to\s+)?(?:pet|stroke|let\s+me\s+(?:pet|stroke))\s+" + _YOU),
    ("petting", True, r"let\s+me\s+(?:pet|stroke)\s+" + _YOU + r"(?:\s+again)?"),
)
_EXTRA_SAID = (
    ("tricks", False, r"(?:stop|quit|no\s+more)\s+(?:doing\s+|with\s+the\s+)?(?:your\s+)?tricks(?:\s+when\s+i\s+(?:tap|click)\s+(?:on\s+)?" + _YOU + r")?|don't\s+do\s+(?:any\s+(?:more\s+)?)?tricks(?:\s+when\s+i\s+(?:tap|click)(?:\s+(?:on\s+)?" + _YOU + r")?)?"),
    ("tricks", True, r"you\s+can\s+do\s+(?:your\s+)?tricks(?:\s+again)?|do\s+(?:a\s+trick|tricks)\s+(?:when|whenever)\s+i\s+(?:tap|click)(?:\s+(?:on\s+)?" + _YOU + r")?"),
    ("roam", "never", r"(?:don't|do\s+not|never)\s+(?:leave\s+your\s+(?:spot|place)|wander\s+off|walk\s+(?:around|off|away)|roam(?:\s+around)?|go\s+(?:anywhere|wandering))"
                      r"|(?:stop|quit|no\s+more)\s+(?:walking|wandering|roaming)(?:\s+(?:around|off|about|away))?(?:\s+(?:my|the)\s+(?:screen|app))?|stay\s+(?:in\s+your\s+(?:spot|place)|where\s+you\s+are|put)"),
    ("roam", "often", r"you\s+can\s+(?:walk\s+around|go\s+anywhere|go\s+where(?:ver)?\s+you\s+(?:want|like)|explore|leave\s+your\s+spot(?:\s+whenever\s+you\s+(?:want|like))?)|(?:go\s+)?(?:walk|explore)\s+around(?:\s+(?:the\s+app|the\s+screen))"),
    ("roam", "helps", r"(?:only\s+)?leave\s+your\s+spot\s+(?:only\s+)?(?:when|if)\s+it\s+helps|(?:only\s+)?(?:walk\s+over|come\s+over|move\s+over)\s+(?:when|if)\s+(?:it\s+helps|you\s+need\s+me)"),
    ("move_ui", False, r"(?:stop|quit|no\s+more)\s+(?:pointing(?:\s+(?:at\s+)?things)?(?:\s+out)?|bringing\s+(?:me\s+)?things(?:\s+(?:over|to\s+me))?)"),
    ("say_why", False, r"(?:stop|quit)\s+(?:telling\s+me|saying|explaining)\s+why\s+you\s+(?:picked|chose|changed|dressed)(?:\s+.{1,30})?"),
    ("hang", False, r"get\s+(?:back\s+)?in(?:to|side)?\s+the\s+app|stop\s+(?:sitting|living|hanging\s+(?:around|out))\s+on\s+my\s+(?:screen|desktop)"),
    ("hang", True, r"(?:come\s+)?(?:sit|live|stay)\s+(?:out\s+)?on\s+my\s+(?:screen|desktop)(?:\s+with\s+me)?"),
    ("send_pet", False, r"(?:get|take|keep)\s+(?:the\s+(?:pet|face|animal)|yourself)\s+(?:off|away\s+from)\s+(?:the\s+)?send(?:\s+button)?|get\s+off\s+(?:the\s+)?send(?:\s+button)?"),
)
_SWITCH_SAID = tuple((k, on, re.compile(p)) for k, on, p in _SWITCH_SAID)
_EXTRA_SAID = tuple((k, v, re.compile(p)) for k, v, p in _EXTRA_SAID)

_HELPER_MORE = re.compile(r"(?:(?:show|add|give\s+me|have|i\s+want)\s+)?(?:one\s+more|another|an\s+extra|an?\s+additional|more|some\s+more)\s+(?:little\s+)?helpers?")
_HELPER_LESS = re.compile(r"(?:(?:show|have|use)\s+)?(?:one\s+(?:less|fewer)|fewer|less|not\s+so\s+many)\s+(?:little\s+)?helpers?|(?:take\s+away|remove|drop|lose)\s+(?:one|a)\s+(?:little\s+|of\s+the\s+)?helpers?|too\s+many\s+(?:little\s+)?helpers?")
_HELPER_NONE = re.compile(r"(?:hide|remove|lose|get\s+rid\s+of|take\s+away|clear)\s+(?:all\s+)?(?:the\s+|your\s+|those\s+)?(?:little\s+)?helpers|(?:just|only)\s+you(?:\s+please)?")
_HELPER_BACK = re.compile(r"(?:bring|put)\s+(?:back\s+)?(?:the\s+|your\s+)?(?:little\s+)?helpers?(?:\s+back)?|show\s+(?:me\s+)?(?:the\s+|your\s+)(?:little\s+)?helpers?(?:\s+again)?")
_WEAR_NEXT = re.compile(r"(?:wear|put\s+on|try\s+on|try)\s+(?:something|anything)\s+(?:else|different|new)(?:\s+on)?|change\s+(?:your|the)\s+(?:outfit|clothes|hat|costume)|get\s+changed|(?:another|a\s+different|a\s+new)\s+(?:outfit|hat|costume)(?:\s+please)?")
_PLACE_NEXT = re.compile(r"go\s+(?:to\s+)?(?:somewhere|some\s+place|someplace)\s+(?:else|different|new)|(?:a\s+)?(?:change\s+of\s+scenery|different\s+(?:background|place|scene)|another\s+(?:background|place|scene))|take\s+(?:us|me)\s+somewhere\s+(?:else|different|new)")

# --- moving to music (jarvis_face_extras `music_*`; the owner, 2026-12-24) --
# Whole sentences with a dance, or with moving TO the music, in them: "stop the
# music" and "play some music" are the player's, and none of these.
_SONG = (r"(?:(?:my|the|this|that|your|whatever|any|every)\s+)?(?:music|songs?|tunes?|tracks?|beat|rhythm)"
         r"(?:\s+(?:i(?:'m|\s+am)\s+playing|i\s+(?:play|put\s+on|have\s+on)|(?:that(?:'s|\s+is)\s+)?(?:on|playing)))?")
_TO = r"(?:\s+along)?\s+(?:to|with)\s+" + _SONG
_WHEN_MUSIC = r"(?:" + _TO + r"|\s+(?:when|whenever|while)\s+(?:i\s+(?:play|put\s+on|listen\s+to)\s+|(?:there\s+is|there's)\s+)?" + _SONG + r"(?:\s+plays)?)"
_WHERE = r"(?:\s+(?:on|for)\s+(?P<where>both(?:\s+(?:of\s+them|devices))?|(?:all|every)\s+(?:my\s+)?(?:devices?|screens?)|(?:my|the|this)\s+(?:pc|computer|desktop|laptop|phone)))?"
_DANCE = r"danc(?:e|ing)(?:\s+(?:around|about))?"
_GROOVE = r"(?:" + _DANCE + r"|mov(?:e|ing)|groov(?:e|ing)|bop(?:ping)?|sway(?:ing)?|jam(?:ming)?|react(?:ing)?|play(?:ing)?|tap(?:ping)?(?:\s+your\s+(?:foot|feet))?|nod(?:ding)?(?:\s+your\s+head)?)"
_NOT = r"(?:stop|quit|no\s+more|don't|do\s+not|never|enough)\s+"
_MUSIC_OFF = re.compile(
    r"(?:" + _NOT + r"(?:" + _DANCE + r"(?:" + _WHEN_MUSIC + r")?|" + _GROOVE + _WHEN_MUSIC + r")(?:\s+(?:any\s*more|at\s+all))?"
    r"|i\s+(?:don't|do\s+not)\s+(?:want|like)\s+(?:it\s+when\s+|when\s+)?you\s+(?:to\s+)?(?:" + _DANCE + r"(?:" + _WHEN_MUSIC + r")?|" + _GROOVE + _WHEN_MUSIC + r")"
    r"|(?:stop|quit|no\s+more)\s+(?:tapping\s+(?:your|the)\s+(?:foot|feet)|foot\s+tapping)|(?:ignore|don't\s+listen\s+to|stop\s+listening\s+to|don't\s+react\s+to)\s+(?:my|the)\s+music)" + _WHERE)
_MUSIC_BOTH = re.compile(r"(?:(?P<off>stop|turn\s+(?:it|that)\s+off)|(?P<on>turn\s+(?:it|that)\s+on|start))\s+(?:on|for)\s+(?:both(?:\s+of\s+them)?|the\s+(?P<one>pc|computer|phone)(?:\s+too)?)(?:\s+too)?")
_MUSIC_ON = re.compile(
    r"(?:(?:you\s+(?:can|may)|(?:make|let|have)\s+" + _YOU + r"|start|(?:go\s+)?back\s+to|i\s+(?:want|would\s+like|'d\s+like)\s+you\s+to|i\s+(?:like|love)\s+it\s+when\s+you|keep|always|only|just)\s+)*"
    r"(?:(?P<dance>" + _DANCE + r"(?:" + _WHEN_MUSIC + r"|\s+(?:again|instead)))"
    r"|(?P<tap>(?:tap(?:ping)?\s+(?:your|a)\s+(?:foot|feet|toes?)|nod\s+your\s+head)(?:" + _WHEN_MUSIC + r")?|(?:tap|nod)" + _WHEN_MUSIC + r")"
    r"|(?P<play>play" + _TO + r"|play\s+(?:your|an)\s+(?:own\s+)?instrument(?:" + _WHEN_MUSIC + r")?)"
    r"|(?P<any>(?:move|moving|groove|bop|sway|jam|react)" + _WHEN_MUSIC + r"))(?:\s+(?:instead|again))?" + _WHERE)
_MUSIC_FREE = re.compile(r"(?:you\s+(?:can\s+)?|atlas\s+)?(?:choose|pick|decide)\s+(?:how\s+(?:you|to)\s+(?:move|dance)(?:" + _TO + r")?|(?:whether\s+)?(?:to\s+)?(?:tap|play|dance),?\s*(?:play\s+|tap\s+)?or\s+(?:dance|play|tap))(?:\s+yourself)?")
_EARLY = r"(?:(?:you(?:'re|\s+are)|" + _NAMED + r"(?:'s|\s+is)|the\s+dancing\s+is|your\s+(?:dancing|timing|foot|feet)\s+(?:is|are))\s+)?(?:(?:dancing|tapping|moving|playing)\s+)?(?:a\s+(?:little\s+)?bit\s+|a\s+little\s+|slightly\s+|way\s+)?"
_MUSIC_EARLY = re.compile(_EARLY + r"(?:(?:too\s+(?:early|soon)|early|ahead)(?:\s+(?:for|of|on)\s+" + _SONG + r")|ahead\s+of\s+" + _SONG + r")|(?:you(?:'re|\s+are)|" + _NAMED + r"(?:'s|\s+is))\s+(?:dancing|tapping)\s+(?:a\s+bit\s+|a\s+little\s+)?(?:too\s+)?(?:early|soon|fast\s+for\s+" + _SONG + r")"
                          r"|(?:dance|tap|move)\s+(?:a\s+(?:little\s+)?bit\s+|a\s+little\s+)?later(?:" + _TO + r")?")
_MUSIC_LATE = re.compile(_EARLY + r"(?:(?:too\s+late|late|behind)(?:\s+(?:for|on)\s+" + _SONG + r")|behind\s+" + _SONG + r")|(?:you(?:'re|\s+are)|" + _NAMED + r"(?:'s|\s+is))\s+(?:dancing|tapping)\s+(?:a\s+bit\s+|a\s+little\s+)?(?:too\s+)?late"
                         r"|(?:dance|tap|move)\s+(?:a\s+(?:little\s+)?bit\s+|a\s+little\s+)?(?:earlier|sooner)(?:" + _TO + r")?")
_ASK_DANCE = re.compile(r"(?:(?:(?:make|let|have)\s+" + _NAMED + r"\s+)?dance|do\s+a\s+(?:little\s+)?dance|dance\s+(?:for\s+me|with\s+me|now)|can\s+you\s+dance|do\s+you\s+dance|show\s+me\s+(?:your|a)\s+(?:dance|dancing|moves)|let's\s+(?:dance|see\s+you\s+dance))")
_ASK_MUSIC_WHY = re.compile(r"why\s+(?:are|were|is|do|does|did)\s+(?:you|" + _NAMED + r")\s+(?:" + _DANCE + r"|(?:tapping|tap)\s+(?:your|its|their)\s+(?:foot|feet)|" + _GROOVE + _TO + r")(?:" + _TO + r")?")
_ASK_MUSIC_NOT = re.compile(r"why\s+(?:(?:aren't|weren't|isn't|don't|doesn't|won't|can't)\s+(?:you|" + _NAMED + r")|(?:are|is|do|does|did)\s+(?:you|" + _NAMED + r")\s+not|(?:have\s+you|did\s+you)\s+stop(?:ped)?)\s+(?:" + _DANCE + r"|" + _GROOVE + _TO + r")(?:" + _TO + r")?(?:\s+any\s*more)?")
_ASK_MUSIC_HEAR = re.compile(r"(?:(?:are|do)\s+you\s+(?:always\s+|also\s+)?(?:listen(?:ing)?\s+to|hear(?:ing)?|record(?:ing)?|sav(?:e|ing)|send(?:ing)?|stor(?:e|ing))\s+(?:my|the)\s+(?:music|songs)"
                             r"|how\s+(?:do|can|are)\s+you\s+(?:hear(?:ing)?|know|follow(?:ing)?)\s+(?:my|the)\s+(?:music|beat|songs?)|how\s+do\s+you\s+(?:dance|move)" + _TO + r"|do\s+you\s+use\s+(?:my|the)\s+mic(?:rophone)?\s+(?:to\s+dance|for\s+(?:my\s+|the\s+)?music))(?:" + _TO + r")?")
_ASK_MUSIC_IS = re.compile(r"(?:do|will|can)\s+you\s+" + _GROOVE + _WHEN_MUSIC + r"|(?:are\s+you|is\s+" + _NAMED + r")\s+(?:set\s+to\s+)?" + _GROOVE + _TO + r"|what\s+do\s+you\s+do\s+(?:to|with|when\s+i\s+play)\s+" + _SONG)

# --- per device: size, sharpness, frame rate, speed, battery -------------
_BIGGER = re.compile(r"(?:make\s+" + _YOU + r"|get|be|grow|look)\s+" + _BIT + r"(?:bigger|larger)(?:\s+(?:on\s+(?:my|the)\s+screen|here))?|(?:you're|you\s+are|" + _NAMED + r"(?:'s|\s+is))\s+(?:a\s+bit\s+|a\s+little\s+|way\s+)?too\s+(?:small|tiny|little)|make\s+" + _YOU + r"\s+(?:a\s+)?size\s+bigger")
_SMALLER = re.compile(r"(?:make\s+" + _YOU + r"|get|be|look)\s+" + _BIT + r"(?:smaller|tinier)(?:\s+(?:on\s+(?:my|the)\s+screen|here))?|shrink(?:\s+yourself)?(?:\s+a\s+(?:bit|little))?|(?:you're|you\s+are|" + _NAMED + r"(?:'s|\s+is))\s+(?:a\s+bit\s+|a\s+little\s+|way\s+)?too\s+(?:big|large|huge)|take\s+up\s+less\s+(?:room|space)")
_BIGGEST = re.compile(r"(?:make\s+" + _YOU + r"|get|be)\s+(?:as\s+(?:big|large)\s+as\s+(?:you\s+can(?:\s+(?:be|get|go))?|it\s+(?:goes|can(?:\s+(?:be|go))?)|possible)|(?:the\s+)?(?:biggest|largest|maximum|max)(?:\s+size)?(?:\s+(?:you\s+can|possible))?)")
_SMALLEST = re.compile(r"(?:make\s+" + _YOU + r"|get|be)\s+(?:as\s+(?:small|tiny)\s+as\s+(?:you\s+can(?:\s+(?:be|get|go))?|it\s+(?:goes|can(?:\s+(?:be|go))?)|possible)|(?:the\s+)?(?:smallest|tiniest|minimum)(?:\s+size)?(?:\s+(?:you\s+can|possible))?)")
_RATE = re.compile(
    r"(?:run|draw|animate|render|go|play)\s+(?:" + _YOU + r"\s+)?(?:at|in)\s+(?P<a>.+?)\s*(?:fps|frames?(?:\s+(?:a|per)\s+second)?|hertz|hz)"
    r"|(?:run|draw|animate|render|make)\s+" + _YOU + r"\s+(?:run\s+|go\s+|move\s+|draw\s+)?(?:at|in)\s+(?P<b>.+?)(?:\s*(?:fps|frames?(?:\s+(?:a|per)\s+second)?|hertz|hz))?"
    r"|(?P<c>\S+(?:\s+\S+){0,4}?)\s*(?:fps|frames?\s+(?:a|per)\s+second)\s+(?:on|for)\s+" + _NAMED)
_RATE_WORD = {"30": "30", "thirty": "30", "60": "60", "sixty": "60", "90": "90", "ninety": "90", "120": "120", "one twenty": "120",
              "a hundred and twenty": "120", "one hundred and twenty": "120", "one hundred twenty": "120", "a hundred twenty": "120",
              "max": "max", "maximum": "max", "the max": "max", "the maximum": "max", "full": "max"}
# --- said with no face named (2026-12-24, the owner's "set the frame rate to
# 120") ------------------------------------------------------------------------
# A frame rate is the face's in Atlas and nothing else's, so it needs no name.
# The other words here have a second meaning, and those are ASKED about
# (`which_rate`, `which_size`): a "refresh rate" is also the phone's screen, a
# "size" is also the text's. Left to the model on purpose: "quality" and
# "resolution" (a video's, a picture's), and "it" once something else was the
# subject.
_FR = r"(?:the\s+|your\s+)?(?:frame\s?rate|fps|frames\s+(?:a|per)\s+second)"
_RR = r"(?:the\s+|your\s+|my\s+)?refresh\s?rate"
_FPS = r"(?:fps|frames?\s+(?:a|per)\s+second)"
_HZ = r"(?:hz|hertz)"
_SET = r"(?:set|change|put|switch|turn|move|bring|get|cap|limit|lock|keep|hold|make)"
_GO = r"(?:(?:set|cap|limit|lock|keep|make|put|switch|change|turn)\s+(?:it\s+)?(?:to\s+|at\s+)?|(?:use|try|go|run|draw|i\s+want|i'd\s+like|give\s+me|back|go\s+back)\s+(?:it\s+)?(?:to\s+|at\s+|in\s+)?)"
_VAL = r"(?P<v>[a-z0-9' ]+?)"
_BY = r"(?:\s+(?:a\s+(?:little\s+|tiny\s+)?bit|a\s+little|a\s+step|a\s+notch))?"


def _rate_forms(noun: str, unit: str):
    return (re.compile(_SET + r"\s+" + noun + r"\s+(?:up\s+|down\s+|back\s+)?(?:to|at|on)\s+" + _VAL + r"(?:\s*(?:fps|hz|hertz|frames?(?:\s+(?:a|per)\s+second)?))?"
                       r"|" + noun + r"\s+(?:to\s+|at\s+|of\s+)?(?P<w>(?:\d{1,3}|[a-z]+(?:\s+(?:and\s+)?[a-z]+){0,3}))(?:\s*(?:fps|hz|hertz))?"
                       r"|(?:" + _GO + r")?(?P<x>\d{1,3}|(?:thirty|sixty|ninety|one\s+twenty|(?:a|one)\s+hundred(?:\s+and)?\s+twenty))\s*" + unit
                       + r"|(?:(?:use|go\s+to|give\s+me|i\s+want|set|run\s+at)\s+)?(?:the\s+)?(?P<y>max|maximum|highest|top|best|lowest|minimum|auto|automatic)\s+" + re.sub(r"^\(\?:[^)]*\)\?", "", noun)),
            re.compile(r"(?:raise|increase|turn\s+up|bump\s+up|boost|up)\s+" + noun + _BY + r"|(?:turn|bump|push|put)\s+" + noun + r"\s+up" + _BY
                       + r"|(?:a\s+)?(?:higher|better|faster)\s+" + re.sub(r"^\(\?:[^)]*\)\?", "", noun)),
            re.compile(r"(?:lower|reduce|decrease|turn\s+down|drop|cut)\s+" + noun + _BY + r"|(?:turn|bring|put)\s+" + noun + r"\s+down" + _BY
                       + r"|(?:a\s+)?(?:lower|slower)\s+" + re.sub(r"^\(\?:[^)]*\)\?", "", noun)))


_PLAIN_RATE = _rate_forms(_FR, _FPS)
_PLAIN_REFRESH = _rate_forms(_RR, _HZ)
_PLAIN_VALUE = {"30": "30", "thirty": "30", "60": "60", "sixty": "60", "90": "90", "ninety": "90", "120": "120", "one twenty": "120",
                "a hundred and twenty": "120", "one hundred and twenty": "120", "one hundred twenty": "120", "a hundred twenty": "120",
                "max": "max", "maximum": "max", "the max": "max", "the maximum": "max", "full": "max", "highest": "max", "the highest": "max", "top": "max",
                "best": "max", "the highest it goes": "max", "as high as it goes": "max", "as high as possible": "max",
                "lowest": "30", "the lowest": "30", "minimum": "30", "the minimum": "30", "as low as possible": "30", "as low as it goes": "30",
                "auto": "auto", "automatic": "auto"}
_ASK_RATE = re.compile(r"(?:what(?:'s|\s+is)|tell\s+me|check)\s+" + _FR + r"(?:\s+(?:set\s+(?:to|at)|at|on|now|right\s+now|at\s+the\s+moment))?"
                       r"|(?:what|which)\s+(?:frame\s?rate|fps)\s+(?:is\s+(?:it|this)|are\s+we)(?:\s+(?:at|on|set\s+to|running(?:\s+at)?|getting))?|how\s+many\s+(?:fps|frames(?:\s+(?:a|per)\s+second)?)(?:\s+(?:is\s+(?:it|this)|are\s+(?:we|you))(?:\s+(?:getting|running|running\s+at|at))?)?")
_ASK_REFRESH = re.compile(r"(?:what(?:'s|\s+is)|tell\s+me|check)\s+" + _RR + r"(?:\s+(?:set\s+(?:to|at)|at|on|now|right\s+now))?")
#: A subject of the last answer that has a frame rate or a size of its own.
_OTHER_RATE = re.compile(r"\b(?:video|movie|film|clip|game|stream(?:ing)?|recording|camera|webcam|monitor|tv|television|youtube)s?\b", re.I)
_OTHER_SIZE = re.compile(r"\b(?:picture|photo|image|drawing|chart|graph|diagram|table|window|widget|panel|logo|icon|page|slide|document|file|video|map|shirt|shoe|order|size)s?\b", re.I)
_SAID_RATE = re.compile(r"\bframe rate\b", re.I)
_SAID_SIZE = re.compile(r"\bface is (?:one size|as (?:big|small))|\bface size\b|\bThe face is already\b|^I'm (?:small|medium|large|extra large|full screen)\b", re.I)
_SAID_TEXT = re.compile(r"\btext size\b|\btext is\b|\bthe text\b.*\b(?:bigger|smaller|size)\b", re.I)
WHICH_SIZE, WHICH_RATE = "Do you mean my face or the text?", "Do you mean how often my face is drawn, or the screen's refresh rate?"

_SIZE_ID = {"small": "small", "tiny": "small", "medium": "medium", "large": "large", "big": "large",
            "extra large": "extra_large", "extra-large": "extra_large", "very large": "extra_large", "xl": "extra_large", "huge": "extra_large",
            "max": "max", "maximum": "max", "biggest": "max", "the biggest": "max", "the largest": "max", "largest": "max", "min": "min", "minimum": "min",
            "smallest": "min", "the smallest": "min"}
_SIZES = r"(?P<v>(?:the\s+)?(?:" + "|".join(sorted((k for k in _SIZE_ID if not k.startswith("the ")), key=len, reverse=True)) + r"))"
_MY_SIZE = r"(?:your\s+(?:face(?:'s)?\s+|own\s+)?|(?:the\s+)?face(?:'s)?\s+|" + _NAMED + r"(?:'s)\s+)size"


def _size_forms(noun: str):
    return (re.compile(r"(?:set|change|put|switch|turn|make)\s+" + noun + r"\s+(?:up\s+|down\s+|back\s+)?(?:to\s+|at\s+)?" + _SIZES + r"|" + noun + r"\s+(?:to\s+)?" + _SIZES.replace("<v>", "<w>")),
            re.compile(r"(?:raise|increase|turn\s+up|bump\s+up)\s+" + noun + _BY + r"|(?:turn|bump|put)\s+" + noun + r"\s+up" + _BY + r"|make\s+" + noun + r"\s+" + _BIT + r"(?:bigger|larger)"),
            re.compile(r"(?:lower|reduce|decrease|turn\s+down)\s+" + noun + _BY + r"|(?:turn|bring|put)\s+" + noun + r"\s+down" + _BY + r"|make\s+" + noun + r"\s+" + _BIT + r"(?:smaller|tinier)"))


_FACE_SIZE = _size_forms(_MY_SIZE)
_PLAIN_SIZE = _size_forms(r"(?:the\s+)?size")
_BE_SIZE = re.compile(r"(?:make\s+" + _YOU + r"|be|go)\s+(?:a\s+)?(?P<v>small|tiny|medium|big|large|huge|extra[\s-]large|very\s+large)(?:\s+size)?")
_ASK_SIZE = re.compile(r"(?:what(?:'s|\s+is)|tell\s+me)\s+" + _MY_SIZE + r"(?:\s+(?:set\s+to|now|right\s+now))?")
_IT_BIGGER = re.compile(r"(?:make\s+(?:it|this|that)\s+|go\s+|even\s+)?" + _BIT + r"(?P<b>bigger|larger|smaller)(?:\s+(?:please|again|still))?|make\s+(?:it|this|that)\s+(?P<i>small|medium|large)(?:\s+again)?")
_AGAIN_SIZE = re.compile(r"(?:(?:and\s+)?(?:again|once\s+more|one\s+more(?:\s+size)?|(?:a\s+(?:bit|little)\s+)?more))")
_ANSWER_FACE = re.compile(r"(?:(?:i\s+(?:mean|meant)|it's|make)\s+)?(?:" + _YOU + r"|yours|your\s+face|the\s+first(?:\s+one)?|how\s+often\s+(?:you're|your\s+face\s+is|you\s+are)\s+drawn|the\s+drawing)")
_ANSWER_TEXT = re.compile(r"(?:(?:i\s+(?:mean|meant)|it's|make)\s+)?(?:the\s+|my\s+)?(?:text|words|writing|letters|font)(?:\s+size)?|the\s+second(?:\s+one)?")
_ANSWER_SCREEN = re.compile(r"(?:(?:i\s+(?:mean|meant)|it's)\s+)?(?:the\s+|my\s+)?(?:phone(?:'s)?\s+)?(?:screen|display|phone)(?:'s)?(?:\s+(?:refresh\s+)?rate)?|the\s+second(?:\s+one)?")

_SHARPER = re.compile(r"(?:make\s+" + _YOU + r"\s+|look\s+)" + _BIT + r"(?:sharper|crisper|clearer|more\s+detailed)|(?:you|" + _NAMED + r")\s+(?:look|looks)\s+(?:a\s+bit\s+|a\s+little\s+|kind\s+of\s+|really\s+|so\s+)?(?:blurry|fuzzy|pixelated|grainy|soft|jagged)|(?:you're|you\s+are|" + _NAMED + r"(?:'s|\s+is))\s+(?:a\s+bit\s+|a\s+little\s+|kind\s+of\s+|really\s+|so\s+|too\s+)?(?:blurry|fuzzy|pixelated|grainy|jagged)")
_SHARPER_TOO = re.compile(r"(?:higher|better|more)\s+(?:resolution|quality|sharpness|detail)\s+(?:on|for)\s+" + _YOU)
_SOFTER_TOO = re.compile(r"(?:lower|less)\s+(?:resolution|quality|sharpness|detail)\s+(?:on|for)\s+" + _YOU)
_GLOW = re.compile(r"(?:make\s+" + _YOU + r"\s+glow|glow)\s+" + _BIT + r"(?P<a>less|more)|(?P<b>turn\s+down|turn\s+up|lower|raise|reduce|increase|dim)\s+(?:your|the|the\s+face(?:'s)?|" + _NAMED + r"(?:'s)?)\s+glow(?:\s+a\s+(?:bit|little))?|(?:you|" + _NAMED + r")\s+(?:glow|glows)\s+too\s+(?P<c>much|little)")
_HIDE = re.compile(r"hide\s+(?:yourself|the\s+face|your\s+face|" + _NAMED + r")(?:\s+(?:completely|altogether))?")
_FULL_SCREEN = re.compile(r"(?:make\s+" + _YOU + r"\s+|go\s+|be\s+)(?:a\s+)?full[\s-]?screen|fill\s+(?:the|my)\s+(?:whole\s+)?screen")
_SOFTER = re.compile(r"(?:make\s+" + _YOU + r"\s+|look\s+)" + _BIT + r"(?:less\s+(?:sharp|detailed)|softer)")
_SMOOTHER = re.compile(r"(?:make\s+" + _YOU + r"\s+|(?:move|run|look)\s+)" + _BIT + r"(?:smoother|more\s+smoothly|less\s+(?:choppy|jerky|laggy))|(?:you're|you\s+are|you\s+look|" + _NAMED + r"(?:'s|\s+is|\s+looks))\s+(?:a\s+bit\s+|a\s+little\s+|kind\s+of\s+|really\s+|so\s+|too\s+)?(?:choppy|jerky|laggy|stuttery|stuttering|lagging)")
_SLOWER = re.compile(r"(?:move|sway|bounce)\s+(?:around\s+)?" + _BIT + r"(?:slower|more\s+slowly|slowly)(?:\s+(?:please|a\s+bit))?|make\s+" + _YOU + r"\s+(?:move\s+)?" + _BIT + r"(?:slower|more\s+slowly)|(?:you|" + _NAMED + r")\s+(?:move|moves)\s+too\s+(?:fast|quickly)|(?:you're|you\s+are|" + _NAMED + r"(?:'s|\s+is))\s+moving\s+too\s+(?:fast|quickly)")
_FASTER = re.compile(r"(?:move|sway|bounce)\s+(?:around\s+)?" + _BIT + r"(?:faster|quicker|more\s+quickly)(?:\s+(?:please|a\s+bit))?|make\s+" + _YOU + r"\s+(?:move\s+)?" + _BIT + r"(?:faster|quicker)|(?:you|" + _NAMED + r")\s+(?:move|moves)\s+too\s+(?:slow|slowly)|(?:you're|you\s+are|" + _NAMED + r"(?:'s|\s+is))\s+moving\s+too\s+(?:slow|slowly)")
_SPEED_NORMAL = re.compile(r"(?:move|go(?:\s+back)?)\s+(?:at|to)\s+(?:your|its|the)\s+(?:normal|usual|regular)\s+speed(?:\s+again)?")
_SAVER = re.compile(r"(?:(?:turn|switch)\s+(?P<a>on|off)\s+|(?P<e>enable|disable|use|stop)\s+)(?:the\s+)?" + r"(?:(?:face(?:'s)?|animal(?:'s)?|your)\s+battery\s+saver|battery\s+saver\s+(?:for|on)\s+" + _YOU + r")|(?:turn|switch)\s+(?:the\s+)?(?:face(?:'s)?|animal(?:'s)?|your)\s+battery\s+saver\s+(?P<b>on|off)"
                    r"|(?P<s>(?:use|spend|take)\s+(?:less|not\s+so\s+much)\s+(?:of\s+(?:my|the)\s+)?battery\s+(?:on|for|drawing)\s+" + _YOU + r"|make\s+" + _YOU + r"\s+use\s+less\s+battery)")
# "Save battery with the face" (the owner, 2026-12-24). The face has to be named:
# "save battery" alone is the whole phone, and "you" could mean Atlas's listening.
_FACE_OUT = r"(?:(?:the|your)\s+(?:floating\s+)?(?:face|" + "|".join((*_ANIMALS, *_PEOPLE)) + r")|the\s+floating\s+(?:icon|atlas))"
_MY_BATTERY = r"(?:(?:my|the|the\s+phone's|my\s+phone's)\s+)?battery"
_SAVE_ON = re.compile(r"(?:save|conserve|spare)\s+(?:some\s+|more\s+)?" + _MY_BATTERY + r"(?:\s+(?:life|power))?\s+(?:with|on|for|by\s+slowing\s+down)\s+" + _FACE_OUT
                      + r"|" + _FACE_OUT + r"\s+(?:(?:is\s+)?(?:using|uses|takes|taking|costs|costing)(?:\s+up)?\s+(?:too\s+much|so\s+much|a\s+lot\s+of|lots\s+of)(?:\s+of)?|(?:is\s+)?(?:drains|draining|eats|eating|killing|kills)(?:\s+up)?)\s+" + _MY_BATTERY
                      + r"|stop\s+" + _FACE_OUT + r"\s+(?:from\s+)?(?:draining|eating|using(?:\s+up)?|killing)\s+(?:so\s+much\s+|all\s+)?" + _MY_BATTERY
                      + r"|(?:make|let|have)\s+" + _FACE_OUT + r"\s+(?:save|spare|go\s+eas(?:y|ier)\s+on)\s+" + _MY_BATTERY)
_SAVE_OFF = re.compile(r"(?:stop|quit|no\s+more)\s+sav(?:e|ing)\s+" + _MY_BATTERY + r"\s+(?:with|on|for)\s+" + _FACE_OUT
                       + r"|" + _FACE_OUT + r"\s+(?:doesn't|does\s+not)\s+(?:need|have)\s+to\s+save\s+" + _MY_BATTERY)
# "Keep it lively even on low battery" / "let the face rest" (the owner's
# "Balanced", 2026-12-24: the phone's face rests when it is left alone). "It"
# only with the battery named; otherwise the face has to be.
_LOW_BATTERY = (r"(?:(?:even\s+)?(?:when|if|while|once)\s+(?:my|the|the\s+phone's)\s+(?:battery(?:'s|\s+is|\s+gets|\s+runs)?|phone(?:'s|\s+is|\s+gets)?)\s+(?:is\s+|gets\s+|runs\s+)?(?:low|getting\s+low|running\s+low|almost\s+(?:dead|empty)|warm|hot)"
                r"|even\s+(?:on|at|with|in)\s+(?:a\s+)?(?:low\s+battery|battery\s+saver)|(?:no\s+matter|whatever)\s+(?:what\s+)?(?:the|my)\s+battery(?:\s+(?:is|says|does))?|on\s+(?:a\s+)?low\s+battery)")
_SELF_OUT = r"(?:" + _FACE_OUT + r"|yourself)"
_ALWAYS = r"(?:all\s+the\s+time|always|the\s+whole\s+time|when\s+i(?:'m|\s+am)\s+(?:away|not\s+(?:here|using\s+(?:it|you)))|when\s+i\s+leave\s+(?:it|you)\s+alone)"
_KEEP_LIVELY = re.compile(r"(?:always\s+)?keep\s+" + _SELF_OUT + r"\s+(?:fully\s+)?(?:lively|livelier|moving|awake)(?:\s+" + _ALWAYS + r")?(?:\s+" + _LOW_BATTERY + r")?"
                          + r"|(?:keep\s+(?:it|moving)|stay)\s+(?:fully\s+)?(?:lively\s+|moving\s+|awake\s+)?" + _LOW_BATTERY
                          + r"|stay\s+lively(?:\s+" + _ALWAYS + r")?"
                          + r"|(?:don't|do\s+not|never|stop)\s+(?:let(?:ting)?\s+" + _FACE_OUT + r"\s+rest|(?:slow(?:ing)?\s+(?:" + _FACE_OUT + r"\s+)?down|eas(?:e|ing)\s+off|rest(?:ing)?)\s+to\s+save\s+" + _MY_BATTERY + r"|(?:eas(?:e|ing)\s+off|slow(?:ing)?\s+down)\s+" + _LOW_BATTERY + r")"
                          + r"|" + _FACE_OUT + r"\s+(?:doesn't|does\s+not)\s+(?:need|have)\s+to\s+rest")
_LET_REST = re.compile(r"(?:let|have)\s+" + _FACE_OUT + r"\s+(?:rest|ease\s+off)(?:\s+(?:again|" + _ALWAYS + r"|" + _LOW_BATTERY + r"|to\s+save\s+" + _MY_BATTERY + r"))?"
                       + r"|(?:" + _FACE_OUT + r"|you)\s+(?:can|may)\s+(?:rest|ease\s+off)(?:\s+again)?\s+(?:to\s+save\s+" + _MY_BATTERY + r"|" + _ALWAYS + r"|" + _LOW_BATTERY + r")"
                       + r"|" + _FACE_OUT + r"\s+(?:can|may)\s+(?:rest|ease\s+off)(?:\s+again)?"
                       + r"|(?:stop\s+keeping|don't\s+keep|do\s+not\s+keep)\s+" + _SELF_OUT + r"\s+(?:so\s+)?lively(?:\s+(?:" + _ALWAYS + r"|" + _LOW_BATTERY + r"))?"
                       + r"|(?:balance|go\s+back\s+to\s+balancing)\s+" + _MY_BATTERY + r"\s+(?:with|for|on)\s+" + _FACE_OUT)
_AUTO_OFF = re.compile(r"(?:turn|switch)\s+off\s+(?:the\s+)?(?:face(?:'s)?\s+)?auto(?:matic)?[\s-]?adjust(?:ment)?|(?:turn|switch)\s+(?:the\s+)?auto(?:matic)?[\s-]?adjust(?:ment)?\s+off|(?:stop|quit|don't)\s+(?:adjust(?:ing)?|chang(?:e|ing))\s+(?:your\s+|the\s+face(?:'s)?\s+|the\s+)?(?:own\s+)?(?:sharpness|quality|frame\s?rate|sharpness\s+and\s+frame\s?rate)(?:\s+(?:by\s+yourself|by\s+itself|automatically|on\s+your\s+own))?")
_AUTO_ON = re.compile(r"(?:pick|choose|adjust|manage)\s+your\s+(?:own\s+)?(?:sharpness|quality|frame\s?rate|sharpness\s+and\s+frame\s?rate)(?:\s+(?:yourself|automatically|for\s+me|on\s+your\s+own))?")

# --- faces ----------------------------------------------------------------
_FACE_BE = re.compile(r"(?:be|become|turn\s+into|change\s+into|transform\s+into|morph\s+into|(?:go\s+)?back\s+to\s+being|i\s+want\s+you\s+to\s+be|switch\s+(?:yourself\s+)?(?:back\s+)?to\s+being)\s+(?:the\s+|a\s+|an\s+|my\s+)?(?P<x>[a-z][a-z' -]{1,30}?)(?:\s+(?:again|now|instead|face|for\s+(?:a\s+while|now)))?")
_FACE_NEXT = re.compile(r"(?:(?:show\s+me\s+|try\s+|use\s+|give\s+me\s+|go\s+to\s+|switch\s+to\s+|change\s+to\s+)?(?:the\s+)?next\s+(?:face|animal|character|avatar)|(?:show\s+me\s+|try\s+|use\s+|give\s+me\s+|i\s+want\s+|switch\s+to\s+|change\s+to\s+|pick\s+)?(?:another|a\s+different|a\s+new|different)\s+(?:face|animal|character|avatar))")
_FACE_PREV = re.compile(r"(?:(?:show\s+me\s+|try\s+|use\s+|go\s+(?:back\s+)?to\s+|switch\s+(?:back\s+)?to\s+)?(?:the\s+)?previous\s+(?:face|animal|character|avatar))")
_FACE_ANY = re.compile(r"(?:(?:show\s+me\s+|try\s+|use\s+|give\s+me\s+|switch\s+to\s+|change\s+to\s+|pick\s+|choose\s+)?(?:a\s+)?random\s+(?:face|animal|character|avatar)|surprise\s+me\s+with\s+(?:a|an(?:other)?|a\s+new)\s+(?:face|animal|character|avatar)|(?:you\s+)?(?:pick|choose)\s+(?:a|your\s+own|your)\s+(?:face|animal|character))")

# --- colors ---------------------------------------------------------------
#: word -> (family, step or None). Step None keeps the state's own shade.
COLORS = {
    "blue": ("azure", None), "azure": ("azure", None), "sky blue": ("ice", None), "light blue": ("ice", 5), "ice": ("ice", None),
    "ice blue": ("ice", None), "cyan": ("ice", None), "teal": ("ice", 2), "turquoise": ("ice", None), "aqua": ("ice", None),
    "navy": ("azure", 2), "navy blue": ("azure", 2), "indigo": ("indigo", None), "purple": ("violet", None), "violet": ("violet", None),
    "lavender": ("violet", 5), "lilac": ("violet", 5), "pink": ("magenta", None), "hot pink": ("magenta", 4), "magenta": ("magenta", None),
    "red": ("rose", None), "rose": ("rose", None), "crimson": ("rose", 3), "orange": ("ember", None), "ember": ("ember", None),
    "peach": ("ember", 5), "coral": ("ember", 4), "yellow": ("amber", None), "gold": ("amber", None), "golden": ("amber", None),
    "amber": ("amber", None), "green": ("verdant", None), "emerald": ("verdant", 3), "mint": ("verdant", 5), "verdant": ("verdant", None),
    "lime": ("verdant", 4), "white": ("neutral", 5), "gray": ("neutral", None), "grey": ("neutral", None), "silver": ("neutral", 4),
}
_FAMILY_WORD = {"ice": "light blue", "azure": "blue", "indigo": "indigo", "violet": "purple", "magenta": "pink", "rose": "red",
                "ember": "orange", "amber": "gold", "verdant": "green", "neutral": "gray"}
_SHADE_WORD = {1: "very dark ", 2: "dark ", 3: "", 4: "bright ", 5: "pale "}
_SHADES = {"very dark": 1, "darkest": 1, "dark": 2, "deep": 2, "deeper": 2, "darker": 2, "bright": 4, "brighter": 4, "light": 5, "lighter": 5,
           "pale": 5, "soft": 5, "pastel": 5, "very light": 5}
#: The calm states, with what they are called in an answer.
CALM = (("idle", "resting"), ("listening", "listening"), ("thinking", "thinking"), ("speaking", "talking"))
_STATE_SAID = {**dict(CALM), "standby": "asleep", "approval": "waiting for your yes", "error": "telling you something went wrong", "banked": "keeping quiet"}
_STATE_WORDS = (
    ("approval", r"approvals?|waiting(?:\s+(?:for\s+(?:me|my\s+(?:yes|answer|approval))|on\s+me))?|(?:need|needs|asking\s+for)\s+(?:me|my\s+(?:yes|approval))"),
    ("error", r"errors?|(?:something|anything)\s+(?:goes\s+wrong|went\s+wrong|breaks|fails)|an\s+error"),
    ("standby", r"asleep|sleeping|sleep|dozing|napping|on\s+standby|standby|in\s+standby|you\s+(?:sleep|doze|nap)"),
    ("listening", r"listening|listen|i(?:'m|\s+am)?\s+(?:talk|talking|speak|speaking)|hearing\s+me"),
    ("thinking", r"thinking|think|working|work|busy"),
    ("speaking", r"speaking|speak|talking|talk|answering|answer"),
    ("idle", r"idle|resting|rest|at\s+rest|waiting\s+around|doing\s+nothing|nothing\s+is\s+happening|not\s+doing\s+anything|quiet"),
)
_STATE = r"(?P<st>" + "|".join(p for _k, p in _STATE_WORDS) + r")"
_WHEN = r"(?:\s+(?:when(?:ever)?|while|as)\s+(?:(?:you(?:'re|\s+are)?|it(?:'s|\s+is)?|there(?:'s|\s+is)|" + _NAMED + r"(?:'s|\s+is)?)\s+)?" + _STATE + r")"
_WHAT_COLOR = r"(?:(?:the|your|my|its|" + _NAMED + r"(?:'s)?)\s+)?"
_COLOR_X = r"(?:(?:to|into|be|a|an|in)\s+)*(?P<x>[a-z][a-z' -]{1,28}?)"
_COLOR = tuple(re.compile(p) for p in (
    # "make your listening color green", "change the color to purple", "set your thinking color to dark blue"
    r"(?:make|turn|change|set|switch)\s+" + _WHAT_COLOR + r"(?:" + _STATE + r"\s+)?(?:colou?rs?|glow|pattern)\s+" + _COLOR_X,
    # "set the color for speaking to orange"
    r"(?:make|turn|change|set|switch)\s+" + _WHAT_COLOR + r"(?:colou?rs?|pattern)\s+(?:for|of)\s+" + _STATE + r"\s+" + _COLOR_X,
    # "... color when you're listening to green" / "... color green when you're listening"
    r"(?:make|turn|change|set|switch)\s+" + _WHAT_COLOR + r"(?:colou?rs?|glow)\s+" + _COLOR_X + _WHEN,
    r"(?:make|turn|change|set|switch)\s+" + _WHAT_COLOR + r"(?:colou?rs?|glow)" + _WHEN + r"\s+" + _COLOR_X,
    # "be green when you're listening", "turn blue when you think", "glow purple while you talk"
    r"(?:be|turn|glow|go|shine|look|make\s+" + _YOU + r"(?:\s+(?:turn|glow|be|look))?)\s+" + _COLOR_X + _WHEN,
    # "glow purple", "make your orb purple"
    r"(?:glow|shine)\s+" + _COLOR_X,
    # "make the owl purple", "turn yourself green"
    r"(?:make|turn|paint|colou?r)\s+" + _YOU + r"\s+(?:(?:turn|glow|be|look)\s+)?" + _COLOR_X,
    r"(?:make|turn|paint|colou?r)\s+" + _YOU + r"\s+(?:(?:turn|glow|be|look)\s+)?" + _COLOR_X + _WHEN,
    r"(?:make|turn|change)\s+(?:the\s+|your\s+)?(?:orb|glow|light)\s+" + _COLOR_X,
))
_COLOR_STEP = re.compile(
    r"(?:make\s+" + _WHAT_COLOR + r"(?:" + _STATE + r"\s+)?(?:colou?rs?|glow|orb)\s+|(?:be|glow|make\s+" + _YOU + r"(?:\s+glow)?)\s+)"
    + _BIT + r"(?P<d>darker|lighter|brighter|paler|dimmer|deeper)(?:\s+(?:colou?rs?|shade))?" + _WHEN.replace("?P<st>", "?P<st2>") + r"?")
_COLOR_RESET = re.compile(
    r"(?:(?:go|change|switch|put\s+(?:it|them))\s+back\s+to|use|reset(?:\s+to)?|restore|bring\s+back)\s+(?:your|the|all\s+(?:the|your))\s+(?:own\s+|usual\s+|normal\s+|original\s+|default\s+|old\s+|regular\s+|face(?:'s)?\s+|animal(?:'s)?\s+)*(?:"
    + _STATE + r"\s+)?colou?rs?(?:\s+(?:again|back\s+to\s+normal))?|(?:put|set)\s+(?:your|the)\s+(?:" + _STATE.replace("?P<st>", "?P<st2>") + r"\s+)?colou?rs?\s+back(?:\s+to\s+(?:normal|how\s+they\s+were|the\s+default))?")
#: The patterns a sentence may name: all but Strobe and Flicker, whose speed is
#: a matter of safety and is set where the limits show.
PATTERNS = {"solid": "solid", "steady": "solid", "plain": "solid", "breathing": "breathe", "breathe": "breathe", "pulsing": "pulse", "pulse": "pulse",
            "rainbow": "rainbow", "rainbow colors": "rainbow", "rainbow colored": "rainbow", "sweep": "sweep", "comet": "comet",
            "gradient": "gradient", "color cycle": "cycle"}
_PATTERN_SAID = {"solid": "steady", "breathe": "breathing", "pulse": "pulsing", "rainbow": "a rainbow", "sweep": "a slow sweep of colors",
                 "comet": "a comet", "gradient": "a slow gradient", "cycle": "a cycle of colors", "reactive": "moving with my voice",
                 "flicker": "flickering", "strobe": "flashing", "temperature": "cool to warm"}
_NO_PATTERN = ("strobe", "strobing", "flicker", "flickering", "flashing", "flash")

# --- questions ------------------------------------------------------------
_IS = r"(?:what(?:'s|\s+is|\s+are)|which\s+is|tell\s+me|show\s+me|how(?:'s|\s+is)|check)\s+"
_TAIL = r"(?:\s+(?:set\s+to|set\s+at|set|on|at|right\s+now|now|currently|at\s+the\s+moment|using|setting))*"
_ASK_NAMED = tuple(re.compile(p) for p in (
    _IS + r"(?:your|the|my|its|" + _NAMED + r"(?:'s)?)\s+(?P<x>.+?)" + _TAIL,
    r"(?:what|which)\s+(?P<x>.+?)\s+(?:setting\s+)?(?:are\s+you|is\s+" + _NAMED + r"|do\s+you\s+have|is\s+on|is\s+set)" + _TAIL,
    r"(?:is|are|do\s+you\s+have)\s+(?:your\s+|the\s+|my\s+)?(?P<x>.+?)\s+(?:turned\s+|switched\s+)?(?:on|off|enabled|disabled)" + _TAIL,
    r"what(?:'s|\s+is)\s+(?P<x>.+?)\s+(?:set\s+(?:to|at)|on|at)(?:\s+(?:right\s+)?now)?",
    r"(?:what|which)\s+(?:are\s+)?(?:the\s+)?(?:choices|options)\s+(?:do\s+i\s+have\s+|are\s+there\s+)?(?:for|of)\s+(?:your\s+|the\s+)?(?P<x>.+)",
    r"what\s+can\s+(?:i\s+(?:set|change)\s+)?(?:your\s+|the\s+)?(?P<x>.+?)\s+(?:be|to)(?:\s+set\s+to)?",
))
_ASKS = tuple((a, re.compile(p)) for a, p in (
    ("movement", r"(?:how\s+much|do)\s+(?:do\s+)?(?:you|does\s+" + _NAMED + r")\s+move(?:\s+(?:around|right\s+now|now|a\s+lot|much))?|how\s+(?:lively|gentle|much\s+movement)\s+(?:are\s+you|is\s+it)(?:\s+set\s+to)?|are\s+you\s+(?:on\s+)?(?:full|gentle)(?:\s+(?:or\s+(?:full|gentle)|movement))?"),
    ("still", r"is\s+" + _NAMED + r"\s+(?:being\s+)?(?:kept\s+)?still|are\s+you\s+(?:being\s+kept\s+|kept\s+|keeping\s+|staying\s+|set\s+to\s+(?:stay|keep)\s+)still|why\s+(?:aren't\s+you|are\s+you\s+not)\s+moving|why\s+(?:isn't|is)\s+" + _NAMED + r"\s+(?:not\s+)?moving"),
    ("sleepy", r"do\s+you\s+(?:doze|nap|sleep|fall\s+asleep)(?:\s+(?:at\s+night|in\s+(?:my\s+)?quiet\s+hours))?|why\s+are\s+you\s+(?:asleep|sleeping|dozing)"),
    ("nods", r"do\s+you\s+nod(?:\s+(?:at\s+me|when\s+i\s+(?:talk|speak)))?"),
    ("tricks", r"do\s+you\s+(?:do|know)\s+(?:any\s+)?tricks|what\s+tricks\s+(?:can\s+you\s+do|do\s+you\s+(?:know|have|do))|what\s+tricks\s+can\s+" + _NAMED + r"\s+do"),
    ("roam", r"(?:can|do|will)\s+you\s+(?:walk\s+around|roam|leave\s+your\s+spot|wander(?:\s+(?:off|around))?)(?:\s+(?:the\s+app|the\s+screen|my\s+screen))?"),
    ("hang", r"are\s+you\s+(?:hanging\s+out|on\s+my\s+screen)(?:\s+(?:on\s+my\s+screen|right\s+now|now))?|do\s+you\s+hang\s+out(?:\s+on\s+my\s+screen)?"),
    ("helpers", r"how\s+many\s+(?:little\s+)?helpers(?:\s+(?:are\s+there|do\s+you\s+have|are\s+(?:showing|on)|can\s+you\s+have))?|do\s+you\s+have\s+(?:any\s+)?helpers"),
    ("orb", r"are\s+you\s+holding\s+(?:an|your|the)\s+orb|do\s+you\s+have\s+(?:an|your)\s+orb"),
    ("holidays", r"(?:what|which)\s+holidays\s+do\s+you\s+(?:celebrate|dress\s+up\s+for|know|have)|do\s+you\s+(?:celebrate|dress\s+up\s+for)\s+(?:the\s+)?holidays"),
    ("item", r"what(?:'s|\s+is|\s+are)\s+(?:you|" + _NAMED + r")\s+wearing(?:\s+(?:right\s+now|now|today|at\s+the\s+moment))?"),
    ("wear", r"what\s+(?:can|could)\s+(?:you|" + _NAMED + r")\s+(?:wear|put\s+on|dress\s+up\s+in)|what\s+(?:outfits|clothes|hats|costumes|things\s+to\s+wear)\s+(?:do\s+you\s+have|can\s+you\s+wear|are\s+there)|what(?:'s|\s+is)\s+in\s+your\s+(?:wardrobe|closet)"),
    ("places", r"where\s+(?:can|could)\s+(?:you|" + _NAMED + r")\s+go|what\s+(?:places|backgrounds|scenes)\s+(?:do\s+you\s+have|can\s+you\s+(?:go(?:\s+to)?|visit|use)|are\s+there)|(?:what|which)\s+(?:place|background|scene)\s+(?:is\s+(?:this|that|it)|are\s+you\s+(?:in|at))|where\s+are\s+you\s+(?:sitting|standing|floating|hovering)"),
    ("face", r"(?:who|what|which\s+(?:animal|character|one))\s+are\s+you\s+(?:right\s+now|now|today|at\s+the\s+moment|being)|which\s+(?:animal|character)\s+are\s+you|(?:which|what)\s+(?:face|animal|character)\s+is\s+(?:this|that|it)"),
    ("skins", r"what\s+skin\s+(?:tones?|colou?rs?)\s+(?:do\s+you\s+have|can\s+you\s+(?:have|be|use)|are\s+there|are\s+you\s+using)|what(?:'s|\s+is)\s+your\s+skin\s+(?:tone|colou?r)"),
    ("colors", r"what\s+colou?rs?\s+(?:are\s+you(?:\s+using)?|do\s+you\s+(?:use|have)|can\s+you\s+be|can\s+(?:you|your\s+orb)\s+glow)(?:\s+(?:right\s+now|now))?|what\s+are\s+your\s+colou?rs|what\s+do\s+your\s+colou?rs\s+mean"),
    ("size", r"how\s+(?:big|large|small)\s+(?:are\s+you|is\s+" + _NAMED + r")(?:\s+set\s+to)?|what\s+size\s+(?:are\s+you|is\s+" + _NAMED + r")"),
    ("sharpness", r"how\s+(?:sharp|detailed)\s+(?:are\s+you|is\s+" + _NAMED + r")(?:\s+set\s+to)?"),
    ("frame_rate", r"(?:what|which|how\s+many)\s+(?:fps|frames?\s?rate|frames(?:\s+(?:a|per)\s+second)?|refresh\s+rate)\s+(?:are\s+you|is\s+" + _NAMED + r")(?:\s+(?:running|drawing|drawn|set|going|moving))?(?:\s+(?:at|to))?|how\s+smooth(?:ly)?\s+(?:are\s+you|is\s+" + _NAMED + r")(?:\s+(?:running|moving))?"),
    ("speed", r"how\s+(?:fast|slow|slowly|quickly)\s+(?:are\s+you\s+moving|do\s+you\s+move|does\s+" + _NAMED + r"\s+move|is\s+" + _NAMED + r"(?:\s+moving)?)"),
    ("follow", r"(?:are\s+you|do\s+you|does\s+(?:your|the)\s+(?:outfit|background|place|look|face)|is\s+(?:your|the)\s+(?:outfit|background|place|look|face)|are\s+your\s+clothes)\s+(?:still\s+|set\s+to\s+)?"
               r"(?:follow(?:ing)?|match(?:ing)?|(?:dress(?:ed|ing)?(?:\s+up)?|chang(?:e|ing)|go(?:ing)?)\s+(?:for|with|by))\s+(?:the\s+|my\s+)?(?:(?:time\s+of\s+day|day|hour)(?:\s+and\s+(?:the\s+)?weather)?|weather(?:\s+and\s+(?:the\s+)?(?:time\s+of\s+day|day))?)(?:\s+(?:now|right\s+now))?"),
    ("rest", r"(?:do\s+you|does\s+" + _FACE_OUT + r")\s+(?:rest|ease\s+off|slow\s+down)(?:\s+to\s+save\s+" + _MY_BATTERY + r"|\s+" + _LOW_BATTERY + r")|(?:how|what)\s+(?:do\s+you|does\s+" + _FACE_OUT + r")\s+(?:do\s+to\s+)?save\s+" + _MY_BATTERY + r"|why\s+(?:are\s+you|is\s+" + _FACE_OUT + r")\s+(?:moving\s+(?:less|slower|so\s+little)|resting|barely\s+moving)|(?:are\s+you|is\s+" + _FACE_OUT + r")\s+(?:being\s+)?kept\s+lively"),
    ("saver", r"is\s+(?:the\s+face(?:'s)?|your)\s+battery\s+saver\s+on"),
    ("summary", r"what\s+(?:are|is)\s+(?:all\s+)?(?:your|the)\s+(?:face|look|appearance|animal)(?:\s+studio)?\s+(?:settings|options|setup)(?:\s+(?:set\s+to|right\s+now|now))?|(?:show|tell|read|give)\s+(?:me\s+)?(?:all\s+)?(?:your|the)\s+(?:face|look|appearance|animal)(?:\s+studio)?\s+(?:settings|options|setup)|how\s+(?:is|are)\s+(?:your|the)\s+face(?:\s+settings)?\s+set(?:\s+up)?|how\s+are\s+you\s+set\s+up\s+to\s+look"),
    ("can", r"what\s+(?:else\s+)?can\s+i\s+(?:change|adjust|customi[sz]e|do)\s+(?:about|on|with|in|for)\s+(?!(?<=do\swith\s)you$)(?:(?:the\s+)?face\s+studio|your\s+(?:face|look|looks|appearance)|(?:how\s+you\s+look)|the\s+face|(?:the\s+)?animal|you(?:r\s+face)?)|what(?:'s|\s+is)\s+in\s+the\s+face\s+studio|how\s+(?:can|do)\s+i\s+(?:change|customi[sz]e)\s+(?:your\s+(?:face|look|looks|appearance)|how\s+you\s+look)|what\s+(?:face|look)\s+(?:settings|options)\s+(?:do\s+you\s+have|are\s+there|can\s+i\s+change)"),
))
_ASK_CAN = re.compile(r"what\s+(?:else\s+)?(?:can\s+i\s+(?:change|adjust|customi[sz]e|do)|(?:can|could)\s+be\s+(?:changed|adjusted|customi[sz]ed|done))"
                      r"\s+(?:about|on|with|for|in)\s+(?:the\s+|my\s+|your\s+)?(?P<x>" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")")
_ASK_COLOR = re.compile(r"what\s+colou?r\s+(?:are\s+you|do\s+you\s+(?:turn|go|glow)|is\s+(?:your\s+orb|" + _NAMED + r"))" + _WHEN + r"|what(?:'s|\s+is)\s+your\s+" + _STATE.replace("?P<st>", "?P<st2>") + r"\s+colou?r")
_ASK_FACE_COLOR = re.compile(r"what\s+colou?rs?\s+(?:is|are|does)\s+(?:the\s+|your\s+)?(?P<x>" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")(?:\s+(?:wear|use|have))?(?:\s+(?:right\s+now|now))?")
_ASK_STATE_IS = re.compile(r"what\s+does\s+(?P<x>[a-z ]{2,20}?)\s+mean(?:\s+on\s+" + _YOU + r")")


def _extras():
    import jarvis_face_extras as FE
    return FE


def _animal():
    import jarvis_animal as AN
    return AN


def _registry():
    import jarvis_settings_registry as R
    return R


def clean(sentence, asking: bool = False) -> str:
    """Lower case, one space, no greeting, thanks or full stop. `asking` keeps
    "can you" and the like: "can you leave your spot?" may be a question."""
    s = " ".join(str(sentence or "").lower().replace("\u2019", "'").split()).strip(" .!?,")
    if asking:
        return re.sub(r"^(?:(?:hey\s+)?atlas,?|ok(?:ay)?,?|so|and|um+,?|uh+,?)\s+", "", s)
    s = re.sub(r"^(?:(?:um+,?|uh+,?|please|can\s+you|could\s+you|would\s+you|will\s+you|hey\s+atlas,?|ok(?:ay)?,?|atlas,?|just|now|i\s+want\s+you\s+to|i'd\s+like\s+you\s+to|try\s+to)\s+)+", "", s)
    s = re.sub(r"(?:,?\s+(?:please|thanks|thank\s+you|for\s+me|atlas|ok(?:ay)?|will\s+you|would\s+you))+$", "", s)
    return s.strip(" .!?,")


def _state(words: str) -> str:
    return next((k for k, p in _STATE_WORDS if re.fullmatch(p, words or "")), "")


def _color(words: str) -> Optional[tuple]:
    """(family, step or None) for "dark purple", or None."""
    w = " ".join(words.split())
    if w in COLORS:
        return COLORS[w]
    for shade, step in sorted(_SHADES.items(), key=lambda kv: -len(kv[0])):
        if w.startswith(shade + " ") and w[len(shade) + 1:] in COLORS:
            return COLORS[w[len(shade) + 1:]][0], step
    return None


# --------------------------------------------------------------------------
#   A sentence
# --------------------------------------------------------------------------

#: Something SAID ABOUT an animal or a person ("my cat is too small", "hide the cat"), which may
#: be a real one. A change asked for ("make the cat livelier") is not one of these.
_ABOUT_ONE = re.compile(
    r"(?:(?P<my>my)\s+|(?:the|your)\s+)?(?P<x>" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")"
    r"(?:'s\b|\s+(?:is|looks?|moves?|bounces?|sways?|fidgets?|glows?|hardly|barely|never|doesn't|does|don't|do|really)\b).*"
    r"|hide\s+(?:(?P<my2>my)\s+|(?:the|your)\s+)?(?P<x2>" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")\b.*")
_REAL = frozenset(("red panda", "panda", "pygmy owl", "owl", "sea otter", "otter", "monkey", "cat", "penguin", "axolotl"))


def _about_another(s: str) -> bool:
    """Is this about an animal or person that is not the face on show? Then it is not about the
    face at all: "my cat is too small" is somebody's cat."""
    m = _ABOUT_ONE.fullmatch(s)
    if not m:
        return False
    who = m["x"] or m["x2"]
    if (m["my"] or m["my2"]) and who in _REAL:
        return True
    shown = str(_extras().shown_face() or "").lower()
    return bool(shown) and not shown.replace("_", "").endswith(who.replace(" ", ""))


def hear(sentence: str, said: str = "") -> Optional[tuple]:
    """(intent name, its fields) for a sentence about the face, or None. Whole
    sentences only. The names are jarvis_quick's own (face_extra,
    animal_switch, animal_device, settings_choice) and two of this module's:
    face_color (a change to the saved colors) and face_tell (words only).
    `said` is what Atlas said just before: "make it bigger" is about that."""
    s = clean(sentence)
    if not s or len(s) > 140:
        return None
    if re.match(r"\s*(?:can|could)\s+you\s+be\s", str(sentence).lower()) and str(sentence).rstrip().endswith("?"):
        return None   # "Can you be a monkey?" asks what there is (jarvis_self_catalogue)
    try:
        if _about_another(s):
            return None
        return _named_for(s, _music(s, str(said or "")) or _music(clean(sentence, asking=True), "") or _change(s) or _question(s)
                          or _question(clean(sentence, asking=True)) or _plain(s, str(said or "")))
    except ImportError:
        return None


def _mentioned(s: str) -> str:
    """The id of the animal or character `s` names, or "". "My cat" and the
    like may be a real one, so it does not count."""
    for m in re.finditer(r"\b(?:(?P<my>my)\s+)?(?P<x>" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")\b", s):
        if not (m["my"] and m["x"] in _REAL):
            return _named_face(m["x"])
    return ""


#: What is asked about one face rather than the one on show.
_ABOUT_A_FACE = ("item", "movement", "colors", "wear", "can", "places", "move_least", "move_most")


def _named_for(s: str, got: Optional[tuple]) -> Optional[tuple]:
    """`got`, said about the face the sentence named: each face keeps its own
    clothes, colors and movement, so the name is not dropped."""
    fid = _mentioned(s) if got else ""
    if not fid:
        return got
    name, f = got
    other = fid != _extras().shown_face()
    if name == "face_color" and other:
        return name, {**f, "face": fid}
    if name == "face_extra" and other and set(f["body"]) <= set(_extras().PER_FACE):
        return name, {"body": {**f["body"], "for": fid}}
    if name == "face_tell" and f.get("topic") in _ABOUT_A_FACE and not f.get("face"):
        return name, {**f, "face": fid}
    return got


def _where(words: str) -> str:
    """"on my phone" as jarvis_face_extras says it: "pc", "phone", "both" or ""."""
    w = words or ""
    return "phone" if "phone" in w else "pc" if re.search(r"pc|computer|desktop|laptop", w) else "both" if w else ""


def _music(s: str, said: str) -> Optional[tuple]:
    """A sentence about moving to music, or None."""
    FE = _extras()
    m = _MUSIC_BOTH.fullmatch(s)
    if m and "music" in said:                      # right after the answer that offers it
        return "face_extra", {"body": {"music": [not m["off"], _where(m["one"] or "both")]}}
    m = _MUSIC_OFF.fullmatch(s)
    if m:
        return "face_extra", {"body": {"music": [False, _where(m["where"])]}}
    if _MUSIC_FREE.fullmatch(s):
        return "face_extra", {"body": {"music_do": "atlas"}}
    m = _MUSIC_ON.fullmatch(s)
    if m:
        where, do = _where(m["where"]), next((k for k in ("dance", "tap", "play") if m[k]), "")
        # "Dance to my music" while it is off asks for it on, not for dancing and nothing else.
        if do == "dance" and FE.options()["music_do"] in ("atlas", "dance") and not re.search(r"\b(?:only|just|always|instead)\b", s) and (
                "again" in s or not all(FE.options()["music_" + d] for d in (("pc", "phone") if where == "both" else (where or FE.device() or "pc",)))):
            do = ""
        return "face_extra", {"body": {"music": [True, where, do]}}
    steps = [c[0] for c in FE._BY_ID["music_late"].choices]
    for p, by in ((_MUSIC_EARLY, 1), (_MUSIC_LATE, -1)):
        if p.fullmatch(s):
            at = steps.index(FE.options()["music_late"]) + by
            return ("face_extra", {"body": {"music_late": steps[at]}}) if 0 <= at < len(steps) else ("face_tell", {"topic": "music_latest" if by > 0 else "music_earliest"})
    for p, topic in ((_ASK_DANCE, "music_dance"), (_ASK_MUSIC_NOT, "music_not"), (_ASK_MUSIC_WHY, "music_why"), (_ASK_MUSIC_HEAR, "music_hear"), (_ASK_MUSIC_IS, "music")):
        if p.fullmatch(s):
            return "face_tell", {"topic": topic}
    return None


def _change(s: str) -> Optional[tuple]:
    FE = _extras()
    if _LESS.fullmatch(s) or _MORE.fullmatch(s):  # (a named face keeps its own movement)
        less = bool(_LESS.fullmatch(s))
        now = FE.options(_mentioned(s) or None)["movement"]
        if now == ("gentle" if less else "full"):
            return "face_tell", {"topic": "move_least" if less else "move_most"}
        return "face_extra", {"body": {"movement": "gentle" if less else "full"}}
    if _STILL.fullmatch(s):
        return "animal_switch", {"key": "still", "on": True}
    if _UNSTILL.fullmatch(s):
        return "animal_switch", {"key": "still", "on": False}
    for key, on, p in _SWITCH_SAID:
        if p.fullmatch(s):
            return "animal_switch", {"key": key, "on": on}
    for key, value, p in _EXTRA_SAID:
        if p.fullmatch(s):
            return "face_extra", {"body": {key: value}}
    n = int(FE.options()["helpers"])
    if _HELPER_MORE.fullmatch(s):
        return ("face_extra", {"body": {"helpers": str(n + 1)}}) if n < 3 else ("face_tell", {"topic": "helpers_most"})
    if _HELPER_LESS.fullmatch(s):
        return ("face_extra", {"body": {"helpers": str(n - 1)}}) if n else ("face_tell", {"topic": "helpers_least"})
    if _HELPER_NONE.fullmatch(s):
        return "face_extra", {"body": {"helpers": "0"}}
    if _HELPER_BACK.fullmatch(s):
        return "face_extra", {"body": {"helpers": "1"}} if n == 0 else {"body": {"helpers": str(n)}}
    if _WEAR_NEXT.fullmatch(s):
        ids = [i for i in FE.WEAR if i not in ("none", "atlas")]
        cur = FE.options()["item"]
        return "face_extra", {"body": {"item": ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]}}
    if _PLACE_NEXT.fullmatch(s):
        return "face_extra", {"body": {"place": "next"}}
    got = _device(s)
    if got:
        return "animal_device", {"change": got}
    return _face(s) or _colors(s)


def _rate_of(s: str, forms) -> Optional[tuple]:
    """What a sentence about a rate wants: ("frame_rate:60",), ("smoother",),
    ("auto",), or ("",) for a rate there is none of; None when it is not one."""
    to, up, down = forms
    if up.fullmatch(s):
        return ("smoother",)
    if down.fullmatch(s):
        return ("less_smooth",)
    m = to.fullmatch(s)
    if not m:
        return None
    word = " ".join((m["v"] or m["w"] or m["x"] or m["y"] or "").split())
    v = _PLAIN_VALUE.get(word)
    if v is None:
        return ("",) if re.fullmatch(r"\d{1,3}", word) else None
    return ("auto" if v == "auto" else f"frame_rate:{v}",)


def _size_of(s: str, forms) -> str:
    """"bigger", "smaller" or "size:large" for a sentence about a size, or ""."""
    to, up, down = forms
    if up.fullmatch(s):
        return "bigger"
    if down.fullmatch(s):
        return "smaller"
    m = to.fullmatch(s)
    return "size:" + _SIZE_ID[(m["v"] or m["w"]).strip()] if m else ""


def _rate(change: str) -> tuple:
    return ("animal_device", {"change": change}) if change else ("face_tell", {"topic": "rate_choices"})


def _text_to(change: str) -> tuple:
    """The same size change for the words on the screen, each app's Text size."""
    v = {"bigger": "bigger", "smaller": "smaller", "size:small": "90", "size:medium": "100", "size:large": "120", "size:extra_large": "130",
         "size:max": "150", "size:min": "90"}[change]
    return "app_setting", {"key": "text_size", "value": v}


def _plain(s: str, said: str) -> Optional[tuple]:
    """A size or a frame rate with no face named. `said` is what Atlas said
    just before; what is asked back is answered here too."""
    asked = re.search(r"Do you mean my face or the text\? I'll make it (?:the )?(?P<c>[a-z ]+?) once", said)
    if asked:
        change = {"bigger": "bigger", "smaller": "smaller"}.get(asked["c"]) or "size:" + _SIZE_ID.get(asked["c"], "large")
        if _ANSWER_FACE.fullmatch(s):
            return "animal_device", {"change": change}
        if _ANSWER_TEXT.fullmatch(s):
            return _text_to(change)
    asked = re.search(r"or the screen's refresh rate\? I'll make it (?P<c>[a-z0-9]+) once", said)
    if asked:
        if _ANSWER_FACE.fullmatch(s):
            c = asked["c"]
            return _rate({"higher": "smoother", "lower": "less_smooth", "auto": "auto"}.get(c) or f"frame_rate:{c}")
        if _ANSWER_SCREEN.fullmatch(s):
            return "face_tell", {"topic": "screen_rate"}
    if not _OTHER_RATE.search(said):
        got = _rate_of(s, _PLAIN_RATE)
        if got:
            return _rate(got[0])
        if _ASK_RATE.fullmatch(s):
            return "face_tell", {"topic": "frame_rate"}
        if _SAID_RATE.search(said):       # right after one: "make it 90", "back to 60"
            m = re.fullmatch(r"(?:" + _GO + r")?(?P<x>\d{1,3}|thirty|sixty|ninety|one\s+twenty|max|auto)(?:\s+(?:please|instead|again))?", s)
            if m:
                v = _PLAIN_VALUE.get(" ".join(m["x"].split()))
                return _rate("auto" if v == "auto" else f"frame_rate:{v}" if v else "")
        got = _rate_of(s, _PLAIN_REFRESH)
        if got:
            c = {"smoother": "higher", "less_smooth": "lower", "auto": "auto"}.get(got[0]) or got[0].partition(":")[2]
            return "face_tell", {"topic": "which_rate", "change": c} if c else {"topic": "rate_choices"}
        if _ASK_REFRESH.fullmatch(s):
            return "face_tell", {"topic": "refresh"}
    if _ASK_SIZE.fullmatch(s):
        return "face_tell", {"topic": "size"}
    change = _size_of(s, _FACE_SIZE)
    m = _BE_SIZE.fullmatch(s)
    if m and not change:
        change = "size:" + _SIZE_ID[" ".join(m["v"].split())]
    if change:
        return "animal_device", {"change": change}
    change, bare = _size_of(s, _PLAIN_SIZE), False
    if not change:
        m = _IT_BIGGER.fullmatch(s)
        if m:
            change, bare = ("smaller" if m["b"] == "smaller" else "bigger") if m["b"] else "size:" + m["i"], True
        elif _AGAIN_SIZE.fullmatch(s):
            step = re.search(r"one size (bigger|smaller), on this", said)
            return ("animal_device", {"change": step[1]}) if step else None
    if not change:
        return None
    if _SAID_SIZE.search(said):
        return "animal_device", {"change": change}
    if _SAID_TEXT.search(said):
        return _text_to(change)
    # "It" is whatever was being talked about, so it is asked about only when nothing was.
    if said and (bare or _OTHER_SIZE.search(said)):
        return None
    return "face_tell", {"topic": "which_size", "change": change}


def _device(s: str) -> str:
    """The per-device change `s` asks for (jarvis_animal.DEVICE_SAID), or ""."""
    m = _RATE.fullmatch(s)
    if m:
        v = _RATE_WORD.get((m["a"] or m["b"] or m["c"] or "").strip())
        return f"frame_rate:{v}" if v else ""
    m = _SAVER.fullmatch(s)
    if m:
        on = bool(m["s"]) or (m["a"] or m["b"]) == "on" or m["e"] in ("enable", "use")
        return "battery_saver:" + ("on" if on else "off")
    if _SAVE_ON.fullmatch(s) or _SAVE_OFF.fullmatch(s):
        return "battery_saver:on" if _SAVE_ON.fullmatch(s) else "battery_saver:off"
    if _KEEP_LIVELY.fullmatch(s) or _LET_REST.fullmatch(s):
        return "lively:on" if _KEEP_LIVELY.fullmatch(s) else "lively:off"
    m = _GLOW.fullmatch(s)
    if m:
        less = m["a"] == "less" or m["c"] == "much" or (m["b"] or "").split(" ")[-1] in ("down", "lower", "reduce", "dim")
        return "glow:less" if less else "glow:more"
    for p, change in ((_HIDE, "size:hidden"), (_FULL_SCREEN, "size:full"), (_SHARPER_TOO, "sharper"), (_SOFTER_TOO, "softer"), (_BIGGEST, "size:max"), (_SMALLEST, "size:min"), (_BIGGER, "bigger"), (_SMALLER, "smaller"),
                      (_SHARPER, "sharper"), (_SOFTER, "softer"), (_SMOOTHER, "smoother"), (_SLOWER, "slower"),
                      (_FASTER, "faster"), (_SPEED_NORMAL, "speed:normal"), (_AUTO_OFF, "auto:off"), (_AUTO_ON, "auto")):
        if p.fullmatch(s):
            return change
    return ""


def _face_ids() -> list:
    """The faces of this PC, in its own order; the Face studio's twenty-four
    when the list of all of them cannot be read here."""
    FE = _extras()
    rows = [str(r.get("id")) for r in (_registry()._face_rows() or []) if r.get("id") and not r.get("archived")]
    return rows or [*FE.ANIMALS, *FE.CHARACTERS]


def _face(s: str) -> Optional[tuple]:
    R = _registry()
    m = _FACE_BE.fullmatch(s)
    if m:
        face = next((c for c in R.CHOICE_SETTINGS if c.key == "face"), None)
        fid = R.choice_from_words(face, m["x"]) if face else None
        return ("settings_choice", {"key": "face", "value": fid}) if fid else None
    step = 1 if _FACE_NEXT.fullmatch(s) else -1 if _FACE_PREV.fullmatch(s) else 0
    pick = not step and _FACE_ANY.fullmatch(s)
    if not step and not pick:
        return None
    ids, cur = _face_ids(), _extras().shown_face()
    if pick:
        return "settings_choice", {"key": "face", "value": random.choice([i for i in ids if i != cur] or ids)}
    return "settings_choice", {"key": "face", "value": ids[(ids.index(cur) + step) % len(ids)] if cur in ids else ids[0]}


def _colors(s: str) -> Optional[tuple]:
    m = _COLOR_RESET.fullmatch(s)
    if m:
        said = m["st"] or m["st2"]
        st = _state(said) if said else ""
        return ("face_tell", {"topic": "color_kept"}) if st in ("approval", "error") else ("face_color", {"reset": st or "all"})
    m = _COLOR_STEP.fullmatch(s)
    if m:
        st = _state(m["st"] or m["st2"] or "")
        if st in ("approval", "error"):
            return "face_tell", {"topic": "color_kept"}
        return "face_color", {"state": st or "calm", "step": -1 if m["d"] in ("darker", "dimmer", "deeper") else 1}
    if re.search(r"\bmy\s+(?:" + "|".join(_REAL) + r")\b", s):
        return None                                  # their own pet, not the face
    for p in _COLOR:
        m = p.fullmatch(s)
        if not m:
            continue
        x = re.sub(r"\s+colou?r(?:ed|s)?$", "", m["x"].strip())
        got, pattern = _color(x), PATTERNS.get(x)
        if not got and not pattern and x not in _NO_PATTERN:
            continue
        st = _state(m.groupdict().get("st") or "")
        if st in ("approval", "error"):
            return "face_tell", {"topic": "color_kept"}
        if x in _NO_PATTERN:
            return "face_tell", {"topic": "no_flash"}
        return "face_color", {"state": st or "calm", **({"family": got[0], "shade": got[1]} if got else {"pattern": pattern})}
    return None


def _bare(words: str) -> str:
    w = re.sub(r"^(?:your|the|my|its|a|an)\s+", "", " ".join(words.split()))
    return re.sub(r"\s+(?:settings?|options?|switch|level)$", "", w)


#: Names for a question that the modules' own lists do not have.
_ASK_ALSO = {"sharpness": "sharpness", "quality": "sharpness", "resolution": "sharpness", "frame rate": "frame_rate", "framerate": "frame_rate",
             "fps": "frame_rate", "size": "size", "speed": "speed", "face size": "size", "face speed": "speed", "face quality": "sharpness",
             "battery saver": "saver", "rest to save battery": "rest", "resting": "rest", "auto adjust": "sharpness", "color": "colors", "colors": "colors", "colour": "colors", "colours": "colors",
             "skin tone": "skins", "skin": "skins", "skin color": "skins", "face": "face", "animal": "face", "character": "face",
             "stillness": "still", "movements": "movement", "motion": "movement", "roaming": "roam", "freedom to move": "roam",
             "little helpers": "helpers", "helper count": "helpers", "wandering": "roam", "corner": "hang_corner", "clothes": "item"}


def find(words: str) -> str:
    """The id of the face option, switch or device setting `words` names
    exactly, or ""."""
    w = _bare(words)
    FE = _extras()
    for o in FE.OPTIONS:
        if w == o.label.lower() or w in o.names:
            return o.id
    if w in FE.MUSIC_NAMES:
        return "music"
    return _animal().find_switch(w) or _ASK_ALSO.get(w, "")


#: Ordinary words that are also names here: a question must say more to be ours.
_VAGUE = frozenset({"place", "scene", "background", "size", "speed", "work", "color", "colour", "quality", "resolution", "tasks", "first", "who", "where",
                    "how many", "which kind", "battery saver", "fps", "frame rate", "framerate", "my birthday", "say why", "hat", "clothes",
                    "costume", "outfit", "skin", "motion", "corner", "holidays"})


def topics(setting: str, words_of) -> set:
    """The words an owner's sentence may use for the face option `setting`
    names; empty when it names none. `words_of`: jarvis_agent's own reader."""
    key = find(clean(setting))
    if not key:
        return set()
    FE = _extras()
    o, row = FE._BY_ID.get(key), _animal().switch(key)
    out = set()
    for name in ((o.label, *o.names) if o else (row.label, *row.names) if row else FE.MUSIC_NAMES if key == "music" else (key,)):
        out |= words_of(name)
    for name in (*_ANIMALS, *_PEOPLE, "face"):
        out |= words_of(name)
    return out


def _question(s: str) -> Optional[tuple]:
    FE = _extras()
    m = _ASK_CAN.fullmatch(s)
    if m:
        fid = _named_face(m["x"])
        return ("face_tell", {"topic": "can", "face": fid}) if fid else None
    m = _ASK_COLOR.fullmatch(s)
    if m:
        st = _state(m["st"] or m["st2"] or "")
        return ("face_tell", {"topic": "colors", "state": st}) if st else None
    m = _ASK_FACE_COLOR.fullmatch(s)
    if m:
        return "face_tell", {"topic": "colors", "face": _named_face(m["x"])}
    for about, p in _ASKS:
        if p.fullmatch(s):
            who = re.search(r"\b(" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")\b", s)
            return "face_tell", {"topic": about, **({"face": _named_face(who[1])} if who else {})}
    for i, p in enumerate(_ASK_NAMED):
        m = p.fullmatch(s)
        if not m:
            continue
        x = re.sub(r"^(?:" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")(?:'s)?\s+", "", m["x"])
        key = find(x)
        # "What's the background?", "is my birthday on?": said of the face or not at all.
        if key and (_bare(x) not in _VAGUE or re.search(r"\b(?:your|yourself|face|animal|character|" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")\b", s)
                    or (i == 1 and re.search(r"\bare\s+you\b", s))):
            return "face_tell", {"topic": key}
    return None


def _named_face(words: str) -> str:
    FE = _extras()
    w = {"panda": "red panda", "owl": "pygmy owl", "otter": "sea otter"}.get(words, words)
    return next((k for k, v in {**FE.ANIMALS, **FE.CHARACTERS}.items() if v == w), "")


# --------------------------------------------------------------------------
#   Words back
# --------------------------------------------------------------------------

def _list(words, last="and") -> str:
    w = [str(x) for x in words]
    return w[0] if len(w) == 1 else f"{', '.join(w[:-1])} {last} {w[-1]}" if w else ""


def _low(label: str) -> str:
    """A choice's label inside a sentence: "Beach" -> "beach", names kept."""
    keep = ("Halloween", "Christmas", "Atlas", "New Year")
    return label if label.startswith(keep) else label[:1].lower() + label[1:]


def _here() -> str:
    try:
        import jarvis_surface as S
        return {"phone": "this phone", "desktop": "this computer"}.get(S.current(), "this device")
    except Exception:
        return "this device"


def _facts() -> dict:
    """What the asking app said its own face settings are (X-Jarvis-Face)."""
    try:
        import jarvis_surface as S
        return S.face()
    except Exception:
        return {}


def _device_words(about: str) -> str:
    AN, f, here = _animal(), _facts(), _here()
    where = "the phone's Face editor" if here == "this phone" else "the Faces window" if here == "this computer" else "the Faces screen"
    if not f:
        return (f"That one is kept on each device, and {here} has not told me what it is set to. It is in {where}, "
                "and you can change it by asking me.")
    auto = f.get("auto") == "1"
    rate = f.get("rate", "")
    sharp = "Ultra" if f.get("quality") == "ultra" else AN._label(AN.SHARPNESS, f.get("quality", "")) or f.get("quality", "")
    if about in ("sharpness", "frame_rate") and auto:
        return (f"{here[:1].upper() + here[1:]} is picking sharpness and frame rate by itself. "
                "Say \"make the face sharper\" or \"run at 120 fps\" to pick them yourself.")
    if about == "sharpness":
        pc = " On the PC there is also Ultra, for the fifteen characters." if here != "this phone" and sharp != "Ultra" else ""
        return f"Sharpness is {sharp} on {here}. It can be {_list([w for _i, w in AN.SHARPNESS], 'or')}.{pc}"
    if about == "frame_rate":
        return (f"The frame rate is {AN._label(AN.FRAME_RATES, rate)} on {here}. "
                f"It can be {_list([w for _i, w in AN.FRAME_RATES], 'or')}.")
    if about == "speed":
        sp = AN._snap_speed(f.get("speed", 1))
        return (f"I move at my normal speed on {here}, the fastest there is." if sp == 1 else
                f"I move at {AN._label(AN.SPEEDS, sp)} of my normal speed on {here}.") + " Say \"move slower\" or \"move faster\"."
    if about == "size":
        size = dict(AN.PHONE_SIZES + AN.DESKTOP_SIZES).get(f.get("size", ""), "")
        return (f"I'm {size} on {here}." if size else f"I can't tell my size on {here}.") + " Say \"make yourself bigger\" or \"smaller\"."
    if about == "saver":
        return (f"My battery saver is {'on' if f['saver'] == '1' else 'off'} on {here}." if "saver" in f else
                "The face's battery saver is only on the phone. Here, a lower frame rate or sharpness does the same job.")
    if about == "rest":
        if "lively" not in f:
            return "Only the phone's face rests to save battery. Here, a lower frame rate or sharpness does the same job."
        if f["lively"] == "1":
            return f"I keep my full movement on {here}, even when the battery is low. Say \"let the face rest\" to save battery."
        return (f"On {here} I move fully while you use me, gently after 30 seconds alone, at 20% battery or when the phone is warm, "
                "and I fall asleep after ten minutes. Charging keeps me lively. Say \"keep the face lively\" to stop that.")
    return ""


def bindings() -> Optional[dict]:
    """The saved state colors, or None when they cannot be read here."""
    fn = _registry()._hud_function("_appearance_view")
    if fn is None:
        return None
    got = fn() or {}
    return None if got.get("error") or got.get("available") is False else dict(got.get("bindings") or {})


def _spec() -> dict:
    fn = _registry()._hud_function("_visual_spec")
    return (fn() if fn else None) or {}


def default_of(state: str) -> dict:
    d = next((dict(x.get("default") or {}) for x in _spec().get("states", []) if x.get("id") == state), None)
    return d or dict(_DEFAULT[state])


#: The visual spec's own defaults, for a PC whose copy of it is not found.
_DEFAULT = {"idle": {"pattern": "breathe", "color": "ice-3"}, "listening": {"pattern": "solid", "color": "ember-4"},
            "thinking": {"pattern": "sweep", "color": None, "params": {"offset_deg": 246, "span_deg": 58, "period_s": 5.0, "sat": .72, "light": .62}},
            "speaking": {"pattern": "reactive", "color": "ice-4", "params": {"loud": "ice-5", "gain": 1.4}},
            "approval": {"pattern": "pulse", "color": "amber-4"}, "standby": {"pattern": "breathe", "color": "neutral-3"},
            "error": {"pattern": "pulse", "color": "rose-4", "params": {"period_s": 1.1, "sharpness": 4.0}},
            "banked": {"pattern": "solid", "color": "neutral-4"}}
#: What a many-colored pattern becomes when a state is given ONE color.
_ONE_COLOR = {"idle": "breathe", "listening": "solid", "thinking": "comet", "speaking": "reactive", "standby": "breathe"}
_STEP = {"idle": 3, "listening": 4, "thinking": 4, "speaking": 4, "standby": 3}


def color_words(color) -> str:
    """"violet-2" -> "dark purple"."""
    fam, _, step = str(color or "").partition("-")
    return (_SHADE_WORD.get(int(step) if step.isdigit() else 3, "") + _FAMILY_WORD.get(fam, fam)).strip()


def binding_words(b: dict) -> str:
    c, p = b.get("color"), b.get("pattern")
    if p == "sweep" and not c:
        return "a slow sweep of blue and purple" if (b.get("params") or {}).get("offset_deg") == 246 else _PATTERN_SAID[p]
    if p in ("rainbow", "cycle", "sweep", "temperature") or not c:
        return _PATTERN_SAID.get(p, str(p))
    return color_words(c)


def _colors_words(state: str = "", face: str = "") -> str:
    FE = _extras()
    saved = bindings()
    other = face if face and face != FE.shown_face() else ""
    if other and saved is not None:
        saved = {**{k: v for k, v in saved.items() if k in FE.GUARDED}, **FE.colors_of(other, saved)}
    if saved is None:
        return "I can't read the saved colors on this PC right now. They are in the Faces window."
    show = {k: binding_words(saved.get(k) or default_of(k)) for k in (*dict(CALM), "standby", "approval", "error")}
    if other and state not in ("approval", "error"):
        name = FE.ANIMALS.get(other) or FE.CHARACTERS.get(other)
        if state:
            return f"When {_STATE_SAID[state]}, the {name} is {show.get(state) or binding_words(default_of(state))}."
        return f"The {name} is " + _list([f"{show[k]} when {w}" for k, w in CALM]) + "."
    if state:
        return (f"When I'm {_STATE_SAID[state]}, I'm {show.get(state) or binding_words(default_of(state))}." if state not in ("approval", "error") else
                f"When {'I need your yes' if state == 'approval' else 'something went wrong'}, I'm {show[state]}.")
    return ("I'm " + _list([f"{show[k]} when I'm {w}" for k, w in CALM]) + f". Waiting for your yes is {show['approval']}, and an error is {show['error']}. "
            "Say \"be green when you're listening\" to change one.")


def _can_words(face: str = "") -> str:
    """What can be changed about one face, or about whatever is showing."""
    FE = _extras()
    fid = face or FE.shown_face()
    name = FE.ANIMALS.get(fid) or FE.CHARACTERS.get(fid)
    if not name:
        return ("My face, its colors, size, speed, sharpness and frame rate. This face wears nothing and has no places; "
                "an animal or a character does. Say \"be the axolotl\" to try one.")
    parts = [f"what {'the ' + name if face else 'I'} {'wears' if face else 'wear'}", "the place", "holiday looks", "how much and how freely it moves" if face else
             "how much and how freely I move", "hanging out on your screen", "little helpers"]
    if fid in FE.CHARACTERS or fid in FE.ORB_ANIMALS:
        parts.insert(1, "the orb it holds" if face else "the orb I hold")
    if fid in FE.PEOPLE:
        parts.insert(1, "skin tone")
    own = FE.OWN.get(fid)
    return (("On the " + name if face else "Right now") + ", you can change " + _list(parts) + ". Colors, size, speed, sharpness and frame rate too."
            + " Each face keeps its own clothes, colors and movement."
            + (f" The {name} also has its own {own[1]}." if own else "") + " Ask \"what can you wear?\" or \"what are your face settings?\" for more.")


def _summary() -> str:
    FE, AN, R = _extras(), _animal(), _registry()
    v, sw, n = FE.options(), AN.values(), FE.now()
    fid = FE.shown_face()
    label = lambda key, value: FE._label(FE._BY_ID[key], value)
    now = R._face_now()
    out = [f"My face is {now}." if now and now != "no face chosen" else "No face is picked, so each app shows its own."]
    if not fid or fid in FE.ANIMALS or fid in FE.CHARACTERS:
        w = "nothing on" if n["item"] in ("none", "", None) else f"wearing the {_low(label('item', n['item'])) if n['item'] != 'own' else 'one made for me'}"
        p = "no background" if n["place"] in ("none", "", None) else f"at {_low(label('place', n['place']))}"
        out.append(f"I have {w} and {p}." if w.startswith("nothing") else f"I'm {w}, with {p}." if p.startswith("no ") else f"I'm {w}, {p}.")
    if v["follow"]:
        out.append(FE.follow_said(v).split(" Say ")[0])
    out.append("I'm being kept still." if sw.get("still") else f"Movement is {label('movement', v['movement'])}, and "
               + {"never": "I stay in my spot.", "helps": "I leave my spot when it helps.", "often": "I roam freely."}[v["roam"]])
    out.append(f"Helpers: {_low(label('helpers', v['helpers']))}. Holiday looks are {'on' if v['holidays'] else 'off'}, and hanging out on your screen is {'on' if v['hang'] else 'off'}.")
    off = [s.label for s in AN.SWITCHES if s.default and not sw.get(s.id)]
    if off:
        out.append(f"Turned off: {_list(off)}.")
    return " ".join(out) + " Ask about any one of them, or tell me what to change."


#: An option's label under its heading on the screen, said on its own.
_SAID_ALONE = {"helpers": "The number of little helpers", "helper_kind": "The kind of helper", "hang_who": "Who hangs out on your screen",
               "hang_where": "Where I hang out on your screen", "hang_corner": "My corner of the screen", "hang_idle": "What I do on your screen when nothing happens",
               "music_do": "What I do to music", "music_late": "My timing to music", "first": "What counts most when I choose a look", "item": "What I wear", "place": "My place", "roam": "Leaving my spot"}


def _option_words(o) -> str:
    FE = _extras()
    value = FE.options()[o.id]
    label, name = FE._label(o, value), _SAID_ALONE.get(o.id, o.label)
    if o.id == "hang":
        return "I'm set to hang out on your screen. Say \"stay in the app\" to stop." if value else "I'm not hanging out on your screen. Say \"hang out on my screen\" and I will."
    if o.kind == "switch":
        return f"\"{name}\" is {label}."
    if o.kind == "day":
        return f"{name}: {label}."
    others = [_low(c[1]) for c in o.choices]
    if o.id == "movement":
        return ("Movement is on Full. The other choice is Gentle, about half of it: say \"move a bit less\"." if value == "full" else
                "Movement is on Gentle, about half of Full. Say \"be livelier\" for Full.")
    if o.id == "roam":
        return {"never": "I stay in my spot. Say \"leave your spot when it helps\" or \"you can explore\" to change that.",
                "helps": "I leave my spot only when it helps, like walking over to a card that needs you. Say \"stay in your spot\" or \"you can explore\" to change that.",
                "often": "I roam freely inside the app. Say \"stay in your spot\" to change that."}[value]
    return f"{name} is set to \"{_low(label)}\". " + (f"It can be {_list(others, 'or')}." if len(others) <= 6 else f"There are {len(others)} to pick from.")


def tell(f: dict) -> str:
    """The words for a face_tell: what something is now, and what it can be."""
    FE, AN = _extras(), _animal()
    about, face = str(f.get("topic") or ""), str(f.get("face") or "")
    v = FE.options()
    # A face not on show is spoken of by name, never as "I".
    if about.startswith("move_") and face and face != FE.shown_face():
        name = FE.ANIMALS.get(face) or FE.CHARACTERS.get(face)
        if about == "move_least":
            return f"The {name} already moves as gently as it can."
        return (f"The {name} already moves fully, but it is being kept still. Say \"you can move again\"."
                if AN.values().get("still") else f"The {name} already moves as much as it can.")
    if about == "move_least":
        return "I'm already on Gentle, my smallest movement. If that is still too much, say \"keep still\" and I'll only breathe and blink."
    if about == "move_most":
        return "I'm being kept still, so nothing shows yet. Say \"you can move again\"." if AN.values().get("still") else \
               "I'm already on Full, the most I move."
    if about == "helpers_most":
        return "Three is the most helpers I can show, and they are all here."
    if about == "helpers_least":
        return "There are no helpers showing."
    if about in ("follow", "follow_item", "follow_place"):
        return FE.follow_said(v)
    if about == "color_kept":
        return ("I keep those two colors out of chat: they are how you notice that I need your yes or that something went wrong. "
                "You can change them in the Faces window.")
    if about == "no_flash":
        return "Flashing patterns can be hard on the eyes, so I don't set them by asking. They are in the Faces window, with their limits."
    if about == "phone_only":
        what = str(f.get("change") or "")
        if what.startswith("glow"):
            return "How strongly the face glows is only a setting on the phone. Here, say \"make your color a bit darker\" for much the same."
        if what.startswith("size"):
            return ("Only the phone's face can do that. Here, say " + ("\"turn off the floating face\"." if what == "size:hidden" else "\"make yourself as big as you can\"."))
        if what.startswith("lively"):
            return ("The PC's face doesn't rest to save battery, so there is nothing to change here. "
                    "Say it on your phone, or use its Face editor.")
        return "The face's battery saver is only on the phone. Here, say \"run the face at 30\" or \"lower the face quality\" for the same thing."
    if about.startswith("music") and about not in ("music_do", "music_late"):
        return _music_words(about, v)
    if about == "summary":
        return _summary()
    if about == "can":
        return _can_words(face)
    if about == "face":
        return _registry().face_words()
    if about == "colors":
        return _colors_words(str(f.get("state") or ""), face)
    if about in ("item", "movement") and face and face != FE.shown_face():
        name, value = FE.ANIMALS.get(face) or FE.CHARACTERS.get(face), FE.options(face)[about]
        if about == "movement":
            return f"The {name}'s movement is {FE._label(FE._BY_ID['movement'], value)}."
        if value in ("none", "atlas"):
            return (f"The {name} has nothing picked to wear" + (", so it dresses for the day and weather." if FE.follows(FE.options(face), "item") else ".")
                    if value == "none" else f"I choose what the {name} wears.")
        return f"The {name} is set to wear " + ("its own special thing." if value == "own" else f"the {_low(FE._label(FE._BY_ID['item'], value))}.")
    if about in ("sharpness", "frame_rate", "speed", "size", "saver", "rest"):
        return _device_words(about)
    if about == "which_size":
        c = str(f.get("change") or "bigger")
        word = {"size:extra_large": "extra large", "size:max": "the biggest", "size:min": "the smallest"}.get(c) or c.replace("size:", "")
        return f"{WHICH_SIZE} I'll make it {word} once you say \"your face\" or \"the text\"."
    if about == "which_rate":
        return f"{WHICH_RATE} I'll make it {f.get('change')} once you say \"your face\"."
    if about == "screen_rate":
        return ("The screen's own rate can't be changed by asking me. " + ("It is in Settings, Screen refresh rate: say \"open screen refresh rate\"." if _here() == "this phone" else
                "On a PC it is in Windows' display settings, and on your phone in Atlas's Settings, Screen refresh rate."))
    if about == "refresh":
        return (_device_words("frame_rate") + " The screen's own refresh rate is " +
                ("in Settings, Screen refresh rate." if _here() == "this phone" else "in Windows' display settings."))
    if about == "rate_choices":
        return f"My frame rate can be {_list([w for _i, w in _animal().FRAME_RATES], 'or')}. Nothing was changed."
    if about == "wear":
        fid = face or FE.shown_face()
        own = FE.OWN.get(fid)
        items = [_low(w[0]) for k, w in FE.WEAR.items() if k not in ("none", "atlas", "own")]
        return (f"{'The ' + (FE.ANIMALS.get(face) or FE.CHARACTERS.get(face, '')) if face else 'I'} can wear a {items[0]}, a {items[1]}, {items[2]}, {items[3]} or a {items[4]}"
                + (f", and {'it' if face else 'I'} also {'has its' if face else 'have my'} own {own[1]}" if own else "") + ". Name one, or say \"you choose\".")
    if about in ("places", "place"):
        lead = "" if about == "places" and v["place"] == "none" else _here_now(FE) + " "
        n = len(FE.PLACES) - 2   # (all but Nothing and Let Atlas choose)
        some = [_low(FE.PLACES[k][0]) for k in ("beach", "library", "snow", "space", "waterfall", "aurora", "hall", "temple")]
        return lead + f"There are {n} places, like home, {_list(some)}. The Face studio shows them all. Name one, or say \"you choose the place\"."
    if about == "item":
        w = FE.now()["item"]
        return ("I'm not wearing anything." if w in ("none", "", None) else f"Wearing: {_low(FE._label(FE._BY_ID['item'], w))}.") + " Ask \"what can you wear?\" for the list."
    if about == "skins":
        fid = FE.shown_face()
        if fid not in FE.PEOPLE:
            return "Skin tones are for the " + _list([FE.CHARACTERS[p] for p in FE.PEOPLE]) + ". The others have no skin to change."
        o = FE._BY_ID["skin_" + fid]
        return (f"My skin tone is {_low(FE._label(o, v[o.id]))}. There are ten depths, from very light to very deep, each warm, neutral or cool. "
                "Say \"a bit darker\" or name one.") if v[o.id] != "own" else (
                "My skin tone is my own, as drawn. There are ten depths, each warm, neutral or cool. Say \"make your skin a bit darker\" or name one.")
    if about == "tricks":
        return ("Yes, I have tricks of my own, and each face has different ones. Tap me, or say \"do a trick\"." if v["tricks"] else
                "Tricks when tapped are off. Say \"you can do tricks again\", or \"do a trick\" for one now.")
    if about == "holidays":
        off = [h[0] for k, h in FE.HOLIDAYS.items() if not v["hol_" + k]]
        return ("Holiday looks are on for " + _list([h[0] for k, h in FE.HOLIDAYS.items() if v["hol_" + k]] or ["none of them"]) + "."
                + (f" Off for {_list(off)}." if off else "")) if v["holidays"] else "Holiday looks are off, all twelve. Say \"turn on holiday looks\"."
    if about == "still":
        return ("I'm being kept still, so I only breathe and blink. Say \"you can move again\"." if AN.values().get("still") else
                f"I'm not being kept still, and Movement is {FE._label(FE._BY_ID['movement'], v['movement'])}. I go quiet for an approval, an error, sleep and calm motion.")
    o = FE._BY_ID.get(about)
    if o:
        extra = " It is being kept still right now, though." if about == "movement" and AN.values().get("still") else ""
        if about == "orb":
            face = FE.shown_face()
            if face in FE.ORB_ANIMALS:
                o = FE._BY_ID["orb_animals"]
            elif face in ("monkey", "robot"):
                return FE.about("orb", face)
        return _option_words(o) + extra
    row = AN.switch(about)
    if row is not None:
        said = f"\"{row.label}\" is {'on' if AN.values().get(about) else 'off'}."
        if about == "sleepy" and _facts().get("lively") == "0":
            said += " On this phone I also fall asleep after ten minutes alone, to save battery. Say \"keep the face lively\" to stop that."
        return said
    return _summary()


def _music_words(about: str, v: dict) -> str:
    """Moving to music: how it stands on the device being asked from, why it
    does or does not, and what is heard."""
    FE = _extras()
    dev = {"music_pc": "pc", "music_phone": "phone"}.get(about) or FE.device() or "pc"
    here = {"pc": "PC", "phone": "phone"}[dev]
    on, face = v["music_" + dev], FE.shown_face()
    heard = f"I only follow the beat of what the {here} plays. The microphone stays off, and nothing is recorded, saved or sent."
    if about == "music_latest":
        return "I already wait as long as I can. If it is still early, try the sound without wireless headphones or a speaker."
    if about == "music_earliest":
        return "I'm already right on the beat I hear, with no wait."
    if about == "music_hear":
        return heard + (f" Say \"stop moving to my music\" to turn it off." if on else " It is off right now.")
    if not on:
        return f"Moving to music is off on the {here}. Say \"dance to my music\" to turn it on."
    if face and face not in FE.CHARACTERS:
        return f"Only the fifteen characters move to music, and {FE._title(face)} is not one of them. Say \"be the headliner\" to see it."
    if _animal().values().get("still"):
        return FE.KEPT_STILL
    if dev == "phone" and _facts().get("ear") == "0":
        return "Android has not let me hear the phone's own sound yet. Open Face studio, More, then Music, on the phone and tap Allow. The microphone still stays off."
    if about == "music_why":
        return f"Because music is playing on the {here}. " + heard + " Say \"stop dancing\" to turn it off."
    if about == "music_not":
        return (f"It is on for the {here}, so I need music playing there with a clear beat, and a few seconds to find it. Some protected songs read as silent. "
                "I also rest while battery saver is on, while we watch a video together, and when something needs you.")
    does = {"atlas": "tap, play or dance, whichever suits the song", "tap": "tap along", "play": "play along", "dance": "dance"}[v["music_do"]]
    if about == "music_dance":
        return f"I dance when music plays. Put a song on the {here} and I'll {does}."
    return f"Yes. When music plays on the {here}, I {does}. Say \"stop dancing\", \"just tap your foot\" or \"play along with the music\" to change that."


def _here_now(FE) -> str:
    p = FE.now()["place"]
    return "There is nothing behind me." if p in ("none", "", None) else f"I'm at {_low(FE._label(FE._BY_ID['place'], p))}."


# --------------------------------------------------------------------------
#   Colors: the ONE saved document, through the server's own save
# --------------------------------------------------------------------------

def _colored(state: str, now: dict, f: dict) -> dict:
    """`now` (a binding) with the asked change: a family, a pattern or a step."""
    b = {"pattern": now.get("pattern"), "color": now.get("color"), "params": dict(now.get("params") or {})}
    if f.get("pattern"):
        p = f["pattern"]
        return {"pattern": p, "color": None if p in ("rainbow", "sweep", "cycle") else b["color"] or f"ice-{_STEP[state]}", "params": {}}
    fam, _, step = str(b["color"] or "").partition("-")
    step = int(step) if step.isdigit() else _STEP[state]
    if "step" in f:
        fam = fam or "ice"
        step = max(1, min(5, step + f["step"]))
    else:
        fam, step = f["family"], f.get("shade") or step
    if b["pattern"] not in ("solid", "breathe", "pulse", "comet", "reactive"):
        b["pattern"], b["params"] = _ONE_COLOR[state], {}
    b["color"] = f"{fam}-{step}"
    # The pattern's own second color goes with the first one.
    if b["pattern"] == "reactive":
        b["params"] = {"gain": 1.4, **b["params"], "loud": f"{fam}-{min(5, step + 1)}"}
    if b["pattern"] == "comet":
        b["params"] = {**b["params"], "tail": f"{fam}-{max(1, step - 2)}"}
    return b


def save_bindings(new: dict) -> tuple:
    """The whole set of state colors, through jarvis_hud's own save: its checks,
    its flash limit, its one `appearance` event. The face and anything else in
    the document stay as they are."""
    R = _registry()
    save, view = R._hud_function("_appearance_save"), R._hud_function("_appearance_view")
    if save is None or view is None:
        return 503, {"error": "This PC's copy of Atlas cannot save colors by asking. Pick them in the Faces window. Nothing was changed."}
    doc = view() or {}
    if doc.get("error") or doc.get("available") is False:
        return 503, {"error": "The saved colors could not be read, so nothing was changed."}
    body = {"face": doc.get("face"), "bindings": dict(new)}
    if doc.get("galaxy"):
        body["galaxy"] = doc["galaxy"]
    return save(body)


def color(f: dict) -> dict:
    """One change to the colors: {"ok", "said", "before", "after"}; before and
    after are the whole set, for the undo receipt."""
    FE = _extras()
    current = bindings()
    if current is None:
        return {"ok": False, "said": "I can't read the saved colors on this PC right now, so nothing was changed."}
    # A named face that is not on show keeps its own; the rest is the document.
    face = str(f.get("face") or "")
    other = face if face and face != FE.shown_face() else ""
    before = FE.colors_of(other, current) if other else current
    after = dict(before)
    st = f.get("reset") or f.get("state") or "calm"
    if "reset" in f:
        for k in ([*dict(CALM), "standby"] if st == "all" else [st]):
            after.pop(k, None)
        if after == before:
            return {"ok": True, "said": "Those are already my own colors.", "before": before, "after": before}
        said = "Back to my own colors." if st == "all" else f"Back to my own color when I'm {_STATE_SAID[st]}: {binding_words(default_of(st))}."
    else:
        states = [k for k, _w in CALM] if st == "calm" else [st]
        if "step" in f and st == "calm":
            states = [k for k in states if (before.get(k) or default_of(k)).get("color")]
        for k in states:
            after[k] = _colored(k, before.get(k) or default_of(k), f)
        if after == before:
            return {"ok": True, "said": ("That's as dark as it goes." if f["step"] < 0 else "That's as light as it goes.") if "step" in f else "It already is.",
                    "before": before, "after": before}
        if "step" in f:
            said = f"A shade {'darker' if f['step'] < 0 else 'lighter'}" + (f" when I'm {_STATE_SAID[st]}." if st != "calm" else ".")
        else:
            what = binding_words(after[states[0]]) if st != "calm" or f.get("pattern") else (_SHADE_WORD.get(f.get("shade") or 3, "") + _FAMILY_WORD[f["family"]]).strip()
            said = f"{what[:1].upper() + what[1:]}" + (f" when I'm {_STATE_SAID[st]}." if st != "calm" else
                                                     " it is, resting, listening, thinking and talking. Needing your yes and errors keep their own colors.")
            if f.get("family") in ("rose", "amber"):
                said += " It is close to the color for " + ("an error" if f["family"] == "rose" else "needing your yes") + ", but that one pulses."
    if other:
        name = FE.ANIMALS.get(other) or FE.CHARACTERS.get(other)
        try:
            FE.keep_colors(other, after, current)
        except Exception:                          # noqa: BLE001 - said, not raised
            return {"ok": False, "said": "That color could not be saved, so nothing was changed."}
        said = f"Saved for the {name}. Say \"be the {name}\" to see it."
    else:
        code, out = save_bindings(after)
        if code >= 400:
            out = out if isinstance(out, dict) else {}
            return {"ok": False, "said": str(out.get("error") or "That color could not be saved, so nothing was changed.")}
    return {"ok": True, "said": said, "before": before, "after": after, "face": other or FE.shown_face()}


# --------------------------------------------------------------------------
#   By name, for the model's change_setting tool
# --------------------------------------------------------------------------

def named(setting: str, value: str) -> Optional[tuple]:
    """`_named` for the face the setting's name mentions ("owl movement"), so
    it is changed or read for that one."""
    s = clean(setting)
    fid = _mentioned(s)
    if fid:
        s = re.sub(r"^(?:(?:the|your)\s+)?(?:" + "|".join((*_ANIMALS[1:], *_PEOPLE)) + r")(?:'s)?\s+", "", s)
    got = _named(s, value)
    if fid and got and got[0] == "face_extra" and set(got[1]["body"]) <= set(_extras().PER_FACE) and fid != _extras().shown_face():
        return got[0], {"body": {**got[1]["body"], "for": fid}}
    if fid and got and got[0] == "face_color" and fid != _extras().shown_face():
        return got[0], {**got[1], "face": fid}
    return got


def _named(setting: str, value: str) -> Optional[tuple]:
    """(intent, fields) for a face option and a value the model named; None
    when it names nothing here; ("face_tell", ...) when the value is not one of
    its choices. Exact names, as a person would say them."""
    FE = _extras()
    s, val = clean(setting), clean(value)
    for w in (s, re.sub(r"^(?:(?:the\s+|your\s+)?(?:face|animal|atlas(?:'s)?)(?:'s)?\s+)", "", s)):
        key = find(w)
        if key:
            break
    else:
        return None
    o = FE._BY_ID.get(key)
    if key == "music":
        got = {"on": [True, ""], "off": [False, ""]}.get(val) or next(([True, "", c[0]] for c in FE._BY_ID["music_do"].choices if val in (c[0], c[1].lower(), *c[2])), None)
        return ("face_extra", {"body": {"music": got}}) if got else ("face_tell", {"topic": key})
    if o is None and key in ("colors",):
        got = _color(val)
        return ("face_color", {"state": "calm", "family": got[0], "shade": got[1]}) if got else ("face_tell", {"topic": key})
    if o is None and key in ("sharpness", "frame_rate", "speed", "size", "saver", "rest"):
        AN = _animal()
        table = {"sharpness": {w.lower(): f"sharpness:{i}" for i, w in AN.SHARPNESS} | {"low": "sharpness:low", "medium": "sharpness:medium", "max": "sharpness:max", "ultra": AN.ULTRA, "auto": "auto"},
                 "frame_rate": {**{w: f"frame_rate:{i}" for w, i in _RATE_WORD.items()}, "auto": "auto"},
                 "speed": {"slower": "slower", "faster": "faster", "normal": "speed:normal"},
                 "size": {"bigger": "bigger", "larger": "bigger", "smaller": "smaller", "biggest": "size:max", "smallest": "size:min"},
                 "saver": {"on": "battery_saver:on", "off": "battery_saver:off"},
                 "rest": {"on": "lively:off", "off": "lively:on"}}[key]
        return ("animal_device", {"change": table[val]}) if val in table else ("face_tell", {"topic": key})
    if o is None and key in ("face", "skins"):
        return _face(f"be the {val}") if key == "face" else FE.hear(f"make your skin {val}") and ("face_extra", {"body": FE.hear(f"make your skin {val}")}) or ("face_tell", {"topic": key})
    if o is None:
        return ("animal_switch", {"key": key, "on": val == "on"}) if val in ("on", "off") else ("face_tell", {"topic": key})
    if o.kind == "switch":
        return ("face_extra", {"body": {key: val == "on"}}) if val in ("on", "off") else ("face_tell", {"topic": key})
    if o.kind == "choice":
        if key == "item" and val in ("off", "none", "nothing"):
            return "face_extra", {"body": {"item": "none"}}
        got = FE._choice(o, val) if key != "item" else FE._wear_word(val)
        got = got or next((c[0] for c in o.choices if val in (c[0], c[1].lower())), None) or ({"on": "1", "off": "0"}.get(val) if key == "helpers" else None)
        return ("face_extra", {"body": {key: got}}) if got else ("face_tell", {"topic": key})
    return "face_tell", {"topic": key}
