"""test_ui_layout.py - "move the calendar card to the left side", asked in chat.

    python3 -B test_ui_layout.py

The backend never writes a layout. It understands the sentence, checks the card
against the catalogue, writes ONE pending command, rings a doorbell, lets each
app fetch and answer it, and says what the apps said. These tests prove:

  * the sentences it takes - and the ones it must leave to the rest of chat,
    "show the calendar" above all, which is a question about the owner's
    calendar and not about the layout;
  * the four protected cards are refused a hide here (the app enforces it too);
  * the card catalogue equals the desktop's own (`hud-layout.js`);
  * a command is stored with a short life, is fetched only by the device it is
    for, is answered once, and is dropped when it is old;
  * the words come from what the apps ANSWERED - a refusal is said as a
    refusal, silence is said as silence, and nothing is claimed that no app
    reported;
  * the two routes answer only with the origin and token pair, and give a
    device its own list.
"""
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_ui_layout.py")

import jarvis_ui_layout as U  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok):
    print(("ok    " if ok else "      FAIL ") + label)
    (PASSED if ok else FAILS).append(label)


HERE = Path(__file__).resolve().parent
tmp = tempfile.mkdtemp(prefix="ui-layout-")
os.environ["OPENJARVIS_CONFIG_DIR"] = tmp
RINGS = []
U.publish = lambda kind, data: RINGS.append((kind, data))
CLOCK = {"now": 1_000_000.0}
U._clock = lambda: CLOCK["now"]
U._sleep = lambda s: CLOCK.__setitem__("now", CLOCK["now"] + s)


def fresh():
    p = U.state_path()
    if p.exists():
        p.unlink()
    RINGS.clear()
    CLOCK["now"] = 1_000_000.0


# --- 1. the card catalogue is the desktop's ---------------------------------
js = (HERE.parent / "jarvis-desktop" / "src" / "hud-layout.js").read_text(encoding="utf-8")
registry = js[js.index("export const CARD_REGISTRY"):js.index("export function cardRow")]
ids = re.findall(r'^\s{4}id: "([a-z_]+)",', registry, re.M)
labels = re.findall(r'^\s{4}label: "([^"]+)",', registry, re.M)
prot = re.findall(r'^\s{4}protected: (true|false),', registry, re.M)
desk = {i: (l, p == "true") for i, l, p in zip(ids, labels, prot)}
check("the catalogue names exactly the desktop's cards", set(U.CARDS) == set(desk))
check("every label is the desktop's own",
      all(U.CARDS[i][0] == desk[i][0] for i in U.CARDS if i in desk))
check("the protected four are the desktop's protected four",
      set(U.PROTECTED) == {i for i, (_, p) in desk.items() if p})
region_js = re.search(r"export const REGIONS = Object\.freeze\(\[(.*?)\]\)", js, re.S).group(1)
check("the regions are the desktop's",
      set(U.REGIONS) == set(re.findall(r'"([a-z_]+)"', region_js)))

# --- 1b. the phone's own catalogue ------------------------------------------
kt = (Path(__file__).resolve().parent.parent / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
      / "net" / "HudLayout.kt").read_text(encoding="utf-8")
CONSTS = {"APPROVALS": "approvals", "LIVE": "live", "EMERGENCY_STOP": "emergency_stop"}
phone_cards, phone_safety = {}, set()
for line in kt.splitlines():
    m = re.match(r'\s*Card\((APPROVALS|LIVE|EMERGENCY_STOP|"([^"]+)"), "([^"]+)"', line)
    if not m or (m.group(2) or "").startswith("indicator."):
        continue
    cid = CONSTS.get(m.group(1)) or m.group(2)
    phone_cards[cid] = m.group(3)
    if "safety = true" in line:
        phone_safety.add(cid)
check("the phone catalogue names exactly HudLayout.kt's cards",
      set(U.PHONE_CARDS) == set(phone_cards) and len(phone_cards) >= 30)
check("every phone label is HudLayout.kt's own title",
      all(U.PHONE_CARDS[i][0] == phone_cards[i] for i in U.PHONE_CARDS))
