"""jarvis_trusted.py - the plan card and trusted mode, wired to jarvis_grants.

`jarvis_grants.py` holds the rules. This module is what connects them to a real
turn (docs/PLAN-CARD-AND-TRUSTED-MODE.md):

  * ONE PLAN CARD PER JOB. `prepare_plan()` turns the writes the model expects a
    job to need into one card, and `open_plan()` - reached only after a person
    approved that card - mints the grant. Each line covers ONE write (a local
    file change in the scratch copy may repeat), on the exact target it names,
    with the exact words it showed. Anything else asks on its own card, and
    that card starts by saying what is new (`consider()`).
  * TRUSTED MODE. `request_open()` raises one card, PC only; on a yes, GitHub
    writes in the ONE repository named run without a card for at most an hour.

THE TARGET COMES FROM THE PREPARED REQUEST, not from the model's words: the
thing checked against a grant is the thing `jarvis_github.run()` will do.

NOTHING HERE APPROVES A CARD. A write that is not covered falls through to the
ordinary gate path, exactly as with no window at all.

IN MEMORY ONLY. Nothing is written to disk, so a restart ends every window.
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

import jarvis_grants as G

STORE = G.GrantStore()

PLAN_ACTION = "github_plan"
TRUSTED_ACTION = "github_trusted_mode"
#: One window for the whole PC: it is opened in one chat and stopped from any.
WINDOW = "owner"
SECONDS = 3600
#: The apps' event stream has to have been read this recently. Its server side
#: comes back at least every few seconds while an app is connected.
FRESH_SECONDS = 60.0
#: How each covered write ends its line in the answer.
TRUSTED_MARK = " - trusted mode."
PLAN_MARK = " - on the plan you approved."

_LOCK = threading.RLock()
_DONE: list = []            # what the open window did, newest last
_ENDED: dict = {}           # the last window's summary, for the apps and the chat
_PLANS: dict = {}           # job id -> the lines of its approved plan
_STOPS = [0]                # counts stops; a plan card drawn before one is dead
_OPENING = {"card": False, "withdrawn": False}
_TIMER: list = []


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clock(when: datetime) -> str:
    return when.astimezone().strftime("%H:%M")


# --------------------------------------------------------------------------
#   What is true right now
# --------------------------------------------------------------------------

def stream_fresh() -> bool:
    """Whether an app has been reading the event stream just now.

    With nobody reading it, nobody is being shown what a window is doing, which
    is what "stale" means here. Fails closed."""
    try:
        import jarvis_events
        seen = float(getattr(jarvis_events.BUS, "last_wait", 0.0) or 0.0)
    except Exception:                                   # noqa: BLE001
        return False
    return seen > 0 and (time.monotonic() - seen) <= FRESH_SECONDS


def lockdown_on() -> bool:
    try:
        import jarvis_asks_first
        return bool(jarvis_asks_first.lockdown_on())
    except Exception:                                   # noqa: BLE001
        return True                                     # cannot tell: ask


def pending_cards() -> tuple:
    """The ids of the cards already waiting for a person."""
    try:
        import jarvis_gate
        return tuple(str(r.get("id")) for r in jarvis_gate.pending() if r.get("id"))
    except Exception:                                   # noqa: BLE001
        return ("unreadable",)


# --------------------------------------------------------------------------
#   One prepared GitHub request -> the write it is
# --------------------------------------------------------------------------

#: The words for each kind of write, on the plan card and in the record.
KINDS = {
    "comment": ("github_comment", True),
    "open_issue": ("github_open_issue", True),
    "rerun": ("github_rerun_workflow", True),
    "merge": ("github_merge_pr", True),
    "prepare_fix": ("github_fix_and_push", True),
    "edit_file": ("github_fix_write", False),       # local; may repeat
    "push_fix": ("github_fix_and_push", True),
    "prepare_branch": ("github_open_pr", True),
    "open_pr": ("github_open_pr", True),
    "workflow": ("github_workflow", True),
    "labels": ("github_issue_labels", True),
    "edit_pr": ("github_edit_pr", True),
    "review": ("github_pr_review", True),
    "issue_state": ("github_issue_state", True),
}

#: Kinds whose words (or labels, or direction) are part of what the owner said
#: yes to: a plan line has to name them, and the write has to match exactly.
TEXT_KINDS = ("comment", "open_issue", "review", "edit_pr", "open_pr", "labels",
              "issue_state", "workflow")

_NEEDS = {
    "labels": "the labels it changes (`add` and/or `remove`)",
    "issue_state": "which way it goes (`action`: close or reopen)",
    "workflow": "which it does (`action`: cancel or rerun_failed)",
}

_DIFFERENT = {
    "labels": "the labels are different from the ones on the plan card",
    "issue_state": "it goes the other way from the plan card",
    "workflow": "it does something else with the run than the plan card says",
}

_REPO_ASKS = "Creating a repository always asks on its own card."

#: Said at the top of a card a window would otherwise have covered.
SECRET_ASKS = ("Asking by itself: something Atlas read holds what looks like a "
               "password or key, so no earlier yes covers this.")


def _number(value) -> Optional[int]:
    try:
        n = int(str(value).strip().lstrip("#"))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _words(*parts) -> str:
    """The words of a write, with runs of white space made one space."""
    return " ".join(" ".join(str(p or "").split()) for p in parts).strip()


def _labels(value) -> tuple:
    if isinstance(value, str):
        value = [value]
    return tuple(sorted({_words(v) for v in (value or ()) if _words(v)},
                        key=str.casefold))


def _posted(kind: str, title=None, body=None, add=(), remove=(), op="") -> str:
    """What one write says or does, as one string both sides build the same
    way. Title and body are kept apart, so moving words between them differs."""
    if kind in ("comment", "review"):
        return _words(body)
    if kind in ("open_issue", "open_pr", "edit_pr"):
        out = []
        if _words(title):
            out.append("title: " + _words(title))
        # An edit that empties the description is a change the owner must see.
        if _words(body) or (kind == "edit_pr" and body is not None):
            out.append("body: " + _words(body))
        return "\n".join(out)
    if kind == "labels":
        return "\n".join(f"{way}: {', '.join(names).casefold()}"
                         for way, names in (("add", add), ("remove", remove)) if names)
    if kind in ("issue_state", "workflow"):
        return op
    return ""


def _state_word(value) -> str:
    value = str(value or "").strip().lower()
    return {"close": "close", "closed": "close", "reopen": "reopen",
            "open": "reopen"}.get(value, "")


def _target(kind: str, repo: str, number=None, branch: str = "", path: str = "",
            head: str = "") -> dict:
    """The arguments jarvis_grants reads, in ONE shape for both sides: a pull
    request is named by its number, a new branch by its name."""
    args: dict = {"repo": repo}
    n = _number(number)
    if n is not None:
        args["number"] = n
    elif branch and kind in ("edit_file", "push_fix", "prepare_branch", "open_pr"):
        args["branch"] = branch
    if path:
        args["file"] = path
    if kind == "merge" and head:
        args["head_sha"] = head
    return args


def write_of(name: str, args: dict, request: Any) -> Optional[dict]:
    """What one prepared call would write, or None when no window may cover it
    (a read, the checks - which RUN the pull request's code on this PC - a
    conflict merge, or anything this does not know)."""
    if request is None or not str(name or "").startswith("github_"):
        return None
    repo = str(getattr(request, "repo", "") or "")
    number = getattr(request, "number", "")
    branch = str(getattr(request, "head_ref", "") or "")
    args = args or {}
    # A comment, label or edit request keeps its number only in its address, so
    # the planner's own checked argument is it (there is none for a new branch).
    number = number or args.get("number")
    head = path = op = ""
    if name == "github_fix_and_push":
        stage = str(getattr(request, "fix_stage", "") or args.get("stage") or "prepare")
        stage = stage.strip().lower()
        kind = {"prepare": "prepare_fix", "push": "push_fix",
                "write": "edit_file", "edit": "edit_file"}.get(stage)
    elif name == "github_open_pr":
        stage = str(args.get("stage") or getattr(request, "open_stage", "")
                    or "prepare").strip().lower()
        kind = {"prepare": "prepare_branch", "open": "open_pr",
                "write": "edit_file", "edit": "edit_file"}.get(stage)
    else:
        kind = {"github_comment": "comment", "github_open_issue": "open_issue",
                "github_rerun_workflow": "rerun",
                "github_merge_pr": "merge", "github_workflow": "workflow",
                "github_issue_labels": "labels", "github_edit_pr": "edit_pr",
                "github_pr_review": "review",
                "github_issue_state": "issue_state"}.get(name)
    if not kind:
        return None
    body = getattr(request, "body", None) or {}
    if kind == "edit_file":
        path = str(getattr(request, "file_path", "") or args.get("path") or "")
    if kind == "merge":
        head = str(getattr(request, "expected_sha", "") or "")
    if kind == "rerun":
        number = number or args.get("run_id") or args.get("pr")
    if kind == "workflow":
        number = number or args.get("run_id")
    # The words as they will be SENT, taken from the prepared request.
    title = body.get("title", args.get("title"))
    said = body.get("body", args.get("body"))
    if kind == "open_pr":
        title = getattr(request, "pr_title", "") or title
        said = getattr(request, "pr_body", "") or said
    add = _labels(getattr(request, "label_add", None) or args.get("add"))
    remove = _labels(getattr(request, "label_remove", None) or args.get("remove"))
    if kind == "issue_state":
        op = _state_word(getattr(request, "issue_state", "")
                         or args.get("action") or args.get("direction"))
    elif kind == "workflow":
        op = str(getattr(request, "workflow_op", "") or args.get("action")
                 or "").strip().lower()
    event = str(args.get("event") or "").strip()
    out = {"kind": kind, "action": KINDS[kind][0],
           "text": _posted(kind, title, said, add, remove, op),
           "args": _target(kind, repo, number, branch, path, head)}
    if event:
        out["args"]["event"] = event
    return out


def _engine_tool(write: dict) -> tuple:
    """(tool name, args) as jarvis_grants reads them."""
    action = write["action"]
    if action == "github_fix_write":
        return "github_fix_and_push", dict(write["args"], stage="write")
    return action, dict(write["args"])


def _said(write: dict) -> str:
    """One write in plain words, built from its target - never from the model."""
    a, kind = write["args"], write["kind"]
    repo = a.get("repo", "?")
    pr = f"#{a['number']}" if a.get("number") else ""
    branch = a.get("branch", "")
    where = f"pull request {pr}" if pr else f"the new branch {branch}"
    if kind == "push_fix":
        files = write.get("files") or []
        what = f" made to {', '.join(files)}" if files else ""
        return f"Push the new commits{what} to {where} in {repo}"
    if kind == "labels":
        add, remove = write.get("add") or (), write.get("remove") or ()
        parts = ([f"add the label(s) {', '.join(add)}"] if add else []) + \
                ([f"remove the label(s) {', '.join(remove)}"] if remove else [])
        if parts:
            change = " and ".join(parts)
            return f"{change[0].upper()}{change[1:]} on {pr} in {repo}"
        return f"Change the labels on {pr} in {repo}"
    if kind == "issue_state":
        way = {"close": "Close", "reopen": "Reopen"}.get(write.get("op"), "Close or reopen")
        return f"{way} issue {pr} in {repo}"
    if kind == "workflow":
        way = {"cancel": "Cancel run", "rerun_failed": "Re-run the failed jobs of run"}.get(
            write.get("op"), "Cancel or re-run run")
        return f"{way} {pr} in {repo}"
    return {
        "comment": f"Post a comment on {pr} in {repo}",
        "open_issue": f"Open a new issue in {repo}",
        "rerun": f"Re-run checks ({pr}) in {repo}",
        "merge": (f"Merge {pr} in {repo}, only at commit "
                  f"{str(a.get('head_sha', ''))[:7]} and only if the required "
                  f"checks pass"),
        "prepare_fix": f"Copy pull request {pr} in {repo} into a scratch folder on this PC",
        "edit_file": f"Change the file {a.get('file', '?')} in that copy of {where} "
                     f"(the exact lines are written later)",
        "prepare_branch": f"Copy {repo} and make the new branch {branch} on this PC",
        "open_pr": f"Push the new branch {branch} to {repo} and open a pull request",
        "edit_pr": f"Change the title or description of {pr} in {repo}",
        "review": f"Post a review (never an approval) on {pr} in {repo}",
    }[kind]


def _same_target(a: dict, b: dict) -> bool:
    for key in ("repo", "number", "branch", "file", "head_sha", "event"):
        x, y = a.get(key), b.get(key)
        if key in ("repo", "event"):
            x, y = str(x or "").casefold(), str(y or "").casefold()
        if (x or None) != (y or None):
            return False
    return True


# --------------------------------------------------------------------------
#   The plan card
# --------------------------------------------------------------------------

NOT_ON_PLAN = "THIS WAS NOT ON THE PLAN YOU APPROVED. What is new: {why}."


def _plan_lines(writes) -> tuple:
    """(lines, not covered sentences). Raises ValueError with the reason."""
    if not isinstance(writes, list) or not writes:
        raise ValueError("a plan needs a list of the writes the job will make")
    if len(writes) > 12:
        raise ValueError("a plan names at most 12 writes")
    lines: list = []
    later: list = []
    for raw in writes:
        if not isinstance(raw, dict):
            raise ValueError("every write is an object with `do` and `repo`")
        kind = str(raw.get("do") or "").strip().lower()
        if kind == "create_repo":
            if _REPO_ASKS not in later:
                later.append(_REPO_ASKS)
            continue
        if kind not in KINDS:
            raise ValueError(f"{kind!r} is not a write a plan can name; use one of "
                             + ", ".join(sorted(KINDS)))
        repo = str(raw.get("repo") or "").strip()
        files = raw.get("files") or ([raw.get("file")] if raw.get("file") else [""])
        if not isinstance(files, list):
            raise ValueError("`files` is a list of paths")
        for path in (files if kind == "edit_file" else [""]):
            path = str(path or "").strip()
            args = _target(kind, repo, raw.get("number"),
                           str(raw.get("branch") or "").strip(), path,
                           str(raw.get("head_sha") or "").strip())
            if raw.get("event"):
                args["event"] = str(raw["event"]).strip()
            add, remove = _labels(raw.get("add")), _labels(raw.get("remove"))
            op = str(raw.get("action") or "").strip().lower()
            if kind == "issue_state":
                op = _state_word(op)
            elif kind == "workflow" and op not in ("cancel", "rerun_failed"):
                op = ""
            line = {"kind": kind, "action": KINDS[kind][0], "args": args,
                    "text": _posted(kind, raw.get("title"), raw.get("body"),
                                    add, remove, op),
                    "title": _words(raw.get("title")), "body": _words(raw.get("body")),
                    "add": add, "remove": remove, "op": op, "used": False}
            if kind in TEXT_KINDS and not line["text"]:
                needs = _NEEDS.get(kind, "the words it will post (`title` and/or `body`)")
                raise ValueError(f"a {kind} line needs {needs}")
            if kind == "edit_file" and not path:
                raise ValueError("an edit_file line names the files it changes")
            if kind == "merge" and not args.get("head_sha"):
                raise ValueError("a merge line needs the full head_sha it merges")
            # Every line must be something the engine can describe exactly.
            tool, targs = _engine_tool(line)
            try:
                G._target_for(G._action_for(tool, targs), targs)
            except ValueError as exc:
                raise ValueError(f"{kind}: {exc}") from None
            if G._banned_reason(G._action_for(tool, targs), targs):
                raise ValueError(f"{kind} asks for something Atlas never does")
            lines.append(line)
    repos = {ln["args"]["repo"].casefold() for ln in lines}
    if len(repos) > 1:
        raise ValueError("one plan card covers one repository")
    numbers = {ln["args"]["number"] for ln in lines
               if ln["args"].get("number") and ln["kind"] not in ("rerun", "workflow")}
    if len(numbers) > 1:
        raise ValueError("one plan card covers one pull request or issue")
    # A merge after this plan's own push would merge a commit that does not
    # exist yet, so it cannot be pinned: it asks for itself, after the push.
    if any(ln["kind"] == "push_fix" for ln in lines):
        for ln in [ln for ln in lines if ln["kind"] == "merge"]:
            lines.remove(ln)
            later.append(f"Merging #{ln['args'].get('number')} asks again after the "
                         f"push, because the commit will be a new one.")
    if not lines:
        raise ValueError("nothing in that plan can be approved ahead of time"
                         + (". " + _REPO_ASKS if _REPO_ASKS in later else ""))
    files = [ln["args"]["file"] for ln in lines if ln["kind"] == "edit_file"]
    for ln in lines:
        if ln["kind"] == "push_fix":
            ln["files"] = files
    return lines, later


def prepare_plan(args: dict, job: str) -> tuple:
    """(state, card text). A `problem` in the state means: ask nobody."""
    job = str(job or "").strip()
    try:
        if not job:
            raise ValueError("this request carries no chat id")
        lines, later = _plan_lines((args or {}).get("writes"))
    except ValueError as exc:
        return {"problem": str(exc)}, ""
    goal = _words((args or {}).get("job"))[:200] or "a GitHub job"
    card = ["Approve this job's GitHub writes with ONE yes?", "", f"Job: {goal}", ""]
    try:
        import jarvis_github
        if jarvis_github.explain_level() == jarvis_github.EXPLAIN_BEGINNER:
            card[1:1] = ["", "IN PLAIN WORDS: one yes covers the GitHub changes listed "
                             "below, so you are not asked about each one. Anything not "
                             "listed still asks."]
    except Exception:                                   # noqa: BLE001 - older backend
        pass
    with _LOCK:
        live = STORE.get(f"job:{job}", _now()) is not None
        old = list(_PLANS.get(job) or []) if live else []
    if old:
        new = [ln for ln in lines
               if not any(o["kind"] == ln["kind"] and o["text"] == ln["text"]
                          and _same_target(o["args"], ln["args"]) for o in old)]
        card += ["This REPLACES the plan you approved earlier. NEW since then:"]
        card += [f"  + {_said(ln)}" for ln in new] or ["  (nothing)"]
        card += [""]
    card.append("Everything it covers:")
    for i, ln in enumerate(lines, 1):
        card.append(f"{i}. {_said(ln)}")
        if ln["kind"] in ("comment", "review"):
            card.append(f"     Words: {ln['body']}")
        elif ln["kind"] in ("open_issue", "open_pr", "edit_pr"):
            if ln["title"]:
                card.append(f"     Title: {ln['title']}")
            if ln["body"]:
                card.append(f"     Words: {ln['body']}")
            elif ln["kind"] == "edit_pr" and "body: " in ln["text"]:
                card.append("     The description is emptied.")
    card += [""] + later + [
        "Running the repository's own checks always asks for itself.",
        "Each line happens once. Anything not listed here asks on its own card, "
        "and so does everything left if the pull request moves or a check turns "
        "red. It ends after 60 minutes or if Atlas restarts."]
    with _LOCK:
        stops = _STOPS[0]
    return {"job": job, "lines": lines, "stops": stops}, "\n".join(card)


def open_plan(state: dict) -> Optional[str]:
    """Reached ONLY after a person approved the card. The grant id, or None."""
    job, lines = state["job"], state["lines"]
    with _LOCK:
        # "Trusted mode off" or "stop everything" since the card was drawn
        # withdraws it, the same as the trusted mode card.
        if state.get("stops") != _STOPS[0]:
            return None
        STORE.end_job(job)
        targets = []
        for ln in lines:
            a = ln["args"]
            targets.append(G.Target(a["repo"], a.get("number"), a.get("branch"),
                                    a.get("file"), a.get("head_sha")))
        grant = STORE.open_plan(job, {ln["action"] for ln in lines}, targets, _now(),
                                seconds=SECONDS)
        if grant is None:
            return None
        _PLANS[job] = lines
        return grant.grant_id


# --------------------------------------------------------------------------
#   One write, before it is put to anyone
# --------------------------------------------------------------------------

def _merge_state(request: Any) -> tuple:
    """(live head, checks green). ("", False) when GitHub could not say."""
    try:
        import jarvis_github
        return jarvis_github.merge_state(request)
    except Exception:                                   # noqa: BLE001
        return "", False


#: Writes that send words or files out to GitHub.
SENDS_WORDS = frozenset({"comment", "open_issue", "review", "edit_pr", "labels",
                         "issue_state", "push_fix", "open_pr"})
PRIVATE_ASKS = ("Atlas has read something of yours that is not GitHub in this "
                "chat, so anything that sends words still asks.")
OUTSIDE_MERGE_ASKS = ("Something Atlas read came from outside, and you did not ask "
                      "to merge this one, so it asks.")


def consider(name: str, args: dict, request: Any, tier: str, job: str,
             secret: bool = False, private: bool = False, mine: bool = False,
             asked_merge: bool = True, outside: bool = False) -> dict:
    """Whether this prepared call may run without its own card: a plan or
    trusted window, the job the owner approved in one card, or their "skip
    cards for low-risk steps" setting. `private`: this turn read something of
    the owner's that is not GitHub, so words going out ask again."""
    got = _consider_windows(name, args, request, tier, job, secret, mine,
                            asked_merge or not outside)
    if got["run"]:
        return got
    for check in (_job_cover, _low_risk):
        more = check(name, args, request, tier, job, secret, private or mine)
        if more:
            return more
    return got


