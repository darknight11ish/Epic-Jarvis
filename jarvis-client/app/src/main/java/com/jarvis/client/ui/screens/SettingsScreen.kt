package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import android.os.Build
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.data.PipMode
import com.jarvis.client.data.QuickTiles
import com.jarvis.client.data.TileAction
import com.jarvis.client.ui.Chevron
import com.jarvis.client.ui.MenuPlaces
import com.jarvis.client.ui.SettingsJump
import com.jarvis.client.ui.SettingsSearch
import com.jarvis.client.ui.SettingsSearchWords
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.ScrollToKeyOnce
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.launch

/**
 * "Settings" - the ease-of-use audit's row 16 (`docs/EASE-OF-USE-AUDIT-2026-09-27.md`):
 * voice, security, look and the small settings that used to sit under
 * Brain's own "Settings" group, in one place instead of scattered across
 * Brain and "Platform checks" (the audit calls the latter "Checks and
 * setup" - that rename has not actually landed on this branch; see this
 * task's report).
 *
 * Moved HERE, in full, from Brain's old "Settings" group: "How Atlas
 * talks", web search, "What asks first", "What Atlas can reach", "Sending
 * email", "Folders Atlas may look in" and the smartwatch notification
 * setting. All seven are the exact composables Brain used to render
 * ([MannerSection], [WebSearchSection], [AsksFirstSection], [ReachSection],
 * [EmailSendingSection], [FoldersSection], [WatchNotifySection]) - moved
 * here rather than duplicated, so there is one copy of each, same as before.
 *
 * Kept as SEPARATE screens, only LINKED from here: voice training, the
 * voice check's strictness and custom voices (all three talk to the
 * desktop, so - exactly as on "Platform checks" - the callbacks below are
 * null until a desktop is paired); Security (App lock, screen-lock
 * messaging - this phone's own, so it works whether or not it is paired);
 * and Appearance (theme, the reactor's face, how it looks). Nothing about
 * those screens changed, only the way in.
 *
 * "Platform checks" keeps its own Security card and voice buttons too -
 * nothing that already worked there was removed - and gets one new plate
 * pointing here, so this screen is reachable from both of the places the
 * audit named. Diagnostics (connection status, hardware, the audit chain,
 * capabilities) are deliberately NOT here: the audit's own point is a real
 * Settings screen, not a second Brain.
 */

/**
 * Every row's `item(key = ...)` below, numbered in screen order with every
 * heading counted out (the headings are [SettingsJump.GROUPS]; 0 is the search
 * box and 1 the line under it). Kept as one small map rather than computed, so
 * a reordering of the rows is a visible two-line diff here too, not a silent
 * mismatch. Nothing scrolls by these numbers: "Open <a settings section>"
 * (docs/JARVIS-API.md section 58.1) goes BY KEY, because a hidden menu or a
 * closed heading moves every row below it. OpenPlaceTest and
 * `backend/test_settings_registry.py` read this map as the record of which
 * rows exist, and `SettingsJumpTest` holds it to their real order.
 */
private val SETTINGS_ITEM_INDEX: Map<String, Int> = mapOf(
    "search" to SettingsJump.SEARCH_KEY_INDEX,
    // ── Start and devices ──
    "setup-questionnaire" to 2,
    "welcome-setup" to 2,
    "devices" to 3,
    // ── Talk and voice ──
    "voice" to 4,
    "handsfree" to 5,
    "live" to 6,
    "manner" to 7,
    "prompt-coach" to 8,
    "idle-new" to 9,
    "chat-fullness" to 9,
    "learning" to 10,
    // ── Daily help ──
    "routines" to 11,
    "reading-new" to 12,
    "search-everywhere" to 13,
    "calendar" to 14,
    "watch-notify" to 15,
    "phone-notify" to 16,
    "jarvis-notify" to 17,
    // ── Permissions ──
    "permissions" to 18,
    "asks-first" to 19,
    "reach" to 20,
    "app-control" to 21,
    "web-search" to 22,
    "docker" to 23,
    "browser-engine" to 24,
    "handoff" to 25,
    "handoff-front" to 26,
    "email-sending" to 27,
    "read-texts" to 28,
    "folders" to 29,
    "files" to 30,
    "protection" to 31,
    "screen-look" to 32,
    "sandbox" to 33,
    // ── Look ──
    "appearance-card" to 34,
    "animal-options" to 34,
    "approval-cards" to 35,
    "edit-hud" to 36,
    "menu-visibility" to 37,
    "reach-atlas" to 38,
    "floating-avatar" to 39,
    "pip-mode" to 40,
    "quick-tiles" to 41,
    "screen-rate" to 42,
    // ── Safety and backups ──
    "security" to 43,
    "backup" to 44,
    "phone-backup" to 45,
    "free-space" to 46,
    // ── Model and updates ──
    "model-lane" to 47,
    "on-device-model" to 48,
    "car-reader" to 49,
    "limits" to 50,
    "all-features" to 51,
)

/**
 * The Voice section's line about how loud Atlas speaks. Since 2026-12-15
 * every answer plays on the media volume (Speaker.usage, the owner's
 * choice): no separate assistant or call volume, also while this phone
 * listens over a reply.
 */
internal const val ASSISTANT_VOLUME_LINE =
    "Atlas's spoken answers follow your media volume, the same slider as music. " +
        "With \"Interrupt Atlas while it talks\" on, saying \"stop\" over an answer " +
        "works best with headphones."

