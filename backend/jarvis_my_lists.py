"""jarvis_my_lists.py - the PC's "Subscriptions and posts" card: see and change the
subscription list (jarvis_subscriptions.py) and the Facebook drafts
(jarvis_post_drafts.py) with buttons, beside changing them by saying it (the
owner, 2026-12-26: "I want a lot of flexibility with all these features and
being able to change it through chat or [Atlas] live or other methods").

Nothing new is kept here: every change goes through the same functions the chat
uses, so the reminders follow in the same way. No approval card, exactly as in
chat: these are the owner's own lists and ordinary reminders. Atlas posts
nothing and cancels nothing at any company.
"""
from __future__ import annotations

import json
import time
import urllib.parse

import jarvis_post_drafts as PD
import jarvis_subscriptions as SUB

PATH = "/api/my_lists"
#: Every change the card can ask for.
DOS = ("sub_name", "sub_price", "sub_date", "sub_lead", "sub_cancelled", "sub_remove",
       "default_lead", "post_words", "post_time", "post_group", "post_remove")


class Refused(Exception):
    def __init__(self, said: str, code: int = 400):
        super().__init__(said)
        self.said, self.code = said, code


def _not_hidden() -> None:
    """While App lock hides the private lists, nothing is shown or changed."""
    try:
        import jarvis_private_view
        locked = bool(jarvis_private_view.effective().get("locked"))
    except Exception:                                       # noqa: BLE001 - no such module: not hidden
        locked = False
    if locked:
        raise Refused("Your private lists are hidden. Press Show first.", 423)


# --------------------------------------------------------------------------
#   What the card shows
# --------------------------------------------------------------------------

def view(now: float) -> dict:
    today = SUB._today(now)
    subs = []
    for s in SUB.list_all(cancelled=True):
        date = SUB.next_renewal(s, today)
        subs.append({"id": s["id"], "name": s["name"], "line": SUB._line(s, today)[2:],
                     "price": SUB.money(s["cents"], s["currency"]), "lead": s["lead"],
                     "renews": date.isoformat() if date else "", "ends": s["ends"],
                     "cancel": s["cancel"], "website": s["website"],
                     "cancelled": s["status"] != "active",
                     "signin": SUB.signin_words(s, today)})
    posts = []
    for p in PD.list_all():
        when = ""
        if p["rule"]:
            when = "repeats"
        elif p["due"]:
            when = PD.when_words(p["due"], now) if p["due"] > now else "reminder has gone off"
        posts.append({"id": p["id"], "group": p["grp"], "body": p["body"], "when": when,
                      "picture": p["picture"]})
    return {"subscriptions": subs, "posts": posts, "default_lead": SUB.default_lead()}


# --------------------------------------------------------------------------
#   One change
# --------------------------------------------------------------------------

def _days(value) -> int:
    try:
        n = int(str(value).strip())
    except ValueError:
        raise Refused("Give a number of days.") from None
    if not -1 <= n <= SUB.MAX_LEAD:
        raise Refused(f"Choose 0 to {SUB.MAX_LEAD} days, or off.")
    return n


