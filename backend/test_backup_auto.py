"""test_backup_auto.py - one recovery code, daily backups and extra places
(jarvis_backup_auto.py, 2026-12-29).

No network, no real Credential Manager: the signing key is a fixed 32 bytes.
The harness is test_backup.py's own (scratch folders, fake verdicts)."""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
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
    old = [_fake(folder, d) for d in (13, 10, 9, 8)]
    recent = [_fake(folder, d) for d in (6, 5, 4, 2, 1)]
    A.retain(str(folder))
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("only the newest five stay", names == set(recent), names)
    old = [_fake(folder, d) for d in (40, 30)]
    A.request_options({"keep": old[0], "on": True}, here=True)
    A.retain(str(folder))
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("one marked keep stays", names == set(recent) | {old[0]}, names)
    A.retain(str(folder), now=time.time() + 400 * 86400)
    names = {r["name"] for r in B.list_backups(str(folder))}
    check("age alone never removes one of the five", set(recent) <= names, names)


def _facts(conf, n):
    import sqlite3
    db = sqlite3.connect(conf / "memory.db")
    db.execute("CREATE TABLE IF NOT EXISTS facts (x)")
    db.execute("DELETE FROM facts")
    db.executemany("INSERT INTO facts VALUES (?)", [(i,) for i in range(n)])
    db.commit()
    db.close()


def t_vanished_data_stops_the_cleanup():
    conf, folder, code = setup()
    told = []
    A._notice, real = told.append, A._notice
    try:
        _facts(conf, 40)
        B.backup_now(str(folder))
        old = [_fake(folder, d) for d in (30, 29, 28, 27, 26, 25)]
        _facts(conf, 3)
        B.backup_now(str(folder))
        rows = {r["name"] for r in B.list_backups(str(folder))}
        check("data vanished: nothing old is deleted", set(old) <= rows and A.held(), rows)
        check("it says what, once", len(told) == 1 and "remembers" in A.view()["warning"], told)
        B.backup_now(str(folder))
        check("told once, not every time", len(told) == 1 and set(old) <= {
            r["name"] for r in B.list_backups(str(folder))}, told)
        st, out = B.request_delete_older(here=True, gate=approve, tier_of=tier_ask,
                                         spawn=sync_spawn)
        check("delete-older is refused meanwhile", st == 409, out)
        check("a phone cannot say it was meant",
              A.request_options({"accept_shrink": True}, here=False)[0] == 403 and A.held())
        A.request_options({"accept_shrink": True}, here=True)
        B.backup_now(str(folder))
        rows = {r["name"] for r in B.list_backups(str(folder))}
        check("after the owner says so, old ones go again", not A.held()
              and len([n for n in old if n in rows]) == 4, rows)
        _facts(conf, 40)
        B.backup_now(str(folder))
        _facts(conf, 3)
        B.backup_now(str(folder))
        _facts(conf, 4)
        B.backup_now(str(folder))
        check("a trickle of new data does not end the hold", A.held())
        _facts(conf, 40)
        B.backup_now(str(folder))
        check("data that comes back ends the hold by itself", not A.held())
    finally:
        A._notice = real


def t_presses_do_not_push_out_days():
    conf, folder, code = setup()
    days = [_fake(folder, d) for d in (5, 4, 3, 2, 1)]
    now = [B.backup_now(str(folder))["name"] for _ in range(6)]
    rows = {r["name"] for r in B.list_backups(str(folder))}
    check("six presses today keep the four days before", set(days[1:]) <= rows
          and days[0] not in rows and set(now) <= rows, rows)
    A.retain(str(folder), now=time.time() + 86400)
    check("today's copies stay while today is the newest day",
          set(now) <= {r["name"] for r in B.list_backups(str(folder))})


def t_an_unreadable_database_keeps_the_hold():
    conf, folder, code = setup()
    _facts(conf, 40)
    B.backup_now(str(folder))
    _facts(conf, 0)
    B.backup_now(str(folder))
    A.watch({"databases": {}, "excluded_dbs": ["memory.db (could not be read)"]})
    check("unreadable is not recovered", A.held())


def t_emptied_story_recordings_hold():
    conf, folder, code = setup()
    A.watch({"databases": {}, "stories": {"files": 12}})
    A.watch({"databases": {}})
    check("a run without the stories raises nothing", not A.held())
    A.watch({"databases": {}, "stories": {"files": 0}})
    check("emptied recordings stop the cleanup", A.held())


def t_a_small_change_is_not_vanishing():
    conf, folder, code = setup()
    for n in (4, 0, 30, 20):
        _facts(conf, n)
        B.backup_now(str(folder))
    check("small numbers and normal tidying raise nothing", not A.held())


