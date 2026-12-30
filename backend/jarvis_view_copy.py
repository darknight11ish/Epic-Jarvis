"""jarvis_view_copy.py - "View copy": one locked file that shows someone what you
ticked (docs/SHARING-VIEW-ONLY-DESIGN.md, option A; the owner's choice of
2026-12-25: the sealed copy first, chats ticked message by message).

The person picks ONE thing - one chat, or one person on the Story desk - ticks
the messages or pages, and says who it is for. One approval card lists every
item. After the yes, a single HTML file is written: the ticked words, frozen,
scrambled with AES-256-GCM under a key made from a six-word passphrase
(PBKDF2-SHA256, 600,000 rounds, a new salt each time). The passphrase is shown
once and kept nowhere. Atlas sends nothing; the person sends the file.

What can never go in, whatever is ticked: answers from a turn that ran any
tool (email, files, web, a memory search) or was written with something Atlas
has saved about the person (recalled facts, the about-you card, project notes,
an answer quoting a saved list), answers where Atlas kept no note of which
(chats from before this was recorded), anything that looks like a password or
key, a file path or this PC's name or address, chats titled "A difficult
moment", support and chatbot records, and Story pages with words from a "Keep
out" moment or a "Hear it, don't write it" note. There is no model tool and no
chat phrase that makes a copy: only the person's own press on the screen.

Only this PC can list, preview, make or collect the passphrase. A phone or any
other paired device is refused.

Once someone has opened the file it cannot be taken back. The screen and the
card say so.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import json
import os
import re
import secrets
import platform
import threading
import time
import urllib.parse
from pathlib import Path

PATH = "/api/view_copy"
PC_ONLY = "View copies can only be made on the PC itself."
ACTION = "make_view_copy"
ROUNDS = 600_000
WORDS_IN_PASSPHRASE = 6
MAX_PICKS = 500
MAX_CHARS = 600_000
FOR_MAX = 60
COPIES_KEPT = 200
#: A passphrase nobody has read is dropped after this long.
PASSPHRASE_SECONDS = 15 * 60
OPENING = "Private. Please don't pass it on. People remember things differently."

_LOCK = threading.RLock()
_CARD: dict = {"busy": False, "said": "", "file": "", "passphrase": "", "at": 0.0}
#: Test seams: "gate" (action, details, prompt) -> verdict, "spawn" (fn), "out" (folder).
_SEAMS: dict = {"gate": None, "spawn": None, "out": None}

WARNINGS = {"health": "mentions health", "money": "mentions money", "identity": "mentions who someone is",
            "special": "mentions a sensitive topic", "location": "mentions a place or address",
            "other_people": "mentions other people"}
#: Words and marks that start a sentence are never offered as a name.
_NOT_NAMES = frozenset((
    "I January February March April May June July August September October November December "
    "Monday Tuesday Wednesday Thursday Friday Saturday Sunday The A An And But So Then She He They "
    "We You It Atlas Jarvis God Yes No Ok Okay").split())
_PATHS = re.compile(r"[A-Za-z]:\\|\\\\[\w.$-]+\\|(?<![\w/])/(?:home|users|Users|mnt|etc|var)/"
                    r"|(?<!\d)(?:192\.168|10\.\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])|"
                    r"172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?!\d)")


class Refused(Exception):
    def __init__(self, said: str, code: int = 400):
        super().__init__(said)
        self.said, self.code = said, code


def _config_dir() -> Path:
    env = os.environ.get("JARVIS_CONFIG_DIR") or os.environ.get("OPENJARVIS_CONFIG_DIR")
    return Path(env) if env else Path.home() / ".openjarvis"


def out_dir() -> Path:
    if _SEAMS["out"]:
        return Path(_SEAMS["out"])
    env = os.environ.get("JARVIS_VIEW_COPY_DIR")
    return Path(env) if env else Path.home() / "Documents" / "Atlas view copies"


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:                                       # noqa: BLE001
        pass


# --------------------------------------------------------------------------
#   What may go in, and what a line is warned about
# --------------------------------------------------------------------------

def never(text: str) -> str:
    """Why these words can never go into a copy, or ''."""
    try:
        import jarvis_scrub
        if jarvis_scrub.find_secret(text):
            return "This looks like it has a password or key in it."
        import jarvis_sensitive
        if "credentials" in jarvis_sensitive.patterns(text).get("categories", []):
            return "This looks like it has a password or code in it."
    except Exception:                                       # noqa: BLE001
        return "This could not be checked for passwords, so it stays out."
    if _PATHS.search(text):
        return "This has a file location or a PC address in it."
    host = platform.node()
    if len(host) > 3 and re.search(r"(?<![\w-])" + re.escape(host) + r"(?![\w-])", text, re.I):
        return "This has your PC's name in it."
    return ""


def warnings(text: str) -> list:
    try:
        import jarvis_sensitive
        cats = jarvis_sensitive.patterns(text).get("categories", [])
    except Exception:                                       # noqa: BLE001
        return ["could not be checked, so read it closely"]
    return [WARNINGS[c] for c in cats if c in WARNINGS]


def names_in(texts) -> list:
    """Capitalised words in the middle of a sentence: a plain guess at who is named. It misses some."""
    out: list = []
    for text in texts:
        for m in re.finditer(r"(?<=[a-z0-9,;:] )([A-Z][a-z]{2,})\b", text):
            if m.group(1) not in _NOT_NAMES and m.group(1) not in out:
                out.append(m.group(1))
    return out[:30]


# --------------------------------------------------------------------------
#   One chat
# --------------------------------------------------------------------------

def _log():
    import jarvis_chat_log
    return jarvis_chat_log._log()


def chats() -> list:
    import jarvis_chat_log as H
    got = _log().list(limit=200)
    out = []
    for row in got.get("conversations") or []:
        if row.get("kind", "chat") not in H.CONTINUABLE or row.get("title") == H.CRISIS_TITLE:
            continue
        out.append({"id": row.get("id"), "title": row.get("title") or "A chat",
                    "updated": row.get("updated") or 0, "turns": row.get("turns") or 0})
    return out


def chat_lines(cid) -> dict:
    """Every message of one chat, each either tickable or locked with its reason."""
    import jarvis_chat_log as H
    conv = _log().get(cid)
    if not conv or conv.get("kind", "chat") not in H.CONTINUABLE or conv.get("title") == H.CRISIS_TITLE:
        raise Refused("That chat can't go into a copy.", 404)
    lines, tool_turn, seen_tool = [], False, False
    for t in conv.get("turns") or []:
        role, text = t.get("role"), str(t.get("text") or "")
        if role == "user":
            tool_turn = bool(t.get("read_outside"))
        elif role != "assistant":
            continue
        locked, warn = "", []
        saved = t.get("used_saved")
        if role == "assistant" and tool_turn:
            locked = "This answer used a tool (email, files, web or memory), so it can't go in."
        elif role == "assistant" and saved is True:
            locked = ("This answer used a tool or something Atlas has saved about you, "
                      "so it can't go in.")
        elif role == "assistant" and saved is not False:
            locked = "Atlas kept no note of what went into this answer, so it can't go in."
        elif text == "(this line could not be opened)":
            locked = "This line could not be opened."
        else:
            locked = never(text)
        if not locked:
            warn = warnings(text)
            if role == "assistant" and seen_tool:
                warn.append("may repeat private things from earlier in this chat")
            if role == "user" and t.get("provenance") in ("pasted", "shared", "clipboard"):
                warn.append("you pasted or shared this: check it is not from an email or file")
        seen_tool = seen_tool or tool_turn or (role == "assistant" and saved is not False)
        lines.append({"n": int(t.get("idx") or 0), "who": "You" if role == "user" else "Atlas",
                      "at": int(t.get("at") or 0), "text": text, "locked": locked, "warnings": warn})
    return {"id": cid, "title": conv.get("title") or "A chat", "lines": lines}


# --------------------------------------------------------------------------
#   One person on the Story desk
# --------------------------------------------------------------------------

def _desk():
    import jarvis_story_desk as D
    import jarvis_story_people as W
    return D, W


def people() -> list:
    D, _W = _desk()
    if not D.root(must=False):
        return []
    out = []
    for folder in D._person_dirs():
        try:
            notes = D._notes(folder)
        except D.Refused:
            continue
        out.append({"id": D._id("p", folder.name), "name": folder.name, "share": notes["share"],
                    "pages": len(D._page_files(folder))})
    return out


def person_pages(pid) -> dict:
    D, W = _desk()
    folder = D._person(pid)
    notes = D._notes(folder)
    pages = []
    for path in D._in_order(folder, notes):
        state = W.state_of(notes, path)
        row = {"id": D._id("g", path.name), "title": path.stem, "state": state["state"],
               "state_name": W.PAGE_STATES[state["state"]], "rough": state["state"] in ("rough", "working"),
               "text": "", "locked": "", "warnings": []}
        try:
            text = D._page_text(path)[0]
            row["locked"] = _page_locked(D, W, folder, notes, text)
        except D.Refused as exc:
            row["locked"], text = exc.said, ""
        if not row["locked"]:
            row["text"] = text
            row["warnings"] = warnings(text)
            if state["changed_since"]:
                row["warnings"].append("changed since it was read to them")
            if row["rough"]:
                row["warnings"].append("still a rough page: they have not read it")
            for _n, para in D.paragraphs(text):
                hit = W.touches(para, notes, ("avoid", "gently"))
                if hit:
                    row["warnings"].append("may touch something you noted to leave alone")
                    break
        pages.append(row)
    return {"id": pid, "name": folder.name, "share": notes["share"], "pages": pages}


def _page_locked(D, W, folder, notes, text: str) -> str:
    kept_out = [set(W._runs(words)) for _r, _i, words in W.out_lines(folder, notes)]
    for _n, para in D.paragraphs(text):
        if any(run & set(W._runs(para)) for run in kept_out):
            return "It has words from a moment you marked \"Keep out\"."
        if W.touches(para, notes, ("unwritten",)):
            return "It may touch something they asked you to hear and not write."
    return never(text) or never(folder.name)


# --------------------------------------------------------------------------
#   What would go in
# --------------------------------------------------------------------------

def _when(at: int) -> str:
    return _dt.datetime.fromtimestamp(at).strftime("%d %b %Y, %H:%M") if at else ""


def gather(body: dict) -> dict:
    """The exact contents of a copy, checked, from the ticks. Refuses anything that may not go in."""
    name = " ".join(str(body.get("for") or "").split())[:FOR_MAX]
    if not name:
        raise Refused("Say who the copy is for.")
    kind, picks = body.get("kind"), body.get("picks")
    if kind not in ("chat", "person"):
        raise Refused("Pick a chat or a person first.")
    if not isinstance(picks, list) or not picks:
        raise Refused("Tick at least one thing. Nothing is ticked for you.")
    if len(picks) > MAX_PICKS:
        raise Refused("That is too much for one copy. Make two.", 413)
    items, warned, consent = [], [], ""
    if kind == "chat":
        got = chat_lines(body.get("id"))
        by_n = {line["n"]: line for line in got["lines"]}
        if any(not isinstance(p, int) or isinstance(p, bool) or p not in by_n for p in picks):
            raise Refused("A ticked message is not there any more. Open the chat again.", 409)
        for n in sorted(set(picks)):
            line = by_n[n]
            if line["locked"]:
                raise Refused(f"One ticked message can't go in. {line['locked']}", 409)
            items.append({"heading": f"{line['who']} - {_when(line['at'])}".rstrip(" -"),
                          "text": line["text"], "label": f"{line['who']}: {_short(line['text'])}"})
            warned += line["warnings"]
        title, source = "Part of a chat", "Messages from a chat"
    else:
        got = person_pages(body.get("id"))
        by_id = {page["id"]: page for page in got["pages"]}
        if any(not isinstance(p, str) or p not in by_id for p in picks):
            raise Refused("A ticked page is not there any more. Open the list again.", 409)
        to_them = body.get("to_them") is True
        if got["share"] == "us" and not to_them:
            raise Refused(f"{got['name']}'s page says \"Just the two of us\", so a copy can only be for "
                          f"{got['name']}. Change that on the Story desk first.", 409)
        if not to_them:
            if body.get("agreed") is not True:
                raise Refused(f"Has {got['name']} agreed to this person seeing it? Answer that first.", 409)
            consent = f"You said {got['name']} has agreed to this person seeing it."
        for page in got["pages"]:
            if page["id"] not in picks:
                continue
            if page["locked"]:
                raise Refused(f"\"{page['title']}\" can't go in. {page['locked']}", 409)
            items.append({"heading": page["title"], "text": page["text"], "label": f"Page: {page['title']}"})
            warned += page["warnings"]
        title, source = f"Stories: {got['name']}", f"Story pages about {got['name']}"
    if sum(len(i["text"]) for i in items) > MAX_CHARS:
        raise Refused("That is too much for one copy. Make two.", 413)
    if never(name) or never(title):
        raise Refused("The name can't go in a copy. Use a plain name.")
    return {"for": name, "title": title, "source": source, "items": items, "consent": consent,
            "warnings": sorted(set(warned)), "names": names_in([i["text"] for i in items])}


def _short(text: str, limit: int = 60) -> str:
    one = " ".join(text.split())
    return one if len(one) <= limit else one[:limit - 3].rstrip() + "..."


def card_words(plan: dict) -> str:
    lines = [f"Make a view copy for {plan['for']}: one locked file on this PC, which you send yourself.",
             f"{plan['source']}. {len(plan['items'])} item{'' if len(plan['items']) == 1 else 's'}:"]
    lines += [f"- {item['label']}" for item in plan["items"]]
    if plan["warnings"]:
        lines.append("Check: some of it " + "; ".join(plan["warnings"]) + ".")
    if plan["names"]:
        lines.append("Names I noticed (I will miss some): " + ", ".join(plan["names"]) + ".")
    if plan["consent"]:
        lines.append(plan["consent"])
    lines.append("Once it is sent, this cannot be taken back. Atlas sends nothing.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The file
# --------------------------------------------------------------------------

#: 1,980 short, plain words.
_WORDS = tuple("""
able acid acorn acre actor adapt afraid again agent agree ahead aim air alarm album alert alike
alive alley allow almond alone along alpha also amber amount ample anchor angle ankle annual answer
ant apart apple april apron arch arena argue arm around arrow art ash aside ask aspect asset atlas
atom attic auction audit aunt author auto autumn avenue avoid awake award aware away awful axis baby
back bacon badge bag bake balance ball bamboo banana band banjo bank banner barber bare bargain bark
barn barrel base basic basil basin basket bat batch bath beach bead beak beam bean bear beard beast
beat beauty beaver bed bee beef beetle begin behave behind being bell belly below belt bench bend
berry best better beyond bicycle bid bike bill bind birch bird birth biscuit bitter black blade
blame blank blanket blast blaze blend bless blind blink bliss block bloom blossom blouse blue blunt
blush board boat body boil bold bolt bond bone bonus book boost boot border born borrow boss both
bother bottle bottom bounce bow bowl box boy bracket brain branch brand brass brave bread break
breeze brick bridge brief bright bring brisk broad broken bronze brook broom brother brown brush
bubble bucket buckle bud budget buffalo bug build bulb bulk bull bundle bunny burden burger burrow
burst bus bush busy butter button buyer buzz cabin cable cactus cage cake calf call calm camel
camera camp canal candle candy cane canoe canvas canyon cap capable capital captain car caramel
carbon card cargo carpet carrot carry cart carve case cash castle casual cat catalog catch cattle
caution cave cedar ceiling celery cellar cement census century cereal chain chair chalk champion
change chant chapel chapter charge charm chart chase cheap check cheek cheer cheese chef cherry
chess chest chew chick chief child chill chimney chin chip choice choose chorus chunk churn cider
cinema circle citizen city civil claim clam clap clarify claw clay clean clerk clever click client
cliff climb clinic clip clock close cloth cloud clover clown club clue clump cluster coach coal
coast coat cobra cocoa coconut code coffee coil coin collar colony column comb come comfort comic
common company concert conduct confirm coral cord core cork corn corner cost cotton couch cougar
country couple course cousin cover coyote crab crack cradle craft cram crane crash crater crawl
crayon cream credit creek crew cricket crisp critic crop cross crouch crowd crown cruise crumb
crunch crush cry crystal cube culture cup cupboard curious current curtain curve cushion custom
cycle dad daisy damp dance danger daring dash daughter dawn day deal debate decade december decide
deck declare decorate deer defense define degree delay deliver demand denim dentist deny depart
depend depth deputy derive desert design desk detail detect develop device devote diagram dial
diamond diary diesel diet differ digital dignity dilemma dinner dinosaur direct dirt discover dish
dismiss distance divide dizzy dock doctor document dog doll dolphin domain donate donkey donor door
dose double dove draft dragon drama drastic draw dream dress drift drill drink drip drive drop drum
dry duck dune during dust dutch duty dwarf dynamic eager eagle early earn earth easel east easy echo
ecology edge edit educate effort egg eight either elbow elder electric elegant element elephant
elevator elite else embark embody embrace emerald emerge emotion employ empower empty enable enact
end endless endorse enemy energy engage engine enhance enjoy enlist enough enrich enroll ensure
enter entire entry envelope episode equal equip era erase erode errand error erupt escape essay
essence estate eternal evening evidence evolve exact example excess exchange excite excuse execute
exercise exhaust exhibit exit exotic expand expect expire explain expose express extend extra eye
eyebrow fabric face faculty fade faint faith fall false fame family famous fan fancy fantasy farm
fashion father fatigue fault favorite feather feature february federal fee feed feel female fence
fern festival fetch fever few fiber fiction field fig figure file film filter final find fine finger
finish fire firm first fiscal fish fit fitness fix flag flame flash flat flavor flee flight flip
float flock floor flower fluid flush flute fly foam focus fog foil fold follow food foot force
forest forget fork fortune forum forward fossil foster found fox fragile frame frequent fresh friend
fringe frog front frost frown frozen fruit fuel fun funny furnace fury future gadget gain galaxy
gallery game gap garage garden garlic garment gas gasp gate gather gauge gaze general genius genre
gentle genuine gesture ghost giant gift giggle ginger giraffe girl give glacier glad glance glare
glass glide glimpse globe gloom glory glove glow glue goat goddess gold good goose gorilla gospel
gossip govern gown grab grace grain grant grape grass gravity great green grid grit grocery group
grow grunt guard guess guide guilt guitar gull gum gym habit hair half hammer hamster hand happy
harbor hard harsh harvest hat have hawk hazard hazel head health heart heavy hedge height hello
helmet help hen hero hidden high hill hint hip hire history hobby hockey hold hole holiday hollow
home honey hood hope horn horse hospital host hotel hour hover hub huge human humble humor hundred
hungry hunt hurdle hurry hurt husband hybrid ice icon idea identify ignore illegal image imitate
immense immune impact impose improve impulse inch include income increase index indicate indoor
industry infant inflict inform inhale inherit initial inject inner innocent input inquiry insect
inside inspire install intact interest into invest invite involve iron island isolate issue item
ivory jacket jaguar jar jazz jealous jeans jelly jewel job join joke journey joy judge juice jump
jungle junior junk just kangaroo keen keep ketchup key kick kid kidney kind kingdom kit kitchen kite
kitten kiwi knee knife knock know koala lab label labor ladder lady lake lamp language laptop large
later latin laugh laundry lava law lawn lawsuit layer lazy leader leaf learn leave lecture left leg
legal legend leisure lemon lend length lens leopard lesson letter level liberty library license life
lift light like limb limit link lion liquid list little live lizard load loan lobster local lock
logic lonely long loop lottery loud lounge love loyal lucky luggage lumber lunar lunch luxury lyrics
machine magic magnet maid mail main major make mammal man manage mandate mango mansion manual maple
marble march margin marine market marriage mask mass master match material math matrix matter
maximum maze meadow mean measure meat mechanic medal media melody melt member memory mention menu
mercy merge merit merry mesh message metal method middle midnight milk million mimic mind minimum
minor minute miracle mirror miss mistake mix mixed mixture mobile model modify mom moment monitor
monkey monster month moon moral more morning mosquito mother motion motor mountain mouse move movie
much muffin mule multiply muscle museum mushroom music must mutual myself mystery myth name napkin
narrow nation nature near neck need negative neglect neither nephew nerve nest net network neutral
never news next nice night noble noise nominee noodle normal north nose notable note nothing notice
novel now nuclear number nurse nut oak obey object oblige obscure observe obtain obvious occur ocean
october odor off offer office often oil okay old olive olympic omit once one onion online only open
opera opinion oppose option orange orbit orchard order ordinary organ orient original orphan ostrich
other outdoor outer output outside oval oven over own owner oxygen oyster ozone pact paddle page
pair palace palm panda panel panic panther paper parade parent park parrot party pass patch path
patient patrol pattern pause pave payment peace peanut pear peasant pelican pen penalty pencil
people pepper perfect permit person pet phone photo phrase physical piano picnic picture piece pig
pigeon pill pilot pink pioneer pipe pitch pizza place planet plastic plate play please pledge pluck
plug plunge poem poet point polar pole pond pony pool popular portion position possible post potato
pottery powder power practice praise predict prefer prepare present pretty prevent price pride
primary print priority private prize problem process produce profit program project promote proof
property prosper protect proud provide public pudding pull pulp pulse pumpkin punch pupil puppy
purchase purity purpose purse push put puzzle pyramid quality quantum quarter question quick quit
quiz quote rabbit raccoon race rack radar radio rail rain raise rally ramp ranch random range rapid
rare rate rather raven raw razor ready real reason rebel rebuild recall receive recipe record
recycle reduce reflect reform refuse region regret regular reject relax release relief rely remain
remember remind remove render renew rent reopen repair repeat replace report require rescue resemble
resist resource response result retire retreat return reunion reveal review reward rhythm rib ribbon
rice rich ride ridge right rigid ring ripple risk ritual rival river road roast robot robust rocket
romance roof rookie room rose rotate rough round route royal rubber rude rug rule run runway rural
saddle safe sail salad salmon salon salt salute same sample sand satisfy sauce sausage save say
scale scan scare scatter scene scheme school science scissors scorpion scout scrap screen script
scrub sea search season seat second secret section security seed seek segment select sell seminar
senior sense sentence series service session settle setup seven shadow shaft shallow share shed
shell sheriff shield shift shine ship shiver shock shoe shoot shop short shoulder shove shrimp shrug
shuffle shy sibling sick side siege sight sign silent silk silly silver similar simple since sing
siren sister situate six size skate sketch ski skill skin skirt skull slab slam sleep slender slice
slide slight slim slogan slot slow small smart smile smoke smooth snack snake snap sniff snow soap
soccer social sock soda soft solar soldier solid solution solve someone song soon sorry sort soul
sound soup source south space spare spatial spawn speak special speed spell spend sphere spice
spider spike spin spirit split spoil sponsor spoon sport spot spray spread spring spy square squeeze
squirrel stable stadium staff stage stairs stamp stand start state stay steak steel stem step stereo
stick still sting stock stomach stone stool story stove strategy street strike strong struggle
student stuff stumble style subject submit subway success such sudden suffer sugar suggest suit
summer sun sunny sunset super supply supreme sure surface surge surprise surround survey suspect
sustain swallow swamp swap swarm swear sweet swift swim swing switch sword symbol symptom syrup
system table tackle tag tail talent talk tank tape target task taste tattoo taxi teach team tell ten
tenant tennis tent term test text thank that theme then theory there they thing this thought three
thrive throw thumb thunder ticket tide tiger tilt timber time tiny tip tired tissue title toast
today toddler toe together token tomato tomorrow tone tongue tonight tool tooth top topic topple
torch tornado tortoise toss total tourist toward tower town toy track trade traffic tragic train
transfer trap trash travel tray treat tree trend trial tribe trick trigger trim trip trophy trouble
truck true truly trumpet trust truth try tube tuition tumble tuna tunnel turkey turn turtle twelve
twenty twice twin twist two type typical umbrella unable unaware uncle uncover under undo unfair
unfold unhappy uniform unique unit universe unknown unlock until unusual unveil update upgrade
uphold upon upper upset urban urge usage use used useful useless usual utility vacant vacuum vague
valid valley valve van vanish vapor various vast vault vehicle velvet vendor venture venue verb
verify version very vessel veteran viable vibrant victory video view village vintage violin virtual
visa visit visual vital vivid vocal voice void volcano volume vote voyage wage wagon wait walk wall
walnut want warm wash wasp waste water wave way wealth wear weasel weather web wedding weekend weird
welcome west wet whale what wheat wheel when where whip whisper wide width wife wild will win window
wine wing wink winner winter wire wisdom wise wish witness wolf woman wonder wood wool word work
world worry worth wrap wreck wrestle wrist write wrong yard year yellow you young youth zebra zero
zone zoo
""".split())


def passphrase() -> str:
    """Six words picked by the system's own randomness. About 65 bits, stretched by PBKDF2."""
    return " ".join(secrets.choice(_WORDS) for _ in range(WORDS_IN_PASSPHRASE))


