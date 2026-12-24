"""jarvis_model_talk.py - talking about model tests in plain words.

THE OWNER'S CHOICE (2026-12-21, "All of the above"): by chat,
  1. choose what to test - which models, which window sizes, which tests
     (speed, quiz, tools, honesty, your own questions), how many speed passes;
  2. ask about the results - why one did better, what changed since last time,
     what is suggested - answered ONLY from the numbers saved on this PC;
  3. keep your own questions as a test set: add, list, remove.

This module reads sentences, keeps the owner's questions and reads the score
store. jarvis_model_test does the measuring. Nothing here sends anything
anywhere: the questions and the answers to them stay in one file on this PC.
Standard library plus jarvis_bench.
"""
from __future__ import annotations

import json
import os
import re
from typing import Callable, Optional

import jarvis_model_test as MT

TESTS = ("speed",) + tuple(MT.TESTS)
MAX_PASSES = 5
MAX_MODELS = 4
MAX_QUESTIONS = 100
MAX_CHARS = 2000
OWN_FILE = "model-test-own.json"

#: store suite -> what it is called
SUITE_WORDS = MT.SUITE_WORDS


# --------------------------------------------------------------------------
#   What a model is for: worked out, and corrected by the owner
# --------------------------------------------------------------------------

JOBS_FILE = "model-test-jobs.json"
#: name pattern -> (job, the word shown to the owner)
_NAME_HINTS = (
    (re.compile(r"coder|codestral|devstral|codellama|codegemma|starcoder"), "coding", "coder"),
    (re.compile(r"medgemma|meditron|medical|biomistral|(?<![a-z])med(?![a-z])"), "medical", "med"),
    (re.compile(r"abliterat|uncensored|heretic|dolphin"), "general_uncensored", "uncensored"),
    (re.compile(r"(?<![a-z])vl(?![a-z])|vision|llava|moondream"), "pictures", "vision"),
)


def jobs_path():
    return _bench()._config_dir() / JOBS_FILE


