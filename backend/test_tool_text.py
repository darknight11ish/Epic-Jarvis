"""The tool descriptions the 8B model reads: short, and kept short.

Every enabled tool's description is sent to the model on every round, and
on the 8 GB card the model's whole working memory is about 8,000 tokens of
real room (docs/MODEL-TOPOLOGY.md). The research (docs/RESEARCH-2026-09-24.md
§6, recommendation 5) measured the sixteen tools at about 3,000 tokens -
browser_control alone about 850 - and recommended trimming them, plus one
"use this, not that" line for each pair the model confuses, before building
anything that hides tools. This suite pins the result so it cannot quietly
grow back, and checks a "use that" line never points at a tool the turn
does not have.

Measured with jarvis_agent.estimate_tokens (3 characters a token, on the
pessimistic side), the same count the chat loop budgets with:
    before 3,006 tokens for the sixteen tools (browser_control 850)
    after  2,524 (browser_control 545), the "use that" lines included

    python3 test_tool_text.py
"""
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_agent as AG  # noqa: E402
from test_agent import NoRealIO, scripted_stream  # noqa: E402

FAILED, PASSED = [], []

#: The sixteen tools the trim was measured on, and their budget. A tool added
#: later is held to PER_TOOL instead, so a new tool does not have to squeeze
#: these; raising a number here is a decision - write down why beside it.
MEASURED = ("calculator", "memory_search", "file_read", "shell_exec", "control_computer",
            "control_phone", "browser_control", "github_search", "calendar_read",
            "email_check", "notes_search", "home_read", "home_control",
            "append_logseq_journal", "append_obsidian_daily", "create_joplin_note")
