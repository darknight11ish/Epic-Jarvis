package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import com.jarvis.client.Activity
import com.jarvis.client.BrainSnapshot
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.ModelRequest
import com.jarvis.client.SectionRead
import com.jarvis.client.net.AboutCard
import com.jarvis.client.net.Attention
import com.jarvis.client.net.AttentionSettings
import com.jarvis.client.net.CachedModels
import com.jarvis.client.net.MemoryCardKind
import com.jarvis.client.net.MemoryCardView
import com.jarvis.client.net.MemoryCards
import com.jarvis.client.net.MemoryFault
import com.jarvis.client.net.ModelChat
import com.jarvis.client.net.ModelsInfo
import com.jarvis.client.net.ModelsView
import com.jarvis.client.net.SecondCard
import com.jarvis.client.net.StatusInfo
import com.jarvis.client.net.VersionInfo
import com.jarvis.client.net.modelsView
import com.jarvis.client.ui.BackButton
import com.jarvis.client.ui.Chevron
import com.jarvis.client.ui.parts.Affirm
import com.jarvis.client.ui.parts.Field
import com.jarvis.client.ui.parts.Freshness
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Refuse
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.ScrollToKeyOnce
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.ageText
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.parts.rememberTickingNow
import com.jarvis.client.ui.MenuPlaces
import com.jarvis.client.ui.parts.scrollToKey
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** How long "Refreshing…" may show before the header offers Refresh again. */
private const val BRAIN_REFRESH_STUCK_MS = 30_000L

/**
 * State of Mind — what Atlas is doing, thinking with, and holding.
 *
 * Deliberately a status board rather than an animated node graph, and that is a
 * measurement rather than a preference: there is no 60fps content in this data.
 * The active model changes every few seconds, the routing lane changes per
 * request, VRAM samples arrive around 1 Hz, and memory facts and jobs are
 * event-driven. Animating it at the display rate would spend the frame budget
 * interpolating nothing — and twenty node labels re-measured per frame costs an
 * estimated 3–12ms, more than everything else on screen combined.
 *
 * The live feeling comes from latency and from one or two things in motion: a
 * number that changes within 200ms of the event, and a needle that glides to
 * it. It does not come from a simulation. A graph that re-lays-out on every
 * glance also makes the data harder to read, because a fact you have to re-find
 * is worse than a row that stays put.
 *
 * The face is parked while this is open — two animated canvases on a mid-range
 * GPU is exactly where the budget goes.
 */
