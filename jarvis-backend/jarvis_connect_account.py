"""jarvis_connect_account.py - "connect my calendar" / "set up github", with ONE
card that takes the value and puts it in Windows Credential Manager.

WHY THIS EXISTS, IN THE OWNER'S WORDS (2026-10-28)

    "in regards to the calendar AUDits I meant to check if other features of
    jarvis can be connected to my accounts through chat and if I need to put in
    a password a notification will pop up or if I need to put in a USername and
    a password. it should be able to connect all features just through me
    talking to jarvis"

The answer he got instead was *"jarvis cannot connect directly to external
calendars ... Would you like instructions on exporting your calendar to ICS?"* -
false about Jarvis (it reads CalDAV and a private iCal link today) and useless
to him. The storage half was already right; what was missing was the join:
"connect X" -> one card -> Credential Manager -> one real test.

WHAT IT IS, AND IS NOT

This module is the SERVICE TABLE and the CARD STATE MACHINE for connecting one
account, plus the one real test per service. It holds no UI, opens no route by
itself (the host half is `jarvis_connect_account_wiring.py`) and stores a value
only through `jarvis_token_store.store_secret` - Credential Manager, and
nowhere else.

ONE NON-SECRET FILE, ADDED 2026-11-08. The one real test's verdict is also
written to `connect-receipts.json` in the Jarvis settings folder (service, when
it ran, whether it passed, the verifier's own words, and which environment
variables still win). It is NOT a place a value can live: no value, no token and
no part of one is ever in it. It exists because the owner's 2026-11-08 report
was a chat turn that had no true receipt to read and let the model claim
"cloning, pushing, and pulling" - `jarvis_quick.py` now answers that turn from
this file (`receipt` / `receipt_words` below).

Two doors raise the same card, so the model is never the one answering:

  * `jarvis_agent.py`'s `connect_account` tool (when the model is offered it);
  * `jarvis_quick.py`'s deterministic grammar ("connect my calendar", "set up
    github"), which needs no model at all and is the reason a refusal cannot
    happen again.

WHAT IS NEVER DONE, AND EACH IS TESTED

  * No value is ever returned by this module. `raise_card`, `pending_cards`,
    `status`, `status_words` and every receipt carry the service, the field
    NAMES, the store entry NAMES and the verify verdict - never a value. The
    one function that sees a value is `save_card`, which hands it straight to
    `store_secret` and to the verifier and keeps no copy (Python cannot wipe
    memory; see the honest limits below). The one file this module writes
    (`connect-receipts.json`, 2026-11-08) holds verdicts and timestamps only.
  * There is no plaintext fallback. If Credential Manager refuses, the receipt
    says so and NOTHING is written to a file, an environment variable, a
    database, a log or the clipboard. The whole point of the store is that a
    value that cannot go in it is not kept at all.
  * Nothing is saved from the chat. The only writer is the card, answered on
    this PC or (since 2026-12-23) on a paired phone, which signs its answer
    with its fingerprint or PIN - see jarvis_connect_account_wiring.py.
  * A verifier that fails is never reported as connected. "Saved, and GitHub
    accepted it" and "saved, but the link answered HTTP 404" are different
    sentences and the code cannot produce the first from the second.

HONEST LIMITS, SAID PLAINLY

  * Python cannot wipe a string from memory. A value lives for the duration of
    one `save_card` call, is not copied into any structure this module keeps,
    and is never written anywhere but Credential Manager. It is not a secure
    enclave, and Credential Manager is readable by any program running as the
    same Windows user (jarvis_token_store.py:17-21 says the same).
  * An environment variable still WINS over the store (`resolve_secret`'s own
    order - "someone who set it meant it"). An owner who already exported
    `JARVIS_CALDAV_PASSWORD` would see a card that appears to do nothing, so
    every receipt and every status answer names the source that is winning.
  * CalDAV's ADDRESS is not a secret and is not on this card: it lives in
    Settings, Accounts (`accounts.json`, jarvis_accounts.py), and the CalDAV
    test says so when it is missing rather than guessing one.
  * The verifiers make ONE request each, bounded (see VERIFY_TIMEOUT_S), and
    report only its status - never a body. GitHub's is `GET /user`, CalDAV's is
    one `PROPFIND` on the saved address, iCal's is one `GET` of the private
    link.

REMOVING ONE, ADDED 2026-11-03

`disconnect()` deletes exactly ONE service's own Credential Manager entries,
through `jarvis_token_store`, and answers with the entry NAMES that went, the
environment variable NAMES that still win over the store, and one sentence.
`removability()` says the same thing BEFORE anything is deleted, including where
a removal really is today. Neither reads a value, and neither is wired to a route
or a card in this PR: this is the function a later slice's Remove button (tier
`ask`) will call, so nothing the app draws can reach it yet.

A MAILBOX, READ-ONLY, WITH AN APP PASSWORD (2026-11-25, DEF-096)

    The owner's words (2026-11-24): "i would like to connect you to my gmail",
    then "i saved my gmail password. can you access my account now". Jarvis
    answered "there is no connect card for email here yet" - true on this
    branch, and the reason "connect my gmail" could not raise the card this
    module exists to raise: the table below held a calendar and GitHub, and no
    mail service at all.

    THE RULING, and why this is not Google OAuth: for a non-commercial,
    local-only personal app, Google's restricted Gmail scopes either expire
    every 7 days in "Testing" mode or need an external CASA Tier 2 audit for
    "Production" mode. An App Password (with 2-Step Verification on) is
    durable, needs no cloud redirect and no audit, fits into one setup card
    plus one IMAP read test, and keeps the credential strictly inside Windows
    Credential Manager. So Phase 1 is an App Password over IMAP, read-only,
    and any outbound send stays behind its own per-email approval card
    (`send_email`'s, which already exists). Nothing here sends anything.

    WHERE THE SECRET GOES. `jarvis_email.IMAP_USER_TARGET` and
    `IMAP_PASSWORD_TARGET` - the two entries the mail tools already read
    (`jarvis_email.imap_user()` / `imap_password()`, `jarvis_accounts.py`'s
    Email family). So the card configures the mailbox the rest of Jarvis
    already reads, and there is no second store, no plaintext file and no
    settings line holding it. The address is not a secret, but it is typed on
    this PC only, exactly like the password.

    THE ONE REAL TEST is a count, not a read: one IMAP connection, log in,
    open the mailbox read-only (EXAMINE), ask how many messages it holds, and
    disconnect. No message is fetched, so no sender, subject, date or body is
    read, and nothing is marked as read. A wrong password is answered with a
    plain sentence about app passwords - never a traceback, never the server's
    own words, never the value.

    ITS OWN ACTION, AND WHY. `MAIL_ACTION` ("connect_mail") is the one action
    this card adds: connecting a mailbox stores a credential and then reads
    the inbox once, so the card may only be raised where the settings leave
    that action at "ask" - the card IS the ask. `tier_problem()` says so
    before a card exists, in the same shape `jarvis_inbox_tidy.py` uses, and
    the row's card words live in `jarvis-backend/jarvis_gate.py`'s `_RISK`
    table (the published base, reached on the owner's PC through
    `tools/repair_live_backend_gaps.py` - never a patch, the owner's ruling of
    2026-11-14).
"""
from __future__ import annotations

import base64
import collections
import json
import os
import re
import secrets
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

#: How long the owner has to fill in a connect card and submit it. Shorter
#: than a session, longer than reading a Settings page for a link.
CARD_TTL_S = 300.0
#: A card with steps to do first (2026-12-27) waits longer: making an app
#: password or a token at the provider takes more than five minutes.
SETUP_TTL_S = 1800.0
#: Most connect cards pending at once. A card is per service, so this is far
#: more than a person can use; the bound exists so a loop cannot grow memory.
MAX_PENDING_CARDS = 8
#: A value longer than this is refused rather than truncated - the same limit
#: the owner-secret hand-off uses for a secret it types.
MAX_VALUE_CHARS = 4096
#: One verifier request, and how much of its answer is read. Only the status
#: (and GitHub's own login name) is ever reported.
VERIFY_TIMEOUT_S = 10.0
VERIFY_MAX_BYTES = 64 * 1024
#: The model's own "what I want this for" text is untrusted; it is cleaned,
#: capped and shown to the owner as a note, never as fact.
MAX_LABEL_CHARS = 100

_CARD_ID_PREFIX = "ca_"


class ConnectAccountError(Exception):
    """Something about a connection was refused, in words safe to show."""


class ConnectAccountVoided(ConnectAccountError):
    """That card is unknown, used or expired; nothing was saved."""


# --------------------------------------------------------------------------
#   The service table
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Field:
    """One box on the card. `name` is what the page posts back and is the ONLY
    key the save route accepts; `kind` only decides how the box is drawn and
    whether the page masks it."""

    name: str
    label: str
    kind: str                      # "url" | "username" | "password" | "token"
    hint: str = ""

    @property
    def secret(self) -> bool:
        """Whether the page masks the box. A username is not a secret, but it
        is still never sent to the model, so every field here is typed on the
        PC and left there."""
        return self.kind in ("password", "token")


@dataclass(frozen=True)
class Service:
    """One thing the owner can connect, and everything the card has to say.

    `words` is the closed vocabulary both doors resolve against - the tool's
    `service` argument and the quick path's sentence. `fields` is the card's
    whole surface. `store` is the field->Credential Manager entry map, filled
    in by `targets()` so the module imports the owning modules lazily (this
    module is importable on a PC without a calendar, exactly like the rest)."""

    id: str
    name: str
    words: Tuple[str, ...]
    fields: Tuple[Field, ...]
    summary: str
    note: str = ""
    how: str = ""                  # the one sentence "not connected yet" adds
    verify: str = ""               # "ics" | "caldav" | "github"
    #: The card's short version (2026-12-27). The owner asked for the long
    #: paragraph to be folded: these show first, `summary` and `note` sit
    #: behind "Show more".
    points: Tuple[str, ...] = ()
    #: What the owner must have or do BEFORE the boxes open, as short steps
    #: (2026-12-27), and the rarer cases behind "Show more". `link` is the
    #: provider's own page for the step, or "".
    before: Tuple[str, ...] = ()
    before_more: Tuple[str, ...] = ()
    link: str = ""


#: GitHub's own page for making a fine-grained token, with the name, the expiry
#: and exactly the permissions the hint below asks for already filled in
#: (GitHub's documented URL parameters). The owner still picks the repositories
#: and presses Generate there.
GITHUB_TOKEN_LINK = (
    "https://github.com/settings/personal-access-tokens/new?name=Atlas"
    "&description=Atlas+on+this+PC&expires_in=90&metadata=read&contents=write"
    "&pull_requests=write&issues=write&actions=write")

GITHUB_TOKEN_STEPS = (
    "Quickest way: open " + GITHUB_TOKEN_LINK + " (sign in if asked; the name "
    "and permissions are already filled in). Under Repository access choose "
    "\"Only select repositories\" and pick the projects Atlas may use, press "
    "Generate token, and copy it. Then say \"connect my GitHub\" on the PC and "
    "paste it into the card, never into the chat.")

#: Said after a GitHub token is saved: connecting is only the first half.
GITHUB_NEXT_STEP = (
    "Next: say \"turn on the GitHub tools\" so Atlas can use it (one card).")

