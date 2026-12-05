"""test_undo_words.py - "undo that change" reaches the undo, not the model (2026-12-04)."""
import jarvis_quick as Q

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def name_of(text):
    return getattr(Q.match(text), "name", None)


def main() -> int:
    for said in ("undo that change", "Undo that change please", "undo the last change",
                 "undo my last change", "Can you undo that change?", "revert that change"):
        check(f"undo: {said}", name_of(said) == "undo", name_of(said))
    for said in ("undo the change to my plan for tomorrow", "revert the commit"):
        check(f"not the undo: {said}", name_of(said) != "undo", name_of(said))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