#: RAISED 2600 -> 2700 on 2026-10-25, and this is the decision the note above
#: asks for. `memory_search` gained a "Use when / Do NOT use when" pair (D7,
#: architect ruling Q9, the live campaign of 2026-10-25): the tool was never
#: called once in that campaign's 24 model-tools turns, and two of its failures
#: (a calculation "worked out" from nowhere, and a question about the owner's
#: dog answered from a web search that found nothing) are what that cost. The
#: pair took `memory_search` from 127 to 195 tokens and the sixteen from 2597
#: to 2665, so the old number had 3 tokens of room - not enough to add a cue
#: at all. 2700 leaves 35 tokens spare rather than the 3 the old one had.
#: Nothing else in this list grew; if anything does, this number is the thing
#: to look at first.
#: RAISED 2700 -> 2970 on 2026-11-01, by the same rule, for one tool. The owner
#: asked to open an allowed app on their phone and start a media search from
#: Live ("hey jarvis open yourube music and play the weekend"). `control_phone`
#: gained three actions (`list_apps`, `open_app`, `play`), a description that
#: says what they do and that an app off the owner's list is refused, and two
#: parameter names with their one-line meanings. Held to the same estimate_tokens
#: rule on this tree: `control_phone` 265 -> 506 and the sixteen 2665 -> 2906,
#: so 2700 had no room at all (it was already 35 under). 2970 leaves 64 tokens
#: spare. The tool sits in the "control" group and is only sent when that group
#: is opened, never on every turn - see test_short_tool_list.py, whose own
#: 1550/380 pins are unchanged by this and still pass.
#: RAISED 2970 -> 3050 on 2026-11-16, by the same rule, for one tool.
#: `file_read` stopped returning a byte slice and now returns numbered line
#: slices, so its description says so and its schema carries the two optional
#: range fields (`start_line`, `lines`, the same names `project_read` uses).
#: Measured on this tree with this module's own estimate_tokens rule: the
#: sixteen read 3,023, so the old 2,970 had no room at all. 3,050 leaves 27
#: tokens spare. Nothing else in the list grew.
MEASURED_BUDGET = 3050
PER_TOOL = 300
#: Tools whose description deliberately carries the GitHub whole-surface sentence
#: (2026-11-10). Named once, so a fourth one has to be looked at here too.
WHOLE_SURFACE_TOOLS = {"github_pr_scan", "github_merge_pr", "github_fix_and_push"}
#: browser_control drives a page with seven kinds of step; its parameters
#: alone are most of this.
#: control_phone is here for the same reason as of 2026-11-01: three app
#: actions, a description that has to tell the model what they do (and that
#: an app off the owner's list is refused), and the words for `app`/`query`.
#: Measured at 506 with this module's own rule; its old 265 was the whole of
#: PER_TOOL's room, so there was no way to add the actions inside 300.
#: rea_investigate joins them on 2026-11-04, and this is the decision the note
#: above asks for. The owner chose "install the full REA toolbox ... expose all
#: of its actions through one Atlas tool", and REA serves 207; the schema's
#: `action` enum names 200 of them, which MEASURED here is 1,799 of the 1,953
#: tokens (the description is 154). There is no smaller shape that still lets
#: the model choose an action by name, and the tool costs nothing on any turn
#: until the owner turns REA on ([rea] enabled AND [tools].enabled both say
#: yes). 2000 leaves 47 tokens of room.
PER_TOOL_EXCEPT = {"browser_control": 600, "control_phone": 540,
                   # `calendar_write` (2026-12-26, #2500): ONE tool for add,
                   # change and remove on the Atlas calendar, so its schema
                   # carries every field an event has (title, date, time, end,
                   # length, place, notes, reminder, repeat, and which event
                   # when several share a name). Measured 508 with this
                   # module's own rule; the cap sits just above it, so any
                   # growth still fails here.
                   "calendar_write": 520,
                   "rea_investigate": 2000,
                   # The three GitHub tools of the owner's 2026-11-10 "Everything
                   # at once" decision (github_pr_scan, the carded merge and the
                   # carded fix-and-push). Each carries the ONE whole-surface
                   # sentence, `GITHUB_CAPABILITIES_WORDS` ==
                   # `jarvis_github.capabilities_line()` - the same words the
                   # spoken answer gives - because
                   # `backend/test_github_parity.py` pins that the model reads it.
                   # Measured on this tree with this module's own 3-chars-a-token
                   # rule on 2026-11-10 (the 22:30/23:00 ruling): 1308 and 1437
                   # for the two that carry the whole-surface sentence, and 474
                   # for github_fix_and_push. The first pin here was 850; the
                   # polish pass and then the 17-tool inventory grew the sentence,
                   # and this is the decision the note above asks for:
                   #   (a) `NEVER_WORDS` grew to cover five permanently banned verbs
                   #       the owner's Q3/Q4 rulings added (approve a PR, close an
                   #       issue, edit a comment, dispatch a workflow, gists), and
                   #       that sentence rides on all three descriptions;
                   #   (b) github_pr_scan must now say it prints each pull request's
                   #       40-hex head commit, and github_merge_pr's `head_sha` must
                   #       say that number comes from github_pr_scan - without which
                   #       the merge tool's one required argument is unreachable.
                   #       SUPERSEDED 2026-11-15: head_sha/title/base_ref are no
                   #       longer required - a merge call with only repo + number
                   #       makes the planner read the pull request and pin its real
                   #       head, because a card built from a stale echo was approved
                   #       and could never merge. The descriptions now say "may be
                   #       left out" instead; its pin is the MERGED MEASUREMENT
                   #       below, because #1264 changed the sentence beside it.
                   #   (c) 2026-11-10 desk fix: the merge card must name the pull
                   #       request's title and its target branch, so the tool takes
                   #       them as two more required arguments (`title`, `base_ref`)
                   #       and its description says a retarget refuses the merge.
                   #       Measured 1,063 by this module's own rule; 1,080 leaves
                   #       17 tokens of headroom, the same shape as `my_files`.
                   # github_pr_scan and github_fix_and_push stay at 960 (measured
                   # 905 and 902). The cost is paid ONLY when the `github` group is
                   # opened, never on every turn (they are group members, not core
                   # tools), and it buys one inventory with one home instead of a
                   # second copy that drifts.
                   # RAISED 1340 -> 1400 and 1480 -> 1500 on 2026-11-14, by the
                   # same rule the note above asks for: the 2026-11-14 stage-1
                   # parity widening made three READ rows' `words` name what those
                   # reads now do (github_list's state filter, github_ci_status's
                   # failing-check names and one log excerpt, github_pr_detail's
                   # bounded unified diff), and `capabilities_line()` - which rides
                   # on exactly these two descriptions - is the join of every
                   # row's `words`. Measured on that tree with this module's own
                   # rule: 1390 and 1491, so 1340/1480 had zero headroom before
                   # this and would have failed on any truthful sentence. The cost
                   # is paid only when the `github` group is opened (these are
                   # group members, never core tools), and the alternative - a
                   # shorter line that does not say the new reads exist - would
                   # break the 2026-11-10 "fully aware of its GitHub abilities"
                   # directive this line exists for.
                   # MERGED MEASUREMENT 2026-11-15, after both of the above met:
                   # the merged text measures github_pr_scan at 1,390 and
                   # github_merge_pr at 1,582 with this module's own rule (1,582,
                   # not 1,528: the 2026-11-15 optional-pin sentence and #1264's
                   # widened whole-surface sentence are now on the SAME
                   # description). So the two pins are 1,400 and 1,620 - each is
                   # what the merged text needs, not the higher of the two sides.
                   # This branch's pre-merge 1,580 would be UNDER the merged
                   # 1,582 and would fail.
                   # RAISED AGAIN 2026-11-18, by the same rule, for ONE reason:
                   # every GitHub tool that takes a `repo` now carries
                   # `jarvis_github.REPO_ARG_HINT` - the sentence saying a bare
                   # "Epic-Jarvis", "my repo" or "this repository" is a valid
                   # argument and Atlas fills in the owner, so the model must
                   # call the tool instead of asking who owns it. Measured on
                   # this tree with this module's own rule: github_pr_scan
                   # 1439, github_merge_pr 1631, github_fix_and_push 523,
                   # github_open_pr 482, github_issue_state 408, github_edit_pr
                   # 394. Each pin is that measurement plus the same small
                   # headroom the older entries use; the cost is still paid
                   # only when the `github` group is opened.
                   # RAISED 1560/1720 on 2026-11-25 (DEF-097): the read row this
                   # line joins now names the bounded repository scan, and this
                   # module's own rule measured github_pr_scan 1535 and
                   # github_merge_pr 1695 on that tree.
                   # RAISED 640 on 2026-11-29, by the same rule, for ONE reason:
                   # github_fix_and_push gained its fifth stage, `check` - the
                   # owner's 2026-11-29 choice ("Build the missing check-run step
                   # first"), which runs the repository's own checks inside the
                   # scratch copy before a push. The description now names that
                   # stage and says the push refuses until those checks passed for
                   # that exact commit; this module's own rule measures 619 on this
                   # tree, so 640 keeps the same small headroom the other pins use.
                   # Paid only when the `github` group is opened, never every turn.
                   "github_pr_scan": 1560, "github_merge_pr": 1720,
                   # LOWERED 2026-11-30 (PR-G1): `GITHUB_CAPABILITIES_WORDS`
                   # was stripped from the tool descriptions - the Live Capability
                   # Truth Card carries the domain summary - so the whole-surface
                   # sentence no longer rides here (measured 424 and 585 now).
                   # RAISED 640 on 2026-11-29, by the same rule, for ONE reason:
                   # github_fix_and_push gained its fifth stage, `check` - the
                   # owner's 2026-11-29 choice ("Build the missing check-run step
                   # first"), which runs the repository's own checks inside the
                   # scratch copy before a push. The description now names that
                   # stage and says the push refuses until those checks passed for
                   # that exact commit; this module's own rule measures 619 on this
                   # tree, so 640 keeps the same small headroom the other pins use.
                   # RAISED 840 on 2026-11-30 (PR-G1): the sixth stage, `edit`,
                   # names the surgical replacement and its `edits` array, and
                   # `stage` became required. Measured 809 on this tree.
                   # RAISED 840 -> 1000 on 2026-12-18: the seventh stage,
                   # `conflict`, names copying + merging the base locally,
                   # per-file resolution, no marker lines, and the merge
                   # commit made on the last file. Measured 971 on this tree.
                   # Paid only when the `github` group is opened, never every turn.
                   "github_fix_and_push": 1000,
                   # The 2026-11-10 22:30 ruling's actions carry no whole-surface
                   # sentence, but three are a little over the 300 default legitimately:
                   # open_pr names stage/base/branch/body semantics (433), edit_pr
                   # shows the old/new title/body pin (345) and issue_state pins the
                   # title and the close/reopen direction (359). Measured on this
                   # tree; each is its own action with its own one-shot card.
                   # RAISED 500 -> 920 on 2026-11-30 (PR-G2), by the same rule
                   # the fix tool's two raises above used, for the same reason:
                   # `github_open_pr` now shares `github_fix_and_push`'s local
                   # stages - read, write, edit and check - so its schema carries
                   # the path/content/edits/message arguments and the stage list
                   # (measured 889 on this tree). Paid only when the `github`
                   # group is opened, never on every turn.
                   "github_open_pr": 920, "github_edit_pr": 420,
                   "github_issue_state": 420,
                   # RAISED 300 -> 360 on 2026-12-09: "teach me" is quiz_me's second
                   # mode (`mode`, `topic` and one sentence saying to pass every word
                   # the owner says as `answer`). Measured 342 on this tree (290
                   # before); 360 keeps the usual headroom. A separate tool would
                   # have cost a switch in four apps instead.
                   # RAISED again 360 -> 380 on 2026-12-09 (later): `transcript` is a
                   # teach source of its own and `video` can be taught from. Measured 373.
                   "quiz_me": 380,
                   # The five repo-taking tools the 2026-11-18 REPO_ARG_HINT
                   # sentence pushed over the 300 default, measured on this tree
                   # with this module's own rule: github_pr_review 347,
                   # github_list 337, github_workflow 314, github_pr_detail
                   # 304. github_issue_labels and github_read_file are pinned
                   # with the full-name measurement below. Paid only when the
                   # `github` group is opened, never on every turn.
                   "github_pr_review": 360, "github_list": 400,
                   # RAISED 330 -> 370 on 2026-12-12 (the tool cleanup): its
                   # new "use github_rerun_workflow" line, shown only when that
                   # tool is in the same turn, measured 356 with every line in
                   # (308 alone). The line replaces a wrong "prefer
                   # github_workflow" sentence on the other tool.
                   "github_workflow": 370,
                   # 2026-11-30 (PR-G1): the deprecated alias now says it is the
                   # same action as github_workflow(action="rerun_failed") and to
                   # prefer that one (measured 339; 360 keeps the headroom).
                   "github_rerun_workflow": 360,
                   "github_pr_detail": 360,
                   # 2026-11-18, the SAME sentence plus a measured call trigger:
                   # the live 17:57 battery got no GitHub tool call for "what is
                   # the latest commit on main in Epic-Jarvis?" and the model
                   # denied having access, so {github_list, github_ci_status,
                   # github_pr_scan, github_pr_detail} now open with a "Call this
                   # when the owner asks ..." sentence - the shape the settings
                   # tool was measured into (0 of 21 calls -> 18 of 21,
                   # SETTINGS_TOOL above). Measured on this tree: github_list 384,
                   # github_ci_status 339, github_pr_scan 1471, github_pr_detail
                   # 346. Paid only when the `github` group is opened.
                   # RAISED 2026-11-30 (PR-G1) by the same rule: `check_name` and
                   # `job_id` target ONE failing job's log instead of the first.
                   # Measured 450 on this tree; 480 keeps the usual headroom.
                   "github_ci_status": 480,
                   # The 2026-11-18 ruling added the owner's FULL repository
                   # name to the sentence ("Epic-Jarvis" is
                   # darknight11ish/Epic-Jarvis), which grew every repo-taking
                   # description by 13 tokens with this module's own rule:
                   # github_read_file 301, github_issue_labels 323 (the two the
                   # measured numbers above did not already cover), github_list
                   # 397, github_workflow 327, github_pr_review 359, github_pr_detail
                   # 359. The cost is still paid only when the group is opened.
                   # RAISED 2026-11-25 by the same rule, for DEF-097: the owner
                   # asked "can atlas do a full scan of a repo?", so
                   # `github_read_file` now also carries `scan` - its one
                   # description says what a bounded scan does and that it works
                   # on a public repository with no token. Measured on this tree
                   # with this module's own rule: github_read_file 456. Its two
                   # siblings below grew because `capabilities_line()` includes
                   # this read row's words, which now name the scan.
                   # RAISED 2026-11-30 (PR-G1) by the same rule: the optional
                   # `start_line`/`end_line` fields read ONE bounded range instead
                   # of the whole file (measured 576 on this tree; 610 leaves the
                   # same small headroom). Paid only when the group is opened.
                   "github_read_file": 610, "github_issue_labels": 330,
                   # my_files (2026-11-05, the read-only repository map): a
                   # sixth action, `map`, joined a tool that already carried six
                   # format names and two "use that" lines. Measured 329 with
                   # this module's own rule - the sentence that says what map
                   # does, one enum member and two parameter notes are the ~29
                   # tokens. No smaller shape stays honest: the enum is how the
                   # model picks an action, and cutting the format list
                   # (PDF/Word/Excel/PowerPoint/Markdown/text/CSV) or "stored
                   # spoken and on-screen recording words" would hide what the
                   # tool can actually read. Like control_phone it is a shipped
                   # default, so this cost is paid on a turn only while the
                   # owner leaves it in `[tools].enabled`. 340 keeps 11 tokens
                   # of headroom, the same shape as the exceptions above.
                   # RAISED 340 -> 445 on 2026-11-18, by the same rule and with
                   # the measurement beside it, for the picture conversion
                   # (`convert`: pictures into ONE PDF, or one picture into
                   # another format; jarvis_image_convert.py). Measured on this
                   # tree with this module's own estimate_tokens rule: 430, so
                   # the old 340 had no room at all - the action name, the
                   # `paths` array, the `to` enum and their three short notes
                   # are about 100 tokens. Nothing else in the list grew. No
                   # smaller shape stays honest: a single `path` string would
                   # make the model join several full Windows paths with a
                   # separator it has to guess, and the format list is how it
                   # picks the target. The cost is paid only on a turn that
                   # opens the `documents` group, never on the sixteen
                   # measured above.
                   # RAISED 445 -> 605 on 2026-12-11, by the same rule and with the
                   # measurement beside it, for the office files (`make_file`: a NEW
                   # spreadsheet, document or slide file in a listed folder, after
                   # one card; jarvis_office.py). Measured 593 on this tree with
                   # this module's own estimate_tokens rule: the action name, the
                   # enum, the title, and the three content shapes (rows, text,
                   # slides) are the ~160 tokens. No smaller shape stays honest: a
                   # spreadsheet needs rows, a deck needs slides with bullets, and
                   # one free-text field would make the model hand-write a format
                   # it gets wrong. Paid only on a turn that opens the `documents`
                   # group, never on the sixteen measured above.
                   # RAISED 605 -> 645 on 2026-12-12, by the same rule, for the
                   # recording transcripts (`transcribe` and `transcripts`: one
                   # recording into ONE new transcript file beside it after one card,
                   # and how those are going; jarvis_transcripts.py). Measured 639:
                   # two action names, one description line and a longer `path` hint.
                   # Paid only on a turn that opens the `documents` group.
                   # RAISED 645 -> 680 on 2026-12-12 (step 3 of the same plan),
                   # for `name_speakers`: one action name and one description line
                   # with an example ("Speaker 1 = Grandma"). Measured 672.
                   # RAISED 680 -> 710 the same day (step 4), for
                   # `clean_transcript`: one action name and one line. Measured 703.
                   # RAISED 710 -> 740 the same day (step 5), for `make_book`: one
                   # action name and one line. Measured 732.
                   "my_files": 740,
                   # set_reminder (2026-11-09, wave 13): the parameter text now
                   # carries the rule that fixed the owner's live bug - the
                   # whole sentence became the reminder's title - so it says the
                   # ACTION only, gives one example and names the two shapes not
                   # to copy. Measured 309 with this module's own rule, against
                   # 268 on origin/main (d6df4022). A trim of the second example
                   # would fit 300; the wording is the live fix and is kept
                   # whole, so this is a deliberate decision with 11 tokens of
                   # headroom, the same shape as my_files above.
                   # test_short_tool_list.py's own pin moved with it (1,615 ->
                   # 1,656, its whole growth).
                   "set_reminder": 320,
                   # project_read (2026-11-09, P1a - the read half of "Atlas
                   # takes over dev work"): measured 368 with this module's own
                   # rule. The description carries the four boundary sentences
                   # that keep the answer honest - the listed folder (or a
                   # project) only, read-only, a PDF/Word/Excel/PowerPoint file
                   # belongs to my_files, and a file outside the listed folders
                   # to file_read. Those last two are "use that" lines for the
                   # three reading tools the model confuses, so a trim to 300
                   # would hide exactly what C1 and the confusion pairs check.
                   # 380 leaves 12 tokens of headroom, the same shape as
                   # my_files above.
                   "project_read": 380,
                   # android_app (DEF-068, 2026-11-14): the builder's way in from
                   # a chat turn, measured 440 with this module's own rule. It is
                   # a SWITCHABLE tool and NOT a shipped default, so this cost is
                   # paid only on a turn where the owner has turned it on - the
                   # same shape as control_phone and my_files above. No smaller
                   # shape stays honest: the action enum is how the model picks
                   # build or install, and the nine arguments are the page, the
                   # app's name, the two colours and the two things a chat
                   # request does not carry (which project, which task). 470
                   # leaves 30 tokens of headroom, the same shape as the
                   # exceptions above.
                   # 600 since 2026-12-26: `app_json` spells out the screen
                   # format, without which a model cannot write one that passes
                   # the check (measured 580).
                   "android_app": 600,
                   # The combined tools of 2026-12-12 (the Atlas tool review's
                   # change 3). Each one is shown IN PLACE OF its members, so the
                   # number to compare is the members' own total, measured on
                   # this tree with this module's rule: github_pr_read 361
                   # against 1,205 for the three it stands in for,
                   # github_issue_edit 348 against 727, project_plan 405 against
                   # 1,023 (five tools), work_items 312 against 572. Each still
                   # names every job's arguments, which is what makes a `do`
                   # callable. About 20 tokens of headroom each.
                   "github_pr_read": 380, "github_issue_edit": 370,
                   "project_plan": 420, "work_items": 330}

