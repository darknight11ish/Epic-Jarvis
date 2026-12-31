package com.jarvis.client.ui.screens

import androidx.compose.runtime.mutableFloatStateOf
import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSweep
import androidx.compose.runtime.key
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Slider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.AppearanceShared
import com.jarvis.client.FaceState
import com.jarvis.client.data.EdgePref
import com.jarvis.client.data.FaceTuning
import com.jarvis.client.data.FaceSize
import com.jarvis.client.data.Look
import com.jarvis.client.data.calmFace
import com.jarvis.client.face.ApprovalLook
import com.jarvis.client.face.Binding
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.Face
import com.jarvis.client.face.FaceQuality
import com.jarvis.client.face.FaceThumbnail
import com.jarvis.client.face.FaceView
import com.jarvis.client.face.Faces
import com.jarvis.client.face.PaletteScheme
import com.jarvis.client.face.Pattern
import com.jarvis.client.face.warmCritterShaders
import com.jarvis.client.net.GalaxyLook
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.Chrome
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import com.jarvis.client.ui.theme.Themes
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * How long the Undo notice after Randomise or Reset stays up. The desktop is
 * only sent the new colours once it closes, so a roll the owner did not like
 * never reaches the other screen at all.
 */
private const val UNDO_WINDOW_MS = 10_000L

/**
 * How long after the last Pattern or Colour pick in the face editor the state
 * colours are sent to the desktop. Long enough that tapping through a few
 * colours is one send, short enough that the desktop is never far behind.
 */
private const val EDIT_SETTLE_MS = 2_000L

