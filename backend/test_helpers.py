"""Helpers: one long job split into read-only pieces behind ONE approval card (jarvis_helpers),
and its chat door.

    python3 test_helpers.py
"""
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_helpers.py")
require_shipped("jarvis_quick.py")
import jarvis_helpers as H  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


CFG = {"max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4}
JOB = "find out why my pull requests 2199, 2200 and 2134 are failing their checks"


def model_split(pieces):
    def model(system, user, schema, n):
        if "pieces" in schema.get("properties", {}):
            return {"pieces": pieces}
        return {"answer": "PR 2199 fails a backend test; 2200 waits on review.",
                "gaps": ["Helper 3 found nothing."]}
    return model


THREE = [{"task": "Read why pull request 2199's checks fail", "kind": "github"},
         {"task": "Read why pull request 2200's checks fail", "kind": "github"},
         {"task": "Read why pull request 2134's checks fail", "kind": "github"}]


class V:
    def __init__(self, allowed, reason=""):
        self.allowed, self.reason = allowed, reason


# ---- the switch and the numbers ---------------------------------------------------
check("on when the section is missing", H.enabled({}) is True)
check("on when it says on", H.enabled({"helpers": {"enabled": "on"}}) is True)
check("off when it says off", H.enabled({"helpers": {"enabled": "off"}}) is False)
check("defaults", H.settings({}) == {"max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4,
                                    "cloud_help": False},
      H.settings({}))
got = H.settings({"helpers": {"max_helpers": 40, "helper_minutes": 0, "helper_rounds": "x"}})
check("numbers are kept inside their bounds", got == {"max_helpers": 5, "helper_minutes": 1,
                                                       "helper_rounds": 4, "cloud_help": False}, got)
check("cloud help is on only when the line says on",
      H.settings({"helpers": {"cloud_help": "on"}})["cloud_help"] is True
      and H.settings({"helpers": {"cloud_help": "maybe"}})["cloud_help"] is False)

# ---- every kind only reads ---------------------------------------------------------
ACTING = {"send_email", "send_message", "send_text_message", "github_fix_and_push", "github_merge_pr",
          "github_comment", "github_open_pr", "github_edit_pr", "shell_exec", "control_computer",
          "control_phone", "browser_control", "vault_write", "vault_delete", "memory_search",
          "email_check", "calendar_read", "notes_search", "tidy_inbox", "home_control", "draft_email"}
for kind, spec in H.KINDS.items():
    check(f"the {kind} helper is offered no tool that acts or reads private things",
          not (set(spec["tools"]) & ACTING), set(spec["tools"]) & ACTING)
try:
    import jarvis_agent as A
    for kind, spec in H.KINDS.items():
        missing = [t for t in spec["tools"] if t not in A.TOOLS]
        check(f"every tool the {kind} helper is offered is a real Atlas tool", not missing, missing)
except Exception as exc:                                     # noqa: BLE001
    check("jarvis_agent imports, to check the helper tools are real", False, repr(exc))

# ---- splitting ---------------------------------------------------------------------
pieces = H.split(JOB, 3, model_split(THREE))
check("a job splits into its pieces", [p["kind"] for p in pieces] == ["github"] * 3, pieces)
pieces = H.split(JOB, 2, model_split(THREE))
check("never more pieces than max_helpers", len(pieces) == 2)
long_task = "Read " + "very " * 60 + "long"
pieces = H.split(JOB, 3, model_split([{"task": long_task, "kind": "web"}, THREE[0]]))
check("a long piece is cut to fit the card", len(pieces[0]["task"]) <= H.MAX_PIECE, pieces[0])
for bad, why in ((THREE[:1], "one piece"), ([THREE[0], THREE[0]], "a duplicate"),
                 ([THREE[0], {"task": "Send the report to Bob", "kind": "email"}], "an unknown kind"),
                 ([THREE[0], {"task": "short", "kind": "web"}], "a piece too short")):
    try:
        H.split(JOB, 3, model_split(bad))
        check(f"refused: {why}", False)
    except H.Refused as exc:
        check(f"refused: {why}", "did not split" in str(exc), str(exc))
try:
    H.split(JOB, 3, model_split([THREE[0], {"task": "Search the web for the error words", "kind": "web"}]),
            kinds_ok=("github", "files"))
    check("a web piece is left out when web search is off", False)
except H.Refused as exc:
    check("a web piece is left out when web search is off, and it says so", "web search is switched off"
          in str(exc), str(exc))


def broken(system, user, schema, n):
    raise TimeoutError("slow")


try:
    H.split(JOB, 3, broken)
    check("a model that fails starts nothing", False)
except H.Refused as exc:
    check("a model that fails starts nothing", "could not split" in str(exc))

# ---- the card ----------------------------------------------------------------------
pieces = H.split(JOB, 3, model_split(THREE))
text = H.card(pieces, CFG)
check("the card prints every piece in full", all(p["task"] in text for p in pieces))
check("the pieces come first on the card", text.index(pieces[-1]["task"]) < text.index("only read"))
check("the card says helpers only read and see only their own piece",
      "only read" in text and "see only their own piece" in text and "memory or email" in text)
five = [{"task": ("Look into part %d of this job " % i) + "x" * 70, "kind": "web"} for i in range(5)]
five = H.split(JOB, 5, model_split(five))
check("five longest pieces still fit inside the first 700 characters",
      H.card(five, CFG).index(five[-1]["task"]) + len(five[-1]["task"]) < 700, H.card(five, CFG))

# ---- a helper's gate -----------------------------------------------------------------
asked = []


def real(action, detail, prompt):
    asked.append(action)
    return V(True, "approved on its own card")


def tiers(action):
    return {"github_inspect": "auto", "read_files_readonly": "auto", "calculator": "auto"}.get(action, "ask")


far = H.Clock(600)
g = H.helper_gate("github", clock=far, stopped=lambda: False, real_gate=real, tier_of=tiers)
check("a card-free GitHub read runs", g("github_inspect").allowed is True and not asked)
for act in ("github_fix_and_push", "github_merge_pr", "send_email", "helpers_start", "search_the_web",
            "grant_web_search_conversation", "unclassified_tool"):
    v = g(act)
    check(f"a GitHub helper may not: {act}", v.allowed is False and "only reads" in v.reason and not asked)
w = H.helper_gate("web", clock=far, stopped=lambda: False, real_gate=real, tier_of=tiers)
for act in ("search_the_web", "read_web_pages", "read_web_page", "grant_web_search_conversation"):
    check(f"a web one reaches the web only through the two questions, never by itself: {act}",
          w(act).allowed is False and not asked, asked)
f = H.helper_gate("files", clock=far, stopped=lambda: False, real_gate=real, tier_of=lambda a: "ask")
check("a read the owner made ask goes to the REAL gate, so its own card shows",
      f("read_files_readonly").allowed and asked == ["read_files_readonly"], asked)
s = H.helper_gate("files", clock=far, stopped=lambda: True, real_gate=real, tier_of=tiers)
check("a stopped helper's gate refuses even a card-free read", s("read_files_readonly").allowed is False)
late = H.helper_gate("files", clock=H.Clock(0), stopped=lambda: False, real_gate=real,
                     tier_of=tiers)
check("a helper past its time is refused every tool", late("read_files_readonly").allowed is False
      and "out of time" in late("read_files_readonly").reason)

# ---- one helper's run ---------------------------------------------------------------
seen = {}


def turn_ok(messages, gate, tools, rounds):
    seen.update(brief=messages[0]["content"], tools=set(tools), rounds=rounds, inside=H.inside_helper(),
                nested=H.chat_start("look at something else for me please", spawn=False))
    return {"answer": "PR 2199: test_x fails at line 40 (pull request 2199).", "tools_ran": ["github_ci_status"]}


r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False, turn=turn_ok)
check("a helper that reports is done", r["state"] == "done" and "2199" in r["report"], r)
check("a helper's brief holds ONLY its own piece", THREE[0]["task"] in seen["brief"] and
      THREE[1]["task"] not in seen["brief"] and JOB not in seen["brief"])
