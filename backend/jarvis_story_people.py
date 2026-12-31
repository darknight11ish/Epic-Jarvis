"""jarvis_story_people.py - a profile for each person on the Story desk: their
brainstorming board, what to go gently with, notes, files, progress, and help with asking.

NEW MODULE, shipped whole (2026-12-25), and the second half of jarvis_story_desk.py,
which owns the route (/api/stories), the folders and the model lane. The owner's ask:
"helping to brainstorm the best way to go about asking about what stories they want to
talk about, knowing how to set boundaries, knowing how to build trust around potentially
really sensitive things ... different profiles for each family member that includes their
own brainstorming board and progress and files and notes and more".
Design and sources: docs/STORY-DESK-DESIGN.md. API: docs/JARVIS-API.md.

IN PLAIN WORDS
  * The board: small cards in four columns (Ideas, To ask, To write, Told). Each says
    whose idea it was, theirs or yours.
  * "Go gently": what not to bring up, what to ask about first, what may be heard but not
    written, and what helps them. These are the OWNER'S notes, so the apps hide them in
    the "Family is here" view.
  * Help with asking: a plan for one sitting, and gentle ways into one subject.
  * Picked up over time: Atlas reads each transcript once and keeps short pieces of what the
    person SAID - people, places, things they love, sayings - each with its place in the
    recording. Never a guess about them. Sensitive ones wait for the owner's yes.
  * An editor's order of work (big picture, then flow, then details) for each page.
  * A story tree: a seed that grows as the story does, and a check-in when you ask, or as
    often as you choose.
  * Finish: what they want at the end, a last check, and one finished copy on this PC.
    The person's own yes is what makes it finished; Atlas only checks.
  * Pages move from rough, to read to them, to agreed. Changing an agreed page says so.

THE RULES IT KEEPS (tests: test_story_people.py)
  * Atlas adds no idea, memory or story to the board. It asks open questions, and points
    at cards that may belong together.
  * A question that touches something under "Don't bring it up" is dropped by code.
  * Words about wanting to die get the crisis help line, never story help.
  * Nothing here is learned, sent anywhere, or put in Atlas's memory. The notes are plain
    files on this PC: anyone who can open the folder can read them, and the apps say so.

    python3 backend/test_story_people.py
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import os
import re
import secrets
import threading
import unicodedata
from pathlib import Path

import jarvis_story_desk as D

FILES, FINISHED = "files", "finished"
CARDS_MAX, CARE_MAX, NOTES_KEPT, SITTINGS_MAX = 300, 60, 200, 300
FILE_PIECE = 1024 * 1024
FILE_MAX = 64 * 1024 * 1024
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
            ".gif": "image/gif"}
FILE_EXTS = frozenset(PICTURES) | {".heic", ".pdf", ".docx", ".txt", ".md", ".rtf", ".odt"}

COLUMNS = {"idea": "Ideas", "ask": "To ask", "write": "To write", "told": "Told"}
TAGS = {"moment": "A moment", "person": "Someone", "place": "A place", "thing": "An object or photo",
        "feeling": "A feeling", "question": "A question", "other": "Something else"}
CARE = {"avoid": ("Don't bring it up", "Atlas will not suggest questions about these."),
        "gently": ("Ask first, gently", "Ask if now is a good time. Let them say no."),
        "unwritten": ("Hear it, don't write it", "Atlas points it out if it turns up on a page."),
        "helps": ("What helps them", "A time of day, a chair by the window, tea, a photo to hold.")}
WENT = {"well": "It went well", "mixed": "Some of it was hard", "hard": "It was a hard one", "tired": "They were tired"}
PAGE_STATES = {"rough": "Rough", "working": "Working on it", "read": "Read to them", "agreed": "They are happy with it"}
ABOUT = {"called": 60, "relation": 60, "born": 40, "place": 120, "about": 1500}

#: What they want at the end. (name, what it means, the finished copy: type size and spacing)
GOALS = {
    "unsure": ("Not sure yet", "That is fine. Start with one page and see.", None),
    "keep": ("Kept safe for the family", "A clean copy in this person's folder.", (12, 1.3)),
    "aloud": ("Read out loud at a gathering", "Big type and room to breathe on the page.", (18, 1.8)),
    "booklet": ("A printed family booklet", "Easy reading type, ready for a printer or a copy shop.", (13, 1.4)),
    "editor": ("Sent to an editor or a magazine", "Standard manuscript pages: 12 point, double spaced.", (12, 2.0)),
}
NOTICED = {"person": "People they talk about", "place": "Places", "love": "Things they love",
           "saying": "Their own sayings", "did": "Things they did", "belief": "What matters to them"}
NOTICED_MAX = 400
#: What an editor would work on, in the usual order: there is no use polishing a sentence in a
#: scene that may move. The kinds are this desk's own feedback buttons.
EDITOR = {
    "rough": ("Get it down", "Don't fix anything yet. When it is all there, look at the order.", ["questions", "outline"]),
    "working": ("Order and flow", "What does each paragraph do? Where would a reader slow down?", ["outline", "read"]),
    "read": ("Details", "Check names, years and small slips. Then ask them if it is right.", ["sources", "check"]),
    "agreed": ("Done", "They are happy with it. Leave it be, or read it out loud once more.", ["check"]),
}

#: Ways to tell a story. The model may only point at one of these; it cannot add its own.
ANGLES = {
    "one_day": ("One day", "Stay inside a single day and let the rest show through it."),
    "object": ("One object", "Follow a thing they kept: who held it, where it went."),
    "place": ("One place", "A kitchen, a street, a shop: who came through it over the years."),
    "turning": ("Before and after", "The last ordinary moment, then the first one that was different."),
    "two_sides": ("Two people, two memories", "Tell it both ways. Don't pick a winner."),
    "letter": ("A letter", "Write it to someone who was there, or someone who missed it."),
    "saying": ("Something they always said", "Start from the words, then where they came from."),
}

#: Atlas's own words, checked by hand, so nothing delicate depends on a model.
GUIDE = (
    ("Before you ask", (
        "Ask what THEY would like to talk about, before you say what you hope to hear.",
        "Say why you are doing it, who will see it, and that they can change their mind later.",
        "Agree on what is off limits. \"Is there anything you'd rather I didn't ask about?\" is a kind question.",
        "Tell them plainly: they can skip a question, stop, or ask you to turn the recording off.",
        "Bring a photo or an old object. It is easier to talk about a thing than about yourself.")),
    ("While they talk", (
        "One question at a time. Short ones. Then wait.",
        "Let silence be. Count to ten in your head; the best part often comes after it.",
        "Follow what they lean into, not your list.",
        "Say back what you heard, in their words. Don't correct a date in the middle of a story.",
        "Don't offer the answer inside the question. A suggested detail can turn into a memory.")),
    ("If it gets tender", (
        "Slow down. \"We can stay here, move on, or stop. What would you like?\"",
        "Don't ask for more detail than they offer.",
        "Tears are not a mistake, and you don't have to fix them. Offer a break and some water.",
        "Ask whether that part should be kept, or left out. \"Keep out\" marks it for you.",
        "If it is more than the two of you can hold, stop for the day. A doctor or a counsellor can help "
        "in ways a story can't.")),
    ("Ending well", (
        "Don't stop on the hardest part. Finish with something easy or good.",
        "Ask: \"What have I not asked you about?\"",
        "Thank them for something particular that they said.",
        "Check on them the next day. Ask how they are, not how the story is.")),
    ("Keeping their trust", (
        "Read the page to them before anyone else sees it.",
        "If they want something out, take it out. You don't need a reason.",
        "Other people in the story have feelings too. Ask yourself who might be hurt by it.",
        "Two people can remember one day differently. Keep both.")),
)
OPENERS = ("What stories would you like to tell?",
           "Which of them do you hope the family never forgets?",
           "Is there anything you'd rather I didn't ask about?")
CLOSERS = ("What have I not asked you about?",
           "Is there anything from today you'd like me to leave out?",
           "What would you like to talk about next time?")
MAY_I = "There's something I've wondered about, and it's fine to say no. Is now a good time to ask?"
WAY_OUT = "We can leave that there. What would you like to talk about instead?"
TENDER = "You noted to go gently with this. Ask first, and take the first answer, even if it is no."
OFF_LIMITS = ("You noted not to bring this up, so I won't suggest ways to ask. If they raise it themselves, "
              "listen, and let them lead.")


# --------------------------------------------------------------------------
#   The notes file: this module's own corners of it
# --------------------------------------------------------------------------

#: The story tree a person can choose. "atlas" is the one the seed gives them, as before. "fruit" and
#: "leafy" ask for any tree of that group, and the seed picks which.
FRUIT_TREES = {"orange": "Orange", "avocado": "Avocado", "coffee": "Coffee", "blossom": "Cherry blossom"}
LEAFY_TREES = {"oak": "Oak", "willow": "Willow", "maple": "Maple"}
TREE_GROUPS = {"fruit": FRUIT_TREES, "leafy": LEAFY_TREES}
TREE_KINDS = {"atlas": "Let Atlas choose", "fruit": "Any fruit tree", **FRUIT_TREES,
              "leafy": "Any leafy tree", **LEAFY_TREES}


def drawn_kind(picked: str, seed: int) -> str:
    """The tree to draw for what was picked: the same one every time for the same person."""
    group = list(TREE_GROUPS.get(picked, {}))
    return group[seed % len(group)] if group else picked


def _rows(names: dict) -> list:
    return [{"id": k, "name": v} for k, v in names.items()]


def tidy(got: dict) -> dict:
    """Fill in what an older or hand-edited notes file does not have."""
    got["order"] = [n for n in got["order"] if isinstance(n, str)] if isinstance(got.get("order"), list) else []
    for key in ("board", "care", "notes", "sittings", "noticed"):
        got[key] = [r for r in got[key] if isinstance(r, dict)] if isinstance(got.get(key), list) else []
    got["skipped"] = [q for q in got["skipped"] if isinstance(q, str)] if isinstance(got.get("skipped"), list) else []
    for key in ("profile", "files", "pages", "heard"):
        if not isinstance(got.get(key), dict):
            got[key] = {}
    if got.get("tree_kind") not in TREE_KINDS:
        got["tree_kind"] = "atlas"
    for row in got["board"]:
        row["col"] = row.get("col") if row.get("col") in COLUMNS else "idea"
        row["tag"] = row.get("tag") if row.get("tag") in TAGS else "other"
    return got


def _today() -> str:
    return _dt.date.today().isoformat()


def _open(body: dict) -> tuple:
    folder = D._person(body.get("person"))
    return folder, D._notes(folder)


def _drop(notes: dict, key: str, rid) -> None:
    left = [r for r in notes[key] if r.get("id") != rid]
    if len(left) == len(notes[key]):
        raise D.Refused("That is not there any more.", 404)
    notes[key] = left


def profile_set(body: dict) -> dict:
    folder, notes = _open(body)
    for key, limit in ABOUT.items():
        if key in body:
            notes["profile"][key] = D._words(body[key], limit)
    if "photo" in body:
        notes["profile"]["photo"] = D._id("x", _file(folder, body["photo"]).name) if body["photo"] else ""
    if "goal" in body:
        if body["goal"] not in GOALS:
            raise D.Refused("That is not one of the choices.")
        notes["profile"]["goal"] = body["goal"]
    if "notice" in body:
        notes["profile"]["notice"] = body["notice"] is True
    D._save_notes(folder, notes)
    return {"said": "Saved."}


# --------------------------------------------------------------------------
#   The board
# --------------------------------------------------------------------------

def card(body: dict) -> dict:
    """Add, change, move or remove ONE card. Every word on it was typed or said by a person."""
    folder, notes = _open(body)
    if body.get("remove"):
        _drop(notes, "board", body["remove"])
        D._save_notes(folder, notes)
        return {"said": "Removed."}
    row = next((r for r in notes["board"] if r.get("id") == body.get("id")), None)
    if body.get("id") and row is None:
        raise D.Refused("That card is not there any more.", 404)
    new = row is None
    row = dict(row or {"id": "c_" + secrets.token_hex(6), "text": "", "col": "idea", "tag": "other",
                       "by": "me", "on": _today()})
    if "text" in body:
        row["text"] = D._words(body["text"], 600)
    for key, choices in (("col", COLUMNS), ("tag", TAGS), ("by", ("me", "them", "atlas"))):
        if key in body:
            if body[key] not in choices:
                raise D.Refused("That is not one of the choices.")
            row[key] = body[key]
    if body.get("file"):
        row["file"] = D._id("x", _file(folder, body["file"]).name)
    if body.get("page"):
        row["page"] = D._id("g", D._page(folder, body["page"]).name)
    if body.get("rec"):
        row["rec"] = D._id("r", D._recording(folder, body["rec"]).name)
        row["at"] = round(D._number(body.get("at"), 0, 24 * 3600), 1)
    if not row["text"] and not row.get("file"):
        raise D.Refused("Write a few words on the card.")
    if new and len(notes["board"]) >= CARDS_MAX:
        raise D.Refused(f"This board already has {CARDS_MAX} cards.", 409)
    was = next((r.get("col") for r in notes["board"] if r.get("id") == row["id"]), None)
    if new or row["col"] != was or "before" in body:        # new words alone never move a card
        rest = [r for r in notes["board"] if r.get("id") != row["id"]]
        at = next((i for i, r in enumerate(rest) if r.get("id") == body.get("before")), len(rest))
        rest.insert(at, row)
        notes["board"] = rest
    else:
        notes["board"] = [row if r.get("id") == row["id"] else r for r in notes["board"]]
    D._save_notes(folder, notes)
    return {"said": "Added." if new else "Saved.", "card": row}


# --------------------------------------------------------------------------
#   Going gently
# --------------------------------------------------------------------------

def care(body: dict) -> dict:
    folder, notes = _open(body)
    if body.get("remove"):
        _drop(notes, "care", body["remove"])
        D._save_notes(folder, notes)
        return {"said": "Removed."}
    if body.get("kind") not in CARE:
        raise D.Refused("Pick what kind of note this is.")
    words = D._words(body.get("words"), 300)
    if not words:
        raise D.Refused("Type a few words.")
    if body["kind"] != "helps" and not _keys(words):
        raise D.Refused("Use a word that names it, like a name or \"divorce\". Atlas looks for that word, so it can't "
                        "watch for this yet.")
    if len(notes["care"]) >= CARE_MAX:
        raise D.Refused(f"There are already {CARE_MAX} of these.", 409)
    row = {"id": "k_" + secrets.token_hex(6), "kind": body["kind"], "words": words, "on": _today()}
    notes["care"].append(row)
    D._save_notes(folder, notes)
    return {"said": "Saved on this PC, and hidden while \"Family is here\" is on.", "care": row}


def _stem(word: str) -> str:
    """A word without its ending, so \"divorced\" meets \"divorce\", and \"babies\" \"baby\"."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for end in ("ing", "ed", "es", "s", "e"):
        if word.endswith(end) and len(word) - len(end) >= 3 and not word.endswith("ss"):
            word = word[:-len(end)]
            break
    word = word[:-1] if len(word) > 4 and word[-1] == "e" else word
    return word[:-1] if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "aeiousl" else word


