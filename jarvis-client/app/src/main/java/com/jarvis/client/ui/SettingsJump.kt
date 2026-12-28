package com.jarvis.client.ui

/**
 * The shape of the phone's Settings: six headings, all closed to begin with,
 * and every row under one of them (the owner's answer 2A of 2026-11-30, to the
 * phone UI audit: "about 6 closed headings like Brain"). One heading is open
 * at a time, as on the Brain screen.
 *
 * Until then this file drew a "Jump to:" list of every row at the top of the
 * screen; the headings replaced it, and the search box is unchanged. [ENTRIES]
 * is still the list of rows and their words - the search box, Find anything and
 * "open <a section>" use it.
 *
 * Pure - no Android - so `SettingsJumpTest` can hold it to the screen's real
 * `item(key = ...)` rows: a section added to Settings without a line in
 * [ENTRIES] and a place in one of [GROUPS] fails that test.
 *
 * The keys are SettingsScreen.kt's item keys; the labels are the words the
 * desktop's own list uses where the two apps have the same section.
 */
object SettingsJump {
    /**
     * The row under the search box (the hidden-menus line and [BRAIN_NOTE];
     * the jump list used to be here, hence the name) and the closing spacer:
     * not sections.
     */
    const val LIST_KEY = "jump-list"
    const val TAIL_KEY = "tail"

    /** The one line that says what is NOT in Settings. */
    const val BRAIN_NOTE =
        "Chat history and saved facts are in Brain, not here. " +
            "The learning switches are under \"Talking and learning\"."

    /**
     * The search box's own row (2026-10-09). It is the FIRST `item(key = ...)`
     * on the screen, so it is a row like any other - but it is a control, not
     * a section, so it is never in [ENTRIES] and never filtered out by the
     * search itself. Same shape as [LIST_KEY] and [TAIL_KEY], and
     * `SettingsSearch` carries its words.
     */
    const val SEARCH_KEY = "search"

    /**
     * Where [SEARCH_KEY] sits in `SettingsScreen.kt`'s `SETTINGS_ITEM_INDEX`:
     * the first row, above [LIST_KEY]. Named here so the screen and the test
     * that reads that map cannot disagree about it.
     */
    const val SEARCH_KEY_INDEX = 0

    /**
     * One heading and the rows under it, in the order they are drawn.
     *
     * @param id what the screen remembers as "the open heading".
     * @param title the heading's own words.
     * @param hint one line saying what is inside, drawn under the title.
     * @param rows `item(key = ...)` keys of SettingsScreen.kt, in screen order.
     */
    data class Group(val id: String, val title: String, val hint: String, val rows: List<String>) {
        /** The heading's own `item(key = ...)`: never equal to a row's key. */
        val headingKey: String get() = "settings-heading:$id"
    }

    val TALKING = Group(
        "talking", "Talking and learning",
        "Voice, hands-free, Atlas Live, how replies sound, what is learned.",
        listOf(
            "voice", "handsfree", "live", "manner", "prompt-coach", "idle-new", "learning",
            "search-everywhere", "reading-new", "routines", "setup-questionnaire",
        ),
    )
    val ALLOWED = Group(
        "allowed", "What Atlas may do",
        "What asks first, web search, email, files, your screen.",
        listOf(
            "asks-first", "reach", "app-control", "web-search", "docker", "browser-engine", "handoff",
            "handoff-front", "email-sending", "read-texts", "folders", "files", "protection", "screen-look",
            "sandbox",
        ),
    )
    val SAFETY = Group(
        "safety", "Security, devices and backups",
        "App lock, paired devices, backups.",
        listOf("security", "devices", "backup", "phone-backup"),
    )
    val NOTIFICATIONS = Group(
        "notifications", "Notifications",
        "Smartwatch, other phone apps, and Atlas's own.",
        listOf("watch-notify", "phone-notify", "jarvis-notify"),
    )
    val LOOKS = Group(
        "looks", "How it looks",
        "Theme, Home screen, menus, ways to reach Atlas, tiles.",
        listOf(
            "appearance", "approval-cards", "edit-hud", "menu-visibility", "reach-atlas", "floating-avatar",
            "pip-mode", "quick-tiles", "screen-rate",
        ),
    )
    val REST = Group(
        "rest", "AI model, limits and the rest",
        "The local AI model, limits, calendar, every feature.",
        listOf("model-lane", "on-device-model", "car-reader", "limits", "calendar", "all-features"),
    )

    /** The headings, in the order the screen draws them. */
    val GROUPS: List<Group> = listOf(TALKING, ALLOWED, SAFETY, NOTIFICATIONS, LOOKS, REST)

    /**
     * Rows that wait behind "More settings" (the owner's choice, 2026-12-22):
     * the everyday rows show first under each heading. Nothing is removed, a
     * search shows every match, and a link to one of these opens the rest.
     * The desktop's matching list is `settings-more.js`'s `ADVANCED`.
     */
    val ADVANCED: Set<String> = setOf(
        "handsfree", "prompt-coach", "idle-new", "search-everywhere", "reading-new", "routines",
        "reach", "app-control", "docker", "browser-engine", "handoff", "handoff-front", "email-sending",
        "protection", "screen-look", "sandbox", "phone-backup",
        "approval-cards", "edit-hud", "menu-visibility", "pip-mode", "quick-tiles", "screen-rate",
        "limits", "all-features",
    )