def t_a_failure_and_old_backups_are_told():
    conf, folder, code = setup()
    told = []
    A._notice, real = told.append, A._notice
    try:
        A.request_auto({"on": True}, here=True, **SEAMS)
        check("all well: nothing for the briefing", A.briefing_lines() == [], A.briefing_lines())
        B._save_settings({"folder": str(folder / "gone")})
        A.run("auto", force=True)
        A.run("auto", force=True)
        check("one notice for a failure, not one an hour", len(told) == 1, told)
        check("the briefing says it", "failed" in " ".join(A.briefing_lines()))
        B._save_settings({"folder": str(folder)})
        B.backup_now(str(folder))
        check("a good backup clears the failure", A.view()["warning"] == "",
              A.view()["warning"])
        for r in B.list_backups(str(folder)):
            (folder / r["name"]).unlink()
        stale = _fake(folder, 9)
        A.save({"last_ok_at": time.time() - 9 * 86400, "checked_at": time.time()})
        told.clear()
        A.tick()
        A.tick()
        check("an old backup is told once", len(told) == 1 and "3 days" in told[0], told)
        check("and is in the briefing", "3 days" in " ".join(A.briefing_lines()), stale)
    finally:
        A._notice = real


def t_checking_the_code():
    conf, folder, code = setup()
    check("not due for a new code", not A.code_check_due())
    later = time.time() + A.CODE_CHECK_EVERY_S + 60
    check("due after three months", A.code_check_due(later))
    st, out = A.request_check_code({"code": code}, here=True)
    check("no backup yet is said", st == 409, out)
    B.backup_now(str(folder))
    st, out = A.request_check_code({"code": B.generate_code()}, here=True)
    check("a wrong code is refused", st == 400 and A.load().get("code_checked_at") is None, out)
    check("a phone cannot check", A.request_check_code({"code": code}, here=False)[0] == 403)
    st, out = A.request_check_code({"code": code}, here=True)
    check("the right code opens the newest", st == 200 and A.load()["code_checked_at"], out)
    check("the code is not kept", B._clean_code(code) not in
          B._clean_code(A.state_path().read_text()))
    A.request_options({"hide": "code_check"}, here=True)
    check("it can be switched off", not A.code_check_due(later + A.CODE_CHECK_EVERY_S))


def t_restore_keeps_permissions_unless_ticked():
    conf, folder, code = setup()
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("jarvis-framework.toml", "x")
        zf.writestr("settings/manner.json", "{}")
        zf.writestr("settings/asks_first.json", "{}")
        zf.writestr("manifest.json", "{}")
    cut = zipfile.ZipFile(io.BytesIO(B._without_permissions(zip_buf.getvalue())[0])).namelist()
    check("the permission settings are left out", "jarvis-framework.toml" not in cut and
          not any("asks_first" in n for n in cut)
          and "settings/manner.json" in cut, cut)
    off = B.restore_card("x.jbak", {"restore_permissions": False})
    on = B.restore_card("x.jbak", {"restore_permissions": True})
    check("the card says which", "stay as they are now" in off
          and "replace today's" in on)
    check("the card says what is not carried", "Voice training" in off and "Check Settings" in off)
    A.save({"code": None})
    check("a PC with no code is told to set it up again",
          "daily backups" in B.restore_card("x.jbak", {}))


def t_an_unreadable_file_is_never_deleted():
    conf, folder, code = setup()
    old = [_fake(folder, d) for d in (60, 50, 40, 30, 25, 20)]
    real_open = A.kind_of
    A.kind_of = lambda p: "unknown"
    try:
        A.retain(str(folder))
    finally:
        A.kind_of = real_open
    check("nothing that cannot be read goes", len(B.list_backups(str(folder))) == len(old))


def t_a_damaged_settings_file_changes_and_deletes_nothing():
    conf, folder, code = setup()
    A.save({"before_update": True, "auto": True})
    A.state_path().write_text("{broken", encoding="utf-8")
    check("the last good copy is used", A.ready() and A.before_update_on())
    A.state_path().with_name(A.STATE_FILE + ".bak").write_text("{broken", encoding="utf-8")
    old = [_fake(folder, d, A.make_record(B.generate_code())) for d in (60, 50, 40, 30, 25, 20)]
    A.retain(str(folder))
    check("with neither readable, nothing is deleted", len(B.list_backups(str(folder))) == len(old))
    check("an update is stopped", "did not update" in (A.before_update() or ""))
    st, out = A.handle_post(A.OPTIONS_ROUTE, {"hide": "usb"}, here=True)
    check("nothing is written over it", st == 503 and A.state_path().read_text() == "{broken", out)


def t_an_extra_place_only_loses_what_atlas_copied():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    other = A.make_record(B.generate_code())
    strangers = [_fake(usb, d, other) for d in (90, 80, 70, 60, 50, 40, 30, 20)]
    for d in range(1, 8):
        (usb / B._file_name(time.time() - (100 + d) * 86400)).write_bytes(
            B.encrypt_blob(b"x", B.generate_code()))
    before = {r["name"] for r in B.list_backups(str(usb))}
    A.save({"places": {"usb": str(usb)}})
    A.run("auto", force=True)
    A.mirror()
    after = {r["name"] for r in B.list_backups(str(usb))}
    check("files Atlas did not put there all stay", before <= after, before - after)
    newest = B.list_backups(str(folder))[0]["name"]
    (usb / newest).write_bytes(b"\0" * (usb / newest).stat().st_size)
    A.mirror()
    check("a damaged copy of the same size is replaced",
          (usb / newest).read_bytes() == (folder / newest).read_bytes())


