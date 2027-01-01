package com.jarvis.client.ui

import com.jarvis.client.net.Calendar
import com.jarvis.client.net.Handsfree
import com.jarvis.client.net.PhoneTexts
import com.jarvis.client.net.MenuCatalog
import com.jarvis.client.net.ModelLane

/**
 * Search inside Settings - the phone's half of the desktop's search box
 * (`jarvis-desktop/src/settings-search.js`; `docs/SETTINGS-UX-DESIGN.md`).
 *
 * The owner's request of 2026-10-09: "a lot more visually simple, with a
 * search bar in settings. I still want everything adjustable, just easier to
 * find and more efficient." Settings had grown to twenty-one sections; its
 * headings (SettingsJump.kt) are the way to a section you already know, and
 * this is the way to one you do not.
 *
 * Pure - no Android - so [SettingsSearchTest] can hold three things that
 * would otherwise drift:
 *
 *  1. **The words are the same as the desktop's.** [SettingsSearchWords]
 *     carries the box's name, the placeholder, the hint, the empty state and
 *     the two count lines, and the test reads both copies. Two apps that say
 *     different things about the same feature is exactly the drift the
 *     open-chat phrase list already cost this project once.
 *  2. **Every section on the screen can be found.** [ROWS] is one entry per
 *     `item(key = ...)` in `SettingsScreen.kt`, and the test holds it to that
 *     screen's own rows - a section added without a line here fails.
 *  3. **The words really are the app's words.** Every `quotes` phrase and every
 *     `titles` name must appear in that section's own source, so an index
 *     cannot describe a screen that no longer exists. This is the phone's
 *     answer to the desktop's "the words are read off the page" - Compose
 *     cannot hand a test its rendered text, so the test reads the composables
 *     instead.
 *
 *  `titles` is the half of that which was missing until 2026-10-13, and the
 *  owner's own defect: the box knew a section's heading and its prose, and not
 *  the names of the switches drawn on it. Typing **"Hide memory lists and chat
 *  history"** - the switch's own words, four steps down in Security - answered
 *  **"Nothing here matches that."** (`SettingsSearchTest`'s "a switch is found
 *  by the words printed on it" measures exactly that, and its "the indexed
 *  switch names are the app's own, and no switch of theirs is missing" reads
 *  the named sources for every `SwitchRow(title = ...)` so a section cannot
 *  quietly grow a switch the index does not know.)
 *
 * It changes nothing: no section, switch or value is touched, and clearing
 * the box puts every row back. Nothing here calls the network or the desktop.
 *
 * HOW A QUERY MATCHES (2026-10-13). The box used to be one strict substring
 * test, so ONE typo found nothing: "notifcation" hid the very section it
 * should have found. It now tokenises the query, needs EVERY word typed to be
 * found (AND, not OR), ranks a heading word above a body word, and reaches
 * "the closest recognised wording" only as a last step after exact and prefix
 * have both failed - see [rank], [rankPart], [tokenTier] and [fuzzyHit], where
 * the four tiers, the edit-distance table and the two-character prefix guard
 * are written down with their reasons. This is the phone's half of the
 * owner's "find settings by the closest recognised wording" request; the
 * desktop's `rank` (`jarvis-desktop/src/settings-search.js`) carries the same
 * rule, and the SHARED fixture
 * (`jarvis-desktop/tests/fixtures/settings-search-cases.json`, generated from
 * the desktop engine) is read by [SettingsSearchTest] so the two cannot drift
 * on the rules - two clients that describe one box differently is the drift
 * this repository has already paid for once.
 *
 * WHICH WORDS CAN ANSWER, AND IN WHAT ORDER (2026-10-28). The rules above say
 * how well a word matches; this is what a match is allowed to be. A section's
 * words are of two kinds: the ones it NAMES - its heading, the names of the
 * controls drawn on it ([Row.titles]), and this index's own synonyms
 * ([Row.label]) - and the sentences it PRINTS ([Row.quotes]), which mention
 * other features in passing. Both still match, but a match found only in the
 * prose no longer answers while another section names what was typed: typing
 * **"pair"** used to return `VOICE -> APPEARANCE -> DEVICES`, because Voice and
 * Appearance both print the conditional line "Pair with your desktop first -
 * these settings live on it." and every hit was the same weakest tier, so the
 * screen's own order decided it and the card with the button on it came third
 * (Gemini's F4, measured on the owner's phone). Now Devices names "pair" - its
 * button is "Pair with your PC" - and the two passing mentions do not answer.
 * That is [namesIt] and the rule in [matching]; the tiers and [rankPart] are
 * untouched, so the shared cross-app fixture still holds both engines to one
 * rule set.
 *
 * A QUERY CAN ALSO ANSWER "NOT HERE" (2026-11-02). [ROWS] is Settings' own
 * rows, and a few of the app's features are not among them: the nine focus
 * presets are drawn inside the Brain's Hardware plate. [ELSEWHERE] carries
 * those, in the app's own words, and [matching] is untouched by them - the
 * screen draws them under the box beside the filtered cards, and tapping one
 * opens the place. The owner typed **"presets"** into this box on 2026-11-02
 * and got "Nothing here matches" with no way on; that is the case this
 * answers.
 */
object SettingsSearch {

    /**
     * One section, and the words a search may find it by.
     *
     * @param key the `item(key = ...)` `SettingsScreen.kt` draws it under.
     * @param title the section's own heading, in the app's words.
     * @param label extra words for the controls that have no heading of their
     *   own ("Train my voice", "Think through complex questions").
     * @param titles THE NAMES OF THE CONTROLS DRAWN UNDER THIS SECTION - the
     *   exact words a `SwitchRow`, a sub-section or a plate puts on the screen
     *   ("Hide memory lists and chat history", "Follow the system"). Each one
     *   must appear in [source] as the literal the control is really drawn
     *   with, so the index cannot quote a switch the screen no longer has.
     *   This is the field the defect of 2026-10-13 asked for: a switch was
     *   findable by the names Atlas answers to and by the section's prose, and
     *   NOT by the words printed on it. Defaulted, so a row that draws no
     *   control of its own says nothing rather than an empty list twice.
     * @param quotes the detail sentences under those controls, the same
     *   words the screen shows. Each one must appear in [source].
     * @param source the files `SettingsSearchTest` looks for those titles and
     *   quotes in, and - for a row that names a switch - the files it reads to
     *   prove no switch of that section was left out of the index.
     */
    data class Row(
        val key: String,
        val title: String,
        val label: String,
        val titles: List<String> = emptyList(),
        val quotes: List<String>,
        val source: List<String>,
        /**
         * Words the PC prints in this section at run time (a row title from its
         * own table). Searched like [quotes], so they never crowd out a section
         * that names the word, but not held to [source]: the app has no copy.
         */
        val more: String = "",
    )

    /** Where a title is checked, relative to `jarvis-client/.../com/jarvis/client/`. */
    private val SCREEN = listOf("ui/screens/SettingsScreen.kt")

    /**
     * The four ways a word typed can be found, strongest first - the same
     * numbers the desktop's `settings-search.js` uses (`EXACT`, `PREFIX`,
     * `FUZZY`, `DETAIL`), so a rank from either app means the same thing.
     * See [rank] for what each one matches.
     */
    private const val EXACT = 4
    private const val PREFIX = 3
    private const val FUZZY = 2
    private const val DETAIL = 1
    private val JUMP = listOf("ui/SettingsJump.kt")
    private val PLATES = "ui/screens/"

