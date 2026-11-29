"""test_privacy_law.py - the broker registry this repository ships, the law by
place, and the excuse table (2026-11-28).

    py -3 backend/test_privacy_law.py

WHY A SEPARATE SUITE, AND WHY THIS ONE IS SHORT ON MOCKING. `backend/
test_privacy_removal.py` is 94 KB about PR 1 and PR 2 of the tool; this is the
engine half of the 2026-11-28 ruling that folds the MIT tool
`gary23w/f-ck_data_brokers` INTO this engine rather than shipping beside it.
Almost none of it needs a fake: the registry is a file in this repository, the
laws are tables in the module, and the excuse table is pure functions - so nearly
every check below reads the real file and calls the real function. The one seam
that IS isolated is the settings folder: `JARVIS_CONFIG_DIR` points at a
temporary folder for the whole run, so no check can touch the owner's real
`privacy/` folder (the same rule `test_privacy_removal.py` keeps).

WHAT THIS PROVES:

1. THE REGISTRY IS THE FILE THIS REPOSITORY SHIPS. It is beside the module, it is
   the shape the tool writes (`brokers`, `credit`, `sources`) plus this
   repository's one documented addition (`refreshed_at`), it holds ALL of
   the tool's entries (1,560, not a subset), its own credit line names the three
   registries, and `broker_count()` reports the measured numbers: 851 companies
   after the dedupe, 742 distinct privacy addresses, and 625/397/455 per
   registry. Those four figures are the check: a file cut down to a sample, or a
   count quietly changed, fails here.
2. ONE COMPANY, ONE ROW. A company registered in two states is ONE row in the
   tracker, written under its canonical id, with the route its second state
   printed; a second import UPDATES that row instead of adding a twin; and the
   check BITES - the same fixture WITHOUT the `same_as` link produces two rows,
   so the dedupe is what the check is measuring and not something else.
3. EVERY PLACE HAS A LAW, A QUOTE AND A REGULATOR. All eight places, each with a
   non-empty law name, a statute-length quote that names an actual instrument,
   a regulator and a route. The wording is pinned by a SHA-256 over the three
   tables, so a paraphrase cannot land without this line changing.
4. THE EXCUSE TABLE. One realistic sentence per kind classifies as that kind,
   the nine kinds are exactly the documented set, the want-ID and want-more
   letters refuse and give nothing away (no ID, no street address, no birthday,
   no compliance), the link letter never implies Atlas clicked anything, and a
   refusal is the one kind that escalates - with the regulator's own route.
5. `set_place` REFUSES NONSENSE and `place()` READS IT BACK, the place lives in
   the tracker's own `settings` table (there is no second state file), and
   reading a place never creates the tracker.
6. THE TWIN IS BYTE-IDENTICAL, both the module and the registry, and the
   registry is in the re-take rule's `BESIDE` table - so the deploy carries it
   and `backend/test_base_matches_repo.py` / `test_base_regeneration.py` still
   pass (both were run against this tree; see the 2026-11-28 changelog fragment).

A NOTE ON THE KIND NAMES. The module's own reply SCANNER still classifies a reply
into the three kinds that move a row (`confirmation_link`, `id_request`,
`confirmation`) and now does it in `_reply_kind()`. The public `classify_reply()`
is this suite's nine-kind table and NEVER moves a row; check 4 proves both
halves, including that the scanner's three names are still what it returns.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-privacy-law-"))
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""

import jarvis_privacy_removal as PR  # noqa: E402
PASSED, FAILED = [], []

#: The registry's own numbers, measured 2026-11-28 over the committed file.
#: Pinned as numbers, not read from the module: the point of the file is that
#: these are the tool's counts and every one of them can be checked by a person.
ENTRIES = 1560              # every id in the file, before the dedupe
COMPANIES = 851             # after following `same_as`, one per company
UNIQUE_EMAILS = 742         # distinct privacy addresses those companies have
DUPLICATES = 709            # ids that name a company another id already named
SOURCES = {"ca": 625, "or": 397, "tx": 455}
REGISTRIES = ("California Privacy Protection Agency",
              "Oregon Division of Financial Regulation",
              "Texas Secretary of State")

#: The registry's own credit line, pinned from the tool's file: the three
#: registries are the provenance, and a credit that drifts is a licence problem.
CREDIT = ("Broker list: California Privacy Protection Agency data broker "
          "registry; Oregon Division of Financial Regulation data broker "
          "registry; Texas Secretary of State data broker registry.")

#: A real pair out of the committed file: the same company (Lookify) in Oregon
#: and Texas. Oregon printed no email; Texas printed the company's own. That is
#: the shape the dedupe has to get right, so the fixture is the real one.
PAIR_CANONICAL, PAIR_ALIAS = "or-data-00193", "tx-20250182"
PAIR_EMAIL = "support@lookify.io"

#: SHA-256 of the three legal tables, joined in a fixed order and dumped with
#: sorted keys. `py -3 -c` one-liner to recompute after a deliberate change:
#:   import hashlib,json,jarvis_privacy_removal as P
#:   print(hashlib.sha256(json.dumps([P.LAW_NAME,P.LAW_TEXT,P.REGULATOR],
#:         sort_keys=True, ensure_ascii=False).encode()).hexdigest())
#: A change here is a change to a law a broker is shown, so it must be deliberate.
LAW_SHA256 = "8f44f56e5df0891d7139bc66c1a1c49a2a1d0a7ea02a7259215d8d92e5198558"

#: Every kind the owner is shown, in the module's own order.
KINDS = ("deleted", "no_records", "received", "wants_id", "wants_form",
         "click_link", "needs_more", "refused", "unknown")

#: One realistic broker sentence per kind. These are the sentences the tool's
#: own table was built from; they are what a person actually pastes in.
SENTENCES = {
    "deleted": "We have deleted all the personal information we held about you "
               "and have directed our service providers to do the same.",
    "no_records": "We found no records matching the details you provided in our "
                  "systems.",
    "received": "We have received your request and will respond within 45 days.",
    "wants_id": "Please send a copy of your government-issued photo ID so that "
                "we can verify your identity before we process this request.",
    "wants_form": "To exercise your rights, please visit our privacy portal and "
                  "complete the form.",
    "click_link": "Please click the link below to confirm your request.",
    "needs_more": "We need additional information to process your request.",
    "refused": "We are unable to process your request at this time.",
    "unknown": "Your message has been forwarded to the appropriate team for "
               "review.",
}

#: What a letter must never ask for. The owner's rule: a name, an email address
#: and a city are what a request carries - no document, no street address, no
#: birthday. `identity document` is NOT in this list on purpose: a refusal has to
#: be able to NAME what it is declining, and `wants_id`'s letter says "You have
#: asked for an identity document. I do not agree to send one."
FORBIDDEN_FIELDS = ("date of birth", "birthday", "street address", "home address",
                    "mailing address", "social security", "passport",
                    "driver's licen", "driver's licens", "proof of address",
                    "notarized", "notarised")

#: The phrasings that would make a letter a DEMAND for one of those. A refusal
#: may quote what the broker asked; it may not ask for anything itself.
FORBIDDEN_DEMANDS = ("please send", "please provide", "please attach",
                     "please upload", "send us", "provide us", "you must provide",
                     "we require you to", "attach a copy", "send a copy of")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def clean():
    """A settings folder with nothing in it - never the owner's own."""
    for path in sorted(TMP.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            path.rmdir()


def registry_doc() -> dict:
    path = PR.broker_registry_path()
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
#   1. The registry is the file this repository ships
# ---------------------------------------------------------------------------


def t_the_registry_is_beside_the_module_and_is_the_tool_s_shape():
    path = PR.broker_registry_path()
    check("the registry sits beside the module, not on a downloaded path",
          path.parent == HERE and path.name == PR.REGISTRY_FILE,
          f"{path} vs {HERE}")
    check("... and it really is there", path.is_file(), str(path))
    doc = registry_doc()
    # THE SHAPE, WITH THE ONE FIELD THIS REPOSITORY ADDS (2026-11-29). The tool
    # writes `brokers`, `credit` and `sources`; the owner's 1525PT Q5 ruling adds
    # ONE top-level date, `refreshed_at`, so Atlas can report the vendored list's
    # age (and the pin suite proves that date's evidence). This check keeps its
    # job: every section the tool writes must still be present, and nothing else
    # may appear or replace them.
    required = {"brokers", "credit", "sources"}
    extra = sorted(set(doc) - required)
    check("it has the tool's own shape: brokers, credit, sources",
          required <= set(doc), str(sorted(doc)))
    check("... plus only the one documented addition, refreshed_at",
          extra == ["refreshed_at"], str(extra))
    check("... and refreshed_at is a real date, not a placeholder",
          bool(PR.registry_refreshed_at(doc)), str(doc.get("refreshed_at")))
    check("the credit line names all three registries",
          all(name in doc["credit"] for name in REGISTRIES), doc["credit"])
    check("... and it is the tool's own credit line, character for character",
          doc["credit"] == CREDIT, doc["credit"])


def t_the_whole_file_is_vendored_not_a_sample():
    doc = registry_doc()
    check(f"every entry the tool published is in the file ({ENTRIES})",
          len(doc["brokers"]) == ENTRIES, str(len(doc["brokers"])))
    check("... and every registry's own count is the tool's",
          {key: value["brokers"] for key, value in doc["sources"].items()}
          == SOURCES,
          str({key: value["brokers"] for key, value in doc["sources"].items()}))
    check("... with every entry carrying a name and a source",
          all(str(item.get("name") or "").strip()
              and str(item.get("source") or "").strip()
              for item in doc["brokers"].values()),
          str([key for key, item in doc["brokers"].items()
               if not item.get("name")][:3]))
    check("... and the links the dedupe follows point at real entries",
          all(item.get("same_as") in doc["brokers"]
              for item in doc["brokers"].values() if item.get("same_as")),
          "a same_as target that is not in the file")


def t_broker_count_reports_the_measured_numbers():
    got = PR.broker_count()
    check(f"broker_count() reports {COMPANIES} companies after the dedupe",
          got["total"] == COMPANIES, str(got))
    check(f"... {UNIQUE_EMAILS} distinct privacy addresses",
          got["unique_emails"] == UNIQUE_EMAILS, str(got))
    check("... and 625/397/455 for California, Oregon and Texas",
          got["sources"] == SOURCES, str(got))
    check("... which is fewer companies than entries, because 709 ids are the "
          "same company as another",
          got["total"] == ENTRIES - DUPLICATES, f"{got['total']} vs {ENTRIES}")
    found = PR.registry_companies()
    check("the parsed list holds one row per company",
          found["companies"] == COMPANIES and found["count"] == COMPANIES,
          str({k: found[k] for k in ("companies", "count", "duplicates")}))
    check("... and every one of those rows has a route this PC can act on",
          found["skipped"] == 0
          and all(row["privacy_email"] or row["optout_url"]
                  for row in found["rows"]),
          str(found["skipped"]))
    check("... measured: 796 by email and 55 by web form",
          (found["email"], found["web_form"]) == (796, 55),
          str((found["email"], found["web_form"])))


def t_a_missing_registry_answers_with_zeros_rather_than_raising():
    real = PR.broker_registry_path
    PR._REGISTRY_MEMO.clear()
    PR.broker_registry_path = lambda: TMP / "not-there.json"
    try:
        got = PR.broker_count()
        doc, why = PR.read_broker_registry()
        failed = PR.import_broker_registry()
    finally:
        PR.broker_registry_path = real
        PR._REGISTRY_MEMO.clear()
    check("a PC with no registry file says zero companies, not a crash",
          got == {"total": 0, "unique_emails": 0, "sources": {}}, str(got))
    check("... and says WHY it has no registry", doc is None
          and PR.REGISTRY_FILE in why, why)
    check("... and the reason is the pinned sentence the chat answer quotes "
          "word for word (it is user-facing now)",
          why == "the registry file privacy_broker_registry.json is not beside "
                 "jarvis_privacy_removal.py", why)
    check("... and the import says it failed instead of writing an empty list",
          failed["ok"] is False and failed["count"] == 0
          and PR.REGISTRY_FILE in failed["error"], str(failed))


# ---------------------------------------------------------------------------
#   2. One company, one row
# ---------------------------------------------------------------------------


def t_a_company_in_two_states_is_one_supplier_row():
    doc = registry_doc()
    check(f"the fixture is real: {PAIR_ALIAS} is the same company as "
          f"{PAIR_CANONICAL}",
          doc["brokers"][PAIR_ALIAS].get("same_as") == PAIR_CANONICAL,
          str(doc["brokers"].get(PAIR_ALIAS)))
    check("... and the canonical entry prints no email of its own",
          not str(doc["brokers"][PAIR_CANONICAL].get("email") or "").strip(),
          str(doc["brokers"][PAIR_CANONICAL].get("email")))
    rows = {row["broker_id"]: row for row in PR.registry_companies()["rows"]}
    check("the company is stored ONCE, under its canonical id",
          PAIR_CANONICAL in rows and PAIR_ALIAS not in rows,
          str([key for key in rows if key in (PAIR_CANONICAL, PAIR_ALIAS)]))
    check("... and the route the second state printed is the one it carries",
          rows.get(PAIR_CANONICAL, {}).get("privacy_email") == PAIR_EMAIL,
          str(rows.get(PAIR_CANONICAL)))
    check("... while the alias is remembered, not swallowed",
          rows.get(PAIR_CANONICAL, {}).get("aliases") == [PAIR_ALIAS],
          str(rows.get(PAIR_CANONICAL, {}).get("aliases")))


def t_a_hand_edited_loop_still_writes_one_row():
    """A loop in `same_as` is not in the shipped file, and must not split a
    company in two (or spin forever) if one is ever typed in by hand."""
    doc = {"brokers": {
        "ca-1": {"name": "Loop Co", "same_as": "or-2",
                 "email": "privacy@loop.example", "source": "test"},
        "or-2": {"name": "Loop Co", "same_as": "tx-3",
                 "rights_url": "https://loop.example/privacy", "source": "test"},
        "tx-3": {"name": "Loop Co", "same_as": "ca-1", "source": "test"},
        "ca-9": {"name": "Loose End", "same_as": "zz-missing",
                 "email": "hi@loose.example", "source": "test"},
        "ca-4": {"name": "Chain Co", "same_as": "or-5", "source": "test"},
        "or-5": {"name": "Chain Co", "email": "hi@chain.example",
                 "source": "test"},
    }}
    rows = PR.registry_companies(doc)["rows"]
    keys = sorted(row["broker_id"] for row in rows)
    check("a loop of three ids is ONE company, not three rows",
          keys.count("ca-1") == 1 and keys == ["ca-1", "ca-9", "or-5"],
          str(keys))
    check("... and every id in the loop names the same company",
          {PR._registry_company(doc["brokers"], key)
           for key in ("ca-1", "or-2", "tx-3")} == {"ca-1"}, "")
    check("... so the loop has an end, not an exception",
          len(PR.registry_companies(doc)["rows"]) == 3, str(keys))
    check("a link to an id that is not in the file leaves the entry its own "
          "company", PR._registry_company(doc["brokers"], "ca-9") == "ca-9", "")
    check("... and a plain chain resolves to its end",
          PR._registry_company(doc["brokers"], "ca-4") == "or-5", "")


def t_the_dedupe_is_what_the_check_measures():
    """The check above must fail without `same_as`, or it proves nothing."""
    doc = json.loads(json.dumps(registry_doc()))          # a private copy
    both = dict(doc["brokers"][PAIR_ALIAS])
    both.pop("same_as", None)
    doc["brokers"][PAIR_ALIAS] = both
    rows = [row for row in PR.registry_companies(doc)["rows"]
            if row["broker_id"] in (PAIR_CANONICAL, PAIR_ALIAS)]
    check("WITHOUT the link the same company really does produce two rows - so "
          "the one-row check is measuring the dedupe",
          len(rows) == 2 and {row["broker_id"] for row in rows}
          == {PAIR_CANONICAL, PAIR_ALIAS}, str([r["broker_id"] for r in rows]))


def t_an_import_writes_the_company_once_and_a_second_import_updates_it():
    clean()
    first = PR.import_broker_registry()
    check("the import loads the registry into the tracker", first["ok"] is True,
          str(first))
    check(f"... writing all {COMPANIES} companies", first["count"] == COMPANIES,
          str(first["count"]))
    conn = PR.connect()
    try:
        one = conn.execute("SELECT COUNT(*) AS n FROM brokers WHERE broker_id "
                           "IN (?, ?)", (PAIR_CANONICAL, PAIR_ALIAS)).fetchone()
        total = conn.execute("SELECT COUNT(*) AS n FROM brokers").fetchone()
        row = conn.execute("SELECT name, privacy_email, method FROM brokers "
                           "WHERE broker_id = ?", (PAIR_CANONICAL,)).fetchone()
    finally:
        conn.close()
    check("the tracker holds ONE row for the company registered twice",
          int(one["n"]) == 1, str(int(one["n"])))
    check(f"... and {COMPANIES} brokers in all, not 1,560",
          int(total["n"]) == COMPANIES, str(int(total["n"])))
    check("... with the alias's email address on that one row",
          row is not None and row["privacy_email"] == PAIR_EMAIL
          and row["method"] == "email", str(dict(row) if row else None))
    again = PR.import_broker_registry()
    conn = PR.connect()
    try:
        total = conn.execute("SELECT COUNT(*) AS n FROM brokers").fetchone()
    finally:
        conn.close()
    check("a second import UPDATES instead of adding a twin",
          again["ok"] and int(total["n"]) == COMPANIES, str(int(total["n"])))
    check("... and the parsed copy on this PC is the tracker's own cache file",
          PR.brokers_cache_path().is_file()
          and len(PR.read_directory_cache()[0]) == COMPANIES,
          str(PR.brokers_cache_path()))
    check("... with the registry's credit inside it, where the owner can read it",
          all(name in json.loads(PR.brokers_cache_path().read_text(
              encoding="utf-8"))["credit"] for name in REGISTRIES), "")


# ---------------------------------------------------------------------------
#   3. Every place has a law, a quote and a regulator
# ---------------------------------------------------------------------------


def t_every_place_has_a_law_a_quote_and_a_regulator():
    listed = PR.places()
    check("places() lists all eight places, sorted by name",
          len(listed) == 8
          and [name for _key, name in listed]
          == sorted((name for _key, name in listed), key=str.lower),
          str(listed))
    check("... and each one is a key with a plain-English name",
          all(key in PR.PLACES and PR.PLACES[key] == name
              for key, name in listed), str(listed))
    for key, name in listed:
        got = PR.law_for(key)
        check(f"{name}: has a law of its own ({got['law'][:44]})",
              got["place"] == key and got["name"] == name
              and isinstance(got["law"], str) and len(got["law"]) > 20, str(got))
        check(f"{name}: quotes the statute in the letter's own words",
              isinstance(got["quote"], str) and len(got["quote"]) > 200,
              str(got.get("quote"))[:80])
        check(f"{name}: names a regulator and how to complain to it",
              (isinstance(got["regulator"], str) and got["regulator"] != ""
               and isinstance(got["how"], str) and len(got["how"]) > 40)
              or (got["regulator"] == "" and "no regulator" in
                  str(got["how"]).lower()),
              f"{got.get('regulator')!r} / {str(got.get('how'))[:60]!r}")
    other = PR.law_for("other")
    check("the one place no law backs says so rather than naming a fake body",
          other["regulator"] == "" and "no regulator" in other["how"],
          str(other["how"]))
    check("an unknown place is refused rather than given the nearest law",
          _raises(ValueError, PR.law_for, "atlantis"), "")


def t_each_quote_names_its_own_instrument():
    """The decisive words, one per law: a paraphrase drifts, a citation does not."""
    earmarks = {
        "california": "Cal. Civ. Code section 1798.105",
        "quebec": "section 28.1",
        "canada_other": "Principle 4.3.8",
        "eu": "Article 17(1)",
        "uk": "Data Protection Act 2018",
        "brazil": "13,709/2018",
        "us_other": "the privacy law of my state of residence",
        "other": "your privacy policy",
    }
    for key, earmark in earmarks.items():
        quote = PR.law_for(key)["quote"]
        check(f"{PR.PLACES[key]}: the quote carries its own citation "
              f"({earmark})", earmark in quote, quote[:160])
    check("... and the ten-year-old California deadline is not quoted as "
          "anything else", "1798.105" in PR.law_for("california")["quote"], "")


def t_the_legal_wording_is_pinned():
    joined = json.dumps([PR.LAW_NAME, PR.LAW_TEXT, PR.REGULATOR], sort_keys=True,
                        ensure_ascii=False)
    got = hashlib.sha256(joined.encode("utf-8")).hexdigest()
    check("the three legal tables are the pinned wording (a paraphrase changes "
          "this line)", got == LAW_SHA256, got)
    check("... and no law was silently dropped from any of the three",
          sorted(PR.LAW_TEXT) == sorted(PR.LAW_NAME) == sorted(PR.REGULATOR),
          f"{sorted(PR.LAW_TEXT)} / {sorted(PR.LAW_NAME)} / "
          f"{sorted(PR.REGULATOR)}")
    check("... and the one jibe in the tool's regulator note is NOT carried "
          "into a sentence the owner reads",
          all("classy" not in how.lower() for _body, how in PR.REGULATOR.values()),
          str([how for _body, how in PR.REGULATOR.values()
               if "classy" in how.lower()]))


# ---------------------------------------------------------------------------
#   4. The excuse table
# ---------------------------------------------------------------------------


def t_the_nine_kinds_are_the_documented_ones():
    check("the module names exactly the nine documented kinds",
          PR.EXCUSE_KINDS == KINDS, str(PR.EXCUSE_KINDS))
    check("... and the scanner's own three are still its own",
          PR.REPLY_KINDS == ("confirmation_link", "id_request", "confirmation"),
          str(PR.REPLY_KINDS))
    check("every kind has a meaning in plain words",
          all(isinstance(PR.EXCUSE_MEANING.get(kind), str)
              and len(PR.EXCUSE_MEANING[kind]) > 40 for kind in KINDS),
          str([k for k in KINDS if len(PR.EXCUSE_MEANING.get(k) or "") <= 40]))


def t_one_sentence_per_kind_classifies_as_that_kind():
    for kind, sentence in SENTENCES.items():
        got = PR.classify_reply(sentence)
        check(f"a broker saying {kind!r} is read as {kind!r}",
              got["kind"] == kind, f"{sentence!r} -> {got['kind']}")
    check("... and each answer says what it means",
          all(PR.classify_reply(sentence)["means"] for sentence in
              SENTENCES.values()), "")


def t_the_scanner_s_three_kinds_still_move_a_row_and_the_nine_do_not():
    check("the scanner still reads a confirmation link",
          PR._reply_kind("Please click the link below to confirm: "
                         "https://example.com/confirm-abc123") ==
          "confirmation_link", "")
    check("... and an ID demand", PR._reply_kind(
        "Please send a copy of your government-issued photo ID.") == "id_request",
        "")
    check("... and a completion sentence",
          PR._reply_kind("We have deleted all the personal information we held.")
          == "confirmation", "")
    check("... while the public nine-kind reader never returns one of those",
          not ({PR.classify_reply(sentence)["kind"]
                for sentence in SENTENCES.values()} & set(PR.REPLY_KINDS)), "")


def t_ordinary_phrasings_land_and_two_negatives_stay_put():
    """The two measured misses of 2026-11-28, and the checks that keep the
    widening honest.

    The chat lane measured `classify_reply("they need my ID")` and
    `classify_reply("they refuse to delete it")` as `unknown` on commit
    `cb99c45d1`. An `unknown` there is not a shrug: it silently withholds the
    no-ID letter, the one answer that protects the owner, and the escalation a
    refusal is owed. So the patterns were widened, and these are the sentences
    that must land - with the two negatives beside them, because a `wants_id`
    that fires on a real deletion would refuse a request that was already
    honoured.
    """
    ordinary = {
        "they need my ID": "wants_id",
        "they want a photo of my passport": "wants_id",
        "send us a copy of your driver's licence": "wants_id",
        "send us a copy of your driver licence": "wants_id",
        "they refuse to delete it": "refused",
        "they said they cannot process my request": "refused",
        "we will not delete your data": "refused",
    }
    for said, want in ordinary.items():
        got = PR.classify_reply(said)["kind"]
        check(f"a person's own wording lands: {said!r} is {want!r}",
              got == want, f"-> {got}")
    check("a link is still a link, not an ID request",
          PR.classify_reply("Please click the link below to confirm your request")
          ["kind"] == "click_link", "")
    for said, want in (("your data has been deleted", "deleted"),
                       ("we received your request", "received"),
                       ("We have deleted all the personal information we held",
                        "deleted")):
        got = PR.classify_reply(said)["kind"]
        check(f"the widening did not swallow a real {want!r}: {said!r}",
              got == want, f"-> {got}")
    check("... and a message that says nothing about the request is still "
          "unknown", PR.classify_reply("We value your privacy.")["kind"] ==
          "unknown", PR.classify_reply("We value your privacy.")["kind"])


def t_the_wants_id_answer_refuses_and_gives_nothing_away():
    got = PR.classify_reply(SENTENCES["wants_id"])
    answer = got["answer"]
    check("a want-ID letter is written", len(answer) > 200, answer[:80])
    low = answer.lower()
    fields = [word for word in FORBIDDEN_FIELDS if word in low]
    demands = [word for word in FORBIDDEN_DEMANDS if word in low]
    check("the want-ID letter gives away no ID, street address or birthday",
          not fields, str(fields))
    check("... and demands nothing of the kind from the broker", not demands,
          str(demands))
    check("... and does not agree to send one",
          "do not agree to send one" in low
          and "i will send" not in low and "attached" not in low, answer[:200])
    check("... and it tells them to act on the details already provided",
          "details already provided" in low, "")
    check("... and asks which legal requirement they rely on",
          "specific legal requirement" in low, "")


def t_the_needs_more_answer_refuses_and_gives_nothing_away():
    answer = PR.classify_reply(SENTENCES["needs_more"])["answer"]
    low = answer.lower()
    fields = [word for word in FORBIDDEN_FIELDS if word in low]
    demands = [word for word in FORBIDDEN_DEMANDS if word in low]
    check("a want-more letter is written and refuses to add detail",
          len(answer) > 150 and "the details in my original request are the ones "
          "i am providing" in low, answer[:200])
    check("... and it gives away no ID, street address or birthday", not fields,
          str(fields))
    check("... and demands nothing of the kind from the broker", not demands,
          str(demands))
    check("... and it asks for the ONE further detail that is strictly necessary",
          "which single further detail is strictly necessary" in low, "")


def t_the_click_link_answer_never_implies_atlas_clicked_anything():
    got = PR.classify_reply(SENTENCES["click_link"])
    answer, means = got["answer"].lower(), got["means"].lower()
    check("the link letter exists", len(got["answer"]) > 120, got["answer"][:80])
    check("it says the links are not followed from here",
          "i do not follow links" in answer, got["answer"][:160])
    for phrase in ("i clicked", "we clicked", "has clicked", "i opened",
                   "we opened", "following the link", "i visited"):
        check(f"... and never says {phrase!r}", phrase not in answer,
              got["answer"][:160])
    check("the meaning says Atlas never clicks a link for the owner",
          "never clicks" in means, got["means"][:160])
    check("... and it hands the decision to the owner",
          "yourself" in means or "you decide" in means, got["means"][:160])


def t_only_a_refusal_escalates_and_then_it_names_the_regulator():
    clean()
    check("with no place set there is nobody to escalate to",
          PR.classify_reply(SENTENCES["refused"])["escalate"] is False
          and PR.classify_reply(SENTENCES["refused"])["regulator"] == {},
          str(PR.classify_reply(SENTENCES["refused"])["regulator"]))
    PR.set_place("california")
    refused = PR.classify_reply(SENTENCES["refused"])
    check("a refusal with a place set escalates", refused["escalate"] is True, "")
    check("... and names the California Privacy Protection Agency",
          refused["regulator"].get("name")
          == "the California Privacy Protection Agency",
          str(refused["regulator"]))
    check("... with the regulator's own route, copied not invented",
          "cppa.ca.gov/webapplications/complaint"
          in str(refused["regulator"].get("how")), str(refused["regulator"]))
    check("... and the other eight kinds do NOT escalate",
          [kind for kind, sentence in SENTENCES.items()
           if kind != "refused" and PR.classify_reply(sentence)["escalate"]]
          == [], "")
    check("a refusal under a place with no law behind it does not escalate "
          "either",
          PR.set_place("other") == {"ok": True, "place": "other"}
          and PR.classify_reply(SENTENCES["refused"])["escalate"] is False
          and PR.classify_reply(SENTENCES["refused"])["regulator"] == {}, "")


def t_the_letter_is_a_letter():
    got = PR.classify_reply(SENTENCES["wants_form"], name="Alex Owner",
                            broker="Acme Data", ref="req-1234abcd")
    answer = got["answer"]
    check("a letter is addressed to the broker's privacy contact",
          answer.startswith("To the privacy contact at Acme Data,"), answer[:80])
    check("... quotes the reference so the broker can match it",
          "req-1234abcd" in answer, "")
    check("... and is signed with the name it was given",
          answer.rstrip().endswith("Alex Owner"), answer[-60:])
    check("... and asks for no ID, address or birthday anywhere in it",
          not [w for w in FORBIDDEN_FIELDS if w in answer.lower()], "")
    check("a kind that needs no reply writes no letter",
          PR.classify_reply(SENTENCES["deleted"])["answer"] == ""
          and PR.classify_reply(SENTENCES["no_records"])["answer"] == ""
          and PR.classify_reply(SENTENCES["received"])["answer"] == "", "")


def t_an_empty_or_unreadable_reply_is_unknown_and_says_so():
    for text in ("", "   ", None, "We value your privacy."):
        got = PR.classify_reply(text)
        check(f"{text!r} reads as unknown rather than a guess",
              got["kind"] == "unknown" and got["answer"] == "", str(got))


# ---------------------------------------------------------------------------
#   5. The place: refused when nonsense, stored once, read back
# ---------------------------------------------------------------------------


def t_set_place_refuses_nonsense_and_place_reads_it_back():
    clean()
    check("no tracker exists before a place is set",
          not PR.tracker_path().is_file(), str(PR.tracker_path()))
    check("place() reads empty and creates nothing",
          PR.place() == "" and not PR.tracker_path().is_file(), "")
    for bad in ("", "atlantis", "mars", "california, usa", "the moon", None):
        check(f"set_place({bad!r}) is refused", _raises(ValueError, PR.set_place,
                                                       bad), "")
    check("... and refuses without creating the tracker",
          not PR.tracker_path().is_file(), str(PR.tracker_path()))
    check("a real place is stored",
          PR.set_place("california") == {"ok": True, "place": "california"},
          str(PR.set_place("california")))
    check("... and place() reads it back", PR.place() == "california",
          PR.place())
    check("... and it lives in the tracker's own settings table, not a new file",
          _tracker_holds("place", "california"),
          str(_settings_rows()))
    check("the plain-English name is accepted too",
          PR.set_place("United Kingdom") == {"ok": True, "place": "uk"}
          and PR.place() == "uk", PR.place())
    check("... and writing it again UPDATES the one row",
          PR.set_place("Brazil") == {"ok": True, "place": "brazil"}
          and len(_settings_rows()) == 1 and PR.place() == "brazil",
          str(_settings_rows()))
    check("the owner's profile file is NOT written by setting a place",
          not PR.profile_path().exists(), str(PR.profile_path()))


def t_a_stored_value_this_file_cannot_read_is_not_a_place():
    PR.set_place("eu")
    conn = sqlite3.connect(str(PR.tracker_path()))
    try:
        conn.execute("UPDATE settings SET value = 'atlantis' WHERE key = 'place'")
        conn.commit()
    finally:
        conn.close()
    check("a hand-edited place reads as none, so no law is quoted by accident",
          PR.place() == "", PR.place())


def t_a_tracker_from_before_the_settings_table_reads_no_place():
    clean()
    PR.tracker_path().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(PR.tracker_path()))
    try:
        conn.execute("CREATE TABLE brokers (broker_id TEXT PRIMARY KEY, "
                     "name TEXT NOT NULL)")
        conn.commit()
    finally:
        conn.close()
    check("an older tracker with no settings table reads no place and raises "
          "nothing", PR.place() == "", PR.place())