def _consider_windows(name: str, args: dict, request: Any, tier: str, job: str,
                      secret: bool = False, mine: bool = False,
                      may_merge: bool = True) -> dict:
    """Whether an open window covers this prepared call.

    -> {"run": True, "grant_id", "line"} to run with no card, or
       {"run": False, "new": sentence-or-""} to raise the ordinary card, with
       `new` to put at the top of it when an approved plan did not name it.

    `secret`: this turn read what looks like a password or key. That warning is
    printed on a card, so no window may cover a write and skip it.

    `mine`: this chat read something of the owner's that is not GitHub, so the
    trusted hour may not send words. `may_merge` False: outside text was read
    and the owner did not ask for this merge, so the hour may not merge. A plan
    card showed a comment's or title's exact words, so it still covers those;
    it showed only file names for a push or a new pull request, so `mine` holds
    those under a plan too."""
    no = {"run": False, "new": ""}
    write = write_of(name, args, request)
    now = _now()
    job = str(job or "").strip()
    with _LOCK:
        window = STORE.get(f"chat:{WINDOW}", now)
        plan = STORE.get(f"job:{job}", now) if job else None
    if window is None:
        tick()
    if window is None and plan is None:
        if job in _PLANS and str(name).startswith("github_"):
            return {"run": False, "new": NOT_ON_PLAN.format(
                why="the approved plan no longer stands, so this write asks by itself")}
        return no
    if write is None:
        if plan is not None and str(name).startswith("github_"):
            return {"run": False,
                    "new": NOT_ON_PLAN.format(why="this step always asks for itself")}
        return no
    if secret:
        return {"run": False, "new": SECRET_ASKS}
    fresh = stream_fresh()
    cards = pending_cards()
    tool, targs = _engine_tool(write)
    if write["kind"] == "merge" and (window is not None or plan is not None):
        live, green = _merge_state(request)
        targs["checks_passed"] = green
    else:
        live, green = "", False
    held = ""
    if window is not None:
        if mine and write["kind"] in SENDS_WORDS:
            held = PRIVATE_ASKS
        elif not may_merge and write["kind"] == "merge":
            held = OUTSIDE_MERGE_ASKS
    if window is not None and not held:
        decision = G.consult(window, tool, targs, now, stream_fresh=fresh, tier=tier,
                             pending_cards=cards, lockdown=lockdown_on())
        if not fresh:
            _end("the event stream went stale")
        elif decision.is_run and not (write["kind"] == "merge"
                                      and live != write["args"].get("head_sha")):
            G.record_action(window, decision.action, carded=(tier == "ask"))
            return {"run": True, "grant_id": window.grant_id,
                    "line": _said(write) + TRUSTED_MARK, "kind": write["kind"]}
    if plan is None:
        return {"run": False, "new": held} if held else no
    if mine and write["kind"] in ("push_fix", "open_pr"):
        return {"run": False, "new": PRIVATE_ASKS}
    why = ""
    lines = _PLANS.get(job) or []
    named_here = [ln for ln in lines if ln["kind"] == write["kind"]
                  and _same_target(ln["args"], write["args"])]
    # Several lines can name the same target (two comments): the one with these
    # words and not yet done is the one this is.
    line = next((ln for ln in named_here
                 if ln["text"] == write["text"]
                 and not (ln["used"] and KINDS[write["kind"]][1])),
                named_here[0] if named_here else None)
    if line is None:
        other_file = (write["kind"] == "edit_file"
                      and any(ln["kind"] == "edit_file" for ln in lines))
        named = {ln["args"].get("number") for ln in lines if ln["args"].get("number")}
        number = write["args"].get("number")
        why = _said(write)
        if other_file:
            G.void(plan, "file_not_named")
        elif (number and named and number not in named
                and write["kind"] not in ("rerun", "workflow")):
            G.void(plan, "second_pr")
    elif line["used"] and KINDS[write["kind"]][1]:
        why = "doing this a second time: " + _said(write)
    elif write["text"] != line["text"]:
        why = _DIFFERENT.get(write["kind"],
                             "the words are different from the ones on the plan card")
    elif write["kind"] == "merge" and live and live != write["args"].get("head_sha"):
        G.void(plan, "head_moved")
        why = "the pull request has new commits since the plan card"
    elif write["kind"] == "merge" and not green:
        G.void(plan, "check_red")
        why = "a required check is not passing"
    if why:
        return {"run": False, "new": NOT_ON_PLAN.format(why=why)}
    if tier != "ask":
        return no
    decision = G.consult(plan, tool, targs, now, stream_fresh=fresh, tier=tier,
                         pending_cards=cards, lockdown=lockdown_on())
    if not decision.is_run:
        return {"run": False, "new": NOT_ON_PLAN.format(why=decision.reason)
                if plan.is_closed else ""}
    G.record_action(plan, decision.action, carded=True)
    line["used"] = True
    return {"run": True, "grant_id": plan.grant_id, "kind": write["kind"],
            "line": _said(line) + PLAN_MARK}


