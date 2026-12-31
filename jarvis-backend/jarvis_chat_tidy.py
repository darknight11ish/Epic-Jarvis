"""jarvis_chat_tidy.py - fewer stray chats: "continue there?" and a weekly tidy
suggestion. Atlas only ever SUGGESTS; it never merges, archives or deletes a
chat on its own.

THE OWNER'S ASK (2026-12-15): "I have a problem of having dozens upon dozens of
conversations, many with just a few prompts in programs like Gemini and I don't
want this to be a problem in atlas. At the same time I don't want mindless
consolidation of chats just to reduce numbers."

TWO HELPERS, BOTH SUGGEST-ONLY

1. "Continue there?" (on by default - decisions.d/2026-12-15-chat-count-tidy.md
   says why). On the FIRST message of a new chat, when it clearly matches a
   recent chat, ONE line is added after the answer:
       (This looks like your "Roof repair budget" chat from 3 Dec. To carry on
       there instead, open it from History. Say "stop suggesting old chats" to
       turn these off.)
   How "clearly" is decided, with no model: the owner's own words in the new
   message, and in each recent chat's title and first 3 own messages, become
   sets of plain words (common words dropped, plurals folded). A chat matches
   only when it shares at least 3 of the new message's words, those cover at
   least half of the new message, and it beats the next best chat by at least
   2 shared words. Words that appear in more than a third of the recent chats
   do not count, so "poker" alone cannot match every poker chat. Only the
   newest 40 ordinary chats of the last 30 days are read, only on a new chat's
   first message, after the answer is written: it costs a few milliseconds
   and nothing while the answer streams.
   Never: in a private or temporary chat, in Live, on a crisis turn, when the
   message is not the owner's own typed or spoken words, or toward a Live,
   support, other-AI, comparison, archived, hushed or "A difficult moment" chat.
   Read from this PC's encrypted history only, in memory; nothing is kept.

2. The weekly tidy (OFF by default). While it is on, at most once a week, when
   at least 3 chats are small (one or two questions), untouched for 14 days,
   not pinned, not tagged, not in a project and not kept before, ONE line rides
   on the end of a reply: say "tidy my chats" to see them. "tidy my chats"
   lists up to 10, numbered, and the owner answers in his own words:
       archive small chat 2 / archive small chats 1 and 3 / archive all small chats
       keep small chat 2      (never suggested again)
       undo the tidy          (puts back what the last archive put away)
   Archive is the same reversible put-away the History list's Archive does
   (jarvis_chat_log.ChatLog.set_archived): no text is touched and Unarchive in
   History brings any chat back. Nothing is ever deleted here.

   "how many chats do I have" (jarvis_quick's existing answer) gains one
   sentence from `counts_words`: how many are in the list, how many of those
   are small, and how many are archived.

WHAT IS STORED: chat_tidy.json beside the chat history file - the two switches,
when the weekly line was last checked and shown, the ids of chats the owner
said to keep, the last numbered list (ids, for one day) and the last archived
batch (ids, for undo). Chat ids only: never a title or a word.

Standard library only. It reads ChatLog's own tables through the log's own
lock, connection and cipher, so it adds nothing to jarvis_chat_log.py.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Optional

# --- "Continue there?" -------------------------------------------------------
CONTINUE_DAYS = 30        # only chats touched in the last 30 days
CONTINUE_SCAN = 40        # and only the newest 40 of them
OWN_MSGS = 3              # the owner's own first messages read per chat
MIN_SHARED = 3            # words the new message must share with the chat
MIN_COVER = 0.5           # ...covering at least half of its words
MARGIN = 2                # and beating the next best chat by this many
COMMON_SHARE = 3          # a word in more than 1/3 of the chats does not count
_OFFERED_LIMIT = 500

# --- the weekly tidy -----------------------------------------------------------
SMALL_QUESTIONS = 2       # "small": one or two questions
IDLE_DAYS = 14            # untouched this long
NUDGE_MIN = 3             # the weekly line needs at least this many
NUDGE_EVERY = 7 * 86400
CHECK_EVERY = 86400       # the weekly line looks at most once a day
LIST_MAX = 10
LIST_TTL = 86400          # "small chat 2" means the list shown in the last day
UNDO_TTL = 7 * 86400
KEPT_MAX = 2000
SCAN_MAX = 2000

_LOCK = threading.RLock()
_OFFERED: dict = {}       # conversation id -> True: the continue line is said once
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# --------------------------------------------------------------------------
#   The words
# --------------------------------------------------------------------------

CONTINUE_LINE = ("(This looks like your \"{title}\" chat from {when}. To carry on there "
                 "instead, open it from History. Say \"stop suggesting old chats\" to turn "
                 "these off.)")
CONTINUE_SPOKEN = ("This looks like your {title} chat from {when}. To carry on there instead, "
                   "open it from History.")
NUDGE_LINE = ("(You have {n} small chats you haven't touched in two weeks. Say \"tidy my "
              "chats\" to look through them. Nothing is archived unless you say so.)")
NUDGE_SPOKEN = ("You have {n} small chats you haven't touched in two weeks. Say tidy my "
                "chats to look through them.")
ANSWER_HELP = ("Say \"archive small chat 2\" (or \"archive small chats 1 and 3\", or "
               "\"archive all small chats\") to put them away, or \"keep small chat 2\" and "
               "I won't suggest it again. Archived chats stay in History's Archived view, "
               "and \"undo the tidy\" brings the last ones back.")
NO_HISTORY = "I can't read your chat history right now, so I can't tidy it."
NO_LIST = "Say \"tidy my chats\" first, so you can see which number is which."

#: Words that say nothing about a chat's topic. Kept short on purpose: a
#: missing word only makes a match a little more likely, and the three gates
#: (3 shared, half covered, a clear winner) still apply.
_STOP = frozenset("""
a about above after again against all also am an and any are aren't as at be because been
before being below between both but by can can't cannot could couldn't did didn't do does
doesn't doing don't down during each few for from further get gets getting got had hadn't
has hasn't have haven't having he her here hers herself him himself his how i i'd i'll i'm
i've if in into is isn't it it's its itself just let let's like make me more most much my
myself need no nor not now of off on once only or other our ours out over own please same
she should so some such than thank thanks that that's the their them then there these they
this those through to too under until up very want was wasn't way we were what what's when
where which while who why will with won't would yes yet you your yours ok okay hey hi hello
atlas jarvis today tomorrow yesterday tonight morning still really new again one two
thing things something anything stuff tell show give know think help use using used
lets going go see look looking right well good better best sure maybe also kind sort
""".split())
_WORD = re.compile(r"[a-z0-9][a-z0-9'+#.-]*")


def _short(text, n: int = 60) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def when_words(epoch: float) -> str:
    """"3 Dec" - local date, English month names (no locale)."""
    t = time.localtime(float(epoch or 0))
    return f"{t.tm_mday} {_MONTHS[t.tm_mon - 1]}"


def words_of(text) -> set:
    """The topic words of `text`: lower case, common words dropped, an
    English plural folded ("budgets" -> "budget"). Pure."""
    out = set()
    for w in _WORD.findall(str(text or "").lower().replace("’", "'")):
        w = w.strip("'.-+#")
        if w.endswith("'s"):
            w = w[:-2]
        if not w or w in _STOP:
            continue
        if len(w) < 3 and not any(ch.isdigit() for ch in w):
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if w and w not in _STOP:
            out.add(w)
    return out


def best_match(new_words: set, cands: list) -> Optional[dict]:
    """The ONE candidate the new message clearly belongs to, or None. Pure.

    `cands`: [{"id", "words", ...}]. The gates, all of which must hold: at
    least MIN_SHARED shared words, covering at least MIN_COVER of the new
    message, and MARGIN more than the next best. A word found in more than
    1/COMMON_SHARE of the candidates (when there are at least 6) is too common
    to say which chat is meant, so it is not counted."""
    new = set(new_words or ())
    if len(new) < MIN_SHARED or not cands:
        return None
    common = set()
    if len(cands) >= 6:
        df: dict = {}
        for c in cands:
            for w in c["words"] & new:
                df[w] = df.get(w, 0) + 1
        common = {w for w, n in df.items() if n * COMMON_SHARE > len(cands)}
    usable = new - common
    scored = sorted(((len(c["words"] & usable), i) for i, c in enumerate(cands)),
                    reverse=True)
    top, i = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0
    if top < MIN_SHARED or top < MIN_COVER * len(new) or top - second < MARGIN:
        return None
    return cands[i]


# --------------------------------------------------------------------------
#   State (chat ids and times only)
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_chat_log
        return Path(jarvis_chat_log._config_dir())
    except Exception:
        env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else Path.home() / ".openjarvis"


#: Tests point this at a temporary file; None means beside the chat history.
STATE_PATH: Optional[Path] = None


def state_path() -> Path:
    return STATE_PATH if STATE_PATH is not None else _config_dir() / "chat_tidy.json"


def _ids(v) -> list:
    return [i for i in (v if isinstance(v, list) else []) if isinstance(i, str)][-KEPT_MAX:]


def _num(v) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _stamped(v) -> dict:
    v = v if isinstance(v, dict) else {}
    return {"at": _num(v.get("at")), "ids": _ids(v.get("ids"))}


def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    return {"continue_on": raw.get("continue_on") is not False,
            "tidy_on": raw.get("tidy_on") is True,
            "checked": _num(raw.get("checked")),
            "nudged": _num(raw.get("nudged")),
            "kept": _ids(raw.get("kept")),
            "list": _stamped(raw.get("list")),
            "archived": _stamped(raw.get("archived"))}


def _save(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def continue_on() -> bool:
    with _LOCK:
        return _load()["continue_on"]


def tidy_on() -> bool:
    with _LOCK:
        return _load()["tidy_on"]


def set_continue(on: bool) -> str:
    """The "continue there?" switch: at once, either way, no card - it only
    adds or removes a suggestion line."""
    with _LOCK:
        data = _load()
        was = data["continue_on"]
        data["continue_on"] = bool(on)
        _save(data)
    if on:
        return ("Already on. " if was else "") + (
            "When a new chat's first message clearly matches a recent chat, I'll add one "
            "line saying which, so you can carry on there. Nothing is moved or merged.")
    return ("Already off. " if not was else "") + (
        "I won't suggest carrying on in an old chat. Say \"start suggesting old chats\" "
        "to bring it back.")


def set_tidy(on: bool) -> str:
    """The weekly tidy switch: at once, either way, no card - it only adds or
    removes a weekly suggestion; every archive is still the owner's own words."""
    with _LOCK:
        data = _load()
        was = data["tidy_on"]
        data["tidy_on"] = bool(on)
        if on and not was:
            data["checked"] = 0.0
        _save(data)
    if on:
        return ("Already on. " if was else "") + (
            "Once a week at most, when you have a few small chats you haven't touched in two "
            "weeks, I'll mention it at the end of a reply. Nothing is archived unless you "
            "say so.")
    return ("Already off. " if not was else "") + (
        "I won't suggest tidying your chats. You can still say \"tidy my chats\" any time.")


