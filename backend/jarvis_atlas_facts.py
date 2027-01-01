"""jarvis_atlas_facts.py - hand the model the facts about Atlas that a question
is about, so it can answer instead of saying it does not know.

THE GAP (the owner's field test, 2026-12-22). "What is new since last week",
"is anything out of date on my computer", "can you record a meeting" reached
the model with nothing about Atlas in front of it, and it answered "I don't
have access to a log" or "I can't check". Adding one fixed phrase per feature
cannot keep up. So this looks the question up, in code, with no model, in:

  * the feature list (jarvis_feature_catalogue.py, through
    jarvis_feature_guide.py, with each switch's live on/off state);
  * EXTRA_FACTS below: features with no row there, kept for good;
  * the record of changes (jarvis_recent_changes.ENTRIES, which every pull
    request's changelog line feeds) - so a new feature is known as soon as it
    is written down, with no new phrase;
  * a few live readings (model disk use, the preset in use, the last update
    check).

The result is one short system line added to the turn, typed chat and Atlas
Live alike (jarvis_agent.py, local lane only).

READS ONLY: no card, no network, no file written, nothing about the owner's
own content. A question that is not about Atlas gets nothing, so an ordinary
chat carries no extra words. Every failure means "add nothing".
"""
from __future__ import annotations

import datetime
import math
import re

#: The most entries and characters one note carries.
MAX_ENTRIES = 5
MAX_CHARS = 3200

HEAD = ("Facts about yourself (Atlas), looked up on this PC just now. They are "
        "checked facts and count as a feature_guide result: answer the question "
        "from them in plain words, without saying you cannot check or do not "
        "have access. Use only what fits the question and never add a feature "
        "or a setting that is not written here; if none of it fits, say you are "
        "not aware of that feature. To change a setting the owner can just ask, "
        "for example \"turn on <name>\".")

