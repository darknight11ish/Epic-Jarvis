"""test_backup_auto.py - one recovery code, daily backups and extra places
(jarvis_backup_auto.py, 2026-12-29).

No network, no real Credential Manager: the signing key is a fixed 32 bytes.
The harness is test_backup.py's own (scratch folders, fake verdicts)."""
from __future__ import annotations

import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import test_backup as T
from test_backup import B, D, approve, deny, sync_spawn, tier_ask
import jarvis_backup_auto as A

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond
                                                        else ""))


SIGN = b"\x07" * 32
A.signing_key = lambda: SIGN
B._spawn = sync_spawn
SEAMS = dict(gate=approve, tier_of=tier_ask, spawn=sync_spawn)


def setup(code_set=True):
    A._reset_for_tests()
    conf, folder = T.fresh_conf()
    B._save_settings({"folder": str(folder)})
    (conf / "manner.json").write_text('{"a": 1}', encoding="utf-8")
    code = None
    if code_set:
        status, out = A.request_new_code(here=True)
        code = out["recovery_code"]
        status, out = A.request_confirm_code({"code": code}, here=True, **SEAMS)
        assert status == 200, out
    return conf, folder, code


def t_the_code_is_typed_back_and_never_stored():
    conf, folder, _ = setup(code_set=False)
    st, out = A.request_new_code(here=True)
    code = out["recovery_code"]
    st, bad = A.request_confirm_code({"code": "AAAAA-AAAAA-AAAAA-AAAAA"}, here=True, **SEAMS)
    check("a wrong code typed back is refused", st == 400 and not A.ready(), bad)
    st, ok = A.request_confirm_code({"code": code.lower().replace("-", " ")}, here=True, **SEAMS)
    check("the code typed back sets it up", st == 200 and A.ready(), ok)
    stored = A.state_path().read_text()
    check("the code is nowhere on disk", B._clean_code(code) not in B._clean_code(stored), stored)
    check("a phone cannot set up a code", A.request_new_code(here=False)[0] == 403)


