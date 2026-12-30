""""Find me an app" (jarvis_app_finder.py): the words, the three searches, the answer.

    python3 backend/test_app_finder.py

No network: the search is a function that answers each query.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402

_where.require_shipped("jarvis_app_finder.py", "jarvis_search.py", "jarvis_quick.py")

TMP = tempfile.mkdtemp(prefix="appfinder-")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = TMP

import jarvis_app_finder as F  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED = []


def check(name, ok, why=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {why}"))
    if not ok:
        FAILED.append(name)


WANT = {"find me an app that records bird songs offline": "records bird songs offline",
        "Atlas, is there an app to track my medicine?": "track my medicine",
        "find me a free android app for splitting bills with friends": "splitting bills with friends",
        "find me a bird song app": "bird song",
        "can you find me a good app that can scan receipts": "scan receipts",
        "recommend an app like Merlin": "like Merlin"}
for said, want in WANT.items():
    check(f"asks for an app: {said!r}", F.parse(said) == want, F.parse(said))
for said in ("find my app", "what apps do I have", "open the app", "find me an apple pie recipe",
             "build me an app that counts laps", "search the play store for birds",
             "find me a new app"):
    check(f"not an app search: {said!r}", F.parse(said) is None, F.parse(said))

ROWS = {
    "F-Droid": [{"title": "Birdsong Recorder | F-Droid - Free and Open Source Android App "
                          "Repository", "url": "https://f-droid.org/en/packages/org.bird.rec/",
                 "snippet": "Record bird songs. Works offline."},
                {"title": "F-Droid forum", "url": "https://forum.f-droid.org/t/x/1",
                 "snippet": "a thread"}],
    "GitHub": [{"title": "GitHub - someone/birdnet: Identify birds by sound",
                "url": "https://github.com/someone/birdnet", "snippet": "Identify birds."},
               {"title": "issues", "url": "https://github.com/someone/birdnet/issues/3",
                "snippet": "bug"}],
    "Web": [{"title": "The best bird apps", "url": "https://example.org/best-bird-apps",
             "snippet": "Record songs and identify them."}],
}
asked = []


def search(query):
    asked.append(query)
    src = "F-Droid" if "f-droid" in query else "GitHub" if "github" in query else "Web"
    return {"ok": True, "results": ROWS[src]}


import threading
import time

import jarvis_asks_first as AF  # noqa: E402
import jarvis_search as S  # noqa: E402

ON = lambda: {"ask_every_time": False}  # noqa: E731
NOT_OFFLINE = lambda: False  # noqa: E731
CARDS = []


class Plan:
    def __init__(self, q, s=None, problem="", offer=""):
        self.query, self.problem, self.offer = q, problem, offer
        self.provider, self.label, self.host = "duckduckgo", "DuckDuckGo", "duckduckgo.com"
        self.searxng_url = ""


def gate_saying(tier="ask", allowed=True, outcome="approved"):
    def gate(action, detail, prompt):
        CARDS.append((action, detail, prompt, len(asked)))
        v = type("V", (), {})()
        v.tier, v.allowed, v.outcome = tier, allowed, outcome
        return v
    return gate


def ask(said, gate=None, settings=ON, private=False, offline=NOT_OFFLINE, plan=Plan,
        wait_s=10.0):
    F._JOBS.clear()
    CARDS.clear()
    asked.clear()
    return F.answer(said, search=search, settings=settings, private=private,
                    gate=gate or gate_saying(), offline=offline, plan=plan, wait_s=wait_s)


said, outside = ask("find me an app that records bird songs offline")
check("one card, asked before anything is searched",
      len(CARDS) == 1 and CARDS[0][0] == "search_the_web" and CARDS[0][3] == 0, CARDS)
card = CARDS[0][2]
check("the card shows all three sets of words and where they go",
      all(q in card for q in F.queries("records bird songs offline"))
      and "DuckDuckGo" in card and "leaves this PC" in card
      and CARDS[0][1]["text"] == card, card)
check("three searches, F-Droid, GitHub and the web", len(asked) == 3
      and "site:f-droid.org/packages" in asked[0] and "site:github.com" in asked[1], asked)
check("only app pages are listed", "forum" not in said and "issues" not in said, said)
check("the F-Droid title is tidy", "[Birdsong Recorder](https://f-droid.org" in said, said)
check("a GitHub name is the project's", "[someone/birdnet]" in said, said)
check("what a description doesn't mention is said",
      "doesn't mention: records, songs, offline" in said, said)
check("a full match says so", "mentions what you asked for" in said, said)
check("Google Play's search and the app builder are offered",
      "play.google.com/store/search?c=apps&q=records%20bird%20songs%20offline" in said
      and "build me one" in said, said)
check("it installs nothing, and the answer is outside text",
      "won't install" in said and outside is True, said)

# Nothing is searched without a person's yes.
for why, gate in (("he said no", gate_saying(allowed=False, outcome="denied")),
                  ("the card timed out", gate_saying(allowed=False, outcome="timed_out")),
                  ("nobody was asked (auto)", gate_saying("auto", True, "auto")),
                  ("nobody was asked (notify)", gate_saying("notify", True, "notify")),
                  ("web search is never", gate_saying("never", False, "refused"))):
    said, outside = ask("find me an app that records birds", gate=gate)
    check(f"nothing is searched when {why}", not asked and not outside
          and "nothing was searched" in said, (said, asked))
said, _ = ask("find me an app that records birds", gate=gate_saying("auto", True, "auto"))
check("... a no-card setting is said plainly, with what to change", said == F.NO_CARD_SAID, said)


def broken(*_a):
    raise RuntimeError("no gate")


said, _ = ask("find me an app that records birds", gate=broken)
check("a gate that fails searches nothing", said == F.NO_GATE_SAID and not asked, said)

said, outside = ask("find me an app that records birds", private=True)
check("a private chat searches nothing", said == F.PRIVATE_SAID and not asked and not CARDS
      and not outside, said)
said, _ = ask("find me an app that records birds", offline=lambda: True)
check("offline mode: no card and no search", said == F.OFFLINE_SAID and not CARDS and not asked,
      said)
said, _ = ask("find me an app that records birds",
              plan=lambda q, s: Plan(q, problem="Web search is off.", offer="Turn it on."))
check("a search that could not be sent raises no card",
      said == "Web search is off. Turn it on." and not CARDS and not asked, said)
said, _ = ask("find me an app that records birds", settings=lambda: {"ask_every_time": True})
check("\"ask before every web search\" gets the same one card",
      len(CARDS) == 1 and len(asked) == 3, said)

# Lockdown: the line that would run with no card becomes "ask", so it cards.
for on, want in ((False, "auto"), (True, "ask")):
    AF.set_lockdown(on)
    got = AF.lockdown_tier("search_the_web", "auto")
    check(f"Lockdown {'on' if on else 'off'}: an auto line is {want!r}", got == want, got)
locked = gate_saying(AF.lockdown_tier("search_the_web", "auto"), False, "denied")
said, _ = ask("find me an app that records birds", gate=locked)
check("under Lockdown nothing is searched without a yes", not asked and len(CARDS) == 1, said)

# A card not answered at once: said, not waited for, and never a second card.
let_go = threading.Event()


def slow(action, detail, prompt):
    CARDS.append((action, detail, prompt, len(asked)))
    let_go.wait(20)
    v = type("V", (), {})()
    v.tier, v.allowed, v.outcome = "ask", True, "approved"
    return v


said, _ = ask("find me an app that records birds", gate=slow, wait_s=0.05)
check("a waiting card is said and nothing is searched", said == F.WAITING_SAID and not asked,
      said)
again = F.answer("find me an app that records birds", search=search, settings=ON, gate=slow,
                 offline=NOT_OFFLINE, plan=Plan, wait_s=0.05)
check("asking again while it waits raises no second card",
      again[0] == F.WAITING_SAID and len(CARDS) == 1, again)
let_go.set()
F._JOBS["records birds"]["done"].wait(10)
done = F.answer("find me an app that records birds", search=search, settings=ON, gate=slow,
                offline=NOT_OFFLINE, plan=Plan, wait_s=0.05)
check("after the yes, asking again shows what was found, with no new card",
      done[0].startswith("Apps for") and done[1] is True and len(CARDS) == 1 and len(asked) == 3,
      done)
check("... once: the next ask is a new card", "records birds" not in F._JOBS, F._JOBS)

# The card shows the words as they will be sent: an invisible right-to-left
# mark (which would make the card read backwards) is in neither.
F._JOBS.clear()
CARDS.clear()
went = []
F.answer("find me an app that records\u202e birds", settings=ON, gate=gate_saying(),
         offline=NOT_OFFLINE, plan=lambda q, s: Plan(S.clean_query(q)),
         search=lambda q: went.append(S.clean_query(q)) or search(q), wait_s=10.0)
check("the card shows the sent words, with no hidden direction mark",
      len(went) == 3 and "\u202e" not in CARDS[0][2] and all(q in CARDS[0][2] for q in went),
      (went, CARDS))

# The real pieces, with no network: the default search planner and the default
# gate (jarvis_gate is not installed in the repository, so no card can be
# shown and nothing is sent).
sent = []
real_run, S.run = S.run, lambda *a, **k: sent.append(a) or {"ok": True, "results": []}
F._JOBS.clear()
got = F.answer("find me an app that records birds", wait_s=10.0)
S.run = real_run
check("with no yes, jarvis_search.run is never called", sent == [] and got is not None, got)

r = Q.answer_turn({"messages": [{"role": "user", "content": "find me an app that records birds",
                                 "provenance": "shared"}]})
check("shared words search nothing", r is None or r.intent != "app_finder", r)

# A page's title cannot smuggle in its own link (security audit, 2026-12-26).
evil = [("Web", {"title": "Great app](https://evil.example/x) [y https://evil.example `z`",
                 "url": "https://example.org/a_(b) [c]", "snippet": ""})]
said = F.report("bird song", evil)
line = next(l for l in said.splitlines() if l.startswith("- ["))
check("a title cannot add a link", "evil.example" not in line and line.count("](") == 1, line)
check("the address opens whole", "](https://example.org/a_%28b%29%20%5Bc%5D)." in line, line)

print()
print("FAILED:" if FAILED else "all passed", FAILED if FAILED else "")
sys.exit(1 if FAILED else 0)
