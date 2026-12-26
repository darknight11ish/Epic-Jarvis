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


ON = lambda: {"ask_every_time": False}  # noqa: E731
said, outside = F.answer("find me an app that records bird songs offline", search=search,
                         settings=ON)
check("three searches, F-Droid, GitHub and the web", len(asked) == 3
      and "site:f-droid.org/packages" in asked[0] and "site:github.com" in asked[1], asked)
check("only app pages are listed", "forum" not in said and "issues" not in said, said)
check("the F-Droid title is tidy", "[Birdsong Recorder](https://f-droid.org" in said, said)
check("a GitHub name is the project's", "[someone/birdnet]" in said, said)
check("what a description doesn't mention is said",
      "doesn't mention: records, songs, offline" in said, said)
check("a full match says so", "mentions what you asked for" in said, said)
check("Google Play's search is linked, with the words",
      "play.google.com/store/search?c=apps&q=records%20bird%20songs%20offline" in said, said)
check("the builder is offered and nothing is installed", "build me one" in said
      and "won't install" in said, said)
check("the reply read web pages", outside)

asked.clear()
said, outside = F.answer("find me an app that records birds", search=search,
                         settings=lambda: {"ask_every_time": True})
check("'ask before every web search' is kept", not asked and "didn't search" in said
      and not outside, said)
said, _ = F.answer("find me an app that records birds", search=search, private=True,
                   settings=ON)
check("a private chat searches nothing", said == F.PRIVATE_SAID and not asked, said)
said, outside = F.answer("find me an app that records birds",
                         search=lambda q: {"ok": False, "state": "turned_off",
                                           "error": "Web search is switched off."},
                         settings=ON)
check("web search off is said in words", said == "Web search is switched off."
      and not outside, said)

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