def t_a_backup_opens_with_the_one_code_and_nothing_else():
    conf, folder, code = setup()
    out = B.backup_now(str(folder))
    check("no new code is shown", out["recovery_code"] == "", out)
    blob = (folder / out["name"]).read_bytes()
    check("it is the new format", blob.startswith(A.MAGIC2))
    zip_bytes = B.decrypt_blob(blob, code)
    check("the code opens it", "settings/manner.json" in zipfile.ZipFile(io.BytesIO(zip_bytes))
          .namelist())
    try:
        B.decrypt_blob(blob, B.generate_code())
        check("another code does not", False)
    except B.WrongCode:
        check("another code does not", True)
    for where, label in ((len(blob) // 2, "the middle"), (len(blob) - 1, "the signature")):
        hurt = bytearray(blob)
        hurt[where] ^= 1
        try:
            B.decrypt_blob(bytes(hurt), code)
            check(f"a change to {label} is refused", False)
        except B.WrongCode:
            check(f"a change to {label} is refused", True)
    check("the check file says it is whole", B.check_file(folder / out["name"])["ok"])


def t_a_planted_backup_is_refused():
    conf, folder, code = setup()
    real = B.backup_now(str(folder))
    # Someone who can write into the synced folder, with the real public half
    # but their own signing key.
    rec = A._code_record()
    mine = b"\x09" * 32
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    forged = dict(rec, sign_public=A._raw_public(
        Ed25519PrivateKey.from_private_bytes(mine).public_key()).hex())
    blob = A.lock_bytes(b"evil", forged, sign_key=lambda: mine)
    try:
        B.decrypt_blob(blob, code)
        check("a planted file with another signing key is refused", False)
    except B.WrongCode:
        check("a planted file with another signing key is refused", True)


def t_daily_only_if_changed():
    conf, folder, code = setup()
    st, out = A.request_auto({"on": True}, here=True, **SEAMS)
    check("turning it on takes one card", st == 202 and A.auto_on(), out)
    first = [r["name"] for r in B.list_backups(str(folder))]
    check("a first backup is made", len(first) == 1, first)
    again = A.run("auto")
    check("nothing changed, no new file", again["ok"] and not again["made"]
          and len(B.list_backups(str(folder))) == 1, again)
    (conf / "speed.jsonl").write_text('{"x": 2}\n', encoding="utf-8")
    noise = A.run("auto")
    check("a measurement file alone does not count", not noise["made"], noise)
    (conf / "manner.json").write_text('{"a": 2}', encoding="utf-8")
    time.sleep(1.1)
    changed = A.run("auto")
    check("a real change makes a new file", changed["made"]
          and len(B.list_backups(str(folder))) == 2, changed)
    check("it is not due again for a day", not A.due() and A.due(time.time() + A.CHECK_EVERY_S + 1))
    st, out = A.request_auto({"on": False}, here=False)
    check("off needs no card, from any device", st == 200 and not A.auto_on(), out)


def t_a_denied_card_leaves_it_off():
    conf, folder, code = setup()
    A.request_auto({"on": True}, here=True, gate=deny, tier_of=tier_ask, spawn=sync_spawn)
    check("a no leaves automatic backups off", not A.auto_on())
    conf, folder, _ = setup(code_set=False)
    check("no code, no automatic backups", A.request_auto({"on": True}, here=True)[0] == 409)


def t_replacing_the_code_takes_a_card():
    conf, folder, old = setup()
    first = B.backup_now(str(folder))
    st, out = A.request_new_code(here=True)
    new = out["recovery_code"]
    A.request_confirm_code({"code": new}, here=True, gate=deny, tier_of=tier_ask, spawn=sync_spawn)
    blob = (folder / B.backup_now(str(folder))["name"]).read_bytes()
    check("a no keeps the old code", B.decrypt_blob(blob, old)[:2] == b"PK")
    st, out = A.request_new_code(here=True)
    new = out["recovery_code"]
    st, out = A.request_confirm_code({"code": new}, here=True, **SEAMS)
    time.sleep(1.1)
    later = (folder / B.backup_now(str(folder))["name"]).read_bytes()
    check("a yes switches to the new code", st == 202 and B.decrypt_blob(later, new)[:2] == b"PK")
    check("an older file still opens with its old code",
          B.decrypt_blob((folder / first["name"]).read_bytes(), old)[:2] == b"PK")


def _fake(folder, days_ago, record=None, tag=""):
    at = time.time() - days_ago * 86400
    name = B._file_name(at)
    (folder / name).write_bytes(A.lock_bytes(b"x" * 8, record))
    return name


def t_old_copies():
    conf, folder, code = setup()
    old = _fake(folder, 40)
    older = _fake(folder, 30)
    recent = _fake(folder, 3)
    A.retain(str(folder))
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("older than two weeks goes, recent stays", names == {recent}, names)
    for n in (old, older):
        (folder / n).write_bytes(A.lock_bytes(b"x" * 8))
    st, out = A.request_options({"keep": old, "on": True}, here=True)
    A.retain(str(folder))
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("one marked keep stays", names == {recent, old}, names)
    (folder / recent).unlink()
    A.retain(str(folder), now=time.time() + 400 * 86400)
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("the newest is never removed, however old", old in names, names)
    st, out = A.request_options({"keep_days": 3}, here=True)
    check("too few days is refused", st == 400)


def t_extra_places_and_hiding():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    B.backup_now(str(folder))
    st, out = A.request_place({"place": "usb", "path": str(usb)}, here=True, gate=deny,
                              tier_of=tier_ask, spawn=sync_spawn)
    check("a no adds nothing", "usb" not in A.places())
    st, out = A.request_place({"place": "usb", "path": str(usb)}, here=True, **SEAMS)
    newest = B.list_backups(str(folder))[0]["name"]
    check("a yes adds it and copies the newest", st == 202 and (usb / newest).is_file(), out)
    check("the copy is the same locked file",
          (usb / newest).read_bytes() == (folder / newest).read_bytes())
    st, out = A.request_options({"hide": "usb"}, here=False)
    check("hiding turns it off, from any device", "usb" in A.hidden() and "usb" not in A.places(),
          out)
    check("... the copies stay", (usb / newest).is_file())
    st, out = A.request_options({"show": "usb"}, here=False)
    check("show brings it back", "usb" not in A.hidden())
    st, out = A.request_place({"place": "second_pc", "path": "\\\\example.com\\share"}, here=True,
                              **SEAMS)
    check("a public address is refused for the second PC", st == 400, out)
    for good in ("my-pc.tail1234.ts.net", "100.101.102.103"):
        check(f"{good} counts as private", A._private_host(good))
    for bad in ("192.168.1.5", "example.com", "101.101.102.103"):
        check(f"{bad} does not", not A._private_host(bad))


def t_before_update_stops_an_update_when_it_cannot_back_up():
    conf, folder, code = setup()
    check("off by default", A.before_update() is None)
    A.request_options({"before_update": True}, here=True)
    check("on: a backup is made", A.before_update() is None and B.list_backups(str(folder)))
    B._save_settings({"folder": str(folder / "gone")})
    said = A.before_update()
    check("if it cannot, the update is stopped with a sentence", said and "did not update" in said,
          said)


def t_phone_and_story_code():
    conf, folder, code = setup()
    st, out = B.request_prepare(here=False, device="d1")
    check("with one code the phone's press just makes the backup",
          st == 200 and out["one_code"] and "recovery_code" not in out
          and len(B.list_backups(str(folder))) == 1, out)
    v = A.view(here=False)
    check("the phone view has no paths", "path" not in json.dumps(v), v)


def t_restore_keeps_program_files_unless_ticked():
    conf, folder, code = setup()
    backend = T.fake_backend()
    out = B.backup_now(str(folder))
    seen = []
    for program in (False, True):
        A._reset_for_tests()
        B._reset_for_tests()
        B._save_settings({"folder": str(folder)})
        B.request_restore({"name": out["name"], "code": code, "program": program}, here=True,
                          gate=approve, tier_of=tier_ask, spawn=sync_spawn,
                          armed=lambda: True, apply_fn=lambda z: seen.append(
                              [n for n in zipfile.ZipFile(io.BytesIO(z)).namelist()
                               if n.startswith(B.SOURCE_PREFIX)]) or {})
    check("program files are left out unless ticked", seen and seen[0] == [], seen)
    check("... and go back when ticked", len(seen) > 1 and seen[1], seen)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                check(f"{name} did not crash", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
