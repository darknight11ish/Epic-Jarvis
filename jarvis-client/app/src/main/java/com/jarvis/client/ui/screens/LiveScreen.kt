package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSparks
import com.jarvis.client.ui.parts.chargeSweep
import androidx.compose.runtime.key
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.jarvis.client.FaceState
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.LiveEnd
import com.jarvis.client.data.LiveLookStore
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.Face
import com.jarvis.client.face.FaceView
import com.jarvis.client.net.Provenance
import com.jarvis.client.ui.LiveFullScreen
import com.jarvis.client.ui.LiveLook
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import com.jarvis.client.voice.BargeIn
import com.jarvis.client.voice.LiveMicGate
import com.jarvis.client.voice.LiveRules
import com.jarvis.client.voice.VoiceSession
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Atlas's own face on the Live screen, and the state it is in.
 *
 * Built by MainActivity from exactly the values Home hands `FaceView` - the
 * same `JarvisRuntime.face`/`faceOffline`/`faceFocusQuiet`/`faceSerious` and
 * the same microphone and speaker levels - so the two screens cannot drift
 * into two different faces. This is a holder for those values, never a second
 * face implementation: one source for the faces (docs/CRITTERS.md).
 *
 * App lock changes nothing here. The owner's decision of 2026-09-27 is that
 * neither face is hidden or blanked while locked, and that it shows the same
 * connectivity and listening state as always; [offline] is the same
 * `JarvisRuntime.faceOffline` Home reads, and `FaceShellRules` turns it into
 * the hollow ring and the words. Nothing in this file reads the lock.
 */
data class LiveFace(
    val state: FaceState,
    val face: Face,
    val bindings: Bindings,
    val offline: Boolean,
    val focusQuiet: Boolean,
    val serious: Boolean,
    /** Cards waiting: the still ring's marks, the same as Home's. */
    val notches: Int,
    val glow: Float,
    val calmMotion: Boolean,
    val stillAnimal: Boolean,
    val micLevel: State<Float>,
    val speechLevel: State<Float?>,
    val speechMouth: (FloatArray) -> Boolean,
)

/**
 * The face's share of the room below the status line, against the scrolling
 * remainder's 1: about three fifths of what is left, so it is clearly the
 * largest thing on the screen without pushing the talk button off a short one.
 */
private const val LIVE_FACE_WEIGHT = 1.6f

/** The one line that says how to stop (the owner, 2026-12-29: just this). */
internal const val LIVE_STOP_LINE = "Say \"Okay Atlas, that's all for now\" to stop."

/** The top bar's way to Live's own settings (2026-12-14). */
internal const val LIVE_SETTINGS = "Live settings"

/**
 * The face, filling whatever the caller's [modifier] gives it.
 *
 * No tick ring and no tap-to-open-Brain here: Live is not Home, and a stray
 * tap on the face must not walk out of a live session. The face's own press
 * ring and petting still work, because FaceView answers its own touches.
 */
@Composable
private fun LiveFacePane(face: LiveFace, modifier: Modifier = Modifier) {
    val chrome = LocalChrome.current
    Box(
        modifier
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .clip(LocalRadii.current.shellShape)
            .background(chrome.well),
        contentAlignment = Alignment.Center,
    ) {
        FaceView(
            state = face.state,
            notches = face.notches,
            face = face.face,
            bindings = face.bindings,
            offline = face.offline,
            focusQuiet = face.focusQuiet,
            serious = face.serious,
            glow = face.glow,
            calmMotion = face.calmMotion,
            stillMotion = face.stillAnimal,
            // Read from the frame loop, never in composition: the microphone
            // delivers about fifty levels a second (the same reason Home
            // passes lambdas).
            micLevel = { face.micLevel.value },
            speechLevel = { face.speechLevel.value },
            speechMouth = face.speechMouth,
            background = chrome.well,
            modifier = Modifier.fillMaxSize(),
        )
    }
}