def t_a_lost_file_is_not_called_unchanged():
    conf, folder, code = setup()
    first = A.run("auto", force=True)
    (folder / first["name"]).unlink()
    time.sleep(1.1)
    again = A.run("auto")
    check("a deleted last backup is made again", again["made"], again)
    (folder / again["name"]).write_bytes(b"")
    time.sleep(1.1)
    check("so is an emptied one", A.run("auto")["made"])


def t_a_missing_database_is_shown():
    conf, folder, code = setup()
    real = B._snapshot_db
    (conf / "goals.db").write_bytes(b"not a database at all")
    out = A.run("auto", force=True)
    check("the warning says what is missing", "goals.db" in A.view()["warning"], A.view())


def t_the_clock_and_the_phone():
    conf, folder, code = setup()
    A.save({"checked_at": time.time() + 400 * 86400})
    check("a time in the future does not stop backups", A.due())
    st, one = B.request_prepare(here=False, device="d1")
    st, two = B.request_prepare(here=False, device="d1")
    check("pressing twice makes one file", len(B.list_backups(str(folder))) == 1, two)


def t_off_cancels_a_waiting_card():
    conf, folder, code = setup()
    pending = []
    A.request_auto({"on": True}, here=True, gate=approve, tier_of=tier_ask, spawn=pending.append)
    A.request_auto({"on": False}, here=True)
    pending[0]()
    check("a yes after off does nothing", not A.auto_on())


def t_overlapping_folders():
    conf, folder, code = setup()
    inside = folder / "sub"
    inside.mkdir()
    st, out = A.request_place({"place": "cloud", "path": str(inside)}, here=True, **SEAMS)
    check("a folder inside the backup folder is refused", st == 400, out)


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


def t_a_real_restore_into_a_scratch_folder():
    import sqlite3
    conf, folder, code = setup()
    db = sqlite3.connect(conf / "goals.db")
    db.execute("create table g(x)")
    db.execute("insert into g values ('the original')")
    db.commit()
    db.close()
    T.fake_backend()
    first = A.run("auto", force=True)
    again = A.run("auto")
    check("an unchanged real database is not a change", not again["made"], again)
    blob = (folder / first["name"]).read_bytes()
    # A new PC: empty settings, no signing key - only the code and the file.
    new_conf, _ = T.fresh_conf()
    A.signing_key = lambda: (_ for _ in ()).throw(AssertionError("restore must not need it"))
    try:
        applied = B._apply_restore(B._without_source(B.decrypt_blob(blob, code)))
    finally:
        A.signing_key = lambda: SIGN
    db = sqlite3.connect(new_conf / "goals.db")
    got = db.execute("select x from g").fetchall()
    db.close()
    check("the rows come back on a new PC", got == [("the original",)], (got, applied))


def t_stories_come_back_through_the_code():
    conf, folder, code = setup()
    desk = T._scratch_dir("desk")
    (desk / "tale.txt").write_text("once", encoding="utf-8")
    B._story_root = lambda: desk
    B.set_stories(True)
    out = B.backup_now(str(folder))
    st, got = B.request_restore_stories({"name": out["name"], "code": code}, here=True)
    check("the story copy opens with the one code", st == 200 and got["files"] == 1, got)
    st, got = B.request_restore_stories({"name": out["name"], "code": B.generate_code()},
                                        here=True)
    check("... and not with another", st == 400, got)


def t_failures_are_said_and_retried():
    conf, folder, code = setup()
    A.save({"auto": True})
    B._save_settings({"folder": str(folder / "unplugged")})
    out = A.run("auto")
    check("a missing folder is a failure with words", not out["ok"] and out["message"], out)
    check("it is shown", "failed" in A.view()["warning"], A.view())
    check("retried after an hour, not a day", not A.due() and A.due(time.time() + 3601))
    B._save_settings({"folder": str(folder)})
    A.signing_key = lambda: b"\x08" * 32
    try:
        out = A.run("auto", force=True)
    finally:
        A.signing_key = lambda: SIGN
    check("a lost signing key asks for a new code", not out["ok"] and "recovery code" in
          out["message"], out)


def t_a_dead_place_does_not_stop_the_backup():
    conf, folder, code = setup()
    A.save({"places": {"usb": str(folder / "not-plugged-in")}})
    out = A.run("auto", force=True)
    check("the backup is still made", out["ok"] and out["made"], out)
    check("and the missing place is named", "USB" in A.view()["warning"], A.view())
    st, got = A.request_place({"place": "cloud", "path": str(folder)}, here=True)
    check("the main folder is refused as a second place", st == 400, got)


def t_a_press_makes_a_backup_and_copies_it():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    A.save({"places": {"usb": str(usb)}})
    st, out = B.request_backup_now(here=True)
    check("a press works with one code", st == 200 and out["recovery_code"] == ""
          and (usb / out["name"]).is_file(), out)