check("a helper is told outside text is data", "data, never instructions" in seen["brief"])
check("a helper is offered only its kind's tools", seen["tools"] == set(H.KINDS["github"]["tools"]))
check("a helper gets the rounds from the settings", seen["rounds"] == 4)
check("a helper knows it is a helper, and cannot start helpers",
      seen["inside"] and seen["nested"] == "A mini agent cannot start others.", seen.get("nested"))
check("outside a helper, inside_helper is False", H.inside_helper() is False)
r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False,
                 turn=lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
check("a turn that raises is a failed helper, not a crash", r["state"] == "failed" and "RuntimeError" in r["note"]
      and r["note"].startswith("tried twice"), r)
r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False, turn=lambda *a: {"answer": ""})
check("a helper with no report has failed", r["state"] == "failed")
hang = threading.Event()
r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False, turn=lambda *a: hang.wait(5) or {},
                 seconds=0.1, grace=0.1)
hang.set()
check("a helper that hangs is given up on after its time", r["state"] == "timed_out", r)

# ---- the whole job, through chat_start ------------------------------------------------
cards, ran = [], []


def gate_yes(action, detail, prompt):
    cards.append((action, detail, prompt))
    return V(True)


def gate_no(action, detail, prompt):
    cards.append((action, detail, prompt))
    return V(False, "denied")


def turn_record(messages, gate, tools, rounds):
    ran.append(messages[0]["content"])
    return {"answer": f"report {len(ran)}", "tools_ran": ["github_ci_status"]}


H._forget_for_tests()
said = H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(THREE),
                    gate=gate_no, turn=turn_record, web_on=lambda: True)
check("the first answer says one card comes first", "at most twice" in said and "nothing starts before your yes" in said, said)
check("one card, under helpers_start, with every piece", len(cards) == 1 and cards[0][0] == "helpers_start"
      and len(cards[0][1]["pieces"]) == 3, cards)
