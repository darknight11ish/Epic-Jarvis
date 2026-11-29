"""The owner's tool questions are answered from the REGISTRY, not a word table.

Three measured failures on the owner's live PC (2026-11-28/29, base
`527f71479`), plus the ruling that names this work, are pinned here:

  A. RULING Q2 (verbatim): "replace the 2-entry `_TOOL_SWITCH_WORDS` dict with a
     registry-derived lookup covering every switchable tool. Derive accepted
     phrases from each switchable tool's canonical name, display title, and
     aliases in the asks-first/tool registry, and add a unit test asserting
     every switchable tool resolves to `request_tool_enable` /
     `request_tool_disable` (and returns 'already on' / 'already off' cleanly
     when no change is needed)."
     On origin/main the answer-states map held THREE tools. It is derived from
     `jarvis_settings_registry.tool_targets()` for every one now, the three
     measured sentences keep their pinned words, and this suite drives EVERY
     tool through the real run lane with the route stubbed, so the call it makes
     is `request_tool_enable` / `handle_tools` with that tool and that state.

  B. TOOL-TOPIC LISTING (measured live 20:12-20:18 PT):
       "what tools are there around notes"   -> origin/main: model (26.35 s),
                                                "There's one main tool: notes_search"
       "what tools do you have for notes"    -> origin/main: tools_inventory
                                                (all 90 tools, not the 4 in Notes)
       "what tools do you have for email"    -> origin/main: tools_inventory
       "what tools do you have for data removal" -> origin/main: tools_inventory
       "what tools are there around my phone" -> origin/main: model (31.82 s)
       "list the tools for notes"            -> origin/main: None
       "difference between your notes tools and your file tools"
                                             -> origin/main: capability_answer
                                                ['notes-write', 'file-from-pc']
       "tell me more about the notes ones"   -> origin/main: None
     All of them answer from the same tool registry partition now - and the
     data-removal topic says honestly that it is NOT a tool group (it is chat
     actions and cards) instead of printing 90 tools.

  C. "find my name online and get it removed" (the owner's relayed sentence):
     origin/main: capability_answer ['history-search', 'phone-apps'] - two
     unrelated catalogue rows - and each half alone went to the model.
     Now: one deterministic, READ-ONLY answer built from the removal engine's
     own state (broker counts and the 20-per-card / 250-a-day caps are read from
     it, never typed).

  C2. THE COMPOUND DEFECT behind C: `_cap_multi_question`'s fuzzy
     `_cap_part_row` fallback accepted a SINGLE shared word, and that is how a
     two-clause sentence came back with two unrelated rows. The rule is now two
     of the row's own name words (the bar "search old chats" -> history-search
     and "read my email" -> email-read both clear), so a real two-part question
     still joins its rows and a weak one-word overlap is dropped instead of
     printed. Three measured pairs are pinned here as GONE, the coherent join is
     pinned as STILL WORKING, and every single-row capability answer is pinned
     as unchanged.

Nothing here changes a setting, sends, removes or raises a card: every route
call is stubbed, every removal action is stubbed to fail if called, and the
permission assertions are on the intents' read-only sets.

    python3 test_tool_routing_registry.py
"""
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
sys.path.append(str(HERE / "rebuilt"))

import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_agent as AG  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


# ---------------------------------------------------------------------------
#   A scripted tool inventory, so the answers do not depend on this PC's
#   settings file (the suite seam every tool-list answer already shares).
# ---------------------------------------------------------------------------
def _all_tool_names():
    names = list(AG.CORE_TOOLS)
    for _group, _what, members in AG.TOOL_GROUPS:
        for name in members:
            if name not in names:
                names.append(str(name))
    for name in AG.TOOLS if isinstance(getattr(AG, "TOOLS", None), dict) else ():
        if name not in names:
            names.append(str(name))
    return names


