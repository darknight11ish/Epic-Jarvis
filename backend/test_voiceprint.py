"""Write Like Me (jarvis_voiceprint.py): the stripping guarantee, the empty
block, the fail-closed scrubber guard, and the question Forget asks first.

    python3 test_voiceprint.py

What is proven, and why each one is here rather than left to a reader:

  - **NO DIGIT SURVIVES** stripping, for every row of the module's own
    docstring table and for the wider corpus below. This is the spine: the
    earlier engine left the day of a slash-date, an area code, a PIN and an
    order number in the text it handed to a model, and the owner asked for
    those gaps closed (2026-10-15).
  - the docstring's table IS the measured table - parsed out of the module and
    compared row by row, so the documentation cannot drift away from the code.
  - `_DATE` runs BEFORE `_PATH`, and the wrong order really does reproduce the
    old leak. That second half is the bite-proof: a check that cannot fail is
    not a check.
  - every label is lowercase, as the brief specifies.
  - zero exemplars returns "" and the rules header is NEVER emitted without
    exemplars under it.
  - the scrubber guard FAILS CLOSED: with no jarvis_scrub, nothing is written
    and no store file appears at all.
  - a password, key or one-time code in a sample is refused.
  - Forget refuses without `"confirm": true` and the row is still there
    afterwards (the owner's 2026-09-24 decision: it asks "are you sure?"
    first, because forgetting cannot be undone).
  - the engine does NOT import jarvis_style. The owner's decision is that the
    undelivered file is left alone; a `try: import jarvis_style` fallback would
    run the OLD code on the one machine that has it.

Everything runs against a scratch store in a temporary folder. Nothing here
touches `~/.openjarvis/voiceprint.db`.
"""
import ast
import inspect
import os
import re
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, require_shipped  # noqa: E402

require_shipped("jarvis_voiceprint.py")

# The store must be scratch before the module is imported: DB_ENV is read per
# call, but a test that forgets one of these would write to the owner's folder.
# The pattern is test_receipts.py:61-66 - a folder beside this suite, made
# fresh at the start and removed at the end - rather than tempfile.mkdtemp,
# which on Windows can produce a folder the confined process cannot open.
SCRATCH = HERE / "_voiceprint_test_tmp"
shutil.rmtree(SCRATCH, ignore_errors=True)
SCRATCH.mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(SCRATCH)
os.environ["JARVIS_VOICEPRINT_DB"] = str(SCRATCH / "voiceprint.db")

import jarvis_voiceprint as V  # noqa: E402

FAILED, PASSED = [], []

#: (input, expected output). The module's docstring carries this same table;
#: `t_the_docstring_table_is_the_measured_table` proves the two agree.
TABLE = [
    ("due 14/03/2026 today", "due [date] today"),
    ("due 03/14/2026 today", "due [date] today"),
    ("due 1/2/26 today", "due [date] today"),
    ("due 14-03-2026 today", "due [date] today"),
    ("due 2026-03-14 today", "due [number] today"),
    ("Meeting moved to 9:30 on Friday.", "Meeting moved to [time] on Friday."),
    ("the file is /home/user/notes.txt", "the file is [path]"),
    ("Send it to john.smith@example.com", "Send it to [email]"),
    ("ping me @mario on https://x.example", "ping me [handle] on [link]"),
    ("The budget is $12,500.", "The budget is [amount]."),
    ("The invoice for Acme Ltd is 89.99.", "The invoice for [name] [name] is [amount]."),
    ("I paid 1,200 for the boiler.", "I paid [amount] for the boiler."),
    ("I paid 4500 for the boiler.", "I paid [number] for the boiler."),
    ("The PIN is 4821.", "The PIN is [number]."),
    ("Order 55123 arrived.", "Order [number] arrived."),
    ("My postcode is CB1 2AB.", "My postcode is [postcode]."),
    ("Ring the dentist on 01223 456789.", "Ring the dentist on [number]."),
    ("Priya's number is 07700 900123.", "[name] number is [number]."),
    ("Account 44332211 with Barclays.", "Account [number] with [name]."),
    ("Send it to 12 Oak Street, Cambridge.", "Send it to [number] [name] [name], [name]."),
]

#: The cases Phase 1 measured as leaks in the earlier engine, named one by one
#: so a regression here is visible by name rather than as one aggregate number.
LEAK_CASES = [
    "due 14/03/2026 today",
    "due 03/14/2026 today",
    "due 1/2/26 today",
    "I paid 4500 for the boiler.",
    "I paid 1,200 for the boiler.",
    "The invoice for Acme Ltd is 89.99.",
    "The PIN is 4821.",
    "Order 55123 arrived.",
    "My postcode is CB1 2AB.",
    "Meeting moved to 9:30 on Friday.",
    "Ring the dentist on 01223 456789.",
    "Priya's number is 07700 900123.",
    "Send it to 12 Oak Street, Cambridge.",
]

#: Wider corpus: real-shaped prose, so the guarantee is not only about the
#: twenty rows somebody thought to write down.
WIDER = [
    "Invoice 88421 is due on 30/11/2026, reference AB-9931.",
    "Call me on +44 7700 900123 or 0161 496 0000.",
    "The meeting is at 14:45 in room 12, then 9.30am tomorrow.",
    "Budget approved: GBP 24,000, or about 18,750 after VAT at 20%.",
    "Server 10.0.0.4:8080 returned 503 twice on 2026-01-02 at 08:15.",
    "My NI number is QQ123456C and my postcode SW1A 1AA.",
    "Order #100234567 shipped from unit 4, 221B Baker Street.",
    "Version 3.11.2 fixed 17 of 22 issues (77.3%).",
]

#: The earlier engine's substitution order, kept here as the CONTROL. Applying
#: _PATH before _DATE is what produced 'due 14[path] today'; if this control
#: ever stops reproducing the leak, the bug is gone for a different reason and
#: the assertion below it is testing nothing.
_WRONG_ORDER = (V._URL, V._EMAIL, V._PATH, V._HANDLE, V._MONEY, V._DATE,
                V._PHONE, V._LONGNUM)


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def _digits(text: str) -> str:
    return "".join(ch for ch in (text or "") if ch.isdigit())


def t_no_digit_survives_the_table():
    for raw, want in TABLE:
        got, _n = V.strip_entities(raw)
        check(f"no digit survives: {raw!r}", not _digits(got), f"got {got!r}")
        check(f"and the text is what the table says: {raw!r}", got == want,
              f"got {got!r}\nwant {want!r}")


def t_no_digit_survives_the_leak_cases_by_name():
    for raw in LEAK_CASES:
        got, _n = V.strip_entities(raw)
        check(f"closed leak: {raw!r}", not _digits(got), f"got {got!r}")


def t_no_digit_survives_the_wider_corpus():
    for raw in WIDER:
        got, _n = V.strip_entities(raw)
        check(f"wider corpus: {raw!r}", not _digits(got), f"got {got!r}")


def t_no_digit_survives_the_module_docstring():
    # The strongest form: every line of the module's own prose, stripped.
    dirty = [ln for ln in (V.__doc__ or "").splitlines()
             if V.has_digits(V.strip_entities(ln)[0])]
    check("every line of the module docstring strips to no digits", not dirty,
          f"{len(dirty)} line(s), first: {dirty[:1]}")


def t_the_docstring_table_is_the_measured_table():
    """Parse the table out of the docstring and compare it with TABLE."""
    def unquote(s: str):
        s = s.strip()
        for q in ("'", '"'):
            if len(s) > 1 and s.startswith(q) and s.endswith(q):
                return s[1:-1]
        return None

    parsed, unparsed = [], []
    for line in (V.__doc__ or "").splitlines():
        m = re.match(r"^\s{4}(\S.*?)\s{2,}(\S.*?)\s*$", line)
        if not m:
            continue
        left, right = unquote(m.group(1)), unquote(m.group(2))
        if left is None or right is None:
            continue
        (parsed if left and right else unparsed).append((left, right))
    check("the docstring's table was parsed at all (else this proves nothing)",
          len(parsed) >= len(TABLE), f"parsed {len(parsed)} row(s)")
    check("the docstring's table IS the measured table, row for row",
          parsed == TABLE,
          f"only in docstring: {[r for r in parsed if r not in TABLE]}; "
          f"only in the suite: {[r for r in TABLE if r not in parsed]}; "
          f"unparsed: {unparsed}")


