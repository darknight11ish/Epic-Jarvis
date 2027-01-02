"""jarvis_devices.py - pairing a phone by QR code, and a key per device.

NEW MODULE, shipped whole. devices.patch adds ONE block to jarvis_hud.py,
right after `_refuse_every_interface(bind)` and BEFORE every module's
`install(..., token_ok=_token_ok, ...)` (owner-check's is the first of
them), plus two lines in jarvis_gate.py's tables. The design, with every
choice and its reason, is docs/PAIRING-DESIGN.md. Phase 1 is the pairing
and the key per device; phase 2 (section 11, the backend half, built
2026-09-29) is the fingerprint-signed yes from the phone: a device's
approval key (a card, PC only), a challenge, and the signature check that
jarvis_owner_check.approve_check asks for. The routes are docs/JARVIS-API.md
sections 90 and 91.

THE OWNER'S DECISIONS (CLAUDE.md, 2026-09-24, and "build QR-code pairing
now", 2026-09-28): a QR code with a short typed code as the backup; an
approval card on the PC before any key is handed over; a key per device,
listed in both apps with its own Remove.

WHAT THIS MODULE DOES
  1. Checks every request's key (`wrap_token_ok`, design 5.2). A device key
     (`jdk1.<id>.<secret>`) is checked against the registry here and NEVER
     falls through to the old check. It is accepted in the same three ways
     the HUD's own token is - X-Jarvis-Token, the `jarvis_token` cookie and
     the one-time ?token= bootstrap (2026-10-23, the PWA slice: a browser's
     EventSource cannot set a header). Anything else goes to the owner's own
     `_token_ok`, unchanged - today's rule - and is then refused from any
     device but this PC once the old shared key has been retired OR once a
     device holds a key of its own (`_first_pairing`). This PC always keeps
     working.
  2. Keeps the device registry: `<settings folder>/devices/registry.json`,
     holding a SHA-256 of each key, never the key (design section 4). In a
     subfolder on purpose: backups copy only `*.json` directly in the
     settings folder, so a restore can never bring back a removed key.
  3. Runs ONE pairing session at a time (design section 3): the QR text,
     the typed code, 3 tries, 10 minutes, the four words, the approval card
     `pair_device` (PC only, always Windows Hello - jarvis_owner_check.
     PC_ONLY_ACTIONS), and the key handed over once.
  4. Removing a device cuts off its open connections too (design 5.4): a
     request made with a device key gets a thin guard round `wfile` that
     refuses to write once that device is removed.
  5. The old shared key's Retire (immediate) and Bring back (a card,
     `unretire_shared_key`, PC only, Windows Hello; refused under Lockdown).
  6. The browser session (2026-10-23): `POST /api/devices/web-session`
     exchanges a device key for the HttpOnly `jarvis_token` cookie, so a web
     app's `/api/events` EventSource can authenticate without a header;
     `POST /api/devices/web-logout` clears it. The cookie carries the key,
     every request re-checks its hash, and Remove cuts it off at once.
  7. A browser cannot run the phone's QR pairing exchange, so the PC mints
     its key: `python jarvis_devices.py --add-device "iPad Safari" --kind
     tablet` prints it ONCE and stores only its SHA-256 (no route - a
     terminal on this PC is the only way, so no second remote way to make a
     credential exists; the pairing card still gates remote devices).
  8. Cleaning up duplicate/inactive devices (2026-11-21, Gemini's ruling
     5.6): concurrent multi-device polling is expected, so the same phone
     used for months leaves a trail of pairing rows. `POST
     /api/devices/cleanup {"dry_run": true}` shows what would go and writes
     NOTHING; `{"dry_run": false}` raises ONE `devices_cleanup` card and
     removes the rows only after the owner approves it. Never automatic: a
     device used in the last 30 days, the newest device and the device making
     the request are never removed, and the registry is copied before it
     changes.

THE OLD SHARED KEY IS A BOOTSTRAP, NOT A FALLBACK (2026-10-05)

The owner decided per-device keys are the right shape ("more devices",
docs/APPROVAL-GAP-DESIGN.md), and this module gives every device one. The
shared key is what the PC itself uses, and it is how the FIRST device gets in
on a PC where the QR path cannot run at all (no Windows Hello set up, so the
`pair_device` card could never be approved - "no lock, no risky approval").

So it is kept for exactly that, and for nothing else:

  * It works from another device only while NO device holds a key of its own
    (`_first_pairing`). That is the first pairing.
  * Removing the last phone or tablet retires it (2027-01-01), so removing a
    phone never lets that phone back in on the old key.
  * Once a device has its own key, pairing by device key has been PROVEN to
    work on this PC - the very thing that was in doubt - and the shared key
    stops being accepted from other devices, with a sentence telling the owner
    to pair that device with the QR code. This is why the refusal is safe: the
    condition that triggers it is itself the proof that the way out exists.
  * Either way the PC keeps working, and a device already holding its own key
    keeps working. Nobody is locked out of anything they can still use.

What it does NOT do, said plainly: it cannot tell a device that has used the
shared key for months from a brand new one typing the same string - they send
the same key. So "the shared key cannot pair a new device" can only be
enforced by refusing it from other devices altogether, which is what the rule
above does, and why it waits for the first device key rather than acting at
once. The next step, when the owner is ready, is to retire the shared key on
his PC (Settings, Devices - immediate, no card) so nothing rides on it at all.

FAILING SAFE MEANS TODAY'S BEHAVIOUR, NEVER A LOCK-OUT
  * Without this module (or if devices.patch's block fails), only the
    shared key works - exactly as before. A device key is then refused.
  * A registry file that cannot be read refuses every device key and treats
    the shared key as retired FOR OTHER DEVICES ONLY - this PC always keeps
    working, so the owner can see what is wrong. `--start-fresh` (below)
    moves the bad file aside.
  * Retire cannot cut off the device asking for it (409 uses_it_yourself),
    and never touches this PC.

SECRETS
The pairing secret and the typed code never travel over the network (only
HMAC sums of them do). The QR text and the code appear in ONE answer only -
POST /api/pair/start's, to this PC - never in GET /api/pair/session, an
event, an error or the log. A device key is given out once, by POST
/api/pair/collect, and only its SHA-256 is written anywhere. Nothing here
prints or logs a key, a secret or a code; each is also handed to
jarvis_scrub.register_secret() while it exists, and jarvis_scrub knows the
device key's shape (`jdk1.d<8 hex>.<43>`).

WHAT IT DOES NOT FIX (said plainly, as the design does)
A program already running as the owner on the PC can still read this PC's
key and edit this registry (docs/ARCHITECTURE.md section 3, "A known
limit"). What changes: a copied phone key can be removed on its own, and
the old shared key stops working from other devices once retired.

Standard library only for phase 1. Phase 2 (signed approvals) needs the
`cryptography` package to read a phone's public key and check its
signature; without it those two routes answer 503 and nothing else here
changes.

    python jarvis_devices.py                 what is paired, and whether pairing works
    python jarvis_devices.py --start-fresh   move an unreadable registry aside
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import sys
import threading
import time
import types
import unicodedata
from pathlib import Path
from typing import Callable, Optional, Sequence
from urllib.parse import urlsplit

# ---------------------------------------------------------------------------
# Names and numbers (design sections 5, 6 and 8)
# ---------------------------------------------------------------------------

#: The approval card for a new device. jarvis_owner_check.PC_ONLY_ACTIONS
#: holds the same name: always Windows Hello, never approved from elsewhere.
ACTION = "pair_device"
#: The approval card for bringing the old shared key back for other devices
#: (a loosening). Also in PC_ONLY_ACTIONS.
UNRETIRE_ACTION = "unretire_shared_key"

#: Phase 2 (docs/PAIRING-DESIGN.md section 11): the card that lets a paired
#: phone approve risky cards with its own fingerprint or PIN. Also in
#: jarvis_owner_check.PC_ONLY_ACTIONS.
KEY_ACTION = "register_approval_key"
#: A signed approval's challenge: how long it lives, and how many one device
#: may have outstanding at once (the oldest is dropped).
NONCE_SECONDS = 120
NONCES_PER_DEVICE = 6
#: The signed message starts with these bytes (design 11.3).
SIGN_MAGIC = b"jarvis-approve-v1"
_SPKI_MAX = 256

KEY_PREFIX = "jdk1."
#: The device key's shape, used by the scrubbers and the shared cases file.
KEY_PATTERN = r"jdk1\.d[0-9a-f]{8}\.[A-Za-z0-9_-]{43}"
_KEY_RE = re.compile(r"jdk1\.(d[0-9a-f]{8})\.[A-Za-z0-9_-]{43}")
_ID_RE = re.compile(r"d[0-9a-f]{8}")
_HEX64 = re.compile(r"[0-9a-f]{64}")

SESSION_SECONDS = 600
TRIES = 3
#: last_seen (and the shared key's last use from another device) is written
#: at most this often per device - not on every request.
SEEN_EVERY = 60

#: The browser session's cookie: the SAME name the HUD itself plants when
#: `GET /?token=` exchanges the shared key for a cookie, so
#: `jarvis_owner_check.token_ok` already reads it and neither that module nor
#: the HUD needs a new cookie name. It is HttpOnly and SameSite=Strict, and a
#: browser sends it with the EventSource request, which cannot carry a header
#: (2026-10-23, the PWA slice - docs/JARVIS-API.md section 90).
WEB_COOKIE = "jarvis_token"
#: A browser session lasts this long, then the web app pairs again with the
#: key it already holds. Removing the device cuts the cookie off at once:
#: every request re-checks the key's hash against the live registry, so the
#: cookie is a way to PRESENT the key, never a second credential.
WEB_SESSION_MAX_AGE = 30 * 24 * 60 * 60

QR_SCHEME = "jarvis-pair:"
QR_VERSION = "1"
#: Crockford's alphabet: 0-9 and A-Z without I, L, O and U.
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_SALT = b"jarvis-pair-code-v1"
PROOF_LABEL = "jarvis-pair-v1"
NAME_MAX = 40
_NAME_EXTRA = frozenset(" -_.'()")

#: What the phone can use: Tailscale's and NordVPN Meshnet's names only
#: (jarvis-client data/PhoneAddress.kt, network_security_config.xml).
PHONE_SUFFIXES = (".ts.net", ".nord")
_HOST_RE = re.compile(r"[a-z0-9.-]{1,253}")

#: Every state a session can be in (design section 3).
LIVE_STATES = ("waiting_for_phone", "waiting_for_card", "approved")
END_STATES = ("done", "denied", "timed_out", "expired", "burnt", "cancelled", "refused")

# ---------------------------------------------------------------------------
# The words. Both apps show these; tools/gen_pairing_cases.py puts every one
# in the shared cases file, and the phone's PairWordsContractTest checks its
# own sentences against it. Two are the PC's only: "this_pc" (the phone is
# never the PC) and "collect_gone" (the phone says which of the two it was,
# with its own TIMED_OUT / CANCELLED).
# ---------------------------------------------------------------------------

PC_ONLY = "This can only be done on the PC itself."

#: The phone's sentences, keyed by the answer's `reason` (or `state`).
PHONE_WORDS = {
    "not_mesh": ("Pairing only works over Tailscale or NordVPN Meshnet. Turn one on, "
                 "on this phone and on your PC."),
    "this_pc": "Pairing is for another device - this PC already has its own key.",
    "wrong_proof": "That code is not right. {n} tries left.",
    "wrong_proof_one": "That code is not right. 1 try left.",
    "wrong_proof_none": ("That code is not right, and it no longer works. On your PC, press Pair "
                         "a phone again."),
    "claimed": ("Another device already used this code. On your PC, deny the card it raised, "
                "then press Pair a phone again."),
    "gone": "This code no longer works. On your PC, press Pair a phone again.",
    "name": "Use a shorter name, with letters and numbers only.",
    "bad_request": "Your PC did not understand this phone's request. Start again on the PC.",
    "card": "Your PC could not show the approval card. Try again.",
    "words_differ": ("The PC answered with different words. Do not approve the card on "
                     "your PC."),
    "waiting": "Approve the card on your PC if it shows these same words.",
    "denied": "You said no on your PC. Nothing changed on this phone.",
    "collect_gone": ("The card on your PC ran out of time or was cancelled. Start again on "
                     "the PC."),
    "qr_invalid": "That is not an Atlas pairing code.",
    "qr_newer": "This code is from a newer Atlas - update the app.",
    "code_invalid": "The code is 8 letters and numbers, like K7QM-4TXD.",
    "camera": ("Atlas uses the camera only to read the code on your PC. Nothing is "
               "recorded or sent."),
}

#: Why a key was refused (design 5.3) - added to the 401 as `"key"`.
KEY_WORDS = {
    # Also a new or reinstalled PC: an unknown key reads the same as a
    # removed one, and the owner who moved PCs removed nothing (2026-12-12).
    "device_removed": ("Your PC doesn't know this phone's key: it was removed there, or "
                       "this is a new or reinstalled PC. Pair again with the QR code in "
                       "Settings, Devices, on your PC."),
    "shared_retired": ("This phone was using the old shared key, which has been retired on "
                       "your PC. Pair it with the QR code in Settings, Devices, on your PC."),
    # The first pairing is done (a device holds a key of its own): the shared
    # key has stopped being a way in. Its own sentence, not "retired" - nobody
    # retired it, and saying so would teach the owner the wrong thing.
    "shared_first_pair_only": (
        "This PC gives every device its own key now, so the old shared key works on this PC "
        "only. Pair this phone with the QR code in Settings, Devices, on your PC."),
}

#: GET /api/pair/session's `message`, by state. {words} and {name} filled in.
SESSION_WORDS = {
    "waiting_for_phone": "Waiting for your phone...",
    "waiting_for_card": "Your phone asked. Check the card - the words must match: {words}",
    "approved": "Approved. Waiting for {name} to collect its key...",
    "done": "{name} is connected.",
    "denied": "You said no on the card, so {name} was not connected.",
    "timed_out": "Nobody answered the card in time, so nothing was connected. Start again.",
    "expired": "This code ran out of time - it works for 10 minutes. Start again.",
    "burnt": "Three wrong tries - this code no longer works. Start again.",
    "cancelled": "Pairing was cancelled, so nothing was connected.",
    "refused": "The card could not be approved on this PC ({why}), so nothing was connected. "
               "Start again.",
}

#: "Sign in a browser" (2026-12-26, docs/DESIGN-BROWSER-SIGN-IN.md): the same
#: pairing session, for a web browser instead of the phone app. These are the
#: PC's own words only, so they are not in the phone's shared cases file.
BROWSER_PATH = "/sign-in"
BROWSER_SESSION_WORDS = {
    "waiting_for_phone": "Waiting for the browser to open the link...",
    "waiting_for_card": ("A browser asked. Check the card - the words must match the ones "
                         "on its screen: {words}"),
    "approved": "Approved. Waiting for {name} to finish signing in...",
    "done": "{name} is signed in.",
    "denied": "You said no on the card, so {name} was not signed in.",
    "timed_out": "Nobody answered the card in time, so nothing was signed in. Start again.",
    "expired": "This code ran out of time - it works for 10 minutes. Start again.",
    "burnt": "Three wrong tries - this code no longer works. Start again.",
    "cancelled": "Signing in was cancelled, so nothing was signed in.",
    "refused": "The card could not be approved on this PC ({why}), so nothing was signed in. "
               "Start again.",
}
BROWSER_OFF = ("Signing a browser in by scanning is switched off. Turn it on under "
               "Settings, Devices, Ways a new key may be made.")

#: The Devices page's own sentences (design 7.1 and 7.2).
DEVICES_WORDS = {
    "remove_confirm": ("Remove {name}? It stops reaching Atlas at once. To use it again, "
                       "pair it again with the QR code."),
    "remove_self": ("This phone will stop reaching Atlas at once and go back to the pairing "
                    "screen."),
    "uses_it_yourself": ("This phone is still using the old shared key. Pair it with the QR "
                         "code first, or it would cut itself off."),
    "shared_row": ("Old shared key - used by this PC, and by devices paired before "
                   "per-device keys."),
    "shared_retired": "Retired - it now works on this PC only.",
    # The row while a device holds a key of its own but the owner never pressed
    # Retire: the same fact, told with the right reason (2026-10-05).
    "shared_first_pair_row": (
        "The first device has its own key, so the old shared key now works on this PC only."),
    "unretire_first_pair": (
        "Every device has its own key now, so the old shared key cannot be let back out: "
        "that is what keeps a copied key from reaching Atlas. To use it again, remove every "
        "device below first (each one pairs again with the QR code afterwards)."),
    # Cut off a lost phone (2026-12-26). The same sentences in the chat, the
    # desktop's button and these answers.
    "cut_off_question": ("Cut off {who}? It stops reaching Atlas at once, and the old shared "
                         "key stops working on every device but this PC. To use a phone again, "
                         "pair it again with the QR code. Nothing on the phone is erased."),
    "cut_off_done": ("Done. {who} can no longer reach Atlas, and the old shared key now works "
                     "on this PC only."),
    "cut_off_no_phone": ("No phone had its own key. The old shared key now works on this PC "
                         "only, so a phone that still had it is cut off too."),
    "cut_off_next": ("Nothing on the phone was erased. If it is lost, lock it from your Google "
                     "account (Find My Device) and remove it in Tailscale or NordVPN Meshnet. "
                     "To pair a phone again: Settings, Devices, Pair a phone."),
    "cut_off_unreadable": ("The device list cannot be read, so no other device can reach Atlas "
                           "right now. Restart Atlas and try again."),
    "cut_off_not_running": ("A key for each device is not running on this PC, so I could not "
                            "cut the phone off. Run apply-patches.ps1 again, then try once more."),
    "unretire_waiting": ("Waiting for your approval. Other devices can use the old shared "
                         "key again only if you approve the card, on this PC."),
    "registry_unreadable": (
        "The device list on this PC cannot be read (devices/registry.json in the Atlas "
        "settings folder), so no device key works and only this PC can reach Atlas. To "
        "start fresh, run  py -3 jarvis_devices.py --start-fresh  on the PC - every phone "
        "then pairs again."),
    "no_owner_check": (
        "This PC does not check approvals itself yet (jarvis_owner_check.py is not "
        "running), so a pairing card could never be approved. Run apply-patches.ps1 "
        "again."),
    "tier": ("pair_device is not set to \"ask\" in jarvis-framework.toml, so a pairing card "
             "cannot be raised."),
    # Labelling a device (docs/MULTI-DEVICE-DESIGN.md, first slice, 2026-10-09).
    # What a device calls itself today is its model ("Pixel 9"), sent once at
    # pairing and part of the pairing sums, so it can never be rewritten. A
    # label is the name the OWNER types: kept beside the key, shown in both
    # apps, and never part of any key or sum. Removing a device drops its
    # label with it. Not a secret, but never logged either.
    "not_labelable": ("This PC has no label - it is always this PC."),
    "bad_label": ("Use a shorter label, with letters, numbers, spaces and - _ . ' ( ) only. "
                  "Leave it empty to go back to the name the device gave itself."),
    # The three sentences the desktop and the phone both say, so one device is
    # never called one thing on the PC and another on the phone. tools/
    # gen_pairing_cases.py puts them in the shared cases file, and
    # test_devices.py checks each app's own copy against this one - the same
    # treatment the Remove question already gets.
    #
    # PLAIN ASCII, and deliberately: these three are read back out of
    # `Devices.kt` and `devices-words.js` by test_devices.py, which reads
    # those files as UTF-8 - while `devices.rs` is read by the compiler and
    # by `tools/check_*.py` under whatever encoding the machine prefers. A
    # curly quote or an ellipsis here would compare differently in one of
    # those readers and fail on one machine only. "..." is three full stops.
    "label_button": "Name this device...",
    "label_prompt": ("What should Atlas call this device? Leave it empty to go back to the "
                     "name it gave itself."),
    "label_done": "{name} is what this device is called now.",
}

#: The start route's address sentences - the phone's own, word for word:
#: tools/gen_own_network_cases.py PHONE_MESSAGE (off the owner's networks)
#: and jarvis-client data/PhoneAddress.kt MESSAGE (on them, but not a name
#: the phone can reach). test_devices.py checks they match.
ADDRESS_OFF_NETWORK = ("Atlas's address {address} is not on your own networks, so this app "
                       "will not send your pairing key there: on this phone, use your PC's "
                       "Tailscale name (ending in .ts.net) or its NordVPN Meshnet name "
                       "(ending in .nord).")
ADDRESS_NOT_A_NAME = ("Atlas's address {address} is on your own network, but this phone can "
                      "only reach your PC by its Tailscale name (ending in .ts.net) or its "
                      "NordVPN Meshnet name (ending in .nord), not by a number or a "
                      "home-network name: type the name the Tailscale or NordVPN app shows "
                      "for your PC.")

CARD_TITLE = "Atlas wants to connect a new device"

#: Phase 2's sentences (design 11). Both apps' words for these come from
#: tools/gen_approval_sign_cases.py's shared cases file.
SIGN_WORDS = {
    "device_key_needed": ("Signed approvals are turned on from a phone that is paired with its "
                          "own key. Pair this phone with the QR code first (Settings, Devices, "
                          "on your PC)."),
    "no_crypto": "Risky approvals from the phone need the cryptography package on your PC.",
    "bad_key": ("That is not an approval key this PC can use. It must be an EC P-256 public "
                "key, sent as base64url text."),
    "no_such_card": "No approval is waiting with that id.",
    "no_approval_key": "Turn on signed approvals for this phone first.",
    "no_signature": "This approval needs your fingerprint or PIN on the phone. Try it again.",
    "bad_signature": ("The fingerprint or PIN check did not match this card, so nothing was "
                      "approved. Look at the card again and try again."),
    "cannot_check": ("This PC could not check the fingerprint or PIN signature just now, so "
                     "nothing was approved."),
    "bad_request": 'need {"public_key": "<base64url>"} and nothing else',
    "challenge_request": 'need {"id": "<the card id>"} and nothing else',
}

#: What the register_approval_key card says. {name} is the phone's name.
KEY_CARD_TEXT = "\n".join([
    "\"{name}\" wants to approve risky actions with its fingerprint or PIN.",
    "",
    "Approve only if you just pressed \"Turn on signed approvals\" on that phone. From then "
    "on, a risky card approved from that phone needs a fresh fingerprint or PIN on the phone "
    "itself, and this PC checks it.",
    "",
    "If you did not press it, deny this. You can remove the device any time in Settings, "
    "Devices.",
])

#: The same card when this device ALREADY has a key: a swap is a bigger thing than
#: a first key, and a stolen device key could ask for one, so the words say it.
KEY_REPLACE_CARD_TEXT = "\n".join([
    "\"{name}\" already has a signed-approvals key on this PC, and is asking to REPLACE it "
    "with a new one.",
    "",
    "Approve only if you just pressed \"Turn on signed approvals\" on that phone yourself "
    "(for example because signed approvals stopped working there). Once replaced, the old key "
    "stops working and that phone's approvals are checked against the new one.",
    "",
    "If you did not press it, deny this: someone who holds that phone's key may be trying to "
    "swap in their own. Denying keeps the key this PC has now.",
])

UNRETIRE_CARD_TEXT = "\n".join([
    "Let devices that still have the old shared key reach Atlas again.",
    "",
    "Right now the old shared key works on this PC only. Approving lets any device on your "
    "Tailscale or NordVPN Meshnet that has it talk to Atlas again - including a copy of it "
    "someone else may have made.",
    "",
    "Pairing each phone with the QR code (Settings, Devices) is safer: each gets its own "
    "key, which you can remove on its own.",
    "",
    "You can retire it again at any time, and that is instant.",
    "",
    "If you say no: the old shared key keeps working on this PC only.",
])

# ---------------------------------------------------------------------------
# The word list: the EFF "short word list 2" (1,296 words, each with a unique
# first three letters). Creative Commons Attribution 3.0 US, (c) Electronic
# Frontier Foundation - THIRD-PARTY-NOTICES.txt. The same list, word for
# word, is contract/pair-words.txt; test_pairing_cases.py checks the two.
# ---------------------------------------------------------------------------

_WORDS_TEXT = """
aardvark abandoned abbreviate abdomen abhorrence abiding abnormal abrasion
absorbing abundant abyss academy accountant acetone achiness acid acoustics
acquire acrobat actress acuteness aerosol aesthetic affidavit afloat afraid
aftershave again agency aggressor aghast agitate agnostic agonizing agreeing
aidless aimlessly ajar alarmclock albatross alchemy alfalfa algae aliens
alkaline almanac alongside alphabet already also altitude aluminum always
amazingly ambulance amendment amiable ammunition amnesty amoeba amplifier
amuser anagram anchor android anesthesia angelfish animal anklet announcer
anonymous answer antelope anxiety anyplace aorta apartment apnea apostrophe
apple apricot aquamarine arachnid arbitrate ardently arena argument
aristocrat armchair aromatic arrowhead arsonist artichoke asbestos ascend
aseptic ashamed asinine asleep asocial asparagus astronaut asymmetric atlas
atmosphere atom atrocious attic atypical auctioneer auditorium augmented
auspicious automobile auxiliary avalanche avenue aviator avocado awareness
awhile awkward awning awoke axially azalea babbling backpack badass bagpipe
bakery balancing bamboo banana barracuda basket bathrobe bazooka blade
blender blimp blouse blurred boatyard bobcat body bogusness bohemian boiler
bonnet boots borough bossiness bottle bouquet boxlike breath briefcase broom
brushes bubblegum buckle buddhist buffalo bullfrog bunny busboy buzzard
cabin cactus cadillac cafeteria cage cahoots cajoling cakewalk calculator
camera canister capsule carrot cashew cathedral caucasian caviar ceasefire
cedar celery cement census ceramics cesspool chalkboard cheesecake chimney
chlorine chopsticks chrome chute cilantro cinnamon circle cityscape civilian
clay clergyman clipboard clock clubhouse coathanger cobweb coconut codeword
coexistent coffeecake cognitive cohabitate collarbone computer confetti
copier cornea cosmetics cotton couch coverless coyote coziness crawfish
crewmember crib croissant crumble crystal cubical cucumber cuddly cufflink
cuisine culprit cup curry cushion cuticle cybernetic cyclist cylinder cymbal
cynicism cypress cytoplasm dachshund daffodil dagger dairy dalmatian
dandelion dartboard dastardly datebook daughter dawn daytime dazzler dealer
debris decal dedicate deepness defrost degree dehydrator deliverer democrat
dentist deodorant depot deranged desktop detergent device dexterity diamond
dibs dictionary diffuser digit dilated dimple dinnerware dioxide diploma
directory dishcloth ditto dividers dizziness doctor dodge doll dominoes
donut doorstep dorsal double downstairs dozed drainpipe dresser driftwood
droppings drum dryer dubiously duckling duffel dugout dumpster duplex
durable dustpan dutiful duvet dwarfism dwelling dwindling dynamite dyslexia
eagerness earlobe easel eavesdrop ebook eccentric echoless eclipse ecosystem
ecstasy edged editor educator eelworm eerie effects eggnog egomaniac
ejection elastic elbow elderly elephant elfishly eliminator elk elliptical
elongated elsewhere elusive elves emancipate embroidery emcee emerald
emission emoticon emperor emulate enactment enchilada endorphin energy
enforcer engine enhance enigmatic enjoyably enlarged enormous enquirer
enrollment ensemble entryway enunciate envoy enzyme epidemic equipment
erasable ergonomic erratic eruption escalator eskimo esophagus espresso
essay estrogen etching eternal ethics etiquette eucalyptus eulogy euphemism
euthanize evacuation evergreen evidence evolution exam excerpt exerciser
exfoliate exhale exist exorcist explode exquisite exterior exuberant fabric
factory faded failsafe falcon family fanfare fasten faucet favorite feasibly
february federal feedback feigned feline femur fence ferret festival
fettuccine feudalist feverish fiberglass fictitious fiddle figurine fillet
finalist fiscally fixture flashlight fleshiness flight florist flypaper
foamless focus foggy folksong fondue footpath fossil fountain fox fragment
freeway fridge frosting fruit fryingpan gadget gainfully gallstone
gamekeeper gangway garlic gaslight gathering gauntlet gearbox gecko gem
generator geographer gerbil gesture getaway geyser ghoulishly gibberish
giddiness giftshop gigabyte gimmick giraffe giveaway gizmo glasses gleeful
glisten glove glucose glycerin gnarly gnomish goatskin goggles goldfish gong
gooey gorgeous gosling gothic gourmet governor grape greyhound grill
groundhog grumbling guacamole guerrilla guitar gullible gumdrop gurgling
gusto gutless gymnast gynecology gyration habitat hacking haggard haiku
halogen hamburger handgun happiness hardhat hastily hatchling haughty
hazelnut headband hedgehog hefty heinously helmet hemoglobin henceforth
herbs hesitation hexagon hubcap huddling huff hugeness hullabaloo human
hunter hurricane hushing hyacinth hybrid hydrant hygienist hypnotist
ibuprofen icepack icing iconic identical idiocy idly igloo ignition iguana
illuminate imaging imbecile imitator immigrant imprint iodine ionosphere
ipad iphone iridescent irksome iron irrigation island isotope issueless
italicize itemizer itinerary itunes ivory jabbering jackrabbit jaguar
jailhouse jalapeno jamboree janitor jarring jasmine jaundice jawbreaker
jaywalker jazz jealous jeep jelly jeopardize jersey jetski jezebel jiffy
jigsaw jingling jobholder jockstrap jogging john joinable jokingly journal
jovial joystick jubilant judiciary juggle juice jujitsu jukebox jumpiness
junkyard juror justifying juvenile kabob kamikaze kangaroo karate kayak
keepsake kennel kerosene ketchup khaki kickstand kilogram kimono kingdom
kiosk kissing kite kleenex knapsack kneecap knickers koala krypton
laboratory ladder lakefront lantern laptop laryngitis lasagna latch laundry
lavender laxative lazybones lecturer leftover leggings leisure lemon length
leopard leprechaun lettuce leukemia levers lewdness liability library
licorice lifeboat lightbulb likewise lilac limousine lint lioness lipstick
liquid listless litter liverwurst lizard llama luau lubricant lucidity
ludicrous luggage lukewarm lullaby lumberjack lunchbox luridness luscious
luxurious lyrics macaroni maestro magazine mahogany maimed majority makeover
malformed mammal mango mapmaker marbles massager matchstick maverick maximum
mayonnaise moaning mobilize moccasin modify moisture molecule momentum
monastery moonshine mortuary mosquito motorcycle mousetrap movie mower
mozzarella muckiness mudflow mugshot mule mummy mundane muppet mural mustard
mutation myriad myspace myth nail namesake nanosecond napkin narrator
nastiness natives nautically navigate nearest nebula nectar nefarious
negotiator neither nemesis neoliberal nephew nervously nest netting neuron
nevermore nextdoor nicotine niece nimbleness nintendo nirvana nuclear nugget
nuisance nullify numbing nuptials nursery nutcracker nylon oasis oat
obediently obituary object obliterate obnoxious observer obtain obvious
occupation oceanic octopus ocular office oftentimes oiliness ointment older
olympics omissible omnivorous oncoming onion onlooker onstage onward onyx
oomph opaquely opera opium opossum opponent optical opulently oscillator
osmosis ostrich otherwise ought outhouse ovation oven owlish oxford oxidize
oxygen oyster ozone pacemaker padlock pageant pajamas palm pamphlet
pantyhose paprika parakeet passport patio pauper pavement payphone pebble
peculiarly pedometer pegboard pelican penguin peony pepperoni peroxide
pesticide petroleum pewter pharmacy pheasant phonebook phrasing physician
plank pledge plotted plug plywood pneumonia podiatrist poetic pogo poison
poking policeman poncho popcorn porcupine postcard poultry powerboat prairie
pretzel princess propeller prune pry pseudo psychopath publisher pucker
pueblo pulley pumpkin punchbowl puppy purse pushup putt puzzle pyramid
python quarters quesadilla quilt quote racoon radish ragweed railroad
rampantly rancidity rarity raspberry ravishing rearrange rebuilt receipt
reentry refinery register rehydrate reimburse rejoicing rekindle relic
remote renovator reopen reporter request rerun reservoir retriever reunion
revolver rewrite rhapsody rhetoric rhino rhubarb rhyme ribbon riches ridden
rigidness rimmed riptide riskily ritzy riverboat roamer robe rocket romancer
ropelike rotisserie roundtable royal rubber rudderless rugby ruined rulebook
rummage running rupture rustproof sabotage sacrifice saddlebag saffron
sainthood saltshaker samurai sandworm sapphire sardine sassy satchel sauna
savage saxophone scarf scenario schoolbook scientist scooter scrapbook
sculpture scythe secretary sedative segregator seismology selected semicolon
senator septum sequence serpent sesame settler severely shack shelf shirt
shovel shrimp shuttle shyness siamese sibling siesta silicon simmering
singles sisterhood sitcom sixfold sizable skateboard skeleton skies skulk
skylight slapping sled slingshot sloth slumbering smartphone smelliness
smitten smokestack smudge snapshot sneezing sniff snowsuit snugness speakers
sphinx spider splashing sponge sprout spur spyglass squirrel statue
steamboat stingray stopwatch strawberry student stylus suave subway suction
suds suffocate sugar suitcase sulphur superstore surfer sushi swan
sweatshirt swimwear sword sycamore syllable symphony synagogue syringes
systemize tablespoon taco tadpole taekwondo tagalong takeout tallness tamale
tanned tapestry tarantula tastebud tattoo tavern thaw theater thimble thorn
throat thumb thwarting tiara tidbit tiebreaker tiger timid tinsel tiptoeing
tirade tissue tractor tree tripod trousers trucks tryout tubeless tuesday
tugboat tulip tumbleweed tupperware turtle tusk tutorial tuxedo tweezers
twins tyrannical ultrasound umbrella umpire unarmored unbuttoned uncle
underwear unevenness unflavored ungloved unhinge unicycle unjustly unknown
unlocking unmarked unnoticed unopened unpaved unquenched unroll unscrewing
untied unusual unveiled unwrinkled unyielding unzip upbeat upcountry update
upfront upgrade upholstery upkeep upload uppercut upright upstairs uptown
upwind uranium urban urchin urethane urgent urologist username usher utensil
utility utmost utopia utterance vacuum vagrancy valuables vanquished
vaporizer varied vaseline vegetable vehicle velcro vendor vertebrae
vestibule veteran vexingly vicinity videogame viewfinder vigilante village
vinegar violin viperfish virus visor vitamins vivacious vixen vocalist vogue
voicemail volleyball voucher voyage vulnerable waffle wagon wakeup walrus
wanderer wasp water waving wheat whisper wholesaler wick widow wielder
wifeless wikipedia wildcat windmill wipeout wired wishbone wizardry
wobbliness wolverine womb woolworker workbasket wound wrangle wreckage
wristwatch wrongdoing xerox xylophone yacht yahoo yard yearbook yesterday
yiddish yield yo-yo yodel yogurt yuppie zealot zebra zeppelin zestfully
zigzagged zillion zipping zirconium zodiac zombie zookeeper zucchini
"""
WORDS = tuple(_WORDS_TEXT.split())

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64u(text: str) -> Optional[bytes]:
    if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        return None
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        return None


def _hmac(key: bytes, *parts) -> bytes:
    msg = b"\x00".join(p if isinstance(p, bytes) else str(p).encode("utf-8") for p in parts)
    return hmac.new(key, msg, hashlib.sha256).digest()


def _now() -> float:
    """The clock sessions run on (tests replace it)."""
    return time.monotonic()


def _wall() -> float:
    """Seconds since 1970 (tests replace it)."""
    return time.time()


def _audit(event: str, detail: dict) -> None:
    """An audit line. Ids and states only - never a key, secret, code or hash."""
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:
        pass


def _publish(kind: str, data: dict) -> None:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
    except Exception:
        pass


def _hide(*values) -> None:
    """Keep a secret out of this process's log (jarvis_scrub, layer 1)."""
    try:
        import jarvis_scrub
        for v in values:
            if v:
                jarvis_scrub.register_secret(v)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# The sums (design 6.2) - HMAC-SHA256, base64url without padding