/**
 * Atlas Live on this phone (the owner's decision and answers of
 * 2026-09-28; docs/LIVE-DESIGN.md): a back-and-forth voice conversation the
 * owner starts and ends here. The sign is always on this screen, on Home and
 * in the notification while Live is on; the words are the PC's fixed ones
 * ([LiveRules.sign]).
 *
 * - Start (no card; held on a stale link; the PC refuses it until the
 *   owner's voice is trained - then a "Train my voice" button). End Live is
 *   never held, and never waits for another button's answer.
 * - Mic off closes the microphone; the session and its time carry on.
 * - "Heard you - thinking" at once when a sentence passed the voice check;
 *   "Didn't catch that - say a bit more" for a clip too short to check.
 * - JARVIS'S FACE IS THE SCREEN'S CENTRE OF GRAVITY (the owner, 2026-10-13:
 *   "when i start jarvis live, i dont see the face of jarvis, that is
 *   incredibly important and should be the largest part of my phone
 *   screen"). This screen drew no face at all before that. The face is the
 *   SAME `FaceView` Home draws, built from the same values MainActivity hands
 *   it ([LiveFace]) - one source for the faces, never a second implementation
 *   (docs/CRITTERS.md) - and it takes the larger share of the screen, with
 *   the sign, the captions and the buttons scrolling in what is left.
 * - This Live session's question and answer as captions (side talk shows
 *   "(not for Atlas)"), and the tap buttons after a spoken question, which
 *   send those words as TYPED ones - answered on screen, keeping Live open.
 * - THERE IS NO TYPING BOX (the owner, 2026-10-13: "if im in jarvis live i
 *   probably dont need the type to jarvis typed answers stay on screen").
 *   Live is the face, the talk button and captions. The one way words that
 *   are not speech reach a Live turn is the "Shared text" chip below, handed
 *   over by "Talk about this in Live" in the Share sheet, which the owner
 *   taps Send on.
 * - A card of this session waiting: speech pauses and the microphone closes
 *   until it is decided - by tapping, on Home ("Show the card").
 * - Live on the PC: "Atlas Live is on your PC" and "Move it here".
 * - The screen stays on while Live is on and this screen shows - never after
 *   it ends (the review's #1: it kept the phone awake and unlocked). The
 *   camera switch appears only when the PC says it is ready - it is off until
 *   the 12 GB graphics card is in and passes the photo test.
 * - The Live extras (the owner's decisions of 2026-09-28): text shared with
 *   "Talk about this in Live" - held here as a "Shared text" chip and sent,
 *   tagged "shared" (outside text), only when the owner taps Send. The
 *   microphone (a Bluetooth headset's is preferred) and the voice are still
 *   chosen exactly as before, but the two lines that named them at the bottom
 *   of this screen were removed on the owner's request of 2026-11-02.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LiveScreen(
    onBack: () -> Unit,
    onOpenCards: () -> Unit,
    onTrainVoice: () -> Unit,
    /** Atlas's own face, and the state it is in. Built by MainActivity. */
    face: LiveFace,
    /** Text shared with "Talk about this in Live", held until Send; or null. */
    shared: String? = null,
    onDropShared: () -> Unit = {},
    /** Checked when this card opens and on resume - a microphone can be auto-revoked (LM-3A). */
    onCheckPermission: () -> Unit = {},
    /** "[Allow microphone]": Android's own runtime ask; never starts Live on the grant. */
    onAskLiveMicrophone: () -> Unit = {},
    /** "[Open app permission settings]": the app's Android page, for a "don't ask again". */
    onOpenAppPermissionSettings: () -> Unit = {},
    /**
     * "Live settings" in the top bar (2026-12-14): Settings, opened at the
     * Limits card, whose first heading is Atlas Live (LimitsGroups). Before
     * this, Live's own settings were three taps and a long scroll away.
     */
    onOpenLiveSettings: () -> Unit = {},
    /**
     * Security's "Hide memory lists and chat history" is hiding them now - the
     * same value chat's Undo button reads. Hidden unless the caller says not.
     */
    memoryHidden: Boolean = true,
    /**
     * Room to keep clear at the bottom while the "Open the card" line (or the
     * floating needs-you card) is drawn over the screen ([BottomReserve]), so
     * it never sits on End Live, the microphone or More.
     */
    bottomReserve: Dp = 0.dp,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val status by JarvisRuntime.liveStatus.collectAsState()
    val stale by JarvisRuntime.stale.collectAsState()
    val flash by JarvisRuntime.liveFlash.collectAsState()
    val move by JarvisRuntime.liveMove.collectAsState()
    val notice by JarvisRuntime.liveNoticeText.collectAsState()
    val micBlocked by JarvisRuntime.liveMicBlocked.collectAsState()
    val chips by JarvisRuntime.voice.liveChips.collectAsState()
    // Where the last answer's seconds went, on this phone (LiveTiming, 2026-12-19).
    val timingLine by JarvisRuntime.voice.liveTiming.collectAsState()
    val phase by JarvisRuntime.voice.phase.collectAsState()
    val question by JarvisRuntime.chat.question.collectAsState()
    val carried by JarvisRuntime.chat.liveCarried.collectAsState()
    val reply by JarvisRuntime.chat.reply.collectAsState()
    // The buttons chat draws under an answer (2026-12-23); Live draws the same.
    val choices by JarvisRuntime.chat.choices.collectAsState()
    val answerButtons by JarvisRuntime.chat.answerButtons.collectAsState()
    val cloudOffer by JarvisRuntime.chat.cloudOffer.collectAsState()
    val cloudCard by JarvisRuntime.chat.cloudCard.collectAsState()
    val undoIds by JarvisRuntime.chat.undoIds.collectAsState()
    val answerAt by JarvisRuntime.chat.answerAt.collectAsState()
    val crisis by JarvisRuntime.chat.crisis.collectAsState()
    // A question card or numbered choices stand in for Live's own Yes/No chips.
    val liveChipsShown = if (choices.isEmpty() && answerButtons == null) chips else emptyList()
    // This answer's picture card (2026-12-26): Live draws it as Home does.
    val visualId by JarvisRuntime.chat.visualId.collectAsState()
    val hasExtras = choices.isNotEmpty() || answerButtons != null || cloudOffer != null ||
        undoIds.isNotEmpty() || visualId != null
    // Under the captions, in both layouts. A tap types words, as chat does,
    // and keeps Live open; it approves nothing.
    val extras: @Composable (String) -> Unit = { shownReply ->
        // The card can arrive before any words do, so it does not wait for them.
        if (!crisis && !LiveRules.isSideTalk(reply)) {
            VisualAnswerBlock(
                VisualAnswer(
                    visualId = visualId,
                    hidden = memoryHidden,
                    load = { vid -> JarvisRuntime.visualCard(vid) },
                    export = { card, format -> JarvisRuntime.exportVisual(card, format) },
                ),
            )
        }
        if (shownReply.isNotBlank() && !LiveRules.isSideTalk(reply)) {
            if (!crisis) {
                ChoiceButtons(choices, { id -> JarvisRuntime.liveTap(id) }, { JarvisRuntime.chat.dismissChoices() })
                val card = answerButtons
                if (choices.isEmpty() && card != null) {
                    Gap(6)
                    QuestionCard(card, { words ->
                        JarvisRuntime.chat.dismissAnswerButtons()
                        JarvisRuntime.liveTap(words)
                    })
                }
                val offer = cloudOffer
                if (offer != null && cloudWorthShowing(cloudCard, answerAt, reply)) {
                    CloudSecondLook(
                        offer, cloudCard, reply,
                        onSend = { scope.launch { JarvisRuntime.chat.tryCloudForLast() } },
                        onSendForSession = { kind -> scope.launch { JarvisRuntime.chat.tryCloudForSession(kind) } },
                        onNotNow = { JarvisRuntime.chat.dismissCloudOffer() },
                    )
                }
            }
            if (undoIds.isNotEmpty()) {
                UndoAnswerBlock(
                    UndoAnswer(
                        ids = undoIds,
                        hidden = memoryHidden,
                        read = JarvisRuntime::undoChangeRead,
                        undo = JarvisRuntime::undoChangeUndo,
                    ),
                )
            }
        }
    }
    val pending by JarvisRuntime.pending.collectAsState()
    val interrupt by JarvisRuntime.settings.interrupt.collectAsState()
    val security by JarvisRuntime.settings.security.collectAsState()
    val voiceStatus by JarvisRuntime.voice.status.collectAsState()
    // Temporary chat is on: a Live session is then not kept in History either
    // (the owner, 2026-09-29), so this screen says so - before it starts, too.
    val temporary by JarvisRuntime.chat.temporary.collectAsState()
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    // Ticks while a flash or an ended sign is up, so each goes away on time.
    var nowMs by remember { mutableLongStateOf(android.os.SystemClock.elapsedRealtime()) }

    LaunchedEffect(Unit) { JarvisRuntime.liveOpened() }
    // LM-3A: read the microphone FRESH each time this card opens (the owner may
    // have changed it in Android while the app was in the background).
    LaunchedEffect(Unit) { onCheckPermission() }
    LaunchedEffect(flash, status) {
        while (true) {
            nowMs = android.os.SystemClock.elapsedRealtime()
            val ended = (status?.get("state") as? kotlinx.serialization.json.JsonPrimitive)?.content == "ended"
            if (nowMs >= flash.until && !ended) break
            delay(if (nowMs < flash.until) 250 else 1000)
        }
    }
    // An old tap result does not stay for ever (the review's C8).
    LaunchedEffect(said) {
        if (said != null) {
            delay(10_000)
            said = null
        }
    }

    val on = LiveRules.onHere(status)
    // How Live is laid out on this phone (2026-12-14, the owner's "2A"):
    // full screen or classic, from Settings -> Atlas Live -> How Live looks.
    val context = LocalContext.current
    // Opened before the first frame (not in an effect), so a phone set to
    // Classic never shows one frame of the full-screen layout.
    remember(context) { LiveLookStore.load(context) }
    val look by LiveLookStore.look.collectAsState()
    // The "More" panel of the full-screen layout; closed each time Live opens.
    var more by remember { mutableStateOf(false) }
    // The screen stays on only while Live is on (the review's #1).
    val view = LocalView.current
    DisposableEffect(view, on) {
        view.keepScreenOn = on
        onDispose { view.keepScreenOn = false }
    }

    val flashing = nowMs < flash.until
    val cardHolds = remember(pending, status) { JarvisRuntime.liveCardHolds() }
    // Hands-free (2026-11-04): what the answer window is doing, if anything.
    val handsfreeNow by com.jarvis.client.JarvisRuntime.handsfreeNow.collectAsState()
    val sign = LiveRules.sign(
        status,
        stale = stale,
        thinking = flashing && flash.thinking,
        short = flashing && flash.short,
        cardShown = cardHolds,
        endedAgo = remember(status, nowMs) { JarvisRuntime.liveEndedAgo() },
    )
    val signDetail = sign.detail.ifEmpty {
        when {
            sign.stop.isEmpty() -> ""
            flashing && flash.trouble -> LiveRules.SEEN.getValue("trouble")
            flashing && flash.sideTalk -> LiveRules.SEEN.getValue("not_for_me")
            else -> ""
        }
    }
    // Live errands (2026-12-19, LiveErrands): "Listening", "Listening -
    // working on 1 errand", "Waiting for you", and once Live has ended "Atlas
    // is still working on ..." - only where the sign itself says nothing.
    val work = com.jarvis.client.voice.LiveErrands.work(
        status,
        thinking = flashing && flash.thinking,
        cardShown = cardHolds,
    )
    val detail = signDetail.ifEmpty { work.words }
    // What the owner should know while Live is on (see the notes plate below).
    // Worked out here so the classic and the full-screen layouts show the
    // same lines.
    val notes = buildList {
        if (security.appLock) {
            add(
                if (security.liveEnd == LiveEnd.SCREEN_LOCK) {
                    "App lock is on: Live ends when the phone's screen locks (\"End Live " +
                        "when\" in Security)."
                } else {
                    "App lock is on: Live ends when App lock would lock Atlas again " +
                        "(\"Lock again after\" in Security)."
                },
            )
        }
        if (interrupt == LiveRules.INTERRUPT_VOICE && !JarvisRuntime.settings.echoCanceller) {
            add(BargeIn.describe(true, echoCancellerAvailable = false) + " Or use Stop talking.")
        }
        if (interrupt == LiveRules.INTERRUPT_VOICE && !voiceStatus.flow.bargeInUsable) {
            add(
                "Interrupting by voice is off on your PC right now, so talking over Atlas does " +
                    "not stop it - use Stop talking.",
            )
        }
    }
    // The notes end here. (LiveExtrasTest measures the list from its
    // declaration above down to this line.)

    fun act(block: suspend () -> String?) {
        if (busy) return
        busy = true
        scope.launch {
            said = block()
            busy = false
        }
    }

    // Live starting is a big switch turning on (SwitchStyle.kt): the ring,
    // sparks and sweep, once it is really on. Keyed on the first read, so a
    // session that was already running plays nothing.
    val liveMove = key(status != null) { rememberSwitchMove(on, big = true) }
    val liveAccent = LocalAccent.current

    Column(
        modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).chargeSweep(liveMove)
            .chargeSparks(liveMove, liveAccent).navigationBarsPadding().imePadding(),
    ) {
        TopBar(
            LiveRules.TITLE,
            onBack = onBack,
            trailing = { Quiet(LIVE_SETTINGS, onClick = onOpenLiveSettings) },
        )
        // Full screen only while a session runs HERE and nothing else needs
        // the screen's own controls: before Live starts (Start, the microphone
        // routes, the explanation) and while it is on the PC ("Move it here")
        // the classic layout is drawn whatever is chosen, so no state of the
        // screen is ever missing from either layout.
        val full = on && !sign.move && move.isEmpty() && look == LiveLook.FULL
        // Live carried on the chat it started in: say so, with the other choice.
        carried?.takeIf { on }?.let { line ->
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    line,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    maxLines = 2,
                    modifier = Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite },
                )
                Quiet(
                    com.jarvis.client.net.ChatHistory.LIVE_START_NEW,
                    color = chrome.textHi,
                    onClick = { act { JarvisRuntime.liveStartNew() } },
                )
            }
        }
        // No trained voice (2026-12-30): said for the whole session, on both
        // layouts, with the reminder when the PC says one is due.
        if (on) {
            UntrainedVoiceNotice(
                status = status,
                onTrainVoice = onTrainVoice,
                onReminder = { action -> act { JarvisRuntime.liveVoiceReminder(action) } },
            )
        }
        if (full) {
            LiveFullStage(
                face = face,
                title = if (sign.show) sign.title else LiveRules.TITLE,
                detail = detail,
                handsfreeLine = handsfreeNow.line,
                handsfreeListening = handsfreeNow.listening,
                temporary = temporary,
                notice = notice,
                said = said,
                question = question,
                reply = reply,
                chips = liveChipsShown,
                hasExtras = hasExtras,
                extras = extras,
                shared = shared,
                notes = notes,
                cameraShown = LiveRules.cameraShown(status),
                stop = sign.stop,
                mute = sign.mute,
                carryOn = sign.carryOn,
                moreTime = sign.moreTime,
                showCard = sign.showCard,
                errandStop = work.stop,
                timingLine = timingLine,
                bottomReserve = bottomReserve,
                canStopTalking = phase == VoiceSession.Phase.SPEAKING && interrupt != LiveRules.INTERRUPT_OFF,
                more = more,
                onMore = { more = !more },
                onEnd = { JarvisRuntime.liveEndNow("owner") },
                onMute = { act { JarvisRuntime.liveMute(sign.mute == LiveRules.MIC_OFF) } },
                onStopTalking = { JarvisRuntime.voice.stopSpeaking() },
                onCarryOn = { act { JarvisRuntime.liveCarryOn() } },
                onMoreTime = { act { JarvisRuntime.liveExtend(20) } },
                onStopErrand = { act { JarvisRuntime.liveErrandStop() } },
                onOpenCards = onOpenCards,
                onTrainVoice = onTrainVoice,
                onDropShared = onDropShared,
                onUseClassic = {
                    more = false
                    LiveLookStore.save(context, LiveLook.CLASSIC)
                },
                modifier = Modifier.fillMaxWidth().weight(1f),
            )
        } else {
            // The face first, and the larger share of everything below the status
            // line: the sign, the captions and the buttons scroll in what is left.
            // Weighted rather than a fixed size, so a tall phone gives it more room
            // and a short one still keeps a whole face; FaceView draws from its
            // smaller side, so the box stays round.
            LiveFacePane(
                face = face,
                modifier = Modifier.fillMaxWidth().weight(LIVE_FACE_WEIGHT),
            )
            Column(
                Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Plate {
                    Text(
                        if (sign.show) sign.title else LiveRules.TITLE,
                        style = MaterialTheme.typography.titleMedium,
                        color = chrome.textHi,
                    )
                    if (detail.isNotEmpty()) {
                        Gap(4)
                        // Said by TalkBack when it changes (the review's C11).
                        Text(
                            detail,
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textMid,
                            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                        )
                    }
                    // Hands-free (the owner's request, 2026-11-04): this screen is
                    // where he is talking to Atlas, so it is where the answer
                    // window must be visible - "Listening for your confirm/deny"
                    // while the microphone is Atlas's rather than his, and the
                    // PC's own words after an answer. The line is the runtime's,
                    // so it is the same sentence Home and the notification carry.
                    handsfreeNow.line?.let { line ->
                        Gap(4)
                        Text(
                            line,
                            style = MaterialTheme.typography.bodySmall,
                            color = if (handsfreeNow.listening) chrome.warnInk else chrome.textMid,
                            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                        )
                    }
                    if (on && signDetail.isEmpty()) {
                        Gap(4)
                        Text(
                            LIVE_STOP_LINE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                    if (temporary) {
                        Gap(4)
                        // Said by TalkBack when it appears, like the sign's detail.
                        Text(
                            LiveRules.SEEN.getValue("temporary_on"),
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textHi,
                            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                        )
                    }
                    Gap(12)
                    if (work.stop) {
                        // Stops every errand still working on the PC. Never
                        // held: stopping is the safe direction.
                        Secondary(
                            com.jarvis.client.voice.LiveErrands.STOP,
                            modifier = Modifier.fillMaxWidth(),
                            onClick = { act { JarvisRuntime.liveErrandStop() } },
                        )
                        Gap(8)
                    }
                    if (sign.move || move.isNotEmpty()) {
                        // Live is on the PC: say so, and one tap moves it here -
                        // the same chat carries on here: the PC's status names
                        // the session's chat, and Home takes it over (the review's
                        // C3; the chat audit, 2026-09-28, which found the phone
                        // carrying on whatever chat Home was in instead).
                        if (!sign.move) {
                            Text(LiveRules.moveWords(move), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                            Gap(8)
                        }
                        Primary(
                            "Move it here",
                            modifier = Modifier.fillMaxWidth(),
                            busy = busy,
                            onClick = { act { JarvisRuntime.liveStart(move = true); null } },
                        )
                    } else if (!on) {
                        // LM-3A: no microphone, no start - the sentence and the
                        // two honest routes are drawn before the Start button.
                        micBlocked?.let { blocked ->
                            Gap(6)
                            Text(
                                blocked.banner,
                                style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textHi,
                                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                            )
                            Gap(8)
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                if (blocked.offerAllow) {
                                    Primary(LiveMicGate.ALLOW, onClick = onAskLiveMicrophone)
                                }
                                if (blocked.offerSettings) {
                                    Secondary(LiveMicGate.OPEN_SETTINGS, onClick = onOpenAppPermissionSettings)
                                }
                            }
                            Gap(10)
                        }
                        Primary(
                            if (sign.resume) "Resume Live" else "Start Atlas Live",
                            modifier = Modifier.fillMaxWidth(),
                            busy = busy,
                            onClick = { act { JarvisRuntime.liveStart(resume = sign.resume); null } },
                        )
                        Gap(8)
                        // ONE line (the owner, 2026-12-29). When a quiet session
                        // ends and the locked-phone voice check are settings,
                        // said on the Voice card, which owns them; the PC warns
                        // before a quiet session ends.
                        Text(
                            LIVE_STOP_LINE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    } else {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            // End Live never waits for another button (the
                            // review's B2), and ends here at once.
                            Primary(sign.stop, onClick = { JarvisRuntime.liveEndNow("owner") })
                            Secondary(sign.mute, onClick = {
                                act { JarvisRuntime.liveMute(sign.mute == LiveRules.MIC_OFF) }
                            })
                            if (sign.carryOn) {
                                Secondary("Carry on", onClick = { act { JarvisRuntime.liveCarryOn() } })
                            }
                            if (phase == VoiceSession.Phase.SPEAKING && interrupt != LiveRules.INTERRUPT_OFF) {
                                Secondary(LiveRules.STOP_TALKING, onClick = { JarvisRuntime.voice.stopSpeaking() })
                            }
                            if (sign.moreTime) {
                                Quiet(LiveRules.MORE_TIME, onClick = { act { JarvisRuntime.liveExtend(20) } })
                            }
                        }
                        if (sign.showCard) {
                            Gap(8)
                            Secondary("Show the card", onClick = onOpenCards)
                        }
                    }
                    notice?.let { n ->
                        Gap(8)
                        Text(n.text, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                        if (n.needsVoice) {
                            Gap(6)
                            Secondary("Train my voice", modifier = Modifier.fillMaxWidth(), onClick = onTrainVoice)
                        }
                    }
                    said?.let {
                        Gap(8)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                    }
                }

                // This session's question and answer, as captions. Side talk is
                // never spoken, and shown as "(not for Atlas)". Nothing from the
                // chat before Live started (a new Live session is a new chat).
                if (on) {
                    Plate {
                        question?.takeIf { it.isNotBlank() }?.let {
                            Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                            Gap(6)
                        }
                        val shown = when {
                            LiveRules.isSideTalk(reply) -> LiveRules.SEEN.getValue("not_for_me")
                            LiveRules.couldBeSideTalk(reply) -> ""
                            else -> reply
                        }
                        if (shown.isNotBlank()) {
                            Text(shown, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
                        }
                        extras(shown)
                        if (liveChipsShown.isNotEmpty()) {
                            Gap(8)
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                liveChipsShown.forEach { chip ->
                                    Secondary(chip, onClick = { JarvisRuntime.liveTap(chip) })
                                }
                            }
                        }
                        timingLine?.let { line ->
                            Gap(8)
                            Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                    }
                }

                // Text shared with "Talk about this in Live" (the owner's decision
                // of 2026-09-28; the Share sheet). It waits here as a chip and goes
                // to Atlas only when the owner taps Send, tagged "shared" (outside
                // text, so the PC treats the chat as having read it).
                //
                // This is now the ONE way words that are not speech reach a Live
                // turn: the typing box that used to sit here was removed on the
                // owner's answer of 2026-10-13 ("if im in jarvis live i probably
                // dont need the type to jarvis typed answers stay on screen").
                // `liveType("")` with text held is the same call the box made.
                if (shared != null) {
                    Plate {
                        Text(
                            Provenance.sharedLine(shared),
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textHi,
                        )
                        Gap(4)
                        Text(
                            "Shared from another app: outside text. It goes to Atlas when you tap " +
                                "Send, then you can talk about it.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                        )
                        Gap(6)
                        Secondary("Send", enabled = on, onClick = {
                            JarvisRuntime.liveType("", shared)
                            onDropShared()
                        })
                        Gap(6)
                        Quiet("Remove", onClick = onDropShared)
                    }
                }

                // What the owner should know while Live is on: App lock ends it
                // (the review's #3), and interrupting by voice needs an echo
                // canceller on this phone and the PC's voice check. The long
                // headset-button explanation that used to open this plate was
                // removed on the owner's request of 2026-10-26 ("get rid of the
                // long explanation on jarvis live"): the button still does the
                // same things, it is just not explained on screen any more.
                //
                // The two fixed lines that used to open this plate - which
                // microphone Live listens through ("Microphone: this phone's", or
                // a Bluetooth headset's) and which voice it speaks in ("Voice:
                // American (female) - Heart, from your PC") - were removed on the
                // owner's request of 2026-11-02: "i dontt need this to say
                // Microphone: this phone'sVoice: American (female) - Heart, at the
                // bottom of the screen during jarvis live." The microphone route
                // and the PC's voice are unchanged; only their lines on this
                // screen are gone, and the plate is not drawn at all when the
                // remaining notes below are empty.
                if (on) {
                    if (notes.isNotEmpty()) {
                        Plate {
                            notes.forEachIndexed { i, line ->
                                if (i > 0) Gap(6)
                                Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                            }
                        }
                    }
                }

                // The camera: only when the PC says it is ready, which it will
                // not be until the 12 GB graphics card is in and passes the photo
                // test (the owner's answer of 2026-09-28). Nothing is shown before.
                if (LiveRules.cameraShown(status)) {
                    Plate {
                        Text(
                            "The camera is ready on your PC. Showing it to Atlas from this phone comes " +
                                "in a later update.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                }
                Gap(24)
                // So the last panel can be scrolled clear of the card line.
                Spacer(Modifier.height(bottomReserve))
            }
        }
    }
}

/**
 * The full-screen Live layout (2026-12-14, the owner's "2A"; [LiveLook.FULL]).
 *
 * The face fills the screen with no box around it, on the face's own dark
 * background, which darkens towards the edges and takes a faint light from
 * the face, so it reads as a face in a room rather than a picture in a frame.
 * A soft glow along the bottom edge follows whoever is talking - the owner in
 * one colour, Atlas in the face's own colour ([LiveFullScreen.talker]). The
 * sign and the captions sit on see-through panels over the face, and the
 * buttons are a few round ones; everything else the classic layout shows is
 * one tap away under "More", with a way back to the classic layout.
 *
 * NOTHING HERE IS NEW BEHAVIOUR. Every button calls exactly what the classic
 * layout's button of the same name calls (LiveScreen passes the same
 * lambdas), every line is the same line, and a prompt that needs the owner -
 * Show the card, Carry on, More time, Train my voice, Shared text - is never
 * folded away under More. End Live never waits for another button, as in the
 * classic layout (the review's B2).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LiveFullStage(
    face: LiveFace,
    title: String,
    detail: String,
    handsfreeLine: String?,
    handsfreeListening: Boolean,
    temporary: Boolean,
    notice: JarvisRuntime.LiveNotice?,
    said: String?,
    question: String?,
    reply: String,
    hasExtras: Boolean,
    extras: @Composable (String) -> Unit,
    chips: List<String>,
    shared: String?,
    notes: List<String>,
    cameraShown: Boolean,
    stop: String,
    mute: String,
    carryOn: Boolean,
    moreTime: Boolean,
    showCard: Boolean,
    errandStop: Boolean,
    timingLine: String?,
    bottomReserve: Dp,
    canStopTalking: Boolean,
    more: Boolean,
    onMore: () -> Unit,
    onEnd: () -> Unit,
    onMute: () -> Unit,
    onStopTalking: () -> Unit,
    onCarryOn: () -> Unit,
    onMoreTime: () -> Unit,
    onStopErrand: () -> Unit,
    onOpenCards: () -> Unit,
    onTrainVoice: () -> Unit,
    onDropShared: () -> Unit,
    onUseClassic: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val reduced = LocalMotion.current.reduced
    val glass = chrome.surface0.copy(alpha = GLASS_ALPHA)
    val panelEdge = chrome.hairline
    val panel = RoundedCornerShape(18.dp)
    // The owner's colour and Atlas's: Atlas talks in the face's own colour.
    val ownerColour = chrome.okInk
    val atlasColour = accent
    Box(modifier.background(chrome.well)) {
        // The face, in the upper part of the screen so the captions and the
        // buttons below never cover it. FaceView draws from its smaller side,
        // so it stays round. Its own touches (the press ring, petting) work;
        // a tap on it never walks out of Live, as in the classic layout.
        FaceView(
            state = face.state,
            notches = face.notches,
            face = face.face,
            bindings = face.bindings,
            offline = face.offline,
            focusQuiet = face.focusQuiet,
            serious = face.serious,
            glow = face.glow,
            calmMotion = face.calmMotion,
            stillMotion = face.stillAnimal,
            // Read from the frame loop, never in composition (see LiveFacePane).
            micLevel = { face.micLevel.value },
            speechLevel = { face.speechLevel.value },
            speechMouth = face.speechMouth,
            background = chrome.well,
            modifier = Modifier.fillMaxWidth().fillMaxHeight(FACE_SHARE).align(Alignment.TopCenter),
        )
        // Depth: a faint light from the face, then the edges darkening. Drawn
        // over the face layer but under the panels; it takes no touches.
        Spacer(
            Modifier.fillMaxSize().drawBehind {
                val faceCentre = Offset(size.width / 2f, size.height * FACE_SHARE / 2f)
                drawRect(
                    Brush.radialGradient(
                        colors = listOf(atlasColour.copy(alpha = 0.10f), Color.Transparent),
                        center = faceCentre,
                        radius = size.minDimension * 0.6f,
                    ),
                )
                drawRect(
                    Brush.radialGradient(
                        0.55f to Color.Transparent,
                        1f to Color.Black.copy(alpha = 0.45f),
                        center = faceCentre,
                        radius = size.maxDimension * 0.8f,
                    ),
                )
            },
        )
        // Who is talking, as a glow along the bottom edge. The levels are read
        // while drawing, so fifty microphone levels a second redraw this one
        // layer and recompose nothing. Under reduced motion it is a steady
        // light that only changes colour, never a flicker.
        Spacer(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(GLOW_HEIGHT.dp).drawBehind {
                val mic = face.micLevel.value
                val speech = face.speechLevel.value
                val who = LiveFullScreen.talker(mic, speech)
                if (who != LiveFullScreen.Talker.NOBODY) {
                    val strength = if (reduced) STEADY_GLOW else LiveFullScreen.glow(mic, speech)
                    val colour = if (who == LiveFullScreen.Talker.ATLAS) atlasColour else ownerColour
                    drawRect(Brush.verticalGradient(listOf(Color.Transparent, colour.copy(alpha = strength))))
                }
            },
        )

        // The sign, at the top: what Live is doing right now.
        Column(
            Modifier.align(Alignment.TopCenter).fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp)
                .clip(panel).background(glass).border(1.dp, panelEdge, panel)
                .padding(horizontal = 14.dp, vertical = 10.dp),
        ) {
            Text(title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            if (detail.isNotEmpty()) {
                Text(
                    detail,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                )
            }
            handsfreeLine?.let { line ->
                Text(
                    line,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (handsfreeListening) chrome.warnInk else chrome.textMid,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                )
            }
            if (temporary) {
                Text(
                    LiveRules.SEEN.getValue("temporary_on"),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                )
            }
            notice?.let { n ->
                Gap(4)
                Text(n.text, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                if (n.needsVoice) {
                    Gap(6)
                    Secondary("Train my voice", modifier = Modifier.fillMaxWidth(), onClick = onTrainVoice)
                }
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
            }
        }

        // The captions, the prompts and the buttons, at the bottom.
        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                // Above the "Open the card" line, which is drawn over the screen.
                .padding(bottom = bottomReserve)
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            // This session's question and answer, as in the classic layout.
            val shown = when {
                LiveRules.isSideTalk(reply) -> LiveRules.SEEN.getValue("not_for_me")
                LiveRules.couldBeSideTalk(reply) -> ""
                else -> reply
            }
            val asked = question?.takeIf { it.isNotBlank() }
            if (asked != null || shown.isNotBlank() || chips.isNotEmpty() || hasExtras || timingLine != null) {
                Column(
                    Modifier.fillMaxWidth().heightIn(max = CAPTIONS_MAX.dp)
                        .clip(panel).background(glass).border(1.dp, panelEdge, panel)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    asked?.let {
                        Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                        Gap(6)
                    }
                    if (shown.isNotBlank()) {
                        Text(shown, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
                    }
                    extras(shown)
                    if (chips.isNotEmpty()) {
                        Gap(8)
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            chips.forEach { chip ->
                                Secondary(chip, onClick = { JarvisRuntime.liveTap(chip) })
                            }
                        }
                    }
                    timingLine?.let { line ->
                        Gap(8)
                        Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                }
            }

            // Text shared with "Talk about this in Live": the owner sent it
            // here, so it is shown, never folded under More.
            if (shared != null) {
                Column(
                    Modifier.fillMaxWidth().clip(panel).background(glass).border(1.dp, panelEdge, panel)
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Text(
                        Provenance.sharedLine(shared),
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textHi,
                        maxLines = 3,
                    )
                    Gap(4)
                    Text(
                        "Shared from another app: outside text. It goes to Atlas when you tap " +
                            "Send, then you can talk about it.",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                    Gap(6)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Secondary("Send", onClick = {
                            JarvisRuntime.liveType("", shared)
                            onDropShared()
                        })
                        Quiet("Remove", onClick = onDropShared)
                    }
                }
            }

            // What needs the owner now. These come and go, so they are
            // ordinary buttons above the round ones and never under More.
            if (showCard || carryOn || moreTime || errandStop) {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (showCard) Secondary("Show the card", onClick = onOpenCards)
                    if (carryOn) Secondary("Carry on", onClick = onCarryOn)
                    if (moreTime) Quiet(LiveRules.MORE_TIME, onClick = onMoreTime)
                    // Stops every errand still working on the PC, as in the
                    // classic layout. Never held: stopping is the safe direction.
                    if (errandStop) Secondary(com.jarvis.client.voice.LiveErrands.STOP, onClick = onStopErrand)
                }
            }

            Text(
                LIVE_STOP_LINE,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().clip(panel).background(glass)
                    .padding(horizontal = 14.dp, vertical = 6.dp),
            )

            // The round buttons: End Live, the microphone, Stop talking while
            // Atlas talks, and More.
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RoundAction(stop, emphasised = true, onClick = onEnd)
                RoundAction(mute, onClick = onMute)
                if (canStopTalking) RoundAction(LiveRules.STOP_TALKING, onClick = onStopTalking)
                RoundAction(if (more) LiveFullScreen.LESS else LiveFullScreen.MORE, onClick = onMore)
            }

            if (more) {
                Column(
                    Modifier.fillMaxWidth().heightIn(max = MORE_MAX.dp)
                        .clip(panel).background(glass).border(1.dp, panelEdge, panel)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    notes.forEachIndexed { i, line ->
                        if (i > 0) Gap(6)
                        Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    if (cameraShown) {
                        Gap(6)
                        Text(
                            "The camera is ready on your PC. Showing it to Atlas from this phone comes " +
                                "in a later update.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                    Gap(8)
                    Quiet(LiveFullScreen.USE_CLASSIC, onClick = onUseClassic)
                }
            }
        }
    }
}

/**
 * One round button of the full-screen layout: the label inside a circle,
 * styled like [Primary] and [Secondary] (a hairline, the accent's light fill
 * for the main one) so it reads as part of the same app.
 */
@Composable
private fun RoundAction(label: String, emphasised: Boolean = false, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val fill = if (emphasised) accent.copy(alpha = 0.18f).compositeOver(chrome.surface1) else chrome.surface1
    Box(
        Modifier.size(ROUND_SIZE.dp)
            .clip(CircleShape)
            .background(fill)
            .border(1.dp, if (emphasised) chrome.hairlineFocus else chrome.hairlineStrong, CircleShape)
            .pressable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textHi,
            textAlign = TextAlign.Center,
            maxLines = 2,
            modifier = Modifier.padding(horizontal = 6.dp),
        )
    }
}

/** The face's share of the full-screen layout's height, from the top. */
private const val FACE_SHARE = 0.72f
/** How see-through the panels are: enough to see the face, solid enough to read. */
private const val GLASS_ALPHA = 0.78f
private const val GLOW_HEIGHT = 140
/** Under reduced motion the glow is this strong whenever someone talks. */
private const val STEADY_GLOW = 0.4f
private const val CAPTIONS_MAX = 200
private const val MORE_MAX = 220
private const val ROUND_SIZE = 72

/** The untrained-voice line and, when due, the reason to train it. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun UntrainedVoiceNotice(
    status: kotlinx.serialization.json.JsonObject?,
    onTrainVoice: () -> Unit,
    onReminder: (String) -> Unit,
) {
    fun text(key: String): String? =
        (status?.get(key) as? kotlinx.serialization.json.JsonPrimitive)
            ?.takeIf { it.isString }?.content
    val words = text("untrained_words") ?: return
    val reminder = text("reminder")
    val remindersOff =
        (status?.get("voice_reminders") as? kotlinx.serialization.json.JsonPrimitive)?.content == "false"
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
        Text(
            words,
            style = MaterialTheme.typography.bodySmall,
            color = chrome.warnInk,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
        )
        if (reminder != null) {
            Text(reminder, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Quiet(LiveRules.TRAIN_VOICE, color = chrome.textHi, onClick = onTrainVoice)
            if (reminder != null) {
                Quiet(LiveRules.NOT_NOW, onClick = { onReminder("dismiss") })
                Quiet(LiveRules.NO_REMINDERS, onClick = { onReminder("off") })
            } else if (remindersOff) {
                Quiet(LiveRules.REMIND_AGAIN, onClick = { onReminder("on") })
            }
        }
    }
}