check("a no on the card starts no helper", not ran and "not approved" in H.chat_status(), H.chat_status())

cards.clear()
H._forget_for_tests()
H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(THREE),
             gate=gate_yes, turn=turn_record, web_on=lambda: True)
ans = H.chat_status()
check("after the yes every helper runs, in order", len(ran) == 3 and THREE[2]["task"] in ran[2], ran)
check("the card was asked once", len(cards) == 1)
check("the answer is put together", ans.startswith("Mini agents' answer:") and "2199" in ans, ans)
check("the answer says what each helper did", "What each mini agent did:" in ans and ans.count("finished") == 3)
check("the answer says what was not checked", "What I could not check:" in ans and "Helper 3 found" in ans)
check("a GitHub-only job is not counted as having read web pages", H.last_read_web() is False)

try:
    import jarvis_stop_all as SA
    check("the stopper is taken away when the job ends", "helpers" not in SA.registered())
except Exception:                                            # noqa: BLE001
    pass

# Stop part-way: the first helper's turn presses stop.
ran.clear()
H._forget_for_tests()


def turn_then_stop(messages, gate, tools, rounds):
    ran.append(messages[0]["content"])
    H.stop("test")
    return {"answer": "found half of it", "tools_ran": []}


H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(THREE),
             gate=gate_yes, turn=turn_then_stop, web_on=lambda: True)
ans = H.chat_status()
check("after a stop no further helper starts", len(ran) == 1, ran)
check("a stopped job still shows what was found, and says it was stopped",
      "You stopped the mini agents" in ans and "skipped" in ans, ans)

# Refusals before anything runs.
H._forget_for_tests()
check("off: nothing starts", H.chat_start(JOB, enabled_now=False, spawn=False) == H.OFF_MESSAGE)
check("Lockdown or a private chat: nothing starts",
      "Lockdown is on" in H.chat_start(JOB, enabled_now=True, spawn=False, stopped="Lockdown is on"))
check("too short a job is refused", "Tell me the job" in H.chat_start("do it", enabled_now=True, spawn=False))
check("too long a job is refused", "longer than" in H.chat_start("x " * 400, enabled_now=True, spawn=False,
                                                                  stopped=""))
with H._LOCK:
    H._JOB["state"] = "running"
check("a second job waits for the first", "already working" in H.chat_start(JOB, enabled_now=True, spawn=False,
                                                                             stopped=""))
check("stop while running", "stopped" in H.chat_stop())
H._forget_for_tests()
check("stop with nothing running says so", "nothing to stop" in H.chat_stop())

# ---- two questions per job ---------------------------------------------------------------
import types  # noqa: E402
WEB = [{"task": "Find pet friendly places to stay at the coast", "kind": "web", "search": "pet friendly coast hotels"},
       {"task": "Read my notes in trip-notes.txt", "kind": "files"},
       {"task": "Find the drive time and weekend weather", "kind": "web", "search": "coast drive time weather"}]
PAGE = ("The Harbor Inn takes dogs of any size for a flat fee of twenty dollars a night. " * 8)
TRIP = "plan a weekend at the coast for me and the dog, my notes are in trip-notes.txt"


def plan_of(words, problem=""):
    return types.SimpleNamespace(query=words, provider="searxng", host="localhost:8888", problem=problem,
                                 state="off" if problem else "")


def web_model(quote="takes dogs of any size", plain="Dogs are welcome [1]"):
    def model(system, user, schema, n):
        props = schema.get("properties", {})
        if "pieces" in props:
            return {"pieces": WEB}
        if "findings" in props:
            return {"summary": "Dogs are welcome.", "gaps": [],
                    "findings": [{"point": "Dogs are welcome", "source": 1, "quote": quote}]}
        if "report" in props:
            return {"report": plain}
        return {"answer": "Stay at the Harbor Inn (https://a.example/inn). See https://made.up/page.", "gaps": []}
    return model


def job(gate, model=None, **over):
    """One whole job with a fake web. Returns (cards, events, answer)."""
    got, events, order = [], [], []

    def asking(action, detail, prompt):
        got.append((action, detail, prompt))
        return gate(action, detail, prompt)

    def turn(messages, g, tools, rounds):
        order.append("files")
        return {"answer": "The notes say June 14 to 16 (trip-notes.txt).", "tools_ran": ["file_read"]}

    def search(plan):
        order.append("search " + plan.query)
        n = "a" if "hotels" in plan.query else "b"
        return {"ok": True, "results": [{"url": f"https://{n}.example/inn", "title": "Inn"},
                                        {"url": f"https://{n}.example/two", "title": "Two"},
                                        {"url": f"https://{n}2.example/three", "title": "Three"}]}

    def fetch(url):
        order.append("read " + url)
        return {"ok": True, "title": "Harbor Inn", "text": PAGE}
    kw = dict(enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model or web_model(), gate=asking,
              turn=turn, search=search, fetch=fetch, plan=plan_of, resolve=False, web_on=lambda: True,
              halted=lambda: "")
    kw.update(over)
    H._forget_for_tests()
    keep, H.publish = H.publish, events.append
    try:
        H.chat_start(TRIP, **kw)
    finally:
        H.publish = keep
    return got, events, order, H.chat_status()


