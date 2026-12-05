"""test_protected_files_fail_closed.py - protected files stay uncopied and unsent (2026-12-04)."""
import os
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="protected-"))
os.environ["JARVIS_PROTECTION_STORE"] = str(ROOT / "protected.json")

import jarvis_file_guardian as G  # noqa: E402
import jarvis_protection as P  # noqa: E402
import jarvis_send_file as S  # noqa: E402

ALLOWED = ROOT / "allowed"
ALLOWED.mkdir()
os.environ[G.HOME_ENV] = str(ROOT / "home")
os.environ[G.FOLDERS_ENV] = str(ALLOWED)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def main() -> int:
    plain, secret = ALLOWED / "plain.txt", ALLOWED / "secret.txt"
    plain.write_text("plain words\n")
    secret.write_text("made-up secret\n")
    before = G.snapshot_before_write(str(secret), reason="test")
    check("an unprotected file is copied", before.get("ok") is True, before)
    P.add_item("file", str(secret), "blocked")
    after = G.snapshot_before_write(str(secret), reason="test")
    check("a blocked file gets no copy", after.get("ok") is False, after)
    diff = G.diff_versions(str(secret), before.get("before_sha256"))
    check("... and no difference is shown", diff.get("ok") is False and not diff.get("diff"), diff)
    check("another file is still copied",
          G.snapshot_before_write(str(plain), reason="test").get("ok") is True)

    real = S._protection
    try:
        S._protection = lambda: None
        check("a missing protection check refuses the send",
              S._protection_refusal(plain) == S.PROTECTION_UNKNOWN)

        class Broken:
            def path_refusal(self, _p):
                raise RuntimeError("broken")

        S._protection = lambda: Broken()
        check("a broken protection check refuses the send",
              S._protection_refusal(plain) == S.PROTECTION_UNKNOWN)
    finally:
        S._protection = real
    check("a working check lets an ordinary file through", S._protection_refusal(plain) == "")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
