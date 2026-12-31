"""The Story desk faults found in the field test of 2026-12-30, one check or more each.

    python -B backend/test_story_faults.py

A made-up family in a temporary folder. No network, no model: the model, the gate
and the card are stand-ins.
"""
from __future__ import annotations

import io
import os
import socket
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-faults-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_agent as A  # noqa: E402
import jarvis_card_risk as R  # noqa: E402
import jarvis_claims as C  # noqa: E402
import jarvis_preset_advisor as PA  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_story_book as B  # noqa: E402
import jarvis_story_cover as V  # noqa: E402
import jarvis_story_desk as D  # noqa: E402
import jarvis_story_people as P  # noqa: E402

FAILED = []


def check(name, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  -> {str(got)[:300]}"))
    if not ok:
        FAILED.append(name)


BOX = TMP / "Documents"
BOX.mkdir()
REPLY: dict = {}
ASKED = []


def model(system, user, schema, tokens):
    ASKED.append((system, user))
    return dict(REPLY)


class Yes:
    allowed, tier, outcome = True, "ask", "approved"


def setup():
    D.configure(ask=model, allowed=lambda p: (os.path.realpath(p), str(BOX)), folders=lambda: [str(BOX)],
                snapshot=lambda p, w: {"ok": True}, tier=lambda a: "ask", spawn=lambda fn: fn(),
                gate=lambda a, d, p: Yes())
    D.setup()
    for name in ("Grandma", "Dad", "Nana Rose"):
        D.person_add({"name": name})


def do(verb, **body):
    code, out = D.handle_post({"do": verb, **body})
    return code, out


def pid(name):
    return D._id("p", name)


def page(name, title, text):
    code, made = do("page_new", person=pid(name), title=title)
    gid = made["page"]
    sha = D.view({"what": "page", "person": pid(name), "page": gid})[1]["sha"]
    do("page_save", person=pid(name), page=gid, text=text, was=sha)
    return gid


def intent(said):
    got = Q.match(said, 0.0)
    return (got.name, got.f) if got is not None else (None, None)


def story_words_never_reach_the_roadmap():
    for said in ("add an idea to Nana's story: the blue kettle",
                 "add an idea to grandma's board: the garden gate",
                 "save an idea for Dad's story about the shed",
                 "add an idea: a story about the shed",
                 "add an idea to my board: the lamp"):
        name, _f = intent(said)
        check(f"not the public roadmap: {said}", name != "roadmap_change" and name is not None, name)
    check("a note goes to the desk", intent("add a note to Dad's story: he was eight")[0] == "story_add")
    check("open goes to the desk", intent("open Nana's story")[0] == "story_open")
    check("an idea that does not say roadmap is asked about", intent("add an idea: dark theme")[0] == "story_add")
    check("and one that names the roadmap", intent("add an idea to the roadmap: a story mode")[0]
          == "roadmap_change")
    said = P.chat_request({"add": "idea", "who": "Dad", "words": "the shed"}, gate=lambda a, d, p: Yes(),
                          spawn=lambda fn: fn())
    board = D.view({"what": "person", "person": pid("Dad")})[1]["board"]
    check("a yes puts it on that board", any(c["text"] == "the shed" for c in board), (said, board))
    hold = threading.Event()
    said = P.chat_request({"add": "idea", "who": "Dad", "words": "the boat"}, wait_s=0.05,
                          gate=lambda a, d, p: hold.wait(5) and Yes())
    check("while the card waits it says so", "waiting for your yes" in said, said)
    hold.set()


def headings_and_names():
    paras = D.paragraphs("# The farm\nWe kept hens and a goat.\n\nIt rained.")
    check("a heading with no blank line under it is only the heading", len(paras) == 2, paras)
    said = [n for n, _t in paras]
    check("and the paragraph under it is still read", any("hens" in t for _n, t in paras), said)
    found = D._names("Harold came home. Éloïse waved. Then we left. Bread was baked.", starts=True)
    check("a name that opens a sentence is noticed", "harold" in found, found)
    check("an accented capital too", "éloïse" in found, found)
    check("ordinary openers are not names", "then" not in found and "bread" not in found, found)
    got = D.people_named("We went with Sample Kit. Sample Kit sang.", "Nana Rose")
    names = [p["name"] for p in got]
    check("a two-word name is one person", names.count("Sample Kit") == 1 and "Test" not in names
          and "Rose" not in names, names)
    got = D.people_named("Then Alex saw Harold by the gate.", "Test Alex (made up)")
    names = [p["name"] for p in got]
    check("the storyteller is not someone to ask", names == ["Harold"], names)


def keep_out_is_said_on_copies():
    gid = page("Dad", "The shed", "The old fence came down.")
    do("care", person=pid("Dad"), kind="avoid", words="The old fence")
    code, out = do("export", person=pid("Dad"), title="Dad")
    check("the Word file says what was left in", code == 200 and "Check before you share it" in out["said"], out)
    check("without naming the private thing", "fence" not in out["said"].lower(), out["said"])
    folder = D._person(pid("Dad"))
    _book, warnings = B.of(folder, D._notes(folder))
    warns = " ".join(warnings)
    check("and so does the book", "Check before you share it" in warns, warns)
    check("set aside: the page leaves the story and nothing is erased",
          do("page_aside", person=pid("Dad"), page=gid)[0] == 200
          and (BOX / "Family stories" / "Dad" / "pages put aside" / "The shed.md").is_file())
    view = D.view({"what": "person", "person": pid("Dad")})[1]
    check("it is listed to put back", [p["title"] for p in view["pages_aside"]] == ["The shed"]
          and not view["pages"], view)
    do("page_aside", person=pid("Dad"), page=gid, back=True)
    check("and comes back", [p["title"] for p in D.view({"what": "person", "person": pid("Dad")})[1]["pages"]]
          == ["The shed"])


def rename():
    D.person_add({"name": "Uncle Bo"})
    page("Uncle Bo", "Boats", "He built boats.")
    code, out = do("person_rename", person=pid("Uncle Bo"), name="Uncle Robert")
    check("a person can be renamed", code == 200 and out["person"] == pid("Uncle Robert"), out)
    view = D.view({"what": "person", "person": pid("Uncle Robert")})[1]
    check("with their pages", [p["title"] for p in view["pages"]] == ["Boats"], view)
    code, out = do("person_rename", person=pid("Uncle Robert"), name="Dad")
    check("never onto somebody else", code == 409, out)


def cards():
    a = do("card", person=pid("Grandma"), text="One")[1]["card"]
    do("card", person=pid("Grandma"), text="Two")
    do("card", person=pid("Grandma"), id=a["id"], text="One, changed", col=a["col"])
    board = [c["text"] for c in D.view({"what": "person", "person": pid("Grandma")})[1]["board"]]
    check("editing a card's words leaves it where it was", board == ["One, changed", "Two"], board)
    code, out = do("card", person=pid("Grandma"), text="What did the kitchen smell like?", by="atlas")
    check("a question Atlas suggested is marked as Atlas's", code == 200 and out["card"]["by"] == "atlas", out)


def think_with_me():
    REPLY.clear()
    REPLY.update(questions=["What happened that same winter?", "Who taught you to bake?"],
                 together=[{"cards": [1, 2], "why": "Both happened the same winter."}],
                 angle="object", angle_why="Both happened the same winter.")
    got = P.spark({"person": pid("Grandma")})
    flat = str(got)
    check("no claim the cards never made is shown", "same winter" not in flat, flat)
    check("cards that may belong together are only asked about",
          got["together"] and got["together"][0]["why"].endswith("?"), got["together"])


def cover():
    do("care", person=pid("Grandma"), kind="gently", words="Her brother Tomas")
    do("cover", person=pid("Grandma"), picture="her brother Tomas by the gate")
    code, out = do("cover_prompt", person=pid("Grandma"))
    check("the private note is marked so it can be hidden", code == 200 and out["private_look"]
          and "gently" in out["private_look"][0], out)
    do("card", person=pid("Nana Rose"), text="The blue bicycle", tag="thing")
    REPLY.clear()
    REPLY.update(scenes=[{"name": "Bicycle", "scene": "A blue bicycle by a wall.", "why": "w"}])
    code, out = do("cover_ideas", person=pid("Nana Rose"))
    check("three ideas work from the story before any answer", code == 200 and out.get("scenes"), out)
    check("and were given their own things", ASKED and "blue bicycle" in ASKED[-1][1].lower(), ASKED[-1:])


def the_chat_never_says_it_is_done_while_the_card_waits():
    for said in ("I've put that idea in for you.", "I put that on Alex's board.", "I've jotted it down."):
        check(f"claim seen: {said}", C.sentence_claims_action(said))
    for said in ("I've put it simply.", "I've put together a list.", "Shall I put that on the board?"):
        check(f"not a claim: {said}", not C.sentence_claims_action(said))
    wrote, stop = [], threading.Event()
    out = A._Out(wrote.append, True)
    lines = []
    out.owner_line, out.claim_held = lines.append, True
    out.set_status("approval")
    t = threading.Thread(target=A._heartbeat, args=(out, stop, 10.0, 0.01), daemon=True)
    t.start()
    time.sleep(0.3)
    stop.set()
    t.join(2)
    check("the answer says it is waiting for a yes", lines == [A.CARD_WAITING_LINE], lines)


def the_card_check_reads_the_words_not_atlas_s_own_lines():
    text = ("Add an idea card to Nana Rose's board:\n\"The lamp by the door\"\n\nAtlas read outside text in this "
            "conversation, so it asks before writing to your notes.\n\nWhat shaped this request:\n- A page it read")
    short = R._for_the_model(text)
    check("Atlas's own explanation is left off", "shaped" not in short and "outside text" not in short, short)
    check("the words to be saved stay", "lamp by the door" in short, short)
    check("other cards are read whole", R._for_the_model("Send this now\n\nWhat shaped this request:\n- x")
          == "Send this now\n\nWhat shaped this request:\n- x")


def story_work_offers_general():
    rows = [{"id": "general", "title": "General", "model": "m", "context": 32768},
            {"id": "coding", "title": "Coding", "model": "m", "context": 32768}]
    PA.forget_session()
    kw = {"rows": rows, "installed": False}
    got = PA.advise("help me with Nana's story", active_id="coding", conversation="c1", **kw)
    check("story work on Coding offers General", got.get("offered") and got["target"] == "general", got)
    check("and says both run one model", "same model" in got.get("why", ""), got.get("why"))
    check("a programmer's user story is not story work",
          "story" not in PA.signals("write a user story for the login bug"))
    check("nothing on General", not PA.advise("open the story desk", active_id="general", conversation="c2",
                                              **kw).get("offered"))
    PA.forget_session()
    offer = PA.story_opened(active_id="coding", **kw)
    check("opening the desk offers it, with three taps",
          offer and [c["id"] for c in offer["choices"]] == ["switch", "not_now", "never"], offer)
    check("only once", PA.story_opened(active_id="coding", **kw) is None)
    check("not on General", PA.story_opened(active_id="general", **kw) is None)
    PA.forget_session()
    code, out = do("preset_answer", act="never")
    check("don't suggest again is kept", code == 200 and PA.story_opened(active_id="coding", **kw) is None, out)


def main() -> int:
    nothing_online()
    setup()
    for part in (story_words_never_reach_the_roadmap, headings_and_names, keep_out_is_said_on_copies, rename,
                 cards, think_with_me, cover, the_chat_never_says_it_is_done_while_the_card_waits,
                 the_card_check_reads_the_words_not_atlas_s_own_lines, story_work_offers_general,
                 t_the_leftover_thought_and_the_wrong_correction, the_whole_turn_never_reaches_the_roadmap):
        try:
            part()
        except Exception as exc:                            # noqa: BLE001 - a missing part is a failure
            check(f"{part.__name__} ran", False, f"{type(exc).__name__}: {exc}")
    print()
    print("all passed" if not FAILED else f"{len(FAILED)} failed: {FAILED}")
    return 1 if FAILED else 0


def nothing_online():
    """Q.answer can reach for model files; no test goes online (critic, 2026-12-30)."""
    os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"

    def refuse(*_a, **_k):
        raise OSError("tests stay offline")
    socket.socket.connect = socket.socket.connect_ex = refuse
    socket.create_connection = socket.getaddrinfo = refuse


def the_whole_turn_never_reaches_the_roadmap():
    """Through Q.answer, which splits a message into several requests."""
    import jarvis_roadmap as RM
    import jarvis_story_people as P
    published, cards = [], []
    real = RM.chat_change, P.chat_request
    RM.chat_change = lambda what, f, *a, **k: published.append(f.get("text")) or "card"
    P.chat_request = lambda heard, **k: cards.append(heard) or "card"
    try:
        for name in ("Grandma", "Dad"):
            D.person_add({"name": name}) if not any(d.name == name for d in D._person_dirs()) else None

        def turn(said):
            del published[:], cards[:]
            got = Q.answer(said, conversation="t")
            return got, list(published), list(cards)

        for tail in (". Then add an idea: the second half", ", and add an idea that the second half",
                     ". Also add an idea: the second half", " and then add an idea: the second half"):
            got, out, made = turn("add an idea to Nana's story: the first half" + tail)
            check("second sentence stays with the story: " + tail[:14], not out and len(made) == 1
                  and "second half" in made[0]["words"] and "first half" in made[0]["words"], (out, made))
        for said in ("add an idea to Dad's story: the old road map in the car",
                     "add an idea to Dad's story: we drove on the roadmap we drew"):
            got, out, made = turn(said)
            check("road map in the words is not the roadmap: " + said[-20:], not out and len(made) == 1, (out, made))
        for said in ("add an idea: Nana kept a tin of buttons", "save this idea: Grandpa liked turnips",
                     "add an idea to Nana's chapter: the blue kettle", "add an idea to the scrapbook: the blue kettle",
                     "add an idea: a memoir of the shed", "add an idea: Nana kept a road map",
                     "add an idea about the roadmap: dark mode", "add a shed idea: put it on the roadmap",
                     "set a timer for 5 minutes and add an idea: Nana sang",
                     "add an idea: Nana sang. Then add an idea: she hummed", "add an idea: bigger text",
                     "add an idea for family calendar sharing", "add this idea: a photo wall",
                     "add an idea for a user story template"):
            got, out, made = turn(said)
            check("asks or keeps it, never publishes: " + said[:40], not out, (out, made))
            if not said.startswith(("set a", "add a shed")):
                check("and code answers, not the model: " + said[:40], got is not None)
        for said in ("add an idea to the roadmap: bigger text for Dad", "add this to the road map: a story template",
                     "add a new roadmap idea: family mode", "save this idea to the roadmap: dark mode",
                     "please add an idea on the roadmap: a photo wall"):
            got, out, made = turn(said)
            check("a named roadmap request still works: " + said[:40], len(out) == 1 and not made,
                  (got and got.reply, made))
        got, out, made = turn("add an idea to my shopping list: oat milk")
        check("a list keeps its own words", not out and not (got and got.intent.startswith("story")),
              got and got.intent)
        got, out, made = turn("add a note for Dad: buy batteries")
        check("a note for Dad stays a note", not out and not made and got is not None
              and got.intent.startswith("note"), (got and got.intent, made))
    finally:
        RM.chat_change, P.chat_request = real


def t_the_leftover_thought_and_the_wrong_correction():
    import jarvis_agent as A
    import jarvis_claims as C
    said = "I've put that idea in for you."
    steps = [{"tool": "story_add", "ran": True, "ok": True}]
    check("no 'did not show' line after adding an idea", C.surface_correction(said, steps) == "",
          C.surface_correction(said, steps))
    check("a screen claim is still corrected",
          C.surface_correction("I've put it on your screen.", steps) != "")
    s = A._ThinkStripper()
    out = s.feed(said) + s.feed("\nthought") + s.flush()
    check("a lone thought label at the end is dropped", out.strip() == said, out)
    s = A._ThinkStripper(had_words=True)
    out = s.feed("thought") + s.flush()
    check("and on its own after an earlier round", out == "", out)
    check("the word alone as a whole answer stays", A.strip_thinking("thought") == "thought")


if __name__ == "__main__":
    sys.exit(main())