#: Features that are not on the Features pages but that the owner asks about.
#: Their change notes drop out of jarvis_recent_changes once newer ones push
#: past its limit; this list does not expire (the owner's choice, 2026-12-23).
#: (title, what it does, where, approval, limit, other words for it)
EXTRA_FACTS = (
    ("Pin a message",
     "You pin any kept message, yours or Atlas's, and every pin is in one Pinned messages list.",
     "\"Pin message\" in an answer's menu, or Pin beside a message in an opened chat in History. The list is in the Brain's History tab on the PC and History's Pinned list on the phone.",
     "No card.",
     "Only messages in chats Atlas kept can be pinned.",
     "pin a message, pinned messages"),
    ("Rename, merge and restore chats",
     "You rename a chat, merge two chats into one, or restore a deleted chat from Recently deleted.",
     "History's menu on each chat: Rename, Merge with, and Restore under Recently deleted.",
     "Deleting a chat asks you to confirm in the app.",
     "Merged originals go to Archived, and Undo merge puts them back.",
     "rename a chat, merge two chats, get a deleted chat back, recently deleted"),
    ("Send now on a waiting message",
     "A message typed while Atlas is still answering has a Send now button: it stops the answer and sends that message straight away.",
     "Beside each waiting message, on the PC and the phone.",
     "No card.",
     "It sends that one message; the others keep their place.",
     "send a waiting message now"),
    ("Say the next thing while Atlas is busy",
     "Pressing the mic while Atlas is thinking or speaking records a new message without stopping the answer.",
     "The talk button, during an answer. The message waits in the Waiting to send list.",
     "No card.",
     "Atlas's voice pauses while you record, and the message goes after the answer ends.",
     "talk while you are still thinking"),
    ("Let Atlas speak up in Live",
     "A setting for when Atlas may speak up on its own: never, at your pauses, or mid-sentence for something urgent.",
     "Settings, Voice, under Atlas Live on the PC; Settings, under Atlas Live on the phone; or ask in chat.",
     "No card.",
     "Live does not use it yet, so Atlas still only answers when you finish.",
     "speak up on your own in live"),
    ("Read your own messages aloud",
     "Atlas reads one of your messages out in a voice you choose.",
     "Hold your message on the phone, or press Read aloud under it on the PC. The voice is in Settings, Voice.",
     "No card.",
     "Passwords and codes the paste guard hides are never spoken.",
     "read my messages out loud, voice for my messages"),
    ("Record a meeting",
     "Atlas records what the PC plays with your microphone, shows a red Transcribing sign with Stop, and files a Meeting note.",
     "Say \"record this meeting\" to Atlas on the PC.",
     "One approval card before recording starts.",
     "Not tested with a real meeting yet. Only on the PC.",
     "record this meeting, record a meeting"),
    ("Summaries and to-dos on call and meeting notes",
     "Each call or meeting note starts with a short summary and the to-dos people said, above the transcript.",
     "In the note itself, in your vault.",
     "No card.",
     "Made by the model on your PC; not tested with a real model yet. It can be turned off in the settings file.",
     "call notes summary, meeting summary"),
    ("Make a short audio episode",
     "Atlas makes a short spoken audio episode on your PC.",
     "Ask in chat.",
     "No card to ask.",
     "Made on the PC; newly added.",
     "make me an audio episode"),
    ("Find a photo by what is in it",
     "Atlas finds your photos by what is in them, on the PC only.",
     "Ask in chat.",
     "No card to ask.",
     "Searches on your PC only; newly added.",
     "find a photo by what is in it"),
    ("Look closer at a picture",
     "Atlas can zoom in on one part of an attached picture, say where a word or button is, or say what changed between two pictures.",
     "Ask about a picture or screenshot you attached in chat.",
     "No card.",
     "Secrets are blacked out first, and nothing leaves the PC.",
     "zoom in on a picture, compare two pictures"),
    ("Ask Atlas about selected text",
     "You select words in another app and pick Ask Atlas; they wait in the message box.",
     "The text menu in other apps on the phone.",
     "No card.",
     "Nothing is sent until you tap Send. Only on the phone.",
     "ask about text i selected"),
    ("Overnight research",
     "Ask tonight and read the answer in the morning.",
     "Say \"tonight, research ...\" or \"by morning, find out ...\" on the PC or the phone.",
     "One card shows the question, every search and the search provider; nothing is queued before you approve.",
     "It searches the web with your provider.",
     "research something overnight, by morning"),
    ("To-dos inside your notes",
     "Atlas lists the unticked boxes in your Obsidian notes, most pressing first.",
     "Ask \"what is on my to-do list in my notes\".",
     "No card to read them.",
     "It adds one to your to-do list only when you say its number.",
     "to-dos in my obsidian notes, untick boxes"),
    ("Old and deleted web pages",
     "Atlas shows an old version of a web page from the web archive.",
     "Say \"show the old version of <address>\". The switch is in Settings, Web search.",
     "Each lookup asks first, because it tells archive.org the address.",
     "Private addresses are never sent. Not yet tried against the real archive.",
     "web archive, old version of a web page"),
    ("What is new in AI",
     "Atlas tells you AI news from sources you approved, and can add it to the briefing.",
     "Ask \"what's new in AI\", or turn on AI news in chat.",
     "The sources stay off until you say yes.",
     "Off by default.",
     "ai news, what is new in ai"),
    ("Book things on a website",
     "Atlas can search for a site and fill in its booking form.",
     "Six switches in Settings, Limits, on both apps, each off by default; or ask Atlas.",
     "Turning a switch on asks one card, and every purchase asks with the exact price.",
     "Atlas pays nothing itself.",
     "book things on a website, fill in a booking form"),
    ("Apple Watch readings",
     "The phone receives readings your iPhone sends and saves them in Health Connect.",
     "Settings, Devices, Apple Watch, on the phone.",
     "Off until you turn it on.",
     "Not yet built or run on a real phone, and Apple's full export file cannot be imported. Only on the phone.",
     "apple watch"),
    ("What left this PC",
     "A list of every outside connection Atlas made from your PC: when, which feature, which service and how much.",
     "Settings on the phone, or Brain, Trust on the PC.",
     "No card to read it.",
     "It does not show what was said, and it cannot see other programs or your phone's own connections.",
     "what left this pc"),
    ("Correct a fact by saying so",
     "Say the new fact and Atlas updates it, shows \"Updated. Was: ...\" and offers Undo.",
     "In chat, on both apps.",
     "Everyday facts need no card; health, money, private details, pinned and doubtful ones still ask.",
     "The old fact is kept as history.",
     "i moved house, correct what you know about me, why do corrections need my yes"),
    ("How sure Atlas is",
     "Atlas says when it is not sure of an answer, and can check a shaky one with a cloud model.",
     "Say \"confidence cloud check ask\" to turn the cloud check on.",
     "The cloud check is off by default and asks through the usual card.",
     "A second model can share the same mistake.",
     "how do you say when you are not sure, shaky answer"),
    ("Ask about Atlas's own rules",
     "Atlas says what a rule does, why, who set it and when, and whether you can change it.",
     "Ask \"what are your rules?\" in chat.",
     "No card.",
     "Not field-tested on a real PC or phone.",
     "your rules, why is that a rule"),
    ("Atlas is an alpha",
     "The About and update screens of both apps say Alpha.",
     "About screens and the README.",
     "No card.",
     "Expect rough edges.",
     "is atlas finished, still an alpha, is it a beta"),
    ("Allow, ask or block",
     "One screen where you choose, for each action, whether Atlas runs it freely, asks first or never does it.",
     "Settings, the \"Allow, ask or block\" card on the PC; above \"What asks first\" on the phone.",
     "Never and Ask first apply at once with no card; allowing more asks.",
     "Some actions cannot be allowed to run freely.",
     "ask or block, what atlas may do without asking"),
    ("Glass",
     "See-through panels: Frosted, Aurora or Liquid, with a How see-through slider.",
     "Settings, Appearance, \"Glass\"; or ask in chat.",
     "No card.",
     "Frosted to start; approval cards stay solid.",
     "glassy, glass look, liquid glass, aurora"),
    ("Motion setting",
     "How much the apps move: Still, Calm, Standard, Lively, Liquid, Sci-fi or Custom, "
     "plus Animation speed (half speed to start).",
     "Settings, or say \"set motion to calm\", \"turn off animations\" or "
     "\"set animation speed to full speed\".",
     "No card.",
     "It can only reduce what Windows or Android already allow.",
     "change the animations, turn off animations, motion"),
    ("Ask what went wrong",
     "Atlas lists the recent problems the PC app noted.",
     "Ask \"what went wrong?\" in chat.",
     "No card.",
     "It lists what was noted; it does not diagnose.",
     "show me what went wrong"),
    ("Remove your details from data brokers",
     "Atlas can track data brokers and send removal requests from your own email.",
     "Ask \"remove my identity from data brokers\" in chat.",
     "One card for each batch of requests.",
     "Brokers decide whether to act; check the replies.",
     "remove my name from data broker sites, data brokers"),
    ("Mini agents (helpers)",
     "Atlas splits one long job into a few smaller pieces, each done by a mini agent that only reads.",
     "Say \"use mini agents: <your job>\", then \"how are the mini agents doing?\" or \"stop Moth\".",
     "At most two questions: every piece and search word, then the web pages.",
     "Two to three pieces, up to five in the settings file. They take turns on one model.",
     "split a long job into pieces, helpers, sub agents"),
    ("Bring in a skill from ClawHub or Hermes",
     "Atlas downloads one skill, scans it and pins the exact version.",
     "Say \"check clawhub:<name>\" or \"check hermes:<category>/<name>\", then \"install clawhub:<name>\".",
     "A card to download, a card to install and a card to turn on.",
     "It installs turned off.",
     "install a skill from clawhub"),
    ("Needs input",
     "Atlas's questions are cards, and one list shows every chat waiting on your answer.",
     "The \"Needs input\" list, and the card in the chat.",
     "Picking an answer never skips an approval card.",
     "Only chats still waiting are listed.",
     "waiting for my answer, question cards"),
    ("Self-review",
     "Atlas compares its tools with what chat understands and suggests improvements.",
     "Say \"run a self-review\", then \"what did the self-review find\".",
     "No card; it changes nothing.",
     "It suggests only.",
     "suggest improvements to yourself"),
    ("Test a feature with me",
     "Atlas walks you through one new feature at a time and writes down how it went.",
     "Say \"test a feature with me\".",
     "No card; it changes nothing.",
     "It only records your answers on your PC.",
     "walk me through a new feature so i can test it"),
    ("Test and compare models",
     "Atlas measures a model at bigger windows, gives it tests that fit its job, or compares your local models.",
     "Say \"test this model\" or \"compare my models\".",
     "One approval card first.",
     "Atlas may be slow while it tests, and the model in use is never changed.",
     "compare two models, test a model, benchmark the models"),
    ("Update Ollama",
     "Atlas downloads Ollama's official installer, checks Ollama signed it, installs it and reports.",
     "Ask \"is there a newer Ollama?\" or \"update Ollama\".",
     "One approval card.",
     "Windows only; the old version is noted so you can go back.",
     "newer ollama"),
    ("Model downloads carry on",
     "If the Wi-Fi drops, a model download waits, retries and keeps what it has.",
     "Both apps show the percentage or \"reconnecting\".",
     "Continuing after a stop asks again.",
     "It stops after 8 failures in a row.",
     "downloads start over if the wifi drops"),
    ("Told when a long job ends",
     "Model tests, research and transcriptions send a notification on both apps when they end.",
     "Automatic.",
     "No card.",
     "Only for jobs that ran more than a minute.",
     "tell me when a long job finishes"),
    ("Hear you on the phone while the PC is off",
     "A small speech model on the phone turns your words into text with nothing sent anywhere.",
     "Local AI screen: download \"Atlas's speech model on this phone\", then use the talk button.",
     "The download starts only when you tap Download.",
     "English only; used only while the PC cannot be reached. Only on the phone.",
     "hear me while my pc is off"),
    ("Free cloud when the PC is off",
     "A typed question can go to a free cloud model when the PC cannot be reached.",
     "Home, More, Local AI, \"Free cloud when your PC is off\".",
     "A card asks each time: Send once, Yes for this session, or No.",
     "Off by default; no pictures or files. Only on the phone.",
     "cloud option when my pc is off"),
)

