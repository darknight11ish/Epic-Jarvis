"""test_research_read_cap.py - a huge research reply is refused, not read whole (2026-12-04)."""
import io

import jarvis_research as R

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def served(body: bytes):
    class Opener:
        def open(self, req, timeout=0):
            return io.BytesIO(body)
    return lambda *a, **k: Opener()


def main() -> int:
    real, cap = R.urllib.request.build_opener, R.MAX_REPLY_BYTES
    try:
        R.MAX_REPLY_BYTES = 32
        R.urllib.request.build_opener = served(b'{"total_count": 1}')
        check("a small reply is read", R._get("https://example.invalid/x") == {"total_count": 1})
        R.urllib.request.build_opener = served(b'{"a": "' + b"x" * 100 + b'"}')
        try:
            R._get("https://example.invalid/x")
            check("a huge reply is refused", False, "it was read")
        except ValueError as exc:
            check("a huge reply is refused", "too big" in str(exc), exc)
    finally:
        R.urllib.request.build_opener, R.MAX_REPLY_BYTES = real, cap
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