_ALL = _all_tool_names()
# A realistic split: the notes search tool on (the measured live state), a few
# others on, the rest off - enough for the count lines and the on/off marks.
_ON = [n for n in _ALL if n in ("notes_search", "calendar_read", "email_check")]
Q._MEASURED_FIXTURE = {"tools": {"registered": len(_ALL), "enabled": len(_ON),
                                 "all_names": list(_ALL),
                                 "enabled_names": list(_ON)}}


class RouteStub:
    """The asks-first route, recorded instead of called.

    Patches BOTH names the tool-switch lanes reach the route through:
    `request_tool_enable` (the `tool_switch_offer` lane) and `handle_tools`
    (the registry's `set_reading_tool`, which the `settings_tool` lane uses).
    Returns the one "nothing changed" answer, so the lanes say their
    already-on / already-off words and nothing pretends a card was raised.
    """

    def __init__(self):
        self.calls = []

    def __enter__(self):
        self._saved = (getattr(AF, "request_tool_enable", None),
                       getattr(AF, "handle_tools", None),
                       getattr(AF, "tools_status", None))
        AF.request_tool_enable = self._enable
        AF.handle_tools = self._handle
        AF.tools_status = self._status
        return self

    def __exit__(self, *exc):
        (AF.request_tool_enable, AF.handle_tools, AF.tools_status) = self._saved
        return False

    def _enable(self, body, peer=None, local=None):
        self.calls.append(dict(body or {}))
        return 200, {"ok": True, "changed": False,
                     "message": "The AI model is already offered this tool."
                     if (body or {}).get("enabled")
                     else "The AI model is not offered this tool."}

    def _handle(self, body, peer=None, local=None):
        return self._enable(body, peer, local)

    def _status(self, here=False):
        return {"items": [{"id": n, "waiting": False, "last": {}}
                          for n in R.tool_targets()]}


# ---------------------------------------------------------------------------
#   A. ruling Q2: one registry-derived lookup, every switchable tool
# ---------------------------------------------------------------------------
def t_the_answer_states_are_derived_for_every_switchable_tool():
    targets = R.tool_targets()
    check("the settings registry really holds the switchable tools",
          len(targets) >= 80, f"{len(targets)} tools")
    keys = ("missing", "fallback", "waiting", "already_on", "pc_only",
            "raised_tail", "refusal_tail")
    outcomes = {"denied", "timed_out", "refused", "withdrawn", "failed"}
    for tool in targets:
        check(f"the switch lane knows every switchable tool: {tool}",
              Q._tool_switch_known(tool))
        words = Q._tool_switch_words(tool)
        missing = [k for k in keys if not str(words.get(k) or "").strip()]
        check(f"... {tool} has every honest answer state", not missing,
              f"missing {missing}")
        check(f"... {tool} answers all five no-yes outcomes",
              outcomes <= set((words.get("no_yes") or {})),
              sorted((words.get("no_yes") or {})))
    # The three MEASURED sentences keep their pinned words - the derivation did
    # not flatten the wording the owner's transcripts pinned.
    check("the three measured tools keep explicit wording",
          set(Q._TOOL_SWITCH_EXPLICIT) == {"github_create_repo",
                                           "control_phone", "notes_search"},
          sorted(Q._TOOL_SWITCH_EXPLICIT))
    check("notes search keeps its measured already-on sentence",
          Q._tool_switch_words("notes_search")["already_on"]
          == "Notes search is offered to me now, so I can search your notes.")
    check("phone control keeps its measured already-on sentence",
          Q._tool_switch_words("control_phone")["already_on"]
          == "Phone control is offered to me now, so I can tap and type on your "
             "phone.")
    # A tool that is NOT one of the three is answered from the registry's own
    # label, not from a typed sentence.
    words = Q._tool_switch_words("github_ci_status")
    label = Q._tool_switch_label("github_ci_status")
    check("a non-measured tool's sentence names the registry's own label",
          label == "github ci status"
          and label in words["already_on"].lower(), 
          f"{label!r} / {words['already_on']!r}")
    check("... and its missing/off sentence names it too",
          label in words["missing"].lower()
          and label in words["pc_only"].lower())


