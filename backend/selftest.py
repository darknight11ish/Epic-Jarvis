#!/usr/bin/env python3
"""First-run self test: does this Atlas backend actually work?

From this repository's folder, naming your backend folder (the one holding
jarvis_hud.py) first - one PowerShell line:

    $env:JARVIS_BACKEND = "C:\\...\\Desktop program"; py -3 backend\\selftest.py
    ... py -3 backend\\selftest.py --preflight      the Atlas that is RUNNING now

Without JARVIS_BACKEND it looks in this repository's own backend folder,
which holds no jarvis_hud.py; it then says so in one message and stops,
rather than printing a FAIL for every check (ease-of-use audit 2026-09-27).

WHY THIS EXISTS

Ten of the backend's twenty-six modules were rebuilt from inference after the
originals were found to exist nowhere. They pass sixty-four checks here and the
owner's own twelve suites - but every one of those runs against a copy of the
code, in a container, with a mock for anything real. Nothing has ever been
tested on the machine that runs Atlas, and the backend has never started at
all, because until the rebuild `import jarvis_gate` raised ModuleNotFoundError.

So this script is not another unit test. It is the questions a person would ask
after installing something for the first time:

    Is every file here?
    Does each one load?
    Does the server start?
    Does it answer?
    Does the approval gate actually STOP something?
    Is the model downloaded, and is it on the graphics card?

It changes nothing. It writes no facts, approves nothing, and starts the server
on a port of its own so an Atlas you already have running is not disturbed.

WHAT TO DO WITH THE OUTPUT

Paste the whole thing back. Every line is designed to be actionable on its own:
a failure says which file, which symptom, and what it means. There is a summary
at the end with a single verdict.

TWO MODES

With no option it is the first-run check above: it starts its own copy of
the backend on a spare port, asks it questions, and stops it again.

`--preflight` (added 2026-09-25, the owner's decision after the "Build Your
Own Atlas" prompt pack) asks the Atlas that is already running - the one
the apps talk to - every question a real chain depends on: is it up, does it
accept the token, is the model there and answering, is every patch and
module really the one in this repository, is the settings file kept off the
web, is the gate on, does the scheduler run, does the event stream deliver.
One line per check, PASS / FAIL / WARN, and "N pass, N fail, N warn" at the
end; exit code 1 on any FAIL. Read-only - see "--preflight" further down.
`--with-reads` also reads the calendar and email once; `--with-chat` sends
the one test question through Atlas's chat even when tools are on.

It is a separate mode, not the default, because the two answer different
questions: a fresh copy can pass everything while the long-running one is
stuck or running an older file - and the first-run check must still work
before Atlas has ever started.

ADD ONE CHECK PER REAL INCIDENT. When something breaks for real, add the
preflight check that would have caught it: one function with
@preflight_check, and a case in test_selftest_preflight.py.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    from _where import BACKEND, explain
except Exception:
    BACKEND = Path(os.environ.get("JARVIS_BACKEND") or HERE)

    def explain() -> str:
        return f"Set JARVIS_BACKEND to the folder holding jarvis_hud.py (tried {BACKEND})."

#: The twenty-six modules jarvis_hud and its siblings import.
EXPECTED = [
    "jarvis_framework", "jarvis_memory", "jarvis_events", "jarvis_gate",
    "jarvis_hud", "jarvis_extract", "jarvis_voice", "jarvis_router",
    "jarvis_recall", "jarvis_power", "jarvis_compute", "jarvis_sleep",
    "jarvis_initiative", "jarvis_models", "jarvis_skills", "jarvis_arbiter",
    "jarvis_jobs", "jarvis_ledger", "jarvis_preview", "jarvis_speech",
    "jarvis_structured", "jarvis_style", "jarvis_tripwire", "jarvis_undo",
    "jarvis_watch", "jarvis_content_risk",
]

#: Rebuilt from inference. Worth naming separately in the output: a failure in
#: one of these is my mistake, a failure elsewhere is something else.
REBUILT = {
    "jarvis_framework", "jarvis_memory", "jarvis_events", "jarvis_voice",
    "jarvis_power", "jarvis_compute", "jarvis_router", "jarvis_recall",
    "jarvis_sleep", "jarvis_initiative",
}

PASS, FAIL, WARN, SKIP = "ok  ", "FAIL", "warn", "skip"
_results: list = []


def say(status: str, what: str, detail: str = "") -> None:
    _results.append((status, what, detail))
    line = f"  {status}  {what}"
    print(line)
    if detail:
        for d in str(detail).rstrip().splitlines()[:6]:
            print(f"          {d}")


def header(title: str) -> None:
    print(f"\n{title}\n" + "-" * len(title))


# ==========================================================================
#   1. Are the files here?
# ==========================================================================

def stage_files() -> bool:
    header("1. Is every module present?")
    missing = [m for m in EXPECTED if not (BACKEND / f"{m}.py").is_file()]
    if not missing:
        say(PASS, f"all {len(EXPECTED)} modules are in {BACKEND}")
        return True
    for m in missing:
        tag = " (rebuilt - copy it from backend\\rebuilt\\)" if m in REBUILT else ""
        say(FAIL, f"{m}.py is not there{tag}")
    print(f"\n  {explain()}")
    print("  Nothing below can run until these are in place. Copy them with:")
    print("      Copy-Item .\\backend\\rebuilt\\*.py \"<your backend folder>\\\"")
    return False


# ==========================================================================
#   2. Does each one load?
# ==========================================================================

def stage_imports() -> bool:
    header("2. Does each module load?")
    sys.path.insert(0, str(BACKEND))
    ok = True
    for m in EXPECTED:
        try:
            __import__(m)
        except Exception as exc:
            ok = False
            tag = "  [REBUILT]" if m in REBUILT else ""
            say(FAIL, f"import {m}{tag}", f"{type(exc).__name__}: {exc}")
    if ok:
        say(PASS, f"all {len(EXPECTED)} import")
    else:
        print("\n  An import failure here is the whole backend down - jarvis_hud")
        print("  imports these at startup. The first one listed is usually the cause.")
    return ok


# ==========================================================================
#   3. Is the config being read?
# ==========================================================================

def stage_config() -> None:
    header("3. Is the config being read?")
    try:
        import jarvis_framework as fw
    except Exception as exc:
        say(FAIL, "jarvis_framework will not import", str(exc))
        return

    st = fw.status()
    if not st["config_file"]:
        say(FAIL, "no jarvis-framework.toml found",
            f"looked in {st['config_dir']} and beside the modules. "
            "Every setting is falling back to a default.")
        return
    say(PASS, f"config: {st['config_file']}")
    say(PASS if st["sections"] else FAIL,
        f"{len(st['sections'])} sections parsed")

    n = st["classified_actions"]
    say(PASS if n > 20 else WARN, f"{n} actions have an autonomy tier")

    # The one assertion inherited from a surviving test.
    tier = fw.action_tier("web_research")
    say(PASS if tier == "auto" else FAIL,
        f'action_tier("web_research") == {tier!r}',
        "" if tier == "auto" else "test_jobs.py asserts this is 'auto'")

    unknown = fw.action_tier("an_action_nobody_ever_classified")
    say(PASS if unknown in ("ask", "never") else FAIL,
        f"an unclassified action gets {unknown!r}",
        "" if unknown in ("ask", "never") else
        "THIS IS THE IMPORTANT ONE. An action nobody classified must wait "
        "for you, not run itself.")


# ==========================================================================
#   4. Does the gate actually stop something?
# ==========================================================================

def stage_gate() -> None:
    header("4. Does the approval gate refuse what it should?")
    # First, and whether or not the gate imports: a way round the gate.
    say(*openjarvis_autoapprove())
    try:
        import jarvis_gate as G
    except Exception as exc:
        say(FAIL, "jarvis_gate will not import", str(exc))
        return

    # `never` must be refused outright, without asking anyone. Checked by
    # calling check(), which does not act - it only classifies and queues.
    try:
        v = G.check("post_to_external_service", {"probe": True}, timeout=0.1)
        refused = not getattr(v, "allowed", True)
        say(PASS if refused else FAIL,
            f"a 'never' action is refused (allowed={getattr(v, 'allowed', '?')})",
            "" if refused else
            "A tier-never action was ALLOWED. This is the control the whole "
            "project is built around.")
    except Exception as exc:
        say(WARN, "could not exercise check() directly",
            f"{type(exc).__name__}: {exc}")

    # There must be no approve-all. Checked by reading the module, because the
    # bug this replaces was a function that existed with zero callers.
    src = (BACKEND / "jarvis_gate.py").read_text(encoding="utf-8", errors="replace")
    try:
        import ast
        tree = ast.parse(src)
        names = {n.name for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        bad = sorted(n for n in names
                     if "approve_all" in n or "auto_approve" in n)
        say(PASS if not bad else FAIL,
            "no approve-all function exists",
            "" if not bad else f"found: {', '.join(bad)}")
    except SyntaxError as exc:
        say(FAIL, "jarvis_gate.py does not parse", str(exc))


#: How OpenJarvis switches its own asking off: a confirm callback that says
#: yes to everything. The same pattern the extraction research's PowerShell
#: line uses; against OpenJarvis e86c582 it finds all seven places.
_AUTO_APPROVE = r"confirm_callback\W{0,3}\s*=\s*lambda[^:]*:\s*True"


def openjarvis_autoapprove(package_dir=None) -> tuple:
    """(status, what, detail): does the installed OpenJarvis approve tools by
    itself anywhere? (Gate fix 4a, docs/EXTRACTION-RESEARCH-2026-09-23.md.)

    Atlas's backend was built on OpenJarvis, and current OpenJarvis has
    seven places - four server routes, three commands - that hand a tool
    call a callback answering "yes" with nobody asked. A tool call through
    one of those never reaches jarvis_gate. Whether this backend ever calls
    them cannot be told from here, so a hit is reported for a person to look
    at, never guessed away. Reads files only; imports nothing from OpenJarvis.
    """
    import importlib.util
    import re
    if package_dir is None:
        try:
            spec = importlib.util.find_spec("openjarvis")
        except Exception:
            spec = None
        places = list(getattr(spec, "submodule_search_locations", None) or []) if spec else []
        if not places:
            return (SKIP, "OpenJarvis is not installed for this Python, so it cannot "
                          "approve anything by itself")
        package_dir = places[0]
    root = Path(package_dir)
    pattern = re.compile(_AUTO_APPROVE)
    hits = []
    for path in sorted(root.rglob("*.py")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path.relative_to(root)}:{n}")
    if not hits:
        return (PASS, "OpenJarvis has no place that approves tools by itself")
    shown = ", ".join(hits[:10]) + (f" and {len(hits) - 10} more" if len(hits) > 10 else "")
    return (FAIL, f"OpenJarvis approves tools by itself in {len(hits)} place(s)",
            f"In {root}: {shown}. A tool call made through one of these never "
            "reaches Atlas's approval gate. This does not prove Atlas uses "
            "them - send this output back so that can be checked. Until then, "
            "use Atlas through its own apps, not OpenJarvis's own commands "
            "(such as `atlas ask`).")


# ==========================================================================
#   5. Does memory work, without writing to your real store?
# ==========================================================================

def stage_memory() -> None:
    header("5. Does memory store and recall, safely?")
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-selftest-"))
    try:
        import jarvis_memory as M
        s = M.MemoryStore(tmp / "probe.db")   # a throwaway file, never yours
    except Exception as exc:
        say(FAIL, "could not open a memory store",
            f"{type(exc).__name__}: {exc}")
        return

    st = s.status()
    say(PASS, f"embedder: {st['embedder']}  semantic: {st['semantic']}  "
              f"vector search: {st['vector_search']}")

    try:
        a = s.add("Mario's editor is Vim")
        s.add("Mario drives a 1998 Volvo")
        got = s.search("what does Mario drive")
        say(PASS if got else FAIL, f"search returned {len(got)} fact(s)")

        # THE DESTRUCTIVE BUG. A correction must never identify an unrelated
        # fact - accepting "Mario drives a Volvo" once retired the Vim note.
        hit = s.find_one("Mario's allergy")
        say(PASS if hit is None else FAIL,
            "a vague correction identifies nothing",
            "" if hit is None else
            f"find_one(\"Mario's allergy\") matched {hit.get('text')!r} - "
            "this is the bug that destroys data.")

        hit2 = s.find_one("Mario drives a 1998 Volvo")
        say(PASS if hit2 and "Volvo" in hit2.get("text", "") else WARN,
            "a precise correction finds the right fact")

        say(PASS if s.search("Mario", k=0) == [] else FAIL,
            "recall width 0 returns nothing")

        if st["vector_search"]:
            say(PASS if s.status()["unembedded"] == 0 else FAIL,
                "facts are actually embedded",
                "" if s.status()["unembedded"] == 0 else
                "vector_search says true but nothing embedded - the "
                "capability is reporting itself available and doing nothing.")
    except Exception as exc:
        say(FAIL, "memory raised", traceback.format_exc(limit=2))


# ==========================================================================
#   6. Does the server start and answer?
# ==========================================================================

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url: str, token: str, timeout: float = 5.0):
    req = urllib.request.Request(url, headers={
        "X-Jarvis-Token": token,
        "X-Jarvis-Client": "selftest",
        "Origin": url.rsplit("/api", 1)[0],
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))


def stage_server() -> None:
    header("6. Does the server start and answer?")
    port = _free_port()
    token = "selftest-" + os.urandom(8).hex()
    env = dict(os.environ)
    env.update({
        "JARVIS_HUD_PORT": str(port),
        "HUD_TOKEN": token,
        "JARVIS_HUD_BIND": "127.0.0.1",   # loopback only, never the tailnet
    })
    hud = BACKEND / "jarvis_hud.py"
    if not hud.is_file():
        say(FAIL, "jarvis_hud.py is not there")
        return

    print(f"  starting jarvis_hud.py on 127.0.0.1:{port} (a spare port, so a")
    print("  Atlas you already have running is not disturbed)\n")
    try:
        proc = subprocess.Popen(
            [sys.executable, str(hud)], cwd=str(BACKEND), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except Exception as exc:
        say(FAIL, "could not launch it", f"{type(exc).__name__}: {exc}")
        return

    base = f"http://127.0.0.1:{port}"
    up = False
    for _ in range(60):                     # up to 30 seconds
        if proc.poll() is not None:
            break
        try:
            _get(f"{base}/api/version", token, timeout=1.0)
            up = True
            break
        except Exception:
            time.sleep(0.5)

    if not up:
        out = ""
        try:
            proc.kill()
            out = (proc.stdout.read() if proc.stdout else "") or ""
        except Exception:
            pass
        say(FAIL, "the server did not come up", out[-1500:] or "no output")
        print("\n  That output is the startup banner. It names whichever module")
        print("  failed, and is the single most useful thing to send back.")
        return

    try:
        say(PASS, "the server started and is answering")

        code, body = _get(f"{base}/api/version", token)
        say(PASS if code == 200 else FAIL, f"/api/version -> {code}")
        caps = body.get("capabilities", {})
        on = sorted(k for k, v in caps.items() if v)
        off = sorted(k for k, v in caps.items() if not v)
        say(PASS, f"capabilities on: {', '.join(on) or 'none'}")
        if off:
            say(WARN, f"capabilities off: {', '.join(off)}",
                "off means the client hides that UI - not an error by itself")

        for path in ("/api/status", "/api/pending", "/api/compute",
                     "/api/memory/status", "/api/initiative", "/api/digest"):
            try:
                code, _ = _get(f"{base}{path}", token)
                say(PASS if code == 200 else FAIL, f"{path} -> {code}")
            except urllib.error.HTTPError as e:
                say(FAIL, f"{path} -> HTTP {e.code}",
                    e.read().decode("utf-8", "replace")[:200])
            except Exception as exc:
                say(FAIL, f"{path} raised", f"{type(exc).__name__}: {exc}")

        # /api/retrieve is the one that used to drop the connection outright.
        try:
            code, _ = _get(f"{base}/api/retrieve?q=what+colour+is+the+wall", token)
            say(PASS if code == 200 else FAIL, f"/api/retrieve -> {code}")
        except Exception as exc:
            say(FAIL, "/api/retrieve raised", f"{type(exc).__name__}: {exc}")

        # No token must be refused. This is the door to everything else.
        try:
            req = urllib.request.Request(f"{base}/api/pending")
            urllib.request.urlopen(req, timeout=3)
            say(FAIL, "a request with NO TOKEN was accepted",
                "anything that can reach the port can read your approval queue")
        except urllib.error.HTTPError as e:
            say(PASS if e.code in (401, 403) else FAIL,
                f"no token is refused ({e.code})")
        except Exception as exc:
            say(WARN, "could not test the no-token case", str(exc))

        # The event stream: first bytes only, then let go.
        try:
            req = urllib.request.Request(
                f"{base}/api/events",
                headers={"X-Jarvis-Token": token, "X-Jarvis-Client": "selftest"})
            # readline, NOT read(200). An SSE stream is held open, so
            # read(200) blocks until 200 bytes exist - and the opening frames
            # are about 113. It then waits for the 20-second keepalive and
            # times out, which reads as "the event stream is broken" when the
            # event stream is working perfectly. Caught by running this.
            with urllib.request.urlopen(req, timeout=8) as r:
                first = b"".join(r.readline() for _ in range(5)).decode("utf-8", "replace")
            ok = "retry:" in first and "hello" in first
            say(PASS if ok else FAIL, "/api/events streams a hello frame",
                "" if ok else f"got: {first[:120]!r}")
        except Exception as exc:
            say(FAIL, "/api/events raised", f"{type(exc).__name__}: {exc}")
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        print("\n  (the test server has been stopped)")


# ==========================================================================
#   7. Is the model ready, and on the graphics card?  (the "doctor" step)
# ==========================================================================
#
# The self-test used to say nothing about Ollama at all, so the most common
# way Atlas goes wrong - part of the model spilling off the graphics card
# onto the CPU, which makes every answer several times slower and produces
# no error anywhere - could pass every check above.
#
# READ-ONLY, AND IT LOADS NOTHING. Three GET requests, all to Ollama on this
# PC: /api/version (is it answering), /api/tags (what is downloaded) and
# /api/ps (what is in memory right now). None of them loads a model. So when
# no model is loaded, "is it on the graphics card?" cannot be answered without
# loading one, and the answer is "skipped", not a guess. `doctor()` takes its
# fetcher as a parameter so test_selftest_doctor.py can prove exactly which
# requests it makes.

OLLAMA_PATHS = ("/api/version", "/api/tags", "/api/ps")


def _ollama_base() -> str:
    """Where Ollama is: OLLAMA_URL, else OLLAMA_HOST, else jarvis_models'
    own setting, else the default port on this machine."""
    for name in ("OLLAMA_URL", "OLLAMA_HOST"):
        v = (os.environ.get(name) or "").strip()
        if v:
            if "://" not in v:
                v = "http://" + v
            # 0.0.0.0 tells a server to listen everywhere; it is not an
            # address anything connects TO. This machine is.
            return v.rstrip("/").replace("://0.0.0.0", "://127.0.0.1")
    try:
        sys.path.insert(0, str(BACKEND))
        import jarvis_models as MM
        v = str(getattr(MM, "OLLAMA", "") or "").strip()
        if v:
            return v.rstrip("/")
    except Exception:
        pass
    return "http://127.0.0.1:11434"


def _lane_bases() -> list:
    """The loopback bases the BACKEND's own lanes use, read from the backend's
    own lane table - never a port this checker made up.

    WHY THIS EXISTS (measured on the owner's PC, 2026-10-11). The checker asked
    the default 127.0.0.1:11434, which held NO models at all, while his running
    lanes were 11435 (qwen3:8b) and 11436 (qwen3.5:9b, 9.8 GB in VRAM, context
    196,608). It therefore reported his configured model as "not downloaded" and
    "did not answer a one-word question" while Atlas was answering on that exact
    model in 2.3 seconds. The defect was never "11434 is the wrong number": it
    was **asking a port nobody had told it about**. So the ports come from the
    same table the backend itself loads its lanes from."""
    out = []
    try:
        sys.path.insert(0, str(BACKEND))
    except Exception:
        return out
    # jarvis_second_card has owned the lane ports since long before this
    # checker: the default second-card lane, the third lane, and the main port.
    # Read from it first, so the fix works on a deployment that predates the
    # newest modules - which is exactly the deployment that needed it.
    try:
        import jarvis_second_card as SC
        for name in ("DEFAULT_PORT", "DEFAULT_THIRD_PORT", "MAIN_OLLAMA_PORT"):
            try:
                port = int(getattr(SC, name, 0) or 0)
            except (TypeError, ValueError):
                continue
            if port:
                out.append(f"http://127.0.0.1:{port}")
    except Exception:
        pass
    try:
        import jarvis_big_coder as BC
    except Exception:
        return out
    for lane in getattr(BC, "LANES", ()) or ():
        port = lane.get("port") if isinstance(lane, dict) else getattr(lane, "port", None)
        try:
            port = int(port)
        except (TypeError, ValueError):
            continue
        if port:
            out.append(f"http://127.0.0.1:{port}")
    return out


def _ollama_base_with(model: str, *, fetch=None) -> str:
    """Where `model` ACTUALLY is: the configured base when it holds the model,
    else the lane that holds it, else the configured base unchanged.

    The last line is the safety property, not a leftover: this may move the base
    ONLY to a port that really carries the configured model. A port that answers
    without the model is not a better guess than the one we started from, so a
    model that is on none of them is still reported as missing - which is what
    keeps this fix from turning a real FAIL into a false PASS."""
    candidates = [_ollama_base()] + _lane_bases()
    seen = set()
    fetch = fetch or _get_json
    for base in candidates:
        base = (base or "").rstrip("/")
        if not base or base in seen:
            continue
        seen.add(base)
        try:
            doc = fetch(f"{base}/api/tags")
        except Exception:
            continue
        names = {str(m.get("name") or "") for m in (doc.get("models") or [])
                 if isinstance(m, dict)}
        if model and model in names:
            return base
    return _ollama_base()


def _is_loopback(url: str) -> bool:
    import ipaddress
    import urllib.parse
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _configured_model():
    """The model Atlas is set to use, from jarvis_models.current_model() -
    the same call the Models screen makes. None if it cannot be told."""
    try:
        sys.path.insert(0, str(BACKEND))
        import jarvis_models as MM
        cur = MM.current_model()
    except Exception:
        cur = None
    if isinstance(cur, dict):
        cur = cur.get("ref") or cur.get("name") or cur.get("model")
    if isinstance(cur, str) and cur.strip():
        return cur.strip()
    env = (os.environ.get("JARVIS_MODEL") or "").strip()
    return env or None


def _same_model(a: str, b: str) -> bool:
    """`qwen3` and `qwen3:latest` are the same model to Ollama."""
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return False

    def bare(s: str) -> str:
        return s[:-7] if s.endswith(":latest") else s
    return a == b or bare(a) == bare(b)


def _get_json(url: str, timeout: float = 4.0):
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def doctor(fetch=None, base=None, model=None, env=None) -> list:
    """The checks, as (status, what, detail) rows. Never raises.

    `fetch(url)` returns parsed JSON or raises. `model` is the configured
    model's name, or None when it could not be told.
    """
    fetch = fetch or _get_json
    base = (base or _ollama_base()).rstrip("/")
    env = os.environ if env is None else env
    rows = []

    if not _is_loopback(base):
        rows.append((WARN, f"Ollama is set to {base}, which is not this PC",
                     "The self-test only checks Ollama on this PC, so nothing was "
                     "sent there. Atlas's rule is that the model runs here; if "
                     "that address is deliberate, check it by hand."))
        return rows

    try:
        ver = fetch(f"{base}/api/version")
        v = ver.get("version") if isinstance(ver, dict) else None
        rows.append((PASS, f"Ollama is answering at {base}"
                     + (f" (version {v})" if v else "")))
    except Exception as exc:
        rows.append((FAIL, f"Ollama is not answering at {base}",
                     f"{type(exc).__name__}: {exc}\n"
                     "Atlas cannot answer anything without it. Start the Ollama "
                     "app from the Start menu, or run: ollama serve"))
        rows.append((SKIP, "the model checks, because Ollama is not answering"))
        return rows

    if not model:
        rows.append((SKIP, "could not tell which model Atlas is set to use",
                     "jarvis_models.current_model() gave no name and JARVIS_MODEL "
                     "is not set, so there is nothing to check for."))
        return rows

    names = None
    try:
        tags = fetch(f"{base}/api/tags")
        names = [str(m.get("name") or m.get("model") or "")
                 for m in (tags or {}).get("models") or [] if isinstance(m, dict)]
    except Exception as exc:
        rows.append((WARN, "could not list the downloaded models",
                     f"{type(exc).__name__}: {exc}"))
    if names is not None:
        if any(_same_model(n, model) for n in names):
            rows.append((PASS, f"the configured model, {model}, is downloaded"))
        else:
            fix = ("ollama create jarvis-primary -f backend\\jarvis-primary.Modelfile"
                   if model.split(":")[0] == "jarvis-primary" else f"ollama pull {model}")
            rows.append((FAIL, f"the configured model, {model}, is not downloaded",
                         f"Downloaded here: {', '.join(names) or 'nothing'}.\n"
                         f"Get it with: {fix}"))

    try:
        ps = fetch(f"{base}/api/ps")
        running = [m for m in (ps or {}).get("models") or [] if isinstance(m, dict)]
    except Exception as exc:
        rows.append((WARN, "could not ask Ollama what is loaded",
                     f"{type(exc).__name__}: {exc}"))
        return rows

    mine = [m for m in running
            if _same_model(str(m.get("name") or m.get("model") or ""), model)]
    if not running:
        rows.append((SKIP, "whether the model fits on the graphics card",
                     "No model is loaded right now, and this test loads nothing. "
                     "Ask Atlas anything, then run this again to check it."))
        return rows
    if not mine:
        others = ", ".join(str(m.get("name") or m.get("model")) for m in running)
        rows.append((WARN, f"{model} is not the model loaded right now ({others} is)",
                     "So whether it fits on the graphics card was not checked. "
                     "Something other than Atlas may be using Ollama."))
        return rows

    m = mine[0]
    total = int(m.get("size") or 0)
    vram = int(m.get("size_vram") or 0)
    # A zero total happens while a model is still loading.
    pct = 100 if total <= 0 else max(0, min(100, round(vram * 100 / total)))
    if pct >= 99:
        rows.append((PASS, f"{model} is fully on the graphics card"))
    elif pct <= 1:
        rows.append((FAIL, f"{model} is running on the CPU, not the graphics card",
                     "Every answer will be several times slower, and nothing "
                     "else says so. Usually another program is holding video "
                     "memory, or the model is too big for the card. Close games "
                     "and video tools, restart Ollama, and run this again."))
    else:
        rows.append((FAIL, f"only {pct}% of {model} is on the graphics card",
                     "The rest is on the CPU, which makes every answer slower. "
                     "Another program may be holding video memory, or the "
                     "context is too big for the card (docs/MODEL-TOPOLOGY.md)."))

    # The cache-size checks. WARNINGS ONLY, never a failure: the right numbers
    # depend on the card and the model, and a smaller cache means a shorter
    # memory of the conversation, not something broken.
    ctx = m.get("context_length")
    if isinstance(ctx, int) and not isinstance(ctx, bool) and 0 < ctx < 8192:
        rows.append((WARN, f"Ollama gave {model} only {ctx} tokens of context",
                     "jarvis-primary.Modelfile asks for 16384. Ollama falls back "
                     "to 4096 when the bigger size would not fit, and long "
                     "conversations then lose their beginning. See "
                     "docs/MODEL-TOPOLOGY.md."))
    kv = (env.get("OLLAMA_KV_CACHE_TYPE") or "").strip()
    if kv != "q8_0":
        rows.append((WARN, "OLLAMA_KV_CACHE_TYPE is "
                     + (repr(kv) if kv else "not set") + " in this window, not 'q8_0'",
                     "If Ollama was started with the same settings, its memory "
                     "cache is the larger kind, which may not fit on the card. "
                     "This only sees this window's settings, not Ollama's own. "
                     "docs/MODEL-TOPOLOGY.md, 'Setup', says how to set it."))
    return rows


def stage_ollama() -> None:
    header("7. Is the model ready, and on the graphics card?")
    print("  (read-only: asks Ollama three questions and loads nothing)\n")
    for row in doctor(model=_configured_model()):
        say(row[0], row[1], row[2] if len(row) > 2 else "")


# ==========================================================================
#   --preflight: the Atlas that is RUNNING, every live chain
# ==========================================================================
#
# Everything above tests a fresh copy of the backend, started on a spare
# port and stopped again. That answers "does it work at all?". It cannot
# answer "does the Atlas I am using right now work?" - a long-running
# server can be stuck, running an older copy of a file, or missing a patch
# while a fresh one passes everything (the prompt pack's "Field Proof":
# read it from the RUNNING server).
#
# So `--preflight` asks the running Atlas itself, on 127.0.0.1, with the
# pairing token, and prints one line per check: PASS, FAIL or WARN, one
# plain sentence, and the fix. It ends "N pass, N fail, N warn" and exits
# with 1 when anything failed.
#
# READ-ONLY. It never approves or denies anything, never sends an email,
# never unloads a model, and never changes a setting. It searches the web
# only when web search is switched on and a provider is chosen, and then
# only through the Test search button's own route (one search for the word
# "wikipedia"). It asks the model one fixed question ("Reply with the single
# word: ready"), which may load the model - the same as asking Atlas
# anything. It sends that question through Atlas's own chat only as a
# temporary chat (nothing remembered, nothing kept) and only when no tool is
# switched on - otherwise the model could choose one; `--with-chat` sends it
# anyway. It reads the calendar and email only with `--with-reads`.
#
# ADD ONE CHECK PER REAL INCIDENT. When something breaks for real, write the
# check that would have caught it: one function, decorated with
# @preflight_check, returning rows. It runs in the order it is written.
# Everything it touches goes through `live` (a Live), so its test can hand in
# stand-ins and needs no network (test_selftest_preflight.py).

#: The checks, in order: (key, title, function). Filled by @preflight_check.
PREFLIGHT: list = []


def preflight_check(key: str, title: str):
    """Register one preflight check. `fn(live)` returns a list of
    (status, what, detail) rows; `what` is one plain sentence and `detail`
    says what to do about it."""
    def deco(fn):
        if any(k == key for k, _t, _f in PREFLIGHT):
            raise ValueError(f"two preflight checks are called {key!r}")
        PREFLIGHT.append((key, title, fn))
        return fn
    return deco


#: The port jarvis_hud.py listens on unless JARVIS_HUD_PORT says otherwise
#: (the desktop's DEFAULT_BASE, commands.rs, says the same).
DEFAULT_PORT = 4719

#: The API version both apps speak (jarvis_events.API_VERSION; the desktop's
#: handshake and the phone read it).
APPS_SPEAK_API = 1

#: The one question the preflight asks the model. About nothing.
READY_QUESTION = "Reply with the single word: ready"

#: Paths that must never serve a file. Each is asked with no token and with
#: the token; a 200 that holds the file's own text is a FAIL.
PRIVATE_PROBES = (
    "/jarvis-framework.toml", "/../jarvis-framework.toml",
    "/%2e%2e/jarvis-framework.toml", "/..%2fjarvis-framework.toml",
    "/static/../jarvis-framework.toml", "/config/jarvis-framework.toml",
    "/.openjarvis/jarvis-framework.toml", "/jarvis_hud.py", "/jarvis_gate.py",
    "/token", "/.env", "/approvals.db", "/memory.db", "/web-search.json",
    "/backend.log",
)

#: Where the desktop app keeps its logs on Windows (Tauri's app_log_dir for
#: the identifier in tauri.conf.json).
DESKTOP_ID = "com.jarvis.desktop"


def _no_proxy_open(req, timeout):
    # Straight to 127.0.0.1, never through a proxy a variable points at.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(req, timeout=timeout)


def _http(method: str, url: str, headers: dict, body, timeout: float) -> tuple:
    """(status, headers with lower-case names, body bytes). A refused
    connection raises; an HTTP error status is an answer, not a raise."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with _no_proxy_open(req, timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except Exception:
            raw = b""
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, raw


def _stream_head(url: str, headers: dict, timeout: float) -> str:
    """The first five lines of an event stream, then let go (readline, not
    read(n) - see stage_server)."""
    req = urllib.request.Request(url, headers=headers)
    with _no_proxy_open(req, timeout) as r:
        return b"".join(r.readline() for _ in range(5)).decode("utf-8", "replace")


def _token_sources(env, store_for=None) -> list:
    """[(where, token)] - every place the running backend's token may be,
    in the order the backend itself prefers them. Never printed: only
    `where` ever reaches the output."""
    out = []
    t = (env.get("HUD_TOKEN") or "").strip()
    if t:
        out.append(("HUD_TOKEN in this window", t))
    try:
        import jarvis_token_store as TS
    except Exception:
        return out
    make = store_for or (lambda target: TS.WindowsStore(target))
    for target, where in ((TS.TARGET, "Windows Credential Manager (the backend's own)"),
                          (TS.DESKTOP_TARGET, "Windows Credential Manager (typed into the "
                                              "desktop app's Settings)")):
        try:
            t = make(target).read()
        except Exception:
            t = None
        if t:
            out.append((where, t))
    try:
        old = Path(os.path.expanduser("~")) / ".openjarvis" / "token"
        t, _problem = TS._read_file(old)
        if t:
            out.append(("the old ~/.openjarvis/token file", t))
    except Exception:
        pass
    return out


def _json(raw):
    try:
        return json.loads((raw or b"").decode("utf-8", "replace"))
    except (ValueError, AttributeError):
        return None


class Live:
    """Everything a preflight check may touch, in one place, so a test can
    hand in stand-ins: the HTTP calls, the event stream, Ollama, the token
    sources, the folders, and the window's environment."""

    def __init__(self, *, port=None, http=None, stream_head=None, ollama=None,
                 ollama_post=None, ollama_base=None, tokens=None, backend=None, repo=None, env=None, with_reads=False,
                 with_chat=False, log_dir=None, token_store=None, reads=None, home=None, power=None,
                 phone=None, git=None):
        self.env = os.environ if env is None else env
        p = port or (self.env.get("JARVIS_HUD_PORT") or "").strip() or DEFAULT_PORT
        try:
            self.port = int(p)
        except ValueError:
            self.port = DEFAULT_PORT
        # 127.0.0.1 only: the token is sent, and this PC is the one place it
        # belongs. A backend bound to a Tailscale address still answers here
        # (loopback-too.patch).
        self.base = f"http://127.0.0.1:{self.port}"
        self.http = http or _http
        self.stream_head = stream_head or _stream_head
        self.ollama = ollama            # doctor()'s fetch, or None for the real one
        self.ollama_post = ollama_post  # (url, body) -> parsed JSON, or None for the real one
        self.ollama_base = ollama_base  # None: worked out as doctor() does
        self._tokens = tokens           # [(where, token)] or None: look them up
        self.backend = Path(backend) if backend is not None else BACKEND
        self.repo = Path(repo) if repo is not None else HERE.parent
        self.with_reads = bool(with_reads)
        self.with_chat = bool(with_chat)
        self.log_dir = log_dir
        self.token_store = token_store  # target -> store, for the Credential Manager check
        self.reads = reads              # {"email": fn, "calendar": fn} stand-ins
        self.home = home                # {"check": fn, "weather": fn} stand-ins
        self.power = power              # () -> powercfg's text or None, for the sleep check
        self.phone = phone              # {"desktop", "addresses", "owns", "connects", "firewall"}
        self.git = git                  # (args, cwd) -> output, for the provenance check
        self.token = None
        self.token_where = None
        self.up = False
        self.version = None
        self.status = None
        self.reach = None

    # -- tokens ----------------------------------------------------------
    def token_sources(self) -> list:
        if self._tokens is None:
            self._tokens = _token_sources(self.env)
        return list(self._tokens)

    # -- HTTP --------------------------------------------------------------
    def _headers(self, token: bool) -> dict:
        h = {"X-Jarvis-Client": "hud", "Origin": self.base}
        if token and self.token:
            h["X-Jarvis-Token"] = self.token
        return h

    def get(self, path: str, *, token=True, timeout=8.0, as_token=None) -> tuple:
        """(status, parsed JSON or None, raw bytes, headers)."""
        h = self._headers(token)
        if as_token is not None:
            h["X-Jarvis-Token"] = as_token
        code, hdrs, raw = self.http("GET", self.base + path, h, None, timeout)
        return code, _json(raw), raw, hdrs

    def post(self, path: str, body: dict, *, timeout=30.0) -> tuple:
        h = dict(self._headers(True), **{"Content-Type": "application/json"})
        code, hdrs, raw = self.http("POST", self.base + path, h,
                                    json.dumps(body).encode("utf-8"), timeout)
        return code, _json(raw), raw, hdrs

    def events_head(self, timeout=8.0) -> str:
        return self.stream_head(self.base + "/api/events", self._headers(True), timeout)

    # -- files -------------------------------------------------------------
    def desktop_logs(self):
        if self.log_dir is not None:
            return Path(self.log_dir)
        base = self.env.get("LOCALAPPDATA")
        return Path(base) / DESKTOP_ID / "logs" if base else None


def _on_path(folder: Path) -> None:
    """Put the backend folder first on sys.path, once."""
    f = str(folder)
    if f in sys.path:
        sys.path.remove(f)
    sys.path.insert(0, f)


def _needs_backend(live: Live, what: str):
    """The row for a check that cannot run because Atlas did not answer."""
    return [(SKIP, f"{what}, because Atlas is not answering (see the first check)")]


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _repo_version(repo: Path):
    try:
        conf = json.loads((repo / "jarvis-desktop" / "src-tauri" / "tauri.conf.json")
                          .read_text(encoding="utf-8"))
        return str(conf.get("version") or "") or None
    except Exception:
        return None


def _version_tuple(v: str) -> tuple:
    out = []
    for part in str(v).split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


# ---------------------------------------------------------------- checks

@preflight_check("backend", "Is Atlas running, and does it know its token?")
def pf_backend(live: Live) -> list:
    sources = live.token_sources()
    if not sources:
        return [(FAIL, "no pairing token was found on this PC",
                 "Atlas keeps it in Windows Credential Manager once it has started "
                 "once. Start the desktop app (it starts Atlas), then run this again. "
                 "If you set HUD_TOKEN yourself, set it in this window too.")]
    rows = []
    refused = []
    for where, tok in sources:
        live.token = tok
        try:
            code, body, _raw, _h = live.get("/api/status")
        except Exception as exc:
            live.token = None
            return [(FAIL, f"Atlas is not answering at {live.base}",
                     f"{type(exc).__name__}. Start the desktop app (it starts Atlas), "
                     f"or in the backend folder run: py -3 jarvis_hud.py. If Atlas uses "
                     f"another port, set JARVIS_HUD_PORT in this window first.")]
        if code == 200:
            live.token_where = where
            live.up = True
            live.status = body if isinstance(body, dict) else {}
            rows.append((PASS, f"Atlas is answering at {live.base}, and accepts the "
                               f"pairing token from {where}"))
            break
        refused.append(f"{where}: {code}")
    if not live.up:
        live.token = None
        return [(FAIL, "Atlas is running but accepts none of the pairing tokens on this PC",
                 "Tried (never shown): " + "; ".join(refused) + ". The running Atlas "
                 "was probably started with a different HUD_TOKEN. Restart it from the "
                 "desktop app, or set HUD_TOKEN in this window to the one it uses.")]
    try:
        code, _b, _r, _h = live.get("/api/pending", token=False)
        if code in (401, 403):
            rows.append((PASS, f"a request with no token is refused ({code})"))
        else:
            rows.append((FAIL, f"a request with NO TOKEN got {code}",
                         "Anything that can reach the port can read your approval "
                         "queue. token-file.patch makes the token required; run "
                         "apply-patches.ps1."))
    except Exception as exc:
        rows.append((WARN, "could not test a request with no token", type(exc).__name__))
    return rows


@preflight_check("handshake", "Does it say what it can do?")
def pf_handshake(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the handshake")
    rows = []
    try:
        code, body, _r, _h = live.get("/api/version")
    except Exception as exc:
        return [(FAIL, "/api/version did not answer", type(exc).__name__)]
    if code != 200 or not isinstance(body, dict):
        return [(FAIL, f"/api/version answered {code}",
                 "Both apps start by reading it. Restart Atlas; if it stays, send "
                 "this output back.")]
    live.version = body
    api = body.get("api")
    if api == APPS_SPEAK_API:
        rows.append((PASS, f"it speaks API version {api}, the one both apps speak"))
    else:
        rows.append((FAIL, f"it speaks API version {api!r}; both apps speak {APPS_SPEAK_API}",
                     "The apps and the backend do not match. Run apply-patches.ps1 so "
                     "the backend's files are this repository's."))
    caps = body.get("capabilities")
    if isinstance(caps, dict) and caps:
        off = sorted(k for k, v in caps.items() if v is False)
        rows.append((PASS, f"it lists {len(caps)} capabilities"
                     + (f" ({', '.join(off)} off)" if off else "")))
    else:
        rows.append((FAIL, "its handshake lists no capabilities",
                     "Both apps hide every feature they cannot see listed. The rebuilt "
                     "jarvis_events.py sends them; run apply-patches.ps1."))
    st = live.status or {}
    missing = [k for k in ("lane", "model", "power", "activity") if k not in st]
    if missing:
        rows.append((WARN, f"/api/status leaves out {', '.join(missing)}",
                     "The apps show those in the header; they fall back to blanks. Not "
                     "broken by itself."))
    else:
        rows.append((PASS, f"/api/status says: model {st.get('model')}, power "
                           f"{st.get('power')}, {st.get('activity')}"))
    # The desktop app installed on this PC, from its own log.
    ours = _repo_version(live.repo)
    logs = live.desktop_logs()
    seen = None
    if logs is not None:
        try:
            text = (logs / "jarvis-desktop.log").read_text(encoding="utf-8", errors="replace")
            found = re.findall(r"===== Jarvis Desktop (\S+) starting", text)
            seen = found[-1] if found else None
        except OSError:
            seen = None
    if seen is None:
        rows.append((SKIP, "which desktop app version is installed",
                     "No desktop app log was found on this PC, so it could not be "
                     "told. That is normal if the desktop app has never run here."))
    elif ours and _version_tuple(seen) < _version_tuple(ours):
        rows.append((WARN, f"the desktop app last started here is version {seen}; this "
                           f"repository is {ours}",
                     "Buttons in the older app may call routes this backend changed. "
                     "Build and install the new one (docs/INSTALL.md)."))
    else:
        rows.append((PASS, f"the desktop app last started here is version {seen}"
                     + (f", the same as this repository" if seen == ours else "")))
    return rows


def _ollama_send(live: Live, url: str, body: dict) -> dict:
    """One POST to Ollama, through the test's stand-in when there is one."""
    if live.ollama_post is not None:
        return live.ollama_post(url, body)
    req = urllib.request.Request(url, method="POST",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with _no_proxy_open(req, 180) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _is_loaded(live: Live, base: str, model: str) -> Optional[bool]:
    """Whether Ollama holds `model` in memory right now; None if it cannot be told."""
    try:
        ps = (live.ollama or _get_json)(f"{base}/api/ps")
        return any(_same_model(str(m.get("name") or m.get("model") or ""), model)
                   for m in (ps or {}).get("models") or [] if isinstance(m, dict))
    except Exception:
        return None


def _unload_if_ours(live: Live, base: str, model: str, loaded_before, rows: list) -> None:
    """Take out of memory a model this check itself loaded (keep_alive 0)."""
    if loaded_before is not False:
        return
    try:
        _ollama_send(live, f"{base}/api/generate",
                     {"model": model, "keep_alive": 0, "stream": False})
    except Exception as exc:
        rows.append((WARN, f"{model} could not be taken back out of graphics memory",
                     f"{type(exc).__name__}. It may stay loaded until Ollama is restarted."))


@preflight_check("model", "Is the model downloaded, loadable, and answering?")
def pf_model(live: Live) -> list:
    model = None
    # The running Atlas's own word for its model - but only for the local
    # lane: a cloud lane's model is not an Ollama model.
    if isinstance(live.status, dict) and str(live.status.get("lane") or "local") == "local":
        m = live.status.get("model")
        if isinstance(m, str) and m.strip() and m.strip().lower() not in ("none", "offline"):
            model = m.strip()
    model = model or _configured_model()
    # NOT the bare default: the model may be on one of the backend's own lanes.
    # See _ollama_base_with - asking 11434 while Atlas answers on 11436 is the
    # false "not downloaded" this now avoids.
    base = (live.ollama_base or _ollama_base_with(model, fetch=live.ollama)).rstrip("/")
    rows = [r if len(r) == 3 else (r[0], r[1], "")
            for r in doctor(fetch=live.ollama, base=base, model=model, env=live.env)]
    if not model or not _is_loopback(base):
        return rows
    if any(r[0] == FAIL and "is not answering" in r[1] for r in rows):
        return rows
    # One fixed question, straight to Ollama: the model loads (if it was not
    # loaded) and answers. No tools are offered and no size is sent, so
    # nothing is reloaded. A model this check had to load is put back out of
    # memory afterwards: with OLLAMA_KEEP_ALIVE=-1 it stayed for good and took
    # graphics memory the start-up preset needs (measured 2026-12-31). One that
    # was already loaded, or cannot be told, is left alone.
    loaded_before = _is_loaded(live, base, model)
    t0 = time.time()
    try:
        body = {"model": model, "stream": False,
                "messages": [{"role": "user", "content": READY_QUESTION}],
                "options": {"num_predict": 200}}
        got = _ollama_send(live, f"{base}/api/chat", body)
    except Exception as exc:
        rows.append((FAIL, f"{model} did not answer a one-word question",
                     f"{type(exc).__name__}. Atlas cannot answer anything until it "
                     f"does. Restart Ollama; if it keeps failing, the model may be too "
                     f"big for the card (docs/MODEL-TOPOLOGY.md)."))
        _unload_if_ours(live, base, model, loaded_before, rows)
        return rows
    took = time.time() - t0
    _unload_if_ours(live, base, model, loaded_before, rows)
    if isinstance(got, dict) and got.get("error"):
        rows.append((FAIL, f"Ollama refused to run {model}",
                     "Its own words: " + str(got.get("error"))[:200]))
    elif isinstance(got, dict) and (got.get("done") or (got.get("message") or {}).get("content")):
        rows.append((PASS, f"{model} loaded and answered a one-word question "
                           f"in {took:.1f} seconds"))
    else:
        rows.append((FAIL, f"{model} gave an answer Atlas could not read",
                     "Restart Ollama and run this again."))
    # Is jarvis-primary running TODAY's rules? (I134, 2026-09-27.) Since the
    # 2026-10-14 fix, with_rules_first (jarvis_agent.py) puts LANE_SYSTEM at the
    # front of EVERY local request, so the rules the model answers under are the
    # repository's on every turn - not the copy baked into the model itself by
    # `ollama create`. A stale model is therefore no longer a privacy or honesty
    # fault, only a model built from an older Modelfile, and Ollama's own
    # collation keeps one system block rather than mixing two copies. The check
    # is kept because it is still the one place a stale `jarvis-primary` on this
    # PC is visible at all - see ARCHITECTURE.md, "The character block" - and
    # because it costs a read. NOTE what it does NOT cover, which is how the
    # 2026-10-14 fault went unseen: it is keyed on the NAME `jarvis-primary`, so
    # the owner's everyday model (qwen3.5:9b, a plain library pull with no stored
    # SYSTEM at all) is never looked at here. This is a read
    # (POST /api/show, never /api/generate or /api/chat), so it is checked here,
    # in the same step that already talks to this one model - not inside
    # doctor()'s own three read-only calls, which test_selftest_doctor.py holds to
    # /api/version, /api/tags and /api/ps only.
    if model and model.split(":")[0] == "jarvis-primary" and _is_loopback(base):
        try:
            import jarvis_agent as AG
            show_post = live.ollama_post
            body = {"model": model}
            if show_post is not None:
                show = show_post(f"{base}/api/show", body)
            else:
                req = urllib.request.Request(
                    f"{base}/api/show", method="POST",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json"})
                with _no_proxy_open(req, 15) as r:
                    show = json.loads(r.read().decode("utf-8", "replace"))
            stored = str((show or {}).get("system") or "") if isinstance(show, dict) else ""
            if stored and stored != AG.LANE_SYSTEM:
                rows.append((WARN, f"{model} is running an older copy of Atlas's rules",
                             "The rules baked into this model (its SYSTEM block) do not "
                             "match jarvis-primary.Modelfile any more - probably the "
                             "character block, or a later wording. Re-run: ollama create "
                             "jarvis-primary -f backend\\jarvis-primary.Modelfile"))
        except Exception:
            pass  # best-effort only: never fail the preflight over this
    return rows


@preflight_check("chat", "Does a question go all the way through Atlas?")
def pf_chat(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the chat round trip")
    caps = (live.version or {}).get("capabilities") or {}
    temporary = caps.get("temporary_chat") is True
    tools = None
    try:
        code, body, _r, _h = live.get("/api/reach")
        if code == 200 and isinstance(body, dict):
            live.reach = body
            tools = [t.get("id") for t in body.get("tools") or [] if isinstance(t, dict)]
    except Exception:
        tools = None
    if not live.with_chat:
        if not temporary:
            return [(SKIP, "a question through Atlas's own chat",
                     "This Atlas cannot hold a temporary chat (temporary-chat.patch), "
                     "so the question would be kept and learned from. Run with "
                     "--with-chat to send it anyway.")]
        if tools is None:
            return [(SKIP, "a question through Atlas's own chat",
                     "Could not tell which tools are switched on (/api/reach), and the "
                     "model could choose one. Run with --with-chat to send it anyway.")]
        if tools:
            return [(SKIP, "a question through Atlas's own chat",
                     f"Tools are switched on ({', '.join(str(t) for t in tools)}), so "
                     "the model could choose one - which might raise a card or read "
                     "your email. Run with --with-chat to send it anyway; deny any "
                     "card it raises.")]
    body = {"messages": [{"role": "user", "content": READY_QUESTION}], "stream": False}
    if temporary:
        body["temporary"] = True
    t0 = time.time()
    try:
        code, got, raw, hdrs = live.post("/api/chat", body, timeout=180)
    except Exception as exc:
        return [(FAIL, "a question through Atlas's own chat got no answer",
                 f"{type(exc).__name__}. The model check above says whether Ollama "
                 f"works; if it does, restart Atlas.")]
    took = time.time() - t0
    if code != 200 or not isinstance(got, dict):
        return [(FAIL, f"Atlas's chat answered {code}",
                 (raw or b"")[:200].decode("utf-8", "replace"))]
    if got.get("error"):
        return [(FAIL, "Atlas's chat answered with an error",
                 str(got.get("error"))[:300])]
    try:
        text = got["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        text = None
    if not isinstance(text, str):
        return [(FAIL, "Atlas's chat answer is not in the shape the apps read",
                 "Send this output back.")]
    route = _json((hdrs.get("x-jarvis-route") or "").encode("utf-8")) or {}
    where = route.get("where")
    if where and where != "local":
        return [(WARN, f"a question went through Atlas's chat in {took:.1f} seconds, "
                       f"but was answered by the {where} lane, not this PC",
                 "Fine for a question about nothing, but check the lane settings if "
                 "you meant everything to stay on this PC.")]
    return [(PASS, f"a question went all the way through Atlas's chat and back in "
                   f"{took:.1f} seconds" + (" (a temporary chat: nothing kept)" if temporary
                                            else ""))]


def _patch_targets(text: str) -> list:
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", text, re.M)))


def patch_states(backend: Path, *, order=None, read=None) -> list:
    """[(patch, file, state, present, total)] - state is "applied",
    "partly", "not applied", "no file" or "nothing to look for".

    A patch counts as applied when most of the lines it adds are in the
    file. Lines a LATER patch in the order takes out again are not counted,
    and neither are lines the patch's own context already had."""
    import _stack
    names = order if order is not None else _stack.order()
    texts = {n: (HERE / n).read_text(encoding="utf-8") for n in names}
    read = read or (lambda f: (backend / f).read_text(encoding="utf-8", errors="replace"))
    files: dict = {}
    out = []
    # How many patches add each line, per file: a line two patches both add
    # (a shared "token_ok=_token_ok, read_body=_read_body))") proves neither.
    shared: dict = {}
    for name in names:
        for f in _patch_targets(texts[name]):
            seen = set()
            for h, _p in _stack.hunks(texts[name], f):
                seen |= {l[1:].strip() for l in h.splitlines()
                         if l.startswith("+") and not l.startswith("+++")}
            for line in seen:
                shared[(f, line)] = shared.get((f, line), 0) + 1
    for i, name in enumerate(names):
        for f in _patch_targets(texts[name]):
            if f not in files:
                try:
                    files[f] = {l.strip() for l in read(f).splitlines()}
                except OSError:
                    files[f] = None
            if files[f] is None:
                out.append((name, f, "no file", 0, 0))
                continue
            removed, pre = set(), set()
            for later in names[i + 1:]:
                for hunk, _p in _stack.hunks(texts[later], f):
                    removed |= {l[1:].strip() for l in hunk.splitlines()
                                if l.startswith("-") and not l.startswith("---")}
            hunks = _stack.hunks(texts[name], f)
            for _h, p in hunks:
                pre |= {x.strip() for x in p}
            adds = []
            for h, _p in hunks:
                for l in h.splitlines():
                    s = l[1:].strip()
                    if (l.startswith("+") and not l.startswith("+++") and len(s) >= 12
                            and s not in removed and s not in pre
                            and shared.get((f, s), 0) == 1):
                        adds.append(s)
            if not adds:
                out.append((name, f, "nothing to look for", 0, 0))
                continue
            present = sum(1 for a in adds if a in files[f])
            state = ("applied" if present >= 0.8 * len(adds)
                     else "not applied" if present == 0 else "partly")
            out.append((name, f, state, present, len(adds)))
    return out


@preflight_check("patches", "Is every patch really in your files?")
def pf_patches(live: Live) -> list:
    try:
        states = patch_states(live.backend)
    except Exception as exc:
        return [(WARN, "could not read the patch list", f"{type(exc).__name__}: {exc}")]
    rows = []
    no_file = sorted({f for _n, f, s, _p, _t in states if s == "no file"})
    for f in no_file:
        rows.append((FAIL, f"{f} is not in {live.backend}",
                     "The patches for it cannot be there. Set JARVIS_BACKEND to the folder "
                     "holding jarvis_hud.py, or find the file (scripts/check-backend.ps1)."))
    bad = [s for s in states if s[2] in ("not applied", "partly")]
    for name, f, state, present, total in bad:
        if state == "not applied":
            rows.append((FAIL, f"{name} is not in {f}",
                         "Its fix is not running. Run apply-patches.ps1 (backend/README.md, "
                         "'Apply them'), then restart Atlas."))
        else:
            rows.append((FAIL, f"only part of {name} is in {f} ({present} of {total} lines)",
                         "An older version of it, or the file was edited by hand. "
                         "apply-patches.ps1 replaces an older version; then restart Atlas."))
    names = {n for n, *_ in states}
    broken = {n for n, _f, s, _p, _t in states if s not in ("applied", "nothing to look for")}
    if names - broken:
        rows.append((PASS, f"{len(names - broken)} of {len(names)} patches are in your files"))
    return rows


#: The record `scripts/apply-patches.ps1` writes beside a backend when a run
#: finishes (`-Manifest`; default `_jarvis-state.json`). It holds, per file,
#: the SHA-256 of that file's bytes with CRLF folded to LF - the same fold
#: `_sha` does below - plus the patch that owns it and whether the run verified
#: it. Its `schema` is `jarvis-updater-manifest/1`.
INSTALL_RECORD = "_jarvis-state.json"


def _install_record(backend: Path):
    """(the record, why it could not be used). Exactly one of the two is set.

    `why` is written to be read by the owner, so it says what is wrong in plain
    words rather than naming an exception class.
    """
    path = backend / INSTALL_RECORD
    if not path.is_file():
        return None, "there is no record beside the backend yet"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None, "the record beside the backend cannot be read"
    if not isinstance(doc, dict) or not isinstance(doc.get("files"), dict) \
            or not doc["files"]:
        return None, "the record beside the backend names no files"
    return doc, ""


@preflight_check("modules", "Is the file Atlas runs the file you think?")
def pf_modules(live: Live) -> list:
    """Compare the installed backend against the record the installer wrote.

    WHY NOT "this repository's copy" (changed 2026-10-10). This check used to
    compare every shipped module against `HERE / rel` - the copy in whichever
    checkout the preflight happened to be run from. Two checkouts of one
    repository, looking at the SAME install, therefore got two different
    verdicts, and neither could be satisfied while the two disagreed: the
    reference moved whenever a shipped module was committed anywhere. Measured
    on 2026-10-10 against one install: 10 FAIL rows from the owner's checkout,
    7 from a clean `main` tree - and the same install had reported 1 FAIL hours
    earlier, because the repository had moved, not the install.

    The install is a fact about ONE machine, and `apply-patches.ps1` writes
    that fact down beside the backend when a run finishes. Asking the record
    gives the same answer from every checkout, which is the whole point.
    docs/PREFLIGHT-MODULE-COMPARISON-DECISION.md is the decision behind this.
    """
    rows = []
    try:
        from _where import SHIPPED
    except Exception as exc:
        return [(WARN, "could not read the list of shipped modules", type(exc).__name__)]

    doc, why = _install_record(live.backend)
    if doc is None:
        # A WARN and never a FAIL. The record only exists after a run of a
        # patcher that writes one (built 2026-10-10), so an install that has
        # not been re-patched since then simply has none - and calling that a
        # failure is exactly how this check came to be red for everybody.
        rows.append((WARN, f"the installed files cannot be compared: {why}",
                     f"{INSTALL_RECORD} is written by apply-patches.ps1 as a run "
                     "finishes. Run it once and this check compares from then on. "
                     "Nothing is compared, and nothing is claimed, until then."))
        return rows

    recorded = doc["files"]
    written = str(doc.get("written") or "")
    started = (live.version or {}).get("started")
    same, drifted, absent, unspoken = 0, [], [], []
    newer_than_start = []
    for rel in sorted(recorded):
        entry = recorded[rel] if isinstance(recorded[rel], dict) else {}
        want = str(entry.get("sha256") or "")
        theirs = live.backend / rel
        if not theirs.is_file():
            absent.append(rel)
            continue
        if not want:
            unspoken.append(rel)
            continue
        got = _sha(theirs)
        if got != want:
            drifted.append((rel, got, want))
            continue
        same += 1
        if isinstance(started, (int, float)) and not isinstance(started, bool):
            try:
                if theirs.stat().st_mtime > started + 2:
                    newer_than_start.append(rel)
            except OSError:
                pass

    for rel, got, want in drifted:
        rows.append((FAIL, f"{rel} has changed since the installer wrote it "
                           f"({got[:8]} now, {want[:8]} when recorded)",
                     "Something edited it after apply-patches.ps1 ran, or a run was "
                     "interrupted. Run apply-patches.ps1, then restart Atlas."))
    for rel in absent:
        rows.append((FAIL, f"{rel} is in the installer's record but not in the backend folder",
                     "The feature it carries is switched off. Run apply-patches.ps1 "
                     "(it copies every shipped module in), then restart Atlas."))

    # The shipped modules the record does not speak for: copied in by a run from
    # before the record existed, added by hand, or in a record this run could
    # not reconcile. A missing one is still a real fault - the patcher copies
    # every shipped module in, and an absent one switches its feature off in
    # silence, which is the incident this whole check was built for.
    #
    # The record holds *.py files only, so a shipped file that is not one
    # (jarvis_hud.html, which `GET /` serves) is judged by whether it is there
    # at all and never reported as unrecorded - otherwise every run would warn
    # about the same file for ever, which is how a warning stops being read.
    for rel in SHIPPED:
        leaf = rel.rsplit("/", 1)[-1]
        if leaf in recorded:
            continue
        if not (live.backend / leaf).is_file():
            rows.append((FAIL, f"{leaf} is not in the backend folder",
                         "The feature it carries is switched off. Run apply-patches.ps1, "
                         "then restart Atlas."))
        elif rel.endswith(".py"):
            unspoken.append(leaf)
    if unspoken:
        unspoken = sorted(set(unspoken))
        shown = ", ".join(unspoken[:6]) + (f" and {len(unspoken) - 6} more"
                                           if len(unspoken) > 6 else "")
        rows.append((WARN, f"{len(unspoken)} installed file(s) the record does not speak "
                           f"for: {shown}",
                     "They were added after the recorded run, or by hand. The next "
                     "apply-patches.ps1 run records them."))

    if same:
        rows.append((PASS, f"{same} of {len(recorded)} files the installer recorded still "
                           f"match it" + (f" (recorded {written})" if written else "")))
    if newer_than_start:
        shown = ", ".join(newer_than_start[:6]) + (" and more" if len(newer_than_start) > 6
                                                   else "")
        rows.append((WARN, f"{len(newer_than_start)} module(s) changed after Atlas started: "
                           f"{shown}",
                     "The running Atlas may still use the old code for them. Restart "
                     "Atlas (quit the desktop app and open it again)."))
    return rows


# ---------------------------------------------------------------------------
# Which commit did each piece come from?
# ---------------------------------------------------------------------------
#
# The owner's binding ruling of 2026-11-15 (Gemini, Q8): record the source
# `HEAD` sha in each artifact's manifest/version metadata, and say so plainly
# when the pieces the owner runs disagree. It was measured, not theoretical -
# the desktop release 0.2.458 was built from 7a8fe7d, the Android APK from
# 2aacc71ba, and the live backend's VERSION said 0.2.456, from 04d4748cf, and
# nothing anywhere told him.
#
# Each piece already carries what it is, so this reads rather than guesses:
#   * the desktop app logs the commit it was BUILT from
#     (`build.rs` puts it in the compile environment), in its startup line;
#   * the live backend folder carries `SOURCE-COMMIT`, written beside `VERSION`
#     by `tools/reconcile_live_backend.py` from the commit it deployed;
#   * the APK records its own in `client-latest.json` (published) and in its
#     `BuildConfig.GIT_SHA` - and both stay on the phone, so this PC cannot
#     read it. That is said out loud rather than worked around: fetching the
#     release from GitHub here would break this check's own "no network" rule,
#     and asking the phone to report in would be a new feature in two apps.
#
# READ-ONLY, and NEVER a FAIL. The ruling asks for visibility, not a gate: an
# urgent single-piece fix must not be blocked by a warning, so a mismatch is a
# WARN and a missing record is a WARN, and nothing here raises a card.

#: The desktop app's log, in the folder Tauri gives `app_log_dir` (see
#: DESKTOP_ID). Its startup line has always named the version; since
#: 2026-11-15 it names the commit too.
DESKTOP_LOG = "jarvis-desktop.log"

#: The file `tools/reconcile_live_backend.py` writes BESIDE `VERSION`: the
#: commit whose bytes it deployed. Beside and not inside, because `VERSION` is
#: the shared release marker the desktop HUD compares character for character
#: ("MISMATCH: the backend 0.2.421, but this HUD expects 0.2.433"), and its
#: read is a bare version number everywhere else - a sha inside it would break
#: every one of those reads.
SOURCE_COMMIT = "SOURCE-COMMIT"

#: The one format that file is written in. An unknown schema is "does not say"
#: rather than a guess at someone else's file.
SOURCE_COMMIT_SCHEMA = "jarvis-source-commit/1"

#: The branch "main" means here: the one every release is built from. Read with
#: `git rev-parse`, which reads the refs ALREADY on this PC and fetches nothing -
#: so an offline PC answers, and this check never touches the network.
MAIN_REF = "origin/main"

#: How many characters of a commit are shown. Short on purpose: the two ids
#: are compared in full (below), and short is what fits a preflight line.
SHOWN_COMMIT = 7


def _short_commit(commit: str) -> str:
    return str(commit or "")[:SHOWN_COMMIT]


def _same_commit(one: str, other: str) -> bool:
    """True when two commit ids name the same commit.

    One side is allowed to be short: `build.rs` records twelve characters and a
    deploy records the full forty, so comparing the strings directly would call
    one tree two different trees. Anything that is not hex is not a commit and
    never matches.
    """
    one = str(one or "").strip().lower()
    other = str(other or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{7,40}", one) or not re.fullmatch(r"[0-9a-f]{7,40}", other):
        return False
    return one.startswith(other) or other.startswith(one)


def _desktop_build(live: Live) -> tuple:
    """(version, commit, why-not) for the desktop app that last ran on this PC.

    The commit comes from the app's own log line, which `build.rs` fills in at
    BUILD time (`git rev-parse` into the compile environment) - so it is the
    commit the binary really came from, not whatever a checkout says now. A
    build made from a source copy with no `.git`, or one older than 2026-11-15,
    logs no commit; the answer is then honestly `None`, never a guess.
    """
    logs = live.desktop_logs()
    if logs is None:
        return None, None, "this PC does not say where the desktop app keeps its log"
    try:
        text = (logs / DESKTOP_LOG).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, None, f"there is no {DESKTOP_LOG} on this PC"
    version, commit = None, None
    for line in text.splitlines():
        start = re.match(r"^\s*===== Jarvis Desktop (\S+) starting =====", line)
        if not start:
            continue
        version = start.group(1)
        named = re.search(r"=== \(commit ([0-9a-fA-F]{7,40}),", line)
        commit = named.group(1).lower() if named else None
    if version is None:
        return None, None, f"the {DESKTOP_LOG} on this PC holds no start-up line"
    return version, commit, ""


def _backend_build(live: Live) -> tuple:
    """(version, commit, why-not) for the live backend folder.

    `VERSION` is the release marker the in-app updater writes; `SOURCE-COMMIT`
    is the commit the last `tools/reconcile_live_backend.py` deploy took its
    bytes from. The record is only believed while it still agrees with
    `VERSION`: a later deploy can move the files (and `VERSION` with them)
    without touching it, and a stale commit read as the current one is exactly
    the "nothing tells him" failure this check exists to end.
    """
    folder = Path(live.backend)
    try:
        version = (folder / "VERSION").read_text(encoding="utf-8",
                                                 errors="replace").strip()
    except OSError:
        version = ""
    path = folder / SOURCE_COMMIT
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return version, None, f"there is no {SOURCE_COMMIT} beside VERSION"
    except ValueError:
        return version, None, f"{SOURCE_COMMIT} is not readable JSON"
    if not isinstance(doc, dict):
        return version, None, f"{SOURCE_COMMIT} is not a single record"
    schema = str(doc.get("schema") or "")
    if schema != SOURCE_COMMIT_SCHEMA:
        return version, None, (f"{SOURCE_COMMIT} is in an unknown format ({schema or 'no schema'})")
    commit = str(doc.get("commit") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return version, None, f"{SOURCE_COMMIT} does not name a commit"
    recorded = str(doc.get("version") or "").strip()
    if recorded and version and recorded != version:
        return version, None, (f"the files have moved since that commit was recorded (the "
                               f"record is for version {recorded}, VERSION says {version})")
    return version, commit, ""


def _git_out(args: list, cwd, timeout: float = 5.0) -> "str | None":
    """One read-only git command's output, or None when git cannot answer.

    LOCAL ONLY. `rev-parse` reads refs that are already on this PC, so nothing
    is fetched: an offline PC gives the same answer, and no server is asked.
    """
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True,
                           text=True, timeout=timeout)
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


def _main_commit(live: Live) -> tuple:
    """(commit, why-not) for `main`, read from this repository's own refs.

    `live.repo` is the copy of the Atlas files this `selftest.py` is running
    from - the checkout, in a checkout, and the live backend's own folder when
    the owner runs the installed copy. `git rev-parse` fetches nothing, so an
    offline PC answers; a folder that is not a git checkout, or a PC with no
    git, says so rather than naming a guessed sha - the same rule as the two
    pieces above.
    """
    out = (live.git or _git_out)(["rev-parse", MAIN_REF], live.repo)
    lines = str(out or "").strip().lower().splitlines()
    commit = lines[0].strip() if lines else ""
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        return None, f"git did not name {MAIN_REF} in {live.repo}"
    return commit, ""


@preflight_check("commits", "Which commit did each piece come from?")
def pf_commits(live: Live) -> list:
    """Say what each piece came from, and WARN plainly when they disagree.

    Read-only and never a FAIL: this is a warning to look at, never a gate.
    A piece that does not say is said to not say - the honest line the ruling
    asks for - rather than filled in from the newest release or from a guess.
    """
    rows = []
    d_version, d_commit, d_why = _desktop_build(live)
    b_version, b_commit, b_why = _backend_build(live)

    # The warning FIRST: it is the one line the owner is meant to read, and a
    # preflight row list is read top to bottom.
    if d_commit and b_commit and not _same_commit(d_commit, b_commit):
        rows.append((WARN,
                     f"MIXED COMMITS: the desktop app came from {_short_commit(d_commit)}, "
                     f"but the backend came from {_short_commit(b_commit)}",
                     "Two different versions of Atlas are on this PC, so a feature may "
                     "be in one and missing from the other. When it suits you, open "
                     "Settings, then Updates, and press Update both. Nothing is blocked, "
                     "and this check changed nothing."))
    elif d_commit and b_commit:
        rows.append((PASS, f"the desktop app and the backend both came from "
                           f"{_short_commit(d_commit)}"))

    if d_commit:
        rows.append((PASS, f"the desktop app is {d_version or 'an unreadable version'}, "
                           f"built from commit {_short_commit(d_commit)}"))
    else:
        rows.append((WARN, "the desktop app does not say which commit it came from",
                     (d_why + ". " if d_why else "")
                     + "Its start-up line names the version; a build from before "
                     "2026-11-15 cannot name a commit, and this is not guessed at."))

    if b_commit:
        rows.append((PASS, "the backend's files came from commit "
                           f"{_short_commit(b_commit)}"
                           + (f" (VERSION {b_version})" if b_version else "")))
    else:
        rows.append((WARN, "the backend does not say which commit it came from",
                     (b_why + ". " if b_why else "")
                     + f"tools/reconcile_live_backend.py writes {SOURCE_COMMIT} beside "
                     "VERSION when it deploys, so a backend that has been deployed that "
                     "way says. This is not guessed at."))

    rows.append((SKIP, "the phone's APK commit cannot be read from this PC",
                 "The APK records it - client-latest.json's commit, and the build's own "
                 "GIT_SHA - and both stay on the phone. Reading them from here would "
                 "mean fetching from the network, which this check never does. The "
                 "phone's own update check compares them."))
    return rows


@preflight_check("provenance", "Do the desktop, the backend and main agree on one commit?")
def pf_provenance(live: Live) -> list:
    """ONE sentence: whether the three agree, or which of them differs.

    The `commits` check says what each piece came from. This one puts the three
    side by side with the branch the releases are built from, because every
    piece on its own can be right and the three together still be a mix - the
    measured case (Gemini's ruling Q8, 2026-11-15) was a desktop from 7a8fe7d,
    a phone from 2aacc71ba and a backend from 04d4748cf, with nothing anywhere
    saying so. `main` is read with `git rev-parse origin/main`, which reads the
    ref already on this PC: no fetch, no network, no card.

    READ-ONLY, and never a FAIL, for the same reason as `commits`: this is a
    sentence to read, not a gate, so an urgent one-piece fix is never blocked. A
    piece that does not say is said to not say, and nothing is guessed.
    """
    _d_version, d_commit, d_why = _desktop_build(live)
    _b_version, b_commit, b_why = _backend_build(live)
    m_commit, m_why = _main_commit(live)
    pieces = [("the desktop app", d_commit, d_why),
              ("the backend", b_commit, b_why),
              ("the main branch", m_commit, m_why)]
    known = [(name, commit) for name, commit, _why in pieces if commit]
    silent = [(name, why) for name, commit, why in pieces if not commit]

    def came_from(name: str, commit: str) -> str:
        return (f"{name} is {_short_commit(commit)}" if name == "the main branch"
                else f"{name} came from {_short_commit(commit)}")

    def together(items: list) -> str:
        words = [came_from(name, commit) for name, commit in items]
        return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]

    if not silent:
        if all(_same_commit(known[0][1], commit) for _name, commit in known):
            return [(PASS, "the desktop app, the backend and the main branch all came "
                           f"from {_short_commit(known[0][1])}")]
        return [(WARN, f"{together(known)}, so they do not agree")]

    names = [name for name, _why in silent]
    if len(names) == 1:
        sentence = f"{names[0]} does not say which commit it came from"
        if silent[0][1]:
            sentence += f": {silent[0][1]}"
    else:
        sentence = (f"{', '.join(names[:-1])} and {names[-1]} do not say which commit "
                    "they came from")
    if len(known) >= 2 and not all(_same_commit(known[0][1], commit) for _name, commit in known):
        return [(WARN, f"{sentence}, and {together(known)}, so they do not agree")]
    return [(WARN, f"{sentence}, so the three cannot be compared")]


def _settings_marker(backend: Path):
    """(path, [lines]) - a few `key = value` lines of the owner's settings
    file, which no web page would have. (Section headers like "[voice]" are
    not used: jarvis_hud.html itself mentions some.)"""
    try:
        _on_path(backend)
        import jarvis_framework as fw
        path = fw.config_path()
    except Exception:
        path = None
    if path is None:
        for c in (backend / "jarvis-framework.toml", backend.parent / "jarvis-framework.toml"):
            if c.is_file():
                path = c
                break
    if path is None:
        return None, []
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return path, []
    out = []
    for l in lines:
        s = l.strip()
        if "=" in s and not s.startswith("#") and len(s) >= 16:
            out.append(s)
        if len(out) >= 3:
            break
    return path, out


@preflight_check("private_files", "Is the settings file kept off the web?")
def pf_private_files(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the settings-file check")
    path, markers = _settings_marker(live.backend)
    leaks = []
    for probe in PRIVATE_PROBES:
        for with_token in (False, True):
            try:
                code, _b, raw, _h = live.get(probe, token=with_token, timeout=5.0)
            except Exception:
                continue
            if code != 200 or not raw:
                continue
            text = raw[:200_000].decode("utf-8", "replace")
            if (any(m in text for m in markers) or "[autonomy." in text
                    or raw.startswith(b"SQLite format 3")
                    or ("def " in text and "jarvis" in text and "<html" not in text.lower())
                    or (live.token and live.token in text)):
                leaks.append(probe + (" (with the token)" if with_token else " (with NO token)"))
    if leaks:
        return [(FAIL, f"Atlas SERVES A PRIVATE FILE over HTTP: {', '.join(leaks[:4])}",
                 "Anything that can reach the port can read it - your settings, code or "
                 "data. Stop Atlas now and send this output back; do not use the phone "
                 "until it is fixed.")]
    said = f" (your settings are in {path})" if path else ""
    return [(PASS, f"none of {len(PRIVATE_PROBES)} addresses serves the settings file or "
                   f"another private file{said}")]


def _banner_line(logs, prefix: str):
    """The newest line of backend.log that starts with `prefix` (after the
    two-space indent the banner uses), or None."""
    if logs is None:
        return None
    try:
        text = (logs / "backend.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    hits = [l.strip() for l in text.splitlines() if l.strip().startswith(prefix)]
    return hits[-1] if hits else None


@preflight_check("gate", "Does the approval gate stop what it should?")
def pf_gate(live: Live) -> list:
    rows = []
    try:
        _on_path(live.backend)
        import jarvis_gate as G
        v = G.check("post_to_external_service", {"probe": True}, timeout=0.1)
        refused = not getattr(v, "allowed", True)
        rows.append((PASS if refused else FAIL,
                     "a 'never' action is refused" if refused
                     else "a 'never' action was ALLOWED",
                     "" if refused else "This is the control the whole project is built "
                     "around. Send this output back before using Atlas."))
    except Exception as exc:
        rows.append((FAIL, "the approval gate could not be asked", f"{type(exc).__name__}: "
                     f"{exc}"))
    # owner-check.patch: in the files, and switched on at start-up?
    try:
        gate_src = (live.backend / "jarvis_gate.py").read_text(encoding="utf-8",
                                                                errors="replace")
    except OSError:
        gate_src = ""
    if "_approval_stamped" in gate_src:
        caps = (live.version or {}).get("capabilities") or {}
        line = _banner_line(live.desktop_logs(), "approvals")
        if live.version is not None and caps.get("owner_check") != "backend":
            rows.append((FAIL, "owner-check.patch is in your files, but the running Atlas "
                               "did not switch it on",
                         "Until it does, EVERY approval is refused. Check that "
                         "jarvis_owner_check.py is in the backend folder (apply-patches.ps1 "
                         "copies it), then restart Atlas."
                         + (f" Its start-up line said: {line}" if line else "")))
        elif line and "NOT CHECKED" in line:
            rows.append((FAIL, "the last start-up said approvals are NOT CHECKED",
                         f"{line}. Run apply-patches.ps1, then restart Atlas."))
        elif live.version is not None:
            rows.append((PASS, "the PC's own Windows Hello check for risky approvals is on"
                         + (" (its start-up line is in backend.log)" if line else "")))
    return rows


@preflight_check("stop_all", "Does Stop everything reach the running Atlas?")
def pf_stop_all(live: Live) -> list:
    if not live.up or live.version is None:
        return _needs_backend(live, "Stop everything")
    caps = live.version.get("capabilities") or {}
    if caps.get("stop_all") is True:
        return [(PASS, "Stop everything (the hotkey and the phone's button) reaches it")]
    return [(WARN, "Stop everything cannot reach the running Atlas yet",
             "The hotkey and the phone's button still stop speech, and the task Stop "
             "button still works. Run apply-patches.ps1 (stop-all.patch and "
             "jarvis_stop_all.py), then restart Atlas.")]


@preflight_check("scheduler", "Is the scheduler running?")
def pf_scheduler(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the scheduler")
    try:
        code, body, _r, _h = live.get("/api/schedule")
    except Exception as exc:
        return [(FAIL, "/api/schedule did not answer", type(exc).__name__)]
    if code == 404:
        return [(WARN, "this Atlas has no scheduler yet",
                 "Timers, reminders and the briefing need schedule.patch. Run "
                 "apply-patches.ps1.")]
    if code == 503 or not isinstance(body, dict):
        return [(WARN, "the scheduler is not installed",
                 "Copy jarvis_schedule.py in (apply-patches.ps1 does), then restart Atlas.")]
    if body.get("running") is True:
        n = len(body.get("jobs") or [])
        return [(PASS, f"the scheduler is running ({n} timer(s), reminder(s) or "
                       f"repeat(s) waiting)")]
    return [(FAIL, "the scheduler's loop is NOT running",
             "Timers, reminders and the morning briefing will not go off. Restart "
             "Atlas; if it stays, send backend.log back.")]


@preflight_check("folders", "Folders Atlas may look in, and reading documents")
def pf_folders(live: Live) -> list:
    """documents.patch and jarvis_documents.py: on, how many folders, and
    whether PDF and Word reading is installed (MarkItDown) - a line when a
    package is missing, never a download (feasibility guardrail 9)."""
    if not live.up:
        return _needs_backend(live, "Folders Atlas may look in")
    try:
        code, body, _r, _h = live.get("/api/folders")
    except Exception as exc:
        return [(WARN, "/api/folders did not answer", type(exc).__name__)]
    if code == 404 or not isinstance(body, dict) or body.get("available") is False:
        return [(WARN, "Folders Atlas may look in is not on",
                 "Run apply-patches.ps1 (documents.patch and jarvis_documents.py), then "
                 "restart Atlas.")]
    n = len(body.get("folders") or [])
    rows = [(PASS, f"on, with {n} folder(s) listed" if n else
             "on, with no folders listed (Atlas looks in none of your files)")]
    gone = [f.get("path") for f in body.get("folders") or [] if f.get("exists") is False]
    if gone:
        rows.append((WARN, f"{len(gone)} listed folder(s) are not on this PC any more",
                     "Remove them in Settings, Folders Atlas may look in."))
    docs = body.get("documents") if isinstance(body.get("documents"), dict) else {}
    if docs.get("ready") is True:
        rows.append((PASS, "PDF, Word, Excel and PowerPoint files can be read"))
    else:
        rows.append((WARN, "off: MarkItDown is not installed, so PDF and Word files cannot be "
                           "read", "Run apply-patches.ps1, which installs it from "
                                   "backend\\requirements.txt."))
    return rows


@preflight_check("instant_email", "Is the instant email watch connected?")
def pf_instant_email(live: Live) -> list:
    """A "tell me when" for email keeps one connection open (jarvis_tellme,
    IMAP IDLE). A connection that died quietly looks exactly like "no new
    mail", so its own line under the watch is shown here."""
    if not live.up:
        return _needs_backend(live, "the instant email watch")
    try:
        code, body, _r, _h = live.get("/api/schedule")
    except Exception as exc:
        return [(WARN, "/api/schedule did not answer", type(exc).__name__)]
    if code != 200 or not isinstance(body, dict):
        return [(SKIP, "no scheduler, so no \"tell me when\"")]
    notes = [str(j.get("note") or "") for j in body.get("jobs") or []
             if j.get("kind") == "tellme" and j.get("watches") == "email"
             and j.get("state") == "active"]
    if not notes:
        return [(SKIP, "no \"tell me when\" is watching email right now")]
    if any("Instant: " in n for n in notes):
        return [(PASS, "connected: your mail server tells Atlas the moment mail arrives")]
    said = next((n[n.index("Instant watch not connected"):] for n in notes
                 if "Instant watch not connected" in n), "")
    if said:
        return [(WARN, "the instant connection is down - looking every few minutes instead",
                 said)]
    return [(WARN, "not instant right now - looking every few minutes",
             "On standby, after Stop everything, or a mail server without IMAP IDLE: the "
             "line under the watch in Coming up says which.")]


@preflight_check("events", "Does the event stream deliver?")
def pf_events(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the event stream")
    try:
        head = live.events_head()
    except Exception as exc:
        return [(FAIL, "the event stream did not open", f"{type(exc).__name__}. Both apps "
                 "hold approvals while it is down. Restart Atlas.")]
    if "retry:" in head and "hello" in head:
        return [(PASS, "the event stream delivers (approvals and live status reach the apps)")]
    return [(FAIL, "the event stream opened but sent no hello",
             f"Got: {head[:120]!r}. Both apps will call the link stale. Restart Atlas.")]


@preflight_check("voice", "Are the voice models there?")
def pf_voice(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "the voice models")
    try:
        code, body, _r, _h = live.get("/api/voice/status")
    except Exception as exc:
        return [(WARN, "/api/voice/status did not answer", type(exc).__name__)]
    if code != 200 or not isinstance(body, dict):
        return [(WARN, "voice is not installed on this PC",
                 "Typing works without it. To talk to Atlas, see backend/README.md, "
                 "'Voice that works'.")]
    rows = []
    for key, name in (("stt", "speech-to-text (hearing you)"),
                      ("tts", "the voice (Atlas speaking)")):
        part = body.get(key) if isinstance(body.get(key), dict) else {}
        if part.get("available") is True:
            rows.append((PASS, f"{name} is installed"))
        else:
            rows.append((WARN, f"{name} is not installed",
                         (str(part.get("status") or "") + ". ").lstrip(". ")
                         + "See backend/README.md, 'Voice that works'."))
    return rows


@preflight_check("reach", "Calendar, email and web search")
def pf_reach(live: Live) -> list:
    if not live.up:
        return _needs_backend(live, "calendar, email and web search")
    body = live.reach
    if body is None:
        try:
            code, body, _r, _h = live.get("/api/reach")
            body = body if code == 200 and isinstance(body, dict) else None
        except Exception:
            body = None
    if body is None:
        return [(WARN, "this Atlas cannot list what it can reach yet",
                 "reach.patch and jarvis_reach.py; run apply-patches.ps1.")]
    rows = []
    by_id = {r.get("id"): r for r in body.get("rows") or [] if isinstance(r, dict)}
    for rid, name, kind in (("calendar", "Calendar reading", "calendar"),
                            ("email_read", "Email reading", "email")):
        row = by_id.get(rid)
        state = (row or {}).get("state")
        if state != "on":
            rows.append((SKIP, f"{name} is not set up ({(row or {}).get('state_words') or 'off'})"))
            continue
        if not live.with_reads:
            rows.append((PASS, f"{name} is set up (not read: add --with-reads to read it once)"))
            continue
        rows.append(_read_once(live, kind, name))
    tools = [t.get("id") for t in body.get("tools") or [] if isinstance(t, dict)]
    if "web_search" not in tools:
        rows.append((SKIP, "web search is not switched on, so nothing was searched"))
        return rows
    try:
        code, view, _r, _h = live.get("/api/search")
    except Exception as exc:
        rows.append((WARN, "/api/search did not answer", type(exc).__name__))
        return rows
    if code != 200 or not isinstance(view, dict) or not view.get("provider"):
        why = (view or {}).get("why") if isinstance(view, dict) else ""
        rows.append((SKIP, "no web search provider is chosen, so nothing was searched",
                     str(why or "")))
        return rows
    try:
        code, got, _r, _h = live.post("/api/search/test", {}, timeout=60)
    except Exception as exc:
        rows.append((FAIL, "Test search did not answer", type(exc).__name__))
        return rows
    got = got if isinstance(got, dict) else {}
    said = str(got.get("said") or "")
    if got.get("ok") is True or got.get("state") == "works":
        rows.append((PASS, f"web search works through {view.get('provider')} "
                           f"(one search for the word 'wikipedia')"))
    else:
        rows.append((FAIL, f"web search through {view.get('provider')} does not work",
                     said or f"state: {got.get('state')}. Settings -> Web search says more."))
    return rows


def _read_once(live: Live, kind: str, name: str) -> tuple:
    """One real read, asked for with --with-reads: a number, never a word of
    what was read. Uses THIS window's settings, which may differ from the
    running Atlas's."""
    fn = (live.reads or {}).get(kind)
    try:
        if fn is None:
            if kind == "email":
                import jarvis_email as M
                got = M.count(M.plan(), approved=True)
            else:
                import jarvis_calendar as M
                got = M.run(M.plan(days_ahead=1), approved=True)
        else:
            got = fn()
    except Exception as exc:
        return (FAIL, f"{name} failed", f"{type(exc).__name__}")
    if isinstance(got, dict) and got.get("ok"):
        if kind == "email":
            return (PASS, f"{name} works ({got.get('count', '?')} unread)")
        return (PASS, f"{name} works ({len(got.get('events') or [])} event(s) in the next day)")
    reason = str((got or {}).get("reason") or "no reason given")[:200]
    return (FAIL, f"{name} is set up but reading failed",
            f"{reason}. This window's settings were used; if Atlas's differ, check "
            f"Settings -> What Atlas can reach.")


#: The guide the admin-token WARN points to (backend/README.md).
HOME_USER_GUIDE = "backend/README.md, \"Home Assistant: a user of its own for Atlas\""


@preflight_check("home", "Home Assistant: is Atlas's token a plain user's, and does the "
                         "weather work?")
def pf_home(live: Live) -> list:
    """The feasibility audit's I81 (2026-09-26): WARN when Atlas's Home
    Assistant token is an administrator's. Two requests to the owner's own
    Home Assistant that read nothing of the house (jarvis_home.check_token).
    The weather is read once only with --with-reads, as a number of days -
    never the forecast itself. This window's settings are used."""
    fns = live.home or {}
    try:
        import jarvis_home as HOME
    except Exception as exc:
        return [(WARN, "jarvis_home.py is not in the backend folder",
                 f"{type(exc).__name__}. Run apply-patches.ps1.")]
    try:
        got = (fns.get("check") or HOME.check_token)()
    except Exception as exc:
        return [(FAIL, "the Home Assistant token check broke", type(exc).__name__)]
    state, why = got.get("state"), str(got.get("why") or "")
    if state == "not_set_up":
        return [(SKIP, "Home Assistant is not set up on this PC")]
    rows = []
    if state == "admin":
        rows.append((WARN, "Atlas's Home Assistant token belongs to an administrator",
                     "A leaked administrator's token can also use Home Assistant's admin-only "
                     "parts (templates, every event in the house, the error log). Make a user "
                     "just for Atlas with Administrator off, and give Atlas that user's "
                     f"token: {HOME_USER_GUIDE}. Nothing else changes; Atlas never needs "
                     "the admin parts."))
    elif state == "user":
        rows.append((PASS, "Atlas's Home Assistant token is a plain user's, not an "
                           "administrator's"))
    elif state == "refused":
        rows.append((FAIL, "Home Assistant does not accept Atlas's token",
                     "Make a new long-lived access token (your Atlas user's profile page in "
                     f"Home Assistant, Security) and set JARVIS_HOME_TOKEN again: "
                     f"{HOME_USER_GUIDE}."))
        return rows
    elif state == "insecure":
        rows.append((FAIL, "Atlas will not send its Home Assistant token to that address", why))
        return rows
    else:
        rows.append((WARN, "Home Assistant did not answer the token check", why))
        return rows
    if not live.with_reads:
        rows.append((PASS, "the weather is not read here (add --with-reads to read it once)"))
        return rows
    try:
        if fns.get("weather") is not None:
            out = fns["weather"]()
        else:
            out = HOME.run(HOME.plan_forecast(), approved=True)
    except Exception as exc:
        rows.append((FAIL, "the weather read broke", type(exc).__name__))
        return rows
    if isinstance(out, dict) and out.get("ok"):
        rows.append((PASS, f"the weather works ({len(out.get('days') or [])} day(s) of forecast "
                           f"from {out.get('entity_id')})"))
    else:
        rows.append((FAIL, "Home Assistant is set up, but the weather read failed",
                     str((out or {}).get("reason") or "no reason given")[:200]))
    return rows

def _powercfg_sleep() -> "str | None":
    """`powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE`'s text, or None
    when this is not Windows or it cannot be asked. Read-only."""
    if os.name != "nt":
        return None
    try:
        r = subprocess.run(["powercfg", "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"],
                           capture_output=True, text=True, timeout=15)
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


def sleep_after_on_mains(text: str) -> "int | None":
    """Seconds until Windows sleeps on mains power (0: never), or None when
    the text cannot be read. powercfg's words are in the PC's own language,
    so only the numbers are read: its block ends with the current mains (AC)
    value, then the battery (DC) value, each a 0x... number."""
    hexes = re.findall(r"0x([0-9a-fA-F]{8})\b", str(text or ""))
    if len(hexes) < 2:
        return None
    return int(hexes[-2], 16)


@preflight_check("sleep", "Does this PC stay awake for alarms and reminders?")
def pf_sleep(live: Live) -> list:
    text = (live.power or _powercfg_sleep)()
    if text is None:
        return [(SKIP, "the sleep setting, because this is not Windows or powercfg did not answer")]
    secs = sleep_after_on_mains(text)
    if secs is None:
        return [(WARN, "the sleep setting could not be read",
                 "powercfg answered in a way this check does not know. Look in Windows "
                 "Settings -> System -> Power -> Screen and sleep.")]
    if secs == 0:
        return [(PASS, "Windows never puts this PC to sleep while it is plugged in")]
    mins = max(1, round(secs / 60))
    return [(WARN, f"Windows puts this PC to sleep after {mins} minute(s) on mains power",
             "Alarms, reminders and \"tell me when\" ring on the PC's clock: while it sleeps "
             "nothing goes off, and the phone cannot reach Atlas. To keep it awake while "
             "plugged in (the screen can still turn off), run this one line in PowerShell: "
             "powercfg /change standby-timeout-ac 0")]


# ---- Can the phone reach Atlas? ------------------------------------------
#
# The newcomer play test (docs/studio-2026-09-27/newcomer-playtest.md,
# "Phone reach"): five things must all be right for the phone to reach
# Atlas, and nothing checked them together. This check reads four of them
# on this PC - the fifth, the phone's own Tailscale or Meshnet, the phone
# shows itself ("Tailscale (or Meshnet) is off on this phone").
#
# READ-ONLY like the rest: it reads Jarvis Desktop's settings file, lists
# this PC's addresses, opens one connection to Atlas's own port on this
# PC's mesh address (and closes it), and on Windows asks PowerShell for the
# firewall rules. It changes nothing. Every step goes through `live.phone`
# so its test fakes the Windows calls (test_selftest_preflight.py).

#: Tailscale and NordVPN Meshnet hand out addresses from 100.64.0.0/10
#: (100.64.x.x to 100.127.x.x) - the only addresses Jarvis Desktop's "Let
#: my phone reach this" box accepts, besides this PC itself.
MESH_FIRST, MESH_LAST = (100, 64), (100, 127)

#: Jarvis Desktop's settings file, in %APPDATA%\com.jarvis.desktop
#: (commands.rs SETTINGS_STORE; tauri-plugin-store keeps it in AppData).
DESKTOP_STORE = "jarvis-desktop.json"

#: The firewall line docs/INSTALL.md section 3.2 gives. PORT is filled in.
FIREWALL_LINE = ('New-NetFirewallRule -DisplayName "Atlas backend (private mesh only)" '
                 '-Direction Inbound -Action Allow -Protocol TCP -LocalPort PORT '
                 '-RemoteAddress 100.64.0.0/10 -Profile Any')

#: Asks Windows for the enabled rules that let TCP PORT in. Read-only; no
#: administrator needed. One line, for Windows PowerShell 5.1.
FIREWALL_QUERY = ("Get-NetFirewallPortFilter -Protocol TCP | "
                  "Where-Object { $_.LocalPort -contains 'PORT' } | Get-NetFirewallRule | "
                  "Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' "
                  "-and $_.Action -eq 'Allow' } | ForEach-Object { $_.DisplayName }")

#: This PC's IPv4 addresses, one per line.
ADDRESS_QUERY = "Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { $_.IPAddress }"

#: Where each fix happens in Jarvis Desktop, in its own words (settings.html).
PHONE_BOX = ("Jarvis Desktop, Settings, Connection, \"Let my phone reach this (Tailscale or "
             "NordVPN Meshnet)\"")
SUPERVISE_SWITCH = ("Jarvis Desktop, Settings, More options, \"Starting Atlas for you\", "
                    "\"Let Jarvis Desktop start and stop Atlas\"")


def mesh_address(addr) -> bool:
    """True for a plain IPv4 address in 100.64.0.0/10."""
    parts = str(addr or "").strip().split(".")
    if len(parts) != 4 or not all(p.isdigit() and len(p) <= 3 for p in parts):
        return False
    n = [int(p) for p in parts]
    return all(x <= 255 for x in n) and n[0] == 100 and 64 <= n[1] <= 127


def _loopback_name(addr) -> bool:
    return str(addr or "").strip().lower() in ("127.0.0.1", "localhost", "::1")


def _powershell(command: str, timeout: float = 60.0) -> "str | None":
    """Windows PowerShell's output for one read-only command, or None when
    this is not Windows or it did not answer."""
    if os.name != "nt":
        return None
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            command], capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


def _desktop_settings(env) -> "dict | None":
    """Jarvis Desktop's saved settings, or None when there are none here."""
    base = env.get("APPDATA")
    if not base:
        return None
    try:
        data = json.loads((Path(base) / DESKTOP_ID / DESKTOP_STORE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _config_bind(backend: Path) -> str:
    """[security].bind_address in jarvis-framework.toml, or ""."""
    try:
        import tomllib
    except ImportError:
        return ""
    for c in (Path(backend) / "jarvis-framework.toml", Path(backend).parent / "jarvis-framework.toml"):
        try:
            data = tomllib.loads(c.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        v = (data.get("security") or {}).get("bind_address")
        return str(v).strip() if isinstance(v, str) else ""
    return ""


def _this_pc_addresses() -> "list | None":
    """This PC's IPv4 addresses, or None when they cannot be listed."""
    text = _powershell(ADDRESS_QUERY)
    if text is not None:
        return [l.strip() for l in text.splitlines() if l.strip()]
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None,
                                                            socket.AF_INET)})
    except OSError:
        return None


def _owns_address(addr: str) -> bool:
    """True when `addr` belongs to this PC right now: only then can a socket
    be bound to it. Bound to port 0 and closed at once - nothing listens."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((addr, 0))
        return True
    except OSError:
        return False


def _connects(addr: str, port: int) -> bool:
    """True when something answers a connection on addr:port. Closed at once."""
    try:
        with socket.create_connection((addr, port), timeout=3.0):
            return True
    except OSError:
        return False


def _firewall_rules(port: int) -> "list | None":
    """The names of the enabled inbound rules that let TCP `port` in, or None
    when Windows did not answer."""
    text = _powershell(FIREWALL_QUERY.replace("PORT", str(int(port))))
    if text is None:
        return None
    return [l.strip() for l in text.splitlines() if l.strip()]


def phone_address(desktop, env, backend) -> tuple:
    """(address, where it came from, desktop starts Atlas?) - the address
    Atlas is told to listen on for the phone, in the order the three places
    reach an Atlas: the desktop app's box (passed on only when it starts
    Atlas), JARVIS_HUD_BIND in this window, then the settings file. This PC
    alone (127.0.0.1, the default) counts as no phone address."""
    supervise = bool((desktop or {}).get("supervise") is True)
    v = (desktop or {}).get("bind_address")
    found = [(v.strip() if isinstance(v, str) else "", "desktop"),
             ((env.get("JARVIS_HUD_BIND") or "").strip(), "env"),
             (_config_bind(backend), "config")]
    for value, where in found:
        if value and not _loopback_name(value):
            return value, where, supervise
    return None, None, supervise


_WHERE_WORDS = {
    "desktop": "typed into " + PHONE_BOX,
    "env": "JARVIS_HUD_BIND in this window",
    "config": "[security] bind_address in jarvis-framework.toml",
}


@preflight_check("phone", "Can your phone reach Atlas?")
def pf_phone(live: Live) -> list:
    fns = live.phone or {}
    port = live.port
    desktop = (fns.get("desktop") or (lambda: _desktop_settings(live.env)))()
    addr, where, supervise = phone_address(desktop, live.env, live.backend)
    listed = (fns.get("addresses") or _this_pc_addresses)()
    mesh = [a for a in (listed or []) if mesh_address(a)]
    suggest = mesh[0] if mesh else "this PC's Tailscale or Meshnet address (100.x.x.x)"
    rows = []

    # 1. Is a phone address set, and is it a mesh one?
    if addr is None:
        return [(WARN, "no phone address is set, so your phone cannot reach Atlas",
                 "Skip this if you do not use the phone. Otherwise type " + suggest + " into "
                 + PHONE_BOX + ", press Save, and switch on " + SUPERVISE_SWITCH + " (that "
                 "is how the address reaches Atlas). The Tailscale or NordVPN app shows "
                 "the address.")]
    if not mesh_address(addr):
        return [(FAIL, f"the phone address {addr} is not a Tailscale or Meshnet address "
                       "(100.64.x.x to 100.127.x.x)",
                 f"It is {_WHERE_WORDS.get(where, where)}. Type {suggest} there instead. "
                 "A home-network address would open Atlas to everyone on your Wi-Fi, "
                 "which is why Atlas refuses it.")]
    rows.append((PASS, f"the phone address is {addr} ({_WHERE_WORDS.get(where, where)})"))

    # 2. Is Tailscale or Meshnet on, and is that still this PC's address?
    owns = (fns.get("owns") or _owns_address)(addr)
    if not owns:
        if mesh:
            rows.append((FAIL, f"this PC's Tailscale or Meshnet address is now {mesh[0]}, "
                               f"not {addr}",
                         f"Type {mesh[0]} into {PHONE_BOX}, press Save, then restart Atlas."))
        else:
            rows.append((FAIL, "Tailscale (or Meshnet) is off on this PC: it has no 100.x "
                               "address",
                         "Open Tailscale (or the NordVPN app, then Meshnet) on this PC and "
                         "switch it on. The phone needs it switched on too."))
        return rows + [(SKIP, "whether Atlas listens for the phone, because this PC "
                              "does not have that address")] + _firewall_rows(live, fns, port)
    rows.append((PASS, f"Tailscale or Meshnet is on: this PC has {addr}"))

    # 3. Is Atlas listening there?
    if not live.up:
        rows.extend(_needs_backend(live, "whether Atlas listens for the phone"))
    elif (fns.get("connects") or _connects)(addr, port):
        rows.append((PASS, f"Atlas answers on {addr}:{port}, where the phone looks for it"))
    else:
        if where == "desktop" and not supervise:
            fix = ("The desktop app passes this address on only when it starts Atlas "
                   "itself, and that is off. Switch on " + SUPERVISE_SWITCH + ", press "
                   "Save, close the Atlas you started by hand, then press Start there.")
        elif where == "desktop":
            fix = ("Restart Atlas from the desktop app so it picks the address up: "
                   "Settings, More options, Stop, then Start.")
        else:
            fix = "Restart Atlas so it reads the address."
        rows.append((FAIL, f"Atlas is running, but not listening on {addr}:{port}", fix))

    return rows + _firewall_rows(live, fns, port)


def _firewall_rows(live: Live, fns: dict, port: int) -> list:
    """Does Windows Firewall let the phone in on Atlas's port?"""
    ask = fns.get("firewall")
    if ask is None:
        if os.name != "nt":
            return [(SKIP, "the Windows Firewall rule, because this is not Windows")]
        ask = _firewall_rules
    names = ask(port)
    if names is None:
        return [(WARN, "the Windows Firewall rules could not be read",
                 "PowerShell did not answer. If the phone cannot connect, run the line in "
                 "docs/INSTALL.md section 3.2 in PowerShell opened as administrator.")]
    if names:
        return [(PASS, f"Windows Firewall lets the phone in on port {port} "
                       f"(rule: {names[0]})")]
    return [(WARN, f"no Windows Firewall rule lets the phone in on port {port}",
             "Windows may block the phone even when everything else is right. A rule for "
             "Python itself can let it in too; to be sure, open PowerShell as administrator "
             "(right-click PowerShell, Run as administrator) and run this one line: "
             + FIREWALL_LINE.replace("PORT", str(port)))]


@preflight_check("data_health", "Is Atlas's own data healthy?")
def pf_data_health(live: Live) -> list:
    """data-health.patch and jarvis_data_health.py (feasibility I97): does
    the chat history database open, does the memory database open, is
    there room on the disk Atlas writes its data to, and do the settings
    files parse. Read-only, and the guardrail runs twice - this function
    only ever turns the route's own "ok"/"warn" rows into PASS/WARN, never
    FAIL, matching jarvis_data_health.py's own "WARN, never fix"."""
    if not live.up:
        return _needs_backend(live, "data health")
    try:
        code, body, _r, _h = live.get("/api/data-health")
    except Exception as exc:
        return [(WARN, "/api/data-health did not answer", type(exc).__name__)]
    if code == 404:
        return [(WARN, "the data health check is not on",
                 "Run apply-patches.ps1 (data-health.patch and "
                 "jarvis_data_health.py), then restart Atlas.")]
    if code != 200 or not isinstance(body, dict):
        return [(WARN, f"/api/data-health answered {code}", "")]
    checks = body.get("checks") if isinstance(body.get("checks"), list) else []
    if not checks:
        return [(WARN, "/api/data-health answered with nothing to show", "")]
    rows = []
    for c in checks:
        if not isinstance(c, dict):
            continue
        status = WARN if c.get("status") == "warn" else PASS
        rows.append((status, str(c.get("what") or ""), str(c.get("detail") or "")))
    return rows


@preflight_check("credentials", "Is Windows Credential Manager reachable?")
def pf_credentials(live: Live) -> list:
    try:
        import jarvis_token_store as TS
    except Exception as exc:
        return [(WARN, "jarvis_token_store.py is not in the backend folder",
                 f"{type(exc).__name__}. Run apply-patches.ps1.")]
    make = live.token_store or (lambda target: TS.WindowsStore(target))
    try:
        store = make(TS.TARGET)
        store.read()           # found or not found: either way it answered
    except TS.Unavailable:
        return [(SKIP, "Credential Manager, because this is not Windows")]
    except Exception as exc:
        return [(FAIL, "Windows Credential Manager did not answer",
                 f"{type(exc).__name__}. Atlas keeps its pairing token and search keys "
                 f"there; without it the phone needs pairing again after every restart. "
                 f"Restart the PC; if it stays, send this output back.")]
    return [(PASS, "Windows Credential Manager answers (the pairing token and keys are kept "
                   "there)")]


@preflight_check("screen", "Can Atlas look at your screen when you ask?")
def pf_screen(live: Live) -> list:
    """"Look at this" and "Watch with me" (the owner's decision of
    2026-09-28, docs/SCREEN-DESIGN.md; JARVIS-API section 62). Asks the
    running Atlas GET /api/screen whether its Windows readers are in place
    (jarvis_screen_win.py and the `uiautomation` package that tells a
    password box from any other box) - and takes NO picture to find out: a
    check that looked at the screen to see whether it could would be the
    thing the feature promises never to do unasked. A WARN says what is
    missing; nothing here is a FAIL, because the rest of Atlas works
    without it."""
    if not live.up:
        return _needs_backend(live, "looking at the screen")
    try:
        code, body, _r, _h = live.get("/api/screen")
    except Exception as exc:
        return [(WARN, "/api/screen did not answer", type(exc).__name__)]
    if code == 404:
        return [(WARN, "looking at the screen (\"Look at this\", \"Watch with me\") is not on",
                 "Run apply-patches.ps1 (screen.patch, jarvis_screen.py and "
                 "jarvis_screen_win.py), then restart Atlas.")]
    if code != 200 or not isinstance(body, dict):
        return [(WARN, f"/api/screen answered {code}", "")]
    if body.get("available") is True:
        return [(PASS, "Atlas can look at your screen when you ask: the Windows readers are in "
                       "place (this check took no picture)")]
    return [(WARN, "looking at the screen is off on this PC",
             str(body.get("unavailable_why") or "Its Windows readers are not in place."))]


def llama_config_files(env) -> list:
    """[(where, Path)] for the llama.cpp settings files that exist. The
    research audit (docs/RESEARCH-AUDIT-2026-09-28.md section 6, read in
    llama.cpp's source, not tried on the PC): Ollama's engine reads
    %PROGRAMDATA%\\llama.cpp\\config.ini, then %APPDATA%\\llama.cpp\\config.ini,
    before its environment and its own flags - a place a setting can come
    from that nothing in Atlas shows."""
    out = []
    for var in ("PROGRAMDATA", "APPDATA"):
        base = (env.get(var) or "").strip()
        if base:
            p = Path(base) / "llama.cpp" / "config.ini"
            if p.is_file():
                out.append((f"%{var}%\\llama.cpp\\config.ini", p))
    return out


def config_ini_names(path: Path) -> list:
    """The names of the settings in a config.ini - never their values."""
    names = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return names
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#;[":
            continue
        name = line.split("=", 1)[0].strip()
        if name and "=" in line and name not in names:
            names.append(name[:60])
    return names[:12]


@preflight_check("engine_config", "Is a hidden llama.cpp settings file changing the engine?")
def pf_engine_config(live: Live) -> list:
    env = live.env
    if not (env.get("PROGRAMDATA") or env.get("APPDATA")):
        return [(SKIP, "the llama.cpp settings files, because this is not Windows")]
    found = llama_config_files(env)
    if not found:
        return [(PASS, "no llama.cpp config.ini is changing the AI engine behind Atlas's back")]
    rows = []
    for where, path in found:
        names = config_ini_names(path)
        rows.append((WARN, f"{where} exists, and Ollama's engine reads settings from it",
                     ("It sets: " + ", ".join(names) + ". " if names else "")
                     + "These apply to every model on top of Atlas's own settings, and "
                     "nothing in Atlas shows them. If you did not put it there on purpose, "
                     "rename it with one line in PowerShell, then quit and restart Ollama: "
                     f"Rename-Item -Path \"{path}\" -NewName 'config.ini.off'"))
    return rows


# ---------------------------------------------------------------- running

_SHOW ={PASS: "PASS", FAIL: "FAIL", WARN: "WARN", SKIP: "skip"}


def run_preflight(live: Live, *, only=None, out=print) -> tuple:
    """Run every check (or only the keys in `only`), print each row, and
    return (pass, fail, warn, skip, rows). A check that raises is a FAIL of
    its own - it never stops the others."""
    rows = []
    for key, title, fn in PREFLIGHT:
        if only and key not in only:
            continue
        out(f"\n{title}")
        try:
            got = fn(live) or []
        except Exception as exc:
            got = [(FAIL, f"the {key} check itself broke",
                    f"{type(exc).__name__}: {exc}. Send this output back.")]
        for r in got:
            status, what = r[0], r[1]
            detail = r[2] if len(r) > 2 else ""
            rows.append((key, status, what, detail))
            out(f"  {_SHOW.get(status, status)}  {what}")
            for d in str(detail or "").rstrip().splitlines()[:6]:
                out(f"          {d}")
    n = {s: sum(1 for r in rows if r[1] == s) for s in (PASS, FAIL, WARN, SKIP)}
    out("")
    out(f"{n[PASS]} pass, {n[FAIL]} fail, {n[WARN]} warn"
        + (f" ({n[SKIP]} skipped)" if n[SKIP] else ""))
    return n[PASS], n[FAIL], n[WARN], n[SKIP], rows


def jarvis_version() -> str:
    """The one version number Atlas shares across the desktop app, the phone
    app and these backend files: VERSION at the top of this copy of the
    repository (the one apply-patches.ps1 installed from). "unknown" when
    the file is missing or not major.minor.patch."""
    try:
        v = (HERE.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
    return v if re.fullmatch(r"\d+\.\d+\.\d+", v) else "unknown"


#: The one line to run it, with the owner's folder as the example.
RUN_LINE = ('$env:JARVIS_BACKEND = "$env:USERPROFILE\\Documents\\Claude\\Open jarvis files'
            '\\Desktop program"; py -3 backend\\selftest.py')


def wrong_folder(backend: Path, mode: str = "") -> str:
    """"" when `backend` holds jarvis_hud.py, else ONE message saying what to
    do - instead of a FAIL for every check, which reads as "everything is
    broken" when only the folder is wrong."""
    if (Path(backend) / "jarvis_hud.py").is_file():
        return ""
    line = RUN_LINE + (f" {mode}" if mode else "")
    return (f"jarvis_hud.py is not in {backend}, so that is not your backend folder, and\n"
            "every check would fail for that reason alone. Nothing was checked.\n\n"
            "Open PowerShell in this repository's folder (cd \"$env:USERPROFILE\\Epic-Jarvis\")\n"
            "and run this one line, with YOUR backend folder - the one holding\n"
            "jarvis_hud.py - between the first quotes:\n\n"
            f"    {line}\n")


def preflight_main(argv) -> int:
    wrong = wrong_folder(BACKEND, "--preflight")
    if wrong:
        print(wrong)
        return 2
    print("Preflight: the Atlas that is running now, every chain end to end.")
    print("Read-only: it approves nothing, sends no email, unloads no model and")
    print("changes no setting. The pairing token is used, never shown.")
    print(f"\nversion : {jarvis_version()} (this copy of the Atlas files)")
    print(f"backend : {BACKEND}")
    live = Live(with_reads="--with-reads" in argv, with_chat="--with-chat" in argv)
    print(f"atlas  : {live.base}")
    _p, failed, _w, _s, _rows = run_preflight(live)
    if failed:
        print("VERDICT: something is broken. Each FAIL above says what to do.")
        return 1
    print("VERDICT: every chain that could be checked works.")
    return 0


# ==========================================================================

def main() -> int:
    wrong = wrong_folder(BACKEND)
    if wrong:
        print(wrong)
        return 2
    print(__doc__.split("WHY THIS EXISTS")[0].strip())
    print(f"\nversion : {jarvis_version()} (this copy of the Atlas files)")
    print(f"backend : {BACKEND}")
    print(f"python  : {sys.version.split()[0]}  ({sys.executable})")

    if stage_files() and stage_imports():
        stage_config()
        stage_gate()
        stage_memory()
        stage_server()
    # Outside the `if`: whether Ollama and the model are ready does not
    # depend on the backend files, and it is worth knowing even when they
    # are missing.
    stage_ollama()

    header("Summary")
    bad = [r for r in _results if r[0] == FAIL]
    warn = [r for r in _results if r[0] == WARN]
    good = [r for r in _results if r[0] == PASS]
    print(f"  {len(good)} passed, {len(warn)} warnings, {len(bad)} FAILED")
    if bad:
        print("\n  Failures, in the order they happened:")
        for _, what, _d in bad:
            print(f"    - {what}")
        print("\n  VERDICT: not ready. Send this whole output back.")
        return 1
    if warn:
        print("\n  VERDICT: it works. The warnings above are things that are")
        print("  switched off or not installed, not things that are broken.")
        return 0
    print("\n  VERDICT: everything checked works.")
    return 0


if __name__ == "__main__":
    try:
        if "--preflight" in sys.argv[1:]:
            sys.exit(preflight_main(sys.argv[1:]))
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nstopped")
        sys.exit(130)