# ---------------------------------------------------------------------------
#   6. The twin, the base and the rule that carries it
# ---------------------------------------------------------------------------


def t_the_twin_is_byte_identical():
    for name in ("jarvis_privacy_removal.py", "privacy_broker_registry.json"):
        ours, theirs = HERE / name, ROOT / "jarvis-backend" / name
        check(f"jarvis-backend/{name} is this repository's bytes",
              theirs.is_file() and sha256(ours) == sha256(theirs),
              f"{sha256(ours)[:16]} vs "
              f"{sha256(theirs)[:16] if theirs.is_file() else 'absent'}")
    check("the module is the same module the other suites import",
          PR.__file__ and Path(PR.__file__).resolve() ==
          (HERE / "jarvis_privacy_removal.py").resolve(), str(PR.__file__))


def t_the_registry_is_in_the_base_s_own_rule():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import gen_base_from_backend as G
    finally:
        sys.path.remove(str(ROOT / "tools"))
    beside = [name for name, _where, _why in G.BESIDE]
    check("the re-take rule carries the registry, so a deploy copies it",
          "privacy_broker_registry.json" in beside, str(beside))
    entry = next(row for row in G.BESIDE
                 if row[0] == "privacy_broker_registry.json")
    check("... from this repository's own copy, never from a live folder",
          entry[1] == "{repo}/backend/privacy_broker_registry.json", str(entry))
    plan, problems = G.planned(ROOT / "jarvis-backend", ROOT)
    check("the rule can produce it from the base's own folder with no problem",
          plan.get("privacy_broker_registry.json") ==
          G.read_text(HERE / "privacy_broker_registry.json")
          and all("privacy_broker_registry.json" not in problem
                  for problem in problems),
          str([p for p in problems if "privacy_broker_registry" in p]))
    check("... so the only copy the base's rule reads is this repository's",
          all("{source}" not in where for name, where, _why in G.BESIDE
              if name == "privacy_broker_registry.json"), "")


