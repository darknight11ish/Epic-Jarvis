# Atlas user guide

**How to use Atlas, in plain words.** This page is for using Atlas day to day.
Installing it is in [INSTALL.md](INSTALL.md), and how it is built is in
[ARCHITECTURE.md](ARCHITECTURE.md).

Written 2026-12-12 from the code and the README on `main` that day. Anything
marked **coming soon** is still being built and does not work yet.

## Contents

1. [Getting started](#1-getting-started)
2. [What Atlas can do](#2-what-atlas-can-do)
3. [Asking by chat](#3-asking-by-chat)
4. [Asking by voice: "Hey Atlas" and Atlas Live](#4-asking-by-voice-hey-atlas-and-atlas-live)
5. [Approval cards: why Atlas asks first](#5-approval-cards-why-atlas-asks-first)
6. [Changing settings by asking](#6-changing-settings-by-asking)
7. [Phone or desktop: which does what](#7-phone-or-desktop-which-does-what)
8. [Your privacy controls](#8-your-privacy-controls)
9. [When something goes wrong](#9-when-something-goes-wrong)
10. [Coming soon](#10-coming-soon)

---

## 1. Getting started

Atlas is three parts that work together:

- **The backend** on your Windows 11 PC. It does the thinking, keeps your
  memory and decides what needs your OK. The AI model runs on your own
  graphics card, through a program called Ollama.
- **The desktop app** on the same PC: a small bar for quick questions and a
  bigger window (the HUD) with your chats, cards and reminders.
- **The phone app** on Android. It talks to your PC over a private network
  (Tailscale or NordVPN Meshnet), never over the open internet.

**To install**, follow the Quick start in the [README](../README.md#quick-start).
The long version, with every step, is [INSTALL.md](INSTALL.md).

**Your first five minutes, once it is installed:**

1. Press **`Alt+Space`**. A small bar appears over whatever you are doing.
2. Type `hello` and press Enter. An answer means everything is working.
3. Ask *"what can you do?"*. Atlas answers from its own list of features, not
   from a guess.
4. Ask for something that changes things, like *"remind me in 10 minutes to
   stretch"*. A card appears. Nothing happens until you press **Approve**.
5. Open **Settings → What asks first** to see, in plain words, which actions
   always ask you.

**Tip:** if `Alt+Space` does nothing, another program took the key. Use the
tray icon (bottom right of the screen) → **Show or hide the Atlas bar**, or
**Settings → Shortcuts** to claim the key again.

---

## 2. What Atlas can do

A short list. Ask Atlas *"what can you do?"* or open **Settings → Abilities &
commands** for the full one, which both apps share.

- **Answer questions** with the model on your own PC.
- **Remember things about you** from your own words, and show you every fact
  it saved, each with a **Forget** button.
- **Reminders and a calendar** of its own, plus reminders that ask a question,
  daily to-dos and routines of timed steps.
- **Your files and notes:** search and read documents, and work with
  Obsidian, Logseq and Joplin notes. Drop a PDF, Word, Excel, PowerPoint,
  text or CSV file into a chat and ask about it.
- **Your other calendars:** read a calendar from its private iCal link, or
  connect Google Calendar both ways (a one-time setup in
  [GOOGLE-CALENDAR-SETUP.md](GOOGLE-CALENDAR-SETUP.md)).
- **Web search and news**, each with its own approval card the first time.
- **Money and study helpers:** read bank files for spending, notice
  subscriptions that went up, and study with flashcards.
- **PC help:** what each graphics card is doing, and why the PC feels slow.
- **Projects:** pick a project and that chat uses only that project's notes
  and work list.
- **Personalities:** **Settings → How Atlas talks** has ten built-in ways
  of talking, plus dials to tune them.
- **Focus presets:** switch the AI model for the job from the Presets menu.
  The first switch to a big preset downloads that model.

Some abilities are **off until you turn them on**, each with its own card:
app control, browser control, background learning by topic, the vault
organizer, and the features that use a second graphics card.

**Jobs on a website, start to finish** (added 2026-12-20). Atlas can find a
booking page and fill it in, like "book a haircut at the Evergreen Beauty
School in Everett for next Wednesday". Six switches make that work, all in
**Settings → Limits** on both apps, all off to start, and each can also be
changed by asking:

- **Fill in a form after a web search** ("turn on forms after a web search"):
  Atlas may search for the place and then fill in its form in the same
  request. Only after a web search or a web page, never after reading your
  mail, files, notes or saved memories, and only on a website your words or
  the search named.
- **Logins for websites** ("turn on website logins"): say "save a login for
  example.com" and type it on the card on your PC. Atlas types it only on
  that website, and only on a secure (https) page, never sees it, and asks once before it first uses it. If a
  website needs a login you have not saved, the same card appears and Atlas
  waits. "What website logins have you saved" and "forget my login for
  example.com" work from either app.
- **Turn on the tools a request needs** ("turn on automatic tools"):
  low-risk tools turn on for one request by themselves; anything that touches
  your privacy asks you first, and a yes keeps it on.
- **Let me watch website jobs** ("turn on the live view"): while Atlas works,
  the HUD and the phone's Home screen show where it is and which step. Press
  **Watch** to see a picture of the page after every step, or ignore it.
- **Run website jobs in the background** ("turn on background mode"): the
  browser starts minimized so it does not take over your screen.
- **Pay with a card the website saved** ("turn on paying with a saved
  card"): off, Atlas stops at a payment page and leaves it open for you. On,
  it shows you a card with the total and pays only after your yes, with a
  card the website already has. Atlas never sees or types a card number.

**Typing already tells the website.** A page can read each letter as it is
typed, so your yes on the **first** card is the one that hands the words over.
That card says so, and nothing is typed before it. Atlas types only on a
website you named in that message, or one a web search just found (the card
then shows the address and says a search found it). If Atlas used your saved
memories for the message, it will not send a form: ask again in a temporary
chat.

Before the form is sent, you always get the **Submit card**: a picture of the
page and every word Atlas typed. It sends only on your yes and can never be
set to "always allow". Browser control itself still needs to be on, with a
browser for it (Settings → Browser control).

---

## 3. Asking by chat

You can type to Atlas in three places:

- **The bar** (`Alt+Space`) for a quick question.
- **The big window** (the HUD), which shows the same chat with its steps,
  timing and sources. It has five layouts; pick one from the **Presets** menu.
- **The phone's Home screen**, in the chat box.

**Good things to know:**

- **History.** The HUD and the phone's Home each have a **History** button.
  **Archive** puts a chat away without deleting it; **Delete** asks first.
  A chat archived on one app is archived on the other.
- **Talk about one project.** On the desktop, use the **Project** button on
  the bar or the **Chat about** list in the HUD. On the phone, pick it above
  the chat box.
- **Attach a file.** Drag it into the chat on the desktop. On the phone, tap
  **More → Attach a file**.
- **Ask about Atlas itself.** *"How do I set a reminder?"* gets a short lesson
  that names the real button to press.
- **Stop.** **`Alt+Shift+X`** on the desktop stops everything at once: the
  microphone, any running job, any feed. No card, no wait.

---

## 4. Asking by voice: "Hey Atlas" and Atlas Live

**The wake phrase is "Hey Atlas"**, on the PC and on the phone.

- **On the PC**, Atlas checks that the voice is yours before it uses the words.
  You train your voice once (**Settings → Voice** on the PC, or **Train my
  voice** on the phone), and both use the same training.
- **On the phone**, the phone listens for "Hey Atlas" itself and sends the
  clip to the PC, which checks it again.

**Atlas Live** is a hands-free, back-and-forth voice conversation, mainly on
the phone:

- Start it from the phone's Home screen. Talk normally; Atlas answers out loud.
- It checks your voice once at the start, then trusts the session.
- It can use the same tools a typed chat can, and still raises cards for
  anything that needs your OK.
- It works with a car's or headset's hands-free microphone.
- It turns itself off after a quiet spell. Change how long (30 seconds to
  10 minutes) by asking, for example *"set the Live timeout to 5 minutes"*.
- Press **Stop** on the Live screen at any time.

**Change Atlas's speaking voice by asking:** *"change your voice to Ashby"*
or *"speak faster"*. Both apps follow.

**Honest note:** voice speed and echo handling have not been measured on real
hardware yet, and the phone's "Hey Atlas" has been proven by tests, not by a
long field test on a real phone.

---

## 5. Approval cards: why Atlas asks first

Anything that changes something, leaves the PC or touches private things
raises **one approval card**. The card says exactly what will happen.

- **Approve** runs it. **Deny** stops it, and Deny always works, even while
  the connection is catching up.
- **Risky cards** need Windows Hello on the PC (a PIN is enough) or your
  screen lock on the phone.
- **Small read-only cards** (a web search, the news, reading your own
  calendar or notes) are approved by the card alone.
- **Cards that delete or replace something** say so in a warning heading and
  take **two presses**: the first arms the button, the second sends.
- **A card that runs out of time is refused, never approved.** The wait is
  15 minutes by default; change it in Settings (5 minutes to an hour).
- **There is no "approve all" button anywhere**, on purpose.
- **On the phone**, a card's notification has **Review in Atlas** and
  **Deny**. It never approves anything: Review opens the card so you can see
  exactly what Atlas wants to do, and you approve it there.

Two things you can choose to turn on, both off by default and each needing
one card:

- **Web search for the rest of a chat.** After one card, later searches in
  that chat skip the card. It ends when you say stop, the chat ends, after
  8 hours, or on a restart.
- **Send hard questions to the cloud without asking.** Uses your one chosen
  cloud service, inside a monthly spending limit you set. Never used for a
  private (Incognito) chat or for anything touching your email, files,
  passwords or memory.

---

## 6. Changing settings by asking

You can open or change many settings just by asking, in chat or in Atlas Live.

- **Open a settings screen:** *"open backups"*, *"open voice settings"*.
  Atlas jumps the app to that screen. Nothing changes until you change it.
- **Ask what is on:** *"is background learning on?"*
- **Ask what you can change:** *"what can you change?"*
- **Change one:** *"turn on background learning"*, *"turn off the vault
  organizer"*.

The rules are the same as pressing the switch yourself:

- **Turning something on** that is protected raises **one card**.
- **Turning something off** happens at once, because it only makes Atlas
  more careful.
- A setting that is **PC only** still needs Windows Hello and is refused
  from the phone.

**Not yet changeable by asking** (use the Settings screen for now): each
app's own look settings, overnight memory tidying, and call recording.

---

## 7. Phone or desktop: which does what

Most things work on both. Where they differ:

| | Desktop (PC) | Phone |
|---|---|---|
| Chat, history, approval cards | Yes | Yes |
| Memory list with Forget | Yes | Yes |
| Memory map (Galaxy) | Interactive | **Read-only** picture, tap a name to see its facts |
| Reminders and calendar | Yes | Yes, plus home-screen widgets |
| Atlas Live (hands-free voice) | Yes | Yes, the main place to use it |
| Hearing "Hey Atlas" | Yes | Yes |
| Speech-to-text | Done on the PC | Never on the phone; the PC does it |
| Switch or install an AI model | Yes | Switch or install by typed name (a card asks first); no browsing a catalogue |
| Turn **off** Lockdown or loosen "What asks first" | Yes, with Windows Hello | **No** (the phone can only make things stricter) |
| Restore a backup, register approval keys | Yes | No |
| Notifications styled by chatting | No (Windows toasts have no layout) | Yes |
| Per-phone abilities switches | Change them | Read-only |

The phone needs the PC to be on and reachable. If the PC is asleep, the phone
says *"Your PC isn't answering."*

---

## 8. Your privacy controls

Atlas is built so your private things stay on your PC. These are the
controls you have:

- **What asks first** (**Settings → What asks first**). Read which actions
  always ask, and make any of them stricter.
- **Lockdown.** Say *"turn on lockdown"* (or use the switch) and every way out
  of the PC asks first or stops. Turning it **on** is instant, from either
  app. Turning it **off** needs a card and Windows Hello, on the PC only.
- **Incognito (private) chat.** Atlas will not use or learn from your memory,
  the chat is not kept, and the cloud is never used. On the desktop use the
  bar's private-chat button; on the phone tap **Incognito** above the chat box
  and **End** to leave.
- **Memory you can see and forget.** Atlas learns only from your own words,
  never from web pages, emails or files. Every fact is listed with a
  **Forget** button (it asks "are you sure?", because forgetting cannot be
  undone). Sensitive topics (health, money, passwords, other people's
  private details) wait for your yes unless you turn on the switch that saves
  them automatically.
- **Chat history** is kept on the PC, encrypted, with a switch to turn it off.
- **Lock private files.** **Settings** (desktop) or **Brain** (phone) lists
  six private files (memory, reminders, habits, mood, receipts and the
  corrections notebook) with a **Lock** button each. One card, then the
  file is encrypted the next time Atlas starts. Off by default. Make a
  backup first: Atlas asks for one from the last three days. The list also
  says whether Windows drive encryption is on.
- **Encrypted backups.** Restoring one always needs Windows Hello on the PC.
- **App lock on the phone** (on by default) hides card words on the lock
  screen.
- **The cloud is off on a fresh install.** If you add a cloud service, each
  turn asks first (unless you chose the standing yes in section 5), and a
  monthly spending limit caps it.

**Honest limits:** a program written specifically to attack Atlas could still
get around some of these protections, and any program running as your
Windows user can read Windows Credential Manager. The README's
[Honest limits](../README.md#honest-limits) section has the full list.

---

## 9. When something goes wrong

**The phone says "Your PC isn't answering."**
The PC is asleep or off, or Tailscale / Meshnet is off on one side. Wake the
PC, then check the VPN app on both devices is switched on.

**The phone says "Atlas isn't running on your PC."**
Start Atlas on the PC: tray icon → **Start the backend**. If it is running,
it may only be listening to the PC itself; see
[INSTALL.md](INSTALL.md) section 3.2.

**The phone says "This device can't find your PC by its name."**
The PC's name is wrong, or Tailscale / Meshnet is off on the phone.

**`Alt+Space` does nothing.**
Another program took the key. Tray icon → **Show or hide the Atlas bar**, or
**Settings → Shortcuts** to claim it again.

**Atlas got slow.**
Open **Brain → Model → Models**. A yellow line at the top means the model fell
off the graphics card onto the slower main processor. Closing other programs
that use the graphics card, or picking a smaller preset, usually fixes it.

**"...so Atlas Desktop stopped restarting it."**
The backend crashed several times in a row.

1. Open **Settings → More options → Startup and logs → Open the log folder**.
2. Read the last lines of `backend.log`. The reason is usually there.
3. Tray icon → **Stop the backend**, then **Start the backend**.

**"Cannot reach" errors while everything is running.**
A proxy (a go-between server some VPNs and work setups add) may be in the
way. [INSTALL.md](INSTALL.md), "When something goes wrong", has the one-line
check.

**A card timed out.**
Nothing was done. Ask again when you are ready.

**You lost your phone.**
Remove it from your Tailscale or Meshnet first, then make a new pairing key.
The steps are in [INSTALL.md](INSTALL.md), "If you lose your phone".

**Before you share a log**, read it: Atlas removes passwords and keys from
`backend.log`, but no filter catches everything, and `jarvis-desktop.log` is
not filtered.

*(Some file and folder names still say "jarvis". It is the same program; the
names were kept so your data and updates do not move.)*

---

## 10. Coming soon

These are being built now and **do not work yet**:

- **Paying with a card Atlas types in.** Atlas pays only with a card a
  website already saved (see "Jobs on a website" in section 2), never by
  typing a card number.
- **Sending texts and messages for you.** Waiting on a test on a real phone.
- **More settings by asking:** each app's look settings, overnight memory
  tidying and call recording.