_SMALL = frozenset("ask please don dont avoid never leave alone keep topic anyone mr ms dr st ok oh ah uh um eh".split())
#: Words that say nothing about the subject itself.
_LOOSE = frozenset("""anything everything something talking mention mentions details about family happened
stories story bring subject topic them their they other people person during after before when where with""".split())


#: Words so ordinary that they only count when a note has nothing better.
_EVERYDAY = frozenset(_stem(w) for w in """house home work job school town street church year day night morning old new big
little man woman boy girl summer winter""".split())


def _keys(words: str) -> set:
    """The words of a note that carry its subject. \"The house fire\" is about the fire."""
    got = {_stem(w) for w in re.findall(r"[a-z\u00c0-\u024f0-9]{2,}", D._flat(words))
           if w not in D._COMMON and w not in _LOOSE and w not in _SMALL}
    return got - _EVERYDAY or got


def hush(folder: Path, notes: dict) -> None:
    """Take back anything already picked up from a moment that is now kept out."""
    out = {(rid, D._flat(words)) for rid, _i, words in out_lines(folder, notes)}
    for row in notes["noticed"]:
        if any(rid == row.get("rec") and D._flat(row.get("quote")) in words for rid, words in out):
            row.update(gone=True, wait=False)


def touches(text: str, notes: dict, kinds=("avoid",)) -> str:
    """The owner's own note that `text` touches, or ''. A plain word match: it can miss a
    subject said in other words, and the apps say so."""
    said = {_stem(w) for w in re.findall(r"[a-z\u00c0-\u024f0-9]{2,}", D._flat(text))}
    for row in notes.get("care") or []:
        if row.get("kind") in kinds and _keys(str(row.get("words"))) & said:
            return str(row.get("words"))
    return ""


def out_lines(folder: Path, notes: dict) -> list:
    """[(recording id, line number, words)] near each "keep out" mark: the line being said
    at the mark, and any others up to its end."""
    out = []
    marks = [m for m in notes["marks"] if m.get("out")]
    if not marks:
        return out
    for name, (path, _head) in D._transcripts(folder).items():
        rid = D._id("r", name)
        mine = [m for m in marks if m.get("rec") == rid]
        if not mine:
            continue
        try:
            rows = D.lines_of(D._tr()._read_transcript(str(D._inside(path)))[0])
        except ValueError as exc:                           # never carry on as if nothing were private
            raise D.Refused(f"A transcript with \"Keep out\" moments could not be read, so I stopped. {exc}", 409)
        for m in mine:
            at, until = float(m.get("at") or 0), float(m.get("until") or m.get("at") or 0)
            for n, row in enumerate(rows):
                ends = rows[n + 1]["at"] if n + 1 < len(rows) else 1e9
                if row["at"] <= until and ends > at:
                    out.append((rid, row["i"], row["words"]))
    return out


def page_care(folder: Path, notes: dict, text: str) -> list:
    """Places on a page that touch something meant to stay out of it."""
    rows = []
    kept_out = [set(_runs(words)) for _r, _i, words in out_lines(folder, notes)]
    for n, para in D.paragraphs(text):
        hit = touches(para, notes, ("avoid", "unwritten"))
        if hit:
            rows.append({"kind": "care", "para": n, "quote": para[:120],
                         "say": f"This may touch something you wanted left out: \"{hit}\".",
                         "why": "You decide. If it stays, read it to them first."})
        if any(run & set(_runs(para)) for run in kept_out):
            rows.append({"kind": "care", "para": n, "quote": para[:120],
                         "say": "These words come from a moment you marked \"Keep out\".",
                         "why": "They may have asked for it to stay between you."})
    return rows[:30]


def _runs(words: str, size: int = 5) -> list:
    got = D._bare(words).split()
    if 0 < len(got) < size:
        return [" ".join(got)] if len(got) >= 3 else []
    return [" ".join(got[i:i + size]) for i in range(len(got) - size + 1)]


# --------------------------------------------------------------------------
#   Notes and sittings
# --------------------------------------------------------------------------

def note(body: dict) -> dict:
    folder, notes = _open(body)
    if body.get("remove"):
        _drop(notes, "notes", body["remove"])
        D._save_notes(folder, notes)
        return {"said": "Removed."}
    words = D._words(body.get("words"), 4000)
    if not words:
        raise D.Refused("Type the note.")
    row = next((r for r in notes["notes"] if r.get("id") == body.get("id")), None)
    if body.get("id") and row is None:
        raise D.Refused("That note is not there any more.", 404)
    if row is None:
        if len(notes["notes"]) >= NOTES_KEPT:
            raise D.Refused(f"There are already {NOTES_KEPT} notes for this person.", 409)
        row = {"id": "n_" + secrets.token_hex(6), "on": _today(), "mine": False}
        notes["notes"].insert(0, row)
    row["words"] = words
    if "mine" in body:                                      # "Just for me": hidden when family is here
        row["mine"] = body["mine"] is True
    D._save_notes(folder, notes)
    return {"said": "Saved.", "note": row}


def sitting(body: dict) -> dict:
    """How a sitting went, and the one kind thing to do after it."""
    folder, notes = _open(body)
    if body.get("went") not in WENT:
        raise D.Refused("Pick how it went.")
    notes["sittings"] = [{"id": "s_" + secrets.token_hex(6), "on": _today(), "went": body["went"],
                          "words": D._words(body.get("words"), 1000)}] + notes["sittings"][:SITTINGS_MAX - 1]
    D._save_notes(folder, notes)
    said = {"hard": "Thank you for being there for that. Check on them tomorrow, and ask how they are, not about "
                    "the story. Be easy on yourself too.",
            "mixed": "Ask them soon if there is anything they'd like left out.",
            "tired": "Shorter next time. Twenty minutes is plenty.",
            "well": "Lovely. Write down one line you don't want to forget."}[body["went"]]
    return {"said": said}


# --------------------------------------------------------------------------
#   Files: photos, letters, papers
# --------------------------------------------------------------------------

def _files(folder: Path, where: str = FILES) -> list:
    base = folder / where
    if not base.is_dir():
        return []
    return sorted((p for p in base.iterdir() if p.suffix.lower() in FILE_EXTS and p.is_file()
                   and not p.name.startswith(".")), key=lambda p: p.name.casefold())


def _file(folder: Path, xid) -> Path:
    for path in _files(folder):
        if D._id("x", path.name) == xid:
            return D._inside(path)
    raise D.Refused("That file is not there any more.", 404)