# ---------------------------------------------------------------------------


def normalise_code(text) -> Optional[str]:
    """The typed code as the sums use it: upper case, spaces and "-" gone, O
    read as 0, I and L as 1. None unless exactly 8 characters of the
    alphabet remain."""
    if not isinstance(text, str):
        return None
    t = text.upper().replace(" ", "").replace("-", "")
    t = t.replace("O", "0").replace("I", "1").replace("L", "1")
    if len(t) != 8 or any(c not in CODE_ALPHABET for c in t):
        return None
    return t


def show_code(code: str) -> str:
    """K7QM4TXD -> K7QM-4TXD."""
    return f"{code[:4]}-{code[4:]}"


def code_key(code: str) -> bytes:
    """K for method "code": SHA256("jarvis-pair-code-v1" \\0 CODE)."""
    return hashlib.sha256(CODE_SALT + b"\x00" + code.encode("ascii")).digest()


def transcript(method: str, ref: str, phone_nonce: str, name: str) -> bytes:
    """T = "jarvis-pair-v1" \\0 method \\0 ref \\0 phone_nonce \\0 name."""
    return b"\x00".join(s.encode("utf-8") for s in (PROOF_LABEL, method, ref, phone_nonce, name))


def claim_proof(k: bytes, t: bytes) -> str:
    return _b64u(_hmac(k, b"claim", t))


def pc_proof(k: bytes, t: bytes, pc_nonce: str) -> str:
    return _b64u(_hmac(k, b"pc", t, pc_nonce))


def word_numbers(k: bytes, t: bytes, pc_nonce: str) -> list:
    d = _hmac(k, b"words", t, pc_nonce)
    return [(d[2 * i] * 256 + d[2 * i + 1]) % 1296 for i in range(4)]


def words_for(numbers) -> list:
    return [WORDS[n] for n in numbers]


def collect_proof(k: bytes, pair_id: str, phone_nonce: str) -> str:
    return _b64u(_hmac(k, b"collect", pair_id, phone_nonce))


def name_ok(name) -> bool:
    """1-40 characters (Unicode code points): letters and digits of any
    script, space, and - _ . ' ( ). Nothing else - no control or
    right-to-left characters, no line breaks: the name is shown on an
    approval card, so it must not be able to fake the card's words. Refused
    when outside the rule, never cleaned (it is part of the sums)."""
    if not isinstance(name, str) or not 1 <= len(name) <= NAME_MAX:
        return False
    for c in name:
        if c in _NAME_EXTRA:
            continue
        if unicodedata.category(c)[0] not in ("L", "N"):
            return False
    return True


def label_ok(text) -> bool:
    """The owner's own label for a device (docs/MULTI-DEVICE-DESIGN.md).

    The SAME rule as `name_ok`, and for the same reason: a label is shown on
    an approval card (`card_text` below) and in both apps' device lists, so
    it must not be able to fake a card's words. The empty string is allowed
    and means "no label": the device goes back to the name it gave itself.
    Letters and digits of any script, space, and - _ . ' ( ) only - the same
    `_NAME_EXTRA` set `name_ok` uses, so a label can never be made of
    characters a paired name could not be. Never cleaned, only refused:
    silently rewording what the owner typed is how a label stops matching
    what he sees on the phone."""
    if text == "":
        return True
    return name_ok(text)


#: What a PAIRED device may say it is (docs/MULTI-DEVICE-DESIGN.md, the laptop
#: client). "pc" is deliberately NOT here: this PC's own row is the host, and a
#: paired device claiming to be one would put a second "PC" on the list. Nothing
#: in this module authorises on `kind` - it is display only - so this is narrower
#: than it strictly needs to be, on purpose.
DEVICE_KINDS = ("phone", "laptop", "tablet")

#: Said when a client claims a kind that is not one of DEVICE_KINDS.
KIND_BAD = ('A paired device can say it is a "phone", a "laptop" or a "tablet". '
            "Nothing was paired.")
#: This PC's own row in the device list, and the name a label may not take.
HOST_SHOWN = "This PC"
#: Said when a label would leave two rows reading the same thing.
LABEL_TAKEN = ('Another device on this list is already called "{name}". Pick a '
               "different name so you can tell them apart - or remove that device "
               "first.")


def kind_ok(text) -> bool:
    """True for a kind a paired device may claim. A client that says nothing is
    a phone, so every app written before this reads exactly as it did."""
    return isinstance(text, str) and text in DEVICE_KINDS


def _label_key(text: str) -> str:
    """How two names are compared for the collision rule: case and spacing are
    forgiven, because two rows that differ only in case read the same on
    screen."""
    return " ".join(str(text or "").split()).casefold()


def _label_taken(doc, device_id: str, text: str) -> str:
    """The row already showing `text`, or "" when the label is free.

    Compared against what each OTHER row would SHOW (`row_shown`: its label,
    else the name it gave itself), and against this PC's own row - a label that
    repeats any of those leaves two rows reading the same thing, which is a trap
    for the person reading the list to decide what to remove."""
    key = _label_key(text)
    if key == _label_key(HOST_SHOWN):
        return HOST_SHOWN
    for r in list(doc.get("devices") or []):
        if r.get("id") == device_id or r.get("removed") or not r.get("token_sha256"):
            continue
        shown = row_shown(r)
        if _label_key(shown) == key:
            return shown
    return ""


# ---------------------------------------------------------------------------
# What a device is called (docs/MULTI-DEVICE-DESIGN.md, first slice)
# ---------------------------------------------------------------------------


def row_shown(row: Optional[dict]) -> str:
    """The name to show for a registry row: the owner's label when he made
    one, else the name the device gave itself at pairing ("Pixel 9"), else
    the row's id. ONE rule for both apps, the approval card and this PC's own
    command line - so the list on the PC and the sentence on a card can never
    word the same device differently."""
    row = row if isinstance(row, dict) else {}
    label = row.get("label")
    if isinstance(label, str) and label.strip():
        return label
    name = row.get("name")
    if isinstance(name, str) and name.strip():
        return name
    return str(row.get("id") or "")


def _nonce_ok(text) -> bool:
    raw = _unb64u(text)
    return isinstance(text, str) and len(text) == 22 and raw is not None and len(raw) == 16


# ---------------------------------------------------------------------------
# The QR text (design 8.4) and the address the desktop gives (6.1)
# ---------------------------------------------------------------------------


def _own_network(host: str) -> bool:
    try:
        import jarvis_local_http
        return bool(jarvis_local_http._own_network(host))
    except Exception:
        return False


def phone_host(address) -> Optional[str]:
    """The address as the QR code carries it, or None when the phone could
    not use it: the shared own-networks rule AND a name ending .ts.net or
    .nord, lower case, [a-z0-9.-], 1-253 characters. One trailing dot is
    dropped; upper case is lowered."""
    if not isinstance(address, str):
        return None
    h = address.strip().lower()
    if h.endswith("."):
        h = h[:-1]
    if not _HOST_RE.fullmatch(h) or not h.endswith(PHONE_SUFFIXES):
        return None
    if h.startswith((".", "-")) or ".." in h:
        return None
    return h if _own_network(h) else None


def address_problem(address) -> str:
    """The phone's own sentence for an address it could not use."""
    shown = address if isinstance(address, str) else ""
    shown = shown.strip()
    unshown = (not shown) or any(c == "@" or c.isspace() or unicodedata.category(c)[0] == "C"
                                 for c in shown)
    host = shown.lower().rstrip(".")
    on_own = bool(shown) and _own_network(host)
    text = ADDRESS_NOT_A_NAME if on_own else ADDRESS_OFF_NETWORK
    return text.replace("{address} ", "") if unshown else text.replace("{address}", shown)


def qr_text(host: str, port: int, pair_id: str, secret: bytes, expires: int) -> str:
    return f"{QR_SCHEME}{QR_VERSION}/{host}/{port}/{pair_id}/{_b64u(secret)}/{expires}"


def browser_link(host: str, port: int, pair_id: str, secret: bytes) -> str:
    """The web address "Sign in a browser" shows as a QR code. The one-time
    secret sits after `#`, which a browser never sends to a server, so it is in
    no request and no server log."""
    return f"http://{host}:{port}{BROWSER_PATH}#1.{pair_id}.{_b64u(secret)}"


class QrError(ValueError):
    """`reason` is "newer" (another version) or "invalid"."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def parse_qr(text) -> dict:
    """The QR text, checked the strict way all three apps check it. Raises
    QrError("newer") for a version other than 1, QrError("invalid") for
    anything else that is not exactly the shape."""
    if not isinstance(text, str) or not text.startswith(QR_SCHEME):
        raise QrError("invalid")
    parts = text[len(QR_SCHEME):].split("/")
    if len(parts) != 6:
        raise QrError("invalid")
    version, host, port, pair_id, secret, expires = parts
    if not re.fullmatch(r"[1-9][0-9]{0,8}", version):
        raise QrError("invalid")
    if version != QR_VERSION:
        raise QrError("newer")
    if phone_host(host) != host:
        raise QrError("invalid")
    if not re.fullmatch(r"[1-9][0-9]{0,4}", port) or not 1 <= int(port) <= 65535:
        raise QrError("invalid")
    if not re.fullmatch(r"[0-9a-f]{16}", pair_id):
        raise QrError("invalid")
    raw = _unb64u(secret)
    if len(secret) != 22 or raw is None or len(raw) != 16:
        raise QrError("invalid")
    if not re.fullmatch(r"[0-9]{10}", expires):
        raise QrError("invalid")
    return {"host": host, "port": int(port), "pair_id": pair_id, "secret": raw,
            "expires": int(expires)}


# ---------------------------------------------------------------------------
# Where a request comes from
# ---------------------------------------------------------------------------

_MESH_NETS = (ipaddress.ip_network("100.64.0.0/10"),        # Tailscale and NordVPN Meshnet
              ipaddress.ip_network("fd7a:115c:a1e0::/48"))  # Tailscale IPv6


def _mesh_nets() -> tuple:
    """The two mesh ranges, from jarvis_local_http's own list (one rule)."""
    try:
        import jarvis_local_http
        found = tuple(n for n in jarvis_local_http._OWN_NETS
                      if str(n) in ("100.64.0.0/10", "fd7a:115c:a1e0::/48"))
        if len(found) == 2:
            return found
    except Exception:
        pass
    return _MESH_NETS