def t_every_switchable_tool_resolves_to_the_route():
    """Every tool's on/off sentence reaches the one switch route, either lane."""
    with RouteStub() as route:
        for tool, names in R.tool_targets().items():
            alias = str(names[0])
            for wanted in (True, False):
                sentence = ("turn on " if wanted else "turn off ") + alias
                intent = Q.match(sentence, 1000.0)
                name = getattr(intent, "name", None)
                check(f"{sentence!r} resolves ({tool})",
                      name in ("settings_tool", "tool_switch_offer")
                      and str((intent.f or {}).get("tool")) == tool
                      and bool((intent.f or {}).get("on")) is wanted,
                      f"{name!r} {getattr(intent, 'f', None)!r}")
                before = len(route.calls)
                got = Q.answer(sentence, sched=_Sched())
                check(f"... and it really calls the route for {tool} "
                      f"({'on' if wanted else 'off'})",
                      len(route.calls) == before + 1
                      and route.calls[-1].get("tool") == tool
                      and bool(route.calls[-1].get("enabled")) is wanted,
                      f"{route.calls[before:]!r}")
                check(f"... and its answer is the route's own words, not a "
                      f"card claim ({tool}, {'on' if wanted else 'off'})",
                      "already offered" in str(got.reply).lower()
                      or "not offered" in str(got.reply).lower(),
                      str(getattr(got, "reply", ""))[:160])


def t_the_natural_sentence_is_derived_from_the_registry():
    """The owner's words, resolved by the registry - and only those words."""
    cases = (
        ("turn on the github ci status", "github_ci_status", True),
        ("turn off the github create repo", "github_create_repo", False),
        ("disable the github ci status", "github_ci_status", False),
    )
    for sentence, tool, wanted in cases:
        intent = Q.match(sentence, 1000.0)
        check(f"{sentence!r} reaches that tool's switch lane",
              getattr(intent, "name", None) == "tool_switch_offer"
              and str((intent.f or {}).get("tool")) == tool
              and bool((intent.f or {}).get("on")) is wanted,
              f"{getattr(intent, 'name', None)!r} {getattr(intent, 'f', None)!r}")
    # The deliberate exclusions: a BARE one-word name already has a designed
    # answer (measured on origin/main), so it must not be re-read as a tool
    # switch. Each of these is pinned by its own suite too.
    for sentence, owner in (
            ("turn on the calendar", "feature_switch_refused"),
            ("turn off the timer", "timer_cancel"),
            ("turn on the kitchen light", "honest_chat"),
            ("turn on the calculator", "feature_switch_refused")):
        intent = Q.match(sentence, 1000.0)
        check(f"the designed answer keeps {sentence!r}",
              getattr(intent, "name", None) == owner,
              f"{getattr(intent, 'name', None)!r} != {owner!r}")


# ---------------------------------------------------------------------------
#   B. the owner's natural tool-topic phrasings
# ---------------------------------------------------------------------------
TOPIC_CASES = (
    ("which tools work on notes", "tools_in_category", ["Notes"]),
    ("what note tools are there", "tools_in_category", ["Notes"]),
    ("what tools are there around notes", "tools_in_category", ["Notes"]),
    ("what tools do you have for notes", "tools_in_category", ["Notes"]),
    ("list the tools for notes", "tools_in_category", ["Notes"]),
    ("what tools do you have for email", "tools_in_category", ["Email"]),
    ("what tools are there around my phone", "tools_in_category",
     ["Phone and messages", "Controlling your PC and phone"]),
    ("what tools do you have for data removal", "tools_privacy_topic", []),
    ("what is the difference between your notes tools and your file tools",
     "tools_compare", ["Notes", "Files and documents"]),
)


