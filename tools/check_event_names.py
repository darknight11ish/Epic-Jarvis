#!/usr/bin/env python3
"""Every event name the desktop shell sends must be a name some surface reads,
and every name a surface reads must be a name something sends.

    python3 tools/check_event_names.py [-v]

Two roads carry the event stream out of Rust, and they are NOT the same road:

  * the Tauri events (`jarvis-event`, `jarvis-link`, `approvals-changed`,
    `jarvis-resync`), fanned out by `crate::emit_all` and consumed once, in
    `jarvis-link.js`, whose `onEvent` handlers read the FRAME'S OWN `kind`
    (`{ kind, id, data }`) - so there the event name is `jarvis-event` and the
    kind is data;
  * the HUD's `EventSource` shim in `src-tauri/src/hud_bootstrap.js`, which
    dispatches each frame with **the kind as the event type**
    (`es.dispatchEvent({ type: payload.kind, ... })`, `deliver()`), exactly as
    a real `EventSource` would for a named SSE event.

The second road is where the bug this script was written for lives, and it is
the reason the two cannot be checked the same way. `EventSource` delivers an
event ONLY to listeners registered for that exact type - `onmessage` is the
handler for type `message` and nothing else, which the shim's own comment says
it reproduces on purpose ("the page must behave the same here as it does in a
browser"). `jarvis_hud.html` reads `hello`, `approval`, `proposal`, `finding`
and `activity` inside its `onmessage` handler. Every one of those arrives with
its own kind as the type, so `onmessage` is never called for it and all five
branches are unreachable - the HUD's live event path has been dead since the
shim replaced its socket, and nothing anywhere says so: no error, no log line,
just a page that updates on its 30-second poll instead of on the event.

This script found that, and the 2026-10-22 coherence slice FIXED it: all three
byte-identical `jarvis_hud.html` copies now register real listeners for the
five kinds (`hello`, `approval`, `proposal`, `finding`, `activity`), so those
branches run. `KNOWN_BREAKS` is EMPTY since then and this check stands whole:
a new unreachable read (or a moved/renamed one) is a finding with no entry and
fails the run - there is no recorded list for a new violation to hide in.

What it reads - all from THIS checkout:

  jarvis-desktop/src-tauri/src/sse.rs           the wire grammar: the name a
                                                frame with no `event:` line gets
  jarvis-desktop/src-tauri/src/stream.rs        `dispatch`'s own match on
                                                `event.name` - the names the
                                                shell knows, plus the ones its
                                                `_ => {}` arm's comment leaves
                                                to a surface
  jarvis-desktop/src-tauri/src/hud_bootstrap.js the EventSource shim, the types
                                                it dispatches, and the two
                                                CustomEvents it fires
  jarvis-desktop/src/**                         the pages and modules that read
                                                them
  jarvis-client/app/src/main/java/**            the PHONE's consumer, in Kotlin:
                                                `JarvisRuntime.onEvent`'s
                                                `when (event.kind)` and the
                                                `const val EVENT` names its net/
                                                classes define. `main/java` and
                                                not the tests: the tests carry
                                                the wire's own fixtures, not a
                                                client reading it

Two roads reach a surface, and the phone is a THIRD reader with no dead-branch
class of its own - every frame is emitted as `Signal.Event` and handed to that
one `when`, so a name it does not know falls to its `else` and is logged, never
mysteriously lost. Checks 2 and 3 below are what cover it, and nothing here
invents a check-1 finding for it.

Two things it cannot decide, both of which it says out loud rather than
guessing:

  * a kind a page OR the phone reads whose producer is the BACKEND, not the
    files this check reads (`wellbeing`, `sky`, `proposal`, `ring_phone`, ...).
    `stream.rs`'s `_ => {}` arm fans out every frame whatever its name, so
    these are not dead - but no line this check READS writes the name down.
    Each is listed in SENT_BY_THE_BACKEND with a one-line reason, so a new one
    has to be added deliberately.
  * a name the shell dispatches that no page and no phone reads, because Rust
    consumes it itself (`hello` updates the link, `handoff` shows a toast).
    Each is listed in CONSUMED_WITHOUT_A_PAGE with a one-line reason.
"""
from __future__ import annotations

import re
import sys
from collections import namedtuple
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "jarvis-desktop" / "src"
RUST = REPO / "jarvis-desktop" / "src-tauri" / "src"
SSE = RUST / "sse.rs"
STREAM = RUST / "stream.rs"
BOOTSTRAP = RUST / "hud_bootstrap.js"
PHONE = REPO / "jarvis-client" / "app" / "src" / "main" / "java"

