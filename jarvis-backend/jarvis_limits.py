"""jarvis_limits.py - the limits and frequencies the owner can change.

    POST /api/limits/settings   {"key": "jobs_per_tick", "value": 8}

WHY ONE MODULE AND ONE ROUTE. An audit of all 117 features against the real
settings surface (2026-10-08) listed the frequencies and limits the owner could
see and change nowhere. Every one of them is the same shape - a number (or one
on/off) in the owner's own `jarvis-framework.toml`, read by a module that
already knows how to use it - so they share ONE table here and ONE route in
`jarvis_hud.py` (`limits-settings.patch`), rather than one route each. A new
patch costs this repository real work (its place in `apply-patches.ps1`, three
ordering invariants, the stand-in ratchet), so the next limit is a line in
`LIMITS` and nothing else.

WHAT THIS MODULE DOES NOT DO: it does not decide what a limit means, and it does
not change how any module uses its number. Every entry names the table and key
its owning module ALREADY reads, with the same default that module uses, so the
number written here is the number that module acts on. Where a module reads the
key itself (`jarvis_jobs.py`, `jarvis_watch.py`, `jarvis_undo.py`,
`jarvis_entities.py`), nothing in that module changes.

THE RULE, the same one every setting follows:

  * THE SAFE DIRECTION is applied at once, with no card;
  * THE DIRECTION THAT LOOSENS SOMETHING goes through ONE approval card first,
    and nothing is written until a person approves. WHICH direction that is is
    the entry's own `loosening`: "up" means a bigger number (or a bool turned
    ON) lets Atlas do more or keep more - keeping undo history longer, letting
    a model read the owner's saved facts; "down" means a SMALLER number lets
    MORE through, and the voice check's bar is the one entry of that shape (the
    owner's decision of 2026-10-08: a lower bar means more clips count as the
    owner's voice); "none" means neither direction loosens anything. Which way a
    request goes comes from the value against the number in force - never from
    anything the caller sends.

WHERE A ROW'S NUMBER LIVES. Most entries name a `[table].key` in the owner's
`jarvis-framework.toml` and this module moves that one line. ONE entry does not:
the voice check's bar lives in the owner's ENROLLED VOICE PRINT, which is
encrypted and which `jarvis_voice.py` alone reads and writes. That entry names a
`source` instead (`SOURCES`, below) and keeps no second copy of the number -
see `_VoiceBar`. This module never writes a print file itself, and it logs
nothing about a print; the one thing it takes from one is the bar.
"""
from __future__ import annotations

import os
import re
import stat
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:                                    # pragma: no cover
    fw = None

try:
    import jarvis_notify_prefs as NP
except Exception:                                    # pragma: no cover - shipped beside this file
    NP = None

#: The gate action a loosening going UP is asked under. ONE name for every such
#: limit: the card's own words (below) carry which limit and how far, and a name
#: per limit would mean a name per limit in the card-words table, on the "What
#: asks first" page and in the tier file - three places to keep in step for no
#: gain the owner can see. The value decides whether this loosening is going
#: that way, this name only says "this one is a raise".
RAISE_ACTION = "raise_a_limit"

#: The gate action the ONE loosening that goes DOWN is asked under. Its own name,
#: not `raise_a_limit`: a card that says "Atlas wants to let Atlas do more, for
#: longer, or more often" over a LOWER voice-check bar would describe the
#: opposite of what the owner is agreeing to. (The other direction on this entry
#: - making the bar stricter - asks nothing and has no action, exactly as
#: turning any other number down does.)
LOWER_ACTION = "lower_the_voice_check_bar"

#: What a loosening card says it lets through, when the entry names no line of
#: its own.
RAISE_MORE = "That lets Atlas do more."

ROUTE = "/api/limits/settings"

_SECTION_LINE = re.compile(r"^\s*\[(?P<name>[^\]]+)\]\s*$")
_SCALAR_LINE = re.compile(r"^(?P<indent>\s*)(?P<key>[A-Za-z_][A-Za-z0-9_]*)"
                          r"(?P<eq>\s*=\s*)(?P<value>[^#\r\n]*?)(?P<rest>\s*(?:#.*)?)$")


class SettingsFileError(Exception):
    """The owner's settings file could not be read or written, so nothing was
    changed. The message is shown to the owner as it is, in plain words."""


def _words(n) -> str:
    return f"{n:g}"


# ---------------------------------------------------------------------------
#   A time of day - the one kind that is neither a number nor a switch
# ---------------------------------------------------------------------------
#: The kind a time-of-day row carries. The two quiet-hours ends were the first
#: of these (the owner's decision of 2026-10-08, "the quiet hours' two times").
#: A time of day is NOT a number of minutes: rendering 22:00 as "1320" with no
#: explanation is worse than not offering the row at all, so the value on the
#: wire is the string the owner reads and types, "HH:MM", and the CHECK is
#: `jarvis_notify_prefs.check_time`'s - one home for one rule.
KIND_TIME = "time"


def _time_checked(value) -> str:
    """`value` as "HH:MM", through the module that owns the rule.

    This is deliberately NOT a second copy of the shape check. The value a
    quiet-hours row writes lives in `jarvis_notify_prefs.py`, so that module
    decides what a time is; this call is how the limits table asks."""
    if NP is None:
        raise SettingsFileError("The PC's Atlas does not have the notification "
                               "settings installed, so nothing was changed")
    try:
        return NP.check_time(value)
    except NP.PrefsError as exc:
        raise SettingsFileError(str(exc))


# ---------------------------------------------------------------------------
#   A line of words - the owner's own phrases (2026-12-13)
# ---------------------------------------------------------------------------
#: The kind a row of WORDS carries: one line of text the owner reads and edits
#: as it is, the first being the owner's own words that start Atlas Live
#: (`[live] start_words`, phrases separated by ";"). Like a clock time it is
#: never a number, and like a clock time the CHECK belongs to the module that
#: owns the value (`jarvis_live.check_start_words`), never a copy here. Neither
#: direction loosens anything, so a words row asks no card.
KIND_WORDS = "words"


def _words_checked(limit, value) -> str:
    """`value` as the owning module would store it, or a SettingsFileError."""
    if limit.key != LIVE_START_WORDS:
        raise SettingsFileError("That setting does not take words.")
    try:
        import jarvis_live as JL                           # noqa: PLC0415
    except Exception:
        raise SettingsFileError("The PC's Atlas does not have Atlas Live installed, "
                                "so nothing was changed")
    if not isinstance(value, str):
        raise SettingsFileError("Send the words as text.")
    try:
        return JL.check_start_words(value)
    except JL.StartWordsError as exc:
        raise SettingsFileError(str(exc))


#: The one words row so far.
LIVE_START_WORDS = "live_start_words"


# ---------------------------------------------------------------------------
#   The one value that lives outside the settings file
# ---------------------------------------------------------------------------
#: The voice check passes a clip when its similarity to the owner's enrolled
#: print is at least a bar, and that bar lives IN THE PRINT (`threshold`). The
#: print is encrypted and `jarvis_voice.py` is the only module that reads or
#: writes it, so this table keeps no second copy of the number in
#: jarvis-framework.toml: the row names this source instead of a `[table].key`.
VOICE_BAR_SOURCE = "voice"

#: What the row reads when no voice has been trained yet: the bar enrolment
#: would give one (jarvis_voice's own `threshold` default, 0.35), as a whole
#: percentage.
VOICE_BAR_DEFAULT = 35


def _percent_to_cosine(percent) -> float:
    """The whole percentage the owner reads, as the print's own bar.

    The stored number is a cosine similarity (0.35 by default) and is not a
    number the owner should have to read; the row is a whole percentage and
    these two functions are the only place the two meet."""
    return float(percent) / 100.0


def _cosine_to_percent(cosine) -> int:
    """The print's own bar as the whole percentage the owner reads."""
    return int(round(float(cosine) * 100))


class _VoiceBar:
    """The owner's voice-check bar, read and written through `jarvis_voice`.

    THE ONE HOME OF THE NUMBER. `read` asks `jarvis_voice.find_profile("")`,
    whose own first step is `load_profile` (the general print) - the same lookup
    `write` uses - so read and write can never disagree about which print holds
    the bar. `write` goes through `jarvis_voice.set_threshold`, the function the
    "someone else" check's own card already uses. Nothing here writes a print
    file, nothing here reads anything from a print but the bar, and nothing here
    logs anything about one.

    WHICH NUMBER ON THE PRINT (2026-10-09). A print can hold TWO bars:
    `threshold` (the small model's, the field it has always had) and
    `thresholds[<strong model>]`. Which one is the owner's real bar is not a
    choice this table gets to make: it is the one belonging to the model whose
    similarity actually decides, and `jarvis_voice.deciding_model` is the single
    rule for that - the same rule the "someone else" card writes through and the
    same field `raw_bar` reads when a clip is judged. Asking for it here is what
    stops the row showing one number while the check uses another: before this,
    the row read and wrote `threshold` while the card wrote
    `thresholds[<strong model>]` whenever the stronger model decided, so a print
    could hold both with only one of them in force.

    The floor is asked for the same model, for the same reason: a number below
    THAT model's own floor is refused here, before a card, instead of being
    refused afterwards by `set_threshold` - which is the one place a refusal is
    invisible to the owner, because it happens after they have already said yes.

    `read` returns jarvis_voice's own clamped value: `load_profile` holds every
    bar inside `MIN_THRESHOLD` (5%) .. 1.0 (100%), so a hand-edited print cannot
    show the owner a number the check itself would never use.
    """

    #: The name a `Limit.source` uses, the module the value belongs to, and the
    #: name that module carries in `_where.SHIPPED`. test_limits.py checks all
    #: three agree, so a source cannot point at a module this repository does
    #: not ship whole.
    name = VOICE_BAR_SOURCE
    module = "jarvis_voice"
    owner = "jarvis_voice.py"

    def _voice(self):
        try:
            import jarvis_voice
        except Exception:                    # pragma: no cover - no print, no bar
            return None
        return jarvis_voice

    def _live(self, v, prof):
        """(the name of the model whose similarity decides, the bar in force).

        The deciding model is asked of `jarvis_voice.deciding_model`, and it is
        asked with the name the PRINT recorded (`prof.embedder`) rather than with
        a freshly built embedder: the print's own name is the one that says
        whether the stronger model's bar is a second number on this print or the
        print's one bar, and building a model to answer that would load a file
        for a question that needs no audio.

        Falls back, on a `jarvis_voice` from before `deciding_model` existed, to
        exactly what this row did then: the print's own `threshold` and the
        model it was enrolled with. That keeps an installed backend older than
        this patch working, and is the ONLY case where the row and the check can
        still be looking at different fields - a print that has a stronger
        model's bar at all can only exist on a backend new enough to have both.
        """
        try:
            strong = v.strong_embedder(None)
        except Exception:                    # pragma: no cover - no stronger model
            strong = None
        try:
            dec, _which = v.deciding_model(prof, prof.embedder, strong, v.BAR_ROLE)
        except AttributeError:               # pragma: no cover - older jarvis_voice
            return prof.embedder, float(prof.threshold)
        # A name, whichever the deciding model came as: `deciding_model` answers
        # with the `emb` object it was given when the small model decides, and
        # `emb` here is a name, not a loaded model.
        model = dec if isinstance(dec, str) else dec.name
        try:
            # `own_bar`, not `raw_bar`: the row shows the number the owner SET.
            # `raw_bar` raises it to the model's measured floor, which is a
            # different number and would show a value nobody chose - and the
            # floor is enforced where it belongs, by the card's own check above
            # and by `set_threshold` behind it.
            return model, float(v.own_bar(prof, model, v.BAR_ROLE))
        except AttributeError:               # pragma: no cover - older jarvis_voice
            return model, float(prof.threshold)

    def read(self):
        """The bar in force, as a whole percentage."""
        v = self._voice()
        if v is None:
            return VOICE_BAR_DEFAULT
        try:
            prof, _label = v.find_profile("")
        except Exception:                    # pragma: no cover - unreadable print
            return VOICE_BAR_DEFAULT
        if prof is None:
            return VOICE_BAR_DEFAULT
        _model, bar = self._live(v, prof)
        return _cosine_to_percent(bar)

    def check(self, percent) -> None:
        """Refuse, in plain words and BEFORE any card is raised, a number the
        print itself would refuse.

        `set_threshold` enforces the model's own floor - "no bar below the
        model's own floor, not by enrolment and not by a card either" - so the
        floor is READ FROM jarvis_voice rather than restated here. Without this,
        the owner would answer a card for a change that then could not happen.
        """
        v = self._voice()
        if v is None:
            raise SettingsFileError("The voice check is not installed on this PC, "
                                    "so nothing was changed")
        prof, _label = v.find_profile("")
        if prof is None:
            raise SettingsFileError("No voice has been trained yet, so there is "
                                    "no bar to change")
        model, _bar = self._live(v, prof)
        lowest = _cosine_to_percent(v.floor_for(model, v.BALANCED))
        if float(percent) < lowest:
            raise SettingsFileError(f"The lowest this voice check allows is "
                                    f"{lowest}%, so nothing was changed")

    def write(self, percent) -> None:
        """Write the bar into the print, through `jarvis_voice.set_threshold`.

        The model is named explicitly, and it is the deciding one: `set_threshold`
        files a bar under `threshold` for the model the print was enrolled with
        and under `thresholds[model]` for any other. Without the name, a lowering
        the owner approved for the bar in force would be written to the OTHER
        field - the row would read back unchanged and the check would go on
        judging clips by the number the owner had just asked to change.

        jarvis_voice checks its own floor again here, so this is a second gate
        that fails closed rather than the only one."""
        v = self._voice()
        if v is None:
            raise SettingsFileError("The voice check is not installed on this PC, "
                                    "so nothing was changed")
        prof, _label = v.find_profile("")
        if prof is None:
            raise SettingsFileError("No voice has been trained yet, so there is "
                                    "no bar to change")
        model, _bar = self._live(v, prof)
        try:
            v.set_threshold(_percent_to_cosine(percent), model=model)
        except TypeError:                    # pragma: no cover - older jarvis_voice
            try:
                v.set_threshold(_percent_to_cosine(percent))
            except ValueError as exc:
                raise SettingsFileError(f"Your voice check would not take that "
                                        f"({exc}), so nothing was changed")
        except ValueError as exc:
            raise SettingsFileError(f"Your voice check would not take that "
                                    f"({exc}), so nothing was changed")


