"""test_live_voice_tools.py - the tools Atlas Live should answer by voice are
reachable from a spoken sentence, and the ones that change something still
wait for a tap.

WHY (2026-12-13, the owner's ask): "test what tools should work in atlas live
controllable through voice. Not every tool in atlas should necessarily work in
atlas voice but I want all of them looked and ones tested that should be".
Every one of the 99 tools was reviewed; this suite pins the ones judged right
for voice.

A Live turn reaches a tool by one of two doors, and this suite drives both
with no model, no network and no live config:

  1. the quick grammar (`jarvis_quick.match`), which answers a short command
     before any model runs - Live turns go through it too;
  2. the tool offer (`_new_offer`/`_fill_offer` at `live_tool_limit()`), the
     short list of tools the model is SHOWN. A tool not in that list cannot be
     called, so a spoken sentence the hints miss is a request the model can
     only answer with "I can't".

THE MEASURED FAILURES this suite pins, all from spoken phrasings (speech to
text writes numbers and web addresses as words):

  * 16 of 85 spoken requests were shown no fitting tool. "What's eighteen
    times four point five plus twelve?" offered no calculator; "Send a message
    to mom saying happy birthday" offered no texting tool; "Don't ever touch my
    taxes folder" offered no way to protect it. 10 are fixed in the hint
    table; the other 6 are answered by the quick grammar before the model.
  * The quick grammar heard three sentences wrong: "Add to my Logseq journal:
    ..." got the connect-an-account answer, "Start a new project called garden
    redesign" opened an app called "new project", and "read me the page at
    seattletimes dot com" was told to say an address starting with http://.
  * "Turn on hands-free mode" answered "the approval gate: TypeError" from
    every door (Settings switch, chat, Live, quick grammar), because the
    default gate was the jarvis_gate MODULE, not its check(). The older tests
    passed their own gate, so none of them saw it.

    python3 test_live_voice_tools.py
"""
import atexit
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.append(str(HERE.parent / "jarvis-backend"))

# An empty config folder of this suite's own, made before any product module
# is imported (the same reason test_agent.py gives): nothing here may read or
# write the owner's real settings, timers or cards.
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-live-voice-cfg-")
_SAVED_CONFIG_DIR = os.environ.get("OPENJARVIS_CONFIG_DIR")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name


def _restore_config_dir():
    if _SAVED_CONFIG_DIR is None:
        os.environ.pop("OPENJARVIS_CONFIG_DIR", None)
    else:
        os.environ["OPENJARVIS_CONFIG_DIR"] = _SAVED_CONFIG_DIR
    _CFG.cleanup()


atexit.register(_restore_config_dir)

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_live as L  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import _ollama_wire as W  # noqa: E402

try:
    import jarvis_model_knowledge as _model_knowledge
    _model_knowledge.prompt_line = lambda: ""
except Exception:                       # noqa: BLE001 - optional module
    pass
AG._manner_now = lambda *a, **k: None
AG.setup_state_note = lambda: None
AG._record_chain = lambda *a, **k: None
AG._publish_step = lambda *a, **k: None

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


# --------------------------------------------------------------------------
#   The spoken table. Each row: the sentence as speech to text writes it, and
#   the tools that may rightly answer it. A row passes when the quick grammar
#   claims it with one of `quick`, or the Live offer shows one of `tools`.
# --------------------------------------------------------------------------

