"""jarvis_token_store.py - the backend's pairing token, kept in Windows
Credential Manager instead of a plain file.

WHY
CLAUDE.md rule 3: a key is "kept out of anything the app writes to disk in
plain text". Until this module the backend broke that rule itself:
token-file.patch made a random token on first run and wrote it to
`~/.openjarvis/token` as plain text, where the desktop app read it back. The
desktop already kept a token typed into its Settings in Credential Manager
(jarvis-desktop/src-tauri/src/token_store.rs); now the backend's own token
lives there too, under TARGET, in the same format (a generic credential, the
token as UTF-8 bytes, saved for this Windows user on this PC). Credential
Manager encrypts it to the signed-in Windows account (DPAPI). The owner can
see and delete it in Control Panel -> Credential Manager -> Windows
Credentials.

What this does NOT change, said plainly: any program running as the same
Windows user can still ask Credential Manager for it, exactly as it could
read the old file. What changes is that it is no longer sitting on disk as
readable text - in a backup, a copied profile folder, a synced folder, or a
file search.

ON LINUX (2026-12-12)
There is no Credential Manager on Linux, so `WindowsStore(target)` hands back a
`SecretServiceStore` instead: the same name, kept in the desktop's own keyring
(GNOME Keyring or KDE Wallet, through libsecret's `secret-tool`). Everything
below that says "Credential Manager" means that keyring on Linux. With no
`secret-tool`, or no signed-in desktop session, it is `Unavailable`, as before.

WHAT resolve() DOES, IN ORDER
1. An old `~/.openjarvis/token` file is moved in: written to Credential
   Manager, read back, and deleted only when the read-back matches. If the
   file and Credential Manager disagree, the FILE wins: with this module in
   place the file is never written, so a file that exists was made by the
   old code after the move (for example after `apply-patches.ps1 -Revert`),
   and it is the token the phone was last paired with.
   If Credential Manager cannot be used, the file is left where it is and
   the banner says why - deleting it would unpair the phone.
2. `HUD_TOKEN` in the environment wins, unchanged - someone who set it meant
   it (and the desktop app passes its own token this way when it starts the
   backend).
3. Otherwise the token in Credential Manager.
4. Otherwise a new random one is made and saved there, then read back.
   If Credential Manager refuses, the token is used for this run only and
   NOT written anywhere; the banner says the phone will need pairing again
   after a restart, and how to avoid that (set HUD_TOKEN yourself).

This module never writes a token to any file, never prints or logs one
(except `show`, below, which the owner runs on purpose), and never puts one
in an error message - errors carry the Windows error number only.

FOR THE OWNER, in the backend folder:
    py -3 jarvis_token_store.py show     print the token, to type into the phone
    py -3 jarvis_token_store.py where    say where it is kept (never the token)
    py -3 jarvis_token_store.py forget   delete it; the next start makes a new
                                         one, and every device must pair again

TWO OTHER PLACES A TOKEN CAN COME FROM, WHICH THESE COMMANDS CANNOT CHANGE
(bug audit 3, CONN-3). They used to say "no saved token" while the backend
was running on one of these, and `forget` did not unpair anything:
  - HUD_TOKEN in the environment. It wins (step 2 above). All three commands
    now say so when it is set in the window they run in.
  - A token typed into the desktop app's Settings. When the desktop app
    starts the backend, it hands that token over as HUD_TOKEN, so the backend
    uses it. It is kept by the desktop, under DESKTOP_TARGET, not here, so
    `forget` cannot remove it: clear it in the desktop app's Settings first.
    All three commands say this, and say when such a token is saved.

FOUR MORE SECRETS, THE SAME STORE, EASE-OF-USE AUDIT ROW 15
`resolve_secret()` below is the general form of the rule above, minus the
old-file migration (there is no old file for these - they were only ever a
plain-text Windows user environment variable, which is the problem):
  - the IMAP username and password (`jarvis_email.py`, read fresh by
    `imap_user()` / `imap_password()`);
  - the private calendar link (`jarvis_calendar.py`'s `ICS_URL_ENV`);
  - the Home Assistant long-lived token (`jarvis_home.py`'s `TOKEN_ENV`).
Each keeps its OWN Credential Manager entry (`WindowsStore(target)`, exactly
like `KEY_TARGETS` already does for the Exa/Tavily/Brave/DeepSeek keys in
`jarvis_search.py`), entered on the PC only, in the desktop's Settings
("Accounts"), and the matching environment variable - if the owner already
has one set - still wins, unchanged, so nothing already working breaks.

THREE MORE, FOR "CONNECT MY ACCOUNT" (2026-10-28)
The owner asked (2026-10-28) that Jarvis be able to connect his accounts by
talking to it, with a pop-up for a password when one is needed - never the
words in the chat. Two of the three secrets that needed did not have a
Credential Manager entry at all; they were read ONLY from a plain-text Windows
user environment variable, which is the rule 3 breach this module exists to
end:
  - the CalDAV username and password (`jarvis_calendar.py`'s `USER_ENV` and
    `PASSWORD_ENV`, under `USER_TARGET` / `PASSWORD_TARGET`);
  - the GitHub personal access token (`jarvis_research.py`'s `TOKEN_ENV` and
    `jarvis_tellme.py`'s watches, under `TOKEN_TARGET`);
  - the private calendar link already had one (`ICS_URL_TARGET`).
`store_secret()` below is the WRITE half those three use when the owner types
a value into the connect-account card: the value goes straight into Credential
Manager and NOWHERE else. There is no fallback - if Credential Manager refuses,
the card says so and the value is not written to a file, an environment
variable, a database or a log.
"""