_STOP = frozenset("""a about after again all am an and any anything are as at be
been before being but by can could did do does doing done for from get got had
has have having he her here hers him his how i if in into is it its just let
like made make me more most my new no nor not now of off on once one only or
other our out over own please same she should so some such than that the their
them then there these they this those through to too under until up use using
very was we were what when where which while who whom why will with would you
your yours atlas jarvis feature features tell show know want thing things
explain tap press click fix help find see open say ask good best way""".split())

#: Words a person uses for what the record calls something else.
_SAME = {
    "talk": ("live", "voice", "speak"), "talking": ("live", "voice"),
    "record": ("recording", "transcribe"), "delete": ("remove",),
    "remove": ("delete",), "ai": ("model",), "todo": ("tasks",),
    "picture": ("photo", "image"), "photo": ("picture",),
    "earbud": ("headset",), "website": ("web",), "space": ("disk",),
    "storage": ("disk",), "virus": ("defender", "scan"),
    "animation": ("motion",), "glassy": ("glass",), "look": ("appearance",),
    "space-taking": ("disk",), "outdated": ("update",), "finish": ("end",),
    "clawhub": ("skill",), "moved": ("live", "corrects"), "sure": ("shaky",),
    "disturb": ("quiet",), "name": ("identity",), "connection": ("link",),
    "finished": ("alpha",), "correction": ("corrects",),
}