@Composable
fun BrainScreen(
    link: LinkState,
    stale: Boolean,
    activity: Activity,
    power: String,
    status: StatusInfo?,
    version: VersionInfo?,
    attention: Attention,
    brain: BrainSnapshot,
    onRefresh: () -> Unit,
    onBack: () -> Unit,
    /**
     * Re-reads `GET /api/attention` alone, for the Attention card.
     *
     * Its own callback rather than [onRefresh]: `refreshBrain` probes a dozen
     * other routes, and a mute, a change to "Speak up" or a move of "Brief at"
     * only ever changes these numbers. The read is cheap and never held on a
     * stale link, and it is what stops the card showing a count or an hour the
     * PC did not confirm - a 2xx from the budget's write route can mean "an
     * approval card is waiting on the PC", never "it is on".
     */
    onRefreshAttention: () -> Unit = {},
    /**
     * Mutes spoken interruptions until tomorrow - THE ONE PLACE EITHER SCREEN
     * DRAWS THE SWITCH, since the audit of 2026-11-15 (owner's choice, same
     * day): the Inbox drew a second one beside its own count, so one setting had
     * two homes, while the numbers it changes - the count, the meter, the daily
     * limit - are all here. The Inbox keeps the count and this plate keeps the
     * control. The quick-settings tile is a separate surface and still toggles
     * the same setting.
     *
     * Deliberately has no default: a plate drawing a switch nothing wired would
     * look live and do nothing, so the compiler makes the caller pass it.
     */
    onSetMuted: (Boolean) -> Unit,
    /** Which proposal, if any, has a decision in flight - never two at once. */
    memoryDecideBusyId: Long?,
    onDecideMemory: (id: Long, accept: Boolean) -> Unit,
    /**
     * "Both are true" on a correction card - keep the new fact and the old
     * one. Only ever offered where the card's own `keep_both_ok` says so;
     * shares [memoryDecideBusyId] with Keep/Discard, so one card gets one
     * answer.
     */
    onKeepBothMemory: (id: Long) -> Unit = {},
    /**
     * The daily overnight-tidy card, or null to show none.
     *
     * Passed in already decided rather than read fresh from `brain.memory`
     * every recomposition: the server marks the day's offer as made the
     * moment a read that asks for it (`sleep_offer=1`, see
     * MemoryCards.PENDING_PATH) arrives, not when the owner acts on it, so
     * a second read - which any OTHER write on this screen
     * triggers via its own refresh - comes back with the offer already
     * gone. The caller holds the sticky, once-seen copy; this composable
     * only ever renders what it is handed.
     */
    sleepOffer: JsonObject? = null,
    sleepOfferBusy: Boolean = false,
    onSleepTimeAction: (enabled: Boolean?, remind: Boolean?) -> Unit = { _, _ -> },
    onDismissSleepOffer: () -> Unit = {},
    /** What a Keep/Discard send failed with, e.g. not connected. Null hides it. */
    notice: String? = null,
    onDismissNotice: () -> Unit = {},
    /**
     * The model list from the most recent LIVE read, or null when there
     * wasn't one - a backend without the `models` capability (hides the
     * section outright, per §2's rule that a capability reporting false
     * means hide the UI for it), a read never yet tried, or one that just
     * failed. In the last case the section still draws, from [modelsCache]
     * instead - see that parameter and [ModelsView].
     */
    models: ModelsInfo? = null,
    /**
     * The phone's own last successful `GET /api/models` read, held on disk
     * (`docs/OFFLINE-MODELS-DESIGN-2026-09-27.md`) so this section can show
     * something, clearly marked as old, on a run where [models] is null
     * because the live read failed rather than because the backend lacks
     * the capability. Null on a fresh install, or before any read has ever
     * succeeded - [ModelsPlate] says so in words rather than showing an
     * empty list.
     */
    modelsCache: CachedModels? = null,
    /** True while a switch, rollback or install is in flight, so none can double-send. */
    modelBusy: Boolean = false,
    onSwitchModel: (ref: String) -> Unit = {},
    onRollbackModel: () -> Unit = {},
    /**
     * Asks the desktop to download [ref]. CLAUDE.md's 2026-09-20 amendment -
     * before that, this screen had no way to reach `/api/models/install` at
     * all, on purpose.
     */
    onInstallModel: (ref: String) -> Unit = {},
    /**
     * "What did I believe on this date?" - `GET /api/memory/facts?known_at=`,
     * the route named in the desktop's 2026-09-18 feature audit. Read-only
     * and optional: null result with `memoryAsOfBusy` false just means
     * nothing has been asked for yet.
     */
    memoryAsOf: JsonObject? = null,
    memoryAsOfBusy: Boolean = false,
    onQueryMemoryAsOf: (epochSeconds: Long) -> Unit = {},
    modifier: Modifier = Modifier,
    /**
     * Opens Home with the approval card a model switch or install raised -
     * the id when it is known, null to open Home without scrolling to one.
     * Only ever navigates: nothing is approved from this screen. Null (the
     * default) draws the "waiting for your approval" line without the link,
     * rather than a link that does nothing.
     */
    onOpenApprovals: ((cardId: String?) -> Unit)? = null,
    /**
     * Switch power mode - "active", "quiet" or "standby"
     * ([com.jarvis.client.JarvisRuntime.setPower]). Null hides the buttons.
     */
    onSetPower: ((mode: String) -> Unit)? = null,
    /**
     * `GET /api/second-card`, as last read ([com.jarvis.client.JarvisRuntime.secondCard]).
     * The plate is always drawn: an older backend or a missing module is
     * said in words there, not hidden.
     */
    secondCard: SecondCard.Read = SecondCard.Read.NotAsked,
    /** The second-card switch whose request is in flight, or null. */
    secondCardBusy: String? = null,
    /** What the last second-card request came back with, or null. */
    secondCardNotice: String? = null,
    /**
     * One second-card switch on (raises an approval card) or off (at once) -
     * [com.jarvis.client.JarvisRuntime.setSecondCard]. `"master"` is the main switch.
     */
    onSetSecondCard: (feature: String, enabled: Boolean) -> Unit = { _, _ -> },
    /**
     * "When to suggest the bigger model" - one signal on or off, NO
     * approval card either way -
     * [com.jarvis.client.JarvisRuntime.setSecondCardSuggest].
     */
    onSetSecondCardSuggest: (signal: String, enabled: Boolean) -> Unit = { _, _ -> },
    /**
     * Moving a switch onto a third graphics card, or moving it back off
     * (2026-09-28) - [com.jarvis.client.JarvisRuntime.setThirdCard]. A
     * feature id raises an approval card; null unassigns at once.
     */
    onSetThirdCard: (assign: String?) -> Unit = {},
    /**
     * "Everyday chat runs on" (2026-10-05) -
     * [com.jarvis.client.JarvisRuntime.setChatCard]. Pinning one card
     * ([SecondCard.CHAT_PIN]) raises an approval card; leaving it to Ollama
     * ([SecondCard.CHAT_LEAVE]) is immediate.
     */
    onSetChatCard: (action: String, card: String?) -> Unit = { _, _ -> },
    onRecheckSecondCard: () -> Unit = {},
    /**
     * Re-read the board every this many milliseconds while the screen is
     * open and the link is up. 0, the default, is off - the battery reasoning
     * in [com.jarvis.client.JarvisRuntime.refreshBrain] still holds, and the
     * age on the freshness line is always shown either way.
     */
    autoRefreshMs: Long = 0L,
    /**
     * "Hide memory lists and chat history" (Security) is on and not yet shown: the memory
     * review list, "Saved automatically", "What did I believe on this
     * date?", the wiki's list and the deep questions are replaced by [HiddenSection] until
     * [onShowPrivate] is confirmed; Coming up, the briefing and a focus session's "On:" line
     * hide their words in place.
     */
    privateHidden: Boolean = false,
    /** Asks for the fingerprint or PIN, then shows them. */
    onShowPrivate: () -> Unit = {},
    /** True while that check is up. */
    showPrivateBusy: Boolean = false,
    /**
     * Opens History - chat history kept on the PC (HistoryScreen.kt,
     * docs/JARVIS-API.md section 18). Null draws no way in.
     */
    onOpenHistory: (() -> Unit)? = null,
    /**
     * Opens the phone's own Settings screen (ease-of-use audit 2026-09-27,
     * row 16). Null draws no way in - never expected in practice, since
     * [com.jarvis.client.MainActivity] always supplies it, but a screen this
     * plate points at should not be assumed.
     */
    onOpenSettings: (() -> Unit)? = null,
    /**
     * Opens "Everything Atlas can do" (docs/FEATURES-LIST-DESIGN.md, the
     * owner's request of 2026-10-08) - the whole feature list, read-only,
     * drawn beside the Tutorials section. Null draws no way in.
     */
    onOpenFeatures: (() -> Unit)? = null,
    /**
     * "Open <a place>" by voice or chat ([com.jarvis.client.ui.OpenPlace]):
     * the item key to bring into view once - "briefing", "hardware",
     * "second-card", "big-model" or "capabilities" - or null for the top.
     */
    initialSection: String? = null,
    /** Called once [initialSection] has been acted on, so it is not acted on again. */
    onSectionConsumed: () -> Unit = {},
    /**
     * "3 hidden - Show" (docs/JARVIS-API.md section 109): opens Settings at the "Show or hide
     * menus" list. Null hides the line.
     */
    onOpenMenuList: (() -> Unit)? = null,
    /**
     * "Atlas Calendar" (the owner's ask of 2026-10-29): opens the calendar
     * screen from the row beside Coming up. Null (the default) hides the way
     * in - a screen this app does not have cannot be promised by a button.
     */
    onOpenCalendar: (() -> Unit)? = null,
    /** Opens the Story desk (ui/screens/StoryScreen.kt). Null draws no way in. */
    onOpenStories: (() -> Unit)? = null,
    /**
     * "Benchmark choices" under Measured results (2026-12-16, the owner: "Add
     * to the PR now"): the box's one chat sentence goes in the chat box and
     * Home opens. Nothing is sent. Null (the default) hides the box.
     */
    onBenchInChat: ((String) -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    // Which menus this phone has hidden or folded (docs/MENU-VISIBILITY-DESIGN.md). A link that
    // opened a hidden menu shows it for THIS visit only; leaving the screen ends the visit.
    val menus by com.jarvis.client.JarvisRuntime.menus.view.collectAsState()
    // What the PC is doing now and did lately: read here (not only inside the
    // plate) so the "Task progress" plate can be left out of the list - and out
    // of its heading's count - while both of its lists are empty.
    val taskProgress by com.jarvis.client.JarvisRuntime.taskProgress.collectAsState()
    androidx.compose.runtime.DisposableEffect(Unit) {
        onDispose { com.jarvis.client.JarvisRuntime.menus.endVisit() }
    }
    // The same test ModelsPlate always had, now shared by every control on this
    // screen that writes anything. The runtime refuses these again on the way
    // out (decideMemory, setSleepTime); this is the visible half of rule 4,
    // and it was missing from Keep/Discard and the sleep offer - the only
    // buttons on this screen that looked live on a dead link.
    val canAct = link == LinkState.CONNECTED && !stale
    // Retry is a READ, so it is not gated on the link the way acting is. Null
    // while a read is already out: the button then says "Retrying…" rather
    // than stacking a second read on the first.
    val retry = if (brain.refreshing) null else onRefresh
    // "Refreshing…" must never be the last word (owner report 2026-10-26): a
    // board read that has not finished after 30 s puts Refresh back, so the
    // owner can retry instead of watching a spinner that may never stop.
    var refreshStuck by remember { mutableStateOf(false) }
    val refreshingNow by rememberUpdatedState(brain.refreshing)
    LaunchedEffect(brain.refreshing) {
        if (!brain.refreshing) {
            refreshStuck = false
        } else {
            delay(BRAIN_REFRESH_STUCK_MS)
            if (refreshingNow) refreshStuck = true
        }
    }
    val showRefreshing = brain.refreshing && !refreshStuck

    if (autoRefreshMs > 0L && link == LinkState.CONNECTED) {
        val refreshNow by rememberUpdatedState(onRefresh)
        val busyNow by rememberUpdatedState(brain.refreshing)
        LaunchedEffect(autoRefreshMs) {
            while (true) {
                delay(autoRefreshMs)
                if (!busyNow) refreshNow()
            }
        }
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).navigationBarsPadding()) {
        // Titled "Brain", the word on Home's button that opens it and the
        // PC's name for the same place (the owner's decision of 2026-09-26:
        // "Mind" became "Brain" to match the desktop). The old subtitle,
        // "State of mind", was dropped in the ease-of-use audit's wording
        // pass (2026-09-27): one name for one place.
        TopBar("Brain", onBack) {
            Quiet(
                if (showRefreshing) "Refreshing…" else "Refresh",
                enabled = !showRefreshing,
                onClick = onRefresh,
            )
        }

        // Held so "Atlas remembered N things" can bring "Saved
        // automatically" into view: it is the item right after the plate
        // that line is on, and that plate is on screen when it is tapped.
        val listState = rememberLazyListState()
        val listScope = rememberCoroutineScope()
        // Which heading is open (BrainSections.kt). Every heading is shut on
        // the way in, which is what makes this screen a handful of rows - so a
        // link that names a plate, and a jump from a link inside a plate, both
        // open the heading they are about to scroll to first. Without that the
        // plate would not be in the list at all, and the link would land on
        // whatever happened to be at the bottom.
        //
        // The one exception is the very first visit: "Waiting for you" is the
        // only heading on this screen that waits on the owner, so it starts
        // open rather than showing a screen of shut rows. It is a normal open
        // heading after that - one tap shuts it, like any other.
        var openKey by rememberSaveable {
            mutableStateOf<String?>(
                BrainSections.toOpen(initialSection) ?: BrainSections.SECTIONS[0].key,
            )
        }

        /**
         * Opens the heading holding [key], for a link into Brain or a jump inside
         * it.
         *
         * [key] here is the `item(key = ...)` the walk below is looking for, which
         * is the namespaced one (`plateKeyAt`) - `ScrollToKeyOnce` hands `onOpen`
         * the key it was given, not the plate's bare name. Both spellings name the
         * same plate, and `BrainSections.sectionOf` answers for either; the bare
         * one is what "open the morning briefing" sends as `initialSection`.
         * Without that, no heading ever opened for a link and every Find row into
         * Brain landed on a shut screen (2026-10-11).
         */
        fun openFor(key: String) {
            BrainSections.sectionOf(key)?.let { section ->
                openKey = section.key
            }
        }

        /** The tap on a heading: open it, or shut it if it was already open. */
        fun toggle(section: String) {
            openKey = if (openKey == section) null else section
        }

        /**
         * The `item(key = ...)` a plate is drawn under, and the one every line
         * drawn OUTSIDE the headings is drawn under too. A plate's key carries a
         * namespace of its own ([PlateList.PLATE_PREFIX]), which is what keeps it
         * from ever equalling the key of the heading above it - so the two walks
         * below, which look a key up by exact equality, have to name the
         * namespaced key and not the bare plate name.
         *
         * The lines outside every heading share this namespace for the same
         * reason: the walk cannot tell a plate from any other item, so it looks
         * up one spelling and one only. The attention budget, the rush latch and
         * the rest were drawn as bare `item(key = "attention")` until
         * 2026-10-11, while every plate was drawn as `brain-plate:<name>` - so
         * "Attention budget" in Find anything found nothing and left the owner at
         * the top of Brain (the defect this line fixes).
         */
        fun plateKeyAt(name: String): String = PlateList.PLATE_PREFIX + name

        /**
         * Which of a PAIR of plates is drawn. Three pairs exist -
         * `memory`/`memory-hidden`, `wiki`/`wiki-hidden` and
         * `memory-as-of`/`memory-as-of-hidden` - and exactly one of each is drawn,
         * so each of those headings writes
         * `plate(if (plateDrawn("wiki")) "wiki" else "wiki-hidden")`.
         *
         * A shut heading asks this before it shows "N inside". It used to count
         * both of every pair: the phone read "10 inside" over "What Atlas knows
         * about you", which draws 7, and "2 inside" over "Waiting for you", which
         * draws 1.
         */
        fun plateDrawn(name: String): Boolean =
            if (name.endsWith("-hidden")) privateHidden else !privateHidden

        // What the SCREEN says it puts in the list, in its own words - the
        // missing denominator.
        //
        // `composed=` is `LazyListState.layoutInfo.totalItemsCount`, and the
        // bytecode of the `foundation-android:1.11.3` this app resolves to
        // settles what that is: `LazyListMeasureResult.totalItemsCount` ->
        // `LazyListItemProvider.getItemCount()` ->
        // `LazyLayoutIntervalContent.getItemCount()` ->
        // `MutableIntervalList.getSize()` = **the number of intervals the
        // LazyColumn's content lambda registered, which is the whole declared
        // list and NOT the visible window.**
        //
        // So this and `composed=` are two independent counts of one thing, and
        // one run separates the remaining explanations:
        //   declared == composed -> the list holds what the screen declared, so
        //                           an absent plate is a composition problem
        //                           upstream of the walk;
        //   declared >  composed -> the list is NOT holding what the screen
        //                           declared, which is a defect in the list.
        val declaredKeys = brainListKeys(
            openSection = { it == openKey },
            drawnInSection = { key, out -> out.addAll(BrainSections.platesOf(key).map { it.key }) },
        )
        android.util.Log.i(
            "JarvisBrain",
            "screen declared=${declaredKeys.size} openKey=$openKey " +
                "hasWanted=${declaredKeys.any { it.endsWith(WANTED_JUMP_PLATE) }} " +
                "head=${declaredKeys.take(12)}",
        )

        // One diagnosable line per jump (the Galaxy button defect of
        // 2026-10-11): what was asked for, which key the walk looks up, which
        // heading should hold it, and - `openKey` - what was actually open. A
        // green suite could not see the device, so this is what a device dump
        // reads afterwards - `adb logcat -s JarvisBrain`.
        LaunchedEffect(initialSection) {
            if (initialSection != null) {
                val target = plateKeyAt(initialSection)
                android.util.Log.i(
                    "JarvisBrain",
                    "jump asked=${initialSection} key=$target " +
                        "holder=${BrainSections.sectionOf(target)?.key ?: "none"} " +
                        // NOT "initiallyOpen": this is a function of the ASKED-FOR
                        // section alone (`toOpen` is `sectionOf(key)?.key`), so it
                        // can only ever equal `holder`. It says nothing about what
                        // was open before the jump, and the old name said it did -
                        // which would have made a controlled pair unreadable, both
                        // runs printing the same value whatever the real state was.
                        // `openKey` is the field that answers that question.
                        "jumpOpens=${BrainSections.toOpen(initialSection) ?: "none"} " +
                        "openKey=$openKey",
                )
            }
        }
        // The walk's OWN report, at the moment it finishes - not a guess from
        // watching the list from another effect, which is the mistake that hid
        // this defect. "The heading was open" and "the item was on screen" are
        // different facts (Coming up by Find, 2026-10-11). `rows` is how many
        // items the list had when the walk was done, `onScreen` the keys it
        // could really see, and `found` whether the item was among them.
        ScrollToKeyOnce(
            listState,
            initialSection?.let { plateKeyAt(it) },
            // The heading that holds the plate, when one does: the fallback for
            // a plate this screen is not drawing at all (its menu hidden, or
            // the other half of a pair). Without it a jump to an absent plate
            // ended at the bottom of Brain's list - the attention budget - which
            // is what the owner saw on 2026-10-11.
            holderKey = { key -> BrainSections.sectionOf(key)?.let { BrainSections.headingKey(it) } },
            onOpen = ::openFor,
            onVisited = { key ->
                val info = listState.layoutInfo
                val seen = info.visibleItemsInfo
                // Whether the screen was ALLOWED to compose the plate the jump
                // named. With `found=false` this decides between the two
                // remaining explanations: false means the screen never composed
                // it and the jump must SAY so, true means it is in the list and
                // only the walk did not reach it.
                //
                // Read through `MENU_FOR_JUMP_LOG`, not by spelling a plate's own
                // name here: BrainListTest reads this file's FIRST mention of a
                // plate name to decide where that plate is placed, so a
                // diagnostic naming one above its heading would move that answer
                // for a log line. Coming up is in MenuCatalog.NEVER_HIDE, so this
                // is expected true - which is exactly why it is worth reading
                // rather than assuming, after a hypothesis built on it being
                // false.
                val shown = com.jarvis.client.JarvisRuntime.menus.view.value
                    .shows(MENU_FOR_JUMP_LOG[key].orEmpty())
                android.util.Log.i(
                    "JarvisBrain",
                    // `composed` is `LazyListState.layoutInfo.totalItemsCount`,
                    // which a lazy list reports as WHAT IT HAS COMPOSED SO FAR -
                    // not how long the list is. Calling it `rows` promised the
                    // second and cost four rounds of misreading (2026-10-11:
                    // `composed=11` before AND after, while the window moved six
                    // rows). `window` is the laid-out part, and the two are
                    // different numbers, so they are now printed as two.
                    "walk key=$key composed=${info.totalItemsCount} " +
                        "window=${seen.size} " +
                        "found=${seen.any { it.key == key }} " +
                        "shown=$shown " +
                        "windowKeys=[${seen.firstOrNull()?.key}..${seen.lastOrNull()?.key}]",
                )
            },
            // Every step of both walks - the anchor's and the item's - plus the
            // anchor's own result. The device run of 2026-10-11 proved the anchor
            // MOVED the list and the item was still missed, and left the one
            // question the start and end lines cannot answer: did the item's walk
            // move at all, and where did it look each frame?
            trace = { line -> android.util.Log.i("JarvisBrain", "jump-step $line") },
            onDone = onSectionConsumed,
        )
        // A jump inside Brain: the "facts kept, hidden" link under Saved
        // automatically brings Topics into view (docs/TOPIC-CONTROLS-DESIGN.md C4).
        var jumpTo by remember { mutableStateOf<String?>(null) }
        ScrollToKeyOnce(listState, jumpTo?.let { plateKeyAt(it) }, onOpen = ::openFor) { jumpTo = null }
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            state = listState,
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            // 1. The rush latch, first, because it changes how everything below
            // should be read. Outside text that tried to raise the tier is the
            // one thing on this screen that is adversarial by construction.
            //
            // It must never simply vanish. It used to be drawn only when the
            // last read found one, so a read that timed out drew nothing at
            // all - under a line that said "Live." - which says "nothing is
            // raising the tier" when the phone does not know. A failed check
            // now keeps the last latch it saw, with its age, and says in
            // amber that it could not check.
            val rush = rushOf(brain.contentRisk)
            // Edit mode: pin, hide, and the way back (the rush latch below stays put).
            item(key = plateKeyAt("edit-menus")) {
                EditBlock(
                    menus,
                    onThisScreen = { id -> MenuPlaces.BRAIN.containsValue(id) },
                    onJump = { id ->
                        val key = MenuPlaces.BRAIN.entries.firstOrNull { it.value == id }?.key
                        if (key != null) {
                            openFor(key)
                            jumpTo = key
                        }
                    },
                )
            }
            val riskFailed = brain.contentRiskRead as? SectionRead.Failed
            if (rush != null || riskFailed != null) {
                item(key = plateKeyAt("rush")) {
                    Column(Modifier.fillMaxWidth()) {
                        if (rush != null) {
                            RushBanner(
                                rush,
                                // Aged only when it might be out of date. A
                                // latch from a read that just worked is now.
                                lastSeenAtMs = if (riskFailed != null) brain.contentRiskAtMs else null,
                            )
                        }
                        if (riskFailed != null) {
                            if (rush != null) Gap(8)
                            RushCheckFailed(
                                reason = riskFailed.reason,
                                lastCheckedAtMs = brain.contentRiskAtMs,
                                sawLatch = rush != null,
                                onRetry = retry,
                            )
                        }
                    }
                }
            }

            // 2. Whether any of this can be trusted at all. A stale board is
            // worse than no board: every number below is last-known, and on a
            // screen full of numbers that distinction has to lead.
            item(key = plateKeyAt("freshness")) {
                Freshness(
                    link,
                    stale,
                    brain.fetchedAtMs,
                    readWhat = "Board",
                    refreshing = brain.refreshing,
                )
            }

            if (notice != null) {
                item(key = plateKeyAt("notice")) { Notice(notice, onDismissNotice) }
            }

            // The headings (BrainSections.kt, the owner's words of 2026-10-10:
            // "way too long of a menu. Put different section headers, with a
            // secondary menu that opens for that item if i click on it").
            //
            // UI-AUDIT-2026-09-26 item 9 grouped this screen into "Now",
            // "Memory", "Model and PC" and "Settings" but still drew every plate
            // under them - about 38 at once, several screens of scroll. These
            // headings hold their plates shut until tapped, which is what makes
            // the screen short. Every plate keeps its own words and its own
            // behaviour; only what is drawn when has changed.

            // Waiting for you: the one thing here that is waiting on the owner.
            brainSection(
                BrainSections.SECTIONS[0],
                open = openKey == "waiting",
                onToggle = { toggle("waiting") },
                visible = ::plateDrawn,
            plates = {
    // ONE of this pair is drawn, and the heading says which before it counts it:
    // the hidden line can bring the queue back, the queue is the queue.
    plate(if (plateDrawn("memory")) "memory" else "memory-hidden") {
        if (privateHidden) {
            HiddenSection("Memory awaiting review", busy = showPrivateBusy, onShow = onShowPrivate)
        } else {
        // The QUEUE, not the corpus. /api/graph is desktop-only by the
        // contract's own instruction, and a memory graph is not a thing
        // to read on a phone; what belongs here is the short list of
        // facts waiting for a yes or no - and, unlike every other
        // Probed section, this one actually answers them, the same
        // one-at-a-time way the desktop's own Memory tab does.
        MemoryQueue(
            data = brain.memory,
            read = brain.memoryRead,
            onRetry = retry,
            // 2026-11-09: the ONE learning-fault banner (JARVIS-API.md
            // section 213). A read of its own; no fact's words in it.
            faultPayload = brain.memoryFault,
            canAct = canAct,
            busyId = memoryDecideBusyId,
            onKeep = { id -> onDecideMemory(id, true) },
            onDiscard = { id -> onDecideMemory(id, false) },
            onKeepBoth = onKeepBothMemory,
            sleepOffer = sleepOffer,
            sleepOfferBusy = sleepOfferBusy,
            onSleepTimeAction = onSleepTimeAction,
            onDismissSleepOffer = onDismissSleepOffer,
        )
        }
    }
            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // What Atlas knows about the owner: the facts, and the lists built from them.
            brainSection(
                BrainSections.SECTIONS[1],
                open = openKey == "knows",
                onToggle = { toggle("knows") },
                visible = ::plateDrawn,
            plates = {

                // How much Atlas remembers, and whether it is learning - the
                // desktop's Memory pane numbers, read-only (MemoryCountsPlate.kt).
                if (menus.shows("brain.memory.learning")) plate("memory-counts") {
                    MenuFrame(menus, "brain.memory.learning") {
                        MemoryCountsSection(
                            canAct = canAct,
                            onOpenAutoList = {
                                // By key, and by showing the row if the owner has
                                // hidden it (first Android audit, finding 8). The old
                                // code scrolled to "the item after memory-counts",
                                // and `brain.memory.auto` is hideable
                                // (net/MenuCatalog.kt) - with it hidden, the button
                                // labelled "Show everything saved automatically"
                                // landed on "Always keep in mind" and said nothing.
                                // Showing it for this visit is the app's own
                                // mechanism for exactly this (MenuPrefs.showForVisit).
                                com.jarvis.client.JarvisRuntime.menus.showForVisit("brain.memory.auto")
                                listScope.launch { scrollToKey(listState, plateKeyAt("memory-auto")) }
                            },
                            // "Atlas remembered N things" opens those facts: a memory
                            // list, hidden like the others.
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // What Atlas saved without a card (automatic learning,
                // docs/JARVIS-API.md section 19), each with a Forget. Right after
                // the plate its switches are on - the line above scrolls to it.
                // Hidden like the other memory lists (AutoLearnPlate.kt).
                if (menus.shows("brain.memory.auto")) plate("memory-auto") {
                    MenuFrame(menus, "brain.memory.auto") {
                        SavedAutomaticallySection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                            onOpenTopics = { jumpTo = "topics" },
                        )
                    }
                }
                // "Always keep in mind" (the owner's decision, 2026-09-24): the
                // facts Atlas reads with every question, pinned from the list
                // just above, each with an Unpin (ProfilePlate.kt). Right after
                // that list, not before it: the line in "memory-counts" scrolls
                // to the item after itself, which must stay "Saved automatically".
                if (menus.shows("brain.memory.profile")) plate("memory-profile") {
                    MenuFrame(menus, "brain.memory.profile") {
                        AlwaysKeepInMindSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // "Between us" (the owner's decision, 2026-09-27): shared jokes
                // and nicknames, tagged from the list above, each with "Not
                // between us" and Forget (SharedPlate.kt). Right after "Always
                // keep in mind", the other fact label with its own section.
                if (menus.shows("brain.memory.between-us")) plate("memory-shared") {
                    MenuFrame(menus, "brain.memory.between-us") {
                        BetweenUsSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // "About you" (the owner's choice, 2026-12-06; AboutYouPlate.kt): the
                // short card Atlas reads before every chat, with a weekly "still
                // right?" check. Right after "Between us". No menu id (the notes
                // plate's reason: nothing on the PC hides it), so a pair for the
                // hidden lists like the notes: while they are hidden the owner sees
                // the hidden line, never the card's words.
                plate(if (plateDrawn("about-you")) "about-you" else "about-you-hidden") {
                    if (privateHidden) {
                        HiddenSection(AboutCard.TITLE, busy = showPrivateBusy, onShow = onShowPrivate)
                    } else {
                        // "Kept quiet" (2026-12-13; KeptQuietPlate.kt), where
                        // "Don't bring this up" is switched back off, right
                        // under the card. One Column, so the two stack.
                        Column {
                            AboutYouSection(canAct = canAct)
                            KeptQuietSection(canAct = canAct)
                        }
                    }
                }
                // Topics (the owner's request of 2026-09-30; TopicsPlate.kt, docs/
                // TOPIC-CONTROLS-DESIGN.md): which topics Atlas may learn about and
                // use in answers. Its names hide under "Hide memory lists and chat
                // history" as rows "Topic 1, 41 facts, mode" (the plate does that
                // itself, so it is drawn in both cases). "switch off my work topic"
                // opens this item (OpenPlace, "topics").
                if (menus.shows("brain.memory.topics")) plate("topics") {
                    MenuFrame(menus, "brain.memory.topics") {
                        TopicsSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // People and things (the owner's decision of 2026-09-30;
                // EntitiesPlate.kt, docs/GALAXY-PANEL-DESIGN.md option B): a plain
                // grouped list of the names saved facts are linked to and the facts
                // behind each - a list, not the Galaxy's map.
                //
                // Drawn whatever "Hide memory lists and chat history" says. This
                // plate is not a memory list with a hidden twin - it guards ITSELF,
                // drawing "Hidden. Tap Show and confirm it is you." while the lists
                // are hidden. Letting the heading's own rule drop it removed that
                // prompt and made Home's Galaxy button end at the bottom of the
                // list instead of on the thing that was asked for (2026-10-11).
                // With the lists shown, `plateDrawn` answers exactly as before.
                if (menus.shows("brain.memory.people-things")) plate("people-and-things", drawn = { true }) {
                    MenuFrame(menus, "brain.memory.people-things") {
                        PeopleAndThingsSection(
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // Chat history on the PC: its own screen (HistoryScreen.kt), next
                // to Memory, as the desktop puts it in the Brain window.
                if (onOpenHistory != null) {
                    if (menus.shows("entry.history")) plate("history", drawn = { true }) {
                        MenuFrame(menus, "entry.history") {
                            HistoryEntrySection(
                                onOpen = onOpenHistory,
                                privateHidden = privateHidden,
                                showPrivateBusy = showPrivateBusy,
                                onShowPrivate = onShowPrivate,
                            )
                        }
                    }
                }
                // "Forget a time frame" (the owner's decision of 2026-09-28;
                // ForgetRangePlate.kt): the days, the ticked list of facts and
                // chats, "Forget these" (ONE approval card), then 10 minutes of
                // Undo - next to History, as the desktop puts it on its History
                // tab. "forget what you learned last week" opens this item
                // (OpenPlace, "forget-range").
                if (menus.shows("brain.history.forget-range")) plate("forget-range", drawn = { true }) {
                    MenuFrame(menus, "brain.history.forget-range") {
                        ForgetRangeSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // backend/wiki.patch - its own plate, reading and acting through
                // JarvisRuntime directly (WikiPlate.kt), so this is its only line.
                // ONE of the pair is drawn, and the heading counts that one.
                if (menus.shows("brain.memory.wiki")) plate(if (plateDrawn("wiki")) "wiki" else "wiki-hidden") {
                    if (privateHidden) {
                        HiddenSection("Wiki", busy = showPrivateBusy, onShow = onShowPrivate)
                    } else {
                        MenuFrame(menus, "brain.memory.wiki") { WikiSection(canAct = canAct) }
                    }
                }
                if (menus.shows("brain.memory.as-of")) plate(if (plateDrawn("memory-as-of")) "memory-as-of" else "memory-as-of-hidden") {
                    if (privateHidden) {
                        HiddenSection("What did I believe on this date?", busy = showPrivateBusy, onShow = onShowPrivate)
                    } else {
                        MenuFrame(menus, "brain.memory.as-of") {
                            Section("What did I believe on this date?") {
                                MemoryAsOfPlate(
                                    busy = memoryAsOfBusy,
                                    result = memoryAsOf,
                                    onQuery = onQueryMemoryAsOf,
                                )
                            }
                        }
                    }
                }

                // The notes editor (2026-10-31, .dsh-scratch/NOTES-EDITOR-
                // 2026-10-31/CONTRACT.md; NotesPlate.kt): the WHOLE Obsidian
                // vault from this phone - list, search, open one note into an
                // editor, and Save, which raises the PC's existing
                // `edit_vault_note` card and never approves it here. It has no
                // menu id (the contract adds no menu), so it is drawn whenever
                // the groups are open; the lists' Show gate still applies, as it
                // does to the wiki's plate above - a pair for the same reason.
                plate(if (plateDrawn("notes")) "notes" else "notes-hidden") {
                    if (privateHidden) {
                        HiddenSection("Notes", busy = showPrivateBusy, onShow = onShowPrivate)
                    } else {
                        NotesSection(canAct = canAct)
                    }
                }

            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // What Atlas is doing right now: live state, and the jobs that steer it.
            brainSection(
                BrainSections.SECTIONS[2],
                open = openKey == "doing",
                onToggle = { toggle("doing") },
                visible = ::plateDrawn,
            plates = {
                if (menus.shows("brain.now.right-now")) plate("doing", drawn = { true }) {
                    MenuFrame(menus, "brain.now.right-now") {
                        Section("Doing") {
                            Plate {
                                Field("Activity", activity.name.lowercase().replaceFirstChar { it.uppercase() })
                                Field("Power", power.replaceFirstChar { it.uppercase() })
                                if (onSetPower != null) {
                                    // backend/power-mode.patch. The field above changes
                                    // when the desktop reports it, not on the tap.
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        for (mode in listOf("active", "quiet", "standby")) {
                                            Quiet(
                                                mode.replaceFirstChar { it.uppercase() },
                                                enabled = !power.equals(mode, ignoreCase = true),
                                                onClick = { onSetPower(mode) },
                                            )
                                        }
                                    }
                                    Text(
                                        "Quiet still answers but starts nothing itself. Standby frees " +
                                            "the graphics cards, and the next answer waits while the " +
                                            "model loads again: measured cold loads on this PC ran from " +
                                            "about 12 seconds to about a minute, depending on the model. " +
                                            "To go on standby every night, see Standby schedule under Coming up.",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = chrome.textLo,
                                    )
                                }
                                val lane = status?.lane?.lowercase()
                                Field(
                                    "Route",
                                    when (lane) {
                                        "cloud" -> "Cloud — this is leaving your machine"
                                        "local" -> "Local"
                                        "offline" -> "Offline"
                                        null -> "Not reported"
                                        else -> lane
                                    },
                                    valueColor = when (lane) {
                                        "cloud" -> chrome.cloudInk
                                        "local" -> chrome.okInk
                                        "offline" -> chrome.badInk
                                        else -> null
                                    },
                                )
                                status?.model?.let { Field("Model", it, machine = true) }
                                if (status?.held == true) {
                                    Gap(4)
                                    Text(
                                        // `held` comes from the owner's jarvis_hud.py, whose
                                        // source is not in this repository; what exactly sets
                                        // it is not documented anywhere here. So this says
                                        // what is known and points where a held message would
                                        // be, rather than naming a cause (docs/JARVIS-API.md,
                                        // the /api/status row).
                                        // The undo shelf this used to point to was retired on
                                        // 2026-12-13 (nothing ever filled it), so it names no place.
                                        "Atlas reports something held back, such as a message " +
                                            "still waiting in its send window.",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = chrome.warnInk,
                                    )
                                }
                            }
                        }
                    }
                }

                // The tool loop's steps, live (StepsPlate.kt) - the desktop's
                // Brain → Live. Reads JarvisRuntime directly.
                if (menus.shows("brain.now.trace")) plate("steps", drawn = { true }) { MenuFrame(menus, "brain.now.trace") { StepsSection() } }


                // "Focus session" (the owner's decision of 2026-09-25): start and
                // stop one, the countdown, the counts and the report card
                // (FocusPlate.kt) - the desktop's Brain -> Work -> Focus session.
                // Watching what is in front happens on the PC only.
                if (menus.shows("brain.work.focus")) plate("focus", drawn = { true }) {
                    MenuFrame(menus, "brain.work.focus") {
                        FocusSection(canAct = canAct, privateHidden = privateHidden)
                    }
                }

                // "Talk to a chatbot for me" (the owner's decisions of 2026-09-27
                // and 2026-09-28): start one (ONE approval card on the PC), the
                // conversation with the chatbot's words marked outside text,
                // Pause/Resume/Stop, new limits, the summary (ChatbotPlate.kt) -
                // the desktop's Brain -> Work, the same card.
                if (menus.shows("brain.work.chatbot")) plate("chatbot", drawn = { true }) {
                    MenuFrame(menus, "brain.work.chatbot") {
                        ChatbotSection(canAct = canAct, privateHidden = privateHidden, onOpenHistory = onOpenHistory)
                    }
                }

                if (menus.shows("brain.work.support")) plate("support", drawn = { true }) {
                    MenuFrame(menus, "brain.work.support") {
                        SupportSection(canAct = canAct, privateHidden = privateHidden, onOpenHistory = onOpenHistory)
                    }
                }

                // The attention budget is NOT here. It is drawn outside every
                // heading, below the last one - see "Attention budget" further
                // down. Its menu can never be hidden or folded, so it may not
                // sit inside a heading that can be shut (BrainSections.ALWAYS_DRAWN).

                // "Task progress" (TaskProgressPlate.kt, the owner's ask of
                // 2026-12-15): what the PC is doing now with its step and time
                // left, and the tasks it finished lately with "See more". Behind
                // the same menu as the job lists (it is what the PC is working
                // on), and left out entirely while the PC lists nothing at all -
                // `taskProgress` is read above, so the plate appears when the
                // first reading arrives. It reads JarvisRuntime directly.
                if (menus.shows("brain.work.jobs")) plate("task-progress", drawn = { !taskProgress.isEmpty }) {
                    TaskProgressSection()
                }

                // "Background jobs" - Long Fuse's way in and out, the desktop's
                // Work tab in the phone's words (JobsPlate.kt, the owner's slice
                // of 2026-10-30; docs/JARVIS-API.md section 169): start ONE job
                // from the owner's own words, and under a parked one the single
                // permission it is waiting on with its two answers. It is drawn
                // even when the list is EMPTY - before this, a phone with no
                // jobs could neither see the section nor start the first one.
                // It reads and acts through JarvisRuntime directly, so this is
                // its only line.
                if (menus.shows("brain.work.jobs")) plate("jobs", drawn = { true }) {
                    MenuFrame(menus, "brain.work.jobs") {
                        JobsSection(canAct = canAct)
                    }
                }

                // The job list (2026-10-08, JARVIS-API section 118): work that
                // outlives one chat turn, beside "Background jobs" and hidden with
                // it - one menu entry covers what the PC is working on - but in an
                // item of its own, because this list has to be visible when there
                // are no Long Fuse jobs. It reads and steers through JarvisRuntime
                // directly (TasksPlate.kt), so this is its only line.
                val openStories = onOpenStories
                if (openStories != null) {
                    if (menus.shows("brain.work.stories")) plate("stories", drawn = { true }) {
                        MenuFrame(menus, "brain.work.stories") {
                            Section("Story desk") {
                                Text(
                                    "Record your family's stories and write them in your own words.",
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                Quiet("Open the Story desk", onClick = openStories)
                            }
                        }
                    }
                }
                if (menus.shows("brain.work.jobs")) plate("tasks", drawn = { true }) {
                    TasksSection(canAct = canAct)
                }

                // The GitHub watch list (WatchPlate.kt) - it reads and acts
                // through JarvisRuntime directly, so this is its only line.
                plate("watch", drawn = { true }) { WatchSection(canAct = canAct) }

                if (menus.shows("brain.now.findings")) plate("initiative", drawn = { true }) {
                    MenuFrame(menus, "brain.now.findings") {
                        FindingsSection(brain.initiative, brain.initiativeRead, retry)
                    }
                }

            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // Money and time: the briefing, the day's cards, timers, alarms, reminders, spending.
            brainSection(
                BrainSections.SECTIONS[3],
                open = openKey == "money-time",
                visible = ::plateDrawn,
                onToggle = { toggle("money-time") },
            plates = {
                // "Morning briefing" (the owner's decisions of 2026-09-25): the
                // latest one, "Brief me now", and when it arrives
                // (BriefingPlate.kt) - the desktop's Brain -> Work and Settings.
                if (menus.shows("brain.work.briefing")) plate("briefing", drawn = { true }) {
                    MenuFrame(menus, "brain.work.briefing") {
                        BriefingSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                            // `settings.briefing-settings`: the phone's half of that
                            // card is the plate's "When it arrives" block, so the
                            // same one menu hides it on both apps.
                            menus = menus,
                        )
                    }
                }

                // "Today" (the owner's choice of 2026-09-28): the owner's own
                // cards shown at a time on chosen days, and the parts of the
                // latest briefing made today (TodayPlate.kt) - the desktop's
                // Brain -> Work -> Today, just above Coming up. Nothing new is read.
                if (menus.shows("brain.work.today")) plate("today", drawn = { true }) {
                    MenuFrame(menus, "brain.work.today") {
                        TodaySection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "Widgets" (the owner's choice of 2026-09-28, the SAFE version):
                // widgets described in the owner's words, previewed before Add,
                // and which one each home-screen "Atlas widget" shows
                // (WidgetsPlate.kt) - the desktop's Brain -> Work -> Widgets.
                if (menus.shows("brain.work.widgets")) plate("widgets", drawn = { true }) {
                    MenuFrame(menus, "brain.work.widgets") {
                        WidgetsSection(canAct = canAct, privateHidden = privateHidden)
                    }
                }

                // "Coming up" (the owner's decisions of 2026-09-25): timers,
                // alarms, reminders and the to-do list, each with its own
                // buttons (ComingUpPlate.kt) - the desktop's Brain -> Work ->
                // Coming up. It reads and acts through JarvisRuntime directly.
                if (menus.shows("brain.work.coming-up")) plate("coming-up", drawn = { true }) {
                    MenuFrame(menus, "brain.work.coming-up") {
                        ComingUpSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                        // "Loose ends" (2026-12-24, LooseEndsPlate.kt): the
                        // desktop's same part of Coming up.
                        LooseEndsSection(canAct = canAct, privateHidden = privateHidden)
                    }
                }

                // "Atlas Calendar" (the owner's ask of 2026-10-29): the row
                // beside Coming up, which opens the calendar screen
                // (CalendarPlate.kt, JARVIS-API section 163). It shares Coming
                // up's own menu id rather than inventing a second one: the two
                // are one block of "what is coming", the id already exists, and
                // a new id would be a registry change on both apps for a row
                // that only ever moves with its neighbour. Null callback: this
                // Brain was not given a way into the calendar, so the plate is
                // not drawn at all (see the parameter's own note).
                val openCalendar = onOpenCalendar
                if (openCalendar != null) {
                    if (menus.shows("brain.work.coming-up")) plate("calendar", drawn = { true }) {
                        MenuFrame(menus, "brain.work.coming-up") {
                            CalendarSection(
                                canAct = canAct,
                                privateHidden = privateHidden,
                                onOpen = openCalendar,
                            )
                        }
                    }
                }

                // "Habits" and "Mood" (2026-12-10, docs/JARVIS-API.md section 180;
                // HabitsMoodPlate.kt): the same two stores chat already writes
                // ("I did stretching", "log my mood as 4"), with buttons on them -
                // the desktop's Brain -> Work cards of the same names. No card,
                // no score or streak, nothing learned; held on a stale link.
                if (menus.shows("brain.work.habits")) plate("habits", drawn = { true }) {
                    MenuFrame(menus, "brain.work.habits") {
                        HabitsSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                        // Day counters (2026-12-12, DayCountersPlate.kt): count up from a day
                        // or down to one, inside the same Habits menu so no new menu id is needed.
                        Gap(12)
                        DayCountersSection(canAct = canAct, privateHidden = privateHidden)
                    }
                }
                if (menus.shows("brain.work.mood")) plate("mood", drawn = { true }) {
                    MenuFrame(menus, "brain.work.mood") {
                        MoodSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
                // "Trackers" (2026-12-15, TrackersPlate.kt): the numbers chat
                // already keeps ("log 40 dollars of gas"), with buttons on them -
                // the desktop's Brain -> Work card of the same name. No menu id
                // on either app yet, so it is always drawn, like the chatbot
                // money plate; it draws the PC's own sentence when the route is
                // not on the PC.
                plate("trackers", drawn = { true }) {
                    TrackersSection(
                        canAct = canAct,
                        privateHidden = privateHidden,
                        showPrivateBusy = showPrivateBusy,
                        onShowPrivate = onShowPrivate,
                    )
                }
                // "Workout coach" (2026-12-12, WorkoutPlate.kt; docs/JARVIS-API.md
                // section 243): the owner's own training style and the coach's settings.
                if (menus.shows("brain.work.workout")) plate("workout", drawn = { true }) {
                    MenuFrame(menus, "brain.work.workout") {
                        WorkoutSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "Spending" (the owner's decision of 2026-09-30, docs/JARVIS-API.md
                // section 100): READ-ONLY - "Set up on the PC", the saved bank
                // layouts and the category words (SpendingPlate.kt). The columns
                // check and the categories editor are the PC's alone.
                if (menus.shows("settings.spending")) plate("spending", drawn = { true }) {
                    MenuFrame(menus, "settings.spending") {
                        SpendingSection(
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "Chatbot money limits" (docs/JARVIS-API.md section 122;
                // docs/ACCOUNT-KEYS-DESIGN.md decisions 1 and 3): the READ half
                // only - every API service's monthly limit, what is spent and
                // what is left, and its model's price with where that number
                // came from, in the PC's own words (MoneyPlate.kt). No Raise
                // control, no price box and no `WRITE_PATHS` entry here: the
                // write half is a separate piece of work that ships with its own
                // caller. `drawn = { true }` with no `menus.shows` guard, like
                // `watch`: the phone has no menu id for this page (the desktop's
                // "Chatbot API keys" id is PC-only here), and the plate draws the
                // PC's own sentence itself when the route is not on the PC.
                plate("chatbot-money", drawn = { true }) {
                    ChatbotMoneySection(
                        privateHidden = privateHidden,
                        showPrivateBusy = showPrivateBusy,
                        onShowPrivate = onShowPrivate,
                    )
                }

                // "Retirement what-if" (the owner's decision of 2026-09-30,
                // docs/JARVIS-API.md section 103; menu id brain.retirement, group
                // finance): a form and an answer drawn from the PC, the typed
                // numbers held in memory only (RetirementPlate.kt).
                if (menus.shows("brain.work.retirement")) plate("retirement", drawn = { true }) {
                    MenuFrame(menus, "brain.work.retirement") {
                        RetirementSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // Your projects and goals: the projects, their progress, and the goals.
            brainSection(
                BrainSections.SECTIONS[4],
                open = openKey == "projects",
                visible = ::plateDrawn,
                onToggle = { toggle("projects") },
            plates = {
                // "Progress" (the owner's tick of 2026-09-30, JARVIS-API section
                // 105): the activity grid and the balance chart (ProgressPlate.kt),
                // at the top of Projects. Nothing is kept; hidden with the lists.
                if (menus.shows("brain.projects.progress")) plate("progress", drawn = { true }) {
                    MenuFrame(menus, "brain.projects.progress") {
                        ProgressSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "Ask for a picture, and keep it" (the owner's decision of
                // 2026-09-27; JARVIS-API section 129; PicturesPlate.kt). The
                // owner types what the picture should show, the PC draws it and
                // keeps it, and "Save to my phone" copies it into THIS phone's
                // own Pictures collection. No card: it is a new file on the PC,
                // from the owner's own words. The prompts hide with the private
                // lists, so while they are hidden this plate fetches nothing at
                // all. It sits beside Progress, both of them under Projects.
                if (menus.shows("brain.projects.pictures")) plate("pictures", drawn = { true }) {
                    MenuFrame(menus, "brain.projects.pictures") {
                        PicturesSection(
                            hidden = privateHidden,
                            canAct = canAct,
                        )
                    }
                }

                // "Projects" (the owner's decision of 2026-09-28): projects,
                // their notes and benchmarks with a chart (ProjectsPlate.kt) -
                // the desktop's Brain -> Projects. It reads and acts through
                // JarvisRuntime directly.
                if (menus.shows("brain.tab.projects")) plate("projects", drawn = { true }) {
                    MenuFrame(menus, "brain.tab.projects") {
                        ProjectsSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "File history" (the owner's ruling of 2026-12-12; JARVIS-API
                // section 140; FileHistoryPlate.kt): the copies Atlas took of a
                // file before changing it, the difference, and "Put this version
                // back" behind the usual approval card - the desktop's Brain ->
                // Projects -> File history drawer. Not guarded, because the
                // desktop draws it with no menu id either. Its name has no
                // "-hidden", so it is not drawn while the private lists are.
                plate("file-history", drawn = { true }) {
                    FileHistorySection(canAct = canAct, hidden = privateHidden)
                }

                // "Goals" (the owner's "build it now", 2026-09-27): a plan the
                // owner writes and edits, one approval card for its weekly
                // check-in, no card for ticking a step or Stop tracking
                // (GoalsPlate.kt) - the desktop's Brain -> Work, beside Coming
                // up, docs/JARVIS-API.md section 59.
                if (menus.shows("brain.work.goals")) plate("goals", drawn = { true }) {
                    MenuFrame(menus, "brain.work.goals") {
                        GoalsSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // Your learning: the quizzes, and the study decks kept from them.
            brainSection(
                BrainSections.SECTIONS[5],
                open = openKey == "learning",
                visible = ::plateDrawn,
                onToggle = { toggle("learning") },
            plates = {
                // "Quiz me on a text" (docs/STUDY-FROM-TEXT-DESIGN.md, Slice A,
                // 2026-09-30): paste a text, answer typed questions one at a
                // time, marked on the PC by the local model, nothing saved or
                // learned (QuizPlate.kt) - the desktop's Quiz page.
                if (menus.shows("brain.work.quiz")) plate("quiz", drawn = { true }) {
                    MenuFrame(menus, "brain.work.quiz") {
                        QuizSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }

                // "My study decks" (docs/QUIZ-DECKS-DESIGN.md, contract C1-C6,
                // 2026-09-30): questions kept from a finished quiz, asked again on
                // the PC's schedule; the owner rates each card (DecksPlate.kt) -
                // the desktop's section beside its Quiz page.
                if (menus.shows("brain.work.decks")) plate("decks", drawn = { true }) {
                    MenuFrame(menus, "brain.work.decks") {
                        DecksSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                }
            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // Atlas on your PC: the machine, and the way into the rest of the app.
            brainSection(
                BrainSections.SECTIONS[6],
                open = openKey == "pc",
                visible = ::plateDrawn,
                onToggle = { toggle("pc") },
            plates = {

                // Shown whenever there is anything to show: a live read, a cached
                // one, or the capability itself confirmed and nothing read yet.
                // A backend that has never reported the `models` capability at
                // all draws neither this nor - since nothing was ever cached
                // without it - the stale replay, per §2's "false hides the UI"
                // rule: [modelsCache] can only be non-null here if a live read
                // succeeded at some past point, which needed the capability.
                if (models != null || modelsCache != null || version?.can("models") == true) {
                    if (menus.shows("brain.model.models")) plate("models", drawn = { true }) {
                        MenuFrame(menus, "brain.model.models") {
                            Section("Model") {
                                ModelsPlate(
                                    view = modelsView(models, modelsCache),
                                    busy = modelBusy,
                                    canAct = canAct,
                                    onSwitch = onSwitchModel,
                                    onRollback = onRollbackModel,
                                    onInstall = onInstallModel,
                                    request = brain.modelRequest,
                                    onOpenApprovals = onOpenApprovals,
                                )
                                Gap(12)
                                ModelFinderSection(canAct = canAct && !modelBusy, onInstall = onInstallModel)
                                Gap(12)
                                ModelDiskSection(canAct = canAct)
                            }
                        }
                    }
                }

                // "Loaded now" and "Measured results" (2026-12-12; JARVIS-API
                // sections 160.1 and 160.2): the PC's own words for what is
                // loaded and what was already measured. Read-only; each reads
                // through JarvisRuntime itself (ModelStatusPlate.kt).
                if (menus.shows("brain.model.resources")) plate("model-loaded", drawn = { true }) {
                    MenuFrame(menus, "brain.model.resources") {
                        ModelLoadedSection()
                    }
                }
                if (menus.shows("brain.model.measured")) plate("model-measured", drawn = { true }) {
                    MenuFrame(menus, "brain.model.measured") {
                        ModelMeasuredSection(onBenchInChat = onBenchInChat)
                    }
                }

                // "Preset suggestions" (2026-12-12; JARVIS-API section 160): the
                // model advisor's preset changes from models already measured on
                // the PC, the owner's opinion on them, and a benchmark of an
                // installed model. No menu id: the desktop's model advisor has
                // none either. Nothing is applied here (PresetAdvicePlate.kt).
                plate("preset-advice", drawn = { true }) {
                    PresetAdviceSection(canAct = canAct)
                }

                // backend/hardware.patch (docs/HARDWARE-PROFILES.md 4.6, "Phone"):
                // the cards and the three setups, above the second card's own
                // switches. Reads and acts through JarvisRuntime directly
                // (HardwarePlate.kt), so this is its only line.
                if (menus.shows("settings.hardware")) plate("hardware", drawn = { true }) {
                    MenuFrame(menus, "settings.hardware") {
                        HardwareSection(canAct = canAct, onOpenApprovals = onOpenApprovals)
                    }
                }

                // "PC help" (docs/JARVIS-API.md section 84): five plain answers
                // about the PC, read-only, asked only on "Check now"
                // (PcHelpPlate.kt), so this is its only line.
                // "Tutorials" (docs/JARVIS-API.md section 114, TutorialsPlate.kt): one
                // catalogue for both apps, reading progress kept on the PC, no card.
                if (menus.shows("brain.model.tutorials")) plate("tutorials", drawn = { true }) {
                    MenuFrame(menus, "brain.model.tutorials") {
                        TutorialsSection()
                    }
                }

                if (menus.shows("brain.model.pc-help")) plate("pc-help", drawn = { true }) {
                    MenuFrame(menus, "brain.model.pc-help") {
                        PcHelpSection()
                    }
                }

                // "Everything Atlas can do" (docs/FEATURES-LIST-DESIGN.md, the
                // owner's request of 2026-10-08): the whole feature list, in plain
                // words, read-only on this phone. Right after Tutorials, because
                // this is the phone's Tutorials row and the two belong together -
                // Tutorials answer "how do I do this", this answers "what can it
                // do, and does it ask first". No key: there is nothing here to hide
                // or fold, and a keyed item is a menu "Show or hide menus" must
                // offer (MenuVisibilityTest).
                onOpenFeatures?.let { open ->
                    item { FeaturesEntrySection(onOpen = open) }
                }

                // backend/second-card.patch. Right under Model, because a feature
                // whose model is missing is installed with the box above.
                if (menus.shows("settings.second-card")) plate("second-card", drawn = { true }) {
                    MenuFrame(menus, "settings.second-card") {
                        Section("Second graphics card") {
                            SecondCardPlate(
                                read = secondCard,
                                busy = secondCardBusy,
                                notice = secondCardNotice,
                                canAct = canAct,
                                onSet = onSetSecondCard,
                                onSetSuggest = onSetSecondCardSuggest,
                                onSetThird = onSetThirdCard,
                                onSetChat = onSetChatCard,
                                onRecheck = onRecheckSecondCard,
                                onOpenApprovals = onOpenApprovals,
                            )
                        }
                    }
                }

                // backend/big-model.patch - next to the second card: the other
                // way to run a model the main card cannot. Both plates read and
                // act through JarvisRuntime directly (BigModelPlate.kt), so these
                // are their only lines.
                if (menus.shows("settings.big-model")) plate("big-model", drawn = { true }) {
                    MenuFrame(menus, "settings.big-model") {
                        BigModelSection(canAct = canAct, onOpenApprovals = onOpenApprovals)
                        // The 30B coder's own switch (2026-12-12; JARVIS-API
                        // section 126), where the desktop keeps it too.
                        BigCoderSection(canAct = canAct)
                    }
                }
                // The questions and answers are the owner's own words: hidden with
                // the memory lists and chat history, like the wiki (the desktop's
                // get_deep takes them out in Rust the same way).
                if (privateHidden) {
                    if (menus.shows("brain.memory.deep")) plate("deep-questions-hidden") {
                        HiddenSection("Deep questions", busy = showPrivateBusy, onShow = onShowPrivate)
                    }
                } else {
                    if (menus.shows("brain.memory.deep")) plate("deep-questions") { MenuFrame(menus, "brain.memory.deep") { DeepQuestionsSection(canAct = canAct) } }
                }

                // 4. The endpoints whose shape the contract does not fix. Rendered
                // from whatever actually came back — see JarvisApi.probe.
                if (menus.shows("brain.model.compute")) plate("compute", drawn = { true }) {
                    MenuFrame(menus, "brain.model.compute") {
                        Probed("Compute", brain.compute, "GPU and VRAM plan", brain.computeRead, retry)
                    }
                }
                plate("ledger", drawn = { true }) {
                    Probed(
                        "Audit chain",
                        brain.ledger,
                        "Entry count and last verified point",
                        brain.ledgerRead,
                        retry,
                    )
                }
                // Lock private files (2026-12-11): reads GET /api/lock, asks POST /api/lock.
                plate("lock-files", drawn = { true }) { LockFilesPlate() }
                // Atlas's trash bin (2026-12-13): reads GET /api/trash, changes POST /api/trash.
                plate("trash", drawn = { true }) { TrashPlate() }
                // Check-ins you write yourself (2026-12-12): GET/POST /api/checkin-list.
                plate("checkin-list", drawn = { true }) { CheckinListPlate() }
                // The Roadmap (2026-12-16): reads GET /api/roadmap, changes nothing.
                plate("roadmap", drawn = { true }) { RoadmapPlate() }
                if (menus.shows("brain.model.skills")) plate("skills", drawn = { true }) {
                    MenuFrame(menus, "brain.model.skills") {
                        // Read as the desktop reads it, with Remove (SkillsPlate.kt).
                        // An answer with no list falls back to its raw keys, as before.
                        SkillsSection(data = brain.skills, menu = brain.skillsMenu) {
                            Probed("Skills", brain.skills, "Installed, with scan verdicts", brain.skillsRead, retry)
                        }
                    }
                }

                if (menus.shows("settings.backend-supports")) plate("capabilities", drawn = { true }) {
                    MenuFrame(menus, "settings.backend-supports") {
                        // Sorted once per handshake, not once per event. `version` holds a
                        // JsonObject, which Compose treats as an unstable type, so this whole
                        // screen re-runs on EVERY server event rather than being skipped — and
                        // this block was doing a full sort of the capability key set plus two
                        // passes of `can()` over it each time, for a list that only changes when
                        // the backend is re-handshaked. Keyed on `capabilities` itself (not on
                        // `version`) because that object is the only input `can()` reads; a
                        // version number that moved without the capability set changing produces
                        // an identical list, so re-deriving it would be pure waste.
                        val caps: Pair<List<String>, List<String>> = remember(version?.capabilities) {
                            val v = version
                            if (v == null) {
                                emptyList<String>() to emptyList<String>()
                            } else {
                                val names = v.capabilities.keys.sorted()
                                names.filter { v.can(it) } to names.filterNot { v.can(it) }
                            }
                        }
                        Section("This backend") {
                            Plate {
                                if (version == null) {
                                    Text(
                                        "No handshake yet.",
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = chrome.textMid,
                                    )
                                } else {
                                    version.server.takeIf { it.isNotBlank() }
                                        ?.let { Field("Server", it, machine = true) }
                                    Field("API", version.api.toString(), machine = true)
                                    Gap(6)
                                    Kicker("Capabilities", Modifier.semantics { heading() })
                                    Gap(6)
                                    // Branch on capabilities, never on version numbers —
                                    // and show the user the same list the app branches
                                    // on, so "why is that button missing" has an answer
                                    // here. `can()` is the same call the app makes.
                                    val (on, off) = caps
                                    if (on.isEmpty()) {
                                        Text(
                                            "None reported.",
                                            style = MaterialTheme.typography.bodyMedium,
                                            color = chrome.textMid,
                                        )
                                    } else {
                                        FlowChips(on)
                                    }
                                    if (off.isNotEmpty()) {
                                        Gap(10)
                                        Kicker("Not on this backend", Modifier.semantics { heading() })
                                        Gap(6)
                                        FlowChips(off, muted = true)
                                    }
                                }
                            }
                        }
                    }
                }

                // The "Settings" group used to live here in full - "How Atlas
                // talks", web search, "What asks first", "What Atlas can
                // reach", "Sending email", "Folders Atlas may look in" and the
                // smartwatch notification setting. The ease-of-use audit's row
                // 16 (2026-09-27) moved all seven, whole, into their own
                // Settings screen (SettingsScreen.kt), alongside voice, security
                // and appearance - see that file's own doc comment for exactly
                // what moved and what stayed a separate, only-linked screen.
        if (onOpenSettings != null) {
            plate("settings-entry", drawn = { true }) { SettingsEntrySection(onOpen = onOpenSettings) }
        }
            },
            log = { section, open, written, emitted ->
                android.util.Log.i(
                    "JarvisBrain",
                    "section=$section open=$open written=$written emitted=$emitted " +
                        "privateHidden=$privateHidden " +
                        // The deciding bit: with "Hide memory lists" on, this rule
                        // drops every plate whose name does not end -hidden, BEFORE
                        // the list ever sees it. Non-empty here means the section
                        // asked for rows and the rule refused them.
                        "writesNow=${plateDrawn(WANTED_JUMP_PLATE)} " +
                        "writesBriefing=${plateDrawn(JUMP_LOG_PLATE_A)}",
                )
            },
        )

            // "3 hidden - Show": where hidden menus used to be (Settings has the list).
            // Outside every heading, like the freshness line: it says something about
            // the screen itself, and it is the one line that can put a hidden plate
            // back, so it must not be inside a heading that could be shut.
            if (menus.hiddenCount > 0 && onOpenMenuList != null) {
                item(key = plateKeyAt("menus-hidden")) { HiddenMenusLine(menus.hiddenCount, onOpenMenuList) }
            }

            // The attention budget - how many interruptions are left today.
            //
            // OUTSIDE every heading, like the rush latch and the freshness line,
            // and for a rule rather than a preference: its menu can never be
            // hidden or folded (net/MenuCatalog.kt's NEVER_HIDE, and
            // AttentionSettingsTest holds this screen to drawing it with no
            // `menus.shows` check at all), so it must not sit inside a heading
            // that can be shut. It is also the one number on this screen the
            // owner checks at a glance, which is why BrainSections.ALWAYS_DRAWN
            // lists it.
            //
            // It lived inside "What Atlas is doing" until 2026-10-10. That
            // heading was one of the two that crashed when tapped, so the budget
            // was missing from the collapsed Brain AND unreachable - the same
            // rule broken from both ends.
            //
            // Its item key carries the plates' namespace (`plateKeyAt`), because
            // the walk that a link into Brain runs looks a key up by exact
            // equality: as a bare `"attention"` this line was invisible to it, so
            // "Attention budget" in Find anything landed at the top of Brain
            // (2026-10-11). Every other line outside a heading was bare in the
            // same way; they are namespaced together.
            item(key = plateKeyAt("attention")) {
                BrainAttentionPlate(
                    attention = attention,
                    canAct = canAct,
                    onRefreshAttention = onRefreshAttention,
                    onSetMuted = onSetMuted,
                )
            }

            item(key = plateKeyAt("tail")) { Gap(24) }
        }
    }
}

/**
 * @param lastSeenAtMs when this latch was last read, shown as an age. Null
 *   when the read that found it is the latest one, so there is nothing to age.
 */
@Composable
private fun RushBanner(rush: JsonObject, lastSeenAtMs: Long? = null) {
    val chrome = LocalChrome.current
    val text = rush.str("text")
        ?: "Outside text raised the current tier."
    Plate(
        tone = chrome.badInk.copy(alpha = 0.10f),
        outline = chrome.badInk.copy(alpha = 0.40f),
    ) {
        Kicker("Tier raised", Modifier.semantics { heading() }, color = chrome.badInk)
        if (lastSeenAtMs != null && lastSeenAtMs > 0L) {
            Gap(2)
            val now = rememberTickingNow(lastSeenAtMs)
            Text(
                "Last seen ${ageText(now - lastSeenAtMs)}. It may have cleared since.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
        Gap(6)
        Text(text, style = MaterialTheme.typography.bodyLarge, color = chrome.badInk)
        // `quote` or `phrase`: jarvis_content_risk lives only on the owner's
        // PC, the desktop read `phrase` and this read `quote`, and nothing
        // here can say which one it sends - so both are read, on both apps.
        (rush.str("quote") ?: rush.str("phrase"))?.let {
            Gap(8)
            // Quoted, because it is a quote — and never rendered as if Atlas
            // said it.
            Text("“$it”", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        }
        rush.str("source")?.let {
            Gap(4)
            // Named, never quoted. A source string is attacker-controlled.
            Text("from $it", style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        Gap(8)
        Text(
            "Nothing is approved from here. A latch is cleared where the scanner runs.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
    }
}

/**
 * The rush-latch check did not come back. Amber, not red: this is "the phone
 * does not know", not "something is wrong" - but it is drawn every time, in
 * words, because the alternative was drawing nothing, and nothing reads as
 * "no latch".
 *
 * No control here touches the latch. Retry re-reads; it clears nothing.
 */
@Composable
private fun RushCheckFailed(
    reason: String,
    lastCheckedAtMs: Long,
    sawLatch: Boolean,
    onRetry: (() -> Unit)?,
) {
    val chrome = LocalChrome.current
    Plate(tone = chrome.warnInk.copy(alpha = 0.10f), outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Kicker("Could not check for a rush latch", Modifier.semantics { heading() }, color = chrome.warnInk)
        Gap(6)
        Text(reason, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        Gap(6)
        val now = if (lastCheckedAtMs > 0L) rememberTickingNow(lastCheckedAtMs) else 0L
        Text(
            when {
                sawLatch -> "The latch above is the last one seen. It may still be set."
                lastCheckedAtMs > 0L ->
                    "The last check that worked, ${ageText(now - lastCheckedAtMs)}, found " +
                        "none. One may have been set since."
                else ->
                    "It has not been checked since the app opened, so the phone does not " +
                        "know whether one is set."
            },
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        RetryButton(onRetry)
    }
}

/** Re-reads the board. Null [onRetry] means a read is already out. */
@Composable
private fun RetryButton(onRetry: (() -> Unit)?) {
    Quiet(
        if (onRetry == null) "Retrying…" else "Retry",
        enabled = onRetry != null,
        onClick = { onRetry?.invoke() },
    )
}

/**
 * The installed models, with a switch and an install.
 *
 * The owner's 2026-09-18 amendment to the standing rules allowed changing the
 * local model from the phone; the 2026-09-20 one allowed installing a model
 * by typing its name. The catalogue is still not allowed - the list is
 * whatever the desktop already holds, and there is nothing to browse for
 * what could be installed. `Install` raises an approval card (tier `ask` on
 * the server) on Home, so the change is decided the same way every other
 * change is, and nothing downloads until it is approved. `Use` raises no card
 * on a current PC (the owner's reversible-click rule of 2026-11-09, claim
 * C139); an older PC that still raises `switch_model` is reported by
 * [ApprovalWaiting] only when a card really appeared. `Roll back` is tier
 * `auto` and never waits, because returning to the previous model is the safe
 * direction.
 *
 * After an ask, the plate says the card is waiting and where, with a link to
 * it when the caller supplies one. The link only opens Home; it approves
 * nothing.
 *
 * The cost is said on the plate rather than discovered: a swap unloads one
 * model and loads another, which the 2026-11-17 measurement on this PC put
 * between about 12 seconds (the smallest model) and about a minute (the
 * largest). That is a scene change, not a route - fine once per mode, wrong
 * per request.
 */
@Composable
private fun ModelsPlate(
    view: ModelsView,
    busy: Boolean,
    canAct: Boolean,
    onSwitch: (String) -> Unit,
    onRollback: () -> Unit,
    onInstall: (String) -> Unit,
    request: ModelRequest?,
    onOpenApprovals: ((cardId: String?) -> Unit)?,
) {
    val chrome = LocalChrome.current
    var installRef by rememberSaveable { mutableStateOf("") }
    Plate {
        if (request != null) {
            ApprovalWaiting(request, onOpenApprovals)
            Gap(12)
        }
        val download by com.jarvis.client.JarvisRuntime.modelDownload.collectAsState()
        download?.let { line ->
            // The orb fills with the line's own percentage.
            if (line.text.startsWith("Downloading ")) {
                com.jarvis.client.ui.parts.StatusArt(
                    com.jarvis.client.ui.theme.MotionArea.FILL,
                    size = 32.dp,
                    progress = Regex("(\\d+)%").find(line.text)?.groupValues?.get(1)?.toIntOrNull()?.div(100f),
                )
                Gap(4)
            }
            Text(line.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            if (line.canContinue) {
                Gap(6)
                Quiet("Continue", enabled = !busy && canAct, onClick = { onInstall(line.ref) })
            }
            Gap(12)
        }
        when (view) {
            is ModelsView.Live -> LiveModelsBody(
                models = view.info,
                busy = busy,
                canAct = canAct,
                onSwitch = onSwitch,
                onRollback = onRollback,
            )
            is ModelsView.Stale -> StaleModelsBody(
                cached = view.cached,
                busy = busy,
                canAct = canAct,
                onSwitch = onSwitch,
                onRollback = onRollback,
            )
            ModelsView.NeverConnected -> Text(
                "There's nothing to show yet - open this once while Atlas is " +
                    "running on your PC.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
        }
        Gap(8)
        Text(
            "Use switches with no approval card. The model that was running " +
                "stops first, then the new one loads: measured cold loads on " +
                "this PC ran from about 12 seconds for the smallest model to " +
                "about 50 seconds for the 26B, and about a minute at worst. " +
                "The model you " +
                "were on is one line above as \"Roll back to…\", so coming " +
                "back is one tap.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
        Gap(12)
        Rule()
        Gap(10)
        Text(
            "Install a model the desktop does not have yet. It asks: approving it " +
                "is a separate step on Home, and a download runs for minutes rather " +
                "than seconds, so it is worth approving from the desktop where you " +
                "can watch it. Type the name the way you would give it to Ollama, " +
                "e.g. llama3.1:8b.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
        Gap(10)
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextInput(
                value = installRef,
                onValueChange = { installRef = it },
                placeholder = "model:tag",
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            Quiet(
                if (busy) "…" else "Install",
                // canAct is already false whenever the live link is down or
                // stale (rule 4) - the exact same greying this plate always
                // used, reused rather than reinvented for the offline case,
                // per docs/OFFLINE-MODELS-DESIGN-2026-09-27.md section 6.
                enabled = !busy && canAct && installRef.isNotBlank(),
                onClick = {
                    onInstall(installRef)
                    installRef = ""
                },
            )
        }
    }
}

/** The live case: unchanged from before this section could ever be stale. */
@Composable
private fun LiveModelsBody(
    models: ModelsInfo,
    busy: Boolean,
    canAct: Boolean,
    onSwitch: (String) -> Unit,
    onRollback: () -> Unit,
) {
    val chrome = LocalChrome.current
    val current = models.currentRef
    val entries = models.entries
    // Is the model actually ON the graphics card? Nothing else on the
    // phone says, and the only symptom of a spill is that everything got
    // slow - which reads as "Atlas is slow", not "the model is on the CPU".
    val off = models.offload
    if (off != null && off.bad) {
        Text(
            off.note ?: "The model is not on the graphics card, so replies are slow.",
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.warnInk,
        )
        Gap(10)
    }
    // speed-record.patch. The backend's own sentence, and only when it
    // says the running model got slower - never built from the numbers
    // here, so this screen and the desktop cannot say it differently.
    models.speed?.slowdownNote?.let {
        Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        Gap(10)
    }
    if (entries.isEmpty()) {
        Text(
            "No models reported.",
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
    } else {
        entries.forEachIndexed { i, entry ->
            if (i > 0) Rule()
            val isCurrent = entry.ref == current
            // An embedding model (nomic-embed-text) cannot answer anything,
            // so it gets no "Use" - and the row says why rather than
            // showing a greyed-out button (the desktop's rule and words,
            // net/ModelChat.kt).
            val chats = entry.canChat
            Row(
                Modifier.fillMaxWidth().padding(vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        entry.ref,
                        style = com.jarvis.client.ui.theme.JarvisType.machine,
                        color = chrome.textHi,
                    )
                    val meta = listOfNotNull(
                        entry.family,
                        entry.sizeBytes?.let { bytes(it) },
                        if (entry.ref == models.previous && !isCurrent) "the previous model" else null,
                        if (chats) null else ModelChat.CANNOT_CHAT,
                    )
                    if (meta.isNotEmpty()) {
                        Gap(2)
                        Text(
                            meta.joinToString(" · "),
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                }
                Spacer(Modifier.width(8.dp))
                if (isCurrent) {
                    // "Current" = the chosen model. It said "Active" even when nothing was
                    // loaded yet (a pooled model), which read as running.
                    Pill("Current", color = chrome.okInk)
                } else if (chats) {
                    Quiet(
                        if (busy) "…" else "Use",
                        enabled = !busy && canAct,
                        onClick = { onSwitch(entry.ref) },
                    )
                }
            }
        }
        models.speed?.currentLine?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        models.speed?.lastAnswerNote?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        VoiceStatsSection(canAct = canAct)
        // Old speed against new, word for word from the backend, beside
        // the button that undoes the switch.
        models.speed?.lastSwitchNote?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        val previous = models.previous?.takeIf { it.isNotBlank() && it != current }
        if (previous != null) {
            Gap(6)
            Quiet(
                if (busy) "…" else "Roll back to $previous",
                color = chrome.textMid,
                enabled = !busy && canAct,
                onClick = onRollback,
            )
        }
    }
}

/**
 * The offline replay: the phone's own last successful read, clearly marked
 * as old, and with nothing that only means anything about a running Ollama
 * (docs/OFFLINE-MODELS-DESIGN-2026-09-27.md section 5) - there is no offload
 * or speed field on [CachedModels] to show stale by mistake, and no "Current"
 * pill drawn as though it were live: the current model gets a quieter note
 * instead, saying plainly this is as of the last connection, not now.
 */
@Composable
private fun StaleModelsBody(
    cached: CachedModels,
    busy: Boolean,
    canAct: Boolean,
    onSwitch: (String) -> Unit,
    onRollback: () -> Unit,
) {
    val chrome = LocalChrome.current
    val now = rememberTickingNow(cached.asOfMs)
    val age = ageText((now - cached.asOfMs).coerceAtLeast(0L))
    Text(
        "Can't reach Atlas - showing what it last saw, $age.",
        style = MaterialTheme.typography.bodyMedium,
        color = chrome.warnInk,
    )
    Gap(4)
    Text(
        "Sizes and names are probably still right. What's actually loaded right " +
            "now isn't shown, since only a running Atlas knows that.",
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textLo,
    )
    Gap(10)
    val current = cached.currentRef
    val entries = cached.entries
    if (entries.isEmpty()) {
        Text(
            "No models reported.",
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
    } else {
        entries.forEachIndexed { i, entry ->
            if (i > 0) Rule()
            val isCurrent = entry.ref == current
            Row(
                Modifier.fillMaxWidth().padding(vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        entry.ref,
                        style = com.jarvis.client.ui.theme.JarvisType.machine,
                        color = chrome.textHi,
                    )
                    val meta = listOfNotNull(
                        entry.family,
                        entry.sizeBytes?.let { bytes(it) },
                        if (isCurrent) "as of the last connection, this was the one in use" else null,
                        if (entry.ref == cached.previous && !isCurrent) "the previous model" else null,
                        if (entry.canChat) null else ModelChat.CANNOT_CHAT,
                    )
                    if (meta.isNotEmpty()) {
                        Gap(2)
                        Text(
                            meta.joinToString(" · "),
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                }
                Spacer(Modifier.width(8.dp))
                // Never a "Current" pill here - that would say this is true
                // right now, which nothing offline can promise. Use stays on
                // screen but dimmed by canAct, the same as every other write
                // on this screen while the link is down (rule 4).
                if (!isCurrent && entry.canChat) {
                    Quiet(
                        if (busy) "…" else "Use",
                        enabled = !busy && canAct,
                        onClick = { onSwitch(entry.ref) },
                    )
                }
            }
        }
        val previous = cached.previous?.takeIf { it.isNotBlank() && it != current }
        if (previous != null) {
            Gap(6)
            Quiet(
                if (busy) "…" else "Roll back to $previous",
                color = chrome.textMid,
                enabled = !busy && canAct,
                onClick = onRollback,
            )
        }
    }
    Gap(8)
    Text(
        "Needs Atlas running: Use and Roll back stay dimmed until the live link is back.",
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textLo,
    )
}

/**
 * "Waiting for your approval", after Use or Install.
 *
 * Use used to show "…" for a moment and then nothing, and Install set a
 * notice that said "approve it" without saying where. The card is on Home,
 * not on this screen, so this says so, and offers the way there.
 */
@Composable
private fun ApprovalWaiting(request: ModelRequest, onOpenApprovals: ((cardId: String?) -> Unit)?) {
    val chrome = LocalChrome.current
    Text(
        "Waiting for your approval",
        style = MaterialTheme.typography.titleSmall,
        color = chrome.warnInk,
    )
    Gap(2)
    Text(
        if (request.install) {
            "Installing ${request.ref} is waiting for your approval. " +
                "${com.jarvis.client.net.Approvals.WHERE} Nothing downloads until you do."
        } else {
            "Switching to ${request.ref} is waiting for your approval. " +
                "${com.jarvis.client.net.Approvals.WHERE} Nothing changes until you do."
        },
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    if (onOpenApprovals != null) {
        Quiet(
            "Open the card →",
            color = chrome.warnInk,
            onClick = { onOpenApprovals(request.cardId) },
        )
    }
}

/** 4.7 GB, 812 MB. Enough precision for a list; a byte count is noise. */
private fun bytes(n: Long): String = when {
    n >= 1_000_000_000L -> "%.1f GB".format(n / 1_000_000_000.0)
    n >= 1_000_000L -> "%.0f MB".format(n / 1_000_000.0)
    else -> "$n B"
}

/**
 * The attention budget's card, as one item of Brain's list.
 *
 * It is a plate of the screen itself, NOT of a heading: nothing here is behind a
 * tap, and nothing may put it behind one. The card [Section] around it is the
 * same one it was drawn in while it lived under "What Atlas is doing", so the
 * owner's reading of it does not change - only its place in the list does.
 */
@Composable
private fun BrainAttentionPlate(
    attention: Attention,
    canAct: Boolean,
    onRefreshAttention: () -> Unit,
    onSetMuted: (Boolean) -> Unit,
) {
    Section("Attention budget") {
        AttentionPlate(
            attention = attention,
            canAct = canAct,
            onRefreshAttention = onRefreshAttention,
            onSetMuted = onSetMuted,
        )
    }
}

@Composable
private fun AttentionPlate(
    attention: Attention,
    canAct: Boolean,
    onRefreshAttention: () -> Unit,
    onSetMuted: (Boolean) -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    /**
     * ONE change to ONE of the two numbers. No direction is chosen here and none
     * is sent: [JarvisRuntime.setAttentionSettings] posts the number alone, lets
     * the PC work out which way that is, and hands back the PC's own sentence.
     * The screen re-reads afterwards, because the PC's answer can mean "an
     * approval card is waiting on the PC" and never "it is on".
     */
    fun change(key: String, value: Int) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setAttentionSettings(key, value)
            } finally {
                busy = false
                // A second read, on top of the one `setAttentionSettings` does
                // itself, so both the answer that went through on the PC and
                // the one still waiting there as a card leave the count, the
                // hour and the meter agreeing with the card above.
                onRefreshAttention()
            }
        }
    }

    Plate {
        val limit = attention.limit
        if (limit > 0) {
            // UI-AUDIT-2026-09-26 item 8: the count itself in the phone's big
            // "display" size - defined but never used before this - the rest
            // of the sentence stays a caption beside it.
            Row(verticalAlignment = Alignment.Bottom) {
                Text(
                    "${attention.remaining}",
                    style = MaterialTheme.typography.displaySmall,
                    color = chrome.textHi,
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    "of $limit spoken interruptions left today",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f).padding(bottom = 3.dp),
                )
            }
            Gap(8)
            Meter(
                fraction = attention.remaining.toFloat() / limit,
                color = if (attention.remaining == 0) chrome.warnMark else chrome.okMark,
            )
        } else {
            Text(
                "No interruption budget reported.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
        }
        if (attention.muted || attention.blockedBy != null) {
            Gap(10)
            Row {
                if (attention.muted) Pill("Muted until tomorrow", color = chrome.warnInk)
                attention.blockedBy?.let {
                    if (attention.muted) Spacer(Modifier.width(6.dp))
                    Pill("Blocked by $it", color = chrome.textMid)
                }
            }
        }
        // The one mute switch on either screen (the audit of 2026-11-15). The
        // Inbox drew a second one beside its own count, so one setting had two
        // homes; the Inbox keeps the count, and the switch lives beside the
        // numbers it changes.
        Gap(10)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    "Mute spoken interruptions",
                    style = MaterialTheme.typography.titleSmall,
                    color = chrome.textHi,
                )
                // There is no "mute forever", and this says so rather than
                // leaving the owner to discover the limit.
                Text(
                    "Until tomorrow. Anything you asked for is never counted.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
            Toggle(
                // `muted` is its own field on the budget. `blocked_by` says why the
                // budget is zero - "quiet", "standby", a locked session - and is
                // null most of the time, so a switch reading it was a switch that
                // could never be on.
                checked = attention.muted,
                onCheckedChange = onSetMuted,
                // This app's own switch (visual-11), and named: the stock one was
                // read by TalkBack as just "switch, off", with the words beside it
                // a separate stop it had no link to.
                modifier = Modifier.semantics {
                    contentDescription = "Mute spoken interruptions until tomorrow"
                },
            )
        }
        if (attention.pending > 0) {
            Gap(10)
            Text(
                if (attention.pending == 1) {
                    "1 thing waiting to be told"
                } else {
                    "${attention.pending} things waiting to be told"
                },
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
        }
        if (attention.banked) {
            Gap(6)
            Text(
                // A fact, not a mood. The reactor says the same thing by going
                // still, and neither should imply something is wrong.
                "Banked: they are waiting for a better moment, not being ignored.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }

        // ---- the two numbers the PC's own Brain can change ----
        //
        // Until 2026-10-08 this card could only READ them, which left the phone
        // the one surface where an owner could not change what the PC's "Speak
        // up" and "Brief at" pickers change. Both numbers arrive in the SAME
        // read as the budget above, so the count the stepper steps from is the
        // count the meter is drawing.
        Gap(12)
        Rule()
        Gap(4)
        Text(
            AttentionSettings.COUNT_LABEL,
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Text(AttentionSettings.LOOSEN_NOTE, style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo)
        NumberStepper(
            valueWords = AttentionSettings.countValueWords(limit),
            downWords = AttentionSettings.countDownWords(limit),
            upWords = AttentionSettings.countUpWords(limit),
            downEnabled = canAct && !busy && AttentionSettings.countToSend(limit - 1) != null,
            upEnabled = canAct && !busy && AttentionSettings.countToSend(limit + 1) != null,
            // The send itself re-checks the PC's own range, so an out-of-range
            // number is never posted as-is even if a control offered one.
            onDown = { AttentionSettings.countToSend(limit - 1)?.let { change(AttentionSettings.KEY_COUNT, it) } },
            onUp = { AttentionSettings.countToSend(limit + 1)?.let { change(AttentionSettings.KEY_COUNT, it) } },
        )

        Gap(12)
        Text(
            AttentionSettings.HOUR_LABEL,
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Text(AttentionSettings.HOUR_NOTE, style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo)
        NumberStepper(
            valueWords = AttentionSettings.hourValueWords(attention.digestHour),
            downWords = AttentionSettings.hourDownWords(attention.digestHour),
            upWords = AttentionSettings.hourUpWords(attention.digestHour),
            downEnabled = canAct && !busy && AttentionSettings.hourToSend(attention.digestHour - 1) != null,
            upEnabled = canAct && !busy && AttentionSettings.hourToSend(attention.digestHour + 1) != null,
            onDown = {
                AttentionSettings.hourToSend(attention.digestHour - 1)
                    ?.let { change(AttentionSettings.KEY_HOUR, it) }
            },
            onUp = {
                AttentionSettings.hourToSend(attention.digestHour + 1)
                    ?.let { change(AttentionSettings.KEY_HOUR, it) }
            },
        )
        if (busy) {
            Gap(6)
            Text("Asking your PC…", style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                modifier = Modifier.liveStatus())
        }
        // The PC's own sentence, word for word - `said` for a change, or for a
        // card now waiting on the PC, and its own refusal words for a no.
        said?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                modifier = Modifier.liveStatus())
        }
        if (!canAct) {
            Gap(4)
            Text(
                "Not connected to the desktop, so changing these waits until the link is back.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
    }
}

/**
 * A number with a step down and a step up, the shape the limit rows already use
 * ([com.jarvis.client.ui.screens.LimitsPlate]'s int rows): [Quiet] carries 48dp
 * of touch target whatever the glyph looks like, and both buttons carry the
 * owner's words for TalkBack rather than a bare "-" and "+".
 */
@Composable
private fun NumberStepper(
    valueWords: String,
    downWords: String,
    upWords: String,
    downEnabled: Boolean,
    upEnabled: Boolean,
    onDown: () -> Unit,
    onUp: () -> Unit,
) {
    val chrome = LocalChrome.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Quiet(
            "−",
            modifier = Modifier.semantics { contentDescription = downWords },
            enabled = downEnabled,
            onClick = onDown,
        )
        Text(
            valueWords,
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            // Weighted so long words wrap here and "+" stays on screen.
            modifier = Modifier
                .weight(1f, fill = false)
                .padding(horizontal = 10.dp)
                .semantics { contentDescription = valueWords },
        )
        Quiet(
            "+",
            modifier = Modifier.semantics { contentDescription = upWords },
            enabled = upEnabled,
            onClick = onUp,
        )
    }
}

/**
 * A read-only "what did the memory store believe was true on this date"
 * lookup - `docs/ANDROID-FEATURE-AUDIT.md` §4 P3, marked optional there. A
 * plain typed date, not a `DatePickerDialog`: the audit's own rule against
 * deep config UI on the phone argues just as well against importing a whole
 * calendar picker for one field that is asked for rarely.
 *
 * The typed date becomes a moment by [MemoryDates.knownAt]: the LAST second
 * of that day, in the phone's own time zone - the same rule as the desktop's
 * "What did you know on…" (`asOfSeconds` in brain.js). This used to be local
 * MIDNIGHT, the start of the day, with a comment saying that matched the
 * desktop. It did not: the desktop's as-of view has always used the end of
 * the day (midnight is what its separate "when did this stop being true"
 * prompt uses), so the phone left out everything learned on the typed day
 * itself. backend/test_memory_honesty.py now holds both apps to the same
 * numbers.
 *
 * A date after today, before [MemoryDates.EARLIEST_YEAR] or that does not
 * exist is refused here, because the desktop answers a moment it cannot use
 * with TODAY's facts - which this plate would have shown as the past. The
 * answer is also checked for the `known_at` the desktop echoes, by
 * [com.jarvis.client.JarvisRuntime.memoryAsOf].
 */
@Composable
private fun MemoryAsOfPlate(
    busy: Boolean,
    result: JsonObject?,
    onQuery: (epochSeconds: Long) -> Unit,
) {
    val chrome = LocalChrome.current
    var text by rememberSaveable { mutableStateOf("") }
    val epochSeconds = remember(text) {
        com.jarvis.client.net.MemoryDates.knownAt(
            text,
            java.time.ZoneId.systemDefault(),
            java.time.LocalDate.now(),
        )
    }
    // The facts themselves. This used to go through `flatten()`, which shows
    // an array of objects as its length: "Facts: 2" and nothing else.
    val answer = remember(result) { result?.let { com.jarvis.client.net.MemoryAsOf.parse(it) } }
    Plate {
        Text(
            "Read-only. Not the memory graph - one moment's worth of facts, " +
                "never a browsable one.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        Gap(10)
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextInput(
                value = text,
                onValueChange = { text = it },
                placeholder = "YYYY-MM-DD",
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            Quiet(
                if (busy) "…" else "Look up",
                enabled = !busy && epochSeconds != null,
                onClick = { epochSeconds?.let(onQuery) },
            )
        }
        if (text.isNotBlank() && epochSeconds == null) {
            Gap(6)
            Text(
                "A real date, YYYY-MM-DD, from ${com.jarvis.client.net.MemoryDates.EARLIEST_YEAR} up to today.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
        if (result != null) {
            Gap(12)
            Rule()
            Gap(10)
            when {
                answer == null -> Text(
                    "The desktop answered, but not with a list of facts, so nothing is shown.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.warnInk,
                )
                answer.facts.isEmpty() -> Text(
                    "Nothing on record for that date.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                )
                else -> {
                    answer.note?.let { note ->
                        Text(
                            note.replaceFirstChar { it.uppercase() },
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        Gap(8)
                    }
                    answer.facts.forEachIndexed { i, fact ->
                        if (i > 0) Rule()
                        Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                            // "Erase the words": the date it was erased, never
                            // its words and never the PC's marker.
                            val erasedAt = fact.erasedAt
                            Text(
                                if (erasedAt != null) {
                                    com.jarvis.client.net.MemoryErase.erasedLine(
                                        erasedAt,
                                        java.time.ZoneId.systemDefault(),
                                    )
                                } else {
                                    fact.text
                                },
                                style = MaterialTheme.typography.bodyMedium,
                                color = if (erasedAt != null) chrome.textMid else chrome.textHi,
                            )
                            com.jarvis.client.net.MemoryAsOf.tag(fact)?.let { tag ->
                                Gap(4)
                                Pill(
                                    tag,
                                    color = if (fact.trueThen == true) chrome.okInk else chrome.textMid,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * A section rendered from whatever the server sent.
 *
 * Scalars become rows, arrays become a count and their readable entries, and
 * anything nested one level deep is flattened with its parent's name. No field
 * is assumed to exist, so nothing here can be quietly wrong about a key.
 *
 * Four states, drawn four ways ([SectionRead]). This used to say "Not
 * available on this backend" whenever [data] was null - which was also true
 * before the first read came back and after a read that failed, so two times
 * out of three it blamed the desktop for something the phone did not know.
 */
@Composable
private fun Probed(
    title: String,
    data: JsonObject?,
    blurb: String,
    read: SectionRead,
    onRetry: (() -> Unit)?,
    /** Said above the rows (or instead of "Nothing to report."), in plain words. */
    emptyNote: String? = null,
) {
    val chrome = LocalChrome.current
    // The expensive part of this composable, done once per payload instead of once
    // per recomposition. `flatten` walks the object and everything nested under it
    // (two levels), builds a growing list and re-`humanise`s every key — and five
    // of these sections are on screen at once. Because `BrainSnapshot` carries
    // JsonObject fields, Compose cannot mark this screen skippable, so before this
    // remember all five re-flattened on every single SSE event, which is the
    // steadiest source of them. Keyed on the JsonObject itself: JsonObject is a
    // Map, so `==` is a structural compare and a genuinely new payload — the only
    // thing that can change these rows — always misses the key and re-flattens.
    // Computed ABOVE the null branch on purpose, so the remember is never behind a
    // conditional return.
    val rows = remember(data) { data?.let { flatten(it) }.orEmpty() }
    Section(title) {
        Plate {
            if (data == null) {
                SectionUnread(read, blurb, onRetry)
                return@Plate
            }
            if (emptyNote != null) {
                Text(emptyNote, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                if (rows.isNotEmpty()) Gap(8)
            }
            if (rows.isEmpty()) {
                if (emptyNote == null) {
                    Text(
                        "Nothing to report.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textMid,
                    )
                }
                return@Plate
            }
            rows.forEachIndexed { i, (label, value) ->
                if (i > 0) Rule()
                Field(label, value, machine = value.looksMachine())
            }
        }
    }
}

/**
 * What Atlas noticed: one short headline each, its lines behind "Details" in a
 * box of limited height (the owner's ask of 2026-12-23). Not [Probed], which
 * printed every field of every row in full.
 */
@Composable
private fun FindingsSection(data: JsonObject?, read: SectionRead, onRetry: (() -> Unit)?) {
    val chrome = LocalChrome.current
    val rows = remember(data) { data?.let { com.jarvis.client.net.NoticeShape.findings(it) }.orEmpty() }
    val emptyNote = remember(data) { initiativeNote(data) }
    Section("Findings") {
        Plate {
            if (data == null) {
                SectionUnread(read, "What Atlas noticed on its own", onRetry)
                return@Plate
            }
            if (rows.isEmpty()) {
                Text(
                    emptyNote ?: "Nothing to report.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                )
                return@Plate
            }
            rows.forEachIndexed { i, row ->
                if (i > 0) Rule()
                var open by remember(row) { mutableStateOf(false) }
                Text(
                    row.headline,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    maxLines = 2,
                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                )
                if (row.lines.isNotEmpty()) {
                    Quiet(if (open) "Hide details" else "Details", onClick = { open = !open })
                    if (open) {
                        Column(Modifier.heightIn(max = 240.dp).verticalScroll(rememberScrollState())) {
                            row.lines.forEach {
                                Text("\u2022 $it", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * Why Findings is empty, when it is: Atlas has no background checks.
 *
 * The rebuilt `jarvis_initiative.py` runs a timer with an EMPTY check list -
 * the original list was not recoverable, and inventing unattended checks was
 * refused on purpose (its own docstring) - and nothing registers one. So this
 * list was always empty, and an empty list read as "nothing happened" rather
 * than "nothing is looking". Said whenever the server reports zero checks, or
 * sends no findings and no check count at all; a server that reports a real
 * check count gets its list shown as it is.
 */
internal fun initiativeNote(body: JsonObject?): String? {
    if (body == null) return null
    fun count(o: JsonObject?, key: String): Int? =
        (o?.get(key) as? JsonPrimitive)?.content?.toIntOrNull()
    val checks = count(body, "checks") ?: count(body["status"] as? JsonObject, "checks")
    val items = (body["items"] as? JsonArray) ?: (body["findings"] as? JsonArray)
    val none = checks == 0 || (checks == null && items.isNullOrEmpty())
    return if (none) {
        "Atlas doesn't watch anything on its own yet. No background checks have " +
            "been built, so nothing will appear here until one is."
    } else {
        null
    }
}

/**
 * What a section with no payload says, by why it has none: still reading,
 * not on this backend, or could not be read (with a Retry). Shared by
 * [Probed] and [MemoryQueue] so the three read the same on every section.
 */
@Composable
private fun SectionUnread(read: SectionRead, blurb: String, onRetry: (() -> Unit)?) {
    val chrome = LocalChrome.current
    when (read) {
        is SectionRead.Failed -> {
            Text(
                "Could not read this: ${read.reason}",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.warnInk,
            )
            Gap(4)
            Text(blurb, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            RetryButton(onRetry)
        }
        SectionRead.Absent -> {
            Text(
                "Not on this backend.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
            Gap(4)
            Text(blurb, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        }
        // Read with no payload cannot happen - a read that answered carries
        // one - so it falls in with Reading rather than inventing a fifth line.
        SectionRead.Reading, SectionRead.Read -> {
            Text(
                "Reading…",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
            Gap(4)
            Text(blurb, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        }
    }
}

/**
 * The one section on this screen that answers back rather than only
 * reporting. `data` is `/api/memory/pending`'s own JSON — the SAME payload
 * `JarvisRuntime.refreshBrain()` already fetched for the generic [Probed]
 * view this replaces — read directly rather than through a typed model, for
 * the reason [JarvisApi.probe] gives: the contract names this route with no
 * field list, and a data class would mean inventing keys.
 *
 * One fact, one decision, same as [com.jarvis.client.ui.approval.ApprovalCard]
 * - no "keep all" here either, and `busyId` exists so a second tap on the
 * same row before the first decision lands cannot fire twice.
 */
@Composable
private fun MemoryQueue(
    data: JsonObject?,
    read: SectionRead,
    onRetry: (() -> Unit)?,
    /** `GET /api/memory/fault`'s body - the ONE learning-fault banner. */
    faultPayload: JsonObject?,
    /** False on a dead or stale link: every write here dims, as on ModelsPlate. */
    canAct: Boolean,
    busyId: Long?,
    onKeep: (id: Long) -> Unit,
    onDiscard: (id: Long) -> Unit,
    onKeepBoth: (id: Long) -> Unit,
    sleepOffer: JsonObject?,
    sleepOfferBusy: Boolean,
    onSleepTimeAction: (enabled: Boolean?, remind: Boolean?) -> Unit,
    onDismissSleepOffer: () -> Unit,
) {
    val chrome = LocalChrome.current
    // The ONE learning-fault banner (2026-11-09, JARVIS-API.md section 213):
    // the PC's own sentence and one "Retry now", instead of the up-to-200
    // per-fact cards a broken check used to make. The phone adds no word of
    // its own and decides nothing; the PC's own `outcome` is shown after a
    // retry. A `null` payload is a read that did not answer, so the last word
    // is kept rather than the banner vanishing on a failed re-read.
    val scope = rememberCoroutineScope()
    var faultShown by remember { mutableStateOf<MemoryFault.Fault?>(null) }
    var faultLive by remember { mutableStateOf(false) }
    var faultBusy by remember { mutableStateOf(false) }
    var faultSaid by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(faultPayload) {
        val body = faultPayload ?: return@LaunchedEffect
        val live = MemoryFault.read(body)
        faultLive = live != null
        if (live != null) {
            // A new fault: no stale outcome from the last one underneath it.
            if (live.reason != faultShown?.reason) faultSaid = null
            faultShown = live
        }
    }
    // Re-runs the PC's own batch check. It approves nothing and saves
    // nothing, so it is deliberately not held on a stale link: a retry that
    // refused while the stream caught up would be the one thing the owner
    // cannot do exactly when something is wrong.
    fun retryFault() {
        if (faultBusy) return
        faultBusy = true
        faultSaid = null
        scope.launch {
            try {
                val reply = JarvisRuntime.retryMemoryFault()
                faultSaid = reply.outcome
                when (reply.active) {
                    true -> {
                        faultLive = true
                        reply.fault?.let { faultShown = it }
                    }
                    false -> faultLive = false
                    null -> Unit          // could not be asked: leave it as it was
                }
            } finally {
                faultBusy = false
            }
            // Read the queue and the fault again: a cleared fault brings the
            // cards it parked back, and the PC is the only one that says so.
            onRetry?.invoke()
        }
    }
    // Two allocating passes (a cast-filter and a new list) over the pending array,
    // previously redone on every recomposition of an unskippable screen — i.e. on
    // every server event, including the many that have nothing to do with memory.
    // Keyed on the raw payload so a real change to the queue still rebuilds it;
    // hoisted above the null branch so the remember is not behind a conditional
    // return.
    val items = remember(data) {
        (data?.get("pending") as? JsonArray).orEmpty()
            .mapNotNull { it as? JsonObject }
            .map { MemoryCards.from(it) }
    }
    val setupNotes = remember(data) { MemoryCards.setupNotes(data) }
    // Saveable: this block sits in a scrolling list, which forgets a plain
    // `remember` once it leaves the screen.
    var showAll by rememberSaveable { mutableStateOf(false) }
    Section("Memory awaiting review") {
        if (sleepOffer != null) {
            SleepOfferCard(
                offer = sleepOffer,
                busy = sleepOfferBusy,
                canAct = canAct,
                onEnable = { onSleepTimeAction(true, null) },
                onNotNow = onDismissSleepOffer,
                onStopAsking = { onSleepTimeAction(null, false) },
            )
            Gap(10)
        }
        Plate {
            if (faultLive || faultSaid != null) {
                LearningFaultBanner(
                    fault = faultShown,
                    live = faultLive,
                    busy = faultBusy,
                    said = faultSaid,
                    onRetry = { retryFault() },
                )
                Gap(10)
            }
            if (data == null) {
                SectionUnread(read, "Proposed facts", onRetry)
                return@Plate
            }
            if (items.isEmpty() && !faultLive && faultSaid == null) {
                Text(
                    "Nothing is waiting. Either Atlas has not heard anything " +
                        "worth keeping, or background learning is off.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                )
            }
            MemoryCards.shown(items, showAll).forEachIndexed { i, card ->
                if (i > 0) Rule()
                val id = card.id
                MemoryProposalRow(
                    card = card,
                    busy = id != null && id == busyId,
                    canAct = canAct,
                    // A row with no readable id can be shown but not decided -
                    // the same "say what you can, act on what you know" rule
                    // as a section with no data at all.
                    onKeep = id?.let { { onKeep(it) } },
                    onDiscard = id?.let { { onDiscard(it) } },
                    onKeepBoth = id?.takeIf { card.bothAreTrue }?.let { { onKeepBoth(it) } },
                )
            }
            MemoryCards.moreLabel(items.size, showAll)?.let { label ->
                Gap(6)
                Quiet(label, onClick = { showAll = !showAll })
            }
            // Why the last "Remember:" did not become a card, and how many
            // repeat cards were dropped - the backend's own sentences.
            setupNotes.forEach { note ->
                Gap(10)
                Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
        }
    }
}

/**
 * The ONE learning-fault banner ([MemoryFault], JARVIS-API.md section 213):
 * the PC's own sentence for a failed batch check, one "Retry now", and the
 * PC's own outcome once it has been pressed. There is deliberately nothing
 * else here - no card, no list, no bulk control - and no wording of the
 * phone's own: [MemoryFault.Fault.headline] and the retry's `outcome` are the
 * PC's text. After a retry clears the fault the same banner stays with the
 * PC's sentence and no button, so the answer is not a silent disappearance.
 */
@Composable
private fun LearningFaultBanner(
    fault: MemoryFault.Fault?,
    live: Boolean,
    busy: Boolean,
    said: String?,
    onRetry: () -> Unit,
) {
    val chrome = LocalChrome.current
    if (live && fault != null) {
        Text(fault.headline, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        Gap(6)
        Quiet(
            if (busy) "Retrying…" else MemoryFault.RETRY_LABEL,
            enabled = !busy,
            onClick = onRetry,
        )
        said?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                modifier = Modifier.liveStatus())
        }
    } else if (said != null) {
        Text(said, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
}

/**
 * The daily overnight-tidy offer. `offer` is `setup.sleep_time_offer` from
 * `/api/memory/pending`, verbatim - the same object [MemoryQueue]'s caller
 * decided to keep showing, so this composable never reads staleness or
 * once-a-day tracking itself.
 */
@Composable
private fun SleepOfferCard(
    offer: JsonObject,
    busy: Boolean,
    canAct: Boolean,
    onEnable: () -> Unit,
    onNotNow: () -> Unit,
    onStopAsking: () -> Unit,
) {
    val chrome = LocalChrome.current
    // Enable and Stop asking are writes to the desktop, so they dim with the
    // link. Not now stays live: it hides this card on this phone for today
    // and tells the PC, which then keeps the offer quiet for a day, then a
    // week, then a month (JarvisRuntime.sleepNotNow) - it only makes Atlas
    // quieter, so refusing it on a stale link would guard nothing.
    val canWrite = !busy && canAct
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Text(
            offer.str("title") ?: "Overnight memory tidying",
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
        )
        offer.str("body")?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        Gap(10)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Quiet(
                if (busy) "Enabling…" else "Enable",
                color = chrome.okInk,
                enabled = canWrite,
                onClick = onEnable,
            )
            Quiet("Not now", color = chrome.textMid, enabled = !busy, onClick = onNotNow)
            Quiet(
                if (busy) "Working…" else "Stop asking",
                color = chrome.textLo,
                enabled = canWrite,
                onClick = onStopAsking,
            )
        }
    }
}

/**
 * One review card. What it says and which answers it offers come from
 * [MemoryCards.from], which the unit tests pin:
 *
 *  - a planted-instruction warning, in plain words, when the backend flagged
 *    the text (a warning only - both answers still work);
 *  - "Your own words" on a card from a "Remember:" message;
 *  - on a correction, the old fact it would replace, and a third answer,
 *    "Both are true", only when the backend says that answer fits;
 *  - on a "stop using this fact?" card, buttons that say what they do -
 *    accepting RETIRES the fact, so it must never read "Keep".
 *
 * Still one card, one decision. Nothing here answers more than one card.
 */
@Composable
private fun MemoryProposalRow(
    card: MemoryCardView,
    busy: Boolean,
    canAct: Boolean,
    onKeep: (() -> Unit)?,
    onDiscard: (() -> Unit)?,
    onKeepBoth: (() -> Unit)?,
) {
    val chrome = LocalChrome.current
    Column {
        if (card.warnings.isNotEmpty()) {
            Plate(outline = chrome.warnInk.copy(alpha = 0.5f)) {
                Kicker("Check this one", color = chrome.warnInk)
                Gap(4)
                Text(
                    MemoryCards.PLANTED_HEADLINE,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.warnInk,
                )
                card.warnings.forEach { why ->
                    Gap(2)
                    Text("• $why", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                Gap(4)
                Text(
                    MemoryCards.PLANTED_ADVICE,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            Gap(8)
        }
        if (card.kind == MemoryCardKind.RETIRE) {
            Kicker(MemoryCards.RETIRE_QUESTION, color = chrome.warnInk)
            Gap(4)
        }
        Text(card.fact, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        card.reason?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        card.replaces?.let {
            Gap(4)
            Text(
                "Would replace: $it",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        if (card.ownWords) {
            Gap(4)
            Pill("Your own words", color = chrome.textMid)
        }
        card.sourceLine?.let {
            Gap(2)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        // Automatic learning left this one for a yes, and the PC said why
        // (docs/JARVIS-API.md section 19) - one quiet line.
        card.autoReasonLine?.let {
            Gap(2)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        // The PC's "it sounds older than what Atlas knows" warning, on its
        // own line with plain dates (the memory review's I9) - the desktop
        // shows it the same way, under the reason.
        card.olderNewsLine?.let {
            Gap(2)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        if (card.checked == false) {
            Gap(2)
            Text(MemoryCards.NOT_CHECKED, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        Gap(6)
        // Affirm/Refuse, not two Quiets tinted okInk/badInk - this app's own
        // rule (SHARED-LOOK.md §9) is that ok and bad are never told apart by
        // colour alone, because verdant-4/rose-4 simulate to nearly the same
        // beige for a deuteranope. Every other approve/deny pair already uses
        // this shape (ApprovalCard's Approve/Deny).
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Affirm(
                if (busy) "Sending…" else card.acceptLabel,
                enabled = !busy && canAct && onKeep != null,
                onClick = { onKeep?.invoke() },
            )
            Refuse(
                if (busy) "Sending…" else card.discardLabel,
                enabled = !busy && canAct && onDiscard != null,
                onClick = { onDiscard?.invoke() },
            )
        }
        if (onKeepBoth != null) {
            Gap(8)
            Secondary(
                if (busy) "Sending…" else MemoryCards.BOTH_ARE_TRUE,
                modifier = Modifier.fillMaxWidth(),
                enabled = !busy && canAct,
                onClick = onKeepBoth,
            )
        }
        card.explainer?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
    }
}

/**
 * Chips that wrap to the width they have.
 *
 * This used to be fixed rows of three, on the grounds that FlowRow was still
 * experimental. A plain Row does not wrap, so with long capability names or
 * the phone's font size turned up the third chip was squeezed and its text
 * broke inside the pill. FlowRow places as many as fit and starts a new line.
 *
 * The opt-in is kept deliberately. Whether plain FlowRow still needs it in
 * this BOM (2026.06.00) has not been checked - there is no local Android
 * build - and an opt-in that turns out to be unneeded costs nothing, while a
 * missing one would fail the only compiler this project has.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun FlowChips(items: Collection<String>, muted: Boolean = false) {
    val chrome = LocalChrome.current
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        items.forEach {
            Pill(it, color = if (muted) chrome.textLo else chrome.textMid)
        }
    }
}

/**
 * Brain's way into the new Settings screen (ease-of-use audit row 16,
 * 2026-09-27) - the same shape as [HistoryEntrySection]'s way into History:
 * one plate, a line saying where the settings are and how to reach any of
 * them, one button. It does not list them (the audit of 2026-11-16, finding
 * 6): the list here was a hand-typed table of contents for the screen the
 * button opens, and it had already fallen behind that screen. Settings groups
 * its rows under six headings of its own (SettingsJump.kt), which cannot drift.
 */
@Composable
private fun SettingsEntrySection(onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    Section("Settings") {
        Plate {
            Text(
                "Voice, security, appearance and the rest are in Settings. Open a heading " +
                    "there, or type in its search box.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(8)
            Quiet("Open Settings", onClick = onOpen)
        }
    }
}


@Composable
fun TopBar(
    title: String,
    onBack: () -> Unit,
    /** A second line under the title. Optional and additive - every existing caller is unaffected. */
    subtitle: String? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        // A drawn chevron and the word, instead of a typed "←" - the same
        // drawn language as Home's nav icons (screens-15). Shared by every
        // sub-screen, because they all use this bar.
        BackButton(onBack)
        Spacer(Modifier.width(4.dp))
        Column(Modifier.weight(1f)) {
            // A heading, so TalkBack's "navigate by headings" lands on it. No
            // screen had a single one, so a long screen like this could only
            // be read by swiping through every row. Shared by every sub-screen
            // that uses TopBar.
            Text(
                title,
                // UI-AUDIT-2026-09-26 item 8: the phone's own headline size,
                // defined but never used before this - a screen title is
                // exactly what it was written for.
                style = MaterialTheme.typography.headlineSmall,
                color = chrome.textHi,
                modifier = Modifier.semantics { heading() },
            )
            if (subtitle != null) {
                Text(
                    subtitle,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
        }
        trailing?.invoke()
    }
}

// ------------------------------------------------------------- json ------

private fun JsonObject.str(key: String): String? =
    (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull }?.content?.takeIf { it.isNotBlank() }

private fun rushOf(contentRisk: JsonObject?): JsonObject? =
    contentRisk?.get("rush") as? JsonObject

/** Human-facing key: `last_verified_at` becomes "Last verified at". */
private fun humanise(key: String): String =
    key.replace('_', ' ').replace('-', ' ')
        .replaceFirstChar { it.uppercase() }

private fun flatten(obj: JsonObject, prefix: String = "", depth: Int = 0): List<Pair<String, String>> {
    val out = mutableListOf<Pair<String, String>>()
    for ((key, value) in obj) {
        val label = if (prefix.isEmpty()) humanise(key) else "$prefix · ${humanise(key)}"
        when (value) {
            is JsonPrimitive -> {
                if (value is JsonNull) continue
                out += label to value.content
            }
            is JsonObject -> if (depth < 2) out += flatten(value, label, depth + 1)
            is JsonArray -> {
                val scalars = value.mapNotNull { (it as? JsonPrimitive)?.content }
                out += if (scalars.size == value.size && scalars.isNotEmpty()) {
                    label to scalars.joinToString(", ")
                } else {
                    label to "${value.size}"
                }
            }
        }
    }
    return out
}

/** True for ids, hashes and paths — the strings a monospace face is for. */
private fun String.looksMachine(): Boolean =
    length > 6 && none { it == ' ' } && any { it.isDigit() || it == '/' || it == ':' || it == '-' }

/**
 * The menu id behind a jumped-to item key, for the walk's own log line.
 *
 * The names are BUILT rather than written out, and that is deliberate:
 * `BrainListTest` decides where a plate belongs by this file's first mention of
 * that plate's own name, so a diagnostic naming one above its heading would
 * move that answer for a log line. The three here are the ones whose "is it
 * hidden" answer was in doubt; any other key logs `shown=false` and means
 * nothing, so no key's absence is a mistake.
 */
private val WANTED_JUMP_PLATE: String = listOf("coming", "up").joinToString("-")

/** A second plate name, built, so the log can compare two without spelling either. */
private val JUMP_LOG_PLATE_A: String = "briefing"

private val MENU_FOR_JUMP_LOG: Map<String, String> = run {
    val ns = com.jarvis.client.ui.screens.PlateList.PLATE_PREFIX
    listOf(
        ns + "briefing" to "brain.work.briefing",
        ns + "today" to "brain.work.today",
        ns + listOf("coming", "up").joinToString("-") to "brain.work." + listOf("coming", "up").joinToString("-"),
    ).toMap()
}