# ---------------------------------------------------------------------------
#   Kinds whose producer is the backend, not this repository
# ---------------------------------------------------------------------------
# stream.rs's `_ => {}` arm re-emits every frame whatever its name, so a page
# reading one of these is not waiting for nothing - but no line in this tree
# writes the name down, which is exactly how a name could be renamed on one
# side only. One line each; add a new one deliberately.
SENT_BY_THE_BACKEND = {
    "modes": "the modes list or the running mode changed - produced by backend/jarvis_modes.py (`publish(\"modes\", {\"changed\": True})`); the phone re-reads the modes on it (Modes.kt).",
    "proposal": "published when the learner fills the memory review queue (brain.js reads it to re-read that pane).",
    "job": "published when a job changes; brain.js's own `refreshes` table re-reads the job list on it.",
    "wellbeing": "one boolean, `{\"serious\": bool}` - a crisis turn started or ended (jarvis-link.js `noteWellbeing`, and the HUD's own listener).",
    "sky": "the sun, moon and weather document changed (sky-feed.js and sky-settings.js read it).",
    "ui": "a screen-layout command is waiting for an app - produced by backend/jarvis_ui_layout.py (`publish(\"ui\", {\"changed\": True})`, JARVIS-API screens by chat); hud-chat-layout.js re-reads `GET /api/ui/commands?device=desktop` on it.",
    "devices": "a device was paired or removed (devices.js re-reads the list on it).",
    "texts_request": "the PC asks the phone for matching texts - backend/jarvis_texts.py publishes it (EVENT); PhoneTexts.kt reads it.",
    "step": "one chat turn's own progress line, fanned out on this same bus (main.js `toolWatch`).",
    "live": "Atlas Live started or ended on the phone (main.js takes the phone's session from it).",
    "voices": "the voice list or a custom-voice card changed (voice-panel.js re-reads it).",
    "chat_react": "Atlas's own answer was a joke, good news or a kind word (`EVENT_KIND` in backend/jarvis_chat_react.py, one word and never the chat); face-moments.js and net/ChatReact.kt move the face on it.",
    "watch_along": "a video being watched together: a moment in it, or a doorbell (backend/jarvis_watch_along.py `EVENT_KIND`; face-moments.js and net/WatchAlong.kt read it).",
    "ring_phone": "the PC was asked to ring the phone (its producer is `EVENT` in the backend's own jarvis_find_phone.py, which this check does not read; the desktop ignores the event on purpose and the PHONE rings on its alarm channel - net/FindPhone.kt's EVENT is the other end, and tools/check_event_names.py now reads it, 2026-10-14).",
    "close_apps": "closing apps on the phone was approved (`EVENT` in backend/jarvis_close_apps.py); the desktop ignores it on purpose and the PHONE collects the job and does it - net/CloseApps.kt's EVENT.",
    "phone_update_offer": "\"update my phone\" was asked on the PC (`UPDATE_OFFER_EVENT` in backend/jarvis_find_phone.py); the desktop ignores it on purpose and the PHONE posts a tap-to-update notification - net/PhoneAppUpdate.kt's EVENT.",
    "antislop": "the Anti-Slop filter changed anywhere - chat, the desktop card or another phone (produced by backend/jarvis_antislop.py's `_publish`, JARVIS-API section 159; src/antislop-settings.js re-reads on it and net/Antislop.kt's EVENT is the phone's end, 2026-10-28).",
    "counters": "a day counter reached a milestone (produced by backend/jarvis_day_counters.py, `jarvis_events.BUS.publish(EVENT, ...)` with `EVENT = \"counters\"`; net/DayCounters.kt reads it to show the phone notification, 2026-12-12).",
    "quotes": "a quote notification was sent (produced by backend/jarvis_quotes.py's `_publish` with `EVENT = \"quotes\"`, JARVIS-API 'Quote notifications'; net/Quotes.kt reads it to show the phone notification, 2026-12-16).",
    "smart_memory": "a smart memory switch changed (produced by backend/jarvis_smart_memory.py's `_publish`; net/SmartMemory.kt's EVENT is the phone's end and re-reads the switches on it, 2026-12-13).",
    "manner": "how Atlas talks changed anywhere - a personality, the manner word, humour, a dial, the voice-sync switch or a saved personality (produced by backend/jarvis_manner.py's `_publish`, JARVIS-API section 27; net/Manner.kt's EVENT is the phone's end and its Mind screen re-reads GET /api/manner on it, 2026-10-28).",
    "mic_press": "the choice of what the mic button does while Atlas is busy changed - produced by backend/jarvis_mic_press.py's `_publish`; both apps re-read it.",
    "read_aloud": "the PC's automatic read-aloud switch changed - produced by backend/jarvis_read_aloud.py's `_publish` (:176, JARVIS-API section 201); jarvis_hud.html:10283 reads it and, on `{\"enabled\": false}`, stops a tapped answer where it is - the owner's 2026-11-08 rule (TASK-51c), while ON changes no rule the page holds, because a typed answer is silent unless tapped (2026-11-09).",
    "mini_agents": "how each mini agent stands: names, states and fixed phrases only, at every change and every 20 s while a job runs (produced by backend/jarvis_helpers.py's `_publish_default` with `EVENT = \"mini_agents\"`; jarvis-link.js `noteAgents` and the HUD draw it, net/MiniAgents.kt's EVENT is the phone's end, 2026-12-24).",
    "calendar": "the Atlas calendar's events or its ON/OFF switch changed - produced by backend/jarvis_local_calendar.py's `_publish` (JARVIS-API section 164); net/Calendar.kt's EVENT is the phone's end, and its calendar screen, its Brain row and its home-screen widget re-read GET /api/calendar on it (2026-10-29).",
    "handsfree_card": "a waiting approval card is read out in hands-free mode - produced by backend/jarvis_handsfree.py's `publish(READOUT_KIND, ...)` (the kind at :110, published at :511; JARVIS-API section 191.4), and net/Handsfree.kt:97's `EVENT_CARD` is the phone's end, which speaks `say` and opens the answer window (JarvisRuntime.kt:2132, 2026-11-04).",
    "phone_command": "the PC asks the PHONE to send ONE text message (`send_sms`) - produced by backend/jarvis_handsfree.py (the kind at :111, published at :921; JARVIS-API section 191.6), and net/Handsfree.kt:100's `EVENT_COMMAND` is the phone's end, carried out by service/HandsfreeService.kt (2026-11-04).",
    "phone_result": "the phone's own answer about a text it was asked to send, published by the PC after `POST /api/phone/result` - produced by backend/jarvis_handsfree.py's `phone_result` (the kind at :112, published at :1008; JARVIS-API section 191.6), and net/Handsfree.kt:103's `EVENT_RESULT` is the phone's end, which replaces the notification's line (2026-11-04).",
    "live_errand": "a Live errand started or ended - produced by backend/jarvis_live_errands.py's `self.publish(EVENT, ...)` with `EVENT = \"live_errand\"` (JARVIS-API 63.2a); voice/LiveErrands.kt's EVENT is the phone's end and src/live-errands.js the desktop's, each re-reading GET /api/voice/live on it (2026-12-20).",
}

