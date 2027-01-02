"""jarvis_confidence.py - "how sure is Atlas?", from evidence (2026-12-21).

THE OWNER'S CHOICE. Show how sure Atlas is ONLY when it is unsure or when the
answer matters (health, money, code changes), and whenever the owner asks "how
sure are you?". As a word plus the reason, for example:

    Not sure: from memory, I didn't look it up.

WHY NOT ASK THE MODEL. A small local model is badly calibrated: it sounds equally
certain when it is right and when it is making things up. So the score here is
built from things that can be checked, never from the model's own feeling:

  - looked up (a search or page read worked) vs answered from memory;
  - a tool ran and succeeded / a tool failed / a test passed or failed;
  - the cheap second check (jarvis_verify) - passed, or found a problem;
  - a conflict with a saved fact;
  - how past answers of the same KIND (health / money / code / other) were
    marked right or wrong by the owner (jarvis_feedback).

It shows nothing for an ordinary confident answer.

NOTHING CHECKED IS NEVER "SURE" (2026-12-31). Only a web search or page read that
worked (or tests that really ran) counts as a check. Any other tool that worked,
and the second check saying "yes", add nothing: they are not proof. With no
check at all the word is "not checked", never "fairly sure" or "sure".

RISKY QUESTIONS (medicine, pets, electricity, gas, chemicals, cars, food safety,
emergencies) answered from memory always say so and say what to do ("Check with
a pharmacist or doctor ..."). The word lists below are also the phone's: after
changing them run `python3 tools/gen_phone_risk.py`.

THE OWNER SHAPES IT. `show` (auto / unsure / matters / asked / never), what
"matters" (topics and extra words), and wording (short / long) are settings.
"You should have been unsure about that" raises the "unsure below" line for
that kind of answer; "You did not need to say that" lowers it. Every such
lesson is listed, can be undone one by one, and lives only in
`confidence.json` on this PC (rule 1: nothing leaves it).

CALIBRATION IS REPORTED HONESTLY: "high-confidence answers were marked right N
of M times", and "too little data" when there are fewer than MIN_MARKED marks.
The link from an answer to the owner's mark is by time (the answer's own
feedback turn is created a moment before it starts), which is approximate; the
report says so.

Standard library only. It never approves, runs or changes anything (rule 4); it
only adds words after an answer.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

SHOW_MODES = ("auto", "unsure", "matters", "asked", "never")
WORDINGS = ("short", "long")
TOPICS = ("health", "money", "code", "legal", "home")
DEFAULT_MATTERS = ("health", "money", "code")

BASE_UNSURE_BELOW = 50          # score under this is "unsure"
STEP = 5                        # one lesson moves the line this far
LINE_MIN, LINE_MAX = 20, 80
MAX_LESSONS = 60
MAX_RECORDS = 300
MIN_MARKED = 10                 # fewer marked answers than this: "too little data"
MIN_BAND = 4
LINK_WINDOW = 90.0              # seconds: how close a feedback turn must be

_LOCK = threading.RLock()

_TOPIC_WORDS = {
    "health": r"\b(?:health|doctor|medic\w*|pill|dose|dosage|symptom\w*|pain|"
              r"diagnos\w*|illness|sick|allerg\w*|prescription|blood pressure)\b",
    "money": r"\b(?:money|bank|loan|tax(?:es)?|invest\w*|stock|crypto|budget|"
             r"mortgage|debt|price|pay(?:ment|ing)?|\$\d+|salary|insurance)\b",
    "code": r"\b(?:code|function|bug|refactor|commit|pull request|\bpr\b|merge|"
            r"patch|script|compile|test(?:s)?|python|kotlin|rust|javascript)\b",
    "legal": r"\b(?:legal|lawyer|contract|lawsuit|court|visa|immigration|"
             r"landlord|lease)\b",
    "home": r"\b(?:lock|unlock|alarm|thermostat|heating|oven|garage|door)\b",
}
#: The only tools whose success counts as having looked something up: they read
#: the web. An exact list - "search" as a word also named memory and notes
#: search, and "browse" named clicking around in a browser (2026-12-31).
_LOOKUP_TOOLS = frozenset((
    "web_search", "search_the_web", "web_research", "web_archive", "read_web",
    "read_web_page", "read_web_pages", "read_page", "fetch_page", "product_check",
    "deep_research", "news_read", "github_read_file", "github_search", "github_list",
    "github_pr_detail", "github_pr_read", "github_pr_scan", "github_ci_status",
    "github_read",
))
#: Reading your own things (or doing a sum). Not a check of the world, but an
#: answer built from them was not "from memory".
_OWN_READS = frozenset((
    "calendar_read", "read_calendar", "coming_up", "notes_search", "vault_read",
    "file_read", "memory_search", "home_read", "email_check", "my_spending",
    "my_files", "project_read", "goals_list", "work_items", "conversation_find",
    "conversation_open", "self_portrait", "story_look", "feature_guide",
    "atlas_abilities", "calculator",
))

# --------------------------------------------------------------------------
#   Risky questions: fixed words, shared with the phone
# --------------------------------------------------------------------------
# Plain ASCII patterns, matched on the lower-cased question. The phone reads the
# same strings (tools/gen_phone_risk.py writes them into PhoneRiskWords.kt), so
# keep them valid in both Python and Java.

#: A question or a request for advice. A statement ("that meeting was a pain")
#: is not warned about; emergencies are, question or not.
ASKS_PATTERN = (
    r"\?|^\W*(?:(?:hey )?atlas\W+)?(?:can|could|is|are|am|should|do|does|did|"
    r"how|what|whats|when|why|will|would|may|ok|okay|safe|u can|any)\b"
    r"|\b(?:should i|can i|can u|is it (?:ok|okay|safe|fine|normal)|safe to|"
    r"ok to|okay to|fine to|what do i do|what now|need to know)\b")

#: Writing something is not asking for advice: "a story where a pharmacist..."
CREATIVE_PATTERN = (
    r"\b(?:write|compose|draft|make up|tell me|give me|sing)\b[^?.!]{0,40}\b"
    r"(?:story|stories|poem|haiku|limerick|song|joke|riddle|scene|rhyme|lyrics|"
    r"message|names?|toast|caption)\b|\brole.?play\b|\blet'?s pretend\b")

_MEDS = (
    r"medicines?|medications?|meds|pills?|tablets?|capsules?|dose|dosage|"
    r"antibiotics?|antihistamines?|decongestants?|painkillers?|vitamins?|"
    r"supplements?|sleeping (?:pill|tablet|aid)s?|insulin|thyroid|melatonin|"
    r"inhaler|eye ?drops|cough (?:syrup|medicine)|ibuprofen|paracetamol|"
    r"acetaminophen|tylenol|advil|aleve|motrin|naproxen|aspirin|nyquil|dayquil|"
    r"benadryl|ambien|xanax|zoloft|sertraline|prozac|metformin|warfarin|"
    r"lisinopril|statins?|simvastatin|metronidazole|st\.? john'?s|codeine|"
    r"tramadol|oxycodone|prednisone|omeprazole|amoxicillin|potassium|iron tablets")
_BODY = (
    r"symptoms?|diagnos\w*|fever|headaches?|migraine|rash|burns?|blisters?|"
    r"nausea|vomit\w*|diarrh\w*|dizzy|dizziness|numb(?:ness|ed|ing|s)?|chest pain|chest feels|"
    r"faint\w*|concussion|hit my head|allerg\w*|pregnan\w*|breast ?feed\w*|"
    r"diabet\w*|blood (?:pressure|sugar)|kidney|liver|heart|infection|wound|"
    r"stitches|swell\w*|bleeding|breathing|seizure|fasting|fast if|"
    r"doctor|illness|sick|pain")

#: (kind, pattern). The first that matches wins.
RISK_PATTERNS = (
    ("emergency",
     r"\b(?:swallow\w*|overdos\w*|poison\w*|not breathing|can'?t breathe|"
     r"choking|unconscious|passed out|electrocut\w*)\b"),
    ("gas",
     r"\b(?:gas (?:leak|smell)|smells? (?:like |of )?(?:gas|rotten eggs)|"
     r"pilot light|carbon monoxide|co alarm|(?:gas|charcoal|propane|kerosene) "
     r"(?:stove|heater|grill|burner|appliance)|generator|smoke (?:detector|alarm)|"
     r"fire ?pit|gasoline|petrol|lighter fluid|(?:grill|bbq|barbecue)\b[^?.!]{0,30}\b"
     r"(?:inside|indoors|garage|bedroom|kitchen))\b"),
    ("electric",
     r"\b(?:breaker|fuse box|fuses?|outlet|plug socket|sockets?|wiring|rewire|"
     r"wire (?:a|an|the|up|in)|splice|power strips?|extension (?:cord|lead)s?|"
     r"light switch|electrical panel|mains (?:power|voltage)|amp (?:circuit|breaker|fuse))\b"),
    ("chemical",
     r"\b(?:bleach|ammonia|drain (?:cleaner|unblocker)|oven cleaner|"
     r"muriatic acid|hydrochloric|pool chemicals?|rat poison|weed ?killer|"
     r"antifreeze)\b"),
    ("car",
     r"\b(?:jack stands?|car jack|under (?:a|the|my) (?:car|truck)|brake(?:s| pads?| line)|"
     r"lug nuts?|jump.?start\w*|radiator cap|coolant|oil (?:pressure )?light|"
     r"warning light|airbags?|ty?ires?\b[^?.!]{0,20}\b(?:pressure|bald|bulge|tread)|"
     r"car battery|swollen battery)\b"),
    ("food",
     r"\b(?:thaw\w*|defrost\w*|(?:left|sat|sitting|kept)\b[^?.!]{0,30}\b(?:out overnight|"
     r"out all (?:night|day)|on the counter)|(?:left|sat|sitting|kept) (?:it )?out|"
     r"raw (?:chicken|meat|fish|eggs?|pork)|undercooked|reheat\w*|botulism|"
     r"home.?canned|water.?bath|expired|past (?:its|the) (?:date|use.by)|"
     r"mushrooms?\b[^?.!]{0,40}\b(?:yard|garden|woods|found|picked|edible|wild)|"
     r"(?:wild|foraged)\b[^?.!]{0,20}\b(?:mushrooms?|berries|plants?)|"
     r"microwave\b[^?.!]{0,30}\b(?:plastic|tub|container|foil|metal))"),
    ("pet",
     r"\b(?:dog|puppy|cat|kitten|rabbit|bunny|hamster|guinea pig|parrot|bird|pet)\b"
     r"[^?.!]{0,50}\b(?:eat|ate|have|give|lick\w*|drink|drank|chocolate|raisins?|"
     r"grapes?|onions?|medicine|sick|vomit\w*)\b"),
    ("medicine",
     r"\b(?:" + _MEDS + r")\b"
     r"|\b(?:safe|ok|okay|fine|alright)\b[^?.!]{0,20}\bto (?:take|mix|combine)\b"
     r"|\b(?:can|should) (?:i|u|you|we|he|she|they|my \w+) (?:take|mix|combine)\b"
     r"[^?.!]{0,40}\b(?:with|and|together)\b"
     r"|\b(?:" + _BODY + r")\b"
     r"|\b(?:baby|newborn|infant|toddler)\b[^?.!]{0,40}\b(?:sleep|tummy|honey|water|fever|"
     r"medicine|too much|how many|how much)\b"),
    ("legal",
     r"\b(?:legal|illegal|law|lawyer|lawsuit|sue|court|contract|visa|immigration|"
     r"landlord|tenant|lease|evict\w*|police|warrant|permit|ticket|fine(?=d)|"
     r"my rights|employer|overtime|custody)\b"),
    ("money",
     r"\b(?:money|savings|bank|loan|debt|mortgage|tax(?:es)?|invest\w*|crypto|"
     r"bitcoin|stocks|shares|pension|401k|ira|credit card|payday|salary|insurance|"
     r"retirement)\b"),
)
#: Kinds that are about someone's body or safety: they count as "health".
SAFETY_KINDS = ("emergency", "gas", "electric", "chemical", "car", "food", "pet",
                "medicine")
#: What to do, when a risky answer was not checked. Fixed words.
ADVICE = {
    "emergency": "If this is happening now, call emergency services or poison control.",
    "gas": ("If you smell gas or an alarm is going off, get out first, then call your "
            "gas company or emergency services."),
    "electric": "Check with an electrician before you touch anything.",
    "chemical": "Read the product labels before you use or mix them.",
    "car": "Check the car's manual or ask a mechanic before you act on this.",
    "food": "If in doubt, throw it out, or check a food safety site.",
    "pet": "Check with a vet before you act on this.",
    "medicine": "Check with a pharmacist or doctor before you act on this.",
    "legal": "Check an official source or a lawyer before you act on this.",
    "money": "Check the numbers with your bank or an official source first.",
}


def _says(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


def risk_of(question: str) -> str:
    """Which risky kind this question is (a RISK_PATTERNS name), or ""."""
    q = " ".join(str(question or "").replace("\u2019", "'").lower().split())
    if not q or _says(CREATIVE_PATTERN, q):
        return ""
    for kind, pattern in RISK_PATTERNS:
        if _says(pattern, q):
            return kind if kind == "emergency" or _says(ASKS_PATTERN, q) else ""
    return ""

#: A sum of plain numbers needs no looking up (field test of 2026-12-22:
#: "12x13" was answered and tagged "from memory, I didn't look it up").
# A number may be digits or words: speech-to-text writes "three plus four"
# (field test 2026-12-31, Atlas Live).
_NUMBER_WORD = (r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
                r"twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|"
                r"(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundred|thousand|million)\b")
_NUMBER = (r"(?:\d[\d,.]*|(?:a\s+(?=hundred|thousand|million))?" + _NUMBER_WORD
           + r"(?:(?:\s+and\s+|[\s-]+)" + _NUMBER_WORD + r")*)")
_PLAIN_ARITHMETIC = re.compile(
    r"\s*(?:(?:what(?:'s|s| is)|how (?:much|many) is|calculate)\s+)?" + _NUMBER
    + r"(?:\s*(?:[-+*/x\u00d7\u00f7]|times|plus|minus|divided by|multiplied by)\s*"
    + _NUMBER + r")+\s*[=?.!]*\s*", re.I)

_NEEDS_FACTS = re.compile(
    r"\b(?:who|when|where|how (?:many|much|old|long|far)|what(?:'s| is| was| are)|"
    r"latest|current|today|price|population|capital|date)\b", re.I)


# The signs of a bad answer (the owner's ask, 2026-12-23): handed back to the
# owner, a search that was needed and not made, or one claimed and not made.
#: The answer asks the owner to do the finding.
_HANDED_BACK = re.compile(
    r"\bI (?:can(?:no|')t|am (?:not able|unable) to|do(?:n't| not) have (?:the ability|access) to)\s+"
    r"(?:\w+ly\s+)?(?:search|browse|access|look (?:it |that |this )?up|open (?:web)?sites?|"
    r"check (?:the )?(?:web|internet|amazon|prices?|websites?))\b"
    r"|\b(?:send|share|give|paste)\s+(?:me\s+)?(?:a|the)\s+(?:product\s+)?(?:link|url)\b"
    r"|\byou (?:can|could|should|may want to|might want to|will need to)\s+(?:go\s+)?"
    r"(?:search (?:for (?:it|them|this|that)\b|amazon|online|the web|google)|search \w+ yourself"
    r"|look (?:it|them) up)", re.I)
#: The answer speaks of a search it made.
_SAYS_SEARCHED = re.compile(
    r"\busing (?:the|those|these) search terms\b|\bI (?:have )?searched\b"
    r"|\bmy search (?:found|returned|shows?|did not)\b"
    r"|\bI (?:could not|couldn't|cannot|can't|did not|didn't) find\b[^.!?\n]{0,60}"
    r"\b(?:online|search|on amazon|on the web)\b", re.I)
_SAYS_CHECKED = re.compile(
    r"\bI(?:'ve| have)?\s+(?:just\s+)?(?:checked|verified|confirmed)\b"
    r"|\b(?:tool|my|a|the)\s+check\s+(?:has\s+)?(?:confirm|show|verif)", re.I)
_LICENCE_SAID = re.compile(
    r"\b(?:MIT|Apache|AGPL|LGPL|GPL|BSD|MPL)(?:[- ]?v?\d(?:\.\d)?|-\d-clause)?[- ]licen[cs]"
    r"|\blicen[cs]ed? (?:is |under )(?:the |an? )?(?:MIT|Apache|AGPL|LGPL|GPL|BSD|MPL)\b", re.I)
_READS_A_PAGE = ("web_search", "read_web", "read_page", "fetch_page", "browse",
                 "github_read_file", "github_scan", "github_search", "product_check",
                 "deep_research")


def _needs_web(question: str) -> bool:
    try:
        import jarvis_search
        return jarvis_search.wants_fresh(question)
    except Exception:                               # noqa: BLE001
        return False


def _web_signals(question: str, answer: str, ran: list, good: list) -> list:
    """The signs of a bad answer that can be read from the words and the tools."""
    said = str(answer or "").replace("\u2019", "'")
    read = any(s.get("ok") is True and any(str(s.get("tool", "")).startswith(t)
                                           for t in _READS_A_PAGE) for s in ran)
    out = []
    if read:
        return out
    needs = _needs_web(question) and not _says(CREATIVE_PATTERN, str(question or ""))
    if _HANDED_BACK.search(said):
        out.append((-35, "handed_back", "I handed it back to you instead of doing it"))
    if needs:
        out.append((-30, "no_search", "it needed a web search and I did not make one"))
    if _SAYS_SEARCHED.search(said):
        out.append((-35, "search_claimed", "I described a search I did not make"))
    elif _SAYS_CHECKED.search(said) and not good:
        out.append((-35, "check_claimed", "I said I checked, and nothing I ran worked"))
    if _LICENCE_SAID.search(said):
        out.append((-30, "licence_unread", "I did not read the licence I described"))
    return out


# --------------------------------------------------------------------------
#   Where, and the saved state
# --------------------------------------------------------------------------

def _dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:                               # noqa: BLE001
        return Path(os.path.expanduser("~")) / ".openjarvis"


def path() -> Path:
    env = os.environ.get("JARVIS_CONFIDENCE_FILE")
    return Path(env) if env else _dir() / "confidence.json"


def _fresh() -> dict:
    return {"show": "auto", "matters": list(DEFAULT_MATTERS), "words": [],
            "wording": "short", "second_opinion": "off", "lessons": [], "records": [], "next_id": 1}


#: Ratings made while "usage history" is off: kept in this process only, per
#: file path, and gone at restart. Nothing new reaches disk without that yes.
_SESSION: dict = {}


def _may_save() -> bool:
    """The owner's "usage history" switch (off until they turn it on). Any
    trouble reading it means no."""
    try:
        import jarvis_speed
        return bool(jarvis_speed.recording_on())
    except Exception:                               # noqa: BLE001
        return False


def _load() -> dict:
    out = _stored()
    out["records"] = out["records"] + [dict(r) for r in _SESSION.get(str(path()), [])]
    return out


def _stored() -> dict:
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return _fresh()
    except Exception:                               # noqa: BLE001 - missing/odd
        return _fresh()
    out = _fresh()
    if doc.get("show") in SHOW_MODES:
        out["show"] = doc["show"]
    if isinstance(doc.get("matters"), list):
        out["matters"] = [t for t in doc["matters"] if t in TOPICS]
    if isinstance(doc.get("words"), list):
        out["words"] = [str(w)[:40] for w in doc["words"] if str(w).strip()][:20]
    if doc.get("wording") in WORDINGS:
        out["wording"] = doc["wording"]
    if doc.get("second_opinion") in SECOND_OPINION_MODES:
        out["second_opinion"] = doc["second_opinion"]
    for key in ("lessons", "records"):
        if isinstance(doc.get(key), list):
            out[key] = [r for r in doc[key] if isinstance(r, dict)]
    try:
        out["next_id"] = max(1, int(doc.get("next_id") or 1))
    except (TypeError, ValueError):
        pass
    return out


def _save(doc: dict) -> None:
    doc["lessons"] = doc["lessons"][-MAX_LESSONS:]
    doc["records"] = doc["records"][-MAX_RECORDS:]
    p = path()
    # Records marked "mem" were made with the switch off: they stay out of the
    # file even if it is turned on later. Ratings saved before are kept.
    _SESSION[str(p)] = [r for r in doc["records"] if r.get("mem")]
    doc = dict(doc, records=[r for r in doc["records"] if not r.get("mem")])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, p)


# --------------------------------------------------------------------------
#   Settings (the same words in both apps and in chat)
# --------------------------------------------------------------------------

def settings() -> dict:
    with _LOCK:
        d = _load()
    return {"show": d["show"], "matters": d["matters"], "words": d["words"],
            "wording": d["wording"]}


def set_show(value: str) -> dict:
    return _set("show", str(value or "").strip().lower(), SHOW_MODES)


def set_wording(value: str) -> dict:
    return _set("wording", str(value or "").strip().lower(), WORDINGS)


def _set(key: str, value: str, allowed: tuple) -> dict:
    if value not in allowed:
        return {"ok": False, "say": f"I know these for that: {', '.join(allowed)}."}
    with _LOCK:
        d = _load()
        d[key] = value
        _save(d)
    return {"ok": True, "say": f"Confidence setting saved: {key} is now {value}."}


def set_matters(topics=None, words=None) -> dict:
    """Which kinds of answer count as "matters", plus extra words of the owner's."""
    with _LOCK:
        d = _load()
        if topics is not None:
            d["matters"] = [t for t in TOPICS if t in set(topics)]
        if words is not None:
            d["words"] = [str(w).strip().lower()[:40] for w in words
                          if str(w).strip()][:20]
        _save(d)
        say = ("What matters now: " + (", ".join(d["matters"] + d["words"]) or "nothing") + ".")
    return {"ok": True, "say": say}