def file_set(body: dict) -> dict:
    folder, notes = _open(body)
    path = _file(folder, body.get("file"))
    if body.get("aside") is True:
        there = folder / D.ASIDE
        D._may_write(there)
        D._may_write(path)
        there.mkdir(exist_ok=True)
        os.rename(path, D._free_path(there, path.stem, path.suffix))
        return {"said": "Moved to the \"put aside\" folder. Nothing was deleted."}
    notes["files"].setdefault(path.name, {})["about"] = D._words(body.get("about"), 500)
    D._save_notes(folder, notes)
    return {"said": "Saved."}


def file_view(folder: Path, xid, start) -> dict:
    """One piece of a picture, so a big photo never makes one giant answer."""
    path = _file(folder, xid)
    kind = PICTURES.get(path.suffix.lower())
    if not kind:
        raise D.Refused("Only photos are shown here. Open the others from the folder on your PC.", 409)
    size = path.stat().st_size
    if size > FILE_MAX:
        raise D.Refused("That photo is too big to show here.", 413)
    try:
        at = max(0, int(start or 0))
    except (TypeError, ValueError):
        at = 0
    with open(path, "rb") as handle:
        handle.seek(at)
        data = handle.read(FILE_PIECE)
    return {"ok": True, "type": kind, "size": size, "from": at, "next": at + len(data) if at + len(data) < size else 0,
            "data": base64.b64encode(data).decode("ascii")}


# --------------------------------------------------------------------------
#   Pages: from rough to agreed
# --------------------------------------------------------------------------

def page_state(body: dict) -> dict:
    folder, notes = _open(body)
    path = D._page(folder, body.get("page"))
    if body.get("state") not in PAGE_STATES:
        raise D.Refused("That is not one of the choices.")
    notes["pages"][path.name] = {"state": body["state"], "on": _today(), "sha": D._page_text(path)[1]}
    D._save_notes(folder, notes)
    return {"said": "Saved."}


def state_of(notes: dict, path: Path) -> dict:
    row = notes["pages"].get(path.name)
    row = row if isinstance(row, dict) and row.get("state") in PAGE_STATES else {"state": "rough"}
    changed = False
    if row["state"] in ("read", "agreed"):
        try:
            changed = D._page_text(path)[1] != row.get("sha")
        except D.Refused:
            changed = True
    return {"state": row["state"], "since": row.get("on") or "", "changed_since": changed}


def not_agreed(notes: dict, files: list) -> int:
    got = [state_of(notes, p) for p in files]
    return sum(1 for s in got if s["state"] != "agreed" or s["changed_since"])


def editor_of(notes: dict, path: Path) -> dict:
    got = state_of(notes, path)
    name, say, kinds = EDITOR["read" if got["changed_since"] else got["state"]]
    return {**got, "editor": {"stage": name, "say": say, "try": kinds}}


def page_order(body: dict) -> dict:
    """The order the pages are read in. Their files are not renamed."""
    folder, notes = _open(body)
    names = {D._id("g", p.name): p.name for p in D._page_files(folder)}
    ids = body.get("pages")
    if not isinstance(ids, list) or not all(isinstance(i, str) and i in names for i in ids):
        raise D.Refused("The pages changed meanwhile. Open the person again.", 409)
    notes["order"] = list(dict.fromkeys(names[i] for i in ids))
    D._save_notes(folder, notes)
    return {"said": "Saved."}


def progress(notes: dict, recs: list, page_rows: list) -> dict:
    """Counts of what is there. No streaks, no targets and no percent: a life has no bar."""
    return {"recorded_minutes": round(sum(r["seconds"] for r in recs) / 60), "recordings": len(recs),
            "transcripts": sum(1 for r in recs if r["transcript"] == "ready"),
            "words": sum(p["words"] for p in page_rows), "pages": len(page_rows),
            "agreed": sum(1 for p in page_rows if p["state"] == "agreed" and not p["changed_since"]),
            "sittings": len(notes["sittings"]),
            "board": {c: sum(1 for r in notes["board"] if r["col"] == c) for c in COLUMNS}}


# --------------------------------------------------------------------------
#   The story tree, and checking in
# --------------------------------------------------------------------------

#: What has to be there for each stage. A tree never loses a stage it has reached.
TREE = (("A seed", "Everything starts here."), ("A seedling", "The first idea is on the board."),
        ("Taking root", "The first recording is saved."), ("A sapling", "The first page is begun."),
        ("Branching out", "More than one page, or a thousand words."),
        ("In leaf", "They have heard a page of it."), ("In blossom", "Every page is agreed."),
        ("A grown tree", "The finished copy is made. This one is theirs."))
EVERY = {"off": ("Only when I ask", 0), "week": ("Every week", 7), "two": ("Every two weeks", 14),
         "month": ("Every month", 30)}


def _done_copy(folder: Path) -> bool:
    base = folder / FINISHED
    return base.is_dir() and any(p.suffix.lower() == ".docx" for p in base.iterdir())


#: Words at which a tree is drawn at full size: a short family book, about 48 printed pages.
FULL_TREE_WORDS = 12000


def fullness(words: int) -> float:
    """0 to 1: how big and full to draw the tree. The square root, so an early chapter shows a
    lot and a later one still shows."""
    return round(min(1.0, max(0, words) / FULL_TREE_WORDS) ** 0.5, 3)