from __future__ import annotations

import os
import secrets
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import socketserver


def _quiet_dropped_clients() -> None:
    """One line, not a traceback, when an app hangs up mid-answer (254 of 306
    tracebacks in backend.log were this). Kept here because the server loads
    this file as it starts. Everything else is printed as before."""
    usual = socketserver.BaseServer.handle_error
    if getattr(usual, "_jarvis_quiet", False):
        return

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError,
                                          BrokenPipeError)):
            sys.stderr.write("  a client hung up before the answer was finished\n")
            return
        usual(self, request, client_address)

    handle_error._jarvis_quiet = True
    socketserver.BaseServer.handle_error = handle_error


_quiet_dropped_clients()

# The name it is filed under in Credential Manager. Must match
# BACKEND_TARGET in jarvis-desktop/src-tauri/src/token_store.rs, which reads
# it; test_token_store.py checks the two are the same text.
TARGET = "Jarvis Backend/pairing token"

# Where the desktop app keeps a token typed into ITS Settings - TARGET in
# jarvis-desktop/src-tauri/src/token_store.rs; test_token_store.py checks the
# two are the same text. Only ever checked for being there, by the owner's
# commands below; never printed, never used as the backend's token.
DESKTOP_TARGET = "Jarvis Desktop/pairing token"

# Credential Manager's own limit for a generic credential's secret
# (CRED_MAX_CREDENTIAL_BLOB_SIZE).
_MAX_BLOB = 5 * 512

_ERROR_NOT_FOUND = 1168
_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2


class StoreError(Exception):
    """Credential Manager said no. Carries the Windows error number, never
    the token."""


class Unavailable(StoreError):
    """There is no Credential Manager here (not Windows)."""


# --------------------------------------------------------- Credential Manager

