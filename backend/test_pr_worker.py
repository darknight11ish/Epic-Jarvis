"""test_pr_worker.py - the pull request worker (jarvis_pr_worker.py).

No pytest, no network, no `gh`, no model. A fake `fetch` answers the GitHub
reads from a table, the merge and the fix are injected, and the status file
lives in a scratch folder.

WHAT IS PROVEN HERE:
  * every open pull request is read, page after page, with no cap (250 PRs);
  * the verdict words, in their order: held, draft, blocked, conflict,
    failing, running, ready, waiting;
  * the newest check run of a name decides, and a commit status counts too;
  * only a "ready" pull request is merged, pinned to the head it was read at;
  * a failing pull request gets at most `fix_tries` fix tries per head
    commit, then "needs you"; a new commit starts the count again;
  * a fix that wants to change an existing test becomes "needs you";
  * OFF sends nothing at all (the fake fetch is never called);
  * the fix turn's gate: this PR's fix stages run, a test change, another PR,
    a merge and anything else are refused, card-free reads run;
  * the switch: OFF at once, ON is one card that only "approved" at tier
    "ask" writes; a second ON waits on the same card;
  * set_enabled writes `[pr_worker] enabled` and reads it back;
  * tick: nothing when off, starts a sweep when due, files news as one note.
"""

import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_pr_worker.py", "jarvis_github.py")

_BASE = Path(tempfile.gettempdir()) / "jarvis-pr-worker-suite"
os.makedirs(_BASE, exist_ok=True)
_WORK = Path(tempfile.mkdtemp(dir=str(_BASE), prefix="run-"))
os.environ["JARVIS_PR_WORKER_DIR"] = str(_WORK / "state")

import jarvis_github as GH  # noqa: E402
import jarvis_pr_worker as W  # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []
REPO = "darknight11ish/Epic-Jarvis"
TOKEN = "ghp_" + "x" * 36


def check(label, ok, detail=""):
    if ok:
        PASSED.append(label)
        print(f"  ok   {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL {label} {detail}")


def sha(n):
    return f"{n:040x}"


def pr(n, **kw):
    doc = {"number": n, "title": f"PR {n}", "draft": False, "labels": [],
           "base": {"ref": "main"}, "head": {"sha": sha(n)},
           "mergeable_state": "clean"}
    doc.update(kw)
    return doc


def green_runs(n, *, fail=(), running=(), cancelled=()):
    out = []
    for i, name in enumerate(GH.REQUIRED_CHECKS, 1):
        if name in running:
            out.append({"id": i, "name": name, "status": "in_progress",
                        "conclusion": None})
        elif name in cancelled:
            out.append({"id": i, "name": name, "status": "completed",
                        "conclusion": "cancelled"})
        else:
            out.append({"id": i, "name": name, "status": "completed",
                        "conclusion": "failure" if name in fail else "success"})
    return out


class FakeGitHub:
    """Answers the worker's GET paths from tables; counts every call."""

    def __init__(self, prs, runs=None):
        self.prs = {int(p["number"]): p for p in prs}
        self.runs = runs or {}
        self.calls = []

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        self.calls.append((method, url))
        u = urlparse(url)
        path = u.path
        q = parse_qs(u.query)
        base = f"/repos/{REPO}"
        if method != "GET":
            return 405, "{}"
        if path == f"{base}/pulls":
            per = int(q.get("per_page", ["30"])[0])
            page = int(q.get("page", ["1"])[0])
            ordered = [self.prs[k] for k in sorted(self.prs)]
            return 200, json.dumps(ordered[(page - 1) * per: page * per])
        if path.startswith(f"{base}/pulls/"):
            n = int(path.rsplit("/", 1)[1])
            return (200, json.dumps(self.prs[n])) if n in self.prs else (404, "{}")
        if path.endswith("/check-runs"):
            s = path.split("/commits/")[1].split("/")[0]
            n = int(s, 16)
            return 200, json.dumps({"check_runs": self.runs.get(n, green_runs(n))})
        if path.endswith("/status"):
            return 200, json.dumps({"state": "success", "statuses": []})
        return 404, "{}"


def cfg(**kw):
    c = dict(W.DEFAULTS)
    c["enabled"] = True
    c.update(kw)
    return c


def fresh_state():
    shutil.rmtree(_WORK / "state", ignore_errors=True)
    W.take_news()


# ==========================================================================

