# Atlas phone vs desktop - comparison, 2026-12-20

Read-only. Trees read: `origin/main` (git show / git grep). Not run: gradle, cargo, Atlas, any model.
Evidence is quoted as file:line. "Not checked" means I did not open the code that does the thing.
Depth note: this was done on a tight budget. Presence of an area was checked by names in the menu list and the screens; whether two sides behave identically was checked only where stated.

## The answer first

- The two apps are already close. `python tools/check_parity.py` is CLEAN: it ends "No undecided drift." and exits 0. It lists 43 phone-only routes, each with a written reason, one `desktop-todo` (/api/card-prefs, the "Approval cards read short" setting) and two "still to port" lines (/api/notifications, /api/self - both read by the PC itself, not a screen).
- The phone carries a copy of the desktop's whole menu: `net/MenuCatalog.kt` has 138 `Menu(...)` rows (grep count). Each row has two flags - "on the desktop" and "on the phone". Example, line 55: `settings.approval-cards` = false (desktop), true (phone). Line 60: `settings.shortcuts` = true, false. So most "differences" are recorded on purpose.
- The biggest real problem is NAMING. The owner ruled (CLAUDE.md, "The product is Atlas") that "Jarvis" must not appear as the assistant's name where a person reads it. On `origin/main` it still does, in BOTH apps: desktop `settings.html` has h2 headings "How Jarvis talks" (line 1360), "Jarvis Calendar" (1772), "Folders Jarvis may look in" (3243), "What Jarvis can reach" (4188); the phone's menu list has "Set up Jarvis", "Jarvis's voice", "Protected from Jarvis", "Floating Jarvis", "About Jarvis", "Starting Jarvis for you" (MenuCatalog.kt lines 5x-110), and phone `SettingsSearch.kt:207` "How Jarvis talks", `:269` "Personalize Jarvis", `FindAnything.kt:219` "Everything Jarvis can do". The two are at least the SAME wrong words, which keeps search working. (My checkout is a feature branch, `claude/plain-help-text`, so a fix may be in flight there; I did not compare it.)
- Same words, different jobs: the phone tab row is Brain / Jobs / Live / Reminders / Settings / Help (HomeScreen.kt lines ~2631-2686). The desktop has no tab row; it has windows: the HUD (jarvis_hud.html), Brain (brain.html), Settings (settings.html), Features (features.html), a floating face, a bar. That is the main structural difference and it matters for the new five-area layout.

## (1) Area-by-area table

"Same?" = same words and same behaviour. Y = I saw the same names on both sides; ~ = present both sides but named or placed differently; ? = behaviour not checked.