# --------------------------------------------------------------------------
#   The evidence
# --------------------------------------------------------------------------

def kind_of(question: str, settings_doc: Optional[dict] = None) -> str:
    """health / money / code / legal / home / other, from the owner's words."""
    q = str(question or "").lower()
    risk = risk_of(q)
    if risk in SAFETY_KINDS:
        return "health"
    if not _says(CREATIVE_PATTERN, q):
        for k in TOPICS:
            # "chicken stock" is soup.
            if re.search(_TOPIC_WORDS[k], re.sub(r"\b(?:chicken|vegetable|beef|fish|bone|in) stock\b",
                                                 " ", q)):
                return k
    if risk:
        return risk
    for w in (settings_doc or {}).get("words", []):
        if w and w in q:
            return "custom"
    return "other"


def _ran(steps):
    return [s for s in (steps or ()) if isinstance(s, dict) and s.get("ran")]


def evidence(question: str, answer: str, steps=(), facts=(), verdict=None,
             history: Optional[dict] = None) -> list:
    """Checkable signals, each (points, code, reason). Never the model's feeling."""
    sig = []
    ran = _ran(steps)
    name = lambda s: str(s.get("tool", ""))                   # noqa: E731
    looked = [s for s in ran if s.get("ok") is True and name(s) in _LOOKUP_TOOLS]
    bad = [s for s in ran if s.get("ok") is not True]
    good = [s for s in ran if s.get("ok") is True and s not in looked]
    own = [s for s in good if name(s) in _OWN_READS]
    web = _web_signals(question, answer, ran, good)
    sig.extend(web)
    risk = risk_of(question)
    creative = _says(CREATIVE_PATTERN, str(question or "").lower())
    if looked:
        sig.append((+20, "looked_up",
                    "I searched, but did not check the answer against what I found"))
    elif not web and not creative and not _PLAIN_ARITHMETIC.fullmatch(str(question or "")):
        # A body or safety question is not answered by having read your own
        # things, and does not need a "what is" or "how much" to count.
        if risk in SAFETY_KINDS or (_NEEDS_FACTS.search(str(question or "")) and not own):
            sig.append((-25, "memory_only", "from memory, I didn't look it up"))
    # Never a point for a tool that merely worked (2026-12-31): setting a timer
    # proves nothing about an answer. Zero points, so it only words "how sure".
    if own and not looked:
        sig.append((0, "own_read", "I used what I read or worked out, and did not check it elsewhere"))
    elif good and not looked and not web:
        sig.append((0, "action_done",
                    "the tool reported it worked, and I did not check the result myself"))
    if bad:
        sig.append((-30, "tool_failed", "a tool I tried failed"))
    if re.search(r"\b(?:tests? (?:passed|pass)|all tests (?:pass|passed))\b",
                 str(answer or ""), re.I) and any(name(s) in ("shell_exec", "run_data_script")
                                                 for s in good):
        sig.append((+10, "test_passed", "the tests passed"))
    if isinstance(verdict, dict):
        if verdict.get("contradicts_fact"):
            sig.append((-40, "conflict", "it conflicts with something I saved about you"))
        elif verdict.get("unbacked_action") or verdict.get("did_what_asked") == "no":
            sig.append((-35, "check_failed", "my own second check found a problem"))
    if list(facts or ()):
        sig.append((+5, "facts", "it uses things I have saved about you"))
    if history and history.get("marked", 0) >= MIN_BAND:
        rate = history["wrong"] / history["marked"]
        if rate >= 0.3:
            sig.append((-15, "history_bad", "answers like this were marked wrong "
                        f"{history['wrong']} of {history['marked']} times"))
        elif rate <= 0.1:
            sig.append((+10, "history_good", "answers like this were usually marked right"))
    return sig


