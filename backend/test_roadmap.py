"""jarvis_roadmap.py: the parser, the chat phrases, and the write-back card."""
import base64
import os
import re
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _where  # noqa: F401,E402  - the backend under test, like every suite

# A private settings folder, and no real chat store or schedule.
os.environ.setdefault("JARVIS_CONFIG_DIR", tempfile.mkdtemp(prefix="jarvis-roadmap-test-cfg-"))

import jarvis_roadmap as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILS.append(name)


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


ENTRY = """---
title: Price tracking
status: in-progress
area: shopping
aliases: price watch
updated: 2026-12-16
---

# Price tracking

## What Mark asked

Follow one price.

## Where it stands

Built.

## Open decisions

- Which shops?

## Links

- [PR](https://example.com/1)
- [bad](javascript:alert(1))
"""

PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x05tEXtplaceXXXX" +
       b"\x00\x00\x00\x00IEND\xaeB`\x82")


def yes(action, detail, prompt):
    return types.SimpleNamespace(allowed=True, outcome="approved", tier="ask")


def no(action, detail, prompt):
    return types.SimpleNamespace(allowed=False, outcome="denied", tier="ask")


def now(fn):
    fn()


# -------- parser and phrases
e = R.parse_entry("price-tracking", ENTRY)
check("an entry parses", e and e["status"] == "in-progress" and e["decisions"] == ["Which shops?"])
check("only web links are kept", [x["url"] for x in e["links"]] == ["https://example.com/1"])
check("a file with no status is not an idea", R.parse_entry("x", "# hello") is None)

IDEAS = [dict(e, attachments=[], pending=False)]


def said(text):
    return R.parse(text, ideas=lambda: IDEAS)


for text, want in [
    ("what's planned for voice?", ("list", {"status": "planned", "topic": "voice"})),
    ("what is in progress?", ("list", {"status": "in-progress", "topic": None})),
    ("show me the roadmap", ("list", {"status": None, "topic": None})),
    ("tell me about the price tracking idea", ("show", {"name": "price tracking"})),
    ("show me the pictures for price watch", ("show", {"name": "price watch"})),
    ("add this idea to the roadmap: a shopping list", ("add", {"text": "a shopping list"})),
    ("add this idea: a shopping list", None),
    ("add this to the roadmap: dark mode", ("add", {"text": "dark mode"})),
    ("mark price tracking done", ("status", {"name": "price tracking", "status": "done"})),
    ("move price watch to in progress", ("status", {"name": "price watch", "status": "in-progress"})),
]:
    check("phrase: " + text, said(text) == want, said(text))
for text in ["mark milk as done", "what's planned for today?", "move the meeting to Friday",
             "show me the pictures for my holiday", "set a timer"]:
    check("not the roadmap's: " + text, said(text) is None, said(text))

# -------- files are cleaned
name, data = R.clean_file("..\\..\\holiday.png", PNG)
check("a picture keeps a safe name", name == "holiday.png", name)
check("a picture loses its text notes", b"place" not in data and data.endswith(b"IEND\xaeB`\x82"))
for bad_name, bad in [("run.exe", b"x"), ("notes.txt", b"key ghp_" + b"a" * 36)]:
    try:
        R.clean_file(bad_name, bad)
        check("refused: " + bad_name, False)
    except R.Refused:
        check("refused: " + bad_name, True)