| Area | Phone | Desktop | Same? | Evidence / note |
|---|---|---|---|---|
| Chat | Yes (Home) | Yes (HUD, bar, chat windows) | ? | both exist; behaviour not checked |
| Voice, talk button | Yes, big button | Yes, Settings -> Voice (settings.html:1156) | ~ | phone: tap-to-talk; PC: hotkeys too |
| Wake phrase "Hey Atlas" | Yes (phone has own spotter) | Yes (settings.html:1212 "Hands-free (\"Hey Atlas\")") | Y | CLAUDE.md says PC and phone must agree on the phrase |
| Atlas Live | Yes, tab "Live" (HomeScreen ~2648, LiveScreen.kt) | Yes (live-badge.html, brain.js) | ~ | phone has its own screen; PC shows a badge. Behaviour not checked |
| Approvals | Yes (ApprovalsScreen.kt, "Jobs - N" badge) | Yes (cards in HUD) | ~ | same cards, answered on either |
| Approval card length pref | Yes (ApprovalCardsPlate.kt) | NO - `desktop-todo` | No | check_parity.py: /api/card-prefs "the desktop's own card is NOT built yet" |
| Reminders | Own tab (RemindersScreen.kt) | "Coming up" (brain.html:903) + briefing | ~ | different NAME: Reminders vs Coming up |
| Jobs | Tab "Jobs" (JobsPlate.kt) | "Background jobs" (brain.html:1003) in Brain | ~ | phone promotes it to a tab; desktop buries it in Brain |
| Memory | Brain -> Memory (`brain.tab.memory`) | Brain -> Memory (brain.html ~433-600) | Y | same tab, same section names in MenuCatalog (Topics, Saved automatically, Always keep in mind, Between us, Wiki...) |
| Memory picture (Galaxy) | Read-only, max 48 names | Interactive | deliberate | CLAUDE.md amendment 2026-10-26 |
| Chat history | Brain -> History | Brain -> History ("Chat history", "Conversations") | Y | |
| Projects | Brain -> Projects (ProjectsPlate.kt) | Brain -> Projects | Y | `brain.tab.projects` in both |
| Morning briefing | BriefingPlate.kt | brain.html:993 + settings.html:1714 | Y | |
| Tutorials / FAQ | Brain -> "Tutorials and the FAQ"; Help tab -> FaqScreen.kt | Brain tab + features.html + desktop-help.js | ~ | phone has a Help tab; desktop buries it in Brain |
| Skills / plug-ins | SkillsPlate.kt, "settings.skills-menu" | settings.html "Skills" + sandbox + Brain "Skills" | ~ | not compared in depth |
| Models / presets | Yes: FocusPresetsPlate, ModelStatusPlate, "Hardware and models" (flags true/true, MenuCatalog:70) | Yes, the home of it (settings.html:2789, 2853) | ~ | phone: switch/install by typed name only (rule) |
| Second/third graphics card, big model | Plates exist (SecondCardPlate, BigModelPlate; MenuCatalog:77 true/true) | Yes (settings.html:2973, 3145) | ? | phone version looks read/switch only; not checked |
| Settings | Settings tab (SettingsScreen.kt) + ~70 settings.* rows | One long page of ~40 cards, with a search box (settings.html:120) | ~ | both have search; phone ordering not compared |
| Faces / looks | AppearanceScreen, FaceEditor, AnimalOptionsPlate | settings.html Appearance + Animal options (857, 1011), faces.html | Y | face look is now shared via one appearance document (ARCHITECTURE.md ~4939) |
| Galaxy look | picker on phone | HUD Look switch | Y | shared since 2026-10-28; phone cannot draw the default constellation (says so) |
| Notifications | PhoneNotificationsPlate, WatchNotifyPlate, NotificationStylesPlate, PcNotifyPlate | settings.html:1788 Notifications | ~ | phone has more (watch, styles = phone-only routes) |
| Screen / "Look at this", Watch with me | Yes (ScreenPicturePlate, WatchPlate) | Yes (settings.html:3453) | deliberate split | keys + badge are PC; assistant gesture + screen sharing are phone (ARCHITECTURE 4909) |
| Camera | Yes (MainActivity) | Yes (brain.js, voice picture) | ? | not checked |
| Files | SendFilePlate (phone sends file to PC; /api/upload/*, /api/files/*) | Folders (settings.html:3242), Windows copy | deliberate | "Desktop: none, and none is wanted" |
| Clipboard | ClipboardPlate (phone-only routes /api/clip/*) | none | deliberate | |
| Smart home | OwnNetwork/QuickTiles hits only; not verified as a screen | account-secrets.js / briefing hits only | not checked | I could not confirm a dedicated smart-home screen on either side from names alone |
| Money / spending | SpendingPlate, MoneyPlate | Spending (settings.html:3374), Ledger (brain.html:1130) | Y | raise-limit by phone fingerprint is allowed (decision 2026-10-11) |
| Security / lock | SecurityScreen, ProtectedPlate | Security (settings.html:2203), Protected (3318) | Y | |
| Devices / pairing | PairingScreen, DevicesPlate | Devices (settings.html:670) | Y | |
| Updates | UpdatePlate (updates the PC; /api/update/*) | Settings -> Updates (update.rs) | deliberate | check_parity.py lines for /api/update/* |
| Backups | BackupPlate, PhoneBackupPlate | Backups card | Y | |
| Hotkeys / HUD window / floating progress box | none | Shortcuts (2153), HUD window (2022), progress box | deliberate | PC things |
| App control, call recording, battery, free cloud backup | Yes (phone-only routes) | none | deliberate | |

## (2) What SHOULD stay different, and why

- **Talk and Live on the phone: big buttons, a floating face, picture-in-picture, Quick Settings tiles, home-screen widgets, assistant gesture.** Only a phone has these (MenuCatalog 105-107 are phone-only rows).
- **Phone-only senses and errands:** camera, clipboard, call recording, sending a file to the PC, battery, watch notifications, app control. All 43 phone-only routes have written reasons in check_parity.py.
- **Desktop-only power tools:** keyboard shortcuts, the big HUD window, VoiceStudio, the floating progress box, folder lists, per-kind cloud help, graphics-card settings with real controls, the interactive Galaxy editor. Typing long keyword lists and editing the memory map stay on the PC (ARCHITECTURE.md:4985).
- **Per-device lists:** the "Never look at" list is per device (programs/sites vs Android apps).
- **Phone has a short row of big tabs; desktop has windows.** That follows from screen size and should stay.

## (3) What should be the SAME, streamlined or merged

1. **Fix "Jarvis" in visible words on BOTH apps at once** (list above; the catalog row titles, the h2 headings, the search titles). One decision: the MenuCatalog row titles are also search keys, and the phone's "aliases" list keeps old words working (e.g. line 78 `"folders jarvis may look in"`), so rename title but keep the old phrase as an alias. Same-day on both sides, or the two search lists drift.
2. **One name for "what is coming up".** Phone: "Reminders" (tab). Desktop: "Coming up" (Brain card) plus a Reminders mention in briefing. Pick one word. Under the new layout this belongs in Today.
3. **Jobs vs Background jobs vs Activity vs Approvals.** Phone: tab "Jobs - N" which doubles as the approvals badge. Desktop: "Background jobs" and "Activity" and approval cards are three separate places (brain.html:1003, 1015). Merge into one "Today" list on both.
4. **Help.** Phone has a first-level Help tab; desktop hides Tutorials and the FAQ inside Brain. Make Help one named place under Abilities on both (the phone catalog already calls it "Tutorials and the FAQ").
5. **Settings order.** Desktop settings is one 4,000+ line page of cards in an arbitrary order (Connection, Devices, Appearance, Voice, Manner, ... Pictures, Handoff). The phone follows the same keys. A five-area layout is the moment to give both the same short groups (the phone already has `group.graphics-cards`, MenuCatalog:70/77) instead of 40 flat cards.
6. **Approval cards length setting** exists only on the phone (the one `desktop-todo`). Build the desktop half so it is the same.
7. **Presets wording.** Phone and desktop both say "Focus presets" and "Hardware and models"; keep. But the desktop also has "Startup preset", "Big model (slow)" and "Second graphics card" as three more cards beside it. Streamline into one "Models" page on both.

## (4) Gaps not already written down as deliberate

(Each needs a quick check before acting; "not checked" = I saw the names only.)
- Desktop lacks "Approval cards read short" (written as `desktop-todo`, so written down, but not built).
- Desktop has no notification for the PC watching the screen: ARCHITECTURE.md:4909 already says "the PC's watching has no phone notification yet" - written down, so a known gap, not a new one.
- Desktop has no list of "what Atlas did on the phone just now" next to its "Working now" strip beyond the new strip (written as desktop-only on 2026-12-18). Not a gap.
- Smart home: I could not confirm a screen on either side. Not checked.
- The phone's "Jobs" tab has a count badge; the desktop shows no pending-approval count in the bar. Not checked (look in jarvis_hud.html).
- Phone's Galaxy picture cannot draw the default constellation (written down).
- Behaviour parity of chat, Live, voice, camera, memory and presets: not checked.

## (5) The five rules / standing limits, and where this report touches them

Nothing here asks to break one of the five non-negotiables (local-only private data, no public tunnel, key care, no auto-approve, non-commercial). Places that come close, so the owner can see them:
- **"No model catalogue, no deep config editing on the phone"** - merging the Models cards (item 7) must NOT add a browse/search list to the phone. Keep the typed-name install.
- **"No memory graph on the phone"** - the Galaxy stays a read-only picture of at most 48 names even in a "My stuff" area.
- **"A client must not do speech-to-text"** (exception 2026-12-14 while the PC is off) - the new "Talk" area should keep that exact wording. No change suggested.
- **"Never build a control that clears a rush latch or approves in bulk"** - a merged Today list (item 3) must not offer "approve all".
- **"Send X-Jarvis-Client: hud on every request"** - unchanged.
- **"Jarvis must not appear as the assistant's name"** - this report's item 1 is the one place existing code is out of line with a rule; it is a wording fix, not a rename of any module.

## (6) Ranked ten changes

1. Replace "Jarvis" with "Atlas" in visible titles, headings and search aliases in both apps (settings.html h2s; MenuCatalog.kt; SettingsSearch.kt; FindAnything.kt). Size: medium. Both.
2. Make Today one list: reminders ("Coming up"), pending approvals, background jobs, briefing. Same words on both. Size: large. Both.
3. Build the desktop half of "Approval cards read short" (`desktop-todo`). Size: small-medium. Desktop.
4. Give Help one named place (Abilities) on both; add it to the desktop where it is now buried. Size: small. Both.
5. Group Settings into the same few headings on both, using the existing groups mechanism (MenuCatalog `group.*`). Size: medium. Both.
6. One name for reminders vs "Coming up". Size: small. Desktop (rename) or both.
7. Merge Models cards (Hardware, Focus presets, Startup preset, Big model, Second card) into one Models page, same order both apps; phone stays switch-only. Size: medium. Both.
8. Show the pending-approval count in the desktop bar the way the phone's Jobs tab does. Size: small. Desktop. (Not checked whether it already exists.)
9. Give the phone's "Talk" area and the desktop's Talk area the same first screen: talk/type, wake phrase line, voice choice. Size: medium. Both.
10. Add a one-time test that both apps' catalogue titles contain no "Jarvis" (the repo already guards wake-phrase wording with tests such as `wake-copy.mjs`; same idea). Size: small. Both.

## How the new layout (Today, Talk, My stuff, Abilities, Settings) is affected

- The phone's six tabs (Brain, Jobs, Live, Reminders, Settings, Help) map: Jobs+Reminders -> Today; Live -> Talk; Brain (Memory, History, Projects, Galaxy) -> My stuff; Brain (Tutorials, Model, Work, Watch, Trust) + Help -> Abilities / Settings. "Brain" has ten sub-tabs on both apps (MenuCatalog brain.tab.*: memory, history, faculties, work, projects, tutorials, galaxy, now, trust, watch), so splitting it is the real work.
- The tab-row setting in Appearance (NavTabsSetting.kt, "Use the usual six") currently lets the owner reorder tabs; five areas will need that setting rewritten or removed. Not checked how deep it goes.
- The desktop has no tab row today; adopting five areas there means a new navigation shell, which is the larger change.
- Search keys (MenuCatalog 138 rows) are the safest thing to keep stable while moving things between areas: only the "place" moves, the key stays.

## Files read (origin/main)
CLAUDE.md (as given), docs/ARCHITECTURE.md lines 3075-3110, 4909, 4939, 4985; tools/check_parity.py (run, exit 0); jarvis-desktop/src/settings.html and brain.html headings; jarvis-client .../net/MenuCatalog.kt, ui/NavTabs.kt, ui/screens/HomeScreen.kt ~2631-2686, NavTabsSetting.kt, SettingsSearch.kt, FindAnything.kt. docs/JARVIS-API.md: not read (budget).