# ---------------------------------------------------------------------------
#   Names stream.rs dispatches that no page reads, and why that is right
# ---------------------------------------------------------------------------
# Rust consumes these itself before the fan-out: the tray, the link state, the
# toast, the look badge. `persona` is the one with no reader anywhere - it is
# fanned out because the backend publishes it, and the HUD's own graph is the
# surface that draws one (its stream handler is this script's first finding).
CONSUMED_WITHOUT_A_PAGE = {
    "hello": "stream.rs itself: clears `stale`, re-reads everything and fires jarvis-resync.",
    "attention": "stream.rs itself: `link.attention.apply_event`, carried on jarvis-link to every window.",
    "approval": "stream.rs itself: re-reads /api/pending and emits approvals-changed, which the pages do listen for.",
    "appearance": "stream.rs itself: appearance.rs re-reads the document and emits appearance-changed.",
    "screen_notes": "stream.rs itself: show_where.rs's `on_notes_event` reads the marks and draws (or closes) them, 2026-12-26.",
    "show_where": "stream.rs itself: show_where.rs's `on_event` draws (or clears) the click-through outline around one control, 2026-12-13.",
    "screen_watch": "look.rs's `on_event`, which emits screen-status to the badges and the bar.",
    "handoff": "stream.rs itself: shows a Windows toast naming the site that needs the owner.",
    "auto_update_switch": "update.rs's `on_switch_event` (2027-01-01): a yes on the auto-update card from the phone sets the PC app's own switch.",
    "meeting_record": "meeting.rs's `on_event` (2026-12-20): starts or stops the PC's own meeting recorder, which emits meeting-recording to the bar.",
    "persona": "no reader in this tree; fanned out because the backend publishes it. The HUD's galaxy draws a `persona` node, and its stream handler is this script's first finding.",
    "jarvis-lane": "hud_bootstrap.js's own `tellLane()`: it hands the page the SHELL's live-stream verdict - is the PC answering at all - on every change and on the page's beat. `jarvis_hud.html` listens for it (window.addEventListener(\"jarvis-lane\", ...), which this script's page regex does not read: a name with a hyphen is not a bus KIND, and the check beside this one is about kinds). The page needs it because its own /api/status read cannot tell 'the PC is answering, its model is not' from 'nothing is answering', and the standing model line says which of the two it is (2026-10-13).",
}

# ---------------------------------------------------------------------------
#   The known breaks a guard is still allowed to guard around
# ---------------------------------------------------------------------------
# EMPTY SINCE 2026-10-22 (F9, Gemini ruling Q7). The five recorded breaks were
# the five unreachable `if` branches inside the HUD page's onmessage handler;
# all three byte-identical copies now register real listeners for those kinds,
# so the breaks are gone and the entries were DELETED rather than re-anchored.
# This list must stay empty: a new unreachable read fails the run, and the fix
# belongs in the page (or, if a future producer genuinely lives outside this
# repository and the page cannot be changed, a single reasoned entry keyed on
# check + file + line + handler kind + name - never a wildcard).
KNOWN_BREAKS = ()


def known_break(check: str, page: str, line: int, kind: str, name: str):
    """The recorded entry for one finding, or None - which means NEW.

    Empty since 2026-10-22: the five HUD breaks were fixed, not re-anchored.
    The function stays so a future genuinely-unfixable finding has one narrow,
    fully keyed place to be recorded and cannot be a wildcard.
    """
    if not KNOWN_BREAKS:
        return None
    return KNOWN_BREAKS.get((check, page, line, kind, name))


# ---------------------------------------------------------------------------
#   Reading the shell
# ---------------------------------------------------------------------------

def code_mask(src: str) -> list[bool]:
    """True at each offset that is real code, False inside a comment, a string,
    a template's text or a regex literal. Offsets are untouched, so a reported
    line number still points at the real line (the same trick as
    check-tokens.py and check_invoke_grants.py).

    Without it, `hud_bootstrap.js`'s own prose - "`event: approval` reaches
    addEventListener" - reads as a dispatched name, and `jarvis_hud.html`'s
    comment about `onmessage` reads as a listener.
    """
    mask = [True] * len(src)
    i, n = 0, len(src)
    prev = ""
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                mask[i] = False
                i += 1
        elif c == "/" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for j in range(i, end):
                if src[j] != "\n":
                    mask[j] = False
            i = end
        elif c in "\"'`":
            quote = c
            i += 1
            while i < n:
                if src[i] == "\\":
                    mask[i] = False
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                if quote == "`" and src[i] == "$" and i + 1 < n and src[i + 1] == "{":
                    depth = 1
                    i += 2
                    while i < n and depth:
                        if src[i] == "{":
                            depth += 1
                        elif src[i] == "}":
                            depth -= 1
                        i += 1
                    continue
                if src[i] != "\n":
                    mask[i] = False
                i += 1
        elif c == "/" and prev in "(,=:[!&|?{};+-*%~^<>" and not src.startswith("/=", i):
            i += 1
            while i < n and src[i] != "\n":
                if src[i] == "\\":
                    i += 1
                elif src[i] == "/":
                    i += 1
                    break
                i += 1
        else:
            if not c.isspace():
                prev = c
            i += 1
    return mask


