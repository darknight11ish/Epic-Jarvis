# One search box: design and where it stands

Paused 2026-12-27 (the owner was low on usage). Branch
`claude/project-thread-32lyre`, pull request 2594 (a draft). Unfinished.

## What the owner asked for and picked

- A search bar in Atlas that matches ideas as well as words, with easy filters
  by content type and source, showing why each result matched, all on his PC.
- His pick: "Chats too" - old chats are also searched by meaning, through a
  locked (encrypted) index. This changes the earlier "no index of chats" rule.
- Added after: a depth toggle right next to the search button, for looking
  inside files, screenshots (PC and phone), connected Gmail and the like.
- Screenshots and files stay on device; screenshots are never to be read by a
  cloud model. A pick is not a yes to installing anything, a new model included.

## The design

- One box on both apps, grown from "Find anything" (desktop `palette.js`, phone
  `FindScreen.kt`), in the liquid glass style where that has landed.
- Screens and settings match as you type, on the device. A Search button asks
  the PC to search your things. A "Deeper" toggle sits beside the button.
- Filter chips for kind, plus a date filter. Each result shows kind, date and
  why it matched (the words, or "close in meaning" with the closest passage).
- Later: an "Ask" answer written by the local model from the top results, and
  pictures and recordings by meaning. "More like this" is an idea for later.

## Done on this branch

- Search everywhere finds note words in any order (the original point of the PR).
- `backend/jarvis_unified_search.py`: `GET /api/find`, `POST /api/find`,
  `POST /api/find/settings`. Quick depth: old chats, saved facts, notes, file
  names. Deep: also file contents (text files), email notes, screenshot words,
  photo descriptions, recording transcripts. Respects the Search everywhere
  switches, app lock, hidden memory lists, memory off and "reading files asks".
- `backend/jarvis_chat_meaning.py`: sealed fingerprints of old chats in the
  chat history file; triggers in `jarvis_chat_log.py` drop them when a message
  is deleted or changed; switching it off deletes them all.
- The "meaning search for old chats" switch can be changed by asking.
- `backend/test_unified_search.py` (36 checks) passed. Settings row and row
  list checks passed. Base copies in `jarvis-backend/` match.
- Desktop, Rust only and **not compiled**: `unified_search`,
  `get_find_settings`, `set_chats_by_meaning` in `search_everywhere.rs`, with
  their permissions.

## Screens built 2026-12-28

Both apps now have "Search my stuff" in Find anything, with Deeper, kind and
date filters, and the meaning switch under Search everywhere. That covers
items 1 to 4 below, except opening a note or file from a result and the
phone's own screenshot search.

## Left to do

1. Desktop page: Search button, Deeper toggle, result list, filter chips, date
   filter in the palette (`index.html`, `palette-ui.js`); open a result in the
   Brain; the chats-by-meaning switch on the Search everywhere settings card.
2. Phone: the same on `FindScreen.kt`, plus the phone's own screenshot search
   when Deeper is on (being built by the screenshots task, on the phone).
3. `docs/JARVIS-API.md` section, `docs/ARCHITECTURE.md` (the chat index, new
   routes), changelog fragment, `tools/check_parity.py`, feature catalogue text.
4. Run the full backend tests (`backend/test_feature_controls.py` had not
   finished), `cargo check`/`clippy` for the desktop, and Android tests.
5. Email, calendar, texts and files from the running index (the wish-list
   task). Today only the short new-email notes are searched; no live Gmail
   search yet. Texts are not included yet.
6. The Ask answer; pictures and recordings by meaning.

## Field tests owed

- Search everywhere with two words from a note, in the other order.
- After the UI is built: idea search over old chats with the real meaning
  model (the 0.55 floor is borrowed from notes and untested on chats); Deeper
  with screenshot search on; app lock hides results; switching meaning search
  off; how long the first search takes with a large chat history.

## Research behind it

Atlas already has the engine (word ranking plus a local meaning model, merged),
so no outside program is needed. Looked at: Khoj (open source, meaning search,
keeps its own database), Recoll (open source, fast word search only), Apple
Spotlight's filters, Gmail's AI answers (cloud). Google's EmbeddingGemma 2
(Apache 2.0, runs locally, also handles pictures and sound) is worth testing
against the current small English model on the owner's own data before any
switch.
