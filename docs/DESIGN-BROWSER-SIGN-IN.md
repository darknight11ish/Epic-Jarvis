# Signing in a browser by scanning ("Scan and approve")

Chosen by the owner 2026-12-26. Meshnet (or Tailscale) stays the only way in.
Built 2026-12-26; not yet tried on a real iPad.

## What you do

1. On the PC: Settings, Devices, **Sign in a browser**. A QR code appears.
2. On the iPad: point the camera at it and tap the link.
3. Both screens show the same four words.
4. On the PC, approve the card (Windows Hello). The iPad is signed in.

Nothing is typed. If you do not press "Sign in a browser", nobody can ask.

The Home Screen icon keeps its own sign-in, apart from Safari, and the camera
opens Safari. So the sign-in page also takes the 8-character code under the QR
code: open the icon, type the code.

## How it works

It is the phone's pairing (`JARVIS-API.md` section 90) with a web page doing
the phone's part, so there is no second way of letting a device in.

- The QR code is `http://<PC name>:4719/sign-in#1.<pair_id>.<secret>`. The
  secret is after `#`, which a browser never sends to a server, and the page
  takes it out of the address bar at once.
- The page proves it knows the secret without sending it, and checks the PC
  knows it too, with the same sums as the phone. It works out the four words
  itself. It carries its own copy of SHA-256, because a browser only lends its
  own to https pages and this must work before any certificate is made.
- Only from Meshnet or Tailscale, never from the PC itself or the internet.
- The same card as the phone's: `pair_device`, approved on the PC only.
- 10 minutes, 3 wrong tries, one use.
- After approval the PC sets the sign-in cookie itself. The page's script never
  sees the key.
- The browser appears in the device list and is removed like any other.
- A phone cannot use a browser's code, and a browser cannot use a phone's.

## Switching it off

Settings, Devices, **Ways a new key may be made**, "Sign in a browser"
(Windows Hello). Off ends any sign-in half way through. It is on to start,
because nothing happens until the button is pressed and the card approved.

## What does not change

The sign-in still expires after 30 days, and approving risky actions from the
iPad is a separate design (`DESIGN-BROWSER-APPROVALS.md`).
