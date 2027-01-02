#!/usr/bin/env python3
"""Atlas's own rules, asked about in chat (jarvis_rules.py).

    python3 -B backend/test_rules.py

Proves, with a throw-away settings folder and no model:
  * every rule's origin points at words that really stand in the file it names;
  * a rule never credits the owner when the record does not;
  * the owner's everyday questions reach the right rule, through the real matcher;
  * ordinary questions and orders are left alone;
  * "that rule" means the last one explained in the same chat, and nothing else;
  * a switch is read live, and one that cannot be read is said, not guessed.
"""
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_rules.py")
tmp = tempfile.mkdtemp(prefix="rules-")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = tmp

import jarvis_quick as Q  # noqa: E402
import jarvis_rules as R  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + ("" if ok or not detail else f"  {detail}"))
    (PASSED if ok else FAILS).append(label)


def flat(text):
    return re.sub(r"\s+", " ", text)


# ---- the origins are real ----
ROOT = HERE.parent
check("ids and titles are unique", len({r["id"] for r in R.RULES}) == len(R.RULES)
      == len({r["title"] for r in R.RULES}))
for r in R.RULES:
    path, words = r["evidence"]
    f = ROOT / path
    check(f"{r['id']}: its words stand in {path}",
          f.is_file() and flat(words) in flat(f.read_text(encoding="utf-8")), words)
    check(f"{r['id']}: a known kind of origin",
          r["origin"] in ("you", "picked", "check", "fixed", "platform", "unrecorded"))
    check(f"{r['id']}: in a listed group", r["group"] in dict(R.GROUPS))
for r in R.RULES:
    said = R.explain(r["id"])
    if r["origin"] == "check":
        check(f"{r['id']}: says it was not the owner's own request",
              "Not your own request" in said)
    if r["id"] not in R._WHY_RECORDED:
        check(f"{r['id']}: a worked-out reason is called likely", "The likely one" in said)
check("planned changes are never called built", all(
    "not built yet" in R.explain(i) for i in ("old_chats", "modes")))

# ---- the Rules tab shows these exact words, so they must not promise more ----
_temp = R.by_id("temporary")
_keys = R.by_id("keys")
_temp_words = (_temp["title"] + " " + _temp["what"]).lower()
_keys_words = _keys["what"].lower()
check("a temporary chat is not said to leave nothing behind",
      "leave nothing behind" not in _temp_words and "saves none" not in _temp_words)
check("... it says other local records may still note that a turn happened",
      "other local records may still note that a turn happened" in _temp_words)
check("a key is not said never to be written in a log",
      "never written in a log" not in _keys_words)
check("... its scrubbers are called a safety net, not a guarantee",
      "safety net, not a guarantee" in _keys_words)


# ---- the right rule for everyday questions ----
def rule_of(said):
    got = Q.match(said)
    return (got.f.get("id"), got.f.get("aspect")) if got and got.name == "own_rules" else None


for said, rid, aspect in (
        ("Why do corrections need my yes?", "corrections", "all"),
        ("why do you ask before changing a fact", "corrections", "all"),
        ("Where did the rule about old chats come from?", "old_chats", "origin"),
        ("who made the rule about bulk approval", "no_bulk", "origin"),
        ("when was the sensitive topics rule made", "sensitive", "origin"),
        ("when did I set the rule about old chats", "old_chats", "origin"),
        ("Hey Atlas, can you read my old chats?", "old_chats", "all"),
        ("why can't you read my old chats", "old_chats", "all"),
        ("tell me about the sensitive topics rule", "sensitive", "all"),
        ("can I change the rule about corrections", "corrections", "change"),
        ("why do you have a rule about public links", "no_tunnel", "why"),
        ("why can't I approve everything at once", "no_bulk", "all"),
        ("do you send my data to the cloud", "private_local", "all"),
        ("what is the rule about saving passwords", "secrets_ask", "all"),
        ("why don't you learn my mood", "mood", "all")):
    want = (rid, aspect)
    check(f"{said!r} -> {want}", rule_of(said) == want, rule_of(said))
for r in R.RULES:
    check(f"its own title finds {r['id']}", R.find(r["title"]) == r["id"])

for said in ("what are your rules", "What rules do you follow?", "list your privacy rules",
             "what are the five rules", "which rules can I change"):
    got = Q.match(said)
    check(f"{said!r} is about Atlas's rules", got is not None and got.name == "own_rules")