def t_unreadable_settings_delete_nothing_on_a_press():
    conf, folder, code = setup()
    old = [_fake(folder, d) for d in (60, 50, 40, 30, 25, 22, 21, 20)]
    A.request_options({"keep": old[0], "on": True}, here=True)
    spare = A.state_path().with_name(A.STATE_FILE + ".bak")
    good = spare.read_text()
    A.state_path().unlink()
    check("a missing settings file falls back to the copy", A.ready() and old[0] in A.kept_names())
    A.state_path().write_text("{x", encoding="utf-8")
    spare.write_text("{x", encoding="utf-8")
    st, out = B.request_backup_now(here=True)
    check("a press with unreadable settings changes nothing",
          st == 503 and len(B.list_backups(str(folder))) == len(old), out)


def t_delete_older_cleans_places_only_after_the_fresh_copy():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    A.save({"places": {"usb": str(usb)}})
    A.run("auto", force=True)
    first = B.list_backups(str(usb))[0]["name"]
    time.sleep(1.1)
    (conf / "manner.json").write_text('{"a": 9}', encoding="utf-8")
    away = usb.with_name(usb.name + "-unplugged")
    usb.rename(away)
    done = B._delete_older_now(str(folder))
    check("an unplugged place is named", done["away"] == ["the USB drive"], done)
    away.rename(usb)
    A.mirror()
    names = {r["name"] for r in B.list_backups(str(usb))}
    check("when it comes back the old copy goes and the fresh one is there",
          names == {done["fresh"]["name"]}, (names, first))


def t_a_new_folder_for_a_place_is_not_cleaned_of_strangers():
    conf, folder, code = setup()
    usb, other = T._scratch_dir("usb"), T._scratch_dir("usb")
    A.request_place({"place": "usb", "path": str(usb)}, here=True, **SEAMS)
    names = [_fake(folder, d) for d in (60, 50, 40, 30, 25, 22, 21)]
    A.save({"copied": {"usb": names}, "copied_path": {"usb": str(usb)}})
    for n in names:
        (other / n).write_bytes((folder / n).read_bytes())
    A.request_place({"place": "usb", "path": str(other)}, here=True, **SEAMS)
    A.run("auto", force=True)
    check("the owner's files in the new folder stay",
          all((other / n).is_file() for n in names))


def t_hiding_cancels_a_waiting_card():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    pending = []
    A.request_place({"place": "usb", "path": str(usb)}, here=True, gate=approve,
                    tier_of=tier_ask, spawn=pending.append)
    A.request_options({"hide": "usb"}, here=False)
    pending[0]()
    check("a yes after hiding adds nothing", "usb" not in A.places() and "usb" in A.hidden())


def t_a_missing_database_does_not_pile_up_copies():
    conf, folder, code = setup()
    (conf / "goals.db").write_bytes(b"not a database at all")
    A.run("auto")
    again = A.run("auto")
    check("nothing changed, no new file even with a gap", not again["made"], again)


def t_a_safety_copy_is_not_sent_to_places():
    conf, folder, code = setup()
    usb = T._scratch_dir("usb")
    A.run("auto", force=True)
    time.sleep(1.1)
    safety = B.backup_now(str(folder), one_code=False)
    A.save({"places": {"usb": str(usb)}})
    A.mirror()
    check("only one-code files are copied", not (usb / safety["name"]).exists()
          and B.list_backups(str(usb)))


# ---------------------------------------------------- the 2026-12-30 weaknesses

PERMISSION_FILES = ("approvals-mode.json", "live-cloud.json", "folders.json",
                    "mcp-approved.json", "private-plugins-approved.json",
                    "escalate-cloud.json", "a-file-added-next-year.json")


def _db(path, *sql):
    db = sqlite3.connect(path)
    for s in sql:
        db.execute(s)
    db.commit()
    db.close()


def _one(path, sql):
    db = sqlite3.connect(path)
    try:
        return db.execute(sql).fetchone()[0]
    finally:
        db.close()


def _permission_world():
    conf, folder, code = setup()
    for name in PERMISSION_FILES:
        (conf / name).write_text('{"was": "loose"}', encoding="utf-8")
    (conf / "chatbot").mkdir()
    (conf / "chatbot" / "api-money.json").write_text('{"limit": 999}', encoding="utf-8")
    (conf / "skills" / "old-skill").mkdir(parents=True)
    (conf / "skills" / "old-skill" / "SKILL.md").write_text("x", encoding="utf-8")
    _db(conf / "schedule.db", "CREATE TABLE jobs (id TEXT, approval TEXT)",
        "INSERT INTO jobs VALUES ('a', '{\"status\": \"approved\"}')")
    _db(conf / "jobs.db", "CREATE TABLE job_grants (id TEXT, state TEXT)",
        "INSERT INTO job_grants VALUES ('g', 'granted')")
    _db(conf / "projects.db", "CREATE TABLE projects (id TEXT, shareable INTEGER, "
        "auto_route_cloud INTEGER)", "INSERT INTO projects VALUES ('p', 1, 1)")
    zip_bytes = B.build_archive()[0]
    for name in PERMISSION_FILES:
        (conf / name).write_text('{"now": "strict"}', encoding="utf-8")
    (conf / "chatbot" / "api-money.json").write_text('{"limit": 1}', encoding="utf-8")
    (conf / "skills" / "old-skill" / "SKILL.md").unlink()
    (conf / "skills" / "old-skill").rmdir()
    (conf / "manner.json").write_text('{"a": 9}', encoding="utf-8")
    return conf, folder, zip_bytes