# --------------------------------------------------------------------------
#   The owner's three loosenings (2026-12-26: "All three, off to start")
# --------------------------------------------------------------------------
#
# Settings in jarvis_github's prefs file, each off until the owner turns it on.
# Turning one ON is one card (below); turning it OFF is instant. They never
# cover a merge, a new repository, changing an existing test, a conflict merge,
# or anything read back as secret.

JOB_MARK = " - part of the job you approved."
SKIP_MARK = " - no card, by your setting."
JOB_SECONDS = 3600
_JOBS: dict = {}            # conversation -> the one job approved there


def _gh_switch(name: str) -> bool:
    try:
        import jarvis_github
        return jarvis_github.switch_on(name)
    except Exception:                                   # noqa: BLE001
        return False                                    # cannot tell: ask


def _may_skip(tier: str, secret: bool) -> bool:
    """The things that are true for every card-less run of either setting."""
    return (tier == "ask" and not secret and not lockdown_on()
            and stream_fresh())


def _is_draft(args: dict, request: Any) -> bool:
    body = getattr(request, "body", None) or {}
    return body.get("draft", args.get("draft")) is True


def _rerun_is_safe(request: Any) -> bool:
    """Whether the run behind this call is one a re-run cannot publish or
    release from. Asked of GitHub at the moment of the yes-less run."""
    try:
        import jarvis_github
        return jarvis_github.rerun_is_safe(
            str(getattr(request, "repo", "") or ""),
            str(getattr(request, "number", "") or ""))
    except Exception:                                   # noqa: BLE001
        return False                                    # cannot tell: ask