SPOKEN = (
    # sentence, tools the model may be shown, quick-grammar intents
    # 2026-12-13, the Live end-to-end run of every voice tool (the owner's
    # "directly test any tool that can or should be used with atlas live"):
    # each of these was shown the wrong tool, or none, before that day.
    ("What timers do I have?", ("coming_up",), ()),
    ("How does hands-free mode work?", ("feature_guide",), ()),
    ("What are you made of right now?", ("self_portrait",), ()),
    ("Read me that old chat.", ("conversation_open",), ()),
    ("Add bought new tires to today's note.", ("append_obsidian_daily",), ()),
    ("Add buy soil to the garden redesign project.", ("work_item_add",), ()),
    ("Make your voice faster.", ("change_setting",), ("voice_speed",)),
    ("Turn my goals into project plans.", ("project_seed_plan",), ()),
    ("Let Atlas open Spotify on my phone.", ("phone_apps",), ()),
    ("What's eighteen times four point five plus twelve?", ("calculator",), ()),
    ("What is fifteen percent of eighty four dollars?", ("calculator",), ()),
    ("What do you remember about my sister?", ("memory_search",), ()),
    ("Do you know what car I drive?", ("memory_search",), ()),
    ("Search the web for the Seahawks score last night.", ("web_search",), ()),
    ("Look up when the Apple store in Bellevue closes today.", ("web_search",), ()),
    ("Set a timer for twelve minutes.", ("set_timer",), ("timer",)),
    ("Remind me to call mom at six pm.", ("set_reminder",), ("reminder",)),
    ("Add buy batteries to my to-do list.", ("todo_add",), ("todo_add",)),
    ("Put milk on my shopping list.", ("todo_add",), ("todo_add",)),
    ("Mark buy batteries as done.", ("todo_done",), ("todo_done",)),
    ("What timers do I have running?", ("coming_up",), ("timer_status",)),
    ("Cancel my six pm reminder.", ("cancel_scheduled",), ()),
    ("Move my call mom reminder to seven pm.", ("edit_scheduled",), ()),
    ("How am I doing on my goals?", ("goals_list",), ()),
    ("Add a goal: run a half marathon by June.", ("goal_add",), ()),
    ("What's on my calendar tomorrow?", ("calendar_read",), ()),
    ("Do I have any meetings this afternoon?", ("calendar_read",), ()),
    ("Do I have any new emails?", ("email_check",), ()),
    ("Search my notes for the wifi password idea.", ("notes_search",), ()),
    ("Read me my Obsidian note called grocery ideas.", ("vault_read",), ()),
    ("Is the front door locked?", ("home_read",), ()),
    ("Turn off the living room lights.", ("home_control",), ()),
    ("Quiz me on my notes.", ("quiz_me",), ()),
    ("How does hands-free mode work?", ("feature_guide",), ("setting_explain",)),
    ("What is the Protected from Atlas list?", ("feature_guide", "protect_from_jarvis"), ()),
    ("Find the chat where we talked about the casino game.", ("conversation_find",), ()),
    ("Add to my daily note: finished the wake word test.", ("append_obsidian_daily",), ()),
    ("Add to my Logseq journal: called the landlord.", ("append_logseq_journal",), ()),
    ("Find my resume file.", ("my_files",), ()),
    ("Text Sarah that I'm running ten minutes late.", ("send_text_message",), ()),
    ("Send a message to mom saying happy birthday.", ("send_text_message",), ()),
    ("Open YouTube Music and play The Weeknd.", ("control_phone",), ()),
    ("Take a screenshot of my phone.", ("control_phone",), ()),
    ("On my PC, click the play button in Spotify.", ("control_computer",), ()),
    ("In my browser, click the sign in button.", ("browser_control",), ()),
    ("Turn on hands-free mode.", ("change_setting",), ("settings_bool",)),
    ("Make your voice a bit faster.", ("change_setting",), ("voice_speed",)),
    ("Draft an email to Alex saying I'll send the report Monday.", ("draft_email",), ()),
    ("Read me the page at seattletimes dot com.", ("read_web_page",), ("read_link",)),
    ("Stop searching the web without asking.", ("stop_web_search_approval",), ()),
    ("Which pull requests are ready to merge?", ("github_pr_scan",), ()),
    ("Move the wake word test to done.", ("work_item_update_status",), ()),
    ("Start a new project called garden redesign.", ("project_create",), ()),
    ("If I save five hundred a month from age thirty five, what do I have at "
     "sixty five?", ("retirement_whatif",), ()),
    ("Send my resume to my phone.", ("send_file_to_phone",), ()),
    ("Archive all the newsletters in my inbox.", ("tidy_inbox",), ()),
    ("Don't ever touch my taxes folder.", ("protect_from_jarvis",), ()),
    ("Turn on cloud escalation.", ("change_setting", "cloud_escalation"), ()),
)