    /**
     * In the order the screen draws them. "appearance" and "floating-avatar"
     * are the screen's own keys (the registry calls the first
     * "appearance-card"; `MenuPlaces.SETTINGS_ALIAS` maps it), and every
     * other key is the same one the desktop's own card carries.
     *
     * `source` is where the title and quotes are looked for. Where the words
     * live in `SettingsJump.ENTRIES` rather than in a section body - the
     * sections that hold one button or one plate - that file is named
     * instead, because those entries ARE the app's words for that section.
     */
    val ROWS: List<Row> = listOf(
        Row(
            // "Personalize Atlas" (S2, 2026-10-20, renamed 2026-11-03;
            // JARVIS-API section 147): the PC's questions in its own sections,
            // its READ-ONLY plan and its one progress line. The heading, the
            // kicker and the "changes are made on the PC" line are
            // SetupQuestionnaire's own constants, so the quotes are looked for
            // there. Neither the kicker nor the number of questions is typed
            // here: the count is the PC's (`view.questions.size`).
            key = "setup-questionnaire", title = "Personalize Atlas",
            label = "tutorial; onboarding; quiz; " +
                "Personalize Atlas; customization quiz; setup quiz; " +
                "setup questionnaire; first-time setup; how Atlas behaves; " +
                "starting out; recommended setup; what would change; " +
                "welcome setup; start here; scan this PC; choose models; graphics cards",
            quotes = listOf(
                "Questions about how you want Atlas to behave, in short sections.",
                "This screen only shows what your answers would change.",
            ),
            source = JUMP + listOf("net/SetupQuestionnaire.kt"),
        ),
        Row(
            key = "devices", title = "Devices",
            // "Signed approvals" (the owner could not find it by search on
            // 2026-12-06: "signed" matched nothing and "approvals" matched three
            // other sections). It is the Devices card's own heading, so the words
            // for it and for its one button live here, with the plain names a
            // person would type for it ("approval key").
            label = "QR code; server address; token; Tailscale; Meshnet; NordVPN; connection; key; " +
                "Paired devices; each device's own key; pair a phone; remove a device; " +
                "signed approvals; approval key; turn on signed approvals; " +
                "approve risky cards from this phone; " +
                "Apple Watch; iPhone health readings", // APPLE-WATCH-BRIDGE
            // The two buttons the card really draws (DevicesPlate.kt, whose
            // words are net/Devices.kt's own constants - the row names that
            // file for the same reason `browser-engine` names
            // net/BrowserEngine.kt). "Pair with your PC" is here because it is
            // the way back INTO pairing and the owner went looking for it
            // (2026-10-28); "Unpair & clear the token" because it is the
            // control the fixed "Needs your OK" line used to cover, so it must
            // at least be findable by the words printed on it. Before this the
            // section matched "pair" only through the synonyms above, the same
            // weakest tier as the passing mentions in Voice and Appearance -
            // Gemini's F4.
            titles = listOf("Pair with your PC", "Unpair & clear the token", "Signed approvals"),
            quotes = listOf("Devices"),
            source = JUMP + listOf(PLATES + "DevicesPlate.kt", "net/Devices.kt"),
        ),
        Row(
            key = "voice", title = "Voice",
            // "Stop speaking when I press the mic" is a switch drawn inside the
            // Voice card (the same UI, `VoiceSwitchesPlate.kt`): the owner's ask
            // of 2026-11-13, on by default. Its exact printed words are here so
            // typing them finds Voice - the 2026-10-13 rule that a switch is
            // findable by the words on it.
            label = "hey Atlas; wake word; wake phrase; always listening; listen while my PC is off; microphone; mic; voice print; speaker recognition; read aloud; speak answers out loud; mute; speaking speed; change voice; male female voice; custom voices; accent; text to speech; TTS; strictness; locked phone; " +
                "Train my voice; Voice check; Atlas's voice; Listen on this phone; " +
                "Mic button while Atlas is busy; queue my message; stop speaking; interrupt Atlas; barge in; " +
                "When you talk over Atlas in Live; Pause at once; Lower its voice first",
            quotes = listOf(
                "Whether Atlas knows your voice, how strict that check is, and ",
                "Pair with your desktop first - these settings live on it.",
            ),
            source = SCREEN,
        ),
        Row(
            key = "handsfree", title = Handsfree.SECTION,
            // One word is deliberately absent: "voice". Typing "voice" must
            // still answer Voice first and the features directory second, and a
            // third row matching it would make the owner's own heading the
            // third answer to a word he did not type about hands-free. "spoken"
            // and "confirm" say the same thing to a reader.
            label = "hands free; " +
                "Hands-free; hands free mode; read approval cards out loud; " +
                "listening for confirm or deny; say confirm or deny; answer a card " +
                "without touching it; spoken confirm; spoken deny; text message " +
                "without typing; send a text; write a text message to a contact; " +
                "SMS; microphone window",
            // Both quotes are net/Handsfree.kt's own constants - the plate that
            // draws them prints those strings rather than writing its own - so
            // the words a search answers to are the words the screen shows.
            quotes = listOf(
                "Atlas reads each approval card out loud on this phone, then listens for your answer",
                "The microphone opens only while a card is being answered",
            ),
            // No `titles`: the one switch's title is `Handsfree.ON`/`OFF`, which
            // are two of this module's constants rather than a literal in the
            // plate, and the switch-name walk only covers the rows it lists.
            source = listOf("net/Handsfree.kt") + SCREEN,
        ),
        Row(
            // Atlas Live's own section (2026-12-14, the owner's "2b"): the PC's
            // `live_*` limit rows, drawn by LimitsPlate.kt with `liveOnly`. The
            // word "voice" is deliberately absent, for the same reason as
            // Hands-free: typing "voice" must still answer Voice first.
            key = "live", title = "Atlas Live",
            label = "live speed; ChatGPT; cloud AI; Gemini; Claude; Atlas Live; Live; " +
                "live conversation; how long Live listens; quiet timer; hold on; " +
                "give me a minute; keep Live open while thinking; finish talking; " +
                "pause before answering; say it when Live cannot answer; " +
                "how Live looks; full screen Live; classic layout",
            // The plate's own first line, from `ui/screens/LimitsPlate.kt`.
            quotes = listOf("How long Atlas Live listens, waits and holds while you talk."),
            more = SettingsSearchMore.LIVE_TITLES,
            source = JUMP + listOf("ui/screens/LimitsPlate.kt"),
        ),
        Row(
            key = "manner", title = "How Atlas talks",
            label = "bold; bullets; markdown; headings; lists; formatting; answer layout; short answers; long answers; length; personality; tone; humour; humor; jokes; style; wording; teaching; answer buttons; how sure Atlas is; confidence; push; " +
                "Manner; plain answers; humour; thinking levels; deep thinking; " +
                "anti-slop filter; em-dashes; gentle tips; tips; hints; when Atlas speaks up; suggestions; questions about new features; " +
                "coaching; push dial; pause coaching; nudges",
            // Every quote must be the app's own words in a file the row names
            // (SettingsSearchTest holds this): the plate says "Anti-Slop
            // filter" and "Allow em-dashes (—)", and the label above carries
            // the lowercase spellings the search index needs.
            quotes = listOf(
                "How Atlas talks", "Anti-Slop filter", "Allow em-dashes", "em-dashes",
                "When Atlas speaks up", "Pause all coaching",
            ),
            source = JUMP + listOf(
                PLATES + "MannerPlate.kt", PLATES + "AntislopPlate.kt",
                PLATES + "OffersPlate.kt", "net/Offers.kt",
                // Coaching (2026-12-12) is drawn inside this row.
                "net/Coaching.kt",
            ),
        ),
        Row(
            key = "prompt-coach", title = "Prompt coach",
            label = "better prompt; " +
                "Coach this; rewrite a question; score a prompt",
            quotes = listOf("Prompt coach"),
            source = JUMP + listOf(PLATES + "PromptCoachPlate.kt"),
        ),
        Row(
            // "A new conversation starts after ..." (the audit of 2026-10-08): a
            // CLIENT-SIDE choice saved on this phone only, so its heading is
            // ChatHistory's own constant.
            key = "idle-new", title = "A new conversation starts after",
            // "Show how full the chat is" (2026-12-13) is drawn in the same
            // item, so its switch is found here too (ChatFullness.SWITCH).
            label = "new chat; new conversation; context window; chat full; timeout; " +
                "How long a chat can sit idle before the next message starts a new one; how full is this chat",
            quotes = listOf("A new conversation starts after", "Show how full the chat is"),
            source = JUMP + listOf("net/ChatHistory.kt", "net/ChatFullness.kt"),
        ),
        Row(
            // "Learning" (2026-10-28, the settings audit's G1): the two
            // learning switches, which had no Settings row before this. The
            // section's heading and its one note are LearningSettingsPlate's
            // own constants, so they are looked for there; the two automatic
            // switches under it reuse AutoLearn's rows, whose names are in the
            // label below.
            key = "learning", title = "Learning",
            label = "memory; forget; " +
                "Learning; background learning; learn automatically; learn by itself; " +
                "remember; saved facts; sensitive topics; automatic learning; smart memory; " +
                "skip passing questions; quieter recall; old trivia; facts said twice; " +
                "self-review; review itself; suggestions",
            titles = listOf("Background learning"),
            // "Smart memory" (2026-12-13): the five switches drawn under this
            // card by SmartMemoryPlate.kt, whose title is SmartMemory.TITLE.
            quotes = listOf(
                "never from web pages, emails, documents or notes. These are the same ",
                "Smart memory", "Atlas reviews itself",
            ),
            source = listOf(
                "ui/screens/LearningSettingsPlate.kt", "ui/screens/SmartMemoryPlate.kt",
                "net/SmartMemory.kt", "ui/screens/SelfReviewPlate.kt", "net/SelfReview.kt",
            ),
        ),
        Row(
            // "Routines" (2026-12-13): the routines the owner saved by chat or
            // Atlas Live and the "Run routines by name" switch. The note is
            // quoted from Routines' own constant.
            key = "routines", title = "Routines",
            label = "macros; " +
                "Routines; routines settings; routines you say once; run routines by name; my routines; " +
                "delete a routine",
            quotes = listOf("later does each step in order, as if you typed it, and a step that "),
            source = JUMP + listOf("net/Routines.kt", PLATES + "RoutinesPlate.kt"),
        ),
        Row(
            // "Reading new things" (2026-12-26): what Atlas reads in the
            // background on the PC. The choices and sources are the PC's own,
            // so only the note is quoted, from ReadingNew's own constant.
            key = "reading-new", title = "Reading new things",
            label = "Reading new things; what Atlas reads; read only new or changed things; " +
                "when Atlas reads new photos; forget what it read; leave a folder out of reading",
            quotes = listOf("Atlas keeps one list of what it has already read on your PC, so it only reads "),
            source = JUMP + listOf("net/ReadingNew.kt", PLATES + "ReadingNewPlate.kt"),
        ),
        Row(
            // "Search everywhere" (2026-12-13): which of the owner's own places
            // one search looks in. The switches are the PC's own rows (their
            // labels come from the PC), so only the note is quoted, from
            // SearchEverywhere's own constant.
            key = "search-everywhere", title = "Search everywhere",
            label = "Search everywhere; search all my stuff; search everything at once; " +
                "leave a place out of search everywhere",
            quotes = listOf("looks through your old chats, saved facts, files and notes on your PC "),
            source = JUMP + listOf("net/SearchEverywhere.kt", PLATES + "SearchEverywherePlate.kt"),
        ),
        Row(
            // "Atlas Calendar" (2026-10-29): the ONE switch that turns the
            // whole feature on or off for both apps and the home-screen widget.
            // Its heading and its detail line are the feature's own constants in
            // net/Calendar.kt, so the quotes are looked for there rather than in
            // the Settings plate - the plate prints those same two strings.
            //
            // One word is deliberately absent from these search words: the name
            // of a single day, which is also the title of one of Brain's plates.
            // `tools/check_feature_controls.py` decides whether that plate has
            // Settings evidence on the phone by looking for its name in these
            // four phone Settings sources, so writing it here would claim a
            // Settings row for a plate that has none. "what is on my day" says
            // the same thing to a reader and collides with nothing.
            key = "calendar", title = Calendar.TITLE,
            label = "Atlas Calendar; the calendar; my calendar; events; appointments; " +
                "month view; the month grid; what is on my day; turn the calendar off; " +
                "turn the calendar on; calendar widget; home-screen calendar",
            quotes = listOf(
                Calendar.TITLE,
                "Your own events, kept on your PC - beside the reminders, not in your phone's ",
            ),
            source = JUMP + listOf("net/Calendar.kt", PLATES + "CalendarSettingsPlate.kt"),
        ),
        Row(
            key = "watch-notify", title = "Smartwatch notifications",
            label = "wear; smartwatch; " +
                "Smartwatch; watch; notifications on a watch",
            quotes = listOf("Smartwatch notifications"),
            source = JUMP + listOf(PLATES + "WatchNotifyPlate.kt"),
        ),
        Row(
            key = "phone-notify", title = "Phone notifications",
            label = "Read phone notifications; notification access; hide one-time codes; " +
                "which apps may send them; notification digest; daily digest; what did I miss",
            quotes = listOf("Phone notifications", "Notification digest", "Daily digest"),
            source = JUMP + listOf(PLATES + "PhoneNotificationsPlate.kt"),
        ),
        Row(
            // "Notifications from Atlas" (the owner's decision of 2026-10-09):
            // one line and one button into Android's own per-app notification
            // screen, which is where this phone's per-kind switches really are.
            key = "jarvis-notify", title = "Notifications from Atlas",
            label = "do not disturb; quiet hours; sounds; alarm; reminders; alerts; " +
                "test notification; Android's own notification switches; alarms; " +
                "reminders; approvals; which kinds this phone shows; " +
                "quotes from your own list and how often",
            quotes = listOf(
                "Android decides whether this phone shows what Atlas sends from your ",
                "Change how often",
                "Clear my list",
            ),
            more = SettingsSearchMore.NOTIFY_TITLES,
            source = JUMP + listOf(PLATES + "JarvisNotifyPlate.kt", PLATES + "QuotesPlate.kt"),
        ),
        Row(
            key = "permissions", title = "Atlas's access at a glance",
            label = "permissions; access; microphone; camera; location; pause everything; " +
                "recent activity; unused access",
            quotes = listOf("Recent activity", "Allowed but not used lately"),
            source = JUMP + listOf(PLATES + "PermissionsPlate.kt"),
        ),
        Row(
            key = "asks-first", title = "What asks first",
            label = "permissions; approve automatically; confirmations; lockdown; rules; " +
                "Approval cards; ask me first; what needs your OK; lights without a card; " +
                "allow, ask or block; run freely; never; block an action",
            quotes = listOf("What asks first"),
            source = JUMP + listOf(PLATES + "AsksFirstPlate.kt", PLATES + "ActionRulesPlate.kt"),
        ),
        Row(
            key = "reach", title = "What Atlas can reach",
            label = "smart home; lights; " +
                "Home Assistant; calendar; email; notes; tools; what Atlas may read",
            quotes = listOf("What Atlas can reach"),
            source = listOf(PLATES + "ReachPlate.kt"),
        ),
        // "App control" (the owner's decision of 2026-10-19: "enable
        // accessibility service with control by jarvis as an option in the
        // android app"). No `titles`: its one switch's title is drawn from
        // data/AppControl.kt's constants rather than a literal in the plate,
        // and the switch-name walk only covers the two rows it lists.
        Row(
            key = "app-control", title = "App control",
            label = "control my phone; " +
                "Accessibility service; let Atlas control this phone; " +
                "apps Atlas may act in; allow-list; one approval card per step; " +
                "your own commands; saved commands; " +
                "read my screen; scroll down; scroll and read without asking; free scrolling; " +
                "close apps; force stop; close background apps; battery use; Shizuku",
            quotes = listOf(
                "Off by default. Atlas acts only while this is on and only in the apps " +
                    "you add below. Every tap or typing needs one card. " +
                    "Android's own Accessibility switch must be on too, and the PC's own " +
                    "switch (Settings, Limits and frequency).",
            ),
            source = SCREEN + listOf(
                PLATES + "AppControlPlate.kt", PLATES + "AppCommandsPlate.kt",
                PLATES + "CloseAppsPlate.kt", "net/CloseApps.kt",
                "data/AppControl.kt", "data/AppCommands.kt",
            ),
        ),
        Row(
            key = "web-search", title = "Web search",
            label = "internet search; google; online; API key; " +
                "Search providers; SearXNG; DuckDuckGo; Exa; Tavily; Brave; DeepSeek; API keys",
            quotes = listOf("Web search"),
            source = JUMP + listOf(PLATES + "WebSearchPlate.kt"),
        ),
        Row(
            key = "docker", title = "Docker",
            label = "Containers; SearXNG; start web search by itself; code box",
            quotes = listOf("Start web search by itself"),
            source = JUMP + listOf(PLATES + "DockerPlate.kt", "net/Docker.kt"),
        ),
        Row(
            key = "browser-engine", title = "Browser without a window",
            label = "Headless browser; Obscura; read a page; no window; " +
                "ad blocker; ads and trackers; Block ads and trackers",
            quotes = listOf("Browser without a window (Obscura)"),
            // The section's heading is the words module's own constant, so
            // the quote is looked for there rather than in the plate.
            source = JUMP + listOf("net/BrowserEngine.kt"),
        ),
        Row(
            key = "handoff", title = "When the phone does not answer",
            label = "Captcha hand-off; keep offering it; how long the offer stays",
            quotes = listOf("When the phone does not answer"),
            source = JUMP + listOf("net/HandoffMode.kt"),
        ),
        Row(
            // What a captcha does about the browser window it is blocking (the
            // owner's decision of 2026-10-09). Its heading and both choice lines
            // are net/HandoffFront.kt's own constants, so the quote is looked
            // for there, like the browser heading.
            key = "handoff-front", title = "When a captcha stops Atlas",
            // Both choice lines are `HandoffFront.LEAVE_IN_PLACE_LABEL` and
            // `BRING_TO_FRONT_LABEL` word for word, so the words the box answers
            // to are the words the two buttons carry ("Leave it where it is" -
            // the index used to say "leave the window where it is", which no
            // screen has ever printed).
            label = "A captcha or a sign-in page blocking a window; leave it where it is; " +
                "bring it to the front",
            quotes = listOf("When a captcha stops Atlas"),
            source = JUMP + listOf("net/HandoffFront.kt"),
        ),
        Row(
            key = "email-sending", title = "Sending email",
            label = "email; gmail; mail; " +
                "Send email; drafts; recipients; reply",
            quotes = listOf("Sending email"),
            source = JUMP + listOf(PLATES + "EmailSendingPlate.kt"),
        ),
        Row(
            key = "read-texts", title = PhoneTexts.SECTION,
            label = "read my texts; read texts; text messages; SMS; check my texts on a schedule; " +
                "skip list; Read your text messages",
            quotes = listOf("Atlas reads your texts only when you ask"),
            source = listOf("net/PhoneTexts.kt"),
        ),
        Row(
            // "Folders Atlas may look in" now carries TWO doors of its own
            // (2026-11-05: send a document, and bring a Notion export in from
            // the phone; 2026-11-13: a photo rides the first door as a plain
            // file copy), so the words a person would type for them are in the
            // same row's label and quotes - `net/Upload.kt` and
            // `net/NotionImport.kt` print them, so the index quotes the app's
            // own words rather than inventing a second copy.
            key = "folders", title = "Folders Atlas may look in",
            label = "vault; documents; trash; " +
                "Which folders Atlas may read; Obsidian; Logseq; Joplin; Notion; " +
                "send a document from your phone; send a photo from your phone; a photo as " +
                "a file; phone uploads; upload a file; " +
                "bring in a Notion export; the .zip Notion made; From my phone",
            quotes = listOf(
                "Folders Atlas may look in",
                "Send a document",
                "Send a document or a photo",
                "Bring in a Notion export",
            ),
            source = JUMP + listOf(
                PLATES + "FoldersPlate.kt",
                "net/Upload.kt",
                "net/NotionImport.kt",
            ),
        ),
        Row(
            key = "files", title = "File from your PC",
            label = "downloads; " +
                "A file Atlas sent to this phone; view it; save it to Downloads; " +
                "ten minutes; one download",
            quotes = listOf("File from your PC"),
            source = JUMP + listOf(PLATES + "SendFilePlate.kt"),
        ),
        Row(
            key = "protection", title = "Protected from Atlas",
            label = "block folder; " +
                "What Atlas may not touch; blocked; read-only; protected folders, files " +
                "and programs; remove protection",
            quotes = listOf("Protected from Atlas"),
            source = JUMP + listOf(PLATES + "ProtectedPlate.kt"),
        ),
        Row(
            key = "screen-look", title = "Look at this and Watch with me",
            label = "screenshot; watch with me; " +
                "Screen; camera; picture mode; look at my screen",
            quotes = listOf("Look at this and Watch with me"),
            source = JUMP + listOf(PLATES + "LookPlate.kt"),
        ),
        Row(
            // "Data and maths sandbox" (LM-1C, 2026-10-18): the switch that
            // offers the small read-only Python tool to the AI model. The
            // section's heading is SandboxExec's own constant, so the quote is
            // looked for there rather than in the plate.
            key = "sandbox", title = "Data and maths sandbox",
            label = "Python; maths; data; sums; averages; script; sandbox; sandboxed code",
            quotes = listOf("Data and maths sandbox"),
            source = JUMP + listOf("net/SandboxExec.kt"),
        ),
        Row(
            key = "appearance", title = "Appearance",
            label = "dark mode; light mode; font; text size; colors; background; glow; corners; spacing; thumbs under answers; tabs row; face colours; face editor; animations; start-up animation; frame rate; battery; sharpness; pet; screen transitions; needs you card; " +
                "Theme; colours; face; face studio; animal options; sharpness; frame rate; " +
                "simple home; a simpler home screen",
            // The screen's own "More options" fold (AppearanceScreen.kt) plus
            // the face editor it draws (FaceEditor.kt). The device cards these
            // switches belong to are what makes "Follow the system" and
            // "Battery saver" findable here, where a person would look for them.
            titles = listOf(
                "Follow the system",
                "More options",
                "Make room for approvals",
                "Shrink the face while typing",
                "Follow the reply",
                "Face editor",
                "Auto adjust",
                "Battery saver",
                "Rest to save battery",
                // The button on this card ("face studio" found nothing).
                "Face studio",
                "Simple Home",
            ),
            quotes = listOf(
                "Theme, the reactor's face, the animal options, and how it all looks.",
                "Pair with your desktop first - Appearance shares the face and ",
            ),
            source = SCREEN + listOf(
                PLATES + "AppearanceScreen.kt", PLATES + "FaceEditor.kt", PLATES + "SimpleHome.kt",
            ),
        ),
        Row(
            // "Approval cards" (the owner's request of 2026-10-09: "a more simple
            // summary, with an explain more button ... and approval card
            // preferences such as this should be changeable in the settings").
            // The heading and both choice lines are net/CardSummary.kt's own
            // constants, so the quote is looked for there, like the browser
            // heading - and the value is the PC's, so the row is the same
            // setting on the desktop.
            key = "approval-cards", title = "Approval cards",
            label = "Explain more; the short summary; the whole card; how much of a card " +
                "is shown; always show everything; start short",
            quotes = listOf("Nothing is hidden from you - it is one tap away."),
            source = JUMP + listOf("net/CardSummary.kt", PLATES + "ApprovalCardsPlate.kt"),
        ),
        // "Home screen" (2026-11-02): the phone's own Edit HUD. The words here
        // are the ones the row and the editor print - "Home screen", "the
        // layout", the four sections' names - so a search for how the app is
        // arranged finds it, and "edit hud" (what the screen is called once it
        // opens) finds it too.
        Row(
            key = "edit-hud", title = "Home screen",
            label = "Home screen; my home screen; the main screen; edit hud; Edit HUD; " +
                "the layout; rearrange; reorder; move cards; cards button; the top strip; the hero; " +
                "the body; the composer; the four sections; presets; " +
                "duplicate a preset; reset the layout; import a layout; export a layout",
            quotes = listOf(
                "The five built-in arrangements are read-only. Duplicate one to make it yours.",
            ),
            source = SCREEN,
        ),
        Row(
            key = "menu-visibility", title = "Show or hide menus",
            // "Fold a card away" was the phrase here until 2026-10-13, found by
            // the sweep that followed the switch-title defect: no screen has
            // ever said it. The plate's own two states are `MenuWords.FOLDED_LINE`
            // ("Folded. Tap Open to see it.") and `MenuWords.STATE_EXPANDED`
            // ("Expanded"), so those are the words this row offers now, and
            // `source` names the plate they live in.
            label = "Hide a menu; show a menu; folded; expanded; the " +
                "three hidden - Show line",
            quotes = listOf("Show or hide menus"),
            source = JUMP + SCREEN + listOf(PLATES + "MenuVisibilityPlate.kt"),
        ),
        // "Reach Atlas from anywhere" (2026-12-26, ReachAtlasPlate.kt): the
        // words live in net/ReachWords.kt.
        Row(
            key = "reach-atlas", title = "Reach Atlas from anywhere",
            label = "shortcuts to Atlas; open Atlas from another app; assistant; " +
                "home button; hold the home button; power button; small panel; pop-up; " +
                "read to me; car; bluetooth; headphones; plug in at night; brief aloud; " +
                "android auto; lock screen; counts widget; " +
                "share; share sheet; highlight text; " +
                "select text; Ask Atlas; tile; widget; app icon",
            quotes = listOf(
                "Hold the home or power button", "Small panel over other apps", "Atlas reads to you",
                "Atlas in Android Auto", "Lock screen",
                "Share from any app", "Highlight words",
            ),
            source = JUMP + listOf("net/ReachWords.kt", PLATES + "ReachAtlasPlate.kt"),
        ),
        Row(
            key = "floating-avatar", title = "Floating Atlas",
            // The live activity panel's settings live in this row too
            // (ActivityPanelPlate.kt), so its names find this row.
            label = "avatar; bubble; chat head; " +
                "Floating face; bubble mode; draw over other apps; overlay; " +
                "small floating icon; icon size; animated icon; " +
                "live activity panel; what Atlas is doing; progress panel; task preview",
            quotes = listOf("Floating Atlas", "Live activity panel", "Icon size", "Animated icon"),
            source = JUMP + listOf(PLATES + "FloatingAvatarPlate.kt", PLATES + "ActivityPanelPlate.kt"),
        ),
        // "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md): the small
        // window that stays on screen while the owner uses other apps - the
        // face and the answer, the conversation, or the Live view. Its own row
        // right under Floating Atlas; the label carries the names a person
        // might type for it, and the quote is the plate's own heading.
        Row(
            key = "pip-mode", title = "Picture-in-picture",
            label = "picture in picture; " +
                "Picture in picture; PIP; the small window; the little window over other apps; " +
                "the face and the answer; the conversation; Live mode",
            quotes = listOf("Picture-in-picture"),
            source = JUMP + listOf(PLATES + "PipPlate.kt"),
        ),
        Row(
            key = "quick-tiles", title = "Quick Settings tiles",
            label = "widget; shortcut tile; " +
                "Android Quick Settings; tile; pull down the shade",
            quotes = listOf("Quick Settings tiles"),
            source = JUMP + listOf(PLATES + "QuickTilesPlate.kt"),
        ),
        Row(
            // "Screen refresh rate" (2026-10-09): the rate the PANEL is asked to
            // run at while Atlas is on screen (ui/screens/ScreenRatePlate.kt,
            // data/ScreenRate.kt). Phone-only - the panel's own modes come from
            // this phone's Display API, so there is no desktop row to copy words
            // from - and NOT the animal's frame rate, which is how often the
            // animal is DRAWN; ScreenRate.kt's own doc says why the two must
            // never be merged.
            key = "screen-rate", title = "Screen refresh rate",
            label = "refresh rate; hz; smooth; " +
                "The panel's refresh rate while Atlas is on screen; follow the phone; " +
                "60, 90 or 120; asks the screen, never changes your phone's own display setting, " +
                "and says when the rate did not take effect",
            quotes = listOf(
                // `ScreenRate.HONEST_NOTE` and `ScreenRate.BATTERY_NOTE`, which the
                // plate shows as they are - so the quotes are looked for in the
                // module that owns them, the way the browser row names
                // net/BrowserEngine.kt. Both are written as two literals there;
                // wordsOf folds them back into one sentence.
                "While Atlas is on screen, Atlas asks the screen for this rate. It cannot change " +
                    "your phone's own display setting - that belongs to the phone, and only the " +
                    "phone's own Settings or a system app can change it. If the screen does not " +
                    "take the rate, this screen will say so.",
                "A higher refresh rate uses more battery. The screen redraws more often, and that " +
                    "is power the phone spends whether or not anything on it is moving.",
            ),
            source = JUMP + listOf("data/ScreenRate.kt", PLATES + "ScreenRatePlate.kt"),
        ),
    ) + listOf(
        Row(
            key = "security", title = "Security",
            label = "password; fingerprint; face unlock; PIN; pattern; Atlas PIN; Atlas pattern; unlock; " +
                "privacy; screenshots; screen capture; swipe; " +
                "Lock and fingerprint settings; App lock; screen lock; approvals; " +
                "offline; no internet; stop using the internet",
            // The names the Security screen prints, in the order it draws them
            // (SecurityScreen.kt: app-lock, live-end, approvals, private,
            // method). "Hide memory lists and chat history" is the switch the
            // owner typed in full on 2026-10-13 and got "Nothing here matches
            // that" - the section's heading and prose never carried it, so the
            // very words on the screen could not find it. The two fingerprints
            // are the sub-headings the switches sit under, which is what he
            // called the place when he described it.
            titles = listOf(
                "App lock",
                "Lock Atlas",
                "Fingerprint for approvals",
                "Fingerprint for private lists",
                "Hide memory lists and chat history",
                "What counts as you",
                "Fingerprint also works",
                "Offline: Atlas uses no internet from this phone",
            ),
            quotes = listOf("Lock and fingerprint settings"),
            // The switches are DRAWN in SecurityScreen.kt, which is the file
            // their `title = "..."` literals live in - the same reason the
            // browser row names net/BrowserEngine.kt for its heading.
            source = SCREEN + listOf(PLATES + "SecurityScreen.kt", "offline/PhoneOffline.kt"),
        ),
        Row(
            key = "backup", title = "Backups",
            label = "Back up Atlas; locked backup file; recovery code; restore",
            quotes = listOf("Backups"),
            source = JUMP + listOf(PLATES + "BackupPlate.kt"),
        ),
        Row(
            key = "phone-backup", title = "Phone settings backup",
            label = "export settings; import settings; " +
                "Back up this phone; save settings to a file; restore settings; password; " +
                "pairing token not included",
            quotes = listOf("Phone settings backup"),
            source = JUMP + listOf(PLATES + "PhoneBackupPlate.kt"),
        ),
        Row(
            key = "free-space", title = "Free up space",
            label = "storage; clear cache; " +
                "temporary files; disk space; clean up; logs; Review and clear",
            quotes = listOf("Free up space"),
            source = JUMP + listOf("net/FreeSpace.kt"),
        ),
        // "The local model" (2026-10-31, the owner's screenshot): the
        // automatic-restart sentence and switch moved here from the top of Home,
        // so "The local model" must be findable by the names the card and the
        // switch print. Its title and quote are net/ModelLane.kt's own words.
        Row(
            key = "model-lane", title = "The local model",
            label = "model; AI brain; " +
                "Local model; model lane; Ollama; automatic restart; restart it automatically; " +
                "start the model again; model not running; the model on your PC",
            titles = listOf("Don't restart it for me", "Restart it automatically again"),
            quotes = listOf(ModelLane.SECTION_ABOUT),
            source = JUMP + listOf("ui/screens/ModelLaneSection.kt", "net/ModelLane.kt"),
        ),
        Row(
            key = "on-device-model", title = "On-device AI model",
            label = "On-device AI model; local model on phone; offline mode; run offline; " +
                "phone model; Home; More; Local AI; import a model; nothing downloaded",
            titles = emptyList(),
            // The plate's own sentence, from `ui/screens/OnDeviceModelPlate.kt`.
            // It said "Not available in this build." until 2026-11-13, while the
            // screen it points at worked (DEF-065).
            quotes = listOf("nothing is downloaded for you"),
            source = JUMP + listOf("ui/screens/OnDeviceModelPlate.kt"),
        ),
        Row(
            key = "car-reader", title = "Car reader",
            label = "Car reader; OBD plug; OBD2; Chevrolet Bolt; car battery; " +
                "car stats; warning codes; Bluetooth",
            titles = emptyList(),
            quotes = listOf("Atlas only reads from the car"),
            source = JUMP + listOf("ui/screens/CarReaderPlate.kt", "car/CarCopy.kt"),
        ),
        Row(
            // The PC's own limit table, on the phone (LimitsPlate.kt; the
            // owner's decision of 2026-10-08).
            key = "limits", title = "Limits and how often Atlas does things",
            label = "how often; to do list; carry over; rollover; maximum; quotas; " +
                "How much Atlas does at once; how long you can undo; " +
                "how long it waits before it reads something of yours; " +
                "changing something here may take effect at once or ask you on the PC first; " +
                "warn me that some sites forbid automated sign-in; " +
                "carry on a dropped file send from your phone; " +
                "carry on a dropped file send from your phone; " +
                "clear old screenshots, keeping the details; only clear pictures older than; " +
                "search the words in my screenshots; " +
                "steadier tool picking; say when a switched-off tool might have helped",
            // The heading and both sentences are `net/Limits.kt`'s own
            // constants - the plate draws them rather than writing its own -
            // so the quotes are looked for there, like the browser heading.
            //
            // The second quote is `LOOSEN_NOTE` as it reads now. It used to say
            // "Turning something up asks you on the PC first", which stopped
            // being true of every row under it: on the voice check's bar it is
            // *lowering* the bar that asks (a lower bar means more clips count
            // as the owner's voice), so the line above the rows had to say only
            // what holds for all of them. The screen changed and this index did
            // not, which is the drift `SettingsSearchTest` exists to catch - it
            // caught it on `main` on 2026-10-10.
            //
            // The same sentence was still in this row's `label`, as the
            // paraphrase "turning something up asks you on the PC" - the old
            // `LOOSEN_NOTE`, one wording behind, and no screen says it any more.
            // Found on 2026-10-13 by the sweep that followed the switch-title
            // defect, and replaced with the line the plate really carries, so
            // the words the box answers to are the words the section prints.
            // (No test holds the rest of `label` this way - see the note above
            // the typo contract in `SettingsSearchTest` for why that check
            // cannot be written honestly.)
            quotes = listOf(
                "How much Atlas does at once, how long you can undo, and how long it waits before it ",
                "Changing something here may take effect at once or ask you on the PC first, and " +
                    "nothing changes until you answer there.",
            ),
            more = SettingsSearchMore.LIMIT_TITLES,
            source = JUMP + listOf("net/Limits.kt"),
        ),
        Row(
            // "All features and abilities" (2026-10-22): the phone directory of
            // the 140 features, in the PC's five labels (FeatureDirectory.kt is
            // GENERATED from contract/feature-controls.json by
            // jarvis-client/tools/gen_feature_directory.py).
            key = "all-features", title = "All features and abilities",
            label = "All features; abilities; what can Atlas do; feature list; " +
                "typed commands; switches; safety rules; where to change a setting; " +
                // The BOOL_SETTINGS names that have no Settings row of their own
                // on the phone: Brain (memory/history), a plate, or the PC. The
                // directory says where each one lives, so typing its name finds
                // that answer instead of "Nothing here matches that" (2026-10-22).
                "background learning; sensitive topics; ask before every search; " +
                "sandbox; media index; searchable recordings; pictures; briefing " +
                "senders; big coder; big model; alarm sounds; reminder sounds; " +
                "briefing notification; handoff notification; quiet hours; voice " +
                "follows the face; better voice; write like me; second card; " +
                // The phone-owned gaps: browser-engine and the notification rows.
                "browser without a window; windowless browser; Obscura; browser " +
                "engine; phone notifications; smartwatch notifications; watch " +
                "notifications; notifications on a watch",
            quotes = listOf(
                "All features and abilities",
                "Every feature Atlas knows about, in the PC's own words.",
            ),
            // The quotes live in the plate; PLATES is the plates' folder and the
            // source list is relative to it, so the folder prefix is not itself
            // an entry.
            source = listOf(PLATES + "FeatureDirectoryPlate.kt"),
        ),
        // The search box itself is a `LazyColumn` item, so SettingsJumpTest
        // sees it as a row; it is a control, not a section, and it is never
        // filtered out (there would be no way back to the box).
        Row(
            key = SettingsJump.SEARCH_KEY, title = SettingsSearchWords.LABEL,
            label = SettingsSearchWords.PLACEHOLDER, quotes = emptyList(),
            source = SCREEN,
        ),
    )