def t_a_slash_date_does_not_leak_its_leading_number():
    for raw in ("due 14/03/2026 today", "due 03/14/2026 today", "due 1/2/26 today"):
        got, _n = V.strip_entities(raw)
        check(f"{raw!r} becomes [date], not a path with the day left in front",
              got == "due [date] today", f"got {got!r}")


def t_the_date_runs_before_the_path():
    # The ORDER, asserted directly...
    order = [rx for rx, _lab in V.SUBSTITUTIONS]
    check("_DATE is applied before _PATH", order.index(V._DATE) < order.index(V._PATH),
          f"date at {order.index(V._DATE)}, path at {order.index(V._PATH)}")
    # ...and the bite-proof: the wrong order really does reproduce the leak.
    control = "due 14/03/2026 today"
    for rx, lab in zip(_WRONG_ORDER,
                       ("[link]", "[email]", "[path]", "[handle]", "[amount]",
                        "[date]", "[number]", "[number]")):
        control = rx.sub(lab, control)
    check("the control (date AFTER path) still reproduces the old leak",
          control == "due 14[path] today",
          f"the control produced {control!r}; if this is not the old leak, the "
          f"assertion above is not proving what it claims")


def t_labels_are_lowercase():
    labels = {lab for _rx, lab in V.SUBSTITUTIONS}
    check("every substitution label is lowercase and bracketed",
          all(lab == lab.lower() and lab.startswith("[") and lab.endswith("]")
              for lab in labels), f"{sorted(labels)}")
    check("no output label is ever uppercase", not any(
        lab != lab.lower() for _rx, lab in V.SUBSTITUTIONS))
    for raw, want in TABLE:
        got, _n = V.strip_entities(raw)
        check(f"lowercase only in {raw!r}", want == got, f"got {got!r}")
    check("the carried set is the 8 the earlier engine had, plus the new ones",
          len(V.SUBSTITUTIONS) == 11, f"{len(V.SUBSTITUTIONS)}")


def t_zero_exemplars_returns_empty():
    class Empty:
        def search(self, q, k=8, **kw):
            return []

    check("prompt_block with zero exemplars is the empty string",
          V.prompt_block("anything", store=Empty()) == "",
          repr(V.prompt_block("anything", store=Empty())))
    check("exemplars() with zero rows is an empty list",
          V.exemplars("anything", store=Empty()) == [])
    check("...and with an empty question too", V.prompt_block("", store=Empty()) == "")


def t_no_rules_header_without_exemplars():
    class Empty:
        def search(self, q, k=8, **kw):
            return []

    class One:
        def search(self, q, k=8, **kw):
            return [{"text": "Thanks for the note about the trip, I will sort it Friday.",
                     "source": "memory", "at": 1.0}]

    rules = V.rules_block()
    check("the rules header is a real, non-empty block", bool(rules.strip()))
    for question in ("", "anything", "a very specific question about Lisbon"):
        block = V.prompt_block(question, store=Empty())
        check(f"no rules header with no exemplars under it: {question!r}",
              rules not in block, repr(block[:120]))
        check(f"and the block is empty: {question!r}", block == "")
    block = V.prompt_block("Lisbon", store=One())
    check("with an exemplar, the rules header IS there", rules in block, repr(block[:160]))
    check("and the exemplar is under it", "[name] trip" in block or "trip" in block,
          repr(block))


def t_the_scrub_guard_fails_closed():
    real = V._scrubber
    fresh = SCRATCH / "never-written.db"
    if fresh.exists():
        fresh.unlink()
    os.environ["JARVIS_VOICEPRINT_DB"] = str(fresh)
    # NOTE: V.count() would itself open (and so create) the store, so the
    # existence check has to come before anything touches it.
    check("the scratch store does not exist yet", not fresh.exists(), f"{fresh}")
    try:
        V._scrubber = lambda: None
        check("no scrubber: the module knows it", V._scrubber() is None)
        check("no scrubber: add() writes nothing", V.add(V.KIND_SAMPLE, "Hello there.") == "")
        check("no scrubber: the store file was never created", not fresh.exists(),
              f"{fresh} exists")
        check("no scrubber: the count did not move", V.count() == 0, f"{V.count()}")
        code, out = V.handle_post(V.SAMPLE_PATH, {"text": "Hello there."})
        check("no scrubber: the route refuses rather than pretending",
              code == 503 and out.get("error") == "no_scrubber", f"{code} {out}")
    finally:
        V._scrubber = real
        os.environ["JARVIS_VOICEPRINT_DB"] = str(SCRATCH / "voiceprint.db")


def t_a_secret_is_never_stored():
    real = V._secret_in
    try:
        # Stand in for the project's own reader, so this test does not depend
        # on the shape of a real key.
        V._secret_in = lambda text: "hunter2" in text
        before = V.count()
        code, out = V.handle_post(V.SAMPLE_PATH,
                                 {"text": "my password is hunter2 by the way"})
        check("a sample holding a secret is refused", code == 400 and out.get("error") == "secret",
              f"{code} {out}")
        check("and nothing was written", V.count() == before)
        code, out = V.handle_post(V.EDIT_PATH,
                                 {"before": "draft", "after": "my password is hunter2"})
        check("an edit holding a secret is refused too",
              code == 400 and out.get("error") == "secret", f"{code} {out}")
        direct_before = V.count()
        check("add() ITSELF refuses a secret, not only the route",
              V.add(V.KIND_SAMPLE, "my password is hunter2 by the way") == "")
        check("... and a direct call wrote nothing", V.count() == direct_before)
    finally:
        V._secret_in = real


def t_exemplars_reads_the_owners_own_samples():
    """2026-10-20 audit Part I, catch 2A: exemplars() never queried
    voiceprint.db, so every calibration sample and edited draft the owner saved
    was invisible to prompt_block()."""
    class Empty:
        def search(self, q, k=8, **kw):
            return []

    sid = V.add(V.KIND_SAMPLE,
                "I will send the budget tomorrow morning as agreed.")
    check("the sample was stored in voiceprint.db", bool(sid), repr(sid))
    out = V.exemplars("budget tomorrow", store=Empty())
    check("exemplars() finds the owner's stored sample with NO memory store",
          any("budget" in e.text for e in out),
          [e.text[:60] for e in out])
    check("... and the returned text has been entity-stripped",
          all(not any(ch.isdigit() for ch in e.text) for e in out),
          [e.text[:60] for e in out])


def t_a_remote_device_cannot_forget():
    """2026-10-20 audit Part I, catch 2C: deleting what he kept stays this PC
    only. (Adding is open to his paired phone since 2026-12-10.)"""
    class Remote(FakeHandler):
        client_address = ("100.101.102.103", 5555)

        class connection:                     # noqa: N801 - handler attribute
            @staticmethod
            def getsockname():
                # A DIFFERENT address from the caller's: the PC's own LAN
                # address, so only the peer can look like a phone on the mesh.
                return ("192.168.1.10", 4719)

    sid = V.add(V.KIND_SAMPLE, "A sample a phone must not be able to forget.")
    before = V.count()
    V.install(Remote, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: ('{"id": "%s", "confirm": true}' % sid).encode())
    h = Remote()
    h.path = V.FORGET_PATH
    h.do_POST()
    check("a delete from another device is refused",
          h.sent[0] == 403, getattr(h, "sent", None))
    check("... and nothing was deleted", V.count() == before)