def _low_risk(name: str, args: dict, request: Any, tier: str, job: str,
              secret: bool, private: bool) -> Optional[dict]:
    """Re-running a test, or opening a draft pull request (nothing is merged)."""
    if not _gh_switch("skip_low_risk") or not _may_skip(tier, secret):
        return None
    write = write_of(name, args, request)
    if write is None:
        return None
    op = str(getattr(request, "workflow_op", "") or (args or {}).get("action")
             or "").strip().lower()
    write["op"] = op
    rerun = (write["kind"] == "rerun"
             or (write["kind"] == "workflow" and op == "rerun_failed"))
    draft = write["kind"] == "open_pr" and _is_draft(args or {}, request)
    if draft:
        # Its title and body are public words written by the model, so a turn
        # that read anything private asks as usual.
        if private:
            return None
    elif not rerun or not _rerun_is_safe(request):
        return None
    return {"run": True, "grant_id": "skip-low-risk", "kind": write["kind"],
            "line": _said(write) + SKIP_MARK}


def _merges_itself(repo: str) -> bool:
    try:
        import jarvis_github
        return str(repo).casefold() in {r.casefold()
                                        for r in jarvis_github.auto_merge_repos()}
    except Exception:                                   # noqa: BLE001
        return True                                     # cannot tell: warn


