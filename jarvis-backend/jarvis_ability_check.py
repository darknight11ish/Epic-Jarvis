"""jarvis_ability_check.py - "what can't you do yet?", tried on myself.

The owner's ask (2026-12-31): Atlas chat and Atlas Live must know about, and be
able to change, every new or updated feature, setting and tool - and Atlas
should find the gaps itself.

HOW. Every tool, setting and feature gets one or more EXAMPLE SENTENCES (made
from the lists the code already keeps), and each is put to the same matcher chat
and Live use (`jarvis_quick.match`), once as typed and once as speech-to-text
would write it in Live. `match` only READS a sentence: nothing is run, changed,
installed or sent, no model is called and no network is used.

FOR A NEW TOOL OR SETTING the sentences come by themselves. If they do not work,
either give it words (a sentence in SENTENCES, or a row in the registry) or
write why not in WHY. `backend/test_ability_check.py` fails until one of the two
is there.

AFTER AN UPDATE (`after_update`, started by the scheduler) everything is tried
again in the background, the names are compared with the ones seen last time,
and the result is kept in ability-check.json for "what can't you do yet?" and
"what's new?".
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import NamedTuple, Optional

#: key -> why there is no sentence that switches it. Written for the owner.
WHY = {
    "tool:atlas_abilities": "a bundle of smaller tools",
    "tool:github_issue_edit": "a bundle of smaller tools",
    "tool:github_pr_read": "a bundle of smaller tools",
    "tool:goal_change": "a bundle of smaller tools",
    "tool:notes_app_add": "a bundle of smaller tools",
    "tool:project_plan": "a bundle of smaller tools",
    "tool:read_web": "a bundle of smaller tools",
    "tool:skills_and_plugins": "a bundle of smaller tools",
    "tool:work_items": "a bundle of smaller tools",
    "tool:picture_look": "it is only there when you attach a picture",
    "tool:run_data_script": "it always asks on a card when it is used",
    "tool:product_check": "it has its own setting, not a tool switch",
    "tool:github_plan": "it only writes a plan",
    "tool:github_mode": "it only goes with the other GitHub tools",
    "tool:approve_web_search_for_conversation": "you say yes to it when it comes up",
    "tool:stop_web_search_approval": "it only takes a yes back",
    "tool:cloud_escalation": "it goes with changing settings",
}

#: key -> words that switch it, where the usual "turn off the X tool" is not it.
SENTENCES = {
    # The faces are listed in the visual spec, which a fresh install (and CI)
    # has not got yet, so the list cannot supply an example.
    "choice:face": ("set the face to arc", "control_set", ""),
    "tool:point_on_screen": ("turn off pointing on screen", "settings_bool",
                             "point_on_screen_enabled"),
}

#: key -> why Live answers differently from typed chat. Empty on purpose: the two
#: share one matcher. A difference is a gap until its reason is written here.
LIVE_WHY: dict = {}

_NOT_AN_ANSWER = ("feature_unknown", "unknown_self_name", "settings_choice_bad",
                  "control_bad")

#: The most names one reply reads out.
_MOST = 6


class Item(NamedTuple):
    key: str            # "tool:x", "switch:x", "choice:x", "number:x", "feature:x"
    name: str           # what a person calls it
    describe: tuple     # sentences that must get an answer about it
    change: tuple       # (sentence, intent name or "", key in the intent or "")
    why: str            # why there is no way to change it by asking, or ""


def _plain(tool: str) -> str:
    return tool.replace("_", " ")


def _tool_items() -> list:
    import jarvis_agent as A
    import jarvis_settings_registry as R
    targets = R.tool_targets()
    out = []
    for tool in sorted(A.TOOLS):
        key = f"tool:{tool}"
        name = _plain(tool)
        change: tuple = ()
        if key in SENTENCES:
            change = (SENTENCES[key],)
        elif tool in targets:
            core = re.sub(r"^(?:the|my)\s+|\s+tools?$", "", str(targets[tool][0]))
            change = ((f"turn off the {core} tool", "settings_tool", tool),)
        out.append(Item(key, name, (f"do you have a {name} tool?",), change,
                        WHY.get(key, "")))
    return out


def _setting_items() -> list:
    import jarvis_settings_registry as R
    out = []
    for b in R.BOOL_SETTINGS:
        name = b.names[0]
        key = f"switch:{b.key}"
        out.append(Item(key, name, (f"is {name} on?",),
                        (SENTENCES.get(key) or (f"turn off {name}", "", b.key),),
                        WHY.get(key, "")))
    for kind, rows in (("choice", R.CHOICE_SETTINGS), ("number", R.NUMBER_SETTINGS),
                       ("app", R.APP_SETTINGS)):
        for row in rows:
            key = f"{kind}:{row.key}"
            name = row.names[0]
            describe = f"what is {name} set to?"
            change = SENTENCES.get(key)
            if change is None:
                change = (_value_sentence(kind, row), "", "")
            out.append(Item(key, name, (describe,), (change,), WHY.get(key, "")))
    return out


def _value_sentence(kind: str, row) -> str:
    name = row.names[0]
    if kind == "choice":
        values = row.choices() if callable(row.choices) else row.choices
        return f"set {name} to {next(iter(values), 'on')}"
    if kind == "app":
        return f"set {name} to {row.choices[0][0]}" if row.choices else f"turn off {name}"
    return f"open {name} settings"


def _feature_items() -> list:
    import jarvis_feature_guide as FG
    titles = {r["id"]: FG.display_title(r) for r in FG.features()}
    out = []
    for row in FG.control_matrix():
        fid = row["id"]
        name = titles.get(fid) or row.get("name") or fid
        change: tuple = ()
        # Its own example where it has one, else "turn on <feature>" (which
        # either switches it or says in words why not).
        for phrase in (row.get("example"), row.get("on_phrase")):
            if isinstance(phrase, dict) and phrase.get("intent"):
                change = ((phrase["text"], phrase["intent"], ""),)
                break
        why = str(row.get("reason") or row.get("not_a_toggle_words") or "")
        out.append(Item(f"feature:{fid}", name, (f"what is {name}?",), change,
                        "" if change else why))
    return out


def items() -> list:
    return _tool_items() + _setting_items() + _feature_items()


def spoken(sentence: str) -> str:
    """The sentence as Live's speech-to-text writes it: wake words, no marks."""
    return "hey atlas " + sentence.rstrip("?.!")


