"""The job helper's chat door (jarvis_quick): strict phrases, off by default, local only.

    python3 test_job_hunt_door.py
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py")
require_shipped("jarvis_job_hunt.py")
import jarvis_quick as Q  # noqa: E402
import jarvis_job_hunt as J  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = tempfile.mkdtemp()
os.environ["JARVIS_JOB_VAULT"] = os.path.join(tmp, "v.json")
os.environ["JARVIS_JOB_TRACKER"] = os.path.join(tmp, "t.json")
STATE = {"on": False}
J.enabled = lambda framework=None: STATE["on"]          # the switch, without a settings file
_real = J.track_add
J.track_add = lambda c, r, s="found", url="", framework=None: _real(c, r, s, url, framework={"jobs": {"enabled": "on"}})
_rs, _rt = J.vault_set, J.track_set
J.vault_set = lambda **k: _rs(framework={"jobs": {"enabled": "on"}}, **k)
J.track_set = lambda i, s, framework=None: _rt(i, s, {"jobs": {"enabled": "on"}})


def run(text):
    i = Q._job_hunt_phrase(text)
    return None if i is None else Q._run_job_hunt(i.f)


for text, do in [("I applied to Support Analyst at Acme", "add"), ("I've applied for the data role at Globex Ltd.", "add"),
                 ("track job: Analyst at Initech", "add"), ("show my job tracker", "list"),
                 ("mark Acme as replied", "mark"), ("forget my resume", "forget"),
                 ("save my resume: Sam Lee, Support Analyst at Brightwater 2019-2022, Excel", "save")]:
    i = Q._job_hunt_phrase(text)
    check(f"recognised: {text[:40]}", i is not None and i.f["do"] == do, repr(i))
for text in ["is this job real?", "I applied the brakes at the lights", "what is my resume", "show my tasks",
             "I applied to the bank", "write me a cover letter", "", "save my resume"]:
    check(f"not ours: {text!r}", Q._job_hunt_phrase(text) is None)
check("a long message is never a tracker phrase", Q._job_hunt_phrase("I applied to " + "x" * 400 + " at Acme") is None)
check("job_check still gets its own question", Q._job_check_question("is this job at Acme real?") is not None)

r = run("I applied to Support Analyst at Acme")
check("off: refused in plain words, nothing written", "switched off" in r.reply and not Path(J.tracker_path()).exists())
check("off: listing also says off", "switched off" in run("show my job tracker").reply)
STATE["on"] = True
r = run("I applied to Support Analyst at Acme")
check("on: added as applied", "Support Analyst at Acme as applied" in r.reply and r.private, r.reply)
check("on: listed", "Support Analyst at Acme: applied" in run("show my job tracker").reply)
check("mark by company", "now replied" in run("mark Acme as replied").reply)
check("mark of an unknown one is said", "do not have" in run("mark Zed as offer").reply)
check("save a resume", "Saved on this PC only" in run("save my resume: Sam Lee, Support Analyst at Brightwater 2019-2022").reply)
check("vault holds it", J.vault_get()["resume"].startswith("Sam Lee"))
check("forget deletes it", "Deleted" in run("forget my resume").reply and J.vault_get()["resume"] == "")
check("intent is read-only for 'cancel that' and the file names no sender",
      "job_hunt" in Q.READ_ONLY_INTENTS)

# tailoring by chat
POST = "Support analyst wanted. Answer tickets, train new staff, use Excel. " * 2
J.vault_set(resume="Sam Lee\nSupport Analyst at Brightwater Ltd, 2019-2022. Cut backlog by 30% using Excel.")
i = Q._job_hunt_phrase("tailor my resume to this job: " + POST)
check("tailor phrase recognised", i is not None and i.f["do"] == "tailor" and i.f["posting"].startswith("Support"))
_it = Q._match("tailor my resume to this job: " + POST + " This is a legit job, not a scam.", 1_800_000_000.0)
check("a posting that says legit/scam still reaches tailoring, not the job check",
      _it is not None and _it.name == "job_hunt", repr(_it))
check("a short or empty posting is not ours", Q._job_hunt_phrase("tailor my resume to this job: hi") is None)
_orig_tailor = J.tailor
J.tailor = lambda posting, model, framework=None: _orig_tailor(posting, model, {"jobs": {"enabled": "on"}})
J.local_model = lambda prompt: "Support Analyst at Brightwater Ltd (2019-2022). Cut backlog by 30% using Excel."
r = Q._run_job_hunt(i.f)
check("honest draft comes back, says it is a draft, private", "Brightwater" in r.reply and "I have not sent or saved" in r.reply and r.private)
J.local_model = lambda prompt: "Support Analyst at Brightwater Ltd. Cut backlog by 90% using Python at Globex Corp."
r = Q._run_job_hunt(i.f)
check("an inflated draft lists what to check", "Check: 90%" in r.reply and "Check: Python" in r.reply and "Check: Globex" in r.reply, r.reply)


def _down(prompt):
    raise RuntimeError("no model")


J.local_model = _down
r = Q._run_job_hunt(i.f)
check("a dead model gives a plain message and no draft", "could not write a draft" in r.reply and "Brightwater" not in r.reply, r.reply)
STATE["on"] = False
check("off: tailoring is refused", "switched off" in Q._run_job_hunt(i.f).reply)
import inspect

LONG_RESUME = "save my resume: Sam Lee\nSupport Analyst at Brightwater Ltd 2019-2022\n" + "Cut backlog by 30% using Excel. " * 30
_it = Q._match(LONG_RESUME, 1_800_000_000.0)
check("a long, many-lined resume reaches the door", _it is not None and _it.name == "job_hunt" and _it.f["do"] == "save", repr(_it))
_it = Q._match("tailor my resume to this job:\nSupport analyst wanted.\n" + "Train staff and use Excel. " * 30, 1_800_000_000.0)
check("a long, many-lined posting reaches tailoring", _it is not None and _it.f["do"] == "tailor")
check("other long text is still left to the model", Q._match("Dear team, " + "hello there friend. " * 40, 1_800_000_000.0) is None)
# shortlist doors
import jarvis_job_shortlist as JS  # noqa: E402
STATE["on"] = True
_rp = J.profile_set
J.profile_set = lambda key, terms, framework=None: _rp(key, terms, {"jobs": {"enabled": "on"}})
SM = {"m": "off"}
JS.mode = lambda framework=None: SM["m"]
check("find me jobs is NOT claimed while the shortlist is off", Q._job_hunt_phrase("find me jobs") is None)
check("set my job roles is ours", Q._job_hunt_phrase("set my job roles to Support Analyst, Helpdesk").f["do"] == "profile")
check("roles are saved", "Support Analyst, Helpdesk" in run("set my job roles to Support Analyst, Helpdesk").reply)
run("set my job avoid to night shift")
BLOCK = "rank these jobs: Support Analyst at Acme\nUse Excel daily.\n---\nWarehouse Operative\nNight shift, lifting.\n---\nGift card packer\nBuy gift cards and send the codes."
check("rank while off says off, with the setting named", "shortlist = \"paste\"" in run(BLOCK).reply)
SM["m"] = "paste"
r = run(BLOCK).reply
check("paste mode ranks, skips the avoided and the scam", r.index("Support Analyst at Acme") < r.index("SKIP") and r.count("SKIP") == 2, r)
check("find me jobs in paste mode points at pasting", "rank these jobs" in run("find me jobs").reply)
SM["m"] = "feeds"
check("feeds mode says plainly it is not connected", "not connected" in run("search for jobs for me").reply)
SM["m"] = "search"
r = run("find me jobs for me").reply
check("search mode says it is not connected and shows what it would search",
      "not connected" in r and "Support Analyst" in r and "-site:linkedin.com" in r, r)
_it = Q._match("rank these jobs:\nSupport Analyst\nbody text here\n---\nOther\n" + "more words " * 60, 1_800_000_000.0)
check("a long many-lined list reaches the door", _it is not None and _it.f["do"] == "rank")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
