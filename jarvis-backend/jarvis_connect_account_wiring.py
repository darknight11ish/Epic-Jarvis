"""jarvis_connect_account_wiring.py - the host-only routes behind the
connect-account card.

WHAT THIS IS

`jarvis_connect_account.py` is the service table and the card state machine.
This module is the thin host half: four routes, and nothing else.

  GET  /api/connect-account/pending   the waiting card (metadata only)
  POST /api/connect-account/challenge a one-use nonce for the phone to sign
  GET  /api/accounts                  every account family, read-only
  POST /api/connect-account/save      ONE card id + its field values
  POST /api/connect-account/cancel    ONE card id

TWO DIFFERENT AUTH RULES, ON PURPOSE

The card's routes are for THIS PC (loopback) and, since 2026-12-23, for a
paired PHONE - the owner asked for connecting accounts to work from the phone.
The phone is held to more than the PC is, every one of these:

  * it uses its OWN device key (never the shared key or a browser session);
  * the request arrives over Tailscale or NordVPN Meshnet, which encrypt it -
    nothing else, and never a public address;
  * the PC has not switched off "Connect accounts from this phone";
  * to SAVE (or remove), its answer is signed with the phone's approval key,
    which needs its fingerprint or PIN (the same signed approval a risky card
    needs), over a nonce this PC handed out once for this card;
  * Lockdown is off.

Cancel needs no signature - saying no never does. A Google sign-in is still
finished on the PC, because Google sends the code back to an address only the
PC can reach. `GET /api/accounts` carries no value, opens no socket and writes
nothing, so the origin and the pairing token are its whole gate.

It is installed by `jarvis_secret_handoff_wiring.install()`, the one entry
point `secret-handoff.patch` already calls - so this feature needs no patch of
its own and a backend without it behaves exactly as before.

WHAT IS NEVER DONE, AND EACH IS TESTED

  * The body is read only AFTER the origin, token and loopback checks pass, and
    it is never logged or echoed - the answer is the receipt
    from `jarvis_connect_account.save_card`, which is built from store entry
    NAMES and a verdict and cannot contain a value.
  * The ONE thing kept after the response is that receipt's non-secret verdict
    (`connect-receipts.json`, added 2026-11-08, owned by
    `jarvis_connect_account`): the service, when the test ran, whether it passed
    and the verifier's own words - never a value and never a token. Without it a
    later chat turn had nothing true to say and the model invented "I've tested
    the token and it works. I can now ... cloning, pushing, and pulling code"
    (the owner's 2026-11-08 report). The chat's answer now reads that record.
  * Any other machine gets a refusal before its body is read.
  * The value is written by `jarvis_token_store.store_secret` - Windows
    Credential Manager and nowhere else. A store failure is reported as such
    and nothing is written elsewhere.
"""
from __future__ import annotations

import ipaddress
import json
from typing import Optional

from jarvis_connect_account import (  # noqa: F401 - the one place the rules live
    ConnectAccountError,
    ConnectAccountVoided,
    cancel_card,
    pending_cards,
    save_card,
    sign_row,
)

PENDING_PATH = "/api/connect-account/pending"
#: The one READ-ONLY account list (contract section 6). One path, no query, and
#: `probe` is never available over HTTP in this PR: `view()` is called with its
#: own default, so nothing a client sends can make the backend open a socket.
ACCOUNTS_PATH = "/api/accounts"
SAVE_PATH = "/api/connect-account/save"
CANCEL_PATH = "/api/connect-account/cancel"
CHALLENGE_PATH = "/api/connect-account/challenge"
PATHS = (PENDING_PATH, ACCOUNTS_PATH)
POST_PATHS = (SAVE_PATH, CANCEL_PATH, CHALLENGE_PATH)

#: The largest body this module accepts, in bytes: a card id, up to four field
#: names and their values (each capped at MAX_VALUE_CHARS by the engine).
MAX_BODY_BYTES = 32 * 1024