#: The pairs the research found the model mixes up, each told apart both ways.
CONFUSABLE = (("memory_search", "notes_search"), ("home_read", "home_control"),
              ("calendar_read", "email_check"), ("append_obsidian_daily", "create_joplin_note"),
              # web_search (2026-09-25): three searches the model could reach for
              # instead - the owner's facts, the owner's notes, GitHub's libraries.
              ("web_search", "memory_search"), ("web_search", "notes_search"),
              ("web_search", "github_search"),
              # The two GitHub re-run tools (2026-12-12): the whole run or a check
              # named by its pull request, against cancel or failed jobs only.
              ("github_rerun_workflow", "github_workflow"))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def tokens(name, offered=None) -> int:
    return AG.estimate_tokens(AG.TOOLS[name].schema(offered))


def t_the_measured_tools_stay_inside_their_budget():
    present = [n for n in MEASURED if n in AG.TOOLS]
    check("every measured tool is still there", present == list(MEASURED),
          repr(set(MEASURED) - set(present)))
    total = sum(tokens(n) for n in present)
    print(f"      (info) the sixteen tools: {total} tokens; every tool: "
          f"{sum(tokens(n) for n in AG.TOOLS)} tokens")
    check(f"the sixteen tools are at most {MEASURED_BUDGET} tokens, with every "
          f"'use that' line in ({total})", total <= MEASURED_BUDGET)
    check("browser_control is well under its old ~850 tokens",
          tokens("browser_control") <= PER_TOOL_EXCEPT["browser_control"],
          str(tokens("browser_control")))


