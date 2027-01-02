"""A card raised before the answer starts is shown as waiting, and only a real
request raises one (plan batch 8, bug 6).

"Help me reply to this email" put up a card to switch the email tool on before
anything had been sent to the app: the chat showed nothing, and the phone gave
up. "Why do the lights flicker" did the same for the home tool.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"
import _base  # noqa: E402
_base.put_on_path(_base.folder("jarvis_models.py"))
import jarvis_agent as AG  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_web_tasks as WT  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + (f"\n        {detail}" if detail and not cond else ""))


class No:
    allowed = False
    outcome = "denied"


def t_the_card_says_it_is_waiting():
    sent, seen_at_card = [], []

    def gate(action, detail, prompt):
        if action != AF.ENABLE_TOOL_ACTION:
            return No()
        for _ in range(100):                       # the owner has not answered
            if any(b"jarvis-status approval" in s for s in sent):
                break
            time.sleep(0.02)
        seen_at_card.append(b"".join(sent))
        return No()

    def no_model(*a, **k):
        raise OSError("no model in this test")

    saved = AF.lockdown_on, AF._app_can_switch
    AF.lockdown_on, AF._app_can_switch = (lambda: False), (lambda t: True)
    try:
        msg = {"role": "user", "content": "check my email"}
        try:
            AG.run_local_turn([msg], "qwen3.5:9b", ollama_url="http://127.0.0.1:9",
                              stream_out=sent.append, gate_check=gate, enabled_tools={"calculator"},
                              request={"messages": [dict(msg, provenance="typed")],
                                       "conversation_id": "t-waiting-card"},
                              post=no_model, open_stream=no_model, status_delay=0.05,
                              keepalive_seconds=0.2)
        except OSError:
            pass                     # the card comes first; no model is needed
    finally:
        AF.lockdown_on, AF._app_can_switch = saved
    check("the card was raised", len(seen_at_card) == 1, seen_at_card)
    if seen_at_card:
        check("the app had been told it is waiting while the card was up",
              b"jarvis-status approval" in seen_at_card[0], seen_at_card[0][:200])
    check("and was told how the card ended",
          b"jarvis-status denied" in b"".join(sent), b"".join(sent)[:300])


def t_only_a_real_request_raises_a_card():
    for said in ("help me reply to this email", "help me write a reply to this email",
                 "why do the lights flicker when the fridge comes on",
                 "how do I reply to an email politely?"):
        got = WT.tools_for_task(said, strict=True)
        check(f"no card for: {said}", got == [], got)
    for said, tool in (("reply to Sam's email and say yes", "send_email"),
                       ("can you send an email to Sam", "send_email"),
                       ("check my email", "email_check"),
                       ("are the lights on?", "home_read"),
                       ("what is the thermostat set to?", "home_read"),
                       ("why are the lights still on?", "home_read"),
                       ("why don't you send Sam an email saying I'm running late?", "send_email"),
                       ("help me reply to Dana's email and send it", "send_email"),
                       ("how much is 12 times 9", "calculator")):
        got = WT.tools_for_task(said, strict=True)
        check(f"still asks: {said}", tool in got, got)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception as exc:
                check(name, False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