def _ip(text):
    try:
        ip = ipaddress.ip_address(str(text or "").split("%", 1)[0].strip("[] "))
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def from_this_pc(peer, local=None, own=None) -> bool:
    """jarvis_owner_check.from_this_pc - the one rule. Without that module:
    loopback, the connection's own address, or anything unplaceable."""
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.from_this_pc(peer, local, own))
    except Exception:
        p = _ip(peer)
        if p is None or p.is_loopback or p.is_unspecified:
            return True
        lo = _ip(local)
        return lo is not None and p == lo


def mesh_peer(peer, local=None, own=None) -> str:
    """"mesh" for another of the owner's devices on Tailscale or Meshnet,
    "this_pc" for this PC (even over its own mesh address), "no" else."""
    if from_this_pc(peer, local, own):
        return "this_pc"
    p = _ip(peer)
    if p is not None and any(p.version == n.version and p in n for n in _mesh_nets()):
        return "mesh"
    return "no"


def _peer_local(handler):
    peer = (getattr(handler, "client_address", None) or ("",))[0]
    try:
        local = handler.connection.getsockname()[0]
    except Exception:
        local = None
    return peer, local


# ---------------------------------------------------------------------------
# The registry (design section 4)
# ---------------------------------------------------------------------------


def _config_dir() -> Path:
    """The same folder every other switch here uses, found the same way."""
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def registry_path() -> Path:
    return _config_dir() / "devices" / "registry.json"


# ---------------------------------------------------------------------------
# What each paired phone may do (the per-phone abilities page, 2026-12-11)
# ---------------------------------------------------------------------------
#
# Everything is ON for every device unless the owner switched it OFF, so a
# registry written before this existed behaves exactly as it did. A row holds
# only the ids that are OFF (`abilities_off`); an id this build does not know
# is kept and ignored, so going back to an older build loses nothing.
#
# Enforced HERE, in the token check, by the route's path - so a switched-off
# ability is refused for that one device whichever module owns the route, and
# a module added later cannot forget to check. The refusal is a 423 (Locked)
# with `"reason": "ability_off"` (a 401 or 403 would tell the phone its KEY is
# bad, which is false, and the phone would offer to pair it again). Only a device key is checked: the PC itself
# and the old shared key are never narrowed by this. Switching an ability ON or
# OFF is done from this PC only: a phone must never be able to widen what it
# may do.

#: (id, what to show, the route prefixes it covers). A prefix matches the path
#: itself and anything below it (`/api/media` matches `/api/media/control`,
#: never `/api/mediaX`).
ABILITIES = (
    ("media", "Control the PC's music and video (play, pause, next)", ("/api/media",)),
    ("notifications", "Send its notifications to Atlas (once you have turned that on)",
     ("/api/notifications/phone",)),
    ("upload", "Send files and photos to this PC", ("/api/upload",)),
    ("receive_files", "Receive files this PC sends to it",
     ("/api/files/send", "/api/files/download", "/api/files/ack")),
    # Battery both ways (2026-12-12). A number and a yes/no, nothing else.
    ("battery", "Tell this PC how full its battery is", ("/api/devices/battery",)),
    ("pc_battery", "See how full this PC's battery is", ("/api/pc/battery",)),
    # One-button clipboard push (2026-12-12): only when someone presses a button.
    ("clip_send", "Send its clipboard to this PC when you press the button", ("/api/clip/push",)),
    ("clip_receive", "Receive the clipboard you send from this PC",
     ("/api/clip/inbox", "/api/clip/clear")),
    # Connect an account from the phone (2026-12-23). Saving still needs the
    # phone's fingerprint or PIN.
    ("connect_accounts", "Connect accounts from this phone (typing their passwords here)",
     ("/api/connect-account",)),
)
ABILITY_IDS = tuple(a[0] for a in ABILITIES)
ABILITY_OFF_WORDS = ("{what} is switched off for this phone on the PC. "
                     "To allow it again, open Settings, Devices on the PC.")


def ability_for_path(path) -> Optional[str]:
    """The ability id a request path belongs to, or None (most routes belong
    to none, and are never narrowed)."""
    try:
        route = urlsplit(str(path or "")).path.rstrip("/")
    except Exception:
        return None
    for ability_id, _what, prefixes in ABILITIES:
        for prefix in prefixes:
            if route == prefix or route.startswith(prefix + "/"):
                return ability_id
    return None


def abilities_off(row: Optional[dict]) -> list:
    """The ability ids switched OFF on one registry row, only known ones, in
    catalogue order."""
    raw = (row or {}).get("abilities_off")
    if not isinstance(raw, list):
        return []
    return [a for a in ABILITY_IDS if a in raw]


def ability_blocked(device_id: str, path) -> Optional[str]:
    """The ability id that is switched off for this device AND covers this
    path, else None. Fails OPEN on an unreadable registry: the key check just
    before it already needed that registry, so this cannot be reached with one."""
    ability_id = ability_for_path(path)
    if ability_id is None:
        return None
    try:
        doc, why = load()
        if why:
            return None
        row = _live_row(doc, device_id)
    except Exception:
        return None
    return ability_id if ability_id in abilities_off(row) else None


def ability_words(ability_id: str) -> str:
    what = next((w for i, w, _p in ABILITIES if i == ability_id), ability_id)
    return ABILITY_OFF_WORDS.format(what=what[:1].upper() + what[1:])


def abilities_view(row: Optional[dict]) -> list:
    """What GET /api/devices shows for one phone: every ability, on or off."""
    off = set(abilities_off(row))
    return [{"id": i, "what": w, "on": i not in off} for i, w, _p in ABILITIES]


def set_ability(body, *, here: bool) -> tuple:
    """POST /api/devices/abilities {"id", "ability", "on"} - switch ONE
    ability of ONE paired phone on or off. This PC only, no card: the owner
    is at the PC pressing a switch, the same shape as Remove and Label, and a
    phone can never reach it (so a phone cannot widen itself). Turning
    everything on is the starting state, so there is nothing to approve."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    if not isinstance(body, dict) or set(body) != {"id", "ability", "on"} \
            or not isinstance(body["id"], str) or not isinstance(body["ability"], str) \
            or not isinstance(body["on"], bool):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": 'need {"id": "<one device id>", "ability": "<one ability>", '
                              '"on": true or false} and nothing else'}
    device_id, ability_id, on = body["id"], body["ability"], body["on"]
    if device_id == "pc":
        return 400, {"ok": False, "reason": "not_narrowable",
                     "error": "This PC is not limited. Only paired phones have these switches."}
    if not _ID_RE.fullmatch(device_id):
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    if ability_id not in ABILITY_IDS:
        return 400, {"ok": False, "reason": "no_such_ability", "error": "No such ability."}
    holder = {}

    def change(doc):
        row = _live_row(doc, device_id)
        if row is None:
            return
        off = [a for a in (row.get("abilities_off") or []) if isinstance(a, str)]
        off = [a for a in off if a != ability_id]
        if not on:
            off.append(ability_id)
        row["abilities_off"] = off
        holder.update(shown=row_shown(row), rows=abilities_view(row))

    try:
        _mutate(change)
    except Broken:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The device list could not be written "
                                           f"({type(exc).__name__})."}
    if "shown" not in holder:
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    # Ids only: never a name the owner typed (the same rule the label route keeps).
    _audit("devices.ability", {"id": device_id, "ability": ability_id, "on": on})
    _publish("devices", {})
    what = next(w for i, w, _p in ABILITIES if i == ability_id)
    return 200, {"ok": True, "id": device_id, "ability": ability_id, "on": on,
                 "abilities": holder["rows"],
                 "said": f"{holder['shown']} {'may now' if on else 'may no longer'}: {what[:1].lower() + what[1:]}."}


# ---------------------------------------------------------------------------
# Battery both ways (2026-12-12, KDE Connect idea 2 - ideas only)
# ---------------------------------------------------------------------------
#
# A paired phone tells the PC how full its battery is (`POST
# /api/devices/battery`), and a paired phone can ask how full the PC's is
# (`GET /api/pc/battery`). Only a percentage and "charging or not", and a
# phone's reading is kept IN MEMORY ONLY (never written to the registry or the
# audit log, and gone when Atlas restarts). Each direction is one of the
# per-phone switches above (`battery`, `pc_battery`), on by default because it
# is a number. A reading older than BATTERY_FRESH_S is not shown as current.

BATTERY_FRESH_S = 6 * 3600
_BATTERY: dict = {}          # device id -> {"percent", "charging", "at"}
_BATTERY_LOCK = threading.Lock()


def _battery_bad(error: str) -> tuple:
    return 400, {"ok": False, "reason": "bad_request", "error": error}


def set_battery(body, *, you: str) -> tuple:
    """POST /api/devices/battery {"percent": 0-100, "charging": bool} - what a
    paired phone says about itself. Only a device key may say it (the answer
    to "which phone?" is the key, never a field in the body), and only about
    itself."""
    if not _ID_RE.fullmatch(str(you or "")):
        return 400, {"ok": False, "reason": "not_a_device",
                     "error": "Only a paired phone can report its battery."}
    if not isinstance(body, dict) or set(body) != {"percent", "charging"}:
        return _battery_bad('need {"percent": 0 to 100, "charging": true or false} and nothing else')
    percent, charging = body["percent"], body["charging"]
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100 \
            or not isinstance(charging, bool):
        return _battery_bad('"percent" is a whole number from 0 to 100 and "charging" is true or false')
    changed = False
    with _BATTERY_LOCK:
        before = _BATTERY.get(you)
        _BATTERY[you] = {"percent": percent, "charging": charging, "at": int(_wall())}
        changed = before is None or before["percent"] != percent or before["charging"] != charging
    if changed:
        _publish("devices", {})
    return 200, {"ok": True}


def battery_of(device_id: str) -> Optional[dict]:
    """The phone's last reading if it is fresh, else None."""
    with _BATTERY_LOCK:
        row = _BATTERY.get(device_id)
    if row is None or _wall() - row["at"] > BATTERY_FRESH_S:
        return None
    return dict(row)


def _read_pc_battery() -> Optional[dict]:
    """This PC's battery as {"percent", "charging"}, or None when there is none
    (a desktop) or it cannot be read. Windows only, through the system call
    Windows itself offers; nothing is installed or run."""
    try:
        if sys.platform != "win32":
            return None
        import ctypes

        class _Power(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

        status = _Power()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        if status.BatteryFlag & 128 or status.BatteryFlag == 255 or status.BatteryLifePercent > 100:
            return None
        return {"percent": int(status.BatteryLifePercent),
                "charging": bool(status.BatteryFlag & 8)}
    except Exception:
        return None


#: Swapped by the tests, so no test depends on the machine it runs on.
PC_BATTERY_READER: Callable = _read_pc_battery


def pc_battery() -> tuple:
    """GET /api/pc/battery - `{"ok", "present", "percent", "charging", "at"}`.
    `present` is false for a PC with no battery (most desktops): that is an
    answer, not an error, and the phone says so in words."""
    try:
        read = PC_BATTERY_READER()
    except Exception:
        read = None
    if not read:
        return 200, {"ok": True, "present": False}
    return 200, {"ok": True, "present": True, "percent": read["percent"],
                 "charging": bool(read["charging"]), "at": int(_wall())}


# ---------------------------------------------------------------------------
# One-button clipboard push (2026-12-12, KDE Connect idea 3 - ideas only)
# ---------------------------------------------------------------------------
#
# NOT a synced clipboard. Text moves only when a person presses a button on the
# sending device, and it lands in a HOLDING SLOT on the other one - nothing is
# ever written into the other device's own clipboard until a person presses
# Copy there. So a stolen phone key cannot swap what the owner pastes on the PC
# (the classic "replaced wallet address" trick), and the PC cannot do it to the
# phone. One slot each way, in memory only (never the registry, never the audit
# log, gone on restart), CLIP_MAX characters, forgotten after CLIP_TTL_S.
# The audit line says a device id and a LENGTH, never the text: a clipboard is
# where a copied password sits.

CLIP_MAX = 20000
CLIP_TTL_S = 600
_CLIP: dict = {"to_phone": None, "from_phone": None}
_CLIP_LOCK = threading.Lock()
CLIP_WORDS = {
    "empty": "There is nothing to send: the clipboard is empty.",
    "too_long": "That is too long to send (the most is {n} characters).",
    "bad_text": "That text cannot be sent.",
}


def _clip_text(body) -> tuple:
    """(text, error answer or None) for a body of exactly {"text": str}."""
    if not isinstance(body, dict) or set(body) != {"text"} or not isinstance(body["text"], str):
        return None, (400, {"ok": False, "reason": "bad_request",
                            "error": 'need {"text": "<what to send>"} and nothing else'})
    text = body["text"]
    if not text.strip():
        return None, (400, {"ok": False, "reason": "empty", "error": CLIP_WORDS["empty"]})
    if len(text) > CLIP_MAX:
        return None, (400, {"ok": False, "reason": "too_long",
                            "error": CLIP_WORDS["too_long"].format(n=CLIP_MAX)})
    if "\x00" in text:
        return None, (400, {"ok": False, "reason": "bad_text", "error": CLIP_WORDS["bad_text"]})
    return text, None


def _clip_slot(which: str) -> Optional[dict]:
    with _CLIP_LOCK:
        slot = _CLIP.get(which)
        if slot is not None and _wall() - slot["at"] > CLIP_TTL_S:
            _CLIP[which] = slot = None
        return dict(slot) if slot else None


def _clip_view(slot: Optional[dict], *, text: bool) -> dict:
    if not slot:
        return {"ok": True, "has": False}
    out = {"ok": True, "has": True, "chars": len(slot["text"]), "at": slot["at"],
           "expires_in": max(0, int(CLIP_TTL_S - (_wall() - slot["at"])))}
    if slot.get("from"):
        out["from"] = slot["from"]
    if text:
        out["text"] = slot["text"]
    return out


def clip_push(body, *, you: str) -> tuple:
    """POST /api/clip/push {"text"} - a phone's button. Only a device key, and
    it lands in the PC's holding slot; it writes to no clipboard."""
    if not _ID_RE.fullmatch(str(you or "")):
        return 400, {"ok": False, "reason": "not_a_device",
                     "error": "Only a paired phone can send its clipboard to this PC."}
    text, bad = _clip_text(body)
    if bad:
        return bad
    try:
        doc, why = load()
        shown = row_shown(_live_row(doc, you)) if not why else ""
    except Exception:
        shown = ""
    with _CLIP_LOCK:
        _CLIP["from_phone"] = {"text": text, "at": int(_wall()), "from": shown or "your phone"}
    _audit("devices.clip_push", {"id": you, "chars": len(text)})
    _publish("devices", {})
    return 200, {"ok": True, "chars": len(text)}


def clip_send(body, *, here: bool) -> tuple:
    """POST /api/clip/send {"text"} - the PC's button. PC only; it lands in the
    phone's holding slot and writes to no phone clipboard."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    text, bad = _clip_text(body)
    if bad:
        return bad
    with _CLIP_LOCK:
        _CLIP["to_phone"] = {"text": text, "at": int(_wall())}
    _audit("devices.clip_send", {"chars": len(text)})
    _publish("devices", {})
    return 200, {"ok": True, "chars": len(text)}


def clip_inbox() -> tuple:
    """GET /api/clip/inbox - what the PC is holding for the phone (text included)."""
    return 200, _clip_view(_clip_slot("to_phone"), text=True)


def clip_held(*, here: bool) -> tuple:
    """GET /api/clip/held - what the PC is holding from a phone. PC only."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    return 200, _clip_view(_clip_slot("from_phone"), text=True)


def clip_clear(body, *, here: bool) -> tuple:
    """POST /api/clip/clear {"which": "to_phone" | "from_phone"}. The PC may
    clear either slot; a phone may clear only what was sent to it."""
    if not isinstance(body, dict) or set(body) != {"which"} or body["which"] not in _CLIP:
        return 400, {"ok": False, "reason": "bad_request",
                     "error": "Say which held item to clear: the one waiting for the phone, or the one that came from the phone."}
    if body["which"] == "from_phone" and not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    with _CLIP_LOCK:
        _CLIP[body["which"]] = None
    _publish("devices", {})
    return 200, {"ok": True}


def _empty() -> dict:
    return {"version": 1, "devices": [],
            "shared": {"retired": False, "retired_at": None,
                       "last_other_seen": None, "last_other_address": None}}


class Broken(Exception):
    """The registry cannot be read or does not have the right shape."""


def _valid(doc) -> dict:
    if not isinstance(doc, dict) or doc.get("version") != 1:
        raise Broken("version")
    devices = doc.get("devices")
    shared = doc.get("shared")
    if not isinstance(devices, list) or not isinstance(shared, dict):
        raise Broken("shape")
    seen = set()
    for row in devices:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) \
                or not _ID_RE.fullmatch(row["id"]) or row["id"] in seen:
            raise Broken("device id")
        seen.add(row["id"])
        h = row.get("token_sha256")
        if not isinstance(h, str) or not (h == "" or _HEX64.fullmatch(h)):
            raise Broken("device hash")
        if not isinstance(row.get("name"), str):
            raise Broken("device name")
        # `label`: the owner's own name for this device, added 2026-10-09
        # (docs/MULTI-DEVICE-DESIGN.md). ABSENT IN EVERY ROW WRITTEN BEFORE
        # IT, so it is optional on read and read as "" when it is missing -
        # an older registry must never count as broken, and a fresh install
        # must never see one. Checked with the SAME rule a new label is
        # refused by, so a hand-edited file cannot put characters into an
        # approval card that `label()` would have refused.
        label = row.get("label")
        if label is not None and not (isinstance(label, str) and label_ok(label)):
            raise Broken("device label")
        off = row.get("abilities_off")
        if off is not None and not (isinstance(off, list) and all(isinstance(a, str) for a in off)):
            raise Broken("device abilities")
    # `mint`: which ways of making a browser/laptop key are allowed, added
    # 2026-12-12. Absent in every registry written before it, so optional and
    # read as both on (`mint_methods`).
    mint = doc.get("mint")
    if mint is not None and not (isinstance(mint, dict) and all(
            k in MINT_METHODS and isinstance(v, bool) for k, v in mint.items())):
        raise Broken("mint")
    if not isinstance(shared.get("retired"), bool):
        raise Broken("shared")
    base = _empty()["shared"]
    base.update(shared)
    doc["shared"] = base
    return doc


_REG_LOCK = threading.RLock()
_CACHE: dict = {"stamp": None, "doc": None, "why": ""}


def _stamp(p: Path):
    try:
        st = p.stat()
    except FileNotFoundError:
        return "missing"
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def load() -> tuple:
    """(registry, why). `why` is "" when it was read (or does not exist yet -
    an empty registry, today's behaviour); otherwise the registry is empty
    and every caller must treat it as broken. Cached until the file
    changes, so a request costs one stat()."""
    p = registry_path()
    with _REG_LOCK:
        stamp = _stamp(p)
        if stamp is not None and stamp == _CACHE["stamp"] and _CACHE["doc"] is not None:
            return _CACHE["doc"], _CACHE["why"]
        if stamp == "missing":
            doc, why = _empty(), ""
        else:
            try:
                doc, why = _valid(json.loads(p.read_text(encoding="utf-8"))), ""
            except Exception as exc:  # noqa: BLE001 - e.g. RecursionError on a deeply nested file
                doc, why = _empty(), f"unreadable ({type(exc).__name__})"
        _CACHE.update(stamp=stamp, doc=doc, why=why)
        return doc, why


def _write(doc: dict) -> None:
    p = registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    _CACHE.update(stamp=_stamp(p), doc=doc, why="")


def _mutate(fn: Callable[[dict], object]):
    """Read, change and write the registry under the lock (a temporary file
    renamed over the old one, so a crash never leaves half a file). Raises
    Broken rather than write over a registry that could not be read."""
    with _REG_LOCK:
        doc, why = load()
        if why:
            raise Broken(why)
        doc = json.loads(json.dumps(doc))        # never change the cached copy in place
        out = fn(doc)
        _write(doc)
        return out


def start_fresh() -> str:
    """Move an unreadable registry aside as registry.json.broken-<time> and
    start an empty one. Every phone then pairs again. Only from this PC's
    command line - there is no route for it."""
    p = registry_path()
    with _REG_LOCK:
        _doc, why = load()
        if not why:
            return "The device list reads fine - nothing was changed."
        aside = p.with_name(f"{p.name}.broken-{int(_wall())}")
        os.replace(p, aside)
        _write(_empty())
    return f"The unreadable device list was moved aside to {aside.name}; every phone pairs again."


def _live_row(doc: dict, device_id: str) -> Optional[dict]:
    for row in doc.get("devices", ()):
        if row.get("id") == device_id and not row.get("removed") and row.get("token_sha256"):
            return row
    return None


def is_live(device_id: str) -> bool:
    """True while `device_id` is paired and not removed. False when the
    registry cannot be read (fail closed for other devices)."""
    try:
        doc, why = load()
    except Exception:
        return False
    return not why and _live_row(doc, device_id) is not None


def _first_pairing(doc: dict) -> bool:
    """True while NO device holds a key of its own - the shared key's window.

    Read the way `devices()` reads a live row (not removed, and a token hash),
    so "a device of its own" cannot mean one thing here and another there. The
    shared key is the bootstrap for the first device; once one has a key, the
    QR path has been proven on this PC and the shared key stops being a way in
    for anybody else (module docstring, "THE OLD SHARED KEY IS A BOOTSTRAP").
    """
    for row in doc.get("devices", ()):
        if row.get("token_sha256") and not row.get("removed"):
            return False
    return True


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def check_device_key(key: str) -> tuple:
    """(device id or None, why refused or None). `why` is "device_removed"
    for a well-formed key whose device is unknown, removed, or holds another
    key; None when the key is malformed or the registry is unreadable
    (nothing is claimed that is not known)."""
    m = _KEY_RE.fullmatch(key or "")
    if not m:
        return None, None
    try:
        doc, why = load()
    except Exception:
        return None, None
    if why:
        return None, None
    row = _live_row(doc, m.group(1))
    if row is None or not hmac.compare_digest(row["token_sha256"], _hash(key)):
        return None, "device_removed"
    return row["id"], None


# ---- last seen, written at most once a minute ----------------------------