def t_reads_every_page_with_no_cap():
    fresh_state()
    gh = FakeGitHub([pr(n) for n in range(1, 251)])
    got, err = W.list_open_prs(REPO, fetch=gh, token=TOKEN)
    check("250 open pull requests are all read", len(got) == 250 and not err,
          f"{len(got)} {err}")
    pages = [c for c in gh.calls if "/pulls?" in c[1]]
    check("... across pages of PER_PAGE until a short page",
          len(pages) == 250 // W.PER_PAGE + 1, str(len(pages)))
    gh2 = FakeGitHub([pr(n) for n in range(1, W.PER_PAGE + 1)])
    got2, _ = W.list_open_prs(REPO, fetch=gh2, token=TOKEN)
    check("an exactly full last page asks once more and stops on the empty one",
          len(got2) == W.PER_PAGE
          and len([c for c in gh2.calls if "/pulls?" in c[1]]) == 2)


def t_required_checks_newest_run_and_statuses():
    name = GH.REQUIRED_CHECKS[0]
    runs = [{"id": 1, "name": name, "status": "completed", "conclusion": "failure"},
            {"id": 9, "name": name, "status": "completed", "conclusion": "success"}]
    got = W.required_checks(runs, [])
    check("the newest run of a name decides (a passing re-run replaces a failure)",
          got[name] == "passed")
    check("a required check with no run and no status is missing",
          all(got[n] == "missing" for n in GH.REQUIRED_CHECKS[1:]))
    other = GH.REQUIRED_CHECKS[1]
    got = W.required_checks([], [{"context": other, "state": "success"},
                                 {"context": name, "state": "pending"}])
    check("a commit status counts: success passes, pending runs",
          got[other] == "passed" and got[name] == "running")
    got = W.required_checks(green_runs(1, fail=(name,)), [])
    check("a failed conclusion reads failed", got[name] == "failed")
    skipped = [{"id": 1, "name": name, "status": "completed", "conclusion": "skipped"}]
    check("a skipped check counts as passed",
          W.required_checks(skipped, [])[name] == "passed")
    cancelled = [{"id": 1, "name": name, "status": "completed",
                  "conclusion": "cancelled"}]
    check("a cancelled check is waiting for a fresh run, never a test failure",
          W.required_checks(cancelled, [])[name] == "waiting")


def t_verdict_words_in_order():
    allg = {n: "passed" for n in GH.REQUIRED_CHECKS}
    c = cfg()
    check("all green and clean is ready", W.verdict(pr(1), allg, c)[0] == "ready")
    check("an 'unstable' or 'behind' state is still ready",
          W.verdict(pr(1, mergeable_state="unstable"), allg, c)[0] == "ready"
          and W.verdict(pr(1, mergeable_state="behind"), allg, c)[0] == "ready")
    check("a hold label wins over everything",
          W.verdict(pr(1, labels=[{"name": "Do Not Merge"}], draft=True), allg, c)[0]
          == "held")
    check("a number in the hold list is held",
          W.verdict(pr(7), allg, cfg(hold=["7"]))[0] == "held")
    check("a draft is left alone", W.verdict(pr(1, draft=True), allg, c)[0] == "draft")
    check("... unless drafts are included",
          W.verdict(pr(1, draft=True), allg, cfg(include_drafts=True))[0] == "ready")
    check("a PR into another branch is blocked",
          W.verdict(pr(1, base={"ref": "dev"}), allg, c)[0] == "blocked")
    check("a conflicting branch is conflict",
          W.verdict(pr(1, mergeable_state="dirty"), allg, c)[0] == "conflict")
    one_fail = dict(allg, **{GH.REQUIRED_CHECKS[2]: "failed"})
    w, why = W.verdict(pr(1), one_fail, c)
    check("a failed required check is failing, and names it",
          w == "failing" and GH.REQUIRED_CHECKS[2] in why)
    one_run = dict(allg, **{GH.REQUIRED_CHECKS[3]: "running"})
    check("a running check is running", W.verdict(pr(1), one_run, c)[0] == "running")
    one_missing = dict(allg, **{GH.REQUIRED_CHECKS[3]: "missing"})
    check("a missing check is running (it has not started)",
          W.verdict(pr(1), one_missing, c)[0] == "running")
    one_cancelled = dict(allg, **{GH.REQUIRED_CHECKS[3]: "waiting"})
    word, why = W.verdict(pr(1), one_cancelled, c)
    check("a cancelled check is waiting, not sent for a model fix",
          word == "waiting" and "cancelled" in why, (word, why))
    check("GitHub not done working out mergeability is waiting",
          W.verdict(pr(1, mergeable_state="unknown"), allg, c)[0] == "waiting")
    check("a blocked state (a review rule) is blocked, never ready",
          W.verdict(pr(1, mergeable_state="blocked"), allg, c)[0] == "blocked")


def t_a_cancelled_aggregate_from_its_shards_is_waiting():
    """#2161, 2026-12-17: all four Windows shards were cancelled, so their
    aggregate `backend-windows` run failed while no test failed. That is a
    fresh-run wait, never a model fix on a commit with nothing wrong."""
    name = GH.REQUIRED_CHECKS[3]                 # backend-windows
    shards = [{"id": 100 + i, "name": f"{name}-shard ({i}/4)",
               "status": "completed", "conclusion": "cancelled"}
              for i in range(1, 5)]
    got = W.required_checks(green_runs(1, fail=(name,)) + shards, [])
    check("an aggregate failed only by cancelled shards is waiting",
          got[name] == "waiting", got)
    word, why = W.verdict(pr(1), got, cfg())
    check("... so the verdict waits for a fresh run, not a fix",
          word == "waiting" and name in why, (word, why))

    one_real = [dict(shards[0], conclusion="failure"), shards[1], shards[2], shards[3]]
    got = W.required_checks(green_runs(1, fail=(name,)) + one_real, [])
    check("one really failed shard keeps the aggregate a failure",
          got[name] == "failed", got)
    all_green_shards = [dict(shards[0], conclusion="success"),
                        dict(shards[1], conclusion="success"),
                        dict(shards[2], conclusion="success"),
                        dict(shards[3], conclusion="success")]
    got = W.required_checks(green_runs(1, fail=(name,)) + all_green_shards, [])
    check("an aggregate failure with every shard green is still a failure",
          got[name] == "failed", got)
    newer = [dict(shards[0], id=201, conclusion="success"),
             dict(shards[1], id=202, conclusion="success"),
             dict(shards[2], id=203, conclusion="success"),
             dict(shards[3], id=204, conclusion="success")]
    got = W.required_checks(green_runs(1, fail=(name,)) + shards + newer, [])
    check("... and older cancelled shards do not hide newer green shards",
          got[name] == "failed", got)


def t_off_sends_nothing():
    fresh_state()
    gh = FakeGitHub([pr(1)])
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(enabled=False),
                  merger=lambda *a, **k: {"ok": True},
                  fixer=lambda *a, **k: {})
    check("OFF skips the sweep", out.get("skipped") == "off")
    check("... and never calls GitHub", gh.calls == [])
    check("... and writes no record", not W.status_path().exists())