class WindowsStore:
    """advapi32's CredReadW / CredWriteW / CredDeleteW, through ctypes - the
    standard library, so there is no new package to install or audit. The
    same three calls token_store.rs makes, with the same arguments.

    On Linux, `WindowsStore(target)` hands back a `SecretServiceStore` for the
    same target instead (see `__new__`), so the dozen modules that build this
    class by name keep one store and need no change: the same read / write /
    delete, kept in the desktop's own keyring rather than Credential Manager.
    Where neither exists it raises `Unavailable`, exactly as before."""

    def __new__(cls, target: str = TARGET):
        if cls is WindowsStore and os.name != "nt":
            return SecretServiceStore(target)
        return super().__new__(cls)

    def __init__(self, target: str = TARGET):
        if os.name != "nt":
            raise Unavailable("there is no Windows Credential Manager on this system")
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD),
                        ("dwHighDateTime", wintypes.DWORD)]

        class CREDENTIALW(ctypes.Structure):
            _fields_ = [("Flags", wintypes.DWORD),
                        ("Type", wintypes.DWORD),
                        ("TargetName", wintypes.LPWSTR),
                        ("Comment", wintypes.LPWSTR),
                        ("LastWritten", FILETIME),
                        ("CredentialBlobSize", wintypes.DWORD),
                        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                        ("Persist", wintypes.DWORD),
                        ("AttributeCount", wintypes.DWORD),
                        ("Attributes", ctypes.c_void_p),
                        ("TargetAlias", wintypes.LPWSTR),
                        ("UserName", wintypes.LPWSTR)]

        api = ctypes.WinDLL("advapi32", use_last_error=True)
        api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
        api.CredReadW.restype = wintypes.BOOL
        api.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
        api.CredWriteW.restype = wintypes.BOOL
        api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        api.CredDeleteW.restype = wintypes.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        api.CredFree.restype = None
        self._ctypes, self._api, self._cred = ctypes, api, CREDENTIALW
        self.target = target

    def read(self) -> Optional[str]:
        c = self._ctypes
        ptr = c.POINTER(self._cred)()
        if not self._api.CredReadW(self.target, _CRED_TYPE_GENERIC, 0, c.byref(ptr)):
            code = c.get_last_error()
            if code == _ERROR_NOT_FOUND:
                return None
            raise StoreError(f"reading failed (Windows error {code})")
        try:
            cred = ptr.contents
            size = int(cred.CredentialBlobSize)
            raw = c.string_at(cred.CredentialBlob, size) if size and cred.CredentialBlob else b""
        finally:
            self._api.CredFree(c.cast(ptr, c.c_void_p))
        try:
            text = raw.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise StoreError("the stored token is not valid text") from None
        return text or None

    def write(self, token: str) -> None:
        c = self._ctypes
        data = token.encode("utf-8")
        if len(data) > _MAX_BLOB:
            raise StoreError(f"the token is longer than Credential Manager allows ({_MAX_BLOB} bytes)")
        blob = (c.c_ubyte * len(data)).from_buffer_copy(data)
        cred = self._cred()
        cred.Type = _CRED_TYPE_GENERIC
        cred.TargetName = self.target
        cred.UserName = "jarvis"
        cred.CredentialBlobSize = len(data)
        cred.CredentialBlob = c.cast(blob, c.POINTER(c.c_ubyte))
        cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
        ok = self._api.CredWriteW(c.byref(cred), 0)
        code = c.get_last_error()
        c.memset(blob, 0, len(data))       # do not leave the copy lying about
        if not ok:
            raise StoreError(f"saving failed (Windows error {code})")

    def delete(self) -> bool:
        """True if there was one to delete."""
        c = self._ctypes
        if self._api.CredDeleteW(self.target, _CRED_TYPE_GENERIC, 0):
            return True
        code = c.get_last_error()
        if code == _ERROR_NOT_FOUND:
            return False
        raise StoreError(f"deleting failed (Windows error {code})")


# ------------------------------------------------- Linux: the system keyring

#: The program that talks to the keyring. `secret-tool` comes from libsecret
#: (Debian/Ubuntu: `libsecret-tools`; Fedora: `libsecret`), and speaks the
#: freedesktop Secret Service that GNOME Keyring and KDE Wallet both serve.
#: A program, not a Python package, so there is nothing new to install with
#: pip or audit - the same choice the Windows half made with ctypes.
_SECRET_TOOL = "secret-tool"

#: The attribute every Atlas secret is filed under. The value is the very
#: same name Credential Manager uses (TARGET, KEY_TARGET, ...), and the
#: desktop's token_store.rs files its secrets under the same attribute, so the
#: backend and the desktop find each other's entries exactly as they do on
#: Windows. test_token_store.py checks the two spellings agree.
SECRET_ATTRIBUTE = "atlas-target"

#: How long one keyring call may take. A locked keyring can pop a password
#: prompt on the desktop; this is long enough to answer it and short enough
#: that a missing desktop session does not hang the backend.
_SECRET_TIMEOUT = 60


def _secret_tool_path() -> Optional[str]:
    import shutil
    return shutil.which(_SECRET_TOOL)