#: Tools judged right for voice that CHANGE something: each must stay at the
#: "ask" tier, so a spoken request raises a card and waits for a tap. Device
#: control (phone, PC, browser) is here by the owner's own pick: device control
#: always needs a tap.
VOICE_THEN_TAP = (
    "send_text_message", "control_phone", "control_computer", "browser_control",
    "home_control", "draft_email", "send_email", "change_setting", "read_web_page",
    "read_web_pages", "approve_web_search_for_conversation", "product_check",
    "cloud_escalation", "send_message", "send_file_to_phone", "tidy_inbox",
    "propose_plan", "vault_write", "protect_from_jarvis", "github_merge_pr",
    "github_comment", "github_open_issue", "github_rerun_workflow",
)


def live_offer(sentence):
    # Every tool but picture_look, which rides only on a turn that has a
    # picture (jarvis_agent._with_picture_look) - none of these sentences does.
    names = [n for n in AG.TOOLS if n not in AG.RIDES_WITH_A_PICTURE]
    offer = AG._new_offer(names, limit=L.live_tool_limit())
    AG._fill_offer(offer, names, sentence)
    return list(offer["shown"])


def t_every_spoken_request_reaches_a_fitting_tool():
    for sentence, tools, quick in SPOKEN:
        got = Q.match(sentence)
        if got is not None and quick and got.name in quick:
            check(f"quick grammar answers {sentence!r}", True)
            continue
        shown = live_offer(sentence)
        # Look-alike tools are now shown as one combined tool (jarvis_agent
        # COMBINED_TOOLS, merged on main 2026-12-13); the combined tool that
        # stands in for a wanted member counts as that member.
        check(f"Live shows a fitting tool for {sentence!r}",
              any(t in shown or AG.COMBINED_MEMBER_OF.get(t) in shown
                  for t in tools),
              f"wanted one of {tools}, shown {shown}; quick said "
              f"{getattr(got, 'name', None)}")


def t_the_live_offer_stays_short_for_a_spoken_request():
    # The fixes added hint words, not tools: no spoken row may be shown more
    # than a short list, or the small Live model is handed the whole catalogue.
    worst = max(len(live_offer(s)) for s, _t, _q in SPOKEN)
    # Plus the basic tools every turn carries since 2026-12-22.
    most = 12 + len(AG.BASIC_TOOLS)
    check(f"no spoken request is shown more than {most} tools", worst <= most, worst)


def t_ordinary_sentences_are_not_offered_the_repository_maker():
    """"make", "new" and "project" alone summoned github_create_repo (the
    Live end-to-end run, 2026-12-13); in Live it was the ONLY tool shown for
    "make your voice faster". A real ask still names GitHub or a repository."""
    for sentence in ("Make your voice faster.", "Add bought new tires to today's note.",
                     "Add buy soil to the garden redesign project.",
                     "Turn my goals into project plans."):
        check(f"no repository maker for {sentence!r}",
              "github_create_repo" not in live_offer(sentence), live_offer(sentence))
    for sentence in ("Create a new private GitHub repository called recipe box.",
                     "Make a new repo for my garden notes."):
        check(f"the repository maker for {sentence!r}",
              "github_create_repo" in live_offer(sentence), live_offer(sentence))


def t_spoken_numbers_are_arithmetic_but_ordinary_words_are_not():
    import re
    rx = re.compile(AG.SPOKEN_SUM_HINT, re.I)
    for said in ("eighteen times four point five", "twelve plus seven",
                 "a hundred divided by eight", "3 times 4"):
        check(f"{said!r} reads as a sum", rx.search(said) is not None)
    for said in ("often times I forget", "one more time", "two of us went"):
        check(f"{said!r} is not a sum", rx.search(said) is None)


def t_add_to_a_journal_is_not_connecting_an_account():
    got = Q.match("Add to my Logseq journal: called the landlord.")
    check("'add to my Logseq journal' is not the connect-an-account answer",
          got is None or got.name not in ("connect_account", "accounts_connect"),
          getattr(got, "name", None))
    # ...while adding the account itself still is.
    for said in ("Add logseq.", "Add my google calendar."):
        got = Q.match(said)
        check(f"{said!r} still raises the connect answer",
              got is not None and got.name in ("connect_account", "accounts_connect"),
              getattr(got, "name", None))