    /** The section keys that can be hidden by a search - everything but the box. */
    val SECTION_KEYS: Set<String> = ROWS.map { it.key }.toSet() - SettingsJump.SEARCH_KEY

    /** The row for a section key, or null for one this app does not draw. */
    fun row(key: String): Row? = ROWS.firstOrNull { it.key == key }

    /** What one section is searched by: its heading, its own words, and the words it prints. */
    fun wordsFor(key: String): String {
        val r = row(key) ?: return ""
        return listOf(r.title, r.label, r.more).plus(r.titles).plus(r.quotes).joinToString(" ")
    }

    // ---- the features that are not in Settings at all (2026-11-02) --------

    /**
     * One feature this phone draws somewhere OTHER than Settings, and where
     * that is.
     *
     * THE OWNER'S BUG, 2026-11-02, in his own words: *"also, when i search
     * presets in the settings in the android app, nothing comes up."* Asked
     * which presets, he answered the FOCUS presets - and on the phone those
     * nine are drawn inside the Brain's Hardware plate
     * (`HardwarePlate.kt`'s `FocusPresetsSection`), not in Settings. There is
     * no honest Settings row for them: they are the PC's own presets, and
     * applying one raises an approval card before any model changes, so the
     * phone can offer the list and the card but has nothing to SET. The box is
     * a filter over Settings' rows ([ROWS]), so their names matched nothing,
     * every card was hidden, and the one place he looked answered "Nothing here
     * matches" with no way on.
     *
     * A row here is NOT a Settings section and never joins [ROWS]: it adds no
     * switch, no value and no request (it changes nothing), it is not filtered,
     * and `SettingsSearchTest`'s "every Settings section can be searched, in
     * screen order" still holds because [ROWS] is untouched. It is the box's
     * third answer - "not here, over there" - and it opens the place through
     * [FindAnything]'s own table ([elsewhereTarget]), the same one the Find box
     * navigates with.
     *
     * @param menuId the [MenuCatalog] row whose title and `names` are the words
     *   this answers to - never a second copy of them. Those aliases are the
     *   names Atlas already answers to by voice and the desktop's palette
     *   matches ("presets", "the preset selector"), generated from
     *   `backend/jarvis_menus.py` into this app's catalogue.
     * @param words what a person would type that the catalogue's title and
     *   names do not carry ("gpu", "past chats"). Added 2026-12-25.
     * @param place where it really is, in the app's own words: the Brain's
     *   "Hardware" heading (`HardwarePlate.kt`), on the screen the nav calls
     *   Brain. [SettingsScreen] prints this sentence as it stands.
     */
    data class Elsewhere(val menuId: String, val place: String, val words: String = "")