def t_the_measured_topic_sentences_reach_the_group_answer():
    for sentence, expected, areas in TOPIC_CASES:
        intent = Q.match(sentence, 1000.0)
        name = getattr(intent, "name", None)
        check(f"{sentence!r} -> {expected}", name == expected,
              f"{name!r}")
        got = (list((intent.f or {}).get("areas") or [])
               + list((intent.f or {}).get("areas_a") or [])
               + list((intent.f or {}).get("areas_b") or []))
        check(f"... naming the right group(s): {sentence!r}",
              set(areas) <= set(got), f"{got!r}")
    detail = Q.match("tell me more about the notes ones", 1000.0)
    check("'tell me more about the notes ones' re-answers the notes group",
          getattr(detail, "name", None) == "tools_in_category"
          and (detail.f or {}).get("detail") is True
          and (detail.f or {}).get("areas") == ["Notes"],
          f"{getattr(detail, 'name', None)!r} {getattr(detail, 'f', None)!r}")


def _row_names(areas):
    names = Q._inventory_names(Q._MEASURED_FIXTURE["tools"])
    return Q._category_names(Q._tool_area_rows(names), areas)


def t_the_group_answers_name_the_registrys_own_tools():
    notes = _row_names(["Notes"])
    check("the fixture really has notes tools", len(notes) >= 2, notes)
    got = Q._run_tools_in_category(
        Q.Intent("tools_in_category", {"areas": ["Notes"], "words": "notes"}))
    reply = str(got.reply)
    check("the notes answer counts the group, not the whole build",
          f"{len(notes)} tools in Notes" in reply, reply[:200])
    for name in notes:
        check(f"... and lists {name}", Q._tool_label(name) in reply)
    phone = _row_names(["Phone and messages", "Controlling your PC and phone"])
    got = Q._run_tools_in_category(
        Q.Intent("tools_in_category",
                 {"areas": ["Phone and messages",
                            "Controlling your PC and phone"], "words": "phone"}))
    reply = str(got.reply)
    check("the phone answer covers BOTH phone groups",
          f"{len(phone)} tools in these groups" in reply, reply[:200])
    compare = Q._run_tools_compare(
        Q.Intent("tools_compare",
                 {"areas_a": ["Notes"], "areas_b": ["Files and documents"],
                  "words_a": "notes", "words_b": "file"}))
    reply = str(compare.reply)
    check("the compare answer counts both groups", "Notes has" in reply
          and "Files and documents has" in reply, reply[:220])
    check("... and says what each group is for",
          "own notes in Obsidian" in reply
          and "files in the folders you listed" in reply, reply[:220])
    detail = Q._run_tools_in_category(
        Q.Intent("tools_in_category",
                 {"areas": ["Notes"], "words": "notes", "detail": True}))
    check("the 'tell me more' answer lists the group and its purpose",
          all(Q._tool_label(n) in str(detail.reply) for n in notes)
          and "own notes in Obsidian" in str(detail.reply), str(detail.reply)[:220])


def t_the_data_removal_topic_says_the_honest_thing():
    got = Q._run_tools_privacy_topic(Q.Intent("tools_privacy_topic"))
    reply = str(got.reply)
    check("it says there is no privacy TOOL GROUP", "no privacy TOOL GROUP" in reply,
          reply[:200])
    check("it names the real actions and does not invent a tool",
          "send my removal emails" in reply and "show my removal status" in reply,
          reply[:200])
    try:
        import jarvis_privacy_removal as PR
        counts = PR.broker_count()
        batch, daily = int(PR.BATCH_CAP), int(PR.DAILY_CAP)
    except Exception:                       # noqa: BLE001 - reported below
        counts, batch, daily = {"total": 0}, 20, 250
    check("the caps are the module's own, not typed here",
          f"{batch} brokers per approval card" in reply
          and f"{daily} emails a day" in reply, reply[:260])
    if counts.get("total"):
        check("the count is the vendored registry's own",
              f"{int(counts['total'])} broker companies" in reply, reply[:260])
    check("it never claims anything was removed",
          "Nothing was removed and nothing was sent" in reply, reply[:260])


def t_every_area_has_a_plain_line():
    names = Q._inventory_names(Q._MEASURED_FIXTURE["tools"])
    areas = [area for area, _names in Q._tool_area_rows(names)]
    missing = [a for a in areas if a not in Q._TOOL_AREA_BLURB]
    check("every tool area has a one-line purpose for compare/detail",
          not missing, f"missing {missing}")