def t_no_tool_is_long():
    for name in AG.TOOLS:
        limit = PER_TOOL_EXCEPT.get(name, PER_TOOL)
        check(f"{name}: at most {limit} tokens ({tokens(name)})", tokens(name) <= limit)


def t_each_confusable_pair_is_told_apart_both_ways():
    for a, b in CONFUSABLE:
        both = [a, b]
        check(f"{a} says when to use {b}",
              b in AG.TOOLS[a].schema(both)["function"]["description"])
        check(f"{b} says when to use {a}",
              a in AG.TOOLS[b].schema(both)["function"]["description"])


def t_a_use_that_line_only_names_a_tool_the_turn_has():
    for name, tool in AG.TOOLS.items():
        for other in tool.instead:
            check(f"{name}'s 'use that' line names a real tool ({other})", other in AG.TOOLS)
            if name in WHOLE_SURFACE_TOOLS:
                # The three GitHub tools of 2026-11-10 carry the ONE whole-surface
                # sentence deliberately (see PER_TOOL_EXCEPT): it names every
                # GitHub tool because it is an inventory, not a "call that one"
                # hint, and it is the same sentence the owner hears. So this rule
                # - a hint may not name a tool the turn does not have - is not
                # the question it asks; the line is checked word for word against
                # `jarvis_github.capabilities_line()` in test_github_parity.py.
                continue
            alone = tool.schema([name])["function"]["description"]
            check(f"{name} alone does not mention {other}", other not in alone, alone)
    check("with nothing said about the turn (the tool test), every line is in",
          "notes_search" in AG.TOOLS["memory_search"].schema()["function"]["description"])


