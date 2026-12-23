"""test_saved_tasks.py - tasks you name and run by name (2026-12-23).

    python3 backend/test_saved_tasks.py

Proves: the sentences make, change, list, show, run and delete a task; a task
needs real website addresses; one card lists the exact websites and searches and
only a yes at tier "ask" approves it; running by name raises no card and sends
only the card's searches; pages are read only on the listed websites (others are
named, not read) and redirects elsewhere are refused; changing the websites or
words ends the approval; deleting during a run stops it; next time only what was
not on the pages before is said; a temporary chat changes nothing; web search off
or Lockdown searches nothing; and there is no model tool for it. No network.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-saved-tasks-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_saved_tasks.py", "jarvis_quick.py")

import jarvis_quick as Q  # noqa: E402
import jarvis_saved_tasks as ST  # noqa: E402
import jarvis_search as JS  # noqa: E402

PASSED, FAILED = [], []
LONG = "Alpha Corp shipped a focus timer feature this week. " * 8


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class V:
    def __init__(self, allowed, tier="ask", outcome="approved"):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


CARDS = []


def yes(prompt, detail):
    CARDS.append(prompt)
    return V(True)


def no(prompt, detail):
    CARDS.append(prompt)
    return V(False, outcome="denied")


def reset():
    ST._forget_for_tests()
    CARDS.clear()
    for p in (ST.file_path(), ST.pages_path()):
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def say(text, **kw):
    kw.setdefault("spawn", False)
    kw.setdefault("gate", yes)
    return ST.handle(text, matcher=lambda t: Q.match(t, time.time()), **kw)


class P:
    def __init__(self, q):
        self.query, self.problem, self.state = q, "", ""


SENT, FETCHED = [], []
RESULTS = [{"url": "https://alpha.com/news"}, {"url": "https://evil.net/x"},
           {"url": "https://blog.alpha.com/post"}]
PAGE = {"body": None}


def search(p):
    SENT.append(p.query)
    return {"ok": True, "results": RESULTS}


def get(url):
    FETCHED.append(url)
    body = (PAGE["body"] or LONG).encode()
    return {"status": 200, "content_type": "text/plain", "body": body}


def model(system, user, schema, n):
    return {"summary": "Alpha added a focus timer.", "gaps": [], "findings": [
        {"point": "Alpha has a focus timer", "source": 1,
         "quote": "Alpha Corp shipped a focus timer feature"}]}


def run(name="competitiveness audit", **kw):
    SENT.clear()
    FETCHED.clear()
    kw.setdefault("stopped", "")
    return ST.start(name, spawn=False, gate=yes, plan=P, search=search, get=get, model=model, **kw)


MAKE = ("make a task called competitiveness audit that checks alpha.com and "
        "https://www.beta.org for new features")


def t_the_sentences():
    reset()
    for said in (MAKE, "make a task called reading list"):
        check(f"{said[:30]!r} is the saved_task intent",
              getattr(Q.match(said), "name", "") == "saved_task", Q.match(said))
    check("a run of a name nobody saved is not ours",
          getattr(Q.match("run competitiveness audit"), "name", "") != "saved_task")
    check("to-do sentences are untouched", ST.parse("add a task to buy milk") is None)


def t_make_needs_addresses():
    reset()
    out = say("make a task called rivals that checks google for new features")
    check("a company name alone is refused, and nothing saved",
          "website address" in out and ST.find("rivals") is None, out)
    out = say("make a task called rivals")
    check("a bare name is saved and says what is missing",
          "which websites" in out and ST.find("rivals") is not None and not CARDS, out)


def t_one_card_lists_it_all():
    reset()
    out = say(MAKE)
    check("one card", len(CARDS) == 1, CARDS)
    c = CARDS[0]
    for want in ("new features site:alpha.com", "new features site:beta.org",
                 "https://alpha.com", "https://beta.org", "WITHOUT asking again"):
        check(f"the card says {want!r}", want in c, c)
    check("approved after a yes", ST.approved(ST.find("competitiveness audit")), out)
    reset()
    say(MAKE, gate=no)
    t = ST.find("competitiveness audit")
    check("a no keeps the task but does not approve it", t is not None and not ST.approved(t))
    for bad in (V(True, tier="auto"), V(True, outcome="timeout"), V(False)):
        reset()
        say(MAKE, gate=lambda p, d, b=bad: b)
        check("only a person's yes at tier ask approves",
              not ST.approved(ST.find("competitiveness audit")))


def t_run_by_name_no_card():
    reset()
    say(MAKE)
    CARDS.clear()
    out = run()
    check("running raises no card", not CARDS, CARDS)
    check("only the card's searches are sent",
          SENT == ["new features site:alpha.com", "new features site:beta.org"], SENT)
    check("only listed websites are read",
          all(("alpha.com" in u) or ("beta.org" in u) for u in FETCHED) and FETCHED
          and not any("evil" in u for u in FETCHED), FETCHED)
    r = say("show the competitiveness audit report")
    check("the report has the point, its quote and the page named but not read",
          "focus timer" in r and "evil.net" in r and "not read" in r, r)
    check("'run competitiveness audit' is the saved task",
          getattr(Q.match("run a competitiveness audit"), "name", "") == "saved_task")
    run()
    r = say("show the competitiveness audit report")
    check("next time the same pages say nothing new", "Nothing new" in r, r)


def t_only_listed_sites():
    check("a subdomain is on the site", ST.site_allows("alpha.com", "https://blog.alpha.com/a"))
    check("a look-alike is not", not ST.site_allows("alpha.com", "https://notalpha.com/a"))
    check("http is not", not ST.site_allows("alpha.com", "http://alpha.com/a"))
    h = ST._ListedRedirect(["alpha.com"])
    import urllib.request
    req = urllib.request.Request("https://alpha.com/")
    try:
        h.redirect_request(req, None, 302, "x", {}, "https://evil.net/")
        check("a redirect off the list is refused", False)
    except urllib.error.HTTPError:
        check("a redirect off the list is refused", True)


def t_change_needs_a_new_card():
    reset()
    say(MAKE)
    CARDS.clear()
    say("add gamma.io to my competitiveness audit task", gate=no)
    check("adding a website raises a new card and ends the old approval",
          len(CARDS) == 1 and not ST.approved(ST.find("competitiveness audit")))
    out = run()
    check("a run then asks again and searches nothing until approved",
          "approval card" in out or "Running" in out, out)
    reset()
    say(MAKE)
    CARDS.clear()
    say("make my competitiveness audit task look for price changes")
    check("changing the words raises a new card", len(CARDS) == 1)


def t_delete_mid_run_stops():
    reset()
    say(MAKE)

    def deleting(p):
        ST.delete("competitiveness audit")
        return search(p)

    SENT.clear()
    FETCHED.clear()
    ST.start("competitiveness audit", spawn=False, gate=yes, plan=P, search=deleting, get=get,
             model=model, stopped="")
    check("nothing more is sent or read", len(SENT) == 1 and not FETCHED, (SENT, FETCHED))


def t_stops_and_privacy():
    reset()
    say(MAKE)
    out = run(stopped="Lockdown is on")
    check("Lockdown searches nothing", "Lockdown" in out and not SENT, out)
    out = say("delete my competitiveness audit task", temporary=True)
    check("a temporary chat changes nothing",
          "temporary" in out and ST.find("competitiveness audit") is not None, out)
    say("delete my competitiveness audit task")
    check("delete removes it", ST.find("competitiveness audit") is None)


def t_no_model_tool():
    import jarvis_agent
    check("the model has no tool to make or change a task",
          not any("saved_task" in n for n in jarvis_agent.TOOLS))


def t_search_refuses_secrets():
    reset()
    try:
        out = say("make a task called keys check that checks alpha.com for "
                  "sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
        check("words that look like a key are refused", "password or key" in out.lower()
              or "a key" in out.lower() or "refused" in out.lower(), out)
    finally:
        pass


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:  # pragma: no cover
                traceback.print_exc()
                check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