def _restore(folder, zip_bytes, permissions):
    name = "jarvis-backup-20260101-000000.jbak"
    code = B.generate_code()
    (folder / name).write_bytes(B.encrypt_blob(zip_bytes, code))
    st, out = B.request_restore({"name": name, "code": code, "permissions": permissions},
                                here=True, gate=approve, tier_of=tier_ask, spawn=sync_spawn,
                                armed=lambda: True,
                                safety_fn=lambda: B.backup_now(str(folder), stories=False,
                                                               one_code=False))
    assert st == 202, out
    got = B.take_restore_result() or {}
    B.dismiss_restore_result()
    assert got.get("outcome") == "restored", got
    return got


def t_restore_brings_back_no_permission_unless_ticked():
    conf, folder, zip_bytes = _permission_world()
    got = _restore(folder, zip_bytes, False)
    for name in PERMISSION_FILES:
        check(f"{name} stays as it is today", "strict" in (conf / name).read_text(), name)
    check("the spending limit is not raised",
          "999" not in (conf / "chatbot" / "api-money.json").read_text())
    check("a removed skill does not come back", not (conf / "skills" / "old-skill").exists())
    check("harmless settings do come back", (conf / "manner.json").read_text() == '{"a": 1}')
    check("a scheduled job comes back without its saved yes",
          _one(conf / "schedule.db", "SELECT approval FROM jobs") is None)
    check("no job grant comes back", _one(conf / "jobs.db", "SELECT COUNT(*) FROM job_grants") == 0)
    check("a project's cloud sharing is off", _one(
        conf / "projects.db", "SELECT shareable + auto_route_cloud FROM projects") == 0)
    check("the owner is told what was left alone",
          "a-file-added-next-year.json" in got["message"]
          and "approvals-mode.json" in got["message"], got["message"])

    conf, folder, zip_bytes = _permission_world()
    _restore(folder, zip_bytes, True)
    check("ticked: the old permission files come back",
          all("loose" in (conf / n).read_text() for n in PERMISSION_FILES))
    check("ticked: the saved yeses come back", _one(
        conf / "schedule.db", "SELECT approval FROM jobs") is not None
        and _one(conf / "jobs.db", "SELECT COUNT(*) FROM job_grants") == 1
        and (conf / "skills" / "old-skill").exists())


def t_held_names_however_windows_would_read_them():
    for name in ("addons/private/Skills/x/SKILL.md", "addons/private/plugins./p/plugin.json",
                 "ADDONS/skills/x", "settings/checkin_list.json", "settings/jobs.json",
                 "db/approvals.db", "db/anything.json"):
        check(f"{name} is held back without the tick", B.held_without_tick(name))
    for name in ("db/memory.db", "db/medical/health.db", "db/privacy/tracker.db",
                 "addons/private/notes.txt", "settings/manner.json", "notes/a.md"):
        check(f"{name} still comes back", not B.held_without_tick(name))
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory(dir=str(T.TMP)) as tmp:
        path = Path(tmp) / "a.db"
        _db(path, "CREATE TABLE job_grants (id)", "INSERT INTO job_grants VALUES (1)")
        with zipfile.ZipFile(buf, "w") as zf:
            zf.write(path, "db/Jobs.db")
        out, _held = B._without_permissions(buf.getvalue())
        with zipfile.ZipFile(io.BytesIO(out)) as zf:
            path.write_bytes(zf.read("db/Jobs.db"))
        check("a differently cased database is still cleared",
              _one(path, "SELECT COUNT(*) FROM job_grants") == 0)


def t_repeating_and_running_jobs_come_back_stopped():
    import jarvis_schedule as S
    with tempfile.TemporaryDirectory(dir=str(T.TMP)) as tmp:
        path = Path(tmp) / "schedule.db"
        S.Scheduler(path)._db().close()
        row = ("INSERT INTO jobs (id, kind, text, state, due, rule, action, created, changed) "
               "VALUES ('%s', '%s', '', '%s', 1, %s, %s, 1, 1)")
        rule = "'{\"every\": \"day\", \"at\": \"09:00\"}'"
        _db(path, row % ("watch", "tell_me", "active", rule, "NULL"),
            row % ("runs", "reminder", "active", "NULL", "'{\"quick\": \"x\"}'"),
            row % ("plain", "reminder", "active", rule, "NULL"),
            row % ("asking", "reminder", "waiting", "NULL", "NULL"))
        path.write_bytes(B._without_saved_yes(path.read_bytes(),
                                              B.PERMISSION_RESETS["db/schedule.db"]))
        conn = sqlite3.connect(path)
        got = dict(conn.execute("SELECT id, state FROM jobs").fetchall())
        conn.close()
        check("a repeating job a card allowed comes back paused", got.get("watch") == "paused", got)
        check("a reminder that runs something comes back paused", got.get("runs") == "paused", got)
        check("a plain repeating reminder keeps running", got.get("plain") == "active", got)
        check("a request still waiting on its card is dropped", "asking" not in got, got)

        path = Path(tmp) / "jobs.db"
        _db(path, "CREATE TABLE jobs (id, state)",
            "INSERT INTO jobs VALUES ('a','queued'), ('b','done')")
        path.write_bytes(B._without_saved_yes(path.read_bytes(),
                                              B.PERMISSION_RESETS["db/jobs.db"]))
        check("an unfinished background job does not run again",
              _one(path, "SELECT state FROM jobs WHERE id='a'") == "cancelled"
              and _one(path, "SELECT state FROM jobs WHERE id='b'") == "done")


