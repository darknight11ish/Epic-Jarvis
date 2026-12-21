"""test_picture_look.py - looking closer at a picture the owner attached:
zoom into one part, find where something is, compare two
(jarvis_picture_look.py, the `picture_look` tool in jarvis_agent.py;
2026-12-15).

    python3 backend/test_picture_look.py

No real text reader, no model and no network. The pictures are drawn in
memory by tools/picture_eval/picture_cases.py, and the "reader" is its
stand-in: every word is a block of its own colour, read wherever that colour
is - so a cut-out, enlarged part is read at its new place, and a word can be
too small to read in the whole picture yet readable once enlarged. The secret
blackout is the REAL one (jarvis_screen.clean_picture -> jarvis_picture ->
jarvis_secrets). It proves:

  - places in words ("upper right", "the top-right corner", "centre") and the
    plain-words answer for where a box sits;
  - find: every case's questions land on the right word; an exact word beats
    a near one ("Total" over "Subtotal"); "the Save button" finds "Save"; a
    word with no box is never answered as a place;
  - zoom: the part's words are read again, tiny print unreadable in the whole
    picture is read once enlarged, and words outside the part are not;
  - THE BLACKOUT IS IN FRONT OF EVERY PATH: a made-up key too small to find in
    the whole picture is found in the enlarged part and painted black there -
    it is in no answer, and the picture handed to a model is black at it; a
    part the door cannot check is NOT used (no door, the door failing, words
    with no places, a door that says it hid something but changed nothing, a
    cleaned part that still has something to hide);
  - compare names the lines only one picture has and roughly where it changed;
  - the one model look goes only to this PC and only on a checked part;
  - the tool: no picture, one picture for a compare, an unknown job, a model
    that cannot see (no extra look) and one that can;
  - a chat's pictures are kept in memory for a later question, forgotten after
    half an hour, capped, and refused for a bad id;
  - in jarvis_agent: offered only on a turn with a picture and a model that may
    use tools, never from the tool list; a call reads the turn's CLEANED
    pictures, is recorded as outside text, and a whole turn with a picture
    hands the model the tool's answer with no secret in it.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_picture_look.py", "jarvis_agent.py", "jarvis_screen.py",
                "jarvis_picture.py", "jarvis_secrets.py", "jarvis_secret_rules.py",
                "jarvis_screen_win.py", "jarvis_ocr.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))
sys.path.insert(0, str(REPO / "tools" / "picture_eval"))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-picture-look-"))
if "jarvis_framework" not in sys.modules:
    fw = types.ModuleType("jarvis_framework")
    fw.CONFIG_DIR = _TMP
    fw.LOG_DIR = _TMP
    fw.load_framework = lambda: {}
    fw.audit_log = lambda event, detail=None, **k: None
    fw.action_tier = lambda action: "ask"
    sys.modules["jarvis_framework"] = fw

import jarvis_picture_look as PL  # noqa: E402
import picture_cases as PC  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def case(cid):
    return next(c for c in PC.CASES if c["id"] == cid)


def inside(box, truth):
    """Is the centre of `box` (l, t, w, h) inside `truth` (l, t, w, h)?"""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    return truth[0] <= cx <= truth[0] + truth[2] and truth[1] <= cy <= truth[1] + truth[3]


# --------------------------------------------------------------------------

def t_places_in_words():
    for said, want in (("top right", "top right"), ("Upper right", "top right"),
                       ("the top-right corner", "top right corner"), ("centre", "middle"),
                       ("zoom into the bottom left please", "bottom left"),
                       ("right top", "top right"), ("lower half", "bottom"),
                       ("the left side", "left")):
        got = PL.parse_place(said)
        check(f"'{said}' is the {want}", got is not None and got[0] == want, repr(got))
    check("a word that is no place is no place (never a guess)",
          PL.parse_place("the cat") is None and PL.parse_place("") is None)
    size = (1000, 1000)
    check("a box near the top right says so in plain words",
          PL.place_words((880, 300, 40, 40), size)
          == "the top right, about a third of the way down and nine tenths of the way across",
          PL.place_words((880, 300, 40, 40), size))
    check("the very middle says halfway, not 'half of the way'",
          PL.place_words((480, 480, 40, 40), size)
          == "the middle, about halfway down and halfway across",
          PL.place_words((480, 480, 40, 40), size))
    check("right at an edge says so",
          PL.place_words((0, 0, 10, 10), size).endswith("right at the top and at the left edge"),
          PL.place_words((0, 0, 10, 10), size))


def t_find_words_rules():
    lines = [{"text": "Subtotal: 5.70", "words": [
                 {"text": "Subtotal:", "left": 10, "top": 10, "width": 80, "height": 10},
                 {"text": "5.70", "left": 100, "top": 10, "width": 30, "height": 10}]},
             {"text": "Total 6.10", "words": [
                 {"text": "Total", "left": 10, "top": 40, "width": 50, "height": 10},
                 {"text": "6.10", "left": 100, "top": 40, "width": 30, "height": 10}]},
             {"text": "Save", "words": [{"text": "Save"}]}]
    got = PL.find_words(lines, "total", (200, 100))
    check("an exact word beats a near one ('Total' over 'Subtotal')",
          got and got[0]["text"] == "Total" and got[0]["exact"] and len(got) == 2, repr(got))
    check("... and the near one is still listed, second", got[1]["text"] == "Subtotal:")
    check("a word with no box is never answered as a place",
          PL.find_words(lines, "Save", (200, 100)) == [])
    check("nothing asked, nothing found", PL.find_words(lines, "  ", (200, 100)) == [])
    one = PL.find_words([{"text": "Save", "words": [
        {"text": "Save", "left": 1, "top": 2, "width": 3, "height": 4}]}], "the Save button")
    check("'the Save button' finds the word Save", one and one[0]["text"] == "Save", repr(one))
    check("the sentence names the place and how many more",
          PL.found_sentence("total", got).startswith('"Total" is at ')
          and "(and 1 more place)" in PL.found_sentence("total", got))
    check("nothing found says what the reader can and cannot find",
          "icon with no words" in PL.found_sentence("gear", []))


def t_every_case_find_lands_on_the_right_word():
    for c in PC.CASES:
        img, rd = PC.draw_blocks(c), PC.block_reader(c, min_height=12)
        truth = {w["text"]: w["box"] for w in PC.words_of(c)}
        for query, want in c["finds"]:
            got = PL.find(img, query, reader=rd)
            first = (got.get("matches") or [None])[0]
            union = PL._union([{"text": t, "left": truth[t][0], "top": truth[t][1],
                                "width": truth[t][2], "height": truth[t][3]} for t in want])
            check(f"{c['id']}: '{query}' is found at the right place",
                  got["ok"] and first is not None and inside(first["box"], union)
                  and first.get("where") and first.get("share"), repr(got)[:300])


def t_every_case_zoom_reads_its_part():
    for c in PC.CASES:
        img, rd = PC.draw_blocks(c), PC.block_reader(c, min_height=12)
        for place, must, must_not in c["zooms"]:
            got = PL.zoom(img, place=place, reader=rd)
            words = got.get("words") or ""
            check(f"{c['id']}: zoom into the {place} reads {must}",
                  got["ok"] and all(w in words for w in must), repr(got.get("words") or got)[:300])
            check(f"{c['id']}: ... and not {must_not or 'anything outside it'}",
                  not any(w in words for w in must_not), words)
            check(f"{c['id']}: ... enlarged, never shrunk", got.get("scale", 0) >= 1.0)


def t_tiny_print_is_read_only_once_enlarged():
    c = case("settings")
    img, rd = PC.draw_blocks(c), PC.block_reader(c, min_height=12)
    whole = rd(img)["text"]
    check("the 9-pixel 'build seven' is too small for the reader in the whole picture",
          "build" not in whole, whole)
    got = PL.zoom(img, place="bottom left corner", reader=rd)
    check("zooming into the bottom left corner reads it", "build seven" in got.get("words", ""),
          repr(got.get("words")))


def t_zoom_around_found_words():
    c = case("busy")
    img, rd = PC.draw_blocks(c), PC.block_reader(c, min_height=12)
    got = PL.zoom(img, text="Refunds", reader=rd)
    check("zooming in around 'Refunds' reads it and says where it was",
          got["ok"] and "Refunds" in got["words"] and got["where"].startswith('around "Refunds"'),
          repr({k: v for k, v in got.items() if k != "png"}))
    check("... and the part is smaller than the picture",
          got["ok"] and (got["box"][2] - got["box"][0]) < c["size"][0] / 2)
    miss = PL.zoom(img, text="Bananas", reader=rd)
    check("words that are not there: nothing is zoomed, and it says why",
          not miss["ok"] and "did not find" in miss["why"])
    check("no place and no words: it asks for one", PL.zoom(img, reader=rd)["why"] == PL.NO_PLACE)


def t_a_key_too_small_to_find_is_painted_black_once_enlarged():
    c = case("secret")
    img, rd = PC.draw_blocks(c), PC.block_reader(c, min_height=12)
    check("the made-up key is NOT readable in the whole picture (so the first check missed it)",
          PC.FAKE_KEY not in rd(img)["text"])
    got = PL.zoom(img, place="top right", reader=rd)
    blob = json.dumps({k: v for k, v in got.items() if k != "png"})
    check("zoomed in, the key was found and hidden: it is in no answer",
          got["ok"] and PC.FAKE_KEY not in blob and got["hidden"] == 1, blob[:300])
    check("... the answer says a place was covered", "covered with black" in got["words"])
    from PIL import Image
    with Image.open(io.BytesIO(got["png"])) as im:
        part = im.convert("RGB")
    # where the key's block sits in the enlarged part
    l, t, w, h = dict((x["text"], x["box"]) for x in PC.words_of(c))[PC.FAKE_KEY]
    s = got["scale"]
    x = int((l - got["box"][0] + w / 2) * s)
    y = int((t - got["box"][1] + h / 2) * s)
    check("... and the part a model would be shown is SOLID BLACK where the key was",
          part.getpixel((x, y)) == (0, 0, 0), repr(part.getpixel((x, y))))
    check("... while the word beside it ('token') is still read", "token" in got["words"])
    # the same through the tool, with a model that can see: the model is handed
    # only the cleaned part
    handed = []
    res = PL.run({"do": "zoom", "where": "top right"}, [img],
                 lane={"url": "http://127.0.0.1:11434", "model": "m", "sees": True},
                 reader=rd, ask=lambda url, model, png, q: handed.append(png) or "a key, covered")
    check("the one model look is handed the CLEANED part, never the original",
          handed and handed[0] == got["png"] and handed[0] != img)
    check("the tool's answer has no key in it", PC.FAKE_KEY not in json.dumps(res))


def t_a_part_that_cannot_be_checked_is_not_used():
    c = case("settings")
    img, rd = PC.draw_blocks(c), PC.block_reader(c)

    def failing(image, ocr=None, want_png=False):
        return {"ok": False, "png": None, "png_why": "the reader is broken", "why": "x"}

    def no_png(image, ocr=None, want_png=False):
        return {"ok": True, "png": None, "png_why": "its words came without places", "hidden": 0}

    def lies(image, ocr=None, want_png=False):
        ocr(image)
        return {"ok": True, "png": bytes(image), "hidden": 2, "text": ""}

    calls = []

    def still_dirty(image, ocr=None, want_png=False):
        calls.append(1)
        ocr(image)
        return {"ok": True, "png": bytes(image) + (b"" if len(calls) > 1 else b"x"),
                "hidden": 1, "text": ""}

    for label, door in (("the door fails", failing), ("the door makes no picture", no_png),
                        ("the door says it hid something but changed nothing", lies),
                        ("the cleaned part still has something to hide", still_dirty)):
        calls.clear()
        got = PL.zoom(img, place="top right", reader=rd, door=door)
        check(f"{label}: the part is not used", not got["ok"] and "png" not in got
              and ("not used" in got["why"] or "could not be checked" in got["why"]), repr(got))
    words_only = lambda image: {"ok": True, "text": "Save", "left_out": 0}  # noqa: E731
    got = PL.find(img, "Save", reader=words_only)
    check("words with no places: find refuses (the blackout needs the places)",
          not got["ok"], repr(got))
    saved = PL._default_door
    PL._default_door = lambda: None
    try:
        got = PL.find(img, "Save", reader=rd)
    finally:
        PL._default_door = saved
    check("no door installed: nothing is read", not got["ok"] and "not installed" in got["why"])


def t_compare_two_pictures():
    c = case("settings")
    older = PC.draw_blocks(c)
    # "Cancel" became "Apply" and moved up a little: the same colour block (so
    # the same slot), read as different words in the newer picture.
    changed = dict(c, words=[("Apply", 880, 640, 130, 40, 4) if w[0] == "Cancel" else w
                             for w in c["words"]])
    newer = PC.draw_blocks(changed)

    def reader(image):
        # the newer picture is the one with a block where "Apply" now sits
        # (the bytes are no guide: the door re-encodes a picture it painted on,
        # and this case's server address is an IP address, which it hides)
        from PIL import Image
        with Image.open(io.BytesIO(image)) as im:
            moved = im.convert("RGB").getpixel((900, 660)) != (255, 255, 255)
        return PC.block_reader(changed if moved else c)(image)
    got = PL.compare(older, newer, reader=reader)
    check("compare names the line only in the newer picture and the one only in the older",
          got["ok"] and any("Apply" in x for x in got["only_in_second"])
          and any("Cancel" in x for x in got["only_in_first"]), repr(got))
    check("... and roughly where the pixels changed (the bottom right)",
          "the bottom right" in got["changed_area"], got.get("changed_area"))
    same = PL.compare(older, older, reader=PC.block_reader(c))
    check("the same picture twice: the words are the same and the pixels look the same",
          same["ok"] and "are the same" in same["answer"] and "look the same" in same["answer"],
          same.get("answer"))


def t_the_model_look_stays_on_this_pc():
    asked = []
    ok = PL.look(b"png", url="http://127.0.0.1:11434", model="m", question="what colour?",
                 ask=lambda *a: asked.append(a) or "Blue words.")
    check("one look on this PC, with the owner's question in it",
          ok["ok"] and ok["said"] == "Blue words." and "what colour?" in asked[0][3])
    away = PL.look(b"png", url="http://203.0.113.9:11434", model="m",
                   ask=lambda *a: asked.append(a) or "no")
    check("an address that is not this PC is refused before anything is sent",
          not away["ok"] and len(asked) == 1 and PL.NOT_LOCAL in away["why"])
    empty = PL.look(b"png", url="http://localhost:1", model="m", ask=lambda *a: "  ")
    check("an empty answer is a failure, said in words", not empty["ok"])
    boom = PL.look(b"png", url="http://[::1]:1", model="m",
                   ask=lambda *a: (_ for _ in ()).throw(TimeoutError()))
    check("a model that does not answer is a failure, said in words",
          not boom["ok"] and "TimeoutError" in boom["why"])


def t_the_tool():
    c = case("settings")
    img, rd = PC.draw_blocks(c), PC.block_reader(c)
    check("no picture: it says to attach one", PL.run({"do": "find", "text": "x"}, [])
          == {"ok": False, "error": PL.NO_PICTURE})
    check("compare with one picture: it says so",
          PL.run({"do": "compare"}, [img], reader=rd)["error"] == PL.NO_SECOND)
    check("an unknown job: it names the three",
          "zoom, find or compare" in PL.run({"do": "dance"}, [img], reader=rd)["error"])
    found = PL.run({"do": "find", "text": "Save button"}, [img], reader=rd)
    check("find: a plain answer, the box and its shares (for an app to outline)",
          found["ok"] and found["answer"].startswith('"Save" is at the bottom right')
          and found["matches"][0]["share"] and found["picture_size"] == [1280, 800], repr(found))
    asked = []
    blind = PL.run({"do": "zoom", "where": "top right"}, [img], reader=rd,
                   lane={"url": "http://127.0.0.1:1", "model": "m", "sees": False},
                   ask=lambda *a: asked.append(a) or "x")
    check("zoom with a model that cannot see: the words only, no extra look",
          blind["ok"] and "Total:" in blind["words_read"] and "model_looked" not in blind
          and not asked)
    sees = PL.run({"do": "zoom", "where": "top right", "question": "what is the total?"}, [img],
                  reader=rd, lane={"url": "http://127.0.0.1:1", "model": "m", "sees": True},
                  ask=lambda url, model, png, q: "It shows Total: 42.10.")
    check("zoom with a model that can see: one extra look, its words returned",
          sees["ok"] and sees["model_looked"] == "It shows Total: 42.10.")
    check("no png ever goes back to the model in the tool's answer",
          "png" not in sees and "png" not in json.dumps(sees))


def t_pictures_kept_for_a_later_question():
    PL.forget()
    clock = [1000.0]
    saved = PL._now
    PL._now = lambda: clock[0]
    try:
        PL.remember("chat-1", [b"new", b"old", b"older", b"oldest"])
        check("a chat's newest three pictures are kept", PL.recall("chat-1") == [b"new", b"old", b"older"])
        check("a bad chat id keeps and recalls nothing",
              PL.remember("../x", [b"p"]) is None and PL.recall("../x") == [] and PL.recall(None) == [])
        clock[0] += PL.KEEP_S + 1
        check("forgotten after half an hour", PL.recall("chat-1") == [])
        for i in range(PL.KEEP_CHATS + 3):
            clock[0] += 1
            PL.remember(f"c{i}", [b"p"])
        check(f"at most {PL.KEEP_CHATS} chats are kept, the oldest go first",
              len(PL._KEPT) == PL.KEEP_CHATS and PL.recall("c0") == [] and PL.recall(f"c{PL.KEEP_CHATS + 2}"))
        PL.forget("c10")
        check("one chat can be forgotten", PL.recall("c10") == [])
    finally:
        PL._now = saved
        PL.forget()


# --------------------------------------------------------------------------
#   In jarvis_agent
# --------------------------------------------------------------------------

def _agent():
    import jarvis_agent as AG
    return AG


def t_offered_only_with_a_picture():
    AG = _agent()
    pic = [{"role": "user", "content": [{"type": "text", "text": "hi"},
                                        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]}]
    plain = [{"role": "user", "content": "hi"}]
    check("never offered from the tool list, even when it is named there",
          AG.PICTURE_LOOK_TOOL not in AG.offered_tools([AG.PICTURE_LOOK_TOOL, "calculator"]))
    check("offered on a turn with a picture",
          AG._with_picture_look(["calculator"], pic, None) == ["calculator", AG.PICTURE_LOOK_TOOL])
    check("not offered on a turn without one",
          AG._with_picture_look(["calculator", AG.PICTURE_LOOK_TOOL], plain, None) == ["calculator"])
    check("not offered when the model may use no tools at all",
          AG._with_picture_look([], pic, None) == [])
    PL.forget()
    PL.remember("chat-9", [b"x"])
    try:
        check("offered when this chat has a picture kept from an earlier message",
              AG._with_picture_look(["calculator"], plain, "chat-9")[-1] == AG.PICTURE_LOOK_TOOL)
        check("... but never for a private or temporary chat (no id is passed then)",
              AG._with_picture_look(["calculator"], plain, None) == ["calculator"])
    finally:
        PL.forget()
    check("it is in exactly one tool group, and a card after it names the picture",
          sum(AG.PICTURE_LOOK_TOOL in m for _g, _w, m in AG.TOOL_GROUPS) == 1
          and AG._READ_LABELS.get(AG.PICTURE_LOOK_TOOL) == "the picture you attached")


def t_shown_on_a_picture_turn_whatever_the_words():
    # "what does this say?" names nothing the diet's hints know; on a picture
    # turn the tool must still be shown, by the diet and by the short list.
    AG = _agent()
    names = ["calculator", "memory_search", "set_timer", "set_reminder",
             "web_search", "notes_search", AG.PICTURE_LOOK_TOOL]
    for short in (False, True):
        real = AG.short_list_on
        AG.short_list_on = lambda: short
        try:
            for question in ("what does this say?", "set a timer for 10 minutes"):
                offer = AG._new_offer(names)
                AG._fill_offer(offer, names, question=question)
                check(f"short list {'on' if short else 'off'}: {question!r} shows it",
                      AG.PICTURE_LOOK_TOOL in offer["shown"], offer["shown"])
        finally:
            AG.short_list_on = real
    check("... and it sits before the more-tools door",
          AG._show_picture_look(["calculator", AG.MORE_TOOLS], [AG.PICTURE_LOOK_TOOL])
          == ["calculator", AG.PICTURE_LOOK_TOOL, AG.MORE_TOOLS])
    check("never added on a turn that does not have it",
          AG._show_picture_look(["calculator"], ["calculator"]) == ["calculator"])


def t_a_call_reads_the_cleaned_pictures_as_outside_text():
    AG = _agent()
    c = case("settings")
    img = PC.draw_blocks(c)
    watch = AG._TurnWatch({"messages": [{"role": "user", "content": "where is save"}]})
    watch.pictures = [img]
    watch.lane = {"url": "http://127.0.0.1:11434", "model": "m", "feature": None}
    convo, steps, said = [], [], []
    saved_reader, saved_sees = PL._default_reader, AG._model_can_see_pictures
    PL._default_reader = lambda: PC.block_reader(c)
    AG._model_can_see_pictures = lambda url, model: False
    try:
        AG._one_call({"id": "c1", "function": {"name": AG.PICTURE_LOOK_TOOL,
                                               "arguments": json.dumps({"do": "find", "text": "Save"})}},
                     [AG.PICTURE_LOOK_TOOL], convo, steps, lambda *a: None, None, None,
                     lambda phase, tool=None, **k: said.append((phase, tool)), watch=watch)
    finally:
        PL._default_reader, AG._model_can_see_pictures = saved_reader, saved_sees
    body = convo[-1]["content"] if convo else ""
    check("the model reads where Save is", convo and convo[-1]["role"] == "tool"
          and "bottom right" in body, body[:300])
    check("it ran with no card", steps and steps[0]["outcome"] == "no card needed" and steps[0]["ok"])
    check("it is recorded as outside text, like a reading tool",
          watch.read.get(AG.PICTURE_LOOK_TOOL) == 1)
    check("the steps say it started and finished",
          ("tool_started", AG.PICTURE_LOOK_TOOL) in said and ("tool_finished", AG.PICTURE_LOOK_TOOL) in said)


def t_a_whole_turn_with_a_picture():
    AG = _agent()
    import base64
    from test_agent import NoRealIO, scripted_stream
    c = case("secret")
    img = PC.draw_blocks(c)
    uri = "data:image/png;base64," + base64.b64encode(img).decode("ascii")
    messages = [{"role": "user", "content": [
        {"type": "text", "text": "zoom into the top right of this"},
        {"type": "image_url", "image_url": {"url": uri}}]}]
    call = {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {
            "name": AG.PICTURE_LOOK_TOOL, "arguments": json.dumps({"do": "zoom", "where": "top right"})}}]}}]}
    done = {"choices": [{"message": {"role": "assistant", "content": "It shows a token, covered."}}]}
    opener, bodies = scripted_stream([call, done])
    rd = PC.block_reader(c, min_height=12)
    saved = (AG._read_picture, PL._default_reader, AG._model_can_see_pictures)
    AG._read_picture = rd
    PL._default_reader = lambda: rd
    AG._model_can_see_pictures = lambda url, model: False
    PL.forget()
    try:
        with NoRealIO():
            out = AG.run_local_turn(messages, "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                                    stream_out=lambda b: None, open_stream=opener,
                                    gate_check=lambda *a: None, enabled_tools=["calculator"],
                                    request={"messages": messages, "conversation_id": "chat-look"})
    finally:
        AG._read_picture, PL._default_reader, AG._model_can_see_pictures = saved
    first_tools = [t["function"]["name"] for t in (bodies[0].get("tools") or [])] if bodies else []
    check("the model is offered picture_look on a turn with a picture",
          AG.PICTURE_LOOK_TOOL in first_tools, repr(first_tools))
    tool_msgs = [m for m in (bodies[1]["messages"] if len(bodies) > 1 else []) if m.get("role") == "tool"]
    text = json.dumps(tool_msgs)
    check("the model gets the zoomed part's words", "token" in text, text[:300])
    check("... and never the key the enlarged part revealed", PC.FAKE_KEY not in json.dumps(bodies))
    check("the turn records the look as outside text",
          AG.PICTURE_LOOK_TOOL in (out.get("tools_ran") or []), repr(out.get("tools_ran")))
    check("the chat's cleaned picture is kept for a later question", PL.recall("chat-look") != [])
    PL.forget()


def t_the_module_is_shipped():
    import _where
    check("jarvis_picture_look.py is in SHIPPED", "jarvis_picture_look.py" in _where.SHIPPED)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("... and in apply-patches.ps1's $SHIPPED", "'jarvis_picture_look.py'" in ps1)
    check("... and its twin in the published base is the same file",
          (REPO / "jarvis-backend" / "jarvis_picture_look.py").read_bytes()
          == (HERE / "jarvis_picture_look.py").read_bytes())


def main():
    for fn in (t_places_in_words, t_find_words_rules, t_every_case_find_lands_on_the_right_word,
               t_every_case_zoom_reads_its_part, t_tiny_print_is_read_only_once_enlarged,
               t_zoom_around_found_words, t_a_key_too_small_to_find_is_painted_black_once_enlarged,
               t_a_part_that_cannot_be_checked_is_not_used, t_compare_two_pictures,
               t_the_model_look_stays_on_this_pc, t_the_tool, t_pictures_kept_for_a_later_question,
               t_offered_only_with_a_picture, t_shown_on_a_picture_turn_whatever_the_words,
               t_a_call_reads_the_cleaned_pictures_as_outside_text,
               t_a_whole_turn_with_a_picture, t_the_module_is_shipped):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
