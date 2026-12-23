"""test_web_everyday.py - everyday questions must be offered web search.

THE MEASURED FAILURE (the owner's phone, 2026-12-22). "what time does costco
close on Christmas eve" got no web tool and a guess; "find me a good deal on a
1tb ssd" was shown only my_files; "whats new with android this week" only the
calendar. Web search was offered only when the question said "web", "online",
"latest" or "news".

This is the repeatable set of everyday questions. Add the owner's own misses to
it. It drives the real `_new_offer`/`_fill_offer` path, with no model, no
network and no live config. It proves what the model is OFFERED and told, not
what a model then chooses - that part is checked on the PC.

    python3 test_web_everyday.py
"""
import json
import os
import sys
import tempfile
import tomllib
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py", "jarvis_search.py")
# Before jarvis_framework is imported: its CONFIG_DIR is read once.
os.environ["OPENJARVIS_CONFIG_DIR"] = str(Path(tempfile.mkdtemp(prefix="web-everyday-")))
sys.path.append(str(HERE / "rebuilt"))
import jarvis_agent as AG  # noqa: E402
import jarvis_search as S  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


#: Needs the live web: offered web_search AND told to use it.
FRESH = (
    "what time does costco close on Christmas eve",
    "find me a good deal on a 1tb ssd",
    "whats new with android this week",
    "search the web for what time costco closes on christmas eve 2026",
    "look online for the latest android news this week",
    "who won the lions game last night",
    "how much is a ps5 right now",
    "is the new pixel out yet",
    "best pizza near me",
    "whats the price of gas today",
    "when does the next dune movie come out",
    "did openai release anything new",
    "what's the weather tomorrow",
    "is costco open christmas day",
)
#: Offered web_search (the model decides) but not told to search: wording with
#: typos the detector does not catch, how-to questions, ordinary chat.
OFFERED_ONLY = (
    "wats the latset iphone",
    "how do i fix a leaking p trap",
    "hello",
)
#: The owner's own things: never told to search.
OWN = (
    "what's on my calendar this week",
    "what did i say about my garden",
    "find my tax pdf",
    "what's new in my inbox",
    "what time is my dentist appointment",
    "what's the latest on my project",
    "remind me to call mom tomorrow",
    "set a timer for 10 minutes",
    "what is 15% of 80",
    "turn off the lights",
)


def shipped_tools(extra=()):
    cfg = tomllib.loads((HERE / "rebuilt" / "jarvis-framework.toml")
                        .read_text(encoding="utf-8"))
    return AG.offered_tools(list(cfg["tools"]["enabled"]) + list(extra))


def shown(names, question):
    offer = AG._new_offer(names)
    offer["short"] = False
    AG._fill_offer(offer, names, question=question)
    return offer["shown"]


def t_every_question_is_offered_web_search():
    for label, names in (("fresh install", shipped_tools()),
                         ("more tools on", shipped_tools(("calendar_read", "read_web_page",
                                                           "read_web_pages")))):
        for q in FRESH + OFFERED_ONLY:
            check(f"{label}: offers web_search: {q}", "web_search" in shown(names, q),
                  shown(names, q))


def t_basic_tools_are_always_there_in_one_order():
    names = shipped_tools(("calendar_read",))
    want = [n for n in AG.BASIC_TOOLS if n in AG.shown_tool_names(names)]
    check("the fresh install has basics to show", "web_search" in want and len(want) >= 4, want)
    for q in FRESH[:4] + OFFERED_ONLY + OWN:
        got = shown(names, q)
        check(f"basics first, in order: {q}", got[:len(want)] == want, got)
    got = shown(names, "add milk and bread to the shopping list")
    check("the shopping list tool is there", "todo_add" in got or "todo" in got, got)
    off = [n for n in names if n != "set_reminder"]
    check("a tool the owner switched off is not added back",
          "set_reminder" not in shown(off, "hello"), shown(off, "hello"))


def t_look_alikes_do_not_hide_it():
    # my_files is offered only once a folder is listed (offered_tools), which a
    # fresh test machine has not done: add it, so both checks below mean something.
    names = shipped_tools(("calendar_read",))
    names = names + [n for n in ("my_files",) if n not in names]
    got = shown(names, "find me a good deal on a 1tb ssd")
    check("a shopping question is not shown my_files", "my_files" not in got, got)
    got = shown(names, "what's on my calendar this week")
    check("a calendar question still gets the calendar", "calendar_read" in got, got)
    got = AG._with_basics(["my_files"], ["web_search", "my_files"], "find my tax pdf")
    check("a file question still gets my_files", "my_files" in got, got)


def t_which_questions_are_told_to_search():
    for q in FRESH:
        check(f"told to search: {q}", S.wants_fresh(q))
    for q in OFFERED_ONLY + OWN:
        check(f"not told to search: {q}", not S.wants_fresh(q))


def t_a_chat_keeps_one_stable_start():
    AG.reset_sticky_tools("web-everyday")
    names = shipped_tools(("calendar_read",))
    turns = []
    for q in ("hello", "add milk to the shopping list", "find my tax pdf", "hello again"):
        offer = AG._new_offer(names)
        offer["short"] = False
        AG._fill_offer(offer, names, question=q, conversation_id="web-everyday")
        turns.append(list(offer["shown"]))
    basics = [n for n in AG.BASIC_TOOLS if n in AG.shown_tool_names(names)]
    check("every turn starts with the same basics",
          all(t[:len(basics)] == basics for t in turns), turns)
    carried = AG.sticky_tool_names("web-everyday")
    check("basic tools take no carried slot", not set(carried) & set(basics), carried)
    AG.reset_sticky_tools("web-everyday")