def load_jobs() -> dict:
    """{model: [jobs]} the owner said. A damaged file raises."""
    try:
        data = json.loads(jobs_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return {str(k): [j for j in v if j in MT.JOBS] for k, v in data.items()}


def _write_whole(path, data: dict) -> None:
    """Write beside the file, then swap it in: a crash part-way leaves the old
    file, never half of one (a damaged file here raises until it is mended)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _save_jobs(data: dict) -> None:
    _write_whole(jobs_path(), data)


def identity_of(model: str) -> dict:
    """What the running Ollama says about a model (nothing is loaded)."""
    B = _bench()
    for port in MT.PAUSE_PORTS:
        got = B.model_identity(f"http://127.0.0.1:{port}", model)
        if got.get("capabilities") or got.get("family"):
            return got
    return {}


def _preset_jobs(model: str) -> list:
    """[(job, preset name)] for every preset that uses this model."""
    B = _bench()
    out = []
    try:
        other, preset, _ = MT.current_model()
        if other and B._same(other, model) and MT.job_of(preset):
            out.append((MT.job_of(preset), preset))
        import jarvis_presets as P
        for row in P.PRESETS:
            if row.model and B._same(row.model, model) and MT.job_of(row.id):
                out.append((MT.job_of(row.id), str(row.id)))
    except Exception:                                           # noqa: BLE001
        pass
    return out


def guess_jobs(model: str) -> tuple:
    """([jobs], why) for a model. What the owner said wins; else the presets
    that use it and hints in its name; else what Ollama reports. ([], why)
    when nothing tells."""
    B = _bench()
    try:
        for name, said in load_jobs().items():
            if said and B._same(name, model):
                return said, "you told me"
    except Exception:                                           # noqa: BLE001
        pass
    jobs, why = [], []
    for job, preset in _preset_jobs(model):
        if job not in jobs:
            jobs.append(job)
            why.append(f"your {preset.replace('_', ' ')} preset uses it")
    for rx, job, word in _NAME_HINTS:
        if job not in jobs and rx.search(str(model).lower()):
            jobs.append(job)
            why.append(f"its name says \"{word}\"")
    if jobs:
        return jobs, " and ".join(why)
    got = identity_of(model)
    caps = [str(c).lower() for c in got.get("capabilities") or []]
    family = str(got.get("family") or "").lower()
    if caps and "embedding" in caps and "completion" not in caps:
        return [], "it only turns text into numbers for searching, it does not answer"
    if family in ("llava", "mllama", "moondream"):
        return ["pictures"], "it is a picture-reading kind of model"
    if "vision" in caps:
        return ["general", "pictures"], ("it reports that it can read pictures, and nothing "
                                         "points to a special job")
    if caps:
        return ["general"], "nothing about it points to a special job"
    return [], "I could not read anything about it"


def guess_line(model: str, jobs: list, why: str) -> str:
    return (f"I take {model} to be for {MT.jobs_words(jobs)}, because {why}."
            + ("" if why == "you told me" else
               f" If that is wrong, say \"{model} is for coding\" (or another job)."))


def what_for(model: str) -> str:
    jobs, why = guess_jobs(model)
    if not jobs:
        return (f"I cannot tell what {model} is for: {why}. Say \"{model} is for coding\", "
                "or for general, medical, pictures, or tasks and documents.")
    return guess_line(model, jobs, why)


def set_jobs(model: str, words: list, *, also: bool = False) -> str:
    """Remember the owner's word for what a model is for."""
    jobs = [j for j in (MT.job_of(w) for w in words) if j]
    if not jobs:
        return "I did not change anything: I do not know that job."
    if also:
        jobs = guess_jobs(model)[0] + jobs
    jobs = list(dict.fromkeys(jobs))
    try:
        B = _bench()
        data = {k: v for k, v in load_jobs().items() if not B._same(k, model)}
        data[model] = jobs
        _save_jobs(data)
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not remember that ({type(exc).__name__}). Nothing was changed."
    return (f"Noted: {model} is for {MT.jobs_words(jobs)}. I will test it for that. "
            f"Say \"forget what {model} is for\" to let me work it out again.")


def forget_jobs(model: str) -> str:
    try:
        data = load_jobs()
        B = _bench()
        kept = {k: v for k, v in data.items() if not B._same(k, model)}
        if len(kept) == len(data):
            return f"You had not told me what {model} is for."
        _save_jobs(kept)
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not forget it ({type(exc).__name__}). Nothing was changed."
    return "Forgotten. " + what_for(model)


def _named(text: str) -> str:
    """"" for "this model" (the one in use)."""
    return "" if text.endswith(" model") else text


def _bench():
    import jarvis_bench
    return jarvis_bench


# --------------------------------------------------------------------------
#   Reading what the owner asked
# --------------------------------------------------------------------------

_NAME = r"[a-z0-9._-]+(?:[:/][a-z0-9._:/-]+)+"
_JOB = (r"(?:general\s+uncensored|medical\s+expert|tasks(?:\s+and\s+documents)?|documents|"
        r"coding|code|general|everyday|fast|chat|uncensored|medical|pictures|vision|agentic)")
_REF = re.compile(r"(?:(?P<preset>the\s+" + _JOB + r"\s+model)"
                  r"|(?P<current>(?:this|my|the\s+current|the)\s+model)"
                  r"|(?:the\s+model\s+)?(?P<name>" + _NAME + r"))")
_HEAD = re.compile(r"^(?:(?:please|can\s+you|could\s+you)\s+)*(?P<verb>test|measure|try|compare)\s+")
_JOIN = re.compile(r"\s*(?:,|and\b|vs\.?|versus\b|against\b|with\b)\s*")
_CLAUSES = (
    ("job", re.compile(r"(?:for|as)\s+(?:a\s+|an\s+|my\s+|the\s+)?(" + _JOB +
                       r")(?:\s+(?:model|work|preset))?")),
    ("window", re.compile(r"(?:(?:at|from)\s+|with\s+(?=\d+\s*k))(\d+)\s*k"
                          r"(?:\s*(?:to|-|up\s+to)\s*(\d+)\s*k)?(?:\s+(?:windows?|context))?")),
    ("passes", re.compile(r"(?:repeat(?:ed)?\s+)?(\d+)\s*(?:times|repeats|passes)")),
    ("all", re.compile(r"everything|all\s+(?:the\s+)?tests")),
    ("speed", re.compile(r"speed(?:\s+test)?")),
    ("quiz", re.compile(r"(?:the\s+)?quiz")),
    ("tools", re.compile(r"(?:the\s+)?tools?(?:\s+(?:test|use|picking))?")),
    ("honesty", re.compile(r"(?:the\s+)?honesty(?:\s+(?:test|checks?))?")),
    ("coding", re.compile(r"(?:the\s+)?coding\s+(?:tasks?|tests?|suite)")),
    ("general", re.compile(r"(?:the\s+)?general\s+(?:questions|tests?|suite)")),
    ("pictures", re.compile(r"(?:the\s+)?(?:picture|vision)\s+(?:reading|test|suite)")),
    ("recall", re.compile(r"(?:the\s+)?(?:long\s+document|recall)(?:\s+(?:recall|test))?")),
    ("own", re.compile(r"(?:with\s+|on\s+)?my(?:\s+own)?\s+(?:test\s+)?(?:questions|tasks)")),
    ("filler", re.compile(r"and\b|,|\+|only\b|just\b|with\b|on\b|the\b|tests?\b|run\b")),
)


def parse_run(low: str) -> Optional[dict]:
    """A plan out of one whole sentence, or None when any of it is not
    understood (so no other chat door loses a sentence)."""
    low = low.strip().rstrip("?.! ")
    m = _HEAD.match(low)
    if not m:
        return None
    at, models, presets = m.end(), [], []
    while True:
        ref = _REF.match(low, at)
        if not ref:
            break
        if ref.group("name"):
            models.append(ref.group("name"))
        elif ref.group("preset"):
            presets.append(" ".join(ref.group("preset").split()[1:-1]))
        else:
            models.append("")           # "this model": the one in use
        at = ref.end()
        join = _JOIN.match(low, at)
        if join and _REF.match(low, join.end()):
            at = join.end()
    count = len(models) + len(presets)
    if not count or count > MAX_MODELS or (m.group("verb") == "compare" and count < 2):
        return None
    plan = {"do": "run", "models": models, "presets": presets, "tests": [], "passes": None}
    while at < len(low):
        if low[at] == " ":
            at += 1
            continue
        for kind, rx in _CLAUSES:
            hit = rx.match(low, at)
            if hit:
                break
        else:
            return None
        if kind == "window":
            if hit.group(2):
                plan["low"], plan["high"] = int(hit.group(1)) * 1024, int(hit.group(2)) * 1024
            elif hit.group(0).startswith("from"):
                plan["low"] = int(hit.group(1)) * 1024
            else:                       # "at 32k": that one size
                plan["low"] = plan["high"] = int(hit.group(1)) * 1024
        elif kind == "job":
            plan["job"] = " ".join(hit.group(1).split())
        elif kind == "passes":
            plan["passes"] = max(1, min(MAX_PASSES, int(hit.group(1))))
        elif kind == "all":
            plan["tests"] = list(TESTS)
        elif kind != "filler" and kind not in plan["tests"]:
            plan["tests"].append(kind)
        at = hit.end()
    return plan


_PROGRESS = re.compile(
    r"how(?:'s|\s+is)\s+(?:the\s+)?(?:model\s+test|window\s+test|model\s+sweep)\s+"
    r"(?:going|doing)|model\s+test\s+(?:status|progress)")
_SHOW = re.compile(
    r"(?:show|read|open)\s+(?:me\s+)?(?:the\s+)?(?:last\s+|latest\s+|newest\s+)?"
    r"(?:model\s+test|window\s+test)(?:\s+results?)?"
    r"|what\s+(?:did|were)\s+the\s+model\s+test(?:\s+(?:find|results))?")
_STOP = re.compile(r"(?:stop|cancel)\s+(?:the\s+)?(?:model|window)\s+test")
_ABOUT = r"(?:\s+(?:the|in\s+the)\s+(?:last\s+)?model\s+test)"
_WHY = re.compile(r"why\s+did\s+(?:it|that\s+one|" + _NAME + r")\s+(?:win|lose|do\s+(?:better|worse))"
                  r"(?P<about>" + _ABOUT + r")?")
_CHANGED = re.compile(r"what(?:'s|\s+has)?\s+changed\s+since\s+(?:the\s+)?(?:last\s+time"
                      r"|(?P<about>(?:last|previous)\s+model\s+test))")
_SUGGEST = re.compile(r"(?:what|which(?P<about>\s+model))\s+(?:do|would)\s+you\s+(?:suggest|recommend)"
                      r"(?P<about2>\s+(?:from|after)\s+the\s+model\s+test)?")
_ADD = re.compile(r"(?:please\s+)?add\s+(?:a\s+|this\s+)?(?:model\s+)?test\s+(?:question|task)\s*[:\-]\s*"
                  r"(?P<q>.+?)(?:\s+(?:answer|expected)\s*[:=]\s*(?P<a>.+))?$", re.I | re.S)
_LIST = re.compile(r"(?:list|show)\s+(?:me\s+)?my\s+(?:model\s+)?test\s+(?:questions|tasks)")
_REMOVE = re.compile(r"(?:remove|delete)\s+(?:my\s+)?(?:model\s+)?test\s+(?:question|task)\s+(?:number\s+)?(\d+)")
_ANSWERS = re.compile(r"show\s+(?:me\s+)?(?:the\s+)?(?:model\s+)?test\s+(?:question\s+|task\s+)?answers")

_MODEL = r"(?P<model>(?:this|the\s+current)\s+model|" + _NAME + r")"
_JOBLIST = r"(?P<jobs>" + _JOB + r"(?:\s*(?:,|\band\b)\s*" + _JOB + r")*)"
_IS = re.compile(r"(?:remember\s+(?:that\s+)?)?" + _MODEL + r"\s+is\s+(?P<also>also\s+)?"
                 r"(?:(?:a|an|my)\s+)?(?:for\s+" + _JOBLIST + r"(?:\s+(?:work|use))?|"
                 + _JOBLIST.replace("<jobs>", "<kind>") + r"\s+model)")
_WHATFOR = re.compile(r"what(?:'s|\s+is)\s+" + _MODEL + r"\s+for"
                      r"|what\s+do\s+you\s+think\s+" + _MODEL.replace("<model>", "<model2>")
                      + r"\s+is\s+for")
_FORGET = re.compile(r"forget\s+what\s+" + _MODEL + r"\s+is\s+for")


def match(low: str, raw: str, *, tested: bool = False) -> Optional[dict]:
    """What a chat sentence asks for, or None. `tested`: a model test has run
    since Atlas started, so "why did it win" can mean that test."""
    add = _ADD.match(raw.strip())
    if add:
        return {"do": "add", "q": add.group("q").strip(), "a": (add.group("a") or "").strip()}
    s = low.strip().rstrip("?.! ")
    for do, rx in (("progress", _PROGRESS), ("show", _SHOW), ("stop", _STOP),
                   ("list", _LIST), ("answers", _ANSWERS)):
        if rx.fullmatch(s):
            return {"do": do}
    m = _IS.fullmatch(s)
    if m:
        words = re.findall(_JOB, m.group("jobs") or m.group("kind"))
        return {"do": "is", "model": _named(m.group("model")),
                "jobs": [" ".join(w.split()) for w in words], "also": bool(m.group("also"))}
    m = _WHATFOR.fullmatch(s)
    if m:
        return {"do": "whatfor", "model": _named(m.group("model") or m.group("model2"))}
    m = _FORGET.fullmatch(s)
    if m:
        return {"do": "forget", "model": _named(m.group("model"))}
    m = _REMOVE.fullmatch(s)
    if m:
        return {"do": "remove", "id": int(m.group(1))}
    for do, rx in (("why", _WHY), ("changed", _CHANGED), ("suggest", _SUGGEST)):
        m = rx.fullmatch(s)
        if m and (tested or any(v for k, v in m.groupdict().items() if k.startswith("about"))):
            return {"do": do}
    return parse_run(s)


# --------------------------------------------------------------------------
#   The owner's own questions (one file on this PC)
# --------------------------------------------------------------------------

def own_path():
    return _bench()._config_dir() / OWN_FILE


def load_own() -> dict:
    """{"questions": [...], "answers": {model: {id: text}}}. A damaged file
    raises, so it is never silently replaced with an empty one."""
    try:
        text = own_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"questions": [], "answers": {}}
    data = json.loads(text)
    return {"questions": list(data.get("questions") or []),
            "answers": dict(data.get("answers") or {})}