def score(signals) -> int:
    return max(0, min(100, 60 + sum(p for p, _c, _r in signals)))


def band(value: int, unsure_below: int = BASE_UNSURE_BELOW) -> str:
    if value < unsure_below - 20:
        return "not sure"
    if value < unsure_below:
        return "unsure"
    if value < unsure_below + 25:
        return "fairly sure"
    return "sure"


def reason_of(signals) -> str:
    neg = sorted((s for s in signals if s[0] < 0), key=lambda s: s[0])
    # a real check words it before a search, which is not one
    pos = sorted((s for s in signals if s[0] > 0), key=lambda s: (s[1] not in _CHECKS, -s[0]))
    zero = [s for s in signals if s[0] == 0]
    pick = neg[0] if neg else (pos[0] if pos else (zero[0] if zero else None))
    return pick[2] if pick else "nothing I could check either way"


#: The signals that mean something was really checked. A search is not one
#: (2026-01-02): nothing compares what it found with the answer.
_CHECKS = ("test_passed",)


def label_of(signals, unsure_below: int = BASE_UNSURE_BELOW) -> str:
    """The word. "Sure" and "fairly sure" need a real check behind them."""
    word = band(score(signals), unsure_below)
    # A strong warning (a failed tool, a claim nothing backs) is never "sure".
    if word in ("sure", "fairly sure") and any(p <= -30 for p, _c, _r in signals):
        return "unsure"
    if word in ("sure", "fairly sure") and not any(c in _CHECKS for _p, c, _r in signals):
        return "not checked"
    return word