def normal(phrase: str) -> str:
    """How a passphrase is read, here and in the file: small letters, one space between words."""
    return " ".join(w for w in re.split(r"[^a-z]+", str(phrase).lower()) if w)


_STYLE = """
:root{color-scheme:light dark}
body{font:16px/1.55 system-ui,Segoe UI,sans-serif;max-width:46rem;margin:0 auto;padding:1.2rem}
h1{font-size:1.4rem}h2{font-size:1.05rem;margin:1.6rem 0 .3rem}
input,button{font:inherit;padding:.55rem .7rem;border:1px solid #888;border-radius:.4rem}
input{width:100%;box-sizing:border-box;margin:.3rem 0}
.text{white-space:pre-wrap;overflow-wrap:anywhere}
.note{opacity:.75;font-size:.9rem}
[hidden]{display:none}
"""

_SCRIPT = """
"use strict";
(function(){
var $=function(id){return document.getElementById(id)};
function bytes(s){var b=atob(s),a=new Uint8Array(b.length);for(var i=0;i<b.length;i++)a[i]=b.charCodeAt(i);return a}
function normal(s){return s.toLowerCase().split(/[^a-z]+/).filter(Boolean).join(" ")}
function el(tag,text,cls){var e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function show(doc){
  var out=$("copy");out.textContent="";
  out.appendChild(el("h1",doc.title));
  out.appendChild(el("p","For "+doc.to+". Made "+doc.made+"."));
  out.appendChild(el("p",doc.opening));
  out.appendChild(el("p","The person who sent this cannot tell whether or when you open it.","note"));
  var list=el("ol"),parts=[];
  var find=el("input");find.type="search";find.placeholder="Search this copy";find.setAttribute("aria-label","Search this copy");
  doc.items.forEach(function(item,i){
    var li=el("li"),a=el("a",item.heading);a.href="#p"+i;li.appendChild(a);list.appendChild(li);
    var s=el("section");s.id="p"+i;s.appendChild(el("h2",item.heading));s.appendChild(el("div",item.text,"text"));
    parts.push({s:s,li:li,hay:(item.heading+" "+item.text).toLowerCase()});
  });
  out.appendChild(find);out.appendChild(list);
  parts.forEach(function(p){out.appendChild(p.s)});
  find.addEventListener("input",function(){var q=find.value.trim().toLowerCase();
    parts.forEach(function(p){var no=!!q&&p.hay.indexOf(q)<0;p.s.hidden=no;p.li.hidden=no})});
  $("lock").hidden=true;out.hidden=false;
}
async function unlock(){
  $("say").textContent="Opening. This takes a few seconds.";
  try{
    var d=JSON.parse(atob($("data").textContent.trim()));
    var raw=new TextEncoder().encode(normal($("words").value));
    var base=await crypto.subtle.importKey("raw",raw,"PBKDF2",false,["deriveKey"]);
    var key=await crypto.subtle.deriveKey({name:"PBKDF2",salt:bytes(d.salt),iterations:d.rounds,hash:"SHA-256"},base,{name:"AES-GCM",length:256},false,["decrypt"]);
    var plain=await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes(d.iv)},key,bytes(d.data));
    $("words").value="";
    show(JSON.parse(new TextDecoder().decode(plain)));
  }catch(e){
    $("say").textContent=(window.crypto&&crypto.subtle)?"Those words did not open it. Check them and try again. A changed or damaged file will not open either.":"This app cannot unlock the file. Open it in a web browser on a computer.";
  }
}
$("open").addEventListener("click",unlock);
$("words").addEventListener("keydown",function(e){if(e.key==="Enter")unlock()});
})();
"""