def t_both_tools_the_model_never_picked_carry_the_two_cues():
    """D7, the architect's Q9 ruling: `memory_search` and `feature_guide` were
    never selected in the live campaign's 24 model-tools turns, so each carries
    a "Use when / Do NOT use when" pair in those words.

    `change_setting` deliberately keeps main's 2026-10-13 field-test wording,
    byte for byte: eight description checks in test_settings_tool.py pin it,
    and D5's reachability is carried by the quick lane's settings pre-router
    and the claim corrections, not by rewriting a pinned description."""
    for name in ("memory_search", "feature_guide"):
        text = AG.TOOLS[name].description
        check(f"{name} says 'Use when'", "Use when" in text, text[:160])
        check(f"{name} says 'Do NOT use'", "Do NOT use" in text, text[:160])

def t_the_model_is_sent_only_lines_for_tools_it_has():
    for enabled, want in (({"calendar_read"}, False), ({"calendar_read", "email_check"}, True)):
        opener, bodies = scripted_stream([{"choices": [{"message": {
            "role": "assistant", "content": "ok"}}]}])
        with NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "what is on"}], "qwen3:8b",
                              ollama_url="http://127.0.0.1:11434", stream_out=lambda b: None,
                              open_stream=opener, gate_check=lambda *a: None,
                              enabled_tools=enabled)
        sent = {t["function"]["name"]: t["function"]["description"] for t in bodies[0]["tools"]}
        check(f"offered {sorted(enabled)}: calendar_read "
              f"{'names' if want else 'does not name'} email_check",
              ("email_check" in sent.get("calendar_read", "")) == want, repr(sent))


