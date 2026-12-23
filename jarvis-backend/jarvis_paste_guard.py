"""jarvis_paste_guard.py - "Paste guard" (feasibility idea I115,
docs/FEASIBILITY-AUDIT-2026-09-26.md: "Keeps pasted passwords out of stored
history." / "Reuse jarvis_sensitive/jarvis_mail_mask patterns.").

NEW MODULE, shipped whole. No patch of its own - jarvis_chat_log.py calls
guard() on a user message's words, right before they are written to the
encrypted chat-history database, never before. THE MODEL ALREADY SAW THE
UNMASKED WORDS: jarvis_chat_log.record_turn() is called with `turn`, what
jarvis_agent.run_local_turn() already returned, so the turn this guards has
already been answered on the local model, with the real password, PIN or
code, exactly as the idea asks ("the model still sees it for this turn, on
the local model"). This module only decides what is worth KEEPING, forever,
encrypted, in a database the owner might one day export, back up, or search.

WHY A THIRD MASKER, NOT A CALL INTO jarvis_sensitive.py OR jarvis_mail_mask.py

Both already exist, and neither is the right shape to import from here:

  * jarvis_sensitive.py classifies a whole FACT ("is this worth asking
    about before saving?") - it is not spans, does not import cleanly
    without pulling in its model-calling machinery (ask_model,
    ollama_caller), and every pattern it owns is an underscore-prefixed
    module detail, not a published contract this module should depend on.
  * jarvis_mail_mask.py masks EMAIL text - untrusted, outside text, where a
    whole message is fair game to withhold on any doubt. A pasted password
    in the owner's own chat is the opposite: the point is to keep the rest
    of the message, in the owner's own words, and remove only the secret
    itself.

So this module is a third, deliberately small variant, in the spirit
crash_notes.rs's own `scrub()` already set for exactly this shape of
decision (its own doc comment: "not the same code as jarvis_scrub.py, on
purpose ... deliberately lighter"): the SAME PATTERN FAMILY as the other
two - a code word or label, a value near it, a handful of code shapes - reimplemented
against this module's one job, with no import between any of the three.

WHAT IS MASKED (a value, never the label around it)
  * "password is X", "pw: X", "PIN = X", "passcode - X", "my wifi password
    is X" - a credential word, then a value, in either order
    ("X is my password").
  * A one-time code, bare, near a code word ("here's the code: 482913",
    "OTP 738291") - the same shapes jarvis_mail_mask.py hides (4-8 digits,
    "123-456"/"123 456", "ABC-123456", a short letters-and-digits mix).

WHAT IS KEPT
  * Everything else in the message, word for word.
  * A credential WORD with no value near it ("I changed my password
    today", "two-factor is on for everything") - nothing to mask.
  * "password is fine/safe/wrong/expired/..." and the like - a small
    stoplist of the words that follow "is/are/was/were" without being a
    secret, the same shape jarvis_sensitive.py's own _NOT_A_VALUE guards.

THE MARKER IS THE "ONE FIXED LINE SAYING SO"

The idea's own words: "masked ... with one fixed line saying so". Rather
than a masked value AND a separate note, the marker itself says so, in
place, so the sentence still reads: "My wifi password is
[a password, PIN or code - kept out of the saved history]." - never a
half-redacted value, never a second banner elsewhere.

WHAT IT CANNOT CATCH - said plainly, the same as jarvis_mail_mask.py does
  * A bare "code" with no kind named ("the code is 482913") - see _LABEL's
    own comment for why: too many ordinary sentences in a developer's own
    chat name "the code" without meaning a secret.
  * A secret with no label word anywhere near it and no separator at all
    ("482913" alone on its own line, or "my new one is Sunshine123" with
    no "password"/"pin"/etc in the same message).
  * A secret split across two separate messages, or written in words
    ("four eight two one"), or inside a picture.
  * A spaced passphrase that STARTS with a word that follows "password is"
    in ordinary talk ("my password is correct horse battery staple").
A pattern list never catches everything. This lowers what a stolen or
exported chat-history file can carry; it does not make pasting a real
password into chat a safe habit.

NEVER RAISES. On any internal error the text is returned UNCHANGED, masked
nothing: unlike jarvis_mail_mask.py's WITHHELD (email is untrusted input a
whole message may safely disappear from; the owner's own chat message is
not), a masking bug here would make an entire chat entry unreadable for no
security gain the encryption at rest was not already providing - see
jarvis_chat_log.py's own CredentialKey. Standard library only; no network,
no model.

    python3 test_paste_guard.py
"""
from __future__ import annotations