def _hit(sentence: str, want: str, key: str, matcher) -> bool:
    got = matcher(sentence)
    if got is None or got.name in _NOT_AN_ANSWER:
        return False
    if want and got.name != want:
        return False
    return not key or key in (got.f.get("tool"), got.f.get("key"), got.f.get("id"))


def gaps_for(item: Item, matcher=None) -> list:
    """[(what, sentence)] - what is "describe", "change" or "live"."""
    if matcher is None:
        import jarvis_quick
        matcher = jarvis_quick.match
    out = []
    tries = [("describe", s, "", "") for s in item.describe]
    tries += [("change", *c) for c in item.change]
    for what, sentence, want, key in tries:
        if not _hit(sentence, want, key, matcher):
            out.append((what, sentence))
        elif item.key not in LIVE_WHY and not _hit(spoken(sentence), want, key, matcher):
            out.append(("live", spoken(sentence)))
    if not item.change and not item.why:
        out.append(("change", ""))
    return out


def check(keys=None, matcher=None) -> dict:
    """{"tried": n, "gaps": [(name, what, sentence)], "by_design": [(name, why)]}."""
    rows = [i for i in items() if keys is None or i.key in keys]
    gaps, by_design = [], []
    for item in rows:
        time.sleep(0)       # let a reply being written go first
        try:
            found = gaps_for(item, matcher)
        except Exception:                               # noqa: BLE001
            found = [("describe", "")]
        gaps += [(item.name, what, sentence) for what, sentence in found]
        if item.why and not item.change and not item.key.startswith("feature:"):
            by_design.append((item.name, item.why))
    return {"tried": len(rows), "gaps": gaps, "by_design": by_design}


def _some(names: list) -> str:
    names = list(dict.fromkeys(names))
    more = len(names) - _MOST
    return ", ".join(names[:_MOST]) + (f", and {more} more" if more > 0 else "")


def words(result: dict) -> str:
    """The reply: a few plain lines. It offers nothing that changes anything."""
    said = [f"I tried my own example sentences for {result['tried']} tools, "
            f"settings and features. I changed nothing."]
    for what, lead in (("describe", "I cannot explain"), ("change", "I cannot change by asking"),
                       ("live", "Atlas Live does not understand")):
        names = [n for n, w, _s in result["gaps"] if w == what]
        if names:
            said.append(f"{lead}: {_some(names)}.")
    if not result["gaps"]:
        said.append("No gaps found: chat and Live understood every one.")
    if result["by_design"]:
        said.append("With no switch on purpose: "
                    + _some([n for n, _w in result["by_design"]]) + ".")
    return "\n".join(said)


# --------------------------------------------------------------------------
#   After an update
# --------------------------------------------------------------------------

def _file() -> Path:
    for var in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
        if os.environ.get(var):
            return Path(os.environ[var]) / "ability-check.json"
    return Path.home() / ".openjarvis" / "ability-check.json"


def _load() -> dict:
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _version() -> str:
    import jarvis_recent_changes
    return jarvis_recent_changes.version()


_RUNNING = threading.Lock()


