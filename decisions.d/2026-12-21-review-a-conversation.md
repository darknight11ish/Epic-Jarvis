- **2026-12-21 — Review a conversation:** the owner can name a chat and Atlas,
  on the local model only, says what went wrong and what should have happened;
  after his corrections, "draft the fix" raises ONE card that opens a pull
  request with a report holding a made-up example. The report is checked against
  the chat before the card and refused if it repeats its words or a name.
  It does not edit code: the 8B model cannot safely change these files, so the
  change itself is written by whoever picks the report up.