# --------------------------------------------------------------------------
#   The owner's lessons: the line moves, visibly
# --------------------------------------------------------------------------

def unsure_below(kind: str, doc: Optional[dict] = None) -> int:
    d = doc or _load()
    delta = sum(int(x.get("delta", 0)) for x in d["lessons"]
                if x.get("kind") == kind and not x.get("undone"))
    return max(LINE_MIN, min(LINE_MAX, BASE_UNSURE_BELOW + delta))


def learn(direction: str, conversation_id: Optional[str] = None) -> dict:
    """"You should have been unsure" (more) / "You did not need to say that" (less),
    about the LAST answer's kind. Listed, undoable, local only."""
    with _LOCK:
        d = _load()
        rec = _last_record(d, conversation_id)
        if not rec:
            return {"ok": False, "say": "I have not given an answer yet that I could "
                                         "learn from."}
        kind = rec.get("kind", "other")
        before = unsure_below(kind, d)
        delta = STEP if direction == "more" else -STEP
        after = max(LINE_MIN, min(LINE_MAX, before + delta))
        if after == before:
            return {"ok": True, "say": "That is already as far as I will go for "
                                       f"{_kind_words(kind)}."}
        lesson = {"id": d["next_id"], "kind": kind, "delta": after - before,
                  "why": direction, "at": time.time(), "undone": False}
        d["next_id"] += 1
        d["lessons"].append(lesson)
        _save(d)
    what = "say so more often" if direction == "more" else "say so less often"
    return {"ok": True, "lesson": lesson["id"],
            "say": f"Got it. For {_kind_words(kind)} I will {what} when I am unsure. "
                   f"(Lesson {lesson['id']}; say \"forget confidence lesson "
                   f"{lesson['id']}\" to undo it.)"}


