"""jarvis_model_lab.py - find a GGUF on Hugging Face, check it against THIS PC,
download it behind the ONE existing download card, benchmark it with
`jarvis_bench`, and report the numbers beside the model the preset uses now.

WHAT THE OWNER ASKED FOR (2026-11-28, his own words)

    "i would like atlas to be able to download a new local ai model on request
     or find one for me through hugging face and download it and benchmark test
     it, then give me the results and i can set it as a new preset if i want."

So this module is that pipeline, and it is a LANE, not a second model manager.
Every action it takes is an existing one, called rather than rebuilt:

    the search      ONE keyless public listing GET to huggingface.co, asked of
                    the EXISTING `browse_model_catalog` gate action first
    the file list   `jarvis_hf_inspect.read_tree` - the repository's own reader,
                    reused, so there is not a second tree parser to drift
    the cards       `jarvis_bench.read_cards()` - the benchmark's direct
                    nvidia-smi reader, which lists EVERY card - with
                    `jarvis_model_recommendations.measured_gpus()` as the
                    fallback. Measured on this PC, 2026-11-28: the bench reader
                    saw all three cards; `jarvis_hardware.detect()` saw one,
                    because only Ollama's log answered it. A fit on one card is
                    how a 30 GB model looks affordable.
    the download    `jarvis_models.install(ref)` - the EXISTING `download_model`
                    card, tier "ask": its handler raises the card itself and
                    starts the pull only after a person says yes
    the benchmark   `jarvis_bench`'s own speed suite, on its own throwaway
                    server, with `pause_for_run` before it and `warm_back`
                    after it - the same order `jarvis_bench`'s suite runner uses
    the preset      a PROPOSAL in `jarvis_presets.Preset`'s own fields; this
                    module never writes the preset table and never switches

WHAT LEAVES THIS PC, EXACTLY

    https://huggingface.co/api/models?search=<words>&filter=gguf&sort=downloads
        &limit=<n>                                   one bounded GET
    https://huggingface.co/api/models/<owner>/<name>/tree/main?recursive=true
                                                     one per candidate read

No token, no cookie, no key, no repository password, no path from this PC and
no word from a conversation. The search words are the model name the owner
typed; they are the whole query. The module writes nothing on the search path:
no file, no cache, no state. The download is the model manager's own request
(its `hf.co` pull), not a socket in this file.

WHY THE DOWNLOAD CARD IS NOT RAISED HERE. `jarvis_models.install()` raises
`download_model` itself and pulls only after the answer. Raising a second card
here would be two cards for one download, so this module calls the handler once
and reports the handler's own state: `already_installed`, `ok`, `reason`. A
model the handler refuses leaves nothing on disk, and that is said in the
report rather than dressed up as a promise.

WHY THE BENCH DOES NOT USE `jarvis_bench.start()`. `start()` measures a model on
a LIVE lane, and `check_job` refuses a model that lane does not serve - so a
model just downloaded for a different card cannot be measured there without
switching the lane, which is a change the owner did not ask for. The speed
suite is `jarvis_bench`'s own second path, built for exactly this: a throwaway
`ollama serve` pinned to the measured card, the resident model unloaded first,
and the previous model warmed back and PROVED from `/api/ps` afterwards. It is
the same order and the same functions `_suites_work` uses. The everyday lane is
left as it was, and the report says what was paused and what came back.

THE FIT IS MEASURED, NOT ASSUMED. The cards come from this PC's own nvidia-smi.
The file sizes come from the repository's own listing. A model is "fits" when
the file is inside 85% of ONE card (the same room the recommendation module
uses), "tight" up to 100%, "pooled" when only all the measured cards together
hold it, and "does not fit" otherwise - with the bytes and the usable GiB in
the sentence, never a silent skip. The KV cache is NOT invented here: the
report says how much room is left for it, because guessing a cache is how a
model looks affordable and then spills.

NEVER UNATTENDED. Nothing here runs on a timer, a schedule or a watcher (Rule
4). Every call is the owner's own click or his own sentence. Nothing is
switched: `use_now()` is the only function that can change the model record,
and it calls the existing `jarvis_models.switch_to()`, which raises its own
`switch_model` card and changes nothing before the yes.

NO NEW DEPENDENCY. `urllib`, `json`, `re`, `time`, `uuid` - the standard
library. No token, no `requests`, no `huggingface_hub`.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import uuid
from typing import Callable, Optional

import jarvis_hf_inspect as H

#: The one public search endpoint. Parameters are added by `search_url`.
SEARCH_URL = "https://huggingface.co/api/models"

#: The public repository page, for a person to read (never fetched by this file).
SOURCE_URL = "https://huggingface.co/%s"

#: The one header this module sends: a plain, honest name for Hugging Face's
#: own logs. No token, no cookie, no auth of any kind.
USER_AGENT = "Epic-Jarvis-model-lab/1 (public catalogue search; no download)"

#: How many rows one search may ask for, and how many may be opened for their
#: file list. The search is ONE GET; each candidate opened is ONE more. Both
#: are capped so an owner's sentence can never become an unbounded crawl.
DEFAULT_LIMIT = 6
MAX_LIMIT = 12
DEFAULT_DETAIL = 3
MAX_DETAIL = 5

#: A response bigger than this is refused rather than read. The real search
#: answer for 12 rows is a few KB; a megabyte is already absurd.
MAX_RESPONSE_BYTES = 1 << 20

#: A query longer than this is not a model name.
MAX_QUERY = 120

#: The same 85% room `jarvis_model_recommendations.FIT_ROOM` uses for one card.
#: A test asserts the two constants still agree, so they cannot drift apart.
ROOM = 0.85

GIB = 1 << 30

#: The EXISTING gate actions this module calls. No new action name is invented.
ACTION_CATALOG = "browse_model_catalog"
ACTION_DOWNLOAD = "download_model"
ACTION_SWITCH = "switch_model"

#: The quantisation labels a person is usually served, best first. The match is
#: exact and verbatim: `UD-Q4_K_M` is a different file from `Q4_K_M`.
QUANT_PREFERENCE = ("Q4_K_M", "UD-Q4_K_M", "Q4_K_S", "UD-Q4_K_S",
                    "Q5_K_M", "Q5_K_S", "IQ4_XS", "IQ4_NL")

#: Where the existing catalogue gate's own tier lives. Kept for the report.
CATALOG_TIER = "auto"


class LabError(RuntimeError):
    """A step that could not run, with the reason in plain words."""


# --------------------------------------------------------------------------
#   Small numbers, kept in one place so every sentence quotes the same value
# --------------------------------------------------------------------------

def _number(value) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value) -> Optional[int]:
    num = _number(value)
    return int(num) if num is not None else None


def gib(n) -> Optional[float]:
    """Bytes as GiB, to two places."""
    num = _number(n)
    return round(num / GIB, 2) if num is not None else None


def _clean_tag(value, limit: int = 40) -> str:
    return str(value or "").strip()[:limit]


# --------------------------------------------------------------------------
#   The search
# --------------------------------------------------------------------------

def safe_query(text) -> str:
    """The owner's words as one search term, or ValueError.

    A URL, a token, a path or a line break is refused rather than repaired:
    this query is appended to one public URL, and a reference that needs
    repairing is a reference nobody should be searching for.
    """
    if not isinstance(text, str):
        raise ValueError("the search must be words")
    query = " ".join(text.split())
    if not query:
        raise ValueError("the search is empty")
    if len(query) > MAX_QUERY:
        raise ValueError("the search is longer than %d characters" % MAX_QUERY)
    low = query.lower()
    for bad in ("://", "\\", "..", "bearer ", "authorization:", "cookie:",
                "password=", "api_key=", "apikey=", "hf_"):
        if bad in low:
            raise ValueError("refusing a search that looks like a credential or "
                             "a URL: %r" % query)
    return query


def search_url(query: str, limit: int = DEFAULT_LIMIT) -> str:
    """The ONE search address, from validated words.

    The shape was measured against the live API on 2026-11-28:
    `?search=qwen3%208b&filter=gguf&sort=downloads&limit=3` answers a JSON list
    of objects with `id`, `downloads`, `likes`, `tags` and `pipeline_tag`.
    """
    query = safe_query(query)
    count = max(1, min(int(limit), MAX_LIMIT))
    params = urllib.parse.urlencode({"search": query, "filter": "gguf",
                                     "sort": "downloads", "limit": count})
    return SEARCH_URL + "?" + params


def _default_fetch(url: str, timeout: float) -> str:
    """The one outbound GET: plain, keyless, bounded and loopback-irrelevant.

    It reads at most `MAX_RESPONSE_BYTES`; anything bigger is refused rather
    than half-read, because a truncated JSON document would become a confident
    wrong list.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec - public listing
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise LabError("the catalogue answer was larger than %d bytes, so it "
                       "was not read" % MAX_RESPONSE_BYTES)
    return body.decode("utf-8", "replace")