def after_update(version: Optional[str] = None, matcher=None) -> Optional[dict]:
    """Once per version: try every sentence, note which names are new, and keep
    the result. The first run has nothing to call new."""
    version = _version() if version is None else version
    if not _RUNNING.acquire(blocking=False):
        return None
    try:
        old = _load()
        if old.get("version") == version and "result" in old:
            return None
        now = items()
        seen = set(old.get("keys") or ())
        report = {"version": version, "at": time.time(),
                  "keys": sorted(i.key for i in now),
                  "new": [i.name for i in now if seen and i.key not in seen],
                  "result": check(matcher=matcher)}
        path = _file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report), encoding="utf-8")
        os.replace(tmp, path)
        return report
    finally:
        _RUNNING.release()


def start(delay: float = 90.0) -> None:
    """In the background, a while after start-up. Never stops Atlas starting."""
    def run() -> None:
        try:
            after_update()
        except Exception:                               # noqa: BLE001
            pass
    timer = threading.Timer(delay, run)
    timer.daemon = True
    timer.start()


def news_line(now: Optional[float] = None) -> str:
    """One line for "what's new?", for two weeks after an update; or ""."""
    got = _load()
    new = got.get("new") or []
    if not new or (time.time() if now is None else now) - float(got.get("at") or 0) > 14 * 86400:
        return ""
    line = f"New in me since the last update: {_some(new)}."
    if (got.get("result") or {}).get("gaps"):
        line += " Some of it I cannot do by asking yet: ask \"what can't you do yet?\"."
    return line


#: Whole sentences only.
ASKED = re.compile(
    r"what\s+(?:can't|cant|can\s+not|cannot)\s+you\s+(?:do|change)(?:\s+yet)?"
    r"|what\s+can\s+you\s+not\s+(?:do|change)(?:\s+yet)?"
    r"|(?:check|test)\s+(?:yourself|your\s+abilities)\s+for\s+gaps"
    r"|(?:check|test)\s+your\s+abilities")

_ABOUT = re.compile(
    r"(?:what\s+is|what's)\s+(?P<a>.+?)\s+set\s+to"
    r"|(?:what\s+is|what's|how\s+do\s+i\s+change)\s+(?P<b>.+)"
    r"|is\s+(?P<c>.+?)\s+(?:on|off)")
_SET = re.compile(r"(?:set|change|switch)\s+(?P<name>.+?)\s+to\s+(?P<value>.+)")


def _tidy(text) -> str:
    """Lower case, no wake words or end marks. NOT jarvis_quick's tidy-up, which
    drops a trailing "atlas" - the name of one of the fonts."""
    s = " ".join(str(text or "").replace("\u2019", "'").lower().split()).rstrip(" .!?")
    return re.sub(r"^(?:(?:hey|ok|okay)\s+)?atlas\b[\s,:]*", "", s)


def _rows():
    """name -> (kind, row) for the settings these sentences may name."""
    import jarvis_settings_registry as R
    out = {}
    for kind, rows in (("app", R.APP_SETTINGS), ("switch", R.BOOL_SETTINGS)):
        for row in rows:
            for name in row.names:
                out.setdefault(name.lower(), (kind, row))
    return out


def match(text) -> Optional[tuple]:
    """(intent name, fields) for a sentence no other reader took, or None."""
    s = _tidy(text)
    if ASKED.fullmatch(s):
        return "ability_check", {}
    m = _SET.fullmatch(s)
    if m:
        kind, row = _rows().get(m.group("name"), ("", None))
        if kind == "app":
            value = dict(row.choices).get(m.group("value"))
            if value is not None:
                return "app_setting", {"key": row.key, "value": value}
        return None
    m = _ABOUT.fullmatch(s)
    if m:
        name = m.group("a") or m.group("b") or m.group("c")
        kind, row = _rows().get(name, ("", None))
        if row is not None:
            return "setting_about", {"kind": kind, "key": row.key, "name": name}
    return None


def about(f: dict) -> str:
    """"What is motion set to?" - said honestly: what is known here, and the
    sentence that changes it."""
    kind, row = _rows().get(f.get("name"), ("", None))
    if row is None:
        return "I don't know that setting."
    name = row.names[0]
    if kind == "switch":
        import jarvis_feature_guide as FG
        on = FG.read_state(row.key)
        state = "I could not read it just now" if on is None else ("It is on" if on else "It is off")
        return f'{state}. Say "turn on {name}" or "turn off {name}" to change it.'
    where = {"hud": "the PC app", "desktop": "the PC app", "phone": "the phone app"}
    apps = " and ".join(dict.fromkeys(where.get(a, a) for a in row.apps))
    choices = list(dict.fromkeys(word for word, _value in row.choices))[:_MOST]
    how = (f'set {name} to ...", with one of: {", ".join(choices)}.' if choices
           else f'turn on {name}" or "turn off {name}".')
    return (f"{row.label} is kept by {apps}, so I can't read it from here. "
            f'To change it, say "{how}')


def answer() -> str:
    """The kept result of this version's check. Trying everything takes most of
    a minute, so it never runs inside a reply."""
    got = _load()
    if got.get("version") == _version() and isinstance(got.get("result"), dict):
        return words(got["result"])
    start(0)
    return "I am checking myself now. Ask me again in a minute. I will change nothing."
