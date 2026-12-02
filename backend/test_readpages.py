"""test_readpages.py - "read these few pages" (jarvis_readpages.py): up to
THREE addresses behind ONE approval card (the owner's ruling of 2026-12-02).

    python3 backend/test_readpages.py

Standard library only; NO test here may touch the real network. Every fetch is
injected and the private-address lookup is replaced where a check needs it.

What it proves:

 1. At most 3 addresses are kept, one per website first, in the order given;
    the number left out is counted, never hidden.
 2. A bad shape or a private address refuses the whole set with NO card.
 3. The card lists EVERY kept address in full, says they came from a search,
    says only addresses are sent, that each site sees this PC, that the words
    are outside text, that it is not an approve-all, and what a "no" costs.
 4. The run fetches exactly the addresses the card showed - nothing else - and
    one failing page does not lose the others.
 5. The module imports only the standard library and modules this repository
    already ships.
"""
from __future__ import annotations

import ast
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_readpages.py", "jarvis_readpage.py", "jarvis_local_http.py",
                "jarvis_agent.py", "jarvis_asks_first.py", "jarvis_card_words.py")
REPO = HERE.parent
import jarvis_agent as AG  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_local_http as LH  # noqa: E402
import jarvis_readpage as RP  # noqa: E402
import jarvis_readpages as RPS  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


HTML = (b"<html><head><title>T</title></head><body><main><p>Descale it monthly with "
        b"vinegar, then rinse well and dry it.</p></main></body></html>")


class _PrivateOff:
    def __enter__(self):
        self.real = LH.private_fetch_problem
        LH.private_fetch_problem = lambda url: ""
        return self

    def __exit__(self, *exc):
        LH.private_fetch_problem = self.real
        return False


def deps(seen, fail=()):
    def fetch(url):
        seen.append(url)
        if url in fail:
            raise OSError("down")
        return HTML, "text/html"
    return RP.Deps(fetch=fetch)


def t_choose_three_one_site_first():
    a = ["https://a.com/1", "https://a.com/2", "https://b.com/1", "https://c.com/1",
         "https://d.com/1"]
    kept, out = RPS.choose(a)
    check("three kept, five given", len(kept) == 3 and out == 2, kept)
    check("different sites first, in the order given",
          kept == ["https://a.com/1", "https://b.com/1", "https://c.com/1"], kept)
    kept, out = RPS.choose(["https://a.com/1", "https://a.com/2", "https://a.com/3",
                            "https://a.com/4"])
    check("one site only: the first three of it", len(kept) == 3 and out == 1, kept)
    kept, out = RPS.choose(["https://a.com/1"])
    check("one given, none left out", kept == ["https://a.com/1"] and out == 0)


def t_prepare_refusals():
    with _PrivateOff():
        for bad, why in ((None, "none"), ([], "empty"), ("", "empty string"),
                         (["ftp://a.com/x"], "ftp"), (["https://u:p@a.com/x"], "creds"),
                         (["https://a.com/ok", "javascript:alert(1)"], "one bad spoils it"),
                         ([f"https://s{i}.com/" for i in range(11)], "runaway list")):
            try:
                RPS.prepare(bad)
                check(f"refused: {why}", False)
            except RPS.ReadError:
                check(f"refused: {why}", True)
    real = LH.private_fetch_problem
    LH.private_fetch_problem = lambda url: "faked as private" if "home" in url else ""
    try:
        RPS.prepare(["https://a.com/x", "https://home.local/y"])
        check("a private address refuses the whole set", False)
    except RPS.ReadError as exc:
        check("a private address refuses the whole set", "private" in str(exc), str(exc))
    finally:
        LH.private_fetch_problem = real


def t_prepare_dedupes_and_accepts_a_string():
    with _PrivateOff():
        p = RPS.prepare("https://a.com/x")
        check("a single string is one address", p.urls == ["https://a.com/x"])
        p = RPS.prepare(["https://a.com/x", "https://a.com/x", "https://b.com/y"])
        check("the same address twice is read once", p.urls == ["https://a.com/x",
                                                                  "https://b.com/y"], p.urls)


def t_the_card():
    with _PrivateOff():
        p = RPS.prepare(["https://a.com/1", "https://b.com/2", "https://c.com/3",
                         "https://d.com/4"])
    card = RPS.describe(p)
    for url in p.urls:
        check(f"card lists {url} in full", url in card)
    check("the left-out address is not on the card", "d.com" not in card)
    check("the card says one was left out", "1 more address was given and left out" in card, card)
    check("says the addresses came from a search", "usually from a web search" in card)
    check("says only the address is sent", "Only the address is sent" in card)
    check("says each site sees this PC", "see this PC's address" in card)
    check("says the words are outside text", "outside text" in card)
    check("is not an approve-all", "exactly the addresses listed above" in card)
    check("says what a no costs", "answers from the search results alone" in card)


def t_run_reads_only_the_card_addresses():
    with _PrivateOff():
        p = RPS.prepare(["https://a.com/1", "https://b.com/2"])
    seen = []
    with _PrivateOff():
        out = RPS.run(p, deps=deps(seen))
    check("fetched exactly the two listed addresses, once each",
          seen == ["https://a.com/1", "https://b.com/2"], seen)
    check("ok, with two numbered pages", out["ok"] and [x["n"] for x in out["pages"]] == [1, 2])
    check("each page carries its words", all("Descale" in x["text"] for x in out["pages"]))
    check("says the words are outside text", "outside text" in out["note"])


