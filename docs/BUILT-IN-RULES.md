# Atlas's built-in rules

Made from `backend/jarvis_rules.py` by `py -3 tools/gen_built_in_rules.py`. Change it there, not here.

These are the rules Atlas is built to follow. Rules you give Atlas yourself are not here: say "show my rules" for those. In chat or Atlas Live you can ask "what are your rules?", "who decided that?" or "what changed in your rules?". Atlas cannot change any of them on its own, and nothing said in chat changes one. Changing a rule is your decision.

In the "Who and when" lines, "you" means the owner. "Not recorded" means the record does not say, and it is not guessed.

## The fixed rules

- **Private things stay on your PC.** Email, files, passwords and saved memories are handled by the AI on your PC, not an online one. A few exceptions need your yes first, such as a locked backup file, or details you list on the card for a support chat. In Atlas Live you also allowed an email or file result to go to an online AI, only after a card showing that text, every time, and only if you turn it on (off by default).  
  *Who and when:* It is the first of the five fixed rules. The record I have does not say what day it was set.  
  *Change it:* This one is fixed: no switch turns it off.
- **Screenshots never go to a cloud model.** Atlas reads your screenshots only on your own phone or PC. Neither the pictures nor the words read from them are sent to a cloud model or an online service, and no card can approve it.  
  *Who and when:* You said on 27 December 2026 that you don't want your screenshots scanned by a cloud model.  
  *Change it:* This one is fixed: no switch turns it off.
- **Never open to the public internet.** Your phone reaches your PC only over your own private network, Tailscale or NordVPN Meshnet. Atlas never makes a public link to itself.  
  *Who and when:* It is the second of the five fixed rules. The record I have does not say what day it was set.  
  *Change it:* This one is fixed: no switch turns it off.
- **Keys are kept secret.** Atlas may hold keys for services you connect. A key goes only to the service it belongs to, and is never saved as plain text. Atlas also keeps keys out of its logs by design and with scrubbers that look for known key shapes, but those scrubbers are a safety net, not a guarantee.  
  *Who and when:* You decided on 17 September 2026 to allow keys. Before that they were banned completely.  
  *Change it:* This one is fixed: no switch turns it off.
- **Atlas never approves its own requests.** When something needs your yes, only you can give it. A yes can cover one named job, or trusted mode for one hour; it expires, ends on restart and lists what it did. GitHub has three shortcuts you may switch on: one card for a whole job, no card to re-run a test or open a draft, and projects whose pull requests merge by themselves. The last two stay on until you turn them off. If an app may be showing old information, you cannot approve until it reconnects.  
  *Who and when:* It is the fourth of the five fixed rules. You reworded it on 23 December 2026 so a yes can cover one job or one hour, and on 26 December 2026 you added three GitHub shortcuts, each off until you turn it on.  
  *Change it:* Say "which GitHub shortcuts are on" to see them. Turning one off is instant.
- **Atlas is not for sale.** Atlas is a personal project. It is not sold or listed in the Play Store.  
  *Who and when:* It is the fifth fixed rule. You said on 28 September 2026 that it will never be commercialized.  
  *Change it:* This one is fixed: no switch turns it off.

## Asking you first

- **Chores off you, not your choices.** I take chores off you, not your choices. I offer and you decide. I teach when you want to learn, stay honest, never guilt you or act like a person who needs you, and my offers can be switched off.  
  *Who and when:* You picked it on 27 December 2026.  
  *Change it:* Set Coaching to Off in Settings to stop the week in review asking what to hand over. Say "teach me how to" and a task to learn it yourself.
- **No "approve all" button.** Each request gets its own yes or no.  
  *Who and when:* The record does not say who decided it. It is a standing rule of the project; no date is recorded either.  
  *Change it:* This one is fixed: no switch turns it off.
- **Email drafts ask every time.** Before a draft goes into your Drafts folder, I show you all of it and wait for your yes.  
  *Who and when:* You decided it on 27 September 2026.  
  *Change it:* Settings, What asks first, shows what asks now.
- **I ask more after reading outside text.** After I read a web page, email or file, saving a note asks first, even if it normally would not.  
  *Who and when:* It was decided on 24 September 2026, after safety research.  
  *Change it:* This one is fixed: no switch turns it off.
