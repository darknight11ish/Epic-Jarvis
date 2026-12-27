"""jarvis_post_drafts.py - a Facebook post Atlas keeps ready and reminds the
owner to make (the owner's "All of the above", 2026-12-26: "Facebook draft and
reminder").

NEW MODULE, shipped whole. NO ROUTE, NO PATCH, NO NEW SCREEN, and ATLAS POSTS
NOTHING. Meta removed the way for an app to post into a group (the Groups API,
April 2024), and a program clicking through Facebook for the owner is
automation its terms do not allow without permission. So the owner keeps the
last step: Atlas keeps the words (and the picture's name), sets an ordinary
reminder, and hands the words back on their own so the Copy button takes
exactly the post.

WHAT THE OWNER CAN SAY
    draft a facebook post for Garden Club on Saturday at 10: Plant sale Sunday!
    (ask Atlas to write one, then) save that as a facebook post for Garden Club
        tomorrow at 9
    ... with picture plants.jpg / with picture "C:\\Users\\me\\Pictures\\a b.jpg"
    ... https://www.facebook.com/groups/... (the reminder's Open button on the PC)
    show my Garden Club post / what facebook posts do I have
    change the Garden Club post to: ...   (or "... to say ...", as Atlas Live hears it)
    rename the Garden Club post to Garden Society
    move the Garden Club post to Sunday at 9
    I posted the Garden Club post / delete the Garden Club post

The reminder is one ordinary reminder on the one scheduler (no card, deleted at
once), so both apps already show it under Coming up. A group web address or a
picture in a listed folder becomes its Open button, which only opens when the
owner presses it.

WHAT IS KEPT: `post-drafts.db` in the Jarvis settings folder
(JARVIS_POSTS_DB overrides it for the tests), part of the encrypted backup.
Nothing is sent anywhere and nothing is learned as memory.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

import jarvis_sqlite

try:
    import jarvis_framework as fw
except Exception:                                            # noqa: BLE001
    fw = None

MAX_POSTS = 60
MAX_TEXT = 5000
MAX_GROUP = 60

_LOCK = threading.RLock()


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:                                    # noqa: BLE001
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def db_path() -> Path:
    env = os.environ.get("JARVIS_POSTS_DB")
    return Path(env) if env else _config_dir() / "post-drafts.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id      TEXT PRIMARY KEY,
    grp     TEXT NOT NULL,
    body    TEXT NOT NULL,
    picture TEXT NOT NULL DEFAULT '',
    url     TEXT NOT NULL DEFAULT '',
    due     REAL,
    rule    TEXT NOT NULL DEFAULT '',
    job     TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL,
    changed REAL NOT NULL
);
"""


def _migrate(c) -> None:
    c.executescript(_SCHEMA)


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    jarvis_sqlite.ensure_schema(path, _migrate)
    c = jarvis_sqlite.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def _audit(event: str, detail: dict) -> None:
    """Ids only - never a group's name or a post's words."""
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:                                        # noqa: BLE001
        pass


def _scheduler(sched=None):
    if sched is not None:
        return sched
    try:
        import jarvis_schedule
        return jarvis_schedule.get()
    except Exception:                                        # noqa: BLE001
        return None


# --------------------------------------------------------------------------
#   The drafts
# --------------------------------------------------------------------------

def list_all() -> list:
    if not db_path().exists():
        return []
    with _LOCK, _connect() as c:
        rows = c.execute("SELECT * FROM posts ORDER BY COALESCE(due, 9e18), created").fetchall()
    return [dict(r) for r in rows]


def _plain(group: str) -> str:
    out = " ".join(str(group or "").casefold().split())
    out = re.sub(r"^(?:my|the)\s+", "", out)
    return re.sub(r"\s+(?:facebook|fb|group)$", "", out)


def find(group: str) -> Optional[dict]:
    """The one draft a group's name means; "facebook" means the only one."""
    posts = list_all()
    want = _plain(group)
    if want in ("facebook", "fb", "facebook group", "group"):
        return posts[0] if len(posts) == 1 else None
    exact = [p for p in posts if _plain(p["grp"]) == want]
    if exact:
        return exact[0]
    part = [p for p in posts
            if re.search(rf"(?<!\w){re.escape(want)}(?!\w)", _plain(p["grp"]))]
    return part[0] if len(part) == 1 else None


def _save(post: dict) -> None:
    keys = list(post)
    with _LOCK, _connect() as c:
        c.execute(f"INSERT OR REPLACE INTO posts ({', '.join(keys)}) "
                  f"VALUES ({', '.join('?' for _ in keys)})", [post[k] for k in keys])
        c.commit()