def t_sweep_merges_ready_only_and_fixes_failing():
    fresh_state()
    fail_name = GH.REQUIRED_CHECKS[0]
    prs = [pr(1), pr(2, draft=True), pr(3, mergeable_state="dirty"),
           pr(4), pr(5, labels=[{"name": "hold"}]), pr(6)]
    gh = FakeGitHub(prs, runs={4: green_runs(4, fail=(fail_name,)),
                               6: green_runs(6, running=(fail_name,))})
    merged, fixed = [], []

    def merger(repo, doc, fetch=None):
        merged.append((doc["number"], doc["head"]["sha"]))
        return {"ok": True}

    def fixer(repo, doc, failing):
        fixed.append((doc["number"], list(failing)))
        return {"answer": "pushed a fix", "notes": []}

    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(), merger=merger,
                  fixer=fixer, now=lambda: 1000.0)
    words = {r["number"]: r["word"] for r in out["rows"]}
    check("only the green, clean PR is merged", merged == [(1, sha(1))], str(merged))
    check("... pinned to the head sha that was read", merged and merged[0][1] == sha(1))
    check("only the failing PR gets a fix, naming the failed check",
          fixed == [(4, [fail_name])], str(fixed))
    check("the words: merged, draft, conflict, fix tried, held, running",
          words == {1: "merged", 2: "draft", 3: "conflict", 4: "fix tried",
                    5: "held", 6: "running"}, str(words))
    check("no merge or other write went through fetch",
          all(m == "GET" for m, _u in gh.calls))
    rec = json.loads(W.status_path().read_text(encoding="utf-8"))
    check("the record is saved with counts and the next look",
          rec["counts"].get("merged") == 1 and rec["running"] is False
          and rec["next_at"] == 1000.0 + 60 * W.DEFAULTS["interval_minutes"])
    check("the record never carries the raw pull request document",
          all("doc" not in r for r in rec["rows"]))
    news = W.take_news()
    check("the merge is news", any("Merged #1" in n for n in news), str(news))


def t_refused_merge_is_blocked_not_merged():
    fresh_state()
    gh = FakeGitHub([pr(1)])
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda *a, **k: {"ok": False, "error": "head moved"},
                  fixer=lambda *a, **k: {})
    row = out["rows"][0]
    check("a refused merge reads blocked with GitHub's reason",
          row["word"] == "blocked" and "head moved" in row["why"])
    check("... and is not news", W.take_news() == [])


def t_fix_tries_per_commit_then_needs_you():
    fresh_state()
    name = GH.REQUIRED_CHECKS[1]
    gh = FakeGitHub([pr(4)], runs={4: green_runs(4, fail=(name,))})
    calls = []
    fixer = lambda repo, doc, failing: calls.append(doc["number"]) or {"answer": "no luck"}
    c = cfg(fix_tries=2)
    for _ in range(3):
        out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
                      merger=lambda *a, **k: {"ok": True}, fixer=fixer)
    check("two tries on one commit, then no more", calls == [4, 4], str(calls))
    check("... and the third look says needs you",
          out["rows"][0]["word"] == "needs you" and "2 times" in out["rows"][0]["why"])
    news = W.take_news()
    check("... and files one needs-you inbox line",
          any("#4 needs you" in n for n in news), str(news))
    gh.prs[4] = pr(4, head={"sha": sha(0xABC)})
    gh.runs[0xABC] = green_runs(0xABC, fail=(name,))
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
            merger=lambda *a, **k: {"ok": True}, fixer=fixer)
    check("a new head commit starts the count again", calls == [4, 4, 4], str(calls))


def t_test_change_becomes_needs_you():
    fresh_state()
    name = GH.REQUIRED_CHECKS[1]
    gh = FakeGitHub([pr(4)], runs={4: green_runs(4, fail=(name,))})
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda *a, **k: {"ok": True},
                  fixer=lambda *a, **k: {"notes": ["wants to change a test that already exists"]})
    row = out["rows"][0]
    check("a fix that needs an existing test changed reads needs you",
          row["word"] == "needs you" and "test that already exists" in row["why"])
    check("... and tells the owner", any("needs you" in n for n in W.take_news()))


