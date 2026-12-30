"""The plug-in catalogue must account for EVERY `plugins/ready/` folder.

WHY THIS EXISTS

Until 2026-10-28 `tools/gen_plugin_catalogue.py` built its list from
`$PATCHES` only. A folder that was born as a folder - a real drop-in with its
own `plugin.json` and no patch to mirror - was left out of
`plugins/registry.json` and out of `plugins/README.md`. Ten were:
`receipts`, `skill-hub`, `vault`, `voiceprint`, `notion-obsidian`,
`media-index`, `sandbox`, `self-improve`, `auto-router` and
`vault-organizer`. The README said "27 drop-in modules" while `ready/` held
37, and nothing failed: the generator's `--check` compared only the files it
wrote, so a folder it chose not to write could not be seen as stale.

WHAT THIS PINS

  - the committed tree accounts for every folder: 28 patch-backed drop-ins
    plus the twelve no-patch ones above (and that list is written down, so
    losing one is a failure rather than a smaller number);
  - a synthetic folder the catalogue cannot read - no manifest, a manifest
    that will not parse, or a complete one - is REPORTED in `unaccounted`,
    listed in `folders`, or pruned when it is a stale patch mirror, and never
    silently dropped;
  - the generator's write mode refuses a folder it cannot account for.

The three synthetic cases swap `gen.PLUGINS` for a temporary folder and put it
back in a `finally`: they prove the refusal path without touching the tree.

    python3 test_plugin_catalogue.py
"""
import importlib.util
import json
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
GEN = REPO / "tools" / "gen_plugin_catalogue.py"

FAILED, PASSED, SKIPPED = [], [], []

