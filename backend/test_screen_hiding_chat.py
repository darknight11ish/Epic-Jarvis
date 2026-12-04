"""'Hide Atlas from screen capture', asked for in chat (2026-12-03)."""
import _where  # noqa: F401

import jarvis_quick as Q

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


for said, want in (("hide atlas from screen capture", True),
                   ("turn on screen hiding", True),
                   ("turn off screen hiding", False),
                   ("stop hiding atlas from screenshots", False)):
    got = Q.match(said)
    check(said, got is not None and got.name == "screen_hiding" and got.f["on"] is want)

res = Q._run_screen_hiding({"on": False})
check("the route says what to apply", Q.route_fields(res)["screen_hiding"] is False)
check("turning off says Windows Hello", "Windows Hello" in res.reply)
other = Q.match("hide the finance menu")
check("a menu is still a menu", other is not None and other.name == "menu_visibility")

print(f"{passed} passed, 0 skipped, {failed} failed")
raise SystemExit(1 if failed else 0)