def t_a_pushed_fix_is_reported_and_announced():
    """2026-12-17 coding-preset field test: #2041's head moved from
    28d9a3a3 to 1bc3064d while the row still said only "fix tried" with the
    model's opening narration. A moved head is the proof a fix was pushed,
    and the owner should be told that instead of "Let me read..."."""
    fresh_state()
    name = GH.REQUIRED_CHECKS[1]
    gh = FakeGitHub([pr(4)], runs={4: green_runs(4, fail=(name,))})

    def fixer(repo, doc, failing):
        gh.prs[4] = pr(4, head={"sha": sha(0xABC)})
        gh.runs[0xABC] = green_runs(0xABC, fail=(name,))
        return {"answer": "Let me read the failing test first. " * 80
                          + "\n\nI changed the allowlist and pushed commit abc.",
                "tools_ran": ["github_fix_and_push"], "notes": []}

    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda *a, **k: {"ok": True}, fixer=fixer)
    row = out["rows"][0]
    check("a fix whose head moved is recorded as a pushed fix",
          row["word"] == "fix tried" and "Pushed a fix" in row["why"]
          and sha(0xABC)[:8] in row["why"], row["why"])
    check("... and it does not claim the checks passed yet",
          "next look" in row["why"], row["why"])
    news = W.take_news()
    check("... and the push is one inbox news line",
          any("Pushed a fix to #4" in n and sha(0xABC)[:8] in n
              for n in news), str(news))


def t_a_fix_summary_keeps_the_closing_words():
    """The owner saw the model's opening "I need to analyze..." in the
    record. The closing words are the outcome, so keep the tail, bounded."""
    full = "Let me read the failing test first. " * 80 + \
        "\n\nI changed tools/zero-jargon-allow.txt and pushed commit 1bc3064d."
    got = W._outcome_words(full)
    check("the recorded fix summary keeps the closing words, not the opening",
          "pushed commit 1bc3064d" in got and "Let me read" not in got, got)
    check("... and stays bounded to 300 characters", len(got) <= 300, str(len(got)))


def t_a_clean_scratch_at_the_pr_head_can_be_reused_after_a_push():
    """2026-12-17: after the coding model pushed 1bc3064d, the next sweep
    could not prepare #2041 because the scratch folder already existed.
    A clean copy sitting on the PR head is safe to clear and prepare again;
    a dirty copy, or one on another commit, is never touched."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory(prefix="jarvis-pr-scratch-") as folder:
        def git(*args):
            return subprocess.run(["git", "-C", folder, *args],
                                  capture_output=True, text=True, timeout=30)
        git("init", "-q")
        git("config", "user.email", "test@example.invalid")
        git("config", "user.name", "Test")
        (Path(folder) / "a.txt").write_text("one\n", encoding="utf-8")
        git("add", "a.txt")
        git("commit", "-qm", "one")
        head = git("rev-parse", "HEAD").stdout.strip()
        check("a clean copy on the PR head is safe to clear for a new prepare",
              W._scratch_clean_at(folder, head) is True)
        check("... not if the caller has a different PR head",
              W._scratch_clean_at(folder, "f" * 40) is False)
        (Path(folder) / "a.txt").write_text("edited but not committed\n",
                                            encoding="utf-8")
        check("... and never when the copy has uncommitted work",
              W._scratch_clean_at(folder, head) is False)
    # Clearing must not use rmtree: on Windows the read-only .git objects made
    # that fail half-way. Moving the folder aside leaves the old copy intact.
    with tempfile.TemporaryDirectory(prefix="jarvis-pr-scratch-move-") as parent:
        src = Path(parent) / "scratch"
        src.mkdir()
        (src / "read-only.txt").write_text("x", encoding="utf-8")
        check("a clean scratch copy is moved aside, leaving the old copy",
              W._move_clean_scratch_aside(str(src)) is True
              and not src.exists()
              and len(list(Path(parent).glob("scratch-used-*"))) == 1)


def t_a_clean_scratch_at_head_is_reused_by_repointing_its_marker():
    """2026-12-17: three fresh clones stalled or reset after the push. The
    clean copy already at the new head is reused instead: its marker's base
    becomes that head and the old check result is dropped."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="jarvis-pr-reuse-") as folder:
        git_dir = Path(folder) / ".git"
        git_dir.mkdir()
        marker_path = git_dir / "jarvis-fix-pr.json"
        marker_path.write_text(json.dumps({
            "repo": REPO, "number": "2041", "head_ref": "feature/x",
            "head_sha": "a" * 40, "checks": {"head": "b" * 40, "verdict": "pass"},
            "failing_checks": [{"name": "old"}]}), encoding="utf-8")

        class MarkerGH:
            @staticmethod
            def _read_marker(worktree):
                return json.loads((Path(worktree) / ".git" /
                                   "jarvis-fix-pr.json").read_text(encoding="utf-8"))

            @staticmethod
            def _write_marker(worktree, doc):
                (Path(worktree) / ".git" / "jarvis-fix-pr.json").write_text(
                    json.dumps(doc), encoding="utf-8")
                return ""

        new_head = "c" * 40
        check("the clean at-head copy is reused",
              W._reuse_clean_scratch(MarkerGH, REPO, 2041, folder, new_head) is True)
        after = json.loads(marker_path.read_text(encoding="utf-8"))
        check("... with its base moved to the PR's current head",
              after.get("head_sha") == new_head, after)
        check("... and the previous check result no longer carried",
              "checks" not in after and after.get("failing_checks") == [], after)
        check("... but a marker for another pull request is not reused",
              W._reuse_clean_scratch(MarkerGH, REPO, 999, folder, new_head) is False)