def span(src: str, mask: list[bool], open_at: int) -> int:
    """The offset just past the bracket that closes the one at `open_at`,
    ignoring anything inside a string or a comment."""
    depth, i = 0, open_at
    while i < len(src):
        if mask[i]:
            if src[i] in "([{":
                depth += 1
            elif src[i] in ")]}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return len(src) - 1


def body_after(src: str, mask: list[bool], at: int) -> tuple[int, int]:
    """The `{ ... }` body of the handler written at or after `at`, by balanced
    braces - `onmessage = (m) => { ... }` and `addEventListener("x", (m) => {
    ... })` are both this shape."""
    brace = at
    while brace < len(src) and not (mask[brace] and src[brace] == "{"):
        brace += 1
    if brace >= len(src):
        return at, at
    return brace, span(src, mask, brace)


def line_of(src: str, at: int) -> int:
    return src[:at].count("\n") + 1


KIND_COMPARISON = re.compile(
    r'(?<![\w$.])(kind|[\w$]+\.(?:kind|type))\s*(?:===|!==|==|!=)\s*"([a-z][a-z0-9_]*)"')


def kind_reads(src: str, mask: list[bool], begin: int, end: int) -> list[tuple[str, int]]:
    """(name, line) for every event kind a handler branches on.

    The shape has to be one of the three this tree writes: a comparison against
    `kind` (a local bound from the frame), `<x>.kind` or `<x>.type` - one dot
    only, so `frame.data.kind === "briefing"` (a job's own kind, a different
    namespace) is not mistaken for an event name.
    """
    out = []

    def code(at: int) -> bool:
        return begin <= at <= end and mask[at]

    for m in KIND_COMPARISON.finditer(src):
        if code(m.start()):
            out.append((m.group(2), line_of(src, m.start())))
    for m in re.finditer(r"switch\s*\(\s*(kind|[\w$]+\.(?:kind|type))\s*\)", src):
        if not code(m.start()):
            continue
        open_at = src.index("(", m.start())
        close = span(src, mask, open_at)
        for case in re.finditer(r'case\s+"([a-z][a-z0-9_]*)"\s*:', src[close:end]):
            out.append((case.group(1), line_of(src, close + case.start())))
    # brain.js's `const refreshes = { model: [...], finding: [...] };` then
    # `refreshes[kind]` - a table keyed by the frame's kind, which is how the
    # Brain re-reads a pane on a doorbell.
    for m in re.finditer(r"([A-Za-z_$][\w$]*)\s*\[\s*(?:kind|[\w$]+\.(?:kind|type))\s*\]", src):
        if not code(m.start()):
            continue
        table = m.group(1)
        decl = re.search(r"(?:const|let|var)\s+" + re.escape(table) + r"\s*=\s*\{", src[begin:end])
        if not decl:
            continue
        open_at = begin + decl.end() - 1
        close = span(src, mask, open_at)
        block = src[open_at + 1:close]
        for key in re.finditer(r'(?:^|[,{\s])(?:["\']?)([a-z][a-z0-9_]*)["\']?\s*:', block, re.M):
            out.append((key.group(1), line_of(src, open_at + 1 + key.start())))
    return out


# ---------------------------------------------------------------------------
#   The dispatched side
# ---------------------------------------------------------------------------

def stream_table() -> tuple[list[tuple[str, int]], list[str]]:
    """(name, line) for each `match event.name.as_str()` arm in stream.rs, and
    the names its `_ => {}` arm's own comment hands to a surface."""
    text = STREAM.read_text(encoding="utf-8", errors="replace")
    mask = code_mask(text)
    m = re.search(r"match\s+event\.name\.as_str\(\)\s*\{", text)
    if not m:
        raise SystemExit(f"::error::{STREAM.name}: no `match event.name.as_str()` - "
                         f"this check cannot read the shell's dispatch table")
    open_at = text.index("{", m.start())
    close = span(text, mask, open_at)
    block = text[open_at + 1:close]
    arms = []
    default_at = None
    # An arm is `"name" => {`, and four of them are guarded -
    # `"schedule" if event.data["state"].as_str() == Some("fired") => {` - so
    # the guard is skipped rather than required to be absent. The `==` inside
    # the guard is why the arrow cannot be found by "up to the first `=`".
    for arm in re.finditer(r'^\s*"([a-z][a-z0-9_]*)"(?:\s+if\b.*?)?\s*=>', block, re.M):
        arms.append((arm.group(1), line_of(text, open_at + 1 + arm.start())))
    for arm in re.finditer(r"^\s*_\s*=>", block, re.M):
        default_at = open_at + 1 + arm.start()
    extra: list[str] = []
    if default_at is not None:
        # The comment directly above `_ => {}` names the kinds it leaves to a
        # surface: "finding | persona | model | voice - nothing here consumes
        # them". Read from there rather than hard-coded, so the list cannot
        # drift from the code it describes. Read up to the first character that
        # cannot be part of a list of names, so the sentence after the dash
        # ("nothing here consumes them") is not read as six more names.
        before = text[:default_at].rstrip().splitlines()
        prose = []
        for line in reversed(before):
            if line.strip().startswith("//"):
                prose.append(line.strip().lstrip("/").strip())
            else:
                break
        if prose:
            head = re.split(r"[^A-Za-z0-9_ |]", prose[-1], maxsplit=1)[0]
            extra = [n.strip() for n in head.split("|")
                     if re.fullmatch(r"[a-z][a-z0-9_]*", n.strip() or "")]
    return arms, extra