#: "Live speed" (the owner's pick 5A, 2026-12-14): one choice that sets the
#: Live rows below it at once. The number is the choice's id; 0 is "Custom" -
#: the rows hold something no choice sets, because the owner changed one of
#: them on its own, which he asked to stay possible.
LIVE_SPEED_SOURCE = "live_speed"
LIVE_SPEED_CUSTOM = 0
#: id -> (name, {row key: value}). The voice on a graphics card is NOT in any of
#: them: turning it on asks a card, and it is not timed on the owner's cards
#: yet, so it stays its own switch (and its own Auto).
LIVE_SPEEDS: dict = {
    1: ("Fastest", {"live_finish_wait": 900, "live_smaller_model": True,
                    "live_early_start": True}),
    2: ("Balanced", {"live_finish_wait": 1500, "live_smaller_model": False,
                     "live_early_start": True}),
    3: ("Best answers", {"live_finish_wait": 2500, "live_smaller_model": False,
                         "live_early_start": True}),
}


class _LiveSpeed:
    """The "Live speed" row's value, made from the rows it sets.

    Nothing is stored for this row itself: `read` looks at the three rows and
    names the choice they match (or Custom), and `write` changes those rows
    through `set_limit`, each the way its own Settings row would. So the
    choice can never disagree with the rows, and a row changed on its own
    simply makes this one read "Custom"."""

    name = LIVE_SPEED_SOURCE
    module = "jarvis_live"
    owner = "jarvis_live.py"

    def read(self) -> int:
        now = {key: value_of(find(key)) for key in LIVE_SPEEDS[2][1]}
        for sid, (_name, rows) in LIVE_SPEEDS.items():
            if all(now.get(k) == v for k, v in rows.items()):
                return sid
        return LIVE_SPEED_CUSTOM

    def check(self, value) -> None:
        if value not in LIVE_SPEEDS:
            raise SettingsFileError("Choose Fastest, Balanced or Best answers.")

    def write(self, value) -> None:
        self.check(value)
        for key, want in LIVE_SPEEDS[value][1].items():
            set_limit(key, want)


#: The non-toml homes a row may name, by the name the row uses. A source is the
#: ONLY thing that reads or writes that row's value, and a row naming one
#: carries no `[table].key` at all.
SOURCES: dict = {VOICE_BAR_SOURCE: _VoiceBar(), LIVE_SPEED_SOURCE: _LiveSpeed()}

#: Sources that exist once per saved website login, so they are made when asked
#: for ("signin_on:example.com"), not listed above.
_ACCOUNT_SOURCES = ("signin_on", "signin_stay")


class _Account:
    """One saved website login's switch (jarvis_web_tasks, "account by
    account"). Nothing is stored here: the login list is the one home."""

    def __init__(self, what: str, site: str):
        self.what, self.site = what, site

    def read(self) -> bool:
        import jarvis_web_tasks as WT
        row = next((r for r in WT.saved_sites() if r["site"] == self.site), None)
        if row is None:
            return False
        if self.what == "signin_stay":
            return bool(row["stay"])
        return not row["off"] and not row["failed_at"]

    def write(self, on: bool) -> None:
        import jarvis_web_tasks as WT
        if self.what == "signin_stay":
            done = WT.stay_site(self.site) if on else WT.unstay_site(self.site)
        else:
            done = WT.allow_site(self.site) if on else WT.stop_site(self.site)
        if not done:
            raise SettingsFileError("That website login is not saved any more, so "
                                    "nothing was changed.")


def _source(name: str):
    what, _, site = str(name).partition(":")
    return _Account(what, site) if what in _ACCOUNT_SOURCES else SOURCES[name]


# ---------------------------------------------------------------------------
#   The table
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Limit:
    key: str                     # the name the route, the screens and a voice
                                 # sentence use
    section: str                 # the table in jarvis-framework.toml - "" when
                                 # the value lives in a `source` instead
    name: str                    # the key inside it - "" for a source row
    title: str                   # the row's words, in the owner's language
    kind: str                    # "int" | "float" | "bool"
    default: object
    low: float = 0
    high: float = 0
    choices: tuple = ()          # when set, the value must be one of these
    #: How far one tap of the two apps' -/+ control moves a number, when that
    #: row has no `choices`. One whole number unless a row says otherwise; the
    #: first row that does is the Live idle window (2026-11-01), where one
    #: second a tap would make three minutes ninety taps away. It is a UI
    #: STEP and nothing else: the value written can be any whole number inside
    #: low..high (the spoken sentence sets 45 s happily), and the PC never
    #: refuses a value for being off the step.
    step: int = 1
    loosening: str = "none"      # which direction asks: "up" | "down" | "none"
    pc_only: bool = False        # may only be changed from this PC
    app: str = "both"            # "both" | "desktop" | "phone"
    unit: str = ""               # what one step of the number means
    note: str = ""               # the row's second line, plain words
    source: str = ""             # a non-toml home for the value (SOURCES), or ""
    action: str = ""             # the gate action a loosening is asked under
                                 # (RAISE_ACTION when empty)
    card_more: str = ""          # the card's last line: what the loosening lets
                                 # through (RAISE_MORE when empty)
    says: Optional[Callable[[object], str]] = None
    #: A switch whose key holds a WORD rather than true/false. `on_text` is
    #: what the file holds when the row is on, `off_text` when it is off; the
    #: row is still `kind="bool"` on the wire, so both apps draw it with the
    #: switch they already have and neither needs a line of client code. The
    #: first two of these are the standby hours' "drop to" row, whose key is
    #: `[power] schedule_mode` - a word the file already held and that nothing
    #: read until 2026-11-03.
    on_text: str = ""
    off_text: str = ""
    #: This row asks the owner EVERY time it changes, whichever direction, and
    #: whether or not the value is bigger. `loosening` asks "does this let
    #: Atlas do more?"; this asks "does this change the rules that put Atlas
    #: under on their own?", which `jarvis_power`'s own docstring says is a
    #: config change and waits. A window's times and its switch are exactly
    #: that, in either direction - moving quiet hours from 23:00 to 03:00 does
    #: not loosen anything, and it still decides when a graphics card is freed.
    #: False on every row written before 2026-11-03, so nothing already there
    #: changed its behaviour.
    always_asks: bool = False
    #: Run once after this row's value has really been written (2026-12-12).
    #: For a setting whose module builds something ONCE and keeps it - the
    #: voice engine is built on the first spoken answer and kept - so the new
    #: value takes effect on the next use instead of after a restart. None on
    #: every older row. A failure here never undoes the write: the value is in
    #: the file and is read at the latest when Atlas restarts.
    after: Optional[Callable[[], None]] = None
    #: When set, the ONE value whose choosing is the loosening, whatever
    #: direction the change comes from (2026-12-19, the model-pick mode:
    #: only "pick by itself" lets Atlas do more; the other choices only ask
    #: or stay quiet). None on every other row.
    loosens_at: object = None

    #: A NAME for each of `choices`, in the same order (2026-12-14, the owner's
    #: "Quick, Balanced and Patient" and "Fastest, Balanced, Best answers").
    #: Sent to both apps as the view's additive `labels`; an app that does not
    #: know the field draws the numbers, as it always has. Empty on every older
    #: row.
    labels: tuple = ()

    @property
    def loosen_up(self) -> bool:
        """Kept for the wire: the view's own `loosen_up` says "a BIGGER value is
        the loosening", which is true of every row but the voice bar."""
        return self.loosening == "up"

    @property
    def asked_action(self) -> str:
        return self.action or RAISE_ACTION

    def words(self, value) -> str:
        if self.says is not None:
            return self.says(value)
        if self.kind == "bool":
            return self.title if value else f"no: {self.title}"
        if self.kind == KIND_TIME:
            # A clock time reads as itself. It is never turned into a number of
            # minutes: "1320" with no explanation is worse than no row at all.
            return f"{value}"
        if self.kind == KIND_WORDS:
            return f"{value}" if str(value or "").strip() else "none yet"
        return f"{_words(value)}{(' ' + self.unit) if self.unit else ''}"


def _drop_sign_ins() -> None:
    """Website logins switched: open task tabs drop their cookies, so "off"
    means off at once (jarvis_web_tasks, staying signed in)."""
    import jarvis_web_tasks as WT
    WT.drop_open_sign_ins()


def _ttl_says(v) -> str:
    return {1: "keep undo for an hour",
            24: "keep undo for a day",
            168: "keep undo for a week"}.get(int(v), f"keep undo for {int(v)} hours")


def _pick_pin_says(v) -> str:
    """Auto-pick's pin in the owner's words (jarvis_model_pick, 2026-12-13).
    The sizes are the presets' own models now, so they follow a model change."""
    import jarvis_model_pick as MP
    return MP.pin_words(v)


def _pick_mode_says(v) -> str:
    """The model-pick mode in the owner's words (jarvis_model_pick, 2026-12-19)."""
    import jarvis_model_pick as MP
    return MP.mode_words(v)


def _pick_every_says(v) -> str:
    """Auto-pick's "switch every time" mode in the owner's words."""
    import jarvis_model_pick as MP
    return (f"back to {MP.quick_name()} on every quick request" if v
            else f"back to {MP.quick_name()} after the return time")


def _pick_move_up_says(v) -> str:
    """What moves auto-pick up to the big model, in the owner's words."""
    import jarvis_model_pick as MP
    return MP.move_up_words(v)


def _pick_idle_says(v) -> str:
    """When auto-pick goes back to the quick model, in the owner's words."""
    import jarvis_model_pick as MP
    return MP.idle_words(v)


def _wait_says(v) -> str:
    """The approval window in the owner's words. The stored value is SECONDS
    (`[autonomy].approval_timeout_seconds`, which jarvis_gate reads), because
    that is the key every module already reads; only the words here are in
    minutes, and no number of minutes is ever shown raw."""
    mins = int(v) // 60
    return {5: "wait 5 minutes", 15: "wait 15 minutes",
            30: "wait half an hour", 60: "wait up to an hour"}.get(
                mins, f"wait {mins} minutes")