def job_lines(name: str, request: Any) -> str:
    """What to add to a "prepare" card when one card may cover the whole job.
    "" when the setting is off or this is not the first step of a job."""
    if not _gh_switch("job_card") or lockdown_on():
        return ""
    stage = str(getattr(request, "fix_stage", "") or "") if name == \
        "github_fix_and_push" else (
            str(getattr(request, "open_stage", "") or "")
            if name == "github_open_pr" else "")
    if stage != "prepare":
        return ""
    repo = str(getattr(request, "repo", "") or "")
    number = str(getattr(request, "number", "") or "")
    where = (f"pull request #{number} in {repo}" if number else
             f"the new branch {getattr(request, 'head_ref', '')} in {repo}")
    steps = ("change files in Atlas's copy, run the project's checks there (only "
             "inside the locked box; without it they still ask), and push"
             + ("" if number else
                " and open the pull request as a draft") )
    merges = "It never merges."
    if number and _merges_itself(repo):
        merges = ("Merging by itself is on for this project, so what Atlas pushes "
                  "can reach the main branch once its checks pass.")
    return ("ONE CARD FOR THE WHOLE JOB (your setting): a yes also lets Atlas "
            f"{steps}, for {where} only, without more cards, for up to 60 "
            f"minutes. {merges} Changing an existing test or the files that set "
            "up GitHub's own runs asks again, and "
            "so does anything else. Say 'stop the GitHub job' to end it early.")