def _ask_gate(action: str, detail: dict, prompt: str,
              gate: Optional[Callable] = None) -> dict:
    """The EXISTING approval gate, asked in code before the socket opens.

    At the shipped tier `browse_model_catalog` is "auto", so this returns at
    once; if the owner has made it "ask", `jarvis_gate.check` blocks for the
    answer, and a refusal stops the request. A gate that cannot be imported is
    a refusal, never a bypass.
    """
    if gate is not None:
        verdict = gate(action, detail, prompt)
    else:
        try:
            import jarvis_gate
        except Exception as exc:                     # noqa: BLE001 - fail closed
            return {"allowed": False, "tier": "unknown",
                    "reason": ("the approval gate is not available (%s), so "
                               "nothing was sent" % type(exc).__name__)}
        try:
            verdict = jarvis_gate.check(action, detail=detail, prompt=prompt)
        except Exception as exc:                     # noqa: BLE001 - fail closed
            return {"allowed": False, "tier": "unknown",
                    "reason": ("the approval gate could not answer (%s), so "
                               "nothing was sent" % type(exc).__name__)}
    if isinstance(verdict, dict):
        allowed = verdict.get("allowed") is True
        reason = str(verdict.get("reason") or "")
        tier = str(verdict.get("tier") or "")
    else:
        allowed = getattr(verdict, "allowed", False) is True
        reason = str(getattr(verdict, "reason", "") or "")
        tier = str(getattr(verdict, "tier", "") or "")
    if not allowed:
        reason = reason or "the catalogue read was refused"
    return {"allowed": allowed, "tier": tier, "reason": reason}


def _licence(tags) -> str:
    """Hugging Face's own `license:` tag, or "" - never inferred."""
    for tag in tags if isinstance(tags, (list, tuple)) else ():
        text = str(tag or "")
        if text.lower().startswith("license:"):
            return text.split(":", 1)[1][:40]
    return ""


def parse_search(raw, *, limit: int = DEFAULT_LIMIT) -> dict:
    """The live search answer as candidate rows, or ValueError.

    The live shape, measured 2026-11-28 (`search=qwen3%208b&filter=gguf`):
    a JSON LIST whose first row was
    `{"id": "Qwen/Qwen3-VL-8B-Instruct-GGUF", "downloads": 2727208,
      "likes": 233, "lastModified": null, "pipeline_tag": "image-text-to-text",
      "tags": ["gguf", "text-generation", "license:apache-2.0", ...]}`.
    A row whose `id` is not `owner/name` is DROPPED AND COUNTED, never repaired.
    """
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("the search answer was not JSON: %s" % exc)
    if not isinstance(data, list):
        raise ValueError("the search answer was not a list of repositories")
    count = max(1, min(int(limit), MAX_LIMIT))
    rows, dropped = [], 0
    for item in data:
        if not isinstance(item, dict):
            dropped += 1
            continue
        ref = str(item.get("id") or "").strip()
        if not H.REPO_ID.match(ref):
            dropped += 1
            continue
        rows.append({"ref": ref,
                     "downloads": _int(item.get("downloads")),
                     "likes": _int(item.get("likes")),
                     "pipeline_tag": _clean_tag(item.get("pipeline_tag"), 40),
                     "licence": _licence(item.get("tags")),
                     "source_url": SOURCE_URL % ref,
                     "tags": [_clean_tag(t, 40) for t in (item.get("tags") or [])
                              if isinstance(t, str)][:12]})
        if len(rows) >= count:
            break
    return {"rows": rows, "dropped": dropped}