_SEEN: dict = {}           # id -> minute last used (memory)
_SEEN_WRITTEN: dict = {}   # id -> when it was last written
_OTHER: dict = {}          # {"at", "address"} - the shared key from another device
_SEEN_LOCK = threading.Lock()


def _minute(t: float) -> int:
    return int(t) // 60 * 60


def _note_seen(device_id: str, handler=None) -> None:
    """Note that this device was just used - at most once a minute.

    private-chat.patch: `handler` is the request's own handler. A handler that
    is HOLDING its sightings (hold_seen: the /api/chat route, whose body says
    whether the turn is private) gets the sighting stashed on itself instead
    of written; commit_seen() writes it, drop_seen() throws it away. A
    handler that is not holding is written at once, exactly as before."""
    now = _wall()
    if _seen_held(handler):
        try:
            handler._jarvis_seen_pending = ("device", device_id, now)
        except Exception:
            pass
        return
    _note_seen_now(device_id, now)


def _note_seen_now(device_id: str, now: float) -> None:
    with _SEEN_LOCK:
        _SEEN[device_id] = _minute(now)
        due = now - _SEEN_WRITTEN.get(device_id, 0.0) >= SEEN_EVERY
        if due:
            _SEEN_WRITTEN[device_id] = now
    if not due:
        return

    def change(doc):
        row = _live_row(doc, device_id)
        if row is not None:
            row["last_seen"] = _minute(now)

    try:
        _mutate(change)
    except Exception:
        pass


def _seen_held(handler) -> bool:
    """Is this request holding its registry sighting (private-chat.patch)?"""
    return bool(getattr(handler, "_jarvis_seen_hold", False))


def hold_seen(handler) -> None:
    """Hold this request's last_seen write until commit_seen()/drop_seen().

    private-chat.patch: the /api/chat turn's token check writes the device's
    last_seen BEFORE the body is read, so a private turn cannot be refused at
    the write itself. The devices wrapper holds it for the one route whose
    body can say "private", and the hud drops it after reading the body. Any
    other route, and an older hud, never calls this: their behaviour is
    unchanged."""
    try:
        handler._jarvis_seen_hold = True
    except Exception:
        pass


def drop_seen(handler) -> None:
    """A private chat, or a request that failed: throw the held sighting away.

    The `_jarvis_seen_dropped` mark is what makes the wrapper's own `finally`
    safe: an exception raised anywhere after the token check (or an early
    return before the hud could drop) drops the sighting here and commit_seen
    then writes nothing. Fail closed: a private turn with any failure at all
    still writes no last_seen."""
    try:
        handler._jarvis_seen_hold = False
        handler._jarvis_seen_pending = None
        handler._jarvis_seen_dropped = True
    except Exception:
        pass


def commit_seen(handler) -> None:
    """Write whatever the token check held - unless it was dropped.

    A dropped sighting is never written, whether it was dropped by the hud
    (private) or by the wrapper's exception path (a turn that failed). An
    ordinary, successful chat whose hud did not drop it is written once."""
    try:
        pending = getattr(handler, "_jarvis_seen_pending", None)
        dropped = bool(getattr(handler, "_jarvis_seen_dropped", False))
        handler._jarvis_seen_hold = False
        handler._jarvis_seen_pending = None
    except Exception:
        return
    if dropped or not pending:
        return
    try:
        if pending[0] == "device":
            _note_seen_now(pending[1], pending[2])
        elif pending[0] == "other":
            _note_other_now(pending[1], pending[2])
    except Exception:
        pass


def _note_other(address: str, handler=None) -> bool:
    """Remember the shared key's last use from another device. True when this
    call is the one that wrote it (at most once a minute per the lock), so the
    caller can log the same beat rather than logging every poll - a phone asks
    every couple of seconds and the audit log is the owner's to read.

    private-chat.patch: `handler` is handled exactly as in _note_seen - a
    holding /api/chat request stashes the sighting; commit_seen() writes it."""
    now = _wall()
    if _seen_held(handler):
        try:
            handler._jarvis_seen_pending = ("other", address, now)
        except Exception:
            pass
        return False
    return _note_other_now(address, now)


def _note_other_now(address: str, now: float) -> bool:
    with _SEEN_LOCK:
        _OTHER.update(at=_minute(now), address=str(address or ""))
        due = now - _SEEN_WRITTEN.get("shared", 0.0) >= SEEN_EVERY
        if due:
            _SEEN_WRITTEN["shared"] = now
    if not due:
        return False

    def change(doc):
        doc["shared"]["last_other_seen"] = _minute(now)
        doc["shared"]["last_other_address"] = str(address or "")

    try:
        _mutate(change)
    except Exception:
        pass
    return True


def _log_shared_once(what: str) -> None:
    """One audit line a minute for a shared-key decision, never the key.

    The same throttle as `_note_other`: a device with a stale shared key asks
    again every few seconds, and 30 lines a minute would bury everything else
    in the file the owner reads when something is wrong.
    """
    now = _wall()
    with _SEEN_LOCK:
        due = now - _SEEN_WRITTEN.get("shared:" + what, 0.0) >= SEEN_EVERY
        if due:
            _SEEN_WRITTEN["shared:" + what] = now
    if due:
        _audit("devices.shared", {"state": what})


# ---------------------------------------------------------------------------
# The check on every request (design 5.2 - 5.4)
# ---------------------------------------------------------------------------


def connection_allowed(handler) -> bool:
    """False once the key this open connection came in with stops working: its
    device was removed, or it used the old shared key from another device and
    that key was retired. For long-lived connections that do not write through
    `wfile` (the Live audio stream). Never raises; a check that cannot run
    says no only when a key is being watched."""
    watched = getattr(handler, "_jarvis_guard_device", None)
    if not watched:
        return True
    try:
        if watched == "shared":
            doc, why = load()
            return not why and not doc["shared"]["retired"]
        return is_live(watched)
    except Exception:
        return False


class _StreamGuard:
    """Round `handler.wfile` for a request made with a device key, or with the
    shared key from another device: every write first asks whether that key
    still works, and raises BrokenPipeError when it does not - so an open
    event stream or a streaming answer ends within one keepalive (about 10 s)
    of Remove, Retire or Cut off. Everything else passes straight through."""

    __slots__ = ("_raw", "_h")

    def __init__(self, raw, handler):
        object.__setattr__(self, "_raw", raw)
        object.__setattr__(self, "_h", handler)

    def _check(self):
        if not connection_allowed(self._h):
            raise BrokenPipeError("this device was cut off on the PC")

    def write(self, data):
        self._check()
        return self._raw.write(data)

    def writelines(self, lines):
        self._check()
        return self._raw.writelines(lines)

    def __getattr__(self, name):
        return getattr(self._raw, name)

    def __setattr__(self, name, value):
        setattr(self._raw, name, value)


def _guard(handler, device_id: Optional[str]) -> None:
    handler._jarvis_guard_device = device_id
    if device_id is None:
        return
    raw = getattr(handler, "wfile", None)
    if raw is not None and not isinstance(raw, _StreamGuard):
        handler.wfile = _StreamGuard(raw, handler)


def _say_why(handler, reason: Optional[str]) -> None:
    """Remember why THIS request's key was refused, and teach this handler's
    `_send` to add `"key": reason` to the 401 the route code writes."""
    try:
        handler._jarvis_key_refusal = (getattr(handler, "headers", None), reason)
        if getattr(handler, "_jarvis_send_wrapped", False):
            return
        original = getattr(handler, "_send", None)
        if original is None:
            return

        def _send(code, obj=None, *args, **kwargs):
            try:
                said = getattr(handler, "_jarvis_key_refusal", None)
                if (code == 401 and said and isinstance(said[1], str)
                        and said[1].startswith("ability:")
                        and said[0] is getattr(handler, "headers", None)):
                    ability_id = said[1][len("ability:"):]
                    code, obj = 423, {"ok": False, "reason": "ability_off",
                                      "ability": ability_id,
                                      "error": ability_words(ability_id)}
                if (code == 401 and said and said[1] and isinstance(obj, dict)
                        and said[0] is getattr(handler, "headers", None) and "key" not in obj):
                    obj = dict(obj, key=said[1])
            except Exception:
                pass
            return original(code, obj, *args, **kwargs)

        handler._send = _send
        handler._jarvis_send_wrapped = True
    except Exception:
        pass


def _header_key(handler) -> str:
    try:
        return str(handler.headers.get("X-Jarvis-Token") or "").strip()
    except Exception:
        return ""


def _presented_key(handler) -> str:
    """The key this request presents, in the three ways the HUD's own token
    is accepted: `X-Jarvis-Token`, the `jarvis_token` cookie, and the
    one-time `?token=` bootstrap.

    The cookie and the query are what make a BROWSER work (2026-10-23, the
    PWA slice): an EventSource cannot set a request header, and a web app's
    pairing key is a device key. Before this, only the header was checked for
    a device key, so a browser holding one could not open /api/events at all
    and the stream stayed stale. The header always wins, so a request that
    sets several is decided by the header's key and a cookie can never
    upgrade a bad header.
    """
    header = _header_key(handler)
    if header:
        return header
    try:
        raw = str(handler.headers.get("Cookie") or "")
    except Exception:
        raw = ""
    for part in raw.split(";"):
        name, _, value = part.strip().partition("=")
        if name.strip() == WEB_COOKIE:
            value = value.strip().strip('"')
            if value:
                return value
    try:
        from urllib.parse import parse_qs
        query = parse_qs(urlsplit(str(getattr(handler, "path", "") or "")).query)
        return str((query.get("token") or [""])[0]).strip()
    except Exception:
        return ""


def _bucket():
    """`jarvis_owner_check`, the one owner of the token-failure rate bucket.

    None when the module is not installed: a checkout without it keeps the
    old behaviour rather than refusing a request over a missing module.
    """
    try:
        import jarvis_owner_check as oc
        return oc
    except Exception:
        return None


def _bucket_blocked(handler) -> bool:
    """Is this peer already over the token-failure limit?

    The HUD's own `_token_ok` asks this before comparing a shared token
    (`hud-request-gate.patch` owns the bucket), but a DEVICE key never
    reached that function - this wrapper answers first - so the bucket was
    skipped for the one key type a browser carries. RA-2 audit (2026-10-23):
    the web-session route made that reachable from a page. Ask here too.
    """
    oc = _bucket()
    if oc is None:
        return False
    try:
        return bool(oc.TOKEN_FAILURES.blocked((handler.client_address or ("",))[0]))
    except Exception:
        return False


def _bucket_note(handler, ok: bool) -> None:
    """Feed one device-key decision to the SAME bucket the header path uses.

    A valid key resets the peer (the bucket's own rule: one good token clears
    it). A refused one counts only when the request PRESENTED a key - which
    the device-key path always does, in the header, the cookie or the query.
    Never raises; the bucket is a defence, not a dependency.
    """
    oc = _bucket()
    if oc is None:
        return
    try:
        peer = (handler.client_address or ("",))[0]
        if ok:
            oc.TOKEN_FAILURES.succeeded(peer)
        elif oc.request_carries_token(handler):
            oc.TOKEN_FAILURES.failed(peer)
    except Exception:
        pass


def wrap_token_ok(original: Callable) -> Callable:
    """The owner's `_token_ok(handler)`, with device keys and Retire added
    (design 5.2). Idempotent. Never raises: a device key that cannot be
    checked is refused; anything else that goes wrong falls back to the
    original's own answer - today's behaviour.

    A DEVICE key also answers to the token-failure bucket (RA-2 audit,
    2026-10-23): this wrapper answers before the HUD's own `_token_ok` - the
    function that owns the bucket - runs, so without the two calls below a
    refused browser key was never counted, never produced a 429, and a peer
    already over the limit could still present a valid one. See
    `_bucket_blocked` / `_bucket_note`.
    """
    if getattr(original, "_jarvis_devices", False):
        return original

    def token_ok(handler):
        key = _presented_key(handler)
        if key.startswith(KEY_PREFIX):
            if _bucket_blocked(handler):
                _say_why(handler, None)
                return False
            try:
                device_id, why = check_device_key(key)
            except Exception:
                device_id, why = None, None
            if device_id is None:
                _bucket_note(handler, False)
                _say_why(handler, why)
                return False
            _bucket_note(handler, True)
            try:
                handler._jarvis_device = device_id
                _say_why(handler, None)
                _note_seen(device_id, handler)
                _guard(handler, device_id)
            except Exception:
                pass
            # The per-phone abilities page: a switched-off ability is refused
            # here, whichever module owns the route (see ABILITIES).
            blocked = ability_blocked(device_id, getattr(handler, "path", ""))
            if blocked:
                _say_why(handler, "ability:" + blocked)
                return False
            return True
        ok = original(handler)
        if not ok:
            _say_why(handler, None)
            return ok
        try:
            peer, local = _peer_local(handler)
            here = from_this_pc(peer, local)
            if not here:
                doc, why = load()
                if why:
                    _say_why(handler, None)
                    return False
                if doc["shared"]["retired"]:
                    _say_why(handler, "shared_retired")
                    _log_shared_once("refused-retired")
                    return False
                if not _first_pairing(doc):
                    # A device has a key of its own, so per-device pairing
                    # works on this PC and the shared key is no longer a way
                    # in for anyone else (module docstring).
                    _say_why(handler, "shared_first_pair_only")
                    _log_shared_once("refused-first-pairing-done")
                    return False
                if _note_other(peer, handler):
                    # Still the first pairing: kept, and written down, so the
                    # owner can see the old path was used and pair properly.
                    _log_shared_once("first-pairing")
            handler._jarvis_device = "pc" if here else "shared"
            _say_why(handler, None)
            _guard(handler, None if here else "shared")
        except Exception:
            # Something above failed. The PC itself keeps today's rule (never
            # a lockout); another device's shared key is refused, since a
            # retired key must not start working again because of an error.
            try:
                peer, local = _peer_local(handler)
                if not from_this_pc(peer, local):
                    return False
            except Exception:
                pass
        return ok

    token_ok._jarvis_devices = True
    token_ok._jarvis_original = original
    return token_ok


def _who(handler) -> str:
    """"pc", "shared" or a device id - who made this (already checked)
    request."""
    you = getattr(handler, "_jarvis_device", None)
    if isinstance(you, str) and you:
        return you
    peer, local = _peer_local(handler)
    return "pc" if from_this_pc(peer, local) else "shared"


# ---------------------------------------------------------------------------
# Approval cards
# ---------------------------------------------------------------------------


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-devices-card", daemon=True).start()


def _gate_module():
    """The gate module itself, or None.

    `_gate` above is the FUNCTION the card is raised through; taking a card
    off the list again is a second entry point of the same module
    (`jarvis_gate.withdraw`), and tests stand the function in without standing
    the module in. So this asks for the module, tolerates its absence, and the
    one caller checks whether the name it wants is really there.
    """
    try:
        import jarvis_gate
        return jarvis_gate
    except Exception:
        return None


def _take_off(rid, why: str) -> bool:
    """Withdraw a waiting card if this backend has `jarvis_gate.withdraw`.

    Only the pairing and approval-key cards reach this, and they must: by the
    owner's 2026-10-23 ruling they have no request-side wait at all
    (`jarvis_gate.APPROVAL_NEVER_EXPIRES`; their rows carry no `waited_until`),
    so the 2026-10-28 read-time sweep never touches them and a cancelled or
    replaced one would otherwise wait on the owner's screen for ever,
    answerable but never answerable-to-anything (the same reason `withdraw()`
    exists at all). getattr, not a plain call: a backend without that patch has
    no withdraw, and this must leave such a backend exactly as it was - there
    the card still lapses on its own, as every card did before the ruling.

    True only when a waiting card was really taken off (withdraw() answers
    False for an id it does not know or one already answered), so a caller can
    say in the audit trail that it happened rather than assume it.
    """
    take_off = getattr(_gate_module(), "withdraw", None)
    if not rid or not callable(take_off):
        return False
    try:
        return bool(take_off(rid, why))
    except Exception:
        return False


def _owner_check_armed() -> bool:
    try:
        import jarvis_owner_check
        return bool(jarvis_owner_check.armed())
    except Exception:
        return False


def _lockdown_on() -> bool:
    try:
        import jarvis_asks_first
        return bool(jarvis_asks_first.lockdown_on())
    except Exception:
        return False


def _lockdown_words() -> str:
    try:
        import jarvis_asks_first
        return str(jarvis_asks_first.LOCKDOWN_NO_LOOSEN)
    except Exception:
        return ("Lockdown is on, so nothing can be loosened - turn Lockdown off first "
                "(on the PC, with an approval card and Windows Hello).")


def _verdict(v, action: str, tier_of) -> tuple:
    """(outcome, why) from a gate Verdict: "approved" only for a person's yes
    at tier "ask"; "denied", "timed_out" or "refused" otherwise."""
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(action) != "ask":
        return "refused", f"the gate answered at tier {vtier!r}, which is not a person saying yes"
    if allowed and outcome == "approved":
        return "approved", ""
    if outcome in ("denied", "timed_out"):
        return outcome, ""
    return "refused", str(getattr(v, "reason", "") or "refused")


def _card_of(name, words, browser: bool = False) -> tuple:
    """(text, detail) for a pair_device card - built in ONE place.

    The gate identifies a card by its action plus exactly these two values (its
    `_pending_target` digest covers the detail and, for one with no
    parameters, the prompt), so `_waiting_card` can find the card again from
    them while `check()` is still blocked on it. Two definitions would drift
    and the lookup would silently stop naming anything.
    """
    text = card_text(name or "", list(words or []), browser=browser)
    detail = {"text": text, "what": "sign a web browser in" if browser else "connect a new device",
              "device_name": name, "leaves_this_pc": False}
    return text, detail


def card_text(name: str, words: list, *, browser: bool = False) -> str:
    """The pair_device card's words (design 6.3).

    `name` is the name the PHONE sent at `claim` - on purpose, not
    `row_shown`: a label belongs to a device that is already paired, and the
    first thing this card does is make that device exist (the row is written
    by `_mint`, in `collect`, after this card was approved). A device being
    paired for the first time therefore has no label yet, and inventing one
    here would put words on a card that came from nowhere."""
    if browser:
        return "\n".join([
            f"\"{name}\" is asking to sign in to Atlas in a web browser.",
            "Check that browser shows these four words: " + " · ".join(words),
            "",
            "Approve only if you are signing that browser in right now, on this PC. If you did "
            "not press \"Sign in a browser\", deny this. It stays signed in for 30 days. You "
            "can remove it any time in Settings, Devices.",
        ])
    return "\n".join([
        f"\"{name}\" is asking for its own key to talk to Atlas.",
        "Check that phone shows these four words: " + " · ".join(words),
        "",
        "Approve only if you are pairing that phone right now, on this PC. If you did not "
        "press \"Pair a phone\", deny this. You can remove the device any time in Settings, "
        "Devices.",
    ])


def why_not(tier_of: Optional[Callable] = None, armed: Optional[Callable] = None) -> Optional[str]:
    """A sentence when pairing cannot work on this PC, else None. Windows
    Hello not being set up is found only when the card is approved
    (jarvis_owner_check refuses it then, with its own sentence) - there is
    no way to ask Windows without showing the prompt."""
    tier_of = tier_of or _tier
    armed = armed or _owner_check_armed
    _doc, why = load()
    if why:
        return DEVICES_WORDS["registry_unreadable"]
    if tier_of(ACTION) != "ask":
        return DEVICES_WORDS["tier"]
    if not armed():
        return DEVICES_WORDS["no_owner_check"]
    return None


# ---------------------------------------------------------------------------
# The pairing session (design sections 3 and 6.1 - 6.3)
# ---------------------------------------------------------------------------


class Session:
    def __init__(self, *, host: str, port: int, browser: bool = False):
        #: True for "Sign in a browser": the QR code is a web address, and the
        #: key is handed over as that browser's sign-in cookie, never in an
        #: answer a page's script can read.
        self.browser = browser
        self.pair_id = secrets.token_hex(8)
        self.secret = secrets.token_bytes(16)
        self.code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        self.pc_nonce = _b64u(secrets.token_bytes(16))
        self.started = _now()
        self.expires = self.started + SESSION_SECONDS
        self.expires_wall = int(_wall()) + SESSION_SECONDS
        self.host, self.port = host, port
        self.state = "waiting_for_phone"
        self.tries_left = TRIES
        self.wrong_from: list = []
        self.method: Optional[str] = None
        self.phone_nonce: Optional[str] = None
        self.name: Optional[str] = None
        self.words: Optional[list] = None
        self.why = ""
        self.device_id: Optional[str] = None
        #: The gate's own id for this session's card, once anything knows it
        #: (BUG B-1). A pair_device card has NO request-side wait since #773
        #: (jarvis_gate.APPROVAL_NEVER_EXPIRES; its row carries no
        #: `waited_until`, so the 2026-10-28 read-time sweep never touches it),
        #: so `check()` does not come back until somebody answers the card:
        #: cancel, a new start and the ten-minute SESSION expiry all have to
        #: withdraw it by an id nothing has returned yet. `_watch_card` learns
        #: it, `_end` withdraws it.
        self.card_id: Optional[str] = None
        #: The card's own words, built once when the phone claims (see
        #: `_card_of`). `_waiting_card` names the card from these while the
        #: waiter is still blocked, so they are kept on the session.
        self.card_text: Optional[str] = None
        self.card_detail: Optional[dict] = None
        _hide(_b64u(self.secret), self.code, show_code(self.code), self.qr())

    def qr(self) -> str:
        if self.browser:
            return browser_link(self.host, self.port, self.pair_id, self.secret)
        return qr_text(self.host, self.port, self.pair_id, self.secret, self.expires_wall)

    def key(self, method: Optional[str] = None) -> bytes:
        method = method or self.method
        return self.secret if method == "qr" else code_key(self.code)

    def ref(self, method: Optional[str] = None) -> str:
        return self.pair_id if (method or self.method) == "qr" else "-"

    def expires_in(self) -> int:
        return max(0, int(self.expires - _now() + 0.999))


_LOCK = threading.Lock()
_S: dict = {"session": None}
#: A few ended sessions' final states, so a late phone hears "expired" or
#: "cancelled" rather than "none".
_ENDED: dict = {}
_ENDED_MAX = 8


def _end(s: Session, state: str, why: str = "") -> None:
    """Called under _LOCK."""
    if s.state in END_STATES:
        return
    was_waiting = s.state == "waiting_for_card"
    s.state = state
    s.why = why
    _ENDED[s.pair_id] = state
    while len(_ENDED) > _ENDED_MAX:
        del _ENDED[next(iter(_ENDED))]
    _audit("devices.pair", {"state": state})
    if was_waiting:
        # The card can no longer do anything: its session is over, so an
        # Approve on it would report success and mint no key (audit B-1,
        # HIGH). Nothing else will ever take it off - since #773 a pair_device
        # card has no deadline, and the start-up sweep skips it - so this is
        # the only place a cancel, a replacing start() or the 600-second
        # expiry can do it. `card_id` is None in the small window before
        # `_watch_card` has seen the card; it withdraws the card itself then.
        if _take_off(s.card_id, f"the pairing it asked about ended ({state})"):
            _audit("devices.pair", {"state": "withdrawn", "why": state})


