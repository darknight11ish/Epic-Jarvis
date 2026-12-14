# NFC tags and automation apps on the phone

Since 2026-12-12 you can make Atlas do a few things on your phone by tapping
an NFC tag, or from an automation app such as Tasker, MacroDroid or Automate.
This works the same on stock Android and on GrapheneOS, and needs no Google
services and no extra permission.

**Status:** built and tested by unit tests (`AtlasTriggersTest`). Not yet tried
with a real tag on a real phone.

## What a tag or an automation can do

Only these seven things. Each is something a shortcut, the widget or a
notification already does, so a tag cannot do anything the app could not
already do with one tap. None of them approves, sends, buys or changes a
setting, and everything still waits behind App lock.

| Name | Tag address | What it does |
|---|---|---|
| talk | `atlas://do/talk` | Opens Atlas listening, as if you pressed the microphone. |
| live | `atlas://do/live` | Opens the Atlas Live screen. You press Start. |
| note | `atlas://do/note` | Opens Atlas with the quick-note box ready. |
| brief | `atlas://do/brief` | Asks Atlas "Brief me now." |
| missed | `atlas://do/missed` | Asks Atlas "What did I miss?" |
| calendar | `atlas://do/calendar` | Opens your calendar in Atlas. |
| work | `atlas://do/work` | Opens Atlas's Work list (background jobs). |

## Setting up an NFC tag

You need a blank NFC tag (NTAG213 or similar stickers are cheap) and any NFC
writing app. Atlas does not write tags itself.

1. Install an NFC writing app (for example "NFC Tools").
2. In it, choose **Write**, then **Add a record**, then **URI / custom URL**.
3. Type the tag address from the table, for example `atlas://do/live`.
4. Choose **Write** and hold the tag to the back of the phone.
5. Test it: with the phone unlocked, tap the tag. Atlas opens and does that
   one thing.

Ideas: a tag by the bed set to `brief`, one in the car set to `live`, one on
the desk set to `note`.

A tag with any other `atlas://` address only opens Atlas and shows "That tag
isn't one Atlas knows, so nothing happened." Atlas reads nothing else from a
tag, so a stranger's tag cannot make it do anything else.

## Using an automation app (Tasker example)

Automation apps start Atlas with an Android "intent".

1. In Tasker, make a new **Task**, add the action **System → Send Intent**.
2. Set **Action** to one of these:
   - `com.jarvis.client.action.START_VOICE` (talk)
   - `com.jarvis.client.action.OPEN_LIVE` (live)
   - `com.jarvis.client.action.QUICK_NOTE` (note)
   - `com.jarvis.client.action.ASK_BRIEF_ME` (brief)
   - `com.jarvis.client.action.ASK_WHAT_DID_I_MISS` (missed)
   - `com.jarvis.client.action.OPEN_CALENDAR` (calendar)
   - `com.jarvis.client.action.OPEN_WORK` (work)
3. Set **Package** to `com.jarvis.client` and **Class** to
   `com.jarvis.client.MainActivity`.
4. Set **Target** to **Activity**.
5. Attach the task to a **Profile**, for example "when the car's Bluetooth
   connects, open Live", or "every weekday at 7:30, brief me".

These action names are kept stable on purpose: a test fails if one is renamed,
so a routine you set up does not break silently after an update.

## What is deliberately not here

- **No web links.** A web page cannot fire these; the tag address works only
  from an NFC tag.
- **No free text in.** A tag or automation cannot type a question or a command
  into Atlas, because that would let anyone's tag speak as you.
- **No events out.** Atlas does not broadcast "an approval is waiting" or
  similar to other apps: any app on the phone could read such a broadcast.
  For alerts, use Atlas's own notifications.
- **Starting Live is still your press.** The `live` trigger opens the screen;
  starting it needs the app's own proof, which no tag or other app has.