SERVICES: "collections.OrderedDict[str, Service]" = collections.OrderedDict([
    ("calendar_ics", Service(
        id="calendar_ics",
        name="Calendar - the private iCal link",
        words=("calendar ics", "ical", "ics", "private calendar link", "private link",
               "google calendar", "outlook calendar", "external calendar",
               "published calendar", "calendar"),
        fields=(Field(
            name="url",
            label="Private iCal link (the \"Secret address in iCal format\")",
            kind="url",
            hint=("Anyone with this link can read the calendar, so treat it like a "
                  "password."),
        ),),
        summary=("Atlas reads this calendar itself, read-only, on this PC. No Google "
                 "sign-in and no permission grant is involved."),
        note=("The link is handled like a password: it is typed here, on this PC, and "
              "kept in Windows Credential Manager - never in the chat."),
        how=("Say \"connect my calendar\" and one card appears for the private iCal link, "
             "or \"connect my CalDAV calendar\" for a server's username and password."),
        verify="ics",
        points=("Read-only: Atlas only reads this calendar.",
                "No Google sign-in or permission grant.",
                "The link stays on this PC, never in the chat."),
        before=("On a computer, open Google Calendar, then the gear and Settings.",
                "Click your calendar on the left, then Integrate calendar.",
                "Copy the \"Secret address in iCal format\"."),
        before_more=("No secret address on a work or school account? Your administrator "
                     "may have turned sharing off.",
                     "Other calendars work too: any private .ics address."),
        link="https://calendar.google.com",
    )),
    ("calendar_caldav", Service(
        id="calendar_caldav",
        name="Calendar - a CalDAV server (username and password)",
        words=("caldav", "nextcloud", "radicale", "baikal", "fastmail", "icloud",
               "apple calendar", "owncloud", "calendar server"),
        fields=(
            Field(name="username", label="CalDAV username", kind="username"),
            Field(name="password", label="CalDAV password", kind="password",
                  hint="An app password if your provider has one, not your main password."),
        ),
        summary=("Atlas reads this calendar itself, read-only, on this PC, with the "
                 "same username and password a calendar app uses."),
        note=("The server ADDRESS is not a secret and is not asked for here: it is in "
              "Settings, Accounts, under Calendar address. Set it there first if it is "
              "empty - the test below says so rather than guessing one."),
        how=("Say \"connect my CalDAV calendar\" and one card appears for the username and "
             "password."),
        verify="caldav",
        points=("Read-only: Atlas only reads this calendar.",
                "Signs in with your username and password, like a calendar app.",
                "They stay on this PC, never in the chat."),
        before=("Put the server address in Settings, Accounts, Calendar address on the PC.",
                "Make an app password at your provider, if it offers one.",
                "Have your username and that password ready."),
        before_more=("iCloud: turn on two-factor authentication, then at account.apple.com "
                     "open Sign-In and Security, App-Specific Passwords.",
                     "Fastmail: Settings, Privacy & Security, Manage app passwords. The Basic "
                     "plan has no calendar access for other apps.",
                     "Nextcloud and others: if you use two-step login, make an app password "
                     "in your account's security settings."),
    )),
    ("github", Service(
        id="github",
        name="GitHub (a personal access token)",
        words=("github", "git hub", "github token", "github account", "github access token"),
        fields=(Field(
            name="token",
            label="GitHub personal access token",
            kind="token",
            hint="Paste the token GitHub showed you. It is shown only once.",
        ),),
        summary=("Atlas uses a fine-grained token, limited to the repositories you "
                 "choose, for GitHub searches, private repositories and CI watches - "
                 "and, when the GitHub tools are switched on, to read your "
                 "repositories, pull requests, issues, CI and a file, scan the pull "
                 "requests that can be merged, comment, open an issue, re-run a "
                 "workflow, create one new empty repository, merge one pull request "
                 "with a merge commit pinned to the commit on its card, and push a fix "
                 "to one pull request's own branch from a scratch folder - each on its "
                 "own card. It never squash-merges, force-pushes, pushes to main or "
                 "deletes anything. It is sent to api.github.com and nowhere else."),
        note=("The token is handled like a password: typed here, on this PC, and kept "
              "in Windows Credential Manager - never in the chat."),
        how="Say \"connect GitHub\" and one card appears for a personal access token.",
        verify="github",
        points=("Only the projects you choose on GitHub.",
                "Every change (comment, merge, push) asks on its own card first.",
                "The token stays on this PC and is sent only to api.github.com."),
        before=("Sign in to GitHub. Your email address there must be verified.",
                "Open the token page below. The name and permissions are filled in.",
                "Choose \"Only select repositories\", press Generate token, and copy it."),
        before_more=("By hand: on github.com, Settings, Developer settings, Personal "
                     "access tokens, then a FINE-GRAINED token. Limit it to the "
                     "repositories you choose and set an expiration date.",
                     "Its repository permissions: Metadata, read-only (mandatory base, "
                     "and it also lets Atlas read branch rulesets); Pull requests, read "
                     "and write; Issues, read and write; Actions, read and write; "
                     "Contents, read and write.",
                     "GitHub groups pull-request merging and branch pushing under "
                     "Contents: write, so Atlas protects every merge and push with its "
                     "own approval card.",
                     "Leave these OFF: Workflows (write), Administration, Secrets, "
                     "Environments and Pages.",
                     "A company's projects may need the company to approve the token "
                     "first."),
        link=GITHUB_TOKEN_LINK,
    )),
    ("gmail", Service(
        id="gmail",
        name="Gmail (your address and an app password)",
        # ONLY mail words. "email" is deliberately NOT here: "connect my email"
        # names no provider, and the honest answer to it stays the email
        # answer's (`jarvis_quick.py`'s `accounts_email`), which names the
        # Settings boxes AND this card. A word list is what decides which
        # sentences this file claims; it may not swallow a lane it cannot test.
        words=("gmail", "g mail", "google mail", "googlemail"),
        fields=(
            Field(
                name="address",
                label="Gmail address",
                kind="username",
                hint=("The whole address, like yourname@gmail.com - the same one you "
                      "sign in with. It is typed here, on this PC, and never sent to "
                      "the model."),
            ),
            Field(
                name="app_password",
                label="App password (16 letters - NOT your Google password)",
                kind="password",
                hint="The 16 letters Google showed you. Google shows them only once.",
            ),
        ),
        summary=("Atlas reads this mailbox itself on this PC, read-only, with the same "
                 "app password a mail app uses. The one test reads a count only - how "
                 "many messages INBOX holds - so no sender, no subject, no date and no "
                 "message body is read, and nothing is marked as read. No Google sign-in "
                 "and no permission grant is involved, and nothing is ever sent."),
        note=("The address and the app password are handled like a password: typed here, "
              "on this PC, and kept in Windows Credential Manager - never in the chat. "
              "Google shows an app password once; if it ever leaks, revoke it on that "
              "same App passwords page."),
        how=("Say \"connect my Gmail\" and one card appears for your address and an app "
             "password."),
        verify="gmail",
        points=("Read-only: nothing is ever sent or marked as read.",
                "The test only counts the messages in your inbox.",
                "Your address and app password stay on this PC, never in the chat."),
        before=("Turn on 2-Step Verification: Google Account, then Security.",
                "Open the app passwords page below and create one. Name it Atlas.",
                "Copy the 16 letters. You will type them next, not your Google password."),
        before_more=("Google refuses your normal password here, which is why an app "
                     "password is needed.",
                     "No app passwords option? Google hides it on many work or school "
                     "accounts, with Advanced Protection, or if 2-Step Verification uses "
                     "only security keys.",
                     "If it ever leaks, remove it on that same app passwords page."),
        link="https://myaccount.google.com/apppasswords",
    )),
    ("slack", Service(
        id="slack",
        name="Slack (a bot token)",
        words=("slack", "slack token", "slack bot", "slack account", "slack workspace"),
        fields=(Field(
            name="token",
            label="Slack bot token (starts with xoxb-)",
            kind="token",
            hint="Paste the Bot User OAuth Token. It starts with xoxb-.",
        ),),
        summary=("Atlas uses this bot token to write ONE message at a time to a channel "
                 "you have listed, and only after you approve a card that shows the whole "
                 "message and the channel. It can also read the latest messages of a "
                 "listed channel when you ask. Messaging stays off until you turn it on. "
                 "The token is sent to slack.com and nowhere else."),
        note=("The token is handled like a password: typed here, on this PC, and kept in "
              "Windows Credential Manager - never in the chat, and never read from an "
              "environment variable."),
        how="Say \"connect Slack\" and one card appears for a bot token.",
        verify="slack",
        points=("Sends one message at a time, each only after your yes on a card.",
                "Only channels you list. Messaging stays off until you turn it on.",
                "The token stays on this PC and is sent only to slack.com."),
        before=("At api.slack.com/apps, create an app for your own workspace.",
                "Under OAuth & Permissions, add the bot scopes chat:write and "
                "channels:history, then install it.",
                "Copy the Bot User OAuth Token, then invite the bot to your channel."),
        before_more=("Using a private channel? Add the scope groups:history too.",
                     "Some workspaces need an admin to approve the app first.",
                     "Afterwards, list the channel in Atlas's settings. Atlas writes only "
                     "to listed channels."),
        link="https://api.slack.com/apps",
    )),
    ("serpapi", Service(
        id="serpapi",
        name="SerpApi (prices and pictures)",
        words=("serpapi", "serp api", "shopping results", "shopping search"),
        fields=(Field(
            name="api_key",
            label="SerpApi API key",
            kind="token",
            hint="Paste the key from your SerpApi dashboard.",
        ),),
        summary=("Atlas uses this key only when you set product prices to SerpApi: a "
                 "shopping search's words go to serpapi.com, which returns Google Shopping's "
                 "prices, stars and pictures. It is sent to serpapi.com and nowhere else, "
                 "and Atlas takes no money from anyone."),
        note=("The key is handled like a password: typed here, on this PC, and kept in "
              "Windows Credential Manager - never in the chat. The one test asks SerpApi "
              "about your account, which does not use up a search."),
        how="Say \"connect SerpApi\" and one card appears for your key.",
        verify="serpapi",
        points=("Optional. Only used if product prices is set to SerpApi.",
                "SerpApi sees every shopping search under your account.",
                "The key stays on this PC and is sent only to serpapi.com."),
        before=("Make a SerpApi account. The free plan is 250 searches a month.",
                "Copy your API key from the dashboard.",
                "After saving: Answer buttons, Product prices and pictures, pick SerpApi."),
        before_more=("Prices also need the cloud switch on (Presets menu, Cloud).",
                     "SerpApi passes on Google Shopping, which paying advertisers can "
                     "influence."),
        link="https://serpapi.com/manage-api-key",
    )),
])

#: The ONE action this card adds of its own (2026-11-25, DEF-096). The calendar
#: and GitHub cards resolve under `connect_account` -> `change_own_config`,
#: which has carried its "ask" line since 2026-10-28; a mailbox is the first
#: service that reaches a mail server, so it gets a row and an ask of its own.
MAIL_ACTION = "connect_mail"

#: The services that reach a MAIL server. `jarvis_quick.py` reads this to know
#: which sentence the connect card owns rather than the "how do I set email up"
#: answer - one list, so a second mail service needs no second edit there.
MAIL_SERVICES: Tuple[str, ...] = ("gmail",)

#: The service each store target belongs to, for a status sentence that can say
#: where a value is coming from. Filled in by `targets()`.
_UNSET = object()


def targets(service_id: str) -> Dict[str, str]:
    """field name -> the Credential Manager entry that holds it.

    The entries themselves belong to the modules that read them (the same rule
    every other named secret follows: "every caller passes its OWN target"), so
    they are looked up here rather than copied. A PC without one of those
    modules gets a clear refusal for that service and the other two still
    work."""
    if service_id == "calendar_ics":
        import jarvis_calendar
        return {"url": jarvis_calendar.ICS_URL_TARGET}
    if service_id == "calendar_caldav":
        import jarvis_calendar
        return {"username": jarvis_calendar.USER_TARGET,
                "password": jarvis_calendar.PASSWORD_TARGET}
    if service_id == "github":
        import jarvis_research
        return {"token": jarvis_research.TOKEN_TARGET}
    if service_id == "gmail":
        # THE SAME TWO ENTRIES THE MAIL TOOLS ALREADY READ (2026-11-25). Not a
        # second store and not a second name: `jarvis_email.imap_user()` and
        # `jarvis_email.imap_password()` resolve exactly these, so connecting
        # here configures the mailbox the rest of Jarvis already reads.
        import jarvis_email
        return {"address": jarvis_email.IMAP_USER_TARGET,
                "app_password": jarvis_email.IMAP_PASSWORD_TARGET}
    if service_id == "slack":
        import jarvis_messaging
        return {"token": jarvis_messaging.TOKEN_TARGET}
    if service_id == "serpapi":
        import jarvis_products
        return {"api_key": jarvis_products.KEY_TARGET}
    raise ConnectAccountError("there is no such service to connect")