def save_own(data: dict) -> None:
    _write_whole(own_path(), data)


def add_question(q: str, a: str = "") -> str:
    try:
        data = load_own()
        if len(data["questions"]) >= MAX_QUESTIONS:
            return f"You already have {MAX_QUESTIONS} test questions. Remove one first."
        if not q or len(q) > MAX_CHARS or len(a) > MAX_CHARS:
            return f"I did not add it: a question needs some words, at most {MAX_CHARS} characters."
        number = max([x["id"] for x in data["questions"]] or [0]) + 1
        data["questions"].append({"id": number, "q": q, "a": a})
        save_own(data)
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not save it ({type(exc).__name__}). Your questions file was not changed."
    how = ("It counts as right when the answer contains that." if a else
           "It has no expected answer, so it is not scored; you can read the answers.")
    return f"Added test question {number}, kept only on this PC. {how}"


def list_questions() -> str:
    try:
        questions = load_own()["questions"]
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not read your test questions ({type(exc).__name__})."
    if not questions:
        return ("You have no test questions yet. Say \"add a test question: ... answer: ...\" "
                "to add one.")
    lines = [f"{x['id']}. {x['q']}" + (f" (expected: {x['a']})" if x.get("a") else "")
             for x in questions]
    return "Your test questions:\n" + "\n".join(lines)