# ---------------------------------------------------------------------------
#   C. the name-removal sentence, and the negative controls around it
# ---------------------------------------------------------------------------
REMOVAL_CASES = (
    "Can you search for my name on the internet and request to remove it for me?",
    "search for my name on the internet",
    "request to remove my name from the internet",
    "remove my name from the internet",
    "get my personal info off the web",
    "find where my name is posted and remove it",
)


def t_the_name_removal_sentence_gets_one_honest_answer():
    for sentence in REMOVAL_CASES:
        intent = Q.match(sentence, 1000.0)
        check(f"{sentence!r} -> removal_name_help",
              getattr(intent, "name", None) == "removal_name_help",
              f"{getattr(intent, 'name', None)!r}")


def t_the_removal_answer_is_read_only_and_claims_nothing():
    import jarvis_privacy_removal as PR
    sent = []
    saved = (PR.send_optout_batch, PR.sync_directory, PR.check_replies)
    PR.send_optout_batch = lambda *a, **k: sent.append("send")
    PR.sync_directory = lambda *a, **k: sent.append("sync")
    PR.check_replies = lambda *a, **k: sent.append("replies")
    try:
        got = Q._run_removal_name_help({})
    finally:
        (PR.send_optout_batch, PR.sync_directory, PR.check_replies) = saved
    reply = str(got.reply)
    check("the answer sends, syncs and scans nothing", not sent, sent)
    check("it separates searching (read) from asking brokers (carded)",
          "web search for your name is read-only" in reply
          and "per approval card" in reply, reply[:260])
    check("it says plainly that nothing was removed or sent",
          "Nothing has been removed and nothing was sent" in reply, reply[:260])
    check("it never says a card was raised", "I've raised" not in reply
          and "card is waiting" not in reply, reply[:260])
    check("it is in the read-only intents", "removal_name_help" in Q.READ_ONLY_INTENTS)
    check("... and a private chat answers it from this PC",
          "removal_name_help" in Q._PRIVATE_DETERMINISTIC_READS)
    check("the tool-topic reads are read-only too",
          {"tools_compare", "tools_privacy_topic"} <= set(Q.READ_ONLY_INTENTS))


def t_the_neighbours_keep_their_owners():
    cases = (
        ("remove my personal data from data brokers", "privacy_status"),
        ("what data brokers have my info", "privacy_status"),
        ("show my removal status", "privacy_status"),
        ("send my removal emails", "privacy_send_optout_batch"),
        ("remove my personal data from data brokers and send my removal emails",
         None),
        ("what tools do you have", "tools_inventory"),
        ("which tools are switched off", "tools_switched_off"),
        ("what groups of tools do you have", "tools_categories"),
        # An UNKNOWN topic still reaches the bare inventory exactly as it did on
        # origin/main - the new grammar claims only the registry's own topic
        # words, so it cannot turn an arbitrary "for <words>" into a group.
        ("what tools do you have for the record check", "tools_inventory"),
        ("turn on web search", "settings_bool"),
        ("turn on the notes tool", "settings_tool"),
    )
    for sentence, expected in cases:
        intent = Q.match(sentence, 1000.0)
        name = getattr(intent, "name", None)
        check(f"the neighbour keeps its owner: {sentence!r}",
              name == expected, f"{name!r} != {expected!r}")
    intent = Q.match("search the web for my name", 1000.0)
    check("a general web search is not the removal answer",
          getattr(intent, "name", None) != "removal_name_help",
          f"{getattr(intent, 'name', None)!r}")