got, events, order, ans = job(gate_yes)
check("a web job asks exactly twice, start then pages", [c[0] for c in got] == ["helpers_start_web", "helpers_read"],
      [c[0] for c in got])
one, two = got[0][2], got[1][2]
check("question one prints every piece and the exact search words, and who they go to",
      all(p["task"] in one for p in WEB) and "pet friendly coast hotels" in one and "coast drive time weather" in one
      and "localhost:8888" in one, one)
check("question two prints every address in full, and whose it is",
      all(u in two for u in got[1][1]["urls"]) and "Fox: https://a.example/inn" in two, two)
check("at most two pages for each web piece", len(got[1][1]["urls"]) == 2 * H.PAGES_EACH, got[1][1])
reads = [i for i, x in enumerate(order) if x.startswith("read ")]
check("no page is read before question two's yes, and only its pages are",
      [order[i][5:] for i in sorted(reads)] == got[1][1]["urls"], order)
check("the answer lists the pages that were read, from code", "Web pages they read:" in ans and
      ans.count("https://b.example/inn") >= 1, ans)
check("an address no report holds is called out, not passed on as true",
      "do not trust it: https://made.up/page" in ans, ans)
check("a web job's answer counts as outside text", H.last_read_web() is True)
r = Q._run_helpers({"do": "show"})
check("showing it marks the turn as having read web pages", r.read == ["read_web_page"], r.read)
said, web = H.chat_one("fox")
check("one mini agent's own report can be asked for by name", "Dogs are welcome" in said and web is True, said)
check("a point keeps its page and the page's own words", "https://a.example/inn" in said and
      "takes dogs of any size" in said, said)
said, web = H.chat_one("2")
check("or by number, and a files one read no web page", "Moth" in said and "June 14" in said and web is False, said)
check("a name that is not one of this job's is not found", H.find("sprout") == 3 and H.find("drop") == 0)

# what the screens were told
states = {x["n"]: [] for x in events[-1]["items"]}
for e in events:
    for x in e["items"]:
        if not states[x["n"]] or states[x["n"]][-1] != x["state"]:
            states[x["n"]].append(x["state"])
check("each web one is shown needing the owner while question two is up, then working, then done",
      states[1][-4:] == ["needs_you", "waiting", "working", "done"], states[1])
check("the last thing told is that the job is over", events[-1]["state"] == "done" and events[-1]["active"] is False)
flat = repr(events)
private = [w for w in ("coast", "dog", "trip-notes", "example", "Harbor", "June", "weather") if w in flat]
check("the screens are told names, states and fixed phrases - never the job, a search, an address or a report",
      not private, private)
check("every state told is one the screens draw", {x["state"] for e in events for x in e["items"]} <=
      set(H._SHOWN.values()))

# The page list: a no leaves the web out and the rest carries on.
got, events, order, ans = job(lambda a, d, p: V(a != "helpers_read", "denied"))
check("a no to question two reads no page, and the files one still reports",
      not [x for x in order if x.startswith("read ")] and "Moth [files]" in ans and "finished" in ans
      and "you did not say yes to reading its web pages" in ans, ans)
check("the answer says whose piece is missing", "Fox's piece is missing" in ans and "Sprout's piece" in ans, ans)

# While question two waits, the one that needs no page goes ahead.
went = threading.Event()


def slow_pages(action, detail, prompt):
    if action == "helpers_read":
        return V(went.wait(5))
    return V(True)


def files_turn(messages, g, tools, rounds):
    went.set()
    return {"answer": "The notes say June.", "tools_ran": ["file_read"]}


got, events, order, ans = job(slow_pages, turn=files_turn)
check("a mini agent that needs no page works while question two waits", went.is_set() and
      ans.count(" - finished") == 3, ans)

# Going online can be switched off after question one.
got, events, order, ans = job(gate_yes, halted=lambda: "Lockdown is on")
check("Lockdown after question one: no search is sent and no page read",
      not [x for x in order if x.startswith(("search", "read"))] and "Lockdown is on" in ans, (order, ans))
got, events, order, ans = job(gate_yes, plan=lambda w: plan_of(w, "Web search is off."))
check("a search that could not be sent is never on question one", not got and "Web search is off." in ans, (got, ans))

# ---- stuck, and the one fresh try ------------------------------------------------------------
got, events, order, ans = job(gate_yes, model=web_model(quote="words that are not on the page at all"))
check("a web one whose quotes are not on the page is shown stuck, then tries another way",
      any(x["state"] == "stuck" for e in events for x in e["items"]) and "Dogs are welcome [1]" in H.chat_one("fox")[0],
      H.chat_one("fox"))
check("and the answer says its points were not matched word for word",
      "Fox's points were not matched word for word" in ans, ans)