check("the phone's protected cards are HudLayout.kt's safety cards",
      set(U.PHONE_PROTECTED) == phone_safety)
check("the phone's groups are HudLayout.kt's sections",
      set(U.PHONE_REGIONS) == {"hero", "body", "composer", "top_strip"}
      and all('const val %s = "%s"' % (n.upper(), n) in kt for n in U.PHONE_REGIONS))
words = [a for _, (l, al) in U.PHONE_CARDS.items() for a in (l.lower(), *al)]
check("no two phone cards share a name", len(words) == len(set(words)))

# --- 2. the sentences -------------------------------------------------------
P = U.parse
c = P("hide the calendar card")
check("hide the calendar card -> hide calendar on the desktop, and say the phone has none",
      c and c["verb"] == "hide" and c["card"] == "calendar" and c["devices"] == ["desktop"]
      and any("Your phone has no card called Calendar" in n for n in c["notes"]))
c = P("hide the approvals card")
check("a card both screens have is asked of both (approvals can never hide)",
      c["problem"] and c["devices"] == [])
c = P("hide the today card")
check("a phone-only card goes to the phone alone",
      c["devices"] == ["phone"] and c["phone_card"] == "brain.work.today" and c["card"] == ""
      and not c["problem"])
c = P("move today to the bottom")
check("the phone's own groups: top, middle, bottom, More menu",
      c["phone_region"] == "composer"
      and P("put the wiki in the middle on my phone")["phone_region"] == "body"
      and P("move coming up to the top on my phone")["phone_region"] == "hero"
      and P("move jobs to the more menu")["phone_region"] == "top_strip")
c = P("move the approvals card to the top")
check("a word both screens know is read by each (top bar / top group)",
      c["devices"] == ["desktop", "phone"] and c["region"] == "header"
      and c["phone_region"] == "hero")
c = P("move the approvals card to the left side")
check("a place only one screen has leaves the other alone, in words",
      c["devices"] == ["desktop"] and any("phone has no place" in n for n in c["notes"]))
check("the phone has no sizes: said plainly, nothing queued",
      "no card sizes" in P("make today wider")["problem"]
      and "no card sizes" in P("make the jobs card bigger on my phone")["problem"])
c = P("make the approvals card bigger")
check("a size on a card both have is the desktop's, the phone says it has none",
      c["devices"] == ["desktop"] and any("no card sizes" in n for n in c["notes"]))
check("phone cards by their other names",
      P("hide the study decks card")["phone_card"] == "brain.work.decks"
      and P("hide the watchlist card")["phone_card"] == "brain.watch.watchlist"
      and P("hide the voice settings card")["phone_card"] == "settings.voice")
c = P("Please move the calendar to the left side")
check("move X to the left side -> left_rail",
      c and c["verb"] == "move" and c["region"] == "left_rail")
check("'put ... in the middle' and 'on the right' are regions",
      P("put the second brain card in the middle")["region"] == "stage_main"
      and P("put the calendar on the right")["region"] == "right_rail")
check("'top of the middle' is not the top bar",
      P("move the calendar to the top of the middle")["region"] == "stage_top"
      and P("move the calendar to the top bar")["region"] == "header")
check("sizes", P("make the conversation wider")["size"] == "wider"
      and P("make the calendar card bigger")["size"] == "bigger"
      and P("make the calendar half width")["size"] == "half")
check("the device the owner names wins",
      P("hide the today card on my phone")["devices"] == ["phone"]
      and P("hide the budget card on the desktop")["devices"] == ["desktop"]
      and P("hide the calendar card on my phone") is None)
check("undo and redo name the LAYOUT, so 'cancel that' stays with reminders",
      P("undo that layout change")["verb"] == "undo" and P("redo that layout change")["verb"] == "redo"
      and P("undo that") is None and P("cancel that") is None and P("undo") is None)
check("'show the calendar' is a calendar question, not ours",
      P("show the calendar") is None and P("hide the calendar") is None
      and P("what's on my calendar") is None and P("show me my reminders") is None)
