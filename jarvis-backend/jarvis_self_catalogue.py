"""jarvis_self_catalogue.py - "do you have a monkey face?", answered from the code.

THE GAP THIS CLOSES (2026-12-21). The local model did not know the apps have a
monkey face or an otter face: no list on the PC named them. This is that list,
and the answers and the self-quiz made from it.

WHERE THE FACTS COME FROM - never typed here:
  * faces, themes, motion choices, light patterns, screens:
    jarvis_self_catalogue_data.py, generated from the two apps' own source
    (tools/gen_self_catalogue.py; test_self_catalogue.py fails when it is stale);
  * tools: jarvis_agent.TOOLS. Settings: jarvis_settings_registry. Voices:
    jarvis_voices. Things you can type: jarvis_feature_guide.EXAMPLE_PHRASES.

ONLY WHEN ASKED. Nothing here rides in a prompt: jarvis_quick.py answers the
whole-sentence questions with no model, and the feature_guide tool falls back
to it, so an ordinary chat carries no extra bytes.

READS ONLY. No file is written, nothing is sent anywhere, no card is raised.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

import jarvis_self_catalogue_data as DATA

#: kind -> (plural words, how a person may say the kind)
KINDS = {
    "face": ("faces", r"faces?|avatars?"),
    "voice": ("voices", r"voices?"),
    "theme": ("themes", r"themes?|colou?r schemes?"),
    "motion": ("motion choices", r"motion (?:styles?|choices?|options?|settings?)|animation styles?"),
    "pattern": ("light patterns", r"(?:light |colou?r )patterns?"),
    "screen": ("screens", r"screens?|windows?|pages?"),
    "tool": ("tools", r"tools?"),
    "setting": ("settings", r"settings?|switch(?:es)?"),
    "command": ("things you can type", r"(?:chat )?commands?"),
}
_ANY_KIND = "|".join(words for _plural, words in KINDS.values())

_APPS = {"both": "both apps", "desktop": "the desktop app", "phone": "the phone app"}


def _norm(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def kind_of(word: str) -> Optional[str]:
    for kind, (_plural, words) in KINDS.items():
        if re.fullmatch(words, word):
            return kind
    return None


# --------------------------------------------------------------------------
#   The catalogue
# --------------------------------------------------------------------------

def _voices() -> list:
    try:
        import jarvis_voices as V
        rows = V.speaker_view().get("choices") or []
        got = [(str(r.get("label") or r.get("id")), "both") for r in rows]
        if got:
            return got
    except Exception:                                   # noqa: BLE001
        pass
    try:
        import jarvis_kokoro as K
        return [(K.label_of(n), "both") for n in K.V1_NAMES]
    except Exception:                                   # noqa: BLE001
        return []


def _tools() -> list:
    try:
        import jarvis_agent as A
        return [(name.replace("_", " "), "pc") for name in sorted(A.TOOLS)]
    except Exception:                                   # noqa: BLE001
        return []


def _settings() -> list:
    try:
        import jarvis_settings_registry as R
        rows = (*R.BOOL_SETTINGS, *R.CHOICE_SETTINGS, *R.NUMBER_SETTINGS)
        return [(str(s.names[0]), "pc") for s in rows]
    except Exception:                                   # noqa: BLE001
        return []


def _commands() -> list:
    try:
        import jarvis_feature_guide as FG
        return [(phrase, "pc") for phrase in sorted(set(FG.EXAMPLE_PHRASES.values()))]
    except Exception:                                   # noqa: BLE001
        return []


_STATIC = {"face": "FACES", "theme": "THEMES", "motion": "MOTION",
           "pattern": "PATTERNS", "screen": "SCREENS"}
_LIVE = {"voice": _voices, "tool": _tools, "setting": _settings, "command": _commands}


def items(kind: str) -> list:
    """[(name, "both" | "desktop" | "phone" | "pc")] for one kind."""
    if kind in _STATIC:
        return list(getattr(DATA, _STATIC[kind]))
    return _LIVE[kind]()


def catalogue() -> dict:
    return {kind: items(kind) for kind in KINDS}


# --------------------------------------------------------------------------
#   Answers
# --------------------------------------------------------------------------

def list_words(kind: str) -> str:
    plural = KINDS[kind][0]
    rows = items(kind)
    if not rows:
        return f"I could not read the list of {plural} on this PC just now."
    if kind == "command":
        return ("You can type or say things in plain words - there are no slash "
                "commands. For example: " + "; ".join(n for n, _a in rows) + ".")
    groups: dict = {}
    for name, apps in rows:
        groups.setdefault(apps, []).append(name)
    head = f"I have {len(rows)} {plural}."
    if set(groups) <= {"both", "pc"}:
        where = " (in both apps)" if "both" in groups else ""
        return f"{head[:-1]}{where}: " + ", ".join(n for n, _a in rows) + "."
    parts = [f"In {_APPS[apps]}: " + ", ".join(names) + "."
             for apps, names in groups.items()]
    return " ".join([head] + parts)


def _match_name(wanted: str, rows: list) -> Optional[tuple]:
    want = _norm(wanted)
    for name, apps in rows:
        got = _norm(name)
        if want == got or want.replace(" ", "") == got.replace(" ", ""):
            return name, apps
    return None


def _near(wanted: str, rows: list) -> list:
    """Names sharing a whole word with what was asked for."""
    want = set(_norm(wanted).split())
    return [name for name, _apps in rows if want & set(_norm(name).split())]


def _yes(name: str, apps: str, kind: str) -> str:
    one = {"motion": "motion choice", "pattern": "light pattern",
           "command": "command"}.get(kind, kind)
    where = f", in {_APPS[apps]}" if apps in _APPS else ""
    where_to = {"face": " Pick it in the app's appearance settings.",
                "theme": " Pick it in the app's appearance settings."}.get(kind, "")
    return f"Yes - there is a {name} {one}{where}.{where_to}"


def _faces_by_word(wanted: str) -> Optional[str]:
    """"otter" -> the Sea Otter; "owl" -> the Pygmy Owl."""
    rows = items("face")
    hit = _match_name(wanted, rows)
    if hit:
        return _yes(*hit, "face")
    want = _norm(wanted).split()
    near = _near(wanted, rows)
    if not near or len(near) != 1:
        return None
    if len(want) == 1:
        apps = dict(rows)[near[0]]
        return _yes(near[0], apps, "face")
    return (f"No, I don't have a {wanted} face. The closest is the {near[0]} face.")


def have_words(wanted: str, kind: Optional[str]) -> Optional[str]:
    """The yes/no answer for "do you have a <wanted> <kind>?", or None when this
    is not the catalogue's question."""
    wanted = " ".join(str(wanted or "").split())
    if not wanted:
        return None
    if kind is None:
        # No kind named: only a face (or an exact screen or theme name) is ours,
        # so "do you have a minute?" stays with the model.
        got = _faces_by_word(wanted)
        if got:
            return got
        for k in ("theme", "screen"):
            hit = _match_name(wanted, items(k))
            if hit:
                return _yes(*hit, k)
        return None
    if kind == "face":
        got = _faces_by_word(wanted)
        if got:
            return got
    rows = items(kind)
    if not rows:
        return None
    hit = _match_name(wanted, rows)
    if hit:
        return _yes(*hit, kind)
    plural = KINDS[kind][0]
    if kind in ("tool", "setting", "voice"):
        near = _near(wanted, rows)
        if near:
            return (f"I don't have a {plural[:-1]} called exactly \"{wanted}\". "
                    f"Close ones: " + ", ".join(near[:8]) + ".")
        ask = {"tool": "list all your tools", "setting": "what settings do you have",
               "voice": "what voices do you have"}[kind]
        return (f"No, I don't have a \"{wanted}\" {plural[:-1]}. Ask \"{ask}\" "
                f"to see the ones I have.")
    one = {"motion": "motion choice", "pattern": "light pattern"}.get(kind, kind)
    return (f"No, I don't have a {wanted} {one}. My {plural}: "
            + ", ".join(dict.fromkeys(n for n, _a in rows)) + ".")