def t_a_new_project_is_not_an_app_to_open():
    for said in ("Start a new project called garden redesign.",
                 "Create a new project called kitchen remodel."):
        got = Q.match(said)
        check(f"{said!r} is not 'open an app'",
              got is None or got.name != "open_app", getattr(got, "name", None))
    got = Q.match("Open Spotify.")
    check("'Open Spotify.' still opens the app",
          got is not None and got.name == "open_app", getattr(got, "name", None))


def t_a_spoken_web_address_is_read():
    got = Q.match("Read me the page at seattletimes dot com.")
    check("a spoken address is a read with its https address",
          got is not None and got.name == "read_link"
          and got.f.get("url") == "https://seattletimes.com", got)
    for said, want in (("seattletimes dot com", "https://seattletimes.com"),
                       ("news dot ycombinator dot com", "https://news.ycombinator.com"),
                       ("bbc.co.uk/news.", "https://bbc.co.uk/news"),
                       ("chapter three dot five", ""),
                       ("I like dot com companies", ""),
                       ("the article about the dot com bubble", "")):
        check(f"spoken_web_address({said!r}) == {want!r}",
              Q.spoken_web_address(said) == want, Q.spoken_web_address(said))
    got = Q.match("Read me chapter three dot five.")
    check("'chapter three dot five' is not a web page",
          got is None or got.name != "read_link", got)


def t_voice_tools_that_change_something_still_ask():
    import tomllib
    import jarvis_gate as G
    fw = tomllib.loads((HERE / "rebuilt" / "jarvis-framework.toml").read_text(
        encoding="utf-8"))
    tiers = G._tiers(fw)
    for name in VOICE_THEN_TAP:
        tool = AG.TOOLS.get(name)
        if tool is None:
            check(f"{name} exists", False)
            continue
        look = getattr(tool, "gate_lookup_name", None)
        look = look({}) if callable(look) else look
        action, _known = G.action_for_tool(look or name)
        check(f"{name} waits for a tap (tier ask)", tiers.get(action) == "ask",
              f"{action} -> {tiers.get(action)}")


def t_turning_on_hands_free_raises_its_card_with_the_default_gate():
    import jarvis_gate as G
    import jarvis_handsfree as HF
    asked, wrote = [], []

    class _Yes:
        allowed = True
        reason = "approved"
        request_id = "card-1"

    saved_check, saved_enabled = G.check, HF.enabled
    G.check = lambda action, detail=None, prompt="", **k: asked.append(
        (action, prompt)) or _Yes()
    HF.enabled = lambda *a, **k: False
    try:
        code, body = HF.request_enabled(True, write=wrote.append)
    finally:
        G.check, HF.enabled = saved_check, saved_enabled
    check("with no gate passed, turning hands-free on asks the real gate",
          len(asked) == 1 and asked[0][0] == HF.ACTION_ENABLE, asked)
    check("...and is not the old 'the approval gate: TypeError'",
          code == 200 and body.get("enabled") is True, (code, body))
    check("...and writes the switch only after the yes", wrote == [True], wrote)


# --------------------------------------------------------------------------
#   Whole Live turns, scripted model, no network.
# --------------------------------------------------------------------------

def _events(resp):
    msg = ((resp.get("choices") or [{}])[0].get("message")) or {}
    ev = []
    if msg.get("content"):
        ev.append(("content", msg["content"]))
    calls = msg.get("tool_calls") or []
    if calls:
        ev.append(("tool_calls", [{"id": c.get("id"), "name": c["function"]["name"],
                                   "arguments": c["function"].get("arguments")}
                                  for c in calls]))
    ev.append(("done", "stop"))
    return ev


