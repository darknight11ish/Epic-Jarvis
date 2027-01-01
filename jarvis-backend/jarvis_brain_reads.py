"""jarvis_brain_reads.py - the Brain's read-only routes (the Brain upgrades, and a chat's facts).

The owner's choice of 2026-09-28 (docs/RESEARCH-AUDIT-2026-09-28.md section
8, "Brain upgrades"); docs/JARVIS-API.md section 71 is the contract.

    GET /api/history/search?q=<words>&limit=<n>
        "Search what was said in old chats": the kept conversations whose
        messages hold every search word, newest first, each with a short
        snippet. jarvis_chat_log.ChatLog.search() does the work - it opens
        each kept turn IN MEMORY for this one search and keeps no index, no
        copy and no record of the words searched for.

    GET /api/memory/fact-history?id=<fact id>
        "History of this fact": every earlier (and later) version of one
        fact, oldest first. jarvis_memory.fact_history_view() does the work;
        an erased version never comes with its words.

    GET /api/memory/conversation-facts?conversation_id=<id>
        (2026-09-28; JARVIS-API section 79) "Facts this chat taught": the
        facts still in use whose meta says they were learned in that
        conversation, for History's "delete this chat" to offer forgetting
        them. jarvis_memory.conversation_facts_view() does the work. It
        forgets nothing: each ticked fact is then forgotten through the
        ordinary Forget route, one at a time.

    GET /api/memory/fact-chat?id=<fact id>
        (the chat audit, 2026-09-28) "Which chat did this fact come from?":
        for "Erase the words"'s "Also delete the chat it came from", which
        now names that chat - its title and when - before asking, and does
        not offer to delete a chat that is not on record. The fact's own
        meta names the conversation; jarvis_chat_log.brief() gives its
        title without opening a message. It deletes nothing.

    GET /api/tools/history
        (2026-12-27) "Which tools were on, off, used or not used?": every
        tool with its switch, how often it ran in the last 90 days and the
        latest on/off changes, read from the log (jarvis_skill_discovery
        .tool_history). Names, counts and times - no words from any chat.
        Withheld under App lock or the hidden lists, like the rest.

    GET /api/guardian/snapshots?limit=<n>
    GET /api/guardian/diff?path=<file>&sha_before=<sha256>
        (2026-10-18, LM-2A; JARVIS-API section 140) "What did Atlas change,
        and what did this file look like before?": the file guardian's own
        journal (newest first, one bounded page) and the bounded unified diff
        jarvis_file_guardian.diff_versions() already works out. They READ the
        store only - no restore, no write, no file contents and no blob bytes
        beyond the diff itself, which the module already bounds to
        MAX_DIFF_BYTES. Since 2026-12-12 the owner's paired phone may read
        them too (the owner's ruling: file history on the phone, replacing
        the 2026-10-18 this-PC-only rule); the token and origin checks still
        come first. Since 2026-10-20 (Q1) these two routes also accept
        `?app_locked=1` / `?hide_memory_lists=1`: when either is set - or the
        trusted live state says locked - the answer is the honest withheld
        marker with an empty page/diff, and the journal or the difference is
        never read. A flag can only ADD withholding; it can never unlock.
        JARVIS-API section 140 says the live HUD must eventually pass state.

    POST /api/guardian/restore  {"path": <file>, "sha_before": <sha256>}
        (2026-10-18, LM-2B; JARVIS-API section 140.4) "Put that version
        back": the ONE route here that writes. It calls
        jarvis_file_guardian.restore_version(), which asks the EXISTING
        `undo_action` card through the real `jarvis_gate.check()` - no new
        tier, no second permission model - saves the version here now and a
        NEW receipt BEFORE the write (so the existing Undo reverses the
        restore), refuses a link, a path outside the allowed folders or a
        version no longer in the store, and changes nothing when the card is
        denied, times out or cannot be raised. It is POST-only (there is no
        GET form). Since 2026-12-12 the paired phone may ask too: the same
        card is raised either way, and nothing is put back until a person
        answers it.

    GET /api/people/dossier?name=<the owner's own word for them>
        (2026-10-18, LM-4; JARVIS-API section 143) "Who is this, before I meet
        them?": one person's read-only dossier from jarvis_people_crm - saved
        facts, kept chat turns, mail headers, open to-dos and the next shared
        event, as the module already builds it. The module owns every privacy
        rule: the apps withhold it whole while the hidden lists or App lock are
        on, and the route itself is this PC's only - another device is refused
        before the name is read or the module imported. Since 2026-10-20 (Q1)
        the route also passes `?app_locked=1` / `?hide_memory_lists=1` into
        that builder's own withheld path (flags can only ADD withholding; a
        False cannot unlock). A read: no card, no model, nothing stored.

    GET /api/pc/help
        (2026-09-28; JARVIS-API section 84) "PC help": five plain answers
        about this PC - why it is slow, how full the drives are, what is using
        the graphics card, how hot it is, when it last restarted.
        jarvis_pc_help.read() does the work, on this PC only; the program
        names in it are never logged or kept. It changes nothing.

    GET /api/today/cockpit
        (GTD-2, 2026-10-18) the Today board: due reminders from the one
        scheduler, the first open step of each active goal and project work
        list, and the owner-words-only "you said you would" proposals.
        jarvis_today.handle_cockpit() does the work; it creates nothing.
        `?hidden=1` withholds every word (an app whose private lists are
        hidden or App lock is on asks for it that way), and the desktop ALSO
        blanks the same sections in Rust. Read-only.

    GET /api/selection
        (2026-10-18; JARVIS-API section 141, Pillar 24-B) "What did I
        highlight?": the text the owner has selected in the window in front,
        for the Atlas bar's own chip. jarvis_ui_control.read_selection() does
        the work and its dict is passed back UNCHANGED - text, app name,
        chars, truncated, scrubbed, or its own plain refusal. The screen's
        privacy rules are that module's, not a second copy. TWO THINGS ARE
        THIS MODULE'S: the request must come from THIS PC (a phone on the
        same Tailnet is refused before anything is read), and an older backend
        answered with the same refusal shape and a sentence saying to update.
        It is a read: no card, nothing stored, no model, no route to a phone.

All of them are READS for the apps' Brain screens, behind the pairing token
and the origin check like every memory and history read. None is a tool: nomodel and no chat turn can call them (jarvis_agent.py offers nothing that
reaches here), so what they return never reaches the AI model. None writes
anything. The one read here that is not personal is `GET /api/recent-changes`
(Task-50, Wave 12): the Brain's "What's new in Atlas" pane renders the
generated `jarvis_recent_changes.py` module - the same bullets the chat's
"what changed in your last update?" answer reads - so the screen quotes the
project's own record and never invents a change or a version.
"Widgets you describe" (2026-09-28; JARVIS-API section 86) rides on this
module's install() too, so it needs no patch of its own: install() also
calls jarvis_widgets.install(), which wraps do_GET and do_POST for the
/api/widgets routes (the list, one widget filled in, and the draft, add,
discard and delete POSTs) behind the same token and origin checks. Without
jarvis_widgets.py the banner says so and those routes are simply not there.

Wired the same way as jarvis_news.py and jarvis_sources.py: install() wraps
the server's Handler.do_GET before anything listens, answers these two
paths, and passes every other request to the original, untouched
(brain-reads.patch is that one call). Without this module, or with an older
jarvis_chat_log.py / jarvis_memory.py that lacks the functions, each route
answers 501 with a sentence saying to update, and nothing else changes.
"""
from __future__ import annotations