_NEW = re.compile(
    r"\b(what('s| is| has|s)?( been)? (new|changed|added|different)\b"
    r"|any (new|recent)|new(est)? features?|(learn|learned|learnt)\b.*\b(recently|lately)"
    r"|what (was|got) (added|changed)|recent(ly)? (changes|added|updates)"
    r"|changed (recently|lately)|what have you (added|changed|learned)|change ?log)")
#: "what did I add?", "which skills have I installed" - the owner's own additions.
_MINE = re.compile(
    r"\b(what|which)\b.*\b(did i|have i|i have|i've)\b.*\b(add|added|install|installed)\b"
    r"|\b(skills?|plug-?ins?)\b.*\bi (added|installed)\b")
#: The title in the apps' "Ask Atlas about this" sentence.
_QUOTED = re.compile(r'\bchange log entry "(.+)" \(')
#: A question about Atlas itself, not about the world.
_ABOUT = re.compile(
    r"\b(you|your|yourself|atlas|preset|presets|model|models|setting|"
    r"settings|widget|widgets|live|chat|chats|app|feature|features|update|"
    r"updates|screen|switch|card|cards|phone|pc|computer)\b"
    r"|\b(can|could|how do) (i|we)\b|\bis there\b")


#: Words that make a sentence a question. One that never mentions Atlas gets facts
#: only if it asks something: a long "write a function ..." request matched two
#: feature rows by chance, and reading their switches held the answer for over a
#: minute (field test 2026-12-23).
_ASKS = re.compile(r"\?\s*$|^(?:so |and |ok |hey )?(?:what|how|why|where|when|which|who|is|are|"
                   r"am|does|do|did|has|have|will|would|should|could|can)\b")