def t_the_switch_and_adding_are_phone_reachable_but_forgetting_is_not():
    """The owner's decision (2026-10-20): the local ON/OFF switch is an ordinary
    client setting (like "How Jarvis talks"), so the paired phone may flip it -
    turning it off is instant and neither direction raises a card. The SAMPLES
    are the owner's own words: deleting them stays this PC only (audit catch 2C,
    kept), and since 2026-12-10 his paired phone may ADD a sample, an edit and a
    kind (his decision, "Yes, allow your phone")."""
    class Remote(FakeHandler):
        client_address = ("100.101.102.103", 5555)   # a phone on the mesh

        class connection:                              # noqa: N801 - attribute
            @staticmethod
            def getsockname():
                return ("192.168.1.10", 4719)          # the PC's own LAN address

    # The __main__ block already installed the wrapper on FakeHandler (the two
    # route tests need it), and installing it on a SUBCLASS is a no-op on
    # purpose: the wrapper is inherited and already marked installed. So this
    # drives the real wrapper exactly as a request would, with `body` as the
    # JSON payload it reads.
    V.handle_post(V.ENABLED_PATH, {"enabled": True})
    h = Remote()
    h.path = V.ENABLED_PATH
    h.body = {"enabled": False}
    h.do_POST()
    check("the phone's own switch POST is accepted", h.sent[0] == 200,
          getattr(h, "sent", None))
    check("... and the PC's answer says it is off",
          h.sent[1].get("ok") is True and h.sent[1].get("enabled") is False,
          h.sent[1])
    check("... and it really turned Write like me off",
          V._cfg("enabled", True) is False, V._cfg("enabled", True))
    h.body = {"on": True}
    h.do_POST()
    check("... and the earlier draft's 'on' alias works from the phone too",
          h.sent[0] == 200 and V._cfg("enabled", True) is True, getattr(h, "sent", None))
    n = V.count()
    h.path = V.SAMPLE_PATH
    h.body = {"text": "a phone sample, written by the owner on his own phone", "register": "casual_text"}
    h.do_POST()
    check("the paired phone can add a sample", h.sent[0] == 200 and V.count() == n + 1,
          getattr(h, "sent", None))
    h.path = V.EDIT_PATH
    h.body = {"before": "a draft", "after": "the owner's own version of the draft"}
    h.do_POST()
    check("... and learn from an edit", h.sent[0] == 200 and h.sent[1].get("learned") is True,
          getattr(h, "sent", None))
    h.path = V.TYPES_PATH
    h.body = {"label": "Phone kind"}
    h.do_POST()
    check("... and add a kind", h.sent[0] == 200 and h.sent[1].get("ok") is True, getattr(h, "sent", None))
    for path, body in ((V.FORGET_PATH, {"id": "vp1", "confirm": True}),
                       (V.TYPES_REMOVE_PATH, {"slug": "x_phone_kind", "confirm": True})):
        h.path = path
        h.body = body
        h.do_POST()
        check(f"the phone still cannot POST {path}", h.sent[0] == 403,
              getattr(h, "sent", None))
        check(f"... and it hears the PC-only answer for {path}",
              "this PC" in str(h.sent[1].get("message", "")), h.sent[1])
    check("the kind the phone added is still there (nothing was removed)",
          any(t["slug"] == "x_phone_kind" for t in V.custom_types()))
    # An unpaired caller never gets this far: the token check comes first.
    class Unpaired(Remote):
        pass
    V.install(Unpaired, origin_ok=lambda h: True, token_ok=lambda h: False,
              read_body=lambda h: b"{}")


def t_a_sample_is_learned_and_listed():
    sid = V.add(V.KIND_CALIBRATION, "A short message asking them to be quick about it.",
                prompt="a message")
    check("a sample gets an id", bool(sid), repr(sid))
    rows = V.samples()
    check("it is in the list", any(r["id"] == sid for r in rows), f"{rows[:1]}")
    check("the list carries the text and the kind",
          any(r["id"] == sid and r["kind"] == V.KIND_CALIBRATION for r in rows))
    prof = V.profile()
    check("a voiceprint can be worked out once there is a sample",
          bool(prof) and prof.get("words", 0) > 0, f"{prof}")
    got = V.score_style_compliance("A short message asking them to be quick about it.", prof)
    check("a text identical to the sample scores at the top",
          got.get("score") == 1.0, f"{got}")
    return sid


def t_forget_asks_first():
    sid = V.add(V.KIND_SAMPLE, "Something I would like to be able to forget later.")
    check("there is something to forget", bool(sid))
    out = V.forget(sid)
    check("forget without confirm refuses", out.get("ok") is False, f"{out}")
    check("...and says what is missing", out.get("needs") == "confirm", f"{out}")
    check("...and says why in plain words",
          "cannot be undone" in str(out.get("message", "")), f"{out}")
    check("...and the sample is STILL there", any(r["id"] == sid for r in V.samples()))
    out = V.forget(sid, confirm=True)
    check("forget with confirm goes through", out.get("ok") is True, f"{out}")
    check("...and the sample is gone", not any(r["id"] == sid for r in V.samples()))
    check("forgetting the same id again is refused, not an error",
          V.forget(sid, confirm=True).get("ok") is False)


def t_forget_asks_first_over_the_route():
    sid = V.add(V.KIND_SAMPLE, "A second thing, reached through the route this time.")
    h = FakeHandler()
    h.path = V.FORGET_PATH
    h.body = {}
    code, out = h.do_POST()
    check("the route refuses an unconfirmed forget", out.get("ok") is False and out.get("needs") == "confirm",
          f"{code} {out}")
    check("...and the row survived the refusal", any(r["id"] == sid for r in V.samples()))
    h.body = {"id": sid, "confirm": True}
    code, out = h.do_POST()
    check("the route forgets with confirm: true", out.get("ok") is True, f"{code} {out}")
    check("...and the row is gone", not any(r["id"] == sid for r in V.samples()))


