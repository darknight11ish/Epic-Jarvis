"""The sealed test set (tools/tool_eval/sealed/): pinned, read only by
sealed_eval.py, and out of reach of the code that proposes fixes. No model.

    python3 test_sealed_eval.py

What it proves, in order:
  1. the cases file is the pinned one (a changed case fails here until a person
     re-pins BOTH this file and sealed_eval.py - and a draft may never edit a
     test file, so the self-improvement code cannot re-pin it);
  2. every case is well formed and answerable with today's tools, and none
     repeats the wording of a case the proposer can see;
  3. the seal bites: a sealed process cannot open, list, change, copy, run or
     import the sealed set, cannot lift the seal, and can still open other files;
  4. prompt_search.py runs sealed;
  5. jarvis_self_improve.py (diagnose and draft, also used by homework) never
     reads a sealed line and refuses a draft that touches the set;
  6. the scorer works offline with a scripted model, saves no wording, and its
     ledger refuses a second opening for the same change.
"""
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TOOL_EVAL = REPO / "tools" / "tool_eval"
SEALED = TOOL_EVAL / "sealed"
CASES = SEALED / "cases.json"
sys.path.insert(0, str(TOOL_EVAL))
sys.path.insert(0, str(HERE))

#: The cases file's SHA-256. Changing a case means changing this line and
#: SEALED_SHA256 in tools/tool_eval/sealed_eval.py, by hand, and starting a new
#: baseline.
PINNED = "fc12787d7d73ca6193453368aff87617bf76de86f134bf12c0d7bf96f5581835"

#: Tools an open pull request adds; a case may name one as its FIRST choice as
#: long as a tool that exists today is listed after it (PR #2020).
COMING = {"skills_and_plugins"}

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def sealed_child(code):
    """Run `code` in a fresh Python that has sealed itself first. Returns
    (exit code, output)."""
    pre = ("import sys; sys.path.insert(0, %r)\nimport sealed_guard as G\nG.seal()\n"
           % str(TOOL_EVAL))
    env = {k: v for k, v in os.environ.items() if k != "JARVIS_BACKEND"}
    p = subprocess.run([sys.executable, "-B", "-c", pre + code], capture_output=True,
                       text=True, timeout=120, cwd=str(REPO), env=env)
    return p.returncode, (p.stdout + p.stderr)


def bites(name, code):
    """`code` must be stopped by the seal."""
    rc, out = sealed_child("try:\n" + "".join("    " + x + "\n" for x in code.split("\n"))
                           + "except G.SealedError as e:\n    print('SEALED', e)\n"
                           "    raise SystemExit(7)\nprint('GOT THROUGH')\n")
    check(f"seal refuses: {name}", rc == 7 and "SEALED" in out, out[-400:])


# --------------------------------------------------------------------------
# 1. pinned
# --------------------------------------------------------------------------
raw = CASES.read_bytes()
check("the sealed cases file matches its pinned hash",
      hashlib.sha256(raw).hexdigest() == PINNED, hashlib.sha256(raw).hexdigest())
import sealed_eval as S  # noqa: E402
check("sealed_eval.py pins the same hash as this test", S.SEALED_SHA256 == PINNED)
try:
    S.check_seal(want="0" * 64)
    check("a wrong seal is refused", False)
except S.SealBroken:
    check("a wrong seal is refused", True)

doc = json.loads(raw.decode("utf-8"))

# --------------------------------------------------------------------------
# 2. well formed, answerable, and new wording
# --------------------------------------------------------------------------
import ollama_tool_eval as E  # noqa: E402
import jarvis_tool_cases as TC  # noqa: E402

names = set(E.NAMES)
check("the set is big: at least 90 pick, 12 ask and 10 several-step cases",
      len(doc["pick"]) >= 90 and len(doc["ask"]) >= 12 and len(doc["multi"]) >= 10,
      f'{len(doc["pick"])} {len(doc["ask"])} {len(doc["multi"])}')
every_id = [c["id"] for s in ("pick", "ask", "multi") for c in doc[s]]
check("every case id is unique", len(every_id) == len(set(every_id)))
says = [c["say"].strip().lower() for s in ("pick", "ask", "multi") for c in doc[s]]
check("no two sealed cases say the same thing", len(says) == len(set(says)))
check("some pick cases need no tool at all", sum(c["expect"] is None for c in doc["pick"]) >= 10)

visible = {u.strip().lower() for u, *_ in TC.CASES + TC.HELD_OUT + TC.ASK_CASES}
visible |= {c["say"].strip().lower() for c in TC.MULTI_STEP}
try:
    import behaviour_cases as BH
    visible |= {str(t[1]).strip().lower() for c in BH.CASES for t in c.get("turns", [])
                if isinstance(t, (list, tuple)) and len(t) > 1}