def _norm(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def _stem(word: str) -> str:
    for end in ("ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            word = word[: -len(end)]
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def _words(text) -> list:
    return [_stem(w) for w in _norm(text).split() if w not in _STOP and len(w) > 1]


_SAME_STEMMED = {_stem(k): tuple(_stem(x) for x in v) for k, v in _SAME.items()}


def _query(question: str) -> list:
    out = []
    for w in _words(question):
        out.append(w)
        out.extend(_SAME_STEMMED.get(w, ()))
    return list(dict.fromkeys(out))


# --------------------------------------------------------------------------
#   The entries searched
# --------------------------------------------------------------------------

def _changes() -> list:
    try:
        import jarvis_recent_changes as RC
        return [tuple(e) for e in RC.ENTRIES]
    except Exception:                                   # noqa: BLE001
        return []


def _features() -> list:
    try:
        import jarvis_feature_guide as FG
        return FG.features()
    except Exception:                                   # noqa: BLE001
        return []


def _state_words(row: dict) -> str:
    try:
        import jarvis_feature_guide as FG
        rows = FG._switch_state_rows(row)
        return FG._state_clause(rows, row) if rows else ""
    except Exception:                                   # noqa: BLE001
        return ""


def _feature_text(row: dict) -> str:
    parts = [f"Feature \"{row.get('title')}\": {row.get('what', '')}",
             f"Where: {row.get('where', '')}",
             str(row.get("asks") or "")]
    state = _state_words(row)
    if state:
        parts.append(state)
    if row.get("surface") and row.get("surface") != "both":
        parts.append(f"Only in: {row['surface']}.")
    return " ".join(p.strip() for p in parts if p.strip())[:700]


def _change_text(entry: tuple) -> str:
    date, title, detail = entry
    when = f"Added {date}: " if date else "Recent change: "
    return f"{when}{title}. {detail}".strip()[:600]


def _corpus() -> list:
    """(title words, body words, make-text) for every feature and change."""
    out = []
    for row in _features():
        title = _words(f"{row.get('title', '')} {' '.join(row.get('aliases') or [])}")
        body = _words(f"{row.get('what', '')} {row.get('where', '')}")
        out.append((set(title), set(body), lambda r=row: _feature_text(r)))
    for title, what, where, asks, limit, other in EXTRA_FACTS:
        out.append((set(_words(f"{title} {other}")), set(_words(f"{what} {where}")),
                    lambda t=title, d=f"{what} Where: {where} {asks} {limit}":
                        f"Feature \"{t}\": {d}"))
    for entry in _changes():
        out.append((set(_words(entry[1])), set(_words(entry[2])),
                    lambda e=entry: _change_text(e)))
    return out


def search(question: str, limit: int = MAX_ENTRIES, strict: bool = False) -> list:
    """The best matching entries' texts, best first. [] when nothing matches.

    An entry matches only when it covers at least two of the question's own
    words (one, when the question has one), so "can you explain photosynthesis"
    finds nothing. `strict` (a question that never mentions Atlas) also needs
    two of them in the entry's title."""
    own = list(dict.fromkeys(_words(question)))
    query = _query(question)
    corpus = _corpus()
    if not own or not corpus:
        return []
    total = len(corpus)
    seen = {w: sum(1 for t, b, _m in corpus if w in t or w in b) for w in query}
    weight = {w: math.log(1 + total / (1 + seen[w])) for w in query}
    scored = []
    for i, (title, body, make) in enumerate(corpus):
        hay = title | body
        covered = [w for w in own if w in hay
                   or any(x in hay for x in _SAME_STEMMED.get(w, ()))]
        if len(covered) < min(2, len(own)):
            continue
        if strict and sum(1 for w in own if w in title) < 2:
            continue
        score = (2.5 * sum(weight[w] for w in query if w in title)
                 + sum(weight[w] for w in query if w in body and w not in title))
        if score >= 4.0:
            scored.append((-score * len(covered) / len(own), i, make))
    scored.sort(key=lambda s: (s[0], s[1]))
    return [make() for _s, _i, make in scored[:limit]]


# --------------------------------------------------------------------------
#   What is new, by date
# --------------------------------------------------------------------------

_COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}


def _days_asked(s: str) -> int:
    if re.search(r"\b(today|yesterday|last day|past day)\b", s):
        return 1
    if re.search(r"\b(few|couple of) days\b", s):
        return 4
    m = re.search(r"\b(\d{1,3}|two|three|four|five|six|seven|ten) (day|week|month)s\b", s)
    if m:
        n = _COUNT.get(m.group(1)) or int(m.group(1))
        return max(1, n) * {"day": 1, "week": 7, "month": 31}[m.group(2)]
    if re.search(r"\bseveral days\b", s):
        return 6
    if re.search(r"\bseveral weeks\b", s):
        return 22
    if re.search(r"\b(month|30 days)\b", s):
        return 31
    return 8


def whats_new(question: str, today: datetime.date | None = None,
              limit: int = 12) -> str:
    """The changes of the asked period, newest first, or "" when the question is
    not about what is new or the record has no dated entry."""
    s = str(question or "").lower().replace("’", "'")
    if not _NEW.search(s) or re.search(r"\b(ai|news|world|ollama|walk|test)\b", s):
        return ""
    dated = [e for e in _changes() if e[0]]
    if not dated:
        return ""
    today = today or datetime.date.today()
    since = today - datetime.timedelta(days=_days_asked(s))
    got = [e for e in dated if e[0] >= since.isoformat()]
    if "phone" in s:
        got = [e for e in got if "phone" in (e[1] + e[2]).lower()]
    lead = f"Changes since {since:%d %b}"
    if not got:
        got, lead = dated[:5], "Nothing is recorded in that time. The newest changes"
    listed = "\n".join(f"- {e[1]} ({e[0]})" for e in got[:limit])
    more = len(got) - limit
    tail = f"\n...and {more} more. Ask about any of them." if more > 0 else ""
    return f"{lead}, {len(got)} in all:\n{listed}{tail}"


# --------------------------------------------------------------------------
#   Live readings
# --------------------------------------------------------------------------

def _quick_reading(name: str) -> str:
    try:
        import jarvis_quick as Q
        return str(getattr(Q, name)().reply)
    except Exception:                                   # noqa: BLE001
        return ""


def _update_reading() -> str:
    """What the last update check found. Never starts one."""
    try:
        import jarvis_tool_updates as TU
        report = TU.last_report()
    except Exception:                                   # noqa: BLE001
        return ""
    if not report:
        return ("No update check has been run yet. The owner can say \"check for "
                "tool updates\" (Ollama, its models and Atlas's tools) or \"update "
                "atlas\"; the first asks with a card.")
    old = [f"{i.get('name')} ({g.get('ecosystem')})"
           for g in report.get("groups") or () for i in g.get("items") or ()
           if i.get("outdated")]
    found = ("newer versions are out for: " + ", ".join(old[:8])
             if old else "everything it checked was current")
    when = report.get("checked_at")
    day = (datetime.date.fromtimestamp(float(when)).isoformat() if when else "an unknown date")
    return (f"The last update check ({day}) found that {found}. The owner can say "
            "\"check for tool updates\" for a fresh one, or \"update atlas\".")


#: (what the question must mention, how to read it)
_READINGS = (
    (r"(?=.*\b(disk|space|storage|big|gigabytes?|gb)\b)(?=.*\bmodels?\b)",
     lambda: _quick_reading("_run_model_disk")),
    (r"\b(preset|which model|what model)\b", lambda: _quick_reading("_run_model_current")),
    (r"\b(out ?of ?date|up ?to ?date|outdated|newer version|needs? updating|updates?)\b",
     _update_reading),
)


def _yours(s: str) -> str:
    """What the owner added, when the question asks (or names a logged one)."""
    if not (_MINE.search(s) or "change log entry" in s or "changelog" in s
            or "change log" in s):
        return ""
    try:
        import jarvis_changelog
        rows = jarvis_changelog.lines_for_model()
    except Exception:                                   # noqa: BLE001
        return ""
    if not rows:
        return "The change log has no skill or plug-in the owner added." if _MINE.search(s) else ""
    text = "Added or removed by the owner, newest first: " + " ".join(rows)
    if _MINE.search(s) or "added the" in s or "removed the" in s or "updated the" in s:
        return text
    new = whats_new(s)
    return f"{new}\n- {text}" if new else ""


def note_for(question: str) -> str:
    """The system line for this question, or "" for none."""
    s = " ".join(str(question or "").lower().replace("’", "'").split())
    if not s or len(s) > 500 or "\n" in str(question or "").strip():
        return ""
    try:
        import jarvis_rules as RULES
        rules = RULES.note_for(s)
    except Exception:                                   # noqa: BLE001 - absent: no rules
        rules = ""
    if rules:
        return (HEAD + "\n- " + rules)[:MAX_CHARS]
    quoted = _QUOTED.search(s)
    if quoted:
        wanted = _norm(quoted.group(1))
        for entry in _changes():
            if _norm(entry[1]) == wanted:
                return (HEAD + "\n- " + _change_text(entry))[:MAX_CHARS]
    new = whats_new(s)
    mine = _yours(s)
    if mine:
        return (HEAD + "\n- " + mine)[:MAX_CHARS]
    about = bool(_ABOUT.search(s))
    if not (new or about or _ASKS.search(s)):
        return ""
    parts = []
    for wanted, read in _READINGS if (new or about) else ():
        if re.search(wanted, s):
            said = read()
            if said:
                parts.append("Read just now: " + said)
    if new:
        parts.append(new)
    else:
        parts.extend(search(s, strict=not about))
    if not parts:
        return ""
    body = HEAD
    for part in parts:
        if len(body) + len(part) + 3 > MAX_CHARS:
            continue
        body += "\n- " + part
    return body if body != HEAD else ""
