# Handoff: the send record (30 December 2026)

Paused at the owner's request: "Assign all current work to Claude code sessions for now".
Branch with the code AND this file: `claude/project-thread-3ao3w0`. No pull request yet.

## His decisions
- Build step 1 of the send record, as a pull request, auto-merge off, merge nothing without his yes.
- Words are kept only for flagged sends: encrypted, deleted after 7 days, never passwords,
  keys or screenshot words. (Step 1 flags nothing, so it keeps no words.)
- His standing rules: multiple-choice questions with buttons; no progress pings.

## Done (design: `docs/SEND-RECORD.md`)
- `backend/jarvis_send_record.py` (and base copy), registered in `_where.py`,
  `apply-patches.ps1`, the self-code map generator and the backup exclusion list.
- Entries written by: the egress gate (refusals), `ApiChatbot` (cloud chat, quiz, code
  review), `cloud_request_body` (main chat), web search including DuckDuckGo, ChatGPT plan,
  Atlas Live (cloud tools and voice), chatbot websites.
- Served as `sends` inside `GET /api/outside-log`; drawn on the desktop and the phone.
- Fixed: the outside log lost most of a reply's "bytes in" (urllib closes the socket early).
- Docs, changelog and decisions fragments, tests.

## Checked
- Passed: test_send_record, test_outside_log, test_outside_exits, base-matches-repo,
  base-regeneration, self-code, changelog, desktop `outside-log.mjs`, egress-gate, docs map,
  and the chatbot, cloud, live, quiz, search, private, backup and screenshot suites
  (run before the doc edits).
- `test_rules` had one failure (the decision lacked "Rules: none."). The line is added;
  the suite has NOT been re-run since.

## Left
1. Re-run `backend/test_rules.py`. Run `tools/check_claims.py` (stopped before it finished),
   `check_pr_records`, `check_no_source_pins`, `check_position_pins`, `check_vacuous_checks`,
   `check_stale_twins`; re-run `tools/check_parity.py`.
2. Phone code and `OutsideLogTest` are NOT compiled (no Android SDK in the cloud): run
   `testDebugUnitTest`. Nothing was looked at on a real screen.
3. Have a second agent attack the diff. Worth checking: the gate records refusals from
   readiness checks too; the main chat is noted as "Sent" before the request goes; tests
   that reach the gate without `JARVIS_CONFIG_DIR` would write into the real settings folder.
4. Open the pull request (auto-merge off).
5. Check for clashes with the "what can go out" page work (the data-gaps task), which may
   touch the outside-log screens and `docs/OUTSIDE-EXITS.md`.

## Not built (say so in the pull request)
The checks themselves, so nothing is flagged. "Forget" does not clear the record. The
phone's own cloud sends are not in it. "What allowed it" is general for the main chat.