def search(query, *, limit: int = DEFAULT_LIMIT,
           fetch: Optional[Callable[[str], str]] = None,
           gate: Optional[Callable] = None,
           timeout: float = 20.0) -> dict:
    """Look for GGUF repositories for `query`. ONE bounded GET, gated first."""
    query = safe_query(query)
    limit = max(1, min(int(limit), MAX_LIMIT))
    url = search_url(query, limit)
    verdict = _ask_gate(ACTION_CATALOG,
                        {"query_chars": len(query), "url": url,
                         "downloads_nothing": True},
                        "Look on the public Hugging Face catalogue for %r?" % query,
                        gate=gate)
    if not verdict["allowed"]:
        return {"ok": False, "query": query, "url": url, "action": ACTION_CATALOG,
                "tier": verdict["tier"] or CATALOG_TIER, "results": [],
                "why": verdict["reason"]}
    try:
        raw = (fetch or (lambda u: _default_fetch(u, timeout)))(url)
        parsed = parse_search(raw, limit=limit)
    except LabError as exc:
        return {"ok": False, "query": query, "url": url, "action": ACTION_CATALOG,
                "tier": verdict["tier"] or CATALOG_TIER, "results": [], "why": str(exc)}
    except Exception as exc:                         # noqa: BLE001 - said plainly
        return {"ok": False, "query": query, "url": url, "action": ACTION_CATALOG,
                "tier": verdict["tier"] or CATALOG_TIER, "results": [],
                "why": ("the public catalogue did not answer (%s); nothing was "
                        "read" % type(exc).__name__)}
    return {"ok": True, "query": query, "url": url, "action": ACTION_CATALOG,
            "tier": verdict["tier"] or CATALOG_TIER, "results": parsed["rows"],
            "dropped": parsed["dropped"], "why": ""}


# --------------------------------------------------------------------------
#   The quantisation files in one repository
# --------------------------------------------------------------------------

def quant_files(entries: list) -> list:
    """`[{label, files, bytes, missing_size}]`, one row per quant label.

    A split GGUF (`...-Q4_K_M-00001-of-00002.gguf`) names the same label in
    every shard, so the shards are SUMMED here - one download, one byte total.
    The vision projector is left out on purpose: `jarvis_hf_inspect` reports it
    as its own file, and a model's budget that folds it in would be wrong for
    every text-only use.
    """
    groups: dict = {}
    for entry in entries if isinstance(entries, list) else ():
        path = str((entry or {}).get("path") or "")
        if not H.is_gguf(path) or H.is_projector(path):
            continue
        labels = H.QUANT_LABEL.findall(path.rsplit("/", 1)[-1])
        label = labels[-1] if labels else ""
        key = label or "unlabelled"
        row = groups.setdefault(key, {"label": key, "files": [],
                                      "bytes": 0, "missing_size": False})
        row["files"].append(path)
        size = _int(entry.get("size"))
        if size is None:
            row["missing_size"] = True
        else:
            row["bytes"] += size
    return list(groups.values())


def pick_quant(groups: list) -> Optional[dict]:
    """The quant a person is usually served, in the listed preference order.

    A repository with ONE label needs no preference: that is the file. A
    repository with several and none of the preferred labels returns None, so
    the report lists them and asks which one - this module never guesses a
    quantisation.
    """
    rows = [g for g in groups if isinstance(g, dict) and g.get("label")
            and not g.get("missing_size")]
    if not rows:
        return None
    by_lower = {str(g["label"]).lower(): g for g in rows}
    for wanted in QUANT_PREFERENCE:
        hit = by_lower.get(wanted.lower())
        if hit is not None:
            return dict(hit, how="the usual %s" % wanted)
    if len(rows) == 1:
        return dict(rows[0], how="the only quant label in this repository")
    return None


# --------------------------------------------------------------------------
#   The fit, against THIS PC's measured cards
# --------------------------------------------------------------------------

def _band(need_gib: float, capacity_gib: float) -> str:
    """The recommendation module's own bands: 85% fits, 100% tight, else no."""
    if capacity_gib <= 0:
        return "no"
    ratio = need_gib / capacity_gib
    if ratio <= ROOM:
        return "fits"
    if ratio <= 1.0:
        return "tight"
    return "no"


def fit_check(need_bytes, cards: list) -> dict:
    """Will this file fit this PC? A measured answer, with the numbers.

    `cards` is `measured_gpus()`'s own shape (`name`, `vram_gb`). Nothing is
    inferred from the model's name or a published table: the file size is the
    repository's listing and the memory is `nvidia-smi`'s own total. The KV
    cache is not guessed; the answer says how much room is left for it.
    """
    need = gib(need_bytes)
    rows = []
    for card in cards if isinstance(cards, list) else ():
        if not isinstance(card, dict):
            continue
        vram = _number(card.get("vram_gb"))
        if vram is None or vram <= 0:
            continue
        rows.append({"name": _clean_tag(card.get("name") or "a graphics card", 80),
                     "vram_gb": round(vram, 1),
                     "usable_gib": round(vram * ROOM, 2)})
    out = {"ok": False, "fit": "unknown", "need_gib": need,
           "cards": rows, "why": ""}
    if need is None or need <= 0:
        out["why"] = ("the listing gave no size for this file, so no fit is "
                      "claimed")
        return out
    if not rows:
        out["why"] = ("no graphics card could be measured on this PC, so no fit "
                      "is claimed")
        return out
    best = max(rows, key=lambda r: (r["usable_gib"], r["vram_gb"]))
    pooled_vram = round(sum(r["vram_gb"] for r in rows), 2)
    pooled_usable = round(sum(r["usable_gib"] for r in rows), 2)
    single = _band(need, best["vram_gb"])
    together = _band(need, pooled_vram)
    if single in ("fits", "tight"):
        fit = single
    elif together in ("fits", "tight"):
        fit = "pooled"
    else:
        fit = "does not fit"
    left = round(best["usable_gib"] - need, 2)
    short = round(need - pooled_usable, 2)
    if fit == "fits":
        why = ("fits: the file is %.2f GiB and the %s (%.1f GB) has %.2f GiB "
               "usable at 85%%, leaving %.2f GiB for the conversation cache"
               % (need, best["name"], best["vram_gb"], best["usable_gib"], left))
    elif fit == "tight":
        why = ("fits, but only just: the file is %.2f GiB against the %s "
               "(%.1f GB, %.2f GiB usable at 85%%), leaving %.2f GiB for the "
               "conversation cache"
               % (need, best["name"], best["vram_gb"], best["usable_gib"], left))
    elif fit == "pooled":
        why = ("does not fit one card: the file is %.2f GiB and the %s (%.1f GB) "
               "holds %.2f GiB usable at 85%%. The measured cards together "
               "(%.1f GB) hold %.2f GiB usable, so it fits pooled"
               % (need, best["name"], best["vram_gb"], best["usable_gib"],
                  pooled_vram, pooled_usable))
    else:
        why = ("does not fit: the file is %.2f GiB; the %s (%.1f GB) has %.2f "
               "GiB usable at 85%% and the measured cards together (%.1f GB) "
               "have %.2f GiB usable, %.2f GiB short"
               % (need, best["name"], best["vram_gb"], best["usable_gib"],
                  pooled_vram, pooled_usable, short))
    out.update({"ok": fit in ("fits", "tight", "pooled"), "fit": fit,
                "why": why, "best_card": best["name"],
                "best_vram_gb": best["vram_gb"],
                "best_usable_gib": best["usable_gib"],
                "pooled_vram_gb": pooled_vram,
                "pooled_usable_gib": pooled_usable,
                "room_left_gib": left if fit in ("fits", "tight") else None,
                "short_gib": short if fit == "does not fit" else None})
    return out


