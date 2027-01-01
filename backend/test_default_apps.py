"""Default apps and directions (jarvis_default_apps.py).

    python3 test_default_apps.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: E402,F401
import jarvis_default_apps as DA  # noqa: E402

os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()

FAILED = []


def check(name, cond, extra=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {extra}"))
    if not cond:
        FAILED.append(name)


def registry(table):
    return lambda key, value, root="HKCU": table.get((key, value), "")


def test_trips():
    t = DA.parse_trip("open up my default maps app and take me to Riverside Library "
                      "and then to Oak Station")
    check("two stops, original case",
          t and t.stops == ("Riverside Library", "Oak Station"), t)
    url = DA.maps_url(t)
    check("destination is the last, the first is a waypoint",
          "&destination=Oak%20Station" in url and url.endswith("&waypoints=Riverside%20Library"),
          url)
    t = DA.parse_trip("Take me to A Street, then B Road, then C Lane by bike using Waze")
    check("three stops, bike, named app",
          t and t.stops == ("A Street", "B Road", "C Lane") and t.mode == "bicycling"
          and t.app == "waze", t)
    check("waypoints joined with an encoded pipe",
          "waypoints=A%20Street%7CB%20Road" in DA.maps_url(t))
    t = DA.parse_trip("walking directions to the old mill")
    check("walking, one stop", t and t.mode == "walking" and t.stops == ("the old mill",), t)
    check("'& ?' cannot break out of the link",
          "%26x%3D1" in DA.maps_url(DA.parse_trip("navigate to Smith&x=1")))
    for words in ("take me to bed", "get me to sleep", "take me to settings",
                  "navigate to the brain", "walk me through making bread",
                  "what is the way to Oak Station", "navigate to github.com",
                  "navigate to the shop website and click Buy", "give me directions to make bread",
                  "take me to the next page"):
        check(f"not a trip: {words}", DA.parse_trip(words) is None, DA.parse_trip(words))
    t = DA.parse_trip("take me to that place and then to Oak Station")
    check("a pointing word is asked about, not guessed", t and t.problem == DA.SAY_PLACES, t)
    t = DA.parse_trip("directions to " + " then ".join(f"p{i}" for i in range(11)))
    check("too many stops are refused", t and "10 at most" in t.problem, t)


def test_sentences():
    cases = {
        "use Waze for driving": {"do": "use", "category": "maps", "app": "Waze"},
        "always use VLC for music": {"do": "use", "category": "music", "app": "VLC"},
        "use my default maps app again": {"do": "forget_exception", "category": "maps"},
        "what are my default apps?": {"do": "show"},
        "keep a list of my default apps": {"do": "keep"},
        "refresh my default apps list": {"do": "refresh"},
        "delete my default apps list": {"do": "delete"},
        "ask Windows each time": None,
        "ask Windows for my default apps each time": {"do": "ask"},
        "open my browser": {"do": "open", "category": "browser"},
        "open my default calendar": {"do": "open", "category": "calendar"},
        "open maps": {"do": "open", "category": "maps"},
        "open my calendar": None,
        "open music": None,
        "use the local model for email": None,
        "use a fork for music": None,
    }
    for said, want in cases.items():
        check(f"sentence: {said}", DA.parse(said) == want, DA.parse(said))


def test_store_and_card():
    read = registry({
        (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
         "ProgId"): "SomeHTML",
        (r"SomeHTML\shell\open\command", ""): '"C:\\x\\firefox.exe" "%1"',
    })
    check("the system's browser is read by name",
          DA.system_defaults(read) == {"browser": "Firefox"}, DA.system_defaults(read))
    check("ask is the shipped default", DA.load()["mode"] == DA.ASK)
    check("asking keeps nothing", DA.refresh(read)["ok"] is False and not DA.load()["list"])

    class V:
        def __init__(self, outcome):
            self.allowed, self.outcome, self.tier = outcome == "approved", outcome, "ask"

    out = DA.start_keeping(lambda d, p: V("denied"), read)
    check("no yes, no list", not out["ok"] and DA.load()["mode"] == DA.ASK
          and not DA.load()["list"], out)
    out = DA.start_keeping(lambda d, p: V("approved"), read)
    check("one yes keeps the list",
          out["ok"] and DA.load() ["list"] == {"browser": "Firefox"}, out)
    check("the kept one is used", DA.app_for("browser", registry({})) == ("Firefox", "list"))
    DA.set_exception("browser", "Brave")
    check("an exception wins", DA.app_for("browser", read) == ("Brave", "yours"))
    DA.delete_list()
    doc = DA.load()
    check("delete empties the list and stops keeping one",
          doc["mode"] == DA.ASK and not doc["list"] and doc["exceptions"], doc)
    check("forgetting the exception", DA.clear_exception("browser"))
    code, out = DA.handle_post({"do": "nonsense"})
    check("an unknown change is refused", code == 400, out)
    code, out = DA.handle_get()
    check("the view lists every category",
          code == 200 and [c["id"] for c in out["categories"]] == list(DA.CATEGORIES))


def test_fast_path():
    import jarvis_quick as Q
    said = "open up my default maps app and take me to Riverside Library and then to Oak Station"
    pc = Q.answer(said, client_surface="hud", private=False)
    check("PC opens one maps link",
          pc and pc.open_app_kind == "maps" and pc.open_app.startswith(DA.MAPS_PREFIX), pc)
    route = Q.route_fields(pc)
    check("the PC's route is the one Rust already reads",
          route["quick"] == "open_app" and route["open_app_built"] is True
          and "default_apps" not in route, route)
    phone = Q.answer(said, client_surface="phone")
    route = Q.route_fields(phone)
    check("the phone gets the stops and nothing opens on the PC",
          route.get("default_apps", {}).get("stops") == ["Riverside Library", "Oak Station"]
          and "open_app" not in route, route)
    got = Q.match("take me to web search")
    check("an Atlas section stays Atlas's", got is None or got.name != "trip", got)
    got = Q.match("open Notion")
    check("open <program> is unchanged", got and got.name == "open_app", got)


if __name__ == "__main__":
    for fn in [v for k, v in dict(globals()).items() if k.startswith("test_")]:
        fn()
    print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
    raise SystemExit(1 if FAILED else 0)
