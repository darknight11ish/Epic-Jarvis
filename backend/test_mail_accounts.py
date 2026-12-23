"""jarvis_mail_accounts.py and jarvis_mail_rules.py: several mail accounts with
names, and what the owner wants to hear about on each (the owner's ask,
2026-12-23).

A fake Credential Manager and a fake mail server: no real account, no socket.

    python3 test_mail_accounts.py
"""
import imaplib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import BACKEND, REPO  # noqa: F401

_CFG = tempfile.mkdtemp()
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG
for _name in ("JARVIS_IMAP_HOST", "JARVIS_IMAP_PORT", "JARVIS_IMAP_USER",
              "JARVIS_IMAP_PASSWORD", "JARVIS_IMAP_MAILBOX"):
    os.environ.pop(_name, None)

import jarvis_token_store as T  # noqa: E402

VAULT: dict = {}


class _Store:
    def __init__(self, target):
        self.target = target

    def read(self):
        return VAULT.get(self.target)

    def write(self, value):
        VAULT[self.target] = value

    def delete(self):
        return VAULT.pop(self.target, None) is not None


T._STORE_FACTORY = _Store

#: address -> [(From, Subject)]
BOXES = {
    "me@gmail.com": [("Shop <s@shop.com>", "Your parcel has shipped"),
                     ("Alex <alex@x.com>", "Lunch?")],
    "me@corp.com": [("Shop <s@shop.com>", "Your parcel has shipped"),
                    ("Billing <b@x.com>", "Invoice 12")],
}
LOGINS: list = []


class _Imap:
    def __init__(self, host, *a, **k):
        self.host, self.user = host, None

    def login(self, user, password):
        LOGINS.append((self.host, user))
        self.user = user
        return "OK", []

    def select(self, *a, **k):
        return "OK", [b"2"]

    def search(self, *a):
        n = len(BOXES[self.user])
        return "OK", [b" ".join(str(i + 1).encode() for i in range(n))]

    def fetch(self, i, what):
        sender, subject = BOXES[self.user][int(i) - 1]
        head = (f"From: {sender}\r\nSubject: {subject}\r\n"
                "Date: Tue, 15 Sep 2026 12:00:00 +0000\r\n\r\n").encode()
        return "OK", [(b"x", head), (b"y", b"body"), b")"]

    def close(self):
        pass

    def logout(self):
        pass


imaplib.IMAP4_SSL = _Imap

import jarvis_agent as AG  # noqa: E402
import jarvis_briefing as B  # noqa: E402
import jarvis_connect_account as C  # noqa: E402
import jarvis_email as E  # noqa: E402
import jarvis_mail_accounts as A  # noqa: E402
import jarvis_mail_rules as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_tellme as TM  # noqa: E402

C.tier_problem = lambda *a, **k: ""
FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def judge(topics, message):
    """The stand-in for the model: "shipping" topics match shipped parcels."""
    return {n for n, t in enumerate(topics, 1)
            if "shipping" in t and "shipped" in str(message.get("subject"))}


R._model_topics = judge


def say(text, conversation="c1"):
    return Q.answer(text, conversation=conversation)


def card():
    return list(C._PENDING.values())[-1]


def fill(address):
    return C.save_card(card().card_id, {"address": address, "app_password": "abcdabcdabcdabcd"})


# ── connecting ────────────────────────────────────────────────────────────
say("connect my gmail")
fill("me@gmail.com")
check("the first account is the main one", [a.id for a in A.accounts()] == ["main"])

say("connect my gmail")
check("the card says BEFORE saving that it would replace the account",
      "SAVING THIS REPLACES me@gmail.com" in C.card_view(card())["summary"])
C._PENDING.clear()

r = say("add another gmail account")
check("an extra account with no name is asked for one, not saved over the first",
      r is not None and "What should I call it" in r.reply and not C._PENDING, r and r.reply)

r = say("connect my work gmail")
view = C.card_view(card())
check("a named account gets its own card", "your work account" in view["service_label"])
check("and its own store entries",
      view["store_entries"] == list(A.targets("work")), view["store_entries"])
got = fill("me@corp.com")
check("its test signs in to Gmail's server with its own address",
      got["verified"] and ("imap.gmail.com", "me@corp.com") in LOGINS, got["verify_words"])
check("the main account is untouched", A.address("main") == "me@gmail.com")
check("no password or address is written to the settings folder",
      all("abcdabcd" not in p.read_text() and "@" not in p.read_text()
          for p in Path(_CFG).glob("*.json") if p.name.startswith("mail-")))

# ── naming ────────────────────────────────────────────────────────────────
say("call my main email personal")
check("the main account can be renamed", A.names() == ["personal", "work"], A.names())
r = say("what email accounts are connected")
check("both are listed with their addresses",
      "personal: me@gmail.com" in r.reply and "work: me@corp.com" in r.reply, r.reply)