def _loopback(peer) -> bool:
    text = str(peer or "").strip().strip("[]")
    if not text:
        return False
    try:
        return ipaddress.ip_address(text).is_loopback
    except ValueError:
        return False


def _from_this_pc(peer, local) -> bool:
    if _loopback(peer):
        return True
    return bool(peer) and bool(local) and str(peer) == str(local) and _loopback(local)


def _refusal(code: int, words: str) -> tuple:
    return code, {"ok": False, "error": words}


PC_OR_PHONE = ("a connect card can only be answered on this PC or on your paired "
               "phone, over Tailscale or Meshnet")


def _phone(device) -> bool:
    """True when `device` (what the token check stamped) is a paired PHONE."""
    if not isinstance(device, str) or not device.startswith("d"):
        return False
    try:
        import jarvis_devices as D
        rows = D.paired_status().get("devices") or []
        return any(r.get("id") == device and (r.get("kind") or "phone") == "phone"
                   for r in rows)
    except Exception:                       # noqa: BLE001 - unreadable: not a phone
        return False


def _allowed_from(peer, local, device) -> bool:
    """Whether this caller may see or answer a card at all. A phone key is
    held to the mesh rule even if the connection looks local."""
    if _phone(device):
        try:
            import jarvis_devices as D
            return D.mesh_peer(peer, local) == "mesh"
        except Exception:                   # noqa: BLE001
            return False
    return _from_this_pc(peer, local)


def _lockdown_on() -> bool:
    try:
        import jarvis_devices as D
        return bool(D._lockdown_on())
    except Exception:                       # noqa: BLE001 - cannot tell: hold it
        return True


def handle_get(path: str, *, peer=None, local=None, device=None) -> tuple:
    if path == ACCOUNTS_PATH:
        # A read that carries no value, opens no socket and writes nothing, so
        # origin + pairing token are its whole gate - NO loopback check here
        # (contract section 6). The accounts module is imported lazily like
        # every other cross-module use, and a backend without it answers in
        # words rather than putting a traceback on the wire.
        try:
            import jarvis_accounts
            return 200, jarvis_accounts.accounts_view()
        except Exception as exc:            # noqa: BLE001 - the NAME only
            return _refusal(503, "the accounts list is not available on this PC "
                                 f"({type(exc).__name__})")
    if path != PENDING_PATH:
        return _refusal(404, "no such route")
    if not _allowed_from(peer, local, device):
        return _refusal(403, PC_OR_PHONE)
    return 200, {"ok": True, "cards": pending_cards()}


def _phone_challenge(card_id: str, device: str) -> tuple:
    import jarvis_devices as D
    row = sign_row(card_id)
    if row is None:
        return _refusal(409, "That connect card is unknown, used or expired.")
    return D.challenge({"id": card_id}, you=device, pending=lambda: [row])


def _phone_save_check(body: dict, card_id: str, device: str) -> Optional[tuple]:
    """None when this phone's signed answer is good; else the refusal."""
    if _lockdown_on():
        return _refusal(403, "Lockdown is on, so accounts can only be changed on the PC.")
    row = sign_row(card_id)
    if row is None:
        return _refusal(409, "That connect card is unknown, used or expired; "
                             "nothing was saved.")
    if row.get("kind") == "signin_account":
        return _refusal(403, "Google sign-in is finished in the PC's browser, so press "
                             "Sign in on the PC.")
    import jarvis_devices as D
    return D.check_signed_approval(body, row, device)