#: The no-patch drop-ins: the ten that were the whole of the 2026-10-28 gap,
#: plus `model-recommendations` (the 2026-10-28 advisor's own install block lives
#: in its backend module, so its folder replaces no patch) and `jarvis-calendar`
#: (the 2026-10-29 local calendar, whose routes come from its own install()).
#: They replace no patch, so `$PATCHES` cannot name them; their own
#: `plugin.json` is the manifest. Adding another is a catalogue-count change:
#: put it here too.
NO_PATCH = {
    "antislop",
    # The mic button while Atlas is busy (2026-12-21, jarvis_mic_press.py).
    "mic-press",
    # Hands-free mode (2026-11-04, jarvis_handsfree.py): its four routes come
    # from the module's own install(), called by the drop-in loader, so the
    # folder is the whole of its wiring and no patch is added to
    # `jarvis_hud.py`. `backend/handsfree.patch` exists but touches ONLY
    # `jarvis_gate.py` (two `_RISK` rows, one `_TOOL_ACTIONS` line, two
    # `_NO_RULE_FROM_DENIAL` lines) - a patch that is not a route patch is not
    # what this list is about.
    "handsfree",
    "google-calendar",
    "google-tasks",
    # The app builder's last two steps (2026-10-30, JARVIS-API section 166):
    # `jarvis_android_builder.install()` answers its four routes, called by the
    # drop-in loader, so the folder is the whole of its wiring and no patch is
    # added to `jarvis_hud.py`.
    "android-builder",
    "jarvis-calendar",
    # Send one file to the phone (2026-10-31, Gemini Q7): its two routes
    # come from jarvis_send_file.install(), called by the drop-in loader, so
    # the folder is the whole of its wiring and no patch is added.
    "send-file",
    # "Protected from Atlas" (2026-10-31): its five routes come from its
    # own install(), called by the drop-in loader; the folder is the whole
    # of its wiring and no patch is added to jarvis_hud.py.
    "protected-items",
    # The Obsidian notes editor (2026-10-31): its four routes come from its own
    # install(), called by the drop-in loader; the folder is the whole of its
    # wiring and no patch is added to `jarvis_hud.py`.
    "notes-edit",
    # The owner's 2026-11-02 life-coach set: habit check-ins and the mood log
    # are born as folders. Each module's own install() answers its routes
    # (GET/POST /api/habits and /api/mood), called by the drop-in loader, so
    # neither replaces a patch and no patch is added to jarvis_hud.py.
    "habits",
    "mood",
    "auto-router",
    "media-index",
    "notion-obsidian",
    "ui-layout",
    # The product check WIRED (jarvis_product_check.py, 2026-11-04; the owner's
    # choice "wire the existing product check"): its ONE route comes from its
    # own install(), called by the drop-in loader, so the folder is the whole
    # of its wiring and no patch is added to `jarvis_hud.py` (the gate's own
    # two rows are `product-check.patch`, which is a core patch).
    "product-check",
    "receipts",
    "sandbox",
    "self-improve",
    # What Atlas is made of on this PC (jarvis_self_portrait.py, 2026-11-03;
    # the owner's ask that it be aware of every setting, function and ability
    # it has): its own install() answers /api/self, /api/self/version and the
    # conversation routes, called by the drop-in loader, so the folder is the
    # whole of its wiring and no patch is added to `jarvis_hud.py`.
    "self-portrait",
    "skill-hub",
    # The skills menu (2026-11-02, the owner's Hermes-skills scope B): its
    # five routes come from jarvis_skill_menu.install(), called by the drop-in
    # loader, so the folder is the whole of its wiring and no patch is added to
    # `jarvis_hud.py`.
    "skill-menu",
    # Smart memory's five switches (2026-12-13): GET/POST /api/memory/smart
    # comes from jarvis_smart_memory.install(), called by the drop-in loader,
    # so the folder is the whole of its wiring and no patch is added.
    "smart-memory",
    # Atlas's self-review (2026-12-21): GET/POST /api/self_review from
    # jarvis_review_runner.install(), called by the drop-in loader.
    "self-review",
    "vault",
    "vault-organizer",
    "voiceprint",
    # Recording a phone call (jarvis_call_notes.py, 2026-11-04): its four
    # routes come from its own install(), called by the drop-in loader, so the
    # folder is the whole of its wiring and no patch is added to
    # `jarvis_hud.py`.
    "call-notes",    # The watchers' decision log (2026-11-04, the owner-forwarded
    # dsh-superagent spec, Part II pattern 1): GET /api/watch/decisions comes
    # from jarvis_watch_ci.install(), called by the drop-in loader, so the
    # folder is the whole of its wiring and no patch is added to
    # `jarvis_hud.py` - which also keeps the route out of that file's dispatch
    # tuple, where every addition has to be ordered around two other patches.
    "watch-decisions",
    # A document from the owner's phone (2026-11-05, JARVIS-API section 196;
    # the owner's ask: "upload any documents through the jarvis app ... fully
    # processed as if I was uploading it to the jarvis desktop"). The three
    # /api/upload routes come from jarvis_upload.install(), called by the
    # drop-in loader, so the folder is the whole of its wiring and no patch is
    # added to `jarvis_hud.py`.
    "upload",
    # The automatic read-aloud switch (2026-11-07, jarvis_read_aloud.py): its
    # GET/POST /api/read-aloud routes come from its own install(), called by the
    # drop-in loader, so the folder is the whole of its wiring and no patch is
    # added to `jarvis_hud.py`.
    "read-aloud",
    # The auto Wi-Fi reconnect (2026-11-08, the owner's ask that it default on
    # and be changeable in Settings or chat): GET/POST /api/wifi-reconnect come
    # from jarvis_wifi.install(), called by the drop-in loader, so the folder is
    # the whole of its wiring and no patch is added to `jarvis_hud.py`.
    "wifi-reconnect",
    # Creator mode (2026-11-09, Wave 13; the owner's ruling that its scope is
    # "Plug-ins and skills"): its two routes (/api/creator/incoming and
    # /api/creator/install) come from jarvis_creator.install(), called by the
    # drop-in loader, so the folder is the whole of its wiring and no patch is
    # added to `jarvis_hud.py`.
    "creator-mode",
    # The phone asking for a desktop update (2026-11-18; the owner's ask that
    # the phone be able to ask for the same update the PC can do). Its two
    # routes (GET /api/update/status, POST /api/update/request) come from
    # jarvis_update.install(), called by the drop-in loader, so the folder is
    # the whole of its wiring and no patch is added to `jarvis_hud.py` - nor a
    # `phone-update.patch` anywhere else. The card it raises is the one the
    # chat already raises (`desktop_update`), which is why this list grows and
    # the patch stack does not.
    "update",
    # The typed answer's layout (2026-11-25, jarvis_answer_style.py; the
    # owner's "if atlas has a long response can it be put with bullet points"
    # and "adjust it in the settings and adjust it through chat"): its
    # GET/POST /api/answer-style routes come from its own install(), called by
    # the drop-in loader, so the folder is the whole of its wiring and no patch
    # is added to `jarvis_hud.py` - the same shape the read-aloud switch took
    # the day before it.
    "answer-style",
    # The teaching choices (2026-12-09, jarvis_tutor_prefs.py): GET/POST
    # /api/tutor-settings from its own install(), no patch, the same shape.
    "tutor-settings",
    # The lock card (2026-12-11, jarvis_lock_card.py): GET/POST /api/lock from
    # its own install(), no patch, the same shape.
    "lock-settings",
    # The workout coach (2026-12-12, jarvis_workout.py): /api/workout/... from
    # its own install(), no patch, the same shape.
    "workout",

    # Quote notifications (2026-12-12, jarvis_quotes.py): GET/POST /api/quotes...
    # from its own install(), no patch, the same shape.
    "quotes",
    # Atlas's trash bin (2026-12-13, jarvis_trash.py): GET/POST /api/trash from
    # its own install(), no patch, the same shape.
    "trash",
    # The owner's trackers (2026-12-15, jarvis_trackers.py): GET/POST
    # /api/trackers from its own install(), no patch, the same shape.
    "trackers",
    # The Roadmap and the testing record (2026-12-16, built 2026-12-30,
    # jarvis_roadmap.py): GET /api/roadmap from its own install(), no patch.
    "roadmap",
    # The coaching dial and pause (2026-12-12, jarvis_coaching.py): GET/POST
    # /api/coaching from its own install(), no patch, the same shape.
    "coaching",

    # Check-ins you write yourself (2026-12-12, jarvis_checkin_list.py): GET/POST
    # /api/checkin-list from its own install(), no patch, the same shape.
    "checkin-list",

    # Promise reminders (2026-12-13, jarvis_promise.py): GET/POST
    # /api/promise from its own install(), no patch, the same shape.
    # When Atlas speaks up by itself (2026-12-24): jarvis_offers.py wraps the handler itself.
    "offers",
    "promise-offer",
    # Day counters (2026-12-12, jarvis_day_counters.py): GET/POST /api/counters
    # from its own install(), no patch, the same shape.
    "day-counters",
    # Recording transcripts carry on after a restart (2026-12-12,
    # jarvis_transcripts.py step 2): its install() adds no route at all, it only
    # picks the transcript list back up, so no patch is added.
    "transcripts",
    # Watching a video together (2026-12-23, jarvis_watch_along.py): GET/POST
    # /api/watch-along from its own install(), no patch, the same shape.
    "watch-along",
    # Loose ends (2026-12-24, jarvis_loose_ends.py): GET/POST /api/loose-ends from its
    # own install(), no patch, the same shape.
    "loose-ends",
    # The Story desk (2026-12-25, jarvis_story_desk.py): GET/POST /api/stories from
    # its own install(), no patch, the same shape.
    "story-desk",
    # View copy (2026-12-26, jarvis_view_copy.py): GET/POST /api/view_copy from its
    # own install(), no patch, the same shape.
    "view-copy",
    # Modes (2026-12-27, jarvis_modes.py): GET/POST /api/modes from its own
    # install(), no patch, the same shape.
    "modes",
    # The PC card for subscriptions and Facebook drafts (2026-12-26, jarvis_my_lists.py).
    "my-lists",
    # "Share a copy" (2026-12-26, jarvis_send_copy.py): /api/share/* from its own
    # install(), no patch, the same shape.
    "send-copy",
}


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def gen_module():
    spec = importlib.util.spec_from_file_location(
        "test_gen_plugin_catalogue", GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ready_names(plugins: Path) -> set:
    ready = plugins / "ready"
    return ({p.name for p in ready.iterdir() if p.is_dir()}
            if ready.is_dir() else set())


def with_plugins(gen, plugins: Path, fn):
    """Run `fn()` while the generator's `PLUGINS` points at a temp folder."""
    old = gen.PLUGINS
    gen.PLUGINS = plugins
    try:
        return fn()
    finally:
        gen.PLUGINS = old


def t_every_ready_folder_is_in_the_catalogue():
    """The committed tree: no folder outside the two lists, and the ten
    no-patch drop-ins are the audited ones."""
    if not GEN.is_file():
        SKIPPED.append("the generator")
        print("skip  tools/gen_plugin_catalogue.py is not in this layout")
        return
    gen = gen_module()
    data = gen.build()
    on_disk = ready_names(gen.PLUGINS)
    listed = ({e["name"] for e in data["entries"] if e["bucket"] == "plug-in"}
              | {f["name"] for f in data["folders"]})
    check("catalogue: every plugins/ready folder is in one of the two lists",
          on_disk == listed,
          f"on disk but not listed: {sorted(on_disk - listed)}\n"
          f"listed but not on disk: {sorted(listed - on_disk)}")
    check("catalogue: the counts add up",
          data["ready_count"] == len(on_disk) == len(listed)
          and data["folder_count"] == len(data["folders"]),
          f"ready_count={data['ready_count']} on_disk={len(on_disk)} "
          f"listed={len(listed)} folder_count={data['folder_count']}")
    check("catalogue: nothing is unaccounted",
          not data["unaccounted"], str(data["unaccounted"]))
    check("catalogue: the no-patch drop-ins are the audited ones",
          {f["name"] for f in data["folders"]} == NO_PATCH,
          f"got {sorted(f['name'] for f in data['folders'])}")
    check("catalogue: every no-patch row is complete",
          all(f.get("module") and f.get("install") in ("handler", "none")
              and isinstance(f.get("stack_order"), int) and f.get("summary")
              and "replaces_patch" not in f
              for f in data["folders"]),
          str(data["folders"]))


def t_a_folder_with_no_manifest_is_reported():
    """A folder with no `plugin.json` cannot be a drop-in; it must be named,
    not skipped, and it must not be deleted."""
    if not GEN.is_file():
        SKIPPED.append("the generator")
        return
    gen = gen_module()
    with tempfile.TemporaryDirectory() as tmp:
        plugins = Path(tmp)
        stray = plugins / "ready" / "stray"
        stray.mkdir(parents=True)
        data = with_plugins(gen, plugins, gen.build)
        check("catalogue: a folder with no plugin.json is REPORTED",
              [u for u in data["unaccounted"] if u.get("folder") == "stray"],
              str(data["unaccounted"]))
        check("catalogue: it is not silently listed as a drop-in",
              "stray" not in {f["name"] for f in data["folders"]})
        removed = with_plugins(gen, plugins, lambda: gen.prune_ready(data))
        check("catalogue: it is NOT deleted, so a half-written feature survives",
              stray.is_dir() and removed == [], f"removed={removed}")


def t_a_broken_manifest_is_reported():
    """A manifest that will not parse is the case a bare try/except would
    swallow. It is reported in `unaccounted` by name."""
    if not GEN.is_file():
        SKIPPED.append("the generator")
        return
    gen = gen_module()
    with tempfile.TemporaryDirectory() as tmp:
        plugins = Path(tmp)
        folder = plugins / "ready" / "bad"
        folder.mkdir(parents=True)
        (folder / "plugin.json").write_text("{not json", encoding="utf-8")
        data = with_plugins(gen, plugins, gen.build)
        bad = [u for u in data["unaccounted"] if u.get("folder") == "bad"]
        check("catalogue: a manifest that will not parse is REPORTED, not swallowed",
              bad and "parse" in bad[0].get("why", ""), str(data["unaccounted"]))


def t_a_complete_no_patch_folder_is_listed():
    """The positive case: name, module, install, stack_order and summary, and
    no replaces_patch, is a drop-in the catalogue lists."""
    if not GEN.is_file():
        SKIPPED.append("the generator")
        return
    gen = gen_module()
    with tempfile.TemporaryDirectory() as tmp:
        plugins = Path(tmp)
        folder = plugins / "ready" / "kept"
        folder.mkdir(parents=True)
        (folder / "plugin.json").write_text(json.dumps({
            "name": "kept",
            "module": "jarvis_receipts",
            "install": "handler",
            "stack_order": 999,
            "summary": "a kept one.",
        }), encoding="utf-8")
        data = with_plugins(gen, plugins, gen.build)
        kept = [f for f in data["folders"] if f["name"] == "kept"]
        check("catalogue: a complete no-patch folder is listed",
              kept and kept[0]["module"] == "jarvis_receipts"
              and kept[0]["stack_order"] == 999, str(data["folders"]))
        check("catalogue: it is not unaccounted", not data["unaccounted"],
              str(data["unaccounted"]))


def t_a_stale_patch_mirror_is_pruned_not_refused():
    """A folder whose `replaces_patch` is no longer a drop-in is a stale
    mirror: the generator names it in `--check`, and write mode prunes it.
    This is what keeps an old folder from blocking every future run."""
    if not GEN.is_file():
        SKIPPED.append("the generator")
        return
    gen = gen_module()
    with tempfile.TemporaryDirectory() as tmp:
        plugins = Path(tmp)
        old = plugins / "ready" / "old"
        old.mkdir(parents=True)
        (old / "plugin.json").write_text(json.dumps({
            "name": "old",
            "module": "jarvis_news",
            "install": "handler",
            "stack_order": 5,
            "summary": "an old one.",
            "replaces_patch": "not-a-patch-any-more.patch",
        }), encoding="utf-8")
        data = with_plugins(gen, plugins, gen.build)
        check("catalogue: a stale patch mirror is REPORTED (not silently kept)",
              [u for u in data["unaccounted"] if u.get("folder") == "old"],
              str(data["unaccounted"]))
        removed = with_plugins(gen, plugins, lambda: gen.prune_ready(data))
        check("catalogue: write mode prunes a stale patch mirror",
              removed == ["old"] and not old.exists(), f"removed={removed}")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:
                FAILED.append(name)
                print(f"FAIL {name} raised")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