check("'make the approval cards shorter' is the card-brevity setting, not ours",
      P("make the approval cards shorter") is None
      and P("make the approvals taller")["verb"] == "size")
check("a thing that is not a card is not ours",
      P("hide the sandwich card") is None and P("move my meeting to the left") is None)
check("a protected card is refused a hide, in words, and may still move",
      "always stay on screen" in P("hide the voice controls card")["problem"]
      and "always stay on screen" in P("hide the emergency stop card on my phone")["problem"]
      and P("hide the approvals card")["problem"] and not P("move the approvals card to the left")["problem"])
check("a bare 'voice' asks which one", "Which one" in P("hide the voice card")["problem"])
check("a place that is not a region asks again",
      "Which one?" in P("move the calendar to the moon")["problem"])

# --- 3. the queue -----------------------------------------------------------
fresh()
row = U.submit({"verb": "move", "card": "calendar", "region": "left_rail",
                "phone_card": "brain.work.today", "phone_region": "composer",
                "devices": ["desktop", "phone"]})
check("a command is stored for the devices that can apply it today",
      row["devices"] == ["desktop", "phone"] and row["id"] == "uc-1")
check("the doorbell rang once, carrying nothing", RINGS == [("ui", {"changed": True})])
check("each device sees it in ITS OWN words",
      [c["id"] for c in U.pending_for("desktop")] == ["uc-1"]
      and U.pending_for("desktop")[0]["card"] == "calendar"
      and U.pending_for("desktop")[0]["region"] == "left_rail"
      and U.pending_for("phone")[0]["card"] == "brain.work.today"
      and U.pending_for("phone")[0]["region"] == "composer")
check("what a device fetches is only names, never free text (a saved layout's name is a checked short name)",
      set(U.pending_for("desktop")[0]) == {"id", "verb", "card", "region", "size", "layout", "name",
                                           "created", "expires"})
check("an unknown device gets nothing", U.pending_for("tv") == [])
check("answering removes it from that device's list only",
      U.answer("uc-1", "desktop", True, "ok") and U.pending_for("desktop") == []
      and [c["id"] for c in U.pending_for("phone")] == ["uc-1"])
check("a second answer, or a wrong device, is refused",
      not U.answer("uc-1", "desktop", True) and U.answer("uc-1", "phone", True)
      and not U.answer("uc-1", "tv", True) and not U.answer("uc-9", "desktop", True))
fresh()
U.submit({"verb": "hide", "card": "calendar", "devices": ["desktop"]})
CLOCK["now"] += U.LIFETIME_S + 1
check("an old command is not handed out", U.pending_for("desktop") == [])
for bad in ({"verb": "hide", "card": "approvals"}, {"verb": "move", "card": "nope", "region": "left_rail"},
            {"verb": "move", "card": "calendar", "region": "moon"},
            {"verb": "size", "card": "calendar", "size": "huge"}, {"verb": "explode"},
            {"verb": "hide", "card": "calendar", "devices": ["phone"]},
            {"verb": "hide", "phone_card": "approvals", "devices": ["phone"]},
            {"verb": "hide", "phone_card": "nope", "devices": ["phone"]},
            {"verb": "move", "phone_card": "brain.work.today", "phone_region": "left_rail",
             "devices": ["phone"]},
            {"verb": "size", "phone_card": "brain.work.today", "size": "wider",
             "devices": ["phone"]}):
    try:
        U.submit(bad)
        refused = False
    except ValueError:
        refused = True
    check(f"submit refuses {bad}", refused)
fresh()
for i in range(U.MAX_KEPT + 5):
    U.submit({"verb": "show", "card": "calendar", "devices": ["desktop"]})
check("the file keeps only the newest commands",
      len(json.loads(U.state_path().read_text())["commands"]) == U.MAX_KEPT)