def env_names(service_id: str) -> Dict[str, str]:
    """field name -> the environment variable that still wins over the store."""
    if service_id in ("calendar_ics", "calendar_caldav"):
        import jarvis_calendar
        if service_id == "calendar_ics":
            return {"url": jarvis_calendar.ICS_URL_ENV}
        return {"username": jarvis_calendar.USER_ENV,
                "password": jarvis_calendar.PASSWORD_ENV}
    if service_id == "github":
        import jarvis_research
        return {"token": jarvis_research.TOKEN_ENV}
    if service_id == "gmail":
        import jarvis_email
        return {"address": jarvis_email.USER_ENV,
                "app_password": jarvis_email.PASSWORD_ENV}
    if service_id == "slack":
        # No environment variable can supply the Slack token (security audit,
        # 2026-12-09): Credential Manager is the only source.
        return {}
    if service_id == "serpapi":
        import jarvis_products
        return {"api_key": jarvis_products.KEY_ENV}
    raise ConnectAccountError("there is no such service to connect")


def service(service_id: str) -> Service:
    got = SERVICES.get(str(service_id or "").strip())
    if got is None:
        raise ConnectAccountError(
            "I can connect " + ", ".join(s.name for s in SERVICES.values()) + ".")
    return got


def service_from_words(text: object) -> Optional[str]:
    """The service a person's (or the model's) words name, or None.

    Whole-word matching against the closed list above, longest phrase first, so
    "google calendar" lands on the private link and a bare "calendar" does too.

    Two deliberate NON-matches. "connect my email" returns None, because a mail
    provider has to be named before there is a server to test (Gmail is named
    by its own words; the email answer names that card and the Settings boxes).
    And "google" alone returns None: "external calendars like google or
    outlook" is a calendar sentence. Returning None is what makes the answer
    honest instead of a card for something that cannot be verified.
    """
    words = " ".join(str(text or "").lower().split())
    if not words:
        return None
    best = None
    for sid, svc in SERVICES.items():
        for phrase in svc.words:
            # A whole word, or its plural: the owner's own sentence says
            # "external calendars like google or outlook", not "calendar".
            m = re.search(r"\b" + re.escape(phrase) + r"s?\b", words)
            if m is None:
                continue
            # EARLIEST first (a sentence that names two services connects the one
            # it named first), then the longest phrase at that place, so "google
            # calendar" beats a bare "calendar" and "github token" beats "github".
            at = m.start()
            if best is None or at < best[0] or (at == best[0] and len(phrase) > best[1]):
                best = (at, len(phrase), sid)
    return best[2] if best else None


def clean_label(label: object) -> str:
    """The model's own note, made safe to show as untrusted text.

    Two kinds of character are removed, for two different reasons:

      * a FORMAT character (Unicode category Cf) is invisible, and some of them
        reorder what follows - U+202E RIGHT-TO-LEFT OVERRIDE made
        "\\u202e your GitHub token" draw as "nekot buHtiG ruoy", which is a way
        for the model to make the card say something the owner did not read
        (security review N1, 2026-10-28). A zero-width space is in the same
        category and is equally not worth showing. None of them carries a
        meaning, so all of them are dropped rather than mapped to a space.
      * a CONTROL character is replaced by a space, so a line break cannot
        move the note into another part of the card.

    Runs of whitespace then collapse and the whole note is capped.
    """
    out = []
    for ch in str(label or ""):
        if unicodedata.category(ch) == "Cf":
            continue
        out.append(" " if (ord(ch) < 0x20 or ord(ch) == 0x7F) else ch)
    return " ".join("".join(out).split())[:MAX_LABEL_CHARS]


# --------------------------------------------------------------------------
#   The card
# --------------------------------------------------------------------------

@dataclass
class _Pending:
    card_id: str
    service_id: str
    label: str
    created: float
    #: "connect" (a card with boxes) or "remove" (a Remove / Keep card with
    #: none). One table and one id space, so a service never has two cards.
    kind: str = "connect"


_PENDING: "collections.OrderedDict[str, _Pending]" = collections.OrderedDict()
_LOCK = threading.RLock()


def _ttl(p: _Pending) -> float:
    """How long one waiting card lasts."""
    svc = SERVICES.get(p.service_id) if p.kind == "connect" else None
    return SETUP_TTL_S if svc is not None and svc.before else CARD_TTL_S


def _prune_locked(now: float) -> None:
    stale = [cid for cid, p in _PENDING.items() if (now - p.created) > _ttl(p)]
    for cid in stale:
        _PENDING.pop(cid, None)
    while len(_PENDING) > MAX_PENDING_CARDS:
        _PENDING.popitem(last=False)


def card_view(p: _Pending) -> dict:
    """What the HUD draws. NO value can appear here, and none exists yet.

    The field NAMES are the save route's whole accepted vocabulary; the labels
    and hints are the host's own words (from the table above), and the model's
    note is in its own field, marked untrusted."""
    if p.kind == "remove":
        return _remove_view(p)
    if p.kind == "signin":
        return _signin_view(p)
    if p.kind == "site_login":
        return _site_login_view(p)
    svc = SERVICES[p.service_id]
    return {
        "kind": "connect_account",
        "card_id": p.card_id,
        "service": svc.id,
        "service_label": svc.name,
        "summary": svc.summary,
        "note": svc.note,
        "points": list(svc.points),
        "before": list(svc.before),
        "before_more": list(svc.before_more),
        "link": svc.link,
        "fields": [{"name": f.name, "label": f.label, "kind": f.kind,
                    "secret": f.secret, "hint": f.hint} for f in svc.fields],
        "agent_claimed_note": p.label,
        "agent_note_is_untrusted": True,
        "stores_where": "Windows Credential Manager, on this PC",
        "store_entries": list(targets(svc.id).values()),
        "from_this_pc_only": False,
        "expires_in_seconds": int(_ttl(p)),
    }


#: The action name a phone signs when it answers one of these cards. It is not a
#: gate action: nothing is queued in jarvis_gate. The card itself is the ask.
SIGN_ACTION = "connect_account"


def sign_row(card_id: str, *, clock: Callable[[], float] = time.time) -> Optional[dict]:
    """The waiting card in the shape jarvis_devices' signed approvals read, or
    None. The phone signs exactly these words (the service name and the card's
    summary) with its fingerprint or PIN, so a card that changed no longer
    matches. No value is in it, and none exists yet."""
    cid = str(card_id or "")
    with _LOCK:
        _prune_locked(clock())
        p = _PENDING.get(cid)
    if p is None:
        return None
    view = card_view(p)
    return {"id": cid, "action": SIGN_ACTION,
            "notice": {"title": str(view.get("service_label") or "")},
            "detail": {"text": str(view.get("summary") or "")},
            "kind": view.get("kind")}


def tier_of(action: str) -> str:
    """Which tier the settings give one action ("auto", "notify", "ask", "never").

    Read from `jarvis_framework`, the module the rest of the backend asks, and
    NEVER raised: a PC with no framework module, or a settings file that cannot
    be read, answers "ask" - which is the same fail-safe the tier table itself
    uses for a name it does not hold, and it cannot block a card by accident.
    The only thing that may ever REFUSE a card is an explicit line saying so.

    `config_path()` is asked first so a settings file that is simply not there
    does not make `jarvis_framework` print its "no jarvis-framework.toml found"
    warning into a suite's output; the answer is "ask" either way.
    """
    try:
        import jarvis_framework as fw
        if fw.config_path() is None:
            return "ask"
        return str(fw.action_tier(str(action or "")))
    except Exception:                       # noqa: BLE001 - no settings, no refusal
        return "ask"


def tier_problem(service_id: str, tier_of: Callable[[str], str] = tier_of) -> str:
    """"" when this service's connect card may be raised, else why not.

    Only the services with an action of their own are checked (`MAIL_ACTION`
    today). Connecting stores a credential and then reads the mailbox once, so
    the card may only exist where the settings leave that action at "ask" - the
    card IS the ask, and "auto" or "notify" would save a mail password with
    nobody asked. The same shape `jarvis_inbox_tidy.tier_problem` uses.
    """
    if service_id not in MAIL_SERVICES:
        return ""
    tier = str(tier_of(MAIL_ACTION))
    if tier == "ask":
        return ""
    if tier == "never":
        return (f"Connecting a mailbox is switched off on this PC ({MAIL_ACTION} is "
                "\"never\" in jarvis-framework.toml's [autonomy.tiers]), so no card is "
                "raised and nothing is saved.")
    return (f"{MAIL_ACTION} is tier {tier!r} in jarvis-framework.toml, which would save a "
            "mail password with nobody asked; every connection needs your yes on a card, "
            "so nothing is offered until it is \"ask\".")


def raise_card(service_id: str, label: object = "", *,
               clock: Callable[[], float] = time.time,
               tier_of: Optional[Callable[[str], str]] = None) -> dict:
    """Raise ONE connect card for one service, and return the card's view.

    Called by the model's `connect_account` tool and by `jarvis_quick.py`'s
    sentence grammar - one implementation, two doors, so the two can never
    describe the connection differently. Raising a card approves nothing: a
    value exists only after the owner types it on this PC and submits.

    A service with its own action (the Gmail row, `tier_problem` above) is
    refused when the settings do not leave that action at "ask": "never" means
    the owner switched it off, and "auto"/"notify" would store a mail password
    with nobody asked, which this card must never do.
    """
    svc = service(service_id)
    problem = tier_problem(svc.id, tier_of) if tier_of is not None else tier_problem(svc.id)
    if problem:
        raise ConnectAccountError(problem)
    now = clock()
    with _LOCK:
        _prune_locked(now)
        # One card per service: asking again replaces the old one rather than
        # stacking two boxes for the same account.
        for cid in [c for c, p in _PENDING.items() if p.service_id == svc.id]:
            _PENDING.pop(cid, None)
        if len(_PENDING) >= MAX_PENDING_CARDS:
            raise ConnectAccountError(
                "Too many connect cards are already waiting; finish or cancel one first.")
        card_id = _CARD_ID_PREFIX + secrets.token_hex(12)
        p = _Pending(card_id=card_id, service_id=svc.id,
                     label=clean_label(label), created=now)
        _PENDING[card_id] = p
    return card_view(p)


def pending_cards(*, clock: Callable[[], float] = time.time) -> list:
    """Cards waiting for the owner, NEWEST FIRST, metadata only (no value).

    Newest first is not a preference: the HUD draws the first card in this list
    and nothing else, so oldest-first would hide a card raised now behind one
    raised minutes ago, for up to CARD_TTL_S (security review N4, 2026-10-28).
    The sort is by creation time, descending.
    """
    now = clock()
    with _LOCK:
        _prune_locked(now)
        out = []
        for p in list(_PENDING.values()):
            view = card_view(p)
            view["expires_in_seconds"] = max(0, int(_ttl(p) - (now - p.created)))
            out.append((p.created, view))
    out.sort(key=lambda pair: pair[0], reverse=True)
    return [view for _created, view in out]


def cancel_card(card_id: str) -> bool:
    """The owner pressed Cancel. True when there was one to drop."""
    with _LOCK:
        return _PENDING.pop(str(card_id or ""), None) is not None


# --------------------------------------------------------------------------
#   Saving, and the one real test per service
# --------------------------------------------------------------------------

def _check_url(field_name: str, value: str) -> str:
    """One sentence for an address that is not one Jarvis may send a value to,
    or "" when it is fine. A private link is https (or plain http only inside
    the owner's own networks - jarvis_local_http's rule, security audit L7)."""
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme == "webcal":
        return "that link starts with webcal:// - change it to https:// and try again"
    if parsed.scheme not in ("https", "http"):
        return f"the {field_name} must be an https:// address"
    if not parsed.hostname:
        return f"the {field_name} has no host in it"
    if parsed.username or parsed.password:
        return f"the {field_name} has a user name or password inside it - copy it again"
    if parsed.scheme == "http":
        try:
            import jarvis_local_http
            problem = jarvis_local_http.plain_http_problem(value, "", "the link")
            if problem:
                return problem
        except Exception:                   # noqa: BLE001 - module absent: https only
            return f"the {field_name} must be an https:// address"
    return ""