def reminder_text(post: dict) -> str:
    group = post["grp"]
    out = (f"Time to post in {group}. Say \"show my {group} post\", copy it and paste "
           "it into Facebook.")
    if post.get("picture"):
        name = re.split(r"[\\/]", post["picture"])[-1][:60]
        out += f" Picture: {name}."
    return out


def _action(post: dict) -> Optional[dict]:
    """The reminder's Open button: the group's page, else the picture."""
    if post.get("url"):
        return {"kind": "open-webpage", "url": post["url"]}
    if post.get("picture"):
        return {"kind": "open-file", "path": post["picture"]}
    return None


def _drop_job(post: dict, sched) -> None:
    if post.get("job") and sched is not None:
        try:
            sched.act(str(post["job"]), "delete")
        except Exception:                                    # noqa: BLE001
            pass


def _set_job(post: dict, sched) -> str:
    """The reminder for one draft; "" when there is no time or it was refused.
    An Open button the scheduler will not accept (a picture outside the listed
    folders) is left off rather than losing the reminder."""
    if sched is None or not (post.get("due") or post.get("rule")):
        return ""
    text = reminder_text(post)
    for action in (_action(post), None):
        try:
            if post.get("rule"):
                job = sched.add_repeat("reminder", json.loads(post["rule"]), text=text,
                                       source="app", action=action)
            else:
                job = sched.add_at("reminder", post["due"], text=text, source="app",
                                   action=action)
            return str(job.get("id") or "")
        except ValueError:
            continue
        except Exception:                                    # noqa: BLE001
            return ""
    return ""