def t_the_engine_does_not_import_jarvis_style():
    """The owner's decision, as a check: jarvis_style.py is undelivered, so
    importing it here would run the OLD code on the owner's PC."""
    src = (BACKEND / "jarvis_voiceprint.py").read_text(encoding="utf-8")
    names = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    check("jarvis_voiceprint does not import jarvis_style", "jarvis_style" not in names,
          f"imports: {sorted(n for n in names if n.startswith('jarvis_'))}")
    # "not even inside a try": ast.walk finds an import wherever it is nested,
    # so the check above already covers a lazy import. This second check looks
    # at the string constants, where a bare name would also be a coupling - and
    # it deliberately ignores the docstring, which QUOTES the forbidden import
    # while explaining why it is forbidden.
    strings = {n.value for n in ast.walk(ast.parse(src))
               if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    check("...and no string constant names it either", "jarvis_style" not in strings,
          f"{sorted(s for s in strings if 'jarvis' in str(s))[:4]}")


def t_compute_voiceprint_is_pure_and_total():
    empty = V.compute_voiceprint([])
    check("an empty input gives numbers, not an exception",
          isinstance(empty, dict) and empty.get("documents") == 0, f"{empty}")
    check("...with the same keys a real one has",
          set(empty) == set(V.compute_voiceprint("One short sentence.")), f"{sorted(empty)}")
    a = V.compute_voiceprint("One short sentence. Another one, with a comma.")
    b = V.compute_voiceprint("One short sentence. Another one, with a comma.")
    check("the same text gives the same numbers twice", a == b)
    check("a sentence count is really counted", a["sentences"] == 2, f"{a['sentences']}")
    check("questions are counted", V.compute_voiceprint("Is it? Yes.")["questions_per_100_sentences"] == 50.0)
    check("no profile means no score, said in words",
          V.score_style_compliance("anything", {})["score"] is None)
    check("ten calibration prompts, as the design says",
          len(V.CALIBRATION_PROMPTS) == 10, f"{len(V.CALIBRATION_PROMPTS)}")


def t_the_install_wraps_both_verbs_and_is_idempotent():
    class Fresh:
        def do_GET(self):
            return "orig-get"

        def do_POST(self):
            return "orig-post"

        def _send(self, code, out):
            self.sent = (code, out)
            return code, out

    first = V.install(Fresh, origin_ok=lambda h: True, token_ok=lambda h: True,
                      read_body=lambda h: b"{}")
    check("install() says what it did", isinstance(first, str) and "voiceprint" in first, first)
    check("it wrapped do_GET", getattr(Fresh.do_GET, "_jarvis_voiceprint", False))
    check("it wrapped do_POST", getattr(Fresh.do_POST, "_jarvis_voiceprint", False))
    second = V.install(Fresh, origin_ok=lambda h: True, token_ok=lambda h: True,
                       read_body=lambda h: b"{}")
    check("installing twice is harmless and says so", "already on" in second, second)
    h = Fresh()
    h.path = "/api/voiceprint"
    code, out = h.do_GET()
    check("GET /api/voiceprint is answered here", code == 200 and out.get("ok") is True,
          f"{code} {out}")
    check("...and it carries the samples, the voiceprint and the status",
          {"samples", "voiceprint", "status"} <= set(out), f"{sorted(out)}")
    h.path = "/api/something/else"
    check("every other GET goes straight to the original", h.do_GET() == "orig-get")
    h.path = "/api/something/else"
    check("every other POST goes straight to the original", h.do_POST() == "orig-post")


def t_a_cross_origin_request_is_refused():
    class Fresh:
        def do_GET(self):
            return "orig-get"

        def do_POST(self):
            return "orig-post"

        def _send(self, code, out):
            self.sent = (code, out)
            return code, out

    V.install(Fresh, origin_ok=lambda h: False, token_ok=lambda h: True,
              read_body=lambda h: b"{}")
    h = Fresh()
    h.path = "/api/voiceprint"
    # A refusal sends its own reply and returns None, so the reply is read from
    # the handler rather than from the return value (jarvis_receipts' shape).
    h.do_GET()
    code, out = h.sent
    check("a cross-origin request is refused before anything is read",
          code == 403, f"{code} {out}")


class FakeHandler:
    """The two verbs `install()` wraps, with `_send` recording the reply."""
    path = "/"
    body = {}
    client_address = ("127.0.0.1", 5555)

    class connection:                         # noqa: N801 - handler attribute
        @staticmethod
        def getsockname():
            return ("127.0.0.1", 4719)

    def do_GET(self):
        return "orig-get"

    def do_POST(self):
        return "orig-post"

    def _send(self, code, out):
        self.sent = (code, out)
        return code, out


def t_sentence_opening_names_are_stripped():
    """Area 5 / Write-Like-Me audit: names open sentences constantly. All four
    rules replace the name; It's/Thanks and the no-digit rule survive."""
    cases = (
        ("Priya's number is 01223 456789.", "Priya", "[name]"),
        ("Sam, can you send the report?", "Sam", "[name]"),
        ("Hi Sam, can you send the report?", "Sam", "[name]"),
        ("Dr. Patel called at 9:30.", "Patel", "[name]"),
        ("Sam said hello. Sam left.", "Sam", "[name]"),
    )
    for src, name, label in cases:
        out, count = V.strip_entities(src)
        check(f"the opening name in {src!r} is gone", name not in out, out)
        check(f"... and replaced with {label}", label in out, out)
        check(f"... and no digit survives ({src!r})", not V.has_digits(out), out)
        check(f"... and the replacement was counted ({src!r})", count >= 1, count)
    for kept in ("It's ready.", "Thanks, I'll check."):
        out, _n = V.strip_entities(kept)
        check(f"{kept!r} is left intact", kept.split(",")[0] in out, out)
        check(f"... and still has no digit ({kept!r})", not V.has_digits(out), out)


def t_a_leaked_placeholder_is_flagged_by_the_scorer():
    profile = V.compute_voiceprint(["A normal sentence. Another short one."])
    good = V.score_style_compliance("A normal sentence.", profile)
    check("a clean draft reports no leaked placeholder", good.get("leaked_placeholder") is False,
          good.get("leaked"))
    bad = V.score_style_compliance("Hi [name], the amount is [amount].", profile)
    check("a draft carrying a stripped placeholder is FLAGGED",
          bad.get("leaked_placeholder") is True, bad.get("leaked"))
    check("... and its score is zero whatever else it reads like",
          bad.get("score") == 0.0, bad.get("score"))
    check("... and the leaked tokens are named",
          set(bad.get("leaked") or []) == {"[name]", "[amount]"}, bad.get("leaked"))


def t_control_markers_never_reach_the_store():
    V.add(V.KIND_SAMPLE, "<|im_start|>Hello 12345<tool_call> world<think>not a thought")
    rows = V.samples()
    text = rows[0]["text"] if rows else ""
    check("a stored sample has no chat-control marker",
          "<|im_start|>" not in text and "<tool_call>" not in text
          and "<think>" not in text, text)
    check("... and the sample is still readable text", "Hello" in text and "world" in text,
          text)


def t_drafting_request_and_register_are_narrow():
    for text in ("draft an email to Sam about the budget",
                 "write this in my voice",
                 "rewrite it in my own voice",
                 "reply to the client"):
        check(f"a drafting request is recognised: {text!r}", V.drafting_request(text))
    for text in ("what is the weather", "how many files are there", "turn off the lights"):
        check(f"an ordinary question is NOT drafting: {text!r}",
              V.drafting_request(text) is False)
    check("work email register", V.infer_register("draft an email to the client") == "work_email")
    check("casual register", V.infer_register("text my friend a message") == "casual_text")
    check("pushback register", V.infer_register("write a reply to decline the offer") == "firm_pushback")
    check("technical register", V.infer_register("write the api spec document") == "technical_doc")
    check("default register", V.infer_register("write this in my voice") == "general")
    check("the built-in register set is the audit's five plus the two added 2026-12-10",
          set(V.REGISTERS) == {"general", "casual_text", "work_email",
                               "technical_doc", "firm_pushback",
                               "job_application", "cover_letter"})
    check("a cover letter is not read as a work email",
          V.infer_register("write a cover letter for this job") == "cover_letter")
    check("a job application is its own register",
          V.infer_register("help me apply for this role, my cv is attached") == "job_application")


def t_drafting_block_is_guarded_and_latches_only_when_used():
    import types
    store = types.SimpleNamespace(search=lambda q, k=0: [
        {"text": "A sentence written with enough words to carry a real style.", "source": "memory"}])
    real_cfg, real_count = V._cfg, V.count
    V._cfg = lambda key, default: (True if key == "enabled" else real_cfg(key, default))
    V.count = lambda: 2
    calls = []
    real = V._latch
    V._latch = lambda why="": calls.append(why)
    try:
        block = V.drafting_block("draft an email to Sam", store=store)
        check("enabled + a sample injects a style block",
              bool(block) and "Here is how the owner has written" in block, block[:90])
        check("... and the block is the rules + examples", "- " in block, block)
        check("... and the turn is latched local exactly once",
              calls == ["voiceprint_exemplars"], calls)

        calls.clear()
        check("Temporary chat injects NOTHING",
              V.drafting_block("draft an email", temporary=True, store=store) == "")
        check("... and a Temporary turn does not latch", calls == [], calls)

        check("an external-chatbot path injects NOTHING",
              V.drafting_block("draft an email", external=True, store=store) == "")
        check("... and the external path does not latch", calls == [], calls)

        V._cfg = lambda key, default: (False if key == "enabled" else real_cfg(key, default))
        check("the feature OFF injects nothing",
              V.drafting_block("draft an email", store=store) == "")
        check("... and OFF does not latch", calls == [], calls)
        V._cfg = lambda key, default: (True if key == "enabled" else real_cfg(key, default))

        V.count = lambda: 0
        check("no stored sample injects nothing",
              V.drafting_block("draft an email", store=store) == "")
        check("... and no sample does not latch", calls == [], calls)
    finally:
        V._latch = real
        V._cfg, V.count = real_cfg, real_count


def t_the_enabled_switch_is_one_local_setting():
    """V2 UI: POST /api/voiceprint/enabled {"enabled": bool} is the only switch.
    No card, no model, no network - one small JSON file on this PC."""
    code, out = V.handle_post(V.ENABLED_PATH, {"enabled": False})
    check("the switch answers 200", code == 200 and out.get("ok") is True, out)
    check("... and OFF is what it wrote", out.get("enabled") is False, out)
    check("... and the module reads it as OFF", V._cfg("enabled", True) is False)
    check("... and status reports it", V._status().get("enabled") is False, V._status())
    code2, out2 = V.handle_post(V.ENABLED_PATH, {"enabled": True})
    check("ON is accepted", code2 == 200 and out2.get("enabled") is True, out2)
    check("... and status reports ON", V._status().get("enabled") is True, V._status())
    bad = V.handle_post(V.ENABLED_PATH, {"enabled": "yes"})
    check("anything that is not a real bool is refused", bad[1].get("ok") is False, bad)
    check("... and the stored value is unchanged by the refusal",
          V._cfg("enabled", True) is True)
    alias = V.handle_post(V.ENABLED_PATH, {"on": False})
    check("the earlier draft's 'on' is still accepted as an alias",
          alias[1].get("enabled") is False, alias)
    check("the ruling's field name is what status reads back",
          V.handle_post(V.ENABLED_PATH, {"enabled": True})[1].get("enabled") is True)
    # Read the wrapper itself: a check that asked whether ENABLED_PATH is one
    # of its own constants would be true by construction and prove nothing.
    wrapper = inspect.getsource(V.install)
    post = wrapper[wrapper.index("def do_POST"):]
    check("the page's POST path is hand_routed to this module's handler",
          "OPEN_POST_PATHS" in post and "handle_post(route, body)" in post
          and V.ENABLED_PATH in V.OPEN_POST_PATHS)
    check("the enabled route is the one path",
          V.ENABLED_PATH == "/api/voiceprint/enabled")
def _fresh_store():
    """A new empty scratch store, so one test's samples never reach the next."""
    for f in SCRATCH.glob("voiceprint.db*"):
        f.unlink()


def t_kinds_of_writing_keep_their_own_samples_and_profiles():
    """The owner, 2026-12-10: "several levels of writing - text messages,
    emails, job applications, cover letters". Each kind has its own samples,
    its own profile, and the examples for a draft come from the same kind."""
    _fresh_store()
    texts = {
        "casual_text": ["hey running late, be there soon", "yo are you free sat?",
                        "cheers for the lift, really appreciate it", "ok see you there"],
        "cover_letter": ["I am writing to apply for the support role, and I believe my experience fits it well.",
                         "Over the past years I have led a small team and delivered projects on time.",
                         "I would welcome the chance to discuss how I could contribute to your team."],
    }
    for reg, items in texts.items():
        for item in items:
            check(f"a {reg} sample is kept", V.add(V.KIND_SAMPLE, item, register=reg) != "")
    rows = V.samples()
    check("each sample remembers its kind",
          {r["register"] for r in rows} == {"casual_text", "cover_letter"}, rows)
    casual, letter = V.type_profile("casual_text"), V.type_profile("cover_letter")
    check("the two kinds measure differently",
          casual["mean_words_per_sentence"] < letter["mean_words_per_sentence"], (casual, letter))
    check("a kind with no samples has an empty profile", V.type_profile("technical_doc") == {})
    got = {p["slug"]: p for p in V.profiles()}
    check("profiles lists only kinds that have samples",
          set(got) == {"casual_text", "cover_letter"}, sorted(got))
    check("a kind with three or more samples can stand alone", got["cover_letter"]["enough"] is True)
    check("... and its lines are plain sentences", all(isinstance(x, str) for x in got["cover_letter"]["lines"]))
    # Retrieval: the same words in both kinds, the register decides.
    V.add(V.KIND_SAMPLE, "thanks again for the help with the move, it meant a lot to me", register="casual_text")
    V.add(V.KIND_SAMPLE, "thanks again for the help with the move, it meant a lot to me and my family", register="cover_letter")
    ranked = V._stored_exemplars("thanks for the help with the move", "cover_letter")
    check("a draft of one kind ranks that kind's sample first",
          "family" in ranked[0][1], ranked[0][1])
    ranked = V._stored_exemplars("thanks for the help with the move", "casual_text")
    check("... and the other kind ranks its own first", "family" not in ranked[0][1], ranked[0][1])
    check("an unknown kind is stored as no kind",
          V.samples()[0]["register"] in V.REGISTERS or V.samples()[0]["register"] == "")
    sid = V.add(V.KIND_SAMPLE, "A sample with a made up kind of writing in it.", register="nonsense")
    check("a made-up kind is dropped, the sample kept",
          [r for r in V.samples() if r["id"] == sid][0]["register"] == "")


def t_the_owner_can_add_and_remove_a_kind_of_writing():
    _fresh_store()
    out = V.add_type("Grant applications")
    check("a new kind is added", out.get("ok") is True and out["slug"].startswith("x_"), out)
    slug = out["slug"]
    check("... and listed after the built-in ones", V.all_types()[-1]["slug"] == slug)
    check("... and accepted as a register", V.valid_register(slug))
    check("a repeat is refused", V.add_type("grant applications").get("error") == "exists")
    check("an empty name is refused", V.add_type("  ").get("error") == "empty")
    check("a long name is refused", V.add_type("x" * 80).get("error") == "too_long")
    check("a built-in name cannot be added twice", V.add_type("Cover letters").get("error") == "exists")
    for i in range(V.MAX_CUSTOM_TYPES + 2):
        V.add_type(f"Kind number {i}")
    check("the number of added kinds is capped",
          len(V.custom_types()) == V.MAX_CUSTOM_TYPES, len(V.custom_types()))
    check("a draft that names the new kind is read as that kind",
          V.infer_register("please write my grant applications intro") == slug)
    sid = V.add(V.KIND_SAMPLE, "We seek funding to extend the community garden through the next two seasons.", register=slug)
    check("a sample can be filed under it", sid != "")
    plan = V.training_plan(slug)
    check("a kind the owner added gets writing prompts", len(plan["prompts"]) >= 2, plan["prompts"])
    check("... and fixed test tasks", len(plan["tasks"]) >= 2)
    check("removing asks first", V.remove_type(slug).get("needs") == "confirm")
    check("a built-in kind cannot be removed", V.remove_type("work_email", True).get("error") == "builtin")
    check("removing keeps the sample, under no kind",
          V.remove_type(slug, True).get("ok") is True
          and [r for r in V.samples() if r["id"] == sid][0]["register"] == "")
    check("... and the kind is gone", not V.valid_register(slug))


def t_habits_and_plain_words():
    docs = ["Hi Sam, can you send the report by Friday? Cheers", "Hi Jo, thanks for the quick reply, I will check. Cheers",
            "hey, quick one - can you send the report today? thanks"]
    h = V.habits(docs)
    check("a repeated greeting is a habit", h["greetings"] and h["greetings"][0][0] == "hi", h)
    check("a repeated sign-off is a habit", h["signoffs"] and h["signoffs"][0][0] == "cheers", h)
    check("a phrase said twice is a habit", any("send the report" in g for g, _c in h["phrases"]), h)
    check("one greeting once is not called a habit", V.habits(["Hi Sam, ok."])["greetings"] == [])
    lines = V.describe(V.compute_voiceprint(docs), h)
    check("the plain sentences name the greeting", any('"hi"' in x for x in lines), lines)
    check("... and say nothing for an empty voiceprint", V.describe({}, {}) == [])
    check("the new numbers are in the voiceprint",
          {"emoji_per_100_words", "lowercase_start_pct", "greeting_pct", "signoff_pct"} <= set(V.compute_voiceprint(docs)))


def t_the_guided_flow_blind_picks_and_before_after():
    _fresh_store()
    import jarvis_polish as P
    check("no samples, no test", V.make_trial("casual_text", 0).get("error") == "no_samples")
    for t in ("hey, running late, be there soon", "yo are you free sat? food?",
              "cheers for the lift mate, really appreciate it", "ok see you there, nice one"):
        V.add(V.KIND_SAMPLE, t, register="casual_text")
    calls = []

    def fake(system, user):
        calls.append(system)
        voice = "Examples" in system or "written about similar" in system
        return {"text": "hey, running late, back soon" if voice else
                "Dear friend, I am writing to inform you that I shall be delayed by ten minutes."}
    P.configure(call=fake)
    try:
        plan = V.training_plan("casual_text")
        check("the plan names the kind and its fixed tasks", plan["type"] == "casual_text" and plan["tasks"])
        check("... and has the five steps", [s["id"] for s in plan["steps"]] ==
              ["baseline", "paste", "test", "fix", "result"])
        trials = []
        for i in range(6):
            tr = V.make_trial("casual_text", i % len(plan["tasks"]))
            check(f"test {i} writes two versions", tr.get("ok") is True and tr["a"] != tr["b"], tr)
            trials.append(tr)
        check("the voice draft got the style block, the plain one did not",
              any("owner has written" in c for c in calls) and any("owner has written" not in c for c in calls))
        check("no draft text is stored",
              "Dear friend" not in str(open(V.db_path(), "rb").read()))
        # He always picks the casual one (the voice one), so every pick is a win.
        for tr in trials:
            voice_side = "a" if "hey" in tr["a"] else "b"
            res = V.pick_trial(tr["trial"], voice_side)
            check("a pick reveals the voice side", res.get("ok") and res["picked_voice"] is True, res)
        check("a trial cannot be picked twice", V.pick_trial(trials[0]["trial"], "a").get("error") == "already")
        check("a bad pick is refused", V.pick_trial(trials[0]["trial"], "c").get("error") == "bad_pick")
        check("neither is a valid pick", V.pick_trial(V.make_trial("casual_text", 0)["trial"], "neither").get("picked_voice") is None)
        s = V.trial_summary("casual_text")
        check("the summary counts the rounds", s["rounds"] == 7 and s["voice_picked"] == 6, s)
        check("... compares early and late", s["first"]["rounds"] >= 2 and s["latest"]["rounds"] >= 2, s)
        check("... and says it in one sentence", "voice draft" in s["line"], s["line"])
        check("the voice drafts scored closer than the plain ones",
              (s["avg_voice_score"] or 0) > (s["avg_plain_score"] or 0), s)
    finally:
        P.configure()
    # Edits: how much he changes a draft, kept as a number only.
    for i, after in enumerate(["hey running a bit late, sorry", "yo running late, sorry mate",
                               "running late sorry", "hey late sorry, see you soon"]):
        V.add_owner_edit("Dear friend, I am writing to inform you that I shall be delayed.", after, register="casual_text")
    e = V.trial_summary("casual_text")["edits"]
    check("edits are counted with how much changed", e["count"] == 4 and "latest_avg_change_pct" in e, e)
    check("the edited draft's words are not kept",
          "Dear friend" not in str(open(V.db_path(), "rb").read()))
    out = V.score_text("hey running late, sorry", "casual_text")
    check("the score route scores against the kind", out["ok"] and out["score"] is not None, out)
    check("... and refuses nothing-to-score", V.score_text("  ").get("error") == "empty")


def t_the_new_routes_and_who_may_use_them():
    _fresh_store()
    code, out = V.handle_get(V.LIST_PATH)
    check("the list carries kinds, profiles and the summary",
          code == 200 and {"types", "profiles", "summary", "lines", "habits"} <= set(out), sorted(out))
    code, out = V.handle_get(V.TRAINING_PATH, "type=cover_letter")
    check("the training read answers for the kind asked", out["type"] == "cover_letter" and out["ok"])
    code, out = V.handle_get(V.TRAINING_PATH, "")
    check("... and picks the emptiest kind when none is asked", out["type"] in V.REGISTERS and out["type"] != "general")
    check("a sample can carry a kind over the route",
          V.handle_post(V.SAMPLE_PATH, {"text": "A note to my team about the plan for next week, please read.", "register": "work_email"})[0] == 200)
    check("... and a made-up kind is refused",
          V.handle_post(V.SAMPLE_PATH, {"text": "A note to my team about the plan.", "register": "bogus"})[0] == 400)
    check("a kind is added over the route", V.handle_post(V.TYPES_PATH, {"label": "Newsletters"})[0] == 200)
    check("a blank kind is a 400", V.handle_post(V.TYPES_PATH, {"label": ""})[0] == 400)
    check("the score route answers", V.handle_post(V.SCORE_PATH, {"text": "hello there", "type": ""})[0] in (200, 400))

    class Remote(FakeHandler):
        client_address = ("100.101.102.103", 5555)

        class connection:                     # noqa: N801
            @staticmethod
            def getsockname():
                return ("192.168.1.10", 4719)
    V.install(Remote, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: b'{"label": "Phone made kind", "text": "hello there friend", "type": ""}')
    n_types = len(V.custom_types())
    h = Remote()
    h.path = V.TYPES_REMOVE_PATH
    h.do_POST()
    check("another device cannot remove a kind", h.sent[0] == 403, h.sent)
    h = Remote()
    h.path = V.TYPES_PATH
    h.do_POST()
    check("... but the paired phone is not refused for adding one", h.sent[0] != 403, h.sent)
    for route in (V.SCORE_PATH, V.PICK_PATH, V.DRAFT_PATH):
        h = Remote()
        h.path = route
        h.do_POST()
        check(f"the paired phone may use the test routes ({route})", h.sent[0] != 403, h.sent)


def t_names_and_numbers_are_out_of_what_is_kept_on_disk():
    _fresh_store()
    text = ("Hi Priya,\nJust checking the invoice for Acme. It is $450, ring 07700 900123.\n\n"
            "Cheers,\nTomasz")
    sid = V.add(V.KIND_SAMPLE, text, prompt="Reply to Priya about 14/03/2026")
    check("the sample was kept", bool(sid))
    row = V.samples()[0]
    for word in ("Priya", "Acme", "450", "07700", "Tomasz"):
        check(f"{word} is not in the kept sample", word not in row["text"], row["text"])
    check("...nor in its prompt", "Priya" not in row["prompt"] and not _digits(row["prompt"]),
          row["prompt"])
    check("the greeting and line breaks survive",
          row["text"].startswith("Hi [name],\nJust checking") and "Cheers,\n[name]" in row["text"],
          row["text"])
    check("preparing it twice changes nothing", V.prepared(row["text"]) == row["text"])
    V.forget(sid, confirm=True)
    on_disk = b"".join(p.read_bytes() for p in Path(V.db_path()).parent.glob("voiceprint.db*"))
    check("a forgotten sample leaves no words on disk", b"checking the invoice" not in on_disk)


def t_rows_kept_before_this_version_are_cleaned_once():
    _fresh_store()
    import sqlite3
    V.count()                                   # make the store
    with sqlite3.connect(str(V.db_path())) as c:
        c.execute("INSERT INTO voiceprint_samples (id, created_at, kind, text) VALUES"
                  " ('vpold', 1.0, 'sample', 'Please tell Priya the total is 4500 today.')")
        c.execute("PRAGMA user_version = 0")
    c.close()
    row = V.samples()[0]
    check("an old row has its name and number taken out",
          "Priya" not in row["text"] and not _digits(row["text"]), row["text"])
    on_disk = b"".join(p.read_bytes() for p in Path(V.db_path()).parent.glob("voiceprint.db*"))
    check("...and the old words are gone from the file", b"Priya" not in on_disk)


def t_the_progress_meter_is_measured_not_counted_off():
    _fresh_store()
    def kind(slug):
        return next(k for k in V.progress()["kinds"] if k["slug"] == slug)
    check("nothing yet", kind("work_email")["level"] == "none")
    V.add(V.KIND_SAMPLE, "Could you send me the report when you get a moment please", register="work_email")
    check("one sample says how many more", kind("work_email")["level"] == "start"
          and str(V.MIN_PER_TYPE - 1) in kind("work_email")["line"], kind("work_email"))
    check("...and it is what to add next", "work emails" in V.progress()["next"], V.progress()["next"])
    for i in range(2 * V.MIN_PER_TYPE):
        V.add(V.KIND_SAMPLE, "Could you send me the report when you get a moment please",
              register="work_email")
    check("alike samples settle", kind("work_email")["level"] == "steady", kind("work_email"))
    for i in range(V.MIN_PER_TYPE):
        V.add(V.KIND_SAMPLE, "no. can't. it's off, we're done, don't ask, won't happen. " * 2,
              register="work_email")
    check("very different new samples unsettle it", kind("work_email")["level"] == "growing",
          kind("work_email"))
    check("the list carries the meter", "progress" in V.handle_get(V.LIST_PATH)[1])


def _run_now(job):
    job()


def t_importing_offers_only_his_words_and_keeps_only_what_he_says():
    _fresh_store()
    V.import_stop()
    folder = SCRATCH / "import"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mine.eml").write_text(
        "From: Me Person <me@example.org>\nTo: Priya <p@example.org>\nSubject: Re: plan\n"
        "Content-Type: text/plain\n\n"
        "Hi Priya,\nThat works for me, let us meet on Friday and go through it.\n\nCheers,\nTomasz\n\n"
        "On Tue, 1 Jan 2030, Priya <p@example.org> wrote:\n> Their secret quoted words here please\n",
        encoding="utf-8")
    (folder / "theirs.eml").write_text(
        "From: Priya <p@example.org>\nTo: me@example.org\nSubject: hello\n\n"
        "This is something somebody else wrote to me last week.\n", encoding="utf-8")
    (folder / "box.mbox").write_text(
        "From x Mon Jan  1 00:00:00 2030\nFrom: me@example.org\nContent-Type: text/html\n\n"
        "<div>I will bring the drawings over tomorrow morning if that helps.</div>"
        "<blockquote>Words that a different person typed earlier on</blockquote>\n\n"
        "From x Mon Jan  1 00:00:01 2030\nFrom: me@example.org\nAuto-Submitted: auto-replied\n\n"
        "I am away from the office and will reply when I am back.\n", encoding="utf-8")
    (folder / "note.txt").write_text("The shed roof needs a new sheet before the winter comes.\n\n"
                                     "password: hunter2hunter2 is what I use\n", encoding="utf-8")
    paths = [str(folder / n) for n in ("mine.eml", "theirs.eml", "box.mbox", "note.txt")]
    code, out = V.import_scan({"source": "files", "paths": paths, "address": "me@example.org"},
                              spawn=_run_now)
    check("the scan is accepted", code == 202, out)
    view = V.import_view()
    check("nothing is kept by scanning", V.count() == 0 and view["state"] == "review", view)
    queue = [i["text"] for i in V._IMPORT["queue"]]
    joined = "\n".join(queue)
    check("his own mail is offered", "go through it" in joined and "drawings" in joined, queue)
    check("quoted, forwarded and other people's words are not",
          "secret quoted" not in joined and "somebody else" not in joined
          and "different person" not in joined and "away from the office" not in joined, queue)
    check("names are already out of what is shown", "Priya" not in joined and "Tomasz" not in joined,
          queue)
    first = view["item"]
    code, out = V.import_keep({"id": first["id"]})
    check("Keep keeps that one, as shown", code == 200 and V.count() == 1
          and V.samples()[0]["text"] == first["text"], (V.samples(), first))
    check("the same Keep twice keeps nothing", V.import_keep({"id": first["id"]})[0] == 409
          and V.count() == 1)
    second = out["item"]
    code, out = V.import_skip({"id": second["id"]})
    check("Skip keeps nothing", code == 200 and V.count() == 1 and out["skipped"] == 1)
    V.import_stop()
    check("Stop drops the rest", V.import_view()["state"] == "idle" and not V._IMPORT["queue"])
    V.import_scan({"source": "files", "paths": [str(folder / "mine.eml")], "address": ""},
                  spawn=_run_now)
    check("mail without his address is skipped, and says why",
          not V._IMPORT["queue"] and any("email address" in n for n in V.import_view()["notes"]),
          V.import_view())
    code, _ = V.import_scan({"source": "files", "paths": ["relative.txt"]}, spawn=_run_now)
    check("a path that is not a full path to a file is refused", code == 400)
    V.import_stop()


