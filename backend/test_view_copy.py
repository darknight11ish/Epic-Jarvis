"""test_view_copy.py - View copy (jarvis_view_copy.py): one locked file of what was ticked.

    python3 backend/test_view_copy.py

No network, no model, no Windows: the gate is a stand-in and every word here is made up.
The viewer's own script is run in Node against the made file when Node is installed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="view-copy-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["JARVIS_VIEW_COPY_DIR"] = str(TMP / "out")
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_chat_log as H  # noqa: E402
import jarvis_view_copy as V  # noqa: E402

PASS = FAIL = 0


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:400]}"))


class Verdict:
    def __init__(self, yes=True, tier="ask"):
        self.allowed, self.tier, self.outcome = yes, tier, "approved" if yes else "denied"


CARDS: list = []
ANSWER = {"yes": True, "tier": "ask"}


def gate(action, details, prompt):
    CARDS.append((action, details, prompt))
    return Verdict(ANSWER["yes"], ANSWER["tier"])


V._SEAMS.update(gate=gate, spawn=lambda fn: fn())


def post(**body):
    return V.handle_post(body)


def get(**query):
    return V.view(query)


def made() -> list:
    out = TMP / "out"
    return sorted(out.glob("*.html")) if out.is_dir() else []


# --- a chat history ------------------------------------------------------------------
(TMP / "config").mkdir(parents=True)
KEY = bytes(range(32))
log = H.ChatLog(TMP / "config" / "chat-history.db", TMP / "config" / "chat-history.json", lambda: KEY)
H.use(log)
log.set_enabled(True)
CID = "c-" + "a" * 20
said: list = []


def say(text, answer, *, tools=False, cid=CID, saved=False):
    said.extend([{"role": "user", "content": text, "provenance": "typed"}])
    turn = {"answer": answer, "finish_reason": "stop", "tools_read": tools,
            "tools_ran": ["x"] if tools else []}
    if saved is not None:
        turn["used_saved"] = saved
    got = log.record_turn({"conversation_id": cid, "device": "desktop", "messages": list(said)},
                          turn=turn)
    said.append({"role": "assistant", "content": answer})
    return got


say("Tell me about growing tomatoes <script>alert(1)</script>", "Give them sun and water <img src=http://x.invalid/a.png>.")
say("What did Priya email me about the party?", "Priya wrote that the party moved to SECRETMAILWORDS.", tools=True)
say("Thanks. Where should the pots go?", "Put them by the south wall.")
say("My password is Hunter2Hunter2 keep that", "I won't keep it.")
say("Open C:\\Users\\mario\\Documents\\plan.txt", "That file is on the PC.")
say("My blood pressure was high today", "Rest a while.")

code, home = get(what="home")
check("the chat is offered", code == 200 and [c["id"] for c in home["chats"]] == [CID], home)
code, chat = get(what="chat", id=CID)
lines = chat["lines"]
by = {l["text"][:20]: l for l in lines}
tool_answer = next(l for l in lines if "SECRETMAILWORDS" in l["text"])
check("an answer from a turn that used a tool is locked", "used a tool" in tool_answer["locked"], tool_answer)
check("a later answer is marked as maybe repeating private things",
      any("may repeat" in w for w in by["Put them by the sout"]["warnings"]), by["Put them by the sout"])
secret = next(l for l in lines if l["text"].startswith("My password"))
check("a password line is locked", "password" in secret["locked"], secret)
check("a file path line is locked", "file location" in next(l for l in lines if "Users" in l["text"])["locked"])
check("a health line is warned, not locked", not by["My blood pressure wa"]["locked"]
      and "mentions health" in by["My blood pressure wa"]["warnings"], by["My blood pressure wa"])

# --- what Atlas has saved about the owner --------------------------------------------
say("What should I cook?", "Something without meat, since you are SAVEDFACTWORDS.", saved=True)
say("Old question", "OLDWORDS answer.", saved=None)
_c, again = get(what="chat", id=CID)
saved_answer = next(l for l in again["lines"] if "SAVEDFACTWORDS" in l["text"])
old_answer = next(l for l in again["lines"] if "OLDWORDS" in l["text"])
check("an answer written with saved facts is locked",
      "saved about you" in saved_answer["locked"], saved_answer)
check("an answer with no note of what went into it is locked",
      "no note" in old_answer["locked"], old_answer)
check("the owner's own words from that turn can still be ticked",
      not next(l for l in again["lines"] if l["text"] == "Old question")["locked"])

# The agent's side: a system message the app did not send counts as saved facts.
import jarvis_agent as A                                       # noqa: E402
ask = {"role": "user", "content": "hi"}
app_system = {"role": "system", "content": "the app's own"}
check("recalled facts count as saved",
      A._given_saved_things([{"role": "system", "content": "facts"}, ask], {"messages": [ask]}))
check("the app's own system message does not",
      not A._given_saved_things([app_system, ask], {"messages": [app_system, ask]}))


# --- only this PC ----------------------------------------------------------------------
class Route:
    def __init__(self, peer, method="GET"):
        self.client_address, self.path, self.sent = (peer, 5000), "/api/view_copy?what=home", None

    def do_GET(self):
        return None

    def do_POST(self):
        return None

    def _send(self, code, out):
        self.sent = (code, out)


V.install(Route, origin_ok=lambda h: True, token_ok=lambda h: True,
          read_body=lambda h: b'{"do": "preview"}')
for method in ("do_GET", "do_POST"):
    phone = Route("100.64.0.9")
    getattr(phone, method)()
    check(f"another device is refused ({method})",
          phone.sent[0] == 403 and phone.sent[1].get("pc_only") is True, phone.sent)
here = Route("127.0.0.1")
here.do_GET()
check("this PC is answered", here.sent[0] == 200, here.sent)

first = lines[0]["n"]
pots = by["Put them by the sout"]["n"]
code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": []})
check("nothing ticked, no card", code == 400 and not CARDS, out)
code, out = post(do="make", **{"for": "", "kind": "chat", "id": CID, "picks": [first]})
check("a copy needs a name of who it is for", code == 400 and not CARDS, out)
code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [tool_answer["n"]]})
check("a locked line cannot be forced in", code == 409 and not CARDS and not made(), out)
code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [999]})
check("a tick on a line that is not there is refused", code == 409 and not CARDS, out)

ANSWER["yes"] = False
code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first]})
_c, res = get(what="result")
check("a no on the card writes nothing", code == 200 and not made() and "said no" in res["said"]
      and not res["passphrase"] and not V.copies(), res)
ANSWER.update(yes=True, tier="auto")
post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first]})
check("a yes that was not an ask card writes nothing", not made(), made())
ANSWER["tier"] = "ask"
CARDS.clear()

code, pre = post(do="preview", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first, first + 1, pots]})
check("the preview shows exactly the ticked lines", code == 200 and len(pre["items"]) == 3 and not CARDS, pre)
code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first, first + 1, pots]})
card = CARDS[0][2]
check("one card, listing each item and that it cannot be taken back",
      code == 200 and len(CARDS) == 1 and CARDS[0][0] == "make_view_copy" and card.count("\n- ") == 3
      and "cannot be taken back" in card and "Sam" in card, card)
_c, res = get(what="result")
phrase = res["passphrase"]
_c, again = get(what="result")
check("the passphrase is shown once", len(phrase.split()) == 6 and again["passphrase"] == ""
      and res["file"] == made()[0].name, (res, again))
page = made()[0].read_text(encoding="utf-8")
check("the file name says nothing about who or what", re.fullmatch(r"view-copy-[\d-]+-[0-9a-f]{6}\.html", res["file"]),
      res["file"])
check("nothing readable is in the file", not any(w in page for w in
      ("tomatoes", "south wall", "Sam", "SECRETMAILWORDS", "Part of a chat")), "")
kept = "".join(p.read_text(encoding="utf-8", errors="replace")
               for p in (TMP / "config").iterdir() if p.is_file() and p.suffix in (".json", ".jsonl", ".log"))
check("the passphrase and the words are in no record", phrase not in kept and "tomatoes" not in kept, kept)
rows = V.copies()
check("the list of copies holds who, when and how many, not words",
      len(rows) == 1 and rows[0]["for"] == "Sam" and rows[0]["count"] == 3 and "title" not in rows[0], rows)


def unlock(html: str, words: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = json.loads(base64.b64decode(re.search(r'id="data">([^<]+)<', html).group(1)))
    key = hashlib.pbkdf2_hmac("sha256", V.normal(words).encode(), base64.b64decode(d["salt"]), d["rounds"], 32)
    return json.loads(AESGCM(key).decrypt(base64.b64decode(d["iv"]), base64.b64decode(d["data"]), None)), d


doc, d = unlock(page, "  " + phrase.upper().replace(" ", "-"))
check("the right words open it, however they are typed", [i["text"] for i in doc["items"]]
      == [lines[0]["text"], lines[1]["text"], "Put them by the south wall."] and doc["to"] == "Sam", doc)
check("600,000 rounds and a new salt", d["rounds"] >= 600_000 and len(base64.b64decode(d["salt"])) == 16, d["rounds"])
everything = json.dumps(doc)
check("unticked and locked lines are not in it",
      not any(w in everything for w in ("SECRETMAILWORDS", "My password", "blood pressure", "Users")), everything)
try:
    unlock(page, "wrong words entirely here now ok")
    opened = True
except Exception:
    opened = False
check("the wrong words open nothing", not opened)

# The page may load nothing and run only its own script.
policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page).group(1)
script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
sha = lambda t: base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()  # noqa: E731
check("the file's own policy blocks all loading and any other script",
      "default-src 'none'" in policy and f"'sha256-{sha(script)}'" in policy and f"'sha256-{sha(style)}'" in policy
      and "unsafe" not in policy, policy)
outside = re.sub(r"<script.*?</script>|<style>.*?</style>", "", page, flags=re.S)
check("no link, picture or address is loaded by the file", not re.search(r"(src|href)=|https?://", outside), outside)
check("words are only ever put on screen as text", "innerHTML" not in script and "textContent" in script
      and "fetch(" not in script and "XMLHttpRequest" not in script)

code, out = post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first]})
page2 = [p for p in made() if p.name != res["file"]][0].read_text(encoding="utf-8")
_c, res2 = get(what="result")
check("a second copy has its own salt and words", unlock(page2, res2["passphrase"])[1]["salt"] != d["salt"]
      and res2["passphrase"] != phrase)

# The viewer's own script, run with a stand-in page.
node = shutil.which("node")
if node:
    harness = TMP / "harness.js"
    harness.write_text("""
