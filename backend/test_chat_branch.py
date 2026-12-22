"""test_chat_branch.py - branching picked messages into a new, incognito or cloud
chat, and merging a branch back (the owner, 2026-12-22; JARVIS-API.md 18.12).

    py -3 backend/test_chat_branch.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_chat_log.py")
import jarvis_chat_log as H  # noqa: E402

KEY = bytes(range(32))
PASSED, FAILED, SKIPPED = [], [], []
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-chat-branch-"))
_N = [0]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


class Clock:
    def __init__(self, t=1_790_000_000.0):
        self.t = float(t)

    def __call__(self):
        return self.t


def new_log():
    _N[0] += 1
    d = _TMP / f"h{_N[0]}"
    d.mkdir()
    clock = Clock()
    log = H.ChatLog(d / "chat-history.db", d / "chat-history.json", lambda: KEY, clock=clock)
    log._test_clock = clock
    return log


def turn(log, cid, words, *, answer="Sure.", crisis=False):
    t = {"answer": answer, "finish_reason": "stop"}
    if crisis:
        t["crisis"] = True
    out = log.record_turn({"conversation_id": cid, "device": "desktop", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]}, lane="test", turn=t)
    log._test_clock.t += 60
    return out


def rows(log, archived=False):
    return {c["id"]: c for c in log.list(limit=50, archived=archived)["conversations"]}


def texts(log, cid):
    return [t["text"] for t in log.get(cid)["turns"]]


def said(log, cid, words, *, outside=False, answer="Sure."):
    body = {"conversation_id": cid, "device": "desktop", "messages": [
        {"role": "user", "content": words, "provenance": "typed"}]}
    log.record_turn(body, lane="test", turn={"answer": answer, "finish_reason": "stop",
                                             "tools_read": ["web_search"] if outside else []})
    log._test_clock.t += 60


SRC = "conv-source01"
OPEN = lambda _t: False                                     # noqa: E731


def seeded(outside=False):
    log = new_log()
    said(log, SRC, "plan the garden", answer="Start with soil.")
    said(log, SRC, "which tomatoes", answer="Try plum ones.", outside=outside)
    said(log, SRC, "how much water", answer="Little and often.")
    return log


def t_normal():
    log = seeded()
    code, out = log.branch(SRC, [2], "normal")
    check("normal branch is made", code == 200 and out["id"].startswith("branch-"), str(out))
    check("picking a question brings its answer",
          texts(log, out["id"]) == ["which tomatoes", "Try plum ones."], str(texts(log, out["id"])))
    check("titled Branch of", out["title"].startswith("Branch of "), out["title"])
    code, out2 = log.branch(SRC, [5], "normal")
    check("picking an answer brings its question",
          texts(log, out2["id"]) == ["how much water", "Little and often."])
    check("the source is untouched", len(texts(log, SRC)) == 6)
    info = log.get(out["id"])["branch_of"]
    check("the view says where it came from", info["id"] == SRC and info["new"] == 0, str(info))
    check("a turn that is not there is refused", log.branch(SRC, [99], "normal")[0] == 400)
    check("no picks is refused", log.branch(SRC, [], "normal")[0] == 400)


def t_incognito_and_cloud():
    log = seeded()
    before = len(rows(log))
    code, out = log.branch(SRC, [0, 4], "incognito")
    check("incognito hands back the picked messages",
          [m["content"] for m in out["messages"]] ==
          ["plan the garden", "Start with soil.", "how much water", "Little and often."], str(out))
    check("incognito writes nothing", len(rows(log)) == before)
    check("incognito keeps who wrote it", out["messages"][0]["provenance"] == "typed")
    check("cloud needs a question", log.branch(SRC, [0], "cloud", "", blocked=OPEN)[0] == 400)
    code, out = log.branch(SRC, [0], "cloud", "what next?", blocked=OPEN)
    check("cloud gives the exact words",
          code == 200 and out["text"] == "Send this to the cloud: what next?\n\n"
          + H.CLOUD_BRANCH_MARK + "\nMe: plan the garden\n\nAtlas: Start with soil.", str(out))
    code, out = log.branch(SRC, [0, 2], "cloud", "next?", blocked=lambda t: "tomato" in t)
    check("private words stay, and say which", code == 409 and out["error"] == "private"
          and out["turns"] == [2], str(out))
    check("no router to ask means blocked", H._cloud_blocked("hello") is True
          or "jarvis_router" in sys.modules)
    tainted = seeded(outside=True)
    code, out = tainted.branch(SRC, [2], "cloud", "next?", blocked=OPEN)
    check("a message that read outside text never goes to the cloud",
          code == 409 and out["error"] == "read_outside", str(out))
    check("its incognito copy says tainted",
          tainted.branch(SRC, [2], "incognito")[1]["tainted"] is True)
    code, made = tainted.branch(SRC, [2], "normal")
    check("its normal branch stays tainted", tainted.get(made["id"])["tainted"] is True)


def t_merge_back_and_undo():
    log = seeded()
    _, made = log.branch(SRC, [0], "normal")
    b = made["id"]
    code, out = log.merge_back(b)
    check("nothing new to merge is said", code == 409 and out["error"] == "nothing_new", str(out))
    said(log, b, "and compost?", answer="Yes, in spring.")
    check("the branch counts its new messages", log.get(b)["branch_of"]["new"] == 2)
    before = texts(log, SRC)
    code, out = log.merge_back(b)
    check("merge back works", code == 200 and out["added"] == 2, str(out))
    check("only the new messages are appended",
          texts(log, SRC) == before + ["and compost?", "Yes, in spring."], str(texts(log, SRC)))
    view = log.get(SRC)
    check("with a section break", 6 in view["marks"], str(view["marks"]))
    check("the branch is archived, not deleted", b in rows(log, archived=True))
    check("merging again has nothing new", log.merge_back(b)[0] == 409)
    code, out = log.unmerge_back(SRC)
    check("undo works", code == 200, str(out))
    check("the original is as it was", texts(log, SRC) == before and log.get(SRC)["marks"] == [])
    check("the branch is back in the list", b in rows(log))
    check("and can be merged again", log.merge_back(b)[0] == 200)
    said(log, SRC, "thanks")
    code, out = log.unmerge_back(SRC)
    check("undo is refused once there is more", code == 409 and out["error"] == "changed", str(out))
    check("an ordinary chat is not a branch", log.merge_back(SRC)[1]["error"] == "not_branch")


def t_summary():
    log = seeded()
    _, made = log.branch(SRC, [0], "normal")
    said(log, made["id"], "and compost?", answer="Yes, in spring.")
    before = texts(log, SRC)
    code, out = log.merge_back(made["id"], True, ask_factory=lambda: (None, "no model"))
    check("no model: nothing is merged", code == 503 and texts(log, SRC) == before, str(out))
    seen = []

    def factory():
        def ask(p):
            seen.append(p)
            said(log, made["id"], "said while it was writing", answer="Ok.")
            return "Decided on compost in spring."
        return ask, None

    code, out = log.merge_back(made["id"], True, ask_factory=factory)
    check("a summary is appended instead", code == 200 and texts(log, SRC) == before
          + [H.SUMMARY_QUESTION, "Decided on compost in spring."], str(out))
    check("the model saw only the new messages",
          "compost" in seen[0] and "plan the garden" not in seen[0])
    check("the summary is not the owner's own words",
          log.get(SRC)["turns"][-2]["provenance"] == "pasted")
    check("a message said meanwhile is still new", log.get(made["id"])["branch_of"]["new"] == 2)


def t_cloud_merge_back():
    log = seeded()
    _, out = log.branch(SRC, [0], "cloud", "what next?", blocked=OPEN)
    log.record_turn({"conversation_id": out["id"], "device": "phone", "messages": [
        {"role": "user", "content": out["text"], "provenance": "pasted"}]}, lane="cloud",
        turn={"answer": "Plant beans.", "finish_reason": "stop"})
    code, got = log.merge_back(out["id"])
    check("a cloud chat merges back", code == 200, str(got))
    check("without the copied context",
          texts(log, SRC)[-2:] == ["Send this to the cloud: what next?", "Plant beans."],
          str(texts(log, SRC)[-2:]))


def t_routes():
    log = seeded()
    H.use(log)
    import jarvis_self_portrait as SP
    code, out = SP.handle_post("/api/conversations/branch",
                               {"id": SRC, "picks": [0], "mode": "normal"})
    check("branch through the door", code == 200, str(out))
    check("merge_back through the door",
          SP.handle_post("/api/conversations/merge_back", {"id": out["id"]})[0] == 409)
    check("unmerge_back through the door",
          SP.handle_post("/api/conversations/unmerge_back", {"id": SRC})[0] == 409)
    check("extra fields are refused", SP.handle_post(
        "/api/conversations/merge_back", {"id": SRC, "x": 1})[0] == 400)
    H.use(None)


def main() -> int:
    for t in (t_normal, t_incognito_and_cloud, t_merge_back_and_undo, t_summary,
              t_cloud_merge_back, t_routes):
        try:
            t()
        except Exception:                                   # noqa: BLE001
            check(t.__name__ + " did not crash", False, traceback.format_exc())
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed, {len(SKIPPED)} skipped")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