import re

#: The one fixed line that stands in for a masked value. Both apps' History
#: screens show this exactly as written - never a half-redacted value.
MASK = "[a password, PIN or code - kept out of the saved history]"

# --------------------------------------------------------------------------
#   Labels - the credential words a value is masked next to
# --------------------------------------------------------------------------

#: Mirrors jarvis_sensitive.py's own _CREDENTIALS_WEAK/_CREDENTIALS_STRONG
#: word choice (password, PIN, passcode, OTP, 2FA, a lock's own "...code",
#: the named "...code" phrases) - a smaller list, because this module only
#: ever masks a VALUE next to one of these, never classifies the sentence
#: as a topic. Deliberately NOT included: bare "code" alone - in a chat
#: with an app whose own owner writes software, "the code has a bug" is far
#: more common than a secret, and every real case this module needs to
#: catch already names what KIND of code it is (see the module docstring's
#: "WHAT IT CANNOT CATCH", further down, for this said plainly).
_LABEL = (
    r"pass(?:word|wd|code|phrase)s?|pw|pin(?:\s*codes?|\s*numbers?)?|otp|2fa|mfa|"
    r"two[- ]factor|two[- ]step|"
    r"(?:one[- ]time|verification|security|access|login|log[- ]in|sign[- ]in|"
    r"confirmation|auth(?:entication)?|recovery|door|alarm|gate|safe|garage|entry|"
    r"wi-?fi|wlan|unlock|keypad|building|sim|voicemail|screen[- ]?lock)\s+codes?"
)
_LABEL_WORD = re.compile(r"\b(?:" + _LABEL + r")\b", re.I)

#: Between a label and its value: EITHER a punctuation separator (: = - #,
#: any amount of it, with optional surrounding spaces) OR one of "is/are/
#: was/were/will be" between spaces. Proximity alone ("password today") is
#: never enough - see t_no_separator_no_match, which is exactly the bug an
#: earlier draft of this module had ("I changed my password today" got
#: "today" masked, because a `*`-only separator can match zero characters).
_SEP = r"(?:\s*[:#=\-]+\s*|\s+(?:is|are|was|were|will\s+be)\s+)"

#: "my password for gmail is X": what it is for, before the separator.
_FOR = r"(?:[ \t]+(?:for|to|on)(?:[ \t]+[\w.@'-]+){1,3}?(?=[ \t]*[:=]|[ \t]+(?:is|was)[ \t]))?"

#: A value token: no whitespace, sentence punctuation, or square bracket -
#: brackets are excluded so a value can never partially match INTO an
#: already-written MASK marker (which is itself bracketed), the same "a
#: marker is never matched again" rule jarvis_scrub.py and crash_notes.rs's
#: own MARK document. At least 2 characters: a single one is never a real
#: secret worth masking.
_VALUE = r"[^\s\"'.,;:!?\[\]]{2,}"

#: "password is X", "pw: X", "PIN = X" - label, then value.
_LABEL_THEN_VALUE = re.compile(
    r"\b(?P<label>" + _LABEL + r")\b" + _FOR + _SEP + r"(?P<value>" + _VALUE + r")", re.I)

#: "X is my password", "X is the PIN" - value, then label.
_VALUE_THEN_LABEL = re.compile(
    r"(?P<value>" + _VALUE + r")\s+(?:is|are|was|were)\s+"
    r"(?:my|the|your|our|his|her|their)?\s*(?P<label>" + _LABEL + r")\b", re.I)

#: What follows "is/are/was/were" without being a secret: mirrors
#: jarvis_sensitive.py's own _NOT_A_VALUE, cut down to the words most likely
#: to actually follow a credential word in a sentence. Checked lower-cased,
#: with trailing punctuation already stripped by the caller.
_NOT_A_VALUE = frozenset("""
fine safe secure weak strong wrong correct changed reset required needed
enabled disabled on off here there gone lost forgotten saved stored
encrypted hashed expired temporary generated random set unique different
missing invalid valid not never also still just only same working broken
hidden masked shown blank empty done sorted fixed ignored good bad ok okay
it this that what nothing something everything anything
the a an my our his her their your same its
""".split())