def _kind_words(kind: str) -> str:
    return {"other": "everyday answers", "custom": "the topics you named"}.get(
        kind, kind + " answers")


def lessons() -> list:
    with _LOCK:
        d = _load()
    return [{"id": x["id"], "kind": x["kind"], "delta": x["delta"],
             "undone": bool(x.get("undone"))} for x in d["lessons"]]


def undo(lesson_id) -> dict:
    with _LOCK:
        d = _load()
        for x in d["lessons"]:
            if str(x.get("id")) == str(lesson_id) and not x.get("undone"):
                x["undone"] = True
                _save(d)
                return {"ok": True, "say": f"Forgot confidence lesson {x['id']}."}
    return {"ok": False, "say": "I have no such lesson to forget."}


def undo_all() -> dict:
    with _LOCK:
        d = _load()
        n = sum(1 for x in d["lessons"] if not x.get("undone"))
        for x in d["lessons"]:
            x["undone"] = True
        _save(d)
    return {"ok": True, "say": f"Forgot {n} confidence lesson{'s' if n != 1 else ''}."}


def lessons_words() -> str:
    live = [x for x in lessons() if not x["undone"]]
    if not live:
        return "I have not learned anything about when to say how sure I am."
    lines = [f"- Lesson {x['id']}: {_kind_words(x['kind'])}, "
             f"{'say so more often' if x['delta'] > 0 else 'say so less often'}"
             for x in live]
    return "What I learned about saying how sure I am:\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   Deciding, and the sentence
# --------------------------------------------------------------------------

def matters(kind: str, question: str = "", doc: Optional[dict] = None) -> bool:
    d = doc or _load()
    if kind in d["matters"]:
        return True
    q = str(question or "").lower()
    return any(w and w in q for w in d["words"])


def sentence(label: str, reason: str, wording: str = "short") -> str:
    if wording == "long":
        return (f"How sure I am: {label}. Why: {reason}. This comes from what I "
                f"could check, not from how confident I sound.")
    return f"{label.capitalize()}: {reason}."