def t_a_small_model_keeps_its_short_list():
    names = shipped_tools()
    allowed = list(AG.shown_tool_names(names))
    q = "how much is a new tv"
    got = AG._with_basics(["my_files", "calculator"], allowed, q, small=True)
    check("small: a look-alike makes way for web_search, no longer than before",
          got == ["web_search", "calculator"], got)
    got = AG._with_basics(["set_reminder", "calculator"], allowed, q, small=True)
    check("small: otherwise the list is untouched", got == ["set_reminder", "calculator"], got)
    check("a sum is not a web question",
          not S.wants_fresh("how much is 1299 divided by 12, roughly per month"))


def t_web_search_off_stays_off():
    names = [n for n in shipped_tools() if n != "web_search"]
    got = shown(names, "what time does costco close on Christmas eve")
    check("switched off: never offered", "web_search" not in got, got)


def t_the_note():
    msgs = [{"role": "system", "content": "x"},
            {"role": "user", "content": "who won last night"}]
    on = AG.with_web_note(msgs, True)
    check("the note sits just before the question",
          len(on) == 3 and on[1]["role"] == "system" and "web_search" in on[1]["content"]
          and on[2] == msgs[-1], on)
    check("off leaves the messages as they were", AG.with_web_note(msgs, False) == msgs)
    dressed = AG.dress_messages(msgs, manner="auto", web_note=True, crisis=True)
    check("never on a crisis turn",
          not any(m.get("content") == AG._WEB_NOTE for m in dressed))


def _searx(rows, category_rows=None, failed=(), answers=()):
    """A pretend SearXNG: records each address asked, answers from the lists."""
    asked = []

    def hook(req, *, local=False):
        url = req.full_url
        asked.append(url)
        picked = category_rows if "categories=news" in url else rows
        body = {"results": picked or [], "unresponsive_engines": list(failed),
                "answers": list(answers)}
        return 200, json.dumps(body).encode()
    return hook, asked


def _row(n, host="a.example", when=""):
    row = {"title": f"t{n}", "url": f"https://www.{host}/{n}", "content": f"words {n}"}
    if when:
        row["publishedDate"] = when
    return row


def _search(hook, query, asked_words="", chat=True):
    S._HTTP = hook
    try:
        p = S.plan(query, s={"provider": "searxng", "searxng_url": S.DEFAULT_SEARXNG_URL,
                             "enabled": True, "ask_every_time": False})
        if chat:
            S.for_chat(p, asked_words)
        S.settings = lambda: {"provider": "searxng", "searxng_url": S.DEFAULT_SEARXNG_URL,
                              "enabled": True, "ask_every_time": False}
        return S.run(p, approved=True)
    finally:
        S._HTTP = None


def t_news_questions_use_the_news_search_and_show_dates():
    news = [_row(i, f"n{i}.example", "2026-12-21T08:00:00") for i in range(4)]
    hook, asked = _searx([_row(9)], news)
    out = _search(hook, "android news", "look online for the latest android news")
    check("a news question asks the news search",
          any("categories=news" in u for u in asked), asked)
    check("results carry site and date",
          out["results"][0]["site"] == "n0.example" and out["results"][0]["date"] == "2026-12-21",
          out["results"][0])
    check("the model is told today and how to answer", out["today"] and out["how_to_answer"])


def t_a_plain_question_uses_the_ordinary_search():
    hook, asked = _searx([_row(i, f"s{i}.example") for i in range(5)])
    out = _search(hook, "costco christmas eve hours")
    check("no news category", not any("categories=news" in u for u in asked), asked)
    check("five results", len(out["results"]) == 5)


def t_thin_news_falls_back_to_the_ordinary_search():
    hook, asked = _searx([_row(i, f"g{i}.example") for i in range(4)], [_row(1, "n.example")])
    out = _search(hook, "latest widgets")
    check("asks both", any("categories=news" in u for u in asked)
          and any("categories=news" not in u and "search?" in u for u in asked), asked)
    check("keeps the news result first", out["results"][0]["site"] == "n.example", out)


def t_one_site_takes_two_places_at_most():
    rows = [_row(i) for i in range(6)] + [_row(7, "b.example"), _row(8, "c.example")]
    hook, _ = _searx(rows)
    out = _search(hook, "costco hours")
    sites = [r["site"] for r in out["results"]]
    check("at most two from one site", sites.count("a.example") == 2 and "b.example" in sites,
          sites)


def t_thin_results_say_which_engines_failed_and_quick_facts_are_passed_on():
    hook, _ = _searx([_row(1)], failed=[["google", "timeout"]], answers=["It closes at 5 PM."])
    out = _search(hook, "costco hours")
    check("thin results say so", "google" in out.get("note", ""), out)
    check("a quick answer is passed on", out.get("quick_facts") == ["It closes at 5 PM."], out)


def t_watches_and_reports_are_unchanged():
    hook, asked = _searx([_row(i) for i in range(5)])
    out = _search(hook, "latest widgets", chat=False)
    check("not a chat search: no news, no extras",
          not any("categories=news" in u for u in asked) and "today" not in out
          and "site" not in out["results"][0] and len(out["results"]) == 5, out)


if __name__ == "__main__":
    for fn in (t_every_question_is_offered_web_search,
               t_basic_tools_are_always_there_in_one_order, t_look_alikes_do_not_hide_it,
               t_which_questions_are_told_to_search, t_a_chat_keeps_one_stable_start,
               t_a_small_model_keeps_its_short_list, t_web_search_off_stays_off, t_the_note,
               t_news_questions_use_the_news_search_and_show_dates,
               t_a_plain_question_uses_the_ordinary_search,
               t_thin_news_falls_back_to_the_ordinary_search,
               t_one_site_takes_two_places_at_most,
               t_thin_results_say_which_engines_failed_and_quick_facts_are_passed_on,
               t_watches_and_reports_are_unchanged):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