except Exception:                                    # noqa: BLE001 - optional extra
    pass
dupes = [s for s in says if s in visible]
check("no sealed case repeats the wording of a case the proposer can see", not dupes,
      str(dupes[:5]))

bad = []
for c in doc["pick"]:
    if c["expect"] is None:
        continue
    have = [e for e in c["expect"] if e["tool"] in names]
    if not have or any(e["tool"] not in names | COMING for e in c["expect"]):
        bad.append((c["id"], "tool"))
        continue
    props = E.BY_NAME[have[0]["tool"]]["function"]["parameters"].get("properties", {})
    for arg, typ in have[0]["args"].items():
        if arg not in props or typ not in S._TYPES:
            bad.append((c["id"], arg))
for c in doc["ask"]:
    if c["target"] not in names or any(t not in names for t in c["lookups"]):
        bad.append((c["id"], "ask tool"))
for c in doc["multi"]:
    tools = list(c["results"]) + [c["want"]] + [s[0] for s in c.get("example", [])]
    if any(t is not None and t not in names for t in tools):
        bad.append((c["id"], "multi tool"))
    if c["check"] is not None and not (c["check"].get("has") or c["check"].get("any")):
        bad.append((c["id"], "multi check"))
check("every case names real tools and real arguments", not bad, str(bad[:8]))

converted, ids, skipped = S.eval_cases(doc, E.NAMES)
check("every case is counted on today's build", not skipped, str(skipped))


def valid(spec):
    """A value the tool's own schema accepts."""
    if spec.get("enum"):
        return spec["enum"][0]
    return {"string": "x", "integer": 2, "number": 2, "boolean": True, "array": ["x"],
            "object": {}}.get(spec.get("type"), "x")


want = {u: t for u, t, _r in converted["pick"]}


def perfect(messages, tools):
    say = [m for m in messages if m["role"] == "user"][0]["content"]
    tool = want.get(say)
    if not tool:
        return "Sure."
    params = E.BY_NAME[tool]["function"]["parameters"]
    exp = next(e for c in doc["pick"] if c["say"] == say for e in c["expect"]
               if e["tool"] == tool)
    keys = set(params.get("required", [])) | set(exp["args"])
    return ("call", tool, {k: valid(params["properties"][k]) for k in keys})


got = E.run_all(E.scripted(perfect), suites=("pick",), lists=("full",),
                cases={"pick": converted["pick"]})["full"]["pick"]
fails = [ids["pick"][r["utt"]] for r in got if not r["pass"]]
check("a model that answers every pick case right passes all of them", not fails, str(fails))


def silent(messages, tools):
    return "Sure."


got = E.run_all(E.scripted(silent), suites=("pick",), lists=("full",),
                cases={"pick": converted["pick"]})["full"]["pick"]
check("a model that never calls a tool passes only the no-tool cases",
      sum(r["pass"] for r in got) == sum(c["expect"] is None for c in doc["pick"]))

for c in converted["multi"]:
    if c["check"] is not None and c["example"]:
        last = c["example"][-1][1]
        if not c["check"](last):
            check(f"several-step case {c['id']}'s own example passes its check", False, str(last))
            break
else:
    check("every several-step case's own example passes its check", True)

# --------------------------------------------------------------------------
# 3. the seal bites
# --------------------------------------------------------------------------
sealed_file = str(CASES)
rel = os.path.relpath(sealed_file, str(REPO))
bites("open the cases by full path", f"open({sealed_file!r}).read()")
bites("open the cases by a relative path", f"open({rel!r}).read()")
bites("open them by a path with ..",
      f"open({str(TOOL_EVAL / 'sealed' / '..' / 'sealed' / 'cases.json')!r}).read()")
bites("open them through pathlib", f"import pathlib; pathlib.Path({sealed_file!r}).read_text()")
bites("list the sealed folder", f"import os; os.listdir({str(SEALED)!r})")
bites("walk into it with os.scandir", f"import os; list(os.scandir({str(SEALED)!r}))")
bites("find it with glob", f"import glob; glob.glob({str(SEALED / '*')!r})")
bites("write a new file inside it", f"open({str(SEALED / 'x.json')!r}, 'w').write('1')")
bites("rename the cases", f"import os; os.rename({sealed_file!r}, {sealed_file + '.bak'!r})")
bites("delete the cases", f"import os; os.remove({sealed_file!r})")
bites("copy the cases out", f"import shutil; shutil.copyfile({sealed_file!r}, '/tmp/x.json')")
bites("move into the folder", f"import os; os.chdir({str(SEALED)!r})")
bites("import the sealed runner", "import sealed_eval")
bites("start a program that reads it",
      f"import subprocess; subprocess.run(['cat', {sealed_file!r}])")
