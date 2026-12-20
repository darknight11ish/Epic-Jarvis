- **2026-12-13 — The notification digest is counts only, phone-only, and its daily note is off by default:**
  The owner asked for the competitor features without bloat. The digest reuses the
  notifications the phone already keeps (the owner's apps only, already redacted,
  only while reading is on) and adds no new capture. It names apps and counts and
  never repeats what a notification said, so the daily note can show on a lock
  screen without leaking anything, and the owner rule "shown or summarised only
  when the owner asks" holds: the daily note exists only after the owner turns it
  on, and summarising the words still goes through "Attach recent notifications",
  which the owner sends. The phone answers the chat sentences itself, because the
  PC never sees phone notifications. The daily note is a WorkManager job, not an
  exact alarm, so it may arrive a few minutes after the hour. Atlas Live is left
  out because the spoken path is voice code, which this round does not touch.
