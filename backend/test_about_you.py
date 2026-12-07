"""test_about_you.py - the "About you" card as the apps use it: sections, the
weekly "still right?" check, Forget taking a line with it, and the hook that
hands the card to a LOCAL chat.

    python3 backend/test_about_you.py        (JARVIS_BACKEND cleared)

The owner's choice of 2026-12-06 ("Finish the About-you card"). The finished
core (jarvis_about_card.py, test_about_card.py) is not repeated here. What is
proved, against a real SQLite memory store in a temp folder (no model, no
network):

  * sections: a line sits under a section the owner names; the app's own
    drafts go under "Everyday"; a non-default section is tagged in the text
    the model reads; Health is marked local-only and is NOT in the style card,
    the only text a cloud lane may be offered;
  * a line keeps its section and its "last confirmed" date when a new draft is
    approved; a brand-new line is dated now;
  * Forget / Erase / "wrong" on a fact takes its card line with it, and the
    owner's own lines are never touched;
  * the weekly check is due only with the card on, non-empty and a week old;
    it asks at most five lines, oldest first; "yes" moves the date, "not any
    more" removes the line and retires the fact (so a new draft cannot bring
    it back); "later" asks again tomorrow; "done" waits a week;
  * the routes' work refuses bad bodies with 400 and never raises;
  * the chat hook is in the served HUD, after the request is built, on local
    non-temporary turns only, and absent while the switch is off.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_memory.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-about-you-"))
try:
    import jarvis_memory as M
except ImportError:
    sys.path.append(str(REPO / "backend" / "rebuilt"))
    import jarvis_memory as M
import jarvis_about_card as AC  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def fresh(name: str):
    d = _TMP / name
    d.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_CONFIG_DIR"] = str(d)
    st = M.MemoryStore(path=d / "memory.db", embedder=M.HashEmbedder())
    M._store = st
    return st


def card_with(st, *texts):
    """A switched-on card holding one line per new fact."""
    AC.set_enabled(True)
    fids = [st.add(t) for t in texts]
    AC.make_draft(st.current_facts(limit=50, topics="use"))
    AC.approve()
    return fids


def t_sections():
    fresh("sections")
    AC.set_enabled(True)
    check("an own line can sit under any section",
          AC.add_own_line("Runs the lab on Tuesdays", "Career")
          and AC.add_own_line("Left knee clicks on stairs", "Health"))
    AC.add_own_line("Likes plain words")
    lines = {x["text"]: x for x in AC.view()["lines"]}
    check("no section named means Everyday",
          lines["Likes plain words"]["section"] == "Everyday")
    check("Health is marked local-only, Career is not",
          lines["Left knee clicks on stairs"]["local_only"] is True
          and lines["Runs the lab on Tuesdays"]["local_only"] is False)
    check("the view lists the sections in the order they appeared",
          AC.view()["sections"] == ["Career", "Health", "Everyday"], AC.view()["sections"])
    body = AC.message()["content"]
    check("a section other than Everyday is named in the text the model reads",
          "(Career) Runs the lab on Tuesdays" in body and "- Likes plain words" in body, body)
    # Decision 1 "B" (the memory review, 2026-12-06): the core every time,
    # other sections only when the question is about them.
    cook = AC.message("what should I cook tonight?")["content"]
    check("a cooking question: the core (Everyday) is there, Career and Health are not",
          "Likes plain words" in cook and "lab" not in cook and "knee" not in cook, cook)
    stairs = AC.message("my knee hurts on the stairs again")["content"]
    check("a question about the knee brings the Health line in",
          "(Health) Left knee clicks on stairs" in stairs and "lab" not in stairs, stairs)
    career = AC.message("how should I plan my career this year?")["content"]
    check("naming a section brings that section's lines in",
          "(Career) Runs the lab on Tuesdays" in career, career)
    check("no question: the whole card, as the apps preview it",
          "knee" in AC.message()["content"] and "lab" in AC.message()["content"])
    AC.set_style_lines(["Plain words, define terms"])
    style = AC.style_message()["content"]
    check("the style card (the only thing a cloud lane may be offered) holds no line "
          "of the card, Health included",
          "knee" not in style and "lab" not in style and "plain" in style.lower(), style)
    for i in range(AC.MAX_SECTIONS + 3):
        AC.add_own_line(f"line {i}", f"Section {i}")
    check("sections are capped",
          len(AC.view()["sections"]) <= AC.MAX_SECTIONS, AC.view()["sections"])
    check("a section name is one short line",
          len(AC.clean_section("x" * 500)) == AC.MAX_SECTION_CHARS
          and AC.clean_section("  \n ") == "Everyday")


def t_confirmed_dates_survive_a_new_draft():
    st = fresh("dates")
    card_with(st, "Lives in York")
    first = AC.load()["about"][0]
    check("a line approved just now is dated now",
          abs(first["confirmed"] - time.time()) < 5, first)
    # age it, then approve a draft that adds one more line
    state = AC.load()
    state["about"][0]["confirmed"] = 1000.0
    state["about"][0]["section"] = "Home"
    AC._save(state)
    st.add("Works on Atlas")
    AC.make_draft(st.current_facts(limit=50, topics="use"))
    AC.approve()
    by = {x["text"]: x for x in AC.load()["about"]}
    check("an old line keeps its date and its section",
          by["Lives in York"]["confirmed"] == 1000.0 and by["Lives in York"]["section"] == "Home", by)
    check("the new line is dated now",
          abs(by["Works on Atlas"]["confirmed"] - time.time()) < 5, by)


def t_forget_takes_the_line_with_it():
    st = fresh("forget")
    a, b, c = card_with(st, "Lives in York", "Has a dog named Biscuit", "Drives a Volvo")
    AC.add_own_line("Prefers mornings")
    check("four lines to start", len(AC.load()["about"]) == 4)
    st.retire(a)                       # corrected / forgotten
    st.erase(b)                        # words erased
    gone = AC.reconcile_store(st)
    left = [x["text"] for x in AC.load()["about"]]
    check("both lines left with their facts", gone == 2 and "Lives in York" not in left
          and "Has a dog named Biscuit" not in left, left)
    check("the other fact's line and the owner's own line stay",
          "Drives a Volvo" in left and "Prefers mornings" in left, left)

    class Broken:
        def get(self, i):
            raise RuntimeError("boom")
    check("a store that cannot answer drops nothing and does not raise",
          AC.reconcile_store(Broken()) == 0 and len(AC.load()["about"]) == 2)


def t_weekly_check():
    st = fresh("weekly")
    now = time.time()
    check("not due with the card off or empty", AC.check_due() is False)
    fids = card_with(st, *[f"Fact number {n} about the owner" for n in range(7)])
    AC.add_own_line("Prefers mornings")
    check("not due straight after the card was made", AC.check_due() is False
          and AC.view()["check"]["due"] is False and AC.view()["check"]["items"] == [])
    check("due a week later", AC.check_due(now + 7 * DAY + 5) is True)
    state = AC.load()
    for n, x in enumerate(state["about"]):
        x["confirmed"] = 5000.0 + n
    state["last_check"] = now - 8 * DAY
    AC._save(state)
    check("now it is due", AC.check_due() is True)
    items = AC.check_items()
    check("at most five lines, oldest first",
          len(items) == AC.CHECK_MAX_LINES
          and [x["text"] for x in items]
          == [x["text"] for x in sorted(AC.load()["about"], key=lambda r: r["confirmed"])[:5]], items)
    one = items[0]
    out = AC.check_answer(one["text"], True)
    check("'yes' moves the date to now and keeps the line",
          out["ok"] and out["fact_id"] is None
          and any(x["text"] == one["text"] and abs(x["confirmed"] - time.time()) < 5
                  for x in AC.load()["about"]))
    nxt = AC.check_items()[0]
    check("a confirmed line goes to the back of the queue", nxt["text"] != one["text"])
    # 'not any more' through the route's work, with the real retire
    code, reply = AC.handle_post(
        {"action": "check_answer", "text": nxt["text"], "still_right": False}, st,
        lambda fid: st.retire(fid))
    check("'not any more' answers 200 and the line is gone",
          code == 200 and nxt["text"] not in [x["text"] for x in AC.load()["about"]], (code, reply))
    row = st.get(nxt["fact_id"])
    check("the fact it was built from is retired too (history kept)",
          row is not None and row["valid_to"] is not None and row["text"] == nxt["text"], row)
    AC.make_draft(st.current_facts(limit=50, topics="use"))
    check("a new draft does not bring it back",
          nxt["text"] not in (AC.view()["change"] or {"added": []})["added"])
    check("an unknown line is refused with 409 and changes nothing",
          AC.handle_post({"action": "check_answer", "text": "No such line",
                          "still_right": True}, st)[0] == 409)
    AC.check_later()
    check("'later' asks again tomorrow, not now",
          AC.check_due() is False and AC.check_due(time.time() + 2 * DAY) is True)
    AC.check_done()
    check("'done' waits a week",
          AC.check_due(time.time() + 6 * DAY) is False and AC.check_due(time.time() + 7 * DAY + 5) is True)


def t_routes_work_is_strict():
    st = fresh("strict")
    bad = [{}, [], {"action": "nope"}, {"action": "switch"}, {"action": "switch", "enabled": "yes"},
           {"action": "add"}, {"action": "add", "text": "  "}, {"action": "add", "text": "x", "section": 5},
           {"action": "remove", "text": ""}, {"action": "check_answer", "text": "x"},
           {"action": "check_answer", "text": "x", "still_right": "yes"},
           {"action": "style"}, {"action": "style", "lines": [1, 2]}, "text", None]
    codes = []
    for body in bad:
        try:
            codes.append(AC.handle_post(body, st)[0])
        except Exception:                                     # noqa: BLE001
            codes.append("raised")
    check("every malformed body is a 400, none raises", set(codes) == {400}, codes)
    code, out = AC.handle_post({"action": "switch", "enabled": True}, st)
    check("the switch answers with the new view",
          code == 200 and out["view"]["enabled"] is True and out["ok"] is True)
    code, out = AC.handle_post({"action": "propose"}, None)
    check("a draft needs the memory store", code == 503)
    st.add("Lives in York")
    code, out = AC.handle_post({"action": "propose"}, st)
    check("propose makes a draft and does NOT change the card",
          code == 200 and out["changed"] is True and out["view"]["about"] == []
          and out["view"]["draft"] == ["Lives in York"], out)
    code, out = AC.handle_post({"action": "approve"}, st)
    check("approve makes it the card", out["view"]["about"] == ["Lives in York"]
          and out["view"]["lines"][0]["why"].startswith("Built from something you told Atlas on "),
          out["view"]["lines"])
    code, out = AC.handle_post({"action": "approve"}, st)
    check("approve with nothing waiting is 409", code == 409)
    code, out = AC.handle_get(st)
    check("GET answers the view", code == 200 and out["enabled"] is True)


HUD = (REPO / "jarvis-backend" / "jarvis_hud.py").read_text(encoding="utf-8")


def t_the_hook_is_where_it_should_be():
    built = HUD.index("payload = _build_payload(decision.lane)")
    hook = HUD.index("_about_added = False")
    check("the card is added AFTER the request the app asked for is built",
          hook > built)
    block = HUD[hook:HUD.index('route_header["about_card"] = "added"')]
    check("only on a local turn, with memory on, outside a temporary chat",
          "decision.inject_memory" in block and "MEMORY_K > 0" in block
          and "not _temporary_chat(body)" in block, block[:300])
    check("only through the owner's switch, and Forget is applied first",
          "_about.enabled()" in block and block.index("reconcile_store")
          < block.index("_about.message(query)"))
    check("the chat hook passes the question, so only the core and the lines "
          "that fit it are sent (Decision 1 B)", "_about.message(query)" in block)
    check("it is a system message just before the newest question",
          "messages[:-1] + [_about_msg, messages[-1]]" in block)
    check("a failure leaves no card and no crash",
          "except Exception" in block and "_about_added = False" in block.split("except Exception")[1])
    check("the route header names the card only when it was added",
          HUD.count('route_header["about_card"]') == 1)


def t_the_routes_are_in_the_served_hud():
    check("GET /api/about is behind origin and token",
          bool(re.search(r'if path == "/api/about":.{0,1200}_origin_ok.{0,200}_token_ok', HUD, re.S)))
    check("POST /api/about is behind origin and token, and calls only the card's own work",
          bool(re.search(r'if route == "/api/about":.{0,1500}_origin_ok.{0,200}_token_ok.{0,2200}'
                         r'jarvis_about_card\.handle_post', HUD, re.S)))
    check("a PC without the module answers 501 and chats stay as they were",
          HUD.count("_NO_ABOUT_CARD") >= 3)
    twin = (REPO / "backend" / "jarvis_about_card.py").read_bytes()
    check("the two copies of the module are byte for byte the same",
          twin == (REPO / "jarvis-backend" / "jarvis_about_card.py").read_bytes())


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                print(f"FAIL {name} raised")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