def open_job(job: str, name: str, args: dict, request: Any) -> bool:
    """A person approved a card that carried job_lines(): remember the job."""
    job = str(job or "").strip()
    if not job or not job_lines(name, request):
        return False
    number = str(getattr(request, "number", "") or "")
    with _LOCK:
        _JOBS[job] = {"repo": str(getattr(request, "repo", "") or ""),
                      "number": number,
                      "branch": "" if number else
                                str(getattr(request, "head_ref", "") or ""),
                      "until": _now() + timedelta(seconds=JOB_SECONDS),
                      "done": []}
    return True


def _is_ci_setup(path) -> bool:
    """The files that say what GitHub runs for a project (.github/). Changing
    one can reach the project's secrets, so it always asks."""
    parts = str(path or "").replace("\\", "/").casefold().split("/")
    return ".github" in parts


def _job_cover(name: str, args: dict, request: Any, tier: str, job: str,
               secret: bool, private: bool) -> Optional[dict]:
    """A later step of the job approved in one card, on the same target."""
    job = str(job or "").strip()
    with _LOCK:
        held = _JOBS.get(job)
    if held is None or name not in ("github_fix_and_push", "github_open_pr"):
        return None
    if _now() >= held["until"] or not _gh_switch("job_card"):
        with _LOCK:
            _JOBS.pop(job, None)
        return None
    if not _may_skip(tier, secret):
        return None
    repo = str(getattr(request, "repo", "") or "")
    number = str(getattr(request, "number", "") or "")
    branch = str(getattr(request, "head_ref", "") or "")
    if repo.casefold() != held["repo"].casefold() or number != held["number"] \
            or (not number and branch != held["branch"]):
        return None
    write = write_of(name, args, request)
    if write is None:
        # The checks run the project's code on this PC, so they are covered only
        # when the card said the locked box runs them.
        if (str(getattr(request, "fix_stage", "") or "") != "check"
                or getattr(request, "check_boxed", False) is not True):
            return None
        where = f"pull request #{number}" if number else f"the new branch {branch}"
        return {"run": True, "grant_id": "job-card", "kind": "check",
                "line": f"Ran the checks on {where} in {repo}{JOB_MARK}"}
    kind = write["kind"]
    if kind == "edit_file" and (getattr(request, "test_change", False)
                                or _is_ci_setup(getattr(request, "file_path", "")
                                                or (args or {}).get("path"))):
        return None
    if kind in ("push_fix", "open_pr") and private:
        return None
    if kind == "open_pr" and not _is_draft(args or {}, request):
        return None
    if kind not in ("edit_file", "push_fix", "open_pr"):
        return None
    write.setdefault("op", "")
    return {"run": True, "grant_id": "job-card", "kind": kind,
            "line": _said(write) + JOB_MARK}


def end_jobs(why: str = "") -> int:
    """Forget every approved job. How many there were."""
    with _LOCK:
        n = len(_JOBS)
        _JOBS.clear()
    return n


def stop_job() -> str:
    if end_jobs("you said to stop"):
        return "The GitHub job is ended. Each step asks by itself again."
    return "There is no approved GitHub job running."


SWITCH_WORDS = {
    "job_card": (
        "one card for a whole GitHub job",
        "Turn on ONE CARD FOR A WHOLE GITHUB JOB?\n\n"
        "Today each step of fixing something on GitHub asks you on its own card. "
        "With this on, the first card of a job can also approve the steps after "
        "it: changing files in Atlas's copy, running the project's checks (only "
        "inside the locked box), pushing, and opening a draft pull request. It is "
        "for one repository and one pull request or new branch, for up to an "
        "hour, and it never merges. If merging by itself is also on for that "
        "project, a pushed fix can merge once its checks pass. Each step is "
        "still listed as it happens.\n\n"
        "You can turn it off at any time, and it stops at once."),
    "skip_low_risk": (
        "no cards for low-risk GitHub steps",
        "Turn on NO CARDS FOR LOW-RISK GITHUB STEPS?\n\n"
        "With this on, Atlas re-runs a failed check on a pull request from "
        "your own project (never a run on the main branch, which can publish "
        "a release), and opens a DRAFT pull request, without asking. A draft "
        "is a proposal: nothing is merged. "
        "Pushing a draft's branch usually starts the project's tests. A draft "
        "whose words could include something private from the chat still asks. "
        "Each one is listed as it happens.\n\n"
        "You can turn it off at any time, and it stops at once."),
}
MERGE_CARD = (
    "Let pull requests in {repo} MERGE BY THEMSELVES?\n\n"
    "While this is on, about every 10 minutes Atlas looks at {repo} and merges "
    "an open pull request with no card when ALL of these are true: you opened "
    "it, its branch is in {repo} itself (never a copy from someone else), it is "
    "not a draft or on hold, it merges into the main branch, every check on it "
    "has finished and passed (at least one must have passed, not only been "
    "skipped), and GitHub says it can merge. That includes changes Atlas "
    "pushed to your pull requests, but not a batch Atlas combined, which "
    "waits for your own merge card. It works while no app is open, and each merge is listed in your "
    "news. A project with weak tests can merge a broken change. In Atlas's "
    "own project only release notes, roadmap pages and pictures in the docs "
    "merge this way.\n\n"
    "You can turn it off at any time, and it stops at once.\n\n"
    "Repository: {repo}")

_ASKING: dict = {}          # key -> {"withdrawn": bool} while a card waits


def _loosen_key(name: str, repo: str) -> str:
    return f"merge:{repo.casefold()}" if name == "auto_merge" else name


