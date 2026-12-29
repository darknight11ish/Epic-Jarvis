"""Every route in the published base reaches an updated PC.

A patched live install gets a route only from a backend patch or from
tools/repair_live_backend_gaps.py. Three routes had neither, so both apps said
"your PC is older" straight after a full update (field test, 2026-12-28).

Run: python -B backend/test_routes_delivered.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

#: Routes the owner's own backend had before any patch. Never add a NEW route
#: here: give it a patch or a repair.
ORIGINAL = {
    "/api/approve", "/api/content-risk", "/api/deny", "/api/events", "/api/graph",
    "/api/pending", "/api/shutdown", "/api/status", "/api/tags", "/api/version",
    "/api/voice/say", "/api/voice/status", "/api/voice/utterance", "/api/watch",
    "/api/watch/report",
}


def routes(text):
    return set(re.findall(r"""["'](/api/[a-z0-9_/\-]+)["']""", text))


def main():
    base = routes((ROOT / "jarvis-backend" / "jarvis_hud.py").read_text(encoding="utf-8"))
    carriers = sorted((ROOT / "backend").glob("*.patch"))
    carriers.append(ROOT / "tools" / "repair_live_backend_gaps.py")
    carried = set()
    for path in carriers:
        carried |= routes(path.read_text(encoding="utf-8"))
    lost = sorted(base - carried - ORIGINAL)
    ok = bool(base) and not lost
    print(("ok    " if ok else "FAIL  ") + "every base route has a patch or a repair"
          + ("" if ok else f": {lost}"))
    print(f"{int(ok)} passed, {int(not ok)} failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