def _live_turn(sentence, rounds, gate_check):
    calls = []
    it = iter(rounds)

    def opener(url, payload):
        calls.append(payload)
        return W.FakeResponse(W.stream(_events(next(it))))

    def boom(*a, **k):
        raise AssertionError("a real request ran")

    def no_lookup(*a, **k):
        raise OSError("no network in this test")

    saved = AG._post, AG._open_stream, AG._get_json
    AG._post, AG._open_stream, AG._get_json = boom, boom, no_lookup
    AG._CTX_CACHE.clear()
    AG._TOOLS_CACHE.clear()
    saved_cfg = L._live_cfg
    L._live_cfg = lambda key, default=None: default
    msg = {"role": "user", "content": sentence, "live": True, "provenance": "voice"}
    try:
        AG.run_local_turn([dict(msg)], "live:8b", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, gate_check=gate_check,
                          open_stream=opener, request={"messages": [dict(msg)]})
    finally:
        AG._post, AG._open_stream, AG._get_json = saved
        L._live_cfg = saved_cfg
    return calls


def _call(name, args):
    return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function",
         "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


def _say(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def _offered(payload):
    return [((t.get("function") or {}).get("name")) for t in payload.get("tools") or []]


def _tool_results(payload):
    return [str(m.get("content") or "") for m in payload.get("messages") or []
            if m.get("role") == "tool"]


def t_a_spoken_sum_runs_the_calculator_in_a_live_turn():
    asked = []

    def gate(*a, **k):
        asked.append(a)

        class _Ok:
            allowed = True
            reason = "approved"
        return _Ok()

    calls = _live_turn("What's eighteen times four point five plus twelve?",
                       [_call("calculator", {"expression": "18*4.5+12"}),
                        _say("That's 93.")], gate)
    check("the Live turn showed the model the calculator",
          calls and "calculator" in _offered(calls[0]), calls[:1] and _offered(calls[0]))
    check("...the calculator ran and its answer went back to the model",
          len(calls) == 2 and any("93" in r for r in _tool_results(calls[1])),
          calls[1:] and _tool_results(calls[1]))


def t_a_spoken_text_waits_for_the_card_in_a_live_turn():
    asked = []

    def gate(*a, **k):
        asked.append(a)

        class _No:
            allowed = False
            reason = "denied by a human"
        return _No()

    # Texting needs hands-free on and a paired phone (prepare_sms refuses
    # before any card otherwise); both are stood in for here so the call
    # reaches the gate, which is what this check is about.
    import jarvis_handsfree as HF
    saved = HF.enabled, HF._phone_ready
    HF.enabled = lambda *a, **k: True
    HF._phone_ready = lambda *a, **k: (True, "")
    try:
        calls = _live_turn("Send a message to mom saying happy birthday.",
                           [_call("send_text_message",
                                  {"contact": "mom", "text": "Happy birthday!"}),
                            _say("Okay, I didn't send it.")], gate)
    finally:
        HF.enabled, HF._phone_ready = saved
    check("the Live turn showed the model the texting tool",
          calls and "send_text_message" in _offered(calls[0]),
          calls[:1] and _offered(calls[0]))
    check("...the text went to the approval gate before anything was sent",
          len(asked) >= 1, asked)
    check("...and a no on the card reached the model as not sent",
          len(calls) == 2 and _tool_results(calls[1])
          and not any("sent to" in r.lower() and "not" not in r.lower()
                      for r in _tool_results(calls[1])),
          calls[1:] and _tool_results(calls[1]))


if __name__ == "__main__":
    for fn in (t_every_spoken_request_reaches_a_fitting_tool,
               t_the_live_offer_stays_short_for_a_spoken_request,
               t_ordinary_sentences_are_not_offered_the_repository_maker,
               t_spoken_numbers_are_arithmetic_but_ordinary_words_are_not,
               t_add_to_a_journal_is_not_connecting_an_account,
               t_a_new_project_is_not_an_app_to_open,
               t_a_spoken_web_address_is_read,
               t_voice_tools_that_change_something_still_ask,
               t_turning_on_hands_free_raises_its_card_with_the_default_gate,
               t_a_spoken_sum_runs_the_calculator_in_a_live_turn,
               t_a_spoken_text_waits_for_the_card_in_a_live_turn):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