@Composable
fun SettingsScreen(
    link: LinkState,
    stale: Boolean,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    /**
     * Room to keep under the last card while the fixed "Needs your OK" line is
     * drawn OVER this screen - Gemini's `F4`, measured on the owner's phone
     * 2026-10-28. Zero when no card is waiting (or on Home, where the line is
     * not drawn), so a quiet screen carries no blank space.
     *
     * The line is an overlay in `MainActivity`, not part of this screen's
     * column, so it takes no room by itself: the list has to keep the room
     * instead, or its last row - at max scroll, Devices' "Unpair & clear the
     * token" - sits underneath it and cannot be pressed. The height comes from
     * `BottomReserve`, which `MainActivity` fills from the line's own measured
     * height rather than a guess, because the line wraps the PC's card title.
     */
    bottomReserve: Dp = 0.dp,
    /**
     * Whether "Hide memory lists and chat history" (or App lock) is on - the
     * same value `MainActivity` hands the Brain and Inbox screens. Only one row
     * here needs it: "File from your PC" (docs/JARVIS-API.md section 172), whose
     * waiting filenames are the owner's own words. While it is true that row
     * asks the PC for nothing and draws a withholding line instead, so a name
     * can never arrive or be shown.
     */
    privateHidden: Boolean = false,
    /**
     * "Train my voice", "Voice check: how strict...", and "Atlas's voice" -
     * null until a desktop is paired, the same rule
     * [com.jarvis.client.MainActivity] already applies for the same three
     * buttons on "Platform checks".
     */
    onTrainVoice: (() -> Unit)? = null,
    onVoiceCheck: (() -> Unit)? = null,
    onVoices: (() -> Unit)? = null,
    /** The same sentence "Platform checks" shows above its own Security card. */
    securitySummary: String,
    onOpenSecurity: () -> Unit,
    /** "Screenshots on this phone" (2026-12-27), drawn with the Security row. */
    onOpenScreenshots: () -> Unit = {},
    /**
     * Null until a desktop is paired - Appearance can push the shared face
     * and colours to it, and (like the app's own pairing gate) is not shown
     * as a destination before there is a desktop to push to.
     */
    onOpenAppearance: (() -> Unit)? = null,
    /** The Face studio (ui/screens/FaceStudioScreen.kt); offered beside Appearance. */
    onOpenFaceStudio: () -> Unit = {},
    /**
     * "Home screen" (2026-11-02): the phone's own Edit HUD - the four sections,
     * the five read-only presets, the owner's own copies and the JSON
     * (ui/screens/EditHudScreen.kt).
     *
     * Saved on this phone only, so - like Floating Atlas and unlike Appearance
     * - it needs no `canAct` gate and nothing is sent to the PC: it is a display
     * preference, the same class as the theme, so it raises no approval card and
     * no pairing token is involved. Null only for previews and tests, where the
     * row is drawn without its button rather than with one that does nothing.
     */
    onOpenEditHud: (() -> Unit)? = null,
    /** "What this phone can do", with no PC (2026-12-27). Null hides the button. */
    onOpenPhoneCan: (() -> Unit)? = null,
    /** "How you like your phone", with no PC. Null hides the button. */
    onOpenHowYouLike: (() -> Unit)? = null,
    /** The phone's own reminders, calendar and lists. Null hides the button. */
    onOpenMyDay: (() -> Unit)? = null,
    /**
     * "Send a document or a photo", on the Folders row (the owner's ask of
     * 2026-11-05; the photo half added 2026-11-13 as a plain file copy;
     * docs/ARCHITECTURE.md section 8; `net/Upload.kt`): launches Android's own
     * document picker, bound to ONE folder from the PC's list - the path the
     * owner tapped. Null only in previews and tests, where the button is drawn
     * without its action rather than with one that does nothing.
     */
    onSendDocument: ((String) -> Unit)? = null,
    /**
     * "Bring in a Notion export", the second door on the same row (the same
     * ask; `net/NotionImport.kt`): launches the `.zip` picker for ONE vault id
     * the PC offered. The owner exports from Notion himself - no login and no
     * token here.
     */
    onPickNotionZip: ((String) -> Unit)? = null,
    /**
     * "Pair with your PC", inside the Devices card - the way back into the
     * pairing screen from Settings (2026-10-28).
     *
     * Never null in the running app: unlike [onTrainVoice] and its neighbours
     * this needs no desktop, because it is the control that decides WHICH
     * desktop, so an unpaired or unreachable phone is exactly who needs it.
     * Null only for previews and tests, where the button is then not drawn
     * rather than drawn doing nothing.
     */
    onPairWithPc: (() -> Unit)? = null,
    /**
     * "Phone settings backup" (2026-11-13, the copy-over wave): this phone's
     * OWN settings, sealed into one password-locked file and restored from
     * one. The row is always drawn, like "File from your PC" and "Protected
     * from Atlas", because there is no catalogue menu id for it: the phone's
     * settings are not a PC switch, and hiding the row that restores them
     * would leave a wiped phone with no way back in.
     *
     * [onSavePhoneBackup] / [onRestorePhoneBackup] are `MainActivity`'s,
     * because the file chooser is Android's own document picker; the plate
     * only collects the password. Null in previews and tests, where the
     * buttons then do nothing rather than pretend.
     *
     * [backupLine] is the one sentence the last save or restore produced -
     * success or a refusal with its reason - and [backupLineIsWarning] says
     * which colour it is drawn in.
     */
    backupLine: String? = null,
    backupLineIsWarning: Boolean = false,
    backupBusy: Boolean = false,
    onSavePhoneBackup: ((CharArray) -> Unit)? = null,
    onRestorePhoneBackup: ((CharArray) -> Unit)? = null,
    /** "Floating Atlas" - saved on this phone only, so it needs no `canAct` gate. */
    floatingAvatar: FloatingAvatarMode = FloatingAvatarMode.OFF,
    onFloatingAvatarChange: (FloatingAvatarMode) -> Unit = {},
    /**
     * "Picture-in-picture" (2026-10-30, `docs/PIP-DESIGN.md`): the small window
     * that stays on screen while the owner uses other apps. Saved on this phone
     * only, like Floating Atlas - no `canAct` gate, nothing sent to the PC.
     * Its own row right under Floating Atlas (§2.1, §9.3), and the two are
     * independent: both may be on (§2.2).
     */
    pipMode: PipMode = PipMode.DEFAULT,
    onPipModeChange: (PipMode) -> Unit = {},
    overlayGranted: Boolean = false,
    onRequestOverlay: () -> Unit = {},
    /** "Quick Settings tiles" - saved on this phone only, like Floating Atlas. */
    quickTiles: List<TileAction?> = List(QuickTiles.SLOTS) { null },
    onQuickTileChange: (slot: Int, action: TileAction?) -> Unit = { _, _ -> },
    /** "Reach Atlas from anywhere": Android's assistant question and screen, and what the last try said. */
    onRequestAssistantRole: () -> Unit = {},
    onOpenAssistantSettings: () -> Unit = {},
    assistantRoleNote: String? = null,
    /**
     * "A new conversation starts after ..." (the audit of 2026-10-08): how long
     * a conversation can sit idle before the next question starts a new one -
     * one of [com.jarvis.client.net.ChatHistory.IDLE_NEW_CHOICES]'s five ids.
     * Saved on this phone only, like Floating Atlas, so it needs no `canAct`
     * gate and nothing is sent anywhere. The default - and what a missing,
     * empty, unknown or unreadable stored value reads as - is
     * `ChatHistory.IDLE_NEW_DEFAULT` (30 minutes), never "never".
     */
    idleNewChoice: String = com.jarvis.client.net.ChatHistory.IDLE_NEW_DEFAULT,
    onIdleNewChoiceChange: (String) -> Unit = {},
    /**
     * "Screen refresh rate" (2026-10-09) - saved on this phone only, like the
     * two above, so it needs no `canAct` gate either.
     *
     * [screenRate] is the owner's pick or null for "follow the phone";
     * [screenRates] are the distinct rates this phone's own panel reports,
     * ascending ([com.jarvis.client.data.ScreenRate.rates]); [screenPanelHz] is
     * what the panel is running at right now; [screenRateNote] is the readback
     * sentence, including - when the system refused the rate - that it did not
     * take effect; [screenRateChecked] is true once that sentence is a real
     * observation rather than a promise.
     *
     * **Not the same as the face editor's Frame rate** (which is [faceTuning]'s
     * `frameRate`, on the Appearance screen): that one is how often the animal
     * is drawn, this one is what the panel runs at.
     * [com.jarvis.client.data.ScreenRate]'s doc says why the two must never be
     * merged.
     */
    screenRate: Float? = null,
    screenRates: List<Float> = emptyList(),
    screenPanelHz: Float = 0f,
    screenRateNote: String = "",
    screenRateChecked: Boolean = false,
    onScreenRateChange: (Float?) -> Unit = {},
    /** Re-reads what the panel settled on - nothing tells the app when the phone's own settings change it. */
    onScreenRateRecheck: () -> Unit = {},
    /**
     * "Reading phone notifications" (docs/JARVIS-API.md §61): whether
     * Android's own "Notification access" is currently granted
     * (`NotificationManagerCompat.getEnabledListenerPackages`, re-read on
     * resume - the same `tick` pattern [overlayGranted] already uses), and
     * the button that opens that OS screen.
     */
    notificationAccessGranted: Boolean = false,
    onOpenNotificationAccess: () -> Unit = {},
    /**
     * "Notifications from Atlas" (the owner's decision of 2026-10-09, after
     * docs/SETTINGS-COVERAGE-AUDIT-2026-10-09.md's GAP 1): opens Android's own
     * per-app notification screen - under Atlas's own entry - where this
     * phone's real per-kind switches live (Android's own channels: alarm,
     * schedule, approval, handoff). Nothing here reaches the desktop, so it
     * needs no pairing and no `canAct` gate.
     */
    onOpenNotificationSettings: () -> Unit = {},
    /**
     * "Open <a settings section>" by voice or chat
     * (`jarvis_settings_registry.py`, docs/JARVIS-API.md section 58.1): the
     * section id `MainActivity` read off `ChatSession.openSettings`, or
     * null. A new (distinct) value scrolls to that item once. Since the
     * phone walk-through of 2026-09-27 only ids with a row here arrive -
     * [com.jarvis.client.ui.OpenPlace] sends the rest to Help, Checks,
     * Brain or "Atlas's voice", or says the place is only on the PC - but
     * an unknown id (one newer than this app) is still a harmless no-op
     * here. Voice, Security and Appearance (above) are real
     * `item(key = ...)` rows too, listed in [SETTINGS_ITEM_INDEX] like every
     * other row, so an id naming one of them scrolls to it like any other
     * section - it does not fall into that no-op case.
     */
    initialSection: String? = null,
    /**
     * Called once, right after [initialSection] has been acted on (scrolled
     * to, or found to have no row here) - never again for that same value.
     * `MainActivity` uses this to clear its own copy of the target, bug
     * audit 2026-09-27 finding #4: without it, a manual reopen of Settings
     * later scrolled to the same place again, because `initialSection`
     * itself never changed.
     */
    onSectionConsumed: () -> Unit = {},
    /**
     * The "hey Atlas" switches (turn it on or off, Listen on this phone,
     * interrupting, "One moment", the "I heard you" sound), drawn under Voice.
     * They moved here from Platform checks (settings audit 2026-09-30) and need
     * a desktop, so this is null until one is paired.
     */
    voiceSwitches: (@Composable () -> Unit)? = null,
    /**
     * Opens the Security screen at its "Looking at your screen" switch, from
     * Picture mode (which also needs it). Null hides the button.
     */
    onOpenLookSwitch: (() -> Unit)? = null,
    /**
     * Opens a feature the search box found OUTSIDE Settings - the focus
     * presets, which the phone draws inside the Brain's Hardware plate
     * (`SettingsSearch.ELSEWHERE`, the owner's bug of 2026-11-02: he typed
     * "presets" into this box and nothing came up). The row says where the
     * feature is and calls this with the entry; `MainActivity` turns it into
     * the same one-time section scroll the Find box uses.
     *
     * Null means "do not offer the row" rather than "offer one that goes
     * nowhere" - the same rule the other optional actions on this screen
     * follow. Navigation only: nothing here changes a setting.
     */
    onOpenElsewhere: ((SettingsSearch.Elsewhere) -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    // The same gate every other write on this screen already uses
    // (Manner/WebSearch/AsksFirst/WatchNotify all take it) - rule 4.
    val canAct = link == LinkState.CONNECTED && !stale
    val listState = rememberLazyListState()
    // Which menus this phone has hidden or folded ("Show or hide menus"). A link that opened a
    // hidden one shows it for THIS visit only; leaving the screen ends the visit.
    val menus by JarvisRuntime.menus.view.collectAsState()
    DisposableEffect(Unit) { onDispose { JarvisRuntime.menus.endVisit() } }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).navigationBarsPadding()) {
        TopBar("Settings", onBack)

        // Scrolls BY KEY, not by position: a hidden menu (docs/JARVIS-API.md section 109) moves
        // every item below it, so SETTINGS_ITEM_INDEX above is only a record of the
        // rows that exist (OpenPlaceTest and backend/test_settings_registry.py read it).
        val target = initialSection?.let { MenuPlaces.SETTINGS_ALIAS[it] ?: it }
        // A row is known if it is under a heading, with or without a menu of its
        // own: Find anything opens the menu-less ones too ("Hands-free").
        val known = target != null && SettingsJump.groupOf(target) != null
        // Which heading is open: one at a time, all closed to begin with, as on
        // the Brain screen. A link to a row opens the heading that holds it.
        var openGroup by rememberSaveable {
            mutableStateOf(target?.let { SettingsJump.groupOf(it)?.id })
        }
        // Whether the rows behind "More settings" are showing, for this visit.
        var moreOpen by rememberSaveable { mutableStateOf(target in SettingsJump.ADVANCED) }
        fun openFor(key: String) {
            SettingsJump.groupOf(key)?.let { openGroup = it.id }
            if (key in SettingsJump.ADVANCED) moreOpen = true
        }
        ScrollToKeyOnce(
            listState,
            if (known) target else null,
            onOpen = ::openFor,
            onDone = onSectionConsumed,
        )
        LaunchedEffect(initialSection, known) {
            // An id newer than this app has no row here: nothing to scroll to, but it is done.
            if (initialSection != null && !known) onSectionConsumed()
        }
        // "3 hidden - Show" opens the heading with the list and scrolls to it.
        var jumpTo by remember { mutableStateOf<String?>(null) }
        // Bumped on every tap and handed to ScrollToKeyOnce as `tick`: returning
        // to the SAME row after scrolling away is a new value for the effect, so
        // the second tap scrolls instead of doing nothing. 0 while idle, so
        // nothing runs on opening the screen.
        var jumpTick by remember { mutableIntStateOf(0) }
        ScrollToKeyOnce(listState, jumpTo, tick = jumpTick, onOpen = ::openFor) { jumpTo = null }

        // ── Search (2026-10-09) ─────────────────────────────────────────────
        // The owner's request: "a lot more visually simple, with a search bar
        // in settings. I still want everything adjustable, just easier to find
        // and more efficient." See docs/SETTINGS-UX-DESIGN.md and
        // [com.jarvis.client.ui.SettingsSearch].
        //
        // IT IS A VIEW, NOT A CHANGE. Typing hides the sections that do not
        // match and shows them all again the moment the box is emptied; every
        // switch, key and value on the screen is exactly where it was. It
        // writes nothing, calls nothing and raises no approval card.
        var query by remember { mutableStateOf("") }
        val searching = SettingsSearch.normalise(query).isNotEmpty()
        // Worked out once per query, not once per section. The words are a
        // constant table in SettingsSearch, so this is twenty string checks -
        // a keystroke, not a frame.
        val matching: Set<String> = SettingsSearch.matching(query).toSet()
        val shownCount = SettingsSearch.SECTION_KEYS.count { it in matching }
        // ...and the features that are not in Settings at all (2026-11-02):
        // "presets" hides every card, and without this the screen answered
        // "Nothing here matches" and stopped. Worked out from the same folded
        // query, once per keystroke, and it changes nothing.
        val elsewhere = SettingsSearch.elsewhereMatching(query)
        // Which sections this screen draws. Read as a lambda so the sections
        // that do not match are simply not composed, and so a section added
        // later is filtered without a second list to keep in step.
        // With the box empty, a row is drawn only while its heading is open; while
        // searching, every match is drawn and the headings are not.
        val drawn: (String) -> Boolean = { key ->
            if (searching) {
                key in matching || key == SettingsJump.SEARCH_KEY
            } else {
                SettingsJump.groupOf(key)?.id == openGroup &&
                    (moreOpen || key !in SettingsJump.ADVANCED)
            }
        }

        // How many of a heading's rows this phone shows: a hidden menu is not one.
        fun rowsShown(group: SettingsJump.Group): Int =
            group.rows.count { row -> MenuPlaces.SETTINGS[row]?.let { menus.shows(it) } ?: true }

        val scope = rememberCoroutineScope()
        fun toggle(group: SettingsJump.Group) {
            val before = SettingsJump.GROUPS.indexOfFirst { it.id == openGroup }
            val tapped = SettingsJump.GROUPS.indexOf(group)
            openGroup = if (openGroup == group.id) null else group.id
            // Closing a longer section ABOVE the one tapped would slide the tapped
            // heading off the screen, so bring it to the top. It sits after the
            // search box, the line under it and the (closed) headings before it.
            if (openGroup != null && before in 0 until tapped) {
                val position = 2 + SettingsJump.GROUPS.take(tapped).count { rowsShown(it) > 0 }
                scope.launch {
                    withFrameNanos { }
                    listState.scrollToItem(position)
                }
            }
        }

        // One heading, drawn while the search box is empty and something is under it.
        fun LazyListScope.settingsHeading(group: SettingsJump.Group) {
            if (searching) return
            val inside = rowsShown(group)
            if (inside == 0) return
            item(key = group.headingKey) {
                SettingsGroupHeading(
                    group,
                    open = openGroup == group.id,
                    inside = inside,
                    onToggle = { toggle(group) },
                    moreOpen = moreOpen,
                    onMore = { moreOpen = !moreOpen },
                )
            }
        }

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            state = listState,
            // 16 dp is this list's own margin; [bottomReserve] is the fixed
            // "Needs your OK" line's real height plus its gap, so the last
            // card can be scrolled clear of it (2026-10-28). Without it the
            // line covered the bottom of the Devices card - "Unpair & clear
            // the token" - by its own height minus 4 dp at max scroll.
            contentPadding = PaddingValues(
                start = 16.dp,
                top = 16.dp,
                end = 16.dp,
                bottom = 16.dp + bottomReserve,
            ),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            // The box is the FIRST row: the first thing TalkBack and Tab reach,
            // and it stays on screen while a search is on - without it there
            // would be no way to clear the box.
            item(key = SettingsJump.SEARCH_KEY) {
                SettingsSearchField(
                    query = query,
                    onQueryChange = { typed -> query = typed },
                    shown = shownCount,
                    elsewhere = elsewhere,
                    onOpenElsewhere = onOpenElsewhere,
                )
            }

            // The line under the box belongs to the browsing view, not to a search.
            if (!searching) item(key = SettingsJump.LIST_KEY) {
                Column {
                    EditBlock(
                        menus,
                        onThisScreen = { id -> MenuPlaces.SETTINGS.containsValue(id) },
                        onJump = { id ->
                            val key = MenuPlaces.SETTINGS.entries.firstOrNull { it.value == id }?.key
                            if (key != null) {
                                openFor(key)
                                jumpTo = key
                                jumpTick += 1
                            }
                        },
                    )
                    Gap(8)
                    if (menus.hiddenCount > 0) {
                        HiddenMenusLine(menus.hiddenCount) {
                            openFor("menu-visibility")
                            jumpTo = "menu-visibility"
                            jumpTick += 1
                        }
                        Gap(8)
                    }
                    Text(
                        SettingsJump.BRAIN_NOTE,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                }
            }

            settingsHeading(SettingsJump.START)

            // "Personalize Atlas" (S2, 2026-10-20, renamed 2026-11-03;
            // JARVIS-API section 147): the PC's twenty-five questions in seven
            // sections, its read-only plan and one progress line, drawn by
            // SetupQuestionnairePlate.kt. It is NOT a hideable menu: no menu id
            // exists for it (registering one is a backend change), and the
            // desktop card has no menu id either - so, like "What asks first"
            // and "App control", the row is always drawn. It applies nothing
            // and records no progress: the changes and the card's own state are
            // the PC's (docs/ARCHITECTURE.md section 8).
            if (drawn("setup-questionnaire")) item(key = "setup-questionnaire") {
                // The welcome setup (2026-12-26; JARVIS-API section 275): the scan,
                // presets as jobs, downloads and tests, drawn in the same row so
                // no new menu id is needed (WelcomeSetupPlate.kt).
                Column {
                    // Start here: the PC's models first, then how Atlas behaves.
                    WelcomeSetupSection()
                    SetupQuestionnaireSection()
                }
            }

            // Every device with its own key (docs/PAIRING-DESIGN.md section 7.2),
            // shown only when the PC reports pairing (section 5.5).
            //
            // "Pair with your PC" lives in this card (2026-10-28). The owner
            // reported a phone that would not pair and a Settings screen with
            // nothing to reconnect to the PC with - correctly: this card held
            // only "Unpair & clear the token", which takes the pairing AWAY.
            // The pairing screen is drawn only while `!paired || repairing`,
            // so a phone still holding a token (after the PC's key was
            // rotated, or the address moved) never saw it again. The card now
            // offers the way back, in BOTH branches, because the branch that
            // used to say "does not have a device list yet" is also the branch
            // a phone with no reachable PC lands in.
            if (menus.shows("settings.devices")) if (drawn("devices")) if (menus.shows("settings.devices")) item(key = "devices") {
                MenuFrame(menus, "settings.devices") {
                    val version by com.jarvis.client.JarvisRuntime.version.collectAsState()
                    if (version?.can("pairing") == true) {
                        DevicesSection(onPair = onPairWithPc)
                        ClipboardSection()
                    } else {
                        Section("Devices") {
                            Plate {
                                // Two different reasons for no list, and they
                                // used to read as one: not reached at all, or
                                // reached a PC too old to serve it. Devices
                                // .notShown picks; the pair button is drawn
                                // either way.
                                Text(
                                    com.jarvis.client.net.Devices.notShown(version != null),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textLo,
                                )
                                onPairWithPc?.let { pair ->
                                    Gap(10)
                                    Primary(
                                        text = com.jarvis.client.net.Devices.PAIR_BUTTON,
                                        modifier = Modifier.fillMaxWidth(),
                                        onClick = pair,
                                    )
                                    Gap(4)
                                    Text(
                                        com.jarvis.client.net.Devices.PAIR_HELP,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = chrome.textMid,
                                    )
                                }
                            }
                        }
                    }
                }
                com.jarvis.client.watch.AppleWatchEntry() // APPLE-WATCH-BRIDGE
            }

            settingsHeading(SettingsJump.TALK)

            if (menus.shows("settings.voice")) if (drawn("voice")) if (menus.shows("settings.voice")) item(key = "voice") {
                MenuFrame(menus, "settings.voice") {
                    Section("Voice") {
                        Plate {
                            Text(
                                "Whether Atlas knows your voice, how strict that check is, and " +
                                    "the voice Atlas answers in.",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                            val voiceCheck = onVoiceCheck?.takeIf { menus.shows("entry.voice-check") }
                            // "Atlas's voice" (the parity audit of 2026-10-10):
                            // ONE id for ONE feature. This row used to be
                            // `entry.voices` while the desktop's card for the
                            // same feature was `settings.voices` - two ids for
                            // one feature, against backend/jarvis_menus.py's own
                            // rule. The duplicate id is gone; this row now hides
                            // under the one id both apps use.
                            val voices = onVoices?.takeIf { menus.shows("settings.voices") }
                            val any = onTrainVoice != null || voiceCheck != null || voices != null
                            if (any) Gap(10)
                            onTrainVoice?.let {
                                Secondary("Train my voice", modifier = Modifier.fillMaxWidth(), onClick = it)
                                Gap(8)
                            }
                            voiceCheck?.let {
                                Secondary(
                                    "Voice check: how strict, private answers",
                                    modifier = Modifier.fillMaxWidth(),
                                    onClick = it,
                                )
                                Gap(8)
                            }
                            voices?.let {
                                Secondary("Atlas's voice", modifier = Modifier.fillMaxWidth(), onClick = it)
                            }
                            // Not "paired": a row the owner hid is not the same as no desktop.
                            if (onTrainVoice == null && onVoiceCheck == null && onVoices == null) {
                                Gap(6)
                                Text(
                                    "Pair with your desktop first - these settings live on it.",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textLo,
                                )
                            }
                            Gap(8)
                            // Android 17 (docs/JARVIS-API.md section 81.3): Atlas
                            // already plays its answers as assistant sound
                            // (audio/Speaker.kt, USAGE_ASSISTANT), which Android 17
                            // gives its own volume slider. Nothing to switch on.
                            //
                            // ONLY ON ANDROID 17 (the audit of 2026-11-15): the
                            // phone that was audited is Android 15, where that
                            // slider does not exist - so the paragraph described
                            // something the owner could not find. A caveat whose
                            // condition is false on this phone is not drawn on
                            // this phone. 37 is Android 17 and has no
                            // `VERSION_CODES` constant in this compileSdk (36).
                            if (Build.VERSION.SDK_INT >= 37) {
                                Text(
                                    ASSISTANT_VOLUME_LINE,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textLo,
                                )
                            }
                        }
                        // "Hey Atlas" and how this phone listens: moved here from
                        // Platform checks, next to the other voice settings.
                        voiceSwitches?.let {
                            Gap(12)
                            it()
                        }
                    }
                }
            }

            // "Hands-free" (the owner's request, 2026-11-04): ON reads every
            // approval card out on this phone, opens the PC's own answer
            // window for one (up to a minute), and writes a text message to a
            // contact he names. It is always drawn, like "App control" and "What
            // asks first", because this phone's row has no menu id in the PC's
            // own catalogue yet.
            if (drawn("handsfree")) item(key = "handsfree") {
                HandsfreeSection(canAct = canAct)
            }

            // "Atlas Live" (2026-12-14, the owner's answer "2b": Atlas Live gets
            // its own section in Settings). It is the Limits card drawn for the
            // PC's `live_*` rows only (LimitsPlate.kt, `liveOnly`), so it reads
            // and writes exactly what that card did; the Limits card now leaves
            // those rows out and says where they went. Not a hideable menu: no
            // catalogue menu id exists for it, and the Live screen's "Live
            // settings" button opens it, so it is always drawn, like Limits.
            if (drawn("live")) item(key = "live") {
                Column {
                    LimitsSection(canAct = canAct, liveOnly = true)
                    // "How Live looks" (2026-12-14, the owner's "2A"): full
                    // screen or classic. Kept on this phone (LiveLookStore).
                    Gap(12)
                    LiveLookSetting()
                    // Atlas Live and the cloud (2026-12-19, the owner's picks):
                    // where Live thinks, who hears and answers, how a cloud
                    // question is approved, and when Atlas may speak up.
                    Gap(12)
                    LiveCloudSection(canAct = canAct)
                }
            }

            // Moved whole from Brain's old "Settings" group - see this file's
            // own doc comment.
            if (menus.shows("settings.manner")) if (drawn("manner")) if (menus.shows("settings.manner")) item(key = "manner") {
                MenuFrame(menus, "settings.manner") {
                    MannerSection(canAct = canAct)
                    // "How sure Atlas is" (2026-12-23): the desktop keeps it
                    // on the same card.
                    ConfidencePlate(canAct = canAct)
                    // "Anti-Slop filter" (2026-10-28, jarvis_antislop.py;
                    // JARVIS-API section 159): the master switch and the
                    // During/After mode, under this same card - the desktop's
                    // Settings -> How Atlas talks -> Anti-Slop filter, in the
                    // same words. It sits HERE rather than as its own row
                    // because the desktop keeps it inside the same card, and
                    // the two apps' settings are meant to read alike.
                    AntislopPlate(canAct = canAct)
                    Gap(16)
                    // "Teaching" (2026-12-11, jarvis_tutor_prefs.py): the desktop keeps
                    // it in this same card, so the phone does too - no row of its own.
                    TeachingSection(canAct = canAct)
                    Gap(16)
                    // "Answer buttons" (2026-12-15, jarvis_answer_buttons.py): beside
                    // Teaching, as on the desktop.
                    AnswerButtonsSection(canAct = canAct)
                    Gap(16)
                    // "Coaching" (2026-12-12, jarvis_coaching.py): the push dial and
                    // the pause. The desktop gives it a card of its own; here it
                    // sits in this card so the screen keeps its six headings, and
                    // "open coaching settings" lands here (OpenPlace.kt).
                    CoachingSection(canAct = canAct)
                    Gap(16)
                    ThinkingSection(canAct = canAct)
                    // When Atlas speaks up by itself, no card (OffersPlate.kt).
                    OffersPlate()
                }
            }

            // "Prompt coach" (docs/PROMPT-COACH-DESIGN.md, docs/JARVIS-API.md section 119):
            // the master switch for the "Coach this" button, off by default,
            // decided on the PC and shown in the PC's own words here.
            if (menus.shows("settings.prompt-coach")) if (drawn("prompt-coach")) if (menus.shows("settings.prompt-coach")) item(key = "prompt-coach") { MenuFrame(menus, "settings.prompt-coach") { PromptCoachSection(canAct = canAct) } }

            // "A new conversation starts after ..." (the audit of 2026-10-08):
            // the one timing the owner could not change anywhere. A CLIENT-SIDE
            // choice, saved on this phone only - the PC serves no route for it
            // and the desktop keeps its own choice of the same five - so it is
            // drawn behind menus.shows(...) with a MenuFrame of its own, like
            // every other row (MenuVisibilityTest), and needs no canAct gate.
            //
            // `drawn` sits OUTSIDE `menus.shows` on this row:
            // HistoryContractTest pins this exact `if (menus.shows(...))
            // item(key = ...)` line, and the search must hide the row all the
            // same (2026-10-09).
            if (drawn("idle-new")) if (menus.shows("settings.idle-new")) item(key = "idle-new") {
                MenuFrame(menus, "settings.idle-new") {
                    IdleNewSection(choice = idleNewChoice, onChange = onIdleNewChoiceChange)
                    // "Show how full the chat is" (2026-12-13,
                    // ChatFullnessPlate.kt): the PC's switch for the line
                    // under the chat, in the same row as the desktop's card.
                    ChatFullnessSection(canAct = canAct)
                }
            }

            // "Learning" (2026-10-28, the settings audit's G1): the two
            // learning switches, which had no Settings row on either app before
            // this. The same switches the Brain's Memory tab draws, through the
            // same runtime calls (LearningSettingsPlate.kt): ON raises one
            // approval card on the PC and OFF is instant. Behind its own
            // `menus.shows(...)` and MenuFrame like every hideable row
            // (MenuVisibilityTest).
            if (drawn("learning")) if (menus.shows("settings.learning")) item(key = "learning") {
                MenuFrame(menus, "settings.learning") {
                    LearningSection(canAct = canAct)
                    // "Smart memory" (2026-12-13, jarvis_smart_memory.py): the
                    // five switches, under the same card as on the desktop.
                    SmartMemoryPlate(canAct = canAct)
                    // "Atlas reviews itself" (2026-12-21): suggestions only.
                    SelfReviewPlate(canAct = canAct)
                }
            }

            settingsHeading(SettingsJump.DAILY)

            // "Routines" (2026-12-13, jarvis_routines.py): the routines the
            // owner saved by chat or Atlas Live, each with a Delete, and the
            // "Run routines by name" switch (RoutinesPlate.kt). At once, no
            // card; held only by the link. Behind its own `menus.shows(...)`
            // and MenuFrame like every hideable row (MenuVisibilityTest).
            if (drawn("routines")) if (menus.shows("settings.routines")) item(key = "routines") {
                MenuFrame(menus, "settings.routines") { RoutinesSection(canAct = canAct) }
            }

            // "Reading new things" (2026-12-26, jarvis_reading_log.py): what
            // Atlas reads in the background on the PC, when, and what happens
            // then (ReadingNewPlate.kt). No card; held only by the link.
            if (drawn("reading-new")) if (menus.shows("settings.reading-new")) item(key = "reading-new") {
                MenuFrame(menus, "settings.reading-new") { ReadingNewSection(canAct = canAct) }
            }

            // "Search everywhere" (2026-12-13, jarvis_search_everywhere.py):
            // which of the owner's own places one "search everywhere for ..."
            // looks in, one switch per place the PC sent
            // (SearchEverywherePlate.kt). At once both ways, no card; held only
            // by the link. Behind its own `menus.shows(...)` and MenuFrame like
            // every hideable row (MenuVisibilityTest).
            if (drawn("search-everywhere")) if (menus.shows("settings.search-everywhere")) item(key = "search-everywhere") {
                MenuFrame(menus, "settings.search-everywhere") { SearchEverywhereSection(canAct = canAct) }
            }

            // "Atlas Calendar" (2026-10-29): the one switch that turns the
            // feature on or off for BOTH apps and the home-screen widget. On by
            // default, because the owner asked for a calendar built into
            // Atlas; OFF hides rather than deletes (CalendarSettingsPlate.kt).
            // It is NOT a hideable menu - no menu id exists for it and none is
            // invented here - so, like "What asks first" and "App control", the
            // row is always drawn.
            if (drawn("calendar")) item(key = "calendar") { CalendarSettingsSection(canAct = canAct) }

            if (menus.shows("settings.watch-notify")) if (drawn("watch-notify")) if (menus.shows("settings.watch-notify")) item(key = "watch-notify") { MenuFrame(menus, "settings.watch-notify") { WatchNotifySection(canAct = canAct) } }

            if (menus.shows("settings.phone-notify")) if (drawn("phone-notify")) if (menus.shows("settings.phone-notify")) item(key = "phone-notify") {
                MenuFrame(menus, "settings.phone-notify") {
                    PhoneNotificationsSection(
                        canAct = canAct,
                        notificationAccessGranted = notificationAccessGranted,
                        onOpenNotificationAccess = onOpenNotificationAccess,
                    )
                }
            }

            // "Notifications from Atlas" (the owner's decision of 2026-10-09,
            // after docs/SETTINGS-COVERAGE-AUDIT-2026-10-09.md's GAP 1): the PC's
            // Notifications card owns which kinds Atlas sends and when it stays
            // quiet; on the phone those same kinds are Android's own per-app
            // switches, so this row points at Android's screen instead of
            // building a second copy that would then have to agree with it.
            // Deliberately not a menu and not hideable - it is a way in, like
            // the "Open Android's notification access" button in the row above -
            // which is why "jarvis-notify" is one of MenuVisibilityTest's
            // deliberately-not-menus keys.
            //
            // Filtered by the search box like every other row (`drawn` above):
            // being listed in SettingsSearch.ROWS is not the same thing as
            // being hidden by a search, and this row had the index entry
            // without the guard (found during the rebase, 2026-10-09).
            if (drawn("jarvis-notify")) item(key = "jarvis-notify") {
                NotificationsFromJarvisSection(onOpen = onOpenNotificationSettings)
                // The PC's own Notifications card, right under the paragraph
                // that ends "Which kinds your PC sends at all is the PC's own
                // Notifications card." (2026-10-10, the parity audit's GAP 1-6):
                // seven rows, read and written through the same limits route the
                // desktop's card now uses, in the PC's own words - every one of
                // which says "(on your PC)" so the two halves of this row can
                // never be mistaken for each other.
                //
                // Inside THIS item rather than a new row of its own, because the
                // value rows themselves already exist in the limits table (and
                // in "Limits and how often Atlas does things"): this card is
                // where they belong on the phone, and giving it a new item key
                // would move every index below it for no gain.
                PcNotifySection(canAct = canAct)
                // Quote notifications (2026-12-12): part of "how Atlas
                // notifies you", so it sits here rather than under a new key.
                QuotesSection(canAct = canAct)
            }

            settingsHeading(SettingsJump.ALLOWED)

            // "Allow, ask or block" (2026-12-19) is drawn first, in the same row: it reads the same
            // answer as "What asks first" and is found by the same search words.
            if (drawn("permissions")) item(key = "permissions") { PermissionsSection(canAct = canAct) }
            if (drawn("asks-first")) item(key = "asks-first") { Column { ActionRulesSection(canAct = canAct); AsksFirstSection(canAct = canAct) } }

            if (menus.shows("settings.reach")) if (drawn("reach")) if (menus.shows("settings.reach")) item(key = "reach") { MenuFrame(menus, "settings.reach") { ReachSection() } }

// "App control" (the owner's decision of 2026-10-19: the accessibility
// service as an OPTION in this app, with an EMPTY allow-list he fills in by
// hand). No menu id: registering one is a backend change, and this screen is
// the phone's half of a feature whose PC half is its own patch, so the row is
// always drawn. It never decides anything - every step still needs ONE card on
// the PC. Its own line carries `drawn("app-control")`, the same search guard
// every other section has (SettingsSearchTest holds that).
            if (drawn("app-control")) item(key = "app-control") {
                // A lazy item stacks its children itself.
                AppControlSection(stale = stale)
                DefaultAppsSection()
                CloseAppsSection(stale = stale)
            }

            if (menus.shows("settings.web-search")) if (drawn("web-search")) if (menus.shows("settings.web-search")) item(key = "web-search") { MenuFrame(menus, "settings.web-search") { WebSearchSection(canAct = canAct) } }

            // Docker (jarvis_docker.py): the containers Atlas itself uses on the
            // PC, start and stop, and "Start web search by itself". The words
            // come from the PC.
            if (drawn("docker")) if (menus.shows("settings.docker")) item(key = "docker") { MenuFrame(menus, "settings.docker") { DockerSection(canAct = canAct) } }

            // The headless browser, Obscura (the owner's decision of 2026-09-29):
            // Atlas may choose a browser with no window for plain reading.
            if (menus.shows("settings.browser-engine")) if (drawn("browser-engine")) if (menus.shows("settings.browser-engine")) item(key = "browser-engine") { MenuFrame(menus, "settings.browser-engine") { BrowserEngineSection(canAct = canAct) } }

            // How long the captcha hand-off stays on offer (the owner's own
            // decision of 2026-10-08: "make this a setting for both options with
            // 1 as the default"). "Stop early" is the default; "Keep offering it"
            // is one approval card on the PC with Windows Hello.
            if (menus.shows("settings.handoff")) if (drawn("handoff")) if (menus.shows("settings.handoff")) item(key = "handoff") {
                MenuFrame(menus, "settings.handoff") { HandoffModeSection(canAct = canAct) }
            }

            // What a captcha does about the browser window it is blocking (the
            // owner's own decision of 2026-10-09: "1 by default with the option
            // for 2 in the settings of Atlas"). "Leave it where it is" is the
            // default and touches no window; "Bring it to the front" is one
            // approval card on the PC with Windows Hello.
            //
            // `drawn` sits OUTSIDE `menus.shows` on this row rather than inside
            // it (every other hideable row writes shows-drawn-shows) - the same
            // shape as the idle-new and limits rows, where a test pins the whole
            // `if (menus.shows(...)) item(key = ...)` line. The two guards are
            // ANDed either way, and the search hides this row like every other.
            if (drawn("handoff-front")) if (menus.shows("settings.handoff-front")) item(key = "handoff-front") {
                MenuFrame(menus, "settings.handoff-front") { HandoffFrontSection(canAct = canAct) }
            }

            if (menus.shows("settings.email-sending")) if (drawn("email-sending")) if (menus.shows("settings.email-sending")) item(key = "email-sending") { MenuFrame(menus, "settings.email-sending") { EmailSendingSection() } }

            // "Reading texts" (the owner's decision of 2026-12-26): this
            // phone's own switch, off by default (ReadTextsSection.kt).
            if (drawn("read-texts")) item(key = "read-texts") { ReadTextsSection() }

            if (menus.shows("settings.folders")) if (drawn("folders")) if (menus.shows("settings.folders")) item(key = "folders") { MenuFrame(menus, "settings.folders") { FoldersSection(canAct = canAct, onSendDocument = onSendDocument, onPickNotionZip = onPickNotionZip) ; if (menus.shows("settings.media-index")) MediaIndexSection() } }

            // "File from your PC" (2026-10-31, the owner's ask; Gemini Q7;
            // docs/JARVIS-API.md section 172; SendFilePlate.kt): ONE file Atlas
            // sent after its own approval card, waiting ten minutes and working
            // once. View/Save are this phone's steps; the card was the PC's.
            // No menu id in the catalogue yet (the backend lane owns the
            // settings-registry row), so the row is always drawn, like "App
            // control" above - and it draws only a withholding line while the
            // private lists are hidden.
            if (drawn("files")) item(key = "files") {
                SendFileSection(canAct = canAct, privateHidden = privateHidden)
            }

            // "Protected from Atlas" (2026-10-31, .dsh-scratch/PROTECTED-ITEMS-
            // 2026-10-31/CONTRACT.md; ProtectedPlate.kt): the PC's owner-editable
            // list of folders, files and programs Atlas may not touch. The phone
            // lists it and can ASK for one entry to be removed (one approval card,
            // never decided here); the pickers are on the PC. No menu id in the
            // catalogue yet, so it is always drawn, like "App control" above.
            if (drawn("protection")) item(key = "protection") { ProtectedSection(canAct = canAct) }

            // Picture mode for "Look at this" and "Watch with me" (the owner's
            // decision of 2026-09-29): a slow picture model on the PC's processor.
            if (menus.shows("settings.screen-look")) if (drawn("screen-look")) if (menus.shows("settings.screen-look")) item(key = "screen-look") {
                MenuFrame(menus, "settings.screen-look") {
                    ScreenPictureSection(canAct = canAct, onOpenLookSwitch = onOpenLookSwitch)
                }
            }

            // The data and maths sandbox (LM-1C, 2026-10-18): whether the AI
            // model is offered the small read-only Python tool at all. Its words
            // and its state line come from the PC's own GET /api/sandbox, so the
            // phone and the desktop say the same sentence; ON asks first, with
            // one normal approval card on the PC, and OFF is instant.
            if (menus.shows("settings.sandbox")) if (drawn("sandbox")) if (menus.shows("settings.sandbox")) item(key = "sandbox") {
                MenuFrame(menus, "settings.sandbox") { SandboxSection(canAct = canAct) }
            }

            settingsHeading(SettingsJump.LOOK)

                        if (menus.shows("settings.appearance-card")) if (drawn("appearance")) if (menus.shows("settings.appearance-card")) item(key = "appearance") {
                MenuFrame(menus, "settings.appearance-card") {
                    Section("Appearance") {
                        Plate {
                            com.jarvis.client.ui.PcDownSettings(androidx.compose.ui.platform.LocalContext.current)
                            Gap(16)
                            Text(
                                "Theme, the reactor's face, the animal options, and how it all looks.",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                            Gap(10)
                            val openAppearance = onOpenAppearance
                            if (openAppearance != null) {
                                Secondary("Appearance", modifier = Modifier.fillMaxWidth(), onClick = openAppearance)
                                Gap(8)
                                Text(
                                    "The Face studio has what the face wears, its place, the holidays, hanging out " +
                                        "on your screen and the little helpers.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textMid,
                                )
                                Gap(8)
                                Secondary("Face studio", modifier = Modifier.fillMaxWidth(), onClick = onOpenFaceStudio)
                            } else {
                                Text(
                                    "Pair with your desktop first - Appearance shares the face and " +
                                        "colours with it.",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textLo,
                                )
                            }
                        }
                    }
                }
            }

            // "Approval cards" (the owner's request of 2026-10-09): how much of
            // an approval card is shown at first - a short summary with an
            // "Explain more" control, or everything. Its own row right under
            // Appearance, because what it changes is how much of a card is
            // DRAWN. The value is the PC's (GET/POST /api/card-prefs,
            // backend/jarvis_card_summary.py), so both apps read one setting.
            if (menus.shows("settings.approval-cards")) if (drawn("approval-cards")) item(key = "approval-cards") {
                MenuFrame(menus, "settings.approval-cards") { ApprovalCardsSection() }
            }

            // "Home screen" (2026-11-02; the owner's own words: "add building
            // the real editor to the queue"): the phone's own Edit HUD - the
            // four sections, the five read-only built-in arrangements, the
            // owner's own copies and the layout's JSON
            // (ui/screens/EditHudScreen.kt).
            //
            // A DISPLAY PREFERENCE, the same class as the theme: saved on this
            // phone only, no route, no approval card, nothing sent to the PC -
            // which is why this row has no `canAct` gate and is not `stale`-held
            // like a write. It is NOT a hideable menu either: no catalogue id
            // exists for it and none is invented here, so, like "What asks
            // first" and "Calendar", the row is always drawn.
            if (drawn("edit-hud")) item(key = "edit-hud") {
                Section("Home screen") {
                    Plate {
                        Text(
                            "Choose which cards open from Home's Cards button, which " +
                                "of the four sections each one is in, and in what order.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                        Gap(4)
                        Text(
                            "The five built-in arrangements are read-only. Duplicate one to make it yours.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        Gap(8)
                        onOpenEditHud?.let {
                            Secondary("Edit Home screen", modifier = Modifier.fillMaxWidth(), onClick = it)
                        }
                        // The screens for a phone on its own (2026-12-27).
                        for ((label, open) in listOf(
                            "My day" to onOpenMyDay,
                            "How you like your phone" to onOpenHowYouLike,
                            "What this phone can do" to onOpenPhoneCan,
                        )) {
                            if (open != null) {
                                Gap(6)
                                Secondary(label, modifier = Modifier.fillMaxWidth(), onClick = open)
                            }
                        }
                    }
                }
            }

// "Show or hide menus" (docs/JARVIS-API.md section 109): never hideable itself.
            if (drawn("menu-visibility")) item(key = "menu-visibility") { MenuVisibilitySection() }

            // "Reach Atlas from anywhere" (2026-12-26): every way in from outside
            // the app, above the floating face because it points to it.
            if (drawn("reach-atlas")) item(key = "reach-atlas") {
                ReachAtlasSection(
                    onRequestAssistantRole = onRequestAssistantRole,
                    onOpenAssistantSettings = onOpenAssistantSettings,
                    assistantRoleNote = assistantRoleNote,
                    onOpenSecurity = onOpenSecurity,
                    // A search would hide the row jumped to, so it is cleared first.
                    onOpenRow = { key -> query = ""; jumpTo = key; jumpTick += 1 },
                )
            }

            if (menus.shows("settings.floating-avatar")) if (drawn("floating-avatar")) if (menus.shows("settings.floating-avatar")) item(key = "floating-avatar") {
                MenuFrame(menus, "settings.floating-avatar") {
                    FloatingAvatarSection(
                        mode = floatingAvatar,
                        onModeChange = onFloatingAvatarChange,
                        overlayGranted = overlayGranted,
                        onRequestOverlay = onRequestOverlay,
                    )
                }
            }

            // "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md §2.1, §9.3):
            // the small window that stays on screen while the owner uses other
            // apps. Its own row right under Floating Atlas - the owner's own
            // choice over folding it into that row - and the two are separate:
            // both may be on (§2.2). Saved on this phone only, so it needs no
            // `canAct` gate, and the window itself is MainActivity's (it draws
            // the PiP layout, not this screen).
            if (menus.shows("settings.pip-mode")) if (drawn("pip-mode")) if (menus.shows("settings.pip-mode")) item(key = "pip-mode") {
                MenuFrame(menus, "settings.pip-mode") {
                    PipSection(
                        mode = pipMode,
                        onModeChange = onPipModeChange,
                    )
                }
            }

            if (menus.shows("settings.quick-tiles")) if (drawn("quick-tiles")) if (menus.shows("settings.quick-tiles")) item(key = "quick-tiles") {
                MenuFrame(menus, "settings.quick-tiles") {
                    QuickTilesSection(tiles = quickTiles, onChange = onQuickTileChange)
                }
            }

            // "Screen refresh rate" (2026-10-09): what the PANEL is asked to run
            // at while Atlas is on screen (ScreenRatePlate.kt,
            // data/ScreenRate.kt). Phone-only and saved on this phone only, like
            // Floating Atlas and Quick Settings tiles above it, so it needs no
            // `canAct` gate - nothing here reaches the PC. It is NOT the animal's
            // frame rate, which lives in Appearance; ScreenRate.kt's own doc says
            // why the two must never be merged.
            //
            // `drawn` sits OUTSIDE `menus.shows`, like the limits row: without it
            // the search box would hide every other card and leave this one on
            // screen, which SettingsSearchTest checks row by row (2026-10-09).
            if (drawn("screen-rate")) if (menus.shows("settings.screen-rate")) item(key = "screen-rate") {
                MenuFrame(menus, "settings.screen-rate") {
                    ScreenRateSection(
                        chosen = screenRate,
                        rates = screenRates,
                        panelHz = screenPanelHz,
                        note = screenRateNote,
                        checked = screenRateChecked,
                        askedHz = com.jarvis.client.platform.DisplayRate.askedHz
                            .collectAsState().value,
                        onPick = onScreenRateChange,
                        onRecheck = onScreenRateRecheck,
                    )
                }
            }

            settingsHeading(SettingsJump.SAFETY)

            if (drawn("security")) item(key = "security") {
                // The phone's Offline switch (2026-12-26, offline/PhoneOffline.kt):
                // this phone's own choice, drawn with Security so it needs no row
                // key of its own. Off unless the owner turns it on.
                com.jarvis.client.offline.PhoneOfflineSection()
                Gap(12)
                // "What left this PC" (2026-12-21, net/OutsideLog.kt): a read of the PC's
                // list, drawn with the Security row so it needs no row key of its own.
                OutsideLogSection()
                Gap(12)
                Section("Security") {
                    Plate {
                        Text(securitySummary, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        Gap(10)
                        Secondary(
                            "Lock and fingerprint settings",
                            modifier = Modifier.fillMaxWidth(),
                            onClick = onOpenSecurity,
                        )
                        Gap(8)
                        // Read on this phone only; no cloud model sees them.
                        Secondary(
                            com.jarvis.client.screenshots.ScreenshotWords.TITLE,
                            modifier = Modifier.fillMaxWidth(),
                            onClick = onOpenScreenshots,
                        )
                    }
                }
            }

            if (menus.shows("settings.backup")) if (drawn("backup")) if (menus.shows("settings.backup")) item(key = "backup") { MenuFrame(menus, "settings.backup") { BackupSection(canAct = canAct) } }

            // "Phone settings backup" (2026-11-13, the copy-over wave): the
            // phone's OWN settings, not the PC's - so the row sits right under
            // "Backups" where the owner would look, and says plainly which is
            // which. Always drawn and never menu-hidden: restoring is the one
            // way back onto a wiped phone, and there is no menu id for a
            // phone-only preference (MenuVisibilityTest lists it as such).
            if (drawn("phone-backup")) item(key = "phone-backup") {
                PhoneBackupSection(
                    busy = backupBusy,
                    line = backupLine,
                    lineIsWarning = backupLineIsWarning,
                    onSave = onSavePhoneBackup ?: {},
                    onRestore = onRestorePhoneBackup ?: {},
                )
            }

            // "Free up space" (2026-12-29, the owner approved the mock-up):
            // this phone's temporary files, and the PC's list with its card.
            if (menus.shows("settings.free-space")) if (drawn("free-space")) if (menus.shows("settings.free-space")) item(key = "free-space") {
                MenuFrame(menus, "settings.free-space") { FreeSpaceSection(canAct = canAct) }
            }

            settingsHeading(SettingsJump.MODEL)

            // "The local model" (2026-10-31, the owner's screenshot): the
            // automatic-restart sentence and its switch moved here from the top
            // of Home, where they sat permanently under the connection line.
            // The card reads and writes through JarvisRuntime directly
            // (ModelLaneSection.kt), the same calls Home's switch made; the
            // section is indexed in SettingsSearch and reachable from
            // SettingsJump, so it stays discoverable now that Home is clean.
            if (drawn("model-lane")) item(key = "model-lane") {
                ModelLaneSection()
            }

            if (drawn("on-device-model")) item(key = "on-device-model") {
                OnDeviceModelPlate()
            }

            // The car reader add-on (car/): this phone and the plug only.
            if (drawn("car-reader")) item(key = "car-reader") {
                CarReaderPlate()
            }

            // "Limits and how often Atlas does things" (the PC's own
            // backend/jarvis_limits.py table, 2026-10-08): the limits and
            // frequencies the owner can change, in the PC's own words. It reads
            // and writes through JarvisRuntime directly (LimitsPlate.kt), so
            // this is its only line. Behind `menus.shows("settings.limits")`
            // like every other hideable row: the menu is declared once in
            // backend/jarvis_menus.py and generated into MenuCatalog.kt, and
            // MenuVisibilityTest checks both halves - the place in MenuPlaces
            // and this check in a real screen.
            //
            // `drawn` sits OUTSIDE `menus.shows`, like the screen-rate row: LimitsTest
            // asserts this exact `if (menus.shows(...)) item(key = ...)` line,
            // and the search must hide the row all the same (2026-10-09).
            if (drawn("limits")) if (menus.shows("settings.limits")) item(key = "limits") {
                MenuFrame(menus, "settings.limits") { LimitsSection(canAct = canAct) }
                // The to-do list's day carry-over (2026-11-02; JARVIS-API
                // section 179; backend/jarvis_schedule.py;
                // TodoCarryoverPlate.kt): daily rollover (the default) or day by
                // day, in the PC's own two modes. It sits under THIS card, with
                // the scheduler's own limits - how a list is drawn is the same
                // class of preference, and both modes' words live on the PC. The
                // desktop's Settings draws the same two from the same route
                // (todo-carryover-settings.js).
                Gap(16)
                TodoCarryoverSection(canAct = canAct)
            }

            // "All features and abilities" (2026-10-22): the phone directory of
            // all 140 features in the PC's own five labels (FeatureDirectory.kt
            // is generated from contract/feature-controls.json;
            // FeatureDirectoryPlate draws and searches it). The `drawn` guard is
            // what every searchable row carries: a search hides the other cards
            // instead of leaving this one behind (SettingsSearchTest holds it).
            if (drawn("all-features")) item(key = "all-features") { FeatureDirectorySection() }

            item(key = "tail") { Gap(24) }
        }
    }
}

/**
 * The search box at the top of Settings (2026-10-09). The same shape as every
 * other field in this app - a flat sunken box with a hairline edge and no
 * Material container - with the Clear action beside it and one line under it
 * that says what the search found. The field is drawn here rather than with
 * [com.jarvis.client.ui.parts.TextInput] because the app's own parts file is
 * already at its import budget; the shape, colours, radii and focus ring are
 * that field's own (Parts.kt, TextInput).
 *
 * The line under the box is the same thing the desktop shows, in the same
 * words ([com.jarvis.client.ui.SettingsSearchWords]): what to type, how many
 * settings match, or that nothing does. Nothing matched is said in words
 * rather than left as a blank screen, because a blank screen reads as "that
 * setting does not exist".
 *
 * That line is a polite live region, so TalkBack hears the count when it
 * changes - once per answer, because the words change only when the answer
 * does.
 */
@Composable
private fun SettingsSearchField(
    query: String,
    onQueryChange: (String) -> Unit,
    shown: Int,
    elsewhere: List<SettingsSearch.Elsewhere> = emptyList(),
    onOpenElsewhere: ((SettingsSearch.Elsewhere) -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val radii = LocalRadii.current
    var focused by remember { mutableStateOf(false) }
    Section(SettingsSearchWords.LABEL) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .weight(1f)
                    .clip(radii.controlShape)
                    .background(chrome.surface2)
                    .border(
                        width = if (focused) 2.dp else 1.dp,
                        color = if (focused) accent else chrome.hairlineFocus,
                        shape = radii.controlShape,
                    )
                    .padding(14.dp, 12.dp),
            ) {
                if (query.isEmpty()) {
                    Text(
                        SettingsSearchWords.PLACEHOLDER,
                        style = MaterialTheme.typography.bodyLarge,
                        color = chrome.textLo,
                    )
                }
                BasicTextField(
                    value = query,
                    onValueChange = onQueryChange,
                    singleLine = true,
                    textStyle = MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
                    cursorBrush = SolidColor(accent),
                    modifier = Modifier
                        .fillMaxWidth()
                        .onFocusChanged { focused = it.isFocused },
                )
            }
            if (query.isNotEmpty()) {
                Quiet(SettingsSearchWords.CLEAR, onClick = { onQueryChange("") })
            }
        }
        Gap(6)
        Text(
            SettingsSearchWords.line(query, shown),
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
        )
        if (query.isNotBlank() && shown == 0 && elsewhere.isEmpty()) {
            Text(
                SettingsSearchWords.none(query),
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
            )
            Text(
                SettingsSearchWords.NONE_BACK,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
        // "Not in Settings" (2026-11-02): the owner typed "presets" here and
        // the screen hid every card and stopped. These rows are the box's third
        // answer - the feature is real, it is just not a Settings thing on this
        // phone - and each one says where it is in the app's own words and
        // opens it. Drawn whether or not a Settings card also matched, because
        // a feature that lives elsewhere is worth saying either way; with no
        // card and no row the box still answers "Nothing here matches" above.
        for (e in elsewhere) {
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        SettingsSearch.elsewhereLine(e),
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi,
                    )
                    Text(
                        SettingsSearch.elsewhereWhere(e),
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                }
                if (onOpenElsewhere != null) {
                    Quiet(SettingsSearch.ELSEWHERE_OPEN, onClick = { onOpenElsewhere(e) })
                }
            }
        }
    }
}

/**
 * One of Settings' six headings: the same shape as Brain's
 * (`BrainSections.kt`) - a real heading, "Expanded" or "Collapsed" said in
 * words, the whole row tappable at 48dp, and the count while it is shut.
 */
@Composable
private fun SettingsGroupHeading(
    group: SettingsJump.Group,
    open: Boolean,
    inside: Int,
    onToggle: () -> Unit,
    moreOpen: Boolean,
    onMore: () -> Unit,
) {
    val chrome = LocalChrome.current
    // Turned in the draw phase, so the short turn redraws one small box.
    val turn by animateFloatAsState(
        targetValue = if (open) 180f else 0f,
        animationSpec = LocalMotion.current.micro(),
        label = "settings-heading-chevron",
    )
    Column(Modifier.fillMaxWidth().animateContentSize(LocalMotion.current.size())) {
        Row(
            Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .clip(LocalRadii.current.insetShape)
                .semantics {
                    heading()
                    stateDescription = if (open) "Expanded" else "Collapsed"
                }
                .pressable(onClick = onToggle),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                group.title,
                style = MaterialTheme.typography.headlineSmall,
                color = chrome.textHi,
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            Text(
                if (open) "Fold" else "Open",
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textMid,
            )
            Spacer(Modifier.width(6.dp))
            Chevron(tint = chrome.textMid, modifier = Modifier.graphicsLayer { rotationZ = turn })
        }
        if (open && group.rows.any { it in SettingsJump.ADVANCED }) {
            Quiet(if (moreOpen) SettingsJump.FEWER else SettingsJump.MORE, onClick = onMore)
        }
        if (!open) {
            Text(
                "$inside inside. ${group.hint}",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                modifier = Modifier.padding(start = 2.dp),
            )
        }
    }
}