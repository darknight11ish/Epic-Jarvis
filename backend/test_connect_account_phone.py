"""Connecting an account from the phone (2026-12-23).

The connect card was PC-only. The owner asked for it on the phone too, so the
PC's routes now answer a paired phone as well - but only over Tailscale or
Meshnet, only with the phone's own key, and a save or remove only with an
answer signed by the phone's approval key (its fingerprint or PIN). These
checks hold each of those, and that the value still reaches nothing but
Windows Credential Manager (a fake one here).

The signing checks need the `cryptography` package; without it they are
reported as not run.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-connect-phone-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["OPENJARVIS_HOME"] = str(_TMP / "home")
os.environ["JARVIS_HOME"] = str(_TMP / "home")
(_TMP / "config").mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_connect_account as C  # noqa: E402
import jarvis_connect_account_wiring as W  # noqa: E402
import jarvis_devices as D  # noqa: E402
import jarvis_token_store as TS  # noqa: E402

FAILED, PASSED = [], []
PHONE = "d0123abcd"
LAPTOP = "d0123abce"
MESH = dict(peer="100.101.1.2", local="100.101.1.1")
CANARY = "ghp_canary-9d41f7-do-not-print"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" +
          (f"\n        {detail}" if detail and not cond else ""))


class Store:
    def __init__(self):
        self.value = None

    def read(self):
        return self.value

    def write(self, value):
        self.value = value

    def delete(self):
        had, self.value = self.value is not None, None
        return had


SHELF: dict = {}
TS._STORE_FACTORY = lambda target: SHELF.setdefault(target, Store())
C._REQUEST = lambda method, url, **kw: (200, "")
D.paired_status = lambda: {"devices": [{"id": PHONE, "kind": "phone"},
                                       {"id": LAPTOP, "kind": "laptop"}],
                           "readable": True}
LOCKDOWN = [False]
D._lockdown_on = lambda: LOCKDOWN[0]

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    KEY = ec.generate_private_key(ec.SECP256R1())
    SPKI = D._b64u(KEY.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
except Exception:                                   # noqa: BLE001
    KEY, SPKI = None, None
D.approval_key_of = lambda device: SPKI if device == PHONE else None


def card():
    C.reset_for_tests()
    SHELF.clear()
    return C.raise_card("github")


def stored() -> bool:
    return any(s.value for s in SHELF.values())


def signed(card_id: str, *, tamper: bool = False) -> dict:
    code, got = W.handle_post(W.CHALLENGE_PATH, {"card_id": card_id}, device=PHONE, **MESH)
    assert code == 200, (code, got)
    row = C.sign_row(card_id)
    assert got["words_sha256"] == D.words_sha256(row)
    message = D.sign_message(card_id, row["action"], got["nonce"], got["words_sha256"])
    if tamper:
        message += b"x"
    sig = D._b64u(KEY.sign(message, ec.ECDSA(hashes.SHA256())))
    return {"device": PHONE, "nonce": got["nonce"], "sig": sig}


def save(card_id, signature=None, device=PHONE, **where):
    body = {"card_id": card_id, "values": {"token": CANARY}}
    if signature is not None:
        body["signature"] = signature
    return W.handle_post(W.SAVE_PATH, body, device=device, **(where or MESH))


def t_who_may_see_the_card():
    card()
    code, out = W.handle_get(W.PENDING_PATH, device=PHONE, **MESH)
    check("a paired phone on the mesh sees the waiting card",
          code == 200 and len(out["cards"]) == 1, (code, out))
    for why, kw in (
            ("a phone on the home network", dict(device=PHONE, peer="192.168.1.9",
                                                  local="192.168.1.2")),
            ("a phone key arriving as if from this PC", dict(device=PHONE, peer="127.0.0.1")),
            ("the shared key on the mesh", dict(device="shared", **MESH)),
            ("a paired laptop on the mesh", dict(device=LAPTOP, **MESH))):
        code, _ = W.handle_get(W.PENDING_PATH, **kw)
        check(f"{why} is refused", code == 403, code)
    code, _ = W.handle_get(W.PENDING_PATH, peer="127.0.0.1", device="pc")
    check("the PC still sees it", code == 200, code)


def t_a_phone_save_needs_its_signature():
    c = card()
    code, out = save(c["card_id"])
    check("an unsigned save is refused", code == 403 and not stored(), (code, out))
    if KEY is None:
        print("      not run: the signing checks need the cryptography package")
        return
    code, out = save(c["card_id"], signed(c["card_id"], tamper=True))
    check("a wrong signature is refused and nothing is stored",
          code == 403 and not stored(), (code, out))
    good = signed(c["card_id"])
    code, out = save(c["card_id"], good)
    check("a signed save is stored", code == 200 and stored(), (code, out))
    check("... and the answer holds no value", CANARY not in json.dumps(out), out)
    again = C.raise_card("github")
    code, _ = save(again["card_id"], good)
    check("a signature cannot be used again", code == 403, code)


def t_lockdown_and_signin_stay_on_the_pc():
    c = card()
    LOCKDOWN[0] = True
    try:
        code, out = save(c["card_id"], {"device": PHONE, "nonce": "n", "sig": "s"})
        check("Lockdown refuses a phone save",
              code == 403 and "Lockdown" in out["error"] and not stored(), (code, out))
        code, _ = W.handle_post(W.CANCEL_PATH, {"card_id": c["card_id"]},
                                device=PHONE, **MESH)
        check("... and Cancel still works, with no signature", code == 200, code)
    finally:
        LOCKDOWN[0] = False


def t_the_pc_needs_no_signature():
    c = card()
    code, out = save(c["card_id"], device="pc", peer="127.0.0.1")
    check("the PC saves as before", code == 200 and stored(), (code, out))


def t_the_pc_can_switch_it_off():
    check("the ability covers the card's routes",
          D.ability_for_path(W.SAVE_PATH) == "connect_accounts"
          and D.ability_for_path(W.PENDING_PATH) == "connect_accounts")
    check("... and not the read-only account list",
          D.ability_for_path(W.ACCOUNTS_PATH) is None)


def main() -> None:
    try:
        for fn in (t_who_may_see_the_card, t_a_phone_save_needs_its_signature,
                   t_lockdown_and_signin_stay_on_the_pc, t_the_pc_needs_no_signature,
                   t_the_pc_can_switch_it_off):
            print(f"\n--- {fn.__name__} ---")
            fn()
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