def t_new_zero_jargon_findings_are_named_without_the_old_baseline():
    """The 2026-12-17 coding turn thought it had to clean old baseline words
    in jarvis_browser_control.py. Only the PR's own new findings are named."""
    baseline = {
        "findings": [
            {"path": "backend/jarvis_browser_control.py", "term": "config key",
             "string": "bind_tab needs the tab's own id"},
            {"path": "backend/jarvis_chat_log.py", "term": "config key",
             "string": '{"keep_days": 0|30|90|365}'}],
        "bare_refusals": [
            {"file": "backend/jarvis_backup.py", "normalised": "not found"}]}
    current = {
        "findings": [
            {"path": "backend/jarvis_browser_control.py", "term": "config key",
             "string": "bind_tab needs the tab's own id"},
            {"path": "backend/jarvis_chat_log.py", "term": "config key",
             "string": '{"keep_days": 0|30|90|365} or {"undo_minutes": 0|10|60}'},
            {"path": "backend/jarvis_study_notes.py", "term": "config key",
             "string": "chunk_id"}],
        "bare_refusals": [
            {"file": "backend/jarvis_backup.py", "normalised": "not found"},
            {"file": "backend/jarvis_chat_log.py", "line": 4471,
             "normalised": "unavailable"}]}
    lines = W._new_zero_jargon_lines(
        current, baseline, changed_files={"backend/jarvis_chat_log.py"})
    text = "\n".join(lines)
    check("the PR's new bare refusal is named",
          'backend/jarvis_chat_log.py:4471 - bare refusal "unavailable"' in text,
          text)
    check("the PR's new config-key wording is named",
          "undo_minutes" in text, text)
    check("... but the older baseline findings are not",
          "jarvis_browser_control.py" not in text
          and "jarvis_backup.py" not in text, text)
    check("... and a new-looking word in a file this PR did not change is not",
          "jarvis_study_notes.py" not in text, text)


def t_cancelled_checks_are_rerun_once_and_then_left_for_a_person():
    """2026-12-17: mergeable PRs stalled with cancelled CI. With the switch on
    the worker reruns one cancelled check through Atlas's rerun tool; a second
    cancellation is left for a person, never an endless loop."""
    fresh_state()
    gh = FakeGitHub([pr(1, mergeable=True)],
                    runs={1: green_runs(1, cancelled=("frontend",))})
    calls = []

    def rerunner(repo, number, check, *, fetch=None):
        calls.append((number, check))
        return {"ok": True}

    c = cfg(rerun_cancelled=True, rerun_per_sweep=2)
    first = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, rerunner=rerunner,
                    merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    row = first["rows"][0]
    check("a cancelled run is rerun through Atlas's rerun tool",
          calls == [(1, "frontend")], calls)
    check("... and the row says the fresh run is now awaited",
          row["word"] == "running" and "Reran" in row["why"], row)
    news = W.take_news()
    check("... and it files one quiet news line",
          any("Reran" in line for line in news), news)

    second = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, rerunner=rerunner,
                     merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    row2 = second["rows"][0]
    check("a second cancellation is not rerun forever",
          calls == [(1, "frontend")], calls)
    check("... it is left for a person with the reason",
          row2["word"] == "needs you" and "again" in row2["why"], row2)


def t_cancelled_rerun_is_off_by_default_and_capped_per_sweep():
    fresh_state()
    gh = FakeGitHub([pr(1, mergeable=True), pr(2, mergeable=True)],
                    runs={1: green_runs(1, cancelled=("frontend",)),
                          2: green_runs(2, cancelled=("frontend",))})
    calls = []

    def rerunner(repo, number, check, *, fetch=None):
        calls.append(number)
        return {"ok": True}

    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(), rerunner=rerunner,
            merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    check("auto-rerun is off by default", calls == [], calls)

    fresh_state()
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN,
                  cfg=cfg(rerun_cancelled=True, rerun_per_sweep=1),
                  rerunner=rerunner,
                  merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    words = {r["number"]: r["word"] for r in out["rows"]}
    check("the per-sweep cap reruns only one of two cancelled PRs",
          calls == [1] and words == {1: "running", 2: "waiting"}, (calls, words))
    W.take_news()


def t_unknown_mergeability_is_never_rerun():
    """2026-12-18: #2021/#2033 were conflicting but GitHub still said
    mergeable_state "unknown" when the worker read them; auto-rerun then
    started CI on two conflicting PRs. Only an already-mergeable PR may be
    rerun."""
    fresh_state()
    gh = FakeGitHub([pr(3, mergeable=None, mergeable_state="unknown")],
                    runs={3: green_runs(3, cancelled=("frontend",))})
    calls = []

    def rerunner(repo, number, check, *, fetch=None):
        calls.append(number)
        return {"ok": True}

    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN,
                  cfg=cfg(rerun_cancelled=True), rerunner=rerunner,
                  merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    row = out["rows"][0]
    check("an unknown mergeability is never rerun",
          calls == [] and row["word"] == "waiting", (calls, row))