def cards_here(*, read: Optional[Callable] = None,
               detect: Optional[Callable] = None) -> list:
    """This PC's cards, from the project's own measurement - every card.

    TWO readers, in this order, because the first one was measured to be the
    one that answers with the whole machine:

      1. `jarvis_bench.read_cards()` - the benchmark's direct `nvidia-smi`
         reader. Measured on this PC on 2026-11-28: it listed all THREE cards
         (RTX 2060 12 GB, RTX 2080 SUPER 8 GB, RTX 2080 SUPER 8 GB), while
         `jarvis_hardware.detect()` returned ONE 8 GB card because its
         nvidia-smi half did not run and only Ollama's log answered. A fit
         built on one card is how a 30 GB model looks affordable;
      2. `jarvis_model_recommendations.measured_gpus()` - the Hardware screen's
         reader, as the fallback when the bench's reader is absent or empty.

    Neither reader is trusted to invent a size: a card with no measured total
    is left out, and a PC that cannot be read is [], never a guessed card.
    """
    reader = read
    if reader is None:
        try:
            import jarvis_bench as B
            reader = B.read_cards
        except Exception:                            # noqa: BLE001 - try the other
            reader = None
    rows = []
    if reader is not None:
        try:
            cards = (reader() or {}).get("cards") or []
        except Exception:                            # noqa: BLE001 - try the other
            cards = []
        for card in cards if isinstance(cards, list) else ():
            if not isinstance(card, dict):
                continue
            name = _clean_tag(card.get("name") or "", 80)
            mb = _number(card.get("total_mb"))
            if not name or mb is None or mb <= 0:
                continue
            rows.append({"name": name, "vram_gb": round(mb / 1024.0, 1)})
    if rows:
        return rows
    try:
        import jarvis_model_recommendations as R
        rows = R.measured_gpus(detect) if detect is not None else R.measured_gpus()
    except Exception:                                # noqa: BLE001 - honest []
        return []
    return [row for row in (rows or []) if isinstance(row, dict)]


# --------------------------------------------------------------------------
#   Candidates: the search rows opened into real files and a fit
# --------------------------------------------------------------------------

def candidate(row: dict, entries: list, cards: list, *,
              context: int = 16384) -> dict:
    """One search row plus its file listing, as the report's candidate."""
    ref = str((row or {}).get("ref") or "").strip()
    groups = quant_files(entries)
    chosen = pick_quant(groups)
    mmproj = H.plan(entries)["mmproj"]
    need_bytes = None
    if chosen is not None:
        need_bytes = int(chosen.get("bytes") or 0) or None
    download_ref = ""
    if chosen is not None:
        download_ref = "hf.co/%s:%s" % (ref, chosen["label"])
    return {
        "ref": ref,
        "source_url": (row or {}).get("source_url") or (SOURCE_URL % ref),
        "downloads": _int((row or {}).get("downloads")),
        "likes": _int((row or {}).get("likes")),
        "pipeline_tag": _clean_tag((row or {}).get("pipeline_tag"), 40),
        "licence": _clean_tag((row or {}).get("licence"), 40),
        "quant": chosen["label"] if chosen else "",
        "quant_how": chosen.get("how", "") if chosen else "",
        "download_ref": download_ref,
        "file_bytes": need_bytes,
        "file_gib": gib(need_bytes),
        "files": list(chosen.get("files") or []) if chosen else [],
        "quants": [{"label": g["label"], "bytes": g["bytes"],
                    "files": list(g["files"]),
                    "missing_size": bool(g.get("missing_size"))}
                   for g in groups],
        "mmproj_files": list(mmproj.get("files") or []),
        "mmproj_bytes": int(mmproj.get("bytes") or 0),
        "problems": H.problems(entries),
        "context": int(context),
        "fit": fit_check(need_bytes, cards),
    }


def candidates(query, *, limit: int = DEFAULT_LIMIT, detail: int = DEFAULT_DETAIL,
               context: int = 16384, cards: Optional[list] = None,
               fetch: Optional[Callable[[str], str]] = None,
               gate: Optional[Callable] = None,
               timeout: float = 20.0) -> dict:
    """Search, then open up to `detail` repositories' own file lists.

    ONE search GET plus ONE listing GET per opened repository. A repository
    whose listing cannot be read is NAMED in `skipped`, never dropped silently;
    the rest of the answer still comes back.
    """
    found = search(query, limit=limit, fetch=fetch, gate=gate, timeout=timeout)
    if not found.get("ok"):
        return dict(found, candidates=[], skipped=[], cards=cards or [])
    cards = cards if isinstance(cards, list) else cards_here()
    rows = list(found.get("results") or [])[:max(1, min(int(detail), MAX_DETAIL))]
    out, skipped = [], []
    for row in rows:
        ref = row["ref"]
        try:
            entries = H.read_tree(ref, fetch=fetch, timeout=timeout)
        except Exception as exc:                     # noqa: BLE001 - named below
            skipped.append({"ref": ref,
                            "why": ("its file list could not be read (%s)"
                                    % type(exc).__name__)})
            continue
        out.append(candidate(row, entries, cards, context=context))
    return dict(found, candidates=out, skipped=skipped, cards=cards)


# --------------------------------------------------------------------------
#   The download: the EXISTING card and the EXISTING handler
# --------------------------------------------------------------------------

