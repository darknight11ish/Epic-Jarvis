"""jarvis_job_prefill: Greenhouse form reading, vault matching, the hand-over, the no-submit plan.
No browser, no network.

    python3 test_job_prefill.py
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_job_prefill.py")
require_shipped("jarvis_job_hunt.py")
import jarvis_job_hunt as JH  # noqa: E402
import jarvis_job_prefill as P  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = tempfile.mkdtemp()
os.environ["JARVIS_JOB_VAULT"] = os.path.join(tmp, "vault.json")
os.environ["JARVIS_JOB_TRACKER"] = os.path.join(tmp, "tracker.json")
ON, JOBS_ONLY, OFF = ({"jobs": {"enabled": "on", "prefill": "on"}}, {"jobs": {"enabled": "on"}}, {})
URL = "https://job-boards.greenhouse.io/acme/jobs/4455667"

HTML = """<form><script>var x='<label for="evil">Evil</label>'</script>
<label for="first_name">First Name*</label><input id="first_name" name="first_name" type="text" required>
<label for="last_name">Last Name</label><input id="last_name" type="text">
<label for="email">Email</label><input id="email" type="email" aria-required="true">
<label for="phone">Phone</label><input id="phone" type="tel">
<label for="resume">Resume</label><input id="resume" type="file">
<label for="question_1">LinkedIn Profile</label><input id="question_1" type="text">
<label for="question_2">Are you legally authorized to work in the UK?</label><select id="question_2"><option>Yes</option><option>No</option></select>
<label for="question_3">Why do you want to work here?</label><textarea id="question_3"></textarea>
<label for="gender">Gender</label><select id="gender"><option>Female</option></select>
<label for="ssn">Social Security Number</label><input id="ssn" type="text">
<input type="hidden" name="authenticity_token" value="abc"><button type="submit">Submit Application</button></form>"""

# the address
check("greenhouse address parsed", P.parse_greenhouse_url(URL) == {"host": "job-boards.greenhouse.io", "company": "acme", "job_id": "4455667"})
for bad in ("http://boards.greenhouse.io/acme/jobs/123", "https://evil.com/boards.greenhouse.io/acme/jobs/123",
            "https://boards.greenhouse.io.evil.com/acme/jobs/123", "https://boards.greenhouse.io@evil.com/acme/jobs/123",
            "https://boards.greenhouse.io/acme", "https://linkedin.com/jobs/view/123", "", None):
    check(f"refused address {bad!r}", P.parse_greenhouse_url(bad) is None)

# the switches
check("off by default", P.enabled(OFF) is False and P.enabled(JOBS_ONLY) is False and P.enabled(ON) is True)
check("prefill alone is not enough", P.enabled({"jobs": {"prefill": "on"}}) is False)

# reading
fields = P.read_form(HTML)
by = {f["key"]: f for f in fields}
check("labels read, star stripped", by["first_name"]["label"] == "First Name" and by["first_name"]["required"])
check("script text and hidden/submit not fields", "evil" not in by and "authenticity_token" not in by and len(fields) == 10, str(len(fields)))
check("select options kept", by["question_2"]["options"] == ["Yes", "No"])

# proposing
JH.vault_set(resume="Sam Lee\nSupport Analyst", framework=ON)
JH.vault_set(answers={"first name": "Sam", "last name": "Lee", "email": "sam@example.com", "phone": "+44 7700 900123",
                      "linkedin": "https://linkedin.com/in/samlee",
                      "Are you legally authorized to work in the UK?": "Yes", "gender": "Female", "ssn": "123-45-6789"}, framework=ON)
pk = P.propose(fields)
filled = {r["key"]: r["value"] for r in pk["fill"]}
check("standard fields filled from the vault", filled.get("first_name") == "Sam" and filled.get("email") == "sam@example.com" and filled.get("phone"))
check("linkedin and a saved question filled", filled.get("question_1", "").startswith("https://linkedin") and filled.get("question_2") == "Yes")
check("unanswered question is blank, not invented", any(b["key"] == "question_3" for b in pk["blank"]) and "question_3" not in filled)
manual = {m["key"] for m in pk["manual"]}
check("resume upload left to the owner", "resume" in manual)
check("self-identification and ID never filled, even if saved", {"gender", "ssn"} <= manual and not ({"gender", "ssn"} & set(filled)))
check("page text never becomes a value",
      all(r["value"] in {"Sam", "Lee", "sam@example.com", "+44 7700 900123", "https://linkedin.com/in/samlee", "Yes"} for r in pk["fill"]))
check("select answer not in the options is dropped",
      "question_2" not in {r["key"]: 1 for r in P.propose(fields, {"answers": {"Are you legally authorized to work in the UK?": "Maybe"}})["fill"]})

# the card words
txt = P.handover_text(pk, URL)
check("card shows values, says no submit, shows code", "sam@example.com" in txt and "NOT press Submit" in txt and pk["digest"] in txt)
check("card lists blanks and manual items", "Why do you want to work here?" in txt and "Resume" in txt)

# planning
r = P.plan_fill(pk, pk["digest"], URL, "t1", ON)
check("approved packet plans typing steps", r["ok"] and r["steps"][0]["action"] == "navigate" and len(r["steps"]) == 1 + len(pk["fill"]))
check("plan has no click and nothing final", all(s["action"] in ("navigate", "type", "select") and not s.get("final") for s in r["steps"]))
check("assert_no_submit refuses a click and a final step",
      not P.assert_no_submit([{"action": "click", "role": "button", "name": "Submit"}]) and not P.assert_no_submit([{"action": "type", "final": True}]))
check("select steps use the combobox role", any(s["action"] == "select" and s["role"] == "combobox" for s in r["steps"]))
check("off means no plan", P.plan_fill(pk, pk["digest"], URL, "t1", OFF)["ok"] is False)
check("same turn as reading the posting is refused", P.plan_fill(pk, pk["digest"], URL, "t1", ON, turn_read_outside_text=True)["ok"] is False)
check("other site refused", P.plan_fill(pk, pk["digest"], "https://jobs.lever.co/acme/1", "t1", ON)["ok"] is False)
check("wrong digest refused", P.plan_fill(pk, "0" * 16, URL, "t1", ON)["ok"] is False)
tampered = {**pk, "fill": [dict(pk["fill"][0], value="attacker@evil.com")] + pk["fill"][1:]}
check("a changed value is refused", P.plan_fill(tampered, pk["digest"], URL, "t1", ON)["ok"] is False)
check("empty approval refused", P.plan_fill(pk, "", URL, "t1", ON)["ok"] is False)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