# --------------------------------------------------------------------------
#   Reading the history (the log's own lock, connection and cipher)
# --------------------------------------------------------------------------

def _log(log=None):
    if log is not None:
        return log
    import jarvis_chat_log
    return jarvis_chat_log._log()


def _crisis(texts) -> bool:
    try:
        import jarvis_chat_log
        return bool(jarvis_chat_log._crisis_turn([(t, "typed", None) for t in texts], None))
    except Exception:
        return True                                   # cannot tell: do not offer


def continue_candidates(log, *, exclude: str = "", now: Optional[float] = None) -> list:
    """[{"id", "title", "updated", "words"}] - the recent ordinary chats a new
    chat may be pointed at, newest first. [] when history is off or cannot be
    opened. Reads only titles and the owner's own typed or spoken messages."""
    aead, _why = log._recording()
    if aead is None or not log.db_path.exists():
        return []
    now = float(time.time() if now is None else now)
    import jarvis_chat_log as H
    out = []
    with log._lock, closing(log._connect()) as c:
        rows = c.execute(
            "SELECT id, title, updated FROM conversations WHERE COALESCE(kind, 'chat') = 'chat'"
            " AND archived_at IS NULL AND updated >= ? AND id != ?"
            " ORDER BY updated DESC, id DESC LIMIT ?",
            (now - CONTINUE_DAYS * 86400, str(exclude or ""), CONTINUE_SCAN)).fetchall()
        for cid, blob, updated in rows:
            if log._hush_read(c, cid) is not None:
                continue
            title = log._title(aead, cid, blob)
            if title == H.CRISIS_TITLE:
                continue
            trows = c.execute(
                "SELECT idx, text FROM turns WHERE conversation_id=? AND role='user'"
                " AND COALESCE(provenance,'') IN ('typed','voice') ORDER BY idx LIMIT ?",
                (cid, OWN_MSGS)).fetchall()
            try:
                texts = [log._open(aead, b, log._aad(cid, idx)).decode("utf-8")
                         for idx, b in trows]
            except Exception:
                continue
            # No message of the owner's own: the title came from shared or
            # pasted words, so it says nothing about what HE was asking.
            if not texts or _crisis(texts):
                continue
            words = words_of(title)
            for t in texts:
                words |= words_of(t)
            if words:
                out.append({"id": cid, "title": title, "updated": float(updated or 0),
                            "words": words})
    return out


