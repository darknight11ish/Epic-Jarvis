# Simpler cloud settings: the approved design

**Status: APPROVED by the owner on 2026-12-22. Built on 2026-12-27** (not yet tried on the PC or the phone; the card for a hand-picked cloud model, step 1, is not built). Written 2026-12-22 from the code on
`main`. The owner asked to approve a design before any settings code changes, and
answered its first two questions the same day (see "What you decided").

"The cloud" here means an AI model that runs on another company's computers
(for example DeepSeek). Everything else Atlas does runs on your PC.

## The short version

Today there are about 18 cloud settings you can change, in several places, and
some of them do nothing. The design is **one main choice**, the same on the PC,
the phone and in chat:

```
Cloud help:   ( ) Off   (•) Ask every time   ( ) Ask once per chat
Service:      DeepSeek
This month:   $0.42 of $5.00
Advanced  >
```

- **Off:** nothing is sent to a cloud AI, by anything.
- **Ask every time** (the starting choice): Atlas answers on your PC. When the
  cloud could help, or you ask for it, you see the exact words and tap "Send it".
- **Ask once per chat:** you see the words and tap for the first one. Later
  questions of that kind in the same chat go **without showing you the words
  first**.

## What is wrong today

| Problem | What that means for you |
|---|---|
| The "escalation" switch says a question may go "without asking you first" | It does not. Since "show the words first", it only makes the offer appear. |
| GitHub mode says the same about GitHub questions | Same. |
| Project "Auto-Route" | It has no button in either app, and chat answers never consult it. It changes nothing. |
| "Code review": how much to send (3 settings) | Only the code review card would read them, and that card cannot send. |
| The code review card | It can only send to DeepSeek, and code is never allowed to DeepSeek, so it always stops. Nothing calls it either. |
| 7 kinds of cloud help, each with its own level | Only in the PC's Presets menu. Not on the phone, not in chat. |
| `show_words_first` | A hidden line you can add to the config file that turns off "show the words first". |
| Choosing a cloud model by hand | Sends without showing you the words. |
| "Send it, and yes for this session" | Later questions of that kind go without showing you the words, for 2 hours. |

The last three go against your rule that **nothing is sent without you seeing the
words and tapping**. The design has one exception to that rule: "Ask once per chat", which you turn on yourself.

## The design

### 1. The main choice

| | Off | Ask every time | Ask once per chat |
|---|---|---|---|
| Atlas suggests the cloud | never | when your PC's answer failed or the question looks hard | the same |
| You type "send this to the cloud: ..." | told it is off, and where to change it | you see the words, then tap | you see the words and tap the first time |
| A private question, or a chat that read a web page, email or file | stays on the PC | stays on the PC | stays on the PC |

**What "once per chat" covers.** Your tap is for one chat and one kind (one row
under Advanced). Every later question still goes through the privacy checks and
the money limit, and its answer shows what was sent. It asks again in a new chat,
after two hours, after a restart, or when you change the setting.

The privacy checks are not settings. They always run, whatever you choose. One of
them is a list of private words, and **a list can never be complete**. That is
why you see the words before they go. Under "once per chat" you see only the
first ones, so a missed private word could be sent without you seeing it first.

**Changing it.** Turning the cloud **down** happens at once, from anywhere
(Off, or from "once per chat" back to "every time"). Turning it **up** needs one
approval card on the PC, as the escalation switch does today. If Atlas cannot
read the saved choice, it behaves as **Off** and says so.

### 2. What stays in view

- **Service:** which company answers. Adding its key stays on the PC.
- **Money:** this month's spending and your limit. The limit works as today.
- **Lockdown** is not a cloud setting and stays where it is. When it is on, the
  cloud card says "Lockdown is on, so nothing is sent".

### 3. Advanced

Four rows instead of thirteen:

| Row | Choices | Starts at |
|---|---|---|
| Questions (and second tries) | Suggest it / Only when I ask / Never | Suggest it |
| Code (review, debugging, planning) | Suggest it / Only when I ask / Never | Suggest it |
| Research and long writing | Suggest it / Only when I ask / Never | Only when I ask |
| Code goes to | OpenRouter (keeps nothing) / OpenAI | OpenRouter |