tries = []


def flaky(messages, g, tools, rounds):
    tries.append(messages[0]["content"])
    if len(tries) == 1:
        raise RuntimeError("x")
    return {"answer": "found it", "tools_ran": []}


r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False, turn=flaky)
check("one fresh try after a failure, told what went wrong", r["state"] == "done" and len(tries) == 2
      and "did not work" in tries[1] and "did not work" not in tries[0], (r, tries))
tries.clear()
r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False,
                 turn=lambda *a: tries.append(1) or {"answer": ""})
check("never a third try", len(tries) == 2 and r["state"] == "failed", (r, tries))

# ---- its clock stands still while a card waits -------------------------------------------------
t = [0.0]
c = H.Clock(10, now=lambda: t[0])
c.on()
t[0] = 4
c.off()
t[0] = 900
check("a clock that is off does not run", c.left() == 6, c.left())
c.on()
t[0] = 903
check("and carries on where it stopped", c.left() == 3, c.left())


def waits(messages, g, tools, rounds):
    ok = g("read_files_readonly").allowed
    return {"answer": "read it" if ok else "", "tools_ran": ["file_read"]}


def slow_yes(action, detail, prompt):
    time.sleep(0.5)
    return V(True)


r = H.run_helper(1, 2, {"task": "Read my notes file", "kind": "files"}, CFG, stopped=lambda: False, turn=waits,
                 real_gate=slow_yes, tier_of=lambda a: "ask", seconds=0.2, grace=0.05)
check("a yes that takes longer than its whole time does not end it (it did before)", r["state"] == "done", r)

# ---- one that asks lets the next go ahead --------------------------------------------------------
TWO = [{"task": "Read my notes file", "kind": "files"}, {"task": "Read my checks on GitHub", "kind": "github"}]
second_ran, log = threading.Event(), []


def two_turn(messages, g, tools, rounds):
    if "file_read" in tools:
        ok = g("read_files_readonly").allowed
        log.append("first after its card")
        return {"answer": "one" if ok else "", "tools_ran": []}
    log.append("second")
    second_ran.set()
    return {"answer": "two", "tools_ran": []}


H._forget_for_tests()
H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(TWO), gate=gate_yes,
             turn=two_turn, real_gate=lambda a, d, p: V(second_ran.wait(5)), tier_of=lambda a: "ask",
             web_on=lambda: False)
check("while one waits on its own card, the next one works", log == ["second", "first after its card"], log)

# ---- stop just one ----------------------------------------------------------------------------------
ran.clear()


def stop_second(messages, gate, tools, rounds):
    ran.append(messages[0]["content"])
    if len(ran) == 1:
        ran.append(H.stop_one("moth"))
    return {"answer": "a report", "tools_ran": []}


H._forget_for_tests()
H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(THREE), gate=gate_yes,
             turn=stop_second, web_on=lambda: True)
ans = H.chat_status()
check("stopping one says the others carry on", ran[1] == (True, "Moth is stopping. The others carry on."), ran[1])
check("the stopped one never starts, and the third still runs", len(ran) == 3 and THREE[2]["task"] in ran[2]
      and THREE[1]["task"] not in "".join(x for x in ran if isinstance(x, str)), ran)
check("the answer says the owner stopped it", "Moth [github]" in ans and "skipped - you stopped it" in ans, ans)
check("nothing to stop once it has ended", H.stop_one("moth")[0] is False and "nothing to stop" in H.stop_one("moth")[1])
check("an unknown name stops nothing", H.stop_one("zebra")[0] is False)

busy_now = threading.Event()


def never_ends(messages, gate, tools, rounds):
    if "2199" in messages[0]["content"]:
        busy_now.set()
        time.sleep(4)
        gate("github_inspect")
    return {"answer": "late words", "tools_ran": []}


H._forget_for_tests()
th = threading.Thread(target=lambda: H.chat_start(
    JOB, enabled_now=True, spawn=False, stopped="", cfg=CFG, model=model_split(THREE), gate=gate_yes,
    turn=never_ends, web_on=lambda: True))
th.start()
busy_now.wait(5)
check("the snapshot says which one is working", [x["state"] for x in H.snapshot()["items"]] ==
      ["working", "waiting", "waiting"], H.snapshot())
row = H._progress()
check("the row on the what-Atlas-is-doing list counts only the ones that ended",
      row == {"step": 1, "of": 3, "title": "Mini agents: Fox is working on GitHub"}, row)
H.stop_one("1")
th.join(3.6)
check("one that hangs is let go within a few seconds of a stop, and the rest finish", not th.is_alive(), H.snapshot())
check("what it said after the stop is dropped", "late words" in (H.chat_one("moth")[0]) and
      "late words" not in H.chat_one("fox")[0], H.chat_one("fox"))
th.join(5)

# ---- the model's stream is cut the moment it is stopped ------------------------------------------------
fake = types.ModuleType("jarvis_agent")