# ---------------------------------------------------------------------------
#   helpers
# ---------------------------------------------------------------------------


def _raises(exc, fn, *args):
    try:
        fn(*args)
    except exc:
        return True
    except Exception:                                   # noqa: BLE001
        return False
    return False


def _settings_rows() -> list:
    if not PR.tracker_path().is_file():
        return []
    conn = sqlite3.connect(str(PR.tracker_path()))
    try:
        return [tuple(row) for row in
                conn.execute("SELECT key, value FROM settings")]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def _tracker_holds(key: str, value: str) -> bool:
    return (key, value) in _settings_rows()


def t_the_suite_reads_its_own_temp_folder():
    check("every path this suite writes is under its temporary folder",
          str(TMP) in str(PR.config_dir()) and str(PR.tracker_path()).startswith(
              str(TMP)), f"{TMP} / {PR.config_dir()}")
    check("... and the module is the repository's copy, not the live backend's",
          Path(PR.__file__).resolve().parent == HERE, str(PR.__file__))


# ---------------------------------------------------------------------------
#   The runner
# ---------------------------------------------------------------------------


def main():
    for fn in (t_the_suite_reads_its_own_temp_folder,
               t_the_registry_is_beside_the_module_and_is_the_tool_s_shape,
               t_the_whole_file_is_vendored_not_a_sample,
               t_broker_count_reports_the_measured_numbers,
               t_a_missing_registry_answers_with_zeros_rather_than_raising,
               t_a_company_in_two_states_is_one_supplier_row,
               t_a_hand_edited_loop_still_writes_one_row,
               t_the_dedupe_is_what_the_check_measures,
               t_an_import_writes_the_company_once_and_a_second_import_updates_it,
               t_every_place_has_a_law_a_quote_and_a_regulator,
               t_each_quote_names_its_own_instrument,
               t_the_legal_wording_is_pinned,
               t_the_nine_kinds_are_the_documented_ones,
               t_one_sentence_per_kind_classifies_as_that_kind,
               t_the_scanner_s_three_kinds_still_move_a_row_and_the_nine_do_not,
               t_ordinary_phrasings_land_and_two_negatives_stay_put,
               t_the_wants_id_answer_refuses_and_gives_nothing_away,
               t_the_needs_more_answer_refuses_and_gives_nothing_away,
               t_the_click_link_answer_never_implies_atlas_clicked_anything,
               t_only_a_refusal_escalates_and_then_it_names_the_regulator,
               t_the_letter_is_a_letter,
               t_an_empty_or_unreadable_reply_is_unknown_and_says_so,
               t_set_place_refuses_nonsense_and_place_reads_it_back,
               t_a_stored_value_this_file_cannot_read_is_not_a_place,
               t_a_tracker_from_before_the_settings_table_reads_no_place,
               t_the_twin_is_byte_identical,
               t_the_registry_is_in_the_base_s_own_rule):
        try:
            fn()
        except Exception:                               # noqa: BLE001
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