def tree(folder: Path, notes: dict, recordings: int, page_rows=None) -> dict:
    """The tree to draw, counted from what is really there. No percent and no deadline."""
    if page_rows is None:
        page_rows = []
        for path in D._page_files(folder):
            try:
                words = D.sizes(D._page_text(D._inside(path))[0])["words"]
            except (D.Refused, OSError):
                words = 0
            page_rows.append({"words": words, **state_of(notes, path)})
    begun = [p for p in page_rows if p["words"] > 5]
    words = sum(p["words"] for p in begun)
    heard = [p for p in begun if p["state"] in ("read", "agreed")]
    agreed = [p for p in begun if p["state"] == "agreed" and not p["changed_since"]]
    stage = 0
    for n, there in enumerate((notes["board"], recordings, begun, len(begun) > 1 or words >= 1000, heard,
                               begun and len(agreed) == len(page_rows), _done_copy(folder)), 1):
        stage = n if there else stage
    grown = notes.get("grown") if isinstance(notes.get("grown"), int) else 0
    stage = max(stage, min(grown, len(TREE) - 1))
    kept = notes.get("grown_words") if isinstance(notes.get("grown_words"), int) else 0
    longest = max(words, kept)                              # like the stage, it never shrinks once noted
    seed = int(hashlib.sha256(folder.name.encode("utf-8")).hexdigest()[:8], 16)
    picked = notes.get("tree_kind") or "atlas"
    return {"stage": stage, "stages": len(TREE), "name": TREE[stage][0], "say": TREE[stage][1],
            "next": TREE[stage + 1][1] if stage + 1 < len(TREE) else "",
            # What the drawing is made of, so every family tree looks like its own story.
            "roots": len(notes["facts"]) + sum(1 for r in notes["noticed"] if not r.get("gone") and not r.get("wait")),
            "branches": recordings, "leaves": min(400, words // 25), "blossoms": len(heard), "fruit": len(agreed),
            "words": longest, "fullness": fullness(longest), "kind": drawn_kind(picked, seed), "picked": picked,
            "seed": seed}


def checkin_row(folder: Path, notes: dict) -> dict:
    """Whether it is time to ask. Atlas asks only when the owner chose how often."""
    kept = notes.get("checkin") if isinstance(notes.get("checkin"), dict) else {}
    every = kept.get("every") if kept.get("every") in EVERY else "off"
    try:
        days = (_dt.date.today() - _dt.date.fromisoformat(str(kept.get("last")))).days
    except ValueError:
        days = None
    return {"every": every, "last": str(kept.get("last") or ""), "days": days,
            "due": bool(EVERY[every][1]) and (days is None or days >= EVERY[every][1]) and not _done_copy(folder)}


def checkin(body: dict) -> dict:
    """Look at one person's story together: where it is, one question, one small step.
    `every` sets how often Atlas may ask; `done` notes that you talked about it."""
    folder, notes = _open(body)
    kept = notes.get("checkin") if isinstance(notes.get("checkin"), dict) else {}
    if "every" in body:
        if body["every"] not in EVERY:
            raise D.Refused("That is not one of the choices.")
        kept.update(every=body["every"])
        kept.setdefault("last", _today())                   # the first one comes after that long, not at once
    if body.get("done") is True:
        kept["last"] = _today()
    recs = D._recording_files(folder)
    files = D._page_files(folder)
    got = tree(folder, notes, len(recs))
    if "every" in body or body.get("done") is True:
        notes["checkin"], notes["grown"], notes["grown_words"] = kept, got["stage"], got["words"]
        D._save_notes(folder, notes)
    texts = D._transcripts(folder)
    rows = [D._recording_row(p, notes, texts, measure=False) for p in recs]
    who = notes["profile"].get("called") or folder.name
    changed = [p.stem for p in files if state_of(notes, p)["changed_since"]]
    waiting = sum(1 for r in notes["noticed"] if r.get("wait") and not r.get("gone"))
    lines = [f"{who}'s story is {got['name'][:1].lower() + got['name'][1:]}. {got['say']}"]
    if changed:
        lines.append(f"{who} has not heard the new version of: {', '.join(changed[:4])}.")
    if waiting:
        lines.append(f"{waiting} thing{'' if waiting == 1 else 's'} Atlas picked up wait{'s' if waiting == 1 else ''} "
                     "for your yes.")
    ask = {0: "What story of theirs would you be sad to lose?", 1: "Which card would they light up talking about?",
           2: "Which moment from the recording has stayed with you?", 3: "What is this page really about, for you?",
           4: "Which part do you keep putting off, and why?", 5: "What did their face do when you read it to them?",
           6: "How would they like it to be shared?", 7: "Who should hold the first copy?"}[got["stage"]]
    return {"said": " ".join(lines), "lines": lines, "question": ask,
            "step": D._next_step(folder.name, notes, rows, files), "tree": got, "checkin": checkin_row(folder, notes)}


def missing(folder: Path, notes: dict) -> list:
    """What this person's story still does not say, one fixed question each, most
    pressing first. Code only: nothing is guessed and nothing is filled in."""
    profile = notes["profile"]
    who = profile.get("called") or folder.name
    out = []
    if notes["consent"] == "unasked":
        out.append(("consent", f"Is {who} happy to be recorded?", ("Yes", "No", "Not asked yet")))
    if not profile.get("relation"):
        out.append(("relation", f"Who is {who} to you?", ()))
    if (profile.get("goal") or "unsure") == "unsure":
        names = tuple(v[0] for k, v in GOALS.items() if k != "unsure")
        out.append(("goal", f"What would you like to have at the end of {who}'s story?", names))
    if not profile.get("born"):
        out.append(("born", f"Do you know roughly when {who} was born?", ()))
    return [{"id": k, "question": q, "choices": list(c)} for k, q, c in out]


def missing_words(folder: Path, notes: dict) -> str:
    """The first thing still missing, asked in words. One question at a time."""
    who = notes["profile"].get("called") or folder.name
    left = missing(folder, notes)
    if not left:
        return f"I have the basics for {who}'s story. Nothing is waiting for an answer."
    first = left[0]
    choices = f" ({', '.join(first['choices'])})" if first["choices"] else ""
    more = len(left) - 1
    after = f" {more} more question{'' if more == 1 else 's'} after that." if more else ""
    return (f"{first['question']}{choices} I won't guess: fill it in on {who}'s page on the "
            f"Story desk.{after}")


# --------------------------------------------------------------------------
#   Starting from recordings: what Atlas asks instead of guessing
# --------------------------------------------------------------------------

UNSURE_MAX, SKIP_MAX = 12, 400
_UNNAMED = re.compile(r"^Speaker(?: \d+)?$")


def _sample(rows: list, speaker: str, rid: str, private: set, notes: dict) -> dict:
    """A line this voice said, to recognise it by. Never a "keep out" or "go gently" line."""
    for row in rows:
        if (row["speaker"] == speaker and (rid, row["i"]) not in private and len(row["words"].split()) >= 4
                and not row["words"].startswith("(") and not touches(row["words"], notes)):
            return row
    return {}


def unsure(folder: Path, notes: dict) -> list:
    """The open questions for one person, from their recordings and their page. Code only:
    a question is asked wherever the answer would otherwise have to be guessed. Nothing is
    filled in, and a question the owner sets aside stays set aside."""
    who = notes["profile"].get("called") or folder.name
    out = []
    recs = D._recording_files(folder)
    texts = D._transcripts(folder)
    waiting = [p for p in recs if p.name not in texts
               and D._job_of(p).get("state") not in ("waiting", "working")]
    if waiting:
        n = len(waiting)
        out.append({"id": "transcribe", "kind": "transcribe", "choices": [],
                    "question": f"{n} recording{'' if n == 1 else 's'} of {who} "
                                f"{'has' if n == 1 else 'have'} not been typed up into words. Type "
                                f"{'it' if n == 1 else 'them'} up? Atlas needs the words before it can ask more."})
    try:                                                    # no sample at all if private lines cannot be told apart
        private, safe = {(r, i) for r, i, _w in out_lines(folder, notes)}, True
    except D.Refused:
        private, safe = set(), False
    for path in reversed(recs):                             # the oldest recording first
        if path.name not in texts:
            continue
        try:
            rows = D.lines_of(D._tr()._read_transcript(str(D._inside(texts[path.name][0])))[0])
        except (D.Refused, ValueError, OSError):
            continue
        rid = D._id("r", path.name)
        title = (notes["recordings"].get(path.name) or {}).get("title") or path.stem
        for speaker in dict.fromkeys(r["speaker"] for r in rows):
            if not _UNNAMED.match(speaker):
                continue
            row = _sample(rows, speaker, rid, private, notes) if safe else {}
            question = (f'In "{title}", who is {speaker}?' if speaker != "Speaker" else
                        f'Atlas could not tell the voices apart in "{title}". If only one person speaks, '
                        "who is it? Every line gets that name.")
            out.append({"id": f"speaker:{rid}:{speaker}", "kind": "speaker", "question": question,
                        "choices": [who], "rec": rid, "speaker": speaker,
                        "sample": D._words(row.get("words"), 160) if row else "",
                        "at": row.get("at", 0) if row else 0})
    basics = [{**row, "kind": row["id"]} for row in missing(folder, notes)]
    # Whether they are happy to be recorded comes before anything about the recordings.
    out = [q for q in basics if q["id"] == "consent"] + out + [q for q in basics if q["id"] != "consent"]
    return [q for q in out if q["id"] not in notes["skipped"]][:UNSURE_MAX]


def skip_question(body: dict) -> dict:
    """"Not sure" or "not now": the question is not asked again."""
    with D._LOCK:
        folder, notes = _open(body)
        qid = body.get("id")
        if not isinstance(qid, str) or qid not in [q["id"] for q in unsure(folder, notes)]:
            raise D.Refused("That question is not there any more.", 404)
        notes["skipped"] = (notes["skipped"] + [qid])[-SKIP_MAX:]
        D._save_notes(folder, notes)
    return {"said": "Left alone. Atlas won't ask that again."}


def due() -> list:
    """People whose check-in is due, for the one place that decides when Atlas speaks up."""
    if not D.root(must=False):
        return []
    out = []
    for folder in D._person_dirs():
        try:
            notes = D._notes(folder)
        except D.Refused:
            continue
        if checkin_row(folder, notes)["due"]:
            out.append({"id": D._id("p", folder.name), "name": notes["profile"].get("called") or folder.name})
    return out


# --------------------------------------------------------------------------
#   Asking by chat or voice: "how is Nana's story coming along?"
# --------------------------------------------------------------------------
# Whole sentences only, read by code (jarvis_quick's fast path), so no model sees
# the desk. Names are matched against the desk's own people and nobody else.

# Spoken and typed words often lose the apostrophe ("hows nana roses story"),
# so a plain "s" counts as one. A name that matches nobody still goes to the model.
_WHOSE = r"(?:(?P<mine>my)|(?P<x>[^,.?!]{1,60}?)(?:'s|s'|(?<=[a-z])s))"
_STORY = _WHOSE + r" (?:life story|story|stories)"
_OFTEN = r"(?P<often>every week|weekly|every (?:two|2) weeks|every other week|fortnightly|every month|monthly)"
_ASKS = r"(?:check ?in(?: with me)?|ask me)"
# "Show me Nana's story as a book" opens the book view; "save it as a PDF" writes the file.
_ASKING = r"(?:(?:can|could|would|will) you )?(?:please )?"
_AS_BOOK = r"(?:in|as) (?:a )?(?:real |printed )?book(?: form)?"
_SAID = tuple((what, re.compile(rx, re.I)) for what, rx in (
    ("look", r"(?:how(?:'?s| is| are)|how far along is|how far(?: along)? have (?:we|i) got with) " + _STORY
             + r"(?: (?:coming(?: along)?|going|getting on|looking|doing))?(?: so far)?"),
    ("look", r"(?:where are we(?: up to)?|how are we doing) (?:with|on) " + _STORY),
    ("look", r"(?:(?:can|could) (?:we|you|i) |let'?s |i want to |i'd like to )?(?:check(?: ?in)? (?:on|about)|"
             r"(?:do|give me) a check[- ]?in (?:on|about)) " + _STORY + r"(?: progress)?"),
    ("every", r"check ?in (?:on|about) " + _STORY + " " + _OFTEN),
    ("off", r"stop (?:nagging|reminding|bugging)(?: me)? (?:about|on) " + _STORY + r"(?: anymore| any more)?"),
    ("missing", r"what(?:'?s| is) (?:still )?missing (?:from|in|for|on) " + _STORY),
    ("missing", r"what (?:else )?do you (?:still )?need(?: to know)? (?:about|for) " + _STORY),
    ("every", _ASKS + " " + _OFTEN + r" (?:about|on) " + _STORY),
    ("every", _ASKS + r" (?:about|on) " + _STORY + " " + _OFTEN),
    ("off", r"(?:stop (?:checking ?in(?: with me)?|asking(?: me)?)|(?:don'?t|do not) " + _ASKS + r") (?:about|on) "
            + _STORY + r"(?: anymore| any more)?"),
    ("book", _ASKING + r"(?:show me|show|preview|let me see|let me look at) " + _STORY + " " + _AS_BOOK),
    ("book", r"(?:can i see|i want to see|i'd like to see|i would like to see) " + _STORY + " " + _AS_BOOK),
    ("book", r"what (?:would|will|does) " + _STORY + r" look (?:like )?(?:in|as) (?:a )?(?:real |printed )?book"
             r"(?: look like)?"),
    ("book", _ASKING + r"(?:make|turn) " + _STORY + r" (?:in)?to (?:a )?(?:real |printed )?book"),
    ("book", _ASKING + r"(?:show me|preview) (?:the |a )?book (?:of|for) " + _STORY),
    ("pdf", _ASKING + r"(?:save|export|make|turn) " + _STORY + r" (?:(?:as|to|into) )?(?:a )?pdf"),
    ("pdf", _ASKING + r"(?:save|export|make) (?:me )?a pdf (?:of|from) " + _STORY),
))
#: One word for each relative, so "grandma" finds a card that says "grandmother".
_SPELT = {"mom": "mum", "mommy": "mum", "mummy": "mum", "mama": "mum", "mother": "mum", "daddy": "dad", "father": "dad",
          "grandmother": "grandma", "granny": "grandma", "gran": "grandma", "grandfather": "grandpa",
          "grandad": "grandpa", "granddad": "grandpa", "auntie": "aunt"}


def _key(words: str) -> str:
    # Typed without the accent ("Jose") still means "José".
    plain = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFKD", str(words or "")))
    said = re.sub(r"^(?:my|our) ", "", " ".join(plain.casefold().split()))
    return " ".join(_SPELT.get(w, w) for w in said.split())


def _named(who: str) -> list:
    """The desk's people `who` can mean: (id, name, relation). A full name beats a part of one."""
    want, full, part = _key(who), [], []
    for folder in D._person_dirs():
        try:
            about = D._notes(folder)["profile"]
        except D.Refused:
            about = {}
        name = str(about.get("called") or folder.name)
        row = (D._id("p", folder.name), name, str(about.get("relation") or ""))
        # "Test Rose (made up)" is also "Test Rose": a note in brackets is not
        # part of the name someone says.
        names = {_key(n) for spelt in (folder.name, name)
                 for n in (spelt, re.sub(r"\s*\([^()]*\)\s*$", "", spelt))}
        if want in names:
            full.append(row)
        elif want == _key(row[2]) or any((n + " ").startswith(want + " ") for n in names if want):
            part.append(row)
    return full or part


_KIN = (r"(?:family|family's|mum|mom|mum's|mom's|dad|dad's|grandma|grandma's|grandpa|grandpa's|nana|nana's|granny|"
        r"gran|grandad|parents|parents'|grandparents|grandparents'|relatives|relatives')")
#: Asking for help with family stories without naming the desk or anyone on it.
_HELP = re.compile(
    r"(?:(?:can|could|will|would) you )?(?:please )?(?:help me(?: to)?|i(?:'d| would)? (?:want|like|love) to|how (?:do|can) i) "
    r"(?:write|record|capture|collect|save|preserve|gather|put together) (?:down )?(?:some of )?"
    r"(?:(?:(?:(?:my|our) )?" + _KIN + r"(?: life)? (?:stor(?:y|ies)|memoirs?|memories))"
    r"|(?:(?:a|my) (?:family )?memoirs?)|(?:my life story)"
    r"|(?:(?:the )?(?:stories|memories|life story) of (?:my|our) " + _KIN + r"))(?: down)?", re.I)
#: "How do I record my grandpa?" is the desk's job too, with no word "story" in it.
_RECORD = re.compile(
    r"(?:(?:can|could|will|would) you )?(?:please )?(?:help me(?: to)?|i(?:'d| would)? (?:want|like|love) to|how (?:do|can|should) i) "
    r"(?:record|interview) (?:my|our) " + _KIN + r"(?: talking)?", re.I)
_WHERE = re.compile(
    r"where (?:are|is|do you (?:keep|save|put)) (?:my|our|the) (?:family )?(?:story|stories|story desk)(?: files?)?"
    r"(?: (?:saved|kept|stored))?", re.I)
ABOUT_DESK = ("The Story desk is made for that: you record them or type, Atlas asks questions and points things out, "
              "and it never writes the story for you. Say \"open the story desk\". On the phone it is under Brain, "
              "Story desk.")

#: "Write my story for me": the owner wants to do the writing. A made-up story (a
#: dragon) has no "my", "our" or relative in it, so it is left to the model.
_WHOSE_LIFE = r"(?:(?:my|our) (?:own )?(?:life story|story|memoirs?)|(?:(?:my|our) )?" + _KIN + \
    r"(?: life)? (?:stor(?:y|ies)|memoirs?))"
_FOR_ME = re.compile(
    r"(?:(?:can|could|will|would) you )?(?:please )?(?:just )?(?:write " + _WHOSE_LIFE + r" for (?:me|us)"
    r"|write (?:me|us) " + _WHOSE_LIFE + r")", re.I)
_FOR_NAMED = re.compile(
    r"(?:(?:can|could|will|would) you )?(?:please )?(?:just )?write (?:me )?"
    r"(?P<x>[\w-]+(?: [\w-]+)?)'s (?:life )?story(?: for (?:me|us))?", re.I)
_PROJECT = re.compile(
    r"(?:(?:can|could) (?:we|you) |let'?s |i want to |i'd like to )?(?:start|begin|create|make|set up) "
    r"(?:a )?(?:new )?(?:family )?(?:(?:story|stories|memoir) project"
    r"|(?:story|memoir) (?:about|for|of) (?:(?:my|our) )?" + _KIN + r"(?: [a-z]+)?)", re.I)
NOT_FOR_YOU = ("I'd rather not write it for you: it's yours. On the Story desk I ask questions, point out gaps "
               "and help with the order, and you write it. Say \"open the story desk\". On the phone it is under "
               "Brain, Story desk.")


def hear(text) -> "dict | None":
    """What a sentence asks of the Story desk, or None when it is not about one of its people."""
    said = " ".join(str(text or "").replace("\u2019", "'").split()).strip(" .!?")
    said = re.sub(r"^(?:(?:hey|ok|okay) )?atlas[, ]+", "", said, flags=re.I)
    said = re.sub(r"[, ]+(?:please|thanks|thank you|atlas)$", "", said, flags=re.I)
    if _WHERE.fullmatch(said):
        try:
            desk = D.root(must=False)
        except (D.Refused, OSError):
            desk = None
        return {"desk_files": str(desk)} if desk else None
    if _HELP.fullmatch(said) or _RECORD.fullmatch(said):
        return {"desk_help": True}
    if _FOR_ME.fullmatch(said):
        return {"desk_help": "write"}
    # "write Rosa's story for me": only when Rosa is on the Story desk.
    named = _FOR_NAMED.fullmatch(said)
    if named:
        try:
            if D.root(must=False) and _named(named.group("x")):
                return {"desk_help": "write"}
        except (D.Refused, OSError):
            pass
    if _PROJECT.fullmatch(said):
        return {"desk_help": True}
    if "stor" not in said.lower():
        return None
    for what, rx in _SAID:
        m = rx.fullmatch(said)
        if not m:
            continue
        who = "me" if m.group("mine") else m.group("x")
        try:
            if not D.root(must=False):
                return None
            found = _named(who)
            if not found and m.group("mine"):
                found = _named("myself")
        except (D.Refused, OSError):
            return None
        # "How is Harry Potter's story going" is for the model. A request to set or
        # stop a check-in is clearly about the desk, so a miss is said.
        if not found and (what in ("look", "missing", "book", "pdf") or m.group("mine")):
            return None
        often = str(m.groupdict().get("often") or "").lower()
        every = "off" if what == "off" else "month" if "month" in often else \
            "two" if re.search(r"two|2|other|fortnight", often) else "week" if often else ""
        got = {"who": who, "found": found, "every": every}
        if what == "missing":
            got["missing"] = True
        if what in ("book", "pdf"):
            got["book"] = what
        return got
    return None


# ---- adding to someone's story, and opening it (2026-12-30) -----------------------
# "Add an idea to Nana's story: ...", "save an idea for Dad's story about the
# flood". These words belong to a family: they go to the desk, on this PC, and
# never anywhere else (the roadmap is public, so see story_words()).

_PUT = (_ASKING + r"(?:add|save|put|jot down|jot|make a note of|keep)(?: (?:an?|this|that|another|a new))?"
        r"(?: (?P<kind>idea|note))?(?: card)? (?:to|on|for|in|into|onto|about) ")
_PAGE = r"(?:life story|story board|storyboard|story desk|stories|story|memoirs?|board)"
_ADD_RX = re.compile(_PUT + _WHOSE + r" " + _PAGE + r"(?P<rest>(?:\b|(?=\W)).*)", re.I | re.S)
_ADD_NAME_RX = re.compile(_PUT + r"(?P<x>[^:,.?!]{1,60}?)\s*(?P<rest>:.*)", re.I | re.S)
_OPEN_RX = re.compile(_ASKING + r"(?:open|show me|show|go to|take me to|bring up) " + _WHOSE
                      + r" (?:life story|story board|storyboard|stories|story|board)", re.I)
_IDEA_RX = re.compile(_ASKING + r"(?:add|save|put)(?: this(?: as)?)?(?: (?:an?|new|a new|another))? idea\b", re.I)
#: A sentence about a family story, whatever else it says: used to keep it off the public roadmap.
_STORY_WORDS = re.compile(
    r"\b(?:stories|story|story ?desk|storyboard|memoirs?)\b"
    r"|\b(?:to|on|for|in|into|onto|about) (?:(?:my|our|the) )?(?:[\w'-]+ ){0,3}?[\w-]+'s board\b"
    r"|\b(?:to|on|for|in|into|onto) (?:(?:my|our) )?" + _KIN + r"(?:'s)? board\b"
    r"|\b(?:to|on) my (?:story ?)?board\b"
    r"|\b(?:idea|note) (?:for|about) (?:(?:my|our) )?(?!family\b(?!'s))" + _KIN + r"\b", re.I)


def _plain_said(text) -> str:
    said = str(text or "").replace("\u2019", "'").strip()
    return re.sub(r"^\W*(?:(?:hey|ok|okay) )?atlas[,:]? +", "", said, flags=re.I)


#: The owner naming the roadmap as the place. Only the command part counts, never
#: the words being saved: "road map" inside a story must not publish it.
_ROADMAP_NAMED = re.compile(r"\b(?:to|on|onto|for) (?:(?:the|my|our|atlas(?:'s)?) )?road ?map\b"
                            r"|\broad ?map (?:idea|item|entry)\b", re.I)
#: A relative, or a kind of keepsake writing, anywhere in the sentence.
_PRIVATE = re.compile(
    r"\b(?:mum|mom|mummy|mommy|mother|dad|daddy|father|grandma|grandpa|granny|gran|grandad|granddad|"
    r"grandmother|grandfather|nana|nan|auntie|aunt|uncle|sister|brother|cousin|niece|nephew|wife|husband|"
    r"son|daughter|grandparents|parents|relatives)(?:'s|s'|s)?\b"
    r"|\b(?:stor(?:y|ies)|story ?desk|storyboard|memoirs?|chapters?|scrap ?books?|books?)\b", re.I)


def roadmap_named(text) -> bool:
    command = re.split(r":|[.!?;]|\s-\s|\bthat\b|\babout\b", _plain_said(text), maxsplit=1, flags=re.I)[0]
    return bool(_ROADMAP_NAMED.search(command))


def private_words(text) -> bool:
    """True when a sentence names family, a keepsake, or anyone on the desk."""
    said = " ".join(_plain_said(text).split())
    if _PRIVATE.search(said) or story_words(said):
        return True
    try:
        if not D.root(must=False):
            return False
        for folder in D._person_dirs():
            try:
                called = str(D._notes(folder)["profile"].get("called") or "")
            except D.Refused:
                called = ""
            for name in (folder.name, called):
                name = re.sub(r"\s*\([^()]*\)\s*$", "", name).strip()
                if len(name) > 2 and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", said, re.I):
                    return True
    except (D.Refused, OSError):
        return True                                     # never publish on a doubt
    return False


def story_words(text) -> bool:
    """True when these words are about someone's story, so they must stay off anything public."""
    said = " ".join(_plain_said(text).split())
    if _STORY_WORDS.search(said):
        return True
    try:
        if not D.root(must=False):
            return False
        for folder in D._person_dirs():
            try:
                called = str(D._notes(folder)["profile"].get("called") or "")
            except D.Refused:
                called = ""
            for name in (folder.name, called):
                name = re.sub(r"\s*\([^()]*\)\s*$", "", name).strip()
                if len(name) > 2 and re.search(r"(?<!\w)(?:to|on|for|about) " + re.escape(name) + r"(?!\w)",
                                               said, re.I):
                    return True
    except (D.Refused, OSError):
        return False
    return False


def hear_change(text) -> "dict | None":
    """{"add": "idea"/"note", ...} or {"desk_open": ...} for a sentence about one person's story."""
    said = _plain_said(text)
    if not said or len(said) > 6000 or roadmap_named(said):
        return None
    m = _OPEN_RX.fullmatch(" ".join(said.split()).rstrip(" .!?"))
    if m:
        try:
            if not D.root(must=False):
                return None
            found = _named("me" if m.group("mine") else m.group("x"))
            if not found and m.group("mine"):
                found = _named("myself")
        except (D.Refused, OSError):
            return None
        return {"desk_open": found[0][1] if len(found) == 1 else ""} if found else None
    # An idea about family or a story that has no place on the desk: ask where, never publish it.
    unplaced = {"ask_where": True} if _IDEA_RX.match(said) and private_words(said) else None
    m, mine = _ADD_RX.fullmatch(said), False
    if m:
        mine = bool(m.group("mine"))
        who = "me" if mine else m.group("x")
    else:
        m = _ADD_NAME_RX.fullmatch(said)                    # "add an idea for Nana: ..."
        if not m:
            return unplaced
        who = m.group("x")
        # "add a note for Dad: buy batteries" is an ordinary note.
        if (m.group("kind") or "").lower() == "note" and not re.search(r"stor|memoir", who, re.I):
            return None
    try:
        found = _named(who) if D.root(must=False) else []
        if not found and mine:
            found, who = _named("myself"), "myself"
    except (D.Refused, OSError):
        found = []
    # Without the word "story", only someone really on the desk makes it ours.
    if not found and (mine or (not re.search(r"stor|memoir", said, re.I) and not story_words(said))):
        return unplaced
    words = re.sub(r"^\s*(?:[:,-]+|that says\b|saying\b|that\b|about\b)\s*", "", m.group("rest").strip(), flags=re.I)
    words = " ".join(re.sub(r"^\s*[:,-]+\s*", "", words).split()).rstrip()
    return {"add": (m.group("kind") or "idea").lower(), "who": " ".join(who.split()), "words": words}


_WAITING = threading.Lock()


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _spawn(fn) -> None:
    threading.Thread(target=fn, name="jarvis-story-card", daemon=True).start()


def chat_request(heard: dict, *, wait_s: float = 1.5, gate=None, spawn=None) -> str:
    """Put up the one story_add card; save only on a yes. Returns what to say."""
    what = heard["add"]
    if not heard.get("words"):
        return f"What should the {what} say? Say it all in one go, like: add a {what} to their story: the words."
    state, card_words = chat_plan({"add": what, "name": heard.get("who"), "words": heard["words"]})
    if state.get("problem"):
        said = str(state["problem"])
        return said[:1].upper() + said[1:]
    if not _WAITING.acquire(blocking=False):
        return "A story card is already waiting for your yes. Answer that one first."
    done, result = threading.Event(), {}

    def run():
        try:
            verdict = (gate or _gate)("story_add", {"text": card_words}, card_words)
            if getattr(verdict, "allowed", False) is not True:
                result["say"] = "You didn't say yes, so nothing was added."
                return
            got = chat_run(state)
            result["say"] = got["said"] if got.get("ok") else str(got.get("error"))
        except Exception as exc:                            # noqa: BLE001
            result["say"] = f"That did not work ({type(exc).__name__}), so nothing was added."
        finally:
            _WAITING.release()
            done.set()

    (spawn or _spawn)(run)
    if done.wait(wait_s):
        return result.get("say", "")
    return (f"I've put up a card. The {what} is not saved yet: it is waiting for your yes on the card. "
            "It stays on this PC.")


def opens_book(heard: dict) -> str:
    """The person whose book view the app that asked should open, or "" when it should not."""
    found = heard.get("found") or []
    if not heard.get("book") or len(found) != 1:
        return ""
    try:
        folder = D._person(found[0][0])
        return found[0][0] if D._page_files(folder) else ""
    except (D.Refused, OSError):
        return ""


def answer(heard: dict) -> str:
    """The words to say, all of them written by code: no recording, quote, care note or page text."""
    if heard.get("desk_files"):
        return (f"On this PC, in {heard['desk_files']}. Each person has a folder there with their recordings, "
                "their writing and a notes file. They are ordinary files you own.")
    if heard.get("desk_help"):
        return NOT_FOR_YOU if heard["desk_help"] == "write" else ABOUT_DESK
    found = heard.get("found") or []
    if not found:
        return f"I don't have anyone called {heard.get('who')} on the Story desk."
    if len(found) > 1:
        names = [f"{name} ({rel})" if rel else name for _pid, name, rel in found[:4]]
        return f"That could be {', '.join(names[:-1])} or {names[-1]}. Say it again with their full name."
    pid, name, _rel = found[0]
    try:
        if heard.get("book") == "pdf":
            return D._book().book_pdf({"person": pid})["said"]
        if heard.get("book"):
            got = D._book().book_view(pid)
            return " ".join([f"Opening {name}'s story as a book: {got['said']}", *got["warnings"]])
        if heard.get("missing"):
            return missing_words(*_open({"person": pid}))
        every = heard.get("every")
        got = checkin({"person": pid, "every": every} if every else {"person": pid, "done": True})
    except (D.Refused, OSError) as exc:
        return getattr(exc, "said", "I could not open their notes just now.")
    if not every:
        return f"{got['said']} Next small step: {got['step']} A question for you: {got['question']}"
    if every == "off":
        return f"Okay. I won't bring up {name}'s story by myself. You can still ask me any time."
    out = (f"Okay. I'll check in about {name}'s story {EVERY[every][0].lower()}, at a quiet moment after "
           "we've been talking.")
    try:
        import jarvis_backoff
        if jarvis_backoff.daily_cap() == 0:
            out += " Suggestions are switched off, so I won't ask by myself until you turn them on."
    except Exception:                                       # noqa: BLE001
        pass
    return out


# --------------------------------------------------------------------------
#   The chat tools (jarvis_agent: story_look and story_add, 2026-12-26)
# --------------------------------------------------------------------------
# story_look hands the AI model on this PC a short sheet: counts, what is
# missing, the next step, the board and a few of their own recorded words.
# Never a page's text, a note, a "go gently" line or anything that touches one.
# story_add saves words the owner said, and only after its card said yes. It
# cannot set consent, start a recording or write a page.

LOOK_HOW = ("Recordings are typed up into transcripts, things are picked up from them, ideas go on the "
            "board, the owner writes the pages themselves, a writing check, then finishing and printing. "
            "You never write the story and never fill in a fact nobody gave you.")
ADD_WHAT = ("person", "idea", "note")
ADD_LIMITS = {"person": 60, "idea": 600, "note": 4000}


def _listed(folders: list) -> list:
    """Each person's name once. Two who would read the same are told apart by their folder."""
    out = []
    for folder in folders:
        try:
            called = str(D._notes(folder)["profile"].get("called") or folder.name)
        except D.Refused:
            called = folder.name
        out.append(folder.name if called in out else called)
    return out


def _find_one(who: str) -> tuple:
    """(folder, notes, name) for exactly one person, or D.Refused saying why not."""
    if not D.root(must=False):
        raise D.Refused("The Story desk has not been set up on this PC yet.", 409)
    found = _named(who) if str(who or "").strip() else []
    if not found and str(who or "").strip().casefold() in ("me", "my", "myself"):
        found = _named("myself")
    if not found:
        there = ", ".join(_listed(D._person_dirs()[:12]))
        raise D.Refused((f"There is nobody called {who} on the Story desk."
                         + (f" It has: {there}." if there else "")) if who else
                        "Say whose story you mean.", 404)
    if len(found) > 1:
        raise D.Refused("That could be " + " or ".join(f"{n} ({r})" if r else n for _p, n, r in found[:4])
                        + ". Ask which one they mean.", 409)
    folder, notes = _open({"person": found[0][0]})
    return folder, notes, found[0][1]


def chat_sheet(who: str = "") -> dict:
    """What story_look answers: the desk's people, or one person's story."""
    try:
        if not str(who or "").strip():
            people = []
            if D.root(must=False):
                for folder in D._person_dirs()[:40]:
                    about = D._notes(folder)["profile"]
                    people.append({"name": about.get("called") or folder.name,
                                   "who": about.get("relation") or ""})
            return {"ok": True, "people": people, "how_it_works": LOOK_HOW}
        folder, notes, name = _find_one(who)
        recs = D._recording_files(folder)
        files = D._page_files(folder)
        texts = D._transcripts(folder)
        rows = [D._recording_row(p, notes, texts, measure=False) for p in recs]
        grown = tree(folder, notes, len(recs))
        rec_names = {D._id("r", p.name): p.stem for p in recs}
        hush(folder, notes)                                  # in memory only: nothing is saved here
        board = [{"card": str(r.get("text"))[:200], "column": COLUMNS.get(r.get("col"), "")}
                 for r in notes["board"] if r.get("text") and not touches(str(r.get("text")), notes, ("avoid", "unwritten"))]
        said = [{"words": str(r.get("quote"))[:200], "recording": rec_names.get(r.get("rec"), ""),
                 "at_seconds": int(r.get("at") or 0)}
                for r in notes["noticed"] if r.get("quote") and not r.get("gone") and not r.get("wait")
                and not touches(str(r.get("quote")), notes, ("avoid", "unwritten"))]
        return {"ok": True, "name": name, "who": notes["profile"].get("relation") or "",
                "agreed_to_be_recorded": CONSENT_WORDS.get(notes["consent"], "not asked yet"),
                "stage": grown["name"], "recordings": len(recs), "typed_up": len(texts), "pages": len(files),
                "still_missing": [m["question"] for m in missing(folder, notes)],
                "next_step": D._next_step(folder.name, notes, rows, files),
                "board": board[:20], "their_own_words": said[:8], "how_it_works": LOOK_HOW}
    except D.Refused as exc:
        return {"ok": False, "error": exc.said}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"I could not open their notes just now ({type(exc).__name__})."}