def _tick() -> Optional[Session]:
    """The current session, ended as `expired` once its 10 minutes are up.
    Called under _LOCK."""
    s = _S["session"]
    if s is not None and s.state in LIVE_STATES and _now() >= s.expires:
        _end(s, "expired")
    return s


def _gate_rows() -> list:
    """`jarvis_gate.pending()` - the same list /api/pending serves - or [].

    Read through the module, not through the `gate` seam: this is the one way
    to learn a card's id while `check()` is still blocked on it, and standing
    the seam in (as the pairing tests do) must not make that lookup lie.
    """
    rows = getattr(_gate_module(), "pending", None)
    if not callable(rows):
        return []
    try:
        return list(rows() or [])
    except Exception:
        return []


def _waiting_card(s: Session) -> Optional[str]:
    """The gate's id for this session's pair_device card, while it waits.

    A card is identified the way the gate itself identifies a request: its
    action plus the exact detail and prompt it was raised with (that is what
    `_pending_target` digests for its one-card-per-identical-request rule). Two
    pairings cannot share one - the four words come from a fresh secret every
    time - so this names the right card rather than guessing among cards.
    """
    if s.card_id:
        return s.card_id
    if not s.card_text:
        return None
    for row in _gate_rows():
        if row.get("action") != ACTION:
            continue
        if str(row.get("prompt") or "") != s.card_text:
            continue
        try:
            detail = json.loads(row.get("detail") or "{}")
        except Exception:
            continue
        if detail != s.card_detail:
            continue
        rid = row.get("id")
        return str(rid) if rid else None
    return None


#: How long `_watch_card` looks for the card's id, and how often. The row is
#: written within microseconds of the card being raised, so the first look
#: almost always finds it; the budget only runs out when no card is ever raised
#: (a tier refusal), and that costs one sleeping thread, nothing else.
_WATCH_STEP = 0.02
_WATCH_TRIES = 250


def _watch_card(s: Session) -> None:
    """Learn the card's id, and withdraw the card if the session died first.

    WHY THIS THREAD EXISTS. `cancel()`, a replacing `start()` and the ten-
    minute expiry all end the session while `_decide` is still blocked inside
    `gate.check()`, so that thread holds no Verdict and no `request_id` to
    name the card with. Since #773 a pair_device card has no deadline, so
    `check()` never returns on its own either: without something watching for
    the id, the card would stay on /api/pending for ever and a later Approve on
    it would report success while minting nothing (audit B-1, HIGH).

    The common case is closed by `_end` withdrawing through `s.card_id`. This
    thread also closes the small window where the card appears only AFTER the
    session ended (the end path had nothing to name yet): it sees that the
    session is no longer waiting and takes the card off itself.
    """
    if not callable(getattr(_gate_module(), "withdraw", None)):
        return              # a backend without the patch: no card to take off
    for _ in range(_WATCH_TRIES):
        rid = _waiting_card(s)
        if rid:
            with _LOCK:
                s.card_id = rid
                live = _S["session"] is s and s.state == "waiting_for_card"
            if not live:
                if _take_off(rid, "the pairing it asked about had already ended"):
                    _audit("devices.pair", {"state": "withdrawn", "card": "late"})
            return
        time.sleep(_WATCH_STEP)


def _reset_for_tests() -> None:
    with _LOCK:
        _S["session"] = None
        _ENDED.clear()
    with _U_LOCK:
        _U.clear()
        _U_WITHDRAWN.clear()
        _U_LAST.clear()
    with _SEEN_LOCK:
        _SEEN.clear()
        _SEEN_WRITTEN.clear()
        _OTHER.clear()
    with _SIGN_LOCK:
        _AK.clear()
        _AK_KEY.clear()
        _AK_WITHDRAWN.clear()
        _NONCES.clear()
    with _CL_LOCK:
        _CL.clear()
        _CL_RESULT.clear()
    with _REG_LOCK:
        _CACHE.update(stamp=None, doc=None, why="")
    with _BATTERY_LOCK:
        _BATTERY.clear()
    with _CLIP_LOCK:
        _CLIP.update(to_phone=None, from_phone=None)


def start(body, *, here: bool, default_port: Optional[int] = None,
          tier_of: Optional[Callable] = None, armed: Optional[Callable] = None) -> tuple:
    """POST /api/pair/start. (http code, body)."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    if not isinstance(body, dict):
        return 400, {"ok": False, "reason": "bad_request", "error": "need a JSON object"}
    wanted = body.get("for", "phone")
    if wanted not in ("phone", "browser"):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": 'say "for": "phone" or "browser", or leave it out'}
    browser = wanted == "browser"
    if browser and not mint_methods()["scan"]:
        return 403, {"ok": False, "reason": "scan_off", "error": BROWSER_OFF}
    address = body.get("address")
    host = phone_host(address)
    if host is None:
        return 400, {"ok": False, "reason": "address", "error": address_problem(address)}
    port = body.get("port", default_port)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        return 400, {"ok": False, "reason": "bad_request",
                     "error": "port must be a whole number from 1 to 65535"}
    problem = why_not(tier_of, armed)
    if problem:
        return 503, {"ok": False, "error": problem}
    with _LOCK:
        old = _tick()
        if old is not None and old.state in LIVE_STATES:
            _end(old, "cancelled", "a new pairing was started")
        s = Session(host=host, port=port, browser=browser)
        _S["session"] = s
        out = {"ok": True, "pair_id": s.pair_id, "qr": s.qr(), "code": show_code(s.code),
               "expires_in": SESSION_SECONDS, "tries_left": s.tries_left}
    _audit("devices.pair", {"state": "started"})
    return 200, out


def _message(s: Session) -> str:
    text = (BROWSER_SESSION_WORDS if s.browser else SESSION_WORDS).get(s.state, "")
    return (text.replace("{words}", " · ".join(s.words or []))
            .replace("{name}", s.name or ("The browser" if s.browser else "The phone"))
            .replace("{why}", s.why or "refused"))


def session_view(*, here: bool) -> tuple:
    """GET /api/pair/session. Never the QR text, the secret or the code."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    with _LOCK:
        s = _tick()
        if s is None:
            return 200, {"state": "none"}
        live = s.state in LIVE_STATES
        return 200, {"state": s.state, "browser": s.browser,
                     "expires_in": s.expires_in() if live else 0,
                     "tries_left": s.tries_left, "device_name": s.name,
                     "words": list(s.words) if s.words else None,
                     "wrong_tries_from": list(s.wrong_from), "message": _message(s)}


def cancel(*, here: bool) -> tuple:
    """POST /api/pair/cancel. A waiting card is withdrawn: approving it
    afterwards makes no key."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    with _LOCK:
        s = _tick()
        if s is None:
            return 200, {"ok": True, "was": "none"}
        was = s.state
        if was in LIVE_STATES:
            _end(s, "cancelled", "you pressed Cancel")
    return 200, {"ok": True, "was": was}


def _same(given: str, expected: str) -> bool:
    """Timing-safe equality for a proof sent by the phone. compare_digest
    raises TypeError on a str that is not ASCII; such a proof is just wrong."""
    try:
        return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))
    except (AttributeError, TypeError):
        return False


def _wrong(s: Session, peer: str, *, claimed: bool = False) -> tuple:
    """Count one wrong try (under _LOCK). At none left the session is burnt,
    and a card still waiting is withdrawn."""
    s.tries_left = max(0, s.tries_left - 1)
    if peer and peer not in s.wrong_from and len(s.wrong_from) < 10:
        s.wrong_from.append(str(peer))
    if s.tries_left == 0:
        _end(s, "burnt", "three wrong tries")
        words = PHONE_WORDS["wrong_proof_none"]
    elif s.tries_left == 1:
        words = PHONE_WORDS["wrong_proof_one"]
    else:
        words = PHONE_WORDS["wrong_proof"].replace("{n}", str(s.tries_left))
    answer = {"ok": False, "reason": "wrong_proof", "tries_left": s.tries_left}
    if claimed and s.tries_left > 0:
        answer["claimed"] = True
        words = PHONE_WORDS["claimed"]
    answer["error"] = words
    return 403, answer


def _gone_state(s: Optional[Session], pair_id=None, *, for_collect=False) -> str:
    """The `state` a 410 names. Claim: expired | burnt | cancelled | used |
    none. Collect: timed_out | expired | cancelled | refused | used | none."""
    if s is None or (pair_id is not None and pair_id != s.pair_id):
        state = _ENDED.get(pair_id, "none") if pair_id else "none"
    else:
        state = s.state
    if for_collect:
        return {"burnt": "cancelled", "done": "used", "denied": "used"}.get(
            state, state if state in ("timed_out", "expired", "cancelled", "refused", "none")
            else "none")
    return {"done": "used", "denied": "used", "timed_out": "used", "refused": "used"}.get(
        state, state if state in ("expired", "burnt", "cancelled", "none") else "none")


def _mesh_refusal(where: str) -> tuple:
    return 403, {"ok": False, "reason": "not_mesh",
                 "error": PHONE_WORDS["this_pc" if where == "this_pc" else "not_mesh"]}


def _bad(reason: str = "bad_request") -> tuple:
    return 400, {"ok": False, "reason": reason, "error": PHONE_WORDS[reason]}


def claim(body, *, peer, local=None, own=None, gate: Optional[Callable] = None,
          tier_of: Optional[Callable] = None, spawn: Optional[Callable] = None) -> tuple:
    """POST /api/pair/claim - the phone's half, no key, mesh only."""
    where = mesh_peer(peer, local, own)
    if where != "mesh":
        return _mesh_refusal(where)
    if not isinstance(body, dict):
        return _bad()
    method = body.get("method")
    if method not in ("qr", "code"):
        return _bad()
    pair_id = body.get("pair_id") if method == "qr" else None
    if method == "qr" and not (isinstance(pair_id, str) and re.fullmatch(r"[0-9a-f]{16}", pair_id)):
        return _bad()
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    with _LOCK:
        s = _tick()
        if s is None or (method == "qr" and pair_id != s.pair_id) or s.state in END_STATES:
            return 410, {"ok": False, "reason": "gone",
                         "state": _gone_state(s, pair_id if method == "qr" else None),
                         "error": PHONE_WORDS["gone"]}
        phone_nonce, name, proof = body.get("phone_nonce"), body.get("name"), body.get("proof")
        if not _nonce_ok(phone_nonce) or not isinstance(proof, str):
            return _bad()
        if not name_ok(name):
            return _bad("name")
        # What the client says it is (docs/MULTI-DEVICE-DESIGN.md, the laptop
        # client). A client that sends nothing is a phone, exactly as before.
        # `kind` cannot be part of the signed proof - the transcript is built and
        # signed before this is read - so it is display only, and "pc" is refused
        # so a paired device cannot put a second "PC" on the list.
        # A browser's session is claimed only by the sign-in page, and a phone's
        # only by the app: they hand the key over in different ways. Not a try.
        if (body.get("client") == "browser") != s.browser:
            return 410, {"ok": False, "reason": "gone", "state": "none",
                         "error": PHONE_WORDS["gone"]}
        kind = body.get("kind", "tablet" if s.browser else "phone")
        if not kind_ok(kind):
            return 400, {"ok": False, "reason": "bad_kind", "error": KIND_BAD}
        if s.state != "waiting_for_phone":
            # Already claimed: a second claim counts as a wrong try, and says
            # plainly that another device got there first.
            return _wrong(s, peer, claimed=True)
        k = s.key(method)
        t = transcript(method, s.ref(method), phone_nonce, name)
        if not _same(proof, claim_proof(k, t)):
            return _wrong(s, peer)
        s.method, s.phone_nonce, s.name, s.kind = method, phone_nonce, name, kind
        s.words = words_for(word_numbers(k, t, s.pc_nonce))
        # Built here, under the lock, before the state says a card waits: the
        # watcher below and `_decide` both need these, and `_waiting_card`
        # must never look for a card it cannot describe.
        s.card_text, s.card_detail = _card_of(s.name, s.words, s.browser)
        s.state = "waiting_for_card"
        answer = {"state": "waiting_for_card", "pair_id": s.pair_id, "pc_nonce": s.pc_nonce,
                  "pc_proof": pc_proof(k, t, s.pc_nonce), "words": list(s.words),
                  "expires_in": s.expires_in()}
    try:
        spawn(lambda: _decide(s, gate, tier_of))
    except Exception:
        with _LOCK:
            if s.state == "waiting_for_card":
                s.state, s.method, s.phone_nonce, s.name, s.words = (
                    "waiting_for_phone", None, None, None, None)
                s.card_text, s.card_detail = None, None
        return 503, {"ok": False, "reason": "card", "error": PHONE_WORDS["card"]}
    try:
        # Not `spawn`: that seam is the card raiser the pairing tests stand in,
        # and they count its calls. This is the sidecar that learns the card's
        # id so a cancel or an expiry can take the card off the list.
        _spawn(lambda: _watch_card(s))
    except Exception:
        pass        # the end paths still withdraw whenever they already know the id
    _audit("devices.pair", {"state": "claimed"})
    return 202, answer


def _decide(s: Session, gate: Callable, tier_of: Callable) -> None:
    """Raise the pair_device card and wait for it (its own thread)."""
    text, detail = _card_of(s.name, s.words, s.browser)
    if s.card_text:
        text = s.card_text
        detail = s.card_detail or detail
    v = None
    try:
        if tier_of(ACTION) != "ask":
            raise LookupError("tier")
        v = gate(ACTION, detail, text)
        outcome, why = _verdict(v, ACTION, tier_of)
    except LookupError:
        outcome, why = "refused", "pair_device is not set to \"ask\""
    except Exception as exc:
        outcome, why = "refused", f"the approval gate failed ({type(exc).__name__})"
    with _LOCK:
        s.card_id = getattr(v, "request_id", None) or s.card_id
        if s.state == "waiting_for_card" and _now() >= s.expires:
            # Nobody polled in time to run _tick(), so the session still reads
            # as waiting although its ten minutes are up. End it here: a card
            # answered after this could never mint anything, and _end takes it
            # off the list.
            _end(s, "expired", "the ten minutes were already up when the card was answered")
        if _S["session"] is not s or s.state != "waiting_for_card":
            # Cancelled, replaced, burnt or expired while the card waited:
            # withdrawn - approving it makes no key.
            #
            # Take the card off the list too. A pair_device card waits with no
            # `waited_until` (the owner's 2026-10-23 ruling, and the 2026-10-28
            # read-time sweep only settles routine cards that have one), so
            # without this it would wait on screen for ever offering a decision
            # that can no longer do anything. On a backend without that patch
            # `_take_off` finds no `withdraw` and does nothing, exactly as
            # before.
            _take_off(getattr(v, "request_id", None),
                      "the pairing it asked about was cancelled or replaced")
            _audit("devices.pair", {"state": "withdrawn", "card": outcome})
            return
        if outcome == "approved":
            s.state = "approved"
            _audit("devices.pair", {"state": "approved"})
        else:
            _end(s, outcome, why)


def collect(body, *, peer, local=None, own=None) -> tuple:
    """POST /api/pair/collect - the key, once, after the card was approved."""
    where = mesh_peer(peer, local, own)
    if where != "mesh":
        return _mesh_refusal(where)
    if not isinstance(body, dict):
        return _bad()
    pair_id, proof = body.get("pair_id"), body.get("proof")
    if not isinstance(pair_id, str) or not isinstance(proof, str):
        return _bad()
    with _LOCK:
        s = _tick()
        if s is None or pair_id != s.pair_id:
            return 410, {"ok": False, "state": _gone_state(s, pair_id, for_collect=True),
                         "error": PHONE_WORDS["collect_gone"]}
        if s.state == "denied":
            return 403, {"ok": False, "state": "denied", "error": PHONE_WORDS["denied"]}
        if s.state in END_STATES:
            return 410, {"ok": False, "state": _gone_state(s, for_collect=True),
                         "error": PHONE_WORDS["collect_gone"]}
        if s.state == "waiting_for_phone":
            return _wrong(s, peer)
        if not _same(proof, collect_proof(s.key(), s.pair_id, s.phone_nonce)):
            return _wrong(s, peer)
        if s.state == "waiting_for_card":
            return 202, {"state": "waiting_for_card", "expires_in": s.expires_in()}
        # approved: the key is made now, written as its hash, handed over once.
        try:
            device_id, token = _mint(s.name or "Phone", getattr(s, "kind", None) or "phone")
        except Exception as exc:
            return 503, {"ok": False, "state": "approved",
                         "error": f"The device list could not be written ({type(exc).__name__}). "
                                  "Try again."}
        s.device_id = device_id
        browser = s.browser
        _end(s, "done")
    _audit("devices.paired", {"id": device_id})
    _publish("devices", {})
    if browser:
        # The key goes into the browser's sign-in cookie, which the page's
        # script cannot read. The route takes COOKIE_KEY out before answering.
        return 200, {"state": "approved", "device_id": device_id, COOKIE_KEY: token}
    return 200, {"state": "approved", "device_id": device_id, "token": token}


def _mint(name: str, kind: str = "phone") -> tuple:
    """A new device row and its key. Only the key's SHA-256 is written.

    `kind` is what the client said it is (validated by `claim`; "phone" when it
    said nothing). It is display only - see DEVICE_KINDS."""
    holder = {}

    def change(doc):
        taken = {r.get("id") for r in doc["devices"]}
        device_id = "d" + secrets.token_hex(4)
        while device_id in taken:
            device_id = "d" + secrets.token_hex(4)
        token = f"{KEY_PREFIX}{device_id}.{secrets.token_urlsafe(32)}"
        _hide(token)
        doc["devices"].append({"id": device_id, "name": name,
                               "kind": kind if kind_ok(kind) else "phone",
                               "token_sha256": _hash(token), "created": int(_wall()),
                               "last_seen": None, "removed": None, "approval_key": None})
        holder.update(id=device_id, token=token)

    _mutate(change)
    return holder["id"], holder["token"]


# ---------------------------------------------------------------------------
# The device list, Remove, Retire and Bring back (design 6.4)
# ---------------------------------------------------------------------------

_U_LOCK = threading.Lock()
_U: dict = {}              # {"id", "since"} while a Bring back card waits
_U_WITHDRAWN: set = set()
_U_LAST: dict = {}


def devices_view(*, you: str, here: bool, tier_of=None, armed=None) -> dict:
    """GET /api/devices. Never a key, never a hash.

    Each row carries the owner's `label` and the name the device gave itself
    at pairing (`name`), plus `shown` - the one of the two to put on screen
    (docs/MULTI-DEVICE-DESIGN.md). Both apps show `shown`; the row that lets
    the owner change a label shows `name` as well, so he can see what he is
    going back to by leaving the box empty."""
    doc, why = load()
    rows = [{"id": "pc", "name": HOST_SHOWN, "shown": HOST_SHOWN, "label": None,
             "kind": "pc", "removable": False, "this_device": you == "pc"}]
    with _SEEN_LOCK:
        seen = dict(_SEEN)
        other = dict(_OTHER)
    for r in doc["devices"]:
        if r.get("removed") or not r.get("token_sha256"):
            continue
        last = max([x for x in (r.get("last_seen"), seen.get(r["id"])) if isinstance(x, int)],
                   default=None)
        label = r.get("label")
        rows.append({"id": r["id"], "name": r.get("name", ""),
                     "label": label if isinstance(label, str) and label else None,
                     "shown": row_shown(r),
                     "kind": r.get("kind", "phone"),
                     "created": r.get("created"), "last_seen": last,
                     "this_device": r["id"] == you, "removable": True,
                     "approval_key": approval_key_state(r["id"], r),
                     "abilities": abilities_view(r),
                     **({"battery": b} if (b := battery_of(r["id"])) else {})})
    sh = doc["shared"]
    last_other = max([x for x in (sh.get("last_other_seen"), other.get("at"))
                      if isinstance(x, int)], default=None)
    address = other.get("address") if other.get("at") == last_other and other.get("address") \
        else sh.get("last_other_address")
    with _U_LOCK:
        waiting = bool(_U)
    # `first_pair_only`: a device holds a key of its own, so the shared key
    # works from this PC only - whether or not the owner ever pressed Retire.
    # Both apps word the row from this, and "Bring it back" is not offered,
    # because it could not work while a device key exists.
    first_pair_only = not _first_pairing(doc)
    shared = {"retired": bool(sh["retired"]) or bool(why), "retired_at": sh.get("retired_at"),
              "first_pair_only": first_pair_only,
              "last_other_seen": last_other, "last_other_address": address,
              "can_bring_back_here": bool(here) and not first_pair_only}
    if waiting:
        shared["waiting"] = True
    problem = why_not(tier_of, armed)
    return {"you": you, "devices": rows, "shared": shared, "mint": mint_methods(doc),
            "can_set_abilities": bool(here),
            "pairing": {"available": problem is None, "why_not": problem}}


def paired_status() -> dict:
    """What PC help's silent-failure doctor and the chat read: every PAIRED
    device, when it was last heard from (epoch seconds), whether it has remote
    reach at all, and whether it has its own approval key. Read-only, and never
    a token, key or hash.

    {"devices": [{"id", "name", "kind", "created", "last_seen", "reach",
                  "approval_key"}], "readable": bool, "why": ""}

    `last_seen` is the newest of the row's written sighting and this
    process's in-memory one - the same pair `devices_view()` merges - or None
    for a device never heard from since it was paired. `name` is
    `row_shown()`'s one name, the same one both apps show. `reach` is True
    for every row that has its own key: this design has no separate
    "also on my phone" switch (the string does not exist in this tree), so a
    paired device with its own key IS the device that can reach Atlas, and
    its last check-in is the evidence it still does. `approval_key` is
    `approval_key_state()`'s own answer - True (on), "waiting" (its
    register_approval_key card is up) or False (off) - added 2026-11-14 so the
    chat can say it without a second read of the registry; it is the same
    "Signed approvals" line both apps' Devices cards show, never the key.
    """
    doc, why = load()
    with _SEEN_LOCK:
        seen = dict(_SEEN)
    rows = []
    for r in doc["devices"]:
        if not isinstance(r, dict) or r.get("removed") or not r.get("token_sha256"):
            continue
        last = max([x for x in (r.get("last_seen"), seen.get(r.get("id")))
                    if isinstance(x, int)], default=None)
        row = {"id": r.get("id"), "name": row_shown(r),
               "kind": r.get("kind", "phone"),
               "created": r.get("created") if isinstance(r.get("created"), int) else None,
               "last_seen": last, "reach": True,
               "approval_key": approval_key_state(r.get("id"), r)}
        rows.append(row)
    return {"devices": rows, "readable": not why, "why": why}


