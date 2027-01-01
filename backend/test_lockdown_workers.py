"""test_lockdown_workers.py - Lockdown reaches everything that leaves this PC
by itself, and every module that can open an outside connection.

    python -B backend/test_lockdown_workers.py

test_lockdown.py proves the switch and the tier table. This suite walks the
other side (2026-12-30): with the REAL setting file on, each worker that goes
out by itself is run with a counting stand-in for the network, and must make
not one request - then again with it off, so a zero is not a broken stand-in.
On the day it was written it found four that carried on: the repository watch,
the GitHub library search, the instant email connection, and the pull request
worker's reading.

No real network, account or model: every fetch, mailbox and program is a
stand-in, and any real socket raises.
"""
from __future__ import annotations

import ast
import io
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import tokenize
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_asks_first.py", "jarvis_watch.py", "jarvis_watch_ci.py",
                "jarvis_tellme.py", "jarvis_pr_worker.py", "jarvis_price_radar.py",
                "jarvis_privacy_removal.py")

TMP = Path(tempfile.mkdtemp(prefix="jarvis-lockdown-workers-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["OPENJARVIS_HOME"] = str(TMP)
os.environ["JARVIS_SCHEDULE_DB"] = str(TMP / "schedule.db")
SHIPPED_TOML = HERE / "rebuilt" / "jarvis-framework.toml"
(TMP / "jarvis-framework.toml").write_bytes(SHIPPED_TOML.read_bytes())
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
sys.path.append(str(HERE / "rebuilt"))

import jarvis_framework as fw  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_pr_worker as PRW  # noqa: E402
import jarvis_price_radar as RADAR  # noqa: E402
import jarvis_privacy_removal as PRIV  # noqa: E402
import jarvis_tellme as T  # noqa: E402
import jarvis_watch as W  # noqa: E402
import jarvis_watch_ci as CI  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {str(detail)[:900]}" if detail and not cond else ""))


def _no_socket(*_a, **_k):
    raise AssertionError("a real socket was opened by the lockdown suite")


socket.create_connection = _no_socket
socket.socket.connect = _no_socket


def lockdown(on: bool) -> None:
    AF._reset_for_tests()
    AF.set_lockdown(on)
    assert AF.lockdown_on() is on, "the real setting did not take"


# ------------------------------------------------------------- 1. the table

def outbound_actions() -> dict:
    """{action: what it says} for every row the published gate itself calls a
    way out, read from its table (the module is not imported: it is the
    owner's file, and importing it opens stores)."""
    risk: dict = {}
    tree = ast.parse((REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8"))
    for node in tree.body:
        table = None
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if getattr(target, "id", "") == "_RISK":
                table = node.value
        elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Attribute)
              and node.value.func.attr == "update"
              and getattr(node.value.func.value, "id", "") == "_RISK"):
            table = node.value.args[0]
        if table is not None:
            risk.update(ast.literal_eval(table))
    return {k: v for k, v in risk.items() if v[1] != "local"}


def t_every_card_free_way_out_is_on_the_list():
    lockdown(True)
    rows = outbound_actions()
    check("the gate's own table was really read", len(rows) > 60 and "web_research" in rows,
          len(rows))
    loose = {a: fw.file_action_tier(a) for a in rows
             if fw.file_action_tier(a) in ("auto", "notify")}
    check("some ways out do ship card-free, so this has something to prove",
          {"github_inspect", "github_search_run"} <= set(loose), sorted(loose))
    still = sorted(a for a in loose if fw.action_tier(a) in ("auto", "notify"))
    check("under Lockdown no way out goes ahead without asking (add it to "
          "jarvis_asks_first.LOCKDOWN_ACTIONS)", not still, still)
    lockdown(False)
    check("off: they are card-free again, as the file says",
          all(fw.action_tier(a) == t for a, t in loose.items()))


# ------------------------------------------------------- 2. the GitHub looks

def t_the_repository_watch_stops():
    asked: list = []

    def gh(url, _headers):
        asked.append(url)
        return 200, [], ""

    real = W._default_gh, W._get
    W._default_gh = gh
    W._get = lambda url, *_a, **_k: asked.append(url) or '{"items": []}'
    try:
        W.watch_repo("owner/project", frequency="daily", mode="active")
        W.follow_new("robots", mode="active")
        W.add("telescopes")
        lockdown(True)
        out = W.poll_repos(now=2e9)
        check("Lockdown: the repeating repository watch asks GitHub nothing",
              asked == [] and out.get("paused") == "Lockdown", (asked, out))
        out = W.check()
        check("Lockdown: the topic search asks GitHub nothing",
              asked == [] and out.get("paused") == "Lockdown", (asked, out))
        lockdown(False)
        out = W.poll_repos(now=2e9)
        check("off: the same watch looks at once - nothing was marked as looked at",
              any("owner/project" in u for u in asked) and out["checked"] >= 1, (asked, out))
        before = len(asked)
        W.check()
        check("off: the topic search looks too", len(asked) > before, asked)
    finally:
        W._default_gh, W._get = real


def t_the_check_watch_stops():
    ran: list = []

    def runner(args, timeout=25.0):
        ran.append(args)
        return json.dumps({"number": 7, "headRefOid": "a" * 40, "statusCheckRollup": []})

    class Ctx:
        def require(self, *_a, **_k):
            return True

        def progress(self, *_a, **_k):
            return None

    lockdown(True)
    out = CI.handler(Ctx(), {"pr": 7, "_runner": runner})
    check("Lockdown: the pull request check watch runs no `gh`",
          ran == [] and out.get("checked") == 0, (ran, out))
    lockdown(False)
    CI.handler(Ctx(), {"pr": 7, "_runner": runner})
    check("off: it does", len(ran) == 1, ran)


def t_the_pull_request_worker_stops():
    asked, did = [], []

    def fetch(*a, **_k):
        asked.append(a)
        return 200, "[]"

    act = dict(merger=lambda *a, **k: did.append("merge") or {"ok": True},
               fixer=lambda *a, **k: did.append("fix") or {},
               rerunner=lambda *a, **k: did.append("rerun") or {"ok": True})
    cfg = dict(PRW.config(), enabled=True)
    for name, look in (("full look", PRW.sweep), ("fast watch", PRW.watch)):
        lockdown(True)
        PRW._save({"rows": [{"number": 7, "word": "running", "head_sha": "a" * 40}]})
        out = look(repo="owner/project", fetch=fetch, token="t" * 20, cfg=cfg,
                   now=lambda: 1.0, **act)
        check(f"Lockdown: the worker's {name} reads, merges and pushes nothing",
              asked == [] and did == [] and out.get("skipped") == "lockdown", (asked, did, out))
        lockdown(False)
        PRW._save({"rows": [{"number": 7, "word": "running", "head_sha": "a" * 40}]})
        look(repo="owner/project", fetch=fetch, token="t" * 20, cfg=cfg,
             now=lambda: 1.0, **act)
        check(f"off: the {name} reads GitHub", len(asked) > 0, asked)
        asked.clear()

    lockdown(True)
    real = PRW.auto_merge_repos
    PRW.auto_merge_repos = lambda: ("owner/project",)
    try:
        PRW.auto_merge_sweep(fetch=fetch, token="t" * 20, merger=act["merger"])
        check("Lockdown: merging by itself reads and merges nothing",
              asked == [] and did == [], (asked, did))
        lockdown(False)
        PRW.auto_merge_sweep(fetch=fetch, token="t" * 20, merger=act["merger"])
        check("off: it reads GitHub", len(asked) > 0, asked)
    finally:
        PRW.auto_merge_repos = real


# --------------------------------------------- 3. the open mail connection

class FakeImap:
    """An IDLE connection that hears nothing until it is closed."""

    def __init__(self):
        self.closed = threading.Event()

    def idle(self):
        return b""

    def wait(self, _seconds):
        time.sleep(0.01)
        return b""

    def new_mail(self, _got):
        return False

    def done(self):
        return b""

    def close(self):
        self.closed.set()


def _open_idle():
    conn = FakeImap()
    deps = T.Deps(idle_connect=lambda _p: conn, standby=lambda: False)
    watch = T._IdleWatch()
    watch.ensure(deps, None)
    for _ in range(400):
        if watch.status()["state"] == "on":
            break
        time.sleep(0.01)
    return conn, watch


def t_the_instant_email_connection_closes():
    names = ("IDLE", "_email_jobs", "_ok_to_read", "IDLE_LIST_SECONDS", "readiness")
    real = {n: getattr(T, n) for n in names}
    T._email_jobs = lambda _s: ["job"]
    T._ok_to_read = lambda *_a, **_k: True
    # "Is email set up" is not the question here; Lockdown still is.
    T.readiness = lambda _source, _deps=None: T.LOCKDOWN_WORDS if T._lockdown_on() else ""
    T._IdleWatch._nudge = staticmethod(lambda *_a, **_k: None)
    try:
        lockdown(False)
        conn, watch = _open_idle()
        check("off: the instant email connection opens", watch.status()["state"] == "on",
              watch.status())
        T.IDLE = watch
        code, _out = AF.request_lockdown(True)
        check("turning Lockdown on closes it at once", code == 200 and conn.closed.wait(2.0),
              watch.status())
        # The closed connection's thread may still be finishing: let it end, so
        # ensure() really decides afresh (and this is not a timing race).
        watch.join(5.0)
        watch.ensure(T.Deps(idle_connect=lambda _p: FakeImap(), standby=lambda: False), None)
        check("... and it does not open again while Lockdown is on",
              not (watch.thread and watch.thread.is_alive()), watch.status())

        # Lockdown can also come on without that call: a settings file that is
        # damaged counts as on.
        lockdown(False)
        T.IDLE_LIST_SECONDS = 0.05
        conn, watch = _open_idle()
        AF.lockdown_path().write_text("not json", encoding="utf-8")
        check("a damaged Lockdown file closes it too, within one look",
              conn.closed.wait(5.0), watch.status())
        watch.stop()
        watch.join()
    finally:
        for name, value in real.items():
            setattr(T, name, value)


# ------------------------------------ 4. things a sentence starts, no card

def t_the_card_free_sentences_refuse():
    asked: list = []

    def opener(*a, **_k):
        asked.append(a)
        raise OSError("stand-in")

    lockdown(True)
    out = PRIV.sync_directory(opener=opener)
    check("Lockdown: the data broker list is not downloaded",
          asked == [] and out["ok"] is False and "Lockdown" in PRIV.sync_words(out), out)
    real = PRIV.gmail_state, PRIV._mail_credentials, PRIV._open_requests
    PRIV.gmail_state = lambda *_a, **_k: {"ready": True}
    PRIV._mail_credentials = lambda: ("user", "stand-in")
    PRIV._open_requests = lambda _c: [{"sent_at": "2026-12-01T00:00:00Z"}]
    try:
        _code, body = PRIV.check_replies(imap=opener, opener=opener)
        check("Lockdown: the mailbox is not opened for removal replies",
              asked == [] and "Lockdown" in body["said"], body)
        lockdown(False)
        PRIV.check_replies(imap=opener, opener=opener)
        check("off: it is", len(asked) == 1, asked)
    finally:
        PRIV.gmail_state, PRIV._mail_credentials, PRIV._open_requests = real
    PRIV.sync_directory(opener=opener)
    check("off: the list is asked for", len(asked) == 2, asked)

    asked.clear()
    store = RADAR.PriceStore(TMP / "radar.db")
    route = store.add_route("SEA", "LAS", "2027-11-26", cabin="economy")
    lockdown(True)
    out = RADAR.check_route(store, route, opener=opener, enabled=True)
    check("Lockdown: no flight price is looked up, and it says why",
          asked == [] and out["reason"] == "lockdown" and "Lockdown" in out["why"], out)
    import jarvis_quick as Q
    names = ("_price_radar_state", "_price_radar_engine_lookup")
    saved = [getattr(Q, n) for n in names]
    Q._price_radar_state = lambda: {"available": True, "enabled": True}
    Q._price_radar_engine_lookup = lambda *_a: out
    try:
        said = Q._run_price_radar_flight({"origin": "SEA", "dest": "LAS",
                                          "depart": "2027-11-26"}).reply
        check("... in the chat answer too", "Lockdown is on" in said, said)
    finally:
        for name, value in zip(names, saved):
            setattr(Q, name, value)
    lockdown(False)
    # An hour on: a route may first be asked about five minutes after it is added.
    out = RADAR.check_route(store, route, opener=opener, enabled=True,
                            now=time.time() + 3600)
    check("off: it is looked up", len(asked) == 1, (asked, out))


# -------------------------------------- 5. no module goes out unaccounted for

#: Every backend module that can open a connection of its own, and what makes
#: Lockdown reach it. A NEW module here fails the last check until somebody
#: answers the question. "local": it only ever talks to a program on this PC
#: (Ollama, ComfyUI, the voice programs), which Lockdown leaves alone.
LOCAL = "local"
GOES_OUT = {
    # its action is on LOCKDOWN_ACTIONS, so the tier table makes it ask or stop
    "ai_news": "news_read", "email": "email_read", "email_draft": "draft_email",
    "email_send": "send_email", "google_calendar": "calendar_read", "inbox_tidy": "tidy_inbox",
    "model_lab": "browse_model_catalog", "hf_inspect": "browse_model_catalog",
    "news": "news_read", "readpage": "read_web_page", "research": "github_search_run",
    "skill_import": "skill_market_fetch", "webarchive": "web_archive",
    "youtube": "youtube_captions_read", "github": "github_inspect",
    # it reads the setting itself (the word must be in its code)
    "chatbot": None, "deep_research": None, "live_gemini": None, "ollama_update": None,
    "phone_updates": None, "price_radar": None, "privacy_removal": None,
    "sky": None, "tellme": None, "tool_updates": None, "watch": None, "wifi": None,
    # always ONE card each time, which Lockdown would only have asked for
    "connect_account": "card", "job_read": "card", "messaging": "card",
    # its one caller asks: jarvis_quick._run_parking; price_radar, tellme or a card
    "parking": "caller", "price_sources": "caller",
    # KNOWN GAP, written down: "is there an update?" reads the published version
    # from GitHub, with nothing of the owner's in the request.
    "quick": "gap",
    # carries other modules' requests, or only looks a name up
    "local_http": "carrier", "offline": "carrier", "outside_log": "carrier",
    "owner_check": "carrier", "browser": "carrier", "private_link": "carrier",
    "ai_jobs": LOCAL, "app_control": LOCAL, "bench": LOCAL, "big_model": LOCAL,
    "card_risk": LOCAL, "decision_lab": LOCAL, "entities": LOCAL, "live_photo_test": LOCAL,
    "model_compare": LOCAL, "model_disk": LOCAL, "model_lanes": LOCAL,
    "notification_styles": LOCAL, "ollama_contract": LOCAL, "personality_creator": LOCAL,
    "picture_look": LOCAL, "pictures": LOCAL, "presets": LOCAL, "prompt_coach": LOCAL,
    "self_improve": LOCAL, "sensitive": LOCAL, "speed": LOCAL, "thinking": LOCAL,
    "tidy": LOCAL, "voicestudio": LOCAL, "widgets": LOCAL,
}
OPENS = re.compile(
    r"public_urlopen|public_opener|urllib\.request\.(?:urlopen|build_opener)|_OPENER\.open"
    r"|HTTPSConnection\(|smtplib\.|imaplib\.|create_connection\(|YouTubeTranscriptApi\("
    r"|requests\.(?:get|post)|websockets?\.connect|wrap_socket|getaddrinfo\(")


def _code(path: Path) -> str:
    """The file without its comments and strings."""
    lines: dict = {}
    for tok in tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline):
        if tok.type not in (tokenize.COMMENT, tokenize.STRING):
            lines.setdefault(tok.start[0], []).append(tok.string)
    return "\n".join("".join(parts) for parts in lines.values())


def t_every_module_that_goes_out_is_accounted_for():
    found = {}
    for path in sorted(HERE.glob("jarvis_*.py")):
        code = _code(path)
        if OPENS.search(code):
            found[path.stem[len("jarvis_"):]] = code
    check("the scan finds the modules that go out", len(found) > 50, len(found))
    check("a module that opens a connection says here how Lockdown reaches it",
          not set(found) - set(GOES_OUT), sorted(set(found) - set(GOES_OUT)))
    check("... and no row is left for one that no longer does",
          not set(GOES_OUT) - set(found), sorted(set(GOES_OUT) - set(found)))
    wrong = [m for m, how in GOES_OUT.items() if how is None
             and "lockdown" not in found.get(m, "lockdown").lower()]
    check("each module said to read Lockdown itself really does", not wrong, wrong)
    words = ("card", "caller", "gap", "carrier", LOCAL, None)
    wrong = [m for m, how in GOES_OUT.items() if how not in words and not AF.is_way_out(how)]
    check("each action named is really a way out", not wrong, wrong)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("t_") and callable(_fn):
            print(f"\n--- {_name} ---")
            try:
                _fn()
            except Exception:                               # noqa: BLE001
                FAILED.append(_name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