def _nudges_says(v) -> str:
    """How many suggestions Atlas may make on its own in a day, in words."""
    return {0: "no suggestions of its own", 1: "at most one suggestion a day",
            3: "a few suggestions a day (up to 3)"}.get(
                int(v), f"up to {int(v)} suggestions a day")


def _finish_pause_says(v) -> str:
    """How long Live waits for the owner to finish, in seconds as people say
    them ("1.5 seconds", never "1500"). Stored as MILLISECONDS because that is
    the key `jarvis_live.live_limits()` already reads (`[live].max_pause_ms`)."""
    secs = int(v) / 1000.0
    text = f"{secs:.2f}".rstrip("0").rstrip(".")
    return f"{text} second{'' if text == '1' else 's'}"


def _voice_card_says(v) -> str:
    return ("make the voice on a graphics card" if v
            else "make the voice on the processor")


def _reload_voice() -> None:
    """The voice engine is built once and kept (jarvis_speech._tts_engine), so
    a change of where it runs is only seen once that cache is dropped. Only the
    voice is dropped - not speech-to-text, which would make the next question
    pay a cold load for nothing."""
    try:
        import jarvis_speech
        jarvis_speech.reload_tts()
    except Exception:
        pass


def _finish_wait_says(v) -> str:
    """Quick / Balanced / Patient, with the length; any other length is the
    precise row's own words (it was set there, or by asking)."""
    name = {900: "Quick", 1500: "Balanced", 2500: "Patient"}.get(int(v))
    return f"{name} ({_finish_pause_says(v)})" if name else f"Custom ({_finish_pause_says(v)})"


def _bedtime_says(v) -> str:
    """The bedtime work choice in the owner's words (jarvis_bedtime)."""
    return {1: "Safe prep", 2: "Prep plus code", 3: "Just a list"}.get(int(v), "Safe prep")


def _live_speed_says(v) -> str:
    row = LIVE_SPEEDS.get(int(v))
    return row[0] if row else "Custom (you changed one of its settings on its own)"


def _voice_auto_says(v) -> str:
    return ("let Atlas use the graphics card for its voice when it was timed faster" if v
            else "do not pick the graphics card for the voice by itself")


def _live_idle_says(v) -> str:
    """The Live idle window in the owner's words: a length of time, never a bare
    number of seconds ("90" reads as a counter, "1 minute and 30 seconds" reads
    as a wait). The value stored is SECONDS, because that is the key
    `jarvis_live.py` already reads (`[live].quiet_s`)."""
    secs = int(v)
    mins, rest = divmod(secs, 60)
    if not mins:
        return f"{secs} second" if secs == 1 else f"{secs} seconds"
    minute = "minute" if mins == 1 else "minutes"
    if not rest:
        return f"{mins} {minute}"
    seconds = "second" if rest == 1 else "seconds"
    return f"{mins} {minute} and {rest} {seconds}"






# ---------------------------------------------------------------------------
#   This PC's own notifications - the eight the phone may change too
# ---------------------------------------------------------------------------
# THE OWNER'S DECISION, 2026-10-08: the PC's notification choices - which of
# this PC's own toasts fire (alarms, reminders, the morning briefing, the
# "Solve it here" hand-off) and the quiet hours around them - MUST be
# changeable from the phone too, and the phone must say plainly that these are
# for the PC, not for the phone's own notifications (those are a different
# feature entirely: `/api/notifications/phone`).
#
# They ride THIS table, and this module is the whole reason they can. Before
# it, the four switches and the quiet-hours window lived ONLY in the desktop
# app's own `localStorage` (`notifications-prefs.js`) and were pushed to Rust
# (`jarvis-desktop/src-tauri/src/notifications.rs`), which is what raises a
# toast. There was no route and no `jarvis-framework.toml` key for any of the
# seven - a phone cannot reach another app's `localStorage`, so there was
# nothing for a phone control to read or write.
#
# Now `jarvis_notify_prefs.py` owns `[notifications]` in the owner's own
# settings file, and these rows are how both apps change it. Riding the table
# means NO new patch, NO new route and no new ordering invariant - a row here
# costs a line, while a new patch costs its place in `apply-patches.ps1`,
# three ordering allow-lists and the stand-in ratchet.
#
# `loosening="none"` on ALL EIGHT, deliberately and for a reason the owner
# needs: a limit's card exists to say "this lets Atlas do more", and NOTHING
# here does. A bigger `quiet_end`, a switch turned on or the quiet window
# moved to the middle of the day changes only when this PC shows its owner a
# toast. Putting a "Atlas wants to do more" card over "show me the briefing"
# would be a lie, and - much worse - the ONE thing these rows must never do is
# stop an alarm from ringing because a card about it was not answered in time.
# Turning the alarms row off is still the owner's own choice, made on either
# app, and it takes effect at once, exactly as it does on the desktop today.
#
# `app="both"` on all eight, `pc_only=False` on all eight. All six switch
# titles carry "(on your PC)" in the owner's own language, because the phone
# draws these rows in its own Settings screen next to its OWN notification
# settings (`settings.phone-notify`) and the two must never be confused for
# each other. The two times say it too.
#
# `kind="bool"` needs NO client change: the desktop's `limits.js`/`limits-settings.js`
# and the phone's plate draw any row whose kind they can draw, so a bool row
# appears on both screens the moment it is in this table. The two times are the
# new `kind="time"`, drawn as a real clock picker in both apps.

#: The limits key of the quiet-hours switch, so each app can find the row that
#: decides whether the two times below it matter. The prefix is the same one
#: `jarvis_notify_prefs.SWITCHES` uses, with `notif_` in front.
NOTIFY_QUIET_ON = "notif_quiet_enabled"

#: What each of the owner's notification values writes, and what the row says.
#: The keys are `jarvis_notify_prefs.KEYS`; the titles are the owner's words.
_NOTIFY_ROWS: tuple = (
    ("alarms", "bool", "Speak up when an alarm rings (on your PC)",
     "An alarm, and an urgent \"tell me when\" alert, ring until you dismiss "
     "them and break through Windows Focus Assist. This is the PC's alarm, not "
     "your phone's."),
    ("reminders", "bool", "Chime when a reminder is due (on your PC)",
     "Timers, reminders and to-do items chime once when they are due, on the "
     "PC, and offer Snooze."),
    ("briefing", "bool", "Say when the morning briefing is ready (on your PC)",
     "Tells you on the PC when your morning briefing is ready to read in the "
     "Brain. The briefing itself is not sent to your phone."),
    ("handoff", "bool", "Say when a website needs you (on your PC)",
     "Tells you on the PC when a website or support chat has paused at a "
     "captcha or sign-in page and is waiting for you to solve it there."),
    # Wave B, "Personalize Atlas" (2026-11-03). The reminder that the quiz is
    # still unfinished - the one `[notifications]` value that is about this
    # PC's own state rather than something Atlas did. `Kind::Setup` in
    # notifications.rs, quiet-hours gated, ON when nothing is stored.
    ("setup", "bool", "Say when Personalize Atlas is unfinished (on your PC)",
     "Reminds you once at launch, on the PC, that the Personalize Atlas quiz "
     "is still unfinished. Quiet hours hold it, and it stops for good once the "
     "quiz is finished."),
    ("quiet_enabled", "bool", "Be quiet during quiet hours (on your PC)",
     "Silences the PC's non-urgent notifications during the hours below, and "
     "your paired phone follows the same hours. It never silences an alarm, an "
     "urgent alert or a decision waiting for you."),
    ("quiet_start", KIND_TIME, "Quiet hours start (on your PC)",
     "The hour the PC's quiet window begins, on the PC's own clock."),
    ("quiet_end", KIND_TIME, "Quiet hours end (on your PC)",
     "The hour the PC's quiet window ends, on the PC's own clock."),
)


def _notify_default(pref_key: str):
    """The default the module that owns the value uses, or a safe stand-in when
    that module has not reached this backend. Read from `jarvis_notify_prefs`
    rather than typed twice, so the table and the settings file cannot drift."""
    if NP is not None:
        return NP.DEFAULTS[pref_key]
    return "22:00" if pref_key == "quiet_start" else (
        "07:00" if pref_key == "quiet_end" else pref_key != "quiet_enabled")


def _notify_rows() -> tuple:
    out = []
    for pref_key, kind, title, note in _NOTIFY_ROWS:
        out.append(Limit(
            key=f"notif_{pref_key}", section=NP.SECTION if NP is not None else "notifications",
            name=pref_key, title=title, kind=kind,
            default=_notify_default(pref_key),
            loosening="none", app="both",
            note=note,
        ))
    return tuple(out)


# ---------------------------------------------------------------------------
#   The standby hours - GPUs freed in a window the owner sets
# ---------------------------------------------------------------------------
# THE OWNER'S REQUEST, 2026-11-03, in his own words: "jarvis should have the
# ability to offload the gpus during standby hours: can i set standby hours for
# you?" Asked which behaviour he wanted, he chose "Unload the GPUs in my hours":
# the hours he sets free the graphics cards, and the next question wakes the
# model (a few seconds slower).
#
# THE KEYS ARE ALREADY IN HIS FILE, AND WERE READ BY NOTHING. `[power]` has
# carried `schedule_enabled`, `quiet_start`, `quiet_end`, `schedule_mode` and
# `idle_mode` since before this change, with the comment "what quiet hours drop
# TO". `jarvis_power.current()` hard-coded "quiet" and `schedule_mode` was
# marked "# not read" in the file itself. These four rows are the front end for
# the keys `jarvis_power` now honours, which is why no new key is invented here
# and no second copy of any value is kept: the number this row writes is the
# number `jarvis_power` acts on.
#
# WHY TWO WAYS TO DO THIS AND NOT ONE. A window on the one scheduler already
# exists (jarvis_standby_schedule.py, kind "standby") and is untouched. It is
# the job-shaped way: a row in Coming up, set up by asking for it, deleted to
# stop it. This is the settings-shaped way, which is what the owner asked for
# ("can I set standby hours for you"): four rows on the screen both apps already
# draw, no job to create, and it reads as a setting rather than a reminder.
# Both end in the same place - `jarvis_power_switch.set_mode("standby")`, the
# one function in this repository that unloads a model - so there is one unload
# path, not two.
#
# WHY THESE ASK, WHEN THE NOTIFICATION ROWS ABOVE DO NOT. `jarvis_power`'s own
# docstring draws the line: changing the MODE is free, changing the RULES that
# put Atlas under on its own is a config change and waits. A window that
# decides when a graphics card is freed is a rule, and it is the owner's RULES
# he is setting, so all four rows carry `always_asks` and go to the
# `change_own_config` card (tier "ask") - in both directions and for a time as
# well as a switch. `card_more` says what the card is really about, because the
# default line ("That lets Atlas do more") would be the opposite of the truth:
# this lets Atlas do LESS, and that is the point.
_CARD_MORE_HOURS = ("That is when Atlas stops answering from the graphics card, "
                    "so the next question after the window is slower while the model "
                    "loads again.")

#: The four rows. Appended to LIMITS below, so both apps draw them from the one
#: table (the desktop's limits card and the phone's plate draw any "bool" and
#: any "time" row the table sends, so neither app needs a line of client code).
_STANDBY_ROWS: tuple = (
    # `[power].schedule_enabled` - the switch. OFF is the shipped value and
    # means today's behaviour exactly: the window is not looked at at all.
    Limit("standby_hours_on", "power", "schedule_enabled",
          "Keep Atlas quiet during my hours",
          "bool", False, app="both", always_asks=True,
          action="change_own_config",
          note="Off by default. While it is off, the hours below decide nothing.",
          card_more=_CARD_MORE_HOURS),
    # `[power].schedule_mode` - what the window drops TO. A word in the file
    # ("standby"/"quiet"), drawn as the one switch both apps already have.
    # OFF (quiet) is the shipped value; ON is what frees the graphics cards.
    Limit("standby_hours_unload", "power", "schedule_mode",
          "Unload the graphics cards during my hours",
          "bool", False, app="both", always_asks=True,
          action="change_own_config",
          on_text="standby", off_text="quiet",
          note="On: every model is unloaded when the hours begin, and the next "
               "question loads it again (a few seconds slower). Off: Atlas is "
               "only quiet, and the models stay on the cards.",
          card_more=_CARD_MORE_HOURS),
    # `[power].quiet_start` / `quiet_end` - the same two keys the window has
    # always used. A window may cross midnight (23:00 to 07:00 is the normal
    # case), and `jarvis_power.in_quiet_hours` is what handles that.
    Limit("standby_hours_start", "power", "quiet_start",
          "My hours start",
          KIND_TIME, "23:00", app="both", always_asks=True,
          action="change_own_config",
          note="On this PC's own clock. The window may cross midnight.",
          card_more=_CARD_MORE_HOURS),
    Limit("standby_hours_end", "power", "quiet_end",
          "My hours end",
          KIND_TIME, "07:00", app="both", always_asks=True,
          action="change_own_config",
          note="The hour Atlas stops being quiet - and, if the graphics cards "
               "were unloaded for these hours, loads the chat model again.",
          card_more=_CARD_MORE_HOURS),
)


