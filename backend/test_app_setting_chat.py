"""Each app's own settings, changed by chat or Live (2026-12-12).

The owner asked that "every setting and tool can be adjusted through chat or
atlas live on both the phone and desktop". Some settings are kept by the app
itself, not by the PC's Atlas (the theme, the floating face, the phone's App
lock), so the PC changes nothing and names the change in X-Jarvis-Route's
`app_setting`; the app that asked applies it. This suite proves:

1. The phrases match, and words that are not one of these settings do not.
2. The answer says what changed, where, and how to undo it, and a phone
   Security loosening says the phone will ask for the fingerprint or PIN.
3. An app that does not keep the setting gets an honest refusal and NO
   directive (nothing to apply).
4. The two apps read exactly the keys and values the PC can send:
   jarvis-desktop/src/app-settings-route.js `PC_KEYS` and
   jarvis-client's AppSettingRoute.kt `PHONE_KEYS`.
"""
from __future__ import annotations

import re
from pathlib import Path

import _where  # noqa: F401

import jarvis_quick as Q
import jarvis_settings_registry as R

REPO = Path(__file__).resolve().parent.parent
passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name)


def run(said, surface):
    intent = Q.match(said)
    if intent is None or intent.name != "app_setting":
        return intent, None
    return intent, Q._run_app_setting(intent.f, None, None, surface)


# 1. The phrases.
for said, key, value in (
    ("turn off the floating face", "floating_face", False),
    ("switch to the light theme", "theme", "daylight"),
    ("turn on the progress box", "progress_box", True),
    ("turn off the app lock", "app_lock", False),
    ("set the atlas lock to atlas pin", "unlock_method", "atlas_pin"),
    ("set the atlas lock to same as this phone", "unlock_method", "phone"),
    ("set the unlock method to fingerprint only", "unlock_method", "fingerprint"),
    ("set what counts as me to an atlas pattern", "unlock_method", "atlas_pattern"),
    ("set the power button to atlas live", "assistant_call", "live_background"),
    ("set the power button to the small panel", "assistant_call", "listen"),
    ("set the assistant button to open atlas", "assistant_call", "chat"),
    ("turn off the small panel", "assistant_call", "chat"),
    ("set the atlas lock to an atlas pin", "unlock_method", "atlas_pin"),
    ("set picture in picture to the conversation", "pip", "thread"),
    # The small floating icon and its size, on both apps (2026-12-16).
    ("turn on the small floating icon", "floating_icon", True),
    ("turn off the floating icon", "floating_icon", False),
    ("make the floating face bigger", "floating_size", "bigger"),
    ("make the floating icon a bit smaller", "floating_size", "smaller"),
    ("make the floating icon small", "floating_size", "small"),
    ("set the floating icon size to extra large", "floating_size", "huge"),
    ("resize the floating face to medium", "floating_size", "medium"),
    ("make the floating atlas bigger", "floating_size", "bigger"),
    ("turn on the floating bubble", "floating_bubble", True),
    # The glass look, on both apps (2026-12-19).
    ("turn on the glass look", "glass", "on"),
    ("turn off the glass look", "glass", "off"),
    ("set the glass look to lite", "glass", "on"),
    ("set the glass look to full", "glass", "on"),
    ("set the glass effect to on", "glass", "on"),
    ("turn on frosted glass on this phone", "glass", "on"),
    ("turn the glass look off", "glass", "off"),
    ("move the tabs to the bottom", "tabs_position", "bottom"),
    ("put the tab bar at the top", "tabs_position", "top"),
    ("set the tabs position to bottom", "tabs_position", "bottom"),
    ("set the glass to liquid", "glass", "liquid"),
    ("set glass to aurora on this phone", "glass", "aurora"),
    ("set the glass to frosted", "glass", "frosted"),
    # Aurora and Liquid by name, on both apps.
    ("turn on liquid glass", "liquid_glass", "on"),
    ("turn off the liquid glass theme", "liquid_glass", "off"),
    ("make the liquid glass more transparent", "liquid_glass", "more"),
    ("turn on aurora glass", "aurora_glass", "on"),
    ("turn off aurora glass", "aurora_glass", "off"),
    ("make the aurora glass less transparent", "aurora_glass", "less"),
    # How switches move, on both apps (2026-12-20).
    ("make my switches plain", "toggle_style", "plain"),
    ("use the sparks everywhere", "toggle_style", "charge"),
    ("use liquid drop everywhere", "toggle_style", "drop"),
    ("set the switch animation to by importance", "toggle_style", "importance"),
    ("change the toggle animation to charge up", "toggle_style", "charge"),
    ("turn off switch animations", "toggle_style", "plain"),
    ("turn on the switch animation", "toggle_style", "importance"),
    ("make all my toggles liquid drop on this phone", "toggle_style", "drop"),
    ("use sparks on all my switches", "toggle_style", "charge"),
    # The one Motion setting (2026-12-21).
    ("set motion to calm", "motion", "calm"),
    ("turn off animations", "motion", "still"),
    ("turn on animations", "motion", "standard"),
    ("set animation style to liquid", "motion", "liquid"),
    ("set animation speed to full speed", "animation_speed", "full"),
    ("set the animation speed to half", "animation_speed", "half"),
    ("set animation speed to three quarters", "animation_speed", "three_quarters"),
    ("slow down the animations", "animation_speed", "slower"),
    ("speed up the animations", "animation_speed", "faster"),
    ("make the animations slower", "animation_speed", "slower"),
    ("set animation frame rate to 60", "animation_rate", "60"),
    ("set the animation frame rate to native", "animation_rate", "screen"),
    ("turn off theme colours in animations", "animation_theme_colours", False),
    ("turn off the startup animation", "startup_animation", "off"),
    ("turn off the start-up animation", "startup_animation", "off"),
    ("turn on the startup animation", "startup_animation", "ribbon"),
    ("set the startup animation to the atlas icon", "startup_animation", "ribbon"),
    ("set the startup animation colour to new colour each time", "startup_colour", "change"),
    ("set the startup color to theme color", "startup_colour", "theme"),
    ("set the startup animation speed to half speed", "startup_speed", "x050"),
    ("set the startup speed to 1.5x", "startup_speed", "x150"),
    ("set the startup animation speed to 0.3", "startup_speed", "x030"),
    ("make the startup animation slower", "startup_speed", "slower"),
    ("set the startup animation to the map book", "startup_animation", "map"),
    ("change the start up animation to his daughters", "startup_animation", "pleiades"),
    ("set startup animation to holding the sky", "startup_animation", "sky"),
    ("turn off face animations", "motion_faces", False),
    ("turn off card animations", "motion_cards", False),
    ("turn off the hourglass", "motion_hourglass", False),
    ("turn on the done animation", "motion_checkmark", True),
    ("turn off the paper plane animation", "motion_plane", False),
    ("turn off the download animation", "motion_fill", False),
    ("turn on the padlock animation", "motion_padlock", True),
    ("turn off the moon animation", "motion_moon", False),
    ("turn on tab animations", "motion_pages", True),
    # The floating "Atlas needs you" card, on both apps (2026-12-19).
    ("turn on the floating card", "needs_you_card", True),
    ("turn off the needs you card", "needs_you_card", False),
    ("turn on the mini preview on this phone", "needs_you_card", True),
    ("turn the floating preview card on", "needs_you_card", True),
    ("turn on tab dots", "tab_dots", True),
    ("turn off the dots on the tabs", "tab_dots", False),
    ("turn on simple home", "simple_home", True),
    ("turn off the simple home screen", "simple_home", False),
    ("turn on thumbs under answers", "answer_thumbs", True),
    ("turn the thumbs off", "answer_thumbs", False),
    ("turn on steps under answers", "answer_steps", True),
    ("turn off the step checklist", "answer_steps", False),
    ("turn on tokens and speed under answers", "answer_usage", True),
    ("turn off the token count", "answer_usage", False),
    ("show tokens and speed under your answers", "answer_usage", True),
    ("can you show tokens and speed under your answers", "answer_usage", True),
    ("turn off steps under my answers", "answer_steps", False),
    ("turn on the task board", "task_board", True),
    ("turn off the kanban board", "task_board", False),
    ("turn on job cards", "job_card", True),
    ("turn the progress cards off", "job_card", False),
    # The small visual extras together (2026-12-24).
    ("turn on the visual extras", "visual_extras", True),
    ("turn the visual extras off", "visual_extras", False),
    ("turn on keep reading aloud", "keep_reading", True),
    ("turn off keep reading aloud", "keep_reading", False),
):
    intent = Q.match(said)
    check(f"{said!r} is {key} {value}",
          intent is not None and intent.name == "app_setting"
          and {k: v for k, v in intent.f.items() if k != "device"}
          == {"key": key, "value": value})
