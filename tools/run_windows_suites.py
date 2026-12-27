"""Run one shard of the Windows backend suites, several at a time (CI only).

    python tools/run_windows_suites.py --list FILE --shard I/N --jobs K

`FILE` holds one suite name per line: the list in ci.yml's
`backend-windows-shard` job, which stays the one place a suite is added. Each
suite is run exactly as that job always ran it - `python <suite>` from
`backend/`, against the repository's own files, not a staged copy - and only
two things differ from the loop this replaced (2026-12-27):

* **K suites run at once** (a GitHub Windows runner has 4 processors and the
  loop used one). Each worker gets its own config folder, framework TOML, audit
  log folder and Jarvis home, so two suites never write into one place.
* **The shards are balanced by measured time** instead of by position, so no
  shard runs much longer than the others.

A suite that fails does not stop the rest. A shard that selects no suite is a
failure, never an empty green. Output is printed per suite, whole, as each one
finishes, so the logs of two suites are never mixed.
"""
from __future__ import annotations

import argparse
import os
import queue
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

#: Seconds each slow suite took on windows-latest (measured 2026-12-26). Only
#: used to share the work out and to start the long ones first: a stale or
#: missing number never drops or repeats a suite.
SECONDS = {
    "test_agent_retirement_wiring.py": 21,
    "test_animal.py": 39,
    "test_apply_line_endings.py": 293,
    "test_apply_outcomes.py": 307,
    "test_asks_first.py": 58,
    "test_backup.py": 51,
    "test_base_matches_repo.py": 21,
    "test_between_us.py": 30,
    "test_bind_wildcard.py": 61,
    "test_briefing.py": 28,
    "test_browser_engine.py": 28,
    "test_chat_log.py": 84,
    "test_chat_stream.py": 92,
    "test_chatbot_api.py": 74,
    "test_decks.py": 44,
    "test_devices.py": 40,
    "test_email_draft.py": 60,
    "test_email_send.py": 65,
    "test_feedback.py": 23,
    "test_forget_range.py": 34,
    "test_gate_denial_rule.py": 55,
    "test_gate_risk_words.py": 21,
    "test_history_import.py": 22,
    "test_inbox_tidy.py": 73,
    "test_live.py": 23,
    "test_manner.py": 75,
    "test_memory_entities.py": 52,
    "test_memory_locomo.py": 184,
    "test_pc_help.py": 35,
    "test_phone_notifications.py": 29,
    "test_photo_remind.py": 25,
    "test_progress.py": 48,
    "test_projects.py": 61,
    "test_quick_wins.py": 38,
    "test_reach.py": 24,
    "test_referee.py": 28,
    "test_sayable.py": 21,
    "test_schedule.py": 75,
    "test_screen.py": 22,
    "test_screen_picture.py": 55,
    "test_second_card.py": 56,
    "test_security_pc.py": 22,
    "test_selftest_preflight.py": 40,
    "test_settings_registry.py": 69,
    "test_shipped_modules.py": 30,
    "test_spending.py": 45,
    "test_stop_all.py": 37,
    "test_tellme.py": 27,
    "test_temporary_chat.py": 37,
    "test_thinking.py": 20,
    "test_topics.py": 42,
    "test_uncensored_optins.py": 60,
    "test_update_rollback.py": 183,
    "test_voice_contract.py": 100,
    "test_voice_flow.py": 35,
    "test_warm_prefix.py": 41,
    "test_watch_notify.py": 20,
    "test_web_search.py": 165,
    "test_wellbeing.py": 102,
    "test_youtube.py": 31,
}
DEFAULT_SECONDS = 7

#: Each of these runs with nothing beside it, after the others. Its screen
#: checks pass only if the privacy scan finishes inside its own time budget
#: (jarvis_secrets.BUDGET_S), which a busy runner can miss.
ALONE = {"test_screen_turn.py"}


def weight(name: str) -> int:
    return SECONDS.get(name, DEFAULT_SECONDS)