def _secret_tool_env() -> dict:
    """What secret-tool inherits: the usual names plus the few it needs to
    find the signed-in desktop's keyring, and never the pairing token or any
    other secret this process holds (jarvis_child_env says why)."""
    names = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "DISPLAY", "WAYLAND_DISPLAY")
    try:
        import jarvis_child_env
        return jarvis_child_env.inherited(names=names)
    except Exception:                                       # noqa: BLE001
        keep = ("PATH", "HOME", "LANG") + names
        return {k: v for k, v in os.environ.items() if k in keep and v}


class SecretServiceStore:
    """One named secret in the Linux desktop's keyring, through `secret-tool`.

    The secret goes in on stdin and comes back on stdout - never on a command
    line, where other programs can read it - and an error carries the tool's
    own words, which never include the value. Like Credential Manager, the
    keyring encrypts what it holds to the signed-in user, and any program
    running as that user can ask for it: what this changes is that the value
    is never sitting on disk as readable text."""

    def __init__(self, target: str = TARGET):
        if not sys.platform.startswith("linux"):
            raise Unavailable("there is no Windows Credential Manager or system "
                              "keyring on this system")
        tool = _secret_tool_path()
        if not tool:
            raise Unavailable("the system keyring cannot be reached: install "
                              "secret-tool (libsecret-tools) and a keyring such as "
                              "GNOME Keyring or KDE Wallet")
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            raise Unavailable("the system keyring cannot be reached from here "
                              "(no desktop session is signed in)")
        self.tool = tool
        self.target = target

    def _run(self, args: list, data: Optional[bytes] = None):
        import subprocess
        try:
            return subprocess.run([self.tool, *args], input=data,
                                  capture_output=True, timeout=_SECRET_TIMEOUT,
                                  check=False, env=_secret_tool_env())
        except subprocess.TimeoutExpired:
            raise StoreError("the system keyring did not answer in time (is it "
                             "locked?)") from None
        except OSError as e:
            raise StoreError(f"the system keyring could not be asked "
                             f"({type(e).__name__})") from None

    @staticmethod
    def _why(result) -> str:
        text = (result.stderr or b"").decode("utf-8", "replace").strip()
        text = text.splitlines()[0] if text else ""
        return text[:200] or f"secret-tool exit {result.returncode}"

    def read(self) -> Optional[str]:
        result = self._run(["lookup", SECRET_ATTRIBUTE, self.target])
        if result.returncode != 0:
            if not (result.stderr or b"").strip():
                return None                    # nothing filed under this name
            raise StoreError(f"reading failed ({self._why(result)})")
        try:
            text = (result.stdout or b"").decode("utf-8").strip()
        except UnicodeDecodeError:
            raise StoreError("the stored token is not valid text") from None
        return text or None

    def write(self, token: str) -> None:
        data = token.encode("utf-8")
        if len(data) > _MAX_BLOB:
            raise StoreError(f"the token is longer than the store allows ({_MAX_BLOB} bytes)")
        result = self._run(["store", f"--label={self.target}",
                            SECRET_ATTRIBUTE, self.target], data)
        if result.returncode != 0:
            raise StoreError(f"saving failed ({self._why(result)})")

    def delete(self) -> bool:
        """True if there was one to delete."""
        had = self.read() is not None
        result = self._run(["clear", SECRET_ATTRIBUTE, self.target])
        if result.returncode != 0 and (result.stderr or b"").strip():
            raise StoreError(f"deleting failed ({self._why(result)})")
        return had


#: Tests replace this with a factory of stand-in stores (target -> object
#: with read()/write()/delete()) instead of touching real Credential Manager -
#: the same shape `jarvis_search._STORE_FACTORY` uses for the web search keys.
_STORE_FACTORY: Optional[Callable[[str], object]] = None


def default_store(target: str = TARGET):
    """The real store for `target`, or the reason there is none (a
    StoreError instance). `target` defaults to the pairing token's own name
    so existing callers of `default_store()` are unaffected; every other
    named secret (see `resolve_secret` below) passes its own."""
    if _STORE_FACTORY is not None:
        return _STORE_FACTORY(target)
    try:
        return WindowsStore(target)
    except StoreError as e:
        return e
    except Exception as e:                       # ctypes itself failed to load
        return StoreError(f"Credential Manager could not be opened ({type(e).__name__})")


# --------------------------------------------------------- named secrets