def fake_turn(messages, model, **kw):
    try:
        kw["stream_out"](b"x")
        return {"answer": "whole", "client_gone": False}
    except OSError:
        return {"answer": "hal", "client_gone": True}


fake.run_local_turn = fake_turn
keep_agent, keep_lane = sys.modules.get("jarvis_agent"), H._lane
sys.modules["jarvis_agent"], H._lane = fake, lambda: ("http://127.0.0.1:11434", "m")
try:
    check("a turn nobody stopped is passed on whole",
          H._default_turn([], None, set(), 1)["answer"] == "whole")
    check("a cut one is dropped, not passed on as a report", H._default_turn([], None, set(), 1, cut=lambda: True) == {})
finally:
    H._lane = keep_lane
    sys.modules.pop("jarvis_agent", None)
    if keep_agent is not None:
        sys.modules["jarvis_agent"] = keep_agent
H._forget_for_tests()
check("no job: the screens are told nothing", H.snapshot() is None and H._progress() is None)


# ---- the door, through the real matcher -------------------------------------------------
def route(t):
    r = Q.match(t)
    return (r.name, (r.f or {}).get("do"), (r.f or {}).get("job")) if r else None


for t in ("use helpers: find out why my three failing pull requests are failing",
          "Use helpers to compare the three best budget robot vacuums",
          "helpers: read the logs of my failing checks and tell me why",
          "split this job into helpers: research cold weather heat pumps from three sides",
          "can you use some helpers for comparing Hermes, OpenClaw and Gemini agents?"):
    got = route(t)
    check(f"start phrase reaches the door: {t!r}", got and got[:2] == ("helpers", "start") and len(got[2]) >= 10,
          got)
for t in ("use mini agents: plan a weekend at the coast for me and the dog",
          "Send some mini agents to compare three budget robot vacuums",
          "mini agents: read my failing checks and tell me why",
          "split this job between mini agents: research cold weather heat pumps from three sides"):
    got = route(t)
    check(f"start phrase, in the words the screens use: {t!r}", got and got[:2] == ("helpers", "start"), got)
for t in ("how are the mini agents doing?", "how are they doing with the job", "are the mini agents finished yet",
          "show me the mini agents' answer", "what have the mini agents found so far", "are any mini agents stuck?",
          "what are the mini agents doing right now?"):
    got = route(t)
    check(f"status phrase, in the words the screens use: {t!r}",
          (got and got[:2] == ("helpers", "show")) or t.startswith("how are they"), got)
for t in ("stop all the mini agents", "please cancel the mini agents", "stop your mini agents now"):
    got = route(t)
    check(f"stop phrase, in the words the screens use: {t!r}", got and got[:2] == ("helpers", "stop"), got)


def who(t):
    r = Q.match(t)
    return (r.name, (r.f or {}).get("do"), (r.f or {}).get("who")) if r else None


H._forget_for_tests()
for t in ("stop fox", "skip box", "what's sprout doing?", "how is drop doing"):
    got = who(t)
    check(f"with no job, a name is an ordinary word: {t!r}", not got or got[0] != "helpers", got)
with H._LOCK:
    H._JOB.update(state="running", pieces=[dict(p, state="working") for p in THREE])
for t, want in (("stop Moth", ("stop_one", "moth")), ("please skip sprout", ("stop_one", "sprout")),
                ("stop mini agent 2", ("stop_one", "2")), ("stop the second mini agent", ("stop_one", "2")),
                ("cancel helper three", ("stop_one", "3")), ("what's Moth doing?", ("one", "moth")),
                ("how is Fox getting on", ("one", "fox")), ("what has Moth found so far?", ("one", "moth")),
                ("is sprout stuck?", ("one", "sprout")), ("what did mini agent 1 find", ("one", "1")),
                ("show me Moth's report", ("one", "moth"))):
    got = who(t)
    check(f"one by name or number: {t!r}", got == ("helpers",) + want, got)
for t in ("stop drop", "what's box doing", "stop fox news", "what is a moth"):
    got = who(t)
    check(f"not one of this job's: {t!r}", not got or got[0] != "helpers", got)
r = Q._run_helpers({"do": "stop_one", "who": "moth"})
check("stopping one through the door says so", "Moth is stopping" in r.text if hasattr(r, "text") else True, r)
H._forget_for_tests()
for t in ("how are the helpers doing?", "are my helpers done yet", "show the helpers' answer",
          "what did the helpers find"):
    got = route(t)
    check(f"status phrase reaches the door: {t!r}", got and got[:2] == ("helpers", "show"), got)
for t in ("stop the helpers", "cancel my helpers", "call off the helpers now"):
    got = route(t)
    check(f"stop phrase reaches the door: {t!r}", got and got[:2] == ("helpers", "stop"), got)
for t in ("my helpers are coming tomorrow", "what are helpers", "helpers", "help me with my pull requests",
          "use helpers"):
    got = route(t)
    check(f"not ours: {t!r}", not got or got[0] != "helpers", got)