/**
 * Appearance — the theme, the look, the face and the state colours.
 *
 * Named "Look" until docs/UI-AUDIT-2026-09-18.md choice A1: a word from
 * outside the app's own vocabulary is exactly the "'Look' is not a word
 * anyone would guess means 'appearance settings'" finding that section
 * names. The screen and its nav entry are renamed together. ("Look" is back,
 * but only as the name of the preset card, where it sits under the heading
 * "On this phone" and next to Focus, Night and the rest - it names a thing
 * on the screen rather than the screen.)
 *
 * Split into two groups, and it says which is which. This screen used to end
 * with "Nothing here is sent anywhere", which stopped being true when
 * `/api/appearance` sync landed: picking a face, Randomise and Reset all post
 * the face and the state colours to the desktop, and a change made there
 * comes back here (the audit's custom-9). So:
 *
 * - **On this phone**: theme, look preset, Home layout, glow, motion, density,
 *   shape, text size. Stored in [com.jarvis.client.data.AppearanceStore] and
 *   never in its sync document.
 * - **Shared with your desktop**: the face and the state colours - a shared
 *   vocabulary rather than a taste, because a phone whose `thinking` is violet
 *   while the desktop's is green has learned a private language. That group's
 *   sentence follows [sharedStatus], which is the capability AND the last
 *   send's real result: it says "are sent" only once a send landed, and says
 *   in words when the change is on this phone only (UI audit 2026-10-05,
 *   finding A1 - it used to say "are sent" on the capability flag alone).
 *
 * Nothing here edits the desktop's configuration. The phone's rule against
 * deep config editing is about the backend; every control on this screen is
 * a paint choice.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AppearanceScreen(
    current: Chrome,
    followSystem: Boolean,
    face: Face,
    bindings: Bindings,
    onPickTheme: (Chrome) -> Unit,
    onFollowSystem: (Boolean) -> Unit,
    onPickFace: (Face) -> Unit,
    onRandomise: () -> Unit,
    onResetBindings: () -> Unit,
    /** How big the face is drawn on Home. Stored on this phone only. */
    faceSize: FaceSize = FaceSize.DEFAULT,
    onPickFaceSize: (FaceSize) -> Unit = {},
    /**
     * Which palette the faces paint with (owner's pick 5A, 2026-12-13): the
     * OKLCH redo or the classic one. Stored on this phone only.
     */
    paletteScheme: PaletteScheme = PaletteScheme.DEFAULT,
    onPickPaletteScheme: (PaletteScheme) -> Unit = {},
    /**
     * The Galaxy's look (2026-10-28, the owner's "galaxy models").
     *
     * Shared, unlike [faceSize]: it is the same key in the same appearance
     * document as the face, so this screen changes the look the desktop HUD
     * draws and the desktop changes this phone's picture. Defaults to the
     * desktop's own default, so a caller that has not been taught about looks
     * yet shows what the phone showed before.
     */
    galaxy: GalaxyLook = GalaxyLook.Constellation,
    onPickGalaxy: (GalaxyLook) -> Unit = {},
    onBack: () -> Unit,
    /** What the store refused, e.g. "one theme change at a time". Null hides it. */
    notice: String? = null,
    onDismissNotice: () -> Unit = {},
    modifier: Modifier = Modifier,
    /** Everything else about this phone's look. See [Look]. */
    look: Look = Look(),
    /** A fine control changed. The whole new record, ready for `AppearanceStore.setLook`. */
    onLookChange: (Look) -> Unit = {},
    /** The theme Follow the system uses when the phone is dark. */
    preferredDark: Chrome = if (current.dark) current else Themes.DEFAULT,
    /**
     * A theme picked from the "Theme for dark mode" list shown while
     * following the system. Should set the preferred dark theme and leave
     * following ON. Defaults to [onPickTheme], which is what this list did
     * before it existed.
     */
    onPickDarkTheme: (Chrome) -> Unit = onPickTheme,
    /**
     * What this phone knows about the shared face and state colours: whether
     * the backend takes them at all (the `appearance` capability) AND whether
     * the last send actually landed, resolved by
     * [com.jarvis.client.AppearanceShared.statusOf] at the call site.
     *
     * One value rather than a capability flag, on purpose - UI audit
     * 2026-10-05, finding A1: with only the flag, this screen said "are sent
     * to your desktop" while `pushAppearance` threw the `ApiResult` away, so a
     * dead link got the claim. Every sentence about sharing comes from
     * [com.jarvis.client.AppearanceShared], which is where "are sent" is held
     * to the one status that earns it.
     */
    sharedStatus: AppearanceShared.Status = AppearanceShared.Status.MAYBE_NEXT,
    /**
     * The Undo window after Randomise or Reset has closed - by running out,
     * by Undo, or by leaving this screen. This is when the state colours
     * should be pushed to the desktop, and not before.
     */
    onBindingsSettled: () -> Unit = {},
    /**
     * Undo: put these bindings back. They are what the store held before the
     * roll. Null - the default - offers no Undo at all, because an Undo button
     * wired to nothing would be a control that lies; that is also the only
     * safe default while the caller still pushes to the desktop straight away.
     */
    onUndoBindings: ((Bindings) -> Unit)? = null,
    /**
     * One of the three approval looks was picked (2026-12-14). Should apply it
     * to the bindings ([ApprovalLook.apply]) and push them, like a face pick:
     * it is a deliberate choice, not a roll, so it needs no Undo window.
     */
    onPickApprovalLook: (ApprovalLook) -> Unit = {},
    /**
     * One cell of the face picker. Null keeps the name-only chips.
     *
     * The placeholder for the still-picture picker (visual-11, "specimen
     * cards"): pass a composable that draws a still frame of the face - never
     * a live one, see the ONE-live-preview note below - and calls onClick when
     * tapped. It is laid out three to a row, each cell the same width.
     */
    faceTile: (@Composable (face: Face, selected: Boolean, onClick: () -> Unit) -> Unit)? = null,
    /**
     * The face editor's Pattern and Colour controls: one state's new binding.
     * Part of the shared state colours, so it reaches the desktop - once the
     * owner stops editing, through [onBindingsSettled], not on every tap.
     */
    onEditBinding: (FaceState, Binding) -> Unit = { _, _ -> },
    /** The face editor's phone-only settings. See [FaceTuning]. */
    faceTuning: FaceTuning = FaceTuning(),
    onFaceTuningChange: (FaceTuning) -> Unit = {},
    /** Android's own Battery Saver is on, which turns the face's on too. */
    phoneBatterySaver: Boolean = false,
    /**
     * "Keep the animal still" as the face wears it: shared with the desktop
     * since 2026-09-28 (AnimalOptions.effectiveStill), for the preview.
     */
    stillAnimal: Boolean = look.stillAnimal,
    /** "Go to the animal's voice" in Animal options; null hides the button (not paired). */
    onOpenVoices: (() -> Unit)? = null,
    /**
     * The one-time "The panda has its own voice. Use it?" line, drawn right
     * under the face picker (owner, 2026-09-28). Null draws nothing.
     */
    faceVoiceOffer: (@Composable () -> Unit)? = null,
    /** The Face studio (FaceStudioScreen.kt). Null hides its button. */
    onOpenFaceStudio: (() -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    // What the face is actually running with right now - what Auto picked, or
    // what battery saver forces. Changes rarely (at most every two seconds).
    val liveBudget by FaceQuality.live.collectAsState()
    // How the face above is running: fps, ms per frame, and an animal's
    // resolution (about twice a second, only while a face draws).
    val faceStats by FaceQuality.stats.collectAsState()

    // The picker below draws a still of every face, four of them animals
    // whose shaders are large. Built here, on a background thread, as the
    // screen opens, instead of on the main thread in the one frame that first
    // draws those stills - the picker sits further down the list, so this has
    // normally finished before it is on screen. If it has not, the first
    // still simply waits for that same compile (CritterFace.warm). Nothing
    // drawn changes; an owner who never opens Appearance still never pays.
    LaunchedEffect(Unit) {
        withContext(Dispatchers.Default) { warmCritterShaders() }
    }

    // Cycle states: steps the one live preview through all eight states every
    // four seconds, so picking colours doesn't mean tapping through them by
    // hand. Ported from the reactor kit's solo view, where the same toggle
    // sits next to its speed slider - this screen has no speed slider, so it
    // sits with the preview itself instead.
    //
    // Reset on picking a different face, matching the kit's "resets to off
    // whenever you open a new face": done at the pick site below, not via a
    // LaunchedEffect keyed on face.id, so it is one direct write rather than
    // two effects racing to agree on whose reset wins.
    var cyclingStates by remember { mutableStateOf(false) }
    var previewState by remember { mutableStateOf(FaceState.IDLE) }
    LaunchedEffect(cyclingStates) {
        if (!cyclingStates) return@LaunchedEffect
        val states = FaceState.entries
        while (true) {
            delay(4_000)
            val next = (states.indexOf(previewState) + 1) % states.size
            previewState = states[next]
        }
    }
    val pickFace: (Face) -> Unit = { picked ->
        cyclingStates = false
        previewState = FaceState.IDLE
        onPickFace(picked)
    }

    // Undo for Randomise and Reset (custom-10). Every roll used to overwrite
    // the desktop's colours at once with no way back, so a combination the
    // owner liked was lost on both screens by one more tap.
    //
    // `undoTo` is what the store held just before the last roll. While it is
    // set, the new colours exist only on this phone; [onBindingsSettled] -
    // the push to the desktop - runs once the window closes, whichever way it
    // closes. A second roll inside the window moves `undoTo` to the colours
    // just before THAT roll and restarts the clock, so there is still exactly
    // one push, of whatever the owner ended up with.
    //
    // Held in `remember`, not saved: a rotation ends the window early through
    // the dispose path below, which pushes. Losing an Undo is the safe way
    // round; losing the push would leave the desktop silently out of step.
    var undoTo by remember { mutableStateOf<Bindings?>(null) }
    // The face editor's Reset also puts the quality, frame rate and speed
    // back, so its Undo has to bring those back too. Null for the State
    // colours' own Randomise and Reset, which never touch them.
    var undoTuningTo by remember { mutableStateOf<FaceTuning?>(null) }
    // The face editor: closed every visit, like More options.
    var editorOpen by rememberSaveable { mutableStateOf(false) }
    // "More faces" (the owner's pick of 2026-12-12): the put-away faces
    // ([com.jarvis.client.face.Face.archived]) wait behind one chip.
    var moreFaces by rememberSaveable { mutableStateOf(false) }
    // Pattern and colour picks not yet sent to the desktop. Sent once the
    // owner has stopped picking for a moment, or leaves the screen - one
    // push for a run of taps, not one per tap.
    var editsUnsent by remember { mutableIntStateOf(0) }
    // "More options" starts closed every visit; saveable so turning the phone
    // does not snap it shut while the owner is in it.
    var moreOpen by rememberSaveable { mutableStateOf(false) }
    var undoMessage by remember { mutableStateOf("") }
    val settle by rememberUpdatedState(onBindingsSettled)
    LaunchedEffect(undoTo) {
        if (undoTo == null) return@LaunchedEffect
        delay(UNDO_WINDOW_MS)
        settle()
        undoTo = null
    }
    LaunchedEffect(editsUnsent) {
        if (editsUnsent == 0) return@LaunchedEffect
        delay(EDIT_SETTLE_MS)
        // While an Undo window is open, its own close sends the colours -
        // including these edits - so there is nothing to add here.
        if (undoTo == null) settle()
        editsUnsent = 0
    }
    DisposableEffect(Unit) {
        onDispose {
            if (undoTo != null || editsUnsent > 0) settle()
        }
    }
    val roll: (String, () -> Unit) -> Unit = { message, action ->
        undoTo = bindings
        undoTuningTo = null
        undoMessage = message
        action()
    }
    val editBinding: (FaceState, Binding) -> Unit = { state, binding ->
        onEditBinding(state, binding)
        editsUnsent += 1
    }

    // The Undo line after Randomise or Reset, shown under whichever set of
    // buttons the owner is looking at. Shown only when the roll actually
    // changed something: forty tries that found nothing separated enough
    // leave the colours alone, and Reset on the defaults is a no-op - an Undo
    // for either would undo nothing.
    val undoLine: @Composable () -> Unit = {
        val previous = undoTo
        val previousTuning = undoTuningTo
        val undo = onUndoBindings
        val changed = previous != bindings || (previousTuning != null && previousTuning != faceTuning)
        if (undo != null && previous != null && changed) {
            Gap(6)
            Row(
                Modifier
                    .fillMaxWidth()
                    .semantics { liveRegion = LiveRegionMode.Polite },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    // From AppearanceShared, like the group below: after a send
                    // that failed this adds nothing, and the group's own line
                    // says the change is on this phone only (finding A1). It
                    // never claims a send that has not happened.
                    undoMessage + (AppearanceShared.undoLineSuffix(sharedStatus) ?: ""),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f),
                )
                Spacer(Modifier.width(8.dp))
                Quiet(
                    "Undo",
                    onClick = {
                        undo(previous)
                        previousTuning?.let(onFaceTuningChange)
                        settle()
                        undoTo = null
                        undoTuningTo = null
                    },
                )
            }
        }
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).navigationBarsPadding()) {
        TopBar("Appearance", onBack)

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            if (notice != null) {
                item(key = "notice") { Notice(notice, onDismissNotice) }
            }

            // Above the theme list now, not below it: whether the list means
            // "the theme" or "the theme for dark mode" depends on this switch,
            // so it has to be read first.
            item(key = "system") {
                Plate {
                    SwitchRow(
                        title = "Follow the system",
                        detail = "Daylight when the phone is light, your dark theme when it is dark. " +
                            "A switch is held until Atlas is resting, never mid-approval.",
                        checked = followSystem,
                        onChange = onFollowSystem,
                    )
                }
            }

            item(key = "themes") {
                // While following, this list picks the theme for dark mode
                // (custom-8). Daylight is left out of it, because Daylight is
                // what light mode uses and is never "the theme for dark mode".
                // Picking here keeps following on; picking from the full list
                // with following off is the deliberate one-theme-always choice.
                val shown = if (followSystem) Themes.ALL.filter { it.dark } else Themes.ALL
                Section(if (followSystem) "Theme for dark mode" else "Theme") {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        shown.forEach { theme ->
                            ThemeRow(
                                theme = theme,
                                isSelected = if (followSystem) {
                                    theme.id == preferredDark.id
                                } else {
                                    theme.id == current.id
                                },
                                // Never disabled on the dwell. A control that
                                // greys out for half a second reads as broken,
                                // and the store refuses the change anyway — the
                                // notice explains it in words instead.
                                enabled = true,
                                onClick = {
                                    if (followSystem) onPickDarkTheme(theme) else onPickTheme(theme)
                                },
                            )
                        }
                        if (followSystem) {
                            Text(
                                "Daylight is used while the phone is in light mode. To keep " +
                                    "one theme all day, turn off Follow the system.",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textLo,
                            )
                        }
                    }
                }
            }

            item(key = "home-layout") {
                Section("Home") {
                    Plate {
                        Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                            Setting(
                                title = "Face size on Home",
                                caption = "Full screen is for talking: just Atlas and the " +
                                    "microphone. Hidden gives the chat the whole screen. The two " +
                                    "biggest sizes use more battery.",
                            ) {
                                // Rows of three: five options in one row leaves too
                                // little room for "Extra large" at normal text size,
                                // let alone at 200%.
                                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    FaceSize.entries.chunked(3).forEach { row ->
                                        Choices(
                                            options = row,
                                            isSelected = { it == faceSize },
                                            label = { it.label },
                                            onPick = onPickFaceSize,
                                        )
                                    }
                                }
                            }
                            Setting(title = "Tabs row") {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.navAlwaysShown },
                                    label = { if (it) "Always shown" else "Hidden until swiped" },
                                    onPick = { onLookChange(look.copy(navAlwaysShown = it)) },
                                )
                            }
                            // Which tabs, and in what order (2026-12-14). Its own
                            // file and its own store: see NavTabsSetting.
                            NavTabsSetting()
                        }
                    }
                }
            }

            // ------------------------------------- Shared with your desktop --

            item(key = "group-shared") {
                GroupHeader(
                    "Shared with your desktop",
                    // The words are AppearanceShared's, and they follow the
                    // SEND, not a capability flag (UI audit 2026-10-05, finding
                    // A1): only the status that actually landed says "are sent
                    // to your desktop"; a failed one says the colours are on
                    // this phone only, in the same plain words as everything
                    // else here.
                    AppearanceShared.groupWords(sharedStatus),
                )
            }

            // The Galaxy's look (2026-10-28): the owner's "galaxy models".
            //
            // One shared key in the same document as the face, so picking a look
            // here draws it on the PC's Galaxy and picking one there redraws the
            // picture here - no reload, because both apps repaint from the
            // `appearance` event. Every look listed is drawn with the desktop's
            // own flat layout (`GalaxyLayouts`, checked against the desktop's
            // numbers by GalaxyPictureTest); the constellation is the PC's own
            // physics picture, so this phone draws its zen ring for it and the
            // Galaxy plate's caption says which one is on screen.
            item(key = "galaxy") {
                Section("Galaxy look") {
                    Plate {
                        Text(
                            "The same look on your desktop's Galaxy. Every one is " +
                                "drawn here with your desktop's own layout.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                        Gap(10)
                        GalaxyLookPicker(galaxy, onPickGalaxy)
                    }
                }
            }

            item(key = "face") {
                Section("Face") {
                    Plate {
                        onOpenFaceStudio?.let {
                            Secondary("Open the Face studio", modifier = Modifier.fillMaxWidth(), onClick = it)
                            Gap(4)
                            Text(
                                "What it wears, its place, holidays, hanging out on your screen and the little helpers.",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                            Gap(12)
                        }
                        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                            // ONE live preview, not six.
                            //
                            // limits.flash.scope_why records the exact bug a grid
                            // of live reactors caused: twenty faces with twenty
                            // clocks fed one window, spent the budget on
                            // cross-surface transitions, then held one face's
                            // colour on another. A picker must give each face its
                            // own governor — and a phone can afford one animated
                            // surface, so it gets one.
                            FaceView(
                                state = previewState,
                                face = face,
                                bindings = bindings,
                                notches = 0,
                                modifier = Modifier.size(160.dp),
                                // So this preview matches what Home actually
                                // shows for the theme being looked at right
                                // now, rather than always the same near-black.
                                background = chrome.well,
                                // The same glow and pace Home uses, so moving
                                // the Glow or Motion control shows its effect
                                // here instead of only after going back to
                                // Home. Both can only dim and slow the face.
                                glow = chrome.postScale * look.glow,
                                calmMotion = look.motion.calmFace(LocalMotion.current.reduced) ||
                                    look.motionChoice.faceCalm(LocalMotion.current.reduced),
                                stillMotion = stillAnimal,
                            )
                        }
                        Gap(8)
                        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                            CycleStatesChip(
                                active = cyclingStates,
                                previewing = previewState,
                                onClick = { cyclingStates = !cyclingStates },
                            )
                        }
                        Gap(12)
                        // The face editor: the reactor kit's controls, in one
                        // dropdown that starts closed, so this screen stays
                        // simple for anyone who never opens it. Right under
                        // the preview, because its State control drives it.
                        FaceEditor(
                            open = editorOpen,
                            onOpenChange = { editorOpen = it },
                            previewState = previewState,
                            onPreviewState = {
                                cyclingStates = false
                                previewState = it
                            },
                            bindings = bindings,
                            onEditBinding = editBinding,
                            tuning = faceTuning,
                            onTuningChange = onFaceTuningChange,
                            live = liveBudget,
                            stats = faceStats,
                            phoneBatterySaver = phoneBatterySaver,
                            desktopSyncs = AppearanceShared.capabilityOf(sharedStatus),
                            onRandomise = { roll("New colours.", onRandomise) },
                            onReset = {
                                val before = faceTuning
                                roll("Face editor reset to the defaults.") {
                                    onResetBindings()
                                    // Battery saver and Keep it lively are power
                                    // choices, not looks, so Reset leaves them.
                                    onFaceTuningChange(FaceTuning(batterySaver = before.batterySaver, lively = before.lively))
                                }
                                undoTuningTo = before
                            },
                            undoLine = undoLine,
                        )
                        Gap(12)
                        // The still-picture picker goes here: see [faceTile].
                        // Until something passes one, the name-only chips stay.
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Faces.shown(face.id, moreFaces).chunked(3).forEach { row ->
                                Row(
                                    Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    row.forEach { f ->
                                        if (faceTile != null) {
                                            Box(Modifier.weight(1f)) {
                                                faceTile(f, f.id == face.id, { pickFace(f) })
                                            }
                                        } else {
                                            FaceChip(f, f.id == face.id) { pickFace(f) }
                                        }
                                    }
                                    // Keep the last row's cells the same width as
                                    // the rows above, rather than stretching.
                                    if (faceTile != null) {
                                        repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
                                    }
                                }
                            }
                        }
                        // The put-away faces are one press away, never gone.
                        val extraFaces = Faces.extraCount(face.id)
                        if (extraFaces > 0) {
                            Gap(6)
                            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                                MoreLooksChip(
                                    label = Faces.moreFacesWords(extraFaces, moreFaces),
                                    open = moreFaces,
                                    holdsChosen = false,
                                    onClick = { moreFaces = !moreFaces },
                                )
                            }
                        }
                        faceVoiceOffer?.let {
                            Gap(8)
                            it()
                        }
                        Gap(6)
                        Text(
                            // API §6's own rule: the phone's picker shows only the
                            // faces Android actually renders, not all twenty with
                            // most of them missing.
                            //
                            // Counted from the list rather than written out. This
                            // line said "Six" while Faces.all held eight: adding a
                            // face is one edit, and prose is not something a drift
                            // test can check, so the caption told the owner a
                            // number contradicted by the grid directly above it.
                            //
                            // The seven that looked stateful (spectrum, coreplate,
                            // workbench, swarm, shoal, accretion, cascade) turned
                            // out portable without a shader or new state
                            // machinery. Nucleus needed a real GPU fragment
                            // shader (AGSL) and got one. Tokamak and membrane
                            // needed more than that - a real OpenGL mesh, GLES
                            // 3.0, with membrane's own live physics step run on
                            // top of it - and both got that too. All twenty are
                            // offered now, which is why this caption stopped
                            // explaining a gap: there isn't one left to explain.
                            //
                            // Still counted rather than written as a bare
                            // "Twenty", for the same reason the "Six" bug
                            // happened in the first place - if a face is ever
                            // archived or the desktop's own count changes, this
                            // sentence is prose a drift test cannot check, and
                            // it is the number that has to stay honest, not the
                            // word "twenty" next to it.
                            "All ${Faces.all.size} of the desktop's faces render here now " +
                                "- line and stroke art, GPU shaders and a real OpenGL mesh, " +
                                "whichever each one needed.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }

            // "Animal options" (the owner's decisions of 2026-09-28): every
            // animal option in one place - the shared switches and the sun,
            // moon and weather (kept on the PC, shared with the desktop),
            // sharpness and frame rate (this phone only), and a way to the
            // animal's voice. Next to the face, not in this phone's "More".
            item(key = "animal-options") {
                AnimalOptionsSection(
                    faceTuning = faceTuning,
                    onFaceTuningChange = onFaceTuningChange,
                    phoneBatterySaver = phoneBatterySaver,
                    legacyStill = look.stillAnimal,
                    onLegacyStill = { onLookChange(look.copy(stillAnimal = it)) },
                    onOpenVoices = onOpenVoices,
                )
            }

            // The palette the faces paint with (owner's pick 5A, 2026-12-13):
            // the OKLCH redo by default, the classic one a tap away.
            item(key = "palette") {
                Section("Palette") {
                    Plate {
                        Setting(title = "Face colours", caption = paletteScheme.detail) {
                            Choices(
                                options = PaletteScheme.entries,
                                isSelected = { it == paletteScheme },
                                label = { it.label },
                                onPick = onPickPaletteScheme,
                            )
                        }
                    }
                }
            }

            item(key = "colours") {
                Section("State colours") {
                    Plate {
                        // The approval look (2026-12-14): how the face shows
                        // "waiting on you", so it no longer reads as listening.
                        // A look is the approval and listening colours plus
                        // approval's clock, worked out from the bindings - so
                        // a colour picked by hand below simply leaves none of
                        // the three marked.
                        val approvalLook = ApprovalLook.of(bindings)
                        Setting(
                            title = "When Atlas waits for your yes",
                            caption = approvalLook?.detail
                                ?: "Your own colours. Pick one of these to go back to a set look.",
                        ) {
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                ApprovalLook.entries.forEach { entry ->
                                    OptionChip(
                                        label = entry.label,
                                        isSelected = entry == approvalLook,
                                        onClick = { onPickApprovalLook(entry) },
                                    )
                                }
                            }
                        }
                        Gap(12)
                        FaceState.entries.forEach { state ->
                            val binding = bindings.of(state)
                            Row(
                                Modifier.fillMaxWidth().padding(vertical = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Box(
                                    Modifier
                                        .size(16.dp)
                                        .clip(CircleShape)
                                        .background(
                                            binding.tint ?: chrome.textMid,
                                        )
                                        .then(
                                            if (binding.tint == null) {
                                                Modifier.border(1.dp, chrome.hairlineFocus, CircleShape)
                                            } else {
                                                Modifier
                                            },
                                        ),
                                )
                                Spacer(Modifier.width(12.dp))
                                Text(
                                    state.name.lowercase().replaceFirstChar { it.uppercase() },
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = chrome.textHi,
                                    modifier = Modifier.weight(1f),
                                )
                                // Plain words, not the spec's ids: "sweep" and
                                // "temperature" are jargon to anyone who has not
                                // read the visual spec (custom-10).
                                Pill(plainPattern(binding.pattern))
                            }
                        }
                        Gap(10)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Quiet("Randomise", onClick = { roll("New colours.", onRandomise) })
                            Quiet(
                                "Reset",
                                color = chrome.textMid,
                                onClick = { roll("Colours reset to the defaults.", onResetBindings) },
                            )
                        }
                        undoLine()
                        Gap(6)
                        Text(
                            // Convention, never randomised. A green alarm is a
                            // design you have to explain. Approval's own colour
                            // is the look above, so this no longer names it.
                            "Randomise leaves approval, error, standby and banked alone. " +
                                "Something wrong is always rose.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }

            // Everything else, closed until asked for. The owner found the
            // full list too much on one screen; none of it is needed to set
            // the app up, and each control keeps working exactly as before.
            item(key = "more") {
                Plate {
                    SwitchRow(
                        title = "More options",
                        detail = if (moreOpen) null else "Glow, motion, text size, font, spacing and how Home behaves.",
                        checked = moreOpen,
                        onChange = { moreOpen = it },
                    )
                    if (moreOpen) {
                        Gap(12)
                        Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                            val share = (look.faceFraction * 100).roundToInt()
                            Setting(
                                title = "Face share of Home · $share%",
                                caption = "How much of Home the face's panel takes. Dragging " +
                                    "the handle on Home sets this too.",
                            ) {
                                Choices(
                                    options = FACE_SHARES,
                                    isSelected = { near(it, look.faceFraction) },
                                    label = { "${(it * 100).roundToInt()}%" },
                                    onPick = { onLookChange(look.copy(faceFraction = it)) },
                                )
                            }
                            Column {
                                SwitchRow(
                                    title = "Make room for approvals",
                                    detail = "Shrinks the face while something is waiting for you, " +
                                        "so Approve and Deny are on screen. It never decides anything.",
                                    checked = look.makeRoomForApprovals,
                                    onChange = { onLookChange(look.copy(makeRoomForApprovals = it)) },
                                )
                                SwitchRow(
                                    title = "Shrink the face while typing",
                                    detail = null,
                                    checked = look.shrinkWhileTyping,
                                    onChange = { onLookChange(look.copy(shrinkWhileTyping = it)) },
                                )
                                SwitchRow(
                                    title = "Follow the reply",
                                    detail = "Keeps the newest words of a reply in view as they arrive.",
                                    checked = look.followReply,
                                    onChange = { onLookChange(look.copy(followReply = it)) },
                                )
                            }
                            Setting(title = "Tapping the face") {
                                Choices(
                                    options = listOf(true, false),
                                    isSelected = { it == look.tapFaceOpensMind },
                                    label = { if (it) "Opens the Brain" else "Does nothing" },
                                    onPick = { onLookChange(look.copy(tapFaceOpensMind = it)) },
                                )
                            }
                            Setting(
                                title = "Glow",
                                caption = "A share of the theme's own glow. It can only dim it, " +
                                    "never brighten it.",
                            ) {
                                Choices(
                                    options = GLOWS,
                                    isSelected = { near(it, look.glow) },
                                    label = { "${(it * 100).roundToInt()}%" },
                                    onPick = { onLookChange(look.copy(glow = it)) },
                                )
                            }
                            // The one Motion setting (2026-12-21, ui/theme/MotionStyle.kt).
                            Setting(
                                title = com.jarvis.client.ui.theme.MotionWords.TITLE,
                                caption = com.jarvis.client.ui.theme.MotionWords.CAPTION + " " +
                                    look.motionChoice.style.line,
                            ) {
                                // Rows of three, as Face size has: seven in one
                                // row broke the words letter by letter.
                                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    com.jarvis.client.ui.theme.MotionStyle.entries.chunked(3).forEach { row ->
                                        Choices(
                                            options = row,
                                            isSelected = { it == look.motionChoice.style },
                                            label = { it.label },
                                            onPick = {
                                                onLookChange(look.copy(motionChoice = look.motionChoice.copy(style = it)))
                                            },
                                        )
                                    }
                                }
                            }
                            Setting(
                                title = com.jarvis.client.ui.theme.MotionWords.SPEED_TITLE,
                                caption = com.jarvis.client.ui.theme.MotionWords.SPEED_CAPTION,
                            ) {
                                Choices(
                                    options = com.jarvis.client.ui.theme.AnimationSpeed.entries,
                                    isSelected = { it == look.motionChoice.speed },
                                    label = { it.label },
                                    onPick = {
                                        onLookChange(look.copy(motionChoice = look.motionChoice.copy(speed = it)))
                                    },
                                )
                            }
                            Setting(
                                title = com.jarvis.client.ui.theme.MotionWords.COLOURS_TITLE,
                                caption = com.jarvis.client.ui.theme.MotionWords.COLOURS_CAPTION,
                            ) {
                                Choices(
                                    options = listOf(true, false),
                                    isSelected = { it == look.motionChoice.themeColours },
                                    label = { if (it) "On" else "Off" },
                                    onPick = {
                                        onLookChange(look.copy(motionChoice = look.motionChoice.copy(themeColours = it)))
                                    },
                                )
                            }
                            Setting(
                                title = com.jarvis.client.ui.theme.StartupStyle.TITLE,
                                caption = com.jarvis.client.ui.theme.StartupStyle.CAPTION,
                            ) {
                                Choices(
                                    options = com.jarvis.client.ui.theme.StartupStyle.entries,
                                    isSelected = { it == look.startupAnimation },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(startupAnimation = it)) },
                                )
                            }
                            Setting(title = com.jarvis.client.ui.theme.StartupStyle.COLOUR_TITLE) {
                                Choices(
                                    options = com.jarvis.client.ui.theme.StartupColour.entries,
                                    isSelected = { it == look.startupColour },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(startupColour = it)) },
                                )
                            }
                            // Saved when the finger lifts.
                            var startupSpeed by remember(look.startupSpeed, look.startupAnimation) {
                                mutableFloatStateOf(
                                    com.jarvis.client.ui.theme.StartupStyle.speed(
                                        look.startupSpeed, look.startupAnimation,
                                    ),
                                )
                            }
                            Setting(
                                title = com.jarvis.client.ui.theme.StartupStyle.SPEED_TITLE + ": " +
                                    com.jarvis.client.ui.theme.StartupStyle.speedText(startupSpeed),
                                caption = com.jarvis.client.ui.theme.StartupStyle.SPEED_CAPTION,
                            ) {
                                Slider(
                                    value = startupSpeed,
                                    onValueChange = { startupSpeed = it },
                                    onValueChangeFinished = {
                                        onLookChange(look.copy(startupSpeed = startupSpeed))
                                    },
                                    valueRange = com.jarvis.client.ui.theme.StartupStyle.SPEED_MIN..
                                        com.jarvis.client.ui.theme.StartupStyle.SPEED_MAX,
                                )
                            }
                            if (look.motionChoice.style == com.jarvis.client.ui.theme.MotionStyle.CUSTOM) {
                                for (area in com.jarvis.client.ui.theme.MotionArea.entries) {
                                    Setting(title = area.label) {
                                        Choices(
                                            options = listOf(true, false),
                                            isSelected = { it != (area in look.motionChoice.off) },
                                            label = { if (it) "Moves" else "Still" },
                                            onPick = {
                                                onLookChange(
                                                    look.copy(motionChoice = look.motionChoice.withArea(area, it)),
                                                )
                                            },
                                        )
                                    }
                                }
                            }
                            // "Keep the animal still" moved to Animal options
                            // (2026-09-28): shared with the desktop now.
                            Setting(title = "Spacing") {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.compact },
                                    label = { if (it) "Compact" else "Comfortable" },
                                    onPick = { onLookChange(look.copy(compact = it)) },
                                )
                            }
                            Setting(title = "Corners") {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.sharp },
                                    label = { if (it) "Sharp" else "Rounded" },
                                    onPick = { onLookChange(look.copy(sharp = it)) },
                                )
                            }
                            Setting(
                                title = "Text size",
                                caption = "100% follows your phone's own text size. The others are " +
                                    "a step up or down from it.",
                            ) {
                                Choices(
                                    options = TEXT_SCALES,
                                    isSelected = { near(it, look.textScale) },
                                    label = { "${(it * 100).roundToInt()}%" },
                                    onPick = { onLookChange(look.copy(textScale = it)) },
                                )
                            }
                            Setting(
                                title = "Font",
                                caption = "Easy to read is made to keep similar letters apart.",
                            ) {
                                Choices(
                                    options = com.jarvis.client.data.FontPref.entries,
                                    isSelected = { it == look.textFont },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(textFont = it)) },
                                )
                            }
                            Setting(title = "Panel edges") {
                                Choices(
                                    options = EdgePref.entries,
                                    isSelected = { it == look.edges },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(edges = it)) },
                                )
                            }
                            // The glass look (2026-12-19, Glass.kt and WidgetGlass.kt).
                            Setting(
                                title = com.jarvis.client.ui.theme.GlassWords.TITLE,
                                caption = if (
                                    look.glass != com.jarvis.client.data.GlassPref.OFF &&
                                    LocalChrome.current.id == com.jarvis.client.ui.theme.Themes.CONTRAST.id
                                ) {
                                    com.jarvis.client.ui.theme.GlassWords.CONTRAST_NOTE
                                } else {
                                    com.jarvis.client.ui.theme.GlassWords.CAPTION
                                },
                            ) {
                                Choices(
                                    options = com.jarvis.client.data.GlassPref.entries,
                                    isSelected = { it == look.glass },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(glass = it)) },
                                )
                            }
                            Setting(
                                title = com.jarvis.client.ui.theme.GlassWords.LEVEL_TITLE,
                                caption = com.jarvis.client.ui.theme.GlassWords.LEVEL_CAPTION,
                            ) {
                                Choices(
                                    options = com.jarvis.client.data.GlassLevel.entries,
                                    isSelected = { it == look.glassLevel },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(glassLevel = it)) },
                                )
                            }
                            // The Liquid Glass theme (2026-12-30, Liquid.kt).
                            Setting(
                                title = com.jarvis.client.ui.theme.LiquidWords.TITLE,
                                caption = if (
                                    look.liquid &&
                                    LocalChrome.current.id == com.jarvis.client.ui.theme.Themes.CONTRAST.id
                                ) {
                                    com.jarvis.client.ui.theme.LiquidWords.CONTRAST_NOTE
                                } else {
                                    com.jarvis.client.ui.theme.LiquidWords.CAPTION
                                },
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.liquid },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(liquid = it)) },
                                )
                            }
                            if (look.liquid) {
                                Setting(
                                    title = com.jarvis.client.ui.theme.LiquidWords.CLEAR_TITLE +
                                        ": ${look.liquidClear}%",
                                    caption = com.jarvis.client.ui.theme.LiquidWords.CLEAR_CAPTION,
                                ) {
                                    // Saved when the finger lifts, not on every
                                    // step of the drag.
                                    var dragged by remember(look.liquidClear) {
                                        mutableFloatStateOf(look.liquidClear.toFloat())
                                    }
                                    Slider(
                                        value = dragged,
                                        onValueChange = { dragged = it },
                                        onValueChangeFinished = {
                                            onLookChange(look.copy(liquidClear = dragged.roundToInt()))
                                        },
                                        valueRange = 0f..100f,
                                    )
                                }
                            }
                            // How switches move (2026-12-20, SwitchStyle.kt).
                            Setting(
                                title = com.jarvis.client.ui.theme.SwitchStyleWords.TITLE,
                                caption = com.jarvis.client.ui.theme.SwitchStyleWords.CAPTION,
                            ) {
                                Choices(
                                    options = com.jarvis.client.data.SwitchStylePref.entries,
                                    isSelected = { it == look.toggleStyle },
                                    label = { it.label },
                                    onPick = { onLookChange(look.copy(toggleStyle = it)) },
                                )
                            }
                            // Simple Home (2026-12-26, SimpleHome.kt).
                            Setting(
                                title = SimpleHome.TITLE,
                                caption = SimpleHome.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.simpleHome },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(simpleHome = it)) },
                                )
                            }
                            // Dots on the tabs row (2026-12-19, ui/TabDots.kt).
                            Setting(
                                title = com.jarvis.client.ui.TabDots.TITLE,
                                caption = com.jarvis.client.ui.TabDots.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.tabDots },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(tabDots = it)) },
                                )
                            }
                            // Thumbs under every answer (2026-12-19).
                            Setting(
                                title = "Thumbs under answers",
                                caption = "Thumbs up and down right under each answer, the same as Right " +
                                    "and Wrong in the answer's menu. Off keeps them in the menu only.",
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.answerThumbs },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(answerThumbs = it)) },
                                )
                            }
                            // Job cards under answers (2026-12-19, net/JobCard.kt).
                            Setting(
                                title = com.jarvis.client.net.JobCard.TITLE,
                                caption = com.jarvis.client.net.JobCard.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.jobCard },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(jobCard = it)) },
                                )
                            }
                            // The task board (2026-12-19, net/TaskBoard.kt).
                            Setting(
                                title = com.jarvis.client.net.TaskBoard.TITLE,
                                caption = com.jarvis.client.net.TaskBoard.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.taskBoard },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(taskBoard = it)) },
                                )
                            }
                            // Steps under answers (2026-12-19, net/AnswerSteps.kt).
                            Setting(
                                title = com.jarvis.client.net.AnswerSteps.TITLE,
                                caption = com.jarvis.client.net.AnswerSteps.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.answerSteps },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(answerSteps = it)) },
                                )
                            }
                            // Tokens and speed (2026-12-22, net/AnswerUsage.kt).
                            Setting(
                                title = com.jarvis.client.net.AnswerUsage.TITLE,
                                caption = com.jarvis.client.net.AnswerUsage.CAPTION,
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.answerUsage },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(answerUsage = it)) },
                                )
                            }
                            // The floating "Atlas needs you" card (2026-12-19, net/NeedsYouCard.kt).
                            Setting(
                                title = "Floating needs-you card",
                                caption = "A small card in the corner of every screen but Home while approval " +
                                    "cards wait: a preview you can scroll and swipe through, and Answer to " +
                                    "open one. It never approves anything. It takes the place of the " +
                                    "\"Open the card\" line.",
                            ) {
                                Choices(
                                    options = listOf(false, true),
                                    isSelected = { it == look.needsYouCard },
                                    label = { if (it) "On" else "Off" },
                                    onPick = { onLookChange(look.copy(needsYouCard = it)) },
                                )
                            }
                            Setting(
                                title = "Screen transitions",
                                caption = "Always off when the phone asks for less animation.",
                            ) {
                                Choices(
                                    options = listOf(true, false),
                                    isSelected = { it == look.transitions },
                                    label = { if (it) "Standard" else "Off" },
                                    onPick = { onLookChange(look.copy(transitions = it)) },
                                )
                            }
                        }
                    }
                }
            }

            item(key = "tail") { Gap(24) }
        }
    }
}

