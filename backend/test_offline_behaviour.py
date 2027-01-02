#!/usr/bin/env python3
"""test_offline_behaviour.py - what Atlas does with no internet.

The owner's ask, 2026-12-22: it is privacy first, so apart from Meshnet and the
tools that need the internet it must work offline, say truthfully what happens
when the connection is lost, and really do that.

HOW "NO INTERNET" IS SIMULATED. Inside this process only: a name that is not
this PC does not resolve, and a socket to anything else (and to any port on this
PC as well, so no local proxy such as SearXNG or Ollama is reached) is refused.
No firewall, no network setting, nothing outside the process is touched. What it
CANNOT block is a library with its own networking below Python (the DuckDuckGo
package uses one), so that one is faked here rather than run.

The words Atlas says about all this (jarvis_quick.OFFLINE_SAID) are checked
against these behaviours: change one, change both.
"""
from __future__ import annotations

import os
import socket
import sys
import tempfile
import time
import types
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-offline-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.pop("JARVIS_BACKEND", None)
os.environ.update({
    "JARVIS_IMAP_HOST": "imap.example.com", "JARVIS_IMAP_USER": "a@example.com",
    "JARVIS_IMAP_PASSWORD": "x", "JARVIS_CALDAV_URL": "https://dav.example.com/cal",
    "JARVIS_CALDAV_USER": "a", "JARVIS_CALDAV_PASSWORD": "x",
    "JARVIS_HOME_URL": "http://homeassistant.local:8123", "JARVIS_HOME_TOKEN": "x",
})

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))

#: Every attempt to leave this PC, for the check that core features make none.
TRIED: list = []


def _no_lookup(host, *a, **k):
    TRIED.append(("lookup", str(host)))
    raise socket.gaierror(11001, "getaddrinfo failed (offline)")


def _no_connect(self, addr):
    TRIED.append(("connect", str(addr)))
    raise OSError(10051, "network is unreachable (offline)")


def _no_connect_ex(self, addr):
    TRIED.append(("connect", str(addr)))
    return 10051


_REAL = (socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex)
socket.getaddrinfo = _no_lookup
socket.socket.connect = _no_connect
socket.socket.connect_ex = _no_connect_ex

import jarvis_calendar as CAL            # noqa: E402
import jarvis_deep_research as DR        # noqa: E402
import jarvis_download_retry as DL       # noqa: E402
DL.free_for_models = lambda: 900 * 1024 ** 3   # this suite is not about disk room
import jarvis_email as EM                # noqa: E402
import jarvis_home as HA                 # noqa: E402
import jarvis_job_read as JR             # noqa: E402
import jarvis_news as NEWS               # noqa: E402
import jarvis_quick as Q                 # noqa: E402
import jarvis_research as RES            # noqa: E402
import jarvis_schedule as S              # noqa: E402
import jarvis_search as WS               # noqa: E402
import jarvis_tool_updates as TU         # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def quick(sched, text):
    got = Q.answer(text, sched=sched)
    return (got.intent, got.reply) if got else (None, "")


def t_core_works_offline():
    sched = S.get()
    del TRIED[:]
    for text, intent in (("set a timer for 5 minutes", "timer_set"),
                         ("remind me in 2 hours to water the plants", None),
                         ("add milk to my shopping list", None),
                         ("what's on my shopping list", None)):
        got, reply = quick(sched, text)
        check(f"offline: {text!r} is answered here", got is not None
              and (intent is None or got == intent), f"{got}: {reply}")
    check("offline: timers, reminders and lists tried to reach nothing",
          not TRIED, TRIED)


def t_questions():
    sched = S.get()
    for text in ("what do you do if you lose the internet?",
                 "what happens if you lose your internet connection?",
                 "what works offline?", "can you work without internet?",
                 "do you need the internet?", "do you still work offline",
                 "what needs the internet?", "what would you do without wifi",
                 "will you pause my download?",
                 "will you pause my download if the internet drops?",
                 "what happens to a download if I go offline",
                 "Atlas, what can you do offline?",
                 "what happens when the internet goes down?"):
        got, _ = quick(sched, text)
        check(f"{text!r} -> the offline answer", got == "offline_behaviour", got)
    for text in ("pause my download", "what do you do if I lose my keys",
                 "what happens if the battery dies", "can you work without sleep",
                 "search the web for offline maps"):
        got, _ = quick(sched, text)
        check(f"{text!r} is not the offline answer", got != "offline_behaviour", got)
    said = Q.OFFLINE_SAID
    check("the offline answer says what stops and that nothing is guessed",
          "web search" in said and "email" in said and "do not guess" in said)
    check("the offline answer says what drops, and names offline mode",
          "Continue" in said and "offline mode" in said)
    check("asking about it is read-only", "offline_behaviour" in Q.READ_ONLY_INTENTS)