# --- 4. the words come from the answers -------------------------------------
fresh()
cmd = U.submit({"verb": "move", "card": "calendar", "region": "left_rail", "devices": ["desktop"]})
check("no answer -> it says it did not hear back, and claims nothing",
      "did not answer yet" in U.words_for(U.get(cmd["id"])) and "Done" not in U.words_for(U.get(cmd["id"])))
U.answer(cmd["id"], "desktop", True, "")
w = U.words_for(U.get(cmd["id"]))
check("an applied command is said as done, with how to take it back",
      w.startswith("Done - I've moved Calendar to the left side on your desktop")
      and "undo that layout change" in w)
fresh()
cmd = U.submit({"verb": "hide", "card": "calendar", "devices": ["desktop"]})
U.answer(cmd["id"], "desktop", False, "that card is not on this screen")
w = U.words_for(U.get(cmd["id"]))
check("a refusal is said as a refusal, in the app's words",
      w == "Your desktop said no: that card is not on this screen" and "Done" not in w)

# --- 5. the chat path -------------------------------------------------------
fresh()
check("a sentence that is not about the layout is left alone", U.handle("what's the weather") is None)
check("a protected hide is answered without queuing anything",
      "always stay on screen" in U.handle("hide the approvals card")
      and not U.state_path().exists())
U.APPLIERS["phone"] = False
out = U.handle("hide the today card on my phone")
U.APPLIERS["phone"] = True
check("a screen with no applier is told so, and nothing is queued",
      "phone screen comes in a later update" in out and not U.state_path().exists())
out = U.handle("move the calendar card to the left side", wait=2)
check("no app answered: chat says so and does not claim it moved",
      "did not answer yet" in out and "Done" not in out
      and "Your phone has no card called Calendar" in out)
fresh()
out = U.handle("move today to the bottom on my phone", wait=1)
check("a phone request is queued for the phone alone, in its words",
      "did not answer yet" in out and [c["card"] for c in U.pending_for("phone")]
      == ["brain.work.today"] and U.pending_for("desktop") == [])
out = U.handle("make today wider")
check("a size on the phone is answered, not queued",
      "no card sizes" in out and "uc-" not in out)
fresh()
real_sleep = U._sleep


def answering_sleep(s):
    for c in U.pending_for("desktop"):
        U.answer(c["id"], "desktop", True, "")
    real_sleep(s)


U._sleep = answering_sleep
out = U.handle("make the conversation wider", wait=3)
U._sleep = real_sleep
check("when the desktop answers, chat says it was done",
      out.startswith("Done - I've made Conversation wider on your desktop"))

# --- 5b. the quick path (no model) ------------------------------------------
import jarvis_quick as Q  # noqa: E402

fresh()
names = {t: getattr(Q.match(t, CLOCK["now"]), "name", None) for t in (
    "move the calendar card to the left side", "undo that layout change",
    "hide the voice controls card", "show the calendar", "cancel that",
    "what is on my calendar today")}
check("the quick path takes the layout sentences",
      names["move the calendar card to the left side"] == "ui_layout"
      and names["undo that layout change"] == "ui_layout"
      and names["hide the voice controls card"] == "ui_layout")
check("'show the calendar' and 'cancel that' keep their old meanings",
      names["show the calendar"] != "ui_layout" and names["cancel that"] == "undo"
      and names["what is on my calendar today"] != "ui_layout")
res = Q._run_ui_layout(Q.Intent("ui_layout", {"words": "hide the voice controls card"}))
check("the runner says the refusal and writes nothing",
      "always stay on screen" in res.reply and not U.state_path().exists())
check("a layout change is NOT read-only, so it cannot be 'cancelled that' as a reminder",
      "ui_layout" not in Q.READ_ONLY_INTENTS)

# --- 6. the routes ----------------------------------------------------------


class Handler:
    def do_GET(self):
        return ("other-get", self.path)

    def do_POST(self):
        return ("other-post", self.path)


def make(path, body=None, ok=True):
    h = Handler()
    h.path = path
    h.sent = {}
    h.wfile = io.BytesIO()
    h.send_response = lambda code: h.sent.__setitem__("code", code)
    h.send_header = lambda *a: None
    h.end_headers = lambda: None
    h._body = body
    return h