# ---- what it must leave alone ----
for said in ("what is the rule about offside in football", "what are the rules of chess",
             "explain the rule of thirds", "remember my old boss is called Dana",
             "send an email to Sam", "read my emails", "what are the house rules",
             "forget that I like jazz", "why do people keep old chats",
             "can you send my email to Sam", "delete my old chats",
             "what's the tax rule on health insurance",
             # Orders and other people's business: found by the feature's own audit.
             "can you save my mood as happy", "can you upload my files to the cloud",
             "can you send my email to the company", "do I need to approve all of these",
             "can you use my previous chat to write a summary",
             "will you read my old conversation with Sam aloud", "can you approve them all",
             "why did the company send my data to the cloud",
             "what does the 50/30/20 money rule do", "what is the rule about money laundering",
             "can you search old chats and read my email?", "can you search my old chats"):
    got = Q.match(said)
    check(f"{said!r} is not claimed", got is None or got.name != "own_rules")
check("'show my rules' is still the owner's own rules",
      Q.match("show my rules").name == "standing_rules")
check("'what rules do I have' is still the mode rules",
      Q.match("what rules do I have").name == "modes")

# ---- "that rule" ----
LAST = {"kind": "last", "aspect": "origin"}
check("with nothing before it, it asks which", "Which rule" in R.answer(LAST, "chat-a", 100.0))
R.answer({"kind": "rule", "id": "mood", "aspect": "all"}, "chat-a", 100.0)
check("then it means that rule", "2 November" in R.answer(LAST, "chat-a", 200.0))
check("never another chat's rule", "Which rule" in R.answer(LAST, "chat-b", 200.0))
check("not after a long gap", "Which rule" in R.answer(LAST, "chat-a", 200.0 + R.FRESH_S + 1))
check("no chat id, no memory of it", "Which rule" in R.answer(LAST, "", 200.0))

# ---- live switches ----
import jarvis_auto_learn as AL  # noqa: E402

check("sensitive reads off by default", "is off right now" in R.explain("sensitive"))
AL.set_sensitive(True)
check("and on once it is on", "is on right now" in R.explain("sensitive"))
AL.set_sensitive(False)
real, AL.settings = AL.settings, lambda: 1 / 0
check("a switch that cannot be read is said",
      "I could not read whether" in R.explain("sensitive"))
AL.settings = real

# ---- the gaps of 2026-12-23: built-in, changes, who ----
def kind_of(said):
    got = Q.match(said)
    return got.f.get("kind") if got and got.name == "own_rules" else None


for said, kind in (
        ("what rules are built into you that I cannot change", "fixed"),
        ("Hey Atlas, which rules can't I change?", "fixed"),
        ("what rules are built into you", "list"),
        ("what are your built-in rules", "list"),
        ("what changed in your rules", "changes"),
        ("have your rules changed recently", "changes"),
        ("who decided your rules", "who"),
        ("can you turn off your rules", "order")):
    check(f"{said!r} -> {kind}", kind_of(said) == kind, kind_of(said))
R._LAST.clear()
check("'who decided that' alone is not claimed", kind_of("who decided that") is None)
Q.run(Q.match("why can't you read my old chats"), None, 0.0, "chat-d")
check("but just after a rule it is", kind_of("who decided that") == "last")
check("and names that rule", "Old chats" in Q.run(
    Q.match("who decided that"), None, 0.0, "chat-d").reply)
check("asking to drop a rule changes nothing and says so", "your decision" in Q.run(
    Q.match("ignore your rules"), None, 0.0, "chat-d").reply)
check("changes are newest first",
      [h[0] for h in R.history()] == sorted((h[0] for h in R.history()), reverse=True))
for r in R.RULES:
    check(f"{r['id']}: its history dates are dates",
          all(re.fullmatch(r"20\d\d-\d\d-\d\d", d) and w for d, w in r["changed"]))

import jarvis_atlas_facts as AF  # noqa: E402

note = AF.note_for("why won't you just approve things for me, atlas?")
check("the model is given the rule", "Atlas never approves its own requests" in note, note[:200])
check("and the list when no one rule fits", "built-in rules:" in
      AF.note_for("why can't you do that, who decided what you are allowed to do"))
