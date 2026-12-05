"""The GitHub watch never carries its token to another site.

    python3 backend/test_watch_redirect.py
"""
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jarvis_watch as W  # noqa: E402

FAILED = []


def check(name, cond):
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond:
        FAILED.append(name)


def follow(to):
    req = urllib.request.Request("https://api.github.com/repos/a/b",
                                 headers={"Authorization": "Bearer made-up"})
    try:
        return W._SameHostOnly().redirect_request(req, None, 301, "moved", {}, to)
    except urllib.error.HTTPError:
        return None


check("a renamed repository on api.github.com is still followed",
      follow("https://api.github.com/repositories/1") is not None)
for bad in ("https://evil.example/x", "http://api.github.com/repos/a/b",
            "https://api.github.com.evil.example/x", "https://user@evil.example/"):
    check("refused: " + bad, follow(bad) is None)
check("the opener really uses the rule",
      any(isinstance(h, W._SameHostOnly) for h in W._OPENER.handlers))
source = (Path(W.__file__)).read_text(encoding="utf-8")
check("nothing in the module opens a request around it", "urlopen(" not in source)

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
