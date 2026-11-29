"""test_broker_registry_pin.py: the vendored broker list is pinned and dated.

    py -3 backend/test_broker_registry_pin.py

THE OWNER'S RULING (2026-11-28 15:25 PT, Q5): "keep it vendored in git (SHA-256
pinned, zero new outbound hosts, easy to audit) ... Include a `refreshed_at`
date field so Atlas can report the registry's age and remind the owner
quarterly when a refresh is due."

WHAT THIS SUITE PROVES:

  * the file shipped in this repository hashes to the constant the code holds,
    and so does its published-base twin - the pin is about THESE bytes;
  * `read_broker_registry` refuses any copy whose bytes do not hash to the pin,
    in plain words that name the pin, and callers get zeros rather than the
    unpinned data; the refusal is the FIRST check (a truncated, unparseable
    copy also reports the pin, not "not readable JSON");
  * reading the registry writes nothing: the file's hash is unchanged after a
    count;
  * the age is read from the file's own `refreshed_at`, never from the network
    or a guess: a fixed day gives a fixed age, a malformed date claims NO age,
    a date in the future answers 0 rather than a negative age, and the
    quarterly reminder starts at exactly 90 days;
  * `refreshed_at` is not older than the newest capture the three sources
    recorded - the list cannot claim to be fresher than the data inside it;
  * the status answer gains ONE additive line (the age, or the reminder) and
    keeps every sentence #1566 pinned.

Nothing here touches the network, the owner's tracker database or the shipped
file itself: the bad copies live in a temp folder and the module's path reader
is replaced for each check.
"""
import hashlib
import os
import sys
import tempfile
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-registry-pin-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
_HOME = _TMP / "home"
_HOME.mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_HOME)
os.environ["JARVIS_HOME"] = str(_HOME)

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import jarvis_privacy_removal as PR  # noqa: E402
import jarvis_quick as Q  # noqa: E402

REGISTRY = HERE / PR.REGISTRY_FILE
TWIN = REPO / "jarvis-backend" / PR.REGISTRY_FILE
PASSED, FAILED = [], []

#: The day the suite measures against. `refreshed_at` is 2026-11-26, so this is
#: three days later - fixed, so a clock rollover cannot change the number.
TODAY = "2026-11-29"


def check(name: str, ok: bool, detail=None) -> None:
    if ok:
        PASSED.append(name)
        print("ok    " + name)
    else:
        FAILED.append(name)
        print("FAIL  " + name + (" | " + repr(detail) if detail is not None else ""))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _with_path(path: Path, fn):
    """Run `fn` while the module's registry path points at `path`."""
    saved = PR.broker_registry_path
    PR.broker_registry_path = lambda: path
    PR._REGISTRY_MEMO.clear()
    try:
        return fn()
    finally:
        PR.broker_registry_path = saved
        PR._REGISTRY_MEMO.clear()


def _write(name: str, mutate) -> Path:
    """A copy of the shipped registry with one deliberate change."""
    doc = PR.read_broker_registry()[0]
    doc = dict(doc)
    mutate(doc)
    import json
    path = _TMP / name
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
#   The pin
# ---------------------------------------------------------------------------

def t_the_shipped_file_and_its_twin_hash_to_the_pin():
    check("the pin is a 64-hex SHA-256",
          len(PR.REGISTRY_SHA256) == 64 and
          all(c in "0123456789abcdef" for c in PR.REGISTRY_SHA256),
          PR.REGISTRY_SHA256)
    check("the shipped registry hashes to the pin",
          _sha(REGISTRY) == PR.REGISTRY_SHA256, (_sha(REGISTRY), PR.REGISTRY_SHA256))
    check("the published-base twin hashes to the SAME pin",
          TWIN.is_file() and _sha(TWIN) == PR.REGISTRY_SHA256,
          (_sha(TWIN) if TWIN.is_file() else "missing", PR.REGISTRY_SHA256))
    check("the registry is the full vendored list, not a stub",
          REGISTRY.stat().st_size > 300_000, REGISTRY.stat().st_size)


