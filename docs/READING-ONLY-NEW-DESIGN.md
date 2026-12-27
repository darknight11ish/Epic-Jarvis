# Atlas: reading only what is new or changed

Status: **design only, nothing is built** (2026-12-26). Written for the owner to check, from the code on `main` at `18dc560`. The code was read, not run. All four choices are decided; building is not approved yet.

## The short version

- Atlas keeps one **reading log**: a list of what it has already read.
- It reads something again only if it is new or has really changed.
- A change updates only what came from that item. Nothing else is redone.
- If you delete an item, what Atlas made from it is deleted too.
- Anything you corrected yourself is never written over.
- You choose how often it looks. It starts at once a night, plus whenever you ask.

## What you asked for

> Pro active screenshot / pictures / email and other analysis. Only changed imitated by the user or by new content causes an update, not a full reword. What else can this apply to? Overall chat topic understandings and continuity without full rescanning everytime? What has been built around this?

I read “imitated” as “initiated” and “reword” as “rework”.

## How it works

### The reading log

One row for each item (a photo, an email, a chat message, a file):

| Column | What it means |
| --- | --- |
| Source | Photos, email, chats, and so on |
| Item | Which one: a file’s place, or a message’s number |
| Fingerprint | A short code worked out from the content. Change one letter and the code changes. |
| Reader version | Which AI model or method read it |
| When | When it was last read |
| Made from it | The descriptions and note lines that came out of it |

The log is its own locked (encrypted) file on your PC.

### The three checks

1. **Quick check.** Has the file’s size or change time moved? Is there a new mail number? If not, stop. This costs almost nothing.
2. **Fingerprint.** If something moved, compare the content’s fingerprint. Same content (a copied or renamed file) means update the log and read nothing.
3. **Read.** Only now does the AI model read it. This is the slow, expensive step.

If an item is gone, what was made from it goes too. If a check was cut short (a drive unplugged, say), nothing is deleted. Folder search already works this way.

### Your changes win

If you edit or correct something Atlas made, it is marked as **yours**. A later read never writes over it. If new content disagrees with your version, Atlas asks you.

### No full rewrite

A topic note is a list of short lines. Each line remembers which items it came from. New content can add a line, change a line, remove a line or change nothing. Other lines are left alone.

### How often it looks

You decided this on 26 December: all three are choices in a setting, and the first one is the default.

| Setting | What happens | What it costs you |
| --- | --- | --- |
| **Nightly, and when you ask** (default) | Looks once a night while the PC is idle | News can be a day old |
| **Soon after arrival** | Also looks as things come in | Your graphics cards work during the day |
| **Only when you ask** | Nothing happens by itself | Atlas knows nothing new until you ask |

Asking works with all three. Reading waits while Atlas Live is on. How to change it is under “Easy to change” below. I assumed one setting for every source, not one per source.

### When it finds something

You also decided this on 26 December: all three are choices in a setting, and the morning briefing is the default.

| Setting | What happens |
| --- | --- |
| **Morning briefing** (default) | It is listed in your next briefing |
| **Quiet notes** | Atlas keeps its notes current and you see them when you ask |
| **Notification** | You are told when it is found |

In all three the notes are kept up to date. Notifications follow your existing notification and privacy settings. I assumed that if your morning briefing is off, Atlas only keeps the notes.

### When Atlas gets a better reader

You also decided this on 26 December: all three are choices in a setting, and redoing old items only when you ask is the default. New items use the new model in all three.

| Setting | What happens to old items |
| --- | --- |
| **Redo when you ask** (default) | They change only when you ask |
| **Redo slowly at night** | Atlas works through them by itself over many nights |
| **Never redo** | They stay as they are |

A redo never writes over anything you corrected.

### Easy to change

On 26 December you said: “I want a lot of flexibility with all these features and being able to change it through chat or [Atlas] live or other methods. Conveniently is very important.”

So every setting here can be changed by asking in chat, by asking in Atlas Live, or in Settings on either app. A change that lets Atlas read more still follows the usual approval rules.

### When something goes wrong

- A stopped run carries on where it left off.
- An item that cannot be read is tried a few times, then listed as “could not read”. It is never skipped in silence.
- A small local model can get a note wrong, so every line shows where it came from and can be removed.

## Rules it must keep

- Reading and notes stay on the PC’s own model. Nothing goes to a cloud model.
- Emails, screenshots and photos are **outside text** (written by someone else). They never become facts about you and can never make Atlas do something.
- Health, money and other sensitive topics wait for your yes, as memory does now.
- Each source has its own off switch and a list of things to leave out (folders, senders, apps). Each starts off.
- Temporary and private chats are never read. Your topic on/off settings apply.
- Notes are hidden whenever memory lists are hidden. “Stop everything” pauses the reading.
- It never gets new access. It reads only what you already let Atlas read.
- It works in both apps.

## Using saved chats

Today the AI is not given your saved chats. On 22 December you chose to let it read old chats when you ask about the past; that is planned and not built (`docs/MEMORY-FOCUS-PLAN.md`). The first version of this page missed that choice.