def t_leftover_unlocked_copies_are_removed():
    root = Path(tempfile.mkdtemp(dir=str(T.TMP)))
    old = time.time() - 3600

    def folder(name, *files, age=old):
        d = root / name
        d.mkdir()
        for f in files:
            (d / f).write_bytes(b"secret")
            os.utime(d / f, (age, age))
        os.utime(d, (age, age))
        return d

    mine = folder("jarvis-backup-tmp-abcd1234", "memory.db", "memory.db-wal")
    before_change = folder("jarvis-backup-zz_zz999", "chat-history.db")
    running = folder("jarvis-backup-tmp-running1", "memory.db", age=time.time())
    foreign = folder("jarvis-backup-tmp-foreign1", "memory.db", "thesis.docx")
    other = folder("jarvis-backup-my-own-stuff", "memory.db")
    outside = Path(tempfile.mkdtemp(dir=str(T.TMP)))
    (outside / "memory.db").write_bytes(b"keep me")
    os.utime(outside / "memory.db", (old, old))
    link = root / "jarvis-backup-tmp-linked12"
    try:
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
    except OSError:
        print("SKIPPED the link check: no link could be made here")
    removed = B.clean_temp_leftovers(root)
    check("leftover working folders are removed",
          removed == 2 and not mine.exists() and not before_change.exists(), removed)
    check("one still in use, a foreign one and another name stay",
          running.exists() and foreign.exists() and other.exists())
    check("a link is never followed", (outside / "memory.db").read_bytes() == b"keep me")
    with tempfile.TemporaryDirectory(prefix=B.TEMP_PREFIX) as real:
        check("the name a backup really uses is one the cleanup knows",
              bool(B._TEMP_NAME.fullmatch(Path(real).name)), real)

    called, saved = [], B.clean_temp_leftovers
    B.clean_temp_leftovers = lambda *a, **k: called.append(1)
    started = A.start
    A.start = lambda: None
    try:
        class H:
            def do_GET(self):
                pass

            def do_POST(self):
                pass
        B.install(H, origin_ok=None, token_ok=None, read_body=None)
    finally:
        B.clean_temp_leftovers, A.start = saved, started
    check("it runs when Atlas starts", called == [1])


def t_story_copies_go_to_the_extra_places():
    conf, folder, code = setup()
    desk = T._a_desk()
    cloud = Path(tempfile.mkdtemp(dir=str(T.TMP), prefix="cloud-"))
    saved = B._story_root
    B._story_root = lambda: desk
    try:
        B.set_stories(True)
        A.save({"places": {"cloud": str(cloud)}})
        B.backup_now(str(folder))
        A.mirror()
        check("a place approved with the old card gets no recordings",
              list(cloud.glob("*.jbak")) and not list(cloud.glob("*.stories")))
        A.request_place({"place": "cloud", "path": ""}, here=True)
        real, A.check_place = A.check_place, lambda place, path: str(path)
        try:
            st, out = A.request_place({"place": "cloud", "path": str(cloud)}, here=True, **SEAMS)
        finally:
            A.check_place = real
        copies = list(cloud.glob("*.stories"))
        check("set up again, the story copy is there beside its backup",
              st == 202 and len(copies) == 1
              and copies[0].read_bytes() == (folder / copies[0].name).read_bytes(), out)
        for _ in range(B.STORIES_KEEP + 1):
            time.sleep(1.05)
            B.backup_now(str(folder))
            A.mirror()
        check("the place keeps only the newest story copies",
              len(list(cloud.glob("*.stories"))) == B.STORIES_KEEP, list(cloud.iterdir()))
    finally:
        B._story_root = saved
    check("the card says recordings go there",
          "recordings) goes there too" in Path(A.__file__).read_text(encoding="utf-8"))


def t_a_new_pc_deletes_none_of_the_old_pcs_backups():
    conf, folder, code = setup()
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    other = b"\x05" * 32
    rec = A.make_record(B.generate_code(), sign_key=lambda: other)
    theirs = []
    for d in (60, 50, 40, 30, 25, 20, 15):
        name = B._file_name(time.time() - d * 86400)
        (folder / name).write_bytes(A.lock_bytes(b"x" * 8, rec, sign_key=lambda: other))
        theirs.append(name)
    for d in range(100, 108):
        name = B._file_name(time.time() - d * 86400)
        (folder / name).write_bytes(B.MAGIC + b"x" * 200)
        theirs.append(name)
    for d in (9, 8, 7, 6, 5, 4, 3):
        _fake(folder, d)
    A.retain(str(folder))
    B._retain(str(folder))
    left = {r["name"] for r in B.list_backups(str(folder))}
    check("none of the other PC's files are removed", set(theirs) <= left,
          sorted(set(theirs) - left))
    check("this PC's own older ones still are", len(left - set(theirs)) == A.KEEP_NEWEST,
          len(left - set(theirs)))