def loosen_waiting(key: str) -> bool:
    """Whether a card to turn this on is waiting. `key`: a switch name, or
    "auto_merge:owner/name"."""
    name, _, repo = str(key).partition(":")
    with _LOCK:
        return _loosen_key(name, repo) in _ASKING


def request_loosen(name: str, on: bool, repo: str = "", *,
                   gate_check: Optional[Callable] = None, here: bool = True,
                   start: Optional[Callable] = None) -> str:
    """Turn one of the three settings on (one card, PC only) or off (at once).
    `name`: job_card, skip_low_risk or auto_merge (which needs `repo`)."""
    try:
        import jarvis_github as GH
    except Exception:                                   # noqa: BLE001
        return "GitHub tools are not installed on this PC."
    repo = str(repo or "").strip().rstrip(".")
    if name == "auto_merge":
        if not _REPO.fullmatch(repo):
            return ("Which project? Say it like this: merge owner/name by "
                    "itself when tests pass.")
        label = f"merging {repo} by itself"
        is_on = repo.casefold() in {r.casefold() for r in GH.auto_merge_repos()}
    elif name in SWITCH_WORDS:
        label = SWITCH_WORDS[name][0]
        is_on = GH.switch_on(name)
    else:
        return "There is no setting like that."
    key = _loosen_key(name, repo)

    def save(value: bool) -> str:
        return (GH.save_auto_merge(repo, value) if name == "auto_merge"
                else GH.save_switch(name, value))

    if not on:
        with _LOCK:
            if key in _ASKING:
                _ASKING[key]["withdrawn"] = True
        if name == "job_card":
            end_jobs("you turned it off")
        problem = save(False)
        if problem:
            return f"I could not turn that off: {problem}."
        return f"Turned off {label}." if is_on else f"Already off: {label}."
    if is_on:
        return f"Already on: {label}."
    if not here:
        return "That can only be turned on from your PC."
    if lockdown_on():
        return "Lockdown is on, so everything asks. It stays off."
    with _LOCK:
        if key in _ASKING:
            return "The card for that is already waiting on your PC."
        state = _ASKING[key] = {"withdrawn": False}

    def ask() -> None:
        try:
            check = gate_check
            if check is None:
                import jarvis_gate
                check = jarvis_gate.check
            card = (MERGE_CARD.format(repo=repo) if name == "auto_merge"
                    else SWITCH_WORDS[name][1])
            v = check("change_own_config", {"text": card, "setting": label}, card)
            yes = (getattr(v, "allowed", False) is True
                   and getattr(v, "outcome", None) == "approved")
            if yes and not state["withdrawn"] and not lockdown_on():
                save(True)
        except Exception:                               # noqa: BLE001 - stays off
            pass
        finally:
            with _LOCK:
                _ASKING.pop(key, None)

    (start or (lambda fn: threading.Thread(target=fn, daemon=True).start()))(ask)
    return ("I have put a card on your PC. It stays off until you approve it.")


def loosen_status() -> str:
    """Which of the three are on, in plain words."""
    try:
        import jarvis_github as GH
        job, skip = GH.switch_on("job_card"), GH.switch_on("skip_low_risk")
        repos = GH.auto_merge_repos()
    except Exception:                                   # noqa: BLE001
        return "GitHub tools are not installed on this PC."
    return "\n".join([
        f"One card for a whole job: {'on' if job else 'off'}.",
        f"No cards for re-running a test or opening a draft: "
        f"{'on' if skip else 'off'}.",
        ("Merging by itself: " + ", ".join(repos) + "." if repos
         else "Merging by itself: off."),
    ])


def did(cover: dict, ok: bool) -> str:
    """After a covered write ran: note it, and give the line for the answer."""
    line = str(cover.get("line") or "")
    if not line:
        return ""
    if not ok:
        line = "Tried, and it did not work: " + line
    if line.endswith(JOB_MARK):
        with _LOCK:
            for held in _JOBS.values():
                held["done"].append(line)
    if line.endswith(TRUSTED_MARK):     # a plan's write is not the window's
        with _LOCK:
            _DONE.append(line[:-len(TRUSTED_MARK)])
        _announce()
    return line


def _announce() -> None:
    """Tell both apps' bar (the "trusted" event). Read from the record."""
    try:
        import jarvis_events
        jarvis_events.BUS.publish("trusted", bar())
    except Exception:                                   # noqa: BLE001
        pass


def bar() -> dict:
    """What the bar shows: the line while it is on, else the last summary.
    Never ends anything, so it is safe to call from anywhere."""
    with _LOCK:
        window = _ENDED.get("_open")
        if window is None or window.is_closed or _now() >= window.expires_at:
            return {"on": False, "line": "", "ended": _ENDED.get("text", ""),
                    "ended_at": _ENDED.get("at", "")}
        n = len(_DONE)
        return {"on": True, "ended": "", "ended_at": "",
                "line": (f"Trusted until {_clock(window.expires_at)} \u00b7 {n} "
                         f"GitHub action{'' if n == 1 else 's'} taken \u00b7 say "
                         f"'trusted mode off'")}


# --------------------------------------------------------------------------
#   Trusted mode: open, ask, close
# --------------------------------------------------------------------------

#: The owner's approved wording (docs/PLAN-CARD-AND-TRUSTED-MODE.md, section 3),
#: plus the one repository the window reaches. Creating a repository was taken
#: out of it by the owner (2026-12-23): it always asks on its own card.
OPEN_CARD = (
    "Trusted for one hour? While it is on, Atlas does GitHub work without asking "
    "each time: merging a pull request, pushing to a pull request's branch, "
    "comments, new issues, re-runs, reviews, labels, PR titles, closing one issue. "
    "Creating a repository always asks by itself. "
    "If Atlas has read something of yours that is not GitHub (mail, files, notes) "
    "in a chat, anything that sends words from it still asks, and so does a merge "
    "you did not ask for after it read outside text. "
    "GitHub only \u2014 nothing else on this PC. It never "
    "approves anything already waiting for you, it ends by itself in 60 minutes or "
    "if Atlas restarts, and it ends the moment you say 'trusted mode off'. Every "
    "action is still listed as it happens. Approve with Windows Hello.\n\n"
    "Repository: {repo}")

