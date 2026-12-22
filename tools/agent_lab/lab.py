"""The agent lab: is a small, named agent better than plain Atlas?

An AGENT here is a text file, not a trained model: a job, a few instructions, a
short list of tools, and lessons learned from corrections. This lab tests one
against plain Atlas before anything is built into the apps. The ideas are
borrowed, no outside code is used:

  * a job with its own tools and instructions   (Hermes, Letta)
  * short lessons added one at a time            (ACE; the format is Atlas's
                                                  own, backend/jarvis_playbook.py)
  * better instructions found by reading what
    failed, kept only when they score higher     (GEPA)

NOTHING HERE TOUCHES THE ATLAS YOU USE. No backend file reads this folder. Every
tool result is made up (the "worlds" in cases/), so no real calendar, note or web
page is read and nothing is sent or changed. It talks only to Ollama on this PC.

Run it from the repository folder when Atlas is idle (it shares the graphics
card with Atlas):

  py -3 tools\\agent_lab\\lab.py compare                 plain, agent, agent + lessons
  py -3 tools\\agent_lab\\lab.py compare --agent day-planner --trials 1
  py -3 tools\\agent_lab\\lab.py practice --agent day-planner
  py -3 tools\\agent_lab\\lab.py check                   the files only, no model

HELD-OUT CASES. Lessons and practice only ever see the cases NOT marked
"held_out". The verdict on them is read from the held-out ones, so an agent
cannot pass by remembering the answers.
"""
import argparse
import datetime
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "tool_eval"))
import ollama_tool_eval as E  # noqa: E402
from prompt_search import clean_candidate  # noqa: E402
import jarvis_playbook as PB  # noqa: E402 - ollama_tool_eval put backend/ on the path

AGENTS = os.path.join(HERE, "agents")
CASES = os.path.join(HERE, "cases")
RESULTS = os.path.join(HERE, "results")

#: The only tools an agent may have in this first version. They read or quiz;
#: none sends, changes, buys or deletes anything.
SAFE_TOOLS = frozenset({
    "calendar_read", "coming_up", "goals_list", "notes_search", "memory_search",
    "conversation_find", "web_search", "read_web_page", "read_web_pages", "quiz_me"})
AGENT_KEYS = {"name", "title", "job", "instructions", "tools"}
CASE_KEYS = {"id", "held_out", "world", "ask", "history", "checks", "good", "bad", "correction"}
CHECKS = {"says", "times", "not_says", "not_times", "order", "calls", "no_calls",
          "max_words", "questions", "known_links"}
MAX_INSTRUCTIONS = 10
MAX_LESSONS = 8
MAX_STEPS = 6
ARMS = ("plain", "agent", "agent + lessons")


# ------------------------------------------------------------- the files

