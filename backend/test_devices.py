"""test_devices.py - pairing a phone by QR code, and a key per device.

    python3 backend/test_devices.py

docs/PAIRING-DESIGN.md section 10's backend list, row by row:
  * the key: its shape and length; only its hash is written (the registry
    file and every audit line are searched for the key's text);
  * wrap_token_ok: a device key works; a removed or unknown one is refused
    and never falls back to the old check; the shared key works before
    Retire, is refused from a mesh address after it and still works from
    loopback and from this PC's own address; an unreadable registry refuses
    device keys and treats the shared key as retired - except from this PC;
    the 401 gets its `key` reason; last_seen is written at most once a
    minute;
  * the shared key is a FIRST-PAIRING bootstrap (2026-10-05): accepted from
    another device only while no device holds a key of its own, refused
    afterwards with `key: shared_first_pair_only` and an audit line, and the
    window reopens when every device is removed; this PC and every device
    with its own key keep working either way, and Bring it back is refused
    with plain words instead of a card that could not work;
  * the stream guard: a write after Remove raises BrokenPipeError;
  * the hunk order on the stacked jarvis_hud.py;
  * pairing: start is PC only; the address rule; the QR text round-trips
    through the parser; the session view never holds the code or secret;
    claim from outside the mesh, and from this PC, is refused; 3 wrong
    proofs burn it and a 4th right one is refused; the 10 minutes are
    enforced with a fake clock; a good claim raises exactly one pair_device
    card with the name and words in its text; wrong tier -> refused;
    denied, timed out, cancelled while waiting -> no key; approved ->
    collect gives the key once, a second collect is 410; a new start
    withdraws the old card;
  * Remove, Retire (uses_it_yourself), Bring back (a card, PC only, 409
    under Lockdown - and 409 with plain words, no card, while a device holds
    a key of its own);
  * cleaning up duplicate/inactive devices (Gemini's ruling 5.6, 2026-11-21):
    the dry run's list and its 200 contract, writing nothing and raising no
    card; the 30-day-active rule; the last-active and requesting-device
    promises; ONE devices_cleanup card for a real run, nothing written until
    it is approved; the approved run removing exactly the listed rows with
    the registry copy written first; a denial and a refusal changing nothing
    and saying so; and the gate rows, card words, "What asks first" row,
    settings copies, parity entry and API section that make the action real;
  * devices/registry.json is not in a backup (jarvis_backup's own code);
  * the tables that must know the new actions;
  * no key, secret or code in any audit line, event or printed line.

No pytest, no network, no model. A temporary settings folder; the gate,
tiers and clocks are stand-ins.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
import typing
from pathlib import Path

try:
    import tomllib
except ImportError:                       # pragma: no cover - Python < 3.11
    import tomli as tomllib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

#: devices.patch's OWN two lines for this action, used by the
#: later_rewriting() question below. The question is "does a later patch
#: REWRITE one of the lines devices.patch wrote", so the needle is the LINE,
#: not the bare action name: gate-touches.patch (2026-10-20) names
#: register_approval_key again, in its own `_REPLACES_ACTIONS` table for the
#: blind-approval guards, without touching either of these lines. A bare name
#: flagged that new table and proved nothing about the lines that matter.
DEVICES_TIER_LINE = ('"register_approval_key",  # jarvis_devices.py acts only '
                     'on tier "ask"')
DEVICES_RISK_LINE = '"register_approval_key": ("yes", "local",'

require_shipped("jarvis_devices.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-devices-"))
AUDIT: list = []
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda event, detail=None, *a, **k: AUDIT.append((event, detail))
fw.action_tier = lambda a: "ask"
sys.modules.setdefault("jarvis_framework", fw)

import jarvis_devices as D  # noqa: E402
import jarvis_owner_check as OC  # noqa: E402
import _stack  # noqa: E402

# This container's own addresses must not make a test peer "this PC".
OC._OWN_CACHE.update(at=time.monotonic() + 1e9, set=frozenset())

PASSED, FAILED = [], []
SKIPPED = []
EVENTS: list = []
D._publish = lambda kind, data: EVENTS.append((kind, dict(data)))

MESH = "100.101.2.3"
MESH6 = "fd7a:115c:a1e0::5"
HOME = "192.168.1.20"
PC_MESH = "100.64.9.9"          # this PC's own Tailscale address
SHARED = "S" * 43               # the old shared key in these tests


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class Verdict:
    def __init__(self, allowed, tier="ask", outcome=None, reason=""):
        self.allowed, self.tier, self.outcome, self.reason = allowed, tier, outcome, reason


APPROVE = Verdict(True, "ask", "approved")
DENY = Verdict(False, "ask", "denied")
TIMEOUT = Verdict(False, "ask", "timed_out")


class Gate:
    """Records every card; answers with `verdict` (or calls it)."""

    def __init__(self, verdict=APPROVE):
        self.verdict, self.cards = verdict, []

    def __call__(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        return self.verdict() if callable(self.verdict) else self.verdict


def now_spawn(fn):
    fn()


class Clock:
    def __init__(self):
        self.mono, self.wall = 1000.0, 1_790_000_000.0

    def __enter__(self):
        self._keep = (D._now, D._wall)
        D._now, D._wall = (lambda: self.mono), (lambda: self.wall)
        return self

    def __exit__(self, *exc):
        D._now, D._wall = self._keep

    def tick(self, s):
        self.mono += s
        self.wall += s


def fresh():
    """A new, empty settings folder and a clean module.

    The token-failure bucket is reset too: it is process-global in
    jarvis_owner_check (as it is in the running HUD), and a test that refuses
    a bad key must not leave the next test's peer blocked (RA-2 audit,
    2026-10-23)."""
    d = Path(tempfile.mkdtemp(prefix="cfg-", dir=_TMP))
    fw.CONFIG_DIR = d
    fw.action_tier = lambda a: "ask"
    D._reset_for_tests()
    OC.TOKEN_FAILURES = OC.TokenFailureLimiter()
    AUDIT.clear()
    EVENTS.clear()
    return d


class FakeHandler:
    def __init__(self, path="/", token=None, peer="127.0.0.1", local="127.0.0.1", body=b"{}",
                 cookie=None, headers=None):
        self.path = path
        self.headers = dict(headers or {})
        if token is not None:
            self.headers["X-Jarvis-Token"] = token
        if cookie is not None:
            self.headers["Cookie"] = f"jarvis_token={cookie}"
        self.client_address = (peer, 50000)
        self.connection = types.SimpleNamespace(getsockname=lambda: (local, 4719))
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.wfile = io.BytesIO()
        self.sent = []
        self.sent_headers = []

    def do_GET(self):
        self.sent.append(("original GET", self.path))

    def do_POST(self):
        self.sent.append(("original POST", self.path))

    def _send(self, code, obj, *args, **kwargs):
        self.sent.append((code, obj))
        self.sent_headers.append(list(kwargs.get("extra_headers") or []))
        return code


class Original:
    """The owner's _token_ok, as far as these tests need it: the shared key -
    in the same three ways the real HUD accepts it (header, jarvis_token
    cookie, one-time ?token=), because the device wrapper must fall back to
    that decision unchanged."""

    def __init__(self):
        self.calls = 0

    def __call__(self, handler):
        self.calls += 1
        if handler.headers.get("X-Jarvis-Token") == SHARED:
            return True
        raw = handler.headers.get("Cookie") or ""
        for part in raw.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "jarvis_token" and value == SHARED:
                return True
        from urllib.parse import parse_qs, urlsplit
        query = parse_qs(urlsplit(str(getattr(handler, "path", "") or "")).query)
        return (query.get("token") or [""])[0] == SHARED


def pair(name="Pixel 9", method="qr", gate=None, peer=MESH, kind=None):
    """Run one whole pairing; returns (device_id, token, session answers)."""
    code, out = D.start({"address": "jarvis-pc.tail1234.ts.net", "port": 4719}, here=True,
                        armed=lambda: True)
    assert code == 200, out
    q = D.parse_qr(out["qr"])
    nonce = D._b64u(bytes(range(16)))
    k = q["secret"] if method == "qr" else D.code_key(D.normalise_code(out["code"]))
    ref = q["pair_id"] if method == "qr" else "-"
    t = D.transcript(method, ref, nonce, name)
    body = {"method": method, "phone_nonce": nonce, "name": name,
            "proof": D.claim_proof(k, t)}
    if method == "qr":
        body["pair_id"] = q["pair_id"]
    if kind is not None:
        body["kind"] = kind
    c, claimed = D.claim(body, peer=peer, gate=gate or Gate(), spawn=now_spawn)
    assert c == 202, (c, claimed)
    c, got = D.collect({"pair_id": claimed["pair_id"],
                        "proof": D.collect_proof(k, claimed["pair_id"], nonce)}, peer=peer)
    assert c == 200, (c, got)
    return got["device_id"], got["token"], (out, claimed, got)


# ==========================================================================
#   1. The key, and what is written
# ==========================================================================

def t_the_key_and_only_its_hash_is_written():
    fresh()
    with Clock():
        dev, token, (started, claimed, got) = pair()
    check("the key's shape is jdk1.<id>.<43 characters>",
          re.fullmatch(D.KEY_PATTERN, token) is not None and len(token) == 58, token[:9])
    check("the id is d + 8 lowercase hex and the key names it",
          re.fullmatch(r"d[0-9a-f]{8}", dev) is not None and token.split(".")[1] == dev)
    secret = token.split(".")[2]
    check("the secret part is 32 random bytes (43 base64url characters)",
          len(D._unb64u(secret)) == 32)
    text = D.registry_path().read_text(encoding="utf-8")
    check("the registry holds the key's SHA-256 ...",
          hashlib.sha256(token.encode()).hexdigest() in text)
    check("... and never the key or its secret part", token not in text and secret not in text)
    check("the registry lives in a devices/ subfolder of the settings folder",
          D.registry_path().parent.name == "devices"
          and D.registry_path().parent.parent == Path(fw.CONFIG_DIR))
    lines = json.dumps(AUDIT) + json.dumps(EVENTS)
    check("no audit line or event holds the key, the QR text, the secret or the code",
          all(x not in lines for x in (token, secret, started["qr"], started["code"],
                                        started["code"].replace("-", ""),
                                        started["qr"].split("/")[4])), lines[:300])
    check("the pairing was audited by id", ("devices.paired", {"id": dev}) in AUDIT)
    check("and a devices event, {} and nothing else, was sent", ("devices", {}) in EVENTS)
    row = json.loads(text)["devices"][0]
    check("the row has the design's fields",
          set(row) == {"id", "name", "kind", "token_sha256", "created", "last_seen",
                       "removed", "approval_key"} and row["approval_key"] is None
          and row["kind"] == "phone" and row["name"] == "Pixel 9", row)


def t_the_sums_match_the_design_vectors():
    k = bytes(range(16))
    nonce, pcn = D._b64u(bytes(range(16, 32))), D._b64u(bytes(range(32, 48)))
    t = D.transcript("qr", "00112233445566ff", nonce, "Pixel 9")
    check("qr proof", D.claim_proof(k, t) == "H0lGV2Jnwf0UFy1oAmBO4EZNtAWRnoyX8RjVNFIqq9c")
    check("qr pc_proof", D.pc_proof(k, t, pcn) == "HkPzmveXlM4XdYo_7TECbY7y3HF1Q4mIXmSxVXxDM80")
    check("qr word numbers", D.word_numbers(k, t, pcn) == [330, 679, 1036, 970])
    check("qr collect", D.collect_proof(k, "00112233445566ff", nonce)
          == "xqsJqE1r6hkgKSjlXeofy2K_C65PQiTjkZgEtpuTCEg")
    kc = D.code_key(D.normalise_code("K7QM-4TXD"))
    check("code K", kc.hex() == "e898e958c53b4f306488422d76cbdd30ba929057ac21bc70fb8ffbaeadff5c2e")
    t = D.transcript("code", "-", nonce, "Pixel 9")
    check("code proof", D.claim_proof(kc, t) == "5cbB9b5oknDpoMN3xu_fPdO5q_GvgR5BwN19a2eXxQ4")
    check("code pc_proof", D.pc_proof(kc, t, pcn) == "WM3nmfZziLG4yNxam4xdbLkbCmz34-67h9-Vig0ZdUo")
    check("code word numbers", D.word_numbers(kc, t, pcn) == [1164, 578, 141, 383])
    check("code collect", D.collect_proof(kc, "00112233445566ff", nonce)
          == "vGv4Z06RSHN36fZ3dWXisIq7S6ALIBm_EsRAgf7xeqE")
    check("the word list: 1,296 words, each first three letters unique",
          len(D.WORDS) == 1296 and len({w[:3] for w in D.WORDS}) == 1296)


# ==========================================================================
#   2. The check on every request
# ==========================================================================

def t_a_device_key_works_and_never_falls_back():
    fresh()
    with Clock():
        dev, token, _ = pair()
    orig = Original()
    ok = D.wrap_token_ok(orig)
    check("wrapping is idempotent", D.wrap_token_ok(ok) is ok)
    h = FakeHandler(token=token, peer=MESH)
    check("a device key works from the mesh", ok(h) is True and orig.calls == 0)
    check("the request knows its device", h._jarvis_device == dev)
    wrong = token[:-1] + ("A" if token[-1] != "A" else "B")
    h = FakeHandler(token=wrong, peer="127.0.0.1")
    check("a key with the right id but the wrong secret is refused, even from this PC",
          ok(h) is False and orig.calls == 0)
    h._send(401, {"error": "bad or missing X-Jarvis-Token"})
    check("... and its 401 says device_removed",
          h.sent[-1] == (401, {"error": "bad or missing X-Jarvis-Token", "key": "device_removed"}),
          h.sent)
    other = "jdk1.d00000000." + "x" * 43
    h = FakeHandler(token=other, peer=MESH)
    check("an unknown device is refused, never passed to the old check",
          ok(h) is False and orig.calls == 0)
    h = FakeHandler(token="jdk1.nonsense", peer=MESH)
    h._send(401, {"error": "x"})
    check("a malformed jdk1. key is refused, without claiming it was removed",
          ok(h) is False and orig.calls == 0)
    h = FakeHandler(token=token, peer=MESH)
    ok(h)
    D.remove({"id": dev}, you="pc")
    check("once removed, the same key is refused", ok(FakeHandler(token=token, peer=MESH)) is False)


def t_the_shared_key_and_retire():
    fresh()
    orig = Original()
    ok = D.wrap_token_ok(orig)
    check("the shared key works from the mesh before Retire",
          ok(FakeHandler(token=SHARED, peer=MESH)) is True)
    check("a wrong key is still the old check's no", ok(FakeHandler(token="nope", peer=MESH)) is False)
    h = FakeHandler(token=SHARED, peer=MESH)
    ok(h)
    check("... and that request is 'shared'", h._jarvis_device == "shared")
    code, out = D.shared({"retired": True}, you="pc", here=True)
    check("Retire from this PC: immediate", code == 200 and out["retired"] is True, out)
    check("... sends a devices event", ("devices", {}) in EVENTS)
    h = FakeHandler(token=SHARED, peer=MESH)
    check("after Retire the shared key is refused from the mesh", ok(h) is False)
    h._send(401, {"error": "bad or missing X-Jarvis-Token"})
    check("... with key: shared_retired", h.sent[-1][1].get("key") == "shared_retired", h.sent)
    check("... and from IPv6 Tailscale", ok(FakeHandler(token=SHARED, peer=MESH6)) is False)
    h = FakeHandler(token=SHARED, peer="127.0.0.1")
    check("... but still works from loopback", ok(h) is True and h._jarvis_device == "pc")
    check("... and from this PC's own mesh address",
          ok(FakeHandler(token=SHARED, peer=PC_MESH, local=PC_MESH)) is True)
    check("... and IPv6 loopback", ok(FakeHandler(token=SHARED, peer="::1", local="::1")) is True)
    h = FakeHandler(token="S" * 42, peer="127.0.0.1")
    check("a wrong key from this PC is still refused (the old check)", ok(h) is False)
    h._send(401, {"error": "x"})
    check("... with no key reason", "key" not in h.sent[-1][1])


def t_an_unreadable_registry_fails_closed_for_others_only():
    fresh()
    with Clock():
        dev, token, _ = pair()
    D.registry_path().write_text("{not json", encoding="utf-8")
    ok = D.wrap_token_ok(Original())
    check("a device key is refused", ok(FakeHandler(token=token, peer=MESH)) is False)
    check("the shared key is refused from another device",
          ok(FakeHandler(token=SHARED, peer=MESH)) is False)
    check("the shared key still works from this PC",
          ok(FakeHandler(token=SHARED, peer="127.0.0.1")) is True)
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    check("the device list says why pairing cannot work",
          v["pairing"]["available"] is False
          and v["pairing"]["why_not"] == D.DEVICES_WORDS["registry_unreadable"], v["pairing"])
    code, out = D.start({"address": "jarvis-pc.tail1234.ts.net"}, here=True, default_port=4719,
                        armed=lambda: True)
    check("start answers 503", code == 503, (code, out))
    check("Remove will not write over it", D.remove({"id": dev}, you="pc")[0] == 503)
    check("start fresh moves it aside and begins empty",
          "moved aside" in D.start_fresh() and D.load()[1] == ""
          and any(p.name.startswith("registry.json.broken-")
                  for p in D.registry_path().parent.iterdir()))
    check("afterwards the old device stays refused (every phone pairs again)",
          ok(FakeHandler(token=token, peer=MESH)) is False)


def t_last_seen_at_most_once_a_minute():
    fresh()
    with Clock() as c:
        dev, token, _ = pair()
        writes = []
        keep = D._write
        D._write = lambda doc: (writes.append(1), keep(doc))
        try:
            ok = D.wrap_token_ok(Original())
            for _ in range(5):
                ok(FakeHandler(token=token, peer=MESH))
                c.tick(5)
            check("five requests in 25 s write last_seen once", len(writes) == 1, writes)
            c.tick(60)
            ok(FakeHandler(token=token, peer=MESH))
            check("a minute later, once more", len(writes) == 2, writes)
            # 2026-10-05: a device holds a key of its own now, so the shared
            # key is no longer a way in from another device (the next test
            # covers that rule). Nothing is written for those requests, and
            # the shared key's own once-a-minute write is checked there.
            for _ in range(3):
                ok(FakeHandler(token=SHARED, peer=MESH))
            check("the shared key from another device: refused, and nothing written",
                  len(writes) == 2, writes)
        finally:
            D._write = keep
        doc = json.loads(D.registry_path().read_text(encoding="utf-8"))
        row = doc["devices"][0]
        check("last_seen is rounded to the minute", row["last_seen"] % 60 == 0, row)
        check("... and a refused shared key left the shared row alone",
              doc["shared"]["last_other_address"] is None
              and doc["shared"]["last_other_seen"] is None, doc["shared"])


def t_the_shared_key_is_a_first_pairing_only():
    """The old shared key brings the FIRST device in, and then stops.

    The owner decided per-device keys are the right shape ("more devices",
    docs/APPROVAL-GAP-DESIGN.md) and the QR pairing above gives every device
    one. What was left was the shared key, still accepted from any device on
    the mesh - so a device could still be brought in with a key that cannot be
    removed on its own. Since 2026-10-05 it is a bootstrap and nothing else:
    it works from another device only while NO device holds a key of its own.

    Removing the shared path outright was the other option and was NOT taken:
    what the owner has today is a PC with no device key at all (no
    devices/registry.json on it), so the shared key is the only way in that has
    ever worked there, and the QR path needs Windows Hello set up before its
    card can be approved at all ("no lock, no risky approval"). Narrowing it to
    the first pairing keeps today's behaviour for him, and the refusal only
    ever starts once a device key exists - which is itself the proof that the
    QR way works on that PC.
    """
    # 1. No device yet: the shared key still brings the first device in.
    fresh()
    with Clock():
        h = FakeHandler(token=SHARED, peer=MESH)
        check("with no device paired, the shared key works from the mesh",
              D.wrap_token_ok(Original())(h) is True)
        check("... and that request is 'shared'", h._jarvis_device == "shared")
        check("... and it is written down as the first pairing",
              ("devices.shared", {"state": "first-pairing"}) in AUDIT, AUDIT)

    # 2. A device of its own: the shared key stops, in its own words.
    with Clock():
        dev, token, _ = pair()
    AUDIT.clear()
    with Clock():
        h = FakeHandler(token=SHARED, peer=MESH)
        check("once a device has its own key, the shared key is refused from the mesh",
              D.wrap_token_ok(Original())(h) is False)
        h._send(401, {"error": "bad or missing X-Jarvis-Token"})
        check("... with key: shared_first_pair_only",
              h.sent[-1][1].get("key") == "shared_first_pair_only", h.sent)
        check("... and that is written down too",
              ("devices.shared", {"state": "refused-first-pairing-done"}) in AUDIT, AUDIT)
        check("... this PC itself is never cut off",
              D.wrap_token_ok(Original())(FakeHandler(token=SHARED, peer="127.0.0.1")) is True)
        check("... nor is the device that has its own key",
              D.wrap_token_ok(Original())(FakeHandler(token=token, peer=MESH)) is True)
        check("... and the sentence says what to do instead",
              "QR code" in D.KEY_WORDS["shared_first_pair_only"]
              and "Settings, Devices" in D.KEY_WORDS["shared_first_pair_only"],
              D.KEY_WORDS["shared_first_pair_only"])

    # 3. The Devices page says it, in its own words, and does not offer a
    #    button that could not work.
    v = D.devices_view(you="pc", here=True)
    check("the shared row reports first_pair_only",
          v["shared"]["first_pair_only"] is True and v["shared"]["retired"] is False, v["shared"])
    check("... and Bring it back is not offered", v["shared"]["can_bring_back_here"] is False)
    code, out = D.shared({"retired": False}, you="pc", here=True)
    check("Bring it back while a device has its own key: refused, no card raised",
          code == 409 and out.get("first_pair_only") is True
          and out.get("error") == D.DEVICES_WORDS["unretire_first_pair"], out)

    # 4. Removing the LAST PHONE retires the shared key (audit, 2027-01-01):
    #    otherwise the first-pairing window opened again and the phone just
    #    removed, which may still hold that key, walked back in.
    D.remove({"id": dev}, you="pc")
    with Clock():
        check("with the last phone removed, the shared key stays refused from the mesh",
              D.wrap_token_ok(Original())(FakeHandler(token=SHARED, peer=MESH)) is False)
        check("... this PC itself still gets in",
              D.wrap_token_ok(Original())(FakeHandler(token=SHARED)) is True)
        v = D.devices_view(you="pc", here=True)
        check("... the row says retired, and bringing it back is a card",
              v["shared"]["retired"] is True and v["shared"]["can_bring_back_here"] is True,
              v["shared"])


def t_which_removals_retire_the_shared_key():
    def retired():
        return D.load()[0]["shared"]["retired"]

    fresh()
    with Clock():
        one, _k, _ = pair("Phone one")
        two, _k, _ = pair("Phone two", peer="100.64.0.8")
        lap, _k, _ = pair("Laptop", peer="100.64.0.7", kind="laptop")
    D.remove({"id": one}, you="pc")
    check("not while another phone is paired", retired() is False)
    D.remove({"id": two}, you="pc")
    check("the last phone retires it, though a laptop is still paired",
          retired() is True and D.is_live(lap))
    fresh()
    with Clock():
        lap, _k, _ = pair("Laptop", peer="100.64.0.7", kind="laptop")
    D.remove({"id": lap}, you="pc")
    check("removing a laptop when no phone was ever paired leaves it as it was",
          retired() is False)
    fresh()
    with Clock():
        tab, _k, _ = pair("Tablet", kind="tablet")
    D.remove({"id": tab}, you="pc")
    check("a tablet counts as a phone", retired() is True)


def t_the_stream_guard():
    fresh()
    with Clock():
        dev, token, _ = pair()
    ok = D.wrap_token_ok(Original())
    h = FakeHandler(token=token, peer=MESH)
    raw = h.wfile
    ok(h)
    h.wfile.write(b"data: one\n\n")
    check("a write while paired goes through", raw.getvalue() == b"data: one\n\n")
    ok(h)
    check("the guard is not stacked twice on one handler", h.wfile._raw is raw)
    D.remove({"id": dev}, you="pc")
    try:
        h.wfile.write(b": keepalive\n\n")
        broke = False
    except BrokenPipeError:
        broke = True
    check("a write after Remove raises BrokenPipeError", broke)
    check("nothing more reached the stream", raw.getvalue() == b"data: one\n\n")
    check("flush and closed still pass through", h.wfile.closed is False and h.wfile.flush() is None)
    s = FakeHandler(token=SHARED, peer="127.0.0.1")
    ok(s)
    check("a shared-key request gets no guard", isinstance(s.wfile, io.BytesIO))


# ==========================================================================
#   3. The patch, on the stacked files
# ==========================================================================

def t_the_hunk_comes_before_every_token_ok():
    order = _stack.order()
    # Last but for patches whose context is ITS lines (apps-in-projects.patch
    # anchors on register_approval_key's risk line, 2026-09-29).
    after_it = order[order.index("devices.patch") + 1:] if "devices.patch" in order else None
    # inbox-tidy.patch goes last (2026-09-29): it leaves devices.patch's lines
    # alone (checked by the second condition), and apps-in-projects.patch's
    # hunks need the gate lists as they stand before it adds its own.
    # screen.patch goes after those two (2026-09-29): its startup block is
    # anchored on inbox-tidy.patch's own lines and it touches no gate list.
    # screen-picture.patch goes last of all (2026-09-29): its two gate hunks sit
    # on inbox-tidy.patch's own last lines and leave devices.patch's alone.
    # browser-engine.patch goes after those (2026-09-29): its gate hunks sit on
    # screen-picture.patch's own last lines and leave devices.patch's alone; its
    # startup block is anchored on screen.patch's own.
    check("devices.patch is in apply-patches.ps1's list, and only "
          "patches that leave its lines alone come after it",
          after_it is not None
          and set(after_it) <= {"apps-in-projects.patch", "inbox-tidy.patch", "screen.patch",
                                # attached-file.patch (2026-10-29) appends ONE
                                # hunk to jarvis_hud.py (the chat attach line) and
                                # leaves devices.patch's gate lines alone.
                                "attached-file.patch",
                                # jobs-routes.patch (2026-10-30, Long Fuse's way
                                # in and out) appends four hunks to jarvis_hud.py
                                # (the GET /api/jobs body, the _desktop_action
                                # branch, the POST route list and the initiative
                                # start-up block) and has no hunk in jarvis_gate.py
                                # at all, so it leaves devices.patch's gate lines
                                # alone.
                                "jobs-routes.patch",
                                # skill-install-note.patch (2026-11-02): ONE additive parameter and a
                                # tier check inside jarvis_skills.py's install() - the skills menu's
                                # card. It has no hunk in jarvis_hud.py, jarvis_gate.py or any
                                # table they write, so it rewrites nothing this patch wrote.
                                "skill-install-note.patch",
                                # gate-tool-actions-gap.patch (2026-11-01) is
                                # appended after this patch, immediately BEFORE
                                # unknown-risk-approvable.patch (whose guard needs
                                # it to stay the last gate writer): ONE hunk in
                                # jarvis_gate.py, four ADDED `_TOOL_ACTIONS` lines
                                # at the END of the table. It removes no line at
                                # all, so it rewrites nothing devices.patch wrote
                                # - and the later_rewriting() half below proves it.
                                "gate-tool-actions-gap.patch",
                                # phone-apps.patch (2026-11-02) adds three route
                                # branches to jarvis_hud.py and has no hunk in
                                # jarvis_gate.py at all.
                                "phone-apps.patch",
                                # bench.patch (2026-11-04, the self-benchmark) is appended after this
                                # patch, immediately before plugin-loader.patch: TWO hunks, both in
                                # jarvis_hud.py (the GET /api/bench routes and the POST /api/bench
                                # routes), anchored inside hardware.patch's own added blocks. It touches
                                # no gate list, no tier row, no _RISK row and no _TOOL_ACTIONS line, so it
                                # rewrites nothing this patch wrote.
                                "bench.patch",
             # history-purge.patch (2026-11-04, clearing old chats by date):
             # ONE added install block in jarvis_hud.py, right after
             # forget-range.patch's own block, and no hunk in jarvis_gate.py at
             # all - every rule is in the shipped jarvis_history_purge.py. It
             # rewrites nothing this patch wrote.
             "history-purge.patch",
             # packs-tamper-on-load.patch (2026-11-05, the pack manager's immutable
             # manifest) is appended last of the core patches, immediately before
             # plugin-loader.patch: ONE hunk, and it is in jarvis_skills.py - it
             # touches neither jarvis_gate.py nor jarvis_hud.py - so it rewrites
             # nothing this patch wrote.
             "packs-tamper-on-load.patch",
                 # activity-turn-guard.patch (2026-11-06) is the LAST core patch,
                 # immediately before plugin-loader.patch: SIX hunks, ALL in
                 # jarvis_hud.py and not one in jarvis_gate.py - so it rewrites no
                 # line this patch wrote. Its do_POST wrapper adds a new method and
                 # renames the old one; the rest is additive (a boot reset, stream
                 # heartbeats and two read-only /api/status keys).
             "activity-turn-guard.patch",
            # handsfree.patch (2026-11-04, hands-free mode) is appended after this
            # patch, immediately before plugin-loader.patch: THREE hunks, all in
            # jarvis_gate.py - two `_RISK` rows, one `_TOOL_ACTIONS` line, and two
            # `_NO_RULE_FROM_DENIAL` lines. Every one of them is ADDED after the
            # rows this patch wrote, and it rewrites none of its lines.
            "handsfree.patch",
                                # product-check.patch (2026-11-04, the product
                                # check's wiring) is appended after this patch,
                                # immediately before plugin-loader.patch. It
                                # adds one _TOOL_ACTIONS line and, at the end
                                # of jarvis_gate.py, its own action's _RISK row
                                # and a _NO_RULE_FROM_DENIAL union - nothing
                                # devices.patch wrote, so it rewrites nothing.
                                "product-check.patch",
                                "screen-picture.patch", "browser-engine.patch",
                                "form-review.patch", "web-search-switch.patch", "quiz.patch",
                                "decks.patch", "spending.patch", "retirement.patch",
                                "progress.patch", "tutorials.patch", "topics.patch", "referee.patch",
                                "tag-suggest.patch", "youtube.patch", "quiz-cloud.patch",
                                "secret-handoff.patch",
                                # reminder-actions.patch (2026-10-27) is
                                # appended after it, immediately before
                                # plugin-loader.patch: TWO hunks, both in
                                # jarvis_gate.py and both ADDED lines at the END
                                # of their tables (a `schedule_action` line in
                                # the "acts only on tier ask" set and one `_RISK`
                                # row). It removes no line at all, so it rewrites
                                # nothing devices.patch wrote - and the
                                # later_rewriting() half below proves it.
                                "reminder-actions.patch",
                                # unknown-risk-approvable.patch (2026-10-30,
                                # Gemini's Q2 ruling) is appended last of the
                                # code patches, immediately before
                                # plugin-loader.patch: five hunks, every one in
                                # jarvis_gate.py (eight rows at the TOP of
                                # `_RISK`, the UNCLASSIFIED_WARNING sentence at
                                # its end, risk_for's docstring, notice_for's
                                # body and check()'s tier read). None of them is
                                # a line devices.patch wrote or anchors on, and
                                # it removes no line at all, so it cannot rewrite
                                # the three card lines devices.patch adds.
                                "unknown-risk-approvable.patch",
# web-search-grant.patch (2026-11-01, the owner's "full approval to search
             # the web for this conversation"): three hunks, all in jarvis_gate.py -
             # two rows at the END of _RISK, the word "grant" in _SAFE_KEYS and
             # three audit writers after _audit. It adds lines and rewrites none of
             # this patch's, which the later_rewriting() half proves.
             "web-search-grant.patch",
                                # update-in-chat.patch (2026-10-26): ONE hunk in
                                # jarvis_gate.py that appends `desktop_update` to
                                # the END of _NO_RULE_FROM_DENIAL, after
                                # uncensored-optins.patch's own last entry. No
                                # tier row, no _RISK row, no _TOOL_ACTIONS line,
                                # and it rewrites nothing devices.patch wrote.
                                "update-in-chat.patch",
                                # gate-action-name.patch (2026-10-03) rewrites one line
                                # inside jarvis_gate.py's action_for_tool() and leaves
                                # devices.patch's register_approval_key lines alone.
                                "gate-action-name.patch",
                                # readpage.patch (2026-10-05) adds read_web_page to the
                                # SAME two gate lists devices.patch adds pair_device and
                                # unretire_shared_key to, so this shortlist alone could
                                # not say it is safe. What does: its two hunks are
                                # anchored on quiz-cloud.patch's own added lines - after
                                # devices.patch's - it rewrites nothing devices.patch
                                # wrote, and the name it adds sits in
                                # _NO_RULE_FROM_DENIAL beside its own risk row, not on
                                # devices.patch's register_approval_key lines. The
                                # later_rewriting() condition after this set is what
                                # really proves that half; this set is only the shortlist.
                                # gate-risk-rows.patch (2026-10-06) rewrites the
                                # stale duplicate rows of jarvis_gate.py's _RISK
                                # table, in the part of the table above
                                # devices.patch's register_approval_key risk line,
                                # and leaves that line alone.
                                "gate-risk-rows.patch",
                                # chatbot-limits.patch (2026-10-06) adds the two
                                # api-limit actions to the same jarvis_gate.py
                                # lists readpage.patch writes. It puts no _RISK
                                # row on devices.patch's register_approval_key
                                # line and does not change the line itself; the
                                # later_rewriting() condition below is what
                                # proves that half.
                                "chatbot-limits.patch",
                                # chatbot-limits-hud.patch (2026-10-06) is the
                                # install-block half of the same change: ONE
                                # block in jarvis_hud.py right after
                                # quiz-cloud.patch's own. It touches
                                # jarvis_gate.py not at all, so it adds no list
                                # entry and no risk row.
                                "chatbot-limits-hud.patch",
                                # accounts.patch (2026-10-06) adds the account
                                # addresses' two routes to jarvis_hud.py, in
                                # hunks anchored on web-search.patch's own added
                                # lines. It adds no gate list entry, no risk row
                                # and no _TOOL_ACTIONS line - it touches
                                # jarvis_gate.py not at all - so it cannot rewrite
                                # a line devices.patch wrote. The
                                # later_rewriting() half below is what proves it.
                                "accounts.patch",
                                "readpage.patch",
                                # screen-attach.patch (2026-10-07) is the
                                # install-block half of "look at this" handing
                                # back the cleaned picture: ONE block in
                                # jarvis_hud.py, right after tutorials.patch's
                                # own. Its single hunk is in jarvis_hud.py and it
                                # touches jarvis_gate.py not at all - no gate list
                                # entry, no risk row, no _TOOL_ACTIONS line - so
                                # it cannot rewrite a line devices.patch wrote.
                                # The later_rewriting() half below proves it.
                                "screen-attach.patch",
                                # prompt-coach.patch (2026-10-08) is the prompt coach's
                                # own wiring: one GET route and one POST block in
                                # jarvis_hud.py. It touches jarvis_gate.py not at all -
                                # no gate list entry, no risk row, no _TOOL_ACTIONS line -
                                # so it cannot rewrite a line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                "prompt-coach.patch",
                                # attention-settings.patch (2026-10-08) is the
                                # interruption budget's own route: ONE block in
                                # jarvis_hud.py, anchored on the attention
                                # routes already there (/api/attention/mute and
                                # /unmute). It touches jarvis_gate.py not at all
                                # - no gate list entry, no risk row, no
                                # _TOOL_ACTIONS line - so it cannot rewrite a
                                # line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                "attention-settings.patch",
                                # limits-settings.patch (2026-10-08) is the
                                # limits' own route: ONE block in jarvis_hud.py,
                                # right after the budget's. It touches
                                # jarvis_gate.py not at all - no gate list entry,
                                # no risk row, no _TOOL_ACTIONS line - so it
                                # cannot rewrite a line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                "limits-settings.patch",
                                # limits-read.patch (2026-10-08) adds the limits'
                                # READ route to the HUD's read-only set. It
                                # touches jarvis_gate.py not at all - no gate
                                # list entry, no risk row, no _TOOL_ACTIONS line -
                                # so it cannot rewrite a line devices.patch wrote.
                                # The later_rewriting() half below proves it.
                                "limits-read.patch",
                                # tasks.patch (2026-10-08) is the job list's own
                                # wiring: one GET route and one POST block in
                                # jarvis_hud.py, anchored on task-control.patch's
                                # added lines. It touches jarvis_gate.py not at
                                # all - no gate list entry, no risk row, no
                                # _TOOL_ACTIONS line - so it cannot rewrite a line
                                # devices.patch wrote. The later_rewriting() half
                                # below proves it.
                                "tasks.patch",
                                # retrieve-count.patch (2026-10-08) is the
                                # count-only retrieval trace the phone reads:
                                # two hunks in jarvis_hud.py - `_retrieve_counts()`
                                # beside retrieve() and the handler's own `count=1`
                                # branch. It touches jarvis_gate.py not at all - no
                                # gate list entry, no risk row, no _TOOL_ACTIONS
                                # line - so it cannot rewrite a line devices.patch
                                # wrote. The later_rewriting() half below proves it.
                                "retrieve-count.patch",
                                # handoff-mode.patch (2026-10-08) is how long
                                # "Solve it here" stays on offer: two hunks in
                                # jarvis_gate.py, both at the END of the two lists
                                # this patch's rows live in, and none in
                                # jarvis_hud.py at all - so it cannot rewrite a
                                # line devices.patch wrote. The later_rewriting()
                                # half below proves it.
                                "handoff-mode.patch",
                                # handoff-front.patch (2026-10-09) is what a
                                # captcha does about the browser window it is
                                # blocking: the same two hunks in jarvis_gate.py,
                                # both at the END of the same two lists, and none
                                # in jarvis_hud.py - so it cannot rewrite a line
                                # devices.patch wrote either. The
                                # later_rewriting() half below proves it.
                                "handoff-front.patch",
                                # docker.patch (2026-10-09) is the route half of
                                # the first Docker integration: ONE install block in
                                # jarvis_hud.py - `jarvis_docker.install(Handler, ...)`
                                # - between chatbot-limits-hud.patch's block and
                                # tutorials.patch's. It touches jarvis_gate.py not at
                                # all - no gate list entry, no risk row, no
                                # _TOOL_ACTIONS line - so it cannot rewrite a line
                                # devices.patch wrote. The later_rewriting() half
                                # below proves it.
                                "docker.patch",
                                # plugin-loader.patch (2026-10-10, this branch) is
                                # appended last and has exactly ONE hunk, in
                                # jarvis_hud.py: fifteen ADDED lines at the end of the
                                # install chain. It removes no line and does not touch
                                # jarvis_gate.py at all, so it cannot rewrite a line
                                # devices.patch wrote - and the later_rewriting() half
                                # below proves it.
                                "plugin-loader.patch",
                                # app-control.patch (2026-10-19, the owner's phone
                                # accessibility option) is appended after this patch and
                                # touches jarvis_gate.py not at all: TWO ADDED route
                                # blocks in jarvis_hud.py, on big-coder.patch's own last
                                # lines and the /api/memory/decide route, so it rewrites
                                # nothing this patch wrote.
                                "app-control.patch",
                                # setup.patch (2026-10-20, the owner's setup
                                # questionnaire) is appended after app-control.patch and
                                # before plugin-loader.patch: ONE ADDED install block in
                                # jarvis_hud.py, on presets.patch's last printed lines. No
                                # gate list entry, no tier row, no _RISK row, no
                                # _TOOL_ACTIONS line, and no line this patch wrote.
                                "setup.patch",
                                # card-prefs.patch (2026-10-10, "cards read short")
                                # sits after gate-touches.patch and before
                                # picture-card.patch (so, before
                                # plugin-loader.patch too) and has exactly ONE
                                # hunk, in jarvis_hud.py: fifteen ADDED lines, an
                                # install block straight after animal.patch's
                                # own. It removes no line and does
                                # not touch jarvis_gate.py at all - no gate list
                                # entry, no risk row, no _TOOL_ACTIONS line - so
                                # it cannot rewrite a line devices.patch wrote, and
                                # the later_rewriting() half below proves it.
                                "card-prefs.patch",
                                # gate-raise-rows.patch (2026-10-09; rescued onto
                                # main 2026-10-13) gives the two raise actions
                                # their rows in the same two gate lists, at
                                # quiz-cloud.patch's own `quiz_cloud_grade` rows -
                                # hundreds of lines after the three rows
                                # devices.patch wrote, and it names none of them.
                                # It sits before gate-touches.patch, not at the
                                # end: see its entry in apply-patches.ps1. The
                                # later_rewriting() half below proves it.
                                "gate-raise-rows.patch",
                                # gate-touches.patch (2026-10-11) is appended last and
                                # has exactly TWO hunks, both in jarvis_gate.py: under
                                # `_PROTECTED`/`_PROTECTED_RE` and at check()'s own
                                # `hit = _touches_protected(prompt, detail)` call. It
                                # removes no line, adds no gate list entry and no
                                # _TOOL_ACTIONS line, and has no jarvis_hud.py hunk at
                                # all - so it cannot rewrite a line devices.patch wrote.
                                # (Since 2026-10-20 it DOES name
                                # `register_approval_key` once more, in its own
                                # `_REPLACES_ACTIONS` table for the blind-approval
                                # guards - a new table, on lines devices.patch never
                                # wrote, which is why the later_rewriting() half below
                                # now asks about devices.patch's OWN two lines rather
                                # than the bare name.)
                                "gate-touches.patch",
                                # picture-card.patch (2026-10-10) is "which card
                                # draws the pictures": ONE hunk in jarvis_hud.py,
                                # an install block on the OWNER's own lines just
                                # before the main socket is built - immediately
                                # before plugin-loader.patch (which must stay last
                                # of all) and after devices.patch. It cannot go
                                # inside the chain of install blocks that ends at
                                # `# Before the main socket`: it was first written
                                # between progress.patch and topics.patch, anchored
                                # on progress.patch's block with topics.patch's own
                                # banner as its trailing context, and topics.patch
                                # runs after it (see _stack.py's RATCHET). It
                                # touches jarvis_gate.py not at all - no gate list
                                # entry, no risk row, no _TOOL_ACTIONS line - so it
                                # cannot rewrite a line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                # uncensored-optins.patch (2026-10-11) is appended in front of
                                # plugin-loader.patch: TWO hunks in jarvis_gate.py, both ADDED lines at
                                # the END of the "acts only on tier ask" set and the _RISK table, plus ONE
                                # install block at the end of jarvis_hud.py's chain. It removes no line,
                                # adds no _TOOL_ACTIONS line and does not touch register_approval_key, so
                                # it cannot rewrite a line devices.patch wrote.
                                "uncensored-optins.patch",
                                # work.patch (2026-10-10) is the work setups: exactly
                                # TWO hunks, both in jarvis_hud.py - one GET route in
                                # the read-only set and one POST block, each anchored on
                                # a route that predates it. It removes no line, adds no
                                # gate list entry, no risk row and no _TOOL_ACTIONS line,
                                # and touches jarvis_gate.py not at all - so it cannot
                                # rewrite a line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                "work.patch",
                                "picture-card.patch",
                                # pictures.patch (2026-10-11) is appended last and
                                # has exactly ONE hunk, in jarvis_hud.py: an
                                # install block at the end of the install chain.
                                # It removes no line and does not touch
                                # jarvis_gate.py at all - no gate list entry, no
                                # risk row, no _TOOL_ACTIONS line - so it cannot
                                # rewrite a line devices.patch wrote. The
                                # later_rewriting() half below proves it.
                                "pictures.patch",
                                # big-coder.patch (2026-10-11) is appended after it,
                                # before plugin-loader.patch: two ADDED route blocks in
                                # jarvis_hud.py, no gate list, no tier row, no _RISK row.
                                "big-coder.patch",
                                # model-lanes.patch (2026-10-13, "Start the local model")
                                # is appended after that, still before plugin-loader.patch:
                                # ONE ADDED install block at the end of the install chain,
                                # and no gate list, no tier row and no _RISK row - it adds
                                # no action to the gate at all - so it cannot rewrite a
                                # line devices.patch wrote either.
                                "model-lanes.patch",
                                # initiative-payload.patch (2026-10-15) is the phone
                                # half of the /api/initiative payload fix: ONE hunk in
                                # jarvis_hud.py, on the route's own
                                # `return self._send(200, {"available": bool(_ENGINE),
                                # "items": items})` line, which it replaces with the same
                                # body plus a `checks` count. It removes and adds that ONE
                                # line and nothing else in the file, and it touches
                                # jarvis_gate.py not at all - no gate list entry, no risk
                                # row, no _TOOL_ACTIONS line, and in particular none of the
                                # three actions devices.patch registers (pair_device,
                                # unretire_shared_key, register_approval_key) - so it
                                # cannot rewrite a line devices.patch wrote. Its context is
                                # the /api/initiative route block, which no other patch in
                                # this list writes: memory-pane.patch edits the path-LIST
                                # line above it and stops there, and every other match for
                                # "/api/initiative" in backend/*.patch is a CONTEXT line of
                                # that same list. The later_rewriting() half below proves
                                # the other half of that.
                                  "initiative-payload.patch",
                                  # hud-origin-module.patch + hud-exclusive-bind.patch (SECPRIV audit
                                  # 2026-10-18) are appended immediately before plugin-loader.patch and
                                  # touch ONLY jarvis_hud.py: the two request-edge decisions delegate to
                                  # the tracked jarvis_owner_check module, and the main listener takes the
                                  # port exclusively. No gate list entry, no tier row, no _RISK row, no
                                  # _TOOL_ACTIONS line, and no line this patch writes - so neither can
                                  # rewrite my lines. Ordering is safe: they are the last two before the
                                  # loader and change nothing another patch's hunks anchor on.
                                "hud-origin-module.patch",
                                "hud-exclusive-bind.patch",
                                  # hud-request-gate.patch (SECPRIV audit 2026-10-18 N3) is appended
                                  # after hud-exclusive-bind.patch, immediately before plugin-loader.patch,
                                  # and touches ONLY jarvis_hud.py at the server seam: header/request
                                  # deadlines, 32 bounded request slots, and the token rate bucket. No gate
                                  # list entry, no tier row, no _RISK row, no _TOOL_ACTIONS line, and no
                                  # line this patch writes - ordering safe, it rewrites nothing.
"hud-request-gate.patch",
                                # presets.patch (2026-10-18) is appended after it and before
                                # plugin-loader.patch: the active-lane helper, the four chat call sites
                                # and the install block that wires POST /api/work/apply. No gate list,
                                # no tier row, no _RISK row, no line this patch writes.
                                "presets.patch",
                                # private-chat.patch (2026-10-25) is appended after setup.patch and
                                # immediately before plugin-loader.patch: it touches ONLY jarvis_hud.py,
                                # and none of the lines devices.patch wrote - no gate list entry, no tier
                                # row, no _RISK row and no _TOOL_ACTIONS line. It rewrites the chat turn's
                                # write sites (the finally's chat-log condition, the feedback/speed/
                                # audit/sources guards), none of which is a devices line; the
                                # later_rewriting() half below proves the other half.
                                "private-chat.patch",
                                # cloud-escalate.patch (2026-10-27) is appended after it and
                                # before plugin-loader.patch: three hunks, all in
                                # jarvis_hud.py (the HUD page's `cloud_yes` counts only while
                                # this PC's own escalation file says on, the cloud reply's
                                # reader is told when a turn was escalated with no click, and
                                # `_lane_names()` asks jarvis_presets.cloud_lanes() instead of
                                # reading litellm-proxy.yaml). It touches jarvis_gate.py not at
                                # all - no gate list entry, no tier row, no _RISK row, no
                                # _TOOL_ACTIONS line, and no line devices.patch wrote.
                                "cloud-escalate.patch",
                                # f01-manual-lane-gate.patch (2026-10-27, F-01) is the last code
                                # patch, immediately before plugin-loader.patch: five hunks,
                                # all in jarvis_hud.py - the chat turn's lane-picking block and
                                # `_manual_decision`, so a lane the owner picks by hand runs
                                # the router's gates. It touches jarvis_gate.py not at all -
                                # no gate list entry, no tier row, no _RISK row, no
                                # _TOOL_ACTIONS line, and no line devices.patch wrote. The
                                # later_rewriting() half below proves the other half.
                                "f01-manual-lane-gate.patch",
                                # learning-extract-reason.patch (2026-10-28, DEF-017) is appended after
                                # it, immediately before plugin-loader.patch: ONE file, jarvis_extract.py
                                # (its `_local_llm` block), so it touches no gate list, no tier row, no
                                # _RISK row, no _TOOL_ACTIONS line and rewrites nothing this patch wrote.
                                "learning-extract-reason.patch",
                                # cloud-honesty.patch (2026-10-28, AI-safety
                                # audit H1/M1) is one of the patches ADDED after it,
                                # immediately before cloud-escalate.patch: three
                                # hunks, every one in jarvis_hud.py (the route
                                # header's crisis flag, the crisis-turn rebound to
                                # this PC's model, and the cloud relay's postscript
                                # lines). It has no hunk in jarvis_gate.py or
                                # jarvis_devices.py, so it rewrites nothing this
                                # patch wrote, and the later_rewriting() half below
                                # proves it.
                                "model-recommendations.patch",
                                "cloud-honesty.patch",
# github-tools.patch (2026-11-03): ONE hunk in jarvis_gate.py, after
# everything these patches wrote, so it rewrites none of their lines.
                                "github-tools.patch",
                                # skill-scan-wiring.patch (2026-11-09, F5): five
                                # hunks, ALL in jarvis_skills.py, and no hunk in
                                # jarvis_gate.py or jarvis_hud.py, so it rewrites
                                # nothing devices.patch wrote.
                                # local-model-guard.patch (2026-11-18): ONE hunk in jarvis_hud.py -
                                # the `use_tools` line in do_POST, rewritten so a local turn whose saved
                                # model cannot run on this lane is answered LOCALLY, by the model the lane
                                # is configured for (jarvis_router's own fallback). It touches
                                # jarvis_gate.py not at all, so it rewrites nothing this patch wrote, and
                                # it sits immediately before plugin-loader.patch, the last entry of all.
                                "local-model-guard.patch",
                                # router-strikes.patch (2026-11-20, ruling 6.1's HUD half): SEVEN
                                # hunks, all in jarvis_hud.py - the relay's local-failure recorder, the
                                # clear on a successful local turn, and `conversation=` on the router
                                # call. No gate list entry, no tier row, no _RISK row, no _TOOL_ACTIONS
                                # line, and no hunk in jarvis_gate.py, so it rewrites nothing this patch
                                # wrote; it sits immediately before plugin-loader.patch, the last entry.
                                "router-strikes.patch",
                                # crisis-route.patch (2026-11-20, ruling 5.2): ONE hunk in jarvis_hud.py -
                                # the crisis turn's route header gains `crisis: true` and, where a cloud
                                # lane was in play or the taint gate held the turn, `cloud_refused:
                                # "crisis"`. No gate is weakened, no gate list entry, tier row, _RISK
                                # row or _TOOL_ACTIONS line changes, and it has no jarvis_gate.py hunk, so
                                # it rewrites nothing this patch wrote; it sits immediately before
                                # plugin-loader.patch, the last entry.
                                "crisis-route.patch",
                                "skill-scan-wiring.patch",
                                # skill-header-nesting.patch (2026-12-15): six hunks, ALL in
                                # jarvis_skills.py (the SKILL.md header reader) - no hunk in this
                                # file's target, so it rewrites nothing this patch wrote.
                                "skill-header-nesting.patch",
                     # schedule-upcoming.patch (2026-11-30, PR-S2): ONE hunk
                     # in jarvis_hud.py (the GET /api/schedule/upcoming route)
                     # and no hunk in jarvis_gate.py or jarvis_devices.py, so it
                     # leaves devices.patch's lines alone.
                     "schedule-upcoming.patch"}
          and not _stack.later_rewriting("devices.patch", DEVICES_TIER_LINE)
          and not _stack.later_rewriting("devices.patch", DEVICES_RISK_LINE), order[-3:])
    text, log = _stack.stand_in("jarvis_hud.py")
    check("the stacked jarvis_hud.py builds", text is not None, "\n".join(log[-3:]))
    if text is None:
        return
    check("devices.patch's hunk applied to real context (nothing materialised)",
          not any(l.startswith("devices.patch") for l in log), log)
    lines = text.splitlines()
    swap = [i for i, l in enumerate(lines) if "jarvis_devices.wrap_token_ok(_token_ok)" in l]
    handed = [i for i, l in enumerate(lines) if "token_ok=_token_ok" in l]
    check("exactly one place replaces _token_ok", len(swap) == 1, swap)
    check("... and it comes before every token_ok=_token_ok in the file",
          swap and handed and swap[0] < min(handed), (swap, handed[:3]))
    owner = [i for i, l in enumerate(lines) if "import jarvis_owner_check" in l]
    refuse = [i for i, l in enumerate(lines) if l.strip() == "_refuse_every_interface(bind)"]
    check("... after _refuse_every_interface(bind) and before owner-check's block",
          refuse and owner and refuse[-1] < swap[0] < owner[0], (refuse, swap, owner))
    check("it writes the module global, so the route code's own _token_ok(self) sees it",
          'globals()["_token_ok"] = jarvis_devices.wrap_token_ok(_token_ok)' in text)
    block = "\n".join(lines[swap[0] - 2:swap[0] + 6])
    check("a failure there leaves the old check in place and says so",
          "except Exception as exc:" in block and "only the shared key works" in block, block)


def t_the_patch_applies_and_reverses():
    git = shutil.which("git")
    if not git:
        return skip("git is not installed")
    order = _stack.order()
    for target in ("jarvis_hud.py", "jarvis_gate.py"):
        at = order.index("devices.patch")
        before, log = _stack.stand_in(target, order[:at])
        after, log2 = _stack.stand_in(target, order[:at + 1])
        check(f"{target}: the stack builds with and without it",
              before is not None and after is not None)
        if before is None or after is None:
            continue
        d = Path(tempfile.mkdtemp(prefix="jarvis-devices-patch-", dir=_TMP))
        (d / target).write_text(before, encoding="utf-8", newline="\n")
        hunks = "".join(h for h, _ in _stack.hunks(
            (HERE / "devices.patch").read_text(encoding="utf-8"), target))
        (d / "p.patch").write_text(f"--- a/{target}\n+++ b/{target}\n{hunks}",
                                   encoding="utf-8", newline="\n")
        r = subprocess.run([git, "apply", "p.patch"], cwd=d, capture_output=True, text=True)
        check(f"{target}: devices.patch applies to the stack before it", r.returncode == 0,
              r.stderr)
        r = subprocess.run([git, "apply", "-R", "p.patch"], cwd=d, capture_output=True,
                           text=True)
        check(f"{target}: ... and reverses cleanly",
              r.returncode == 0 and (d / target).read_text(encoding="utf-8") == before,
              r.stderr)


def t_the_gate_tables():
    text, log = _stack.stand_in("jarvis_gate.py")
    lines = text.splitlines()
    a = next(i for i, l in enumerate(lines) if l.startswith("_NO_RULE_FROM_DENIAL = frozenset("))
    b = next(i for i in range(a, len(lines)) if lines[i] == "})")
    listed = "\n".join(lines[a:b])
    for action in (D.ACTION, D.UNRETIRE_ACTION):
        check(f"{action}: a no is not a standing rule (_NO_RULE_FROM_DENIAL)",
              f'"{action}",' in listed)
        m = re.search(rf'^    "{action}":\s*(\(.*\)),\s*$', text, re.M)
        check(f"{action}: a _RISK line, local and reversible",
              m is not None and eval(m.group(1))[:2] == ("yes", "local"), m and m.group(1))
        check(f"{action}: approved on this PC only, always with Windows Hello",
              action in OC.PC_ONLY_ACTIONS)
    import jarvis_card_words as W
    check("the card title is the design's", W.title_for(D.ACTION) == D.CARD_TITLE,
          W.title_for(D.ACTION))
    check("the Bring back card has plain words", "old shared key" in W.title_for(D.UNRETIRE_ACTION))
    import jarvis_asks_first as AF
    ids = [x for _, rows in AF.GROUPS for x in rows]
    for action in (D.ACTION, D.UNRETIRE_ACTION):
        check(f"{action} is on the What asks first page, never loosened, must ask",
              action in ids and action in AF.HARD_LIMITS and action in AF.MUST_ASK
              and action not in AF.SWITCHABLE)
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("both ship as \"ask\" in jarvis-framework.toml",
          re.search(r'^pair_device\s*=\s*"ask"', toml, re.M) is not None
          and re.search(r'^unretire_shared_key\s*=\s*"ask"', toml, re.M) is not None)


def t_a_pairing_card_is_approved_on_the_pc_only_with_windows_hello():
    row = {"id": "r1", "action": D.ACTION, "risk": {"classified": True, "reach": "local",
                                                   "reversible": "yes"}, "raised": None}
    said = []
    OC.set_verifier(lambda m, t: (said.append(m), OC.CONFIRMED)[1])
    try:
        out = OC.approve_check({"id": "r1"}, peer=MESH, local="100.64.1.1",
                               pending=lambda: [row], own=())
        check("from a phone with no key of its own: refused", out and out[0] == 403
              and out[1]["owner_check"] == "no_approval_key", out)
        out = OC.approve_check({"id": "r1"}, peer="127.0.0.1", pending=lambda: [row], own=())
        check("from this PC: Windows Hello asked, although the card is not 'risky'",
              out is None and len(said) == 1, (out, said))
        OC.set_verifier(lambda m, t: OC.UNAVAILABLE)
        out = OC.approve_check({"id": "r1"}, peer="127.0.0.1", pending=lambda: [row], own=())
        check("no Windows Hello: refused with the owner's words", out and out[0] == 403
              and out[1]["error"] == OC.NOT_SET_UP, out)
    finally:
        OC.set_verifier(None)
        OC.take_stamp("r1", D.ACTION)


# ==========================================================================
#   4. Pairing
# ==========================================================================

def _start(**kw):
    return D.start({"address": "jarvis-pc.tail1234.ts.net", "port": 4719}, here=True,
                   armed=lambda: True, **kw)


def _claim_body(out, name="Pixel 9", method="qr", nonce=None, good=True):
    q = D.parse_qr(out["qr"])
    nonce = nonce or D._b64u(bytes(range(16)))
    k = q["secret"] if method == "qr" else D.code_key(D.normalise_code(out["code"]))
    t = D.transcript(method, q["pair_id"] if method == "qr" else "-", nonce, name)
    proof = D.claim_proof(k, t) if good else D.claim_proof(b"wrong" * 4, t)
    body = {"method": method, "phone_nonce": nonce, "name": name, "proof": proof}
    if method == "qr":
        body["pair_id"] = q["pair_id"]
    return body, k, nonce


def t_start_is_pc_only_and_checks_the_address():
    fresh()
    code, out = D.start({"address": "jarvis-pc.tail1234.ts.net"}, here=False, armed=lambda: True)
    check("start from another device: 403 pc_only",
          code == 403 and out == {"ok": False, "pc_only": True, "error": D.PC_ONLY}, out)
    sys.path.insert(0, str(REPO / "tools"))
    import gen_own_network_cases as ON
    check("the off-network sentence is the phone's own (gen_own_network_cases.PHONE_MESSAGE)",
          D.ADDRESS_OFF_NETWORK == ON.PHONE_MESSAGE)
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" / "client"
          / "data" / "PhoneAddress.kt").read_text(encoding="utf-8")
    joined = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', kt[kt.index("const val MESSAGE"):
                                                          kt.index("fun problem")]))
    check("the on-network sentence is PhoneAddress.MESSAGE, word for word",
          joined.replace("\\'", "'") == D.ADDRESS_NOT_A_NAME, joined)
    for address, want in (("jarvis-pc.tail1234.ts.net", "jarvis-pc.tail1234.ts.net"),
                          ("JARVIS-PC.tail1234.TS.NET.", "jarvis-pc.tail1234.ts.net"),
                          ("my-pc.nord", "my-pc.nord"),
                          ("192.168.1.20", None), ("100.101.2.3", None),
                          ("jarvis-pc.local", None), ("abc.ngrok-free.app", None),
                          ("ts.net", None), ("desktop.ts.net.evil.com", None),
                          ("me@x.ts.net", None), ("http://x.ts.net", None), ("", None)):
        check(f"address {address!r} -> {want!r}", D.phone_host(address) == want)
    code, out = D.start({"address": "192.168.1.20"}, here=True, armed=lambda: True)
    check("a home address: 400 address, the phone's own sentence",
          code == 400 and out["reason"] == "address"
          and out["error"] == D.ADDRESS_NOT_A_NAME.replace("{address}", "192.168.1.20"), out)
    code, out = D.start({"address": "evil.com"}, here=True, armed=lambda: True)
    check("an internet name: the off-network sentence",
          out["error"] == D.ADDRESS_OFF_NETWORK.replace("{address}", "evil.com"), out)
    code, out = D.start({"address": "x.ts.net", "port": 0}, here=True, armed=lambda: True)
    check("a bad port: 400", code == 400, out)
    code, out = D.start({"address": "x.ts.net", "port": True}, here=True, armed=lambda: True)
    check("a port that is true, not a number: 400", code == 400, out)
    code, out = D.start({"address": "x.ts.net", "port": 4719}, here=True, armed=lambda: False)
    check("no approval check on this PC: 503 with the sentence",
          code == 503 and out["error"] == D.DEVICES_WORDS["no_owner_check"], out)
    fw.action_tier = lambda a: "auto"
    code, out = D.start({"address": "x.ts.net", "port": 4719}, here=True, armed=lambda: True)
    check("pair_device not 'ask': 503", code == 503 and "ask" in out["error"], out)


def t_the_start_answer_and_the_session_view():
    fresh()
    with Clock():
        code, out = _start()
        check("200 with the design's fields",
              code == 200 and set(out) == {"ok", "pair_id", "qr", "code", "expires_in",
                                           "tries_left"}
              and out["expires_in"] == 600 and out["tries_left"] == 3, out)
        q = D.parse_qr(out["qr"])
        check("the QR text round-trips through the strict parser",
              q["host"] == "jarvis-pc.tail1234.ts.net" and q["port"] == 4719
              and q["pair_id"] == out["pair_id"] and len(q["secret"]) == 16
              and q["expires"] == 1_790_000_600, q)
        check("the code is shown XXXX-XXXX in Crockford's alphabet",
              re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}", out["code"]),
              out["code"])
        code, view = D.session_view(here=True)
        text = json.dumps(view)
        check("the session view: waiting_for_phone, 10 minutes, 3 tries",
              view["state"] == "waiting_for_phone" and view["expires_in"] == 600
              and view["tries_left"] == 3 and view["words"] is None
              and view["message"] == D.SESSION_WORDS["waiting_for_phone"], view)
        check("... and never the QR text, the secret or the code",
              out["qr"] not in text and out["qr"].split("/")[4] not in text
              and out["code"] not in text and out["code"].replace("-", "") not in text)
        check("the session view is PC only", D.session_view(here=False)[0] == 403)
        check("cancel is PC only", D.cancel(here=False)[0] == 403)


def t_claim_is_mesh_only():
    fresh()
    _code, out = _start()
    body, _k, _n = _claim_body(out)
    for peer, where in ((HOME, "not_mesh"), ("8.8.8.8", "not_mesh"), ("127.0.0.1", "this_pc"),
                        ("::1", "this_pc")):
        code, ans = D.claim(body, peer=peer, gate=Gate(), spawn=now_spawn)
        check(f"claim from {peer}: 403 not_mesh",
              code == 403 and ans["reason"] == "not_mesh"
              and ans["error"] == D.PHONE_WORDS[where], ans)
    code, ans = D.claim(body, peer=PC_MESH, local=PC_MESH, gate=Gate(), spawn=now_spawn)
    check("claim from this PC's own Tailscale address: refused as this PC",
          code == 403 and ans["error"] == D.PHONE_WORDS["this_pc"], ans)
    code, ans = D.collect({"pair_id": out["pair_id"], "proof": "x"}, peer=HOME)
    check("collect from the home network: 403 not_mesh", code == 403
          and ans["reason"] == "not_mesh", ans)
    check("none of those counted as a try", D.session_view(here=True)[1]["tries_left"] == 3)
    code, ans = D.claim(body, peer=MESH6, gate=Gate(), spawn=now_spawn)
    check("claim from Tailscale IPv6 is let in", code == 202, ans)


def t_three_wrong_tries_burn_it():
    fresh()
    _code, out = _start()
    gate = Gate()
    bad, _k, _n = _claim_body(out, good=False)
    code, ans = D.claim(bad, peer=MESH, gate=gate, spawn=now_spawn)
    check("a wrong proof: 403 wrong_proof, 2 tries left",
          code == 403 and ans["reason"] == "wrong_proof" and ans["tries_left"] == 2
          and ans["error"] == "That code is not right. 2 tries left.", ans)
    code, ans = D.collect({"pair_id": out["pair_id"], "proof": "nope"}, peer="100.100.1.1")
    check("a collect before any claim counts too", code == 403 and ans["tries_left"] == 1, ans)
    code, ans = D.claim(dict(bad, method="code", pair_id=None), peer=MESH, gate=gate,
                        spawn=now_spawn)
    check("a wrong typed code counts too, and the third burns it",
          code == 403 and ans["tries_left"] == 0, ans)
    good, _k, _n = _claim_body(out)
    code, ans = D.claim(good, peer=MESH, gate=gate, spawn=now_spawn)
    check("a 4th, RIGHT claim is refused: 410 gone, burnt",
          code == 410 and ans["reason"] == "gone" and ans["state"] == "burnt", ans)
    check("no card was ever raised", gate.cards == [])
    _c, view = D.session_view(here=True)
    check("the PC sees where the wrong tries came from",
          view["state"] == "burnt" and view["wrong_tries_from"] == [MESH, "100.100.1.1"]
          and view["message"] == D.SESSION_WORDS["burnt"], view)


def t_a_second_claim_counts_and_can_withdraw_the_card():
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)
    held = []
    code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=held.append)
    check("the first good claim: 202", code == 202, ans)
    code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
    check("a second claim says another device used the code",
          code == 403 and ans.get("claimed") is True and ans["tries_left"] == 2
          and ans["error"] == D.PHONE_WORDS["claimed"], ans)
    for i in range(2):
        code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
    check("claiming again counts as wrong, and three burn it",
          code == 403 and ans["tries_left"] == 0, ans)
    held[0]()      # the card is approved only now
    check("the waiting card, approved late, made no key",
          D.session_view(here=True)[1]["state"] == "burnt" and not D.registry_path().exists())


def t_the_ten_minutes():
    fresh()
    with Clock() as c:
        _code, out = _start()
        c.tick(599)
        check("at 9:59 it is still waiting", D.session_view(here=True)[1]["state"]
              == "waiting_for_phone")
        c.tick(1)
        good, _k, _n = _claim_body(out)
        code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
        check("at 10:00 a right claim is 410, expired",
              code == 410 and ans["state"] == "expired", ans)
        # approved but never collected
        _code, out = _start()
        good, k, nonce = _claim_body(out)
        D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
        check("approved", D.session_view(here=True)[1]["state"] == "approved")
        c.tick(601)
        code, ans = D.collect({"pair_id": out["pair_id"],
                               "proof": D.collect_proof(k, out["pair_id"], nonce)}, peer=MESH)
        check("collected after the 10 minutes: 410 expired, no key",
              code == 410 and ans["state"] == "expired" and not D.registry_path().exists(), ans)


def t_a_good_claim_raises_one_card():
    fresh()
    _code, out = _start()
    good, k, nonce = _claim_body(out, name="Émilie's phone")
    gate = Gate(verdict=TIMEOUT)
    held = []
    code, ans = D.claim(good, peer=MESH, gate=gate, spawn=held.append)
    check("202 with the design's fields",
          code == 202 and set(ans) == {"state", "pair_id", "pc_nonce", "pc_proof", "words",
                                       "expires_in"}, ans)
    t = D.transcript("qr", out["pair_id"], nonce, "Émilie's phone")
    check("pc_proof is the PC's proof over the same transcript",
          ans["pc_proof"] == D.pc_proof(k, t, ans["pc_nonce"]))
    check("the words are the four the phone works out itself",
          ans["words"] == D.words_for(D.word_numbers(k, t, ans["pc_nonce"])))
    held[0]()
    check("exactly one card, pair_device", [c[0] for c in gate.cards] == [D.ACTION], gate.cards)
    action, detail, prompt = gate.cards[0]
    check("its text names the phone and shows the four words",
          "\"Émilie's phone\" is asking for its own key" in detail["text"]
          and " · ".join(ans["words"]) in detail["text"] and prompt == detail["text"],
          detail["text"])
    check("and says to deny it if nobody pressed Pair a phone",
          "deny this" in detail["text"] and detail["leaves_this_pc"] is False)
    check("timed out: no key, the state says so",
          D.session_view(here=True)[1]["state"] == "timed_out" and not D.registry_path().exists())
    code, ans = D.collect({"pair_id": out["pair_id"],
                           "proof": D.collect_proof(k, out["pair_id"], nonce)}, peer=MESH)
    check("collect: 410 timed_out", code == 410 and ans["state"] == "timed_out", ans)


def t_denied_refused_cancelled_make_no_key():
    for verdict, state in ((DENY, "denied"), (Verdict(True, "auto", "approved"), "refused"),
                           (Verdict(False, "ask", "refused", "no queue"), "refused")):
        fresh()
        _code, out = _start()
        good, k, nonce = _claim_body(out)
        D.claim(good, peer=MESH, gate=Gate(verdict), spawn=now_spawn)
        code, ans = D.collect({"pair_id": out["pair_id"],
                               "proof": D.collect_proof(k, out["pair_id"], nonce)}, peer=MESH)
        view = D.session_view(here=True)[1]
        check(f"gate says {verdict.outcome!r} at tier {verdict.tier!r}: {state}, no key",
              view["state"] == state and not D.registry_path().exists(), view)
        if state == "denied":
            check("collect after a no: 403 denied",
                  code == 403 and ans["state"] == "denied"
                  and ans["error"] == D.PHONE_WORDS["denied"], ans)
        else:
            check("collect after a refusal: 410 refused", code == 410
                  and ans["state"] == "refused", ans)
    fresh()
    fw.action_tier = lambda a: "auto"
    _code, out = D.start({"address": "x.ts.net", "port": 1}, here=True, armed=lambda: True)
    check("with the tier set looser, pairing cannot even start", _code == 503)
    # tier changed after start: the card is refused before it is raised
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)
    gate = Gate()
    fw.action_tier = lambda a: "notify"
    D.claim(good, peer=MESH, gate=gate, spawn=now_spawn)
    check("tier changed to notify meanwhile: refused, no card raised",
          gate.cards == [] and D.session_view(here=True)[1]["state"] == "refused")
    # cancelled while the card waits
    fresh()
    _code, out = _start()
    good, k, nonce = _claim_body(out)
    gate = Gate(verdict=lambda: (D.cancel(here=True), APPROVE)[1])
    D.claim(good, peer=MESH, gate=gate, spawn=now_spawn)
    view = D.session_view(here=True)[1]
    check("cancelled while the card waited: approving it made no key",
          view["state"] == "cancelled" and not D.registry_path().exists(), view)
    code, ans = D.collect({"pair_id": out["pair_id"],
                           "proof": D.collect_proof(k, out["pair_id"], nonce)}, peer=MESH)
    check("collect: 410 cancelled", code == 410 and ans["state"] == "cancelled", ans)
    # a gate that fails
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)

    def broken(*a):
        raise RuntimeError("queue")
    D.claim(good, peer=MESH, gate=broken, spawn=now_spawn)
    check("a gate that fails: refused, no key",
          D.session_view(here=True)[1]["state"] == "refused" and not D.registry_path().exists())
    # the card thread cannot start
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)

    def no_thread(fn):
        raise RuntimeError("no threads")
    code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=no_thread)
    check("no card could be raised: 503 card, and the code still works",
          code == 503 and ans["reason"] == "card"
          and D.session_view(here=True)[1]["state"] == "waiting_for_phone", ans)
    code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
    check("... tried again: 202", code == 202, ans)


def t_approved_collect_gives_the_key_once():
    fresh()
    with Clock():
        _code, out = _start()
        good, k, nonce = _claim_body(out, method="code")
        held = []
        code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=held.append)
        check("the typed code claims too (202)", code == 202, ans)
        proof = D.collect_proof(k, out["pair_id"], nonce)
        code, ans = D.collect({"pair_id": out["pair_id"], "proof": proof}, peer=MESH)
        check("while the card waits: 202 waiting_for_card",
              code == 202 and ans["state"] == "waiting_for_card", ans)
        view = D.session_view(here=True)[1]
        check("the PC shows the name and the words while it waits",
              view["state"] == "waiting_for_card" and view["device_name"] == "Pixel 9"
              and len(view["words"]) == 4 and " · ".join(view["words"]) in view["message"],
              view)
        check("no key exists before the card is approved", not D.registry_path().exists())
        held[0]()
        code, ans = D.collect({"pair_id": out["pair_id"], "proof": "wrong"}, peer=MESH)
        check("a wrong collect proof counts", code == 403 and ans["tries_left"] == 2, ans)
        code, ans = D.collect({"pair_id": out["pair_id"], "proof": proof}, peer=MESH)
        check("approved: 200 with the device id and the key",
              code == 200 and set(ans) == {"state", "device_id", "token"}
              and ans["state"] == "approved" and ans["token"].startswith(f"jdk1.{ans['device_id']}."),
              ans)
        code, again = D.collect({"pair_id": out["pair_id"], "proof": proof}, peer=MESH)
        check("a second collect: 410 used", code == 410 and again["state"] == "used", again)
        check("the session says the phone is connected",
              D.session_view(here=True)[1]["message"] == "Pixel 9 is connected.")
        good2, _k, _n = _claim_body(out, method="code")
        code, ans2 = D.claim(good2, peer=MESH, gate=Gate(), spawn=now_spawn)
        check("claiming a used session: 410 used", code == 410 and ans2["state"] == "used", ans2)
        check("the new key works", D.wrap_token_ok(Original())(
            FakeHandler(token=ans["token"], peer=MESH)))


def t_a_new_start_withdraws_the_old_card():
    fresh()
    _code, out = _start()
    good, k, nonce = _claim_body(out)
    held = []
    D.claim(good, peer=MESH, gate=Gate(), spawn=held.append)
    code, out2 = _start()
    check("a new start: the old session is cancelled",
          code == 200 and out2["pair_id"] != out["pair_id"]
          and D.session_view(here=True)[1]["state"] == "waiting_for_phone")
    held[0]()
    check("the old card, approved afterwards, made no key and did not touch the new one",
          not D.registry_path().exists()
          and D.session_view(here=True)[1]["state"] == "waiting_for_phone")
    code, ans = D.collect({"pair_id": out["pair_id"],
                           "proof": D.collect_proof(k, out["pair_id"], nonce)}, peer=MESH)
    check("the old phone hears 410 cancelled", code == 410 and ans["state"] == "cancelled", ans)
    code, ans = D.claim(good, peer=MESH, gate=Gate(), spawn=now_spawn)
    check("the old QR claim: 410 cancelled", code == 410 and ans["state"] == "cancelled", ans)
    check("cancel says what it was", D.cancel(here=True) == (200, {"ok": True,
                                                                   "was": "waiting_for_phone"}))
    check("... and nothing was going on afterwards: was = cancelled",
          D.cancel(here=True)[1]["was"] == "cancelled")


def t_bad_requests():
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)
    for label, body, reason in (
            ("not an object", ["x"], "bad_request"),
            ("no method", dict(good, method=None), "bad_request"),
            ("a short nonce", dict(good, phone_nonce="abc"), "bad_request"),
            ("a padded nonce", dict(good, phone_nonce=good["phone_nonce"] + "=="), "bad_request"),
            ("a name with a line break", dict(good, name="Pixel\n9"), "name"),
            ("a name with a right-to-left override", dict(good, name="Pixel‮9"), "name"),
            ("a 41-character name", dict(good, name="x" * 41), "name"),
            ("an empty name", dict(good, name=""), "name")):
        code, ans = D.claim(body, peer=MESH, gate=Gate(), spawn=now_spawn)
        check(f"claim with {label}: 400 {reason}", code == 400 and ans["reason"] == reason, ans)
    check("none of those counted", D.session_view(here=True)[1]["tries_left"] == 3)
    code, ans = D.claim(dict(good, pair_id="ffffffffffffffff"), peer=MESH, gate=Gate(),
                        spawn=now_spawn)
    check("another pair_id: 410 gone, none", code == 410 and ans["state"] == "none", ans)
    D._reset_for_tests()
    code, ans = D.claim(dict(good, method="code"), peer=MESH, gate=Gate(), spawn=now_spawn)
    check("no session at all: 410 none", code == 410 and ans["state"] == "none", ans)
    check("the session view with none: {state: none}", D.session_view(here=True)
          == (200, {"state": "none"}))


# ==========================================================================
#   5. The device list, Remove, Retire, Bring back
# ==========================================================================

def t_the_device_list():
    fresh()
    with Clock():
        dev, token, _ = pair()
        dev2, _t2, _ = pair(name="Tablet")
    v = D.devices_view(you=dev, here=False, armed=lambda: True)
    text = json.dumps(v)
    check("never a key, never a hash", token not in text and "sha256" not in text
          and hashlib.sha256(token.encode()).hexdigest() not in text)
    check("This PC first, not removable", v["devices"][0]["id"] == "pc"
          and v["devices"][0]["removable"] is False)
    mine = next(r for r in v["devices"] if r["id"] == dev)
    check("the caller's own row says this_device", mine["this_device"] is True
          and mine["approval_key"] is False and mine["removable"] is True, mine)
    check("you = the device id", v["you"] == dev)
    check("a device with no label yet shows the name it sent at pairing",
          mine["name"] == "Pixel 9" and mine["label"] is None and mine["shown"] == "Pixel 9",
          mine)
    check("the PC's own row shows This PC, and has no label",
          v["devices"][0]["shown"] == "This PC" and v["devices"][0]["label"] is None,
          v["devices"][0])
    check("the shared key's row, and Bring back only here",
          v["shared"]["retired"] is False and v["shared"]["can_bring_back_here"] is False)
    check("pairing available", v["pairing"] == {"available": True, "why_not": None}, v["pairing"])
    D.remove({"id": dev2}, you=dev)
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    check("a removed device is not listed", [r["id"] for r in v["devices"]] == ["pc", dev])
    check("the PC's own row says this_device for the PC", v["devices"][0]["this_device"] is True)


def t_labelling_a_device():
    """The owner's own name for a device (docs/MULTI-DEVICE-DESIGN.md, the
    first slice): a label beside the key, shown in both apps, changeable any
    time, gone with the key. Never a card: it grants and revokes nothing."""
    fresh()
    with Clock():
        dev, token, _ = pair()
        other, other_token, _ = pair(name="Tablet")
    keep_gate, keep_spawn = D._gate, D._spawn
    raised = []
    D._gate = lambda *a, **k: raised.append(a)
    D._spawn = now_spawn
    try:
        code, out = D.label({"id": dev, "label": "Garden phone"}, you="pc")
    finally:
        D._gate, D._spawn = keep_gate, keep_spawn
    check("labelling: 200, and it says the name to show",
          code == 200 and out == {"ok": True, "id": dev, "label": "Garden phone",
                                  "name": "Pixel 9", "shown": "Garden phone",
                                  "was_this_device": False}, out)
    check("no approval card was raised for it", raised == [], raised)
    check("the registry row holds the label beside the key's hash",
          json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"][0]["label"]
          == "Garden phone")
    check("the audit line is the id and whether it was cleared - never the label",
          ("devices.labelled", {"id": dev, "cleared": False}) in AUDIT
          and not any("Garden phone" in json.dumps(d) for _e, d in AUDIT), AUDIT)
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    mine = next(r for r in v["devices"] if r["id"] == dev)
    check("the list shows the label, and still carries the phone's own name",
          mine["label"] == "Garden phone" and mine["name"] == "Pixel 9"
          and mine["shown"] == "Garden phone", mine)
    check("another device keeps its own name (one label changes one device)",
          next(r for r in v["devices"] if r["id"] == other)["shown"] == "Tablet", v["devices"])

    # A phone may name the devices on its own list: it holds a key the owner
    # paired on this PC, and it can never approve a new device.
    code, out = D.label({"id": other, "label": "Spare"}, you=dev)
    check("a paired device may label another device", code == 200 and out["shown"] == "Spare", out)
    code, out = D.label({"id": dev, "label": "Pocket"}, you=dev)
    check("... and itself", code == 200 and out["was_this_device"] is True, out)

    # Empty clears it, and the device goes back to the name it gave itself.
    code, out = D.label({"id": dev, "label": ""}, you="pc")
    check("an empty label clears it and the phone's own name comes back",
          code == 200 and out["label"] is None and out["shown"] == "Pixel 9", out)
    code, out = D.label({"id": dev, "label": "   "}, you="pc")
    check("whitespace-only is the same as empty", code == 200 and out["label"] is None, out)
    check("clearing is written down as a clear",
          ("devices.labelled", {"id": dev, "cleared": True}) in AUDIT, AUDIT)

    check("row_shown prefers the label, then the name the phone sent",
          D.row_shown({"id": "d1", "name": "Pixel 9", "label": "Garden phone"}) == "Garden phone"
          and D.row_shown({"id": "d1", "name": "Pixel 9", "label": None}) == "Pixel 9"
          and D.row_shown({"id": "d1", "name": "Pixel 9"}) == "Pixel 9"
          and D.row_shown({"id": "d1"}) == "d1"
          and D.row_shown({"id": "d1", "name": "Pixel 9", "label": "  "}) == "Pixel 9")

    for body, code, reason in (
            ({"id": "pc", "label": "Jarvis"}, 400, "not_labelable"),
            ({"id": dev}, 400, "bad_request"),
            ({"id": dev, "label": 3}, 400, "bad_request"),
            ({"id": dev, "label": "Two", "also": 1}, 400, "bad_request"),
            ({"label": "Two"}, 400, "bad_request"),
            ([dev], 400, "bad_request"),
            ({"id": "d00000000", "label": "Nowhere"}, 404, "no_such_device"),
            ({"id": "shared", "label": "Nowhere"}, 404, "no_such_device"),
            # Refused, never cleaned: a label is never silently reworded, and
            # the same rule as a paired name (letters and digits of any
            # script, space, and - _ . ' ( ) ), because a label is shown on
            # the device list in BOTH apps and inside a pair_device card.
            ({"id": dev, "label": "A" * 41}, 400, "bad_label"),
            ({"id": dev, "label": "Phone\nsecond line"}, 400, "bad_label"),
            ({"id": dev, "label": "Phone\u202egnihs"}, 400, "bad_label"),
            ({"id": dev, "label": "Phone | Fake card"}, 400, "bad_label"),
            ({"id": dev, "label": "<b>Phone</b>"}, 400, "bad_label")):
        got = D.label(body, you="pc")
        check(f"label {body!r}: {code} {reason}", got[0] == code
              and got[1].get("reason") == reason, got)
    check("a 40-character label is allowed (the same limit as a name)",
          D.label({"id": dev, "label": "A" * 40}, you="pc")[0] == 200)
    check("a label with spaces, apostrophes and brackets is allowed",
          D.label({"id": dev, "label": "Sam's (old) phone"}, you="pc")[0] == 200)

    D.label({"id": dev, "label": "Garden phone"}, you="pc")
    code, out = D.remove({"id": dev}, you="pc")
    check("Remove answers with the label the owner was looking at",
          code == 200 and out["name"] == "Garden phone", out)
    row = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"][0]
    check("... and takes the label with the key (nothing left to pair under)",
          row["label"] is None and row["token_sha256"] == "" and row["removed"]
          and row["name"] == "Pixel 9", row)
    check("removing an already-removed device is still 404",
          D.remove({"id": dev}, you="pc")[0] == 404)
    check("a removed device's label cannot be set either",
          D.label({"id": dev, "label": "Back"}, you="pc")[0] == 404)
    check("the device's own key no longer works after Remove",
          D.wrap_token_ok(lambda h: False)(FakeHandler(token=token, peer=MESH)) is False)
    check("... while the other device's key is untouched",
          D.label({"id": other, "label": "Spare"}, you="pc")[0] == 200
          and D.wrap_token_ok(lambda h: False)(FakeHandler(token=other_token, peer=MESH)) is True)


def t_an_older_registry_has_no_label_and_still_reads():
    """A registry written before labels existed has no `label` key on any
    row. That must read as "no label" - never as a broken registry, which
    would refuse every device key and lock every phone out."""
    fresh()
    with Clock():
        dev, token, _ = pair()
    p = D.registry_path()
    doc = json.loads(p.read_text(encoding="utf-8"))
    check("a device row is written WITHOUT a label - no label means no label",
          "label" not in doc["devices"][0], doc["devices"][0])
    doc["devices"][0].pop("label", None)          # exactly the pre-2026-10-09 shape
    p.write_text(json.dumps(doc), encoding="utf-8")
    D._reset_for_tests()
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    mine = next(r for r in v["devices"] if r["id"] == dev)
    check("an old row reads as no label, and still names the device",
          mine["label"] is None and mine["shown"] == "Pixel 9", mine)
    check("... and the phone's key still works",
          D.wrap_token_ok(lambda h: False)(FakeHandler(token=token, peer=MESH)) is True)
    check("the same row can be labelled now",
          D.label({"id": dev, "label": "Garden phone"}, you="pc")[0] == 200)
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["devices"][0]["label"] = "Phone\nsecond line"
    p.write_text(json.dumps(doc), encoding="utf-8")
    D._reset_for_tests()
    _doc, why = D.load()
    check("a hand-edited label that breaks the rule is refused by the same rule",
          why != "", why)
    check("... and that fails closed for other devices, never for this PC",
          D.wrap_token_ok(lambda h: False)(FakeHandler(token=token, peer=MESH)) is False)


def t_remove():
    fresh()
    with Clock():
        dev, token, _ = pair()
    for body, code, reason in (({"id": "pc"}, 400, "not_removable"),
                               ({"id": [dev]}, 400, "bad_request"),
                               ([dev], 400, "bad_request"),
                               ({"id": dev, "also": 1}, 400, "bad_request"),
                               ({"ids": [dev]}, 400, "bad_request"),
                               ({"id": "d00000000"}, 404, "no_such_device"),
                               ({"id": "shared"}, 404, "no_such_device")):
        got = D.remove(body, you="pc")
        check(f"remove {body!r}: {code} {reason}", got[0] == code
              and got[1].get("reason") == reason, got)
    EVENTS.clear()
    code, out = D.remove({"id": dev}, you=dev)
    check("remove one device: 200, and it says it was the caller",
          code == 200 and out == {"ok": True, "id": dev, "name": "Pixel 9",
                                  "was_this_device": True}, out)
    check("audit line devices.removed, the id only", ("devices.removed", {"id": dev}) in AUDIT)
    check("a devices event, {}", EVENTS == [("devices", {})], EVENTS)
    row = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"][0]
    check("the row stays, its hash emptied", row["token_sha256"] == "" and row["removed"])
    check("a row written before labels existed still shows the phone's own name",
          D.devices_view(you="pc", here=True, armed=lambda: True)["devices"][0]["shown"]
          == "This PC")
    check("removing it again: 404", D.remove({"id": dev}, you="pc")[0] == 404)


def t_retire_cannot_cut_off_the_asker():
    fresh()
    code, out = D.shared({"retired": True}, you="shared", here=False)
    check("Retire asked with the shared key from another device: 409 uses_it_yourself",
          code == 409 and out["reason"] == "uses_it_yourself"
          and out["error"] == D.DEVICES_WORDS["uses_it_yourself"], out)
    with Clock():
        dev, _t, _ = pair()
    code, out = D.shared({"retired": True}, you=dev, here=False)
    check("from a phone with its own key: immediate", code == 200 and out["retired"] is True, out)
    for body in ({"retired": "yes"}, {"retired": True, "x": 1}, [], {}):
        check(f"shared {body!r}: 400", D.shared(body, you="pc", here=True)[0] == 400)


def t_bring_back():
    fresh()
    D.shared({"retired": True}, you="pc", here=True)
    code, out = D.shared({"retired": False}, you="shared", here=False, gate=Gate(),
                         spawn=now_spawn)
    check("Bring back from another device: 403 pc_only", code == 403 and out["pc_only"], out)
    keep = D._lockdown_on
    D._lockdown_on = lambda: True
    try:
        code, out = D.shared({"retired": False}, you="pc", here=True, gate=Gate(),
                             spawn=now_spawn)
        check("under Lockdown: 409", code == 409 and out["lockdown"] is True, out)
    finally:
        D._lockdown_on = keep
    gate = Gate(DENY)
    code, out = D.shared({"retired": False}, you="pc", here=True, gate=gate, spawn=now_spawn)
    check("from this PC: 202 waiting, one unretire_shared_key card",
          code == 202 and out["waiting"] is True
          and [c[0] for c in gate.cards] == [D.UNRETIRE_ACTION], (out, gate.cards))
    check("denied: still retired", D.load()[0]["shared"]["retired"] is True)
    held = []
    D.shared({"retired": False}, you="pc", here=True, gate=Gate(), spawn=held.append)
    code, out = D.shared({"retired": False}, you="pc", here=True, gate=Gate(), spawn=now_spawn)
    check("a second press while the card waits: 202, no second card", code == 202
          and len(held) == 1)
    D.shared({"retired": True}, you="pc", here=True)
    held[0]()
    check("retired again while the card waited: approving it changed nothing",
          D.load()[0]["shared"]["retired"] is True)
    D.shared({"retired": False}, you="pc", here=True, gate=Gate(), spawn=now_spawn)
    check("approved: the old shared key works for other devices again",
          D.load()[0]["shared"]["retired"] is False
          and D.wrap_token_ok(Original())(FakeHandler(token=SHARED, peer=MESH)) is True)
    fw.action_tier = lambda a: "auto"
    D.shared({"retired": True}, you="pc", here=True)
    code, out = D.shared({"retired": False}, you="pc", here=True, gate=Gate(), spawn=now_spawn)
    check("unretire_shared_key not 'ask': refused, stays retired",
          code == 503 and D.load()[0]["shared"]["retired"] is True, out)


# Cut off a lost phone (2026-12-26): one press, one chat sentence.

def t_cut_off():
    fresh()
    with Clock():
        phone, phone_key, _ = pair("Test phone")
        laptop, laptop_key, _ = pair("Test laptop", peer="100.64.0.7", kind="laptop")
    ok = D.wrap_token_ok(Original())
    phone_stream = FakeHandler(path="/api/events", token=phone_key, peer=MESH)
    check("before: the phone's key works", ok(phone_stream) is True)
    D.install(FakeHandlerClass(), origin_ok=lambda h: True, token_ok=Original(),
              read_body=lambda h: h.body)
    check("from another device: refused, pc_only",
          D.cut_off({}, here=False)[0] == 403 and D.is_live(phone))
    check("a body with anything in it: 400", D.cut_off({"id": phone}, here=True)[0] == 400)
    EVENTS.clear()
    code, out = D.cut_off({}, here=True)
    check("cut off: 200, names the phone", code == 200 and out["removed"] == ["Test phone"], out)
    check("the phone's key is refused", ok(FakeHandler(token=phone_key, peer=MESH)) is False)
    check("its open stream can no longer write", _cannot_write(phone_stream))
    check("the laptop keeps its own key",
          ok(FakeHandler(token=laptop_key, peer="100.64.0.7")) is True and D.is_live(laptop))
    check("the old shared key is retired for other devices",
          D.load()[0]["shared"]["retired"] is True
          and ok(FakeHandler(token=SHARED, peer=MESH)) is False)
    check("... and still works on this PC", ok(FakeHandler(token=SHARED)) is True)
    check("audit and event", ("devices.cut_off", {"devices": [phone]}) in AUDIT
          and ("devices", {}) in EVENTS, (AUDIT, EVENTS))
    with Clock():
        again, again_key, _ = pair("Test phone")
    check("the phone pairs again with the QR code, with a new key",
          again != phone and ok(FakeHandler(token=again_key, peer=MESH)) is True
          and ok(FakeHandler(token=phone_key, peer=MESH)) is False)


def t_cut_off_words_match_the_desktop():
    js = (REPO / "jarvis-desktop" / "src" / "devices-words.js").read_text(encoding="utf-8")
    body = js[js.index("export function cutOffQuestion"):]
    body = body[body.index("return `"):body.index("\n}\n")]
    said = "".join(re.findall(r'[`"]((?:[^`"\\])*)[`"]', body)).replace("${who}", "{who}")
    check("the desktop asks in the PC's own words",
          said == D.DEVICES_WORDS["cut_off_question"], said)


def t_cut_off_a_phone_on_the_old_shared_key():
    fresh()
    D._ARMED = True
    ok = D.wrap_token_ok(Original())
    stream = FakeHandler(path="/api/events", token=SHARED, peer=MESH)
    check("before: a phone typed in with the shared key gets in", ok(stream) is True)
    check("its open connection is allowed", D.connection_allowed(stream) is True)
    code, out = D.cut_off({}, here=True)
    check("no paired phone: 200, and says the shared key is off",
          code == 200 and out["removed"] == []
          and out["said"].startswith(D.DEVICES_WORDS["cut_off_no_phone"]), out)
    check("it is refused now", ok(FakeHandler(token=SHARED, peer=MESH)) is False)
    check("and its open connection is cut", _cannot_write(stream)
          and D.connection_allowed(stream) is False)
    pc = FakeHandler(token=SHARED)
    check("this PC's connection is never watched",
          ok(pc) is True and D.connection_allowed(pc) is True)


def t_cut_off_needs_the_running_server():
    fresh()
    D._ARMED = False
    code, out = D.cut_off({}, here=True)
    check("per-device keys not running: 503, nothing claimed",
          code == 503 and out["error"] == D.DEVICES_WORDS["cut_off_not_running"], out)


def t_cut_off_in_chat():
    fresh()
    D._ARMED = True
    import jarvis_quick as Q
    with Clock():
        phone, phone_key, _ = pair("Test phone")
    said = Q.answer("cut off my phone").reply
    check("the first sentence only asks", D.is_live(phone) and "Test phone" in said
          and "yes, cut off my phone" in said, said)
    said = Q.answer("yes, cut off my phone", peer=MESH, local="100.64.0.1").reply
    check("from the phone: nothing happens", D.is_live(phone) and said == Q.CUT_OFF_ON_PC, said)
    said = Q.answer("yes, cut off my phone", client_surface="phone").reply
    check("from the phone's Live loopback: nothing happens",
          D.is_live(phone) and said == Q.CUT_OFF_ON_PC, said)
    said = Q.answer("yes, cut off my phone", peer="127.0.0.1", local="127.0.0.1").reply
    check("on the PC: cut off", not D.is_live(phone) and "Test phone" in said
          and D.load()[0]["shared"]["retired"] is True, said)
    for text in ("cut off my phone bill", "yes cut off my phone bill",
                 "cut off my sister's phone", "disconnect my phone from wifi"):
        got = Q.match(text)
        check(f"not ours: {text!r}", got is None or not got.name.startswith("phone_cut_off"), got)


def FakeHandlerClass():
    class H(FakeHandler):
        pass
    return H


def _cannot_write(handler) -> bool:
    try:
        handler.wfile.write(b"data: x\n\n")
    except BrokenPipeError:
        return True
    return False


# ==========================================================================
#   6. The routes, through a handler
# ==========================================================================

def t_the_routes():
    fresh()
    D._ARMED = False

    class H(FakeHandler):
        pass

    orig = Original()
    banner = D.install(H, origin_ok=lambda h: True, token_ok=orig,
                       read_body=lambda h: h.body)
    check("the banner line says pairing is on", "pairing by QR code on" in banner, banner)
    check("capabilities.pairing = {version: 1, signed_approvals: true}",
          D.capability() == {"version": 1, "signed_approvals": True})
    h = H("/api/other", token=SHARED)
    h.do_GET()
    check("another route goes to the original", h.sent == [("original GET", "/api/other")])
    h = H("/api/devices", token="bad")
    h.do_GET()
    check("GET /api/devices needs a key", h.sent and h.sent[-1][0] == 401, h.sent)
    h = H("/api/devices", token=SHARED, peer="127.0.0.1")
    h.do_GET()
    check("GET /api/devices from this PC: you = pc", h.sent[-1][0] == 200
          and h.sent[-1][1]["you"] == "pc", h.sent)
    h = H("/api/pair/start", token=SHARED, peer=MESH,
          body={"address": "jarvis-pc.tail1234.ts.net"})
    h.do_POST()
    check("POST /api/pair/start from a phone: 403 pc_only",
          h.sent[-1][0] == 403 and h.sent[-1][1]["pc_only"] is True, h.sent)
    keep = D._owner_check_armed
    D._owner_check_armed = lambda: True
    try:
        h = H("/api/pair/start", token=SHARED, peer="127.0.0.1",
              body={"address": "jarvis-pc.tail1234.ts.net"})
        h.do_POST()
        code, out = h.sent[-1]
        check("from this PC: 200, the port defaults to the server's own",
              code == 200 and D.parse_qr(out["qr"])["port"] == 4719, h.sent)
        good, k, nonce = _claim_body(out)
        h = H("/api/pair/claim", peer=MESH, body=good)       # no key at all
        keep_spawn, keep_gate = D._spawn, D._gate
        D._spawn, D._gate = now_spawn, Gate()
        try:
            h.do_POST()
        finally:
            D._spawn, D._gate = keep_spawn, keep_gate
        check("POST /api/pair/claim takes no key: 202", h.sent[-1][0] == 202, h.sent)
        h = H("/api/pair/collect", peer=MESH,
              body={"pair_id": out["pair_id"],
                    "proof": D.collect_proof(k, out["pair_id"], nonce)})
        h.do_POST()
        code, got = h.sent[-1]
        check("POST /api/pair/collect: 200 with the key", code == 200 and "token" in got, h.sent)
        token = got["token"]
        h = H("/api/devices/label", token=token, peer=MESH,
              body={"id": got["device_id"], "label": "Garden phone"})
        h.do_POST()
        check("POST /api/devices/label with a device's own key: 200",
              h.sent[-1][0] == 200 and h.sent[-1][1]["shown"] == "Garden phone", h.sent)
        h = H("/api/devices", token=token, peer=MESH)
        h.do_GET()
        check("... and GET /api/devices shows it",
              next(r for r in h.sent[-1][1]["devices"]
                   if r["id"] == got["device_id"])["shown"] == "Garden phone", h.sent)
        before = orig.calls
        h = H("/api/devices/remove", token=token, peer=MESH, body={"id": got["device_id"]})
        h.do_POST()
        check("a phone removing itself still gets its own answer",
              h.sent[-1][0] == 200 and h.sent[-1][1]["was_this_device"] is True, h.sent)
        h.wfile.write(b"{}")
        check("... its answer can still be written to the stream (the guard lets it out)",
              h._jarvis_guard_device is None)
        h2 = H("/api/devices", token=token, peer=MESH)
        h2.do_GET()
        check("afterwards its key is refused, and the 401 says device_removed",
              h2.sent[-1] == (401, {"error": "bad or missing X-Jarvis-Token",
                                    "key": "device_removed"}), h2.sent)
        check("the owner's check was never asked about a device key", orig.calls == before,
              (before, orig.calls))
        h = H("/api/pair/session", token=SHARED, peer="127.0.0.1")
        h.do_GET()
        check("GET /api/pair/session: done, named", h.sent[-1][1]["state"] == "done", h.sent)
    finally:
        D._owner_check_armed = keep
        D._ARMED = False
    try:
        import jarvis_events as E
    except ImportError:
        sys.path.append(str(HERE / "rebuilt"))
        import jarvis_events as E
    check("not installed: /api/version says pairing is false",
          E._capability_probe()["pairing"] is False)
    D._ARMED = True
    try:
        check("installed: {version: 1, signed_approvals: true}",
              E._capability_probe()["pairing"] == {"version": 1, "signed_approvals": True})
    finally:
        D._ARMED = False


# ==========================================================================
#   6b. The web app over Meshnet / Tailscale (the PWA slice, 2026-10-23)
# ==========================================================================
# Bites 2, 3 and 4 of the PWA blueprint, adapted to what is really here. The
# blueprint's premise (one paired phone in devices/owner-phone.json) is wrong:
# the registry has held many independent devices since docs/PAIRING-DESIGN.md,
# so Bite 3 is a test of what exists, not new code. What WAS missing is the
# browser's way in: EventSource cannot send a header, and a device key was
# accepted only from one. Bite 2 is that gap.

PUBLIC_PEER = "203.0.113.5"       # a public address: never this app


def _installed(origin_ok=None):
    """A fresh registry and a handler class with the device routes on it.

    `origin_ok` is what the HUD passes in: every module route runs it BEFORE
    the token check (`install()`'s `_allowed`), which is RA-2 invariant 2. The
    default trusts every caller because most of these tests are about the
    key/token half.
    """
    fresh()
    D._ARMED = False

    class H(FakeHandler):
        pass

    orig = Original()
    D.install(H, origin_ok=origin_ok or (lambda h: True), token_ok=orig,
              read_body=lambda h: h.body)
    return H, orig


def _cookie_of(handler) -> str:
    for name, value in handler.sent_headers[-1]:
        if name == "Set-Cookie":
            return value
    return ""


def t_bite2_a_browser_can_open_the_event_stream_with_the_device_key():
    """Bite 2 (adapted): a browser's EventSource cannot send
    X-Jarvis-Token. The HUD's own token has always been accepted three ways
    (header, `jarvis_token` cookie, one-time ?token=); a device key now works
    through the same three, and POST /api/devices/web-session is what plants
    the HttpOnly cookie. Nothing here prints the key."""
    H, orig = _installed()
    with Clock():
        dev, token, _ = pair(name="iPad Safari", kind="tablet")
    keyed = D.wrap_token_ok(orig)
    check("Bite 2: the session cookie is the one the HUD's own gate reads",
          D.WEB_COOKIE == OC._HUD_TOKEN_COOKIE, D.WEB_COOKIE)
    check("Bite 2: the header way still works", keyed(H(token=token)) is True)
    check("Bite 2: a cookie-only request (the EventSource shape) works",
          keyed(H(cookie=token)) is True)
    check("Bite 2: the ?token= bootstrap works too",
          keyed(H(path="/api/events?token=" + token)) is True)
    check("Bite 2: a key nothing paired in the cookie is refused",
          keyed(H(cookie="jdk1.d00000000." + "A" * 43)) is False)
    check("Bite 2: the old shared key in the cookie is still the old rule",
          keyed(H(cookie=SHARED)) is True)
    check("Bite 2: the header wins, so a bad header is not rescued by a good cookie",
          keyed(H(token="bad", cookie=token)) is False)

    # ---- web-session plants the cookie a browser sends by itself --------
    h = H(D.WEB_SESSION_ROUTE, token=token, peer=MESH)
    h.do_POST()
    code, out = h.sent[-1]
    cookie = _cookie_of(h)
    check("Bite 2: POST web-session answers 200 and names the device",
          code == 200 and out["device_id"] == dev
          and out["device_name"] == "iPad Safari"
          and out["from_this_pc"] is False, (code, out))
    for attr in ("Path=/", "HttpOnly", "SameSite=Strict", "Max-Age="):
        check(f"Bite 2: the session cookie has {attr}", attr in cookie, cookie)
    check("Bite 2: over plain http the cookie is not Secure (the browser must send it)",
          "Secure" not in cookie, cookie)
    check("Bite 2: over TLS the cookie is Secure",
          "Secure" in D.session_cookie(token, secure=True))
    check("Bite 2: the answer body never carries the key", token not in json.dumps(out))
    check("Bite 2: no audit line carries it either", token not in json.dumps(AUDIT))

    # ---- the browser that follows carries only the cookie ---------------
    before = orig.calls
    h = H("/api/devices", cookie=token, peer=MESH)
    h.do_GET()
    check("Bite 2: a real route reached with the cookie and no header says 200",
          h.sent[-1][0] == 200, h.sent)
    check("Bite 2: the owner's own _token_ok was never asked about a device key",
          orig.calls == before, (before, orig.calls))

    # ---- only this PC or a mesh device may open a session ---------------
    h = H(D.WEB_SESSION_ROUTE, token=token, peer=PUBLIC_PEER, local=PC_MESH)
    h.do_POST()
    check("Bite 2: a public peer cannot open a browser session (403 off_network)",
          h.sent[-1][0] == 403 and h.sent[-1][1].get("reason") == "off_network", h.sent)
    h = H(D.WEB_LOGOUT_ROUTE, peer=MESH)
    h.do_POST()
    code, out = h.sent[-1]
    cookie = _cookie_of(h)
    check("Bite 2: web-logout clears the cookie, no key needed (Max-Age=0)",
          code == 200 and "Max-Age=0" in cookie and "HttpOnly" in cookie,
          (code, cookie))
    D._ARMED = False


def t_bite3_revoking_one_device_leaves_the_other_working():
    """Bite 3 (adapted): two named devices, revoke one, prove it is refused
    at once and the other keeps working - independent revocation, which the
    registry already has (/api/devices/remove). No parallel registry here."""
    H, orig = _installed()
    with Clock():
        phone, phone_key, _ = pair(name="OnePlus 10T", kind="phone")
        tablet, tablet_key, _ = pair(name="iPad Safari", kind="tablet")
    keyed = D.wrap_token_ok(orig)
    check("Bite 3: both device keys work before the revocation",
          keyed(H(token=phone_key)) is True and keyed(H(token=tablet_key)) is True)
    code, out = D.remove({"id": tablet}, you="pc")
    check("Bite 3: revoking the iPad answers 200 and names it",
          code == 200 and out["id"] == tablet, (code, out))
    check("Bite 3: the revoked device's key is refused at once",
          keyed(H(token=tablet_key)) is False)
    check("Bite 3: the other device's key still works",
          keyed(H(token=phone_key)) is True)
    h = H("/api/devices", cookie=tablet_key, peer=MESH)
    h.do_GET()
    check("Bite 3: a revoked device's session cookie gets 401 device_removed",
          h.sent[-1] == (401, {"error": "bad or missing X-Jarvis-Token",
                               "key": "device_removed"}), h.sent)
    h = H("/api/devices", cookie=phone_key, peer=MESH)
    h.do_GET()
    check("Bite 3: the other device's session still answers 200",
          h.sent[-1][0] == 200, h.sent)
    rows = {r["id"]: r for r in
            json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"]}
    check("Bite 3: only the revoked row is removed; the other keeps its hash",
          bool(rows[tablet].get("removed")) and rows[tablet].get("token_sha256") == ""
          and not rows[phone].get("removed")
          and len(rows[phone].get("token_sha256") or "") == 64, rows)
    D._ARMED = False


def t_bite4_a_remote_web_client_is_not_this_pc():
    """Bite 4 (adapted): a browser session from another device on the mesh is
    `not from_this_pc`, and the boundary holds - an always-checked card is
    refused 403 from there without that device's own signature, an ordinary card is still approved, and a risky
    card needs that device's own signed approval. The boundary is production
    code in jarvis_owner_check.approve_check; this is the web-client proof."""
    check("Bite 4: loopback is this PC",
          D.from_this_pc("127.0.0.1", "127.0.0.1") is True)
    check("Bite 4: a mesh peer is not this PC",
          D.from_this_pc(MESH, PC_MESH) is False)
    check("Bite 4: ... and it is placed on the mesh",
          D.mesh_peer(MESH, PC_MESH) == "mesh", D.mesh_peer(MESH, PC_MESH))
    check("Bite 4: a public peer is not on the mesh",
          D.mesh_peer(PUBLIC_PEER, PC_MESH) == "no", D.mesh_peer(PUBLIC_PEER, PC_MESH))
    H, orig = _installed()
    with Clock():
        dev, token, _ = pair(name="iPad Safari", kind="tablet")
    pc_only = {"id": "bite4-pc", "action": "loosen_what_asks_first",
               "risk": {"classified": True, "reach": "local", "reversible": "yes"}}
    got = OC.approve_check({"id": "bite4-pc"}, peer=MESH, local=PC_MESH,
                           pending=lambda: [pc_only], own=())
    check("Bite 4: an always-checked card from the mesh web client with no signature is 403",
          got is not None and got[0] == 403
          and got[1].get("owner_check") == "no_approval_key", got)
    safe = {"id": "bite4-safe", "action": "capture_note",
            "risk": {"classified": True, "reach": "local", "reversible": "yes"}}
    got = OC.approve_check({"id": "bite4-safe"}, peer=MESH, local=PC_MESH,
                           pending=lambda: [safe], own=())
    check("Bite 4: an ordinary card from the same client is still approved",
          got is None, got)
    check("Bite 4: ... and it was stamped for the gate",
          OC.take_stamp("bite4-safe", "capture_note") is True)
    risky = {"id": "bite4-risky", "action": "capture_note",
             "risk": {"classified": False}}
    got = OC.approve_check({"id": "bite4-risky"}, peer=MESH, local=PC_MESH,
                           pending=lambda: [risky], own=(), device=dev)
    check("Bite 4: a risky card from that device needs its own signature",
          got is not None and got[0] == 403
          and got[1].get("owner_check") == "no_approval_key", got)
    D._ARMED = False


# ==========================================================================
#   RA-2 - the five security invariants of the merged PR #755
#   (2026-10-23 residual audit; the origin half is proved pure in
#   backend/test_origin.py, and the ?token= logging half in test_scrub.py)
# ==========================================================================

def t_ra2_failed_device_keys_fill_the_token_failure_bucket():
    """RA-2 invariant 4 (audit of #755, 2026-10-23): a refused DEVICE key must
    count against the same `TokenFailureLimiter` the header/cookie/query path
    uses, and a peer over the limit must be refused even with a valid key.

    Found by the audit, and it bit before this test: `wrap_token_ok` answers
    a device key before the HUD's `_token_ok` - the function
    `hud-request-gate.patch` gives the bucket - runs. So a key nothing paired
    could be guessed for ever at 401 with no 429, `/api/devices/web-session`
    included, and a peer already blocked by header failures could still open
    a browser session with a key of its own. The fix asks and feeds that one
    bucket in this module.
    """
    H, orig = _installed()
    with Clock():
        _dev, token, _ = pair(name="iPad Safari", kind="tablet")
    keyed = D.wrap_token_ok(orig)
    unknown = "jdk1.d00000000." + "A" * 43
    real = OC.TOKEN_FAILURES
    now = [1000.0]

    def limiter():
        return OC.TokenFailureLimiter(max_failures=10, window_s=60.0,
                                      clock=lambda: now[0])

    try:
        OC.TOKEN_FAILURES = limiter()
        refused = [keyed(H(token=unknown, peer=MESH)) for _ in range(10)]
        check("RA-2: an unknown device key is refused every time",
              all(r is False for r in refused), refused)
        check("RA-2: 10 refused device keys are counted, and the peer is not "
              "blocked yet", OC.TOKEN_FAILURES.blocked(MESH) is False)
        keyed(H(token=unknown, peer=MESH))
        check("RA-2: the 11th refused device key fills the bucket (the HUD's "
              "`_send` turns that route's 401 into 429 + Retry-After)",
              OC.TOKEN_FAILURES.blocked(MESH) is True)
        check("RA-2: a VALID device key from that peer is refused while blocked",
              keyed(H(token=token, peer=MESH)) is False)
        check("RA-2: another peer is not punished for it",
              keyed(H(token=token, peer="100.101.9.9")) is True)

        # The route the audit names, through the module's own POST path.
        OC.TOKEN_FAILURES = limiter()
        post = H(D.WEB_SESSION_ROUTE, token=unknown, peer=MESH)
        for _ in range(10):
            post.do_POST()
        check("RA-2: a failed POST /api/devices/web-session is counted too",
              [code for code, _body in post.sent[-10:]] == [401] * 10
              and OC.TOKEN_FAILURES.blocked(MESH) is False, post.sent[-1])
        post.do_POST()
        check("RA-2: ... and its 11th leaves a full bucket (429 at the HUD gate)",
              post.sent[-1][0] == 401 and OC.TOKEN_FAILURES.blocked(MESH) is True,
              post.sent[-1])

        # A valid key resets the peer, exactly as the bucket's own rule says.
        OC.TOKEN_FAILURES = limiter()
        for _ in range(10):
            keyed(H(token=unknown, peer=MESH))
        check("RA-2: a valid key after 10 refusals resets that peer",
              keyed(H(token=token, peer=MESH)) is True
              and OC.TOKEN_FAILURES.blocked(MESH) is False)
        for _ in range(10):
            keyed(H(token=unknown, peer=MESH))
        check("RA-2: ... so ten MORE refusals are still not blocked",
              OC.TOKEN_FAILURES.blocked(MESH) is False)
    finally:
        OC.TOKEN_FAILURES = real
        D._ARMED = False


def t_ra2_a_cookie_authenticated_post_needs_a_valid_origin():
    """RA-2 invariant 2: every module route runs origin_ok BEFORE token_ok
    (`install()`'s `_allowed`), so a request carrying only the
    `jarvis_token` cookie cannot cross-site a POST: no Origin (and no
    X-Jarvis-Client) is 403, the owner's mesh Origin is accepted, and a
    foreign Origin is refused. The cookie is SameSite=Strict as well, so a
    cross-site request never carries it in the first place (Bite 2 above
    pins the flag)."""
    fresh()
    D._ARMED = False
    served = {"http://127.0.0.1:4719"}

    class H(FakeHandler):
        pass

    orig = Original()
    D.install(H, origin_ok=lambda h: OC.origin_ok(h, served),
              token_ok=orig, read_body=lambda h: h.body)
    with Clock():
        _dev, token, _ = pair(name="iPad Safari", kind="tablet")
    h = H(D.WEB_SESSION_ROUTE, cookie=token, peer=MESH)
    h.do_POST()
    check("RA-2: a cookie POST with no Origin and no X-Jarvis-Client is 403",
          h.sent[-1][0] == 403
          and h.sent[-1][1].get("error") == "cross-origin request refused",
          h.sent[-1])
    h = H(D.WEB_SESSION_ROUTE, cookie=token, peer=MESH,
          headers={"Origin": "http://mariorelan11-alps.nord:4719"})
    h.do_POST()
    check("RA-2: ... the same cookie POST with the owner's mesh Origin is 200 "
          "and plants the session cookie",
          h.sent[-1][0] == 200 and _cookie_of(h).startswith(D.WEB_COOKIE + "="),
          h.sent[-1])
    h = H(D.WEB_SESSION_ROUTE, cookie=token, peer=MESH,
          headers={"Origin": "https://evil.example"})
    h.do_POST()
    check("RA-2: ... and a foreign Origin is refused 403", h.sent[-1][0] == 403,
          h.sent[-1])
    # The documented no-Origin fallback: a CUSTOM header forces a CORS
    # preflight, which this server answers only for served origins - a
    # cross-site form or script cannot send it, and SameSite=Strict keeps the
    # cookie off a cross-site request anyway.
    h = H(D.WEB_SESSION_ROUTE, cookie=token, peer=MESH,
          headers={OC._HUD_CLIENT_HEADER: "hud"})
    h.do_POST()
    check("RA-2: no Origin + the HUD's own header is the documented fallback "
          "(custom header => preflight; SameSite=Strict on the cookie)",
          h.sent[-1][0] == 200, h.sent[-1])
    D._ARMED = False


def t_ra2_the_session_cookie_is_secure_only_over_tls():
    """RA-2 invariant 5: the emitted Set-Cookie always has HttpOnly,
    SameSite=Strict and Path=/, and Secure exactly when the connection is
    TLS. A TLS socket is not something this suite can make (`#756` ships the
    certificate tool, not an HTTPS listener), so the TLS branch is proved by
    standing the detector in and the plain branch with the real one; the
    value never reaches an answer body or an audit line."""
    H, orig = _installed()
    with Clock():
        _dev, token, _ = pair(name="iPad Safari", kind="tablet")
    h = H(D.WEB_SESSION_ROUTE, token=token, peer=MESH)
    h.do_POST()
    code, body = h.sent[-1]
    cookie = _cookie_of(h)
    check("RA-2: the session cookie is emitted", code == 200 and bool(cookie),
          h.sent[-1])
    for attr in ("Path=/", "HttpOnly", "SameSite=Strict", "Max-Age="):
        check(f"RA-2: the emitted Set-Cookie always has {attr}", attr in cookie,
              cookie)
    check("RA-2: a plain-http cookie is NOT Secure (the browser must send it)",
          "Secure" not in cookie, cookie)
    check("RA-2: _is_https is False for a plain socket", D._is_https(h) is False)
    real_is_https = D._is_https
    try:
        D._is_https = lambda handler: True
        tls = H(D.WEB_SESSION_ROUTE, token=token, peer=MESH)
        tls.do_POST()
        tls_cookie = _cookie_of(tls)
        check("RA-2: a TLS session cookie IS Secure", "Secure" in tls_cookie,
              tls_cookie)
    finally:
        D._is_https = real_is_https
    check("RA-2: the key is never in the answer body or an audit line",
          token not in json.dumps(body) and token not in json.dumps(AUDIT))
    D._ARMED = False


def t_bite1a_the_pc_can_mint_a_browser_key():
    """Premise 1a, found after the blueprint was written: a browser cannot run
    the phone's QR/HMAC pairing exchange, and there was no other way to create
    a key for one - so a web app could never get its own credential. The PC
    command mints it, prints it ONCE and stores only the hash; it raises no
    card and opens no route, because a terminal on this PC is already the
    owner, while the pairing card still gates remote devices."""
    H, orig = _installed()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), Clock():
        code = D.main(["--add-device", "iPad Safari", "--kind", "tablet"])
    said = buf.getvalue()
    found = re.search(D.KEY_PATTERN, said)
    check("Bite 1a: the PC command mints a key, prints it once and exits 0",
          code == 0 and found is not None, said[:400])
    token = found.group(0) if found else ""
    dev = token.split(".")[1] if token else ""
    doc = json.loads(D.registry_path().read_text(encoding="utf-8"))
    row = next((r for r in doc["devices"] if r["id"] == dev), {})
    check("Bite 1a: it is a named tablet, listed with the paired devices",
          row.get("name") == "iPad Safari" and row.get("kind") == "tablet", row)
    text = D.registry_path().read_text(encoding="utf-8")
    check("Bite 1a: only the key's SHA-256 is written",
          hashlib.sha256(token.encode()).hexdigest() in text and token not in text)
    check("Bite 1a: the audit line names the id, never the key",
          ("devices.minted", {"id": dev}) in AUDIT and token not in json.dumps(AUDIT))
    keyed = D.wrap_token_ok(orig)
    check("Bite 1a: the minted key works at once (header and cookie)",
          keyed(FakeHandler(token=token)) is True
          and keyed(FakeHandler(cookie=token)) is True)
    h = H(D.WEB_SESSION_ROUTE, token=token, peer=MESH)
    h.do_POST()
    check("Bite 1a: ... and it opens a browser session (the flow the web app uses)",
          h.sent[-1][0] == 200 and h.sent[-1][1]["device_id"] == dev, h.sent)
    # A refused command says so in the owner's words and writes nothing.
    before = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"]
    bad = io.StringIO()
    with contextlib.redirect_stdout(bad), contextlib.redirect_stderr(bad):
        code = D.main(["--add-device", "", "--kind", "tablet"])
    check("Bite 1a: a refused name exits 2, says why, and adds nothing",
          code == 2 and "Nothing was added" in bad.getvalue()
          and json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"] == before,
          bad.getvalue())
    bad2 = io.StringIO()
    with contextlib.redirect_stdout(bad2), contextlib.redirect_stderr(bad2):
        code = D.main(["--add-device", "Odd", "--kind", "pc"])
    check("Bite 1a: this PC is not a kind a browser may claim", code == 2,
          bad2.getvalue())
    # The shared-key cliff (premise 1e): this is the step that gives a browser
    # its own key, and after it the old shared key stops working elsewhere.
    cliff = D.wrap_token_ok(Original())
    check("Bite 1a: the shared-key cliff - a device key now exists, so the old "
          "shared key is refused from another device",
          cliff(FakeHandler(token=SHARED, peer=MESH)) is False)
    check("Bite 1a: ... and this PC keeps working",
          cliff(FakeHandler(token=SHARED, peer="127.0.0.1")) is True)
    code, out = D.remove({"id": dev}, you="pc")
    check("Bite 1a: the minted device is removed like any other, and its key dies",
          code == 200 and D.wrap_token_ok(Original())(FakeHandler(token=token)) is False,
          (code, out))
    D._ARMED = False


def t_the_settings_button_mints_a_key_only_on_the_pc():
    """The owner's choice of 2026-12-12: a key button in the PC's own Settings,
    behind Windows Hello in the desktop, beside the terminal way. The backend's
    half: POST /api/devices/mint answers ONLY this PC, returns the key once,
    stores only its hash, and the methods switch keeps at least one way on."""
    H, orig = _installed()
    body = json.dumps({"name": "Work laptop", "kind": "laptop"}).encode()
    far = H(D.MINT_ROUTE, token=SHARED, peer=MESH, body=body)
    far.do_POST()
    check("a key cannot be made from the mesh, not even with this PC's own key",
          far.sent[-1][0] == 403 and not D.load()[0]["devices"], far.sent)
    with Clock():
        h = H(D.MINT_ROUTE, token=SHARED, peer="127.0.0.1", body=body)
        h.do_POST()
    code, out = h.sent[-1][0], h.sent[-1][1]
    token = out.get("token", "")
    check("from this PC it makes a laptop key and hands it over once",
          code == 200 and re.fullmatch(D.KEY_PATTERN, token) is not None, out)
    doc = json.loads(D.registry_path().read_text(encoding="utf-8"))
    row = next((r for r in doc["devices"] if r["id"] == out.get("device_id")), {})
    text = D.registry_path().read_text(encoding="utf-8")
    check("it is a named laptop, and only the key's SHA-256 is written",
          row.get("name") == "Work laptop" and row.get("kind") == "laptop"
          and token not in text and hashlib.sha256(token.encode()).hexdigest() in text, row)
    bad = H(D.MINT_ROUTE, token=SHARED, peer="127.0.0.1",
            body=json.dumps({"name": "", "kind": "laptop"}).encode())
    bad.do_POST()
    check("a refused name says why and adds nothing",
          bad.sent[-1][0] == 400 and "Nothing was added" in bad.sent[-1][1]["error"], bad.sent)
    pc = H(D.MINT_ROUTE, token=SHARED, peer="127.0.0.1",
           body=json.dumps({"name": "Odd", "kind": "pc"}).encode())
    pc.do_POST()
    check("this PC is not a kind the button may make", pc.sent[-1][0] == 400, pc.sent)

    check("both ways are on by default, and the device list says so",
          D.devices_view(you="pc", here=True)["mint"]
          == {"button": True, "terminal": True, "scan": True})
    # The laptop's own key, from the mesh: a device key cannot change it either.
    far = H(D.MINT_METHODS_ROUTE, token=token, peer=MESH,
            body=json.dumps({"button": False}).encode())
    far.do_POST()
    check("the switch cannot be changed from the mesh, even with a device's own key",
          far.sent[-1][0] == 403 and D.mint_methods()["button"] is True, far.sent)
    off = H(D.MINT_METHODS_ROUTE, token=SHARED, peer="127.0.0.1",
            body=json.dumps({"button": False}).encode())
    off.do_POST()
    check("from this PC the button can be switched off",
          off.sent[-1][0] == 200
          and off.sent[-1][1]["mint"] == {"button": False, "terminal": True, "scan": True},
          off.sent)
    again = H(D.MINT_ROUTE, token=SHARED, peer="127.0.0.1", body=body)
    again.do_POST()
    check("... and then the button makes nothing",
          again.sent[-1][0] == 403 and again.sent[-1][1]["error"] == D.MINT_ROUTE_WORDS["button_off"],
          again.sent)
    none = H(D.MINT_METHODS_ROUTE, token=SHARED, peer="127.0.0.1",
             body=json.dumps({"terminal": False}).encode())
    none.do_POST()
    check("at least one way of making a key stays on (scanning does not count)",
          none.sent[-1][0] == 400
          and D.mint_methods() == {"button": False, "terminal": True, "scan": True},
          none.sent)
    junk = H(D.MINT_METHODS_ROUTE, token=SHARED, peer="127.0.0.1",
             body=json.dumps({"button": "yes"}).encode())
    junk.do_POST()
    check("a switch that is not a yes or no is refused", junk.sent[-1][0] == 400, junk.sent)
    # Swap: button on, terminal off - then the terminal says so and adds nothing.
    swap = H(D.MINT_METHODS_ROUTE, token=SHARED, peer="127.0.0.1",
             body=json.dumps({"button": True, "terminal": False}).encode())
    swap.do_POST()
    before = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = D.main(["--add-device", "Tablet", "--kind", "tablet"])
    check("with the terminal way off, the command says where to turn it on and adds nothing",
          code == 2 and "Settings, Devices" in buf.getvalue()
          and json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"] == before,
          buf.getvalue())
    check("the switch is in the audit, the key never is",
          ("devices.mint_methods", {"button": True, "terminal": False, "scan": True}) in AUDIT
          and token not in json.dumps(AUDIT))
    D._ARMED = False


def t_a_registry_with_a_bad_mint_block_counts_as_broken():
    """A hand-edited `mint` block that is not two yes/no switches must not be
    read as "both on" silently: the registry counts as unreadable, as for any
    other bad shape, and nothing writes over it."""
    fresh()
    p = D.registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = D._empty()
    doc["mint"] = {"button": "on"}
    p.write_text(json.dumps(doc), encoding="utf-8")
    check("a bad mint block makes the registry unreadable", bool(D.load()[1]))
    doc["mint"] = {"button": False}
    p.write_text(json.dumps(doc), encoding="utf-8")
    check("a good one reads, and an absent switch is on",
          not D.load()[1]
          and D.mint_methods() == {"button": False, "terminal": True, "scan": True})


# ==========================================================================
#   "Sign in a browser" (docs/DESIGN-BROWSER-SIGN-IN.md, 2026-12-26)
# ==========================================================================

def _browser_start():
    return D.start({"address": "jarvis-pc.tail1234.ts.net", "port": 4719, "for": "browser"},
                   here=True, armed=lambda: True)


def _browser_claim(out, name="iPad", method="qr", client="browser", nonce=None):
    """The claim the sign-in page makes, from the link in the QR code."""
    frag = out["qr"].split("#", 1)[1].split(".")
    pair_id, secret = frag[1], D._unb64u(frag[2])
    nonce = nonce or D._b64u(bytes(range(16)))
    k = secret if method == "qr" else D.code_key(D.normalise_code(out["code"]))
    t = D.transcript(method, pair_id if method == "qr" else "-", nonce, name)
    body = {"method": method, "phone_nonce": nonce, "name": name, "kind": "tablet",
            "proof": D.claim_proof(k, t)}
    if client:
        body["client"] = client
    if method == "qr":
        body["pair_id"] = pair_id
    return body, k, nonce, pair_id


def t_browser_sign_in_the_link_and_the_switch():
    fresh()
    code, out = _browser_start()
    link = out.get("qr", "")
    check("the QR code is this PC's own web address, with the secret after #",
          code == 200 and re.fullmatch(
              r"http://jarvis-pc\.tail1234\.ts\.net:4719/sign-in#1\.[0-9a-f]{16}\."
              r"[A-Za-z0-9_-]{22}", link) is not None, out)
    view = D.session_view(here=True)[1]
    check("the PC says it is waiting for a browser",
          view["browser"] is True and "browser" in view["message"], view)
    code, out = D.start({"address": "jarvis-pc.tail1234.ts.net", "for": "car"}, here=True,
                        armed=lambda: True)
    check("a made-up kind of session is refused", code == 400, out)
    D.set_mint_methods({"scan": False}, here=True)
    check("switching scanning off ends the browser session",
          D.session_view(here=True)[1]["state"] == "cancelled")
    code, out = _browser_start()
    check("switched off, no browser session starts",
          code == 403 and out["reason"] == "scan_off", out)
    D.set_mint_methods({"scan": True}, here=True)
    saved = json.loads(D.registry_path().read_text(encoding="utf-8"))["mint"]
    check("an on switch is not written, so an older version can still read the list",
          saved == {"button": True, "terminal": True} and D.mint_methods()["scan"] is True, saved)
    D.set_mint_methods({"scan": False}, here=True)
    code, out = _start()
    check("...and pairing a phone still works", code == 200, out)
    check("...and the session is not a browser's", D.session_view(here=True)[1]["browser"] is False)


def t_browser_and_phone_sessions_do_not_cross():
    fresh()
    with Clock():
        _code, out = _browser_start()
        body, *_ = _browser_claim(out, client=None, method="code")
        code, ans = D.claim(body, peer=MESH, gate=Gate(), spawn=now_spawn)
        check("the phone app cannot use a browser's code (410, not a try)",
              code == 410 and D.session_view(here=True)[1]["tries_left"] == 3, ans)
        _code, out = _start()
        body, k, nonce = _claim_body(out, method="code")
        body["client"] = "browser"
        code, ans = D.claim(body, peer=MESH, gate=Gate(), spawn=now_spawn)
        check("a browser cannot use a phone's code", code == 410, ans)


def t_browser_sign_in_card_and_cookie():
    H, orig = _installed(origin_ok=lambda h: False)
    with Clock():
        with_start = _browser_start()[1]
        body, k, nonce, pair_id = _browser_claim(with_start)
        gate, held = Gate(), []
        name = "jarvis-pc.tail1234.ts.net:4719"
        for label, origin, peer, want in (
                ("another site's page", "http://evil.example", MESH, 403),
                ("a page on this PC itself", f"http://{name}", "127.0.0.1", 403),
                ("a page from the internet", f"http://{name}", "8.8.8.8", 403)):
            h = H("/api/pair/claim", peer=peer, body=body,
                  headers={"Origin": origin, "Host": name})
            h.do_POST()
            check(f"claim from {label}: refused", h.sent[-1][0] == want, h.sent)
        code, ans = D.claim(body, peer=MESH, gate=gate, spawn=held.append)
        check("the browser's claim raises the card", code == 202 and len(held) == 1, ans)
        held[0]()
        action, detail, prompt = gate.cards[0]
        check("the card says it is a web browser, with the four words",
              action == "pair_device" and "web browser" in prompt and "Sign in a browser" in prompt
              and all(w in prompt for w in ans["words"])
              and detail["what"] == "sign a web browser in", prompt)
        h = H("/api/pair/collect", peer=MESH,
              body={"pair_id": pair_id, "proof": D.collect_proof(k, pair_id, nonce)},
              headers={"Origin": f"http://{name}", "Host": name})
        h.do_POST()
        code, got = h.sent[-1]
        cookie = _cookie_of(h)
        key = cookie.split(";")[0].split("=", 1)[1]
        check("approved: the key goes into an HttpOnly cookie, never into the answer",
              code == 200 and set(got) == {"state", "device_id"} and "HttpOnly" in cookie
              and "SameSite=Strict" in cookie and key.startswith(f"jdk1.{got['device_id']}.")
              and key not in json.dumps(got), (got, cookie))
        row = D.paired_status()["devices"][0]
        check("the browser is listed as a tablet, and Remove cuts it off",
              row["name"] == "iPad" and row["kind"] == "tablet"
              and D.wrap_token_ok(Original())(FakeHandler(cookie=key, peer=MESH)), row)
        D.remove({"id": row["id"]}, you="pc")
        check("...removed, its cookie stops working",
              not D.wrap_token_ok(Original())(FakeHandler(cookie=key, peer=MESH)))
    D._ARMED = False


# ==========================================================================
#   7. Backups, scrubbing, the log
# ==========================================================================

def t_the_registry_is_not_in_a_backup():
    cfg = fresh()
    with Clock():
        pair()
    (cfg / "manner.json").write_text("{}", encoding="utf-8")
    import jarvis_backup as B
    keep = B._config_dir
    B._config_dir = lambda: cfg
    try:
        blob = B.build_archive()
    finally:
        B._config_dir = keep
    data = blob[0] if isinstance(blob, tuple) else blob
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    check("the backup has the settings folder's own JSON (the test is real)",
          "settings/manner.json" in names, names)
    # The registry is the file that holds every device's pairing key, so it must
    # never travel in a backup. Match the FILE, not any name containing "devices"
    # or "registry": a backup now also carries the backend's own source as
    # source/*.py, and jarvis_devices.py / jarvis_settings_registry.py are
    # programs, not keys. The old substring test failed on those four names and
    # said the registry was exposed when it was not.
    check("... and not the device registry itself",
          not any(n.replace("\\", "/").rsplit("/", 1)[-1].lower() == "registry.json"
                  for n in names), names)


def t_the_scrubber_knows_the_key():
    import jarvis_scrub as S
    key = "jdk1.d3f9a1c2e." + "Ab_-0123456789abcdefghijklmnopqrstuvwxyzABC"
    for text in (key, f"X-Jarvis-Token: {key}", f"token={key}&x=1", f"saved {key}."):
        out = S.scrub_text(text)
        check(f"scrubbed: {text[:24]}...", key.split(".")[2] not in out and "[redacted" in out,
              out)
    check("a near miss is left alone", S.scrub_text("jdk1.d3f9a1c2e.short") ==
          "jdk1.d3f9a1c2e.short")


def t_nothing_secret_is_printed():
    fresh()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), Clock():
        dev, token, (started, _c, _g) = pair()
        D.wrap_token_ok(Original())(FakeHandler(token=token, peer=MESH))
        D.remove({"id": dev}, you="pc")
    said = buf.getvalue() + json.dumps(AUDIT) + json.dumps(EVENTS)
    check("nothing printed, audited or published holds the key, the QR text or the code",
          all(x not in said for x in (token, token.split(".")[2], started["qr"],
                                       started["code"], started["qr"].split("/")[4])), said[:300])


def t_a_deeply_nested_registry_is_broken_too():
    # json raises RecursionError (not a ValueError) on a file this deep.
    fresh()
    with Clock():
        dev, token, _ = pair()
    D.registry_path().write_text("[" * 200000 + "]" * 200000, encoding="utf-8")
    check("load() calls it unreadable", D.load()[1].startswith("unreadable"), D.load())
    ok = D.wrap_token_ok(Original())
    check("a device key is refused", ok(FakeHandler(token=token, peer=MESH)) is False)
    check("the shared key is refused from another device",
          ok(FakeHandler(token=SHARED, peer=MESH)) is False)
    check("the shared key still works from this PC",
          ok(FakeHandler(token=SHARED, peer="127.0.0.1")) is True)


def t_an_error_inside_the_check_refuses_other_devices_only():
    fresh()
    ok = D.wrap_token_ok(Original())
    real = D.load

    def boom():
        raise RuntimeError("simulated")
    D.load = boom
    try:
        check("the shared key from another device is refused",
              ok(FakeHandler(token=SHARED, peer=MESH)) is False)
        check("the shared key from this PC still works",
              ok(FakeHandler(token=SHARED, peer="127.0.0.1")) is True)
    finally:
        D.load = real


def t_a_proof_that_is_not_ascii_is_just_wrong():
    fresh()
    _code, out = _start()
    good, _k, _n = _claim_body(out)
    code, ans = D.claim(dict(good, proof="é" * 43), peer=MESH, gate=Gate(), spawn=now_spawn)
    check("claim: 403 wrong_proof, not a crash",
          code == 403 and ans["reason"] == "wrong_proof" and not ans.get("claimed"), (code, ans))
    code, ans = D.collect({"pair_id": out["pair_id"], "proof": "é"}, peer=MESH)
    check("collect: 403 wrong_proof, not a crash", code == 403 and ans["reason"] == "wrong_proof",
          (code, ans))


def t_the_apps_know_the_first_pairing_state():
    """Both apps word the shared key's new state from the PC's own words.

    Neither app builds in this repository, so a sentence or a button that
    drifted from the PC would go unnoticed - the same reason the address test
    above reads `PhoneAddress.kt`. What this pins (2026-10-05):

      * the row's sentence is `DEVICES_WORDS["shared_first_pair_row"]`, word
        for word, in the phone and in the desktop;
      * the phone's `KeyRefusal` knows `shared_first_pair_only`, carries the
        PC's sentence, and reads it out of a 401;
      * the phone hides "Retire for other devices" in that state (it would
        change nothing), and the desktop offers neither Retire nor Bring it
        back.
    """
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" /
          "client" / "net" / "Devices.kt").read_text(encoding="utf-8")
    plate = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" /
             "client" / "ui" / "screens" / "DevicesPlate.kt").read_text(encoding="utf-8")
    js = (REPO / "jarvis-desktop" / "src" / "devices-words.js").read_text(encoding="utf-8")

    def quoted(src, start, end):
        i = src.index(start)
        return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', src[i:src.index(end, i)]))

    row = D.DEVICES_WORDS["shared_first_pair_row"]
    got = quoted(kt, "const val SHARED_FIRST_PAIR_ROW", "const val THIS_PHONE")
    check("the phone's row sentence is the PC's, word for word", got == row, got)
    check("... and the desktop's is too (SHARED_FIRST_PAIR_ROW)", row in js, row)
    check("the phone reads first_pair_only off the wire, an absent field as false",
          'firstPairOnly = it.bool("first_pair_only") == true' in kt
          and "val firstPairOnly: Boolean = false" in kt)
    refusal = D.KEY_WORDS["shared_first_pair_only"]
    got = quoted(kt, "const val SHARED_FIRST_PAIR_ONLY_WORDS", "private val _reason")
    check("the phone's refusal sentence is the PC's, word for word", got == refusal, got)
    check("... and the phone recognises it in a 401 (reasonIn, words, isWords)",
          "it == SHARED_FIRST_PAIR_ONLY }" in kt
          and "SHARED_FIRST_PAIR_ONLY -> SHARED_FIRST_PAIR_ONLY_WORDS" in kt
          and "text == SHARED_FIRST_PAIR_ONLY_WORDS" in kt
          and 'const val SHARED_FIRST_PAIR_ONLY = "shared_first_pair_only"' in kt)
    check("the phone hides Retire in that state - it would change nothing",
          "!shared.retired && !shared.firstPairOnly && v.usesOwnKey" in plate)
    check("the desktop offers neither button in that state",
          "s.first_pair_only === true" in js and "bringBack: false," in js)
    check("... and neither app offers a card for it (the PC refuses with words)",
          "unretire_first_pair" in D.DEVICES_WORDS)


def t_the_apps_word_a_label_the_same_way():
    """Naming a device (docs/MULTI-DEVICE-DESIGN.md, the first slice): the
    three sentences the owner reads are the PC's own, word for word, on the
    phone and on the PC - and each app has the way in.

    Neither app builds in this repository, so a reworded backend sentence
    would leave both behind without a single test going red (the same reason
    `t_the_apps_know_the_first_pairing_state` above reads these files). This
    pins:

      * `DEVICES_WORDS`' label sentences are the phone's `Devices` constants
        and the desktop's `devices-words.js` exports, word for word;
      * the desktop's Rust refuses a bad label with the PC's own sentence
        (`devices::LABEL_BAD`) rather than a new one;
      * both apps offer the way in, and both read the name to show off the
        wire (`shown`), never rebuilding it from the label themselves;
      * the desktop's list is never held on a stale link for a label (nothing
        to hold: a label grants nothing and revokes nothing).
    """
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" /
          "client" / "net" / "Devices.kt").read_text(encoding="utf-8")
    plate = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" /
             "client" / "ui" / "screens" / "DevicesPlate.kt").read_text(encoding="utf-8")
    js = (REPO / "jarvis-desktop" / "src" / "devices-words.js").read_text(encoding="utf-8")
    page = (REPO / "jarvis-desktop" / "src" / "devices.js").read_text(encoding="utf-8")
    rust = (REPO / "jarvis-desktop" / "src-tauri" / "src" / "devices.rs").read_text(encoding="utf-8")

    def quoted(src, start, end):
        i = src.index(start)
        return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', src[i:src.index(end, i)]))

    def flat(src, marker):
        """One sentence read out of a source file: the double-quoted runs
        between `marker` and the end of that statement (`;` in JavaScript and
        Rust, the next blank line or declaration in Kotlin), joined. The apps
        and the PC's own module all break a long sentence across two literals,
        so the joined text is what has to match - never the way it happens to
        be wrapped. The scan is bounded on purpose: a marker that moved would
        otherwise read the whole rest of the file and pass on some other
        sentence that happened to contain the same words."""
        i = src.index(marker) + len(marker)
        tail = src[i:i + 400]
        for stop in (";", "\n\n", "\n    @", "\n}"):
            at = tail.find(stop)
            if at >= 0:
                tail = tail[:at]
        return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', tail))

    want = [D.DEVICES_WORDS["label_button"], D.DEVICES_WORDS["label_prompt"],
            D.DEVICES_WORDS["bad_label"]]
    got = [flat(kt, "const val LABEL_BUTTON").strip(),
           flat(kt, "const val LABEL_PROMPT"),
           flat(kt, "const val LABEL_BAD")]
    check("the phone's three label sentences are the PC's, word for word", got == want, (got, want))
    js_got = [flat(js, "export const LABEL_BUTTON = ").strip(),
              flat(js, "export const LABEL_PROMPT = "),
              flat(js, "export const LABEL_BAD = ")]
    check("... and the desktop's are too", js_got == want, (js_got, want))
    rust_got = flat(rust, "pub(crate) const LABEL_BAD: &str = ")
    check("the desktop's own refusal sentence is the PC's own (devices::LABEL_BAD)",
          rust_got == want[2], rust_got)

    check("the PC's own row can never be labelled", "not_labelable" in kt and "not_labelable" in D.DEVICES_WORDS)
    check("the phone takes the name to show off the wire, and falls back only for an older PC",
          'val shown: String = ""' in kt and "shown.ifBlank { label.ifBlank { name } }" in kt
          and 'o.str("shown").orEmpty()' in kt)
    check("the phone offers the way in, with the box starting at the name it has now",
          "Devices.LABEL_BUTTON" in plate and "typed = d.label" in plate
          and "JarvisRuntime.renameDevice(d, next)" in plate)
    check("the phone shows what Save with an empty box goes back to",
          'The phone calls itself ${d.name}.' in plate)
    check("the desktop offers the way in, and never waits for a live link for it",
          "devices_label" in page and "LABEL_BUTTON" in page and "labelDevice" in page
          and 'call("devices_label", { id: d.id, label: next }, "action")' in page)
    # STRONGER since 2026-10-16, and this clause could not have been written
    # before: the call is not only spelled right, it goes through the ONE
    # budgeted door (`call`, src/invoke-budget.js), which gives every command a
    # budget - so a request that never answers ends in words on screen and live
    # controls instead of a card frozen on "Naming…" for ever. The pin this
    # replaced asked for `invoke("devices_label" ...)`: the exact spelling of a
    # call that had NO budget. That is pinned to an implementation rather than a
    # promise, and it went red when the code got BETTER.
    check("... and every command on the card goes through the one budgeted door",
          "TAURI.core.invoke(" not in page
          and 'from "./invoke-budget.js"' in page)
    check("the desktop shows the name to show (`shown`), never rebuilding it",
          "d.shown || d.name || d.id" in page)
    check("a label never approves anything: pair_device stays PC only, with Windows Hello",
          "pair_device" in OC.PC_ONLY_ACTIONS and D.ACTION in OC.PC_ONLY_ACTIONS
          and "devices_label" not in OC.PC_ONLY_ACTIONS)



def claim_only(name="Pixel 9", kind=None, gate=None, peer=MESH):
    """Start a pairing and stop at the claim: (code, answer).

    `pair()` asserts a 202, so it cannot drive a claim that must be REFUSED."""
    code, out = D.start({"address": "jarvis-pc.tail1234.ts.net", "port": 4719}, here=True,
                        armed=lambda: True)
    assert code == 200, out
    q = D.parse_qr(out["qr"])
    nonce = D._b64u(bytes(range(16)))
    t = D.transcript("qr", q["pair_id"], nonce, name)
    body = {"method": "qr", "pair_id": q["pair_id"], "phone_nonce": nonce, "name": name,
            "proof": D.claim_proof(q["secret"], t)}
    if kind is not None:
        body["kind"] = kind
    return D.claim(body, peer=peer, gate=gate or Gate(), spawn=now_spawn)


def t_a_device_says_what_it_is():
    """The kind comes from the CLIENT, not a hardcoded "phone" (the laptop
    client, docs/MULTI-DEVICE-DESIGN.md). Display only: nothing authorises on
    it, so a wrong kind changes what the list says and nothing else."""
    fresh()
    with Clock():
        phone, _, _ = pair()
        laptop, _, _ = pair(name="Work laptop", kind="laptop")
        tablet, _, _ = pair(name="Reading tablet", kind="tablet")
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    kinds = {r["id"]: r["kind"] for r in v["devices"]}
    check("a client that says nothing is a phone, exactly as before",
          kinds.get(phone) == "phone", kinds)
    check("a laptop is listed as a laptop, not as a phone",
          kinds.get(laptop) == "laptop", kinds)
    check("a tablet is listed as a tablet", kinds.get(tablet) == "tablet", kinds)
    check("this PC's own row is the only 'pc' on the list",
          [r["id"] for r in v["devices"] if r["kind"] == "pc"] == ["pc"], kinds)
    rows = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"]
    check("the registry row holds the kind the client sent",
          {r["name"]: r["kind"] for r in rows}.get("Work laptop") == "laptop", rows)


def t_a_device_kind_is_validated():
    """A paired device may not claim to be a PC (that would put a second "PC" on
    the list) and may not invent a kind. Both are refused, and nothing is paired."""
    fresh()
    with Clock():
        code, out = claim_only(name="Odd client", kind="pc")
        check("a device claiming to be a PC is refused",
              code == 400 and out.get("reason") == "bad_kind", (code, out))
        check("...and it says what it may be instead, in plain words",
              "laptop" in out.get("error", "") and "Nothing was paired" in out.get("error", ""),
              out)
        code2, out2 = claim_only(name="Odd client", kind="toaster")
        check("an invented kind is refused too",
              code2 == 400 and out2.get("reason") == "bad_kind", (code2, out2))
        path = D.registry_path()
        reg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"devices": []}
        check("neither refused claim left a device behind",
              not [r for r in reg["devices"] if r.get("name") == "Odd client"], reg)


def t_a_label_cannot_make_two_rows_read_the_same():
    """A label is refused, never cleaned - and now refused when it would leave
    two rows reading the same thing, which is a trap for whoever reads the list
    to decide what to remove (task-51's second fault). Cosmetic: a label still
    grants and revokes nothing."""
    fresh()
    with Clock():
        dev, _, _ = pair()
        other, _, _ = pair(name="Tablet")
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    shown = {r["id"]: r["shown"] for r in v["devices"]}
    code, out = D.label({"id": dev, "label": "This PC"}, you="pc")
    check("labelling a device 'This PC' is refused",
          code == 400 and out.get("reason") == "label_taken", (code, out))
    check("...and the words name what is in the way", "This PC" in out.get("error", ""), out)
    code, out = D.label({"id": dev, "label": shown[other]}, you="pc")
    check("a label equal to another device's name is refused too",
          code == 400 and out.get("reason") == "label_taken", (code, out))
    code, out = D.label({"id": dev, "label": "  tHiS   pc "}, you="pc")
    check("case and spacing do not sneak past the rule",
          code == 400 and out.get("reason") == "label_taken", (code, out))
    check("the refused labels left the row unlabelled",
          next(r for r in D.devices_view(you="pc", here=True, armed=lambda: True)["devices"]
               if r["id"] == dev)["label"] is None)
    code, out = D.label({"id": dev, "label": "Garden phone"}, you="pc")
    check("CONTROL: a name nothing else is using is still accepted",
          code == 200 and out["shown"] == "Garden phone", (code, out))
    code, out = D.label({"id": other, "label": "Tablet"}, you="pc")
    check("CONTROL: a device may still be labelled with its own name",
          code == 200 and out["shown"] == "Tablet", (code, out))
    code, out = D.label({"id": dev, "label": ""}, you="pc")
    check("CONTROL: an empty label still clears it, back to the name it sent",
          code == 200 and out["shown"] == "Pixel 9", (code, out))


# ==========================================================================
#   8. Cleaning up duplicate/inactive devices (Gemini's ruling 5.6, 2026-11-21)
# ==========================================================================

CLEANUP = "devices_cleanup"


def _registry(*rows):
    """Write a registry holding `rows` (already shaped) and return its path."""
    doc = {"version": 1, "devices": list(rows),
           "shared": {"retired": False, "retired_at": None,
                      "last_other_seen": None, "last_other_address": None}}
    p = D.registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    D._CACHE.update(stamp=None, doc=None, why="")
    return p


def _row(rid, name, *, days=None, label=None, created_days=400):
    """One registry row exactly as pairing writes it.

    `days` is how long ago it was last seen (None = never seen), and
    `created_days` how long ago it was paired. Both are measured from
    D._wall(), so a test's Clock decides every time."""
    now = D._wall()
    row = {"id": rid, "name": name, "kind": "phone",
           "token_sha256": D._hash("key-" + rid),
           "created": int(now - created_days * 86400),
           "last_seen": None if days is None else int(now - days * 86400),
           "removed": None, "approval_key": None}
    if label is not None:
        row["label"] = label
    return row


def _cleanup_names(out):
    return [r["name"] for r in out.get("would_remove") or []]


class WaitingGate:
    """A gate that holds the card open until the test answers it."""

    def __init__(self):
        self.cards = []
        self.entered = threading.Event()
        self.release = threading.Event()
        self.verdict = APPROVE

    def __call__(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        self.entered.set()
        self.release.wait(10)
        return self.verdict


def _spawn_thread(fn):
    threading.Thread(target=fn, daemon=True).start()


def _wait_for(predicate, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def _gate_table(text: str, name: str) -> dict:
    """The table Python builds from `text`: the `name = {...}` literal with
    every module-level `name.update({...})` folded in, read with `ast` - the
    table the gate answers with, not the literal (CLAUDE.md: a grep-only
    reader reported a row missing on a tree where the gate answered).

    Built here rather than imported from another suite so this file keeps its
    own dependencies; `ast.literal_eval` only ever sees constants."""
    table = {}
    for node in ast.parse(text).body:
        target, value = None, None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) \
                and node.value.func.attr == "update" \
                and isinstance(node.value.func.value, ast.Name) and node.value.args:
            target, value = node.value.func.value.id, node.value.args[0]
        if target != name or not isinstance(value, ast.Dict):
            continue
        for k, v in zip(value.keys, value.values):
            if isinstance(k, ast.Constant):
                try:
                    table[k.value] = ast.literal_eval(v)
                except (ValueError, TypeError):
                    continue
    return table


def _denial_actions(text: str) -> set:
    """What `_NO_RULE_FROM_DENIAL` really holds: the literal given to
    `frozenset` at its definition plus every `_NO_RULE_FROM_DENIAL | {...}`
    union at module level, folded with `ast` (a later feature's row lives in
    the union, not the literal)."""
    found = set()
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        if not any(isinstance(t, ast.Name) and t.id == "_NO_RULE_FROM_DENIAL"
                   for t in targets):
            continue
        for sub in ast.walk(value):
            if isinstance(sub, ast.Set):
                found |= {e.value for e in sub.elts
                          if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    return found


def t_cleanup_dry_run_lists_duplicates_and_inactive_and_writes_nothing():
    fresh()
    with Clock():
        p = _registry(_row("d00000001", "Pixel 9", days=95, label="Work phone"),
                      _row("d00000002", "Pixel 9", days=90),
                      _row("d00000003", "OnePlus 12", days=3),
                      _row("d00000004", "Old tablet", days=210))
        before = p.read_bytes()
        gate = Gate()
        code, out = D.cleanup({"dry_run": True}, you="pc", gate=gate)
    check("dry run: 200, and the contract's exact shape",
          code == 200 and out.get("ok") is True and out.get("dry_run") is True
          and out.get("total") == 4 and out.get("keep_active_30d") == 1
          and out.get("kept_last_active") is True, (code, out))
    check("dry run: the stale duplicates and the inactive tablet, oldest first, "
          "named the way the device list shows them",
          _cleanup_names(out) == ["Old tablet", "Work phone", "Pixel 9"]
          and [r["last_seen_days"] for r in out["would_remove"]] == [210, 95, 90],
          out.get("would_remove"))
    check("dry run: the device used 3 days ago is kept, and counted as kept",
          "OnePlus 12" not in _cleanup_names(out) and out["keep_active_30d"] == 1)
    check("dry run: it wrote NOTHING and left no copy",
          p.read_bytes() == before
          and not list(p.parent.glob("registry.json.before-cleanup-*")),
          sorted(q.name for q in p.parent.iterdir()))
    check("dry run: it raised no card at all", gate.cards == [],
          gate.cards[0][0] if gate.cards else "no cards")
    bad = [D.cleanup(body, you="pc")[0] for body in
           ({}, {"dry_run": "yes"}, {"dry_run": True, "id": "d00000001"}, [])]
    check("dry run: any other body is refused 400, and nothing is raised",
          bad == [400, 400, 400, 400], bad)


def t_cleanup_keeps_every_device_used_in_the_last_thirty_days():
    fresh()
    with Clock():
        p = _registry(_row("d00000001", "Used 29 days ago", days=29),
                      _row("d00000002", "Used exactly 30 days ago", days=30),
                      _row("d00000003", "Used 31 days ago", days=31),
                      _row("d00000004", "Paired 2 days ago and never polled",
                           days=None, created_days=2),
                      _row("d00000005", "Paired 40 days ago and never polled",
                           days=None, created_days=40))
        code, out = D.cleanup({"dry_run": True}, you="pc", gate=Gate())
        names = _cleanup_names(out)
        check("the 30-day line is the ruling's: 30 days is active, 31 is not",
              "Used 29 days ago" not in names
              and "Used exactly 30 days ago" not in names
              and "Used 31 days ago" in names, names)
        check("a device paired recently counts as used, even before its first poll",
              "Paired 2 days ago and never polled" not in names, names)
        check("a device never polled since it was paired long ago is inactive",
              "Paired 40 days ago and never polled" in names, names)
        check("keep_active_30d counts exactly the three active rows",
              out["keep_active_30d"] == 3 and out["total"] == 5, out)
        check("the two inactive rows are what a cleanup would remove",
              names == ["Paired 40 days ago and never polled", "Used 31 days ago"],
              names)
        # A registry where nothing is removable: the real run is honest about
        # it and raises NO card for an empty list.
        p = _registry(_row("d00000011", "Fresh phone", days=2),
                      _row("d00000012", "Older but active", days=12))
        before = p.read_bytes()
        gate = Gate()
        code, out = D.cleanup({"dry_run": False}, you="pc", gate=gate,
                              spawn=now_spawn)
    check("a real run with nothing to remove: 200 with zeros, and no card",
          code == 200 and out == {"ok": True, "removed": 0, "kept": 2}
          and gate.cards == [], (code, out, gate.cards))
    check("... and it wrote nothing", p.read_bytes() == before)


def t_cleanup_never_lists_the_last_active_or_the_requesting_device():
    fresh()
    with Clock():
        _registry(_row("d00000001", "Newest stale phone", days=100),
                  _row("d00000002", "Older stale phone", days=120),
                  _row("d00000003", "Oldest stale phone", days=140),
                  _row("d00000004", "The asking phone", days=500))
        code, out = D.cleanup({"dry_run": True}, you="d00000004", gate=Gate())
        names = _cleanup_names(out)
        check("the last active device (the newest sighting) is never listed",
              "Newest stale phone" not in names, names)
        check("the device making the request is never listed",
              "The asking phone" not in names, names)
        check("the rest of the stale rows are listed, oldest first",
              names == ["Oldest stale phone", "Older stale phone"], names)
        check("kept_last_active is the ruling's promise, always true",
              out.get("kept_last_active") is True)
        code, out_pc = D.cleanup({"dry_run": True}, you="pc", gate=Gate())
    check("from the PC, the newest device is still kept (only the asker changed)",
          "Newest stale phone" not in _cleanup_names(out_pc), _cleanup_names(out_pc))


def t_cleanup_a_real_run_raises_one_card_and_writes_nothing_until_approved():
    fresh()
    gate = WaitingGate()
    try:
        with Clock():
            p = _registry(_row("d00000001", "Pixel 9", days=200),
                          _row("d00000002", "Pixel 9", days=190),
                          _row("d00000003", "OnePlus 12", days=1))
            before = p.read_bytes()
            code, out = D.cleanup({"dry_run": False}, you="pc", gate=gate,
                                  spawn=_spawn_thread)
            check("the request that raises the card answers 202 while it waits",
                  code == 202 and out.get("ok") is True
                  and out.get("waiting") is True, (code, out))
            check("the card really was raised, and the gate is holding it",
                  gate.entered.wait(5) and len(gate.cards) == 1, len(gate.cards))
            code2, out2 = D.cleanup({"dry_run": False}, you="pc", gate=gate)
            check("a second press while it waits answers 202 and raises NO second card",
                  code2 == 202 and out2.get("waiting") is True
                  and len(gate.cards) == 1, (code2, out2, len(gate.cards)))
            action, detail, prompt = gate.cards[0]
            check("the one card is devices_cleanup, tier ask, listing the rows",
                  action == CLEANUP and detail.get("count") == 2
                  and "these 2 device rows" in prompt
                  and prompt.count("Pixel 9") == 2, (action, prompt))
            check("NOTHING was written or copied while the card waited",
                  p.read_bytes() == before
                  and not list(p.parent.glob("registry.json.before-cleanup-*")))
            gate.verdict = APPROVE
            gate.release.set()
            check("the run finishes once the owner approves",
                  _wait_for(lambda: bool(D._CL_RESULT)))
            code3, out3 = D.cleanup({"dry_run": False}, you="pc", gate=gate)
            check("the first call after the approval collects 200 and the counts",
                  code3 == 200 and out3.get("ok") is True
                  and out3.get("removed") == 2 and out3.get("kept") == 1,
                  (code3, out3))
            check("still exactly ONE card was ever raised", len(gate.cards) == 1)
    finally:
        gate.release.set()
        D._reset_for_tests()


def t_cleanup_an_approved_run_removes_exactly_the_listed_rows_copying_first():
    fresh()
    copies = []
    with Clock():
        p = _registry(_row("d00000001", "Stale one", days=100),
                      _row("d00000002", "Fresh one", days=2),
                      _row("d00000003", "Stale two", days=300),
                      _row("d00000004", "Fresh two", days=20))
        before = p.read_bytes()
        code, plan = D.cleanup({"dry_run": True}, you="pc")
        listed = {(r["name"], r["last_seen_days"]) for r in plan["would_remove"]}
        seen = {}
        real_write = D._write

        def spy(doc):
            seen["copies_at_write"] = [q.name for q in p.parent.glob(
                "registry.json.before-cleanup-*")]
            return real_write(doc)

        D._write = spy
        try:
            first, _raising = D.cleanup({"dry_run": False}, you="pc",
                                        gate=Gate(APPROVE), spawn=now_spawn)
            code, out = D.cleanup({"dry_run": False}, you="pc",
                                  gate=Gate(APPROVE), spawn=now_spawn)
        finally:
            D._write = real_write
        copies = list(p.parent.glob("registry.json.before-cleanup-*"))
    check("the dry run listed the two stale rows, and the real run answers (202, then 200)",
          listed == {("Stale one", 100), ("Stale two", 300)}
          and first == 202 and code == 200 and out.get("ok") is True
          and out.get("removed") == 2 and out.get("kept") == 2,
          (listed, first, code, out))
    check("the registry copy already existed when the registry was written",
          len(seen.get("copies_at_write") or []) == 1, seen)
    check("the copy is the registry exactly as it was before the run",
          len(copies) == 1 and copies[0].read_bytes() == before,
          [q.name for q in copies])
    doc, why = D.load()
    live = [D.row_shown(r) for r in doc["devices"] if not r.get("removed")]
    check("exactly the dry run's rows were removed; the active ones are untouched",
          live == ["Fresh one", "Fresh two"] and not why, (live, why))
    check("a removed row keeps its history and loses its key, approval key and label",
          all(r.get("token_sha256") == "" and r.get("approval_key") is None
              and r.get("label") is None and isinstance(r.get("removed"), int)
              for r in doc["devices"] if r.get("removed")))
    backup_name = copies[0].name if copies else ""
    check("audit: devices.cleaned with the counts and the copy's file name",
          any(e == "devices.cleaned" and d.get("removed") == 2
              and d.get("kept") == 2 and d.get("backup") == backup_name
              for e, d in AUDIT), AUDIT[-3:])
    check("a devices event told both apps to re-read the list",
          ("devices", {}) in EVENTS, EVENTS)


def t_cleanup_a_denied_or_refused_card_changes_nothing_and_reports_it():
    fresh()
    with Clock():
        p = _registry(_row("d00000001", "Stale phone", days=400),
                      _row("d00000002", "Fresh phone", days=1))
        before = p.read_bytes()
        first, _raising = D.cleanup({"dry_run": False}, you="pc",
                                    gate=Gate(DENY), spawn=now_spawn)
        code, out = D.cleanup({"dry_run": False}, you="pc", gate=Gate(DENY),
                              spawn=now_spawn)
        check("a denied card: 202, then 200 with the owner's no and zero removed",
              first == 202 and code == 200 and out.get("ok") is False
              and out.get("denied") is True and out.get("removed") == 0
              and out.get("kept") == 2
              and out.get("error") == D.CLEANUP_WORDS["denied"], (first, code, out))
        check("a denial changed nothing and left no copy",
              p.read_bytes() == before
              and not list(p.parent.glob("registry.json.before-cleanup-*")))
        reason = "the PC could not show the approval card just now"
        gate = Gate(Verdict(False, "ask", "refused", reason))
        first, _raising = D.cleanup({"dry_run": False}, you="pc", gate=gate,
                                    spawn=now_spawn)
        code, out = D.cleanup({"dry_run": False}, you="pc", gate=gate,
                              spawn=now_spawn)
        check("a refusal returns the gate's own words, and nothing changed",
              first == 202 and code == 200 and out.get("refused") is True
              and out.get("error") == reason and out.get("removed") == 0
              and p.read_bytes() == before, (first, code, out))
        failing = Gate()

        def boom(*_a, **_k):
            raise RuntimeError("boom")

        failing.verdict = boom
        first, _raising = D.cleanup({"dry_run": False}, you="pc", gate=failing,
                                    spawn=now_spawn)
        code, out = D.cleanup({"dry_run": False}, you="pc", gate=Gate(),
                              spawn=now_spawn)
        check("a gate that fails: refused, nothing removed, no traceback on the wire",
              first == 202 and code == 200 and out.get("refused") is True
              and "RuntimeError" in (out.get("error") or "")
              and out.get("removed") == 0 and p.read_bytes() == before,
              (first, code, out))
        keep = fw.action_tier
        fw.action_tier = lambda a: "auto"
        try:
            code, out = D.cleanup({"dry_run": False}, you="pc", gate=Gate(),
                                  spawn=now_spawn)
        finally:
            fw.action_tier = keep
        check("a looser tier line is refused rather than run cardless",
              code == 503 and "is tier 'auto'" in (out.get("error") or "")
              and out.get("removed") is None and p.read_bytes() == before,
              (code, out))


def t_the_cleanup_gate_rows_page_words_and_settings():
    # The ROW lives in the published base `jarvis-backend/jarvis_gate.py` (the
    # ruling of 2026-11-14: a new gate row is a base + repair-tool change, never
    # a new patch). `_stack.stand_in` shows the patched tree as TEXT with gap
    # markers where a hunk could not be replayed, so it is read for presence
    # only - anything that must PARSE is read from the published base itself.
    gate_text = (REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8")
    risk = _gate_table(gate_text, "_RISK").get(CLEANUP)
    check("devices_cleanup: a _RISK row, local and reversible",
          isinstance(risk, tuple) and risk[:2] == ("yes", "local"), risk)
    check("... whose words say a copy is written first and nothing leaves this PC",
          isinstance(risk, tuple) and "copy of the device list" in risk[2]
          and "nothing leaves this PC" in risk[2], risk)
    check("... and that the newest and recently-used devices are never removed",
          isinstance(risk, tuple) and "last 30 days" in risk[2]
          and "newest device" in risk[2], risk)
    denial = _denial_actions(gate_text)
    check("a no is not a standing rule (_NO_RULE_FROM_DENIAL)",
          CLEANUP in denial, sorted(denial)[-5:])
    spec = importlib.util.spec_from_file_location(
        "repair_tool_for_devices_test",
        REPO / "tools" / "repair_live_backend_gaps.py")
    repair_tool = importlib.util.module_from_spec(spec)
    sys.modules["repair_tool_for_devices_test"] = repair_tool
    spec.loader.exec_module(repair_tool)
    repair = repair_tool.REPAIRS.get("devices-cleanup")
    check("the live-install carrier is the repair tool, not a new patch",
          repair is not None
          and f'"{CLEANUP}": ("yes", "local"' in repair.probes,
          repair.probes if repair is not None else None)
    import jarvis_card_words as W
    check("the card has a written title", CLEANUP in W.TITLES, W.TITLES.get(CLEANUP))
    check("... and a short summary of its own", CLEANUP in W.SUMMARY,
          W.SUMMARY.get(CLEANUP))
    import jarvis_asks_first as AF
    ids = [x for _title, rows in AF.GROUPS for x in rows]
    check("it is on the What asks first page, always asks and is never loosened",
          CLEANUP in ids and CLEANUP in AF.HARD_LIMITS and CLEANUP in AF.MUST_ASK
          and CLEANUP not in AF.SWITCHABLE)
    cfg = tomllib.loads((HERE / "rebuilt" / "jarvis-framework.toml")
                        .read_text(encoding="utf-8"))
    check("the shipped settings copy carries it as \"ask\"",
          cfg.get("autonomy", {}).get("tiers", {}).get(CLEANUP) == "ask",
          cfg.get("autonomy", {}).get("tiers", {}).get(CLEANUP))
    patched = [p.name for p in sorted(HERE.glob("*.patch"))
               if CLEANUP in p.read_text(encoding="utf-8")]
    check("no patch carries the gate rows - they are base file + repair tool",
          patched == [], patched)


def t_the_cleanup_route_is_installed_and_documented_in_parity_and_the_api():
    fresh()
    D._ARMED = False

    class H(FakeHandler):
        pass

    D.install(H, origin_ok=lambda h: True, token_ok=Original(),
              read_body=lambda h: h.body)
    try:
        with Clock():
            _registry(_row("d00000001", "Stale phone", days=200),
                      _row("d00000002", "Fresh phone", days=1))
            h = H("/api/devices/cleanup", token=SHARED, peer="127.0.0.1",
                  body={"dry_run": True})
            h.do_POST()
            bad = H("/api/devices/cleanup", token=SHARED, peer="127.0.0.1",
                    body={"dry_run": "sometimes"})
            bad.do_POST()
    finally:
        D._ARMED = False
    code, out = h.sent[-1]
    check("the module's own install() serves the route: 200 dry run",
          code == 200 and out.get("dry_run") is True
          and out.get("total") == 2, h.sent)
    check("... and an invalid body through the route is 400",
          bad.sent[-1][0] == 400, bad.sent)
    spec = importlib.util.spec_from_file_location(
        "parity_for_devices_test", REPO / "tools" / "check_parity.py")
    parity = importlib.util.module_from_spec(spec)
    sys.modules["parity_for_devices_test"] = parity
    spec.loader.exec_module(parity)
    entry = parity.CLASSIFICATION.get("/api/devices/cleanup")
    check("check_parity.py classifies POST /api/devices/cleanup", entry is not None,
          entry)
    check("... as ported: the desktop's Settings button and, since the owner's "
          "yes of 2026-12-13, the phone's Settings -> Devices both call it",
          bool(entry) and entry[0] == "ported" and len(entry) > 1
          and bool(entry[1].strip()), entry)
    pending = parity.PENDING_CLIENTS.get("/api/devices/cleanup")
    check("... and main's PENDING_CLIENTS line for it is gone: a backend-first "
          "route must not stay pending after its first client lands",
          pending is None, pending)
    doc = (REPO / "docs" / "JARVIS-API.md").read_text(encoding="utf-8")
    start = doc.find("## 231.")
    block = doc[start:] if start >= 0 else ""
    check("docs/JARVIS-API.md has section 231 for it", start >= 0)
    check("... documenting the route and the dry run's contract fields",
          "/api/devices/cleanup" in block
          and all(f in block for f in ('"keep_active_30d"', '"would_remove"',
                                       '"kept_last_active"', '"dry_run": true')),
          block[:120])
    check("... the real run's two answers, the card and the registry copy",
          "202" in block and CLEANUP in block and "before-cleanup-" in block)


def t_the_device_module_is_one_file_on_both_sides():
    repo = (HERE / "jarvis_devices.py").read_bytes()
    base = (REPO / "jarvis-backend" / "jarvis_devices.py").read_bytes()
    check("backend/jarvis_devices.py and jarvis-backend/jarvis_devices.py "
          "are byte-identical", repo == base)
    check("... and both carry the cleanup route (the published copy is not stale)",
          b"/api/devices/cleanup" in repo and b"/api/devices/cleanup" in base)
    for name in ("jarvis_card_words.py", "jarvis_asks_first.py"):
        check(f"{name}: the two copies are byte-identical",
              (HERE / name).read_bytes()
              == (REPO / "jarvis-backend" / name).read_bytes())
    check("jarvis-framework.toml: the two copies are byte-identical",
          (HERE / "rebuilt" / "jarvis-framework.toml").read_bytes()
          == (REPO / "jarvis-backend" / "jarvis-framework.toml").read_bytes())


def t_every_annotation_in_this_module_can_be_resolved():
    """A4 of the 2026-10-07 backend audit: `key_card_text` writes
    `Optional[Sequence[str]]` in its signature, but the module imported only
    `Callable, Optional` from `typing`. `from __future__ import annotations`
    keeps the module import-safe, so nothing noticed - until anything resolves
    the annotations, which raised `NameError: name 'Sequence' is not defined`.

    Nothing in this repository calls `get_type_hints()`, so the defect was
    latent rather than live. This check is what keeps it from becoming live the
    day a tool, a doc generator or a test does resolve them: it walks every
    function this module defines, not just the one the audit happened to name.
    """
    unresolved = []
    for name, obj in vars(D).items():
        if name.startswith("_") or not callable(obj):
            continue
        if getattr(obj, "__module__", "") != D.__name__:
            continue
        try:
            typing.get_type_hints(obj)
        except NameError as exc:
            unresolved.append(f"{name}: {exc}")
        except Exception:
            # A signature that cannot be resolved for some other reason is not
            # this check's business.
            pass
    check("every annotation in jarvis_devices resolves to a real name",
          not unresolved, unresolved)
    check("CONTROL: the function the audit named is one of them",
          callable(getattr(D, "key_card_text", None)), "key_card_text is gone")


def t_per_phone_abilities():
    """The per-phone abilities page (2026-12-11): every ability is ON until the
    owner switches it OFF on the PC; a switched-off one is refused for that
    phone only, with a 403 that says why (never the 401 that means "bad key")."""
    fresh()
    with Clock():
        dev, token, _ = pair()
        other, other_token, _ = pair(name="Spare phone")
    ids = [a["id"] for a in D.abilities_view({})]
    check("every ability is on in a fresh row", all(a["on"] for a in D.abilities_view({})), ids)
    v = D.devices_view(you="pc", here=True, armed=lambda: True)
    mine = next(r for r in v["devices"] if r["id"] == dev)
    check("GET /api/devices carries each phone's abilities, all on",
          len(mine["abilities"]) == len(D.ABILITIES) and all(a["on"] for a in mine["abilities"]), mine)
    check("... and the PC's own row carries none",
          "abilities" not in next(r for r in v["devices"] if r["id"] == "pc"))
    check("the view says whether this caller may change them",
          v["can_set_abilities"] is True
          and D.devices_view(you=dev, here=False, armed=lambda: True)["can_set_abilities"] is False)

    check("paths: the route and below match, a lookalike does not",
          D.ability_for_path("/api/media") == "media"
          and D.ability_for_path("/api/media/control") == "media"
          and D.ability_for_path("/api/media/control?x=1") == "media"
          and D.ability_for_path("/api/mediaX") is None
          and D.ability_for_path("/api/upload/begin") == "upload"
          and D.ability_for_path("/api/files/download?id=1") == "receive_files"
          and D.ability_for_path("/api/chat") is None)

    check("a phone cannot change its own abilities (this PC only, 403)",
          D.set_ability({"id": dev, "ability": "media", "on": False}, here=False)[0] == 403)
    for body, code in (({"id": dev, "ability": "media"}, 400),
                       ({"id": dev, "ability": "media", "on": "no"}, 400),
                       ({"id": dev, "ability": "nope", "on": False}, 400),
                       ({"id": "pc", "ability": "media", "on": False}, 400),
                       ({"id": "d00000000", "ability": "media", "on": False}, 404)):
        check(f"bad request refused: {body}", D.set_ability(body, here=True)[0] == code)

    code, out = D.set_ability({"id": dev, "ability": "media", "on": False}, here=True)
    check("switching one off answers with the new list and a sentence",
          code == 200 and out["on"] is False and "no longer" in out["said"]
          and not next(a for a in out["abilities"] if a["id"] == "media")["on"], out)

    ok = D.wrap_token_ok(Original())
    h = FakeHandler(path="/api/media/control", token=token, peer=MESH)
    check("the switched-off route is refused for that phone", ok(h) is False)
    h._send(401, {"ok": False, "error": "no"})
    check("... as a 423 that names the ability, never a 401 or 403",
          h.sent[-1][0] == 423 and h.sent[-1][1]["reason"] == "ability_off"
          and h.sent[-1][1]["ability"] == "media" and "key" not in h.sent[-1][1], h.sent[-1])
    check("another route of the same phone still works",
          ok(FakeHandler(path="/api/chat", token=token, peer=MESH)) is True)
    check("another ability of the same phone still works",
          ok(FakeHandler(path="/api/upload/begin", token=token, peer=MESH)) is True)
    check("the OTHER phone keeps the switched-off route",
          ok(FakeHandler(path="/api/media/control", token=other_token, peer=MESH)) is True)
    check("the PC itself is never narrowed",
          ok(FakeHandler(path="/api/media/control", token=SHARED, peer="127.0.0.1")) is True)

    row = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"][0]
    check("the registry holds only the ids that are off", row["abilities_off"] == ["media"], row)
    D.set_ability({"id": dev, "ability": "media", "on": False}, here=True)
    row = json.loads(D.registry_path().read_text(encoding="utf-8"))["devices"][0]
    check("switching off twice does not list it twice", row["abilities_off"] == ["media"], row)
    check("switching back on works at once",
          D.set_ability({"id": dev, "ability": "media", "on": True}, here=True)[0] == 200
          and ok(FakeHandler(path="/api/media/control", token=token, peer=MESH)) is True)
    check("the audit line names ids only",
          any(e[0] == "devices.ability" and set(e[1]) == {"id", "ability", "on"} for e in AUDIT), AUDIT)

    # Removing a device and pairing it again starts from everything on.
    D.set_ability({"id": dev, "ability": "upload", "on": False}, here=True)
    D.remove({"id": dev}, you="pc")
    with Clock():
        dev2, token2, _ = pair()
    check("a re-paired phone starts with everything on",
          all(a["on"] for a in next(r for r in D.devices_view(you="pc", here=True, armed=lambda: True)["devices"]
                                    if r["id"] == dev2)["abilities"]))

    # A hand-edited row.
    p = D.registry_path()
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["devices"][-1]["abilities_off"] = ["media", "from_the_future"]
    p.write_text(json.dumps(doc), encoding="utf-8")
    D._reset_for_tests()
    check("an id this build does not know is ignored, not an error",
          D.load()[1] == "" and [a["id"] for a in D.abilities_view(doc["devices"][-1]) if not a["on"]] == ["media"])
    doc["devices"][-1]["abilities_off"] = "media"
    p.write_text(json.dumps(doc), encoding="utf-8")
    D._reset_for_tests()
    check("a malformed list is a broken registry, like a malformed label", D.load()[1] != "")


def t_battery_both_ways():
    """Battery both ways (2026-12-12): a paired phone reports its own level, the
    PC shows it on that phone's row, and a phone can ask for the PC's. A number
    and a yes/no only, memory only, and each direction is a per-phone switch."""
    fresh()
    with Clock() as clock:
        dev, token, _ = pair()
        other, other_token, _ = pair(name="Spare phone")
        check("only a device key can report", D.set_battery({"percent": 5, "charging": False}, you="pc")[0] == 400
              and D.set_battery({"percent": 5, "charging": False}, you="shared")[0] == 400)
        for body in ({"percent": 101, "charging": False}, {"percent": -1, "charging": False},
                     {"percent": 50.5, "charging": False}, {"percent": True, "charging": False},
                     {"percent": "50", "charging": False}, {"percent": 50, "charging": "yes"},
                     {"percent": 50}, {"percent": 50, "charging": False, "name": "x"}, [], None):
            check(f"refused: {body}", D.set_battery(body, you=dev)[0] == 400)
        check("a good report is taken", D.set_battery({"percent": 83, "charging": True}, you=dev) == (200, {"ok": True}))
        EVENTS.clear()
        D.set_battery({"percent": 83, "charging": True}, you=dev)
        check("the same reading again raises no event", not EVENTS, EVENTS)
        D.set_battery({"percent": 82, "charging": False}, you=dev)
        check("a changed reading does", len(EVENTS) == 1, EVENTS)
        v = D.devices_view(you="pc", here=True, armed=lambda: True)
        mine = next(r for r in v["devices"] if r["id"] == dev)
        check("the phone's row carries its battery, and nothing else is in it",
              set(mine["battery"]) == {"percent", "charging", "at"} and mine["battery"]["percent"] == 82
              and mine["battery"]["charging"] is False, mine)
        check("a phone that never reported has no battery key",
              "battery" not in next(r for r in v["devices"] if r["id"] == other))
        check("... and the PC row has none", "battery" not in next(r for r in v["devices"] if r["id"] == "pc"))
        text = D.registry_path().read_text(encoding="utf-8")
        check("the reading is never written to the registry", "percent" not in text and "battery" not in text and "charging" not in text)
        check("a reading is not written to the audit log", not any("battery" in str(e) for e in AUDIT), AUDIT)
        clock.tick(D.BATTERY_FRESH_S + 5)
        check("an old reading is not shown as current",
              "battery" not in next(r for r in D.devices_view(you="pc", here=True, armed=lambda: True)["devices"]
                                    if r["id"] == dev))
    ok = D.wrap_token_ok(Original())
    check("the report route belongs to the 'battery' switch",
          D.ability_for_path("/api/devices/battery") == "battery"
          and D.ability_for_path("/api/pc/battery") == "pc_battery"
          and D.ability_for_path("/api/devices") is None)
    D.set_ability({"id": dev, "ability": "battery", "on": False}, here=True)
    h = FakeHandler(path="/api/devices/battery", token=token, peer=MESH)
    check("with 'battery' off, that phone's report is refused (423)", ok(h) is False
          and (h._send(401, {"ok": False}), h.sent[-1][0])[1] == 423)
    check("... and the other phone can still report",
          ok(FakeHandler(path="/api/devices/battery", token=other_token, peer=MESH)) is True)
    check("... and the same phone can still ask for the PC's",
          ok(FakeHandler(path="/api/pc/battery", token=token, peer=MESH)) is True)
    D.set_ability({"id": dev, "ability": "pc_battery", "on": False}, here=True)
    check("with 'pc_battery' off, asking for the PC's is refused",
          ok(FakeHandler(path="/api/pc/battery", token=token, peer=MESH)) is False)

    keep = D.PC_BATTERY_READER
    try:
        D.PC_BATTERY_READER = lambda: None
        check("a PC with no battery says so, as an answer", D.pc_battery() == (200, {"ok": True, "present": False}))
        D.PC_BATTERY_READER = lambda: {"percent": 64, "charging": True}
        code, out = D.pc_battery()
        check("a PC with one says how full and whether it charges",
              code == 200 and out["present"] is True and out["percent"] == 64 and out["charging"] is True
              and set(out) == {"ok", "present", "percent", "charging", "at"}, out)
        def boom():
            raise OSError("no")
        D.PC_BATTERY_READER = boom
        check("a reader that fails reads as no battery", D.pc_battery()[1]["present"] is False)
    finally:
        D.PC_BATTERY_READER = keep
    check("this machine's reader never raises", D._read_pc_battery() is None or isinstance(D._read_pc_battery(), dict))

    code, _ = D.remove({"id": dev}, you="pc")
    check("removing a phone forgets its reading", D.battery_of(dev) is None and code == 200)


def t_clipboard_push_one_button():
    """One-button clipboard push (2026-12-12): text moves only when a button is
    pressed, lands in a holding slot (never in the other device's clipboard),
    stays in memory, and never reaches the audit log as text."""
    fresh()
    with Clock() as clock:
        dev, token, _ = pair(name="Garden phone")
        other, other_token, _ = pair(name="Spare phone")
        check("the PC itself cannot 'push' as a phone",
              D.clip_push({"text": "hi"}, you="pc")[0] == 400 and D.clip_push({"text": "hi"}, you="shared")[0] == 400)
        for body in ({}, {"text": ""}, {"text": "   \n"}, {"text": 5}, {"text": "a", "x": 1}, None,
                     {"text": "a\x00b"}, {"text": "x" * (D.CLIP_MAX + 1)}):
            check(f"refused: {str(body)[:40]}", D.clip_push(body, you=dev)[0] == 400)
        check("the longest allowed text is taken", D.clip_push({"text": "x" * D.CLIP_MAX}, you=dev)[0] == 200)
        EVENTS.clear()
        code, out = D.clip_push({"text": "secret-pass-123"}, you=dev)
        check("a phone's push is taken", (code, out) == (200, {"ok": True, "chars": 15}), out)
        check("... and says a change happened", len(EVENTS) == 1, EVENTS)
        check("the audit line has an id and a length, never the text",
              any(e[0] == "devices.clip_push" and e[1] == {"id": dev, "chars": 15} for e in AUDIT)
              and not any("secret-pass" in str(e) for e in AUDIT), AUDIT)
        check("nothing about it is written to disk",
              "secret-pass" not in D.registry_path().read_text(encoding="utf-8"))
        check("only the PC may read what the phone sent", D.clip_held(here=False)[0] == 403)
        code, held = D.clip_held(here=True)
        check("the PC reads it, with who sent it and how long it stays",
              held["has"] is True and held["text"] == "secret-pass-123" and held["chars"] == 15
              and held["from"] == "Garden phone" and 0 < held["expires_in"] <= D.CLIP_TTL_S, held)
        check("the phone's own inbox is separate and empty", D.clip_inbox()[1] == {"ok": True, "has": False})

        check("the PC's send needs the PC", D.clip_send({"text": "hello phone"}, here=False)[0] == 403)
        check("the PC's send is checked like the phone's", D.clip_send({"text": ""}, here=True)[0] == 400)
        check("the PC's send is taken", D.clip_send({"text": "hello phone"}, here=True) == (200, {"ok": True, "chars": 11}))
        inbox = D.clip_inbox()[1]
        check("the phone's inbox now holds it", inbox["has"] and inbox["text"] == "hello phone", inbox)
        check("a phone may clear what was sent to it",
              D.clip_clear({"which": "to_phone"}, here=False) == (200, {"ok": True}) and D.clip_inbox()[1]["has"] is False)
        check("a phone may NOT clear what it sent (the PC's to keep)",
              D.clip_clear({"which": "from_phone"}, here=False)[0] == 403 and D.clip_held(here=True)[1]["has"])
        check("the PC may", D.clip_clear({"which": "from_phone"}, here=True)[0] == 200 and not D.clip_held(here=True)[1]["has"])
        check("a bad clear is refused", D.clip_clear({"which": "all"}, here=True)[0] == 400
              and D.clip_clear({}, here=True)[0] == 400)

        D.clip_push({"text": "old"}, you=dev)
        clock.tick(D.CLIP_TTL_S + 5)
        check("a held text is forgotten after ten minutes", not D.clip_held(here=True)[1]["has"])
    check("a restart-style reset forgets both slots",
          (D.clip_send({"text": "x"}, here=True), D._reset_for_tests(), D.clip_inbox()[1]["has"])[2] is False)

    ok = D.wrap_token_ok(Original())
    check("the routes belong to their switches",
          D.ability_for_path("/api/clip/push") == "clip_send" and D.ability_for_path("/api/clip/inbox") == "clip_receive"
          and D.ability_for_path("/api/clip/clear") == "clip_receive" and D.ability_for_path("/api/clip/held") is None)
    D.set_ability({"id": dev, "ability": "clip_send", "on": False}, here=True)
    check("with clip_send off that phone cannot push",
          ok(FakeHandler(path="/api/clip/push", token=token, peer=MESH)) is False)
    check("... the other phone still can", ok(FakeHandler(path="/api/clip/push", token=other_token, peer=MESH)) is True)
    check("... and that phone can still receive", ok(FakeHandler(path="/api/clip/inbox", token=token, peer=MESH)) is True)
    D.set_ability({"id": dev, "ability": "clip_receive", "on": False}, here=True)
    check("with clip_receive off it cannot read the inbox",
          ok(FakeHandler(path="/api/clip/inbox", token=token, peer=MESH)) is False)
    check("the PC's own reads are never narrowed",
          ok(FakeHandler(path="/api/clip/held", token=SHARED, peer="127.0.0.1")) is True)


def main() -> int:
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
