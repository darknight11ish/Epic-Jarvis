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
from datetime import datetime, timezone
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

_LOCK = threading.RLock()
_DONE: list = []            # what the open window did, newest last
_ENDED: dict = {}           # the last window's summary, for the apps and the chat
_PLANS: dict = {}           # job id -> the lines of its approved plan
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
    "create_repo": ("github_create_repo", True),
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

#: Kinds whose words are part of what the owner said yes to.
TEXT_KINDS = ("comment", "open_issue", "review", "edit_pr")


def _number(value) -> Optional[int]:
    try:
        n = int(str(value).strip().lstrip("#"))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _words(*parts) -> str:
    """The words of a write, with runs of white space made one space."""
    return " ".join(" ".join(str(p or "").split()) for p in parts).strip()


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
    text = head = path = ""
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
                "github_rerun_workflow": "rerun", "github_create_repo": "create_repo",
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
    if kind in ("comment", "review"):
        text = _words(body.get("body") or args.get("body"))
    elif kind == "open_issue":
        text = _words(args.get("title"), args.get("body"))
    elif kind == "edit_pr":
        text = _words(args.get("title"), args.get("body"))
    if kind == "rerun":
        number = number or args.get("run_id") or args.get("pr")
    if kind == "workflow":
        number = number or args.get("run_id")
    if kind == "create_repo" and "/" not in repo:
        repo = "your-account/" + str(args.get("name") or "new-repository")
    event = str(args.get("event") or "").strip()
    out = {"kind": kind, "action": KINDS[kind][0], "text": text,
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
    return {
        "comment": f"Post a comment on {pr} in {repo}",
        "open_issue": f"Open a new issue in {repo}",
        "rerun": f"Re-run checks ({pr}) in {repo}",
        "create_repo": f"Create the empty repository {repo}",
        "merge": (f"Merge {pr} in {repo}, only at commit "
                  f"{str(a.get('head_sha', ''))[:7]} and only if the required "
                  f"checks pass"),
        "prepare_fix": f"Copy pull request {pr} in {repo} into a scratch folder on this PC",
        "edit_file": f"Change the file {a.get('file', '?')} in that copy of {where} "
                     f"(the exact lines are written later)",
        "push_fix": f"Push the changes to {where} in {repo}",
        "prepare_branch": f"Copy {repo} and make the new branch {branch} on this PC",
        "open_pr": f"Push the new branch {branch} to {repo} and open a pull request",
        "workflow": f"Cancel or re-run run {pr} in {repo}",
        "labels": f"Change the labels on {pr} in {repo}",
        "edit_pr": f"Change the title or description of {pr} in {repo}",
        "review": f"Post a review (never an approval) on {pr} in {repo}",
        "issue_state": f"Close or reopen issue {pr} in {repo}",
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
        if kind not in KINDS:
            raise ValueError(f"{kind!r} is not a write a plan can name; use one of "
                             + ", ".join(sorted(KINDS)))
        repo = str(raw.get("repo") or "").strip()
        if kind == "create_repo" and "/" not in repo:
            repo = "your-account/" + (repo or "new-repository")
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
            line = {"kind": kind, "action": KINDS[kind][0], "args": args,
                    "text": _words(raw.get("title"), raw.get("body")), "used": False}
            if kind in TEXT_KINDS and not line["text"]:
                raise ValueError(f"a {kind} line needs the words it will post "
                                 f"(`title` and/or `body`)")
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
        raise ValueError("nothing in that plan can be approved ahead of time")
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
        if ln["text"]:
            card.append(f"     Words: {ln['text']}")
    card += [""] + later + [
        "Running the repository's own checks always asks for itself.",
        "Each line happens once. Anything not listed here asks on its own card, "
        "and so does everything left if the pull request moves or a check turns "
        "red. It ends after 60 minutes or if Jarvis restarts."]
    return {"job": job, "lines": lines}, "\n".join(card)


def open_plan(state: dict) -> Optional[str]:
    """Reached ONLY after a person approved the card. The grant id, or None."""
    job, lines = state["job"], state["lines"]
    with _LOCK:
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


def consider(name: str, args: dict, request: Any, tier: str, job: str) -> dict:
    """Whether an open window covers this prepared call.

    -> {"run": True, "grant_id", "line"} to run with no card, or
       {"run": False, "new": sentence-or-""} to raise the ordinary card, with
       `new` to put at the top of it when an approved plan did not name it."""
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
    fresh = stream_fresh()
    cards = pending_cards()
    tool, targs = _engine_tool(write)
    if write["kind"] == "merge" and (window is not None or plan is not None):
        live, green = _merge_state(request)
        targs["checks_passed"] = green
    else:
        live, green = "", False
    if window is not None:
        decision = G.consult(window, tool, targs, now, stream_fresh=fresh, tier=tier,
                             pending_cards=cards, lockdown=lockdown_on())
        if not fresh:
            _end("the event stream went stale")
        elif decision.is_run and not (write["kind"] == "merge"
                                      and live != write["args"].get("head_sha")):
            G.record_action(window, decision.action, carded=(tier == "ask"))
            return {"run": True, "grant_id": window.grant_id,
                    "line": _said(write) + " - trusted mode.", "kind": write["kind"]}
    if plan is None:
        return no
    why = ""
    lines = _PLANS.get(job) or []
    named_here = [ln for ln in lines if ln["kind"] == write["kind"]
                  and _same_target(ln["args"], write["args"])]
    # Several lines can name the same target (two comments): the one with these
    # words and not yet done is the one this is.
    line = next((ln for ln in named_here
                 if (not ln["text"] or ln["text"] == write["text"])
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
    elif line["text"] and write["text"] != line["text"]:
        why = "the words are different from the ones on the plan card"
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
    return {"run": True, "grant_id": plan.grant_id, "line": "", "kind": write["kind"]}


def did(cover: dict, ok: bool) -> str:
    """After a covered write ran: note it, and give the line for the answer."""
    line = str(cover.get("line") or "")
    if not line:
        return ""
    if not ok:
        line = "Tried, and it did not work: " + line
    with _LOCK:
        _DONE.append(line.replace(" - trusted mode.", ""))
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
#: plus the one repository the window reaches.
OPEN_CARD = (
    "Trusted for one hour? While it is on, Jarvis does GitHub work without asking "
    "each time: merging a pull request, pushing to a pull request's branch, "
    "comments, new issues, re-runs, reviews, labels, PR titles, closing one issue, "
    "creating an empty repo. GitHub only \u2014 nothing else on this PC. It never "
    "approves anything already waiting for you, it ends by itself in 60 minutes or "
    "if Jarvis restarts, and it ends the moment you say 'trusted mode off'. Every "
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


def stop() -> str:
    """"Trusted mode off": at once, no card, from anywhere."""
    with _LOCK:
        _OPENING["withdrawn"] = True
    return _end("you said 'trusted mode off'", "revoked") or "Trusted mode is off."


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