allow = {"ok": True}
msg = U.install(Handler, origin_ok=lambda h: allow["ok"], token_ok=lambda h: allow["ok"],
                read_body=lambda h: h._body)
check("install says what it armed", "chat can rearrange the screens" in msg)
U.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: True, read_body=lambda h: {})
fresh()
U.submit({"verb": "hide", "card": "calendar", "devices": ["desktop"]})
h = make("/api/ui/commands?device=desktop")
Handler.do_GET(h)
got = json.loads(h.wfile.getvalue())
check("GET gives a device its own list", h.sent["code"] == 200 and len(got["commands"]) == 1)
h = make("/api/ui/commands?device=tv")
Handler.do_GET(h)
check("an unknown device is a 400", h.sent["code"] == 400)
h = make("/api/ui/result")
check("other routes still reach the old handler", Handler.do_GET(h) == ("other-get", "/api/ui/result"))
h = make("/api/ui/commands/result", {"id": "uc-1", "device": "desktop", "ok": True, "said": "done"})
Handler.do_POST(h)
check("POST records the answer", json.loads(h.wfile.getvalue()) == {"ok": True}
      and U.get("uc-1")["results"]["desktop"]["ok"] is True)
allow["ok"] = False
h = make("/api/ui/commands?device=desktop")
Handler.do_GET(h)
h2 = make("/api/ui/commands/result", {"id": "uc-1", "device": "desktop", "ok": True})
Handler.do_POST(h2)
check("without the origin and token pair both routes say 403", h.sent["code"] == 403 and h2.sent["code"] == 403)

# --- 7. whole layouts by chat, and the panels chat cannot move (2026-12-08) --
P = U.parse
check("the layout list is the contract's own five",
      list(U.LAYOUTS) == [p_["id"] for p_ in json.loads(
          (HERE.parent / "contract" / "hud-presets.json").read_text(encoding="utf-8"))["presets"]])
check("the layout names are the ones the menu draws",
      all(f'name: "{n}"' in (HERE.parent / "jarvis-desktop" / "src" / "hud-presets.js")
          .read_text(encoding="utf-8") for n, _ in U.LAYOUTS.values()))
for sentence, want in (("switch to the Simple layout", "simple"), ("use the studio layout", "studio"),
                       ("go back to Just Talk", "cockpit"), ("switch to custom grid layout", "studio"),
                       ("Load my face only layout", "ambient"), ("use the one box layout", "onebox")):
    got = P(sentence)
    check(f"'{sentence}' is a layout switch to {want}, desktop only",
          got is not None and got["verb"] == "layout" and got["layout"] == want
          and got["devices"] == ["desktop"] and not got["problem"])
check("a layout the owner does not have is left to the rest of chat",
      P("switch to the dark layout") is None and P("use the web layout") is None)
check("the phone is told it has no whole layouts, and nothing is queued",
      "no whole layouts" in P("use the simple layout on my phone")["problem"]
      or "not whole layouts" in P("use the simple layout on my phone")["problem"])
fresh()
row = U.submit(P("switch to the Simple layout"))
check("a layout command is stored with its layout id and read by the desktop only",
      row["layout"] == "simple" and U.pending_for("desktop")[0]["layout"] == "simple"
      and U.pending_for("phone") == [])
for bad in ({"verb": "layout", "layout": "neon", "devices": ["desktop"]},
            {"verb": "layout", "layout": "simple", "devices": ["phone"]}):
    try:
        U.submit(bad)
        refused = False
    except ValueError:
        refused = True
    check(f"submit refuses {bad['layout']} on {bad['devices'][0]}", refused)
fresh()
real_sleep = U._sleep
U._sleep = answering_sleep
out = U.handle("switch to the Simple layout", wait=3)
U._sleep = real_sleep
check("chat says the layout was switched only after the desktop answered",
      out.startswith("Done - I've switched to the Simple layout on your desktop")
      and "undo that layout change" in out)