def resolve_secret(env_name: str, target: str, *, environ=None, store=None) -> str:
    """One named secret that can live in Credential Manager instead of a
    plain-text Windows environment variable - a smaller, read-only cousin of
    `resolve()` above, for the IMAP password, the private calendar link and
    the Home Assistant token (ease-of-use audit row 15, "Security G3"). Every
    caller passes its OWN `target`, so one Credential Manager entry per
    secret, the same way `jarvis_search.KEY_TARGETS` files the Exa, Tavily,
    Brave and DeepSeek keys each under their own name.

    UNLIKE `resolve()`: there is no old plain-text FILE to move in here -
    these four secrets were never written to one, only ever typed into a
    Windows user environment variable (which IS plain text; that is the
    whole problem this exists to fix) - so there is nothing to migrate and
    nothing to delete. And unlike the pairing token, none of these is
    required for the backend to run at all, so a store that cannot be
    reached is simply treated as empty; there is no "this run only" state
    and nothing is ever made up.

    ORDER (`resolve()`'s own rule 2, unchanged - "someone who set it meant
    it"):
      1. `env_name` in the environment, if set to a non-blank value.
      2. Otherwise, Credential Manager, under `target`.
      3. Otherwise "" - simply not configured.

    Never raises. A value that came from the ENVIRONMENT is left for
    `jarvis_scrub` to find the way it already does - by `env_name`'s own
    NAME, scanned fresh each time (`_secret_name`), same as before this
    module existed. A value read from Credential Manager instead is handed
    to `jarvis_scrub.register_secret`, because there is no environment
    variable NAME there for that scan to catch - without this call such a
    value would reach the log in clear text the moment it left the
    environment for Credential Manager, the opposite of the point of moving
    it. (This is also why env and store are never both registered: a secret
    that is only sometimes in the environment must not be remembered as
    "known" - and so redacted by value rather than by the shape that also
    reveals nothing sensitive - for the rest of the process's life once it
    briefly was.)"""
    env = os.environ if environ is None else environ
    value = env.get(env_name, "").strip()
    if value:
        return value
    st = store if store is not None else default_store(target)
    if isinstance(st, StoreError):
        return ""
    try:
        value = (st.read() or "").strip()
    except StoreError:
        return ""
    if value:
        try:
            import jarvis_scrub
            jarvis_scrub.register_secret(value)
        except Exception:
            pass
    return value


def store_secret(target: str, value: str, *, store=None) -> None:
    """Save ONE named secret in Credential Manager, and nowhere else.

    The write half of `resolve_secret()` above, for the connect-account card
    (`jarvis_connect_account.py`) and nothing else. The owner's own rule
    (CLAUDE.md rule 3) is that a value is "kept out of anything the app writes
    to disk in plain text", so there is deliberately NO FALLBACK here: if
    Credential Manager refuses, a `StoreError` is raised, the card says so, and
    the value is not written to a file, an environment variable, a database or
    a log. Nothing about this function reads the value back.

    `value` is never returned, never logged and never put in the error
    sentence - a failure carries the Windows error number only, exactly like
    `resolve_secret()`'s store errors.

    A saved value is registered with `jarvis_scrub` at once, for the same
    reason `resolve_secret()` registers one it read from the store: it has left
    the environment for Credential Manager, so there is no environment
    variable NAME for the scrubber's own scan to catch, and without this call
    the value could reach the log in clear text on some later line. (This is
    safe where registering an env-sourced value is not: a value that is now in
    the store for good is not "only sometimes there".)
    """
    text = str(value or "")
    if not text.strip():
        raise StoreError("a secret was not saved because it was empty")
    st = store if store is not None else default_store(target)
    if isinstance(st, StoreError):
        raise st
    st.write(text)
    try:
        import jarvis_scrub
        jarvis_scrub.register_secret(text)
    except Exception:
        pass


# ------------------------------------------------------------------ resolve