LIMITS: tuple = (
    # `[undo].ttl_hours` - how long an Undo stays possible. LONGER keeps more
    # of the owner's own files recoverable on disk, so UP is the direction
    # that asks (jarvis_undo.py reads this key already).
    Limit("undo_window", "undo", "ttl_hours", "How long you can undo",
          "int", 24, low=1, high=720, choices=(1, 24, 168), loosening="up",
          app="both", unit="hours",
          note="A longer window keeps older copies of your files on this PC.",
          says=_ttl_says),
    # `[autonomy].approval_timeout_seconds` - how long an approval card waits
    # before it times out and is refused (the owner's decision, 2026-10-13:
    # "boost the cards to 15 minutes with this time limit changeable in the
    # settings"). 15 minutes is the shipped default; this row is how he changes
    # it, on either app, and the value lives in the owner's settings file, so it
    # survives a restart - which is also the key jarvis_gate actually reads, so
    # the control and the behaviour cannot drift apart.
    #
    # A LONGER wait keeps a card actionable for longer, so UP is the direction
    # that asks (the same shape as `undo_window` above); turning it DOWN is a
    # tightening and takes effect at once, with no card. Waiting approves
    # nothing: when the window runs out the card is refused, not allowed.
    #
    # Bounded on purpose: 5 minutes to 1 hour, in four steps. There is no zero
    # (a card that cannot be answered) and no unbounded or "forever" value -
    # the owner rejected forever, and a card that never expires holds a thread
    # and can approve something long after it was meant.
    Limit("approval_wait", "autonomy", "approval_timeout_seconds",
          "How long an approval card waits", "int", 900,
          low=300, high=3600, choices=(300, 900, 1800, 3600), loosening="up",
          app="both", unit="seconds",
          note="How long you have to answer a card before it times out and is "
               "refused. A longer wait gives you more time; it never approves "
               "anything by itself.",
          says=_wait_says),
    # `[live].quiet_s` - HOW LONG JARVIS LIVE KEEPS LISTENING BEFORE IT TURNS
    # ITSELF OFF (the owner's ask, 2026-11-01: "also id likee to he able to tell
    # jarvis to change the setting that turns off jarvos live by extending how
    # long ot takestoo turn off when it doesntt hear anything").
    #
    # THE KEY IS ONE THE ENGINE ALREADY READS. `jarvis_live.py` has always ended
    # an idle session after its own `QUIET_S` (90 seconds); this row is that
    # number, moved into the owner's settings file so the engine, the PC's
    # Settings card and the phone's Limits plate all read the same value -
    # `jarvis_live.quiet_seconds()` reads this exact key. 90 seconds is the
    # default, so a PC that never touches this row behaves exactly as it did
    # before the row existed.
    #
    # WHY 30 SECONDS TO 10 MINUTES, AND WHY THE WHOLE RANGE IS CARDLESS:
    #   * BELOW 30 s Live would end in the pause between two thoughts - the
    #     spoken-VAD floor alone is a couple of seconds of speech plus checking,
    #     so a shorter window would cut the owner off mid-sentence.
    #   * ABOVE 10 minutes an open microphone has been forgotten, which is the
    #     very risk `QUIET_S` exists to bound (jarvis_live.py says so in its own
    #     words), and the whole design note calls 90 s "short enough that an open
    #     microphone is not forgotten".
    #   * NEITHER DIRECTION LOOSENS ANYTHING, so no card: Live must ALREADY be
    #     running - the owner started it, and the microphone was already open -
    #     and this number only decides when an idle session ends. It opens no
    #     door, reads and sends nothing, stores nothing, and cannot start Live.
    #     The same session's own time limit already extends at once and without
    #     a card ("give me twenty more minutes", jarvis_live.extend), so asking
    #     a card to keep listening longer would be stricter than the control
    #     beside it. This is the shape the owner's "One moment." switch took the
    #     same day: the value is real, the change is instant, and the sentence
    #     says what changed.
    #
    # `step=30`: one tap of the two apps' -/+ moves half a minute, because one
    # second a tap would put three minutes ninety taps away from the default.
    # The SPOKEN sentence is not limited to the step ("wait forty five seconds"
    # is set exactly), and the range check is the plain 30..600 every row gets.
    Limit("live_idle_seconds", "live", "quiet_s",
          "How long Atlas Live waits before it turns off",
          "int", 90, low=30, high=600, step=30,
          app="both", unit="seconds",
          note="How long Live keeps listening after it last hears you before it "
               "turns itself off. From 30 seconds to 10 minutes; it never "
               "starts Live and never opens the microphone.",
          says=_live_idle_says),
    # Atlas Live's "hold on" and failure line (2026-12-10). All four are the
    # keys `jarvis_live.py` already reads from `[live]`; the two switches are OFF
    # by default and, like `live_idle_seconds`, loosen nothing: Live must already
    # be running, and none of them opens a microphone, reads or sends anything.
    # The shorter tool list (#2053, 2026-12-13): a question that matches no
    # tool hint gets a small list (jarvis_agent.small_fallback) instead of every
    # allowed tool. Mark: "make sure I can adjust everything properly in
    # settings or in chat or atlas live". `loosening="none"`: the gate reads the
    # allowed list either way, so showing more tools lets nothing new through.
    Limit("tools_full_list_fallback", "tools", "full_list_fallback",
          "Show Atlas every tool when it can't tell which one you need", "bool", False,
          app="both",
          note="Off by default: a question that matches no tool gets a short list, "
               "which answers faster. On sends every allowed tool, which is slower "
               "but finds an unusual tool more often."),
    # Steadier tool picking and the "switched-off tool might have helped" line
    # (the owner, 2026-12-27). Neither lets anything new through, so neither
    # direction asks.
    Limit("steady_tool_picking", "tools", "steady_picking",
          "Steadier tool picking", "bool", True, app="both",
          note="On by default: while Atlas is choosing a tool it answers less "
               "randomly, so it picks the right one more often. Off uses your "
               "usual creativity setting everywhere."),
    Limit("say_missed_tool", "tools", "say_missed_tool",
          "Say when a switched-off tool might have helped", "bool", True,
          app="both",
          note="On by default: one short line, at most once a day for each "
               "tool. Nothing is turned on for you."),
    # "Search, then book" (jarvis_web_tasks.py, 2026-12-20): a browser plan that
    # ends in the click that sends a form may follow a web search or a web page
    # in the same request - never a mail, a file, a note or memory - and only on a site
    # the owner or the search named. The form still waits on its own Submit
    # card. Turning it ON is a loosening and asks one card; OFF is at once.
    Limit("web_book_after_search", "web_tasks", "book_after_search",
          "Fill in a form after a web search", "bool", False,
          loosening="up", app="both",
          note="Off by default. On lets one request like \"find the school and book "
               "me in\" search the web and then fill in the form. Only after a web "
               "search or a web page, never after a mail, a file, a note or your "
               "saved memories, and only on a site you or the search named. The form still waits for your yes "
               "on its own card.",
          card_more="Atlas could then fill in a form on a website it found with a web "
                    "search. The form itself still waits for your yes."),
    # Logins for named websites (jarvis_web_tasks.py part 2, 2026-12-20): a
    # browser plan may type a login the owner saved for that exact website, from
    # this PC's keyring, after a first-use card per site. Turning it ON is a
    # loosening and asks one card; OFF is at once and stops every saved login.
    Limit("web_site_logins", "web_tasks", "site_logins",
          "Logins for websites", "bool", False,
          loosening="up", app="both",
          note="Off by default. On lets Atlas sign in to a website you saved a login "
               "for, typing it only on that website. The login is typed on your PC, "
               "kept in Windows Credential Manager and never shown to the model. Atlas "
               "asks once before it first uses each one. Say \"what website logins have "
               "you saved\" to see them.",
          card_more="Atlas could then type a login you saved, on that website only. It "
                    "asks you once more before it first uses each one.",
          after=_drop_sign_ins),
    # Tools that turn on by themselves for the task (jarvis_web_tasks.py part 3,
    # 2026-12-20): a low-risk tool the owner's own words need is on for that
    # request only; a tool that touches privacy asks the Tools page's own card.
    # The PC's half of App control (jarvis_app_control.py; the owner's pick
    # "Build all", 2026-12-30). ON is a loosening and asks one card, under
    # change_own_config so it can never be set to run without asking; OFF is
    # at once. It opens the door only: every tap or typing still has its own
    # card, and the phone has its own switch and app list.
    Limit("app_control", "app_control", "enabled",
          "Let Atlas work in apps on my phone (App control)", "bool", False,
          loosening="up", app="both",
          action="change_own_config",
          note="Off by default. It is this PC's switch for App control. On: Atlas may ask "
               "to tap or type in apps you allowed on your phone, one card for each step. "
               "The phone also needs its own App control switch, the app on its list and "
               "Android's Accessibility switch. Banking, payment and password apps are "
               "always refused.",
          card_more="Atlas could then ask to tap or type in the apps you allowed on your "
                    "phone, with one card for each step. Reading or scrolling a screen with "
                    "\"ask me every time\" chosen would work too. Banking, payment and "
                    "password apps stay refused."),
    # Turning it ON is a loosening and asks one card; OFF is at once.
    Limit("web_auto_tools", "web_tasks", "auto_tools",
          "Switch on read-only tools without asking me", "bool", False,
          loosening="up", app="both",
          note="Off by default: when a request needs a switched-off tool, Atlas asks you "
               "first with a card, and a yes keeps that tool on. On: searching or reading "
               "the web and the calculator switch on by themselves for that one request. "
               "Anything that reads or changes your things (websites with your sign-ins, "
               "mail, calendar, files, home, phone, messages, money) always asks.",
          card_more="Atlas could then switch on the web and the calculator for one request "
                    "by itself. Everything else still asks you first."),
    # Watching a website job (jarvis_web_tasks.py part 4, 2026-12-20): a picture
    # of the visible browser tab after every step, for the owner's own two apps,
    # held in memory only. ON asks one card - a page can show the owner's own
    # details - and OFF is at once.
    Limit("web_live_view", "web_tasks", "live_view",
          "Let me watch website jobs", "bool", False,
          loosening="up", app="both",
          note="Off by default. On, while Atlas works on a website, both apps can show a "
               "picture of that browser tab after every step - open it to watch, or ignore "
               "it. The picture goes only to your own phone and PC, is never shown to the "
               "model or saved, and is gone when the job ends.",
          card_more="Your phone and PC could then show pictures of the website Atlas is "
                    "working on, which may show your own details."),
    # Website jobs in the background (2026-12-20): the visible browser starts
    # minimized. Only makes Atlas show less, so it asks nothing either way.
    Limit("web_background", "web_tasks", "background",
          "Run website jobs in the background", "bool", False,
          app="both",
          note="Off by default. On, the browser Atlas works in starts minimized, so a job "
               "does not take over your PC's screen. Watch it in the live view, or open "
               "the window from the taskbar. Applies the next time the browser starts."),
    # The sentence on the two cards that switch a saved login on
    # (jarvis_web_tasks.py, the owner's ask of 2026-12-26): some sites forbid
    # automated sign-in. ON unless turned off. Hiding a warning is the
    # loosening, so OFF asks one card and ON is at once.
    Limit("web_sign_in_warning", "web_tasks", "sign_in_warning",
          "Warn me that some sites forbid automated sign-in", "bool", True,
          loosening="down", app="both",
          note="On by default. The warning shows when you save a website login and "
               "before Atlas first uses it. Turning it off hides that sentence only; "
               "Atlas still asks before it uses a login.",
          card_more="Atlas would stop warning you that a site may forbid automated "
                    "sign-in and lock your account."),
    # Paying with a card the website saved (jarvis_web_tasks.py part 5, the
    # owner's pick of 2026-12-20): at a payment page, the PAY card shows the
    # total and Atlas clicks Pay only after a yes. Off, the page is handed back
    # unpaid. ON is a loosening and asks one card; OFF is at once.
    Limit("web_pay_saved_card", "web_tasks", "pay_saved_card",
          "Pay with a card the website saved", "bool", False,
          loosening="up", app="both",
          note="Off by default: at a payment page Atlas stops and leaves the page open "
               "for you to pay. On, Atlas shows you a card with the total and pays only "
               "after your yes, with a card the website already saved. Atlas never sees "
               "or types a card number.",
          card_more="Atlas could then pay on a website, with a card that site saved, "
                    "after a card showing you the total each time."),
    Limit("live_hold_words", "live", "hold_words",
          "Let me say \"hold on\" to pause Live's quiet timer", "bool", False,
          app="both", on_text="on", off_text="off",
          note="Off by default. When on, saying \"hold on\" or \"give me a minute\" "
               "keeps Live listening a little longer while you think."),
    Limit("live_hold_seconds", "live", "hold_s",
          "How long a plain \"hold on\" waits",
          "int", 120, low=30, high=300, step=30, app="both", unit="seconds",
          note="Only used when \"hold on\" is on. From 30 seconds to 5 minutes; "
               "\"give me five minutes\" still sets its own time."),
    Limit("live_think_hold_seconds", "live", "think_hold_s",
          "Keep Live open while Atlas is thinking",
          "int", 0, low=0, high=300, step=30, app="both", unit="seconds",
          note="0 means off (the default). Otherwise Live's quiet timer waits up to "
               "this long after you ask something. Never longer than 5 minutes."),
    Limit("live_say_failures", "live", "say_failures",
          "Say it out loud when Live cannot answer", "bool", False,
          app="both", on_text="on", off_text="off",
          note="Off by default. When on, Live says a short fixed sentence if it "
               "could not get an answer, instead of staying silent."),
    # A PLAIN "HEY ATLAS" STARTS LIVE (the owner's choice of 2026-12-13, with a
    # way back "in settings and through chat"). `[live].wake_alone_starts` is the
    # key `jarvis_live.wake_alone_starts()` reads. ON by default; OFF is the
    # older behaviour (a plain "Hey Atlas" listens for one sentence and goes
    # back to waiting). Neither direction loosens anything, so no card: it only
    # changes which words start Live. Live still starts only from a clip that
    # passed the owner check and was long enough for a full check - the same
    # bar "Hey Atlas, let's talk" already has - and the hands-free Live setting
    # (button start only) still refuses it.
    Limit("live_wake_alone_starts", "live", "wake_alone_starts",
          "A plain \"Hey Atlas\" starts Atlas Live", "bool", True,
          app="both", on_text="on", off_text="off",
          note="On by default. When off, a plain \"Hey Atlas\" listens for one "
               "sentence instead, and \"Hey Atlas, let's talk\" still starts "
               "Live."),
    # THE OWNER'S OWN WORDS THAT START LIVE (2026-12-13, the owner's "the
    # ability to change it to other terms in settings and through chat"). A
    # line of phrases separated by ";", said after "Hey Atlas" (or in the
    # window after it, or with the talk button) - each one starts Live exactly
    # as "let's talk" does, after the same owner check. The built-in phrases
    # always work too. No card either way: a phrase only adds a sentence that
    # starts Live on the owner's own checked voice; it lets nothing else in.
    Limit(LIVE_START_WORDS, "live", "start_words",
          "Your own words that start Atlas Live", KIND_WORDS, "",
          app="both",
          note="Say them after \"Hey Atlas\". Separate phrases with ; - for "
               "example: let's chat; we need to talk. \"Let's talk\" always "
               "works too. Up to 10 phrases, 2 to 8 words each."),
    # HOW LONG LIVE WAITS FOR YOU TO FINISH TALKING (2026-12-12, the owner's
    # "everything adjustable in settings"). `[live].max_pause_ms` was already
    # read by `jarvis_live.live_limits()` (500..4000, 1500 by default) and sent
    # to both apps in Live's status as `limits.max_pause_ms`, but no screen
    # could change it and both apps used their own fixed 1.5 s. Now both apps
    # read the number from that status. It only matters when Smart Turn is on:
    # a pause in a sentence Smart Turn calls unfinished is kept up to this
    # long. Shorter answers sooner and may cut you off mid-thought; longer
    # waits. Neither direction loosens anything - Live must already be running.
    # A DROPPED FILE SEND CARRIES ON (2026-12-26, the owner's "build all of it,
    # decide defaults later"): `[upload] resume`, read by jarvis_upload at each
    # `begin`. OFF by default. Neither direction loosens anything: it only lets
    # the phone continue the SAME file (name, size, folder and SHA-256) that
    # was already approved, within the upload's own 30 minutes - so no card.
    Limit("upload_resume", "upload", "resume",
          "Carry on a dropped file send from your phone", "bool", False,
          app="both",
          note="Off by default. When on, a file send that loses its connection "
               "continues where it stopped instead of starting again. The PC "
               "keeps the part it has for 30 minutes."),
    # SCREENSHOT SEARCH (2026-12-26): jarvis_screenshot_words reads it each time.
    # OFF by default; turning it ON asks one card (Atlas then reads the words in
    # the owner's screenshots in the background and keeps them), OFF is at once.
    Limit("screenshot_search", "screenshot_search", "enabled",
          "Search the words in my screenshots", "bool", False,
          loosening="up", app="both",
          card_more="That lets Atlas read the words in the pictures in your Screenshots "
                    "folder, also while you are away, and keep them on this PC so you can "
                    "search them.",
          note="Off by default. When on, say \"search my screenshots for ...\". "
               "Forget them any time."),
    # THE FILE CLEANER (2026-12-26): jarvis_file_cleaner reads both keys each
    # time. OFF by default; turning it ON asks one card (it lets Atlas offer to
    # move the owner's own pictures), OFF is at once. Each clean-up still asks
    # its own card naming every file.
    Limit("file_cleaner", "file_cleaner", "enabled",
          "Clear old screenshots, keeping the details", "bool", False,
          loosening="up", app="both",
          card_more="That lets Atlas read the words in old pictures in a folder you "
                    "name, and offer to move them to the Recycle Bin. Each clean-up "
                    "still asks first.",
          note="Off by default. When on, say \"clean up my Screenshots folder\". "
               "Nothing moves until you approve a card naming every file."),
    Limit("file_cleaner_days", "file_cleaner", "older_than_days",
          "Only clear pictures older than", "int", 30, low=0, high=3650, step=5,
          app="both", unit="days",
          note="The file cleaner leaves anything newer alone."),
    Limit("live_finish_pause_ms", "live", "max_pause_ms",
          "How long Live waits for you to finish talking",
          "int", 1500, low=500, high=4000, step=250, app="both",
          unit="milliseconds",
          note="When you pause in the middle of a sentence, Live waits up to "
               "this long before it answers. Shorter answers sooner but may cut "
               "you off; longer gives you time to think. 1.5 seconds by default.",
          says=_finish_pause_says),
    # LIVE SPEED (2026-12-19, the owner's "All three" after the 2026-12-18
    # field test, where Live's delay ran 4.5 to 23 seconds and "eighteen times
    # four point five, plus twelve" was cut into two questions).
    # `[live].go_first` was already read by jarvis_live.background_waits() and
    # shipped OFF with no screen; it is now a row, ON by default: while Live is
    # on, the PC's own background model work (the learning pass, the job
    # queue's tick) waits, because only one model call runs at a time and a
    # spoken question must not queue behind it. Nothing is dropped - both run
    # after Live ends - and neither direction lets Atlas do more.
    Limit("live_goes_first", "live", "go_first",
          "Background work waits while Atlas Live is on", "bool", True,
          app="both",
          note="On by default. While Live is on, Atlas's own background model "
               "work (learning, queued jobs) waits until Live ends, so your "
               "spoken question never waits behind it."),
    # `[live].ask_after_ms`: how long a quiet moment after a sentence that
    # SOUNDS finished must last before Live sends it. Both apps used a fixed
    # 0.2 s, which cut "eighteen times four point five, plus twelve" after
    # "four point five". 0.5 s by default; each answer starts that much later.
    Limit("live_sentence_end_ms", "live", "ask_after_ms",
          "How long Live waits after a sentence that sounds finished",
          "int", 500, low=200, high=1500, step=100, app="both",
          unit="milliseconds",
          note="After you stop on a sentence that sounds finished, Live waits "
               "this long before it answers. Shorter answers sooner but may cut "
               "a sum or a list in two; longer gives you time to add \"plus "
               "twelve\". Half a second by default.",
          says=_finish_pause_says),
    # THE VOICE ON A GRAPHICS CARD (2026-12-12). `[voice].tts_provider` -
    # "cuda" or "cpu" - is what `jarvis_speech._tts_provider()` already reads;
    # it existed since 2026-12-05 with no screen (a line in the file only).
    # Making the first sound is the slowest step of a spoken answer (Kokoro on
    # the processor: 1.36 s measured, docs/LIVE-DESIGN.md 4.1), and this is the
    # switch that can move it. OFF by default and NOT TIMED on the owner's
    # cards yet (tools/measure_tts_gpu.py), so nothing is turned on here.
    # Turning it ON asks one card: the voice then takes some of a graphics
    # card's memory, which the chat model may want. OFF is at once. Without the
    # graphics-card build of the speech library, ON changes nothing and the
    # voice status says so (`TTS_NO_GPU_LIBRARY`). `after` drops the built
    # voice so the next spoken answer uses the new setting.
    Limit("voice_on_graphics_card", "voice", "tts_provider",
          "Make Atlas's voice on a graphics card",
          "bool", False, loosening="up", app="both",
          on_text="cuda", off_text="cpu",
          note="Off by default. On can make spoken answers start sooner, but the "
               "voice then uses some graphics card memory, and it needs the "
               "graphics card build of the speech library on this PC. Not timed "
               "on your cards yet.",
          card_more="The voice then uses some of a graphics card's memory, which "
                    "the chat model may need.",
          says=_voice_card_says, after=_reload_voice),
    # THE VOICE'S "AUTO" (the owner's pick 1A, 2026-12-14: "Auto, On or Off").
    # `[voice] tts_auto`: with it on, `jarvis_speech._tts_provider()` uses a
    # graphics card for the voice only when `tools/measure_tts_gpu.py --save`
    # timed the card on THIS PC, saw it really used, and saw it faster. On
    # (the row above) still means always and wins; both off is the processor.
    # OFF by default until the owner's own timing exists; ON asks the same card
    # the row above asks, for the same reason (a card's memory).
    Limit("voice_graphics_card_auto", "voice", "tts_auto",
          "Let Atlas pick the graphics card for its voice when it's faster",
          "bool", False, loosening="up", app="both",
          on_text="on", off_text="off",
          note="Auto. Off by default. When on, the voice uses a graphics card only "
               "after it has been timed on this PC and the card was faster; until "
               "then it stays on the processor. \"Make Atlas's voice on a graphics "
               "card\" above means always, and wins.",
          card_more="The voice may then use some of a graphics card's memory, which "
                    "the chat model may need.",
          says=_voice_auto_says, after=_reload_voice),
    # LIVE SPEED (the owner's picks 2A, 3B and 5A, 2026-12-14). Four rows:
    #  - `live_finish_wait`: Quick, Balanced (today's 1.5 s) or Patient. The
    #    SAME `[live].max_pause_ms` the precise row above writes; this row is the
    #    three named choices, that one the exact length. A length set there that
    #    is none of the three reads "Custom" here.
    #  - `live_early_start`: start turning the owner's words into text while
    #    Live waits to be sure he has finished (jarvis_speech._Draft). ON by
    #    default - the owner's own choice, made knowing it was not yet measured
    #    on his phone; the field-test page measures it.
    #  - `live_smaller_model`: `[live] own_model`, the smaller, faster model in
    #    Live (`[live] model`, qwen3:8b by default) instead of the chat's own.
    #    OFF by default: the big model is the owner's default (2026-12-13).
    #  - `live_speed`: the one choice that sets the three above (LIVE_SPEEDS).
    # None of them loosens anything: Live must already be running, and none
    # opens a microphone, reads or sends anything new.
    Limit("live_speed", "", "", "Live speed", "int", 2,
          choices=(1, 2, 3), labels=("Fastest", "Balanced", "Best answers"),
          app="both", source=LIVE_SPEED_SOURCE,
          note="Sets the three Live settings below at once. Fastest: quick pause and "
               "the smaller model. Balanced: today's pause and the big model. Best "
               "answers: a patient pause and the big model. Each can still be "
               "changed on its own, and this then reads Custom.",
          says=_live_speed_says),
    Limit("live_finish_wait", "live", "max_pause_ms",
          "How quickly Live answers after you pause",
          "int", 1500, choices=(900, 1500, 2500),
          labels=("Quick", "Balanced", "Patient"), app="both", unit="milliseconds",
          note="Quick answers sooner but may cut you off when you stop to think. "
               "Patient gives you more time. Balanced is today's 1.5 seconds.",
          says=_finish_wait_says),
    Limit("live_early_start", "live", "early_start",
          "Start on your words before you've fully finished", "bool", True,
          app="both",
          note="On by default. While Live waits to be sure you've finished, it "
               "starts turning your words into text, and throws that away if you "
               "keep talking. It never answers or speaks early."),
    Limit("live_smaller_model", "live", "own_model",
          "Use the smaller, faster model in Live", "bool", False, app="both",
          note="Off by default, so Live uses the same big model as chat. On answers "
               "sooner with a smaller model, which can mean simpler answers, and "
               "it loads a second model on a graphics card."),

    # `[initiative].gap_watch` - the checks between briefings (2026-12-13,
    # Boss's pick from the noticing-gaps review). ON by default because it is
    # silent: a late to-do becomes one line in the daily list, never a sound or
    # a pop-up, at most three a day. Neither direction loosens anything - it
    # reads only this PC's own to-do list and sends nothing anywhere.
    Limit("gap_watch", "initiative", "gap_watch",
          "Check for things running late between briefings", "bool", True,
          app="both",
          note="A few times a day Atlas looks for dated to-dos still open after "
               "their time and adds one quiet line to your daily list. No sound, "
               "no pop-up, at most 3 a day, each said once."),
    # MINI AGENTS (jarvis_helpers.py, `[helpers]`). The three numbers the module
    # already reads, with its own bounds and defaults, and cloud help
    # (2026-12-26, the owner's "Build it in Duet": off by default, changeable in
    # settings and by chat). Turning cloud help ON is a loosening (a mini agent
    # may then offer to send its piece to a cloud service), so it asks one card;
    # every such send still asks its own card. The numbers loosen nothing: every
    # job already waits on its first question.
    # BEDTIME WORK (2026-12-27, the owner's "I want all built as options"): what
    # "I'm going to bed, get as much done as you can" does (jarvis_bedtime,
    # `[bedtime] mode`). Only choosing Prep plus code is a loosening (it lets
    # Atlas try code fixes with nobody there), so only that asks one card. Every
    # night's work still asks its own `bedtime_work` card.
    Limit("bedtime_mode", "bedtime", "mode", "When you say you're going to bed",
          "int", 1, choices=(1, 2, 3),
          labels=("Safe prep", "Prep plus code", "Just a list"),
          app="both", loosening="up", loosens_at=2,
          note="Safe prep researches, summarizes and drafts from your lists. Prep plus "
               "code also tries your failing pull requests in a copy on this PC. Just "
               "a list only says what it could do. Nothing is sent or changed while "
               "you sleep.",
          card_more="A night's work could then also try to fix failing pull requests "
                    "in a copy on this PC. Nothing would be pushed.",
          says=_bedtime_says),
    Limit("helpers_cloud_help", "helpers", "cloud_help",
          "Cloud help for mini agents", "bool", False,
          loosening="up", app="both", on_text="on", off_text="off",
          note="Off by default. On lets a mini agent that did not finish ask the "
               "cloud service chosen in Presets, on one card each time that shows "
               "every word sent. Files never go, and code goes only by your code route.",
          card_more="A mini agent that did not finish could then offer to send its "
                    "piece to a cloud service. Each send still asks its own card."),
    Limit("helpers_max", "helpers", "max_helpers",
          "Mini agents for one job", "int", 3, 2, 5, app="both", unit="mini agents",
          note="How many pieces one job may be split into. They take turns on the "
               "model you already have loaded."),
    Limit("helpers_minutes", "helpers", "helper_minutes",
          "Minutes each mini agent may work", "int", 5, 1, 15, app="both", unit="minutes",
          note="Its own work only: the clock stands still while a card waits for you."),
    Limit("helpers_rounds", "helpers", "helper_rounds",
          "Tool rounds each mini agent may take", "int", 4, 2, 8, app="both", unit="rounds",
          note="How many times one mini agent may read something before it reports."),
    # MODEL AUTO-PICK (the owner's ask, 2026-12-13): the quick model (the
    # Everyday preset's, the 9B when this was built) for quick requests, the
    # big model (General's, the 26B) for multi-step tasks (jarvis_model_pick.py).
    # The words below say "the quick model" and "the big model", and the `says`
    # lines name the sizes from the presets' own models, so a model change in
    # either preset (the owner picked Gemma 4 12B for Everyday) needs no edit.
    # `[model_pick]`:
    #   * `mode` is ONE setting (the owner's pick, 2026-12-19): 0 never ask or
    #     switch, 1 always ask, 2 suggest only (the default), 3 pick by itself.
    #     Only choosing 3 is a loosening (it moves the model without a card each
    #     time), so only that asks ONE card under `raise_a_limit`; every other
    #     change is at once. That card is the approval for the switches it
    #     makes (jarvis_presets.apply_for_model_pick reads this row again
    #     before each one).
    #   * `pin` holds auto-pick on one model; `idle_minutes` says when it goes
    #     back to the quick model (0 = on the next quick request). Neither loosens
    #     anything: both only narrow or time what the approved switch does.
    Limit("model_pick_mode", "model_pick", "mode",
          "How Atlas picks between the quick model and the big model", "int", 2,
          low=0, high=3, choices=(0, 1, 2, 3), loosening="up", loosens_at=3,
          app="both",
          note="One setting (the owner's pick, 2026-12-19). 2, suggest only (the "
               "starting choice): before a multi-step task on the quick model Atlas "
               "suggests the big model and switches only if you say so. 1, always "
               "ask: it asks before every multi-step task. 3, pick by itself: "
               "multi-step tasks move up to the big model (the General preset's) "
               "and quick requests go back to the quick model (the Everyday "
               "preset's) without a card each time; a switch reloads the model, "
               "about 50 seconds for the 26B, and never during Atlas Live. 0: "
               "Atlas never asks or switches, you pick by hand. Choosing 3 asks "
               "one card.",
          card_more="Atlas may then switch between the quick model and the big model by itself. "
                    "Each switch pauses the answer while the model loads.",
          says=_pick_mode_says),
    Limit("model_pick_every_time", "model_pick", "every_time",
          "Auto-pick: switch every time", "bool", False, app="both",
          note="Off by default: the big model stays until the return time below has "
               "passed. On: every quick request goes straight back to the quick model, so "
               "each message gets its model but each change pauses the answer "
               "while the model loads. Only one model is ever loaded at a time.",
          says=_pick_every_says),
    Limit("model_pick_pin", "model_pick", "pin",
          "Auto-pick: pin a model", "int", 0, low=0, high=26,
          choices=(0, 9, 26), app="both",
          note="Let Atlas choose, or keep auto-pick on the quick model or the big model.",
          says=_pick_pin_says),
    Limit("model_pick_idle_minutes", "model_pick", "idle_minutes",
          "Auto-pick: back to the quick model after", "int", 10, low=0, high=120,
          choices=(0, 5, 10, 30, 60), app="both", unit="minutes",
          note="How long the big model stays after your last request before a quick "
               "request goes back to the quick model. 0 switches back on the very next "
               "quick request.",
          says=_pick_idle_says),
    # What counts as hard enough to move up (the owner's "with flexibility and
    # preferences I can choose", 2026-12-14). It only changes which messages
    # the approved switch is used for, so neither direction asks.
    Limit("model_pick_move_up", "model_pick", "move_up",
          "Auto-pick: what moves up to the big model", "int", 2, low=1, high=3,
          choices=(1, 2, 3), app="both",
          note="2, the usual: two or more asks in one message, a plan, research "
               "or a comparison, or a message over 60 words. 1: only tasks that "
               "are plainly several steps. 3: also longer writing, summaries and "
               "reviews, and messages over 30 words. Suggestions use the same rule.",
          says=_pick_move_up_says),
    # KEEP THE NEXT MODEL READY IN MEMORY (the owner's pick, 2026-12-14,
    # jarvis_swap_warm.py): after a preset loads, the file of the model most
    # likely next is read into Windows' file cache, so that swap reads memory
    # instead of the disk. It never loads a model (his rule: one model at a
    # time, ever) and nothing leaves the PC, so neither direction asks.
    Limit("swap_warm", "swap_warm", "enabled",
          "Keep the next model ready in memory", "bool", True, app="both",
          note="On by default. After a model loads, Atlas reads the file of the model "
               "you are most likely to switch to next into the PC's normal memory, "
               "without loading it, so that switch reads memory instead of the disk. "
               "Only one model ever runs. Windows gives that memory back to any "
               "program that needs it, and Atlas skips it when free memory is low. "
               "How many seconds it saves on your PC is not measured yet."),
    # `[jobs].max_jobs_per_tick` - how much Atlas gets on with at once.
    # Nothing leaves the PC and nothing is spent, so neither direction asks.
    Limit("jobs_per_tick", "jobs", "max_jobs_per_tick", "Jobs at once",
          "int", 4, low=1, high=16, pc_only=True, app="desktop", unit="jobs",
          note="How many jobs one tick may start. More at once is faster and "
               "busier."),
    # `[watch].star_jump` / `star_floor` - what counts as news from a project.
    Limit("watch_star_jump", "watch", "star_jump", "What counts as news: the jump",
          "float", 0.5, low=0.05, high=0.9, app="desktop", unit="of the count",
          note="A repository counts as news when its stars move by this "
               "fraction."),
    Limit("watch_star_floor", "watch", "star_floor", "What counts as news: the floor",
          "int", 25, low=1, high=500, app="desktop", unit="stars",
          note="...but never for a repository with fewer stars than this."),
    # `[decks].run_limit` (2026-10-08): how many cards one review run shows
    # before "Do 10 more" adds ten. The study module reads it now, with the 20
    # it always had as the default and 1..MAX_CARDS as the range. (Named in
    # words, not by module name, on purpose: that module's own suite checks
    # that no other module reaches it, and this table only writes its number.)
    Limit("study_run_cards", "decks", "run_limit", "Cards in a study run",
          "int", 20, low=1, high=1000, app="both", unit="cards",
          note="What one run shows before you can ask for ten more."),
    # `[chat].tag_suggest_quiet_minutes`: how long a chat must sit untouched
    # before the OVERNIGHT TAG SUGGESTER may read it for tags. NOT the
    # new-conversation window - the two are different features, and the file's
    # own comment says so. 0 means no waiting at all.
    Limit("tag_suggest_age", "chat", "tag_suggest_quiet_minutes",
          "Suggest tags for chats older than",
          "int", 30, low=0, high=1440, app="desktop", unit="minutes",
          note="The overnight job may read a chat this old to suggest a tag. "
               "0 means no waiting."),
    # `[chat].history_exchanges` (2026-12-13): how many of this chat's earlier
    # questions, with their answers, go to the model with each new one. Both
    # apps now send up to 60 and the PC keeps this many; whatever still does
    # not fit the loaded window is dropped (and folded into the digest) by
    # `jarvis_agent.fit_messages`, so a bigger number never overflows a small
    # model. Neither direction asks: nothing new leaves the PC, it only decides
    # how much of a chat the owner already had is read again.
    Limit("chat_history_exchanges", "chat", "history_exchanges",
          "Earlier questions Atlas re-reads",
          "int", 30, choices=(10, 20, 30, 40, 60), app="both", unit="questions",
          note="How many of this chat's earlier questions, with their answers, "
               "go with each new one. The oldest still drop out when they do "
               "not fit what the model can read at once."),
    # NOT HERE, and said plainly rather than half-done: the "new conversation
    # after 30 quiet minutes" window is CLIENT-SIDE (`chat-history.js`'s
    # `IDLE_NEW_MS`, `ChatSession.kt`) - nothing in the backend reads or serves
    # it, so a key here could not change it. That one needs the two apps' own
    # settings, not a line in this table.
    # `[memory.entities].model_pass` - whether a model reads what the owner
    # saves, looking for people and things. Turning it ON is the loosening: a
    # model reads stored facts (the owner's decision of 2026-09-24 makes every
    # reading of memory a card). OFF is instant.
    # ONE TOTAL CAP ON REMEMBERED TEXT (Mark, 2026-12-13): the About card's
    # lines, the pinned facts and the searched facts together, in one turn's
    # prompt. `jarvis_memory.within_total` and `jarvis_about_card.message`
    # read it. Neither direction asks: memory only ever goes to the PC's own
    # model, and a smaller number only leaves facts out of one prompt.
    Limit("memory_total_chars", "memory", "recall_total_chars",
          "Most remembered text in one question",
          "int", 6000, choices=(2000, 4000, 6000, 8000, 12000), app="both",
          unit="characters",
          note="Your About card, pinned facts and the facts Atlas finds, all "
               "together. The card's main lines and your pinned facts always "
               "go; found facts that do not fit are left out of that answer."),
    Limit("memory_people", "memory.entities", "model_pass",
          "Look for people and things in what you save",
          "bool", False, loosening="up", app="phone",
          note="A model reads what you save to find the people and things in "
               "it. Off, only the plain words you used are kept."),
    # THE VOICE CHECK'S BAR - the owner's decision of 2026-10-08, and the one
    # row here whose loosening goes the OTHER way. It lives in the ENROLLED
    # VOICE PRINT, not in jarvis-framework.toml (the print is encrypted and
    # `jarvis_voice.py` is the only module that reads or writes it), so the row
    # names that `source` instead of a `[table].key`, and the number is
    # `jarvis_voice`'s own `threshold` - never a second copy of it.
    #
    # The owner reads a WHOLE PERCENTAGE: the stored cosine (0.35) is not a
    # number they should have to read, and the conversion happens at the voice
    # boundary (`_percent_to_cosine`). LOWERING it is the loosening - a lower
    # bar means MORE clips count as the owner's voice - so `loosening="down"`
    # and `LOWER_ACTION` is the name its card is asked under. Raising it is the
    # safe direction and applies at once, like every other tightening.
    #
    # 25% is offered though a print whose model floor is 35% (the small model's
    # own balanced bar) refuses it: the floor is jarvis_voice's rule, read from
    # jarvis_voice and never overridden here, and the refusal is in its words.
    Limit("voice_bar", "", "", "How sure Atlas must be that it is your voice",
          "int", VOICE_BAR_DEFAULT, low=5, high=100,
          choices=(25, 35, 50, 65), loosening="down",
          app="both", pc_only=False, unit="%",
          note="Lower means more clips count as your voice. Going lower asks "
               "you on the PC first.",
          source=VOICE_BAR_SOURCE, action=LOWER_ACTION,
          card_more="That lets more clips count as your voice."),
    # `[grants].max_actions` - the cap ONE trusted-mode window may put on one
    # GitHub action (the owner's ask, 2026-11-16: "i would like to be able to
    # change this cap default in settings or by chat or Atlas live"). The
    # design's default is 20 and its hard ceiling is 30, so the range is 1..30
    # and UP asks: a bigger cap lets one window do more before it needs a new
    # card. `jarvis_grants.resolve_max_actions()` reads this row when a window
    # OPENS, so a change here reaches the next window and never one already
    # open. A caller may still name its own number for one session, clamped to
    # the same ceiling.
    Limit("trusted_actions", "grants", "max_actions",
          "Trusted mode: uses of one action", "int", 20,
          low=1, high=30, loosening="up", app="both",
          unit="uses per action",
          note="How many times one GitHub action may run inside one trusted "
               "window. 20 by default; 30 is the most the code will accept."),
    # `[nudges].per_day` - THE ONE LIMIT ON ATLAS'S OWN SUGGESTIONS (2026-12-12,
    # the owner's "build all of it but make sure it doesn't become annoying").
    # Every offer Atlas makes by itself already goes through jarvis_backoff
    # (a few waiting at most, none mid-chat, a "no" keeps it quiet for days);
    # this is the daily cap on top, read by `jarvis_backoff.daily_cap()`. It
    # never touches what the owner set up: their own reminders, alarms and
    # timers always go off. FEWER is never a loosening and MORE lets Atlas
    # start nothing it could not already offer, so neither direction asks.
    Limit("nudges_per_day", "nudges", "per_day",
          "Suggestions Atlas makes on its own", "int", 1,
          low=0, high=3, choices=(0, 1, 3), loosening="none", app="both",
          note="Everything Atlas offers by itself, counted together: a question "
               "about a new feature, a tool that fits, a card about its memory. "
               "Your own reminders and alarms always go off.",
          says=_nudges_says),
) + _notify_rows() + _STANDBY_ROWS


