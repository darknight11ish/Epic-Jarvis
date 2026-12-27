"""test_post_drafts.py - Facebook posts kept ready (2026-12-26;
backend/jarvis_post_drafts.py).

    python3 backend/test_post_drafts.py

What it proves, with a REAL scheduler (its own SQLite file, a still clock) and
a REAL drafts file in a temporary folder, through the chat fast path:

  - a draft is saved with its words exactly, long and many-lined ones too, and
    one ordinary reminder is set with NO card;
  - "show my ... post" answers with the post alone, so Copy takes only it;
  - "save that as a facebook post" keeps the answer above without its preamble
    and closing offer;
  - a group web address becomes the reminder's Open button;
  - editing, moving, posting and deleting keep the reminder in step;
  - nothing here posts anything, and other "post" sentences are left alone.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_post_drafts.py", "jarvis_schedule.py", "jarvis_quick.py",
                "jarvis_backup.py")

import jarvis_post_drafts as PD  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-posts-"))

#: A Saturday, at noon, on this PC's own clock.
NOW = _dt.datetime(2026, 12, 26, 12, 0).timestamp()


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class World:
    def __init__(self):
        n = len(os.listdir(_TMP))
        self.cards = []
        os.environ["JARVIS_POSTS_DB"] = str(_TMP / f"posts-{n}.db")
        self.path = _TMP / f"sched-{n}.db"
        self.sched = S.Scheduler(self.path, clock=lambda: NOW,
                                 gate=lambda *a, **k: self.cards.append(a),
                                 tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                                 publish=lambda k, d: None)

    def say(self, text, messages=None):
        """(intent name or None, reply)."""
        res = Q.answer(text, sched=self.sched, now=NOW, messages=messages)
        return (res.intent, res.reply) if res else (None, "")

    def jobs(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            rows = [dict(r) for r in c.execute("SELECT * FROM jobs WHERE state = 'active'")]
        finally:
            c.close()
        return rows


def _at(row):
    return _dt.datetime.fromtimestamp(row["due"])


def t_a_draft_and_its_reminder():
    w = World()
    name, reply = w.say("draft a facebook post for the Garden Club group on Saturday at 10: "
                        "Plant sale Sunday! Bring a bag and a friend.")
    check("saved by code, no model", name == "post_drafts", f"{name!r}")
    check("...saying Atlas posts nothing", "I won't post anything" in reply, reply)
    jobs = w.jobs()
    check("one reminder next Saturday at 10, and no card",
          len(jobs) == 1 and _at(jobs[0]) == _dt.datetime(2027, 1, 2, 10, 0) and not w.cards,
          repr([_at(j) for j in jobs]))
    check("the reminder says how to get the words, not the words",
          "show my Garden Club post" in jobs[0]["text"] and "Plant sale" not in jobs[0]["text"],
          jobs[0]["text"])
    _, shown = w.say("show my Garden Club post")
    check("the post comes back alone", shown == "Plant sale Sunday! Bring a bag and a friend.",
          repr(shown))


def t_long_many_lined_and_awkward_ones():
    w = World()
    body = "Water is off today.\n\nBring your own, and tell your neighbours. " + "More. " * 90
    name, _ = w.say("Draft a Facebook post for Allotment tomorrow at 18:30 with picture "
                    "plants.jpg: " + body)
    check("a long many-lined post with a time holding a colon is read", name == "post_drafts",
          f"{name!r}")
    post = PD.find("allotment")
    check("...kept word for word", post and post["body"] == body.strip(), repr(post))
    check("...with the picture's name, said in the reminder",
          post["picture"] == "plants.jpg" and "Picture: plants.jpg." in w.jobs()[0]["text"],
          w.jobs()[0]["text"])
    w.say("draft a facebook post for Chess on 3 January at 6pm "
          "https://www.facebook.com/groups/12345: Meet Monday")
    chess = PD.find("chess")
    job = next(j for j in w.jobs() if "Chess" in j["text"])
    action = json.loads(job["action_json"] if "action_json" in job else
                        next(v for v in job.values()
                             if isinstance(v, str) and '"open-webpage"' in v))
    check("a group address is the reminder's Open button and not part of the words",
          chess["body"] == "Meet Monday" and action["url"] == "https://www.facebook.com/groups/12345"
          and _at(job) == _dt.datetime(2027, 1, 3, 18, 0), f"{chess!r} {action!r}")


def t_save_that():
    w = World()
    messages = [{"role": "user", "content": "write me a post about our bake sale"},
                {"role": "assistant", "content": "Here's a draft for you:\n\n\"Bake sale "
                 "Saturday!\nCome along.\"\n\nLet me know if you want it shorter."}]
    w.say("save that as a facebook post for Bake Club tomorrow at 9", messages)
    post = PD.find("bake club")
    check("the answer above is kept without its preamble, quotes or closing offer",
          post and post["body"] == "Bake sale Saturday!\nCome along.", repr(post))
    _, reply = w.say("save that as a facebook post for Chess tomorrow at 9", [])
    check("with nothing above, it says so", "no answer just above" in reply, reply)


def t_edit_move_post_delete():
    w = World()
    w.say("draft a facebook post for Garden Club on Saturday at 10: Old words")
    w.say("change the Garden Club post to: New words: with a colon")
    check("edited", PD.find("garden club")["body"] == "New words: with a colon")
    w.say("move the Garden Club post to tomorrow at 9")
    jobs = w.jobs()
    check("moved, still one reminder",
          len(jobs) == 1 and _at(jobs[0]) == _dt.datetime(2026, 12, 27, 9, 0),
          repr([_at(j) for j in jobs]))
    _, bad = w.say("move the Garden Club post to sometime soon")
    check("an unreadable time moves nothing", "moved nothing" in bad and len(w.jobs()) == 1, bad)
    w.say("draft a facebook post for Chess: Meet Monday")
    check("no time, no reminder", len(w.jobs()) == 1)
    _, both = w.say("show my facebook post")
    check("with two waiting, it lists them", "Facebook drafts waiting (2)" in both, both)
    _, again = w.say("draft a facebook post for Chess: Other words")
    check("a second draft for one group does not replace the first",
          "already have a draft" in again and PD.find("chess")["body"] == "Meet Monday", again)
    w.say("I posted the Garden Club post")
    check("posted: draft and reminder cleared", PD.find("garden club") is None and not w.jobs())
    w.say("delete the Chess post")
    check("deleted", PD.list_all() == [])


def t_other_post_sentences_are_left_alone():
    w = World()
    w.say("draft a facebook post for Chess: Meet Monday")
    for said in ("delete the blog post", "delete the post", "show me the post",
                 "draft a facebook post about cats", "read my latest post office letter",
                 "remind me to post the parcel tomorrow"):
        name, _ = w.say(said)
        check(f"left alone: {said}", name != "post_drafts", repr(name))


def t_backed_up():
    import jarvis_backup
    check("drafts are in the encrypted backup", "post-drafts.db" in jarvis_backup.SOURCE_DBS)


def t_said_without_punctuation():
    w = World()
    w.say("draft a facebook post for Garden Club on Saturday at 10 saying bring snacks")
    post = PD.find("Garden Club")
    check("a post said in one breath is kept", post and post["body"] == "bring snacks" and post["due"], post)
    w.say("change the Garden Club post to say see you at noon")
    check("its words change by saying", PD.find("Garden Club")["body"] == "see you at noon", PD.list_all())
    w.say("make the Garden Club post say bring a chair")
    check("in either wording", PD.find("Garden Club")["body"] == "bring a chair", PD.list_all())
    w.say("rename the Garden Club post to Garden Society")
    check("a draft can be moved to another group",
          PD.find("Garden Society") is not None and PD.find("Garden Club") is None, PD.list_all())


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:                                   # noqa: BLE001
                FAILED.append(name)
                print(f"FAIL  {name} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