def shard_of(names: list, index: int, total: int, jobs: int = 1) -> list:
    """Shard `index` of `total`, run `jobs` at a time, slowest suite first.

    The deal is over `total * jobs` workers - each suite to the least loaded one
    - and each shard takes `jobs` of them, the same rule as
    `run_suites.shard_suites`. Every suite lands in exactly one shard, and the
    same list always gives the same split."""
    jobs = max(1, jobs)
    load = [0] * (total * jobs)
    picked = []
    for name in sorted(names, key=lambda n: (-weight(n), n)):
        k = min(range(len(load)), key=lambda i: (load[i], i))
        load[k] += weight(name)
        if k // jobs == index - 1:
            picked.append(name)
    return picked


def worker_env(base: dict, state: Path) -> dict:
    """`base` with this worker's own state folder, so suites running at the same
    time never share an audit log, a switch file or a database."""
    (state / "logs").mkdir(parents=True, exist_ok=True)
    env = dict(base)
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        env[name] = str(state)
    home = state / "home"
    home.mkdir(exist_ok=True)
    for name in ("OPENJARVIS_HOME", "JARVIS_HOME"):
        env[name] = str(home)
    toml = base.get("JARVIS_FRAMEWORK_TOML")
    if toml and Path(toml).is_file():
        text = Path(toml).read_text(encoding="utf-8")
        logs = (state / "logs").as_posix() + "/"
        text = re.sub(r"(?m)^log_directory\s*=.*$",
                      lambda _: f"log_directory = '{logs}'", text)
        copy = state / "jarvis-framework.toml"
        copy.write_text(text, encoding="utf-8", newline="\n")
        env["JARVIS_FRAMEWORK_TOML"] = str(copy)
    return env


def run(names: list, jobs: int, backend: Path, state_root: Path,
        out=None) -> list:
    """Run `names`, `jobs` at once. Returns the names that failed."""
    out = out or sys.stdout
    lock = threading.Lock()
    free: queue.Queue = queue.Queue()
    for k in range(1, max(1, jobs) + 1):
        free.put(worker_env(dict(os.environ), state_root / f"worker-{k}"))

    def say(text: str) -> None:
        with lock:
            out.write(text + "\n")
            out.flush()

    def one(name: str):
        env = free.get()
        try:
            say(f"start {name}")
            started = time.monotonic()
            done = subprocess.run([sys.executable, name], cwd=backend, env=env,
                                  stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT)
            return (name, done.returncode,
                    done.stdout.decode("utf-8", errors="replace"),
                    time.monotonic() - started)
        finally:
            free.put(env)

    failed = []

    def report(result) -> None:
        name, code, text, secs = result
        body = f"::group::{name}  ({secs:.0f}s, exit {code})\n{text.rstrip()}"
        if code != 0:
            failed.append(name)
            tail = "%0A".join(line for line in text.splitlines()[-15:]
                              if line.strip())
            body += f"\n::error title={name} exited {code}::{tail}"
        say(body + "\n::endgroup::")

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for future in as_completed([pool.submit(one, n) for n in names
                                    if n not in ALONE]):
            report(future.result())
    for name in names:
        if name in ALONE:
            report(one(name))
    return sorted(failed)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", required=True, help="file of suite names")
    ap.add_argument("--shard", required=True, help="I/N")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--backend", default=str(REPO / "backend"))
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    names = [line.strip() for line in
             Path(args.list).read_text(encoding="utf-8-sig").splitlines()
             if line.strip()]
    index, total = (int(part) for part in args.shard.split("/"))
    if not 1 <= index <= total:
        print(f"::error::--shard {args.shard} is not I/N with 1 <= I <= N")
        return 2
    suites = shard_of(names, index, total, args.jobs)
    if not suites:
        print(f"::error::shard {args.shard} selected no suite - that is a "
              f"failure, not an empty green")
        return 1
    print(f"Shard {args.shard}: {len(suites)} of {len(names)} backend suites "
          f"selected, {args.jobs} at a time")
    state_root = Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                      or os.environ.get("RUNNER_TEMP")
                      or REPO / ".suite-state")
    failed = run(suites, args.jobs, Path(args.backend), state_root)
    print(f"Shard {args.shard}: {len(suites)} backend suites ran on Windows")
    if failed:
        print(f"::error::{len(failed)} backend suite(s) failed on Windows in "
              f"shard {args.shard}: {', '.join(failed)}")
        return 1
    print(f"Every backend suite shard {args.shard} selected passed on Windows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