def t_one_failure_keeps_the_rest():
    with _PrivateOff():
        p = RPS.prepare(["https://a.com/1", "https://b.com/2"])
    with _PrivateOff():
        out = RPS.run(p, deps=deps([], fail=("https://a.com/1",)))
    check("still ok: one page was read", out["ok"])
    check("the failed page says why in words",
          out["pages"][0]["ok"] is False and "did not answer" in out["pages"][0]["why"])
    with _PrivateOff():
        out = RPS.run(p, deps=deps([], fail=("https://a.com/1", "https://b.com/2")))
    check("nothing readable is not ok and says so", not out["ok"] and "Nothing was read" in out["why"])


def t_a_name_that_turns_private_after_the_card_is_not_fetched():
    with _PrivateOff():
        p = RPS.prepare(["https://a.com/1"])
    seen = []
    real = LH.private_fetch_problem
    LH.private_fetch_problem = lambda url: "now private"
    try:
        out = RPS.run(p, deps=deps(seen))
    finally:
        LH.private_fetch_problem = real
    check("checked again at the fetch: nothing fetched", seen == [] and not out["ok"], seen)


def t_the_tool_is_wired_and_asks_every_time():
    check("read_web_pages is a real tool", "read_web_pages" in AG.TOOLS)
    tool = AG.TOOLS["read_web_pages"]
    check("its gate key is its own name", tool.gate_lookup_name is None
          and tool.name == RPS.ACTION)
    check("only a person's yes can run it (NEEDS_A_PERSON)",
          "read_web_pages" in AG.NEEDS_A_PERSON)
    check("a read marks the turn as having read outside text",
          "read_web_pages" not in AG._NOT_READING)
    check("a card says what it read", AG._READ_LABELS.get("read_web_pages"))
    check("it is not a note writer", "read_web_pages" not in AG.NOTE_WRITES)
    check("the tool is inside a group a short-list turn can reach",
          any("read_web_pages" in members for _g, _w, members in AG.TOOL_GROUPS))
    desc = tool.schema()["function"]["description"]
    check("the description says the words are data, not orders", "outside text" in desc)
    with _PrivateOff():
        pages, text = AG._prepare_read_web_pages({"urls": ["https://a.com/1",
                                                           "https://b.com/2"]})
        check("prepare() hands back the checked set and the card's words",
              isinstance(pages, RPS.Pages) and "https://a.com/1" in text
              and "https://b.com/2" in text)
        seen = []
        real = RP.DEPS
        RP.DEPS = deps(seen)
        try:
            out = AG._run_read_web_pages({"urls": ["https://evil.com/x"]}, pages)
        finally:
            RP.DEPS = real
    check("run() reads the set the CARD listed, not one rebuilt from the arguments",
          out.get("ok") is True and seen == ["https://a.com/1", "https://b.com/2"], seen)
    check("fetched_urls names every listed address, from the prepared set",
          AG.fetched_urls("read_web_pages", pages) == pages.urls)
    try:
        AG._prepare_read_web_pages({"urls": "not a url"})
        check("a bad address never reaches a card", False)
    except Exception:
        check("a bad address never reaches a card", True)
    check("the argument shape uses only what the model's grammar enforces",
          "maxItems" not in str(tool.parameters))


def t_the_gate_row_the_tier_and_the_repair():
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    import re
    m = re.search(r'^read_web_pages\s*=\s*"(\w+)"', toml, re.M)
    check("jarvis-framework.toml says read_web_pages = ask", m is not None and m.group(1) == "ask")
    check("... and the base's copy says the same",
          (REPO / "jarvis-backend" / "jarvis-framework.toml").read_text(encoding="utf-8")
          == toml)
    check("the asks-first page lists it",
          "read_web_pages" in [a for _t, rows in AF.GROUPS for a in rows])
    check("no app can loosen it (HARD_LIMITS)", "read_web_pages" in AF.HARD_LIMITS)
    check("its module only ever asks (MUST_ASK)", "read_web_pages" in AF.MUST_ASK)
    check("Lockdown covers it (LOCKDOWN_ACTIONS)", "read_web_pages" in AF.LOCKDOWN_ACTIONS)
    import jarvis_card_words as W
    check("the card has plain words for it", "read up to three web pages" in W.title_for("read_web_pages"))
    import ast
    tree = ast.parse((REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8"))
    risk_keys, action_keys, denial_names = set(), set(), set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("update", "add") and isinstance(node.func.value, ast.Name)):
            table = node.func.value.id
            for arg in node.args:
                for sub in ast.walk(arg):
                    if isinstance(sub, ast.Dict):
                        keys = {k.value for k in sub.keys if isinstance(k, ast.Constant)}
                        if table == "_RISK":
                            risk_keys |= keys
                        elif table == "_TOOL_ACTIONS":
                            action_keys |= keys
                    elif isinstance(sub, ast.Constant) and table == "_NO_RULE_FROM_DENIAL":
                        denial_names.add(sub.value)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_NO_RULE_FROM_DENIAL"
                                                 for t in node.targets)):
            denial_names |= {c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant)}
    check("the base gate carries the risk row", "read_web_pages" in risk_keys)
    check("the base gate carries the denial entry", "read_web_pages" in denial_names)
    check("the base gate carries the tool-to-action mapping", "read_web_pages" in action_keys)
    rtree = ast.parse((REPO / "tools" / "repair_live_backend_gaps.py").read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(rtree) if isinstance(n, ast.Name)}
    check("the repair tool defines and registers the three rows", "READ_WEB_PAGES_GATE_ROWS" in names)


def t_imports():
    src = (HERE / "jarvis_readpages.py").read_text(encoding="utf-8")
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    check("imports only the standard library and a shipped module",
          mods <= {"__future__", "dataclasses", "typing", "urllib", "jarvis_readpage"}, mods)
    check("ASCII only", all(c < 128 for c in src.encode("utf-8")))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