    /**
     * The features a Settings search may say "not here" about, in the order
     * they are offered.
     *
     * Each entry is a search that came up empty rather than a sweep: a row here
     * promises that a feature EXISTS and says where it lives, so it is only
     * written when that is measured and can be tested. Every entry is held to
     * the real screens by `SettingsSearchTest` ("a search for presets says
     * where they really are", "every not-in-Settings row is reachable and is
     * the catalogue's own"), and a feature that later gets a real Settings row
     * must lose its entry here rather than be offered twice.
     */
    val ELSEWHERE: List<Elsewhere> = listOf(
        Elsewhere(menuId = "settings.focus-presets", place = "Brain, under Hardware"),
        Elsewhere(menuId = "settings.updates", place = "Platform checks, under This app"),
    ) + SettingsSearchMore.ELSEWHERE

    /** The first line of a "not in Settings" row: "Not in Settings: Focus presets". */
    fun elsewhereLine(e: Elsewhere): String = "Not in Settings: " + elsewhereTitle(e)

    /** The second line: "It is in Brain, under Hardware." */
    fun elsewhereWhere(e: Elsewhere): String = "It is in " + e.place + "."

    /** The action on a "not in Settings" row. The app's own word for opening a place. */
    const val ELSEWHERE_OPEN = "Open"