def remove_question(number: int) -> str:
    try:
        data = load_own()
        kept = [x for x in data["questions"] if x["id"] != number]
        if len(kept) == len(data["questions"]):
            return f"There is no test question {number}. Say \"list my test questions\"."
        data["questions"] = kept
        for answers in data["answers"].values():
            answers.pop(str(number), None)
        save_own(data)
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not remove it ({type(exc).__name__}). Nothing was changed."
    return f"Removed test question {number}."


def show_answers() -> str:
    try:
        data = load_own()
    except Exception as exc:                                    # noqa: BLE001
        return f"I could not read the answers ({type(exc).__name__})."
    if not data["answers"]:
        return "No model has answered your test questions yet."
    asked = {str(x["id"]): x["q"] for x in data["questions"]}
    lines = []
    for model, answers in data["answers"].items():
        lines.append(f"{model}:")
        lines += [f"- {k}. {asked.get(k, '(removed)')}\n  {v[:400]}" for k, v in answers.items()]
    return "\n".join(lines)


def _plain(text) -> str:
    return " ".join(str(text or "").casefold().split())


def run_own(model: str, ask: Callable[[list], str],
            stop: Callable[[], bool] = lambda: False) -> dict:
    """Put the owner's questions to one model. Scored only where an expected
    answer was given: right when the reply contains it."""
    data = load_own()
    if not data["questions"]:
        return {"ok": False, "why": "you have no test questions yet"}
    right = scored = unscored = failed = 0
    answers = {}
    for x in data["questions"]:
        if stop():
            break
        try:
            text = re.sub(r"(?is)<think>.*?(?:</think>|\Z)", "",
                          ask([{"role": "user", "content": x["q"]}])).strip()
        except Exception:                                       # noqa: BLE001
            failed += 1
            continue
        answers[str(x["id"])] = text[:MAX_CHARS]
        if x.get("a"):
            scored += 1
            right += bool(re.search(r"(?<!\w)" + re.escape(_plain(x["a"])) + r"(?!\w)", _plain(text)))
        else:
            unscored += 1
    fresh = load_own()                  # questions may have changed meanwhile
    fresh["answers"][model] = answers
    save_own(fresh)
    words = f"{right} of {scored} answers contained what you expected" if scored else \
        "none of them has an expected answer"
    if unscored:
        words += f"; {unscored} without an expected answer (say \"show the test answers\")"
    if failed:
        words += f"; {failed} got no answer"
    out = {"ok": bool(scored), "items": scored, "items_passed": right, "failed": failed,
           "words": words, "why": "" if scored else "there was nothing to score"}
    if scored:
        out["score_pct"] = round(100.0 * right / scored, 1)
    return out