def _sha(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def build(doc: dict, phrase: str) -> str:
    """The whole file. Nothing readable about the content is outside the locked part, and the
    page is forbidden (by its own policy) from loading or sending anything."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    key = hashlib.pbkdf2_hmac("sha256", normal(phrase).encode("utf-8"), salt, ROUNDS, 32)
    sealed = AESGCM(key).encrypt(iv, json.dumps(doc, ensure_ascii=False).encode("utf-8"), None)
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    data = b64(json.dumps({"salt": b64(salt), "iv": b64(iv), "rounds": ROUNDS, "data": b64(sealed)}).encode("ascii"))
    policy = (f"default-src 'none'; script-src 'sha256-{_sha(_SCRIPT)}'; style-src 'sha256-{_sha(_STYLE)}'; "
              "base-uri 'none'; form-action 'none'")
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            '<meta name="referrer" content="no-referrer">\n'
            f'<title>Locked copy</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n'
            '<div id="lock">\n<h1>Locked copy</h1>\n'
            '<p>Type the six words you were given. Open this in a web browser; some file previews cannot unlock it.</p>\n'
            '<input id="words" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" '
            'aria-label="The six words">\n<button id="open" type="button">Open</button>\n<p id="say" role="status"></p>\n'
            '</div>\n<main id="copy" hidden></main>\n'
            f'<script type="application/octet-stream" id="data">{data}</script>\n'
            f'<script>{_SCRIPT}</script>\n</body>\n</html>\n')


def _write(plan: dict) -> tuple:
    """Builds and saves the file. (file name, passphrase)."""
    today = _dt.date.today().strftime("%d %B %Y")
    doc = {"title": plan["title"], "to": plan["for"], "made": today, "opening": OPENING,
           "items": [{"heading": i["heading"], "text": i["text"]} for i in plan["items"]]}
    phrase = passphrase()
    page = build(doc, phrase)
    folder = out_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # The file's name says nothing about who or what: only the day and a few random letters.
    for _ in range(5):
        name = f"view-copy-{_dt.date.today().isoformat()}-{secrets.token_hex(3)}.html"
        try:
            with open(folder / name, "x", encoding="utf-8", newline="\n") as handle:
                handle.write(page)
            return name, phrase
        except FileExistsError:             # those letters are taken: draw again
            continue
    raise OSError("no free name for the copy")


# --------------------------------------------------------------------------
#   The list of copies made: a record, not a recall button
# --------------------------------------------------------------------------

def _copies_path() -> Path:
    return _config_dir() / "view-copies.json"


def copies() -> list:
    try:
        got = json.loads(_copies_path().read_text(encoding="utf-8"))
        return [r for r in got if isinstance(r, dict)][-COPIES_KEPT:]
    except (OSError, ValueError):
        return []


def _record(plan: dict, name: str) -> None:
    # No chat title and no page words: chat history is kept encrypted, and this list is not.
    rows = copies() + [{"at": int(time.time()), "for": plan["for"], "what": plan["source"],
                        "count": len(plan["items"]), "file": name}]
    path = _copies_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[-COPIES_KEPT:], ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# --------------------------------------------------------------------------
#   The card
# --------------------------------------------------------------------------

def _yes(v) -> bool:
    return (getattr(v, "allowed", False) is True and getattr(v, "outcome", "approved") == "approved"
            and getattr(v, "tier", None) == "ask")


def make(body: dict) -> dict:
    """One approval card for one copy. The contents are fixed now, not when the card is answered."""
    plan = gather(body)
    with _LOCK:
        if _CARD["busy"]:
            raise Refused("A view copy card is already waiting. Answer that one first.", 409)
        _CARD.update(busy=True, said="Waiting for your yes on the approval card.", file="", passphrase="", at=0.0)
    card = card_words(plan)

    def decide():
        said, name, phrase = "It did not work out, so no file was made.", "", ""
        try:
            gate = _SEAMS["gate"]
            if gate is None:
                import jarvis_gate
                gate = lambda a, d, p: jarvis_gate.check(a, d, prompt=p)        # noqa: E731
            if _yes(gate(ACTION, {"text": card, "leaves_this_pc": False}, card)):
                name, phrase = _write(plan)
                _record(plan, name)
                _audit("view_copy_made", {"items": len(plan["items"]), "kind": plan["source"].split()[0]})
                said = f"Made {name} in your \"{out_dir().name}\" folder. Send it yourself."
            else:
                said = "You said no, or the card ran out, so no file was made."
        except Exception as exc:                            # noqa: BLE001
            said = f"It did not work out ({type(exc).__name__}), so no file was made."
        finally:
            with _LOCK:
                _CARD.update(busy=False, said=said, file=name, passphrase=phrase, at=time.time())

    try:
        (_SEAMS["spawn"] or (lambda fn: threading.Thread(target=fn, name="jarvis-view-copy-card",
                                                         daemon=True).start()))(decide)
    except Exception:                                       # noqa: BLE001
        with _LOCK:
            _CARD.update(busy=False, said="")
        raise Refused("The approval card could not be shown.", 503)
    return {"said": "Look for the approval card. Nothing is made until you say yes.", "waiting": True}


def result() -> dict:
    """Where the card got to. The passphrase is handed over ONCE, then forgotten."""
    with _LOCK:
        phrase = _CARD["passphrase"]
        if phrase and time.time() - _CARD["at"] > PASSPHRASE_SECONDS:
            phrase = ""
        _CARD["passphrase"] = ""
        return {"busy": _CARD["busy"], "said": _CARD["said"], "file": _CARD["file"], "passphrase": phrase,
                "folder": str(out_dir()) if _CARD["file"] else ""}


# --------------------------------------------------------------------------
#   The route: GET/POST /api/view_copy
# --------------------------------------------------------------------------

def _not_hidden() -> None:
    """While App lock hides the private lists, nothing is listed, shown or made."""
    import jarvis_chat_log as H
    if H._private_view()["locked"]:
        raise Refused("Your private lists are hidden. Press Show first.", 423)


def home() -> dict:
    out = {"chats": [], "people": [], "copies": list(reversed(copies())), "busy": _CARD["busy"],
           "for_max": FOR_MAX, "opening": OPENING, "notes": []}
    try:
        out["chats"] = chats()
    except Exception as exc:                                # noqa: BLE001
        out["notes"].append(f"Chats could not be listed ({type(exc).__name__}).")
    try:
        out["people"] = people()
    except Exception as exc:                                # noqa: BLE001
        out["notes"].append(f"The Story desk could not be read ({type(exc).__name__}).")
    return out


def view(query: dict) -> tuple:
    what = query.get("what") or "home"
    try:
        _not_hidden()
        if what == "home":
            return 200, {"ok": True, **home()}
        if what == "chat":
            return 200, {"ok": True, **chat_lines(query.get("id"))}
        if what == "person":
            return 200, {"ok": True, **person_pages(query.get("id"))}
        if what == "result":
            return 200, {"ok": True, **result()}
        return 404, {"ok": False, "said": "There is no such part of view copies."}
    except Exception as exc:                                # noqa: BLE001
        return _refusal(exc)


def handle_post(body) -> tuple:
    verb = body.get("do") if isinstance(body, dict) else None
    try:
        _not_hidden()
        if verb == "preview":
            plan = gather(body)
            return 200, {"ok": True, "title": plan["title"], "to": plan["for"], "opening": OPENING,
                         "items": [{"heading": i["heading"], "text": i["text"]} for i in plan["items"]],
                         "warnings": plan["warnings"], "names": plan["names"]}
        if verb == "make":
            return 200, {"ok": True, **make(body)}
        return 400, {"ok": False, "said": "That is not something view copies can do."}
    except Exception as exc:                                # noqa: BLE001
        return _refusal(exc)


def _refusal(exc: Exception) -> tuple:
    if isinstance(exc, Refused):
        return exc.code, {"ok": False, "said": exc.said}
    said, code = getattr(exc, "said", None), getattr(exc, "code", None)   # the Story desk's own refusals
    if isinstance(said, str) and isinstance(code, int):
        return code, {"ok": False, "said": said}
    if type(exc).__name__ == "KeyUnavailable":
        return 409, {"ok": False, "said": f"Chat history could not be opened: {exc}"}
    _audit("view_copy_stopped", {"error": type(exc).__name__})
    return 503, {"ok": False, "said": f"That did not work ({type(exc).__name__}). Nothing was made."}


def _from_this_pc(handler) -> bool:
    try:
        import jarvis_owner_check
        peer = (getattr(handler, "client_address", None) or ("",))[0]
        try:
            local = handler.connection.getsockname()[0]
        except Exception:                                   # noqa: BLE001
            local = None
        return bool(jarvis_owner_check.from_this_pc(peer, local))
    except Exception:                                       # noqa: BLE001
        return False  # cannot tell: refused


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Answers GET and POST /api/view_copy after the server's own checks."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_view_copy", False):
        return "  view copy  locked view copies (already on)"

    def _allowed_in(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if token_ok(self):
                if _from_this_pc(self):
                    return True
                self._send(403, {"ok": False, "said": PC_ONLY, "pc_only": True})
                return False
        except Exception:                                   # noqa: BLE001
            pass
        self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        return False

    def _mine(self):
        got = urllib.parse.urlsplit(str(getattr(self, "path", "") or ""))
        return got if got.path.rstrip("/") == PATH else None

    def do_GET(self):
        got = _mine(self)
        if not got:
            return get0(self)
        if not _allowed_in(self):
            return None
        code, out = view({k: v[-1] for k, v in urllib.parse.parse_qs(got.query).items()})
        return self._send(code, out)

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed_in(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:                            # noqa: BLE001
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        code, out = handle_post(body)
        return self._send(code, out)

    do_GET._jarvis_view_copy = True
    do_POST._jarvis_view_copy = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  view copy  locked view copies of what you tick (one card each, on this PC only)"
