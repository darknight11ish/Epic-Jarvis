"""Screenshots, and words read from them, never leave this PC (2026-12-27).

    python3 test_screenshot_lock.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402,F401 - the backend under test
import jarvis_egress_gate as E  # noqa: E402
import jarvis_router as R  # noqa: E402
import jarvis_screenshot_lock as L  # noqa: E402

PASSED, FAILS = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILS).append(name)
    print(("ok    " if cond else "FAIL  ") + name + (f"  ({detail})" if detail and not cond else ""))


L._reset_for_tests()
L._SEEDED = True                        # no reading log in this test
SHOT = ("Elm Street Garage\n"
        "Parking code 4417\n"
        "Your space is level three near the north stairs by the lift\n"
        "Sign in")
L.remember(SHOT)

check("six words in a row are recognised",
      L.carries("please look: your space is level three near the north stairs"))
check("a short line with a number is recognised", L.carries("what is parking code 4417 for"))
check("a short common line is not", not L.carries("how do I sign in"))
check("an everyday question is not", not L.carries("how does a heat pump work in cold weather"))
check("words inside a JSON body are found",
      L.carries(json.dumps({"messages": [{"role": "user", "content": "Parking code 4417"}]}).encode()))
check("and in a web address", L.carries("https://search.example/q?q=parking+code+4417"))
check("a screenshot file name is recognised",
      L.from_screenshot_file("Pictures/Screenshots/Screenshot_20261227-101500.png"))
check("and a Windows one", L.from_screenshot_file(r"C:\Users\a\Pictures\Screenshots\x.png"))
check("an ordinary file is not", not L.from_screenshot_file("C:/Users/a/Documents/taxes.pdf"))

# ---- the outgoing traffic check ----
d = E.check_egress("jarvis_chatbot_api", "https://api.example.com/v1/chat",
                   "what is Parking code 4417", "chatbot")
check("the outgoing check refuses it", not d.allowed and d.reason == E.SCREENSHOT, d.reason)
check("and says why in words", d.words == L.WORDS)
d = E.check_egress("jarvis_search", "https://search.example/?q=parking+code+4417", b"", "web_search")
check("a web search address with it is refused", d.reason == E.SCREENSHOT, d.reason)
d = E.check_egress("jarvis_chatbot_api", "http://127.0.0.1:11434/api/chat",
                   "Parking code 4417", "chatbot")
check("this PC's own model still gets it", d.allowed, d.reason)
d = E.check_egress("jarvis_chatbot_web", "https://chat.example.com", "Parking code 4417",
                   "chatbot_web", local_only=False, no_money_cap="jarvis_chatbot_web")
check("the website drivers' exception does not get past it", d.reason == E.SCREENSHOT, d.reason)

# ---- the main chat's router ----
got = R.choose("Parking code 4417 is wrong, why would that be and what should I try next, "
               "please explain in detail the possible causes", lanes=["jarvis-escalate"],
               owner_said_yes=True)
check("the router keeps it here, even after 'try the cloud'", got.gate == "screenshot", got.gate)
for said in ("what do my screenshots say about the flight", "explain that screenshot to me",
             "the screenshot says error 40, what does it mean"):
    check(f"\"{said}\" is private", R.is_private(said))
check("\"how do I take a screenshot\" is not", not R.is_private("how do I take a screenshot"))

# ---- Atlas Live's cloud ----
import jarvis_live_cloud as LC  # noqa: E402
import jarvis_live_cloud_tools as T  # noqa: E402

check("a Live question with screenshot words stays here",
      LC._stays_here("what is parking code 4417") != "")

asked = []


def gate(action, detail, prompt):
    asked.append(detail)
    raise AssertionError("no card may be raised for a screenshot")


relay = T.Relay(lambda url, body: None, mode="any_with_card", gate_check=gate)
for name, content, args, label in (
        ("my_files", "Pictures/Screenshots/Screenshot_1.png: some words", "{}",
         "a screenshot file in a result"),
        ("file_read", "Total 12.50", json.dumps({"path": "Screenshots/a.png"}),
         "a screenshot path in the call"),
        ("email_check", "They wrote: Parking code 4417", "{}", "screenshot words in an email"),
        ("web_search", "Elm Street Garage parking code 4417", "{}", "them in a public result")):
    got = relay._result(name, content, "0:c1", args)
    check(f"{label} never goes, and raises no card", got == T.KEPT_SCREENSHOT and not asked, got)

got = T.Relay(lambda url, body: None, mode="private_safe")._result(
    "web_search", "A heat pump moves heat from outside to inside.", "0:c2", "{}")
check("an ordinary public result still goes", got.startswith("A heat pump"), got)

# ---- the seed after a restart ----
L._reset_for_tests()


class _Entry:
    text = "Booking reference QX 7731 Saturday evening"
    extra = {"taken": 1.0}


import jarvis_reading_log as RL  # noqa: E402
import jarvis_screenshot_words as SW  # noqa: E402

real_enabled, real_log = SW.enabled, RL.get_log
SW.enabled = lambda *a, **k: True
RL.get_log = lambda *a, **k: type("Log", (), {"entries": lambda self, s: [_Entry()]})()
try:
    check("words read before a restart are recognised again",
          L.carries("booking reference QX 7731 Saturday evening"))
finally:
    SW.enabled, RL.get_log = real_enabled, real_log
    L._reset_for_tests()

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