def find(key: str) -> Optional[Limit]:
    rows = account_rows() if str(key).startswith("signin_") else LIMITS
    return next((x for x in rows if x.key == key), None)


def account_rows() -> tuple:
    """Two switches for each saved website login, for both apps' Limits
    screens: may Atlas sign in there, and may it stay signed in. Neither needs
    its own card: turning one on still meets the login's first-use card before
    anything is typed or kept, and turning one off only lets Atlas do less."""
    try:
        import jarvis_web_tasks as WT
        sites = WT.saved_sites()
    except Exception:                                    # noqa: BLE001 - no rows
        return ()
    rows = []
    for r in sites:
        site, paused = r["site"], bool(r["failed_at"]) and not r["off"]
        rows.append(Limit(
            f"signin_on:{site}", "", "", f"Sign in to {site}", "bool", False,
            app="both", source=f"signin_on:{site}",
            note=("Paused: the last sign-in did not work, so Atlas has stopped trying. "
                  "Turn on to try again." if paused else
                  "Off, Atlas types nothing there and your login stays saved. On, a card "
                  "still asks before the login is first used.")))
        rows.append(Limit(
            f"signin_stay:{site}", "", "", f"Stay signed in to {site}", "bool", False,
            app="both", source=f"signin_stay:{site}",
            note="Off, Atlas signs in fresh each time. On, a card asks at the next "
                 "sign-in before anything is kept. Other programs running under your "
                 "Windows user could use a kept sign-in."))
    return tuple(rows)


