# Showing someone your work, view only (a design: the first slice of option A is built)

**The owner chose (2026-12-25): the sealed copy first, and chats may be included by ticking messages one by one**
(answers that used email or files stay locked out). Built 2026-12-26 (JARVIS-API section 271): option A for chat
messages and Story desk pages, on the PC. Not built: projects, recordings, photos and the other items below, a phone
screen, options B and C. **Not tried on real devices** (test 8 is NOT-TESTABLE here).

Written 2026-12-25. The owner asked: "look at how I can enable conversation or
project sharing. Not necessarily for active editing by someone else but active
viewing of all the details while still honoring privacy on both ends and still
giving me the user of Atlas the most control."

"Project" here means an Atlas project (`jarvis_projects.py`) or a person on the
Story desk (`jarvis_story_desk.py`, `jarvis_story_people.py`). The existing
project "Shareable" switch is a **different thing** (it lets a piece of project
files go to a web search or chatbot), so this feature should be called
**"View copy"**, not "sharing".

## 1. The answer in five lines

1. Start with a **sealed copy**: one locked file, made on your PC, that you send yourself.
2. It holds only what you ticked, frozen at that moment. It cannot reach your PC.
3. Once someone has opened it you **cannot take it back**. Nothing honest can promise that.
4. A live view with a "stop" button is possible later, but it needs your ruling on two rules.
5. For someone in the same room, show them your own screen. That works today.

## 2. Three options

### A. Sealed view-only copy (recommended)

- **Viewer sees:** opens one file in a browser, types a passphrase, reads. Search and
  a contents list. No editing, no Atlas, no internet.
- **Needs:** a "Make a view copy" screen on the PC; one approval card; one HTML file with
  the content scrambled (AES-GCM, a standard lock). The key comes from the passphrase
  through PBKDF2 (a deliberately slow step that makes guessing expensive), at least
  600,000 rounds, with a new random salt for every file. Argon2 is stronger but browsers
  do not have it built in, so it would mean adding code to the file.
- **Passphrase:** Atlas suggests six random words. Send it by a different route than the
  file (say it on the phone). It is shown once and never saved.
- **What can go wrong:**
  - **Phones may not open it.** Android file previews often show HTML as plain text or
    break it, and an iPhone preview may not run the script that unlocks it (not
    verified). **Test on real phones before building the rest.** Computers are the
    safer promise.
  - A weak passphrase can be guessed forever by anyone holding the file.
  - The viewer can copy, screenshot, print or forward.
  - "Expires on" inside a file is only a polite note: their clock, their copy.
  - Text from a transcript or web page could try to run as code. Show everything as
    plain text, and forbid the file from loading anything.
- **Effort:** small to medium.

### B. Live view on your private network (later, needs your ruling)

- **Viewer sees:** a simple guest page in their browser with one frozen snapshot you chose.
- **Needs:**
  - A **separate small server on its own port**, with its own guest key. It only knows
    how to hand out that snapshot. It has no chat, no approvals, no files, no search, no
    write of any kind.
  - It must **not** use today's keys. The main server's token and every paired device's
    key open the whole of Atlas, so a guest must never be paired as a device.
  - Listens only on the private-network address (never "every address", never Tailscale
    Funnel, which is public), checks the address it was called by, limits wrong guesses,
    keeps only a scrambled form of the guest key.
  - The guest must join your private network. With Tailscale you "share" the PC to their
    account. A shared machine cannot start connections back to them, but **your access
    rules must limit shared people to the guest port only**, or they can knock on every
    other service on the PC.
  - NordVPN Meshnet has per-person permissions (remote access is on by default). I found
    no way to limit a person to one port, so start with Tailscale only.
  - One card opens a window: who, what, how long. It ends at the time, when you press
    Stop, and when Atlas restarts.
- **What can go wrong:** a mistake in network rules exposes more than the page; your PC
  must be on; they can still screenshot; setting up Tailscale is real work for a relative.
- **Effort:** large, plus its own security review.

### C. Watch together on your own screen