def change(body: dict, *, sched=None, now: float = 0.0) -> str:
    now = now or time.time()
    do, value = body.get("do"), " ".join(str(body.get("value") or "").split())
    if do not in DOS:
        raise Refused("That is not something this card can do.")
    today = SUB._today(now)
    if do == "default_lead":
        days = _days(value)
        if days < 0:
            raise Refused("Choose 0 or more days.")
        return SUB._set_default_lead(days, SUB._scheduler(sched), now)
    if do.startswith("sub_"):
        sub = next((s for s in SUB.list_all(cancelled=True) if s["id"] == body.get("id")), None)
        if sub is None:
            raise Refused("That subscription is not on the list any more.", 404)
        name = sub["name"]
        if do == "sub_remove":
            SUB.remove(sub, sched=SUB._scheduler(sched))
            return f"Removed {name} and stopped its reminder."
        if do == "sub_cancelled":
            SUB.update(sub, {"status": "cancelled"}, sched=sched, now=now)
            return f"Marked {name} as cancelled. I did not contact the company."
        if do == "sub_lead":
            days = _days(value)
            new = SUB.update(sub, {"lead": days}, sched=sched, now=now)
            if days < 0:
                return f"The renewal reminder for {name} is off."
            return f"{name}: {SUB._reminder_words(new, SUB._scheduler(sched), now) or 'Saved.'}"
        if not value:
            raise Refused("Type the new value first.")
        if do == "sub_name":
            value = value[:SUB.MAX_NAME]
            if any(s["id"] != sub["id"] and SUB._plain(s["name"]) == SUB._plain(value)
                   for s in SUB.list_all(cancelled=True)):
                raise Refused(f"You already have {value} on your list.", 409)
            SUB.update(sub, {"name": value}, sched=sched, now=now)
            return f"Renamed {name} to {value}."
        got = SUB.read_details(("costs " if do == "sub_price" else "renews on ") + value, today)
        if do == "sub_price":
            if "cents" not in got:
                raise Refused("I could not read that as a price. Try £12.99.")
            changes = {"cents": got["cents"], "currency": got.get("currency") or sub["currency"]}
        else:
            if "anchor" not in got:
                raise Refused("I could not read that as a date. Try 5 January.")
            changes = {"anchor": got["anchor"], "ends": ""}
        if sub["status"] != "active":
            changes["status"] = "active"
        SUB.update(sub, changes, sched=sched, now=now)
        return f"Saved {name}."
    post = next((p for p in PD.list_all() if p["id"] == body.get("id")), None)
    if post is None:
        raise Refused("That draft is not here any more.", 404)
    group = post["grp"]
    if do == "post_remove":
        PD.remove(post, sched=PD._scheduler(sched))
        return f"Deleted the {group} draft and its reminder."
    if do == "post_words":
        words = str(body.get("value") or "").strip()     # a post keeps its own lines
        if not words or len(words) > PD.MAX_TEXT:
            raise Refused(f"A post is 1 to {PD.MAX_TEXT:,} characters.")
        PD.update(post, {"body": words}, sched=sched, now=now)
        return f"Saved the {group} post."
    if not value:
        raise Refused("Type the new value first.")
    if do == "post_group":
        value = value[:PD.MAX_GROUP]
        if any(p["id"] != post["id"] and PD._plain(p["grp"]) == PD._plain(value) for p in PD.list_all()):
            raise Refused(f"You already have a draft for {value}.", 409)
        PD.update(post, {"grp": value}, sched=sched, now=now)
        return f"That draft is for {value} now."
    when = PD.read_when(value, now)
    timing = PD._timing(when) if when is not None else None
    if timing is None:
        raise Refused("I could not read that as a time still to come. Try Saturday at 10.")
    new = PD.update(post, timing, sched=sched, now=now)
    return f"Moved the {group} post. {PD._remind_words(new, now)}"


# --------------------------------------------------------------------------
#   The route: GET/POST /api/my_lists
# --------------------------------------------------------------------------

def handle_get(now: float = 0.0) -> tuple:
    try:
        _not_hidden()
        return 200, {"ok": True, **view(now or time.time())}
    except Refused as exc:
        return exc.code, {"ok": False, "said": exc.said}
    except Exception as exc:                                # noqa: BLE001
        return 503, {"ok": False, "said": f"Your lists could not be read ({type(exc).__name__})."}


def handle_post(body, *, sched=None, now: float = 0.0) -> tuple:
    try:
        _not_hidden()
        if not isinstance(body, dict):
            raise Refused("That is not something this card can do.")
        said = change(body, sched=sched, now=now)
        return 200, {"ok": True, "said": said, **view(now or time.time())}
    except Refused as exc:
        return exc.code, {"ok": False, "said": exc.said}
    except Exception as exc:                                # noqa: BLE001
        return 503, {"ok": False, "said": f"That did not work ({type(exc).__name__}). Nothing else changed."}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Answers GET and POST /api/my_lists after the server's own checks."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_my_lists", False):
        return "  lists      subscriptions and posts (already on)"

    def _allowed_in(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if token_ok(self):
                return True
        except Exception:                                   # noqa: BLE001
            pass
        self._send(401, {"error": "bad or missing X-Jarvis-Token"})
        return False

    def _mine(self):
        got = urllib.parse.urlsplit(str(getattr(self, "path", "") or ""))
        return got.path.rstrip("/") == PATH

    def do_GET(self):
        if not _mine(self):
            return get0(self)
        if not _allowed_in(self):
            return None
        code, out = handle_get()
        return self._send(code, out)

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed_in(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception as exc:                            # noqa: BLE001
            return self._send(400, {"ok": False, "error": type(exc).__name__})
        code, out = handle_post(body)
        return self._send(code, out)

    do_GET._jarvis_my_lists = True
    do_POST._jarvis_my_lists = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "  lists      your subscriptions and Facebook drafts, to see and change on the PC"