import json
import re
import time
from urllib.parse import parse_qs, urlsplit

SEARCH_PATH = "/api/history/search"
FACT_HISTORY_PATH = "/api/memory/fact-history"
CONVERSATION_FACTS_PATH = "/api/memory/conversation-facts"
PC_HELP_PATH = "/api/pc/help"
FACT_CHAT_PATH = "/api/memory/fact-chat"
#: The file guardian's history, read-only (LM-2A): the journal page and the
#: bounded diff. Restore is NOT here - it overwrites a file and waits for its
#: own gated slice.
GUARDIAN_SNAPSHOTS_PATH = "/api/guardian/snapshots"
GUARDIAN_DIFF_PATH = "/api/guardian/diff"
#: GTD-2 (2026-10-18): the Today board. The route lives in jarvis_today.py;
#: this module is only the door the server already wraps, so it needs no
#: patch of its own.
COCKPIT_PATH = "/api/today/cockpit"
#: The owner's highlighted text, read from THIS PC for the Atlas bar's own
#: chip (Pillar 24-B). Desktop-only: a request from another device is refused
#: before anything is read (see `handle_get`'s `peer`/`local`).
SELECTION_PATH = "/api/selection"
#: "Which tools were on, off, used or not used" (the owner's question of
#: 2026-12-27): names, counts and times from the log. Never words.
TOOL_HISTORY_PATH = "/api/tools/history"
TOOL_HISTORY_DAYS = 90
TOOL_CHANGES_SHOWN = 30
TOOL_HISTORY_NOTE = ("Counts what the AI model asked for. Answers that needed no "
                     "AI model, and changes made by editing the settings file, are "
                     "not listed.")
#: One person's dossier (Pillar 16's read-only builder, #540's module), opened
#: by clicking a person in the apps' "People and things" (LM-4). A GET; the
#: module is the authority on the answer and on its own privacy rule.
PEOPLE_DOSSIER_PATH = "/api/people/dossier"
#: "What's new in Atlas" (Task-50, Wave 12): the Brain's Tutorials tab renders
#: the generated `jarvis_recent_changes.py` module - the same bullets the chat's
#: "what changed in your last update?" answer reads. A READ: nothing is written,
#: no card, no model. The module is the authority on the words; this route only
#: carries them (and says so when there are none) rather than letting a screen
#: invent a list. See `_recent_changes_answer`.
RECENT_CHANGES_PATH = "/api/recent-changes"
#: Pinned messages (2026-12-15; JARVIS-API section 18.8): the list of every
#: pinned message, and the one write that pins or unpins one. Both live in
#: jarvis_chat_log.py; they are answered through this module's door because it
#: already wraps the server without a patch, the way the search above is -
#: chat-history.patch's own route list is left exactly as it is.
MESSAGE_PINS_PATH = "/api/history/message-pins"
MESSAGE_PIN_PATH = "/api/history/message-pin"
TEXTS_PATH = "/api/texts"
PHONE_TEXTS_PATH = "/api/phone/texts"
VOICE_STATS_PATH = "/api/voice-stats"
VOICE_STATS_DELETE_PATH = "/api/voice-stats/delete"
VOICE_STATS_PHONE_PATH = "/api/voice-stats/phone"
VOICE_STATS_RECORDING_PATH = "/api/voice-stats/recording"
PATHS = (SEARCH_PATH, FACT_HISTORY_PATH, CONVERSATION_FACTS_PATH, PC_HELP_PATH,
         FACT_CHAT_PATH, COCKPIT_PATH, GUARDIAN_SNAPSHOTS_PATH,
         GUARDIAN_DIFF_PATH, SELECTION_PATH, PEOPLE_DOSSIER_PATH,
         RECENT_CHANGES_PATH, MESSAGE_PINS_PATH, TEXTS_PATH, TOOL_HISTORY_PATH,
         VOICE_STATS_PATH)

UPDATE = ("This PC's Atlas is missing part of this feature. Run apply-patches.ps1 on the PC "
          "to update it.")

#: The dossier's own refusals, in the shape `jarvis_people_crm` answers with
#: (the page renders `why`). No dossier word, name included, is ever added.
PEOPLE_NOT_THIS_PC = ("Reading a person's dossier is for this PC only, so "
                      "nothing was read.")
PEOPLE_EMPTY_NAME = "Say whose dossier to put together - a name."


def _dossier_refusal(why: str, words: str) -> dict:
    """A refusal in the dossier's own shape, with no name and nothing read."""
    # `why` is the PLAIN SENTENCE, exactly as jarvis_people_crm's own refusals
    # write it (`EMPTY_NAME`, the two withheld sentences): the page renders
    # `why` and never has to know a route-level code.
    return {"ok": False, "withheld": False, "why": words, "name": "",
            "private": True, "made": 0.0, "states": {}, "read": [],
            "text": words}


#: One page of guardian history: newest first, 50 by default, 200 at most. The
#: answer never carries the whole journal, however long it has grown.
DEFAULT_SNAPSHOTS = 50
MAX_SNAPSHOTS = 200
MAX_PATH_CHARS = 4096
MAX_RECEIPT_CHARS = 120
MAX_REASON_CHARS = 200

#: The one WRITE route: a restore overwrites a file, so it is POST-only and
#: asked through the EXISTING undo_action card. There is no GET form, and the
#: request body is small on purpose.
GUARDIAN_RESTORE_PATH = "/api/guardian/restore"
MAX_BODY_BYTES = 16 * 1024
#: The phone's texts answer is bigger than the other bodies (jarvis_texts).
MAX_TEXTS_BYTES = 128 * 1024