@dataclass
class Resolved:
    token: str                 # "" only when there is none at all
    where: str                 # "environment" | "credential-manager" | "old-file" | "this-run-only" | "none"
    made: bool = False         # a new one was made this run
    notes: list = field(default_factory=list)   # plain-English lines, never the token

    def banner(self) -> list:
        """The boot banner's `token` lines. Says where, never what."""
        head = {
            "environment": "from HUD_TOKEN in the environment",
            "credential-manager": f'in Windows Credential Manager, as "{TARGET}"',
            "old-file": "STILL IN THE OLD PLAIN-TEXT FILE (see below)",
            "this-run-only": "NOT SAVED - this run only (see below)",
            "none": "NONE - only this PC can connect",
        }[self.where]
        out = [f"  token      {head}"]
        if self.made and self.where == "credential-manager":
            out.append("             (made on first run; pair the phone with it: the desktop app's")
            out.append("              Settings > Show the token for my phone, or")
            out.append("              py -3 jarvis_token_store.py show  in this folder)")
        out += [f"             {n}" for n in self.notes]
        return out


#: Byte-order marks: the few bytes some editors put at the very start of a
#: text file to say how it is encoded. Windows PowerShell 5.1 writes UTF-16
#: with one by default (`Out-File`, `>`), and UTF-8 with one when asked for
#: `-Encoding UTF8`; Notepad can save either.
_BOMS = ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))


def _read_file(path: Path):
    """(token or None, problem or None). Never raises.

    Read as bytes, then decoded by what the file says it is (bug audit 3,
    CONN-5): a UTF-8 byte-order mark is dropped rather than becoming the
    first character of the token, UTF-16 (either byte order) is decoded as
    UTF-16, and anything else must be UTF-8. A file that is none of those is
    a `problem` sentence - it used to be a UnicodeDecodeError that stopped
    the backend from starting at all. Surrounding spaces and line breaks are
    dropped either way."""
    try:
        if not path.is_file():
            return None, None
        raw = path.read_bytes()
    except OSError as e:
        return None, f"the old token file could not be read ({type(e).__name__})"
    codec = "utf-8"
    for bom, name in _BOMS:
        if raw.startswith(bom):
            raw, codec = raw[len(bom):], name
            break
    try:
        text = raw.decode(codec).strip()
    except UnicodeDecodeError:
        return None, (f"the old token file {path} is not UTF-8 or UTF-16 text, so it was "
                      f"ignored and left where it is")
    return (text or None), None


def _remove(path: Path):
    """None, or why it could not be removed. A leftover `.tmp` beside it (the
    old code wrote there first) goes too."""
    problem = None
    for p in (path, path.with_suffix(".tmp")):
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        except OSError as e:
            problem = f"could not delete {p} ({type(e).__name__})"
    return problem


def resolve(token_file, *, store=None, environ=None,
            make: Callable[[], str] = lambda: secrets.token_urlsafe(32)) -> Resolved:
    """The token the backend should use, and where it lives. See the module
    docstring for the order. `store` defaults to Windows Credential Manager;
    tests pass a stand-in with read/write/delete. Writes no file, ever."""
    token_file = Path(token_file)
    env = os.environ if environ is None else environ
    if store is None:
        store = default_store()
    broken = str(store) if isinstance(store, StoreError) else None
    notes: list = []

    stored = None
    if not broken:
        try:
            stored = store.read()
        except StoreError as e:
            broken = str(e)

    # 1. The old plain-text file, moved in and removed.
    old, problem = _read_file(token_file)
    if problem:
        notes.append(problem + ".")
    kept_old = False
    if old is not None:
        if broken:
            kept_old = True
            notes.append(f"{token_file} is still plain text, because {broken}.")
            notes.append("It was left in place so the phone stays paired.")
        else:
            was = stored
            try:
                if stored != old:
                    store.write(old)
                back = store.read()
            except StoreError as e:
                back, broken = None, str(e)
            if back == old:
                stored = old
                gone = _remove(token_file)
                if was is not None and was != old:
                    # 2026-10-18 (audit F3): a disagreeing file is NOT silently
                    # authoritative. Credential Manager's copy is replaced by the
                    # file's (that is what the phone was last paired with), so
                    # say so on the banner instead of only "moved out".
                    notes.append(f"{token_file} held a DIFFERENT token from Credential "
                                 "Manager; the file's token was the one the phone was last "
                                 "paired with, so it REPLACED Credential Manager's copy.")
                notes.append(f"moved out of the plain-text file {token_file}" +
                             (f" - but {gone}; delete it by hand." if gone
                              else ", which was deleted."))
            else:
                kept_old = True
                why = broken or "the copy read back from Credential Manager did not match"
                notes.append(f"{token_file} is still plain text, because {why}.")
                notes.append("It was left in place so the phone stays paired, but must be")
                notes.append("deleted by hand once Credential Manager works.")

    # 2. The environment wins.
    from_env = env.get("HUD_TOKEN", "").strip()
    if from_env:
        return Resolved(from_env, "environment", notes=notes)

    # 3. The old file, when it could not be moved (it wins, as in step 1),
    # then what Credential Manager holds.
    if kept_old:
        return Resolved(old, "old-file", notes=notes)
    if stored:
        return Resolved(stored, "credential-manager", notes=notes)

    # 4. A new one.
    try:
        made = make()
    except Exception:
        notes.append("a new token could not be made.")
        return Resolved("", "none", notes=notes)
    if not broken:
        try:
            store.write(made)
            if store.read() == made:
                return Resolved(made, "credential-manager", made=True, notes=notes)
            broken = "the copy read back from Credential Manager did not match"
        except StoreError as e:
            broken = str(e)
    notes.append(f"It could not be saved, because {broken}.")
    notes.append("Nothing was written to disk. The phone will need pairing again after every")
    notes.append("restart - or set HUD_TOKEN yourself to keep one token.")
    return Resolved(made, "this-run-only", made=True, notes=notes)