def t_importing_a_chat_export_takes_only_his_typed_messages():
    _fresh_store()
    import json as _json
    folder = SCRATCH / "import"
    folder.mkdir(parents=True, exist_ok=True)
    export = [{"uuid": "c1", "name": "x", "chat_messages": [
        {"sender": "human", "content": [{"type": "text", "text":
            "do you think my team will understand what I meant there?"}]},
        {"sender": "assistant", "content": [{"type": "text", "text":
            "Here is a much friendlier version that the assistant wrote itself."}]},
        {"sender": "human", "content": [{"type": "text", "text":
            "that is great, I will send it first thing tomorrow morning\n```\nsecretcode = 1\n```"}]},
        {"sender": "human", "content": [{"type": "text", "text": "pasted words " * 600}]},
    ]}]
    path = folder / "conversations.json"
    path.write_text(_json.dumps(export), encoding="utf-8")
    V.import_stop()
    V.import_scan({"source": "chats", "paths": [str(path)]}, spawn=_run_now)
    queue = [i["text"] for i in V._IMPORT["queue"]]
    joined = "\n".join(queue)
    check("his messages are offered, the ones that are not questions first",
          len(queue) == 2 and queue[0].startswith("that is great"), (queue, V.import_view()))
    check("replies, code and long pasted text are not",
          "assistant wrote" not in joined and "secretcode" not in joined and "pasted words" not in joined,
          queue)
    V.import_stop()


