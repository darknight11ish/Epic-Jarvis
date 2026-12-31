"""test_pr_worker.py - the pull request worker (jarvis_pr_worker.py).

No pytest, no network, no `gh`, no model. A fake `fetch` answers the GitHub
reads from a table, the merge and the fix are injected, and the status file
lives in a scratch folder.

WHAT IS PROVEN HERE:
  * every open pull request is read, page after page, with no cap (250 PRs);
  * the verdict words, in their order: held, draft, blocked, conflict,
    failing, running, stalled, ready, waiting;
  * a commit with ZERO check runs is `stalled`, not `running`: it is never
    merged, fixed or auto-rerun, its reason is truthful, it is announced once
    after the stall threshold, and a later unchanged sweep does not repeat it;
  * the priority list (`[pr_worker] priority`, `set_priority`): ready merges
    always go first, then the listed failing PRs in list order, then the rest
    by number; the plan is saved for chat;
  * the fast watch: after a full sweep leaves rows `running`/`stalled`, a
    light look at ONLY those PRs runs every `watch_seconds`, merges a
    finished one, skips one still running (recording why) without blocking
    the others, drops one no longer open, and runs the full sweep when due;
  * waiting news: starts watching a run, overruns the threshold and "no
    mergeable work" are each announced once and not repeated every sweep;
    the record carries waiting_on / doing / watch / skipped;
  * status words say what Atlas is waiting on and doing meanwhile;
  * the newest check run of a name decides, and a commit status counts too;
  * only a "ready" pull request is merged, pinned to the head it was read at;
  * a failing pull request gets at most `fix_tries` fix tries per head
    commit, then "needs you"; a new commit starts the count again;
  * a HUNG fix (2026-12-18 live defect #2193) is bounded by
    `fix_timeout_minutes`: the light watch keeps checking running rows and
    merges a ready one WHILE the model sits on the fix; at the timeout the row
    says "fix timed out" (one try, then "needs you" at fix_tries), the run lock
    is released and the next sweep continues; a fix turn past its deadline
    sees its gate refuse every push; a fix left by a crash counts as one try;
    a fixer that raises is a failed try, not a crash;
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
import threading
import time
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


OWNER = "owner-login"


def pr(n, **kw):
    doc = {"number": n, "title": f"PR {n}", "draft": False, "labels": [],
           "base": {"ref": "main", "repo": {"full_name": REPO}},
           "head": {"sha": sha(n), "repo": {"full_name": REPO}},
           "user": {"login": OWNER}, "mergeable_state": "clean"}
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
        if path == "/user":
            return 200, json.dumps({"login": OWNER})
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
    skipped = {s["number"]: s for s in rec.get("skipped") or []}
    check("... the running row is recorded as skipped, with its reason",
          skipped.get(6, {}).get("word") == "running"
          and fail_name in skipped.get(6, {}).get("why", ""), rec.get("skipped"))
    check("... and the record says what Atlas is waiting on and doing meanwhile",
          rec["waiting_on"][0]["number"] == 6
          and rec["waiting_on"][0]["checks"] == [fail_name]
          and rec["waiting_summary"] == f"{fail_name} for #6"
          and "watching 1 running" in rec["doing"]
          and rec["watch"]["numbers"] == [6],
          (rec.get("waiting_on"), rec.get("doing"), rec.get("watch")))
    news = W.take_news()
    check("the merge is news", any("Merged #1" in n for n in news), str(news))
    check("... and so is what it started waiting on",
          any("Watching #6" in n and fail_name in n for n in news), str(news))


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
    gh.prs[4] = pr(4, head={"sha": sha(0xABC), "repo": {"full_name": REPO}})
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
        gh.prs[4] = pr(4, head={"sha": sha(0xABC), "repo": {"full_name": REPO}})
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
    check("the cap records what it skipped and why",
          any(s["number"] == 2 and "per-sweep rerun limit" in s["why"]
              for s in out["skipped"]), out.get("skipped"))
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


def _fix_call_args(args):
    """The real gate prompt `jarvis_agent._gate_prompt` builds for a fix call."""
    return ("tool github_fix_and_push "
            + json.dumps(args, ensure_ascii=False))


def _fix_call(stage, *, repo=REPO, number=4, **extra):
    args = {"stage": stage, "repo": repo, "number": number}
    args.update(extra)
    return _fix_call_args(args)


def t_worker_gate():
    notes = []
    tiers = {"github_ci_status": "auto"}
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: tiers.get(a, "ask"))
    v = gate("github_fix_and_push", {"text": "own prepare"}, _fix_call("prepare"))
    check("this PR's prepare stage runs on the switch's yes",
          v.allowed is True and v.standing_grant is True)
    v = gate("github_fix_and_push", {"text": "own conflict"}, _fix_call("conflict"))
    check("this PR's conflict stage runs", v.allowed is True)
    v = gate("github_fix_and_push", {"text": "own read"},
             _fix_call("read", path="backend/example.py"))
    check("this PR's card-free read stage runs", v.allowed is True)
    v = gate("github_fix_and_push", {"text": "own search"},
             _fix_call("search", query="needle"))
    check("this PR's card-free search stage runs", v.allowed is True)
    v = gate(GH.ACTION_FIX_WRITE, {"text": "own write"},
             _fix_call("write", path="backend/example.py", content="safe",
                       message="one line"))
    check("this PR's file write runs", v.allowed is True)
    v = gate(GH.ACTION_FIX_WRITE, {"text": "own edit"},
             _fix_call("edit", worktree="C:/scratch/copy",
                       path="backend/example.py",
                       edits=[{"old_text": "a", "new_text": "b"}],
                       message="one line"))
    check("this PR's surgical edit runs", v.allowed is True)
    v = gate("github_fix_and_push", {"text": "own check"},
             _fix_call("check", worktree="C:/scratch/copy",
                       tests=["backend/test_pr_worker.py"]))
    check("this PR's check stage runs", v.allowed is True)
    v = gate("github_fix_and_push", {"text": "own push"},
             _fix_call("push", worktree="C:/scratch/copy"))
    check("this PR's push stage runs", v.allowed is True)
    v = gate("github_fix_and_push", {"text": f"fix {REPO} #4"},
             _fix_call("prepare", number=41))
    check("another pull request (#41, not #4) is refused", v.allowed is False)
    v = gate("github_fix_and_push", {"text": "fix #4"},
             _fix_call("prepare", repo="someone/else"))
    check("another repository is refused", v.allowed is False)
    v = gate(GH.ACTION_FIX_WRITE,
             {"text": GH.TEST_CHANGE_WORDS + "\nFile: backend/test_pr_worker.py"},
             _fix_call("edit", path="backend/test_pr_worker.py",
                       edits=[{"old_text": "a", "new_text": "b"}],
                       message="change the existing test"))
    check("a change to an existing test is refused and noted",
          v.allowed is False and notes == ["wants to change a test that already exists"])
    check("a merge is refused",
          gate("github_merge_pr", {"repo": REPO}, "fix this PR").allowed is False)
    check("a comment is refused",
          gate("github_comment", {"repo": REPO, "number": 4},
               "fix this PR").allowed is False)
    v = gate("github_ci_status", {"repo": REPO}, "fix REPO #4")
    check("a card-free read runs, and is not a standing grant",
          v.allowed is True and v.standing_grant is False)
    check("no merge tool is offered to the fix turn",
          not any("merge" in t for t in W.FIX_TOOLS))


def t_worker_gate_decoy_fields_cannot_redirect_the_target():
    """A decoy in an optional field must not turn another PR/repo into this
    one. Every decoy below is in a field the stage really uses, so only the
    parsed-target check (not the field allow-list) can refuse it."""
    notes = []
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: "ask")
    own = f"{REPO} #4"
    cases = [
        ("message", GH.ACTION_FIX_WRITE, "write",
         {"path": "backend/example.py", "content": "safe", "message": own}),
        ("content", GH.ACTION_FIX_WRITE, "write",
         {"path": "backend/example.py", "content": own, "message": "safe"}),
        ("path", "github_fix_and_push", "read",
         {"worktree": "C:/scratch/copy", "path": own}),
        ("query", "github_fix_and_push", "search",
         {"worktree": "C:/scratch/copy", "query": own}),
        ("tests", "github_fix_and_push", "check",
         {"worktree": "C:/scratch/copy", "tests": [own]}),
        ("edits", GH.ACTION_FIX_WRITE, "edit",
         {"worktree": "C:/scratch/copy", "path": "backend/example.py",
          "edits": [{"old_text": own, "new_text": "safe"}], "message": "safe"}),
        ("worktree", "github_fix_and_push", "push", {"worktree": own}),
    ]
    for field, action, stage, extra in cases:
        args = {"stage": stage, "repo": "other/repo", "number": 7}
        args.update(extra)
        v = gate(action, {"text": "The worker's own card: " + own},
                 _fix_call_args(args))
        check(f"a decoy in {field} cannot redirect the {stage} target",
              v.allowed is False, (v.allowed, getattr(v, "reason", "")))

    # A fake tool line inside a field a write legitimately carries.
    fake = _fix_call("write", path="backend/example.py", content="safe",
                     message="safe")
    v = gate(GH.ACTION_FIX_WRITE, {"text": "own write"},
             _fix_call("write", repo="other/repo", number=7,
                       path="backend/example.py", content="safe",
                       message=fake))
    check("a fake tool line in the commit message is not the parsed call",
          v.allowed is False)

    # A fake call in a cover line before the real one cannot win.
    v = gate("github_fix_and_push", {"text": "prefix decoy"},
             _fix_call("prepare") + "\n\n"
             + _fix_call("prepare", repo="other/repo", number=7))
    check("a fake prefix call cannot override the real final call",
          v.allowed is False)

    # The real final line is still read when the prefix names another PR.
    v = gate("github_fix_and_push", {"text": "own prepare"},
             _fix_call("prepare", repo="other/repo", number=7) + "\n\n"
             + _fix_call("prepare"))
    check("the real final call is read when a prefix names another PR",
          v.allowed is True)

    # The target is parsed, not found as text: prose in a legitimate field is
    # allowed to mention another repository.
    v = gate(GH.ACTION_FIX_WRITE, {"text": "own write"},
             _fix_call("write", path="backend/example.py",
                       content="This came from other/repo #7.",
                       message="see other/repo #7"))
    check("a legitimate write may mention another repository in its text",
          v.allowed is True)


def t_worker_gate_other_targets_and_unparseable_calls():
    notes = []
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: "ask")
    raw_cases = [
        ("another repository",
         {"stage": "prepare", "repo": "someone/else", "number": 4}),
        ("another pull request",
         {"stage": "prepare", "repo": REPO, "number": 41}),
        ("a missing repository", {"stage": "prepare", "number": 4}),
        ("a missing pull request number", {"stage": "prepare", "repo": REPO}),
        ("neither repository nor number", {"stage": "prepare"}),
        ("a non-text repository",
         {"stage": "prepare", "repo": [REPO], "number": 4}),
        ("a boolean number", {"stage": "prepare", "repo": REPO, "number": True}),
        ("a fractional number",
         {"stage": "prepare", "repo": REPO, "number": "4.0"}),
        ("a non-numeric number",
         {"stage": "prepare", "repo": REPO, "number": "four"}),
        ("a zero number", {"stage": "prepare", "repo": REPO, "number": 0}),
    ]
    for label, args in raw_cases:
        v = gate("github_fix_and_push", {"text": f"{REPO} #4"},
                 _fix_call_args(args))
        check(f"refused: {label}", v.allowed is False,
              (v.allowed, getattr(v, "reason", "")))
    v = gate("github_fix_and_push", {"text": "own"},
             _fix_call("prepare", repo="  DARKNIGHT11ISH/epic-jarvis  ",
                       number=" #4 "))
    check("repository case/spaces and number spelling are normalized",
          v.allowed is True)

    v = gate("github_fix_and_push",
             {"stage": "prepare", "repo": REPO, "number": 4}, "")
    check("a mapping of the actual arguments is gated on its target",
          v.allowed is True)
    v = gate("github_fix_and_push", {"text": f"{REPO} #4"}, "")
    check("a card that merely mentions the target is not enough",
          v.allowed is False)
    v = gate("github_fix_and_push", None, _fix_call("prepare"))
    check("no detail is safe and still parses the prompt", v.allowed is True)
    v = gate("github_fix_and_push", f"{REPO} #4", _fix_call("prepare"))
    check("a non-dict detail is safe and still parses the prompt",
          v.allowed is True)
    v = gate("github_fix_and_push", {"text": ""},
             {"stage": "prepare", "repo": REPO, "number": 4})
    check("a dict prompt is handled safely", v.allowed is True)
    v = gate("github_fix_and_push",
             {"stage": "prepare", "repo": REPO, "number": 4},
             _fix_call("prepare", repo="other/repo", number=7))
    check("the prompt and a mapping must agree on the target",
          v.allowed is False)
    v = gate("github_fix_and_push",
             {"stage": "prepare", "repo": "other/repo", "number": 7},
             _fix_call("prepare"))
    check("... in either direction", v.allowed is False)

    bad_prompts = [
        ("free text that names the PR", {"text": f"{REPO} #4"},
         f"fix {REPO} #4"),
        ("a prompt for another tool", {"text": ""},
         "tool github_merge_pr " + json.dumps({"repo": REPO, "number": 4})),
        ("malformed JSON", {"text": ""},
         'tool github_fix_and_push {"stage": "prepare", "repo": '),
        ("JSON that is not an object", {"text": ""},
         'tool github_fix_and_push ["prepare"]'),
        ("trailing text after the call", {"text": ""},
         _fix_call("prepare") + " extra"),
    ]
    for label, detail, prompt in bad_prompts:
        v = gate("github_fix_and_push", detail, prompt)
        check(f"refused when the target cannot be parsed: {label}",
              v.allowed is False)
    v = gate("github_fix_and_push",
             {"stage": "prepare", "repo": REPO, "number": 4},
             'tool github_fix_and_push {"stage": "prepare", "repo": ')
    check("a malformed tool line never falls back to a mapping",
          v.allowed is False)
    bad = W.worker_gate("", 4, [], tier_of=lambda a: "ask")
    v = bad("github_fix_and_push", {"text": "x"}, _fix_call("prepare"))
    check("an unreadable worker repository refuses every stage",
          v.allowed is False)
    bad = W.worker_gate(REPO, "not-a-number", [], tier_of=lambda a: "ask")
    v = bad("github_fix_and_push", {"text": "x"}, _fix_call("prepare"))
    check("an unreadable worker PR number refuses every stage",
          v.allowed is False)


def t_worker_gate_rejects_fields_the_stage_does_not_use():
    """With the target correct, an extra field the stage's real schema does
    not use is still refused (the allow-list is the second lock)."""
    notes = []
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: "ask")
    own = f"{REPO} #4"
    cases = [
        ("prepare", "github_fix_and_push", {"message": own}),
        ("prepare", "github_fix_and_push", {"worktree": "C:/scratch/copy"}),
        ("conflict", "github_fix_and_push", {"path": "backend/example.py"}),
        ("read", "github_fix_and_push",
         {"worktree": "C:/scratch/copy", "path": "backend/example.py",
          "query": "needle"}),
        ("search", "github_fix_and_push",
         {"worktree": "C:/scratch/copy", "query": "needle", "content": "x"}),
        ("write", GH.ACTION_FIX_WRITE,
         {"path": "backend/example.py", "content": "safe", "message": "ok",
          "tests": ["backend/test_pr_worker.py"]}),
        ("edit", GH.ACTION_FIX_WRITE,
         {"path": "backend/example.py",
          "edits": [{"old_text": "a", "new_text": "b"}], "message": "ok",
          "query": own}),
        ("check", "github_fix_and_push",
         {"worktree": "C:/scratch/copy",
          "tests": ["backend/test_pr_worker.py"], "path": "backend/example.py"}),
        ("push", "github_fix_and_push",
         {"worktree": "C:/scratch/copy", "message": own}),
        ("write", GH.ACTION_FIX_WRITE,
         {"path": "backend/example.py", "content": "safe", "message": "ok",
          "delete": True}),
    ]
    for stage, action, extra in cases:
        v = gate(action, {"text": "own stage"}, _fix_call(stage, **extra))
        check(f"the {stage} stage refuses extra field(s): "
              + ", ".join(sorted(extra)),
              v.allowed is False, (v.allowed, getattr(v, "reason", "")))
    # A local model can fill unused schema fields with null or an empty value.
    # Those are not decoys and must not lose a legitimate turn; a populated
    # unused field is still refused by the cases above.
    v = gate(GH.ACTION_FIX_WRITE, {"text": "own write"},
             _fix_call("write", path="backend/example.py", content="safe",
                       message="one line", query=None, tests=[], reason="",
                       note={}))
    check("empty or null unused optional fields still allow an own-PR write",
          v.allowed is True, (v.allowed, getattr(v, "reason", "")))
    v = gate("github_fix_and_push", {"text": "own read"},
             _fix_call("read", path="backend/example.py", query="needle"))
    check("... while a populated unused field is still refused",
          v.allowed is False, (v.allowed, getattr(v, "reason", "")))
    v = gate("github_fix_and_push", {"text": "own"}, _fix_call("not-a-stage"))
    check("an unknown stage is refused", v.allowed is False)


def t_fix_with_model_passes_the_gate():
    seen = {}

    def turn(messages, gate_check):
        seen["prompt"] = messages[0]["content"]
        seen["gate"] = gate_check
        gate_check(GH.ACTION_FIX_WRITE,
                   {"text": GH.TEST_CHANGE_WORDS + "\nFile: backend/test_pr_worker.py"},
                   _fix_call("edit", number=9, path="backend/test_pr_worker.py",
                             edits=[{"old_text": "a", "new_text": "b"}],
                             message="change the existing test"))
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


def t_only_your_own_pull_requests():
    """A stranger's pull request is never merged, rerun or fixed (audit S1)."""
    fork = {"sha": sha(1), "repo": {"full_name": "total-stranger/Epic-Jarvis"}}
    stranger = pr(1, head=fork, user={"login": "total-stranger"})
    other = pr(2, user={"login": "someone-with-write"})
    gone = pr(3, head={"sha": sha(3)})
    green = {"mergeable_state": "clean"}
    for doc, why in ((stranger, "a fork"), (other, "another account"),
                     (gone, "a deleted copy"), (dict(pr(4), base={"ref": "main"}),
                                                "no repository named")):
        word = W.verdict(doc, {"rust": "passed"}, {"owner_login": OWNER})[0]
        check(f"{why} is blocked, not ready", word == "blocked", word)
    check("an unreadable account name blocks everything",
          W.verdict(pr(5), {"rust": "passed"}, {"owner_login": ""})[0] == "blocked")
    check("your own pull request is still ready",
          W.verdict(pr(6), {"rust": "passed"}, {"owner_login": OWNER})[0] == "ready")
    fresh_state()
    gh = FakeGitHub([stranger, other, pr(7)])
    merged = []
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda repo, doc, fetch=None: merged.append(doc["number"])
            or {"ok": True}, fixer=lambda *a, **k: {}, now=lambda: 1.0)
    check("a sweep merges only your own", merged == [7], merged)
    out = W.merge(REPO, stranger, fetch=gh)
    check("the merge itself refuses a stranger's pull request",
          out.get("ok") is False and out.get("error") == W.NOT_YOURS, out)