    /** The catalogue row an [Elsewhere] names, or null if the catalogue lost it. */
    private fun menuOf(e: Elsewhere): MenuCatalog.Menu? =
        MenuCatalog.MENUS.firstOrNull { it.id == e.menuId }

    /** The name a "not in Settings" row carries: the catalogue's own title. */
    fun elsewhereTitle(e: Elsewhere): String = menuOf(e)?.title ?: ""

    /**
     * What one [Elsewhere] is searched by: the catalogue's title and aliases,
     * plus the key of the place it opens.
     *
     * That last word is "hardware", and it is the PLATE's own key
     * (`BrainScreen.kt`'s `item(key = "hardware")`, the plate `HardwarePlate.kt`
     * titles "Hardware") rather than a word invented here: it is the name the
     * owner uses for where the presets are, and the one of his words the
     * catalogue does not already carry. It also keeps the two boxes pointing
     * one way - the Find box answers "hardware" with the Hardware plate
     * (`settings.hardware`), and this row opens that same plate.
     */
    fun elsewhereWords(e: Elsewhere): String {
        val menu = menuOf(e) ?: return ""
        val place = elsewhereTarget(e)?.second ?: ""
        return (listOf(menu.title) + menu.names + listOf(place, e.words)).joinToString(" ")
    }