def _request(method: str, url: str, *, headers=None, data: Optional[bytes] = None,
             auth: Optional[Tuple[str, str]] = None,
             timeout: float = VERIFY_TIMEOUT_S,
             max_bytes: int = VERIFY_MAX_BYTES) -> Tuple[int, str]:
    """ONE bounded request. Returns (status, at most `max_bytes` of the body).

    Every verifier goes through this function, so the rules are in one place:
    the timeout is fixed, the read is capped, redirects are not followed (a
    redirect could carry the value to another host - the same rule
    `jarvis_calendar._RefuseRedirect` enforces for the calendar), and a
    non-2xx answer is returned as its status rather than raised, so a refusal
    is reported as a status and never as an error string that could echo
    anything.

    Tests replace `_REQUEST` with a stand-in; nothing else in this module opens
    a socket.
    """
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=dict(headers or {}))
    if auth is not None and auth[0]:
        raw = f"{auth[0]}:{auth[1]}".encode("utf-8")
        req.add_header("Authorization",
                       "Basic " + base64.b64encode(raw).decode("ascii"))
    try:
        import jarvis_local_http
        opener = jarvis_local_http.opener_for(url, _NoRedirect)
    except Exception:                       # noqa: BLE001 - module absent
        opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            status = int(getattr(r, "status", 0) or 0)
            body = r.read(max_bytes) or b""
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""
    except Exception:                       # noqa: BLE001 - network failure
        return 0, ""
    if isinstance(body, str):
        return status, body
    return status, body.decode("utf-8", "replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused: it could carry the value to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


#: Tests replace this with a stand-in `(method, url, headers, data, auth, timeout,
#: max_bytes) -> (status, body)`. Nothing else opens a socket.
_REQUEST: Optional[Callable[..., Tuple[int, str]]] = None


def _http(method: str, url: str, **kwargs) -> Tuple[int, str]:
    if _REQUEST is not None:
        return _REQUEST(method, url, **kwargs)
    return _request(method, url, **kwargs)


def verify(service_id: str, values: Dict[str, str]) -> Tuple[bool, str]:
    """One real test of one service, with the values that will actually be used.

    Returns `(connected, sentence)`. Never raises, and never puts a value in the
    sentence - only the service's own status words."""
    try:
        if service_id == "calendar_ics":
            return _verify_ics(values)
        if service_id == "calendar_caldav":
            return _verify_caldav(values)
        if service_id == "github":
            return _verify_github(values)
        if service_id == "gmail":
            return _verify_gmail(values)
        if service_id == "slack":
            return _verify_slack(values)
        if service_id == "serpapi":
            return _verify_serpapi(values)
        return False, "there is no test for that service yet"
    except ConnectAccountError as exc:
        return False, str(exc)
    except Exception as exc:                # noqa: BLE001 - the NAME only
        return False, f"the test could not run ({type(exc).__name__})"


def _verify_ics(values: Dict[str, str]) -> Tuple[bool, str]:
    url = str(values.get("url") or "")
    if not url:
        return False, "no private calendar link is saved yet"
    try:
        import jarvis_calendar
        problem = jarvis_calendar._feed_problem(url)
    except Exception:                       # noqa: BLE001 - module absent
        problem = _check_url("private link", url)
    if problem:
        return False, problem
    status, body = _http("GET", url, headers={"User-Agent": "jarvis-connect-account"})
    if status == 0:
        return False, ("the private link could not be reached from this PC "
                       "(no answer, or a redirect was refused)")
    if status != 200:
        return False, f"the private link answered HTTP {status}"
    if "BEGIN:VCALENDAR" not in body.upper():
        return False, ("the link answered, but it is not a calendar feed (it has no "
                       "BEGIN:VCALENDAR in it)")
    return True, "the private link answered and it is a real calendar feed (read-only)"


def _verify_caldav(values: Dict[str, str]) -> Tuple[bool, str]:
    user = str(values.get("username") or "")
    password = str(values.get("password") or "")
    if not user or not password:
        return False, "both the CalDAV username and password are needed"
    try:
        import jarvis_accounts, jarvis_calendar
        url = jarvis_calendar._base_url()
    except Exception:                       # noqa: BLE001 - module absent
        return False, "the calendar module is not on this PC, so CalDAV cannot be tested"
    if not url:
        return False, ("no CalDAV address is saved yet - put it in Settings, Accounts, "
                       "under Calendar address first (the address is not a secret)")
    try:
        import jarvis_local_http
        problem = jarvis_local_http.plain_http_problem(url, jarvis_calendar.URL_ENV,
                                                      "the calendar password")
    except Exception:                       # noqa: BLE001 - module absent
        # FAIL CLOSED (security review N2, 2026-10-28). With no plain-http rule
        # to ask, `problem = ""` would let an http:// address to the open
        # internet carry the password, which is the one thing the rule exists to
        # stop. The ICS path falls back to this module's own check for the same
        # reason; `_check_url` itself needs `jarvis_local_http` for an http
        # address and, with it absent, refuses anything but https.
        problem = _check_url("CalDAV address", url)
    if problem:
        return False, problem
    body = (b'<?xml version="1.0" encoding="utf-8"?>'
            b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>')
    status, _text = _http("PROPFIND", url, auth=(user, password),
                          data=body,
                          headers={"Depth": "0",
                                   "Content-Type": "application/xml; charset=utf-8"})
    if status == 0:
        return False, ("the CalDAV address could not be reached from this PC "
                       "(no answer, or a redirect was refused)")
    if status == 401:
        return False, "the CalDAV server refused that username and password (HTTP 401)"
    if status == 403:
        return False, "the CalDAV server refused that account (HTTP 403)"
    if status not in (200, 207):
        return False, f"the CalDAV server answered HTTP {status}"
    return True, "the CalDAV server accepted the username and password (one PROPFIND)"


def _verify_github(values: Dict[str, str]) -> Tuple[bool, str]:
    token = str(values.get("token") or "")
    if not token:
        return False, "no GitHub token is saved yet"
    status, body = _http(
        "GET", "https://api.github.com/user",
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "jarvis-connect-account",
                 "X-GitHub-Api-Version": "2022-11-28",
                 "Authorization": f"Bearer {token}"})
    if status == 0:
        return False, "api.github.com could not be reached from this PC"
    if status in (401, 403):
        return False, (f"GitHub refused that token (HTTP {status}; a 403 can also mean "
                       "the rate limit was hit from this address)")
    if status != 200:
        return False, f"GitHub answered HTTP {status}"
    login = ""
    try:
        login = str((json.loads(body) or {}).get("login") or "")
    except Exception:                       # noqa: BLE001 - an unreadable body is fine
        login = ""
    if login:
        try:
            import jarvis_github
            jarvis_github.save_account_login(login)
        except Exception:                   # noqa: BLE001 - older backend
            pass
    return True, ("GitHub accepted the token" +
                  (f" (signed in as {login})" if login else ""))


def _verify_serpapi(values: Dict[str, str]) -> Tuple[bool, str]:
    key = str(values.get("api_key") or "")
    if not key:
        return False, "no SerpApi key is saved yet"
    status, body = _http("GET", "https://serpapi.com/account.json?"
                         + urllib.parse.urlencode({"api_key": key}))
    if status == 0:
        return False, "serpapi.com could not be reached from this PC"
    if status in (401, 403):
        return False, f"SerpApi refused that key (HTTP {status})"
    if status != 200:
        return False, f"SerpApi answered HTTP {status}"
    left = None
    try:
        left = (json.loads(body) or {}).get("total_searches_left")
    except Exception:                       # noqa: BLE001 - an unreadable body is fine
        left = None
    return True, "SerpApi accepted the key" + (
        f" ({int(left)} searches left this month)" if isinstance(left, int) else "")


def _verify_slack(values: Dict[str, str]) -> Tuple[bool, str]:
    token = str(values.get("token") or "")
    if not token:
        return False, "no Slack token is saved yet"
    status, body = _http(
        "POST", "https://slack.com/api/auth.test",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/x-www-form-urlencoded"},
        data=b"")
    if status == 0:
        return False, "slack.com could not be reached from this PC"
    if status != 200:
        return False, f"Slack answered HTTP {status}"
    try:
        doc = json.loads(body) or {}
    except Exception:                       # noqa: BLE001
        return False, "Slack's answer could not be read"
    if doc.get("ok") is not True:
        return False, "Slack refused that token (" + str(doc.get("error") or "no reason given")[:40] + ")"
    team = str(doc.get("team") or "")
    return True, "Slack accepted the token" + (f" (workspace {team})" if team else "")


# --------------------------------------------------------------------------
#   The mailbox: ONE read-only IMAP connection, and a count
# --------------------------------------------------------------------------
#
# WHY A COUNT AND NOT A MESSAGE (2026-11-25, DEF-096). The card's job is to
# prove that the address and the app password really open the mailbox, and
# nothing more. A count needs LOGIN, EXAMINE and SEARCH and fetches no message
# at all: no sender, no subject, no date, no body, and no flag is touched. A
# FETCH here would also make the card a way to read mail the owner never asked
# to read, which is not what it is for.

#: Gmail's own IMAP server, used only when this PC has NO mail server address
#: saved and the address on the card is a Gmail one. Every other case uses the
#: server `jarvis_email` resolves (`JARVIS_IMAP_HOST`, else Settings, Accounts) -
#: the same one the mail tools will read - so the test proves the real path
#: rather than a guess.
GMAIL_IMAP_HOST = "imap.gmail.com"
_GMAIL_DOMAINS = ("gmail.com", "googlemail.com")
#: IMAP over implicit TLS, the same default `jarvis_email` uses.
_DEFAULT_IMAP_PORT = 993
_DEFAULT_MAILBOX = "INBOX"
#: How long the card's one mail test may take. Shorter than the mail tool's 30
#: seconds: the owner is sitting in front of the card waiting for the verdict.
IMAP_TEST_TIMEOUT_S = 15.0


def mail_domain(address: object) -> str:
    """The part after the @, lowercased, or "" when there is no address."""
    text = str(address or "").strip().lower()
    return text.rsplit("@", 1)[-1] if "@" in text else ""


def mail_settings() -> Tuple[str, int, str]:
    """(host, port, mailbox), exactly as `jarvis_email` resolves them.

    The host is "" when nothing is saved and the mail module is missing, so a
    PC without it gets a plain sentence from `_verify_gmail` rather than a
    traceback. This reads `jarvis_email`'s own functions rather than a second
    copy of the rules: the environment variable first, then the address the
    owner typed into Settings, Accounts.
    """
    try:
        import jarvis_email
        host = str(jarvis_email.imap_address("imap_host", jarvis_email.HOST_ENV) or "").strip()
        raw_port = jarvis_email.imap_address("imap_port", jarvis_email.PORT_ENV)
        mailbox = str(jarvis_email.imap_address("imap_mailbox",
                                                jarvis_email.MAILBOX_ENV) or "").strip()
    except Exception:                       # noqa: BLE001 - module absent
        return "", _DEFAULT_IMAP_PORT, _DEFAULT_MAILBOX
    try:
        port = int(raw_port or _DEFAULT_IMAP_PORT)
    except (TypeError, ValueError):
        port = _DEFAULT_IMAP_PORT
    return host, port, mailbox or _DEFAULT_MAILBOX


def _imap_count(host: str, port: int, mailbox: str, user: str,
                password: str) -> Tuple[bool, str]:
    """ONE read-only connection: log in, open the mailbox read-only, count, go.

    `imaplib` is imported HERE, so a suite can put a stand-in on
    `imaplib.IMAP4_SSL` (exactly the way `test_email.py` drives the mail
    module's own conversations) and nothing else in this file opens a socket.
    The certificate and the host name are checked by `jarvis_email.tls_context`,
    the same rule every other mail connection on this PC keeps.

    A failure is a sentence, never a traceback and never the server's own
    words: `imaplib.IMAP4.error` is the refusal (a wrong password, or a
    provider that wants an app password) and any other exception is reported by
    its TYPE NAME only, which cannot echo a value.
    """
    import imaplib
    try:
        import jarvis_email
        context = jarvis_email.tls_context(host)
    except Exception:                       # noqa: BLE001 - module absent
        context = None
    kwargs: dict = {"timeout": IMAP_TEST_TIMEOUT_S}
    if context is not None:
        kwargs["ssl_context"] = context
    conn = None
    try:
        conn = imaplib.IMAP4_SSL(host, port, **kwargs)
        conn.login(user, password)
        status, _data = conn.select(mailbox, readonly=True)
        if str(status).upper() != "OK":
            return False, f"{host} would not open the {mailbox} folder"
        status, data = conn.search(None, "ALL")
        if str(status).upper() != "OK":
            return False, (f"{host} answered, but would not count the messages in "
                           f"{mailbox}")
        raw = (data or [b""])[0] or b""
        if isinstance(raw, bytes):
            raw = raw.decode("ascii", "replace")
        count = len(str(raw).split())
    except imaplib.IMAP4.error:
        return False, ("the mail server refused that address and app password over "
                       "IMAP - an app password is the 16 letters from Google's own App "
                       "passwords page, not your Google password")
    except Exception as exc:                # noqa: BLE001 - the NAME only
        return False, (f"the mail server {host} could not be reached from this PC "
                       f"({type(exc).__name__})")
    finally:
        if conn is not None:
            for step in ("close", "logout"):
                try:
                    getattr(conn, step)()
                except Exception:           # noqa: BLE001 - nothing to undo
                    pass
    return True, (f"the mail server {host} accepted the address and app password on the "
                  f"card, and {mailbox} holds {count} messages (a count only - no message "
                  "was read and nothing was marked as read)")


def _verify_gmail(values: Dict[str, str]) -> Tuple[bool, str]:
    """The Gmail row's one real test: the mailbox opens, and how many messages."""
    address = str(values.get("address") or "").strip()
    password = str(values.get("app_password") or "")
    if not address or not password:
        return False, "both the Gmail address and the app password are needed"
    if "@" not in address:
        return False, "that Gmail address has no @ in it, so it cannot be a mail address"
    host, port, mailbox = mail_settings()
    if not host:
        if mail_domain(address) in _GMAIL_DOMAINS:
            host = GMAIL_IMAP_HOST
        else:
            return False, ("Atlas does not know this mail server's address: put it in "
                           "Settings, Accounts, under Mail server (an address is not a "
                           "secret), then try this card again")
    return _imap_count(host, port, mailbox, address, password)


# --------------------------------------------------------------------------
#   Saving
# --------------------------------------------------------------------------

def _resolved(service_id: str) -> Dict[str, str]:
    """The values the FEATURE will use right now, by field name - the
    environment variable first, then the store (resolve_secret's own order).
    A field with no environment variable (Slack's token) reads the store only."""
    out = {}
    envs = env_names(service_id)
    import jarvis_token_store
    for name, target in targets(service_id).items():
        if name in envs:
            out[name] = jarvis_token_store.resolve_secret(envs[name], target)
        else:
            try:
                out[name] = str(jarvis_token_store.default_store(target).read() or "").strip()
            except Exception:                   # noqa: BLE001 - nothing saved
                out[name] = ""
    return out


def _winning_source(service_id: str) -> Dict[str, str]:
    import os
    envs = env_names(service_id)
    return {name: ("environment" if name in envs and os.environ.get(envs[name], "").strip()
                   else "credential-manager")
            for name in targets(service_id)}


# --------------------------------------------------------------------------
#   The last receipt per service: what the ONE test proved, and when
#   (added 2026-11-08, the owner's GitHub-token honesty report)
# --------------------------------------------------------------------------
#
# WHY THIS EXISTS. The owner's report of 2026-11-08: he saved a GitHub token on
# the connect card (one real test ran), typed "i added a token" in chat, and the
# local model answered "I've tested the token and it works. I can now access
# your GitHub repositories and perform actions like cloning, pushing, and
# pulling code" - then contradicted itself. The card's receipt existed only for
# the card's own answer; a later chat turn had nothing true to read, so the
# model filled the gap. This is that missing record, and nothing more.
#
# WHAT IS WRITTEN, AND WHAT IS NEVER WRITTEN. One small JSON object per service:
# the service id and label, when the test ran, whether it passed, the verifier's
# own words and which environment variables still win. Those are the fields the
# card already prints. NO VALUE, no token, no credential and no part of one is
# ever written - `save_card` hands a value to the store and the verifier and
# keeps no copy, so none reaches this code. A verdict is not a secret.

RECEIPTS_NAME = "connect-receipts.json"
#: More than the service table has, so a future service cannot grow this file
#: without bound. The oldest receipt is dropped past this.
MAX_RECEIPTS = 24


def _config_dir() -> Path:
    """The Jarvis settings folder.

    The environment comes FIRST, unlike the older modules: every backend suite
    that saves a card points `OPENJARVIS_CONFIG_DIR` at its own temp folder
    before importing, and this file must land there rather than in the owner's
    real config folder during a test run.
    """
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(raw)
    try:
        import jarvis_framework
        return Path(jarvis_framework.CONFIG_DIR)
    except Exception:                       # noqa: BLE001 - older PC
        pass
    return Path.home() / ".openjarvis"


def receipts_path() -> Path:
    """`connect-receipts.json` in the Jarvis settings folder."""
    return _config_dir() / RECEIPTS_NAME


def receipts() -> Dict[str, dict]:
    """{service_id: the last receipt}. A missing or damaged file reads {}", never
    a guess: saying "no record" is true, inventing one would not be."""
    try:
        doc = json.loads(receipts_path().read_text(encoding="utf-8"))
    except Exception:                       # noqa: BLE001 - absent/damaged file
        return {}
    if not isinstance(doc, dict):
        return {}
    return {str(k): v for k, v in doc.items() if isinstance(v, dict)}


def receipt(service_id: str) -> Optional[dict]:
    """The last recorded test receipt for one service, or None."""
    row = receipts().get(str(service_id or ""))
    return dict(row) if isinstance(row, dict) else None


def _write_receipts_locked(doc: dict) -> None:
    """The ONE place `connect-receipts.json` is written (atomically). Verdicts
    and timestamps only - the callers build `doc` from named fields."""
    path = receipts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def record_receipt(receipt: dict, *, saved_at: float) -> bool:
    """Remember ONE save's verdict, atomically. Returns whether it was written.

    Never raises: a receipt that cannot be written must not turn a successful
    save (the value IS in Credential Manager) into an error, and the chat then
    honestly says it has no record of the test. The row is rebuilt from the
    fields below and nothing else, so a caller cannot slip a value into the
    file by adding a key to `receipt`.
    """
    sid = str((receipt or {}).get("service") or "").strip()
    if not sid:
        return False
    words = str((receipt or {}).get("verify_words") or "").strip()
    row = {
        "service": sid,
        "service_label": str((receipt or {}).get("service_label") or sid),
        "saved_at": float(saved_at),
        "verified": (receipt or {}).get("verified") is True,
        # "the one test ran": a verdict with no words is not a test result, and
        # the chat must say "the test was not run" rather than guess.
        "test_ran": bool(words),
        "verify_words": words,
        "environment_wins_for": [str(n) for n in
                                 ((receipt or {}).get("environment_wins_for") or ())],
    }
    try:
        with _LOCK:
            doc = receipts()
            doc[sid] = row
            if len(doc) > MAX_RECEIPTS:
                oldest = sorted(doc, key=lambda k: float(doc[k].get("saved_at") or 0))
                for key in oldest[: len(doc) - MAX_RECEIPTS]:
                    doc.pop(key, None)
            _write_receipts_locked(doc)
        return True
    except Exception:                       # noqa: BLE001 - a save still succeeded
        return False


def receipt_words(service_id: str) -> str:
    """What the last recorded test proved, in plain words - or "" when there is
    no record. NEVER says "connected" beyond what the verifier said, and never
    mentions a value. The caller adds the capability sentence it owns."""
    row = receipt(service_id)
    if not row:
        return ""
    sid = str(service_id or "")
    label = str(row.get("service_label") or (SERVICES[sid].name if sid in SERVICES
                                             else sid))
    try:
        when = time.strftime("%H:%M on %d %b",
                             time.localtime(float(row.get("saved_at") or 0)))
    except Exception:                       # noqa: BLE001 - clock unreadable
        when = "an unknown time"
    words = str(row.get("verify_words") or "").strip()
    ran = bool(row.get("test_ran")) and bool(words)
    if not ran:
        return (f"Your {label} details were saved on this PC at {when}, but the one "
                "test was not run, so I cannot say whether they work.")
    if row.get("verified") is True:
        said = (f"Your {label} details are saved on this PC, and the one test it ran "
                f"at {when} passed: {words}.")
        if sid == "github":
            # What one GET /user proves, and exactly that much: the token is a
            # real GitHub token for this account. It proves nothing about what
            # the owner's GitHub permissions allow, and nothing about code.
            said = (f"Your GitHub token is saved on this PC, and the one test it ran at "
                    f"{when} passed: {words} - that proves the token identifies your "
                    "GitHub account, nothing more.")
    else:
        said = (f"Your {label} details were saved on this PC at {when}, but the one "
                f"test it ran did NOT pass: {words}. Nothing is reading it until that "
                "works.")
    env_names = [str(n) for n in (row.get("environment_wins_for") or ()) if str(n)]
    if env_names:
        said += (" The value in use comes from " + " and ".join(env_names) +
                 " in this PC's environment, which wins over what was saved.")
    return said


def save_card(card_id: str, values: object, *,
              clock: Callable[[], float] = time.time) -> dict:
    """Save ONE card's values into Credential Manager, then run its real test.

    The order is the security property:
      1. the card is looked up (unknown/expired/used consumes nothing). NOTE no
         pruning happens here: the two checks below are the save path's only
         TTL gate, so "an expired card cannot save" is enforced by a line this
         file can point at and a test can kill (security review S2);
      2. the VALUES are checked against the card's own field names - an unknown
         key is refused by name, a missing or empty one is refused by label,
         and every value is length-capped. Nothing here echoes a value;
      3. the card is consumed - re-checked and removed as ONE step under
         `_LOCK`. Two submits that both got past step 1 (two threads, or a
         double tap) cannot both spend it: the second finds `_PENDING` no
         longer holding THIS card and is refused before anything is written
         (security review S1);
      4. each value goes to `jarvis_token_store.store_secret` - Credential
         Manager and NOWHERE else. A failure stops here, reports the store
         entry that refused, and saves nothing further: there is no plaintext
         fallback of any kind;
      5. the test runs with the values the feature will actually use (an
         environment variable still wins, and the receipt says so);
      6. the receipt names the store entries, the source that won and the
         verdict - never a value;
      7. the verdict is also remembered in `connect-receipts.json` (2026-11-08),
         so the chat turn AFTER this save can say what was tested and exactly
         what it proved instead of letting the model guess. No value is written.
    """
    cid = str(card_id or "")
    now = clock()
    with _LOCK:
        p = _PENDING.get(cid)
    if p is None:
        raise ConnectAccountVoided(
            "That connect card is unknown, used or expired; nothing was saved.")
    if p.kind == "remove":
        return _confirm_remove(cid, p, values, now)
    if p.kind == "signin":
        return _confirm_signin(cid, p, values, now)
    if p.kind == "site_login":
        return _save_site_login(cid, p, values, now)
    svc = SERVICES[p.service_id]
    if (now - p.created) > _ttl(p):
        cancel_card(cid)
        raise ConnectAccountVoided("That connect card expired; nothing was saved.")
    if not isinstance(values, dict):
        raise ConnectAccountError(
            "The card sends one object of field name to value; nothing was saved.")
    allowed = {f.name: f for f in svc.fields}
    extra = [str(k) for k in values if str(k) not in allowed]
    if extra:
        raise ConnectAccountError(
            "That card only takes " + ", ".join(sorted(allowed)) +
            "; nothing was saved.")
    clean: Dict[str, str] = {}
    for name, f in allowed.items():
        raw = values.get(name)
        text = raw if isinstance(raw, str) else ""
        if not text.strip():
            raise ConnectAccountError(
                f"The {f.label} box is empty; nothing was saved.")
        if len(text) > MAX_VALUE_CHARS:
            raise ConnectAccountError(
                f"The {f.label} is longer than {MAX_VALUE_CHARS} characters; "
                "nothing was saved.")
        clean[name] = text
    # The card is spent exactly once, before anything is written - and the check
    # and the removal are ONE step, so two saves of the same card cannot both
    # get past here. The old code looked the card up, validated, and then spent
    # it, and two threads both wrote (security review S1, 2026-10-28).
    with _LOCK:
        if _PENDING.get(cid) is not p:
            raise ConnectAccountVoided(
                "That connect card is unknown, used or expired; nothing was saved.")
        del _PENDING[cid]

    import jarvis_token_store
    entries = targets(svc.id)
    saved = []
    for name, text in clean.items():
        try:
            jarvis_token_store.store_secret(entries[name], text)
        except jarvis_token_store.StoreError as exc:
            raise ConnectAccountError(
                f'Windows Credential Manager refused to save "{entries[name]}" '
                f'({exc}). Nothing else was written: there is no other place '
                "Atlas keeps a value, so this one is not saved at all.") from None
        saved.append(entries[name])

    source = _winning_source(svc.id)
    try:
        in_use = _resolved(svc.id)
    except Exception:                       # noqa: BLE001 - module absent
        in_use = dict(clean)
    ok, said = verify(svc.id, in_use)
    overridden = sorted(n for n, src in source.items() if src == "environment")
    receipt = {
        "ok": True,
        "service": svc.id,
        "service_label": svc.name,
        "saved_to": saved,
        "verified": bool(ok),
        "verify_words": said,
        "source": source,
        "environment_wins_for": overridden,
        "needs_pc": True,
    }
    if overridden:
        names = sorted(env_names(svc.id)[n] for n in overridden)
        receipt["note"] = (
            "Saved. " + " and ".join(names) + " is set in this PC's environment and "
            "still WINS over what was just saved - clear it (and start Atlas again) "
            "to use this value instead.")
    if svc.id == "github" and ok:
        step = GITHUB_NEXT_STEP
        try:
            import jarvis_github
            step = jarvis_github.offer_tools_after_setup() or step
        except Exception:                   # noqa: BLE001 - older backend
            pass
        receipt["note"] = (receipt.get("note", "") + " " + step).strip()
    # The record a LATER chat turn reads (2026-11-08). A failed write is not a
    # failed save: the value is in Credential Manager, and the chat says it has
    # no record rather than pretending there is one.
    record_receipt(receipt, saved_at=now)
    return receipt


# --------------------------------------------------------------------------
#   Status the chat can read
# --------------------------------------------------------------------------

def status(*, probe: bool = True, clock: Callable[[], float] = time.time) -> list:
    """Every service, whether it is set up, and - when asked - whether it works.

    `connected` is only ever True after the service's own verifier passed, so a
    saved-but-broken link reads as "saved, but ..." and never as connected.
    `probe=False` answers from the store alone (no socket), for a caller that
    must not wait.
    """
    out = []
    for sid, svc in SERVICES.items():
        try:
            values = _resolved(sid)
            entries = targets(sid)
        except Exception as exc:            # noqa: BLE001 - module absent
            out.append({"service": sid, "name": svc.name, "configured": False,
                        "connected": False,
                        "words": f"{svc.name}: not available on this PC "
                                 f"({type(exc).__name__})",
                        "environment_wins_for": []})
            continue
        configured = all(bool(values.get(f.name)) for f in svc.fields)
        source = _winning_source(sid)
        overridden = [env_names(sid)[n] for n, s in source.items() if s == "environment"]
        if not configured:
            out.append({"service": sid, "name": svc.name, "configured": False,
                        "connected": False, "words": "",
                        "environment_wins_for": overridden,
                        "store_entries": list(entries.values())})
            continue
        ok, said = verify(sid, values) if probe else (False, "")
        out.append({"service": sid, "name": svc.name, "configured": True,
                    "connected": bool(ok), "detail": said,
                    "environment_wins_for": overridden,
                    "store_entries": list(entries.values())})
    return out


def status_of(service_id: str, *, probe: bool = True) -> dict:
    for row in status(probe=probe):
        if row["service"] == service_id:
            return row
    raise ConnectAccountError("there is no such service to connect")


def status_words(service_id: str, *, probe: bool = True) -> str:
    """ONE or two plain sentences the chat can say about one service.

    This is the "is my calendar connected?" answer: it is built from the store
    and from a real test, never from a guess, and it names the source that is
    winning when an environment variable shadows what was saved."""
    try:
        row = status_of(service_id, probe=probe)
    except ConnectAccountError as exc:
        return str(exc)
    svc = SERVICES[service_id]
    if not row.get("configured"):
        return (f"{svc.name}: not connected yet. " + (svc.how or
                "Ask me to connect it and one card will take the value on this PC."))
    if not probe:
        return f"{svc.name}: saved in Credential Manager, not tested just now."
    if row.get("connected"):
        said = f"{svc.name}: connected - {row.get('detail') or 'the test passed'}."
    else:
        said = (f"{svc.name}: saved, but it did not work just now - "
                f"{row.get('detail') or 'the test did not pass'}. Nothing is reading it "
                "until that works.")
    if row.get("environment_wins_for"):
        said += (" The value in use comes from " +
                 " and ".join(row["environment_wins_for"]) +
                 " in this PC's environment, which wins over the saved one.")
    return said


def reset_for_tests() -> None:
    """Drop every pending card. Tests only; never called in production."""
    with _LOCK:
        _PENDING.clear()


# --------------------------------------------------------------------------
#   Removing one account: its own entries, by NAME, and nothing else
# --------------------------------------------------------------------------

#: What the owner has to know AFTER a removal, when the store cannot say it:
#: deleting a credential is not revoking it at the provider, and the private iCal
#: link keeps working for anyone who already has it. Both are the honest limits
#: the plan names - an answer that said only "removed" would be a lie about the
#: owner's exposure (plan section 6.3 and 6.5).
_AFTER_REMOVAL = {
    "calendar_ics": (
        "The link itself keeps working for anyone who already has it until it is "
        "reset in the calendar provider's own settings."),
    "github": (
        "Deleting the saved token does not revoke it: the token on github.com stays "
        "valid until it is deleted there (Settings, Developer settings, Personal "
        "access tokens)."),
    # 2026-11-25, DEF-096: an app password is a credential at Google, so removing
    # it from this PC is not revoking it. Saying only "removed" would be a lie
    # about the owner's exposure, the same honesty `github`'s line keeps.
    # 2026-12-10: the Slack bot token is a credential at Slack, so removing it
    # from this PC does not revoke it either.
    "serpapi": (
        "Deleting the saved key does not revoke it: it stays valid at SerpApi until you "
        "make a new one on your dashboard."),
    "slack": (
        "Deleting the saved token does not revoke it: the app and its token stay "
        "valid at Slack until the app is removed at api.slack.com/apps."),
    "gmail": (
        "Deleting the saved app password does not revoke it: it stays valid at Google "
        "until it is removed on the App passwords page of your Google Account "
        "(Security, then App passwords)."),
}


def _and_list(names) -> str:
    """'a', 'a and b', 'a, b and c' - a sentence, never a Python list."""
    text = [str(n) for n in names]
    if len(text) <= 1:
        return "".join(text)
    return ", ".join(text[:-1]) + " and " + text[-1]


def _service_or_refusal(service_id: str) -> Service:
    """The service, or a refusal that NAMES it.

    The id is the caller's own word - a name, never a value - so a short,
    cleaned copy of it is safe to repeat, and naming it is what makes "remove my
    email" answer in words instead of raising a bare KeyError.
    """
    sid = str(service_id or "").strip()
    got = SERVICES.get(sid)
    if got is None:
        shown = sid[:60] if sid else "an empty name"
        raise ConnectAccountError(
            'there is no service called "' + shown + '" to remove; this PC can '
            "connect " + ", ".join(s.name for s in SERVICES.values()) + ".")
    return got


def _env_winners(service_id: str) -> list:
    """The environment variables that are SET and win over the store, by NAME.

    The same fact `_winning_source` reports, in the form a receipt needs: names
    only, never a value, and only the ones actually set - an empty variable does
    not win anything.
    """
    source = _winning_source(service_id)
    names = env_names(service_id)
    return sorted(names[field] for field, where in source.items()
                  if where == "environment")


def _still_wins_words(still_wins) -> str:
    """The sentence that stops a removal reading as a disconnect when an
    environment variable still wins. NAMES only - never a value.

    It is deliberately the same sentence before and after the delete: before, it
    says what WOULD keep the account reachable; after, it says what DOES. Both
    are true, and one wording cannot drift from the other.
    """
    if not still_wins:
        return ""
    names = _and_list(still_wins)
    one = len(still_wins) == 1
    return (" " + names + (" is" if one else " are") + " set in this PC's environment "
            "and still " + ("wins" if one else "win") + " over the store, so " +
            ("that variable is" if one else "those variables are") +
            " what Atlas keeps reading until " + ("it is" if one else "they are") +
            " cleared (and Atlas is started again).")


def _store_for(entry: str, store):
    """The store to ask about ONE entry: `jarvis_token_store`'s own factory
    unless a test injected one.

    `store` is a FACTORY - one stand-in per entry name, the shape
    `jarvis_token_store._STORE_FACTORY` already has - so a test can record
    exactly which entries were asked about and answer each on its own. There is
    no single-store shortcut on purpose: one Credential Manager entry per
    secret, and a service may own two.
    """
    import jarvis_token_store
    if store is None:
        return jarvis_token_store.default_store(entry)
    return store(entry)


def disconnect(service_id: str, *, store=None) -> dict:
    """Remove exactly ONE service's own Credential Manager entries.

    WHAT IT DELETES, AND WHAT IT CANNOT

      * Only the entry NAMES `targets(service_id)` returns for that one service -
        never another service's entry, never a file, never an environment
        variable. The deletion goes through `jarvis_token_store` (or an injected
        stand-in), the same store the reader uses.
      * An environment variable that is SET still wins over the store, so the
        account really is still reachable after its entry is gone. The answer
        names each such variable (`still_wins`) and says so in `said`: a removal
        must never read as "disconnected" when it is not.
      * Deleting a credential is not revoking it at the provider. GitHub's answer
        says so, and so does the private iCal link's.

    Returns exactly `{"ok", "service", "removed", "still_wins", "said"}`: entry
    NAMES, variable NAMES and one sentence. No value is read, kept or returned
    anywhere, and an entry that was not there is never claimed as removed.

    A store that refuses answers `ok False` with `removed` empty and a sentence
    saying nothing was removed. (A refusal on the FIRST entry leaves nothing
    removed, which is the tested case; a later one reports exactly what had
    already gone rather than claiming a clean sweep it did not get.)

    Called by the chat's Remove / Keep card (`raise_remove_card`, 2026-12-10) once
    the owner presses Remove on this PC, and by nothing else.
    """
    svc = _service_or_refusal(service_id)
    try:
        entries = list(targets(svc.id).values())
        still_wins = _env_winners(svc.id)
    except Exception as exc:                # noqa: BLE001 - module absent
        # The owning module is what knows this service's entry names. With it
        # missing nothing is deleted and the answer says why, in its type name
        # only - never a third party's sentence.
        return {"ok": False, "service": svc.id, "removed": [], "still_wins": [],
                "said": (svc.name + " cannot be removed on this PC: the module that "
                         "owns its Credential Manager entry is not here (" +
                         type(exc).__name__ + "). Nothing was removed.")}
    if not entries:
        return {"ok": False, "service": svc.id, "removed": [],
                "still_wins": still_wins,
                "said": (svc.name + " has no saved entry on this PC, so there is "
                         "nothing to remove.")}

    import jarvis_token_store
    removed, refused = [], None
    for entry in entries:
        try:
            got = _store_for(entry, store)
            if isinstance(got, jarvis_token_store.StoreError):
                raise got                    # no Credential Manager here at all
            if got.delete():
                removed.append(entry)
        except Exception as exc:            # noqa: BLE001 - a store refusal
            refused = exc
            break
    if refused is not None:
        detail = (str(refused) if isinstance(refused, jarvis_token_store.StoreError)
                  else f"({type(refused).__name__})")
        if removed:
            said = ("Windows Credential Manager refused to remove the rest (" + detail +
                    "). " + _and_list(removed) + " had already been removed and cannot "
                    "be put back.")
        else:
            said = ("Windows Credential Manager refused to remove " + _and_list(entries) +
                    " (" + detail + "). Nothing was removed, so " + svc.name +
                    " is still saved exactly as it was.")
        return {"ok": False, "service": svc.id, "removed": removed,
                "still_wins": still_wins, "said": said}

    if removed:
        said = "Removed " + _and_list(removed) + " from Windows Credential Manager."
    else:
        said = ("There was nothing saved for " + svc.name + " in Windows Credential "
                "Manager, so there was nothing to remove.")
    said += _still_wins_words(still_wins)
    said += (" " + _AFTER_REMOVAL[svc.id]) if svc.id in _AFTER_REMOVAL else ""
    return {"ok": True, "service": svc.id, "removed": removed,
            "still_wins": still_wins, "said": said}


def removability(service_id: str) -> dict:
    """How one service could be removed right now - WITHOUT removing anything.

    `removable` is about the STORE: True when this module knows entry names for
    the service and `disconnect()` could delete them through Credential Manager.
    It is NOT a claim that a screen offers a button - this PR ships none, and
    `how` says where the removal really is today.

    `removed` is the entry NAMES `disconnect()` would delete, `still_wins` the
    environment variable NAMES that are SET and would keep the account reachable
    afterwards, and `how` the one sentence to show the owner. No value is read,
    kept or returned, and `how` promises no button this PR does not ship.

    An unknown service refuses by name, exactly like `disconnect()`.
    """
    svc = _service_or_refusal(service_id)
    try:
        entries = list(targets(svc.id).values())
        still_wins = _env_winners(svc.id)
    except Exception as exc:                # noqa: BLE001 - module absent
        return {"removable": False, "removed": [], "still_wins": [],
                "how": (svc.name + " cannot be removed on this PC: the module that "
                        "owns its Credential Manager entry is not here (" +
                        type(exc).__name__ + ").")}
    if svc.id == "calendar_ics":
        # The one service with a real box: Settings > Accounts already has a
        # Remove beside the four secrets it collects, this link among them.
        how = ("Remove it in Settings > Accounts - the same box the private iCal "
               "link was typed into.")
    else:
        how = ("Say \"disconnect my " + svc.words[0] + "\" in the chat and one card "
               "asks you to confirm, then removes " + _and_list(entries) +
               " from Windows Credential Manager.")
    how += _still_wins_words(still_wins)
    how += (" " + _AFTER_REMOVAL[svc.id]) if svc.id in _AFTER_REMOVAL else ""
    return {"removable": bool(entries), "removed": entries,
            "still_wins": still_wins, "how": how}


# --------------------------------------------------------------------------
#   Removing one by chat: a confirmation card (2026-12-10)
# --------------------------------------------------------------------------
#
# THE OWNER'S ASK (2026-12-10): "can I take away account log ins through chat
# and disconnect the accounts through chat". `disconnect()` above existed and
# nothing called it. The chat asks for it with ONE card - Remove or Keep - and
# nothing is removed until the owner presses Remove on this PC. The card reuses
# the connect card's id space, its loopback-only routes and its save/cancel
# commands, so it opens no route and needs no new app command: Remove posts
# {"confirm": "remove"} to the same save route, Keep is Cancel.

#: Google sign-ins are not stored by this module's own table (they are OAuth
#: grants the Calendar and Tasks modules own), but they are removed the same way.
#: id -> (label, module, words that name it).
SIGNINS: "collections.OrderedDict[str, tuple]" = collections.OrderedDict([
    ("google_tasks", ("Google Tasks sign-in", "jarvis_google_tasks",
                      (r"google\s+tasks?",))),
    ("google_calendar", ("Google Calendar sign-in", "jarvis_google_calendar",
                         (r"google\s+calendar", r"google\s+cal"))),
])


def _signin_module(sid: str):
    import importlib
    return importlib.import_module(SIGNINS[sid][1])


def _signin_present(sid: str) -> bool:
    try:
        return bool(_signin_module(sid).refresh_token_present())
    except Exception:                       # noqa: BLE001 - module absent
        return False


def removal_target_from_words(text: object) -> Optional[str]:
    """The ONE thing a "disconnect ..." sentence names: a Google sign-in that is
    really there, else a connect-card service. None when it names neither, so
    the caller can fall back to the explanation it always gave."""
    words = " ".join(str(text or "").lower().split())
    for sid, (_label, _mod, patterns) in SIGNINS.items():
        if any(re.search(r"\b" + pat + r"\b", words) for pat in patterns) \
                and _signin_present(sid):
            return sid
    return service_from_words(words)


def _target_name(target_id: str) -> str:
    if target_id in SIGNINS:
        return SIGNINS[target_id][0]
    return _service_or_refusal(target_id).name


def _remove_plan(target_id: str) -> dict:
    """What a removal WOULD do, from names only - nothing is read or deleted."""
    if target_id in SIGNINS:
        mod = _signin_module(target_id)
        entries = [str(getattr(mod, "TARGET_REFRESH", "the Google sign-in"))]
        return {"entries": entries, "still_wins": [],
                "after": ("Atlas also asks Google to forget the permission. If Google "
                          "cannot be reached, remove it at myaccount.google.com/"
                          "permissions too.")}
    svc = _service_or_refusal(target_id)
    entries = list(targets(svc.id).values())
    return {"entries": entries, "still_wins": _env_winners(svc.id),
            "after": _AFTER_REMOVAL.get(svc.id, "")}


def _remove_view(p: _Pending) -> dict:
    name = _target_name(p.service_id)
    plan = _remove_plan(p.service_id)
    summary = ("This PC will delete " + _and_list(plan["entries"]) + " from Windows "
               "Credential Manager, so " + name + " stops working in Atlas until you "
               "connect it again. Nothing else is touched.")
    note = (plan["after"] + _still_wins_words(plan["still_wins"])).strip()
    return {
        "kind": "remove_account",
        "card_id": p.card_id,
        "service": p.service_id,
        "service_label": name,
        "summary": summary,
        "note": note,
        "fields": [],
        "confirm_value": "remove",
        "agent_claimed_note": "",
        "agent_note_is_untrusted": True,
        "stores_where": "Windows Credential Manager, on this PC",
        "store_entries": list(plan["entries"]),
        "from_this_pc_only": False,
        "expires_in_seconds": int(CARD_TTL_S),
    }


def raise_remove_card(target_id: str, *, clock: Callable[[], float] = time.time) -> dict:
    """Raise ONE Remove / Keep card. Raising it deletes nothing.

    Refuses in words when there is nothing saved to remove, so the owner is
    never asked to confirm a no-op."""
    tid = str(target_id or "").strip()
    name = _target_name(tid)                 # refuses an unknown name, in words
    if tid in SIGNINS:
        if not _signin_present(tid):
            raise ConnectAccountError(name + " is not connected, so there is nothing "
                                      "to remove.")
    else:
        row = status_of(tid, probe=False)
        if not row.get("configured"):
            raise ConnectAccountError(name + " is not connected, so there is nothing "
                                      "to remove.")
    now = clock()
    with _LOCK:
        _prune_locked(now)
        for cid in [c for c, p in _PENDING.items() if p.service_id == tid]:
            _PENDING.pop(cid, None)
        if len(_PENDING) >= MAX_PENDING_CARDS:
            raise ConnectAccountError(
                "Too many cards are already waiting; finish or cancel one first.")
        card_id = _CARD_ID_PREFIX + secrets.token_hex(12)
        p = _Pending(card_id=card_id, service_id=tid, label="", created=now,
                     kind="remove")
        _PENDING[card_id] = p
    return card_view(p)


def forget_receipt(service_id: str) -> bool:
    """Drop the remembered test verdict for a service that was just removed, so a
    later chat turn does not say "your details are saved". Never raises."""
    sid = str(service_id or "")
    try:
        with _LOCK:
            doc = receipts()
            if sid not in doc:
                return False
            doc.pop(sid)
            _write_receipts_locked(doc)
        return True
    except Exception:                       # noqa: BLE001
        return False


def _confirm_remove(cid: str, p: _Pending, values: object, now: float) -> dict:
    """The owner pressed Remove. The card is spent first, exactly once."""
    if (now - p.created) > _ttl(p):
        cancel_card(cid)
        raise ConnectAccountVoided("That card expired; nothing was removed.")
    if values != {"confirm": "remove"}:
        raise ConnectAccountError("That card only takes a Remove or a Keep; nothing "
                                  "was removed.")
    with _LOCK:
        if _PENDING.get(cid) is not p:
            raise ConnectAccountVoided(
                "That card is unknown, used or expired; nothing was removed.")
        del _PENDING[cid]
    tid = p.service_id
    if tid in SIGNINS:
        try:
            out = _signin_module(tid).disconnect(revoke=True) or {}
        except Exception as exc:            # noqa: BLE001 - the NAME only
            out = {"ok": False, "message": "Atlas could not remove it (" +
                   type(exc).__name__ + "). Nothing was removed."}
        plan = _remove_plan(tid) if out.get("forgotten_locally", out.get("ok")) else \
            {"entries": []}
        removed = list(plan["entries"]) if out.get("forgotten_locally") else []
        res = {"ok": bool(out.get("ok", False)), "service": tid, "removed": removed,
               "still_wins": [], "said": str(out.get("message") or "")}
    else:
        res = disconnect(tid)
    if res.get("removed"):
        forget_receipt(tid)
    return {"ok": bool(res.get("ok")), "kind": "remove", "service": tid,
            "service_label": _target_name(tid), "removed": list(res.get("removed") or []),
            "still_wins": list(res.get("still_wins") or []),
            "verified": False, "verify_words": str(res.get("said") or ""),
            "needs_pc": True}


# --------------------------------------------------------------------------
#   Signing in to Google by chat: a Sign in / Not now card (2026-12-10)
# --------------------------------------------------------------------------
#
# Google Calendar and Google Tasks have no box to type into: the owner signs in
# on Google's own page and Google sends a one-time code back to a loopback
# address on this PC (jarvis_google_tasks / jarvis_google_calendar own all of
# that - PKCE, the checked state, HTTPS-only). Before this, chat could only
# print setup commands. Now "connect my Google Tasks" raises ONE card; Sign in
# posts {"confirm": "signin"} to the same save route, which asks the module to
# open the browser. This module never sees a token, a code or the sign-in
# address; the receipt says only that the page was opened.

def _signin_gaps(tid: str) -> list:
    """What must exist BEFORE a sign-in can start, in plain words ([] = ready)."""
    mod = _signin_module(tid)
    gaps = []
    if not mod.client_id():
        gaps.append("the Google client ID")
    if not mod.client_secret_present():
        gaps.append("the Google client secret")
    return gaps


def signin_ready(tid: str) -> bool:
    """True when the Google client ID and secret are saved, so a card can work."""
    try:
        return tid in SIGNINS and not _signin_gaps(tid)
    except Exception:                       # noqa: BLE001 - module absent
        return False


def _setup_doc(tid: str) -> str:
    try:
        return str(_signin_module(tid).SETUP_DOC)
    except Exception:                       # noqa: BLE001
        return "the Google setup guide in docs/"


def signin_words(tid: str) -> str:
    """The honest state of one Google sign-in, from the module's own status."""
    name = _target_name(tid)
    try:
        mod = _signin_module(tid)
        signed_in = bool(mod.refresh_token_present())
        switched_on = bool(mod.enabled()) if tid == "google_tasks" else True
    except Exception as exc:                # noqa: BLE001 - the NAME only
        return name + ": not available on this PC (" + type(exc).__name__ + ")."
    if signed_in:
        said = name + ": signed in on this PC."
        if not switched_on:
            said += " Google Tasks is still switched off in Settings, so nothing reads it."
        return said
    gaps = _signin_gaps(tid)
    if gaps:
        return (name + ": not connected. It first needs " + _and_list(gaps) +
                " saved on this PC (one-time setup: " + _setup_doc(tid) + ").")
    return name + ": not connected yet. Say \"connect my " + \
        ("Google Tasks" if tid == "google_tasks" else "Google Calendar") + \
        "\" and one card opens Google's sign-in page."


def _signin_view(p: _Pending) -> dict:
    name = _target_name(p.service_id)
    return {
        "kind": "signin_account",
        "card_id": p.card_id,
        "service": p.service_id,
        "service_label": name,
        "summary": ("Atlas will open Google's own sign-in page in your browser on this "
                    "PC. You sign in and approve there. Google then sends a one-time "
                    "code to an address only this PC can reach, and the permission is "
                    "saved straight into Windows Credential Manager. Atlas never sees "
                    "your Google password."),
        "points": ["You sign in on Google's own page, in your PC's browser.",
                   "Atlas never sees your Google password.",
                   "The permission is kept on this PC."],
        "note": ("Good to know: the sign-in link works for a few minutes, and you can "
                 "take the permission away any time by saying \"disconnect my " +
                 ("Google Tasks" if p.service_id == "google_tasks" else "Google Calendar")
                 + "\"."),
        "fields": [],
        "confirm_value": "signin",
        "agent_claimed_note": "",
        "agent_note_is_untrusted": True,
        "stores_where": "Windows Credential Manager, on this PC",
        "store_entries": [],
        "from_this_pc_only": False,
        "expires_in_seconds": int(CARD_TTL_S),
    }


def raise_signin_card(target_id: str, *, clock: Callable[[], float] = time.time) -> dict:
    """Raise ONE Sign in / Not now card. Raising it opens nothing.

    Refuses in words when the Google client is not saved yet (a sign-in cannot
    work without it) or when the account is already signed in."""
    tid = str(target_id or "").strip()
    if tid not in SIGNINS:
        raise ConnectAccountError("I can sign in to " +
                                  " and ".join(v[0] for v in SIGNINS.values()) + ".")
    name = _target_name(tid)
    try:
        gaps = _signin_gaps(tid)
    except Exception as exc:                # noqa: BLE001 - module absent
        raise ConnectAccountError(name + " is not available on this PC (" +
                                  type(exc).__name__ + ").") from None
    if gaps:
        raise ConnectAccountError(
            name + " cannot start yet: " + _and_list(gaps) + " " +
            ("has" if len(gaps) == 1 else "have") + " not been saved on this PC. "
            "That is a one-time setup in Google Cloud, written out step by step in " +
            _setup_doc(tid) + ". Once it is saved, say \"connect my " +
            ("Google Tasks" if tid == "google_tasks" else "Google Calendar") +
            "\" again.")
    if _signin_present(tid):
        read_only = False
        if tid == "google_tasks":
            try:
                read_only = not _signin_module(tid).write_scope()
            except Exception:               # noqa: BLE001
                read_only = False
        if not read_only:
            raise ConnectAccountError(
                name + " is already signed in on this PC. Say \"disconnect my " +
                ("Google Tasks" if tid == "google_tasks" else "Google Calendar") +
                "\" first if you want to sign in again.")
    now = clock()
    with _LOCK:
        _prune_locked(now)
        for cid in [c for c, p in _PENDING.items() if p.service_id == tid]:
            _PENDING.pop(cid, None)
        if len(_PENDING) >= MAX_PENDING_CARDS:
            raise ConnectAccountError(
                "Too many cards are already waiting; finish or cancel one first.")
        card_id = _CARD_ID_PREFIX + secrets.token_hex(12)
        p = _Pending(card_id=card_id, service_id=tid, label="", created=now,
                     kind="signin")
        _PENDING[card_id] = p
    return card_view(p)


def _confirm_signin(cid: str, p: _Pending, values: object, now: float) -> dict:
    """The owner pressed Sign in: spend the card once, then ask the module to
    open the browser. Nothing from Google passes through here."""
    if (now - p.created) > _ttl(p):
        cancel_card(cid)
        raise ConnectAccountVoided("That card expired; nothing was started.")
    if values != {"confirm": "signin"}:
        raise ConnectAccountError("That card only takes a Sign in or a Not now; "
                                  "nothing was started.")
    with _LOCK:
        if _PENDING.get(cid) is not p:
            raise ConnectAccountVoided(
                "That card is unknown, used or expired; nothing was started.")
        del _PENDING[cid]
    tid = p.service_id
    name = _target_name(tid)
    try:
        out = _signin_module(tid).start() or {}
    except Exception as exc:                # noqa: BLE001 - the module's own words
        word = str(exc)[:200] if type(exc).__name__ == "FlowError" else \
            "(" + type(exc).__name__ + ")"
        raise ConnectAccountError(name + " sign-in did not start: " + word +
                                  " Nothing was saved.") from None
    minutes = max(1, int(out.get("expires_in") or 300) // 60)
    if out.get("browser_opened"):
        said = ("Google's sign-in page was opened in your browser on this PC. Finish "
                "it there within about " + str(minutes) + " minutes, then ask me "
                "\"is my " + name.replace(" sign-in", "") + " connected?\".")
    else:
        said = ("The sign-in is ready, but this PC would not open a browser by itself. "
                "Start it from Settings, Accounts instead; it waits for about " +
                str(minutes) + " minutes.")
    if tid == "google_tasks":
        try:
            if not _signin_module(tid).enabled():
                said += " Google Tasks is also switched off in Settings; turn it on to use it."
        except Exception:                   # noqa: BLE001
            pass
    return {"ok": True, "kind": "signin", "service": tid, "service_label": name,
            "removed": [], "still_wins": [], "verified": False, "verify_words": said,
            "needs_pc": True}


__all__ = [
    "CARD_TTL_S", "MAX_PENDING_CARDS", "MAX_VALUE_CHARS", "VERIFY_TIMEOUT_S",
    "IMAP_TEST_TIMEOUT_S", "GMAIL_IMAP_HOST", "MAIL_ACTION", "MAIL_SERVICES",
    "ConnectAccountError", "ConnectAccountVoided", "Field", "Service", "SERVICES",
    "targets", "env_names", "service", "service_from_words", "clean_label",
    "raise_card", "pending_cards", "sign_row", "SIGN_ACTION", "cancel_card", "card_view", "save_card",
    "verify", "status", "status_of", "status_words", "reset_for_tests",
    "disconnect", "removability", "raise_remove_card", "removal_target_from_words",
    "forget_receipt", "SIGNINS", "raise_signin_card", "signin_ready", "signin_words", "tier_of", "tier_problem", "mail_domain",
    "mail_settings",
]


# --------------------------------------------------------------------------
#   A login for ONE named website (2026-12-20, jarvis_web_tasks.py part 2)
# --------------------------------------------------------------------------
#
# The same card, the same host-only route and the same no-value discipline as
# every service above, with the website's name as the service: the HUD draws
# its two boxes from `fields` exactly as it draws a calendar's, and the save
# goes to jarvis_web_tasks.store_login - Credential Manager, one entry per
# half, and a non-secret index of which sites have one. Raised by a browser
# plan that reached a page needing a login that is not saved (the plan waits
# for it), or by "save a login for example.com". Refused while the switch
# "Logins for websites" is off.

SITE_LOGIN_PREFIX = "site_login:"


def _site_login_domain(p: "_Pending") -> str:
    return p.service_id[len(SITE_LOGIN_PREFIX):]


def _site_login_view(p: "_Pending") -> dict:
    import jarvis_web_tasks as WT
    dom = _site_login_domain(p)
    return {
        "kind": "connect_account",
        "card_id": p.card_id,
        "service": p.service_id,
        "service_label": f"A login for {dom}",
        "summary": (f"Atlas will keep this login for {dom} only. It types it only on {dom} "
                    "itself, and it never sees the password or puts it in the chat."),
        "note": ("Typed here, on this PC, and kept in Windows Credential Manager. Atlas asks "
                 "you once before it first uses it. Say \"forget my login for " + dom +
                 "\" to remove it."
                 + (" " + WT.SIGNIN_WARNING + " To hide this warning, say \"turn off the "
                    "sign-in warning\"." if WT.sign_in_warning_on() else "")),
        "fields": [{"name": "username", "label": f"Username or email for {dom}",
                    "kind": "username", "secret": False, "hint": ""},
                   {"name": "password", "label": f"Password for {dom}",
                    "kind": "password", "secret": True, "hint": ""}],
        "agent_claimed_note": p.label,
        "agent_note_is_untrusted": True,
        "stores_where": "Windows Credential Manager, on this PC",
        "store_entries": [WT.target(dom, "username"), WT.target(dom, "password")],
        "from_this_pc_only": False,
        "expires_in_seconds": int(CARD_TTL_S),
    }


def raise_site_login_card(domain: object, label: object = "", *,
                          clock: Callable[[], float] = time.time) -> dict:
    """Raise ONE "save a login for this website" card. Raising it saves nothing."""
    import jarvis_web_tasks as WT
    dom = WT.normal_domain(domain)
    if not dom:
        raise ConnectAccountError("That is not a website address Atlas can keep a login for.")
    if not WT.site_logins_on():
        raise ConnectAccountError(
            "Logins for websites are switched off, so no login card was raised. Turn on "
            "\"Logins for websites\" in Settings, Limits, or say \"turn on website logins\".")
    sid = SITE_LOGIN_PREFIX + dom
    now = clock()
    with _LOCK:
        _prune_locked(now)
        for cid in [c for c, p in _PENDING.items() if p.service_id == sid]:
            _PENDING.pop(cid, None)
        if len(_PENDING) >= MAX_PENDING_CARDS:
            raise ConnectAccountError(
                "Too many cards are already waiting; finish or cancel one first.")
        card_id = _CARD_ID_PREFIX + secrets.token_hex(12)
        p = _Pending(card_id=card_id, service_id=sid, label=clean_label(label),
                     created=now, kind="site_login")
        _PENDING[card_id] = p
    return card_view(p)


def card_waiting(card_id: object, *, clock: Callable[[], float] = time.time) -> bool:
    """Is this card still waiting for the owner? False once saved, cancelled or
    expired."""
    with _LOCK:
        _prune_locked(clock())
        return str(card_id or "") in _PENDING


def _save_site_login(cid: str, p: "_Pending", values: object, now: float) -> dict:
    import jarvis_web_tasks as WT
    dom = _site_login_domain(p)
    if (now - p.created) > _ttl(p):
        cancel_card(cid)
        raise ConnectAccountVoided("That card expired; nothing was saved.")
    if not isinstance(values, dict) or set(map(str, values)) != {"username", "password"}:
        raise ConnectAccountError("That card only takes a username and a password; "
                                  "nothing was saved.")
    user, pw = values.get("username"), values.get("password")
    for label, text in (("username", user), ("password", pw)):
        if not isinstance(text, str) or not text.strip():
            raise ConnectAccountError(f"The {label} box is empty; nothing was saved.")
        if len(text) > MAX_VALUE_CHARS:
            raise ConnectAccountError(f"The {label} is longer than {MAX_VALUE_CHARS} "
                                      "characters; nothing was saved.")
    with _LOCK:
        if _PENDING.get(cid) is not p:
            raise ConnectAccountVoided(
                "That card is unknown, used or expired; nothing was saved.")
        del _PENDING[cid]
    try:
        out = WT.store_login(dom, user, pw)
    except ValueError as exc:
        raise ConnectAccountError(str(exc)) from None
    except Exception as exc:                # noqa: BLE001 - the store's own words, no value
        raise ConnectAccountError(f"Windows Credential Manager did not save it "
                                  f"({type(exc).__name__}); nothing was saved.") from None
    return {"ok": True, "kind": "site_login", "service": p.service_id,
            "service_label": f"A login for {dom}", "saved_to": out["saved_to"],
            "verified": False,
            "verify_words": (f"Atlas will ask you once before it first types it on "
                             f"{dom}. It was not tested: Atlas cannot check a website's "
                             "login without signing in."),
            "still_wins": [], "needs_pc": True}