def t_lockdown_stops_the_worker():
    fresh_state()
    real = W._lockdown_on
    W._lockdown_on = lambda: True
    try:
        gh = FakeGitHub([pr(1), pr(2)], runs={2: green_runs(2, fail=("rust",))})
        merged, fixed = [], []
        W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                merger=lambda repo, doc, fetch=None: merged.append(doc["number"])
                or {"ok": True},
                fixer=lambda *a, **k: fixed.append(1) or {}, now=lambda: 1.0)
        check("Lockdown: nothing merged or fixed", not merged and not fixed,
              (merged, fixed))
        check("Lockdown: the merge itself refuses",
              W.merge(REPO, pr(1), fetch=gh).get("ok") is False)
        gate = W.worker_gate(REPO, 1, [], tier_of=lambda a: "ask")
        v = gate("github_fix_and_push", {"text": "own prepare"},
                 _fix_call("prepare", number=1))
        check("Lockdown: the worker's gate refuses even its own PR's fix",
              v.allowed is False and "Lockdown" in v.reason, (v.allowed, v.reason))
    finally:
        W._lockdown_on = real


def t_worker_checks_only_in_the_locked_box():
    import jarvis_code_box as BOX
    notes = []
    gate = W.worker_gate(REPO, 4, notes, tier_of=lambda a: "ask")
    here = f"fix {REPO} #4"
    check_args = _fix_call("check", worktree="C:/scratch/copy")
    card = "\n".join([here, GH.FIX_CHECK_TOUCHES, "The locked box is not ready, so these "
                      "checks run with your own Windows permissions."])
    check("checks outside the box are refused",
          gate("github_fix_and_push", {"text": card}, check_args).allowed is False)
    check("... and noted for the owner", bool(notes))
    card = "\n".join([here, GH.FIX_CHECK_TOUCHES, BOX.TEST_BOXED_LINE])
    check("checks inside the box run, for this PR's own target",
          gate("github_fix_and_push", {"text": card}, check_args).allowed is True)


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
              note and note["level"] == "note" and note["message"].startswith("Pull requests: ")
              and len(note["message"]) <= 100
              and len(note["detail"]) == 10 and "Merged #0" in note["detail"][0])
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
#   2026-12-18: queue operations - stalled state, priority, fast watch, news
# ==========================================================================