# -------- a real repository: read, card, push
with tempfile.TemporaryDirectory(prefix="jarvis-roadmap-test-") as tmp:
    origin, work = Path(tmp) / "origin.git", Path(tmp) / "work"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(origin), str(work)], check=True, capture_output=True)
    for k, v in (("user.email", "t@example.com"), ("user.name", "t"), ("core.autocrlf", "false")):
        git(work, "config", k, v)
    (work / "docs/roadmap").mkdir(parents=True)
    (work / "docs/roadmap/price-tracking.md").write_text(ENTRY, encoding="utf-8", newline="\n")
    git(work, "add", "-A")
    git(work, "commit", "-m", "seed")
    git(work, "push", "origin", "HEAD:main")
    git(work, "checkout", "-q", "-B", "main")
    os.environ[R.REPO_ENV] = str(work)

    check("the list reads", "Price tracking" in R.chat_list("in-progress"))
    check("a topic narrows it", "Nothing" in R.chat_list("in-progress", "voice"))

    change = R.plan_add("Dark mode for the widget https://example.com/x", [("shot.png", PNG)])
    card = R.card_words(change)
    check("the card names the idea, link, file, branch and that it is public",
          all(w in card for w in ("Dark mode for the widget", "https://example.com/x",
                                  "shot.png", R.BRANCH, "public")), card)

    R.request(change, gate=no, spawn=now)
    check("a no pushes nothing", git(origin, "branch", "--list", R.BRANCH) == "")
    auto = R.request(change, spawn=now,
                     gate=lambda *a: types.SimpleNamespace(allowed=True, outcome="auto", tier="auto"))
    check("an automatic allow is not a yes", git(origin, "branch", "--list", R.BRANCH) == "", auto)

    head, status_before = git(work, "rev-parse", "HEAD"), git(work, "status", "--porcelain")
    say = R.request(change, gate=yes, spawn=now)
    check("a yes pushes to the Atlas branch", "Done" in say and git(origin, "branch", "--list", R.BRANCH), say)
    check("main is untouched", git(origin, "rev-parse", "main") == head)
    check("the owner's checkout is untouched",
          git(work, "rev-parse", "HEAD") == head and git(work, "status", "--porcelain") == status_before)
    index = git(origin, "show", R.BRANCH + ":docs/roadmap/README.md")
    check("the index lists both ideas", "Price tracking" in index and "Dark mode" in index)
    seen = {i["slug"]: i for i in R.load()}
    check("the unmerged idea shows, marked waiting",
          seen.get("dark-mode-for-the-widget", {}).get("pending") is True, list(seen))
    code, out = R.read_file("dark-mode-for-the-widget", "shot.png")
    check("its picture can be read", code == 200 and base64.b64decode(out["data"]).startswith(b"\x89PNG"))
    check("a path outside the folder is refused",
          R.read_file("dark-mode-for-the-widget", "../../price-tracking.md")[0] == 404)

    say = R.request(R.plan_status("price tracking", "done"), gate=yes, spawn=now)
    moved = git(origin, "show", R.BRANCH + ":docs/roadmap/price-tracking.md")
    check("a second change stacks on the first", "status: done" in moved
          and git(origin, "show", R.BRANCH + ":docs/roadmap/dark-mode-for-the-widget.md"), say)

    stale = {"kind": "status", "slug": "price-tracking", "title": "Price tracking",
             "old": "in-progress", "new": "idea", "lines": ["x"]}
    check("a card made before the idea changed does nothing",
          "changed since" in R.request(stale, gate=yes, spawn=now))

    # merged by squash, branch left behind: the next push must not be a force push
    git(work, "fetch", "-q", "origin")
    git(work, "merge", "--squash", "origin/" + R.BRANCH)
    git(work, "commit", "-m", "squash")
    git(work, "push", "origin", "HEAD:main")
    say = R.request(R.plan_add("Another one"), gate=yes, spawn=now)
    check("after a squash merge it still pushes", "Done" in say, say)

    # -------- through the chat door
    reply = Q.answer_turn({"messages": [{"role": "user", "provenance": "typed",
                                         "content": "what is in progress?"}]})
    check("chat answers from the roadmap", reply is not None and reply.intent == "roadmap",
          reply and reply.reply)
    private = Q.answer_turn({"private": True, "messages": [{"role": "user", "provenance": "typed",
                                                            "content": "add this idea to the roadmap: secret"}]})
    check("a private chat adds nothing",
          private is None or "secret" not in git(origin, "show", R.BRANCH + ":docs/roadmap/README.md"))
    asked = []
    R._gate = lambda a, d, p: asked.append((a, d)) or no(a, d, p)
    reply = Q.answer_turn({"messages": [{"role": "user", "provenance": "typed",
                                         "content": "add this idea to the roadmap: a photo wall",
                                         "attachment": {"name": "wall.txt", "mime": "text/plain",
                                                        "size": 2, "data": "aGk="}}]})
    check("an attached file reaches the card", reply is not None and asked
          and any("wall.txt" in f for f in asked[0][1]["files"]), reply and reply.reply)

