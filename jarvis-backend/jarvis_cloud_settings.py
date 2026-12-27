"""jarvis_cloud_settings.py - the hybrid/cloud settings, from chat, on the PC.

NEW MODULE, shipped whole (no patch of its own): `jarvis_quick.py` calls it
from the fast path, so a question about the cloud is answered in a second,
with no model, and a change goes through the doors that already exist.

TWO JOBS, AND THEY ARE DELIBERATELY DIFFERENT.

1. ANSWER, from THIS PC's own files. Nothing here asks a model and nothing
   guesses. The three files read are the ones the settings themselves use:

     <settings>/cloud-choice.json      which cloud service is chosen
                                       (jarvis_presets.CLOUD_CHOICE_FILE)
     <settings>/cloud-help.json        the main choice (Off, Ask every time,
                                       Ask once per chat; jarvis_cloud_kinds)
     <settings>/chatbot/api-money.json the monthly money caps and the
                                       ledger of what has been spent

   Every answer names the file it read and when that file was last saved, so
   the owner can check the sentence instead of trusting it. A missing file is
   said in plain words - "not set up" - together with what that means (no
   cloud service is chosen, so there is no cloud path at all), never as an
   empty or confident answer.

2. CHANGE, only through the doors that already exist. This module adds no
   route, no file writer and no second mechanism:

     the service     jarvis_presets.apply_cloud  - the ONE `change_own_config`
                     card the Presets menu's Cloud row raises; the choice is
                     written only after that yes.
     the main choice jarvis_cloud_kinds.set_mode / set_row - up raises ONE
                     card, down is instant. The old "escalation" sentences go
                     through jarvis_presets.cloud_escalate (Ask every time / Off).
     the money cap   jarvis_chatbot_limits.change - the SAME door behind
                     `POST /api/chatbot/money`: raising the cap raises ONE card
                     at tier "ask" (Windows Hello on this PC or the asking
                     phone's own fingerprint), while lowering, removing and
                     correcting a price are instant because they only ever
                     spend less. Nothing is written before the yes.

   A provider name this PC does not know is refused with the list read from
   `jarvis_chatbot_api.PRESETS` - the code that owns the six - never accepted
   and never guessed at.

WHAT IS NEVER HERE. No API key is read, shown, logged or put in a sentence:
`jarvis_chatbot_api.key_saved` and Windows Credential Manager are not called
at all. Nothing private is read: only the three setting files above, numbers
and names. No network, no card is ever approved here, no write happens before
an approval, and the module never raises into the chat turn.

Standard library only. No I/O at import.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Optional

#: The names this module answers in chat, so the caller has ONE place to wire
#: both jobs without knowing a shape. `jarvis_quick` builds a Result from the
#: answer, and dispatches a change to the runners below.
ANSWER = "cloud_settings"
CHANGE = "cloud_settings_change"

#: The settings files, spelled with their owners' own names when those modules
#: are here (they are in every install) and with the same literals otherwise.
CLOUD_CHOICE_FILE = "cloud-choice.json"
MONEY_FILE = "api-money.json"

#: The file words used in an answer: a bare file name, not a full path (a path
#: holds the Windows user name, and a chat answer does not need it).
CHOICE_WORDS = "cloud-choice.json"
SWITCH_WORDS = "escalate-cloud.json"
MONEY_WORDS = "chatbot\\api-money.json"

#: Where the owner runs the command-line answer instead, for the one thing
#: chat cannot do on a PC whose module is missing.
MONEY_PAGE = "the Chatbot money limits page on the PC"

#: The aliases a person types for a service. The ids AND the short names come
#: from `jarvis_chatbot_api.PRESETS` itself; these are the extra words a person
#: says (the same words `jarvis_quick._CLOUD_PROVIDER_WORDS` uses, kept as
#: plain names here so this module has no import at module level).
_PROVIDER_ALIASES = (
    ("openai", "openai_api"), ("open ai", "openai_api"),
    ("chatgpt", "openai_api"), ("chat gpt", "openai_api"),
    ("deepseek", "deepseek_api"), ("deep seek", "deepseek_api"),
    ("mistral", "mistral_api"),
    ("openrouter", "openrouter_api"), ("open router", "openrouter_api"),
    ("groq", "groq_api"),
    ("xai", "xai_api"), ("x ai", "xai_api"), ("grok", "xai_api"),
    ("anthropic", "anthropic_api"), ("claude", "anthropic_api"),
)


# ---------------------------------------------------------------------------
#   The files, read once per call
# ---------------------------------------------------------------------------

def _config_dir() -> Path:
    """Jarvis's settings folder - through its one owner, jarvis_presets."""
    try:
        import jarvis_presets as P
        return Path(P._config_dir())
    except Exception:                                       # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else (
            Path(os.path.expanduser("~")) / ".openjarvis")


def _choice_path() -> Path:
    try:
        import jarvis_presets as P
        name = getattr(P, "CLOUD_CHOICE_FILE", CLOUD_CHOICE_FILE)
        return Path(P._config_dir()) / str(name)
    except Exception:                                       # noqa: BLE001
        return _config_dir() / CLOUD_CHOICE_FILE


def _read_json(path: Path) -> tuple:
    """(the document, "") or (None, why it cannot be read, in plain words).

    A missing file is NOT an error here: the caller says "not there" in its
    own words. An unreadable or malformed file is, because it must never read
    as "the switch is off" without saying why.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, ""
    except OSError as exc:
        return None, f"it could not be opened ({type(exc).__name__})"
    try:
        got = json.loads(raw)
    except ValueError:
        return None, "it is not readable JSON"
    if not isinstance(got, dict):
        return None, "it is not the expected shape"
    return got, ""


def _saved_words(path: Path) -> str:
    """'saved 31 Oct 2026' for an answer's own evidence, or '' if unknown."""
    try:
        lt = time.localtime(path.stat().st_mtime)
    except Exception:                                       # noqa: BLE001
        return ""
    return f"saved {lt.tm_mday} {time.strftime('%b', lt)} {lt.tm_year}"


def _source(path: Path, words: str) -> str:
    """'(cloud-choice.json, saved 31 Oct 2026)': the file, read by this answer."""
    saved = _saved_words(path)
    return f"({words},{' ' + saved if saved else ' no saved time readable'})"


# ---------------------------------------------------------------------------
#   The code that owns the six services
# ---------------------------------------------------------------------------

def _api():
    """jarvis_chatbot_api, or None. It owns PRESETS, the money file's rules
    and the service names; importing it lazily keeps a backend without it from
    failing to import this module."""
    try:
        import jarvis_chatbot_api as API
    except Exception:                                       # noqa: BLE001
        return None
    return API


def known_ids() -> tuple:
    """The service ids THIS PC knows, in the code's own order, or ()."""
    API = _api()
    if API is None:
        return ()
    try:
        return tuple(API.PRESETS)
    except Exception:                                       # noqa: BLE001
        return ()


def _known_names() -> str:
    """'OpenAI (openai), DeepSeek (deepseek), ...' - the six, read from code."""
    API = _api()
    if API is None:
        return "none - the cloud services are not set up on this PC"
    try:
        return ", ".join(f"{p.company} ({p.short})" for p in API.PRESETS.values())
    except Exception:                                       # noqa: BLE001
        return "none - the cloud services are not set up on this PC"


