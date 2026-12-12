"""The right fact at the right moment (jarvis_prep_facts): saved facts on the 2-minute prep cards.

No real memory store is opened: every store here is a stand-in.

    python3 test_prep_facts.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_prep_facts.py")
require_shipped("jarvis_briefing.py")
import jarvis_prep_facts as PF  # noqa: E402
import jarvis_briefing as B  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


ROWS = [
    {"id": 1, "text": "Sam works at the library"},
    {"id": 5, "text": "Sam prefers morning meetings"},
    {"id": 7, "text": "Sam's daughter is called Ivy"},
    {"id": 3, "text": "My dentist is Dr. Lee on 5th Avenue"},
    {"id": 4, "text": "I am allergic to latex", "sensitive": 1},
    {"id": 6, "text": "The dentist wants a new x-ray every two years"},
    {"id": 8, "text": "I like green tea"},
]
PEOPLE = [{"name": "Sam", "aliases": ["Samuel"], "facts": 3}, {"name": "Priya", "aliases": [], "facts": 0}]
rows = PF.usable_rows(ROWS)

check("a sensitive fact is never shown", all("latex" not in r["text"] for r in rows))
got = PF.people_for({"summary": "Coffee with Samuel", "location": "Main St Cafe"}, rows, PEOPLE)
check("a named person gets their two newest facts", got == ["Sam: Sam's daughter is called Ivy", "Sam: Sam prefers morning meetings"], got)
got = PF.people_for({"summary": "Lunch with Priya", "location": "Cafe"}, rows, PEOPLE)
check("a known person with no saved facts is still named", got == ["Priya"], got)
check("nobody named, nobody shown", PF.people_for({"summary": "Dentist", "location": "5th Ave"}, rows, PEOPLE) == [])
got = PF.notes_for({"summary": "Dentist appointment", "location": "5th Avenue"}, rows)
check("facts that share a telling word are shown, best match first",
      got[:1] == ["My dentist is Dr. Lee on 5th Avenue"] and "The dentist wants a new x-ray every two years" in got, got)
check("common words alone tie nothing", PF.notes_for({"summary": "Weekly team meeting", "location": "Office"}, rows) == [])
check("at most three notes", len(PF.notes_for({"summary": "Sam dentist tea library", "location": "x"}, rows)) <= 3)
check("an event with no words gives nothing", PF.notes_for({}, rows) == [] and PF.people_for(None, rows, PEOPLE) == [])


class Store:
    opened = 0

    def __init__(self):
        Store.opened += 1

    def current_facts(self, limit=400, topics=None):
        return ROWS


people_look, notes_look = PF.providers(open_store=Store, known_people=lambda: PEOPLE)
ev = {"summary": "Coffee with Sam", "location": "Library cafe", "start": "2026-12-13T10:00:00"}
p, n = people_look(ev), notes_look(ev)
check("the providers fill both looks", p and n is not None, (p, n))
check("a fact already on the person line is not repeated as a note", not any("Sam prefers" in x for x in n), n)
people_look(ev)
check("the store is opened once for the whole brief", Store.opened == 1)


def broken():
    raise RuntimeError("no store")


bp, bn = PF.providers(open_store=broken, known_people=lambda: PEOPLE)
check("a store that cannot be opened says missing, not nothing", bp(ev) is None and bn(ev) is None)


class OldStore:
    def current_facts(self, limit=400):
        return ROWS


check("an older store without topics still reads", len(PF.read_rows(OldStore())) == len(rows))

# ---- through the brief's own card builder --------------------------------------------
event = {"summary": "Dentist with Sam", "location": "5th Avenue clinic",
         "start": "20261213T100000", "end": "20261213T110000"}
pp, pn = PF.providers(open_store=Store, known_people=lambda: PEOPLE)
import jarvis_calendar as CAL  # noqa: E402
cards = CAL.meeting_prep([event], people=pp, notes=pn)
check("a prep card is built for the meeting", len(cards) == 1, cards)
c = cards[0] if cards else {}
check("the prep card now carries people and notes, and no 'missing'",
      bool(c.get("people")) and bool(c.get("notes")) and not c.get("missing"), c)
cards = B.build_meeting_prep_cards([event], people=pp, notes=pn, app_locked=True)
check("App lock still withholds every card", cards == [])
d = B.live_deps()
check("the live brief has both looks wired", callable(d.prep_people) and callable(d.prep_notes))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