def limits_for(app: str) -> tuple:
    """Every limit this app may change. `app` is "desktop" or "phone"."""
    return tuple(x for x in LIMITS if x.app in ("both", app))


# ---------------------------------------------------------------------------
#   Reading and writing the owner's file
# ---------------------------------------------------------------------------
def _config() -> dict:
    try:
        return dict(fw.load_framework() or {}) if fw is not None else {}
    except Exception:
        return {}


def _table(cfg: dict, section: str) -> dict:
    node = cfg
    for part in section.split("."):
        node = (node or {}).get(part)
        if not isinstance(node, dict):
            return {}
    return node


def value_of(limit: Limit):
    """What the owner's file says now, or the default the owning module uses.

    A source-backed row has no key in the settings file at all: its value comes
    from the module that owns it (`_VoiceBar.read` asks `jarvis_voice`)."""
    if limit.source:
        return _source(limit.source).read()
    raw = _table(_config(), limit.section).get(limit.name, limit.default)
    try:
        if limit.kind == "bool":
            if limit.on_text:
                # A switch over a WORD: "standby" vs "quiet", not true vs
                # false. Anything else in the file reads as off, which is the
                # shallower of the two and the one that frees no card.
                return str(raw).strip().lower() == limit.on_text.strip().lower()
            return raw is True or str(raw).strip().lower() in ("true", "1", "on", "yes")
        if limit.kind == KIND_WORDS:
            # Through the owning module's own check: a hand-edited line it
            # would refuse reads as the default (no phrases), which is also
            # what jarvis_live.own_start_phrases() then uses.
            return _words_checked(limit, "" if raw is None else str(raw))
        if limit.kind == KIND_TIME:
            # Read through the owning module's own check, so a hand-edited
            # "quiet_start = maybe" shows the owner the default rather than a
            # string no screen can draw - the same way a nonsense number does.
            return _time_checked(raw)
        if limit.kind == "int":
            return int(float(str(raw).strip()))
        return float(str(raw).strip())
    except (TypeError, ValueError, SettingsFileError):
        return limit.default