/** Choices for the face's share of Home. 35% and 75% are the presets' own values. */
private val FACE_SHARES = listOf(0.20f, 0.35f, 0.50f, 0.65f, 0.75f, 0.85f)

/** Glow levels. 60% is Night's. Never above 100%: glow only dims. */
private val GLOWS = listOf(0.25f, 0.40f, 0.60f, 0.80f, 1f)

/** Text size, on top of the phone's own. 110% is Outdoor's. */
private val TEXT_SCALES = com.jarvis.client.net.AppSettingRoute.TEXT_SCALES

/**
 * Close enough to count as the same choice. A dragged face share is any
 * number at all, so exact equality would light up nothing even when the drag
 * landed on 75% to the eye.
 */
internal fun near(a: Float, b: Float): Boolean = abs(a - b) < 0.005f

/** The spec's pattern ids, in words a person would use. Unknown ids fall back to the id. */
private val PLAIN_PATTERN_NAMES: Map<Pattern, String> = mapOf(
    Pattern.SOLID to "Steady",
    Pattern.RAINBOW to "Rainbow",
    Pattern.CYCLE to "Colour steps",
    Pattern.BREATHE to "Slow breath",
    Pattern.PULSE to "Pulse",
    Pattern.GRADIENT to "Two-colour drift",
    Pattern.SWEEP to "Colour sweep",
    Pattern.COMET to "Comet",
    Pattern.FLICKER to "Flicker",
    Pattern.REACTIVE to "Follows the voice",
    Pattern.TEMPERATURE to "Warms up",
    Pattern.STROBE to "Flash",
)