def add(fields: dict, *, sched=None, now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    with _LOCK:
        if len(list_all()) >= MAX_POSTS:
            raise OverflowError(f"there are already {MAX_POSTS} drafts - delete some first")
        post = {"id": uuid.uuid4().hex[:12], "grp": fields["group"],
                "body": fields["body"], "picture": fields.get("picture", ""),
                "url": fields.get("url", ""), "due": fields.get("due"),
                "rule": fields.get("rule", ""), "job": "", "created": now, "changed": now}
        sched = _scheduler(sched)
        post["job"] = _set_job(post, sched)
        try:
            _save(post)
        except Exception:
            _drop_job(post, sched)
            raise
    _audit("posts.add", {"id": post["id"]})
    return post


def update(post: dict, changes: dict, *, sched=None, now: Optional[float] = None) -> dict:
    new = dict(post, **changes, changed=time.time() if now is None else now)
    if any(new[k] != post[k] for k in ("grp", "picture", "url", "due", "rule")):
        sched = _scheduler(sched)
        _drop_job(post, sched)
        new["job"] = _set_job(new, sched)
    _save(new)
    _audit("posts.update", {"id": new["id"]})
    return new


def remove(post: dict, *, sched=None) -> None:
    _drop_job(post, _scheduler(sched))
    with _LOCK, _connect() as c:
        c.execute("DELETE FROM posts WHERE id = ?", (post["id"],))
        c.commit()
    _audit("posts.remove", {"id": post["id"]})


# --------------------------------------------------------------------------
#   Reading a sentence
# --------------------------------------------------------------------------

_LEADIN = re.compile(r"^(?:(?:hey\s+)?(?:atlas|jarvis)[,:]?\s+|(?:please|can you|could you|"
                     r"would you|ok|okay)[,]?\s+)+", re.I)
_FB = r"(?:facebook|fb)"
_POST = r"(?:post|draft)"
#: A head may hold a time ("18:00"), a drive letter or "https:" - none of them
#: is the colon that starts the post's words.
_HEAD = r"(?P<head>(?:[^:\n]|:(?=\d\d|//|\\))+?)"
#: The colon that does start them.
_COLON = r"\s*:(?!\d|//|\\)\s*"


def _rx(pattern: str):
    return re.compile(pattern, re.I | re.S)


_PHRASES = (
    ("new", _rx(rf"(?:draft|schedule|set\s+up|save|prepare|keep)\s+(?:a\s+|my\s+|this\s+|the\s+)?"
                rf"{_FB}\s+(?:group\s+)?{_POST}\s+(?:for|to|in)\s+{_HEAD}{_COLON}(?P<body>.+)")),
    ("new", _rx(rf"(?:draft|schedule|set\s+up|save|prepare|keep)\s+(?:a\s+|my\s+|this\s+|the\s+)?"
                rf"{_FB}\s+(?:group\s+)?{_POST}\s+(?:for|to|in)\s+(?P<head>[^:\n]+?),?\s+"
                rf"(?:saying|that\s+says|which\s+says)\s+(?P<body>.+)")),
    ("keep", _rx(rf"(?:save|schedule|keep)\s+(?:that|this|it)\s+as\s+(?:a\s+|my\s+|the\s+)?"
                 rf"{_FB}\s+(?:group\s+)?{_POST}\s+(?:for|to|in)\s+(?P<head>.+)")),
    ("list", _rx(rf"(?:what\s+{_FB}\s+{_POST}s\s+(?:do\s+i\s+have|are\s+waiting)|"
                 rf"(?:show|list)(?:\s+me)?\s+(?:all\s+)?my\s+{_FB}\s+{_POST}s)")),
    ("rename", _rx(rf"rename\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+{_POST}\s+(?:to|as)\s+"
                   rf"(?P<new>[^:\n]{{1,60}})")),
    ("edit", _rx(rf"(?:change|replace|edit|rewrite|update)\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+"
                 rf"{_POST}\s+(?:to\s+say|so\s+(?:that\s+)?it\s+says|to\s+read|to\s+now\s+say)\s+(?P<body>.+)")),
    ("edit", _rx(rf"make\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+{_POST}\s+say\s+(?P<body>.+)")),
    ("move", _rx(rf"(?:move|reschedule|change)\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+"
                 rf"{_POST}\s+to\s+(?P<when>(?!.*:(?!\d))[^\n]{{1,60}})")),
    ("edit", _rx(rf"(?:change|replace|edit|rewrite)\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+"
                 rf"{_POST}(?:'s\s+(?:text|words))?(?:\s+to)?\s*:\s*(?P<body>.+)")),
    ("picture", _rx(rf"(?:add|use|attach)\s+(?:the\s+)?(?:picture|photo|image)\s+(?P<picture>.+?)\s+"
                    rf"(?:to|for|with)\s+(?:the\s+|my\s+)?(?P<group>[^:\n]{{1,60}}?)\s+{_POST}")),
    ("show", _rx(rf"(?:show|read|give)(?:\s+me)?\s+(?:the\s+|my\s+)(?P<group>[^:\n]{{0,60}}?)\s*{_POST}")),
    ("posted", _rx(rf"i(?:'ve|\s+have)?\s+(?:just\s+)?(?:posted|put\s+up|shared)\s+(?:the\s+|my\s+)"
                   rf"(?P<group>[^:\n]{{0,60}}?)\s*{_POST}")),
    ("delete", _rx(rf"(?:delete|remove|cancel|forget)\s+(?:the\s+|my\s+)(?P<group>[^:\n]{{0,60}}?)\s*{_POST}")),
)

_PICTURE = re.compile(r"(?:\s+|,\s*)?\b(?:with|and)\s+(?:the\s+|this\s+|a\s+)?(?:picture|photo|image)"
                      r"\s*[:=]?\s*(?P<path>\"[^\"]+\"|'[^']+'|[a-z]:\\[^,;]+?\.(?:jpe?g|png|gif|webp|heic)|"
                      r"[^\s,;\"']+\.(?:jpe?g|png|gif|webp|heic))", re.I)
_URL = re.compile(r"(?:\s+|,\s*)?(?:\(?\b(?:group|link|page)\s*[:=]?\s*)?"
                  r"(?P<url>https://(?:[a-z0-9-]+\.)?facebook\.com/[^\s,;)]+)\)?", re.I)


def parse(text) -> Optional[dict]:
    """The message as {"op", ...} when it is one of ours, else None. Reads no
    file, so it is safe to try on every message, long ones too."""
    said = str(text or "").strip()
    if not said or len(said) > MAX_TEXT + 600:
        return None
    if "post" not in said.lower() and "draft" not in said.lower():
        return None
    said = _LEADIN.sub("", said)
    for op, pattern in _PHRASES:
        m = pattern.fullmatch(said if op in ("new", "edit") else said.rstrip(" .!?"))
        if m:
            got = {k: (v or "").strip() for k, v in m.groupdict().items()}
            return dict(got, op=op)
    return None


def claims(op: Optional[dict]) -> bool:
    """A new draft is always ours. Everything else only when the draft it
    names is here, so "delete the blog post" goes to whoever had it before."""
    if op is None:
        return False
    kind = op["op"]
    if kind in ("new", "keep"):
        return True
    if kind == "list":
        return bool(list_all())
    group = op.get("group", "")
    if not _plain(group):
        return False          # "delete the post" could be anything at all
    if find(group) is not None:
        return True
    # "show my facebook post" with several waiting: say which there are.
    return kind == "show" and _plain(group) in ("facebook", "fb") and bool(list_all())


# --------------------------------------------------------------------------
#   Times
# --------------------------------------------------------------------------

def read_when(words: str, now: float):
    """The scheduler's own time reader on one phrase; None when it is not one."""
    low = " ".join(str(words or "").lower().replace(",", " ").split())
    if not low:
        return None
    try:
        import jarvis_quick                          # the one time reader
        for said in (low, re.sub(r"^(?:on|for)\s+", "", low)):
            got = jarvis_quick.parse_when(said, now, "reminder")
            if got is not None:
                return got
    except Exception:                                        # noqa: BLE001
        return None
    return None


def read_head(head: str, now: float) -> dict:
    """"Garden Club on Saturday at 10 with picture a.jpg" -> the group, the
    time (or none), the picture and the group's web address."""
    out: dict = {"picture": "", "url": "", "when": None}
    rest = " ".join(str(head).split()).rstrip(" .!?")
    m = _URL.search(rest)
    if m:
        out["url"] = m.group("url").rstrip(".")
        rest = (rest[:m.start()] + rest[m.end():]).strip()
    m = _PICTURE.search(rest)
    if m:
        out["picture"] = m.group("path").strip("\"'")
        rest = (rest[:m.start()] + rest[m.end():]).strip()
    rest = rest.rstrip(" ,.;")
    words = rest.split(" ")
    for i in range(1, len(words)):
        got = read_when(" ".join(words[i:]), now)
        if got is not None:
            out["when"] = got
            words = words[:i]
            break
    group = " ".join(words).strip(" ,;-")
    group = re.sub(r"^(?:the|my)\s+", "", group, flags=re.I)
    group = re.sub(r"\s+(?:(?:facebook|fb)\s+)?group$", "", group, flags=re.I)
    out["group"] = group[:MAX_GROUP].strip()
    return out


def when_words(due: float, now: float) -> str:
    d = _dt.datetime.fromtimestamp(due)
    today = _dt.datetime.fromtimestamp(now).date()
    day = ("today" if d.date() == today else
           "tomorrow" if d.date() == today + _dt.timedelta(days=1) else
           f"on {d:%A} {d.day} {d:%B}")
    return f"{day} at {d:%H:%M}"


def _timing(when) -> Optional[dict]:
    """{"due", "rule"} from a parsed time; None when the time has passed."""
    if when.rule:
        return {"due": None, "rule": json.dumps(when.rule, sort_keys=True)}
    if when.passed or when.at is None:
        return None
    return {"due": float(when.at), "rule": ""}


def _remind_words(post: dict, now: float) -> str:
    if not (post["due"] or post["rule"]):
        return (f"No reminder is set. Say \"move the {post['grp']} post to Saturday at 10\" "
                "for one.")
    if not post["job"]:
        return "I could not set the reminder (the list may be full)."
    if post["rule"]:
        return "I'll remind you each time it comes round. It is under Coming up."
    return f"I'll remind you {when_words(post['due'], now)}. It is under Coming up."


# --------------------------------------------------------------------------
#   What "that" was
# --------------------------------------------------------------------------

def last_reply(messages) -> str:
    """The newest answer in the chat, with its line breaks, cut down to the
    post: a leading "Here's a draft:" line and a closing offer are dropped."""
    msgs = messages.get("messages") if isinstance(messages, dict) else messages
    for m in reversed(msgs if isinstance(msgs, list) else []):
        if not isinstance(m, dict) or m.get("role") != "assistant":
            continue
        content = m.get("content")
        if isinstance(content, list):
            content = "\n".join(str(p.get("text") or "") for p in content
                                if isinstance(p, dict))
        lines = str(content or "").strip().split("\n")
        if len(lines) > 1 and lines[0].rstrip().endswith(":") and len(lines[0]) < 120:
            lines = lines[1:]
        while len(lines) > 1 and (not lines[-1].strip() or re.match(
                r"\s*(?:let me know|want me|would you like|should i|feel free|if you'd like)\b",
                lines[-1], re.I)):
            lines = lines[:-1]
        out = "\n".join(lines).strip()
        if len(out) > 1 and out[0] in "\"“" and out[-1] in "\"”":
            out = out[1:-1].strip()
        return out
    return ""


# --------------------------------------------------------------------------
#   Answering
# --------------------------------------------------------------------------

def _new(op: dict, body: str, sched, now: float) -> str:
    head = read_head(op["head"], now)
    group = head["group"]
    if not group:
        return "Which group is it for? Say: draft a facebook post for Garden Club: your words."
    body = body.strip()
    if not body:
        return "What should the post say?"
    if len(body) > MAX_TEXT:
        return f"That is longer than {MAX_TEXT:,} characters, so I saved nothing."
    old = find(group)
    if old is not None and _plain(old["grp"]) == _plain(group):
        return (f"You already have a draft for {old['grp']}. Say \"change the {old['grp']} "
                f"post to: ...\", or \"delete the {old['grp']} post\" first.")
    timing = {"due": None, "rule": ""}
    if head["when"] is not None:
        timing = _timing(head["when"])
        if timing is None:
            return "That time has already passed, so I saved nothing. Say a later one."
    try:
        post = add(dict(group=group, body=body, picture=head["picture"], url=head["url"],
                        **timing), sched=sched, now=now)
    except OverflowError as exc:
        return f"I did not save it: {exc}."
    out = [f"Saved a post for {group}.", _remind_words(post, now),
           f"I won't post anything: say \"show my {group} post\", copy it and paste it into "
           "Facebook. If you run the group, Facebook may also let you schedule it there."]
    if post["picture"]:
        out.append("Attach the picture yourself when you post.")
    return " ".join(out) + f"\n\nWhat I saved:\n\n{post['body']}"


def _list_words(now: float) -> str:
    posts = list_all()
    if not posts:
        return "You have no Facebook drafts waiting."
    out = [f"Facebook drafts waiting ({len(posts)}):"]
    for p in posts:
        first = " ".join(p["body"].split())
        first = first if len(first) <= 60 else first[:57].rstrip() + "..."
        if p["rule"]:
            when = "repeats"
        elif p["due"]:
            when = when_words(p["due"], now) if p["due"] > now else "reminder has gone off"
        else:
            when = "no reminder"
        out.append(f"- {p['grp']} ({when}): {first}")
    return "\n".join(out)


def run(op: dict, *, sched=None, now: Optional[float] = None, messages=None) -> str:
    """The answer to a message `claims` said is ours."""
    now = time.time() if now is None else now
    sched = _scheduler(sched)
    kind = op["op"]
    if kind == "new":
        return _new(op, op["body"], sched, now)
    if kind == "keep":
        body = last_reply(messages)
        if not body:
            return ("There is no answer just above to save. Ask me to write the post first, "
                    "or say: draft a facebook post for Garden Club: your words.")
        return _new(op, body, sched, now)
    if kind == "list":
        return _list_words(now)
    post = find(op.get("group", ""))
    if post is None:
        return _list_words(now)
    group = post["grp"]
    if kind == "show":
        return post["body"]                  # the post alone, so Copy takes only it
    if kind == "posted":
        if post["rule"]:
            return f"Good. {group} repeats, so I kept the draft and its reminder."
        remove(post, sched=sched)
        return f"Good. I cleared the {group} draft and its reminder."
    if kind == "delete":
        remove(post, sched=sched)
        return f"Deleted the {group} draft and its reminder."
    if kind == "edit":
        body = op["body"].strip()
        if not body or len(body) > MAX_TEXT:
            return f"A post is 1 to {MAX_TEXT:,} characters, so I changed nothing."
        update(post, {"body": body}, sched=sched, now=now)
        return f"Changed the {group} post. What I saved:\n\n{body}"
    if kind == "move":
        when = read_when(op["when"], now)
        timing = _timing(when) if when is not None else None
        if timing is None:
            return ("I could not read that as a time still to come, so I moved nothing. Say "
                    "it like \"Saturday at 10\".")
        new = update(post, timing, sched=sched, now=now)
        return f"Moved the {group} post. {_remind_words(new, now)}"
    if kind == "rename":
        new_name = read_head(op["new"], now)["group"] or " ".join(op["new"].split())[:MAX_GROUP]
        other = find(new_name)
        if other is not None and other["id"] != post["id"] and _plain(other["grp"]) == _plain(new_name):
            return f"You already have a draft for {other['grp']}, so I changed nothing."
        update(post, {"grp": new_name}, sched=sched, now=now)
        return f"That draft is for {new_name} now."
    if kind == "picture":
        picture = op["picture"].strip("\"' ")
        update(post, {"picture": picture[:260]}, sched=sched, now=now)
        return (f"Noted the picture for the {group} post. Attach it yourself when you post.")
    return "That is not something I can do with your drafts yet."