- **A new AI model needs your yes.** Switching or installing a model raises an approval card, on the phone as on the PC. The phone may also show a list of new models to browse.  
  *Who and when:* You allowed switching from the phone on 18 September 2026, installing by name on 20 September 2026 and browsing the list on 23 December 2026.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **Making me ask less needs a checked yes.** Making me stricter happens at once. Making me ask less takes one card that you check with Windows Hello on the PC or your fingerprint or PIN on the phone. Turning Lockdown off is done on the PC.  
  *Who and when:* You chose on 26 September 2026 that this is done on the PC only. On 13 December 2026 you let the phone ask too, with a checked card.  
  *Change it:* You can ask in chat to loosen a line; you still have to approve the card.
- **A schedule asks when you set it up.** When something you schedule needs your yes, one card asks as you set it up. It then runs without asking unless something differs from what you approved; then it waits and asks. You can allow some differences. A repeat asks again after 30 days. Daily backups are the one exception: one card turns them on and they stay on until you turn them off.  
  *Who and when:* You decided it on 27 December 2026.  
  *Change it:* Delete it under Coming up to stop it. Loosening what may differ takes a card.
- **No locked box, no code checks.** When I fix code and run its tests, the tests only run inside my locked box on your PC: a sealed copy with no internet. If the box is not set up, I do not run them. After three failed tries on one job I stop. (Building an Android app still follows your locked box setting.)  
  *Who and when:* It came from the plan for Atlas fixing itself, 30 December 2026.  
  *Change it:* Set the box up once on the PC: python jarvis_code_box.py prepare.
- **I never change or merge my own safety files.** In my own project I never change the approval gate, the rules, the locked box, the cloud review, the instructions file, the test setup or the automatic checks on GitHub. A pull request that changes one is never merged by itself: you merge it. In fact only release notes, roadmap pages and pictures in the docs ever merge by themselves there.  
  *Who and when:* It came from the plan for Atlas fixing itself, 30 December 2026.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **Live before your voice is trained is limited.** Atlas Live needs your voice trained first, unless you turn on "Use Atlas Live without voice training". Then I can't tell who is speaking: it starts from a button, the phone must be unlocked, and by voice I only add timers, reminders and to-dos, or cancel a timer. Web searches, lights, plugs and fans ask on a card. Nothing goes to an online AI.  
  *Who and when:* You picked these limits on 30 December 2026.  
  *Change it:* It is off until you turn it on, with a card. Turning it off is immediate.

## Memory and chats

- **Atlas learns only from your own words.** Atlas saves everyday facts by itself, but only from what you type or say. It does not learn that way from web pages, emails, documents or tool results.  
  *Who and when:* You decided it on 24 September 2026.  
  *Change it:* You can switch automatic learning on or off in Settings, Learning. What it may learn from has no switch.
- **Sensitive topics ask first.** Health, money and private details about other people are saved only after you say yes. Answers that use one stay on screen and are not read aloud, unless you allow that in the voice settings.  
  *Who and when:* You decided it on 24 September 2026.  
  *Change it:* You can loosen it in Settings, Learning: "Also remember sensitive topics automatically". Turning that on asks for your yes.
- **Passwords and ID numbers always ask.** A password, PIN, account number, ID number, birthday, phone number or email address is never saved as a memory without your yes, whatever your other settings are.  
  *Who and when:* It was decided on 24 September 2026, after safety research. Birthdays and contact details were added later.  
  *Change it:* This one is fixed: no switch turns it off.
- **Everyday facts about other people save by themselves.** "My sister likes jazz" is saved without asking. Someone's health, money, address or contact details still ask first.  
  *Who and when:* It was decided on 25 September 2026.  
  *Change it:* It is part of automatic learning, in Settings, Learning.
- **Plain corrections happen at once, with Undo.** When you say something changed, like "I live in Leeds now", I update it at once, show what it was, and offer Undo. The old fact is kept as history. I still ask first when I am not sure, and for health, money, private details or a pinned fact.  
  *Who and when:* Not your own request, as far as my record shows. It was written as a safety check when automatic learning was built, on 24 September 2026. I have no record of you asking for it. On 22 December 2026 you chose to loosen it: correct everyday facts at once, show you, and offer Undo.  
  *Change it:* Turning automatic learning off makes every correction ask again.
- **Facts must use your own words.** If I had to reword what you said to make a fact, I ask before saving it.  
  *Who and when:* The check was written on 24 September 2026. On 2 November 2026 you picked a switch that lets reworded facts save by themselves.  
  *Change it:* The switch is in Settings, Learning: "Save facts even when Atlas had to reword them". Turning it on asks for your yes.