    /**
     * Where an [Elsewhere] really opens: the screen, and the `item(key = ...)`
     * to bring into view - or null when the app has no place for that menu.
     *
     * [FindAnything]'s own answer, not a second table: that object builds its
     * rows from the catalogue and `MenuPlaces`, and `FindAnythingTest` walks
     * every one of them to a real `item(key = ...)` on the screen it names. So
     * the Settings row and the Find box cannot send the owner to two different
     * places for one feature.
     */
    fun elsewhereTarget(e: Elsewhere): Pair<Screen, String?>? =
        FindAnything.row(e.menuId)?.let { it.screen to it.section }

    /**
     * The [ELSEWHERE] entries [query] asks for, in list order.
     *
     * The same four tiers and the same AND rule as a Settings row ([rankPart]),
     * so "preset" and "focus" answer here exactly as they would there: a
     * heading word ranks above a body word, and every word typed must be
     * found. Nothing is dropped by [namesIt] - every word of an [Elsewhere]
     * names the feature, none of them is prose - and nothing here changes.
     */
    fun elsewhereMatching(query: String): List<Elsewhere> {
        if (normalise(query).isEmpty()) return emptyList()
        return ELSEWHERE.filter { e -> rankPart(elsewhereTitle(e), elsewhereWords(e), query) > 0 }
    }

