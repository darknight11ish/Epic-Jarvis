"""jarvis_tool_router.py - the in-place tool router (PR2).

WHAT THIS REPLACES, AND WHY IN PLACE. PR0 measured the old selector on a
40-prompt corpus: on the owner's live config 10 of 40 prompts fell back to
EVERY offered schema (151,520 of the corpus's 179,628 schema tokens), and 9 of
those 10 were questions whose only matching hints belonged to tools that are
switched OFF. The old selector is `jarvis_agent.tool_diet_selection` + the
hand-written `TOOL_HINTS` table. The owner's ruling (Decision 1, 2026-11-29
13:20 PT) is that the router REPLACES that selector in place - same function,
same return contract for the rest of the turn - and reuses `more_tools` /
`opened_groups` for any extra tools, instead of adding a second parallel
selector or a second group-loading tool. This module is the engine behind that
replacement; `jarvis_agent` keeps owning the wiring, the sticky (monotonic)
tool union and `more_tools`.

WHAT IT SELECTS WITH (the spec's Signals A-D, all deterministic):
  A. lexical  - the owner's own words, tokenised and matched against each
                tool's own vocabulary (its name, description, display group,
                gate lookup name), weighted by how rare a word is here;
  B. domain   - the existing `TOOL_HINTS` regex table and the display group's
                own words, so nothing the old selector recognised is lost;
  C. BM25     - a stdlib BM25 over the same per-tool vocabulary, so a word the
                hand-written hints never listed still finds its tool;
  D. embed    - OPTIONAL, `embed_fn=None` by default. When a caller supplies
                one it is used for a small cosine re-rank, its vectors are
                cached on disk keyed by the registry's hash (never the
                question), and ANY failure silently leaves A/B/C in charge.
                No module, network, model or third-party import is needed for
                A/B/C and none of them is touched here.

THE FALLBACK (Decision 4). No enabled tool matching is never "send all 46
schemas" any more: if a switched-OFF tool matched, the turn gets only the
minimal escape set (the allowed core tools, the owner's own settings door, and
`more_tools` when the existing reachability rules give it a schema) so the
Truth Card's OFF list can be answered honestly; chitchat gets the same escape
set. The full-list dump is eliminated on this path.

THE MONOTONIC UNION IS A STABLE PREFIX (Decision 5, owner ruling Q2 of
2026-11-30). `select_tools_for_turn` takes the tools this chat already showed
and returns those names IN THE SAME ORDER first, with this turn's new pick
appended at the end in first-seen order - so turn N's `tools` array starts
with turn N-1's exact bytes and only grows. Nothing already shown is ever
reordered or removed, which is what keeps Ollama's KV-cache prefix valid.
The union is bounded by the OFFERED set's size (it can never exceed the tools
this turn may use), and a conversation's carried list is remembered in
`_SHOWN`, in memory, for up to `_SHOWN_MAX` conversations (the same bounded
shape `jarvis_agent`'s legacy `_STICKY` uses). Callers that pass
`history_shown` explicitly keep full control; a `history_cap` smaller than the
offered set can still trim the OLDEST carried names, and the payload then
says so rather than pretending the prefix held. The TTFT re-measurement is
owed after this lands (the 2026-11-30 report measured the old canonical
order).

TELEMETRY (Decision 8). `select_tools_for_turn` returns a zero-PII
`telemetry` record: question LENGTH (never its words), selected names and
count, their display groups, the fallback mode, how many schemas' tokens were
shown, whether the embedder was used, and how long selection took. It never
contains the question, an owner word or a tool result.

FLAG. `[tools] dynamic_tool_routing`: `"off"` is today's exact behaviour,
`"shadow"` (the default while this is being proven) computes and records the
new selection but still sends the legacy schemas, `"on"` sends the new
selection and the new fallback. A missing key means `"shadow"`; a config that
cannot be read or a value nobody offered means `"off"` (fail closed to today's
bytes).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from typing import Any, Iterable, Mapping, Optional

#: The switch's values. A missing key means DEFAULT_MODE; an unreadable config
#: or an unknown value means "off" (today's exact bytes).
MODES = ("off", "shadow", "on")
DEFAULT_MODE = "shadow"

#: The weight of the optional embedding signal when one is supplied.
EMBED_WEIGHT = 0.35
#: BM25 constants, the textbook defaults.
BM25_K1 = 1.2
BM25_B = 0.75
#: A single shared word counts on its own only above this score; two shared
#: words, a hint hit or a named thing count on their own (see `_ranked`).
SINGLE_WORD_MATCH_SCORE = 1.6
#: The score a match normally reaches; kept for callers and tests that want a
#: single documented floor.
MATCH_SCORE = 0.9
#: How many tools one turn carries forward for a caller that passes no
#: `history_cap` and no `conversation_id` (kept in step with jarvis_agent's
#: MAX_STICKY_TOOLS). With a `conversation_id` the default is the OFFERED set's
#: size instead: the carried list may grow to every tool the turn may use, so
#: a new pick is never hidden, and it stops growing there (owner ruling Q2).
DEFAULT_HISTORY_CAP = 9
#: Conversations whose shown-tools order is remembered at once; the oldest is
#: forgotten first (the same bound jarvis_agent's `_STICKY` uses).
_SHOWN_MAX = 200
_SHOWN: dict = {}                     # conversation_id -> tuple(names, shown order)
_SHOWN_LOCK = threading.Lock()
_STATE_RX = re.compile(r"^[A-Za-z0-9._:+-]{1,128}$")


def _state_key(conversation_id) -> str:
    """A conversation id this module may key carried tools on, or "".

    Deliberately narrow: the apps send short opaque ids; a key that is not a
    plain string of that shape is ignored (the turn is simply not sticky).
    """
    if not isinstance(conversation_id, str):
        return ""
    cid = conversation_id.strip()
    return cid if _STATE_RX.match(cid) else ""


def shown_tools(conversation_id) -> list:
    """The tools this conversation's last routed turn showed, in order."""
    cid = _state_key(conversation_id)
    if not cid:
        return []
    with _SHOWN_LOCK:
        return list(_SHOWN.get(cid, ()))


