"""The approval gate must not post private content to a public broker.

jarvis_gate._redact exists because, in its own words, the gate "is handed
exactly the sensitive part - the recipient of the email, the path of the file,
the body of the shell command - so writing `detail` verbatim would turn the
audit trail into the leak it exists to detect."

The local audit log honoured that. The ntfy push, 130 lines below, sent the
identical dict verbatim to https://ntfy.sh/<topic> - a URL with no
authentication, where the topic name is the only secret and it travels in the
path. On tier `notify` that fires with no human in the loop at all.

    python3 test_gate_push.py

Runs against a stubbed network and a stubbed framework module. No requests are
made and no approvals database is touched.
"""
import ast, copy, json, os, re, sys, types, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# BACKEND is where the modules under test actually live - this folder
# in the dev container, $JARVIS_BACKEND on a real install. REPO is this
# repository. They used to be the same path and are not on the machine
# that runs Jarvis.
from _where import BACKEND, REPO, missing, explain

FAILED, PASSED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass."""
    SKIPPED.append(why)
    print(f"skip  {why}")


# A framework stub: redaction ON, which is the default the real one uses.
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = HERE / "_cfg"
fw.LOG_DIR = HERE / "_cfg"
fw.load_framework = lambda: {"logging": {"redact_private_content_in_logs": True}}
fw.audit_log = lambda *a, **k: None
sys.modules["jarvis_framework"] = fw

# jarvis_gate.py is the owner's own file and this repository does not hold it
# (backend/README.md says why). Every check below except
# t_the_push_has_no_default_destination needs that module loaded; without it
# they SKIP - in those words, counted on their own - instead of dying on an
# ImportError that reads like the patch having broken something. On the
# owner's PC (or with JARVIS_BACKEND set) all of them run.
try:
    import jarvis_gate as G
    _NO_MODULE = None
except Exception as _exc:                      # noqa: BLE001
    G = None
    _NO_MODULE = (f"jarvis_gate.py is not on this machine ({type(_exc).__name__}): "
                  f"{explain()}")

SENSITIVE = {
    "command": "grep -r 'password' /home/mario/.env",
    "cwd": "/home/mario",
    "recipient": "dr.okafor@clinic.example",
    "note": "Lucia peanut allergy - reschedule Thursday 4pm",
}
SECRETS = ["password", "/home/mario", "dr.okafor@clinic.example", "Lucia", "peanut"]


def captured(body, *, tainted=False):
    """Run _push with the network, the latch and the destination stubbed.

    THE DESTINATION IS NOT OPTIONAL, and leaving it out is a bug this file
    already had. `_push` returns before it opens anything unless BOTH
    NTFY_TOPIC and NTFY_SERVER are set - that is the whole point of
    t_the_push_has_no_default_destination below, added 2026-10-05 in
    gate-push.patch. This stub set only the topic, so on a PC with no
    JARVIS_NTFY_SERVER in the environment (which is every PC that followed the
    setup notes) _push sent nothing and `got == [body]` failed on an empty
    list. The redaction path was fine; the stand-in was stale.

    On the owner's 2026-10-05 run that read as the redaction having broken:
    the failure is two sections above the two control sections that pass, and
    apply-patches.ps1 printed only the last 25 lines, so the one line that
    explained it was never shown. Both halves of that are fixed - this the
    same day (show-suite-failure, scripts/apply-patches.ps1).
    """
    sent = []
    real_open, real_topic, real_taint, real_server = None, G.NTFY_TOPIC, G.taint_active, G.NTFY_SERVER
    import urllib.request
    real_open = urllib.request.urlopen

    class Fake:
        def __init__(self, req): sent.append(req)
        def close(self): pass

    urllib.request.urlopen = lambda req, timeout=None: Fake(req)
    G.NTFY_TOPIC = "jarvis-test-topic"
    # Both, or _push returns and this measures nothing. Not left to the
    # environment: on the owner's PC JARVIS_NTFY_SERVER is unset, and the
    # check has to behave the same wherever it runs.
    G.NTFY_SERVER = "https://ntfy.example"
    G.taint_active = lambda: tainted
    try:
        G._push("Jarvis wants to: send_email", body)
        for t in list(getattr(G, "threading").enumerate()):
            if t.name != "MainThread" and t.is_alive():
                t.join(timeout=2)
    finally:
        urllib.request.urlopen = real_open
        G.NTFY_TOPIC = real_topic
        G.NTFY_SERVER = real_server
        G.taint_active = real_taint
    return [r.data.decode("utf-8", "replace") for r in sent]


def t_redact_keeps_shape_drops_values():
    if G is None:
        return skip(_NO_MODULE)
    out = G._redact(SENSITIVE)
    blob = json.dumps(out)
    leaked = [s for s in SECRETS if s in blob]
    check("_redact drops every sensitive value", not leaked, f"leaked: {leaked}")
    check("CONTROL _redact keeps the keys, so the alert still means something",
          set(out) == set(SENSITIVE), f"got {sorted(out)}")


def t_push_sends_only_what_it_was_given():
    if G is None:
        return skip(_NO_MODULE)
    body = json.dumps(G._redact(SENSITIVE))
    got = captured(body)
    # The CONTROL first, and it is not decoration. An empty list here is not
    # "the redaction changed the body": it is _push returning at its own guard
    # before any network call - which is what a missing destination in the
    # stub looked like, and what the failure below should say rather than
    # "[]" if it ever happens again.
    check("CONTROL: the push was attempted at all, so the two checks below "
          "are about a body and not about nothing",
          len(got) == 1,
          f"sent {len(got)} message(s). The stub set NTFY_TOPIC='jarvis-test-topic', "
          f"NTFY_SERVER='https://ntfy.example' and tainted=False: _push returns "
          f"before the network unless BOTH settings are set and the conversation "
          f"is not latched local, so an empty list means one of those, not a "
          f"changed body.")
    check("a redacted body reaches the broker unchanged", got == [body], f"{got}")
    leaked = [s for s in SECRETS if any(s in g for g in got)]
    check("nothing sensitive is on the wire", not leaked, f"leaked: {leaked}")


def t_push_refuses_while_tainted():
    if G is None:
        return skip(_NO_MODULE)
    got = captured(json.dumps(G._redact(SENSITIVE)), tainted=True)
    check("no push at all while the conversation is latched local", got == [],
          f"sent {len(got)} message(s) during a taint window")


def t_the_push_redaction_does_not_ride_the_logging_switch():
    """_redact is the wrong function for this path, and it took a review to see it.

    _redact opens by consulting [logging].redact_private_content_in_logs and
    returning `detail` verbatim if it is false. That key is named for LOGS -
    someone might reasonably turn it off while debugging on their own machine -
    and it would then also switch off redaction on a path that POSTs to a
    public unauthenticated broker. An on-disk log is behind the file system;
    an ntfy.sh topic is behind a guess. They are not the same decision and
    must not share a switch.
    """
    if G is None:
        return skip(_NO_MODULE)
    out = G._safe_detail(SENSITIVE, 400)
    leaked = [s for s in SECRETS if s in out]
    check("_safe_detail leaks nothing", not leaked, f"leaked: {leaked} in {out!r}")
    check("CONTROL: it still names the fields, so the alert means something",
          all(k in out for k in SENSITIVE), out)

    # The point of the test: flip the logging switch off and it must not care.
    import types as _t
    real = G.fw.load_framework
    G.fw.load_framework = lambda *a, **k: {
        "logging": {"redact_private_content_in_logs": False}}
    try:
        off = G._safe_detail(SENSITIVE, 400)
        leaked = [s for s in SECRETS if s in off]
        check("turning the LOGGING switch off does not un-redact the PUSH",
              not leaked, f"leaked: {leaked}")
        # CONTROL: prove the switch is real and that _redact does obey it, so
        # this test is measuring a difference rather than a no-op.
        loose = json.dumps(G._redact(SENSITIVE))
        check("CONTROL: _redact DOES obey it, which is why it is the wrong "
              "function here", any(s in loose for s in SECRETS),
              "the switch did nothing - this test proves nothing")
    finally:
        G.fw.load_framework = real

    check("a detail that will not serialise cannot raise on this path",
          isinstance(G._safe_detail({"x": object()}, 100), str))
    check("an empty detail says so rather than sending '{}'",
          G._safe_detail({}, 100) == "(no details)", G._safe_detail({}, 100))


# Every source a _push argument is allowed to be built from, and why each one
# is safe by CONSTRUCTION rather than by having been checked:
#
#   _safe_detail(...)  the redactor. Keeps the shape, drops the values, and
#                      does not consult the logging switch.
#   notice_for(...)    reads the action NAME and one boolean, and nothing
#                      else on the row. See approval-notice.patch.
#   _note[...]         the dict notice_for just returned.
#   risk_for(...)      the tier table, keyed by action name.
#   action             an action name out of that same table - never text
#                      anyone typed, and never text a web page supplied.
#
# This list grew when approval-notice.patch replaced `_safe_detail(detail, 400)`
# at both sites with strictly SAFER text: a notice built from the action name
# is not a redacted payload, it never touched the payload. The old assertion
# ("_safe_detail is in the expression") then failed on code that leaks less
# than the code it was written to protect - so the rule is stated as what it
# always meant, and the control below is what actually holds the line.
_SAFE_SOURCES = ("_safe_detail", "notice_for", "_note", "risk_for", "action")

#: Never, in any argument. These are the three locals in jarvis_gate that hold
#: the payload: the request's own detail dict, the prompt text, and the quoted
#: outside text behind `raised`. `detail` is permitted inside a _safe_detail()
#: call, which is why _redacted_names() exists.
_NEVER = ("detail", "prompt", "raised")


def _mask_redacted(node):
    """A copy of the expression with every `_safe_detail(...)` call replaced.

    Not "subtract the names that appear inside a _safe_detail call from the
    names in the whole argument" - that was the first version and it laundered
    a name for the ENTIRE expression. One mention anywhere made the raw name
    free everywhere, so

        _safe_detail(detail, 300) + json.dumps(detail)[:400]

    passed: the second half is the pre-patch line gate-push.patch was written
    to delete, sitting beside the redacted copy. Masking the call and reading
    what is left cannot do that.
    """
    class Mask(ast.NodeTransformer):
        def visit_Call(self, n):
            if getattr(n.func, "id", "") == "_safe_detail":
                return ast.copy_location(ast.Name(id="_REDACTED",
                                                  ctx=ast.Load()), n)
            return self.generic_visit(n)
    return Mask().visit(copy.deepcopy(node))


def _leaks(node):
    """Which payload names this expression reaches, by any route.

    A SOURCE scan over the masked expression, not a walk of Name nodes. The
    node walk missed every indirect route, and they are the likely ones:
    `row['prompt']` is an ast.Constant, `getattr(req, 'prompt')` is a string,
    and an f-string hides both. All three passed a Name-based check while
    putting the request text on an unauthenticated ntfy.sh topic.
    """
    src = ast.unparse(_mask_redacted(node))
    return sorted({w for w in _NEVER if re.search(rf"\b{w}\b", src)})


def t_call_sites_redact():
    """CONTROL. The rule lives at the call sites; _push cannot enforce it."""
    if G is None:
        return skip(_NO_MODULE)
    src = (BACKEND / "jarvis_gate.py").read_text()
    calls = [n for n in ast.walk(ast.parse(src))
             if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_push"]
    check("both _push call sites are present", len(calls) == 2, f"found {len(calls)}")
    for i, call in enumerate(calls):
        where = f"line {call.lineno}"
        # KEYWORDS TOO. _push is `def _push(title, body)` today, and a check
        # that reads only call.args would be blind to the day it grows a third
        # field - `_push(title, body, extra=prompt)` passed everything.
        args = [(f"arg {j + 1}", a) for j, a in enumerate(call.args)]
        args += [(f"keyword {k.arg}", k.value) for k in call.keywords]
        for label, arg in args:
            leaked = _leaks(arg)
            check(f"call site {i + 1} {label} carries no payload name",
                  not leaked,
                  f"{where}: {ast.unparse(arg)[:90]} reaches {leaked}")
        body_src = ast.unparse(call.args[1]) if len(call.args) > 1 else ""
        check(f"call site {i + 1} builds its body from a safe source",
              any(t in body_src for t in _SAFE_SOURCES),
              f"{where}: {body_src[:90]} is none of {list(_SAFE_SOURCES)}")


def t_the_call_site_check_can_actually_fail():
    """CONTROL ON THE CONTROL. A guard nobody has watched fail is a guess.

    Every expression below leaks, and an earlier version of the check above
    passed four of the six. They are run here rather than described.
    """
    if G is None:
        return skip(_NO_MODULE)
    leaky = [
        '_push("t", prompt)',
        '_push("t", json.dumps(detail))',
        '_push("t", raised["quote"])',
        '_push(_note["title"], _note["body"] + f"(id {rid}) {row[\'prompt\']}")',
        '_push("t", getattr(req, "prompt"))',
        '_push("t", _safe_detail(detail, 300) + json.dumps(detail)[:400])',
        '_push("t", _safe_detail(prompt, 300) or prompt[:300])',
    ]
    for code in leaky:
        call = ast.parse(code).body[0].value
        args = list(call.args) + [k.value for k in call.keywords]
        check(f"REJECTED: {code[:58]}", any(_leaks(a) for a in args),
              "this leaks and the check let it through")

    kw = ast.parse('_push(_note["title"], _note["body"], extra=prompt)').body[0].value
    check("REJECTED: a payload smuggled in as a keyword",
          any(_leaks(k.value) for k in kw.keywords))

    # And the three shapes that are SAFE must still pass, or the check is
    # merely strict rather than correct.
    for code in ('_push(f"Jarvis did: {action}", risk_for(action)["why"])',
                 '_push(_note["title"], _note["body"] + f"(id {rid})")',
                 '_push(f"Jarvis wants to: {action}", _safe_detail(detail, 400))'):
        call = ast.parse(code).body[0].value
        args = list(call.args) + [k.value for k in call.keywords]
        body = ast.unparse(call.args[1])
        check(f"ACCEPTED: {code[:58]}",
              not any(_leaks(a) for a in args)
              and any(t in body for t in _SAFE_SOURCES))


def _after_image(text: str) -> list:
    """The lines a patch installs: its context plus every `+` line.

    Written out here rather than borrowed from backend/_stack.py: that module
    walks the whole stack and drives `git apply`, and this check is about one
    patch's own text - the text that goes onto the owner's PC.
    """
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith(("+++ ", "--- ", "@@", "diff ", "index ")):
            continue
        if line[:1] in (" ", "+"):
            out.append(line[1:])
    return out


def _guard_says_send(server_line: str, guard_line: str, topic: str, server: str) -> bool:
    """Run the patch's own two lines and report whether a push would go out.

    The statements are executed as the file will hold them - the server line
    reads JARVIS_NTFY_SERVER, exactly as the installed file does - so this is
    behaviour rather than a spelling test.
    """
    keep = os.environ.get("JARVIS_NTFY_SERVER")
    # An EMPTY setting is "not set", not "set to nothing": a variable that
    # exists and is empty would answer os.environ.get(...) itself and hide the
    # default the line carries - which is the whole thing being measured.
    if server:
        os.environ["JARVIS_NTFY_SERVER"] = server
    else:
        os.environ.pop("JARVIS_NTFY_SERVER", None)
    try:
        ns = {}
        exec("\n".join([
            "import os",
            f"NTFY_TOPIC = {topic!r}",
            server_line,
            "def would_send():",
            "    " + guard_line.strip(),
            "        return False",
            "    return True",
        ]), ns)
        return bool(ns["would_send"]())
    finally:
        if keep is None:
            os.environ.pop("JARVIS_NTFY_SERVER", None)
        else:
            os.environ["JARVIS_NTFY_SERVER"] = keep


def t_the_push_has_no_default_destination():
    """A push goes NOWHERE unless the owner set a destination himself.

    The patch used to carry `NTFY_SERVER = os.environ.get("JARVIS_NTFY_SERVER",
    "https://ntfy.sh")` as untouched context, so an owner who set only
    JARVIS_NTFY_TOPIC - which is all the setup notes ever asked for - had every
    card title posted to a public broker whose topic name is the only secret.
    Rule 1 does not allow that, and a place nobody picked is not one anybody
    agreed to. Both settings must now be there.

    This one runs whether or not the owner's jarvis_gate.py is on the machine:
    what it reads is the patch in this repository, which is what apply-patches
    puts there.
    """
    text = (REPO / "backend" / "gate-push.patch").read_text(encoding="utf-8")
    after = _after_image(text)
    server = [ln for ln in after if ln.startswith("NTFY_SERVER = ")]
    guard = [ln.strip() for ln in after if ln.strip().startswith("if not NTFY_TOPIC")]

    check("the installed file has exactly one NTFY_SERVER line", len(server) == 1, server)
    check("... and it has NO default destination",
          bool(server) and 'JARVIS_NTFY_SERVER", "")' in server[0], server)
    check("... the guard needs BOTH the topic and the server",
          bool(guard) and "or not NTFY_SERVER" in guard[0], guard)

    if not (len(server) == 1 and guard):
        return
    topic_set = "my-topic"
    # The owner set a topic but no server: the old default filled in ntfy.sh.
    check("a topic with no server is not pushed anywhere",
          _guard_says_send(server[0], guard[0], topic_set, "") is False)
    # And the other way round: a server is not a channel.
    check("a server with no topic is not pushed either",
          _guard_says_send(server[0], guard[0], "", "https://ntfy.example") is False)
    # CONTROL: both, chosen by the owner, and it does go - so the two checks
    # above are measuring the guard and not a guard that never opens.
    check("CONTROL: both set by the owner, and the push does go",
          _guard_says_send(server[0], guard[0], topic_set, "https://ntfy.example") is True)

    # CONTROL ON THE CONTROL: the same harness, over the line this patch
    # replaced, must say a topic alone WOULD have been sent - otherwise the
    # first two checks above would pass on any text at all.
    old = 'NTFY_SERVER = os.environ.get("JARVIS_NTFY_SERVER", "https://ntfy.sh").rstrip("/")'
    check("REJECTED: with the old default, a topic alone WAS sent to ntfy.sh",
          _guard_says_send(old, guard[0], topic_set, "") is True,
          "the harness cannot tell the two defaults apart - these checks prove nothing")


def t_push_stops_while_lockdown_is_on():
    """Lockdown (2026-09-28): every way out of this PC asks first, or stops. A
    push is a way out and nothing asks first on its path, so it must STOP.
    Added 2026-12-11 (the privacy review found it was not covered)."""
    if G is None:
        return skip(_NO_MODULE)

    def run(fake):
        saved = sys.modules.get("jarvis_asks_first")
        if fake is None:
            sys.modules["jarvis_asks_first"] = None        # import raises ImportError
        else:
            m = types.ModuleType("jarvis_asks_first")
            m.lockdown_on = fake
            sys.modules["jarvis_asks_first"] = m
        try:
            return captured("(no details)")
        finally:
            if saved is None:
                sys.modules.pop("jarvis_asks_first", None)
            else:
                sys.modules["jarvis_asks_first"] = saved

    def boom():
        raise RuntimeError("cannot tell")

    check("Lockdown ON: nothing is pushed", run(lambda: True) == [])
    check("Lockdown that cannot be read counts as ON: nothing is pushed", run(boom) == [])
    check("CONTROL Lockdown OFF: the push is sent as before", len(run(lambda: False)) == 1)
    check("CONTROL no Lockdown module on this PC: the push is sent as before", len(run(None)) == 1)


if __name__ == "__main__":
    for fn in (t_redact_keeps_shape_drops_values, t_push_sends_only_what_it_was_given,
               t_the_push_redaction_does_not_ride_the_logging_switch,
               t_push_refuses_while_tainted,
               t_push_stops_while_lockdown_is_on,
               t_the_push_has_no_default_destination,
               t_call_sites_redact,
               t_the_call_site_check_can_actually_fail):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