### 4. In chat

Ask "what are my cloud settings?" and get one reply with all of it:

> Cloud help is on "Ask every time". Questions go to DeepSeek, and code goes to
> OpenRouter. You see the exact words before anything is sent. This month:
> $0.42 of $5.00. Research and writing go only when you ask. Lockdown is off.

You could also say: "turn the cloud off" (at once), "set the cloud to ask every
time" or "ask once per chat" (one card when it turns the cloud up), "never use the cloud for code", "only use the cloud for writing when
I ask", "send code to OpenAI".

The old sentences keep working. "Turn on cloud escalation" means "Ask every
time".

### 5. What is removed

| Removed | Why |
|---|---|
| The escalation switch | The main choice replaces it. |
| GitHub mode's cloud part | GitHub mode keeps its tools. |
| Project Auto-Route | It does nothing today. |
| "How much code to send" (3) | It does nothing today. A code card shows everything it sends anyway. |
| `show_words_first` | It only exists to switch your rule off. |
| Sending by hand-picking a model without a card | It shows the card instead. |
| "Send it, and yes for this session" | "Ask once per chat" replaces it, chosen on purpose in settings. |
| `degrade_chain` in the config file | There is only one cloud route now. |

`complexity_threshold` (how hard a question must look) and the per-minute and
per-day limits stay in the config file as quiet safety settings.

### 6. Moving your current settings

Atlas moves them once, and **never makes the cloud more open than it was**:

- No service chosen: "Off". Service chosen: "Ask every time". Nobody is moved to
  "Ask once per chat".
- Each new Advanced row takes the **strictest** of the old kinds inside it.
- You are told once, in plain words, what moved where.

## Other work this affects

- **Atlas Live's cloud settings** (draft pull requests 2208 to 2226) add five
  more settings, including a "standing" approval that sends without a tap. They
  should follow the main choice before they are merged: Off means Live stays on
  the PC, "standing" is removed, and Live asks every time or once per chat as the
  main choice says. Sending your voice to Google stays a separate yes.
- **"How sure is Atlas" and the cloud second opinion** (pull requests 2289 and
  2290): a second opinion counts as a "second try" under Questions. It gets no
  new setting and uses the same money limit.
- **The cloud brain design** (`CLOUD-BRAIN-DESIGN.md`): this follows its "one
  carded question at a time" shape. It does not give the cloud your memory,
  files or email.

## Later: the cloud helping with bigger jobs

Pictures and diagrams, changes across many files, several jobs at once with a
progress list. Not part of this work, but the settings leave room for it. The
rules such a job would follow:

1. One card **before** it starts, showing everything that will be sent, the most
   it can cost and how many times it may send.
2. Anything not on that card needs a new card.
3. The cloud only sends answers back. Your PC makes changes and runs tests.
4. A progress list with a Stop button for each job.

The code review card already does rules 1 to 3. Making it work is the first step.

## Building it, in small pull requests

1. **Honest words and closed gaps:** fix the "without asking" wording, remove
   `show_words_first`, show the card for a hand-picked model.
2. **The one saved choice** on the PC, the move from old settings, and the
   "what are my cloud settings?" reply.
3. **The new cloud card** on the PC and the phone; remove the old controls.
4. **Advanced rows** on both, and by chat.
5. **Live** follows the main choice.

Each step gets tests, and an audit of both apps after step 4.

## What you decided (2026-12-22)

1. **Both ways of asking are offered.** "Ask every time" is the starting choice,
   and "Ask once per chat" can be chosen.
2. **Off stops everything**, including cloud jobs such as Atlas chatting with
   another AI service, cloud grading of a quiz and the cloud second opinion. Each
   says the cloud is off and where to change it.

3. **The trade-off of "once per chat" is accepted** because you have to turn it
   on: later questions go without showing you the words first. Your answer:
   "OK, it's opt-in". "Ask every time" stays the starting choice.

4. **What "once per chat" covers, and the design, are approved.** One yes covers
   one chat and one kind of help, and it asks again after 2 hours, a restart or a
   settings change. Your answer: "Yes, that's right".

## Not checked

This comes from reading the code. Nothing was tried on the PC or the phone, and
the draft pull requests were read from their descriptions only.