def _take_away(row: dict) -> None:
    """Everything a row loses when its device stops being trusted."""
    row["removed"] = int(_wall())
    row["token_sha256"] = ""
    row["approval_key"] = None           # a removed device's signing key goes too
    # The owner's label goes with the key: removing is how a lost or
    # given-away device stops being trusted, and a name left behind
    # would be a name the next owner of that phone could pair under
    # (docs/MULTI-DEVICE-DESIGN.md). The row keeps `name` for the
    # history, exactly as it keeps `created`.
    row["label"] = None


def _forget_device(device_id: str) -> None:
    """Drop what is held in memory about a removed device."""
    with _SEEN_LOCK:
        _SEEN.pop(device_id, None)
    with _BATTERY_LOCK:
        _BATTERY.pop(device_id, None)
    _forget_signing(device_id)


def phones_paired() -> list:
    """The names of the paired phones, for "Cut off ...?" (read-only)."""
    doc, _why = load()
    return [row_shown(r) for r in _live_rows(doc) if r.get("kind", "phone") == "phone"]


def who_words(names: Sequence[str]) -> str:
    """"Pixel 9", "Pixel 9 (3 pairings) and OnePlus 10T", or "your phone"."""
    if not names:
        return "your phone"
    said = [name if names.count(name) == 1 else f"{name} ({names.count(name)} pairings)"
            for name in dict.fromkeys(names)]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def cut_off(body, *, here: bool) -> tuple:
    """POST /api/devices/cut-off {} - a lost or stolen phone (2026-12-26).

    In ONE write: every paired PHONE is removed (as Remove does it) and the
    old shared key is retired for other devices. Removing alone is not
    enough: with no device key left, the shared key's first-pairing window
    opens again, and a phone that still held that key would get back in.
    Laptops and tablets keep their own keys.

    Immediate and without a card, like Remove and Retire: it only takes access
    away. From THIS PC only, so whoever holds the lost phone cannot use it to
    cut off the others. Pairing again is the ordinary QR code."""
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    if body != {}:
        return _bad()
    if not armed():
        return 503, {"ok": False, "reason": "not_running",
                     "error": DEVICES_WORDS["cut_off_not_running"]}
    with _U_LOCK:
        if _U:                       # a waiting "Bring it back" card is withdrawn
            _U_WITHDRAWN.add(_U["id"])
            _U.clear()
    gone: dict = {}

    def change(doc):
        for row in _live_rows(doc):
            if row.get("kind", "phone") == "phone":
                gone[row["id"]] = row_shown(row)
                _take_away(row)
        if not doc["shared"]["retired"]:
            doc["shared"]["retired"] = True
            doc["shared"]["retired_at"] = int(_wall())

    try:
        _mutate(change)
    except Broken:
        return 503, {"ok": False, "error": DEVICES_WORDS["cut_off_unreadable"]}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The device list could not be written "
                                           f"({type(exc).__name__})."}
    for device_id in gone:
        _forget_device(device_id)
        _audit("devices.removed", {"id": device_id})
    _audit("devices.cut_off", {"devices": sorted(gone)})
    _publish("devices", {})
    names = list(gone.values())
    said = (DEVICES_WORDS["cut_off_done"].format(who=who_words(names)) if names
            else DEVICES_WORDS["cut_off_no_phone"])
    next_words = DEVICES_WORDS["cut_off_next"]
    problem = why_not()
    if problem:
        next_words += f" Before you pair: {problem}"
    return 200, {"ok": True, "removed": names, "retired": True, "said": f"{said} {next_words}"}


#: The kinds of device that get carried about, and so get lost.
_HANDHELD = ("phone", "tablet")


def remove(body, *, you: str) -> tuple:
    """POST /api/devices/remove {"id"} - immediate, no card, one device."""
    if not isinstance(body, dict) or set(body) != {"id"} or not isinstance(body["id"], str):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": 'need {"id": "<one device id>"} and nothing else'}
    device_id = body["id"]
    if device_id == "pc":
        return 400, {"ok": False, "reason": "not_removable",
                     "error": "This PC cannot be removed."}
    if not _ID_RE.fullmatch(device_id):
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    holder = {}

    def change(doc):
        row = _live_row(doc, device_id)
        if row is None:
            return
        # Read the name to say back BEFORE the label is dropped: the owner
        # pressed Remove on a row that showed him the label, so "Garden phone
        # was removed" is the answer he is expecting.
        holder["name"] = row_shown(row)
        kind = row.get("kind", "phone")
        _take_away(row)
        # THE LAST PHONE TAKES THE OLD SHARED KEY WITH IT (audit, 2027-01-01).
        # With no device key left the first-pairing window would open again,
        # and the phone just removed - which may still hold that key - could
        # walk back in. Bringing it back is the usual card on this PC.
        if kind in _HANDHELD and not doc["shared"]["retired"] and not any(
                r.get("kind", "phone") in _HANDHELD for r in _live_rows(doc)):
            doc["shared"]["retired"] = True
            doc["shared"]["retired_at"] = int(_wall())

    try:
        _mutate(change)
    except Broken:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The device list could not be written "
                                           f"({type(exc).__name__})."}
    if "name" not in holder:
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    _forget_device(device_id)
    _audit("devices.removed", {"id": device_id})
    _publish("devices", {})
    return 200, {"ok": True, "id": device_id, "name": holder["name"],
                 "was_this_device": device_id == you}


def label(body, *, you: str) -> tuple:
    """POST /api/devices/label {"id", "label"} - the owner's own name for a
    device (docs/MULTI-DEVICE-DESIGN.md, the first slice, 2026-10-09).

    NO approval card, and none is needed: a label is what the owner calls a
    device he has ALREADY paired, and it changes nothing about what that
    device may do. It grants nothing, revokes nothing, moves no key and
    touches no other device; the worst a wrong label can do is make the list
    harder to read, and typing it again fixes that. That is the same shape as
    Rename on a topic or a chat tag, which have never had a card either -
    while REMOVING a device, which takes access away, is equally card-free
    for the opposite reason (it only ever narrows).

    Any key may name any paired device: the PC's own key, and a device's own
    key. A phone naming the devices on the list is the owner using his own
    phone, on his own mesh, with a key he paired on this PC - and the phone's
    Devices screen is one of the two places he asked to label them from.
    What a device may NEVER do is approve a new one: `pair_device` stays in
    `jarvis_owner_check.PC_ONLY_ACTIONS`, approved on the PC with Windows
    Hello, and this route cannot raise, answer or approve any card.

    An empty label clears it, and the device goes back to the name it gave
    itself at pairing - so "clear the label" needs no second route and no
    second sentence. The label is refused, never cleaned: silently rewording
    what the owner typed is how the list stops matching his phone."""
    if not isinstance(body, dict) or set(body) != {"id", "label"} \
            or not isinstance(body["id"], str) or not isinstance(body["label"], str):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": 'need {"id": "<one device id>", "label": "<the name to show>"} '
                              'and nothing else'}
    device_id = body["id"]
    text = body["label"].strip()
    if device_id == "pc":
        return 400, {"ok": False, "reason": "not_labelable",
                     "error": DEVICES_WORDS["not_labelable"]}
    if not _ID_RE.fullmatch(device_id):
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    if not label_ok(text):
        return 400, {"ok": False, "reason": "bad_label", "error": DEVICES_WORDS["bad_label"]}
    holder = {}

    def change(doc):
        row = _live_row(doc, device_id)
        if row is None:
            return
        taken = _label_taken(doc, device_id, text) if text else ""
        if taken:
            holder.update(taken=taken)
            return
        row["label"] = text or None
        holder.update(name=row.get("name", ""), shown=row_shown(row))

    try:
        _mutate(change)
    except Broken:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The device list could not be written "
                                           f"({type(exc).__name__})."}
    if holder.get("taken"):
        return 400, {"ok": False, "reason": "label_taken",
                     "error": LABEL_TAKEN.format(name=holder["taken"])}
    if "shown" not in holder:
        return 404, {"ok": False, "reason": "no_such_device", "error": "No such device."}
    # An id and whether a label is set - never the label itself. The audit log
    # is read out loud by support and copied into bug reports, and what the
    # owner calls his own phone is his to keep (the same rule that keeps every
    # key, code and secret out of it).
    _audit("devices.labelled", {"id": device_id, "cleared": not text})
    _publish("devices", {})
    return 200, {"ok": True, "id": device_id, "label": text or None,
                 "name": holder["name"], "shown": holder["shown"],
                 "was_this_device": device_id == you}


def _u_finish(pid: str, outcome: str, why: str = "") -> None:
    with _U_LOCK:
        if _U.get("id") == pid:
            _U.clear()
        _U_WITHDRAWN.discard(pid)
        _U_LAST.clear()
        _U_LAST.update(outcome=outcome, why=why, at=_wall())
    _audit("devices.shared_card", {"outcome": outcome})


def _u_decide(pid: str, gate: Callable, tier_of: Callable) -> None:
    try:
        v = gate(UNRETIRE_ACTION, {"text": UNRETIRE_CARD_TEXT,
                                   "what": "let the old shared key work from other devices",
                                   "leaves_this_pc": False}, UNRETIRE_CARD_TEXT)
    except Exception as exc:
        return _u_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    outcome, why = _verdict(v, UNRETIRE_ACTION, tier_of)
    if outcome != "approved":
        return _u_finish(pid, outcome, why)
    with _U_LOCK:
        withdrawn = pid in _U_WITHDRAWN
    if withdrawn:
        return _u_finish(pid, "withdrawn")

    def change(doc):
        doc["shared"]["retired"] = False
        doc["shared"]["retired_at"] = None

    try:
        _mutate(change)
    except Exception as exc:
        return _u_finish(pid, "failed", type(exc).__name__)
    _u_finish(pid, "approved")
    _audit("devices.shared", {"retired": False})
    _publish("devices", {})


def shared(body, *, you: str, here: bool, gate: Optional[Callable] = None,
           tier_of: Optional[Callable] = None, spawn: Optional[Callable] = None) -> tuple:
    """POST /api/devices/shared {"retired": true|false}."""
    if not isinstance(body, dict) or set(body) != {"retired"} \
            or not isinstance(body["retired"], bool):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": 'need {"retired": true} or {"retired": false}'}
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    if body["retired"]:
        if you == "shared" and not here:
            return 409, {"ok": False, "reason": "uses_it_yourself",
                         "error": DEVICES_WORDS["uses_it_yourself"]}
        with _U_LOCK:
            if _U:
                _U_WITHDRAWN.add(_U["id"])
                _U.clear()
        now = int(_wall())

        def change(doc):
            if not doc["shared"]["retired"]:
                doc["shared"]["retired"] = True
                doc["shared"]["retired_at"] = now

        try:
            _mutate(change)
        except Broken:
            return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
        except OSError as exc:
            return 503, {"ok": False, "error": f"The device list could not be written "
                                               f"({type(exc).__name__})."}
        doc, _why = load()
        _audit("devices.shared", {"retired": True})
        _publish("devices", {})
        return 200, {"ok": True, "retired": True, "retired_at": doc["shared"].get("retired_at")}
    # Bring back - a loosening: PC only, a card with Windows Hello, never
    # under Lockdown.
    if not here:
        return 403, {"ok": False, "pc_only": True, "error": PC_ONLY}
    if _lockdown_on():
        return 409, {"ok": False, "error": _lockdown_words(), "lockdown": True}
    doc, why = load()
    if why:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    if not _first_pairing(doc):
        # A card here would be a card that changes nothing: every device has
        # its own key, so the shared key cannot reach them again (module
        # docstring). Said plainly instead of asking the owner to approve it.
        return 409, {"ok": False, "first_pair_only": True,
                     "error": DEVICES_WORDS["unretire_first_pair"]}
    if not doc["shared"]["retired"]:
        return 200, {"ok": True, "retired": False, "waiting": False}
    tier = tier_of(UNRETIRE_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{UNRETIRE_ACTION} is tier {tier!r} in jarvis-framework.toml; bringing the old "
            f"shared key back needs a person to say yes, so it must be 'ask'")}
    with _U_LOCK:
        if _U:
            return 202, {"ok": True, "waiting": True,
                         "message": DEVICES_WORDS["unretire_waiting"]}
        pid = secrets.token_hex(8)
        _U.update(id=pid, since=_wall())
    try:
        spawn(lambda: _u_decide(pid, gate, tier_of))
    except Exception:
        with _U_LOCK:
            _U.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True, "message": DEVICES_WORDS["unretire_waiting"]}


# ---------------------------------------------------------------------------
# Cleaning up duplicate/inactive devices (Gemini's ruling 5.6, 2026-11-21)
# ---------------------------------------------------------------------------
#
# THE RULING, in its own words: concurrent multi-device polling is expected
# and supported, so the same phone used over months can leave a trail of
# pairing rows behind it (90 stale rows were measured in the owner's registry).
# What it asks for is an OWNER-CARD-APPROVED, DRY-RUN-FIRST "Clean up
# duplicate/inactive devices" action in Settings, Devices - and NEVER an
# automatic prune.
#
# So there are two one-way doors here, and they are one function:
#
#   * POST /api/devices/cleanup {"dry_run": true} answers 200 with the plan
#     and writes NOTHING and raises NO card. It is what the button shows
#     before anybody can approve anything;
#   * {"dry_run": false} raises ONE `devices_cleanup` card (tier "ask") and
#     returns 202 while it waits. Nothing is removed until the owner approves
#     it, and the first call after the card is answered collects the result
#     (200, the counts). A denied or timed-out card changes nothing and says
#     so; a refusal answers with the reason the gate itself gave.
#
# THE THREE PROMISES, kept by BOTH the dry run and the real run (they are
# computed by one function, `_cleanup_plan`, so they cannot drift apart):
#
#   1. Any device used in the last 30 days is kept - the ruling's own number.
#      A device that was just paired counts as used, so a fresh row is never
#      cleaned up before it has had a chance to poll.
#   2. The LAST ACTIVE device (the one with the newest sighting) is kept, so
#      a cleanup can never empty the list - and never locks the owner out of
#      the phone he is holding.
#   3. The device MAKING THE REQUEST is kept, so pressing the button on a
#      phone can never remove that phone mid-request.
#
# A removed row is removed exactly the way Remove removes one: the row stays
# for the history, its key hash, approval key and label go. A copy of the
# registry is written beside it BEFORE anything changes
# (`registry.json.before-cleanup-<stamp>`), so even a wrong yes can be put
# back by hand, and a removed device pairs again with the QR code.
#
# WHY THE ANSWER IS COLLECTED BY A SECOND CALL. The owner answers the card on
# the PC, not while this request is open: the request that raises the card
# answers 202 (exactly as /api/pair/claim does), and the client asks again to
# hear the outcome. A finished answer waits for the NEXT call only, and only
# for CLEANUP_RESULT_SECONDS - so a later press raises a fresh card instead of
# replaying an old report.

CLEANUP_ACTION = "devices_cleanup"
CLEANUP_ROUTE = "/api/devices/cleanup"

#: A device may be this many days quiet before it counts as inactive.
ACTIVE_DAYS = 30
ACTIVE_SECONDS = ACTIVE_DAYS * 24 * 60 * 60
#: How long one finished run's answer waits for the client to collect it.
CLEANUP_RESULT_SECONDS = 120

CLEANUP_WORDS = {
    "bad_request": ('say whether this is a dry run (true) or a real cleanup (false), '
                    'and nothing else'),
    "waiting": ("Waiting for your approval on this PC. Nothing is removed unless you "
                "approve the card."),
    "denied": ("You said no on the card, so nothing was removed. The device list is "
               "unchanged."),
    "timed_out": ("Nobody answered the card in time, so nothing was removed. The device "
                  "list is unchanged."),
    "refused": ("The cleanup could not be approved, so nothing was removed. The device "
                "list is unchanged."),
    "replaced": ("A newer cleanup request took the card's place, so nothing was removed. "
                 "The device list is unchanged."),
    "tier": (f"{CLEANUP_ACTION} is not set to \"ask\" in jarvis-framework.toml, so the "
             f"cleanup cannot ask you first, and nothing was removed."),
}

#: What the `devices_cleanup` card says. {n} is how many rows would go and
#: {rows} is the list, one row per line, exactly as the dry run showed them.
CLEANUP_CARD_TEXT = "\n".join([
    "Clean up duplicate or inactive devices?",
    "",
    "Atlas would remove these {n} device rows that have not been used in "
    f"{ACTIVE_DAYS} days:",
    "{rows}",
    "",
    "It keeps every device used in the last 30 days, the newest device on the list, and "
    "the device asking now - so this cannot lock a phone out.",
    "The device list is copied to a file on this PC first, so it can be put back by hand, "
    "and a removed device pairs again with the QR code.",
    "",
    "If you say no: the device list is unchanged.",
])

_CL_LOCK = threading.Lock()
_CL: dict = {}             # {"id", "since"} while a devices_cleanup card waits
_CL_RESULT: dict = {}      # {"at", "status", "body"} - one answer, collected once


def _number(value) -> Optional[int]:
    """An int from the registry, or None. A bool is not a time, and a
    hand-edited string is not one either."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _last_activity(row: dict, seen: dict) -> Optional[int]:
    """When this device was last used: the newest of its written sighting,
    this process's own (not yet written) sighting, and the moment it was
    paired - the same merge `devices_view` shows the owner. None when the row
    carries no time at all (an unreadable hand edit, which is never removed)."""
    moments = [_number(row.get("last_seen")), _number(seen.get(row.get("id"))),
               _number(row.get("created"))]
    moments = [m for m in moments if m is not None]
    return max(moments) if moments else None


def _live_rows(doc: dict) -> list:
    """The rows the device list shows: paired, not removed, holding a key."""
    return [r for r in doc.get("devices", ())
            if isinstance(r, dict) and not r.get("removed") and r.get("token_sha256")]


def _cleanup_plan(doc: dict, you: str, now: float) -> dict:
    """What a cleanup would keep and what it would remove, right now.

    ONE function for the dry run and for the real run, so the list the owner
    is shown and the rows the approved run removes are the ruling's list: a
    device used in the last ACTIVE_DAYS days is never in `planned`, the last
    active device is never in it, and the device making the request is never
    in it.
    """
    with _SEEN_LOCK:
        seen = dict(_SEEN)
    entries = []
    for row in _live_rows(doc):
        last = _last_activity(row, seen)
        entries.append({"row": row, "id": str(row.get("id") or ""), "last": last,
                        "active": last is None or (now - last) <= ACTIVE_SECONDS})
    newest = max(entries, key=lambda e: (e["last"] if e["last"] is not None else -1,
                                         _number(e["row"].get("created")) or 0),
                 default=None)
    planned = []
    active_kept = 0
    for e in entries:
        if e["active"]:
            active_kept += 1
            continue
        if e["id"] == you:
            continue                       # never the device making the request
        if newest is not None and e["id"] == newest["id"]:
            continue                       # never the last active device
        planned.append({"row": e["row"], "id": e["id"],
                        "days": int(max(0, now - (e["last"] if e["last"] is not None
                                                 else now)) // 86400)})
    planned.sort(key=lambda e: (-e["days"], e["id"]))    # oldest (worst) first
    return {"total": len(entries), "keep_active_30d": active_kept,
            "planned": planned,
            "last_active": newest["id"] if newest is not None else None}


def _cleanup_answer(plan: dict) -> dict:
    """The dry run's answer - the exact contract the Settings button reads."""
    return {"ok": True, "dry_run": True,
            "total": plan["total"],
            "keep_active_30d": plan["keep_active_30d"],
            "would_remove": [{"name": row_shown(e["row"]),
                              "last_seen_days": e["days"]} for e in plan["planned"]],
            "kept_last_active": True}


def _cleanup_card(plan: dict) -> tuple:
    """(text, detail) for the devices_cleanup card, built in ONE place."""
    shown = [f"  - {row_shown(e['row'])} (last seen {e['days']} days ago)"
             for e in plan["planned"][:12]]
    more = len(plan["planned"]) - len(shown)
    if more > 0:
        shown.append(f"  ... and {more} more")
    text = CLEANUP_CARD_TEXT.format(n=len(plan["planned"]), rows="\n".join(shown))
    detail = {"text": text,
              "what": "remove duplicate or inactive devices from the device list",
              "leaves_this_pc": False,
              "count": len(plan["planned"]),
              "devices": [row_shown(e["row"]) for e in plan["planned"][:12]]}
    return text, detail


def _copy_registry_before_cleanup(now: float) -> Optional[str]:
    """Write the device list beside itself and return the copy's name.

    Called with `_REG_LOCK` held and BEFORE the registry is changed - the
    caller's own ordering is the promise. None when there is no registry file
    yet (there is then nothing to lose, and no row to remove either)."""
    p = registry_path()
    try:
        data = p.read_bytes()
    except FileNotFoundError:
        return None
    stamp = f"{int(now)}-{secrets.token_hex(3)}"
    aside = p.with_name(f"{p.name}.before-cleanup-{stamp}")
    aside.write_bytes(data)
    return aside.name


def _apply_cleanup(you: str, now: float) -> tuple:
    """Remove the rows `_cleanup_plan` names, registry untouched if it fails."""
    holder: dict = {}

    def change(doc):
        plan = _cleanup_plan(doc, you, now)      # re-planned under the lock
        holder["kept"] = plan["total"]
        if not plan["planned"]:
            return
        holder["backup"] = _copy_registry_before_cleanup(now)
        gone = {e["id"] for e in plan["planned"]}
        for row in doc.get("devices", ()):
            if not isinstance(row, dict) or row.get("id") not in gone:
                continue
            row["removed"] = int(now)
            row["token_sha256"] = ""
            row["approval_key"] = None
            row["label"] = None
        holder["removed"] = len(gone)
        holder["ids"] = sorted(gone)

    try:
        _mutate(change)
    except Broken:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    except OSError as exc:
        return 503, {"ok": False, "error": f"The device list could not be written "
                                           f"({type(exc).__name__})."}
    removed = int(holder.get("removed", 0))
    for device_id in holder.get("ids", ()):
        with _SEEN_LOCK:
            _SEEN.pop(device_id, None)
        _forget_signing(device_id)
    kept = int(holder.get("kept", 0)) - removed
    if removed:
        _audit("devices.cleaned", {"removed": removed, "kept": kept,
                                   "backup": holder.get("backup") or ""})
        _publish("devices", {})
    return 200, {"ok": True, "removed": removed, "kept": kept}


def _cleanup_finish(pid: str, status: int, body: dict) -> bool:
    """Record ONE run's answer for the next call to collect, and let the slot
    go so the next cleanup raises a fresh card.

    True only when this run still owned the slot. A run that was replaced must
    never publish its answer over the newer run's - so the slot check and the
    result write happen under the one lock, and the answer is written only by
    the owner.
    """
    with _CL_LOCK:
        if _CL.get("id") != pid:
            return False
        _CL.clear()
        _CL_RESULT.clear()
        _CL_RESULT.update(at=_wall(), status=int(status), body=dict(body))
    return True


