"""jarvis_download_retry.py - a model download that survives a dropped connection.

NEW MODULE, shipped whole. No patch: `jarvis_tool_updates.install` (already
called at start-up) calls `arm()`.

WHY IT WRAPS RATHER THAN EDITS. Every model download goes through one function,
`jarvis_models._pull_lines` (the NDJSON stream of Ollama's /api/pull):
`jarvis_models.install()` (the Models card, the phone, the model lab) and
`jarvis_tool_updates` (a newer version of a model) both call it. `jarvis_models`
is one of the owner's own files, which this repository cannot safely overwrite
on a live install, so `arm()` puts the retry around that one function. The
approval card is raised by the callers BEFORE the stream starts, so a retry can
never raise a second card - there is one card for the whole download.

WHAT IS RETRIED: a lost connection only - Ollama not answering, the network or
the name lookup failing, a 5xx or 429, or the stream ending before "success".
Anything else (no such model, no disk space, refused) stops at once, as before.
Ollama keeps the parts already downloaded, so each retry asks only for the rest.

THE LIMIT: MAX_TRIES failures in a row with no new bytes (waits of 5 s up to 5
min, about nine minutes in all), or HARD_LIMIT failures in one download however
much it moves. Then it stops and says so; "Continue" in either app asks for the
download again, on a new card, and Ollama resumes where it stopped.

WHAT THE APPS HEAR: `model` events (the bus that already carries progress) with
`download: {state, try, of}` and `words`, the sentence both apps show. State is
"reconnecting", "downloading" (the sentence clears), "stopped" or "failed".
"""
from __future__ import annotations

import http.client
import re
import urllib.error
from typing import Callable, Iterable, Optional

#: Failures in a row (no new bytes between them) before stopping.
MAX_TRIES = 8
#: Failures in one download, progress or not, so nothing loops for ever.
HARD_LIMIT = 60
#: Seconds to wait before try 2, 3, ... (the last repeats).
DELAYS = (5, 10, 20, 40, 60, 120, 300)
#: A stream that says nothing for this long counts as dropped. Generous:
#: Ollama is quiet while it checks a large file it has just fetched.
STALL_SECONDS = 600.0
#: How often a paused download looks whether offline mode has been turned off.
PAUSE_POLL = 2.0

_TRANSIENT = re.compile(
    r"dial tcp|no such host|server misbehaving|temporary failure|i/o timeout|"
    r"timed out|timeout|deadline exceeded|unexpected eof|\beof\b|"
    r"connection (reset|refused|aborted|closed)|forcibly closed|broken pipe|"
    r"tls handshake|max retries|network (is )?unreachable|unreachable network|"
    r"\b(429|500|502|503|504)\b", re.I)


def words_reconnecting(ref: str, attempt: int) -> str:
    return (f"The connection dropped while downloading {ref}. Atlas is reconnecting "
            f"(try {attempt} of {MAX_TRIES}). What has downloaded so far is kept.")


def words_paused(ref: str) -> str:
    return (f"Offline mode is on, so the download of {ref} is paused. What has downloaded "
            f"is kept, and it carries on when you turn offline mode off.")


def _offline_mode() -> bool:
    try:
        import jarvis_offline
    except Exception:
        return False
    return jarvis_offline.on()


def words_stopped(ref: str, tries: int) -> str:
    return (f"The connection kept dropping while downloading {ref}. Atlas tried "
            f"{tries} times, kept what it had, and stopped. Tap Continue to carry on "
            f"- it asks for your OK again.")


def words_failed(ref: str, why: str) -> str:
    return f"The download of {ref} stopped: {why}"


def transient(exc: BaseException) -> bool:
    """Is this a lost connection (worth trying again), or a real answer?"""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 429 or exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, OSError, http.client.HTTPException))


def transient_words(message: str) -> bool:
    return bool(_TRANSIENT.search(str(message or "")))


def _publish(ref: str, state: str, words: str, attempt: int = 0) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish("model", {
            "ref": ref, "words": words,
            "download": {"state": state, "try": attempt, "of": MAX_TRIES}})
    except Exception:                                        # noqa: BLE001
        pass