CONSENT_WORDS = {"unasked": "not asked yet", "yes": "yes", "no": "they said no"}


def chat_plan(args: dict) -> tuple:
    """(what story_add would save, the card's words). Writes nothing. A state with
    a "problem" raises no card."""
    title = "Add to the Story desk"
    what = str(args.get("add") or "")
    if what not in ADD_WHAT:
        return {"problem": "I can only add a person, an idea or a note here, and nothing else."}, title
    words = D._words(args.get("words"), ADD_LIMITS[what] + 1)
    if what == "person":
        words = D._clean_name(args.get("words") or args.get("name"))
    if not words:
        return {"problem": "there are no words to add."}, title
    if len(words) > ADD_LIMITS[what]:
        return {"problem": f"that is over {ADD_LIMITS[what]} characters, so it would be cut off."}, title
    try:
        if not D.root(must=False):
            return {"problem": "the Story desk has not been set up on this PC yet. The owner opens it once."}, title
        if what == "person":
            relation = D._words(args.get("relation"), ABOUT["relation"])
            kind = str(args.get("tree") or "atlas")
            if kind not in TREE_KINDS:
                return {"problem": "the story tree can be a fruit tree (orange, avocado, coffee, cherry blossom), "
                                   "a leafy tree (oak, willow, maple), or left to Atlas."}, title
            if os.path.lexists(D.root() / words):
                return {"problem": f"there is already a folder called {words}."}, title
            card_words = (f"Add a person to the Story desk, on this PC:\n\nName: {words}\n"
                          + (f"Who they are to you: {relation}\n" if relation else "")
                          + (f"Their story tree: {TREE_KINDS[kind]}\n" if kind != "atlas" else "")
                          + "\nIt does not mark that they agreed to be recorded, and nothing is recorded.")
            return {"add": what, "words": words, "relation": relation, "tree": kind}, card_words
        folder, _notes_, name = _find_one(args.get("name"))
    except D.Refused as exc:
        return {"problem": exc.said}, title
    except (OSError, ValueError) as exc:
        return {"problem": f"the Story desk could not be opened ({type(exc).__name__})."}, title
    theirs = args.get("theirs") is True
    head = (f"Add an idea card to {name}'s board ({'their idea' if theirs else 'your idea'}):" if what == "idea"
            else f"Add a note about {name}:")
    state = {"add": what, "words": words, "person": D._id("p", folder.name), "name": name, "theirs": theirs}
    return state, f"{head}\n\n{words}\n\nSaved on this PC only. No page of the story is changed."