def download(candidate_row: dict, *, install: Optional[Callable] = None,
             quant: str = "") -> dict:
    """Download the candidate through `jarvis_models.install`, ONE card.

    `install` is the handler seam; left out, the model manager's own
    `install()` is used. That handler raises the `download_model` card (tier
    "ask") and starts the pull only after the yes, so this function starts no
    pull and writes no file of its own.
    """
    candidate_row = candidate_row if isinstance(candidate_row, dict) else {}
    ref = str(candidate_row.get("ref") or "").strip()
    if not H.REPO_ID.match(ref):
        return {"ok": False, "ref": ref, "card": ACTION_DOWNLOAD,
                "reason": "the candidate is not a repository id, so nothing was "
                          "asked for"}
    label = _clean_tag(quant or candidate_row.get("quant") or "", 40)
    available = {str(q.get("label") or ""): q
                 for q in candidate_row.get("quants") or []
                 if isinstance(q, dict)}
    if not label:
        return {"ok": False, "ref": ref, "card": ACTION_DOWNLOAD,
                "reason": ("no quantisation was chosen; this repository offers: "
                           + (", ".join(sorted(available)) or "none the listing "
                              "names"))}
    if available and label not in available:
        return {"ok": False, "ref": ref, "card": ACTION_DOWNLOAD,
                "reason": ("%s is not a quant label this repository lists; it "
                           "offers: %s" % (label, ", ".join(sorted(available))))}
    if available and available[label].get("missing_size"):
        return {"ok": False, "ref": ref, "card": ACTION_DOWNLOAD,
                "reason": ("the listing gives no size for %s, so nothing was "
                           "asked for" % label)}
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}", label):
        return {"ok": False, "ref": ref, "card": ACTION_DOWNLOAD,
                "reason": ("%r is not a model tag, so nothing was asked for"
                           % label)}
    download_ref = "hf.co/%s:%s" % (ref, label)
    try:
        # The model manager cannot look up this site's sizes, so the check for
        # free space before the card is told the listing's own number.
        import jarvis_download_retry
        jarvis_download_retry.arm()
        jarvis_download_retry.expect_size(
            download_ref, int((available.get(label) or {}).get("bytes") or 0)
            + int(candidate_row.get("mmproj_bytes") or 0))
    except Exception:                                # noqa: BLE001 - older install
        pass
    if install is None:
        try:
            import jarvis_models as MODELS
        except Exception as exc:                     # noqa: BLE001 - said plainly
            return {"ok": False, "ref": download_ref, "card": ACTION_DOWNLOAD,
                    "reason": ("the model manager is not on this backend (%s), so "
                               "nothing was downloaded"
                               % type(exc).__name__)}
        # A getattr fallback, deliberately: the deploy's cross-file guard
        # requires an unguarded `jarvis_models.install` read to be bound by
        # every published base it may refresh, and an older base legitimately
        # predates the download handler. So this is the module's own
        # `getattr()` fallback (the shape `tools/reconcile_live_backend.py`
        # documents as "not required"), and a manager without it refuses in
        # plain words instead of raising AttributeError on the owner's PC.
        install = getattr(MODELS, "install", None)
        if not callable(install):
            return {"ok": False, "ref": download_ref, "card": ACTION_DOWNLOAD,
                    "reason": ("the model manager on this backend has no "
                               "download handler, so nothing was downloaded")}
    try:
        answer = install(download_ref)
    except Exception as exc:                         # noqa: BLE001 - said plainly
        return {"ok": False, "ref": download_ref, "card": ACTION_DOWNLOAD,
                "reason": ("the download route stopped (%s); nothing is claimed"
                           % type(exc).__name__)}
    answer = dict(answer) if isinstance(answer, dict) else {}
    answer.setdefault("reason", "")
    answer["ref"] = download_ref
    answer["card"] = ACTION_DOWNLOAD
    answer["ok"] = answer.get("ok") is True
    # The handler's own words for every state it can be in. Nothing here turns
    # "refused" into "downloaded", and nothing promises a future one.
    if not answer["ok"]:
        answer["state"] = ("not downloaded: " + (str(answer.get("reason") or
                                                 "the route did not say why")))
    elif answer.get("already_installed"):
        answer["state"] = "already on this machine; nothing was downloaded again"
    elif answer.get("cancelled"):
        answer["state"] = ("cancelled; the bytes already fetched are kept by "
                           "Ollama, so a later pull resumes")
    else:
        answer["state"] = "downloaded and on this machine now"
    return answer


def use_now(ref: str, *, switch: Optional[Callable] = None) -> dict:
    """Use the model now, through the EXISTING `switch_model` card.

    `jarvis_models.switch_to()` raises the card itself and changes the model
    record only after the yes. This function adds no way around it.
    """
    if switch is None:
        try:
            import jarvis_models as MODELS
        except Exception as exc:                     # noqa: BLE001 - said plainly
            return {"ok": False, "ref": str(ref), "card": ACTION_SWITCH,
                    "reason": ("the model manager is not on this backend (%s), so "
                               "nothing was switched" % type(exc).__name__)}
        switch = MODELS.switch_to
    try:
        answer = switch(str(ref), why="the model lab offered it")
    except Exception as exc:                         # noqa: BLE001 - said plainly
        return {"ok": False, "ref": str(ref), "card": ACTION_SWITCH,
                "reason": ("the switch route stopped (%s); nothing is claimed"
                           % type(exc).__name__)}
    answer = dict(answer) if isinstance(answer, dict) else {}
    answer["card"] = ACTION_SWITCH
    return answer


# --------------------------------------------------------------------------
#   The benchmark: jarvis_bench's own speed suite, on its own server
# --------------------------------------------------------------------------

def _bench_module():
    try:
        import jarvis_bench as B
        return B
    except Exception:                                # noqa: BLE001 - reported
        return None


def _same_ref(a: str, b: str) -> bool:
    """Model names equal with or without `:latest`, case-insensitively."""
    left = str(a or "").strip().lower()
    right = str(b or "").strip().lower()
    if left.endswith(":latest"):
        left = left[: -len(":latest")]
    if right.endswith(":latest"):
        right = right[: -len(":latest")]
    return left == right


