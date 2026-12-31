"""jarvis_story_publish.py - from a finished story to printed family copies.

NEW MODULE, shipped whole (2026-12-25), part of the Story desk (jarvis_story_desk.py owns the
route). The owner's choice for the publishing advisor: "Family books first".

THE RULES IT KEEPS (tests: test_story_publish.py)
  * It never submits, orders or pays for anything, and sends nothing. It writes a list and a
    message the owner can copy.
  * It quotes no prices: they change, so the owner asks a printer.
  * It is not legal advice, and it says so.
  * Ticks are the owner's own. Atlas never ticks "they agreed" for anybody.

    python3 backend/test_story_publish.py
"""
from __future__ import annotations

import jarvis_story_desk as D
import jarvis_story_people as W

SIZES = {"digest": ("5.5 x 8.5 inches", "Like a paperback novel."),
         "trade": ("6 x 9 inches", "A common book size."),
         "letter": ("8.5 x 11 inches", "Big pages, room for photos and large type.")}
BINDINGS = {"staple": ("Stapled booklet", "Cheapest. Best under about 40 pages."),
            "paperback": ("Paperback", "Glued spine. Usually needs about 24 pages or more."),
            "hardback": ("Hardback", "Lasts longest. Costs more."),
            "spiral": ("Spiral bound", "Lies flat, good for reading aloud.")}
ART = {"own": "Drawn or painted by someone", "photo": "A family photo", "ai": "Made by an AI picture tool",
       "none": "No picture"}
ASK_PEOPLE = {"yes": "They agreed", "gone": "No one to ask", "change": "Take them out or change the name"}
NOT_LEGAL = "This is general help, not legal advice. For anything that worries you, ask someone who does this for a living."
MAX_COPIES = 2000


def _kept(notes: dict) -> dict:
    got = notes.get("publish")
    got = got if isinstance(got, dict) else {}
    return {"size": got.get("size") if got.get("size") in SIZES else "digest",
            "binding": got.get("binding") if got.get("binding") in BINDINGS else "paperback",
            "art": got.get("art") if got.get("art") in ART else "",
            "copies": got.get("copies") if isinstance(got.get("copies"), int) else 5,
            "people": {k: v for k, v in (got.get("people") or {}).items() if v in ASK_PEOPLE},
            "photos": [p for p in got.get("photos") or [] if isinstance(p, str)],
            "own_words": got.get("own_words") is True}


def publish_set(body: dict) -> dict:
    folder, notes = W._open(body)
    kept = _kept(notes)
    for key, choices in (("size", SIZES), ("binding", BINDINGS), ("art", ART)):
        if key in body:
            if body[key] not in choices:
                raise D.Refused("That is not one of the choices.")
            kept[key] = body[key]
    if "copies" in body:
        if not isinstance(body["copies"], int) or not 1 <= body["copies"] <= MAX_COPIES:
            raise D.Refused("Type how many copies, from 1 to 2000.")
        kept["copies"] = body["copies"]
    if "name" in body:
        if body.get("answer") not in (*ASK_PEOPLE, ""):
            raise D.Refused("That is not one of the choices.")
        name = D._words(body["name"], 80)
        kept["people"].pop(name, None)
        if body["answer"]:
            kept["people"][name] = body["answer"]
    if "photo" in body:
        path = W._file(folder, body["photo"])
        kept["photos"] = [p for p in kept["photos"] if p != path.name] + ([path.name] if body.get("ok") is True else [])
    if "own_words" in body:
        kept["own_words"] = body["own_words"] is True
    notes["publish"] = kept
    D._save_notes(folder, notes)
    return {"said": "Saved."}


def publish_check(body: dict) -> dict:
    """What to sort out before printing, how big the book will be, and a message for a printer."""
    folder, notes = W._open(body)
    kept = _kept(notes)
    files = D._in_order(folder, notes)
    if not files:
        raise D.Refused("There are no pages yet. Write and finish the story first.", 409)
    text = "\n\n".join(D._page_text(D._inside(p))[0] for p in files)
    rows = []

    def add(ok, say, what=""):
        rows.append({"ok": bool(ok), "say": say, "do": "" if ok else what})

    add(W._done_copy(folder), "The finished copy has been made.", "Go through \"Finish\" first.")
    names = [r["name"] for r in D.people_named(text, D._all_said(folder))]
    people = [{"name": n, "answer": kept["people"].get(n, "")} for n in names]
    waiting = [p["name"] for p in people if p["answer"] in ("", "change")]
    add(not waiting, "Everyone whose name Atlas noticed has been asked.",
        "Still to sort out: " + ", ".join(waiting[:8]) + ". Choose an answer for each below. The list may include "
        "places or other words (mark those \"No one to ask\"), and Atlas can miss a name.")
    pictures = [p for p in W._files(folder) if p.suffix.lower() in W.PICTURES]
    photos = [{"id": D._id("x", p.name), "name": p.name, "ok": p.name in kept["photos"]} for p in pictures]
    add(all(p["ok"] for p in photos), "For each photo you use, you know who took it and may print it.",
        "Tick each photo that is fine to print, or leave it out of the book.")
    add(kept["own_words"], "No songs, poems or long passages from someone else's book are copied into it.",
        "Read through for quoted lyrics or poems, then tick this.")
    add(kept["art"], "You know where the cover picture comes from.", "Pick one on this page.")
    notices = []
    if kept["art"] == "ai":
        notices.append("For family copies, nothing more is needed. If you ever sell it, some sellers ask you to say the "
                       "cover was made with AI.")
    size = SIZES[kept["size"]]
    import jarvis_story_book
    pages = jarvis_story_book.of(folder, notes)[0]["inside"]      # the same pages "See it as a book" shows
    if kept["binding"] == "staple" and pages > 40:
        notices.append(f"About {pages} pages is thick for staples. A paperback would hold together better.")
    if kept["binding"] == "paperback" and pages < 24:
        notices.append(f"About {pages} pages may be too thin for a glued spine. Ask the printer, or choose staples.")
    quote = (f"Hello, could you give me a price for a small family book? {kept['copies']} "
             f"cop{'y' if kept['copies'] == 1 else 'ies'}, about {pages} pages, {size[0]}, {BINDINGS[kept['binding']][0].lower()}, "
             "black and white inside with a colour cover. What file do you need, how long will it take, and can I see "
             "one printed copy before you make the rest?")
    return {"rows": rows, "ready": all(r["ok"] for r in rows), "people": people, "photos": photos, "kept": kept,
            "pages": pages, "quote": quote, "notices": notices,
            "tips": ["Print ONE copy first and read it out loud, on paper.",
                     "Keep the file and one copy somewhere safe: they are the family's original.",
                     "Be careful with any company that asks you to pay them to \"publish\" you."],
            "said": f"{pages} pages inside, plus the cover. Atlas orders nothing and pays nothing. {NOT_LEGAL}"}


def choices() -> dict:
    return {"print_sizes": [{"id": k, "name": v[0], "about": v[1]} for k, v in SIZES.items()],
            "bindings": [{"id": k, "name": v[0], "about": v[1]} for k, v in BINDINGS.items()],
            "cover_art_from": [{"id": k, "name": v} for k, v in ART.items()],
            "people_answers": [{"id": k, "name": v} for k, v in ASK_PEOPLE.items()]}


DOS = {"publish_set": publish_set, "publish_check": publish_check}