def t_no_token_reads_nothing():
    fresh_state()
    gh = FakeGitHub([pr(1)])
    out = W.sweep(repo=REPO, fetch=gh, token="", cfg=cfg(),
                  merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
    check("with no token the sweep stops and says so",
          out["ok"] is False and "token" in out["error"] and gh.calls == [])


def t_worker_gate():
    notes = []
    tiers = {"github_ci_status": "auto"}
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: tiers.get(a, "ask"))
    here = f"fix {REPO} #4"
    v = gate("github_fix_and_push", {"repo": REPO, "number": 4}, here)
    check("this PR's fix stage runs on the switch's yes",
          v.allowed is True and v.standing_grant is True)
    v = gate(GH.ACTION_FIX_WRITE, {"repo": REPO, "number": 4, "path": "a.py"}, here)
    check("this PR's file write runs", v.allowed is True)
    v = gate("github_fix_and_push", {"repo": REPO, "number": 41}, f"fix {REPO} #41")
    check("another pull request (#41, not #4) is refused", v.allowed is False)
    v = gate("github_fix_and_push", {"repo": "someone/else", "number": 4}, "fix #4")
    check("another repository is refused", v.allowed is False)
    v = gate(GH.ACTION_FIX_WRITE, {"repo": REPO, "number": 4},
             here + "\n" + GH.TEST_CHANGE_WORDS)
    check("a change to an existing test is refused and noted",
          v.allowed is False and notes == ["wants to change a test that already exists"])
    check("a merge is refused", gate("github_merge_pr", {"repo": REPO}, here).allowed is False)
    check("a comment is refused",
          gate("github_comment", {"repo": REPO, "number": 4}, here).allowed is False)
    v = gate("github_ci_status", {"repo": REPO}, here)
    check("a card-free read runs, and is not a standing grant",
          v.allowed is True and v.standing_grant is False)
    check("no merge tool is offered to the fix turn",
          not any("merge" in t for t in W.FIX_TOOLS))


def t_fix_with_model_passes_the_gate():
    seen = {}

    def turn(messages, gate_check):
        seen["prompt"] = messages[0]["content"]
        seen["gate"] = gate_check
        gate_check(GH.ACTION_FIX_WRITE, {"repo": REPO}, f"{REPO} #9 " + GH.TEST_CHANGE_WORDS)
        return {"answer": "stopped", "tools_ran": ["github_pr_read"]}

    out = W.fix_with_model(REPO, pr(9), ["rust"], turn=turn)
    check("the prompt names the repo, the PR and the failing check",
          REPO in seen["prompt"] and "#9" in seen["prompt"] and "rust" in seen["prompt"])
    check("the gate's note comes back with the answer",
          out["notes"] == ["wants to change a test that already exists"]
          and out["answer"] == "stopped")

    def boom(messages, gate_check):
        raise RuntimeError("model gone")
    out = W.fix_with_model(REPO, pr(9), [], turn=boom)
    check("a crashed model turn is a note, not a crash",
          any("RuntimeError" in n for n in out["notes"]))


class V:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


def _reset_switch():
    with W._SWITCH_LOCK:
        W._PENDING.clear()
        W._WITHDRAWN.clear()
        W._LAST.clear()


def t_switch_off_at_once_on_by_one_card():
    _reset_switch()
    real_enabled = W.enabled
    W.enabled = lambda: False
    try:
        applied = []
        apply = lambda on: applied.append(on) or {"ok": True, "enabled": on}
        code, body = W.request_enabled(False, apply=apply, gate=None,
                                       tier_of=lambda a: "ask", spawn=lambda f: None)
        check("OFF writes at once, with no card", code == 200 and applied == [False]
              and body["enabled"] is False)
        spawned = []
        code, body = W.request_enabled(True, apply=apply,
                                       gate=lambda a, d, p: V(True, "ask", "approved"),
                                       tier_of=lambda a: "ask", spawn=spawned.append)
        check("ON raises one card and writes nothing yet",
              code == 202 and body["waiting"] is True and applied == [False]
              and len(spawned) == 1)
        code2, _ = W.request_enabled(True, apply=apply, gate=None,
                                     tier_of=lambda a: "ask", spawn=spawned.append)
        check("a second ON waits on the same card", code2 == 202 and len(spawned) == 1)
        spawned[0]()
        check("an approved card at tier 'ask' writes ON",
              applied == [False, True] and W.switch_state()["waiting"] is False)

        _reset_switch()
        applied.clear()
        spawned.clear()
        W.request_enabled(True, apply=apply, gate=lambda a, d, p: V(True, "auto", "auto"),
                          tier_of=lambda a: "ask", spawn=spawned.append)
        spawned[0]()
        check("an automatic yes (tier not 'ask') never turns it on", applied == [])
        _reset_switch()
        spawned.clear()
        W.request_enabled(True, apply=apply,
                          gate=lambda a, d, p: V(False, "ask", "denied"),
                          tier_of=lambda a: "ask", spawn=spawned.append)
        spawned[0]()
        check("a denied card leaves it off", applied == [])
        _reset_switch()
        code, body = W.request_enabled(True, apply=apply, gate=None,
                                       tier_of=lambda a: "auto", spawn=spawned.append)
        check("a settings file that makes the switch automatic is refused",
              code == 503 and "ask" in body["error"])
        _reset_switch()
        spawned.clear()
        W.request_enabled(True, apply=apply,
                          gate=lambda a, d, p: V(True, "ask", "approved"),
                          tier_of=lambda a: "ask", spawn=spawned.append)
        W.request_enabled(False, apply=apply, gate=None, tier_of=lambda a: "ask",
                          spawn=lambda f: None)
        applied.clear()
        spawned[0]()
        check("OFF while the card waits withdraws it: a late yes writes nothing",
              applied == [])
        code, _ = W.request_enabled("yes", apply=apply)
        check("a non-true/false value is refused", code == 400)
    finally:
        W.enabled = real_enabled
        _reset_switch()