def bench(ref: str, *, ctx: int = 16384, lane: str = "everyday",
          bench_mod=None, store=None) -> dict:
    """Measure ONE installed model with `jarvis_bench`'s own speed suite.

    The order is `jarvis_bench._suites_work`'s order, and it is the point:
    the resident model is unloaded (`pause_for_run`), a throwaway server is
    started on the measured card, the suite runs, the server is stopped, and
    the previous model is loaded back and PROVED from `/api/ps` (`warm_back`).
    A lane that did not come back is reported as not back, never as restored.

    The speed suite reads one fixed prompt three times, with fresh text each
    time so Ollama's prefix cache cannot dress a repeat up as a prefill, and it
    measures what `jarvis_bench` measures: decode tokens a second, prompt
    tokens a second, cold load, the loaded size, and whether 100% of it is on
    the card.
    """
    B = bench_mod or _bench_module()
    if B is None:
        return {"ok": False, "ref": str(ref),
                "why": ("the benchmark engine is not on this backend, so "
                        "nothing was measured"), "paused": [], "restored": [],
                "restore_ok": True}
    try:
        choice = B.card_choice(lane)
    except Exception as exc:                         # noqa: BLE001 - said plainly
        return {"ok": False, "ref": str(ref), "paused": [], "restored": [],
                "restore_ok": True,
                "why": "the cards could not be read (%s)" % type(exc).__name__}
    if not choice.get("ok"):
        return {"ok": False, "ref": str(ref), "choice": choice,
                "paused": [], "restored": [], "restore_ok": True,
                "why": choice.get("why") or "the cards could not be read"}
    state = {"paused": [], "server": {}}
    out = {"ok": False, "ref": str(ref), "lane": lane, "ctx": int(ctx),
           "choice": choice, "why": "", "result": None, "identity": {},
           "stored": False, "paused": [], "restored": [], "restore_ok": None,
           "restore_why": "", "stopped": None}
    try:
        try:
            out.update(_bench_once(B, ref, ctx, lane, choice, state, store))
        except Exception as exc:                     # noqa: BLE001 - said plainly
            out["ok"] = False
            out["why"] = ("the benchmark stopped (%s); nothing was measured"
                          % type(exc).__name__)
    finally:
        try:
            stopped = B.stop_throwaway(state["server"])
        except Exception as exc:                     # noqa: BLE001 - said plainly
            stopped = {"stopped": False,
                       "why": "the throwaway server could not be stopped (%s)"
                              % type(exc).__name__}
        out["stopped"] = stopped.get("stopped")
        if stopped.get("why"):
            out["stop_why"] = stopped["why"]
        paused = state["paused"]
        out["paused"] = list(paused)
        if paused:
            try:
                warm = B.warm_back(paused)
            except Exception as exc:                 # noqa: BLE001 - said plainly
                warm = {"ok": False, "restored": [], "wrong": [],
                        "why": ("the previous model could not be warmed back "
                                "(%s)" % type(exc).__name__)}
            out["restored"] = list(warm.get("restored") or [])
            out["restore_ok"] = warm.get("ok") is True
            out["restore_why"] = str(warm.get("why") or "")
            out["restore_proof"] = list(warm.get("proof") or [])
        else:
            out["restore_ok"] = True
    return out


def _bench_once(B, ref: str, ctx: int, lane: str, choice: dict,
                state: dict, store=None) -> dict:
    """Everything between the card check and the restore; never stops anything."""
    paused = B.pause_for_run(lane)
    state["paused"] = list(paused.get("paused") or [])
    server = B.start_throwaway(choice=choice, ctx=ctx)
    state["server"] = server or {}
    if not server.get("ok"):
        return {"ok": False,
                "why": server.get("why") or "the bench server would not start"}
    names = B.installed_models(server["url"])
    if names is None:
        return {"ok": False,
                "why": "the bench server did not list its models"}
    if not any(_same_ref(name, ref) for name in names):
        return {"ok": False,
                "why": ("%s is not installed on this PC, so there is nothing to "
                        "measure" % ref)}
    identity = B.model_identity(server["url"], ref)
    result = B.run_speed_suite(server["url"], ref, int(ctx))
    stored = False
    if result.get("ok"):
        try:
            row = B.scorecard_row(
                run_id="lab-" + time.strftime("%Y%m%d-%H%M%S") + "-"
                       + uuid.uuid4().hex[:6],
                identity=identity or {}, lane=lane,
                suite={"id": "speed", "label": "Speed"},
                model=str(ref), ctx=int(ctx), result=result)
            (store or B.ScoreLog()).append(row)
            stored = True
        except Exception:                            # noqa: BLE001 - the numbers stand
            stored = False
    return {"ok": bool(result.get("ok")), "result": result,
            "identity": identity or {}, "stored": stored,
            "why": str(result.get("why") or "")}


# --------------------------------------------------------------------------
#   The preset the owner is on now, and the comparison
# --------------------------------------------------------------------------

def _lanes_of(presets) -> dict:
    return getattr(presets, "LANES", {}) if presets is not None else {}


def baseline(*, presets=None) -> dict:
    """The preset the owner is on, and the model it uses, read from the table.

    `jarvis_presets.choice()` is the owner's last applied preset; with none
    applied the first row of the shipped table is named, and `how` says so.
    Nothing is guessed: an unreadable table is an honest `ok: False`.
    """
    if presets is None:
        try:
            import jarvis_presets as presets
        except Exception as exc:                     # noqa: BLE001 - said plainly
            return {"ok": False, "preset": "", "model": "", "lane": "",
                    "why": ("the preset table is not on this backend (%s)"
                            % type(exc).__name__)}
    try:
        rows = list(getattr(presets, "PRESETS", ()) or ())
    except Exception:                                # noqa: BLE001 - said plainly
        rows = []
    if not rows:
        return {"ok": False, "preset": "", "model": "", "lane": "",
                "why": "the preset table has no rows, so nothing is named"}
    try:
        chosen = presets.choice()
    except Exception:                                # noqa: BLE001 - no preset yet
        chosen = None
    row = presets.by_id(chosen) if chosen else None
    how = "the preset applied on this PC"
    if row is None:
        row = rows[0]
        how = "the first preset row (no preset has been applied on this PC)"
    lane = "pooled" if str(getattr(row, "lane", "")) == "pooled" else (
        "coding" if str(getattr(row, "lane", "")) == "coding" else "everyday")
    return {"ok": True, "preset": str(getattr(row, "id", "")),
            "title": str(getattr(row, "title", "")),
            "model": str(getattr(row, "model", "")),
            "context": _int(getattr(row, "context", 0)) or 0,
            "lane": lane, "how": how,
            "lanes": sorted(_lanes_of(presets))}


def _stored_speed(model: str, bench_mod) -> Optional[dict]:
    """The newest stored speed suite for `model`, from jarvis_bench's store."""
    if bench_mod is None or not model:
        return None
    try:
        cards = bench_mod.latest_scorecards()
    except Exception:                                # noqa: BLE001 - no store
        return None
    for (name, suite), row in (cards or {}).items():
        if suite == "speed" and _same_ref(str(name), model):
            return row if isinstance(row, dict) else None
    return None


def stored_speed(model: str, *, bench_mod=None) -> Optional[dict]:
    """The newest stored speed measurement for `model` on this PC, or None.

    A PUBLIC read of `jarvis_bench`'s own scorecards (the same store the Brain's
    benchmark history shows): no model is called, no server is started and
    nothing is written. The chat lane uses it so "how fast is it" can quote a
    measurement that really ran instead of guessing at one.
    """
    return _stored_speed(str(model or ""), bench_mod or _bench_module())