for said, other in (("turn on the kitchen light", "app_setting"),
                    ("turn off web search", "app_setting"),
                    ("hide the finance menu", "app_setting"),
                    ("make the face bigger", "app_setting"),
                    ("make the text red", "app_setting"),
                    ("make the text of my note bigger", "app_setting")):
    intent = Q.match(said)
    check(f"{said!r} is not an app setting", intent is None or intent.name != other)

# 2. What the answer says and the directive it carries.
_, res = run("turn off the floating face", "hud")
check("the PC app gets the directive",
      res is not None and Q.route_fields(res).get("app_setting") == {"key": "floating_face", "value": "off"})
check("the answer says how to undo it", res is not None and "To undo it" in res.reply)
_, res = run("turn off the app lock", "phone")
check("the phone gets the directive",
      res is not None and res.app_setting == {"key": "app_lock", "value": "off"})
check("a loosening says the phone asks first",
      res is not None and "fingerprint or PIN" in res.reply)
_, res = run("switch to the light theme", "phone")
check("a named theme says it stops following the system",
      res is not None and "following the system" in res.reply)

# 3. The app that does not keep it.
_, res = run("turn off the floating face", "phone")
check("the phone is told the floating face is the PC's, with nothing to apply",
      res is not None and res.app_setting is None and "PC app" in res.reply)
