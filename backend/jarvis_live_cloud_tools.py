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
  any_with_card  any tool's result may go, a file's text included, but only
                 after ONE card that shows exactly the text that would leave
                 (`RESULT_ACTION`, "live_cloud_tool_result"). A refusal sends
                 the cloud one fixed sentence instead. This bends the first
                 rule one result at a time, by the owner's own choice.

In BOTH, anything that looks like a password, key or card number is never
sent (the same check every cloud send uses), and a result is cut to
`MAX_RESULT_CHARS` - the card shows the cut text, which is exactly what goes.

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
#: which already went), and Atlas's own public help.
SAFE_TOOLS = frozenset({
    "calculator", "web_search", "read_web", "read_web_page", "read_web_pages",
    "set_timer", "set_reminder", "product_check", "feature_guide",
})

RESULT_ACTION = "live_cloud_tool_result"
MAX_RESULT_CHARS = 4000
MAX_ANSWER_TOKENS = 1024
TIMEOUT_S = 60.0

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


def _gate(action: str, detail: dict, prompt: str):
    return _lc()._gate(action, detail, prompt)


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text") or "") for p in content
                        if isinstance(p, dict) and p.get("type") in (None, "text"))
    return ""


def allowed_tools(enabled, mode: str) -> Optional[set]:
    """The tool names the cloud may be offered in this mode."""
    names = None if enabled is None else set(enabled)
    if mode == "any_with_card":
        return names
    return set(SAFE_TOOLS) if names is None else names & set(SAFE_TOOLS)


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

    # -- the clean request -------------------------------------------------
    def _result(self, name: str, content: str) -> str:
        text = str(content or "")[:MAX_RESULT_CHARS]
        if _secret(text):
            return KEPT_SECRET
        if self.mode == "private_safe":
            return text if name in SAFE_TOOLS else KEPT_PRIVATE
        key = hashlib.sha256(f"{name}\0{text}".encode("utf-8")).hexdigest()
        if key not in self._decided:
            verdict = self._gate(
                RESULT_ACTION,
                {"text": (f"Send the result of \"{name}\" to Live's free cloud brain? "
                          "Exactly this text would leave this PC:\n\n" + text),
                 "tool": name},
                f"send the result of {name} to the cloud")
            self._decided[key] = text if getattr(verdict, "allowed", False) else KEPT_REFUSED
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
        for m in msgs[last + 1:]:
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
                            "content": self._result(name, _text_of(m.get("content")))})
        tools = payload.get("tools")
        offered = []
        allowed = allowed_tools(None, self.mode)
        for t in tools if isinstance(tools, list) else []:
            fn = t.get("function") if isinstance(t, dict) else None
            if isinstance(fn, dict) and (allowed is None or fn.get("name") in allowed):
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
        state = (self._lane_state or _api().lane_state)(LC.LIVE_LANE)
        if not state.get("url") or not state.get("key"):
            return self._fallback(url, payload, state.get("problem") or "no free service is ready")
        body = self.clean(payload)
        if body is None:
            return self._fallback(url, payload, "no question to send")
        body["model"] = state["model"]
        try:
            cap_field = _api().PRESETS[state["pid"]].cap_field or "max_tokens"
        except Exception:                                       # noqa: BLE001
            cap_field = "max_tokens"
        body[cap_field] = MAX_ANSWER_TOKENS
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