def t_set_enabled_writes_and_reads_back():
    p = _WORK / "jarvis-framework.toml"
    p.write_bytes(b"\xef\xbb\xbf[general]\nname = \"x\"\n\n[pr_worker]\nenabled = false\n"
                  b"interval_minutes = 20\n")
    out = W.set_enabled(True, path=p)
    raw = p.read_bytes()
    check("set_enabled writes true and reads it back", out == {"ok": True, "enabled": True}
          and b"enabled = true" in raw)
    check("... keeping the byte order mark and the other lines",
          raw.startswith(b"\xef\xbb\xbf") and b"interval_minutes = 20" in raw
          and b'name = "x"' in raw)
    q = _WORK / "no-section.toml"
    q.write_text("[general]\nname = \"x\"\n", encoding="utf-8")
    W.set_enabled(True, path=q)
    check("a file with no [pr_worker] section gets one",
          "[pr_worker]" in q.read_text(encoding="utf-8"))
    try:
        W.set_enabled(True, path=_WORK / "missing.toml")
        check("a missing settings file is refused", False)
    except W.SwitchRefused:
        check("a missing settings file is refused", True)


def t_tick():
    fresh_state()
    real_enabled = W.enabled
    try:
        started = []
        W.enabled = lambda: False
        check("OFF: the tick does nothing",
              W.tick(start=lambda: started.append(1)) is None and started == [])
        W.enabled = lambda: True
        W.tick(start=lambda: started.append(1), now=lambda: 5.0)
        check("ON with no record yet: a sweep starts", started == [1])
        W._save({"next_at": 100.0})
        W.tick(start=lambda: started.append(1), now=lambda: 50.0)
        check("ON before the next look is due: nothing starts", started == [1])
        W.tick(start=lambda: started.append(1), now=lambda: 150.0)
        check("ON once it is due: a sweep starts", started == [1, 1])
        for i in range(10):
            W._news(f"Merged #{i}")
        note = W.tick(start=lambda: None, now=lambda: 50.0)
        check("news is filed as one inbox note",
              note and note["level"] == "note" and "Merged #0" in note["message"]
              and "and 2 more" in note["message"])
        check("... and is taken once", W.tick(start=lambda: None, now=lambda: 50.0) is None)
    finally:
        W.enabled = real_enabled


def t_status_words():
    off = W.status_words({"enabled": False})
    check("off says how to turn it on", "off" in off and "turn on" in off)
    on = W.status_words({"enabled": True, "running": True, "now": "Fixing #4 (1 of 2)",
                         "counts": {"merged": 2, "running": 3},
                         "rows": [{"number": 7, "word": "needs you", "why": "a test"}]})
    check("on and working names the step, the counts and what needs the owner",
          "Fixing #4" in on and "2 merged" in on and "#7 needs you" in on)
    merged = W.status_words({
        "enabled": True, "running": False, "finished_at": 1797478381.0,
        "counts": {"waiting": 2}, "merged_total": 2,
        "last_merged": [{"number": 10, "title": "Fix X"},
                        {"number": 11, "title": "Fix Y"}]})
    check("it names what it has merged after the sweep that merged it",
          "merged 2 pull request" in merged and "#10 Fix X" in merged, merged)
    off_after = W.status_words({
        "enabled": False, "merged_total": 1,
        "last_merged": [{"number": 10, "title": "Fix X"}]})
    check("... and being off still says what it merged before",
          "off" in off_after and "merged 1 pull request" in off_after, off_after)
    pushed = W.status_words({
        "enabled": True, "running": False, "finished_at": 1797550688.0,
        "counts": {"fix tried": 1},
        "rows": [{"number": 2041, "word": "fix tried",
                  "why": "Pushed a fix: 28d9a3a3 -> 1bc3064d. "
                         "CI is starting on the new commit."}]})
    check("a pushed fix is named in the status, not only counted",
          "#2041" in pushed and "Pushed a fix" in pushed, pushed)