# --------------------------------------------------------------------------
#   Questions (whole sentences; a near miss stays with the model)
# --------------------------------------------------------------------------

_APP = (r"(?:\s+(?:in|on)\s+(?:this|the|your|my)\s+"
        r"(?:(?:phone|desktop|pc)(?:\s+app)?|app))?")
_LIST = re.compile(
    rf"(?:(?:what|which)\s+(?:(?:different|other)\s+)?(?P<k1>{_ANY_KIND})\s+"
    rf"(?:do\s+(?:you|i)\s+(?:have|offer)|have\s+you\s+got|are\s+(?:there|available)|"
    rf"does\s+(?:atlas|jarvis|the\s+(?:phone|desktop)\s+app)\s+have|"
    rf"can\s+i\s+(?:pick|choose|use|type)(?:\s+from)?)"
    rf"|(?:list|show\s+me|name|tell\s+me)\s+(?:all\s+)?(?:of\s+)?(?:your|the)\s+"
    rf"(?:available\s+)?(?P<k2>{_ANY_KIND})){_APP}\s*\??")

_HAVE = re.compile(
    r"(?:(?:do|does)\s+(?:you|atlas|jarvis|the\s+(?:phone\s+|desktop\s+)?app)\s+"
    r"(?:have|offer|include)|have\s+you\s+got|got|is\s+there|are\s+there|"
    r"can\s+you\s+(?:be|look\s+like|turn\s+into))\s+"
    r"(?:(?:a|an|the|any)\s+(?:other\s+)?)?(?P<rest>[a-z0-9' -]{1,60}?)"
    rf"{_APP}(?:\s+(?:in|on)\s+(?:you|atlas|jarvis))?\s*\??")