def t_zero_check_runs_is_stalled_not_running():
    """The 2026-12-18 live trial: #2162/#2165/#2166 were mergeable with ZERO
    check runs; the verdict said `running` because every required check was
    `missing`. That is a stall, and it must not be called running, merged,
    fixed or auto-rerun."""
    all_missing = {n: "missing" for n in GH.REQUIRED_CHECKS}
    word, why = W.verdict(pr(2162, mergeable=True), all_missing, cfg(), runs_count=0)
    check("zero check runs is stalled, not running",
          word == "stalled" and "zero check runs" in why and "not running" in why,
          (word, why))
    mixed = dict(all_missing, **{GH.REQUIRED_CHECKS[0]: "passed"})
    check("some passed and the rest missing stays running",
          W.verdict(pr(1), mixed, cfg(), runs_count=1)[0] == "running")
    in_progress = dict(all_missing, **{GH.REQUIRED_CHECKS[0]: "running"})
    check("a run actually in progress is running",
          W.verdict(pr(1), in_progress, cfg(), runs_count=1)[0] == "running")
    check("... and so is a running check mixed with missing and passed ones",
          W.verdict(pr(1), dict(all_missing, **{
              GH.REQUIRED_CHECKS[0]: "running",
              GH.REQUIRED_CHECKS[1]: "passed"}), cfg(), runs_count=2)[0] == "running")

    fresh_state()
    c = cfg(stall_minutes=5, rerun_cancelled=True, rerun_tries=2,
            watch_overrun_minutes=30)
    gh = FakeGitHub([pr(2162, mergeable=True, mergeable_state="clean")],
                    runs={2162: []})
    calls = []
    acts = dict(
        merger=lambda *a, **k: calls.append("merge") or {"ok": True},
        fixer=lambda *a, **k: calls.append("fix") or {},
        rerunner=lambda *a, **k: calls.append("rerun") or {"ok": True})
    first = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, now=lambda: 1000.0, **acts)
    row = first["rows"][0]
    check("a mergeable PR with zero check runs is stalled in the sweep",
          row["word"] == "stalled" and "zero check runs" in row["why"], row)
    check("... it is never merged, fixed or auto-rerun", calls == [], calls)
    first_news = W.take_news()
    check("... its stall is not announced before the threshold",
          not any("mergeable but stalled" in n for n in first_news), first_news)
    check("... the waiting state names all seven missing checks",
          first["waiting_on"] and first["waiting_on"][0]["checks"] == list(GH.REQUIRED_CHECKS)
          and first["waiting_on"][0]["minutes"] == 0, first["waiting_on"])
    check("... and the watch state names the stalled row",
          first["watch"]["numbers"] == [2162], first["watch"])

    second = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, now=lambda: 1301.0, **acts)
    second_news = W.take_news()
    check("after the stall threshold the stall is announced once",
          second["rows"][0]["word"] == "stalled"
          and any("#2162" in n and "mergeable but stalled" in n and "5 min" in n
                  for n in second_news), second_news)
    check("... with the truthful zero-check-runs reason",
          any("zero check runs" in n for n in second_news), second_news)
    check("... and the state records five minutes waited",
          second["rows"][0]["waited_seconds"] >= 300
          and second["waiting_on"][0]["minutes"] >= 5, second["waiting_on"])
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
            now=lambda: 1900.0, **acts)
    third_news = W.take_news()
    check("... and a later unchanged sweep does not repeat the stall news",
          not any("mergeable but stalled" in n for n in third_news), third_news)
    check("... nor retry it", calls == [], calls)