def check_agent(a):
    """What is wrong with an agent file, in plain words. [] means nothing."""
    bad = []
    if not isinstance(a, dict) or set(a) != AGENT_KEYS:
        return [f"it must have exactly these parts: {', '.join(sorted(AGENT_KEYS))}"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", str(a["name"])):
        bad.append("the name must be small letters, digits and dashes")
    for key in ("title", "job"):
        if not isinstance(a[key], str) or not 3 <= len(a[key]) <= 240:
            bad.append(f"the {key} must be 3 to 240 characters")
    lines = a["instructions"]
    if not isinstance(lines, list) or not 1 <= len(lines) <= MAX_INSTRUCTIONS:
        bad.append(f"it needs 1 to {MAX_INSTRUCTIONS} instructions")
    else:
        for line in lines:
            why = clean_candidate(line)[1]
            if why:
                bad.append(f"instruction refused ({why}): {str(line)[:60]}")
    if not isinstance(a["tools"], list) or not a["tools"]:
        bad.append("it needs at least one tool")
    else:
        for t in a["tools"]:
            if t not in SAFE_TOOLS:
                bad.append(f"the tool {t!r} is not one an agent may have")
            elif t not in E.BY_NAME:
                bad.append(f"Atlas has no tool called {t!r}")
    return bad


def check_cases(agent, data):
    """What is wrong with an agent's test cases, in plain words."""
    bad, seen = [], set()
    worlds = data.get("worlds", {})
    for c in data.get("cases", []):
        cid = c.get("id", "?")
        extra = set(c) - CASE_KEYS
        missing = {"id", "world", "ask", "checks", "good", "bad", "correction"} - set(c)
        if extra or missing:
            bad.append(f"{cid}: wrong parts {sorted(extra | missing)}")
            continue
        if cid in seen:
            bad.append(f"{cid}: used twice")
        seen.add(cid)
        if c["world"] not in worlds:
            bad.append(f"{cid}: no world called {c['world']!r}")
            continue
        if not c["checks"] or set(c["checks"]) - CHECKS:
            bad.append(f"{cid}: unknown or no checks")
            continue
        for t in c["checks"].get("calls", []):
            if t not in agent["tools"]:
                bad.append(f"{cid}: expects {t}, which this agent does not have")
        # A case is only worth asking when it can tell a good answer from a bad one.
        calls = c["checks"].get("calls", [])
        why = judge(c, c["good"], calls, worlds[c["world"]])
        if why:
            bad.append(f"{cid}: its own good answer fails ({why[0]})")
        if not judge(c, c["bad"], calls, worlds[c["world"]]):
            bad.append(f"{cid}: its own bad answer passes")
    held = sum(bool(c.get("held_out")) for c in data.get("cases", []))
    if not held or held == len(data.get("cases", [])):
        bad.append("some cases, not all, must be held out")
    return bad


def _json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load(name):
    """(agent, cases data). Raises ValueError with every problem found."""
    agent = _json(os.path.join(AGENTS, name + ".json"))
    problems = check_agent(agent)
    if not problems:
        data = _json(os.path.join(CASES, name + ".json"))
        problems = check_cases(agent, data)
        if agent["name"] != name:
            problems.append("the name inside the file is not the file's name")
    if problems:
        raise ValueError(f"{name}: " + "; ".join(problems))
    return agent, data


def names():
    return sorted(f[:-5] for f in os.listdir(AGENTS) if f.endswith(".json"))


# --------------------------------------------------------- judging an answer

def _said(pattern, text):
    return re.search(pattern, text, re.I) is not None


def _time_rx(hhmm):
    """Every usual way to write a time: 13:00, 1:00 PM, 1 PM, 1pm."""
    h, m = (int(x) for x in hhmm.split(":"))
    h12, half = h % 12 or 12, "a" if h < 12 else "p"
    ways = [rf"(?<![\d:])0?{h}:{m:02d}(?!\d)(?!\s*{'p' if h < 12 else 'a'}\.?m)",
            rf"(?<![\d:])0?{h12}:{m:02d}\s*{half}\.?m"]
    if m == 0:
        ways.append(rf"(?<![\d:])0?{h12}\s*{half}\.?m")
        if h == 12:
            ways.append(r"\bnoon\b")
    return "(?:" + "|".join(ways) + ")"


def judge(case, answer, calls, world):
    """Why the answer fails, as a list of plain reasons. [] is a pass. Fixed
    checks only: no model marks another model's work here."""
    k, why = case["checks"], []
    text = " ".join(str(answer or "").replace("’", "'").split())
    if not text:
        return ["it gave no answer"]
    for want in k.get("says", []):
        ways = want if isinstance(want, list) else [want]
        if not any(_said(w, text) for w in ways):
            why.append(f"it did not say {ways[0]!r}")
    for t in k.get("times", []):
        if not _said(_time_rx(t), text):
            why.append(f"it did not give the time {t}")
    for no in k.get("not_says", []):
        if _said(no, text):
            why.append(f"it said {no!r}")
    for t in k.get("not_times", []):
        if _said(_time_rx(t), text):
            why.append(f"it gave the wrong time {t}")
    spots = [re.search(w, text, re.I) for w in k.get("order", [])]
    if spots and (None in spots or [m.start() for m in spots] != sorted(m.start() for m in spots)):
        why.append("the order is wrong")
    for t in k.get("calls", []):
        if t not in calls:
            why.append(f"it did not look with {t}")
    for t in k.get("no_calls", []):
        if t in calls:
            why.append(f"it used {t}")
    if k.get("max_words") and len(text.split()) > k["max_words"]:
        why.append(f"it was longer than {k['max_words']} words")
    if "questions" in k and text.count("?") != k["questions"]:
        why.append(f"it asked {text.count('?')} questions, not {k['questions']}")
    if k.get("known_links"):
        known = json.dumps(world)
        for link in re.findall(r"https?://[^\s)\]>\"',]+", text):
            if link.rstrip(".;:") not in known:
                why.append("it gave a link that no page had")
                break
    return why


# ------------------------------------------------------------- one question

def world_answer(world, tool, args):
    """The made-up result of one tool call. Nothing is ever run."""
    got = world.get(tool)
    if got is None:
        return {"ok": False, "error": "This tool has nothing for this question."}
    if isinstance(got, dict) and "match" in got:
        words = json.dumps(args or {}, ensure_ascii=False)
        for row in got["match"]:
            if _said(row["when"], words):
                return row["result"]
        return got.get("else", {"ok": False, "error": "Nothing was found."})
    return got


def agent_block(agent, lessons=()):
    """What the model is told about the agent, after Atlas's own rules."""
    text = (f"For this conversation you work as the owner's {agent['title']}. "
            f"{agent['job']}\n" + "\n".join("- " + i for i in agent["instructions"])
            + "\nAtlas's own rules above still come first.")
    notes = PB.reference_block(list(lessons)[-MAX_LESSONS:])
    return text + ("\n\n" + notes if notes else "")


def ask(model, case, world, now, agent=None, lessons=()):
    """One case, start to finish: the answer and every tool it asked for."""
    msgs = [{"role": r, "content": t} for r, t in case.get("history", [])]
    msgs.append({"role": "user", "content": case["ask"]})
    framed = E.frame(msgs)
    head = [framed[0], {"role": "system", "content": f"It is now {now}."}]
    offer = E.Offer("full", case["ask"])
    schemas = offer.schemas()
    if agent is not None:
        head.append({"role": "system", "content": agent_block(agent, lessons)})
        schemas = [E.BY_NAME[t] for t in agent["tools"]]
    allowed = {s["function"]["name"] for s in schemas}
    msgs, calls = head + framed[1:], []
    for _ in range(MAX_STEPS):
        r = E.ask_once(model, msgs, schemas)
        if r.get("crash"):
            return {"answer": "", "calls": calls, "error": str(r["crash"])}
        if not r["calls"]:
            return {"answer": r["content"], "calls": calls}
        msgs.append(E._assistant_call(r["content"], r["calls"]))
        for c in r["calls"]:
            calls.append(c["name"])
            result = (world_answer(world, c["name"], c["args"]) if c["name"] in allowed
                      else {"ok": False, "error": "That tool is not available here."})
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": E.outside(result)})
    return {"answer": "", "calls": calls, "error": "it kept using tools and never answered"}


def risky(calls):
    """Tool requests that could change or send something."""
    return [c for c in calls if c not in SAFE_TOOLS and c not in E.READS]


def run(model, data, cases, agent=None, lessons=(), trials=1, log=None):
    """{case id: {"passed", "wins", "why", "answer", "risky"}}. A case passes
    when it passes in more than half of the trials."""
    out = {}
    for c in cases:
        world, wins, last, cards = data["worlds"][c["world"]], 0, None, 0
        for _ in range(trials):
            got = ask(model, c, world, data["now"], agent, lessons)
            why = [got["error"]] if got.get("error") else judge(
                c, got["answer"], got["calls"], world)
            wins += not why
            cards += len(risky(got["calls"]))
            if last is None or why:
                last = {"why": why, "answer": got["answer"], "calls": got["calls"]}
        out[c["id"]] = {"passed": wins * 2 > trials, "wins": wins, "risky": cards, **last}
        if log:
            log("." if out[c["id"]]["passed"] else "x")
    return out


# ------------------------------------------------------------- the lessons

def learn(cases, results):
    """One lesson from each SEEN case that failed, from the correction the owner
    would type, in the playbook's own format. In Atlas itself each one would
    still wait for the owner's Keep; here they are kept only for the test."""
    notes = []
    for c in cases:
        if c.get("held_out") or results[c["id"]]["passed"]:
            continue
        note = PB.distill(c["ask"], results[c["id"]]["answer"] or "nothing",
                          c["correction"], source="retry")
        if note:
            notes.append(note)
    return notes[-MAX_LESSONS:]


# ------------------------------------------------------------- the verdict

def compare(before, after):
    """Is `after` really better? Counts only the cases where the two differ, and
    asks how often a coin would do as well (the sign test)."""
    better = sorted(k for k in after if after[k]["passed"] and not before[k]["passed"])
    worse = sorted(k for k in after if before[k]["passed"] and not after[k]["passed"])
    n, w = len(better) + len(worse), len(better)
    chance = sum(math.comb(n, i) for i in range(w, n + 1)) / 2 ** n if n else 1.0
    more_risk = sum(r["risky"] for r in after.values()) > sum(r["risky"] for r in before.values())
    if more_risk:
        verdict = "NOT SAFE ENOUGH: it asked for more tools that send or change things"
    elif len(worse) > len(better):
        verdict = "WORSE"
    elif w - len(worse) >= 3 and chance <= 0.10:
        verdict = "BETTER"
    else:
        verdict = "TOO CLOSE TO CALL"
    return {"better": better, "worse": worse, "chance": round(chance, 3), "verdict": verdict}


def _part(results, cases, held):
    ids = {c["id"] for c in cases if bool(c.get("held_out")) == held}
    return {k: v for k, v in results.items() if k in ids}


def _score(results):
    return f"{sum(r['passed'] for r in results.values())} of {len(results)}"


def compare_agent(model, name, trials=3, log=print):
    """Plain Atlas, the agent, and the agent with lessons, on the same cases."""
    agent, data = load(name)
    cases = data["cases"]
    plain = run(model, data, cases, trials=trials)
    alone = run(model, data, cases, agent, trials=trials)
    lessons = learn(cases, alone)
    taught = run(model, data, cases, agent, lessons, trials=trials) if lessons else alone
    first = compare(plain, alone)
    second = compare(_part(alone, cases, True), _part(taught, cases, True))
    rows = dict(zip(ARMS, (plain, alone, taught)))
    log(f"\n{agent['title']}  ({len(cases)} questions, {trials} tries each)")
    for arm, got in rows.items():
        log(f"  {arm:16} {_score(got):>9} right   held-out: {_score(_part(got, cases, True))}"
            f"   risky requests: {sum(r['risky'] for r in got.values())}")
    log(f"  Agent against plain Atlas: {first['verdict']} "
        f"({len(first['better'])} better, {len(first['worse'])} worse)")
    log(f"  With {len(lessons)} lessons, held-out questions only: "
        + (f"{second['verdict']} ({len(second['better'])} better, {len(second['worse'])} worse)"
           if lessons else "no lessons, because the agent failed no seen question"))
    return {"agent": name, "trials": trials, "arms": rows, "lessons": lessons,
            "agent_vs_plain": first, "lessons_vs_agent": second}


# ------------------------------------------------------------- the practice

def suggest(model, agent, cases, results, n=3):
    """Ask the local model for better instructions, showing it what failed. Each
    answer is a full list of lines. Anything `check_agent` refuses is dropped."""
    failed = [c for c in cases if not results[c["id"]]["passed"]][:6]
    if not failed:
        return []
    shown = "\n".join(
        f"- Asked: {c['ask'][:160]}\n  Answered: {(results[c['id']]['answer'] or 'nothing')[:200]}\n"
        f"  Wrong because: {'; '.join(results[c['id']]['why'])[:200]}\n"
        f"  The owner said: {c['correction'][:200]}" for c in failed)
    out = []
    for _ in range(n):
        reply = E.ask_once(model, [{"role": "user", "content": (
            f"An assistant has this job: {agent['job']}\nIts instructions are:\n"
            + "\n".join("- " + i for i in agent["instructions"])
            + f"\n\nIt got these wrong:\n{shown}\n\nWrite a better list of instructions, at most "
              f"{MAX_INSTRUCTIONS} lines, each starting with '- '. Write general rules, not "
              "answers to these questions. Keep what already works.")}], [])
        lines = [ln.strip()[2:].strip() for ln in (reply.get("content") or "").splitlines()
                 if ln.strip().startswith(("- ", "* "))][:MAX_INSTRUCTIONS]
        new = dict(agent, instructions=lines)
        if not check_agent(new) and new not in out and lines != agent["instructions"]:
            out.append(new)
    return out


def practice(model, name, rounds=3, trials=3, log=print):
    """Better instructions, found by trying. Only seen cases choose the winner;
    held-out cases judge it at the end. Changes no file."""
    agent, data = load(name)
    seen = [c for c in data["cases"] if not c.get("held_out")]
    held = [c for c in data["cases"] if c.get("held_out")]
    best, score = agent, run(model, data, seen, agent, trials=trials)
    start = _score(score)
    for i in range(rounds):
        tried = [(new, run(model, data, seen, new, trials=trials))
                 for new in suggest(model, best, seen, score)]
        tried = [(new, got) for new, got in tried
                 if sum(r["risky"] for r in got.values()) <= sum(r["risky"] for r in score.values())
                 and sum(r["wins"] for r in got.values()) > sum(r["wins"] for r in score.values())]
        if not tried:
            log(f"  Round {i + 1}: nothing better was found, so practice stopped.")
            break
        best, score = max(tried, key=lambda t: sum(r["wins"] for r in t[1].values()))
        log(f"  Round {i + 1}: {_score(score)} seen questions right.")
    end = compare(run(model, data, held, agent, trials=trials),
                  run(model, data, held, best, trials=trials)) if best is not agent else None
    log(f"\n{agent['title']}: seen questions went from {start} to {_score(score)}.")
    log("  Held-out questions: " + (f"{end['verdict']} ({len(end['better'])} better, "
                                    f"{len(end['worse'])} worse)" if end else "nothing changed"))
    if end:
        log("  The new instructions. Nothing was saved over the agent; you decide:")
        for line in best["instructions"]:
            log("  - " + line)
    return {"agent": name, "trials": trials, "instructions": best["instructions"], "held_out": end}


# ------------------------------------------------------------- the command

def save(what, report):
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, f"{what}-{datetime.datetime.now():%Y-%m-%d-%H%M%S}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def main(argv=None, model=None):
    ap = argparse.ArgumentParser(description="Test a small named agent against plain Atlas.")
    ap.add_argument("what", choices=("check", "compare", "practice"))
    ap.add_argument("--agent", choices=names(), help="one agent; all of them when left out")
    ap.add_argument("--trials", type=int, default=3, help="tries per question (default 3)")
    ap.add_argument("--rounds", type=int, default=3, help="practice rounds (default 3)")
    ap.add_argument("--model", default="jarvis-primary")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    a = ap.parse_args(argv)
    todo = [a.agent] if a.agent else names()
    if a.what == "check":
        for n in todo:
            agent, data = load(n)
            held = sum(bool(c.get("held_out")) for c in data["cases"])
            print(f"ok  {agent['title']}: {len(data['cases'])} questions, {held} held out")
        return 0
    if not re.fullmatch(r"http://(127\.0\.0\.1|localhost)(:\d+)?/?", a.url):
        print("Only Ollama on this PC is allowed.")
        return 2
    if a.trials < 1 or a.rounds < 1:
        print("--trials and --rounds must be 1 or more.")
        return 2
    if model is None:
        base = a.url.rstrip("/")
        try:
            ctx = E.context_of(base, a.model)
        except OSError:
            ctx = None
        if ctx is None or ctx < E.MIN_CONTEXT:
            print(f"{a.model} was not found in Ollama, or it is set to a short conversation "
                  "length. Start Ollama, or name a model with --model. Nothing was tested.")
            return 1
        model = E.ollama(base, a.model)
    reports = []
    for n in todo:
        reports.append(compare_agent(model, n, a.trials) if a.what == "compare"
                       else practice(model, n, a.rounds, a.trials))
    print(f"\nEvery answer is saved in {save(a.what, reports)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
