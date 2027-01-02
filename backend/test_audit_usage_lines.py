"""test_audit_usage_lines.py - which lines of the PC's own log follow the usage
history switch, and which are written whatever it says.

Proves, with a real log in a temporary folder:
* with usage history off (and with its file missing or damaged, or its module
  gone) EVERY line named "kept" in fixtures/audit_events.json is still written,
  approvals, grants, refusals and security events among them;
* with it off no technical usage line is written; with it on they all are;
* a name nobody has sorted is written;
* a "route" line counts as usage only for an ordinary answer from this PC's own
  model: a cloud, tainted, moved or unclear one is always written;
* a private or Incognito answer adds no technical line even with it on;
* the gate's own function really writes an approval and a refusal with it off;
* the list in the code and the sorted list agree.

Run: python -B backend/test_audit_usage_lines.py
"""

from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TMP = Path(tempfile.mkdtemp(prefix="audit-usage-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_LOG_DIR"] = str(TMP / "logs")
os.environ["JARVIS_APPROVALS_DB"] = str(TMP / "approvals.db")
sys.path[:0] = [str(HERE), str(HERE / "rebuilt"), str(REPO / "jarvis-backend")]

import jarvis_framework as FW  # noqa: E402
import jarvis_speed as S  # noqa: E402

PASSED: list = []
FAILED: list = []
SORTED = json.loads((HERE / "fixtures" / "audit_events.json").read_text(encoding="utf-8"))
#: Words no technical usage line may have in its name.
SAFETY = ("gate", "grant", "card", "approv", "den", "refus", "deni", "security", "lock", "fail",
          "block", "undo", "delete", "erase", "switch", "voiceprint", "devices", "policy")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def scan(folder):
    """{'module: name'} for every name written in the code as plain text."""
    out = set()
    for f in sorted(Path(folder).glob("jarvis_*.py")):
        mod = f.stem[len("jarvis_"):]
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not (isinstance(n, ast.Call) and n.args):
                continue
            called = str(getattr(n.func, "attr", getattr(n.func, "id", "")))
            if "audit" not in called.lower() or called == "audit_detail":
                continue
            a = n.args[0]
            for e in ((a.body, a.orelse) if isinstance(a, ast.IfExp) else (a,)):
                if isinstance(e, ast.Constant) and isinstance(e.value, str):
                    out.add(f"{mod}: {e.value}")
    return out


def log():
    f = TMP / "logs" / FW.log_name()
    return [json.loads(x)["event"] for x in f.read_text(encoding="utf-8").splitlines()] \
        if f.exists() else []


def written(events, detail=None):
    """Which of `events` really reached the file."""
    (TMP / "logs" / FW.log_name()).unlink(missing_ok=True)
    said = [e for e in events if FW.audit_log(e, detail or {})]
    got = log()
    check("...and what it answers is what it did", said == got, (len(said), len(got)))
    return got


def names(kind):
    return sorted({x.split(": ", 1)[1] for x in SORTED[kind]})


def t_the_lists_agree():
    check("the usage list in the code is the sorted one", set(names("usage")) == set(FW.USAGE_EVENTS),
          set(names("usage")) ^ set(FW.USAGE_EVENTS))
    check("no name is both usage and kept",
          not set(names("kept")) & (set(names("usage")) | set(names("split"))))
    bad = [e for e in FW.USAGE_EVENTS if any(w in e.replace("second_card.", "") for w in SAFETY)]
    check("no usage line is named like a safety record", not bad, bad)
    now = scan(REPO / "jarvis-backend")
    listed = set(SORTED["usage"]) | set(SORTED["kept"]) | set(SORTED["split"])
    check("every usage line is still written somewhere", set(SORTED["usage"]) <= now,
          set(SORTED["usage"]) - now)
    if now - listed:
        print("note  not sorted yet, so always written:", ", ".join(sorted(now - listed)))


def t_off_keeps_every_safety_record():
    kept = names("kept")
    must = ["gate.approved", "gate.denied", "gate.refused", "gate.granted", "gate.grant_made",
            "gate.grant_ended", "gate.auto", "gate.taint_latched", "granted", "lock.approved",
            "devices.paired", "approval_policy.changed", "learning.off"]
    check("the kept list names the safety records", set(must) <= set(kept), set(must) - set(kept))
    S.set_recording(False)
    check("switch off: every kept line is written", written(kept) == kept)
    check("switch off: no usage line is", written(names("usage")) == [])
    check("switch off: a name nobody sorted is written", written(["brand.new", "agent.chain"])
          == ["brand.new", "agent.chain"])
    S.consent_path().write_text("{broken", encoding="utf-8")
    check("damaged switch file: kept lines are written", written(kept) == kept)
    check("damaged switch file: usage lines are not", written(names("usage")) == [])
    S.consent_path().unlink()
    check("no switch file: kept lines are written", written(kept) == kept)
    real = sys.modules["jarvis_speed"]
    sys.modules["jarvis_speed"] = None
    try:
        check("no speed module: kept lines are written", written(kept) == kept)
        check("no speed module: usage lines are not", written(names("usage")) == [])
    finally:
        sys.modules["jarvis_speed"] = real


def t_on_writes_them():
    S.set_recording(True)
    check("switch on: every usage line is written", written(names("usage")) == names("usage"))
    S._current.meter = types.SimpleNamespace(keep=False)
    try:
        check("...but not for a private or Incognito answer", written(["jobs.tick"]) == [])
        check("...whose safety records still are", written(["gate.denied"]) == ["gate.denied"])
    finally:
        S._current.meter = None
    S.set_recording(False)
    check("switched off again, at once", written(["jobs.tick"]) == [])


def t_route():
    (TMP / "config.toml").write_text('\ufeff[intelligence]\ndefault_model = "qwen3:8b"\n', encoding="utf-8")
    sys.modules.pop("jarvis_models", None)
    plain = {"lane": "qwen3:8b", "gate": "complexity", "tainted": False, "degraded_from": None}
    for gate in ("complexity", "unavailable", "checked", "manual"):
        check(f"an ordinary local answer is usage: {gate}",
              written(["route"], {**plain, "gate": gate}) == [])
    for gate in ("private", "secret", "kind_never", "kind_route", "lockdown", "taint", "image", "file",
                 "screen", "screenshot", "offer", "budget", "privacy", "escalate", "brand_new", "", None):
        check(f"a route line kept here for a reason is written: {gate!r}",
              written(["route"], {**plain, "gate": gate}) == ["route"])
    check("a route line with no gate is written",
          written(["route"], {k: v for k, v in plain.items() if k != "gate"}) == ["route"])
    for why, change in (("another lane", {"lane": "jarvis-escalate"}), ("tainted", {"tainted": True}),
                        ("moved lane", {"degraded_from": "jarvis-escalate"}),
                        ("no lane", {"lane": ""}), ("manual", {"lane": "manual"}),
                        ("taint unknown", {"tainted": None})):
        check(f"a route line is kept: {why}", written(["route"], {**plain, **change}) == ["route"])
    sys.modules["jarvis_models"] = types.SimpleNamespace(current_model=lambda: "gemma3:12b")
    check("an approved model switch is followed",
          written(["route"], {**plain, "lane": "gemma3:12b"}) == []
          and written(["route"], plain) == ["route"])
    sys.modules["jarvis_models"] = types.SimpleNamespace(current_model=lambda: "gpt-oss:120b-cloud")
    check("a cloud model is never 'this PC'",
          written(["route"], {**plain, "lane": "gpt-oss:120b-cloud"}) == ["route"])
    sys.modules.pop("jarvis_models", None)
    (TMP / "config.toml").unlink()
    check("nothing says which model is local: kept", written(["route"], plain) == ["route"])


def t_the_gate_for_real():
    import jarvis_gate as G
    (TMP / "logs" / FW.log_name()).unlink(missing_ok=True)
    G._audit("gate.approved", {"id": "1", "action": "send_email"})
    G._audit("gate.refused", {"id": "2", "action": "delete_file"})
    G.withdraw("nothing")
    check("the gate writes an approval and a refusal with usage history off",
          not S.recording_on() and log() == ["gate.approved", "gate.refused"], log())


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_"):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
