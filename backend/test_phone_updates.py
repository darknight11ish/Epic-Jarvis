"""Progress updates to the phone (jarvis_phone_updates), its hook in jarvis_tasks and its chat door.

    python3 test_phone_updates.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_phone_updates.py")
require_shipped("jarvis_tasks.py")
require_shipped("jarvis_quick.py")
import jarvis_phone_updates as P  # noqa: E402
import jarvis_tasks as T  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


ON = {"progress_push": {"enabled": "on"}}
ENV = {"JARVIS_NTFY_SERVER": "http://100.101.102.103:2586", "JARVIS_NTFY_TOPIC": "atlas-me-1"}
CALLS = []


def post(url, headers, body):
    CALLS.append((url, dict(headers), body))
    return 200


def go(kind="finished", done=None, total=None, fw=ON, env=ENV, stops=lambda: "", now=1000.0, **kw):
    P._reset_for_tests()
    del CALLS[:]
    return P.send(kind, done, total, framework=fw, env=env.get, post=post, now=now, stops=stops, **kw)


# ---- off by default ----------------------------------------------------------
check("off with no setting", go(fw={})["sent"] is False and not CALLS)
check("off when the switch says off", go(fw={"progress_push": {"enabled": "off"}})["sent"] is False and not CALLS)
check("on sends one line", go()["sent"] is True and len(CALLS) == 1)

# ---- how loudly each line arrives (2026-12-12) -------------------------------
for kind, done, total, want in (("step", 1, 3, "low"), ("finished", None, None, "default"),
                                ("problem", None, None, "high"), ("waiting", None, None, "high"),
                                ("test", None, None, "default")):
    go(kind, done, total, force=(kind == "test"))
    got = CALLS[0][1].get("Priority") if CALLS else None
    check(f"a {kind} line arrives at {want} priority", got == want, str(got))
check("an unknown kind would be default, never louder", P.priority_for("anything") == "default")

# ---- where it may go ---------------------------------------------------------
for ok in ("http://100.64.0.1:2586", "http://100.127.255.254", "https://pc.tail1234.ts.net", "http://localhost:2586",
           "http://127.0.0.1:80", "http://[fd7a:115c:a1e0::1]:2586"):
    check(f"allowed server {ok}", P.server_problem(ok) == "", P.server_problem(ok))
for bad in ("", "https://ntfy.sh", "http://192.168.1.5:2586", "http://100.128.0.1", "http://8.8.8.8", "ftp://100.64.0.1",
            "http://user:pw@100.64.0.1", "http://100.64.0.1/path", "http://100.64.0.1?x=1", "https://evil.com/.ts.net",
            "https://pc.ts.net.evil.com", "100.64.0.1"):
    check(f"refused server {bad!r}", P.server_problem(bad) != "")
r = go(env={"JARVIS_NTFY_SERVER": "https://ntfy.sh", "JARVIS_NTFY_TOPIC": "x"})
check("a public server sends nothing", r["sent"] is False and not CALLS)
r = go(env={"JARVIS_NTFY_SERVER": ENV["JARVIS_NTFY_SERVER"]})
check("no topic sends nothing", r["sent"] is False and not CALLS)
r = go(env={**ENV, "JARVIS_NTFY_TOPIC": "bad topic/../x"})
check("a topic with odd characters sends nothing", r["sent"] is False and not CALLS)

# ---- the words ---------------------------------------------------------------
go("step", 2, 5)
check("a step line is two numbers", CALLS[0][2] == b"2 of 5 steps done." and CALLS[0][0].endswith("/atlas-me-1"))
for k, d, t in (("step", 5, 5), ("step", 0, 5), ("step", "x", 5), ("step", 1, 5000), ("nonsense", None, None)):
    go(k, d, t)
    check(f"no line for {k} {d} {t}", not CALLS)
for k in ("finished", "problem", "waiting", "test"):
    go(k)
    check(f"{k} line is sent", len(CALLS) == 1)
SECRET = "Quarterly-tax-return-for-Alice"
msgs = [P.message_for(k, 1, 3) for k in ("step", "finished", "problem", "waiting", "test")]
check("no message can carry task text", all(SECRET not in " ".join(m) for m in msgs))
check("the title says Atlas", all(m[0].startswith("Atlas") for m in msgs))

# ---- stops -------------------------------------------------------------------
r = go(stops=lambda: "Lockdown is on")
check("Lockdown stops it", r["sent"] is False and not CALLS and "Lockdown" in r["why"])
r = go(stops=lambda: "this conversation is private")
check("a private chat stops it", r["sent"] is False and not CALLS)
def boom():
    raise RuntimeError("x")
r = go(stops=boom)
check("an unreadable stop check never raises and sends nothing", r["sent"] is False and not CALLS)

# ---- rate limit --------------------------------------------------------------
P._reset_for_tests(); del CALLS[:]
a = P.send("step", 1, 9, framework=ON, env=ENV.get, post=post, now=100.0, stops=lambda: "")
b = P.send("step", 2, 9, framework=ON, env=ENV.get, post=post, now=105.0, stops=lambda: "")
c = P.send("step", 3, 9, framework=ON, env=ENV.get, post=post, now=121.0, stops=lambda: "")
d = P.send("finished", framework=ON, env=ENV.get, post=post, now=121.5, stops=lambda: "")
check("a second step line within 15 seconds waits", a["sent"] and not b["sent"] and c["sent"], str((a, b, c)))
check("finished is not held back by the gap", d["sent"])
P._reset_for_tests(); del CALLS[:]
n = sum(P.send("finished", framework=ON, env=ENV.get, post=post, now=1000.0 + i, stops=lambda: "")["sent"] for i in range(40))
check("at most 30 an hour", n == 30, str(n))

# ---- the token and failures --------------------------------------------------
go(env={**ENV, "JARVIS_NTFY_TOKEN": "tk_secret123"})
check("a token goes as a bearer header to that server only", CALLS[0][1].get("Authorization") == "Bearer tk_secret123")
go()
check("no token, no header", "Authorization" not in CALLS[0][1])
def fail(url, headers, body):
    raise OSError("connect failed to " + url + " tk_secret123")
P._reset_for_tests()
r = P.send("finished", framework=ON, env={**ENV, "JARVIS_NTFY_TOKEN": "tk_secret123"}.get, post=fail, now=1.0, stops=lambda: "")
check("a failed send is quiet and leaks nothing", r["sent"] is False and "tk_secret123" not in str(r) and "100.101" not in str(r), str(r))
r = P.send("finished", framework=ON, env=ENV.get, post=lambda *a: 500, now=1.0, stops=lambda: "")
check("a 500 is reported as not sent", r["sent"] is False and "500" in r["why"])

# ---- the test line and the chat door ----------------------------------------
P._reset_for_tests(); del CALLS[:]
r = P.send("test", framework={}, env=ENV.get, post=post, now=5.0, stops=lambda: "", force=True)
check("the owner's test works while the switch is off, once set up", r["sent"] is True)
r = P.send("test", framework={}, env={"JARVIS_NTFY_SERVER": "https://ntfy.sh", "JARVIS_NTFY_TOPIC": "x"}.get, post=post,
           now=6.0, stops=lambda: "", force=True)
check("the test never works around the Tailscale-only rule", r["sent"] is False)
check("status when off tells the setup steps", "Tailscale" in P.status_words({}, {}.get) and "off" in P.status_words({}, {}.get))
check("status when on but no server says what is missing", "not ready" in P.status_words(ON, {"JARVIS_NTFY_TOPIC": "t"}.get))
check("status when ready", "are on" in P.status_words(ON, ENV.get) and "tk_" not in P.status_words(ON, ENV.get)
      and "atlas-me-1" not in P.status_words(ON, ENV.get) and "100.101" not in P.status_words(ON, ENV.get))

for text, do in (("send a test update to my phone", "test"), ("Send me a test update.", "test"),
                 ("are progress updates on?", "status"), ("are my phone updates to my phone on", "status"),
                 ("set up progress updates to my phone", "status"), ("turn on progress updates", "status")):
    got = Q._phone_updates_phrase(text)
    check(f"phrase {text!r}", got is not None and got.name == "phone_updates" and got.f["do"] == do, str(got))
for text in ("send a test email to bob", "what is the progress on my goal", "send an update to my boss",
             "turn on the lights", "are updates available", "Is Updates on?", "turn on updates"):
    check(f"not a phrase: {text!r}", Q._phone_updates_phrase(text) is None)

# ---- the hook in jarvis_tasks ------------------------------------------------
seen = []
class FakePP:
    @staticmethod
    def notify(kind, done=None, total=None):
        seen.append((kind, done, total))
import types
sys.modules["jarvis_phone_updates"] = FakePP
T._phone_line("checkpoint", "step 2 of 5")
T._phone_line("succeeded", "every step finished")
T._phone_line("failed", "Secret-task-title leaked in the detail")
T._phone_line("waiting", "waiting on step 3")
T._phone_line("interrupted", "x")
T._phone_line("checkpoint", "garbage")
check("tasks send step, finished, problem, waiting only, with numbers and no text",
      seen == [("step", 2, 5), ("finished", None, None), ("problem", None, None), ("waiting", None, None)], str(seen))
sys.modules["jarvis_phone_updates"] = None
T._phone_line("succeeded", "")
check("a missing module never breaks a task", True)  # no exception reached here
sys.modules.pop("jarvis_phone_updates", None)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
