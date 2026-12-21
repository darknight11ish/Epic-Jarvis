# Animation review: Atlas desktop and Android (2026-12-20)

This is about everything that moves **except** the face models themselves. No code was changed.

## How this was checked, and what it can't tell you

| | Read the code | Tried it |
|---|---|---|
| Desktop | Yes | Partly. The real screens ran in a hidden browser with made-up data, not your installed Atlas. |
| Android | Yes | Partly. On the OnePlus: tabs opened, scrolled and closed. Android's late-frame count was read. No video (this phone blocked saving it). |

So nothing here judges how pleasant it **feels**. Takeover, approval cards and the back swipe were not tried on the phone.

## Phone smoothness (OnePlus)

A "late frame" is one the phone did not draw in time, which you can see as a stutter.

| Screen (open, scroll, back) | Frames drawn | Late |
|---|---|---|
| Help | 142 | 2% |
| Settings | 104 | 3% |
| Brain | 138 | 5% |
| Jobs | 27 | 15% (4 frames) |
| Reminders | 34 | 21% (7 frames) |

Most screens are smooth. Jobs and Reminders had a few slow frames, but they drew so few that one run can't tell you much. Another session was using the phone at about the same time, which may have affected these numbers.

## The short verdict

- **Effective:** mostly. The motion is short, consistent and never in the way.
- **Fun:** the faces carry nearly all of it. The rest of the app is functional.
- **Customizable:** fair on the phone, weak on the desktop.
- **Cutting edge:** no. It is tidy and careful. The biggest gap is showing you what Atlas is doing when it takes control. (This verdict is my judgement, not a measurement.)

## What works

**Desktop**
- One shared set of speeds (90, 160 and 260 ms) and one shared curve.
- The quick bar eases open, and an approval card eases in there.
- Small touches in the code: words fade in as an answer arrives, the mic pulses, progress bars sweep. I did not see these run.
- Turning off "Animation effects" in Windows is respected.
- Faces react: a nod when a fact is saved, a glow when a long answer is ready, a cheer when you tick off a to-do.

**Android** (from the code)
- Screens fade and rise. The back swipe follows your finger.
- Buttons press in slightly, cards can be swiped, Home items move smoothly.
- The Live screen glows with whoever is talking.
- Seven different buzzes, with Off / Light / Normal / Strong.
- Android's "Remove animations" is respected. There is a "Screen transitions" switch, and Motion "Follow phone / Calm" for the face.

## When Atlas takes control

This is the weakest area.

**PC.** The widget shows "Atlas is working on your screen", a timer and Stop. The line appears with no animation. I found no other sign: nothing marks where it is about to click, and the code behind the line opens no window of its own. So with the widget closed, I expect you would see only the mouse moving. "Watch with me" and Live both get an always-on-top badge; mouse control does not.

**Phone.** You ask, approve a card, and Atlas taps inside the other app. I found no floating marker, no outline and no buzz for the tap itself.

**Face.** "Working" uses the same look as "thinking" on both apps. On the phone, "paused" does too. So the face can't tell you "I have your mouse" from "I'm pondering".

## Other gaps

- **Desktop:** after you decide, the approval card just vanishes. There is no "done" moment.
- **Desktop widget:** the approval card pops in with no animation.
- **Desktop Brain window:** the tab colour fades, but the page under it just swaps. Settings has no animation at all.
- **Desktop:** no motion setting inside Atlas. It only follows Windows.
- **Not animation, but seen on the way:** the widget's card button says "Read it in the **Jarvis** bar" while the line above says "Atlas bar". Pull request 2248 is the rename work; I did not check whether it covers this.

## Already being built elsewhere (don't pay twice)

- Pull request 2229, "Hands off, you take over": your mouse or key pauses Atlas. It adds the behaviour; I saw no new visual in its description.
- Pull request 2234: faces doze in quiet hours; size and speed by asking.
- "Show me where to click" draws an outline round a button. It is built on a branch and not on `main` yet. The same outline could mark Atlas's next click.
- A branch named `claude/tab-dots-thumbs` adds an optional floating "Atlas needs you" card and a glass look.

## Decisions for you

Answer with the number and letter, for example "1A, 3B". **A is my recommendation every time.**

**1. A sign on the PC while Atlas drives**
- **A.** An always-on-top badge with Stop, plus an outline round what it is about to click.
- **B.** The badge only.
- **C.** Leave it in the widget.

**2. The same on the phone**
- **A.** A small floating pill with Stop, plus an outline round what it will tap. I still need to check it can sit over other apps without blocking the tap.
- **B.** The pill and a buzz.
- **C.** Leave it.

**3. How should the faces be involved?**
- **A. Teach the faces two new moods,** "doing" and "paused". Every face gets them, and the badges and outlines use the same colour.
- **B. Leave the faces alone.** Build the new animations around them and only borrow their colours.
- **C. Tie everything together.** A tiny live face rides in the takeover badge, and animals get their own working actions (the red panda types, for example). Most fun, most work, and the phone's graphics code has a strict size limit that this could hit.

**4. Everyday polish**
- **A.** Fix the plain spots: card leaving, widget card arriving, tab and page changes.
- **B.** A, plus richer effects such as a card growing out of the face.
- **C.** Nothing.

**5. Customizing motion**
- **A.** One "Motion" setting in both apps, Full / Calm / Off, covering everything. It can only reduce what Windows or Android already allow.
- **B.** Only give the desktop what the phone has today.
- **C.** Keep following Windows and Android.

**6. More fun?**
- **A.** Keep the fun in the faces.
- **B.** Add small celebrations (timer done, goal reached), off until you turn them on.

**7. Trying the phone**
- **A.** When the other session is done with the OnePlus, I spend about 10 minutes on it and update this report.
- **B.** Skip it; the code reading is enough.