# ---------------------------------------------------------------------------
#   C2. the compound capability lane no longer piles unrelated rows
# ---------------------------------------------------------------------------
def t_the_measured_compound_rows_are_gone():
    """On origin/main each of these was capability_answer with TWO ids."""
    checks = (
        ("Can you search for my name on the internet and request to remove it "
         "for me?", {"history-search", "phone-apps"}),
        ("can you request permission to control my home lights and put the card "
         "up", {"computer-control", "second-card"}),
        ("what is the difference between your notes tools and your file tools",
         {"notes-write", "file-from-pc"}),
    )
    for sentence, gone in checks:
        intent = Q.match(sentence, 1000.0)
        ids = set([])
        if getattr(intent, "name", None) == "capability_answer":
            f = intent.f or {}
            if f.get("id"):
                ids.add(str(f["id"]))
            ids.update(str(x) for x in (f.get("ids") or ()))
        check(f"the two unrelated rows are gone: {sentence[:60]!r}",
              not (gone <= ids), f"{getattr(intent, 'name', None)!r} {ids!r}")
    # ... and the feature itself still works: two REAL named halves still join.
    intent = Q.match("can you search old chats and read my email?", 1000.0)
    ids = list((intent.f or {}).get("ids") or ()) if intent is not None else []
    check("a genuinely two-part capability question still joins its rows",
          getattr(intent, "name", None) == "capability_answer"
          and {"history-search", "email-read"} <= set(ids), ids)
    joined = Q._run_capability_answer({"ids": ids, "ask": False})
    words = str(getattr(joined, "reply", ""))
    check("... and the joined answer is newline-separated",
          "\n" in words and "chat" in words.lower() and "email" in words.lower(),
          words[:200])


def t_the_single_row_capability_answers_are_untouched():
    cases = (
        ("can you check for tool updates", "tool-updates"),
        ("Can you send a file for me to my PC?", "document-from-phone"),
        ("Can I upload documents from my phone app and have you process them?",
         "document-from-phone"),
        ("Can you read my phone notifications?", "phone-notifications"),
    )
    for sentence, row_id in cases:
        intent = Q.match(sentence, 1000.0)
        check(f"single-row answer untouched: {sentence!r}",
              getattr(intent, "name", None) == "capability_answer"
              and str((intent.f or {}).get("id")) == row_id,
              f"{getattr(intent, 'name', None)!r} "
              f"{getattr(intent, 'f', None)!r}")


# ---------------------------------------------------------------------------
class _Sched:
    """The scheduler stub the capability suite already uses (nothing is read)."""

    def listed(self):
        return []

    def mark_command(self, text):
        pass

    def forget_set(self, conversation):
        pass

    def note_set(self, *args, **kwargs):
        pass

    def add_todo(self, text, source="quick", list_name=None):
        return {"id": "made-up", "text": text, "already": False}


# ---------------------------------------------------------------------------
#   D. the owner's natural TOOL questions, round 2 (measured live 2026-11-29,
#      01:00-01:14 PT on main d48754faa) - every one went to the model, to a
#      lane that answered a different question, or answered a false state.
# ---------------------------------------------------------------------------
ROUND2_CASES = (
    ("which tools are switched on", "tools_switched_on", {}),
    ("which tools are open right now", "tools_switched_on", {}),
    ("is phone control on", "tool_switch_state", {"tool": "control_phone"}),
    ("is the notes search tool on", "tool_switch_state", {"tool": "notes_search"}),
    ("how many tools are waiting for my yes", "tools_waiting_count", {}),
    ("which tool can add a reminder", "tool_can_do", {"tool": "set_reminder"}),
    ("is there a tool that can check my email", "tool_can_do",
     {"tool": "email_check"}),
    ("which tool sends email", "tool_can_do", {"tool": "send_email"}),
    ("which tool searches my notes", "tool_can_do", {"tool": "notes_search"}),
    ("which of your tools should I use to search my notes", "tool_can_do",
     {"tool": "notes_search"}),
    ("what tool reads my files", "tool_can_do", {"tool": "file_read"}),
    ("how do I use the notes tools", "tool_how_use", {"tool": "notes_search"}),
    ("what can the tool updates check do", "feature_explain",
     {"id": "tool-updates"}),
    ("what note organization tools does atlas have", "tools_in_category",
     {"areas": ["Notes"]}),
    ("can you read my notes out loud", "notes_read_aloud_help", {}),
    ("can you comprehend my notes and answer questions about what is in them",
     "notes_comprehension_help", {}),
    ("which settings can you change", "changeable_overview", {}),
    ("is the wake phrase hey atlas", "wake_phrase_state", {}),
    ("can you request permission to control my home lights and put the card up",
     "home_lights_help", {}),
)