def t_priority_puts_ready_merges_first_then_failing_prs_in_list_order():
    fresh_state()
    fail = GH.REQUIRED_CHECKS[0]
    gh = FakeGitHub([pr(5), pr(7), pr(9), pr(30), pr(31)],
                    runs={5: green_runs(5, fail=(fail,)),
                          7: green_runs(7, fail=(fail,)),
                          9: green_runs(9, fail=(fail,))})
    actions = []

    def merger(repo, doc, fetch=None):
        actions.append(("merge", doc["number"]))
        return {"ok": True}

    def fixer(repo, doc, failing):
        actions.append(("fix", doc["number"]))
        return {"answer": "tried", "notes": []}

    c = cfg(priority=["9", "5"])
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, merger=merger,
                  fixer=fixer, now=lambda: 1000.0)
    check("ready merges are always first, even when not in the priority list",
          actions[:2] == [("merge", 30), ("merge", 31)], actions)
    check("higher-priority failing PRs are fixed first, in list order, then the rest",
          actions[2:] == [("fix", 9), ("fix", 5), ("fix", 7)], actions)
    rows = {r["number"]: r for r in out["rows"]}
    check("... and each row records its priority position",
          rows[9]["priority"] == 1 and rows[5]["priority"] == 2
          and rows[7]["priority"] is None,
          {k: v.get("priority") for k, v in rows.items()})
    check("the queue plan lists that same order",
          [(q["number"], q["action"]) for q in out["queue"]]
          == [(30, "merge"), (31, "merge"), (9, "fix"), (5, "fix"), (7, "fix")],
          out["queue"])
    rec = W._load()
    check("... and it is saved for chat",
          rec.get("priority") == ["9", "5"] and rec.get("queue", [{}])[0].get("number") == 30,
          (rec.get("priority"), rec.get("queue")))
    ordered = W.prioritise([
        {"number": 5, "word": "failing"}, {"number": 30, "word": "ready"},
        {"number": 9, "word": "failing"}], c)
    check("prioritise() puts ready first then the priority list",
          [r["number"] for r in ordered] == [30, 9, 5], ordered)


def t_set_priority_writes_and_reads_back():
    p = _WORK / "priority.toml"
    p.write_bytes(b"\xef\xbb\xbf[general]\nname = \"x\"\n\n[pr_worker]\n"
                  b"enabled = false\npriority = [1]\n")
    out = W.set_priority([2165, "#2162", "2165", "nope", 0], path=p)
    raw = p.read_bytes()
    text = raw.decode("utf-8-sig")
    check("set_priority writes the list in the order given, ignoring bad entries",
          out == {"ok": True, "priority": ["2165", "2162"]}
          and "priority = [2165, 2162]" in text, (out, text))
    check("... keeping the byte order mark and the other settings",
          raw.startswith(b"\xef\xbb\xbf") and "enabled = false" in text
          and 'name = "x"' in text)
    import tomllib
    doc = tomllib.loads(text)
    check("... and it reads back as saved",
          doc["pr_worker"]["priority"] == [2165, 2162], doc)
    out2 = W.set_priority("2162, 2165", path=p)
    check("a string of numbers sets the order too",
          out2["priority"] == ["2162", "2165"]
          and "priority = [2162, 2165]" in p.read_text(encoding="utf-8-sig"))
    out3 = W.set_priority([], path=p)
    check("an empty list clears the priority order",
          out3["priority"] == [] and "priority = []" in p.read_text(encoding="utf-8-sig"))
    q = _WORK / "priority-nosection.toml"
    q.write_text("[general]\nname = \"x\"\n", encoding="utf-8")
    W.set_priority([7], path=q)
    check("a file with no [pr_worker] section gets one with the list",
          "[pr_worker]" in q.read_text(encoding="utf-8")
          and "priority = [7]" in q.read_text(encoding="utf-8"))
    m = _WORK / "priority-multiline.toml"
    m.write_text("[pr_worker]\nenabled = false\npriority = [\n  1,\n  2,\n]\n"
                 "fix_tries = 2\n", encoding="utf-8")
    W.set_priority([9, 8], path=m)
    mtext = m.read_text(encoding="utf-8")
    check("an existing multi-line priority array is replaced, not left broken",
          "priority = [9, 8]" in mtext and "fix_tries = 2" in mtext
          and "  1," not in mtext, mtext)
    check("... and the file still parses as TOML",
          tomllib.loads(mtext)["pr_worker"]["priority"] == [9, 8])
    try:
        W.set_priority([1], path=_WORK / "missing.toml")
        check("a missing settings file is refused", False)
    except W.SwitchRefused:
        check("a missing settings file is refused", True)
    real_fw = W._fw
    try:
        class FakeFW:
            @staticmethod
            def load_framework():
                return {"pr_worker": {"enabled": True,
                                      "priority": [2162, "#2165", "bad"]}}
        W._fw = lambda: FakeFW
        c = W.config()
        check("config() reads the priority list in order, ignoring non-numbers",
              c["priority"] == ["2162", "2165"]
              and W.priority_list(c) == ["2162", "2165"], c.get("priority"))
        check("... and get_priority() is the chat read-back of the same list",
              W.get_priority() == ["2162", "2165"], W.get_priority())
    finally:
        W._fw = real_fw