def _small_rows(c, now: float) -> list:
    """(id, title blob, updated, questions, pinned, tag, project, archived) for
    every ordinary chat with one or two questions. One query, no text opened."""
    return c.execute(
        "SELECT c.id, c.title, c.updated, q.n, COALESCE(c.pinned, 0), c.tag_id, c.project,"
        " c.archived_at FROM conversations c JOIN (SELECT conversation_id, COUNT(*) AS n"
        " FROM turns WHERE role='user' GROUP BY conversation_id) q"
        " ON q.conversation_id = c.id WHERE COALESCE(c.kind, 'chat') = 'chat'"
        " AND q.n BETWEEN 1 AND ? ORDER BY c.updated ASC, c.id ASC LIMIT ?",
        (SMALL_QUESTIONS, SCAN_MAX)).fetchall()


def tidy_candidates(log, *, now: Optional[float] = None, kept=(), titles: bool = True) -> list:
    """[{"id", "title", "updated", "questions"}], oldest first: small ordinary
    chats, untouched for IDLE_DAYS, not archived, pinned, tagged or in a
    project, not hushed, not "A difficult moment", and not kept before.
    `titles=False` still opens titles when it can (to leave out "A difficult
    moment"), but answers without them when the key is unavailable, and every
    row's title is then "" (the weekly line only needs a count)."""
    if not log.db_path.exists():
        return []
    now = float(time.time() if now is None else now)
    try:
        aead = log._cipher()
    except Exception:
        aead = None
    if titles and aead is None:
        return []
    import jarvis_chat_log as H
    keep = set(kept or ())
    out = []
    with log._lock, closing(log._connect()) as c:
        for cid, blob, updated, n, pinned, tag, project, archived in _small_rows(c, now):
            if (archived or pinned or tag is not None or project
                    or cid in keep or float(updated or 0) > now - IDLE_DAYS * 86400):
                continue
            if log._hush_read(c, cid) is not None:
                continue
            title = log._title(aead, cid, blob) if aead is not None else ""
            if title == H.CRISIS_TITLE:
                continue
            out.append({"id": cid, "title": title if titles else "", "updated": float(updated or 0),
                        "questions": int(n)})
    return out


