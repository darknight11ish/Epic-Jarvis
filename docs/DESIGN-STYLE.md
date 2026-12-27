# The one design style (2026-12-27)

For every screen in both apps. Kept short on purpose. If a screen needs to
break a rule, say why in the code.

## Sizes (desktop: the names in `theme.css`)

| Text | Name | Use |
|---|---|---|
| 10px | `--text-2xs` | small labels only |
| 11px | `--text-xs` | labels, hints |
| 12px | `--text-sm` | body text; the smallest for warnings |
| 14px | `--text-md` | headings inside a card |
| 17px | `--text-lg` | page headings |

Corners: `--radius-control` (9px) buttons and boxes, `--radius-card` (14px),
`--radius-window` (18px), `--radius-chip` (round pills).
`scripts/check-tokens.py` fails when one of these sizes is typed by hand.
Gaps between things: 4, 8, 12, 16 or 24px.

The phone uses `MaterialTheme.typography` and the theme's corner sizes, never
a size typed into a screen.

## Colour

- Amber means "waiting on you", and nothing else.
- Red is deny or danger. Green is approve or done. The accent marks where you are.
- Colour is never the only sign: say it in words too.

## Screens

- One main thing per screen. While a card waits, put extras away.
- A long list of links is a side list or closed headings, never a block.
- Long explanations fold behind "Show more". Never fold words about money,
  deleting or danger.
- A new screen is added to `tests/shots.mjs`, so it gets a picture.

## Words

- The assistant is Atlas.
- Plain words. No code names or field names on screen (`Leaves this pc: false`,
  `Tier raised`). Say what happens to the person.
- A button says what it does.
