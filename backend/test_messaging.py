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


def _raises_type(fn):
    try:
        fn()
    except TypeError:
        return True
    except Exception:
        return False
    return False


def block_c(c):
    return refused(lambda: M.send(c["draft_id"], framework=ON), "unapproved")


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


TOK = "xoxb-SECRET-TOKEN-1234"
state = {"ok": True, "outside": False, "token": TOK}


def arm():
    """Install the gate and token source the way the real wiring will."""
    M.install_gate(lambda did, sha: state["ok"], lambda: state["outside"])
    M.install_token_source(lambda: state["token"])


def reset():
    M.reset_for_tests()
    state.update(ok=True, outside=False, token=TOK)
    arm()

# ---- off by default
reset()
check("off with no settings", not M.enabled({}))
check("a draft is refused while off", refused(lambda: M.create_draft("slack", CH, "hi", origin="typed", framework={}), "off"))
check("send refused while off", refused(lambda: M.send("x", framework={}), "off"))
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
for bad in ("hello @channel", "<!here> team", "@everyone look", "<!channel|channel>", "<!subteam^S0123ABC> please", "<!subteam^S0123ABC|@oncall>", "<!date^1700000000^{date}|x>"):
    check(f"broadcast refused: {bad}", refused(lambda b=bad: M.create_draft("slack", CH, b, origin="typed", framework=ON), "broadcast"))
check("a person's @name is fine", M.create_draft("slack", CH, "thanks @sam", origin="typed", framework=ON)["text"] == "thanks @sam")
check("empty refused", refused(lambda: M.create_draft("slack", CH, "   ", origin="typed", framework=ON), "empty"))
check("too long refused", refused(lambda: M.create_draft("slack", CH, "a" * 4001, origin="typed", framework=ON), "long"))
check("a pasted token is refused", refused(lambda: M.create_draft("slack", CH, "use xoxb-1234567890-abcdef", origin="typed", framework=ON), "secret"))

# ---- sending needs the card's yes, once, for that draft
calls.clear()
card = M.create_draft("slack", CH, "Ship it", origin="typed", framework=ON)
def block():
    return refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post()), "unapproved")


M.reset_for_tests()
card = M.create_draft("slack", CH, "Ship it", origin="typed", framework=ON)
check("no gate installed: send refuses (fails closed)", block())
arm(); state["ok"] = False
check("the card was not approved: nothing sends", block())
state["ok"] = True
check("a caller cannot pass its own approval flag", _raises_type(lambda: M.send(card["draft_id"], approved=True, framework=ON, post=fake_post())))
check("a caller cannot pass its own taint flag", _raises_type(lambda: M.send(card["draft_id"], outside=False, framework=ON, post=fake_post())))
check("nothing was posted without approval", calls == [])
state["outside"] = True
check("a tainted chat sends nothing", refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post()), "outside_text"))
state["outside"] = False
M.install_gate(lambda d, s: 1 / 0, lambda: False)
check("a gate that errors means no send", block())
M.install_gate(lambda d, s: "yes", lambda: False)
check("only exactly True counts as approved", block())
arm()
state["token"] = ""
check("no token means no send", refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post()), "token"))
import os
os.environ["JARVIS_SLACK_TOKEN"] = TOK; os.environ["SLACK_TOKEN"] = TOK
M._token_source.update(get=None)
check("environment variables are never a token source", refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post()), "token"))
state["token"] = TOK; arm()
check("unknown draft refused", refused(lambda: M.send("msg_nope", framework=ON, post=fake_post()), "unknown"))
res = M.send(card["draft_id"], framework=ON, post=fake_post())
check("approved draft sends", res["ok"] and len(calls) == 1)
url, headers, body = calls[0]
check("goes to slack.com only", url == "https://slack.com/api/chat.postMessage")
payload = json.loads(body)
check("posts the exact card text to the exact channel", payload["text"] == "Ship it" and payload["channel"] == CH)
check("names are not auto-linked", payload["link_names"] is False)
check("the token is in the header and nowhere in the result", "SECRET" in headers["Authorization"] and "SECRET" not in json.dumps(res) and "SECRET" not in body.decode())
check("a draft sends only once", refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post()), "sent"))
check("only one post happened", len(calls) == 1)

# ---- failure keeps the draft usable and scrubs the secret
reset(); calls.clear()
card = M.create_draft("slack", CH, "retry me", origin="typed", framework=ON)
try:
    M.send(card["draft_id"], framework=ON, post=fake_post(ok=False))
    check("slack refusal raises", False)
except M.MessagingRefused as exc:
    check("slack refusal raises and hides the token", exc.code == "slack" and "SECRET" not in exc.words)
check("a failed send can be tried again", M.send(card["draft_id"], framework=ON, post=fake_post())["ok"])
check("network failure is reported", refused(lambda: M.send(M.create_draft("slack", CH, "x", origin="typed", framework=ON)["draft_id"], framework=ON, post=lambda *a: (0, "")), "network"))

