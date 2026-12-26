# Field test: the phone's Offline switch

**Added 2026-12-26 for the phone's Offline switch (phone-only plan, step 1 part B). NOT RUN.**
Every row is NOT RUN until done on a real phone. The computer tests prove every internet client carries the
guard and that a yes covers only its own kind of job; they do not prove what the phone does on a network.

Use the OnePlus 10T on Wi-Fi with the PC on.

| Row | What to do | What should happen | Result |
|---|---|---|---|
| O1 | Settings, Security: turn on "Offline: Atlas uses no internet from this phone". | The line under it says the free cloud, model downloads and update checks are blocked. | NOT RUN |
| O2 | Ask Atlas a question. | The PC answers as usual: your own PC still works. | NOT RUN |
| O3 | Platform checks, This app: tap "Check now". | "Offline is on. Allow this one update check or download?" Not now: nothing is checked. Allow this once: one check runs. | NOT RUN |
| O4 | Wait for the next automatic update check (or restart the app). | It does not run; the card says Offline is on. | NOT RUN |
| O5 | Local AI, Get a model from a link: paste a link and tap Check size. | The same question. Allow this once, then Download: it downloads. A second link asks again. | NOT RUN |
| O6 | Start a model download with Offline off, then turn Offline on. | The download stops. | NOT RUN |
| O7 | PC off, free cloud on with a key: type a question. | No cloud card appears. | NOT RUN |
| O8 | Type "turn off phone offline", then "is phone offline on?". | It turns off, and the answer says it is off. "turn on offline mode" still goes to the PC. | NOT RUN |
| O9 | With Offline on, watch the phone's data use for this app for a day (Android Settings, Apps, Atlas, Mobile data and Wi-Fi). | Only traffic to your own PC. Any other traffic is a finding: a bundled library may connect by itself. | NOT RUN |