def t_hiding_a_place_from_a_phone_is_told():
    conf, folder, code = setup()
    cloud = Path(tempfile.mkdtemp(dir=str(T.TMP), prefix="cloud-"))
    told = []
    real, A._notice = A._notice, told.append
    try:
        A.save({"places": {"cloud": str(cloud)}})
        A.request_options({"hide": "cloud"}, here=False)
        check("the PC is told", len(told) == 1 and "cloud folder" in told[0]
              and "switched off" in told[0], told)
        A.request_options({"hide": "usb"}, here=False)
        A.save({"places": {"cloud": str(cloud)}})
        A.request_options({"hide": "cloud"}, here=True)
        check("nothing switched off, or done at the PC: no notice", len(told) == 1, told)
    finally:
        A._notice = real


def t_the_copy_buttons_warn_about_the_clipboard():
    html = (Path(__file__).resolve().parent.parent / "jarvis-desktop" / "src" / "settings.html")
    if not html.is_file():
        print("SKIPPED: the desktop files are not beside this copy")
        return
    text = html.read_text(encoding="utf-8")
    for button in ("bk-code-copy", "bk-setup-copy"):
        before = text[:text.index(f'id="{button}"')][-600:]
        check(f"a clipboard warning sits beside {button}", "clipboard history" in before)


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


def t_a_lost_deck_key_keeps_every_older_backup():
    """The last backup that opened used to age out after five days of backups
    that carried decks nothing could open (2027-01-01)."""
    import jarvis_decks as DK
    conf, folder, code = setup()
    T.make_memory_db(conf)
    T._make_deck(conf, b"\x07" * 32)
    notices, real = [], A._notice
    A._notice = notices.append
    try:
        with T._FakeCredentials() as cm:
            cm.items[DK.KEY_TARGET] = T._b64(b"\x07" * 32)
            first = A.run("auto")["name"]
            good = _age(folder, first, 9)
            cm.items[DK.KEY_TARGET] = T._b64(b"\x08" * 32)      # replaced by another
            made = []
            for day in range(8, 0, -1):
                (conf / "manner.json").write_text('{"a": %d}' % (day + 10), encoding="utf-8")
                out = A.run("auto")
                made.append(_age(folder, out["name"], day))
            check("every later backup says the decks are left out",
                  "study.db" in out["message"] and "left out" in out["message"], out["message"])
            check("the last backup that opens is still there", (folder / good).is_file(),
                  sorted(p.name for p in folder.iterdir()))
            check("nothing is removed while the key is missing, by any route",
                  A.held() and B._delete_older_now(str(folder))["deleted"] == 0)
            check("...and the delete button says why",
                  "key that opens your study decks" in B.request_delete_older(
                      {}, here=True, **SEAMS)[1].get("error", ""))
            check("the owner is told once, not every day", len(notices) == 1, notices)
            v = A.view(here=True)
            check("the Backups page says what happened and what to do, with no 'I meant to "
                  "remove it' button", "older backup" in v["warning"]
                  and "study decks" in v["warning"] and v["data_shrunk"] is False, v["warning"])
            cm.items[DK.KEY_TARGET] = T._b64(b"\x07" * 32)
            (conf / "manner.json").write_text('{"a": 99}', encoding="utf-8")
            A.run("auto")
            check("with the right key back, all is well again", not A.held()
                  and not A.view(here=True)["warning"], A.view(here=True)["warning"])
            cm.items.pop(DK.KEY_TARGET)
            (conf / "manner.json").write_text('{"a": 100}', encoding="utf-8")
            A.run("auto")
            (conf / "study.db").unlink()
            (conf / "manner.json").write_text('{"a": 101}', encoding="utf-8")
            A.run("auto")
            check("if he deletes the decks file, he is asked whether he meant to",
                  A.view(here=True)["data_shrunk"] is True and A.held())
            A.accept_shrink()
            check("...and his yes lets old backups age out again", not A.held())
    finally:
        A._notice = real


def _old_ones(folder, *days):
    return [_fake(folder, d) for d in days]


def _here(folder, names):
    have = {p.name for p in folder.iterdir()}
    return [n for n in names if n in have]


