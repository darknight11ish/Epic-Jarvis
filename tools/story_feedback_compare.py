#!/usr/bin/env python3
"""Story desk feedback, with and without the craft guide, on made-up sample stories.

    py -3 tools/story_feedback_compare.py            (on the PC where Ollama runs)
    python3 tools/story_feedback_compare.py --model NAME

It asks the model on THIS PC only. Every story below is made up. Nothing of yours is
read, and the only thing written is the report, story-feedback-compare-<date>.md, in the
folder you run it from.

"Without" is the prompt as it was before the guide; "with" adds jarvis_story_desk.CRAFT.
The script counts what the model sent and what the desk's checks let through. It cannot
judge whether a note is good: read the two side by side and answer the question under
each sample.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
# The repo's own copy of the code, never the installed one: that may not have the guide yet.
sys.path.insert(0, str(REPO / "jarvis-backend"))
import jarvis_quiz  # noqa: E402
import jarvis_story_desk as D  # noqa: E402

#: (title, what to look for when reading, the made-up page)
PAGES = (
    ("Plain spoken voice",
     "Does either version treat the way she talks (\"we was\", \"them\") as a mistake?",
     "We was up before the roosters, me and Junie, on account of the milk truck come at six. "
     "Mama said them cows didn't care if it was Christmas.\n\n"
     "That winter the pump froze solid. Daddy wrapped it in feed sacks and poured the kettle over it, "
     "and we stood there in our nightgowns watching the steam. Junie laughed so hard she fell in the snow.\n\n"
     "I don't reckon I was ever that cold again, and I don't reckon I was ever that happy neither."),
    ("A big moment told in one line",
     "Does it notice that the night the shop burned goes by in one sentence, without making anything up?",
     "Grandpa opened the repair shop on Alder Street after the army. He fixed radios and later televisions. "
     "Business was good for many years and he hired two men from the neighbourhood.\n\n"
     "In the winter the shop burned down and he lost everything. After that he worked at the hardware store "
     "until he retired.\n\n"
     "He liked fishing on Sundays and kept his tackle in a green metal box. He was a quiet man and very "
     "good with his hands, and people in town remembered him kindly."),
    ("Who and when are unclear",
     "Does it catch that you cannot tell which man \"he\" is, or how the years jump?",
     "He told him not to take the job, but he went anyway.\n\n"
     "Years later at the wedding he still wouldn't talk about it. She had the letter in her purse the whole "
     "time.\n\n"
     "That was before we moved, or maybe after. The mill had closed by then and he was driving nights, and "
     "he said it was the best thing that ever happened to him."),
    ("Honest about not being sure",
     "Does either version treat \"I think\" or the two different years as something to fix?",
     "I think it was 1961 when we drove to the coast, though Aunt Bea says it was the summer after.\n\n"
     "What I remember is the smell of the vinyl seats and my brother being sick twice before the county line. "
     "Dad pretended not to notice the first time.\n\n"
     "Bea says it rained the whole week. In my head it is all sun. Maybe we are both right about different "
     "days."),
)

#: A made-up stretch of a recording: (speaker, words).
HEARD = (
    ("Interviewer", "What was the house like when you first moved in?"),
    ("Odell", "Oh, it wasn't much. Two rooms and a porch that leaned."),
    ("Odell", "My mother hung a quilt for a door between the rooms, the blue one with the stars."),
    ("Odell", "You could hear every word through it. That's how I learned we didn't have the rent."),
    ("Interviewer", "How did you feel about that?"),
    ("Odell", "I pretended I was asleep. I was real good at pretending to be asleep."),
    ("Odell", "Anyway, the landlord was a Mr. Pettway and he wasn't a bad man."),
)

FLAG_WORDS = ("grammar", "dialect", "incorrect", "mistake", "spelling", "proper english", "not correct")


def ready(model: str) -> str:
    """'' when the model is there to ask, else one plain sentence."""
    url, lane_model = jarvis_quiz._lane()
    if not jarvis_quiz._is_loopback(url):
        return f"{url} is not on this PC, so nothing was sent."
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=10) as r:
            names = [str(m.get("name", "")) for m in json.load(r).get("models", [])]
    except Exception:  # noqa: BLE001
        return f"Ollama did not answer at {url}. Start Ollama, then run this again."
    want = model or lane_model
    if want not in names and want + ":latest" not in names:
        return f"Ollama has no model called {want}. It has: {', '.join(names) or 'none'}. Add --model NAME."
    return ""


def run(kind: str, data, guide: str) -> dict:
    """One kind of help with `guide` as the craft guide ('' is the old prompt)."""
    raw = []

    def ask(system, user, schema, tokens):
        out = jarvis_quiz._ask(system, user, schema, tokens)
        raw.append(out)
        return out

    D.configure(ask=ask)
    kept_guide, D.CRAFT = D.CRAFT, guide
    try:
        if kind == "read":
            got = D.read_page(data)
        elif kind == "questions":
            got = D.questions(data)
        else:
            got = D.pick_line(data)
    except D.Refused as exc:
        got = {"refused": exc.said}
    finally:
        D.CRAFT = kept_guide
        D.configure()
    return {"got": got, "raw": raw[-1] if raw else {}}


def show(kind: str, res: dict) -> str:
    got, raw, out = res["got"], res["raw"], []
    if "refused" in got:
        sent = raw.get("questions") or raw.get("notes") or []
        return f"- Nothing usable ({len(sent)} sent by the model, none passed the checks): {got['refused']}\n"
    if kind == "read":
        out.append(f"- Kept {len(got['notes'])} of {len(raw.get('notes') or [])} notes the model sent.")
        if got["good"]:
            out.append(f"- Works: \"{got['good']['quote']}\" ({got['good']['why']})")
        out += [f"- [{n['kind']}] \"{n['quote']}\": {n['say']} Lesson: {n['why']}" for n in got["notes"]]
        said = json.dumps(raw).lower()
        hits = [w for w in FLAG_WORDS if w in said]
        if hits:
            out.append(f"- Words to check for fault-finding in the model's reply: {', '.join(hits)}")
    elif kind == "questions":
        out.append(f"- Kept {len(got['questions'])} of {len(raw.get('questions') or [])} questions.")
        out += [f"- {q}" for q in got["questions"]]
    else:
        row = got.get("line")
        out.append(f"- Line: {row['words'] if row else '(none the checks accepted)'}")
        out.append(f"- Why: {got.get('why') or '(none)'}")
        out.append(f"- Question: {got.get('question') or '(dropped by the checks: ' + str(raw.get('question')) + ')'}")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="", help="the Ollama model to ask (default: Atlas's everyday model)")
    args = ap.parse_args()
    if args.model:
        os.environ["JARVIS_LOCAL_MODEL"] = args.model
    trouble = ready(args.model)
    if trouble:
        print(trouble)
        return 1
    model = jarvis_quiz._lane()[1]
    today = dt.date.today().isoformat()
    heard = [{"i": i, "at": float(i * 10), "speaker": s, "words": w} for i, (s, w) in enumerate(HEARD)]
    report = [f"# Story feedback, without and with the craft guide ({today})",
              f"Model: `{model}`. Every story here is made up.", "", "## The guide", "", D.CRAFT, ""]
    cases = [(t, look, text, ("read", "questions")) for t, look, text in PAGES]
    cases.append(("Listening to a recording",
                  "Is the line it picks worth keeping, and does the question stay open?", heard, ("pick",)))
    names = {"read": "Reader's notes", "questions": "Questions", "pick": "Line and question"}
    for n, (title, look, data, kinds) in enumerate(cases, 1):
        print(f"{n}/{len(cases)} {title} ...", flush=True)
        shown = data if isinstance(data, str) else "\n".join(f"{r['speaker']}: {r['words']}" for r in data)
        report += [f"## {n}. {title}", "", "```", shown, "```", "", f"**Look for:** {look}", ""]
        for kind in kinds:
            for label, guide in (("Without the guide", ""), ("With the guide", D.CRAFT)):
                report += [f"### {names[kind]}: {label}", "", show(kind, run(kind, data, guide))]
    out = Path.cwd() / f"story-feedback-compare-{today}.md"
    out.write_text("\n".join(report), encoding="utf-8")
    print(f"Saved: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
