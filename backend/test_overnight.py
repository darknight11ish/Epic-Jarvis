"""Overnight research (jarvis_overnight.py): ask tonight behind ONE card, the searches run
on the Long Fuse queue before standby, read the answer in the morning.

    python3 -B test_overnight.py

Fake search, fake model and a fake gate throughout: nothing here opens a socket or asks a
real model. What it does NOT prove: that the heartbeat on the owner's PC ticks the queue
at night, that his SearXNG answers, or that either app draws the briefing part - those
need the real PC and phone and are not field-tested.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_overnight.py", "jarvis_jobs.py", "jarvis_quick.py", "jarvis_briefing.py")

_BASE = Path(tempfile.gettempdir()) / "jarvis-overnight-suite"
os.makedirs(_BASE, exist_ok=True)
_WORK = Path(tempfile.mkdtemp(dir=str(_BASE), prefix="run-"))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(_WORK / "cfg"))
os.environ.setdefault("JARVIS_CONFIG_DIR", str(_WORK / "cfg"))
os.environ["JARVIS_JOBS_DB"] = str(_WORK / "jobs.db")
os.environ["JARVIS_RECEIPTS_DB"] = str(_WORK / "receipts.db")
for _c in (HERE / "jarvis-framework.toml", HERE / "rebuilt" / "jarvis-framework.toml"):
    if _c.is_file():
        os.environ["JARVIS_FRAMEWORK_TOML"] = str(_c)
        break

import jarvis_jobs as J          # noqa: E402
import jarvis_overnight as ON    # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class P:
    """A stand-in for jarvis_search.Plan."""
    def __init__(self, query, provider="searxng", problem="", state=""):
        self.query, self.provider, self.problem, self.state = query, provider, problem, state
        self.host, self.searxng_url, self.label, self.offer = "127.0.0.1:8888", "http://127.0.0.1:8888", "SearXNG", ""


SNIP = ("The Acme 27 costs 199 dollars and has a 4K panel with good colour out of the box, "
        "according to the review.")
RESULTS = [{"title": "Acme 27 review", "url": "https://a.example.org/acme", "snippet": SNIP},
           {"title": "Budget picks", "url": "https://b.example.net/picks", "snippet": "Three monitors under 250 dollars."},
           {"title": "dup", "url": "https://a.example.org/acme", "snippet": "the same address again"}]

SEARCHED, MODEL_CALLS, GATE_CALLS = [], [], []


def search_ok(p):
    SEARCHED.append(p.query)
    return {"ok": True, "results": list(RESULTS)}


def model_good(system, user, schema, n):
    MODEL_CALLS.append(user)
    return {"summary": "The Acme 27 is a well reviewed 4K monitor for about 199 dollars.",
            "findings": [{"point": "The Acme 27 costs 199 dollars.", "source": 1,
                          "quote": "The Acme 27 costs 199 dollars and has a 4K panel"},
                         {"point": "Invented.", "source": 2, "quote": "this sentence is on no page at all"}],
            "gaps": ["Prices change."]}


def gate_yes(action, detail, prompt):
    GATE_CALLS.append((action, detail, prompt))
    return {"allowed": True, "tier": "ask", "reason": "approved"}


def gate_no(action, detail, prompt):
    GATE_CALLS.append((action, detail, prompt))
    return {"allowed": False, "tier": "ask", "reason": "denied"}


def fresh(**deps):
    J.shutdown()
    d = Path(tempfile.mkdtemp(dir=str(_BASE), prefix="case-"))
    J.DB_PATH = d / "jobs.db"
    ON._forget_for_tests()
    SEARCHED.clear()
    MODEL_CALLS.clear()
    GATE_CALLS.clear()
    base = {"plan": P, "search": search_ok, "model": model_good, "gate": gate_yes,
            "tier": lambda: "ask", "standby_rule": lambda: {"at": "01:00", "until": "07:00"},
            "on_standby": lambda: False, "lockdown": lambda: False, "stopped": lambda: "",
            "heartbeat_on": lambda: True, "state_path": str(d / "overnight.json")}
    base.update(deps)
    ON._DEPS.update(base)
    ON.register_job()
    return d


def at(hh, mm=0):
    lt = time.localtime()
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))


def our_jobs():
    return [j for j in J.jobs() if j["handler"] == ON.HANDLER]


def run_all(now=None):
    return J.run_due(now=(now or time.time()) + 48 * 3600)


# ---- the phrases ------------------------------------------------------------------
P_ = ON.parse
check("tonight, research X queues X", P_("tonight, research the best budget 4K monitors")
      == {"do": "queue", "question": "the best budget 4K monitors"})
check("overnight: X queues X", (P_("overnight: compare robot vacuums") or {}).get("do") == "queue")
check("by morning, find out X queues X", (P_("By morning, find out which heat pumps work in the cold")
                                           or {}).get("question") == "which heat pumps work in the cold")
check("research X tonight queues X", (P_("research quiet keyboards tonight") or {}).get("question")
      == "quiet keyboards")
check("an ordinary sentence with tonight is not claimed", P_("tonight I am going out") is None)
check("look up the weather tonight is not claimed", P_("look up the weather tonight") is None)
check("what's queued for tonight lists", P_("what's queued for tonight?") == {"do": "list"})
check("cancel tonight's job 2", P_("cancel tonight's job 2") == {"do": "cancel", "n": 2})
check("what did you find overnight", P_("what did you find overnight") == {"do": "found"})
check("read overnight result 3", P_("read overnight result 3") == {"do": "read", "n": 3})

# ---- the search words: plain code, every word from the question ------------------
qs = ON.plan_queries("the best budget 4K monitors", 2026)
check("the question itself is the first search", qs[0] == "the best budget 4K monitors", qs)
check("at most three searches", 1 <= len(qs) <= ON.MAX_QUERIES, qs)
words = set("the best budget 4k monitors 2026".split())
check("every search word comes from the question (or the year)",
      all(set(w.lower().split()) <= words for w in qs), qs)
check("a question naming a year gets no second year", ON.plan_queries("robot vacuums 2025") == ["robot vacuums 2025"])

# ---- when it runs ----------------------------------------------------------------
check("22:30 by default", ON.run_minute(None) == 22 * 60 + 30)
check("an hour before a 23:00 standby", ON.run_minute({"at": "23:00"}) == 22 * 60)
check("a 01:00 standby leaves 22:30", ON.run_minute({"at": "01:00"}) == 22 * 60 + 30)
check("never before 18:00", ON.run_minute({"at": "18:30"}) == 18 * 60)
due, now_run = ON.due_time(at(10), {"at": "01:00", "until": "07:00"})
check("asked at 10:00: due this evening, not now",
      not now_run and time.localtime(due).tm_hour == 22 and time.localtime(due).tm_min == 30)
check("asked at 23:15: the next heartbeat", ON.due_time(at(23, 15), {"at": "01:00"})[1] is True)
check("asked at 02:00 (inside the night): the next heartbeat",
      ON.due_time(at(2), {"at": "01:00", "until": "07:00"})[1] is True)

# ---- queueing: ONE card, nothing before the yes ----------------------------------
fresh(gate=gate_no)
said = ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
check("a no queues nothing", not our_jobs(), our_jobs())
check("exactly one card was raised", len(GATE_CALLS) == 1)
action, detail, prompt = GATE_CALLS[0]
check("the card is asked under overnight_research", action == "overnight_research")
check("the card names the question first", prompt.startswith("Research this overnight? “the best budget 4K monitors”"), prompt)
check("the card prints every search in full", all(f"“{q}”" in prompt for q in detail["queries"]), prompt)
check("the card says it runs tonight and that only the search words leave",
      "tonight at about" in prompt and "Only these search words leave this PC" in prompt, prompt)
check("the reply says nothing is queued until the yes", "Nothing is queued until you approve it" in said, said)

fresh()
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
rows = our_jobs()
check("a yes queues one job", len(rows) == 1, rows)
row = rows[0] if rows else {}
check("its one frozen capability is the card's action", row.get("caps") == ["overnight_research"], row)
check("it is due tonight, not now", time.localtime(float(row.get("due") or 0)).tm_hour == 22, row)
check("nothing was searched at queue time", SEARCHED == [])

fresh(tier=lambda: "auto")
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
check("a tier other than ask is never a yes: nothing queued, no card", not our_jobs() and not GATE_CALLS)

fresh(gate=lambda a, d, p: {"allowed": True, "tier": "auto"})
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
check("an allowed answer that no person gave is refused", not our_jobs())
fresh(gate=lambda a, d, p: {"allowed": True})
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
check("an allowed answer that does not say it was a person's card is refused", not our_jobs())

fresh()
said = ON.queue("summarise my open GitHub issues", now=at(10), spawn=False)
check("the owner's own data is refused, plainly, with no card",
      said == ON.OWN_DATA_SAID and not GATE_CALLS and not our_jobs(), said)
fresh(stopped=lambda: "this conversation is private")
said = ON.queue("budget monitors", now=at(10), spawn=False)
check("a private chat queues nothing and raises no card", "private" in said and not GATE_CALLS, said)
fresh(heartbeat_on=lambda: False)
said = ON.queue("budget monitors", now=at(10), spawn=False)
check("with the heartbeat off nothing is queued", "heartbeat" in said and not GATE_CALLS, said)
fresh(plan=lambda w: P(w, problem="SearXNG isn't running on this PC.", state="unreachable"))
said = ON.queue("budget monitors", now=at(10), spawn=False)
check("a search that is not ready says so and queues nothing", "SearXNG" in said and not GATE_CALLS, said)

# ---- several may queue; a ceiling; no duplicates; cancel -------------------------
fresh()
for q in ("budget 4K monitors", "quiet mechanical keyboards", "cold climate heat pumps"):
    ON.queue(q, now=at(10), spawn=False)
check("several questions queue", len(our_jobs()) == 3)
said = ON.queue("quiet mechanical keyboards", now=at(10), spawn=False)
check("the same question twice is not queued twice", "already waiting" in said and len(our_jobs()) == 3, said)
listed = ON.queued_words(at(10))
check("what's queued lists them, numbered, with the time",
      "1. budget 4K monitors" in listed and "runs at about" in listed, listed)
said = ON.cancel_words(2, at(10))
check("cancel tonight's job 2 cancels that one", "quiet mechanical keyboards" in said
      and sum(1 for j in our_jobs() if j["state"] == "cancelled") == 1, said)
check("a number that is not there is answered plainly", "no tonight's job 9" in ON.cancel_words(9, at(10)))
for q in ("a b c one", "a b c two", "a b c three"):
    ON.queue(q, now=at(10), spawn=False)
said = ON.queue("a b c four", now=at(10), spawn=False)
check("at most MAX_QUEUED wait at once", "the most I keep" in said, said)

fresh()
held = []
ON._DEPS["gate"] = lambda a, d, p: (held.append(1), ON.cancel_words(1, at(10)), gate_yes(a, d, p))[-1]
ON.queue("budget monitors", now=at(10), spawn=False)
check("a card cancelled while it waits queues nothing when approved", held and not our_jobs())

# ---- the night: the approved searches only, then the local model -----------------
fresh()
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
approved = list(our_jobs()[0]["params"]["queries"])
out = run_all()
row = our_jobs()[0]
res = row.get("result") or {}
check("the job ran and finished", row["state"] == "done" and out["ran"] == 1, (row["state"], row.get("error")))
check("it searched exactly the printed words", SEARCHED == approved, (SEARCHED, approved))
check("sources are kept once per address, no page text", len(res.get("sources") or []) == 2
      and all(set(s) == {"url", "title", "text"} for s in res["sources"]), res.get("sources"))
check("the local model wrote the answer at night", len(MODEL_CALLS) == 1 and (res.get("report") or {}).get("summary"))
check("a quote that is not in the results is dropped", len(res["report"]["findings"]) == 1
      and res["report"]["dropped"] == 1, res.get("report"))
check("the model was told the results, not memory or chat", "Acme 27" in MODEL_CALLS[0])

fresh()
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
ON._DEPS["plan"] = lambda w: P(w, provider="exa")
run_all()
res = our_jobs()[0].get("result") or {}
check("a provider changed since the card: nothing is sent", SEARCHED == [] and not res.get("ok")
      and "settings changed" in res.get("note", ""), res)

fresh()
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
ON._DEPS["lockdown"] = lambda: True
run_all()
res = our_jobs()[0].get("result") or {}
check("Lockdown at night: nothing searched", SEARCHED == [] and "Lockdown" in res.get("note", ""), res)

# ---- standby at night: search, but leave the model asleep until asked -------------
fresh(on_standby=lambda: True)
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
run_all()
res = our_jobs()[0].get("result") or {}
check("on Standby the searches run but no model is woken", res.get("ok") and res.get("report") is None
      and MODEL_CALLS == [], res)
sec = ON.briefing_section()
check("the morning briefing has an Overnight results part", sec and sec["title"] == "Overnight results"
      and sec["items"] == ["1. the best budget 4K monitors"], sec)
check("the briefing part names counts and questions, never the answer's words",
      "Acme" not in str(sec), sec)
said, outside = ON.found_words()
check("what did you find overnight lists it", "1. the best budget 4K monitors" in said and outside, said)
check("once listed it is not new in the next briefing", ON.briefing_section() is None)
said, outside = ON.read_words(1)
check("reading it writes the answer then, on the local model", len(MODEL_CALLS) == 1
      and "In short: The Acme 27" in said and outside, said)
check("the answer lists its sources and says no page was opened",
      "[1] Acme 27 review - https://a.example.org/acme" in said and "not the pages" in said, said)
ON.read_words(1)
check("a written answer is kept, not written twice", len(MODEL_CALLS) == 1)
check("a number that is not there is answered plainly", "no overnight result 4" in ON.read_words(4)[0])

fresh(model=lambda *a: (_ for _ in ()).throw(RuntimeError("no model")))
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
run_all()
said, _ = ON.read_words(1)
check("with no model the sources are still shown", "Here is what the searches found" in said
      and "https://b.example.net/picks" in said, said)

# ---- the chat door and the briefing ----------------------------------------------
import jarvis_quick as Q          # noqa: E402
import jarvis_briefing as B       # noqa: E402

fresh()
for text, name in (("tonight, research the best budget 4K monitors", "overnight"),
                   ("what's queued for tonight", "overnight_read"),
                   ("cancel tonight's job 1", "overnight"),
                   ("what did you find overnight", "overnight_read"),
                   ("read overnight result 1", "overnight_read")):
    got = Q.match(text)
    check(f"chat routes {text!r}", got is not None and got.name == name, got and got.name)
check("reading is read-only and queueing is not", "overnight_read" in Q.READ_ONLY_INTENTS
      and "overnight" not in Q.READ_ONLY_INTENTS)
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
run_all()
res = Q._run_overnight("overnight_read", {"act": {"do": "found"}})
check("an answer with results counts as having read outside text", res.read == ["web_search"] and res.private)
fresh()
ON.queue("the best budget 4K monitors", now=at(10), spawn=False)
run_all()
sec = B._overnight_section(time.time())
check("jarvis_briefing carries the part", sec and sec["key"] == "overnight" and sec["state"] == "ok", sec)

# ---- what the rest of the PC needs to know -----------------------------------------
src = (HERE / "jarvis_overnight.py").read_text(encoding="utf-8")
check("the module has no voice or push path", not any(w in src for w in ("BUS.publish", "speak(", "notify(")))
for toml in (HERE / "rebuilt" / "jarvis-framework.toml", REPO / "jarvis-backend" / "jarvis-framework.toml"):
    check(f"{toml.parent.name}: the card's tier line is ask",
          'overnight_research         = "ask"' in toml.read_text(encoding="utf-8"))
check("the published gate carries the card's risk row",
      '"overnight_research": ("no", "outbound",' in (REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8"))
check("the repair tool carries the same row to a live install",
      "OVERNIGHT_RISK" in (REPO / "tools" / "repair_live_backend_gaps.py").read_text(encoding="utf-8"))
check("the body is registered at start-up beside the watchers",
      "jarvis_overnight.register_job()" in (HERE / "jarvis_watch.py").read_text(encoding="utf-8"))

J.shutdown()
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + "; ".join(FAILED))
sys.exit(1 if FAILED else 0)