def _cleanup_decide(pid: str, you: str, gate: Callable, tier_of: Callable,
                    plan: dict) -> None:
    """Raise the devices_cleanup card and wait for it (its own thread)."""
    v = None
    text, detail = _cleanup_card(plan)
    try:
        if tier_of(CLEANUP_ACTION) != "ask":
            raise LookupError("tier")
        v = gate(CLEANUP_ACTION, detail, text)
        outcome, why = _verdict(v, CLEANUP_ACTION, tier_of)
    except LookupError:
        outcome = "refused"
        why = CLEANUP_WORDS["tier"]
    except Exception as exc:
        outcome = "refused"
        why = f"the approval gate failed ({type(exc).__name__})"
    with _CL_LOCK:
        current = _CL.get("id") == pid
    if not current:
        _take_off(getattr(v, "request_id", None),
                  "the device-cleanup request it asked about was replaced")
        return _cleanup_finish(pid, 200, {"ok": False, "removed": 0, "kept": 0,
                                          "refused": True,
                                          "error": CLEANUP_WORDS["replaced"]})
    if outcome != "approved":
        doc, unreadable = load()
        body = {"ok": False, "removed": 0,
                "kept": 0 if unreadable else len(_live_rows(doc))}
        if outcome == "denied":
            body.update(denied=True, error=CLEANUP_WORDS["denied"])
        elif outcome == "timed_out":
            body.update(timed_out=True, error=CLEANUP_WORDS["timed_out"])
        else:
            body.update(refused=True, error=why or CLEANUP_WORDS["refused"])
        _audit("devices.cleanup_card", {"outcome": outcome})
        return _cleanup_finish(pid, 200, body)
    status, body = _apply_cleanup(you, _wall())
    if status != 200:
        _audit("devices.cleanup_card", {"outcome": "failed", "status": status})
    return _cleanup_finish(pid, status, body)


def cleanup(body, *, you: str, gate: Optional[Callable] = None,
            tier_of: Optional[Callable] = None,
            spawn: Optional[Callable] = None) -> tuple:
    """POST /api/devices/cleanup {"dry_run": true|false} - (http code, body).

    The dry run answers 200 and changes nothing (no card, no write). The real
    run raises ONE `devices_cleanup` card at tier "ask" and answers 202 while
    it waits; the next call collects 200 with the counts once the owner has
    answered, or the card's own refusal words when the owner said no. The
    device making the request (`you`) is never in the plan.
    """
    if not isinstance(body, dict) or set(body) != {"dry_run"} \
            or not isinstance(body["dry_run"], bool):
        return 400, {"ok": False, "reason": "bad_request",
                     "error": CLEANUP_WORDS["bad_request"]}
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    doc, why = load()
    if why:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    now = _wall()
    plan = _cleanup_plan(doc, you, now)
    if body["dry_run"]:
        return 200, _cleanup_answer(plan)
    waiting = {"ok": True, "waiting": True, "message": CLEANUP_WORDS["waiting"]}
    with _CL_LOCK:
        if _CL:
            return 202, waiting
        if _CL_RESULT:
            fresh = now - float(_CL_RESULT.get("at") or 0) <= CLEANUP_RESULT_SECONDS
            result = dict(_CL_RESULT) if fresh else None
            _CL_RESULT.clear()
            if result is not None:
                return int(result.get("status") or 200), dict(result.get("body") or {})
    if not plan["planned"]:
        # Nothing to remove: no card for an empty list, just the honest zero.
        return 200, {"ok": True, "removed": 0, "kept": plan["total"]}
    tier = tier_of(CLEANUP_ACTION)
    if tier != "ask":
        # Same shape as every other carded route here: anything but a person's
        # yes switches the action off rather than turning it cardless.
        return 503, {"ok": False, "error": (
            f"{CLEANUP_ACTION} is tier {tier!r} in jarvis-framework.toml; removing "
            f"devices needs a person to say yes, so it must be 'ask'")}
    pid = secrets.token_hex(8)
    with _CL_LOCK:
        if _CL:
            return 202, waiting
        _CL.update(id=pid, since=now)

    def run() -> None:
        """The card, in its own thread: it must never leave the slot held.

        `_cleanup_decide` handles the gate and the registry's own failures; this
        is the belt that turns anything it did not foresee into an answer rather
        than a request that waits for ever.
        """
        try:
            _cleanup_decide(pid, you, gate, tier_of, plan)
        except Exception:
            _cleanup_finish(pid, 503, {
                "ok": False, "removed": 0,
                "error": "The cleanup could not run, so nothing was removed. "
                         "The device list is unchanged."})

    try:
        spawn(run)
    except Exception:
        with _CL_LOCK:
            if _CL.get("id") == pid:
                _CL.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, waiting


# ---------------------------------------------------------------------------
# Phase 2: a fingerprint-signed yes from the phone (design section 11)
# ---------------------------------------------------------------------------
#
# Three pieces, all here because the registry is here:
#   1. register_key   POST /api/devices/approval-key - a device's public key,
#                     stored only after the register_approval_key card is
#                     approved on this PC (Windows Hello, PC only).
#   2. challenge      POST /api/approve/challenge - a nonce for ONE card and
#                     ONE device, in memory only, single use, 120 seconds.
#   3. check_signed_approval  what jarvis_owner_check.approve_check asks for a
#                     risky card approved from another device.
#
# The public key is not a secret, but it is kept out of every log, event and
# error anyway. Nothing here ever holds a private key: the phone keeps that
# in its Keystore and never sends it.

_SIGN_LOCK = threading.Lock()
_AK: dict = {}             # device id -> the id of its waiting register card
_AK_WITHDRAWN: set = set() # card ids replaced or cancelled while they waited
#: The public key each waiting request is for (device id -> SPKI).
#:
#: The gate raises ONE card per identical request, so a retry of the same key
#: must join the request already waiting rather than replace it: replacing it
#: would orphan the waiter that is blocked on that card, and the owner's one
#: "yes" would then store nothing (audit B-2). This is what says "the same
#: request" before any new card exists.
_AK_KEY: dict = {}
_NONCES: dict = {}         # nonce -> {"card", "device", "at"} (memory only)


def _crypto():
    """The `cryptography` pieces this needs, or None. Never raises: on some
    machines the package is broken rather than missing, and its Rust core
    then raises an exception that is not an `Exception`."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return None
    return types.SimpleNamespace(InvalidSignature=InvalidSignature, hashes=hashes,
                                 serialization=serialization, ec=ec)


def parse_public_key(text) -> tuple:
    """(SPKI as base64url text, None) for a good EC P-256 public key, else
    (None, the plain-words reason). `text` is the SPKI DER, base64url with
    no padding."""
    c = _crypto()
    if c is None:
        return None, SIGN_WORDS["no_crypto"]
    raw = _unb64u(text) if isinstance(text, str) and 0 < len(text) <= 400 else None
    if not raw or len(raw) > _SPKI_MAX:
        return None, SIGN_WORDS["bad_key"]
    try:
        pub = c.serialization.load_der_public_key(raw)
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return None, SIGN_WORDS["bad_key"]
    if not isinstance(pub, c.ec.EllipticCurvePublicKey) \
            or not isinstance(pub.curve, c.ec.SECP256R1):
        return None, SIGN_WORDS["bad_key"]
    return _b64u(raw), None


def signature_ok(spki_b64: str, message: bytes, sig_b64: str) -> Optional[bool]:
    """True/False for an ECDSA-SHA256 signature (DER) by the stored key;
    None when `cryptography` is not there to check it."""
    c = _crypto()
    if c is None:
        return None
    raw, sig = _unb64u(spki_b64), _unb64u(sig_b64)
    if not raw or not sig or len(sig) > 80:
        return False
    try:
        pub = c.serialization.load_der_public_key(raw)
        pub.verify(sig, message, c.ec.ECDSA(c.hashes.SHA256()))
        return True
    except BaseException as exc:  # noqa: BLE001 - InvalidSignature, or anything odd
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return False


# ---- what the phone showed: the words hash (design 11.3) -------------------


def card_title(row) -> str:
    """The title the apps show for a pending row: `notice.title`, else the
    shared fallback built from the action name (jarvis_card_words.title_for)
    - the same rule the phone's PendingRows.kt and the desktop follow."""
    row = row if isinstance(row, dict) else {}
    notice = row.get("notice") if isinstance(row.get("notice"), dict) else {}
    title = notice.get("title")
    if isinstance(title, str) and title.strip():
        return title    # as sent: the phone shows and hashes it unchanged (a blank one falls back)
    # A row with NO notice: the apps show the generic line built from the
    # action's name (the phone's CardWords.fallbackTitle), never the fixed
    # phrase title_for() gives a known action - so hash what they show.
    try:
        import jarvis_card_words as W
        name = W._name(str(row.get("action") or ""))
        return W.FALLBACK.format(name=name) if name else W.NO_ACTION
    except Exception:
        return ""


def detail_text(row) -> str:
    """`detail.text` when detail is an object with `text`; the detail itself
    when it is plain text; else ''."""
    detail = row.get("detail") if isinstance(row, dict) else None
    if isinstance(detail, dict):
        text = detail.get("text")
        return text if isinstance(text, str) else ""
    return detail if isinstance(detail, str) else ""


def words_sha256(row) -> str:
    """Lowercase hex SHA-256 of id, action, title and text joined by 0x1F.
    The one rule the phone hashes what it SHOWED by, and this PC hashes what
    it holds NOW - a card changed in between no longer matches."""
    row = row if isinstance(row, dict) else {}
    parts = (str(row.get("id")).strip(), str(row.get("action") or ""), card_title(row),
             detail_text(row))
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def sign_message(card_id: str, action: str, nonce: str, words_hash: str) -> bytes:
    """What the phone signs (design 11.3)."""
    return b"\x00".join((SIGN_MAGIC, str(card_id).encode("utf-8"), str(action).encode("utf-8"),
                         str(nonce).encode("utf-8"), str(words_hash).encode("ascii")))


# ---- the registry side ----------------------------------------------------


def approval_key_of(device_id: str) -> Optional[str]:
    """The device's stored approval key (SPKI, base64url), or None."""
    try:
        doc, why = load()
    except Exception:
        return None
    if why:
        return None
    row = _live_row(doc, device_id)
    key = row.get("approval_key") if row else None
    return key if isinstance(key, str) and key else None


def approval_key_state(device_id: str, row: Optional[dict] = None):
    """"waiting" while its card waits, True once stored, else False."""
    with _SIGN_LOCK:
        if device_id in _AK:
            return "waiting"
    key = row.get("approval_key") if isinstance(row, dict) else approval_key_of(device_id)
    return bool(isinstance(key, str) and key)


def _forget_signing(device_id: str) -> None:
    """A device was removed, or its key replaced: its waiting card is
    withdrawn and every challenge it holds is dead."""
    with _SIGN_LOCK:
        pid = _AK.pop(device_id, None)
        _AK_KEY.pop(device_id, None)
        if pid:
            _AK_WITHDRAWN.add(pid)
        for n in [n for n, v in _NONCES.items() if v["device"] == device_id]:
            del _NONCES[n]


def _device_only(you) -> Optional[tuple]:
    if not isinstance(you, str) or not _ID_RE.fullmatch(you):
        return 403, {"ok": False, "reason": "device_key_needed",
                     "error": SIGN_WORDS["device_key_needed"]}
    return None


def words_for_spki(spki_der: bytes) -> list:
    import hashlib
    d = hashlib.sha256(spki_der).digest()
    return words_for([(d[2 * i] * 256 + d[2 * i + 1]) % 1296 for i in range(4)])


def key_card_text(name: str, replacing: bool = False, words: Optional[Sequence[str]] = None) -> str:
    base = (KEY_REPLACE_CARD_TEXT if replacing else KEY_CARD_TEXT).format(name=name)
    if words:
        four = " · ".join(words)
        return f"{base}\n\nCheck that the phone shows these same four words:\n{four}"
    return base


def _k_decide(device_id: str, pid: str, spki: str, name: str, gate: Callable,
              tier_of: Callable, replacing: bool = False, joins: bool = False) -> None:
    """Raise the register_approval_key card and wait for it (its own thread).
    `replacing`: the device already has a key, so the card says it is a swap.
    `joins`: this attempt arrived while the SAME key was already waiting, so it
    shares `pid` with the waiter that raised that card - see the branch below."""
    words = words_for_spki(_unb64u(spki))
    text = key_card_text(name, replacing, words)
    try:
        if tier_of(KEY_ACTION) != "ask":
            raise LookupError("tier")
        v = gate(KEY_ACTION, {"text": text, "what": "let a phone approve risky actions with "
                              "its fingerprint or PIN", "device_name": name, "words": words,
                              "leaves_this_pc": False}, text)
        outcome, why = _verdict(v, KEY_ACTION, tier_of)
    except LookupError:
        outcome, why = "refused", f"{KEY_ACTION} is not set to \"ask\""
    except Exception as exc:
        outcome, why = "refused", f"the approval gate failed ({type(exc).__name__})"
    card = getattr(v, "request_id", None)
    with _SIGN_LOCK:
        current = _AK.get(device_id) == pid
        withdrawn = pid in _AK_WITHDRAWN
        if not joins:
            # The owner consumes its own mark. A joiner shares the id with the
            # owner, so it must not clear the mark before the owner reads it.
            _AK_WITHDRAWN.discard(pid)
        # Only the waiter that OWNS the slot clears it - and a joiner does when
        # the yes it waited for actually arrived, because that request is over.
        # A joiner that asked nothing new must leave the slot exactly as it is.
        if current and (not joins or outcome == "approved"):
            del _AK[device_id]
            _AK_KEY.pop(device_id, None)
    if joins and not withdrawn and outcome != "approved":
        # THE SAME REQUEST WAS ALREADY WAITING when this attempt arrived (audit
        # B-2): the gate reused that card, or answered it, before this attempt
        # could own anything. So it must change nothing - not the slot (that is
        # what made the owner's single "yes" store no key), not the card (taking
        # it off would throw that "yes" away). The waiter that raised it does
        # the store. Deliberately decided from what this attempt was, not from
        # what is pending NOW: an approval landing between the verdict and a
        # lookup must not talk this attempt into taking the slot.
        _audit("devices.approval_key", {"id": device_id, "state": "already_waiting",
                                       "card": outcome})
        return
    if withdrawn or not current:
        # Replaced by a newer request, or the device was removed: approving
        # this card stores nothing. It has no clock either (the approval-key
        # flow is one of the three the owner exempted on 2026-10-23), so take
        # it off the list here or it waits for ever for a decision that can no
        # longer store anything. No-op on a backend without `withdraw`.
        #
        # `card`, the gate's own id, NOT `pid`: `pid` is this module's request
        # token (secrets.token_hex) while a card id is uuid4().hex[:12], so
        # withdraw's `WHERE id=?` could never match it (audit B-1).
        _take_off(card, "the approval-key request it asked about was cancelled "
                        "or replaced")
        _audit("devices.approval_key", {"id": device_id, "state": "withdrawn", "card": outcome})
        return
    if outcome != "approved":
        _audit("devices.approval_key", {"id": device_id, "state": outcome})
        _publish("devices", {})
        return

    def change(doc):
        row = _live_row(doc, device_id)
        if row is None:
            return
        row["approval_key"] = spki

    try:
        _mutate(change)
    except Exception as exc:
        _audit("devices.approval_key", {"id": device_id, "state": "failed",
                                        "why": type(exc).__name__})
        return
    with _SIGN_LOCK:      # a new key: challenges made for the old one are dead
        for n in [n for n, v in _NONCES.items() if v["device"] == device_id]:
            del _NONCES[n]
    _audit("devices.approval_key", {"id": device_id, "state": "registered"})
    _publish("devices", {})


def register_key(body, *, you: str, gate: Optional[Callable] = None,
                 tier_of: Optional[Callable] = None, spawn: Optional[Callable] = None,
                 armed: Optional[Callable] = None) -> tuple:
    """POST /api/devices/approval-key {"public_key"}. A device key only."""
    refused = _device_only(you)
    if refused:
        return refused
    if _crypto() is None:
        return 503, {"ok": False, "reason": "no_crypto", "error": SIGN_WORDS["no_crypto"]}
    if not isinstance(body, dict) or set(body) != {"public_key"}:
        return 400, {"ok": False, "reason": "bad_request", "error": SIGN_WORDS["bad_request"]}
    spki, problem = parse_public_key(body["public_key"])
    if spki is None:
        return 400, {"ok": False, "reason": "bad_key", "error": problem}
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    doc, why = load()
    if why:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}
    row = _live_row(doc, you)
    if row is None:
        return 403, {"ok": False, "reason": "device_key_needed",
                     "error": SIGN_WORDS["device_key_needed"]}
    tier = tier_of(KEY_ACTION)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{KEY_ACTION} is tier {tier!r} in jarvis-framework.toml; turning on signed "
            f"approvals needs a person to say yes, so it must be 'ask'")}
    if not (armed or _owner_check_armed)():
        return 503, {"ok": False, "error": DEVICES_WORDS["no_owner_check"]}
    pid = secrets.token_hex(8)
    joins = False
    with _SIGN_LOCK:
        old = _AK.get(you)
        if old is not None and _AK_KEY.get(you) == spki:
            # THE SAME KEY IS ALREADY WAITING (audit B-2): this is a retry,
            # almost always because the first answer was lost on the way to the
            # phone. The gate raises ONE card for one identical request, so
            # replacing the slot here would orphan the waiter already blocked
            # on that card - and when the owner approved it, that waiter would
            # find the slot replaced and store nothing, discarding the yes.
            # So the retry JOINS the waiting request: same id, same waiter
            # owns it, and the new waiter reports "already waiting" and stops.
            pid = old
            joins = True
        else:
            if old:                     # a genuinely different key replaces it
                _AK_WITHDRAWN.add(old)
            _AK[you] = pid
            _AK_KEY[you] = spki
    name = str(row.get("name") or "This phone")
    replacing = bool(row.get("approval_key"))
    try:
        spawn(lambda: _k_decide(you, pid, spki, name, gate, tier_of, replacing, joins))
    except Exception:
        with _SIGN_LOCK:
            if _AK.get(you) == pid:
                del _AK[you]
                _AK_KEY.pop(you, None)
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"waiting": True}


# ---- the challenge ---------------------------------------------------------


def _pending() -> list:
    import jarvis_gate
    return list(jarvis_gate.pending())


def _find_row(rows, card_id) -> Optional[dict]:
    want = str(card_id).strip()
    for r in rows or ():
        if isinstance(r, dict) and str(r.get("id")).strip() == want:
            return r
    return None


def challenge(body, *, you: str, pending: Optional[Callable] = None) -> tuple:
    """POST /api/approve/challenge {"id"}. A device key that has an approval
    key. The nonce lives in memory only, for this card and this device."""
    refused = _device_only(you)
    if refused:
        return refused
    if not isinstance(body, dict) or set(body) != {"id"} \
            or not isinstance(body["id"], (str, int)) or isinstance(body["id"], bool) \
            or str(body["id"]).strip() == "":
        return 400, {"ok": False, "reason": "bad_request",
                     "error": SIGN_WORDS["challenge_request"]}
    if approval_key_of(you) is None:
        return 403, {"ok": False, "reason": "no_approval_key", "owner_check": "no_approval_key",
                     "error": SIGN_WORDS["no_approval_key"]}
    try:
        row = _find_row((pending or _pending)(), body["id"])
    except Exception:
        return 503, {"ok": False, "error": "The approval queue could not be read."}
    if row is None:
        return 404, {"ok": False, "reason": "no_such_card", "error": SIGN_WORDS["no_such_card"]}
    nonce = _b64u(secrets.token_bytes(16))
    now = _now()
    with _SIGN_LOCK:
        for n in [n for n, v in _NONCES.items() if now - v["at"] > NONCE_SECONDS]:
            del _NONCES[n]
        mine = [n for n, v in _NONCES.items() if v["device"] == you]
        while len(mine) >= NONCES_PER_DEVICE:
            del _NONCES[mine.pop(0)]     # insertion order: the oldest goes
        _NONCES[nonce] = {"card": str(row.get("id")).strip(), "device": you, "at": now}
    return 200, {"nonce": nonce, "words_sha256": words_sha256(row), "expires_in": NONCE_SECONDS}


def _take_nonce(nonce, card_id: str, device_id: str) -> bool:
    """Burn `nonce`; True only if it was ours, for this card, still fresh."""
    with _SIGN_LOCK:
        got = _NONCES.pop(nonce, None) if isinstance(nonce, str) else None
    return bool(got and got["device"] == device_id and got["card"] == card_id
                and _now() - got["at"] <= NONCE_SECONDS)


def check_signed_approval(body, row: dict, device_id: str) -> Optional[tuple]:
    """What POST /api/approve needs for a RISKY card approved from a device
    that holds its own key (jarvis_owner_check.approve_check calls this).
    None: the signature is good. Otherwise (status, body) to answer with,
    and nothing is approved. The nonce is burnt whether the signature was
    good or not."""
    def no(kind, code=403):
        return code, {"ok": False, "owner_check": kind, "error": SIGN_WORDS[kind]}

    key = approval_key_of(device_id)
    if key is None:
        return no("no_approval_key")
    sig = body.get("signature") if isinstance(body, dict) else None
    if not isinstance(sig, dict):
        return no("no_signature")
    card_id = str(row.get("id")).strip()
    fresh = _take_nonce(sig.get("nonce"), card_id, device_id)     # burnt either way
    if sig.get("device") != device_id or not fresh or not isinstance(sig.get("sig"), str):
        return no("bad_signature")
    message = sign_message(card_id, str(row.get("action") or ""), sig["nonce"],
                           words_sha256(row))
    good = signature_ok(key, message, sig["sig"])
    if good is None:
        return no("cannot_check", 503)
    return None if good else no("bad_signature")


# ---------------------------------------------------------------------------
# The routes - wrapped round the handler, like jarvis_owner_check.install()
# ---------------------------------------------------------------------------

WEB_SESSION_ROUTE = "/api/devices/web-session"
WEB_LOGOUT_ROUTE = "/api/devices/web-logout"
#: Inside `collect`'s answer for a browser: the key to put in its cookie.
#: Taken out of the body before anything is sent.
COOKIE_KEY = "_cookie_key"
#: Make a browser/laptop key from the PC's own Settings (2026-12-12), and the
#: switch for which ways of making one are allowed. Both answer only a request
#: from this PC itself; the desktop asks Windows Hello before it sends either.
MINT_ROUTE = "/api/devices/mint"
MINT_METHODS_ROUTE = "/api/devices/mint-methods"

GET_ROUTES = ("/api/pair/session", "/api/devices", "/api/pc/battery",
              "/api/clip/inbox", "/api/clip/held")