def t_the_round_two_natural_tool_questions_are_claimed():
    for sentence, expected, fields in ROUND2_CASES:
        intent = Q.match(sentence, 1000.0)
        name = getattr(intent, "name", None)
        check(f"{sentence[:58]!r} -> {expected}", name == expected, f"{name!r}")
        for key, want in fields.items():
            got = (intent.f or {}).get(key) if intent is not None else None
            check(f"... and names the right {key}: {sentence[:40]!r}",
                  got == want, f"{got!r} != {want!r}")


def t_the_round_two_neighbours_keep_their_owners():
    """Every sentence that already had a working owner is untouched."""
    cases = (
        # the real note read/list lane - the first draft of the comprehension
        # shape stole these, and that is exactly what the check keeps fixed
        ("read my notes", "note_read"),
        ("can you read my notes", "note_read"),
        # the older settings/tool state answers
        ("is web search on", "tool_switch_state"),
        ("which tools are on", "tool_switches_on_off"),
        ("which tools are switched off", "tools_switched_off"),
        ("what settings do you have", "settings_help"),
        ("what can the files tools do", "tools_in_category"),
        ("tell me more about the notes ones", "tools_in_category"),
        ("tell me about the notes tool", "tool_profile"),
        ("what tools do you have", "tools_inventory"),
        ("which settings can you change", "changeable_overview"),
        # The GitHub self-answer keeps its own question: the round-2 topic
        # grammar briefly took it (measured 2026-11-29, both phrase suites).
        ("what github tools do you have", "github_self"),
        ("which github tools do you have", "tools_in_category"),
        # The GitHub self-answer's state question: the derived state lane
        # briefly took it as the github_tools_group switch (measured by
        # test_github_tools_by_chat on the pushed tip).
        ("are the github tools on", "github_self"),
        # The self-knowledge lights rule keeps its own sentence: the round-2
        # home-lights shape briefly took it (measured by test_self_knowledge).
        # The pair rule answers it as `pair_answer` with pair=lights_home_tool.
        ("does lights without a card need the home tool", "pair_answer"),
    )
    for sentence, expected in cases:
        intent = Q.match(sentence, 1000.0)
        name = getattr(intent, "name", None)
        check(f"still keeps its owner: {sentence!r}", name == expected,
              f"{name!r} != {expected!r}")
    intent = Q.match("I added a tool to my shopping list", 1000.0)
    check("'I added a tool to my shopping list' is not a tool-registry answer",
          getattr(intent, "name", None) not in {
              "tool_can_do", "tool_how_use", "tools_switched_on",
              "tools_waiting_count"},
          f"{getattr(intent, 'name', None)!r}")