def compare_stored(model: str, *, base: Optional[dict] = None,
                   bench_mod=None) -> dict:
    """Two stored measurements set against each other - `model` vs the preset's.

    Both sides come from `jarvis_bench`'s store on THIS PC: the named model's
    newest speed suite and the current preset model's. Neither is a run started
    here, so `compare()`'s own words are used but the answer says where both
    numbers came from. With no stored number there is no comparison and the
    reason says exactly that.
    """
    base = base if isinstance(base, dict) else baseline()
    row = stored_speed(model, bench_mod=bench_mod)
    if not row:
        return {"ok": False, "base_model": str((base or {}).get("model") or ""),
                "new_tps": None, "base_tps": None, "delta_pct": None,
                "why": ("no stored speed measurement for %s on this PC, so "
                        "there is nothing to compare" % str(model or "that model"))}
    fps = _number(row.get("decode_tps"))
    if fps is None:
        return {"ok": False, "base_model": str((base or {}).get("model") or ""),
                "new_tps": None, "base_tps": None, "delta_pct": None,
                "why": ("the stored speed row for %s carries no tokens-a-second "
                        "number, so there is nothing to compare"
                        % str(model or "that model"))}
    out = compare({"result": {"decode_tps": fps}}, base,
                  bench_mod=bench_mod or _bench_module())
    out["stored"] = True
    out["stored_at"] = row.get("at")
    out["stored_ctx"] = row.get("ctx")
    return out


def compare(bench_result: dict, base: dict, *, bench_mod=None) -> dict:
    """The measured number against the current model's stored number.

    Both sides are measurements: this run's speed suite and the newest speed
    suite stored on this PC for the preset's model. With no stored number there
    is no comparison, and the answer says exactly that instead of using a
    published figure.
    """
    base = base if isinstance(base, dict) else {}
    model = str(base.get("model") or "")
    result = (bench_result or {}).get("result") or {}
    new_tps = _number(result.get("decode_tps"))
    out = {"ok": False, "base_model": model, "new_tps": new_tps,
           "base_tps": None, "delta_pct": None, "why": ""}
    if new_tps is None:
        out["why"] = ("the benchmark produced no tokens-a-second number, so "
                      "there is nothing to compare")
        return out
    if not model:
        out["why"] = "no preset model was read, so there is nothing to compare"
        return out
    B = bench_mod or _bench_module()
    row = _stored_speed(model, B)
    old = _number((row or {}).get("decode_tps"))
    out["base_tps"] = old
    out["base_measured_at"] = (row or {}).get("at")
    out["base_ctx"] = (row or {}).get("ctx")
    if old is None or old <= 0:
        out["why"] = ("no stored speed measurement for %s on this PC, so I am "
                      "not comparing tokens a second" % model)
        return out
    out["ok"] = True
    out["delta_pct"] = round((new_tps - old) / old * 100.0, 1)
    out["why"] = ("%s measured %.1f tokens a second; the newest stored speed "
                  "suite for %s measured %.1f, so this is %+.1f%%"
                  % (base.get("title") or base.get("preset") or "the preset",
                     new_tps, model, old, out["delta_pct"]))
    return out


# --------------------------------------------------------------------------
#   The preset offer - a proposal, and one carded road the owner may take
# --------------------------------------------------------------------------

def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return slug[:48] or "lab-model"


def preset_proposal(candidate_row: dict, bench_result: Optional[dict],
                    base: Optional[dict], *, ctx: Optional[int] = None) -> dict:
    """A new preset row in `jarvis_presets.Preset`'s own fields.

    This is DATA, not a write: adding a row to `jarvis_presets.PRESETS` is a
    code change, and this module does not pretend otherwise. `offer_preset`
    says which existing carded action can use the model now.
    """
    candidate_row = candidate_row if isinstance(candidate_row, dict) else {}
    fit = candidate_row.get("fit") or {}
    result = (bench_result or {}).get("result") or {}
    ref = str(candidate_row.get("ref") or "")
    label = str(candidate_row.get("quant") or "")
    lane = "main" if fit.get("fit") in ("fits", "tight") else "pooled"
    context = int(ctx or candidate_row.get("context") or 16384)
    tps = _number(result.get("decode_tps"))
    model = str(candidate_row.get("download_ref") or "")
    title = "%s (%s)" % (ref.rsplit("/", 1)[-1] or ref, label or "GGUF")
    measured = {}
    if tps is not None:
        measured = {"tokens_per_s": tps,
                    "prompt_tokens_per_s": _number(result.get("prompt_tps")),
                    "context": int(result.get("ctx") or context),
                    "source": "jarvis_bench speed suite on this PC",
                    "at": int(time.time())}
    cost_bits = []
    if candidate_row.get("file_gib") is not None:
        cost_bits.append("%.2f GiB to download" % candidate_row["file_gib"])
    if tps is not None:
        cost_bits.append("%.1f tokens a second measured" % tps)
    worse = ("It is measured at one window on one card, not across every window "
             "the everyday lane serves, and its conversation-cache need is not "
             "measured here.")
    cost = "; ".join(cost_bits) or "no measurement yet"
    # `.capitalize()` would lowercase the rest ("GiB" -> "gib"), so only the
    # first character moves.
    cost = cost[0].upper() + cost[1:]
    worse = ("It is measured at one window on one card, not across every window "
             "the everyday lane serves, and its conversation-cache need is not "
             "measured here.")
    return {"id": "lab-" + _slug(ref + "-" + label),
            "title": title[:80],
            "focus": "found and measured by the model lab",
            "what": ("%s at %s, %s" % (ref, label or "GGUF",
                                       fit.get("why") or "fit not measured")),
            "cost": cost,
            "worse": worse,
            "model": model,
            "lane": lane,
            "context": context,
            "measured": measured,
            "source_url": candidate_row.get("source_url") or "",
            "note": ("adding this row to the preset table is a code change; "
                     "nothing here writes that table")}


def offer_preset(proposal: dict) -> dict:
    """What the owner can do with the proposal - and what this offer is NOT.

    No existing action creates a preset: `models_create` makes a tuned copy of
    a model for a preset that already exists, so it does not fit here, and
    raising a card whose handler could not honour it would be a false card.
    The offer is therefore a PROPOSAL plus the one existing carded road that
    can use the model now, `switch_model`; this function raises nothing.
    """
    proposal = proposal if isinstance(proposal, dict) else {}
    return {"proposal": proposal,
            "card": "",
            "action": "",
            "switch_action": ACTION_SWITCH,
            "why": ("no action in this backend creates a preset: a preset is a "
                    "row in the preset table, and adding one is a code change. "
                    "This is a proposal, not a write, and no card was raised."),
            "switch_why": ("to use it now, the existing switch_model card is the "
                           "road (`jarvis_models.switch_to`); nothing is switched "
                           "here, and nothing switches without that card's yes.")}


# --------------------------------------------------------------------------
#   The report
# --------------------------------------------------------------------------