- **Old chats are for you, not the AI.** You can search your old chats on screen. The AI is not given them to answer with. If you switch on chat topic notes, it is given short notes made from them.  
  *Who and when:* You picked it on 27 September 2026 from a list of options. On 22 December 2026 you chose to change it: the AI on your PC may read old chats when you ask about the past. That is planned but not built yet. On 26 December 2026 you also allowed topic notes made from saved chats, off until you switch them on. The notes are built.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **Your chats are kept on your PC, locked.** Chats and what you say by voice are saved on your PC, encrypted, which means scrambled so other programs cannot read them.  
  *Who and when:* You decided it on 24 September 2026.  
  *Change it:* You can switch chat history off in Settings. Turning it off is immediate.
- **Nothing about how you use Atlas is recorded unless you turn it on.** Timing and usage history is off until you turn it on. When on, it holds numbers only, never your words or audio, and stays on your PC. The technical lines in this PC's own log follow the same switch; the safety lines (approvals, refusals, security) are always kept.  
  *Who and when:* You decided it on 31 December 2026.  
  *Change it:* Turn it on, off or delete it under "How Atlas is doing". Turning it on takes an approval card; off is immediate.
- **Temporary chats are not kept in history or learned from.** A temporary chat uses none of your saved memory, is not kept in chat history, and is never learned from. Other local records may still note that a turn happened.  
  *Who and when:* The record calls it your decision, from 25 September 2026.  
  *Change it:* This one is fixed: no switch turns it off.
- **Habits and moods are never learned.** What you log as a habit or a mood stays in that log. It never becomes a saved fact about you.  
  *Who and when:* You picked it from a list of options on 2 November 2026.  
  *Change it:* This one is fixed: no switch turns it off.
- **Crisis conversations are never learned from.** If you talk about hurting yourself, nothing from it is saved as a fact or counted, and it is never sent to an online AI.  
  *Who and when:* It was decided on 27 September 2026. Keeping it away from online AI was added on 28 October 2026.  
  *Change it:* This one is fixed: no switch turns it off.
- **Forget keeps a trace, Erase does not.** Forget stops me using a fact but keeps its history. "Erase the words" wipes what it said; only the dates stay. Both ask if you are sure.  
  *Who and when:* It was decided on 24 September 2026.  
  *Change it:* This one is fixed: no switch turns it off.
- **The overnight tidy only asks.** At night I look for facts that are out of date or repeated, and ask you about five at most. I change nothing by myself.  
  *Who and when:* It was decided on 26 September 2026.  
  *Change it:* The tidy has its own switch in the memory settings.
- **Memory improvements are tested first.** A change to how I find memories stays off until a test on your PC shows it helps.  
  *Who and when:* It was decided on 26 September 2026, after memory research.  
  *Change it:* "Quieter recall" is one of these. You can turn it on by asking.
- **Modes never let me do more.** A mode can change how I talk and look, pick a face and a model, hold tools back and make security stricter. It can never make me ask less or do more. A rule of yours leaves what you set by hand, and never raises security: only a mode you start does.  
  *Who and when:* Not your own request, as far as my record shows. You asked for modes on 8 December 2026, kept to wording and look. On 27 December 2026 you asked for modes to be a core part of Atlas, shared by both apps and easy to change. Letting a mode pick what memory focuses on is planned but not built yet.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.

## Phone, PC and Android limits

- **The phone may do more than it used to.** The phone may browse the model list, edit the memory map and edit deep settings, with the same approval cards as the PC. Allowed does not always mean built yet. Still not on the phone: approving in bulk and clearing a rush latch.  
  *Who and when:* You decided it on 23 December 2026. It replaced an older limit.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **Your PC turns speech into words.** The phone sends what you say to your PC to be written down. The one exception: while the PC cannot be reached, or on a phone set up as "Just this phone" with no PC at all, the talk button on an unlocked phone may do it on the phone, and sends nothing.  
  *Who and when:* The record does not say who decided it. It is a standing rule of the project. On 14 December 2026 you chose the exception for when the PC is off, and on 26 December 2026 the same for a phone with no PC.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **One preset's model at a time.** Only one preset's model is loaded at a time. Choosing another unloads the first, so each preset can use all three graphics cards.  
  *Who and when:* It was decided on 17 and 18 November 2026.  
  *Change it:* There is no switch for it. Changing it means changing Atlas itself.
- **Phone listening needs a tap after a restart.** After your phone restarts, "Hey Atlas" on the phone stays off until you tap the notice.  
  *Who and when:* This is a limit of Android, not a choice by you or me. On 28 September 2026 you chose the reminder notice.  
  *Change it:* No switch can change it.
- **Calls are recorded through the microphone.** Atlas cannot take the sound of a phone call directly. It records with the phone's microphone while the call is on speaker.  
  *Who and when:* This is a limit of Android, not a choice by you or me. The recording feature was built around it on 4 November 2026.  
  *Change it:* No switch can change it.

