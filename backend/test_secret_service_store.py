"""On Linux, Atlas keeps its secrets in the desktop's own keyring.

On Windows every Atlas secret (the pairing token, the chat-history key, the
API keys) lives in Credential Manager. Linux has no Credential Manager, so
before this the backend and the desktop could save no secret at all there:
pairing did not survive a restart and kept chat history stayed off.
`jarvis_token_store.SecretServiceStore` keeps them in the keyring instead
(GNOME Keyring or KDE Wallet, through libsecret's `secret-tool`), and
`WindowsStore(target)` hands one back on Linux so every module that builds the
store by name works unchanged.

What this proves:
  - a round trip through a stand-in `secret-tool` that answers the way the
    real one was measured to (2026-12-12, libsecret 0.21, GNOME Keyring):
    a silent exit 1 means "nothing filed", exit 1 with words means "could
    not ask", and `clear` of a missing name is a silent exit 1;
  - the secret goes in on stdin and never appears on a command line;
  - an error carries the tool's words and never the value;
  - with no `secret-tool`, or no desktop session, it is `Unavailable`,
    exactly as before - so a CI runner is unchanged;
  - `WindowsStore` on Linux hands back this store, and a subclass of
    `WindowsStore` is left alone;
  - the attribute name is the one the desktop's token_store.rs uses, so the
    two still find each other's entries.
On a Linux desktop with a keyring, also a LIVE round trip under a throwaway
name that is deleted afterwards. Where there is none it says NOT RUN - that
is not a pass. On Windows the whole suite says NOT RUN: there is nothing
Linux to test there.

    python3 test_secret_service_store.py
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_token_store as ts  # noqa: E402

REPO = HERE.parent
FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# A stand-in for libsecret's secret-tool: the three commands Atlas uses, with
# the exit codes and silence the real one was measured to give. It keeps its
# entries in a JSON file and logs every argv it was given, so the test can
# check no value ever reached a command line.
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
# Its files sit beside it, not in the environment: Atlas hands secret-tool
# only the few names it needs, never a stray FAKE_* one.
here = os.path.dirname(os.path.abspath(__file__))
db = os.path.join(here, "db.json")
log = os.path.join(here, "argv.log")
with open(log, "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if any(k in os.environ for k in ("HUD_TOKEN", "JARVIS_TOKEN")):
    open(os.path.join(here, "LEAKED"), "w").close()
if os.path.exists(os.path.join(here, "BROKEN")):
    sys.stderr.write("secret-tool: Cannot autolaunch D-Bus without X11 $DISPLAY\n")
    sys.exit(1)
data = json.load(open(db)) if os.path.exists(db) else {}
cmd, args = sys.argv[1], sys.argv[2:]
if cmd == "store":
    label = [a for a in args if a.startswith("--label=")]
    rest = [a for a in args if not a.startswith("--label=")]
    if not label:
        sys.stderr.write("secret-tool: must specify a label\n"); sys.exit(2)
    data[json.dumps(rest)] = sys.stdin.read()
    json.dump(data, open(db, "w"))
    sys.exit(0)
key = json.dumps(args)
if cmd == "lookup":
    if key not in data:
        sys.exit(1)
    sys.stdout.write(data[key]); sys.exit(0)
if cmd == "clear":
    if key not in data:
        sys.exit(1)
    del data[key]; json.dump(data, open(db, "w")); sys.exit(0)
sys.exit(2)
'''


class Fake:
    """A temporary folder holding the stand-in, put first on PATH, with a
    desktop session pretended - and everything put back afterwards."""

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="atlas-secret-"))
        tool = self.dir / "secret-tool"
        tool.write_text(FAKE, encoding="utf-8")
        tool.chmod(tool.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.db, self.log = self.dir / "db.json", self.dir / "argv.log"
        self.saved = {k: os.environ.get(k) for k in
                      ("PATH", "DBUS_SESSION_BUS_ADDRESS", "HUD_TOKEN")}
        os.environ["PATH"] = f"{self.dir}{os.pathsep}{os.environ.get('PATH', '')}"
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent/fake-session"
        # A pairing token in Atlas's own environment, which secret-tool must
        # never inherit (test_child_env_spawns says why).
        os.environ["HUD_TOKEN"] = "pairing-token-that-must-not-leak"
        return self

    def argv_text(self):
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.dir, ignore_errors=True)


def t_round_trip_through_the_stand_in():
    with Fake() as f:
        s = ts.WindowsStore("Atlas test/one")
        check("WindowsStore on Linux hands back the keyring store",
              type(s).__name__ == "SecretServiceStore", type(s).__name__)
        check("nothing filed yet reads as None", s.read() is None)
        value = "v-" + os.urandom(8).hex()
        s.write(value)
        check("what was written reads back", s.read() == value)
        s.write(value + "-2")
        check("a second write replaces it", s.read() == value + "-2")
        check("delete says there was one", s.delete() is True)
        check("it is gone", s.read() is None)
        check("deleting again is not an error, and says so", s.delete() is False)
        check("the value never reached a command line", value not in f.argv_text(),
              f.argv_text())
        check("every call names the shared attribute",
              all(ts.SECRET_ATTRIBUTE in line for line in f.argv_text().splitlines()))
        check("secret-tool never inherited the pairing token",
              not (f.dir / "LEAKED").exists())


def t_two_names_do_not_mix():
    with Fake():
        a, b = ts.WindowsStore("Atlas test/a"), ts.WindowsStore("Atlas test/b")
        a.write("aaa")
        b.write("bbb")
        check("each name keeps its own value", a.read() == "aaa" and b.read() == "bbb")
        a.delete()
        check("deleting one leaves the other", a.read() is None and b.read() == "bbb")


def t_a_broken_keyring_says_why_and_never_the_value():
    with Fake() as f:
        s = ts.WindowsStore("Atlas test/broken")
        (f.dir / "BROKEN").touch()
        secret = "never-in-an-error-" + os.urandom(6).hex()
        for what, call in (("read", lambda: s.read()), ("write", lambda: s.write(secret)),
                           ("delete", lambda: s.delete())):
            try:
                call()
                check(f"a broken keyring refuses {what}", False, "no error raised")
            except ts.StoreError as e:
                text = str(e)
                check(f"a broken keyring refuses {what} with the tool's words",
                      "D-Bus" in text and secret not in text, text)


def t_too_long_is_refused_before_asking():
    with Fake() as f:
        s = ts.WindowsStore("Atlas test/long")
        try:
            s.write("x" * (ts._MAX_BLOB + 1))
            check("a value over the limit is refused", False)
        except ts.StoreError:
            check("a value over the limit is refused", True)
        check("and the keyring was never asked to store it", '"store"' not in f.argv_text())


def t_unavailable_without_a_tool_or_a_session():
    saved = {k: os.environ.get(k) for k in ("PATH", "DBUS_SESSION_BUS_ADDRESS")}
    try:
        empty = tempfile.mkdtemp(prefix="atlas-nopath-")
        os.environ["PATH"] = empty
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nonexistent"
        try:
            ts.WindowsStore("Atlas test/x")
            check("no secret-tool: Unavailable", False)
        except ts.Unavailable as e:
            check("no secret-tool: Unavailable, naming what to install",
                  "secret-tool" in str(e), str(e))
        shutil.rmtree(empty, ignore_errors=True)
        with Fake():
            os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
            try:
                ts.WindowsStore("Atlas test/x")
                check("no desktop session: Unavailable", False)
            except ts.Unavailable as e:
                check("no desktop session: Unavailable, saying so", "session" in str(e), str(e))
            got = ts.default_store("Atlas test/x")
            check("default_store hands back the reason, not a store",
                  isinstance(got, ts.Unavailable), repr(got))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def t_a_subclass_is_left_alone():
    class Probe(ts.WindowsStore):
        def __init__(self, target=ts.TARGET):    # never touches Credential Manager
            self.target = target
    with Fake():
        p = Probe("Atlas test/sub")
        check("a subclass of WindowsStore is not swapped for the keyring store",
              type(p) is Probe)


def t_the_desktop_uses_the_same_attribute():
    rs = (REPO / "jarvis-desktop" / "src-tauri" / "src" / "token_store.rs").read_text(encoding="utf-8")
    m = re.search(r'pub const SECRET_ATTRIBUTE: &str = "([^"]+)";', rs)
    check("token_store.rs has SECRET_ATTRIBUTE", bool(m))
    if m:
        check("the desktop files Linux secrets under the backend's attribute",
              m.group(1) == ts.SECRET_ATTRIBUTE, f"{m.group(1)!r} vs {ts.SECRET_ATTRIBUTE!r}")


def t_the_published_base_matches():
    a = (HERE / "jarvis_token_store.py").read_bytes()
    b = (REPO / "jarvis-backend" / "jarvis_token_store.py").read_bytes()
    check("backend/ and jarvis-backend/ carry the same jarvis_token_store.py", a == b)


def t_live_linux_round_trip():
    tool = shutil.which("secret-tool")
    if not (tool and os.environ.get("DBUS_SESSION_BUS_ADDRESS")):
        print("NOT RUN  live keyring round trip - no secret-tool and desktop session "
              "here. It did NOT run, and it did NOT pass.")
        return
    probe = subprocess.run([tool, "lookup", ts.SECRET_ATTRIBUTE, "Atlas test/live probe"],
                           capture_output=True, timeout=30)
    if probe.returncode != 0 and probe.stderr.strip():
        print("NOT RUN  live keyring round trip - the keyring here did not answer "
              f"({probe.stderr.decode('utf-8', 'replace').strip()[:120]}). It did NOT run, "
              "and it did NOT pass.")
        return
    s = ts.WindowsStore("Atlas test/live - safe to delete")
    try:
        s.write("live-value")
        check("live: written and read back", s.read() == "live-value")
        check("live: deleted", s.delete() is True and s.read() is None)
    finally:
        try:
            s.delete()
        except ts.StoreError:
            pass


TESTS = (t_round_trip_through_the_stand_in, t_two_names_do_not_mix,
         t_a_broken_keyring_says_why_and_never_the_value, t_too_long_is_refused_before_asking,
         t_unavailable_without_a_tool_or_a_session, t_a_subclass_is_left_alone,
         t_the_desktop_uses_the_same_attribute, t_the_published_base_matches,
         t_live_linux_round_trip)

if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        # The pure checks still hold everywhere; the keyring ones are Linux's.
        for fn in (t_the_desktop_uses_the_same_attribute, t_the_published_base_matches):
            fn()
        print("NOT RUN  the keyring checks - this is not Linux. They did NOT run, "
              "and they did NOT pass.")
    else:
        for fn in TESTS:
            print(f"\n--- {fn.__name__} ---")
            try:
                fn()
            except Exception:
                FAILED.append(fn.__name__)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