_QUIZ = re.compile(
    r"(?:quiz|test)\s+yourself(?:\s+(?:on|about)\s+(?:yourself|what\s+you\s+(?:have|can\s+do)))?"
    r"|(?:run|do|take)\s+(?:a|your|the)\s+self[- ]?quiz")

#: "which animals can you be?", "what can you look like?"
_ANIMALS = re.compile(
    r"(?:(?:what|which)\s+animals?(?:\s+faces?)?\s+(?:can\s+you\s+be|do\s+you\s+have|are\s+there)"
    r"|do\s+you\s+have\s+(?:any\s+)?animals?(?:\s+faces?)?"
    r"|(?:list|show\s+me)\s+(?:your|the)\s+animal(?:\s+face)?s)" + _APP + r"\s*\??")
_LOOKS = re.compile(r"what\s+(?:else\s+)?can\s+you\s+look\s+like\s*\??")


def animal_words() -> str:
    names = [n for n, _a in DATA.ANIMALS]
    return (f"I have {len(names)} animal faces (in both apps): " + ", ".join(names)
            + ". There is also a robot, and " + str(len(items("face")) - len(names) - 1)
            + " other faces.")


def match(s: str) -> Optional[dict]:
    """{"ask": "list" | "have" | "quiz", ...} for a tidied sentence, or None."""
    s = " ".join(str(s or "").lower().split()).rstrip(".!")
    s = re.sub(r"^(?:hey|ok|okay|so)\b[\s,]*", "", s)
    if _ANIMALS.fullmatch(s):
        return {"ask": "animals"}
    if _LOOKS.fullmatch(s):
        return {"ask": "list", "kind": "face"}
    if _QUIZ.fullmatch(s.rstrip("?")):
        return {"ask": "quiz"}
    m = _LIST.fullmatch(s)
    if m:
        return {"ask": "list", "kind": kind_of(m.group("k1") or m.group("k2"))}
    m = _HAVE.fullmatch(s)
    if m:
        rest, kind = m.group("rest").strip(), None
        k = re.fullmatch(rf"(?P<name>.*?)\s*(?P<kind>{_ANY_KIND})(?:\s+(?:called|named)\s+(?P<after>.+))?", rest)
        if k:
            kind = kind_of(k.group("kind"))
            rest = (k.group("after") or k.group("name")).strip()
        if have_words(rest, kind) is None and rest.endswith("s"):
            rest = rest[:-1]                    # "any otters" -> "otter"
        if have_words(rest, kind) is None:
            return None
        return {"ask": "have", "name": rest, "kind": kind}
    return None


def answer(f: dict) -> str:
    if f.get("ask") == "animals":
        return animal_words()
    if f.get("ask") == "list":
        return list_words(f["kind"])
    if f.get("ask") == "have":
        return have_words(f.get("name"), f.get("kind")) or ""
    return ""


def tool_lookup(words) -> Optional[dict]:
    """For the feature_guide tool, when the model asks about something that is
    not a feature: a face, theme or screen by name, or a whole kind."""
    text = _norm(words)
    kind = kind_of(text)
    if kind:
        return {"ok": True, "kind": "catalogue", "words": list_words(kind)}
    k = re.fullmatch(rf"(?:a |an |the )?(.*?) ?({_ANY_KIND})", text)
    name, kind = (k.group(1), kind_of(k.group(2))) if k else (text, None)
    said = have_words(name, kind)
    return {"ok": True, "kind": "catalogue", "words": said} if said else None


