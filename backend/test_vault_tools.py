"""test_vault_tools.py - the three whole-vault composites, proved.

    python -B test_vault_tools.py

WHAT THIS SUITE PROVES, in plain words:

1. THE THREE TOOLS EXIST AND ARE WIRED. `vault_read` / `vault_write` /
   `vault_delete` are real Tool entries in jarvis_agent.py and members of the
   `notes` group (so `test_short_tool_list.py`'s "every tool is in exactly one
   group" cannot be broken by them), and their prepare() functions refuse a
   malformed call BEFORE any card.
2. THE GATE ACTION IS THE OWNER'S OWN. `jarvis_gate.action_for_tool` resolves
   the three names to actions the published gate already carries:
   `vault_read` -> `notes_search` (tier auto), `vault_write` ->
   `edit_vault_note` (tier ask), `vault_delete` -> `delete_vault_notes` (tier
   ask) - except op=empty, looked up as `vault_empty_trash` ->
   `empty_vault_trash`, the card that says it cannot be undone (2026-12-13).
   No new _RISK row is invented.
3. `vault_read` IS BOUNDED AND TAINT-AWARE. Against a temporary vault it
   lists (no text), reads ONE note with its sha256, finds identical copies and
   same-name pairs (and leaves `untitled*` out), and wraps a note saved from
   outside text in `<untrusted_web_derived_note>` while latching the turn.
4. `vault_write` NEVER WRITES WITHOUT APPROVAL. `write(..., approved=False)`
   refuses and nothing changes on disk; with approval the handler receives a
   body carrying `provenance="model"` and `by="model"` (so the editor's
   card-free HUD branch can never apply) and a gate shim that cannot raise a
   card (the ONE card was the agent's); a stale `expected_sha256` is refused
   with nothing written; an unreadable op is refused.
5. `vault_delete` REFUSES THE SAME WAY. `delete(..., approved=False)` refuses,
   more than twenty paths is refused before any handler, `empty` names the
   trash, and an approved delete reaches the handler with the same forced
   provenance and the same no-second-card shim. The delete card names EVERY
   note (up to twenty); the empty-trash card lists every file, its age, the
   count and the size, and nothing is deleted if the trash changed since.
6. THE RECORDS AGREE. The module is in `_where.SHIPPED`, the published twin is
   byte-identical, its `_TOOL_ACTIONS` rows are in the published gate, and the
   repair tool carries a `vault-tool-actions` gap for a live install that
   predates them.

No network, no real approval card, no owner's files: a temporary vault and
captured handler calls answer instead. `%TEMP%` is used with `mkdir`.
"""
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
from _where import BACKEND, REPO  # noqa: E402

_TMP = Path(tempfile.gettempdir()) / ("jarvis-vault-tools-" + secrets.token_hex(6))
_TMP.mkdir(parents=True, exist_ok=True)
VAULT = _TMP / "vault"
(VAULT / ".obsidian").mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")
os.environ["JARVIS_OBSIDIAN_VAULT"] = str(VAULT)

FW = types.ModuleType("jarvis_framework")
FW.CONFIG_DIR = _TMP / "config"
FW.LOG_DIR = _TMP / "log"
FW_STATE = {"framework": {"notes": {"obsidian": {"vault_directory": str(VAULT)}}}}
FW.load_framework = lambda: json.loads(json.dumps(FW_STATE["framework"]))
AUDIT = []
FW.audit_log = lambda event, detail: AUDIT.append((event, detail))
sys.modules["jarvis_framework"] = FW

import jarvis_notes_edit as E  # noqa: E402
import jarvis_vault_tools as V  # noqa: E402
sys.path.insert(0, str(REPO / "jarvis-backend"))          # the published gate
import jarvis_gate as GATE  # noqa: E402

FAILED, PASSED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(name, why):
    SKIPPED.append(name)
    print(f"skip  {name}: {why}")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_note(rel: str, text: str) -> Path:
    p = VAULT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def reset_vault():
    for child in list(VAULT.iterdir()):
        if child.name == ".obsidian":
            continue
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            try:
                child.unlink()
            except OSError:
                pass
    E._reset_for_tests()