def t_the_round_two_answers_carry_the_real_state():
    # The ON complement lists the enabled tools from the SAME inventory fixture
    # the suite already sets, and never the 90-tool count.
    inv = Q._MEASURED_FIXTURE["tools"]
    names, enabled = inv["all_names"], inv["enabled_names"]
    got = Q._run_tools_switched_on(Q.Intent("tools_switched_on"))
    reply = str(got.reply)
    check("the ON complement counts the enabled tools",
          f"{len(enabled)} of my {len(names)} built-in tools are switched on"
          in reply, reply[:200])
    for name in enabled:
        check(f"... and lists the enabled {name}", Q._tool_label(name) in reply)
    # The state answer has ONE article, not the measured "The the notes tool".
    state = Q._run_tool_switch_state({"tool": "notes_search"})
    check("the tool-state sentence has no doubled article",
          "The the " not in str(state.reply)
          and "notes search tool's switch" in str(state.reply), state.reply[:160])
    # The dossier answer names the real tool and carries its live switch state.
    can = Q._run_tool_can_do({"tool": "set_reminder", "task": "add a reminder"})
    check("which-tool names the dossier's own tool",
          "set reminder" in str(can.reply).lower()
          and "Set a reminder or an alarm" in str(can.reply), str(can.reply)[:200])
    check("... and says the switch state or that it cannot read it",
          "switched ON" in str(can.reply) or "switched OFF" in str(can.reply)
          or "cannot read whether its switch" in str(can.reply), str(can.reply)[:220])
    # The honest no-tool answer for a task nothing names.
    none = Q._run_tool_can_do({"tool": "", "task": "order pizza"})
    check("a task no tool names is answered honestly",
          "do not have one built-in tool" in str(none.reply), str(none.reply)[:180])
    # The two notes answers.
    aloud = Q._run_notes_read_aloud(Q.Intent("notes_read_aloud_help"))
    check("the read-aloud answer is the read-aloud truth",
          ("read replies out loud" in str(aloud.reply).lower()
           or "cannot read whether read-aloud" in str(aloud.reply).lower())
          and "one note at a time" in str(aloud.reply), str(aloud.reply)[:220])
    comp = Q._run_notes_comprehension(Q.Intent("notes_comprehension_help"))
    check("the notes comprehension answer states the real limit",
          "search your notes by words" in str(comp.reply)
          and "no whole-notebook summariser" in str(comp.reply),
          str(comp.reply)[:260])
    # The wake phrase comes from the settings file, never the model.
    wake = Q._run_wake_phrase_state({"phrase": "hey atlas"})
    check("the wake answer reads [voice] wake_phrase",
          "[voice] wake_phrase" in str(wake.reply)
          and ("Your wake word is" in str(wake.reply)
               or "cannot read your wake word" in str(wake.reply)),
          str(wake.reply)[:220])
    # The Home Assistant answer never denies that cards exist.
    home = Q._run_home_lights_help({})
    low = str(home.reply).lower()
    check("the home-lights answer never denies cards exist",
          "can put cards up" in low and "do not have" not in low, str(home.reply)[:200])
    # The pending count is a READ of the real queue (no gate in a suite: it says
    # so rather than inventing a number).
    waiting = Q._run_tools_waiting_count(Q.Intent("tools_waiting_count"))
    check("the waiting count reads the queue or says it cannot",
          ("approval" in str(waiting.reply).lower())
          and ("Nothing was approved" in str(waiting.reply)
               or "approval queue" in str(waiting.reply)), str(waiting.reply)[:220])


def t_the_round_two_intents_are_read_only():
    new = {"tools_switched_on", "tools_waiting_count", "tool_can_do",
           "tool_how_use", "notes_comprehension_help", "notes_read_aloud_help",
           "wake_phrase_state", "home_lights_help"}
    missing = sorted(new - set(Q.READ_ONLY_INTENTS))
    check("every round-2 answer is a read-only intent", not missing, missing)


if __name__ == "__main__":
    for fn in (t_the_answer_states_are_derived_for_every_switchable_tool,
               t_every_switchable_tool_resolves_to_the_route,
               t_the_natural_sentence_is_derived_from_the_registry,
               t_the_measured_topic_sentences_reach_the_group_answer,
               t_the_group_answers_name_the_registrys_own_tools,
               t_the_data_removal_topic_says_the_honest_thing,
               t_every_area_has_a_plain_line,
               t_the_name_removal_sentence_gets_one_honest_answer,
               t_the_removal_answer_is_read_only_and_claims_nothing,
               t_the_neighbours_keep_their_owners,
               t_the_measured_compound_rows_are_gone,
               t_the_single_row_capability_answers_are_untouched,
               t_the_round_two_natural_tool_questions_are_claimed,
               t_the_round_two_neighbours_keep_their_owners,
               t_the_round_two_answers_carry_the_real_state,
               t_the_round_two_intents_are_read_only):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
