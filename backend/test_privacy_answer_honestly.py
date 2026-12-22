"""The data removal QUESTION must still answer honestly on a PC without the
module (2026-11-26).

THE MEASURED DEFECT. On the owner's live backend - the deploy of commit
`e719ccbf4`, which is the published base plus the patch stack - the sentence
"what is the data removal tool" reached NO LANE AT ALL: `jarvis_quick.match`
answered `None` (`intent: null`), so the local model was asked instead, and it
invented an answer. The cause was one line: `_privacy_prompt` returned `None`
as soon as `import jarvis_privacy_removal` failed, which is EVERY installed
copy, because that module is repository-only - named in
`test_shipped_modules.REPO_ONLY_IMPORTS`, absent from `_where.SHIPPED`, and
absent from `jarvis-backend/`. So `_run_privacy_explain`'s "not set up on this
PC" sentence was written and UNREACHABLE.

WHAT IS PROVEN HERE:

 1. The published base really does not carry the module, and the two
    `jarvis_quick.py` copies are byte-identical - so the simulated absence
    below is the installed copy's real shape, not a guess about it.
 2. The OLD behaviour is reproduced exactly: with the module blocked and the
    new fallback stubbed out, `Q.match` answers `None` for the measured
    sentence. That is `intent: null`, the state measured on the live PC, so
    the check below would have caught the defect.
 3. With the module blocked, the question reaches `privacy_explain` through the
    REAL `Q.match`, and `Q.run` answers with the pinned honest sentence: the
    tool is not set up on this PC yet, the part of Atlas that answers for it is
    not available here, and no ability and no procedure is claimed.
 4. The neighbours keep their own lanes with the module blocked, so the
    fallback cannot swallow a longer request, another feature's sentence, or a
    sentence that would need the missing engine (a mode change, a send).
 5. The module-PRESENT path is unchanged in the part that matters: every
    sentence the module claims still comes back from `PR.prompt` with the same
    fields, and the overview answer still BEGINS with
    `PR.privacy_explain("overview")` byte for byte. Since 2026-11-28 it then
    carries ONE added sentence from the law lane - the capability line when
    that lane has landed, the pinned not-set-up line when it has not - which is
    the extension the owner asked for, not a replacement of the module's words.
 6. THE LAW LANE (2026-11-28, the chat surface for the owner's questions): how
    many brokers Atlas knows, what law covers his place, what a broker's reply
    means and who to complain to all reach `privacy_law`/`privacy_place_set`
    through the REAL router, never the model. The counts carry the engine's own
    numbers; an unset place is ASKED about, never guessed; a stored place
    yields its own law, quote and regulator; each reply kind produces its own
    promised sentence (and `wants_id` always says no ID, street address or
    birthday is sent); and with the engine's names hidden - or its old
    string-returning `classify_reply` still in place - every route answers the
    one pinned "not set up yet" sentence instead of inventing anything.

WHY `sys.modules[name] = None` IS THE HONEST SIMULATION. It makes
`import jarvis_privacy_removal` raise ImportError from inside `_privacy_prompt`,
which is the same exception an installed copy raises for a module that is not
there (a genuinely absent module raises its subclass ModuleNotFoundError, and
`_privacy_prompt` catches Exception). Nothing else about this PC changes, so
the checks below run the same code path the owner's PC runs.

A SKIP IS NEVER A PASS. This suite has no skips: the absence is simulated and
the presence is the repository's own copy, so every check runs here.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-privacy-honest-"))
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""

import _where  # noqa: E402
import jarvis_privacy_removal as PR  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []

#: The exact sentence the live PC must answer with once the module is missing.
#: Pinned as a string, not read out of the source: it is the ANSWER that was
#: measured as invented, so the answer is what this suite holds still.
HONEST = ("The data removal tool is not set up on this PC yet: the part of "
          "Atlas that answers for it is not available here, so I cannot say "
          "what it does or how to use it. Nothing was guessed, and nothing "
          "was changed.")

#: The measured sentence, verbatim from the defect report.
MEASURED = "what is the data removal tool"

#: Every question that NAMES the tool has to be claimed when the module is
#: missing. These are the owner's own trigger words that do not need the
#: engine - the four explainer topics, said plainly.
QUESTIONS_NAMING_THE_TOOL = (
    "what is the data removal tool",
    "what's the data removal tool",
    "how does your personal info removal work",
    "what does the data removal tool do",
    "what can't the data removal tool do",
    "what cannot the data removal tool do",
    "how private is data removal",
    "what are the limits of the data removal tool",
    "tell me about the data removal tool",
    "explain the personal data removal tool",
    "can you remove my personal info from the internet",
)


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class no_privacy_module:
    """`import jarvis_privacy_removal` fails, exactly as on an installed copy.

    Every attribute is put back as it was, so the module-present checks later in
    this file still see the repository's real module.
    """

    _name = "jarvis_privacy_removal"

    def __enter__(self):
        self._had = sys.modules.get(self._name, _MISSING)
        sys.modules[self._name] = None
        return self

    def __exit__(self, *_exc):
        if self._had is _MISSING:
            sys.modules.pop(self._name, None)
        else:
            sys.modules[self._name] = self._had
        return False


class _Missing:
    pass


_MISSING = _Missing()


#: A fixed modern instant. Deliberately not 1000.0 (1970): a neighbour sentence
#: below reaches the reminder lane, whose date maths overflows on 1970, and a
#: suite that crashes the lane it is checking proves nothing about it.
NOW = 1795651200.0


def match(sentence):
    """The REAL router, the way a request reaches it."""
    return Q.match(sentence, NOW)


def answer(sentence):
    """The reply the owner would read for `sentence`, or None (the model)."""
    got = match(sentence)
    if got is None:
        return None
    result = Q.run(got, None, NOW)
    return result.reply if result is not None else None


# ---------------------------------------------------------------------------
#   1. The installed copy's shape, measured here rather than assumed
# ---------------------------------------------------------------------------


def t_the_module_ships_and_the_answer_still_works_without_it():
    """2026-11-27: the module ships now, so this pin is inverted, not dropped.

    The situation it guarded has not gone away. A PC that has not deployed yet
    still has no module, and the removal question must answer honestly there -
    which is what `no_privacy_module()` simulates, and what the rest of this
    suite measures. Both facts have to be true at once: shipped where it exists,
    honest where it does not.
    """
    base = ROOT / "jarvis-backend"
    check("the published base carries jarvis_privacy_removal.py",
          (base / "jarvis_privacy_removal.py").exists(),
          str(base / "jarvis_privacy_removal.py"))
    check("... and it is in _where.SHIPPED, so the deploy copies it",
          "jarvis_privacy_removal.py" in _where.SHIPPED,
          str([n for n in _where.SHIPPED if "privacy" in n]))
    repo_copy = HERE / "jarvis_quick.py"
    base_copy = base / "jarvis_quick.py"
    check("... and the two jarvis_quick.py copies are byte-identical, so the "
          "base runs the fix this suite proves",
          repo_copy.read_bytes() == base_copy.read_bytes(),
          f"{repo_copy} vs {base_copy}")


# ---------------------------------------------------------------------------
#   2. The defect, reproduced: without the fallback the sentence reaches ----
#      nobody, which is the `intent: null` measured on the live PC
# ---------------------------------------------------------------------------


def t_the_measured_sentence_reached_no_lane_before_this_fix():
    real = Q._privacy_prompt_without_tool
    Q._privacy_prompt_without_tool = lambda *_a, **_k: None
    try:
        with no_privacy_module():
            got = match(MEASURED)
    finally:
        Q._privacy_prompt_without_tool = real
    check("with the module blocked and the fallback removed, the measured "
          "sentence reaches no lane at all (the measured intent: null)",
          got is None, str(got))
    check("... so this suite would have been RED on the live deployment, which "
          "is what makes the fix below a real check",
          got is None, str(got))


# ---------------------------------------------------------------------------
#   3. The fix: the question reaches the explainer, and it answers honestly
# ---------------------------------------------------------------------------


def t_the_question_still_reaches_the_explainer_without_the_module():
    with no_privacy_module():
        check("with the module blocked, `import jarvis_privacy_removal` really "
              "fails (so the simulation is not vacuous)",
              _import_fails(), "")
        for sentence in QUESTIONS_NAMING_THE_TOOL:
            # "what does the data removal tool do" is an ABILITY question, so
            # since 2026-11-28 the law lane owns it (`about`); every explainer
            # question stays the explainer's. Both answer here, with no model.
            want = ("privacy_law" if sentence == "what does the data removal tool do"
                    else "privacy_explain")
            got = match(sentence)
            check(f"{sentence!r} still reaches {want} without the module",
                  got is not None and got.name == want,
                  str(getattr(got, "name", None)))
            if want == "privacy_law":
                check(f"... and {sentence!r} still gets the measured honest "
                      "sentence, not a claim about the missing engine",
                      answer(sentence) == HONEST, repr(answer(sentence)))


def _import_fails() -> bool:
    try:
        import jarvis_privacy_removal  # noqa: F401
    except Exception:                                       # noqa: BLE001
        return True
    return False


def t_the_answer_is_the_pinned_honest_sentence():
    with no_privacy_module():
        said = answer(MEASURED)
    check("the measured sentence is answered here, with no model", said is not None,
          str(said))
    check("... and the answer is exactly the pinned honest sentence",
          said == HONEST, repr(said))
    check("... it says plainly that the tool is not set up on this PC yet",
          "is not set up on this PC yet" in str(said), str(said))
    check("... it says the part of Atlas that answers for it is not available "
          "here", "part of Atlas that answers for it is not available here"
          in str(said), str(said))
    check("... and it says nothing was guessed",
          "Nothing was guessed" in str(said), str(said))


def t_the_answer_claims_no_ability_and_no_procedure():
    with no_privacy_module():
        said = str(answer(MEASURED) or "")
    low = said.lower()
    # The module's own overview words: if any of these appear, the answer is
    # describing a procedure this PC cannot perform.
    for word in ("data broker", "gmail", "app password", "optery", "consent card",
                 "verify pass", "90 days", "official portal", "hybrid", "mode"):
        check(f"the answer does not describe the procedure word {word!r}",
              word not in low, said)
    for word in ("you can", "to do this", "first,", "step 1", "then open"):
        check(f"the answer gives no instruction ({word!r})", word not in low, said)
    check("... and it makes no claim that a removal happened",
          "removed" not in low and "deleted" not in low, said)


def t_the_reply_really_comes_from_the_explainer():
    seen = []
    real = Q._run_privacy_explain

    def spy(fields):
        seen.append(dict(fields))
        return real(fields)

    Q._run_privacy_explain = spy
    try:
        with no_privacy_module():
            result = Q.run(match(MEASURED), None, NOW)
    finally:
        Q._run_privacy_explain = real
    check("the dispatch reaches _run_privacy_explain, the path that was "
          "unreachable before this fix", seen != [], str(seen))
    check("... and the result is that handler's own reply",
          result is not None and result.reply == HONEST
          and result.intent == "privacy_explain",
          f"{getattr(result, 'intent', None)} | {getattr(result, 'reply', None)}")
    check("... and privacy_explain is a read-only intent, so this answer needs "
          "no card and writes nothing",
          "privacy_explain" in Q.READ_ONLY_INTENTS, "")
    check("... and a private chat may still answer it",
          "privacy_explain" in Q._PRIVATE_DETERMINISTIC_READS, "")


# ---------------------------------------------------------------------------
#   4. The fallback cannot swallow anything else
# ---------------------------------------------------------------------------


def t_the_neighbours_keep_their_own_lanes_without_the_module():
    for sentence in ("what is the weather", "how private are my notes",
                     "set my cap to $5", "what can you do",
                     "remind me to look at data removal tomorrow",
                     "send an email to Bob about my removal emails",
                     "show me my notes about data removal"):
        got = match(sentence)
        check(f"{sentence!r} is still not this feature's without the module",
              got is None or got.name != "privacy_explain",
              str(getattr(got, "name", None)))


def t_a_sentence_that_needs_the_engine_is_not_claimed():
    """The fallback may not pretend to RUN what the module would run.

    A mode change, a send, a status read and a hand-list all need code that is
    not on this PC. Claiming them would answer "not set up" in place of their
    own lanes, so the fallback claims none of them - it only explains.
    """
    for sentence in ("switch data removal to local", "use hybrid data removal",
                     "send my removal emails", "send my removal requests",
                     "show my removal status", "what do I need to do by hand",
                     "sync the broker list", "check for replies"):
        got = match(sentence)
        check(f"{sentence!r} is not answered as an explanation",
              got is None or got.name != "privacy_explain",
              str(getattr(got, "name", None)))


# ---------------------------------------------------------------------------
#   5. The module-present path, unchanged
# ---------------------------------------------------------------------------


def t_the_module_present_path_is_unchanged():
    import jarvis_privacy_removal as PR

    calls = []
    real_fallback = Q._privacy_prompt_without_tool

    def spy(*args, **kwargs):
        calls.append(args)
        return real_fallback(*args, **kwargs)

    Q._privacy_prompt_without_tool = spy
    try:
        for sentence in QUESTIONS_NAMING_THE_TOOL + (
                "pros and cons of local vs optery", "should I use local or optery",
                "what are the official portals for data removal"):
            normalized = Q.normalize_spoken_command(sentence)
            want = PR.prompt(normalized, sentence)
            got = Q._privacy_prompt(normalized, sentence)
            same_fields = (got is not None and want is not None
                           and got.name == want.get("intent")
                           and got.f == {k: v for k, v in want.items()
                                         if k != "intent"})
            check(f"{sentence!r} still comes from PR.prompt with the same fields",
                  same_fields, f"want={want} got={got}")
    finally:
        Q._privacy_prompt_without_tool = real_fallback
    check("... and the fallback is NEVER called when the module imports",
          calls == [], str(calls))

    got = match(MEASURED)
    reply = Q.run(got, None, NOW).reply
    explain = PR.privacy_explain("overview")
    check("... the answer still begins with PR.privacy_explain's own words, "
          "byte for byte",
          str(reply).startswith(explain), repr(reply)[:200])
    check("... and the ONLY words added are the law lane's one sentence",
          reply == explain.rstrip("\n") + "\n" + Q._privacy_capability_words(PR),
          repr(reply)[-200:])
    check("... and it is not the not-set-up sentence",
          reply != HONEST, reply[:120])


def t_the_unclaimed_neighbours_stay_unclaimed_with_the_module_present():
    for sentence in ("what is the weather", "how private are my notes",
                     "set my cap to $5", "what can you do"):
        got = Q._privacy_prompt(Q.normalize_spoken_command(sentence), sentence)
        check(f"{sentence!r} is still not the privacy lane with the module present",
              got is None, str(got))


# ---------------------------------------------------------------------------
#   6. The law lane: the owner talks about the removal work (2026-11-28) ----
# ---------------------------------------------------------------------------

#: Every engine name the lane may use. Hidden together to prove the honest
#: fallback; a name that lands later is hidden too, because it is on this list.
_LAW_NAMES = ("PLACES", "places", "law_for", "set_place", "place",
              "classify_reply", "broker_count", "read_broker_registry")


class law_api:
    """A fake engine for one block: every name restored on the way out.

    The fakes are the SHAPE the engine lane agreed to, not a second engine
    here: counts are whatever this fixture says, law_for answers per place, and
    classify_reply returns the dict contract (with `regulator` as the engine's
    `{}` or `{"name", "how"}`, not a string). `classify_as_str` swaps in the OLD
    contract (a bare string) to prove the lane does not mistake it for the new
    one; `registry_missing` makes `broker_count` answer the engine's own zeros
    and puts a reason in `read_broker_registry()[1]`, as the real loader does.
    """

    def __init__(self, *, stored="", counts=None, replies=None,
                 classify_as_str=False, registry_missing=False):
        self.places = [("california", "California"), ("or", "Oregon"),
                       ("uk", "United Kingdom"),
                       ("us_other", "Another US state")]
        self.laws = {
            "california": {"place": "california", "name": "California",
                           "law": "California Consumer Privacy Act deletion and "
                                  "opt-out request",
                           "quote": "Under the California Consumer Privacy Act, I "
                                    "request that you delete all personal "
                                    "information you hold about me.",
                           "regulator": "the California Privacy Protection Agency",
                           "how": "File at cppa.ca.gov"},
            "or": {"place": "or", "name": "Oregon",
                   "law": "Oregon Consumer Information Protection Act",
                   "quote": "A consumer may request that a controller delete "
                            "the consumer's personal data.",
                   "regulator": "the Oregon Attorney General",
                   "how": "File a complaint at oregon.gov"},
            "uk": {"place": "uk", "name": "United Kingdom",
                   "law": "UK GDPR Article 17 erasure",
                   "quote": "The data subject shall have the right to obtain "
                            "from the controller the erasure of personal data.",
                   "regulator": "the Information Commissioner's Office",
                   "how": "File at ico.org.uk"},
            "us_other": {"place": "us_other", "name": "Another US state",
                         "law": "State privacy law deletion and opt-out request",
                         "quote": "Under the privacy law of my state of residence, "
                                  "I request that you delete the personal "
                                  "information you hold about me.",
                         "regulator": "your state attorney general",
                         "how": "Search for your state attorney general's "
                                "consumer complaint form."},
        }
        self.registry_missing = registry_missing
        self.counts = counts or {"total": 1477, "unique_emails": 1412,
                                 "sources": {"ca": 625, "or": 397, "tx": 455}}
        wants_id = {"kind": "wants_id",
                    "means": "They want identity documents before they act.",
                    "answer": "Please do not send an ID; delete the listing "
                              "using the details in your request.",
                    "escalate": False, "regulator": {}}
        self.replies = replies or (
            ("need my id", dict(wants_id)),
            ("verify your identity", dict(wants_id)),
            ("driver's license", dict(wants_id)),
            ("removed", {"kind": "deleted",
                         "means": "They say it is done.",
                         "answer": "",
                         "escalate": False, "regulator": {}}),
            ("refuse", {"kind": "refused",
                        "means": "They are refusing to delete it.",
                        "answer": "Ask for the reason in writing.",
                        "escalate": True,
                        "regulator": {"name": "the Information Commissioner's "
                                              "Office",
                                      "how": "File at ico.org.uk"}}),
            ("more information", {"kind": "needs_more",
                                  "means": "They want more before they act.",
                                  "answer": "Send only what the law requires.",
                                  "escalate": True, "regulator": {}}),
        )
        self.classify_as_str = classify_as_str
        self._stored = stored
        self.store = {"place": stored}

    def _set_place(self, key):
        if key not in dict(self.places):
            raise ValueError(key)
        self.store["place"] = key
        return {"ok": True, "place": key}

    def _classify(self, text):
        if self.classify_as_str:
            return "wants_id"
        low = str(text or "").lower()
        for needle, got in self.replies:
            if needle in low:
                return dict(got)
        return {"kind": "unknown", "means": "", "answer": "",
                "escalate": False, "regulator": ""}

    def __enter__(self):
        import jarvis_privacy_removal as PR
        self.PR = PR
        self._saved = {name: getattr(PR, name, _MISSING) for name in _LAW_NAMES}
        PR.PLACES = {key: name for key, name in self.places}
        PR.places = lambda: list(self.places)
        PR.law_for = lambda key: dict(self.laws[key])
        PR.place = lambda: self.store["place"]
        PR.set_place = self._set_place
        if self.registry_missing:
            PR.broker_count = lambda: {"total": 0, "unique_emails": 0,
                                       "sources": {}}
            PR.read_broker_registry = lambda: (
                None, "the registry file privacy_broker_registry.json is not "
                      "beside jarvis_privacy_removal.py")
        else:
            PR.broker_count = lambda: dict(self.counts)
            PR.read_broker_registry = lambda: ({"brokers": {}}, "")
        PR.classify_reply = self._classify
        return self

    def __exit__(self, *_exc):
        for name, value in self._saved.items():
            if value is _MISSING:
                try:
                    delattr(self.PR, name)
                except AttributeError:
                    pass
            else:
                setattr(self.PR, name, value)
        return False


class no_law_api:
    """The engine module WITHOUT the law names: the lane has not landed yet."""

    def __enter__(self):
        import jarvis_privacy_removal as PR
        self.PR = PR
        self._saved = {}
        for name in _LAW_NAMES:
            self._saved[name] = getattr(PR, name, _MISSING)
            if self._saved[name] is not _MISSING:
                try:
                    delattr(PR, name)
                except AttributeError:
                    pass
        return self

    def __exit__(self, *_exc):
        for name, value in self._saved.items():
            if value is not _MISSING:
                setattr(self.PR, name, value)
        return False


def t_every_law_question_reaches_the_lane_not_the_model():
    cases = (
        ("how many data brokers does jarvis know", "privacy_law", "count"),
        ("how many brokers", "privacy_law", "count"),
        ("how many brokers do you know", "privacy_law", "count"),
        ("what law covers me", "privacy_law", "law"),
        ("which law applies to me", "privacy_law", "law"),
        ("where do I live for this", "privacy_law", "law"),
        ("what are my privacy rights", "privacy_law", "law"),
        ("who do I complain to", "privacy_law", "regulator"),
        ("who takes my complaints", "privacy_law", "regulator"),
        ("how do I file a complaint", "privacy_law", "regulator"),
        ("what does it mean when a broker says they need my ID",
         "privacy_law", "reply"),
        ("a broker replied saying they need a copy of my driver's license",
         "privacy_law", "reply"),
        ("what can it do", "privacy_law", "about"),
        ("what can the data removal tool do", "privacy_law", "about"),
    )
    for sentence, intent, shape in cases:
        got = match(sentence)
        check(f"{sentence!r} reaches the law lane ({shape})",
              got is not None and got.name == intent and got.f.get("shape") == shape,
              str(getattr(got, "f", None) or getattr(got, "name", None)))
    for sentence, place in (("my state is California", "california"),
                            ("I'm in the UK", "uk"),
                            ("I live in Texas", "texas")):
        got = match(sentence)
        check(f"{sentence!r} is the one place write",
              got is not None and got.name == "privacy_place_set"
              and Q._privacy_place_text(got.f.get("place_text")) == place,
              str(getattr(got, "f", None)))
        check(f"... and {sentence!r} keeps the owner's own capitals in the "
              "words shown back", got is not None
              and str(got.f.get("place_text") or "")[:1].isupper(),
              str(getattr(got, "f", None)))
    check("... and 'what is the data removal tool' keeps the explainer's own lane",
          (match("what is the data removal tool") or Q.Intent("x")).name
          == "privacy_explain", "")
    for sentence in ("what can you do", "how many models are installed",
                     "what is the weather", "set a timer for 10 minutes",
                     "how private are my notes", "I'm in a hurry"):
        got = match(sentence)
        check(f"{sentence!r} is not the law lane",
              got is None or got.name not in ("privacy_law", "privacy_place_set"),
              str(getattr(got, "name", None)))


def t_the_counts_answer_carries_the_engine_s_own_numbers():
    with law_api():
        said = answer("how many data brokers does jarvis know") or ""
        for piece in ("1,477", "1,412", "California", "Oregon", "Texas",
                      "625", "397", "455"):
            check(f"the count answer carries {piece!r}", piece in said, said)
        check("... and it names the three public registries",
              "public registries" in said, said)
        check("... and it says the total is after duplicates are removed",
              "after duplicates are removed" in said, said)
        check("... and it does not answer 'not set up'", "not set up" not in said,
              said)
        check("... and the same sentence twice is the same answer (deterministic)",
              answer("how many data brokers does jarvis know") == said, "")
    with law_api(counts={"total": 3, "unique_emails": 2, "sources": {"ca": 3}}):
        said = answer("how many brokers") or ""
        check("a different engine count changes the answer, so it is READ not "
              "hardcoded", "3 broker companies" in said and "1,477" not in said,
              said)
        check("... and only the registries the engine reported are named",
              "California (3)" in said and "Oregon" not in said, said)


def t_a_missing_registry_answers_the_list_is_missing_not_zero():
    """`broker_count()` answers zeros when its registry file is gone, so a zero
    is a fact about the install - never "Atlas knows 0 brokers" (2026-11-28)."""
    with law_api(registry_missing=True):
        said = answer("how many brokers") or ""
        check("a missing registry says the shipped list is not beside the module",
              "not beside the module" in said, said)
        check("... and never prints a zero count as a fact about brokers",
              "0 broker" not in said and "0 data broker" not in said, said)
        check("... and quotes the loader's own reason",
              "privacy_broker_registry.json is not beside" in said, said)
        check("... and says it comes back with the next deploy",
              "next deploy" in said, said)
        check("... and says nothing was guessed", "Nothing was guessed" in said,
              said)
        check("... and the answer is deterministic", answer("how many brokers")
              == said, "")


def t_the_no_place_case_asks_and_never_guesses_a_law():
    with law_api(stored=""):
        law = answer("what law covers me") or ""
        check("with no place stored, the law answer ASKS which place",
              "which place" in law and "remember it" in law, law)
        check("... and it lists the engine's own places, not a typed-in list",
              all(name in law for name in ("California", "Oregon",
                                           "United Kingdom",
                                           "Another US state")), law)
        check("... and it states no law and names no regulator",
              not any(word in law for word in ("CCPA", "GDPR", "Attorney General",
                                               "Commissioner")), law)
        reg = answer("who do I complain to") or ""
        check("... and 'who do I complain to' asks too, in its own words",
              "which place" in reg and "regulator" in reg.lower(), reg)
        check("... and names no regulator", "Commissioner" not in reg
              and "Attorney General" not in reg, reg)


def t_a_stored_place_yields_its_own_law_quote_and_regulator():
    with law_api(stored="or"):
        said = answer("what law covers me") or ""
        check("Oregon's own law is named",
              "Oregon Consumer Information Protection Act" in said, said)
        check("... with the request letter's own words",
              "A consumer may request that a controller delete" in said, said)
        check("... and the letter is not described as the statute's own words",
              "The letter it would send says, word for word" in said, said)
        check("... and who takes complaints", "Oregon Attorney General" in said
              and "oregon.gov" in said, said)
        reg = answer("who do I complain to") or ""
        check("... and the complaint answer is the same regulator and route",
              "Oregon Attorney General" in reg and "oregon.gov" in reg, reg)
    with law_api(stored="uk"):
        uk = answer("what law covers me") or ""
        check("a different stored place yields a DIFFERENT law and regulator",
              "UK GDPR" in uk and "Information Commissioner's Office" in uk
              and "Oregon" not in uk, uk)
        check("... and the complaint answer follows the stored place",
              "ico.org.uk" in (answer("who do I complain to") or ""), uk)
    with law_api(stored=""):
        with law_api(stored="") as api:
            said = answer("my state is California") or ""
            check("a place said in chat is remembered with the engine's own key",
                  api.store["place"] == "california", str(api.store))
            check("... and the answer is that place's law, not a question",
                  "remembered your place as California" in said
                  and "California Consumer Privacy Act" in said, said)
            check("... and its regulator", "California Privacy Protection Agency"
                  in said, said)
            unknown = answer("my state is Florida") or ""
            check("a US state the engine groups under 'Another US state' is "
                  "stored under that bucket, not refused",
                  "Another US state" in unknown
                  and api.store["place"] == "us_other", unknown)
            check("... and it says which state the owner said",
                  "you said Florida" in unknown, unknown)
    with law_api(stored="") as api:
        texas = answer("my state is Texas") or ""
        check("a US state other than California uses the engine's own "
              "'Another US state' bucket, not a guess at a statute",
              api.store["place"] == "us_other"
              and "Another US state" in texas
              and "you said Texas" in texas, texas)
        check("... and it says what law that bucket carries",
              "State privacy law deletion and opt-out request" in texas, texas)
    with law_api(stored="") as api:
        britain = answer("I'm in Britain") or ""
        check("an alias that is not the place's exact name still resolves to "
              "the engine's OWN key (Britain -> United Kingdom)",
              api.store["place"] == "uk" and "United Kingdom" in britain, britain)


def t_an_unknown_place_is_refused_without_storing():
    """The handler's safety net: even a place the router would not claim (a
    table that changed between match and run, say) is refused, not remembered."""
    with law_api(stored="") as api:
        got = Q.Intent("privacy_place_set",
                       {"shape": "place_set", "place_text": "atlantis",
                        "then": "law"})
        res = Q.run(got, None, NOW)
        check("an unknown place at the handler is refused, and lists the real "
              "places", res is not None and "do not have the law" in res.reply
              and "California" in res.reply, getattr(res, "reply", ""))
        check("... and nothing was stored", api.store["place"] == "",
              str(api.store))
    got = match("I'm in Atlantis")
    check("... and a place the lane cannot recognise is not claimed from chat",
          got is None or got.name not in ("privacy_law", "privacy_place_set"),
          str(getattr(got, "name", None)))


def t_each_reply_kind_produces_its_own_promised_sentence():
    with law_api(stored="uk"):
        wants = answer("what does it mean when a broker says they need my ID") or ""
        check("wants_id: what it means", "want identity documents" in wants, wants)
        check("wants_id: no ID, street address or birthday is ever sent",
              "never sends an ID, a street address or a birthday" in wants, wants)
        check("wants_id: the refusal letter is offered",
              "refusal letter" in wants
              and "Please do not send an ID" in wants, wants)
        removed = answer("a broker replied saying they removed my information") or ""
        check("deleted: what it means", "say it is done" in removed, removed)
        check("deleted: no letter is invented where none is needed",
              "What to send back" not in removed
              and "refusal letter" not in removed, removed)
        check("deleted: says it does not need escalating",
              "does not need escalating" in removed, removed)
        refused = answer("a broker replied saying they refuse to delete it") or ""
        check("refused: what it means", "refusing to delete" in refused, refused)
        check("refused: escalates to the classifier's own regulator object, "
              "read as a name and never as a Python dict",
              "worth escalating to the Information Commissioner's Office" in refused
              and "{'name'" not in refused, refused)
        more = answer("a broker replied that they need more information") or ""
        check("needs_more: what it means", "want more before they act" in more, more)
        check("needs_more: escalates to the STORED place's regulator when the "
              "classifier gives none",
              "worth escalating to the Information Commissioner's Office" in more,
              more)
        unknown = answer("here is a broker reply: something entirely unrecognised") or ""
        check("an unrecognised reply is said plainly, never guessed",
              "do not recognise" in unknown and "Nothing was guessed" in unknown,
              unknown)
        check("... and the kinds are not one template: the four answers differ",
              len({wants, removed, refused, more}) == 4, "")


def t_the_engine_missing_path_is_deterministic_and_guesses_nothing():
    sentences = ("how many brokers", "what law covers me",
                 "my state is California", "who do I complain to",
                 "what does it mean when a broker says they need my ID")
    with no_law_api():
        for sentence in sentences:
            said = answer(sentence)
            check(f"with the law names hidden, {sentence!r} answers the pinned "
                  "not-set-up sentence",
                  said == Q._PRIVACY_LAW_NOT_SET_UP, repr(said))
            check(f"... and {sentence!r} is deterministic",
                  answer(sentence) == said, "")
            check(f"... and {sentence!r} invents no number, law or regulator",
                  not any(word in str(said) for word in
                          ("1,477", "CCPA", "GDPR", "Attorney General",
                           "Commissioner", "625")), str(said))
        about = answer("what can it do") or ""
        check("... and 'what can it do' keeps the explainer's own answer and adds "
              "the not-set-up line",
              about.endswith(Q._PRIVACY_LAW_NOT_SET_UP)
              and "data brokers" in about, about[-160:])
    with no_privacy_module():
        for sentence in sentences:
            check(f"with the module absent, {sentence!r} still answers the "
                  "not-set-up sentence",
                  answer(sentence) == Q._PRIVACY_LAW_NOT_SET_UP,
                  repr(answer(sentence)))
        check("... and 'what can it do' gets the tool's own measured sentence",
              answer("what can it do") == HONEST,
              repr(answer("what can it do")))


def t_the_old_string_classify_reply_is_not_mistaken_for_the_new_one():
    with law_api(classify_as_str=True):
        said = answer("what does it mean when a broker says they need my ID")
        check("the OLD classify_reply contract (a bare string) is not read as a "
              "meaning", said == Q._PRIVACY_LAW_NOT_SET_UP, repr(said))


def t_the_capability_answer_claims_no_automatic_sending():
    with law_api():
        for sentence in ("what is the data removal tool", "what can it do"):
            said = answer(sentence) or ""
            check(f"{sentence!r} still begins with the explainer's own words",
                  said.startswith(PR.privacy_explain("overview")), said[:120])
            check(f"... and {sentence!r} names the law/reply capability",
                  "what law covers the place you live in" in said
                  and "what a broker's reply means" in said, said)
            check(f"... and {sentence!r} says sending is one card per batch",
                  "sending is still one approval card per batch" in said, said)
            check(f"... and {sentence!r} says nothing is ever sent automatically",
                  "nothing is ever sent automatically" in said, said)


def t_the_lane_does_not_swallow_its_neighbours():
    for sentence, want in (
            ("send my removal emails", "privacy_send_optout_batch"),
            ("check for replies", "privacy_check_replies"),
            ("what data brokers have my info", "privacy_status"),
            ("what do I need to do by hand", "privacy_manual_checklist"),
            ("sync the broker list", "privacy_sync_directory"),
            ("switch data removal to local", "privacy_mode_change"),
            ("what are the official portals for data removal", "privacy_explain"),
            # The owner's sentence of 2026-12-22, which fell to the model and
            # was answered "I can't directly remove your information".
            ("can you remove my identity from data brokers online", "privacy_status"),
            ("remove my name from data brokers", "privacy_status")):
        got = match(sentence)
        check(f"{sentence!r} keeps its own privacy lane",
              got is not None and got.name == want,
              str(getattr(got, "name", None)))
    for sentence in ("remind me to look at data removal tomorrow",
                     "show me my notes about data removal",
                     "set my cap to $5",
                     "where did I put my passport",
                     "how do I renew my driver's license"):
        got = match(sentence)
        check(f"{sentence!r} is not the law lane",
              got is None or got.name not in ("privacy_law", "privacy_place_set"),
              str(getattr(got, "name", None)))


def t_a_pasted_reply_is_read_and_a_pasted_article_is_not():
    long_reply = (
        "Thank you for contacting us regarding your data removal request. We "
        "have received your request and need additional information to verify "
        "your identity. Please provide a copy of your driver's license and a "
        "utility bill showing your street address. Once we receive these "
        "documents we will process your request within 45 days. Sincerely, the "
        "Privacy Team.")
    long_article = (
        "Data brokers are companies that collect and sell personal information. "
        "The New York Times reported that the industry is largely unregulated, "
        "and critics say consumers have few ways to find out what is held about "
        "them. Some states have passed laws requiring registries, and California "
        "operates a delete request tool. The article said brokers often ignore "
        "requests and that regulators rarely act. Privacy advocates want "
        "Congress to act, but no federal law covers most of the practices "
        "described in the report.")
    with law_api():
        got = match(long_reply)
        check("a long pasted broker reply reaches the lane, not the model",
              got is not None and got.name == "privacy_law"
              and got.f.get("shape") == "reply", str(getattr(got, "f", None)))
        said = Q.run(got, None, NOW).reply if got is not None else ""
        check("... and it is answered from the classifier's meaning",
              "want identity documents" in said, said)
        check("... and the no-ID rule still appears for a pasted wants_id",
              "never sends an ID, a street address or a birthday" in said, said)
    check("a long article ABOUT brokers stays the model's",
          match(long_article) is None, str(getattr(match(long_article), "f", None)))


def t_the_reads_are_read_only_and_the_one_write_is_not():
    check("the law reads are read-only intents",
          "privacy_law" in Q.READ_ONLY_INTENTS, "")
    check("... and a private chat may answer them from this PC",
          "privacy_law" in Q._PRIVATE_DETERMINISTIC_READS, "")
    check("the one place write is NOT read-only",
          "privacy_place_set" not in Q.READ_ONLY_INTENTS
          and "privacy_place_set" not in Q._PRIVATE_DETERMINISTIC_READS, "")
    with law_api(stored="") as api:
        res = Q.answer("my state is California", private=True, now=NOW)
        check("... and a private chat refuses the place change",
              res is not None and res.intent == "privacy_place_set"
              and api.store["place"] == "", str(getattr(res, "reply", None)))
        check("... and nothing was remembered",
              api.store["place"] == "", str(api.store))


# ---------------------------------------------------------------------------
#   The runner
# ---------------------------------------------------------------------------


def main():
    for fn in (t_the_module_ships_and_the_answer_still_works_without_it,
               t_the_measured_sentence_reached_no_lane_before_this_fix,
               t_the_question_still_reaches_the_explainer_without_the_module,
               t_the_answer_is_the_pinned_honest_sentence,
               t_the_answer_claims_no_ability_and_no_procedure,
               t_the_reply_really_comes_from_the_explainer,
               t_the_neighbours_keep_their_own_lanes_without_the_module,
               t_a_sentence_that_needs_the_engine_is_not_claimed,
               t_the_module_present_path_is_unchanged,
               t_the_unclaimed_neighbours_stay_unclaimed_with_the_module_present,
               t_every_law_question_reaches_the_lane_not_the_model,
               t_the_counts_answer_carries_the_engine_s_own_numbers,
               t_a_missing_registry_answers_the_list_is_missing_not_zero,
               t_the_no_place_case_asks_and_never_guesses_a_law,
               t_a_stored_place_yields_its_own_law_quote_and_regulator,
               t_an_unknown_place_is_refused_without_storing,
               t_each_reply_kind_produces_its_own_promised_sentence,
               t_the_engine_missing_path_is_deterministic_and_guesses_nothing,
               t_the_old_string_classify_reply_is_not_mistaken_for_the_new_one,
               t_the_capability_answer_claims_no_automatic_sending,
               t_the_lane_does_not_swallow_its_neighbours,
               t_a_pasted_reply_is_read_and_a_pasted_article_is_not,
               t_the_reads_are_read_only_and_the_one_write_is_not):
        try:
            fn()
        except Exception:                                   # noqa: BLE001
            failed = f"{fn.__name__} raised"
            FAILED.append(failed)
            print(f"FAIL  {failed}")
            traceback.print_exc()
    summary = f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed"
    print(summary)
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED or not PASSED else 0


if __name__ == "__main__":
    sys.exit(main())