def t_a_byte_flipped_copy_is_refused_and_names_the_pin():
    raw = bytearray(REGISTRY.read_bytes())
    raw[len(raw) // 2] ^= 0x01
    bad = _TMP / "flipped.json"
    bad.write_bytes(bytes(raw))
    doc, why = _with_path(bad, PR.read_broker_registry)
    check("an unpinned copy is refused", doc is None, doc)
    check("... the refusal names the pin",
          PR.REGISTRY_SHA256 in why and "sha256" in why, why)
    check("... and says the data is not used", "not used" in why, why)
    count = _with_path(bad, PR.broker_count)
    check("... and a caller gets zeros rather than unpinned data",
          count.get("total") == 0 and count.get("unique_emails") == 0, count)


def t_the_pin_is_checked_before_the_json_is_parsed():
    bad = _TMP / "truncated.json"
    bad.write_bytes(REGISTRY.read_bytes()[:1000])
    doc, why = _with_path(bad, PR.read_broker_registry)
    check("a truncated copy is refused", doc is None)
    check("... by the PIN, not by the JSON parser",
          "sha256" in why and "JSON" not in why, why)


def t_reading_the_registry_writes_nothing():
    before = _sha(REGISTRY)
    PR.broker_count()
    PR.registry_age_words()
    check("a count and an age read leave the file byte-identical",
          _sha(REGISTRY) == before, (_sha(REGISTRY), before))


# ---------------------------------------------------------------------------
#   refreshed_at, its evidence, and the age
# ---------------------------------------------------------------------------

def t_refreshed_at_is_present_and_not_older_than_the_sources():
    doc, why = PR.read_broker_registry()
    check("the registry reads", doc is not None, why)
    when = PR.registry_refreshed_at(doc)
    check("refreshed_at is a valid date", when != "", when)
    check("... and it is the file's own field",
          str(doc.get("refreshed_at")) == when, doc.get("refreshed_at"))
    captured = []
    for value in (doc.get("sources") or {}).values():
        if isinstance(value, dict):
            text = str(value.get("captured") or "").strip()
            if text:
                captured.append(date.fromisoformat(text))
    check("the three sources are still in the file",
          len(doc.get("sources") or {}) >= 3, list(doc.get("sources") or {}))
    check("refreshed_at is not older than the newest capture in the file",
          bool(captured) and date.fromisoformat(when) >= max(captured),
          (when, [d.isoformat() for d in captured]))
    check("... and it is not a future date the age would misreport",
          PR.registry_age_days(doc, today=TODAY) is not None and
          PR.registry_age_days(doc, today=TODAY) >= 0, TODAY)


def t_the_age_is_fixed_for_a_fixed_day():
    doc, _why = PR.read_broker_registry()
    when = date.fromisoformat(PR.registry_refreshed_at(doc))
    check("three days after 2026-11-26 is 3 days",
          PR.registry_age_days(doc, today="2026-11-29") ==
          (date(2026, 11, 29) - when).days,
          PR.registry_age_days(doc, today="2026-11-29"))
    check("the same day twice gives the same number",
          PR.registry_age_days(doc, today=TODAY) ==
          PR.registry_age_days(doc, today=TODAY))
    check("a date in the future answers 0, never a negative age",
          PR.registry_age_days(doc, today="2026-01-01") == 0,
          PR.registry_age_days(doc, today="2026-01-01"))


def t_the_quarterly_reminder_starts_at_ninety_days():
    doc, _why = PR.read_broker_registry()
    base = date.fromisoformat(PR.registry_refreshed_at(doc))
    for days, want_due in ((0, False), (89, False), (90, True), (91, True),
                           (365, True)):
        day = (base + timedelta(days=days)).isoformat()
        got_age = PR.registry_age_days(doc, today=day)
        got_due = PR.registry_refresh_due(doc, today=day)
        check("%d days old: age %d, due=%s" % (days, days, want_due),
              got_age == days and got_due is want_due, (got_age, got_due))
    words = PR.registry_age_words(doc, today=(base + timedelta(days=89)).isoformat())
    check("before the quarter the words give the date and age",
          "last refreshed on" in words and "89 days ago" in words, words)
    check("... and do not say a refresh is due",
          "refresh is due" not in words, words)
    words = PR.registry_age_words(doc, today=(base + timedelta(days=90)).isoformat())
    check("at the quarter the reminder sentence appears",
          "quarterly refresh is due" in words and
          str(PR.REGISTRY_REFRESH_DAYS) in words, words)


def t_a_missing_or_malformed_date_claims_no_age():
    doc, _why = PR.read_broker_registry()
    for label, broken in (
            ("missing", {k: v for k, v in doc.items() if k != "refreshed_at"}),
            ("malformed", dict(doc, refreshed_at="26/11/2026")),
            ("empty", dict(doc, refreshed_at="")),
    ):
        check("%s refreshed_at reads as no date" % label,
              PR.registry_refreshed_at(broken) == "", broken.get("refreshed_at"))
        check("... age None, not due, and no words",
              PR.registry_age_days(broken, today=TODAY) is None and
              PR.registry_refresh_due(broken, today=TODAY) is False and
              PR.registry_age_words(broken, today=TODAY) == "",
              PR.registry_refreshed_at(broken))


# ---------------------------------------------------------------------------
#   The one additive line in the status answer
# ---------------------------------------------------------------------------

def t_the_status_answer_gains_one_age_line_and_keeps_the_rest():
    saved = {"status_words": PR.status_words,
             "registry_age_words": PR.registry_age_words}
    try:
        PR.status_words = lambda: "BASE STATUS LINE"
        PR.registry_age_words = lambda *a, **k: "AGE LINE"
        out = Q.run(Q.Intent("privacy_status"), None, time.time())
        check("the status answer keeps its own sentences first",
              (out.reply or "").startswith("BASE STATUS LINE"), out.reply)
        check("... and adds exactly one age line",
              (out.reply or "") == "BASE STATUS LINE\nAGE LINE", out.reply)
        check("... under the privacy_status intent",
              out.intent == "privacy_status", out.intent)
        PR.registry_age_words = lambda *a, **k: ""
        out = Q.run(Q.Intent("privacy_status"), None, time.time())
        check("with no readable age the answer is unchanged",
              (out.reply or "") == "BASE STATUS LINE", out.reply)
    finally:
        for name, value in saved.items():
            setattr(PR, name, value)


# ---------------------------------------------------------------------------
#   The direct age question (2026-11-29, measured live)
# ---------------------------------------------------------------------------


def t_the_direct_age_question_answers_from_the_pinned_date():
    for said in ("how old is the broker list",
                 "when was the broker list refreshed",
                 "when was the broker list last refreshed",
                 "how old is the data broker list",
                 "is the broker list out of date"):
        intent = Q.match(said)
        check("%r is privacy_broker_age" % said,
              getattr(intent, "name", None) == "privacy_broker_age", intent)
    out = Q.run(Q.match("how old is the broker list"), None, time.time())
    reply = getattr(out, "reply", "") or ""
    doc, _why = PR.read_broker_registry()
    when = PR.registry_refreshed_at(doc)
    check("the direct answer names the pinned refreshed_at date",
          bool(when) and when in reply, reply)
    check("... and reports the age in days",
          "days ago" in reply or "day ago" in reply, reply)
    check("... and points at the full removal status",
          "remove my personal data from data brokers" in reply, reply)
    check("... it is read-only and raises no card",
          not getattr(out, "made", []), out)
    check("... under the privacy_broker_age intent",
          out.intent == "privacy_broker_age", out.intent)


def t_the_direct_age_question_handles_due_and_unreadable():
    saved = {"registry_age_words": PR.registry_age_words,
             "registry_refresh_due": PR.registry_refresh_due}
    try:
        PR.registry_age_words = lambda *a, **k: "AGE LINE"
        PR.registry_refresh_due = lambda *a, **k: True
        out = Q.run(Q.Intent("privacy_broker_age"), None, time.time())
        reply = out.reply or ""
        check("a due list keeps the age words", reply.startswith("AGE LINE"),
              reply)
        check("... and says a newer build is what refreshes it",
              "installing a newer build" in reply, reply)
        PR.registry_refresh_due = lambda *a, **k: False
        out = Q.run(Q.Intent("privacy_broker_age"), None, time.time())
        check("a list inside its quarter never claims a refresh is due",
              "installing a newer build" not in (out.reply or ""), out.reply)
        PR.registry_age_words = lambda *a, **k: ""
        out = Q.run(Q.Intent("privacy_broker_age"), None, time.time())
        check("an unreadable date says so instead of guessing an age",
              "carries no refresh date" in (out.reply or ""), out.reply)
    finally:
        for name, value in saved.items():
            setattr(PR, name, value)


def t_the_two_measured_privacy_sentences_keep_their_own_door():
    for said in ("remove my personal data from data brokers",
                 "what data brokers have my info"):
        intent = Q.match(said)
        check("%r is still privacy_status" % said,
              getattr(intent, "name", None) == "privacy_status", intent)
    check("the age question is in READ_ONLY_INTENTS",
          "privacy_broker_age" in Q.READ_ONLY_INTENTS)
    check("... and a private chat may answer it from this PC",
          "privacy_broker_age" in Q._PRIVATE_DETERMINISTIC_READS)


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("t_") and callable(fn)]
    for name, fn in tests:
        print("\n--- %s ---" % name)
        try:
            fn()
        except Exception:
            FAILED.append(name)
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