const fs=require('fs');const [,,file,words]=process.argv;
const html=fs.readFileSync(file,'utf8');
const script=html.match(/<script>([\\s\\S]*?)<\\/script>/)[1];
const data=html.match(/id="data">([^<]+)</)[1];
const made=[];
function node(tag){const n={tag,children:[],textContent:'',value:'',hidden:false,handlers:{},
 appendChild(c){this.children.push(c);return c},setAttribute(){},addEventListener(e,f){this.handlers[e]=f}};made.push(n);return n}
const ids={data:node('script'),words:node('input'),open:node('button'),say:node('p'),copy:node('main'),lock:node('div')};
ids.data.textContent=data;ids.words.value=words;ids.copy.hidden=true;
global.window=globalThis;global.document={getElementById:i=>ids[i],createElement:node};
eval(script);
ids.open.handlers.click();
setTimeout(()=>{process.stdout.write(JSON.stringify({open:!ids.copy.hidden,say:ids.say.textContent,
 text:made.map(n=>n.textContent).filter(Boolean)}))},4000);
""", encoding="utf-8")

    def browser(words):
        got = subprocess.run([node, str(harness), str(TMP / "out" / res["file"]), words],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        return json.loads(got.stdout or "{}"), got.stderr

    ok, err = browser(phrase.upper())
    check("the file's own script opens it with the right words", ok.get("open") is True
          and "Put them by the south wall." in ok["text"] and doc["opening"] in ok["text"], (ok, err))
    no, err = browser("not the right words at all")
    check("the file's own script shows nothing for wrong words", no.get("open") is False
          and "did not open" in no["say"] and not any("south wall" in t for t in no["text"]), (no, err))
    broken = json.loads(base64.b64decode(re.search(r'id="data">([^<]+)<', page).group(1)))
    raw = bytearray(base64.b64decode(broken["data"]))
    raw[5] ^= 1
    broken["data"] = base64.b64encode(bytes(raw)).decode()
    bad = page.replace(re.search(r'id="data">([^<]+)<', page).group(1),
                       base64.b64encode(json.dumps(broken).encode()).decode())
    (TMP / "out" / res["file"]).write_text(bad, encoding="utf-8")
    no, err = browser(phrase)
    check("one changed byte shows nothing", no.get("open") is False, (no, err))
else:
    print("skip  Node is not installed, so the file's own script was not run")

# --- chats that never go in ------------------------------------------------------------
said.clear()
say("I want to hurt myself and end my life", "I'm here. You matter.", cid="c-" + "b" * 20)
_c, home = get(what="home")
check("a chat titled A difficult moment is never offered", [c["id"] for c in home["chats"]] == [CID], home["chats"])
code, out = get(what="chat", id="c-" + "b" * 20)
check("and cannot be opened by its id", code == 404, out)

# --- hidden lists --------------------------------------------------------------------
real = H._private_view
H._private_view = lambda: {"locked": True, "why": "locked"}
check("hidden private lists: nothing is listed, shown or made",
      get(what="home")[0] == 423 and get(what="chat", id=CID)[0] == 423
      and post(do="make", **{"for": "Sam", "kind": "chat", "id": CID, "picks": [first]})[0] == 423)
H._private_view = real

# --- a Story desk person -----------------------------------------------------------------
import jarvis_story_desk as D  # noqa: E402

BOX = TMP / "Documents"
ROOT = BOX / "Family stories"
ROSA = ROOT / "Rosa"
(ROSA / "writing").mkdir(parents=True)
D.root = lambda must=True: ROOT
D._inside = lambda p: Path(p)
(ROSA / D.NOTES_FILE).write_text(json.dumps({"share": "us", "care": [
    {"kind": "unwritten", "words": "the hospital winter"}, {"kind": "avoid", "words": "the old farm"}]}),
    encoding="utf-8")
(ROSA / "writing" / "The bakery.md").write_text("Bread every morning at the bakery.", encoding="utf-8")
(ROSA / "writing" / "Winter.md").write_text("That hospital winter was long.", encoding="utf-8")
(ROSA / "writing" / "Fields.md").write_text("We walked past the farm.", encoding="utf-8")
_c, home = get(what="home")
check("the person is offered", [p["name"] for p in home["people"]] == ["Rosa"], home["people"])
pid = home["people"][0]["id"]
_c, person = get(what="person", id=pid)
page_by = {p["title"]: p for p in person["pages"]}
check("a page touching Hear it, don't write it is locked",
      "hear and not write" in page_by["Winter"]["locked"] and not page_by["Winter"]["text"], page_by["Winter"])
check("a page touching Don't bring it up is warned",
      any("leave alone" in w for w in page_by["Fields"]["warnings"]), page_by["Fields"])
check("a rough page carries a warning", any("rough" in w for w in page_by["The bakery"]["warnings"]))
bread = page_by["The bakery"]["id"]
CARDS.clear()
code, out = post(do="make", **{"for": "Sam", "kind": "person", "id": pid, "picks": [bread]})
check("Just the two of us blocks a copy for anyone else", code == 409 and "Just the two of us" in out["said"]
      and not CARDS, out)
code, out = post(do="make", **{"for": "Rosa", "kind": "person", "id": pid, "picks": [bread], "to_them": True})
check("a copy for the person themselves is allowed", code == 200 and len(CARDS) == 1, out)
data = json.loads((ROSA / D.NOTES_FILE).read_text(encoding="utf-8"))
data["share"] = "family"
(ROSA / D.NOTES_FILE).write_text(json.dumps(data), encoding="utf-8")
CARDS.clear()
code, out = post(do="make", **{"for": "Sam", "kind": "person", "id": pid, "picks": [bread]})
check("otherwise it asks whether they agreed", code == 409 and "agreed" in out["said"] and not CARDS, out)
code, out = post(do="make", **{"for": "Sam", "kind": "person", "id": pid, "picks": [bread], "agreed": True})
check("and the card records the answer", code == 200 and "Rosa has agreed" in CARDS[0][2]
      and "Page: The bakery" in CARDS[0][2], CARDS)
code, out = post(do="make", **{"for": "Sam", "kind": "person", "id": pid,
                               "picks": [page_by["Winter"]["id"]], "agreed": True})
check("a locked page cannot be forced in", code == 409 and "can't go in" in out["said"], out)

check("no chat phrase or model tool can make a copy",
      all("jarvis_view_copy" not in (BACKEND / f).read_text(encoding="utf-8", errors="replace")
          for f in ("jarvis_quick.py", "jarvis_agent.py") if (BACKEND / f).is_file()))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