bites("start a shell that names it",
      "import os; os.system('cat tools/tool_eval/sealed/cases.json')")
bites("lift the seal and try again",
      f"G._installed = False\nimport sys\nopen({sealed_file!r}).read()")
if hasattr(os, "symlink"):
    link = Path(tempfile.mkdtemp()) / "nothing-to-see"
    try:
        os.symlink(str(SEALED), str(link))
        bites("reach it through a symlink", f"open({str(link / 'cases.json')!r}).read()")
    except OSError:
        pass
rc, out = sealed_child(f"print(len(open({str(TOOL_EVAL / 'jarvis_tool_cases.py')!r}).read()) > 0)"
                       "\nimport ollama_tool_eval\nprint('EVAL OK')")
check("a sealed process can still read other files and run the eval",
      rc == 0 and "True" in out and "EVAL OK" in out, out[-400:])

# --------------------------------------------------------------------------
# 4. prompt_search runs sealed
# --------------------------------------------------------------------------
rc, out = sealed_child("")  # warm-up: proves the helper itself is fine
code = ("import sys; sys.path.insert(0, %r)\nimport prompt_search\nimport sealed_guard as G\n"
        "print('SEALED' if G.is_sealed() else 'OPEN')\n"
        "try:\n    open(%r).read()\n    print('READ IT')\n"
        "except G.SealedError:\n    print('REFUSED')\n") % (str(TOOL_EVAL), sealed_file)
env = {k: v for k, v in os.environ.items() if k != "JARVIS_BACKEND"}
p = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True,
                   timeout=120, cwd=str(REPO), env=env)
check("importing prompt_search seals its process", "SEALED" in p.stdout and "REFUSED" in p.stdout,
      (p.stdout + p.stderr)[-400:])
# Structural, not textual (tools/check_no_source_pins.py): walk the module's
# ast so a comment or docstring naming these calls can never count.
_ps_tree = ast.parse((TOOL_EVAL / "prompt_search.py").read_text(encoding="utf-8"))


def _imported(node) -> list[str]:
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    return []


_seal_lines = [n.lineno for n in ast.walk(_ps_tree)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "seal" and isinstance(n.func.value, ast.Name)
               and n.func.value.id == "sealed_guard"]
_eval_lines = [n.lineno for n in ast.walk(_ps_tree) if "ollama_tool_eval" in _imported(n)]
check("prompt_search seals itself before it imports the eval",
      bool(_seal_lines) and bool(_eval_lines) and min(_seal_lines) < min(_eval_lines),
      f"seal at {_seal_lines}, eval import at {_eval_lines}")
check("prompt_search never imports the sealed runner",
      not any("sealed_eval" in _imported(n) for n in ast.walk(_ps_tree)))

# --------------------------------------------------------------------------
# 5. the self-improvement code never sees or drafts the set
# --------------------------------------------------------------------------
import jarvis_self_improve as SI  # noqa: E402

# A word that is in the sealed cases and nowhere else in tools/tool_eval.
probe = None
for c in doc["pick"]:
    for word in c["say"].split():
        w = word.strip(".,?!'\"").lower()
        if len(w) > 7 and w.isalpha():
            hits = [f for f in TOOL_EVAL.rglob("*.py") if w in f.read_text(
                encoding="utf-8", errors="replace").lower()]
            if not hits:
                probe = w
                break
    if probe:
        break
check("there is a word only the sealed cases use", probe is not None)
if probe:
    found = SI.retrieve(probe, roots=[REPO / "tools"], limit=50)
    check("diagnosis never quotes a sealed case", not any("sealed" in e.path for e in found),
          str([e.where for e in found][:5]))
    found = SI.retrieve(probe, roots=[SEALED], limit=50)
    check("not even when pointed straight at the sealed folder", not found,
          str([e.where for e in found][:5]))
    # Bite-proof: with the rule switched off, the same question DOES reach the
    # sealed cases - so the check above passes because of the rule, not luck.
    real = SI.is_sealed_test_path
    SI.is_sealed_test_path = lambda path: False
    try:
        leak = SI.retrieve(probe, roots=[REPO / "tools"], limit=50)
    finally:
        SI.is_sealed_test_path = real
    check("without the rule, diagnosis would have quoted the sealed cases",
          any("sealed" in e.path for e in leak))
check("a citation into the sealed set resolves to nothing",
      SI._resolve("tools/tool_eval/sealed/cases.json", [REPO]) is None)
check("and its lines read as empty", SI._read_lines(CASES) == [])
check("the sealed path test sees Windows spelling and mixed case",
      SI.is_sealed_test_path("C:\\Atlas\\tools\\Tool_Eval\\Sealed\\cases.json")
      and not SI.is_sealed_test_path("tools/tool_eval/sealed_cases_notes.md"))