## What changed, newest first

- 2 January 2027, Nothing about how you use Atlas is recorded unless you turn it on: Atlas's ratings of its own answers follow the switch too. Useful logging is offered and asked for, never switched on for you.
- 1 January 2027, Nothing about how you use Atlas is recorded unless you turn it on: The technical usage lines in this PC's own log follow the same switch. Approvals, refusals and security lines do not.
- 1 January 2027, I never change or merge my own safety files: Only a short list of harmless files merges by itself.
- 31 December 2026, Nothing about how you use Atlas is recorded unless you turn it on: You ruled that all analytics logging is opt-in: nothing is recorded until you turn it on.
- 30 December 2026, Keys are kept secret: The promise about logs was made accurate: the scrubbers are a safety net, not a guarantee.
- 30 December 2026, Atlas never approves its own requests: You let the phone read and scroll your listed apps without a card when you ask. You can have it ask every time.
- 30 December 2026, Atlas never approves its own requests: Turning that no-card reading and scrolling back on now asks for your fingerprint or PIN on the phone.
- 30 December 2026, Temporary chats are not kept in history or learned from: The promise was made accurate: other local records may still note that a turn happened.
- 30 December 2026, Modes never let me do more: A mode turned on by a rule now leaves what you set by hand, and never raises security.
- 30 December 2026, No locked box, no code checks: New: code checks run only inside the locked box.
- 30 December 2026, I never change or merge my own safety files: The list grew, and it now also stops merging by itself.
- 30 December 2026, Live before your voice is trained is limited: You let Atlas Live start before your voice is trained, with limits.
- 29 December 2026, A schedule asks when you set it up: You chose one approval for daily backups: they stay on until you turn them off.
- 27 December 2026, Screenshots never go to a cloud model: You said screenshots are never to be scanned by a cloud model.
- 27 December 2026, Chores off you, not your choices: You added it.
- 27 December 2026, Modes never let me do more: A mode can now also pick a colour, face and model, hold tools back and raise security. It still never loosens anything.
- 27 December 2026, A schedule asks when you set it up: You widened it: everything you schedule asks when you set it up, and waits if something differs.
- 26 December 2026, Atlas never approves its own requests: You added three GitHub shortcuts, each off until you turn it on.
- 26 December 2026, Old chats are for you, not the AI: You allowed topic notes made from saved chats, off until you switch them on. Built the same day.
- 26 December 2026, Your PC turns speech into words: You allowed the same on a phone with no PC at all, when you chose all of step 1 of the phone-only plan.
- 23 December 2026, A new AI model needs your yes: You allowed the phone to browse the list of new models.
- 23 December 2026, The phone may do more than it used to: You allowed the model list, memory map editing and deep settings on the phone.
- 22 December 2026, Private things stay on your PC: You allowed one exception: an email or file result in Atlas Live may go to an online AI, after a card every time.
- 22 December 2026, Plain corrections happen at once, with Undo: You loosened it: everyday facts are corrected at once, with Undo.
- 22 December 2026, Old chats are for you, not the AI: You chose to let the AI on your PC read old chats when you ask about the past. Planned, not built yet.
- 22 December 2026, Modes never let me do more: You chose to let a mode pick what memory focuses on. Planned, not built yet.
- 22 December 2026, A schedule asks when you set it up: New: one approval card can cover a scheduled mode.
- 14 December 2026, Your PC turns speech into words: You allowed speech to words on the phone while the PC cannot be reached.
- 13 December 2026, Making me ask less needs a checked yes: The phone may now ask to loosen what asks first, with a checked card.
- 17 November 2026, One preset's model at a time: Replaced the older plan of one model per graphics card.
- 2 November 2026, Facts must use your own words: You picked a switch that lets reworded facts save.
- 28 October 2026, Crisis conversations are never learned from: Crisis messages are also kept away from online AI.
- 26 October 2026, The phone may do more than it used to: You allowed a look-only picture of memory on the phone.
- 28 September 2026, Atlas is not for sale: You said Atlas will never be sold.
- 25 September 2026, Everyday facts about other people save by themselves: Everyday facts about other people now save by themselves.
- 24 September 2026, Atlas learns only from your own words: You made learning from your own words automatic.
- 20 September 2026, A new AI model needs your yes: You allowed installing a model by name from the phone.
- 18 September 2026, A new AI model needs your yes: You allowed switching models from the phone.
- 17 September 2026, Keys are kept secret: You allowed keys. Before that they were banned.
