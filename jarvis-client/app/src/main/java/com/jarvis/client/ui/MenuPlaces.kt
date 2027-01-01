package com.jarvis.client.ui

/**
 * Where each menu lives on the PHONE (docs/MENU-VISIBILITY-DESIGN.md sections 3e to 3g and 6),
 * by the `item(key = "...")` the screen draws it under. Pure - no Android - so
 * MenuVisibilityTest can hold it to the real screens' text and to the shared menu list:
 * a menu added to `backend/jarvis_menus.py` for the phone without a place here fails that test
 * rather than being silently un-hideable.
 *
 * Two jobs: (1) "open <a place>" by voice or chat ([com.jarvis.client.ui.OpenPlace]) to a
 * HIDDEN menu shows it for that visit only ([menuFor]); (2) the test's list of what is
 * drawn where. Nothing here decides who may hide what - that is
 * [com.jarvis.client.net.MenuLogic] and the never-hideable list.
 */
object MenuPlaces {

    /** SettingsScreen.kt `item(key = ...)` -> menu id. */
    val SETTINGS: Map<String, String> = mapOf(
        // The Voice item (SettingsScreen.kt, `item(key = "voice")`) holds TWO
        // hideable menus, and this map holds ONE id per item key. This line is
        // the item itself - the Voice section, `settings.voice`. The button
        // drawn INSIDE it, "Atlas's voice" (`settings.voices`, read at
        // SettingsScreen.kt's `menus.shows("settings.voices")`), is in INSIDE
        // below, which is the place the phone-only `entry.voices` used to have
        // - now under the one id both apps use.
        //
        // Do NOT add a second `"voice" to ...` line here. `mapOf` takes a
        // duplicate key silently and keeps the LAST one, so the branch's
        // `"voice" to "settings.voices"` (2026-10-10) quietly deleted
        // `settings.voice` from this map and MenuVisibilityTest failed with
        // "no place in MenuPlaces for: [settings.voice, brain.work.briefing]".
        // A test below now fails on the duplicate line itself.
        "voice" to "settings.voice",
        "security" to "settings.security",
        "menu-visibility" to "settings.menu-visibility",
        "appearance" to "settings.appearance-card",
        // "Approval cards" (the owner's request of 2026-10-09): SettingsScreen
        // draws it behind `menus.shows("settings.approval-cards")` with a
        // MenuFrame of its own, so it needs a PLACE here - and its row would
        // otherwise be an undecided item key. MenuVisibilityTest checks both
        // halves, which is how the pair is kept in step.
        "approval-cards" to "settings.approval-cards",
        // "Protected from Atlas" (2026-10-31, the owner's own request): its own
        // Settings row (SettingsScreen.kt, item "protection") that READS the list
        // and asks the PC to remove one entry - so the finder must reach it, and
        // hiding it would hide the row that reads a blocklist (the catalogue says
        // never hideable, for the same reason).
        "protection" to "settings.protection",
        // "File from your PC" (2026-10-31, the owner's ask; Gemini Q7): its own
        // Settings row (SettingsScreen.kt, item "files") that lists the one
        // approved file and offers View / Save to Downloads - so the finder must
        // reach it. The catalogue marks it never hideable for the same reason the
        // row exists at all: it is the only place the sent file is listed.
        "files" to "settings.files",
        "floating-avatar" to "settings.floating-avatar",
        // "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md): its own
        // Settings row (SettingsScreen.kt, item "pip-mode") next to Floating
        // Atlas, saved on this phone only - so like that row it needs a PLACE
        // here, or MenuVisibilityTest would report it as un-hideable.
        "pip-mode" to "settings.pip-mode",
        "manner" to "settings.manner",
        // "A new conversation starts after" (the audit of 2026-10-08): a
        // CLIENT-SIDE choice, so its row is this phone's own setting and its
        // menu id still needs a place here - MenuVisibilityTest fails without
        // this line, and the phone could otherwise not hide the row.
        "idle-new" to "settings.idle-new",
        "web-search" to "settings.web-search",
        "prompt-coach" to "settings.prompt-coach",
        "permissions" to "settings.permissions",
        "asks-first" to "settings.asks-first",
        "reach" to "settings.reach",
        // "Limits and frequency" (2026-10-08): the numbers the owner can change,
        // read and written through ONE table on the PC. SettingsScreen.kt draws
        // it behind `menus.shows("settings.limits")`; without this line the row
        // would have no PLACE and MenuVisibilityTest would say so, which is how
        // the pair is kept in step on both sides.
        "limits" to "settings.limits",
        "email-sending" to "settings.email-sending",
        "folders" to "settings.folders",
        "backup" to "settings.backup",
        "free-space" to "settings.free-space",
        "watch-notify" to "settings.watch-notify",
        "phone-notify" to "settings.phone-notify",
        "screen-look" to "settings.screen-look",
        "browser-engine" to "settings.browser-engine",
        // Docker (jarvis_docker.py): the containers Atlas itself uses on the PC.
        "docker" to "settings.docker",
        // "When the phone does not answer" (2026-10-08): SettingsScreen.kt draws
        // it behind `menus.shows("settings.handoff")` with a MenuFrame of its
        // own, but without this line the new section had no PLACE here, so the
        // phone could not hide it and its row was an undecided item key -
        // MenuVisibilityTest caught both halves in CI.
        "handoff" to "settings.handoff",
        // "When a captcha stops Atlas" (2026-10-09): SettingsScreen.kt draws it
        // behind `menus.shows("settings.handoff-front")` with a MenuFrame of its
        // own, and without this line the new section would have no PLACE here -
        // the phone could not hide it and its row would be an undecided item key
        // (MenuVisibilityTest checks both halves).
        "handoff-front" to "settings.handoff-front",
        "devices" to "settings.devices",
        "quick-tiles" to "settings.quick-tiles",
        // "Screen refresh rate" (2026-10-09): the panel's rate while Atlas is
        // on screen. Its own row on the phone, and phone-only - there is no
        // desktop row to generate, because the desktop draws on a monitor whose
        // mode the Windows app already owns. Declared here rather than added to
        // MenuVisibilityTest's "not a menu" list, so the row is hideable like
        // every other section and the test's own rule is kept, not relaxed.
        "screen-rate" to "settings.screen-rate",
        // "Data and maths sandbox" (LM-1C, 2026-10-18): SettingsScreen.kt draws
        // it behind `menus.shows("settings.sandbox")` with a MenuFrame of its
        // own. Without this line the new section would have no PLACE here - the
        // phone could not hide it and its row would be an undecided item key -
        // MenuVisibilityTest checks both halves.
        "sandbox" to "settings.sandbox",
        // "Learning" (2026-10-28, the settings audit's G1): the two learning
        // switches, which had no Settings row on either app before this. Its
        // own row (SettingsScreen.kt, item "learning") and its own hideable
        // menu (`settings.learning`, backend/jarvis_menus.py); MenuVisibilityTest
        // checks both halves, and Find anything lists every phone menu with a
        // place.
        "learning" to "settings.learning",
        // "Search everywhere" (2026-12-13): its own row (SettingsScreen.kt,
        // item "search-everywhere") and hideable menu
        // (`settings.search-everywhere`, backend/jarvis_menus.py).
        "search-everywhere" to "settings.search-everywhere",
        // "Reading new things" (2026-12-26): its own row and hideable menu
        // (`settings.reading-new`, backend/jarvis_menus.py).
        "reading-new" to "settings.reading-new",

        // "Routines" (2026-12-13): its own row (SettingsScreen.kt, item
        // "routines") and hideable menu (`settings.routines`,
        // backend/jarvis_menus.py).
        "routines" to "settings.routines",
        // "Personalize Atlas" (S2, 2026-10-20, renamed 2026-11-03;
        // JARVIS-API section 147): the PC's twenty-five questions in seven
        // sections, its read-only plan and one progress line. Its own Settings
        // row on the phone (SettingsScreen.kt, item "setup-questionnaire") and a
        // menu that is never hideable on either app - a start-here card - so the
        // row still needs its PLACE here: Find anything lists every phone menu
        // with a place, and MenuVisibilityTest holds this map to the screen's
        // rows.
        "setup-questionnaire" to "settings.setup-questionnaire",
        // "All features and abilities" (2026-10-23, #749): the phone's own
        // directory row (SettingsScreen.kt, `item(key = "all-features")`), and
        // a menu the registry now gives the phone (`settings.all-features`,
        // backend/jarvis_menus.py). It is NEVER hideable - it is the phone's
        // map of where every other control lives, so hiding it would strand
        // the way to find the rest - and it is still a real row with a real
        // menu id, so it needs its PLACE here rather than a line in
        // MenuVisibilityTest's "not a menu" list: that test holds this map to
        // the screen's rows, and a row here is what makes it findable in
        // FindAnything (which lists every phone menu that has a place).
        "all-features" to "settings.all-features",
        // "Atlas Calendar" (2026-10-29): the phone's own calendar row
        // (SettingsScreen.kt, `item(key = "calendar")`, CalendarSettingsPlate.kt)
        // and the registry's phone-only Section `calendar`, which
        // test_menu_visibility now requires to be a menu as well
        // (`settings.calendar`, backend/jarvis_menus.py). It is NEVER hideable -
        // it is the switch that turns the feature back on - and it is still a
        // real row with a real menu id, so it needs its PLACE here for the same
        // reason "all-features" above does: MenuVisibilityTest holds this map to
        // the screen's rows, and a line here is what makes it findable in
        // FindAnything (which lists every phone menu that has a place).
        "calendar" to "settings.calendar",
    )

