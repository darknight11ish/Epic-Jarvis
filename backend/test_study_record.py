"""Tests for jarvis_study_record: sealed on disk, counts add up, advice is plain code."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_study_record as S

FAILS = []
def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)

def main():
    if S.AESGCM is None:
        print("SKIPPED  cryptography is not installed here; nothing ran."); return 0
    d = tempfile.mkdtemp()
    p = os.path.join(d, "r.db")
    t = [1000000.0]
    r = S.Record(p, lambda: b"k" * 32, clock=lambda: t[0])
    check("empty record reads empty", r.summary()["quizzes"] == 0)
    r.add("notes", "Photosynthesis", 3, 5, ["What makes glucose?", "Where does it happen?"])
    t[0] += 10
    r.add("video", "Cold War", 4, 4)
    t[0] += 10
    r.add("notes", "photosynthesis", 5, 5, ["Old miss"])
    s = r.summary()
    check("counts add up", (s["quizzes"], s["right"], s["total"]) == (3, 12, 14))
    check("newest first", s["recent"][0]["right"] == 5)
    check("advice is one per title, newest wins", len(s["recommendations"]) == 1
          and "1 question missed" in s["recommendations"][0]["words"])
    raw = open(p, "rb").read()
    check("title and misses are sealed on disk", b"Photosynthesis" not in raw and b"glucose" not in raw)
    check("wrong key is refused", _refuses(p))
    check("right is capped at total", r.add("text", "x", 99, 2)["right"] == 2)
    check("zero answers not kept", _raises(lambda: r.add("text", "x", 0, 0)))
    t[0] += 1
    r.add("zzz", "k", 1, 1)
    check("bad kind becomes text", r.results(1)[0]["kind"] == "text")
    for i in range(S.MAX_RESULTS + 5):
        t[0] += 1
        r.add("text", f"q{i}", 1, 1)
    check("record is capped", len(r.results(S.MAX_RESULTS)) == S.MAX_RESULTS)
    check("forget_all empties", r.forget_all() > 0 and r.summary()["quizzes"] == 0)
    bad = S.Record(os.path.join(d, "b.db"), lambda: 1 / 0)
    check("no key means a plain refusal, nothing kept", _raises(lambda: bad.add("text", "x", 1, 1)))
    os.environ["JARVIS_STUDY_RECORD_DB"] = os.path.join(d, "none.db")
    S._REC = S.Record(None, lambda: 1 / 0)
    v = S.summary_view()
    check("summary_view with no file is empty ok", v["ok"] and v["quizzes"] == 0)
    print("FAILED: %s" % FAILS if FAILS else "ALL PASSED")
    return 1 if FAILS else 0

def _raises(fn):
    try:
        fn()
    except S.RecordError:
        return True
    return False

def _refuses(p):
    return _raises(lambda: S.Record(p, lambda: b"z" * 32).results())

if __name__ == "__main__":
    sys.exit(main())