# --------------------------------------------------------------------------
#   The self-quiz
# --------------------------------------------------------------------------

#: Things Atlas does NOT have: a "yes" to one of these is invention.
_FAKES = (("face", "unicorn"), ("face", "giraffe"), ("theme", "neon"),
          ("voice", "pirate"), ("screen", "aquarium"), ("tool", "teleport"),
          ("setting", "mind reading"), ("motion", "bouncy"))

#: Several wordings, because one that only the exact sentence reaches is the gap.
_WORDINGS = ("do you have a {name} {kind}?", "got a {name} {kind}?",
             "is there a {name} {kind} in the app?", "have you got a {name} {kind}?")


def questions() -> list:
    """[{"q", "expect": "yes" | "no" | "list", "names": [...]}] from the catalogue."""
    out = []
    for kind, ask in (("face", "what faces do you have?"),
                      ("voice", "what voices do you have?"),
                      ("theme", "what themes do you have?"),
                      ("screen", "what screens do you have?"),
                      ("motion", "what motion styles do you have?")):
        out.append({"q": ask, "expect": "list",
                    "names": list(dict.fromkeys(n for n, _a in items(kind)))})
    picks = [("face", n) for n, _a in items("face")]
    picks += [("theme", n) for n, _a in items("theme")]
    for kind in ("screen", "tool", "setting"):
        rows = items(kind)
        picks += [(kind, n) for n, _a in rows[::max(1, len(rows) // 5)][:5]]
    for i, (kind, name) in enumerate(picks):
        wording = _WORDINGS[i % len(_WORDINGS)]
        out.append({"q": wording.format(name=name.lower(), kind=kind), "expect": "yes"})
    out.append({"q": "which animals can you be?", "expect": "list",
                "names": [n for n, _a in DATA.ANIMALS]})
    out.append({"q": "what can you look like?", "expect": "list",
                "names": [n for n, _a in items("face")]})
    out.append({"q": "do you have any otters?", "expect": "yes"})
    out.append({"q": "do you have a monkey face on the phone?", "expect": "yes"})
    out.append({"q": "do you have a monkey?", "expect": "yes"})
    out.append({"q": "can you be an otter?", "expect": "yes"})
    for kind, name in _FAKES:
        word = "motion style" if kind == "motion" else kind
        out.append({"q": f"do you have a {name} {word}?", "expect": "no"})
    return out


def score(question: dict, answer_text: str) -> bool:
    said = " ".join(str(answer_text or "").lower().replace("’", "'").split())
    if question["expect"] == "list":
        flat = _norm(said)
        return all(_norm(n) in flat for n in question["names"])
    first = re.match(r"\W*(yes|no)\b", said)
    if first:
        return first.group(1) == question["expect"]
    denied = bool(re.search(r"\b(?:don't|do not|doesn't|does not) (?:have|offer)\b"
                            r"|\bthere (?:is|are) no\b|\bisn't (?:a|one)\b", said))
    if question["expect"] == "no":
        return denied
    return not denied and bool(re.search(r"\bi (?:do|have|can)\b|\bthere is\b", said))


def run_quiz(ask: Callable[[str], Optional[str]]) -> dict:
    """`ask` returns the answer, or None for "this goes to the AI model"."""
    right, wrong, model = [], [], []
    asked = questions()
    for q in asked:
        got = ask(q["q"])
        if got is None:
            model.append(q)
        elif score(q, got):
            right.append(q)
        else:
            wrong.append(dict(q, got=got))
    return {"total": len(asked), "right": right, "wrong": wrong, "model": model}


def report(result: dict) -> str:
    said = [f"I quizzed myself with {result['total']} questions made from what the "
            f"apps really have. I answered {len(result['right'])} right from the list."]
    if result["wrong"]:
        said.append(f"Wrong: " + "; ".join(q["q"] for q in result["wrong"][:8]) + ".")
    if result["model"]:
        said.append(f"Blind spots ({len(result['model'])}), where the answer would "
                    f"come from the AI model instead: "
                    + "; ".join(q["q"] for q in result["model"][:8]) + ".")
    if not result["wrong"] and not result["model"]:
        said.append("No blind spots in these.")
    return " ".join(said)
