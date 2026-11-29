"""Does ONE canonical beside-file table drive BOTH routes to a live PC?

    python3 test_beside_shipped_one_list.py

WHY THIS EXISTS (the owner's ruling Q2, 2026-11-28)

Two tools carry the files that sit BESIDE the backend modules rather than being
imported by them:

  * `tools/gen_base_from_backend.py` re-takes them into the published base
    (`jarvis-backend/`), so a fresh clone has them;
  * `tools/reconcile_live_backend.py` carries the ones the patcher cannot onto
    the owner's own live PC.

Each kept its OWN hand-typed list, and on 2026-11-28 those lists had drifted:
the broker registry was added to the generator's list, so every base/regen
check passed, and the deploy tool's list did not name it. Measured on the
owner's machine: a deploy printed PASS, `jarvis_privacy_removal.py` arrived,
`privacy_broker_registry.json` did not, `broker_count()` answered zeros, and
the chat truthfully said the broker list was not beside the module.

The ruling: land the one-line repair, then unify both lists into ONE shared
canonical constant. It is `backend/_where.py`'s `BESIDE_SHIPPED` now, and both
tools import it instead of keeping a table of their own. This suite proves the
one-list property at runtime - not by reading anyone's source text:

  1. the canonical table is well formed (names, sources, reasons, routes);
  2. BOTH tools expose the SAME object, and each tool's public table is exactly
     a view of it - so a file added to the one table is in the base AND on the
     deploy with no second edit;
  3. every route claim is true against the authoritative `$SHIPPED` list in
     `scripts/apply-patches.ps1` (parsed by the deploy tool's own parser), and
     the only files a deploy never carries are the documented special cases;
  4. every file in the table is really in the published base, and every
     `{repo}` source really exists;
  5. the generator PLANS every row, and the deploy PLANS every row its route
     says it must carry;
  6. the byte-for-byte files are all in `$SHIPPED`, so their separate tuple
     cannot lose one either.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import _where  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import gen_base_from_backend as G  # noqa: E402
import reconcile_live_backend as R  # noqa: E402

FAILED, PASSED = [], []

#: The three files a deploy deliberately never carries. Each has its reason in
#: the canonical table's own comment and in `plan_release_files`'s docstring:
#: the owner's settings file must never be overwritten, the look spec is
#: re-taken from his own folder, and the desktop's lockfile is not the
#: backend's.
NEVER_DEPLOYED = ("jarvis-framework.toml", "jarvis-visual-spec.json",
                  "rust-crates.lock")

#: What the fixture source folder holds as the owner's live look spec. Only its
#: presence matters here - the file's bytes are not this suite's business.
FAKE_LOOK_SPEC = '{"version": "fixture", "room": "beside-one-list"}\n'


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond and detail:
        print("        " + str(detail)[-800:])


def canonical() -> tuple:
    """The one table, under the name the ruling gives it."""
    return _where.BESIDE_SHIPPED


def canonical_names(routes=None) -> tuple:
    """(name, ...) for the canonical rows, optionally only those with a route."""
    return tuple(name for name, _source, _why, route in canonical()
                 if routes is None or route in routes)


def shipped_leaves() -> set:
    """The live names `$SHIPPED` carries, read by the deploy tool's own parser.

    This is the authority a row's `shipped` route is a claim about: the patcher
    copies these, and the deploy's shipped-sync copies the same entries from the
    reference it deploys, so a file in this set reaches a live PC by itself.
    """
    script = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    entries = R.parse_powershell_list(script, "SHIPPED")
    return {live for _repo_path, live in R.flatten_shipped(entries)}


def source_of(row) -> Path:
    """Where the row says its base copy comes from, for a `{repo}` row."""
    return Path(row[1].format(repo=REPO.as_posix(), source=""))


def t_the_one_table_is_well_formed():
    table = canonical()
    check("backend/_where.py defines one canonical BESIDE_SHIPPED tuple",
          isinstance(table, tuple) and len(table) >= 40, type(table))
    bad = []
    for row in table:
        if not (isinstance(row, tuple) and len(row) == 4):
            bad.append(f"{row!r}: not a 4-tuple")
            continue
        name, source, why, route = row
        if not (isinstance(name, str) and name and "/" not in name
                and "\\" not in name):
            bad.append(f"{row!r}: the name is not a bare base file name")
        if not (isinstance(source, str) and source):
            bad.append(f"{row!r}: no source")
        elif set(part.split("}")[0] for part in source.split("{")[1:]
                 if "}" in part) - {"repo", "source"}:
            bad.append(f"{row!r}: an unknown placeholder in the source")
        elif "{repo}" not in source and "{source}" not in source:
            bad.append(f"{row!r}: the source names neither {{repo}} nor {{source}}")
        if not (isinstance(why, str) and why.strip()):
            bad.append(f"{row!r}: no reason")
        if route not in (_where.BESIDE_ROUTE_SHIPPED, _where.BESIDE_ROUTE_DEPLOY,
                         _where.BESIDE_ROUTE_NEVER):
            bad.append(f"{row!r}: unknown route {route!r}")
    check("every row is (name, source, why, route) with a named source and reason",
          not bad, bad)
    names = [row[0] for row in table]
    check("... and no file name is written twice",
          len(names) == len(set(names)),
          sorted(n for n in names if names.count(n) > 1))
    check("... and the three routes are the only ones a row may carry",
          {row[3] for row in table}
          == {_where.BESIDE_ROUTE_SHIPPED, _where.BESIDE_ROUTE_DEPLOY,
              _where.BESIDE_ROUTE_NEVER},
          sorted({row[3] for row in table}))


def t_both_tools_use_the_one_table():
    """The heart of it: one object, and each public table is exactly its view."""
    check("the base generator imports the canonical table itself (one object)",
          G.BESIDE_SHIPPED is canonical(), type(G.BESIDE_SHIPPED))
    check("the deploy tool imports the same canonical table (one object)",
          R.BESIDE_SHIPPED is canonical(), type(R.BESIDE_SHIPPED))
    text_view = tuple((name, source, why) for name, source, why, _route in canonical())
    check("the generator's public BESIDE is exactly the table's (name, source, why) view",
          G.BESIDE == text_view, (len(G.BESIDE), len(text_view)))
    deploy_view = canonical_names({_where.BESIDE_ROUTE_DEPLOY})
    check("the deploy's public BESIDE_DEPLOY_FILES is exactly the table's deploy view",
          R.BESIDE_DEPLOY_FILES == deploy_view,
          (R.BESIDE_DEPLOY_FILES, deploy_view))
    only_here = set(canonical_names()) - ({row[0] for row in G.BESIDE}
                                          | {row[0] for row in G.BESIDE_BINARY})
    check("a name can no longer be in one tool's list and not the other's",
          not only_here, sorted(only_here))


def t_every_route_claim_is_true_against_shipped():
    leaves = shipped_leaves()
    wrong_shipped, wrong_deploy, wrong_never = [], [], []
    for name, source, _why, route in canonical():
        if route == _where.BESIDE_ROUTE_SHIPPED and name not in leaves:
            wrong_shipped.append(name)
        elif route == _where.BESIDE_ROUTE_DEPLOY:
            if name in leaves:
                wrong_deploy.append(f"{name} is in $SHIPPED, so its route is shipped")
            elif source != f"{{repo}}/backend/{name}":
                wrong_deploy.append(f"{name} is not read from {{repo}}/backend/{name}")
        elif route == _where.BESIDE_ROUTE_NEVER and name in leaves:
            wrong_never.append(name)
    check("every `shipped` row really is in $SHIPPED (the patcher carries it)",
          not wrong_shipped, wrong_shipped)
    check("every `deploy` row really is NOT in $SHIPPED and is read from "
          "{repo}/backend/<name> (so the deploy can show it from the ref)",
          not wrong_deploy, wrong_deploy)
    check("no `never` row is in $SHIPPED (it would mean the patcher carries it)",
          not wrong_never, wrong_never)
    never = set(canonical_names({_where.BESIDE_ROUTE_NEVER}))
    check("the only files a deploy never carries are the documented special cases",
          never == set(NEVER_DEPLOYED), sorted(never))
    sources = {name: source for name, source, _why, _route in canonical()}
    check("... and each source is the documented special case it stands for: the "
          "owner's template, his live-only look spec, and the desktop's lockfile",
          sources["jarvis-framework.toml"].startswith("{repo}/backend/rebuilt/")
          and sources["jarvis-visual-spec.json"].startswith("{source}/")
          and sources["rust-crates.lock"]
          == "{repo}/jarvis-desktop/src-tauri/Cargo.lock",
          {name: sources[name] for name in NEVER_DEPLOYED})


def t_every_row_is_really_in_the_published_base():
    base = REPO / "jarvis-backend"
    absent = [name for name in canonical_names() if not (base / name).is_file()]
    check("every canonical file is in the published base (jarvis-backend/)",
          not absent, absent)
    missing_src = [name for name, source, _why, _route in canonical()
                   if "{repo}" in source and not source_of((name, source)).is_file()]
    check("... and every {{repo}} source the base is re-taken FROM is here",
          not missing_src, missing_src)
    binary = [name for name, _source, _why in G.BESIDE_BINARY]
    check("... and every byte-for-byte file is in the base too",
          all((base / name).is_file() for name in binary),
          [n for n in binary if not (base / n).is_file()])


def t_the_generator_plans_every_row():
    work = Path(tempfile.mkdtemp(prefix="beside-one-list-gen-"))
    try:
        source = work / "source"
        source.mkdir()
        (source / "jarvis_hud.py").write_text('"""the HUD fixture"""\n',
                                              encoding="utf-8")
        (source / "jarvis-visual-spec.json").write_text(FAKE_LOOK_SPEC,
                                                        encoding="utf-8")
        want, problems = G.planned(source, REPO)
        check("the base generator can plan the base from a source folder",
              bool(want) and not problems, problems)
        missing = [name for name in canonical_names() if name not in want]
        check("... and it plans EVERY canonical row (nothing silently dropped)",
              not missing, missing)
        not_this_repo = [name for name, source_path, _why, _route in canonical()
                         if "{repo}" in source_path
                         and want.get(name) != G.read_text(source_of((name, source_path)))]
        check("... each from its named source, not from somewhere else",
              not not_this_repo, not_this_repo)
        check("... and the look spec comes from the source folder it names",
              want.get("jarvis-visual-spec.json") == FAKE_LOOK_SPEC,
              str(want.get("jarvis-visual-spec.json"))[:120])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def t_the_deploy_plans_every_row_it_must_carry():
    blob = b"the ref's own bytes\n"
    work = Path(tempfile.mkdtemp(prefix="beside-one-list-deploy-"))
    try:
        live = work / "live"
        live.mkdir()
        actions = R.plan_release_files(
            REPO, "origin/main", live,
            desktop_exe=work / "no-installed-desktop.exe",
            version_reader=lambda _path: "",
            show=lambda _repo, _ref, _name: blob)
        by_name = {action.name: action for action in actions}
        must_carry = set(R.BESIDE_DEPLOY_FILES)
        check("the deploy plans one action for every file it must carry",
              must_carry <= set(by_name), sorted(must_carry - set(by_name)))
        check("... each as a write of the reference's own bytes",
              all(by_name[n].status == "write" and by_name[n].blob == blob
                  for n in must_carry if n in by_name),
              [(n, by_name[n].status) for n in must_carry if n in by_name])
        not_planned = sorted(set(canonical_names()) - must_carry)
        check("... and it plans no other beside file (shipped and never rows stay "
              "out of the release-file step)",
              all(name not in by_name for name in not_planned), not_planned)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def t_the_byte_for_byte_tuple_cannot_lose_a_file():
    leaves = shipped_leaves()
    binary = [name for name, _source, _why in G.BESIDE_BINARY]
    check("every byte-for-byte file is in $SHIPPED, so both routes carry it like a module",
          all(name in leaves for name in binary),
          [name for name in binary if name not in leaves])
    check("... and none of them is also a text row (one file, one copy rule)",
          not (set(binary) & set(canonical_names())),
          sorted(set(binary) & set(canonical_names())))


if __name__ == "__main__":
    for fn in (t_the_one_table_is_well_formed,
               t_both_tools_use_the_one_table,
               t_every_route_claim_is_true_against_shipped,
               t_every_row_is_really_in_the_published_base,
               t_the_generator_plans_every_row,
               t_the_deploy_plans_every_row_it_must_carry,
               t_the_byte_for_byte_tuple_cannot_lose_a_file):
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
