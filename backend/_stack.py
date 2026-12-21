"""A stand-in for one of the owner's files, as the WHOLE patch stack leaves it.

WHY

About twenty suites test "the installed file" - jarvis_hud.py, jarvis_gate.py
- when it is there, and something else (a patch's own `+` lines, a
_skeleton rehearsal) when it is not. In CI it is never there, so the
installed-file branch of those suites never ran anywhere but the owner's PC.
That is how test_loopback_too.py came to fail only on the owner's machine:
bind-wildcard.patch, later in the stack, made `_loopback_companion` call a
new function, and the suite lifted `_loopback_companion` alone.

_skeleton.build() lays each named patch's after-image side by side. This goes
further: it walks every patch scripts/apply-patches.ps1 applies, IN ITS
ORDER, and applies each hunk for the target file with `git apply`. When a
hunk's context is not in the stand-in yet - it is text of the owner's
original file, which this repository does not hold - that context (the
hunk's pre-image) is added first, after a "# gap" line, and the hunk is then
applied to it. So every patch's lines are in the result, and where a later
patch rewrote an earlier one's lines, the result has the rewrite.

What it cannot say: anything about the owner's own lines between the hunks.
A hunk whose pre-image had to be added is logged ("materialised"); a hunk
whose context an EARLIER patch was meant to write, but did not, would be
materialised too rather than fail - scripts/apply-patches.ps1, on a copy of
the real files, is the only proof of that.

THE RATCHET. A hunk whose context an EARLIER patch was meant to write, but did
not, is materialised rather than failing - so a patch whose context has drifted
still "applies", and every suite reading that stand-in proves nothing about the
real file. The number of hunks that had to invent a pre-image is therefore
recorded per target in RATCHET, and may only go DOWN: test_installed_stand_in.py
fails when one of them goes up. That failure is the moment to find out whether
the drift is real, or whether the new patch simply touches text only the
owner's PC holds - either way a person looks, then moves the pin by hand.

The numbers were measured on 2026-10-05 over all 119 patches the branch this
pass came from applies, by calling `stand_in(target, stats=...)`. RATCHET's own
comment says which pin that stack and this one each produce, and why one moved.

Not a test (no `test_` prefix). Standard library and git only.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _gitapply  # noqa: E402  (beside this file; see its docstring)

HERE = Path(__file__).resolve().parent
PS1 = HERE.parent / "scripts" / "apply-patches.ps1"
GAP = "# gap"

#: How many hunks of the whole stack had to have their pre-image - "what the
#: owner's file says here", which this repository does not hold - pasted in
#: before they would apply. Measured 2026-10-05 with `materialised()`: 45 for
#: `jarvis_hud.py` on THIS branch's 116-patch walk (`order()`).
#: A ratchet: it may go down, never up without a person looking. See the module
#: docstring. The pin lives here rather than in the suite so that the number
#: and the reason it matters are in the same place.
#:
#: `jarvis_hud.py` is pinned at 45 here, one more than the 44 this pass first
#: wrote down, and it is not drift: the two numbers were measured on two
#: different patch stacks. This branch is the audit pass cherry-picked onto
#: `main`, and its walk is 116 patches (`order()`); the branch the pass came
#: from, `fix/2026-10-04-audit-pass`, lists 121 entries - among the ones this
#: branch's 116 do not name are `gate-entries.patch`, `gate-action-name.patch`
#: and `tutorials.patch`. Which extra hunk of that stack accounts for the one
#: this branch adds is not measurable from here and so is not guessed at: what
#: is measured is that this stack reads 45. A different stack materialises a
#: different number of hunks, and not only upwards: `jarvis_gate.py` reads 20
#: here against its pin of 22, which drift alone cannot do.
#:
#: Nor is it anything this pass wrote: the walk rebuilt with `main`'s own
#: `gate-push.patch` - the one patch file the pass edits - gives the same 45
#: and the same per-patch list, and the count comes from the patch files and
#: their order alone, never from the tree it is run in.
#:
#: (Left as it is, so nobody re-derives it: `jarvis_gate.py` is 2 under its
#: pin. Tightening a pin is its own decision - test_installed_stand_in.py
#: prints the same note.)
#:
#: RAISED 2026-10-06, 22 -> 24, for `jarvis_gate.py`, and both extra hunks are
#: honest rather than drift - the two names are in `by_patch`:
#:
#:   * `chatbot-limits.patch` (this pass) +1. Its `_RISK` hunk sits directly
#:     after quiz-cloud.patch's own `quiz_cloud_grade` row, whose lines are
#:     themselves a materialised pre-image, so the context is text only the
#:     owner's PC holds. There is no earlier patch this could anchor to
#:     instead: `_RISK`'s last entry before quiz-cloud is 800 lines earlier.
#:     Its `_NO_RULE_FROM_DENIAL` hunk materialised nothing, so this patch
#:     costs the walk exactly one hunk.
#:   * `readpage.patch` +1, already on this branch before this pass. Its third
#:     hunk anchors to an `_TOOL_ACTIONS` line `inbox-tidy.patch` writes, and
#:     that patch is not in this branch's 116-entry walk - the same
#:     different-stacks gap described above, not a patch that drifted.
#:
#: Neither can be fixed by editing a patch: what is missing is the owner's own
#: lines. The pin may come back down when `inbox-tidy.patch` joins the walk.
RATCHET = {
    #: 46, LOWERED from 47 on 2026-10-06, when `ollama-direct.patch` stopped
    #: carrying the cloud lane's whole resolution in the HUD and left
    #: `body["model"]`, the key and the reason to `jarvis_chatbot_api.py`'s
    #: `lane_state()`. Measured, not argued: with the patch as it was, the walk
    #: materialised 47 hunks and THREE patches were in `by_patch` for this file
    #: - `ollama-direct.patch` 3, and then `cloud-one-turn.patch` 1 and
    #: `chat-stream.patch` 1, both of which had to invent context that
    #: ollama-direct was supposed to have written and did not. With the smaller
    #: patch the walk materialises 46 and only `ollama-direct.patch` is there,
    #: at 4: its one added hunk still needs the owner's own lines, and the other
    #: two no longer drift. 3 + 1 + 1 became 4 + 0 + 0, which is one hunk less
    #: and, more to the point, two patches that now anchor on real text. A
    #: ratchet: it may still only go down.
    #: Raised 2026-10-08, 46 -> 48, for `retrieve-count.patch`, and both extra
    #: hunks are honest rather than drift - the patch is in `by_patch`:
    #:
    #:   * The count-only retrieval trace (the owner's decision of 2026-10-08,
    #:     "Just the number"; docs/RETRIEVE-PORT-BRIEF.md, option B;
    #:     JARVIS-API section 119). Two hunks in `jarvis_hud.py`, both on text
    #:     only the owner's PC holds: `retrieve()`'s own closing
    #:     `return {"hits": pack(hits), ...}` line in the middle of the file,
    #:     and the `/api/retrieve` handler's `q = (parse_qs(...))[0]` near the
    #:     end. No earlier patch in this walk writes either, and nothing else
    #:     in `jarvis_hud.py` was ever patched around them - the nearest
    #:     patched region for the second is `brain-reads.patch`'s route table,
    #:     hundreds of lines away. Both hunks were verified to apply to
    #:     `jarvis-backend/jarvis_hud.py` (this repository's copy of the state
    #:     the whole stack leaves) with `git apply`, which is the check this
    #:     walk cannot make; `backend/test_retrieve_count.py` re-runs it. A
    #:     ratchet: it may still only go down.
    # prompt-coach.patch (2026-10-08) also contributed one, when it was raised to
# 47 on this branch alone: its POST hunk is anchored on task-control.patch's own
# `if route in ("/api/task/pause"` block, and the four lines of leading context
# above that line are the tail of a route which predates every patch - text only
# the owner's real file holds. The other hunk was re-anchored onto patch-written
# lines and no longer needs one. The number above is the walk's own MEASUREMENT
# with both features in it, not a sum worked out by hand: test_retrieve_count.py
# asserts the pin equals what it measures, so it must be the measured value.
    # attention-settings.patch (2026-10-08) adds one more, 48 -> 49: its single
    # hunk - the interruption budget's route, POST /api/attention/settings -
    # anchors on the blank line and the `if route == "/api/digest/seen":` that
    # follow the `/api/attention/unmute` block. That context is text only the
    # owner's PC holds: the walk's stand-in has a gap there, so the hunk
    # materialises its pre-image honestly rather than drifting, the same reason
    # `gate-risk-rows.patch`'s `_RISK` hunk does. Measured, not argued:
    # `_stack.materialised("jarvis_hud.py")` reads 48 without this patch and 49
    # with it, and `by_patch` names `retrieve-count.patch: 2` and
    # `attention-settings.patch: 1`, with `prompt-coach.patch` absent. A
    # ratchet: it may still only go down.
    # limits-read.patch (2026-10-08) adds two more, 49 -> 51: GET /api/limits.
    # Both of its hunks materialise a pre-image for the same honest reason -
    # they anchor on the HUD's read-only route set and its `/api/attention`
    # dispatch, and that whole block is text only the owner's PC holds, so the
    # walk cannot rebuild it. Measured, not argued:
    # `_stack.materialised("jarvis_hud.py")` reads 49 without this patch and 51
    # with it, and `by_patch` names `limits-read.patch: 2`. A ratchet: it may
    # still only go down.
    # LOWERED 2026-10-09, 51 -> 50, and this one IS a drift fixed rather than a
    # patch that stopped needing an honest pre-image. `tutorials.patch` was
    # anchored on quiz-cloud.patch's two print lines, with the banner comment
    # below them; `chatbot-limits-hud.patch` runs first and writes its own
    # `chatbot money NOT ON` block between those lines and that comment, so on
    # the owner's backend the hunk could not match and the walk invented a
    # pre-image for it - 51, with `by_patch` naming `tutorials.patch: 1`. The
    # patch now anchors on `chatbot-limits-hud.patch`'s own block instead: the
    # hunk applies to lines an earlier patch really writes, `tutorials.patch`
    # is out of `by_patch`, and the walk reads 50. Measured, not argued:
    # `_stack.materialised("jarvis_hud.py")` reads 51 with the old anchor and
    # 50 with this one. A ratchet: it may still only go down, and the pin has
    # to move with a LOWERING too - test_retrieve_count.py asserts this number
    # EQUALS what the walk measures.
    # 2026-10-11, and this pin did NOT move: `picture-card.patch`'s one hunk made
    # the walk read 51, and it was DRIFT rather than an honest pre-image, so the
    # patch was re-anchored instead. Its hunk sat between `progress.patch` and
    # `topics.patch`, on `progress.patch`'s block, with `topics.patch`'s own banner
    # as its trailing context - and `topics.patch` runs AFTER it in `order()`. The
    # finished file holds both blocks, so the hunk applied to the after-image; the
    # file as it stands at that patch's own turn does not, which is the state
    # `apply-patches.ps1` rebuilds by stripping its rehearsal copy and putting the
    # whole list back on in order. There it would have been one more "will not
    # apply", refusing the run with NOTHING HAS BEEN CHANGED. Measured, not argued:
    # `materialised("jarvis_hud.py")` reads 51 with the patch in its old place and
    # 50 with it moved to just BEFORE `plugin-loader.patch` - the one patch that
    # must stay last of all (see `backend/test_gate_touches.py`) - anchored on the
    # OWNER's own lines under `_loopback_companion`, which no patch writes, instead
    # of on an install block; `by_patch` names `picture-card.patch` in the first
    # case and not in the second, and `backend/test_picture_card.py` now checks
    # exactly that, so the drift cannot come back silently. The pin stays 50. A
    # ratchet: it may still only go down.
    # RAISED 2026-10-13, 50 -> 51, for `attention-settings.patch`'s SECOND hunk,
    # and it is honest rather than drift - the patch is in `by_patch` at 2:
    #
    #   * The interruption budget's route, POST /api/attention/settings, was in
    #     `_desktop_action` and in NO dispatch tuple, so both apps' requests fell
    #     through to 404 (the same half-wiring `limits-settings.patch` had, fixed
    #     2026-10-10). The new hunk writes the tuple's own entry, and the tuple -
    #     `/api/models/install` .. `/api/voice/wake` - is text only the owner's
    #     PC holds: no patch in this walk writes a line of it, and limits-read.patch
    #     reads it only through its own materialised pre-image. So the walk
    #     invents those seven lines, exactly as the patch's first hunk already
    #     did for the `_desktop_action` block.
    #   * The entry is written after the `/api/watch/remove` line and not beside
    #     `/api/attention/mute`, where it reads best, and that PLACE was measured
    #     rather than chosen: `limits-settings.patch` runs next and its own tuple
    #     hunk's context ends at `/api/watch/remove`, so an entry written before
    #     that line sits inside the remaining context and the limits hunk can no
    #     longer match - `apply-patches.ps1` then refuses the whole run with
    #     NOTHING HAS BEEN CHANGED. Measured: the entry after the
    #     `/api/attention/unmute` line gives materialised 51 with
    #     `limits-settings.patch: 1` in `by_patch` and the limits patch failing;
    #     after `/api/watch/remove` the limits patch applies to real context and
    #     leaves `by_patch` entirely.
    #   * Which is the one part of this that went DOWN: `limits-settings.patch`
    #     used to invent its tuple pre-image (1 hunk) and now anchors on the line
    #     THIS patch writes. Measured, not argued: 50 before this change
    #     (`attention-settings.patch` 1, `limits-settings.patch` 1) and 51 after
    #     (`attention-settings.patch` 2, `limits-settings.patch` absent) - the new
    #     hunk costs one and the limits patch gives one back. A ratchet: it may
    #     still only go down.
    # RAISED 2026-10-15, 51 -> 52, for `initiative-payload.patch`'s ONLY hunk, and
    # it is honest rather than drift - the patch is in `by_patch` at 1:
    #
    #   * The phone's "Findings" note reads a `checks` count out of the
    #     `/api/initiative` body, and the route never sent one. The patch's one
    #     hunk replaces that route's own return line -
    #     `return self._send(200, {"available": bool(_ENGINE), "items": items})` -
    #     with the same body plus `"checks": (len(_ENGINE.watchers) if _ENGINE
    #     else 0)`, and does nothing else in the file.
    #   * That return line, and the `pass` / `if card:` / `items.append(card)`
    #     block above it that the hunk carries as context, are the OWNER's text:
    #     no patch in this walk writes a line of that region. Every other match
    #     for `/api/initiative` in `backend/*.patch` is a CONTEXT line of the
    #     path-LIST line ~140 lines above - `memory-pane.patch` is the only one
    #     that REWRITES anything there, and it stops at the list's own
    #     continuation line. So the walk cannot rebuild this context and invents
    #     its pre-image, which is the honest case this pin exists to record
    #     rather than the drift it exists to catch.
    #   * There is no anchor to move to, which is why the patch is not
    #     re-anchored instead: the `/api/initiative` route block has no
    #     patch-written line in it at all, and the nearest patched region is
    #     `memory-pane.patch`'s path-list edit above it. Materialising is the
    #     same cost `retrieve-count.patch` and `limits-read.patch` already pay
    #     for the same reason.
    #   * What it costs, said plainly: the walk cannot verify this hunk against
    #     the owner's file. `jarvis-backend/jarvis_hud.py` - this repository's
    #     copy of the state the whole stack leaves - holds the very line the
    #     hunk anchors on, and `backend/test_jobs.py` rehearses the patch against
    #     it (apply, reverse, byte for byte), which is the check this walk
    #     cannot make - the same pairing `_stack.py`'s note above records for
    #     `retrieve-count.patch`.
    #   * Measured, not argued: `_stack.materialised("jarvis_hud.py")` reads 51
    #     with the patch off the list and 52 with it on, and `by_patch` names
    #     `initiative-payload.patch: 1`. A ratchet: it may still only go down,
    #     and the pin has to move with a RAISING too - test_picture_card.py and
    #     test_retrieve_count.py assert this number EQUALS what the walk measures.
    #: RAISED 2026-10-18, 55 -> 57, for `presets.patch`, measured after its
    #: call-site hunks were re-authored against the CURRENT stack (the first
    #: version was written against an older base, so the stand-in materialised
    #: them and read 59 - that was drift, not the patch). Now: active-lane
    #: helper (1), the two chat call sites (2) and the install block (1) invent
    #: a pre-image; the local-model URL detail applies exactly. Measured, not
    #: argued: test_installed_stand_in reads 57, and the picture-card/
    #: retrieve-count suites assert this number EQUALS the walk.
    #: LOWERED 2026-10-19, 57 -> 56: `presets.patch`'s first hunk was
    #: re-anchored onto the shape `ollama-direct.patch` actually writes in
    #: `_completions_url` (the `if _state.get("url")` / return block) instead of
    #: the pre-ollama-direct two-branch return that only the owner's own base
    #: holds. That hunk now applies to patch-written text, so the walk no longer
    #: invents one pre-image for it; the other three still do (active-lane helper,
    #: two chat call sites, install block). Measured after the repair:
    #: `test_installed_stand_in` reads 56 and its by_patch names the remaining
    #: three, and the pin must EQUAL the walk. A ratchet: it may still only go
    #: down.
    #: RAISED 2026-10-25, 56 -> 58, for `private-chat.patch` (the architect's
    #: H10 ruling: a private chat is strictly reads-only). Eleven of its
    #: thirteen hunks anchor on text an earlier patch writes, so they cost
    #: nothing; the
    #: two that do read the owner's own HUD text are the route-audit line
    #: (`if GATING:` sits four lines under `budget.spend()`) and, after the
    #: first review's fail-closed fix, the body-parse block where the private
    #: flag is read and the held device sighting released before anything else
    #: in the turn can return or raise. Both are honest rather than drift: no
    #: patch in this walk writes those lines. The patch was checked the other
    #: way with `git apply` against `jarvis-backend/jarvis_hud.py` (apply,
    #: reverse, byte for byte - backend/test_private_chat.py re-runs it), which
    #: is the check this walk cannot make. Measured, not argued: the walk now
    #: reads 58 and test_installed_stand_in asserts EQUAL. A ratchet: it may
    #: still only go down.
    #: RAISED 2026-10-27: 58 -> 60 for `cloud-escalate.patch` (its two
    #: hand-picked cloud lane skipped every privacy gate). THREE of its four
    #: hunks read the owner's own HUD text, and the defect itself is why: the
    #: manual lane-picking path exists only in that file. No patch in this walk
    #: writes the `if ROUTING and body.get("auto", True):` line, the
    #: `if manual_pick:` insertion point under the router rewrite, or
    #: `_manual_decision()` - the function whose missing gates WERE the bug - so
    #: none of the three can anchor on patch-written text. The fourth hunk
    #: (`owner_said_yes=`) reads a line `cloud-say-yes.patch` writes and costs
    #: nothing. Honest rather than drift, and checked the other way with
    #: `git apply` against `jarvis-backend/jarvis_hud.py` (apply, reverse, byte
    #: for byte - `backend/test_hud_manual_lane_gate.py` re-runs it), which is
    #: the check this walk cannot make. Measured, not argued: the walk reads 61
    #: and test_installed_stand_in asserts EQUAL - and the two hunks
    #: `cloud-escalate.patch` materialises (its `_lane_names()` body and the
    #: cloud reply's reader, which reached the PC by a re-take) are counted in
    #: the same 63. A ratchet: it may still only go down.
    #: RAISED 2026-10-28: 63 -> 64 for `cloud-honesty.patch` (the AI-safety
    #: audit's H1 and M1: the honesty lines reach the cloud lane, and a crisis
    #: turn is never answered by one). ONE of its three hunks has to invent its
    #: pre-image - the cloud relay's `_says.close()` block, 7 lines that
    #: arrived on the owner's PC by a RE-TAKE (`tools/hud-deltas/
    #: reasoning-new.txt`, PR #424) and so are in the published base and on his
    #: PC and in no patch at all, exactly like cloud-escalate's second hunk.
    #: The other two anchor on patch-written text and cost nothing: the crisis
    #: block `wellbeing.patch` writes, and the `use_tools` assignment
    #: `chat-stream.patch` writes. Measured, not argued: the walk now reads 64.
    #: Checked the other way with `git apply` against
    #: `jarvis-backend/jarvis_hud.py` (apply, reverse, byte for byte -
    #: backend/test_cloud_honesty.py re-runs it). A ratchet: it may still only
    #: go down.
    #: RAISED 2026-10-30: 64 -> 68 for `jobs-routes.patch` (Long Fuse's way in
    #: and out: POST /api/jobs and POST /api/jobs/answer). ALL FOUR of its hunks
    #: have to invent their pre-image, and it is the honest kind rather than
    #: drift: no patch in this walk writes any of the four places - the GET
    #: /api/jobs body, the `_desktop_action` branch beside `/api/jobs/cancel`,
    #: the POST route TUPLE, and the initiative start-up block that registers
    #: the one production job body. The queue shipped whole (it is in
    #: `$SHIPPED`), its routes never did, and `jarvis_hud.py` is not a file any
    #: patch re-writes wholesale. That is also why the patch has to exist: the
    #: missing routes were the missing half of the feature. Measured, not
    #: argued: the walk now reads 68. Checked the other way with `git apply`
    #: against `jarvis-backend/jarvis_hud.py` (apply, reverse, byte for byte,
    #: and the applied file compiled - backend/test_jobs.py re-runs it). A
    #: ratchet: it may still only go down.
    #:
    #: RAISED 2026-11-06, 68 -> 72, for `activity-turn-guard.patch` - the last
    #: core patch, immediately before plugin-loader.patch. FOUR of its six
    #: hunks read the owner's own jarvis_hud.py and no earlier patch writes
    #: any of them: the /api/status payload's latch lines, the `def do_POST`
    #: it wraps, the boot block's pump lines, and the cloud relay's chunk
    #: loop. The other two (the `_activity_*` helpers and the local stream_out
    #: lambda) anchor on text earlier patches already wrote and cost nothing -
    #: measured, not argued, by backend/test_installed_stand_in.py and pinned
    #: per patch in tools/check_patch_original_text.py (4 hunks / 24 lines).
    #: Honest rather than drift: those four blocks exist only in the owner's
    #: file, and the patch is what stops a finished chat turn leaving the
    #: benchmark refusing for hours. backend/test_jobs.py proves the same
    #: published-base apply/reverse on the job routes; this patch is driven
    #: against the stack's own text by backend/test_activity_turn_guard.py.
    "jarvis_hud.py": 72,
    #: 23, raised from 22 on 2026-10-06. PR #80's `gate-risk-rows.patch` is the
    #: one new patch this walk adds for this file, and its single hunk's context
    #: is text only the owner's PC holds: the short `"delete it and it is gone"`
    #: rows of `_RISK`, which no other patch in `order()` writes (checked by
    #: searching every patch for those sentences - `gate-risk-rows.patch` is the
    #: only match). So the hunk is MATERIALISED honestly, not drifted, and the
    #: pin moves with it. The note above already records that this stack reads
    #: 20 for this file against the old pin of 22 - the pin was loose either way.
    #: 23 is what the walk measures now. A ratchet: it may still only go down.
    #:
    #: Raised once more, to 25, when this branch and PR #80 met: the two patches
    #: are independent, so the walk now carries BOTH materialised `_RISK` hunks.
    #: This branch's own `chatbot-limits.patch` adds the two api-limit actions,
    #: each needing a `_RISK` row, and the nearest non-materialised `_RISK`
    #: anchor in this walk is ~800 lines away - the same honest reason as
    #: `gate-risk-rows.patch`'s, not a patch that drifted. The number below is
    #: what the walk measures with both patches in it; `test_installed_stand_in.py`
    #: is what says so, and it may still only go down. (SUPERSEDED below.)
    #:
    #: LOWERED 2026-10-06, 25 -> 23, when the walk was read again while this
    #: branch and PR #89's `main` were merged. The note above called
    #: `chatbot-limits.patch`'s two materialised hunks honest, and they were not:
    #: BOTH hunks were anchored on the entry each list held when that patch was
    #: written - `"youtube_captions_read"` in `_RISK`, `"quiz_cloud_grade"` in
    #: `_NO_RULE_FROM_DENIAL` - and neither was the last entry any more, because
    #: `quiz-cloud.patch` and `readpage.patch` add their own entries after them
    #: and both run earlier in this walk. A hunk that cannot match is
    #: materialised at the END of the file (see the module docstring), so the
    #: `_RISK` hunk re-emitted its context lines - `youtube_captions_read` among
    #: them - and `jarvis_gate.py`'s `_RISK` held that action TWICE. The last row
    #: wins, so the first was dead code; `test_gate_risk_words.py`'s duplicate
    #: check is what caught it. Both hunks now name `read_web_page`,
    #: `readpage.patch`'s own last entry in each of those two lists, so both
    #: apply to real context: neither is in `by_patch` and the walk reads 23.
    #: This was never a missing-line problem of the owner's PC's, which is what
    #: the note above assumed - it was a patch anchored one entry too early. A
    #: ratchet: it may still go down.
    #:
    #: RAISED 2026-10-10, 23 -> 25, for `gate-touches.patch`, and both extra
    #: hunks are honest rather than drift - the patch is in `by_patch` at 2:
    #:
    #:   * Both of its hunks anchor on text NO PATCH IN THIS WALK WRITES, and
    #:     that is a fact about the gate rather than about this patch. The first
    #:     sits directly under `_PROTECTED` and `_PROTECTED_RE` (the tuple of
    #:     nine file names the rule exists for); the second replaces
    #:     `check()`'s own `hit = _touches_protected(prompt, detail)` call.
    #:     Every `.patch` here was searched for `_PROTECTED`: the only matches
    #:     are `gate-outcome.patch`'s CONTEXT lines around that call (`hit =`
    #:     and the `_audit` line below it), `no-auto-approve.patch`'s REMOVED
    #:     `if _touches_protected(prompt):`, and this patch's own lines. The
    #:     tuple itself, the `_touches_protected` body and `check()` are the
    #:     owner's text in every version of his file, so the walk cannot
    #:     rebuild them and invents their pre-image - 8 lines for one hunk and
    #:     7 for the other.
    #:   * There is no anchor to move to. Every patch that runs earlier in this
    #:     walk and touches this region (`gate-outcome.patch`,
    #:     `no-auto-approve.patch`) is itself materialised here, so the nearest
    #:     text an earlier patch really writes is `gate-entries.patch`'s and
    #:     `gate-action-name.patch`'s additions to `_TOOL_ACTIONS`, hundreds of
    #:     lines away. A hunk is materialised when its CONTEXT cannot be found,
    #:     and no context in this region can be found - which is why
    #:     `gate-push.patch`, `gate-outcome.patch` and
    #:     `rebuilt-patches/approval-notice.patch` are already in `by_patch`
    #:     for this same file.
    #:   * What it costs, said plainly: the walk cannot verify these two hunks
    #:     against the owner's file. `backend/test_gate_touches.py` covers that
    #:     from the other side - it runs the repository's published copy of the
    #:     gate and checks the patch applies to it and reverses back out - and
    #:     `jarvis-backend/jarvis_gate.py` holds the very lines the hunks
    #:     anchor on, so a fresh copy of the owner's file does too.
    #:
    #: A ratchet: it may still only go down.
    #:
    #: NOT RAISED for the rescued `gate-raise-rows.patch` (2026-10-13): it
    #: materialises NOTHING and this file still reads 25, which is why the pin
    #: is unchanged. That was worth measuring rather than assuming - the first
    #: two attempts at placing that patch both cost the walk, in two different
    #: ways, and both were caught by other suites rather than by this one:
    #:
    #:   * Placed after quiz-cloud.patch but BEFORE readpage.patch, its
    #:     `_NO_RULE_FROM_DENIAL` hunk (trailing context `read_web_page`, which
    #:     readpage.patch writes) could not match: materialised at the END of
    #:     the file, leaving `quiz_cloud_grade` TWICE in `_RISK`. Dead code -
    #:     test_gate_risk_words.py caught it.
    #:   * Placed after readpage.patch but BEFORE the handoff pair, it pushes
    #:     handoff-mode.patch's own `_NO_RULE_FROM_DENIAL` hunk - which anchors
    #:     on that same `quiz_cloud_grade` row, the owner's text - out of reach,
    #:     so THAT hunk is materialised past the set's closing brace and the two
    #:     handoff actions end up in no set at all. test_gate_denial_rule.py
    #:     caught that one. The count would have gone 25 -> 26 and looked
    #:     "honest" here; it was not, and the ratchet alone would not have said
    #:     so. Worth remembering: this pin is one signal among several, not the
    #:     safety net.
    #:
    #: It now sits after the handoff pair and before gate-touches.patch (see its
    #: entry in apply-patches.ps1), where both of its hunks apply to real
    #: context and nothing else moves.
    #:
    #: RAISED 2026-10-18, 25 -> 28, for gate-touches.patch's three new hunks and
    #: all are honest rather than drift: (1) DEF-012, gate_tool's prompt now
    #: carries the whole arguments so the PROTECTED rule can read a target past
    #: character 1,500; (2) I6, latch_taint now keeps a process-local latch when
    #: its own database write raises; (3) the same latch change's clear_taint
    #: hunk. All three sit on lines of the owner's original `jarvis_gate.py` -
    #: no patch in this walk writes them - so the walk must invent their
    #: pre-image. Verified rather than assumed: the hunks were extracted and
    #: `git apply --check`ed against this branch's published gate
    #: (`jarvis-backend/jarvis_gate.py`, which holds those lines in the state
    #: gate-touches.patch expects), and backend/test_gate_touches.py reruns
    #: patch forward/reverse against it. A ratchet: it may still only go down.
    #:
    #: RAISED 2026-10-20, 28 -> 31, for gate-touches.patch's blind-approval
    #: guards (review ruling 8.2 of FOR-GEMINI-COMPREHENSIVE-REVIEW-2026-10-20-
    #: LATE): pending-card deduplication in check()'s ask branch with its two
    #: helpers, and the `replaces` flag pending() carries to both apps. All
    #: three new hunks sit on lines of the owner's ORIGINAL jarvis_gate.py -
    #: the `import` block, the code above `def check(`, and check()'s own
    #: INSERT into the approvals table, which his file already had - and no
    #: earlier patch in this walk writes any of them, so the walk must invent
    #: their pre-image. Honest rather than drift, measured not assumed:
    #: `tools/check_patch_original_text.py` reads the same 8 hunks / 93 lines
    #: and was raised with them, and test_gate_touches.py applies the whole
    #: patch forwards and reverses it out of the published gate byte-for-byte.
    #: A ratchet: it may still only go down.
    #: RAISED 2026-10-21, 31 -> 32, for #700 (F-680-2, the long-detail digest
    #: fix): it adds a NINTH added hunk on the owner's ORIGINAL gate - the
    #: `_init` migration's `ALTER TABLE approvals ADD COLUMN target_digest
    #: TEXT` (with its guarded try/except), which no earlier patch in this walk
    #: writes - so the walk materialises 32 and `gate-touches.patch` reads 9 in
    #: `by_patch`. It is an added hunk, not drift, and the same change raised
    #: `tools/check_patch_original_text.py`'s pin to 9 hunks / 99 lines.
    #: A ratchet: it may still only go down.
    #: RAISED 2026-10-23, 32 -> 40, for `no-expiry-cards.patch` (the narrowed
    #: rescue #4: only pairing, an approval key and a restore may never
    #: expire). All EIGHT hunks are honest rather than drift - the patch is in
    #: `by_patch` at 8, and the walk reads exactly 32 without it (measured both
    #: ways with `materialised("jarvis_gate.py", patches)`).
    #:
    #: They are honest because every one anchors on the OWNER's own text, which
    #: this walk does not hold: the module docstring's "nobody answers before
    #: the timeout" paragraph, the APPROVAL_TIMEOUT block where the allow-list
    #: and `timeout_for` are defined, the stale-row sweep inside `_init()`
    #: (touched by no patch at all), `check()`'s deadline line and its wait
    #: loop, `pending()`'s `expires_in` block, and the insertion of
    #: `withdraw()` before `history()`. Not fixable by re-anchoring: there is no
    #: earlier patch to anchor to, and the alternative - editing the owner's
    #: gate by hand - is the thing these patches exist to avoid.
    #:
    #: The three jarvis_owner_check.py/devices.py halves cost this walk
    #: nothing that shows here: both files are shipped whole, never patched, so
    #: they are not targets this walk builds. The pin may come back down the
    #: day the walk seeds a target from `jarvis-backend/`, which is the base
    #: these patches are published against and the text every one of the nine
    #: pre-images is actually taken from.
    #: RAISED 2026-10-28, 40 -> 41, for the NINTH hunk the same patch gained
    #: when the owner reported "there is approval cards that are expired" on
    #: his phone: `pending()`'s own opening (`_init()` and the SELECT) is where
    #: the read-time sweep `_expire_overdue(c)` is now called, and that opening
    #: is the owner's text - no earlier patch in this walk writes it. The walk
    #: reads 41 and names `no-expiry-cards.patch` at 9 in `by_patch`; read
    #: exactly with `materialised("jarvis_gate.py", patches)`. Honest rather
    #: than drift, for the same reason as the eight above: there is no earlier
    #: patch to anchor to, and hand-editing the owner's gate is what these
    #: patches exist to avoid. A ratchet: it may still only go down.
    #: RAISED 2026-10-28, 41 -> 49, for `no-deadline-cards.patch` (the owner's
    #: ruling: "if there doesn't need to be a time limit don't have one"). Its
    #: eight OWN hunks cost nothing - they edit `no-expiry-cards.patch`'s own
    #: output, which this walk holds. The EIGHT it adds here read the owner's
    #: original gate: `_pending_card_id()`'s SELECT and loop, `check()`'s ask
    #: branch (`reused = False`, the INSERT's columns and values), its
    #: late-answer block after the wait, `pending()`'s opening, `decide()`'s
    #: body, the insertion point of `still_waiting()` and `withdraw()`'s
    #: docstring. The walk reads 49 and names it at 8 in `by_patch`; measured
    #: exactly with `materialised("jarvis_gate.py", patches)`. Honest for the
    #: same reason as the nine above. A ratchet: it may still only go down.
    #: RAISED 2026-10-30, 49 -> 50, for `show-card-timer.patch` (the owner's
    #: ruling: "if there is a card with a limited time of any kind, be sure to
    #: put the timer on it"). Its ONE extra hunk reads `pending()`'s own SELECT
    #: line - the column list the owner's gate already had - because the timer
    #: needs `waited_until` read off the row. No earlier patch in this walk
    #: writes that line: `approval-notice`, `approval-expiry`,
    #: `no-expiry-cards` and `no-deadline-cards` all add lines AFTER it (the
    #: notice, the field, the sweep's call) and none rewrites it, which is why
    #: `no-expiry-cards.patch` is pinned at 9 hunks for the same region. Its
    #: other two hunks rewrite docstrings `no-deadline-cards.patch` writes and
    #: cost nothing. Honest rather than drift, measured with
    #: `materialised("jarvis_gate.py", patches)` on that patch alone - the walk
    #: read 50 and named it at 1 in `by_patch` - and checked the other way by
    #: backend/test_gate_card_timer.py, which applies the whole three-patch
    #: stack to the published base with `git apply` (no fuzz) and imports the
    #: result.
    #:
    #: RAISED AGAIN the same day, 49 -> 53, for
    #: `unknown-risk-approvable.patch` (Gemini's Q2 ruling: an action with no
    #: risk row is approvable with maximum friction). FOUR of its five hunks
    #: are honest rather than drift - the patch is in `by_patch` at 4, 20
    #: lines, and the walk read 53 on that patch alone:
    #:
    #:   * the `_RISK` table's OPENING line and `# reading anything`, where the
    #:     eight rows are added. They are added at the TOP on purpose: the
    #:     table's END is different on a PC whose stack has run
    #:     (`chatbot-limits.patch` writes its own rows there) and on one where
    #:     it has not, and a hunk anchored there would apply to one and not the
    #:     other. The opening is the same in both, and no earlier patch writes
    #:     it, so the walk cannot rebuild it and invents those two lines;
    #:   * `_UNKNOWN_RISK`'s two lines at the table's end, beside the new
    #:     `UNCLASSIFIED_WARNING` sentence - the owner's text, which no patch
    #:     writes;
    #:   * `risk_for()`'s docstring and `check()`'s `tier = tiers.get(...)`
    #:     line, both the owner's own file.
    #:
    #: The fifth hunk (`notice_for()`'s body) anchors on approval-notice.patch's
    #: own block and costs nothing. Checked the other way by
    #: backend/test_gate_unknown_risk.py, which reverses the patch out of the
    #: published base and applies it forwards again byte for byte.
    #:
    #: MERGED ON THIS BRANCH: both patches write `jarvis_gate.py`, at different
    #: points, and both are in the stack here, so the two raises add up -
    #: 49 + 1 + 4 = 54, measured with `materialised("jarvis_gate.py", patches)`
    #: on the merged stack.
    #:
    #: RAISED 2026-10-31, 54 -> 55, for DEF-021's own fix:
    #: `unknown-risk-approvable.patch` gains a SIXTH hunk - `_tiers()` now
    #: layers the owner's explicit `[autonomy.tiers]` line OVER `_SYNTH_TIERS`,
    #: and a small `_file_tier_names()` sits beside it for `check()`'s
    #: forced-ask exemption. Its pre-image is the owner's own `_tiers()` code,
    #: which no earlier patch in this walk writes - the same honest reason the
    #: four hunks above cost their four. Measured, not argued:
    #: `materialised("jarvis_gate.py", patches)` reads 55 and `by_patch` names
    #: `unknown-risk-approvable.patch: 5`; backend/test_gate_unknown_risk.py
    #: proves the after-image is still the base, byte for byte. A ratchet: it
    #: may still only go down.
    #:
    #: RAISED 2026-11-01, 55 -> 58, for `web-search-grant.patch` (the owner's
    #: "full approval to search the web for this conversation"). ALL THREE of the
    #: hunks it had then read text only the owner's PC holds, and every one is
    #: honest rather than drift - no earlier patch writes any of it:
    #:
    #:   * the tail of the `if __name__` block, where one `_RISK.update({...})`
    #:     adds the two risk rows (3 lines). The END OF THE FILE is the only
    #:     place in this file that belongs to no earlier patch's hunk in either
    #:     tree. Written INSIDE `_RISK` the walk costs this patch one or two
    #:     hunks AND breaks something: at the table's END the preceding row is
    #:     `read_web_page` in the published base and `chatbot-limits.patch`'s
    #:     rows in this walk, so the walk pasted a second copy of the row
    #:     (backend/test_gate_risk_words.py caught it), and a hunk with no
    #:     trailing context avoided the duplicate but needs `git apply
    #:     --unidiff-zero`, which scripts/apply-patches.ps1 does not pass, so it
    #:     would not apply on the owner's PC; at the table's TOP the rows landed
    #:     between the very two lines `unknown-risk-approvable.patch` anchors on,
    #:     so that patch could no longer be reversed out of the base
    #:     (backend/test_gate_unknown_risk.py caught that);
    #:   * `_SAFE_KEYS`, which gains the one word "grant" so a grant's id
    #:     survives redaction (3 lines); the line is the owner's own;
    #:   * `_audit()`'s body, under which the three audit writers
    #:     (grant_made / granted / grant_ended) are added (8 lines). `_audit` is
    #:     the owner's own function and no patch touches it.
    #:
    #: RAISED 2026-11-01, 58 -> 59, for `web-search-grant.patch`'s FOURTH hunk
    #: (added the same day, after main's `gate-tool-actions-gap.patch` was
    #: merged): `_TOOL_ACTIONS` gains the two entries the two new tools need -
    #: `approve_web_search_for_conversation` -> `grant_web_search_conversation`
    #: and `stop_web_search_approval` -> `revoke_web_search_grant`. Without them
    #: `action_for_tool()` answers `unclassified_tool` for both, so "What can
    #: Jarvis reach" calls them unclassified and the card shown is not the one
    #: the tool raises - the very gap `gate-tool-actions-gap.patch` fixed for
    #: four tools, and `backend/test_gate_tool_actions.py` (merged from main)
    #: caught it the first time this branch met that test. The hunk's seven
    #: lines of pre-image are the owner's own table end (the four `_TOOL_ACTIONS`
    #: lines, the closing brace, the blank line and the `# Arguments that
    #: ESCALATE` comment). Its context is `gate-tool-actions-gap.patch`'s own
    #: four lines, so this patch must stay applied AFTER that one - it is, at
    #: position 164 to that patch's 163.
    #:
    #: Measured, not argued: `stand_in("jarvis_gate.py", stats=...)` reads 59 and
    #: `by_patch` names `handsfree.patch: 1` and `web-search-grant.patch: 3`
    #: (18 lines; both pinned by tools/check_patch_original_text.py - see the
    #: 2026-11-04 note below for why web-search fell from 4 hunks to 3).
    #: backend/test_web_search_grant.py
    #: applies the patch to the published base and reverses it byte for byte. A
    #: ratchet: it may still only go down.
    #:
    #: 60, RAISED from 59 on 2026-11-03 for `github-tools.patch`, and this is the
    #: honest case rather than drift. Its first version appended its two `.update`
    #: blocks at the very END of `jarvis_gate.py` and also read 60 - but that
    #: placement broke two other things: `unknown-risk-approvable.patch` runs
    #: earlier and materialises its own hunks at EOF, so the later patch invented
    #: the three lines it anchored on and re-added `revoke_web_search_grant` to
    #: `_RISK` (its last row wins; backend/test_gate_risk_words.py caught the
    #: duplicate), and appending after `web-search-grant.patch`'s block broke that
    #: patch's own reversal out of the published base (`git apply -R` needs its
    #: post-image to end at EOF; backend/test_web_search_grant.py caught it). The
    #: patch now sits immediately after `web-search-grant.patch` and BEFORE the
    #: `if __name__` block, anchoring on the end of `review()` and the `if
    #: __name__` opening - the owner's own text, which no patch in this walk
    #: writes. That costs this walk one hunk / 6 lines, which is why the pin moves
    #: to 60; `tools/check_patch_original_text.py`'s PIN records the same patch at
    #: (1, 6), and backend/test_github_tools.py reverses the patch out of the
    #: published base and applies it forward again byte for byte. A ratchet: it
    #: may still only go down.
    #: Measured, not argued: `stand_in("jarvis_gate.py", stats=...)` reads 60.
    #: `by_patch` names `web-search-grant.patch: 4` (21 lines in all, pinned by
    #: tools/check_patch_original_text.py). backend/test_web_search_grant.py
    #: applies the patch to the published base and reverses it byte for byte. A
    #: ratchet: it may still only go down.
    #:
    #: 2026-11-04, RAISED from 59 for `product-check.patch`: ONE hunk, 3 lines,
    #: and honest rather than drift - its context is the `if __name__` tail at
    #: the end of the owner's file, the same owner-only text web-search-grant.
    #: patch's own end-of-file hunk already reads, and no earlier patch in the
    #: stack writes a line of it. The patch has to sit BEFORE that one so
    #: unknown-risk-approvable.patch stays the last writer of jarvis_gate.py.
    #:
    #: 2026-11-05, RAISED from 60 to 61 for `handsfree.patch`, and it is the
    #: same honest shape as the line above: handsfree appends its rows at the
    #: END of the owner's file, at the SAME anchor product-check.patch uses, and
    #: both have to sit before web-search-grant.patch so
    #: unknown-risk-approvable.patch stays the last writer of jarvis_gate.py.
    #: Two patches cannot both be the end of the file, so whichever is applied
    #: second reads three lines only the owner's PC holds and materialises them
    #: - `by_patch` names BOTH (`product-check.patch: 1`, `handsfree.patch: 1`),
    #: which is 59 + 1 + 1 = 61. Measured, not argued: `stand_in(
    #: "jarvis_gate.py", stats=...)` reads 61. Putting the two in the only other
    #: order (handsfree first) measures the same 61 - the cost is the shared
    #: anchor, not the order - and backend/test_phone_app_allowlist.py pins
    #: handsfree immediately before web-search-grant.patch, so this is the one
    #: order that satisfies both. A ratchet: it may still only go down.
    #:
    #: LOWERED 2026-11-26, 61 -> 43, when `no-expiry-cards.patch`,
    #: `no-deadline-cards.patch` and `show-card-timer.patch` were RETIRED from
    #: the stack: the 2026-10-28 request-bounding machinery and the 2026-10-30
    #: card timer are now content of the published base
    #: (`jarvis-backend/jarvis_gate.py`), not patches, so the walk no longer
    #: holds those patches' hunks at all. Measured, not argued: `stand_in(
    #: "jarvis_gate.py", stats=...)` reads 43 and `by_patch` no longer names
    #: any of the three; the 18 hunks that left are exactly 9 + 8 + 1, the
    #: counts those patches were pinned at. The later patches that used to
    #: anchor on their output (`gate-touches.patch` and the rest) measure
    #: unchanged, which tools/check_patch_original_text.py's own run confirms.
    #: A ratchet: it may still only go down.
    "jarvis_gate.py": 43,
    #: 12, RAISED from 9 on 2026-10-28 for `learning-extract-reason.patch`
    #: (DEF-017), and ALL THREE hunks are honest rather than drift - the walk
    #: reads 12 and names it at 3. Its subject is `jarvis_extract._local_llm`'s
    #: `except Exception: return None`, the `body` dict it posts (the
    #: thinking-off flag, Gemini Edition-3 review F1: a hybrid reasoning model
    #: can spend a small budget in `thinking` and answer nothing) and the
    #: module-level record beside it: text of the OWNER's original file that no
    #: patch in this walk writes (the earlier extractor patches - memory-safety,
    #: memory-noise, decide-once, memory-intake - anchor inside `propose()` and
    #: `_init`, hundreds of lines away). Nothing to re-anchor to, and editing
    #: the owner's file by hand is what these patches exist to avoid. A ratchet:
    #: it may still only go down, and the day the walk seeds a target from
    #: `jarvis-backend/` these three go with the rest.
    "jarvis_extract.py": 12,
    "jarvis_models.py": 5,
    #: 2 -> 5 on 2026-11-02 for `skill-install-note.patch` (the skills menu's
    #: install card): its three hunks - install()'s signature, its docstring and
    #: the `_gate(...)` call it already makes - are the OWNER's own text, and no
    #: patch in this walk writes any of `jarvis_skills.install()`. That file is
    #: one of the five the patcher edits, so the walk has no stand-in for those
    #: lines and nothing earlier in the stack could have supplied them. Honest
    #: rather than drift, and pinned in tools/check_patch_original_text.py too
    #: (3 hunks / 22 lines); `backend/test_skill_menu.py` applies the patch to
    #: the published base forwards and reverses it back byte for byte. A
    #: ratchet: it may still only go down, and the day the walk seeds a target
    #: from `jarvis-backend/` this goes with the rest.
    #:
    #: RAISED 2026-11-05, 5 -> 6, for `packs-tamper-on-load.patch` (the pack
    #: manager's Q3 immutability rule). Its ONE hunk inserts the manifest check
    #: into `jarvis_skills.load()`, and its context - load()'s own "no SKILL.md"
    #: return and the `_read_index()` line under it - is the owner's original
    #: text, which no earlier patch writes. Honest rather than drift: the same
    #: file, the same reason, and pinned in tools/check_patch_original_text.py
    #: (1 hunk / 6 lines) as the twenty-fourth exception. A ratchet: it may
    #: still only go down.
    #: RAISED 2026-11-09, 6 -> 11, for `skill-scan-wiring.patch` (the F5 delivery
    #: route: the wave-12 skill-scan work lived in the published base and in no
    #: patch, so no patch run could carry it to a live install). Its FIVE hunks
    #: all read the OWNER's own `jarvis_skills.py` - `is_bundled_script()`'s tail
    #: and `vet()`'s opening and report dict, `install()`'s return,
    #: `_pin_skill()`'s end, `uninstall()`'s index write - and that file is one of
    #: the five the patcher edits, so the walk has no stand-in for those lines and
    #: nothing earlier in the stack could have written them. Honest rather than
    #: drift: the same file, the same reason, measured (not argued) by
    #: `_stack.materialised("jarvis_skills.py")`, whose `by_patch` names it at 5
    #: hunks / 33 lines. Pinned at the same 5 hunks / 33 lines in
    #: `tools/check_patch_original_text.py`. A ratchet: it may still only go down,
    #: and the day the walk seeds a target from `jarvis-backend/` this goes with
    #: the rest.
    #: RAISED 2026-12-15, 11 -> 16, for `skill-header-nesting.patch` (the
    #: SKILL.md header reader: an indented line in a Hermes or OpenClaw header
    #: no longer replaces a top-level field). FIVE of its six hunks read the OWNER's
    #: own `_parse_frontmatter` and `parse_skill` field reads, which no patch
    #: writes - honest, the same file and the same reason as the raise above,
    #: measured by `_stack.materialised("jarvis_skills.py")` at 5 hunks / 62
    #: lines and pinned at that in `tools/check_patch_original_text.py`.
    "jarvis_skills.py": 16,
}


def materialised(target: str, patches=None) -> dict:
    """What building `target`'s stand-in had to invent.

    {'target', 'hunks', 'materialised', 'by_patch', 'by_patch_lines'} -
    'materialised' is the count the RATCHET pins, 'by_patch' names the patches
    that needed it and 'by_patch_lines' says how many LINES of the owner's
    original text each of them read, so a failure can say which patch drifted
    and by how much. The two units disagree in the case that matters:
    `tools/check_patch_original_text.py` measured the pre-#472
    `cloud-say-yes.patch` at 1 hunk / 27 lines against the fixed one's
    1 hunk / 16 lines, so a hunk-count ratchet cannot see that break at all.
    Empty counts when git is missing (the stand-in could not be built at all,
    which the caller reports as a skip)."""
    stats = {}
    stand_in(target, patches, stats=stats)
    return stats


def order() -> list:
    """The patches apply-patches.ps1 applies, in its order, as paths under
    backend/: a patch the rebuilt modules supersede is its rebuilt-patches/
    half when it has one, and left out when it has none (the script always
    applies the halves, because it always copies the rebuilt modules in)."""
    ps1 = PS1.read_text(encoding="utf-8")
    start = ps1.index("$PATCHES = @(")
    names = [l.strip().strip("'") for l in ps1[start:ps1.index("\n)", start)].splitlines()
             if l.strip().startswith("'")]
    sup_start = ps1.index("$REBUILT_SUPERSEDES = @{")
    sup = set(re.findall(r"^\s*'([\w.-]+\.patch)'\s*=",
                         ps1[sup_start:ps1.index("\n}", sup_start)], re.M))
    out = []
    for n in names:
        if n in sup:
            if (HERE / "rebuilt-patches" / n).is_file():
                out.append("rebuilt-patches/" + n)
        else:
            out.append(n)
    return out


_AT = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


def hunks(patch_text: str, target: str) -> list:
    """[(hunk text with its @@ line, pre-image lines)] for `target` in a patch.

    A hunk ends when the line counts in its @@ header are used up, the way
    git reads it. It used to end only at the next header, so the empty line
    at the very end of a patch file was read as one more (blank) context
    line - and the last hunk of rebuilt-patches/memory-safety.patch, which
    ends the file, then asked for a blank line the file does not have, and
    no stand-in of jarvis_extract.py could be built (auto-learn.patch,
    2026-09-24)."""
    out, cur, on = [], None, False
    left = [0, 0]                      # old lines, new lines still to come
    for line in patch_text.replace("\r\n", "\n").split("\n"):
        if cur is not None and left[0] <= 0 and left[1] <= 0 and not line.startswith("\\"):
            cur = None
        if line.startswith("+++ ") and cur is None:
            on = line.split()[1] == "b/" + target
            continue
        if line.startswith(("--- ", "diff ", "index ")) and cur is None:
            continue
        if not on:
            continue
        m = _AT.match(line)
        if m and cur is None:
            cur = [[line], []]
            left = [int(m.group(1) or 1), int(m.group(2) or 1)]
            out.append(cur)
        elif cur is not None and line[:1] in (" ", "-", "+", "\\"):
            cur[0].append(line)
            if line[:1] in (" ", "-"):
                cur[1].append(line[1:])
                left[0] -= 1
            if line[:1] in (" ", "+"):
                left[1] -= 1
        elif cur is not None and line == "":
            # A blank context line some editors strip to nothing.
            cur[0].append(" ")
            cur[1].append("")
            left[0] -= 1
            left[1] -= 1
    return [("\n".join(h) + "\n", pre) for h, pre in out]


def _apply(git: str, d: Path, target: str, hunk: str, *extra: str, env: dict = None) -> bool:
    p = d / "one.patch"
    p.write_text(f"--- a/{target}\n+++ b/{target}\n{hunk}", encoding="utf-8")
    r = subprocess.run([git, "apply", *extra, "--include", target, str(p)], cwd=d,
                       capture_output=True, text=True, env=env)
    return r.returncode == 0


def stand_in(target: str, patches=None, *, replace: dict = None, stats: dict = None):
    """(text, log) - `target` after every patch in `patches` (default: the
    whole stack, order()). `replace` maps a patch name to other text to use
    for it (a rehearsal of an edited patch before it is committed). Returns
    (None, why) when git is missing or a hunk will not apply even to its own
    pre-image (a broken patch).

    `stats`, when given, is filled in with what the walk had to invent -
    {'target', 'hunks', 'materialised', 'by_patch'} - for the RATCHET above.
    Callers that do not ask for it are unaffected."""
    git = shutil.which("git")
    if not git:
        if stats is not None:
            stats.update(target=target, hunks=0, materialised=0, by_patch={},
                         by_patch_lines={})
        return None, ["git is not installed"]
    patches = order() if patches is None else list(patches)
    d = Path(tempfile.mkdtemp(prefix="jarvis-stack-"))
    # A scratch folder inside a git work tree makes every `git apply` below
    # resolve its paths against the repository root instead of `d` - and then a
    # bare `--include <name>` matches nothing while git still exits 0. See
    # _gitapply.py: this is what keeps a stand-in from coming back empty.
    env = _gitapply.env_for(git, d)
    log = []
    gaps = 0
    seen = 0
    by_patch = {}
    by_patch_lines = {}
    try:
        f = d / target
        f.write_text("", encoding="utf-8")
        for name in patches:
            text_of = (replace or {}).get(name)
            if text_of is None:
                text_of = (HERE / name).read_text(encoding="utf-8")
            for hunk, pre in hunks(text_of, target):
                seen += 1
                if _apply(git, d, target, hunk, env=env):
                    continue
                gaps += 1
                by_patch[name] = by_patch.get(name, 0) + 1
                by_patch_lines[name] = by_patch_lines.get(name, 0) + len(pre)
                text = f.read_text(encoding="utf-8")
                if text and not text.endswith("\n"):
                    text += "\n"
                f.write_text(text + f"{GAP} {gaps}\n" + "\n".join(pre) + "\n",
                             encoding="utf-8")
                if not _apply(git, d, target, hunk, env=env):
                    return None, log + [f"{name}: a hunk does not apply even to its own "
                                        f"pre-image:\n{hunk[:400]}"]
                log.append(f"{name}: materialised {len(pre)} line(s) of the original")
        text = f.read_text(encoding="utf-8")
        if seen and not text.strip():
            # The walk applied hunks and produced nothing: the stand-in is a
            # lie, and returning it would let a suite assert against "". Say so
            # instead - a review on 2026-10-08 lost an hour to exactly this.
            return None, log + [
                f"{target}: the walk applied {seen} hunk(s) and built an EMPTY file. "
                "`git apply` matched no path - usually a scratch folder inside a git "
                "work tree (see _gitapply.py)."]
        return text, log
    finally:
        if stats is not None:
            stats.update(target=target, hunks=seen, materialised=gaps,
                         by_patch=dict(by_patch),
                         by_patch_lines=dict(by_patch_lines))
        shutil.rmtree(d, ignore_errors=True)


def later_rewriting(name: str, needle: str, patches=None) -> list:
    """The patches after `name` in the stack whose added or removed lines
    mention `needle` - i.e. that rewrite `name`'s own lines. A new patch goes
    last, after every other; what matters for the one it follows is that it
    leaves that one's lines alone. [] when none does (or `name` is absent)."""
    patches = order() if patches is None else list(patches)
    if name not in patches:
        return []
    out = []
    for n in patches[patches.index(name) + 1:]:
        changed = "".join(l for l in (HERE / n).read_text(encoding="utf-8").splitlines(True)
                          if l.startswith(("-", "+")) and not l.startswith(("---", "+++")))
        if needle in changed:
            out.append(n)
    return out


def function_text(source: str, name: str):
    """One top-level `def name(` and its body, cut out by lines (a stand-in is
    fragments, not a module Python can parse). None unless there is exactly one."""
    lines = source.splitlines()
    starts = [i for i, l in enumerate(lines) if l.startswith(f"def {name}(")]
    if len(starts) != 1:
        return None
    out = [lines[starts[0]]]
    for line in lines[starts[0] + 1:]:
        if line and not line[0].isspace():
            break
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def fragment_with(source: str, needle: str):
    """The lines between the two "# gap" markers around `needle` - one piece
    of the original file with every patch's edits in it."""
    lines = source.splitlines()
    at = [i for i, l in enumerate(lines) if needle in l]
    if len(at) != 1:
        return None
    a = at[0]
    while a > 0 and not lines[a - 1].startswith(GAP):
        a -= 1
    b = at[0]
    while b + 1 < len(lines) and not lines[b + 1].startswith(GAP):
        b += 1
    return lines[a:b + 1]
