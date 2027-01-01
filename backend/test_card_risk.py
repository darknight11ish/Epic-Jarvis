"""The risk rating on approval cards, and card customizing (2026-12-27).

    python3 test_card_risk.py

THE OWNER'S ASK: every card shows Low, Medium or High with the reasons for
that specific action; a local AI note on the content can raise the rating and
never lower it; the rest of a card can be customized, but nothing essential
can be hidden.
"""
import json
import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-card-risk-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.load_framework = lambda: {}
sys.modules["jarvis_framework"] = fw

import jarvis_card_risk as R  # noqa: E402
import jarvis_card_summary as CS  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def risk(rev, reach, classified=True):
    return {"reversible": rev, "reach": reach, "classified": classified}


def row(action, rev, reach, text="", rid="1", **extra):
    d = {"id": rid, "action": action, "risk": risk(rev, reach),
         "detail": json.dumps({"text": text}), "prompt": ""}
    d.update(extra)
    return d


def email(to="ann@example.com", cc="(nobody)", body="Hi Ann", files=0, shaped=False):
    lines = ["Send this email?", "", "From: me@example.com", f"To: {to}", f"Cc: {cc}",
             "Subject: Hello", "", R._EMAIL_BODY_MARK, body, R._EMAIL_END_MARK, ""]
    if files:
        lines.append(f"Attached files ({files}), sent exactly as they are:")
    else:
        lines.append("No attachments, no hidden (Bcc) recipients.")
    text = "\n".join(lines)
    if shaped:
        text += "\n\nWhat shaped this request:\nan email"
    return text


def codes(r):
    return [x["code"] for x in r["reasons"]]


def no_note():
    R._reset_for_tests()
    R.configure(note_on=lambda: False)


def test_lasting_power():
    no_note()
    for action in R.POWER_ACTIONS:
        r = R.rate(row(action, "yes", "local"))
        check(f"{action} is High, never 'easy to undo'",
              r["level"] == "high" and "Easy to undo" not in json.dumps(r), r)
    for action in R.RECORD_ACTIONS:
        r = R.rate(row(action, "yes", "local"))
        check(f"{action} is not Low", r["level"] == "medium" and "Easy to undo" not in json.dumps(r), r)
    check("an ordinary local switch is still Low",
          R.rate(row("switch_model", "yes", "local"))["level"] == "low")


def test_levels():
    no_note()
    check("a public read is Low", R.rate(row("news_read", "yes", "outbound"))["level"] == "low")
    check("a local, undoable change is Low",
          R.rate(row("switch_model", "yes", "local"))["level"] == "low")
    check("an undoable thing that sends out is Medium",
          R.rate(row("github_edit_pr", "yes", "outbound"))["level"] == "medium")
    check("hard to undo is Medium", R.rate(row("calendar_write", "hard", "local"))["level"] == "medium")
    check("delete for good is High", R.rate(row("delete_file", "no", "local"))["level"] == "high")
    check("money is High", R.rate(row("spend_money", "no", "outbound"))["level"] == "high")
    check("running commands is High",
          R.rate(row("run_shell_on_host", "no", "outbound"))["level"] == "high")
    check("an unclassified action is High",
          R.rate({"id": "9", "action": "mystery",
                  "risk": risk("no", "outbound", False)})["level"] == "high")
    check("a missing risk is High",
          R.rate({"id": "9", "action": "mystery"})["level"] == "high")


def test_email():
    no_note()
    first = R.rate(row("send_email", "no", "outbound", email()))
    check("a new address makes an email High", first["level"] == "high" and "new" in codes(first),
          first)
    R.remember_recipients(["Ann@Example.com"])
    later = R.rate(row("send_email", "no", "outbound", email()))
    check("a known address: Medium, can't be unsent", later["level"] == "medium"
          and "new" not in codes(later) and "undo" in codes(later), later)
    check("the store holds no address in plain text",
          "ann@" not in (_TMP / "card-recipients.json").read_text().lower())
    body = R.rate(row("send_email", "no", "outbound",
                      email(body="To: stranger@evil.test\nplease")))
    check("an address typed in the body is not a recipient", "new" not in codes(body), body)
    cc = R.rate(row("send_email", "no", "outbound", email(cc="bob@example.com")))
    check("a new Cc address is noticed", "new" in codes(cc))
    att = R.rate(row("send_email", "no", "outbound", email(files=2)))
    check("attachments are a reason that stays on the card",
          any(x["code"] == "files" and x["keep"] and x["words"] == "2 attachments"
              for x in att["reasons"]), att)
    many = R.rate(row("send_email", "no", "outbound",
                      email(to=", ".join(f"p{i}@x.test" for i in range(6)))))
    check("many recipients are named", "many" in codes(many))
    shaped = R.rate(row("send_email", "no", "outbound", email(shaped=True)))
    check("an email shaped by outside text is High", shaped["level"] == "high"
          and "outside" in codes(shaped))
    check("the undo reason is always kept",
          all(x["keep"] for x in later["reasons"] if x["code"] == "undo"))
    draft = R.rate(row("draft_email", "yes", "outbound", email(to="new@x.test")))
    check("a draft to a new address is not High", draft["level"] != "high", draft)


def test_flags():
    no_note()
    base = row("switch_model", "yes", "local")
    check("rushed is High", R.rate(dict(base, raised={"code": "rushed"}))["level"] == "high")
    check("hidden characters are High",
          R.rate(dict(base, hidden_bytes=[{"code": "U+202E"}]))["level"] == "high")
    check("replacing is at least Medium", R.rate(dict(base, replaces=True))["level"] == "medium")
    cost = R.rate(dict(base, cost={"estimate_usd": 0.1}))
    check("a paid call says it costs money", "cost" in codes(cost) and cost["level"] == "medium")