def _coerced(limit: Limit, value):
    """The value as the file would hold it, or a SettingsFileError to show.

    For a source-backed row this also asks the owning module whether it would
    take the number at all (for the voice bar: the model's own floor), and it
    asks BEFORE any card is raised - so the owner is never asked to approve a
    change that could not happen."""
    if limit.kind == "bool":
        if isinstance(value, bool):
            return value
        if str(value).strip().lower() in ("true", "1", "on", "yes"):
            return True
        if str(value).strip().lower() in ("false", "0", "off", "no"):
            return False
        raise SettingsFileError("That is not on or off.")
    if limit.kind == KIND_TIME:
        # No low/high and no choices: a clock time is checked by SHAPE, by the
        # module that owns the value. See KIND_TIME.
        return _time_checked(value)
    if limit.kind == KIND_WORDS:
        return _words_checked(limit, value)
    try:
        number = int(float(str(value).strip())) if limit.kind == "int" else float(str(value).strip())
    except (TypeError, ValueError):
        raise SettingsFileError(f"\"{value}\" is not a number.")
    if limit.choices:
        if number not in limit.choices:
            raise SettingsFileError("Choose one of: " + ", ".join(
                _words(c) for c in limit.choices) + ".")
    elif not (limit.low <= number <= limit.high):
        raise SettingsFileError("That has to be between "
                                f"{_words(limit.low)} and {_words(limit.high)}.")
    typed = int(number) if limit.kind == "int" else number
    if limit.source:
        SOURCES[limit.source].check(typed)
    return typed


def _is_loosening(limit: Limit, now, want) -> bool:
    """Is this change the one that must be put to the owner on a card?

    `limit.loosening` says which WAY the loosening goes - "up" (a bigger number,
    or a bool turned ON), "down" (a smaller number lets more through), or
    "none". The direction of THIS request is read from the value against the
    number IN FORCE, never from anything the caller sends."""
    if limit.loosening == "none":
        return False
    if limit.loosens_at is not None:
        return want == limit.loosens_at and now != limit.loosens_at
    if limit.kind in (KIND_TIME, KIND_WORDS):
        # Neither direction loosens anything: which hours the PC is quiet in
        # does not let Atlas do more, spend more or reach further. `none`
        # above is the only setting this row may carry, and this is the second
        # gate in case a later row is written with a direction by mistake.
        return False
    if limit.kind == "bool":
        up, down = bool(want) and not bool(now), bool(now) and not bool(want)
    else:
        up, down = want > now, want < now
    return up if limit.loosening == "up" else down


def _literal(limit: Limit, value) -> str:
    if limit.kind == "bool":
        if limit.on_text:
            return '"{}"'.format(limit.on_text if value else (limit.off_text or "quiet"))
        return "true" if value else "false"
    if limit.kind in (KIND_TIME, KIND_WORDS):
        # A QUOTED string, so what the file holds is what the owner reads and
        # what the owning module parses - never a bare 22:00 TOML would read as
        # something else. A words value never holds a quote, a backslash or a
        # "#" (jarvis_live.check_start_words refuses them), so it needs no
        # escaping and cannot end the line early.
        return '"{}"'.format(value)
    return _words(value)


def _must_ask(limit: Limit, now, want) -> bool:
    """Does this change go to the owner on a card?

    Two ways to say yes, and they answer two different questions:
    `loosening` - "does this let Atlas do more?"; `always_asks` - "does this
    change the rules that put Atlas under on their own?". The standby hours
    are the second: moving the window does not loosen anything, and it still
    decides when the graphics cards are freed.
    """
    if want == now:
        return False
    return bool(limit.always_asks) or _is_loosening(limit, now, want)