#: The two POSTs this module answers: the Today board's said-I'd-do switch
#: (GTD-2; no PC-only rule) and the guardian's one WRITE route (a restore,
#: behind the EXISTING undo_action card; from the phone too since 2026-12-12).
#: The message pin route (MESSAGE_PIN_PATH) joined 2026-12-12.
POST_PATHS = (COCKPIT_PATH, GUARDIAN_RESTORE_PATH, MESSAGE_PIN_PATH,
              PHONE_TEXTS_PATH, VOICE_STATS_DELETE_PATH, VOICE_STATS_PHONE_PATH,
              VOICE_STATS_RECORDING_PATH)

#: The POST routes whose refusals are a plain {"ok": false} (the others are
#: the file guardian's restore, which answers in its own shape).
JSON_POSTS = (COCKPIT_PATH, MESSAGE_PIN_PATH, PHONE_TEXTS_PATH,
              VOICE_STATS_DELETE_PATH, VOICE_STATS_PHONE_PATH,
              VOICE_STATS_RECORDING_PATH)


def _from_this_pc(peer, local) -> bool:
    """Is this request from this PC? Fails CLOSED: no helper, no answer.

    `jarvis_owner_check.from_this_pc` is the project's one answer to this
    question, and it treats loopback and this PC's own addresses as here - so
    a program on the PC can ask, and a phone on the same private network
    cannot.
    """

    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:
        return False


SELECTION_NOT_THIS_PC = (
    "Reading what is highlighted on this PC is for this PC only, so "
    "nothing was read.")
def _guardian_refusal(why: str, words: str, path: str) -> dict:
    """A refusal in the SAME shape that route's success answer has."""
    if path == GUARDIAN_SNAPSHOTS_PATH:
        return {"ok": False, "refused": True, "why": why, "snapshots": [],
                "count": 0, "total": 0, "limit": 0, "more": False, "usage": {},
                "words": words}
    return {"ok": False, "refused": True, "why": why, "path": "", "diff": "",
            "truncated": False, "binary": False, "same": False,
            "before_sha256": "", "after_sha256": "", "words": words}


def _flag(value) -> bool:
    """One query flag: only "1"/"true"/"yes"/"on" (any case) counts.

    A flag can only ADD withholding; `app_locked=0` is not an unlock key.
    Kept local so this module still answers safely if jarvis_private_view is
    missing from an older install (the helper is the authority when present).
    """
    try:
        return str(value or "").strip().lower() in ("1", "true", "yes", "on")
    except Exception:
        return False


def _lock_view(params) -> dict:
    """The merged lock answer for one GET, from jarvis_private_view.

    The helper ORs the trusted live state and the request flags, so a request
    can only make the answer more private. With no helper (older backend), the
    same two flags are ORed here and an absent state still means unlocked.
    """
    app_locked = _flag(_param(params, "app_locked"))
    hide_memory_lists = _flag(_param(params, "hide_memory_lists"))
    try:
        import jarvis_private_view as private_view
        return private_view.effective(app_locked=app_locked,
                                      hide_memory_lists=hide_memory_lists)
    except Exception:
        locked = app_locked or hide_memory_lists
        why = ("Hidden while App lock is on." if app_locked else
               'Hidden while "Hide memory lists and chat history" is on.'
               if hide_memory_lists else "")
        return {"app_locked": app_locked, "hide_memory_lists": hide_memory_lists,
                "locked": locked, "why": why}


def _guardian_withheld(words: str, path: str, limit: int = 0) -> dict:
    """The guardian's own answer shape, carrying nothing but the marker.

    Deliberately the same keys as a success/refusal answer so an app that
    already renders these routes needs no new branch: `snapshots`/`diff` are
    empty, every path/name/reason is "", and `why` is the one honest sentence.
    """
    if path == GUARDIAN_SNAPSHOTS_PATH:
        return {"ok": False, "withheld": True, "refused": False, "why": words,
                "snapshots": [], "count": 0, "total": 0, "limit": limit,
                "more": False, "usage": {}, "words": words}
    return {"ok": False, "withheld": True, "refused": False, "why": words,
            "path": "", "diff": "", "truncated": False, "binary": False,
            "same": False, "before_sha256": "", "after_sha256": "",
            "words": words}


def _param(params, name: str) -> str:
    try:
        return str((params.get(name) or [""])[0])
    except Exception:
        return ""


def _safe_text(value, limit: int) -> str:
    """One line of a value from the journal, cut to a bound. Never raises."""
    try:
        text = str(value or "")
    except Exception:
        return ""
    return " ".join(text.split())[:limit]


def _safe_usage(usage) -> dict:
    """Only the numbers and words usage() already answers - never its blob map."""
    if not isinstance(usage, dict):
        return {}
    out = {}
    for key in ("blob_bytes", "blobs", "quota_bytes", "pinned", "over_quota", "words"):
        value = usage.get(key)
        if isinstance(value, str) or isinstance(value, (int, float)) or isinstance(value, bool):
            out[key] = value
    return out


def _label(path: str) -> str:
    """The short name a drawer shows; the full path is carried beside it."""
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or path


def _snapshot_page(query: str, read_rows, read_usage) -> tuple:
    """(status, answer) for GET /api/guardian/snapshots?limit=<n>.

    Newest first, one bounded page, every field read from the module's own
    journal. A row this route cannot mean (no path, no sha256) is skipped
    rather than guessed at. It never opens a blob and never touches a file.
    """
    params = parse_qs(query or "", keep_blank_values=True)
    raw = _param(params, "limit").strip()
    if raw:
        try:
            limit = int(raw)
        except (TypeError, ValueError):
            limit = 0
        if limit < 1 or limit > MAX_SNAPSHOTS:
            return 400, _guardian_refusal(
                "bad_limit",
                f"The page size must be a whole number from 1 to {MAX_SNAPSHOTS}.",
                GUARDIAN_SNAPSHOTS_PATH)
    else:
        limit = DEFAULT_SNAPSHOTS
    # The privacy decision runs BEFORE read_rows(): a locked or hidden view
    # never opens the journal, so there is nothing to leak even by accident.
    view = _lock_view(params)
    if view["locked"]:
        return 200, _guardian_withheld(view["why"], GUARDIAN_SNAPSHOTS_PATH, limit)
    try:
        found = read_rows()
    except Exception as exc:
        return 500, _guardian_refusal(
            "unreadable",
            f"The file guardian's history could not be read ({type(exc).__name__}).",
            GUARDIAN_SNAPSHOTS_PATH)
    entries = []
    for order, row in enumerate(found if isinstance(found, list) else []):
        if not isinstance(row, dict):
            continue
        shown = _safe_text(row.get("path"), MAX_PATH_CHARS)
        sha = _safe_text(row.get("before_sha256"), 64).lower()
        if not shown or not sha:
            continue
        stamp = row.get("timestamp")
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
            stamp = 0.0
        size = row.get("size")
        size = (int(size) if isinstance(size, int) and not isinstance(size, bool)
                and size >= 0 else 0)
        entries.append((float(stamp), order, {
            "path": shown,
            "label": _label(shown),
            "before_sha256": sha,
            "size": size,
            "timestamp": float(stamp),
            "when": (time.strftime("%Y-%m-%d %H:%M", time.localtime(float(stamp)))
                     if stamp > 0 else ""),
            "reason": _safe_text(row.get("reason"), MAX_REASON_CHARS),
            "receipt_id": _safe_text(row.get("receipt_id"), MAX_RECEIPT_CHARS),
        }))
    entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
    total = len(entries)
    page = [entry for _stamp, _order, entry in entries[:limit]]
    try:
        usage = _safe_usage(read_usage())
    except Exception:
        usage = {}
    if not total:
        words = "No saved versions yet: Atlas has not overwritten a file it keeps a copy of."
    else:
        words = (f"Showing the {len(page)} most recent of {total} saved version(s). "
                 "Only this PC's own guardian store is read.")
    return 200, {"ok": True, "refused": False, "why": "", "count": len(page),
                 "total": total, "limit": limit, "more": total > limit,
                 "snapshots": page, "usage": usage, "words": words}


