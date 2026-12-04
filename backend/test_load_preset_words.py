"""test_load_preset_words.py - "load the General preset" by chat (2026-12-04).

The owner's words reached the model, which answered three different made-up
things. They are the same ask as "use the General preset".
"""
import jarvis_quick as Q

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def main() -> int:
    for said in ("load the general preset", "Load general preset.",
                 "load up the coding preset", "load preset general",
                 "load the general local ai model preset"):
        got = Q.match(said)
        check(f"{said!r} applies that preset",
              got is not None and got.name == "preset_switch", got)
    got = Q.match("load the general preset when you start")
    check("the start-up setting still wins",
          got is not None and got.name == "startup_preset", got)
    got = Q.match("load my holiday photos preset")
    check("a name that is no preset is not taken",
          got is None or got.name != "preset_switch", got)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