def chat_run(state: dict) -> dict:
    """The card said yes: save exactly what it showed."""
    try:
        if state["add"] == "person":
            got = D.person_add({"name": state["words"], "tree_kind": state.get("tree") or "atlas"})
            if state.get("relation"):
                profile_set({"person": got["person"], "relation": state["relation"]})
            return {"ok": True, "said": got["said"]}
        if state["add"] == "idea":
            card({"person": state["person"], "text": state["words"], "by": "them" if state["theirs"] else "me"})
            return {"ok": True, "said": f"Added the idea to {state['name']}'s board."}
        note({"person": state["person"], "words": state["words"]})
        return {"ok": True, "said": f"Saved the note about {state['name']}."}
    except D.Refused as exc:
        return {"ok": False, "error": exc.said}
    except (OSError, ValueError, KeyError) as exc:
        return {"ok": False, "error": f"it could not be saved ({type(exc).__name__})"}


# --------------------------------------------------------------------------
#   Picked up over time, from their own recorded words
# --------------------------------------------------------------------------

_NOTICE = {"type": "object", "required": ["found"], "properties": {"found": {
    "type": "array", "maxItems": 8, "items": {"type": "object", "required": ["line", "kind", "quote"], "properties": {
        "line": {"type": "integer"}, "quote": {"type": "string"}, "kind": {"type": "string", "enum": list(NOTICED)}}}}}}