def provider_for_words(words: str) -> str:
    """The service id a person's words name, or "". Never guesses."""
    text = " ".join(str(words or "").lower().split())
    if not text:
        return ""
    API = _api()
    ids = known_ids()
    for pid in ids:
        try:
            p = API.PRESETS[pid]
            for form in (pid, p.short, p.company, p.name):
                if " ".join(str(form or "").lower().split()) == text:
                    return pid
        except Exception:                                   # noqa: BLE001
            continue
    for word, pid in _PROVIDER_ALIASES:
        if word == text and pid in ids:
            return pid
    return ""


def _who(pid: str) -> str:
    """'DeepSeek (API) - model deepseek-flash at its own host', or the id.

    The service's own name is used when it already carries the company name
    ("DeepSeek (API)", "ChatGPT (OpenAI API)"); otherwise the company leads.
    """
    API = _api()
    if API is None:
        return pid
    try:
        p = API.PRESETS[pid]
        model = p.model
        try:
            model = str(API.model_for(pid)[0] or p.model)
        except Exception:                                   # noqa: BLE001
            pass
        label = (p.name if p.company.lower() in str(p.name or "").lower()
                 else f"{p.company} - {p.name}")
        return f"{label} - model {model} at {p.host}"
    except Exception:                                       # noqa: BLE001
        return pid


def _company(pid: str) -> str:
    API = _api()
    try:
        return API.PRESETS[pid].company
    except Exception:                                       # noqa: BLE001
        return pid


# ---------------------------------------------------------------------------
#   What is on disk
# ---------------------------------------------------------------------------

def provider_state() -> dict:
    """Which cloud service is chosen, from cloud-choice.json, and the file's
    own evidence. Never includes a key."""
    path = _choice_path()
    out = {"path": path, "exists": path.is_file(), "provider": "",
           "raw": "", "error": "", "saved": _saved_words(path)}
    doc, why = _read_json(path)
    if doc is None:
        out["error"] = why
        return out
    raw = str(doc.get("provider") or "").strip()
    out["raw"] = raw
    if not raw:
        out["error"] = "it names no cloud service"
    elif not known_ids():
        out["error"] = "the cloud services are not set up on this PC"
    elif raw not in known_ids():
        out["error"] = (f"it names {raw!r}, a cloud service this PC does not know")
    else:
        out["provider"] = raw
    return out


def _money_api():
    return _api()


def _kinds():
    try:
        import jarvis_cloud_kinds as CK
        return CK
    except Exception:                                       # noqa: BLE001
        return None


def money_line() -> str:
    """"This month: $0.42 of $5.00." for the chosen service, or why not. ""
    when the money record cannot be read."""
    API = _money_api()
    money = money_state()
    if API is None or money.get("error"):
        return ""
    pid = _cap_service(money, provider_state().get("provider") or "")
    if not pid:
        return ("No monthly limit is set, so no paid cloud service is used."
                if not money.get("limits") else "")
    spent = (money.get("month_rows", {}).get(pid) or {}).get("dollars", 0.0)
    return (f"This month: {_money_words(API, spent)} of "
            f"{_money_words(API, money['limits'][pid])}.")


def settings_words() -> str:
    """Everything about cloud help in one reply."""
    CK = _kinds()
    if CK is None:
        return "Cloud help is not set up on this PC."
    st = CK.help_state()
    mode = st["mode"]
    bits = [f"Cloud help is \"{CK.MODE_WORDS[mode]}\". {CK.MODE_DETAIL[mode]}"]
    if st["why"]:
        bits.append(st["why"][0].upper() + st["why"][1:] + ".")
    if st.get("moved"):
        bits.append(st["moved"])
    if mode != "off":
        if st["service_name"]:
            code_co = {"openrouter_zdr": "OpenRouter", "openai_direct": "OpenAI",
                       "anthropic_direct": "Claude (Anthropic)"}.get(st["code_route"],
                                                                    "no service")
            bits.append(f"Questions go to {st['service_name']}, and code goes to "
                        f"{code_co}.")
        else:
            bits.append("No cloud service is chosen yet (the Presets menu's Cloud row).")
        for row in st["rows"]:
            if row["level"] != "offer":
                bits.append(f"{row['label']}: {row['level_words']}.")
    if st["money"]:
        bits.append(st["money"])
    bits.append("Lockdown is on, so nothing is sent." if st["lockdown"]
                else "Lockdown is off.")
    return " ".join(bits)


def money_state() -> dict:
    """The caps and this month's ledger, from chatbot/api-money.json.

    Never raises. `error` is set when the file is there but cannot be read
    (the money module's own `_file_words` sentence says so in plain words);
    a missing file is `exists: False`, which means no cap and no spending."""
    API = _money_api()
    out = {"available": API is not None, "path": None, "exists": False,
           "error": "", "month": "", "month_name": "", "limits": {},
           "month_rows": {}, "month_total": 0.0, "month_requests": 0,
           "other_months": [], "saved": ""}
    if API is None:
        out["error"] = "the money record module is not here"
        return out
    try:
        path = Path(API.money_path())
    except Exception as exc:                                # noqa: BLE001
        out["error"] = f"the money record's place could not be worked out ({type(exc).__name__})"
        return out
    out["path"] = path
    out["exists"] = path.is_file()
    out["saved"] = _saved_words(path)
    if not out["exists"]:
        return out
    try:
        data = API._load()
    except API.MoneyFileError as exc:
        out["error"] = str(API._file_words(str(exc)))
        return out
    except Exception as exc:                                # noqa: BLE001
        out["error"] = f"the money record could not be read ({type(exc).__name__})"
        return out
    try:
        month = str(API.month_key())
        out["month"] = month
        try:
            month_no = int(month.split("-")[1])
            out["month_name"] = API.MONTHS[month_no - 1]
        except Exception:                                   # noqa: BLE001
            out["month_name"] = month
        limits = {}
        for pid in API.PRESETS:
            try:
                amount = API.limit_of(pid, data)
            except Exception:                               # noqa: BLE001
                amount = None
            if amount is not None:
                limits[pid] = float(amount)
        out["limits"] = limits
        rows = data.get("months") or {}
        this_month = rows.get(month) or {}
        money_rows, total, requests = {}, 0.0, 0
        for pid, row in (this_month.items() if isinstance(this_month, dict) else ()):
            if not isinstance(row, dict):
                continue
            dollars = API._num(row.get("dollars")) or 0.0
            count = API._num(row.get("requests")) or 0
            money_rows[pid] = {"dollars": float(dollars), "requests": int(count)}
            total += float(dollars)
            requests += int(count)
        out["month_rows"] = money_rows
        out["month_total"] = total
        out["month_requests"] = requests
        other = []
        for key in sorted(rows):
            if key == month or not isinstance(rows.get(key), dict):
                continue
            d = r = 0
            for pid, row in rows[key].items():
                if not isinstance(row, dict):
                    continue
                d += API._num(row.get("dollars")) or 0.0
                r += API._num(row.get("requests")) or 0
            other.append({"month": key, "dollars": float(d), "requests": int(r)})
        out["other_months"] = other
    except Exception as exc:                                # noqa: BLE001
        out["error"] = f"the money record could not be read ({type(exc).__name__})"
    return out


