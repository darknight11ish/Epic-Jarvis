# Colour and glass in Atlas: what they do today, and a modest rethink

2026-12-22. Research only. Read from `origin/main`; no code changed, nothing
run or seen on your PC or phone.

![Mockup](ui-color-mockup-2026-12-22.svg)

## The short answer

The colour system is already careful: one token file, three themes, contrast
tests, and "Follow the system" (light or dark to match Windows or the phone).
The weak spot is that **amber means two things**: "waiting for your yes" and
"something is off". The glass look is a harmless extra that changes less than
it sounds, especially on the PC.

## What colour means today

**States** (the face and the dots):

| State | Colour (default) |
|---|---|
| Ready (idle) | ice blue |
| Listening | ember (orange) |
| Thinking | violet |
| Speaking | brighter ice |
| Waiting for your yes | amber |
| Error | rose (red-pink) |

**Signals** (the rest of the app): green = fine, amber = careful, red = wrong,
violet = "this leaves your PC" (cloud).

**Themes:** Reactor (dark, default), Daylight (light), High Contrast.
The accent colour (focus ring, cursor, highlights) follows the face's Ready
colour, so re-colouring the face re-colours the app.

## Where it is inconsistent

1. **Amber does two jobs.** It marks approvals, and also an old connection,
   "update needed", some services down and a hot graphics card.
2. **Several ambers.** On the PC, "careful" is `#ffc860` and "waiting" is
   `#ffb648`. The phone's floating-face panel types its own colours
   (`#E7C76E`, `#EF6E6E` in `AvatarOverlayService.kt`) instead of the theme's.
   (Daylight's burnt orange is on purpose.)
3. **Listening and waiting are close.** Your own design file measures them:
   noticeably different to most people, hard to tell apart with the commonest
   colour blindness. Shape, motion or words must carry it, not colour.
4. **"Waiting" can be green on the face but amber elsewhere.** The face has an
   "approval look" that turns waiting green; the PC's state colours are fixed
   amber, and the phone's warning colour is too. Green also means "fine".
5. **Widgets have their own eight accents**, including amber and violet, used
   as decoration. An amber widget can look like it wants a yes.
6. **Violet does four jobs:** thinking, cloud, information, and the second
   colour behind the glass.

## What the glass look does, and its limits

On by default since 2026-12-24 (off when the owner turned it off). **Full** = panels keep 72% of their colour, a light top edge,
a soft colour field behind, and blur. **Lite** = the same without blur.
High Contrast ignores it. Text is tested at 4.5:1 or better.

Limits:

- **On the PC, Full and Lite will look nearly the same** in Settings and the
  Brain: the only thing behind the panels is a soft static glow, and blurring
  that changes little.
- **It does not blur your desktop.** The bar already does that with Windows'
  own effect (Acrylic), glass on or off.
- **The normal desktop widget does not change.** Only a widget you described
  gets the glass panel.
- **Phone:** panels do not blur what scrolls under them; home screen widgets
  cannot blur at all, so they get a tint, sheen and rim.
- **Likely bug (from reading the code, not seen):** with glass on, the panel is
  painted behind a described desktop widget, so a "See-through" widget would
  look mostly solid. The phone avoids this. `glass.css` styles `.board`, which
  sits under the see-through card from `board.css`.

## What good practice says

- Colour must never be the only clue
  ([WCAG 1.4.1](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)).
- Text needs 4.5:1
  ([WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html));
  icons, borders and focus rings 3:1
  ([WCAG 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)).
- Give each colour a job ("role") and use it the same way everywhere
  ([Material 3 on Android](https://developer.android.com/develop/ui/compose/designsystems/material3),
  [NN/g](https://www.nngroup.com/articles/color-enhance-design/)).
- See-through panels over busy backgrounds hurt reading
  ([NN/g](https://www.nngroup.com/articles/liquid-glass/)). Apple added a
  "Tinted" (more solid) switch after complaints
  ([TidBITS](https://tidbits.com/2025/10/21/ios-26-1-to-add-optional-opacity-to-liquid-glass/)).

Apple's and Material's own colour pages did not load, so nothing rests on them.

## Three options

All keep the safety meanings and contrast rules.

**A. Tidy the meanings (recommended, small).** "Needs your yes" becomes its own
look: a filled amber label with a hand icon and those words, used nowhere else.
Cautions keep a ⚠ and a quieter outline. State dots get shapes. The phone's
floating panel uses the theme colours. Fix the widget glass bug.

**B. A, plus calmer screens.** Grey for almost everything; colour only for
states, the accent and warnings. Tags and widget decoration get muted. Looks
more "futuristic", but it is more work and some people miss the colour.

**C. Just fix the bugs.** The phone panel colours and the widget glass. Nothing
looks different, and amber still does two jobs.

## Choices for you

**1. How far with colour?**
- **A: tidy the meanings** (recommended)
- **B: tidy and calmer screens**
- **C: only fix the bugs**

**2. Where should glass appear?**
- **Only on floating things (bar and widgets), with Off / On** (recommended).
  Settings, Brain and approval cards stay solid. Drops the Full/Lite choice.
- **Keep it as it is**

**3. If the face shows "waiting" in green, what do cards and dots do?**
- **Stay amber, and the picker says so** (recommended): amber always means
  your yes.
- **Turn green too**
- **Remove the green option**