def _quickly(name, fn, seconds=15):
    start = time.time()
    try:
        out = fn()
    except Exception as exc:                      # noqa: BLE001
        check(f"{name}: fails without raising", False, f"{type(exc).__name__}: {exc}")
        return None
    check(f"{name}: gives up within {seconds}s", time.time() - start < seconds)
    return out


def t_online_tools_fail_clearly():
    out = _quickly("email", lambda: EM.run(EM.plan(), approved=True))
    check("email: says the connection failed, no invented messages",
          out and out["ok"] is False and "connection failed" in out["reason"]
          and out["messages"] == [], out)
    out = _quickly("calendar", lambda: CAL.run(CAL.plan(), approved=True))
    check("online calendar: says the request failed, no events",
          out and out["ok"] is False and out["events"] == [], out)
    out = _quickly("home", lambda: HA.run(HA.plan_states(["light.kitchen"]), approved=True))
    check("home: says the read failed, no states",
          out and out["ok"] is False and out["states"] == [], out)
    out = _quickly("web search", lambda: WS.tool_result(
        WS.run(WS.plan("otter facts"), approved=True)))
    check("web search: fails and tells the model not to guess",
          out and out["ok"] is False and "do not guess" in out["tell_the_owner"], out)
    out = _quickly("job page", lambda: JR.fetch_page("https://example.com/job"))
    check("reading a page: says the internet may be down",
          out and out["ok"] is False and "no internet" in out["why"], out)
    out = _quickly("research", lambda: RES.run(RES.plan("offline sync app"), approved=True))
    import jarvis_agent as AG
    got = _quickly("github search tool",
                   lambda: AG._run_github_search({}, RES.plan("offline sync app")))
    check("github search: no 'nothing exists' from a failed search",
          got and got["ok"] is False and "not a finding" in got["error"], got)


def t_news():
    st = {"why": "", "feeds": [{"url": "https://example.com/feed.xml"}]}
    real = NEWS.load
    NEWS.load = lambda: st
    try:
        out = _quickly("news", NEWS.read_news)
    finally:
        NEWS.load = real
    check("news: the briefing says no feed answered",
          out and out["state"] == "failed" and "none of your feeds answered" in out["summary"],
          out)


def t_duckduckgo_offline():
    """The real package's networking is below Python, so its errors are faked."""
    class Boom(Exception):
        pass

    class Fake:
        def __init__(self, *a, **k):
            pass

        def text(self, *a, **k):
            raise Boom("error sending request for url: dns error")

    mod = types.SimpleNamespace(DDGS=Fake)
    real_mod, real_engines = WS._DDGS_MODULE, WS._ddg_engines
    WS._DDGS_MODULE = mod
    WS._ddg_engines = lambda m: {"duckduckgo": 1}
    WS._DDG_LAST[0] = -1e9
    try:
        WS._duckduckgo(types.SimpleNamespace(query="otters"))
        said = ""
    except WS.SearchError as exc:
        said = exc.said
    finally:
        WS._DDGS_MODULE, WS._ddg_engines = real_mod, real_engines
    check("DuckDuckGo offline: says to check the internet, not 'no results'",
          "internet" in said and "results" not in said, said)


def t_tool_updates_give_up():
    slept = []
    real = TU.time.sleep
    TU.time.sleep = slept.append
    try:
        start = time.time()
        report = TU.run_check(backend_dir=HERE)
    finally:
        TU.time.sleep = real
    check("tool updates: offline it gives up instead of retrying every one",
          time.time() - start < 30 and len(slept) <= 2 * TU.NO_NETWORK_AFTER,
          f"{len(slept)} waits")
    check("tool updates: nothing is reported as up to date",
          report["total_checked"] == 0 and report["total_unreachable"] > 0
          and "could not be checked" in report["summary"], report["summary"])


def t_download_drop():
    seen = []

    def pull(ref, timeout):
        yield {"status": "pulling", "digest": "d", "completed": 10, "total": 100}
        raise OSError("connection reset")

    frames = list(DL.stream("m:1", pull, sleep=lambda s: False,
                            publish=lambda ref, state, words, n=0: seen.append((state, words))))
    states = [s for s, _ in seen]
    check("download: retries, keeping what it has",
          "reconnecting" in states and "kept" in seen[0][1], seen[:1])
    check("download: then stops and offers Continue, with another OK",
          states[-1] == "stopped" and "Continue" in seen[-1][1]
          and "OK again" in seen[-1][1] and frames[-1].get("error"), seen[-1:])


