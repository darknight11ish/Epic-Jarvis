package com.jarvis.client.ui.screens

import com.jarvis.client.ui.parts.scifiTrace
import com.jarvis.client.ui.theme.liquidField
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.graphics.rememberGraphicsLayer
import androidx.compose.ui.graphics.layer.drawLayer
import androidx.compose.ui.graphics.layer.GraphicsLayer
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.draw.drawWithContent
import com.jarvis.client.ui.theme.LiquidPane
import com.jarvis.client.ui.theme.LocalLiquid
import androidx.compose.foundation.clickable
import com.jarvis.client.net.ReplyQuote
import android.content.Intent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animate
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.widthIn
import com.jarvis.client.net.AnswerFeedback
import com.jarvis.client.net.AnswerMark
import com.jarvis.client.net.FeedbackReason
import com.jarvis.client.net.MarkReceipt
import com.jarvis.client.net.PresetLoading
import com.jarvis.client.net.WrongFeedback
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.parts.WorkingDots
import androidx.compose.foundation.gestures.DraggableState
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.Lifecycle
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.jarvis.client.Activity
import com.jarvis.client.FaceState
import com.jarvis.client.LinkState
import com.jarvis.client.face.AnimalNow
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.Face
import com.jarvis.client.face.FaceView
import com.jarvis.client.data.FaceSize
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.Attention
import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.ChatLog
import com.jarvis.client.net.HudLayout
import com.jarvis.client.net.MenuView
import com.jarvis.client.net.NoteCapture
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.StatusInfo
import com.jarvis.client.net.TemporaryChat
import com.jarvis.client.net.Thinking
import com.jarvis.client.platform.PlatformReadiness
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.ui.approval.ApprovalCard
import com.jarvis.client.ui.Chevron
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.parts.Dot
import com.jarvis.client.ui.parts.FormattedAnswer
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.HelpIcon
import com.jarvis.client.ui.parts.InboxIcon
import com.jarvis.client.ui.parts.LiveIcon
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.MindIcon
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.faceHome
import com.jarvis.client.ui.parts.facePerch
import com.jarvis.client.ui.parts.sendPet
import com.jarvis.client.ui.parts.RemindersIcon
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.SettingsIcon
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.VoiceButton
import com.jarvis.client.ui.parts.VoiceStrip
import com.jarvis.client.ui.voicePressable
import com.jarvis.client.ui.voiceTypable
import com.jarvis.client.voice.VoiceSession
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.runtime.State
import com.jarvis.client.ui.parts.landOnNewest
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.parts.scrollToKey
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import com.jarvis.client.ui.theme.Themes
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

/** The face's starting share of the space below the status line. */
private const val DEFAULT_FACE_FRACTION = 0.75f

/**
 * What the face pane holds besides the face itself: the lane chip, and the
 * Galaxy row under it. Used to grow the pane so a CHOSEN size is really drawn
 * at that size - see the measure block below - and deliberately a little
 * generous: too small and the face is capped by the leftover height again,
 * which is the fault this exists to fix.
 *
 * It was 104dp while an "Open the Brain →" caption was also drawn here. The
 * owner asked on 2026-10-25 for that caption to go (the nav row's Brain button
 * is the same door), so the pane's own furniture is one caption lighter; 80dp
 * keeps the same deliberate slack without reserving room for a line that is
 * no longer drawn.
 */
private val FACE_PANE_CHROME = 80.dp

/**
 * The conversation keeps at least this much, however large the face is asked
 * to be. A card that needs deciding is always reachable, and a screen that
 * cannot hold both simply gives the face less than it asked for.
 */
private val MIN_LIST_HEIGHT = 132.dp

/** The face pane when it is too short for a face: the three doors and their edges. */
private val DOORS_ONLY_HEIGHT = 64.dp

/** Neither pane may be dragged away entirely - each keeps at least this much. */
private const val MIN_FACE_FRACTION = 0.20f
private const val MAX_FACE_FRACTION = 0.85f

/** How far one "Bigger face" / "Smaller face" screen-reader action moves the split. */
private const val FACE_STEP = 0.10f

/** How far a swipe on [StatusLine] has to travel before it counts. */
private val REVEAL_THRESHOLD = 28.dp

/**
 * Every handle on this screen is at least this tall, whatever its pill
 * looks like - the 48dp touch minimum. They were 20dp, which is a target
 * most thumbs miss more often than they hit.
 */
private val HANDLE_HEIGHT = 48.dp

/** The three children of the split pane, found by id rather than by position. */
private const val PANE_FACE = "face"
private const val PANE_HANDLE = "handle"
private const val PANE_LIST = "list"

/** The reply's key in the conversation list - the follow-the-reply code looks for it. */
private const val REPLY_KEY = "reply"

/**
 * What TalkBack calls the full-screen face bar's typing box.
 *
 * It is NOT what the box shows. Since 2026-11-04 the box shows the owner's own
 * words while it is empty - "Ask Atlas", `FaceBarPlan.ASK_WORDS` - and a
 * screen reader's name for a control is a separate thing from the placeholder
 * drawn in it. Keeping the two apart is deliberate: the placeholder is what
 * the owner reads, this is what the phone says out loud.
 */
private const val FACE_TYPE_HINT = "Type a message to Atlas"

/**
 * What TalkBack says about the answer box on the full-screen bar when the
 * answer is longer than its three visible lines (2026-11-06).
 *
 * Compose's own scroll semantics already say the area is scrollable; these
 * words say why that is enough. They are only added when the answer really is
 * longer than the box ([ReplyPeekPlan.fits]), so a short answer is not
 * described as something it is not.
 */
private const val LONG_ANSWER_HINT = "Long answer. Drag inside it to read the rest."

/** Where one paragraph of a reply ends: a blank line, however it is spaced. */
private val PARAGRAPH_BREAK = Regex("\n\\s*\n")

/** How many marks the still ring around the face carries - one a minute, like a watch. */
private const val TICKS = 60

/**
 * Why the face is smaller than the owner's own split right now, if it is.
 *
 * None of these is ever saved: each is a moment's layout, and the owner's
 * own split comes back the moment the reason goes away.
 */
private enum class Fold {
    /** The owner's own split. */
    NONE,

    /** Made small by a tap on the resize handle. Stays until tapped again. */
    MANUAL,

    /** Made small to give approval cards room. Undone when none are waiting. */
    APPROVALS,
}

/**
 * The split pane's own height, written in its measure block and read by the
 * drag callback. A plain field rather than state on purpose: nothing draws
 * from it, so nothing should be invalidated when it changes.
 */
private class PaneHeight {
    var px: Int = 0
}

@Immutable
data class HomeState(
    val link: LinkState,
    val linkDetail: String?,
    /**
     * "Just this phone" (2026-12-26, offline/PhoneOnly.kt): no PC at all. Home
     * says so where it normally shows the link, with no "disconnected"
     * warning, and Send always works: the phone answers by itself.
     */
    val phoneOnly: Boolean = false,
    /** A photo attached now would be looked at by this phone's own model. */
    val phonePhotos: Boolean = false,
    /**
     * Local AI is switched on, so Send stays usable while the PC cannot be
     * reached and the question can be answered by the phone's own model
     * ([com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink]).
     */
    val phoneFallbackReady: Boolean = false,
    /**
     * "Hear me on this phone while my PC is off" is not Off (2026-12-14,
     * `offline/speech`): the talk button stays usable with the link down, and
     * the clip is heard on this phone, never sent.
     */
    val phoneHearsAway: Boolean = false,
    /**
     * "Tailscale (or Meshnet) is off on this phone", or null - shown under
     * a link that is down ([com.jarvis.client.LinkWords.vpnOffLine]).
     */
    val vpnLine: String? = null,
    val stale: Boolean,
    val activity: Activity,
    val faceState: FaceState,
    /**
     * Atlas cannot be reached (`JarvisRuntime.faceOffline`): the face shows
     * STANDBY with its hollow ring, and says "Atlas isn't connected".
     */
    val faceOffline: Boolean = false,
    /** The idle face is a focus session's Quiet (`JarvisRuntime.faceFocusQuiet`): TalkBack says so. */
    val faceFocusQuiet: Boolean = false,
    val power: String,
    val status: StatusInfo?,
    /**
     * The lane the PC's chat uses, as the PC reports it
     * ([com.jarvis.client.net.ModelLane]).
     *
     * Read on the same beat as `/api/status`, whether or not the standing model
     * line is drawn: the PC's own `auto_note` - what JARVIS did about a dead
     * lane by itself - is news about a lane that has come BACK, which is exactly
     * when that line has cleared. Null is "we did not ask", which is NOT a lane
     * that is down: the button is drawn from
     * [com.jarvis.client.net.ModelLane.offers], and the warning itself still
     * comes only from the PC's own `ollama` field.
     */
    val modelLane: com.jarvis.client.net.ModelLaneInfo? = null,
    /** True while a press is being watched, so it cannot be pressed twice. */
    val laneStarting: Boolean = false,
    /**
     * What to say when the last press did not come up, or null when it did.
     * Shown under the button; the standing line stays standing either way.
     */
    val laneFailure: String? = null,
    /** True while the automatic-restart switch's own press is in flight. */
    val laneAutoBusy: Boolean = false,
    /**
     * What to say when that switch's press was refused or never landed, or null
     * when it went through. Kept apart from [laneFailure]: one press failing
     * must never be shown as the other's.
     */
    val laneAutoFailure: String? = null,
    /** Messages typed while Atlas was answering, waiting their turn. */
    val followUps: com.jarvis.client.net.FollowUpQueue.State = com.jarvis.client.net.FollowUpQueue.State(),
    /** Typed messages kept on this phone for the PC while it was off (offline/PcWait.kt). */
    val pcWait: com.jarvis.client.offline.PcWaitList.State = com.jarvis.client.offline.PcWaitList.State(),
    /**
     * "Keep my messages while my PC is off" is on, so Send stays usable with
     * the link down ([com.jarvis.client.offline.PcWaitRules.sendsWithoutLink]):
     * the message really goes to the PC first and is kept only when it surely
     * did not arrive.
     */
    val pcWaitKeepOn: Boolean = false,
    /** What the phone's model offered to do, waiting for a tap (offline/PhoneSuggest.kt). */
    val phoneOffer: com.jarvis.client.offline.PhoneSuggest.Offer? = null,
    val pending: List<PendingItem>,
    val attention: Attention,
    val notice: String?,
    /** "This phone is older than your PC" and the like (net/VersionMatch.kt). */
    val versionNotice: String? = null,
    val streaming: Boolean,
    val face: Face,
    val bindings: Bindings,
    /** OFF unless a voice turn is in flight. */
    val voicePhase: VoiceSession.Phase,
    /** "Mic button while Atlas is busy" - the PC's one choice ([com.jarvis.client.voice.MicPress]). */
    val micPress: com.jarvis.client.voice.MicPress.Mode = com.jarvis.client.voice.MicPress.DEFAULT,
    /** The microphone is open for a queued message. */
    val queueRecording: Boolean = false,
    /**
     * Whether to show the microphone at all.
     *
     * False hides it rather than showing one that posts audio into a 404 —
     * §2's rule is that a capability reporting false means hide the UI for it.
     */
    val voiceOffered: Boolean,
    /**
     * This phone holds RECORD_AUDIO.
     *
     * The talk button is greyed for a reason the link does not cover when the
     * permission is missing, and a tap then does nothing at all once the
     * owner has denied it (or Android no longer shows the dialog). MainActivity
     * reads it from the recorder, so the one reader of the permission is the
     * thing that needs it. Defaults to true: an unknown state must never
     * invent a fault on a phone that is working.
     */
    val micAllowed: Boolean = true,
    /** What the desktop heard, so a mis-hearing is visible rather than silent. */
    val transcript: String?,
    val voiceNotice: String?,
    /**
     * The desktop is running without its approval gate.
     *
     * Said out loud rather than shown as an empty list: "nothing is waiting for
     * you" and "nothing can wait for you, because nothing is asking" are
     * opposite facts that look identical.
     */
    val approvalsOff: Boolean,
    /**
     * The approvals whose decision is already on its way to the desktop.
     *
     * Read by nothing in this file, and that is not an oversight - deleting it
     * would break something that is not visible from here. `blockerFor` calls
     * JarvisRuntime.decisionBlocker(), which reads `_deciding` / `_stale` /
     * `_link` as plain `.value` on a MutableStateFlow. That is not a snapshot
     * read, so composition subscribes to nothing and the blocker would never
     * be recomputed. Carrying these values in the state is what forces the
     * rebuild that re-runs it - so a decision in flight actually greys the
     * buttons out instead of letting a second tap send it twice.
     */
    val deciding: Set<String>,
    /**
     * The approval a notification or digest row asked us to open, or null.
     *
     * The list scrolls to it and outlines it. An id that matches nothing in
     * `pending` - already answered, expired, not refreshed yet - does nothing
     * at all, which is what the screen did before this existed.
     */
    val focusApproval: String?,
    /**
     * What Atlas is doing right now, in words, or null. Shown under the link
     * label while the stream is live; a sentence about a step that may have
     * finished is not shown over a link that cannot confirm it.
     */
    val activityDetail: String? = null,
    /** How big the face is drawn - an Appearance setting, never above 260dp. */
    val faceSize: FaceSize = FaceSize.DEFAULT,
    /**
     * The owner's own split: the face's share of the space between the status
     * line and the composer, MIN_FACE_FRACTION..MAX_FACE_FRACTION.
     *
     * Read as the starting point and whenever it changes (a slider in
     * Appearance, a preset). This screen never saves it: a finished drag is
     * reported through [HomeActions.onFaceFractionCommitted], and the caller
     * decides where it is kept. Before this came in from outside, the split
     * lived in a rememberSaveable here, which forgot it every time Home left
     * the screen - including by tapping the face itself - and on every launch.
     */
    val faceFraction: Float = DEFAULT_FACE_FRACTION,
    /**
     * The navigation row (Brain, Inbox, Live, Reminders, Settings, Help) is
     * always on screen instead of one swipe or tap away. The status line above
     * it is shown either way - it is not a setting.
     *
     * Reminders took Appearance's place on 2026-11-02 (the owner: Appearance
     * only in Settings, a Reminders button in its place), so Appearance is no
     * longer a destination of this row - it is a row in Settings.
     *
     * Shown by default, matching [com.jarvis.client.data.Look.navAlwaysShown],
     * which IS the setting and the only thing that fills this in (MainActivity
     * passes `look.navAlwaysShown`). Changed with it on 2026-10-05: leaving
     * this at `false` would keep the old default written in the one other
     * place a reader looks.
     */
    val navAlwaysShown: Boolean = true,
    /** The tabs at the foot of the chat instead of at the top. */
    val tabsAtBottom: Boolean = false,
    /** Simple Home (2026-12-26, [SimpleHome]): only the face, the chat and the box. */
    val simpleHome: Boolean = false,
    /**
     * The tabs that wear a dot (2026-12-19, [com.jarvis.client.ui.TabDots]);
     * empty while "Dots on tabs" is off.
     */
    val tabDots: Set<String> = emptySet(),
    /** Thumbs up and down right under the answer (2026-12-19), not only in its menu. */
    val answerThumbs: Boolean = false,
    /**
     * Steps under answers (2026-12-19, net/AnswerSteps.kt): the lines to show
     * under this answer, already worded and capped. Empty while the setting is
     * off or no tool was used, and then nothing is drawn.
     */
    val answerSteps: List<String> = emptyList(),
    /** Tokens and speed under the answer (net/AnswerUsage.kt); "" shows nothing. */
    val usageLine: String = "",
    /** The job card under this answer (net/JobCard.kt); null while off or for a quick answer. */
    val jobCard: com.jarvis.client.JarvisRuntime.JobShown? = null,
    /**
     * Shrink the face to its smallest when the first approval arrives or one
     * is opened from a notification, and give the owner's split back once
     * none are waiting. Layout only - it never decides anything.
     */
    val makeRoomForApprovals: Boolean = true,
    /** Shrink the face to its smallest while the keyboard is open. */
    val shrinkWhileTyping: Boolean = true,
    /** Keep a streaming reply in view as it grows, until the owner scrolls by hand. */
    val followReply: Boolean = true,
    /** Tapping the face opens Mind. Off, the face does nothing when touched. */
    val tapFaceOpensMind: Boolean = true,
    /**
     * The owner's Glow setting, 0..1 - only ever dimmer. FaceBlock multiplies
     * it with the theme's `Chrome.postScale` and hands it to FaceView.
     */
    val glow: Float = 1f,
    /**
     * The face moves at its calm pace: the owner chose Calm, or left Motion
     * on Follow and the phone asks for less animation. Worked out by
     * MainActivity (`MotionPref.calmFace`), passed straight to FaceView.
     */
    val calmMotion: Boolean = false,
    /**
     * A serious moment (`JarvisRuntime.faceSerious`, the `wellbeing` event,
     * docs/JARVIS-API.md section 38.1): the animal faces hold a calm, plain
     * pose while a crisis answer is given or spoken. Passed to FaceView.
     */
    val faceSerious: Boolean = false,
    /** "Keep the animal still" (`Look.stillAnimal`), passed to FaceView. */
    val stillAnimal: Boolean = false,
    /**
     * The owner's last question, shown as a "You" line above the reply so an
     * answer is never on screen without what it answers. Memory only - see
     * [com.jarvis.client.net.ChatSession.question]; nothing writes it to disk.
     */
    val lastUserText: String? = null,
    /**
     * The right/wrong mark buttons for the answer on screen, or null to show
     * none - the answer carried no id (`turn_id`) the desktop could file a
     * mark against. See [com.jarvis.client.net.Feedback.viewFor].
     */
    val answerFeedback: AnswerFeedback? = null,
    /**
     * When the answer on screen finished, in milliseconds since the epoch, or
     * null ([com.jarvis.client.net.ChatSession.answerAt]).
     *
     * The per-answer menu draws it as its FIRST line, read-only, in the
     * desktop HUD's own shape ("Sat 31 Oct, 21:10") - the HUD grew the same
     * line in its answer menu (wave-2, 2026-11-01). Unknown draws nothing at
     * all: the menu never says "unknown", and the line is never a control.
     */
    val answerAtMs: Long? = null,
    /**
     * The kept chat the answer on screen belongs to, or null when this chat is
     * not kept at all (a temporary chat, a game the PC made temporary, or
     * nothing said yet) - see
     * [com.jarvis.client.JarvisRuntime.homeKeptChatId].
     *
     * A pin records it as "which chat", so the Pinned messages list can open
     * that one conversation in History later. An id only, memory only - nothing
     * is written here, and the id is not a word of the chat.
     */
    val chatId: String? = null,
    /**
     * The keys ([com.jarvis.client.data.ChatPins.key]) of every message
     * already pinned on this phone, and the PC's keys of its pins
     * ([com.jarvis.client.net.MessagePins.matchKeys], since 2026-12-15). Read by the per-message menu so the row
     * says "Unpin message" for a pinned answer and "Pin message" for one that
     * is not. Ids only - the pinned words themselves are the Pinned messages
     * screen's to read, not Home's.
     */
    val pinnedKeys: Set<String> = emptySet(),
    /** No more pins fit ([com.jarvis.client.data.ChatPins.full]): the menu says why. */
    val pinsFull: Boolean = false,
    /**
     * Whether pinning is offered at all. False in a temporary chat and in a
     * game the PC made temporary: the PC keeps nothing of those, so the phone
     * must not keep a copy of what was said either - the menu says so in
     * [com.jarvis.client.data.ChatPins.TEMPORARY] rather than drawing a pin
     * control that would quietly refuse.
     *
     * Defaults to FALSE so a caller that forgets this field cannot pin a chat
     * the owner was promised would not be kept.
     */
    val pinsAllowed: Boolean = false,
    /**
     * How many finished questions and answers the next question will carry
     * with it - see [com.jarvis.client.net.ChatHistory]. Above zero, Home
     * offers "New conversation". Memory only; nothing writes it to disk.
     */
    val conversationTurns: Int = 0,
    /**
     * The finished questions and answers of this conversation above the one
     * on screen, oldest first (the owner's decision, 2026-09-28: the whole
     * conversation as a scrollable thread) - see
     * [com.jarvis.client.net.ChatSession.thread]. Memory only.
     */
    val thread: List<com.jarvis.client.net.ChatHistory.Exchange> = emptyList(),
    /**
     * One quiet line about the chat itself, or null - a new conversation
     * after 30 quiet minutes, a chat carried on, the chat deleted elsewhere,
     * a temporary chat started or ended, "New conversation" - read out by
     * TalkBack ([com.jarvis.client.net.ChatSession.chatNote]).
     */
    val chatNote: String? = null,
    /**
     * "How full is this chat" (2026-12-13, [com.jarvis.client.net.ChatFullness]):
     * one line once the chat is half full, or null; [freshSummary] once it is
     * nearly full, for "Start fresh with a summary".
     */
    val chatFullness: String? = null,
    val freshSummary: Boolean = false,
    /**
     * "Pick up where we left off" (a personal touch, 2026-12-12): the last
     * chat, offered in ONE line while this chat is still empty, or null. Only
     * a tap reopens it ([com.jarvis.client.net.PickUp]).
     */
    val pickUp: com.jarvis.client.net.PickUp.Offer? = null,
    /**
     * This conversation read outside text (a chat carried on that did, or one
     * that read a page or an email since): a line under the reply says so for
     * as long as the conversation lasts, not only until the next question
     * (the second chat audit, phone C4).
     */
    val readOutside: Boolean = false,
    /**
     * Set once the chat has gone quiet for 30 minutes: "your next question
     * starts a new conversation", instead of "follows on from the last 3"
     * (the second chat audit, phone C1).
     */
    val idleNextLine: String? = null,
    /**
     * What the answer on its way is waiting on, in words - "Waiting for your
     * approval…" while a card is up on the desktop - or null. Shown in place
     * of "…". See [com.jarvis.client.net.ChatSession.waiting].
     */
    val chatWaiting: String? = null,
    /**
     * One line under a finished answer: cut short at the length limit, and/or
     * written by a cloud model. See [com.jarvis.client.net.ChatSession.answerNote].
     */
    val answerNote: String? = null,
    /**
     * The crisis help line (`jarvis_wellbeing.py`, the owner's decision of
     * 2026-09-27; docs/JARVIS-API.md section 38): true only while the
     * answer on screen is Atlas's help message after the owner mentioned
     * wanting to hurt themselves, so [Reply] draws it as a calm, plain
     * panel instead of an ordinary bubble. See
     * [com.jarvis.client.net.ChatSession.crisis].
     */
    val crisisAnswer: Boolean = false,
    /**
     * "A cloud model could give this one a second look." - the lane
     * [com.jarvis.client.net.CloudOffer] read off the answer on screen's
     * route, or null. See [com.jarvis.client.net.ChatSession.cloudOffer].
     */
    val cloudOffer: String? = null,
    /** The exact words behind [cloudOffer], for the "what leaves" card. */
    val cloudCard: com.jarvis.client.net.CloudOffer.Card? = null,
    /** "Which one?" buttons under the answer ([com.jarvis.client.net.AnswerChoices]). */
    val choices: List<com.jarvis.client.net.AnswerChoices.Choice> = emptyList(),
    /** Buttons for the question the answer ends on ([com.jarvis.client.net.AnswerButtons]). */
    val answerButtons: com.jarvis.client.net.AnswerButtons.Buttons? = null,
    /** Atlas's emoji mark and your reaction ([com.jarvis.client.net.ChatEmoji]). */
    val answerEmoji: com.jarvis.client.net.ChatEmoji.Emoji? = null,
    /**
     * The Undo strip for the newest inbox tidy still open to it ("Inbox tidy
     * by voice", 2026-09-28; docs/JARVIS-API.md section 95), or null when
     * there is none. Counts and the PC's own words - never a sender or a
     * subject. See [com.jarvis.client.net.InboxTidy.strip] for what it says
     * while the lists are hidden and on a stale link.
     */
    val inboxTidy: com.jarvis.client.net.InboxTidy.Strip? = null,
    /** An Undo of [inboxTidy] is on its way - the button waits. */
    val inboxTidyBusy: Boolean = false,
    /**
     * Whether the quick-note sheet is open. Opened by the More menu's Quick
     * note row and by the home-screen widget's Note button. See
     * [QuickNoteSheet].
     */
    val quickNoteOpen: Boolean = false,
    /**
     * The PC can take a picture: its second graphics card's Pictures feature
     * is working, or it reads the words in a picture itself
     * ([com.jarvis.client.net.SecondCard.picturesTaken], 2026-09-26).
     *
     * Since 2026-11-01 this is no longer a More row of its own. It decides
     * whether the one "Attach a file" row's picker offers images at all
     * (`AttachFile.mimeTypes`); off, an image is not offered, and one that
     * still arrives is refused in plain words rather than read as a document.
     */
    val pictureOffered: Boolean = false,
    /**
     * Offer the "Notifications" button: reading phone notifications is on
     * ([com.jarvis.client.JarvisRuntime.phoneNotificationsAllowed]) AND at
     * least one has actually been captured
     * ([com.jarvis.client.data.CapturedNotifications.sharedText] is not
     * null). Hidden otherwise - a button that would attach nothing is not
     * an offer, and this never appears at all while the setting is off.
     */
    val notificationsAttachable: Boolean = false,
    /**
     * The line for a picture waiting to go with the next question, or null
     * when none is attached. See [com.jarvis.client.net.ChatPicture]. The
     * picture itself is never in this state - only its size, in words.
     */
    val pictureLine: String? = null,
    /**
     * The line for a document waiting to go with the next question
     * ("Attached to your next question — not sent yet. Type it and press Send.
     * taxes.pdf — 1.2 MB. Read on your PC."), or null when none is attached
     * ([com.jarvis.client.net.AttachFile]). The file's bytes are never in this
     * state - only its name and size, in words.
     */
    val attachLine: String? = null,
    /** True while a picked document is being read into memory. */
    val attachBusy: Boolean = false,
    /** True while the PC reads the attached picture for "Photo to reminder". */
    val photoFinding: Boolean = false,
    /**
     * The chip for text shared from another app, waiting to go with the next
     * question as its own message ("Shared text · 1,204 characters"), or null
     * when none is held. See [com.jarvis.client.net.Provenance]. The text
     * itself is not in this state - only its size, in words.
     */
    val sharedLine: String? = null,
    /**
     * The chip for a look at this phone's screen, waiting to go with the next
     * question ("Looked at: Chrome screen · words only"), or null. Only the
     * app's name and how it was read - never the words themselves. See
     * [com.jarvis.client.net.ScreenLook].
     */
    val lookLine: String? = null,
    /** The held look sorted ([com.jarvis.client.net.ScreenText.Outline]), or null. */
    val lookSeen: com.jarvis.client.net.ScreenText.Outline? = null,
    /**
     * The sign for "Watch with me" on the PC ("Atlas is watching", paused, or
     * how long is left), or null while it is off. Words only - never anything
     * from the screen. See [com.jarvis.client.net.ScreenRules.sign].
     */
    val watchSign: com.jarvis.client.net.ScreenRules.Sign? = null,
    /** A video watched together ([com.jarvis.client.net.WatchAlong]), while there is one. */
    val watchAlong: com.jarvis.client.net.WatchAlong.View? = null,
    /**
     * "Watch this phone with me" is offered: the Security switch "Let Atlas read
     * this phone's screen" is on. Off, Home shows nothing about it.
     */
    val phoneWatchOffered: Boolean = false,
    /** The sign while THIS phone's screen is being watched, or null. See [com.jarvis.client.net.ScreenWatch.sign]. */
    val phoneWatchSign: com.jarvis.client.net.ScreenRules.Sign? = null,
    /** Android's Usage access is on for Atlas (what "Watch this phone" needs). */
    val usageAccess: Boolean = false,
    /** True while a picked photo is being made small enough to send. */
    val pictureBusy: Boolean = false,
    /**
     * Which note apps the desktop said are set up, as last asked, or null
     * before it answered. For the line under the chat box while a `#log` /
     * `#obs` / `#joplin` line is typed ([NoteCapture.chip]).
     */
    val noteTargets: NoteCapture.Targets? = null,
    /**
     * "A newer build of this app is on GitHub", or null
     * ([com.jarvis.client.net.UpdateCheck]). One quiet line under the status
     * line, with a button to the release page. Never a failure: those are on
     * Checks.
     */
    val updateLine: String? = null,
    /**
     * The one-time "Background restart" offer after the first pairing
     * (phone walk-through C9, 2026-09-27), in the Checks card's own words, or
     * null. A line under the status line with two buttons; it never blocks
     * anything, and either button ends it for good.
     */
    val keepAliveOffer: String? = null,
    /**
     * A temporary chat is on ([com.jarvis.client.net.TemporaryChat], the
     * owner's decision of 2026-09-25): the marker above the chat box, and
     * its one line while the chat is empty.
     */
    val temporary: Boolean = false,
    /**
     * The name of the project this chat belongs to
     * ([com.jarvis.client.net.ChatProject]), or null: the marker above the box.
     * Never set beside [temporary] - an Incognito chat cannot be about a project.
     */
    val projectChat: String? = null,
    /**
     * The name of a project Atlas OFFERS because the owner's words named it
     * ([com.jarvis.client.net.ProjectOffer]), or null. A question with two
     * buttons; nothing switches until the owner taps the yes.
     */
    val projectOffer: String? = null,
    /**
     * The question of a reminder Atlas OFFERS for a promise the owner just
     * typed ([com.jarvis.client.net.PromiseOffer]), or null. Two buttons;
     * nothing is set up until the owner taps "Remind me".
     */
    val promiseOffer: String? = null,
    /**
     * The owner asked Atlas to think about the NEXT question
     * ([com.jarvis.client.net.Thinking.ONE_SHOT], the owner's decision of
     * 2026-10-11): the "Think" key beside the chat box is lit, and the key
     * goes out by itself the moment that question is sent. One question only -
     * never a setting, and never the reason a message fails to send.
     */
    val thinkOnce: Boolean = false,
    /**
     * Is the one-question "Think" key offered on this PC
     * (`/api/version`'s `capabilities.think_per_question`,
     * [com.jarvis.client.net.Thinking.offered])? False on an older PC, and
     * then the key is not drawn at all rather than sending a field that PC
     * would ignore.
     */
    val thinkOffered: Boolean = false,
    /**
     * May the answer on screen get "Think harder and try again" (2026-12-12)?
     * True only when this PC understands the one-question think field AND the
     * answer on screen was not already a thought one, so it is offered once.
     * It is still drawn only when that answer FAILED its quick check.
     */
    val thinkAgain: Boolean = false,
    /**
     * The facts the answer on screen used, by id, for "Used 2 memories"
     * under it ([com.jarvis.client.net.MemoryUsed]). Ids only.
     */
    val usedIds: List<Long> = emptyList(),
    /**
     * How many facts the owner's topic settings kept out of the answer on
     * screen ([com.jarvis.client.net.Topics.leftOutLine]) - a count, so the
     * lock settings do not hide it.
     */
    val topicsLeftOut: Int = 0,
    /**
     * The answer on screen's own id ([com.jarvis.client.net.Feedback];
     * already read for the right/wrong mark) - also what "Where this came
     * from" fetches by, feasibility I42/I132
     * ([com.jarvis.client.net.ChatSources]). Null for an older PC, or
     * before recording failed.
     */
    val answerTurnId: String? = null,
    /**
     * The id of the spending table that goes with the answer on screen
     * (`: jarvis-table <id>` in the chat stream, docs/JARVIS-API.md section
     * 100.2), or null. An id only: the table is fetched by [SpendingAnswerBlock]
     * and held in memory there, never written anywhere.
     */
    val answerTableId: String? = null,
    /** The picture card's id under that answer (JARVIS-API.md section 270), or null. */
    val answerVisualId: String? = null,
    /**
     * The changes the answer on screen made that may be undone - receipt ids
     * from the route key `undo`, the `: jarvis-undo` stream lines or a filed
     * note's follow (docs/JARVIS-API.md section 132). Ids only: whether each
     * can still be undone is read by [UndoAnswerBlock].
     */
    val answerUndoIds: List<String> = emptyList(),
    /**
     * Security's "Hide memory lists and chat history" is hiding the memory
     * lists now - the facts under "Used 2 memories" are one of them, and so
     * is "Where this came from" (the same gate, not a second one).
     */
    val memoryHidden: Boolean = false,
    /** The Show under a hidden list is asking the phone's lock now. */
    val showPrivateBusy: Boolean = false,
    /**
     * The failure [notice] says, in plain words: its ONE fix button and its
     * scrubbed Details ([com.jarvis.client.net.PlainErrors]). Null when the
     * notice is anything else.
     */
    val noticeProblem: com.jarvis.client.net.PlainErrors.Shown? = null,
    /** Security's "Swipe to approve or deny" (on by default). */
    val swipeDecides: Boolean = true,
    /**
     * The phone's own Security settings, for the one line a card shows about
     * what pressing Approve will ask for (the owner's ruling of 2026-10-30:
     * the fingerprint for the same cards the desktop asks Windows Hello for).
     * The rule is [com.jarvis.client.data.SecurityRules.approveCheckWords],
     * which reads this and nothing else; a screen built without it draws the
     * default method's sentence and gates nothing differently.
     */
    val security: com.jarvis.client.data.Security = com.jarvis.client.data.Security(),
    /**
     * This phone's signed-approval state, or null when it has not been read
     * (or could not be). It is what makes the line under Approve tell the truth
     * for a risky card: with signed approvals off / needing turning on again /
     * waiting for the PC's yes, pressing Approve shows the offer notice instead
     * of a fingerprint prompt (DEF-022, fixed 2026-10-31;
     * [com.jarvis.client.data.SecurityRules.approveCheckWords]). Null is the
     * prompt case - the PLAIN path still runs the local check.
     */
    val signedApprovals: com.jarvis.client.net.SignedApproval.State? = null,
    /**
     * The PC's own approval-card setting (net/CardSummary): "start short" (the
     * default) draws each card's short summary with an "Explain more" control,
     * "always show everything" draws the whole card. Cosmetic, read from the
     * PC ([com.jarvis.client.JarvisRuntime.refreshCardPrefs]) so this phone and
     * the desktop cannot disagree about it.
     *
     * Read inside HomeScreen from the runtime's own flow, which is why it has a
     * default here: a screen built without it draws cards as they always were.
     */
    val cardMode: String = com.jarvis.client.net.CardSummary.DEFAULT,
    /** The control's own words, as the PC last sent them. */
    val cardMoreLabel: String = com.jarvis.client.net.CardSummary.MORE_LABEL,
    /**
     * Lockdown is on (backend jarvis_asks_first.py, 2026-09-28): every way
     * out of the PC asks first, or has stopped. Home says so at the top -
     * the desktop bar's strip, in the phone's place.
     * [com.jarvis.client.JarvisRuntime.lockdown].
     */
    val lockdown: Boolean = false,
    /** The mode label ([com.jarvis.client.net.Modes.chipWords]); null when the PC has none. */
    val modeChip: String? = null,
    /** The colour name of the mode that is on. */
    val modeColour: String = "grey",
    /** Trusted mode's line or summary ([com.jarvis.client.JarvisRuntime.trusted]). */
    val trusted: com.jarvis.client.net.AsksFirst.Trusted? = null,
    /**
     * The prompt coach's switch as the PC last had it
     * ([com.jarvis.client.net.PromptCoach], ui/screens/PromptCoachBar.kt): the
     * words of the "Coach this" button and of its two send buttons, so the
     * chat bar and the PC can never disagree about them.
     *
     * Null is "not read yet", which draws nothing at all - the same as off.
     * The only reading that draws a line without a button is a PC whose answer
     * says it has no prompt coach ([com.jarvis.client.net.PromptCoach.missing]),
     * which is carried as a [com.jarvis.client.net.PromptCoach.View] with
     * `routeKnown` false.
     */
    val promptCoach: com.jarvis.client.net.PromptCoach.View? = null,
)

/**
 * May the mic be pressed while an answer streams? One rule with the press
 * itself: [com.jarvis.client.voice.MicPress].
 */
internal fun HomeState.micPressWorksWhileBusy(): Boolean =
    com.jarvis.client.voice.MicPress.pressable(
        micPress,
        voicePhase == VoiceSession.Phase.SPEAKING,
    )

/**
 * Home's notice: [Notice], with a failure's one fix button and its "Details"
 * (PlainErrors), or "Open screen-lock settings" when the notice is a risky
 * approval refused for want of a screen lock.
 */
@Composable
private fun HomeNotice(state: HomeState, actions: HomeActions) {
    val text = state.notice
    if (text == null) {
        // One notice at a time: the version one waits for any other to go.
        state.versionNotice?.let { Notice(it, actions.onDismissVersionNotice) }
        return
    }
    val problem = state.noticeProblem
    if (problem == null && SecurityRules.offersLockSettings(text)) {
        Notice(
            text,
            actions.onDismissNotice,
            actionLabel = SecurityRules.OPEN_LOCK_SETTINGS,
            onAction = actions.onOpenLockSettings,
        )
        return
    }
    if (problem == null && com.jarvis.client.net.SignedApproval.offersTurnOn(text)) {
        Notice(
            text,
            actions.onDismissNotice,
            actionLabel = com.jarvis.client.net.SignedApproval.TURN_ON,
            onAction = actions.onTurnOnSignedApprovals,
        )
        return
    }
    // With the link down the top line already says the PC cannot be found, so
    // this box said it a second time at length (the owner's phone, 2026-12-28).
    // A failed question keeps one short line, for its "Try again".
    val gone = problem != null && state.link != LinkState.CONNECTED &&
        com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable(problem.kind)
    if (!gone || problem?.chat == true) {
        Notice(
            if (gone) problem!!.says else text,
            actions.onDismissNotice,
            calm = problem == null && com.jarvis.client.net.AppSettingRoute.isAlreadyLine(text),
            details = if (gone) listOf(problem!!.fix, problem.details).filter { it.isNotBlank() }
                .joinToString("\n") else problem?.details,
            actionLabel = problem?.button,
            onAction = noticeAction(problem, actions),
        )
    }
    // An offer, never a substitution: only when the PC cannot be reached. With
    // Local AI off it offers to set it up instead (localai/LocalAiOffer.kt).
    val context = LocalContext.current
    val localAiWrites by com.jarvis.client.localai.LocalAiSettings.changes.collectAsState()
    val localAiOn = remember(problem?.kind, localAiWrites) {
        com.jarvis.client.localai.LocalAiSettings(
            com.jarvis.client.localai.SharedPrefsLocalAiFlags(context),
        ).enabled
    }
    val offer = com.jarvis.client.localai.LocalAiOffer
    val words = when {
        offer.shows(problem?.kind, localAiOn) -> offer.BUTTON to offer.LINE
        offer.showsSetup(problem?.kind, localAiOn) -> offer.SETUP_BUTTON to offer.SETUP_LINE
        else -> null
    }
    if (words != null) {
        Quiet(words.first, onClick = actions.onOpenLocalAi)
        Text(
            words.second,
            style = MaterialTheme.typography.labelSmall,
            color = LocalChrome.current.textLo,
        )
    }
}

@Immutable
data class HomeActions(
    val onDraftChange: (String) -> Unit,
    /** Words the prompt coach wrote or added to go in the box, tagged as such
     *  (never "typed"; [com.jarvis.client.net.Provenance.coachedTag]). */
    val onCoachDraft: (String) -> Unit,
    val onSend: () -> Unit,
    val onInterrupt: () -> Unit,
    /** Put the words in the box on the waiting list instead of sending now. */
    val onQueueFollowUp: () -> Unit = {},
    val onEditQueued: (Long) -> Unit = {},
    /** "Edit" under a message the owner sent: its words go back into the box. */
    val onEditMine: (String) -> Unit = {},
    /** "Reply to part": that part of an answer is quoted into the box. */
    val onReplyTo: (String) -> Unit = {},
    val onRemoveQueued: (Long) -> Unit = {},
    val onSendNextQueued: () -> Unit = {},
    /** The owner's "Send now" on one waiting message ([com.jarvis.client.JarvisRuntime.sendFollowUpNow]). */
    val onSendNowQueued: (Long) -> Unit = {},
    /** Send one message kept for the PC now, or drop it (offline/PcWait.kt). */
    val onSendKept: (Long) -> Unit = {},
    val onRemoveKept: (Long) -> Unit = {},
    val onConfirmPhoneOffer: () -> Unit = {},
    val onDeclinePhoneOffer: () -> Unit = {},
    val onApprove: (PendingItem) -> Unit,
    val onDeny: (PendingItem) -> Unit,
    val onApproveWithReset: ((PendingItem, onReset: () -> Unit) -> Unit)? = null,
    val onDenyWithReset: ((PendingItem, onReset: () -> Unit) -> Unit)? = null,
    /** A note before the first decision - AUTONOMY-PROPOSALS.md §3b. See ApprovalCard. */
    val onAmend: suspend (id: String, note: String) -> Unit,
    val onReconnect: () -> Unit,
    val onDismissNotice: () -> Unit,
    val onDismissVersionNotice: () -> Unit = {},
    val onOpenChecks: () -> Unit,
    /**
     * The standing model line's ONE action (the owner's decision of
     * 2026-10-13): ask the PC to run its own Windows task for the lane the chat
     * uses, then watch until it answers. Nothing is cleared by the press.
     */
    val onStartModelLane: () -> Unit,
    /**
     * The switch beside it (the owner's decision of 2026-10-14: "Also restart
     * the lane automatically when it dies"): turn the PC's automatic restarting
     * of a dead lane off, or back on. `true` asks for it ON. Both directions are
     * immediate and neither raises a card - a dead process cannot say whether it
     * crashed or was stopped on purpose, so this is how the owner says it.
     */
    val onSetLaneAuto: (Boolean) -> Unit,
    val onOpenInbox: () -> Unit,
    val onOpenBrain: () -> Unit,
    /**
     * "Choose a model" on a plain-error notice ([com.jarvis.client.net.PlainErrors.MODELS],
     * the `model_missing` kind). SEPARATE from [onOpenBrain] on purpose: the
     * owner reported on 2026-10-13 that the button "doesn't take me to a list
     * to actually choose from", and it did not - it opened the Brain at its
     * first section with nothing scrolled to and nothing opened, while the
     * Models plate is at the bottom of the "Atlas on your PC" heading, behind
     * its own menu. This one opens the Brain AT that plate.
     *
     * Since 2026-10-27 it is also the lane pill's own action on Home
     * ([LaneChip]): the owner asked for the model name to be the button that
     * opens the current-models menu, and the pill under the face is the one
     * place the phone shows that name. Navigation only - the plate's existing
     * switch/install actions keep their own approval cards.
     */
    val onOpenModelChoices: () -> Unit,
    /**
     * The Galaxy, from Home (the owner's request of 2026-10-11: "the galaxy on
     * the android app should be a direct button thr main screen if the app").
     * It opens the Brain's own "people-and-things" plate - the phone's Galaxy,
     * `EntitiesPlate.kt` - and nothing new: the plate carries the "Hide memory
     * lists and chat history" guard itself, so the button never shows a name
     * and never bypasses it.
     */
    val onOpenGalaxy: () -> Unit,
    /**
     * Reminders, in the place Home's row gave Appearance until 2026-11-02.
     *
     * The owner (2026-11-01): *"move appearance to only in settings for the
     * android app and replace the appearance button with a reminders button
     * instead"*. It opens Brain -> Coming up - the plate that already holds
     * "Reminders, alarms, timers and repeating jobs" (`brain.work.coming-up`),
     * exactly as "open coming up" and Find anything's own row do. Nothing new
     * is read and no route is added. Coming up is in `MenuCatalog.NEVER_HIDE`
     * (a due reminder must stay reachable, `ComingUpReachabilityTest`), so
     * this button is always drawn - like Settings and Help beside it - and
     * needs no show-for-visit.
     */
    val onOpenReminders: () -> Unit,
    /**
     * "Local AI" (2026-11-13): the phone's own on-device model screen
     * ([com.jarvis.client.localai.LocalAiScreen]), where a small GGUF model
     * runs on this phone with no PC and no internet.
     *
     * It is the ONE row in the More menu that needs no PC at all, which is why
     * its detail line says which machine answers. Navigation only: the screen's
     * switch ships OFF and its engine is created inside its own Load tap, so
     * this callback cannot start anything.
     */
    val onOpenLocalAi: () -> Unit = {},
    /**
     * Settings itself (2026-10-08): its own button in the row, beside
     * Reminders - it used to be three taps and a scroll away. Always shown,
     * like Help: "Settings and Help themselves always stay reachable"
     * (MenuCatalog's `entry.settings`, which is not hideable). It is also the
     * only way to Appearance since 2026-11-02, where that is a row of its own.
     */
    val onOpenSettings: () -> Unit,
    val onOpenFaq: () -> Unit,
    /** The Privacy screen (2026-12-30), from More. */
    val onOpenPrivacy: () -> Unit = {},
    /**
     * One of this phone's own Home cards, opened from the Home HUD
     * (2026-11-02). The id is a [HudLayout][com.jarvis.client.net.HudLayout]
     * card id - a real `MenuCatalog` id for an ordinary card, or one of the
     * three fixed safety ids - and how it resolves is [hudCardPlace]'s own
     * answer. Nothing here decides where a card goes: the layout already did.
     */
    val onOpenHudCard: (String) -> Unit = {},
    val blockerFor: (PendingItem) -> String?,
    /**
     * Re-read the waiting approval queue - the action drawn in Approve's place
     * on a card whose detail did not arrive (`net/CardDetail`, measured on the
     * owner's phone 2026-11-18: a cloud `change_own_config` card with no detail
     * offered a normal Approve).
     *
     * A READ, so it is never held: refreshing the list changes no decision and
     * approves nothing. Defaulted to nothing so a caller that has no queue read
     * still compiles; Home always passes the runtime's own `refreshPending`.
     */
    val onRefreshPending: () -> Unit = {},
    /**
     * The deny direction's blocker, which is the same rule minus the stale arm:
     * a stale link holds Approve and never Deny (2026-10-17). A separate
     * function because the card greys its two buttons from two calls.
     */
    val denyBlockerFor: (PendingItem) -> String?,
    val onVoiceBegin: () -> Unit,
    /**
     * The talk button's press has become a HOLD and the finger is still down
     * (2026-11-06). The session marks the live turn with it so a pause cannot
     * end a held sentence and send it while the owner is still speaking; see
     * [com.jarvis.client.voice.VoiceSession.holdStarted] and
     * [com.jarvis.client.voice.HoldEndRule]. Never called for a tap.
     */
    val onVoiceHoldStarted: () -> Unit,
    val onVoiceRelease: () -> Unit,
    val onVoiceCancel: () -> Unit,
    val onDismissVoiceNotice: () -> Unit,
    /**
     * Pause, resume, stop, or add a note to whatever Atlas is running -
     * AUTONOMY-PROPOSALS.md §3d; see [com.jarvis.client.JarvisRuntime.pauseTask].
     */
    val onPauseTask: suspend () -> Unit = {},
    val onResumeTask: suspend () -> Unit = {},
    val onStopTask: suspend () -> Unit = {},
    val onInjectTaskNote: suspend (note: String) -> Unit = {},
    /**
     * "Stop everything" - [com.jarvis.client.JarvisRuntime.stopEverything]:
     * the phone's speech, then the PC's `POST /api/stop_all`. Never held on
     * a stale link.
     */
    val onStopEverything: suspend () -> Unit = {},
    /**
     * The owner finished changing the split - a drag let go, a screen-reader
     * "Bigger face" / "Smaller face", or a double-tap back to the default.
     * Called once per change, never per frame, with the new fraction. The
     * caller saves it and hands it back as [HomeState.faceFraction].
     */
    val onFaceFractionCommitted: (Float) -> Unit = {},
    /** Atlas Live: open its screen (ui/screens/LiveScreen.kt), where it starts and ends. */
    val onOpenLive: () -> Unit = {},
    /**
     * "Atlas Presets" - the owner's ask of 2026-10-25: the presets control
     * moves out of the chat bar and into the More menu. It opens the Brain's
     * Hardware plate, where [FocusPresetsSection] is drawn - the same
     * destination OpenPlace gives "open focus presets"
     * (`Where.Go(Screen.BRAIN, "hardware")`, OpenPlace.kt). Navigation only:
     * choosing a preset still raises the contract's own approval card.
     */
    val onOpenPresets: () -> Unit = {},
    /**
     * The owner tapped Right or Wrong on the answer [turnId]. The runtime
     * works out whether that sets, changes or takes back the mark, and sends
     * nothing while the link is stale.
     */
    val onMarkAnswer: (turnId: String, tapped: AnswerMark) -> Unit = { _, _ -> },
    /**
     * Pin the answer whose words are [text] (the owner's request of
     * 2026-10-27: "a pin message button that pins the message and remembers
     * it"). [chatLabel] is the owner's question - the "which chat" the
     * Pinned messages list shows - and [chatId] is "" when this chat is not
     * kept, in which case the pin still keeps the words but cannot offer to
     * re-open the chat.
     *
     * Since 2026-12-15 the pin is kept on the PC with its chat when the PC
     * can keep it (docs/JARVIS-API.md section 18.8), else on this phone
     * ([com.jarvis.client.data.PinnedChatStore]), and the notice says which.
     */
    val onPinMessage: (chatId: String, chatLabel: String, text: String) -> Unit = { _, _, _ -> },
    /** Unpin the message pinned under this key - on the PC, or on this phone. */
    val onUnpinMessage: (key: String) -> Unit = {},
    // NOTE (2026-10-30): there is no "open pins" action here any more. The
    // pinned-messages list moved into History's header (the owner's choice:
    // "Tuck the rare ones behind one Filters button" also shortened More), so
    // History's own `onOpenPins` opens it - one screen, one route.
    /**
     * "Try the cloud model" on the answer on screen's own cloud offer
     * ([com.jarvis.client.net.ChatSession.tryCloudForLast]) - a genuinely
     * new turn, one tap, never a standing choice.
     */
    val onTryCloud: () -> Unit = {},
    /**
     * "Send it, and yes for this session" (2026-12-19): the same question, and
     * the owner's yes kept by the PC for this kind in this conversation
     * ([com.jarvis.client.net.ChatSession.tryCloudForSession]). The kind comes
     * from the route, never from the screen.
     */
    val onTryCloudSession: (String) -> Unit = {},
    /** A tap on one of [HomeState.choices], and their five minutes running out. */
    val onPickChoice: (String) -> Unit = {},
    val onChoicesExpired: () -> Unit = {},
    /** A tap on one of [HomeState.answerButtons] (the words it sends), and
     *  their five minutes running out. A tap approves nothing. */
    val onAnswerButton: (String) -> Unit = {},
    val onAnswerButtonsExpired: () -> Unit = {},
    /** A tap on an emoji reaction under the answer ("" takes it back). */
    val onReact: (String) -> Unit = {},
    /** Dismisses [HomeState.cloudOffer] without asking anything. */
    val onDismissCloudOffer: () -> Unit = {},
    /** "Think harder and try again" ([com.jarvis.client.net.ChatSession.thinkAgainForLast]). */
    val onThinkAgain: () -> Unit = {},
    /**
     * Undo the inbox tidy on [HomeState.inboxTidy] - one tap, no card
     * ([com.jarvis.client.JarvisRuntime.inboxTidyUndoDetached]). Held on a
     * stale link and while the lists are hidden: the strip disables the button.
     */
    val onInboxUndo: () -> Unit = {},
    /**
     * Forget the conversation and start afresh: the next question goes on
     * its own, with nothing before it. Clears the question and answer on
     * screen. Touches nothing the desktop has learned.
     */
    val onNewConversation: () -> Unit = {},
    /** "Earlier chats": History, where "Continue this chat" carries one on here. */
    val onEarlierChats: () -> Unit = {},
    /** The line about the chat itself, dismissed. */
    val onDismissChatNote: () -> Unit = {},
    /** "Start fresh with a summary" ([com.jarvis.client.net.ChatSession.startFreshWithSummary]). */
    val onFreshSummary: () -> Unit = {},
    /** "Pick up": reopen the offered chat here, the same as History's "Continue this chat". */
    val onPickUp: (String) -> Unit = {},
    /** "Not now": hide the offer for that chat. */
    val onDismissPickUp: () -> Unit = {},
    /**
     * File the owner's own words in Logseq ("logseq"), Joplin ("joplin") or
     * Obsidian ("obsidian") through the desktop -
     * [com.jarvis.client.JarvisRuntime.fileNote]. True once the desktop
     * accepted it (filed, or waiting for approval); false leaves the typed
     * text where it is.
     */
    val onFileNote: suspend (target: String, text: String) -> Boolean = { _, _ -> false },
    /**
     * Which note apps the desktop is set up for -
     * [com.jarvis.client.JarvisRuntime.noteTargets]. Asked when the plate
     * opens; only those get a button.
     */
    val onLoadNoteTargets: suspend () -> NoteCapture.Targets =
        { NoteCapture.Targets.Unknown("not checked yet") },
    /** Open or close the quick-note sheet (see [QuickNoteSheet]). */
    val onQuickNoteOpenChange: (Boolean) -> Unit = {},
    /** Drop the attached picture without sending it. */
    val onRemovePicture: () -> Unit = {},
    /**
     * Open the system's file picker for one document (PDF, Word, Excel,
     * PowerPoint, text, Markdown or CSV) or, while the PC's Pictures feature
     * works, one photo - the ONE "Attach a file" row since 2026-11-01, when
     * the separate Photo row went. No storage permission and no new route: the
     * picker hands over one file's bytes, which are read into memory, and the
     * PC reads them within the question they were sent with. A photo picked
     * here never goes down that document path.
     *
     * The Boolean is [HomeState.pictureOffered]: with it false the picker does
     * not even offer images (the Photo row's old gate, kept).
     */
    val onAttachFile: (withPictures: Boolean) -> Unit = {},
    /** Drop the attached document without sending it. */
    val onRemoveAttach: () -> Unit = {},
    /**
     * Puts the recent captured notifications' redacted text into the same
     * "shared text" chip the Share sheet and the clipboard hotkey use
     * ([com.jarvis.client.data.CapturedNotifications.sharedText]) - the
     * owner still presses Send themselves, exactly like any other shared
     * text; nothing here reaches a chat on its own.
     */
    val onAttachNotifications: () -> Unit = {},
    /**
     * "Photo to reminder": send the attached picture to the PC, which
     * PROPOSES a reminder ([com.jarvis.client.net.PhotoReminder]). Sets
     * nothing up.
     */
    val onFindDateInPicture: () -> Unit = {},
    /** Drop the shared text without sending it. */
    val onDropShared: () -> Unit = {},
    /** "Forget it": throw the held look at the screen away without asking anything. */
    val onForgetLook: () -> Unit = {},
    /** End the PC's "Watch with me". Never held on a stale link, never a card. */
    /** Returns a plain line when the PC could not be reached, else null. */
    val onStopWatching: suspend () -> String? = { null },
    /** The owner's tap on "Watch this phone with me": Android asks its own question next. */
    val onStartPhoneWatch: () -> Unit = {},
    /** Ends Watch on this phone. Never held on a stale link, never a card. */
    val onStopPhoneWatch: suspend () -> Unit = {},
    /** Opens Android's Usage access screen. */
    val onOpenUsageAccess: () -> Unit = {},
    /** Open the release page in the browser. Downloads nothing itself. */
    val onOpenUpdate: () -> Unit = {},
    /** Open the Modes screen (the label under Home's status line). */
    val onOpenModes: () -> Unit = {},
    /**
     * Open Android's own screen-lock settings - offered beside the notice
     * that a risky approval was refused because this phone has no screen
     * lock ([SecurityRules.offersLockSettings]; the owner's "no lock, no
     * risky approval", 2026-09-25).
     */
    val onOpenLockSettings: () -> Unit = {},
    /**
     * The one button beside the notice "Risky approvals from this phone need
     * to be signed...": makes the approval key and asks the PC for its card
     * ([com.jarvis.client.net.SignedApproval.offersTurnOn]).
     */
    val onTurnOnSignedApprovals: () -> Unit = {},
    /**
     * Start or end a temporary chat - a new conversation either way
     * ([com.jarvis.client.JarvisRuntime.setTemporaryChat]).
     */
    val onToggleTemporary: () -> Unit = {},
    /** "Chat inside it" on a project offer: the same new chat as choosing the project. */
    val onAcceptProjectOffer: () -> Unit = {},
    /** "Not now" on a project offer: not offered again in this conversation. */
    val onDeclineProjectOffer: () -> Unit = {},
    /** "Remind me" on a promise offer: ONE reminder, held on a stale link. */
    val onAcceptPromiseOffer: () -> Unit = {},
    /** "Not now" on a promise offer: quiet for 1, 7, then 30 days. */
    val onDeclinePromiseOffer: () -> Unit = {},
    /**
     * Turn "Think about this one" on or off for the NEXT question
     * ([com.jarvis.client.JarvisRuntime.setThinkOnce]). Memory only: no
     * request, no card, nothing stored - it adds one field to the next
     * question's request and clears itself as that question goes.
     */
    val onToggleThinkOnce: () -> Unit = {},
    /** Read the words of these facts from the PC, by id ([com.jarvis.client.JarvisRuntime.memoryUsed]). */
    val onLoadUsed: suspend (List<Long>) -> com.jarvis.client.net.MemoryUsed.Read =
        { com.jarvis.client.net.MemoryUsed.Read.Missing },
    /** Forget ONE fact, after the confirm ([com.jarvis.client.JarvisRuntime.forgetAutoFact]). */
    val onForgetUsed: suspend (Long) -> Pair<Boolean, String> = { false to "" },
    /** Wrong / Not relevant here / Don't bring this up on ONE fact ([com.jarvis.client.JarvisRuntime.memoryFeedback]). */
    val onFeedbackUsed: suspend (Long, String) -> Pair<Boolean, String> = { _, _ -> false to "" },
    /** "Save question as a test" on a wrong-marked answer ([com.jarvis.client.JarvisRuntime.saveTestDraft]). */
    val onSaveTestDraft: suspend (turnId: String, question: String?, answer: String?) -> Pair<Boolean, String> =
        { _, _, _ -> false to "" },
    /**
     * "Where this came from" (feasibility I42/I132): this answer's own
     * reading-tool receipts and its quote check, by turn_id
     * ([com.jarvis.client.JarvisRuntime.chatSources]).
     */
    val onLoadSources: suspend (String?) -> com.jarvis.client.net.ChatSources.Read =
        { com.jarvis.client.net.ChatSources.Read.Missing },
    /**
     * "3 recalled · 2 near" (the owner's decision of 2026-10-08, "Just the
     * number"): how many things the PC's own search reached for, counts
     * only, never the words ([com.jarvis.client.JarvisRuntime.retrieveCount]).
     */
    val onLoadRetrieveCount: suspend (String?) -> com.jarvis.client.net.RetrieveCount.Read =
        { com.jarvis.client.net.RetrieveCount.Read.Missing },
    /** The spending table under an answer ([com.jarvis.client.JarvisRuntime.spendingTable]). A read. */
    val onLoadSpendingTable: suspend (String?) -> com.jarvis.client.net.Spending.Read =
        { com.jarvis.client.net.Spending.Read.Gone(com.jarvis.client.net.Spending.TABLE_GONE) },
    /** The picture card under an answer ([com.jarvis.client.JarvisRuntime.visualCard]). A read. */
    val onLoadVisual: suspend (String?) -> com.jarvis.client.net.VisualChat.Read =
        { com.jarvis.client.net.VisualChat.Read.Gone(com.jarvis.client.net.VisualChat.GONE) },
    /** The card as a file to share or save ([com.jarvis.client.JarvisRuntime.exportVisual]). */
    val onExportVisual: suspend (kotlinx.serialization.json.JsonObject, String) ->
    Pair<com.jarvis.client.net.VisualChat.Exported?, String> =
        { _, _ -> null to com.jarvis.client.net.VisualChat.NOT_SAVED },
    /** Reads the answer's changes ([com.jarvis.client.JarvisRuntime.undoChangeRead]). A read. */
    val onReadUndo: suspend (List<String>) -> com.jarvis.client.net.UndoChange.Read =
        { com.jarvis.client.net.UndoChange.Read(available = false) },
    /**
     * Undo one change ([com.jarvis.client.JarvisRuntime.undoChangeUndo]): the
     * PC raises its approval card; this answers nothing on it.
     */
    val onUndoChange: suspend (String) -> com.jarvis.client.net.UndoChange.Press =
        { com.jarvis.client.net.UndoChange.Press(false, com.jarvis.client.net.UndoChange.w("missing"), false) },
    /** Show a hidden memory list, after the phone's lock says it is the owner. */
    val onShowPrivate: () -> Unit = {},
    /** "Try again" under a failed question: ask the same question again. */
    val onRetryQuestion: () -> Unit = {},
    /** The offer's "Keep link alive": Android's own battery dialog. */
    val onKeepLinkAlive: () -> Unit = {},
    /** The offer's "Not now". */
    val onDismissKeepAlive: () -> Unit = {},
    /** Simple Home on or off ([SimpleHome]), the same save Appearance makes. */
    val onSetSimpleHome: (Boolean) -> Unit = {},
    /**
     * "Playing on your PC" (2026-09-28): what is playing, in the PC's own
     * sentence, or null ([com.jarvis.client.JarvisRuntime.pcMedia]). A read.
     */
    val onPcMedia: suspend () -> String? = { null },
    /**
     * ONE media button on the PC - play, pause, next or previous
     * ([com.jarvis.client.JarvisRuntime.pcMediaControl]). No card; refused on
     * a stale link. @return the sentence to show.
     */
    val onPcMediaControl: suspend (String) -> String = { "" },
)

/**
 * What a failure notice's ONE fix button does, by the contract file's action
 * ([com.jarvis.client.net.PlainErrors]): ask a failed question again or
 * reconnect, open Checks (the connection settings) or Mind (the model).
 * Null for no button.
 */
internal fun noticeAction(
    problem: com.jarvis.client.net.PlainErrors.Shown?,
    actions: HomeActions,
): (() -> Unit)? {
    val p = problem ?: return null
    if (p.button.isEmpty()) return null
    return when (p.action) {
        com.jarvis.client.net.PlainErrors.RETRY -> if (p.chat) actions.onRetryQuestion else actions.onReconnect
        com.jarvis.client.net.PlainErrors.RECONNECT -> actions.onReconnect
        com.jarvis.client.net.PlainErrors.CONNECTION -> actions.onOpenChecks
        com.jarvis.client.net.PlainErrors.MODELS -> actions.onOpenModelChoices
        else -> null
    }
}

@Composable
fun HomeScreen(
    state: HomeState,
    actions: HomeActions,
    /**
     * The streamed reply, read as a lambda rather than passed as a value.
     *
     * Every token used to rebuild HomeState, which recomposed the link bar, the
     * whole list and the composer while the face was drawing at 60fps on the
     * same thread. Reading it inside the one composable that draws it keeps a
     * streaming reply from touching anything else.
     */
    reply: () -> String,
    /**
     * What is typed in the composer, read as a lambda for the same reason as
     * `reply` above.
     *
     * It used to be a field of HomeState, so every keystroke rebuilt the state
     * and recomposed the link bar, the face block, every visible approval card
     * and the reply while the reactor was animating on the same thread. Read
     * here only inside `Composer`, a character now invalidates the composer and
     * nothing else.
     */
    draft: () -> String,
    /** Read in the draw phase only — see VoiceButton. */
    micLevel: State<Float>,
    /**
     * Atlas's own voice while he is speaking, null when he is not.
     *
     * Nullable rather than zeroed, and the difference is the whole point: the
     * face treats null as "no level is coming" and substitutes its own
     * speech-shaped envelope, so a flat 0f would read as a voice that is
     * playing and perfectly silent and hold the reactor still through every
     * answer.
     */
    speechLevel: State<Float?>,
    modifier: Modifier = Modifier,
    /**
     * Atlas's voice at the moment being heard - `Speaker.mouthNow`, see
     * FaceView's `speechMouth`. Read by the face's frame loop only.
     */
    speechMouth: (FloatArray) -> Boolean = { false },
) {
    val motion = LocalMotion.current
    val density = LocalDensity.current

    // The phone's own Home HUD (2026-11-02): the arrangement the owner saved in
    // the editor, and the hide rules the rest of the screen already reads.
    // Collected once here rather than inside HomeBar, so the whole screen works
    // from one answer - and so a hidden menu empties its Home card exactly as it
    // empties its settings row.
    val hudLayout by com.jarvis.client.JarvisRuntime.menus.hudLayout.collectAsState()
    val hudMenus by com.jarvis.client.JarvisRuntime.menus.view.collectAsState()
    // The emergency stop is an ACTION, not a door: the HUD's compact safety row
    // runs the same `onStopEverything` the Stop plate below already runs.
    val stopScope = rememberCoroutineScope()

    // Only the navigation row is ever hidden. The status line above it is
    // always on screen - see StatusLine for why that is not negotiable.
    // rememberSaveable, so turning the phone does not snap an open row shut.
    var navOpen by rememberSaveable { mutableStateOf(false) }
    // A short screen (split screen, a phone on its side) has no room to keep
    // the navigation row open: it folds behind the status line there.
    val shortScreen = com.jarvis.client.net.ScreenFit.isShort(LocalConfiguration.current.screenHeightDp)
    val navPinned = SimpleHome.navPinned(state.navAlwaysShown, shortScreen, state.simpleHome)
    val navShown = navPinned || navOpen

    // The one More menu, shared by the chat composer and the full-screen face
    // bar (the owner's ask of 2026-10-25: one shared menu rather than two that
    // can drift apart). Hoisted here, so both surfaces open the same dialog.
    var moreOpen by rememberSaveable { mutableStateOf(false) }
    // The writing tool picked in More ([com.jarvis.client.ui.parts.ChatTool]),
    // shown under the box; "fresh" until it has been started once.
    var chatTool by remember { mutableStateOf<com.jarvis.client.ui.parts.ChatTool?>(null) }
    var chatToolFresh by remember { mutableStateOf(false) }
    // "Chat only" (the owner's ask of 2026-12-11: full-screen chat that keeps the
    // box and the chat's options but drops everything else). A visit-long
    // switch like "Show chat", not a saved setting, and saveable so turning the
    // phone does not drop it. The status line, approval cards and the Stop plate
    // are NOT dressing: they stay (rule 4), as does the More menu.
    var chatOnly by rememberSaveable { mutableStateOf(false) }
    // Simple Home (2026-12-26, SimpleHome.kt): the same dressing goes as for
    // "Chat only", but for good and with the face kept. Everything that hides
    // dressing reads [lean]; the face and the way back read [chatOnly] alone.
    val lean = SimpleHome.lean(chatOnly, state.simpleHome)
    // The Home cards, behind the "Cards" button beside the chat box (the
    // owner's choice 1A, 2026-11-30). Saveable, so turning the phone does not
    // shut the list the owner is reading.
    var cardsOpen by rememberSaveable { mutableStateOf(false) }
    // "Coach this" lives in that menu now. Pressing it bumps this counter;
    // the coach bar above the box runs the ask and its advice panel still
    // opens beside the words it is about (see PromptCoachBar's `request`).
    var coachTick by remember { mutableIntStateOf(0) }

    // "Was this answer right?" typed into the box asks for the answer's own
    // menu instead of being sent to the PC (the owner's field test of
    // 2026-11-01: they typed it, the phone sent it, and Atlas answered it as
    // a question). Pressing Send bumps this number; the answer on screen opens
    // the menu the chevron opens when it sees a new one, and opens nothing at
    // all while an answer is still arriving.
    var answerMenuTick by remember { mutableIntStateOf(0) }
    // The newest request the answer has already opened a menu for. Kept HERE
    // and not in the answer, because a LazyColumn throws away what scrolls off
    // the screen: an answer composed again must not open a menu nobody asked
    // for, and the list must not stop scrolling to it either.
    var answerMenuServed by remember { mutableIntStateOf(0) }

    // ---- The split between the face and the conversation -----------------
    //
    // Three values, kept apart on purpose:
    //  - ownFraction: the owner's own split. It starts from, and follows,
    //    state.faceFraction, and changes here only when the owner finishes a
    //    drag, uses a screen-reader action or double-taps the handle - each
    //    reported through onFaceFractionCommitted for the caller to save.
    //  - fold: a temporary "make the face small" that is never saved (see
    //    Fold) - for approvals, or from a tap on the handle.
    //  - live: what is on screen at this instant. Read ONLY in the Layout's
    //    measure block below, so a drag that moves it every frame re-measures
    //    three children and recomposes nothing. The old BoxWithConstraints
    //    read it in composition, so every drag frame re-ran the face block
    //    and the whole list.
    var ownFraction by remember {
        mutableFloatStateOf(state.faceFraction.coerceIn(MIN_FACE_FRACTION, MAX_FACE_FRACTION))
    }
    LaunchedEffect(state.faceFraction) {
        ownFraction = state.faceFraction.coerceIn(MIN_FACE_FRACTION, MAX_FACE_FRACTION)
    }

    // Starts already folded when approvals are waiting as Home appears, so
    // coming back to Home does not play a shrink the owner has already seen.
    var fold by remember {
        mutableStateOf(
            if (state.makeRoomForApprovals && state.pending.isNotEmpty()) Fold.APPROVALS else Fold.NONE,
        )
    }
    // "The first one arrives": empty to non-empty makes room, and the room is
    // given back once nothing is waiting. A second card arriving while the
    // owner has already unfolded the face does not fold it again on them.
    val hasPending = state.pending.isNotEmpty()
    LaunchedEffect(hasPending) {
        if (hasPending) {
            if (state.makeRoomForApprovals && fold == Fold.NONE) fold = Fold.APPROVALS
        } else if (fold == Fold.APPROVALS) {
            fold = Fold.NONE
        }
    }

    // ---- Full screen (FaceSize.FULL_SCREEN): the face and a microphone ----
    //
    // The chat and the typing box step aside, but never over something that
    // needs the owner: an approval waiting, or a task running or paused,
    // brings the normal layout straight back, because a card nobody can see
    // is a decision nobody can make. So does a desktop that offers no voice -
    // a microphone that cannot be used is not a way to talk to Atlas. The
    // status line stays on screen throughout; it is not something any size
    // can hide.
    //
    // "Show chat" is a peek for this visit, not a setting: keyed on the size,
    // so picking Full screen again starts in full screen, and saveable, so
    // turning the phone mid-peek does not snap the chat away.
    var peekChat by rememberSaveable(state.faceSize) { mutableStateOf(false) }
    val taskShowing = state.activity == Activity.WORKING || state.activity == Activity.PAUSED
    // Landscape or split screen: no height for the face pane (net/ScreenFit).
    val voiceMode = state.faceSize.voiceOnly && state.voiceOffered &&
        !hasPending && !taskShowing && !peekChat && !chatOnly && !shortScreen

    // Whether the keyboard is up. A derived boolean over the inset, so the
    // keyboard's own slide - a new inset every frame - flips this once
    // rather than recomposing the screen on every frame of it.
    val ime = WindowInsets.ime
    val imeVisible by remember(ime, density) { derivedStateOf { ime.getBottom(density) > 0 } }
    // The owner moved the handle while typing: their choice wins until the
    // keyboard next closes.
    var keepSizeWhileTyping by remember { mutableStateOf(false) }
    LaunchedEffect(imeVisible) {
        if (!imeVisible) keepSizeWhileTyping = false
    }

    val typing = state.shrinkWhileTyping && imeVisible && !keepSizeWhileTyping
    val shrunk = typing ||
        fold == Fold.MANUAL ||
        (fold == Fold.APPROVALS && state.makeRoomForApprovals)
    val target = if (shrunk) MIN_FACE_FRACTION else ownFraction

    val live = remember { mutableFloatStateOf(target) }
    var dragging by remember { mutableStateOf(false) }
    // Glides to wherever the split should be. motion.state() is zero-length
    // under reduced motion, so the layout simply snaps there instead. A drag
    // cancels a glide in progress - the finger wins.
    LaunchedEffect(target, dragging) {
        if (dragging) return@LaunchedEffect
        val from = live.floatValue
        if (from != target) {
            animate(from, target, animationSpec = motion.state()) { value, _ ->
                live.floatValue = value
            }
        }
    }

    val paneHeight = remember { PaneHeight() }
    // A plain pixel delta from the drag, turned into a fraction of the room
    // the two panes actually share - measured, not assumed, because the
    // navigation row (shown or not) and the keyboard both change it.
    val dragState = rememberDraggableState { deltaPx ->
        val h = paneHeight.px
        if (h > 0) {
            live.floatValue = (live.floatValue + deltaPx / h)
                .coerceIn(MIN_FACE_FRACTION, MAX_FACE_FRACTION)
        }
    }

    // The owner reached for the handle: any temporary fold stops here, and
    // what they do next is their own split.
    fun takeOver() {
        fold = Fold.NONE
        if (imeVisible) keepSizeWhileTyping = true
    }

    fun commit(fraction: Float) {
        val f = fraction.coerceIn(MIN_FACE_FRACTION, MAX_FACE_FRACTION)
        ownFraction = f
        actions.onFaceFractionCommitted(f)
    }

    Column(
        modifier
            .fillMaxSize()
            .background(LocalChrome.current.surface0).liquidField(LocalLiquid.current, LocalAccent.current, LocalChrome.current.cloudInk)
            .navigationBarsPadding()
            .imePadding(),
    ) {
        StatusLine(
            state = state,
            actions = actions,
            navShown = navShown,
            onNavToggle = if (navPinned) null else { shown -> navOpen = shown },
        )
        // The full-screen face keeps them at the top, so nothing is over it.
        val tabsBelow = state.tabsAtBottom && !voiceMode
        val floatTabs = tabsBelow && navShown && !chatOnly && !imeVisible
        // Slides, not pops. With a fade alone AnimatedVisibility hands over
        // the row's whole height on the first frame and takes it back on the
        // last, so the face below jumped by the row's height each way.
        AnimatedVisibility(
            // Out of the way while typing: see HomeStatusBlock's `typing`.
            // Or at the foot of the chat instead (UnderTabs), if picked.
            visible = navShown && !chatOnly && !imeVisible && !tabsBelow,
            enter = expandVertically(motion.enter(), expandFrom = Alignment.Top) + fadeIn(motion.enter()),
            exit = shrinkVertically(motion.micro(), shrinkTowards = Alignment.Top) + fadeOut(motion.micro()),
        ) {
            NavRow(state, actions)
        }
        if (chatOnly) {
            // The one way back, always on screen while the rest is hidden.
            Row(
                Modifier.fillMaxWidth().background(LocalChrome.current.surface1).padding(horizontal = 12.dp),
                horizontalArrangement = Arrangement.End,
            ) {
                Quiet(MoreMenuWords.CHAT_ONLY_EXIT, onClick = { chatOnly = false })
            }
        } else {
        }
        // Notices, Lockdown, approvals off, updates: one line, the rest a tap
        // away (HomeStatus.kt). The signs below are never folded into it.
        HomeStatusBlock(state, actions, lean, keyboardUp = imeVisible)
        // The mode that is on, the same as on the PC. A tap opens Modes.
        // Not while typing: the room is for the conversation.
        if (!chatOnly && !lean && !imeVisible) state.modeChip?.let { words ->
            Row(
                Modifier.padding(horizontal = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                ModeDot(state.modeColour)
                Quiet("  $words", onClick = actions.onOpenModes)
            }
        }
        // Atlas Live's sign on Home while it is on (here or on the PC) -
        // the review's C2: Live was invisible here, and hard to find. It stays
        // on Simple Home, because it says the microphone is open.
        if (!chatOnly) HomeLiveStrip(onOpen = actions.onOpenLive)
        if (!lean) HomeWebJobStrip()

        val listState = rememberLazyListState()
        // Where "Open the approval →" actually lands. The id used to be set and
        // then dropped unread, so the tap navigated home and left the reader to
        // find the right card themselves.
        //
        // Scrolled to by the card's own KEY, never by counting rows (second
        // Android audit, N3, 2026-10-09). The cards below are keyed by their
        // own id (`items(state.pending, key = { it.id })`), and the old sum of
        // ten conditional items - kept in step by hand, by a comment asking the
        // next person to remember - silently named a different row the moment
        // anything was added above them. This one place sends the owner to
        // decide something, so it is the worst place for that class of bug.
        // From the top: a notification can open Home with the thread scrolled
        // anywhere, and the walk only ever moves down.
        val focusCard = state.focusApproval?.takeIf { id -> state.pending.any { it.id == id } }
        LaunchedEffect(state.focusApproval, focusCard) {
            val id = focusCard ?: return@LaunchedEffect
            // Room first. At the owner's 75% the list was about 130dp tall,
            // so scrolling to the top of a card left its Approve and Deny
            // below the bottom edge. This only moves the layout; the card is
            // still decided by the owner, by hand.
            if (state.makeRoomForApprovals && fold == Fold.NONE) fold = Fold.APPROVALS
            scrollToKey(listState, id, fromTop = true)
        }

        // Keep a streaming reply in view. The reply is the last item, below
        // every approval card, and grew out of sight with nothing to say it
        // was there. Stops for the rest of this reply the moment the owner
        // drags the list themselves, and never runs while a notification has
        // sent them to a card - pulling the list away from the card they were
        // sent to decide would be worse than a reply they have to scroll to.
        //
        // Driven by the list's own layout rather than by the reply text: the
        // layout is what says how far the reply's bottom edge overhangs, and
        // reading the text here would recompose this whole screen per token.
        // "Continue this chat" lands on the reply plate, where the carried-on
        // chat and its note are (the second chat audit, phone C7); nothing is
        // scrolled when a notification has sent the owner to a card.
        val carriedOn = state.thread.isNotEmpty() && state.lastUserText == null
        LaunchedEffect(carriedOn, state.chatNote) {
            if (carriedOn && state.focusApproval == null) {
                listState.animateScrollToItem((listState.layoutInfo.totalItemsCount - 1).coerceAtLeast(0))
            }
        }

        // The answer's own menu was asked for in words. Bring the answer into
        // view FIRST: a LazyColumn composes only what is on screen, and the
        // composable that owns the menu has to exist before it can open one
        // (the owner may have scrolled up the thread before typing). It lands
        // on the answer's END, not its top - the answer is usually taller than
        // the panel, and its top is where "Earlier in this chat" is, which is
        // the same half-visible panel this screen had to stop showing from
        // "Show chat" (2026-11-02).
        LaunchedEffect(answerMenuTick) {
            if (answerMenuTick > 0) landOnNewest(listState, animate = true)
        }

        // "Show chat" lands on the newest words, not on the top of the thread
        // (the owner's report of 2026-11-02, with two screenshots: "the show
        // chat and then back to full screen in the Android app not showing the
        // chat properly", the transcript line cut by the panel edge). Full
        // screen composes no conversation list at all, so tapping "Show chat"
        // lays this list out for the FIRST time - and a LazyColumn laid out for
        // the first time starts at its first row: the Home cards, then "Earlier
        // in this chat", then half a question, with the answer that was just on
        // screen below the bottom edge. Nothing else moves it: the reply's own
        // follow effect only runs while an answer is still arriving, so a
        // finished chat stayed where it was laid out. Every time the chat is
        // opened, including after "Back to full screen", it lands again.
        LaunchedEffect(peekChat) {
            if (peekChat) landOnNewest(listState)
        }

        // A card that arrives while Atlas is still answering is shown from its
        // TOP, and the reply is not followed while any card waits (field test
        // 2026-12-31: following "Thinking" pushed the card's words off the
        // screen, leaving only Deny and Approve). What is approved must be
        // readable first.
        val cardWaiting by rememberUpdatedState(state.pending.isNotEmpty())
        val newestCard = state.pending.lastOrNull()?.id
        LaunchedEffect(newestCard) {
            val id = newestCard ?: return@LaunchedEffect
            if (state.streaming && state.focusApproval == null) {
                if (state.makeRoomForApprovals && fold == Fold.NONE) fold = Fold.APPROVALS
                scrollToKey(listState, id, fromTop = true)
            }
        }

        val listPadPx = with(LocalDensity.current) { 14.dp.roundToPx() }
        LaunchedEffect(state.streaming, state.followReply, state.focusApproval) {
            if (!state.streaming || !state.followReply || state.focusApproval != null) {
                return@LaunchedEffect
            }
            var handsOn = false
            launch {
                listState.interactionSource.interactions.collect { interaction ->
                    if (interaction is DragInteraction.Start) handsOn = true
                }
            }
            snapshotFlow {
                val info = listState.layoutInfo
                val last = info.visibleItemsInfo.lastOrNull()
                when {
                    last == null -> 0
                    // The reply is further down than anything on screen.
                    last.key != REPLY_KEY -> Int.MAX_VALUE
                    // Less the room the floating tabs take, so the newest
                    // words are followed to above the glass, not under it.
                    else -> last.offset + last.size - info.viewportEndOffset +
                        (info.afterContentPadding - listPadPx).coerceAtLeast(0)
                }
            }.collect { overhang ->
                if (handsOn || overhang <= 0 || cardWaiting) return@collect
                if (overhang == Int.MAX_VALUE) {
                    listState.scrollToItem(listState.layoutInfo.totalItemsCount - 1)
                } else {
                    listState.scrollBy(overhang.toFloat())
                }
            }
        }

        val handleWords =
            if (shrunk) "Made small" else "${(ownFraction * 100).roundToInt()} percent of the screen"

        // "Is there a FINISHED answer on the screen?" - the same test that
        // draws the answer's chevron. Defined once and handed to BOTH typing
        // boxes, so the chat's "was this answer right?" and the face bar's
        // cannot disagree about whether there is a menu to open (2026-11-02).
        val hasFinishedAnswer: () -> Boolean = { !state.streaming && reply().isNotBlank() }

        // The resizable region: the face pane, a drag handle, and the
        // conversation below it, sharing whatever height is left once the
        // status line, the navigation row (when shown) and the composer have
        // taken theirs.
        if (voiceMode) {
            FaceBlock(
                state, actions, micLevel, speechLevel,
                speechMouth = speechMouth,
                modifier = Modifier.weight(1f).fillMaxWidth(),
            )
            ReadingStopLine()
            VoiceBar(
                state,
                actions,
                reply,
                draft,
                micLevel,
                onShowChat = { peekChat = true },
                onOpenMore = { moreOpen = true },
                // A question typed in the bar does go to the PC, and then the
                // chat opens so the whole thread is there: since 2026-11-06 the
                // box above this bar scrolls, so the answer ON SCREEN is
                // readable without it, but earlier turns and the answer's own
                // menu still live in the chat. Said here, where `peekChat`
                // lives - the bar itself knows nothing about the split.
                onTypedSend = { peekChat = true },
                // "Was this answer right?" typed in the face box opens the
                // answer's own menu instead of being sent, exactly as in the
                // chat box (2026-11-02). The menu is drawn in the conversation
                // (see Reply), which full screen does not compose, so the chat
                // is opened for it - the same move a typed question makes.
                onOpenAnswerMenu = {
                    peekChat = true
                    answerMenuTick += 1
                },
                hasFinishedAnswer = hasFinishedAnswer,
            )
        } else {
            if (state.faceSize.hidden || chatOnly || shortScreen) {
                // No face at all: the conversation takes the whole room, and
                // there is no split, so no handle either. Nothing about the
                // face is composed, so its frame loop does not run.
                //
                // The three Brain doors used to live inside the face's caption
                // strip, so hiding the face took them away with it - and with
                // them the Model door the owner asked for on 2026-10-27 ("the
                // model name should be the button that opens the current-models
                // menu"). They are drawn here as well as in FaceBlock, from the
                // same composable, so the doors outlive the face.
                Column(Modifier.weight(1f).fillMaxWidth()) {
                    if (!lean) ModelDoorsRow(
                        actions = actions,
                        color = LocalChrome.current.textLo,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 4.dp),
                    )
                    UnderTabs(
                        state, actions, listState,
                        floating = floatTabs,
                        modifier = Modifier.weight(1f).fillMaxWidth()
                            // Sci-fi: one line when the waiting cards change.
                            .scifiTrace(state.pending.map { it.id }),
                    ) { listModifier, room ->
                        ConversationList(
                            state = state,
                            showStopPlate = chatOnly,
                            actions = actions,
                            reply = reply,
                            listState = listState,
                            openAnswerMenuTick = answerMenuTick,
                            openAnswerMenuServed = answerMenuServed,
                            onAnswerMenuServed = { answerMenuServed = it },
                            modifier = listModifier,
                            bottomRoom = room,
                        )
                    }
                }
            } else {
                Layout(
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    content = {
                        FaceBlock(
                            state, actions, micLevel, speechLevel,
                            speechMouth = speechMouth,
                            modifier = Modifier.layoutId(PANE_FACE),
                        )

                        ResizeHandle(
                            stateWords = handleWords,
                            tapLabel = if (shrunk) "Give the face its room back" else "Make the face small",
                            dragState = dragState,
                            onDragStart = {
                                if (shrunk) takeOver()
                                dragging = true
                            },
                            onDragEnd = {
                                commit(live.floatValue)
                                dragging = false
                            },
                            onTap = {
                                if (shrunk) {
                                    takeOver()
                                } else {
                                    fold = Fold.MANUAL
                                }
                            },
                            onReset = {
                                takeOver()
                                commit(DEFAULT_FACE_FRACTION)
                            },
                            onNudge = { step ->
                                takeOver()
                                commit(live.floatValue + step)
                            },
                            modifier = Modifier.layoutId(PANE_HANDLE).fillMaxWidth(),
                        )

                        UnderTabs(
                            state, actions, listState,
                            floating = floatTabs,
                            modifier = Modifier.layoutId(PANE_LIST)
                            // Sci-fi: one line when the waiting cards change.
                            .scifiTrace(state.pending.map { it.id }),
                        ) { listModifier, room ->
                            ConversationList(
                                state = state,
                                showStopPlate = chatOnly,
                                actions = actions,
                                reply = reply,
                                listState = listState,
                                openAnswerMenuTick = answerMenuTick,
                                openAnswerMenuServed = answerMenuServed,
                                onAnswerMenuServed = { answerMenuServed = it },
                                modifier = listModifier,
                                bottomRoom = room,
                            )
                        }
                    },
                ) { measurables, constraints ->
                    val width = constraints.maxWidth
                    val height = if (constraints.hasBoundedHeight) constraints.maxHeight else 0
                    val handle = measurables.first { it.layoutId == PANE_HANDLE }
                        .measure(Constraints(minWidth = width, maxWidth = width, minHeight = 0, maxHeight = height))
                    val room = (height - handle.height).coerceAtLeast(0)
                    paneHeight.px = room
                    // The one read of `live`, here in measure: a drag frame re-runs
                    // this block and nothing above it.
                    var faceHeight = (room * live.floatValue).roundToInt().coerceIn(0, room)
                    // THE CHOSEN SIZE IS WHAT THE FACE GETS (the owner,
                    // 2026-10-13: "Full screen is large enough, the other sizes
                    // causes jarvis face to be way too small no matter what size
                    // i select"). A fixed size used to be only a MAXIMUM - the
                    // pane's own share of the screen was taken first, and the
                    // face was drawn at whatever height was left over, so Large
                    // (260dp) and Medium (200dp) both came out at the same
                    // leftover and choosing between them changed nothing.
                    //
                    // So the pane is grown to hold the size he picked, and the
                    // conversation takes what is left. Two things still win over
                    // it: a folded face (an approval waiting, a tap on the
                    // handle, the keyboard - `shrunk`) keeps its small pane, and
                    // the conversation keeps MIN_LIST_HEIGHT, so a card that
                    // needs deciding is never pushed off the screen. The two
                    // `fill` sizes are left alone: they are meant to grow with
                    // the pane, and their size is the split, not a fixed box.
                    val wanted = if (shrunk || state.faceSize.fill || state.faceSize.hidden) {
                        0
                    } else {
                        with(density) {
                            (state.faceSize.sizeDp.dp + FACE_PANE_CHROME).toPx().roundToInt()
                        }
                    }
                    val listFloor = with(density) { MIN_LIST_HEIGHT.toPx().roundToInt() }
                    // Tabs at the foot of the list: it keeps their height too.
                    val tabsRoom = if (floatTabs) with(density) { FLOATING_TABS_ROOM.roundToPx() } else 0
                    val most = (room - listFloor - tabsRoom).coerceAtLeast(0)
                    faceHeight = maxOf(faceHeight, wanted).coerceIn(0, most)
                    // Too short to draw the face at all: keep just the row of
                    // doors, and give the rest of the pane to the conversation
                    // rather than leave a blank gap above a waiting card.
                    val doorsOnly = with(density) { DOORS_ONLY_HEIGHT.roundToPx() }
                    val smallestFacePane = with(density) {
                        (com.jarvis.client.net.ScreenFit.FACE_MIN_DP.dp + FACE_PANE_CHROME).roundToPx()
                    }
                    if (faceHeight < smallestFacePane) faceHeight = minOf(faceHeight, doorsOnly)
                    val face = measurables.first { it.layoutId == PANE_FACE }
                        .measure(Constraints.fixed(width, faceHeight))
                    val list = measurables.first { it.layoutId == PANE_LIST }
                        .measure(Constraints.fixed(width, room - faceHeight))
                    layout(width, height) {
                        face.place(0, 0)
                        handle.place(0, faceHeight)
                        list.place(0, faceHeight + handle.height)
                    }
                }
            }
            if (peekChat && state.faceSize.voiceOnly && state.voiceOffered) {
                Box(
                    Modifier
                        .fillMaxWidth()
                        .background(LocalChrome.current.surface1)
                        .padding(horizontal = 12.dp),
                    contentAlignment = Alignment.CenterEnd,
                ) {
                    Quiet("Back to full screen", onClick = { peekChat = false })
                }
            }
            // One box (the owner's choice 1A, 2026-11-30): the things that need
            // the owner in a hurry sit right above the chat box, where a thumb
            // is, and every other Home card is one tap behind "Cards".
            // Sci-fi: the message box and its buttons are one group, one line.
            Column(Modifier.fillMaxWidth().scifiTrace(Unit, onArrival = true)) {
                if (!lean) {
                    PresetLoadingLine()
                    // The task the PC is working through, with its step and time
                    // left (TaskProgressPlate.kt; the same 4-second read as the
                    // preset line, so no new request). Drawn only while one runs.
                    TaskProgressHomeLine()
                }
                // Simple Home keeps the row's safety chips (Stop and Approvals: a
                // safety control is never behind a menu) and moves only its Cards
                // button into More (SimpleHome.kt).
                if (!chatOnly) {
                    HomeBar(
                        layout = hudLayout,
                        menus = hudMenus,
                        onOpen = actions.onOpenHudCard,
                        onStop = { stopScope.launch { actions.onStopEverything() } },
                        onOpenCards = { cardsOpen = true },
                        waiting = state.pending.size,
                        showCards = !state.simpleHome,
                    )
                }
                ReadingStopLine()
                Composer(
                    state,
                    draft,
                    actions,
                    micLevel,
                    onOpenMore = { moreOpen = true },
                    coachTick = coachTick,
                    // "Was this answer right?" (the owner's field test of
                    // 2026-11-01): open the answer's own menu instead of sending
                    // the words. Only a FINISHED answer has one - the same test
                    // that draws the chevron - so the box can say why nothing
                    // happened instead of opening a menu on half a reply.
                    onOpenAnswerMenu = { answerMenuTick += 1 },
                    hasFinishedAnswer = hasFinishedAnswer,
                    chatTool = chatTool,
                    chatToolFresh = chatToolFresh,
                    onChatToolStarted = { chatToolFresh = false },
                    onChatToolClose = { chatTool = null; chatToolFresh = false },
                )
            }
        }
    }
    // The shared More menu, drawn once for whichever surface opened it: the
    // chat bar's "More" or the full-screen face bar's. One composable, so the
    // two lists cannot disagree about what the chat offers.
    if (moreOpen) {
        HomeMoreMenu(
            state = state,
            actions = actions,
            // The Home HUD's top strip is split since 2026-11-10: the More menu
            // draws its informational cards, from the same saved layout and hide
            // rules Home reads, so a card cannot say two different things.
            layout = hudLayout,
            menus = hudMenus,
            onDismiss = { moreOpen = false },
            onCoachThis = { coachTick += 1 },
            onChatOnly = { chatOnly = true },
            onOpenCards = { cardsOpen = true },
            // The tools write into the composer's box, which full screen has not got.
            onChatTool = if (voiceMode) null else { tool -> chatTool = tool; chatToolFresh = true },
        )
    }
    if (cardsOpen) {
        HomeCardsDialog(
            layout = hudLayout,
            menus = hudMenus,
            onOpen = actions.onOpenHudCard,
            onStop = { stopScope.launch { actions.onStopEverything() } },
            onDismiss = { cardsOpen = false },
        )
    }
    // The quick-note sheet, drawn once for BOTH layouts and deliberately
    // OUTSIDE the `voiceMode` branch above it: full screen composes no
    // conversation list, so a row in that list could never open for it (the
    // owner's report of 2026-11-01: "the quick note button doesn't do
    // anything"). See [QuickNoteSheet].
    if (state.quickNoteOpen) {
        QuickNoteSheet(actions)
    }
}

/**
 * The conversation: task controls, notices, approval cards and the reply.
 *
 * Its own composable so the split pane's content stays three plain children
 * the measure block can find by id.
 */
@Composable
private fun ConversationList(
    state: HomeState,
    actions: HomeActions,
    reply: () -> String,
    listState: LazyListState,
    /** A new number means "open the current answer's menu" - see [Reply]. */
    openAnswerMenuTick: Int = 0,
    /** The newest of those the answer has already opened - see [Reply]. */
    openAnswerMenuServed: Int = 0,
    /** The answer has looked at that request, so it is used up. */
    onAnswerMenuServed: (Int) -> Unit = {},
    /** True when the bar with "Emergency stop" is hidden ("chat only"). */
    showStopPlate: Boolean = false,
    modifier: Modifier = Modifier,
    /** Room left at the end of the list for the floating tabs ([UnderTabs]). */
    bottomRoom: Dp = 0.dp,
) {
    val chrome = LocalChrome.current
    val motion = LocalMotion.current
    // The cards are on screen here, so the floating pill stays out of the way.
    DisposableEffect(Unit) {
        com.jarvis.client.ui.HomeCardList.shown += 1
        onDispose { com.jarvis.client.ui.HomeCardList.shown -= 1 }
    }
    // The step view (net/TaskSteps): in the list itself, under the cards, so
    // it never covers one. It follows the live activity panel's setting.
    val panelMode by com.jarvis.client.JarvisRuntime.settings.activityPanel.collectAsState()
    val panelLog by com.jarvis.client.JarvisRuntime.panelLog.collectAsState()
    val panelRun by com.jarvis.client.JarvisRuntime.panelRun.collectAsState()
    val stepsNow = com.jarvis.client.ui.parts.rememberTickingNow(panelRun, 15_000L)
    val steps = if (panelMode == com.jarvis.client.data.ActivityPanelMode.OFF) {
        null
    } else {
        com.jarvis.client.net.TaskSteps.of(
            panelLog, panelRun, state.activity,
            com.jarvis.client.net.CardWords.waiting(state.pending)?.title, stepsNow,
        )
    }
    val stepsScope = rememberCoroutineScope()
    // The PC's own card setting (net/CardSummary, the owner's request of
    // 2026-10-09): read here from the runtime's flow, the same way this file
    // already reads the live status and the pending queue - so a change made on
    // the PC, or by asking Atlas, redraws the cards without a restart. It is
    // read once for the whole list, not once per card, and it only ever decides
    // which words a card draws.
    val cardMode by com.jarvis.client.JarvisRuntime.cardMode.collectAsState()
    val cardMoreLabel by com.jarvis.client.JarvisRuntime.cardMoreLabel.collectAsState()
    val cardLook by com.jarvis.client.JarvisRuntime.cardLook.collectAsState()
    LazyColumn(
        state = listState,
        modifier = modifier,
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 14.dp + bottomRoom),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // Approval cards come first: what needs the owner is at the top, with
        // nothing above it to scroll past (the owner, 2026-12-23).
        if (state.pending.isNotEmpty()) {
            // One card needs no heading: the status line already says it is
            // waiting, and the card says the rest.
            if (state.pending.size > 1) {
                item(key = "approvals-label") {
                    Column {
                        Kicker("${state.pending.size} waiting on you", color = chrome.warnInk)
                        // Said once here instead of under every card. Wording
                        // only: it gates nothing.
                        Gap(4)
                        Text(
                            "Nothing runs until you decide.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                        )
                    }
                }
            }
            val waitingIds = state.pending.map { it.id }
            items(state.pending, key = { it.id }) { item ->
                ApprovalCard(
                    item = item,
                    positionKey = com.jarvis.client.ui.approval.cardPositionKey(waitingIds, item.id),
                    blocker = actions.blockerFor(item),
                    denyBlocker = actions.denyBlockerFor(item),
                    // Outlined, not auto-answered: scrolling to a card and
                    // marking it is the whole of "open the approval". Rule
                    // 4 - nothing is ever approved without a deliberate
                    // decision - is untouched by it.
                    focused = item.id == state.focusApproval,
                    // The PC's own card setting (net/CardSummary): start short
                    // with an "Explain more" control, or always show
                    // everything. Read from the PC so both apps agree, and
                    // cosmetic only - it changes which words are drawn.
                    cardMode = cardMode,
                    moreLabel = cardMoreLabel,
                    cardLook = cardLook,
                    onApprove = { onReset ->
                        val handler = actions.onApproveWithReset
                        if (handler != null) handler(item, onReset) else actions.onApprove(item)
                    },
                    onDeny = { onReset ->
                        val handler = actions.onDenyWithReset
                        if (handler != null) handler(item, onReset) else actions.onDeny(item)
                    },
                    onAmend = { note -> actions.onAmend(item.id, note) },
                    // The blank-cheque guard's only action: a card with no
                    // readable detail draws this in Approve's place (net/CardDetail).
                    onRefresh = actions.onRefreshPending,
                    swipeAllowed = state.swipeDecides,
                    security = state.security,
                    signedApprovals = state.signedApprovals,
                    pictureHidden = state.memoryHidden,
                    showFooter = state.pending.size == 1,
                    // UI-AUDIT-2026-09-26 item 6: a new card fades in, and the
                    // cards below glide up to fill the gap left by one that
                    // is decided (Compose's own built-in item animation - the
                    // "idiomatic equivalent" the item asks for where a direct
                    // port of the desktop's slide isn't this list's job).
                    // `motion.enter()` is the same 200ms/ease token the
                    // desktop's own card-in animation uses, and it collapses
                    // to 0ms under reduced motion like every other use of it.
                    modifier = Modifier.animateItem(
                        fadeInSpec = motion.card(),
                        fadeOutSpec = motion.card(),
                        placementSpec = motion.card(),
                    ),
                )
            }
        }

        // "Stop everything" (the owner's decision of 2026-09-25; the
        // desktop's Alt+Shift+X). Shown whenever Atlas is doing anything -
        // on the PC, or talking on this phone - and never held on a stale
        // link: see JarvisRuntime.stopEverything.
        val busy = (state.activity != Activity.IDLE && state.activity != Activity.ERROR) ||
            state.streaming || state.voicePhase == VoiceSession.Phase.SPEAKING
        if (busy && showStopPlate) {
            item(key = "stop-everything") { StopEverythingPlate(actions) }
        }
        // "Atlas is watching" (owner, 2026-09-28): the PC's Watch with me,
        // said here too, with Stop. Stop is never held on a stale link.
        if (state.watchSign != null) {
            item(key = "pc-watching") { PcWatchingPlate(state.watchSign, actions.onStopWatching, pcScreen = true) }
        }
        // A video watched together: said here the whole time, with Stop.
        state.watchAlong?.let { item(key = "watch-along") { WatchAlongSign(it) } }
        // ...and the same for THIS phone's screen ("Watch this phone with me").
        if (state.phoneWatchSign != null) {
            item(key = "phone-watching") { PcWatchingPlate(state.phoneWatchSign, { actions.onStopPhoneWatch(); null }) }
        }
        // AUTONOMY-PROPOSALS.md §3d. Shown only while the server itself
        // reports a task running or paused - never while merely thinking
        // about a chat reply, which WORKING is also used for elsewhere;
        // that overlap is accepted here the same way the status line's own
        // THINKING/WORKING merge already is, since a stray control on a
        // short chat turn costs nothing and hiding it during a real task
        // would cost the one thing this section exists for.
        if (steps != null) {
            item(key = "task-steps") {
                Plate {
                    com.jarvis.client.ui.TaskStepsView(
                        steps,
                        // The cards are the list's first items.
                        onReview = { stepsScope.launch { listState.animateScrollToItem(0) } },
                        details = {
                            com.jarvis.client.net.ActivityPanel
                                .rows(panelLog, running = panelRun?.endedMs == null)
                                .takeLast(com.jarvis.client.net.ActivityPanel.SHOWN)
                                .forEach {
                                    Text(
                                        com.jarvis.client.net.ActivityPanel.glyph(it.mark) + " " + it.text,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = chrome.textMid,
                                    )
                                }
                        },
                    )
                }
            }
        }
        if (state.activity == Activity.WORKING || state.activity == Activity.PAUSED) {
            item(key = "task-controls") {
                TaskControlsPlate(
                    paused = state.activity == Activity.PAUSED,
                    cardWaiting = state.pending.isNotEmpty(),
                    stepsShown = steps != null,
                    actions = actions,
                )
            }
        }

        // Quick note is NOT a row in this list any more (2026-11-01). It was
        // appended at the end, so a tap could open it below the fold - and in
        // full screen this list is not composed at all. It is now the sheet
        // [QuickNoteSheet], drawn above both layouts.

        // The play queue on this phone (2026-12-27), only while one runs.
        item(key = "play-queue") { PlayQueuePlate() }

        // "Playing on your PC" (2026-09-28): play, pause, next, previous -
        // greyed while the link is stale (rule 4), no card.
        item(key = "pc-media") {
            PcMediaPlate(
                canAct = state.link == LinkState.CONNECTED && !state.stale,
                actions = actions,
            )
        }

        // "Inbox tidy by voice" (2026-09-28): ten minutes of Undo after a
        // tidy card was approved. A strip, not a card - it approves nothing.
        state.inboxTidy?.let { strip ->
            item(key = "inbox-tidy") {
                InboxTidyPlate(strip, busy = state.inboxTidyBusy, onUndo = actions.onInboxUndo)
            }
        }

        // Always the last item - the follow-the-reply effect relies on it.
        item(key = REPLY_KEY) {
            Reply(
                reply,
                state.streaming,
                state.lastUserText,
                feedback = state.answerFeedback,
                // When this answer finished, for the menu's first, read-only
                // line (the desktop HUD's own line in the same place).
                answerAtMs = state.answerAtMs,
                // The owner typed "was this answer right?" instead of asking
                // a question: open the menu the chevron opens.
                openMenuRequest = openAnswerMenuTick,
                openMenuServed = openAnswerMenuServed,
                onMenuRequestServed = onAnswerMenuServed,
                // The same test every other write on the phone uses: a mark is
                // not an approval, but it is still sent to the desktop, and
                // nothing is sent over a link that cannot be confirmed live.
                canMark = state.link == LinkState.CONNECTED && !state.stale,
                onMark = actions.onMarkAnswer,
                answerThumbs = state.answerThumbs,
                answerSteps = state.answerSteps,
                usageLine = state.usageLine,
                jobCard = state.jobCard,
                onSaveTestDraft = actions.onSaveTestDraft,
                conversationTurns = state.conversationTurns,
                onNewConversation = actions.onNewConversation,
                // The per-message menu's pin half (the owner's request of
                // 2026-10-27). `allowed` is false in a temporary chat, and the
                // menu says so instead of drawing a control that would refuse.
                pins = PinMenu(
                    chatId = state.chatId,
                    pinnedKeys = state.pinnedKeys,
                    full = state.pinsFull,
                    allowed = state.pinsAllowed,
                    onPin = actions.onPinMessage,
                    onUnpin = actions.onUnpinMessage,
                ),
                // Hidden while "Hide memory lists and chat history" hides the lists:
                // the thread is the chat's own words (the owner, 2026-09-28).
                thread = if (state.memoryHidden) emptyList() else state.thread,
                onEditMine = actions.onEditMine,
                onReplyTo = actions.onReplyTo,
                readOutside = state.readOutside,
                idleNextLine = state.idleNextLine,
                waiting = state.chatWaiting,
                note = state.answerNote,
                crisis = state.crisisAnswer,
                cloudOffer = state.cloudOffer,
                cloudCard = state.cloudCard,
                choices = state.choices,
                onPickChoice = actions.onPickChoice,
                onChoicesExpired = actions.onChoicesExpired,
                answerButtons = state.answerButtons,
                onAnswerButton = actions.onAnswerButton,
                emoji = state.answerEmoji,
                onReact = actions.onReact,
                onAnswerButtonsExpired = actions.onAnswerButtonsExpired,
                onTryCloud = actions.onTryCloud,
                onTryCloudSession = actions.onTryCloudSession,
                onDismissCloudOffer = actions.onDismissCloudOffer,
                thinkAgain = state.thinkAgain,
                onThinkAgain = actions.onThinkAgain,
                used = UsedAnswer(
                    ids = state.usedIds,
                    canAct = state.link == LinkState.CONNECTED && !state.stale,
                    hidden = state.memoryHidden,
                    showBusy = state.showPrivateBusy,
                    onShow = actions.onShowPrivate,
                    load = actions.onLoadUsed,
                    forget = actions.onForgetUsed,
                    feedback = actions.onFeedbackUsed,
                    leftOut = state.topicsLeftOut,
                ),
                sources = SourcesAnswer(
                    turnId = state.answerTurnId,
                    hidden = state.memoryHidden,
                    load = actions.onLoadSources,
                ),
                // "3 recalled · 2 near" (the owner's decision of 2026-10-08):
                // counts only, and asked for only while the memory lists are
                // not hidden - the PC blanks this route itself in that state,
                // so this is the same rule rather than a second one.
                retrieve = RetrieveAnswer(
                    question = state.lastUserText,
                    hidden = state.memoryHidden,
                    load = actions.onLoadRetrieveCount,
                ),
                spending = SpendingAnswer(
                    tableId = state.answerTableId,
                    hidden = state.memoryHidden,
                    load = actions.onLoadSpendingTable,
                ),
                visual = VisualAnswer(
                    visualId = state.answerVisualId,
                    hidden = state.memoryHidden,
                    load = actions.onLoadVisual,
                    export = actions.onExportVisual,
                ),
                // Undo for each change this answer made that can still be
                // undone; the PC's approval card decides.
                undoChange = UndoAnswer(
                    ids = state.answerUndoIds,
                    hidden = state.memoryHidden,
                    read = actions.onReadUndo,
                    undo = actions.onUndoChange,
                ),
            )
        }
    }
}

/**
 * The line across the top of Home that says, in words, whether what is on
 * the screen can be trusted. Always shown. Not a setting.
 *
 * It used to live in the bar the 395a526 change hid by default, which left
 * Home with no words at all for Offline, Stale or Retry. The face cannot
 * carry that news: it deliberately holds still for the first seconds of an
 * outage, later settles into a state that means "nothing is wrong", and
 * never changes at all for a stale stream on a live socket. JarvisRuntime
 * counts on this line to say "reconnecting" instead - rule 4 blocks acting
 * on a stale stream, and a screen showing last-known data without saying so
 * is the one thing that rule cannot tolerate.
 *
 * The status words are the way to Checks, as before. While the row is set to
 * "Hidden until swiped", a swipe down anywhere on the line shows the
 * navigation row and a swipe up hides it; the chevron at the end does the same
 * with a tap, for anyone who does not swipe and for TalkBack, which cannot
 * perform the swipe at all. Set to "Always shown" - the default since
 * 2026-10-05 - there is nothing to toggle, so neither the swipe nor the
 * chevron is drawn (onNavToggle comes in null below).
 */
@Composable
private fun StatusLine(
    state: HomeState,
    actions: HomeActions,
    navShown: Boolean,
    /** Null when the navigation row is always shown - nothing to toggle. */
    onNavToggle: ((Boolean) -> Unit)?,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val thresholdPx = with(LocalDensity.current) { REVEAL_THRESHOLD.toPx() }
    val linked = state.link == LinkState.CONNECTED
    // The PC is answering and its own model is not (2026-10-13: both of the
    // owner's lanes were dead for about five hours and this screen said
    // "Connected" the whole time). Its own state, never merged with the link's
    // - see com.jarvis.client.ModelWords. Only ever drawn from the PC's own
    // `ollama` field, never from a read that failed.
    val modelDown = com.jarvis.client.ModelWords.isDown(state.status?.ollama)
    // Hands-free (the owner's request, 2026-11-04): the one-line state, where
    // the app already says whether anything is wrong - "Hands-free" while the
    // PC has it armed, and NOTHING otherwise. A PC without the feature (404,
    // or `available: false`) draws nothing here at all: "Hands-free: not on
    // this PC" read as if the mode were on (the owner's report, 2026-11-05),
    // and the honest sentence lives in Settings, Voice, where the switch
    // would be (net/Handsfree.kt `NOT_HERE`). Never a second dot and never a
    // colour of its own: it is one more fact about a link that is already drawn.
    val handsfreeLine by com.jarvis.client.JarvisRuntime.handsfreeLine.collectAsState()

    // Two different facts, never merged into one word: whether the stream is up,
    // and whether Atlas is busy. Collapsing them is how a client ends up
    // showing "thinking" at a desktop that went away ten minutes ago.
    val (dot, label) = when {
        state.phoneOnly -> chrome.textMid to com.jarvis.client.offline.PhoneOnlyWords.HOME_LINE
        !linked -> chrome.badMark to com.jarvis.client.offline.PcDownWords.steady(
            state.linkDetail, com.jarvis.client.LinkWords.statusLine(state.linkDetail),
        )
        state.stale -> chrome.warnMark to "Catching up…"
        state.pending.isNotEmpty() -> chrome.warnMark to "Waiting for your OK"
        else -> when (state.activity) {
            Activity.LISTENING -> chrome.warnMark to "Listening"
            Activity.THINKING, Activity.WORKING -> accent to "Thinking"
            Activity.PAUSED -> chrome.warnMark to "Paused"
            Activity.SPEAKING -> accent to "Speaking"
            Activity.ERROR -> chrome.badMark to "Error on the desktop"
            else -> chrome.okMark to when (state.power) {
                "quiet" -> "Connected · quiet"
                "standby" -> "Connected · standby"
                else -> "Connected"
            }
        }
    }
    // Words, not only the dot's colour: red and amber alone say nothing to
    // a colour-blind reader, and the dot is always paired with a word.
    //
    // A live link with a dead model gets the amber of "something is wrong,
    // nothing is lost" rather than the green of "all is well": the dot has to
    // disagree with "Connected" above, or the one fact this line was added for
    // is the dot's colour alone.
    val tone = when {
        !linked -> chrome.badInk
        state.stale -> chrome.warnInk
        modelDown -> chrome.warnInk
        else -> chrome.textHi
    }
    // The rest of the line - where requests run, what is waiting, which
    // model - only while the stream is live. After "Offline" or "Stale"
    // these would be last-known facts presented as current ones.
    val extras = if (linked && !state.stale) {
        buildList<String> {
            when (state.status?.lane?.lowercase()) {
                "local" -> add("Local")
                "cloud" -> add("Cloud")
            }
            state.status?.model?.let { add(it) }
            // Hands-free: whether this PC is reading cards out to this phone.
            // Last but one, so the model's own warning below keeps the final
            // word - that one is the thing that needs doing.
            handsfreeLine?.let { add(it) }
            // Last, so the one thing that needs doing is the last word on the
            // line rather than buried in the middle of it.
            com.jarvis.client.ModelWords.homeSuffix(state.status?.ollama, state.status?.ollamaState)
                ?.let { add(it) }
        }.joinToString(" · ")
    } else {
        ""
    }

    Row(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .then(
                if (onNavToggle == null) {
                    Modifier
                } else {
                    Modifier.pointerInput(navShown) {
                        var total = 0f
                        detectVerticalDragGestures(
                            onDragStart = { total = 0f },
                            onDragEnd = {
                                if (!navShown && total > thresholdPx) onNavToggle(true)
                                if (navShown && total < -thresholdPx) onNavToggle(false)
                            },
                        ) { change, dragAmount ->
                            change.consume()
                            total += dragAmount
                        }
                    }
                },
            )
            .padding(horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        // The status words are the way to the checks - and only the words.
        // They used to share one `pressable` with the model lane's own lines
        // and controls underneath them, so the plate was a single button and
        // a tap meant for "Connected" could land on "Don't restart it for me":
        // the owner turned automatic restarting off twice that way (REPORT B8,
        // field test 2026-10-29). The lane's lines are now a SIBLING below this
        // row, inside a plain Column that answers no tap of its own.
        Column(Modifier.weight(1f)) {
            StatusWordsRow(
                dot = dot,
                label = label,
                extras = extras,
                tone = tone,
                // The same two states the old code gated its lines on: the VPN
                // line only under an offline link, the progress line only on a
                // live and fresh one. Both are decided here, so the row itself
                // draws exactly what it is handed.
                vpnLine = state.vpnLine.takeIf { !linked },
                detail = state.activityDetail.takeIf { linked && !state.stale },
                onOpenChecks = actions.onOpenChecks,
            )
            ModelLaneLines(
                state = state,
                actions = actions,
                modelDown = modelDown,
            )
        }

        // The moon while quiet hours run on this phone (PhoneQuiet).
        val quietNow by androidx.compose.runtime.produceState(false) {
            while (true) {
                value = com.jarvis.client.JarvisRuntime.phoneQuietNow()
                kotlinx.coroutines.delay(30_000)
            }
        }
        if (quietNow) {
            com.jarvis.client.ui.parts.StatusArt(
                com.jarvis.client.ui.theme.MotionArea.MOON,
                Modifier.padding(end = 6.dp).semantics { contentDescription = "Quiet hours" },
            )
        }
        // The hourglass while a card waits for the owner's answer.
        if (linked && !state.stale && state.pending.isNotEmpty()) {
            com.jarvis.client.ui.parts.StatusArt(
                com.jarvis.client.ui.theme.MotionArea.HOURGLASS,
                Modifier.padding(end = 6.dp),
                colour = chrome.warnMark,
            )
        }

        // Shown only while there is something to retry: offline, and also
        // "Catching up…" (phone walk-through, 2026-09-27). A link that is up
        // but has gone quiet - often a half-dead socket after the phone slept
        // - used to offer nothing to tap, and could sit there until a 90
        // second read timeout noticed. Retry is the same forced reconnect as
        // offline; it approves nothing, and acting stays blocked until the
        // link is trusted again (rule 4).
        if (!linked || state.stale) {
            Quiet("Retry", onClick = actions.onReconnect)
        }

        // ONE tap from Home to History (the owner's request of 2026-10-29:
        // "i want the chat history accessible directly from the jarvis hud on
        // desktop, and one click from the android jarvis app"). It is on the
        // status line, which is the one row no screen size, menu or setting
        // hides, so it is there the moment the app opens - not behind Brain or
        // the More menu. Since 2026-10-30 this is the phone's ONE "where are my
        // old chats" door as well: the More menu's "Earlier chats" row led to
        // this same screen and was removed rather than kept twice.
        // It says nothing about any chat, so "Hide memory lists and chat
        // history" leaves it alone: History itself hides its list until Show is
        // confirmed, exactly as the Brain's own way in does.
        Quiet(
            ChatLog.HOME_ENTRY,
            color = chrome.textMid,
            modifier = Modifier.semantics { contentDescription = ChatLog.HOME_ENTRY_TITLE },
            onClick = actions.onEarlierChats,
        )

        if (onNavToggle != null) {
            NavToggle(shown = navShown, onToggle = onNavToggle)
        }
    }
}

/**
 * The status words themselves - the way to Checks, and ONLY the words.
 *
 * Pulled out of [StatusLine] for the 2026-10-29 phone field test (REPORT.md
 * B8): this row used to share one `pressable` with the model lane's lines and
 * controls underneath it, so Home's whole plate was one button and a tap aimed
 * at "Connected" could land on "Don't restart it for me". The owner turned
 * automatic model restarting off twice that way. The lane's own lines are now
 * [ModelLaneLines], a SIBLING below this row that answers no tap of its own.
 *
 * Only the words are handed in, so a control can never be drawn inside the
 * tap target again: this composable has no `content` slot.
 */
@Composable
private fun StatusWordsRow(
    dot: androidx.compose.ui.graphics.Color,
    label: String,
    extras: String,
    tone: androidx.compose.ui.graphics.Color,
    vpnLine: String?,
    detail: String?,
    onOpenChecks: () -> Unit,
) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.insetShape)
            .pressable(onClick = onOpenChecks)
            .heightIn(min = HANDLE_HEIGHT)
            .padding(horizontal = 10.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Dot(dot)
        Spacer(Modifier.width(10.dp))
        Column {
            Text(
                buildAnnotatedString {
                    append(label)
                    if (extras.isNotEmpty()) {
                        withStyle(SpanStyle(color = chrome.textMid)) {
                            append(" · ")
                            append(extras)
                        }
                    }
                },
                style = MaterialTheme.typography.labelMedium,
                color = tone,
                // Two lines, not one: an offline reason from the runtime
                // is a sentence, and it is the one thing on this line
                // that says what to do.
                maxLines = 6,
                overflow = TextOverflow.Ellipsis,
            )
            // Why the link is most likely down, when Android says no
            // VPN is up at all (phone walk-through N1, 2026-09-27).
            if (vpnLine != null) {
                Text(
                    vpnLine,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                    maxLines = 6,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            // The progress line, AUTONOMY-PROPOSALS §3c: the backend's own
            // per-step sentence, under the state it belongs to.
            if (detail != null) {
                Text(
                    detail,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

/**
 * The model lane's own lines and controls, under the status words and NOT
 * inside their tap target (REPORT.md B8).
 *
 * Every sentence here is the PC's, drawn verbatim - this screen composes
 * nothing - and every control is its own button with its own label, so a tap
 * can only ever do the one thing it is written on.
 */
@Composable
private fun ModelLaneLines(
    state: HomeState,
    actions: HomeActions,
    modelDown: Boolean,
) {
    val chrome = LocalChrome.current
    Column(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp, vertical = 2.dp)
            .padding(bottom = 4.dp),
    ) {
        // The one action beside "Model not running" (the owner's decision of
        // 2026-10-13). ONE button, offered only while the PC says a press
        // would really start something - so a lane that is up, a PC with no
        // such task, and "the PC did not say" all draw nothing.
        if (modelDown) {
            val words = com.jarvis.client.net.ModelLane
                .buttonWords(state.modelLane)
            val canPress = com.jarvis.client.net.ModelLane
                .canPress(state.modelLane, state.laneStarting)
            // The PC's own line while it is starting (how long it has been),
            // and its own sentence when a start did not come up.
            val laneNote = state.laneFailure
                ?: com.jarvis.client.net.ModelLane.detail(state.modelLane)
            if (words.isNotEmpty()) {
                Quiet(
                    text = words,
                    enabled = canPress,
                    color = chrome.warnInk,
                    onClick = actions.onStartModelLane,
                )
            }
            if (laneNote.isNotEmpty()) {
                Text(
                    laneNote,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (state.laneFailure != null) chrome.warnInk else chrome.textMid,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        // The automatic-restart sentence and its switch moved to Settings
        // ("The local model" card, ModelLaneSection.kt) on 2026-10-31, after
        // the owner's screenshot: the paragraph and its button sat at the top
        // of Home permanently, and he asked for them to live in Settings
        // instead. Home keeps only the Start button above, which appears ONLY
        // while the lane is really down - it is not permanent wording.
    }
}

/**
 * The tap alternative to swiping the status line: shows or hides the
 * navigation row. 48dp square, labelled for TalkBack with its state.
 */
@Composable
private fun NavToggle(shown: Boolean, onToggle: (Boolean) -> Unit) {
    val chrome = LocalChrome.current
    Box(
        Modifier
            .size(HANDLE_HEIGHT)
            .clip(LocalRadii.current.insetShape)
            .pressable(onClick = { onToggle(!shown) })
            .semantics {
                contentDescription = "Navigation"
                stateDescription = if (shown) "Shown" else "Hidden"
            },
        contentAlignment = Alignment.Center,
    ) {
        // A chevron rather than the pill: this one is a button, and it
        // points where the row will go - down to open, up to close. Drawn
        // in textMid, which is measured as text, so it clears the 3:1 a
        // control's only visible sign needs on every theme.
        Canvas(Modifier.size(width = 14.dp, height = 8.dp)) {
            val stroke = 2.dp.toPx()
            val top = if (shown) size.height else 0f
            val tip = if (shown) 0f else size.height
            val tipAt = Offset(size.width / 2f, tip)
            for (x in listOf(0f, size.width)) {
                drawLine(
                    color = chrome.textMid,
                    start = Offset(x, top),
                    end = tipAt,
                    strokeWidth = stroke,
                    cap = StrokeCap.Round,
                )
            }
        }
    }
}

/** The height the tabs take at the foot of the conversation. */
private val FLOATING_TABS_ROOM = 76.dp

/** How far the conversation fades out at its edges under Liquid Glass. */
private val SCROLL_FADE = 22.dp

/**
 * The conversation, with the tabs at its foot when the owner picked "Bottom"
 * ([floating]). Under Liquid Glass they float over it: what scrolls under
 * them is bent by the glass, and the words fade out at the list's edges. In
 * every other theme, and while an approval card waits, there is no overlap:
 * the list simply ends above the tabs, so nothing is ever drawn over a card.
 * They are never over the face.
 */
@Composable
private fun UnderTabs(
    state: HomeState,
    actions: HomeActions,
    listState: LazyListState,
    floating: Boolean,
    modifier: Modifier = Modifier,
    list: @Composable (Modifier, Dp) -> Unit,
) {
    val behind = rememberGraphicsLayer()
    var origin by remember { mutableStateOf(Offset.Zero) }
    val over = floating && LocalLiquid.current.bend && state.pending.isEmpty()
    Box(modifier.onGloballyPositioned { origin = it.positionInRoot() }) {
        Column(Modifier.fillMaxSize()) {
            val listModifier = if (over) {
                Modifier
                    .graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }
                    .drawWithContent {
                        // Recorded whole for the glass to bend; drawn faded here.
                        behind.record { this@drawWithContent.drawContent() }
                        drawLayer(behind)
                        val fade = SCROLL_FADE.toPx().coerceAtMost(size.height / 4f)
                        if (listState.canScrollBackward) {
                            drawRect(
                                Brush.verticalGradient(listOf(Color.Transparent, Color.Black), 0f, fade),
                                blendMode = BlendMode.DstIn,
                            )
                        }
                        drawRect(
                            Brush.verticalGradient(
                                listOf(Color.Black, Color.Transparent), size.height - fade, size.height,
                            ),
                            blendMode = BlendMode.DstIn,
                        )
                    }
            } else {
                Modifier
            }
            list(listModifier.weight(1f).fillMaxWidth(), if (over) FLOATING_TABS_ROOM else 0.dp)
            if (floating && !over) NavRow(state, actions)
        }
        if (over) {
            Box(Modifier.align(Alignment.BottomCenter)) {
                NavRow(state, actions, under = behind, underOrigin = { origin })
            }
        }
    }
}

/**
 * What the tabs row sits on: a flat band with a line above it, or, with the
 * Liquid Glass theme on, a floating pane of glass. The same buttons either way.
 */
@Composable
private fun TabsGround(
    band: Color,
    under: GraphicsLayer?,
    underOrigin: () -> Offset,
    marks: Int,
    onPick: (Int) -> Unit,
    row: @Composable () -> Unit,
) {
    if (LocalLiquid.current.bend) {
        LiquidPane(under = under, underOrigin = underOrigin, marks = marks, onPick = onPick) { row() }
    } else {
        Column(Modifier.fillMaxWidth().background(band)) {
            Rule()
            row()
        }
    }
}

/** Mind, Inbox, Live, Reminders, Settings and Help - the part of the old bar
 *  that may hide (Settings arrived 2026-10-08; Reminders replaced Appearance
 *  on 2026-11-02, and the Appearance screen itself is now reached only from
 *  Settings - see its own NavItem below). */
@Composable
private fun NavRow(
    state: HomeState,
    actions: HomeActions,
    under: GraphicsLayer? = null,
    underOrigin: () -> Offset = { Offset.Zero },
) {
    val chrome = LocalChrome.current
    // UI-AUDIT-2026-09-18 choice A1: icons + words, status separated
    // from navigation by a rule, Brain gets a real button, "Look"
    // becomes "Appearance" - and since 2026-11-02 the row carries Reminders
    // instead, because Appearance is Settings-only. Every destination is
    // weighted the same, so the row balances regardless of phone width. Not
    // one of them is a hideable menu, which is why this row reads no
    // `menus.shows(...)` at all.
    // Which buttons, and in what order, since 2026-12-14: the owner's own
    // pick in Appearance -> Home -> "Buttons on the tabs row" (NavTabs). The default
    // is exactly the six below in this order, so the row is unchanged until
    // the owner changes it. Settings is always one of them (NavTabs.ALWAYS),
    // and fewer buttons share the same width, so each gets wider.
    val context = androidx.compose.ui.platform.LocalContext.current
    LaunchedEffect(Unit) { com.jarvis.client.data.NavTabsStore.load(context) }
    val tabs by com.jarvis.client.data.NavTabsStore.tabs.collectAsState()
    // The same six places, for a drop dragged across the glass.
    val open: (Int) -> Unit = { at ->
        when (tabs.getOrNull(at)) {
            com.jarvis.client.ui.NavTabs.BRAIN -> actions.onOpenBrain()
            com.jarvis.client.ui.NavTabs.JOBS -> actions.onOpenInbox()
            com.jarvis.client.ui.NavTabs.LIVE -> actions.onOpenLive()
            com.jarvis.client.ui.NavTabs.REMINDERS -> actions.onOpenReminders()
            com.jarvis.client.ui.NavTabs.SETTINGS -> actions.onOpenSettings()
            com.jarvis.client.ui.NavTabs.HELP -> actions.onOpenFaq()
        }
    }
    TabsGround(chrome.surface1, under, underOrigin, tabs.size, open) {
        Row(Modifier.fillMaxWidth()) {
            for (tab in tabs) {
                when (tab) {
                    com.jarvis.client.ui.NavTabs.BRAIN -> {
                        NavItem(
                            icon = { MindIcon(chrome.textMid) },
                            label = "Brain",
                            onClick = actions.onOpenBrain,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    com.jarvis.client.ui.NavTabs.JOBS -> {
                        NavItem(
                            icon = { InboxIcon(if (state.attention.pending > 0) chrome.warnInk else chrome.textMid) },
                            label = if (state.attention.pending > 0) "Jobs · ${state.attention.pending}" else "Jobs",
                            color = if (state.attention.pending > 0) chrome.warnInk else chrome.textMid,
                            onClick = actions.onOpenInbox,
                            modifier = Modifier.weight(1f),
                            dot = if (tab in state.tabDots) com.jarvis.client.ui.TabDots.spoken(tab) else "",
                        )
                    }
                    com.jarvis.client.ui.NavTabs.LIVE -> {
                        NavItem(
                            icon = { LiveIcon(chrome.textMid) },
                            label = "Live",
                            onClick = actions.onOpenLive,
                            modifier = Modifier.weight(1f),
                            dot = if (tab in state.tabDots) com.jarvis.client.ui.TabDots.spoken(tab) else "",
                        )
                    }
                    com.jarvis.client.ui.NavTabs.REMINDERS -> {
                        // Reminders, where Appearance's button was until 2026-11-02 (the
                        // owner asked for Appearance to be Settings-only and this button
                        // in its place). It opens the phone's OWN Reminders screen since
                        // the owner's second ask that day - "I want a custom reminders
                        // screen ... I also want another option within the reminders that
                        // includes a daily to-do list" - which has the reminders and the
                        // daily to-do list inside it (ui/screens/RemindersScreen.kt).
                        // Nothing here is a hideable menu, so the button is not gated
                        // on a menu switch; only the owner's own "Buttons on the
                        // tabs row" pick can take it off.
                        NavItem(
                            icon = { RemindersIcon(chrome.textMid) },
                            label = "My day",
                            onClick = actions.onOpenReminders,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    com.jarvis.client.ui.NavTabs.SETTINGS -> {
                        // Settings, in the same shape as its neighbours (2026-10-08): one
                        // tap from Home instead of three and a scroll. Always shown -
                        // Settings is never hideable, and its own row is where the owner
                        // reaches everything the phone can change, Appearance included.
                        NavItem(
                            icon = { SettingsIcon(chrome.textMid) },
                            label = "Settings",
                            onClick = actions.onOpenSettings,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    com.jarvis.client.ui.NavTabs.HELP -> {
                        NavItem(
                            icon = { HelpIcon(chrome.textMid) },
                            label = "Help",
                            onClick = actions.onOpenFaq,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    // An id this app does not draw is never saved (NavTabs.clean),
                    // so there is nothing else to draw.
                    else -> Unit
                }
            }
        }
    }
}

/**
 * The card waiting that a tap on "Waiting for your yes" should show (the top
 * one), or null: then the tap goes where [hudCardPlace] says.
 */
internal fun hudCardFocus(id: String, waiting: List<String>): String? =
    if (id == HudLayout.APPROVALS) waiting.firstOrNull() else null

/**
 * Where one of the phone's Home cards opens (2026-11-02).
 *
 * The layout names a card; the card is a real `MenuCatalog` id for an ordinary
 * one, so the place it opens is the place that menu already lives in - the same
 * answer `MenuPlaces` gives the finder and the "open <a place>" by voice. A card
 * that the catalogue no longer describes, or that is not this app's, answers
 * null and is then drawn but opens nothing: the layout is never trusted to name
 * a destination by itself.
 *
 * The three safety surfaces are fixed ids, not menus: Live and the approvals
 * queue are screens of their own, and the emergency stop is an ACTION rather
 * than a place - the caller draws it as the button it already is
 * (`HomeActions.onStopEverything`) instead of a door.
 */
internal fun hudCardPlace(id: String): Pair<Screen, String?>? {
    when (id) {
        HudLayout.LIVE -> return Screen.LIVE to null
        HudLayout.APPROVALS -> return Screen.APPROVALS to null
        // The stop is not a door. See the doc above.
        HudLayout.EMERGENCY_STOP -> return null
        // The entry rows the catalogue carries, and their destinations.
        // `FindAnything`'s own table says the same, and neither reads the other:
        // a card id is a menu id, and a menu id's destination is the catalogue's
        // business.
        //
        // `entry.appearance` is answered here because the id still exists and
        // the phone still has the screen (#1077 kept it, Settings-owned), but no
        // layout can reach this line: 2026-11-02 took the Appearance CARD out of
        // [HudLayout.CARDS] and out of every preset, so `normalize` drops it from
        // any document that names it - a layout cannot put Appearance back on
        // Home (`HudLayoutTest`). The destination stays the catalogue's answer,
        // not evidence that a card exists.
        "entry.appearance" -> return Screen.APPEARANCE to null
        "entry.voice-check" -> return Screen.VOICE_CHECK to null
        "entry.settings" -> return Screen.SETTINGS to null
        "entry.help" -> return Screen.HELP to null
        "entry.history" -> return Screen.HISTORY to null
        "entry.checks" -> return Screen.CHECKS to null
    }
    val menu = com.jarvis.client.net.MenuLogic.menu(id) ?: return null
    if (!menu.phone) return null
    return when (menu.area) {
        // The row's own `item(key = ...)`, so a card lands on its section rather
        // than at the top of a long screen. Null when the menu has no row of its
        // own (it lives inside another one), which is still a real destination.
        "brain" -> Screen.BRAIN to com.jarvis.client.ui.MenuPlaces.BRAIN.entries
            .firstOrNull { it.value == id }?.key
        "settings", "safety" -> Screen.SETTINGS to com.jarvis.client.ui.MenuPlaces.SETTINGS.entries
            .firstOrNull { it.value == id }?.key
        else -> null
    }
}

/**
 * The row right above the chat box: the two safety controls, and the "Cards"
 * button that opens everything else on the owner's Home layout.
 *
 * THE OWNER'S CHOICE 1A (2026-11-30): the phone's Home is ONE BOX, like the
 * desktop's - the connection, "Waiting for your yes", Stop and the chat box.
 * The Home cards used to be a small box of their own that scrolled inside the
 * conversation; they are one tap behind "Cards" now ([HomeCardsDialog]), drawn
 * from the same saved layout and the same hide rules.
 *
 * The safety controls are never behind that button: [HudLayout.homeStrip] keeps
 * "Waiting for your yes" and the emergency stop here whatever section the owner
 * moved them to, and any other safety card he put in the top strip. They are
 * pinned - this row is outside the conversation list, so scrolling cannot take
 * Stop off the screen. The top strip's ordinary cards still open from the More
 * menu ([HomeMoreMain]).
 *
 * The three indicators are not cards, so no layout can move them.
 */
/**
 * "Loading the General preset" above the chat box, while the PC loads a focus
 * preset's model (the owner's field-test note of 2026-12-08: slow first
 * answers were mostly the model loading, and nothing said so). The words are
 * the PC's own, built by [PresetLoading.line] exactly as the desktop's command
 * bar builds them. Nothing is drawn when no preset is loading - it clears when
 * the PC says ready or failed - and the line only reads: no button, no card.
 */
@Composable
private fun PresetLoadingLine() {
    val item by com.jarvis.client.JarvisRuntime.presetLoading.collectAsState()
    val words = item?.let { PresetLoading.line(it) } ?: return
    val chrome = LocalChrome.current
    Text(
        words,
        style = MaterialTheme.typography.labelMedium,
        color = chrome.textMid,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 4.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
    )
}

/**
 * With "keep reading aloud" on, a reading outlives the answer it came from, so
 * its Stop sits above the chat box until it ends (the owner's ask, 2026-12-22).
 * With the setting off nothing is drawn: the answer's own control is enough.
 */
@Composable
private fun ReadingStopLine() {
    val reading by com.jarvis.client.JarvisRuntime.readingAloud.collectAsState()
    if (!reading) return
    val keep by com.jarvis.client.JarvisRuntime.settings.keepReading.collectAsState()
    if (!keep) return
    val chrome = LocalChrome.current
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            "Reading aloud",
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        Quiet(com.jarvis.client.voice.ReadAloud.STOP, color = chrome.textHi) {
            com.jarvis.client.JarvisRuntime.stopReadingAloud()
        }
    }
}

@Composable
private fun HomeBar(
    layout: HudLayout.Layout,
    menus: MenuView,
    onOpen: (String) -> Unit,
    onStop: () -> Unit,
    onOpenCards: () -> Unit,
    /** How many approval cards are waiting, for the approvals chip's words. */
    waiting: Int,
    /** False on Simple Home, which offers the cards from More instead. */
    showCards: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val safety = HudLayout.homeStrip(layout, menus)
    // No button at all when every card behind it is hidden or removed.
    val hasCards = showCards && HudLayout.homeCards(layout, menus).values.any { it.isNotEmpty() }
    if (safety.isEmpty() && !hasCards) return
    Row(
        modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        for (id in safety) {
            SafetyChip(
                id = id,
                waiting = waiting,
                onOpen = onOpen,
                onStop = onStop,
                modifier = Modifier.weight(1f),
            )
        }
        if (hasCards) Quiet(HomeBarWords.CARDS, onClick = onOpenCards)
    }
}

/**
 * Every Home card that is not in [HomeBar], in the owner's own sections and
 * order, opened by the "Cards" button.
 *
 * Each card in its section and in its order, and the body in one column below
 * [HudLayout.TWO_COLUMN_DP] dp and two at or above it - [HudLayout.columnsAt] is
 * the one answer to that, shared with the editor's own note. The layout only
 * decides WHERE and IN WHICH ORDER a card draws: what each card says and where
 * its tap goes is [hudCardPlace]'s.
 *
 * THE HIDE RULES STILL WIN. [HudLayout.homeCards] reads them through
 * [HudLayout.visible] with the same [MenuView] the rest of the screen reads, so
 * a menu hidden by voice or in Settings empties its card here too.
 */
@Composable
private fun HomeCardsDialog(
    layout: HudLayout.Layout,
    menus: MenuView,
    onOpen: (String) -> Unit,
    onStop: () -> Unit,
    onDismiss: () -> Unit,
) {
    val chrome = LocalChrome.current
    val cards = HudLayout.homeCards(layout, menus)
    val columns = HudLayout.columnsAt(LocalConfiguration.current.screenWidthDp)
    Dialog(onDismissRequest = onDismiss) {
        Column(
            Modifier
                .fillMaxWidth()
                .background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text(
                HomeBarWords.CARDS,
                style = MaterialTheme.typography.titleMedium,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                HomeBarWords.SUBTITLE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
            Gap(8)
            Rule()
            for (section in HudLayout.HOME_SECTIONS) {
                val ids = cards.getValue(section)
                if (ids.isEmpty()) continue
                Gap(8)
                // Only the body is a grid; the hero and the composer are columns
                // of full-width cards in the layout's sense, and a 2-column hero
                // would be a second, different layout.
                val perRow = if (section == HudLayout.BODY) columns else 1
                for (row in ids.chunked(perRow)) {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        for (id in row) {
                            HudCard(
                                id = id,
                                // Shut the list first, so Back from the card's
                                // place lands on Home and not on this list.
                                onOpen = { onDismiss(); onOpen(it) },
                                onStop = { onDismiss(); onStop() },
                                modifier = Modifier.weight(1f),
                            )
                        }
                        // Keeps a half-filled last row the same width as a full
                        // one, so a two-column body does not stretch its last card.
                        repeat(perRow - row.size) { Spacer(Modifier.weight(1f)) }
                    }
                    Gap(6)
                }
            }
            Gap(4)
            Quiet("Close", onClick = onDismiss)
        }
    }
}

/** The words the one-box Home added (the owner's choice 1A, 2026-11-30). */
internal object HomeBarWords {
    const val CARDS = "Cards"
    const val APPROVALS_IDLE = "Approvals"
    const val SUBTITLE =
        "Tap a card to open it. Choose and order them in Settings, Home screen."
}

/**
 * One safety card in [HomeBar], drawn COMPACT on Home (2026-11-10).
 *
 * It is the same card id, the same words, the same place and the same tap the
 * full card had: the approvals card opens the approvals queue and the emergency
 * stop runs the stop. It takes the 48dp touch minimum and may wrap its title
 * onto a second line, so "Waiting for your yes" is never cut off beside the
 * Cards button; the safety controls still cost the Home screen one thin row
 * instead of full cards - the room the owner asked for back. TalkBack still hears
 * the card's own about line, which the visible row no longer has space for.
 */
@Composable
private fun SafetyChip(
    id: String,
    waiting: Int,
    onOpen: (String) -> Unit,
    onStop: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val card = HudLayout.card(id) ?: return
    val isStop = id == HudLayout.EMERGENCY_STOP
    // With nothing waiting, the chip is a quiet door to the queue: it used to
    // say "Waiting for your yes" all the time (seen on a real phone).
    val idle = id == HudLayout.APPROVALS && waiting == 0
    val words = if (idle) HomeBarWords.APPROVALS_IDLE else card.title
    Box(
        modifier
            .heightIn(min = HANDLE_HEIGHT)
            .clip(LocalRadii.current.insetShape)
            .background(chrome.surface1)
            .pressable(onClick = { if (isStop) onStop() else onOpen(id) })
            .padding(horizontal = 10.dp)
            .semantics { contentDescription = "$words. ${card.about}" },
        contentAlignment = Alignment.CenterStart,
    ) {
        Text(
            words,
            style = MaterialTheme.typography.labelMedium,
            color = if (idle) chrome.textMid else chrome.warnInk,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/** One card in the Home cards list: its own words, and one tap. */
@Composable
private fun HudCard(
    id: String,
    onOpen: (String) -> Unit,
    onStop: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val card = HudLayout.card(id) ?: return
    val isStop = id == HudLayout.EMERGENCY_STOP
    Column(
        modifier
            .clip(LocalRadii.current.insetShape)
            .background(chrome.surface1)
            .pressable(onClick = { if (isStop) onStop() else onOpen(id) })
            .padding(horizontal = 10.dp, vertical = 8.dp)
            .semantics { contentDescription = "${card.title}. ${card.about}" },
    ) {
        Text(
            card.title,
            style = MaterialTheme.typography.labelLarge,
            color = if (HudLayout.isProtected(id)) chrome.warnInk else chrome.textHi,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            card.about,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/**
 * A newer build of this app, when there is one (net/UpdateCheck.kt). Under
 * the status line rather than in the conversation: it is about the app, not
 * about Atlas, and it must not push the approval cards down. Not inside
 * [NavRow] either, which the owner may set to "Hidden until swiped" - a line
 * about a newer build must not itself sit behind a gesture.
 */
/**
 * Atlas Live on Home (the review of 2026-09-28, C2): "Atlas Live · 24 min
 * left" with End Live and Open while it is on here; "Atlas Live is on your
 * PC" with Move it here while it runs there. Fixed words only. The talk
 * button meanwhile says Live is already listening (VoiceSession.begin).
 */
@Composable
private fun HomeLiveStrip(onOpen: () -> Unit) {
    val status by com.jarvis.client.JarvisRuntime.liveStatus.collectAsState()
    val pending by com.jarvis.client.JarvisRuntime.pending.collectAsState()
    val stale by com.jarvis.client.JarvisRuntime.stale.collectAsState()
    val rules = com.jarvis.client.voice.LiveRules
    val on = rules.onHere(status)
    val cardHolds = remember(pending, status) { com.jarvis.client.JarvisRuntime.liveCardHolds() }
    val sign = rules.sign(status, stale = stale, cardShown = cardHolds, endedAgo = Int.MAX_VALUE)
    // On here, or on the PC; never an old end.
    if (!sign.show || (!on && !sign.move)) return
    val chrome = LocalChrome.current
    Row(
        Modifier.fillMaxWidth().background(chrome.surface1).padding(start = 16.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f).padding(vertical = 6.dp)) {
            Text(sign.title, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
            if (sign.detail.isNotEmpty()) {
                Text(sign.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
        }
        if (on) Quiet(rules.END_LIVE, onClick = { com.jarvis.client.JarvisRuntime.liveEndNow("owner") })
        Quiet(if (sign.move) "Move it here" else "Open", onClick = onOpen)
    }
}

/**
 * Watching a website job (2026-12-20, net/BrowserLive.kt). While Atlas works on
 * a website, one line says where and which step; Watch shows a picture of that
 * browser tab, asked for only while it is open and held for this screen only.
 * The PC's own words; nothing here acts on the job.
 */
@Composable
private fun HomeWebJobStrip() {
    var status by remember { mutableStateOf<com.jarvis.client.net.BrowserLive.Status?>(null) }
    var watching by remember { mutableStateOf(false) }
    LaunchedEffect(watching) {
        while (true) {
            val now = com.jarvis.client.JarvisRuntime.readBrowserLive(watching)
            status = now
            if (watching && now?.running != true) {
                watching = false
                break
            }
            delay(com.jarvis.client.net.BrowserLive.pollMs(watching))
        }
    }
    val s = status ?: return
    if (!s.running) return
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().background(chrome.surface1).padding(start = 16.dp, end = 8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                s.words,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                modifier = Modifier.weight(1f).padding(vertical = 6.dp),
            )
            Quiet(
                if (watching) com.jarvis.client.net.BrowserLive.HIDE else com.jarvis.client.net.BrowserLive.WATCH,
                onClick = { watching = !watching },
            )
        }
        if (watching) {
            val picture = remember(s.jpeg) {
                s.jpeg?.let { data ->
                    runCatching {
                        val bytes = android.util.Base64.decode(data, android.util.Base64.DEFAULT)
                        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
                    }.getOrNull()
                }
            }
            if (picture != null) {
                androidx.compose.foundation.Image(
                    bitmap = picture,
                    contentDescription = com.jarvis.client.net.BrowserLive.PICTURE_LABEL,
                    modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
                )
            } else if (s.pictureWords.isNotEmpty()) {
                Text(
                    s.pictureWords,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.padding(bottom = 6.dp),
                )
            }
        }
    }
}

@Composable
private fun ApprovalsOffPlate() {
    val chrome = LocalChrome.current
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Kicker("Approvals are off", color = chrome.warnInk)
        Gap(6)
        Text(
            "The desktop is running without its permission gate, so nothing " +
                "will ever arrive here to approve.",
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
    }
}

/**
 * Home's status line (see [HomeStatus]). One thing to say is drawn as it always
 * was; with more, the most important shows and "N more" opens the rest. Capped
 * in height and scrollable, so it cannot push the approval cards off screen.
 */
@Composable
private fun HomeStatusBlock(
    state: HomeState,
    actions: HomeActions,
    chatOnly: Boolean,
    // With the keyboard open the room is small, and the Column gives these
    // notices theirs BEFORE the message box gets any. At 260dp a banner left
    // the box and Send with nothing (field test, offline phone, 2026-12-29),
    // so they get a short scrolling strip until the keyboard closes.
    keyboardUp: Boolean,
) {
    val kinds = HomeStatus.order(
        notice = state.notice != null || state.versionNotice != null,
        lockdown = state.lockdown,
        trusted = state.trusted != null,
        approvalsOff = state.approvalsOff,
        keepAlive = state.keepAliveOffer != null,
        update = state.updateLine != null,
        chatOnly = chatOnly,
    )
    var open by rememberSaveable { mutableStateOf(false) }
    if (kinds.isEmpty()) return
    val tallest = if (keyboardUp) 56.dp else 260.dp
    val scroll = rememberScrollState()
    val under = LocalChrome.current.surface0
    // A line cut in half at the bottom edge reads as hidden behind what is under
    // it (field test, 2026-12-31). The fade says it scrolls.
    Column(
        Modifier
            .fillMaxWidth()
            .heightIn(max = tallest)
            .drawWithContent {
                drawContent()
                if (scroll.canScrollForward) {
                    val fade = 24.dp.toPx()
                    drawRect(
                        Brush.verticalGradient(
                            listOf(Color.Transparent, under),
                            startY = size.height - fade,
                            endY = size.height,
                        ),
                        topLeft = Offset(0f, size.height - fade),
                    )
                }
            }
            .verticalScroll(scroll),
    ) {
        for (kind in if (open) kinds else kinds.take(1)) {
            val inset = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp)
            when (kind) {
                HomeStatus.Kind.NOTICE -> Column(inset) { HomeNotice(state, actions) }
                HomeStatus.Kind.LOCKDOWN -> Column(inset) { LockdownPlate() }
                HomeStatus.Kind.TRUSTED -> state.trusted?.let {
                    Column(inset) { TrustedPlate(it) }
                }
                HomeStatus.Kind.APPROVALS_OFF -> Column(inset) { ApprovalsOffPlate() }
                HomeStatus.Kind.KEEP_ALIVE -> state.keepAliveOffer?.let {
                    KeepAliveOffer(it, actions.onKeepLinkAlive, actions.onDismissKeepAlive)
                }
                HomeStatus.Kind.UPDATE -> state.updateLine?.let { UpdateLine(it, actions.onOpenUpdate) }
            }
        }
        if (kinds.size > 1) {
            Quiet(HomeStatus.more(kinds.size, open), onClick = { open = !open })
        }
    }
}

/** The update offer. */
@Composable
private fun UpdateLine(line: String, onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    Row(
        Modifier.fillMaxWidth().background(chrome.surface1).padding(start = 16.dp, end = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            line,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        Quiet("Update", onClick = onOpen)
    }
}

/**
 * The one-time "Background restart" offer, after the first pairing (phone
 * walk-through C9, 2026-09-27). The same words and button as the Checks
 * card ([PlatformReadiness]), where it can still be found later. Where
 * [UpdateLine] sits, for the same reason: it is about this phone, and it
 * must not push the approval cards down.
 */
@Composable
private fun KeepAliveOffer(line: String, onKeep: () -> Unit, onNotNow: () -> Unit) {
    val chrome = LocalChrome.current
    Column(
        Modifier.fillMaxWidth().background(chrome.surface1).padding(start = 16.dp, end = 8.dp, top = 6.dp),
    ) {
        Text(
            PlatformReadiness.BACKGROUND_RESTART,
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textHi,
        )
        Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet(PlatformReadiness.KEEP_LINK_ALIVE, onClick = onKeep)
            Quiet("Not now", color = chrome.textMid, onClick = onNotNow)
        }
    }
}

/**
 * The handle between the face and the conversation.
 *
 * Drag to resize. Tap to make the face small, and tap again to give it its
 * room back - neither is saved. Double-tap to go back to the default split.
 * TalkBack gets the same as a button plus "Bigger face", "Smaller face" and
 * "Reset face size" actions, because a drag is the one gesture a screen
 * reader cannot perform; before this the handle had no semantics at all.
 */
@Composable
private fun ResizeHandle(
    stateWords: String,
    tapLabel: String,
    dragState: DraggableState,
    onDragStart: () -> Unit,
    onDragEnd: () -> Unit,
    onTap: () -> Unit,
    onReset: () -> Unit,
    onNudge: (Float) -> Unit,
    modifier: Modifier = Modifier,
) {
    // The tap detector below is started once and outlives recompositions,
    // so it calls whatever the latest handlers are rather than the first.
    val latestTap by rememberUpdatedState(onTap)
    val latestReset by rememberUpdatedState(onReset)
    Box(
        modifier
            .height(HANDLE_HEIGHT)
            .draggable(
                state = dragState,
                orientation = Orientation.Vertical,
                onDragStarted = { onDragStart() },
                onDragStopped = { onDragEnd() },
            )
            // After draggable in the chain, so it sees each event first; a
            // drag past touch slop consumes the move and cancels the tap.
            .pointerInput(Unit) {
                detectTapGestures(
                    onDoubleTap = { latestReset() },
                    onTap = { latestTap() },
                )
            }
            .semantics {
                role = Role.Button
                contentDescription = "Face size"
                stateDescription = stateWords
                onClick(label = tapLabel) {
                    onTap()
                    true
                }
                customActions = listOf(
                    CustomAccessibilityAction("Bigger face") {
                        onNudge(FACE_STEP)
                        true
                    },
                    CustomAccessibilityAction("Smaller face") {
                        onNudge(-FACE_STEP)
                        true
                    },
                    CustomAccessibilityAction("Reset face size") {
                        onReset()
                        true
                    },
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        HandlePill()
    }
}

/**
 * The small pill a drag handle shows, so "there is more here, drag me"
 * looks the same wherever it appears.
 *
 * chrome.hairlineFocus at full strength. It was textLo at 25-55% alpha,
 * measured at 1.3-2.3:1 against the background - below the 3:1 this
 * codebase's own rule (Chrome.hairlineFocus) sets for anything that is the
 * only visible sign a control is there.
 */
@Composable
private fun HandlePill() {
    Box(
        Modifier
            .width(36.dp)
            .height(4.dp)
            .clip(RoundedCornerShape(2.dp))
            .background(LocalChrome.current.hairlineFocus),
    )
}

/**
 * Hears a tap on the face without taking it from the face.
 *
 * FaceView answers its own touches - a press ring (detectTapGestures) and a
 * drag (detectDragGestures) - and detectTapGestures consumes the down.
 * Compose delivers the Main pass child first, and a clickable only starts on
 * a down nobody has consumed, so a clickable on or around the face never
 * sees a press that lands on the face: under the old pane-wide `pressable`,
 * only the empty well AROUND the face opened Mind, never the face itself.
 * (Checked against androidx's current TapGestureDetector.kt and Clickable.kt,
 * not against the exact version pinned in this build.)
 *
 * So this listens in the Initial pass, which runs parent first, and consumes
 * nothing: the face still draws its press ring, and a drag on the face -
 * which consumes the moves - cancels the tap here.
 *
 * [character]: the face is an animal or the robot AND is in a state where a
 * long press pets it (awake and connected; see the caller) - a long press
 * there is petting, so it does not open the Brain
 * (AnimalNow.pressOpensBrain says when a press still opens it).
 *
 * [trick]: whether one tap is a trick just now (ExtrasNow.tapIsTrick: an idle
 * animal, with "Tricks when tapped" on). Then a second tap straight after it
 * opens the Brain. TalkBack's own action always opens it at once.
 */
private fun Modifier.tapThrough(label: String, character: Boolean, trick: () -> Boolean = { false }, onTap: () -> Unit): Modifier = this
    // Merged so TalkBack reads the face's own live description ("Atlas is
    // idle") on the same node that offers the action.
    .semantics(mergeDescendants = true) {
        role = Role.Button
        onClick(label = label) {
            onTap()
            true
        }
    }
    .pointerInput(onTap, character) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            val up = waitForUpOrCancellation(PointerEventPass.Initial)
            // A long press on an animal is petting it (the owner's decision
            // of 2026-09-28: "a long press on the phone that does not open
            // Brain"), so there only a short tap opens it - held for less
            // than the petting hold, the same threshold FaceView pets at.
            // With Petting off, or on any other face, every tap opens it, as
            // before. The switch is read as the finger lifts.
            if (up == null || !AnimalNow.pressOpensBrain(up.uptimeMillis - down.uptimeMillis, character)) return@awaitEachGesture
            if (trick()) {
                // FaceView plays the trick; only a second tap opens the Brain.
                val again = withTimeoutOrNull(viewConfiguration.doubleTapTimeoutMillis) {
                    awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                } ?: return@awaitEachGesture
                val lift = waitForUpOrCancellation(PointerEventPass.Initial) ?: return@awaitEachGesture
                if (!AnimalNow.pressOpensBrain(lift.uptimeMillis - again.uptimeMillis, character)) return@awaitEachGesture
            }
            onTap()
        }
    }

/**
 * The face, in its own pane above the conversation.
 *
 * Tapping the face opens Mind: it is the only thing on screen that is
 * obviously *Atlas*, so it is the right door to what Atlas is doing. Only
 * the face itself, and the caption under it - the pane around it is not a
 * button. It used to be: `pressable` on the whole pane made three quarters
 * of the screen one button that visibly shrank under a resting thumb, and a
 * stray tap there while picking the phone up left Home. The owner can also
 * turn the tap off entirely (HomeState.tapFaceOpensMind).
 *
 * Sized entirely by the caller's [modifier] rather than an aspect ratio - the
 * pane is a fraction of the screen the owner can drag, and an aspect ratio
 * here would fight that instead of filling whatever height the fraction
 * hands it.
 */
@Composable
private fun FaceBlock(
    state: HomeState,
    actions: HomeActions,
    micLevel: State<Float>,
    speechLevel: State<Float?>,
    speechMouth: (FloatArray) -> Boolean,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    // Inside the well the ground is always near-black (Chrome.wellIsLegal),
    // so on Daylight the light theme's dark ink would be unreadable here. A
    // dark theme's ink is what was measured against a ground like this one.
    val wellChrome = if (chrome.dark) chrome else Themes.REACTOR
    val opensMind = state.tapFaceOpensMind
    Box(
        modifier
            .padding(horizontal = 12.dp, vertical = 6.dp)
            .clip(LocalRadii.current.shellShape)
            // The whole pane is the well, not just the square the face draws
            // in. Painting only that square left a hard-edged black box on
            // Daylight and empty chrome around it everywhere else.
            .background(chrome.well),
        contentAlignment = Alignment.Center,
    ) {
        CompositionLocalProvider(LocalChrome provides wellChrome) {
            Column(
                Modifier.fillMaxSize(),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                // The chosen size, and the pane's measure block above grows the
                // pane to hold it (the owner, 2026-10-13), so this is the size
                // the face is really drawn at rather than a maximum the
                // leftover height quietly undercut. weight(fill = false) is
                // still the last word on a screen too short for both panes: the
                // conversation keeps MIN_LIST_HEIGHT, and the face takes what is
                // left. FaceView draws from its smaller side, so a short box
                // stays round.
                //
                // The two `fill` sizes take ALL of that room instead (weight
                // with fill), so they grow with the pane rather than stopping at
                // 260dp. Still round for the same reason.
                Box(
                    Modifier
                        .then(
                            if (state.faceSize.fill) {
                                Modifier.weight(1f).fillMaxWidth()
                            } else {
                                Modifier
                                    .weight(1f, fill = false)
                                    .size(state.faceSize.sizeDp.dp)
                            },
                        )
                        // A pane folded small (a card waiting) left the face a
                        // smudge a few dp high: draw nothing there instead.
                        .layout { measurable, constraints ->
                            if (constraints.maxHeight < com.jarvis.client.net.ScreenFit.FACE_MIN_DP.dp.roundToPx()) {
                                layout(0, 0) {}
                            } else {
                                val placed = measurable.measure(constraints)
                                layout(placed.width, placed.height) { placed.place(0, 0) }
                            }
                        }
                        .then(
                            if (opensMind) {
                                Modifier.tapThrough(
                                    label = "Open the Brain",
                                    // A long press pets only where the pose lets it:
                                    // awake and connected. During an approval, an error,
                                    // standby or offline the animal ignores petting, so
                                    // the press must still open the Brain.
                                    character = state.face is CritterFace &&
                                        !state.faceOffline &&
                                        com.jarvis.client.face.CritterPose.awake(state.faceState),
                                    trick = { com.jarvis.client.face.ExtrasNow.tapIsTrick(state.face is CritterFace, state.faceState) },
                                    onTap = actions.onOpenBrain,
                                )
                            } else {
                                Modifier
                            },
                        ),
                    contentAlignment = Alignment.Center,
                ) {
                    FaceView(
                        state = state.faceState,
                        offline = state.faceOffline,
                        focusQuiet = state.faceFocusQuiet,
                        face = state.face,
                        bindings = state.bindings,
                        notches = state.attention.pending,
                        // It may go for a walk (FaceLifeLayer); its place is empty then.
                        modifier = Modifier.fillMaxSize().faceHome(),
                        // Both levels were being measured and thrown away. The recorder
                        // computes an RMS per audio buffer and the speaker one per chunk,
                        // precisely so the reactor breathes with the real voice rather than
                        // with a generator — and neither reached the face, because these
                        // two parameters defaulted to `{ null }` and no caller passed them.
                        // So the reactor has been running the synthetic envelope through
                        // every word either end has ever said.
                        //
                        // Lambdas rather than values: they are read from the frame loop, in
                        // a coroutine, where a snapshot read subscribes nothing. Fifty
                        // levels a second reach the face and recompose nothing at all.
                        micLevel = { micLevel.value },
                        speechLevel = { speechLevel.value },
                        // The voice as HEARD, each frame: its level replaces
                        // the one above while it plays, and the animals' mouths
                        // follow it. Nothing playing - a typed answer - and
                        // their mouths stay shut.
                        speechMouth = speechMouth,
                        // The theme's own well, not a hardcoded near-black - see
                        // Chrome.well. A theme whose ground is not that same
                        // near-black (Graphite, Ember Dusk) used to sit the reactor
                        // in a visibly mismatched box; this is the token the theme
                        // system already carries for exactly this, just never read
                        // before now.
                        background = chrome.well,
                        // The owner's Glow setting under the theme's own glow
                        // budget. Both are 1 or less, and FaceView clamps to 0..1
                        // again, so this can only ever dim the face.
                        glow = chrome.postScale * state.glow,
                        // Slower, never faster. MainActivity works it out from
                        // the Motion setting and the phone's own animation scale.
                        calmMotion = state.calmMotion,
                        // A crisis answer: calm and plain (section 38.1).
                        serious = state.faceSerious,
                        stillMotion = state.stillAnimal,
                    )
                    TickRing(
                        minor = wellChrome.hairline,
                        major = wellChrome.hairlineStrong,
                        modifier = Modifier.matchParentSize(),
                    )
                }
                Gap(6)
                // The lane, which the phone parsed and threw away. "This left your
                // machine" is the single most consequential fact the UI carries and
                // it had no representation here at all.
                //
                // Since 2026-10-27 the pill is also the owner's one door to the
                // model list (ask of 2026-10-27: the model name should be the
                // button that opens the current-models menu). It reuses the
                // Brain's existing "models" place through [HomeActions.onOpenModelChoices],
                // which the plain-word model errors already use - no new route,
                // no second action, and the plate's switch/install cards are
                // untouched.
                LaneChip(state.status, onOpenModels = actions.onOpenModelChoices)
                // "Open the Brain →" used to sit here. The owner asked on
                // 2026-10-25 for it to go: the navigation row's Brain button
                // and the face tap (when the owner allows it) are the same
                // door, and the caption was a second, redundant way in.
                Gap(2)
                // The three doors live in [ModelDoorsRow] because the same row is
                // drawn in TWO places on Home: here, under the lane pill, and in
                // HomeScreen's `faceSize.hidden` branch above, so the doors outlive
                // the face. It is deliberately not gated on a caption any more: a
                // face made small (the keyboard shrinking it) used to take the row
                // away, and that took the Model door the owner asked for on
                // 2026-10-27 with it.
                ModelDoorsRow(actions, color = wellChrome.textLo)
                Gap(2)
            }
        }
    }
}

/**
 * The three doors to the Brain's plates: the Galaxy ("people-and-things"), the
 * focus presets ("hardware") and the model list ("models"). One Row, one set of
 * words, drawn in TWO places on Home:
 *
 *  - inside [FaceBlock], under the lane pill, whenever the face is drawn;
 *  - in [HomeScreen]'s `faceSize.hidden` branch, directly above the
 *    conversation, so the doors outlive the face.
 *
 * They used to live inside the face's caption strip, which was drawn only while
 * the face kept its caption (a face made small by the keyboard lost it), so a
 * small face and a Face size of Hidden both took the row away - and with them the
 * door the owner asked for on 2026-10-27 ("the model name should be the button
 * that opens the current-models menu"). This phone's PC sends no lane/model in
 * GET /api/status, so the lane pill cannot be that button here; this door is
 * what makes the ask true, so it may not depend on the face.
 *
 * The Galaxy door is drawn whether or not "tap the face opens the Brain" is on
 * (the owner may turn that off without meaning to shut this door, and a door
 * that disappears when a setting changes is the confusing part). It opens the
 * Brain's own "people-and-things" plate, so the "Hide memory lists and chat
 * history" guard inside that plate decides whether names are shown: tapping
 * while the lists are hidden opens the plate and the plate prompts ("Hidden.
 * Tap Show and confirm it is you.") - this button adds no way around it.
 *
 * Every door calls one existing action and only navigates - no route, no write,
 * no card. Choosing a preset, switching a model or installing one still raises
 * the plate's existing approval card.
 *
 * [color] is the face well's dark ink when the row is drawn inside the well, and
 * the normal chrome ink when it is drawn outside it (the face-hidden branch).
 */
@Composable
private fun ModelDoorsRow(
    actions: HomeActions,
    color: Color,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            "The Galaxy →",
            style = MaterialTheme.typography.labelSmall,
            color = color,
            modifier = Modifier
                .clip(LocalRadii.current.insetShape)
                .pressable(onClick = actions.onOpenGalaxy)
                .padding(horizontal = 10.dp, vertical = 4.dp),
        )
        // Atlas Presets, one tap from Home (the owner's ask of 2026-10-26:
        // "also i want a presets button easily accessibler on the phone app").
        // It calls the SAME action MainActivity wires to Brain + hardware, so it
        // opens the one Brain Hardware plate where FocusPresetsSection is
        // drawn - the destination OpenPlace names for "open focus presets".
        // Navigation only: it reads nothing and adds no route. Since 2026-10-30
        // this is the ONLY way in: the More menu's "Atlas Presets" row was the
        // second way to the same plate and left the shortened menu.
        Text(
            "Presets →",
            style = MaterialTheme.typography.labelSmall,
            color = color,
            modifier = Modifier
                .clip(LocalRadii.current.insetShape)
                .pressable(onClick = actions.onOpenPresets)
                // Read aloud as what it opens, not as an arrow.
                .semantics { contentDescription = "Atlas presets" }
                .padding(horizontal = 10.dp, vertical = 4.dp),
        )
        // The model list, one tap from Home - the owner's ask of 2026-10-27. It
        // calls the same action the plain-word model errors use, and only
        // navigates: switching or installing still raises the plate's existing
        // approval card.
        Text(
            "Model →",
            style = MaterialTheme.typography.labelSmall,
            color = color,
            modifier = Modifier
                .clip(LocalRadii.current.insetShape)
                .pressable(onClick = actions.onOpenModelChoices)
                // Read aloud as what it opens, not as an arrow.
                .semantics { contentDescription = "Atlas model" }
                .padding(horizontal = 10.dp, vertical = 4.dp),
        )
    }
}

/**
 * A still ring of tick marks around the face - the bezel of the gauge the
 * face is set into.
 *
 * Still, and cheap on purpose: the face is the one thing on Home that moves.
 * The geometry is worked out once per size in drawWithCache, and the marks
 * sit in their own graphics layer, so the face redrawing underneath at up to
 * 120fps re-composites this layer without re-recording it. Drawn above the
 * face, near the edge of its box, well outside the face's own body (which
 * FaceView keeps within half the box's radius) - only the outer glow reaches
 * this far. Hairline colours, which are decorative by definition, and no
 * pointer input, so every touch goes straight through to the face.
 */
@Composable
private fun TickRing(minor: Color, major: Color, modifier: Modifier = Modifier) {
    Spacer(
        modifier
            .graphicsLayer {}
            .drawWithCache {
                val cx = size.width / 2f
                val cy = size.height / 2f
                val outer = size.minDimension / 2f * 0.96f
                val stroke = 1.dp.toPx()
                val longMark = 7.dp.toPx()
                val shortMark = 3.dp.toPx()
                val marks = List(TICKS) { i ->
                    val angle = i.toFloat() / TICKS * 2f * PI.toFloat()
                    val dx = sin(angle)
                    val dy = -cos(angle)
                    val inner = outer - if (i % 5 == 0) longMark else shortMark
                    Triple(
                        Offset(cx + dx * inner, cy + dy * inner),
                        Offset(cx + dx * outer, cy + dy * outer),
                        i % 5 == 0,
                    )
                }
                onDrawBehind {
                    for ((start, end, isMajor) in marks) {
                        drawLine(
                            color = if (isMajor) major else minor,
                            start = start,
                            end = end,
                            strokeWidth = stroke,
                        )
                    }
                }
            },
    )
}

/**
 * The lane the answer came from, under the face: "Local · <model>", "Cloud ·
 * <model>", "Offline", or the bare model name. Since 2026-10-27 the pill is
 * also the owner's one door to the model list - tapping it opens the Brain's
 * Model plate through [HomeActions.onOpenModelChoices] (the action the
 * plain-word model errors already use). Navigation only: no route, no write,
 * no card; the plate's own switch/install actions keep their cards.
 */
@Composable
private fun LaneChip(status: StatusInfo?, onOpenModels: () -> Unit) {
    val chrome = LocalChrome.current
    val lane = status?.lane?.lowercase()
    val model = status?.model
    val words = when (lane) {
        // violet-4 is the desktop's `--cloud`, and it means the same thing on
        // both: this is leaving the local lane.
        "cloud" -> "Cloud" + (model?.let { " · $it" } ?: "")
        "offline" -> "Offline"
        "local" -> "Local" + (model?.let { " · $it" } ?: "")
        // No lane and no model: nothing worth opening, so nothing is drawn.
        else -> model ?: return
    }
    val ink = when (lane) {
        "cloud" -> chrome.cloudInk
        "offline" -> chrome.badInk
        "local" -> chrome.okInk
        else -> chrome.textMid
    }
    // The pressable's 48dp minimum is invisible growth around the CHILD (see
    // `pressable`'s own doc), so the pill sits in a Box: pressing it paints the
    // normal pill, not a 48dp-tall one with the label at the top.
    Box(
        modifier = Modifier
            .pressable(onClick = onOpenModels)
            .semantics(mergeDescendants = true) { contentDescription = "Model: $words" },
        contentAlignment = Alignment.Center,
    ) {
        Pill(words, color = ink)
    }
}

/**
 * Pause, resume, stop, or add a note to whatever Atlas is running -
 * AUTONOMY-PROPOSALS.md §3d, served by the desktop's
 * `backend/task-control.patch`. A desktop without that patch answers 404 and
 * every button here says so rather than pretending to work - see
 * [com.jarvis.client.JarvisRuntime.pauseTask]'s own doc comment.
 *
 * `paused` answers only to the server's own reported [Activity], never to
 * whether a click's own suspend call resolved - clicking Pause does not
 * flip this composable's own idea of the state, because a click only
 * proves a request was sent. Exactly the honesty rule the desktop's own
 * widget (`jarvis-desktop/src/widget.js`) already learned building the
 * matching feature, and its own comment documents having gotten wrong on
 * the first pass.
 */
/**
 * "Stop everything" - one button, the same route and the same words as the
 * desktop's hotkey (`POST /api/stop_all`, `backend/jarvis_stop_all.py`).
 * What it stopped is reported in the shared notice, in the PC's own words
 * ([com.jarvis.client.net.StopEverything]); this plate never claims it.
 *
 * The sentence that used to sit beside the button ("Stops Atlas talking and
 * anything it is doing on the PC or this phone. Asks nothing first; approves
 * nothing.") was removed on the owner's request of 2026-11-02 - "having the
 * stop button is enough" - so the card now holds only the button.
 */
@Composable
private fun StopEverythingPlate(actions: HomeActions) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    Plate {
        Quiet(
            com.jarvis.client.net.StopEverything.LABEL,
            color = chrome.badInk,
            enabled = !busy,
            onClick = {
                if (!busy) {
                    busy = true
                    scope.launch {
                        actions.onStopEverything()
                        busy = false
                    }
                }
            },
        )
    }
}

/**
 * Trusted mode (2026-12-23): the PC's own words. No button to open it - that
 * is on the PC only, with Windows Hello. "trusted mode off" in chat ends it.
 */
@Composable
private fun TrustedPlate(trusted: com.jarvis.client.net.AsksFirst.Trusted) {
    val chrome = LocalChrome.current
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Kicker("TRUSTED MODE", color = chrome.warnInk)
        Gap(6)
        Text(
            trusted.text,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
        if (!trusted.open) {
            androidx.compose.material3.TextButton(
                onClick = { com.jarvis.client.JarvisRuntime.dismissTrusted() },
            ) { Text("OK") }
        }
    }
}

/**
 * "Lockdown is on" (2026-09-28): the one line Home shows while every way out
 * of the PC asks first. No button: turning it off is on the PC only, with an
 * approval card and Windows Hello ([com.jarvis.client.net.AsksFirst]).
 */
@Composable
private fun LockdownPlate() {
    val chrome = LocalChrome.current
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Kicker(com.jarvis.client.net.AsksFirst.LOCKDOWN_BAR_LABEL, color = chrome.warnInk)
        Gap(6)
        Text(
            com.jarvis.client.net.AsksFirst.LOCKDOWN_HOME_LINE,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
    }
}

/**
 * "Atlas is watching" - the PC's Watch with me, shown on this phone too
 * (the owner's decision of 2026-09-28: a visible sign the whole time). The
 * words come from [com.jarvis.client.net.ScreenRules.sign], the same table
 * the PC's own sign is held to. Stop ends the PC's watching; it is offered
 * whatever the link says (stopping only ever makes Atlas look at less) and
 * raises no card. Starting is the PC's alone: a request to start from a
 * phone is refused by the PC itself.
 */
@Composable
private fun PcWatchingPlate(
    sign: com.jarvis.client.net.ScreenRules.Sign,
    onStop: suspend () -> String?,
    pcScreen: Boolean = false,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    // A plain line when Stop could not reach the PC. The sign itself is never
    // marked off here: it only follows what the PC says when it is re-read.
    var said by remember { mutableStateOf<String?>(null) }
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        // The plate's own, larger title (the shared words stay in ScreenRules).
        Text(sign.title, style = MaterialTheme.typography.titleSmall, color = chrome.warnInk)
        if (pcScreen) {
            Gap(2)
            Text(
                com.jarvis.client.net.ScreenPlateText.PC_SCREEN,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
        }
        if (sign.detail.isNotEmpty()) {
            Gap(6)
            Text(
                // Only the PC can extend a watch, so an "Ending soon" line says so.
                if (pcScreen) com.jarvis.client.net.ScreenPlateText.withExtendHint(sign.detail) else sign.detail,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
                modifier = Modifier.liveStatus(),
            )
        }
        said?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.badInk, modifier = Modifier.liveStatus())
        }
        if (sign.on && sign.stop.isNotEmpty()) {
            Quiet(
                sign.stop,
                color = chrome.badInk,
                enabled = !busy,
                onClick = {
                    if (!busy) {
                        busy = true
                        said = null
                        scope.launch {
                            try {
                                said = onStop()
                            } finally {
                                busy = false
                            }
                        }
                    }
                },
            )
        }
    }
}

/**
 * "Playing on your PC" (2026-09-28; [com.jarvis.client.net.PcMedia]): what is
 * playing, in the PC's own sentence, and the transport for it, ONE action per
 * tap. Greyed while the link is stale (rule 4); the runtime refuses then too.
 * No card.
 *
 * IT IS DRAWN ONLY WHILE A TRACK IS LOADED (the owner, 2026-10-13: "playing on
 * pc shouldnt show up unless there is something actively playing on the pc",
 * then, asked which he wanted, "Also show it while paused"). It used to be
 * drawn always: with the PC's "Nothing seems to be playing right now." as its
 * body when the PC had nothing, and with its own hint sentence before the first
 * read even landed - so the plate was on screen whenever Home was. All of that
 * is gone: [com.jarvis.client.net.PcMedia.state] decides, and an idle, empty,
 * failed or unrecognised answer hides it rather than showing a control that may
 * not mean anything.
 *
 * THE TRANSPORT REFLECTS WHICH IT IS: a paused track offers Play and not Pause,
 * a playing one the other way round
 * ([com.jarvis.client.net.PcMedia.transport]).
 *
 * The read repeats while Home is on screen ([com.jarvis.client.net.PcMedia.POLL_MS])
 * because a hidden plate that never asked again could never appear when the
 * owner starts a track.
 */
@Composable
private fun PcMediaPlate(canAct: Boolean, actions: HomeActions) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    // The PC's DESCRIPTIVE sentence ("Playing: “X” by Y."), and the state the
    // transport is built from. Kept apart on purpose: the PC's answer to a
    // BUTTON is a short acknowledgement ("Paused.", "Skipped to the next.")
    // that names no track and carries no state, so a state read out of that
    // would be a guess.
    var said by remember { mutableStateOf<String?>(null) }
    var state by remember { mutableStateOf(com.jarvis.client.net.PcMedia.State.NONE) }
    var busy by remember { mutableStateOf(false) }
    // Only while the app is on screen (battery check, 2026-12-12): Home stays
    // composed with the app in the background, so a plain loop here asked the
    // PC every 15 seconds all day while Home was the last screen open. It
    // reads again at once when the app comes back.
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(canAct) {
        if (canAct) {
            lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    val read = actions.onPcMedia()
                    said = read
                    state = com.jarvis.client.net.PcMedia.state(read)
                    delay(com.jarvis.client.net.PcMedia.POLL_MS)
                }
            }
        }
        // The link went down: nothing is known, so nothing is claimed.
        said = null
        state = com.jarvis.client.net.PcMedia.State.NONE
    }
    // Idle, not readable, or anything unrecognised: no plate.
    if (!com.jarvis.client.net.PcMedia.shown(state)) return
    Plate {
        Kicker(com.jarvis.client.net.PcMedia.TITLE)
        Gap(4)
        Text(
            // The PC's OWN sentence, never one written here: "Playing: “X” by
            // Y." or "Paused: “X”.". It is also the only place the track is
            // named.
            said.orEmpty(),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            com.jarvis.client.net.PcMedia.transport(state).forEach { action ->
                Quiet(
                    com.jarvis.client.net.PcMedia.label(action),
                    enabled = canAct && !busy,
                    onClick = {
                        if (!busy) {
                            busy = true
                            scope.launch {
                                try {
                                    val answer = actions.onPcMediaControl(action)
                                    if (com.jarvis.client.net.PcMedia.ack(answer)) {
                                        // It worked. Read the PC again rather
                                        // than putting "Paused." on screen:
                                        // the description names the track and
                                        // is what the transport is built from,
                                        // so pressing Pause flips the buttons.
                                        val read = actions.onPcMedia()
                                        if (read != null) {
                                            said = read
                                            state = com.jarvis.client.net.PcMedia.state(read)
                                        } else {
                                            // The re-read failed. The button's
                                            // own words are all there is; the
                                            // 15 s read corrects the state.
                                            said = answer
                                        }
                                    } else {
                                        // A refusal or a notice from the PC.
                                        // The state is deliberately left alone:
                                        // the button did not do anything.
                                        said = answer
                                    }
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    },
                )
            }
        }
    }
}

/**
 * The Undo strip under an inbox tidy ("Inbox tidy by voice", the owner's
 * decision of 2026-09-28; docs/JARVIS-API.md section 95): what was done, how
 * long Undo lasts, and one button. The words are the PC's own and the
 * desktop's strip says the same ([com.jarvis.client.net.InboxTidy], checked
 * against contract/inbox-tidy-cases.json). It approves nothing and raises no
 * card; the button is held while the link is stale (rule 4) and while the
 * lists are hidden, and the strip says why in its own line.
 */
@Composable
private fun InboxTidyPlate(
    strip: com.jarvis.client.net.InboxTidy.Strip,
    busy: Boolean,
    onUndo: () -> Unit,
) {
    val chrome = LocalChrome.current
    Plate {
        Kicker(com.jarvis.client.net.InboxTidy.w("title"))
        Gap(4)
        Text(
            strip.text,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi,
        )
        Gap(2)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                strip.left,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            Quiet(
                com.jarvis.client.net.InboxTidy.w("undo"),
                enabled = strip.canUndo && !busy,
                onClick = onUndo,
            )
        }
        if (strip.note.isNotEmpty()) {
            Text(
                strip.note,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
    }
}

@Composable
private fun TaskControlsPlate(paused: Boolean, cardWaiting: Boolean, stepsShown: Boolean, actions: HomeActions) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var noteText by rememberSaveable { mutableStateOf("") }
    var noteSending by remember { mutableStateOf(false) }

    fun act(call: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            call()
            busy = false
        }
    }

    Plate {
        // With the step view above, its title and count already say this.
        if (!stepsShown) {
            Text(
                if (paused) "A task is paused" else "A task is running",
                style = MaterialTheme.typography.titleSmall,
                color = chrome.textHi,
            )
            // What Pause, Resume and Stop do: said the first time only.
            val showHint = rememberSaveable(paused) {
                val settings = com.jarvis.client.JarvisRuntime.settings
                val key = if (paused) "task_paused" else "task_running"
                !settings.hintSeen(key).also { settings.markHintSeen(key) }
            }
            if (showHint) {
                Spacer(Modifier.height(6.dp))
                Text(
                    if (paused) {
                        "Resume asks you first: an approval card lists the steps that are left. " +
                            "Stop forgets the task."
                    } else {
                        "Pause and Stop take effect before the next step. Steps already done stay done."
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (paused) {
                Quiet("Resume", enabled = !busy, onClick = { act(actions.onResumeTask) })
            } else {
                Quiet("Pause", enabled = !busy, onClick = { act(actions.onPauseTask) })
            }
            Quiet("Stop", color = chrome.badInk, enabled = !busy, onClick = { act(actions.onStopTask) })
        }
        // While a card waits, its own note box is the one to use.
        if (cardWaiting) return@Plate
        Spacer(Modifier.height(10.dp))
        // A note here never touches the steps already approved and running -
        // AUTONOMY-PROPOSALS.md §3d. It is queued for the NEXT proposal, the
        // same amend flow the approval card's own note field uses.
        Row(verticalAlignment = Alignment.Bottom) {
            TextInput(
                value = noteText,
                onValueChange = { noteText = it },
                placeholder = "Add something for what runs next…",
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            Quiet(
                if (noteSending) "…" else "Send",
                enabled = !noteSending && noteText.isNotBlank(),
                onClick = {
                    val note = noteText
                    noteSending = true
                    scope.launch {
                        actions.onInjectTaskNote(note)
                        noteSending = false
                        noteText = ""
                    }
                },
            )
        }
    }
}

/**
 * A note filed on the desktop, in today's Logseq journal, as a new Joplin
 * note, or in today's Obsidian daily note - the desktop's
 * `POST /api/notes/capture` (`backend/note-capture.patch`).
 *
 * A SHEET, not a row in the conversation (the owner's report of 2026-11-01:
 * "the quick note button doesn't do anything"). It used to be a `LazyColumn`
 * item inside [ConversationList], which made the More menu's Quick note look
 * dead twice over: full screen composes no conversation list at all, and in
 * the chat the item sat at the very end, where a tap could open it below the
 * fold. It is drawn here above BOTH layouts, the way the More menu is drawn,
 * so the row always opens something the owner can see wherever they pressed
 * it.
 *
 * The words are unchanged: a field and one button for each note app the
 * desktop says is set up (asked each time it opens). None set up, or the
 * desktop cannot say: no button, and one line saying which. What happens next
 * is reported in the shared notice, in the desktop's own words ("Filed in
 * Logseq, …", "Waiting for your approval…", or why not) - this sheet never
 * says "filed" itself. The typed text is kept if sending fails, and Close is
 * still the way out.
 *
 * NOTHING TYPED IS LOST BY A GESTURE (2026-11-02): an outside tap no longer
 * closes the sheet, Back and Close both ask first when there is a typed note,
 * and the keyboard cannot cover the note box ([DialogProperties],
 * `imePadding`). The note is not recoverable once the sheet is gone - it is
 * never written anywhere on the phone - so the one thing that must not happen
 * is closing it by accident.
 */
@Composable
private fun QuickNoteSheet(actions: HomeActions) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var noteText by rememberSaveable { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    // null while the desktop is being asked.
    var targets by remember { mutableStateOf<NoteCapture.Targets?>(null) }
    // "Close without filing this note?" - only ever set while something typed
    // would be lost with the sheet. See [requestClose].
    var confirmClose by remember { mutableStateOf(false) }
    // Asked every time the sheet opens - and it is composed only while open,
    // so "opens" is this composition.
    LaunchedEffect(Unit) {
        targets = null
        targets = actions.onLoadNoteTargets()
    }
    // THE one way out. The Close button, the system Back gesture and the
    // dialog's own dismiss all come here, so not one of them can throw away a
    // note the owner typed (2026-11-02); an outside tap is turned off below.
    // With nothing typed there is nothing to lose, and it closes at once -
    // exactly what Close always did.
    fun requestClose() {
        if (sending) return
        if (noteText.isBlank()) {
            actions.onQuickNoteOpenChange(false)
        } else {
            confirmClose = true
        }
    }
    Dialog(
        onDismissRequest = { requestClose() },
        // An outside tap used to dismiss this sheet and silently drop the note
        // in it (2026-11-02). It does nothing now; Close - and Back, which asks
        // the same question - is the only way out.
        //
        // decorFitsSystemWindows = false is what lets the imePadding below see
        // the keyboard: a dialog that fits the system windows is not told where
        // the keyboard is, and the note box sat under it. Not driven on a
        // device from this branch.
        properties = DialogProperties(
            dismissOnClickOutside = false,
            decorFitsSystemWindows = false,
        ),
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .imePadding()
                .background(chrome.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text(
                "Quick note",
                style = MaterialTheme.typography.titleMedium,
                color = chrome.textHi,
                modifier = Modifier.semantics { heading() },
            )
            Gap(4)
            Text(
                "Filed on the desktop exactly as you type it. The desktop's own rules decide " +
                    "whether it asks you first.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Spacer(Modifier.height(10.dp))
            TextInput(
                value = noteText,
                onValueChange = { noteText = it },
                placeholder = "Your note…",
                modifier = Modifier.fillMaxWidth(),
            )
            Spacer(Modifier.height(10.dp))
            if (confirmClose) {
                // Something typed would be lost, so the sheet says what closing
                // does before it does it. Both ways out are here, and "Keep
                // writing" puts the destinations back.
                Text(
                    "Close without filing this note? It has not been sent anywhere yet.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
                Spacer(Modifier.height(6.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Quiet(
                        "Keep writing",
                        color = chrome.textMid,
                        onClick = { confirmClose = false },
                    )
                    Quiet(
                        "Close without filing",
                        color = chrome.badInk,
                        enabled = !sending,
                        onClick = { actions.onQuickNoteOpenChange(false) },
                    )
                }
            } else {
                val ready = (targets as? NoteCapture.Targets.Known)?.names.orEmpty()
                if (ready.isEmpty()) {
                    Text(
                        targets?.let { NoteCapture.noTargetsLine(it) }
                            ?: "Checking which note apps are set up on your PC…",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                    Spacer(Modifier.height(6.dp))
                }
                fun send(target: String) {
                    if (sending || noteText.isBlank()) return
                    val note = noteText
                    sending = true
                    scope.launch {
                        val accepted = actions.onFileNote(target, note)
                        sending = false
                        if (accepted) {
                            noteText = ""
                            actions.onQuickNoteOpenChange(false)
                        }
                    }
                }
                // Up to three destinations, so Close has a row of its own: four
                // buttons do not fit across a phone.
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (target in ready) {
                        Quiet(
                            "To ${NoteCapture.name(target)}",
                            enabled = !sending && noteText.isNotBlank(),
                            onClick = { send(target) },
                        )
                    }
                }
                // The chat box takes the same notes: a prefix per app that is set
                // up, as the desktop's help list shows them.
                val primer = NoteCapture.primer(targets)
                if (primer.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "Or start a message to Atlas with:",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                    for ((prefix, what) in primer) {
                        Text(
                            "$prefix  $what",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                }
                Quiet("Close", color = chrome.textMid, enabled = !sending,
                    onClick = { requestClose() })
            }
        }
    }
}

/** One icon-over-word destination in the nav row. 48dp tall regardless of
 *  how small the icon and label look, so this is also the fix for 1.4's
 *  under-48dp touch targets in the same bar. */
@Composable
private fun NavItem(
    icon: @Composable () -> Unit,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    color: Color = LocalChrome.current.textMid,
    // A small dot on the icon while something there waits (TabDots), and what
    // a screen reader hears about it.
    dot: String = "",
) {
    Column(
        modifier
            .clip(LocalRadii.current.insetShape)
            .pressable(onClick = onClick, lift = true)
            .voicePressable()
            .padding(vertical = 4.dp)
            .heightIn(min = 48.dp)
            .minimumInteractiveComponentSize()
            .then(if (dot.isNotEmpty()) Modifier.semantics { stateDescription = dot } else Modifier),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box {
            icon()
            if (dot.isNotEmpty()) {
                Box(
                    Modifier
                        .align(Alignment.TopEnd)
                        .offset(x = 4.dp, y = (-2).dp)
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(LocalChrome.current.warnMark),
                )
            }
        }
        Gap(2)
        // These labels stop growing at 1.15: the buttons share one width, and
        // bigger text cut "Reminders" short (field test of 2026-12-22).
        val density = androidx.compose.ui.platform.LocalDensity.current
        androidx.compose.runtime.CompositionLocalProvider(
            androidx.compose.ui.platform.LocalDensity provides
                androidx.compose.ui.unit.Density(density.density, density.fontScale.coerceAtMost(1.15f)),
        ) {
            Text(
                label,
                // No letter spacing: six buttons share the width, and the tracked
                // label cut "Reminders" short on a phone (the 2026-11-30 audit).
                // Its own small size, for the same reason.
                style = MaterialTheme.typography.labelSmall.copy(
                    fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.sp,
                ),
                color = color,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

/**
 * The owner's last question and Atlas's answer to it.
 *
 * The question is the "You" line: the composer is cleared on send, so an
 * answer used to sit on Home with nothing to say what it answered.
 *
 * The answer is laid out one paragraph per Text. As one Text, every publish
 * (twenty a second while streaming) measured and laid out the whole reply
 * again, so a long answer cost more per update the longer it got, on the
 * thread that also draws the face. Split on blank lines, a finished
 * paragraph's text stops changing, its Text skips, and only the paragraph
 * still being written is laid out again.
 */
@Composable
private fun Reply(
    reply: () -> String,
    streaming: Boolean,
    question: String?,
    feedback: AnswerFeedback? = null,
    // When this answer finished, in ms since the epoch - [HomeState.answerAtMs].
    // Null (unknown) draws no line in the menu at all.
    answerAtMs: Long? = null,
    // A new number means "open this answer's own menu" - the words the owner
    // typed instead of a question ("was this answer right?"). 0 is none.
    openMenuRequest: Int = 0,
    // The newest request already opened. The pair is kept by the caller (see
    // [openMenuRequest]'s comment in HomeScreen), so a list item that is
    // scrolled away and back never opens a menu nobody asked for.
    openMenuServed: Int = 0,
    // Said with the request number once it has been looked at.
    onMenuRequestServed: (Int) -> Unit = {},
    canMark: Boolean = false,
    onMark: (turnId: String, tapped: AnswerMark) -> Unit = { _, _ -> },
    // Thumbs right under the answer (2026-12-19), when the owner turned them on.
    answerThumbs: Boolean = false,
    // Steps under answers (2026-12-19): worded lines, empty for none.
    answerSteps: List<String> = emptyList(),
    usageLine: String = "",
    // The job card (2026-12-19): what the PC is doing for a long answer.
    jobCard: com.jarvis.client.JarvisRuntime.JobShown? = null,
    onSaveTestDraft: suspend (String, String?, String?) -> Pair<Boolean, String> = { _, _, _ -> false to "" },
    conversationTurns: Int = 0,
    onNewConversation: () -> Unit = {},
    thread: List<com.jarvis.client.net.ChatHistory.Exchange> = emptyList(),
    onEditMine: (String) -> Unit = {},
    onReplyTo: (String) -> Unit = {},
    readOutside: Boolean = false,
    idleNextLine: String? = null,
    waiting: String? = null,
    note: String? = null,
    used: UsedAnswer? = null,
    // "Where this came from" (feasibility I42/I132): null when the caller
    // gave no turn_id at all - the same "nothing to show" the line below
    // already treats an empty `used.ids` as.
    sources: SourcesAnswer? = null,
    // "3 recalled · 2 near" (the owner's decision of 2026-10-08, "Just the
    // number"): counts only, never the words. Null when the caller gave no
    // question to count for.
    retrieve: RetrieveAnswer? = null,
    // The per-message menu's pin half (the owner's request of 2026-10-27):
    // null only for a caller that offers no pinning at all.
    pins: PinMenu? = null,
    // The spending table under this answer (docs/JARVIS-API.md section 100):
    // drawn as sent, memory only, never copied, shared or read aloud.
    spending: SpendingAnswer? = null,
    // The picture card under this answer (docs/JARVIS-API.md section 270).
    visual: VisualAnswer? = null,
    // The Undo button for the changes this answer made (docs/JARVIS-API.md
    // section 132). Null for a caller that offers none.
    undoChange: UndoAnswer? = null,
    // The crisis help line (jarvis_wellbeing.py, 2026-09-27): draws this
    // answer as a calm, plain panel instead of an ordinary bubble. Wording,
    // the word check and never learning from it all happen on the PC;
    // this only changes how the words already decided are shown.
    crisis: Boolean = false,
    // "Which one?" buttons ([com.jarvis.client.net.AnswerChoices]).
    choices: List<com.jarvis.client.net.AnswerChoices.Choice> = emptyList(),
    onPickChoice: (String) -> Unit = {},
    onChoicesExpired: () -> Unit = {},
    // Buttons inside answers ([com.jarvis.client.net.AnswerButtons]).
    answerButtons: com.jarvis.client.net.AnswerButtons.Buttons? = null,
    onAnswerButton: (String) -> Unit = {},
    emoji: com.jarvis.client.net.ChatEmoji.Emoji? = null,
    onReact: (String) -> Unit = {},
    onAnswerButtonsExpired: () -> Unit = {},
    // "A cloud model could give this one a second look."
    // (jarvis_router.choose(), gate "offer" - docs/JARVIS-API.md, "`offer`
    // in `X-Jarvis-Route`"): the lane [com.jarvis.client.net.CloudOffer]
    // read off THIS answer's route, or null - no offer, or the owner
    // already tapped "Try the cloud model" or dismissed it.
    cloudOffer: String? = null,
    cloudCard: com.jarvis.client.net.CloudOffer.Card? = null,
    onTryCloud: () -> Unit = {},
    onTryCloudSession: (String) -> Unit = {},
    onDismissCloudOffer: () -> Unit = {},
    // "Think harder and try again" (2026-12-12): the local second try.
    thinkAgain: Boolean = false,
    onThinkAgain: () -> Unit = {},
) {
    val chrome = LocalChrome.current
    val motion = LocalMotion.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    // Read-aloud of a typed answer (the owner's ask, 2026-10-27; the desktop
    // HUD already does it under the owner's 2026-10-16 decision). The runtime
    // holds the last finished typed answer and its fail-closed privacy facts;
    // this screen only offers the control when the answer ON SCREEN is that
    // one and the facts allow speech. The refusal words are fixed elsewhere.
    val readAloudOffer by com.jarvis.client.JarvisRuntime.readAloud.collectAsState()
    val readingAloud by com.jarvis.client.JarvisRuntime.readingAloud.collectAsState()
    // True while the phone was unlocked at the last live check. The one-off
    // "Read it aloud anyway" action (the owner's decision of 2026-11-06) is
    // drawn only against it, and the tap itself asks again in the runtime.
    val readAloudUnlocked by com.jarvis.client.JarvisRuntime.readAloudUnlocked.collectAsState()
    val text = reply()
    // The per-message menu (the owner's request of 2026-10-27): opened from
    // the chevron on this answer's own "Atlas" line, and closed by any row in
    // it. `remember(text)` so a different answer never inherits an open menu.
    var menuOpen by remember(text) { mutableStateOf(false) }
    // The quiet chat tools (2026-12-26): which show is the PC's, read again
    // after each answer so "turn off the follow up buttons" takes effect.
    val tools by com.jarvis.client.JarvisRuntime.chatTools.collectAsState()
    LaunchedEffect(streaming) {
        if (!streaming) com.jarvis.client.JarvisRuntime.refreshChatTools()
    }
    // For the done checkmark: only an answer that streamed while shown.
    var sawStreaming by remember { mutableStateOf(false) }
    if (streaming) sawStreaming = true
    val finishedHere = sawStreaming && !streaming
    // The same menu, asked for in words instead of with the chevron (the
    // owner's field test of 2026-11-01: "was this answer right?"). Only a
    // FINISHED answer opens: mid-stream there is no whole answer to mark, to
    // pin or to put a time on, and the chevron is not drawn then either.
    // Each request opens at most one menu: the caller remembers which request
    // this answer has already looked at, because being composed again later -
    // a LazyColumn throws away what scrolls off the screen - must not re-open
    // it.
    LaunchedEffect(openMenuRequest) {
        if (openMenuRequest > openMenuServed) {
            if (!streaming && text.isNotBlank()) menuOpen = true
            onMenuRequestServed(openMenuRequest)
        }
    }
    AnimatedVisibility(
        visible = text.isNotBlank() || streaming || question != null || thread.isNotEmpty(),
        enter = fadeIn(motion.card()),
        exit = fadeOut(motion.card()),
    ) {
        Plate {
            // The conversation so far, above the question on screen (the
            // owner's decision, 2026-09-28): folded, and scrolling inside
            // itself so a long chat never pushes the answer off Home. Open
            // at once for a chat carried on from History, where nothing new
            // has been asked yet. Shown only - never read aloud, never kept.
            if (thread.isNotEmpty()) {
                ThreadFold(
                    thread, startOpen = question == null, pins = pins, tools = tools,
                    onEdit = onEditMine, onReplyTo = onReplyTo,
                )
                if (question != null || streaming || text.isNotBlank()) Gap(12)
            }
            if (question != null) {
                Kicker("You")
                Gap(4)
                com.jarvis.client.ui.parts.ReadMineHold(question) { hold ->
                    Text(
                        // Atlas's mark (ChatEmoji), after the words it is for.
                        listOfNotNull(question, emoji?.mark?.ifEmpty { null }).joinToString(" "),
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textMid,
                        // A reminder of the question, not a transcript of it.
                        maxLines = 4,
                        overflow = TextOverflow.Ellipsis,
                        modifier = hold,
                    )
                }
                if (tools.reply) Quiet("Edit", color = chrome.textMid) { onEditMine(question) }
                if (streaming || text.isNotBlank()) Gap(12)
            }
            if (streaming || (question != null && text.isNotBlank())) {
                // The answer's own actions live behind the chevron at the end
                // of this line (the owner's request of 2026-10-27: "put a
                // carrot that opens a menu on each chat that has this"). It is
                // drawn only once the answer has finished - the same moment
                // Copy and Share appear - so a half-written answer never
                // offers to be marked or pinned.
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Kicker("Atlas", color = if (streaming) LocalAccent.current else null)
                    // The checkmark draws itself when an answer watched here
                    // finishes; an older answer scrolled past has none.
                    if (!streaming && finishedHere && text.isNotBlank()) {
                        com.jarvis.client.ui.parts.StatusArt(
                            com.jarvis.client.ui.theme.MotionArea.CHECKMARK,
                            Modifier.padding(start = 6.dp),
                            size = 14.dp,
                        )
                    }
                    if (!streaming && text.isNotBlank()) {
                        Spacer(Modifier.weight(1f))
                        MessageActionsButton(
                            what = "this answer",
                            pinned = pins?.isPinned(text) == true,
                            onClick = { menuOpen = true },
                        )
                    }
                }
                Gap(6)
            }
            if (text.isBlank()) {
                // Nothing yet. "…" only while an answer is actually on its
                // way; a turn that ended with no text shows the question
                // alone rather than a placeholder that implies more is coming.
                if (streaming) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        // Waiting (a card, or the model waking up) is an
                        // hourglass; working is the turning dots.
                        if (waiting != null && com.jarvis.client.net.Steps.isWaiting(waiting)) {
                            com.jarvis.client.ui.parts.StatusArt(com.jarvis.client.ui.theme.MotionArea.HOURGLASS)
                        } else {
                            WorkingDots(chrome.textMid)
                        }
                        Text(
                            // What it is doing or waiting on, when the desktop
                            // says - "Searching the web", "Waiting for your
                            // approval…" - so a long turn does not look stuck.
                            waiting ?: com.jarvis.client.net.Steps.HEADLINE_THINKING,
                            style = MaterialTheme.typography.bodyLarge,
                            color = chrome.textMid,
                        )
                    }
                }
            } else if (crisis && !streaming) {
                // The crisis help line (jarvis_wellbeing.py, 2026-09-27): a
                // calm, plain panel, reusing the same Plate every other
                // grouped surface on this screen uses - larger text, and
                // the answer's own "**...**" emphasis (there is no
                // markdown renderer here, so it would otherwise show as
                // literal asterisks) dropped rather than shown raw.
                Plate(tone = chrome.surface2) {
                    text.split(PARAGRAPH_BREAK).forEachIndexed { index, paragraph ->
                        if (index > 0) Gap(10)
                        Text(
                            paragraph.replace("**", ""),
                            style = MaterialTheme.typography.headlineSmall,
                            color = chrome.textHi,
                        )
                    }
                }
            } else {
                // Identity by position is right here: paragraphs are only
                // ever added at the end while a reply streams, so each index
                // keeps meaning the same paragraph. `shown` starts false and
                // flips once per index (UI-AUDIT-2026-09-26 item 6), so a
                // freshly-added paragraph fades in - the same idea as the
                // desktop's "each freshly appended block fades in"
                // (`style.css`'s `.fresh`, 260ms) - while an index already on
                // screen never replays the fade as later tokens append to it.
                // `FormattedAnswer` (ui/parts/AnswerFormat.kt) gives bold,
                // italics, lists and code instead of the raw markdown text
                // this `Text` used to show verbatim.
                text.split(PARAGRAPH_BREAK).forEachIndexed { index, paragraph ->
                    if (index > 0) Gap(10)
                    var shown by remember(index) { mutableStateOf(false) }
                    LaunchedEffect(index) { shown = true }
                    AnimatedVisibility(visible = shown, enter = fadeIn(motion.enter())) {
                        FormattedAnswer(
                            paragraph,
                            style = MaterialTheme.typography.bodyLarge,
                            color = chrome.textHi,
                        )
                    }
                }
            }
            // Only once there is a finished answer to act on - copying or
            // sharing a reply mid-stream would grab a sentence Atlas has not
            // finished writing yet.
            if (!streaming && text.isNotBlank()) {
                // The spending table, right under the checked sentence. It is
                // not part of `text`, so Copy and Share below never carry it.
                if (spending != null) SpendingAnswerBlock(spending)
                if (visual != null) VisualAnswerBlock(visual)
                if (undoChange != null) UndoAnswerBlock(undoChange)
                if (note != null) {
                    Gap(6)
                    Text(
                        note,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                }
                // "Try the cloud model" (docs/JARVIS-API.md, "`offer` in
                // `X-Jarvis-Route`"): one tap, one question, never a
                // standing choice - see com.jarvis.client.net.CloudOffer's
                // own doc for the whole design. Not shown while crisis is
                // true: the router never offers a cloud lane on a crisis
                // turn in the first place (jarvis_router.choose()'s own
                // gates run before gate 6 ever does), but this is the one
                // place on screen that could show both at once if that
                // ever changed, and a crisis panel is not where a cloud
                // upsell belongs.
                // "Which one?": the answer lists the choices in words; these
                // are the same ones to tap. Gone when the PC forgets them.
                if (!crisis) ChoiceButtons(choices, onPickChoice, onChoicesExpired)
                // Buttons inside the answer: a tap types words and sends
                // them, exactly as typing would; it never approves anything.
                // Since 2026-12-21 a question card: pick, then tick Send (or Skip).
                // It stays until the owner answers or asks something else; the
                // chat also shows under "Needs input" in History.
                if (choices.isEmpty() && answerButtons != null && !crisis) {
                    Gap(6)
                    QuestionCard(answerButtons, onAnswerButton)
                }
                // 2026-12-11, "local self-check first": an offer that only LOOKED
                // earned is shown when the local answer FAILED its quick check
                // ([com.jarvis.client.net.CloudCheck], the PC's own rule), or
                // when the owner asked for the cloud and the PC held the send
                // (`held`). A finished, good local answer simply stands.
                // The local second try comes first (2026-12-12): under an answer
                // that failed its check, once, before any cloud offer.
                if (thinkAgain && !crisis && answerAtMs != null &&
                    !com.jarvis.client.net.CloudCheck.verdict(text).ok
                ) {
                    Gap(6)
                    Quiet(com.jarvis.client.net.CloudCheck.THINK_AGAIN, onClick = onThinkAgain)
                }
                if (cloudOffer != null && !crisis && cloudWorthShowing(cloudCard, answerAtMs, text)) {
                    CloudSecondLook(
                        cloudOffer, cloudCard, text,
                        onTryCloud, onTryCloudSession, onDismissCloudOffer,
                    )
                }
                // "Used 2 memories": opens the facts this answer used, read
                // from the PC by id only then (UsedMemoriesPlate.kt).
                if (used != null && used.ids.isNotEmpty()) {
                    var open by remember(used.ids) { mutableStateOf(false) }
                    com.jarvis.client.net.MemoryUsed.usedLine(used.ids.size)?.let { line ->
                        Gap(4)
                        Quiet(line, color = chrome.textMid, onClick = { open = !open })
                    }
                    if (open) {
                        UsedFactsList(
                            title = com.jarvis.client.net.MemoryUsed.USED_TITLE,
                            ids = used.ids,
                            canAct = used.canAct,
                            privateHidden = used.hidden,
                            showPrivateBusy = used.showBusy,
                            onShowPrivate = used.onShow,
                            load = used.load,
                            forget = used.forget,
                            feedback = used.feedback,
                        )
                    }
                }
                // "Left out 2 facts because of your topic settings" (docs/
                // TOPIC-CONTROLS-DESIGN.md C4): beside "Used 2 memories". A count,
                // never words, so the lock settings do not hide it.
                com.jarvis.client.net.Topics.leftOutLine(used?.leftOut ?: 0)?.let { line ->
                    Gap(4)
                    Text(
                        line,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                        modifier = Modifier.liveStatus(),
                    )
                }
                // "3 recalled · 2 near" (the owner's decision of 2026-10-08,
                // "Just the number"; docs/RETRIEVE-PORT-BRIEF.md option B):
                // how many things the PC's own search reached for, and how
                // many were near misses. The words the desktop's trace prints
                // - a saved fact, a document, a Logseq page - are never sent:
                // the phone asks with `count=1` and the PC answers with two
                // numbers (jarvis_hud.py `_retrieve_counts`). Asked for only
                // while the memory lists are not hidden, because the PC blanks
                // this route itself under "Windows Hello for memory lists"
                // (`lock/rules.rs` `redact_hud_read`) - the same rule, not a
                // second one - so nothing is sent at all in that state.
                if (retrieve != null && retrieve.question != null && !retrieve.hidden) {
                    var retRead by remember(retrieve.question) {
                        mutableStateOf<com.jarvis.client.net.RetrieveCount.Read?>(null)
                    }
                    LaunchedEffect(retrieve.question) { retRead = retrieve.load(retrieve.question) }
                    val shown = retRead as? com.jarvis.client.net.RetrieveCount.Read.Shown
                    val line = shown?.let { com.jarvis.client.net.RetrieveCount.line(it.count) }
                    if (line != null) {
                        Gap(4)
                        Text(
                            line,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                            modifier = Modifier.liveStatus(),
                        )
                    }
                }
                // "Where this came from" (feasibility I42/I132): fetched
                // once, quietly, as soon as this answer's turn_id is known
                // - there is no cheap count the way "Used 2 memories" has
                // one (a tool's result is only known once the tool loop
                // finishes, unlike a recalled fact). Never even asked for
                // while Security's "Hide memory lists and chat history" is
                // hiding the memory lists - the same gate as above, not a
                // second one - so nothing is shown at all in that case
                // rather than a line that cannot be opened yet.
                if (sources != null && sources.turnId != null && !sources.hidden) {
                    var srcOpen by remember(sources.turnId) { mutableStateOf(false) }
                    var srcRead by remember(sources.turnId) {
                        mutableStateOf<com.jarvis.client.net.ChatSources.Read?>(null)
                    }
                    LaunchedEffect(sources.turnId) { srcRead = sources.load(sources.turnId) }
                    val shown = srcRead as? com.jarvis.client.net.ChatSources.Read.Shown
                    if (shown != null && (shown.view.sources.isNotEmpty() || shown.view.quotes.isNotEmpty())) {
                        Gap(4)
                        Quiet(
                            com.jarvis.client.net.ChatSources.TITLE,
                            color = chrome.textMid,
                            onClick = { srcOpen = !srcOpen },
                        )
                        if (srcOpen) {
                            ChatSourcesList(shown.view)
                        }
                    }
                }
                var choosingPart by remember(text) { mutableStateOf(false) }
                if (choosingPart) {
                    Gap(8)
                    Text(ReplyQuote.PICK, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    ReplyQuote.parts(text).forEach { part ->
                        Text(
                            part,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textHi,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable(role = Role.Button) {
                                    choosingPart = false
                                    onReplyTo(part)
                                }
                                .padding(vertical = 12.dp),
                        )
                    }
                }
                Gap(8)
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    Quiet("Copy", color = chrome.textMid) {
                        // Feasibility I114, "Private copy": marks the clip
                        // sensitive so Android's own copy toast shows no
                        // preview of the answer - see PrivateClipboard's own
                        // doc comment for why this is the phone's whole half
                        // of a feature the desktop does differently.
                        PrivateClipboard.copy(context, text)
                    }
                    Quiet("Share", color = chrome.textMid) {
                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, text)
                        }
                        context.startActivity(Intent.createChooser(intent, null))
                    }
                    if (tools.reply) Quiet(ReplyQuote.BUTTON, color = chrome.textMid) {
                        val parts = ReplyQuote.parts(text)
                        if (parts.size == 1) onReplyTo(parts[0]) else choosingPart = !choosingPart
                    }
                    // "Read aloud" (the owner's ask, 2026-10-27): one control
                    // beside Copy, drawn only on the one answer the runtime
                    // holds and only when its own facts allow speech; while it
                    // speaks, the same control says Stop. A refusal is one
                    // fixed sentence - never the answer, never a fact.
                    readAloudOffer?.takeIf {
                        !streaming && it.text == text.trim()
                    }?.let { offer ->
                        if (offer.mayRead) {
                            Quiet(
                                if (readingAloud) com.jarvis.client.voice.ReadAloud.STOP
                                else com.jarvis.client.voice.ReadAloud.LABEL,
                                color = chrome.textMid,
                            ) {
                                if (readingAloud) {
                                    com.jarvis.client.JarvisRuntime.stopReadingAloud()
                                } else {
                                    scope.launch {
                                        val said = com.jarvis.client.JarvisRuntime.readAloudLastAnswer()
                                        if (said.isNotBlank()) com.jarvis.client.JarvisRuntime.setNotice(said)
                                    }
                                }
                            }
                        } else offer.withheld?.let { sentence ->
                            // A withheld read is not silence: when a privacy rule
                            // keeps this answer off the speaker, the ONE fixed
                            // sentence is shown where the control would have been
                            // - never the answer, never a fact (the Lead's ruling
                            // of 2026-10-27: a control that silently does nothing
                            // is worse, so there is no dead control here).
                            // Locked/offline are not what this sentence says and
                            // draw nothing; see ReadAloud.Facts.withheld.
                            //
                            // BESIDE IT, HIS OWN ONE-OFF (the owner's decision of
                            // 2026-11-06): when the ONLY blockers are remembered
                            // non-sensitive facts or a screen read, and this phone
                            // is unlocked now, one tap reads THIS answer once.
                            // Nothing is stored afterwards - a second tap is a
                            // second tap by him, never a remembered permission -
                            // and it is never drawn for a sensitive fact, a
                            // private tool, a stale link or a locked phone
                            // (`oneOffLabel` is null for all of those), so it can
                            // never become a general "read private things"
                            // control. It is the only new door here: the voice
                            // path keeps the PC's own screen setting untouched.
                            Column {
                                Text(
                                    sentence,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                                offer.oneOffLabel(readAloudUnlocked)?.let { label ->
                                    Gap(2)
                                    Quiet(label, color = chrome.textMid) {
                                        scope.launch {
                                            val said = com.jarvis.client.JarvisRuntime
                                                .readAloudLastAnswer(oneOff = true)
                                            if (said.isNotBlank()) {
                                                com.jarvis.client.JarvisRuntime.setNotice(said)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                // The follow-up row, only when the owner turned it on; a
                // question of Atlas's own already has its buttons.
                if (tools.follow && choices.isEmpty() && answerButtons == null && !crisis) {
                    @OptIn(ExperimentalLayoutApi::class)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        tools.followUps.forEach { f ->
                            Quiet(f.label, color = chrome.textMid) {
                                com.jarvis.client.JarvisRuntime.sayFollowUp(f.send)
                            }
                        }
                    }
                }
                // "Was this answer right?" USED TO BE DRAWN HERE, under every
                // finished answer. It is not any more (the owner's request of
                // 2026-10-27: "i dont want a 'was this answer right' on every
                // response from jarvis. put a carrot that opens a menu on each
                // chat that has this"). The two marks are unchanged - one per
                // answer, tap again to take it back, never a change to memory -
                // and now live in [MessageMenu], behind the chevron on this
                // answer's own "Atlas" line above, beside Pin message.
                //
                // Thumbs (2026-12-19, the owner chose "thumbs on answers" from
                // the Claude Duet ideas): the SAME two marks, as a small thumbs
                // up and down under the answer - only when the owner turns
                // "Thumbs under answers" on in Appearance, so the 2026-10-27
                // request stands for everyone who leaves it off.
                if (answerThumbs && !streaming && feedback != null && !feedback.unavailable) {
                    AnswerThumbs(feedback = feedback, canMark = canMark, onMark = onMark)
                }
                // Your emoji reaction (ChatEmoji): only when the PC offers it.
                if (!streaming && !crisis && emoji != null && emoji.react.isNotEmpty()) {
                    EmojiReactions(emoji, onReact)
                }
                // Steps under answers (2026-12-19, net/AnswerSteps.kt): the
                // tools this answer used, by name, ticked off as they finish.
                if (jobCard != null) {
                    JobCardPlate(jobCard)
                }
                if (answerSteps.isNotEmpty()) {
                    AnswerStepsList(answerSteps)
                }
                if (!streaming && usageLine.isNotEmpty()) {
                    Text(
                        usageLine,
                        style = MaterialTheme.typography.labelSmall,
                        color = LocalChrome.current.textLo,
                    )
                }
            }
            // Follow-ups carry the conversation so far, so there has to be a
            // plain way to start again without it. Not while an answer is
            // arriving - Stop is the control for that. Shown after a failed
            // question too, when there is no answer to put Copy beside.
            if (!streaming && conversationTurns > 0) {
                Gap(4)
                Text(
                    // After 30 quiet minutes the next question is a new conversation
                    // and the line says so (the second chat audit, phone C1).
                    idleNextLine ?: if (conversationTurns == 1) {
                        "Your next question follows on from this one."
                    } else {
                        "Your next question follows on from the last $conversationTurns."
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                if (readOutside) {
                    Text(
                        com.jarvis.client.net.ChatHistory.CONTINUED_TAINTED,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.warnInk,
                    )
                }
                // The same action as "New chat" in the More menu, in the same
                // words (it used to say "New conversation" here and nothing at
                // all in the menu, which is how the owner came to ask on
                // 2026-10-27 "how do i open new ones?").
                Quiet(MoreMenuWords.NEW_CHAT, color = chrome.textMid, onClick = onNewConversation)
            }
        }
    }
    if (menuOpen) {
        MessageMenu(
            feedback = feedback,
            canMark = canMark,
            onMark = onMark,
            onSaveTestDraft = onSaveTestDraft,
            pins = pins,
            text = text,
            question = question,
            answerAtMs = answerAtMs,
            readTurnId = feedback?.turnId,
            tools = tools,
            newest = true,
            onReplyTo = onReplyTo,
            onDismiss = { menuOpen = false },
        )
    }
}

/**
 * "Earlier in this chat · 3 questions": every finished question and answer
 * of this conversation above the one on screen, oldest first (the chat
 * audit, 2026-09-28 - Home used to show only the last exchange). The
 * desktop's Atlas bar folds the same thread under the same words
 * ([com.jarvis.client.net.ChatHistory.threadSummary]).
 */
@Composable
private fun ThreadFold(
    thread: List<com.jarvis.client.net.ChatHistory.Exchange>,
    startOpen: Boolean,
    /** The pin half of each answer's own menu, or null when nothing may be pinned. */
    pins: PinMenu? = null,
    tools: com.jarvis.client.net.ChatTools = com.jarvis.client.net.ChatTools.NONE,
    onEdit: (String) -> Unit,
    onReplyTo: (String) -> Unit = {},
) {
    val chrome = LocalChrome.current
    val words = com.jarvis.client.net.ChatHistory
    // Kept over a rotation (the second chat audit, phone accessibility).
    var open by rememberSaveable { mutableStateOf(startOpen) }
    var showAll by rememberSaveable { mutableStateOf(false) }
    // The one folded answer whose own menu is open, or null. A pair is the
    // identity here: the same exchange keeps the same menu.
    var menuFor by remember { mutableStateOf<com.jarvis.client.net.ChatHistory.Exchange?>(null) }
    Quiet(
        words.threadSummary(thread.size),
        color = chrome.textMid,
        modifier = Modifier.semantics {
            // Whether it is open, said in words.
            stateDescription = if (open) "Expanded" else "Collapsed"
        },
        onClick = { open = !open },
    )
    // The menu is drawn before this early return: a menu opened from the list
    // must still be dismissible after the fold is shut.
    menuFor?.let { pair ->
        MessageMenu(
            // A folded answer has no `turn_id` here (the thread keeps words,
            // not ids), so it carries no mark controls - only the pin.
            feedback = null,
            canMark = false,
            onMark = { _, _ -> },
            pins = pins,
            text = pair.answer,
            question = pair.question,
            tools = tools,
            onReplyTo = onReplyTo,
            onDismiss = { menuFor = null },
        )
    }
    if (!open) return
    // The newest 20 pairs, with "Show older" for the rest: a long chat used
    // to compose up to 100 answers at once (phone worst-three #3).
    val shown = if (showAll || thread.size <= THREAD_NEWEST) thread else thread.takeLast(THREAD_NEWEST)
    val skipped = thread.size - shown.size
    if (skipped > 0) {
        Quiet("Show $skipped older", color = chrome.textMid, onClick = { showAll = true })
    }
    // The line where what Atlas reads back begins: only the newest pairs go
    // to the model (the same numbers Atlas itself uses), so the owner is not
    // left thinking it read the whole thread.
    val above = words.pairsAboveReadLine(thread.size, words.MAX_EXCHANGES)
    val listState = rememberLazyListState()
    // Lands on the newest pair, not the oldest (phone worst-three #3).
    LaunchedEffect(shown.size, open) {
        if (shown.isNotEmpty()) listState.scrollToItem(shown.lastIndex)
    }
    LazyColumn(
        Modifier
            .fillMaxWidth()
            .heightIn(max = 360.dp),
        state = listState,
    ) {
        itemsIndexed(shown) { local, pair ->
            val index = skipped + local
            if (index > 0) Gap(12)
            if (above > 0 && index == above) {
                Text(
                    words.THREAD_READS_FROM,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.padding(bottom = 8.dp),
                )
            }
            Kicker("You")
            Gap(2)
            com.jarvis.client.ui.parts.ReadMineHold(pair.question) { hold ->
                Text(
                    listOfNotNull(pair.question, pair.mark.ifEmpty { null }).joinToString(" "),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = hold,
                )
            }
            if (tools.reply) Quiet("Edit", color = chrome.textMid) { onEdit(pair.question) }
            Gap(6)
            // Each folded answer has its own chevron too (the owner's request
            // of 2026-10-27: a menu "on each chat that has this"), so a pin can
            // be taken from any answer in the thread and not only the newest.
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Kicker("Atlas")
                if (pins != null || tools.reply || tools.side) {
                    Spacer(Modifier.weight(1f))
                    MessageActionsButton(
                        what = "this earlier answer",
                        pinned = pins?.isPinned(pair.answer) == true,
                        onClick = { menuFor = pair },
                    )
                }
            }
            Gap(2)
            pair.answer.split(PARAGRAPH_BREAK).forEachIndexed { i, paragraph ->
                if (i > 0) Gap(6)
                FormattedAnswer(paragraph, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            }
            if (pair.reaction.isNotEmpty()) {
                Text(
                    "You reacted ${pair.reaction}",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
        }
    }
}

/** How many pairs the thread draws before "Show older". */
private const val THREAD_NEWEST = 20

/** What "Used 2 memories" under the answer needs - see [UsedFactsList]. */
@Immutable
internal data class UsedAnswer(
    val ids: List<Long>,
    val canAct: Boolean,
    val hidden: Boolean,
    val showBusy: Boolean,
    val onShow: () -> Unit,
    val load: suspend (List<Long>) -> com.jarvis.client.net.MemoryUsed.Read,
    val forget: suspend (Long) -> Pair<Boolean, String>,
    /** The three small taps on a fact; null where they are not offered. */
    val feedback: (suspend (Long, String) -> Pair<Boolean, String>)? = null,
    /** Facts the topic settings kept out of this answer - a count ([com.jarvis.client.net.Topics.leftOutLine]). */
    val leftOut: Int = 0,
)

/** What "Where this came from" under the answer needs (feasibility
 *  I42/I132) - see [ChatSourcesList]. `hidden` is the SAME "Hide memory
 *  lists and chat history" flag [UsedAnswer.hidden] reads, not a second
 *  gate. */
@Immutable
internal data class SourcesAnswer(
    val turnId: String?,
    val hidden: Boolean,
    val load: suspend (String?) -> com.jarvis.client.net.ChatSources.Read,
)

/** What "3 recalled · 2 near" under the answer needs (the owner's decision of
 *  2026-10-08, "Just the number"; docs/RETRIEVE-PORT-BRIEF.md option B) - see
 *  [com.jarvis.client.net.RetrieveCount]. `question` is the owner's own last
 *  question, which is what the PC's search is run against; null means there is
 *  no answer to count for. `hidden` is the SAME "Hide memory lists and chat
 *  history" flag [SourcesAnswer.hidden] reads: the PC itself blanks this route
 *  while that is on, so nothing is asked for and nothing is shown. */
@Immutable
internal data class RetrieveAnswer(
    val question: String?,
    val hidden: Boolean,
    val load: suspend (String?) -> com.jarvis.client.net.RetrieveCount.Read,
)

/**
 * What the per-message menu's pin half needs (the owner's request of
 * 2026-10-27: "a pin message button that pins the message and remembers it")
 * - see [MessageMenu].
 *
 * [chatId] is null when this chat is not kept at all; [allowed] is false in a
 * temporary chat, where nothing may be pinned and the menu says so rather than
 * drawing a control that would refuse. The keys in [pinnedKeys] were made with
 * this same [chatId], so "is this message pinned?" is one set lookup.
 */
@Immutable
internal data class PinMenu(
    val chatId: String?,
    val pinnedKeys: Set<String>,
    val full: Boolean,
    val allowed: Boolean,
    val onPin: (chatId: String, chatLabel: String, text: String) -> Unit,
    val onUnpin: (key: String) -> Unit,
) {
    /** This message's pin key - the same one the store made ([com.jarvis.client.data.ChatPins.key]). */
    fun keyFor(text: String): String =
        com.jarvis.client.data.ChatPins.key(chatId.orEmpty(), text)

    /** The PC's key for these words (docs/JARVIS-API.md section 18.8, `match`). */
    fun pcKeyFor(text: String): String =
        com.jarvis.client.net.MessagePins.matchKeyFor(chatId.orEmpty(), text)

    /**
     * The key these words are pinned under - the PC's first (since 2026-12-15
     * the PC keeps pins), then this phone's own - or "" when they are not.
     */
    fun pinnedKey(text: String): String {
        if (com.jarvis.client.data.ChatPins.normalise(text).isEmpty()) return ""
        val pc = pcKeyFor(text)
        if (pinnedKeys.contains(pc)) return pc
        val here = keyFor(text)
        return if (pinnedKeys.contains(here)) here else ""
    }

    /** True when these words are already pinned, so the menu's row says "Unpin message". */
    fun isPinned(text: String): Boolean = pinnedKey(text).isNotEmpty()
}

/**
 * The chevron at the end of an answer's own "Atlas" line - the one control
 * that opens [MessageMenu] (the owner's request of 2026-10-27: "put a carrot
 * that opens a menu on each chat that has this").
 *
 * Drawn, not typed, for the same reason as every other icon on this screen
 * ([com.jarvis.client.ui.Chevron]). It sits at the END of the kicker line and
 * not beside the answer's words, so scrolling or selecting text cannot press
 * it by accident; the whole 48dp square answers a tap, and its screen-reader
 * name says which message it belongs to and whether that message is pinned -
 * the same news the menu's own row carries.
 */
@Composable
private fun MessageActionsButton(what: String, pinned: Boolean, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    Box(
        Modifier
            .heightIn(min = 48.dp)
            .widthIn(min = 48.dp)
            .clip(LocalRadii.current.insetShape)
            .pressable(onClick = onClick)
            .semantics {
                contentDescription =
                    if (pinned) "Message actions for $what, pinned" else "Message actions for $what"
                stateDescription = if (pinned) "Pinned" else "Not pinned"
            },
        contentAlignment = Alignment.Center,
    ) {
        Chevron(tint = chrome.textMid, size = 18.dp)
    }
}

/**
 * The menu behind the chevron on ONE answer (the owner's request of
 * 2026-10-27: "i dont want a 'was this answer right' on every response from
 * jarvis. put a carrot that opens a menu on each chat that has this, along
 * with a pin message button").
 *
 * It holds exactly three things, and all of them belong to one message:
 *
 *  - **When this answer was made** - one READ-ONLY line, first, in the desktop
 *    HUD's shape ("Sat 31 Oct, 21:10"): the owner's parity request of
 *    2026-11-01, the same line the HUD's answer menu grew in wave-2. It is
 *    plain text - it cannot be tapped and is read out as text, never as a
 *    button - and an answer whose moment is not known draws no line at all
 *    rather than saying "unknown".
 *  - **"Was this right?"** - the Right / Wrong pair that used to be drawn under
 *    every finished answer. The rule is unchanged (`feedback.patch`): one mark
 *    per answer, tapping the chosen one again takes it back, a mark never
 *    changes memory, and the desktop's own sentence is shown when it cannot
 *    take one. An answer the desktop gave no id has no marks at all - the same
 *    "no id, no marks" rule, now expressed as a missing section rather than a
 *    missing block.
 *  - **Pin message / Unpin message**, with what pinning does said underneath.
 *
 * A folded answer ([ThreadFold]) opens this same menu with no feedback: the
 * thread keeps words, not ids, so there is nothing to mark - but the pin is
 * there, which is the point.
 *
 * A [Dialog], like the More menu (PhotoReminderDialog's shape: a plain surface,
 * no Material sheet, no new dependency). Back and a tap outside dismiss it,
 * every row is a 48dp control with its own words, and the title is a heading,
 * so a screen reader can reach all of it.
 */
@Composable
private fun MessageMenu(
    feedback: AnswerFeedback?,
    canMark: Boolean,
    onMark: (turnId: String, tapped: AnswerMark) -> Unit,
    onSaveTestDraft: suspend (String, String?, String?) -> Pair<Boolean, String> = { _, _, _ -> false to "" },
    pins: PinMenu?,
    text: String,
    question: String?,
    /** When this answer finished, in ms since the epoch, or null (no line). */
    answerAtMs: Long? = null,
    /**
     * This answer's own `turn_id`, when the desktop gave one: the key its
     * privacy facts are kept under, so "Read out loud" can read THIS answer
     * (2026-11-07) - never a guess, and never the newest answer's facts. Null
     * for a folded answer (the thread keeps words, not ids) and for an answer
     * the PC gave no id; the item is still shown and refuses in words.
     */
    readTurnId: String? = null,
    /** The quiet chat tools to offer, and what "Reply" does. */
    tools: com.jarvis.client.net.ChatTools = com.jarvis.client.net.ChatTools.NONE,
    /** True for the answer on screen: only it can be asked for again. */
    newest: Boolean = false,
    onReplyTo: (String) -> Unit = {},
    onDismiss: () -> Unit,
) {
    val chrome = LocalChrome.current
    // Right/Wrong v2 (Wave 10, the owner's choice of 2026-11-07: "Mark + why +
    // save my correction"). Tapping Wrong opens the compact sheet IN THIS
    // dialog - the same one-surface swap [HomeMoreMenu] uses for its Modes
    // sub-sheet - and the menu's own dismiss still closes everything. The
    // sheet sends nothing until one of its two submit controls is tapped; a
    // dismiss is a dismiss, never a mark.
    var wrongFor by remember(text) { mutableStateOf<String?>(null) }
    // Q2.1 (2026-11-08): a sheet opened for an answer the PC already has a why
    // for starts from it, so a re-shown answer never offers an empty sheet.
    var wrongDraft by remember(text) { mutableStateOf<WrongFeedback.Draft?>(null) }
    val savedDetails by com.jarvis.client.JarvisRuntime.answerMarkDetails.collectAsState()
    // Ask the PC once, quietly, for this answer's saved mark and why. 404/503
    // (an older PC) leaves everything as it was; nothing is invented.
    LaunchedEffect(feedback?.turnId) {
        feedback?.turnId?.let { com.jarvis.client.JarvisRuntime.syncAnswerMarkDetached(it) }
    }
    val savedFor = savedDetails?.takeIf { it.turnId == feedback?.turnId }
    Dialog(onDismissRequest = onDismiss) {
        val openWrong = wrongFor
        if (openWrong != null) {
            WrongFeedbackSheet(
                turnId = openWrong,
                canMark = canMark,
                initial = wrongDraft,
                onClose = onDismiss,
            )
        } else {
        Column(
            Modifier
                .fillMaxWidth()
                .background(chrome.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text(
                com.jarvis.client.data.ChatPins.MENU_TITLE,
                style = MaterialTheme.typography.titleMedium,
                color = chrome.textHi,
                modifier = Modifier.semantics { heading() },
            )
            Gap(4)
            Text(
                com.jarvis.client.data.ChatPins.MENU_SUB,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
            Gap(8)
            Rule()
            Gap(4)

            // WHEN this answer was made, as the FIRST line and read-only
            // (the owner's parity request of 2026-11-01; the desktop HUD shows
            // the same line at the top of its answer menu). Plain text: no
            // tap, no role, nothing to press - and no line at all when the
            // moment is not known, never an "unknown".
            val whenWords = com.jarvis.client.net.HistoryView.answerTime(answerAtMs)
            if (whenWords.isNotEmpty()) {
                Text(
                    whenWords,
                    style = MaterialTheme.typography.labelMedium,
                    color = chrome.textMid,
                )
                Gap(8)
            }

            if (feedback != null) {
                AnswerMarkRows(feedback, canMark) { turnId, tapped ->
                    // Wave 10: a Wrong tap on an answer that is not already
                    // wrong opens the reason sheet. Tapping Wrong on an
                    // already-wrong answer still takes it back at once, as it
                    // always has - the sheet is for saying WHY, not for
                    // removing a mark.
                    if (tapped == AnswerMark.WRONG && feedback.mark != AnswerMark.WRONG) {
                        wrongDraft = null
                        wrongFor = turnId
                    } else {
                        onMark(turnId, tapped)
                    }
                }
                // Q2.1: what the PC saved for this answer, shown in the menu the
                // owner reopens - the reason they picked and their own correction
                // words - with a door to change it. A PC that saved nothing draws
                // nothing here; the sheet then behaves exactly as before.
                val savedLine = WrongFeedback.savedWords(savedFor)
                if (savedLine != null && feedback.mark == AnswerMark.WRONG) {
                    Gap(4)
                    Text(
                        savedLine,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                        modifier = Modifier.liveStatus(),
                    )
                    Gap(2)
                    MoreRow(WrongFeedback.EDIT_WHY) {
                        wrongDraft = WrongFeedback.prefill(savedFor)
                        wrongFor = feedback.turnId
                    }
                }
                // "Save question as a test" (the owner's choice, 2026-12-08):
                // only on an answer marked wrong, and only on this tap. The PC
                // keeps the question as a draft in its own feedback file, never
                // in memory. A folded answer has no turn id, so it never shows.
                if (feedback.mark == AnswerMark.WRONG && !question.isNullOrBlank()) {
                    var saveLine by remember(text) { mutableStateOf<String?>(null) }
                    val saveScope = rememberCoroutineScope()
                    Gap(4)
                    MoreRow(com.jarvis.client.net.TestDraft.SAVE_LABEL) {
                        saveScope.launch {
                            saveLine = onSaveTestDraft(feedback.turnId, question, text).second
                        }
                    }
                    Text(
                        saveLine ?: com.jarvis.client.net.TestDraft.SAVE_HINT,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                        modifier = Modifier.padding(start = 16.dp).liveStatus(),
                    )
                }
                Gap(8)
                Rule()
                Gap(4)
            }

            // "Read out loud" for THIS answer (the owner's ask of 2026-11-07),
            // beside Right/Wrong in that answer's own menu, on every answer. It
            // reads THIS answer through the phone's existing say path (the
            // runtime's one voice route; no new one is added here) with the same
            // rules the newest-answer control uses: a locked phone
            // refuses first, then the facts THIS answer was built with decide -
            // a sensitive saved fact or a private tool keeps it on screen with
            // its own words. An answer whose facts are not kept is refused in
            // words; nothing is ever guessed at or spoken unchecked.
            var readLine by remember(text) { mutableStateOf<String?>(null) }
            val readScope = rememberCoroutineScope()
            MoreRow("Read out loud") {
                readScope.launch {
                    readLine = com.jarvis.client.JarvisRuntime.readAnswerAloud(readTurnId, text)
                }
            }
            Text(
                "Hear this answer in Atlas's voice. An answer that used extremely " +
                    "sensitive facts, or that has to stay on your screen, is refused here " +
                    "and says why.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
                modifier = Modifier.padding(start = 16.dp),
            )
            if (readLine != null) {
                Gap(4)
                Text(
                    readLine.orEmpty(),
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
            Gap(8)
            Rule()
            Gap(4)

            // The quiet chat tools (2026-12-26), each behind its own switch.
            val again = if (newest && tools.again) tools.followUps else emptyList()
            again.forEach { f ->
                MoreRow(f.label) {
                    onDismiss()
                    com.jarvis.client.JarvisRuntime.sayFollowUp(f.send)
                }
            }
            if (tools.reply) {
                MoreRow(com.jarvis.client.net.ChatTools.REPLY) {
                    onDismiss()
                    onReplyTo(com.jarvis.client.net.ChatTools.replyPart(text))
                }
            }
            if (tools.side) {
                MoreRow(com.jarvis.client.net.ChatTools.SIDE_CHAT) {
                    onDismiss()
                    com.jarvis.client.JarvisRuntime.sideChatFrom(text)
                }
            }
            if (again.isNotEmpty() || tools.reply || tools.side) {
                Gap(8)
                Rule()
                Gap(4)
            }

            // The pin. Its key is worked out once, here, so the row that says
            // "Unpin message" and the action that unpins cannot disagree. It is
            // the key the message is pinned under (the PC's or this phone's),
            // or "" when it is not pinned.
            val pinMenu = pins
            val pinKey = pinMenu?.pinnedKey(text).orEmpty()
            val pinned = pinMenu != null && pinMenu.allowed && pinKey.isNotEmpty()
            when {
                pinMenu == null -> Unit
                !pinMenu.allowed -> Text(
                    com.jarvis.client.data.ChatPins.TEMPORARY,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
                pinned -> {
                    MoreRow(com.jarvis.client.data.ChatPins.UNPIN) {
                        onDismiss()
                        pinMenu.onUnpin(pinKey)
                    }
                    Gap(2)
                    Text(
                        com.jarvis.client.data.ChatPins.UNPIN_DETAIL,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                        modifier = Modifier.padding(start = 16.dp),
                    )
                }
                // Full: the cap is said in words, in place of the pin. There is
                // no silent drop and no second list somewhere else.
                pinMenu.full -> Text(
                    com.jarvis.client.data.ChatPins.full(),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
                else -> {
                    MoreRow(com.jarvis.client.data.ChatPins.PIN) {
                        onDismiss()
                        pinMenu.onPin(pinMenu.chatId.orEmpty(), question.orEmpty(), text)
                    }
                    Gap(2)
                    Text(
                        com.jarvis.client.data.ChatPins.PIN_DETAIL,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                        modifier = Modifier.padding(start = 16.dp),
                    )
                }
            }

            Gap(8)
            Rule()
            Gap(4)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                Quiet(MoreMenuWords.CLOSE, color = chrome.textMid, onClick = onDismiss)
            }
        }
        }
    }
}

/**
 * Thumbs up and down under one finished answer (2026-12-19, off unless the
 * owner turns on "Thumbs under answers"). They ARE the Right and Wrong marks -
 * the same [onMark], the same answer id, tap again to take it back - drawn
 * small. A wrong mark's "why" and correction stay in the answer's menu.
 */
/** The job card (2026-12-19, net/JobCard.kt): the PC's own words for a long answer, then Done. */
@Composable
private fun JobCardPlate(shown: com.jarvis.client.JarvisRuntime.JobShown) {
    val chrome = LocalChrome.current
    val accent = com.jarvis.client.ui.theme.LocalAccent.current
    val card = shown.card
    val meta = if (shown.done) com.jarvis.client.net.JobCard.doneLine(card) else card.meta
    Column(
        modifier = Modifier
            .padding(top = 8.dp)
            .fillMaxWidth()
            .border(1.dp, chrome.hairline, RoundedCornerShape(10.dp))
            .padding(horizontal = 10.dp, vertical = 8.dp)
            .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
    ) {
        Text(card.title, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
        val fraction = card.fraction
        if (!shown.done && fraction != null) {
            Box(
                modifier = Modifier
                    .padding(vertical = 6.dp)
                    .fillMaxWidth()
                    .height(4.dp)
                    .clip(RoundedCornerShape(2.dp))
                    .background(chrome.hairline),
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth(fraction)
                        .height(4.dp)
                        .background(accent),
                )
            }
        }
        Text(meta, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}

/** Steps under answers (2026-12-19): a small checklist of the tools used, by name. */
@Composable
private fun AnswerStepsList(lines: List<String>) {
    val chrome = LocalChrome.current
    Column(
        modifier = Modifier
            .padding(top = 6.dp)
            .semantics(mergeDescendants = true) {},
    ) {
        Text(
            com.jarvis.client.net.AnswerSteps.HEADING,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        for (line in lines) {
            Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
    }
}

/** The reactions this answer may get ([com.jarvis.client.net.ChatEmoji]); the chosen
 *  one is filled, and a second tap takes it back. It approves nothing. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun EmojiReactions(emoji: com.jarvis.client.net.ChatEmoji.Emoji, onReact: (String) -> Unit) {
    val chrome = LocalChrome.current
    FlowRow(modifier = Modifier.padding(top = 2.dp)) {
        for (one in emoji.react) {
            val on = emoji.picked == one
            val words = com.jarvis.client.net.ChatEmoji.REACTIONS[one].orEmpty()
            Box(
                Modifier
                    .clip(LocalRadii.current.chipShape)
                    .background(if (on) chrome.surface2 else Color.Transparent)
                    .pressable(enabled = true, onClick = { onReact(if (on) "" else one) })
                    .padding(horizontal = 10.dp, vertical = 8.dp)
                    .semantics {
                        contentDescription = "React: $words"
                        stateDescription = if (on) "chosen" else "not chosen"
                    },
                contentAlignment = Alignment.Center,
            ) {
                Text(one, style = MaterialTheme.typography.titleMedium)
            }
        }
    }
}

@Composable
private fun AnswerThumbs(
    feedback: AnswerFeedback,
    canMark: Boolean,
    onMark: (turnId: String, tapped: AnswerMark) -> Unit,
) {
    val chrome = LocalChrome.current
    val enabled = canMark && !feedback.busy
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 2.dp)) {
        for ((mark, glyph, words) in listOf(
            Triple(AnswerMark.RIGHT, "👍", "Mark this answer right"),
            Triple(AnswerMark.WRONG, "👎", "Mark this answer wrong"),
        )) {
            val on = feedback.mark == mark
            Box(
                Modifier
                    .clip(LocalRadii.current.chipShape)
                    .background(if (on) chrome.surface2 else Color.Transparent)
                    .pressable(enabled = enabled, onClick = { onMark(feedback.turnId, mark) })
                    .padding(horizontal = 10.dp, vertical = 4.dp)
                    .semantics {
                        contentDescription = words
                        stateDescription = if (on) "marked" else "not marked"
                    },
                contentAlignment = Alignment.Center,
            ) {
                Text(glyph, style = MaterialTheme.typography.titleMedium)
            }
        }
        if (feedback.mark == AnswerMark.WRONG) {
            Text(
                "Open the menu to say why.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
                modifier = Modifier.padding(start = 6.dp),
            )
        }
    }
}

/**
 * "Was this right?" - one Right and one Wrong for the ONE answer the menu was
 * opened on (`feedback.patch`). There is no "mark all": one answer, one mark.
 *
 * Tapping the chosen one again takes the mark back. A mark never changes
 * memory; at most, if a fact keeps turning up in wrong answers, the desktop
 * asks - with a card in Mind's memory review - whether to stop using it.
 *
 * This is the same body that used to be drawn under every answer on Home; it
 * moved into [MessageMenu] on 2026-10-27, unchanged in what it sends and in
 * what it says.
 */
@Composable
private fun AnswerMarkRows(
    feedback: AnswerFeedback,
    canMark: Boolean,
    onMark: (turnId: String, tapped: AnswerMark) -> Unit,
) {
    val chrome = LocalChrome.current
    if (feedback.unavailable) {
        Text(
            "This answer cannot be marked right or wrong.",
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        return
    }
    val enabled = canMark && !feedback.busy
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            "Was this right?",
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        MarkToggle(
            label = "Right",
            description = "Mark this answer right",
            selected = feedback.mark == AnswerMark.RIGHT,
            color = chrome.okInk,
            enabled = enabled,
            onClick = { onMark(feedback.turnId, AnswerMark.RIGHT) },
        )
        Spacer(Modifier.width(8.dp))
        MarkToggle(
            label = "Wrong",
            description = "Mark this answer wrong",
            selected = feedback.mark == AnswerMark.WRONG,
            color = chrome.badInk,
            enabled = enabled,
            onClick = { onMark(feedback.turnId, AnswerMark.WRONG) },
        )
    }
    val line = when {
        feedback.busy -> "Saving…"
        !canMark -> "Not connected, so a mark cannot be sent right now."
        feedback.mark == AnswerMark.WRONG ->
            "Marked wrong. Nothing changes without asking you. Tap Wrong again to take it back."
        feedback.mark == AnswerMark.RIGHT -> "Marked right. Tap Right again to take it back."
        else -> null
    }
    if (line != null) {
        Text(
            line,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
            modifier = Modifier.liveStatus(),
        )
    }
}

/**
 * One mark button. Chosen is told apart by shape and a tick, not by colour
 * alone (SHARED-LOOK.md §9): filled with a "✓" when chosen, outlined when not.
 * 48dp tall and wide whatever the label, like every other control here.
 */
@Composable
private fun MarkToggle(
    label: String,
    description: String,
    selected: Boolean,
    color: Color,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.chipShape
    val ink = if (enabled) color else chrome.textLo
    Box(
        Modifier
            .heightIn(min = 48.dp)
            .widthIn(min = 48.dp)
            .pressable(enabled = enabled, onClick = onClick)
            .semantics {
                contentDescription = description
                stateDescription = if (selected) "Chosen" else "Not chosen"
            },
        contentAlignment = Alignment.Center,
    ) {
        Text(
            if (selected) "✓ $label" else label,
            style = MaterialTheme.typography.labelMedium,
            color = if (selected && enabled) chrome.surface0 else ink,
            modifier = Modifier
                .clip(shape)
                .then(
                    if (selected) {
                        Modifier.background(ink)
                    } else {
                        Modifier.border(1.dp, ink.copy(alpha = 0.6f), shape)
                    },
                )
                .padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

/**
 * "Why was it wrong?" - the compact Wrong sheet (Wave 10, the owner's choice
 * of 2026-11-07: "Mark + why + save my correction").
 *
 * Opened from [MessageMenu] when Wrong is tapped on an answer that is not
 * already wrong; it replaces the menu's own content in the same [Dialog] (the
 * swap [HomeMoreMenu] uses for its Modes sub-sheet), so there is still ONE
 * surface and ONE Back. It is dismissable and sends NOTHING until one of its
 * two submit controls is tapped:
 *
 *  - five reason chips - the owner's own list, word for word
 *    ([FeedbackReason]);
 *  - an optional, one-line "What should I have said?" box, capped at the PC's
 *    500 characters while typed and again in the body;
 *  - **Just mark it wrong**, which sends today's body, unchanged;
 *  - **Send**, which sends the same route with the chosen reason and/or
 *    correction.
 *
 * Both submit paths go through the ONE pure function [WrongFeedback.request];
 * CANCEL goes through it too and comes back [WrongFeedback.Request.Nothing],
 * so no dismiss-shaped path can send anything. The PC's own answer is shown
 * as the receipt, word for word, with its fixed fallback only when an older
 * PC sends none ([WrongFeedback.receiptWords]). A mark never changes memory,
 * raises no approval here and approves nothing: if the PC queues ONE card
 * about it, that card is answered on the PC (the sheet says so through the
 * PC's own `said` or its own fixed line).
 */
@Composable
private fun WrongFeedbackSheet(
    turnId: String,
    canMark: Boolean,
    /** Q2.1: the PC's saved why, when this sheet was opened from one. */
    initial: WrongFeedback.Draft? = null,
    onClose: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reason by remember(turnId) { mutableStateOf(initial?.reason) }
    var correction by remember(turnId) { mutableStateOf(initial?.correction ?: "") }
    // True once the owner has touched the why; a late GET then cannot write
    // over their choice.
    var edited by remember(turnId) { mutableStateOf(false) }
    var sending by remember(turnId) { mutableStateOf(false) }
    var receipt by remember(turnId) { mutableStateOf<MarkReceipt?>(null) }
    var problem by remember(turnId) { mutableStateOf<String?>(null) }
    // Q2.1: a re-shown answer's sheet starts from what the PC saved. The read
    // is quiet and read-only; an older PC's 404 leaves the sheet empty.
    val savedDetails by com.jarvis.client.JarvisRuntime.answerMarkDetails.collectAsState()
    LaunchedEffect(turnId) {
        com.jarvis.client.JarvisRuntime.syncAnswerMarkDetached(turnId)
    }
    val savedFor = savedDetails?.takeIf { it.turnId == turnId }
    LaunchedEffect(savedFor, edited) {
        if (!edited && receipt == null && reason == null && correction.isEmpty() &&
            savedFor != null
        ) {
            val draft = WrongFeedback.prefill(savedFor)
            reason = draft.reason
            correction = draft.correction
        }
    }

    // The ONE place a control becomes a request, and a request becomes a send.
    // `WrongFeedback.request` decides, so the screen holds no second copy of
    // "what may be sent": a dismiss is Nothing, a dead link is Nothing, and
    // only its Send bodies reach the runtime below.
    fun act(tap: WrongFeedback.Tap) {
        val request = WrongFeedback.request(
            tap,
            turnId,
            WrongFeedback.Draft(reason = reason, correction = correction),
            canSend = canMark,
        )
        when (request) {
            WrongFeedback.Request.Nothing -> if (tap == WrongFeedback.Tap.CANCEL) onClose()
            is WrongFeedback.Request.Send -> {
                if (sending || receipt != null) return
                sending = true
                problem = null
                scope.launch {
                    when (val result = com.jarvis.client.JarvisRuntime.markWrong(turnId, request.body)) {
                        is com.jarvis.client.net.ApiResult.Ok -> receipt = result.value
                        is com.jarvis.client.net.ApiResult.Failed ->
                            problem = com.jarvis.client.JarvisRuntime.noticeFor(result.error)
                    }
                    sending = false
                }
            }
        }
    }

    Column(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text(
            WrongFeedback.TITLE,
            style = MaterialTheme.typography.titleMedium,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Gap(4)
        Text(
            WrongFeedback.SUBTITLE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        Gap(8)
        Rule()
        Gap(4)

        Text(
            WrongFeedback.WHY,
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
        )
        Gap(6)
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            for (option in FeedbackReason.values()) {
                OptionChip(
                    label = option.label,
                    isSelected = reason == option,
                    enabled = !sending && receipt == null,
                ) {
                    reason = WrongFeedback.toggle(reason, option)
                    edited = true
                }
            }
        }
        Gap(12)

        // ONE line, the owner's own words: capped as it is typed, so the
        // counter and the body can never disagree.
        TextInput(
            value = correction,
            onValueChange = {
                correction = WrongFeedback.cap(it)
                edited = true
            },
            label = WrongFeedback.CORRECTION_LABEL,
            placeholder = WrongFeedback.CORRECTION_HINT,
            supportingText = WrongFeedback.remainingLabel(correction),
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
        )

        val said = WrongFeedback.receiptWords(receipt)
        if (said != null) {
            Gap(8)
            Text(
                said,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textHi,
                modifier = Modifier.liveStatus(),
            )
        }
        if (problem != null) {
            Gap(4)
            Text(
                problem.orEmpty(),
                style = MaterialTheme.typography.labelSmall,
                color = chrome.badInk,
                modifier = Modifier.liveStatus(),
            )
        }
        if (!canMark && receipt == null) {
            Gap(4)
            Text(
                WrongFeedback.OFFLINE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }

        Gap(8)
        Rule()
        Gap(4)
        if (receipt != null) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                Quiet(WrongFeedback.CLOSE, color = chrome.textMid, onClick = onClose)
            }
        } else {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Quiet(
                    WrongFeedback.CANCEL,
                    color = chrome.textMid,
                    onClick = { act(WrongFeedback.Tap.CANCEL) },
                )
                Spacer(Modifier.weight(1f))
                Quiet(
                    WrongFeedback.JUST_WRONG,
                    color = chrome.textHi,
                    enabled = canMark && !sending,
                    onClick = { act(WrongFeedback.Tap.JUST_WRONG) },
                )
                Spacer(Modifier.width(8.dp))
                Primary(
                    WrongFeedback.SUBMIT,
                    enabled = canMark && !sending,
                    busy = sending,
                    onClick = { act(WrongFeedback.Tap.SUBMIT) },
                )
            }
        }
    }
}

/**
 * The line under either typing box when the words asked for the answer's menu
 * and there is no finished answer to open one for (2026-11-02).
 *
 * Said in this screen's own words, not Atlas's and not the PC's: nothing was
 * sent, so the PC has nothing to say about it and no answer is invented. One
 * composable for the chat's box and the full-screen face bar's, so the two
 * cannot word it differently.
 */
@Composable
private fun AnswerMenuLine(line: String, onDismiss: () -> Unit) {
    val chrome = LocalChrome.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(
            line,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
            modifier = Modifier.weight(1f).liveStatus(),
        )
        Quiet(
            "Dismiss",
            color = chrome.textLo,
            modifier = Modifier.semantics {
                contentDescription = "Dismiss this line about the answer menu"
            },
            onClick = onDismiss,
        )
    }
}

/**
 * "Pick up where we left off" (2026-12-12): one line and two quiet taps.
 * "Pick up" reopens the last chat; "Not now" hides the line for that chat.
 * Nothing happens unless one is tapped.
 */
@Composable
private fun PickUpLine(offer: com.jarvis.client.net.PickUp.Offer, actions: HomeActions) {
    val chrome = LocalChrome.current
    Row(
        Modifier.fillMaxWidth().padding(bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            offer.words,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
            modifier = Modifier.weight(1f).liveStatus(),
        )
        Quiet(
            com.jarvis.client.net.PickUp.OPEN,
            color = chrome.textMid,
            modifier = Modifier.semantics { contentDescription = "Pick up your last chat" },
            onClick = { actions.onPickUp(offer.id) },
        )
        Quiet(
            com.jarvis.client.net.PickUp.NOT_NOW,
            color = chrome.textLo,
            modifier = Modifier.semantics { contentDescription = "Not now: hide the offer to pick up your last chat" },
            onClick = actions.onDismissPickUp,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Composer(
    state: HomeState,
    draft: () -> String,
    actions: HomeActions,
    micLevel: State<Float>,
    onOpenMore: () -> Unit,
    coachTick: Int,
    /**
     * Open the answer on screen's own menu - what the chevron opens. Called
     * when the typed words ask for it (see [com.jarvis.client.net.AnswerMenuAsk]).
     */
    onOpenAnswerMenu: () -> Unit = {},
    /**
     * Is there a FINISHED answer on screen? The same test that draws the
     * chevron: words, and nothing still streaming.
     */
    hasFinishedAnswer: () -> Boolean = { false },
    /** The writing tool picked in More, and whether it still has to be started. */
    chatTool: com.jarvis.client.ui.parts.ChatTool? = null,
    chatToolFresh: Boolean = false,
    onChatToolStarted: () -> Unit = {},
    onChatToolClose: () -> Unit = {},
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val radii = LocalRadii.current
    // The one snapshot read of the draft in the whole screen, so a keystroke
    // recomposes this composable and nothing above it.
    val text = draft()
    // A picture still being prepared is not attached yet: sending now would
    // send the words without the photo and leave the photo to ride the NEXT
    // question (2026-10-24). The Photo button already refuses during that
    // window; Send and the keyboard's Send action did not. A document being
    // read is the same window, and the same rule (2026-10-29).
    val canSend = (text.isNotBlank() || state.sharedLine != null) &&
        (state.link == LinkState.CONNECTED || state.phoneOnly ||
            com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink(false, state.phoneFallbackReady) ||
            com.jarvis.client.offline.PcWaitRules.sendsWithoutLink(linkUp = false, keepOn = state.pcWaitKeepOn) ||
            com.jarvis.client.localai.PhoneLocalCommands.matches(text)) &&
        !state.pictureBusy && !state.attachBusy
    // Said here - this screen's own words, not Atlas's bubble and not the
    // PC's sentence - when the words asked for the answer's menu and there
    // was no finished answer to open one for. Nothing was sent, so the PC has
    // nothing to say about it, and no answer is invented.
    var askLine by remember { mutableStateOf<String?>(null) }
    // Atlas is answering, or the waiting list is handing over its next message:
    // a new message waits in line instead of going out beside it.
    val busy = state.streaming || state.followUps.running
    val canQueue = busy && canSend
    // While a plan task runs, the button sends the words now, as a side
    // question, instead of putting them in line - and says so. The same
    // decision MainActivity makes when it is pressed
    // (SideQuestions.shouldAskOnTheSide), read from the same two flows.
    val taskProgressNow by com.jarvis.client.JarvisRuntime.taskProgress.collectAsState()
    val sideItems by com.jarvis.client.JarvisRuntime.sideQuestions.items.collectAsState()
    val queueLabel = if (
        com.jarvis.client.net.SideQuestions.shouldAskOnTheSide(
            streaming = state.streaming,
            taskRunning = taskProgressNow.taskRunning,
            sideInFlight = sideItems.any { it.phase == com.jarvis.client.net.SideQuestions.Phase.ASKING },
        )
    ) {
        com.jarvis.client.net.SideQuestions.BUTTON
    } else {
        "Queue"
    }
    // THE one send path. The Send button, the keyboard's Send key and the
    // prompt coach's "Send mine" all come through here, so the words below
    // cannot be sent to the PC by one of them and not the others.
    fun sendNow() {
        // The owner's own sentence about this phone's remembered-answers switch
        // (2026-11-07: "stop reading remembered answers out loud" / "read
        // everything out loud" / the state question): answered BY THE PHONE,
        // because the switch is this phone's own preference - so nothing is
        // sent, and a model answer can never toggle it. The same parser answers
        // the sentence when it is spoken instead of typed.
        // "update my phone": this phone's own updater, shown in the chat.
        if (com.jarvis.client.JarvisRuntime.startPhoneUpdate(text)) {
            askLine = null
            actions.onDraftChange("")
            return
        }
        // "update Atlas" with no device named: the owner's setting (2026-12-26).
        if (com.jarvis.client.JarvisRuntime.updateAtlasWords(text) != null) {
            askLine = null
            actions.onDraftChange("")
            return
        }
        com.jarvis.client.JarvisRuntime.phoneLocalCommand(text)?.let { line ->
            askLine = line
            actions.onDraftChange("")
            return
        }
        // "Open Clock and ...": a screen task (2026-12-25). Only the typed
        // words, and never while something shared or attached goes with them.
        if (state.sharedLine == null) {
            com.jarvis.client.JarvisRuntime.startScreenTask(text)?.let { line ->
                askLine = line
                actions.onDraftChange("")
                return
            }
        }
        // The decision is NOT made here any more: it is
        // [com.jarvis.client.net.AnswerMenuAsk.decide], the one function the
        // full-screen face bar's box calls too (2026-11-02). There is more than
        // one Send on this screen, and a "was this answer right?" typed in one
        // of them must never reach the PC as a question.
        when (com.jarvis.client.net.AnswerMenuAsk.decide(text, canSend, hasFinishedAnswer())) {
            com.jarvis.client.net.AnswerMenuAsk.Decision.OPEN_MENU -> {
                // The words were used up by the menu, so the box empties as it
                // does after a real send, and the menu opens.
                askLine = null
                actions.onDraftChange("")
                onOpenAnswerMenu()
            }
            com.jarvis.client.net.AnswerMenuAsk.Decision.NEEDS_ANSWER -> {
                // Nothing was sent and nothing was used up: the words stay in
                // the box to be edited, and the line says why nothing happened.
                askLine = com.jarvis.client.net.AnswerMenuAsk.NO_ANSWER
            }
            com.jarvis.client.net.AnswerMenuAsk.Decision.SEND -> {
                askLine = null
                if (busy) actions.onQueueFollowUp() else actions.onSend()
            }
            // An ordinary question that cannot go yet (a dead link, a picture
            // or document still being prepared): nothing is sent, the words
            // stay, and a line already under them stays too.
            com.jarvis.client.net.AnswerMenuAsk.Decision.HELD -> Unit
        }
    }
    // The Send button: Send while there is something to send, Stop while an
    // answer is arriving - one action, as it has always been.
    val sendPress: () -> Unit = {
        // Called, not just named: this used to say `actions.onInterrupt` with no
        // brackets, which does nothing at all.
        if (state.streaming) actions.onInterrupt() else sendNow()
    }

    Column(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .padding(horizontal = 12.dp, vertical = 10.dp),
    ) {
    // The chat bar keeps only the typing box, Send and the microphone. The
    // focus presets, Photo, Think, Coach this, Temporary chat, Earlier chats,
    // Notifications and Quick note all moved into the More menu (the owner's
    // ask of 2026-10-25), reached from the More button beside the box - and
    // since 2026-10-30 only the five most-used of them are rows there: the
    // modes are one tap deeper, and Earlier chats / Pinned messages / Presets
    // moved to History and Home's own doors.
    // The one quiet line about the chat itself (the chat audit, 2026-09-28):
    // read out by TalkBack as it appears, dismissed by a tap.
    state.chatNote?.let { line ->
        // Two lines, then "More": a long note used to crowd Home out at large text.
        var more by remember(line) { mutableStateOf(false) }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                line,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                maxLines = if (more) Int.MAX_VALUE else 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f).liveStatus(),
            )
            if (line.length > 110) {
                Quiet(if (more) "Less" else "More", color = chrome.textLo, onClick = { more = !more })
            }
            Quiet(
                "Dismiss",
                color = chrome.textLo,
                modifier = Modifier.semantics { contentDescription = "Dismiss this note about the chat" },
                onClick = actions.onDismissChatNote,
            )
        }
    }
    // Whether the keyboard is up: things below are shorter or put away then.
    val stripIme = WindowInsets.ime
    val stripDensity = LocalDensity.current
    val typing by remember(stripIme, stripDensity) {
        derivedStateOf { stripIme.getBottom(stripDensity) > 0 }
    }
    // "How full is this chat" (2026-12-13, net/ChatFullness.kt): one quiet
    // line, counted from this phone's own history, and near the end a way to
    // start fresh carrying a short summary.
    // Put away while typing, unless it is offering the fresh start.
    if (!typing || state.freshSummary) state.chatFullness?.let { line ->
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                line,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
                modifier = Modifier.weight(1f),
            )
            if (state.freshSummary) {
                Quiet(com.jarvis.client.net.ChatFullness.BUTTON, color = chrome.textMid, onClick = actions.onFreshSummary)
            }
        }
    }
    // A temporary chat still says so while it is on - the marker for the
    // whole chat (the owner's decision, 2026-09-28). Starting or ending it
    // moved into the More menu on 2026-10-25, and one tap deeper behind the
    // "Modes" row on 2026-10-30; the marker never moved.
    if (state.temporary) {
        TemporaryChatMarker(empty = state.lastUserText == null && state.conversationTurns == 0)
    }
    // A project chat says so while it is on (net/ChatProject.kt).
    state.projectChat?.let { ProjectChatMarker(it) }
    com.jarvis.client.ui.parts.FollowUpList(
        state = state.followUps,
        boxIsEmpty = text.isBlank(),
        onEdit = actions.onEditQueued,
        onRemove = actions.onRemoveQueued,
        onSendNext = actions.onSendNextQueued,
        onSendNow = actions.onSendNowQueued,
    )
    // Questions asked on the side while a task runs (net/SideQuestions.kt):
    // each with its answer, marked "Side question", never part of the chat.
    com.jarvis.client.ui.parts.SideQuestionList()
    com.jarvis.client.ui.parts.KeptForPcList(
        state = state.pcWait,
        canSend = state.link == LinkState.CONNECTED && !state.stale && !busy,
        isStale = { com.jarvis.client.offline.PcWaitList.isStale(it, System.currentTimeMillis()) },
        onSend = actions.onSendKept,
        onRemove = actions.onRemoveKept,
    )
    // Notes, reminders and phone chats going to the PC, and what synced.
    com.jarvis.client.ui.parts.PhoneSyncPlate(
        canSend = state.link == LinkState.CONNECTED && !state.stale,
    )
    state.phoneOffer?.let {
        com.jarvis.client.ui.parts.PhoneOfferCard(it, actions.onConfirmPhoneOffer, actions.onDeclinePhoneOffer)
    }
    // Choosing, downloading or testing the phone's model (phonemodel/).
    val phoneModelCard by com.jarvis.client.JarvisRuntime.phoneModelCard.collectAsState()
    phoneModelCard?.let { com.jarvis.client.ui.parts.PhoneModelCardView(it) }
    // Atlas offers a project when the words name one (net/ProjectOffer.kt).
    state.projectOffer?.let {
        ProjectOfferCard(it, actions.onAcceptProjectOffer, actions.onDeclineProjectOffer)
    }
    // Atlas offers a reminder when the owner promised something (net/PromiseOffer.kt).
    state.promiseOffer?.let {
        PromiseOfferCard(it, actions.onAcceptPromiseOffer, actions.onDeclinePromiseOffer)
    }
    // The one thing Atlas brings up by itself, at a pause (net/Offers.kt).
    OfferCard(typing = text.isNotBlank(), dots = state.tabDots.isNotEmpty())
    // The free cloud asks first, every question (cloud/PhoneCloud.kt).
    val cloudAsk by com.jarvis.client.cloud.PhoneCloudAndroid.ask.collectAsState()
    cloudAsk?.let { CloudAskCard(it) }
    VoiceStrips(state, actions)
    // With the keyboard up the staged strips are one short line (field test
    // 2026-12-24 round 3: they hid the typing box and Send).
    // A picture waiting to go with the next question. Remove drops it.
    if (state.pictureBusy) {
        VoiceStrip("Preparing the picture…", tone = chrome.textMid)
    } else if (state.pictureLine != null) {
        // The owner's own photo, waiting for the next question - so its action
        // is Remove, not the Dismiss a notice gets (2026-11-02).
        VoiceStrip(
            com.jarvis.client.net.StagedLine.shown(state.pictureLine, typing),
            tone = chrome.textMid,
            onDismiss = actions.onRemovePicture,
            dismissLabel = com.jarvis.client.net.StagedLine.REMOVE,
        )
        // "Photo to reminder": the PC reads the dates in it and proposes.
        Quiet(
            if (state.photoFinding) {
                com.jarvis.client.net.PhotoReminder.READING
            } else {
                com.jarvis.client.net.PhotoReminder.FIND_LABEL
            },
            enabled = !state.photoFinding && state.link == LinkState.CONNECTED,
            onClick = actions.onFindDateInPicture,
        )
    }
    // A document waiting to go with the next question. Remove drops it, and
    // its bytes with it - nothing was written anywhere to drop.
    if (state.attachBusy) {
        VoiceStrip("Reading the file…", tone = chrome.textMid)
    } else if (state.attachLine != null) {
        // The owner's own file, waiting for the next question: Remove, not
        // Dismiss (2026-11-02).
        VoiceStrip(
            com.jarvis.client.net.StagedLine.shown(state.attachLine, typing),
            tone = chrome.textMid,
            onDismiss = actions.onRemoveAttach,
            dismissLabel = com.jarvis.client.net.StagedLine.REMOVE,
        )
    }
    // Text shared from another app: sent as its own message, before what is
    // typed, never mixed into it. Dismiss drops it.
    if (state.sharedLine != null) {
        VoiceStrip(state.sharedLine, tone = chrome.textMid, onDismiss = actions.onDropShared)
    }
    // A look at this phone's screen ("Look at this", the assistant gesture):
    // held in memory for two minutes of questions; the words are labelled
    // outside text on the PC. Dismiss forgets it.
    if (state.lookLine != null) {
        VoiceStrip(state.lookLine, tone = chrome.textMid, onDismiss = actions.onForgetLook)
        state.lookSeen?.let { com.jarvis.client.ui.parts.ScreenOutlineCard(it) }
    }
    // A `#log` / `#obs` / `#joplin` line is filed, not asked - said while it
    // is typed, as the desktop's chip beside its prompt does.
    NoteCapture.chip(text, state.noteTargets)?.let { VoiceStrip(it, tone = chrome.textMid) }
    // "Coach this" (docs/PROMPT-COACH-DESIGN.md, docs/JARVIS-API.md section
    // 119): above the box it coaches, so the advice panel opens between the
    // button and the words it is about. Off - the default - it draws nothing
    // at all, and a PC with no coach route says so instead of offering a
    // button that would 404.
    PromptCoachBar(
        draft = draft,
        view = state.promptCoach,
        thread = state.thread,
        link = state.link,
        shared = state.sharedLine != null,
        streaming = state.streaming,
        // The "Coach this" button itself moved into the More menu (the
        // owner's ask of 2026-10-25), then into the "Modes" sub-sheet
        // (2026-10-30). The bar is still the one place the advice panel and
        // the PC's own missing-route line can be drawn, so it stays - with no
        // button - and the Modes sheet's Coach this entry bumps `request` to
        // run the same ask.
        showButton = false,
        request = coachTick,
        // "Send mine": exactly the words in the box, down the chat's own path
        // - and through the one send action above, so a typed menu request is
        // answered here too. Nothing is sent unless one of these is pressed.
        sendMine = { sendNow() },
        // "Send the suggestion": into the box first, then sent - so the owner
        // sees the words that went, and the box is empty afterwards exactly as
        // after an ordinary Send.
        sendSuggestion = { suggestion ->
            actions.onCoachDraft(suggestion)
            actions.onSend()
        },
        // A fix chip: his words STAY, one clarification is added after them,
        // and NOTHING is sent - he reads the joined question and presses Send
        // himself. The rule is the desktop's own (`withClarification` in
        // prompt-coach-panel.js): one name, two apps. "Send the suggestion"
        // above is the only control that replaces the box.
        onAddFix = { fix ->
            val said = draft().trimEnd()
            val joined = com.jarvis.client.net.PromptCoach.withClarification(said, fix)
            if (joined != said) actions.onCoachDraft(joined)
        },
    )
    // An empty chat, with nothing at all said yet: where the old chats went and
    // where a new one starts, said once, above the box (the owner's questions of
    // 2026-10-27: "where can i find old jarvis chats? and how do i open new
    // ones?"). Only while there is nothing else on Home to read - no question,
    // no conversation, no answer arriving and no note - so it disappears for
    // good the moment there is a chat to look at.
    if (state.lastUserText == null && state.conversationTurns == 0 && !state.streaming &&
        state.chatNote == null && com.jarvis.client.net.ScreenFit.showStarterLines(
            state.pending.size,
            LocalConfiguration.current.screenHeightDp,
        )
    ) {
        val showHint = rememberSaveable {
            val settings = com.jarvis.client.JarvisRuntime.settings
            !settings.hintSeen("empty_chat").also { settings.markHintSeen("empty_chat") }
        }
        if (showHint) {
            Text(
                MoreMenuWords.EMPTY_HINT,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
                modifier = Modifier.padding(bottom = 6.dp),
            )
        }
        // Not while something is running or waiting for the owner.
        if (state.pending.isEmpty() && state.activity == Activity.IDLE) {
                state.pickUp?.let { offer -> PickUpLine(offer, actions) }
        }
    }
    // "Was this answer right?" with no finished answer on screen to open a
    // menu for: said here, right above the box the words are in, rather than
    // in an Atlas bubble or as the PC's sentence (nothing was sent, so the PC
    // said nothing). Dismissible, read out as it appears, and the very same
    // line the full-screen face bar shows ([AnswerMenuLine]).
    askLine?.let { line ->
        AnswerMenuLine(line, onDismiss = { askLine = null })
        Spacer(Modifier.height(6.dp))
    }
    // Hands-free (the owner's request, 2026-11-04): while a card's answer
    // window is open the MICROPHONE IS NOT FREE, so the talk button is drawn
    // greyed and the line below the box says why. Without this the owner would
    // tap the mic, start a second recorder over the window, and neither would
    // hear a clean "confirm".
    val handsfreeNow by com.jarvis.client.JarvisRuntime.handsfreeNow.collectAsState()
    // While Atlas answers, the words in the box can wait in line. Queue is on
    // its own line: beside Stop and the microphone it squeezed the box to a few
    // letters wide (phone field test, 2026-12-24).
    if (state.streaming && canQueue) {
        Row(
            Modifier.fillMaxWidth().padding(bottom = 8.dp),
            horizontalArrangement = Arrangement.End,
        ) {
            Box(
                Modifier
                    .height(48.dp)
                    .clip(radii.controlShape)
                    .background(accent)
                    .pressable(enabled = true, onClick = { sendNow() })
                    .padding(horizontal = 14.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(queueLabel, style = MaterialTheme.typography.labelLarge, color = chrome.surface0)
            }
        }
    }
    // "/" lists shortcuts; a tap fills the box and sends nothing.
    val shortcuts = com.jarvis.client.ui.parts.SlashCommands.matches(text)
    if (shortcuts.isNotEmpty()) {
        FlowRow(
            Modifier.fillMaxWidth().padding(bottom = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            for (shortcut in shortcuts) {
                com.jarvis.client.ui.parts.Secondary("${shortcut.command}  ${shortcut.label}") {
                    actions.onDraftChange(shortcut.text)
                }
            }
        }
    }
    Row(
        Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Bottom,
    ) {
        // Everything else that used to be a key in this row (Photo, Think,
        // Notifications, the preset chip, the temporary-chat controls) is in
        // the shared More menu now. This row is the owner's ask of
        // 2026-10-25: the typing box, Send and the microphone - plus the one
        // button that opens the rest.
        Quiet(
            MoreMenuWords.MORE,
            color = chrome.textMid,
            modifier = Modifier.semantics {
                contentDescription = "More chat controls, modes and tools"
            },
            onClick = onOpenMore,
        )
        Spacer(Modifier.width(8.dp))
        // BasicTextField rather than OutlinedTextField: the Material one brings
        // its own container, its own 56dp minimum, its own label animation and
        // its own notched outline, none of which belong in a design made of
        // flat plates and hairlines.
        Box(
            Modifier
                .weight(1f)
                .facePerch()
                .clip(radii.controlShape)
                .background(chrome.surface2)
                .padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            if (text.isEmpty()) {
                Text(
                    "Ask Atlas",
                    style = MaterialTheme.typography.bodyLarge,
                    color = chrome.textLo,
                )
            }
            BasicTextField(
                value = text,
                onValueChange = actions.onDraftChange,
                textStyle = LocalTextStyle.current.merge(
                    MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
                ),
                cursorBrush = SolidColor(accent),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                // The keyboard showed a Send key that did nothing: ImeAction
                // only chooses the key's label, and without this the press is
                // swallowed. The same guard as the button (inside sendNow),
                // and the same action - so a typed menu request cannot slip
                // out from the keyboard either.
                keyboardActions = KeyboardActions(onSend = { sendNow() }),
                maxLines = 5,
                modifier = Modifier.fillMaxWidth().voiceTypable(),
            )
        }
        Spacer(Modifier.width(10.dp))
        Box(
            Modifier
                .height(48.dp)
                // A small copy of the face curls round it while there is
                // something to send. A picture: it takes no touch.
                .sendPet(
                    face = state.face,
                    words = text,
                    sending = state.streaming,
                    quiet = state.faceSerious || state.faceOffline || state.attention.pending > 0 ||
                        state.faceState == FaceState.APPROVAL || state.faceState == FaceState.ERROR,
                    still = state.stillAnimal || state.calmMotion,
                )
                .clip(radii.controlShape)
                .background(
                    when {
                        state.streaming -> chrome.badInk.copy(alpha = 0.16f)
                        canSend -> accent
                        else -> chrome.surface2
                    },
                )
                .pressable(
                    enabled = state.streaming || canSend,
                    onClick = sendPress,
                )
                .padding(horizontal = 18.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                // Interrupt is the same button, because it is the same action's
                // other half: cancelling the HTTP call is what stops generation.
                if (state.streaming) "Stop" else "Send",
                style = MaterialTheme.typography.labelLarge,
                color = when {
                    state.streaming -> chrome.badInk
                    canSend -> chrome.surface0
                    else -> chrome.textLo
                },
            )
        }
        if (state.voiceOffered) {
            Spacer(Modifier.width(8.dp))
            VoiceButton(
                // A press that would stop the reply being spoken keeps the
                // button usable while the answer streams (the owner's ask of
                // 2026-11-13, "Stop speaking when I press the mic"). Without
                // it the greyed button made the press impossible, which was
                // half of what the owner was reporting.
                enabled = (state.link == LinkState.CONNECTED || state.phoneHearsAway) && !handsfreeNow.listening &&
                    (!state.streaming || state.micPressWorksWhileBusy()),
                capturing = state.voicePhase == VoiceSession.Phase.CAPTURING || state.queueRecording,
                micLevel = micLevel,
                onBegin = actions.onVoiceBegin,
                onHoldStarted = actions.onVoiceHoldStarted,
                onRelease = actions.onVoiceRelease,
                onCancel = actions.onVoiceCancel,
            )
        }
    }
    // Only the microphone is under the box (the owner, 2026-12-31). Dictate,
    // Voice draft and Tidy up are picked in More and then appear here; each
    // writes into the box and sends nothing. Recorded voice-draft pieces stay
    // on screen until they are written down or removed.
    val draftPieces by com.jarvis.client.JarvisRuntime.voiceDraft.state.collectAsState()
    val hasDraft = draftPieces.pieces.isNotEmpty()
    LaunchedEffect(state.streaming) { if (state.streaming) onChatToolClose() }
    if (state.voiceOffered && !handsfreeNow.listening && !state.streaming && (chatTool != null || hasDraft)) {
        var heardWords by remember { mutableStateOf<com.jarvis.client.voice.Dictated.Words?>(null) }
        var tidyAsk by remember { mutableStateOf<com.jarvis.client.ui.parts.TidyAsk?>(null) }
        val addWords: (String) -> Unit = {
            actions.onDraftChange(com.jarvis.client.ui.parts.DictateWords.join(draft(), it))
        }
        LaunchedEffect(chatTool, chatToolFresh) {
            if (chatToolFresh && chatTool == com.jarvis.client.ui.parts.ChatTool.TIDY) {
                tidyAsk = com.jarvis.client.ui.parts.TidyAsk(null)
                onChatToolStarted()
            }
        }
        FlowRow(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (chatTool == com.jarvis.client.ui.parts.ChatTool.DICTATE) {
                com.jarvis.client.ui.parts.DictateButton(
                    onWords = addWords,
                    onHeard = { heardWords = it },
                    onCommand = { tidyAsk = com.jarvis.client.ui.parts.TidyAsk(it) },
                    startNow = chatToolFresh,
                    onStarted = onChatToolStarted,
                )
            }
            if (chatTool == com.jarvis.client.ui.parts.ChatTool.VOICE_DRAFT || hasDraft) {
                com.jarvis.client.ui.parts.VoiceDraftBar(
                    onWords = addWords,
                    onHeard = { heardWords = it },
                    onCommand = { tidyAsk = com.jarvis.client.ui.parts.TidyAsk(it) },
                    startOpen = true,
                )
            }
            if (chatTool == com.jarvis.client.ui.parts.ChatTool.TIDY || tidyAsk != null) {
                com.jarvis.client.ui.parts.TidyBar(text, actions.onDraftChange, ask = tidyAsk)
            }
            if (chatTool != null) {
                Quiet("Close", color = chrome.textLo, onClick = onChatToolClose)
            }
        }
        com.jarvis.client.ui.parts.HeardWordsStrip(heardWords, text, actions.onDraftChange)
    }
    // The talk button's own state while a hands-free answer window is open:
    // the words are the shared constant, so the button, the notification and
    // the Settings row cannot describe the same window differently.
    if (handsfreeNow.listening) {
        Gap(6)
        Text(
            com.jarvis.client.net.Handsfree.LISTENING,
            style = MaterialTheme.typography.labelMedium,
            color = chrome.warnInk,
            modifier = Modifier.semantics {
                liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite
            },
        )
    }
    // Why Send is greyed, while the link is down (feature sweep on the
    // owner's phone, 2026-10-10). It said nothing at all before: the owner
    // typed a message, pressed Send and nothing happened, with no sentence
    // anywhere naming the link as the reason. The runtime's own blocker cannot
    // cover this one - a disabled button never reaches it. It is the line
    // every other plate already shows under a control it has greyed for the
    // link (this screen's own PhoneWatchStartPlate, just above), and only
    // while the link is down: an empty box on a live link is not a fault.
    com.jarvis.client.LinkWords.composerHeldLine(state.link)?.takeUnless { state.phoneOnly }?.let { waiting ->
        Text(
            if (state.phoneFallbackReady) {
                com.jarvis.client.localai.PhoneFallbackWords.HELD_LINE
            } else {
                waiting
            },
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
            modifier = Modifier.padding(top = 6.dp).liveStatus(),
        )
    }
    // Why the MICROPHONE cannot start a clip, said in the same place and for
    // the same reason (the owner's report of 2026-10-13: "the mic button ...
    // doesnt work if i tap it or hold it down"). The talk button is greyed on
    // the link or while an answer streams, and on a phone that has not allowed
    // the microphone; a greyed button never reaches the runtime's blocker, so
    // without this line every one of those is silence.
    //
    // Shown only when the link line above is not already the answer: the two
    // lines would otherwise say the same thing twice under one row, and the
    // link is the reason the owner sees most often.
    if (com.jarvis.client.LinkWords.composerHeldLine(state.link) == null || state.phoneOnly) {
        com.jarvis.client.MicWords.heldLine(
            link = state.link,
            streaming = state.streaming,
            micAllowed = state.micAllowed,
            voiceOffered = state.voiceOffered,
            // A press that stops the reply being spoken is not "Atlas is
            // answering" - the line would name a reason that no longer holds.
            bargeIn = state.micPressWorksWhileBusy(),
            hearsOnPhone = state.phoneHearsAway,
        )?.let { why ->
            Text(
                why,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
                modifier = Modifier.padding(top = 6.dp).liveStatus(),
            )
        }
    }
    }
}

/**
 * What a voice turn is doing, what the desktop heard, and why it refused -
 * shared by the composer and Full screen's [VoiceBar], so the two can never
 * disagree about a turn in progress.
 */
@Composable
private fun VoiceStrips(state: HomeState, actions: HomeActions) {
    val chrome = LocalChrome.current
    when (state.voicePhase) {
        VoiceSession.Phase.CAPTURING ->
            VoiceStrip("Listening — tap or release to send, slide up to cancel")
        VoiceSession.Phase.VERIFYING ->
            // The PC has the clip. Since 2026-11-02 this phase covers the
            // phone's mic press too, which is NOT voice-checked (the owner's
            // request: a short verbal message should not be "confirmed"); the
            // line is shared with "hey Atlas" and Live, which are checked, so
            // it says only what the PC is doing. MicWords.WAITING has the whole
            // reason.
            VoiceStrip(com.jarvis.client.MicWords.WAITING)
        // "Waking up the model…" (or "Waiting for your approval…") when the PC
        // says so in the answer's stream - the chat's own wait words - rather
        // than a bare "Thinking…" through a 10-20 second model load.
        VoiceSession.Phase.THINKING -> VoiceStrip(state.chatWaiting ?: "Thinking…")
        VoiceSession.Phase.SPEAKING -> VoiceStrip("Speaking")
        VoiceSession.Phase.OFF -> Unit
    }
    if (state.transcript != null && state.voicePhase != VoiceSession.Phase.CAPTURING) {
        VoiceStrip("“${state.transcript}”", tone = chrome.textMid)
    }
    if (state.voiceNotice != null) {
        VoiceStrip(state.voiceNotice, tone = chrome.warnInk, onDismiss = actions.onDismissVoiceNotice)
    }
}

/**
 * Full screen's bottom edge: what the voice turn is doing, the start of the
 * last answer, and the microphone - centred, and the one big control here.
 *
 * Notices still show. A refusal or an error said only in the chat would be
 * said to nobody while the chat is out of the way.
 *
 * Its small typing box decides what Send means through the SAME function the
 * chat's box does ([com.jarvis.client.net.AnswerMenuAsk.decide]), so "was this
 * answer right?" typed here opens the answer's menu instead of being sent
 * (2026-11-02).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun VoiceBar(
    state: HomeState,
    actions: HomeActions,
    reply: () -> String,
    draft: () -> String,
    micLevel: State<Float>,
    onShowChat: () -> Unit,
    onOpenMore: () -> Unit,
    onTypedSend: () -> Unit,
    /**
     * Open the answer on screen's own menu - what the chat's chevron opens.
     * Called when the typed words ask for it (see
     * [com.jarvis.client.net.AnswerMenuAsk]).
     */
    onOpenAnswerMenu: () -> Unit = {},
    /**
     * Is there a FINISHED answer on screen? The same test that draws the
     * chevron, handed in by the caller so both boxes decide identically.
     */
    hasFinishedAnswer: () -> Boolean = { false },
) {
    val chrome = LocalChrome.current
    // The one snapshot read of the draft in this bar, the same way [Composer]
    // makes it: a keystroke recomposes the bar and nothing above it.
    val text = draft()
    // [Composer]'s own canSend rule, plus the one thing full screen needs and
    // the composer does not: while an answer arrives, a tap must send nothing.
    // (The composer's Send button BECOMES Stop there; here Stop is its own
    // control, so the typing box has to refuse by itself.)
    val canSend = (text.isNotBlank() || state.sharedLine != null) &&
        (state.link == LinkState.CONNECTED || state.phoneOnly ||
            com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink(false, state.phoneFallbackReady) ||
            com.jarvis.client.offline.PcWaitRules.sendsWithoutLink(linkUp = false, keepOn = state.pcWaitKeepOn) ||
            com.jarvis.client.localai.PhoneLocalCommands.matches(text)) &&
        !state.pictureBusy && !state.attachBusy &&
        !state.streaming
    // The line [AnswerMenuLine] shows when the words asked for the answer's
    // menu and there is no finished answer to open one for. This bar has no
    // room for a second composer, so the line sits above its own row.
    var askLine by remember { mutableStateOf<String?>(null) }
    // THE one send path in this bar: the keyboard's Send key and the box's own
    // send action both come through here, and the DECISION is
    // [com.jarvis.client.net.AnswerMenuAsk.decide] - the same function the
    // chat's box calls, so neither can send a menu request as a question
    // (2026-11-02). Nothing is cleared here on a plain send on purpose -
    // `actions.onSend()` reads the words and empties the box exactly as the
    // composer's Send does, and leaves them there when nothing was sent (a
    // note the PC refused, a picture it would not take).
    fun sendTyped() {
        // "update my phone": this phone's own updater; the chat shows progress.
        if (com.jarvis.client.JarvisRuntime.startPhoneUpdate(text)) {
            askLine = "Checking for a newer version. Progress shows in the chat."
            actions.onDraftChange("")
            return
        }
        // "update Atlas" with no device named: the owner's setting (2026-12-26).
        com.jarvis.client.JarvisRuntime.updateAtlasWords(text)?.let { line ->
            askLine = line
            actions.onDraftChange("")
            return
        }
        // The phone's own remembered-answers switch (2026-11-07): answered
        // here, nothing sent, so the model never sees the sentence and can never
        // toggle it. Same parser as the chat box's Send.
        com.jarvis.client.JarvisRuntime.phoneLocalCommand(text)?.let { line ->
            askLine = line
            actions.onDraftChange("")
            return
        }
        if (state.sharedLine == null) {
            com.jarvis.client.JarvisRuntime.startScreenTask(text)?.let { line ->
                askLine = line
                actions.onDraftChange("")
                return
            }
        }
        when (com.jarvis.client.net.AnswerMenuAsk.decide(text, canSend, hasFinishedAnswer())) {
            com.jarvis.client.net.AnswerMenuAsk.Decision.OPEN_MENU -> {
                askLine = null
                actions.onDraftChange("")
                onOpenAnswerMenu()
            }
            com.jarvis.client.net.AnswerMenuAsk.Decision.NEEDS_ANSWER ->
                askLine = com.jarvis.client.net.AnswerMenuAsk.NO_ANSWER
            com.jarvis.client.net.AnswerMenuAsk.Decision.SEND -> {
                askLine = null
                actions.onSend()
                // The chat opens for the whole thread: since 2026-11-06 the
                // answer box above this bar scrolls the answer itself, but
                // earlier turns and the answer's menu are the chat's.
                onTypedSend()
            }
            com.jarvis.client.net.AnswerMenuAsk.Decision.HELD -> Unit
        }
    }
    Column(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .padding(horizontal = 12.dp, vertical = 10.dp),
    ) {
        if (state.notice != null || state.versionNotice != null) {
            HomeNotice(state, actions)
            Gap(8)
        }
        if (state.approvalsOff) {
            VoiceStrip("Approvals are off on the desktop", tone = chrome.warnInk)
        }
        VoiceStrips(state, actions)
        // The same "follow the reply" setting the full-screen chat's own list
        // obeys: one answer, one follow rule, whichever surface is showing it.
        ReplyPeek(reply, state.streaming, state.followReply)
        // "Was this answer right?" with no finished answer to open a menu for:
        // the same line, in the same words, the chat's box shows above itself.
        askLine?.let { line ->
            AnswerMenuLine(line, onDismiss = { askLine = null })
            Spacer(Modifier.height(6.dp))
        }
        // Three cells rather than three overlaid Boxes (before 2026-11-01 this
        // was a Box with CenterStart / Center / CenterEnd children, which was
        // fine while both ends were short). Each cell now owns its space, so
        // the typing box can never draw over the microphone or "Show chat" on
        // a 360dp phone, and the microphone stays exactly in the middle while
        // the two sides are equal.
        //
        // Since 2026-11-04 neither side is a measured width: the box and the
        // two labels both take `weight(1f)`, so each side gets half of what is
        // left beside the 48dp microphone and the microphone cannot drift off
        // centre. That is what let the box stop being a 48-96dp stamp with
        // empty space after it - the owner's ask of 2026-11-04, "take up rhe
        // remaining exmptyspace around it". `FaceBarPlan.boxWidthDp` no longer
        // sets anything; it says what this weight comes to, for the test.
        Box(Modifier.fillMaxWidth().heightIn(min = 56.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                // The two labels, in ONE cell that is half of what is left
                // beside the microphone - so they fit on one line at the
                // default text size and, at a larger one, "More" moves onto a
                // second line instead of being clipped (2026-11-02: at 1.3x
                // they need about 159dp and this cell has 144dp at 360dp). A
                // FlowRow is what makes that wrap; maxLines = 1 with an
                // ellipsis is the last resort for a text size so large that
                // one label alone is wider than the cell. The bar grows
                // taller; nothing is ever cut off or drawn over.
                FlowRow(
                    Modifier.weight(1f),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.Center,
                ) {
                    Quiet(
                        "Show chat",
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        onClick = onShowChat,
                    )
                    // The SAME menu the chat bar's More opens (the owner's ask of
                    // 2026-10-25: one shared menu) - the full-screen face bar was
                    // otherwise the one place with no way to reach those controls.
                    Quiet(
                        MoreMenuWords.MORE,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.semantics {
                            contentDescription = "More chat controls, modes and tools"
                        },
                        onClick = onOpenMore,
                    )
                }
                Box {
                    // A PC that has not offered push-to-talk must not get an
                    // enabled microphone that does nothing - the same gate the
                    // composer's own row uses (`if (state.voiceOffered)`, below).
                    // Full screen normally implies an offered microphone already
                    // (see `voiceMode`), but the button's own gate said nothing
                    // about it, so any future change to that branch would have
                    // drawn a dead, enabled mic.
                    if (state.voiceOffered) {
                        VoiceButton(
                            enabled = state.voiceOffered &&
                                (state.link == LinkState.CONNECTED || state.phoneHearsAway) &&
                                (!state.streaming || state.micPressWorksWhileBusy()),
                            capturing = state.voicePhase == VoiceSession.Phase.CAPTURING || state.queueRecording,
                            micLevel = micLevel,
                            onBegin = actions.onVoiceBegin,
                            onHoldStarted = actions.onVoiceHoldStarted,
                            onRelease = actions.onVoiceRelease,
                            onCancel = actions.onVoiceCancel,
                        )
                    }
                }
                Row(
                    Modifier.weight(1f).padding(start = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    // The box the owner asked for on 2026-11-01 ("put a small
                    // blank emptyy text box to the right of the mic"), which
                    // since 2026-11-04 takes the whole of this cell: the weight
                    // gives it every dp the cell has left after Stop. The words
                    // it shows while empty are the owner's own, "Ask Atlas",
                    // and they are drawn by the box itself.
                    FaceTypeBox(
                        text = text,
                        modifier = Modifier.weight(1f),
                        onDraftChange = actions.onDraftChange,
                        onSend = { sendTyped() },
                    )
                    // Stop is the same action the composer's Send button turns
                    // into while an answer streams: cancelling the call stops
                    // generation. It stays at the right edge - the box's weight
                    // takes everything else, so no spacer is needed - and the
                    // box only narrows by Stop's own width.
                    if (state.streaming) {
                        Quiet("Stop", color = chrome.badInk, onClick = actions.onInterrupt)
                    }
                }
            }
        }
        // The same reason line the composer shows under the same button. Full
        // screen has no composer, so the link's own sentence is shown here too
        // rather than left to the row the owner cannot see from this one.
        com.jarvis.client.MicWords.heldLine(
            link = state.link,
            streaming = state.streaming,
            micAllowed = state.micAllowed,
            voiceOffered = state.voiceOffered,
            // A press that stops the reply being spoken is not "Atlas is
            // answering" - the line would name a reason that no longer holds.
            bargeIn = state.micPressWorksWhileBusy(),
            hearsOnPhone = state.phoneHearsAway,
        )?.let { why ->
            Gap(6)
            Text(
                why,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
                modifier = Modifier.liveStatus(),
            )
        }
    }
}

/**
 * The typing box on the full-screen face bar: the owner's ask of 2026-11-01
 * ("put a small blank emptyy text box to the right of the mic"), filled in on
 * 2026-11-04 with "the wording \"Ask Atlas\" present", and given the whole
 * right cell of the bar instead of a fixed width.
 *
 * WHAT IT SHOWS, AND WHEN. While it holds nothing and nobody is in it, the box
 * draws the owner's own words, [FaceBarPlan.ASK_WORDS]. The rule is
 * [FaceBarPlan.placeholderVisible], and it is the owner's rule: the words go
 * the moment the box takes focus - the keyboard opens on that same tap - and
 * come back once the box is empty again and focus has left it. The words are
 * drawn HERE, inside the decoration box, rather than through a text-field
 * placeholder: this field is fed a plain String, and a second text-drawing path
 * would be a second place for the size, the colour and the ellipsis to drift
 * from the typed line's.
 *
 * The TalkBack name is a separate thing and has not changed ([FACE_TYPE_HINT]):
 * a screen reader says a name for the control, the owner reads a placeholder.
 *
 * It is [Composer]'s field made small - a flat `surface2` plate,
 * `BasicTextField`, the keyboard's Send key wired to the same send path - one
 * line tall and as wide as the bar's cell gives it.
 *
 * The whole 48dp of height is the FIELD's own touch target, not padding
 * around it: the decoration box only centres the one line of text, so a tap
 * anywhere in the plate puts the cursor in it.
 *
 * THE DECORATION BOX MUST NOT FILL THE HEIGHT IT IS MEASURED WITH
 * (2026-11-04). A `decorationBox` is measured with whatever max height the
 * field's parent has, and this field's parent is the full-screen bar's Row -
 * whose max height is the whole rest of the screen. `fillMaxSize` therefore
 * made this 48dp box 1,762px tall on the connected phone (the exact height
 * the bar had left, where 48dp is 144px): the bar grew to take the screen,
 * the face above it got no room, and "Show chat"/"More"/the mic sat in the
 * middle of a blank screen - the owner's screenshot of 2026-11-03. The width
 * fill is wanted - the words use the whole plate - but the height has to
 * stay the field's own, so the box fills the WIDTH only.
 */
@Composable
private fun FaceTypeBox(
    text: String,
    onDraftChange: (String) -> Unit,
    onSend: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val radii = LocalRadii.current
    // Whether the owner is in the box, so the words can go while he types. Read
    // off the field's own interaction source rather than with `onFocusChanged`
    // on a wrapper: `remember` keeps the source across recomposition, and
    // `collectIsFocusedAsState` recomposes this box only when focus changes.
    val interactionSource = remember { MutableInteractionSource() }
    val focused by interactionSource.collectIsFocusedAsState()
    // One style for the typed line and for the words, so the placeholder is the
    // same size and weight as the text that replaces it.
    val textStyle = LocalTextStyle.current.merge(
        MaterialTheme.typography.bodySmall.copy(color = chrome.textHi),
    )
    Box(
        modifier
            .heightIn(min = 48.dp)
            .clip(radii.controlShape)
            .background(chrome.surface2)
            .padding(horizontal = 10.dp),
        contentAlignment = Alignment.CenterStart,
    ) {
        BasicTextField(
            value = text,
            onValueChange = onDraftChange,
            textStyle = textStyle,
            cursorBrush = SolidColor(accent),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            // The keyboard showed a Send key that did nothing on the composer
            // for the same reason: ImeAction only chooses the key's LABEL, and
            // without this the press is swallowed. Same guard inside sendTyped.
            keyboardActions = KeyboardActions(onSend = { onSend() }),
            singleLine = true,
            interactionSource = interactionSource,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .voiceTypable()
                .semantics { contentDescription = FACE_TYPE_HINT },
            decorationBox = { inner ->
                // fillMaxWidth, NOT fillMaxSize - see this function's doc
                // comment: fillMaxSize let the box become as tall as the whole
                // bar, which took the screen from the face (2026-11-04). The
                // words sit UNDER the field's own content, so a typed line is
                // never drawn through them; they are hidden while it is focused
                // anyway.
                Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterStart) {
                    if (FaceBarPlan.placeholderVisible(text, focused)) {
                        Text(
                            FaceBarPlan.ASK_WORDS,
                            // One line and an ellipsis, like the bar's labels:
                            // while Stop is showing, the box is narrow, and the
                            // words must end in "…" rather than grow the plate
                            // or be cut with no sign.
                            style = textStyle,
                            color = chrome.textLo,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    inner()
                }
            },
        )
    }
}

/**
 * The answer on the full-screen bar: the first [ReplyPeekPlan.LINES] lines of it
 * at rest - the same three lines, the same style and the same footprint this
 * box had while it could only truncate - with the WHOLE answer reachable by
 * dragging inside it (2026-11-06).
 *
 * THE BOX DOES NOT GROW. The owner's report of 2026-11-06 was a long answer cut
 * off after about three lines with "…", readable only by pressing "Show chat"
 * (his words: *"if i get a response from jarvis rhat is longer, i should be able
 * to scroll down to read the whole response instead of havijg to press more
 * chat"*). Given the choice the next day he picked the box that stays where it
 * is: the face, the doors row and the bar must not move, so the area keeps the
 * height of the three lines it always showed ([ReplyPeekPlan.capDp], from this
 * Text's own line height at the phone's text size) plus the same 6dp above and
 * below, and it scrolls INSIDE itself. "Show chat" stays where it was, for the
 * whole thread - earlier turns, the "You" line, the answer's own menu - not for
 * the answer on screen.
 *
 * FOLLOW RULE. The newest words stay in view while a reply arrives, and an
 * owner's drag takes over from that moment ([ReplyPeekPlan.follow]); the
 * full-screen chat's own list follows the same rule, so the two cannot teach
 * two different gestures. The one extra move is [ReplyPeekPlan.settle], for the
 * last token landing in the same frame as the "stopped streaming" flag.
 *
 * The answer stays ONE plain `Text` - not `FormattedAnswer` and not a markdown
 * view: this change is about reaching the words that are already drawn, and
 * nothing about how they are drawn. It is still `bodyMedium` + `textMid`.
 *
 * Read as a lambda and only in here, for the reason [HomeScreen]'s `reply`
 * parameter gives: a streamed token redraws these lines and nothing else.
 */
@Composable
private fun ReplyPeek(
    reply: () -> String,
    streaming: Boolean,
    followReply: Boolean = true,
) {
    val text = reply()
    if (text.isBlank() && !streaming) return
    val chrome = LocalChrome.current
    // The answer's own look, unchanged.
    val style = MaterialTheme.typography.bodyMedium
    val density = LocalDensity.current
    // The height of the three lines the OLD Text showed, from the same line
    // height it drew with: at the default type 3 x 22sp = 66dp, plus the 6dp a
    // side - exactly today's footprint, at every text size.
    val cap = with(density) {
        ReplyPeekPlan.capDp(style.lineHeight.value, fontScale = density.fontScale).dp
    }
    val scrollState = rememberScrollState()
    // The answer's real line count, from its own layout: only used to tell
    // TalkBack that a long answer is longer than the box it is drawn in.
    var totalLines by remember { mutableIntStateOf(ReplyPeekPlan.LINES) }
    // The owner dragged the answer by hand: from then on the answer is theirs.
    var ownerDragged by remember { mutableStateOf(false) }
    // True when this answer streamed inside this box. An answer that was already
    // finished when the box appeared is left at its start, which is what the
    // old three-line peek always showed (see [ReplyPeekPlan.settle]).
    var streamedHere by remember { mutableStateOf(false) }
    // A new reply starts following again: the drag that stopped the last one
    // belonged to the answer that was on screen then.
    LaunchedEffect(streaming) {
        if (streaming) streamedHere = true
    }
    // A drag, not a programmatic scroll: `value` also changes on every followed
    // token, so the interaction stream is the only honest "the owner did it".
    LaunchedEffect(scrollState) {
        scrollState.interactionSource.interactions.collect { interaction ->
            if (interaction is DragInteraction.Start) ownerDragged = true
        }
    }
    // Follow the newest words in while the answer streams, until the owner's own
    // drag. The viewport's max scroll is the signal, and it is laid out only
    // after the new words exist, so nothing here reads the reply text per token.
    LaunchedEffect(scrollState, streaming, followReply) {
        if (!followReply) return@LaunchedEffect
        if (streaming) ownerDragged = false
        if (!ReplyPeekPlan.follow(streaming, ownerDragged)) return@LaunchedEffect
        snapshotFlow { scrollState.maxValue }.collect { max ->
            if (!ownerDragged && scrollState.value != max) scrollState.scrollTo(max)
        }
    }
    // A reply that streamed HERE and that the owner never touched is shown its
    // end once it stops: the last token and the stop flag can arrive in the same
    // frame, so the final growth is laid out after the follow has stopped.
    LaunchedEffect(streaming, followReply) {
        if (streaming || !followReply) return@LaunchedEffect
        if (!ReplyPeekPlan.settle(streamedHere, ownerDragged)) return@LaunchedEffect
        // One frame, so the final text has been measured; then the end. The
        // drag check is repeated because a finger can land in that frame.
        withFrameNanos { }
        if (!ownerDragged) scrollState.scrollTo(scrollState.maxValue)
    }
    // The fade is shown only when the answer really is LONGER than the box AND
    // there is more of it below the fold. The first half matters on the very
    // first frame: a scroll state's max height starts at Int.MAX_VALUE before
    // the first layout (Compose's own default), and `moreBelow` alone would
    // flash the fade over a short answer for one frame. `fits` starts from the
    // box's own three lines and is corrected by the text's layout below.
    val more = !ReplyPeekPlan.fits(totalLines) &&
        ReplyPeekPlan.moreBelow(scrollState.value, scrollState.maxValue)
    Box(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp),
    ) {
        Box(
            Modifier
                .fillMaxWidth()
                // THREE lines at most - and shorter when the answer is shorter,
                // so a short answer looks exactly as it did and a long one is no
                // taller than the box that used to truncate it.
                .heightIn(max = cap)
                .verticalScroll(scrollState)
                .semantics {
                    // Compose's own scroll semantics are what make the area
                    // scrollable to TalkBack; these words say why that is enough,
                    // rather than leaving a long answer reading like a cut box.
                    if (!ReplyPeekPlan.fits(totalLines)) stateDescription = LONG_ANSWER_HINT
                },
        ) {
            Text(
                text.ifBlank { "…" },
                style = style,
                color = chrome.textMid,
                modifier = Modifier.fillMaxWidth(),
                // The whole answer, laid out unbounded inside the scroll: no
                // line limit and no ellipsis could ever cut a word of it.
                onTextLayout = { layout -> totalLines = layout.lineCount },
            )
        }
        if (more) {
            // The one sign that there is more below: the bar's own background
            // fading in over the answer's last 12dp. It is drawn OVER the text,
            // so it costs no height, and it goes as soon as the end is reached -
            // the last line is always read at full contrast.
            Box(
                Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .height(ReplyPeekPlan.FADE_DP.dp)
                    .background(
                        Brush.verticalGradient(
                            colors = listOf(Color.Transparent, chrome.surface1),
                        ),
                    ),
            )
        }
    }
}

/**
 * The marker above the chat box while a temporary chat is ON (the owner's
 * decision of 2026-09-25): the mode's own name and, while the chat is still
 * empty, its one line. No button - starting and ending it are in the More
 * menu now (the owner's ask of 2026-10-25); this is a status, like the voice
 * strips beside it.
 */
@Composable
private fun TemporaryChatMarker(empty: Boolean) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Row(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(accent.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(
                TemporaryChat.LABEL,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            if (empty) {
                Text(
                    TemporaryChat.LINE,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * "That sounds like your project X. Chat inside it?" - an OFFER, with two
 * buttons ([com.jarvis.client.net.ProjectOffer]). Nothing switches until the
 * owner taps the yes; "Not now" is remembered for the rest of the chat.
 */
@Composable
private fun ProjectOfferCard(name: String, onYes: () -> Unit, onNo: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(accent.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        Text(
            com.jarvis.client.net.ProjectOffer.line(name),
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textHi,
        )
        Row {
            Quiet(com.jarvis.client.net.ProjectOffer.YES, onClick = onYes)
            Spacer(Modifier.width(12.dp))
            Quiet(com.jarvis.client.net.ProjectOffer.NO, color = chrome.textMid, onClick = onNo)
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * "Want a reminder at 9am on Friday to send Sam the file?" - an OFFER with two
 * buttons ([com.jarvis.client.net.PromiseOffer]). Nothing is set up until the
 * owner taps "Remind me"; "Not now" quiets every such offer for a while.
 */
@Composable
private fun PromiseOfferCard(question: String, onYes: () -> Unit, onNo: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(accent.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        Text(question, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        Row {
            Quiet(com.jarvis.client.net.PromiseOffer.YES, onClick = onYes)
            Spacer(Modifier.width(12.dp))
            Quiet(com.jarvis.client.net.PromiseOffer.NO, color = chrome.textMid, onClick = onNo)
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * The free cloud's card ([com.jarvis.client.cloud.PhoneCloudAndroid.ask]):
 * every service that may see the question, in order, every word that is sent,
 * and three answers. Nothing is sent until "Send once" or "Yes for this
 * session" is tapped. A long question scrolls inside the card (it can be 2,000
 * characters), so the answers and the chat box stay on screen.
 */
@Composable
private fun CloudAskCard(ask: com.jarvis.client.cloud.PhoneCloudAndroid.Ask) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val w = com.jarvis.client.cloud.CloudWords
    Column(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(accent.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        val asks = if (com.jarvis.client.JarvisRuntime.phoneOnlyNow()) {
            com.jarvis.client.cloud.PhoneOnlyCloud.ask(ask.question, ask.routes)
        } else {
            w.ask(ask.question, ask.routes)
        }
        val scroll = remember(ask) { androidx.compose.foundation.ScrollState(0) }
        val ime = WindowInsets.ime
        val density = LocalDensity.current
        val typing by remember(ime, density) { derivedStateOf { ime.getBottom(density) > 0 } }
        // A share of the screen, and less of it while the keyboard is up.
        val tallest = (LocalConfiguration.current.screenHeightDp * (if (typing) 0.18f else 0.32f)).dp
        Box(Modifier.fillMaxWidth().heightIn(max = tallest).verticalScroll(scroll)) {
            // No line limit and no ellipsis: every word shown is every word sent.
            Text(asks, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        }
        // Int.MAX_VALUE is Compose's own value before the first layout.
        if (scroll.maxValue in 1 until Int.MAX_VALUE) {
            Text(w.SCROLL, style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
        }
        Text(w.sessionNote(ask.routes), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        Row {
            Quiet(w.ONCE, onClick = { com.jarvis.client.JarvisRuntime.acceptCloudAsk(forSession = false) })
            Spacer(Modifier.width(8.dp))
            Quiet(w.SESSION, onClick = { com.jarvis.client.JarvisRuntime.acceptCloudAsk(forSession = true) })
            Spacer(Modifier.width(8.dp))
            Quiet(w.NO, color = chrome.textMid, onClick = { com.jarvis.client.JarvisRuntime.declineCloudAsk() })
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * The marker above the chat box while a chat belongs to a project
 * ([com.jarvis.client.net.ChatProject]): the project's name and one line. A
 * status like [TemporaryChatMarker], with no button - "New conversation" ends it.
 */
@Composable
private fun ProjectChatMarker(name: String) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Row(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(accent.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(
                com.jarvis.client.net.ChatProject.marker(name),
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Text(
                com.jarvis.client.net.ChatProject.MARKER_LINE,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * "More" - the one menu the chat bar and the full-screen face bar both open
 * (the owner's ask of 2026-10-25: one shared menu, not two that can drift).
 *
 * THE HOME SCREEN'S TOP STRIP IS SPLIT SINCE 2026-11-10. The owner asked for the
 * room the five-card strip took on Home back, so the strip's cards moved like
 * this:
 * - the three INFORMATIONAL cards - Right now, Attention budget and What Atlas
 *   is doing - are drawn here, as rows in the menu's own "Top strip" section
 *   ([HudLayout.moreStrip] over the saved layout, so the editor's order and the
 *   app's hide rules still decide). They are things to check, not things to act
 *   on in a hurry, so one tap from the composer is the right distance.
 * - the two SAFETY cards - Waiting for your yes and the emergency stop - do NOT
 *   come here. They stay on the Home screen as one compact row of their own
 *   ([HomeBar]'s [SafetyChip], from [HudLayout.homeStrip]): a safety control is
 *   never hidden behind a menu, and the strip's height was the owner's
 *   complaint, not its safety.
 *
 * THE CHAT HALF IS SHORT ON PURPOSE, and stays so. The owner's choice of
 * 2026-10-30 was "too many options" - the chat's own controls are New chat,
 * Attach a file, Modes and Quick note, then Close. (It was five until
 * 2026-11-01, when the owner asked for the Photo row to go: the one Attach row
 * offers a photo too, through the same picker.)
 *
 * Nothing was dropped, only relocated:
 * - "Photo" went into "Attach a file" (2026-11-01): the picker offers a
 *   document AND, while the PC's Pictures feature works, a photo. A photo
 *   picked there still goes down its own picture path, never the document
 *   one. See [HomeMoreMain]'s Attach row.
 * - "Earlier chats" left on 2026-10-30 because it opened History, and History
 *   IS the list (Home's status line opens it in one tap). A plain **History**
 *   row is back on 2026-11-10, because the owner asked for past conversations
 *   to be easy to reach from the phone and this is the door he named; it opens
 *   the SAME [com.jarvis.client.ui.screens.HistoryScreen] through the same
 *   `onEarlierChats` the status line uses. The status line's one-tap door
 *   stays, and the History screen's own "Hidden. Tap Show and confirm it is
 *   you." gate is untouched - that is a security decision, not discoverability.
 * - "Pinned messages" moved into History's own header as one compact "Pinned"
 *   action: the same PinnedScreen, one tap from where the chats are.
 * - "Atlas Presets" left for Home's one-tap "Presets ->" door in
 *   [ModelDoorsRow], which already sat beside the Galaxy.
 * - Think, Coach this and Incognito moved one tap deeper into [HomeMoreModes],
 *   behind the one "Modes" row.
 *
 * Every row still asks the same gate the control carried
 * (`notificationsAttachable`, the coach's route and switch, `!streaming`), so a
 * PC that never offered a control still cannot see it. (The Photos gate is
 * asked in the Attach row's picker instead: `AttachFile.mimeTypes`.) Nothing
 * new can act: every row calls the existing [HomeActions] callback. The one
 * exception kept deliberately is the conditional Notifications row - it is the
 * ONLY door to attaching captured notifications, and tucking it one sheet
 * deeper would make it three taps instead of two.
 *
 * Drawn as the app's own quiet text rows inside a plain [Dialog] (the
 * PhotoReminderDialog shape: flat surface, no Material sheet, no new
 * dependency). Every row closes the menu before it acts, so a control that
 * raises its own surface - the coach's advice panel, Android's file picker,
 * the note sheet - is never left behind a dialog.
 */
@Composable
private fun HomeMoreMenu(
    state: HomeState,
    actions: HomeActions,
    /** The saved Home layout: the strip's informational cards are drawn here. */
    layout: HudLayout.Layout,
    /** The same hide rules the rest of the screen reads. */
    menus: MenuView,
    onDismiss: () -> Unit,
    onCoachThis: () -> Unit,
    onChatOnly: () -> Unit,
    onOpenCards: () -> Unit = {},
    /** Picks a writing tool; null where there is no box to write into. */
    onChatTool: ((com.jarvis.client.ui.parts.ChatTool) -> Unit)? = null,
) {
    // The chat's three modes moved one tap further on 2026-10-30, behind ONE
    // "Modes" row. The flag swaps the dialog's own content instead of opening a
    // second dialog, so there is still one surface and one Back.
    var modesOpen by remember { mutableStateOf(false) }
    Dialog(onDismissRequest = onDismiss) {
        if (modesOpen) {
            HomeMoreModes(
                state = state,
                actions = actions,
                onBack = { modesOpen = false },
                onDismiss = onDismiss,
                onCoachThis = onCoachThis,
            )
        } else {
            HomeMoreMain(
                state = state,
                actions = actions,
                layout = layout,
                menus = menus,
                onDismiss = onDismiss,
                onOpenModes = { modesOpen = true },
                onChatOnly = onChatOnly,
                onOpenCards = onOpenCards,
                onChatTool = onChatTool,
            )
        }
    }
}

/**
 * The menu itself: the top strip's informational cards, then the chat's short
 * list of controls, then Close.
 */
@Composable
private fun HomeMoreMain(
    state: HomeState,
    actions: HomeActions,
    layout: HudLayout.Layout,
    menus: MenuView,
    onDismiss: () -> Unit,
    onOpenModes: () -> Unit,
    onChatOnly: () -> Unit,
    onOpenCards: () -> Unit = {},
    onChatTool: ((com.jarvis.client.ui.parts.ChatTool) -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    val voiceStatus by com.jarvis.client.JarvisRuntime.voice.status.collectAsState()
    val handsfree by com.jarvis.client.JarvisRuntime.handsfreeNow.collectAsState()
    val tools = if (onChatTool == null) {
        emptyList()
    } else {
        com.jarvis.client.ui.parts.ChatTool.offered(
            voiceOffered = state.voiceOffered,
            busy = state.streaming || handsfree.listening,
            canDictate = voiceStatus.dictateUsable,
            canTidy = voiceStatus.dictate.tidy,
        ) {
            when (it) {
                com.jarvis.client.ui.parts.ChatTool.DICTATE -> menus.shows("entry.dictate")
                com.jarvis.client.ui.parts.ChatTool.VOICE_DRAFT -> menus.shows("entry.voice-draft")
                com.jarvis.client.ui.parts.ChatTool.TIDY -> menus.shows("entry.tidy-up")
            }
        }
    }
    Column(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text(
            MoreMenuWords.MORE,
            style = MaterialTheme.typography.titleMedium,
            color = chrome.textHi,
        )
        Gap(4)
        Text(
            MoreMenuWords.SUBTITLE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        Gap(8)
        Rule()
        Gap(4)

        // ---- the top strip's informational cards (moved here 2026-11-10) --
        //
        // The SAME layout Home reads, through the SAME hide rules, so the strip
        // the owner arranged in Settings, Home screen is the strip this menu
        // offers. Only the ordinary cards come here: the two safety cards stay on
        // Home, compact, and are deliberately not a menu row.
        val strip = HudLayout.moreRows(layout, menus)
        if (strip.isNotEmpty()) {
            Kicker(HUD_SECTION_WORDS.getValue(HudLayout.TOP_STRIP), color = chrome.textLo)
            Gap(6)
            for (id in strip) {
                val card = HudLayout.card(id) ?: continue
                // Every one of them is a door, and where it opens is
                // `hudCardPlace`'s answer - the same one Home's card used.
                MoreRow(
                    card.title,
                    detail = card.about,
                ) { onDismiss(); actions.onOpenHudCard(id) }
            }
            Gap(8)
            Rule()
            Gap(4)
        }

        if (tools.isNotEmpty()) {
            Kicker(com.jarvis.client.ui.parts.ChatTool.SECTION, color = chrome.textLo)
            Gap(6)
            for (tool in tools) {
                MoreRow(tool.title, detail = tool.about) { onDismiss(); onChatTool?.invoke(tool) }
            }
            Gap(8)
            Rule()
            Gap(4)
        }

        // New chat: the chat's own reset, the same mechanism the idle timer
        // uses - nothing is sent and no conversation is minted here.
        MoreRow(
            MoreMenuWords.NEW_CHAT,
            detail = MoreMenuWords.NEW_CHAT_DETAIL,
        ) { onDismiss(); actions.onNewConversation() }

        // History (the owner's ask of 2026-11-10: past chats easy to reach from
        // the phone). It opens the SAME screen the status line's "History" opens,
        // through the same action - not a second history surface.
        // Help left the tabs row on 2026-12-27 (five buttons), so it is here.
        MoreRow(MoreMenuWords.HELP, detail = MoreMenuWords.HELP_DETAIL) {
            onDismiss(); actions.onOpenFaq()
        }
        MoreRow(MoreMenuWords.PRIVACY, detail = MoreMenuWords.PRIVACY_DETAIL) {
            onDismiss(); actions.onOpenPrivacy()
        }
        MoreRow(
            MoreMenuWords.HISTORY,
            detail = MoreMenuWords.HISTORY_DETAIL,
        ) { onDismiss(); actions.onEarlierChats() }

        // Local AI (2026-11-13): the one row that needs no PC. It opens the
        // phone's own on-device model screen; the switch there ships OFF and
        // no engine is created until its Load tap, so opening this menu row
        // cannot start a model or touch the phone's storage.
        MoreRow(
            MoreMenuWords.LOCAL_AI,
            detail = MoreMenuWords.LOCAL_AI_DETAIL,
        ) { onDismiss(); actions.onOpenLocalAi() }

        // ONE row for everything sent with a question - the owner's ask of
        // 2026-11-01: "remove the photo option because ATTach a file on my
        // Android phone will bring up the option to add a photo". The row
        // still opens the system picker; a photo picked there goes down the
        // PICTURE path (`AttachFile.goesToPicture`), never the document path,
        // so it keeps vision and the black-boxed secrets. The old Photo row's
        // gate moved into the picker's own filter (`AttachFile.mimeTypes`),
        // and its busy windows are still respected here (2026-10-29: nothing
        // is sent while a file or picture is still being prepared).
        MoreRow(
            MoreMenuWords.FILE,
            // With no PC, or out of reach, this phone's model can still look at
            // a photo (localai/PhonePhotos.kt), and only a photo.
            detail = if (state.phonePhotos) MoreMenuWords.FILE_PHONE_DETAIL else MoreMenuWords.FILE_DETAIL,
            enabled = (state.link == LinkState.CONNECTED || state.phonePhotos) &&
                !state.streaming && !state.attachBusy && !state.pictureBusy,
        ) { onDismiss(); actions.onAttachFile(state.pictureOffered) }

        // Notifications, only while phone notifications are on AND something was
        // captured (HomeState.notificationsAttachable). Kept a DIRECT row on
        // purpose: it is the only door to this capability, and one sheet deeper
        // would make it three taps - so this is the one conditional sixth row
        // the short menu still allows, and only in that rare state.
        if (state.notificationsAttachable) {
            MoreRow(MoreMenuWords.NOTIFICATIONS, enabled = !state.streaming) {
                onDismiss()
                actions.onAttachNotifications()
            }
        }

        // ONE row for the chat's three modes: Think, Coach this and Incognito
        // are one tap deeper now, each behaving exactly as it did here.
        MoreRow(MoreMenuWords.MODES, detail = MoreMenuWords.MODES_DETAIL) { onOpenModes() }

        // "Watch this phone with me" (docs/SCREEN-DESIGN.md section 4). A row
        // here, not a card on Home (the owner, 2026-12-21: it was "not
        // important enough to be sitting here all the time"). Only while the
        // Security switch is on. The "watching" sign and Stop stay on Home.
        // Without Android's Usage access the row opens that screen instead.
        if (state.phoneWatchOffered && state.phoneWatchSign == null) {
            MoreRow(
                com.jarvis.client.net.ScreenWatch.START_LABEL,
                detail = when {
                    !state.usageAccess -> com.jarvis.client.net.ScreenWatch.NEEDS_USAGE
                    !PlatformReadiness.assistantRoleHeld(LocalContext.current) ->
                        com.jarvis.client.net.ScreenPlateText.ASSISTANT_HINT
                    else -> com.jarvis.client.net.ScreenWatch.SHORT
                },
                enabled = !state.usageAccess || state.link == LinkState.CONNECTED,
            ) {
                onDismiss()
                if (state.usageAccess) actions.onStartPhoneWatch() else actions.onOpenUsageAccess()
            }
        }

        // Quick note (backend/note-capture.patch): opens the plate in the
        // conversation, the same one the home-screen widget's Note opens.
        MoreRow(MoreMenuWords.QUICK_NOTE) { onDismiss(); actions.onQuickNoteOpenChange(true) }

        // Chat only: hides the face, the tabs row and the cards, keeps the box.
        MoreRow(MoreMenuWords.CHAT_ONLY, detail = MoreMenuWords.CHAT_ONLY_DETAIL) {
            onDismiss(); onChatOnly()
        }

        // Simple Home (2026-12-26, SimpleHome.kt): the Cards button above the
        // box is hidden, so the cards are one tap from here, and the switch's
        // way back is here too, beside Appearance's.
        if (state.simpleHome) {
            MoreRow(HomeBarWords.CARDS, detail = SimpleHome.MORE_CARDS_DETAIL) {
                onDismiss(); onOpenCards()
            }
            MoreRow(SimpleHome.MORE_OFF, detail = SimpleHome.MORE_OFF_DETAIL) {
                onDismiss(); actions.onSetSimpleHome(false)
            }
        }

        Gap(8)
        Rule()
        Gap(4)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            Quiet(MoreMenuWords.CLOSE, color = chrome.textMid, onClick = onDismiss)
        }
    }
}

/**
 * The small sub-sheet behind More's one "Modes" row (the owner's choice of
 * 2026-10-30): the three one-question switches that used to be three rows of
 * the More menu.
 *
 * Each keeps its own gate, its own words and its own action, so a PC that never
 * offered one still cannot see it:
 * - Think: [HomeState.thinkOffered]; the label says which state the next press
 *   lands in.
 * - Coach this: only on a PC whose switch is ON and whose route it knows.
 * - Incognito: always offered; the marker above the box still says when it is on.
 *
 * Every row closes the whole menu before it acts, exactly as the main menu's
 * rows do; "Back" returns to the short menu without closing anything else.
 */
@Composable
private fun HomeMoreModes(
    state: HomeState,
    actions: HomeActions,
    onBack: () -> Unit,
    onDismiss: () -> Unit,
    onCoachThis: () -> Unit,
) {
    val chrome = LocalChrome.current
    val coach = state.promptCoach
    Column(
        Modifier
            .fillMaxWidth()
            .background(chrome.surface1)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text(
            MoreMenuWords.MODES,
            style = MaterialTheme.typography.titleMedium,
            color = chrome.textHi,
        )
        Gap(4)
        Text(
            MoreMenuWords.MODES_SUBTITLE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        Gap(8)
        Rule()
        Gap(4)

        // Think about this one (the owner's decision, 2026-10-11): a
        // one-question flag. The label says which state the next press lands
        // in, so a lit key is not a mystery.
        if (state.thinkOffered) {
            MoreRow(
                if (state.thinkOnce) {
                    Thinking.ONE_SHOT_LABEL + ": on"
                } else {
                    Thinking.ONE_SHOT_LABEL
                },
                enabled = !state.streaming,
            ) { onDismiss(); actions.onToggleThinkOnce() }
        }

        // Coach this (docs/PROMPT-COACH-DESIGN.md, JARVIS-API section 119):
        // only on a PC whose switch is ON and whose route it knows - a PC with
        // no coach gets its own MISSING line above the box instead
        // (PromptCoachBar), never a button that would 404. The words are the
        // PC's own.
        if (coach != null && coach.routeKnown && coach.on) {
            MoreRow(
                coach.button,
                enabled = state.link == LinkState.CONNECTED &&
                    !state.streaming && state.sharedLine == null,
            ) {
                onDismiss()
                onCoachThis()
            }
        }

        // Temporary chat / Incognito (the owner's decision of 2026-09-25). The
        // marker still appears above the box while a temporary chat is on;
        // starting or ending it happens here now.
        MoreRow(
            if (state.temporary) TemporaryChat.END_NAMED else TemporaryChat.START,
            enabled = !state.streaming,
        ) { onDismiss(); actions.onToggleTemporary() }

        Gap(8)
        Rule()
        Gap(4)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            Quiet(MoreMenuWords.MODES_BACK, color = chrome.textMid, onClick = onBack)
            Quiet(MoreMenuWords.CLOSE, color = chrome.textMid, onClick = onDismiss)
        }
    }
}

/**
 * One row of the shared More menu: the same quiet text control every other
 * list in the app uses, full width so the whole row is the target. The caller
 * closes the dialog BEFORE the action runs - several of these actions raise a
 * surface of their own (the coach's advice panel, the Brain's preset plate,
 * Android's photo picker, the note plate), and none should open behind a
 * dialog.
 */
@Composable
private fun MoreRow(
    label: String,
    enabled: Boolean = true,
    detail: String? = null,
    onClick: () -> Unit,
) {
    Column(Modifier.fillMaxWidth()) {
        Quiet(
            label,
            enabled = enabled,
            color = LocalChrome.current.textHi,
            modifier = Modifier.fillMaxWidth(),
            onClick = onClick,
        )
        if (detail != null) {
            Text(
                detail,
                style = MaterialTheme.typography.labelSmall,
                color = LocalChrome.current.textMid,
                modifier = Modifier.padding(start = 16.dp, top = 2.dp),
            )
        }
    }
}