def _change_words(limit: Limit, value) -> str:
    """One value as the card's own sentence says it: "on"/"off" for a switch,
    the time itself for a clock, the number for a number."""
    if limit.kind == "bool":
        return "on" if value else "off"
    if limit.kind == KIND_TIME:
        return str(value)
    if limit.kind == KIND_WORDS:
        return f"\"{value}\"" if str(value or "").strip() else "none"
    return _words(value)


def _toml_path() -> Optional[Path]:
    try:
        p = fw.config_path() if fw is not None else None
    except Exception:
        p = None
    return Path(p) if p else None


def _reload() -> None:
    try:
        if fw is not None:
            fw.reload_framework()
    except Exception:
        pass


def _rewrite(text: str, section: str, key: str, literal: str) -> tuple:
    """(new text, the old line's value or None). Only that one line moves."""
    lines = text.splitlines(keepends=True)
    ending = "\r\n" if "\r\n" in text else "\n"
    start = None
    for i, line in enumerate(lines):
        m = _SECTION_LINE.match(line.rstrip("\r\n"))
        if m and m.group("name").strip() == section:
            start = i
            break
    if start is None:
        tail = "" if (not lines or lines[-1].endswith(("\n", "\r"))) else ending
        lines.append(f"{tail}[{section}]{ending}{key} = {literal}{ending}")
        return "".join(lines), None
    last = start
    for i in range(start + 1, len(lines)):
        bare = lines[i].rstrip("\r\n")
        if _SECTION_LINE.match(bare):
            break                       # the next table starts here
        if not bare.strip():
            continue
        m = _SCALAR_LINE.match(bare)
        if m and m.group("key") == key:
            old = m.group("value").strip()
            lines[i] = (f"{m.group('indent')}{key} = {literal}"
                        f"{m.group('rest')}{ending}")
            return "".join(lines), old
        last = i
    lines.insert(last + 1, f"{key} = {literal}{ending}")
    return "".join(lines), None


_LOCK = threading.RLock()


def set_limit(key: str, value, *, path: Optional[Path] = None) -> dict:
    """Change ONE limit, atomically.

    {"ok", "key", "from", "to", "changed", "loosening"} - and `loosening` says
    whether THIS direction is the one that needs a card (the entry's own
    `loosening`, against the value in force), so the caller (the route, and the
    two apps' own screens) can put it to the owner. Nothing here raises a card
    or pretends to.

    A source-backed row is written by its OWNING module (`_VoiceBar.write` calls
    `jarvis_voice.set_threshold`), and no settings file is touched at all - the
    `path` argument is the settings file's and is not this row's business."""
    limit = find(key)
    if limit is None:
        raise SettingsFileError("That is not a limit Atlas knows.")
    want = _coerced(limit, value)
    now = value_of(limit)
    asks = _must_ask(limit, now, want)
    if limit.source:
        if want == now:
            return {"ok": True, "key": key, "from": now, "to": want,
                    "changed": False, "loosening": False}
        _source(limit.source).write(want)
        return {"ok": True, "key": key, "from": now, "to": want, "changed": True,
                "loosening": bool(asks)}
    p = path or _toml_path()
    if p is None or not Path(p).is_file():
        raise SettingsFileError("Atlas could not find your settings file "
                                "(jarvis-framework.toml), so nothing was changed")
    p = Path(p)
    with _LOCK:
        try:
            raw_bytes = p.read_bytes()
        except OSError as exc:
            raise SettingsFileError(f"Your settings file could not be read "
                                    f"({type(exc).__name__}), so nothing was changed")
        bom = raw_bytes.startswith(b"\xef\xbb\xbf")
        try:
            text = raw_bytes[3:].decode("utf-8") if bom else raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise SettingsFileError("Your settings file is not plain text, so "
                                    "nothing was changed")
        new, old_raw = _rewrite(text, limit.section, limit.name, _literal(limit, want))
        if new == text:
            return {"ok": True, "key": key, "from": now, "to": want,
                    "changed": False, "loosening": False}
        data = (b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp",
                                   dir=str(p.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode))
            except OSError:
                pass
            os.replace(tmp, p)
        except OSError as exc:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise SettingsFileError(f"Your settings file could not be written "
                                    f"({type(exc).__name__}), so nothing was changed")
    _reload()
    if limit.after is not None:
        try:
            limit.after()
        except Exception:
            pass
    return {"ok": True, "key": key, "from": now, "to": want, "changed": True,
            "loosening": bool(asks)}


# ---------------------------------------------------------------------------
#   The card a loosening needs, and the route
# ---------------------------------------------------------------------------
_STATE: dict = {"gate": None, "tier_of": None}


def configure(*, gate=None, tier_of=None) -> None:
    """Tests only: stand in for the approval gate and the tier table."""
    _STATE.update(gate=gate, tier_of=tier_of)


def _dep(name: str, default):
    return _STATE.get(name) or default


def _person_said_yes(v) -> bool:
    if getattr(v, "allowed", False) is not True:
        return False
    outcome = getattr(v, "outcome", None)
    if outcome is not None:
        return outcome == "approved" and getattr(v, "tier", "ask") == "ask"
    return getattr(v, "tier", None) == "ask"


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    import jarvis_gate
    try:
        return str(jarvis_gate.tier_of(action))
    except Exception:
        try:
            return str(jarvis_gate._tiers().get(action, "ask"))
        except Exception:
            return "ask"


def _done_words(limit: Limit, value) -> str:
    """The sentence `change` answers with once it has worked.

    A switch says "on" or "off"; everything else uses the row's own words. The
    two differ because a switch's `words` in the LIST has to read as a state on
    its own ("Be quiet during quiet hours (on your PC)" / "no: ..."), while a
    sentence needs the state after the title ("... is now on"), not repeated."""
    if limit.kind == "bool":
        return f"{limit.title}: {'on' if value else 'off'}."
    if limit.kind == KIND_WORDS:
        return f"{limit.title}: {limit.words(value)}."
    return f"{limit.title} is now {limit.words(value)}."


def _loosening_card(limit: Limit, old, new) -> tuple:
    """The card for the direction that loosens, and the yes. (None, said) when
    it went through; ((status, body), "") when it did not.

    The action is the entry's own when it names one, so a loosening that goes
    DOWN is never asked under a name that says "raise"; and the last line is the
    entry's own when it names one, so the card cannot promise "Atlas does more"
    about a lower bar, which lets more CLIPS through instead."""
    action = limit.asked_action
    if limit.always_asks or limit.kind == "bool":
        prompt = (f"{limit.title}: change it from {_change_words(limit, old)} to "
                  f"{_change_words(limit, new)}? {limit.card_more or RAISE_MORE}")
    else:
        prompt = (f"{limit.title}: change it from {_words(old)} to {_words(new)} "
                  f"({limit.words(new)})? {limit.card_more or RAISE_MORE}")
    detail = {"text": prompt, "what": limit.title.lower(),
              "was": old, "now": new, "limit": limit.key,
              "leaves_this_pc": False}
    gate = _dep("gate", _gate)
    tier_of = _dep("tier_of", _tier)
    try:
        if tier_of(action) != "ask":
            return (503, {"ok": False, "error": "Your PC's Atlas cannot ask you about "
                                                "that yet, so nothing was changed."}), ""
        v = gate(action, detail, prompt)
    except Exception:
        return (503, {"ok": False, "error": "Atlas could not put that to you just now, "
                                            "so nothing was changed."}), ""
    if not _person_said_yes(v):
        outcome = getattr(v, "outcome", None)
        words = {"denied": "You said no, so nothing was changed.",
                 "timed_out": "The card was not answered in time, so nothing was "
                              "changed."}
        return (409, {"ok": False, "error": words.get(
            outcome, "That was not approved, so nothing was changed.")}), ""
    return None, _done_words(limit, new)


def view(*, app: Optional[str] = None) -> dict:
    """Every limit, with what the owner's file says now and the owner's words.

    `app=None` - what the route asks for - returns EVERY row, each carrying its
    own `app`, so each screen filters on what a row says rather than on a
    filter guessed here. (Both call the same route: the PC's card must see the
    PC-only limits and the phone must not, and neither can be told apart at the
    route without the caller saying so.) `app="desktop"` / `"phone"` narrows it
    here, which is what the tests and the voice lane ask for.

    THE ROW'S SHAPE DOES NOT CHANGE. `loosen_up` keeps exactly the meaning it has
    always had for both apps - "a BIGGER value is this row's loosening" - so the
    voice bar's row, whose loosening goes the other way, says `false` and carries
    its direction in its own `note` instead. Nothing new is sent, so neither
    screen needs a change to draw the new row.

    ONE ADDITIVE FIELD, 2026-10-08: `quiet_on`. The two quiet-hours times are
    the first rows of `kind="time"`, and a time input is worth drawing only
    while quiet hours are on - so each screen that draws a time row asks the
    row beside it whether to show it. `quiet_on` is that answer, sent on EVERY
    row (the same value on each), and it is the only thing this view has ever
    added: an older screen that ignores it draws the times always, which is what
    the desktop's card did before this change and is not wrong, only untidier."""
    quiet_on = bool(value_of(find(NOTIFY_QUIET_ON))) if find(NOTIFY_QUIET_ON) else False
    rows = []
    for limit in (LIMITS if app is None else limits_for(app)) + account_rows():
        now = value_of(limit)
        rows.append({"key": limit.key, "title": limit.title, "kind": limit.kind,
                     "value": now, "words": limit.words(now),
                     "choices": list(limit.choices), "low": limit.low,
                     "high": limit.high, "unit": limit.unit, "note": limit.note,
                     "loosen_up": limit.loosen_up, "pc_only": limit.pc_only,
                     "app": limit.app, "quiet_on": quiet_on,
                     # ADDITIVE, 2026-11-01, the same way `quiet_on` was: how far
                     # one tap of the apps' -/+ moves this row. A screen that
                     # ignores it steps by one, which is what every row but the
                     # Live idle window wants anyway.
                     "step": limit.step,
                     # ADDITIVE, 2026-12-14: a name for each choice, in the
                     # order of `choices`, or [] when the numbers are the names.
                     "labels": list(limit.labels)})
    # "Be quiet for an hour" (2026-12-22): when it ends, or null. Beside the
    # rows, not in them - it is not a setting and it ends by itself.
    until = NP.quiet_until() if NP is not None else None
    return {"ok": True, "available": True, "limits": rows, "quiet_until": until}


def change(body, *, peer=None, local=None) -> tuple:
    """POST /api/limits/settings - {"key": ..., "value": ...}."""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "Send the limit you want to change."}
    key = body.get("key")
    if not isinstance(key, str) or "value" not in body:
        return 400, {"ok": False, "error": "Send a limit and the number you want."}
    limit = find(key)
    if limit is None:
        return 400, {"ok": False, "error": "That is not a limit Atlas knows."}
    if limit.pc_only:
        from_here = True
        try:
            import jarvis_owner_check as OC
            if peer is not None:
                from_here = bool(OC.from_this_pc(peer, local))
        except Exception:
            from_here = peer is None
        if not from_here:
            return 403, {"ok": False, "pc_only": True,
                         "error": "That can only be changed on the PC."}
    try:
        want = _coerced(limit, body["value"])
    except SettingsFileError as exc:
        return 400, {"ok": False, "error": str(exc)}
    now = value_of(limit)
    asks = _must_ask(limit, now, want)
    said = ""
    if asks:
        refused, said = _loosening_card(limit, now, want)
        if refused is not None:
            return refused
    try:
        out = set_limit(key, want)
    except SettingsFileError as exc:
        return 400, {"ok": False, "error": str(exc)}
    if key == NOTIFY_QUIET_ON and not want and NP is not None:
        NP.quiet_end()      # "turn off quiet hours" also ends "quiet for an hour"
    if not said:
        said = _done_words(limit, out["to"])
    return 200, {"ok": True, "key": key, "changed": out.get("changed", True),
                 "loosening": bool(asks), "approved": bool(asks),
                 "from": out.get("from"), "to": out.get("to"), "said": said}


def handle_post(route: str, body, *, peer=None, local=None) -> tuple:
    """The HUD's own route calls this (limits-settings.patch)."""
    if route != ROUTE:
        return 404, {"error": "no such route"}
    return change(body, peer=peer, local=local)