    /**
     * The keys matching [query], in screen order - and, since 2026-10-28, only
     * the sections that really answer it.
     *
     * A section whose only claim to the query is its own prose ([Row.quotes] -
     * the sentences it prints, which mention other features in passing) is
     * dropped while ANY section names what was typed ([namesIt]): the heading,
     * a control's own name, or one of the index's synonyms. Both halves stay
     * searchable - if nothing names the words, the prose answers alone, which is
     * what keeps "pair with your desktop" finding the two sections that print
     * it. This is a SUBSET of the old answer, so nothing new can appear in the
     * box's results; it only stops a passing mention from crowding out the
     * card that has the button on it.
     *
     * The order is still the screen's own, because the screen draws its cards in
     * that order and the phone has no way to re-cut a `LazyColumn`'s items. So
     * "first" here means "the only answer left", which is the strongest way a
     * fixed-order screen can say it - and the reason the rule is a filter rather
     * than a sort by tier, the way the desktop does it
     * (`jarvis-desktop/src/settings-search.js`, `compareMatches`).
     */
    fun matching(query: String): List<String> {
        if (normalise(query).isEmpty()) return emptyList()
        val all = ROWS.map { it.key }.filter { matches(it, query) }
        val named = all.filter { namesIt(it, query) }
        return if (named.isEmpty()) all else named
    }

    /**
     * Does this section MATCH the query by the words it NAMES - its heading, the
     * names of the controls drawn on it ([Row.titles]), and the index's own
     * synonyms ([Row.label]) - rather than only by the sentences it prints
     * ([Row.quotes])?
     *
     * True means "this section is about the thing typed": Devices has a button
     * called "Pair with your PC", so "pair" names it. A section that merely
     * mentions the word in a sentence ("Pair with your desktop first - these
     * settings live on it.", printed inside Voice and Appearance while no
     * desktop is paired) does not name it, and [matching] will not let that
     * mention answer while something better does.
     *
     * Every word typed must be found on the naming side (AND, the same rule as
     * [rank]): a section that names half the query and merely prints the other
     * half is not a name for it.
     */
    fun namesIt(key: String, query: String): Boolean {
        val r = row(key) ?: return false
        return rankPart(r.title, r.label + " " + r.titles.joinToString(" "), query) > 0
    }

    /**
     * Does this section match, and how strongly? The same four numbers as the
     * desktop's `rank` (`jarvis-desktop/src/settings-search.js`), because the
     * two apps must not describe one search box in two different ways:
     *
     *  - **4 EXACT** - a word typed IS one of the heading's own words
     *    ("voice" finds "Voice");
     *  - **3 PREFIX** - a word typed starts one of the heading's words
     *    ("voic" finds "Voice");
     *  - **2 FUZZY** - a word typed is a near miss of one of the heading's
     *    words ("voise" finds "Voice");
     *  - **1 DETAIL** - a word typed is found in the section's own text at
     *    large, the heading's words included ("search" finds "Web search");
     *  - **0** - no match.
     *
     * A section's rank is the WEAKEST of its words typed (see [tokens]), so
     * one exact word beside one near miss ranks as the near miss, and one word
     * finding nothing makes the whole query find nothing: typing more words
     * narrows, never widens. That is what keeps the heading stronger than the
     * body - a heading word is worth 4, 3 or 2 where the same word in a
     * paragraph is worth 1.
     *
     * Both sides go through [normalise] first, so "wi fi" finds "Wi-Fi" and
     * "cafe" finds "café" on both apps.
     */
    fun rank(key: String, query: String): Int {
        val r = row(key) ?: return 0
        return rankPart(
            r.title,
            r.label + " " + r.more + " " + r.titles.joinToString(" ") + " " + r.quotes.joinToString(" "),
            query,
        )
    }

    /**
     * [rank]'s rule on one part named by its words rather than by a section
     * key: `label` is the heading side, `text` everything else the part says.
     * It is the same shape as the desktop's `rank(label, text, query)`, which
     * is what lets the phone be held to the shared cross-app fixture
     * (`jarvis-desktop/tests/fixtures/settings-search-cases.json`) - a fixture
     * of made-up parts has no settings key to look up.
     */
    fun rankPart(label: String, text: String, query: String): Int {
        val tokens = tokens(query)
        if (tokens.isEmpty()) return 0
        val heading = normalise(label)
        val detail = normalise(text)
        var weakest = EXACT
        for (token in tokens) {
            val tier = tokenTier(token, heading, detail)
            if (tier == 0) return 0
            if (tier < weakest) weakest = tier
        }
        return weakest
    }

    /**
     * Does this section match the query at all? True when [rank] is above
     * zero - the four tiers are [rank]'s job, and [matching] uses it only to
     * keep the section.
     */
    fun matches(key: String, query: String): Boolean = rank(key, query) > 0

    /** The query's words, already folded: the query side of the rule. */
    private fun tokens(query: String): List<String> =
        normalise(query).split(' ').filter { it.isNotEmpty() }

    /** The words of one side of a section, already folded. */
    private fun words(text: String): List<String> =
        normalise(text).split(' ').filter { it.isNotEmpty() }