    const val MORE = "More settings"
    const val FEWER = "Fewer settings"

    /** The heading that holds the row [key], or null for a key that is no row. */
    fun groupOf(key: String): Group? = GROUPS.firstOrNull { key in it.rows }

    data class Entry(val label: String, val key: String)

    /** In the order the sections appear on the screen, heading by heading. */
    val ENTRIES: List<Entry> = listOf(
        // ── Talking and learning ──
        Entry("Voice", "voice"),
        // "Hands-free" (the owner's request, 2026-11-04): reads each approval
        // card out on this phone and listens for "confirm" or "deny". The
        // label is this section's own title.
        Entry("Hands-free", "handsfree"),
        // Atlas Live's own section (2026-12-14): the PC's Live timings, drawn
        // by LimitsPlate.kt with `liveOnly`. The label is its own heading.
        Entry("Atlas Live", "live"),
        Entry("How Jarvis talks", "manner"),
        Entry("Prompt coach", "prompt-coach"),
        // The desktop's own words for the same section (settings.html, `#idle-new`).
        Entry("A new conversation starts after", "idle-new"),
        // The two learning switches, the same ones Brain's Memory tab draws.
        Entry("Learning", "learning"),
        // Which places one "search everywhere for ..." looks in (2026-12-13).
        Entry("Search everywhere", "search-everywhere"),
        // What Atlas reads in the background on the PC (2026-12-26).
        Entry("Reading new things", "reading-new"),
        // The routines saved by chat or Atlas Live, and their switch (2026-12-13).
        Entry("Routines", "routines"),
        // The section's own heading (SettingsScreen.kt; JARVIS-API section 147).
        Entry("Personalize Jarvis", "setup-questionnaire"),
        // ── What Atlas may do ──
        Entry("What asks first", "asks-first"),
        Entry("What Jarvis can reach", "reach"),
        // Phone-only (the accessibility service as an OPTION, with an allow-list
        // the owner fills in by hand), so the label is its own title.
        Entry("App control", "app-control"),
        Entry("Web search", "web-search"),
        Entry("Docker", "docker"),
        Entry("Browser without a window", "browser-engine"),
        // The two captcha rows, in the desktop jump list's own words
        // (settings.html, `#handoff` and `#handoff-front`).
        Entry("When the phone does not answer", "handoff"),
        Entry("When a captcha stops Jarvis", "handoff-front"),
        Entry("Sending email", "email-sending"),
        // Phone-only: the texts are on this phone and its switch is here.
        Entry("Reading texts", "read-texts"),
        Entry("Folders Jarvis may look in", "folders"),
        // ONE file Jarvis sent after its own approval card (JARVIS-API 172).
        Entry("File from your PC", "files"),
        // The PC's owner-editable list of what Jarvis may not touch.
        Entry("Protected from Jarvis", "protection"),
        Entry("Look at this and Watch with me", "screen-look"),
        Entry("Data and maths sandbox", "sandbox"),
        // ── Security, devices and backups ──
        Entry("Security", "security"),
        Entry("Devices", "devices"),
        Entry("Backups", "backup"),
        // Phone-only: THIS phone's own settings, sealed into one file.
        Entry("Phone settings backup", "phone-backup"),
        // ── Notifications ──
        Entry("Smartwatch notifications", "watch-notify"),
        Entry("Phone notifications", "phone-notify"),
        // Points at Android's own per-app notification screen.
        Entry("Notifications from Jarvis", "jarvis-notify"),
        // ── How it looks ──
        Entry("Appearance", "appearance"),
        // How much of an approval card is shown at first.
        Entry("Approval cards", "approval-cards"),
        // The phone's own Edit HUD. Phone-only, so the label is its own title.
        Entry("Home screen", "edit-hud"),
        Entry("Show or hide menus", "menu-visibility"),
        // Phone-only: every way into Atlas from outside the app.
        Entry("Reach Atlas from anywhere", "reach-atlas"),
        Entry("Floating Jarvis", "floating-avatar"),
        // Its own row: it and Floating Jarvis may both be on (PIP-DESIGN §2.2).
        Entry("Picture-in-picture", "pip-mode"),
        Entry("Quick Settings tiles", "quick-tiles"),
        // Phone-only: the desktop draws on a monitor.
        Entry("Screen refresh rate", "screen-rate"),
        // ── AI model, limits and the rest ──
        Entry("The local model", "model-lane"),
        Entry("On-device AI model", "on-device-model"),
        // Phone-only: the phone is what is in the car.
        Entry("Car reader", "car-reader"),
        // The PC's own limits table (backend/jarvis_limits.py).
        Entry("Limits and how often Jarvis does things", "limits"),
        // The calendar's own ON/OFF switch.
        Entry("Atlas Calendar", "calendar"),
        Entry("All features and abilities", "all-features"),
    )
}