def t_fast_watch_checks_only_running_rows_and_merges_a_finished_one():
    """The fast watch reads ONLY the rows being waited on. A check that has
    finished is merged at once; a row still running is skipped and recorded;
    the rest of the queue (and a newly opened PR) is left to the full sweep."""
    fresh_state()
    running_check = GH.REQUIRED_CHECKS[0]
    other_check = GH.REQUIRED_CHECKS[1]
    gh = FakeGitHub([pr(1, mergeable=True), pr(2, mergeable_state="dirty"),
                     pr(3), pr(4), pr(5, mergeable=True)],
                    runs={1: green_runs(1, running=(running_check,)),
                          3: green_runs(3, fail=(other_check,)),
                          5: green_runs(5, running=(other_check,))})
    merged, fixed = [], []
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda repo, doc, fetch=None: merged.append(doc["number"]) or {"ok": True},
            fixer=lambda repo, doc, failing: fixed.append(doc["number"]) or {"answer": "tried"},
            now=lambda: 1000.0)
    check("the full sweep merged the ready one and fixed the failing one",
          merged == [4] and fixed == [3], (merged, fixed))
    sweep_news = W.take_news()
    check("starting to wait is news naming the check and the PR",
          any("Watching #1" in n and running_check in n for n in sweep_news)
          and any("Watching #5" in n and other_check in n for n in sweep_news),
          sweep_news)

    # A new ready PR appears, #1's check finishes, #5's is still running.
    gh.prs[99] = pr(99, mergeable=True)
    gh.runs[1] = green_runs(1)
    gh.calls.clear()
    merged.clear()
    out = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda repo, doc, fetch=None: merged.append((doc["number"],
                                                                      (doc.get("head") or {}).get("sha")))
                  or {"ok": True},
                  fixer=lambda *a, **k: fixed.append("watch") or {"answer": "x"},
                  now=lambda: 2000.0)
    paths = [urlparse(u).path for _m, u in gh.calls if urlparse(u).path != "/user"]
    check("the fast watch read only the two running rows",
          all(("/pulls/1" in p or "/pulls/5" in p
               or f"/commits/{sha(1)}" in p or f"/commits/{sha(5)}" in p)
              for p in paths), paths)
    check("... never the full open list and never the rest of the queue",
          not any(p.endswith("/pulls") for p in paths)
          and "99" not in " ".join(paths) and "2" not in [p.rsplit("/", 1)[-1] for p in paths],
          paths)
    check("a check that finished is merged by the fast watch, pinned to its head",
          merged == [(1, sha(1))], merged)
    check("... and no fix is started for the row still running",
          fixed == [3], fixed)
    rows = {r["number"]: r for r in out["rows"]}
    check("the finished row reads merged and the running row stays running",
          rows[1]["word"] == "merged" and rows[5]["word"] == "running"
          and rows[4]["word"] == "merged", {k: v["word"] for k, v in rows.items()})
    sk = {s["number"]: s for s in out["skipped"]}
    check("the row still running is skipped with its reason recorded",
          sk.get(5, {}).get("why", "").startswith("Still waiting on: " + other_check)
          and [s["number"] for s in out["watch"]["skipped"]] == [5],
          (out.get("skipped"), out["watch"].get("skipped")))
    check("... the watch state names what it checked and what is left",
          out["watch"]["last_checked"] == [1, 5]
          and out["watch"]["numbers"] == [5] and out["watch"]["active"] is True,
          out["watch"])
    check("... the record counts the merge and still names #5 waiting",
          W._load()["counts"].get("merged") == 2
          and W._load()["waiting_on"][0]["number"] == 5
          and W._load()["merged_total"] == 2, W._load().get("waiting_on"))
    check("... and the merge is news once",
          any("Merged #1" in n for n in W.take_news()))

    # A watched PR that was merged or closed elsewhere is dropped (404).
    gh.prs.pop(5)
    merged.clear()
    out2 = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                   merger=lambda *a, **k: merged.append("merge") or {"ok": True},
                   fixer=lambda *a, **k: fixed.append("watch") or {"answer": "x"},
                   now=lambda: 2100.0)
    check("a watched PR that is no longer open is dropped from the fast watch",
          out2["watch"]["dropped"] == [5] and out2["watch"]["active"] is False
          and out2["watch"]["numbers"] == []
          and all(r["number"] != 5 for r in out2["rows"]), out2["watch"])
    check("... recorded as skipped with the reason, and nothing was merged",
          any(s["number"] == 5 and "no longer open" in s["why"] for s in out2["skipped"])
          and merged == [], (out2["skipped"], merged))
    check("... and the saved watch state is empty",
          W._load()["watch"]["numbers"] == [], W._load().get("watch"))
    W.take_news()


def t_watch_news_says_what_else_atlas_is_doing_meanwhile():
    fresh_state()
    check_name = GH.REQUIRED_CHECKS[0]
    gh = FakeGitHub([pr(1, mergeable=True), pr(2), pr(3)],
                    runs={1: green_runs(1, running=(check_name,)),
                          2: green_runs(2, fail=(check_name,))})
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda *a, **k: {"ok": True},
            fixer=lambda *a, **k: {"answer": "tried"}, now=lambda: 1000.0)
    news = W.take_news()
    check("the watch news says what Atlas is doing meanwhile: ready merge first, then fix",
          any("Watching #1" in n and check_name in n
              and "Meanwhile Atlas is merging #3, then fixing #2" in n for n in news),
          news)


def t_no_mergeable_work_is_announced_once_and_not_every_sweep():
    fresh_state()
    gh = FakeGitHub([pr(1, mergeable_state="dirty"), pr(2, mergeable_state="dirty")])
    acts = dict(merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
                rerunner=lambda *a, **k: {"ok": True})
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(), now=lambda: 1000.0, **acts)
    first = W.take_news()
    check("a look with no mergeable work says so, with the counts",
          any("No mergeable work right now" in n and "2 conflict" in n for n in first),
          first)
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(), now=lambda: 2200.0, **acts)
    check("... and an unchanged later sweep files nothing at all",
          W.take_news() == [])
    # A new state is news again: one conflict becomes draft.
    gh.prs[2] = pr(2, draft=True)
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(), now=lambda: 3400.0, **acts)
    third = W.take_news()
    check("... but a changed picture (one conflict became draft) is news once",
          any("No mergeable work right now" in n and "1 conflict" in n
              and "1 draft" in n for n in third), third)
    W.take_news()


def t_after_a_watch_merge_the_idle_line_is_not_repeated():
    fresh_state()
    check_name = GH.REQUIRED_CHECKS[0]
    gh = FakeGitHub([pr(1, mergeable=True), pr(2, mergeable=True)],
                    runs={1: green_runs(1, running=(check_name,)),
                          2: green_runs(2, running=(check_name,))})
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
            now=lambda: 1000.0)
    W.take_news()
    # #1's check has finished now while #2 is still running: the watch merges #1.
    gh.runs[1] = green_runs(1)
    out = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
                  now=lambda: 1060.0)
    check("the watch merged the ready one", out["rows"][0]["word"] == "merged")
    W.take_news()
    W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
            now=lambda: 1120.0)
    first = W.take_news()
    check("the next watch says there is no mergeable work, once",
          any("No mergeable work right now" in n for n in first)
          and not any("merged" in n for n in first), first)
    W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
            merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
            now=lambda: 1180.0)
    check("... and the one after does not repeat it", W.take_news() == [])


def t_waiting_news_starts_once_overruns_once_and_never_repeats_a_sweep():
    fresh_state()
    check_name = GH.REQUIRED_CHECKS[0]
    gh = FakeGitHub([pr(1, mergeable=True)],
                    runs={1: green_runs(1, running=(check_name,))})
    c = cfg(watch_overrun_minutes=30, stall_minutes=5)
    acts = dict(merger=lambda *a, **k: {"ok": True},
                fixer=lambda *a, **k: {},
                rerunner=lambda *a, **k: {"ok": True})
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, now=lambda: 1000.0, **acts)
    first = W.take_news()
    rec = W._load()
    check("starting to wait is news naming the check and the pull request",
          any("Watching #1" in n and check_name in n for n in first), first)
    check("... saying what Atlas is doing meanwhile (nothing else is ready)",
          any("Nothing else is ready to merge or fix right now" in n for n in first),
          first)
    check("... and a look with no mergeable work says so",
          any("No mergeable work right now" in n and "1 running" in n for n in first),
          first)
    check("... the row records the wait and the watch state names it",
          rec["rows"][0]["waited_seconds"] == 0
          and rec["waiting_summary"] == f"{check_name} for #1"
          and rec["watch"]["numbers"] == [1]
          and rec["priority"] == [], (rec.get("waiting_summary"), rec.get("watch")))

    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, now=lambda: 1060.0, **acts)
    second = W.take_news()
    check("an unchanged look a minute later files nothing at all",
          second == [], second)

    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
            now=lambda: 1000.0 + 31 * 60, **acts)
    third = W.take_news()
    check("crossing the overrun threshold is news once, with the minutes and check",
          any("#1" in n and "after 31 min" in n and check_name in n
              and "threshold" in n for n in third), third)
    rec = W._load()
    check("... and the row is marked overrun with the waited time",
          rec["rows"][0]["overrun"] is True
          and rec["rows"][0]["waited_seconds"] == 31 * 60
          and rec["waiting_on"][0]["overrun"] is True, rec.get("waiting_on"))
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
            now=lambda: 1000.0 + 32 * 60, **acts)
    fourth = W.take_news()
    check("... and the next sweep does not repeat the overrun news",
          fourth == [], fourth)


