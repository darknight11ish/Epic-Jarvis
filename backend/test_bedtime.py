"""Bedtime work (jarvis_bedtime.py): "I'm going to bed, get as much done as you can
without me" - safe prep, prep plus code, or just a list, behind ONE card.

    python3 -B test_bedtime.py

Fake tasks, search, model, gate and pull requests throughout: nothing here opens a
socket or asks a real model. What it does NOT prove: that the drafts the owner's
model writes are any good, that a code fix succeeds on his PC, that the locked box
runs there, or that either app draws the Limits row - none of that is field-tested.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_bedtime.py", "jarvis_pr_worker.py", "jarvis_overnight.py",
                "jarvis_ai_jobs.py", "jarvis_quick.py", "jarvis_limits.py", "jarvis_briefing.py")

_BASE = Path(tempfile.gettempdir()) / "jarvis-bedtime-suite"
os.makedirs(_BASE, exist_ok=True)
_WORK = Path(tempfile.mkdtemp(dir=str(_BASE), prefix="run-"))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(_WORK / "cfg"))
os.environ.setdefault("JARVIS_CONFIG_DIR", str(_WORK / "cfg"))
os.environ["JARVIS_JOBS_DB"] = str(_WORK / "jobs.db")
for _c in (HERE / "jarvis-framework.toml", HERE / "rebuilt" / "jarvis-framework.toml"):
    if _c.is_file():
        os.environ["JARVIS_FRAMEWORK_TOML"] = str(_c)
        break

import jarvis_bedtime as BT       # noqa: E402
import jarvis_pr_worker as W      # noqa: E402
import jarvis_github as GH        # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class P:
    """A stand-in for jarvis_search.Plan."""
    def __init__(self, query, problem="", url="http://127.0.0.1:8888"):
        self.query, self.problem, self.state = query, problem, ""
        self.provider, self.host, self.searxng_url = "searxng", "127.0.0.1:8888", url
        self.label, self.offer = "SearXNG", ""


class V:
    def __init__(self, allowed, tier="ask"):
        self.allowed, self.tier, self.reason = allowed, tier, ""


TASKS = [("research the best budget 4K monitors", "to-do"),
         ("draft a thank-you note to Grandma", "to-do"),
         ("summarize my week", "to-do"),
         ("buy milk", "to-do"),
         ("call the dentist", "goal")]

SEARCHED, PROMPTS, CARDS = [], [], []


def search(p):
    SEARCHED.append(p.query)
    return {"ok": True, "results": [{"title": "Acme 27", "url": "https://a.example.org/acme",
                                     "snippet": "The Acme 27 costs 199 dollars."}]}


def model(prompt):
    PROMPTS.append(prompt)
    return "Some words from the model."


def fresh(yes=True, mode=1, tasks=TASKS, **more):
    BT._forget_for_tests()
    SEARCHED.clear(), PROMPTS.clear(), CARDS.clear()

    def gate(action, detail, prompt):
        CARDS.append((action, detail, prompt))
        return V(yes)

    BT._DEPS.update({"tasks": lambda: list(tasks), "gate": gate, "tier": lambda: "ask",
                     "mode": lambda: mode, "plan": lambda w: P(w), "search": search,
                     "model": model, "report": lambda q, s: None, "gather": lambda: ["Now: today"],
                     "lockdown": lambda: False, "standby": lambda: False, "audit": lambda *a: None,
                     "state_path": _WORK / "bedtime.json"})
    BT._DEPS.update(more)
    (_WORK / "bedtime.json").unlink(missing_ok=True)


# -- sorting the tasks ------------------------------------------------------
for words, kind in (("research the best 4K monitors", "research"),
                    ("I need to look up flights to Denver", "research"),
                    ("email Sam about Friday", "draft"), ("plan the camping trip", "draft"),
                    ("summarize my week", "summary"), ("buy milk", ""), ("call the dentist", ""),
                    ("pay the water bill", ""), ("clean the garage", ""), ("monitors", ""),
                    ("plan and book the flights", ""), ("fix the sink", "")):
    check(f"sorting: {words!r} is {kind or 'his'}", BT.classify(words) == kind, BT.classify(words))

# -- the sentences ----------------------------------------------------------
for said in ("I'm going to bed now. Get as much done as you reasonably can without me.",
             "I'm going to bed, get as much done as you can without me",
             "Get as much done as you can while I'm asleep",
             "Atlas, work through my list while I sleep, please",
             "I'm going to bed now. Get as much done as you recently can without me."):
    check(f"understood: {said!r}", (BT.parse(said) or {}).get("do") == "start", BT.parse(said))
for said in ("good night", "I'm going to bed", "get as much done as you can",
             "don't get as much done as you can without me", "what did you do",
             "overnight: research budget monitors", "what did you find overnight"):
    check(f"left alone: {said!r}", BT.parse(said) is None, BT.parse(said))
check("one night can be asked for as a list",
      BT.parse("get as much done as you can while I sleep, just give me a list") == {"do": "start", "mode": 3})
check("the setting by sentence", BT.parse("set bedtime work to prep plus code") == {"do": "set", "mode": 2}
      and BT.parse("use just a list at bedtime") == {"do": "set", "mode": 3})

# -- just a list ------------------------------------------------------------
fresh(mode=3)
said = BT.start(spawn=False)
check("just a list: says what it could do and what is his",
      "budget 4K monitors" in said and "buy milk" in said and "Nothing was started" in said, said)
check("just a list: no card, no search, no model", not CARDS and not SEARCHED and not PROMPTS)

# -- safe prep --------------------------------------------------------------
fresh(yes=False)
BT.start(spawn=False)
check("a denied card starts nothing", len(CARDS) == 1 and not SEARCHED and not PROMPTS
      and BT.last_run() is None)

fresh(tier=lambda: "auto")
said = BT.start(spawn=False)
check("a tier that is not ask starts nothing", "Nothing was started" in said and not CARDS, said)

fresh()
said = BT.start(spawn=False)
action, detail, card = CARDS[0]
check("ONE card, its own action", len(CARDS) == 1 and action == "bedtime_work")
check("the card prints every search word",
      detail["queries"] and all(f"“{q}”" in card for q in detail["queries"]), card)
check("the card fits what the gate keeps", len(card) <= BT.MAX_CARD)
check("the card says nothing is sent", "Nothing is sent, pushed, bought or changed." in card)
check("the answer says to approve before going", "Approve it before you go" in said, said)
check("only the card's words were searched", SEARCHED == detail["queries"], SEARCHED)
run = BT.last_run()
check("research, draft and summary were done",
      [(i["kind"], i["status"]) for i in run["items"]]
      == [("research", "done"), ("draft", "done"), ("summary", "done")], run["items"])
check("buying and calling were left for him", run["his"] == ["buy milk", "call the dentist"], run["his"])
check("the draft says nothing was sent", "Nothing was sent" in run["items"][1]["note"])
words = BT.results_words()
check("the results are counted and listed", "3 done" in words and "bedtime item 1" in words, words)
check("an item can be read", "Some words from the model." in BT.read_words(2))
check("the briefing part goes once it has been seen", BT.briefing_section() is None)
fresh()
BT.start(spawn=False)
part = BT.briefing_section()
check("the briefing part is counts only", part and "3 done" in part["summary"]
      and "monitors" not in part["summary"] and part["items"] == [], part)
import jarvis_briefing as BR   # noqa: E402
drawn = BR._bedtime_section(time.time())
check("the morning briefing draws it like its other parts",
      drawn and drawn["title"] == "While you were away" and "3 done" in drawn["summary"], drawn)

fresh(plan=lambda w: P(w))
BT.start(spawn=False)
BT._DEPS["plan"] = lambda w: P(w, url="http://10.0.0.9:8888")
run = BT.last_run()
out = BT._research(run["items"][0])
check("search settings changed after the card: not searched", out["status"] == "failed"
      and "changed after you approved" in out["note"], out)

fresh(plan=lambda w: P(w, problem="Web search is off."))
said = BT.start(spawn=False)
check("web search off: the research line is left, the rest goes on",
      CARDS and "Research:" not in CARDS[0][2] and "Draft:" in CARDS[0][2], said)

fresh(lockdown=lambda: True)
check("Lockdown: nothing starts", "Lockdown" in BT.start(spawn=False) and not CARDS)
fresh(standby=lambda: True)
BT.start(spawn=False)
check("on standby: nothing is started",
      {i["status"] for i in BT.last_run()["items"]} == {"not reached"} and not SEARCHED)

fresh(model=lambda p: None)
BT.start(spawn=False)
check("no model answer is said as not written",
      BT.last_run()["items"][1]["status"] == "failed", BT.last_run()["items"][1])

# -- a long list stays inside the card ---------------------------------------
many = [(f"draft a long letter number {i} " + "about the garden fence " * 6, "to-do")
        for i in range(12)]
fresh(tasks=many)
BT.start(spawn=False)
card = CARDS[0][2]
run = BT.last_run()
check("a long list: the card fits and holds every item that runs",
      len(card) <= BT.MAX_CARD and len(run["items"]) <= BT.MAX_ITEMS
      and all(i["text"] in card for i in run["items"]), len(card))

# -- stop, and one at a time --------------------------------------------------
BT._forget_for_tests()
fresh()
BT._ASKING["x"] = {"token": "x"}
check("one card at a time", "already waiting" in BT.start(spawn=False) and not CARDS)
check("stop cancels a waiting card", "Cancelled" in BT.stop() and BT._ASKING["x"]["cancelled"])

fresh()
import threading
ev = threading.Event()
ev.set()
run = BT._new_run({"token": "t", "mode": 1, "his": []},
                  [{"kind": "draft", "text": "draft a note", "source": "to-do"}], "")
BT.work_through(run, ev)
check("a stopped run does nothing more", run["items"][0]["status"] == "not reached" and not PROMPTS)

# -- after a restart -----------------------------------------------------------
fresh()
run = BT._new_run({"token": "gone", "mode": 1, "his": []},
                  [{"kind": "draft", "text": "draft a note", "source": "to-do"}], "")
BT._keep(run)
check("a restart ends the night's work and says so",
      "restarted" in BT.last_run()["items"][0]["note"])

# -- prep plus code -------------------------------------------------------------
fresh(mode=1)
check("prep plus code for one night needs the setting first",
      "Prep plus code is off" in BT.start(2, spawn=False) and not CARDS)

PR = {"kind": "code", "repo": "me/app", "number": 12, "sha": "abc", "text": "Add a thing",
      "source": "pull request", "failing": ["rust"]}
fresh(mode=2, prs=lambda: ([dict(PR)], ""),
      fix=lambda item: {"status": "waiting", "note": "A fix is committed and not pushed."})
BT.start(spawn=False)
card = CARDS[0][2]
check("the card names the pull request and says it is not pushed",
      "pull request #12 in me/app" in card and "Not pushed" in card and "locked box" in card, card)
check("the code item waits for him", BT.last_run()["items"][0]["status"] == "waiting")

notes = []
BT._DEPS["boxed"] = lambda: True
gate = BT.code_gate("me/app", 12, notes)
where = "me/app #12"


def stage(name):
    return gate("github_fix_and_push", {"text": where},
                'tool github_fix_and_push {"stage": "%s", "repo": "me/app", "number": "12"}' % name)


check("night gate: read, search and the boxed check run",
      stage("read").allowed and stage("search").allowed and stage("check").allowed)
check("night gate: an edit in the copy runs",
      gate(GH.ACTION_FIX_WRITE, {"text": where},
           'tool github_fix_and_push {"stage": "edit", "repo": "me/app", "number": "12"}').allowed)
for name in ("push", "prepare", "conflict"):
    check(f"night gate: {name} is refused", not stage(name).allowed)
check("night gate: a call whose stage cannot be read is refused",
      not gate("github_fix_and_push", {"text": where}, "me/app #12").allowed)
check("night gate: a merge is refused", not gate("github_merge_pr", {"text": where}, where).allowed)
BT._DEPS["boxed"] = lambda: False
check("night gate: no locked box, no check", not stage("check").allowed)
check("night gate: stopped refuses all",
      not BT.code_gate("me/app", 12, [], stopped=lambda: True)(
          "github_fix_and_push", {"text": where},
          'tool github_fix_and_push {"stage": "read"}').allowed)

# The worker takes the narrower gate and brief.
seen = {}


def turn(messages, gate_check):
    seen["prompt"], seen["gate"] = messages[0]["content"], gate_check
    return {"answer": "done", "tools_ran": []}


W.fix_with_model("me/app", {"number": 12, "title": "t", "head": {"sha": "abc"}}, ["rust"],
                 turn=turn, brief=BT.NIGHT_BRIEF, make_gate=lambda r, n, notes: "GATE")
check("the worker uses the night brief and gate",
      "do NOT push" in seen["prompt"] and seen["gate"] == "GATE", seen)

# Reading the failing pull requests (the real function, a fake GitHub).
READS = []
fresh(mode=2, boxed=lambda: True, token=lambda: "t", fetch=object())
real = (W.config, W.list_open_prs, W.read_pr)
W.config = lambda: {"enabled": False, "repo": "me/app", "hold": [], "include_drafts": False,
                    "fix_timeout_minutes": 10}
mine = {"full_name": "me/app"}
W.list_open_prs = lambda repo, fetch, token: ([
    {"number": 1, "head": {"repo": mine}}, {"number": 2, "head": {"repo": {"full_name": "x/fork"}}},
    {"number": 3, "head": {"repo": mine}}], "")


def read_pr(repo, number, fetch, token):
    READS.append((number, fetch is not None, token))
    doc = {"number": number, "title": f"PR {number}", "base": {"ref": "main", "repo": mine},
           "head": {"sha": "s", "repo": mine}, "mergeable_state": "clean"}
    return doc, {"rust": "failed" if number == 3 else "passed"}, ""


W.read_pr = read_pr
got, why = BT.failing_prs()
check("only the failing pull request from his own repository is picked",
      [i["number"] for i in got] == [3] and got[0]["failing"] == ["rust"] and not why, (got, why))
check("a fork is never read or run, and reads carry a fetcher and the token",
      [r[0] for r in READS] == [3, 1] and all(r[1] and r[2] == "t" for r in READS), READS)
BT._DEPS["boxed"] = lambda: False
check("no locked box: no code fix is tried", BT.failing_prs()[0] == []
      and "locked box" in BT.failing_prs()[1])
W.config = lambda: {"enabled": True, "repo": "me/app"}
check("the pull request worker on: left to it", "already fixes" in BT.failing_prs()[1])
W.config, W.list_open_prs, W.read_pr = real

fresh()
check("a bare 'what did you get done' is ordinary chat when there was no run",
      BT.parse("what did you get done") is None
      and BT.parse("what did you get done overnight") == {"do": "did"})
BT.start(spawn=False)
check("... and is about bedtime work when there was one",
      BT.parse("what did you get done") == {"do": "did"})

fresh(mode=2, prs=lambda: ([], "no pull request has a failing check"), tasks=[("buy milk", "to-do")])
BT.start(spawn=False)
check("prep plus code with nothing to do raises no card and says why",
      not CARDS and "no pull request" in BT.results_words())

# -- the morning push ---------------------------------------------------------
PUSHED = []
fresh(yes=False, mode=2, prs=lambda: ([dict(PR)], ""),
      fix=lambda item: {"status": "waiting", "note": "ready"})
BT._keep(dict(BT._new_run({"token": "t", "mode": 2, "his": []}, [dict(PR)], ""), finished=time.time()))
BT._DEPS.update({"push_plan": lambda item: "REQ", "describe": lambda r: "Atlas will push ...",
                 "push_run": lambda r: PUSHED.append(r) or {"ok": True}})
BT.push_fix(12, spawn=False)
check("push: its own card, and a no pushes nothing",
      CARDS and CARDS[-1][0] == "github_fix_and_push" and not PUSHED)
BT._DEPS["gate"] = lambda a, d, p: V(True)
BT.push_fix(12, spawn=False)
check("push: a yes pushes once", PUSHED == ["REQ"])
check("push: an unknown number is said", "no bedtime fix" in BT.push_fix(99, spawn=False))

# -- the quick path ------------------------------------------------------------
import jarvis_quick as Q        # noqa: E402

i = Q.match("I'm going to bed, get as much done as you can without me")
check("chat: starting is the changing intent", i is not None and i.name == "bedtime")
fresh()
BT.start(spawn=False)
check("reading a research item says it holds web text, a draft does not",
      BT.handle({"do": "read", "n": 1})[1] and not BT.handle({"do": "read", "n": 2})[1])
check("a slow fix is left behind, not waited for",
      BT._bounded(lambda: time.sleep(5), 0.05) is None
      and BT._bounded(lambda: {"ok": 1}, 5) == {"ok": 1})

i = Q.match("what did you get done overnight")
check("chat: reading results is the read-only intent", i is not None and i.name == "bedtime_read")
check("chat: only reading is read-only",
      "bedtime_read" in Q.READ_ONLY_INTENTS and "bedtime" not in Q.READ_ONLY_INTENTS)

# -- the setting, the card's rows ---------------------------------------------
import jarvis_limits as LIM     # noqa: E402

row = next(r for r in LIM.LIMITS if r.key == "bedtime_mode")
check("the setting: three named choices on both apps, safe prep first",
      row.choices == (1, 2, 3) and row.labels == ("Safe prep", "Prep plus code", "Just a list")
      and row.default == 1 and row.app == "both")
check("the setting: only prep plus code asks a card", row.loosens_at == 2)
check("moving to prep plus code is the one loosening",
      LIM._is_loosening(row, 1, 2) and LIM._is_loosening(row, 3, 2)
      and not LIM._is_loosening(row, 1, 3) and not LIM._is_loosening(row, 2, 1))

for toml in (HERE / "rebuilt" / "jarvis-framework.toml", REPO_ROOT / "jarvis-backend" / "jarvis-framework.toml"):
    text = toml.read_text(encoding="utf-8")
    check(f"{toml.parent.name}: the card's tier is ask and the setting is there",
          'bedtime_work               = "ask"' in text and "\n[bedtime]\n" in text)
import importlib.util  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


G = load("bedtime_published_gate", REPO_ROOT / "jarvis-backend" / "jarvis_gate.py")
check("the published gate carries the card's risk row, outbound and not undoable",
      tuple(G._RISK.get("bedtime_work", ("", ""))[:2]) == ("no", "outbound"))
check("a denied card never becomes a standing rule", "bedtime_work" in G._NO_RULE_FROM_DENIAL)
RT = load("bedtime_repair_tool", REPO_ROOT / "tools" / "repair_live_backend_gaps.py")
check("the repair tool carries both to a live install",
      '"bedtime_work": ("no", "outbound",' in RT.BEDTIME_RISK.replace_with
      and '"bedtime_work"' in RT.BEDTIME_NO_RULE.replace_with)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + "; ".join(FAILED))
sys.exit(1 if FAILED else 0)
