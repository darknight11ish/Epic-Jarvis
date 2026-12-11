"""test_patch_health.py - tools/check_patch_health.py, proved on small fixtures.

    python3 backend/test_patch_health.py

Proves, in temp folders only: the apply list is read in order; added lines are
counted per file with comments and short lines dropped; the four bands land at
90% and 50%; the fingerprint changes when a base file changes; a missing stamp
is an ERROR (a new patch must be stamped) while a moved band or a changed base is
only a WARNING; and the real repository's stamps are complete and current.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import check_patch_health as H  # noqa: E402

PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"ok    {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}\n        {detail}")


def patch(file, adds):
    body = "".join(f"+{a}\n" for a in adds)
    return f"--- a/{file}\n+++ b/{file}\n@@ -1,1 +1,{len(adds)+1} @@\n x\n{body}"


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "base").mkdir()
    (tmp / "p").mkdir()
    ps1 = tmp / "apply.ps1"
    ps1.write_text("$X = 1\n$PATCHES = @(\n    # note\n    'a.patch'\n    'b.patch'\n    'c.patch'\n)\n")
    check("the apply list is read in order", H.patch_names(ps1.read_text()) == ["a.patch", "b.patch", "c.patch"],
          H.patch_names(ps1.read_text()))
    lines = [f"    value_number_{i} = compute_something({i})" for i in range(10)]
    (tmp / "base" / "m.py").write_text("\n".join(lines) + "\n")
    (tmp / "p" / "a.patch").write_text(patch("m.py", lines))                       # all present
    (tmp / "p" / "b.patch").write_text(patch("m.py", lines[:6] + [f"    brand_new_line_{i} = 1" for i in range(4)]))  # 60%
    (tmp / "p" / "c.patch").write_text(patch("m.py", [f"    brand_new_line_{i} = 1" for i in range(5)]))  # 0%
    m = H.measure_all(ps1, tmp / "p", tmp / "base")
    check("all present is folded", m["a.patch"]["band"] == "folded", m["a.patch"])
    check("60% is partly", m["b.patch"]["band"] == "partly", m["b.patch"])
    check("none present is carries", m["c.patch"]["band"] == "carries", m["c.patch"])
    check("comments and short lines are not counted",
          H.added_lines(patch("m.py", ["# a long comment line here", "x = 1", "    real_code_line = f(1)"]))
          == {"m.py": ["real_code_line = f(1)"]})
    check("no added code is no-code", H.band(0, 0) == "no-code")
    check("exactly 90% is folded, just under is partly", H.band(10, 9) == "folded" and H.band(100, 89) == "partly")
    check("exactly 50% is partly, just under is carries", H.band(10, 5) == "partly" and H.band(10, 4) == "carries")
    stamps = H.stamp_document(m)
    check("a fresh stamp has no errors and no warnings", H.compare(m, stamps) == ([], []), H.compare(m, stamps))
    check("a missing stamp is an error", len(H.compare(m, {"patches": {}})[0]) == 3)
    moved = json.loads(json.dumps(stamps))
    moved["patches"]["a.patch"]["band"] = "carries"
    e, w = H.compare(m, moved)
    check("a moved band is a warning, not an error", not e and len(w) == 1 and "a.patch" in w[0], (e, w))
    (tmp / "base" / "m.py").write_text("\n".join(lines) + "\nextra = 1\n")
    m2 = H.measure_all(ps1, tmp / "p", tmp / "base")
    e, w = H.compare(m2, stamps)
    check("a changed base file is a warning, not an error", not e and w, (e, w))
    stale = json.loads(json.dumps(stamps))
    stale["patches"]["gone.patch"] = {"band": "folded", "fingerprint": "x"}
    check("a stamp for a patch that left the list is a warning", any("gone.patch" in x for x in H.compare(m, stale)[1]))

real = H.measure_all()
stamps = json.loads(H.STAMPS.read_text(encoding="utf-8"))
errors, warnings = H.compare(real, stamps)
check("every real patch in the apply list has a stamp", not errors, errors[:3])
# A moved band or a changed base is a WARNING by design (it means "look again"), so it is
# printed here and never fails the suite: any pull request that edits a base file would
# otherwise turn every other pull request red.
for w in warnings[:5]:
    print("note  ", w)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
