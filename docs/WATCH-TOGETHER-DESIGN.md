# Watching a video together

2026-12-23. The owner asked: "What about reacting to something I'm watching on my screen ... help analyze and discuss this YouTube video I'm playing real time", then "Do all 3 in the order that makes sense" (a preview, following the captions, captions and pictures), and "I would like the active listening to tie into the other learning tools I have built into Atlas too".

**Status: built, tested with stand-ins only.** Never tried against YouTube, a real Windows player, a real phone or the real model.

## How it works

1. **The link.** The owner gives a YouTube link by chat, on the PC's Brain (Work, under "Quiz me on a text") or on the phone's Quiz page. `jarvis_youtube.py` raises its ONE card for that link, and only a yes reads the caption text.
2. **Where the video is.** On the PC, from Windows' own media controls (`jarvis_media.players`). On the phone, from Android's media sessions (`WatchClock.kt`), which need Android's "Notification access"; the phone sends the time, playing or paused, speed and length, and nothing else. If neither works, the owner says it ("I'm at 3:20"). A pause, a skip, a changed speed and an ad (its length does not fit) are all handled.
3. **Talking about it.** The owner's question gets the last two minutes of captions, and earlier parts that match it. Parts the video has not reached are left out unless the owner asks about the ending or the whole video.
4. **Moments.** Plain rules over the captions find laughter, applause, a surprise, tension, a key point or a question. One `watch_along` event says which kind and how strong. The animals and the classic faces nod, glow or cheer. Each of the fifteen characters has a reaction of its own to every kind but music (2026-12-24, `docs/CRITTERS.md` "Reacting to a video"); a tense one is held for nine seconds at most. They start on. "The face reacts to the video" switches them off, "Keep the reactions small" keeps the hands still, and both work by asking.
5. **Learning.** The last minutes, the saved moments, the video so far or all of it go to the tools Atlas already has: the quiz, the tutor and checked study notes. Nothing here is a second copy of any of them.
6. **Looks at the screen (off by default).** For slides and text the captions miss, while a video plays on the PC. Every look goes through "Watch with me", so its sign shows, and its never-look list, pause rules and hiding of secrets hold. Only the words are kept, in memory.

## One sentence, several steps (2026-12-25)

The owner's ask: "turn on the floating icon and load this YouTube video on my phone and watch it with me and help me comprehend it and create a questionnaire <link>". The sentence is cut into parts (`jarvis_watch_along.compound`) and every part must be one known request: open the video, show the floating icon, watch or understand it, make a quiz. The caption reader's one card lists the steps; there is no new card, tier or permission rule.

- **Open on the PC:** the video's own address, in the PC's web browser.
- **Open on the phone:** the phone takes the step (`take_steps`) and builds the address itself from the video id. Android stops an app in the background from opening another one unless it may "draw over other apps"; without that, or on a locked phone, a notification to tap is posted and Atlas says so.
- **The floating icon** is the phone's own setting. Android's "draw over other apps" is the owner's alone to give; without it Atlas says the icon is not showing.
- **The phone must be reachable:** its app has to be connected within two minutes of the yes, or Atlas says it got no answer.
- **The quiz** is made when the video ends. It cannot be pushed into a chat: the status says it is ready, the phone posts a notification, and "quiz me" gives it.

## It is always plain to see

The PC's bar has a strip with "Stop watching" and the Brain's block says it too. The phone says it on Home and in its ongoing notification, both with Stop. While looks are on, "Watch with me"'s own badge shows as well.

## Two rules this touches

- **"A picture is taken only when you ask"** (2026-09-28; `docs/SCREEN-DESIGN.md`, "never in the background"). Following captions takes no picture and keeps that rule. The timed looks bend it, so the owner was asked, and chose "Yes, with a switch" (2026-12-23): off until turned on with a card, the sign on the whole time, and only while a video is watched together. Everywhere else the old rule stands.
- **A quiz from outside text cannot be kept as study cards** (section 14 of `docs/STUDY-FROM-TEXT-DESIGN.md` left it open). Asked, the owner chose "Yes, the ones I pick" (2026-12-23): the questions ticked after a video's quiz become study cards, each marked "From a video's captions", because captions can be wrong. Other outside text still cannot be kept.

## What it does not do

It never hears or sees the video. A joke that the captions do not mark gets no laugh. A video without captions cannot be followed. Stopping does not close the video or turn the floating icon off. A video on another device than the one Atlas follows needs the time typed in.

## The work it gives the PC

Following captions costs next to nothing: a time check twice a second. A timed look costs one screen reading, and Atlas measures its own: "how much work are the screen looks" answers from real looks on that PC, or says it has none yet.

## To try on the real devices

1. A video in the browser and in the YouTube app: start, pause, skip, change speed, an ad.
2. A question while it plays, and one about the ending.
3. A quiz, notes and a lesson from the last five minutes.
4. The strip, the phone's notification and both Stop buttons.
5. The looks switched on for ten minutes, then the measured load.
6. One sentence with every step, typed on the phone and said in Live on the PC: the card's list, the video opening, the icon (with and without "draw over other apps"), the notification on a locked phone, and the quiz at the end.
7. A comedy clip and a tense one with a character on, on the PC and the phone: do its reactions fit, and are they too much?
