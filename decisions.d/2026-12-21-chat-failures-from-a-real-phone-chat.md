- **2026-12-21 — Four chat failures from a real phone chat:** "never mind",
  "ignore this" and "cancel" now drop the request with a short reply instead of
  reaching the model, which repeated its last answer (this replaces the
  2026-10-25 rule that "never mind" went to the model). Pull request questions
  are answered by the PR worker's own read, listing every open one with age and
  check status, never asking which repository; "fix failing tests" starts a
  worker look only when the worker's switch is already on. "Allow screenshots"
  keeps the phone's fingerprint step and never suggests Android settings.
