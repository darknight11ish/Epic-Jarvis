#!/usr/bin/env python3
"""jarvis_live_cloud_tools.py - "the cloud asks, this PC runs" for Atlas Live.

THE OWNER'S PICKS (2026-12-19). With Live's free cloud brain on, the `tools`
setting says where Atlas's tools run: they stay on this PC (the starting
choice), or the cloud brain asks for a tool, this PC runs it behind its usual
cards, and the tool's result goes back to the cloud. For that second choice
the owner then chose BOTH of these as the `results` setting:

  private_safe   (the starting choice) only results that are not private go
                 to the cloud: web search, reading a web page, the
                 calculator, timers, reminders and the like (`SAFE_TOOLS`).
                 Email, files, passwords and memory never do - the cloud is
                 not even offered those tools, so it cannot ask for them, and
                 such a question is answered on this PC. This is Atlas's
                 first rule kept exactly.
  any_with_card  email and files too (`EMAIL_AND_FILE_TOOLS`), each result,
                 public ones included, only after ONE card that shows exactly
                 the text that would leave (`RESULT_ACTION`,
                 "live_cloud_tool_result"). A refusal sends the cloud one fixed
                 sentence instead. This bends the first rule for email and
                 files, one result at a time, by the owner's own choice, and
                 for nothing else: memory, notes, calendar, the screen, the
                 phone and saved logins are never offered and never sent.

In BOTH, anything that looks like a password, key or card number is never
sent (the same check every cloud send uses), and a result is cut to
`MAX_RESULT_CHARS`, and further until the whole card fits the 4,000
characters the gate keeps - the card shows the cut text, which is exactly
what goes.

PRIVATE RESULTS HAVE NO "APPROVE ONCE" AND NO STANDING YES (the owner's
ruling, 2026-12-22). With `any_with_card` every result raises its own card,
whatever Live's approval setting or a session yes says (those cover the
question's words only), and only a person's own "approved" answer sends it:
a tier edited to "auto" or "notify" sends nothing.

HOW IT RUNS. Only during a Live turn that `jarvis_router` kept on this PC with
gate "live_cloud_tools" (jarvis_live_cloud.route() decided it, after every
privacy gate and the owner's approval setting). The turn is the ordinary
local turn - `jarvis_agent.run_local_turn` runs every tool, through the gate,
exactly as always - and only the ROUND REQUEST changes: `Relay` stands in for
the agent's request to the local model and sends instead a clean request to
the Live free service. Clean means: one fixed instruction, the owner's newest
question as they said it, and this turn's own tool calls and (filtered)
results - never the PC's rules, recalled facts, earlier answers or anything
the local model was told. If the free service cannot be used for any reason
(none ready, the egress gate says no, it ran out, it failed), that round goes
to the local model instead, as if this module were not here.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from typing import Callable, Optional

#: Tools whose results carry nothing private of the owner's: the web, sums,
#: timers and reminders (the reminder's words are the owner's own question,
#: which already went), and Atlas's own public help. NOT product_check: it
#: reads a page in the owner's own signed-in browser, which can carry account
#: details.
SAFE_TOOLS = frozenset({
    "calculator", "web_search", "read_web", "read_web_page", "read_web_pages",
    "set_timer", "set_reminder", "feature_guide",
})

#: The private results the owner's ruling of 2026-12-22 lets a card release:
#: email and files, read-only tools only. Nothing else private is ever offered.
EMAIL_AND_FILE_TOOLS = frozenset({
    "email_check", "file_read", "my_files", "project_read",
})

RESULT_ACTION = "live_cloud_tool_result"
MAX_RESULT_CHARS = 3500
MAX_ANSWER_TOKENS = 1024
TIMEOUT_S = 60.0
#: The whole card detail, as the gate stores it, stays under this many
#: characters: the gate keeps only the first 4,000, and a cut card would hide
#: text that was about to leave.
CARD_DETAIL_LIMIT = 3_960

INSTRUCTION = (
    "You are Atlas, a voice assistant talking with one person. Keep answers "
    "short and easy to listen to. You may ask for the tools you are offered; "
    "they run on the person's own PC and you get their results. You cannot "
    "see their files, email, memory, passwords or settings.")

KEPT_PRIVATE = ("This result stays on the person's PC because it may be "
                "private. Tell them Atlas will answer that part on their PC.")
KEPT_SECRET = ("This result stays on the person's PC because it looks like it "
               "holds a password, key or card number.")
KEPT_REFUSED = "The person kept this result on their PC."
KEPT_SCREENSHOT = ("This result comes from the person's screenshots, which never leave their PC. "
                   "Tell them Atlas will answer that part on their PC.")


def _lc():
    import jarvis_live_cloud as LC                              # noqa: PLC0415
    return LC


def _api():
    import jarvis_chatbot_api as API                            # noqa: PLC0415
    return API


def _secret(text: str) -> bool:
    try:
        import jarvis_router as R                               # noqa: PLC0415
        return bool(R.looks_like_a_secret(text))
    except Exception:                                           # noqa: BLE001
        return True                                             # cannot check: keep it here


def _private(text: str) -> bool:
    try:
        import jarvis_router as R                               # noqa: PLC0415
        return bool(R.is_private(text))
    except Exception:                                           # noqa: BLE001
        return True                                             # cannot check: keep it here


def _stays_here(question: str) -> str:
    try:
        return _lc()._stays_here(question)
    except Exception:                                           # noqa: BLE001
        return "this PC could not run its privacy checks"


def _gate(action: str, detail: dict, prompt: str):
    return _lc()._gate(action, detail, prompt)


def _screenshot(name: str, content: str, args: str) -> bool:
    """True when this result is from a screenshot: its words are known, or a
    file or email tool named a screenshot file. No card can release it
    (2026-12-27: screenshots never go to a cloud model)."""
    try:
        import jarvis_screenshot_lock as lock                   # noqa: PLC0415
        if lock.carries(content) or lock.carries(args):
            return True
        return name in EMAIL_AND_FILE_TOOLS and (lock.from_screenshot_file(content)
                                                 or lock.from_screenshot_file(args))
    except Exception:                                           # noqa: BLE001
        return True                                             # cannot check: keep it here


def card_detail(name: str, text: str, cut: bool) -> dict:
    """The card for one result: what is asked, then exactly what would leave."""
    more = " (the result is longer; only this part would go)" if cut else ""
    return {"text": (f"Send the result of \"{name}\" to Live's free cloud brain? "
                     f"Exactly this text would leave this PC{more}:\n\n" + text),
            "tool": name}


def fit_for_card(name: str, full: str) -> str:
    """As much of `full` as one card can show whole. What this returns is both
    what the card shows and what is sent."""
    text = full[:MAX_RESULT_CHARS]
    while text:
        over = (len(json.dumps(card_detail(name, text, len(text) < len(full))))
                - CARD_DETAIL_LIMIT)
        if over <= 0:
            break
        # One character is at most 12 characters of JSON (a surrogate pair).
        text = text[:max(0, len(text) - max(1, over // 12))]
    return text


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text") or "") for p in content
                        if isinstance(p, dict) and p.get("type") in (None, "text"))
    return ""


def allowed_tools(enabled, mode: str) -> Optional[set]:
    """The tool names the cloud may be offered in this mode."""
    ok = set(SAFE_TOOLS)
    if mode == "any_with_card":
        ok |= EMAIL_AND_FILE_TOOLS
    return ok if enabled is None else set(enabled) & ok


class Relay:
    """Stands in for `jarvis_agent`'s round request (`open_stream(url, body)`)."""

    def __init__(self, original: Callable, *, mode: str,
                 gate_check: Optional[Callable] = None,
                 lane_state: Optional[Callable] = None,
                 send: Optional[Callable] = None,
                 egress: Optional[Callable] = None):
        self.original = original
        self.mode = mode if mode in ("private_safe", "any_with_card") else "private_safe"
        self._gate = gate_check or _gate
        self._lane_state = lane_state
        self._send = send
        self._egress = egress
        self._decided: dict = {}           # result digest -> text that may go
        self.used_cloud = False
        self.fell_back = ""
        #: A sentence the owner must hear (OpenRouter had nobody who keeps
        #: nothing). jarvis_agent says it after the answer.
        self.notice = ""

    # -- the clean request -------------------------------------------------
    def _result(self, name: str, content: str, call: str = "", args: str = "") -> str:
        full = str(content or "")
        if _secret(full):               # the whole result: a cut can split a key
            return KEPT_SECRET
        if _screenshot(name, full, args):
            return KEPT_SCREENSHOT
        if self.mode == "private_safe":
            if name not in SAFE_TOOLS or _private(full):
                return KEPT_PRIVATE
            return full[:MAX_RESULT_CHARS]
        if name not in SAFE_TOOLS and name not in EMAIL_AND_FILE_TOOLS:
            return KEPT_PRIVATE         # no card can release it
        # One card per tool call. `call` names this call's place in the turn,
        # so a later round that repeats the history does not ask again, and a
        # second call that happens to answer the same text does.
        key = hashlib.sha256(f"{call}\0{name}\0{full}".encode("utf-8")).hexdigest()
        if key not in self._decided:
            shown = str(name or "")[:60]
            text = fit_for_card(shown, full)
            if not text and full:
                self._decided[key] = KEPT_REFUSED
                return KEPT_REFUSED
            verdict = self._gate(
                RESULT_ACTION, card_detail(shown, text, len(text) < len(full)),
                f"send the result of {shown} to the cloud")
            # Only a person's own yes. "auto" and "notify" (a hand-edited
            # tier) would be a standing approval, which private results never
            # have.
            yes = (getattr(verdict, "allowed", False) is True
                   and getattr(verdict, "outcome", "") == "approved")
            self._decided[key] = text if yes else KEPT_REFUSED
        return self._decided[key]

    def clean(self, payload: dict) -> Optional[dict]:
        """The request the cloud may see, or None when there is nothing safe to
        send (no question to find)."""
        msgs = payload.get("messages") if isinstance(payload, dict) else None
        if not isinstance(msgs, list):
            return None
        last = None
        for i in range(len(msgs) - 1, -1, -1):
            m = msgs[i]
            if isinstance(m, dict) and m.get("role") == "user":
                last = i
                break
        if last is None:
            return None
        question = _text_of(msgs[last].get("content")).strip()
        if not question:
            return None
        out = [{"role": "system", "content": INSTRUCTION},
               {"role": "user", "content": question}]
        names = {}
        asked = {}
        for at, m in enumerate(msgs[last + 1:]):
            if not isinstance(m, dict):
                continue
            if m.get("role") == "assistant" and isinstance(m.get("tool_calls"), list):
                calls = []
                for c in m["tool_calls"]:
                    fn = c.get("function") if isinstance(c, dict) else None
                    if not isinstance(fn, dict) or not fn.get("name"):
                        continue
                    cid = str(c.get("id") or f"call_{len(names)}")
                    names[cid] = str(fn["name"])
                    asked[cid] = (fn.get("arguments") if isinstance(fn.get("arguments"), str)
                                  else json.dumps(fn.get("arguments") or {}))
                    calls.append({"id": cid, "type": "function",
                                  "function": {"name": str(fn["name"]),
                                               "arguments": fn.get("arguments")
                                               if isinstance(fn.get("arguments"), str)
                                               else json.dumps(fn.get("arguments") or {})}})
                out.append({"role": "assistant", "content": _text_of(m.get("content")),
                            "tool_calls": calls})
            elif m.get("role") == "tool":
                cid = str(m.get("tool_call_id") or "")
                name = names.get(cid) or str(m.get("name") or m.get("tool_name") or "")
                out.append({"role": "tool", "tool_call_id": cid,
                            "content": self._result(name, _text_of(m.get("content")),
                                                    f"{at}:{cid}", asked.get(cid, ""))})
        tools = payload.get("tools")
        offered = []
        allowed = allowed_tools(None, self.mode)
        for t in tools if isinstance(tools, list) else []:
            fn = t.get("function") if isinstance(t, dict) else None
            if isinstance(fn, dict) and fn.get("name") in allowed:
                offered.append(t)
        body = {"messages": out, "stream": True}
        if offered:
            body["tools"] = offered
        return body

    # -- the round ---------------------------------------------------------
    def _fallback(self, url, payload, why: str):
        self.fell_back = why
        return self.original(url, payload)

    def __call__(self, url, payload):
        if str(url or "").rstrip("/").endswith("/api/chat"):
            return self._fallback(url, payload, "the local model's own format")
        LC = _lc()
        # Once a round is answered here, the whole turn stays here: the local
        # model has read the PC's rules and recalled facts, so its tool calls
        # and words must not be handed to the cloud afterwards.
        if self.fell_back:
            return self._fallback(url, payload, self.fell_back)
        state = (self._lane_state or _api().lane_state)(LC.LIVE_LANE)
        if not state.get("url") or not state.get("key"):
            return self._fallback(url, payload, state.get("problem") or "no free service is ready")
        question = ""
        for m in reversed(payload.get("messages") or []):
            if isinstance(m, dict) and m.get("role") == "user":
                question = _text_of(m.get("content"))
                break
        stay = _stays_here(question)       # Lockdown, private words, secrets
        if stay:
            return self._fallback(url, payload, stay)
        body = self.clean(payload)
        if body is None:
            return self._fallback(url, payload, "no question to send")
        body["model"] = state["model"]
        try:
            cap_field = _api().PRESETS[state["pid"]].cap_field or "max_tokens"
        except Exception:                                       # noqa: BLE001
            cap_field = "max_tokens"
        body[cap_field] = MAX_ANSWER_TOKENS
        # OpenRouter only through companies that keep nothing. No try around
        # it: a round that cannot ask for that is not sent.
        _api().with_zero_retention(body, state["pid"])
        refusal = (self._egress or (lambda u, b: _api()._egress_refusal(u, b, "live")))(
            state["url"], body)
        if refusal:
            return self._fallback(url, payload, refusal)
        req = urllib.request.Request(
            state["url"], data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {state['key']}"})
        try:
            resp = (self._send or (lambda r: _api()._opener(r.full_url).open(r, timeout=TIMEOUT_S)))(req)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                LC.note_used_up(state["pid"], retry_after=float(ra) if str(ra or "").isdigit() else None)
            words = _api().zero_retention_refusal(exc.code, state["pid"], state["model"],
                                                  live=True)
            if words:
                self.notice = words + " This PC answered instead."
            return self._fallback(url, payload, f"the free service answered {exc.code}")
        except (urllib.error.URLError, OSError):
            return self._fallback(url, payload, "the free service could not be reached")
        self.used_cloud = True
        return resp


def for_turn(enabled_tools, original: Callable):
    """(streamer, enabled_tools) for this Live turn, or None when the cloud does
    not ask for tools in it."""
    try:
        LC = _lc()
        if not LC.cloud_tools_turn():
            return None
        mode = LC.setting("results")
    except Exception:                                           # noqa: BLE001
        return None
    return Relay(original, mode=mode), allowed_tools(enabled_tools, mode)
