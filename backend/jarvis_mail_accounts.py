"""jarvis_mail_accounts.py - more than one mail account, each with a name.

NEW MODULE, shipped whole.

THE OWNER'S ASK (2026-12-23): "I have a lot of different accounts especially
multiple gmails and I'd like Atlas to be able to effectively help me manage it
without it being confusing or missing key details."

THE ACCOUNTS
  * "main" is the one there always was: the two Credential Manager entries
    jarvis_email.py reads, the JARVIS_IMAP_* environment variables, and the
    addresses in Settings, Accounts. Nothing about it moved.
  * Every other account has a name the owner chose ("work"), its own two
    Credential Manager entries, and its own mail server.

What is written to disk (`mail-accounts.json`, in the config folder) is names
and server addresses only. A username or app password is in Windows Credential
Manager and nowhere else (CLAUDE.md rule 3).

Reading is per account. Sending, drafting and tidying still use "main".

Standard library only. Opens nothing on import.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MAIN = "main"
MAX_ACCOUNTS = 6
MAX_NAME = 20

#: Words that cannot BE a name: they are how a person says "the mail itself".
_NOT_A_NAME = frozenset((
    "gmail", "googlemail", "google", "mail", "email", "e-mail", "inbox", "account", "my",
    "the", "a", "an", "other", "another", "second", "third", "new", "all", "both", "every",
    "any", "address", "one", "two", "next", "phone",
))
_NAME_RE = re.compile(r"[a-z0-9][a-z0-9 _-]{0,%d}" % (MAX_NAME - 1))
_LOCK = threading.RLock()


class AccountError(Exception):
    """Something about an account was refused, in words safe to show."""


@dataclass(frozen=True)
class Account:
    id: str
    name: str          # what the owner calls it; "main" until they rename it
    host: str = ""     # "" for main: jarvis_email works it out as it always did
    port: int = 993
    mailbox: str = "INBOX"


def _config_dir() -> Path:
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def path() -> Path:
    return _config_dir() / "mail-accounts.json"


def _read() -> dict:
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _rows() -> list:
    rows = _read().get("accounts")
    return [r for r in rows if isinstance(r, dict) and r.get("id")] \
        if isinstance(rows, list) else []


def _write(rows: list) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"accounts": rows}), encoding="utf-8")
    os.replace(tmp, p)


def targets(account_id: str) -> tuple:
    """(username entry, password entry) in Credential Manager."""
    import jarvis_email as E
    if account_id == MAIN:
        return E.IMAP_USER_TARGET, E.IMAP_PASSWORD_TARGET
    return (f"Jarvis Backend/Mail account {account_id} username",
            f"Jarvis Backend/Mail account {account_id} password")


def credentials(account_id: str = MAIN) -> tuple:
    """(username, password) for one account. Never logged, never returned to
    anything but the one connection about to be made. An environment variable
    speaks for "main" only."""
    import jarvis_email as E
    if not account_id or account_id == MAIN:
        return E.imap_user(), E.imap_password()
    import jarvis_token_store as T
    out = []
    for target in targets(account_id):
        store = T.default_store(target)
        value = ""
        if not isinstance(store, T.StoreError):
            try:
                value = str(store.read() or "").strip()
            except T.StoreError:
                value = ""
        if value:
            try:
                import jarvis_scrub
                jarvis_scrub.register_secret(value)
            except Exception:
                pass
        out.append(value)
    return out[0], out[1]


def address(account_id: str) -> str:
    try:
        return str(credentials(account_id)[0] or "").strip()
    except Exception:
        return ""


def accounts() -> list:
    """Every account that is set up: "main" first when it is, then the rest in
    the order they were added."""
    rows = _rows()
    named = {r["id"]: r for r in rows}
    out = []
    if address(MAIN):
        out.append(Account(MAIN, str(named.get(MAIN, {}).get("name") or MAIN)))
    for r in rows:
        if r["id"] == MAIN:
            continue
        try:
            port = int(r.get("port") or 993)
        except (TypeError, ValueError):
            port = 993
        out.append(Account(str(r["id"]), str(r.get("name") or r["id"]),
                           str(r.get("host") or ""), port,
                           str(r.get("mailbox") or "INBOX")))
    return out


def get(account_id: str) -> Optional[Account]:
    return next((a for a in accounts() if a.id == account_id), None)


def name_of(account_id: str) -> str:
    a = get(account_id or MAIN)
    return a.name if a else MAIN


def names() -> list:
    return [a.name for a in accounts()]


def clean_name(words: object) -> str:
    """The owner's words for an account, lowercased, or "" when they are not a
    usable name."""
    text = " ".join(str(words or "").lower().split())
    if text in _NOT_A_NAME or not _NAME_RE.fullmatch(text):
        return ""
    return text


def resolve(words: object) -> Optional[str]:
    """The account id these words name ("work", or its address), else None."""
    text = " ".join(str(words or "").lower().split())
    if not text:
        return None
    listed = accounts()
    for a in listed:
        if text in (a.name.lower(), a.id) or ("@" in text and address(a.id).lower() == text):
            return a.id
    return None


def check_new_name(words: object) -> str:
    """A name a NEW or renamed account may take, or an AccountError."""
    name = clean_name(words)
    if not name:
        raise AccountError(f"Give the account a short plain name, like work or school "
                           f"(up to {MAX_NAME} letters and numbers).")
    return name


def slot_for(words: object) -> tuple:
    """(account id, name) that connecting "my <words> gmail" should fill.

    No words, or the main account's own name, is "main". The first account
    ever connected is "main" whatever it is called, so the older features
    that only know one account keep working."""
    name = clean_name(words)
    listed = accounts()
    if not name:
        return MAIN, name_of(MAIN)
    found = resolve(name)
    if found:
        return found, name_of(found)
    if not any(a.id == MAIN for a in listed):
        return MAIN, name
    if len(listed) >= MAX_ACCOUNTS:
        raise AccountError(f"There are already {MAX_ACCOUNTS} mail accounts. "
                           "Remove one first.")
    slug = re.sub(r"[^a-z0-9]+", "-", name).strip("-") or "mail"
    taken = {r["id"] for r in _rows()} | {MAIN}
    new_id, n = slug, 2
    while new_id in taken:
        new_id, n = f"{slug}-{n}", n + 1
    return new_id, name


def save(account_id: str, name: str, *, host: str = "", port: int = 993,
         mailbox: str = "INBOX") -> None:
    """Remember an account's name and server (never a username or password)."""
    with _LOCK:
        rows = [r for r in _rows() if r["id"] != account_id]
        row = {"id": account_id, "name": name}
        if account_id != MAIN:
            row.update(host=host, port=int(port), mailbox=mailbox)
        _write(rows + [row])


