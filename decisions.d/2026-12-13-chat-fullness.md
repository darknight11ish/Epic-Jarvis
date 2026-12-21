- **2026-12-13 — "How full is this chat" measures what the apps re-send, not the model:**
  The owner asked for competitor features without bloat; a context meter with a
  "start fresh and carry a summary" button was on the list. The honest limit is not
  the model's window but the history both apps send back with each question (10
  question-and-answer pairs or 18,000 characters), so `jarvis_chat_fullness.py`, the
  desktop's `chat-fullness.js` and the phone's `ChatFullness.kt` measure exactly that,
  with the same words, and `backend/test_chat_fullness.py` holds all three to the
  apps' own limits. The line shows from 50%, the button from 80%. The carried summary
  goes into the new chat with NO provenance tag, so the PC records it as "unknown" and
  never treats it as the owner's own words. The switch is display-only: on by
  default, at once both ways, no card; asking "how full is this chat" is answered
  whether it is on or off. Its own registry section "chat-fullness" is drawn inside
  the "A new conversation starts after" card on both apps, so it does not attach its
  switch to the chat-thread feature row.