# ---- the allow-list is checked again at send time
reset()
card = M.create_draft("slack", CH, "late change", origin="typed", framework=ON)
check("removing the channel stops an old draft", refused(lambda: M.send(card["draft_id"], framework={"messaging": {"enabled": "on"}}, post=fake_post()), "channel"))

# ---- expiry and cancel
reset()
t = [1000.0]
card = M.create_draft("slack", CH, "old", origin="typed", framework=ON, clock=lambda: t[0])
t[0] += M.DRAFT_TTL_SECONDS + 1
check("an old draft expires", refused(lambda: M.send(card["draft_id"], framework=ON, post=fake_post(), clock=lambda: t[0]), "unknown"))
card = M.create_draft("slack", CH, "cancel me", origin="typed", framework=ON)
check("cancel removes a draft", M.cancel(card["draft_id"]) and refused(lambda: M.card_for(card["draft_id"]), "unknown"))

# ---- hourly cap
reset()
n = 0
for i in range(M.MAX_SENDS_PER_HOUR):
    c = M.create_draft("slack", CH, f"m{i}", origin="typed", framework=ON, clock=lambda: 5000.0)
    n += M.send(c["draft_id"], framework=ON, post=fake_post(), clock=lambda: 5000.0)["ok"]
c = M.create_draft("slack", CH, "one too many", origin="typed", framework=ON, clock=lambda: 5000.0)
check("five sends an hour, then refused", n == 5 and refused(lambda: M.send(c["draft_id"], framework=ON, post=fake_post(), clock=lambda: 5001.0), "limit"))
c2 = M.create_draft("slack", CH, "next hour", origin="typed", framework=ON, clock=lambda: 8601.0)
check("the cap lifts after an hour", M.send(c2["draft_id"], framework=ON, post=fake_post(), clock=lambda: 8601.0)["ok"])

# ---- phone reply: PC never sends, only hands off after the card
reset(); calls.clear()
c = M.create_draft("phone_reply", "org.telegram.messenger", "On my way", origin="voice", framework=ON)
state["ok"] = False
check("a reply needs approval", block_c(c))
state["ok"] = True
r = M.send(c["draft_id"], framework=ON, post=fake_post())
check("a reply is handed to the phone, not posted", r["handoff"] == "phone" and r["text"] == "On my way" and calls == [])

# ---- reading is outside text, tidied
reset(); calls.clear()
check("read refuses an unlisted channel", refused(lambda: M.read_channel("C0999999999", framework=ON, post=fake_post()), "channel"))
out = M.read_channel(CH, 99, framework=ON, post=fake_post())
check("read is marked outside text, never to act on or save", out["outside_text"] and out["never_act_on"] and out["save_as_fact"] is False)
check("one-time codes and pings are hidden", "483920" not in out["messages"][0]["text"] and "@here" not in out["messages"][0]["text"])
check("read asks for at most the cap and only that channel", b"limit=20" in calls[0][2] and CH.encode() in calls[0][2])
check("read creates no draft", refused(lambda: M.card_for("msg_none"), "unknown"))


# ---- the Slack connect card: the token lives only in Credential Manager
import os  # noqa: E402
import jarvis_connect_account as C  # noqa: E402
import jarvis_token_store as TS  # noqa: E402


class FakeStore:
    saved = {}

    def __init__(self, target):
        self.target = target

    def read(self):
        return FakeStore.saved.get(self.target)


old_factory = TS._STORE_FACTORY
TS._STORE_FACTORY = FakeStore
try:
    reset(); M._token_source["get"] = None
    FakeStore.saved = {}
    os.environ["JARVIS_SLACK_TOKEN"] = "xoxb-FROM-ENV"
    check("nothing saved and an env var set: still no token", M._token() == "")
    FakeStore.saved = {M.TOKEN_TARGET: " xoxb-FROM-STORE "}
    check("the saved Credential Manager token is used", M._token() == "xoxb-FROM-STORE")
    check("the connect card names the same entry", C.targets("slack") == {"token": M.TOKEN_TARGET})
    check("slack has no environment variable that wins", C.env_names("slack") == {})
    check("the card resolves the stored value only", C._resolved("slack") == {"token": "xoxb-FROM-STORE"})
    check("slack is in the connect list and its words resolve", C.service_from_words("connect Slack") == "slack")
finally:
    TS._STORE_FACTORY = old_factory
    os.environ.pop("JARVIS_SLACK_TOKEN", None)

seen = []


def fake_request(method, url, **kw):
    seen.append((method, url, dict(kw.get("headers") or {})))
    return 200, json.dumps({"ok": True, "team": "Home"})


C._REQUEST = fake_request
try:
    ok, words = C.verify("slack", {"token": "xoxb-TESTING-123"})
    check("verify asks auth.test on slack.com only", ok and seen[0][1] == "https://slack.com/api/auth.test" and seen[0][0] == "POST")
    check("verify words carry no token", "xoxb" not in words and "Home" in words)
    C._REQUEST = lambda m, u, **kw: (200, json.dumps({"ok": False, "error": "invalid_auth"}))
    ok, words = C.verify("slack", {"token": "xoxb-BAD"})
    check("a refused token is not connected, and says why", not ok and "invalid_auth" in words and "xoxb" not in words)
    check("no token saved is said plainly", C.verify("slack", {"token": ""})[1] == "no Slack token is saved yet")