    /** BrainScreen.kt `item(key = ...)` -> menu id (a key not listed is never hideable or is not a menu). */
    val BRAIN: Map<String, String> = mapOf(
        "doing" to "brain.now.right-now",
        "steps" to "brain.now.trace",
        "today" to "brain.work.today",
        "widgets" to "brain.work.widgets",
        "coming-up" to "brain.work.coming-up",
        "goals" to "brain.work.goals",
        "habits" to "brain.work.habits",
        "mood" to "brain.work.mood",
        "workout" to "brain.work.workout",
        "spending" to "settings.spending",
        "retirement" to "brain.work.retirement",
        "quiz" to "brain.work.quiz",
        "decks" to "brain.work.decks",
        "focus" to "brain.work.focus",
        "chatbot" to "brain.work.chatbot",
        "support" to "brain.work.support",
        // The Morning briefing plate is `brain.work.briefing` - BrainScreen.kt
        // guards this item with `menus.shows("brain.work.briefing")` and wraps
        // it in `MenuFrame(menus, "brain.work.briefing")`. The plate's
        // "When it arrives" half is a SECOND menu inside it,
        // `settings.briefing-settings`, and it is in INSIDE below. Pointing
        // this key at that half (as 2026-10-10 did) left the plate's own id
        // with no place at all.
        "briefing" to "brain.work.briefing",
        "progress" to "brain.projects.progress",
        // "Ask for a picture, and keep it" (the owner's decision of
        // 2026-09-27; JARVIS-API section 129; PicturesPlate.kt). It sits in
        // Brain -> Projects beside the Progress pictures, and its own item key
        // lets the menu hide it on its own. The prompts are the owner's own
        // words, so hiding it - or "Hide memory lists and chat history" -
        // takes the pictures off this screen and stops the fetch entirely.
        "pictures" to "brain.projects.pictures",
        "projects" to "brain.tab.projects",
        "attention" to "brain.now.budget",
        "jobs" to "brain.work.jobs",
        "stories" to "brain.work.stories",
        // The job list (2026-10-08, JARVIS-API section 118). Its own item key,
        // because it has to be drawn when there are no Long Fuse jobs at all,
        // but the same one menu decides both - they are two panes of the same
        // "what is the PC working on" answer, and hiding that hides both.
        "tasks" to "brain.work.jobs",
        "watch" to "brain.watch.watchlist",
        "initiative" to "brain.now.findings",
        "memory-counts" to "brain.memory.learning",
        "memory-auto" to "brain.memory.auto",
        "memory-profile" to "brain.memory.profile",
        "memory-shared" to "brain.memory.between-us",
        "topics" to "brain.memory.topics",
        "people-and-things" to "brain.memory.people-things",
        "history" to "entry.history",
        "forget-range" to "brain.history.forget-range",
        "memory" to "brain.memory.waiting",
        "wiki" to "brain.memory.wiki",
        "memory-as-of" to "brain.memory.as-of",
        "models" to "brain.model.models",
        // "Loaded now" and "Measured results" (2026-12-12): the PC's own reads,
        // on the phone since it became the owner's main app (ModelStatusPlate.kt).
        "model-loaded" to "brain.model.resources",
        "model-measured" to "brain.model.measured",
        "hardware" to "settings.hardware",
        "pc-help" to "brain.model.pc-help",
        "tutorials" to "brain.model.tutorials",
        "second-card" to "settings.second-card",
        "big-model" to "settings.big-model",
        "deep-questions" to "brain.memory.deep",
        "compute" to "brain.model.compute",
        "ledger" to "brain.trust.ledger",
        "skills" to "brain.model.skills",
        "capabilities" to "settings.backend-supports",
        "settings-entry" to "entry.settings",
    )

