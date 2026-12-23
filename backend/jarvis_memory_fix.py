"""jarvis_memory_fix.py - correct an everyday fact at once, show it, offer Undo;
and the everyday sentences about memory.

THE OWNER'S CHOICE (2026-12-22, docs/MEMORY-FOCUS-PLAN.md step 1): "Act, then
show me". Until now every correction was an approval card. Now a plain one is
made at once, the old fact is kept as history, and both apps show "was: ..."
with Undo.

A CORRECTION IS MADE WITHOUT A CARD ONLY WHEN ALL OF THIS HOLDS
  * it has already passed every other check automatic learning makes (own words,
    not outside text, not sensitive, not forgotten before - jarvis_auto_learn);
  * both facts fill the SAME one-at-a-time slot ("lives in", "sister is called",
    "owner's car is"), and exactly one saved fact does;
  * the owner's own message says something CHANGED or was WRONG ("now", "moved",
    "actually", "that's wrong"); for a name only WRONG counts, because "my
    sister is called Anna" beside "called Priya" may simply be a second sister;
  * that sentence is the owner's own plain statement, not a story or something
    somebody said;
  * replacing it loses nothing: the old words are short, say one thing, and are
    not a wider or narrower way of saying the new one;
  * the new words name something ("a Golf", "Leeds"), not a state it is in: "my
    car is broken now" does not replace "the car is a Fiesta";
  * the old fact is not sensitive, not pinned, and not in a topic switched off.
Anything else is a card, as before. Nothing is ever deleted here.

A correction said plainly in ordinary chat does not wait for the background
learner either (quick(), the owner's ask of 2026-12-22).

Fixed rules, no model, no network.
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from typing import Optional

#: The owner said it was WRONG, in the same sentence as the fact.
_WRONG = re.compile(
    r"\b(?:actually|correction|renamed"
    r"|(?:that's|that is|thats|you're|you are|it's|was|is) (?:wrong|not right|incorrect|mistaken)"
    r"|you got (?:that|it) wrong|i meant)\b", re.I)
#: ... or that it CHANGED. Not enough for a name: "my sister Anna now lives in
#: York" beside a sister called Priya is a second sister.
_CHANGED = re.compile(r"\b(?:now|moved|switched|swapped|instead|these days|new)\b", re.I)
#: Opening the message the fact came in: "No, ...", "That's wrong, ...".
_OPENS = re.compile(
    r"^\W*(?:no\b|nope\b|actually\b|correction\b|sorry\b"
    r"|(?:that's|that is|thats|you're|you are) (?:wrong|not right|incorrect|mistaken)"
    r"|you got (?:that|it) wrong|not right|wrong)", re.I)
#: The sentence must open as the owner's own statement ("No, I live in ...",
#: "Remember: my ..."), not a story or what somebody said.
_PLAIN = re.compile(
    r"^\W*(?:(?:no|nope|yes|actually|correction|sorry|well|so|and|but|oh|hey|hi|ok|okay|atlas|jarvis"
    r"|please|remember|note|that|by the way|just so you know|that's|that is|thats|you're|you are"
    r"|wrong|not right|incorrect|mistaken|you got (?:that|it) wrong|i meant|now|these days)\b\W*)*"
    r"(?:i|i'm|i've|my|we|we're|we've|our)\b", re.I)
_FRAMED = re.compile(
    r"\b(?:said|says|told|tells|thinks?|thought|believes?|claims?|story|novel|game|character|dream(?:t|ed)?"
    r"|imagine|pretend|suppose|example|script|poem|song|if|joking|kidding)\b", re.I)
#: An old fact that says a second thing would lose it.
_JOINED = re.compile(r"\b(?:with|and|because|but|since|until|from|who|which|when|near)\b|[,;(]")
_ARTICLE = re.compile(r"^(?:a|an|the|my|his|her|their|our)\b")
_MOST_WORDS = 5


def said_changed(fact: str, turns: list) -> bool:
    """Do the owner's own words say this changed, or that it was wrong? Only
    the message the fact came from counts: a "no" to something else does not."""
    import jarvis_auto_learn as AL
    mine = _slot(fact)
    name = mine is not None and mine[0][1] == "called"
    for t in turns or []:
        said = [str(x).replace("\u2019", "'") for x in AL.source_sentences(fact, [t])]
        said = [x for x in said if _PLAIN.match(x) and not _FRAMED.search(x)]
        if not said:
            continue
        if _OPENS.match(str(t or "")) or any(
                _WRONG.search(x) or (not name and _CHANGED.search(x)) for x in said):
            return True
    return False


def _slot(text: str):
    """(key, value) with "new" and "current" out of the key, or None."""
    import jarvis_auto_learn as AL
    got = AL._slot(text)
    if got is None:
        return None
    (who, name, prep), value = got
    return (re.sub(r"\b(?:new|current|old) ", "", who), name, prep), value


def _one_thing(mine, theirs) -> bool:
    """Is swapping `theirs` for `mine` a plain change that loses nothing?"""
    (_who, name, _prep), new = mine
    old = theirs[1]
    if _JOINED.search(old) or len(old.split()) > _MOST_WORDS:
        return False
    if name == "lives" and (_ARTICLE.match(old) or _ARTICLE.match(new)):
        return False                        # "in a flat" does not replace "in Leeds"
    a, b = set(re.findall(r"\w+", new)), set(re.findall(r"\w+", old))
    return bool(a) and bool(b) and not (a <= b or b <= a)


def _names_something(fact: str) -> bool:
    """Does the new value name a thing (a capital or a number: "a Golf", "Leeds",
    "Pixel 9") and not a state ("broken", "constant chaos", "home")?"""
    got = _slot(fact)
    if got is None:
        return False
    (who, name, prep), value = got
    if name == "called" or prep == "as" or "favourite" in who or "favorite" in who:
        return True
    at = str(fact).lower().rfind(value) if value else -1
    return at >= 0 and bool(re.search(r"[A-Z0-9]", str(fact)[at:at + len(value)]))


def _same_slot(fact: str, store, exclude=()) -> list:
    mine = _slot(fact)
    if mine is None:
        return []
    out = []
    for h in store.search(fact, k=12, word_floor=0.0, topics="all") or []:
        if h.get("current") is False or int(h["id"]) in exclude:
            continue
        theirs = _slot(str(h.get("text") or ""))
        if theirs is not None and theirs[0] == mine[0] and theirs[1] != mine[1]:
            out.append((h, theirs))
    return out


def replaceable(fact: str, store, exclude=()) -> Optional[dict]:
    """The ONE saved fact `fact` may replace without a card, or None. Any
    trouble reading is None: the correction is then a card."""
    try:
        import jarvis_auto_learn as AL
        found = _same_slot(fact, store, exclude)
        if len(found) != 1:
            return None
        hit, theirs = found[0]
        old = store.get(int(hit["id"]))
        if not old or old.get("erased_at") is not None or old.get("valid_to") is not None:
            return None
        text = str(old.get("text") or "")
        meta = AL.json.loads(old.get("meta") or "{}")
        if (not isinstance(meta, dict) or meta.get("sensitive") or AL.is_sensitive_fact(text)
                or AL.is_sensitive_fact(fact) or store.is_pinned(int(old["id"]))
                or int(old["id"]) in store.topic_blocked("visible")
                or not _one_thing(_slot(fact), theirs) or not _names_something(fact)):
            return None
        return {"id": int(old["id"]), "text": text}
    except Exception:                       # noqa: BLE001 - unsure is a card
        return None


def correctable(fact: str, turns: list, store) -> Optional[dict]:
    """The saved fact this one corrects at once, or None (a card then)."""
    try:
        return replaceable(fact, store) if said_changed(fact, turns) else None
    except Exception:                       # noqa: BLE001
        return None


def apply(store, new_id: int, old_id: int) -> str:
    """End the old fact now the new one is saved. Looked up again first: two
    corrections in one message ("York ... no, Leeds") must each end the one
    before it. "moved", "older_news" or "" as jarvis_places.apply_move says."""
    import jarvis_places
    new = store.get(int(new_id))
    if not new:
        return ""
    again = replaceable(str(new.get("text") or ""), store, exclude=(int(new_id),))
    target = int(again["id"]) if again else int(old_id)
    done = jarvis_places.apply_move(store, int(new_id), target)
    if done == "moved":
        store.mark_corrected(int(new_id), target)
    return done


# --------------------------------------------------------------------------
#   A plain correction in ordinary chat, without the learner's wait
# --------------------------------------------------------------------------
#
# The learner waits for a pause and then rests for minutes, because it asks the
# AI model. "I live in Leeds now" needs no model: this writes the sentence the
# learner would have written, and jarvis_auto_learn.after_pass puts it through
# every check it always makes. Only a message that is ONE short plain statement
# correcting ONE saved fact is taken. Everything else waits as before.

_LEAD = re.compile(_PLAIN.pattern[:_PLAIN.pattern.rindex("(?:i|i'm")] + r"(?=(?:i|i'm|my)\b)", re.I)
_TAIL = re.compile(r"[\s,]+(?:now|these days|instead|actually)$", re.I)
#: A word that makes the statement more than "it is now this".
_MORE = re.compile(
    r"\b(?:not|never|no|or|for|at|on|to|by|if|so|still|also|too|again|only|just|soon|later|next|last|today"
    r"|tonight|tomorrow|yesterday|week|weeks|month|months|year|years|day|days|weekend|weekends|right"
    r"|sometimes|maybe|perhaps|probably|almost|nearly|basically|apparently|used|now|instead|than|like"
    r"|i|you|he|she|they|we|it)\b", re.I)
_TO_FACT = (
    (re.compile(r"^i(?: now)? (live|work|drive) ", re.I), lambda m: f"The owner {m.group(1).lower()}s "),
    (re.compile(r"^(?:i'm|i am)(?: now)? (living|working) ", re.I),
     lambda m: f"The owner is {m.group(1).lower()} "),
    (re.compile(r"^my (?:(?:new|current) )?", re.I), lambda m: "The owner's "),
)
_taken: "OrderedDict[str, None]" = OrderedDict()
_taken_lock = threading.Lock()
_TAKEN_MOST = 200


def as_fact(text) -> str:
    """The saved-fact sentence for a message that is one short plain statement
    about the owner, or ""."""
    said = str(text or "").replace("\u2019", "'").strip()
    if not said or len(said) > 120 or "\n" in said or "?" in said:
        return ""
    m = _LEAD.match(said)
    if not m:
        return ""
    rest = _TAIL.sub("", said[m.end():].rstrip(" .!")).strip()
    if _JOINED.search(rest) or re.search(r"[.!:;]\s", rest):
        return ""
    for rx, put in _TO_FACT:
        if rx.match(rest):
            fact = rx.sub(put, rest, count=1)
            got = _slot(fact)
            if (got is None or not got[1] or len(got[1].split()) > _MOST_WORDS
                    or _MORE.search(got[1]) or not _names_something(fact)):
                return ""
            return fact
    return ""


def was_taken(text) -> bool:
    """Was this message already dealt with by quick()? The learner then leaves it out."""
    with _taken_lock:
        return " ".join(str(text or "").split()) in _taken


def _take(text, on: bool) -> None:
    key = " ".join(str(text or "").split())
    with _taken_lock:
        _taken.pop(key, None)
        if on:
            _taken[key] = None
            while len(_taken) > _TAKEN_MOST:
                _taken.popitem(last=False)


def quick(messages, *, conversation_id=None, learning_on: bool = True, extract=None,
          publish=None) -> Optional[dict]:
    """The newest message, if it is a plain correction: after_pass's result, or
    None when the learner should read it in its own time. Never raises."""
    try:
        import jarvis_auto_learn as AL
        import jarvis_intake
        last = messages[-1] if isinstance(messages, list) and messages else None
        text = last.get("content") if isinstance(last, dict) and last.get("role") == "user" else None
        if not isinstance(text, str) or not text.strip():
            return None
        _take(text, False)                  # said again: judged afresh
        fact = as_fact(text)
        if not fact or AL.check_settings(learning_on):
            return None
        mine = jarvis_intake.owner_turns(messages, jarvis_intake.ORIGIN_OWNER)
        if not mine or mine[-1].get("content") != text:
            return None                     # a game, a crisis, a command ...
        if correctable(fact, [text], AL._store()) is None:
            return None
        if extract is None:
            import jarvis_extract as extract  # type: ignore
        put = extract.propose_verbatim(fact, source="conversation")
        if not put.get("queued"):
            return None
        _take(text, True)
        more = {"publish": publish} if publish else {}
        return AL.after_pass([{"id": put["proposal_id"]}], [{"role": "user", "content": text}],
                             conversation_id=conversation_id, learning_on=learning_on,
                             extract=extract, by_rule=True, **more)
    except Exception:                       # noqa: BLE001 - the learner reads it later
        return None


# --------------------------------------------------------------------------
#   Everyday sentences about memory
# --------------------------------------------------------------------------

_FACT = r"(?:memory|memories|fact|saved fact|thing you (?:just )?(?:saved|remembered))"
_ABOUT = re.compile(
    r"(?:what(?: all)?|everything) (?:do )?(?:you|atlas|jarvis) (?:know|remember) about me"
    r"|(?:tell|show) me (?:what|everything) (?:you|atlas|jarvis) (?:know|remember)s? about me"
    r"|what have you (?:got )?(?:saved|stored|remembered) about me")
_LAST = re.compile(
    r"what did you (?:just )?(?:save|remember|store)(?: about me)?(?: just now)?"
    r"|(?:did you|have you) (?:just )?(?:change|update|correct|save)d? (?:a|any|my) " + _FACT +
    r"|what (?:did you change|have you changed) in (?:my|your) memory"
    r"|which (?:memories|facts) did you (?:change|update|correct)")
_UNDO = re.compile(
    r"undo (?:that|the last|this|my last|the) (?:memory(?: change| update)?|correction|fact)"
    r"|put (?:the|that) old (?:memory|fact) back"
    r"|(?:change|put) that (?:memory|fact) back")
_WHICH = re.compile(
    r"(?:forget|delete|remove|get rid of) (?:that|this|the last|a) " + _FACT)
_OFF = re.compile(
    r"(?:turn|switch) (?:off (?:automatic )?learning|(?:automatic )?learning off)"
    r"|(?:stop|pause) (?:automatic )?learning(?: (?:things |facts )?about me)?"
    r"|(?:don't|do not|stop) (?:learn|remember)(?:ing)? (?:things|anything|facts) about me"
    r"(?: automatically)?")
_ON = re.compile(
    r"(?:turn|switch) (?:on (?:automatic )?learning|(?:automatic )?learning (?:back )?on)"
    r"|(?:start|resume) (?:automatic )?learning(?: about me)?(?: again)?")
#: "don't mention my job" on its own is an order about the text being written,
#: so "mention" and "talk about" need "stop" in front, or "again" after.
_QUIET = re.compile(
    r"(?:don't|do not|stop|please don't|never) (?:keep )?bring(?:ing)? up (?P<w>my [\w' -]{2,40}?)"
    r"(?: (?:any ?more|again|to me))?"
    r"|(?:don't|do not|stop) bring(?:ing)? (?P<w2>my [\w' -]{2,40}?) up(?: (?:any ?more|again))?"
    r"|(?:stop|don't keep) (?:mentioning|talking about) (?P<w3>my [\w' -]{2,40}?)"
    r"(?: (?:any ?more|again|to me))?"
    r"|(?:don't|do not|never) (?:mention|talk about) (?P<w4>my [\w' -]{2,40}?)"
    r" (?:any ?more|again|to me)")
_LOUD = re.compile(
    r"(?:you can|you may|it's ok(?:ay)? to) (?:bring up|mention|talk about) "
    r"(?P<w>my [\w' -]{2,40}?)(?: (?:again|now))?")


def _norm(text) -> str:
    s = re.sub(r"\s+", " ", str(text or "").replace("\u2019", "'").strip().lower())
    s = re.sub(r"^(?:(?:hey |ok |okay )?(?:atlas|jarvis)[, ]+|(?:please|so|and|but|can you|could you) )+",
               "", s)
    s = re.sub(r"[?.! ]+$", "", s)
    return re.sub(r"[, ]+(?:please|atlas|jarvis)$", "", s)


def parse(text) -> Optional[dict]:
    """{"act": ...} for a whole sentence of ours, or None."""
    s = _norm(text)
    if not s or len(s) > 120:
        return None
    for act, rx in (("about", _ABOUT), ("last", _LAST), ("undo", _UNDO), ("which", _WHICH),
                    ("on", _ON), ("off", _OFF)):
        if rx.fullmatch(s):
            return {"act": act}
    for act, rx in (("quiet", _QUIET), ("loud", _LOUD)):
        m = rx.fullmatch(s)
        if m:
            return {"act": act, "words": next(g for g in m.groups() if g).strip()}
    return None


def recent(store, limit: int = 4) -> list:
    """The facts Atlas saved by itself most lately, still in use."""
    import jarvis_auto_learn as AL
    return AL.list_auto(limit, store=store, topics="use")["facts"][:limit]


def last_correction(store) -> Optional[dict]:
    """The newest correction that can still be undone, or None."""
    for f in recent(store, 30):
        was = f.get("replaced")
        if was and was.get("undo"):
            return {"id": f["id"], "text": f["text"], "was": was["text"]}
    return None


#: (heading, what a saved fact of that kind looks like). First match wins.
_GROUPS = (
    ("Home and work", re.compile(r"^(?:the )?owner (?:now )?(?:lives|live|works|work|moved|studies"
                                 r"|is based|drives|owns)\b|\b(?:job|office|house|flat|car)\b", re.I)),
    ("People and pets", re.compile(r"\bowner'?s (?:\w+ )?(?:sister|brother|mum|mom|dad|mother|father"
                                   r"|wife|husband|partner|son|daughter|friend|boss|manager|cat|dog"
                                   r"|aunt|uncle|cousin|neighbou?r|colleague)\b", re.I)),
    ("Projects", re.compile(r"\b(?:project|building|app|website|code|coding)\b", re.I)),
    ("Likes", re.compile(r"\b(?:likes?|loves?|enjoys?|prefers?|favou?rites?|hates?|dislikes?)\b", re.I)),
)
_EACH = 5


def about(store) -> tuple:
    """(words, fact ids) for "what do you know about me?". Sensitive facts and
    ones kept quiet are counted, never read out."""
    import jarvis_auto_learn as AL
    groups, ids = {}, []
    sensitive = quiet = 0
    rows = store.current_facts(400, topics="use")
    for r in rows:
        text = " ".join(str(r.get("text") or "").split())
        if not text:
            continue
        try:
            meta = AL.json.loads(r.get("meta") or "{}")
        except ValueError:
            meta = {}
        meta = meta if isinstance(meta, dict) else {}
        if meta.get("quiet") is True:
            quiet += 1
        elif meta.get("sensitive") or AL.is_sensitive_fact(text):
            sensitive += 1
        else:
            name = next((n for n, rx in _GROUPS if rx.search(text)), "Other")
            groups.setdefault(name, []).append((int(r["id"]), text))
    if not groups and not sensitive and not quiet:
        return ("I have not saved anything about you yet. Tell me something, or say "
                "\"Remember: ...\".", [])
    count = sum(map(len, groups.values()))
    lines = [f"I have {count} everyday {'fact' if count == 1 else 'facts'} saved about you."
             if count else "I have no everyday facts saved about you."]
    for name in [n for n, _rx in _GROUPS] + ["Other"]:
        got = groups.get(name)
        if not got:
            continue
        lines.append(f"\n**{name}**")
        lines += [f"- {t}" for _i, t in got[:_EACH]]
        ids += [i for i, _t in got[:_EACH]]
        if len(got) > _EACH:
            lines.append(f"- and {len(got) - _EACH} more")
    left = []
    if sensitive:
        left.append(f"{sensitive} on sensitive topics")
    if quiet:
        left.append(f"{quiet} you asked me not to bring up")
    if left:
        lines.append(f"\nI left out {' and '.join(left)}.")
    lines.append("\nEverything is under Brain, Memory. To fix one, just tell me: \"that's wrong, "
                 "I live in Leeds now\".")
    return "\n".join(lines), ids


def undo_last(store) -> tuple:
    """(words, fact ids) - put back the fact the newest correction replaced."""
    last = last_correction(store)
    if last is None:
        return "There is no memory correction I can undo.", []
    out = store.undo_correction(last["id"])
    if not out.get("ok"):
        return "I could not undo that: one of the two facts has changed since. Nothing changed.", []
    return f"Undone. I am back to: {last['was']}", [out["restored"]]


def last_words(store) -> tuple:
    rows = recent(store)
    if not rows:
        return "I have not saved anything by myself yet.", []
    lines = ["The newest facts I saved about you:"]
    for f in rows:
        was = f.get("replaced")
        lines.append(f"- {f['text']}" + (f" (was: {was['text']})" if was else ""))
    if any((f.get("replaced") or {}).get("undo") for f in rows):
        lines.append("\nSay \"undo that correction\" to put the newest old one back.")
    return "\n".join(lines), [f["id"] for f in rows]


def _said_words(text) -> set:
    """Whole words, without "'s": "Owner's ex is called Sam" -> {owner, ex, ...}."""
    return {re.sub(r"'s?$", "", w) for w in re.findall(r"[\w']+", str(text or "").lower())}


def naming(store, words) -> list:
    """The saved facts that hold every word of a short subject ("my ex")."""
    want = _said_words(words) - {"my", "the", "a", "an", "old", "any", "more"}
    if not want:
        return []
    return [{"id": int(r["id"]), "text": str(r["text"])}
            for r in store.current_facts(2000, topics="all") if want <= _said_words(r.get("text"))]


def set_quiet(store, found: list, on: bool) -> int:
    """Hold back (or allow again) each fact. Returns how many took it."""
    return sum(1 for f in found
               if store.feedback(int(f["id"]), "quiet", on=on).get("ok"))