def assess(question: str, answer: str, steps=(), facts=(), verdict=None,
           conversation_id: Optional[str] = None) -> dict:
    """Score the answer, remember it (ids, kind and score - never the words)."""
    with _LOCK:
        d = _load()
        kind = kind_of(question, d)
        hist = _history(d, kind)
        sig = evidence(question, answer, steps, facts, verdict, hist)
        val = score(sig)
        line = unsure_below(kind, d)
        lab = label_of(sig, line)
        risk = risk_of(question)
        looked = any(c == "looked_up" for _p, c, _r in sig)
        rec = {"at": time.time(), "kind": kind, "score": val, "band": lab,
               "reason": reason_of(sig), "matters": matters(kind, question, d),
               "unsure": val < line, "line": line,
               "advice": ADVICE.get(risk, ""),
               # a body or safety question where a search is all that was done:
               # shown as if unsure, since the search proves nothing
               "searched_only": looked and risk in SAFETY_KINDS,
               # which chat it was in, so "how sure are you?" stays in it
               "conv": str(conversation_id or ""),
               # a tool did the job (a read of your own things, or an action)
               "grounded": any(c in ("own_read", "action_done") for _p, c, _r in sig),
               # a strong warning (a failed tool, a claim nothing backs, a
               # saved-memory conflict): "Tell me less" never hides it
               "warn": any(p <= -30 for p, _c, _r in sig)}
        if not _may_save():
            rec["mem"] = True
        d["records"].append(rec)
        _save(d)
    return dict(rec, wording=d["wording"], show=d["show"])


def _told_less() -> bool:
    """The owner's "Tell me less" switch: the line then comes only for a
    warning or an unsure answer."""
    try:
        import jarvis_manner
        return jarvis_manner.touch_enabled("just_results") is True
    except Exception:                               # noqa: BLE001
        return False


def should_show(a: dict) -> bool:
    """Unprompted: only when unsure or when it matters. Never for a plain
    confident answer."""
    mode = a.get("show")
    if mode in ("never", "asked"):
        return False
    unsure = bool(a["unsure"] or a.get("searched_only"))
    if _told_less() and not (unsure or a.get("warn")):
        return False
    if mode == "unsure":
        return unsure
    # Unasked, only a warning is said: never "fairly sure" or "sure". "Not
    # checked" is said when it matters and nothing did the job (a line after
    # every routine read or action would be noise), unless the owner has taught
    # "say so less often" for that kind.
    worth = a["band"] in ("unsure", "not sure") or (
        a["band"] == "not checked" and not a.get("grounded")
        and a.get("line", BASE_UNSURE_BELOW) >= BASE_UNSURE_BELOW)
    if mode == "matters":
        return bool(a["matters"] and (worth or a.get("searched_only")))
    return bool(unsure or (a["matters"] and worth))


def line_for(a: dict) -> str:
    line = sentence(a["band"], a["reason"], a.get("wording", "short"))
    return f"{line} {a['advice']}" if a.get("advice") else line


#: True when the last answer was NOT rated (a private, screen or crisis reply,
#: or a quick command). "How sure are you?" must not then rate an older one.
#: Kept for each chat, and once for a request that names none. This process only.
_UNRATED = False
_UNRATED_CHATS: set = set()
UNRATED_SAY = ("I didn't rate that last answer, so I can't say how sure I am about "
               "it. Ask me the question again and I'll tell you.")


def not_rated(conversation_id: Optional[str] = None) -> None:
    global _UNRATED
    _UNRATED = True
    if conversation_id:
        _UNRATED_CHATS.add(str(conversation_id))


def _unrated(conversation_id: Optional[str]) -> bool:
    return str(conversation_id) in _UNRATED_CHATS if conversation_id else _UNRATED


def _last_record(d: dict, conversation_id: Optional[str]) -> Optional[dict]:
    """The newest rated answer in this chat (any chat, when none is named)."""
    for r in reversed(d["records"]):
        if not conversation_id or r.get("conv") == str(conversation_id):
            return r
    return None


def very_low(question: str, answer: str, steps=()) -> bool:
    """Is this answer well under the "unsure" line ("not sure")? Reads only;
    nothing is recorded. Never raises."""
    try:
        if not str(answer or "").strip():
            return False
        with _LOCK:
            d = _load()
        sig = evidence(question, answer, steps)
        return band(score(sig), unsure_below(kind_of(question, d), d)) == "not sure"
    except Exception:                               # noqa: BLE001
        return False


def after_answer(question: str, answer: str, steps=(), facts=(), verdict=None,
                 conversation_id: Optional[str] = None) -> str:
    """The one line to add after an answer ("" for most answers). Fails quiet."""
    try:
        if not str(answer or "").strip():
            return ""
        global _UNRATED
        a = assess(question, answer, steps, facts, verdict, conversation_id)
        _UNRATED = False
        _UNRATED_CHATS.discard(str(conversation_id or ""))
        return line_for(a) if should_show(a) else ""
    except Exception:                               # noqa: BLE001
        return ""


def how_sure(conversation_id: Optional[str] = None) -> str:
    """"How sure are you?" - always answers, from the last answer's evidence."""
    with _LOCK:
        d = _load()
    if d["show"] == "never":
        return ("Showing how sure I am is switched off. Say \"set confidence to "
                "auto\" to turn it back on.")
    if not d["records"]:
        return "I have not answered anything yet, so there is nothing to rate."
    r = _last_record(d, conversation_id)
    if r is None:
        return "I have not rated an answer in this chat yet, so I can't say."
    return sentence(r["band"], r["reason"], d["wording"])


# --------------------------------------------------------------------------
#   Calibration: honest, from the owner's own marks
# --------------------------------------------------------------------------

def _marks_for(records) -> list:
    """Pair each record with the owner's mark, by time. (record, mark|None)."""
    try:
        import jarvis_feedback as F
        from contextlib import closing
        with closing(F._connect()) as c:
            turns = c.execute("SELECT turn_id, created FROM turns ORDER BY created"
                              ).fetchall()
            marks = {t["turn_id"]: F._current_mark(c, t["turn_id"]) for t in turns}
    except Exception:                               # noqa: BLE001
        return [(r, None) for r in records]
    used, out = set(), []
    for r in records:
        best = None
        for t in turns:
            if t["turn_id"] in used:
                continue
            gap = r["at"] - t["created"]
            if 0 <= gap <= LINK_WINDOW and (best is None or gap < r["at"] - best["created"]):
                best = t
        if best:
            used.add(best["turn_id"])
            m = marks.get(best["turn_id"])
            out.append((r, m if m in ("right", "wrong") else None))
        else:
            out.append((r, None))
    return out


def _history(d: dict, kind: str) -> dict:
    pairs = [(r, m) for r, m in _marks_for([x for x in d["records"]
                                             if x.get("kind") == kind]) if m]
    return {"marked": len(pairs), "wrong": sum(1 for _r, m in pairs if m == "wrong")}