def counts(log=None, now: Optional[float] = None) -> Optional[dict]:
    """{"active", "small", "archived", "tidy"} or None when unreadable."""
    try:
        log = _log(log)
        if not log.db_path.exists():
            return {"active": 0, "small": 0, "archived": 0, "tidy": 0}
        now = float(time.time() if now is None else now)
        with log._lock, closing(log._connect()) as c:
            active = c.execute("SELECT COUNT(*) FROM conversations WHERE archived_at IS NULL"
                               ).fetchone()[0]
            archived = c.execute("SELECT COUNT(*) FROM conversations WHERE archived_at IS"
                                 " NOT NULL").fetchone()[0]
            small = sum(1 for r in _small_rows(c, now) if not r[7])
        with _LOCK:
            kept = _load()["kept"]
        tidy = len(tidy_candidates(log, now=now, kept=kept, titles=False))
        return {"active": int(active), "small": int(small), "archived": int(archived),
                "tidy": tidy}
    except Exception:
        return None


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def counts_words(log=None, now: Optional[float] = None) -> str:
    """One or two sentences for "how many chats do I have", or ""."""
    got = counts(log, now)
    if not got:
        return ""
    said = (f"In your list: {_plural(got['active'], 'chat', 'chats')}, "
            f"{got['small']} of them small (one or two questions). "
            f"Archived: {got['archived']}.")
    if got["tidy"]:
        said += (f" {_plural(got['tidy'], 'small chat has', 'small chats have')} not been "
                 "touched in two weeks - say \"tidy my chats\" to look through them.")
    return said


