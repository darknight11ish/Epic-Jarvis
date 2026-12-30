# Handover: animation and motion team (30 December 2026)

Paused part-way, because the owner asked for current work to move to Claude Code sessions.
Nothing was built, merged, or run on any device.

## What was asked (the owner's words)
"Make a team of cutting edge animation UI specialists and have them look at all the current work
and future changes. And the UI video you just gave me has a liquid glass theme which looks cool
and should be kept and relabeled, but is not like the liquid glass of ios at all"

The relabel and the truer iOS-style glass belong to the separate glass work (PR 2688). This team
only advises on it.

His standing wishes: default animations on PC and phone, and every motion mode, amazing but not
distracting; he reviews every animation before it is built; fuller and livelier default, simpler
look as an option; the face keeps a large role; nothing replaced without his yes; approval cards
and safety controls stay calm and unobstructed; choices go on clickable multiple-choice buttons.

## Done (in `animation/`)
| File | What it is |
|---|---|
| `pc.md` | PC motion audit, critique, eight proposed signature moments |
| `android.md` | The same for the phone |
| `future-changes.md` | Motion needs and risks of every planned or open screen change |
| `motion-checklist.md` | Pass/fail list for future screen changes |
| `motion-spec.md`, `spec-attack.md` | The earlier draft spec and its critique, for reference |

These are the specialists' findings from reading code and the web. **No critic has checked them.**

## Top findings
- The face, the biggest moving thing, only reacts to Calm, Still or faces-off, so Lively, Liquid
  and Sci-fi look nearly the same as Standard.
- A normal finished answer gets no movement on the face.
- PR 2699 does not fully stop an approval card moving under a finger (the face/list divider glide).
- PR 2700's Reader ignores Atlas's Still setting.
- Do not add a card fade to the PC main window before that window wakes on a new card.

## Left to do
1. Critics challenge the four reports (check the code claims).
2. The iOS liquid glass motion research was stopped before it wrote anything. Redo it.
3. Make a clearly labelled video with Atlas's real face and components (the earlier motion videos
   use a stand-in ring, under `atlas/motion/videos/` in the project's shared folder, not in git).
4. One report to the owner with clickable choices.

## Choices waiting for the owner (not yet asked)
- Send animation: paper plane (today), a point of light into the face, or nothing.
- Waiting approval card: his clock with the ring stopping after three, or as it is now.
- "Growth rings" (a short arc per real step while thinking): yes or no.
- Group the seven motion styles as "how much moves" / "more character" / Custom, keeping all seven.
- Drop the planned "how much movement" slider.
Show each with a clip.
