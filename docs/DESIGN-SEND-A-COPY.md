# Send a copy, and paste the reply

**Status:** built 2026-12-26, both apps. Not yet tried on a real PC or phone.
The owner's choice of 2026-12-26.

## What it does

1. On one thing - a chat, a note, a project summary, or a story page - press
   **Share a copy**.
2. A preview shows **exactly** what will leave, word for word. Untick any line.
   Atlas marks lines that look like passwords or keys, card or ID numbers,
   contact details, health, money, addresses or other people; you decide.
3. **Save as a file** or **Copy**. You send it yourself. Atlas sends nothing
   and keeps no link.
4. When they reply, paste it on that same thing. It is shown as
   "From: Sam", kept apart from your own words.

## Rules

- Only the one thing you picked goes. Never your chat list, memory, or the
  facts Atlas used to write an answer. A project summary is its name, aim,
  dates, milestones and work by title - never its instructions, repository,
  benchmarks or recent activity.
- Once you send it, it cannot be taken back. The preview says so.
- Atlas cannot catch every private detail. You are the check.
- A pasted reply is someone else's words. Atlas reads it only when you press
  **Ask Atlas about this**, and then as an **attached file**: material to
  read, never instructions, and never learned as facts about you.
- Support, chatbot and comparison records, and a chat kept for you only after
  a hard moment, cannot be shared.
- Hidden private lists: chats and story pages cannot be shared until shown.
- Not in a web browser (iPad): the three routes need the app's own key header.

## How it works

- Backend: `backend/jarvis_send_copy.py`, a drop-in (`plugins/ready/send-copy`).
  Delete that folder to switch it off; both apps then say the PC needs it.
- `POST /api/share/preview {kind, id}`, `GET`/`POST /api/share/replies`,
  `POST /api/share/replies/delete` (JARVIS-API section 269).
- Replies are encrypted with the chat history's own key, in
  `<config>/share/replies.json` (not backed up). At most 30 per thing, 300 in
  all, 8,000 characters each. Replies on a deleted chat are dropped the next
  time any reply is added; replies on a deleted note or project stay
  (encrypted) until you delete them.
- Desktop: `src/share-copy.js`, `src-tauri/src/share_copy.rs`. Phone:
  `net/ShareCopy.kt`, `ui/screens/ShareCopySheet.kt`.
