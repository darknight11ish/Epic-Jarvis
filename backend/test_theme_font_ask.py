"""\"Change the theme\" and \"change the font\" get real answers, 2027-01-02.

    python3 test_theme_font_ask.py

"change the theme" was answered with a line about Obsidian (never built), and
"change the font" said neither app has a choice of font, which is not true.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py")
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"   got: {detail}" if detail and not cond else ""))


def said(text):
    i = Q.match(text)
    return (i, None) if i is None else (i, Q.run(i, None, 1_800_000_000.0).reply)


for text in ("change the theme", "change theme", "can you change the theme?",
             "I want a different theme", "change the colour theme", "switch themes"):
    i, reply = said(text)
    check(f"{text!r} lists the three themes",
          i is not None and i.name == "theme_ask"
          and all(w in reply for w in ("Reactor", "Daylight", "High contrast")), reply or i)

for text in ("change the font", "use a different font"):
    i, reply = said(text)
    check(f"{text!r} lists the three fonts",
          i is not None and all(w in (reply or "") for w in ("Atlas", "System", "Easy to read")), reply or i)

for text, value in (("change the font to system", "system"),
                    ("change the font to easy to read", "easy"),
                    ("switch the font to atlas", "atlas")):
    i = Q.match(text)
    check(f"{text!r} sets it", i is not None and i.name == "app_setting"
          and i.f == {"key": "text_font", "value": value}, i)

for text, name in (("change the theme on my phone", "theme_ask"),
                   ("change the font to easy to read on my phone", "font_ask")):
    i, reply = said(text)
    check(f"{text!r} says to do it on the phone",
          i is not None and i.name == name and "on your phone" in reply, reply or i)

for text, key, value in (("use the daylight theme", "theme", "daylight"),
                         ("switch to dark mode", "theme", "reactor")):
    i = Q.match(text)
    check(f"{text!r} still sets it", i is not None and i.name == "app_setting"
          and i.f == {"key": key, "value": value}, i)

for text in ("change the theme of my story to horror", "what is the theme of Hamlet?",
             "change the theme of the party"):
    i = Q.match(text)
    check(f"{text!r} is not about the app", i is None or i.name != "theme_ask", i)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