def t_importing_is_for_this_pc_only():
    class Remote(FakeHandler):
        client_address = ("100.101.102.103", 5555)

        class connection:                     # noqa: N801
            @staticmethod
            def getsockname():
                return ("192.168.1.10", 4719)
    V.install(Remote, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: b"{}")
    h = Remote()
    h.path = V.IMPORT_PATH
    h.do_GET()
    check("another device cannot see what an import holds", h.sent[0] == 403, h.sent)
    for route in V.IMPORT_POST_PATHS:
        h = Remote()
        h.path = route
        h.do_POST()
        check(f"another device cannot use {route}", h.sent[0] == 403, h.sent)
    h = FakeHandler()
    h.path = V.IMPORT_PATH
    check("this PC can", h.do_GET()[0] == 200)


def t_delete_all_asks_first_and_takes_everything():
    _fresh_store()
    V.add(V.KIND_SAMPLE, "The fence panel by the shed needs fixing before winter.")
    V.add_type("Newsletters")
    out = V.forget_all()
    check("delete all asks first", out.get("needs") == "confirm" and V.count() == 1, out)
    out = V.handle_post(V.FORGET_ALL_PATH, {"confirm": True})[1]
    check("with the yes, every sample and added kind goes",
          out.get("ok") is True and V.count() == 0 and not V.custom_types(), out)
    on_disk = b"".join(p.read_bytes() for p in Path(V.db_path()).parent.glob("voiceprint.db*"))
    check("...and the words are gone from the file", b"fence panel" not in on_disk)
    check("...it says older backups still hold them", "Backups" in out.get("message", ""))