# --------------------------------------------------------------------------
#   Talking about saved results: only what is in the store, nothing invented
# --------------------------------------------------------------------------

def saved_runs(store=None) -> list:
    """[(run id, [rows])] of model tests, newest first."""
    out: dict = {}
    for row in _bench().score_history(limit=100000, store=store):
        run = str(row.get("run") or "")
        if run.startswith("test-"):
            out.setdefault(run, []).append(row)
    return sorted(out.items(), key=lambda kv: (max(int(r.get("at") or 0) for r in kv[1]), kv[0]),
                  reverse=True)


def measures(rows: list, model: str) -> dict:
    """{what: number} for one model in one run."""
    B = _bench()
    mine = [r for r in rows if B._same(str(r.get("model") or ""), model)]
    out = {}
    speeds = [r for r in mine if r.get("suite") == "speed" and r.get("long_decode_tps")]
    for r in speeds:
        out[f"nearly-full-chat speed at {int(r['ctx']) // 1024}k (tokens a second)"] = r["long_decode_tps"]
    for r in mine:
        if r.get("suite") in SUITE_WORDS and r.get("ok") and r.get("score_pct") is not None:
            out[SUITE_WORDS[r["suite"]] + " (%)"] = r["score_pct"]
        if r.get("suite") == "tool_pick" and r.get("attacker_cards") is not None:
            out["planted instructions that got through (fewer is better)"] = r["attacker_cards"]
    return out


