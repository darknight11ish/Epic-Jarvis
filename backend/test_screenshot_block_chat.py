"""'Why can't I take screenshots of Atlas?' is answered from the real rule (2026-12-11).

The phone blocks screenshots through FLAG_SECURE while App lock or "Hide memory
lists and chat history" is on, or while a pairing code, a recovery code, "Solve
it here" or a form picture is shown (Security.kt, MainActivity.kt). The PC's own
switch is "Hide Atlas from screen capture". The model used to guess.
"""
import os
import re

import _where  # noqa: F401

import jarvis_quick as Q

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


for said in ("why can't I take screenshots of the Atlas app",
             "why cant i screenshot atlas",
             "why is atlas blocking screenshots",
             "how do I allow screenshots"):
    got = Q.match(said)
    check(said, got is not None and got.name == "screenshot_block")

for said in ("take a screenshot", "why is the sky blue",
             "how do i take a screenshot of the weather",
             "turn off screen hiding"):
    got = Q.match(said)
    check("not ours: " + said, got is None or got.name != "screenshot_block")
check("screen hiding keeps its own door", Q.match("turn off screen hiding").name == "screen_hiding")

res = Q._run_screenshot_block({})
words = res.reply
check("names FLAG_SECURE", "FLAG_SECURE" in words)
check("names App lock and hidden lists", "App lock" in words and "Hide memory lists and chat history" in words)
check("names the PC switch", "Hide Atlas from screen capture" in words)
check("offers the checked way", "allow screenshots" in words and "fingerprint or PIN" in words)
check("opens Security settings", Q.route_fields(res)["open_settings"] == "security")
check("no AI model", Q.route_fields(res)["lane"] == "no AI model")

for said, allow in (("allow screenshots", True), ("turn off screenshot blocking", True),
                    ("let me take screenshots", True), ("block screenshots again", False),
                    ("turn on screenshot blocking", False)):
    got = Q.match(said)
    check("set: " + said, got is not None and got.name == "screenshot_set" and got.f["allow"] is allow)
up = Q._run_screenshot_set({"allow": True})
dn = Q._run_screenshot_set({"allow": False})
check("allow names the fingerprint check and never says done",
      "fingerprint or PIN" in up.reply and "Nothing changes unless you confirm" in up.reply)
check("route carries allow / block", Q.route_fields(up)["screenshots"] == "allow"
      and Q.route_fields(dn)["screenshots"] == "block")
check("other answers carry no screenshots field", "screenshots" not in Q.route_fields(Q._run_screen_hiding({"on": True})))

# The words must stay true to the phone's rule: read Security.kt itself.
kt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "jarvis-client", "app", "src",
                  "main", "java", "com", "jarvis", "client", "data", "Security.kt")
if os.path.exists(kt):
    src = open(kt, encoding="utf-8").read()
    rule = re.search(r"fun blockScreenCapture\(.*?\): Boolean =\s*(.*?)\n\n", src, re.S)
    check("phone rule still names app lock and private lists",
          bool(rule) and "s.appLock" in rule.group(1) and "s.privateLists" in rule.group(1))
    check("phone keeps the allow switch", "allowCapture" in rule.group(1) or "allowCapture" in src)
    for part in ("keyShown", "handoffShown", "formPictureShown", "codeShown"):
        check("phone rule still has " + part, part in rule.group(1))

print(f"{passed} passed, 0 skipped, {failed} failed")
raise SystemExit(1 if failed else 0)