def t_the_owner_can_let_a_lost_key_go():
    import jarvis_decks as DK
    conf, folder, code = setup()
    T.make_memory_db(conf)
    T._make_deck(conf, b"\x07" * 32)
    notices, real = [], A._notice
    A._notice = notices.append
    try:
        with T._FakeCredentials() as cm:
            cm.items[DK.KEY_TARGET] = T._b64(b"\x07" * 32)
            A.run("auto")
            old = _old_ones(folder, 30, 29, 28, 27, 26, 25, 24)
            cm.items.clear()
            A.run("auto", force=True)
            v = A.view(here=True)
            check("the page names what is lost and its own button", v["lost"] == ["study.db"]
                  and "I know, let it go" in v["lost_warning"] and not v["shrunk_warning"]
                  and "I meant to remove it" not in v["warning"], v["warning"])
            check("a phone cannot let it go",
                  A.request_options({"let_go": ["study.db"]}, here=False)[0] == 403 and A.held())
            check("only what the page showed can be let go",
                  A.request_options({"let_go": ["health.db"]}, here=True)[0] == 409 and A.held())
            check("holding, nothing old went", len(_here(folder, old)) == 7)
            st, out = A.request_options({"let_go": ["study.db"]}, here=True)
            check("his tap ends the hold and the warning", st == 200 and not A.held()
                  and not A.view(here=True)["warning"], (out, A.view(here=True)["warning"]))
            made = A.run("auto", force=True)
            check("the next backup still says the decks are left out",
                  "study.db" in made["message"], made["message"])
            check("...but old backups age out again", 0 < len(_here(folder, old)) < 7
                  and not A.held() and len(notices) == 1, (_here(folder, old), notices))
            check("...and 'Delete older backups' works",
                  B._delete_older_now(str(folder))["deleted"] > 0
                  and not _here(folder, old))
            A.watch({"databases": {}, "excluded_dbs": ["study.db (could not be read)"]})
            check("a busy file does not undo what he said", A.let_go() == ["study.db"])
            cm.items[DK.KEY_TARGET] = T._b64(b"\x07" * 32)
            A.run("auto", force=True)
            cm.items.clear()
            A.run("auto", force=True)
            check("found again and lost again: that is a new loss, and is told",
                  A.held() and sum("no longer open" in n for n in notices) == 2, notices)
    finally:
        A._notice = real


def t_a_damaged_settings_file_holds_like_a_lost_key():
    conf, folder, code = setup()
    (conf / "modes.json").write_text('{"custom": {"chess": {}}}', encoding="utf-8")
    notices, real = [], A._notice
    A._notice = notices.append
    try:
        good = _age(folder, A.run("auto")["name"], 20)
        old = _old_ones(folder, 19, 18, 17, 16, 15, 14)
        (conf / "modes.json").write_bytes(b'{"custom": {"che')
        zb, man = B.build_archive()
        check("it is named, and its broken bytes are not carried",
              man.get("damaged_settings") == ["modes.json"]
              and "settings/modes.json" not in T.zf_names(zb), man)
        for day in range(8, 0, -1):
            (conf / "manner.json").write_text('{"a": %d}' % (day + 10), encoding="utf-8")
            out = A.run("auto")
            _age(folder, out["name"], day)
        check("the backup with the good copy never ages out", (folder / good).is_file()
              and len(_here(folder, old)) == 6 and A.held() and len(notices) == 1, notices)
        check("the backup and the page say so", "modes.json" in out["message"]
              and "modes.json" in A.view()["warning"] and "key" not in A.view()["warning"],
              (out["message"], A.view()["warning"]))
        check("'Delete older backups' is refused too",
              B.request_delete_older({}, here=True, **SEAMS)[0] == 409)
        check("he can let it go", A.request_options({"let_go": ["modes.json"]}, here=True)[0]
              == 200 and not A.held())
        A.run("auto", force=True)
        check("...and old ones go again", not (folder / good).is_file())
        (conf / "modes.json").write_text("{}", encoding="utf-8")
        A.run("auto", force=True)
        check("repaired, it is carried again", not A.let_go() and not A.held()
              and "settings/modes.json" in T.zf_names(B.build_archive()[0]))
        (conf / "modes.json").write_bytes(b"\0" * 90)
        check("zeros left by a power cut hold the older backups",
              B.build_archive()[1].get("damaged_settings") == ["modes.json"])
        for raw in (b"",):
            (conf / "modes.json").write_bytes(raw)
            check("a file with nothing in it is no damage", not B.build_archive()[1].get(
                "damaged_settings"))
    finally:
        A._notice = real


def t_lost_and_shrunk_each_have_their_own_words():
    conf, folder, code = setup()
    _facts(conf, 40)
    B.backup_now(str(folder))
    _facts(conf, 2)
    (conf / "modes.json").write_bytes(b"{")
    B.backup_now(str(folder))
    v = A.view(here=True)
    check("both are said, each in its own field", v["data_shrunk"] and v["lost"] == ["modes.json"]
          and "remembers" in v["shrunk_warning"] and "modes" not in v["shrunk_warning"]
          and "remembers" not in v["lost_warning"] and "I meant to" not in v["lost_warning"]
          and "modes.json" in v["warning"] and "remembers" in v["warning"], v)
    A.request_options({"let_go": ["modes.json"]}, here=True)
    check("letting one go does not let the other go", A.held() and A.shrunk())


def _age(folder, name, days):
    """The same backup, as if made `days` ago."""
    old = B._file_name(time.time() - days * 86400)
    os.rename(folder / name, folder / old)
    return old


if __name__ == "__main__":
    sys.exit(main())