def sse_default_name() -> str:
    """The name a frame with no `event:` line gets, from sse.rs's own
    `unwrap_or_else`. That is the ONE frame kind that could reach a handler
    registered for `message`."""
    text = SSE.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'unwrap_or_else\(\|\|\s*"([a-z][a-z0-9_]*)"\.to_string\(\)', text)
    if not m:
        raise SystemExit(f"::error::{SSE.name}: the parser's default event name is "
                         f"not where this check reads it - the frame grammar changed")
    return m.group(1)


def bootstrap_types() -> tuple[set[str], dict[str, int]]:
    """The types hud_bootstrap.js can dispatch, and where each is written.

    `payload.kind` (the frame's own name, from `deliver`), the shim's own
    lifecycle types (`open`, `error`), and the two `CustomEvent`s the bootstrap
    fires on `window` for the faces.
    """
    text = BOOTSTRAP.read_text(encoding="utf-8", errors="replace")
    mask = code_mask(text)
    out: dict[str, int] = {}
    for m in re.finditer(r"type:\s*payload\.kind", text):
        if mask[m.start()]:
            out["<payload.kind>"] = line_of(text, m.start())
    for m in re.finditer(r'type:\s*"([a-z]+)"', text):
        if mask[m.start()]:
            out[m.group(1)] = line_of(text, m.start())
    for m in re.finditer(r'new CustomEvent\(\s*"([a-z-]+)"', text):
        if mask[m.start()]:
            out[m.group(1)] = line_of(text, m.start())
    return set(out), out


# ---------------------------------------------------------------------------
#   The listening side
# ---------------------------------------------------------------------------

def event_source_handlers(text: str, mask: list[bool]):
    """(type, begin, end, line) for every handler registered on the page's own
    `EventSource`.

    Only a page that calls `new EventSource(...)` is on this road - today that
    is `jarvis_hud.html` alone, and the shim is injected into that webview only.
    """
    made = re.search(r"(\w+)\s*=\s*new\s+EventSource\s*\(", text)
    if not made:
        return []
    var = made.group(1)
    out = []
    for m in re.finditer(r"(?<![\w$])" + re.escape(var)
                         + r"\s*\.\s*(onmessage|onopen|onerror)\s*=", text):
        if not mask[m.start()]:
            continue
        begin, end = body_after(text, mask, m.end())
        out.append((m.group(1)[2:], begin, end, line_of(text, m.start())))
    for m in re.finditer(r"(?<![\w$])" + re.escape(var)
                         + r'\.addEventListener\(\s*"([a-z0-9_-]+)"', text):
        if not mask[m.start()]:
            continue
        begin, end = body_after(text, mask, m.end())
        out.append((m.group(1), begin, end, line_of(text, m.start())))
    return out


def on_event_handlers(text: str, mask: list[bool]):
    """(begin, end, line) for every `onEvent(...)` handler in a file."""
    out = []
    for m in re.finditer(r"(?<![\w$.])onEvent\s*\(", text):
        if not mask[m.start()]:
            continue
        begin, end = body_after(text, mask, m.end())
        out.append((begin, end, line_of(text, m.start())))
    return out


# ---------------------------------------------------------------------------
#   The phone's side (Kotlin)
# ---------------------------------------------------------------------------
# The phone is the second client and it reads the same bus, so a name renamed
# on the PC's side has to fail here rather than on a phone nobody is watching:
# `JarvisRuntime.onEvent`'s `when (event.kind)` sends an unknown kind to
# `else -> Log.d(TAG, "unhandled event kind ...")`, one log line, and the
# feature is silently dead on the phone. That is not hypothetical - the same
# file records the last one (`activity_detail`, "which no backend sends").
#
# Two shapes are read, and both are deliberately narrow, exactly as the desktop
# side's are:
#
#   * `when (event.kind) { "approval" -> ... }`, including the comma-separated
#     multi-label form (`"power", "persona" ->`), read from inside that one
#     block. The receiver must be `event.kind`, the SSE frame's own kind: the
#     phone has a `kind` on jobs, patterns, cards, rounds and more, and a
#     search wide enough for those would sweep in twenty namespaces that have
#     nothing to do with the bus.
#   * `const val EVENT = "..."` (and the `EVENT_...` spelling), which is how the
#     net/ classes name the events they act on without a literal at the call
#     site (`com.jarvis.client.net.FindPhone.EVENT`). The VALUE is what the wire
#     carries, so the value is what is compared. Wider than `EVENT` alone on
#     purpose: a `const val EVENT_X = "..."` some future consumer switches on
#     would otherwise be a silent MISS, which is the failure this whole script
#     exists to remove. The cost is a false positive on an `EVENT_...` string
#     that is not a bus name - and the answer to one of those is to say so in
#     the row, not to narrow this line back until the miss returns.
#
# `event.kind == "..."` outside the `when` is read too - `EventStream.kt` reads
# `hello` that way to carry the payload on Open. String and char literals are
# walked over rather than read as syntax; comments are blanked, because a name
# written down in prose is not a reader (the same reason the desktop side masks
# them).

