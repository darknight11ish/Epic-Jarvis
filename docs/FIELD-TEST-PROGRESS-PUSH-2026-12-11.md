# Progress updates to the phone: setup and field test, 2026-12-11

## What you get
Short lines on your phone such as "2 of 5 steps done.", "A task is done.", "A task stopped with a problem." or "A task is waiting for you." They never contain a task name or any of your content. They go through ntfy (a small free notification program) that you run on your own PC, and your phone reaches it only over Tailscale. Nothing goes over the open internet. Updates go out only; Atlas does not read anything you send back.

## Setup, in order
1. **Run ntfy on the PC.** Install ntfy's server program from its own site (ntfy.sh/docs/install) and start it. By default it listens on port 80, or pick one such as 2586 in its settings file.
2. **Find the PC's Tailscale address.** Open the Tailscale app on the PC. The address starts with 100. (for example 100.101.102.103).
3. **Install the ntfy app on the phone** and sign in to Tailscale on the phone.
4. **Pick a topic name** (any letters, digits, - or _), and in the ntfy phone app add a server with the address from step 2 and subscribe to that topic. Choose a long, odd topic name: it is the only thing like a password unless you also set an access token in ntfy.
5. **Tell Atlas where it is.** On the PC set two settings (the same two the approval doorbell already uses): `JARVIS_NTFY_SERVER` = `http://100.101.102.103:2586` (your address and port) and `JARVIS_NTFY_TOPIC` = your topic name. If you set a token in ntfy, also set `JARVIS_NTFY_TOKEN`.
6. **Switch it on.** In the settings file (`jarvis-framework.toml`) set `[progress_push]` `enabled = "on"`. Restart Atlas.
7. **Try it.** In chat, either app, say "send a test update to my phone". Say "are progress updates on?" any time to see what is missing.

If you point `JARVIS_NTFY_SERVER` anywhere that is not this PC or a Tailscale address, Atlas refuses and says why. Lockdown on, or a private chat, silences the lines on purpose.

## Field test rows

**Plain answer: not field-tested on real devices.** This session ran in a cloud container with no PC, ntfy server or phone. NOT TESTED is not a pass.

| Row | Result | Evidence |
|---|---|---|
| Off unless switched on; needs server and topic | PASS (tests) | `backend/test_phone_updates.py` |
| Public, home-network and look-alike servers are refused | PASS (tests) | same file |
| Lines are fixed words, no task text | PASS (tests) | same file |
| Lockdown, private chat and unreadable state stop it | PASS (tests, with a stand-in for both checks) | same file |
| 15-second gap and 30-an-hour limit | PASS (tests) | same file |
| A failed send is quiet and leaks no address or token | PASS (tests) | same file |
| Task hook sends step, finished, problem, waiting only | PASS (tests, stand-in sender) | same file |
| Chat phrases (test, status), phone and desktop | PASS (phrase matcher only) | same file |
| Real ntfy server on the PC, phone on Tailscale gets a test line | NOT TESTED | needs the owner's PC and phone |
| Line arrives while the phone screen is off / battery saver | NOT TESTED | needs a real phone |
| Real background task sends "N of M steps done" | NOT TESTED | needs a real task run on the PC |
| Lockdown on really silences it (real Lockdown file) | NOT TESTED | needs the PC |
| Desktop chat and phone chat both answer the two phrases | NOT TESTED | not driven on either app |