    /**
     * Menus drawn INSIDE another screen or item rather than under an item key of their own:
     * id -> where (a sentence; the test only needs the id to be listed).
     *
     * It is also where a phone menu with NO drawing of its own is written down, which is one
     * entry: `entry.appearance`'s button left Home's row on 2026-11-02. `ui/FindAnything.kt`
     * reads this map as "the phone has nowhere of its own to take you for this id", and
     * MenuVisibilityTest reads it as "this id is placed", so a menu cannot quietly lose its
     * place without one of the two failing.
     */
    val INSIDE: Map<String, String> = mapOf(
        "entry.dictate" to "HomeScreen: the Dictate row under More",
        "entry.voice-draft" to "HomeScreen: the Voice draft row under More",
        "entry.tidy-up" to "HomeScreen: the Tidy up row under More",
        // The phone's Home row drew an Appearance button until 2026-11-02. The
        // owner then asked for Appearance to be Settings-only and for a Reminders
        // button in its place, so the button is gone - and the id is no longer a
        // home-surface toggle. `backend/jarvis_menus.py` keeps it `hide=False`
        // (a switch over a button that no longer exists would hide nothing), and
        // the Appearance row in Settings, `settings.appearance-card` (a real
        // place in SETTINGS above), is the one that hides Appearance. It stays
        // listed here because this map is the phone's record of a menu with no
        // `item(key = ...)` of its own: dropping the line instead would make
        // Find anything list it as a place with no home.
        "entry.appearance" to "HomeScreen: the Appearance button was removed on 2026-11-02 - Appearance is Settings-only now, and the Appearance row in Settings (settings.appearance-card) is the switch that hides it",
        // "entry.voices" was here until 2026-10-10. It was one of TWO ids for
        // the same feature - this row and the desktop's own `settings.voices`
        // card - against backend/jarvis_menus.py's rule that one id means one
        // feature. The duplicate id is gone and the row KEEPS ITS PLACE HERE,
        // under the one id both apps use. It belongs in INSIDE and not in
        // SETTINGS: it is a button drawn inside the Voice item, so it has no
        // `item(key = ...)` of its own, and being in INSIDE is also what
        // exempts it from the MenuFrame rule (no screen wraps a button in one).
        "settings.voices" to "SettingsScreen: the Atlas's voice button in the Voice item",
        // `settings.briefing-settings` (the parity audit of 2026-10-10): the
        // BOTH half of the morning briefing. The plate is `brain.work.briefing`
        // (BrainScreen.kt, item key "briefing"); this id hides only the "When
        // it arrives" block inside that plate (BriefingPlate.kt), which is why
        // it lives here rather than under the plate's own item key.
        "settings.briefing-settings" to "BriefingPlate: the When it arrives block inside the Morning briefing plate",
        // The other six of the eight ids the parity audit of 2026-10-10 turned
        // from desktop-only into features both apps have (`settings.voices` and
        // `settings.briefing-settings` are the two above). Every one of the
        // eight really is on the phone - that is what the correction says - and
        // none of them is drawn under an `item(key = ...)` of its own, so this
        // is where they belong. They are NOT hideable (`hide = false` in
        // backend/jarvis_menus.py, each with its own written reason), which is
        // why no screen reads `menus.shows(...)` for them and why
        // MenuVisibilityTest never asked for a place.
        //
        // `FindAnythingTest` reads this map too, and that is the point: the
        // phone's "Find anything" box lists what it can take the owner to, and
        // a menu drawn inside another card has no such place. A new phone menu
        // that is neither findable nor listed here fails that test by name, so
        // this map cannot quietly grow.
        //
        // Careful with the prose: `tools/check_feature_list.py` scans this file
        // for quoted menu ids, so a sentence that quotes one id and then
        // another as if it were a map entry is read as a menu id of its own and
        // fails that check. Naming ids in backticks, as above, is safe.
        "settings.animal-options" to "SettingsScreen: the animal options inside the Appearance item, which SETTINGS_ALIAS already opens for it",
        "settings.chat-fullness" to "SettingsScreen: the Show how full the chat is switch inside the A new conversation starts after item, which SETTINGS_ALIAS already opens for it",
        "settings.updates" to "ReadinessScreen: the Check for new versions row inside the This app card on Platform checks",
        "settings.about" to "FaqScreen: the About card at the end of Help",
        "brain.history.tags" to "HistoryScreen: the tag chips and the tag editor, which take that screen over",
        "brain.work.activity" to "InboxScreen: the Activity row, which opens Past approvals",
        "entry.voice-check" to "SettingsScreen: the Voice check button in the Voice item",
        "brain.history.tag-suggestions" to "HistoryTags: the last row, Suggest tags overnight",
        "settings.second-card.study-helper" to "SecondCardPlate: the Study helper switch",
        "settings.second-card.referee" to "SecondCardPlate: the Referee suggestions switch",
        "settings.second-card.third-card" to "SecondCardPlate: the Third graphics card section",
        "settings.second-card.chat-card" to "SecondCardPlate: the Everyday chat runs on row",
        "brain.work.quiz.youtube" to "QuizPlate: the YouTube link block",
        "brain.work.quiz.watch" to "QuizPlate: the Watch a video together block (WatchAlongBlock)",
        "settings.focus-presets" to "HardwarePlate: the Focus presets section inside the Hardware plate",
        "settings.atlas-status" to "RoadmapPlate: the What's built and tested section inside the Roadmap plate",
        "settings.media-index" to "SettingsScreen: the Searchable recordings and videos block inside the Folders row (2026-12-12, read-only)",
        // `settings.notifications` (2026-10-29, the settings wrong-app audit's
        // finding 7): the phone DOES change the PC's own seven kinds, inside its
        // Notifications from Atlas row (SettingsScreen.kt, item jarvis-notify,
        // which is why that row stays a `settings-row.*` in FindAnything rather
        // than becoming this menu's place). It is never hideable (`hide` False in
        // backend/jarvis_menus.py), so no screen reads `menus.shows(...)` for it;
        // it is here because FindAnything lists every phone menu that has a
        // place, and the phone draws this one inside that row.
        "settings.notifications" to "SettingsScreen: the PC's own eight notification settings, inside the Notifications from Atlas row",
    )

    /**
     * The menu a link should open for the visit: [screen] is the [Screen] name
     * (`SETTINGS` or `BRAIN`), [section] the item key OpenPlace sent, or null.
     */
    fun menuFor(screen: String, section: String?): String? {
        section ?: return null
        return when (screen) {
            "SETTINGS" -> SETTINGS[SETTINGS_ALIAS[section] ?: section]
            "BRAIN" -> BRAIN[section]
            else -> null
        }
    }

    /** OpenPlace sends the registry's ids; three of them are drawn under another item key. */
    val SETTINGS_ALIAS: Map<String, String> = mapOf(
        "appearance-card" to "appearance",
        "animal-options" to "appearance",
        // "How full is this chat" (2026-12-13) is drawn inside the idle-new item.
        "chat-fullness" to "idle-new",
        "welcome-setup" to "setup-questionnaire",
    )
}