    /**
     * The best ONE word typed can do against ONE section: a tier, or 0.
     *
     * The heading's own words are tried first and are worth the most. The
     * detail side is the floor, and it is two separate tests, exactly as the
     * desktop's `tokenTier` has them: the word typed is one of the detail's
     * whole words, or it is a near miss of one. It is NOT "the detail text
     * contains these letters", which the box used to do and which is a
     * footgun on short tokens - "voice" appeared inside "conVersation" and
     * showed a card about starting a new conversation. Matching the suffix of
     * an unrelated word is the behaviour "find by the closest recognised
     * wording" replaces, so it is deliberately gone.
     */
    private fun tokenTier(token: String, heading: String, detail: String): Int {
        val names = words(heading)
        if (names.contains(token)) return EXACT
        if (names.any { it.startsWith(token) }) return PREFIX
        if (names.any { fuzzyHit(token, it) }) return FUZZY
        val body = words(detail)
        if (body.contains(token)) return DETAIL
        if (body.any { fuzzyHit(token, it) }) return DETAIL
        return 0
    }

    /**
     * [tokenTier] pointed at one word a caller names, so a test can ask what
     * "cat" does against "chat" without the app having to say "chat" on any
     * of its screens. Both sides are folded first.
     */
    fun wordMatches(queryToken: String, word: String): Boolean =
        tokenTier(normalise(queryToken), normalise(word), "") > 0

    /**
     * The typo step: the last thing tried, and only after equal and prefix
     * have both failed.
     *
     * It allows an edit distance (insert, delete or substitute - plus ONE
     * transposition of two touching letters, counted as one edit, so "voise"
     * for "voice" is a single mistake) of:
     *
     *  - **0 for tokens of 1-3 characters**: one edit in "cat" is "chat",
     *    "cut", "car" or "at", so any tolerance at this length turns a short
     *    word into a different one;
     *  - **at most 1 for 4-7 characters**: long enough that one mistake is
     *    still recognisably the same word;
     *  - **at most 2 for 8 or more**: a long word can carry two and stay
     *    itself, and at this length two edits are a small fraction of it.
     *
     * PLUS THE PREFIX GUARD: the token and the word must agree on their
     * FIRST TWO CHARACTERS. That is what stops "cat" ever reaching "chat"
     * (the distance is 1 as well, but a short token is refused by the table;
     * the guard is what keeps whole families of unrelated words apart) and
     * keeps "backup" from leaping to "pack up" or "security" from matching a
     * word that merely shares its shape further in. Typing the first two
     * letters right is the cheapest evidence a person means this word.
     *
     * A word shorter than the token is never a fuzzy match: with the prefix
     * guard in place its distance is always at least the length gap, which the
     * table above already refuses. The check says so out loud rather than
     * leaning on the arithmetic.
     */
    private fun fuzzyHit(token: String, word: String): Boolean {
        val tank = when {
            token.length >= 8 -> 2
            token.length >= 4 -> 1
            else -> 0
        }
        if (tank == 0) return false
        if (token.length < 2 || word.length < 2) return false
        if (token[0] != word[0] || token[1] != word[1]) return false
        if (word.length < token.length) return false
        return typoDistance(token, word) <= tank
    }

    /**
     * Edit distance where insert, delete and substitute cost 1 and ONE
     * transposition of two touching characters also costs 1 - the true
     * Damerau-Levenshtein distance, not the cheaper "did the pair sit next to
     * each other on the diagonal" form. The difference is real and was caught
     * here: that cheaper form reads "securtiy" -> "security" as two edits
     * (substitute, substitute) and refuses it, because the pair is transposed
     * across the far side of a longer word. A swapped pair is one mistake
     * wherever it sits, so the matrix keeps each letter's last row and looks
     * a transposition up there.
     *
     * Written out rather than pulled in: the file stays pure, adds no
     * dependency, and is short enough to read.
     */
    private fun typoDistance(a: String, b: String): Int {
        val rows = Array(a.length + 2) { IntArray(b.length + 2) }
        val edge = a.length + b.length
        rows[0][0] = edge
        for (i in 0..a.length) {
            rows[i + 1][0] = edge
            rows[i + 1][1] = i
        }
        for (j in 0..b.length) {
            rows[0][j + 1] = edge
            rows[1][j + 1] = j
        }
        // The ROW each letter of `b` was last seen on - a row index, not a
        // column. That is what the swap term needs (`rows[same]`), and it is
        // safe to look up because it is only ever written at the end of a row
        // that has already been filled in. An earlier version stored the
        // COLUMN and blew up on "notifcation" against "notifications":
        // `lastB['s']` still held 14 from the row above while the matrix had
        // only 13 rows.
        val lastRowOf = HashMap<Char, Int>()
        for (i in 1..a.length) {
            // The column where THIS row last matched, for the swap's column.
            var lastMatch = 0
            for (j in 1..b.length) {
                val same = lastRowOf[b[j - 1]] ?: 0
                val other = lastMatch
                var cost = 1
                if (a[i - 1] == b[j - 1]) {
                    cost = 0
                    lastMatch = j
                }
                rows[i + 1][j + 1] = minOf(
                    rows[i][j] + cost, // substitute or keep the letter
                    rows[i + 1][j] + 1, // insert
                    rows[i][j + 1] + 1, // delete
                    // Swap the pair: the letters between the two rows and the
                    // two columns are deleted and inserted, and the swap costs 1.
                    rows[same][other] + (i - same - 1) + 1 + (j - other - 1),
                )
            }
            lastRowOf[a[i - 1]] = i
        }
        return rows[a.length + 1][b.length + 1]
    }

    /**
     * The same folding as the desktop's `normalise`: lower case, accents
     * dropped, every run of punctuation and space collapsed to one space.
     *
     * Kotlin has no Unicode normaliser in the standard library, so an
     * accented letter is folded by hand instead of by `NFD`. The page's own
     * accented words are few, and the ones that exist are named here rather
     * than pulled in as a dependency for four characters.
     */
    fun normalise(text: String): String {
        val folded = buildString(text.length) {
            for (ch in text.lowercase()) append(FOLD[ch] ?: ch)
        }
        return folded
            .map { if (it.isLetterOrDigit()) it else ' ' }
            .joinToString("")
            .split(' ')
            .filter { it.isNotEmpty() }
            .joinToString(" ")
    }

    /** Letters the app actually uses, and their unaccented forms. */
    private val FOLD: Map<Char, Char> = mapOf(
        'á' to 'a', 'à' to 'a', 'â' to 'a', 'ä' to 'a', 'ã' to 'a', 'å' to 'a',
        'é' to 'e', 'è' to 'e', 'ê' to 'e', 'ë' to 'e',
        'í' to 'i', 'ì' to 'i', 'î' to 'i', 'ï' to 'i',
        'ó' to 'o', 'ò' to 'o', 'ô' to 'o', 'ö' to 'o', 'õ' to 'o',
        'ú' to 'u', 'ù' to 'u', 'û' to 'u', 'ü' to 'u',
        'ç' to 'c', 'ñ' to 'n', 'ß' to 's',
        // The curly quotes and dashes the app's own strings use, so a pasted
        // word with a typographic apostrophe still matches.
        '’' to '\'', '‘' to '\'', '“' to ' ', '”' to ' ', '–' to ' ', '—' to ' ',
    )
}

/**
 * The words the search feature says, one copy per app. The desktop's
 * `settings-search.js` exports the same list, and `SettingsSearchTest` reads
 * both files and fails if any of them differs - so the two apps cannot
 * describe the same box in two different ways.
 */
object SettingsSearchWords {
    const val LABEL = "Search settings"
    const val PLACEHOLDER = "Search settings…"
    const val CLEAR = "Clear"
    const val HINT = ""

    /** Nothing matched. `{q}` is replaced with the words typed. */
    const val NONE = "Nothing here matches “{q}”."

    /** The line under it, so a miss never reads as "that setting does not exist". */
    const val NONE_BACK = "Clear the box and everything comes back."

    /** The live count. `{n}` is how many sections are left showing. */
    const val ONE = "1 setting matches."
    const val MANY = "{n} settings match."

    /** [HINT], [NONE] or a count - what the line under the box says. */
    fun line(query: String, shown: Int): String = when {
        query.isBlank() -> HINT
        shown == 0 -> ""
        shown == 1 -> ONE
        else -> MANY.replace("{n}", shown.toString())
    }

    /** The empty state's own words, quoting what was typed. */
    fun none(query: String): String = NONE.replace("{q}", query.trim())
}