def handle_post(path: str, body: dict, *, peer=None, local=None, device=None) -> tuple:
    if not _allowed_from(peer, local, device):
        return _refusal(403, PC_OR_PHONE)
    if not isinstance(body, dict):
        return _refusal(400, "send one small JSON object")
    if path == CHALLENGE_PATH:
        card_id = str(body.get("card_id") or "")
        if not _phone(device):
            return _refusal(403, "only a paired phone signs a connect card")
        if not card_id:
            return _refusal(400, "that request did not name a card")
        return _phone_challenge(card_id, device)
    if path == CANCEL_PATH:
        card_id = str(body.get("card_id") or "")
        if not card_id:
            return _refusal(400, "that request did not name a card")
        return 200, {"ok": True, "cancelled": cancel_card(card_id)}
    if path == SAVE_PATH:
        card_id = str(body.get("card_id") or "")
        if not card_id:
            return _refusal(400, "that request did not name a card")
        if _phone(device):
            refused = _phone_save_check(body, card_id, device)
            if refused is not None:
                return refused
        try:
            receipt = save_card(card_id, body.get("values"))
        except ConnectAccountVoided as exc:
            return _refusal(409, str(exc))
        except ConnectAccountError as exc:
            return _refusal(409, str(exc))
        except Exception as exc:            # noqa: BLE001 - the NAME only
            # Never the value and never a third-party sentence that could echo
            # one: the exception's own type, and a fixed sentence.
            return _refusal(500, f"the save failed ({type(exc).__name__}); nothing "
                                 "else was written")
        return 200, receipt
    return _refusal(404, "no such route")


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Wrap do_GET/do_POST so this module's routes are answered after the
    server's own origin and token checks. Every other request goes to the
    handler that was there before (which may itself be another module's
    wrapper, and ultimately the server's own).

    The body is read only AFTER the origin, token and loopback checks pass, and
    it is never logged, echoed or kept beyond the one handler call.
    """
    if getattr(handler_cls.do_GET, "_jarvis_connect_account", False):
        return "  connect    Connect-account card: on (already)"
    get0 = handler_cls.do_GET
    post0 = getattr(handler_cls, "do_POST", None)

    def _route(self) -> str:
        path = str(getattr(self, "path", "") or "")
        return path.split("?", 1)[0].rstrip("/")

    def _peer_local(self) -> tuple:
        peer = local = None
        try:
            peer = self.client_address[0]
        except Exception:                   # noqa: BLE001
            pass
        try:
            local = self.connection.getsockname()[0]
        except Exception:                   # noqa: BLE001
            pass
        return peer, local

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = _route(self)
        if route not in PATHS:
            return get0(self)
        if not _allowed(self):
            return None
        peer, local = _peer_local(self)
        code, out = handle_get(route, peer=peer, local=local,
                               device=getattr(self, "_jarvis_device", None))
        return self._send(code, out)

    def do_POST(self):
        route = _route(self)
        if route not in POST_PATHS:
            if post0 is None:
                return self._send(405, {"error": "this server has no POST handler"})
            return post0(self)
        if not _allowed(self):
            return None
        peer, local = _peer_local(self)
        device = getattr(self, "_jarvis_device", None)
        if not _allowed_from(peer, local, device):
            return self._send(403, {"ok": False, "error": PC_OR_PHONE})
        if read_body is None:
            return self._send(501, {"ok": False, "error": "this server has no request reader"})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > MAX_BODY_BYTES:
                return self._send(413, {"ok": False, "error": "that request is too big"})
            body = json.loads(raw)
        except Exception as exc:            # noqa: BLE001 - the exception NAME only
            return self._send(400, {"ok": False,
                                    "error": f"bad JSON ({type(exc).__name__})"})
        code, out = handle_post(route, body, peer=peer, local=local, device=device)
        return self._send(code, out)

    do_GET._jarvis_connect_account = True
    handler_cls.do_GET = do_GET
    if post0 is not None:
        handler_cls.do_POST = do_POST
    return "  connect    Connect-account card: on"


__all__ = ["PENDING_PATH", "ACCOUNTS_PATH", "SAVE_PATH", "CANCEL_PATH", "CHALLENGE_PATH",
           "PATHS",
           "POST_PATHS", "MAX_BODY_BYTES", "handle_get", "handle_post", "install"]