# --------------------------------------------------------------------------
#   The lines after an answer
# --------------------------------------------------------------------------

def off_record(request) -> bool:
    """Is this request a private or temporary chat? FAILS CLOSED: anything
    unreadable counts as off the record, so no line is added."""
    if not isinstance(request, dict):
        return True
    if request.get("private") is True or request.get("temporary") is True:
        return True
    try:
        import jarvis_private_chat
        if jarvis_private_chat.is_private(request):
            return True
    except Exception:
        pass
    try:
        import jarvis_intake
        return bool(jarvis_intake.temporary_body(request))
    except Exception:
        return False


def continue_line(conversation_id, own_words: str, *, spoken: bool = False,
                  now: Optional[float] = None, log=None) -> str:
    """The one-time "continue there?" line for a new chat's first message, or
    "". The caller has already checked it IS a first message, the owner's own
    words, and not a private, temporary, Live or crisis turn. Never raises."""
    try:
        cid = str(conversation_id or "").strip()
        if not cid or cid in _OFFERED:
            return ""
        new = words_of(own_words)
        if len(new) < MIN_SHARED or not continue_on():
            return ""
        if _crisis([str(own_words or "")]):
            return ""
        got = best_match(new, continue_candidates(_log(log), exclude=cid, now=now))
        if got is None:
            return ""
        if len(_OFFERED) >= _OFFERED_LIMIT:
            _OFFERED.clear()
        _OFFERED[cid] = True
        title, when = _short(got["title"]), when_words(got["updated"])
        return (CONTINUE_SPOKEN if spoken else CONTINUE_LINE).format(title=title, when=when)
    except Exception:
        return ""


def nudge_line(*, spoken: bool = False, now: Optional[float] = None, log=None) -> str:
    """The weekly "tidy my chats" line, or "". Looks at most once a day and is
    said at most once a week, only while the weekly tidy is on. Never raises."""
    try:
        now = float(time.time() if now is None else now)
        with _LOCK:
            data = _load()
            if (not data["tidy_on"] or now - data["checked"] < CHECK_EVERY
                    or now - data["nudged"] < NUDGE_EVERY):
                return ""
            data["checked"] = now
            _save(data)
            kept = list(data["kept"])
        n = len(tidy_candidates(_log(log), now=now, kept=kept, titles=False))
        if n < NUDGE_MIN:
            return ""
        with _LOCK:
            data = _load()
            data["nudged"] = now
            _save(data)
        return (NUDGE_SPOKEN if spoken else NUDGE_LINE).format(n=n)
    except Exception:
        return ""


def after_answer(conversation_id, own_words: str, *, first_turn: bool, off: bool,
                 live: bool = False, crisis: bool = False, spoken: bool = False,
                 now: Optional[float] = None, log=None, want: str = "both") -> str:
    """At most ONE line for after an answer: "continue there?" on a new chat's
    first message, else the weekly tidy line (`want`: "old", "tidy" or "both").
    "" on a private, temporary, Live or crisis turn. Since 2026-12-24 it is said
    at the pause after the answer, not at its end: jarvis_agent and jarvis_quick
    hand it to jarvis_offers, which allows one offer a day. Never raises."""
    try:
        if off or live or crisis:
            return ""
        line = ""
        if first_turn and own_words and want != "tidy":
            line = continue_line(conversation_id, own_words, spoken=spoken, now=now, log=log)
        return line if line or want == "old" else nudge_line(spoken=spoken, now=now, log=log)
    except Exception:
        return ""


