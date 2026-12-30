# The send record: did Atlas send what it meant to?

Design agreed with the owner on 2026-12-30. **Step 1 is built** (the record itself,
shown under "What left this PC" in both apps, `backend/jarvis_send_record.py`).
The checks (steps 2 and 3) are **not** built, so no send is flagged and no words are
kept yet. Sizes and "allowed by" are what the sending code knows; the main chat's
entry is written as the request goes, so a failure after that is not marked, and its
entry does not say which of your yeses allowed it. "Forget" does not clear the record
(it holds no words and ages out after 30 days). The phone's own cloud sends are not
in it.

## 2. What to build: a "send record", written where the request is made
In the few places that send to AI services and web search, just before the request goes, write:
- feature, and a random ID for the request
- site (from the request's own address)
- kind: your question / search words / picture / voice / tool result
- size of what is about to be sent, in bytes
- what allowed it: your tap / "yes for this session" / cloud switch / approval card / repeating task
- result: sent, refused and why, or failed

No words, keys or full addresses (some search addresses contain your words). The one exception is a flagged send (section 4). Deleted by "forget". Refusals are recorded too.

## 3. The checks
1. **Card versus reality (cloud AI).** The PC keeps, in memory only, a one-time copy of the words you approved. Just before sending it requires: those words, plus only Atlas's one known fixed instruction. Only "matched / did not match" is saved. "Yes for this session" sends are compared with that turn's question. Today the card's words live only in the app, so the PC does not check this. Chatbot, quiz, code review and Live sends resend history or work differently, so each needs its own rule.
2. **Refused but still sent.** Matched by the request ID.
3. **Unexplained AI connection.** The existing connection list is the independent second witness: a known AI-service site with no send record is flagged.

Later, if the first version is quiet: wrong site, too big, tools contacting other sites, helper programs (git, pip, npm, gh, model downloads), sites the Atlas-driven browser contacts, the phone's own cloud sends (today it keeps no list) and the desktop updater.

Watch-only at first: mark the row in "What left this PC" with one plain line, at most one summary a day. Blocking, if you want it later, goes in the sender before the request, not in the connection list. Tests plant deliberate bad sends to prove the alarm fires.

## 4. Keeping the words: flagged sends only (your pick, 30 December)
- A send is "flagged" when a check fails. Normal and refused sends keep no words.
- Flagged words are encrypted on the PC and deleted after 7 days.
- Passwords, keys and screenshot words are removed first. If that screen cannot run, nothing is kept.
- Private chats keep no words.
- "Forget" deletes them too, and backups leave them out, so 7 days means 7 days.
- A connection nothing explains (check 3) has no words to keep: only the site, time and size.

## Order

1. The record (built).
2. The checks, watch-only.
3. Wrong site, too big, tools, helper programs, the browser, the phone, the desktop updater.