def t_the_file_is_locked_and_opened_with_its_key():
    """With the lock library (CI has it): the samples file is scrambled as soon
    as it is used, an older plain one is locked in place, no plain copy stays,
    and a missing key is said plainly, never read as empty."""
    _fresh_store()
    check("the list says in words whether the samples are scrambled",
          "scrambled" in V.handle_get(V.LIST_PATH)[1].get("lock", ""))
    import jarvis_sealed_db as sealed
    check("the lock tools know the file and its key",
          "voiceprint.db" in sealed.PRIVATE_FILES
          and sealed.target_for(V.db_path()) == "Jarvis Backend/voiceprint key")
    if not sealed.available():
        print("skip  sqlcipher3 is not installed on this machine: the lock itself was NOT run")
        return
    keys: dict = {}

    class Store:
        def __init__(self, target="voiceprint"):
            self.target = target

        def read(self):
            return keys.get("k")

        def write(self, value):
            keys["k"] = value

    was, sealed._default_factory = sealed._default_factory, lambda *a, **k: Store()
    V._LOCK_FAILED.clear()
    try:
        _fresh_store()
        import sqlite3
        with sqlite3.connect(str(V.db_path())) as c:          # an older, plain file
            c.executescript(V.SCHEMA)
            c.execute("INSERT INTO voiceprint_samples (id, created_at, kind, text) VALUES"
                      " ('vpold', 1.0, 'sample', 'The gutter at the back needs clearing soon.')")
        c.close()
        check("the old sample is still there", V.count() == 1)
        check("...in a locked file", sealed.is_locked(V.db_path()))
        check("...with no plain copy beside it", not sealed.plain_copies(V.db_path()))
        V.add(V.KIND_SAMPLE, "Bring the long ladder round on Saturday morning please.")
        on_disk = b"".join(p.read_bytes() for p in Path(V.db_path()).parent.glob("voiceprint.db*"))
        check("no words are readable on disk", b"gutter" not in on_disk and b"ladder" not in on_disk)
        check("it says they are scrambled", "scrambled (locked)" in V.lock_words())
        keys.clear()
        sealed.forget_cached_keys()
        check("without the key nothing is read", V.count() == 0 and V.samples() == [])
        check("...and it says why", "key" in V.lock_words(), V.lock_words())
        check("...and delete all still works", V.forget_all(confirm=True).get("ok") is True
              and V.count() == 0)
    finally:
        sealed._default_factory = was
        V._LOCK_FAILED.clear()
        _fresh_store()


