"""A Notion export, imported, then organized: the two halves together.

    python3 backend/test_notion_to_organizer.py

WHY THIS SUITE EXISTS. `test_vault_organizer.py` hand-writes `database:` into
its notes, and `test_notion_obsidian.py` never runs what the importer wrote
through the organizer, so every seam between the two was untested and seven
problems sat in it unseen (the notes organizer design, 2026-11-30, "Stage 0").
This suite builds a small MADE-UP Notion export with the layout Notion really
writes (a title-only parent page beside a folder of children, a database as a
CSV beside a folder of row pages, a page that merely shares a row's title, a
loose page), imports it with the real importer into a temporary vault, and
plans the organization with the real organizer.

Nothing here reads the owner's notes. No model, no network, no pytest.
"""
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_notion_obsidian.py", "jarvis_vault_organizer.py",
                "jarvis_documents.py", "jarvis_notes.py")

TMP = Path(tempfile.mkdtemp(prefix=".jarvis-notion-org-", dir=str(Path.home())))
CONF = TMP / "config"
CONF.mkdir()
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CONF)
os.environ.pop("JARVIS_CONFIG_DIR", None)
os.environ.pop("JARVIS_OBSIDIAN_VAULT", None)

import jarvis_receipts as R  # noqa: E402
R._config_dir = lambda: CONF
import jarvis_notion_obsidian as N  # noqa: E402
N.fw = None
import jarvis_vault_organizer as V  # noqa: E402

FAILED, PASSED = [], []
SRC = TMP / "Export"
VAULT = TMP / "Vault"
ROOT = "Notion 2026-12-01"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def nid(n):
    return f"{n:032x}"


def w(rel, text):
    p = SRC / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def build():
    """The made-up export, laid out the way Notion lays it out."""
    shutil.rmtree(SRC, ignore_errors=True)
    shutil.rmtree(VAULT, ignore_errors=True)
    (VAULT / ".obsidian").mkdir(parents=True)
    w(f"Fitness {nid(1)}.md", "# Fitness\n")                    # title-only parent
    w(f"Fitness {nid(1)}/Workout Log {nid(2)}.md",
      "# Workout Log\n\n## Notes\n\nBench 3x8 at 135.\nSquat 3x5 at 185.\n")
    w(f"Fitness {nid(1)}/Knee mobility {nid(3)}.md",
      "# Knee mobility\n\n## Notes\n\nHeel slides daily. Foam roll quads.\n")
    w(f"Work {nid(4)}.md", "# Work\n")
    w(f"Work {nid(4)}/Sprint plan {nid(5)}.md",
      "# Sprint plan\n\n## Notes\n\nShip the report. Fix login bug.\n")
    w(f"Reading List {nid(6)}.csv", "Name,Status\nDune,Done\nEmma,Reading\n")
    w(f"Reading List {nid(6)}_all.csv", "Name,Status\nDune,Done\nEmma,Reading\n")
    w(f"Reading List {nid(6)}/Dune {nid(7)}.md",
      "# Dune\n\nStatus: Done\n\nSpice and sandworms.\n")
    w(f"Reading List {nid(6)}/Emma {nid(8)}.md",
      "# Emma\n\nStatus: Reading\n\nAusten novel.\n")
    w(f"Dune {nid(9)}.md", "# Dune\n\nMy thoughts on the film, not the book.\n")
    w(f"Loose idea {nid(10)}.md", "# Loose idea\n\n## Notes\n\nBuy a standing desk.\n")
    p = N.plan_import(str(SRC), str(VAULT), today="2026-12-01")
    out = N.run_import(p, approved=True, record=False)
    assert out.get("ok"), out
    return out


def plan(scheme="mocs_only"):
    return V.plan_vault_organization(str(VAULT), scheme=scheme)


def text(rel):
    return (VAULT / ROOT / rel).read_text(encoding="utf-8")


def note_rows(pl):
    return {n["name"]: n for n in pl["mocs_preview"]}


def t_database_rows_carry_their_database_name():
    build()
    for row in ("Reading List/Dune.md", "Reading List/Emma.md"):
        check(f"the row {row} carries `database: Reading List`",
              "database: Reading List" in text(row), text(row))
    check("a row still gets its columns", "status: Done" in text("Reading List/Dune.md"))