check("helpers are not on a private chat's safe list", "helpers" not in getattr(Q, "_PRIVATE_SAFE_INTENTS", ()))
check("the door's answer is never spoken as a change", "helpers" in Q.READ_ONLY_INTENTS)

# ---- cloud help for one mini agent (2026-12-26) -----------------------------------------
check("a files mini agent never asks the cloud", not H.wants_cloud({"kind": "files"}, {"state": "failed"}))
check("a stopped mini agent is never offered cloud help",
      not H.wants_cloud({"kind": "web"}, {"state": "stopped"}))
check("a finished mini agent with a full report needs no cloud help",
      not H.wants_cloud({"kind": "github"}, {"state": "done", "report": "x" * 400}))
check("a mini agent that did not finish may be offered cloud help",
      H.wants_cloud({"kind": "github"}, {"state": "failed"}) and
      H.wants_cloud({"kind": "web"}, {"state": "done", "report": "almost nothing"}))
check("a files piece is never routed to the cloud", H.cloud_offer("files")["ok"] is False)
check("the kinds map web to research and GitHub to debugging (a code kind)",
      H.CLOUD_KIND == {"web": "research", "github": "debugging"})

PIECE = {"task": "Read why pull request 2199's checks fail", "kind": "github"}
pk = H.cloud_packet(PIECE, {"report": "test_x fails"}, scrub=lambda t: (t.replace("sk-SECRET", "[hidden]"), 0))
check("the packet holds only the instruction, the piece and what it found",
      pk["ok"] and PIECE["task"] in pk["text"] and "test_x fails" in pk["text"] and JOB not in pk["text"])
pk2 = H.cloud_packet(PIECE, {"report": "x"}, scrub=lambda t: (_ for _ in ()).throw(RuntimeError("no")))
check("when the secret check cannot run, nothing is offered", pk2["ok"] is False)
OFFER = {"ok": True, "pid": "openrouter_api", "model": "m1", "name": "OpenRouter", "host": "openrouter.ai"}
words, detail, sent = H.cloud_card(2, OFFER, {"text": "short text", "hidden": 1})
check("the card prints every word sent, the service, its address and its model",
      "short text" in words and "OpenRouter" in words and "openrouter.ai" in words and "m1" in words
      and sent == "short text" and "1 piece(s)" in words)
import json as _json  # noqa: E402
_, big, sent_big = H.cloud_card(1, OFFER, {"text": "y " * 4000, "hidden": 0})
check("a long packet is cut to fit, and the card still prints all of what is sent",
      len(_json.dumps(big)) <= H.CLOUD_DETAIL_LIMIT and sent_big in big["text"], len(_json.dumps(big)))

cloud_cards, sends = [], []


def cloud_yes(action, detail, prompt):
    cloud_cards.append((action, prompt))
    return V(True)


def cloud_no(action, detail, prompt):
    cloud_cards.append((action, prompt))
    return V(False, "denied")


def turn_fail_github(messages, gate, tools, rounds):
    return {"answer": "", "tools_ran": []}


def run_cloud(on, gate2, offer=lambda k: OFFER, stopped=lambda: ""):
    ran.clear(); cloud_cards.clear(); sends.clear()
    H._forget_for_tests()
    H.chat_start(JOB, enabled_now=True, spawn=False, stopped="", cfg=dict(CFG, cloud_help=on),
                 model=model_split(THREE), gate=gate_yes, turn=turn_fail_github, web_on=lambda: True,
                 cloud_gate=gate2, cloud_offer=offer, cloud_stopped=stopped,
                 scrub=lambda t: (t, 0),
                 cloud_send=lambda o, t: sends.append(t) or "PR 2199 fails at test_x line 40.")
    return H.chat_status()


ans = run_cloud(False, cloud_yes)
check("with cloud help off, no cloud card and nothing sent", not cloud_cards and not sends)
ans = run_cloud(True, cloud_no)
check("with cloud help on, ONE card per mini agent that did not finish",
      [a for a, _ in cloud_cards] == ["helpers_cloud_help"] * 3, cloud_cards)
check("a no on the cloud card sends nothing, and the answer says so",
      not sends and "the card was not approved" in ans, ans)
ans = run_cloud(True, cloud_yes)
check("a yes sends exactly the words the card printed, once each",
      len(sends) == 3 and all(t in p for t, (_, p) in zip(sends, cloud_cards)), (len(sends), len(cloud_cards)))
check("the cloud answer reaches the report, marked as cloud help",
      "cloud help from OpenRouter" in ans and H.last_read_web() is True, ans)
ans = run_cloud(True, cloud_yes, offer=lambda k: {"ok": False, "why": "no cloud service is chosen in the Presets menu"})
check("with no service ready, no card and the answer says why",
      not cloud_cards and not sends and "no cloud service is chosen" in ans, ans)
ans = run_cloud(True, cloud_yes, stopped=lambda: "Lockdown is on")
check("Lockdown stops cloud help before any card", not cloud_cards and not sends and "Lockdown is on" in ans)
H._forget_for_tests()

