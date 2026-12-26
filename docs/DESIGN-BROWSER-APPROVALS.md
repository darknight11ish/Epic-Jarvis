# Approving risky actions from a browser (a design; nothing is built)

The owner asked for iPad approvals on 2026-12-26.

## Today

A risky card approved away from the PC must carry a signature made with that
device's own approval key, which the phone unlocks with a fingerprint or PIN.
A browser has no such key, so it is refused (`no_approval_key`). Ordinary cards
can already be answered from a browser.

## The idea: a passkey

A passkey is a signing key the iPad keeps and only uses after Face ID, Touch ID
or the passcode. Browsers reach it through a standard called WebAuthn. It maps
onto what the phone does:

1. **Set up once.** From the signed-in iPad, ask to turn on approvals. A card
   appears on the PC, approved there with Windows Hello, the same card as the
   phone's (`register_approval_key`).
2. **Each risky approval.** The PC gives a one-time challenge tied to that card.
   The iPad asks for Face ID and signs it. The PC checks the signature, that the
   user was verified, the address it was made for, and that the challenge is
   unused.
3. **Remove** the device and the passkey stops counting at once.

Everything in the phone's rules stays: one card at a time, stale link blocks
Approve, the cards marked PC-only stay PC-only.

## What it needs

- The https address, so the certificate from `docs/INSTALL.md` section 3.5.
- The PC's **name**, not its number: a passkey cannot be tied to an IP address.
- A WebAuthn check on the PC. It can be written with the `cryptography` package
  already installed, or with a library (which would need a notices line).

## Unknown until tried on the iPad

Whether Safari will make a passkey for a `.nord` name behind a certificate you
installed yourself. If it will not, this design does not work, so the first step
would be a throwaway test page that only tries it.

## The risk to weigh

A passkey made on an Apple device is normally copied to your other Apple devices
through iCloud Keychain. So "this iPad" really means "your Apple account". The
phone's key never leaves the phone. That is the main way this would be weaker.