def _money_words(API, amount) -> str:
    """'$10.00' through the money module's own formatting, so one module owns
    how a dollar amount is written."""
    try:
        return API.dollars(amount)
    except Exception:                                       # noqa: BLE001
        return f"${float(amount or 0):,:.2f}"


def _cap_service(money: dict, provider: str = "") -> str:
    """Which service "my cap" means: the chosen one when it has a cap, else
    the only service that has one. "" when that is not a single answer."""
    limits = money.get("limits") or {}
    if provider and provider in limits:
        return provider
    if len(limits) == 1:
        return next(iter(limits))
    return ""


def _default_cap_service() -> str:
    """The service a plain "set my cap to $5" means, or "" (then ask which)."""
    return _cap_service(money_state(), provider_state().get("provider") or "")


def _sending_sentence() -> str:
    """One honest sentence about what cloud help does now."""
    CK = _kinds()
    if CK is None:
        return "Nothing is sent by itself."
    mode = CK.mode()
    return f"Cloud help is \"{CK.MODE_WORDS[mode]}\": {CK.MODE_DETAIL[mode]}"


# ---------------------------------------------------------------------------
#   1. The answers - one fixed sentence per shape, read fresh every time
# ---------------------------------------------------------------------------

#: What escalation never sends. The project's first rule, in the owner's words,
#: and the same list jarvis_router.choose()'s gates enforce.
_NEVER_SENT = ("Email, files, notes, credentials, stored memory, a picture, your "
               "screen, a private question, a pasted secret and a conversation that "
               "has already read text from outside this PC never go to the cloud.")


def _provider_words() -> str:
    st = provider_state()
    if not st["exists"]:
        return ("The cloud service is not set up on this PC yet: cloud-choice.json is not "
                "there. That means there is no cloud path at all - every answer is "
                "written by the model on this PC. To set one up, say \"switch to "
                "DeepSeek as my cloud provider\" (one approval card asks first), or "
                "pick one in the Presets menu.")
    pid = st["provider"]
    if not pid:
        why = st["error"] or "it cannot be read"
        return (f"The cloud provider file cloud-choice.json is there but {why}, so no "
                f"cloud service is set up on this PC: every answer is written here and "
                f"there is no cloud path at all. Pick one in the Presets menu, or say "
                f"\"switch to DeepSeek as my cloud provider\".")
    return (f"Your cloud service is {_who(pid)}. I read that from cloud-choice.json "
            f"({st['saved'] or 'no saved time readable'}). That is only a choice. "
            f"{_sending_sentence()}")


def _on_cloud_words() -> str:
    st = provider_state()
    if not st["provider"]:
        return ("No - this answer is written on this PC, and the cloud service is not "
                "set up: cloud-choice.json " + ("is not there" if not st["exists"]
                                               else "does not hold a usable choice") +
                ", so every answer is written by the model here.")
    return (f"This answer is written on this PC, not by a cloud service. "
            f"{_who(st['provider'])} is chosen for hard questions (cloud-choice.json, "
            f"{st['saved'] or 'no saved time readable'}). "
            f"{_sending_sentence()}")


def _escalation_words() -> str:
    CK = _kinds()
    if CK is None:
        return "No - cloud help is not set up on this PC."
    mode = CK.mode()
    if mode == "off":
        return ("No - cloud help is Off, so nothing is sent to a cloud AI. Say \"turn "
                "the cloud on\" to have it suggested again (one approval card).")
    who = provider_state().get("provider")
    who = _company(who) if who else "a cloud service once one is chosen"
    return (f"Yes - cloud help is \"{CK.MODE_WORDS[mode]}\", for {who}. "
            f"{CK.MODE_DETAIL[mode]} {_NEVER_SENT} Say \"turn the cloud off\" to "
            "stop it at once.")


def _cap_words() -> str:
    API = _money_api()
    money = money_state()
    if API is None:
        return ("I cannot read the money record on this PC (the cloud money module is "
                "not here), so I cannot say what your cap is.")
    if money.get("error"):
        return ("I cannot say what your cap is: " + str(money["error"]).rstrip(".") + ".")
    if not money["exists"]:
        return ("No cap is set up on this PC yet: chatbot\\api-money.json is not there, "
                "so no paid cloud service can be used at all. Say \"set my cap to $5\" "
                "to set one (one approval card asks first).")
    chosen = provider_state().get("provider") or ""
    pid = _cap_service(money, chosen)
    limits = money["limits"]
    if pid:
        p = API.PRESETS[pid]
        return (f"Your cap for {p.company} is {_money_words(API, limits[pid])} a month. "
                f"Read from chatbot\\api-money.json "
                f"({money['saved'] or 'no saved time readable'}).")
    if not limits:
        return ("No monthly cap is set for any cloud service in chatbot\\api-money.json, "
                "and a missing cap means that service is not used at all - it does not "
                "mean unlimited. Say \"set my cap to $5\" (one approval card asks first).")
    parts = "; ".join(f"{API.PRESETS[pid].company} {_money_words(API, amount)} a month"
                      for pid, amount in limits.items())
    return ("No single cloud service is chosen to be your cap, and these caps are set in "
            f"chatbot\\api-money.json: {parts}. Say which one to change, for example "
            "\"set my DeepSeek cap to $5\".")


def _spend_words() -> str:
    API = _money_api()
    money = money_state()
    if API is None:
        return ("I cannot read the money record on this PC (the cloud money module is "
                "not here), so I cannot say what has been spent.")
    if money.get("error"):
        return ("I cannot say what has been spent: " + str(money["error"]).rstrip(".") + ".")
    if not money["exists"]:
        return ("Nothing is recorded yet: chatbot\\api-money.json is not there, so no "
                "monthly cap is set and no cloud spend has been written down.")
    month = money.get("month_name") or money.get("month") or "this month"
    total = _money_words(API, money["month_total"])
    count = money["month_requests"]
    head = (f"This month ({month}): about {total} is recorded, from {count} "
            f"answer{'s' if count != 1 else ''}.")
    other = money.get("other_months") or []
    if other:
        bits = []
        for row in other:
            nm = row["month"]
            try:
                nm = API.MONTHS[int(str(row["month"]).split("-")[1]) - 1]
            except Exception:                               # noqa: BLE001
                pass
            n = row["requests"]
            bits.append(f"{nm} - {n} answer{'s' if n != 1 else ''}, about "
                        f"{_money_words(API, row['dollars'])}")
        head += " The ledger also holds " + "; ".join(bits) + "."
    else:
        head += " The ledger holds no earlier month."
    chosen = provider_state().get("provider") or ""
    pid = _cap_service(money, chosen)
    if pid:
        p = API.PRESETS[pid]
        spent = (money["month_rows"].get(pid) or {}).get("dollars", 0.0)
        head += (f" For {p.company} this month: about {_money_words(API, spent)} of its "
                 f"{_money_words(API, money['limits'][pid])} cap.")
    head += (f" Read from chatbot\\api-money.json "
             f"({money['saved'] or 'no saved time readable'}).")
    return head