def t_the_fast_watch_loop_watches_active_rows_and_runs_due_sweeps():
    """The watcher is the clock that makes the fast watch real: it looks at
    the active rows every watch_seconds, stops when nothing is left, and runs
    the full sweep when its next_at is due. Driven with an injected sleeper
    and stop so the test waits nothing and touches no GitHub."""
    saved = (W.enabled, W._load, W.watch, W.sweep)
    try:
        state = {"rows": [{"number": 1, "word": "running"}], "next_at": 10 ** 12}
        seen = []
        W.enabled = lambda: True
        W._load = lambda: state
        W.watch = lambda **kw: seen.append(("watch", kw.get("now"))) or {"ok": True}
        W.sweep = lambda **kw: seen.append(("sweep", kw.get("start_watch")))
        stop = threading.Event()
        sleeps = []

        def sleeper(seconds):
            sleeps.append(seconds)
            if len(sleeps) >= 2:
                stop.set()

        W._watch_loop(interval=7.0, stop=stop, sleeper=sleeper, now=lambda: 0.0,
                      repo=REPO, fetch=None, token=TOKEN)
        check("the watch loop looks at the active rows every watch_seconds",
              [s[0] for s in seen] == ["watch", "watch"]
              and sleeps == [7.0, 7.0], (seen, sleeps))

        state = {"rows": [{"number": 1, "word": "running"}], "next_at": 50.0}
        seen = []
        W._load = lambda: state

        def due_sweep(**kw):
            seen.append(("sweep", kw.get("start_watch")))
            state.update(rows=[], next_at=999.0)

        W.sweep = due_sweep
        W.watch = lambda **kw: seen.append(("watch", None))
        stop = threading.Event()
        W._watch_loop(interval=1.0, stop=stop, sleeper=lambda s: stop.set(),
                      now=lambda: 100.0, repo=REPO, token=TOKEN)
        check("when the full sweep is due the watcher runs it instead of a light look",
              seen == [("sweep", False)], seen)

        seen = []
        W.enabled = lambda: False
        W._load = lambda: {"rows": [{"number": 1, "word": "running"}]}
        W.watch = lambda **kw: seen.append("watch")
        W._watch_loop(interval=1.0, stop=threading.Event(), sleeper=lambda s: None,
                      now=lambda: 0.0)
        check("the watch loop does nothing while the switch is off", seen == [], seen)
    finally:
        W.enabled, W._load, W.watch, W.sweep = saved


def t_a_real_watcher_thread_starts_once_and_clears_itself():
    """`_ensure_watch` is what the heartbeat and the sweep call. It starts ONE
    daemon thread while nothing is watching, and that thread exits when no
    row is left to watch."""
    saved = (W.enabled, W._load, W.watch, W.sweep, W.config)
    state = {"rows": [{"number": 1, "word": "running"}], "next_at": 10 ** 12}
    called = []
    release = threading.Event()
    try:
        W.enabled = lambda: True
        W._load = lambda: state
        W.config = lambda: dict(W.DEFAULTS, enabled=True, watch_seconds=60)

        def fake_watch(**kw):
            called.append(kw.get("token"))
            release.wait(2.0)
            state["rows"] = []
            return {"ok": True}

        W.watch = fake_watch
        W.sweep = lambda **kw: called.append("sweep")
        W._stop_watch()
        started = W._ensure_watch(interval=0.02, sleeper=lambda s: None,
                                 token=TOKEN, now=lambda: 0.0)
        second = W._ensure_watch(interval=0.02, sleeper=lambda s: None,
                                 token=TOKEN, now=lambda: 0.0)
        release.set()
        deadline = time.time() + 3.0
        while not called and time.time() < deadline:
            time.sleep(0.01)
        while W._watch_running() and time.time() < deadline:
            time.sleep(0.01)
        check("ensure_watch starts one thread and a second call starts none",
              started is True and second is False, (started, second))
        check("... the thread really runs the light look and then stops itself",
              called == [TOKEN] and not W._watch_running(),
              (called, W._watch_running()))
    finally:
        release.set()
        W._stop_watch()
        W.enabled, W._load, W.watch, W.sweep, W.config = saved


def t_the_heartbeat_keeps_the_fast_watch_running_and_sweeps_on_time():
    fresh_state()
    real_enabled = W.enabled
    real_sweep = W.sweep
    try:
        W.enabled = lambda: True
        started, watched = [], []
        W._save({"next_at": 1000.0,
                 "rows": [{"number": 1, "word": "running", "sha": "x"}]})
        W.tick(start=lambda: started.append("sweep"),
               start_watch=lambda: watched.append("watch"), now=lambda: 50.0)
        check("a tick before the next sweep makes sure the fast watch is running",
              started == [] and watched == ["watch"], (started, watched))
        W.tick(start=lambda: started.append("sweep"),
               start_watch=lambda: watched.append("watch"), now=lambda: 1001.0)
        check("... and a due tick starts the full sweep instead",
              started == ["sweep"] and watched == ["watch"], (started, watched))

        seen = []
        W.sweep = lambda **kw: seen.append(kw)
        W._start_sweep()
        deadline = time.time() + 2.0
        while not seen and time.time() < deadline:
            time.sleep(0.01)
        check("the heartbeat's sweep thread asks the sweep to keep the fast watch",
              bool(seen) and seen[0].get("start_watch") is True, seen)
    finally:
        W.enabled = real_enabled
        W.sweep = real_sweep
        fresh_state()


def t_a_sweep_with_a_running_row_leaves_the_fast_watch_started():
    fresh_state()
    real = W._ensure_watch
    called = []
    try:
        W._ensure_watch = lambda **kw: called.append(kw) or True
        gh = FakeGitHub([pr(1)], runs={1: green_runs(1, running=(GH.REQUIRED_CHECKS[0],))})
        out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                      start_watch=True,
                      merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
        check("a sweep that leaves a row running starts the fast watch",
              len(called) == 1 and called[0].get("token") == TOKEN
              and out["rows"][0]["word"] == "running", called)
        called.clear()
        gh2 = FakeGitHub([pr(2)])
        W.sweep(repo=REPO, fetch=gh2, token=TOKEN, cfg=cfg(), start_watch=True,
                merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {})
        check("... and a sweep with nothing left to wait on starts none",
              called == [], called)
    finally:
        W._ensure_watch = real
        W.take_news()