_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def _window():
    with _LOCK:
        return STORE.get(f"chat:{WINDOW}", _now())


def request_open(repo: str, *, gate_check: Optional[Callable] = None,
                 here: bool = True, start: Optional[Callable] = None) -> str:
    """Raise the one opening card. Returns the sentence to say now."""
    window = _window()
    if window is not None:
        return f"Trusted mode is already on, until {_clock(window.expires_at)}."
    if not here:
        return "Trusted mode can only be turned on from your PC."
    repo = str(repo or "").strip().rstrip(".")
    if not _REPO.fullmatch(repo):
        return ("Which repository? Say it like this: go trusted for an hour on "
                "owner/name.")
    if lockdown_on():
        return "Lockdown is on, so everything asks. Trusted mode stays off."
    with _LOCK:
        if _OPENING["card"]:
            return "The trusted mode card is already waiting on your PC."
        _OPENING.update(card=True, withdrawn=False)

    def ask() -> None:
        try:
            check = gate_check
            if check is None:
                import jarvis_gate
                check = jarvis_gate.check
            card = OPEN_CARD.format(repo=repo)
            v = check(TRUSTED_ACTION, {"text": card, "repository": repo}, card)
            yes = (getattr(v, "allowed", False) is True
                   and getattr(v, "outcome", None) == "approved")
            if yes and not _OPENING["withdrawn"] and not lockdown_on():
                _open(repo)
        except Exception:                               # noqa: BLE001 - stays off
            pass
        finally:
            _OPENING["card"] = False

    (start or (lambda fn: threading.Thread(target=fn, daemon=True).start()))(ask)
    return ("I have put a card on your PC. Trusted mode is not on until you "
            "approve it.")


def _open(repo: str) -> bool:
    with _LOCK:
        now = _now()
        window = STORE.open_trusted(WINDOW, G.TRUSTED_ALLOWLIST, [G.Target(repo)], now,
                                    seconds=SECONDS, owner_approved=True)
        if window is None:
            return False
        _DONE.clear()
        _ENDED.clear()
        _ENDED["_open"] = window
        timer = threading.Timer(SECONDS + 1, tick)
        timer.daemon = True
        timer.start()
        _TIMER[:] = [timer]
    _announce()
    return True


def summary(why: str, when: datetime, done: list) -> str:
    head = f"Trusted mode ended at {_clock(when)} ({why})."
    if not done:
        return head + " Nothing was done with it."
    count = "One action" if len(done) == 1 else f"{len(done)} actions"
    return "\n".join([head + f" {count}:"] + [f"- {line}" for line in done])


def _end(why: str, state: str = "closed") -> str:
    """Close the window, if one is open, and keep its summary. "" if none."""
    with _LOCK:
        window = _ENDED.pop("_open", None)
        if window is None:
            return ""
        G.close_window(window, why, state=state)
        STORE.revoke(WINDOW)
        now = _now()
        text = summary(why, min(now, window.expires_at), list(_DONE))
        _ENDED.update(text=text, at=now.isoformat(timespec="seconds"))
        _DONE.clear()
        for timer in _TIMER:
            timer.cancel()
        _TIMER.clear()
    _announce()
    try:
        import jarvis_gate
        jarvis_gate._push("Trusted mode ended", text.splitlines()[0])
    except Exception:                                   # noqa: BLE001
        pass
    return text


def tick() -> None:
    """End a window whose hour is up, whose feed went stale, or was closed."""
    with _LOCK:
        window = _ENDED.get("_open")
    if window is None:
        return
    if _now() >= window.expires_at:
        _end("hour up", "expired")
    elif window.is_closed:
        _end(window.closed_reason or "closed")


def stale() -> None:
    """The event stream told an app it had fallen behind (jarvis_events.py)."""
    _end("the event stream went stale", "stale")


PLANS_ENDED = ("The GitHub plan you approved is ended too; each write asks by "
               "itself again.")


def end_plans(why: str) -> int:
    """End every approved plan and job, and any plan card still waiting. How
    many live plans and jobs there were."""
    ended = end_jobs(why)
    with _LOCK:
        _STOPS[0] += 1
        now = _now()
        for job in list(_PLANS):
            grant = STORE.get(f"job:{job}", now)
            if grant is None:
                continue
            G.close_window(grant, why, state="revoked")
            STORE.end_job(job)
            ended += 1
    return ended


def stop() -> str:
    """"Trusted mode off": at once, no card, from anywhere. Approved plans end
    with it."""
    with _LOCK:
        _OPENING["withdrawn"] = True
    plans = end_plans("you said 'trusted mode off'")
    said = _end("you said 'trusted mode off'", "revoked") or "Trusted mode is off."
    return f"{said}\n{PLANS_ENDED}" if plans else said


def status() -> dict:
    """For the bar in both apps, read from the record."""
    tick()
    window = _window()
    if window is not None and not stream_fresh():
        _end("the event stream went stale", "stale")
        window = None
    if window is None:
        return {"on": False, "ended": _ENDED.get("text", ""),
                "ended_at": _ENDED.get("at", ""), "line": ""}
    n = len(_DONE)
    until = _clock(window.expires_at)
    return {"on": True, "until": until, "actions": n,
            "line": (f"Trusted until {until} \u00b7 {n} GitHub "
                     f"action{'' if n == 1 else 's'} taken \u00b7 say "
                     f"'trusted mode off'"),
            "ended": "", "ended_at": ""}


def asked(how_long: bool = False) -> str:
    """"Is trusted mode on?" / "how long has trusted mode got?"."""
    tick()
    window = _window()
    if window is None:
        return "No, trusted mode is off."
    until = _clock(window.expires_at)
    if how_long:
        left = max(1, int((window.expires_at - _now()).total_seconds() // 60))
        return f"{left} minutes, until {until}."
    n = len(_DONE)
    return f"Yes - until {until}, {n} GitHub action{'' if n == 1 else 's'} taken."
