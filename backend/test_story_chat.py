"""The Story desk from chat (story_look and story_add, 2026-12-26).

    python -B backend/test_story_chat.py

Drives jarvis_story_people's chat_sheet / chat_plan / chat_run against a made-up
family in a temporary folder, and checks the wiring in jarvis_agent.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-chat-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND               # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D            # noqa: E402
import jarvis_story_people as P          # noqa: E402
import jarvis_agent as A                 # noqa: E402

FAILED = []


def check(name, ok):
    print(("ok    " if ok else "FAIL  ") + name)
    if not ok:
        FAILED.append(name)


def desk():
    base = TMP / "Documents"
    base.mkdir()
    D.configure(allowed=lambda p: (os.path.realpath(p), str(base)), folders=lambda: [str(base)])
    D.setup()
    D.person_add({"name": "Rosa Alvarez"})
    pid = D._id("p", "Rosa Alvarez")
    P.profile_set({"person": pid, "called": "Nana", "relation": "Grandmother"})
    return base, pid


def files(base):
    return {str(p): p.read_bytes() for p in base.rglob("*") if p.is_file()}


class Verdict:
    def __init__(self, yes):
        self.allowed, self.tier, self.outcome = yes, "ask", "approved" if yes else "denied"


class Out:
    gone = False

    def set_status(self, status):
        pass

    def card_answered(self, verdict):
        return None


def drive(name, args, *, yes=True, watch=None):
    cards, convo, steps = [], [], []

    def gate(action, detail, prompt):
        cards.append((action, (detail or {}).get("text", "")))
        return Verdict(yes)

    watch = watch or A._TurnWatch()
    A._one_call({"id": "1", "function": {"name": name, "arguments": json.dumps(args)}},
                [name], convo, steps, gate, None, Out(), lambda *a, **k: None, watch=watch)
    return cards, json.loads(convo[0]["content"]) if convo else {}, watch


def through_the_agent(base):
    args = {"add": "idea", "name": "Nana", "words": "The radio on Sundays"}
    before = files(base)
    cards, sent, _w = drive("story_add", args, yes=False)
    check("one card, showing the words", len(cards) == 1 and "The radio on Sundays" in cards[0][1])
    check("a no saves nothing", files(base) == before and not sent.get("ok"))
    cards, sent, _w = drive("story_add", args)
    check("a yes saves it", sent.get("ok") is True and "radio" in json.dumps(P.chat_sheet("Nana")["board"]))
    plan, words = P.chat_plan({"add": "person", "words": "Ola Brandt", "tree": "maple"})
    check("a tree named in chat is on the card",
              "Their story tree: Maple" in words and plan["tree"] == "maple")
    check("a tree that is not on the list raises no card",
          "problem" in P.chat_plan({"add": "person", "words": "Ola Brandt", "tree": "pine"})[0])
    P.chat_run(plan)
    check("and the tree is saved with the person", D._notes(D.root() / "Ola Brandt")["tree_kind"] == "maple")
    cards, sent, _w = drive("story_add", {"add": "idea", "name": "Nobody", "words": "x"})
    check("nothing to approve: no card", cards == [] and not sent.get("ok"))
    cards, sent, watch = drive("story_look", {"name": "Nana"})
    check("looking raises no card and is marked as a read",
          cards == [] and "Nana" in json.dumps(sent) and "story_look" in watch.read)
    cards, sent, _w = drive("story_add", args, yes=False, watch=watch)
    check("adding after a look still asks, and says it read something",
          len(cards) == 1 and A.NOTE_AFTER_READING in cards[0][1])


def main():
    base, pid = desk()
    try:
        P.note({"person": pid, "words": "PRIVATE NOTE TEXT"})
        P.care({"person": pid, "kind": "avoid", "words": "divorce"})
        P.card({"person": pid, "text": "The blue bicycle"})
        P.card({"person": pid, "text": "The divorce"})
        before = files(base)

        got = P.chat_sheet("")
        check("the list names the person", got["ok"] and got["people"][0]["name"] == "Nana")
        got = P.chat_sheet("nana")
        check("one person's sheet", got["ok"] and got["name"] == "Nana" and got["recordings"] == 0)
        check("what is missing is asked, not guessed",
              any("happy to be recorded" in q for q in got["still_missing"]))
        text = json.dumps(got)
        check("notes and care lines are never in the sheet", "PRIVATE NOTE" not in text and "care" not in got)
        check("a card touching a go-gently line is left out",
              "bicycle" in text and "divorce" not in text.lower())
        check("looking changes nothing", files(base) == before)
        check("a stranger is said, not invented", P.chat_sheet("Harry")["ok"] is False)

        state, words = P.chat_plan({"add": "idea", "name": "Nana", "words": "Her mother's recipe tin",
                                    "theirs": True})
        check("the card shows the exact words and whose idea",
              "Her mother's recipe tin" in words and "their idea" in words and "problem" not in state)
        check("planning writes nothing", files(base) == before)
        check("after the yes it is saved", P.chat_run(state)["ok"] is True
              and "recipe tin" in json.dumps(P.chat_sheet("Nana")["board"]))

        state, words = P.chat_plan({"add": "note", "name": "Rosa Alvarez", "words": "Likes mornings"})
        check("a note", "Likes mornings" in words and P.chat_run(state)["ok"] is True)

        state, words = P.chat_plan({"add": "person", "words": "Grandpa Joe", "relation": "Grandfather",
                                    "consent": "yes"})
        check("a person's card says consent is not marked", "does not mark" in words)
        check("the person is added, and consent stays unasked", P.chat_run(state)["ok"] is True
              and P.chat_sheet("Grandpa Joe")["agreed_to_be_recorded"] == "not asked yet")
        P.chat_run(P.chat_plan({"add": "person", "words": "Test Rose (made up)"})[0])
        check("a note in brackets is not part of the name",
              P.chat_sheet("Test Rose")["ok"] is True)
        P.chat_run(P.chat_plan({"add": "person", "words": "Grandma Rose Smith"})[0])
        check("the first words of a longer name find them", P.chat_sheet("Grandma Rose")["ok"] is True)
        got = P.chat_sheet("Harry")
        check("a miss names who is there", "Grandma Rose Smith" in got["error"])
        D.person_add({"name": "Test Rose"})        # beside "Test Rose (made up)", as in the field test
        there = P.chat_sheet("Harry")["error"].split("It has: ")[1].rstrip(".").split(", ")
        check("and names each person once", len(there) == len(set(there))
              and there.count("Test Rose") == 1 and there.count("Test Rose (made up)") == 1)

        for bad, why in (({"add": "page", "words": "x"}, "no page can be written"),
                         ({"add": "consent", "words": "yes", "name": "Nana"}, "consent cannot be set"),
                         ({"add": "idea", "name": "Nana", "words": "x" * 601}, "too long is refused, not cut"),
                         ({"add": "idea", "name": "Nobody", "words": "x"}, "unknown person"),
                         ({"add": "note", "name": "Nana", "words": "   "}, "no words"),
                         ({"add": "person", "words": "Grandpa Joe"}, "already there")):
            check(why + ": no card", "problem" in P.chat_plan(bad)[0])

        import jarvis_quick as Q
        got = Q.match("turn on the story desk tool")
        check("'story desk tool' asks which of the two", got is not None and got.name == "story_tool_which")
        check("both tools exist", "story_look" in A.TOOLS and "story_add" in A.TOOLS)
        check("adding always needs a person", A.STORY_ADD_TOOL in A.NEEDS_A_PERSON)
        for said in ("add an idea to Nana's story: the recipe tin", "how is grandma's story looking"):
            tool = "story_add" if said.startswith("add") else "story_look"
            check(f"the words reach {tool}", any(__import__("re").search(rx, said) for rx in A.TOOL_HINTS[tool]))
        check("'tell me a story' offers neither", not any(
            __import__("re").search(rx, "tell me a story about a dragon")
            for t in ("story_look", "story_add") for rx in A.TOOL_HINTS[t]))
        check("outside text alone never points at adding", "story_add" not in A.AFTER_OUTSIDE_READS)
        through_the_agent(base)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(FAILED)} failed" if FAILED else "\nall passed")
    sys.exit(1 if FAILED else 0)


main()