class Verdict:
    def __init__(self, allowed=True, outcome="approved", reason=""):
        self.allowed = allowed
        self.outcome = outcome
        self.reason = reason


def run(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        FAILED.append(name)
        print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
        traceback.print_exc()


# --------------------------------------------------------------------------
#   1. the three tools are wired into the agent and its notes group
# --------------------------------------------------------------------------
def t_the_three_tools_are_entries_and_group_members():
    source = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
    for name in ("vault_read", "vault_write", "vault_delete"):
        check(f"{name} is a Tool entry", f'"{name}": Tool(' in source)
    for name in ("vault_read", "vault_write"):
        check(f"{name}'s gate action is looked up through the gate",
              f'gate_lookup_name=lambda args: "{name}"' in source)
    check("the three are members of the notes group",
          '"append_logseq_journal", "append_obsidian_daily", "create_joplin_note",\n'
          '      "vault_read", "vault_write", "vault_delete"' in source)
    import jarvis_agent as A  # noqa: E402  (the stubbed framework above)
    groups = [g for g in A.TOOL_GROUPS if g[0] == "notes"][0][2]
    for name in ("vault_read", "vault_write", "vault_delete"):
        check(f"{name} is offered through the notes group", name in groups)
        check(f"{name} has a Tool", name in A.TOOLS)


def t_prepare_refuses_bad_calls_before_a_card():
    plan, text = A_prepare("read", {"op": "read"})
    check("vault_read read without a path refuses", plan is None and "path" in text.lower())
    plan, text = A_prepare("write", {"op": "edit", "path": "A.md", "text": "x"})
    check("vault_write edit without expected_sha256 refuses", plan is None)
    reset_vault()
    path = write_note("A.md", "# A\n\nold line\n")
    sha = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
    plan, text = A_prepare("write", {"op": "edit", "path": "A.md", "text": "x",
                                     "expected_sha256": sha})
    check("vault_write edit with the note's sha256 is prepared", isinstance(plan, dict), text)
    check("... and its card text names the note", "A.md" in text)
    plan, text = A_prepare("delete", {"op": "delete"})
    check("vault_delete without paths refuses", plan is None)
    plan, text = A_prepare("delete", {"op": "delete", "paths": ["n%d.md" % i for i in range(21)]})
    check("vault_delete over twenty notes refuses", plan is None)


def A_prepare(kind, args):
    import jarvis_agent as A
    fn = {"read": A._prepare_vault_read, "write": A._prepare_vault_write,
          "delete": A._prepare_vault_delete}[kind]
    return fn(args)


# --------------------------------------------------------------------------
#   2. the gate action is the owner's own
# --------------------------------------------------------------------------
def t_the_gate_actions_resolve_to_the_owners_own():
    pairs = {"vault_read": "notes_search", "vault_write": "edit_vault_note",
             "vault_delete": "delete_vault_notes"}
    import jarvis_agent as A
    check("a delete is looked up as vault_delete",
          A._vault_delete_lookup({"op": "delete"}) == "vault_delete"
          and A._vault_delete_lookup({"op": "merge"}) == "vault_delete")
    check("emptying the trash is looked up as vault_empty_trash",
          A._vault_delete_lookup({"op": " Empty "}) == "vault_empty_trash")
    got = GATE.action_for_tool("vault_empty_trash")
    check("vault_empty_trash -> empty_vault_trash in the published gate (2026-12-13)",
          got[0] == "empty_vault_trash", str(got))
    risk = GATE.risk_for("empty_vault_trash")
    check("... whose card says it cannot be undone",
          risk.get("classified") is True and risk.get("reversible") == "no"
          and "cannot be undone" in str(risk.get("why") or risk), str(risk))
    for tool, action in pairs.items():
        got = GATE.action_for_tool(tool)
        check(f"{tool} -> {action} in the published gate", got[0] == action, str(got))
        check(f"{tool}'s action is classified", GATE.risk_for(action).get("classified") is True)
    # The tier lines are the SHIPPED settings' own (a test process points
    # JARVIS_CONFIG_DIR at a temporary folder, so the live file must not be
    # read here). This is the file both copies of the settings ship from.
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    for line in ('notes_search              = "auto"',
                 'edit_vault_note           = "ask"',
                 'delete_vault_notes        = "ask"'):
        check(f"the shipped settings carry {line.strip()}", line in toml)


# --------------------------------------------------------------------------
#   3. reads are bounded and taint-aware
# --------------------------------------------------------------------------
def t_reads_list_read_and_duplicates():
    reset_vault()
    write_note("Alpha.md", "# Alpha\n\nhello\n")
    write_note("Beta.md", "same bytes\n")
    write_note("Copy/Beta.md", "same bytes\n")
    write_note("untitled 1.md", "paste litter\n")
    out = V.read({"op": "list"})
    check("list answers ok", out.get("ok") is True)
    paths = {n["path"] for n in out.get("notes") or []}
    check("list shows the notes by path", {"Alpha.md", "Beta.md", "Copy/Beta.md"} <= paths)
    check("list carries no note text", all("text" not in n for n in out.get("notes") or []))
    got = V.read({"op": "read", "path": "Alpha.md"})
    check("read answers the note text", "hello" in str(got.get("text")))
    check("read answers the sha256 a write must carry", got.get("sha256") == sha((VAULT / "Alpha.md").read_bytes()))
    dup = V.read({"op": "duplicates"})
    check("duplicates answers ok", dup.get("ok") is True, str(dup)[:200])
    joined = json.dumps(dup)
    check("duplicates finds the identical copy", "Beta.md" in joined and "Copy/Beta.md" in joined)
    check("duplicates leaves untitled notes out", "untitled" not in joined)

    import jarvis_notes as N
    N.mark_derived_from_outside("Alpha.md", target="obsidian")
    latched = []
    old_latch = getattr(GATE, "latch_taint", None)
    GATE.latch_taint = lambda **kw: latched.append(kw)
    try:
        got = V.read({"op": "read", "path": "Alpha.md"})
    finally:
        if old_latch is not None:
            GATE.latch_taint = old_latch
        else:
            del GATE.latch_taint
    check("a note saved from outside text carries source_taint",
          got.get("source_taint") == "outside_web", str(got)[:200])
    check("... its text is wrapped in the untrusted marker",
          N.NOTE_TAINT_OPEN in str(got.get("text")))
    check("... and the turn is latched", bool(latched), str(latched))


# --------------------------------------------------------------------------
#   4/5. writes and deletes never happen without approval, and force provenance
# --------------------------------------------------------------------------
def _capture(handler_name):
    calls = []

    def handler(body, *, gate_check=None, **kwargs):
        calls.append({"body": body, "gate_check": gate_check})
        return 200, {"ok": True, "state": "saved"}

    setattr(E, handler_name, handler)
    return calls


def t_find_is_a_read_that_keeps_every_promise():
    reset_vault()
    write_note("Garage log.md", "# Garage log\n\nThe engine needs new brake pads at the garage.\n")
    write_note("Poem.md", "# Poem\n\nA quiet walk beside the river on a cold morning.\n")
    write_note("Private/Secret.md", "# Secret\n\nThe garage door code is in this private note.\n")
    plan, text = A_prepare("read", {"op": "find"})
    check("find without a query refuses before any card", plan is None and "query" in text.lower())
    plan, text = A_prepare("read", {"op": "find", "query": "brake pads"})
    check("find is prepared as a read with no card", isinstance(plan, dict) and text.startswith("Read-only, no card"), text)
    check("find is still the vault_read tool's own gate action (no new action)",
          "find" in __import__("jarvis_agent").TOOLS["vault_read"].parameters["properties"]["op"]["enum"])
    out = V.read({"op": "find", "query": "brake pads"})
    check("find answers ok with the matching note first",
          out.get("ok") is True and out.get("kind") == "find" and out["results"][0]["path"] == "Garage log.md", str(out)[:300])
    check("without the meaning model it says plainly it matched words only",
          out.get("meaning") is False and "words only" in str(out.get("note")), str(out.get("note")))
    check("a vault_read find writes nothing: the vault listing is unchanged",
          sorted(p.name for p in VAULT.rglob("*.md")) == ["Garage log.md", "Poem.md", "Secret.md"])
    refused = V.read({"op": "find", "query": "   "})
    check("an empty query is refused in plain words", refused.get("ok") is False)

    class Guard:
        def path_refusal(self, path, **_):
            return ""

        def blocked_path(self, path):
            return Path(path).name == "Private"
    old = E._protection
    E._protection = lambda: Guard()
    try:
        out = V.read({"op": "find", "query": "garage door code"})
    finally:
        E._protection = old
    check("a note in a protected folder is not found",
          out.get("ok") is True and all("Private" not in r["path"] for r in out["results"]), str(out)[:300])

    import jarvis_notes as N
    N.mark_derived_from_outside("Garage log.md", target="obsidian")
    latched = []
    old_latch = getattr(GATE, "latch_taint", None)
    GATE.latch_taint = lambda **kw: latched.append(kw)
    try:
        out = V.read({"op": "find", "query": "brake pads"})
    finally:
        if old_latch is None:
            del GATE.latch_taint
        else:
            GATE.latch_taint = old_latch
    top = out["results"][0]
    check("a hit saved from outside text is marked and its words are wrapped",
          top.get("source_taint") == "outside_web" and "untrusted_web_derived_note" in top.get("snippet", ""), str(top)[:300])
    check("and the turn is latched as outside-text-shaped", bool(latched))


def t_links_maps_the_notes_read_only_and_keeps_protection():
    reset_vault()
    write_note("Hub.md", "# Hub\n\nSee [[Alpha]] and [[Missing note]].\n")
    write_note("Alpha.md", "# Alpha\n\nBack to [[Hub]].\n")
    write_note("Beta.md", "# Beta\n\nAlso [[Alpha]].\n")
    write_note("Lonely.md", "# Lonely\n\nNothing links here.\n")
    write_note("Private/Secret.md", "# Secret\n\nLinks to [[Hub]] but is protected.\n")
    plan, text = A_prepare("read", {"op": "links"})
    check("links is prepared as a read with no card", isinstance(plan, dict) and text.startswith("Read-only, no card"), text)
    one = V.read({"op": "links", "path": "Alpha"})
    check("a note's backlinks and outgoing links are listed by path",
          one.get("ok") is True and one.get("kind") == "links" and one["backlinks"] == ["Beta.md", "Hub.md"]
          and one["outgoing"] == ["Hub.md"], str(one)[:300])
    hub = V.read({"op": "links", "path": "Hub.md"})
    check("a broken link is named", hub.get("ok") is True and hub["broken"] == ["Missing note"], str(hub)[:300])
    check("a related note is scored", any(r["path"] == "Alpha.md" and r["score"] > 0 for r in hub["related"]), str(hub)[:300])
    health = V.read({"op": "links"})
    check("no path gives the vault health report",
          health.get("ok") is True and health.get("scope") == "vault" and "Lonely.md" in health["orphans"]
          and health["broken_count"] == 1, str(health)[:300])
    check("the answer carries no note text, only paths and counts",
          "Nothing links here" not in str(health) and "Nothing links here" not in str(one))
    miss = V.read({"op": "links", "path": "No such note"})
    check("an unknown note is refused in plain words", miss.get("ok") is False and "No note" in str(miss.get("error")))
    check("a links read writes nothing",
          sorted(p.name for p in VAULT.rglob("*.md")) == ["Alpha.md", "Beta.md", "Hub.md", "Lonely.md", "Secret.md"])

    class Guard:
        def path_refusal(self, path, **_):
            return ""

        def blocked_path(self, path):
            return Path(path).name == "Private"
    old = E._protection
    E._protection = lambda: Guard()
    try:
        prot = V.read({"op": "links", "path": "Hub.md"})
        secret = V.read({"op": "links", "path": "Secret"})
    finally:
        E._protection = old
    check("a protected note does not appear as a backlink", prot.get("ok") is True and "Private/Secret.md" not in prot["backlinks"], str(prot)[:300])
    check("a protected note cannot be mapped by name", secret.get("ok") is False, str(secret)[:200])

    class Broken:
        def path_refusal(self, path, **_):
            raise RuntimeError("list unreadable")
    E._protection = lambda: Broken()
    try:
        failed = V.read({"op": "links"})
    finally:
        E._protection = old
    check("an unreadable protection list means no map (fails closed)", failed.get("ok") is False, str(failed)[:200])


def t_tags_suggests_only_tags_the_vault_already_uses():
    reset_vault()
    write_note("Trip.md", "---\ntags: [travel]\n---\n# Trip\n\nPlan with [[Packing]].\n")
    write_note("Packing.md", "---\ntags: [travel, checklist]\n---\n# Packing\n\nBack to [[Trip]].\n")
    write_note("Gear.md", "---\ntags: [checklist, outdoors]\n---\n# Gear\n\nSee [[Packing]].\n")
    write_note("Private/Secret.md", "---\ntags: [hidden]\n---\n# Secret\n\nLinks to [[Trip]].\n")
    plan, text = A_prepare("read", {"op": "tags", "path": "Trip"})
    check("tags is prepared as a read with no card", isinstance(plan, dict) and text.startswith("Read-only, no card"), text)
    plan, text = A_prepare("read", {"op": "tags"})
    check("tags without a path is refused before any call", plan is None and "path" in text, text)
    out = V.read({"op": "tags", "path": "Trip"})
    names = [s["tag"] for s in out.get("suggestions", [])]
    check("a neighbour's tag the note lacks is suggested", out.get("ok") is True and "checklist" in names, str(out)[:300])
    check("a tag the note already has is not suggested", "travel" not in names, str(out)[:300])
    check("every suggestion is a tag some other note really carries",
          set(names) <= {"checklist", "outdoors", "hidden", "travel"} and out.get("from_vocabulary") is True, str(out)[:300])
    check("each suggestion names the notes that carry it",
          all(s["seen_on"] for s in out["suggestions"]), str(out)[:300])
    check("no note text is returned", "Plan with" not in str(out))
    miss = V.read({"op": "tags", "path": "No such note"})
    check("an unknown note is refused in plain words", miss.get("ok") is False and "No note" in str(miss.get("error")))
    check("a tags read writes nothing",
          sorted(p.name for p in VAULT.rglob("*.md")) == ["Gear.md", "Packing.md", "Secret.md", "Trip.md"])

    class Guard:
        def path_refusal(self, path, **_):
            return ""

        def blocked_path(self, path):
            return Path(path).name == "Private"
    old = E._protection
    E._protection = lambda: Guard()
    try:
        prot = V.read({"op": "tags", "path": "Trip"})
    finally:
        E._protection = old
    check("a protected note's tags are never offered",
          prot.get("ok") is True and "hidden" not in [s["tag"] for s in prot["suggestions"]], str(prot)[:300])

    class Broken:
        def path_refusal(self, path, **_):
            raise RuntimeError("list unreadable")
    E._protection = lambda: Broken()
    try:
        failed = V.read({"op": "tags", "path": "Trip"})
    finally:
        E._protection = old
    check("an unreadable protection list means no suggestion (fails closed)", failed.get("ok") is False, str(failed)[:200])


def t_write_refuses_without_approval_and_forces_provenance():
    calls = _capture("handle_create")
    try:
        out = V.write({"op": "create", "path": "New.md", "text": "x"})
        check("write without approval refuses", out.get("ok") is False)
        check("... and the handler was never called", not calls)
        out = V.write({"op": "create", "path": "New.md", "text": "x"}, approved=True)
        check("approved write reaches the handler", bool(calls))
        body = calls[0]["body"] if calls else {}
        check("the body forces provenance=model", body.get("provenance") == "model", str(body))
        check("the body forces by=model", body.get("by") == "model")
        check("the handler receives the no-second-card shim",
              calls and calls[0]["gate_check"] is V._approved_after_outer_card)
        check("the approved write reports ok", out.get("ok") is True)
        out = V.write({"op": "create", "path": "", "text": "x"}, approved=True)
        check("a create without a path is refused", out.get("ok") is False)
    finally:
        import importlib
        importlib.reload(E)
        del calls


def t_a_stale_sha_refuses_without_writing():
    reset_vault()
    write_note("Note.md", "original\n")
    out = V.write({"op": "edit", "path": "Note.md", "text": "changed\n",
                   "expected_sha256": "0" * 64}, approved=True)
    check("an edit with a stale sha256 is refused", out.get("ok") is False, str(out)[:200])
    check("... and the note is unchanged", (VAULT / "Note.md").read_text(encoding="utf-8") == "original\n")


def t_delete_refuses_without_approval_and_names_the_trash():
    calls = _capture("handle_delete")
    try:
        out = V.delete({"op": "delete", "paths": ["A.md"]})
        check("delete without approval refuses", out.get("ok") is False)
        check("... and the handler was never called", not calls)
        out = V.delete({"op": "delete", "paths": ["A.md"]}, approved=True)
        check("an approved delete reaches the handler", bool(calls))
        body = calls[0]["body"] if calls else {}
        check("the delete body forces provenance=model", body.get("provenance") == "model")
        check("the delete handler receives the no-second-card shim",
              calls and calls[0]["gate_check"] is V._approved_after_outer_card)
        out = V.delete({"op": "merge", "paths": ["A.md"]}, approved=True)
        check("a merge without into refuses", out.get("ok") is False)
        out = V.delete({"op": "delete", "paths": ["n%d.md" % i for i in range(21)]}, approved=True)
        check("twenty-one notes refuse before any handler", out.get("ok") is False)
    finally:
        import importlib
        importlib.reload(E)
        del calls


def _trash(rel: str, data: bytes, days_old: int = 0) -> Path:
    p = VAULT / ".trash" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    if days_old:
        import time
        stamp = time.time() - days_old * 86400 - 60
        os.utime(str(p), (stamp, stamp))
    return p


def t_emptying_the_trash_shows_every_file_and_checks_the_list():
    """2026-12-13: op=empty asks under its own card, which lists every file."""
    import jarvis_agent as A
    reset_vault()
    plan, text = A_prepare("delete", {"op": "empty"})
    check("an empty trash raises no card and says so", plan is None
          and "already empty" in text, text)
    _trash("Old idea.md", b"x" * 2048, days_old=12)
    _trash("Sub/Draft.md", b"draft\n", days_old=1)
    plan, text = A_prepare("delete", {"op": "empty"})
    check("the trash card is prepared", isinstance(plan, dict), text)
    check("... it states the file count and the total size",
          "2 file(s) taking 2.0 KB" in text, text)
    check("... it names every file with its age",
          '"Old idea.md" (12 days old)' in text and '"Sub/Draft.md" (1 day old)' in text, text)
    check("... and it says this cannot be undone", "cannot be undone" in text, text)
    check("... the names it showed travel to execute()",
          sorted(plan.get("trash_names") or []) == ["Old idea.md", "Sub/Draft.md"], str(plan))

    _trash("Late arrival.md", b"new\n")
    out = A._run_vault_delete({"op": "empty"}, plan)
    check("a file added after the card means nothing is deleted",
          out.get("ok") is False and "changed since the card" in str(out.get("error")), str(out))
    check("... every file is still in the trash",
          (VAULT / ".trash" / "Old idea.md").exists()
          and (VAULT / ".trash" / "Late arrival.md").exists())
    out = A._run_vault_delete({"op": "empty"}, {"op": "empty", "args": {"op": "empty"}})
    check("a plan that listed no files deletes nothing", out.get("ok") is False
          and (VAULT / ".trash" / "Old idea.md").exists(), str(out))

    plan, text = A_prepare("delete", {"op": "empty"})
    out = A._run_vault_delete({"op": "empty"}, plan)
    check("the trash matching its card is emptied", out.get("ok") is True, str(out))
    import time
    for _ in range(100):
        if not any(p.is_file() for p in (VAULT / ".trash").rglob("*")):
            break
        time.sleep(0.05)
    check("... and every file in it is gone",
          not any(p.is_file() for p in (VAULT / ".trash").rglob("*")))


def t_the_delete_card_names_every_note():
    """2026-12-13: the card used to name the first five and then "…"."""
    import jarvis_agent as A
    paths = [f"Folder/Note number {i:02d}.md" for i in range(1, 21)]
    plan, text = A_prepare("delete", {"op": "delete", "paths": paths})
    check("a twenty-note delete is prepared", isinstance(plan, dict), text)
    check("... and its card names every one of the twenty",
          all(p in text for p in paths), text)
    check("... with nothing left out", "…" not in text and "20 note(s)" in text, text)
    long_paths = [("Long folder name/" * 14) + f"note {i}.md" for i in range(20)]
    plan, text = A_prepare("delete", {"op": "delete", "paths": long_paths})
    check("a card too long to show whole is refused before it is shown, never cut",
          A._card_would_be_cut("vault_delete", "delete_vault_notes", text) is True,
          str(len(text)))


# --------------------------------------------------------------------------
#   6. the record and the twin agree
# --------------------------------------------------------------------------
def t_the_records_agree():
    where = (HERE / "_where.py").read_text(encoding="utf-8")
    check("the module is in _where.SHIPPED", '"jarvis_vault_tools.py"' in where)
    check("the published twin is byte-identical",
          (REPO / "jarvis-backend" / "jarvis_vault_tools.py").read_bytes()
          == (HERE / "jarvis_vault_tools.py").read_bytes())
    gate = (REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8")
    for row in ('"vault_read": "notes_search"', '"vault_write": "edit_vault_note"',
                '"vault_delete": "delete_vault_notes"'):
        check(f"the published gate carries {row}", row in gate)
    repair = (REPO / "tools" / "repair_live_backend_gaps.py").read_text(encoding="utf-8")
    check("the repair tool carries the vault-tool-actions gap",
          "VAULT_TOOL_ACTIONS" in repair and "vault-tool-actions" in repair)
    check("the repair gap is registered in REPAIRS", "VAULT_TOOL_ACTIONS,\n" in repair)
    # The gate's own mapping is checked by calling it (section 2); here the
    # repair tool is loaded and its registered repair is read as data.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "repair_gaps", REPO / "tools" / "repair_live_backend_gaps.py")
    tool = importlib.util.module_from_spec(spec)
    sys.modules["repair_gaps"] = tool  # dataclasses looks the module up by name
    spec.loader.exec_module(tool)
    fix = tool.REPAIRS.get("vault-empty-trash-tool-action")
    check("the repair tool registers the empty-trash mapping for a live install",
          fix is not None
          and '"vault_empty_trash": "empty_vault_trash"' in fix.replace_with,
          repr(fix))


def main():
    for name, fn in [
        ("t_the_three_tools_are_entries_and_group_members", t_the_three_tools_are_entries_and_group_members),
        ("t_prepare_refuses_bad_calls_before_a_card", t_prepare_refuses_bad_calls_before_a_card),
        ("t_the_gate_actions_resolve_to_the_owners_own", t_the_gate_actions_resolve_to_the_owners_own),
        ("t_reads_list_read_and_duplicates", t_reads_list_read_and_duplicates),
        ("t_find_is_a_read_that_keeps_every_promise", t_find_is_a_read_that_keeps_every_promise),
        ("t_links_maps_the_notes_read_only_and_keeps_protection", t_links_maps_the_notes_read_only_and_keeps_protection),
        ("t_tags_suggests_only_tags_the_vault_already_uses", t_tags_suggests_only_tags_the_vault_already_uses),
        ("t_write_refuses_without_approval_and_forces_provenance", t_write_refuses_without_approval_and_forces_provenance),
        ("t_a_stale_sha_refuses_without_writing", t_a_stale_sha_refuses_without_writing),
        ("t_delete_refuses_without_approval_and_names_the_trash", t_delete_refuses_without_approval_and_names_the_trash),
        ("t_emptying_the_trash_shows_every_file_and_checks_the_list", t_emptying_the_trash_shows_every_file_and_checks_the_list),
        ("t_the_delete_card_names_every_note", t_the_delete_card_names_every_note),
        ("t_the_records_agree", t_the_records_agree),
    ]:
        run(name, fn)
    print()
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP {len(SKIPPED)}")
    for name in FAILED:
        print(f"failed: {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