internal fun plainPattern(p: Pattern): String = PLAIN_PATTERN_NAMES[p] ?: p.id

/**
 * The two top-level groups, "On this phone" and "Shared with your desktop".
 * Marked as headings so a screen reader can jump between them.
 */
@Composable
private fun GroupHeader(title: String, detail: String) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth()) {
        Text(
            title,
            style = MaterialTheme.typography.titleMedium,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Gap(4)
        Text(
            detail,
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
    }
}

/** One labelled control inside a plate: a title, the control, and an optional line under it. */
@Composable
internal fun Setting(
    title: String,
    caption: String? = null,
    content: @Composable () -> Unit,
) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth()) {
        Text(
            title,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi,
        )
        Gap(6)
        content()
        if (caption != null) {
            Gap(4)
            Text(
                caption,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
            )
        }
    }
}

/** A row of equal-width [OptionChip]s, exactly one of which is normally selected. */
@Composable
internal fun <T> Choices(
    options: List<T>,
    isSelected: (T) -> Boolean,
    label: (T) -> String,
    onPick: (T) -> Unit,
    enabled: Boolean = true,
) {
    Row(
        Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        options.forEach { option ->
            OptionChip(
                label = label(option),
                isSelected = isSelected(option),
                modifier = Modifier.weight(1f),
                enabled = enabled,
                onClick = { onPick(option) },
            )
        }
    }
}

