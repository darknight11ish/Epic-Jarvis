# warm-ahead

**Warm up while I type.** When the owner starts typing in a chat, the app tells
the PC the chat so far - never the words being typed - and the PC reads it into
its own model with a one-token answer that is thrown away. The graphics card is
awake and the earlier messages are already read when the question arrives.

**Drop-in, and this one replaces NO patch.** Nothing about `jarvis_hud.py`
changes to add this. Copy this folder into the backend's `jarvis_plugins\`
folder (or run `scripts\add-plugin.ps1 -Name warm-ahead`) and restart Atlas.

- Module the loader calls: `jarvis_warm_ahead.install()` (takes the core's Handler)
- The patch this replaces: none
- Routes: `GET /api/warm-ahead`, `POST /api/warm-ahead` (`{"on": true}`),
  `POST /api/warm-ahead/typing`

## What it never does

- Off until turned on. It uses a bit more power.
- Only a model on this PC that is **already loaded**; never loads one.
- Never while a question or a task is running, or on standby. A real question
  cuts it off.
- Stores nothing: no chat history, no memory, no learning.
