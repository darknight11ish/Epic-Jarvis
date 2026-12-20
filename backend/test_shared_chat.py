#!/usr/bin/env python3
"""test_shared_chat.py - a conversation shared from another AI, read once so
Atlas can carry on from it (jarvis_shared_chat, 2026-12-15).

    python -B backend/test_shared_chat.py

THE OWNER'S QUESTION: "If I were to share links to full conversations with
other AI with atlas (like a Gemini conversation) could Atlas process it and
continue off of it?"

PROVEN HERE, with the gate and the transport stubbed (never a real card,
never a real network fetch):
  1. Which addresses are share links, by shape only.
  2. The turns, "you" and the AI, read from each service's share-page markup,
     with buttons and scripts left out and a repeated turn given once.
  3. The transcript fits: the first question and the newest turns, each cut,
     and a line that says how many were left out.
  4. ONE card under the page reader's own action, whose text is the page
     reader's card with one line on top; ONE fetch of that address; a declined
     card fetches nothing.
  5. The answer names the address the card showed, carries the turns, says
     how to carry on, and marks the turn as having read a page.
  6. A share page with no readable turns says so and asks for a paste, and
     never passes its menus off as the conversation.
  7. "continue" next to a link that is not a share link is not taken.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: This suite must not litter the tree it tests: no .pyc from a plain run.
sys.dont_write_bytecode = True

#: Before ANY import of the backend: a temp config dir, so nothing here can
#: reach the owner's own settings, receipts or chat history.
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-shared-chat-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
(_TMP / "config").mkdir(parents=True, exist_ok=True)
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
(_TMP / "logs").mkdir(parents=True, exist_ok=True)

#: THIS SUITE TESTS THIS CHECKOUT, never the owner's live install. With
#: JARVIS_BACKEND set (which it is on his PC, and in a shell that exports it)
#: `require_shipped` would compare this tree's modules with the installed ones
#: and stop the run - correctly, because a suite must not report on a copy it
#: did not test. The same two pops test_live_parity.py makes, for the same
#: reason.
os.environ.pop("JARVIS_BACKEND", None)
os.environ.pop("JARVIS_CONFIG_DIR", None)

sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_readpage.py", "jarvis_shared_chat.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_local_http as LH  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_readpage as RP  # noqa: E402
import jarvis_shared_chat as SC  # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """Printed and counted apart. A check that did not run is not a pass."""
    SKIPPED.append(why)
    print(f"SKIP  {why}")


# --------------------------------------------------------------------------
#   The two things that must never be real here: the card and the fetch
# --------------------------------------------------------------------------

class FakeGate:
    """The one gate's stand-in: records every call, answers as a person did.

    It is handed to the runner as `gate=`, so the real `jarvis_gate.check` -
    which BLOCKS on the "ask" tier - is never entered by this suite.
    """

    def __init__(self, allowed=True, outcome="approved", tier="ask", reason=""):
        self.allowed = allowed
        self.outcome = outcome
        self.tier = tier
        self.reason = reason
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append({"action": action, "detail": dict(detail or {}),
                           "prompt": prompt})
        return types.SimpleNamespace(allowed=self.allowed, outcome=self.outcome,
                                     tier=self.tier, reason=self.reason, action=action)

    def answers(self):
        return [c["action"] for c in self.calls]


def never_tier(action):
    """A tier reader that is always "ask" - the shipped setting for both."""
    return "ask"


def auto_tier(action):
    return "auto"


class _NoNetwork:
    """`private_fetch_problem` answers "" and the page fetch is injected.

    The only way to get past `RP.prepare` without a real DNS lookup, and past
    `RP.run` without a real GET - the same two replacements test_readpage.py
    makes, for the same reason.
    """

    def __init__(self, body=b"", kind="text/html; charset=utf-8", boom=None):
        self.body, self.kind, self.boom = body, kind, boom
        self.fetches = []

    def fetch(self, url):
        self.fetches.append(url)
        if self.boom is not None:
            raise self.boom
        return self.body, self.kind

    def __enter__(self):
        self._real_problem = LH.private_fetch_problem
        self._real_deps = RP.DEPS
        LH.private_fetch_problem = lambda url: ""
        RP.DEPS = RP.Deps(fetch=self.fetch)
        return self

    def __exit__(self, *exc):
        LH.private_fetch_problem = self._real_problem
        RP.DEPS = self._real_deps
        return False


def a_page(words: str) -> bytes:
    return (b"<html><head><title>The Kettle</title></head><body><main><p>"
            + words.encode("utf-8") + b"</p></main></body></html>")




def read_link(words, gate):
    intent = Q.match(words)
    if intent is None or intent.name != "read_link":
        return None, intent
    return Q._run_read_link(intent.f, gate=gate, tier_of=never_tier,
                            conversation="c-shared"), intent


GEMINI = ("<html><head><title>Gemini - Kettles</title></head><body>"
          "<nav><a>New chat</a><a>Sign in</a></nav>"
          "<user-query><p>Which kettle should I buy for a small kitchen?</p></user-query>"
          "<model-response><div><p>A 1-litre kettle with a cordless base.</p>"
          "<button>Copy</button><script>track()</script></div></model-response>"
          "<user-query><p>And under 40 dollars?</p></user-query>"
          "<model-response><p>The plain steel one at 35 dollars.</p></model-response>"
          "<footer>Gemini can make mistakes</footer></body></html>")

CHATGPT = ("<html><body>"
           "<div data-message-author-role='user'><div>Plan a 3 day trip to Rome</div></div>"
           "<div data-message-author-role='assistant'><div><p>Day 1: the Colosseum.</p>"
           "<p>Day 2: the Vatican.</p></div></div></body></html>")


def t_which_addresses_are_share_links():
    for url, name in (("https://gemini.google.com/share/abc123", "Gemini"),
                      ("https://g.co/gemini/share/abc123", "Gemini"),
                      ("https://chatgpt.com/share/6789-ab", "ChatGPT"),
                      ("https://chat.openai.com/share/6789-ab", "ChatGPT"),
                      ("https://claude.ai/share/0a1b2c", "Claude"),
                      ("https://www.chatgpt.com/share/x", "ChatGPT"),
                      ("https://copilot.microsoft.com/shares/x1", "Copilot"),
                      ("https://grok.com/share/x1", "Grok")):
        check(f"a share link: {url}", SC.service_of(url) == name, SC.service_of(url))
    for url in ("https://gemini.google.com/app/abc123", "https://gemini.google.com/share/",
                "https://example.com/share/abc", "https://chatgpt.com.example.com/share/x",
                "ftp://chatgpt.com/share/x", "", None, "not a link"):
        check(f"not a share link: {url!r}", SC.service_of(url) == "", SC.service_of(url))


def t_the_turns_come_from_the_markup():
    turns = SC.turns_of(GEMINI)
    check("Gemini's turns, in order, with whose they are",
          turns == [("you", "Which kettle should I buy for a small kitchen?"),
                    ("ai", "A 1-litre kettle with a cordless base."),
                    ("you", "And under 40 dollars?"),
                    ("ai", "The plain steel one at 35 dollars.")], turns)
    check("...with no menu, button, script or footer in them",
          not any(w in str(turns) for w in ("New chat", "Copy", "track", "mistakes")),
          turns)
    turns = SC.turns_of(CHATGPT)
    check("ChatGPT's turns, by its author-role attribute",
          [w for w, _ in turns] == ["you", "ai"]
          and turns[1][1] == "Day 1: the Colosseum.\nDay 2: the Vatican.", turns)
    claude = ("<div data-testid='user-message'>Hi there</div>"
              "<div class='font-claude-response x'>Hello!</div>")
    check("Claude's turns, by its test id and class",
          SC.turns_of(claude) == [("you", "Hi there"), ("ai", "Hello!")],
          SC.turns_of(claude))
    nested = ("<div data-message-author-role='user'><div data-testid='user-message'>"
              "One question</div></div>")
    check("a turn marked twice is one turn",
          SC.turns_of(nested) == [("you", "One question")], SC.turns_of(nested))
    dup = ("<user-query>Same</user-query><user-query>Same</user-query>")
    check("a turn the page repeats is given once",
          SC.turns_of(dup) == [("you", "Same")], SC.turns_of(dup))
    check("words that SAY 'User:' do not make a turn",
          SC.turns_of("<p>User: hello</p><p>Assistant: hi</p>") == [])
    check("a page with no turn markers has no turns",
          SC.turns_of("<html><body><p>Sign in to continue</p></body></html>") == [])
    check("a broken page has no turns, and does not raise",
          SC.turns_of("<div data-message-author-role='user'>half") in ([], [("you", "half")]))


def t_the_transcript_fits_and_says_what_it_left_out():
    turns = [("you", "First question")] + [
        ("ai" if i % 2 == 0 else "you", f"turn {i} " + "w" * 300) for i in range(60)]
    text, left = SC.transcript(turns, "Gemini")
    check("it fits the budget", len(text) <= SC.MAX_CHARS + 200, len(text))
    check("the first question is kept", text.startswith("You: First question"), text[:60])
    check("the newest turn is kept", "turn 59 " in text, text[-80:])
    check("it says how many were left out",
          left > 0 and f"[... {left} earlier turns left out ...]" in text, left)
    long = SC.transcript([("you", "x" * 5000)], "ChatGPT")[0]
    check("one long turn is cut and says so",
          len(long) <= SC.TURN_CHARS + 20 and long.endswith("[...]"), len(long))
    check("the AI is named by its service",
          SC.transcript([("ai", "hi")], "Claude")[0] == "Claude: hi")
    check("no turns, no text", SC.transcript([], "Gemini") == ("", 0))


def t_one_card_one_fetch_and_the_turns_in_the_answer():
    gate = FakeGate()
    url = "https://gemini.google.com/share/abc123"
    with _NoNetwork(GEMINI.encode("utf-8")) as net:
        res, intent = read_link(f"continue this gemini chat {url}", gate)
    check("'continue this gemini chat <link>' is a read", intent is not None
          and intent.f.get("url") == url, None if intent is None else intent.f)
    check("...ONE card", len(gate.calls) == 1, gate.calls)
    check("...under the page reader's own action",
          gate.calls and gate.calls[0]["action"] == RP.ACTION, gate.answers())
    page = RP.Page(url, 0)
    check("...whose text is the page reader's card with one line on top",
          gate.calls and gate.calls[0]["prompt"].endswith(RP.describe(page))
          and gate.calls[0]["prompt"].startswith(
              "This is a conversation shared from Gemini."),
          gate.calls[0]["prompt"][:120] if gate.calls else None)
    check("...ONE fetch, of that address", net.fetches == [url], net.fetches)
    reply = res.reply if res is not None else ""
    check("the answer names the address the card showed first",
          reply.startswith(f"Read from {url}"), reply[:80])
    check("...says it is a Gemini conversation and how many turns",
          "a Gemini conversation, 4 turns" in reply, reply[:160])
    check("...carries the turns",
          "You: Which kettle should I buy" in reply
          and "Gemini: The plain steel one at 35 dollars." in reply, reply)
    check("...says how to carry on, and that it is outside text",
          SC.CARRY_ON_LINE in reply, reply[-200:])
    check("...and the turn is marked as having read a page",
          res is not None and res.read == ["read_web_page"],
          None if res is None else res.read)
    kept = Q._read_link_kept("c-shared")
    check("the transcript is kept for this chat's follow-ups",
          kept is not None and "35 dollars" in kept["text"], kept)


def t_a_declined_card_fetches_nothing():
    gate = FakeGate(allowed=False, outcome="denied")
    with _NoNetwork(GEMINI.encode("utf-8")) as net:
        res, _ = read_link("https://chatgpt.com/share/abc", gate)
    check("a declined card fetched nothing", net.fetches == [], net.fetches)
    check("...and claims nothing was read",
          res is not None and "You:" not in res.reply, None if res is None else res.reply)


def t_a_page_with_no_turns_says_so_and_asks_for_a_paste():
    gate = FakeGate()
    shell = b"<html><body><nav>Sign in</nav><p>Loading...</p><script>app()</script></body></html>"
    with _NoNetwork(shell):
        res, _ = read_link("https://claude.ai/share/0a1b2c", gate)
    reply = res.reply if res is not None else ""
    check("it says the page only shows its conversation in a browser",
          SC.NO_TURNS_LINE in reply, reply)
    check("...and never passes the page's menus off as the conversation",
          "Sign in" not in reply and "Loading" not in reply, reply)
    check("...and keeps nothing", Q._read_link_kept("c-shared") is None
          or "Loading" not in Q._read_link_kept("c-shared")["text"])


def t_a_failed_fetch_says_why():
    gate = FakeGate()
    with _NoNetwork(boom=TimeoutError()):
        res, _ = read_link("https://chatgpt.com/share/abc", gate)
    check("a fetch that fails says so in the page reader's words",
          res is not None and "did not answer" in res.reply, None if res is None else res.reply)
    with _NoNetwork(b"%PDF-1.4", kind="application/pdf"):
        res, _ = read_link("https://chatgpt.com/share/abc", FakeGate())
    check("a share address that is not a page is refused like any page",
          res is not None and "not a web page" in res.reply, None if res is None else res.reply)


def t_continue_next_to_another_link_is_not_taken():
    for words in ("continue https://example.com/a",
                  "I talked to gemini yesterday https://gemini.google.com/share/abc"):
        intent = Q.match(words)
        check(f"not a read: {words!r}",
              intent is None or intent.name != "read_link", intent and intent.name)
    intent = Q.match("summarise https://example.com/kettle")
    check("an ordinary page read is unchanged",
          intent is not None and intent.name == "read_link")


def t_the_module_needs_only_the_standard_library():
    import ast
    tree = ast.parse(Path(SC.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    ours = {p.stem for p in HERE.glob("jarvis_*.py")}
    outside = names - set(sys.stdlib_module_names) - ours - {"__future__"}
    check("standard library and shipped modules only", not outside, sorted(outside))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