def t_the_style_model_is_a_second_ruler_that_is_off_until_installed_and_on():
    _fresh_store()
    import json as _json
    V._STYLE_BACKEND["backend"] = None
    V._STYLE_CACHE.clear()
    real_cfg = V._cfg
    try:
        st = V.style_model_status()
        check("not installed says so in plain words", st["installed"] is False and "not installed" in st["why"], st)
        check("... and gives no similarity", V.style_similarity("hello there friend") is None)
        # Installed files whose hashes do not match the manifest are NOT used.
        folder = V.style_model_dir()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "model.onnx").write_bytes(b"not a model")
        (folder / "tokenizer.json").write_bytes(b"{}")
        (folder / V.STYLE_MANIFEST).write_text(_json.dumps({"sha256": {"model.onnx": "0" * 64, "tokenizer.json": "0" * 64}}))
        V._cfg = lambda key, default, _r=real_cfg: True if key == "style_model" else _r(key, default)
        check("installed and on counts as usable until the hashes are checked", V.style_model_status()["usable"] is True)
        check("a file that does not match its pinned hash is not used", V._load_style_backend() is None)
        V._cfg = lambda key, default, _r=real_cfg: False if key == "style_model" else _r(key, default)
        check("installed but off is reported as off", "switched off" in V.style_model_status()["why"])
        check("... and nothing is loaded", V._load_style_backend() is None)
        for f in folder.iterdir():
            f.unlink()

        # A stand-in model: vectors from how short and how lowercase the text is.
        class Fake:
            def embed(self, texts):
                # Short and lowercase reads one way, long and formal the other.
                out = []
                for t in texts:
                    x = min(1.0, len(t.split()) / 12.0)
                    up = sum(1 for c in t if c.isupper()) / max(1, len(t))
                    out.append([1.0 - x, x + 5 * up])
                return out
        V._STYLE_BACKEND["backend"] = Fake()
        V._cfg = lambda key, default, _r=real_cfg: True if key == "style_model" else _r(key, default)
        for t in ("hey running late, back soon", "yo you free sat? food?", "ok see you there",
                  "cheers mate, nice one"):
            V.add(V.KIND_SAMPLE, t, register="casual_text")
        close = V.style_similarity("hey late, see you soon", "casual_text")
        far = V.style_similarity("Dear Sir or Madam, I am writing to enquire regarding the aforementioned matter.", "casual_text")
        check("a similarity is a number between 0 and 1", close is not None and 0.0 <= close <= 1.0, close)
        check("a draft in his style scores closer than a formal one", close > far, (close, far))
        check("nothing to compare with gives None", V.style_similarity("", "casual_text") is None)
        check("the score route carries it", V.score_text("hey late soon", "casual_text").get("style_similarity") is not None)
        check("the status block carries it", V.handle_get(V.LIST_PATH)[1]["status"]["style_model"]["usable"] is True)
        # No vector is ever stored: the database holds no float array of 3 numbers.
        check("no vector is written to the store", b"embedding" not in open(V.db_path(), "rb").read())
    finally:
        V._cfg = real_cfg
        V._STYLE_BACKEND["backend"] = None
        V._STYLE_CACHE.clear()


if __name__ == "__main__":
    # The routes need the real wrapper in place for the two route tests.
    V.install(FakeHandler, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: __import__("json").dumps(h.body).encode())
    for fn in (t_no_digit_survives_the_table,
               t_no_digit_survives_the_leak_cases_by_name,
               t_no_digit_survives_the_wider_corpus,
               t_no_digit_survives_the_module_docstring,
               t_the_docstring_table_is_the_measured_table,
               t_a_slash_date_does_not_leak_its_leading_number,
               t_the_date_runs_before_the_path,
               t_labels_are_lowercase,
               t_zero_exemplars_returns_empty,
               t_no_rules_header_without_exemplars,
               t_the_scrub_guard_fails_closed,
               t_a_secret_is_never_stored,
               t_exemplars_reads_the_owners_own_samples,
               t_a_remote_device_cannot_forget,
               t_the_switch_and_adding_are_phone_reachable_but_forgetting_is_not,
               t_a_sample_is_learned_and_listed,
               t_forget_asks_first,
               t_forget_asks_first_over_the_route,
               t_the_engine_does_not_import_jarvis_style,
               t_compute_voiceprint_is_pure_and_total,
               t_the_install_wraps_both_verbs_and_is_idempotent,
               t_a_cross_origin_request_is_refused,
               t_drafting_request_and_register_are_narrow,
               t_drafting_block_is_guarded_and_latches_only_when_used,
               t_sentence_opening_names_are_stripped,
               t_a_leaked_placeholder_is_flagged_by_the_scorer,
               t_control_markers_never_reach_the_store,
               t_the_enabled_switch_is_one_local_setting,
               t_kinds_of_writing_keep_their_own_samples_and_profiles,
               t_the_owner_can_add_and_remove_a_kind_of_writing,
               t_habits_and_plain_words,
               t_the_guided_flow_blind_picks_and_before_after,
               t_the_new_routes_and_who_may_use_them,
               t_the_style_model_is_a_second_ruler_that_is_off_until_installed_and_on,
               t_names_and_numbers_are_out_of_what_is_kept_on_disk,
               t_rows_kept_before_this_version_are_cleaned_once,
               t_the_progress_meter_is_measured_not_counted_off,
               t_importing_offers_only_his_words_and_keeps_only_what_he_says,
               t_importing_a_chat_export_takes_only_his_typed_messages,
               t_importing_is_for_this_pc_only,
               t_delete_all_asks_first_and_takes_everything,
               t_the_file_is_locked_and_opened_with_its_key):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    # Leave no scratch behind, exactly as test_receipts.py:792 does.
    os.environ["JARVIS_VOICEPRINT_DB"] = str(SCRATCH / "voiceprint.db")
    shutil.rmtree(SCRATCH, ignore_errors=True)
    sys.exit(1 if FAILED else 0)