# --------------------------------------------------------------------------
#   Bare codes - a code-shaped value with no separator at all, only near a
#   label word ("here's the code 482913", "OTP 738291")
# --------------------------------------------------------------------------

#: The same three shapes jarvis_mail_mask.py's own _NUMBERISH hides: 4-8
#: bare digits, "123-456"/"123 456", "ABC-123456" - plus a short
#: letters-and-digits mix (jarvis_mail_mask.py's own _ALNUM), because here
#: it is masked only near a label word, never on shape alone, so it needs
#: no code word restricted to just after it.
_DIGITS = r"(?<![\w.,:/$£€#+-])\d{4,8}(?![\w%]|[.,:/-]\d)"
_SPLIT = r"(?<![\w.,:/$£€#+-])(?<!\d )\d{3}[- ]\d{3}(?![\w%-]|[.,:/]\d| \d)"
_PREFIXED = r"(?<![\w-])[A-Za-z]{1,3}-\d{4,8}(?![\w-])"
_ALNUM = r"(?<![\w-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{5,10}(?![\w-])"
_CODEY = re.compile(f"{_PREFIXED}|{_SPLIT}|{_DIGITS}|{_ALNUM}")

#: How far (in characters) a bare code may be from a label word and still
#: count as belonging to it - the same idea as jarvis_mail_mask.py's NEAR.
NEAR = 40


def _strip_trailing_punct(value: str) -> tuple:
    """(value, trailing) - a sentence's own closing punctuation is not part
    of the masked value."""
    tail = ""
    while value and value[-1] in ".,;:!?\"'":
        tail = value[-1] + tail
        value = value[:-1]
    return value, tail


#: A password or passphrase, which may have spaces in it. A PIN or one-time
#: code does not: only further groups of digits belong to it.
_PASS_LABEL = re.compile(r"pass(?:word|wd|phrase|code)s?|pw", re.I)

#: An app password as Google and others show it: four groups of four letters.
_GROUPS4 = r"(?<![\w-])[A-Za-z]{4}(?:[ \t]+[A-Za-z]{4}){3}(?![\w-])"
_LABEL_THEN_GROUPS = re.compile(
    r"\b(?:" + _LABEL + r")\b" + _FOR + _SEP + r"(?P<value>" + _GROUPS4 + r")", re.I)
_GROUPS_THEN_LABEL = re.compile(
    r"(?P<value>" + _GROUPS4 + r")\s+(?:is|are|was|were)\s+"
    r"(?:my|the|your|our|his|her|their)?\s*(?:[\w-]+\s+){0,2}(?:" + _LABEL + r")\b", re.I)
_GROUPS_ALONE = re.compile(r"^[ \t]*(?P<value>" + _GROUPS4 + r")[ \t]*[.!]?[ \t]*$", re.M)

#: "password is 'blue sky now'": everything between the quotes.
_LABEL_THEN_QUOTED = re.compile(
    r"\b(?:" + _LABEL + r")\b" + _FOR + _SEP
    + r"(?P<q>[\"'\u201c\u2018])(?P<value>[^\"'\u201c\u201d\u2018\u2019\n\[\]]{2,80})"
    r"(?=[\"'\u201d\u2019])", re.I)

#: The next word of a password with spaces in it.
_MORE = re.compile(r"[ \t]+([^\s\"'.,;:!?\[\]][^\s\[\]]*)")
_MORE_DIGITS = re.compile(r"[ \t]+(\d{2,4})(?![\w])")
#: Words that end a password rather than belong to it.
_AFTER_PASSWORD = _NOT_A_VALUE | frozenset("""
and but or so then for on at to from in with of by please pls can could would
will should what how why when where which who is are was were be if because i
we you they he she me us now today tomorrow yesterday tonight again too also
thanks thank remember remind tell save keep write note delete change update
reset make sure dont don't do does did help think lol btw ok
""".split())
#: A password this long in words is already past anything real.
_MORE_WORDS = 8


def _is_plain_word(value: str) -> bool:
    """"fine", "it's", "set,then": words that follow "password is" and are
    not a password."""
    low = value.lower()
    return low in _NOT_A_VALUE or re.split(r"[\u2019',]", low)[0] in _NOT_A_VALUE