/**
 * One choice among several.
 *
 * Told apart by fill as well as colour, and announced as a selected or
 * unselected radio button (a11y-8) rather than as one more "button" - which
 * is all `pressable`'s default role could say, so the chosen option sounded
 * exactly like every other one.
 *
 * The touch-target modifier comes FIRST (a11y-12): placed after the padding
 * it grows the painted pill itself to 48dp; placed first it grows only the
 * area that answers a tap.
 */
@Composable
internal fun OptionChip(
    label: String,
    isSelected: Boolean,
    modifier: Modifier = Modifier,
    /** False: shown, but greyed and not tappable (e.g. while Battery saver overrides it). */
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.chipShape
    Box(
        modifier
            .minimumInteractiveComponentSize()
            .semantics { selected = isSelected }
            .clip(shape)
            .background(if (isSelected && enabled) accent else chrome.surface2)
            .pressable(enabled = enabled, role = Role.RadioButton, onClick = onClick)
            .padding(horizontal = 6.dp, vertical = 9.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelMedium,
            color = when {
                !enabled -> chrome.textLo
                isSelected -> chrome.surface0
                else -> chrome.textMid
            },
            textAlign = TextAlign.Center,
        )
    }
}

/**
 * A label and a switch, where the WHOLE row is the control.
 *
 * a11y-8: the switch used to be a separate focus stop with no name - TalkBack
 * read "Switch, off" and then, separately, the words beside it. Now the row
 * is one toggleable with the Switch role, so it is read as "Follow the
 * system, switch, on", and a tap anywhere on the words flips it.
 *
 * visual-11: the drawn switch is this app's own `Toggle` now, not the stock
 * Material one. It is hidden from TalkBack (the row already is the switch)
 * but still answers a finger with the same [onChange]. It is NOT given a
 * no-op callback: the Toggle's own touch area takes the tap before the row
 * sees it, so a no-op there would make the one part that looks like a switch
 * the one part that does nothing.
 *
 * NULL MEANS NOT KNOWN (2026-11-18, the settings audit). When the PC has not
 * answered, the row cannot know which way the switch is: [checked] is null,
 * NO switch is drawn, and the row is not tappable. A null position is never
 * painted in the off slot, because "off" and "could not ask" are not the same
 * thing and only one of them is safe to believe - the rule this app already
 * writes down in `VoiceSwitchesPlate.kt` and in the voice-check card. The
 * words in [detail] say it instead, and they come from the same row object as
 * the position (`net/StateRow.kt`), so the tick and the sentence cannot
 * disagree.
 */