POST_ROUTES = ("/api/pair/start", "/api/pair/cancel", "/api/pair/claim", "/api/pair/collect",
               "/api/devices/remove", "/api/devices/label", "/api/devices/shared",
               "/api/devices/abilities", "/api/devices/battery", "/api/devices/cut-off",
               "/api/clip/push", "/api/clip/send", "/api/clip/clear",
               CLEANUP_ROUTE, "/api/devices/approval-key",
               "/api/approve/challenge", WEB_SESSION_ROUTE, WEB_LOGOUT_ROUTE,
               MINT_ROUTE, MINT_METHODS_ROUTE)
#: The only routes in Atlas that take no key: the phone has none yet, and
#: clearing your own browser cookie must work even after the key was revoked.
KEYLESS = ("/api/pair/claim", "/api/pair/collect", WEB_LOGOUT_ROUTE)

_ARMED = False


def armed() -> bool:
    """True once install() has wrapped the server. /api/version reports it
    as capabilities.pairing = {"version": 1}."""
    return _ARMED


def capability():
    """capabilities.pairing for /api/version: {"version": 1, "signed_approvals":
    true} (the second key is phase 2, 2026-09-29; additive, `version` stays
    1), or False."""
    return {"version": 1, "signed_approvals": True} if _ARMED else False


def _own_port(handler) -> Optional[int]:
    try:
        return int(handler.connection.getsockname()[1])
    except Exception:
        pass
    main = sys.modules.get("__main__")
    try:
        return int(getattr(main, "HUD_PORT"))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# The browser session (2026-10-23, the PWA slice)
# ---------------------------------------------------------------------------
#
# A browser is the one client that cannot always send X-Jarvis-Token: its
# EventSource API has no way to set a header. The HUD's own token has three
# ways in (header, `jarvis_token` cookie, one-time ?token=), and the HUD page
# already puts its token in the event stream's query string; a web app's
# pairing key is a DEVICE key, and until now `wrap_token_ok` looked only at
# the header for those. These two routes finish the same shape for a device:
# exchange the key (sent as a header by a normal fetch) for the HttpOnly
# cookie the browser sends by itself from then on, and clear it again.


def _is_https(handler) -> bool:
    """True only when the request arrived over TLS (the optional local
    certificate). A plain-http request must NOT get a `Secure` cookie: the
    browser would refuse to send it and the session would look broken."""
    try:
        import ssl
        return isinstance(getattr(handler, "connection", None), ssl.SSLSocket)
    except Exception:
        return False


def session_cookie(key: str, *, max_age: int = WEB_SESSION_MAX_AGE,
                   secure: bool = False) -> str:
    """The `Set-Cookie` value for a browser session. `max_age=0` clears it.

    HttpOnly: a page's script cannot read it. SameSite=Strict: a cross-site
    request never carries it, so the CSRF property the Origin check gives us
    is kept. Secure only over TLS. The value is the device key itself - the
    registry keeps only its SHA-256, and every request re-checks it, so a
    cookie is another way to PRESENT the key, never a second credential.
    """
    parts = [f"{WEB_COOKIE}={key}", "Path=/", "HttpOnly", "SameSite=Strict",
             f"Max-Age={int(max_age)}"]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def web_session(*, you: str, peer, local=None, key: str = "",
                secure: bool = False) -> tuple:
    """POST /api/devices/web-session - exchange the key a fetch can send for
    the cookie a browser's EventSource can send by itself.

    `you` is who the already-checked key said it was ("pc", "shared" or a
    device id). Returns (status, body, extra_headers), like every other
    route here except that this one also writes a header.

    Only from this PC or from a device on Tailscale/Meshnet: a browser
    session is for the owner's own devices, and the private network is how
    they reach this PC (no public tunnel, CLAUDE.md rule 2). The key was
    already checked by `_allowed`; this refuses a peer that could not use a
    session anyway, and names the device so the web app can show it.
    """
    here = from_this_pc(peer, local)
    if not here and mesh_peer(peer, local) != "mesh":
        return 403, {"ok": False, "reason": "off_network",
                     "error": ("A browser session can only be opened from this PC "
                               "or from another device on Tailscale or Meshnet.")}, []
    doc, why = load()
    if why:
        return 503, {"ok": False, "error": DEVICES_WORDS["registry_unreadable"]}, []
    if you in ("pc", "shared"):
        device_id = you
        name = "This PC" if you == "pc" else "Shared key"
        kind = "pc" if you == "pc" else "phone"
    else:
        row = _live_row(doc, you)
        if row is None:
            return 401, {"ok": False, "reason": "device_removed",
                         "error": "This device is no longer paired."}, []
        device_id, name = row["id"], row_shown(row)
        kind = row.get("kind") or "phone"
    if not key:
        return 401, {"ok": False, "error": "bad or missing X-Jarvis-Token"}, []
    return 200, {"ok": True, "device_id": device_id, "device_name": name,
                 "kind": kind, "from_this_pc": here}, [
        ("Set-Cookie", session_cookie(key, secure=secure))]


def web_logout(*, secure: bool = False) -> tuple:
    """POST /api/devices/web-logout - clear the browser session cookie.

    Keyless on purpose: clearing your own cookie must work after the device
    was revoked, when the key is refused. It revokes nothing - Remove is the
    route that cuts a device off (immediately, and it stays cut off).
    """
    return 200, {"ok": True}, [
        ("Set-Cookie", session_cookie("", max_age=0, secure=secure))]


# --------------------------------------------------------------------------
#   A slower keepalive for an idle phone (the owner's ask, 2026-12-26)
# --------------------------------------------------------------------------
# The event stream writes `: keepalive` about every 20 seconds. A phone that is
# idle and on battery may ask for fewer, with the header below, so its radio
# wakes less. Events still go out at once; only the empty keepalive lines are
# held back. The answer carries the same header, so a phone knows this PC
# listened before it waits any longer for a line.

PACE_HEADER = "X-Jarvis-Keepalive"
PACE_MIN, PACE_MAX = 20, 120
_KEEPALIVE_LINE = b": keepalive\n\n"


def keepalive_pace(value) -> int:
    """The seconds asked for, held to 20-120. 20 (the usual) when unsure."""
    try:
        return min(max(int(str(value).strip()), PACE_MIN), PACE_MAX)
    except (TypeError, ValueError):
        return PACE_MIN


class _PacedStream:
    """Round `wfile` for one event stream: drops a keepalive line until
    `pace` seconds have passed since anything was last written."""

    __slots__ = ("_raw", "_pace", "_clock", "_last")

    def __init__(self, raw, pace: int, clock=time.monotonic):
        self._raw, self._pace, self._clock = raw, pace, clock
        self._last = clock()

    def write(self, data):
        now = self._clock()
        # The server offers a line every 20 s; `- 1` keeps 60 from becoming 80.
        if data == _KEEPALIVE_LINE and now - self._last < self._pace - 1:
            # A removed device must still be cut off at the usual beat.
            check = getattr(self._raw, "_check", None)
            if check is not None:
                check()
            return len(data)
        self._last = now
        return self._raw.write(data)

    def __getattr__(self, name):
        return getattr(self._raw, name)


def _paced(handler, pace: int, serve):
    """Run `serve(handler)` with its stream paced, then put things back."""
    raw, end = handler.wfile, handler.end_headers

    def end_headers():
        handler.send_header(PACE_HEADER, str(pace))
        handler.end_headers = end
        end()

    handler.wfile, handler.end_headers = _PacedStream(raw, pace), end_headers
    try:
        return serve(handler)
    finally:
        handler.wfile, handler.end_headers = raw, end


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET` and `do_POST` for the pairing and device
    routes. Every other request goes straight to the original. `token_ok`
    is wrapped too (idempotent), so a device key is checked here even if the
    caller passed the original. Returns the banner line."""
    global _ARMED
    token_ok = wrap_token_ok(token_ok)
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(post0, "_jarvis_devices", False):
        _ARMED = True
        return "  devices    a key per device, pairing by QR code (already on)"

    def _sign_in_page(self) -> bool:
        """True for a keyless call from Atlas's own sign-in page on the mesh,
        opened by the PC's mesh name: `Origin` is exactly the address the
        request was sent to. The server's own list cannot know that name
        before anything has signed in."""
        try:
            import jarvis_browser
            return (mesh_peer(*_peer_local(self)) == "mesh"
                    and bool(jarvis_browser.mesh_name_origin(
                        self.headers.get("Origin"), self.headers.get("Host"),
                        https=_is_https(self))))
        except Exception:
            return False

    def _allowed(self, *, keyless: bool) -> bool:
        try:
            if not (origin_ok(self) or (keyless and _sign_in_page(self))):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not keyless and not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _body(self):
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:
            return None
        return body

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in GET_ROUTES:
            if route == "/api/events":
                headers = getattr(self, "headers", None)
                pace = keepalive_pace(headers.get(PACE_HEADER) if headers else None)
                if pace > PACE_MIN:
                    return _paced(self, pace, get0)
            return get0(self)
        if not _allowed(self, keyless=False):
            return None
        peer, local = _peer_local(self)
        here = from_this_pc(peer, local)
        try:
            if route == "/api/pair/session":
                code, out = session_view(here=here)
            elif route == "/api/pc/battery":
                code, out = pc_battery()
            elif route == "/api/clip/inbox":
                code, out = clip_inbox()
            elif route == "/api/clip/held":
                code, out = clip_held(here=here)
            else:
                code, out = 200, devices_view(you=_who(self), here=here)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route not in POST_ROUTES:
            if route == "/api/chat":
                # private-chat.patch: the chat turn's device last_seen is
                # written by the token check before the body says whether the
                # turn is private, so it is HELD here and written only if the
                # handler did not drop it. Fail-safe both ways: a private turn
                # writes nothing, and a request that never reaches the body
                # (or an older hud that knows nothing of this) still updates
                # the registry exactly as it did before this patch.
                hold_seen(self)
                try:
                    return post0(self)
                except BaseException:
                    # private-chat.patch: a request that fails after the token
                    # check writes NO sighting - drop it and let the error go
                    # on (the hud's own drop already does this for a private
                    # turn that reaches its body; this covers everything else).
                    drop_seen(self)
                    raise
                finally:
                    commit_seen(self)
            return post0(self)
        if not _allowed(self, keyless=route in KEYLESS):
            return None
        peer, local = _peer_local(self)
        body = _body(self)
        extra = None
        try:
            if route == "/api/pair/claim":
                code, out = claim(body, peer=peer, local=local)
            elif route == "/api/pair/collect":
                code, out = collect(body, peer=peer, local=local)
            else:
                here = from_this_pc(peer, local)
                you = _who(self)
                if route == "/api/pair/start":
                    code, out = start(body, here=here, default_port=_own_port(self))
                elif route == "/api/pair/cancel":
                    code, out = cancel(here=here)
                elif route == "/api/devices/approval-key":
                    code, out = register_key(body, you=you)
                elif route == "/api/approve/challenge":
                    code, out = challenge(body, you=you)
                elif route == "/api/devices/remove":
                    code, out = remove(body, you=you)
                    if out.get("was_this_device"):
                        # Its own answer still goes out; the next write does not.
                        self._jarvis_guard_device = None
                elif route == "/api/devices/cut-off":
                    code, out = cut_off(body, here=here)
                elif route == "/api/devices/label":
                    code, out = label(body, you=you)
                elif route == "/api/devices/battery":
                    code, out = set_battery(body, you=you)
                elif route == "/api/clip/push":
                    code, out = clip_push(body, you=you)
                elif route == "/api/clip/send":
                    code, out = clip_send(body, here=here)
                elif route == "/api/clip/clear":
                    code, out = clip_clear(body, here=here)
                elif route == "/api/devices/abilities":
                    code, out = set_ability(body, here=here)
                elif route == CLEANUP_ROUTE:
                    code, out = cleanup(body, you=you)
                elif route == WEB_SESSION_ROUTE:
                    code, out, extra = web_session(
                        you=you, peer=peer, local=local,
                        key=_presented_key(self), secure=_is_https(self))
                elif route == WEB_LOGOUT_ROUTE:
                    code, out, extra = web_logout(secure=_is_https(self))
                elif route == MINT_ROUTE:
                    code, out = mint_from_settings(body, here=here)
                elif route == MINT_METHODS_ROUTE:
                    code, out = set_mint_methods(body, here=here)
                else:
                    code, out = shared(body, you=you, here=here)
        except Exception as exc:
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        if isinstance(out, dict) and COOKIE_KEY in out:
            extra = [("Set-Cookie", session_cookie(out.pop(COOKIE_KEY), secure=_is_https(self)))]
        if extra:
            return self._send(code, out, extra_headers=extra)
        return self._send(code, out)

    do_GET._jarvis_devices = True
    do_POST._jarvis_devices = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    _ARMED = True
    # A browser with no app (an iPad): the sign-in page, mesh names and the
    # optional https port (jarvis_browser.py). Without it, everything here
    # works as before.
    try:
        import jarvis_browser
        line = jarvis_browser.install(handler_cls, devices=sys.modules[__name__],
                                      token_ok=token_ok)
        if line:
            print(line)
    except ImportError:
        pass
    except Exception as exc:
        print(f"  browser    NOT ON ({type(exc).__name__})")
    doc, why = load()
    if why:
        return "  devices    the device list cannot be read - only this PC can reach Atlas"
    n = sum(1 for r in doc["devices"] if not r.get("removed") and r.get("token_sha256"))
    if doc["shared"]["retired"]:
        retired = " ; old shared key retired (this PC only)"
    elif n:
        retired = " ; old shared key: first pairing done, so this PC only"
    else:
        retired = " ; old shared key still open for a first device"
    return f"  devices    {n} paired device(s), pairing by QR code on{retired}"


# ---------------------------------------------------------------------------
# Minting a key at the PC (2026-10-23, the PWA slice)
# ---------------------------------------------------------------------------
#
# The phone pairs by scanning the PC's QR code and proving it holds the
# session secret, an HMAC exchange between two programs. A BROWSER cannot run
# that exchange, and a browser holding only the old shared token stops
# working once any device has a key of its own (the first-pairing rule
# above). So the owner mints the browser's key HERE, at the PC, and carries
# it to the browser once - the web app pastes it into its pairing sheet and
# exchanges it for the `jarvis_token` cookie (web_session above).
#
# This command opens NO network surface: a route for it would be a second,
# remote way to create credentials, which is exactly what the pair_device
# card exists to gate. A terminal on this PC is already full control of
# Atlas (the owner can run --start-fresh, which rewrites the registry
# wholesale), so no card is raised; the key is printed ONCE to the terminal
# that asked for it, never written to a file, and only its SHA-256 reaches
# the registry. Say it back to the owner in those terms in the CLI.

MINT_WORDS = {
    "bad_name": ("A device name is 1-40 characters: letters and digits of any "
                 "script, space, and - _ . ' ( ) only. Nothing was added."),
    "bad_kind": ('A browser device can say it is a "phone", a "laptop" or a '
                 '"tablet". Nothing was added.'),
}


def mint_browser_key(name: str, kind: str = "tablet") -> tuple:
    """Create a named device row for a browser/PWA; returns (device id, key).

    `kind` is display only, one of DEVICE_KINDS - a browser on a tablet is a
    tablet; "pc" is this PC and is not mintable. Raises ValueError with the
    owner's sentence when the name or kind is refused, and nothing is written
    in that case. Call this only from the PC (the CLI below): it makes a
    credential without the pairing card, which is right for the owner at
    this PC's own terminal and would not be right over the network.
    """
    if not name_ok(name):
        raise ValueError(MINT_WORDS["bad_name"])
    if not kind_ok(kind):
        raise ValueError(MINT_WORDS["bad_kind"])
    device_id, token = _mint(name, kind)
    _audit("devices.minted", {"id": device_id})
    _publish("devices", {})
    return device_id, token


# ---------------------------------------------------------------------------
# The key button on the PC (the owner's choice of 2026-12-12)
# ---------------------------------------------------------------------------
#
# Until 2026-12-12 a browser or laptop key could only be made at this PC's
# terminal (the 2026-11-14 rule above). The owner chose to add a button in the
# PC's own Settings, behind Windows Hello, and to keep the terminal way, with
# "which ways are allowed" as a setting that also needs Windows Hello to change.
#
# What the backend enforces: both routes answer ONLY a request from this PC
# itself (`from_this_pc`), with this PC's own key and the usual origin check,
# so nothing on the mesh - not the phone, not the laptop the key is for - can
# make a key or change the switch. What the desktop adds on top: Windows Hello
# before it sends either request (`jarvis-desktop/src-tauri/src/devices.rs`).
# That is exactly the terminal way's trust, plus a person at the PC: a
# terminal on this PC is already full control of Atlas.
#
# The terminal switch is a preference, not a lock: anyone at a terminal on this
# PC can edit the device list directly. It is offered because the owner asked
# for the choice, and the words say so.

#: The ways a browser/laptop key can be made, each on unless switched off.
#: "scan" is "Sign in a browser" (the QR code a browser opens, then a card).
MINT_METHODS = ("button", "terminal", "scan")

MINT_ROUTE_WORDS = {
    "not_here": "Making a key works only in Atlas Desktop on the PC itself.",
    "button_off": ("Making a key from Settings is switched off. Turn it back on "
                   "under Settings, Devices, or use the PowerShell way."),
    "terminal_off": ("Making a key from PowerShell is switched off in Atlas "
                     "Desktop's Settings, Devices. Turn it back on there, or "
                     "use the button."),
    "one_must_stay": "At least one way of making a key has to stay on.",
    "bad_methods": ("Say which ways stay on: the Settings button, PowerShell, scanning a QR "
                    "code, or more than one."),
    "broken": "The device list could not be read, so nothing was changed.",
}


def mint_methods(doc: Optional[dict] = None) -> dict:
    """Which ways of making a key are on, each True unless switched off."""
    if doc is None:
        doc, _why = load()
    saved = doc.get("mint") if isinstance(doc, dict) else None
    saved = saved if isinstance(saved, dict) else {}
    return {m: saved.get(m) is not False for m in MINT_METHODS}


def mint_from_settings(body, *, here: bool) -> tuple:
    """POST /api/devices/mint {"name", "kind"}: the Settings button's key.

    Only from this PC. Returns the key ONCE, the same as the terminal way;
    only its SHA-256 is written."""
    if not here:
        return 403, {"ok": False, "error": MINT_ROUTE_WORDS["not_here"]}
    doc, why = load()
    if why:
        return 503, {"ok": False, "error": MINT_ROUTE_WORDS["broken"]}
    if not mint_methods(doc)["button"]:
        return 403, {"ok": False, "error": MINT_ROUTE_WORDS["button_off"]}
    body = body if isinstance(body, dict) else {}
    name = body.get("name")
    kind = body.get("kind") or "laptop"
    try:
        device_id, token = mint_browser_key(name if isinstance(name, str) else "",
                                            kind if isinstance(kind, str) else "")
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    return 200, {"ok": True, "device_id": device_id, "token": token}


def set_mint_methods(body, *, here: bool) -> tuple:
    """POST /api/devices/mint-methods {"button": bool, "terminal": bool, "scan": bool}.


    Only from this PC; the desktop asks Windows Hello first. At least one way
    stays on, so the owner can always make a key."""
    if not here:
        return 403, {"ok": False, "error": MINT_ROUTE_WORDS["not_here"]}
    body = body if isinstance(body, dict) else {}
    wanted = {m: body[m] for m in MINT_METHODS if m in body}
    if not wanted or not all(isinstance(v, bool) for v in wanted.values()) \
            or any(k not in MINT_METHODS for k in body):
        return 400, {"ok": False, "error": MINT_ROUTE_WORDS["bad_methods"]}

    def change(doc):
        now = mint_methods(doc)
        now.update(wanted)
        # A key still has to be makeable for a laptop, which cannot scan.
        if not (now["button"] or now["terminal"]):
            raise ValueError(MINT_ROUTE_WORDS["one_must_stay"])
        # `scan` is written only when off, so a PC rolled back to a version
        # before it can still read the list (an unknown word there counts as
        # a broken list, and every device would be refused).
        doc["mint"] = {m: v for m, v in now.items() if m != "scan" or v is False}
        return now

    try:
        now = _mutate(change)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Broken:
        return 503, {"ok": False, "error": MINT_ROUTE_WORDS["broken"]}
    if not now["scan"]:
        # Switching it off also ends a browser's sign-in that is half way.
        with _LOCK:
            s = _tick()
            if s is not None and s.browser and s.state in LIVE_STATES:
                _end(s, "cancelled", "scanning was switched off")
    _audit("devices.mint_methods", dict(now))
    _publish("devices", {})
    return 200, {"ok": True, "mint": now}


def _cli_mint(argv) -> int:
    """`--add-device NAME [--kind KIND]`: the one-time reveal, on this PC."""
    import argparse
    parser = argparse.ArgumentParser(
        prog="jarvis_devices.py", add_help=False,
        description="Create a device key for a browser/PWA on this PC.")
    parser.add_argument("--add-device", metavar="NAME", required=True)
    parser.add_argument("--kind", default="tablet", choices=DEVICE_KINDS)
    try:
        args = parser.parse_args(list(argv))
    except SystemExit:
        # argparse already said what was wrong, in its own words.
        return 2
    if not mint_methods()["terminal"]:
        print("  devices    " + MINT_ROUTE_WORDS["terminal_off"])
        return 2
    try:
        device_id, token = mint_browser_key(args.add_device, args.kind)
    except ValueError as exc:
        print("  devices    " + str(exc))
        return 2
    except Exception as exc:
        print(f"  devices    the device list could not be written "
              f"({type(exc).__name__}). Nothing was added.")
        return 1
    print(f"  device     {args.add_device} ({args.kind}) is now device {device_id}")
    print(f"  key        {token}")
    print("             Shown ONCE. Paste it into the browser's pairing sheet on")
    print("             that device. Only its SHA-256 is saved on this PC, so it")
    print("             cannot be shown again - mint another device and Remove")
    print("             this one to replace it.")
    print("  next       Open this PC's mesh address in that browser (or its mesh")
    print("             name); the web app exchanges the key for its own cookie.")
    print("  remove     Settings, Devices removes it, and that cuts it off at")
    print("             once.")
    return 0


def main(argv=None) -> int:
    """The module's command line: what is paired, --start-fresh, or
    --add-device. `argv` lets the suite run the real entry point in-process."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--start-fresh" in argv:
        print("  " + start_fresh())
        return 0
    if "--add-device" in argv:
        return _cli_mint(argv)
    doc, why = load()
    if why:
        print(f"  devices    {DEVICES_WORDS['registry_unreadable']}")
        return 1
    live = [r for r in doc["devices"] if not r.get("removed") and r.get("token_sha256")]
    print(f"  devices    {len(live)} paired")
    for r in live:
        # The owner's label when he gave one, else the name the phone sent -
        # never a key, and never the label's absence spelled out (an older
        # registry has no `label` key at all and must print exactly as before).
        print(f"             {r['id']}  {row_shown(r)}")
    print(f"  shared key {'retired (this PC only)' if doc['shared']['retired'] else 'works'}"
          f"{'' if _first_pairing(doc) else ' - from this PC only now: the first device has its own key'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