# ── rules, set by chat ────────────────────────────────────────────────────
r = say("tell me about shipping updates from my personal gmail but not my work gmail")
check("the owner's sentence hides it on one account only",
      [(x["mode"], x["account"], x["words"]) for x in R.rules()]
      == [("hide", "work", "shipping updates")], R.rules())
check("and says the other still tells", "personal email still tells you" in r.reply, r.reply)
say("on my work email, don't tell me about emails from Billing")
check("a sender rule is a sender rule",
      [(x["kind"], x["words"]) for x in R.rules()][-1] == ("sender", "billing"), R.rules())
r = say("don't tell me about newsletters on my school email")
check("an unknown account saves nothing", "no mail account called school" in r.reply
      and len(R.rules()) == 2, r.reply)
check("a sentence that names no mail is left alone",
      R.parse("don't tell me about the weather") is None)
check("\"show my rules\" still means the standing rules",
      Q.match("show my rules").name == "standing_rules")
check("\"forget my work email address\" is still a memory command",
      Q.match("forget my work email address").name == "forget_fact")
check("a temporary chat keeps nothing",
      "temporary chat" in R.handle(R.parse("don't tell me about ads on my work email"),
                                   temporary=True) and len(R.rules()) == 2)

# ── applying ──────────────────────────────────────────────────────────────
plans, _ = AG._prepare_email_check({})
out = AG._run_email_check({}, plans)
check("checking mail reads both accounts and says which is which",
      {(m["account"], m["subject"]) for m in out["messages"]}
      == {("personal", "Lunch?"), ("personal", "Your parcel has shipped")}, out)
check("and says how many it left out", "2 hidden" in out.get("email_rules", ""), out)
check("an unknown account name is refused",
      "no mail account called that" in AG._prepare_email_check({"account": "school"})[1])

only = R.apply("main", [{"subject": "Lunch?"}], judge=judge)
R.add("only", "topic", "shipping updates", "main")
check("\"only\" hides the rest on that account",
      R.apply("main", [{"subject": "Lunch?"}])["hidden"] == 1 and only["hidden"] == 0)


def broken(topics, message):
    raise OSError("model off")


got = R.apply("main", [{"subject": "Lunch?"}], judge=broken)
check("with the model off nothing is hidden, and it says so",
      got["hidden"] == 0 and got["unsorted"]
      and "could not sort" in R.left_out_words(0, True), got)
R.remove_all()
R.add("hide", "topic", "shipping updates", "work")


class _Yes:
    allowed = True


deps = B.Deps()
deps.gate = lambda *a: _Yes()
deps.senders_on = lambda: True
section = B._read_email(deps)
check("the briefing has one line per account",
      [line.split(":")[0] for line in section["items"]] == ["Personal", "Work"], section)
check("and applies that account's rules",
      "1 hidden by your email rules" in section["items"][1]
      and "hidden" not in section["items"][0], section["items"])

# ── "tell me when" ────────────────────────────────────────────────────────
for sentence, who, box in (
        ("tell me when an email from Alex arrives on my work gmail", "Alex", "work"),
        ("tell me when my personal gmail gets an email from Sam", "Sam", "personal"),
        ("tell me when an email from Bo arrives", "Bo", None)):
    intent = Q.match(sentence)
    check(f"{sentence!r}: the account is not part of the sender's name",
          intent.f.get("who") == who and intent.f.get("mailbox") == box, intent.f)
r = say("tell me when an email from Bo arrives", "c2")
check("with two accounts and none named, it asks which",
      "Which mail account" in r.reply and len(r.choices) == 2, r.reply)
watch = TM.check_watch({"source": "email", "sender": "Alex", "account": "work"})
check("a watch keeps which added account it is on", watch.get("account") == "work", watch)
check("a watch on the main account is stored as it always was",
      "account" not in TM.check_watch({"source": "email", "sender": "Alex",
                                       "account": "main"}))
check("a watch's words name the added account",
      TM.what_words({"source": "email", "sender": "Alex", "account": "work"})
      == "an email from Alex arrives on your work email")

for sentence in ("don't tell me about marketing on either email",
                 "on both my gmails, don't tell me about marketing",
                 "on all my emails hide marketing"):
    got = R.parse(sentence)
    check(f"{sentence!r} means every account",
          got is not None and got.get("account") == "" and got.get("what") == "marketing", got)

# ── removing ──────────────────────────────────────────────────────────────
r = say("remove my work email", "c3")
check("removing asks first", "Remove your work email" in r.reply and A.resolve("work"), r.reply)
say("1", "c3")
check("then removes the account, its secrets and its rules",
      A.resolve("work") is None and not R.rules()
      and not any("work" in k for k in VAULT), (A.names(), sorted(VAULT)))

print()
if FAILED:
    print(f"{len(FAILED)} failed: {', '.join(FAILED)}")
    sys.exit(1)
print(f"{len(PASSED)} passed")