def _diff_answer(query: str, differ) -> tuple:
    """(status, answer) for GET /api/guardian/diff?path=<file>&sha_before=<sha>.

    The module's own answer is passed back UNCHANGED: its own allowed-folder
    rules, its own sha check, its own MAX_DIFF_BYTES bound and its own plain
    refusals. This route only refuses a missing/oversized pair of inputs.
    """
    params = parse_qs(query or "", keep_blank_values=True)
    path = _param(params, "path").strip()
    sha = _param(params, "sha_before").strip()
    if not path or not sha:
        return 400, _guardian_refusal(
            "bad_request",
            "Say which file and which saved version (path and sha_before).",
            GUARDIAN_DIFF_PATH)
    if len(path) > MAX_PATH_CHARS or len(sha) > 64:
        return 400, _guardian_refusal(
            "bad_request", "That path or saved version is too long to be one.",
            GUARDIAN_DIFF_PATH)
    # BEFORE differ(): the diff is computed from the file and the saved
    # version, so a locked view must not even work it out. The path the
    # request sent is not echoed back in the withheld answer.
    view = _lock_view(params)
    if view["locked"]:
        return 200, _guardian_withheld(view["why"], GUARDIAN_DIFF_PATH)
    answer = differ(path, sha)
    if not isinstance(answer, dict):
        return 500, _guardian_refusal(
            "unreadable", "The difference could not be worked out.", GUARDIAN_DIFF_PATH)
    return 200, dict(answer)          # the module's own answer, unchanged

def _selection_refusal(why: str, words: str) -> dict:
    """A refusal in the SAME shape `jarvis_ui_control.read_selection` returns."""
    return {"ok": False, "refused": True, "why": why, "text": "", "app": "",
            "chars": 0, "truncated": False, "scrubbed": False, "words": words}


def _restore_refusal(why: str, words: str) -> dict:
    """A refusal in the shape the restore route's answer has."""
    return {"ok": False, "refused": True, "why": why, "path": "",
            "receipt_id": "", "words": words}


def _restore_answer(body, restore, *, gate=None) -> tuple:
    """(status, answer) for POST /api/guardian/restore's body.

    The module's own answer is passed back UNCHANGED - its own allowed-folder
    and saved-version checks (BEFORE any card), its own undo_action card and
    its own both-sides receipts. This route only refuses a body that is not
    the two strings the module takes, and never names a gate over the wire:
    the HTTP wrapper calls this with `gate=None`, so restore_version() uses
    the real jarvis_gate.check() exactly as its own docstring says.
    """
    if not isinstance(body, dict):
        return 400, _restore_refusal(
            "bad_request", "Send a JSON object with path and sha_before.")
    try:
        path = str(body.get("path") or "").strip()
    except Exception:
        path = ""
    sha = _safe_text(body.get("sha_before"), 64).lower()
    if not path or not sha:
        return 400, _restore_refusal(
            "bad_request", "Say which file and which saved version (path and sha_before).")
    if len(path) > MAX_PATH_CHARS:
        return 400, _restore_refusal(
            "bad_request", "That path is too long to be one file on this PC.")
    answer = restore(path, sha, gate=gate)
    if not isinstance(answer, dict):
        return 500, _restore_refusal("unreadable", "The version could not be put back.")
    return 200, dict(answer)


def _chat_log_route(how: str, path: str, arg) -> tuple:
    """Pinned messages (section 18.8): hand the request to jarvis_chat_log,
    which owns the store and every rule about it. A PC whose
    jarvis_chat_log.py predates pins answers 501 with the update sentence;
    one without chat history at all answers 503, like the other History
    routes."""
    try:
        import jarvis_chat_log
    except Exception:
        return 503, {"ok": False,
                     "error": "Chat history is not installed on this PC, so no "
                              "message can be pinned.",
                     "message": "Chat history is not installed on this PC, so no "
                                "message can be pinned."}
    if getattr(jarvis_chat_log, "MESSAGE_PIN_PATH", None) != MESSAGE_PIN_PATH:
        return 501, {"ok": False, "error": "update", "message": UPDATE}
    try:
        if how == "get":
            return jarvis_chat_log.handle_get(path, arg)
        return jarvis_chat_log.handle_post(path, arg)
    except Exception as exc:
        return 500, {"ok": False, "error": type(exc).__name__,
                     "message": "The pinned messages could not be read or changed."}