_READING = threading.Lock()


_HARD = re.compile(r"\b(?:drank|drunk|drinking|drugs?|hit (?:me|us|her|him|them)|beat (?:me|us|her|him|them|up)|"
                   r"beatings?|abus\w+|lost (?:the|my|her|our|a) bab(?:y|ies)|miscarr\w+|stillborn|affairs?|cheated|"
                   r"left (?:her|him|us) for|prison|jail|arrested|police|illegal\w*|papers|adopted|secrets?|ashamed|"
                   r"died|killed|death|suicid\w+|raped?|assault\w*|divorc\w+|owed|debts?)\b", re.I)


def _is_sensitive(words: str) -> bool:
    """Health, money, passwords and the like wait for the owner's yes, as in Atlas's memory.
    When it cannot be checked, it waits too. A family's hard things are said in plain words,
    so a short list of those is added here."""
    if _HARD.search(words):
        return True
    try:
        import jarvis_sensitive
        return bool(jarvis_sensitive.topic(words))
    except Exception:                                       # noqa: BLE001
        return True


def notice(body: dict) -> dict:
    """Read the NEXT unread part of this person's transcripts. The apps call this while the
    profile is open, one part at a time. What is kept is always a piece of what was said."""
    if body.get("keep") or body.get("remove"):
        with D._LOCK:
            folder, notes = _open(body)
            row = next((r for r in notes["noticed"] if r.get("id") in (body.get("keep"), body.get("remove"))), None)
            if row is None:
                raise D.Refused("That is not there any more.", 404)
            if body.get("keep"):
                row["wait"] = False
            else:                                           # remembered as gone, so it does not come back
                row.update(gone=True, wait=False)
            D._save_notes(folder, notes)
        return {"said": "Kept." if body.get("keep") else "Removed. Atlas won't pick that up again."}
    if not _READING.acquire(blocking=False):
        return {"added": 0, "more": False, "said": ""}
    try:
        folder, notes = _open(body)
        if notes["profile"].get("notice") is False:
            return {"added": 0, "more": False, "said": "Picking things up is off for this person."}
        left = _unread(folder, notes)
        if not left:
            return {"added": 0, "more": False, "said": ""}
        name, sha, part, rows, last = left[0]
        fence, _ = D._fence(D._show(rows))
        out = D._ask(D.HOUSE_RULES + " These are lines from a family recording. Find up to eight short pieces that show "
                     "who this person is, in THEIR words: person (someone they talk about), place, love (something "
                     "they love), saying (a saying of theirs), did (something they did), belief (what matters to "
                     "them). Copy a piece of the line exactly into quote and give the line's number. Pick nothing "
                     "you are not sure of. Never describe or judge the person.", fence, _NOTICE, 900)
        with D._LOCK:
            folder, notes = _open(body)
            rid, by_line, added = D._id("r", name), {r["i"]: r for r in rows}, 0
            have = {D._bare(r.get("quote") or "") for r in notes["noticed"]}
            for row in out.get("found") or []:
                line = by_line.get(row.get("line")) if isinstance(row, dict) else None
                quote = D._words(row.get("quote"), 200).strip("\"\u201c\u201d") if line else ""
                if not line or row.get("kind") not in NOTICED or not D._bare(quote) or D._bare(quote) in have \
                        or D._flat(quote) not in D._flat(line["words"]) or touches(line["words"], notes) \
                        or len(notes["noticed"]) >= NOTICED_MAX:
                    continue
                have.add(D._bare(quote))
                added += 1
                notes["noticed"].append({"id": "o_" + secrets.token_hex(6), "kind": row["kind"], "quote": quote,
                                         "rec": rid, "at": line["at"], "who": line["speaker"], "on": _today(),
                                         "wait": _is_sensitive(line["words"])})
            notes["heard"][name] = {"sha": sha, "part": part + 1, "done": last}
            D._save_notes(folder, notes)
        return {"added": added, "more": not last or len(left) > 1, "said": ""}
    finally:
        _READING.release()


def _unread(folder: Path, notes: dict) -> list:
    """[(recording, its transcript's hash, part number, lines, is it the last)] still to read.
    A corrected transcript is read again; the person asking the questions is left out."""
    out, private = [], {(r, i) for r, i, _w in out_lines(folder, notes)}
    for name, (path, _head) in sorted(D._transcripts(folder).items()):
        try:
            text = D._tr()._read_transcript(str(D._inside(path)))[0]
        except (ValueError, OSError, D.Refused):
            continue
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        been = notes["heard"].get(name) if isinstance(notes["heard"].get(name), dict) else {}
        part = int(been.get("part") or 0) if been.get("sha") == sha else 0
        if been.get("sha") == sha and been.get("done"):
            continue
        rows, rid = D.lines_of(text), D._id("r", name)
        # Leave out whoever asks the questions - unless they are alone, telling their own story.
        asks = {"You", D._tr()._who_asks(text)} if len({r["speaker"] for r in rows}) > 1 else set()
        parts, now, size = [], [], 0
        for row in rows:
            if row["speaker"] in asks or (rid, row["i"]) in private:
                continue
            if now and size + len(row["words"]) > D.READ_CHARS:
                parts.append(now)
                now, size = [], 0
            now.append(row)
            size += len(row["words"]) + 20
        if now:
            parts.append(now)
        if part < len(parts):
            out.append((name, sha, part, parts[part], part == len(parts) - 1))
    return out


# --------------------------------------------------------------------------
#   Finish: the last check, and one finished copy
# --------------------------------------------------------------------------

_UNFINISHED = re.compile(r"\bTODO\b|\bTK\b|\?\?+|\[[^\]\n]{0,80}\](?!\()|\bXXX\b")


def final_check(body: dict) -> dict:
    """What an editor checks before saying "this is finished". `must` has to be right;
    the rest is worth a look. Counted by code. It never says a story is perfect."""
    folder, notes = _open(body)
    files = D._in_order(folder, notes)
    who = notes["profile"].get("called") or folder.name
    if not files:
        raise D.Refused("There are no pages to finish yet.", 409)
    rows = []

    def add(must, ok, say, what="", page=None):
        rows.append({"must": must, "ok": bool(ok), "say": say, "do": "" if ok else what,
                     "page": D._id("g", page.name) if page else ""})

    goal = notes["profile"].get("goal") or "unsure"
    add(True, GOALS.get(goal, GOALS["unsure"])[2], f"{who} has said what this is for.",
        "Ask what they would like at the end, then pick it.")
    said = D._all_said(folder)
    people: dict = {}
    for path in files:
        text = D._page_text(D._inside(path))[0]
        state = state_of(notes, path)
        add(True, state["state"] == "agreed" and not state["changed_since"], f"{who} is happy with \"{path.stem}\".",
            "It changed after they agreed. Read them the new part." if state["changed_since"] else
            "Read it to them, then mark it as agreed.", path)
        gentle = page_care(folder, notes, text)
        add(True, not gentle, f"\"{path.stem}\" keeps to what you agreed to leave out.",
            gentle[0]["say"] + " Take it out, or change your \"go gently\" note if they said it is fine." if gentle
            else "", path)
        if not D.paragraphs(text) or _UNFINISHED.search(text):
            add(True, False, f"\"{path.stem}\" has no gaps left in it.", "It is empty, or has a note to yourself in it, "
                "like [ask Mum] or ??.", path)
        loose = D.sources(text, said)
        add(False, not loose, f"Names and years in \"{path.stem}\" come from somewhere.",
            "Look at: " + ", ".join(r["quote"] for r in loose[:6]) if loose else "", path)
        slips = [r for r in D.check(text) if r["kind"] == "double"]
        add(False, not slips, f"No doubled words in \"{path.stem}\".", "Look at: " + ", ".join(
            r["quote"] for r in slips[:6]) if slips else "", path)
        people.update(D._names(text, starts=True, known=said))
    if notes["share"] == "anyone":
        add(False, not people, "People named in it know about it.", "It may be read by anyone. Would each of these people "
            "mind: " + ", ".join(sorted(people.values())[:12]) + "?")
    if any(f.get("kind") == "differ" for f in notes["facts"]):
        add(False, False, "Where memories differ, the story says so or leaves it open.",
            "You saved facts people remember differently. A short author's note can say that.")
    ready = all(r["ok"] for r in rows if r["must"])
    return {"rows": rows, "ready": ready, "goal": goal,
            "said": (f"Nothing on my list is in the way. {who} has the last word." if ready else
                     "Not finished yet. Start with the first one.") + " " + D.NEVER_CLEAN}


def finish(body: dict) -> dict:
    """The owner's press, after the check: ONE finished copy in "finished", on this PC."""
    folder, notes = _open(body)
    got = final_check(body)
    if not got["ready"]:
        raise D.Refused("The last check still has something open. You can make a draft Word file any time.", 409)
    name, _about, (points, spacing) = GOALS[got["goal"]]
    files = D._in_order(folder, notes)
    title = D._clean_name(body.get("title"), 80) or f"{folder.name} - stories"
    data = D.manuscript(title, [(p.stem, D._page_text(D._inside(p))[0]) for p in files], points=points, spacing=spacing)
    base = folder / FINISHED
    D._may_write(base)
    base.mkdir(exist_ok=True)
    target = D._free_path(D._inside(base), title, ".docx")
    with open(target, "xb") as handle:
        handle.write(data)
    notes["grown"] = len(TREE) - 1
    notes["grown_words"] = tree(folder, notes, len(D._recording_files(folder)))["words"]
    D._save_notes(folder, notes)
    return {"said": f"Finished: {target.name}, in {folder.name}'s \"{FINISHED}\" folder. {name}. "
                    "Atlas sent it nowhere. Printing or sharing it is up to the two of you."}