@Composable
internal fun SwitchRow(
    title: String,
    detail: String?,
    /**
     * The switch's position, or null when it is not known - and then no switch
     * is drawn and the row cannot be pressed.
     */
    checked: Boolean?,
    onChange: (Boolean) -> Unit,
    /** False: shown as it is, but cannot be changed here (the phone is holding it). */
    enabled: Boolean = true,
    /** A big switch: it charges up when turned on (SwitchStyle.kt). */
    big: Boolean = false,
) {
    val chrome = LocalChrome.current
    // Keyed by the name, so a list that changes never animates one row's
    // switch because another took its place - and by whether the position is
    // known, so the PC's first answer is drawn, not celebrated.
    val move = key(title, checked != null) { rememberSwitchMove(checked == true, big) }
    val modifier = Modifier
        .fillMaxWidth()
        .chargeSweep(move)
        .heightIn(min = 48.dp)
        .then(
            if (checked != null) {
                Modifier.toggleable(
                    value = checked,
                    interactionSource = remember { MutableInteractionSource() },
                    // No ripple, like every other control built on `pressable`.
                    indication = null,
                    enabled = enabled,
                    role = Role.Switch,
                    onValueChange = onChange,
                )
            } else {
                Modifier
            },
        )
        .padding(vertical = 4.dp)
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(
                title,
                style = MaterialTheme.typography.bodyLarge,
                color = chrome.textHi,
            )
            if (detail != null) {
                Gap(2)
                Text(
                    detail,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
        }
        Spacer(Modifier.width(12.dp))
        // This app's own Toggle, in a box that hides it from TalkBack: the
        // row above is already the one switch a screen reader hears, with
        // its name, so the Toggle's own switch node would be a second, nameless
        // stop for the same setting. A finger on the Toggle itself still flips
        // it - semantics are only what TalkBack reads, not what takes touches -
        // and it calls the same `onChange` the row does.
        checked?.let { position ->
            Box(Modifier.clearAndSetSemantics { }) {
                Toggle(
                    checked = position,
                    onCheckedChange = onChange,
                    enabled = enabled,
                    big = big,
                    move = move,
                )
            }
        }
    }
}