fresh()
out = U.handle("hide the today card on my desktop")
check("a fixed panel is said to be fixed, not 'no card called Today' (field test D2)",
      "fixed panel" in out and "Simple layout" in out and "no card called" not in out
      and U.pending_for("desktop") == [])
out = U.handle("hide the Today card", wait=1)
check("Today on both screens: the phone acts, the desktop is told why not",
      "fixed panel" in out and [c["card"] for c in U.pending_for("phone")] == ["brain.work.today"]
      and U.pending_for("desktop") == [])
out = U.handle("move the coming up card to the left")
check("a move of a fixed panel says it is fixed", "fixed panel" in out)
w = U.words_for({"verb": "hide", "card": "x", "devices": ["phone"],
                 "results": {"phone": {"ok": True, "said": ""}}})
check("a phone-only hide names the phone in the done line and the undo line (2026-12-10)",
      "on your phone" in w and w.endswith("to put it back on your phone."))
w = U.words_for({"verb": "undo", "devices": ["desktop", "phone"],
                 "results": {"phone": {"ok": True, "said": ""},
                             "desktop": {"ok": False, "said": "I have no layout change of mine to take back."}}})
check("an undo the desktop had nothing for is not 'said no', and offers redo",
      "said no" not in w and "stayed as it is" in w and "redo that layout change" in w
      and "to put it back" not in w)
check("'show the calendar' still belongs to the calendar", P("show the calendar") is None)

# --- saved layouts by name (2026-12-12) ----------------------------------------
c = P("save this layout as my morning layout")
check("save this layout as morning -> save, desktop only, a tidy name",
      c and c["verb"] == "save" and c["name"] == "Morning" and c["devices"] == ["desktop"])
c = P("use my evening layout")
check("use my evening layout -> the desktop's own saved layout, by name",
      c and c["verb"] == "layout" and c["layout"] == "" and c["name"] == "Evening")
check("the three hint names work without 'my'", P("switch to the focus layout")["name"] == "Focus")
check("any other name needs 'my' (the dark layout is still not ours)",
      P("switch to the dark layout") is None and P("switch to my dark layout")["name"] == "Dark")
check("a built-in name cannot be saved over, said plainly",
      "built-in" in P("save this layout as simple")["problem"])
check("the phone has no saved layouts, said plainly",
      "not saved layouts" in P("save this layout as morning on my phone")["problem"])
check("'save the file as morning' is not a layout sentence", P("save the file as morning") is None)
fresh()
row = U.submit({"verb": "save", "name": "Morning", "devices": ["desktop"]})
check("a save is queued with its name for the desktop alone",
      row["name"] == "Morning" and [c["name"] for c in U.pending_for("desktop")] == ["Morning"])
for bad in ({"verb": "save", "name": "", "devices": ["desktop"]},
            {"verb": "save", "name": "<b>x</b>", "devices": ["desktop"]},
            {"verb": "save", "name": "Simple", "devices": ["desktop"]},
            {"verb": "layout", "name": "Morning", "devices": ["phone"]}):
    try:
        U.submit(bad)
        check(f"refused: {bad}", False)
    except ValueError:
        check(f"refused: {bad}", True)
w = U.words_for({"verb": "save", "name": "Morning", "devices": ["desktop"],
                 "results": {"desktop": {"ok": True, "said": ""}}})
check("the done line names the saved layout", "saved this layout as Morning on your desktop" in w)
w = U.words_for({"verb": "layout", "layout": "", "name": "Morning", "devices": ["desktop"],
                 "results": {"desktop": {"ok": False, "said": "You have no saved layout called Morning."}}})
check("a name the desktop has not saved is the desktop's own words", "no saved layout called Morning" in w)
js = (HERE.parent / "jarvis-desktop" / "src" / "hud-chat-layout.js").read_text(encoding="utf-8")
check("the desktop's verbs are the backend's",
      re.search(r"CHAT_VERBS = Object\.freeze\(\[([^\]]*)\]", js).group(1).replace('"', "").replace(" ", "")
      == ",".join(U.VERBS))

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