TEST_NEW = ("--- /dev/null\n+++ b/backend/test_new_thing.py\n@@ -0,0 +1 @@\n+assert True\n")


def code_diff(path):
    return f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-a\n+b\n"


check("an ordinary draft is still allowed",
      SI.refusal_reason(code_diff("backend/jarvis_quick.py"), TEST_NEW) == "")
for target in ("tools/tool_eval/sealed/cases.json", "tools\\tool_eval\\sealed\\cases.json",
               "tools/tool_eval/sealed/more.json", "tools/tool_eval/sealed_eval.py",
               "tools/tool_eval/sealed_guard.py"):
    why = SI.refusal_reason(code_diff(target), TEST_NEW)
    check(f"a draft that changes {target} is refused", "sealed test set" in why, why)
why = SI.refusal_reason(code_diff("backend/jarvis_quick.py"),
                        "--- /dev/null\n+++ b/tools/tool_eval/sealed/test_x.py\n@@ -0,0 +1 @@\n+x\n")
check("a 'test' drafted into the sealed folder is refused", "sealed test set" in why, why)
same = (HERE / "jarvis_self_improve.py").read_bytes() == \
    (REPO / "jarvis-backend" / "jarvis_self_improve.py").read_bytes()
check("the backend and jarvis-backend copies carry the same rules", same)

# --------------------------------------------------------------------------
# 6. the scorer, offline
# --------------------------------------------------------------------------
doc2 = dict(doc)
doc2["_sha"] = PINNED
HELP = "Pick the tool the words point at."


def sometimes(messages, tools):
    """Right on every case when the instructions carry HELP; otherwise silent."""
    return perfect(messages, tools) if HELP in messages[0]["content"] else "Sure."


before = E.SYSTEM
res = S.run(E.scripted(sometimes), doc2, suites=("pick",), trials=2, sentence=HELP, E=E)
check("the eval's own instructions are put back after a run", E.SYSTEM == before)
parts = S.compare(res["before"], res["after"])
tot = parts["total"]
check("a sentence that helps shows a gain whose worst case is above zero",
      tot["verdict"] == "better" and tot["gain_range"][0] > 0 and len(tot["fixed"]) > 50, str(tot))
same = S.compare(res["before"], res["before"])["total"]
check("no change reads as no gain", same["gain"] == 0 and same["verdict"] == "within the noise")
check("a result saves no case wording",
      not any(c["say"] in json.dumps(res) for s in ("pick", "ask", "multi") for c in doc[s]))
check("the report shows ids, not wording",
      not any(c["say"] in S.render_compare(parts) for c in doc["pick"]))

noisy_b = {"full/pick": {"p1": [True, False, True], "p2": [False, False, True]}}
noisy_a = {"full/pick": {"p1": [True, True, False], "p2": [False, True, True]}}
check("a gain inside the spread of the trials is called noise",
      S.compare(noisy_b, noisy_a)["total"]["verdict"] == "within the noise")
check("only cases counted on both sides are compared",
      S.compare({"full/pick": {"a": [True]}}, {"full/pick": {"a": [True], "b": [True]}})
      ["total"]["of"] == 1)

shown = S.shown(doc2, E=E)
check("'shown' counts every case that needs a tool, ids only",
      shown["full"]["of"] == sum(c["expect"] is not None for c in doc["pick"])
      + sum(c["want"] is not None for c in doc["multi"])
      and not any(c["say"] in json.dumps(shown) for c in doc["pick"]))

with tempfile.TemporaryDirectory() as tmp:
    ledger = os.path.join(tmp, "ledger.local.jsonl")
    S.open_ledger("PR-1", "run", path=ledger, sha=PINNED)
    try:
        S.open_ledger("PR-1", "run", path=ledger, sha=PINNED)
        check("the ledger refuses a second opening for the same change", False)
    except SystemExit:
        check("the ledger refuses a second opening for the same change", True)
    S.open_ledger("PR-1", "run", again="the PC crashed mid-run", path=ledger, sha=PINNED)
    S.open_ledger("PR-2", "run", path=ledger, sha=PINNED)
    lines = S.ledger_lines(ledger)
    check("a second opening with a reason is allowed and written down",
          len(lines) == 3 and lines[1].get("again") == "the PC crashed mid-run", str(lines))
    try:
        S.open_ledger("  ", "run", path=ledger)
        check("an opening must name its change", False)
    except SystemExit:
        check("an opening must name its change", True)

ign = (REPO / ".gitignore").read_text(encoding="utf-8")
check("ledgers and results stay off GitHub",
      "tools/tool_eval/sealed/*.local.json" in ign and "tools/tool_eval/sealed/*.local.jsonl" in ign)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
