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
check("defaults", H.settings({}) == {"max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4},
      H.settings({}))
got = H.settings({"helpers": {"max_helpers": 40, "helper_minutes": 0, "helper_rounds": "x"}})
check("numbers are kept inside their bounds", got == {"max_helpers": 5, "helper_minutes": 1,
                                                       "helper_rounds": 4}, got)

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
      H.card(five, CFG).index("only read") < 700, len(H.card(five, CFG)))

# ---- a helper's gate -----------------------------------------------------------------
asked = []


def real(action, detail, prompt):
    asked.append(action)
    return V(True, "approved on its own card")


def tiers(action):
    return {"github_inspect": "auto", "read_files_readonly": "auto", "calculator": "auto"}.get(action, "ask")


far = time.monotonic() + 600
g = H.helper_gate("github", deadline=far, stopped=lambda: False, real_gate=real, tier_of=tiers)
check("a card-free GitHub read runs", g("github_inspect").allowed is True and not asked)
for act in ("github_fix_and_push", "github_merge_pr", "send_email", "helpers_start", "search_the_web",
            "grant_web_search_conversation", "unclassified_tool"):
    v = g(act)
    check(f"a GitHub helper may not: {act}", v.allowed is False and "only reads" in v.reason and not asked)
w = H.helper_gate("web", deadline=far, stopped=lambda: False, real_gate=real, tier_of=tiers)
check("a web search goes to the REAL gate, so its own card shows", w("search_the_web").allowed and
      asked == ["search_the_web"], asked)
check("a page read goes to the REAL gate too", w("read_web_pages").allowed and asked[-1] == "read_web_pages")
check("a web helper may not ask for a standing web search yes", w("grant_web_search_conversation").allowed
      is False)
s = H.helper_gate("files", deadline=far, stopped=lambda: True, real_gate=real, tier_of=tiers)
check("a stopped helper's gate refuses even a card-free read", s("read_files_readonly").allowed is False)
late = H.helper_gate("files", deadline=time.monotonic() - 1, stopped=lambda: False, real_gate=real,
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
      seen["inside"] and seen["nested"] == "A helper cannot start helpers.", seen.get("nested"))
check("outside a helper, inside_helper is False", H.inside_helper() is False)
r = H.run_helper(1, 3, THREE[0], CFG, stopped=lambda: False,
                 turn=lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
check("a turn that raises is a failed helper, not a crash", r["state"] == "failed" and "RuntimeError" in r["note"])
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
check("the first answer says one card comes first", "ONE approval card" in said)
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
check("the answer is put together", ans.startswith("Helpers' answer:") and "2199" in ans, ans)
check("the answer says what each helper did", "What each helper did:" in ans and ans.count("finished") == 3)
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
      "You stopped the helpers" in ans and "skipped" in ans, ans)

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

# A web job marks the answer as outside text.
H._forget_for_tests()
WEB = [{"task": "Find what Hermes Agent's helpers can do", "kind": "web"},
       {"task": "Find what OpenClaw's helpers can do", "kind": "web"}]
H.chat_start("compare how Hermes and OpenClaw use helper agents", enabled_now=True, spawn=False, stopped="",
             cfg=CFG, model=model_split(WEB), gate=gate_yes,
             turn=lambda m, g, t, r: {"answer": "x (https://example.org)", "tools_ran": ["web_search"]},
             web_on=lambda: True)
check("a web job's answer counts as outside text", H.last_read_web() is True)
r = Q._run_helpers({"do": "show"})
check("showing it marks the turn as having read web pages", r.read == ["read_web_page"], r.read)
H._forget_for_tests()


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
          doc.get("helpers") == {"enabled": "on", "max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4},
          doc.get("helpers"))
    check(f"{toml.parent.name}: the module reads those numbers as shipped", H.enabled(doc) and
          H.settings(doc) == {"max_helpers": 3, "helper_minutes": 5, "helper_rounds": 4})
sys.path.insert(0, str(ROOT / "tools"))
import repair_live_backend_gaps as RP  # noqa: E402
check("the repair tool carries both rows to an older install",
      {"helpers-risk", "helpers-no-rule"} <= set(RP.REPAIRS)
      and all(r.filename == "jarvis_gate.py" for k, r in RP.REPAIRS.items() if k.startswith("helpers-")))
import jarvis_card_words as CW  # noqa: E402
check("the card has its own short title", CW.has_written_title("helpers_start"), CW.title_for("helpers_start"))
check("the card's short words say what it starts", "helpers" in CW.summary_for("helpers_start").lower(),
      CW.summary_for("helpers_start"))

# ---- the module's promises, read from the source -------------------------------------------
tree = ast.parse((HERE / "jarvis_helpers.py").read_text(encoding="utf-8"))
called = {n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "") for n in ast.walk(tree)
          if isinstance(n, ast.Call)}
check("it never writes a file", not ({"open", "write_text", "write_bytes", "mkdir"} & called), called)
check("it never reads memory, email or files itself",
      not ({"recall", "search_memory", "email_read", "read_text"} & called))
imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
            for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check("it never imports a cloud chatbot or a sender",
      not {m for m in imported if m and ("chatbot" in m or "email" in m or "messaging" in m or "cloud" in m)},
      imported)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
