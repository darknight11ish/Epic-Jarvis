"""test_tool_narration.py - "I will call a tool." is not an answer (2026-12-04).

The owner's chat printed it four times instead of doing anything.
"""
import jarvis_agent as A
import jarvis_claims as C

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def main() -> int:
    said = "I will call a tool. " * 4
    kept, n = C.strip_tool_narration(said)
    check("four repeats are all taken out", n == 4 and not kept.strip(), (kept, n))
    for line in ("I'll use the notes tool now.", "Let me call the tool:"):
        check(f"{line!r} is narration", C.strip_tool_narration(line)[1] == 1)
    for line in ("You can use a tool for that.", "I will call you at 5.",
                 "Let me use the calendar tool to check, since you asked about Tuesday."):
        check(f"{line!r} is left alone", C.strip_tool_narration(line) == (line, 0))
    gate = A._ClaimGate([])
    out = gate.take(said) + gate.flush()
    check("the answer stream drops it and remembers it did",
          not "".join(out).strip() and gate.narrated == 4, (out, gate.narrated))
    check("a read that ran counts as a tool having run",
          C.tool_ran([{"tool": "notes", "ran": True, "ok": True}]) and not C.tool_ran([]))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
