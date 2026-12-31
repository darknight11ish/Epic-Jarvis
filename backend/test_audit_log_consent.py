"""test_audit_log_consent.py - the technical audit log is OFF unless the owner agreed.

    py -3 backend/test_audit_log_consent.py

LOG-03 of LOG-POLICY-2026-12-30.md. The owner's rule: no logs unless clearly
agreed or essential. The technical audit log (`~/.openjarvis/logs/
jarvis-YYYY-MM-DD.jsonl`) is not needed for the gate to work, so it is off by
default and on only with an explicit config agreement:

    [logging]
    enabled = true
    owner_consented = true

An existing PC whose file says only `enabled = true` - what every release
before 2026-12-31 shipped - stays OFF. That value was the installer's default,
not the owner's answer, and nothing rewrites the owner's file. A fresh install
ships both false. The old dead `log_every_*` flags are gone; every remaining
`[logging]` key is read by code.

What is checked:
  * the shipped config says enabled = false and owner_consented = false, and
    a fresh install writes no log;
  * an old config with only `enabled = true` writes no log and is not edited;
  * explicit consent (both lines true) makes audit_log write again, and
    removing it stops the log;
  * consent is a real boolean: a string "true" and either key alone are OFF;
  * audit_log stays best-effort (returns False, never raises) and the failure
    prints once, not once per event;
  * the gate's own redaction still happens before the line is written;
  * every remaining [logging] key is read somewhere in the backend, the three
    log_every_* flags are gone from both shipped copies, and both copies are
    the same file;
  * skill discovery writes nothing, offers nothing and says why when logging
    is off, even when old daily files still sit on disk;
  * tool history says logging is off and that its counts are only old files.

Everything runs in temp folders and against the shipped template copied to
temp. No live config, log, approvals DB or home folder is touched.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import tomllib
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-audit-consent-"))
# Before anything imports jarvis_framework: CONFIG_DIR is read once, at import.
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "cfg")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "cfg")
# This suite chooses its own config/log folders; the runner's JARVIS_LOG_DIR and
# any inherited JARVIS_FRAMEWORK_TOML must not redirect what it measures.
os.environ.pop("JARVIS_LOG_DIR", None)
os.environ.pop("JARVIS_FRAMEWORK_TOML", None)

sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("rebuilt/jarvis_framework.py", "jarvis_skill_discovery.py",
                "jarvis_brain_reads.py")

# The rebuilt framework is the code under test, ahead of any other copy.
sys.path.insert(0, str(HERE / "rebuilt"))
import jarvis_framework as FW  # noqa: E402
import jarvis_skill_discovery as SD  # noqa: E402
import jarvis_brain_reads as BR  # noqa: E402

# jarvis_gate.py is the owner's own file. It is present in the published base;
# where it is missing the redaction check is skipped, never counted as a pass.
sys.path.append(str(REPO / "jarvis-backend"))
try:
    import jarvis_gate as GATE  # noqa: E402
except Exception:                                            # noqa: BLE001
    GATE = None

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (("\n      " + str(detail)) if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print("skip  " + why)


_ORIG_LOAD = FW.load_framework
_ORIG_ENV = os.environ.get("JARVIS_FRAMEWORK_TOML")


def _restore():
    FW.load_framework = _ORIG_LOAD
    if _ORIG_ENV is None:
        os.environ.pop("JARVIS_FRAMEWORK_TOML", None)
    else:
        os.environ["JARVIS_FRAMEWORK_TOML"] = _ORIG_ENV
    try:
        FW.reload_framework()
    except Exception:
        pass


def _case(name: str) -> Path:
    """A fresh folder for one test."""
    d = _TMP / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _toml(path: Path, logging: str) -> Path:
    path.write_text("[logging]\n" + logging, encoding="utf-8")
    os.environ["JARVIS_FRAMEWORK_TOML"] = str(path)
    FW.reload_framework()
    return path


def _shipped() -> str:
    return (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")


def _logs(dirpath: Path) -> list:
    return sorted(p.name for p in dirpath.glob("jarvis-*.jsonl"))


def _rows(dirpath: Path) -> list:
    out = []
    for p in sorted(dirpath.glob("jarvis-*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    return out


# --------------------------------------------------------------------------
#   Defaults: fresh install and old config
# --------------------------------------------------------------------------

def t_a_fresh_install_writes_no_log():
    d = _case("fresh")
    logs = d / "logs"
    logs.mkdir()
    # The shipped template, with only log_directory moved to this run's temp
    # folder so that a write (if any) is visible here and never touches home.
    raw = _shipped()
    raw_cfg = tomllib.loads(raw)
    check("the shipped template ships the technical audit log OFF",
          raw_cfg["logging"].get("enabled") is False
          and raw_cfg["logging"].get("owner_consented") is False,
          raw_cfg.get("logging"))
    check("... and has no log_every_* dead flags",
          [k for k in raw_cfg["logging"] if k.startswith("log_every_")] == [],
          raw_cfg.get("logging"))
    text = raw.replace('log_directory = "~/.openjarvis/logs/"',
                       f"log_directory = '{logs.as_posix()}'")
    cfg = d / "jarvis-framework.toml"
    cfg.write_text(text, encoding="utf-8")
    os.environ["JARVIS_FRAMEWORK_TOML"] = str(cfg)
    FW.reload_framework()
    check("a fresh install's logging_enabled() is False", FW.logging_enabled() is False)
    check("... log_dir() would have used the temp folder",
          FW.log_dir() == logs, (FW.log_dir(), logs))
    check("... audit_log does not write", FW.audit_log("gate.asked", {"action": "x"}) is False)
    check("... and no log file or folder was created", _logs(logs) == [], _logs(logs))
    check("status() reports logging off", FW.status().get("logging_enabled") is False,
          FW.status())
    _restore()


def t_an_old_config_with_only_enabled_true_writes_no_log():
    d = _case("old")
    logs = d / "logs"
    logs.mkdir()
    cfg = _toml(d / "jarvis-framework.toml",
                f"enabled = true\nlog_directory = '{logs.as_posix()}'\n")
    before = cfg.read_bytes()
    check("the old shipped value (only enabled = true) is OFF",
          FW.logging_enabled() is False)
    reason = FW.logging_off_reason()
    check("... and says the owner has not agreed",
          "owner_consented" in reason and "not agreed" in reason, reason)
    check("... audit_log writes nothing", FW.audit_log("gate.asked", {"action": "x"}) is False)
    check("... and no log file exists", _logs(logs) == [], _logs(logs))
    check("... with no silent migration: the owner's file is byte-for-byte unchanged",
          cfg.read_bytes() == before, cfg.read_text(encoding="utf-8"))
    check("status() reports logging off and not consented",
          FW.status().get("logging_enabled") is False
          and FW.status().get("logging_owner_consented") is False, FW.status())
    _restore()


def t_consent_is_a_real_boolean_and_both_keys_are_needed():
    d = _case("both")
    logs = d / "logs"
    logs.mkdir()
    for label, body, want in (
            ("enabled = true only", f"enabled = true\nlog_directory = '{logs.as_posix()}'\n", False),
            ("owner_consented = true only",
             f"owner_consented = true\nlog_directory = '{logs.as_posix()}'\n", False),
            ("owner_consented as the string \"true\"",
             f"enabled = true\nowner_consented = \"true\"\nlog_directory = '{logs.as_posix()}'\n", False),
            ("both true", f"enabled = true\nowner_consented = true\nlog_directory = '{logs.as_posix()}'\n", True)):
        _toml(d / "jarvis-framework.toml", body)
        check(f"{label}: logging_enabled() is {want}", FW.logging_enabled() is want,
              (label, FW.logging_enabled()))
        wrote = FW.audit_log("consent.check", {"label": label})
        check(f"{label}: audit_log returns {want}", wrote is want, (label, wrote))
    _restore()


# --------------------------------------------------------------------------
#   Explicit consent: the log works, and turning it off stops it
# --------------------------------------------------------------------------

def t_explicit_consent_makes_logging_work_and_turning_it_off_stops_it():
    d = _case("consent")
    logs = d / "logs"
    logs.mkdir()
    cfg = _toml(d / "jarvis-framework.toml",
                f"enabled = true\nowner_consented = true\nlog_directory = '{logs.as_posix()}'\n")
    check("both true: logging_enabled() is True", FW.logging_enabled() is True)
    check("... and logging_off_reason() is empty", FW.logging_off_reason() == "",
          FW.logging_off_reason())
    wrote = FW.audit_log("gate.asked", {"action": "web_search", "count": 2})
    check("audit_log writes and returns True", wrote is True, wrote)
    files = _logs(logs)
    check("one daily file is written", len(files) == 1
          and bool(re.fullmatch(r"jarvis-\d{4}-\d{2}-\d{2}\.jsonl", files[0])), files)
    rows = _rows(logs)
    check("the line has t, iso, event and detail",
          len(rows) == 1 and {"t", "iso", "event", "detail"} <= set(rows[0]), rows)
    check("... and holds the event and detail it was given",
          rows and rows[0]["event"] == "gate.asked"
          and rows[0]["detail"] == {"action": "web_search", "count": 2}, rows)
    check("status() reports logging on and consented",
          FW.status().get("logging_enabled") is True
          and FW.status().get("logging_owner_consented") is True, FW.status())

    # Removing the agreement stops new lines at once. Old lines are not deleted.
    cfg.write_text(f"[logging]\nenabled = true\nowner_consented = false\n"
                   f"log_directory = '{logs.as_posix()}'\n", encoding="utf-8")
    FW.reload_framework()
    check("consent removed: logging_enabled() is False", FW.logging_enabled() is False)
    check("... audit_log writes nothing", FW.audit_log("gate.denied", {"action": "x"}) is False)
    check("... and the old line is left for cleanup, untouched", len(_rows(logs)) == 1,
          _rows(logs))
    _restore()


def t_audit_log_is_best_effort_when_consented():
    d = _case("best-effort")
    blocked = d / "not-a-folder.txt"
    blocked.write_text("a file where the log folder would go", encoding="utf-8")
    _toml(d / "jarvis-framework.toml",
          f"enabled = true\nowner_consented = true\nlog_directory = '{blocked.as_posix()}'\n")
    FW._LOG_FAILED = False
    err = io.StringIO()
    raised = None
    first = second = None
    try:
        with contextlib.redirect_stderr(err):
            first = FW.audit_log("one", {"a": 1})
            second = FW.audit_log("two", {"a": 2})
    except Exception as exc:                                # noqa: BLE001
        raised = f"{type(exc).__name__}: {exc}"
    check("a log that cannot be written never raises", raised is None, raised)
    check("... audit_log returns False both times", first is False and second is False,
          (first, second))
    check("... and says so once, not once per event",
          err.getvalue().count("audit log write FAILED") == 1, err.getvalue())
    _restore()


def t_gate_redaction_still_happens_before_the_line_is_written():
    if GATE is None:
        skip("jarvis_gate.py is not on this machine; redaction is covered by "
             "test_gate_push.py and test_gate_outcome.py where it is")
        return
    d = _case("redact")
    logs = d / "logs"
    logs.mkdir()
    _toml(d / "jarvis-framework.toml",
          f"enabled = true\nowner_consented = true\n"
          f"redact_private_content_in_logs = true\n"
          f"log_directory = '{logs.as_posix()}'\n")
    sensitive = {
        "command": "grep -r 'password' /home/mario/.env",
        "recipient": "dr.okafor@clinic.example",
        "note": "Lucia peanut allergy - reschedule Thursday 4pm",
    }
    redacted = GATE._redact(sensitive)
    wrote = FW.audit_log("gate.asked", redacted)
    blob = "\n".join(p.read_text(encoding="utf-8")
                     for p in sorted(logs.glob("jarvis-*.jsonl")))
    check("redacted detail reaches the log", wrote is True and "gate.asked" in blob,
          (wrote, blob[:200]))
    for secret in ("password", "/home/mario", "dr.okafor@clinic.example", "Lucia", "peanut"):
        check(f"the private text {secret!r} is not in the written line",
              secret not in blob, blob[:300])
    check("the redaction marker is there", "<redacted" in blob, blob[:300])
    _restore()


# --------------------------------------------------------------------------
#   No dead flags; both shipped copies agree
# --------------------------------------------------------------------------

def t_no_dead_logging_flags_and_both_shipped_copies_agree():
    paths = [HERE / "rebuilt" / "jarvis-framework.toml",
             REPO / "jarvis-backend" / "jarvis-framework.toml"]
    texts = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        texts.append(text)
        cfg = tomllib.loads(text).get("logging", {})
        dead = [k for k in cfg if k.startswith("log_every_")]
        check(f"{path.parent.name}/jarvis-framework.toml: no log_every_* flags",
              dead == [], dead)
        check(f"{path.parent.name}/jarvis-framework.toml: no unread marker flags",
              "persistence_implemented" not in cfg
              and "log_write_failures_are_visible" not in cfg, cfg)
        check(f"{path.parent.name}/jarvis-framework.toml: ships enabled = false and "
              f"owner_consented = false",
              cfg.get("enabled") is False and cfg.get("owner_consented") is False, cfg)
        check(f"{path.parent.name}/jarvis-framework.toml: comments explain the consent "
              f"and the old-config case",
              "owner_consented" in text and "was the installer's default" in text,
              "the comments must say how to agree and that an old enabled = true is not it")
    check("both shipped copies are byte-identical", texts[0].encode() == texts[1].encode())
    for name in ("jarvis-backend/jarvis_framework.py", "backend/rebuilt/jarvis_framework.py"):
        src = (REPO / name).read_text(encoding="utf-8")
        check(f"{name}: no dead log_every_* key is read or named",
              "log_every_" not in src)
        check(f"{name}: logging_enabled() requires the owner_consented key",
              "owner_consented" in src and "cfg.get(\"enabled\") is True" in src)


# --------------------------------------------------------------------------
#   Skill discovery and tool history when logging is off
# --------------------------------------------------------------------------

_SETTINGS = {"enabled": True, "min_repeats": 3, "window_days": 30, "every_hours": 24}


def _write_skill_logs(logs: Path) -> None:
    """Three real audit lines through the real writer, as a consented PC would
    have written before consent was removed."""
    for _ in range(3):
        ok = SD.record_turn([{"tool": "notes_search", "ran": True, "ok": True, "outcome": "auto"},
                             {"tool": "calendar_read", "ran": True, "ok": True, "outcome": "auto"}])
        assert ok is True, "record_turn did not write"


def t_skill_discovery_off_writes_nothing_offers_nothing_and_says_why():
    d = _case("skill-off")
    logs = d / "logs"
    logs.mkdir()
    ledger = d / "skill-offers.json"
    skills = d / "skills"
    cfg = {"logging": {"enabled": True, "owner_consented": True,
                       "log_directory": str(logs)}}
    FW.load_framework = lambda *a, **k: json.loads(json.dumps(cfg))
    try:
        _write_skill_logs(logs)
        check("CONTROL: with consent, three turns are on disk", len(_rows(logs)) == 3,
              _rows(logs))
        # The old shipped shape: enabled = true, no owner_consented.
        cfg["logging"].pop("owner_consented")
        check("with only the old enabled = true, record_turn writes nothing",
              SD.record_turn([{"tool": "notes_search", "ran": True, "ok": True,
                               "outcome": "auto"},
                              {"tool": "calendar_read", "ran": True, "ok": True,
                               "outcome": "auto"}]) is False)
        check("... and no new line appears", len(_rows(logs)) == 3, _rows(logs))
        check("plan() makes no offer from the old lines",
              SD.plan(ledger=ledger, skills_dir=skills, settings=_SETTINGS) is None)
        check("maybe_offer_async() starts no thread",
              SD.maybe_offer_async() is False)
        check("no offer ledger is written", SD.load_ledger(ledger) == [])
        v = SD.view(ledger=ledger, settings=_SETTINGS, tier_of=lambda a: "ask")
        check("view says recording is off", v.get("recording") is False, v)
        check("... and says why, naming the owner's missing agreement",
              "owner_consented" in (v.get("why_off") or ""), v.get("why_off"))
        check("... with no chains counted from the old files",
              v.get("chains") == [], v.get("chains"))
        check("... and no next offer time", v.get("next_offer_after") is None,
              v.get("next_offer_after"))
    finally:
        _restore()


def t_tool_history_says_when_logging_is_off_and_where_old_counts_come_from():
    got = {"tools": {"web_search": {"used": 3, "failed": 1, "not_run": 0,
                                    "last_used": 1_800_000_000.0}},
           "switches": []}
    view = dict(history=got, enabled={"web_search"}, known=["web_search"],
                label=lambda n: n.replace("_", " ").title())
    code, out = BR.tool_history_view({}, logging=False, **view)
    check("the route answers while logging is off", code == 200 and out.get("ok") is True,
          (code, out))
    check("... saying logging is off", out.get("logging") is False, out.get("logging"))
    check("... and that counts are only from old log files",
          out.get("note") == BR.TOOL_HISTORY_NOTE_OFF
          and "technical audit log is off" in out.get("note", "")
          and "old log files" in out.get("note", ""), out.get("note"))
    check("... and it still lists the tools with their state",
          any(r["tool"] == "web_search" and r["used"] == 3 for r in out["tools"]),
          out.get("tools"))

    code, out = BR.tool_history_view({}, logging=True, **view)
    check("with logging on, the ordinary note is used",
          out.get("logging") is True and out.get("note") == BR.TOOL_HISTORY_NOTE,
          out.get("note"))

    # And with logging not supplied by the test, the route asks the framework:
    # an old config with only enabled = true must come back logging: false.
    d = _case("toolhistory-default")
    logs = d / "logs"
    logs.mkdir()
    _toml(d / "jarvis-framework.toml",
          f"enabled = true\nlog_directory = '{logs.as_posix()}'\n")
    try:
        code, out = BR.tool_history_view({}, **view)
        check("the route's own default reads logging_enabled(): old config is off",
              code == 200 and out.get("logging") is False
              and out.get("note") == BR.TOOL_HISTORY_NOTE_OFF, out)
    finally:
        _restore()


if __name__ == "__main__":
    for fn in (t_a_fresh_install_writes_no_log,
               t_an_old_config_with_only_enabled_true_writes_no_log,
               t_consent_is_a_real_boolean_and_both_keys_are_needed,
               t_explicit_consent_makes_logging_work_and_turning_it_off_stops_it,
               t_audit_log_is_best_effort_when_consented,
               t_gate_redaction_still_happens_before_the_line_is_written,
               t_no_dead_logging_flags_and_both_shipped_copies_agree,
               t_skill_discovery_off_writes_nothing_offers_nothing_and_says_why,
               t_tool_history_says_when_logging_is_off_and_where_old_counts_come_from):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    if SKIPPED:
        print("skipped: " + "; ".join(SKIPPED))
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
