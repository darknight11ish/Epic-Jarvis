"""test_private_addons.py - private add-ons: the owner's own skills, plug-ins
and files, kept in <settings folder>/private, backed up inside the locked
backup file, and never put on GitHub (2026-12-15; jarvis_private_addons.py).

    python3 backend/test_private_addons.py

Runs anywhere; no model, no network. What it proves:

1. Where the folder is: <settings>/private, an absolute JARVIS_PRIVATE_DIR
   honoured and a relative one refused; the listing counts and names what is
   there, never reads a file's words, and says when the folder sits inside a
   git checkout.
2. The chat phrase: "where do my private add-ons go" and its neighbours reach
   one read-only intent in jarvis_quick, and an ordinary sentence with the
   word "private" in it does not.
3. The plug-in loader reads the private folder with the SAME manifest rules
   and stricter ones: the module file must sit in the plug-in's own folder and
   is loaded from it under a name of its own (so it cannot stand in for a
   module Atlas ships), a link out of the folder is refused, a name a shipped
   plug-in already has is refused, private ones are installed first
   (innermost), and the banner marks them private.
4. The skills menu lists the private skills by name, and installs nothing.
5. The backup carries the private folder, the installed skills, the turned-off
   skills and the plug-in folders under addons/, inside the encrypted file;
   bytecode and links stay out; a restore puts them back; a folder too big is
   cut and NAMED; a name that would escape is refused whole.
6. The guard: tools/check_private_addons.py passes on this tree, and fails a
   tracked private path.
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_private_addons.py", "jarvis_plugins.py", "jarvis_backup.py",
                "jarvis_skill_menu.py", "jarvis_quick.py")
sys.path.append(str(HERE / "rebuilt"))
sys.path.insert(0, str(REPO / "tools"))

import jarvis_private_addons as PA  # noqa: E402
import jarvis_plugins as P  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="private-addons-test-"))
_N = [0]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}"
                                                        if detail and not cond else ""))


def scratch(kind: str) -> Path:
    _N[0] += 1
    d = TMP / f"{kind}-{_N[0]}"
    d.mkdir(parents=True)
    return d


class Env:
    """Set environment variables for one block, and put them back after."""

    def __init__(self, **values):
        self.values, self.saved = values, {}

    def __enter__(self):
        for k, v in self.values.items():
            self.saved[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = str(v)
        return self

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ============================================================ 1. the folder

def t_where_the_folder_is():
    conf = scratch("conf")
    with Env(JARVIS_PRIVATE_DIR=None):
        check("the private folder is <settings>/private",
              PA.private_root(conf) == conf / "private")
        check("... with skills and plugins inside it",
              PA.skills_dir(conf) == conf / "private" / "skills"
              and PA.plugins_dir(conf) == conf / "private" / "plugins")
    elsewhere = scratch("elsewhere")
    with Env(JARVIS_PRIVATE_DIR=str(elsewhere)):
        check("an absolute JARVIS_PRIVATE_DIR is honoured", PA.private_root(conf) == elsewhere)
    with Env(JARVIS_PRIVATE_DIR="relative/folder"):
        check("a relative JARVIS_PRIVATE_DIR is refused (the settings folder is used)",
              PA.private_root(conf) == conf / "private")


def t_the_listing_counts_and_names_and_reads_no_words():
    conf = scratch("conf")
    with Env(JARVIS_PRIVATE_DIR=None):
        inv = PA.inventory(conf)
        check("a missing folder is said, not an error", inv["exists"] is False
              and inv["skills"] == [] and inv["plugins"] == [], inv)
        root = conf / "private"
        write(root / "skills" / "tide-notes" / "SKILL.md", "---\nname: tide-notes\n---\nSECRET-BODY")
        write(root / "skills" / "half-made" / "notes.txt", "no SKILL.md here")
        write(root / "plugins" / "my-thing" / "plugin.json", '{"module": "my_thing"}')
        write(root / "plugins" / "my-thing" / "my_thing.py", "def install(*a, **k): return 'x'\n")
        write(root / "ideas.md", "SECRET-IDEA")
        write(root / "work" / "draft.txt", "SECRET-DRAFT")
        inv = PA.inventory(conf)
        check("skills are the folders with a SKILL.md", inv["skills"] == ["tide-notes"], inv)
        check("plug-ins are the folders with a plugin.json", inv["plugins"] == ["my-thing"], inv)
        check("other files are counted", inv["other_files"] == 2, inv)
        reply = PA.chat_reply(conf)
        check("the answer names the folder, the counts and the names",
              str(root) in reply and "Skills: 1 (tide-notes)" in reply
              and "Plug-ins: 1 (my-thing)" in reply and "Other files: 2" in reply, reply)
        check("the answer says it is backed up and never on GitHub",
              "backup" in reply and "never put on GitHub" in reply, reply)
        check("the answer says a skill gets the same check and one approval card",
              "same safety check and one approval card" in reply, reply)
        check("the answer quotes no file's words",
              "SECRET" not in reply, reply)
        check("it is outside any checkout here, so no warning",
              "git checkout" not in reply, reply)


def t_a_folder_inside_a_checkout_is_called_out():
    repo = scratch("fake-checkout")
    (repo / ".git").mkdir()
    conf = repo / "settings"
    conf.mkdir()
    with Env(JARVIS_PRIVATE_DIR=None):
        reply = PA.chat_reply(conf)
    check("a private folder inside a git checkout is called out plainly",
          "inside a git checkout" in reply and str(repo) in reply, reply)


# ============================================================ 2. the phrase

def t_the_chat_phrase():
    asks = ("where do my private add-ons go?", "Where do I put my private plugins",
            "list my private add-ons", "show me my private skills",
            "what's in my private folder", "where are my private addons",
            "how do I add a private plugin", "Atlas, where should my private skills go")
    for a in asks:
        check(f"claimed: {a!r}", PA.parse(a))
    for a in ("private", "I keep private notes", "make my notes private",
              "is my chat history private", "where do my notes go"):
        check(f"not claimed: {a!r}", not PA.parse(a))
    import jarvis_quick as Q
    conf = scratch("conf")
    with Env(JARVIS_PRIVATE_DIR=str(conf / "private")):
        r = Q.answer("where do my private add-ons go?")
    check("jarvis_quick answers it with the private_addons intent",
          r is not None and r.intent == "private_addons", r)
    check("... a reply that names the folder", r is not None and str(conf / "private") in r.reply,
          getattr(r, "reply", None))
    check("... marked private (the names are the owner's own)",
          r is not None and r.private is True)
    check("... and it is a read-only intent", "private_addons" in Q.READ_ONLY_INTENTS)


# ============================================================ 3. the loader

class FakeHandler:
    pass


def _ok(*_a, **_k):
    return True


def _install():
    return P.install(FakeHandler, origin_ok=_ok, token_ok=_ok, read_body=_ok)


def _plugin(root: Path, folder: str, module: str, *, body: str = None, manifest=None):
    write(root / folder / "plugin.json",
          manifest if manifest is not None else '{"module": "%s"}' % module)
    if body is not None:
        write(root / folder / f"{module}.py", body)


ORDER_BODY = ("import builtins\n"
              "def install(handler_cls, **kw):\n"
              "    builtins._private_addon_order.append('{tag}')\n"
              "    return '{tag} installed'\n")


def t_the_loader_reads_the_private_folder():
    import builtins
    main = scratch("jarvis_plugins")
    private = scratch("private")
    pdir = private / "plugins"
    pdir.mkdir()
    # A shipped plug-in beside jarvis_hud.py, as a module this suite can import.
    shipped_mod = scratch("shipped-mod")
    write(shipped_mod / "_plugintest_shipped.py", ORDER_BODY.format(tag="shipped"))
    sys.path.insert(0, str(shipped_mod))
    _plugin(main, "shipped", "_plugintest_shipped")
    # Private ones: one good, and one per rule.
    _plugin(pdir, "mine", "my_thing", body=ORDER_BODY.format(tag="mine"))
    _plugin(pdir, "borrowed", "json")                       # no file of its own
    _plugin(pdir, "dotted", "os.path", body="")              # not one plain name
    _plugin(pdir, "shipped", "dup_name", body=ORDER_BODY.format(tag="dup"))  # name taken
    _plugin(pdir, "off", "off_mod", body=ORDER_BODY.format(tag="off"))
    (pdir / "off" / "disabled").write_text("", encoding="utf-8")
    write(pdir / "broken" / "plugin.json", "{not json")
    outside = scratch("outside")
    _plugin(outside, "escape", "escape_mod", body=ORDER_BODY.format(tag="escape"))
    linked = False
    try:
        os.symlink(outside / "escape", pdir / "escape", target_is_directory=True)
        linked = True
    except (OSError, NotImplementedError):
        pass
    builtins._private_addon_order = []
    approvals = scratch("approvals") / P.APPROVALS_NAME
    real_approvals_path = P.approvals_path
    P.approvals_path = lambda: approvals
    try:
        with Env(JARVIS_PLUGINS_DIR=str(main), JARVIS_PRIVATE_DIR=str(private)):
            # Nothing is approved yet: not one private file runs (2026-12-25).
            P._reset_for_tests()
            _install()
            check("an unapproved private plug-in does not run",
                  "mine" not in P.status()["loaded"]
                  and "mine" in P.status()["skipped"]
                  and builtins._private_addon_order == ["shipped"], P.status())
            builtins._private_addon_order.clear()
            card_fp = P.fingerprint(P.private_files(pdir / "mine"))
            (pdir / "mine" / "extra.py").write_text("X = 1\n", encoding="utf-8")
            try:
                P.approve_private(pdir / "mine", card_fp)
                stale = False
            except ValueError:
                stale = True
            check("a yes for files that changed since the card approves nothing",
                  stale and not P.is_approved(pdir / "mine"))
            P.approve_private(pdir / "mine", P.fingerprint(P.private_files(pdir / "mine")))
            (pdir / "mine" / "extra.py").write_text("X = 2\n", encoding="utf-8")
            check("a changed file stops it being approved", not P.is_approved(pdir / "mine"))
            for name in ("mine", "off"):
                P.approve_private(pdir / name, P.fingerprint(P.private_files(pdir / name)))
            P._reset_for_tests()
            banner = _install()
            st = P.status()
            listed = {r["name"]: r for r in P.available_private()}
        order = list(builtins._private_addon_order)
    finally:
        P.approvals_path = real_approvals_path
        sys.path.remove(str(shipped_mod))
        del builtins._private_addon_order
    check("a private plug-in loads", "mine" in st["loaded"], st)
    check("... from its own file, under its own name - never as 'my_thing'",
          "jarvis_private_plugin_my_thing" in sys.modules and "my_thing" not in sys.modules)
    check("private ones are installed FIRST (innermost), so a shipped plug-in keeps its routes",
          order == ["mine", "shipped"], order)
    check("the banner marks it private and names the folder",
          "mine (private)" in banner and "private plug-ins:" in banner and str(pdir) in banner,
          banner)
    check("status() lists the private ones and their folder",
          set(st["private"]) >= {"mine", "borrowed"} and st["private_dir"] == str(pdir), st)
    failed = {f["name"]: f["why"] for f in st["failed"]}
    check("a manifest naming a module with no file in its folder is refused (it cannot "
          "switch on a module Atlas ships)", "borrowed" in failed
          and "own folder" in failed["borrowed"], failed)
    check("a module name that is not one plain Python name is refused",
          "dotted" in failed and "plain Python name" in failed["dotted"], failed)
    check("a private plug-in may not take a shipped plug-in's name",
          any("already comes with Atlas" in w for w in failed.values())
          and "dup" not in order, failed)
    check("a broken plugin.json is named, not raised", "broken" in failed, failed)
    check("the disabled marker works the same", "off" in st["skipped"] and "off" not in order, st)
    if linked:
        check("a folder that leads out of the private folder through a link is refused",
              "escape" in failed and "escape" not in order, failed)
    else:
        print("skip  links cannot be made here, so the link rule was not exercised")
    check("available_private() lists them, each marked private, without installing",
          listed.get("mine", {}).get("ok") is True and listed["mine"]["private"] is True
          and listed.get("borrowed", {}).get("ok") is False, listed)
    P._reset_for_tests()
    check("reset forgets the private modules too",
          "jarvis_private_plugin_my_thing" not in sys.modules)


def t_turning_your_own_plug_in_on_is_a_card():
    """The chat switch: "on" plans ONE card naming the files; only the yes's
    write approves them."""
    import jarvis_agent as AG
    main = scratch("jarvis_plugins")
    private = scratch("private")
    _plugin(private / "plugins", "mine", "my_thing", body=ORDER_BODY.format(tag="mine"))
    approvals = scratch("approvals") / P.APPROVALS_NAME
    real_approvals_path = P.approvals_path
    P.approvals_path = lambda: approvals
    try:
        with Env(JARVIS_PLUGINS_DIR=str(main), JARVIS_PRIVATE_DIR=str(private)):
            state, card = AG._prepare_plugin_switch({"plugin": "mine", "action": "on"})
            mine = private / "plugins" / "mine"
            check("turning your own plug-in on plans a card",
                  isinstance(state, dict) and state.get("private") is True, state)
            check("... that names the files and says it has full access",
                  "my_thing.py" in card and "full access" in card, card)
            check("... and nothing is approved before the yes",
                  not P.is_approved(mine) and not approvals.exists())
            out = AG._plugin_apply(state)
            check("the yes approves those files", out.get("ok") is True
                  and P.is_approved(mine), out)
            off, _text = AG._prepare_plugin_switch({"plugin": "mine", "action": "off"})
            check("off is immediate, with no card", isinstance(off, AG._PluginOffNow))
    finally:
        P.approvals_path = real_approvals_path


def t_with_no_private_folder_nothing_changes():
    main = scratch("jarvis_plugins")
    missing = TMP / "no-such-private-folder"
    with Env(JARVIS_PLUGINS_DIR=str(main), JARVIS_PRIVATE_DIR=str(missing)):
        P._reset_for_tests()
        banner = _install()
        st = P.status()
    check("no private folder: the banner is the old one, word for word",
          banner.startswith("  plugins    none - put a folder in")
          and "private plug-ins" not in banner and "(private)" not in banner,
          banner)
    check("... and nothing private is recorded", st["private"] == [], st)


# ============================================================ 4. the skills menu

def t_the_skills_menu_lists_private_skills_by_name():
    import jarvis_skill_menu as M
    private = scratch("private")
    write(private / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\n---\n")
    write(private / "skills" / "beta" / "SKILL.md", "---\nname: beta\n---\n")
    with Env(JARVIS_PRIVATE_DIR=str(private)):
        out = M.private_skills(have={"beta"})
    check("the menu's private block names the folder and each skill",
          out["available"] is True and out["root"] == str(private / "skills")
          and [r["folder"] for r in out["skills"]] == ["alpha", "beta"], out)
    check("... says which are already installed",
          {r["folder"]: r["installed"] for r in out["skills"]} == {"alpha": False, "beta": True},
          out)
    check("... and says the one door: the same check and ONE card",
          "ONE approval card" in out["how"], out)


# ============================================================ 5. the backup

def _backup_setup():
    import jarvis_backup as B
    import jarvis_framework as fw
    conf, src = scratch("conf"), scratch("backend")
    B._config_dir = lambda: conf
    B._source_dir = lambda: src
    B._medical_db = lambda: conf / "medical" / "health.db"
    B._toml_source = lambda: None
    fw.CONFIG_DIR = conf
    return B, conf, src


def t_the_backup_carries_and_restores_the_add_ons():
    with Env(JARVIS_PRIVATE_DIR=None, JARVIS_SKILLS_DIR=None, JARVIS_SKILLS_OFF=None,
             JARVIS_PLUGINS_DIR=None):
        B, conf, src = _backup_setup()
        files = {
            conf / "private" / "skills" / "tide" / "SKILL.md": "PRIVATE-SKILL-MARKER",
            conf / "private" / "plugins" / "mine" / "plugin.json": '{"module": "my_thing"}',
            conf / "private" / "plugins" / "mine" / "my_thing.py": "PRIVATE-CODE-MARKER",
            conf / "private" / "work" / "deep" / "idea.md": "PRIVATE-IDEA-MARKER",
            conf / "skills" / "installed-one" / "SKILL.md": "INSTALLED-SKILL",
            conf / "skills" / ".index.json": '{"installed-one": {"trust": "local"}}',
            conf / "skills-off" / "parked" / "SKILL.md": "PARKED-SKILL",
            src / "jarvis_plugins" / "news" / "plugin.json": '{"module": "jarvis_news"}',
        }
        for path, text in files.items():
            write(path, text)
        write(conf / "private" / "__pycache__" / "my_thing.cpython-312.pyc", "BYTECODE")
        write(conf / "private" / "stale.pyc", "BYTECODE")
        outside = write(scratch("outside") / "secret.txt", "OUTSIDE-MARKER")
        try:
            os.symlink(outside, conf / "private" / "link.txt")
        except (OSError, NotImplementedError):
            pass

        zip_bytes, manifest = B.build_archive()
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = set(zf.namelist())
        want = {"addons/private/skills/tide/SKILL.md",
                "addons/private/plugins/mine/plugin.json",
                "addons/private/plugins/mine/my_thing.py",
                "addons/private/work/deep/idea.md",
                "addons/skills/installed-one/SKILL.md", "addons/skills/.index.json",
                "addons/skills-off/parked/SKILL.md",
                "addons/plugins/news/plugin.json"}
        check("the archive carries the private folder, the skills, the turned-off skills "
              "and the plug-in folders", want <= names, sorted(n for n in names
                                                              if n.startswith("addons/")))
        check("bytecode and links stay out",
              not any(n.endswith(".pyc") or "__pycache__" in n or n.endswith("link.txt")
                      for n in names), sorted(names))
        check("the manifest counts each folder",
              manifest.get("addon_files") == {"private": 4, "skills": 2, "skills-off": 1,
                                              "plugins": 1}, manifest.get("addon_files"))
        check("nothing was cut, so nothing is said about it",
              not manifest.get("excluded_addons") and "Not carried" not in
              B.backup_message(manifest), manifest)
        try:
            blob = B.encrypt_blob(zip_bytes, B.generate_code())
            check("the backup file stays encrypted: no add-on words in it",
                  b"PRIVATE-" not in blob and b"addons/" not in blob)
        except Exception as exc:                        # noqa: BLE001
            print(f"skip  encryption not available here ({type(exc).__name__})")

        # The new PC: none of it is there. The restore puts it back.
        for path in files:
            path.unlink()
        # Emptied by hand rather than shutil.rmtree: tools/check_safe_rmtree.py
        # cannot prove `conf` is in the temp folder, and this removes nothing
        # outside conf/private (a symlink is unlinked, never followed).
        private = conf / "private"
        for p in sorted(private.rglob("*"), key=lambda q: len(q.parts), reverse=True):
            if p.is_symlink() or not p.is_dir():
                p.unlink()
            else:
                p.rmdir()
        private.rmdir()
        applied = B._apply_restore(zip_bytes)
        check("a restore puts every add-on file back, byte for byte",
              all(p.read_text(encoding="utf-8") == t for p, t in files.items()),
              [str(p) for p in files if not p.exists()])
        check("... counted as restored, and named by folder",
              applied["addon_files"] == 8 and applied["skipped"] == 0
              and "private/work/deep/idea.md" in applied["restored"]["addon_files"],
              applied)
        check("... and the receipt groups them", "addon_files" in B._restored_names(applied))
        check("the restore card says skills, plug-in folders and private add-ons come back",
              "skills, plug-in folders and private add-ons" in B.restore_card("x.jbak", {}))


def t_a_folder_too_big_is_cut_and_named():
    with Env(JARVIS_PRIVATE_DIR=None, JARVIS_SKILLS_DIR=None, JARVIS_SKILLS_OFF=None,
             JARVIS_PLUGINS_DIR=None):
        B, conf, _src = _backup_setup()
        for i in range(3):
            write(conf / "private" / f"f{i}.txt", "x")
        saved = B.ADDON_MAX_FILES
        B.ADDON_MAX_FILES = 2
        try:
            _zip, manifest = B.build_archive()
        finally:
            B.ADDON_MAX_FILES = saved
        cut = manifest.get("excluded_addons") or []
        check("a folder past the limit carries what fits",
              manifest["addon_files"]["private"] == 2, manifest["addon_files"])
        check("... and the rest is NAMED, never dropped in silence",
              any("1 file in your private folder" in c for c in cut), cut)
        check("... in the sentence the apps show", "Not carried" in B.backup_message(manifest)
              and any("private folder" in w for w in B.manifest_warnings(manifest)),
              B.backup_message(manifest))


def t_a_name_that_would_escape_is_refused_whole():
    with Env(JARVIS_PRIVATE_DIR=None, JARVIS_SKILLS_DIR=None, JARVIS_SKILLS_OFF=None,
             JARVIS_PLUGINS_DIR=None):
        B, conf, _src = _backup_setup()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("addons/private/../../evil.txt", b"x")
            zf.writestr("addons/private/ok.txt", b"fine")
        try:
            B._apply_restore(buf.getvalue())
            check("an addons/ name that climbs out is refused whole", False, "went ahead")
        except B.BackupRestoreRefusedError:
            check("an addons/ name that climbs out is refused whole", True)
        check("... and nothing was written", not (conf / "private" / "ok.txt").exists()
              and not (conf.parent / "evil.txt").exists())
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("addons/elsewhere/x.txt", b"x")
            zf.writestr("addons/private/ok.txt", b"fine")
        applied = B._apply_restore(buf.getvalue())
        check("an unknown add-on folder is skipped and counted, the rest restored",
              applied["skipped"] == 1 and applied["addon_files"] == 1
              and (conf / "private" / "ok.txt").read_text() == "fine", applied)


# ============================================================ 6. the guard

def t_the_guard_passes_here_and_knows_a_private_path():
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        print("skip  no git repository here - the guard needs one")
    else:
        done = subprocess.run([sys.executable, "-B", str(REPO / "tools" /
                                                         "check_private_addons.py")],
                              cwd=REPO, capture_output=True, text=True)
        check("tools/check_private_addons.py passes on this tree", done.returncode == 0,
              done.stdout[-2000:] + done.stderr[-1000:])
    import check_private_addons as C
    for path in (".openjarvis/private/x", "private/skills/a/SKILL.md",
                 "backend/private/a.py", "jarvis-backend/jarvis_plugins/n/plugin.json",
                 "backend/jarvis_plugins/n/plugin.json", "skills-off/a/SKILL.md"):
        check(f"the guard calls {path} private", C.is_private_path(path))
    for path in ("plugins/ready/news/plugin.json", "backend/jarvis_plugins.py",
                 "backend/jarvis_private_addons.py", "docs/private-notes.md",
                 "jarvis-client/app/src/private/Thing.kt"):
        check(f"the guard leaves {path} alone", not C.is_private_path(path))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