def _mask_spans(text: str, spans: list, found: list) -> str:
    """`text` with each (start, end) replaced by MASK; what was there is added
    to `found`."""
    out, last = [], 0
    for s, e in sorted(spans):
        if s < last:
            continue
        found.append(text[s:e])
        out.append(text[last:s])
        out.append(MASK)
        last = e
    out.append(text[last:])
    return "".join(out)


def _mask_shapes(text: str, found: list) -> str:
    """App passwords in groups, and quoted passwords."""
    for rx in (_LABEL_THEN_GROUPS, _GROUPS_THEN_LABEL, _GROUPS_ALONE, _LABEL_THEN_QUOTED):
        text = _mask_spans(text, [m.span("value") for m in rx.finditer(text)], found)
    return text


def _mask_after_label(text: str, found: list) -> str:
    """"password is X": X, and for a password the words after it that are
    part of it ("correct horse battery staple")."""
    spans, at = [], 0
    while True:
        m = _LABEL_THEN_VALUE.search(text, at)
        if not m:
            break
        at = m.end()
        strong = _PASS_LABEL.fullmatch(m.group("label"))
        start = m.start("value")
        # A password may hold "." or ","; a code does not.
        raw = re.compile(r"[^\s\[\]]+" if strong else _VALUE).match(text, start).group(0)
        value, tail = _strip_trailing_punct(raw)
        if len(value) < 2 or _is_plain_word(value):
            continue
        end = start + len(value)
        more = _MORE if strong else _MORE_DIGITS if value.isdigit() else None
        for _ in range(_MORE_WORDS if more else 0):
            if tail:
                break
            n = more.match(text, end)
            if not n:
                break
            word, tail = _strip_trailing_punct(n.group(1))
            if strong and word.lower() in _AFTER_PASSWORD:
                break
            end = n.start(1) + len(word)
        spans.append((start, end))
        at = max(at, end)
    return _mask_spans(text, spans, found)


def _mask_before_label(text: str, found: list) -> str:
    """"X is my password": X."""
    spans = [m.span("value") for m in _VALUE_THEN_LABEL.finditer(text)
             if not _is_plain_word(m.group("value"))]
    return _mask_spans(text, spans, found)


def _mask_bare_codes(text: str, found: list) -> str:
    """A code-shaped token within NEAR characters of a label word, with no
    separator at all."""
    labels = [m.span() for m in _LABEL_WORD.finditer(text)]
    spans = []
    for m in _CODEY.finditer(text):
        s, e = m.start(), m.end()
        if not any(s - hi <= NEAR and lo - e <= NEAR for lo, hi in labels):
            continue
        # Never mask a mask.
        if MASK in text[max(0, s - len(MASK)):e + len(MASK)]:
            continue
        spans.append((s, e))
    return _mask_spans(text, spans, found)


def _run(text: str) -> tuple:
    """(masked text, what was taken out of it)."""
    found: list = []
    if not text or not _LABEL_WORD.search(text):
        return text, found
    out = _mask_shapes(text, found)
    out = _mask_after_label(out, found)
    out = _mask_before_label(out, found)
    out = _mask_bare_codes(out, found)
    return out, found


def guard(text) -> tuple:
    """(masked_text, changed: bool). `text` is one user message's words,
    about to be written to the encrypted chat-history database (never
    before the model has already answered this turn - see the module
    docstring). Never raises: on any internal error, returns `(text,
    False)` unchanged."""
    try:
        t = str(text or "")
        out, found = _run(t)
        return out, bool(found)
    except Exception:
        return text if isinstance(text, str) else str(text or ""), False


def scrub_reply(reply, *asked) -> str:
    """`reply` with every password that guard() takes out of the owner's
    messages `asked` taken out too, so an answer that repeats one does not
    keep it. Never raises."""
    try:
        out = str(reply or "")
        for text in asked:
            for secret in _run(str(text or ""))[1]:
                if len(secret) < 4:
                    continue
                # As written, or with its spaces left out or changed.
                parts = [re.escape(p) for p in secret.split()]
                out = re.sub(r"(?<![\w])" + r"[\s-]*".join(parts) + r"(?![\w])",
                             lambda _m: MASK, out, flags=re.I)
        return out
    except Exception:
        return reply if isinstance(reply, str) else str(reply or "")