def t_a_page_that_only_shares_a_rows_title_gets_nothing():
    build()
    page = text("Dune.md")
    check("the loose page called Dune has no `status`", "status:" not in page, page)
    check("and no `database:`", "database:" not in page, page)


def t_the_base_names_the_database_folder_not_the_one_above():
    build()
    base = text("Reading List.base")
    check("the .base filters the database's own folder",
          f'file.inFolder("{ROOT}/Reading List")' in base, base)
    check("not the whole import folder",
          f'file.inFolder("{ROOT}")' not in base, base)


def t_the_import_folder_is_not_a_topic():
    build()
    topics = {m["topic"] for m in plan()["mocs_preview"]}
    check("no map is named after the import folder", ROOT not in topics, topics)
    check("the Notion sections are the topics",
          {"Fitness", "Work", "Reading List"} <= topics, topics)


def t_a_loose_imported_note_is_general_not_a_new_topic():
    build()
    topics = {m["topic"] for m in plan()["mocs_preview"]}
    check("a note in no section is filed under General", "General" in topics, topics)
    check("there is no topic made from the word 'Loose'", "Loose idea" not in topics, topics)


def t_a_notes_heading_is_not_a_tag():
    build()
    pl = plan("topic_folders")
    tags = []
    for m in pl["moves_preview"]:
        tags += m.get("tags_after", [])
    check("no note got the tag `notes` from a '## Notes' heading", "notes" not in tags, tags)
    check("and none got the import folder as a tag",
          not any("notion" in t for t in tags), tags)


def t_title_only_parent_pages_are_not_empty_stubs():
    build()
    s = plan()["summary"]
    check("Fitness and Work are not listed as empty", s["empty_stubs_found"] == 0, s)


def t_a_real_empty_note_is_still_a_stub():
    build()
    w(f"Blank {nid(11)}.md", "# Blank\n")
    shutil.rmtree(VAULT, ignore_errors=True)
    (VAULT / ".obsidian").mkdir(parents=True)
    N.run_import(N.plan_import(str(SRC), str(VAULT), today="2026-12-01"),
                 approved=True, record=False)
    s = plan()["summary"]
    check("an empty page with no children is still found", s["empty_stubs_found"] == 1, s)


def t_topic_folders_keeps_the_sections_and_the_database_rows_stay_put():
    build()
    pl = plan("topic_folders")
    to = {m["from_path"]: m["to_path"] for m in pl["moves_preview"]}
    check("Workout Log is filed under its section",
          to.get(f"{ROOT}/Fitness/Workout Log.md") == "02 - Areas & Topics/Fitness/Workout Log.md", to)
    check("Sprint plan is filed under its section",
          to.get(f"{ROOT}/Work/Sprint plan.md") == "02 - Areas & Topics/Work/Sprint plan.md", to)
    check("a Notion parent page goes with its section",
          to.get(f"{ROOT}/Fitness.md") == "02 - Areas & Topics/Fitness/Fitness.md", to)
    check("database rows do not move",
          not any("Reading List/" in k for k in to), list(to))
    check("so the .base and its rows stay together",
          (VAULT / ROOT / "Reading List.base").exists())


def t_the_plan_changes_nothing():
    build()
    before = sorted(str(p.relative_to(VAULT)) for p in VAULT.rglob("*") if p.is_file())
    plan()
    plan("topic_folders")
    after = sorted(str(p.relative_to(VAULT)) for p in VAULT.rglob("*") if p.is_file())
    check("planning wrote nothing into the vault", before == after)


def main():
    tests = (t_database_rows_carry_their_database_name,
             t_a_page_that_only_shares_a_rows_title_gets_nothing,
             t_the_base_names_the_database_folder_not_the_one_above,
             t_the_import_folder_is_not_a_topic,
             t_a_loose_imported_note_is_general_not_a_new_topic,
             t_a_notes_heading_is_not_a_tag,
             t_title_only_parent_pages_are_not_empty_stubs,
             t_a_real_empty_note_is_still_a_stub,
             t_topic_folders_keeps_the_sections_and_the_database_rows_stay_put,
             t_the_plan_changes_nothing)
    for t in tests:
        try:
            t()
        except Exception:                                    # noqa: BLE001
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
