"""jarvis_cloud_check.py - two small, honest helpers for cloud escalation.

WHAT THIS IS, IN PLAIN WORDS
Atlas answers on this PC first. Until now the cloud was offered because a
question LOOKED long (a word counter, `jarvis_router.complexity`), not because
the local answer was actually bad. This module adds the missing half, in two
pure functions that open no socket, read no file and write nothing:

  answer_verdict(question, answer, finish_reason="")
      "Was the answer this PC just gave good enough?" A cheap, deterministic
      check on the ANSWER (no model call): blank, cut off mid-thought, stuck in
      a loop, or the model saying it cannot / does not know. Used by
      `jarvis_router.choose(local_answer=...)` so the cloud is offered when the
      local answer FAILED, not merely when the question was long. It is a word
      check, not understanding: it says "looks wrong", and it can miss a wrong
      answer that sounds confident. It can never lift a privacy gate - those
      all run first in choose().

  what_leaves(question, lane="")
      "Exactly what would leave this PC if the owner says yes?" The newest
      question word for word, how long it is, and a plain list of what does NOT
      go (memory, earlier turns, files, email, tools, the screen). When the
      question itself could not go (a private topic, a pasted secret) it says
      so and `can_send` is False. The apps show this before any cloud send
      (the owner's ruling of 2026-12-11: always, even with the standing
      switch on).

Both fail toward "stay local": an unreadable input is "no verdict", never a yes.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Optional

#: Said by a model that gave up. Matched only near the START of the answer or
#: when the whole answer is short, so a long, useful answer that happens to
#: mention "I'm not sure about the date" is not condemned for one sentence.
_GAVE_UP = re.compile(
    r"\b(?:i\s+(?:do\s*n[o']?t|don't|cannot|can't|can\s+not|am\s+unable\s+to|"
    r"'m\s+unable\s+to|am\s+not\s+able\s+to)\s+(?:know|have\s+(?:enough|access|that)|"
    r"help|answer|provide|find|see|tell)|"
    r"i'?m\s+not\s+sure|i\s+am\s+not\s+sure|i'?m\s+sorry,?\s+but\s+i\s+(?:can|do)|"
    r"as\s+an\s+ai(?:\s+language\s+model)?,?\s+i|no\s+idea)\b", re.I)

_SHORT = 400
_HEAD = 160

#: What never goes with a cloud question, as the apps read it to the owner.
NOT_SENT = (
    "your saved memory",
    "your earlier messages in this chat",
    "files, email, notes and the calendar",
    "your screen or any picture",
    "passwords, keys and account details",
    "anything the tools on this PC read",
)


@dataclass
class Verdict:
    ok: bool
    reason: str      # machine word: "ok", "empty", "cut_off", "loop", "gave_up", "unreadable"
    words: str       # one plain sentence for the owner

    def as_dict(self) -> dict:
        return asdict(self)


def _loops(text: str) -> bool:
    lines = [ln.strip().lower() for ln in text.splitlines() if len(ln.strip()) >= 8]
    if len(lines) >= 4 and max(Counter(lines).values()) >= 4:
        return True
    words = text.lower().split()
    if len(words) >= 40:
        for size in (3, 4, 5):
            grams = [" ".join(words[i:i + size]) for i in range(len(words) - size + 1)]
            if grams and max(Counter(grams).values()) >= 8:
                return True
    return False


def answer_verdict(question, answer, finish_reason="") -> Verdict:
    """Is this local answer good enough? Never raises; unsure reads as FAILED
    only for the shapes below, and as OK for everything else."""
    try:
        text = str(answer or "").strip()
        finish = str(finish_reason or "").strip().lower()
        if not text:
            return Verdict(False, "empty", "The local answer came back blank.")
        if finish == "length":
            return Verdict(False, "cut_off", "The local answer was cut off before it finished.")
        if _loops(text):
            return Verdict(False, "loop", "The local answer got stuck repeating itself.")
        head = text[:_HEAD]
        if _GAVE_UP.search(head) or (len(text) <= _SHORT and _GAVE_UP.search(text)):
            return Verdict(False, "gave_up", "The local model said it could not answer this one.")
        return Verdict(True, "ok", "The local answer looks complete.")
    except Exception:
        return Verdict(False, "unreadable", "The local answer could not be checked.")



# ---------------------------------------------------------------------------
#   Names and contact details (2026-12-27, the owner's "All of the above")
#
# Before words go to a cloud AI, Atlas looks for people's names and contact
# details and asks first: send, take them out, or keep it here. Patterns and a
# list of common first names plus the people saved in memory, never a model's
# guess. IT WILL MISS SOME (a rare name in the middle of a sentence), so the
# owner still sees every word before it goes.
# ---------------------------------------------------------------------------
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
#: Nine or more digits with the usual separators, or a local "555-1234".
_PHONE = re.compile(r"(?<![\w.])\+?\d(?:[\s().-]{0,2}\d){8,}(?![\w])"
                    r"|(?<![\w.$£€-])\d{3}[-.]\d{4}(?![\w.-]*\d)")
_ADDRESS = re.compile(
    r"\b\d{1,5}[A-Za-z]?\s+(?:[A-Za-z][A-Za-z'-]*\s+){1,3}"
    r"(?:street|st|avenue|ave|road|rd|lane|ln|drive|dr|boulevard|blvd|court|ct|way|"
    r"place|pl|terrace|close|crescent|parkway|pkwy|highway|hwy)\b\.?"
    r"|\b(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|"
    r"N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\s+\d{5}(?:-\d{4})?\b"
    r"|\b[A-Z]{1,2}\d[A-Z\d]?\s+\d[A-Z]{2}\b", re.I)
_NAME_WORD = r"[A-Z][a-z]+(?:['-][A-Z]?[a-z]+)?"
#: "Dr. Patel", "Mrs Jones"
_TITLED = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof)\.?\s+(" + _NAME_WORD +
                     r"(?:\s+" + _NAME_WORD + r")?)")
#: "my sister Sam", "our tenant, Priya"
_RELATION = re.compile(
    r"\b(?i:my|our|his|her|their)\s+(?:(?i:new|old|former|ex)\s+)?"
    r"(?i:son|daughter|child|kid|wife|husband|partner|girlfriend|boyfriend|fiance|"
    r"fiancee|mum|mom|dad|mother|father|sister|brother|aunt|uncle|cousin|niece|"
    r"nephew|grandma|grandpa|grandmother|grandfather|friend|neighbou?r|boss|manager|"
    r"colleague|coworker|assistant|client|customer|tenant|landlord|doctor|dentist|"
    r"teacher|student|roommate|flatmate|nanny|babysitter)(?:'s)?,?\s+"
    r"(" + _NAME_WORD + r"(?:\s+" + _NAME_WORD + r")?)")
#: Common first names, only when written with a capital. Words that are also
#: everyday words (Will, May, Mark, Hope, Grace, April, Bill, Rich, Art) are left
#: out on purpose.
_FIRST_NAMES = frozenset("""
aaron abdul abigail adam adrian ahmed aidan aisha alan albert alejandro alex
alexander alexis alice alicia alison allan allison amanda amber amelia amir amy
ana andrea andrew angela anita ann anna anne annie anthony antonio aria ariana
arthur ashley ashok audrey austin ava barbara beatriz becky ben benjamin beth
betty beverly bianca blake bob bobby brandon brenda brian brianna bridget brittany
brooke bruce bryan caleb cameron camila carl carla carlos carmen carol caroline
carrie casey catherine cathy cecilia charles charlie charlotte chelsea chen cheryl
chloe chris christian christina christine christopher cindy claire clara claudia
cody colin connor courtney craig cristina crystal cynthia daisy dakota dana
daniel daniela danielle darren dave david deborah debra delia denise dennis derek
diana diane diego dolores dominic don donald donna dora dorothy doug douglas
dustin dylan eddie edgar edward eileen elaine eleanor elena eli elijah elisa
elizabeth ella ellen ellie elliot emily emma enrique eric erica erik erin ernest
esther ethan eugene eva evan evelyn fatima felicia felix fernando fiona florence
frances francesca francisco frederick gabriel gabriela gail gary gavin gemma
geoffrey george gerald gina gloria gordon graham grant greg gregory gwen hailey
hannah harold harper harriet harry hassan hayden hazel heather heidi helen henry
holly howard hugh hunter ian ibrahim imani imran irene isaac isabel isabella
isaiah ivan jack jackie jackson jacob jacqueline jade jake james jamie jan jane
janet janice jared jasmine jason javier jay jayden jean jeff jeffrey jenna
jennifer jenny jeremy jerome jerry jesse jessica jesus jill jim jimmy joan joanna
jocelyn jodie joe joel joey john johnny jon jonathan jordan jorge jose joseph
josephine josh joshua juan juanita judith judy julia julian juliana julie julio
justin kaitlyn kara karen karina kate katelyn katherine kathleen kathryn kathy
katie katrina kayla keith kelly kelsey ken kendra kenneth kevin kim kimberly
kirsten krista kristen kristin kristina kyle lacey lara larry latoya laura
lauren lawrence leah lee leo leon leonard leslie levi liam lila lillian lily
linda lindsay lisa liz logan lois lorena lori lorraine louis louise lucas lucia
lucille lucy luis luke lydia lynn mabel mackenzie maddie madeline madison maggie
malcolm mandy manuel marc marcia marco marcus margaret margarita maria mariah
marie marilyn mario marisa marissa marjorie marlene marsha martha martin marvin
mary mason mateo matilda matt matthew maureen maurice maxine maya megan meghan
melanie melinda melissa melody mercedes meredith mia michael michaela michelle
miguel mike mikayla mila mildred miles miranda miriam misty mitchell mohamed
mohammed molly mona monica morgan muhammad murray nadia nancy naomi natalia
natalie natasha nathan nathaniel neil nelson nia nicholas nick nicole nikki nina
noah noel nora norma norman olga oliver olivia omar oscar owen paige pam pamela
paola parker pat patricia patrick paul paula pauline pedro peggy penny perry
peter philip phillip phoebe phyllis pippa preston priya quentin quinn rachel
rafael raj ralph ramon randall randy raquel raul ray raymond reba rebecca reed
reese regina renee reuben rex rhonda ricardo richard rick ricky rita rob robert
roberta roberto robin rochelle rodney rodrigo roger roland roman ron ronald
rosa rosalie rosemary ross rowan roxanne roy ruben ruby rudy russell ruth ryan
sabrina sadie sally salma sam samantha samir samuel sandra sandy sanjay santiago
sara sarah sasha savannah scarlett scott sean sebastian selena serena sergio
seth shane shannon shari sharon shaun shawn sheila shelby shelly sheri sherry
shirley sidney sierra silvia simon sofia sonia sonya sophia sophie spencer stacey
stacy stanley stefan stella stephanie stephen sterling steve steven stuart sue
summer susan suzanne sydney sylvia tabitha tamara tami tammy tanisha tanya tara
tasha taylor ted teresa teri terrance terrence terri terry tess tessa thelma
theodore theresa thomas tiffany tim timothy tina toby todd tom tommy toni tony
tonya tracey traci tracy travis trent trevor tricia trisha tristan troy tucker
tyler tyrone ursula valentina valerie vanessa vera vernon veronica vicki vickie
vicky victor victoria vince vincent violet virginia vivian wade walter wanda
warren wayne wendy wesley whitney wilbur wiley william willie willow wilma
winifred winston wyatt xavier ximena yasmin yolanda yusuf yvette yvonne zachary
zack zane zara zoe zoey
""".split())
_CAP_WORD = re.compile(r"\b" + _NAME_WORD + r"\b")
#: Memory names that are also everyday words are matched only with a capital.
_COMMON_WORDS = frozenset("will may mark bill rich art hope grace april june max "
                          "rose sky joy chase hunter faith".split())

PRIVATE_LABELS = {"name": "a name", "email": "an email address",
                  "phone": "a phone number", "address": "a street address"}
PRIVATE_PLACEHOLDERS = {"name": "[name]", "email": "[email address]",
                        "phone": "[phone number]", "address": "[address]"}


def known_names() -> list:
    """The people saved in memory (names, other names and nicknames), read on
    this PC only. [] when memory cannot be read: the patterns still run."""
    try:
        import jarvis_memory
        st = jarvis_memory.store()
        try:
            view = st.entities_view(limit=500, topics="all")
        except TypeError:
            view = st.entities_view(limit=500)
    except Exception:
        return []
    out = []
    for e in (view or {}).get("entities") or []:
        if not isinstance(e, dict) or e.get("kind") != "person":
            continue
        for n in [e.get("name")] + list(e.get("also") or []):
            if isinstance(n, str) and len(n.strip()) >= 2:
                out.append(n.strip())
    return out


def find_private(text, names=None) -> list:
    """[{"kind", "text", "start", "end"}] in order, never overlapping.
    `names` are extra names to look for (None reads the people in memory)."""
    s = str(text or "")
    if names is None:
        names = known_names()
    spans = []
    for kind, rx in (("email", _EMAIL), ("address", _ADDRESS), ("phone", _PHONE)):
        for m in rx.finditer(s):
            spans.append((m.start(), m.end(), kind))
    for rx in (_TITLED, _RELATION):
        for m in rx.finditer(s):
            spans.append((m.start(1), m.end(1), "name"))
    for m in _CAP_WORD.finditer(s):
        if m.group(0).lower() in _FIRST_NAMES:
            end = m.end()
            nxt = re.match(r"\s+(" + _NAME_WORD + r")\b", s[end:])
            if nxt and nxt.group(1).lower() not in _COMMON_WORDS:
                end += nxt.end()
            spans.append((m.start(), end, "name"))
    for name in names or []:
        name = str(name).strip()
        if len(name) < 2:
            continue
        rx = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)
        for m in rx.finditer(s):
            if name.lower() in _COMMON_WORDS and not m.group(0)[0].isupper():
                continue
            spans.append((m.start(), m.end(), "name"))
    spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out, last = [], -1
    for a, b, kind in spans:
        if a < last:
            continue
        out.append({"kind": kind, "text": s[a:b], "start": a, "end": b})
        last = b
    return out


def redact(text, found) -> str:
    """`text` with each found piece replaced by a plain placeholder."""
    s = str(text or "")
    for f in sorted(found or [], key=lambda f: -f["start"]):
        s = s[:f["start"]] + PRIVATE_PLACEHOLDERS[f["kind"]] + s[f["end"]:]
    return s


def private_sentence(found) -> str:
    """"This has a name (Priya) and a phone number." "" when nothing was found."""
    if not found:
        return ""
    bits, seen = [], set()
    for f in found:
        if f["kind"] == "name":
            bit = f"a name ({f['text']})"
        else:
            bit = PRIVATE_LABELS[f["kind"]]
        if bit.lower() not in seen:
            seen.add(bit.lower())
            bits.append(bit)
    if len(bits) > 1:
        return "This has " + ", ".join(bits[:-1]) + " and " + bits[-1] + "."
    return f"This has {bits[0]}."


# ---------------------------------------------------------------------------
#   "Don't send my names to the cloud" inside a message
# ---------------------------------------------------------------------------
_TO_CLOUD = (r"(?:to|with)\s+(?:the |a |any |your )?(?:cloud(?:\s+(?:ai|model|brain|help|"
             r"service))?|deepseek|openai|chat\s?gpt|online ai|internet ai)")
_LEAVE_OUT = (
    re.compile(r"\b(?:but\s+|and\s+)?(?:please\s+)?(?:don'?t|do not|never)\s+(?:ever\s+)?"
               r"(?:send|share|include|tell|forward|upload|give|put)\s+(?P<what>[^.?!;,\n]{1,60}?)"
               r"\s+" + _TO_CLOUD, re.I),
    re.compile(r"\b(?:but\s+|and\s+)?(?:please\s+)?keep\s+(?P<what>[^.?!;,\n]{1,60}?)\s+"
               r"(?:local|private|on (?:my|this|the) (?:pc|computer|phone|machine)|"
               r"out of (?:the )?cloud|off (?:the )?cloud)\b", re.I),
)
#: Already a whole-message "keep it here" (jarvis_router's keep-local rules).
_WHOLE = re.compile(r"^(?:this|it|that|everything|anything|any of (?:this|that|it)|"
                    r"this (?:chat|conversation|question|one))$", re.I)
_CATEGORIES = (
    (re.compile(r"\bnames?\b", re.I), ("name",)),
    (re.compile(r"\b(?:e-?mail(?:\s+address(?:es)?)?s?)\b", re.I), ("email",)),
    (re.compile(r"\b(?:phone|mobile|telephone)\s*(?:numbers?)?\b", re.I), ("phone",)),
    (re.compile(r"\b(?:home\s+|street\s+)?addresse?s?\b", re.I), ("address",)),
    (re.compile(r"\bcontact\s+(?:details?|info(?:rmation)?)\b", re.I),
     ("email", "phone", "address")),
    (re.compile(r"\bpersonal\s+(?:details?|info(?:rmation)?)\b", re.I),
     ("name", "email", "phone", "address")),
)
_WHAT_FILLER = re.compile(r"^(?:(?:my|our|the|any|his|her|their|all|of|anything about|"
                          r"anything on|information about|details? about|people'?s|"
                          r"other people'?s|the customers?'?|customer)\s+)+", re.I)


def leave_out(text) -> dict:
    """What a message says to leave out of a cloud send.

    {"asked": bool, "kinds": set of name/email/phone/address, "words": [literal
    words], "spans": [(start, end) of the instruction itself]}. An instruction
    this cannot read still sets "asked", so the words are shown first."""
    s = str(text or "").replace("\u2019", "'")
    out = {"asked": False, "kinds": set(), "words": [], "spans": []}
    for rx in _LEAVE_OUT:
        for m in rx.finditer(s):
            what = m.group("what").strip()
            if _WHOLE.match(what):
                continue
            out["asked"] = True
            out["spans"].append((m.start(), m.end()))
            kinds = set()
            for crx, ks in _CATEGORIES:
                if crx.search(what):
                    kinds.update(ks)
            if kinds:
                out["kinds"] |= kinds
                continue
            word = _WHAT_FILLER.sub("", what).strip(" '\"")
            if word and len(word) <= 60:
                out["words"].append(word)
    return out


def without_instruction(text, leave) -> str:
    """The message minus the "don't send ..." words themselves."""
    s = str(text or "")
    for a, b in sorted(leave.get("spans") or [], reverse=True):
        s = s[:a] + s[b:]
    if not re.search(r"[^\W_]", s):
        return ""                              # the instruction was all of it
    return re.sub(r"\s+([.?!,;])", r"\1", " ".join(s.split())).strip(" ,;")


def still_there(text, leave, names=None) -> str:
    """"" when nothing the message asked to leave out is still in the words to
    be sent, else one sentence saying what is."""
    rest = without_instruction(text, leave)
    found = [f for f in find_private(rest, names) if f["kind"] in leave.get("kinds", ())]
    if found:
        return "you asked to leave this out, and it still has " + \
               PRIVATE_LABELS[found[0]["kind"]]
    low = rest.lower()
    for w in leave.get("words") or []:
        if re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", low):
            return f"you asked to leave out \"{w}\", and it is still there"
    return ""


def cleaned(text, leave=None, names=None) -> str:
    """The words with the leave-out instruction removed and every name and
    contact detail (and any literal leave-out word) replaced."""
    leave = leave if leave is not None else leave_out(text)
    s = without_instruction(text, leave) if leave.get("asked") else str(text or "")
    s = redact(s, find_private(s, names))
    for w in leave.get("words") or []:
        s = re.sub(r"(?<!\w)" + re.escape(w) + r"(?!\w)", "[left out]", s, flags=re.I)
    return s

def what_leaves(question, lane="") -> dict:
    """The exact words that would leave this PC for ONE cloud question.

    `words` is the newest question unchanged - the same single user turn
    cloud-one-turn.patch keeps - so what the owner reads is what is sent.
    `can_send` is False, with `why`, when a privacy check would have kept it
    local anyway. Never raises.
    """
    q = str(question or "")
    out = {"words": q, "chars": len(q), "lane": str(lane or ""),
           "not_sent": list(NOT_SENT), "can_send": True, "why": ""}
    try:
        import jarvis_router as r
        if not q.strip():
            out.update(can_send=False, why="There is nothing to send.")
        elif r.is_private(q):
            out.update(can_send=False, why="This matches a private topic, so it stays on this PC.")
        elif r.looks_like_a_secret(q):
            out.update(can_send=False, why="This looks like it holds a secret, so it stays on this PC.")
    except Exception:
        out.update(can_send=False, why="The privacy check could not run, so nothing is sent.")
    return out