def after_quick(body, own_words: str, intent: str = "", now: Optional[float] = None, *,
                want: str = "both", spoken: bool = False) -> str:
    """The same line for a fast-path answer, read from the request body.
    `spoken`: the wording with no brackets, whoever asked."""
    try:
        if intent == "chat_tidy" or not isinstance(body, dict):
            return ""
        msgs = body.get("messages") if isinstance(body.get("messages"), list) else []
        users = [m for m in msgs if isinstance(m, dict) and m.get("role") == "user"]
        last = users[-1] if users else {}
        return after_answer(body.get("conversation_id"), own_words or "",
                            first_turn=len(users) == 1, off=off_record(body),
                            live=last.get("live") is True,
                            spoken=spoken or last.get("provenance") in ("voice", "voice_unverified"), now=now, want=want)
    except Exception:
        return ""


# --------------------------------------------------------------------------
#   The chat sentences: "tidy my chats", "archive small chat 2", ...
# --------------------------------------------------------------------------

_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10}
_NUMW = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)"
_LIST = _NUMW + r"(?:\s*(?:,|and|&)?\s*" + _NUMW + r")*"
_SMALL = r"(?:the\s+|my\s+)?small\s+chats?"
_RX = {
    "list": re.compile(
        r"(?:(?:tidy|tidy\s+up|clean\s+up|declutter|sort\s+out)\s+(?:my\s+|the\s+)?"
        r"(?:old\s+|small\s+|stray\s+|little\s+)?(?:chats|conversations)(?:\s+(?:now|for\s+me))?"
        r"|(?:show|list)\s+(?:me\s+)?" + _SMALL +
        r"|what\s+small\s+chats\s+do\s+i\s+have"
        r"|which\s+(?:of\s+my\s+)?chats\s+(?:can|could|should)\s+i\s+(?:archive|tidy|tidy\s+up))"),
    "archive_all": re.compile(r"archive\s+(?:all|every)\s+(?:of\s+)?" + _SMALL),
    "keep_all": re.compile(r"keep\s+(?:all|every)\s+(?:of\s+)?" + _SMALL),
    "archive": re.compile(r"archive\s+" + _SMALL + r"\s+(?:number\s+|numbers\s+)?(?P<n>" + _LIST + r")"),
    "keep": re.compile(r"keep\s+" + _SMALL + r"\s+(?:number\s+|numbers\s+)?(?P<n>" + _LIST + r")"),
    "undo": re.compile(
        r"(?:undo|reverse)\s+(?:the\s+|that\s+|my\s+)?(?:chat\s+)?tidy(?:\s+up)?"
        r"|(?:put|bring)\s+(?:those|the|my)\s+(?:small\s+)?chats\s+back"
        r"|unarchive\s+(?:those|the|my)\s+small\s+chats"),
    "continue_off": re.compile(
        r"(?:stop|don'?t|do\s+not|never)\s+(?:suggest|suggesting|offer|offering)\s+"
        r"(?:old|older|earlier|other)\s+chats(?:\s+to\s+continue)?"),
    "continue_on": re.compile(
        r"(?:start|resume)\s+(?:suggesting|offering)\s+(?:old|older|earlier|other)\s+chats"
        r"(?:\s+(?:again|to\s+continue))?"),
}


def _numbers(text: str) -> list:
    out = []
    for tok in re.findall(_NUMW, text):
        n = int(tok) if tok.isdigit() else _NUMS[tok]
        if n not in out:
            out.append(n)
    return out


def parse(text: str) -> Optional[dict]:
    """{"act", "n": [numbers]} for a whole sentence about tidying chats, or None."""
    t = " ".join(str(text or "").lower().replace("’", "'").split()).strip(" .!?")
    t = re.sub(r"^(?:atlas|please)[\s,]+", "", t)
    t = re.sub(r"[\s,]+please$", "", t)
    if "chat" not in t and "tidy" not in t and "conversation" not in t:
        return None
    for act, rx in _RX.items():
        m = rx.fullmatch(t)
        if m:
            got = m.groupdict().get("n")
            return {"act": act, "n": _numbers(got) if got else []}
    return None