def handle_post(path: str, body, *, peer=None, local=None, gate=None) -> tuple:
    """(http status, reply) for one of POST_PATHS. Never raises.

    `gate` exists for IN-PROCESS callers and the suite to hand in a stand-in
    card; the HTTP wrapper never passes one, so a real request always goes
    through the module default - the real jarvis_gate.check(). A caller cannot
    name a gate over the wire, and there is no argument that skips it.
    """
    if path == COCKPIT_PATH:
        try:
            import jarvis_today
        except Exception:
            return 503, {"available": False, "why": UPDATE}
        handler = getattr(jarvis_today, "handle_cockpit_post", None)
        if handler is None:
            return 501, {"ok": False, "error": UPDATE}
        try:
            return handler(body)
        except Exception as exc:
            return 500, {"ok": False, "error": type(exc).__name__}
    if path == VOICE_STATS_DELETE_PATH:
        # The owner's own button on the stats page: numbers only are lost.
        try:
            import jarvis_speed
            return jarvis_speed.clear()
        except Exception as exc:
            return 503, {"ok": False, "error": type(exc).__name__}
    if path == VOICE_STATS_RECORDING_PATH:
        # Off at once; on raises one card (the owner's opt-in rule).
        try:
            import jarvis_speed
            enabled = body.get("enabled") if isinstance(body, dict) else None
            return jarvis_speed.request_recording(enabled, gate=gate)
        except Exception as exc:
            return 503, {"ok": False, "error": type(exc).__name__}
    if path == VOICE_STATS_PHONE_PATH:
        try:
            import jarvis_voice_flow
            return jarvis_voice_flow.phone_timing(body)
        except Exception as exc:
            return 503, {"ok": False, "error": type(exc).__name__}
    if path == MESSAGE_PIN_PATH:
        return _chat_log_route("post", path, body)
    if path == PHONE_TEXTS_PATH:
        # The phone's answer to a `texts_request` (jarvis_texts.py): taken only
        # while this PC is waiting for that very id.
        try:
            import jarvis_texts
        except Exception:
            return 503, {"ok": False, "error": UPDATE}
        try:
            return jarvis_texts.phone_answer(body)
        except Exception as exc:
            return 500, {"ok": False, "error": type(exc).__name__}
    if path != GUARDIAN_RESTORE_PATH:
        return 404, {"error": "no such route"}
    try:
        import jarvis_file_guardian as engine
    except Exception:
        return 501, _restore_refusal("update", UPDATE)
    restore = getattr(engine, "restore_version", None)
    if not callable(restore):
        return 501, _restore_refusal("update", UPDATE)
    try:
        return _restore_answer(body, restore, gate=gate)
    except Exception:
        return 500, _restore_refusal("unreadable", "The version could not be put back.")


#: How much of one change and of the module's own empty-record sentence this
#: route carries. The generated module writes one sentence per change; these
#: are bounds on a read, not a second editing of the record.
MAX_RECENT_BULLET_CHARS = 400
MAX_RECENT_BULLETS = 20

#: The machine-readable name of the record this read carries, for the answer's
#: `source` field (JARVIS-API section 206). Kept as its own constant rather than
#: a literal beside the answer's plain words: it names a module, not something
#: the owner reads.
SOURCE_NAME = "jarvis_recent_changes.py"


def _recent_changes_answer() -> tuple:
    """(status, answer) for "What's new in Atlas", from the module itself.

    Never invents a list. Three honest answers:

      * the module is here and has bullets -> 200, `available: true`, the
        bullets in the record's own order (newest first);
      * the module is here and is empty -> 200, `available: true`, an empty
        `bullets`, and the module's OWN `NO_RECORD_WORDS` as `empty_words`; the
        screen prints that sentence instead of a list;
      * the module is not installed here -> 501, `available: false`, the same
        "run apply-patches.ps1" sentence every other missing read uses.

    `version()` is the VERSION beside the module, read by the module at answer
    time - never a number this route or a screen keeps for itself.
    """
    try:
        import jarvis_recent_changes as RC
    except Exception:
        return 501, {"ok": False, "available": False, "why": UPDATE,
                     "version": "", "bullets": [], "empty_words": ""}
    try:
        import jarvis_changelog
        dated = jarvis_changelog.days()
    except Exception:
        dated = []          # an older PC, or unreadable: the plain list stands
    try:
        version = str(RC.version() or "")[:80]
        bullets = []
        for item in RC.bullets(limit=MAX_RECENT_BULLETS) or ():
            words = str(item or "").strip()
            if words:
                bullets.append(words[:MAX_RECENT_BULLET_CHARS])
        empty = str(getattr(RC, "NO_RECORD_WORDS", "") or "").strip()
    except Exception:
        return 500, {"ok": False, "available": False,
                     "why": "The changes could not be read, so nothing was returned.",
                     "version": "", "bullets": [], "empty_words": ""}
    return 200, {"ok": True, "available": True, "version": version,
                 "bullets": bullets, "days": dated,
                 "empty_words": empty[:MAX_RECENT_BULLET_CHARS],
                 "source": SOURCE_NAME}


def tool_history_view(params, *, history=None, enabled=None, known=None,
                      label=None, logging=None) -> tuple:
    """(status, reply) for GET /api/tools/history: every tool with whether it
    is on, how often it ran in the last 90 days, and the latest on/off changes.
    The keyword arguments are for tests."""
    view = _lock_view(params)
    if view.get("locked"):
        return 200, {"ok": False, "withheld": True, "why": view.get("why") or "",
                     "tools": [], "changes": []}
    try:
        import jarvis_asks_first as AF
        if history is None:
            import jarvis_skill_discovery as SD
            history = SD.tool_history(TOOL_HISTORY_DAYS)
        if enabled is None:
            enabled = AF.tools_enabled_set()
        if known is None:
            import jarvis_agent as AG
            known = [n for n in AG.TOOLS if n not in AG.COMBINED_TOOLS]
        label = label or AF.tool_label
        if logging is None:
            import jarvis_framework as fw
            logging = fw.logging_enabled() if hasattr(fw, "logging_enabled") else True
    except Exception as exc:                                 # noqa: BLE001
        return 503, {"ok": False, "error": f"Tool history is not available on this PC "
                                           f"({type(exc).__name__})."}

    def members(name: str) -> tuple:
        """A group switch ("the GitHub tools") in an older log line."""
        try:
            if AF.real_tool(name) == AF.GITHUB_TOOLS_GROUP:
                return tuple(AF.GITHUB_TOOLS)
            return tuple(AF.tools_many_names(name)) or (AF.real_tool(name),)
        except Exception:                                    # noqa: BLE001
            return (name,)

    changes: list = []
    newest: dict = {}
    for row in history.get("switches") or []:
        for name in members(row["tool"]):
            before = newest.get(name)
            # One change can be in the log twice: its own line and the card's.
            if before and before["on"] == row["on"] and row["t"] - before["at"] < 10:
                continue
            item = {"at": row["t"], "tool": name, "label": label(name), "on": row["on"]}
            newest[name] = item
            changes.append(item)
    used = history.get("tools") or {}
    names = list(known) + sorted(n for n in used if n not in set(known))
    rows = []
    for name in names:
        got = used.get(name) or {}
        rows.append({"tool": name, "label": label(name), "on": name in enabled,
                     "used": got.get("used", 0), "failed": got.get("failed", 0),
                     "not_run": got.get("not_run", 0), "last_used": got.get("last_used"),
                     "changed": (newest.get(name) or {}).get("at")})
    rows.sort(key=lambda r: (-(r["last_used"] or 0), not r["on"], r["label"].lower()))
    return 200, {"ok": True, "withheld": False, "days": TOOL_HISTORY_DAYS,
                 "logging": bool(logging), "note": TOOL_HISTORY_NOTE, "tools": rows,
                 "changes": changes[::-1][:TOOL_CHANGES_SHOWN]}