# -------- a topic button's name works in chat too
ROOT = Path(__file__).resolve().parent.parent
if (ROOT / R.DIR).is_dir():
    os.environ[R.REPO_ENV] = str(ROOT)
    check("asking for a topic by its button name lists it",
          "Nothing on the roadmap" not in R.chat_list(None, "Everyday life"))
    os.environ.pop(R.REPO_ENV)

# -------- what is built and tested: the checked-in record is honest
ROOT = Path(__file__).resolve().parent.parent

# -------- every idea file is shown, and has a topic button
if (ROOT / R.DIR).is_dir():
    files = [p for p in (ROOT / R.DIR).glob("*.md") if p.name != "README.md"]
    parsed = {p.name: R.parse_entry(p.stem, p.read_text(encoding="utf-8")) for p in files}
    check("no idea file is hidden by a status the screens do not know",
          all(parsed.values()), sorted(n for n, e in parsed.items() if not e))
    check("every idea's area has a topic",
          all(R.topic_of(e["area"]) != "other" for e in parsed.values() if e),
          sorted(n for n, e in parsed.items() if e and R.topic_of(e["area"]) == "other"))
if (ROOT / R.STATUS_FILE).is_file():
    record = json.loads((ROOT / R.STATUS_FILE).read_text(encoding="utf-8"))
    features, tools = R._catalogue()
    ids = {f["id"] for f in features}
    check("every record names a real feature", not set(record["features"]) - ids,
          set(record["features"]) - ids)
    check("every record names a real tool", not set(record["tools"]) - set(tools),
          set(record["tools"]) - set(tools))
    rows = [row for kind in ("features", "tools") for seen in record[kind].values()
            for device, row in seen.items()]
    check("every record has a known result, a date and a source that exists",
          all(r["result"] in R.RESULTS and re.match(r"\d{4}-\d\d-\d\d$", r["date"])
              and (ROOT / r["source"].split()[0].rstrip(";")).is_file() for r in rows))
    view_ = R.testing_status(ROOT)
    check("nothing without a record counts as tried",
          view_["ok"] and view_["totals"]["tried"]
          == sum(1 for r in view_["rows"] if r["pc"] or r["phone"]))
    check("asking in chat or Live finds it", R.parse("what has been tested?") == ("tested", {}))

    shaped = Path(tempfile.mkdtemp(prefix="roadmap-shape-"))
    (shaped / "docs" / "testing").mkdir(parents=True)
    one = ([{"id": "typing", "title": "Typing"}], [])
    wrong = []
    for bad in ('{"features": [1]}', '{"features": {"typing": "x"}}', '{"live": [1]}',
                '{"live": {"tap": [1]}}', '{"features": {"typing": {"pc": {"result": [1]}}}}'):
        (shaped / "docs" / "testing" / "field-status.json").write_text(bad, encoding="utf-8")
        try:
            got = R.testing_status(shaped, one)
            if not got["ok"] or got["totals"]["tried"]:
                wrong.append(bad)
        except Exception as exc:  # noqa: BLE001
            wrong.append("%s: %r" % (bad, exc))
    check("a record of the wrong shape reads as not tried, never a crash", not wrong, wrong)

    failed = {"result": "failed", "date": "2026-01-01", "source": "x", "note": "x"}
    real, R.testing_status = R.testing_status, lambda *a, **k: {
        "ok": True, "checked": "2026-01-01", "totals": {"all": 10, "tried": 10, "passed": 0, "trouble": 10},
        "rows": [{"title": "F%d" % n, "pc": failed, "phone": None} for n in range(10)]}
    try:
        said = R.chat_status()
    finally:
        R.testing_status = real
    check("a long list of failures says how many it left out", "and 2 more." in said, said)

print()
print("FAILED: %s" % FAILS if FAILS else "all roadmap checks passed")
sys.exit(1 if FAILS else 0)