def rename(account_id: str, words: object) -> str:
    name = check_new_name(words)
    with _LOCK:
        if resolve(name) not in (None, account_id):
            raise AccountError(f"Another account is already called {name}.")
        account = get(account_id)
        if account is None:
            raise AccountError("There is no such mail account.")
        save(account_id, name, host=account.host, port=account.port, mailbox=account.mailbox)
    return name


def remove(account_id: str) -> None:
    """Forget an EXTRA account: its two Credential Manager entries, its name
    and its rules. "main" is removed by the connect card's own Remove."""
    if account_id == MAIN:
        raise AccountError("The main account is removed with its own Remove card.")
    import jarvis_token_store as T
    with _LOCK:
        for target in targets(account_id):
            store = T.default_store(target)
            if isinstance(store, T.StoreError):
                raise AccountError("Windows Credential Manager could not be opened, so "
                                   "nothing was removed.")
            try:
                store.delete()
            except T.StoreError:
                raise AccountError("Windows Credential Manager refused, so the account "
                                   "was not removed.") from None
        _write([r for r in _rows() if r["id"] != account_id])
    try:
        import jarvis_mail_rules
        jarvis_mail_rules.forget_account(account_id)
    except Exception:
        pass


def list_words() -> str:
    """The chat answer to "what email accounts are connected?"."""
    listed = accounts()
    if not listed:
        return ("No mail account is connected. Say \"connect my gmail\" to add one, or "
                "\"connect my work gmail\" to give it a name.")
    lines = [f"- {a.name}: {address(a.id) or 'no address saved'}" for a in listed]
    more = ("Say \"connect my <name> gmail\" to add another, \"check my <name> email\" to "
            "read one, or \"show my email rules\".")
    return "Mail accounts:\n" + "\n".join(lines) + "\n\n" + more