- **Viewer sees:** your screen, beside you (or through a video call you run yourself).
- **Needs:** almost nothing. The Story desk already has "Family is here", which tidies
  the screen. A later "Show mode" could open only the ticked items, locked until your
  Windows Hello.
- **What can go wrong:** "Family is here" **is not a lock**. Notifications or other
  windows can appear. A video call sends your screen through that company's servers.
- **Effort:** none today; small for Show mode.

## 3. Controls and privacy

**You control**
- Pick one thing at a time (one person, one project, one chat). Every part starts unticked.
- A preview that shows exactly what the viewer will see.
- A name for who it is for, printed at the top of the copy.
- A list of copies made: who, when, what was in it. The list holds titles, not contents
  or passphrases. For A it is a record, not a recall button.
- For B: on/off (off by default), expiry (suggest 24 hours, at most 7 days), one key per
  person, Stop now, and who is connected.

**The viewer's privacy**
- A: the file contacts nothing. No tracking, fonts, pictures or links that load by
  themselves. You never learn whether or when they opened it, and the copy says so.
- B: your PC sees their private-network address, and Tailscale shows you the account
  they joined with. The page says first: "[Owner] can see when you connect." Without
  that sentence, record no visits. No record of what they read, ever.
- No cookies beyond what keeps them signed in for the window.

**People named in it** (often not there to speak for themselves)
- "Keep out" lines and "Hear it, don't write it" material never go in.
- The person's page already records "Just the two of us / Family only / Anyone". Keep
  that: "Just the two of us" blocks a copy for anyone else until you change it there.
- Before a story copy, the card asks: "Has [name] agreed to this person seeing it?" It
  records your answer; it cannot check it.
- Atlas lists the other names it finds, so you can look. It will miss some.
- The copy opens with: "Private. Please don't pass it on. People remember things
  differently."

## 4. What can go in

**Never, not even with a tick**
- Passwords, API keys, pairing and device tokens, anything in the credential store
- Email, and any answer or summary that used email
- Atlas's saved memory and "things picked up" still waiting for your yes
- Settings, approval cards, logs, receipts, the permission history
- Lines marked "Keep out"; "Don't bring it up", "Ask first", "Hear it, don't write it"
  and "What helps them" notes; how a sitting went
- Screen looks, incognito chats, chats titled "A difficult moment", crisis and support chats
- File paths, your PC's name and addresses, folder names outside the item

**Only with its own tick, one item at a time** (no "select all")
- Each story page (only "Read to them" or "They are happy with it" offered first; rough
  pages carry a warning)
- Each recording or clip (a voice cannot be anonymised), each transcript
- Each photo or file (photos can carry place and date inside them; strip that)
- The profile facts, board cards, your notes, picked-up items you have accepted
- Anything Atlas's sensitive check flags (health, money, other people's private details)
- Each chat message
- Project instructions, pinned notes, work list, each benchmark

**The chat problem.** History cannot say which words of an answer came from where. So
**an answer is locked out** when its turn ran any tool, or when it was written with
something Atlas has saved about you (recalled facts, the about-you card, project notes, an
answer that quotes a saved list). Chats from before this was noted have no record, so all
of Atlas's answers in them are locked too; your own messages can still be ticked. After a
locked turn later answers are marked "may repeat private things", because a conversation
carries on what it read. Read each one before you tick it.

**Only on the PC.** The list, the preview, the card and the passphrase answer this PC
only, so a paired phone cannot collect them.

## 5. How it fits the approval model

- One card per copy (a new action, tier `ask`), listing every item by name, the person it
  is for, and "once sent, this cannot be taken back". Approve on screen, never by voice.
- No standing approval, no "approve all", no scheduled or automatic copies, no tool the
  model can call. Only your own press starts one.
- Blocked when the event stream is stale. The file is written only after the yes.
- A is saved to a folder. **Atlas sends nothing**; you attach it.
- PC only at first. The phone's absence gets a line in `ARCHITECTURE.md` §8.
- The HUD's existing chat export stays as it is. It is plain text, so it is not a safe way
  to show someone a chat.

