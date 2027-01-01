"""test_close_apps.py - closing apps on the phone (jarvis_close_apps.py and its
schedule; the owner's choice of 2026-12-31).

    python3 backend/test_close_apps.py

No phone and no server: a recording gate and bus stand in, and the schedule
runs on a moved clock. Proves: off by default; adding is one card; the hard
list is refused; every close is a yes; the phone gets a job once and only for
apps still listed; a schedule is approved when set up and pauses if the list
changes.
"""
from __future__ import annotations

import sys
import tempfile
from types import SimpleNamespace

from _where import require_shipped

require_shipped("jarvis_close_apps.py", "jarvis_app_control.py")

import test_schedule_any_job as T   # a throwaway settings folder, World, check
import jarvis_close_apps as CA  # noqa: E402
import jarvis_quick as Q  # noqa: E402

S = T.S
S._prepare_ahead = T.PREPARE_AHEAD      # this suite proves approving ahead
NOW = 1_800_000_000.0
PASSED, FAILED = T.PASSED, T.FAILED
check = T.check
SPOTIFY, MAPS = "com.spotify.music", "com.google.android.apps.maps"


class Rig:
    def __init__(self, answer="approved", tier="ask"):
        self.cards, self.sent, self.answer = [], [], answer
        CA.configure(dir=tempfile.mkdtemp(prefix="jarvis-close-"), gate=self.gate,
                     tier_of=lambda a: tier, publish=lambda k, d: self.sent.append((k, d)),
                     spawn=lambda fn: fn())

    def gate(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        ok = self.answer == "approved"
        return SimpleNamespace(allowed=ok, tier="ask", outcome=self.answer)

    def setup(self, *apps):
        CA.change({"action": "on"})
        for name, package in apps or (("Spotify", SPOTIFY), ("Maps", MAPS)):
            CA.change({"action": "add", "name": name, "package": package})
        del self.cards[:]


def t_off_by_default_and_the_switch():
    r = Rig()
    check("off and empty on a fresh PC", CA.view()["on"] is False and CA.view()["apps"] == [])
    check("closing while off is refused, no card", CA.change({"action": "close"})[0] == 409
          and r.cards == [])
    code, out = CA.change({"action": "on"})
    check("on is one card", code == 200 and out["on"] and len(r.cards) == 1
          and r.cards[0][0] == CA.ACTION_SETTING)
    check("the card warns about notifications", "no notifications" in r.cards[0][2])
    check("off is at once, no card", CA.change({"action": "off"})[1]["on"] is False
          and len(r.cards) == 1)
    r = Rig(answer="denied")
    check("a no leaves it off", CA.change({"action": "on"})[0] == 409 and not CA.view()["on"])
    r = Rig(tier="auto")
    check("a config line is never a yes", CA.change({"action": "on"})[0] == 409 and r.cards == [])


def t_adding_and_the_hard_list():
    r = Rig()
    CA.change({"action": "on"})
    del r.cards[:]
    code, out = CA.change({"action": "add", "name": "Spotify", "package": SPOTIFY})
    check("adding is one card naming app and package",
          code == 200 and len(r.cards) == 1 and SPOTIFY in r.cards[0][2]
          and out["apps"] == [{"name": "Spotify", "package": SPOTIFY}], out)
    for package in ("android", "com.android.systemui", "com.android.settings",
                    "com.jarvis.client", "com.x8bit.bitwarden", "com.paypal.android.p2pmobile",
                    "moe.shizuku.privileged.api", "com.google.android.gms",
                    "com.google.android.apps.nexuslauncher",
                    "com.google.android.inputmethod.latin", "com.tailscale.ipn"):
        code, out = CA.change({"action": "add", "name": "x", "package": package})
        check(f"{package} is refused with no card", code == 400 and len(r.cards) == 1, out)
    code, out = CA.change({"action": "add", "name": ["a", "b"], "package": [SPOTIFY]})
    check("no bulk add", code == 400 and len(r.cards) == 1)
    code, out = CA.change({"action": "remove", "package": SPOTIFY})
    check("removing is at once", code == 200 and out["apps"] == [] and len(r.cards) == 1)


def t_a_close_is_a_yes_and_a_job_once():
    r = Rig()
    r.setup()
    code, out = CA.change({"action": "close"})
    check("one card for the close", code == 202 and len(r.cards) == 1
          and r.cards[0][0] == CA.ACTION_CLOSE and "Spotify" in r.cards[0][2], out)
    import jarvis_card_words as W
    action, detail, _p = r.cards[-1]
    got = W.name_the_model({"action": action, "detail": detail}, {"title": "x"})
    check("the card's title says it closes apps", "close apps on your phone" in got["title"], got)
    kind, data = r.sent[-1]
    check("the doorbell has no words", kind == "close_apps" and set(data) == {"id", "at"}, data)
    code, job = CA.change({"action": "claim", "id": data["id"]})
    check("the phone collects the listed apps",
          code == 200 and {a["package"] for a in job["apps"]} == {SPOTIFY, MAPS}, job)
    check("... only once", CA.change({"action": "claim", "id": data["id"]})[0] == 409)
    CA.change({"action": "report", "id": data["id"], "closed": ["Spotify", "Nope"],
               "failed": [{"name": "Maps", "why": "Shizuku is not running"}]})
    run = CA.view()["runs"][0]
    check("the list says what it did, and only for asked names",
          run["closed"] == ["Spotify"] and "Did not close Maps" in run["said"], run)

    r = Rig(answer="denied")
    CA._apply(lambda d: d.update(on=True, apps=[{"name": "Spotify", "package": SPOTIFY}]))
    CA.change({"action": "close"})
    check("a no sends nothing", r.sent == [])

    r = Rig()
    r.setup()
    CA.change({"action": "close", "app": "Maps"})
    data = r.sent[-1][1]
    CA.change({"action": "remove", "package": MAPS})
    check("removed since the yes: the job carries nothing for it",
          CA.change({"action": "claim", "id": data["id"]})[1]["apps"] == [])
    CA.send("all", now=NOW)
    jid = r.sent[-1][1]["id"]
    check("an uncollected job expires",
          CA.claim(jid, now=NOW + CA.JOB_SECONDS + 1)[0] == 409)
    check("... and the list says the phone did not answer",
          "did not answer" in CA.view(now=NOW + CA.JOB_SECONDS + 1)["runs"][0]["said"])


def t_the_card_is_the_limit_and_two_closes_both_arrive():
    r = Rig()
    r.setup(("Spotify", SPOTIFY))

    def add_while_waiting(action, detail, prompt):
        CA._apply(lambda d: d["apps"].append({"name": "Maps", "package": MAPS}))
        return SimpleNamespace(allowed=True, tier="ask", outcome="approved")

    CA._STATE["gate"] = add_while_waiting
    CA.change({"action": "close"})
    job = CA.change({"action": "claim", "id": r.sent[-1][1]["id"]})[1]
    check("an app added while the card waited is not closed",
          [a["package"] for a in job["apps"]] == [SPOTIFY], job)
    CA.send("Spotify", now=NOW)
    CA.send("Maps", now=NOW)
    ids = [d["id"] for _k, d in r.sent[-2:]]
    check("two closes at once both arrive",
          all(CA.claim(i, now=NOW)[0] == 200 for i in ids))
    for package in ("com.google.android.deskclock", "com.sec.android.app.clockpackage"):
        check(f"{package} is never closed", bool(CA.refused(package)))


def t_chat_words():
    r = Rig()
    r.setup()
    for said in ("close my phone apps", "close the background apps on my phone",
                 "force stop Spotify on my phone", "close apps on my phone now"):
        got = Q.match(said, NOW)
        check(f"{said!r} is a close", got is not None and got.name == "close_apps_now", got)
    for said in ("close Spotify", "close the window on my phone", "close the garage"):
        got = Q.match(said, NOW)
        check(f"{said!r} is left alone", got is None or got.name != "close_apps_now", got)
    got = Q.match("what is using my battery", NOW)
    check("battery is answered plainly", got is not None and got.name == "phone_battery", got)
    got = Q.match("close my phone apps every night at 11pm", NOW)
    check("a schedule phrase", got is not None and got.name == "reminder_set"
          and got.f.get("close_apps") == "all", got and got.f)


def t_a_schedule_is_approved_when_set_and_pauses():
    r = Rig()
    r.setup()
    w = T.World(NOW, name="close-sched")
    job = w.s.add_at("reminder", NOW + 10, "close phone apps", source="quick",
                     action={"kind": "close-apps", "apps": "all"})
    w.clock.t = NOW + 1
    check("ONE card when set up, naming the apps",
          len(w.cards) == 1 and "Spotify" in w.card()["prompt"]
          and "force-stop" in w.card()["prompt"], w.card())
    w.clock.t = NOW + 30
    w.s.tick()
    check("at its time it closes with no new card", len(w.cards) == 1
          and [k for k, _ in r.sent] == ["close_apps"], (w.cards, r.sent))

    w = T.World(NOW, name="close-changed")
    w.s.add_at("reminder", NOW + 10, "close phone apps", source="quick",
               action={"kind": "close-apps", "apps": "all"})
    CA.change({"action": "remove", "package": MAPS})
    del r.sent[:]
    w.answer = "denied"
    w.clock.t = NOW + 30
    w.s.tick()
    check("the list changed: it does not run, it asks again", r.sent == [] and len(w.cards) == 2,
          (r.sent, [c["prompt"] for c in w.cards]))
    CA.configure()


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_"):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