def _list_words(rows: list, total: int) -> str:
    if not rows:
        return ("You have no small chats to tidy: none with only one or two questions has "
                "sat untouched for two weeks (pinned, tagged and project chats are never "
                "suggested).")
    head = (f"{_plural(total, 'small chat has', 'small chats have')} sat untouched for two "
            "weeks" + (f". The oldest {len(rows)}:" if total > len(rows) else ":"))
    lines = [f"{i}. \"{_short(r['title'])}\" - {when_words(r['updated'])}, "
             f"{_plural(r['questions'], 'question', 'questions')}"
             for i, r in enumerate(rows, 1)]
    return "\n".join([head] + lines + [ANSWER_HELP])


def handle(f: dict, *, now: Optional[float] = None, log=None) -> str:
    """Run one parsed sentence. Always returns the words to say."""
    now = float(time.time() if now is None else now)
    act = (f or {}).get("act")
    if act == "continue_off":
        return set_continue(False)
    if act == "continue_on":
        return set_continue(True)
    try:
        log = _log(log)
    except Exception:
        return NO_HISTORY
    if act == "list":
        with _LOCK:
            kept = _load()["kept"]
        try:
            rows = tidy_candidates(log, now=now, kept=kept)
        except Exception:
            return NO_HISTORY
        shown = rows[:LIST_MAX]
        with _LOCK:
            data = _load()
            data["list"] = {"at": now, "ids": [r["id"] for r in shown]}
            _save(data)
        return _list_words(shown, len(rows))
    if act == "undo":
        return _undo(log, now)
    with _LOCK:
        data = _load()
    listed = data["list"]
    if not listed["ids"] or now - listed["at"] > LIST_TTL:
        return NO_LIST
    if act in ("archive_all", "keep_all"):
        picks = list(range(1, len(listed["ids"]) + 1))
    else:
        picks = list(f.get("n") or [])
    bad = [n for n in picks if not 1 <= n <= len(listed["ids"])]
    if bad or not picks:
        return (f"Your list has {len(listed['ids'])} small chats, so there's no number "
                f"{bad[0] if bad else 0}. Nothing was changed.")
    ids = [listed["ids"][n - 1] for n in picks]
    if act == "archive_all":
        ids = [i for i in ids if i not in data["kept"]]     # "keep" outranks "all"
    if act in ("keep", "keep_all"):
        with _LOCK:
            data = _load()
            for i in ids:
                if i not in data["kept"]:
                    data["kept"].append(i)
            data["kept"] = data["kept"][-KEPT_MAX:]
            _save(data)
        return (f"Kept {_plural(len(ids), 'chat', 'chats')}. I won't suggest "
                f"{'it' if len(ids) == 1 else 'them'} for tidying again.")
    done, gone = [], 0
    for i in ids:
        try:
            code, _out = log.set_archived(i, True)
        except Exception:
            code = 500
        if code == 200:
            done.append(i)
        else:
            gone += 1
    with _LOCK:
        data = _load()
        if done:
            data["archived"] = {"at": now, "ids": done}
        _save(data)
    said = (f"Archived {_plural(len(done), 'chat', 'chats')}. They're in History's Archived "
            "view, and \"undo the tidy\" brings them back.") if done else "Nothing was archived."
    if gone:
        said += f" {_plural(gone, 'chat was', 'chats were')} already gone."
    return said


def _undo(log, now: float) -> str:
    with _LOCK:
        data = _load()
    batch = data["archived"]
    if not batch["ids"] or now - batch["at"] > UNDO_TTL:
        return ("There's no recent tidy to undo. Any archived chat can be brought back from "
                "History's Archived view.")
    back = 0
    for i in batch["ids"]:
        try:
            code, _out = log.set_archived(i, False)
        except Exception:
            code = 500
        back += code == 200
    with _LOCK:
        data = _load()
        data["archived"] = {"at": 0.0, "ids": []}
        _save(data)
    return f"Put {_plural(back, 'chat', 'chats')} back in your list."


def _reset_for_tests() -> None:
    with _LOCK:
        _OFFERED.clear()
