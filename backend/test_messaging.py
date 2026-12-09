"""jarvis_messaging: draft-only Slack and phone-reply messaging. No network, no token store.

    python3 test_messaging.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_messaging.py")
import jarvis_messaging as M  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def refused(fn, code):
    try:
        fn()
    except M.MessagingRefused as exc:
        return exc.code == code
    return False


CH = "C0123456789"
ON = {"messaging": {"enabled": "on", "slack_channels": [CH], "reply_apps": ["org.telegram.messenger", "com.mybank.app", "com.google.android.apps.messaging"]}}
calls = []


def fake_post(ok=True, status=200):
    def post(url, headers, body):
        calls.append((url, dict(headers), body))
        return status, json.dumps({"ok": ok, "messages": [{"text": "Your verification code is 483920 @here"}]})
    return post


tok = lambda: "xoxb-SECRET-TOKEN-1234"  # noqa: E731

# ---- off by default
M.reset_for_tests()
check("off with no settings", not M.enabled({}))
check("a draft is refused while off", refused(lambda: M.create_draft("slack", CH, "hi", origin="typed", framework={}), "off"))
check("send refused while off", refused(lambda: M.send("x", approved=True, framework={}), "off"))
check("read refused while off", refused(lambda: M.read_channel(CH, framework={}), "off"))

# ---- origin: only the owner's own words
for o in ("shared", "notification", "web", "email", "tool", "", None):
    check(f"origin {o!r} cannot start a draft", refused(lambda o=o: M.create_draft("slack", CH, "hi", origin=o, framework=ON), "origin"))
card = M.create_draft("slack", CH, "Running ten minutes late", origin="voice", framework=ON)
check("voice origin makes a draft", card["draft_id"].startswith("msg_") and card["needs_card"])
check("the card shows the whole text and the recipient", "Running ten minutes late" in card["words"] and CH in card["recipient"])

# ---- allow-lists
check("channel not on the list is refused", refused(lambda: M.create_draft("slack", "C0999999999", "hi", origin="typed", framework=ON), "channel"))
check("bank app never a reply target", refused(lambda: M.create_draft("phone_reply", "com.mybank.app", "hi", origin="typed", framework=ON), "sms"))
check("sms app never a reply target", refused(lambda: M.create_draft("phone_reply", "com.google.android.apps.messaging", "hi", origin="typed", framework=ON), "sms"))
check("bank and sms apps are dropped from the list itself", M.reply_apps(ON) == ["org.telegram.messenger"], str(M.reply_apps(ON)))
check("unlisted app refused", refused(lambda: M.create_draft("phone_reply", "org.thoughtcrime.securesms", "hi", origin="typed", framework=ON), "app"))
check("empty allow-list sends nowhere", refused(lambda: M.create_draft("slack", CH, "hi", origin="typed", framework={"messaging": {"enabled": "on"}}), "channel"))
check("bad channel ids are ignored", M.slack_channels({"messaging": {"slack_channels": ["general", CH]}}) == [CH])

# ---- text rules
for bad in ("hello @channel", "<!here> team", "@everyone look", "<!channel|channel>"):
    check(f"broadcast refused: {bad}", refused(lambda b=bad: M.create_draft("slack", CH, b, origin="typed", framework=ON), "broadcast"))
check("a person's @name is fine", M.create_draft("slack", CH, "thanks @sam", origin="typed", framework=ON)["text"] == "thanks @sam")
check("empty refused", refused(lambda: M.create_draft("slack", CH, "   ", origin="typed", framework=ON), "empty"))
check("too long refused", refused(lambda: M.create_draft("slack", CH, "a" * 4001, origin="typed", framework=ON), "long"))
check("a pasted token is refused", refused(lambda: M.create_draft("slack", CH, "use xoxb-1234567890-abcdef", origin="typed", framework=ON), "secret"))

# ---- sending needs the card's yes, once, for that draft
calls.clear()
card = M.create_draft("slack", CH, "Ship it", origin="typed", framework=ON)
for bad in (False, None, "yes", 1, "true"):
    check(f"approved={bad!r} does not send", refused(lambda b=bad: M.send(card["draft_id"], approved=b, framework=ON, token_getter=tok, post=fake_post()), "unapproved"))
check("nothing was posted without approval", calls == [])
check("a tainted chat sends nothing", refused(lambda: M.send(card["draft_id"], approved=True, tainted=True, framework=ON, token_getter=tok, post=fake_post()), "tainted"))
check("no token means no send", refused(lambda: M.send(card["draft_id"], approved=True, framework=ON, token_getter=lambda: "", post=fake_post()), "token"))
check("unknown draft refused", refused(lambda: M.send("msg_nope", approved=True, framework=ON, token_getter=tok, post=fake_post()), "unknown"))
res = M.send(card["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post())
check("approved draft sends", res["ok"] and len(calls) == 1)
url, headers, body = calls[0]
check("goes to slack.com only", url == "https://slack.com/api/chat.postMessage")
payload = json.loads(body)
check("posts the exact card text to the exact channel", payload["text"] == "Ship it" and payload["channel"] == CH)
check("names are not auto-linked", payload["link_names"] is False)
check("the token is in the header and nowhere in the result", "SECRET" in headers["Authorization"] and "SECRET" not in json.dumps(res) and "SECRET" not in body.decode())
check("a draft sends only once", refused(lambda: M.send(card["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post()), "sent"))
check("only one post happened", len(calls) == 1)

# ---- failure keeps the draft usable and scrubs the secret
M.reset_for_tests(); calls.clear()
card = M.create_draft("slack", CH, "retry me", origin="typed", framework=ON)
try:
    M.send(card["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post(ok=False))
    check("slack refusal raises", False)
except M.MessagingRefused as exc:
    check("slack refusal raises and hides the token", exc.code == "slack" and "SECRET" not in exc.words)
check("a failed send can be tried again", M.send(card["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post())["ok"])
check("network failure is reported", refused(lambda: M.send(M.create_draft("slack", CH, "x", origin="typed", framework=ON)["draft_id"], approved=True, framework=ON, token_getter=tok, post=lambda *a: (0, "")), "network"))

# ---- the allow-list is checked again at send time
M.reset_for_tests()
card = M.create_draft("slack", CH, "late change", origin="typed", framework=ON)
check("removing the channel stops an old draft", refused(lambda: M.send(card["draft_id"], approved=True, framework={"messaging": {"enabled": "on"}}, token_getter=tok, post=fake_post()), "channel"))

# ---- expiry and cancel
M.reset_for_tests()
t = [1000.0]
card = M.create_draft("slack", CH, "old", origin="typed", framework=ON, clock=lambda: t[0])
t[0] += M.DRAFT_TTL_SECONDS + 1
check("an old draft expires", refused(lambda: M.send(card["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post(), clock=lambda: t[0]), "unknown"))
card = M.create_draft("slack", CH, "cancel me", origin="typed", framework=ON)
check("cancel removes a draft", M.cancel(card["draft_id"]) and refused(lambda: M.card_for(card["draft_id"]), "unknown"))

# ---- hourly cap
M.reset_for_tests()
n = 0
for i in range(M.MAX_SENDS_PER_HOUR):
    c = M.create_draft("slack", CH, f"m{i}", origin="typed", framework=ON, clock=lambda: 5000.0)
    n += M.send(c["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post(), clock=lambda: 5000.0)["ok"]
c = M.create_draft("slack", CH, "one too many", origin="typed", framework=ON, clock=lambda: 5000.0)
check("five sends an hour, then refused", n == 5 and refused(lambda: M.send(c["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post(), clock=lambda: 5001.0), "limit"))
c2 = M.create_draft("slack", CH, "next hour", origin="typed", framework=ON, clock=lambda: 8601.0)
check("the cap lifts after an hour", M.send(c2["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post(), clock=lambda: 8601.0)["ok"])

# ---- phone reply: PC never sends, only hands off after the card
M.reset_for_tests(); calls.clear()
c = M.create_draft("phone_reply", "org.telegram.messenger", "On my way", origin="voice", framework=ON)
check("a reply needs approval", refused(lambda: M.send(c["draft_id"], approved=False, framework=ON), "unapproved"))
r = M.send(c["draft_id"], approved=True, framework=ON, token_getter=tok, post=fake_post())
check("a reply is handed to the phone, not posted", r["handoff"] == "phone" and r["text"] == "On my way" and calls == [])

# ---- reading is outside text, tidied
M.reset_for_tests(); calls.clear()
check("read refuses an unlisted channel", refused(lambda: M.read_channel("C0999999999", framework=ON, token_getter=tok, post=fake_post()), "channel"))
out = M.read_channel(CH, 99, framework=ON, token_getter=tok, post=fake_post())
check("read is marked outside text, never to act on or save", out["outside_text"] and out["never_act_on"] and out["save_as_fact"] is False)
check("one-time codes and pings are hidden", "483920" not in out["messages"][0]["text"] and "@here" not in out["messages"][0]["text"])
check("read asks for at most the cap and only that channel", b"limit=20" in calls[0][2] and CH.encode() in calls[0][2])
check("read creates no draft", refused(lambda: M.card_for("msg_none"), "unknown"))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
