# Field test: getting a phone model from a link (2026-12-14)

**Status: NOT RUN.** Every row below is a check for a real phone. None has been
driven yet, so none counts as a pass.

What it checks: the Local AI screen's "Get a model from a link" plate
(`jarvis-client/.../modeldl/`). The owner pastes a link to one `.gguf` file,
taps **Check size**, sees whether it fits, then taps **Download**.

Before you start: Local AI switch on, phone on Wi-Fi, a few GB free. A small
public model works well, for example the `qwen2.5-0.5b-instruct-q4_k_m.gguf`
file on Hugging Face (open the file's page, long-press its download button,
copy the link).

| Row | What to do | What should happen | Result |
| --- | --- | --- | --- |
| D1 | Paste the link and tap **Check size** | A line with the file's size and "It fits", then a **Download** button. Nothing has been fetched yet. | NOT RUN |
| D2 | Tap **Download** | Progress counts up; when it ends, "Downloaded ... No fingerprint was given, so it was not checked", and the model appears in the list. | NOT RUN |
| D3 | Tap **Load** on it and ask "Hello, who are you?" | It answers, as an imported model would. | NOT RUN |
| D4 | Paste the same link again and tap **Check size** | "A model called ... is already on this phone". Nothing is fetched. | NOT RUN |
| D5 | Delete the model, paste the link with the file's correct SHA-256 from its page | After the fetch: "Its SHA-256 fingerprint matched." | NOT RUN |
| D6 | Paste the link with a wrong fingerprint (change one character) | The fetch runs to the end, then "did not match ... nothing was kept". No new model and no `.part` file. | NOT RUN |
| D7 | Paste a link to a file far too big for this phone (a 70B model) | Check size refuses it and says the most this phone can run. Nothing is fetched. | NOT RUN |
| D8 | Start a fetch, then tap **Cancel** | "Download cancelled. Nothing was kept." No partial file remains. | NOT RUN |
| D9 | Turn Wi-Fi off (mobile data on), switch "Download only on Wi-Fi" on, tap **Check size** | "This phone is not on Wi-Fi, so nothing was downloaded." | NOT RUN |
| D10 | Paste `http://` (not https), or a link to your PC's address | Refused with a plain reason before anything is sent. | NOT RUN |
| D11 | With the PC off the whole time | D1 and D2 work the same: this needs only the internet, not your PC. | NOT RUN |

Unknown until this runs: how sites other than Hugging Face report the size, and
how long a 1 GB file takes on the owner's Wi-Fi.