**Rules needing your ruling**

- **A:** none that I can see, because Atlas sends nothing. Chat History has a "no
  plain-text path" promise; a locked file keeps it. Please confirm that reading.
- **B:** yes, both of these.
  - Rule 2: "The app never opens a public tunnel. No ngrok, no Cloudflare Tunnel, no
    Tailscale Funnel, no "share my Jarvis"." A guest page is not public, but it is a form
    of letting someone else into your Atlas.
  - Rule 1: "Anything touching email, files, credentials or stored memory stays on the
    local model. The app sends none of it anywhere." A guest page sends story files or
    chat text to another person's device.
  - Also the 2026-09-26/28 decisions, which are about **your own** apps and phone on
    Tailscale or Meshnet, not other people.

## 6. Tests that would prove it

1. The finished file contains no readable sentence, name or title from the content.
2. Right passphrase opens it offline; wrong one, or one changed byte, shows nothing.
3. Every "never" item, planted in a test project, is absent from the decrypted copy.
4. An unticked item is absent; nothing is ticked by default.
5. A page containing `<script>` or an outside image link shows as text; opening the file
   makes zero network requests.
6. No card approval, no file. A denied card or stale stream writes nothing.
7. The passphrase appears in no log, file or record.
8. Real devices: Windows browsers, one Android phone, one iPhone. Untried is NOT-TESTABLE,
   not a pass.
9. (B) With a guest key, every main API route answers refused; with a main or device key
   the guest server answers refused; any write method is refused.
10. (B) After expiry, Stop or restart, the same link gives nothing. It never listens on a
    public or home-network address.
11. (B) A second Tailscale account can reach the guest port and no other port.

## 7. Two decisions for you

**1. What to build first?**
- **The sealed copy only (recommended):** safest, and no rule changes.
- Sealed copy now, then the live view: you would rule on rules 1 and 2 before the second.
- Just "Show mode" on your own screen: nothing ever leaves the PC.

**2. Should chats be in the first version?**
- **Stories and projects only (recommended):** you know what is in them.
- Chats too, message by message, with tool-using answers locked out.

## Sources and how sure I am

I could not open any web page from this session (those sites are not on its allowed
list), so everything below was seen only as **search summaries**. The code statements come
from reading this repository. Not checked anywhere: iPhone file previews, Meshnet
per-port limits, and whether a Tailscale guest needs their own account (I believe so).

- Shared AI chats turning up in search engines: ChatGPT's "discoverable" links, removed
  2025 ([TechCrunch](https://techcrunch.com/2025/07/31/your-public-chatgpt-queries-are-getting-indexed-by-google-and-other-search-engines),
  [PCWorld](https://www.pcworld.com/article/2865948/deeply-personal-chatgpt-conversations-leaked-into-google-searches.html));
  Claude share pages too ([Digital Trends](https://www.digitaltrends.com/cool-tech/claude-shared-chats-google-search-privacy/)).
  The lesson: a link anyone can open is public sooner or later. Hence a file, not a link.
- [Tailscale sharing](https://tailscale.com/docs/features/sharing) (shared machines are
  quarantined), [`autogroup:shared`](https://tailscale.com/docs/reference/targets-and-selectors),
  [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) (adds the
  visitor's identity; not needed here).
- [Meshnet remote access permission](https://meshnet.nordvpn.com/features/explaining-permissions/remote-access-permissions);
  [Meshnet was to close, then stayed](https://nordvpn.com/en/blog/meshnet-stays/).
- [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
  (600,000 rounds; written for servers, borrowed here).
- [Secure contexts, MDN](https://developer.mozilla.org/en-US/docs/Web/Security/Secure_contexts)
  (the browser's locking tools should work from a local file).
- Android opening local HTML badly ([Firefox bug](https://bugzilla.mozilla.org/show_bug.cgi?id=1406903),
  [guide](https://dev.to/trydroply/open-an-html-file-on-android-3jpf)).