/**
 * A theme row with a STATIC swatch.
 *
 * Static on purpose: a picker showing six live mini-reactors is the
 * cross-surface flash bug the spec already recorded, and six animated canvases
 * is several times the frame budget a phone has.
 *
 * The chosen row is marked three ways, none of them colour alone: a thicker
 * accent border, a drawn check mark (visual-11, replacing a "●" glyph that
 * TalkBack read aloud as a character), and the selected state a screen reader
 * announces (a11y-8).
 */
@Composable
private fun ThemeRow(
    theme: Chrome,
    isSelected: Boolean,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.cardShape
    Row(
        Modifier
            .fillMaxWidth()
            .semantics { selected = isSelected }
            .clip(shape)
            .background(chrome.surface1)
            .border(
                if (isSelected) 1.5.dp else 1.dp,
                if (isSelected) accent else chrome.hairline,
                shape,
            )
            .pressable(enabled = enabled, role = Role.RadioButton, onClick = onClick)
            .padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Swatch(theme)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(
                theme.label,
                style = MaterialTheme.typography.bodyLarge,
                color = chrome.textHi,
            )
            Gap(2)
            Text(
                theme.blurb,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        if (isSelected) {
            Spacer(Modifier.width(8.dp))
            CheckMark(accent)
        }
    }
}

/**
 * A drawn tick. Two strokes rather than a font glyph, so it looks the same on
 * every phone's font and is never read aloud - the row's selected state says
 * it in words instead.
 */
@Composable
private fun CheckMark(color: Color) {
    Canvas(Modifier.size(18.dp)) {
        val w = size.width
        val h = size.height
        val stroke = 2.dp.toPx()
        val corner = Offset(w * 0.40f, h * 0.74f)
        drawLine(
            color = color,
            start = Offset(w * 0.16f, h * 0.50f),
            end = corner,
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = corner,
            end = Offset(w * 0.86f, h * 0.24f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

/** Four flat bands: the ground, a card, the text, and the semantic trio. */
@Composable
private fun Swatch(theme: Chrome) {
    Column(
        Modifier
            .size(width = 44.dp, height = 44.dp)
            .clip(RoundedCornerShape(9.dp))
            .background(theme.surface0),
    ) {
        Box(Modifier.fillMaxWidth().height(14.dp).background(theme.surface1))
        Row(Modifier.fillMaxWidth().height(8.dp)) {
            Box(Modifier.weight(1f).fillMaxWidth().background(theme.textHi))
            Box(Modifier.weight(1f).fillMaxWidth().background(theme.textMid))
        }
        Spacer(Modifier.weight(1f))
        Row(Modifier.fillMaxWidth().height(10.dp)) {
            Box(Modifier.weight(1f).fillMaxWidth().background(theme.okMark))
            Box(Modifier.weight(1f).fillMaxWidth().background(theme.warnMark))
            Box(Modifier.weight(1f).fillMaxWidth().background(theme.badMark))
        }
    }
}

/**
 * One face in the still-picture picker (visual-11's "specimen cards"): a
 * still frame of the face on the theme's well, with its name under it. Handed
 * to [AppearanceScreen] as its `faceTile` by MainActivity.
 *
 * Still, never live - see the ONE-live-preview note on the preview above.
 * [FaceThumbnail] draws a single frame and runs no animation loop, so twenty
 * of these are twenty drawings made once, not twenty clocks and twenty flash
 * governors.
 *
 * The chosen face is marked without relying on colour alone: a thicker border
 * (2dp against 1dp) in the accent, the name in the main text colour, and the
 * selected state a screen reader announces (a11y-8). The picture has no
 * description of its own; the name under it is the tile's label.
 */
@Composable
fun FaceSpecimen(
    face: Face,
    bindings: Bindings,
    isSelected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val radii = LocalRadii.current
    Column(
        modifier
            .fillMaxWidth()
            .semantics { selected = isSelected }
            .clip(radii.controlShape)
            .border(
                if (isSelected) 2.dp else 1.dp,
                if (isSelected) accent else chrome.hairline,
                radii.controlShape,
            )
            .pressable(role = Role.RadioButton, onClick = onClick)
            .padding(6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        FaceThumbnail(
            face = face,
            bindings = bindings,
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(1f)
                .clip(radii.insetShape)
                .background(chrome.well),
            // The same ground Home and the live preview use.
            background = chrome.well,
        )
        Gap(4)
        Text(
            face.name,
            style = MaterialTheme.typography.labelMedium,
            color = if (isSelected) chrome.textHi else chrome.textMid,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/**
 * One face in the name-only picker.
 *
 * a11y-12: `minimumInteractiveComponentSize` used to sit at the END of this
 * chain, innermost, where it grew the text's own box to 48dp before the
 * padding and background wrapped it - so the painted pill came out about
 * 66dp tall, not the ~38dp its comment promised. First in the chain, it
 * grows only the area that answers a tap, and the pill keeps its size.
 */
@Composable
private fun FaceChip(face: Face, isSelected: Boolean, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.chipShape
    Text(
        face.name,
        style = MaterialTheme.typography.labelMedium,
        color = if (isSelected) chrome.surface0 else chrome.textMid,
        modifier = Modifier
            .minimumInteractiveComponentSize()
            .semantics { selected = isSelected }
            .clip(shape)
            .background(if (isSelected) accent else chrome.surface2)
            .pressable(role = Role.RadioButton, onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 9.dp),
    )
}

/**
 * Steps the preview above through all eight states on its own, four seconds
 * apart, so trying out colours doesn't mean tapping through them by hand. The
 * label names whichever state is currently showing once running, since that
 * is the one piece of information a glance at the chip cannot otherwise give.
 *
 * An on/off control, so it is announced as a switch with its state in words
 * (a11y-8) rather than as a button whose label happens to change. Touch
 * target first in the chain, for the reason [FaceChip] gives.
 */
/**
 * The Galaxy's looks: the three featured ones, then "More looks", which opens
 * the rest (the owner's choice, 2026-11-30). Nothing is removed. Closed over
 * the chosen look, the button names it and is filled like a chosen chip.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GalaxyLookPicker(chosen: GalaxyLook, onPick: (GalaxyLook) -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        GalaxyLook.FEATURED.forEach { entry ->
            OptionChip(entry.label, isSelected = entry == chosen, onClick = { onPick(entry) })
        }
        MoreLooksChip(
            label = GalaxyLook.moreButtonLabel(chosen, open),
            open = open,
            holdsChosen = !open && chosen in GalaxyLook.MORE,
            onClick = { open = !open },
        )
        if (open) {
            GalaxyLook.MORE.forEach { entry ->
                OptionChip(entry.label, isSelected = entry == chosen, onClick = { onPick(entry) })
            }
        }
    }
}

/** The button that opens and closes the extra looks: shaped like [OptionChip],
 *  but a button with an open/closed state rather than one of the choices. */
@Composable
private fun MoreLooksChip(label: String, open: Boolean, holdsChosen: Boolean, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.chipShape
    Text(
        if (open) "$label \u25B4" else "$label \u25BE",
        style = MaterialTheme.typography.labelMedium,
        color = if (holdsChosen) chrome.surface0 else chrome.textMid,
        modifier = Modifier
            .minimumInteractiveComponentSize()
            .semantics {
                contentDescription = label
                stateDescription = if (open) "Open" else "Closed"
            }
            .clip(shape)
            .background(if (holdsChosen) accent else chrome.surface2)
            .pressable(onClick = onClick)
            .padding(horizontal = 6.dp, vertical = 9.dp),
    )
}

@Composable
private fun CycleStatesChip(active: Boolean, previewing: FaceState, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.chipShape
    val label = if (active) {
        "Cycling · " + previewing.name.lowercase().replaceFirstChar { it.uppercase() }
    } else {
        "Cycle states"
    }
    Text(
        label,
        style = MaterialTheme.typography.labelMedium,
        color = if (active) chrome.surface0 else chrome.textMid,
        modifier = Modifier
            .minimumInteractiveComponentSize()
            .semantics { stateDescription = if (active) "On" else "Off" }
            .clip(shape)
            .background(if (active) accent else chrome.surface2)
            .pressable(role = Role.Switch, onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 9.dp),
    )
}