def reset_shown_tools(conversation_id=None) -> None:
    """Forget one conversation's carried order (`None`: every one).

    Called when the message prefix is compacted - the cached prefix is gone
    anyway - and by the tests."""
    cid = _state_key(conversation_id) if conversation_id is not None else None
    with _SHOWN_LOCK:
        if conversation_id is None:
            _SHOWN.clear()
        elif cid:
            _SHOWN.pop(cid, None)


def _remember_shown_tools(conversation_id, names) -> None:
    cid = _state_key(conversation_id)
    if not cid:
        return
    kept = tuple(str(n) for n in (names or ()))[:256]
    with _SHOWN_LOCK:
        _SHOWN.pop(cid, None)
        _SHOWN[cid] = kept
        while len(_SHOWN) > _SHOWN_MAX:
            _SHOWN.pop(next(iter(_SHOWN)))
#: Deterministic stop words kept out of every vocabulary/query.
_STOPWORDS = frozenset(
    "a an and are as at be been but by can could did do does for from had has "
    "have he her him his how i if in into is it its just like me my no not of "
    "on or our out she should so some than that the their them then there "
    "these they this those to too up us was we were what when where which who "
    "why will with would you your".split())

_TOKEN_RX = re.compile(r"[a-z0-9][a-z0-9_]{1,}")
_EMBED_CACHE_LOCK = threading.Lock()
_VOCAB_LOCK = threading.Lock()
_VOCAB: dict = {}
_LAST_LOCK = threading.Lock()
_LAST: list = []                       # most recent telemetry records, oldest first
_LAST_MAX = 20


def routing_mode(framework: Optional[dict] = None) -> str:
    """`[tools] dynamic_tool_routing` - "off", "shadow" or "on".

    A missing key is `"shadow"`: PR2's default while the router is being
    proven - it computes and records the new selection but the legacy schema
    set is still what is sent, so the owner's turns do not change yet.
    `"off"` is today's exact behaviour. A config that cannot be read, or a
    value nobody offered, is `"off"` - fail closed to today's bytes.
    """
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        tools = framework.get("tools") or {}
        if not isinstance(tools, dict):
            return "off"
        raw = tools.get("dynamic_tool_routing")
    except Exception:                              # noqa: BLE001 - fail closed
        return "off"
    if raw is None:
        return DEFAULT_MODE
    mode = str(raw).strip().lower()
    return mode if mode in MODES else "off"


def _stem(word: str) -> str:
    """A deliberately small, deterministic normalisation: plurals, -ing/-ed,
    a final -e, and the -ise/-ize family collapse. Enough that "note" finds
    "notes" and "organisation" finds "organization"; never a full stemmer."""
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith(("isations", "izations")):
        word = word[:-7]
    elif len(word) > 4 and word.endswith(("isation", "ization")):
        word = word[:-6]
    elif len(word) > 4 and word.endswith(("ises", "izes")):
        word = word[:-2]
    elif len(word) > 4 and word.endswith(("ise", "ize")):
        word = word[:-1]
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


#: Owner words that mean the same subject as a tool's own words. Small on
#: purpose and documented: it is the same idea as the old hand-written hint
#: table, kept in one deterministic table instead of one regex per tool. Keys
#: are the lightly-stemmed forms `tokenize` produces; values are ordinary
#: words and are stemmed the same way when a query is expanded.
_SYNONYMS = {
    "summaris": ("summari", "summary", "overview"),
    "summari": ("summaris", "summary", "overview"),
    "summary": ("summari", "summaris"),
    "week": ("calendar", "upcoming", "schedule", "remind", "timer", "event",
             "day", "memory", "remember"),
    "vault": ("note", "obsidian", "journal"),
    "look": ("find", "search", "read"),
    "sett": ("feature", "guide", "option", "switch", "dial"),
    "chang": ("feature", "setting", "switch"),
    "organis": ("organ", "organize", "note"),
    "organiz": ("organ", "organise", "note"),
    "note": ("memo", "journal", "obsidian"),
    "memo": ("note",),
    "journal": ("note", "logseq"),
    "todo": ("task", "remind"),
    "task": ("todo", "work"),
    "tool": ("ability", "feature", "skill", "capability"),
    "updat": ("refresh", "latest", "current", "new"),
    "pric": ("cost", "deal"),
    "cost": ("price", "deal"),
    "mail": ("email", "inbox"),
    "text": ("message", "sms"),
    "weather": ("forecast",),
}


