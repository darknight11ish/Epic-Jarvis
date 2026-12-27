# Handoff: page changes in both apps (paused 2026-12-27)

The owner asked for a map of which things have their own page in Atlas, then picked **"All three"**: (1) a My day
page, (2) a tidier Brain, (3) Settings as short pages, on desktop and phone. Work was paused because usage ran low.
This file is everything needed to continue.

## Done: step 1, "My day"

- Pull request **#2609**, branch `claude/project-thread-8hd5ae`.
- PC: new Brain tab "My day" (Today, Morning briefing, a Calendar card, Coming up), moved off Work with the same menu
  ids. "Open calendar" opens the main screen's calendar through the existing `open_fix_place` command.
- Phone: the Reminders screen is now "My day" with Today, Reminders and Daily to-do list tabs. The untouched button
  row is My day, Jobs, Brain, Live, Settings; Help moved to More and can be put back.
- **Not yet proven:** CI had not started when this was written (checks queued). The Android app was never compiled and
  the browser-based desktop tests never ran, because neither could run in the cloud session. Watch #2609 and fix
  whatever CI reports before merging. Nothing has been seen on a real screen.
- Passed here: menu, feature list, feature controls (20/20), feature guide, prompt, registry and base-copy Python
  tests; `check_parity`; `check_docs_map`; `cargo fmt --check`; `rail-tabs.mjs`.

## Field tests owed

`docs/field-tests/2026-12-27-my-day.md`, rows D1 to D9, all NOT RUN.

## Left: step 2, tidy Brain (not started)

Goal: Brain means what Atlas knows. Proposed:

- New "Life" page in both apps: habits, mood, trackers, workout, money (spending, subscriptions, retirement),
  projects and goals, quiz and study decks. On the phone, open it from a button at the top of Brain and from More, and
  let it be an optional button on the row.
- Give Notes its own spot (today: inside Memory on the PC, a panel in Brain on the phone).
- Remove the phone's Brain panels for the briefing, Today, Coming up and the calendar, which My day now holds. This
  needs `OpenPlace`, `MenuPlaces`, `BrainSections` and their tests rewired.
- The desktop Work tab had 17 cards before step 1; the phone's Brain has about 60 panels in 7 sections.

## Left: step 3, Settings as short pages (not started)

- One page per group, picked from a list, instead of one long scroll. The phone already has six groups
  (`ui/SettingsJump.kt`); the desktop has about 60 sections with a "Jump to" list (`settings.html`, `settings-more.js`).
- Put models, hardware and skills in one place: today they are split between the desktop's Brain Model tab and
  Settings (skills appear in both).
- Smaller: use the same names in both apps (for example "Coming up" and "Reminders"), and one Help page.

## Belongs to other work

- **Tasks page** ("Build a Tasks page in Atlas"): owns folding the phone's Jobs page into Tasks, and the desktop's
  Background jobs and Activity cards. No branch of it was pushed when this was written. Check before editing
  `NavTabs.kt`, `HomeScreen.kt`, `brain.html` or `brain.js`.
- **"Make your own" page:** its own task.
- **Redundancy check** ("Find redundant notifications and features"): "shown twice" findings fit steps 2 and 3.
- **PR #2580** (draft) adds a phone-only `MyDayScreen` for a phone with no PC. After it merges, decide whether the
  My day button should open it when there is no PC.

## Things that trip you up

- `jarvis_hud.html` has three copies: `jarvis-desktop/src/`, `backend/`, `jarvis-backend/`.
- `features/features.json` has two byte-identical copies (desktop and phone assets); `contract/feature-controls.json`
  is edited by hand; then run `gen_feature_guide_catalogue.py`, `gen_feature_directory.py`, `gen_self_catalogue.py`.
- A new menu id needs `jarvis_menus.py` (both copies), `gen_menu_cases.py`, a feature row that covers it, and for a
  desktop-only id a `PHONE_LACKS` entry in `tools/check_registry_phone.py`.
- Changing the system prompt text changes the length pinned in `backend/test_model_profiles.py`, the tryout Modelfile
  and the hardware cases (`gen_hardware_cases.py`).
