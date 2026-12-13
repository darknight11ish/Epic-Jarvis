"""test_briefing_quiet.py - "Less of this" on a morning briefing section
(jarvis_briefing_quiet.py, GET/POST /api/briefing/quiet).

Proves, with a temporary file and a hand-set clock:
* hiding takes 1, 7 or 30 days only, names the section, and lists it;
* the approvals section can never be hidden, even from a hand-edited file;
* a hidden section is left out of the briefing and listed under "quiet",
  and the plain text says so; with nothing hidden the briefing comes back
  untouched;
* the time running out brings a section back by itself, and "show again"
  brings it back at once - on the briefing already kept, with no rebuild;
* a damaged file hides nothing and says why;
* the route answers behind the token and leaves every other path alone.

Run: python -B backend/test_briefing_quiet.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_briefing_quiet.py", "jarvis_briefing.py")

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


TMP = tempfile.mkdtemp(prefix="briefing-quiet-")
os.environ["JARVIS_BRIEFING_QUIET_FILE"] = str(Path(TMP) / "briefing-quiet.json")
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", TMP)

import jarvis_briefing_quiet as Q  # noqa: E402

NOW = 1_800_000_000.0
DAY = 86400.0


def _sec(key, title, items=()):
    return {"key": key, "title": title, "state": "ok", "summary": f"{title} summary",
            "items": list(items)}


def _briefing():
    return {"id": "b0123456789", "heading": "Your briefing.", "source": "now",
            "sections": [_sec("news", "News feeds", ["A headline"]),
                         _sec("approvals", "Approvals", ["Card one"]),
                         _sec("clashes", "Calendar clashes", ["Two at nine"])],
            "text": "old text"}


def _render(b):
    return "\n".join(f"{s['title']}: {s['summary']}" for s in b["sections"])


def _reset():
    try:
        Q.path().unlink()
    except FileNotFoundError:
        pass


def test_hide_and_list():
    _reset()
    code, out = Q.hide("news", 7, "News feeds", now=NOW)
    check("hiding for 7 days answers ok", code == 200 and out.get("ok") is True, str(out))
    check("...and says which section and until when",
          "News feeds" in out.get("said", "") and "until" in out.get("said", ""), out.get("said"))
    rows = Q.listing(NOW)
    check("...and it is listed", [r["key"] for r in rows] == ["news"], str(rows))
    check("...until exactly 7 days later", rows and rows[0]["until"] == NOW + 7 * DAY)
    doc = json.loads(Q.path().read_text(encoding="utf-8"))
    check("the file holds the key and title only",
          doc == {"version": 1, "quiet": {"news": {"until": NOW + 7 * DAY, "title": "News feeds"}}},
          str(doc))
    for bad in (0, 2, 3, 365, -1, True, "7", None):
        code, out = Q.hide("news", bad, now=NOW)
        check(f"days={bad!r} is refused", code == 400 and out.get("ok") is False, str(out))
    for bad in ("", "News", "../x", "a" * 40, None, 5):
        code, out = Q.hide(bad, 1, now=NOW)
        check(f"key={bad!r} is refused", code == 400, str(out))


def test_approvals_are_never_hidden():
    _reset()
    code, out = Q.hide("approvals", 30, "Approvals", now=NOW)
    check("hiding the approvals is turned down", out.get("ok") is False, str(out))
    check("...with the reason", out.get("said") == Q.NEVER["approvals"], str(out))
    check("...and nothing was written", not Q.path().exists())
    Q.path().write_text(json.dumps({"version": 1, "quiet": {
        "approvals": {"until": NOW + DAY, "title": "Approvals"}}}), encoding="utf-8")
    b = Q.apply(_briefing(), NOW, _render)
    check("a hand-edited file still cannot hide the approvals",
          any(s["key"] == "approvals" for s in b["sections"]) and not b.get("quiet"), str(b))


def test_apply_leaves_out_and_lists():
    _reset()
    untouched = _briefing()
    check("with nothing hidden the briefing comes back as it was",
          Q.apply(untouched, NOW, _render) is untouched)
    Q.hide("clashes", 1, "Calendar clashes", now=NOW)
    b = Q.apply(_briefing(), NOW + 60, _render)
    keys = [s["key"] for s in b["sections"]]
    check("the hidden section is left out", keys == ["news", "approvals"], str(keys))
    check("...and listed under quiet",
          [q["key"] for q in b.get("quiet", [])] == ["clashes"], str(b.get("quiet")))
    check("...with plain words for when it comes back",
          bool(b["quiet"][0].get("until_words")), str(b.get("quiet")))
    check("the text is rebuilt without it, and says it is hidden",
          "Two at nine" not in b["text"] and "Hidden for now: Calendar clashes" in b["text"],
          b["text"])
    original = _briefing()
    Q.apply(original, NOW, _render)
    check("the briefing passed in is not changed", len(original["sections"]) == 3)


def test_time_running_out_and_show_again():
    _reset()
    Q.hide("news", 1, "News feeds", now=NOW)
    b = Q.apply(_briefing(), NOW + DAY + 1, _render)
    check("after its day the section comes back by itself",
          any(s["key"] == "news" for s in b["sections"]) and not b.get("quiet"), str(b))
    Q.hide("news", 30, "News feeds", now=NOW)
    code, out = Q.show("news", now=NOW + 5)
    check("show again answers ok and names it",
          code == 200 and out.get("ok") is True and "back in your briefing" in out.get("said", ""),
          str(out))
    check("...and the list is empty", Q.listing(NOW + 5) == [])
    code, out = Q.show("weather", now=NOW + 5)
    check("showing a section that was not hidden says so",
          out.get("ok") is True and "was not hidden" in out.get("said", ""), str(out))


def test_damaged_file_shows_everything():
    _reset()
    Q.path().write_text("{not json", encoding="utf-8")
    b = Q.apply(_briefing(), NOW, _render)
    check("a damaged file hides nothing", len(b["sections"]) == 3)
    code, out = Q.handle_get()
    check("...and the read says why", code == 200 and out.get("why") == Q.SAID_DAMAGED, str(out))
    Q.path().write_text(json.dumps({"quiet": {"news": {"until": "soon"}}}), encoding="utf-8")
    check("a row with a bad time is ignored", Q.hidden(NOW) == {})


def test_handle_post_shapes():
    _reset()
    code, out = Q.handle_post({"key": "news", "days": 7, "title": "News feeds"})
    check("POST {key, days} hides", code == 200 and out["ok"] and out["quiet"], str(out))
    code, out = Q.handle_post({"key": "news", "show": True})
    check("POST {key, show: true} shows again", code == 200 and out["quiet"] == [], str(out))
    code, out = Q.handle_post(["news"])
    check("a body that is not an object is refused", code == 400)
    code, out = Q.handle_get()
    check("GET lists the lengths offered and the never-hidden sections",
          out.get("days") == [1, 7, 30] and out.get("never") == ["approvals"], str(out))


def test_kept_briefing_reflects_show_again():
    _reset()
    try:
        import jarvis_briefing as B
    except Exception as exc:  # noqa: BLE001
        check("jarvis_briefing imports", False, type(exc).__name__)
        return
    full = _briefing()
    with B._LATEST_LOCK:
        B._LATEST["briefing"] = full
    try:
        check("nothing hidden: latest() has every section",
              len((B.latest() or {}).get("sections", [])) == 3)
        Q.hide("news", 7, "News feeds")
        got = B.latest() or {}
        check("hidden: latest() leaves it out",
              [s["key"] for s in got.get("sections", [])] == ["approvals", "clashes"],
              str(got.get("sections")))
        with B._LATEST_LOCK:
            kept = B._LATEST["briefing"]
        check("...while the kept briefing stays whole", len(kept["sections"]) == 3)
        Q.show("news")
        check("show again: it is back at once, with no new briefing",
              len((B.latest() or {}).get("sections", [])) == 3)
        code, out = B.handle_get()
        check("GET /api/briefing answers through the same view",
              code == 200 and len(out["briefing"]["sections"]) == 3)
    finally:
        B.forget()
        _reset()


class _FakeHandler:
    def __init__(self, path, body=b"{}"):
        self.path = path
        self.body = body
        self.sent = None

    def do_GET(self):
        self.sent = ("base-get", None)

    def do_POST(self):
        self.sent = ("base-post", None)

    def _send(self, code, out):
        self.sent = (code, out)


def test_install_routes():
    _reset()
    cls = type("H", (_FakeHandler,), {})
    said = Q.install(cls, origin_ok=lambda h: True, token_ok=lambda h: h.path != "/api/briefing/quiet?bad",
                     read_body=lambda h: h.body)
    check("install says what it added", "/api/briefing/quiet" in said, said)
    check("installing twice is a no-op",
          "already on" in Q.install(cls, origin_ok=lambda h: True, token_ok=lambda h: True,
                                    read_body=lambda h: b""))
    h = cls("/api/briefing")
    h.do_GET()
    check("another path goes to the old handler", h.sent == ("base-get", None))
    h = cls("/api/briefing/quiet")
    h.do_GET()
    check("GET answers the list", h.sent[0] == 200 and h.sent[1]["quiet"] == [], str(h.sent))
    h = cls("/api/briefing/quiet", json.dumps({"key": "news", "days": 1}).encode())
    h.do_POST()
    check("POST hides", h.sent[0] == 200 and h.sent[1]["ok"] is True, str(h.sent))
    h = cls("/api/briefing/quiet?bad")
    h.do_GET()
    check("no token: 401", h.sent[0] == 401, str(h.sent))
    _reset()


def main() -> int:
    for fn in (test_hide_and_list, test_approvals_are_never_hidden, test_apply_leaves_out_and_lists,
               test_time_running_out_and_show_again, test_damaged_file_shows_everything,
               test_handle_post_shapes, test_kept_briefing_reflects_show_again, test_install_routes):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
