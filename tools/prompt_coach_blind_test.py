"""The prompt coach's blind test (docs/PROMPT-COACH-TEST.md).

Twenty questions of yours. For each, the model on this PC answers your own
wording and the coach's rewrite. The two answers are shown as A and B in a
random order, you pick the better one, and only at the end does it say which
was which. It times the coach and both answers.

Everything stays on this PC: it talks to Ollama at 127.0.0.1 and nowhere else.
Standard library only.
"""

from __future__ import annotations

import json
import random
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLLAMA = "http://127.0.0.1:11434"
QUESTIONS = "prompt-coach-questions.txt"
RESULTS = "prompt-coach-results.txt"
HOW_MANY = 20
_OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_questions(path: Path) -> list:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def loaded_model() -> str:
    """The model Ollama is holding now, or "" if none."""
    with _OPEN.open(OLLAMA + "/api/ps", timeout=5) as r:
        rows = json.loads(r.read().decode("utf-8")).get("models") or []
    return str(rows[0].get("name") or "") if rows else ""


def answer(model: str, question: str) -> str:
    body = {"model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": question}]}
    req = urllib.request.Request(OLLAMA + "/api/chat", method="POST",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with _OPEN.open(req, timeout=600) as r:
        return str(json.loads(r.read().decode("utf-8"))["message"]["content"]).strip()


def pick(prompt: str, ask=input) -> str:
    while True:
        got = ask(prompt).strip().lower()
        if got in ("a", "b", "s"):
            return got
        print("Type a, b or s, then press Enter.")


def run(questions: list, rewrite, reply, *, ask=input, rng=None,
        clock=time.monotonic) -> list:
    """One row per question. `rewrite(q)` is the coach, `reply(q)` the model."""
    rng = rng or random.Random()
    rows = []
    for n, question in enumerate(questions, 1):
        print(f"\n===== Question {n} of {len(questions)} =====\n{question}")
        started = clock()
        better, note = rewrite(question)
        coach_secs = clock() - started
        if not better or better.strip() == question.strip():
            print(f"(No rewrite to compare: {note or 'the coach offered none'})")
            rows.append({"question": question, "rewrite": "", "winner": "no rewrite",
                         "coach_secs": coach_secs, "note": note})
            continue
        answers, secs = {}, {}
        sides = ["mine", "coach"]
        rng.shuffle(sides)
        for side in sides:
            started = clock()
            answers[side] = reply(question if side == "mine" else better)
            secs[side] = clock() - started
        for letter, side in zip("AB", sides):
            print(f"\n--- Answer {letter} ---\n{answers[side]}")
        got = pick("\nWhich answer is better? a, b, or s for same: ", ask)
        winner = "same" if got == "s" else sides["ab".index(got)]
        rows.append({"question": question, "rewrite": better, "winner": winner,
                     "coach_secs": coach_secs, "mine_secs": secs["mine"],
                     "coach_answer_secs": secs["coach"], "note": note})
    return rows


def mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def report(rows: list, model: str) -> str:
    def count(w):
        return sum(1 for r in rows if r["winner"] == w)

    compared = [r for r in rows if r["winner"] != "no rewrite"]
    out = [
        f"Prompt coach blind test, model {model}",
        f"Questions: {len(rows)}. Compared: {len(compared)}. "
        f"No rewrite offered: {count('no rewrite')}.",
        f"Coach's rewrite was better: {count('coach')}",
        f"Your own words were better: {count('mine')}",
        f"About the same: {count('same')}",
        f"Average wait for the coach: {mean([r['coach_secs'] for r in rows]):.1f} s",
        f"Average answer time, your words: {mean([r['mine_secs'] for r in compared]):.1f} s",
        f"Average answer time, rewrite: "
        f"{mean([r['coach_answer_secs'] for r in compared]):.1f} s",
        "",
    ]
    for n, r in enumerate(rows, 1):
        out += [f"{n}. [{r['winner']}] {r['question']}",
                f"   rewrite: {r['rewrite'] or '(none)'}"]
    return "\n".join(out) + "\n"


def main() -> int:
    qpath = Path.cwd() / QUESTIONS
    if not qpath.exists():
        qpath.write_text(
            f"# Write {HOW_MANY} questions of your own below, one on each line.\n"
            "# Use real ones you would ask Atlas, not made-up test ones.\n",
            encoding="utf-8")
        print(f"Made {qpath}. Write {HOW_MANY} questions in it, save, and run this again.")
        return 0
    questions = read_questions(qpath)
    if len(questions) < HOW_MANY:
        print(f"{qpath} has {len(questions)} questions. It needs {HOW_MANY}.")
        return 1

    sys.path.insert(0, str(ROOT / "backend"))
    import jarvis_prompt_coach as coach
    coach.enabled = lambda: True          # this test only; your switch is not touched
    # The coach's own "is this model on this PC" check needs a file only the
    # installed Atlas has. Here the address is fixed to 127.0.0.1 and a cloud
    # model is refused by name below, so that check is replaced.
    coach._local_check = lambda url, model: ""

    try:
        model = loaded_model()
    except OSError:
        print("Ollama did not answer on this PC. Start Atlas, then run this again.")
        return 1
    if "cloud" in model.lower():
        print(f"{model} is a cloud model. This test only runs on a model on this PC.")
        return 1
    if not model:
        print("No model is loaded. Send Atlas one message, then run this again.")
        return 1

    def rewrite(q):
        try:
            got = coach.coach(q, url=OLLAMA, model=model)
        except coach.Refused as exc:
            return "", str(exc)
        return got["suggestion"], got.get("suggestion_note", "")

    print(f"Using {model}. Warming it up first, so loading is not timed.")
    answer(model, "Say ok.")
    rows = run(questions[:HOW_MANY], rewrite, lambda q: answer(model, q))
    text = report(rows, model)
    out = Path.cwd() / RESULTS
    out.write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"Saved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