# --------------------------------------------------------------------------
#   Help with asking
# --------------------------------------------------------------------------

def plan(body: dict) -> dict:
    """One sitting, on one card, built by code from the board and the "go gently" notes."""
    folder, notes = _open(body)
    minutes = 45 if body.get("minutes") == 45 else 20
    who = notes["profile"].get("called") or folder.name
    asked = set(notes["asked"])
    easy = [q for q in D.PROMPTS[0][1] if q not in asked and not touches(q, notes)]
    first = not notes["sittings"]
    ask = [r for r in notes["board"] if r["col"] == "ask" and r["text"] and not touches(r["text"], notes)]
    held = [r for r in notes["board"] if r["col"] == "ask" and touches(r["text"], notes)]
    gently = [r for r in ask if touches(r["text"], notes, ("gently",))]
    plain = [r for r in ask if r not in gently]
    steps = [{"title": "Before you press record", "lines": [
        "Put the phone or microphone close, and turn off the television.",
        f"Remind {who}: skip anything, stop any time."]
        + [r["words"] for r in notes["care"] if r.get("kind") == "helps"][:3]}]
    steps.append({"title": "Start with them", "lines": list(OPENERS) if first else (easy[:1] or [
        "What has come back to you since we last talked?"])})
    middle = [r["text"] for r in plain][:3 if minutes == 20 else 6]
    if middle:
        steps.append({"title": "From your board", "lines": middle})
    if gently and not first:
        steps.append({"title": "Only if it feels right", "lines": [MAY_I] + [r["text"] for r in gently][:2] + [WAY_OUT]})
    steps.append({"title": "End well", "lines": list(CLOSERS)})
    said = f"About {minutes} minutes. It is a guide, not a script: follow {who}."
    if held:
        said += f" {len(held)} card{' was' if len(held) == 1 else 's were'} left out because you noted not to bring it up."
    if gently and first:
        said += " The tender subjects wait for another day. Trust first."
    return {"steps": steps, "said": said}


_PREPARE = {"type": "object", "required": ["easy", "deeper"], "properties": {
    "easy": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
    "deeper": {"type": "array", "maxItems": 4, "items": {"type": "string"}}}}


def _in_crisis(text: str) -> str:
    """The help line's own words when these words are about wanting to die, else ''."""
    try:
        import jarvis_wellbeing
        return jarvis_wellbeing.reply() if jarvis_wellbeing.crisis(text) else ""
    except ImportError:
        return ""


def prepare(body: dict) -> dict:
    """Gentle ways into ONE subject the owner names."""
    folder, notes = _open(body)
    topic = D._words(body.get("topic"), 300)
    if not topic:
        raise D.Refused("Type what you'd like to ask about.")
    help_now = _in_crisis(topic)
    if help_now:
        return {"help": help_now, "easy": [], "deeper": [], "first": "", "way_out": "", "said": ""}
    if touches(topic, notes):
        return {"help": "", "easy": [], "deeper": [], "first": "", "way_out": "", "said": OFF_LIMITS}
    fence, _ = D._fence(topic)
    out = D._ask(D.HOUSE_RULES + " Someone wants to ask an older relative about the subject between the markers, for "
                 "a family story. Give up to four easy questions that come at it from the side (a place, an object, "
                 "an ordinary day) in easy, and up to four that go a little deeper in deeper. Each is ONE short, "
                 "gentle, open question said to the person as you, starting with What, How, Who, Where, When or Tell "
                 "me. Never ask why someone did something. Never assume how they felt or what happened. Never put a "
                 "possible answer in the question.", fence, _PREPARE, 700)
    known = topic + " " + folder.name + " " + str(notes["profile"].get("called") or "")
    got = {k: _kept(out.get(k), known, notes) for k in ("easy", "deeper")}
    got["deeper"] = [q for q in got["deeper"] if q not in got["easy"]]
    if not got["easy"] and not got["deeper"]:
        raise D.Refused(D.MODEL_AWAY, 503)
    tender = bool(touches(topic, notes, ("gently", "unwritten"))) or body.get("tender") is True
    return {"help": "", "first": MAY_I if tender else "", **got, "way_out": WAY_OUT,
            "said": TENDER if tender else "Pick one or two. You don't need them all."}


def _kept(rows, known: str, notes: dict) -> list:
    """Open questions only, nothing new in them, nothing off limits, and no "why did you"."""
    out = []
    for q in rows if isinstance(rows, list) else []:
        q = D.open_question(q, known)
        if q and not touches(q, notes) and not re.match(r"why (?:did|didn't|would|wouldn't|were|are) ", q, re.I) \
                and q not in out:
            out.append(q)
    return out[:4]


_SPARK = {"type": "object", "required": ["questions", "together", "angle", "angle_why"], "properties": {
    "questions": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
    "together": {"type": "array", "maxItems": 3, "items": {
        "type": "object", "required": ["cards", "why"], "properties": {
            "cards": {"type": "array", "maxItems": 4, "items": {"type": "integer"}}, "why": {"type": "string"}}}},
    "angle": {"type": "string", "enum": list(ANGLES)}, "angle_why": {"type": "string"}}}


#: A question that takes for granted a link between two things.
_LINKS = re.compile(r"\b(?:same|both|that (?:summer|winter|spring|autumn|year|day|night|week))\b", re.I)


def _presumes(question: str, cards: str) -> bool:
    return any(m.group(0).lower() not in cards.lower() for m in _LINKS.finditer(question))


def spark(body: dict) -> dict:
    """Think with the board: questions about what is on it, cards that may belong together,
    and one shape to try from Atlas's own list. It never puts a card on the board."""
    folder, notes = _open(body)
    picked = set(body.get("cards") or []) if isinstance(body.get("cards"), list) else set()
    cards = [r for r in notes["board"] if r["text"] and (not picked or r.get("id") in picked)
             and not touches(r["text"], notes)][:40]
    if not cards:
        raise D.Refused("Put a few cards on the board first. A word or two each is enough.", 409)
    text = "\n".join(f"({n}) {r['text']}" for n, r in enumerate(cards, 1))
    help_now = _in_crisis("\n".join(r["text"] for r in cards))
    if help_now:
        return {"help": help_now, "questions": [], "together": [], "angle": None, "said": ""}
    fence, _ = D._fence(text)
    shapes = "; ".join(f"{k} = {v[0]}: {v[1]}" for k, v in ANGLES.items())
    out = D._ask(D.HOUSE_RULES + " These are cards on a brainstorming board for true family stories. Ask up to five "
                 "open questions that help the writer think further, each starting with What, How, Who, Where, When "
                 "or Tell me. In together, give the numbers of cards that may belong in one story, with a short "
                 "reason. In angle pick ONE shape that could suit them, with a short reason in angle_why. The "
                 "shapes: " + shapes + " Never add an idea, a memory or an event of your own.", fence, _SPARK, 900)
    together = []
    for row in out.get("together") or []:
        if not isinstance(row, dict):
            continue
        ids = list(dict.fromkeys(cards[n - 1]["id"] for n in row.get("cards") or []
                                 if isinstance(n, int) and 1 <= n <= len(cards)))
        # The model's own reason is never shown: it has claimed things no card says
        # ("both happened the same winter"). The words here are code's, and a question.
        if len(ids) >= 2:
            together.append({"cards": ids, "why": "Could these belong in one story?"})
    qs = [q for q in _kept(out.get("questions"), text, notes) if not _presumes(q, text)]
    angle = ANGLES.get(out.get("angle"))
    if not qs and not together:
        raise D.Refused(D.MODEL_AWAY, 503)
    return {"help": "", "questions": qs, "together": together[:3],
            "angle": {"id": out["angle"], "name": angle[0], "about": angle[1],
                      "why": ""} if angle else None,
            "said": "Tap a question to put it under \"To ask\". The ideas stay yours."}


# --------------------------------------------------------------------------
#   What the desk hands on
# --------------------------------------------------------------------------

def choices() -> dict:
    return {"columns": [{"id": k, "name": v} for k, v in COLUMNS.items()],
            "tags": [{"id": k, "name": v} for k, v in TAGS.items()],
            "care_kinds": [{"id": k, "name": v[0], "about": v[1]} for k, v in CARE.items()],
            "goals": [{"id": k, "name": v[0], "about": v[1]} for k, v in GOALS.items()],
            "noticed_kinds": [{"id": k, "name": v} for k, v in NOTICED.items()],
            "every": [{"id": k, "name": v[0]} for k, v in EVERY.items()],
            "tree_stages": [{"name": n, "say": s} for n, s in TREE],
            "tree_kinds": _rows({"atlas": "Let Atlas choose", "fruit": "Fruit tree", "leafy": "Leafy tree"}),
            "fruit_trees": _rows({"fruit": TREE_KINDS["fruit"], **FRUIT_TREES}),
            "leafy_trees": _rows({"leafy": TREE_KINDS["leafy"], **LEAFY_TREES}),
            "went": [{"id": k, "name": v} for k, v in WENT.items()],
            "page_states": [{"id": k, "name": v} for k, v in PAGE_STATES.items()],
            "angles": [{"id": k, "name": v[0], "about": v[1]} for k, v in ANGLES.items()],
            "guide": [{"title": t, "lines": list(rows)} for t, rows in GUIDE],
            "care_said": "Atlas matches words, so it can miss a subject said another way. These notes are plain "
                         "files on this PC."}


def view(folder: Path, notes: dict) -> dict:
    return {"profile": {k: str(notes["profile"].get(k) or "") for k in (*ABOUT, "photo")},
            "goal": notes["profile"].get("goal") or "unsure", "notice": notes["profile"].get("notice") is not False,
            "noticed": [r for r in notes["noticed"] if not r.get("gone")],
            "unsure": unsure(folder, notes),
            "board": notes["board"], "care": notes["care"], "notes": notes["notes"], "sittings": notes["sittings"][:30],
            "files": [{"id": D._id("x", p.name), "name": p.name, "picture": p.suffix.lower() in PICTURES,
                       "bytes": p.stat().st_size, "about": str((notes["files"].get(p.name) or {}).get("about") or ""),
                       "typed": p.suffix.lower() in PICTURES and D._typing().typed_file(folder, notes, p.name) is not None}
                      for p in _files(folder)]}


DOS = {"profile": profile_set, "card": card, "care": care, "note": note, "sitting": sitting, "file_set": file_set,
       "page_state": page_state, "plan": plan, "prepare": prepare, "spark": spark,
       "page_order": page_order, "notice": notice, "checkin": checkin, "final_check": final_check, "finish": finish,
       "skip_question": skip_question}
SLOW = ("prepare", "spark", "notice")