def stream(ref: str, pull: Callable[..., Iterable[dict]], timeout: float = 3600.0, *,
           cancel=None, sleep: Optional[Callable[[float], bool]] = None,
           publish: Callable[..., None] = _publish):
    """Yield `pull(ref, timeout)`'s frames, starting it again when the
    connection drops. `cancel` is a threading.Event that ends the waiting;
    `sleep(seconds)` is the test seam and answers True when cancelled."""
    honour = cancel is not None and not cancel.is_set()

    def _wait(seconds: float) -> bool:
        if sleep is not None:
            return bool(sleep(seconds))
        if honour:
            return cancel.wait(seconds)
        import time
        time.sleep(seconds)
        return False

    best: dict = {}                  # digest -> most bytes ever seen
    in_a_row = total_failures = 0
    reached = 0                      # total of `best` at the last failure
    dropped = False
    wait_timeout = min(float(timeout), STALL_SECONDS)
    while True:
        if _offline_mode():
            # Offline mode pauses the download; it carries on by itself when
            # offline mode is turned off. Nothing already fetched is lost.
            publish(ref, "paused", words_paused(ref))
            yield {"status": "paused (offline mode)"}
            while _offline_mode():
                if _wait(PAUSE_POLL):
                    publish(ref, "failed", words_failed(ref, "you cancelled it. What had "
                                                        "downloaded is kept."))
                    yield {"status": "cancelled"}
                    return
            publish(ref, "downloading", "")
        problem = ""
        success = False
        paused = False
        try:
            for msg in pull(ref, wait_timeout):
                if _offline_mode():
                    paused = True        # leaving the loop ends Ollama's pull
                    break
                error = msg.get("error")
                if error:
                    if transient_words(error):
                        problem = str(error)
                        break
                    publish(ref, "failed", words_failed(ref, str(error)))
                    yield msg
                    return
                digest = msg.get("digest")
                done = int(msg.get("completed") or 0)
                moved = bool(digest) and done > best.get(digest, 0)
                if moved:
                    best[digest] = done
                success = success or msg.get("status") == "success"
                if dropped and (moved or success):
                    dropped = False
                    publish(ref, "downloading", "")
                yield msg
        except Exception as exc:                             # noqa: BLE001
            if not transient(exc):
                publish(ref, "failed", words_failed(ref, type(exc).__name__))
                raise
            problem = f"{type(exc).__name__}: {exc}"
        if success:
            return
        if paused:
            continue
        # No error frame and no "success" is a stream that was cut off.
        problem = problem or "the connection closed before the download finished"
        now = sum(best.values())
        if now > reached:
            in_a_row = 0
        reached = now
        in_a_row += 1
        total_failures += 1
        if in_a_row >= MAX_TRIES or total_failures >= HARD_LIMIT:
            tries = in_a_row if in_a_row >= MAX_TRIES else total_failures
            words = words_stopped(ref, tries)
            publish(ref, "stopped", words, tries)
            yield {"status": "stopped"}
            yield {"error": words}
            return
        attempt = in_a_row + 1
        dropped = True
        publish(ref, "reconnecting", words_reconnecting(ref, attempt), attempt)
        yield {"status": f"reconnecting (try {attempt} of {MAX_TRIES})"}
        if _wait(DELAYS[min(in_a_row - 1, len(DELAYS) - 1)]):
            publish(ref, "failed", words_failed(ref, "you cancelled it. What had "
                                                "downloaded is kept."))
            yield {"status": "cancelled"}
            return


def arm(models=None) -> str:
    """Put the retry around `jarvis_models._pull_lines`. Safe to call twice.
    Returns a line for the start-up banner; never raises."""
    try:
        if models is None:
            import jarvis_models as models
        inner = models._pull_lines
        if getattr(inner, "_jarvis_retry", False):
            return "  download-retry  Model downloads resume after a dropped connection"

        def _pull_lines(ref, timeout: float = 3600.0):
            return stream(ref, inner, timeout, cancel=getattr(models, "_CANCEL", None))

        _pull_lines._jarvis_retry = True
        _pull_lines._jarvis_inner = inner
        models._pull_lines = _pull_lines
        return "  download-retry  Model downloads resume after a dropped connection"
    except Exception as exc:                                 # noqa: BLE001
        return f"  download-retry  NOT ready ({type(exc).__name__})"