def t_the_tool_test_still_reads_the_live_list():
    """tools/tool_eval reads jarvis_agent.TOOLS itself (its saved copy is only
    a fallback). It must still get the live, trimmed text."""
    sys.path.insert(0, str(HERE.parent / "tools" / "tool_eval"))
    try:
        import ollama_tool_eval as E
    except Exception as exc:
        check("tools/tool_eval imports", False, repr(exc))
        return
    live = {t["function"]["name"]: t["function"]["description"] for t in E.TOOLS}
    # point_on_screen is left out too: it is offered only on words that ask to be shown.
    check("it reads every tool but browser_control and point_on_screen",
          set(live) == set(AG.TOOLS) - {"browser_control", "point_on_screen"}, repr(sorted(live)))
    check("with today's text, not the saved copy's",
          live.get("memory_search") == AG.TOOLS["memory_search"].schema()["function"]["description"])
    saved = json.loads((HERE.parent / "tools" / "tool_eval" / "jarvis_tools.json")
                       .read_text(encoding="utf-8"))
    check("its saved fallback copy matches the live list",
          saved == [AG.TOOLS[n].schema() for n in AG.TOOLS
                    if n not in ("browser_control", "point_on_screen")])


if __name__ == "__main__":
    for fn in (t_the_measured_tools_stay_inside_their_budget, t_no_tool_is_long,
               t_each_confusable_pair_is_told_apart_both_ways,
               t_a_use_that_line_only_names_a_tool_the_turn_has,
               t_both_tools_the_model_never_picked_carry_the_two_cues,
               t_the_model_is_sent_only_lines_for_tools_it_has,
               t_the_tool_test_still_reads_the_live_list):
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