def _what_it_does_words() -> str:
    CK = _kinds()
    if CK is None:
        return "Cloud help is not set up on this PC."
    modes = " ".join(f"\"{CK.MODE_WORDS[m]}\": {CK.MODE_DETAIL[m]}" for m in CK.MODES)
    return (f"Cloud help is how a hard question may go to another company's AI. {modes} "
            f"{_NEVER_SENT} Right now it is \"{CK.MODE_WORDS[CK.mode()]}\".")


def _never_list_words() -> str:
    CK = _kinds()
    if CK is None:
        return "Cloud help is not set up on this PC."
    words, readable = CK.never_words()
    if not readable:
        return ("Your never-send list cannot be read, so nothing is sent to a cloud AI "
                "until it can.")
    if not words:
        return ("Your never-send list is empty. Say \"never send Priya to the cloud\" "
                "to add a name or a word. Names and contact details are already asked "
                "about before anything goes.")
    return "Never sent to a cloud AI: " + ", ".join(words) + "."


def answer(shape: str) -> str:
    """The one fixed answer for a shape `prompt()` returned. Never a model."""
    shape = str(shape or "")
    if shape == "provider":
        return _provider_words()
    if shape == "on_cloud":
        return _on_cloud_words()
    if shape == "escalation":
        return _escalation_words()
    if shape == "cap":
        return _cap_words()
    if shape == "settings":
        return settings_words()
    if shape == "spend":
        return _spend_words()
    if shape == "what_it_does":
        return _what_it_does_words()
    if shape == "never_list":
        return _never_list_words()
    if shape == "log":
        try:
            import jarvis_cloud_log as CL
            return CL.words()
        except Exception:                                   # noqa: BLE001
            return "This PC can't read the cloud log right now."
    if shape in ("limits", "news", "month"):
        return _offers_words(shape)
    return ""


# ---------------------------------------------------------------------------
#   2. The changes - through the doors that already exist, nothing before a yes
# ---------------------------------------------------------------------------

def set_provider(pid: str) -> tuple:
    """Make ONE service the chosen cloud provider - through its own door.

    `jarvis_presets.apply_cloud` refuses a name this PC does not know (and says
    the six), refuses a service this PC cannot use yet BEFORE any card, and
    raises the ONE `change_own_config` card; cloud-choice.json is written only
    after that yes. This module copies none of those rules and approves nothing.
    """
    name = str(pid or "").strip()
    ids = known_ids()
    if not ids:
        return 503, {"ok": False, "changed": False,
                     "error": ("the cloud services are not set up on this PC, so no "
                               "cloud provider can be chosen")}
    if name not in ids:
        return 400, {"ok": False, "changed": False,
                     "error": (f"there is no cloud service called {name!r} on this PC; "
                               f"the services are {_known_names()}")}
    try:
        import jarvis_presets as P
    except Exception:                                       # noqa: BLE001
        return 503, {"ok": False, "changed": False,
                     "error": "the cloud settings are not set up on this PC"}
    try:
        return P.apply_cloud(provider=name)
    except Exception as exc:                                # noqa: BLE001
        return 503, {"ok": False, "changed": False,
                     "error": f"the cloud provider could not be changed ({type(exc).__name__})"}


def set_escalation(on: bool) -> tuple:
    """Turn the standing switch on (ONE card) or off (instant) - its own door."""
    try:
        import jarvis_presets as P
    except Exception:                                       # noqa: BLE001
        return 503, {"ok": False, "changed": False, "card": False,
                     "error": "the cloud settings are not set up on this PC"}
    try:
        return P.cloud_escalate(on=bool(on))
    except Exception as exc:                                # noqa: BLE001
        return 503, {"ok": False, "changed": False,
                     "error": f"the cloud switch could not be changed ({type(exc).__name__})"}


def set_mode(mode: str) -> tuple:
    """The main choice. Down at once; up raises ONE card."""
    CK = _kinds()
    if CK is None:
        return 503, {"ok": False, "changed": False,
                     "error": "the cloud settings are not set up on this PC"}
    return CK.set_mode(mode)


def change_never(kind: str, word: str) -> tuple:
    """Add at once; taking one off raises ONE card."""
    CK = _kinds()
    if CK is None:
        return 503, {"ok": False, "changed": False,
                     "error": "the cloud settings are not set up on this PC"}
    if kind == "never_add":
        return CK.never_add([word])
    if kind == "never_remove":
        return CK.never_remove(word)
    return 200, {"ok": True, "changed": False}


def set_row(row: str, level: str = None, route: str = None) -> tuple:
    """One row's level, or where code goes. Down at once; up raises ONE card."""
    CK = _kinds()
    if CK is None:
        return 503, {"ok": False, "changed": False,
                     "error": "the cloud settings are not set up on this PC"}
    return CK.set_row(row, level=level, route=route)


def set_cap(dollars, *, provider: str = "", peer=None, local=None) -> tuple:
    """Set ONE service's monthly money cap - through the route's own door.

    `jarvis_chatbot_limits.change` is the exact function behind
    `POST /api/chatbot/money`. It decides the DIRECTION from the amount against
    the cap it already holds: an amount above today's cap raises ONE card at
    tier "ask" and writes nothing before that yes; an amount at or below it only
    spends less, so it applies at once with no card.
    No card is ever approved here and no file is written by this module.

    With no service named, the chosen provider is used; when that is not a
    single answer the turn ASKS which service, and nothing is raised.
    """
    API = _money_api()
    if API is None:
        return 503, {"ok": False, "changed": False,
                     "error": "the money record is not set up on this PC"}
    amount = _dollars_value(dollars)
    if amount is None:
        return 400, {"ok": False, "changed": False,
                     "error": "say the monthly cap as a number of dollars, for example $5"}
    pid = str(provider or "").strip()
    if not pid:
        pid = _default_cap_service()
    if not pid:
        return 409, {"ok": False, "changed": False,
                     "error": ("say which cloud service's cap to change: "
                               f"{_known_names()}")}
    if pid not in API.PRESETS:
        return 400, {"ok": False, "changed": False,
                     "error": (f"there is no cloud service called {pid!r} on this PC; "
                               f"the services are {_known_names()}")}
    try:
        import jarvis_chatbot_limits as L
    except Exception:                                       # noqa: BLE001
        return 503, {"ok": False, "changed": False,
                     "error": (f"changing the monthly cap from chat is not set up on this "
                               f"PC; it is done in {MONEY_PAGE}")}
    body = {"action": "raise_limit",
            "service": str(API.PRESETS[pid].short),
            "dollars": float(amount)}
    try:
        return L.change(body, peer=peer, local=local)
    except Exception as exc:                                # noqa: BLE001
        return 503, {"ok": False, "changed": False,
                     "error": f"the monthly cap could not be changed ({type(exc).__name__})"}


