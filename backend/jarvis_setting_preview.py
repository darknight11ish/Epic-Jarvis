"""jarvis_setting_preview.py - what would this sentence change? It changes nothing.

The Settings search box (2026-12-22, the owner's choice: a typed change is SHOWN,
then pressed). "turn off web search" shows "Web search: on -> off" with a Change
button; pressing it sends that same sentence through ordinary chat, so every
approval card and refusal is the one chat already has.

NEW MODULE, shipped whole. It calls only `jarvis_quick.match` (the reading half
of the chat fast path, never `run`) and the read-only state readers. It saves,
logs and sends nothing. One route, POST /api/setting-preview {"text"} - POST so
the owner's words never sit in an address - installed by
jarvis_brain_reads.install(). JARVIS-API.md "Setting preview".

Only three kinds of change are shown: an app's own setting kept by the PC app,
an on/off switch, and a named choice. Everything else answers {"change": null}
and the box stays an ordinary search.
"""
from __future__ import annotations

import json
import re

PATH = "/api/setting-preview"
MAX_TEXT = 200

#: A sentence that may ask for more than one thing is not previewed: the row
#: would name one change and the chat could make two.
_SEVERAL = re.compile(r"\b(?:and|then|also)\b|[;\n]", re.IGNORECASE)


def _cap(words: str) -> str:
    words = str(words or "").strip()
    return words[:1].upper() + words[1:]


def _onoff(value) -> str:
    return "on" if value else "off"


def preview(text, *, surface: str = "pc") -> dict:
    """{"ok": True, "change": {"what", "to", "now"} | None}. `now` is None when
    this PC cannot read it (an app keeps its own settings)."""
    none = {"ok": True, "change": None}
    words = " ".join(str(text or "").split())
    if not words or len(words) > MAX_TEXT or words.endswith("?"):
        return none
    try:
        import jarvis_quick as Q
        import jarvis_settings_registry as R
        intent = Q.match(words)
        if intent is None:
            return none
        key = str(intent.f.get("key") or "")
        value = intent.f.get("value")
        now = None
        if intent.name == "app_setting":
            setting = R.app_setting(key)
            app = R.APP_PHONE if surface == R.APP_PHONE else R.APP_PC
            if setting is None or app not in setting.apps:
                return none
            what = setting.label
            to = setting.value_words(value) if setting.choices else _onoff(value)
        elif intent.name == "settings_bool":
            setting = next((b for b in R.BOOL_SETTINGS if b.key == key), None)
            if setting is None:
                return none
            what = setting.names[0]
            on = bool(intent.f.get("on"))
            to = setting.on_word if on else setting.off_word
            import jarvis_feature_guide as G
            state = G.read_state(key)
            if state is not None:
                now = setting.on_word if state else setting.off_word
        elif intent.name == "settings_choice":
            setting = next((c for c in R.CHOICE_SETTINGS if c.key == key), None)
            if setting is None:
                return none
            what = setting.names[0]
            to = next((said for said, kept in setting.options().items() if kept == value),
                      str(value))
        else:
            return none
        # "tokens and speed under answers" is one setting's name, not two asks.
        rest = words.lower()
        for name in sorted(getattr(setting, "names", ()), key=len, reverse=True):
            rest = rest.replace(str(name).lower(), " ")
        if _SEVERAL.search(rest):
            return none
    except Exception:  # noqa: BLE001 - a preview that cannot be made is no preview
        return none
    return {"ok": True, "change": {"what": _cap(what), "to": str(to), "now": now}}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer POST /api/setting-preview after the server's own origin and token
    checks; every other request goes to the original handler."""
    if handler_cls.__dict__.get("_jarvis_setting_preview_on"):
        return "  preview    Setting preview (already on)"
    post0 = getattr(handler_cls, "do_POST", None)

    def do_POST(self):
        from urllib.parse import urlsplit
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != PATH:
            if post0 is None:
                return self._send(404, {"error": "that address is not a Jarvis route"})
            return post0(self)
        try:
            if not origin_ok(self):
                return self._send(403, {"error": "cross-origin request refused"})
            if not token_ok(self):
                return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        except Exception:
            return self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        if read_body is None:
            return self._send(501, {"ok": False, "why": "This PC cannot read the request."})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > 4096:
                return self._send(413, {"ok": False, "why": "That request is too big."})
            body = json.loads(raw)
            text = body.get("text")
        except Exception:
            text = None
        if not isinstance(text, str):
            return self._send(400, {"ok": False, "why": "Send {\"text\": \"...\"}."})
        return self._send(200, preview(text))

    handler_cls.do_POST = do_POST
    handler_cls._jarvis_setting_preview_on = True
    return "  preview    Setting preview: on"