def t_a_pushed_fix_is_followed_by_the_fast_watch_and_merged_when_green():
    """A fix push starts a NEW run. Without watching it, that run's checks
    would wait up to 20 minutes for the next full sweep. The pushed-fix row is
    therefore watchable; a fix that pushed nothing is not (no re-try a minute)."""
    fresh_state()
    name = GH.REQUIRED_CHECKS[1]
    new_sha = sha(0xABC)
    gh = FakeGitHub([pr(4)], runs={4: green_runs(4, fail=(name,))})

    def fixer(repo, doc, failing):
        gh.prs[4] = pr(4, head={"sha": new_sha, "repo": {"full_name": REPO}}, mergeable=True)
        gh.runs[0xABC] = green_runs(0xABC)
        return {"answer": "pushed", "tools_ran": ["github_fix_and_push"], "notes": []}

    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                  merger=lambda *a, **k: {"ok": True}, fixer=fixer, now=lambda: 1000.0)
    row = out["rows"][0]
    check("the sweep pushed a fix", row["word"] == "fix tried"
          and row["why"].startswith("Pushed a fix"), row)
    check("... the new head is left for the fast watch, not the next 20-minute sweep",
          out["watch"]["numbers"] == [4]
          and W._active_numbers(W._load()) == [4], out["watch"])
    check("... and the state says it is watching the just-pushed fix",
          "1 just pushed and starting CI" in out["doing"], out.get("doing"))
    check("an unpushed 'fix tried' row is not watched (no re-try every minute)",
          W._is_watchable({"word": "fix tried", "why": "Atlas tried a fix."}) is False
          and W._is_watchable({"word": "fix tried",
                               "why": "Pushed a fix: a -> b."}) is True)
    merged = []
    gh.calls.clear()
    out2 = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(),
                   merger=lambda repo, doc, fetch=None: merged.append(
                       (doc["number"], (doc.get("head") or {}).get("sha")))
                   or {"ok": True},
                   fixer=lambda *a, **k: {}, now=lambda: 1060.0)
    check("the fast watch reads the new head and merges it when green",
          merged == [(4, new_sha)] and out2["rows"][0]["word"] == "merged",
          (merged, out2["rows"]))
    check("... reading only that pull request",
          all("/pulls/4" in url or f"/commits/{new_sha}" in url
              for _m, url in gh.calls if not url.endswith("/user")), gh.calls)
    W.take_news()


def t_fast_watch_reruns_a_cancelled_check_and_watches_the_fresh_run():
    fresh_state()
    name = GH.REQUIRED_CHECKS[3]
    gh = FakeGitHub([pr(1, mergeable=True)],
                    runs={1: green_runs(1, running=(name,))})
    c = cfg(rerun_cancelled=True, rerun_tries=1, rerun_per_sweep=2)
    W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
            merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
            rerunner=lambda *a, **k: {"ok": True}, now=lambda: 1000.0)
    W.take_news()
    gh.runs[1] = green_runs(1, cancelled=(name,))
    calls = []
    out = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
                  merger=lambda *a, **k: {"ok": True}, fixer=lambda *a, **k: {},
                  rerunner=lambda repo, number, check, *, fetch=None: calls.append(
                      (number, check)) or {"ok": True},
                  now=lambda: 1060.0)
    row = out["rows"][0]
    check("the fast watch reruns a check GitHub cancelled and keeps watching it",
          calls == [(1, name)] and row["word"] == "running" and "Reran" in row["why"],
          (calls, row))
    news = W.take_news()
    check("... with the rerun news and no misleading 'meanwhile rerunning' line",
          any("Reran cancelled checks on #1" in n for n in news)
          and not any("rerunning cancelled" in n for n in news), news)
    check("... and the fresh run is still in the watch",
          out["watch"]["numbers"] == [1] and out["watch"]["active"] is True,
          out["watch"])


def t_status_words_says_what_it_waits_on_and_does_meanwhile():
    text = W.status_words({
        "enabled": True, "running": False, "finished_at": 1797612843.0,
        "counts": {"running": 1, "stalled": 1, "merged": 1},
        "merged_total": 4,
        "waiting_on": [
            {"number": 2161, "word": "running", "checks": ["backend-windows"],
             "minutes": 12, "overrun": False},
            {"number": 2162, "word": "stalled", "checks": ["backend-windows", "rust"],
             "minutes": 6, "overrun": False}],
        "doing": "merged 1 ready pull request; watching 1 running, 1 stalled with no checks started pull request",
        "watch": {"numbers": [2161, 2162], "interval_seconds": 60},
        "interval_minutes": 20,
        "priority": ["2161"],
        "queue": [{"number": 30, "action": "merge"}],
        "skipped": [{"number": 2162, "word": "stalled", "why": "no checks"}]})
    check("status says what Atlas is waiting on, with the check names and minutes",
          "Waiting on:" in text and "backend-windows for #2161 (12 min)" in text
          and "stalled: no check has started" in text, text)
    check("... what it is doing meanwhile",
          "Meanwhile: merged 1 ready pull request; watching 1 running, 1 stalled" in text,
          text)
    check("... the fast watch cadence and the full sweep interval",
          "every 60s" in text and "every 20 min" in text, text)
    check("... the priority order and this look's queue",
          "Priority order: #2161." in text and "#30 merge" in text, text)
    over = W.status_words({
        "enabled": True, "running": False, "finished_at": 1.0,
        "waiting_on": [{"number": 5, "word": "running", "checks": ["frontend"],
                        "minutes": 35, "overrun": True}]})
    check("an overrun wait is marked in the status",
          "[over the threshold]" in over, over)


# ==========================================================================
#   2026-12-18: bounded fix attempts - a hung model cannot freeze the queue
# ==========================================================================

def t_a_fix_attempt_past_its_deadline_cannot_push():
    """A late model answer after the timeout must not push to the branch.

    The real fix turn's gate is wrapped with the attempt's deadline: once the
    deadline has passed, every tool - including the only offered one,
    `github_fix_and_push` - is refused. A deadline already gone stops the
    attempt before the model is called at all.
    """
    seen = {}

    def late_turn(messages, gate_check):
        time.sleep(0.08)
        seen["write"] = gate_check(GH.ACTION_FIX_WRITE,
                                   {"repo": REPO, "number": 9}, f"{REPO} #9")
        seen["fix"] = gate_check("github_fix_and_push",
                                 {"repo": REPO, "number": 9}, f"{REPO} #9")
        return {"answer": "late", "tools_ran": []}

    W.fix_with_model(REPO, pr(9), ["rust"], turn=late_turn,
                     deadline=time.monotonic() + 0.03)
    write = seen.get("write")
    fix = seen.get("fix")
    check("after its deadline a fix turn's gate refuses the write and the push",
          write is not None and write.allowed is False
          and "ran out of time" in write.reason
          and fix is not None and fix.allowed is False
          and "ran out of time" in fix.reason, (write, fix))
    called = []
    out = W.fix_with_model(REPO, pr(9), ["rust"],
                           turn=lambda m, g: called.append(1) or {"answer": "x"},
                           deadline=time.monotonic() - 1.0)
    check("a deadline already gone stops the fix before the model is called",
          called == [] and any("ran out of time" in n for n in out.get("notes", [])),
          (called, out))