def _dollars_value(value) -> Optional[float]:
    """A dollars amount from a number or from the words a person typed."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        got = float(value)
        return got if got == got and got >= 0 and got != float("inf") else None
    text = str(value or "")
    found = re.search(r"\$?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", text)
    if not found:
        return None
    try:
        return float(found.group(1).replace(",", ""))
    except ValueError:
        return None


def change_words(kind: str, status, body, *, provider: str = "") -> str:
    """The one chat sentence for a change, built ONLY from the door's own body.

    It never says "done" unless the body says a change really happened; a card
    that was not approved is reported as not changed, and a card that is still
    waiting is reported as waiting. That is the same honesty rule the cloud
    provider and the standing switch runners in jarvis_quick.py already keep.
    """
    body = body if isinstance(body, dict) else {}
    if kind == "extra_group" or kind.startswith("offers_"):
        return str(body.get("message") or body.get("error") or "Nothing was changed.")
    if kind == "never_kind":
        return ("Names and contact details are already asked about before anything goes "
                "to a cloud AI. To block a particular one, say \"never send Priya to "
                "the cloud\".")
    if kind in ("never_add", "never_remove"):
        if body.get("outcome") and body.get("changed") is not True:
            return f"Not changed - the approval card was not approved ({body['outcome']})."
        if body.get("error"):
            return f"Nothing was changed: {body['error']}."
        word = provider or "that"
        if kind == "never_remove":
            return f"\"{word}\" is off your never-send list."
        if body.get("changed") is not True:
            return f"\"{word}\" is already on your never-send list."
        return (f"Added \"{word}\" to your never-send list. It never goes to a cloud AI, "
                "even if you tap Send.")
    if kind in ("mode", "row", "route"):
        said = str(body.get("message") or body.get("error") or "").strip()
        if body.get("outcome") and body.get("changed") is not True:
            return f"Not changed - the approval card was not approved ({body['outcome']})."
        return said or "Nothing was changed."
    if kind == "provider":
        if status in (200, 202) and body.get("changed") is True:
            name = _company(str(body.get("provider") or provider))
            said = str(body.get("message") or "").strip()
            return f"Making {name} the cloud service: done. " + said
        outcome = str(body.get("outcome") or "").strip()
        if outcome:
            return (f"The cloud service was not changed - the ONE approval card was not "
                    f"approved ({outcome}), so it stays as it was.")
        reason = (str(body.get("error") or "").strip()
                  or str(body.get("message") or "").strip()
                  or "the PC refused it")
        return f"Nothing was changed - {reason}"
    if kind == "escalation":
        error = str(body.get("error") or "").strip()
        if error:
            return error
        said = (str(body.get("said") or "").strip()
                or str(body.get("message") or "").strip())
        pending = (body.get("waiting") is True
                   or (body.get("card") is True and body.get("changed") is not True
                       and not body.get("outcome")))
        if pending:
            if not re.search(r"wait|approv|card", said, re.I):
                said = (said + " " if said else "") + (
                    "Waiting for your yes on the approval card on this PC. Nothing "
                    "has changed yet.")
            return said
        if body.get("changed") is True:
            if said:
                return said
            return ("Escalation is on now." if body.get("on") is True
                    else "Escalation is off now.")
        return said or "Nothing was changed."
    if kind == "cap":
        error = str(body.get("error") or "").strip()
        said = str(body.get("said") or "").strip()
        if status in (200, 202) and body.get("changed") is True:
            return said or "The monthly cap was changed."
        if error:
            reason = str(body.get("message") or "").strip() or error
            return (f"Nothing was changed - {reason}")
        return said or "Nothing was changed."
    return "Nothing was changed."


# ---------------------------------------------------------------------------
#   The sentences this module claims - questions first, changes second
# ---------------------------------------------------------------------------

#: A question, even after normalize_spoken_command strips its polite lead-in:
#: "will you send things to the cloud by yourself?" becomes "send things to the
#: cloud by yourself", which must never be read as the command to start doing
#: it. Checked against the RAW words, before any change parser runs.
_QUESTION_LEADS = frozenset({
    "is", "are", "was", "were", "am", "do", "does", "did", "can", "could",
    "will", "would", "should", "shall", "what", "which", "who", "how", "have",
    "has", "tell", "explain", "show", "list",
})


def _is_question(raw: str) -> bool:
    text = " ".join(str(raw or "").strip().split())
    if not text:
        return False
    if text.endswith("?"):
        return True
    first = re.sub(r"^[^a-z0-9']+", "", text.lower().split()[0])
    return first in _QUESTION_LEADS


_Q_PROVIDER = re.compile(
    r"(?:which|what)\s+(?:cloud\s+)?(?:provider|service|api)\s+"
    r"(?:am\s+i|are\s+(?:you|we))\s+(?:using|on|connected\s+to|set\s+to)\b.*"
    r"|(?:which|what)\s+(?:cloud\s+)?(?:provider|service)\s+(?:is\s+)?"
    r"(?:chosen|selected|set|in\s+use|active)\b.*"
    r"|what(?:'s|\s+is)\s+my\s+cloud\s+(?:provider|service)\b.*"
    r"|which\s+cloud\s+(?:am\s+i|are\s+we)\s+(?:on|using|connected\s+to)\b.*")

_Q_ON_CLOUD = re.compile(
    r"am\s+i\s+(?:on|using|connected\s+to)\s+(?:the\s+)?cloud\b.*"
    r"|am\s+i\s+on\s+(?:a\s+)?(?:cloud|the\s+cloud)\b.*")

_Q_ESCALATION = re.compile(
    r"(?:is|are)\s+(?:the\s+)?(?:cloud\s+)?escalation\s+"
    r"(?:on|off|enabled|disabled|turned\s+(?:on|off)|switched\s+(?:on|off))\b.*"
    r"|(?:is|are)\s+(?:the\s+)?(?:cloud\s+)?escalation\s+switch\s+(?:on|off)\b.*"
    # "cloud help" is what people call this switch. Without it the question
    # reached the chat model, which answered "off" while the switch was on
    # (field test, 2026-12-26).
    r"|(?:is|are)\s+(?:the\s+|my\s+)?cloud\s+help(?!\s+for\b)\s+"
    r"(?:on|off|enabled|disabled|turned\s+(?:on|off)|switched\s+(?:on|off))\b.*"
    # The WHAT that goes up is REQUIRED here (2026-11-18), and that is the fix
    # for the merge with #1379's exact-name sweep: the bare row alias in the
    # "Does Jarvis ...?" shape - "does jarvis escalate to the cloud?" - is the
    # `cloud-escalation` CATALOGUE row's own ordinary question ("Does Jarvis
    # <alias>?"), so the catalogue lane must answer it instead. The switch
    # question the owner asks is "will you send things to the cloud by
    # yourself?", which says what goes up.
    r"|(?:will|would|do|does)\s+(?:you|jarvis)\s+(?:automatically\s+|ever\s+)?"
    r"(?:send|share|use|escalate)\s+(?:things|stuff|questions|anything|messages?|"
    r"words?)\s+(?:to\s+)?(?:the\s+)?cloud\b.*"
    r"|(?:will|would|do|does)\s+(?:you|jarvis)\s+(?:send|escalate|share)\b.*"
    r"(?:by\s+yourself|on\s+your\s+own|without\s+asking|automatically)\b.*"
    r"|send\s+things\s+to\s+the\s+cloud\s+by\s+yourself\b.*")

_Q_WHAT_IT_DOES = re.compile(
    r"what\s+(?:does|do)\s+(?:cloud\s+)?escalation\s+(?:actually\s+)?"
    r"(?:do|mean|change|send|allow)\b.*"
    r"|what\s+happens\s+(?:when|if)\s+(?:cloud\s+)?escalation\s+"
    r"(?:is\s+on|is\s+enabled|turns?\s+on|goes?\s+on)\b.*"
    # "what is cloud escalation?" is the `cloud-escalation` CATALOGUE row's own
    # id words in an ordinary shape, so the catalogue lane answers it (2026-11-18,
    # the merge fix): the compound "cloud escalation" is deliberately NOT a
    # subject here. The switch's own words are "escalation" and "cloud switch".
    r"|what\s+(?:is|does)\s+(?:the\s+|my\s+)?(?:standing\s+)?"
    r"(?:escalation|cloud\s+switch)\b.*"
    r"|explain\s+(?:the\s+)?(?:cloud\s+)?escalation\b.*"
    r"|what\s+can\s+(?:go|be\s+sent)\s+to\s+the\s+cloud\b.*")

_Q_CAP = re.compile(
    r"what(?:'s|\s+is)\s+my\s+(?:monthly\s+|cloud\s+|api\s+|spending\s+)?"
    r"(?:cap|limit|budget)\b.*"
    r"|what(?:'s|\s+is)\s+(?:the|my)\s+(?:monthly\s+)?(?:cloud|api|chatbot)\s+"
    r"(?:cap|limit|budget)\b.*"
    r"|how\s+much\s+(?:can|may|are)\s+(?:you|jarvis)\s+(?:spend|allowed\s+to\s+spend)\b.*"
    r"|what\s+is\s+my\s+spending\s+limit\b.*")

_Q_SPEND = re.compile(
    r"how\s+much\s+(?:have|did|do)\s+i\s+spend\s+(?:this\s+month|so\s+far)\b.*"
    r"|how\s+much\s+(?:have|did)\s+i\s+(?:spend|spent)\s*\??$"
    r"|how\s+much\s+(?:has|have)\s+(?:you|jarvis)\s+spent\s*"
    r"(?:this\s+month|so\s+far)?\s*\??$"
    r"|how\s+much\s+(?:have|did)\s+i\s+(?:spent|spend)\s+"
    r"(?:this\s+month|so\s+far)\b.*"
    r"|(?:what(?:'s|\s+is)|show\s+(?:me\s+)?)\s+(?:my\s+)?spending\s+"
    r"(?:this\s+month|so\s+far|summary|total|report)\b.*")

_Q_SETTINGS = re.compile(
    r"(?:what\s+(?:are|is)\s+|show\s+(?:me\s+)?|list\s+)?(?:my|the)\s+cloud\s+"
    r"(?:help\s+)?settings?\b.*"
    r"|what\s+is\s+(?:my\s+)?cloud\s+help\b(?:\s+set\s+to)?\s*\??")

# The never-send list (2026-12-27): read it, add to it, or take one off.
_Q_NEVER = re.compile(
    r"(?:what(?:'s|\s+is)\s+on|show(?:\s+me)?|list|read(?:\s+me)?)\s+(?:my|the)\s+"
    r"never[\s-]send\s+list\??")
_CLOUD_DEST = (r"(?:to|with)\s+(?:the\s+)?(?:cloud(?:\s+(?:ai|model|brain))?|deepseek|"
               r"openai|chat\s?gpt|online\s+ai)")
_NEVER_ADD = (
    re.compile(r"(?:please\s+)?never\s+(?:ever\s+)?(?:send|share|tell)\s+"
               r"(?:anything\s+about\s+)?(?P<what>[^.?!]{1,80}?)\s+" + _CLOUD_DEST +
               r"(?:\s+(?:again|please))?[.!]?", re.I),
    re.compile(r"(?:please\s+)?add\s+(?P<what>[^.?!]{1,80}?)\s+to\s+(?:my|the)\s+"
               r"never[\s-]send\s+list[.!]?", re.I),
)
_NEVER_REMOVE = re.compile(
    r"(?:please\s+)?(?:take|remove|delete)\s+(?P<what>[^.?!]{1,80}?)\s+(?:off|from)\s+"
    r"(?:my|the)\s+never[\s-]send\s+list[.!]?", re.I)
#: "never send this to the cloud" is the chat's keep-it-here, not a list word.
_NOT_A_WORD = re.compile(r"(?:this|that|it|these|those|them|anything|everything|"
                         r"any of (?:this|that|it)|this (?:chat|conversation))", re.I)
_A_KIND = re.compile(r"(?:(?:my|our|any|the|people'?s|other people'?s)\s+)*"
                     r"(?:names?|e-?mails?|email addresses|phone numbers?|addresses|"
                     r"contact (?:details|info)|personal (?:details|info))", re.I)


def _change_never(raw: str) -> Optional[dict]:
    """"never send Priya to the cloud" and friends, read from the owner's own
    words so the capitals stay as typed."""
    text = " ".join(str(raw or "").replace("\u2019", "'").split())
    text = re.sub(r"^(?:hey\s+)?atlas[,:]?\s+", "", text, flags=re.I)
    m = _NEVER_REMOVE.fullmatch(text)
    if m:
        return {"kind": "never_remove", "word": m.group("what").strip(" \"'")}
    for rx in _NEVER_ADD:
        m = rx.fullmatch(text)
        if m:
            what = m.group("what").strip(" \"'")
            if _NOT_A_WORD.fullmatch(what):
                return None
            if _A_KIND.fullmatch(what):
                return {"kind": "never_kind", "word": what}
            return {"kind": "never_add", "word": what}
    return None


# When offers are made, what cloud help can't do, and what changed (2026-12-27).
_Q_LIMITS = re.compile(
    r"what\s+(?:can'?t|can\s+not|cannot)\s+cloud\s+help\s+do\??"
    r"|what\s+(?:are|is)\s+(?:the\s+)?(?:limits?|limitations)\s+of\s+cloud\s+help\??")
_Q_NEWS = re.compile(
    r"(?:what(?:'s|\s+is)\s+new|what(?:'s|\s+has)?\s+changed)\s+(?:with|in|about)\s+"
    r"cloud\s+help\??")
_Q_MONTH = re.compile(
    r"(?:how\s+(?:much|often)\s+(?:did|have)\s+i\s+use(?:d)?\s+cloud\s+help"
    r"(?:\s+this\s+month)?|cloud\s+help\s+this\s+month)\??")
_OFFERS_SHAPES = (
    re.compile(r"(?:please\s+)?offer\s+(?:me\s+)?(?:the\s+)?cloud(?:\s+help)?\s+(?:at\s+most\s+)?"
               r"(?P<n>\d{1,2}|once|twice)(?:\s+times?)?\s+a\s+day[.!]?", re.I),
    re.compile(r"(?:please\s+)?(?:stop|don'?t)\s+offer(?:ing)?\s+(?:me\s+)?(?:the\s+)?"
               r"cloud(?:\s+help)?[.!]?", re.I),
    re.compile(r"(?:please\s+)?(?:start\s+)?offer(?:ing)?\s+(?:me\s+)?cloud\s+help\s+again[.!]?",
               re.I),
)


def _change_offers(raw: str) -> Optional[dict]:
    text = " ".join(str(raw or "").replace("\u2019", "'").split())
    text = re.sub(r"^(?:hey\s+)?atlas[,:]?\s+", "", text, flags=re.I)
    often, stop, again = _OFFERS_SHAPES
    m = often.fullmatch(text)
    if m:
        n = {"once": "1", "twice": "2"}.get(m.group("n").lower(), m.group("n"))
        return {"kind": "offers_a_day", "word": n}
    if stop.fullmatch(text):
        return {"kind": "offers_a_day", "word": "0"}
    if again.fullmatch(text):
        return {"kind": "offers_resume", "word": "all"}
    return None


def _extra_sentence(raw: str, forms: list) -> Optional[dict]:
    try:
        import jarvis_cloud_extra as CX
    except Exception:                                       # noqa: BLE001
        return None
    if CX.is_ask(raw):
        return {"intent": "cloud_extra_ask"}
    got = CX.switch_words(raw)
    if got is None or any(_change_choice(f) for f in forms):
        return None
    return {"intent": CHANGE, "kind": "extra_group", "word": got[0], "on": got[1]}


def set_group(group: str, on: bool) -> tuple:
    try:
        import jarvis_cloud_extra as CX
        return CX.set_group(group, on)
    except Exception:                                       # noqa: BLE001
        return 400, {"ok": False, "error": "This PC can't change that."}


def change_offers(kind: str, word: str) -> tuple:
    try:
        import jarvis_cloud_offers as OF
        return OF.change(kind, word)
    except Exception:                                       # noqa: BLE001
        return 400, {"ok": False, "error": "This PC can't change cloud help offers."}


def _offers_words(shape: str) -> str:
    try:
        import jarvis_cloud_offers as OF
        got = OF.state()
    except Exception:                                       # noqa: BLE001
        return "This PC can't read that right now."
    if shape == "limits":
        return "What cloud help can't do:\n" + "\n".join(f"- {x}" for x in got["limits"])
    if shape == "news":
        lines = got["news"] or [line for _v, line in OF.NEWS][-2:]
        return "Lately in cloud help:\n" + "\n".join(f"- {x}" for x in lines)
    return got["month"] or "No cloud help offers or sends this month."


_Q_LOG = re.compile(
    r"(?:what|which)\s+(?:have\s+you|did\s+you)\s+(?:sen[dt])\s+(?:to\s+)?(?:the\s+)?cloud"
    r"(?:\s+(?:today|lately|recently|this\s+week))?\??"
    r"|(?:show(?:\s+me)?|read(?:\s+me)?)\s+(?:the\s+|my\s+)?cloud\s+log\.?")


_Q_QUESTION_SHAPES = (
    ("log", _Q_LOG),
    ("limits", _Q_LIMITS),
    ("news", _Q_NEWS),
    ("month", _Q_MONTH),
    ("never_list", _Q_NEVER),
    ("settings", _Q_SETTINGS),
    ("what_it_does", _Q_WHAT_IT_DOES),
    ("escalation", _Q_ESCALATION),
    ("on_cloud", _Q_ON_CLOUD),
    ("provider", _Q_PROVIDER),
    ("cap", _Q_CAP),
    ("spend", _Q_SPEND),
)


def _forms(normalized: str, raw: str) -> list:
    forms = []
    for form in (normalized, " ".join(str(raw or "").strip().lower().split())):
        if form and form not in forms:
            forms.append(form)
    return forms


# --- the changes: only the sentences no earlier door claims -----------------

_ESC_ON = re.compile(
    r"(?:turn|switch)\s+on\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\b.*"
    r"|(?:turn|switch)\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\s+on\b.*"
    r"|(?:enable|activate|start)\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\b.*"
    r"|(?:turn|switch)\s+on\s+(?:the\s+|my\s+)?cloud\s+(?:switch|help(?!\s+for\b))\b.*"
    r"|(?:enable|activate)\s+(?:the\s+|my\s+)?cloud\s+(?:switch|help(?!\s+for\b))\b.*"
    r"|start\s+escalating\b.*")

_ESC_OFF = re.compile(
    r"(?:turn|switch)\s+off\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\b.*"
    r"|(?:turn|switch)\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\s+off\b.*"
    r"|(?:disable|deactivate|stop)\s+(?:the\s+|my\s+)?(?:standing\s+)?escalation\b.*"
    r"|(?:turn|switch)\s+off\s+(?:the\s+|my\s+)?cloud\s+(?:switch|help(?!\s+for\b))\b.*"
    r"|(?:disable|deactivate)\s+(?:the\s+|my\s+)?cloud\s+(?:switch|help(?!\s+for\b))\b.*"
    r"|stop\s+escalating\b(?![^.;!?]*\bto\s+the\s+cloud\b).*"
    r"|(?:stop|don'?t)\s+send(?:ing)?\s+(?:things|stuff|questions|them)?\s*"
    r"to\s+the\s+cloud\s+(?:by\s+yourself|on\s+your\s+own|without\s+asking|"
    r"automatically)\b.*")

#: "set my cap to $5", "set the monthly limit to 5 dollars", "lower my cap to
#: $2.50", "set my DeepSeek cap to $5". The service word is optional; without
#: it the chosen one is used and, when that is not a single answer, the turn
#: asks which - it never guesses and never raises a card for a guess.
_CAP_AMOUNT = r"(?P<amount>\$?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?\s*(?:dollars?|bucks|usd)?)"
_CAP_CHANGE = re.compile(
    r"(?:set|change|make|put|raise|lower|cap|limit)\b[^0-9$]{0,40}?"
    r"(?:cap|limit|budget|spending)\b[^0-9$]{0,20}?"
    + _CAP_AMOUNT + r"(?:\s*(?:a|per)\s+month|\s+monthly)?\s*\??$")

_CAP_CHANGE_NAMED = re.compile(
    r"(?:set|change|raise|lower|make)\s+(?:my|the)\s+"
    r"(?P<service>openai|chatgpt|deepseek|deep\s+seek|mistral|openrouter|"
    r"open\s+router|groq|xai|grok|claude|anthropic|cloud|api)\s+"
    r"(?:monthly\s+)?(?:cap|limit|budget)\s+(?:to|at|of)\s+"
    r"(?P<amount2>\$?\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?\s*(?:dollars?|bucks|usd)?)"
    r"(?:\s*(?:a|per)\s+month|\s+monthly)?\s*\??$")

_PROVIDER_CHANGE_NAMED = re.compile(
    r"(?:switch|change|move|set|make|use|choose|pick)\s+(?:me\s+)?(?:over\s+)?"
    r"(?:my\s+|the\s+|our\s+)?(?:cloud\s+)?(?:provider|service|api)\s+"
    r"(?:to|as)\s+(?P<name>[a-z0-9][a-z0-9 .'-]{1,40}?)\s*\??$"
    r"|(?:switch|change|move|use|choose|pick|set)\s+(?:me\s+)?(?:over\s+)?"
    r"(?:to\s+)?(?P<name2>[a-z0-9][a-z0-9 .'-]{1,40}?)\s+(?:as|for)\s+"
    r"(?:my\s+|the\s+|our\s+)?(?:cloud\s+)?(?:provider|service|api)\s*\??$")


_LEAD = r"(?:(?:please|hey atlas|atlas|can you|could you|from now on)[,\s]+)*"
_END = r"(?:\s+(?:please|from now on|for me))?\s*[.!?]?"
_CLOUD = r"(?:(?:the\s+)?cloud(?:\s+help)?)"
_ROW_WORDS = {"questions": "questions", "hard questions": "questions",
              "second tries": "questions", "code": "code", "coding": "code",
              "research": "writing", "writing": "writing", "long writing": "writing",
              "research and writing": "writing"}
_ROW = "(?P<row>" + "|".join(sorted(map(re.escape, _ROW_WORDS), key=len, reverse=True)) + ")"
_MODE_SHAPES = (
    ("off", re.compile(_LEAD + r"(?:(?:turn|switch)\s+(?:off\s+" + _CLOUD + r"|" + _CLOUD
                       + r"\s+off)|(?:set\s+)?" + _CLOUD + r"\s+(?:to\s+)?off|"
                       r"never use the cloud)" + _END)),
    ("each_time", re.compile(_LEAD + r"(?:(?:turn|switch)\s+(?:on\s+" + _CLOUD + r"|"
                             + _CLOUD + r"\s+on)|(?:set\s+)?" + _CLOUD
                             + r"\s+(?:to\s+)?ask (?:me )?every time|"
                             r"ask (?:me )?every time (?:before using|about) the cloud)"
                             + _END)),
    ("once_per_chat", re.compile(_LEAD + r"(?:(?:set\s+)?" + _CLOUD + r"\s+(?:to\s+)?)?"
                                 r"ask (?:me )?once per (?:chat|conversation)"
                                 r"(?:\s+(?:before using|about|for) the cloud)?" + _END)),
)
_ROW_SHAPES = (
    ("never", re.compile(_LEAD + r"(?:never|don'?t ever|stop using) (?:use )?the cloud for "
                         + _ROW + _END)),
    ("ask_me", re.compile(_LEAD + r"only use the cloud for " + _ROW
                          + r" (?:when|if) i ask(?: you)?(?: for it)?" + _END)),
    ("offer", re.compile(_LEAD + r"(?:suggest|offer) the cloud for " + _ROW
                         + r"(?: again)?" + _END)),
)
_ROUTE_SHAPE = re.compile(_LEAD + r"send (?:my )?code to (?P<to>open\s?router|open\s?ai)"
                          + _END)


def _change_choice(form: str) -> Optional[dict]:
    """A sentence that changes the main choice, a row or where code goes."""
    for mode, shape in _MODE_SHAPES:
        if shape.fullmatch(form):
            return {"kind": "mode", "mode": mode}
    for level, shape in _ROW_SHAPES:
        m = shape.fullmatch(form)
        if m:
            return {"kind": "row", "row": _ROW_WORDS[m.group("row")], "level": level}
    m = _ROUTE_SHAPE.fullmatch(form)
    if m:
        route = "openrouter_zdr" if "router" in m.group("to") else "openai_direct"
        return {"kind": "route", "route": route}
    return None


def _change_escalation(form: str) -> Optional[dict]:
    # The existing "cloud escalation" door keeps its own sentences: its words
    # are pinned by test_cloud_escalate_setting.py, and this module must not
    # take them over. It only adds the phrasings that door does not know.
    if "cloud escalation" in form:
        return None
    if _ESC_ON.fullmatch(form):
        return {"kind": "escalation", "on": True}
    if _ESC_OFF.fullmatch(form):
        return {"kind": "escalation", "on": False}
    return None


def _names_a_limits_row(form: str) -> bool:
    """True when "set X limit to N" names one of the Limits table's own rows
    ("the jobs at once limit", "the trusted mode limit"), so that sentence goes
    to that row and never becomes a change to the monthly cloud cap
    (2026-12-15)."""
    m = re.match(r"(?:set|change|make|put|raise|lower)\s+", form)
    if m is None:
        return False
    rest = form[m.end():]
    try:
        import jarvis_settings_registry as R
    except Exception:                       # noqa: BLE001 - the cap door stays as it was
        return False
    # Every "to"/"at" is a possible split: "the jobs at once limit to 6".
    for cut in re.finditer(r"\s+(?:to|at)\s+", rest):
        if R.find_number_setting_words(rest[:cut.start()]) is not None:
            return True
    return False


def _change_cap(form: str) -> Optional[dict]:
    if _names_a_limits_row(form):
        return None
    # "change the limit on this to 6" points at whatever the last answer was
    # about (2026-12-15); it does not name the monthly cloud cap.
    if re.search(r"\b(?:limit|cap|budget)\s+(?:on|of|for)\s+(?:this|that|it)\b", form):
        return None
    m = _CAP_CHANGE.fullmatch(form)
    amount = _dollars_value(m.group("amount")) if m is not None else None
    service = ""
    if m is None:
        m = _CAP_CHANGE_NAMED.fullmatch(form)
        if m is None:
            return None
        amount = _dollars_value(m.group("amount2"))
        service = m.groupdict().get("service") or ""
    if amount is None:
        return None
    pid = provider_for_words(service) if service else ""
    return {"kind": "cap", "dollars": amount, "provider": pid}


def _change_provider(form: str) -> Optional[dict]:
    m = _PROVIDER_CHANGE_NAMED.fullmatch(form)
    if m is None:
        return None
    name = (m.groupdict().get("name") or m.groupdict().get("name2") or "").strip()
    pid = provider_for_words(name)
    if pid:
        # A name this PC knows: the older provider door already answers this
        # sentence (and raises the same one card), so it keeps it.
        return None
    return {"kind": "provider", "provider": name, "unknown": True}


def prompt(normalized: str, raw: str = "") -> Optional[dict]:
    """The intent for one cloud-settings sentence, or None (the model's).

    `normalized` is `jarvis_quick.normalize_spoken_command`'s reading and
    `raw` the owner's own words; either may carry the shape, and the RAW one
    decides whether the sentence is a QUESTION (see `_is_question`).

    Deliberately narrow. A sentence must name the cloud provider/service, the
    escalation switch, the monthly cap or this month's spending, so every
    other sentence - a feature question, a settings change, "what is the
    cloud?" - keeps the path it had.
    """
    forms = _forms(normalized, raw)
    if not forms:
        return None
    for form in forms:
        if len(form) > 400:
            continue
        for shape, rx in _Q_QUESTION_SHAPES:
            if rx.fullmatch(form):
                return {"intent": ANSWER, "shape": shape}
    # Tool groups (the owner's pick "D", 2026-12-27): "ask the cloud about
    # that", and "turn on cloud help for email". "never use the cloud for code"
    # stays a row sentence.
    extra = _extra_sentence(raw or normalized, forms)
    if extra is not None:
        return extra
    offers = _change_offers(raw or normalized)
    if offers is not None:
        offers["intent"] = CHANGE
        return offers
    never = _change_never(raw or normalized)
    if never is not None:
        never["intent"] = CHANGE
        return never
    if _is_question(raw or normalized):
        return None
    for form in forms:
        if len(form) > 400:
            continue
        got = (_change_choice(form) or _change_escalation(form) or _change_cap(form)
               or _change_provider(form))
        if got is not None:
            got["intent"] = CHANGE
            return got
    return None