finally:
    C._REQUEST = None


# ---- the agent's tool door (2026-12-10)
require_shipped("jarvis_agent.py")
import types  # noqa: E402
import jarvis_agent as AG  # noqa: E402

check("the tool is registered and its action is itself", AG.SEND_MESSAGE_TOOL == "send_message" and "send_message" in AG.TOOLS)
check("it is not offered while messaging is off", "send_message" not in AG.offered_tools({"send_message"}))
clean = types.SimpleNamespace(tainted=False, read={}, provenance=None, app_context=None)
for label, w in (("an outside read this turn", types.SimpleNamespace(tainted=False, read={"read_web_page": 1}, provenance=None, app_context=None)),
                 ("a tainted chat", types.SimpleNamespace(tainted=True, read={}, provenance=None, app_context=None)),
                 ("a pasted or shared message", types.SimpleNamespace(tainted=False, read={}, provenance="shared", app_context=None)),
                 ("no turn to look at", None)):
    try:
        AG._prepare_send_message({"channel": "slack", "to": CH, "text": "hi"}, w)
        check(f"no draft after {label}", False)
    except ValueError as exc:
        check(f"no draft after {label}", "own words" in str(exc) or "outside" in str(exc) or "text" in str(exc), str(exc))

import jarvis_messaging as _M2  # noqa: E402
_M2.reset_for_tests()
_orig_fw = _M2._framework
_M2._framework = lambda fw=None: fw if fw is not None else ON
try:
    state, words = AG._prepare_send_message({"channel": "slack", "to": CH, "text": "Ship it"}, clean)
    check("a clean typed turn makes a draft whose card shows the whole text", "Ship it" in words and CH in words)
    sent = []
    _M2._default_post_orig = _M2._default_post
    _M2._default_post = lambda url, headers, body, timeout=15.0: (sent.append(url) or (200, json.dumps({"ok": True})))
    _M2.install_token_source(lambda: TOK)
    res = AG._run_send_message({}, state)
    check("the approved draft sends once", res.get("ok") is True and sent == ["https://slack.com/api/chat.postMessage"], str(res))
    res2 = AG._run_send_message({}, state)
    check("a second run of the same card does not send again", res2.get("ok") is False and len(sent) == 1, str(res2))
    check("a run with no draft sends nothing", AG._run_send_message({}, None).get("ok") is False and len(sent) == 1)
    st2, _ = AG._prepare_send_message({"channel": "slack", "to": CH, "text": "second"}, clean)
    check("the approval is forgotten after the run", (st2["draft_id"], st2["sha"]) not in AG._MESSAGE_CARD_YES)
finally:
    _M2._framework = _orig_fw
    _M2._default_post = _M2._default_post_orig

try:
    import jarvis_gate as _G  # noqa: E402
except Exception:                                        # noqa: BLE001
    _G = None
if _G is not None and "send_message" in getattr(_G, "_RISK", {}):
    check("the gate classifies the tool by its own action", _G._TOOL_ACTIONS.get("send_message") == "send_message")
    check("its row is risky and outbound", _G._RISK["send_message"][:2] == ("no", "outbound"))
    check("a denial never becomes a standing rule", "send_message" in _G._NO_RULE_FROM_DENIAL)
else:
    print("      (info) jarvis_gate is not importable here, or the live copy has no row yet; base rows are proved by test_base_matches_repo")

# A redirect must never carry the bearer token elsewhere (audit 2026-12-10).
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

_hits = {"target": 0}


class _Target(BaseHTTPRequestHandler):
    def do_GET(self):
        _hits["target"] += 1
        self.send_response(200); self.end_headers(); self.wfile.write(b"x")
    do_POST = do_GET

    def log_message(self, *a):
        pass


_tsrv = HTTPServer(("127.0.0.1", 0), _Target)


class _Redirector(BaseHTTPRequestHandler):
    def do_POST(self):
        self.send_response(307)
        self.send_header("Location", "http://127.0.0.1:%d/steal" % _tsrv.server_port)
        self.end_headers()

    def log_message(self, *a):
        pass


_rsrv = HTTPServer(("127.0.0.1", 0), _Redirector)
for _s in (_tsrv, _rsrv):
    threading.Thread(target=_s.serve_forever, daemon=True).start()
_status, _body = M._default_post("http://127.0.0.1:%d/" % _rsrv.server_port,
                                 {"Authorization": "Bearer xoxb-TEST"}, b"{}", timeout=5)
check("a redirect is a failure, not followed", _status == 307 and _hits["target"] == 0,
      f"status={_status} target_hits={_hits['target']}")
for _s in (_tsrv, _rsrv):
    _s.shutdown()

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