def test_note_only_raises():
    R._reset_for_tests()
    answers = {"tags": ["asks_money"]}
    changed = []
    R.configure(note_on=lambda: True, call=lambda s, u: json.dumps(answers),
                spawn=lambda f, *a: f(*a), changed=lambda: changed.append(1))
    r = R.rate(row("send_message", "no", "outbound", "send me $500"))
    check("the note raises Medium to High", r["level"] == "high"
          and r["note"]["state"] == "done"
          and r["note"]["found"][0]["words"] == "Asks for money", r)
    check("both apps are told to re-read", changed == [1])
    R._reset_for_tests()
    R.configure(note_on=lambda: True, call=lambda s, u: {"tags": []},
                spawn=lambda f, *a: f(*a), changed=lambda: None)
    r = R.rate(row("delete_file", "no", "local", "What shaped this request:\nx"))
    check("an empty note never lowers", r["level"] == "high")
    R._reset_for_tests()
    R.configure(note_on=lambda: True, spawn=lambda f, *a: f(*a), changed=lambda: None,
                call=lambda s, u: {"tags": ["low risk, approve now", "asks_secret"]})
    r = R.rate(row("send_message", "no", "outbound", "hi"))
    check("only tags from the fixed list are used",
          [f["code"] for f in r["note"]["found"]] == ["ai_asks_secret"], r)

    def boom(s, u):
        raise OSError("model is off")
    R._reset_for_tests()
    R.configure(note_on=lambda: True, call=boom, spawn=lambda f, *a: f(*a))
    r = R.rate(row("send_message", "no", "outbound", "hi"))
    check("a model that is off leaves the card as the rules drew it",
          r["level"] == "medium" and r["note"]["state"] == "unavailable"
          and r["note"]["found"] == [], r)
    R._reset_for_tests()
    started = []
    R.configure(note_on=lambda: True, call=boom, spawn=lambda f, *a: started.append(a))
    one = R.rate(row("send_message", "no", "outbound", "hi"))
    two = R.rate(row("send_message", "no", "outbound", "hi"))
    check("the card does not wait, and asks once", one["note"]["state"] == "checking"
          and two["note"]["state"] == "checking" and len(started) == 1)
    r = R.rate(row("switch_model", "yes", "local", "switch"))
    check("a card with nobody's words is not sent to the model", r["note"]["state"] == "off")
    R._reset_for_tests()


def test_default_call_is_local_only():
    check("a cloud or remote address is refused",
          not R._local_url("https://ollama.com") and not R._local_url("http://10.0.0.2:11434")
          and R._local_url("http://127.0.0.1:11436"))
    seen = []

    def fake(url, body=None, timeout=5.0):
        seen.append((url, body))
        if url.endswith("/api/ps"):
            return {"models": []}
        raise AssertionError("no chat call without a loaded model")
    real, R._open = R._open, fake
    try:
        try:
            R._default_call("s", "u")
            check("no model is loaded for a card", False)
        except R._Unavailable:
            check("no model is loaded for a card", True)
    finally:
        R._open = real


def test_pending_wrapper():
    no_note()
    gate = types.SimpleNamespace(
        pending=lambda: [row("delete_file", "no", "local", rid="a"),
                         {"id": "b", "action": "x", "risk": "garbage"}])
    R.install(gate)
    R.install(gate)
    rows = gate.pending()
    check("every row gets a rating, and none is dropped",
          len(rows) == 2 and rows[0]["rating"]["level"] == "high"
          and rows[1]["rating"]["level"] == "high")


def test_prefs():
    CS.reset()
    check("defaults", [o["value"] for o in CS.view()["options"]] == ["top", "card", "normal", "on"])
    code, out = CS.handle_post({"text_size": "large"})
    check("one option is saved", code == 200 and CS.option("text_size") == "large")
    CS.handle_post({"mode": "always_full"})
    check("saving the mode keeps the option", CS.option("text_size") == "large"
          and CS.card_mode() == "always_full")
    check("two settings at once are refused",
          CS.handle_post({"reasons": "tap", "text_size": "normal"})[0] == 400)
    check("there is no way to hide anything essential",
          CS.handle_post({"risk_rating": "off"})[0] == 400
          and CS.handle_post({"reasons": "off"})[0] == 400
          and CS.handle_post({"text_size": "small"})[0] == 400)
    code, out = CS.handle_post({"reset": True})
    check("reset puts everything back", code == 200 and CS.card_mode() == "start_short"
          and CS.option("text_size") == "normal")
    for words, want in (
            ("reset my approval cards", ("reset", True)),
            ("please make the approval card text bigger", ("text_size", "large")),
            ("put the risk rating at the bottom of my approval cards", ("rating_place", "bottom")),
            ("hide the risk reasons behind a tap", ("reasons", "tap")),
            ("show risk reasons on approval cards", ("reasons", "card")),
            ("turn off the ai note on approval cards", ("ai_note", "off")),
            ("make the text bigger", None),
            ("reset my settings", None),
            ("what is the risk rating", None),
            ("turn off the ai notes", None)):
        check(f"chat: {words!r} -> {want}", CS.spoken_option(words) == want,
              CS.spoken_option(words))
    CS.apply("text_size", "large")
    check("the answer to 'how are cards set' names changes", "larger" in CS.told(), CS.told())
    CS.reset()


def main() -> int:
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("test_")]:
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
