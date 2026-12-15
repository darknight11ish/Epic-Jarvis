"""Deep research behind TWO approval cards (jarvis_deep_research), and its chat door.

    python3 test_deep_research.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_deep_research.py")
require_shipped("jarvis_quick.py")
import jarvis_deep_research as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class P:
    """A stand-in for jarvis_search.Plan."""
    def __init__(self, query, problem="", state=""):
        self.query, self.problem, self.state = query, problem, state
        self.provider, self.host = "duckduckgo", "html.duckduckgo.com"


def plan_ok(words):
    return P(words)


BODY = ("Heat pumps keep working in cold weather when they are rated for it. Cold climate models "
        "still heat a home well at minus fifteen degrees Celsius, according to the field tests. ") * 4
HTML = f"<html><head><title>Cold heat pumps</title></head><body><main><p>{BODY}</p></main></body></html>"


def getter(html=HTML, status=200):
    return lambda url: {"status": status, "content_type": "text/html; charset=utf-8", "body": html.encode()}


RESULTS = [{"title": "A", "url": "https://a.example.org/one", "snippet": "x"},
           {"title": "A2", "url": "https://a.example.org/two", "snippet": "x"},
           {"title": "A3", "url": "https://a.example.org/three", "snippet": "x"},
           {"title": "B", "url": "https://b.example.net/page", "snippet": "x"},
           {"title": "bad", "url": "http://plain.example.com/", "snippet": "x"},
           {"title": "pdf", "url": "https://c.example.com/file.pdf", "snippet": "x"}]


def search_ok(p):
    return {"ok": True, "results": list(RESULTS)}


def model_good(system, user, schema, n):
    if "queries" in schema.get("properties", {}):
        return {"queries": ["cold climate heat pump test", "heat pump minus fifteen"]}
    return {"summary": "Rated heat pumps work in the cold.",
            "findings": [{"point": "Cold climate models still heat well at -15 C.", "source": 1,
                          "quote": "still heat a home well at minus fifteen degrees Celsius"},
                         {"point": "Invented point.", "source": 2, "quote": "this sentence is not on any page at all"}],
            "gaps": ["The pages did not give running costs."]}


def run(gate, model=model_good, get=None, search=search_ok, plan=plan_ok):
    R._forget_for_tests()
    said = R.chat_start("do heat pumps work in cold weather", enabled_now=True, spawn=False, stopped="",
                        gate=gate, model=model, get=get or getter(), search=search, plan=plan, resolve=False)
    return said, R.chat_result()


# ---- the switch -------------------------------------------------------------
check("on when the line is missing", R.enabled({}) is True)
check("off when it says off", R.enabled({"deep_research": {"enabled": "off"}}) is False)
check("switched off says how to turn it on", "switched off" in R.chat_start("x y z", enabled_now=False))
check("Lockdown or a private chat stops it before anything",
      "Lockdown is on" in R.chat_start("heat pumps", enabled_now=True, stopped="Lockdown is on", spawn=False))

# ---- the cards ----------------------------------------------------------------
asked = []


def gate_yes(a, d, p):
    asked.append((a, d, p))
    return {"allowed": True}


said, rep = run(gate_yes)
check("the start words promise two cards and nothing before them",
      "Nothing is searched before you approve" in said and "second card" in said, said)
check("exactly two cards, search first then pages",
      [a for a, _, _ in asked] == ["deep_research_search", "deep_research_read"], [a for a, _, _ in asked])
check("card one prints every set of search words in full, with the question first",
      all(w in asked[0][2] for w in ("do heat pumps work in cold weather", "cold climate heat pump test",
                                      "heat pump minus fifteen")) and len(asked[0][1]["queries"]) == 3, asked[0][2])
check("card two lists every address in full, first", asked[1][2].startswith("Read 3 web page(s)")
      and all(u in asked[1][2] for u in asked[1][1]["urls"]), asked[1][2])
check("card two: https only, no file links, at most two per website",
      asked[1][1]["urls"] == ["https://a.example.org/one", "https://a.example.org/two", "https://b.example.net/page"],
      asked[1][1]["urls"])
check("both cards fit the gate's 500 characters with the important part first",
      len(asked[0][2][:500]) and "cold climate" in asked[0][2][:500] and "b.example.net" in asked[1][2][:500])

# ---- the report -----------------------------------------------------------------
check("the report has the checked point, its quote and its source number",
      "Cold climate models still heat well" in rep and "[1]" in rep and "minus fifteen degrees" in rep, rep)
check("an invented quote is dropped and counted", "Invented point" not in rep and "left out 1 point" in rep, rep)
check("the sources are listed with their addresses", "https://b.example.net/page" in rep and "Sources:" in rep)
check("what was not checked is said", "did not check who wrote" in rep and "running costs" in rep)
check("the summary is labelled as Atlas's own wording", "my own wording" in rep)


def model_lies(system, user, schema, n):
    if "queries" in schema.get("properties", {}):
        return {"queries": []}
    return {"summary": "Something made up.", "findings": [{"point": "x", "source": 1, "quote": "never said anywhere on it"}],
            "gaps": []}


_, rep = run(gate_yes, model=model_lies)
check("with no checked point there is no summary either", "Something made up" not in rep
      and "could not back up any point" in rep, rep)

# ---- saying no -----------------------------------------------------------------
asked.clear()
searched = []


def gate_no(a, d, p):
    asked.append(a)
    return {"allowed": False, "reason": "denied"}


_, rep = run(gate_no, search=lambda p: searched.append(p) or search_ok(p))
check("a no on card one searches nothing and raises no second card",
      asked == ["deep_research_search"] and not searched and "not approved" in rep, (asked, rep))

fetched, n = [], [0]


def gate_first_only(a, d, p):
    n[0] += 1
    return {"allowed": n[0] == 1}


_, rep = run(gate_first_only, get=lambda u: fetched.append(u) or getter()(u))
check("a no on card two reads no page", not fetched and "no page was read" in rep, rep)

_, rep = run(lambda a, d, p: 1 / 0)
check("a gate that cannot answer is a no", "could not answer" in rep, rep)

_, rep = run(gate_yes, plan=lambda w: P(w, "Web search is switched off", "turned_off"))
check("web search switched off: nothing searched and no card", "switched off" in rep, rep)

_, rep = run(gate_yes, get=getter(status=500))
check("no readable page: no report, said plainly", "None of the pages could be read" in rep, rep)

# ---- shapes and quotes -----------------------------------------------------------
for bad in ("http://x.example.com/", "https://user:pw@x.example.com/", "https://10.0.0.1/", "https://x.example.com:8080/",
            "https://xn--pple-43d.com/", "https://x.example.com/a.zip", ""):
    check(f"address refused: {bad!r}", R.address_problem(bad) != "")
kept, dropped = R.check_findings([{"point": "p", "source": 9, "quote": "still heat a home well"}], [{"text": BODY}])
check("a quote naming a page that does not exist is dropped", not kept and dropped == 1)
kept, _ = R.check_findings([{"point": "p", "source": 1, "quote": "STILL  heat a home well"}], [{"text": BODY}])
check("spacing and case do not matter for a real quote", len(kept) == 1)

# ---- the door, through the real matcher ---------------------------------------
def route(t):
    r = Q.match(t)
    return (r.name, (r.f or {}).get("do"), (r.f or {}).get("question")) if r else None


for t in ("deep research: do heat pumps work in cold weather", "Do a deep research on heat pumps in cold weather",
          "research heat pumps in cold weather in depth", "write me a research report on heat pumps"):
    got = route(t)
    check(f"start phrase reaches the door: {t!r}", got and got[:2] == ("deep_research", "start") and "heat pumps" in got[2], got)
for t in ("show the research report", "how is the research going?", "is my research ready"):
    got = route(t)
    check(f"show phrase reaches the door: {t!r}", got and got[:2] == ("deep_research", "show"), got)
for t in ("I'm doing research", "remind me to research heat pumps tomorrow", "research"):
    got = route(t)
    check(f"not ours: {t!r}", not got or got[0] != "deep_research", got)
check("deep research is not on a private chat's safe list (it goes out to the web)",
      "deep_research" not in getattr(Q, "_PRIVATE_SAFE_INTENTS", ()))

# ---- the module's promises, read from the source ---------------------------------
import ast  # noqa: E402
tree = ast.parse((HERE / "jarvis_deep_research.py").read_text(encoding="utf-8"))
called = {n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "") for n in ast.walk(tree)
          if isinstance(n, ast.Call)}
check("it never writes a file", not ({"open", "write_text", "write_bytes", "mkdir"} & called), called)
check("it never reads memory, email or files", not ({"recall", "search_memory", "email_read", "read_text"} & called))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