def handle_get(path: str, query: str = "", *, peer=None, local=None) -> tuple:
    """(http status, reply) for one of PATHS. Never raises.

    `peer` and `local` are the request's own socket addresses, handed in by
    `install()`; the dossier and the selection read use them to refuse
    another device BEFORE they read anything. A direct in-process call
    omits them (there is no network request to place), and
    `jarvis_owner_check.from_this_pc` answers for a request with no peer the
    way it always has.
    """
    if path == VOICE_STATS_PATH:
        # "How Atlas is doing" (the stats page): totals only, never rows.
        try:
            import jarvis_speed
        except Exception:
            return 503, {"available": False, "why": UPDATE}
        if not hasattr(jarvis_speed, "stats"):
            return 501, {"available": False, "why": UPDATE}
        try:
            import jarvis_voice_flow
            jarvis_voice_flow.flush_kept()
        except Exception:
            pass
        return 200, jarvis_speed.stats()
    if path == TOOL_HISTORY_PATH:
        return tool_history_view(parse_qs(query or "", keep_blank_values=True))
    if path == TEXTS_PATH:
        # The skip list, the pause and the schedule - never a message.
        try:
            import jarvis_texts
            return 200, jarvis_texts.view()
        except Exception:
            return 503, {"ok": False, "why": UPDATE}
    if path == RECENT_CHANGES_PATH:
        # "What's new in Atlas" (Task-50): the module's own bullets, or the
        # module's own sentence for a record that carries none. Behind the
        # token, because every read on this module is. `days` also names the
        # skills and plug-ins the owner added (jarvis_changelog.py).
        return _recent_changes_answer()
    if path == PEOPLE_DOSSIER_PATH:
        # Owner-only FIRST, before the name is looked at or the module that
        # reads personal records is imported: another device learns nothing,
        # not even whether that name has a dossier. A refusal never echoes the
        # name, so a denied request cannot be used to probe names either.
        if not _from_this_pc(peer, local):
            return 403, _dossier_refusal("not_this_pc", PEOPLE_NOT_THIS_PC)
        params = parse_qs(query or "", keep_blank_values=True)
        try:
            name = str((params.get("name") or [""])[0]).strip()
        except Exception:
            name = ""
        if not name:
            return 400, _dossier_refusal("bad_request", PEOPLE_EMPTY_NAME)
        try:
            import jarvis_people_crm as people
        except Exception:
            return 501, _dossier_refusal("update", UPDATE)
        build = getattr(people, "build_person_dossier", None)
        if not callable(build):
            return 501, _dossier_refusal("update", UPDATE)
        # The route's two lock flags can only ADD a reason to withhold; the
        # builder merges them through jarvis_private_view, so a False here
        # never clears the trusted live state.
        view = _lock_view(params)
        try:
            answer = build(name, app_locked=view["app_locked"],
                           hide_memory_lists=view["hide_memory_lists"])
        except Exception:
            return 500, _dossier_refusal(
                "unreadable", "The person's dossier could not be put together, so nothing "
                "was returned.")
        if not isinstance(answer, dict):
            return 500, _dossier_refusal(
                "unreadable", "The person's dossier could not be put together, so nothing "
                "was returned.")
        return 200, dict(answer)          # the module's own answer, unchanged
    if path in (GUARDIAN_SNAPSHOTS_PATH, GUARDIAN_DIFF_PATH):
        # The owner's paired phone may read the history too (2026-12-12).
        try:
            import jarvis_file_guardian as engine
        except Exception:
            return 501, _guardian_refusal("update", UPDATE, path)
        if path == GUARDIAN_SNAPSHOTS_PATH:
            read_rows = getattr(engine, "rows", None)
            if not callable(read_rows):
                return 501, _guardian_refusal("update", UPDATE, path)
            try:
                return _snapshot_page(query, read_rows, getattr(engine, "usage", None))
            except Exception:
                return 500, _guardian_refusal(
                    "unreadable", "The file guardian's history could not be read.", path)
        differ = getattr(engine, "diff_versions", None)
        if not callable(differ):
            return 501, _guardian_refusal("update", UPDATE, path)
        try:
            return _diff_answer(query, differ)
        except Exception:
            return 500, _guardian_refusal(
                "unreadable", "The difference could not be worked out.", path)
    if path == SELECTION_PATH:
        if not _from_this_pc(peer, local):
            return 403, _selection_refusal("not_this_pc", SELECTION_NOT_THIS_PC)
        try:
            import jarvis_ui_control
        except Exception:
            return 501, _selection_refusal("update", UPDATE)
        reader = getattr(jarvis_ui_control, "read_selection", None)
        if reader is None:
            return 501, _selection_refusal("update", UPDATE)
        try:
            return 200, reader()
        except Exception:
            return 500, _selection_refusal(
                "unreadable", "The highlighted text could not be read, so nothing was returned.")
    if path == MESSAGE_PINS_PATH:
        return _chat_log_route("get", path, query)
    if path == SEARCH_PATH:
        try:
            import jarvis_chat_log
        except Exception:
            return 503, {"error": "chat history is not installed on this PC, so there is "
                                  "nothing to search"}
        if not hasattr(jarvis_chat_log, "search"):
            return 501, {"error": UPDATE}
        try:
            return jarvis_chat_log.handle_get(SEARCH_PATH, query)
        except Exception as exc:
            return 500, {"error": type(exc).__name__}
    if path == FACT_HISTORY_PATH:
        try:
            import jarvis_memory
        except Exception:
            return 503, {"error": "memory layer not importable"}
        handler = getattr(jarvis_memory, "handle_fact_history_get", None)
        if handler is None:
            return 501, {"error": UPDATE}
        try:
            return handler(query)
        except Exception as exc:
            return 500, {"error": type(exc).__name__}
    if path == CONVERSATION_FACTS_PATH:
        try:
            import jarvis_memory
        except Exception:
            return 503, {"error": "memory layer not importable"}
        handler = getattr(jarvis_memory, "handle_conversation_facts_get", None)
        if handler is None:
            return 501, {"error": UPDATE}
        try:
            return handler(query)
        except Exception as exc:
            return 500, {"error": type(exc).__name__}
    if path == PC_HELP_PATH:
        try:
            import jarvis_pc_help
        except Exception:
            return 503, {"available": False, "error": UPDATE}
        return jarvis_pc_help.handle_get(query)
    if path == FACT_CHAT_PATH:
        return fact_chat(query)
    if path == COCKPIT_PATH:
        try:
            import jarvis_today
        except Exception:
            return 503, {"available": False, "why": UPDATE}
        handler = getattr(jarvis_today, "handle_cockpit", None)
        if handler is None:
            return 501, {"error": UPDATE}
        try:
            return handler(query)
        except Exception as exc:
            # The exception's NAME only, as for /api/schedule.
            return 500, {"error": type(exc).__name__}
    return 404, {"error": "no such route"}