def t_deep_research():
    def search(plan):
        return {"ok": False, "error": "Atlas could not reach the search provider."}

    v = types.SimpleNamespace(allowed=True, outcome="allowed", reason="", tier="ask")
    deps = {"gate": lambda *a, **k: v, "search": search,
            "model": lambda *a, **k: {"ok": True, "queries": ["otter habitat"]}}
    real = DR.make_queries, DR.enabled
    DR.make_queries = lambda q, m=None: ["otter habitat"]
    try:
        DR._work("where do otters live", deps)
    finally:
        DR.make_queries, DR.enabled = real
    note = str(DR._CHAT.get("note") or "")
    check("deep research: failed searches are not called 'no pages found'",
          DR._CHAT.get("state") == "failed" and "searches did not work" in note,
          f"{DR._CHAT.get('state')}: {note}")


def t_offline_mode():
    import json
    import subprocess
    import jarvis_asks_first as AF
    import jarvis_egress_gate as EG
    import jarvis_offline as OM
    sched = S.get()
    OM.install()
    got, reply = quick(sched, "turn on offline mode")
    check("chat turns offline mode on at once", got == "offline_on" and OM.on(), reply)
    check("the phone and desktop see it in the asks-first view",
          AF.view()["offline"]["on"] is True)
    for ip, ok in (("127.0.0.1", True), ("192.168.1.5", True), ("100.101.2.3", True),
                   ("homeassistant.local", True), ("93.184.216.34", False),
                   ("api.github.com", False), ("2606:4700::1111", False)):
        check(f"offline mode {'allows' if ok else 'blocks'} {ip}", OM.address_ok(ip) is ok)
    try:
        socket.create_connection(("93.184.216.34", 443), timeout=1)
        why = ""
    except OSError as exc:
        why = str(exc)
    check("a connection out is refused by the block itself", OM.BLOCKED in why, why)
    try:
        socket.socket().connect(("127.0.0.1", 4000))
        why = ""
    except OSError as exc:
        why = str(exc)
    check("the cloud proxy on this PC is refused too", OM.BLOCKED in why, why)
    for argv, online in ((["git", "pull"], True), (["git", "status"], False),
                         (["py", "-3", "-m", "pip", "install", "x"], True),
                         (["ollama", "pull", "m"], True), (["ollama", "serve"], False),
                         (["docker", "run", "--network", "none", "x"], False),
                         (["npm", "install"], True), (["nvidia-smi"], False)):
        check(f"online command? {' '.join(argv)}", OM.command_goes_online(argv) is online)
    try:
        subprocess.Popen(["git", "fetch"])
        why = ""
    except OSError as exc:
        why = str(exc)
    check("git fetch is not started", OM.BLOCKED in why, why)
    out = WS.run(WS.plan("otter facts"), approved=True)
    check("web search (the box on this PC too) is refused",
          out["ok"] is False and out["state"] == "offline", out)
    check("cloud senders are refused",
          EG.check_egress("t", "https://api.openai.com/v1", b"", "chat").reason == "offline")
    import jarvis_agent as AG
    check("github, web and plug-in tools are refused before any card",
          AG._offline_refuses("github_list") and AG._offline_refuses("mcp__x__y")
          and AG._offline_refuses("web_search") and not AG._offline_refuses("set_timer"))
    out = TU.request_check({})[1]
    check("a tool update check says offline mode, not a stale 'checked'",
          out.get("offline") is True, out)

    # A download pauses, and carries on when offline mode is turned off.
    calls, states = [], []

    def pull(ref, timeout):
        calls.append(1)
        yield {"status": "success"}

    def sleep(seconds):
        OM.set_state(False)          # the owner turns it off while it waits
        return False

    list(DL.stream("m:1", pull, sleep=sleep,
                   publish=lambda ref, state, words, n=0: states.append(state)))
    check("download: paused, then carried on by itself",
          states[:2] == ["paused", "downloading"] and len(calls) == 1, states)

    # Off needs a yes.
    OM.set_state(True)
    cards = []

    def gate(action, detail, words):
        cards.append(action)
        return types.SimpleNamespace(tier="ask", allowed=False, outcome="denied", reason="")

    code, body = OM.request(False, gate=gate, tier_of=lambda a: "ask", spawn=lambda fn: fn())
    check("turning it off raises a card; a 'no' leaves it on",
          code == 202 and len(cards) == 1 and OM.on(), body)
    OM.state_path().write_text("not json", encoding="utf-8")
    check("a damaged setting counts as on", OM.on() is True)
    OM.set_state(False)
    check("off again: connections are not touched by the block", not OM._refused(("1.1.1.1", 443)))


def main():
    try:
        for fn in (t_core_works_offline, t_questions, t_online_tools_fail_clearly, t_news,
                   t_duckduckgo_offline, t_tool_updates_give_up, t_download_drop,
                   t_deep_research, t_offline_mode):
            try:
                fn()
            except Exception as exc:              # noqa: BLE001
                import traceback
                traceback.print_exc()
                check(fn.__name__ + " ran", False, f"{type(exc).__name__}: {exc}")
    finally:
        socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex = _REAL
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