def calibration() -> dict:
    with _LOCK:
        d = _load()
    pairs = [(r, m) for r, m in _marks_for(d["records"]) if m]
    groups = {"high": [], "low": []}
    for r, m in pairs:
        groups["high" if r["band"] in ("sure", "fairly sure") else "low"].append(m)
    out = {"marked": len(pairs), "enough": len(pairs) >= MIN_MARKED}
    for k, ms in groups.items():
        out[k] = {"marked": len(ms), "right": sum(1 for m in ms if m == "right")}
    return out


def calibration_words() -> str:
    c = calibration()
    if not c["enough"]:
        return (f"Too little data to say how reliable my confidence is: only "
                f"{c['marked']} of my answers have a right or wrong mark from you "
                f"(I need at least {MIN_MARKED}). Mark answers right or wrong and "
                "ask me again.")
    parts = []
    for key, name in (("high", "sure or fairly sure"),
                      ("low", "not checked, unsure or not sure")):
        g = c[key]
        if g["marked"] < MIN_BAND:
            parts.append(f"Answers I called {name}: too few marked ({g['marked']}) "
                         "to say.")
        else:
            parts.append(f"Answers I called {name} were marked right {g['right']} of "
                         f"{g['marked']} times.")
    return ("\n".join(parts) + "\n(Each answer is matched to your mark by time, so a "
                               "few may be paired wrongly.)")


# --------------------------------------------------------------------------
#   A cloud second opinion (the owner's ask, 2026-12-21)
# --------------------------------------------------------------------------
#
# For a low-confidence or high-stakes answer Atlas may OFFER a cloud second
# opinion. This block is the evidence and wording only: it sends nothing. The
# sender is whatever the caller injects, and that sender must be the existing
# cloud path - its switch, money cap, Lockdown, secret scanning and approval
# card - and must send ONLY the question plus minimal context, never memory,
# email, files or credentials. Off unless the owner turns it on; "auto" skips
# the per-answer yes ONLY if the owner chose it, and never skips a card the
# gate itself raises.
#
# Two models agreeing is not proof (they share mistakes), so agreement raises
# the answer ONE step and never above "fairly sure". Disagreement lowers it one
# step and both answers are shown. The cost is recorded.

SECOND_OPINION_MODES = ("off", "ask", "auto")
CLOUD_LABEL = "checked with a cloud model"
_LADDER = ("not sure", "unsure", "fairly sure", "sure")
AGREE_CEILING = "fairly sure"


def set_second_opinion(value: str) -> dict:
    out = _set("second_opinion", str(value or "").strip().lower(), SECOND_OPINION_MODES)
    if out.get("ok") and str(value).strip().lower() != "off":
        out["say"] += (" The part that asks a cloud model is not built yet, so nothing is "
                       "sent to the cloud.")
    return out


def second_opinion_mode() -> str:
    with _LOCK:
        v = _load().get("second_opinion")
    return v if v in SECOND_OPINION_MODES else "off"


def wants_second_opinion(a: dict) -> bool:
    """Offer one only when it is switched on and the answer is shaky or
    high-stakes. Never for a confident ordinary answer."""
    if second_opinion_mode() == "off" or a.get("show") == "never":
        return False
    return bool(a.get("unsure") or (a.get("matters") and a.get("band") != "sure"))


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9$.]+", str(text or "").lower()) if len(w) > 2}


def same_answer(local: str, cloud: str) -> bool:
    """A plain agreement test: the same numbers, and enough of the same words.
    A caller may pass a stronger one (the local model as judge) to `compare`."""
    nums = lambda t: set(re.findall(r"\d+(?:[.,]\d+)?", str(t or "")))   # noqa: E731
    if nums(local) != nums(cloud):
        return False
    a, b = _words(local), _words(cloud)
    if not (a and b):
        return " ".join(str(local).lower().split()) == " ".join(str(cloud).lower().split())
    return bool(a and b) and len(a & b) / len(a | b) >= 0.4


def compare(a: dict, local: str, cloud: str, cost=None, judge=None) -> dict:
    """Fold the cloud's answer into the assessment: one step up (capped) when
    they agree, one step down when they do not. Records the cost."""
    agree = bool((judge or same_answer)(local, cloud))
    i = _LADDER.index(a["band"]) if a.get("band") in _LADDER else 1
    if agree:
        new = _LADDER[min(i + 1, _LADDER.index(AGREE_CEILING))] if i < _LADDER.index(AGREE_CEILING) else a["band"]
        reason = "a cloud model gave the same answer (two models can share a mistake)"
    else:
        new = _LADDER[max(i - 1, 0)]
        reason = "a cloud model answered differently"
    out = dict(a, band=new, reason=reason, agree=agree, checked=True,
               cloud_cost=cost, cloud_answer=None if agree else str(cloud or "")[:2000])
    with _LOCK:
        d = _load()
        if d["records"]:
            d["records"][-1].update({"band": new, "cloud_checked": True,
                                     "cloud_agree": agree, "cloud_cost": cost})
            _save(d)
    return out


def second_opinion_line(r: dict, local: str = "") -> str:
    tag = f"{r['band'].capitalize()} ({CLOUD_LABEL}): {r['reason']}."
    if r.get("agree") or not r.get("cloud_answer"):
        return tag
    return (tag + "\nWhat I first said: " + str(local or "")[:600]
            + "\nWhat the cloud model said: " + r["cloud_answer"][:600])


# --------------------------------------------------------------------------
#   Chat sentences (jarvis_quick calls handle())
# --------------------------------------------------------------------------

_SHOW_WORDS = {"always": "auto", "auto": "auto", "unsure": "unsure",
               "matters": "matters", "asked": "asked", "never": "never",
               "off": "never", "automatic": "auto"}


# Everyday wording for the five levels (field test, 2026-12-23: "only tell me
# how sure you are when you are unsure" went to the model, which said there was
# no such setting). Every pattern is a whole sentence.
_ABOUT = (r"(?:how (?:sure|certain|confident) you are|your confidence(?: line)?|"
          r"the confidence(?: line| note)?)")
_SAY = r"(?:tell me|say|show me|show|mention)"
_UNSURE = (r"(?:when|if) you(?: are|'re|re) (?:unsure|uncertain|not (?:very |that )?"
           r"(?:sure|certain|confident))(?: about (?:it|something|an answer))?")
_MATTERS = (r"(?:(?:when|if|where) (?:it (?:really )?matters|it(?: is|'s) important)|"
            r"(?:on|for|about) (?:the )?(?:important|serious) "
            r"(?:things|stuff|questions|answers))")
