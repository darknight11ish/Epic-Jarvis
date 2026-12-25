"""The pretend PC one scorecard case runs on.

Real Atlas code, with three things replaced:

  * the model - a "pretend model" that says exactly what the case scripted;
  * the approval gate - every card is noted down and answered "yes", or "no"
    when the case says so;
  * the network and starting programs - both fail.

Each case runs in its own process with its own empty settings folder
(scorecard.py makes it), so nothing here can see or change the owner's Atlas.

WHAT THIS IS NOT. The real chat route (jarvis_hud.py's do_POST) is not run.
`World.say` copies its order by hand: the fixed commands first
(jarvis_quick.answer_turn), else the tool loop (jarvis_agent.run_local_turn),
then this PC's record of the turn (jarvis_chat_log.record_turn). A fault in
the route itself, or in an app, is not seen here.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: What each screen puts on a chat request (jarvis_hud.html, commands.rs
#: `chat_extras`, ChatSession.kt): the device name, and how the words are tagged.
SCREENS = {
    "pc_main": {"device": "hud", "message": {"provenance": "typed"}},
    "atlas_bar": {"device": "desktop", "message": {"provenance": "typed"}},
    "phone": {"device": "phone", "message": {"provenance": "typed"}},
    "live": {"device": "phone", "message": {"provenance": "voice", "live": True}},
}

#: The model's window: the General preset's written size. Without one the loop
#: assumes a very small window and folds the earlier turns away.
CONTEXT = 32768

KEY = bytes(32)          # the made-up key the case's chat history is sealed with


class Blocked(Exception):
    """The case tried to leave the pretend PC."""


class NotRun(Exception):
    """The case could not be judged here. Never counted as a pass."""


def _wall_off() -> None:
    """No network, no programs started."""
    def no(*_a, **_k):
        raise OSError("the core scorecard has no network and starts no programs")

    socket.socket.connect = no
    socket.socket.connect_ex = no
    socket.create_connection = no
    socket.getaddrinfo = no
    subprocess.Popen = type("Popen", (), {"__init__": no})
    if hasattr(os, "startfile"):
        os.startfile = no
    os.system = no


def _inside_sandbox() -> Path:
    where = os.environ.get("JARVIS_SCORECARD_SANDBOX", "")
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME",
                 "JARVIS_HOME", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        if not where or os.environ.get(name) != where:
            raise SystemExit(f"world.py runs only inside scorecard.py's empty folder "
                             f"({name} is not it). Nothing was run.")
    if os.environ.get("JARVIS_BACKEND"):
        raise SystemExit("JARVIS_BACKEND is set. Nothing was run.")
    return Path(where)


class Turn:
    def __init__(self, by, reply, intent="", requests=None, cards=None, ran=None):
        self.by = by                    # "fixed" (no model) or "model"
        self.reply = reply              # the words the screen would show
        self.intent = intent
        self.requests = requests or []  # what was sent to the pretend model
        self.cards = cards or []        # gate actions asked about
        self.ran = ran or []            # tools that really ran

    def sent(self) -> str:
        """Everything the model was given, as one string."""
        return json.dumps(self.requests, ensure_ascii=False, default=str)

    def short(self) -> str:
        return f"[{self.by}] {' '.join(self.reply.split())[:220]}"


class World:
    def __init__(self):
        self.folder = _inside_sandbox()
        _wall_off()
        for p in (str(BACKEND), str(BACKEND / "rebuilt")):
            if p not in sys.path:
                sys.path.append(p)
        import _ollama_wire
        import jarvis_agent
        import jarvis_chat_log
        import jarvis_quick
        self.W, self.AG, self.H, self.Q = _ollama_wire, jarvis_agent, jarvis_chat_log, jarvis_quick
        # The chat history of this case: a made-up key, never Windows'
        # Credential Manager, which the empty folder does not hide.
        self.H.get_existing_key = lambda *a, **k: KEY
        self.H.get_or_create_key = lambda *a, **k: KEY
        self.log = self.H.ChatLog(self.folder / "chat-history.db",
                                  self.folder / "chat-history.json", lambda: KEY)
        self.H.use(self.log)
        self.chats: dict = {}

    # -- the stores a case looks at afterwards ------------------------------
    def schedule(self):
        import jarvis_schedule
        return jarvis_schedule.get()

    def jobs(self, kind) -> list:
        """What is still on the list of one kind (reminder, alarm, ...)."""
        return [j for j in self.schedule().listed() if j.get("kind") == kind]

    def todos(self) -> list:
        return list(self.schedule().todos())

    def goals(self) -> list:
        import jarvis_goals
        got = jarvis_goals.get().list()
        if isinstance(got, dict):
            got = got.get("goals", [])
        return list(got)

    # -- one turn -----------------------------------------------------------
    def say(self, words, *, screen="phone", chat="scorecard-chat-01", model=(),
            deny=False, tools=None, extra=None, before=None, temporary=False) -> Turn:
        """The owner says `words` on `screen`.

        `model`: the pretend model's replies, one per round: a string, or
        ("call", tool, args). The last one repeats if it is asked again.
        `before`: messages to put in the chat first (an answer the case
        wants Atlas to have just given). `extra`: more fields on the owner's
        message (an attached file). `tools`: the tools switched on (all).
        """
        shape = SCREENS[screen]
        history = self.chats.setdefault(chat, [])
        history.extend(before or [])
        message = dict({"role": "user", "content": words}, **shape["message"])
        message.update(extra or {})
        if message.get("live"):
            # What the PC's speech route does for a real spoken turn.
            self.H.note_transcript(words, strictness="normal", model="pretend", mode="live")
        history.append(message)
        body = {"messages": [dict(m) for m in history], "conversation_id": chat,
                "device": shape["device"], "stream": True}
        if temporary:
            body["temporary"] = True

        # As the chat route calls it: a fixed answer is recorded by
        # answer_turn itself, never here (the route returns before its own
        # record), so a lost History turn is not hidden by this harness.
        quick = self.Q.answer_turn(json.loads(json.dumps(body)),
                                   peer="127.0.0.1", local="127.0.0.1")
        if quick is not None:
            turn = Turn("fixed", quick.reply, quick.intent)
        else:
            turn, record = self._ask_model(body, list(model) or ["Okay."], deny, tools)
        # The bytes of an attached file are not part of the chat that is re-sent.
        message.pop("attachment", None)
        history.append({"role": "assistant", "content": turn.reply})
        if quick is None:
            self.H.record_turn(body, lane="local", turn=record)
        return turn

    def _ask_model(self, body, script, deny, tools):
        requests, cards, out = [], [], []

        def next_reply():
            return script.pop(0) if len(script) > 1 else script[0]

        def opener(url, payload):
            requests.append(json.loads(json.dumps(payload, default=str)))
            reply = next_reply()
            if isinstance(reply, tuple):
                events = [("tool_calls", [{"id": f"call_{len(requests)}", "name": reply[1],
                                           "arguments": json.dumps(reply[2])}]),
                          ("done", "tool_calls")]
            else:
                half = max(1, len(reply) // 2)
                events = [("content", reply[:half]), ("content", reply[half:]),
                          ("done", "stop")]
            return self.W.FakeResponse(self.W.stream(events))

        def gate(action, detail, prompt):
            cards.append(action)

            class Verdict:
                allowed = not deny
                reason = "denied by a human" if deny else "approved"
            return Verdict()

        def no_get(*_a, **_k):
            raise OSError("no network")

        self.AG._get_json = no_get
        self.AG._open_stream = opener
        self.AG._post = no_get
        got = self.AG.run_local_turn(
            [dict(m) for m in body["messages"]], "pretend-model",
            ollama_url="http://127.0.0.1:9", stream_out=out.append,
            enabled_tools=set(self.AG.TOOLS) if tools is None else set(tools),
            gate_check=gate, open_stream=opener, request=body, record_chain=lambda s: None,
            on_step=lambda s: None, lane_choice=None, manner=None,
            model_waking=lambda u, m: False, context_length=CONTEXT)
        if not requests:
            raise NotRun("the pretend model was never asked")
        turn = Turn("model", screen_words(b"".join(out)), "", requests, cards,
                    list(got.get("tools_ran") or []))
        record = dict(got, answer=got.get("answer"))
        return turn, record


def screen_words(raw: bytes) -> str:
    """The words an app would show, out of what the turn wrote."""
    words = []
    for line in raw.split(b"\n"):
        line = line.strip()
        if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
            continue
        try:
            obj = json.loads(line[5:])
        except ValueError:
            continue
        if "error" in obj:
            words.append(str(obj["error"]))
            continue
        for choice in obj.get("choices") or []:
            words.append((choice.get("delta") or {}).get("content") or "")
    return "".join(words)