# ---------------------------------------------------------------- the owner

def _desktop_has_token(desktop_store) -> Optional[bool]:
    """Whether the desktop app has a token of its own saved (typed into its
    Settings). None when that cannot be told. Never returns the token."""
    if desktop_store is None:
        try:
            desktop_store = WindowsStore(DESKTOP_TARGET)
        except Exception:
            return None
    try:
        got = desktop_store.read()
    except Exception:
        return None
    return bool(got and str(got).strip())


def _other_sources(environ, desktop_store, *, always_desktop: bool = True) -> list:
    """Plain sentences about the tokens these commands cannot see or change.
    Never contains a token. With `always_desktop` False, the desktop sentence
    is said only when the desktop really has a token saved - `show` passes
    that, so a script that captures its output (docs/BIG-MODEL.md does) is
    not handed a warning on every run."""
    out = []
    if environ.get("HUD_TOKEN", "").strip():
        out.append("HUD_TOKEN is set in this window's environment. A backend started from "
                   "here uses THAT token, not the one in Credential Manager, and 'forget' "
                   "does not change it. To remove it for good, run "
                   "[Environment]::SetEnvironmentVariable('HUD_TOKEN', $null, 'User') "
                   "and open a new window.")
    has = _desktop_has_token(desktop_store)
    if not has and not always_desktop:
        return out
    lead = ("The desktop app has a token of its own saved (typed into its Settings). "
            if has else "")
    out.append(lead + "When the desktop app starts Jarvis, it passes a token typed into its "
               "Settings to the backend, which then uses that one instead. 'forget' cannot "
               "remove it: clear it in the desktop app's Settings first.")
    return out


def _main(argv, *, store=None, desktop_store=None, environ=None) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("show", "where", "forget"):
        print(__doc__.split("FOR THE OWNER", 1)[1].split('"""', 1)[0].strip("\n: "))
        return 2
    env = os.environ if environ is None else environ
    if store is None:
        store = default_store()
    if isinstance(store, StoreError):
        print(f"Cannot reach Credential Manager: {store}")
        return 1
    # `show` prints the token alone on standard output, so it can be piped
    # (`| clip`); everything else it says goes to standard error.
    note_to = sys.stderr if cmd == "show" else sys.stdout
    quiet = cmd == "show"
    try:
        if cmd == "forget":
            had = store.delete()
            print('Deleted. The next start makes a new token; pair every device again.'
                  if had else "There was no saved token.")
            for n in _other_sources(env, desktop_store):
                print(n)
            return 0
        tok = store.read()
    except StoreError as e:
        print(f"Credential Manager refused: {e}")
        return 1
    if tok is None:
        print("There is no saved token in Credential Manager yet. Start Jarvis once and it "
              "makes one.", file=note_to)
        for n in _other_sources(env, desktop_store):
            print(n, file=note_to)
        return 1
    if cmd == "where":
        print(f'Windows Credential Manager > Windows Credentials > "{TARGET}"')
    else:
        print(tok)
    for n in _other_sources(env, desktop_store, always_desktop=not quiet):
        print(n, file=note_to)
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