Topic notes go a step further, because they are made and used without you asking about the past. You said **yes** to this on 26 December, **off until you switch it on**.

Screen history has a similar rule (no model reads it). So “screenshots” here means **screenshot picture files in a folder you name on the PC**, not screen history.

## What has been built around this

### Already in Atlas

| Part | What it already does | What is missing |
| --- | --- | --- |
| Folder search | Re-reads only files whose size or time moved; drops deleted ones | A renamed file counts as new |
| Recording and video search | The same, at most 2 recordings per search | The same |
| Photo search | Describes only new or changed photos; forgets deleted ones | Runs when you say “index my photos”; a renamed photo is described again |
| Screen history | Does not keep the same words twice in a row | Compares with the last moment only |
| “Tell me when...” watches | Looks only at newer mail; keeps a fingerprint of a web page | Each watch keeps its own place |
| Chat import (ChatGPT, Claude, Gemini exports) | Never reads the same chat twice | Import only |
| Long chats | Keeps exact lines when a chat gets too long | One chat only; nothing carries across |
| Overnight memory tidy | Waits until the PC is idle | A good pattern for timing |

So the pieces exist, but each keeps its own list. Nothing ties them together, and there is no single “delete this and everything made from it”.

### Built by others

- [LlamaIndex](https://developers.llamaindex.ai/python/examples/ingestion/document_management_pipeline/), a toolkit for AI apps, stores a fingerprint per document: unchanged ones are skipped, changed ones are redone.
- [Mem0](https://arxiv.org/html/2504.19413v1), a memory system for AI, handles each new fact as add, update, delete or no change, instead of rewriting everything.
- [Google Calendar](https://developers.google.com/calendar/api/guides/sync) can send only what changed since last time, including deletions.
- [Windows Recall](https://support.microsoft.com/en-us/windows/filtering-apps-websites-and-sensitive-information-in-recall-a4c28bee-e200-4a4a-b60d-c0522b404a5b) lets you leave out apps and websites and delete what was saved from one of them.
- [screenpipe](https://cdn.jsdelivr.net/gh/screenpipe/screenpipe@main/README.md) takes a picture when the screen changes, with an occasional one while it is quiet. It is free for personal use.

These are ideas to borrow. The design does not need any new library.

## What else it can apply to

| Source | How Atlas knows something is new | What you would get |
| --- | --- | --- |
| Photos and screenshots | Fingerprint | Descriptions that stay current |
| Email | The mail number | A short note per message; what someone asked of you |
| Chats | Message number | Topic notes that carry on between chats (off until you switch it on) |
| Folders and Obsidian notes | Size, time, fingerprint | Faster search; a “what changed” summary |
| Recordings and videos | Size, time, fingerprint | No second transcription of a renamed file |
| Calendar | Changes since last time | “What moved since yesterday” |
| Watched web pages | Fingerprint | Already works; could join the log |
| Morning briefing | The log itself | “New since your last briefing” |
| GitHub projects | Commit number | “What changed in my project” |
| Phone notifications | Each notification once | A digest without repeats |

Not included: the story work (another session owns it), and reading phone text messages. Your 26 September decision about reading phone notifications says never text messages, so that needs a new decision first.

## Search copy of email, calendar and texts (built 2026-12-27)

The owner picked "All of the above" for what a running index should cover first (email, calendar, texts
and files). Three more sources of the reading log: `jarvis_index.py` (JARVIS-API section 278). Files were
already covered by folder search. Each is off until one card; no AI model reads the copy. This reverses "not
included: phone text messages" below, for texts only and only when both the phone's reading switch and the
copy are on. Not built: watching the mailbox for new mail as it arrives (it looks hourly at best), calendar
change feeds (the list of events is fetched whole and only changed ones are rewritten), and noticing a text
deleted on the phone.

## Build order

One pull request (one batch of code changes) each, in this order:

1. **The reading log, with photo search moved onto it.** A renamed photo is not described again. The “how often” setting comes with this step.
2. **Chat topic notes**, approved on 26 December and off until you switch it on.
3. **Screenshots.**
4. **Email.**

Each step counts as done when: running it twice reads nothing the second time; changing one item reads only that one; deleting one item removes what came from it.

## Your choices

All four are decided. Nothing is approved for building yet.

### 1. How often should Atlas look for new things?

**Decided (26 December):** all three are choices in a setting, and **nightly, and when you ask** is the default. See “How often it looks” above.

### 2. When it finds something worth knowing, what should it do?

**Decided (26 December):** all three are choices in a setting, and **the morning briefing** is the default. See “When it finds something” above.

### 3. When Atlas gets a better reader (a new model), what about old items?

**Decided (26 December):** all three are choices in a setting, and **redo when you ask** is the default. See “When Atlas gets a better reader” above.

### 4. May topic notes be made from your saved chats? (needed before step 2)

**Decided (26 December):** yes, and **off until you switch it on**. See “Using saved chats” above.
