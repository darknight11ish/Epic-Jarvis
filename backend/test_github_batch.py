"""test_github_batch.py - several pull requests into one, on one card.

    python3 backend/test_github_batch.py

The owner's ask (2026-12-26): Atlas's own GitHub tools learn to batch. This
suite drives `github_open_pr` stage "batch" end to end with REAL git against a
bare repository on this PC that stands in for GitHub (`url.insteadOf` points
the github.com address at it) and a fake API, so no socket is opened and no
real token is read. It proves: one card names every pull request and its exact
commit; a clean batch pushes ONE new branch and opens ONE pull request and
merges nothing; add-only lists keep both sides; generated files are rebuilt; a
real clash STOPS with nothing pushed and can be settled in the same copy; a
failed check pushes nothing; a moved head is refused; and no standing approval
covers the card.

Standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
for path in (HERE, HERE / "rebuilt"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

_TMP = tempfile.mkdtemp(prefix="jarvis-github-batch-")
os.environ["JARVIS_GITHUB_SCRATCH_ROOT"] = os.path.join(_TMP, "scratch")
os.environ["JARVIS_GITHUB_MIRROR_ROOT"] = os.path.join(_TMP, "scratch", ".mirrors")
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.setdefault("JARVIS_CONFIG_DIR", os.path.join(_TMP, "config"))
os.environ.pop("JARVIS_FRAMEWORK_TOML", None)
#: git's own global file for this run: the stand-in for github.com.
os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(_TMP, "gitconfig")
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"

import jarvis_github as GH  # noqa: E402
import jarvis_code_box  # noqa: E402

jarvis_code_box.mode = lambda: "box_when_ready"
jarvis_code_box.readiness = lambda tag=None: jarvis_code_box.Ready(True)
import jarvis_fix_loop  # noqa: E402

jarvis_fix_loop.record_path = lambda: Path(tempfile.gettempdir()) / "jarvis-batch-trials.json"
import jarvis_agent as AG  # noqa: E402
import jarvis_trusted  # noqa: E402

TOKEN = "ghp_" + "x" * 30
GH._need_token = lambda: TOKEN

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def boxed_runner(argv, *, cwd, env, timeout):
    """Stands in for `docker run`: the batch's checks only run in the locked box
    (2026-12-30), so run the command the box was given, on the same throwaway
    copy it would have mounted. CI has no box image."""
    assert argv[:2] == ["docker", "run"], argv
    inner = argv[argv.index(jarvis_code_box.test_image()) + 1:]
    return GH._default_runner(
        [sys.executable if a == "python3" else a for a in inner],
        cwd=cwd, env=GH._check_env(), timeout=timeout)


def git(args, cwd=None):
    done = subprocess.run(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=f@example.test",
         *[str(a) for a in args]], cwd=cwd, capture_output=True, text=True,
        stdin=subprocess.DEVNULL)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def put(root, rel, text):
    path = Path(root, *rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class Hub:
    """A bare repository standing in for GitHub, plus the API answers."""

    made = 0

    def __init__(self, base_files, pulls):
        """`pulls`: {number: {rel: text}} - each branch starts at main."""
        Hub.made += 1
        self.repo = f"owner/repo{Hub.made}"
        self.bare = os.path.join(_TMP, f"hub{Hub.made}.git")
        work = os.path.join(_TMP, f"work{Hub.made}")
        git(["init", "-q", "--bare", "-b", "main", self.bare])
        git(["init", "-q", "-b", "main", work])
        for rel, text in {"README.md": "# fixture\n", **base_files}.items():
            put(work, rel, text)
        git(["add", "-A"], cwd=work)
        git(["commit", "-qm", "base"], cwd=work)
        git(["push", "-q", self.bare, "main"], cwd=work)
        self.shas, self.docs = {}, {}
        for number, files in pulls.items():
            git(["checkout", "-q", "-B", f"b{number}", "main"], cwd=work)
            for rel, text in files.items():
                put(work, rel, text)
            git(["add", "-A"], cwd=work)
            git(["commit", "-qm", f"change {number}"], cwd=work)
            git(["push", "-q", self.bare, f"b{number}",
                 f"b{number}:refs/pull/{number}/head"], cwd=work)
            sha = git(["rev-parse", "HEAD"], cwd=work)
            self.shas[str(number)] = sha
            self.docs[str(number)] = {
                "number": number, "title": f"Change number {number}",
                "state": "open", "draft": False,
                "head": {"sha": sha, "ref": f"b{number}",
                         "repo": {"full_name": self.repo}},
                "base": {"ref": "main"}}
        self.main = git(["rev-parse", "refs/heads/main"], cwd=self.bare)
        with open(os.environ["GIT_CONFIG_GLOBAL"], "a", encoding="utf-8") as fh:
            # Forward slashes: git reads a backslash in its config as an escape.
            fh.write(f'[url "{Path(self.bare).as_posix()}"]\n\tinsteadOf = '
                     f"https://github.com/{self.repo}.git\n")
        self.sent = []

    def fetch(self, method, url, *, headers, body=None, timeout=0):
        path = url.replace(GH.GITHUB_API, "")
        self.sent.append((method, path, body))
        root = f"/repos/{self.repo}"
        if method == "GET" and path == root:
            return 200, json.dumps({"full_name": self.repo,
                                    "permissions": {"push": True}})
        if method == "GET" and path.startswith(root + "/branches/"):
            return 200, json.dumps({"name": "main"})
        if method == "GET" and path.startswith(root + "/pulls/"):
            doc = self.docs.get(path.rsplit("/", 1)[-1])
            return (200, json.dumps(doc)) if doc else (404, "{}")
        if method == "POST" and path == root + "/pulls":
            return 201, json.dumps({"number": 99, "state": "open",
                                    "html_url": "https://github.com/x/pull/99"})
        return 404, "{}"

    def posted(self):
        return [json.loads(b) for m, _p, b in self.sent if m == "POST"]

    def branches(self):
        return git(["for-each-ref", "--format=%(refname:short)", "refs/heads"],
                   cwd=self.bare).split()

    def show(self, branch, rel):
        return git(["show", f"{branch}:{rel}"], cwd=self.bare)

    def plan(self, numbers, **extra):
        return GH.plan_open_pr(dict({"stage": "batch", "repo": self.repo,
                                     "numbers": list(numbers)}, **extra),
                               fetch=self.fetch)

    def run(self, request):
        return GH.run(request, approved=True, fetch=self.fetch,
                      runner=boxed_runner)


def t_one_card_and_a_clean_batch():
    hub = Hub({}, {1: {"a.txt": "a\n"}, 2: {"b.txt": "b\n"}})
    r = hub.plan(["1", "#2"])
    card = GH.describe(r)
    check("the card names every pull request with its exact commit",
          all(f"#{n} {hub.shas[n]}" in card for n in ("1", "2")), card)
    check("the card says it stops on a clash and runs their code here",
          "STOPS" in card and "code on this PC" in card)
    check("the card says it merges nothing", "merges NOTHING" in card)
    check("it is the open-a-pull-request card", r.action == GH.ACTION_OPEN_PR)
    check("its one address is the module's own pull request address",
          r.urls() == (f"{GH.GITHUB_API}/repos/{hub.repo}/pulls",), r.urls())
    check("planning made no folder and pushed nothing",
          not os.path.exists(r.worktree) and len(hub.branches()) == 3)
    check("planning only read", all(m == "GET" for m, _p, _b in hub.sent))
    out = GH.run(r, approved=False, fetch=hub.fetch)
    check("without a yes nothing happens",
          not out["ok"] and not os.path.exists(r.worktree))
    out = hub.run(r)
    check("a clean batch succeeds", out.get("ok"), out)
    branch = "atlas-batch-1-2"
    check("ONE new branch is pushed", branch in hub.branches())
    check("it holds both changes",
          hub.show(branch, "a.txt") == "a" and hub.show(branch, "b.txt") == "b")
    posted = hub.posted()
    check("ONE pull request is opened from it into main",
          len(posted) == 1 and posted[0]["head"] == branch
          and posted[0]["base"] == "main" and "#1" in posted[0]["body"]
          and "#2" in posted[0]["body"], posted)
    check("main is untouched and nothing was merged on GitHub",
          git(["rev-parse", "refs/heads/main"], cwd=hub.bare) == hub.main
          and not any("/merge" in p for _m, p, _b in hub.sent))
    check("the answer says so", "Nothing was merged" in out["text"], out["text"])


def t_add_only_lists_keep_both_sides():
    hub = Hub({"docs/CLAIMS.tsv": "one\n"},
              {3: {"docs/CLAIMS.tsv": "one\nthree\n"},
               4: {"docs/CLAIMS.tsv": "one\nfour\n"}})
    out = hub.run(hub.plan(["3", "4"]))
    check("two additions to a shared list batch", out.get("ok"), out)
    check("both lines are kept, the first combined first",
          hub.show("atlas-batch-3-4", "docs/CLAIMS.tsv") == "one\nthree\nfour")
    check("the answer names the list", "Kept both sides in: docs/CLAIMS.tsv"
          in out["text"])


def t_a_changed_line_in_a_list_is_a_clash():
    hub = Hub({"docs/CLAIMS.tsv": "one\n"},
              {3: {"docs/CLAIMS.tsv": "uno\n"},
               4: {"docs/CLAIMS.tsv": "eins\n"}})
    out = hub.run(hub.plan(["3", "4"]))
    check("a changed line is not settled by itself",
          not out["ok"] and "STOPPED" in out["error"], out)
    check("nothing was pushed", "atlas-batch-3-4" not in hub.branches()
          and not hub.posted())


def t_a_clash_stops_and_can_be_settled_in_the_same_copy():
    hub = Hub({"app.py": "N = 1\n"},
              {5: {"app.py": "N = 2\n"}, 6: {"app.py": "N = 3\n"},
               7: {"c.txt": "c\n"}})
    r = hub.plan(["5", "6", "7"])
    out = hub.run(r)
    check("a clash stops the batch", not out["ok"], out)
    check("it names the pull request and the file",
          "#6 clashes with #5" in out["error"] and "app.py" in out["error"],
          out["error"])
    check("nothing was pushed and no pull request opened",
          len(hub.branches()) == 4 and not hub.posted())
    try:
        hub.plan(["5", "6", "7"])
        check("asking again before it is settled says what is left", False)
    except GH.GitHubError as exc:
        check("asking again before it is settled says what is left",
              "app.py" in str(exc))
    write = GH.plan_fix_and_push({
        "stage": "write", "repo": hub.repo, "worktree": r.worktree,
        "path": "app.py", "content": "N = 4\n", "message": "Keep both"})
    check("settling is its own card", write.action == GH.ACTION_FIX_WRITE)
    done = GH.run(write, approved=True)
    check("the clash is settled in the copy", done.get("ok"), done)
    again = hub.plan(["5", "6", "7"])
    check("the next card says what was settled by hand",
          "Clashes settled by hand in it: app.py (from #6)" in again.shows,
          again.shows)
    out = hub.run(again)
    check("then the batch finishes", out.get("ok"), out)
    check("with the settled text and the later pull request",
          hub.show("atlas-batch-5-6-7", "app.py") == "N = 4"
          and hub.show("atlas-batch-5-6-7", "c.txt") == "c")
    try:
        GH.plan_open_pr({"stage": "open", "repo": hub.repo, "base": "main",
                         "branch": "atlas-batch-5-6-7", "title": "x"})
        check("the plain open stage refuses a batch copy", False)
    except GH.GitHubError as exc:
        check("the plain open stage refuses a batch copy", "batch" in str(exc))


GENERATOR = '''import json, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
names = sorted(p.stem for p in (root / "items").glob("*.txt"))
(root / "plugins" / "registry.json").write_text(json.dumps(names) + "\\n",
                                                newline="\\n")
(root / "stray.txt").write_text("not one of its files")
'''


def t_generated_files_are_rebuilt():
    hub = Hub({"tools/gen_plugin_catalogue.py": GENERATOR,
               "plugins/registry.json": "[]\n", "items/keep": ""},
              {8: {"items/eight.txt": "", "plugins/registry.json": '["eight"]\n'},
               9: {"items/nine.txt": "", "plugins/registry.json": '["nine"]\n'}})
    out = hub.run(hub.plan(["8", "9"]))
    check("a clash in a generated file does not stop the batch",
          out.get("ok"), out)
    check("the file is built again from both",
          hub.show("atlas-batch-8-9", "plugins/registry.json")
          == '["eight", "nine"]')
    names = git(["ls-tree", "-r", "--name-only", "atlas-batch-8-9"],
                cwd=hub.bare).split()
    check("only the generator's own files come back", "stray.txt" not in names)
    check("the answer says what was rebuilt",
          "gen_plugin_catalogue" in out["text"])


def t_a_failed_check_pushes_nothing():
    hub = Hub({}, {10: {"ok.py": "x = 1\n"}, 11: {"bad.py": "def (\n"}})
    out = hub.run(hub.plan(["10", "11"]))
    check("a failing check stops the batch",
          not out["ok"] and "FAIL" in out["error"], out)
    check("nothing was pushed", len(hub.branches()) == 3 and not hub.posted())


def t_the_versions_on_the_card_are_the_versions_combined():
    hub = Hub({}, {12: {"a.txt": "a\n"}, 13: {"b.txt": "b\n"}})
    r = hub.plan(["12", "13"])
    hub.docs["13"]["head"]["sha"] = "f" * 40
    out = hub.run(r)
    check("a pull request that moved after the card is refused",
          not out["ok"] and "#13 changed" in out["error"], out)
    check("nothing was made or pushed",
          not os.path.exists(r.worktree) and not hub.posted())


def t_what_cannot_be_batched():
    hub = Hub({}, {14: {"a.txt": "a\n"}, 15: {"b.txt": "b\n"}})

    def refused(name, numbers, words):
        try:
            hub.plan(numbers)
            check(name, False)
        except GH.GitHubError as exc:
            check(name, words in str(exc), str(exc))

    refused("one pull request is not a batch", ["14"], "from 2 to 20")
    refused("more than twenty is refused",
            [str(n) for n in range(1, 22)], "from 2 to 20")
    refused("the same one twice is refused", ["14", "14"], "twice")
    hub.docs["15"]["draft"] = True
    refused("a draft is refused", ["14", "15"], "draft")
    hub.docs["15"]["draft"] = False
    hub.docs["15"]["state"] = "closed"
    refused("a closed one is refused", ["14", "15"], "closed")
    hub.docs["15"]["state"] = "open"
    hub.docs["15"]["head"]["repo"]["full_name"] = "someone/else"
    refused("a fork is refused", ["14", "15"], "fork")
    hub.docs["15"]["head"]["repo"]["full_name"] = hub.repo
    hub.docs["15"]["base"]["ref"] = "other"
    refused("a different base is refused", ["14", "15"], "share a base")


def t_atlas_own_protected_files():
    gate = "jarvis-backend/jarvis_gate.py"
    hub = Hub({gate: "A = 1\n"},
              {16: {gate: "A = 2\n"}, 17: {gate: "A = 3\n"},
               18: {"b.txt": "b\n"}})
    out = hub.run(hub.plan(["16", "17"]))
    check("a clash in Atlas's own gate is said to be off limits",
          not out["ok"] and "not allowed to edit " + gate in out["error"], out)
    out = hub.run(hub.plan(["16", "18"]))
    check("a pull request that changes it cleanly can still be combined "
          "(it is already on GitHub and named on the card)", out.get("ok"), out)


def t_no_standing_approval_covers_it():
    hub = Hub({}, {19: {"a.txt": "a\n"}, 20: {"b.txt": "b\n"}})
    r = hub.plan(["19", "20"])
    args = {"stage": "batch", "repo": hub.repo, "numbers": ["19", "20"]}
    check("no plan card or trusted hour covers a batch",
          jarvis_trusted.write_of("github_open_pr", args, r) is None)
    tool = AG.TOOLS["github_open_pr"]
    check("it is decided under the open-a-pull-request action",
          tool.gate_lookup_name(args) == "github_open_pr")
    check("which always needs a person", "github_open_pr" in AG.NEEDS_A_PERSON)
    schema = tool.schema()["function"]["parameters"]["properties"]
    check("the model can ask for it",
          "batch" in schema["stage"]["enum"] and "numbers" in schema)


def main() -> int:
    for fn in (t_one_card_and_a_clean_batch, t_add_only_lists_keep_both_sides,
               t_a_changed_line_in_a_list_is_a_clash,
               t_a_clash_stops_and_can_be_settled_in_the_same_copy,
               t_generated_files_are_rebuilt, t_a_failed_check_pushes_nothing,
               t_the_versions_on_the_card_are_the_versions_combined,
               t_what_cannot_be_batched, t_atlas_own_protected_files,
               t_no_standing_approval_covers_it):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