_, res = run("turn on picture in picture", "hud")
check("the PC is told picture in picture is the phone's, with nothing to apply",
      res is not None and res.app_setting is None and "phone app" in res.reply)

_, res = run("make the floating face bigger", "hud")
check("a size on the PC names the floating face and how to change it back",
      res is not None and res.app_setting == {"key": "floating_size", "value": "bigger"}
      and "floating face" in res.reply and "smaller" in res.reply)
_, res = run("make the floating icon small", "phone")
check("a size on the phone names the small floating icon",
      res is not None and res.app_setting == {"key": "floating_size", "value": "small"}
      and "small floating icon" in res.reply)
_, res = run("turn on the small floating icon", "phone")
check("turning the icon on says Android asks once to draw over other apps",
      res is not None and res.app_setting == {"key": "floating_icon", "value": "on"}
      and "draw over other apps" in res.reply)
_, res = run("turn on the small floating icon", "hud")
check("the PC is told the small icon is the phone's, with nothing to apply",
      res is not None and res.app_setting is None and "phone app" in res.reply)
_, res = run("turn on the glass look", "hud")
check("glass on the PC is applied there, with the way back",
      res is not None and res.app_setting == {"key": "glass", "value": "on"}
      and "this computer" in res.reply and "off" in res.reply)
_, res = run("turn on the floating card", "hud")
check("the floating card on the PC is applied there and says it only opens cards",
      res is not None and res.app_setting == {"key": "needs_you_card", "value": "on"}
      and "only opens" in res.reply)
_, res = run("set the glass look to lite", "phone")
check("an old 'lite' on the phone means on, with the way back",
      res is not None and res.app_setting == {"key": "glass", "value": "on"}
      and "this phone" in res.reply and "off" in res.reply)


_, res = run("make my switches plain", "hud")
check("switch style on the PC is applied there, with the way back",
      res is not None and res.app_setting == {"key": "toggle_style", "value": "plain"}
      and "this computer" in res.reply and "by importance" in res.reply)
for said in ("turn off the switches", "make the switches off", "turn off my switches",
             "use the sparks"):
    intent = Q.match(said)
    check(f"{said!r} is not the switch animation",
          intent is None or intent.f.get("key") != "toggle_style")


# 4. The apps read exactly what the PC can send.
def sent(app):
    out = {}
    for s in R.APP_SETTINGS:
        if app in s.apps:
            out[s.key] = sorted(set(s.options().values())) if s.choices else ["off", "on"]
    return out


# "Undo that" after a theme (2026-12-29): the field test's fault.
class _Sched:
    def __init__(self, rec=None):
        self.rec = rec

    def last_set(self, conversation, now):
        return self.rec


def say(said, sched, now, conversation="c-undo", surface="hud"):
    return Q.run(Q.match(said), sched, now, conversation, client_surface=surface)


say("switch to the light theme", _Sched(), 1000.0)
res = say("undo that", _Sched(), 1010.0)
check("undo that after a theme change asks the app for the theme from before",
      res is not None and res.app_setting == {"key": "theme", "value": "previous"})
res = say("undo that", _Sched(), 1020.0)
check("... once only", res is not None and res.app_setting is None)
say("switch to the light theme", _Sched(), 1000.0, surface="phone")
res = say("cancel that", _Sched({"age": 500.0, "ids": ["x"], "nouns": ("reminder",)}), 1010.0)
check("a theme newer than a reminder is what 'cancel that' takes back",
      res is not None and res.app_setting == {"key": "theme", "value": "previous"})
say("make my switches plain", _Sched(), 2000.0)
res = say("undo that", _Sched(), 2010.0)
check("another app setting is answered with how to change it, and nothing else is undone",
      res is not None and res.app_setting is None and "set " in res.reply
      and "Nothing else was undone" in res.reply)
say("switch to the light theme", _Sched(), 3000.0)
res = say("undo that", _Sched(), 3000.0 + 3600.0)
check("an old theme change is not taken back", res is None or res.app_setting is None)

js = (REPO / "jarvis-desktop/src/app-settings-route.js").read_text(encoding="utf-8")
block = js[js.index("export const PC_KEYS"):js.index("});", js.index("export const PC_KEYS"))]
pc = {k: sorted(re.findall(r'"([a-z0-9_]+)"', v)) for k, v in re.findall(r"(\w+): \[([^\]]*)\]", block)}
check("the PC app reads exactly the PC's keys and values", pc == sent(R.APP_PC))

kt = (REPO / "jarvis-client/app/src/main/java/com/jarvis/client/net/AppSettingRoute.kt").read_text(encoding="utf-8")
body = kt[kt.index("val PHONE_KEYS"):kt.index(")\n\n", kt.index("val PHONE_KEYS"))]
phone = {}
for k, v in re.findall(r'"(\w+)" to (ON_OFF|listOf\([^)]*\))', body):
    phone[k] = ["off", "on"] if v == "ON_OFF" else sorted(re.findall(r'"([a-z0-9_]+)"', v))
check("the phone reads exactly the phone's keys and values", phone == sent(R.APP_PHONE))

print(f"{passed} passed, 0 skipped, {failed} failed")
raise SystemExit(1 if failed else 0)