_CID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def fact_chat(query: str) -> tuple:
    """GET /api/memory/fact-chat?id=<fact id>: {"id", "conversation": null |
    {"id", "title", "updated", "kind"}}. `conversation` is null when the
    fact records no conversation (a card the owner accepted by hand, an
    older fact) or that conversation is no longer kept. 400 for anything but
    one whole-number id; 404 for no such fact. A read."""
    try:
        raw = (parse_qs(query or "", keep_blank_values=True).get("id") or [""])[0]
        fid = int(raw)
        if fid <= 0 or str(fid) != raw.strip():
            raise ValueError
    except (TypeError, ValueError):
        return 400, {"error": "need ?id=<one fact id>"}
    try:
        import jarvis_memory
        row = jarvis_memory.store().get(fid)
    except Exception as exc:
        return 503, {"error": f"memory layer not readable ({type(exc).__name__})"}
    if row is None:
        return 404, {"error": "no fact with that id"}
    meta = row.get("meta")
    try:
        meta = json.loads(meta) if isinstance(meta, str) else meta
    except (TypeError, ValueError):
        meta = None
    cid = meta.get("conversation_id") if isinstance(meta, dict) else None
    out = {"id": fid, "conversation": None}
    if not (isinstance(cid, str) and _CID.fullmatch(cid)):
        return 200, out
    try:
        import jarvis_chat_log
        brief = getattr(jarvis_chat_log, "brief", None)
        got = brief(cid) if brief is not None else None
    except Exception:
        got = None
    if got:
        out["conversation"] = {k: got.get(k) for k in ("id", "title", "updated", "kind")}
    return 200, out


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` so PATHS/POST_PATHS are answered
    here, after the server's own origin and token checks; every other request
    goes straight to the original. `read_body` is the server's own request
    reader: the widgets install() takes it, and the one POST route here reads
    its small JSON body with it. Without it that route answers 501 and changes
    nothing - a server with no body reader cannot have asked a person."""
    widgets = _install_widgets(handler_cls, origin_ok, token_ok, read_body)
    styles = _install_styles(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_hands_off(handler_cls, origin_ok, token_ok, read_body)

    styles += _install_search_everywhere(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_unified_search(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_reading(handler_cls, origin_ok, token_ok, read_body)

    styles += _install_setting_preview(handler_cls, origin_ok, token_ok, read_body)

    styles += _install_routines(handler_cls, origin_ok, token_ok, read_body)

    styles += _install_chat_fullness(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_close_apps(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_show_where(handler_cls, origin_ok, token_ok, read_body)
    styles += _install_visuals(handler_cls, origin_ok, token_ok, read_body)
    if (getattr(handler_cls.do_GET, "_jarvis_brain_reads", False)
            or handler_cls.__dict__.get("_jarvis_brain_reads_on")):
        return ("  brain      Search old chats, fact history, a chat's facts, PC help, "
                "the file guardian's history, its one gated restore, the "
                "highlighted text, a person's dossier and what's new in Atlas "
                "(already on)" + widgets + styles)
    get0 = handler_cls.do_GET
    post0 = getattr(handler_cls, "do_POST", None)

    def _peer_local(self) -> tuple:
        """(peer, local) for the request, best effort; the guardian and the
        selection routes fail CLOSED when they cannot be had
        (jarvis_owner_check's own rule)."""
        peer = local = None
        try:
            peer = self.client_address[0]
        except Exception:
            pass
        try:
            local = self.connection.getsockname()[0]
        except Exception:
            pass
        return peer, local

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        parsed = urlsplit(str(getattr(self, "path", "") or ""))
        route = parsed.path.rstrip("/")
        if route not in PATHS:
            return get0(self)
        if not _allowed(self):
            return None
        peer, local = _peer_local(self)
        code, out = handle_get(route, parsed.query, peer=peer, local=local)
        return self._send(code, out)

    def do_POST(self):
        parsed = urlsplit(str(getattr(self, "path", "") or ""))
        route = parsed.path.rstrip("/")
        if route not in POST_PATHS:
            if post0 is None:
                return self._send(405, {"error": "this server has no POST handler"})
            return post0(self)
        if not _allowed(self):
            return None
        peer, local = _peer_local(self)
        # Neither POST is this PC's only: the Today board never was (GTD-2),
        # and the restore may be asked from the paired phone since 2026-12-12
        # - it still raises the undo_action card and waits for a person.
        if read_body is None:
            if route in JSON_POSTS:
                return self._send(501, {"ok": False, "error": UPDATE})
            return self._send(501, _restore_refusal("update", UPDATE))
        try:
            raw = read_body(self) or b"{}"
            most = MAX_TEXTS_BYTES if route == PHONE_TEXTS_PATH else MAX_BODY_BYTES
            if len(raw) > most:
                if route in JSON_POSTS:
                    return self._send(413, {"ok": False, "error": "too big"})
                return self._send(413, _restore_refusal(
                    "too_large", "That request is too big; send one small JSON object."))
            body = json.loads(raw)
        except Exception as exc:
            if route in JSON_POSTS:
                return self._send(400, {"ok": False, "error": type(exc).__name__})
            return self._send(400, _restore_refusal(
                "bad_request", "Send a JSON object with path and sha_before."))
        try:
            code, out = handle_post(route, body, peer=peer, local=local)
        except Exception as exc:
            if route in JSON_POSTS:
                code, out = 500, {"ok": False, "error": type(exc).__name__}
            else:
                code, out = 500, _restore_refusal(
                    "unreadable", "The version could not be put back.")
        return self._send(code, out)

    do_GET._jarvis_brain_reads = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_brain_reads_on = True
    return ("  brain      Search old chats, fact history, a chat's facts, PC help, "
            "the file guardian's history, its one gated restore and a person's "
            "dossier: on" + widgets + styles)


def _install_widgets(handler_cls, origin_ok, token_ok, read_body) -> str:
    """"Widgets you describe" (jarvis_widgets.py): its own routes, wrapped
    round the same Handler. Never raises; the banner line says what
    happened, on a line of its own."""
    if read_body is None:
        return "\n  widgets    NOT ON (no request reader) - Widgets you describe is off"
    try:
        import jarvis_widgets
        return "\n" + jarvis_widgets.install(handler_cls, origin_ok=origin_ok,
                                              token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  widgets    NOT ON ({type(exc).__name__}) - Widgets you describe is off "
                "until jarvis_widgets.py is back: run apply-patches.ps1 again")


def _install_reading(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Reading new things (jarvis_reading_log.py, 2026-12-26): GET and POST
    /api/reading, wrapped round the same Handler. Never raises."""
    try:
        import jarvis_reading_log
        return "\n" + jarvis_reading_log.install(handler_cls, origin_ok=origin_ok,
                                                 token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  reading    NOT ON ({type(exc).__name__}) - the reading settings are off until "
                "jarvis_reading_log.py is back: run apply-patches.ps1 again")


def _install_unified_search(handler_cls, origin_ok, token_ok, read_body) -> str:
    """One search box (jarvis_unified_search.py, 2026-12-27): GET and POST
    /api/find and POST /api/find/settings. Never raises."""
    try:
        import jarvis_unified_search
        return "\n" + jarvis_unified_search.install(handler_cls, origin_ok=origin_ok,
                                                    token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  find       NOT ON ({type(exc).__name__}) - the search box is off until "
                "jarvis_unified_search.py is back: run apply-patches.ps1 again")


def _install_search_everywhere(handler_cls, origin_ok, token_ok, read_body) -> str:
    """"Search everywhere"'s four switches (jarvis_search_everywhere.py,
    2026-12-13): GET and POST /api/search-everywhere, wrapped round the same
    Handler, exactly as the widget routes are. Never raises."""
    try:
        import jarvis_search_everywhere
        return "\n" + jarvis_search_everywhere.install(handler_cls, origin_ok=origin_ok,
                                                       token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  search     NOT ON ({type(exc).__name__}) - Search everywhere's "
                "settings are off until jarvis_search_everywhere.py is back: run "
                "apply-patches.ps1 again")

def _install_setting_preview(handler_cls, origin_ok, token_ok, read_body) -> str:
    """The Settings box's "what would this change?" (jarvis_setting_preview.py,
    2026-12-22): POST /api/setting-preview, which changes nothing. Never raises."""
    try:
        import jarvis_setting_preview
        return "\n" + jarvis_setting_preview.install(handler_cls, origin_ok=origin_ok,
                                                      token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  preview    NOT ON ({type(exc).__name__}) - Setting preview is off until "
                "jarvis_setting_preview.py is back: run apply-patches.ps1 again")


def _install_hands_off(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Hands off, you take over (jarvis_hands_off.py, 2026-12-19): GET and POST
    /api/hands-off (the switch and the after-takeover choice only), wrapped
    round the same Handler, exactly as the widget routes are. Never raises."""
    try:
        import jarvis_hands_off
        return "\n" + jarvis_hands_off.install(handler_cls, origin_ok=origin_ok,
                                                token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  handsoff   NOT ON ({type(exc).__name__}) - Hands off is off until "
                "jarvis_hands_off.py is back: run apply-patches.ps1 again")


def _install_routines(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Routines you say once (jarvis_routines.py, 2026-12-13): GET and POST
    /api/routines, wrapped round the same Handler, exactly as the widget
    routes are. Never raises."""
    try:
        import jarvis_routines
        return "\n" + jarvis_routines.install(handler_cls, origin_ok=origin_ok,
                                               token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  routines   NOT ON ({type(exc).__name__}) - Routines are off until "
                "jarvis_routines.py is back: run apply-patches.ps1 again")

def _install_close_apps(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Closing apps on the phone (jarvis_close_apps.py, 2026-12-31): GET and
    POST /api/phone/close, wrapped round the same Handler. Never raises."""
    try:
        import jarvis_close_apps
        return "\n" + jarvis_close_apps.install(handler_cls, origin_ok=origin_ok,
                                                 token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  closeapps  NOT ON ({type(exc).__name__}) - Closing apps is off until "
                "jarvis_close_apps.py is back: run apply-patches.ps1 again")


def _install_chat_fullness(handler_cls, origin_ok, token_ok, read_body) -> str:
    """How full is this chat (jarvis_chat_fullness.py, 2026-12-13): GET and POST
    /api/chat-fullness (the switch only), wrapped round the same Handler, exactly
    as the widget routes are. Never raises."""
    try:
        import jarvis_chat_fullness
        return "\n" + jarvis_chat_fullness.install(handler_cls, origin_ok=origin_ok,
                                                    token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  chatfull   NOT ON ({type(exc).__name__}) - the chat fullness line is off "
                "until jarvis_chat_fullness.py is back: run apply-patches.ps1 again")

def _install_show_where(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Show me where to click (jarvis_show_where.py, 2026-12-13): GET and POST
    /api/show-where (the switch only), wrapped round the same Handler, exactly
    as the widget routes are. Never raises."""
    try:
        import jarvis_show_where
        return "\n" + jarvis_show_where.install(handler_cls, origin_ok=origin_ok,
                                                 token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  showwhere  NOT ON ({type(exc).__name__}) - Show me where to click is off "
                "until jarvis_show_where.py is back: run apply-patches.ps1 again")


def _install_visuals(handler_cls, origin_ok, token_ok, read_body) -> str:
    """Picture cards in chat and saving them (jarvis_visuals.py, 2026-12-26):
    GET /api/chat/visual and POST /api/chat/visual/export, wrapped round the
    same Handler, exactly as the widget routes are. Never raises."""
    if read_body is None:
        return "\n  visuals    NOT ON (no request reader) - picture cards are off"
    try:
        import jarvis_visuals
        return "\n" + jarvis_visuals.install(handler_cls, origin_ok=origin_ok,
                                              token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  visuals    NOT ON ({type(exc).__name__}) - picture cards are off until "
                "jarvis_visuals.py is back: run apply-patches.ps1 again")


def _install_styles(handler_cls, origin_ok, token_ok, read_body) -> str:
    """"Notification styles you describe" (jarvis_notification_styles.py,
    2026-10-30): its own routes, wrapped round the same Handler, exactly as
    the widget routes are. Never raises; the banner line says what happened."""
    if read_body is None:
        return "\n  notifstyle NOT ON (no request reader) - Notification styles is off"
    try:
        import jarvis_notification_styles
        return "\n" + jarvis_notification_styles.install(handler_cls, origin_ok=origin_ok,
                                                         token_ok=token_ok, read_body=read_body)
    except Exception as exc:
        return (f"\n  notifstyle NOT ON ({type(exc).__name__}) - Notification styles is off "
                "until jarvis_notification_styles.py is back: run apply-patches.ps1 again")