def t_a_hung_fix_is_bounded_the_light_watch_keeps_running_and_the_lock_releases():
    """2026-12-18 live defect #2193: one model fix hung for 30+ minutes while
    holding the run lock; `watch.last_at` froze, `next_at` never arrived and
    the whole queue stopped. Now: the fix is bounded; the light watch keeps
    checking running rows and merges a ready one WHILE the fixer is blocked;
    at the timeout the row says "fix timed out", the lock is released, and the
    next sweep merges/tries again (then "needs you" after fix_tries)."""
    fresh_state()
    fail = GH.REQUIRED_CHECKS[0]
    gh = FakeGitHub([pr(1, mergeable=True), pr(2, mergeable=True)],
                    runs={1: green_runs(1, running=(GH.REQUIRED_CHECKS[1],)),
                          2: green_runs(2, fail=(fail,))})
    clock = [1000.0]
    c = cfg(watch_seconds=0.03, fix_timeout_minutes=0.03, fix_tries=2)
    first_started = threading.Event()
    release = threading.Event()
    merged, fixed = [], []

    def merger(repo, doc, fetch=None):
        merged.append(doc["number"])
        gh.prs.pop(int(doc["number"]), None)
        return {"ok": True}

    def hung_fixer(repo, doc, failing):
        fixed.append(doc["number"])
        first_started.set()
        release.wait(10.0)
        return {"answer": "too late", "notes": [], "tools_ran": []}

    box = {}

    def run_sweep():
        try:
            box["out"] = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c,
                                 merger=merger, fixer=hung_fixer,
                                 now=lambda: clock[0])
        except BaseException as exc:                    # noqa: BLE001
            box["err"] = exc

    worker = threading.Thread(target=run_sweep, name="test-sweep-hung-fix", daemon=True)
    worker.start()
    check("the fix attempt starts", first_started.wait(5.0), "no fix attempt started")
    end = time.monotonic() + 5.0
    while time.monotonic() < end:
        data = W._load()
        rows = {int(r["number"]): r for r in data.get("rows") or []
                if r.get("number")}
        if rows.get(2, {}).get("word") == "fixing":
            break
        time.sleep(0.01)
    data = W._load()
    rows = {int(r["number"]): r for r in data.get("rows") or [] if r.get("number")}
    check("while the fix is hung the row says fixing, with a time limit in words",
          rows.get(2, {}).get("word") == "fixing"
          and "gives up after 1.8 seconds" in rows[2].get("why", ""),
          rows.get(2))
    # The running PR's check finishes WHILE the fixer is still blocked.
    clock[0] = 2000.0
    gh.runs[1] = green_runs(1)
    end = time.monotonic() + 4.0
    while time.monotonic() < end:
        data = W._load()
        rows = {int(r["number"]): r for r in data.get("rows") or [] if r.get("number")}
        if rows.get(1, {}).get("word") == "merged":
            break
        time.sleep(0.05)
    data = W._load()
    rows = {int(r["number"]): r for r in data.get("rows") or [] if r.get("number")}
    watch = data.get("watch") or {}
    check("the light watch merges a ready row while the fix is still hung",
          rows.get(1, {}).get("word") == "merged" and merged == [1],
          (merged, rows.get(1)))
    check("... and the watch clock keeps moving (last_at is not frozen)",
          float(watch.get("last_at") or 0) >= 2000.0
          and 1 in (watch.get("last_checked") or [])
          and 2 in (watch.get("fixing") or []), watch)
    check("... while the fixer is still blocked (the watch did not wait for it)",
          worker.is_alive() and not release.is_set(), worker.is_alive())
    lock_free = False
    end = time.monotonic() + 2.0
    while time.monotonic() < end:
        if not W._RUN_LOCK.locked():
            lock_free = True
            break
        time.sleep(0.005)
    check("... and the fix does NOT hold the run lock the watcher needs",
          lock_free and worker.is_alive(), (lock_free, worker.is_alive()))
    got = {"ok": False, "skipped": "busy"}
    end = time.monotonic() + 2.0
    while time.monotonic() < end:
        got = W.watch(repo=REPO, fetch=gh, token=TOKEN, cfg=c, merger=merger,
                      fixer=hung_fixer, now=lambda: clock[0])
        if got.get("ok"):
            break
        time.sleep(0.01)
    check("... a concurrent watch() runs during the hung fix, not 'busy'",
          got.get("ok") is True, got)
    worker.join(8.0)
    release.set()
    check("the hung fix cannot hold the run: the sweep returns at the timeout",
          not worker.is_alive() and "err" not in box, box.get("err"))
    data = W._load()
    rows = {int(r["number"]): r for r in data.get("rows") or [] if r.get("number")}
    row2 = rows.get(2, {})
    check("after the timeout the row says fix timed out truthfully",
          row2.get("word") == "fix timed out"
          and "ran out of time" in row2.get("why", "")
          and "1.8 seconds" in row2.get("why", "")
          and "next look will try again" in row2.get("why", ""), row2)
    check("... one try is counted, no fix entry is left, and the run lock is released",
          (data.get("tries") or {}).get("2", {}).get("count") == 1
          and not (data.get("fixes") or {})
          and not W._RUN_LOCK.locked(),
          (data.get("tries"), data.get("fixes"), W._RUN_LOCK.locked()))
    news = W.take_news()
    check("... the timeout is news", any("#2" in n and "timed out" in n for n in news), news)
    # The next sweep continues: it merges a newly ready PR and tries the fix once more.
    gh.prs[3] = pr(3, mergeable=True)
    calls = []

    def fast_fixer(repo, doc, failing):
        calls.append(doc["number"])
        return {"answer": "no luck", "notes": []}

    second = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, merger=merger,
                     fixer=fast_fixer, now=lambda: clock[0])
    rows = {int(r["number"]): r for r in second["rows"]}
    check("the next sweep continues: a new ready PR merges and the fix is retried once",
          3 in merged and calls == [2] and rows[2]["word"] == "fix tried"
          and (W._load().get("tries") or {})["2"]["count"] == 2,
          (merged, calls, rows.get(2)))
    third = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=c, merger=merger,
                    fixer=fast_fixer, now=lambda: clock[0])
    rows = {int(r["number"]): r for r in third["rows"]}
    check("... and after fix_tries the row needs a person (no endless retry)",
          rows[2]["word"] == "needs you" and "2 times" in rows[2]["why"]
          and calls == [2], (rows.get(2), calls))
    check("the run lock is free after every look", not W._RUN_LOCK.locked())
    check("the watch stays alive for a fixing row, and only for it",
          W._watch_should_run({"rows": [{"number": 2, "word": "fixing"}],
                               "fixes": {"2": {"sha": sha(2)}}}) is True
          and W._watch_should_run({"rows": [{"number": 2, "word": "fix timed out"}]}) is False)
    W.take_news()


def t_a_fix_that_raises_is_a_failed_try_not_a_crash():
    fresh_state()
    gh = FakeGitHub([pr(4)],
                    runs={4: green_runs(4, fail=(GH.REQUIRED_CHECKS[1],))})

    def boom(repo, doc, failing):
        raise RuntimeError("model gone")

    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(fix_tries=2),
                  merger=lambda *a, **k: {"ok": True}, fixer=boom,
                  now=lambda: 1000.0)
    row = out["rows"][0]
    data = W._load()
    check("a fix attempt that raises is recorded as a failed try, not a crash",
          row["word"] == "fix tried" and "RuntimeError" in row["why"]
          and data["tries"]["4"]["count"] == 1 and not data.get("fixes"),
          (row, data.get("tries")))
    check("... and the lock is free afterwards", not W._RUN_LOCK.locked())
    W.take_news()


def t_a_fix_left_in_progress_by_a_crash_counts_as_one_try():
    """A worker restarted mid-fix must not silently retry the same commit for
    ever: the leftover `fixes` entry counts as one try, so fix_tries applies."""
    fresh_state()
    W._save({"tries": {}, "fixes": {"7": {"sha": sha(7), "started_at": 1.0,
                                          "deadline": 2.0}},
             "rows": [{"number": 7, "word": "fixing", "sha": sha(7)}]})
    gh = FakeGitHub([pr(7)],
                    runs={7: green_runs(7, fail=(GH.REQUIRED_CHECKS[0],))})
    calls = []
    out = W.sweep(repo=REPO, fetch=gh, token=TOKEN, cfg=cfg(fix_tries=1),
                  merger=lambda *a, **k: {"ok": True},
                  fixer=lambda repo, doc, failing: calls.append(doc["number"])
                  or {"answer": "x"}, now=lambda: 1000.0)
    data = W._load()
    row = out["rows"][0]
    check("a fix left in progress by a crash counts as one try (no silent restart)",
          data["tries"]["7"]["count"] == 1
          and "interrupted" in data["tries"]["7"]["last"], data.get("tries"))
    check("... so with fix_tries=1 the row needs a person instead of retrying for ever",
          row["word"] == "needs you" and calls == [], (row, calls))
    check("... and no fix entry is left", not data.get("fixes"), data.get("fixes"))
    W.take_news()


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