def tokenize(text: Any) -> tuple:
    """The words this router scores with: lower-case, digits kept, no stop
    words, at least two characters, lightly normalised (`_stem`). Pure and
    deterministic."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    out = []
    for word in _TOKEN_RX.findall(text.lower()):
        if word in _STOPWORDS:
            continue
        word = _stem(word)
        if len(word) < 2:
            continue
        out.append(word)
    return tuple(out)


def query_tokens(text: Any) -> tuple:
    """The owner's own words plus the documented synonym family, so "vault"
    can find the notes tool and "summarise my week" can find the calendar.
    Only the QUERY is expanded; a tool's description is scored as written.
    Synonym values go through the same normalisation, so "schedule" and
    "scheduled" meet at one token."""
    base = tokenize(text)
    out = list(base)
    for token in base:
        for extra in _SYNONYMS.get(token, ()):
            out.extend(tokenize(extra))
    return tuple(out)


#: A display group that acts on a named OUTSIDE service only matches when the
#: question names that service or one of its documented nouns. The mechanism is
#: generic (see `_service_anchor_sets`); these are the service nouns it knows
#: today. "check"/"checks" is deliberately NOT here: it is ordinary English,
#: and a generic word must never pull a tool from another subject area into a
#: question that has nothing to do with that service.
_SERVICE_GROUP_DOMAINS = {
    "github": ("github", "git", "repo", "repos", "repository", "repositories",
               "pull", "request", "requests", "pr", "prs", "ci", "workflow",
               "workflows", "issue", "issues", "branch", "branches", "commit",
               "commits"),
}

#: When a question is about Jarvis itself - its tools, abilities, skills,
#: features or settings - the group that answers such questions (Jarvis's own
#: Settings group) is the subject, and its tools deserve the signal even when
#: they share no ordinary word with the question. This is the mirror of the
#: service gate: "whose subject is this?" decides which groups may answer.
_SELF_WORDS = ("jarvis", "atlas", "tool", "tools", "ability", "abilities",
               "skill", "skills", "feature", "features", "capability",
               "capabilities", "setting", "settings", "self", "persona")


def _stems(words) -> frozenset:
    """The lightly-stemmed forms of a word list, so a table can be written in
    ordinary English and still compare against tokenised text."""
    return frozenset(tok for word in words for tok in tokenize(word))


def _service_anchor_sets(agent=None) -> dict:
    """{display group: its anchor words} for the outside services this router
    knows. Only labels that really exist in this registry are returned, so an
    older backend without the group has nothing to gate."""
    agent = _load_agent(agent)
    labels = {str(group) for group, _what, _members
              in getattr(agent, "TOOL_GROUPS", ()) or ()}
    return {label: _stems(words) for label, words in _SERVICE_GROUP_DOMAINS.items()
            if label in labels}


def _self_tokens() -> frozenset:
    return _stems(_SELF_WORDS)


def _load_agent(agent=None):
    if agent is not None:
        return agent
    import jarvis_agent
    return jarvis_agent


def _gate_lookup(tool: Any, name: str) -> str:
    fn = getattr(tool, "gate_lookup_name", None)
    if callable(fn):
        try:
            return str(fn({}) or name)
        except Exception:                          # noqa: BLE001 - fall back to the name
            return str(name)
    return str(name)


def registry_text(agent=None) -> dict:
    """{tool: the words that describe it} from the LIVE registry.

    A tool's own vocabulary: its name (both as itself and split on `_`), its
    description, its display group's name and words, and its gate lookup name.
    Built from `jarvis_agent.TOOLS` / `TOOL_GROUPS` and cached by registry
    hash, so every turn of one process scores the same words.
    """
    agent = _load_agent(agent)
    names = [str(n) for n in agent.TOOLS]
    group_of = {}
    group_words = {}
    for group, what, members in getattr(agent, "TOOL_GROUPS", ()) or ():
        words = "%s %s" % (str(group), str(what))
        group_words[str(group)] = words
        for member in members:
            group_of[str(member)] = str(group)
    docs = {}
    for name in names:
        tool = agent.TOOLS.get(name)
        description = ""
        try:
            description = str(getattr(tool, "description", "") or "")
        except Exception:                          # noqa: BLE001
            description = ""
        lookup = _gate_lookup(tool, name)
        group = group_of.get(name, "")
        parts = [name, name.replace("_", " "), description, group,
                 group_words.get(group, ""), lookup, lookup.replace("_", " ")]
        docs[name] = {"text": " ".join(p for p in parts if p),
                      "group": group, "lookup": lookup}
    return docs


def registry_hash(agent=None) -> str:
    """A short stable hash of the registry's own vocabulary - the embedding
    cache's key. It changes when a tool, its description or its group does."""
    docs = registry_text(agent)
    blob = json.dumps({n: d["text"] for n, d in sorted(docs.items())},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _vocabulary(agent=None) -> dict:
    """{tool: (text, tokens, group)} - the cached scoring documents."""
    agent = _load_agent(agent)
    key = registry_hash(agent)
    with _VOCAB_LOCK:
        got = _VOCAB.get(key)
    if got is not None:
        return got
    docs = registry_text(agent)
    made = {}
    for name, doc in docs.items():
        made[name] = (doc["text"], tokenize(doc["text"]), doc["group"])
    with _VOCAB_LOCK:
        if len(_VOCAB) > 8:
            _VOCAB.clear()
        _VOCAB[key] = made
    return made


def _idf(docs: Mapping[str, tuple]) -> dict:
    total = max(1, len(docs))
    seen = {}
    for text, tokens, _group in docs.values():
        for token in set(tokens):
            seen[token] = seen.get(token, 0) + 1
    return {token: math.log((total + 1.0) / (count + 0.5)) for token, count in seen.items()}


def _lexical_scores(docs: Mapping[str, tuple], query: tuple, idf: dict) -> dict:
    """Signal A: shared words, each worth how rare it is among these tools."""
    out = {}
    for name, (_text, tokens, _group) in docs.items():
        shared = set(tokens) & set(query)
        out[name] = sum(idf.get(tok, 1.0) for tok in shared)
    return out


def _bm25_scores(docs: Mapping[str, tuple], query: tuple, idf: dict) -> dict:
    """Signal C: textbook BM25 over each tool's own vocabulary."""
    lengths = {name: max(1, len(tokens)) for name, (_t, tokens, _g) in docs.items()}
    average = sum(lengths.values()) / max(1, len(lengths))
    out = {}
    for name, (_text, tokens, _group) in docs.items():
        tf = {}
        for token in tokens:
            tf[token] = tf.get(token, 0) + 1
        score = 0.0
        for token in set(query):
            count = tf.get(token) or 0
            if not count:
                continue
            weight = idf.get(token, 1.0)
            denominator = count + BM25_K1 * (1.0 - BM25_B
                                             + BM25_B * lengths[name] / average)
            score += weight * count * (BM25_K1 + 1.0) / denominator
        out[name] = score
    return out


def _hint_patterns(agent) -> dict:
    """The old selector's own hint table, compiled once (Signal B)."""
    raw = getattr(agent, "TOOL_HINTS", None)
    if not isinstance(raw, dict):
        return {}
    caught = {}
    for name, patterns in raw.items():
        got = []
        for pattern in patterns or ():
            try:
                got.append(re.compile(pattern, re.I))
            except re.error:
                continue
        caught[str(name)] = tuple(got)
    return caught


def _hint_hits(question: str, names: Iterable[str], agent) -> dict:
    """Signal B: how many of the old selector's hints each name matches."""
    patterns = _hint_patterns(agent)
    text = str(question or "")
    out = {}
    for name in names:
        out[str(name)] = sum(1 for rx in patterns.get(str(name), ()) if rx.search(text))
    return out


def _group_word_hits(question: str, names: Iterable[str], agent, docs: Mapping) -> dict:
    """Signal B (second half): the display group's own words."""
    query = set(query_tokens(question))
    out = {}
    for name in names:
        group = docs.get(str(name), {}).get("group") if isinstance(docs.get(str(name)), dict) else ""
        text = ""
        for gname, what, _members in getattr(agent, "TOOL_GROUPS", ()) or ():
            if str(gname) == str(group):
                text = "%s %s" % (gname, what)
                break
        out[str(name)] = len(query & set(tokenize(text)))
    return out


def _named_floor(question: str, names: Iterable[str], agent) -> list:
    """The named-thing floor the old selector had (a repository, pull request,
    commit, branch, defect or workflow by name). Reused, not re-implemented."""
    fn = getattr(agent, "named_action_floor", None)
    if not callable(fn):
        return []
    try:
        return [str(n) for n in (fn(str(question or ""), list(names)) or ())]
    except Exception:                              # noqa: BLE001 - optional
        return []


def _normalise(scores: Mapping[str, float]) -> dict:
    top = max(scores.values()) if scores else 0.0
    if top <= 0:
        return {name: 0.0 for name in scores}
    return {name: float(value) / top for name, value in scores.items()}


def _score_tools(question: str, candidates: list, agent, *, history_groups=(),
                 embed_scores=None, extra_docs: Optional[Mapping[str, tuple]] = None) -> dict:
    """The combined deterministic score for each candidate name.

    named floor > hint hits > group words > rarity-weighted overlap / BM25.
    Pure and deterministic: no clock, randomness or order-dependent state.
    """
    docs_all = _vocabulary(agent)
    docs = {name: docs_all[name] for name in candidates if name in docs_all}
    for name, doc in (extra_docs or {}).items():
        if str(name) in candidates:
            docs[str(name)] = doc
    query = query_tokens(question)
    if not docs:
        return {"scores": {}, "named": [], "hints": {}, "groups": {}, "docs": docs}
    idf = _idf(docs)
    lexical = _normalise(_lexical_scores(docs, query, idf))
    bm25 = _normalise(_bm25_scores(docs, query, idf))
    hints = _hint_hits(question, candidates, agent)
    group_hits = _group_word_hits(question, candidates, agent, _registry_docs(agent))
    named = _named_floor(question, candidates, agent)
    named_set = set(named)
    history = {str(g) for g in (history_groups or ())}
    query_set = set(query)
    raw_tokens = set(tokenize(question))
    service_anchors = _service_anchor_sets(agent)
    open_services = {group for group, words in service_anchors.items()
                     if raw_tokens & words}
    self_subject = bool(raw_tokens & _self_tokens())
    # A word most tool descriptions also contain ("search", "read", "file")
    # says almost nothing about WHICH tool is meant. Coverage counts only the
    # words that are not everywhere, so "search my notes" does not look like
    # seven different tools all covering two words.
    df = {}
    for text, tokens, _group in docs.values():
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1
    common = max(2, len(docs) // 4)
    informative = {token for token in query_set if df.get(token, 0) <= common}
    scores = {}
    coverage = {}
    for name in docs:
        covered = len(informative & set(docs[name][1]))
        coverage[name] = covered
        group = docs[name][2]
        score = (4.0 if name in named_set else 0.0)
        score += min(3, hints.get(name) or 0) * 2.2
        score += min(2, group_hits.get(name) or 0) * 0.4
        # How many DIFFERENT owner words this tool's own words cover - the
        # signal a normalised overlap cannot carry (four rare words beat the
        # one common word a dozen unrelated tools also share).
        score += min(6, covered) * 0.3
        score += 0.7 * lexical.get(name, 0.0)
        score += 0.4 * bm25.get(name, 0.0)
        # The question names this outside service: a real domain signal,
        # stronger than one shared ordinary word.
        if group in open_services:
            score += 1.2
        # The question is about Jarvis itself: its own Settings group is the
        # subject, so its tools are candidates even without a shared word.
        if self_subject and group == "settings":
            score += 1.5
        if group in history:
            score += 0.5
        if embed_scores and name in embed_scores:
            score += EMBED_WEIGHT * float(embed_scores[name])
        scores[name] = round(score, 6)
    return {"scores": scores, "named": sorted(named_set), "hints": hints,
            "groups": group_hits, "docs": docs, "coverage": coverage}


def _registry_docs(agent) -> dict:
    """{name: {"group": ...}} without rebuilding the token lists."""
    docs = registry_text(agent)
    return docs


def _canonical(names: Iterable[str], order: Mapping[str, int]) -> list:
    unique = list(dict.fromkeys(str(n) for n in (names or ())))
    return sorted(unique, key=lambda n: (order.get(n, len(order)), n))


def _embed_cache_path(registry: str) -> Optional[str]:
    try:
        import jarvis_framework
        folder = getattr(jarvis_framework, "CONFIG_DIR", None)
        if folder is None:
            return None
        return os.path.join(str(folder), "tool-router-embeddings-%s.json" % registry)
    except Exception:                              # noqa: BLE001
        return None


def _embed_scores(question: str, candidates: list, agent, embed_fn) -> tuple:
    """(scores by name or None, used: bool). Never raises, never caches the
    question: the on-disk cache holds only each tool's own vector, keyed by
    the registry hash, and ANY failure means A/B/C silently carry the turn."""
    if embed_fn is None or not candidates:
        return None, False
    registry = registry_hash(agent)
    texts = {name: _vocabulary(agent)[name][0] for name in candidates
             if name in _vocabulary(agent)}
    vectors = None
    path = _embed_cache_path(registry)
    if path:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                blob = json.load(handle)
            if (isinstance(blob, dict) and blob.get("registry") == registry
                    and isinstance(blob.get("docs"), dict)):
                vectors = {str(k): [float(v) for v in vals]
                           for k, vals in blob["docs"].items() if k in texts}
        except Exception:                          # noqa: BLE001 - a missing/bad cache is fine
            vectors = None
    try:
        missing = [name for name in texts if not (vectors and name in vectors)]
        if missing:
            made = embed_fn([texts[name] for name in missing])
            made = list(made or ())
            if len(made) != len(missing):
                return None, False
            vectors = dict(vectors or {})
            for name, vector in zip(missing, made):
                values = [float(v) for v in vector]
                if not values:
                    return None, False
                vectors[name] = values
            if path:
                try:
                    blob = {"registry": registry,
                            "docs": {name: vectors[name] for name in texts}}
                    with open(path, "w", encoding="utf-8") as handle:
                        json.dump(blob, handle, sort_keys=True)
                except Exception:                  # noqa: BLE001 - cache is optional
                    pass
        query_vector = embed_fn([str(question or "")])
        query_list = list(query_vector or ())
        if len(query_list) != 1:
            return None, False
        query = [float(v) for v in query_list[0]]
        if not query:
            return None, False
        size = len(query)
        scores = {}
        for name in texts:
            vector = vectors.get(name) or []
            if len(vector) != size:
                continue
            dot = sum(a * b for a, b in zip(query, vector))
            norm = (math.sqrt(sum(a * a for a in query))
                    * math.sqrt(sum(b * b for b in vector)))
            if norm:
                scores[name] = round(dot / norm, 6)
        return (scores or None), bool(scores)
    except Exception:                              # noqa: BLE001 - silent A/B/C fallback
        return None, False


def _diverse(candidates: list, scores: Mapping[str, float], docs: Mapping[str, dict],
             limit: int, named: Iterable[str] = ()) -> list:
    """At most `limit` names, with no display group taking more than about
    half the slots. A twenty-tool group (GitHub) must not crowd out the one
    notes tool a mixed question also named; a named tool is never capped.

    The cap is `max(2, limit // 2)`: at `limit=8` a group may take 4 of the 8
    slots, so a 20-tool group can never fill the list. `seen_groups` tracks the
    display groups already represented, and the exemption is keyed on the
    TOOL's name (`name in named_set`), not on a group name - the 2026-11-29
    audit caught the old test comparing a group display name against tool
    names, which kept the guard from ever seeing its own condition.
    """
    cap = max(2, int(limit) // 2)
    named_set = {str(n) for n in (named or ())}
    out = []
    per_group = {}
    seen_groups = set()
    skipped = []
    for name in candidates:
        group = str((docs.get(name) or {}).get("group") or "")
        if group and name not in named_set:
            count = per_group.get(group, 0)
            if count >= cap:
                skipped.append(name)
                continue
            per_group[group] = count + 1
            seen_groups.add(group)
        out.append(name)
        if len(out) >= limit:
            return out
    for name in skipped:                        # only when other groups run out
        if len(out) >= limit:
            break
        out.append(name)
    return out


def _ranked(question: str, enabled: Iterable[str], *, agent, history_groups=(),
            embed_fn=None, limit: Optional[int] = None,
            extra_docs: Optional[Mapping[str, tuple]] = None) -> dict:
    """The ranked candidates for `question` among `enabled` (no history union).

    `extra_docs` is for tools that are not in the built-in registry (a plug-in
    program's): {name: (text, tokens, group)}, scored by exactly the same
    signals as a built-in, never given a hint table of its own.
    """
    agent = _load_agent(agent)
    names = [str(n) for n in (enabled or ())]
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    names = _canonical(names, order)
    # A gated outside-service group's tools are candidates only when the
    # question names that service (or a name it is known by): a generic word
    # like "check" must not pull GitHub tools into a question about something
    # else. A named thing (a repository, PR or workflow by name) is exempt.
    service_anchors = _service_anchor_sets(agent)
    if service_anchors:
        raw = set(tokenize(question))
        closed = {group for group, words in service_anchors.items()
                  if not (raw & words)}
        if closed:
            docs_all = registry_text(agent)
            named_early = set(_named_floor(question, names, agent))
            names = [n for n in names
                     if (docs_all.get(n) or {}).get("group") not in closed
                     or n in named_early]
    embed_scores, embed_used = _embed_scores(question, names, agent, embed_fn)
    scored = _score_tools(question, names, agent,
                          history_groups=history_groups,
                          embed_scores=embed_scores,
                          extra_docs=extra_docs)
    scores = scored["scores"]
    hints = scored["hints"]
    named = {str(n) for n in scored["named"]}
    coverage = scored["coverage"]
    matches = []
    for name in names:
        if name not in scores:
            continue
        covered = coverage.get(name, 0)
        if hints.get(name, 0) or name in named or covered >= 2:
            matches.append(name)              # a real signal, or two words
        elif covered >= 1 and scores.get(name, 0.0) >= SINGLE_WORD_MATCH_SCORE:
            matches.append(name)              # one strong word, rarely alone
    matches.sort(key=lambda n: (-scores.get(n, 0.0), order.get(n, len(order)), n))
    if limit is not None:
        matches = _diverse(matches, scores, _registry_docs(agent),
                          max(1, int(limit)), named=scored["named"])
    return {"tools": matches, "scores": scores, "named": scored["named"],
            "matched": len(matches), "embed_used": embed_used,
            "signals": {"lexical": True, "domain": True, "bm25": True,
                        "embed": embed_used}}


def rerank_by_question(question: str, enabled: Iterable[str], limit: int = 8,
                       history_groups=(), embed_fn=None, *, agent=None) -> dict:
    """Rank `enabled` for `question` (Signals A/B/C, + D when supplied).

    Returns `{"tools", "scores", "named", "matched", "embed_used", "signals"}`.
    `tools` is at most `limit`, best first, deterministic for the same words
    and registry. This is the ranking half; `select_tools_for_turn` adds the
    monotonic union, the fallback policy and the telemetry.
    """
    return _ranked(str(question or ""), enabled, agent=agent,
                   history_groups=history_groups, embed_fn=embed_fn, limit=limit)


def _escape_set(enabled: Iterable[str], escape_tools=None, agent=None) -> list:
    """The minimal set a fallback turn gets (Decision 4).

    The caller may name it (the agent knows whether the settings door is
    really offered and whether `more_tools` has a schema this turn). The
    default is deliberately tiny: the owner's own settings door, so a
    question about a switched-off capability can be met with "it is built in
    but switched off - shall I turn it on?" instead of a wall of schemas. The
    Truth Card's OFF list carries the honesty; this set only carries the
    action.
    """
    if escape_tools is not None:
        return [str(n) for n in escape_tools]
    names = [str(n) for n in (enabled or ())]
    aset = set(names)
    # The settings door is the one action a fallback needs: "that is built in
    # but switched off - shall I turn it on?". Nothing else is sent, so a
    # fallback costs one schema and the card's OFF list, not a toolbox.
    return ["change_setting"] if "change_setting" in aset else []


def _monotonic_union(history, chosen, enabled, order,
                     cap: int) -> list:
    """`history` first IN ITS SHOWN ORDER, then this turn's new pick appended.

    That order is the whole point (owner ruling Q2, 2026-11-30): turn N's
    serialized `tools` array must START WITH turn N-1's exact bytes, so
    Ollama's KV-cache prefix survives; a name already shown is never reordered
    or removed. Only names inside `enabled` are kept, and this turn's own pick
    is never cut. With no history the result is the canonical `TOOLS` order
    (deterministic, and what every existing caller and test expects). `cap` is
    the offered set's size in the agent's routed turn, so the union cannot
    outgrow the tools the turn may use; a smaller explicit `history_cap` trims
    only the OLDEST carried names.
    """
    enabled_set = {str(n) for n in (enabled or ())}
    hist = []
    for name in (history or ()):
        name = str(name)
        if name in enabled_set and name not in hist:
            hist.append(name)
    if not hist:
        return [n for n in _canonical(chosen, order) if n in enabled_set]
    new = []
    for name in (chosen or ()):
        name = str(name)
        if name in enabled_set and name not in hist and name not in new:
            new.append(name)
    cap = max(1, int(cap or DEFAULT_HISTORY_CAP))
    if len(hist) + len(new) <= cap:
        return hist + new
    if len(new) >= cap:
        # This turn's own pick is never cut; the caller trims if it must.
        return new
    return hist[:cap - len(new)] + new


def _token_cost(names: Iterable[str], tokens_fn=None) -> Optional[int]:
    if tokens_fn is None:
        return None
    try:
        return int(tokens_fn(list(names)))
    except Exception:                              # noqa: BLE001 - a cost is never a reason to fail
        return None


def _remember(record: dict) -> None:
    with _LAST_LOCK:
        _LAST.append(record)
        while len(_LAST) > _LAST_MAX:
            _LAST.pop(0)


def last_record() -> dict:
    """The most recent routing record ({} when nothing has been routed yet)."""
    with _LAST_LOCK:
        return dict(_LAST[-1]) if _LAST else {}


def select_tools_for_turn(question: str, enabled: Iterable[str], *,
                          history_shown=None, limit: int = 8,
                          off_tools=(), escape_tools=None,
                          extra_tools: Optional[Mapping[str, Any]] = None,
                          history_cap: Optional[int] = None,
                          tokens_fn=None, embed_fn=None, agent=None,
                          history_groups=(), mode: str = "on",
                          conversation_id=None) -> dict:
    """The whole decision one turn needs: selected, fallback, union, telemetry.

    Returns `{"tools", "fallback", "matched", "named", "off_matched",
    "escape", "groups", "telemetry", "signals"}`.

    - `tools`: the names to show: what the chat already showed FIRST, in its
      shown order, with this turn's new pick appended at the end (owner ruling
      Q2). Turn N's list therefore starts with turn N-1's exact bytes; it is
      never reordered and never shrinks. `conversation_id` makes that state
      per-conversation (bounded, in memory); an explicit `history_shown`
      overrides it for the harness/tests, and no id/no history is a plain turn.
    - `fallback`: "none" (tools matched), "off" (only a switched-off tool
      matched) or "chitchat" (nothing matched). On either fallback the tools
      are the minimal escape set, never every offered schema (Decision 4).
    - `off_matched`: the switched-off tools that DID match, so the caller can
      say which capability is built in but is not offered now.
    - `telemetry`: zero-PII record (Decision 8).
    """
    started = time.perf_counter()
    agent = _load_agent(agent)
    names = [str(n) for n in (enabled or ())]
    order = {str(n): i for i, n in enumerate(agent.TOOLS)}
    extra = dict(extra_tools or {})
    extra_docs = {}
    for extra_name, description in extra.items():
        if str(extra_name) not in order:
            order[str(extra_name)] = len(order)
        extra_docs[str(extra_name)] = (str(description),
                                       tokenize(str(description)), "")
    candidates = _canonical(list(names) + list(extra), order)
    # Owner ruling Q2: the carried tools are a session state kept in SHOWN
    # order (never re-sorted), so this turn's array starts with the previous
    # turn's exact bytes. An explicit `history_shown` (the A/B harness, tests)
    # still wins; no conversation id and no explicit history is a plain turn.
    cid = _state_key(conversation_id)
    if history_shown is None:
        history = shown_tools(cid) if cid else []
    else:
        history = [str(n) for n in history_shown]
    if history_cap is None:
        cap = len(candidates) if cid else DEFAULT_HISTORY_CAP
    else:
        cap = max(1, int(history_cap))
    ranked = _ranked(question, candidates, agent=agent,
                     history_groups=history_groups, embed_fn=embed_fn,
                     limit=limit, extra_docs=extra_docs)
    fallback = "none"
    selected = list(ranked["tools"])
    off_matched = []
    if not selected:
        off_names = [str(n) for n in (off_tools or ()) if str(n) not in set(candidates)]
        if off_names:
            offrank = _ranked(question, off_names, agent=agent,
                              history_groups=history_groups, embed_fn=embed_fn,
                              limit=None)
            off_matched = list(offrank["tools"])
        fallback = "off" if off_matched else "chitchat"
        selected = _escape_set(candidates, escape_tools, agent=agent)
        # The wanted tool is switched off: keep memory search too, so the
        # model can still answer from what it already knows (the 2026-12-04
        # run: calendar off, "when is my dentist appointment").
        if (fallback == "off" and "memory_search" in candidates
                and "memory_search" not in selected):
            selected.append("memory_search")
    # A caller-named escape name that is not a tool candidate (the internal
    # `more_tools` opener is one) rides at the end: it is a route, not a tool,
    # and the agent owns its schema. Its slots are RESERVED inside the union's
    # cap, so `len(tools) <= history_cap` always holds - the 2026-11-29 audit
    # caught the old code appending them after `_monotonic_union`, which could
    # make the union one over the cap.
    escape_extras = []
    for extra_name in (escape_tools or ()):
        extra_name = str(extra_name)
        if extra_name not in candidates and extra_name not in escape_extras:
            escape_extras.append(extra_name)
    if len(escape_extras) >= cap:
        union = escape_extras[:cap]
    else:
        tool_cap = cap - len(escape_extras)
        union = _monotonic_union(history, selected, candidates, order,
                                 max(1, tool_cap))
        for extra_name in escape_extras:
            if extra_name not in union:
                union.append(extra_name)
        # `_monotonic_union` never cuts THIS turn's own pick, so when a turn
        # picks more than the cap it can come back longer than `history_cap`.
        # Trim only the CARRIED extras then, keeping this turn's pick and the
        # internal escape names - so `len(tools) <= history_cap` holds whenever
        # the turn's own pick fits (the normal case, and the bug the
        # 2026-11-29 audit measured was the +1 escape overflow).
        cap_i = max(1, cap)
        if len(union) > cap_i:
            essential = set(selected) | set(escape_extras)
            trimmed = [n for n in union if n in essential]
            for name in union:
                if len(trimmed) >= cap_i:
                    break
                if name not in trimmed:
                    trimmed.append(name)
            # IN SHOWN ORDER: never re-sort, or the byte prefix breaks.
            kept = set(trimmed)
            union = [n for n in union if n in kept]
    docs = registry_text(agent)
    groups = []
    for name in union:
        group = (docs.get(name) or {}).get("group") or ""
        if group and group not in groups:
            groups.append(group)
    # Only the mode that SENDS the routed array advances the carried order;
    # "shadow" records telemetry and still sends legacy bytes, so it must not
    # seed a later "on" turn's prefix (and a test's shadow turn must not leak
    # into a test's on turn).
    if cid and mode == "on":
        _remember_shown_tools(cid, union)
    telemetry = {
        "mode": mode,
        "question_len": len(str(question or "")),
        "selected": list(union),
        "selected_count": len(union),
        "history_used": len(history),
        "history_cap": cap,
        "groups": groups,
        "fallback": fallback,
        "off_matched_count": len(off_matched),
        "tokens_shown": _token_cost(union, tokens_fn),
        "embed_used": bool(ranked["embed_used"]),
        "ms": int(round((time.perf_counter() - started) * 1000.0)),
    }
    _remember(telemetry)
    return {"tools": union, "fallback": fallback, "matched": ranked["matched"],
            "named": len(ranked["named"]), "off_matched": off_matched,
            "escape": fallback != "none", "groups": groups,
            "telemetry": telemetry, "signals": ranked["signals"],
            "off_scores": (offrank["scores"] if off_matched else {})}