#: A `when` over the frame's own kind, and the case labels inside it.
KOTLIN_WHEN_KIND = re.compile(r"when\s*\(\s*event\.kind\s*\)")
KOTLIN_CASE_LABEL = re.compile(
    r"((?:\"[a-z][a-z0-9_]*\"\s*,\s*)*\"[a-z][a-z0-9_]*\")\s*->")
KOTLIN_KIND_NAME = re.compile(r'"([a-z][a-z0-9_]*)"')
#: `event.kind == "x"` / `!=`, the one other way this client reads a bus name.
KOTLIN_KIND_COMPARE = re.compile(
    r'event\.kind\s*(?:===|!==|==|!=)\s*"([a-z][a-z0-9_]*)"')
#: `const val EVENT = "x"`, and the `EVENT_...` spellings beside it.
KOTLIN_EVENT_CONST = re.compile(
    r'\bconst\s+val\s+EVENT(?:_[A-Z0-9_]+)?\s*=\s*"([a-z][a-z0-9_]*)"')


def kotlin_scan(src: str) -> tuple[str, list[bool]]:
    """(text, mask) for Kotlin source.

    `text` has every COMMENT blanked out, with the offsets untouched, so a
    reported line still points at the real line and a name written down in
    prose is not read as a reader. STRING LITERALS ARE LEFT IN PLACE, because
    their contents are the answer here - the opposite of `code_mask` above,
    which is why that one cannot be reused.

    `mask` is False inside a comment or a string/char literal and True
    everywhere else. It is what lets `span` count a `when` block's braces
    without the `${...}` inside `"unhandled event kind '${event.kind}'"`
    counting as structure.
    """
    text = list(src)
    mask = [True] * len(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            if src.startswith('"""', i):                 # a raw string
                end = src.find('"""', i + 3)
                end = n if end < 0 else end + 3
                for j in range(i, end):
                    mask[j] = False
                i = end
                continue
            mask[i] = False
            i += 1
            while i < n:
                mask[i] = False
                if src[i] == "\\":
                    if i + 1 < n:
                        mask[i + 1] = False
                    i += 2
                    continue
                if src[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if c == "'":                                     # a char literal
            mask[i] = False
            i += 1
            while i < n:
                mask[i] = False
                if src[i] == "\\":
                    if i + 1 < n:
                        mask[i + 1] = False
                    i += 2
                    continue
                if src[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        if c == "/" and src.startswith("//", i):
            while i < n and src[i] != "\n":
                text[i] = " "
                mask[i] = False
                i += 1
            continue
        if c == "/" and src.startswith("/*", i):
            end = src.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for j in range(i, end):
                mask[j] = False
                if src[j] != "\n":
                    text[j] = " "
            i = end
            continue
        i += 1
    return "".join(text), mask


def brace_depth(text: str, mask: list[bool], begin: int, at: int) -> int:
    """How many `{` are open between a block's own brace at `begin` and `at`.

    A case label sitting directly in the block is at depth 1; one inside a
    nested `when (job.kind)` in a branch body is deeper, and job kinds are a
    different namespace from bus kinds - so this is what keeps a future nested
    match from being read as `onEvent` reading those names.
    """
    depth = 0
    for i in range(begin, at):
        if not mask[i]:
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
    return depth


def phone_reads() -> list[tuple[str, str, int]]:
    """(file, name, line) for every bus name the PHONE reads.

    Line order within a file, file order across them, so a finding reads the
    same way twice.
    """
    out = []
    for path in sorted(PHONE.rglob("*.kt")):
        text, mask = kotlin_scan(path.read_text(encoding="utf-8", errors="replace"))
        for m in KOTLIN_WHEN_KIND.finditer(text):
            if not mask[m.start()]:
                continue
            brace = text.find("{", m.end())
            if brace < 0:
                continue
            end = span(text, mask, brace)
            for label in KOTLIN_CASE_LABEL.finditer(text, brace, end):
                if brace_depth(text, mask, brace, label.start()) != 1:
                    continue
                for name in KOTLIN_KIND_NAME.finditer(label.group(1)):
                    out.append((path.name, name.group(1),
                                line_of(text, label.start() + name.start())))
        for m in KOTLIN_KIND_COMPARE.finditer(text):
            if mask[m.start()]:
                out.append((path.name, m.group(1), line_of(text, m.start())))
        for m in KOTLIN_EVENT_CONST.finditer(text):
            if mask[m.start()]:
                out.append((path.name, m.group(1), line_of(text, m.start())))
    return out


def main() -> int:
    verbose = "-v" in sys.argv

    arms, left_to_a_surface = stream_table()
    message = sse_default_name()
    dispatched = {name for name, _line in arms} | set(left_to_a_surface) | {message}
    if not dispatched:
        print("::error::read no dispatched event names at all - this check would "
              "pass having checked nothing")
        return 1
    bootstrap, bootstrap_at = bootstrap_types()

    # ---- the listening side -------------------------------------------------
    # Only two shapes count as a read of a BUS kind, and both are deliberately
    # narrow: a branch inside an `onEvent(...)` handler (where the frame is the
    # argument), and a comparison against a variable actually called `frame`
    # (jarvis-link.js's own `noteWellbeing`, registered inside its EV_EVENT
    # listener). Anything wider sweeps in the chat, job, retirement and memory
    # kinds, which are different namespaces with the same word "kind".
    unreachable: list[tuple[str, str, int, str, int]] = []
    hud_types: dict[str, tuple[str, int]] = {}
    bus_reads: set[tuple[str, str, int]] = set()        # (file, kind, line)
    pages = [p for p in sorted(SRC.rglob("*")) if p.suffix in (".js", ".html")]
    for path in pages:
        text = path.read_text(encoding="utf-8", errors="replace")
        mask = code_mask(text)
        for kind, begin, end, line in event_source_handlers(text, mask):
            hud_types[kind] = (path.name, line)
            for name, name_line in kind_reads(text, mask, begin, end):
                if name != kind:
                    unreachable.append((path.name, kind, line, name, name_line))
        for begin, end, _line in on_event_handlers(text, mask):
            bus_reads |= {(path.name, name, name_line)
                          for name, name_line in kind_reads(text, mask, begin, end)}
        for m in re.finditer(r'frame\s*\.\s*kind\s*[!=]==?\s*"([a-z][a-z0-9_]*)"', text):
            if mask[m.start()]:
                bus_reads.add((path.name, m.group(1), line_of(text, m.start())))

    readers: dict[str, list[str]] = {}
    for page, name, line in sorted(bus_reads):
        readers.setdefault(name, []).append(f"{page}:{line}")
    for kind, (page, line) in hud_types.items():
        readers.setdefault(kind, []).append(f"a listener at {page}:{line}")
    # The phone, from Kotlin. It is a READER for check 3 and a READ for check
    # 2, exactly as a page is - and it has no dead-branch class, because every
    # frame reaches its one `when` (see the module docstring).
    phone = phone_reads()
    for page, name, line in phone:
        readers.setdefault(name, []).append(f"{page}:{line}")

    problems = False
    # Every recorded break this run actually reports, and every unrecorded
    # finding. The first list is printed, loudly, whether or not the run is
    # otherwise green; the second one is what sets the exit code.
    recorded: dict[tuple, tuple[str, str, int, str, str]] = {}
    unrecorded: list[tuple[str, str, str]] = []
    stale: list[tuple] = []

    # Each check is reported under its own heading, so each keeps its own list
    # of what it could not record. An entry that is found and recorded goes in
    # `recorded` and is printed at the end, whatever else the run found.
    def entry_for(check: str, where: str, why: str) -> None:
        unrecorded.append((
            check,
            f"  {where}",
            f"add a recording for {why}",
        ))

    # 1. The headline: a kind read in a handler registered for another type.
    new_unreachable: list[str] = []
    if unreachable:
        for page, kind, handler_line, name, name_line in sorted(unreachable, key=lambda r: r[4]):
            found = known_break("1 a read that can never arrive", page, name_line, kind, name)
            detail = (f"{page}:{name_line}  reads `{name}` in the `{kind}` handler "
                      f"registered at {page}:{handler_line} - the frame arrives as "
                      f"type `{name}`, so this branch never runs")
            if found is None:
                new_unreachable.append(detail)
                entry_for("a read that can never arrive", detail,
                          f"check 1, {page}:{name_line}, the `{kind}` handler, name `{name}`")
            else:
                recorded[("1 a read that can never arrive", page, name_line, kind, name)] = \
                    (page, kind, handler_line, name, name_line)
    if new_unreachable:
        problems = True
        print("::error::the HUD's stream handler reads event kinds that can never "
              "reach it - hud_bootstrap.js dispatches each frame with its KIND as "
              "the event type (`deliver`, hud_bootstrap.js:%d), and an EventSource "
              "delivers an event only to listeners registered for that exact type "
              "(`onmessage` is type `message` and nothing else). NOTHING BELOW IS "
              "RECORDED IN KNOWN_BREAKS, so it is either new or the recorded entry "
              "no longer matches line for line:"
              % bootstrap_at.get("<payload.kind>", 0))
        for detail in new_unreachable:
            print("  " + detail)
        print("  A recorded break is not a licence to add another: either fix this "
              "one, or add its own entry to KNOWN_BREAKS, with the reason it cannot "
              "be fixed in this repository and where the real fix belongs. An entry "
              "is keyed on check + file + line + the kind the handler is registered "
              "for + the name read, so it cannot cover a different branch.")

    # 2. A listener or a read with no producer anywhere in this tree - the
    # pages and the phone alike. The phone's names are reported with the .kt
    # file they are read in, so a finding names the client it is about.
    unknown = sorted(
        {(name, f"{page}:{line}") for page, name, line in bus_reads
         if name not in dispatched and name not in SENT_BY_THE_BACKEND}
        | {(kind, f"{page}:{line}") for kind, (page, line) in hud_types.items()
           if kind not in dispatched and kind not in SENT_BY_THE_BACKEND
           and kind not in ("open", "error")}
        | {(name, f"{page}:{line}") for page, name, line in phone
           if name not in dispatched and name not in SENT_BY_THE_BACKEND})
    new_unknown: list[str] = []
    if unknown:
        for name, where in unknown:
            page, _colon, at = where.rpartition(":")
            found = known_break("2 a name no producer here writes down", page, int(at), "", name)
            if found is None:
                new_unknown.append(f"{name}  (read at {where})")
                entry_for("a name no producer here writes down", f"{name}  (read at {where})",
                          f"check 2, {where}, name `{name}`")
            else:
                recorded[("2 a name no producer here writes down", page, int(at), "", name)] = \
                    (page, "", int(at), name, int(at))
        if new_unknown:
            problems = True
            print("::error::a page or the phone reads an event name no producer this "
                  "check READS writes down - add it to SENT_BY_THE_BACKEND in this "
                  "script with a one-line reason, or fix the name. Any name listed "
                  "below is NOT recorded in KNOWN_BREAKS:")
            for name_where in new_unknown:
                print("  " + name_where)

    # 3. A name the shell dispatches that nothing reads.
    # An entry here would have no file, line or handler kind to name - a
    # dispatched name comes from a Rust arm, and the finding is the name
    # itself - so it is keyed on the name alone. Nothing is recorded today:
    # this is the check that found `persona`.
    unread = sorted(n for n in dispatched
                    if n not in readers and n not in CONSUMED_WITHOUT_A_PAGE)
    new_unread: list[str] = []
    if unread:
        for name in unread:
            found = known_break("3 a name nothing reads", f"<{name}>", 0, "", name)
            if found is None:
                new_unread.append(name)
                entry_for("a name nothing reads", name, f"check 3, name `{name}`")
            else:
                recorded[("3 a name nothing reads", f"<{name}>", 0, "", name)] = \
                    (f"<{name}>", "", 0, name, 0)
        if new_unread:
            problems = True
            print("::error::the shell dispatches an event name no page and no Rust arm "
                  "reads - either a dead sender, or add it to CONSUMED_WITHOUT_A_PAGE "
                  "with a one-line reason. Any name listed below is NOT recorded in "
                  "KNOWN_BREAKS:")
            for name in new_unread:
                print("  " + name)

    # An entry that is no longer reported is printed rather than ignored: the
    # branch may have been fixed (good - delete the entry, so the check is
    # whole again), or the handler may have moved (the finding is still real,
    # and it is now failing above as an unrecorded one).
    for key in KNOWN_BREAKS:
        if key not in recorded:
            stale.append(key)
    if stale:
        print("::error::a break recorded in KNOWN_BREAKS was NOT reported by this run "
              "- delete the entry if the branch is fixed, or move it to where the "
              "branch is now, because a stale entry is the one way this list could "
              "quietly absorb a real finding:")
        for check, page, line, kind, name in sorted(stale, key=lambda k: (k[1], k[2], k[4])):
            where = f"{page}:{line}" if line else f"{page} (no read line)"
            handler = f" in the `{kind}` handler" if kind else ""
            print(f"  check {check}: {where}{handler} reads `{name}` - recorded, not reported")
        problems = True

    if recorded:
        # Printed whether or not the rest of the run is green, because the whole
        # point of a recorded break is that it stays visible. A break that is
        # recorded and never printed is an ignore list with extra steps.
        print()
        print("the HUD's live event path is broken where it lives outside this "
              "repository; these are recorded in KNOWN_BREAKS, so they do not fail "
              "this check, and they are printed on every run so they cannot be "
              "forgotten:")
        for key in sorted(recorded, key=lambda k: (k[0], k[1], k[2], k[4])):
            _check, page, at, kind, name = key
            if kind:
                print(f"  {page}:{at}  reads `{name}` in the `{kind}` handler - an "
                      f"EventSource never calls that handler for type `{name}`")
            else:
                print(f"  {page}:{at}  `{name}` is read here and no line this check "
                      f"reads writes the name down")
            print(f"      cannot be fixed in this repository: {KNOWN_BREAKS[key].reason}")
            print(f"      the real fix belongs: {KNOWN_BREAKS[key].fix}")

    if verbose:
        for name in sorted(dispatched):
            where = ", ".join(sorted(set(readers.get(name, [])))) \
                or "nothing (CONSUMED_WITHOUT_A_PAGE)"
            print(f"  {name:<14} {where}")
        for name in sorted(SENT_BY_THE_BACKEND):
            print(f"  {name:<14} backend, not written down here: "
                  f"{SENT_BY_THE_BACKEND[name]}")

    if problems:
        return 1

    print(f"{len(dispatched)} event name(s) dispatched across the two roads; every "
          f"one is read, or listed in this script as consumed in Rust.")
    print(f"The HUD's EventSource shim dispatches "
          f"{sorted(t for t in bootstrap if t != '<payload.kind>')} plus the frame's "
          f"own kind as the type; the page registers listeners for {sorted(hud_types)} "
          f"- and only for those.")
    print(f"The phone ({PHONE.relative_to(REPO).as_posix()}) reads "
          f"{len({name for _page, name, _line in phone})} distinct event name(s) in "
          f"Kotlin - `when (event.kind)` labels, `event.kind == \"...\"` and the "
          f"`const val EVENT` strings - and every one is either dispatched here or "
          f"listed above as published by the backend.")
    print(f"{len(SENT_BY_THE_BACKEND)} name(s) are published by the backend rather "
          f"than written down in the files this check reads, each listed with its "
          f"reason.")
    if recorded:
        print(f"{len(recorded)} known break(s) reported, each recorded in "
              f"KNOWN_BREAKS - the HUD's stream handler reads kinds that arrive as "
              f"their own event type, and the real fix belongs in the BACKEND's copy "
              f"of jarvis_hud.html, which this repository holds as a byte-for-byte "
              f"vendored copy it must not edit. A finding NOT recorded there still "
              f"exits 1.")
    else:
        print("No known break was reported by this run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