def t_merged_history_survives_the_next_look():
    """A merged PR is no longer in the open list, so counts.merged is gone by
    the next sweep. The total and latest names must be carried in the record or
    "what did it merge" can only ever answer the look that just ended."""
    fresh_state()
    gh = FakeGitHub([pr(1)])
    first = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                    merger=lambda *a, **k: {"ok": True},
                    fixer=lambda *a, **k: {})
    check("the first look merges #1", first["rows"][0]["word"] == "merged")
    gh.prs.clear()
    second = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                     merger=lambda *a, **k: {"ok": True},
                     fixer=lambda *a, **k: {})
    data = W._load()
    check("the next look has no open PRs", second["rows"] == [])
    check("... but the merge history survived it",
          data.get("merged_total") == 1
          and data.get("last_merged", [{}])[0].get("number") == 1, data)
    text = W.status_words(dict(data, enabled=True))
    check("... and the chat words still name what was merged",
          "merged 1 pull request" in text and "#1 PR 1" in text, text)
    W.take_news()


def t_status_phrase_is_wired_to_the_worker_record():
    """The merged PR promised 'what is the pull request worker doing?' but no
    chat lane called it (measured 2026-12-16: the model said it did not know
    which PR was meant). This drives the real matcher and answerer."""
    import jarvis_quick as Q
    for phrase in ("what is the pull request worker doing?",
                   "what has the pull request worker merged?",
                   "pull request worker status",
                   "what does the pull request worker need from me?",
                   "how many pull requests has the pull request worker merged?"):
        intent = Q.match(phrase)
        check(f"{phrase!r} reaches the PR worker status lane",
              intent is not None and intent.name == "pr_worker_status",
              str(intent))
    about = Q.match("what does the pull request worker do?")
    check("the 'what does it do' question is the about shape",
          about is not None and about.name == "pr_worker_status"
          and about.f.get("shape") == "about", str(about))
    switch = Q.match("turn on the pull request worker")
    check("the turn-on phrase keeps its settings lane",
          switch is not None and switch.name == "settings_bool", str(switch))
    state = Q.match("is the pull request worker on?")
    check("... and the is-it-on question keeps its setting-state lane",
          state is not None and state.name == "feature_state_setting", str(state))
    for phrase, on in (("turn the pull request worker off", False),
                       ("stop the pull request worker", False),
                       ("start the pull request worker", True)):
        flip = Q.match(phrase)
        check(f"{phrase!r} reaches the worker's own settings lane",
              flip is not None and flip.name == "settings_bool"
              and flip.f.get("key") == "pr_worker"
              and flip.f.get("on") is on, str(flip))
    target = Q.match("what did the pull request worker do with #2041?")
    check("a question naming one PR is not answered with worker-wide status",
          target is None or target.name != "pr_worker_status", str(target))

    real = W.status
    try:
        W.status = lambda: {
            "enabled": True, "running": False, "finished_at": 1797478381.0,
            "counts": {"waiting": 8, "failing": 1},
            "merged_total": 2,
            "last_merged": [{"number": 2010, "title": "Fix the tray icon"}],
            "rows": [{"number": 7, "word": "needs you", "why": "a test"}]}
        out = Q.answer_turn({"messages": [{
            "role": "user", "content": "what is the pull request worker doing?",
            "provenance": "typed"}]})
        reply = getattr(out, "reply", "") or ""
        check("the real answer is the record, with merged names and needs-you",
              "merged 2 pull request" in reply and "#2010" in reply
              and "#7 needs you" in reply and "8 waiting" in reply, reply)
        out = Q.answer_turn({"messages": [{
            "role": "user", "content": "what does the pull request worker do?",
            "provenance": "typed"}]})
        reply = getattr(out, "reply", "") or ""
        check("the about answer explains the worker and still reads its record",
              "every open pull request" in reply and "merged 2 pull request" in reply,
              reply)
    finally:
        W.status = real


def t_undo_merge_question_gets_a_truthful_no_not_the_model():
    """2026-12-17, the owner's question. A merge cannot be undone by Atlas and
    no undo tool exists; the chat answer must say so in fixed words, for a
    question or a command, and must never promise a revert action."""
    import jarvis_quick as Q
    for phrase in ("can you undo a merge?",
                   "undo the last merge",
                   "can atlas undo pr merges?",
                   "revert that merge",
                   "how do I undo a merge?",
                   "can you undo the last pull request merge?"):
        intent = Q.match(phrase)
        check(f"{phrase!r} reaches the undo-merge answer",
              intent is not None and intent.name == "github_self"
              and intent.f.get("shape") == "undo_merge", str(intent))
    out = Q.answer_turn({"messages": [{
        "role": "user", "content": "can you undo a merge?",
        "provenance": "typed"}]})
    reply = getattr(out, "reply", "") or ""
    check("the undo answer says a merge cannot be undone by Atlas",
          "cannot be undone" in reply and "no undo-merge tool" in reply, reply)
    check("... and names what chat CAN do instead of inventing a revert",
          "turn the pull request worker on or off" in reply
          and "what it merged" in reply, reply)


# ==========================================================================

def main() -> int:
    tests = [(n, f) for n, f in list(globals().items())
             if n.startswith("t_") and callable(f)]
    for name, fn in tests:
        print(f"--- {name} ---")
        try:
            fn()
        except Exception as exc:                    # pragma: no cover
            traceback.print_exc()
            check(f"{name} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    print(f"      ({len(tests)} t_ function(s) were found by name and run)")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    shutil.rmtree(_WORK, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