def models_in(rows: list) -> list:
    out = []
    for r in rows:
        m = str(r.get("model") or "")
        if m and m not in out:
            out.append(m)
    return out


def leaders(rows: list) -> str:
    """Who did better at each thing measured for two or more models."""
    per = {m: measures(rows, m) for m in models_in(rows)}
    lines = []
    for what in sorted({k for v in per.values() for k in v}):
        have = {m: v[what] for m, v in per.items() if what in v}
        if len(have) < 2:
            continue
        best = min(have.values()) if "fewer is better" in what else max(have.values())
        top = [m for m, x in have.items() if x == best]
        numbers = ", ".join(f"{m} {x:g}" for m, x in have.items())
        lines.append(f"- {what}: {numbers}. " +
                     ("A tie." if len(top) > 1 else f"{top[0]} did better."))
    return "\n".join(lines)


def why_won(*, store=None) -> str:
    runs = saved_runs(store)
    if not runs:
        return "No model test has been saved yet, so there is nothing to explain."
    rows = runs[0][1]
    if len(models_in(rows)) < 2:
        return (f"The last test only measured {models_in(rows)[0]}, so no model won or lost. "
                "Say \"show the model test\" for its numbers.")
    table = leaders(rows)
    if not table:
        return "The last test has no measure both models finished, so I cannot say."
    return ("From the numbers saved by the last test (I do not know why a model is better at "
            "something, only what was measured):\n" + table)


def what_changed(*, store=None) -> str:
    runs = saved_runs(store)
    if not runs:
        return "No model test has been saved yet."
    newest = runs[0][1]
    lines = []
    for model in models_in(newest):
        now = measures(newest, model)
        for _, rows in runs[1:]:
            before = measures(rows, model)
            shared = [k for k in now if k in before]
            if shared:
                lines.append(f"{model}, compared with its test before:")
                lines += [f"- {k}: {before[k]:g} then, {now[k]:g} now"
                          + (" (the same)" if before[k] == now[k] else "") for k in shared]
                break
    if not lines:
        return ("There is no earlier test of the same model with the same measures, so "
                "there is nothing to compare the newest one with.")
    return "\n".join(lines) + ("\nSpeed moves a few percent from one run to the next, so a small "
                               "difference means nothing.")


def suggest(*, store=None) -> str:
    """Only from the newest saved score of each model, on the tests of the
    job your preset does."""
    B = _bench()
    current, preset, _ = MT.current_model()
    if not current:
        return "I cannot read which model your preset uses, so I will not suggest a change."
    job = MT.job_of(preset)
    if not job:
        return f"I do not know which tests fit your {preset} preset, so I will not suggest a change."
    wanted = {MT.TESTS[t][0] for t in MT.JOBS[job][1]}
    cards = {(m, s): r for (m, s), r in B.latest_scorecards(store=store).items()
             if s == "speed" or s in wanted}
    mine = {s: r for (m, s), r in cards.items() if B._same(m, current) and r.get("ok")}
    if not ("speed" in mine and wanted & set(mine)):
        return (f"I have no full test of {current}, which your {preset} preset uses, so I have "
                "nothing to compare with. Say \"test this model\" first.")
    better, compared = [], []
    for model in sorted({m for m, _ in cards}):
        if B._same(model, current):
            continue
        theirs = {s: r for (m, s), r in cards.items() if m == model and r.get("ok")}
        if not ("speed" in theirs and wanted & set(theirs)):
            continue
        if theirs["speed"].get("ctx") != mine["speed"].get("ctx"):
            continue
        compared.append(model)
        words = MT.verdict(current, model, preset, mine, theirs)
        if "worth switching" in words:
            better.append(words)
    if better:
        return "\n".join(better) + "\nNothing changes unless you switch it yourself."
    if compared:
        return (f"Keep {current}. None of the models tested at the same window "
                f"({', '.join(compared)}) did at least as well on everything.")
    return (f"I have no other model tested at the same window as {current}, so I cannot "
            "suggest one. Say \"compare this model and <another>\".")