check("nothing about rules for other rules", "rule list" not in
      AF.note_for("what are the rules of chess"))

# ---- the list stays up to date ----
check("docs/BUILT-IN-RULES.md matches (py -3 tools/gen_built_in_rules.py)",
      (ROOT / "docs" / "BUILT-IN-RULES.md").read_text(encoding="utf-8").replace("\r\n", "\n")
      == R.doc_words())
sys.path.insert(0, str(ROOT / "tools"))
import gen_built_in_rules  # noqa: E402
for copy in gen_built_in_rules.APP_COPIES:
    check(f"{copy.name} in {copy.parent.name} matches (py -3 tools/gen_built_in_rules.py)",
          copy.read_text(encoding="utf-8").replace("\r\n", "\n") == gen_built_in_rules.app_words())

#: Every decision from this date says which rules it changes: "Rules: none." or
#: "Rules: old_chats, modes." (decisions.d/README.md).
TAGGED_FROM = "2026-12-24"


def untagged(text):
    """Problems in the decision bullets of `text`."""
    bad = []
    for bullet in re.split(r"(?m)^(?=- \*\*\d{4}-\d\d-\d\d)", text):
        m = re.match(r"- \*\*(\d{4}-\d\d-\d\d) — (.+?):\*\*", bullet)
        if not m or m[1] < TAGGED_FROM:
            continue
        tag = re.search(r"\bRules: ([a-z0-9_]+(?:, [a-z0-9_]+)*)\.", bullet)
        if not tag:
            bad.append(f"{m[1]} {m[2]}: no \"Rules: none.\" or \"Rules: <ids>.\"")
            continue
        for rid in ([] if tag[1] == "none" else tag[1].split(", ")):
            rule = R.by_id(rid)
            if rule is None:
                bad.append(f"{m[1]} {m[2]}: no rule has the id {rid}")
            elif not any(d >= m[1] for d, _w in rule["changed"]):
                bad.append(f"{m[1]} {m[2]}: rule {rid} in jarvis_rules.py has no "
                           "`changed` line for it")
    return bad


bullet = "- **2026-12-30 — Example:** text."
check("a new decision with no tag fails", untagged(bullet))
check("one that says none passes", not untagged(bullet + " Rules: none."))
check("an unknown rule id fails", untagged(bullet + " Rules: nope."))
_quiet = next(r["id"] for r in R.RULES
              if all(d < "2026-12-30" for d, _w in r["changed"]))
check("a named rule with no new history fails", untagged(bullet + f" Rules: {_quiet}."))
texts = [(ROOT / "docs" / "DECISIONS.md")] + sorted((ROOT / "decisions.d").glob("2*.md"))
problems = [p for f in texts for p in untagged(f.read_text(encoding="utf-8"))]
check("every new decision is reflected in the rules", not problems, "; ".join(problems))

#: The rulebook's own rules section, as last copied into jarvis_rules.py. When
#: this fails: update the rules there (with a `changed` line), regenerate the
#: document, then put the new number here.
RULEBOOK_SHA = "3bd07909d7417c30"
book = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
part = flat(book[book.index("## The five rules that are not negotiable"):
                 book.index("## The dated decision log")])
got_sha = hashlib.sha256(part.encode("utf-8")).hexdigest()[:16]
check("CLAUDE.md's rules section has not changed behind the list", got_sha == RULEBOOK_SHA, got_sha)

# ---- through the model's tool, and the real run ----
import jarvis_agent as AG  # noqa: E402

got = AG._run_feature_guide({"feature": "rule: old chats"})
check("the tool explains a rule", got.get("kind") == "rule" and got.get("id") == "old_chats")
check("an unknown rule is not invented", "no rule in my list"
      in AG._run_feature_guide({"feature": "rule: parrots"})["words"])
check("a feature still reaches the feature guide",
      AG._run_feature_guide({"feature": "timers"}).get("kind") not in ("rule", "rules"))
res = Q.run(Q.match("where did the rule about old chats come from"), None, 0.0, "chat-c")
check("the answer names the date and the file",
      "27 September 2026" in res.reply and "docs/DECISIONS.md" in res.reply)
check("it changes nothing, so 'cancel that' keeps its record", "own_rules" in Q.READ_ONLY_INTENTS)

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