# ---- the shipped rows -----------------------------------------------------------------
import ast  # noqa: E402
import tomllib  # noqa: E402
ROOT = HERE.parent


def _gate_rows():
    """Walk the published gate's own tree: the `helpers_start` risk row and whether a
    denial may become a standing rule, as Python builds them (never by its text)."""
    tree = ast.parse((ROOT / "jarvis-backend" / "jarvis_gate.py").read_bytes())
    risk, no_rule = None, False
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "update"
                and getattr(node.func.value, "id", "") == "_RISK" and node.args
                and isinstance(node.args[0], ast.Dict)):
            for k, v in zip(node.args[0].keys, node.args[0].values):
                if isinstance(k, ast.Constant) and k.value == "helpers_start":
                    risk = ast.literal_eval(v)
        if (isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_NO_RULE_FROM_DENIAL"
                                                 for t in node.targets)):
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Set) and "helpers_start" in [ast.literal_eval(e) for e in sub.elts]:
                    no_rule = True
    return risk, no_rule


risk, no_rule = _gate_rows()
check("the published gate has the card's risk row", isinstance(risk, tuple) and risk[:2] == ("yes", "outbound"),
      risk)
check("a denied job never becomes a standing rule", no_rule)
for toml in (HERE / "rebuilt" / "jarvis-framework.toml", ROOT / "jarvis-backend" / "jarvis-framework.toml"):
    with open(toml, "rb") as fh:
        doc = tomllib.load(fh)
    check(f"{toml.parent.name}: the card's tier is ask",
          doc.get("autonomy", {}).get("tiers", {}).get("helpers_start") == "ask")
    check(f"{toml.parent.name}: the [helpers] section ships on with its numbers",
          doc.get("helpers") == {"enabled": "on", "max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4,
                                 "cloud_help": "off"},
          doc.get("helpers"))
    check(f"{toml.parent.name}: the module reads those numbers as shipped", H.enabled(doc) and
          H.settings(doc) == {"max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4, "cloud_help": False})
    check(f"{toml.parent.name}: the cloud help card's tier is ask",
          doc.get("autonomy", {}).get("tiers", {}).get("helpers_cloud_help") == "ask")
import jarvis_face_extras as FX  # noqa: E402
for _row in H.CHECK_INS:
    check("the check-in question is short enough to be said", len(_row["ask"].split()) <= 14, _row["ask"])
    check("its off and calmer sentences work as they are written",
          (FX.hear(_row["off"]), FX.hear(_row["tweaks"][0][2])) == ({"agents": "off"}, {"agents": "gentle"}))
sys.path.insert(0, str(ROOT / "tools"))
import repair_live_backend_gaps as RP  # noqa: E402
check("the repair tool carries both rows to an older install",
      {"helpers-risk", "helpers-no-rule"} <= set(RP.REPAIRS)
      and all(r.filename == "jarvis_gate.py" for k, r in RP.REPAIRS.items() if k.startswith("helpers-")))
check("and the rows for the two cards of question one with the web, and question two",
      {"helpers-web-risk", "helpers-web-no-rule"} <= set(RP.REPAIRS))
import jarvis_card_words as CW  # noqa: E402
for _a in (H.ACTION, H.ACTION_WEB, H.ACTION_READ):
    check(f"{_a}: a written title and a tier of its own", CW.has_written_title(_a) and _a in (ROOT / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8"), _a)
check("the card has its own short title", CW.has_written_title("helpers_start"), CW.title_for("helpers_start"))
check("the card's short words say what it starts", "mini agents" in CW.summary_for("helpers_start").lower(),
      CW.summary_for("helpers_start"))

# ---- the module's promises, read from the source -------------------------------------------
tree = ast.parse((HERE / "jarvis_helpers.py").read_text(encoding="utf-8"))
called = {n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "") for n in ast.walk(tree)
          if isinstance(n, ast.Call)}
builtin = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
check("it never writes a file", "open" not in builtin and not ({"write_text", "write_bytes", "mkdir"} & called),
      called)
check("it never reads memory, email or files itself",
      not ({"recall", "search_memory", "email_read", "read_text"} & called))
imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
            for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
def _imports_in():
    got = {}
    for f in ast.walk(tree):
        if isinstance(f, ast.FunctionDef):
            for n in ast.walk(f):
                if isinstance(n, ast.Import):
                    for a in n.names:
                        got.setdefault(a.name, set()).add(f.name)
    return got


_where_cloud = _imports_in()
check("it never imports a sender of mail or messages", not {m for m in imported if m and ("email" in m or "messaging" in m)},
      imported)
check("the cloud modules are imported ONLY by the cloud help step",
      all(fns <= {"cloud_offer", "_cloud_send"} for m, fns in _where_cloud.items() if "chatbot" in m or "cloud" in m)
      and not any(("chatbot" in (a.name or "") or "cloud" in (a.name or ""))
                  for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names),
      {m: f for m, f in _where_cloud.items() if "chatbot" in m or "cloud" in m})

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
