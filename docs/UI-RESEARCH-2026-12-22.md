# Making Settings easier: what others do, and what to copy

2026-12-22. Research only; no code was changed and nothing was run.

## The short answer

The "Ask first" direction is sound, and much of it already exists:

- Settings already has a **search box** that ranks results, on both apps.
- You can already **change many settings by saying so** ("turn off web search").
  Anything that loosens a safety rule still shows an approval card.
- The phone already opens as **six closed headings**.

So the job is mostly to **put these in one place at the top** and stop the
desktop opening as one long page (today: 58 "Jump to" links and about 60 cards,
counted in `settings.html` on `main`).

One catch: **do not print "Ask first" on screen.** Atlas already uses those
words for approvals ("What asks first") and for cloud help. A bar labelled
**"Search or change a setting…"** says what it does.

## What others do

| Idea | Who says or does it |
|---|---|
| Show few things first, the rest one step away. Never more than two steps deep. | [NN/g on progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) |
| Show each setting's current value without opening it. About 10-15 items per screen, common ones first. | [Android settings guidelines](https://source.android.com/docs/core/settings/settings-guidelines) |
| Keep settings few, grouped, one column; changes apply at once; a greyed-out setting says why. | [Windows settings guidelines](https://learn.microsoft.com/en-us/windows/apps/design/app-settings/guidelines-for-app-settings) |
| Plain-English search inside Settings (only on Copilot+ PCs; sources disagree on whether it also makes the change). | [allthings.how](https://allthings.how/windows-11s-new-ai-agent-lets-you-change-pc-settings-with-a-simple-prompt/) (not Microsoft's own page) |
| Chat alone is weak: people must write sentences and cannot see what is possible. Mix it with buttons. | [NN/g on AI interfaces](https://www.nngroup.com/articles/ai-paradigm/) |
| One search for everything, forgiving of typos and other names, with recent items shown before you type. | [Superhuman on command palettes](https://blog.superhuman.com/how-to-build-a-remarkable-command-palette/), [Retool](https://retool.com/blog/designing-the-command-palette) |
| A live card is small: name, state, one tap to act, another to see more. | [Home Assistant tile cards](https://www.home-assistant.io/dashboards/tile/) |
| See-through "glass" and decorative motion make things harder to read and hit. | [NN/g on Liquid Glass](https://www.nngroup.com/articles/liquid-glass/) |
| A redesign that hides familiar settings and has weak search gets disliked. | [macOS System Settings criticism](https://heise.de/en/news/Unpopular-macOS-system-settings-Apple-is-allegedly-fundamentally-reorganizing-9731786.html) |

## What to adopt

### Desktop, top to bottom

1. **The bar**, already focused. One box for two things:
   - Typing a word lists matching settings, **with the switch right in the
     result**.
   - Typing a sentence shows one row: **"Change it: turn off web search"**.
     Nothing happens until you press it. It then uses the same path chat uses,
     so the same cards appear.
   - A mic button does the same by voice, and shows the words it heard before
     anything changes.
   - Under an empty box, three example sentences you can click. They must be
     sentences that really work (only some settings can be changed by asking).
2. **Four to six live cards.** Each shows: name, what it is now in plain words
   ("Web search: on, using Brave"), and one or two buttons. A card that cannot
   reach the PC says "Can't check", never "Off".
3. **A warning card only when something needs you** (update needed, PC not
   connected, approval waiting). The approval one only opens the real card.
4. **A row of about six areas**, using the phone's headings so both apps match:
   Talking and learning; What Atlas may do; Security, devices and backups;
   Notifications; How it looks; AI model, limits and the rest.
5. **"All settings"**: today's page, unchanged, so nothing is lost.

After a change, say what changed and offer **Undo**.

### Phone

- Same bar, cards and area names, in one column. Keep the six closed headings.
- Fewer cards (three or four), so the headings are visible without scrolling.
- Buttons at least finger-sized (48 dp).
- Deep settings editing stays on the PC, as your rules say.

### "A bit futuristic", without the cost

- Get it from **behaviour**: the bar answers as you type, cards update
  themselves, a changed card lights up briefly.
- Keep panels solid behind text. Your optional glass look stays off by default.
- Follow Windows' and Android's "reduce motion" setting
  ([W3C guidance](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html)).
- Everything works with the keyboard; never show state by colour alone.
- Clickable targets at least 24 pixels on desktop
  ([WCAG 2.2](https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/)).

## What to avoid

- **A chat box as the only way in.**
- **Changing a setting straight from typed or spoken words**, without showing
  what will change.
- **An approve button on a live card.** Cards open the approval card; they never
  answer it.
- **Cards that move around by themselves.** Pick a fixed order; let you pin.
- **A third level of menus**, or an "Advanced" fold hiding one or two things.
- **Live cards for the cloud switches for now.** A separate review
  found their wording no longer matches what they do.
- **A second list of setting names.** The app already generates its lists from
  one place; the cards and bar should use those.

## For whoever designs it

- Read first: `docs/SETTINGS-UX-DESIGN.md`, `docs/SETTINGS-BY-CONVERSATION.md`,
  section 5.4 of `docs/UI-CUTTING-EDGE-2026-10-09.md`, and `settings-live.js`
  (how a row stays up to date).
- **Not checked:** whether the Settings window can already call the
  change-by-saying path, or needs a new route. Check this before promising the
  "Change it" row.
- Apple's settings guidelines page did not load, so nothing here rests on it.
- "Four to six cards" and the layout are my suggestion, not a published rule.
  Try it and see what you actually use.

## Three choices for you

**1. Which live cards come first?**

- **A fixed starter set you can swap** (recommended): Voice, Web search,
  Notifications, AI model, Phone connection.
- **Whatever you changed most recently.** Adapts, but moves around.

**2. When you ask for a change by typing or speaking, what happens?**

- **It shows the change and you press once** (recommended).
- **Harmless ones (like looks) happen at once, with Undo.** Faster, and how chat
  already behaves for some.

**3. Where does "All settings" go?**

- **Today's long page, unchanged** (recommended for the first version).
- **Split into one page per area.** Calmer, but more work and things move.