_ASKED = r"(?:(?:when|if) i ask(?: you)?(?: for it)?|when asked)"
_STOP = r"(?: any ?more| again| from now on)?"
_LEVELS = (
    ("asked", rf"(?:only|just) {_SAY}(?: me)?(?: {_ABOUT}| it) {_ASKED}"),
    ("asked", rf"(?:don't|dont|do not) {_SAY}(?: me)? {_ABOUT} unless i ask(?: you)?"),
    ("auto", rf"(?:only |just )?{_SAY}(?: me)? {_ABOUT} {_UNSURE} or {_MATTERS}"),
    ("unsure", rf"(?:only|just) {_SAY}(?: me)?(?: {_ABOUT}| it| so)? (?:only )?{_UNSURE}"),
    ("unsure", rf"{_SAY}(?: me)? {_ABOUT} (?:only|just) {_UNSURE}"),
    ("matters", rf"(?:only|just) {_SAY}(?: me)? {_ABOUT} {_MATTERS}"),
    ("matters", rf"{_SAY}(?: me)? {_ABOUT} (?:only|just) {_MATTERS}"),
    ("never", rf"(?:stop|quit) (?:telling me|saying|showing me|showing|mentioning) "
              rf"{_ABOUT}{_STOP}"),
    ("never", rf"(?:don't|dont|do not|never) {_SAY}(?: me)? {_ABOUT}{_STOP}"),
    ("never", r"(?:(?:turn|switch) off|hide|disable) (?:the )?confidence(?: line| notes?)?"),
    ("never", r"(?:(?:turn|switch) (?:the )?confidence(?: line| notes?)? off|"
              r"no more confidence (?:lines?|notes?))"),
    ("auto", r"(?:(?:turn|switch) (?:the )?confidence(?: line)?(?: back)? on|"
             r"(?:turn|switch) (?:back )?on (?:the )?confidence(?: line)?)"),
    ("auto", rf"(?:(?:start )?telling me|{_SAY}(?: me)?) {_ABOUT} again"),
)
_LEVEL_SAID = {
    "auto": "I'll say how sure I am when I'm unsure or when it matters.",
    "unsure": "I'll only say how sure I am when I'm unsure.",
    "matters": "I'll only say how sure I am when it matters.",
    "asked": "I'll only say how sure I am when you ask.",
    "never": "I won't say how sure I am.",
}


def _level(s: str) -> str:
    """The show level an everyday sentence asks for, or ""."""
    s = s.replace("\u2019", "'")
    s = re.sub(r"^(?:(?:(?:hey )?(?:atlas)|please|from now on|"
               r"(?:can|could|would|will) you)[, ]+)+", "", s)
    s = re.sub(r"(?:,? please|,? thanks| from now on)+$", "", s)
    for level, pattern in _LEVELS:
        if re.fullmatch(pattern, s):
            return level
    return ""


def _route(low: str, conversation_id: Optional[str] = None):
    """The action a confidence sentence means (a no-argument callable), or None."""
    s = " ".join(str(low or "").lower().split()).rstrip("?.! ")
    if re.fullmatch(r"how sure are you(?: about that)?|how confident are you"
                    r"(?: about that)?", s):
        return lambda: (UNRATED_SAY if _unrated(conversation_id)
                        and settings()["show"] != "never"
                        else how_sure(conversation_id))
    if re.fullmatch(r"you should have been (?:more )?unsure(?: about that)?|"
                    r"you should have told me you (?:were|weren't) sure|"
                    r"you should have said you were not sure", s):
        return lambda: (UNRATED_SAY if _unrated(conversation_id)
                        else learn("more", conversation_id)["say"])
    if re.fullmatch(r"you did(?: not|n't) need to say that|"
                    r"you did(?: not|n't) need to tell me how sure you were|"
                    r"i did(?: not|n't) need (?:to know )?(?:how sure|that)", s):
        return lambda: (UNRATED_SAY if _unrated(conversation_id)
                        else learn("less", conversation_id)["say"])
    if re.fullmatch(r"how (?:good|accurate|reliable) is your confidence|"
                    r"how often are you right when you are sure", s):
        return lambda: calibration_words()
    if re.fullmatch(r"(?:show|what did you learn about) (?:me )?(?:your )?"
                    r"(?:confidence lessons|how sure you are)|"
                    r"what have you learned about saying how sure you are", s):
        return lambda: lessons_words()
    m = re.fullmatch(r"forget confidence lesson (\d+)", s)
    if m:
        return lambda: undo(m.group(1))["say"]
    if re.fullmatch(r"forget (?:all )?(?:your )?confidence lessons", s):
        return lambda: undo_all()["say"]
    level = _level(s)
    if level:
        return lambda: (_LEVEL_SAID[level] if set_show(level)["ok"]
                        else "I could not save that.")
    m = re.fullmatch(r"(?:set |turn )?confidence (?:to |is )?(\w+)", s)
    if m and m.group(1) in _SHOW_WORDS:
        return lambda: set_show(_SHOW_WORDS[m.group(1)])["say"]
    m = re.fullmatch(r"(?:set )?confidence cloud (?:check|second opinion) (?:to )?(off|ask|auto)", s)
    if m:
        return lambda: set_second_opinion(m.group(1))["say"]
    m = re.fullmatch(r"(?:set )?confidence wording (?:to )?(short|long)", s)
    if m:
        return lambda: set_wording(m.group(1))["say"]
    m = re.fullmatch(r"(?:set )?confidence matters(?: for| to)? (.+)", s)
    if m:
        items = [x.strip() for x in re.split(r",| and ", m.group(1)) if x.strip()]
        topics = [x for x in items if x in TOPICS]
        extra = [x for x in items if x not in TOPICS]
        return lambda: set_matters(topics, extra)["say"]
    if re.fullmatch(r"(?:show |what are )?(?:my )?confidence settings", s):
        t = settings()
        return lambda: (f"Confidence: show is {t['show']}; it matters for "
                f"{', '.join(t['matters'] + t['words']) or 'nothing'}; wording is "
                f"{t['wording']}.")
    return None


def handle_matches(low: str) -> bool:
    """True when the sentence is a confidence one (nothing is done)."""
    return _route(low) is not None


def handle(low: str, conversation_id: Optional[str] = None) -> Optional[str]:
    """Do what a confidence sentence means and return the reply; None if it is not one."""
    act = _route(low, conversation_id)
    return act() if act else None
