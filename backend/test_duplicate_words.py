"""test_duplicate_words.py - everyday ways of asking for duplicate notes (2026-12-04)."""
import jarvis_quick as Q

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def name_of(text):
    return getattr(Q.match(text), "name", None)


def main() -> int:
    for said in ("Look at my notes for duplicates",
                 "Can you look at my notes for duplicates?",
                 "look through my notes for duplicates",
                 "go through my notes and find duplicates",
                 "Look in my notes for any duplicates",
                 "review my notes for duplicates",
                 "look for duplicate notes in obsidian",
                 "show me the duplicates again"):
        check(f"scan: {said}", name_of(said) == "note_duplicates", name_of(said))
    for said in ("look at my notes for duplicate charges",
                 "look through my notes for milk"):
        check(f"not the scan: {said}", name_of(said) != "note_duplicates", name_of(said))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