def report(candidate_row: dict, *, base: Optional[dict] = None,
           download_result: Optional[dict] = None,
           bench_result: Optional[dict] = None,
           comparison: Optional[dict] = None,
           proposal: Optional[dict] = None,
           offer: Optional[dict] = None,
           at: Optional[int] = None) -> dict:
    """The measured pipeline as ONE block of data - no printed claim of its own."""
    candidate_row = candidate_row if isinstance(candidate_row, dict) else {}
    bench_result = bench_result if isinstance(bench_result, dict) else None
    result = (bench_result or {}).get("result") or {}
    return {
        "at": int(at if at is not None else time.time()),
        "model": str(candidate_row.get("ref") or ""),
        "source_url": str(candidate_row.get("source_url") or ""),
        "quant": str(candidate_row.get("quant") or ""),
        "download_ref": str(candidate_row.get("download_ref") or ""),
        "file_bytes": candidate_row.get("file_bytes"),
        "file_gib": candidate_row.get("file_gib"),
        "mmproj_bytes": candidate_row.get("mmproj_bytes"),
        "fit": candidate_row.get("fit") or {},
        "context": candidate_row.get("context"),
        "download": download_result,
        "bench": None if bench_result is None else {
            "ok": bench_result.get("ok") is True,
            "lane": bench_result.get("lane"),
            "ctx": bench_result.get("ctx"),
            "card": (bench_result.get("choice") or {}).get("name"),
            "cards": (bench_result.get("choice") or {}).get("indexes"),
            "tokens_per_s": _number(result.get("decode_tps")),
            "prompt_tokens_per_s": _number(result.get("prompt_tps")),
            "cold_load_ms": _number(result.get("cold_load_ms")),
            "size_bytes": _int(result.get("size")),
            "size_vram_bytes": _int(result.get("size_vram")),
            "spill_bytes": _int(result.get("spill_bytes")),
            "on_card_percent": _int(result.get("on_card_percent")),
            "seconds": _number(result.get("seconds")),
            "repeats": _int(result.get("repeats")),
            "stored": bench_result.get("stored") is True,
            "why": str(bench_result.get("why") or ""),
            "paused": list(bench_result.get("paused") or []),
            "restored": list(bench_result.get("restored") or []),
            "restore_ok": bench_result.get("restore_ok"),
            "restore_why": str(bench_result.get("restore_why") or ""),
        },
        "baseline": base or {},
        "comparison": comparison or {},
        "proposal": proposal or {},
        "offer": offer or {},
    }


def words(rep: dict) -> str:
    """The report in plain sentences; every figure is a field of `report()`."""
    rep = rep if isinstance(rep, dict) else {}
    lines = []
    model = rep.get("model") or "the model"
    quant = rep.get("quant") or "no quant label"
    file_gib = rep.get("file_gib")
    lines.append("%s, %s%s." % (
        model, quant,
        " - %.2f GiB" % file_gib if file_gib is not None else " - size not in the listing"))
    fit = rep.get("fit") or {}
    if fit.get("why"):
        lines.append("Fit: " + str(fit["why"]) + ".")
    else:
        lines.append("Fit: not measured, so not claimed.")
    download = rep.get("download")
    if download is None:
        lines.append("Download: not attempted, so no card was raised and "
                     "nothing was downloaded.")
    elif download.get("ok"):
        lines.append("Download: " + str(download.get("state") or "the route said "
                                       "ok") + " (ref %s)." % download.get("ref"))
    else:
        lines.append("Download: " + str(download.get("state") or "not downloaded")
                     + ".")
    bench = rep.get("bench")
    if bench is None:
        lines.append("Benchmark: not run, so there is no number.")
    elif not bench.get("ok"):
        lines.append("Benchmark: nothing was measured - %s."
                     % (bench.get("why") or "the run did not finish"))
    else:
        bits = []
        if bench.get("tokens_per_s") is not None:
            bits.append("%.1f tokens a second decode" % bench["tokens_per_s"])
        if bench.get("prompt_tokens_per_s") is not None:
            bits.append("%.0f tokens a second prompt" % bench["prompt_tokens_per_s"])
        if bench.get("cold_load_ms") is not None:
            bits.append("cold load %.1f s" % (bench["cold_load_ms"] / 1000.0))
        if bench.get("size_bytes") is not None:
            loaded = "%.2f GiB loaded" % (bench["size_bytes"] / GIB)
            if bench.get("spill_bytes"):
                loaded += ", %.0f MiB not on the card" % (
                    bench["spill_bytes"] / (1 << 20))
            else:
                loaded += ", all of it on the card"
            bits.append(loaded)
        lines.append("Benchmark: %s at %s tokens on %s%s."
                     % ("; ".join(bits) or "the suite ran without a number",
                        f"{bench['ctx']:,}" if bench.get("ctx") else "an unknown window",
                        bench.get("card") or "a measured card",
                        (" (stored in the benchmark history)"
                         if bench.get("stored") else "")))
        paused = bench.get("paused") or []
        if paused:
            names = "; ".join("%s on port %s" % (p.get("model"), p.get("port"))
                              for p in paused)
            if bench.get("restore_ok"):
                lines.append("Left as it was: paused %s, then warmed back %s."
                             % (names, ", ".join(bench.get("restored") or [])
                                or "and proved from /api/ps"))
            else:
                lines.append("NOT put back: paused %s, and the warm-back did not "
                             "succeed: %s."
                             % (names, bench.get("restore_why") or "no reason given"))
        else:
            lines.append("Left as it was: nothing was resident to pause.")
    comparison = rep.get("comparison") or {}
    if comparison.get("ok"):
        lines.append("Comparison: " + str(comparison.get("why")) + ".")
    elif comparison.get("why"):
        lines.append("Comparison: " + str(comparison["why"]) + ".")
    else:
        lines.append("Comparison: not made.")
    proposal = rep.get("proposal") or {}
    if proposal:
        lines.append("Preset: as a proposal only - %s on the %s lane at %s "
                     "tokens. %s"
                     % (proposal.get("title"), proposal.get("lane"),
                        f"{proposal.get('context'):,}" if proposal.get("context") else "?",
                        proposal.get("note") or ""))
    offer = rep.get("offer") or {}
    if offer.get("why"):
        lines.append("Offer: " + str(offer["why"]))
    return "\n".join(lines)


if __name__ == "__main__":                            # pragma: no cover
    import sys
    if len(sys.argv) < 2:
        print("usage: python jarvis_model_lab.py <search words> [context]")
        raise SystemExit(2)
    _ctx = int(sys.argv[2]) if len(sys.argv) > 2 else 16384
    _found = candidates(sys.argv[1], context=_ctx)
    print(json.dumps(_found, indent=2)[:12000])
    if _found.get("ok"):
        print()
        for _row in _found.get("candidates") or []:
            print(words(report(_row)))
            print()
