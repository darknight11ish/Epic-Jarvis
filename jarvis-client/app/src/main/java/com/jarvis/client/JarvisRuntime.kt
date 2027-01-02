package com.jarvis.client

import android.content.Context
import android.os.SystemClock
import android.util.Log
import com.jarvis.client.data.AppearanceStore
import com.jarvis.client.data.ClientSettings
import com.jarvis.client.data.ModelsCacheStore
import com.jarvis.client.data.TokenStore
import com.jarvis.client.net.ShareCopy
import com.jarvis.client.net.ActivityEvent
import com.jarvis.client.net.AnswerMark
import com.jarvis.client.net.AnswerMarkDetails
import com.jarvis.client.net.AnswerMarkState
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.CachedModels
import com.jarvis.client.net.Feedback
import com.jarvis.client.net.MarkReceipt
import com.jarvis.client.net.MemoryCards
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.onOk
import com.jarvis.client.net.Attention
import com.jarvis.client.net.DigestItem
import com.jarvis.client.net.GateHistoryItem
import com.jarvis.client.net.JobRecord
import com.jarvis.client.net.ModelsInfo
import com.jarvis.client.net.SseEvent
import com.jarvis.client.net.EventStream
import com.jarvis.client.net.ChatSession
import com.jarvis.client.net.JarvisApi
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.PendingRead
import com.jarvis.client.net.BigModel
import com.jarvis.client.net.Hardware
import com.jarvis.client.net.InboxTidy
import com.jarvis.client.net.PcHelp
import com.jarvis.client.net.SecondCard
import com.jarvis.client.net.SignedApproval
import com.jarvis.client.net.StatusInfo
import com.jarvis.client.net.Tasks
import com.jarvis.client.net.VersionInfo
import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.PresetLoading
import com.jarvis.client.net.WorkSetups
import com.jarvis.client.net.AttachFile
import com.jarvis.client.net.NotionImport
import com.jarvis.client.net.Upload
import com.jarvis.client.platform.UpdateChecker
import com.jarvis.client.widget.ApprovalWidget
import com.jarvis.client.widget.QuickLinkWidget
import androidx.glance.appwidget.updateAll
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.update
import com.jarvis.client.net.CustomVoices
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.Tutorials
import com.jarvis.client.net.WhatsNew
import com.jarvis.client.voice.StrictVoice
import com.jarvis.client.voice.VoiceRounds
import com.jarvis.client.voice.VoiceSession
import com.jarvis.client.voice.VoiceTraining
import com.jarvis.client.voice.liveIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import java.io.File
import java.io.InputStream
import java.io.RandomAccessFile

/**
 * The raw JSON behind the brain screen.
 *
 * Deliberately untyped. §4 documents that these routes exist and what they are
 * for, and does not document their fields — so a data class here would be
 * invented keys, and invented keys fail silently as an empty panel.
 *
 * A null payload on its own no longer says WHY it is null. It used to be the
 * only signal, and it meant three different things at once: not read yet, the
 * read failed, and this backend does not have the route. The screen showed
 * all three as "Not available on this backend", which was wrong in two cases
 * out of three - and for `/api/content-risk` the wrong case was the dangerous
 * one, because a timed-out read made the rush-latch banner simply vanish
 * under a line that said "Live.". Each payload now has a [SectionRead] beside
 * it that says which of the four it is.
 */
data class BrainSnapshot(
    val compute: kotlinx.serialization.json.JsonObject? = null,
    val memory: kotlinx.serialization.json.JsonObject? = null,
    val ledger: kotlinx.serialization.json.JsonObject? = null,
    val skills: kotlinx.serialization.json.JsonObject? = null,
    /** `GET /api/skills/menu`: carries the turned-off skills. Null on an older PC. */
    val skillsMenu: kotlinx.serialization.json.JsonObject? = null,
    val initiative: kotlinx.serialization.json.JsonObject? = null,
    /**
     * Unlike the others, NOT cleared by a failed read: it keeps the last
     * answer that did come back, with [contentRiskAtMs] saying how old that
     * is. A rush latch that disappears because the check failed reads as
     * "nothing is raising the tier", which the phone does not know.
     */
    val contentRisk: kotlinx.serialization.json.JsonObject? = null,
    /** When the whole board was last read. 0 means never, on this run of the app. */
    val fetchedAtMs: Long = 0L,
    val computeRead: SectionRead = SectionRead.Reading,
    val memoryRead: SectionRead = SectionRead.Reading,
    /**
     * The ONE learning-fault banner (2026-11-09, JARVIS-API.md section 213):
     * the PC's own sentence when a batch learning check failed, or a body
     * with `active: false`. Never a fact's words, and not hidden with the
     * memory lists - it says nothing about what Atlas knows.
     */
    val memoryFault: kotlinx.serialization.json.JsonObject? = null,
    val memoryFaultRead: SectionRead = SectionRead.Reading,
    val ledgerRead: SectionRead = SectionRead.Reading,
    val skillsRead: SectionRead = SectionRead.Reading,
    val initiativeRead: SectionRead = SectionRead.Reading,
    val contentRiskRead: SectionRead = SectionRead.Reading,
    /** When [contentRisk] was last read successfully. 0 means never. */
    val contentRiskAtMs: Long = 0L,
    /**
     * True while a re-read is in flight, so Refresh can say "Refreshing…".
     * Without it, a tap that brought back identical data looked exactly like
     * a tap that did nothing.
     */
    val refreshing: Boolean = false,
    /**
     * The last model switch or install asked for from the phone, while its
     * approval card may still be waiting. Carried here, rather than in a flow
     * of its own, because it is shown on the same screen as the rest of this
     * snapshot and nowhere else.
     */
    val modelRequest: ModelRequest? = null,
)

/**
 * How one section's last read came back. Four states, drawn four ways:
 * "Reading…", "Not on this backend", "Could not read this: <reason>" with a
 * Retry, or the data itself.
 */
sealed interface SectionRead {
    /** Not answered yet on this run of the app. */
    data object Reading : SectionRead

    /** The route answered. The payload sits in the matching field. */
    data object Read : SectionRead

    /**
     * 404 or 503: the route or the subsystem behind it is not on this
     * backend. A fact about the desktop, not a fault, so it gets no Retry.
     */
    data object Absent : SectionRead

    /** Anything else - a timeout, a 500, a body that would not parse. */
    data class Failed(val reason: String) : SectionRead
}

/**
 * A model switch or install the phone asked for. Asking raises an approval
 * card on Home (tier `ask` on the server); nothing about the model changes
 * until that card is approved.
 */
data class ModelRequest(
    /** True for an install (a download), false for a switch. */
    val install: Boolean,
    val ref: String,
    /**
     * The card this request raised, when it could be told apart from the
     * cards already waiting; null when it could not. Only ever used to
     * scroll Home to the card - never to decide it.
     */
    val cardId: String?,
    val atMs: Long,
)

/**
 * The Inbox's own read state. The screen used to take none, so it said
 * "Live. Nothing waiting." before its first read had come back, and again
 * after a read that failed.
 */
data class InboxRead(
    val digest: SectionRead = SectionRead.Reading,
    val jobs: SectionRead = SectionRead.Reading,
    /**
     * "Past approvals" - the decided cards ([pastApprovals]). Its own key:
     * see that flow. Read by the Inbox alongside the other three, and by
     * [refreshPastApprovals] when its own screen opens.
     */
    val activity: SectionRead = SectionRead.Reading,
    /** When the last read finished. 0 means never, on this run of the app. */
    val fetchedAtMs: Long = 0L,
    val refreshing: Boolean = false,
)

/** Whether the event stream is up. Separate from whether Atlas is busy. */
enum class LinkState { OFFLINE, RECONNECTING, CONNECTED }

/**
 * What Atlas is *doing*, which is a different question from whether it is
 * available. The visual spec binds a colour to this one, never to power mode.
 */
enum class Activity {
    IDLE, LISTENING, THINKING, SPEAKING, WORKING,

    /**
     * A running task, paused - AUTONOMY-PROPOSALS.md §3d. The desktop's
     * `backend/task-control.patch` reports it once a plan has really stopped
     * at a checkpoint with steps left, and keeps reporting it until the task
     * is resumed or stopped. Never set by this app on its own say-so.
     */
    PAUSED,
    ERROR;

    companion object {
        fun from(wire: String?): Activity = when (wire?.lowercase()) {
            "listening" -> LISTENING
            "thinking" -> THINKING
            "speaking" -> SPEAKING
            "working" -> WORKING
            "paused" -> PAUSED
            "error" -> ERROR
            else -> IDLE
        }
    }
}

/**
 * The eight face states. Seven come from activity and power; `banked` comes
 * from the server's arbiter and is never re-derived here — a client that
 * recomputes it will eventually black out a face that is mid-sentence.
 */
enum class FaceState { IDLE, LISTENING, THINKING, SPEAKING, APPROVAL, STANDBY, ERROR, BANKED }

/**
 * Process-wide state, shared by the activity, the foreground service and (later)
 * the quick-settings tile.
 *
 * A singleton for the same reason the other client has one: any of those can be
 * the entry point that cold-starts the process, and they must agree about the
 * link rather than each keeping their own.
 */
object JarvisRuntime {

    /**
     * A handler, because everything in this app runs here.
     *
     * Without one, anything escaping a `scope.launch` — a voice turn, a refresh
     * — reached the default uncaught handler and took the process down. The
     * SupervisorJob keeps siblings alive but does nothing about the throw
     * itself.
     */
    private val crashes = CoroutineExceptionHandler { _, t ->
        Log.e(TAG, "unhandled in the runtime scope", t)
        // The app's own sentence, never the platform's: an exception's message
        // is for the log above (it can name internals, addresses and ports).
        _notice.value = if (t is java.io.IOException) com.jarvis.client.net.PlainErrors.networkSays(t)
        else "Something went wrong in the background. Try again."
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default + crashes)

    @Volatile private var started = false
    val isInitialized: Boolean get() = started

    lateinit var settings: ClientSettings
        private set

    /**
     * The application context, for the one notification this object posts
     * itself: a timer, an alarm or a reminder that went off on the PC
     * ([onScheduleEvent]). The application's, never an Activity's.
     */
    @Volatile private var appContext: Context? = null
    lateinit var tokens: TokenStore
        private set

    /** Theme, face and the seven state bindings. Per device — see the class. */
    lateinit var appearance: AppearanceStore
        private set

    /**
     * Which menus are hidden or folded on THIS phone ("Show or hide menus",
     * docs/JARVIS-API.md section 109). Per device; never sent anywhere; hiding only tidies.
     */
    lateinit var menus: com.jarvis.client.data.MenuPrefs
        private set

    /**
     * "A newer version is available": one GET to GitHub's public release
     * page for this app, never to the PC. See [UpdateChecker].
     */
    lateinit var updates: UpdateChecker
        private set

    /**
     * The chat turn in flight.
     *
     * Process-wide rather than remembered in the composition, for two reasons:
     * the voice loop drives it from outside any activity, and a `remember`
     * does not survive a configuration change — so a rotation mid-answer used
     * to throw the reply away.
     */
    lateinit var chat: ChatSession
        private set

    /** Push-to-talk. Built even when the desktop reports no voice path. */
    lateinit var voice: VoiceSession
        private set
    lateinit var api: JarvisApi
        private set
    private lateinit var stream: EventStream

    private val _link = MutableStateFlow(LinkState.OFFLINE)
    val link: StateFlow<LinkState> = _link.asStateFlow()

    private val _linkDetail = MutableStateFlow<String?>(null)

    /** Why the link is down, in words, or null when it is up. */
    val linkDetail: StateFlow<String?> = _linkDetail.asStateFlow()

    /**
     * True whenever a decision must not be taken.
     *
     * Three ways to become stale, and they are not the same failure: the stream
     * is not connected, the server told us on `hello` that we fell off the ring
     * buffer, or no keepalive has arrived for longer than the server's ~20s
     * cadence allows. The third is the one that matters most, because the
     * socket has not noticed and everything still looks fine.
     */
    private val _stale = MutableStateFlow(true)
    val stale: StateFlow<Boolean> = _stale.asStateFlow()

    private val _version = MutableStateFlow<VersionInfo?>(null)
    val version: StateFlow<VersionInfo?> = _version.asStateFlow()

    /**
     * The owner's right/wrong mark on the answer now on screen, keyed by that
     * answer's id so a mark can never be shown beside a different answer.
     * Null until the owner marks something. In memory only, like the answer
     * itself; the desktop keeps the real record (`feedback.db`).
     */
    private val _answerMark = MutableStateFlow<AnswerMarkState?>(null)
    val answerMark: StateFlow<AnswerMarkState?> = _answerMark.asStateFlow()

    /**
     * The PC's SAVED why for one answer (Wave 10 Q2.1): the mark plus the
     * reason and correction stored with it, read with [syncAnswerMark] when
     * an answer is shown again (a reopened menu, a restored answer). Null
     * until the PC has told this phone; in memory only, like the mark itself.
     */
    private val _answerMarkDetails = MutableStateFlow<AnswerMarkDetails?>(null)
    val answerMarkDetails: StateFlow<AnswerMarkDetails?> = _answerMarkDetails.asStateFlow()

    private val _status = MutableStateFlow<StatusInfo?>(null)
    val status: StateFlow<StatusInfo?> = _status.asStateFlow()

    /**
     * The lane the PC's chat uses, as the PC reports it
     * ([com.jarvis.client.net.ModelLane], backend/model-lanes.patch), or null
     * when this phone has not asked or could not ask.
     *
     * Read on the same beat as `/api/status`, whether or not the standing "the
     * local model isn't running" line is drawn: the PC's own `auto_note` - what
     * JARVIS did about a dead lane by itself - is news about a lane that has
     * come BACK, which is exactly when that line has cleared. Null is "we did
     * not ask", which is NOT a lane that is down: the button is drawn from
     * [com.jarvis.client.net.ModelLane.offers], and the warning itself still
     * comes only from the PC's own `ollama` field
     * ([com.jarvis.client.ModelWords]).
     */
    private val _modelLane = MutableStateFlow<com.jarvis.client.net.ModelLaneInfo?>(null)
    val modelLane: StateFlow<com.jarvis.client.net.ModelLaneInfo?> =
        _modelLane.asStateFlow()

    // ----------------------------------------------------------- hands-free ----
    // The owner's request of 2026-11-04. net/Handsfree.kt holds the frozen
    // contract, every line of plain words and the honest degradation; these are
    // the state the surfaces read and the two events the service acts on.

    /**
     * What `GET /api/handsfree` last said, or null when it has not been read
     * (or the PC answered 404, which is [handsfreeMissing]).
     */
    private val _handsfree = MutableStateFlow<com.jarvis.client.net.Handsfree.Read?>(null)
    val handsfree: StateFlow<com.jarvis.client.net.Handsfree.Read?> = _handsfree.asStateFlow()

    /**
     * True when this PC answered 404 on a hands-free route: it does not have
     * the feature yet.
     *
     * A separate flag, not a null [handsfree]: "we have not asked" and "this
     * desktop cannot" are two different facts and only one of them is the
     * owner's answer. The Settings row reads it to print
     * [com.jarvis.client.net.Handsfree.NOT_HERE] where the switch would be;
     * Home's status row deliberately says NOTHING for it ([handsfreeLine]).
     */
    private val _handsfreeMissing = MutableStateFlow(false)
    val handsfreeMissing: StateFlow<Boolean> = _handsfreeMissing.asStateFlow()

    /**
     * Home's one-line state (armed, or nothing), or null when there is
     * nothing worth saying. The words are
     * [com.jarvis.client.net.Handsfree.oneLine]'s, so the line and the rule
     * that decides it cannot drift.
     *
     * A PC that answered 404, or that says `available: false`, gets no line
     * here at all (the owner's report of 2026-11-05: "Hands-free: not on this
     * PC" in that row read as if the mode were on). The honest sentence is in
     * Settings, Voice, where the switch would be.
     */
    val handsfreeLine: StateFlow<String?> =
        combine(_handsfree, _handsfreeMissing) { read, missing ->
            com.jarvis.client.net.Handsfree.oneLine(read, missing)
        }.stateIn(scope, SharingStarted.Eagerly, null)

    /**
     * The last card the PC wanted read out, or null once it has been handled.
     *
     * A doorbell, not a queue: the flow refuses a card it is already handling
     * by id, so a value that never changed is exactly the "this is the same
     * card" case and needs no second delivery. The service clears it when it is
     * done ([clearHandsfreeCard]), which is what lets the same id arrive again
     * after a reconnect without being ignored for ever.
     */
    private val _handsfreeCard = MutableStateFlow<com.jarvis.client.net.Handsfree.Card?>(null)
    val handsfreeCard: StateFlow<com.jarvis.client.net.Handsfree.Card?> =
        _handsfreeCard.asStateFlow()

    /** The last `phone_command`, on the same one-shot terms as [handsfreeCard]. */
    private val _handsfreeCommand = MutableStateFlow<com.jarvis.client.net.Handsfree.Command?>(null)
    val handsfreeCommand: StateFlow<com.jarvis.client.net.Handsfree.Command?> =
        _handsfreeCommand.asStateFlow()

    /**
     * The PC's own receipt for the last text this phone sent (`phone_result`,
     * section 191.6), on the same one-shot terms as [handsfreeCard].
     *
     * The phone has already posted its own result and shown the platform's
     * verdict; this is the PC's sentence beside it, so the app can say the same
     * thing the PC will. Null once handled.
     */
    private val _handsfreeResult =
        MutableStateFlow<com.jarvis.client.net.Handsfree.PhoneResult?>(null)
    val handsfreeResult: StateFlow<com.jarvis.client.net.Handsfree.PhoneResult?> =
        _handsfreeResult.asStateFlow()

    /** One line plus the "is the microphone open" flag, published by the service. */
    data class HandsfreeNow(val line: String? = null, val listening: Boolean = false)

    private val _handsfreeNow = MutableStateFlow(HandsfreeNow())
    val handsfreeNow: StateFlow<HandsfreeNow> = _handsfreeNow.asStateFlow()

    /** Called by [com.jarvis.client.service.HandsfreeService] only. */
    fun publishHandsfree(line: String?, listening: Boolean) {
        _handsfreeNow.value = HandsfreeNow(line, listening)
    }

    /** Called by the service once a card has been finished with. */
    fun clearHandsfreeCard() {
        _handsfreeCard.value = null
    }

    /**
     * Called by the service the moment it takes [command], BEFORE it acts: a
     * flow hands its last value to every new collector, so a command left here
     * would be sent again the next time hands-free is switched on. Only that
     * command is cleared, so a newer one that has already arrived is kept.
     */
    fun takeHandsfreeCommand(command: com.jarvis.client.net.Handsfree.Command) {
        _handsfreeCommand.compareAndSet(command, null)
    }

    /** Called by the service once a `phone_result` has been shown. */
    fun clearHandsfreeResult() {
        _handsfreeResult.value = null
    }

    /**
     * Reads the hands-free state, and starts or stops the service to match.
     *
     * A 404 is the honest "this PC does not have it": [handsfreeMissing] says
     * so and every surface prints [com.jarvis.client.net.Handsfree.NOT_HERE].
     * Any other failure keeps what was known - a link that dropped does not
     * turn an armed PC into one without the feature.
     */
    suspend fun refreshHandsfree() {
        when (val r = api.handsfree()) {
            is ApiResult.Ok -> {
                _handsfreeMissing.value = false
                val read = com.jarvis.client.net.Handsfree.readOf(r.value)
                _handsfree.value = read
                followHandsfree(read.available && read.enabled)
            }
            is ApiResult.Failed -> {
                if (r.error is ApiError.NotFound) {
                    _handsfreeMissing.value = true
                    _handsfree.value = null
                    followHandsfree(false)
                }
            }
        }
    }

    /**
     * Starts the service while the mode is armed, stops it otherwise.
     *
     * Started from the FOREGROUND or not at all: Android refuses a
     * foreground-service start from the background, and a refusal there would
     * leave the mode looking armed with nothing reading cards out. A refused
     * start is logged by the service and it stops itself, which clears this
     * flag ([handsfreeServiceEnded]) so [resumeHandsfree] can try again.
     */
    @Volatile
    private var handsfreeServiceOn = false

    private fun followHandsfree(armed: Boolean) {
        val app = appContext ?: return
        if (armed == handsfreeServiceOn) return
        handsfreeServiceOn = armed
        if (armed) {
            if (!com.jarvis.client.service.HandsfreeService.start(app)) handsfreeServiceOn = false
        } else {
            com.jarvis.client.service.HandsfreeService.stop(app)
            _handsfreeNow.value = HandsfreeNow()
        }
    }

    /** Called by [com.jarvis.client.service.HandsfreeService] when it ends, for any reason. */
    fun handsfreeServiceEnded() {
        handsfreeServiceOn = false
        // Nothing waits for the next start: a text sent hours after it was
        // asked for would be worse than one not sent.
        _handsfreeCard.value = null
        _handsfreeCommand.value = null
    }

    /**
     * Atlas came to the front: start hands-free again if the PC says it is on
     * and the service is not there. After a restart the link comes back in the
     * background, where Android refuses a microphone service.
     */
    fun resumeHandsfree() {
        val now = _handsfree.value ?: return
        if (now.available && now.enabled) followHandsfree(true)
    }

    /**
     * The switch, from Settings, chat or Live - ONE entry point.
     *
     * The frozen contract's shape is kept in what the owner is told as well as
     * in what is sent (section 191.3): the PC's own route answers AFTER its
     * enable card has been decided - 200 with `enabled`/`message`, 403 with
     * `error` when the card was declined - so there is no "waiting" state to
     * model here and the switch is never called on before the PC says it is.
     * The state is read back after every answer rather than assumed from the
     * sentence, and that read is what starts or stops the service.
     *
     * ON is held on a stale link ([actionBlocker]) because it decides what
     * Atlas does from now on; OFF is never held, because it only ever narrows.
     */
    suspend fun setHandsfree(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = api.setHandsfree(on)) {
            is ApiResult.Ok -> {
                // Read the PC's own state before saying anything about it: the
                // body's `enabled` and the sentence beside it are the PC's
                // claim, and [refreshHandsfree] is the check.
                refreshHandsfree()
                val armed = _handsfree.value?.enabled == true
                when {
                    !on -> r.value.message ?: com.jarvis.client.net.Handsfree.OFF_DONE
                    armed -> r.value.message ?: com.jarvis.client.net.Handsfree.ON_DONE
                    else -> r.value.error ?: r.value.message
                        ?: com.jarvis.client.net.Handsfree.ON_REFUSED
                }
            }
            is ApiResult.Failed -> if (r.error is ApiError.NotFound) {
                _handsfreeMissing.value = true
                com.jarvis.client.net.Handsfree.NOT_HERE
            } else {
                noticeFor(r.error)
            }
        }
    }

    /**
     * "Turn on/off hands-free" typed in chat or said in Atlas Live
     * ([com.jarvis.client.net.Handsfree.command]).
     *
     * Answered on the phone rather than sent to the model: it is one sentence
     * about one switch, and a model round trip for it would make the switch
     * feel broken when the model is busy. [Asked.STATE] reads the PC again, so
     * "hands-free?" is always the PC's own answer.
     */
    suspend fun handsfreeCommand(asked: com.jarvis.client.net.Handsfree.Asked): String =
        when (asked) {
            com.jarvis.client.net.Handsfree.Asked.ON -> setHandsfree(true)
            com.jarvis.client.net.Handsfree.Asked.OFF -> setHandsfree(false)
            com.jarvis.client.net.Handsfree.Asked.STATE -> {
                refreshHandsfree()
                when {
                    _handsfreeMissing.value -> com.jarvis.client.net.Handsfree.NOT_HERE
                    _handsfree.value?.enabled == true -> com.jarvis.client.net.Handsfree.ON
                    else -> com.jarvis.client.net.Handsfree.OFF
                }
            }
        }


    /**
     * The PC asked for texts (`texts_request`). Nothing is read unless the
     * "Reading texts" switch here is on and Android's permission is granted;
     * otherwise the PC is told why, so the chat can say so. A request from long
     * ago (a replay after reconnecting) is ignored.
     */
    private fun answerTextsRequest(data: kotlinx.serialization.json.JsonElement?) {
        val app = appContext ?: return
        val request = com.jarvis.client.net.PhoneTexts.parse(data) ?: return
        if (com.jarvis.client.net.PhoneTexts.stale(request, System.currentTimeMillis() / 1000.0)) return
        scope.launch(Dispatchers.IO) {
            val why = when {
                !com.jarvis.client.data.PhoneTextsStore(app).on() -> "off"
                !com.jarvis.client.platform.PhoneTextsReader.hasPermission(app) -> "permission"
                else -> ""
            }
            val rows = if (why.isEmpty()) {
                runCatching { com.jarvis.client.platform.PhoneTextsReader.read(app, request) }.getOrNull()
            } else {
                emptyList()
            }
            val body = com.jarvis.client.net.PhoneTexts.answerBody(
                request.id,
                ok = why.isEmpty() && rows != null,
                why = if (rows == null) "failed" else why,
                rows = rows.orEmpty(),
                searched = request.about.isNotBlank() && why.isEmpty() && rows != null,
            )
            api.textsAnswer(body)
        }
    }

    /**
     * "Stop reading remembered answers out loud" / "read everything out loud" /
     * "are you reading everything out loud?", typed in chat or said in Atlas
     * Live ([com.jarvis.client.voice.ReadMemoriesCommand], the owner's decision
     * of 2026-11-07).
     *
     * Answered on the phone rather than sent to the model: the switch is this
     * phone's own preference, so the PC cannot change it and the model has no
     * tool for it - sending it on would get an invented success. Nothing is
     * sent, so a MODEL ANSWER can never toggle it; only the owner's own words
     * reach this parser.
     */
    fun readMemoriesCommand(change: com.jarvis.client.voice.ReadMemoriesCommand.Change): String {
        val on = when (change) {
            com.jarvis.client.voice.ReadMemoriesCommand.Change.ON -> true
            com.jarvis.client.voice.ReadMemoriesCommand.Change.OFF -> false
            com.jarvis.client.voice.ReadMemoriesCommand.Change.ASK ->
                settings.readMemoriesAloud.value
        }
        if (change != com.jarvis.client.voice.ReadMemoriesCommand.Change.ASK) {
            settings.setReadMemoriesAloud(on)
        }
        return when (change) {
            com.jarvis.client.voice.ReadMemoriesCommand.Change.ASK ->
                com.jarvis.client.voice.ReadMemoriesCommand.stateLine(on)
            else -> if (on) com.jarvis.client.voice.ReadMemoriesCommand.SAID_ON
            else com.jarvis.client.voice.ReadMemoriesCommand.SAID_OFF
        }
    }

    /**
     * The same command, read from the owner's OWN words in the typed box
     * ([com.jarvis.client.voice.ReadMemoriesCommand.command]): the line to say,
     * or null when the words are an ordinary question. Nothing is sent when a
     * line comes back, so a model can never toggle this - the parser only ever
     * sees the owner's own sentence.
     */
    fun readMemoriesLocalCommand(text: String?): String? {
        val change = com.jarvis.client.voice.ReadMemoriesCommand.command(text) ?: return null
        return readMemoriesCommand(change)
    }

    /**
     * "Listen while my PC is off" / "don't listen while my PC is off" / the
     * state question ([com.jarvis.client.voice.WakeAwayCommand], 2026-12-13).
     * This phone's own switch, answered here so it works with the PC away and
     * so a model answer can never toggle it.
     */
    fun wakeAwayCommand(change: com.jarvis.client.voice.WakeAwayCommand.Change): String {
        val c = com.jarvis.client.voice.WakeAwayCommand
        return when (change) {
            com.jarvis.client.voice.WakeAwayCommand.Change.ASK -> c.stateLine(settings.wakeAway.value)
            com.jarvis.client.voice.WakeAwayCommand.Change.ON -> { settings.setWakeAway(true); c.SAID_ON }
            com.jarvis.client.voice.WakeAwayCommand.Change.OFF -> { settings.setWakeAway(false); c.SAID_OFF }
        }
    }

    /**
     * "Turn on quick stop" / "turn off quick stop" / the state question
     * ([com.jarvis.client.voice.QuickStop], 2026-12-15): this phone's own
     * switch, answered here like [wakeAwayCommand] so a model answer can never
     * toggle it.
     */
    fun quickStopCommand(change: com.jarvis.client.voice.QuickStop.Change): String {
        val q = com.jarvis.client.voice.QuickStop
        return when (change) {
            com.jarvis.client.voice.QuickStop.Change.ASK -> q.stateLine(settings.quickStop.value)
            com.jarvis.client.voice.QuickStop.Change.ON -> { settings.setQuickStop(true); q.SAID_ON }
            com.jarvis.client.voice.QuickStop.Change.OFF -> { settings.setQuickStop(false); q.SAID_OFF }
        }
    }

    /**
     * "Turn on the phone's model" / "turn off local AI" / "is the phone's model
     * on?", typed in chat or said in Atlas Live
     * ([com.jarvis.client.localai.LocalAiCommand], the owner's ask of
     * 2026-12-12: phone features are adjustable in Settings, by chat and by Live).
     *
     * Answered on the phone rather than sent to the model, for the same reason
     * as [readMemoriesCommand]: the switch is this phone's own preference, so
     * the PC cannot change it and the model has no tool for it. Turning it off
     * also frees a model the fallback may still hold, at once, rather than at
     * the end of the five-minute idle wait.
     */
    fun localAiCommand(change: com.jarvis.client.localai.LocalAiCommand.Change): String {
        val app = appContext ?: return com.jarvis.client.localai.LocalAiCommand.stateLine(false)
        val settings = com.jarvis.client.localai.LocalAiSettings(
            com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
        )
        return when (change) {
            com.jarvis.client.localai.LocalAiCommand.Change.ASK ->
                com.jarvis.client.localai.LocalAiCommand.stateLine(settings.enabled)
            com.jarvis.client.localai.LocalAiCommand.Change.ON -> {
                settings.setEnabled(true)
                com.jarvis.client.localai.LocalAiCommand.SAID_ON
            }
            com.jarvis.client.localai.LocalAiCommand.Change.OFF -> {
                settings.setEnabled(false)
                releasePhoneFallback()
                com.jarvis.client.localai.LocalAiCommand.SAID_OFF
            }
        }
    }

    /**
     * "How far is the download?" about THIS PHONE's own downloads (models and
     * the speech model), or null when it is not ours to answer
     * ([com.jarvis.client.modeldl.DownloadStatus]). The PC cannot see them.
     */
    fun downloadStatusAnswer(text: String?): String? = com.jarvis.client.modeldl.DownloadStatus.answer(
        text,
        com.jarvis.client.modeldl.ModelDownloadAndroid.now(),
        com.jarvis.client.modeldl.SpeechModelDownload.now(),
        pcReachable = _link.value == LinkState.CONNECTED && !phoneOnlyNow(),
        nowMillis = System.nanoTime() / 1_000_000,
    )

    private val phoneUpdating = java.util.concurrent.atomic.AtomicBoolean(false)

    /**
     * "Update my phone" in the owner's own typed or spoken words (or their tap
     * on the PC's offer): runs this phone's own updater and shows how it goes in
     * the chat ([com.jarvis.client.net.PhoneAppUpdate]). False when [text] is
     * not that sentence. Sends nothing to the PC.
     */
    fun startPhoneUpdate(text: String?): Boolean {
        val words = com.jarvis.client.net.PhoneAppUpdate.matches(text)
        val app = appContext
        if (!words || app == null) return false
        scope.launch { runPhoneUpdate(app, text.orEmpty().trim()) }
        return true
    }

    /**
     * "update Atlas" said on this phone with no device named (2026-12-26): the
     * owner's own setting decides ([com.jarvis.client.net.UpdateAtlasMeaning]).
     * Also "when I say update Atlas, ask me", which changes that setting. Returns
     * the line to show or say, or null when the words are not these, so they go
     * to the PC as before. Nothing is started for "ask".
     */
    fun updateAtlasWords(text: String?): String? {
        val m = com.jarvis.client.net.UpdateAtlasMeaning
        val question = text.orEmpty().trim()
        m.setting(text)?.let { mode ->
            settings.setUpdateAtlasMeans(mode)
            val line = m.setLine(mode)
            chat.showPhoneAnswer(question, line)
            return line
        }
        return when (val route = m.route(text, settings.updateAtlasMeans.value)) {
            is com.jarvis.client.net.UpdateAtlasMeaning.Route.Ask -> {
                chat.showPhoneAnswer(question, route.line)
                route.line
            }
            com.jarvis.client.net.UpdateAtlasMeaning.Route.Both -> {
                val app = appContext ?: return null
                scope.launch {
                    // The PC's ONE card first (the "Update Atlas" plate's own
                    // request), then this phone's own updater, in one reply.
                    val pc = runCatching { requestUpdate().text }.getOrElse {
                        "I could not ask the PC for its update card."
                    }
                    runPhoneUpdate(app, question, m.bothLead(pc))
                }
                "Asking the PC for its update card and checking this phone. It shows in the chat."
            }
            com.jarvis.client.net.UpdateAtlasMeaning.Route.NotOurs -> null
        }
    }

    private suspend fun runPhoneUpdate(app: Context, question: String, lead: String = "") {
        val w = com.jarvis.client.net.PhoneAppUpdate
        if (!settings.updateChecks.value) return chat.showPhoneAnswer(question, lead + w.CHECKS_OFF)
        if (!phoneUpdating.compareAndSet(false, true)) return chat.showPhoneAnswer(question, lead + w.ALREADY_RUNNING)
        var shown = lead + w.CHECKING
        fun say(next: String) {
            chat.settleAnswer(question, shown, lead + next)
            shown = lead + next
        }
        try {
            chat.showPhoneAnswer(question, shown)
            updates.checkNow()
            updates.checking.first { !it }
            val state = updates.state.value
            state.problem?.let { return say(w.couldNotCheck(it)) }
            val line = state.newerLine ?: return say(w.newest(BuildConfig.VERSION_NAME))
            if (updates.download.value !is com.jarvis.client.net.UpdateCheck.Download.Ready) {
                say(w.found(line))
                kotlinx.coroutines.coroutineScope {
                    val progress = launch {
                        var tenth = 0
                        updates.download.collect { d ->
                            if (d !is com.jarvis.client.net.UpdateCheck.Download.Fetching) return@collect
                            val now = w.tenth(d.bytes, d.total)
                            if (now > tenth) {
                                tenth = now
                                say(w.downloading(line, com.jarvis.client.net.UpdateCheck.progress(d.bytes, d.total)))
                            }
                        }
                    }
                    updates.download(app)
                    // Another press may already be fetching: wait for its end.
                    updates.download.first { it !is com.jarvis.client.net.UpdateCheck.Download.Fetching }
                    progress.cancel()
                }
            }
            when (val d = updates.download.value) {
                is com.jarvis.client.net.UpdateCheck.Download.Ready -> say(
                    when {
                        !com.jarvis.client.ui.Haptics.appVisible -> w.OPEN_TO_INSTALL
                        updates.install(app) -> w.PROMPT_OPENED
                        else -> w.refused(
                            (updates.download.value as? com.jarvis.client.net.UpdateCheck.Download.Refused)?.why
                                ?: "The install prompt would not open. Try Install under Platform checks.",
                        )
                    },
                )
                is com.jarvis.client.net.UpdateCheck.Download.Refused -> say(w.refused(d.why))
                else -> say(w.newest(BuildConfig.VERSION_NAME))
            }
        } finally {
            phoneUpdating.set(false)
        }
    }

    /** The PC was asked to update this phone: one notification, nothing downloaded. */
    private val updateOffers = LinkedHashSet<String>()

    private fun onPhoneUpdateOffer(data: kotlinx.serialization.json.JsonElement?) {
        val w = com.jarvis.client.net.PhoneAppUpdate
        val offer = w.parseOffer(data as? JsonObject) ?: return
        val context = appContext ?: return
        flushResumePoint()
        val new = synchronized(updateOffers) {
            if (updateOffers.size > 100) updateOffers.clear()
            updateOffers.add(offer.id)
        }
        if (!new || !w.fresh(offer, System.currentTimeMillis() / 1000.0)) return
        com.jarvis.client.service.PhoneUpdateNotifier.post(context)
    }

    /** The one screen task this phone is running, for the Settings row. */
    private val _screenTask = MutableStateFlow(com.jarvis.client.data.AppControl.AskState())
    val screenTask: StateFlow<com.jarvis.client.data.AppControl.AskState> = _screenTask

    /**
     * Screen control's way in (2026-12-25): the owner's OWN typed or spoken
     * words are one of their saved commands ([com.jarvis.client.data.AppCommands]),
     * or name an app on their list and say what to do in it ([text] only
     * ever comes from the composer or the microphone). The line to show, or
     * null for an ordinary message. Nothing goes to the chat model; the PC's
     * planner proposes ONE step and its card comes first, as always.
     */
    fun startScreenTask(text: String?, screenAsks: Boolean = true): String? {
        val app = appContext ?: return null
        playQueueCommand(text)?.let { return it }
        // "Search the play store for ..." (the app finder, 2026-12-26): this
        // phone's own job, typed or said, with or without App control.
        com.jarvis.client.net.PlayStoreSearch.parse(text)?.let { return openPlayStore(app, it) }
        val store = com.jarvis.client.data.AppControlStore(app)
        com.jarvis.client.data.AppCommandWords.parse(text)?.let { return manageCommands(store, it) }
        val commands = com.jarvis.client.data.AppCommands
        val saved = commands.match(text, store.commands())
        if (saved != null) {
            if (!store.optionOn()) return commands.OFF
            val target = store.entries().firstOrNull { it.packageName == saved.packageName }
                ?: return commands.APP_GONE
            if (_screenTask.value.busy) {
                return com.jarvis.client.data.AppControlCommand.ALREADY_RUNNING
            }
            return runScreenTask(saved.phrase, commands.running(saved, target.label)) { onWaiting ->
                com.jarvis.client.service.AppControlExecutor.runSaved(app, target, saved, onWaiting)
            }
        }
        // "Read my screen", "scroll down" (2026-12-30): before the planner, so
        // "open Chrome and scroll down" is not sent to it. The spoken way in
        // has its own ([screenAskSpoken]) and passes screenAsks = false.
        if (screenAsks) screenAskTyped(app, store, text.orEmpty())?.let { return it }
        if (!store.optionOn()) return null
        // Already handled (or left to the chat) by the spoken way in.
        if (!screenAsks && com.jarvis.client.data.ScreenAsk.parse(text) != null) return null
        val hit = com.jarvis.client.data.AppControlCommand.match(text, store.entries()) ?: return null
        val c = com.jarvis.client.data.AppControlCommand
        if (hit.want.length > com.jarvis.client.data.AppControl.WANT_MAX) return c.TOO_LONG
        if (_screenTask.value.busy) return c.ALREADY_RUNNING
        return runScreenTask(hit.want, c.opening(hit.app.label)) { onWaiting ->
            com.jarvis.client.service.AppControlExecutor.askInApp(app, hit.app, hit.want, onWaiting)
        }
    }

    /** "Scroll and read without asking": on waits for the phone's check. */
    private val freeScrollGate = com.jarvis.client.data.FreeScrollGate()

    /** A request to turn it on that the screen should show a check for. */
    val freeScrollAsked = freeScrollGate.asked

    /** Counts saves, so the Settings switch reads the store again. */
    private val _freeScrollChanges = MutableStateFlow(0)
    val freeScrollChanges: StateFlow<Int> = _freeScrollChanges

    /**
     * The one way free scrolling is changed, by the switch, typing or speech.
     * Off is saved at once. On is only asked for: MainActivity runs the check.
     * Returns the line to show.
     */
    fun setFreeScroll(store: com.jarvis.client.data.AppControlStore, on: Boolean): String {
        val s = com.jarvis.client.data.ScreenAsk
        if (!on) {
            freeScrollGate.cancel()
            store.setFreeScroll(false)
            _freeScrollChanges.value += 1
            return s.FREE_OFF_SAID
        }
        if (store.freeScroll()) return s.FREE_ON_SAID
        if (screenLocked()) return s.FREE_LOCKED
        freeScrollGate.request(android.os.SystemClock.elapsedRealtime())
        return s.FREE_ASK_SAID
    }

    /** True when the check for [ask] should be shown now (once, fresh, unlocked). */
    fun takeFreeScrollAsk(ask: com.jarvis.client.data.FreeScrollGate.Ask): Boolean =
        freeScrollGate.take(ask, android.os.SystemClock.elapsedRealtime(), screenLocked())

    /** Only after a passed fingerprint or PIN check. */
    fun freeScrollConfirmed(context: Context, ask: com.jarvis.client.data.FreeScrollGate.Ask) {
        if (!freeScrollGate.stillWanted(ask)) return
        com.jarvis.client.data.AppControlStore(context).setFreeScroll(true)
        _freeScrollChanges.value += 1
        setNotice(com.jarvis.client.data.ScreenAsk.FREE_ON_SAID)
    }

    /** A read or scroll the owner asked for, worked out on this phone. */
    private sealed interface ScreenWork {
        /** Not one: the words go on as an ordinary message. */
        data object NotOne : ScreenWork

        /** Answered with a line alone; nothing is read or scrolled. */
        data class Say(val line: String) : ScreenWork

        data class Go(
            val target: com.jarvis.client.data.AppControl.AppEntry,
            val up: Boolean?,
            val read: Boolean,
        ) : ScreenWork
    }

    /**
     * What the owner's OWN words ([text]) ask of this phone's screen
     * ([com.jarvis.client.data.ScreenAsk]), and in which listed app. Turning
     * free scrolling on or off is done here; reading and scrolling are not.
     */
    private fun screenWork(
        store: com.jarvis.client.data.AppControlStore,
        text: String,
    ): ScreenWork {
        val s = com.jarvis.client.data.ScreenAsk
        val asked = s.parse(text) ?: return ScreenWork.NotOne
        if (asked is com.jarvis.client.data.ScreenAsk.Asked.Free) {
            return ScreenWork.Say(setFreeScroll(store, asked.on))
        }
        if (asked is com.jarvis.client.data.ScreenAsk.Asked.IsFree) {
            return ScreenWork.Say(if (store.freeScroll()) s.FREE_ON_SAID else s.FREE_OFF_SAID)
        }
        // A "Look at this" already held answers a question about the screen.
        if (asked is com.jarvis.client.data.ScreenAsk.Asked.Read && asked.app.isEmpty() && com.jarvis.client.net.ScreenLook.isHeld()) {
            return ScreenWork.NotOne
        }
        if (!store.optionOn()) {
            // Without "phone" in it, "what's on my screen" may mean the PC's.
            return if (s.saysPhone(text)) ScreenWork.Say(s.OFF_SAID) else ScreenWork.NotOne
        }
        val name = when (asked) {
            is com.jarvis.client.data.ScreenAsk.Asked.Read -> asked.app
            is com.jarvis.client.data.ScreenAsk.Asked.Scroll -> asked.app
            else -> ""
        }
        val entries = store.entries()
        val target = if (name.isNotEmpty()) {
            com.jarvis.client.data.AppCommandWords.appNamed(name, entries)
                ?: return ScreenWork.Say(s.notListed(name))
        } else {
            val service = com.jarvis.client.service.JarvisAccessibilityService.instance()
                ?: return ScreenWork.Say(
                    com.jarvis.client.data.AppControl.said(
                        com.jarvis.client.data.AppControl.Why.NO_SERVICE,
                    ),
                )
            val pkg = service.frontOtherApp().ifEmpty { service.lastOtherApp }
            if (pkg.isEmpty()) return ScreenWork.Say(s.NO_APP)
            entries.firstOrNull { it.packageName == pkg }
                ?: return ScreenWork.Say(s.notListed(store.labelOf(pkg)))
        }
        if (_screenTask.value.busy) return ScreenWork.Say(s.BUSY)
        return if (asked is com.jarvis.client.data.ScreenAsk.Asked.Scroll) {
            ScreenWork.Go(target, asked.up, asked.thenRead)
        } else {
            ScreenWork.Go(target, null, true)
        }
    }

    /**
     * Runs one read or scroll. Words that were read are held for the ONE
     * question that asked ([com.jarvis.client.net.ScreenLook]), which then goes
     * to the PC as outside text and stays on its own models. Returns the line
     * to show, or null when the words are held and the question should be sent.
     */
    private suspend fun doScreenWork(
        context: Context,
        work: ScreenWork.Go,
        said: String,
        onWaiting: (String) -> Unit,
    ): String? {
        val label = work.target.label
        _screenTask.value = _screenTask.value.copy(
            phase = com.jarvis.client.data.AppControl.AskPhase.ASKING,
            sentence = if (work.up == null) {
                com.jarvis.client.data.ScreenAsk.reading(label)
            } else {
                com.jarvis.client.data.ScreenAsk.scrolling(label, work.up)
            },
        )
        var line: String? = null
        var phase = com.jarvis.client.data.AppControl.AskPhase.IDLE
        try {
            val reply = com.jarvis.client.service.AppControlExecutor.screen(
                context, work.target, work.up, work.read, said, onWaiting,
            )
            when (reply) {
                is com.jarvis.client.service.AppControlExecutor.Reply.Seen -> {
                    phase = com.jarvis.client.data.AppControl.AskPhase.DONE
                    com.jarvis.client.net.ScreenLook.hold(
                        app = reply.app,
                        words = reply.words.text,
                        outline = reply.words.outline,
                        consume = true,
                        askedFor = said,
                    )
                }
                is com.jarvis.client.service.AppControlExecutor.Reply.Done -> {
                    phase = com.jarvis.client.data.AppControl.AskPhase.DONE
                    line = reply.sentence
                }
                is com.jarvis.client.service.AppControlExecutor.Reply.Stopped -> line = reply.sentence
                is com.jarvis.client.service.AppControlExecutor.Reply.Refused -> {
                    phase = com.jarvis.client.data.AppControl.AskPhase.REFUSED
                    line = reply.sentence
                }
            }
        } finally {
            _screenTask.value = _screenTask.value.copy(phase = phase, sentence = line.orEmpty())
        }
        return line
    }

    /** The typed way in: the line to show at once, or null for an ordinary message. */
    private fun screenAskTyped(
        context: Context,
        store: com.jarvis.client.data.AppControlStore,
        text: String,
        provenance: String = com.jarvis.client.net.Provenance.TYPED,
    ): String? {
        val work = when (val w = screenWork(store, text)) {
            ScreenWork.NotOne -> return null
            is ScreenWork.Say -> return w.line
            is ScreenWork.Go -> w
        }
        // Typed in Atlas with the other app behind it: come back to show the answer.
        val fromAtlas = com.jarvis.client.service.JarvisAccessibilityService.instance()
            ?.frontOtherApp().orEmpty().isEmpty()
        val first = if (work.up == null) {
            com.jarvis.client.data.ScreenAsk.reading(work.target.label)
        } else {
            com.jarvis.client.data.ScreenAsk.scrolling(work.target.label, work.up)
        }
        scope.launch {
            val line = doScreenWork(context, work, text) { setNotice(it) }
            if (fromAtlas && work.read) {
                com.jarvis.client.service.JarvisAccessibilityService.instance()
                    ?.openApp(context.packageName)
            }
            if (line == null) {
                sendTypedChat(text, provenance = provenance)
            } else {
                chat.showPhoneAnswer(text, line)
                setNotice(line)
            }
        }
        return first
    }

    /**
     * The spoken way in (Atlas Live and "hey Atlas"): the sentence to say
     * instead of asking the PC, or null to ask as usual - with the screen's
     * words held when this was a read. With "every time" the card can wait, so
     * that runs on its own and the answer arrives in the chat.
     */
    suspend fun screenAskSpoken(text: String): String? {
        val context = appContext ?: return null
        val store = com.jarvis.client.data.AppControlStore(context)
        // A command he saved under these words wins.
        if (com.jarvis.client.data.AppCommands.match(text, store.commands()) != null) return null
        val work = when (val w = screenWork(store, text)) {
            ScreenWork.NotOne -> return null
            is ScreenWork.Say -> return w.line
            is ScreenWork.Go -> w
        }
        if (!store.freeScroll()) return screenAskTyped(context, store, text, com.jarvis.client.net.Provenance.VOICE)
        return doScreenWork(context, work, text) { setNotice(it) }
    }

    /** Saved commands changed by typing or saying it; answered by the phone alone. */
    private fun manageCommands(
        store: com.jarvis.client.data.AppControlStore,
        asked: com.jarvis.client.data.AppCommandWords.Asked,
    ): String {
        val w = com.jarvis.client.data.AppCommandWords
        return when (asked) {
            com.jarvis.client.data.AppCommandWords.Asked.ListThem -> w.listed(store.commands(), store.entries().associate { it.packageName to it.label })
            com.jarvis.client.data.AppCommandWords.Asked.IsItOn -> if (store.optionOn()) w.IS_ON_YES else w.IS_ON_NO
            is com.jarvis.client.data.AppCommandWords.Asked.Switch -> {
                store.setOption(asked.on)
                if (asked.on) w.SWITCHED_ON else w.SWITCHED_OFF
            }
            is com.jarvis.client.data.AppCommandWords.Asked.Remove -> {
                val key = com.jarvis.client.data.AppCommands.key(asked.phrase)
                val found = store.commands()
                    .firstOrNull { com.jarvis.client.data.AppCommands.key(it.phrase) == key }
                if (found == null) {
                    w.noSuch(asked.phrase)
                } else {
                    store.removeCommand(found.phrase)
                    w.removed(found.phrase)
                }
            }
            is com.jarvis.client.data.AppCommandWords.Asked.Add -> addSpokenCommand(store, asked)
        }
    }

    private fun addSpokenCommand(
        store: com.jarvis.client.data.AppControlStore,
        asked: com.jarvis.client.data.AppCommandWords.Asked.Add,
    ): String {
        val w = com.jarvis.client.data.AppCommandWords
        val app = appContext ?: return w.notListed(asked.app)
        val target = w.appNamed(asked.app, store.entries()) ?: return w.notListed(asked.app)
        val shortcut = if (asked.shortcut.isBlank()) {
            null
        } else {
            val want = com.jarvis.client.data.AppCommands.key(asked.shortcut)
            com.jarvis.client.platform.OtherAppShortcuts.list(app, target.packageName)
                .firstOrNull { com.jarvis.client.data.AppCommands.key(it.label) == want }
                ?: return w.noShortcut(asked.shortcut, target.label)
        }
        val command = com.jarvis.client.data.AppCommands.Command(
            phrase = asked.phrase,
            packageName = target.packageName,
            press = asked.press,
            shortcutId = shortcut?.id.orEmpty(),
            shortcutLabel = shortcut?.label.orEmpty(),
        )
        val result = store.addCommand(command)
        return result.error ?: w.saved(result.commands.last(), target.label)
    }

    /** One screen task: [want] is the chat line it answers, [first] what it says at once. */
    private fun runScreenTask(
        want: String,
        first: String,
        task: suspend ((String) -> Unit) -> com.jarvis.client.service.AppControlExecutor.Reply,
    ): String {
        _screenTask.value = _screenTask.value.copy(
            phase = com.jarvis.client.data.AppControl.AskPhase.ASKING,
            sentence = first,
        )
        scope.launch {
            var shown = first
            fun say(phase: com.jarvis.client.data.AppControl.AskPhase, next: String) {
                chat.settleAnswer(want, shown, next)
                shown = next
                _screenTask.value = _screenTask.value.copy(phase = phase, sentence = next)
            }
            chat.showPhoneAnswer(want, first)
            try {
                val reply = task { say(com.jarvis.client.data.AppControl.AskPhase.WAITING, it) }
                when (reply) {
                    is com.jarvis.client.service.AppControlExecutor.Reply.Done -> {
                        _screenTask.value = _screenTask.value.copy(everPerformed = true)
                        say(com.jarvis.client.data.AppControl.AskPhase.DONE, reply.sentence)
                    }
                    is com.jarvis.client.service.AppControlExecutor.Reply.Stopped ->
                        say(com.jarvis.client.data.AppControl.AskPhase.IDLE, reply.sentence)
                    is com.jarvis.client.service.AppControlExecutor.Reply.Refused ->
                        say(com.jarvis.client.data.AppControl.AskPhase.REFUSED, reply.sentence)
                    // Only a read asks for words, and it does not come this way.
                    is com.jarvis.client.service.AppControlExecutor.Reply.Seen -> Unit
                }
            } finally {
                // Never left "busy": a failed run must not block the next one.
                if (_screenTask.value.busy) {
                    say(com.jarvis.client.data.AppControl.AskPhase.IDLE, "The screen task ended early. Nothing more will run.")
                }
            }
        }
        return first
    }

    /** Opens Google Play's search on this phone. Installs and buys nothing. */
    private fun openPlayStore(app: Context, words: String): String {
        val opened = listOf(
            com.jarvis.client.net.PlayStoreSearch.marketUri(words),
            com.jarvis.client.net.PlayStoreSearch.webUri(words),
        ).any { address ->
            runCatching {
                app.startActivity(
                    android.content.Intent(
                        android.content.Intent.ACTION_VIEW,
                        android.net.Uri.parse(address),
                    ).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            }.isSuccess
        }
        return if (opened) com.jarvis.client.net.PlayStoreSearch.opening(words)
        else com.jarvis.client.net.PlayStoreSearch.FAILED
    }

    // ---- Choosing, downloading and testing the phone's model by asking
    // (phonemodel/PhoneModelChat.kt, 2026-12-27) ------------------------------

    private val _phoneModelCard = MutableStateFlow<com.jarvis.client.phonemodel.PhoneModelCard?>(null)

    /** The card under the chat for the phone's model, or null. */
    val phoneModelCard: StateFlow<com.jarvis.client.phonemodel.PhoneModelCard?> = _phoneModelCard

    private var phoneModelHolder: com.jarvis.client.phonemodel.PhoneModelChat? = null

    @Synchronized
    private fun phoneModel(): com.jarvis.client.phonemodel.PhoneModelChat? {
        phoneModelHolder?.let { return it }
        val app = appContext ?: return null
        val made = com.jarvis.client.phonemodel.PhoneModelChat(
            com.jarvis.client.phonemodel.PhoneModelAndroid(
                app = app,
                speedTester = { name -> phoneFallback(app).speedTest(name) },
                turnOn = { localAiCommand(com.jarvis.client.localai.LocalAiCommand.Change.ON) },
                isPhoneOnly = { phoneOnlyNow() },
                askPc = { words -> scope.launch { sendTypedChat(words) } },
            ),
            scope,
        )
        scope.launch { made.card.collect { _phoneModelCard.value = it } }
        phoneModelHolder = made
        return made
    }

    /**
     * The reply to a sentence about the model on this phone, or null when it is
     * an ordinary question. Only ever given the owner's own typed or spoken
     * words, never a model's answer.
     */
    suspend fun phoneModelAnswer(text: String): String? = phoneModel()?.answer(text)

    /** True when [text] is about the phone's model: it is answered here and not sent to the PC. */
    fun phoneModelTyped(text: String?): Boolean {
        val words = text?.trim().orEmpty()
        val model = phoneModel() ?: return false
        if (!model.claims(words)) return false
        scope.launch {
            val line = model.answer(words) ?: return@launch
            chat.showPhoneAnswer(words, line)
        }
        return true
    }

    /** A button on the phone-model card: its label is what was "asked". */
    private fun phoneModelTap(label: String, act: suspend (com.jarvis.client.phonemodel.PhoneModelChat) -> String?) {
        val model = phoneModel() ?: return
        scope.launch {
            val line = act(model) ?: return@launch
            chat.showPhoneAnswer(label, line)
        }
    }

    fun phoneModelThisPhone(original: String) =
        phoneModelTap(com.jarvis.client.phonemodel.PhoneModelWords.THIS_PHONE) { it.onPhone(original) }

    fun phoneModelMyPc(original: String) {
        phoneModel()?.onPc(original)
    }

    fun phoneModelNeed(label: String, need: com.jarvis.client.phonemodel.Need) =
        phoneModelTap(label) { it.onNeed(need) }

    fun phoneModelDownload() =
        phoneModelTap(com.jarvis.client.phonemodel.PhoneModelWords.DOWNLOAD) { it.onDownload() }

    fun phoneModelTest() {
        phoneModel()?.onTest()
    }

    fun phoneModelUseForQuick() {
        phoneModel()?.onUseForQuick()
    }

    fun phoneModelDismiss() {
        phoneModel()?.dismiss()
    }

    /**
     * Every sentence about one of THIS PHONE's own switches, read from the
     * owner's own words in the typed box: the line to show, or null when the
     * words are an ordinary question for the PC. Nothing is sent when a line
     * comes back, so a model can never flip one of these switches.
     */
    fun phoneLocalCommand(text: String?, spoken: Boolean = false, own: Boolean = true): String? {
        playQueueCommand(text)?.let { return it }
        readMemoriesLocalCommand(text)?.let { return it }
        phoneExtrasCommand(text)?.let { return it }
        com.jarvis.client.voice.WakeAwayCommand.command(text)?.let { return wakeAwayCommand(it) }
        com.jarvis.client.data.NotificationDigestCommand.command(text)?.let {
            return notificationDigestCommand(it)
        }
        com.jarvis.client.voice.QuickStop.command(text)?.let { return quickStopCommand(it) }
        com.jarvis.client.offline.PhoneToolsCommand.command(text)?.let { return phoneToolsCommand(it) }
        text?.let { com.jarvis.client.offline.speech.PhoneSpeechCommand.parse(it) }?.let { return phoneSpeechCommand(it) }
        com.jarvis.client.localai.LocalAiCommand.command(text)?.let { return localAiCommand(it) }
        downloadStatusAnswer(text)?.let { return it }
        com.jarvis.client.offline.PhoneChatsCommand.command(text)?.let { asked ->
            phoneChatsCommand(asked)?.let { return it }
        }
        // Automations (2026-12-27): this phone only, so these are answered
        // here whether or not the PC is up. A new one is only a draft.
        com.jarvis.client.data.PhoneAutomationCommand.command(text)?.let {
            return phoneAutomationCommand(it)
        }
        com.jarvis.client.data.PhoneAutomations.parse(text) { java.util.UUID.randomUUID().toString() }
            ?.let { return phoneAutomationDraft(it) }
        com.jarvis.client.cloud.CloudBackupCommand.command(text)?.let { return cloudBackupCommand(it) }
        com.jarvis.client.offline.PhoneOfflineCommand.command(text)?.let { return phoneOfflineCommand(it) }
        com.jarvis.client.localai.ConnectedHelpCommand.command(text)?.let { return connectedHelpCommand(it) }
        com.jarvis.client.screenshots.ScreenshotCommand.parse(text)?.let { asked ->
            screenshotCommand(asked)?.let { return it }
        }
        // Timers, alarms, reminders and notes on the phone alone - ONLY while
        // the PC cannot be reached (2026-12-14). With the link up the words go
        // to the PC, whose own tools and cards own these jobs.
        if (_link.value != LinkState.CONNECTED) phoneToolAnswer(text, spoken, own)?.let { return it }
        return null
    }

    /** The sentences about the chats this phone keeps; null when the PC should answer. */
    private fun phoneChatsCommand(asked: com.jarvis.client.offline.PhoneChatsCommand.Ask): String? {
        val w = com.jarvis.client.offline.PhoneChatsWords
        val app = appContext ?: return null
        val chats = com.jarvis.client.offline.PhoneChatsAndroid
        return when (asked) {
            is com.jarvis.client.offline.PhoneChatsCommand.Ask.Keep -> {
                chats.settings(app).keep = asked.on
                if (asked.on) w.SAID_ON else w.SAID_OFF
            }
            com.jarvis.client.offline.PhoneChatsCommand.Ask.State -> w.stateLine(chats.settings(app).keep)
            com.jarvis.client.offline.PhoneChatsCommand.Ask.Clear -> w.SAID_CLEAR
            is com.jarvis.client.offline.PhoneChatsCommand.Ask.Search -> {
                // "search my chats" is the PC's while there is one to ask.
                if (!asked.onlyPhone && !phoneOnlyNow() && _link.value == LinkState.CONNECTED) return null
                if (privateListsHidden) return w.SEARCH_HIDDEN
                val notes = runCatching {
                    com.jarvis.client.offline.PhoneToolsAndroid.notes(app).all()
                }.getOrDefault(emptyList())
                val hits = com.jarvis.client.offline.PhoneChats.search(asked.query, chats.store(app).all(), notes)
                val format = java.time.format.DateTimeFormatter.ofPattern("MMM d")
                w.found(hits) { at ->
                    format.format(java.time.Instant.ofEpochMilli(at).atZone(java.time.ZoneId.systemDefault()))
                }
            }
        }
    }

    /** Keeps a new automation as a draft; it runs only after the owner's tap. */
    private fun phoneAutomationDraft(parsed: com.jarvis.client.data.PhoneAutomations.Parsed): String {
        val w = com.jarvis.client.data.PhoneAutomationWords
        val draft = when (parsed) {
            is com.jarvis.client.data.PhoneAutomations.Parsed.Refuse -> return parsed.why
            is com.jarvis.client.data.PhoneAutomations.Parsed.Draft -> parsed.automation
        }
        val app = appContext ?: return w.NONE
        // A draft is stored for later, which an Incognito chat never does.
        if (chat.temporary.value) return w.INCOGNITO
        val store = com.jarvis.client.data.PhoneAutomationStore(app)
        return when (val added = com.jarvis.client.data.PhoneAutomations.add(store.all(), draft)) {
            is com.jarvis.client.data.PhoneAutomations.Added.Yes -> {
                store.save(added.list)
                w.drafted(draft)
            }
            is com.jarvis.client.data.PhoneAutomations.Added.Already -> w.already(added.automation)
            com.jarvis.client.data.PhoneAutomations.Added.Full -> w.FULL
        }
    }

    /** "show my automations", "turn off automations", "delete the gym automation". */
    private fun phoneAutomationCommand(asked: com.jarvis.client.data.PhoneAutomationCommand.Ask): String {
        val w = com.jarvis.client.data.PhoneAutomationWords
        val app = appContext ?: return w.NONE
        val store = com.jarvis.client.data.PhoneAutomationStore(app)
        val alerts = com.jarvis.client.service.PhoneAutomationAlerts
        val reminders = com.jarvis.client.data.PlaceReminderStore(app)
        return when (asked) {
            com.jarvis.client.data.PhoneAutomationCommand.Ask.Show ->
                w.listed(store.all(), reminders.all(), store.enabled)
            com.jarvis.client.data.PhoneAutomationCommand.Ask.State -> w.stateLine(store.enabled)
            is com.jarvis.client.data.PhoneAutomationCommand.Ask.Turn -> {
                store.enabled = asked.on
                alerts.registerAll(app)
                w.stateLine(asked.on)
            }
            is com.jarvis.client.data.PhoneAutomationCommand.Ask.Delete -> {
                val places = com.jarvis.client.data.PhoneAutomations
                val key = places.placeKey(asked.place)
                val all = store.all()
                val gone = all.filter { places.placeKey(it.place) == key }
                gone.forEach { alerts.unregister(app, it.id) }
                if (gone.isNotEmpty()) store.save(all - gone.toSet())
                val saved = reminders.all()
                val dropped = saved.filter { places.placeKey(it.place) == key }
                dropped.forEach { com.jarvis.client.service.PlaceAlerts.unregister(app, it.id) }
                if (dropped.isNotEmpty()) reminders.save(saved - dropped.toSet())
                w.deleted(gone, dropped, asked.place)
            }
        }
    }

    /** "turn on the Atlas panel" and the rest ([com.jarvis.client.data.PhoneExtrasCommand]). */
    fun phoneExtrasCommand(text: String?): String? {
        val asked = com.jarvis.client.data.PhoneExtrasCommand.command(text) ?: return null
        if (!::settings.isInitialized) return null
        if (phoneOnlyNow() && asked.change != com.jarvis.client.data.PhoneExtrasCommand.Change.OFF) {
            return com.jarvis.client.data.PhoneExtrasCommand.NEEDS_PC
        }
        when (asked.change) {
            com.jarvis.client.data.PhoneExtrasCommand.Change.ON -> settings.setExtra(asked.switch, true)
            com.jarvis.client.data.PhoneExtrasCommand.Change.OFF -> settings.setExtra(asked.switch, false)
            com.jarvis.client.data.PhoneExtrasCommand.Change.ASK -> Unit
        }
        return com.jarvis.client.data.PhoneExtrasCommand.line(
            asked.switch, asked.change, settings.extraOn(asked.switch),
        )
    }

    /**
     * The car's or headphones' Bluetooth connecting ([com.jarvis.client.data.PhoneTriggers]),
     * seen in Android's own audio device list, so no Bluetooth permission is
     * asked. Watched for the life of the process, which the link's own
     * service keeps alive.
     */
    private fun watchBluetooth(app: Context) {
        val audio = app.getSystemService(android.media.AudioManager::class.java) ?: return
        // What is connected now: Android reports these as "added" when the
        // watch starts, and they did not just connect.
        val present = java.util.Collections.synchronizedSet(
            com.jarvis.client.platform.BluetoothAudio.names(audio).toMutableSet(),
        )
        val watch = object : android.media.AudioDeviceCallback() {
            override fun onAudioDevicesAdded(added: Array<out android.media.AudioDeviceInfo>?) {
                for (name in com.jarvis.client.platform.BluetoothAudio.names(added.orEmpty())) {
                    if (!present.add(name) || !::settings.isInitialized) continue
                    com.jarvis.client.data.PhoneTriggers.kindFor(
                        name, settings.triggerCar.value, settings.triggerHeadphones.value,
                    )?.let { runTrigger(it) }
                }
            }

            override fun onAudioDevicesRemoved(removed: Array<out android.media.AudioDeviceInfo>?) {
                present.retainAll(com.jarvis.client.platform.BluetoothAudio.names(audio))
            }
        }
        runCatching {
            audio.registerAudioDeviceCallback(watch, android.os.Handler(android.os.Looper.getMainLooper()))
        }
    }

    /** When each trigger last read, this run of the app. */
    private val triggerLast = java.util.concurrent.ConcurrentHashMap<com.jarvis.client.data.PhoneTriggers.Kind, Long>()

    /** One of the phone's own triggers fired. Reads only; sends and changes nothing. */
    fun runTrigger(kind: com.jarvis.client.data.PhoneTriggers.Kind) {
        if (!::settings.isInitialized || !settings.extraOn(kind.switch)) return
        // One at a time: a device can report "connected" twice in a moment.
        if (!triggerRunning.add(kind)) return
        scope.launch {
            try {
                readTrigger(kind)
            } finally {
                triggerRunning.remove(kind)
            }
        }
    }

    /** Keeps one of the phone's own answers on this phone (offline/PhoneChats.kt). */
    private fun keepPhoneChat(question: String, answer: String, picture: Boolean) {
        val app = appContext ?: return
        // Incognito chats are never kept, and questions about the saved chats
        // themselves would only fill the list with copies of it.
        if (chat.temporary.value || !com.jarvis.client.offline.PhoneChatsAndroid.settings(app).keep) return
        if (com.jarvis.client.offline.PhoneChatsCommand.command(question) != null) return
        val asked = if (picture) "[Photo] $question" else question
        scope.launch(kotlinx.coroutines.Dispatchers.IO) {
            val kept = com.jarvis.client.offline.PhoneChatsAndroid.store(app)
                .add(asked, answer, System.currentTimeMillis())
            if (kept) com.jarvis.client.offline.PhoneChatsAndroid.changed()
        }
    }

    private val triggerRunning = java.util.concurrent.ConcurrentHashMap.newKeySet<com.jarvis.client.data.PhoneTriggers.Kind>()

    /** A phone or internet call is ringing or going: never read over it. */
    private fun inCall(app: Context): Boolean {
        val mode = app.getSystemService(android.media.AudioManager::class.java)?.mode
        return mode != null && mode != android.media.AudioManager.MODE_NORMAL
    }

    /** Whether a trigger may read the details out, not only that something is there. */
    private fun mayReadInFull(): Boolean =
        !screenLocked() &&
            !appLockWouldLock(SystemClock.elapsedRealtime(), settings.security.value) &&
            !settings.security.value.privateLists

    private suspend fun readTrigger(kind: com.jarvis.client.data.PhoneTriggers.Kind) {
        val rules = com.jarvis.client.data.PhoneTriggers
        val app = appContext ?: return
        if (!isPaired() || phoneOnlyNow() || liveOnHere()) return
        val now = SystemClock.elapsedRealtime()
        if (!rules.due(kind, now, triggerLast[kind])) return
        if (kind == com.jarvis.client.data.PhoneTriggers.Kind.NIGHT) {
            if (!rules.isNight(java.time.LocalTime.now().hour)) return
            // Do Not Disturb at night means quiet. (The car is left out: a
            // phone's driving mode turns Do Not Disturb on by itself.)
            val filter = app.getSystemService(android.app.NotificationManager::class.java)
                ?.currentInterruptionFilter
            if (filter != android.app.NotificationManager.INTERRUPTION_FILTER_ALL) return
        } else {
            // Give the car or headphones a moment to take the sound.
            delay(4_000L)
        }
        if (inCall(app) || voice.speakerBusy() || _readingAloud.value) return
        startStream()
        kotlinx.coroutines.withTimeoutOrNull(20_000L) { link.first { it == LinkState.CONNECTED } } ?: return
        val missed = kind != com.jarvis.client.data.PhoneTriggers.Kind.CAR
        val words = if (missed && !mayReadInFull()) {
            // Asking the PC "what did I miss?" counts as having looked, so
            // it is only asked when the answer can be read out.
            rules.MISSED_UNREAD
        } else {
            val answer = api.briefingNow(missed = missed)
            val body = (answer as? com.jarvis.client.net.ApiResult.Ok)?.value ?: return
            val view = if (missed) {
                com.jarvis.client.net.Briefing.readMissed(body)
            } else {
                com.jarvis.client.net.Briefing.parse(body)
            }
            // Asked again now, not at the trigger: the phone may have locked since.
            rules.spoken(kind, view?.briefing ?: return, mayReadInFull())
        }
        if (inCall(app) || voice.speakerBusy() || _readingAloud.value || !settings.extraOn(kind.switch)) return
        val pieces = com.jarvis.client.voice.ReadAloud.sentences(words)
        if (pieces.isEmpty()) return
        triggerLast[kind] = now
        speakAloud(pieces)
    }

    /**
     * What Atlas in the car reads ([com.jarvis.client.service.CarMediaService]):
     * the brief or what was missed, or null when the PC cannot be reached.
     * A read: nothing is sent or changed.
     */
    suspend fun carWords(missed: Boolean): String? {
        if (!::settings.isInitialized || !isPaired() || phoneOnlyNow()) return null
        val full = com.jarvis.client.service.CarMediaRules.full(settings.security.value.privateLists)
        // Not asked when it cannot be read out: asking counts as having looked.
        if (missed && !full) return com.jarvis.client.data.PhoneTriggers.MISSED_UNREAD
        startStream()
        kotlinx.coroutines.withTimeoutOrNull(15_000L) { link.first { it == LinkState.CONNECTED } } ?: return null
        val body = (api.briefingNow(missed = missed) as? com.jarvis.client.net.ApiResult.Ok)?.value ?: return null
        val view = if (missed) {
            com.jarvis.client.net.Briefing.readMissed(body)
        } else {
            com.jarvis.client.net.Briefing.parse(body)
        }
        val brief = view?.briefing ?: return null
        val kind = if (missed) {
            com.jarvis.client.data.PhoneTriggers.Kind.HEADPHONES
        } else {
            com.jarvis.client.data.PhoneTriggers.Kind.CAR
        }
        return com.jarvis.client.data.PhoneTriggers.spoken(kind, brief, full)
    }

    /** One sentence in the PC's voice, for a caller that plays it itself. */
    suspend fun sayWords(piece: String): com.jarvis.client.net.ApiResult<com.jarvis.client.net.SaidAloud> =
        api.say(piece)

    /** A typed question from a screen that may close before the answer (the assistant panel). */
    fun sendTypedChatSoon(words: String) {
        scope.launch { sendTypedChat(words) }
    }

    /**
     * "Search my screenshots for ..." and friends
     * ([com.jarvis.client.screenshots.ScreenshotCommand]): this phone's own
     * screenshots, so the words go no further than the phone. While they are
     * off and the PC is connected, the words go to the PC, which searches its
     * own Screenshots folder.
     */
    private fun screenshotCommand(asked: com.jarvis.client.screenshots.ScreenshotCommand.Asked): String? {
        val app = appContext ?: return null
        val w = com.jarvis.client.screenshots.ScreenshotWords
        val store = com.jarvis.client.screenshots.ScreenshotStore
        val asks = com.jarvis.client.screenshots.ScreenshotAsks
        if (!store.isOn(app)) {
            if (_link.value == LinkState.CONNECTED) return null
            asks.ask(com.jarvis.client.screenshots.ScreenshotAsks.Show())
            return w.NOT_ON
        }
        return when (asked) {
            is com.jarvis.client.screenshots.ScreenshotCommand.Asked.Search -> {
                asks.ask(com.jarvis.client.screenshots.ScreenshotAsks.Show(query = asked.query))
                w.searching(asked.query)
            }
            is com.jarvis.client.screenshots.ScreenshotCommand.Asked.Show -> {
                asks.ask(com.jarvis.client.screenshots.ScreenshotAsks.Show(kind = asked.kind))
                w.SHOWING_ALL
            }
            com.jarvis.client.screenshots.ScreenshotCommand.Asked.ReadNew -> {
                asks.ask(com.jarvis.client.screenshots.ScreenshotAsks.Show())
                w.READING
            }
            // Notes and collections go too, so a tap on the screen confirms it.
            com.jarvis.client.screenshots.ScreenshotCommand.Asked.Forget -> {
                asks.ask(com.jarvis.client.screenshots.ScreenshotAsks.Show(forget = true))
                w.CONFIRM_FORGET
            }
            com.jarvis.client.screenshots.ScreenshotCommand.Asked.TurnOff -> {
                store.setOn(app, false)
                com.jarvis.client.screenshots.ScreenshotWorker.sync(app)
                w.OFF_NOW
            }
        }
    }

    /**
     * "Play this, then that, then pause 5 minutes" and "skip" / "stop the
     * queue": this phone's own play queue
     * ([com.jarvis.client.service.PlayQueuePhone]), with or without the PC.
     * The owner's own typed or spoken words only; "on my PC" goes to the PC.
     */
    private fun playQueueCommand(text: String?): String? {
        val app = appContext ?: return null
        return com.jarvis.client.service.PlayQueuePhone.handle(app, text, _link.value == LinkState.CONNECTED)
    }

    /** "turn on/off the free cloud" / "is the free cloud on?" ([com.jarvis.client.cloud.CloudBackupCommand]). */
    fun cloudBackupCommand(change: com.jarvis.client.cloud.CloudBackupCommand.Change): String {
        val w = com.jarvis.client.cloud.CloudWords
        val app = appContext ?: return w.stateLine(false)
        val cloud = com.jarvis.client.cloud.PhoneCloudAndroid
        if (phoneOnlyNow()) {
            val alone = com.jarvis.client.cloud.PhoneOnlyCloudAndroid
            val words = com.jarvis.client.cloud.PhoneOnlyCloud
            return when (change) {
                com.jarvis.client.cloud.CloudBackupCommand.Change.ASK ->
                    if (alone.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF) words.IS_OFF
                    else "The cloud is on: ${alone.level(app).label.lowercase()}."
                // Turned on by words, it starts at the most careful level.
                com.jarvis.client.cloud.CloudBackupCommand.Change.ON -> {
                    if (alone.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF) alone.setLevel(app, com.jarvis.client.cloud.PhoneOnlyCloud.Level.ASK)
                    if (alone.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.FIRST) words.ALREADY_FIRST
                    else words.NOW_ASK
                }
                com.jarvis.client.cloud.CloudBackupCommand.Change.OFF -> {
                    alone.setLevel(app, com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF)
                    words.NOW_OFF
                }
            }
        }
        return when (change) {
            com.jarvis.client.cloud.CloudBackupCommand.Change.ASK -> w.stateLine(cloud.settings(app).enabled)
            com.jarvis.client.cloud.CloudBackupCommand.Change.ON -> { cloud.setEnabled(app, true); w.SAID_ON }
            com.jarvis.client.cloud.CloudBackupCommand.Change.OFF -> { cloud.setEnabled(app, false); w.SAID_OFF }
        }
    }

    /** "turn on/off phone offline" / "is phone offline on?" ([com.jarvis.client.offline.PhoneOfflineCommand]). */
    fun phoneOfflineCommand(change: com.jarvis.client.offline.PhoneOfflineCommand.Change): String {
        val w = com.jarvis.client.offline.PhoneOfflineWords
        val offline = com.jarvis.client.offline.PhoneOfflineAndroid
        val app = appContext ?: return w.stateLine(offline.isOn())
        return when (change) {
            com.jarvis.client.offline.PhoneOfflineCommand.Change.ASK -> w.stateLine(offline.isOn(app))
            com.jarvis.client.offline.PhoneOfflineCommand.Change.ON -> { offline.setOn(app, true); w.SAID_ON }
            com.jarvis.client.offline.PhoneOfflineCommand.Change.OFF -> { offline.setOn(app, false); w.SAID_OFF }
        }
    }

    /** "turn on/off phone tools" / "are phone tools on?" ([com.jarvis.client.offline.PhoneToolsCommand]). */
    fun phoneToolsCommand(change: com.jarvis.client.offline.PhoneToolsCommand.Change): String {
        val c = com.jarvis.client.offline.PhoneToolsCommand
        val app = appContext ?: return c.stateLine(false)
        val settings = com.jarvis.client.offline.PhoneToolsAndroid.settings(app)
        return when (change) {
            com.jarvis.client.offline.PhoneToolsCommand.Change.ASK -> c.stateLine(settings.enabled)
            com.jarvis.client.offline.PhoneToolsCommand.Change.ON -> { settings.setEnabled(true); c.SAID_ON }
            com.jarvis.client.offline.PhoneToolsCommand.Change.OFF -> { settings.setEnabled(false); c.SAID_OFF }
        }
    }

    /** "use Android speech when my PC is off" and the rest ([com.jarvis.client.offline.speech.PhoneSpeechCommand]). */
    fun phoneSpeechCommand(asked: com.jarvis.client.offline.speech.PhoneSpeechCommand.Asked): String {
        val app = appContext ?: return com.jarvis.client.offline.speech.PhoneSpeechWords.stateLine(
            com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PC_ONLY,
        )
        val settings = phoneSpeechSettings(app)
        return when (asked) {
            com.jarvis.client.offline.speech.PhoneSpeechCommand.Asked.Ask ->
                com.jarvis.client.offline.speech.PhoneSpeechWords.stateLine(settings.engine)
            is com.jarvis.client.offline.speech.PhoneSpeechCommand.Asked.Use -> {
                settings.setEngine(asked.engine)
                com.jarvis.client.offline.speech.PhoneSpeechCommand.said(asked.engine)
            }
        }
    }

    fun phoneSpeechSettings(app: Context): com.jarvis.client.offline.speech.PhoneSpeechSettings =
        com.jarvis.client.offline.speech.PhoneSpeechSettings(com.jarvis.client.localai.SharedPrefsLocalAiFlags(app))

    /** "Keep my messages while my PC is off" and "send them by themselves" (2026-12-14, `offline/PcWait.kt`). */
    fun pcWaitSettings(app: Context): com.jarvis.client.offline.PcWaitSettings =
        com.jarvis.client.offline.PcWaitSettings(com.jarvis.client.localai.SharedPrefsLocalAiFlags(app))

    /**
     * Typed messages kept on this phone while the PC could not be reached,
     * sent when it is back (2026-12-14, [com.jarvis.client.offline.PcWaitList]).
     * One private file in the app's no-backup folder, so a cloud backup never
     * carries them off the phone. Read again once the app's storage is known.
     */
    val pcWait = com.jarvis.client.offline.PcWaitList(
        object : com.jarvis.client.offline.PcWaitStore {
            private fun file(): java.io.File? =
                appContext?.let { java.io.File(it.noBackupFilesDir, PC_WAIT_FILE) }

            override fun read(): String? = file()?.takeIf { it.isFile }?.readText()

            override fun write(text: String) {
                val target = file() ?: return
                val temp = java.io.File(target.parentFile, "$PC_WAIT_FILE.tmp")
                temp.writeText(text)
                if (!temp.renameTo(target)) {
                    target.writeText(text)
                    temp.delete()
                }
            }
        },
    )

    private const val PC_WAIT_FILE = "pc-wait.json"
    private val pcWaitRunning = java.util.concurrent.atomic.AtomicBoolean(false)

    /**
     * Notes, reminders and phone-answered chats waiting to go to the PC
     * (2026-12-27, [com.jarvis.client.offline.PhoneSyncList]). One file in the
     * no-backup folder, locked with a Keystore key because it holds chats.
     */
    val phoneSync = com.jarvis.client.offline.PhoneSyncList(
        com.jarvis.client.offline.PhoneSyncFile {
            appContext?.let { java.io.File(it.noBackupFilesDir, PHONE_SYNC_FILE) }
        },
    )

    private const val PHONE_SYNC_FILE = "phone-sync.json"
    private val phoneSyncTurn = com.jarvis.client.offline.SyncTurn()

    /** A new address and key are being tried: nothing is sent until that is settled. */
    @Volatile var pairingNow = false

    /**
     * Hands the phone's to-send list to the PC: by itself when the link is back
     * (the same switch as waiting messages), or because the owner tapped
     * ([byTap]). Nothing goes while the link is down or stale.
     */
    fun kickPhoneSync(byTap: Boolean = false) {
        val app = appContext ?: return
        if (!::api.isInitialized) return
        if (_link.value != LinkState.CONNECTED || _stale.value || pairingNow) return
        if (!phoneSyncTurn.ask(byTap)) return
        scope.launch {
            try {
                val tapped = phoneSyncTurn.begin()
                phoneSync.bind(settings.host.value)
                // Listed even when sending by itself is off, so "Send now" shows.
                withContext(Dispatchers.IO) {
                    phoneSync.offerMyDay(
                        com.jarvis.client.offline.MyDayAndroid.book(app).data(),
                        java.time.LocalDateTime.now(),
                        java.time.ZoneId.systemDefault(),
                    )
                }
                if (tapped || pcWaitSettings(app).auto) sendPhoneItems(app)
            } finally {
                if (phoneSyncTurn.end()) kickPhoneSync()
            }
        }
    }

    private suspend fun sendPhoneItems(app: Context) {
        val notes = com.jarvis.client.offline.PhoneToolsAndroid.notes(app)
        val before = phoneSync.state.value.items
        val tried = HashSet<String>()
        val answers = ArrayList<com.jarvis.client.offline.PhoneSyncRules.Result>()
        var changed = false
        while (_link.value == LinkState.CONNECTED && !_stale.value && !pairingNow) {
            val batch = phoneSync.nextBatch(tried)
            if (batch.isEmpty()) break
            batch.forEach { tried.add(it.id) }
            val reply = (api.phoneSync(com.jarvis.client.offline.PhoneSyncRules.body(batch)) as? ApiResult.Ok)?.value
                ?: break
            if (reply.code == 404) {
                phoneSync.pcTooOld()
                return
            }
            val results = com.jarvis.client.offline.PhoneSyncRules.results(reply.body) ?: break
            answers.addAll(results)
            val saved = phoneSync.apply(results)
            changed = changed || saved.any { it.due != null }
            val filed = saved.filter { it.kind == com.jarvis.client.offline.PhoneSyncList.NOTE }.map { it.id }.toSet()
            if (filed.isNotEmpty()) {
                notes.remove(notes.all().filter { com.jarvis.client.offline.PhoneSyncList.noteId(it) in filed })
            }
        }
        phoneSync.summarize(before, answers)
        // The phone's copy of the PC's alarms is read again, so a reminder the
        // Clock app already rings is not also set here.
        if (changed) _scheduleTick.update { it + 1 }
    }

    /**
     * The PC's times this phone already rings itself (offline/PhoneSync.kt),
     * among [around]. My day unreadable (before the first unlock) means none of
     * its copies count, so the PC's notice still rings.
     */
    private fun rungHere(app: Context, around: List<Pair<String, Double>>): List<Pair<String, Double>> =
        phoneSync.state.value.rungPairs(
            runCatching { com.jarvis.client.offline.MyDayAndroid.book(app).data() }
                .getOrDefault(com.jarvis.client.offline.MyDay.Data()),
            java.time.ZoneId.systemDefault(),
            around,
        )

    /** A note, timer or alarm the phone just did: the PC should get it. */
    private fun rememberForPc(action: com.jarvis.client.offline.PhoneTools.Action) {
        if (::chat.isInitialized && chat.temporary.value) return
        val now = java.time.ZonedDateTime.now()
        when (action) {
            is com.jarvis.client.offline.PhoneTools.Action.Timer ->
                phoneSync.addRing("timer", action.label.orEmpty(), now.toInstant().toEpochMilli() + action.seconds * 1000L)
            is com.jarvis.client.offline.PhoneTools.Action.Alarm -> phoneSync.addRing(
                if (action.label == null) "alarm" else "reminder",
                action.label.orEmpty(),
                com.jarvis.client.offline.PhoneSyncRules.alarmDue(action.hour, action.minute, action.tomorrow, now),
            )
            is com.jarvis.client.offline.PhoneTools.Action.Note ->
                appContext?.let { app ->
                    com.jarvis.client.offline.PhoneToolsAndroid.notes(app).all().lastOrNull()?.let(phoneSync::addNote)
                }
            else -> return
        }
        kickPhoneSync()
    }

    /**
     * A chat the phone's model answered, kept for the PC's history. Never from
     * an Incognito chat, and only while messages are kept for the PC.
     */
    private fun keepChatForPc(question: String, answer: String) {
        val app = appContext ?: return
        if (!::chat.isInitialized || chat.temporary.value || !pcWaitSettings(app).keep) return
        phoneSync.addChat(question, answer)
    }

    /**
     * A message the PC surely did not get, kept for it when the owner has the
     * setting on. Returns the line to show, or null when nothing was kept.
     */
    private fun keepForPc(
        message: String,
        provenance: String,
        hasPicture: Boolean,
        hasFile: Boolean,
        hasShared: Boolean,
        incognito: Boolean,
    ): String? {
        val app = appContext ?: return null
        val settings = pcWaitSettings(app)
        if (!settings.keep) return null
        if (!com.jarvis.client.offline.PcWaitRules.surelyNotArrived(chat.problem.value?.kind)) return null
        if (!com.jarvis.client.offline.PcWaitRules.keeps(provenance, hasPicture, hasFile, hasShared)) return null
        if (incognito) return com.jarvis.client.offline.PcWaitWords.INCOGNITO
        // `settings` here is the kept list's own switches, so name the runtime's.
        // Mid-pairing the saved address may not stand, so it is not recorded.
        if (!pairingNow) pcWait.bind(JarvisRuntime.settings.host.value)
        return when (pcWait.add(message, provenance)) {
            com.jarvis.client.offline.PcWaitList.Add.ADDED -> com.jarvis.client.offline.PcWaitWords.saved(settings.auto)
            com.jarvis.client.offline.PcWaitList.Add.FULL -> com.jarvis.client.offline.PcWaitWords.FULL
            com.jarvis.client.offline.PcWaitList.Add.TOO_LONG -> com.jarvis.client.offline.PcWaitWords.TOO_LONG
            com.jarvis.client.offline.PcWaitList.Add.EMPTY -> null
        }
    }

    /**
     * Messages lined up behind an answer live only in memory. With the PC out
     * of reach they move to the saved "Waiting for your PC" list
     * ([com.jarvis.client.offline.PcWaitRules.savesQueued]), and say so.
     */
    private fun saveQueuedForPc() {
        val app = appContext ?: return
        if (!::chat.isInitialized || followUps.state.value.items.isEmpty()) return
        val kept = pcWaitSettings(app)
        val linkUp = _link.value == LinkState.CONNECTED
        val incognito = chat.temporary.value
        val phoneOnly = phoneOnlyNow()
        val waits = { item: com.jarvis.client.net.FollowUpQueue.Item ->
            com.jarvis.client.offline.PcWaitRules.savesQueued(
                linkUp, kept.keep, incognito, phoneOnly, item.voice != null, item.provenance,
            )
        }
        if (followUps.state.value.items.none(waits)) return
        if (!pairingNow) pcWait.bind(JarvisRuntime.settings.host.value)
        if (pcWait.takeOver(followUps, waits) > 0) {
            setNotice(com.jarvis.client.offline.PcWaitWords.saved(kept.auto))
        }
    }

    /**
     * The owner took a message off the waiting list: the answer on screen stops
     * saying it is kept for the PC (field test, 2027-01-02).
     */
    fun removeKept(id: Long) {
        val item = pcWait.remove(id) ?: return
        if (!::chat.isInitialized) return
        val question = chat.question.value?.takeIf { it.trim() == item.text.trim() } ?: return
        val shown = chat.reply.value
        chat.settleAnswer(question, shown, com.jarvis.client.offline.PcWaitWords.unkept(shown))
    }

    /**
     * Start handing kept messages to the PC: by themselves when the link is
     * back (if the owner allows it), or one the owner tapped ([id]). Nothing
     * goes while the link is down or stale, while Atlas is answering, or while
     * the typed follow-up list is running, and only one run at a time.
     */
    fun kickPcWait(id: Long? = null) {
        if (!::chat.isInitialized) return
        if (_link.value != LinkState.CONNECTED || _stale.value) return
        if (chat.streaming.value || followUps.state.value.running || pairingNow) return
        // A kept message never joins an Incognito chat.
        if (chat.temporary.value) {
            if (id != null) setNotice(com.jarvis.client.offline.PcWaitWords.INCOGNITO_WAIT)
            return
        }
        if (!pcWaitRunning.compareAndSet(false, true)) return
        scope.launch {
            try {
                drainPcWait(id)
            } finally {
                pcWaitRunning.set(false)
                kickFollowUps()
            }
        }
    }

    /**
     * One kept message at a time, each only after the one before got a real
     * answer. A message leaves the list as it is handed over. It is put back
     * only when the PC surely did not get it; any other failure holds the
     * list, and nothing is sent a second time by itself.
     */
    private suspend fun drainPcWait(firstId: Long?) {
        val app = appContext ?: return
        var pick = firstId
        while (true) {
            if (_link.value != LinkState.CONNECTED || _stale.value || chat.streaming.value || chat.temporary.value) return
            // Never mid-pairing, and the address is looked at before every send:
            // the owner may have changed PC while the last one was being answered.
            if (pairingNow) return
            pcWait.bind(settings.host.value)
            val item = (pick?.let { pcWait.takeById(it) } ?: pcWait.takeNextAuto(pcWaitSettings(app).auto)) ?: return
            pick = null
            var settled = false
            try {
                val answer = sendTypedChatNow(
                    item.text,
                    provenance = item.provenance,
                    shared = item.phoneAnswer?.let { com.jarvis.client.offline.PcWaitWords.check(it) },
                    fromPcWait = true,
                )
                settled = true
                if (answer.isNullOrBlank()) {
                    val kind = chat.problem.value?.kind
                    if (com.jarvis.client.offline.PcWaitRules.surelyNotArrived(kind)) {
                        pcWait.putBack(item)
                    } else {
                        pcWait.keepUnsent(
                            item,
                            if (kind == null || kind == "connection_dropped") {
                                com.jarvis.client.offline.PcWaitList.Hold.UNSURE
                            } else {
                                com.jarvis.client.offline.PcWaitList.Hold.FAILED
                            },
                        )
                    }
                    return
                }
                pcWait.sent(item)
            } finally {
                // Cancelled or thrown mid-send: the PC may have it.
                if (!settled) pcWait.keepUnsent(item, com.jarvis.client.offline.PcWaitList.Hold.UNSURE)
            }
        }
    }

    /**
     * Hearing and answering on this phone while the PC is off (2026-12-14,
     * `offline/speech`). The words go to this phone's own commands, then its
     * timers, alarms and notes, then its model if Local AI is on - nothing is
     * sent anywhere. The question and answer are put in the chat.
     */
    private val phoneHearing = object : com.jarvis.client.offline.speech.PhoneHearing {
        override val engine: com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine
            get() = appContext?.let { phoneSpeechSettings(it).engine }
                ?: com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PC_ONLY

        override fun linkUp(): Boolean = _link.value == LinkState.CONNECTED

        override suspend fun words(wav: ByteArray): com.jarvis.client.offline.speech.PhoneHeard {
            val app = appContext ?: return com.jarvis.client.offline.speech.PhoneHeard.No(
                com.jarvis.client.offline.speech.PhoneSpeechWords.ANDROID_UNAVAILABLE,
            )
            return when (engine) {
                com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.ANDROID_OFFLINE ->
                    com.jarvis.client.offline.speech.AndroidOfflineSpeech.words(app, wav)
                // Atlas's own speech model (Moonshine Tiny), from the files the
                // owner downloaded on the Local AI screen; without them it says
                // how to get them.
                else -> com.jarvis.client.offline.speech.MoonshinePhone.words(app, wav)
            }
        }

        override suspend fun answer(text: String): String? {
            val app = appContext ?: return null
            _phoneOffer.value = null
            // The crisis check comes before anything else the phone does.
            phoneCrisisAnswer(text, spoken = true)?.let { return it }
            // The PC cannot be reached: the phone's own update still works.
            if (startPhoneUpdate(text)) return "Checking for a newer version of this phone's app."
            updateAtlasWords(text)?.let { return it }
            val line = phoneSureAnswer(text, pcAway = true)
                ?: phoneModelAnswer(text)
                ?: (if (phoneOnlyNow()) {
                    phoneOnlyOwn(text, com.jarvis.client.net.Provenance.VOICE, chat.temporary.value)
                } else {
                    null
                })
                ?: phoneLocalCommand(text, spoken = true)
                    ?.let { if (phoneOnlyNow()) com.jarvis.client.offline.PhoneOnlyWords.withoutPc(it) else it }
                ?: com.jarvis.client.offline.MyDayWords.NO_PLACE.takeIf {
                    phoneOnlyNow() &&
                        com.jarvis.client.offline.MyDayWords.isPlaceReminder(text, java.time.LocalDateTime.now())
                }
                ?: phoneToolAnswer(text, spoken = true)
                ?: com.jarvis.client.offline.PhoneSure.cannot(text, noPc = phoneOnlyNow())
                ?: run {
                    val on = com.jarvis.client.localai.LocalAiSettings(
                        com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
                    ).enabled
                    if (!on) return null
                    // Already labelled as the phone's answer for the chat.
                    var tool: com.jarvis.client.offline.PhoneSuggest.Tool? = null
                    val system = if (phoneOnlyNow()) phoneOnlySystem() else phoneSystem(app)
                    runCatching { phoneFallback(app).answer(text, system) { tool = it } }
                        .getOrNull()?.takeIf { it.isNotBlank() }
                        ?.also { notePhoneAnswer(text) }
                        // Spoken words are never kept for the PC, so no such offer.
                        .also { offerPhoneTool(tool, text, com.jarvis.client.net.Provenance.VOICE, chat.temporary.value, false) }
                }
                ?: return null
            chat.showPhoneAnswer(text, line)
            return com.jarvis.client.offline.speech.PhoneSpeechWords.spoken(line)
        }
    }

    /**
     * A timer, alarm, reminder or note done on this phone
     * ([com.jarvis.client.offline.PhoneTools]), or null when [text] asks for
     * none of these. Callers decide that the PC cannot be reached first.
     */
    private val crisisShown = com.jarvis.client.offline.PhoneCrisis.Shown()

    /** The newest question the phone's own model answered. In memory only. */
    @Volatile private var phoneAnswered: String? = null

    private fun notePhoneAnswer(question: String) {
        phoneAnswered = question
    }

    /**
     * "How sure are you?" when the phone is the one to say it: the newest
     * answer is its own model's (it carries the prefix), there is no PC, or
     * [pcAway]. Fixed words (offline/PhoneSure.kt); a PC would rate an older
     * answer of its own.
     */
    private fun phoneSureAnswer(text: String, pcAway: Boolean = false): String? {
        if (!com.jarvis.client.offline.PhoneSure.asksHowSure(text)) return null
        val ownIsNewest = chat.reply.value.contains(com.jarvis.client.localai.PhoneFallbackWords.PREFIX)
        if (!ownIsNewest && !pcAway && !phoneOnlyNow()) return null
        return com.jarvis.client.offline.PhoneSure.howSure(phoneAnswered.takeIf { ownIsNewest })
    }

    /**
     * The crisis check on the phone (offline/PhoneCrisis.kt, 2026-12-26), run
     * FIRST wherever the phone answers by itself. On a match the PC's own words
     * are shown as its calm panel, and the words to say (or show) come back;
     * nothing is kept, offered to the cloud, logged or counted. Null otherwise.
     */
    private fun phoneCrisisAnswer(text: String?, spoken: Boolean): String? {
        if (!com.jarvis.client.offline.PhoneCrisis.crisis(text)) return null
        val repeat = crisisShown.seenBefore(chat.conversationIdNow())
        chat.showPhoneCrisis(com.jarvis.client.offline.PhoneCrisis.reply(repeat, spoken = false))
        return com.jarvis.client.offline.PhoneCrisis.reply(repeat, spoken)
    }

    // ---- "Just this phone" (2026-12-26, offline/PhoneOnly.kt) ----

    private fun phoneOnlySettings(): com.jarvis.client.offline.PhoneOnly.Settings? =
        appContext?.let { com.jarvis.client.offline.PhoneOnly.Settings(com.jarvis.client.localai.SharedPrefsLocalAiFlags(it)) }

    /** The owner chose "Just this phone" on the first screen. Being paired still wins: see [phoneOnlyNow]. */
    fun phoneOnlyChosen(): Boolean = phoneOnlySettings()?.choseThisPhone == true

    fun choosePhoneOnly(thisPhone: Boolean) {
        phoneOnlySettings()?.choose(thisPhone)
    }

    fun phoneOnlySetUpDone(): Boolean = phoneOnlySettings()?.setUpDone == true

    fun phoneOnlySetUpDone(done: Boolean) {
        phoneOnlySettings()?.setUpDone(done)
    }

    /** This phone has no PC: chosen on the first screen and not paired. */
    fun phoneOnlyNow(): Boolean = started && com.jarvis.client.offline.PhoneOnly.mode(isPaired(), phoneOnlyChosen()) ==
        com.jarvis.client.offline.PhoneOnly.Mode.JUST_THIS_PHONE

    /** A model on this phone can look at a photo, and Local AI is on. */
    fun phoneSeesPictures(): Boolean {
        val app = appContext ?: return false
        val on = com.jarvis.client.localai.LocalAiSettings(
            com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
        ).enabled
        return on && runCatching {
            com.jarvis.client.localai.PhonePhotos.anyTakesPictures(
                com.jarvis.client.localai.ModelStoreAndroid.forApp(app).names(),
            )
        }.getOrDefault(false)
    }

    /**
     * A photo attached now would be answered on this phone: there is no PC, or
     * it cannot be reached, and a model here can look at it
     * ([com.jarvis.client.localai.PhonePhotos]).
     */
    fun photosAnsweredHere(): Boolean =
        (phoneOnlyNow() || _link.value != LinkState.CONNECTED) && phoneSeesPictures()

    /** The phone model's instructions with no PC at all: it is never told about one. */
    private fun phoneOnlySystem(): String =
        listOf(
            com.jarvis.client.offline.PhoneOnlyWords.SYSTEM,
            appContext?.let { com.jarvis.client.offline.HowYouLikeAndroid.forModel(it) }.orEmpty(),
            com.jarvis.client.offline.PhoneDates.todayLine(java.time.LocalDate.now()),
        ).filter { it.isNotBlank() }.joinToString("\n")

    /**
     * The owner's own day and likes on a phone with no PC (offline/MyDay.kt,
     * offline/HowYouLike.kt): dated reminders, calendar, lists, the briefing
     * and "I prefer...". Only for words the owner typed or said, never shared
     * or pasted ones; nothing is read or saved in an Incognito chat. Null when
     * [text] is none of these.
     */
    private fun phoneOnlyOwn(text: String, provenance: String, incognito: Boolean): String? {
        val app = appContext ?: return null
        if (provenance != com.jarvis.client.net.Provenance.TYPED &&
            provenance != com.jarvis.client.net.Provenance.VOICE
        ) {
            return null
        }
        if (com.jarvis.client.cloud.PhoneOnlyCloud.command(text) == com.jarvis.client.cloud.PhoneOnlyCloud.Command.OFF) {
            com.jarvis.client.cloud.PhoneOnlyCloudAndroid.setLevel(app, com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF)
            return com.jarvis.client.cloud.PhoneOnlyCloud.NOW_OFF
        }
        val now = java.time.LocalDateTime.now()
        com.jarvis.client.offline.MyDayWords.parse(text, now)?.let { command ->
            if (incognito) return com.jarvis.client.offline.MyDayBook.INCOGNITO
            return com.jarvis.client.offline.MyDayAndroid.book(app)
                .run(command, now, provenance == com.jarvis.client.net.Provenance.VOICE)
        }
        val said = com.jarvis.client.offline.HowYouLike.read(text) ?: return null
        if (incognito) return com.jarvis.client.offline.HowYouLike.INCOGNITO_LINE
        return com.jarvis.client.offline.HowYouLikeAndroid.book(app).run(said, now.toLocalDate().toString())
    }

    /**
     * A typed message on a phone with no PC, answered in [com.jarvis.client.offline.PhoneOnly.ORDER]:
     * the crisis check, the app's own commands and its timers, alarms,
     * reminders and notes, then the phone's model. Never the PC, never the
     * "keep for my PC" list, never the free cloud.
     */
    /**
     * Runs [block] (the phone's own model) with [question] on screen, the
     * working line and a Stop. The answer is null when it was stopped or
     * failed; the second value says which: true means the person stopped it.
     */
    private suspend fun <T> phoneThinking(question: String, block: suspend () -> T): Pair<T?, Boolean> =
        kotlinx.coroutines.coroutineScope {
            val work = async { runCatching { block() }.getOrNull() }
            chat.showPhoneWorking(question, work)
            try {
                work.await() to false
            } catch (e: kotlinx.coroutines.CancellationException) {
                // Our own caller being cancelled still throws; Stop does not.
                ensureActive()
                null to true
            } finally {
                chat.phoneWorkDone(work)
            }
        }

    private suspend fun phoneOnlyAnswer(
        message: String,
        provenance: String,
        picture: String?,
        hasFile: Boolean,
        incognito: Boolean,
        shared: String? = null,
    ): String? {
        phoneCrisisAnswer(message, spoken = false)?.let { return it }
        phoneSureAnswer(message)?.let { line ->
            chat.showPhoneAnswer(message, line)
            return line
        }
        phoneModelAnswer(message)?.let { line ->
            chat.showPhoneAnswer(message, line)
            return line
        }
        phoneOnlyOwn(message, provenance, incognito)?.let { line ->
            chat.showPhoneAnswer(message, line)
            return line
        }
        val own = provenance == com.jarvis.client.net.Provenance.TYPED ||
            provenance == com.jarvis.client.net.Provenance.VOICE
        phoneLocalCommand(message, own = own)?.let { line ->
            val said = com.jarvis.client.offline.PhoneOnlyWords.withoutPc(line)
            chat.showPhoneAnswer(message, said)
            return said
        }
        // Nothing above can watch a place, so say so here: a model might
        // otherwise say it had set the reminder.
        if (com.jarvis.client.offline.MyDayWords.isPlaceReminder(message, java.time.LocalDateTime.now())) {
            chat.showPhoneAnswer(message, com.jarvis.client.offline.MyDayWords.NO_PLACE)
            return com.jarvis.client.offline.MyDayWords.NO_PLACE
        }
        val app = appContext
        // Words the person typed, with no picture, file or shared text, are all that may ever go to a cloud.
        val typed = app != null && picture == null && !hasFile && shared.isNullOrBlank() &&
            provenance == com.jarvis.client.net.Provenance.TYPED
        if (app != null && typed) {
            if (com.jarvis.client.cloud.PhoneOnlyCloud.command(message) == com.jarvis.client.cloud.PhoneOnlyCloud.Command.ASK_CLOUD) {
                return askCloudAlone(app, message, incognito)
            }
            if (!incognito) cloudAloneLast = chat.conversationIdNow() to message
            if (com.jarvis.client.cloud.PhoneOnlyCloudAndroid.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.FIRST &&
                cloudAloneMay(app, message, incognito)
            ) {
                val (line, result) = cloudAloneAnswer(app, message, incognito, cloudFirst = true)
                if (line != null) {
                    chat.showPhoneAnswer(message, line)
                    return line
                }
                setNotice(com.jarvis.client.cloud.PhoneOnlyCloud.fellBack(result))
            }
        }
        com.jarvis.client.offline.PhoneSure.cannot(message, noPc = true)?.let { line ->
            chat.showPhoneAnswer(message, line)
            return line
        }
        val on = app != null && com.jarvis.client.localai.LocalAiSettings(
            com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
        ).enabled
        val photo = com.jarvis.client.localai.PhonePhotos.bytes(picture)
        if (picture != null && (photo == null || !phoneSeesPictures())) {
            chat.showPhoneAnswer(message, com.jarvis.client.localai.PhonePhotos.NEED_MODEL, picture = true)
            return com.jarvis.client.localai.PhonePhotos.NEED_MODEL
        }
        if (app != null && on && !hasFile) {
            // Shared text reaches the phone's own model only, marked as what it is.
            val asked = com.jarvis.client.offline.PhoneOnlyWords.withShared(message, shared)
            val (words, stopped) = phoneThinking(message) {
                if (photo == null) {
                    phoneFallback(app).answerPlain(asked, phoneOnlySystem())
                } else {
                    val system = phoneOnlySystem() + "\n" + com.jarvis.client.localai.PhonePhotos.SYSTEM_LINE
                    phoneFallback(app).answerPlain(asked, system, picture = photo)
                }
            }
            if (stopped) {
                chat.showPhoneAnswer(message, com.jarvis.client.offline.PhoneOnlyWords.STOPPED)
                return null
            }
            if (!words.isNullOrBlank()) {
                val (said, tool) = com.jarvis.client.offline.PhoneSuggest.split(words)
                if (said.isNotBlank()) {
                    // A timer, alarm or note the model suggests still needs the owner's tap.
                    // Never one suggested while it read text from another app.
                    if (shared.isNullOrBlank()) offerPhoneTool(tool, message, provenance, incognito, mayKeep = false)
                    val shown = com.jarvis.client.localai.PhoneFallbackPolicy.label(said, message)
                    notePhoneAnswer(message)
                    chat.showPhoneAnswer(message, shown, picture = photo != null)
                    return shown
                }
            }
        }
        val why = com.jarvis.client.offline.PhoneOnlyWords.noAnswer(
            hasFile = hasFile,
            modelHere = app != null && com.jarvis.client.localai.ModelStoreAndroid.forApp(app).list().isNotEmpty(),
            modelOn = on,
        )
        // The phone can't answer: with "Ask each time", offer the cloud on a card.
        if (app != null && typed && com.jarvis.client.cloud.PhoneOnlyCloudAndroid.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.ASK &&
            cloudAloneMay(app, message, incognito)
        ) {
            return offerCloudAlone(app, message, incognito, why)
        }
        chat.showPhoneAnswer(message, why)
        return why
    }

    // ------------------------------- the cloud on a phone alone (cloud/PhoneOnlyCloud.kt) ----

    /** The last typed question and its chat, for "ask the cloud". In memory only. */
    private var cloudAloneLast: Pair<String, String>? = null

    /** A chat's exchanges that already went to the cloud. In memory only. */
    private var cloudAloneTurns: Pair<String, List<com.jarvis.client.cloud.PhoneOnlyCloud.Turn>> = "" to emptyList()

    /** Whether [question] could go at all: not Incognito, not Offline, not private, no screenshot words, a key saved. */
    private fun cloudAloneMay(app: Context, question: String, incognito: Boolean): Boolean =
        !incognito && !com.jarvis.client.offline.PhoneOfflineAndroid.isOn(app) &&
            com.jarvis.client.cloud.CloudPrivacy.reason(question) == null &&
            !com.jarvis.client.cloud.PhoneCloudAndroid.fromScreenshot(app, question) &&
            com.jarvis.client.cloud.PhoneOnlyCloudAndroid.cardRoutes(app).isNotEmpty()

    /**
     * One approved question to the cloud: the line the chat shows (null when it
     * did not answer) and what the send came to. [cloudFirst]: sent with no
     * card at that level; otherwise a card's yes covers it.
     */
    private suspend fun cloudAloneAnswer(
        app: Context,
        question: String,
        incognito: Boolean,
        cloudFirst: Boolean,
    ): Pair<String?, com.jarvis.client.cloud.PhoneCloudBackup.Result?> {
        val words = com.jarvis.client.cloud.PhoneOnlyCloud
        val id = chat.conversationIdNow()
        val before = if (cloudAloneTurns.first == id) cloudAloneTurns.second else emptyList()
        val alone = com.jarvis.client.cloud.PhoneOnlyCloudAndroid
        // Earlier messages go only at "Cloud first", which says so. A card sends
        // its question alone, at every level, because that is all it shows.
        val sent = if (cloudFirst) {
            words.compose(question, before) { com.jarvis.client.cloud.PhoneCloudAndroid.fromScreenshot(app, it) }
        } else {
            com.jarvis.client.cloud.CloudRequest.words(question)
        }
        setNotice(com.jarvis.client.cloud.CloudWords.WORKING)
        val result = runCatching {
            if (cloudFirst) alone.sendFirst(app, sent, incognito) else alone.sendAsked(app, question, incognito)
        }.getOrNull()
        if (_notice.value == com.jarvis.client.cloud.CloudWords.WORKING) _notice.value = null
        if (result !is com.jarvis.client.cloud.PhoneCloudBackup.Result.Answered) return null to result
        cloudAloneTurns = id to (before + com.jarvis.client.cloud.PhoneOnlyCloud.Turn(question, result.text)).takeLast(words.MAX_TURNS)
        val withEarlier = sent != com.jarvis.client.cloud.CloudRequest.words(question)
        return "${words.answered(result.route, withEarlier, result.before)}\n\n${result.text}" to result
    }

    /** Puts the card up for [question], under [lead] in the chat. */
    private suspend fun offerCloudAlone(app: Context, question: String, incognito: Boolean, lead: String?): String {
        val words = com.jarvis.client.cloud.PhoneOnlyCloud
        val cloud = com.jarvis.client.cloud.PhoneCloudAndroid
        // A "yes for this session" already covers it, for the services its card named.
        if (com.jarvis.client.cloud.PhoneOnlyCloudAndroid.sessionReady(app)) {
            val (said, result) = cloudAloneAnswer(app, question, incognito, cloudFirst = false)
            val line = said ?: words.noAnswer(result)
            chat.showPhoneAnswer(question, line)
            return line
        }
        val routes = com.jarvis.client.cloud.PhoneOnlyCloudAndroid.cardRoutes(app)
        if (routes.isEmpty()) {
            chat.showPhoneAnswer(question, words.NO_KEY_NOTE)
            return words.NO_KEY_NOTE
        }
        val shown = listOfNotNull(lead, words.waiting()).joinToString("\n\n")
        chat.showPhoneAnswer(question, shown)
        cloud.showCard(question, routes, shown, kept = null)
        return shown
    }

    /** "Ask the cloud": the person asks for their last question to be sent. */
    private suspend fun askCloudAlone(app: Context, message: String, incognito: Boolean): String {
        val words = com.jarvis.client.cloud.PhoneOnlyCloud
        val last = cloudAloneLast?.takeIf { it.first == chat.conversationIdNow() }?.second
        val refusal = when {
            incognito -> words.INCOGNITO
            com.jarvis.client.cloud.PhoneOnlyCloudAndroid.level(app) == com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF -> words.IS_OFF
            com.jarvis.client.offline.PhoneOfflineAndroid.isOn(app) -> words.OFFLINE_NOTE
            last == null -> words.NOTHING_TO_ASK
            com.jarvis.client.cloud.PhoneCloudAndroid.fromScreenshot(app, last) -> com.jarvis.client.cloud.CloudWords.SCREENSHOT
            else -> com.jarvis.client.cloud.CloudPrivacy.reason(last)?.let { words.stays(it) }
        }
        if (refusal != null || last == null) {
            val line = refusal ?: words.NOTHING_TO_ASK
            chat.showPhoneAnswer(message, line)
            return line
        }
        return offerCloudAlone(app, last, incognito, lead = null)
    }

    private fun phoneToolAnswer(text: String?, spoken: Boolean = false, own: Boolean = true): String? {
        val app = appContext ?: return null
        // A day, date or repeat the Clock app would get wrong: Atlas's own
        // reminder (offline/PhoneDayReminder.kt), never an alarm for today.
        val now = java.time.LocalDateTime.now()
        com.jarvis.client.offline.PhoneDayReminder.read(text, now)?.let {
            return phoneDayReminder(app, it, now, spoken, own)
        }
        val action = com.jarvis.client.offline.PhoneToolsAndroid.parse(text)
            // Dates and "can you ...?" are worked out by code, never by the model.
            ?: return com.jarvis.client.offline.PhoneDates.answer(text, java.time.LocalDateTime.now())
        // A note is stored for later, which an Incognito chat never does.
        if (action is com.jarvis.client.offline.PhoneTools.Action.Note && chat.temporary.value) {
            return com.jarvis.client.offline.PcWaitWords.INCOGNITO_NOTE
        }
        // Words this phone heard are never sent to the PC, so what they made
        // stays on the phone.
        return runCatching {
            com.jarvis.client.offline.PhoneToolsAndroid.run(app, action) { if (!spoken) rememberForPc(it) }
        }.getOrNull()
    }

    /**
     * Keeps [command] in this phone's own reminders, or says why not; null when
     * the words were pasted or shared, which are never kept. A typed one is
     * also copied to the PC when it is back; a spoken one never is.
     */
    private fun phoneDayReminder(
        app: android.content.Context,
        command: com.jarvis.client.offline.MyDayWords.Command,
        now: java.time.LocalDateTime,
        spoken: Boolean,
        own: Boolean,
    ): String? {
        if (!own) return null
        if (!com.jarvis.client.offline.PhoneToolsAndroid.settings(app).enabled) {
            return com.jarvis.client.offline.PhoneTools.OFF
        }
        val add = command as? com.jarvis.client.offline.MyDayWords.Command.AddReminder
            ?: return (command as com.jarvis.client.offline.MyDayWords.Command.Refuse).line
        if (chat.temporary.value) return com.jarvis.client.offline.MyDayBook.INCOGNITO
        return runCatching {
            val book = com.jarvis.client.offline.MyDayAndroid.book(app)
            val before = book.data().reminders.size
            val line = book.run(add, now, heardHere = spoken)
            if (book.data().reminders.size == before) return@runCatching line
            val canRing = androidx.core.app.NotificationManagerCompat.from(app).areNotificationsEnabled()
            line + com.jarvis.client.offline.PhoneDayReminderWords.kept(canRing)
        }.getOrNull()
    }

    /**
     * The phone notification digest, typed in chat (2026-12-13): "what did I
     * miss on my phone", "turn on the daily digest", "send the daily digest in
     * the morning" ([com.jarvis.client.data.NotificationDigestCommand]).
     *
     * Answered on the phone, because the notifications and the digest's switch
     * both live only here - the PC never sees a phone notification unless the
     * owner attaches them. The answer is counts and app names only, never what
     * a notification said.
     */
    fun notificationDigestCommand(ask: com.jarvis.client.data.NotificationDigestCommand.Ask): String {
        val app = appContext ?: return com.jarvis.client.data.NotificationDigest.OFF_LINE
        val digest = com.jarvis.client.service.NotificationDigestSettings(app)
        return when (ask) {
            com.jarvis.client.data.NotificationDigestCommand.Ask.SHOW -> {
                val on = phoneNotificationsAllowed()
                val groups = if (on) com.jarvis.client.data.NotificationDigest.group(
                    com.jarvis.client.data.CapturedNotifications(app).recent(),
                    System.currentTimeMillis(),
                ) else emptyList()
                com.jarvis.client.data.NotificationDigest.chatLine(on, groups)
            }
            com.jarvis.client.data.NotificationDigestCommand.Ask.DAILY_STATE ->
                com.jarvis.client.data.NotificationDigest.dailyLine(digest.dailyOn, digest.time)
            com.jarvis.client.data.NotificationDigestCommand.Ask.DAILY_ON -> {
                digest.setDailyOn(true)
                com.jarvis.client.service.NotificationDigestNote.apply(app)
                com.jarvis.client.data.NotificationDigest.saidOn(digest.time)
            }
            com.jarvis.client.data.NotificationDigestCommand.Ask.DAILY_OFF -> {
                digest.setDailyOn(false)
                com.jarvis.client.service.NotificationDigestNote.apply(app)
                com.jarvis.client.data.NotificationDigest.SAID_OFF
            }
            com.jarvis.client.data.NotificationDigestCommand.Ask.MORNING,
            com.jarvis.client.data.NotificationDigestCommand.Ask.EVENING -> {
                val time = if (ask == com.jarvis.client.data.NotificationDigestCommand.Ask.MORNING)
                    com.jarvis.client.data.NotificationDigest.Time.MORNING
                else com.jarvis.client.data.NotificationDigest.Time.EVENING
                digest.setTime(time)
                com.jarvis.client.service.NotificationDigestNote.apply(app)
                com.jarvis.client.data.NotificationDigest.saidTime(time, digest.dailyOn)
            }
        }
    }


    /** True while "Start the local model" is being asked and watched. */
    private val _laneStarting = MutableStateFlow(false)
    val laneStarting: StateFlow<Boolean> = _laneStarting.asStateFlow()

    /**
     * What to say when the last press did not come up, or null when it did (or
     * when nothing has been pressed). The standing line is cleared by the lane
     * answering and by nothing else - see
     * [com.jarvis.client.net.ModelLane.clearsWarning].
     */
    private val _laneFailure = MutableStateFlow<String?>(null)
    val laneFailure: StateFlow<String?> = _laneFailure.asStateFlow()

    /** True while the automatic-restart switch's own press is in flight. */
    private val _laneAutoBusy = MutableStateFlow(false)
    val laneAutoBusy: StateFlow<Boolean> = _laneAutoBusy.asStateFlow()

    /**
     * What to say when the switch's press was refused or never landed, or null
     * when it went through. Kept apart from [laneFailure], which belongs to the
     * Start button: one press failing must never be shown as the other's.
     */
    private val _laneAutoFailure = MutableStateFlow<String?>(null)
    val laneAutoFailure: StateFlow<String?> = _laneAutoFailure.asStateFlow()

    private val _activity = MutableStateFlow(Activity.IDLE)
    val activity: StateFlow<Activity> = _activity.asStateFlow()

    /**
     * What Atlas is doing right now, in words, or null when it has nothing to
     * say. AUTONOMY-PROPOSALS §3c: the backend's per-step `announce()`
     * sentence, carried as `activity_detail` beside `activity`. Read off the
     * activity event when it carries one and off `/api/status` otherwise.
     * Ephemeral by contract - never stored, never fed back anywhere.
     */
    private val _activityDetail = MutableStateFlow<String?>(null)
    val activityDetail: StateFlow<String?> = _activityDetail.asStateFlow()

    /**
     * The tool loop's `step` events in words, newest last, as the desktop's
     * Brain → Live shows them ([com.jarvis.client.net.Steps]). In memory
     * only, at most [com.jarvis.client.net.Steps.KEEP] lines; tool names
     * only, never what a tool read. Empty until the PC sends one - it sends
     * them only while tools are switched on.
     */
    private val _steps = MutableStateFlow<List<com.jarvis.client.net.Steps.Line>>(emptyList())
    val steps: StateFlow<List<com.jarvis.client.net.Steps.Line>> = _steps.asStateFlow()

    /**
     * Steps under answers (2026-12-19, [com.jarvis.client.net.AnswerSteps]):
     * the tool rows of THIS phone's current answer, kept while its own answer
     * streams (a step carries no turn id), cleared when the next question
     * starts. In memory only; tool names only.
     */
    private val _answerSteps = MutableStateFlow<List<com.jarvis.client.net.AnswerSteps.Row>>(emptyList())
    val answerSteps: StateFlow<List<com.jarvis.client.net.AnswerSteps.Row>> = _answerSteps.asStateFlow()
    private var answerStepsJob: Job? = null

    /** The job card under this phone's answer (net/JobCard.kt), and whether the answer ended. */
    data class JobShown(val card: com.jarvis.client.net.JobCard.Card, val done: Boolean)
    private val _jobCard = MutableStateFlow<JobShown?>(null)
    val jobCard: StateFlow<JobShown?> = _jobCard.asStateFlow()

    /** Mind's Clear on the steps list. Only this phone's copy; nothing is sent. */
    fun clearSteps() {
        _steps.value = emptyList()
    }

    /**
     * The live activity panel's feed ([com.jarvis.client.net.ActivityPanel],
     * the owner's request of 2026-12-14): the device steps the `activity`
     * sentence names and the tool loop's `step` events, as entries, newest
     * last. In memory only, at most [com.jarvis.client.net.ActivityPanel.KEEP];
     * step numbers and tool names only, never what a screen or a tool held.
     */
    private val _panelLog = MutableStateFlow<List<com.jarvis.client.net.ActivityPanel.Entry>>(emptyList())
    val panelLog: StateFlow<List<com.jarvis.client.net.ActivityPanel.Entry>> = _panelLog.asStateFlow()

    /** The current (or last) run, from busy to quiet, for the panel's chip. */
    private val _panelRun = MutableStateFlow<com.jarvis.client.net.ActivityPanel.Run?>(null)
    val panelRun: StateFlow<com.jarvis.client.net.ActivityPanel.Run?> = _panelRun.asStateFlow()

    /**
     * Every item of `GET /api/task`'s `now` list, read on the same beat and by
     * the same request as [presetLoading] - no second read. Cleared whenever
     * the link drops or goes stale, so an old reading is never shown.
     */
    private val _taskNow = MutableStateFlow<List<com.jarvis.client.net.ActivityPanel.NowItem>>(emptyList())
    val taskNow: StateFlow<List<com.jarvis.client.net.ActivityPanel.NowItem>> = _taskNow.asStateFlow()

    private fun notePanel(entry: com.jarvis.client.net.ActivityPanel.Entry?) {
        if (entry == null) return
        _panelLog.update { com.jarvis.client.net.ActivityPanel.append(it, entry) }
    }

    /** The panel's Clear. Only this phone's copy; nothing is sent. */
    fun clearPanel() {
        _panelLog.value = emptyList()
    }

    /**
     * The panel's Stop: [stopEverything], and the chip says Stopped rather
     * than Done once the PC goes quiet. Never gated on a stale link - Stop
     * only ever makes Atlas do less.
     */
    suspend fun stopFromPanel(): ApiResult<JsonObject> {
        // Only a run that is still going is marked; a Done one stays Done.
        _panelRun.update { r -> if (r != null && r.endedMs == null) r.copy(stopped = true) else r }
        return stopEverything()
    }

    /**
     * `/api/models`, or null when this backend does not offer the capability,
     * has not been asked yet, or the most recent read failed. Switching
     * between models the desktop already has was allowed onto the phone on
     * 2026-09-18, and installing a typed model name on 2026-09-20
     * (CLAUDE.md) - both only ever ASK, through an approval card. Browsing
     * what could be installed is still off the phone.
     *
     * Null on a failure - rather than the previous session's last good
     * value staying put in silence - since [refreshModels]'s 2026-09-28
     * cache addition: [modelsCache] is what a failed read falls back to
     * now, WITH a visible "last saw this at…" label
     * (`docs/OFFLINE-MODELS-DESIGN-2026-09-27.md`), so there is no longer a
     * reason for this flow to also carry an unlabelled stale answer. This
     * has no other reader today ([modelsView] combines this with
     * [modelsCache] for `BrainScreen.kt`'s `ModelsPlate`), so nothing else
     * depended on the old behaviour.
     */
    private val _models = MutableStateFlow<ModelsInfo?>(null)
    val models: StateFlow<ModelsInfo?> = _models.asStateFlow()

    private lateinit var modelsCacheStore: ModelsCacheStore

    private val _modelsCache = MutableStateFlow<CachedModels?>(null)

    /**
     * The phone's own last successful `GET /api/models` read, held on disk
     * (`docs/OFFLINE-MODELS-DESIGN-2026-09-27.md`) so Brain -> Model has
     * something to show, clearly marked as old, whenever [refreshModels]
     * fails - including on a cold start, before any read this run has
     * succeeded at all. Loaded once at [initialize] and refreshed only as
     * a side effect of a live read succeeding; never re-read specially,
     * per the design doc's section 4 ("do not sync or refresh the cache on
     * demand"). See [com.jarvis.client.net.ModelsView] for how the screen
     * turns this, plus [models], into what it actually draws.
     */
    val modelsCache: StateFlow<CachedModels?> = _modelsCache.asStateFlow()

    /**
     * `/api/second-card`: what the PC found, and the second-card switches
     * ([com.jarvis.client.net.SecondCard]). Read on each connect, on the Mind
     * screen, after every switch, and after an approval is decided while one
     * of its cards was waiting. Chat reads it too: a picture is only offered
     * while the PC says Pictures is working.
     */
    private val _secondCard = MutableStateFlow<SecondCard.Read>(SecondCard.Read.NotAsked)
    val secondCard: StateFlow<SecondCard.Read> = _secondCard.asStateFlow()

    /**
     * Which note apps the desktop said are set up, as last asked
     * ([noteTargets]) - or null before the first answer. Chat reads it to
     * say, under the box, where a `#log` / `#obs` / `#joplin` line will be
     * filed ([com.jarvis.client.net.NoteCapture.chip]). The send asks again.
     */
    private val _noteTargets = MutableStateFlow<com.jarvis.client.net.NoteCapture.Targets?>(null)
    val noteTargetsKnown: StateFlow<com.jarvis.client.net.NoteCapture.Targets?> =
        _noteTargets.asStateFlow()

    /**
     * `/api/big-model`: what the PC found for the big model (slow), and its
     * switches ([BigModel]). Read on the Mind screen, after every switch,
     * after a `deep` event (a finished question changes the measured speed)
     * and after an approval is decided while one of its cards was waiting.
     */
    private val _bigModel = MutableStateFlow<BigModel.Read<BigModel.Status>>(BigModel.Read.NotAsked)
    val bigModel: StateFlow<BigModel.Read<BigModel.Status>> = _bigModel.asStateFlow()

    /**
     * `/api/deep`: the deep questions and their answers. Read on the Mind
     * screen, after asking, on every `deep` event (the doorbell for a
     * finished question), and - only while one is still going - every
     * [BigModel.DEEP_POLL_MS] while its plate is on screen.
     */
    private val _deep = MutableStateFlow<BigModel.Read<BigModel.Deep>>(BigModel.Read.NotAsked)
    val deep: StateFlow<BigModel.Read<BigModel.Deep>> = _deep.asStateFlow()

    /**
     * `/api/hardware`: the PC's graphics cards and the three setups it worked
     * out for them ([Hardware]). Read on the Mind screen, after every choice,
     * step and measurement, and after an approval is decided while a step's
     * card was waiting.
     */
    private val _hardware = MutableStateFlow<Hardware.Read>(Hardware.Read.NotAsked)
    val hardware: StateFlow<Hardware.Read> = _hardware.asStateFlow()

    /**
     * `/api/work`: the five work setups for THIS PC's cards, each explained in
     * plain words before the owner starts ([WorkSetups]). Read under the
     * Hardware plate and after every choice and step. Nothing here switches a
     * model: the one step a setup can need is the existing `/api/models/switch`
     * card ([WorkSetups.SWITCH_PATH], posted through `api.hardwarePost`).
     */
    private val _workSetups = MutableStateFlow<WorkSetups.Read>(WorkSetups.Read.NotAsked)
    val workSetups: StateFlow<WorkSetups.Read> = _workSetups.asStateFlow()

    /**
     * The focus presets (`GET /api/work`'s `presets[]`, net/FocusPresets.kt):
     * the one contract both apps render. [useFocusPresetNow] (and its
     * suspended twin [useFocusPreset]) posts the contract's one apply action -
     * a local row applies at once with NO card, the heavy rows included since
     * 2026-11-16 - and then watches the PC's own lane until the preset it
     * pressed is the lane its chat is really on. The Cloud row is the one
     * preset whose own pick still raises a card, and the PC sends it as a
     * separate row this list does not draw.
     */
    private val _focusPresets = MutableStateFlow<FocusPresets.Read>(FocusPresets.Read.NotAsked)
    val focusPresets: StateFlow<FocusPresets.Read> = _focusPresets.asStateFlow()

    /**
     * The preset whose load is in flight on the PC, or null when none is.
     *
     * Process-wide rather than remembered in the composition, for the owner's
     * report of 2026-11-21: a press used to run on the screen's own coroutine
     * scope, so going to another menu cancelled the phone's half of the
     * request, and the row came back pressable while the PC was still
     * preparing the model. [useFocusPresetNow] runs on [scope] and sets this
     * for the whole press, clearing it on success OR failure, so leaving and
     * returning to the plate still says [FocusPresets.PENDING] instead of
     * offering a second press.
     */
    private val _presetApplying = MutableStateFlow<String?>(null)
    val presetApplying: StateFlow<String?> = _presetApplying.asStateFlow()

    /**
     * The focus preset the PC is loading right now, as the PC itself lists it
     * (`GET /api/task`'s `now`, [PresetLoading]) - or null. Unlike
     * [presetApplying], which is only THIS phone's own press, this also sees a
     * load started from the desktop, by chat, or at start-up, which is most of
     * the slow first answers. Read on a short beat while the link is up and
     * cleared at once when the link drops or goes stale, so a line is never
     * kept up on an old reading.
     */
    private val _presetLoading = MutableStateFlow<PresetLoading.Item?>(null)

    /**
     * True while MainActivity is on screen (its onStart to its onStop). The
     * reads that only feed what Home draws - the preset line and the inbox
     * tidy Undo strip - run only while this is true, because EventService
     * keeps this runtime alive with the app out of sight (2026-12-12, battery
     * check). It never gates an approval card, a notification or a widget:
     * those must keep arriving in a pocket ([QueueBeat] keeps its own beat).
     */
    private val _inSight = MutableStateFlow(false)
    val inSight: StateFlow<Boolean> = _inSight.asStateFlow()

    /** Called by MainActivity's onStart (true) and onStop (false). */
    /** Is the phone on its charger? Kept by [watchPace]. */
    private val _charging = MutableStateFlow(false)

    private fun wantedPace(): Int = com.jarvis.client.net.LinkPace.wanted(
        settings.idlePing.value, _inSight.value, _charging.value, liveOnHere(),
        com.jarvis.client.service.BatteryWatch.saving.value,
    )

    /**
     * The wait before the next try at reaching the PC. A long one (the owner's
     * choice) ends at once when Atlas is opened or the phone is plugged in.
     */
    private suspend fun waitToReconnect(ms: Long) {
        if (ms <= 30_000L) {
            delay(ms)
            return
        }
        kotlinx.coroutines.withTimeoutOrNull(ms) {
            kotlinx.coroutines.flow.combine(_inSight, _charging) { seen, plugged -> seen || plugged }
                .first { it }
        }
    }

    /**
     * Reconnects when the beat this phone wants is no longer the one the
     * connection asked for. Back in use (or on the charger) it does so at
     * once; going idle it waits a minute, so a glance at another app costs
     * nothing.
     */
    private fun watchPace(app: Context) {
        val receiver = object : android.content.BroadcastReceiver() {
            override fun onReceive(c: Context?, intent: android.content.Intent?) {
                _charging.value = intent?.action == android.content.Intent.ACTION_POWER_CONNECTED
                if (_charging.value) runTrigger(com.jarvis.client.data.PhoneTriggers.Kind.NIGHT)
            }
        }
        _charging.value = com.jarvis.client.platform.PowerWatch.battery(app)?.second == true
        watchBluetooth(app)
        runCatching {
            app.registerReceiver(
                receiver,
                android.content.IntentFilter(android.content.Intent.ACTION_POWER_CONNECTED).apply {
                    addAction(android.content.Intent.ACTION_POWER_DISCONNECTED)
                },
                Context.RECEIVER_NOT_EXPORTED,
            )
        }
        scope.launch {
            kotlinx.coroutines.flow.combine(
                settings.idlePing, _inSight, _charging, _liveStatus,
                com.jarvis.client.service.BatteryWatch.saving,
            ) { _, _, _, _, _ -> wantedPace() }.collectLatest { wanted ->
                if (streamJob?.isActive != true || wanted == stream.askedPace) return@collectLatest
                if (wanted > stream.askedPace) delay(PACE_SLOW_AFTER_MS)
                startStream(force = true)
            }
        }
    }

    fun setInSight(seen: Boolean) {
        _inSight.value = seen
    }
    val presetLoading: StateFlow<PresetLoading.Item?> = _presetLoading.asStateFlow()

    /**
     * What the PC is working on now and what it finished lately
     * ([com.jarvis.client.net.TaskProgress], 2026-12-15) - the Task progress
     * plate on Brain, the one-line strip above Home's chat box, and the
     * side-question decision ([com.jarvis.client.net.SideQuestions]) all read
     * this. It is filled by the SAME `GET /api/task` read as [presetLoading]
     * (one request feeds both, no second timer), and emptied with it when the
     * link drops or the app goes out of sight, so an old reading is never shown.
     */
    private val _taskProgress = MutableStateFlow(com.jarvis.client.net.TaskProgress.Reading.EMPTY)
    val taskProgress: StateFlow<com.jarvis.client.net.TaskProgress.Reading> = _taskProgress.asStateFlow()

    /** One read of the PC's `now` list; what is not provable is not shown. */
    suspend fun refreshPresetLoading() {
        if (_link.value != LinkState.CONNECTED || _stale.value) {
            _presetLoading.value = null
            _taskProgress.value = com.jarvis.client.net.TaskProgress.Reading.EMPTY
            _taskNow.value = emptyList()
            return
        }
        // One answer, read three times: the preset line, the task progress
        // (step, estimate, Recent list) and the live activity panel's list.
        // A PC without the route (404) or without `history` simply shows less.
        val got = api.taskNow()
        val body = (got as? ApiResult.Ok)?.value
        _presetLoading.value = body?.let { PresetLoading.parse(it) }
        _taskProgress.value = body?.let { com.jarvis.client.net.TaskProgress.parse(it) }
            ?: com.jarvis.client.net.TaskProgress.Reading.EMPTY
        _taskNow.value = com.jarvis.client.net.ActivityPanel.parseNow(body)
        // The job card (net/JobCard.kt): kept only while this phone's own
        // answer streams; the last one seen closes to "Done" when it ends.
        if (::chat.isInitialized && chat.streaming.value) {
            com.jarvis.client.net.JobCard.cardFor(_taskNow.value)?.let { _jobCard.value = JobShown(it, done = false) }
        }
    }

    /**
     * What the last preset press said, in the PC's or this app's own words.
     * Held here for the same reason as [presetApplying]: the screen that
     * pressed may be gone when the PC answers, and its sentence must not be
     * lost with it. Null before the first press and cleared when a new one
     * starts.
     */
    private val _presetNotice = MutableStateFlow<String?>(null)
    val presetNotice: StateFlow<String?> = _presetNotice.asStateFlow()

    /** Which preset the press behind [presetNotice] was for, so the words can sit by its button. */
    private val _presetNoticeId = MutableStateFlow<String?>(null)
    val presetNoticeId: StateFlow<String?> = _presetNoticeId.asStateFlow()

    private val _power = MutableStateFlow("active")
    val power: StateFlow<String> = _power.asStateFlow()

    /**
     * Why the PC is in that power mode, in its own sentence (`GET /api/version`
     * `capabilities.power.why`), or null when it did not say. The face reads
     * it for one thing: a focus session's Quiet shows the focus buddy, not a
     * sleeping animal ([com.jarvis.client.face.RestingFace]). `/api/status`
     * and the `power` event carry only the mode, so it is read again from the
     * handshake route on every `power` event, as the desktop does.
     */
    private val _powerWhy = MutableStateFlow<String?>(null)

    /**
     * Lockdown is on (backend jarvis_asks_first.py, 2026-09-28): every way out
     * of the PC asks first, or has stopped. From `/api/version`'s
     * `capabilities.lockdown` at every handshake, then the `lockdown` event.
     * False from a PC without it. Home says so while it is true.
     */
    private val _lockdown = MutableStateFlow(false)
    val lockdown: StateFlow<Boolean> = _lockdown.asStateFlow()

    /**
     * Trusted mode (backend jarvis_trusted.py, 2026-12-23): the PC's line
     * while the hour is open, then its summary until dismissed. Read at every
     * handshake, then from the `trusted` event.
     */
    private val _trusted = MutableStateFlow<com.jarvis.client.net.AsksFirst.Trusted?>(null)
    val trusted: StateFlow<com.jarvis.client.net.AsksFirst.Trusted?> = _trusted.asStateFlow()

    fun dismissTrusted() {
        if (_trusted.value?.open == false) _trusted.value = null
    }

    private suspend fun readTrusted() {
        val view = api.asksFirst() as? ApiResult.Ok ?: return
        _trusted.value = com.jarvis.client.net.AsksFirst.trustedFrom(
            view.value["trusted"] as? JsonObject,
        )
    }

    /**
     * The PC's "Watch with me" status - `{on, state, left_s, ...}`, never a
     * word from the screen ([com.jarvis.client.net.ScreenRules], JARVIS-API
     * section 62) - so Home can show the same "Atlas is watching" sign the
     * PC shows, with Stop. Null before the first read or on a PC without it.
     */
    private val _screenWatch = MutableStateFlow<JsonObject?>(null)
    val screenWatch: StateFlow<JsonObject?> = _screenWatch.asStateFlow()

    private val _pending = MutableStateFlow<List<PendingItem>>(emptyList())
    val pending: StateFlow<List<PendingItem>> = _pending.asStateFlow()

    /**
     * Orders overlapping `/api/pending` reads, so a beat's older answer cannot
     * put back a card a decision has just cleared. See [PendingRefreshOrder].
     */
    private val pendingReadOrder = PendingRefreshOrder()

    /**
     * When the last `/api/pending` read was STARTED, by this phone's clock
     * (2026-11-28). [QueueBeat.discover] reads it to bound its own traffic to
     * one read a minute.
     *
     * A read that FAILED counts, deliberately: otherwise a PC whose queue route
     * is broken would be asked again every 30 s for ever. Zero means "never
     * read in this process", so the first beat after the runtime starts
     * discovers at once - which is the safe direction for a queue whose first
     * connect read also failed.
     */
    @Volatile
    private var lastQueueReadAt = 0L

    /**
     * How much of an approval card is shown at first (the owner's request of
     * 2026-10-09; [com.jarvis.client.net.CardSummary], backend
     * `jarvis_card_summary.py`).
     *
     * THE SETTING IS THE PC'S, kept in card-prefs.json beside appearance.json,
     * and read over `GET /api/card-prefs` - read again on every refresh of the
     * approval queue, so a change made on the PC (or by asking Atlas) is
     * picked up here without a restart, and a click that arrives from the PC's
     * own event stream is honoured too.
     *
     * The default until a read answers is "start short": nothing is guessed
     * about the owner's choice, and a PC with no such route draws cards as it
     * always did.
     */
    private val _cardMode = MutableStateFlow(com.jarvis.client.net.CardSummary.DEFAULT)
    val cardMode: StateFlow<String> = _cardMode.asStateFlow()

    /** The control's own words, as the PC last sent them. */
    private val _cardMoreLabel = MutableStateFlow(com.jarvis.client.net.CardSummary.MORE_LABEL)
    val cardMoreLabel: StateFlow<String> = _cardMoreLabel.asStateFlow()

    /** True when the PC says a real choice is saved, rather than the default in use. */
    private val _cardModeStored = MutableStateFlow(false)
    val cardModeStored: StateFlow<Boolean> = _cardModeStored.asStateFlow()

    /** Where the risk rating sits, its reasons and the text size (2026-12-27). */
    private val _cardLook = MutableStateFlow(com.jarvis.client.net.CardSummary.Look())
    val cardLook: StateFlow<com.jarvis.client.net.CardSummary.Look> = _cardLook.asStateFlow()

    /**
     * Reads the PC's card setting. A failure leaves the last value alone and is
     * never fatal: this only decides which words a card draws, so a PC that
     * cannot answer must not stop a card from being decided.
     */
    suspend fun refreshCardPrefs() {
        when (val r = api.cardPrefs()) {
            is ApiResult.Ok -> {
                val view = com.jarvis.client.net.CardSummary.parse(r.value) ?: return
                _cardMode.value = view.mode
                _cardMoreLabel.value = view.moreLabel
                _cardModeStored.value = view.stored
                _cardLook.value = com.jarvis.client.net.CardSummary.look(view)
            }
            is ApiResult.Failed -> Log.w(TAG, "could not read the card setting: ${r.error}")
        }
    }

    /**
     * `GET /api/card-prefs` for the Settings row, which draws the two choices
     * itself (ui/screens/ApprovalCardsPlate.kt). A read; 404 is an older PC.
     */
    suspend fun cardPrefsRead(): ApiResult<JsonObject> = api.cardPrefs()

    /**
     * Choose how much of a card is shown at first. COSMETIC, so it is at once
     * in both directions with no approval card and no `actionBlocker` - it
     * approves nothing, starts nothing and reaches nothing, which is the same
     * rule the animal options and "How Atlas talks" follow.
     *
     * @return the sentence to show, which is the PC's own ([CardSummary.said]).
     */
    suspend fun setCardMode(mode: String): String {
        val body = com.jarvis.client.net.CardSummary.modeBody(mode)
            ?: return "That is not one of the two choices."
        val said = com.jarvis.client.net.CardSummary.said(api.cardPrefsPost(body))
        // Read back rather than assume: the lines on the screen then say what
        // the PC really holds, and a refusal changes nothing here.
        refreshCardPrefs()
        return said
    }

    /** One other card setting, or a reset ([json] from [CardSummary]). Cosmetic, at once. */
    suspend fun setCardSetting(json: String): String {
        val said = com.jarvis.client.net.CardSummary.said(api.cardPrefsPost(json))
        refreshCardPrefs()
        return said
    }

    /**
     * The ids whose approve or deny is in flight right now.
     *
     * Two taps on Approve about 100ms apart both got past [decisionBlocker] and
     * both POSTed: the blocker's "no longer pending" test reads `_pending`, and
     * `_pending` does not change until the first POST has come back. The brain
     * screen already holds a `busyId` for exactly this on memory decisions;
     * approvals never got the same treatment.
     */
    private val _deciding = MutableStateFlow<Set<String>>(emptySet())
    val deciding: StateFlow<Set<String>> = _deciding.asStateFlow()

    private val _attention = MutableStateFlow(Attention())
    val attention: StateFlow<Attention> = _attention.asStateFlow()

    private val _digest = MutableStateFlow<List<DigestItem>>(emptyList())
    val digest: StateFlow<List<DigestItem>> = _digest.asStateFlow()

    private val _inboxRead = MutableStateFlow(InboxRead())

    /** Whether each Inbox list has been read, failed, or is not on this backend. */
    val inboxRead: StateFlow<InboxRead> = _inboxRead.asStateFlow()

    private val _jobs = MutableStateFlow<List<JobRecord>>(emptyList())
    val jobs: StateFlow<List<JobRecord>> = _jobs.asStateFlow()

    /**
     * "Past approvals" - past approvals, read-only (ease-of-use audit,
     * 2026-09-27, row 11). Never the same list as [pending]: this is
     * `/api/pending`'s `history` array, fetched by name ([JarvisApi.gateHistoryRead]),
     * which is a different call to a different key than the one [refreshPending]
     * makes - see that function's own comment on why the two must not mix.
     *
     * Drawn on its own screen now
     * ([com.jarvis.client.ui.screens.ApprovalsScreen]), which the Inbox's
     * "ACTIVITY" row opens; read by [refreshPastApprovals] when that screen
     * shows the list, and by [refreshInbox] alongside the Inbox's other three.
     */
    private val _pastApprovals = MutableStateFlow<List<GateHistoryItem>>(emptyList())
    val pastApprovals: StateFlow<List<GateHistoryItem>> = _pastApprovals.asStateFlow()

    private val _brain = MutableStateFlow(BrainSnapshot())

    /**
     * What the brain screen shows. Fetched on demand - when the screen opens,
     * on Refresh or Retry - and polled only if the screen is given an
     * auto-refresh interval, which is off unless the owner turns it on.
     */
    val brain: StateFlow<BrainSnapshot> = _brain.asStateFlow()

    private val _absent = MutableStateFlow<Set<String>>(emptySet())

    /**
     * Routes whose subsystem answered "not running here".
     *
     * Distinct from "empty", and the difference is the whole reason it exists:
     * an inbox with no job list because the jobs module is off, and an inbox
     * with an empty job list, look identical and mean opposite things.
     */
    val absent: StateFlow<Set<String>> = _absent.asStateFlow()

    // The owner asked on 2026-11-13 for this notice to disappear after 15 seconds.
    private const val UNDO_NOTICE_TIMEOUT_MS = 15_000L

    /** Non-null when something needs saying on screen and nowhere else will say it. */
    private val _notice = MutableStateFlow<String?>(null)
    val notice: StateFlow<String?> = _notice.asStateFlow()

    /**
     * The wait behind [showUndoNotice]'s timeout. Production delays for the
     * duration it is handed; a JVM test replaces it with a controllable fake
     * so the 14.9 s / 15.0 s boundary can be driven deterministically instead
     * of sleeping it. Nothing else in the runtime reads it.
     */
    internal var undoNoticeWait: suspend (Long) -> Unit = { delay(it) }

    /**
     * The one timer behind [showUndoNotice]. Replaced whenever a new undo
     * sentence goes up; the previous one is cancelled where it stands.
     */
    private var undoNoticeTimer: Job? = null

    /**
     * Bumped by [unpairAndClearToken] (M10). The activity listens so the
     * pairing screen comes back at once, instead of leaving Home on a link
     * whose token and address are already gone.
     */
    private val _unpaired = MutableStateFlow(0)
    val unpairedTick: StateFlow<Int> = _unpaired.asStateFlow()

    private val _problem = MutableStateFlow<com.jarvis.client.net.PlainErrors.Shown?>(null)

    /**
     * The last failure put into plain words ([com.jarvis.client.net.PlainErrors]):
     * its fix button and its scrubbed Details. It belongs to the notice on
     * screen only while [notice] is its [com.jarvis.client.net.PlainErrors.Shown.text]
     * - Home checks that, so a later, different notice never shows an old
     * failure's button or Details.
     */
    val problem: StateFlow<com.jarvis.client.net.PlainErrors.Shown?> = _problem.asStateFlow()

    private val _face = MutableStateFlow(FaceState.IDLE)

    /**
     * The face state as a flow rather than a function call.
     *
     * It has to be observable: the reconnect grace below expires on a timer, and
     * a plain function only gets re-read when some *other* piece of state
     * happens to change. A face that stays wrong until the next unrelated event
     * is the same bug as a face that never updates.
     */
    val face: StateFlow<FaceState> = _face.asStateFlow()

    private val _faceOffline = MutableStateFlow(false)

    /**
     * Atlas cannot be reached: the link has been down or stale past the
     * grace ([com.jarvis.client.face.FaceLink]). [face] is STANDBY while this
     * is true; the face adds its hollow ring and TalkBack says "Atlas isn't
     * connected" (FaceView's `offline`).
     */
    val faceOffline: StateFlow<Boolean> = _faceOffline.asStateFlow()

    private val _faceFocusQuiet = MutableStateFlow(false)

    /**
     * The face is IDLE (not STANDBY) because a focus session put the PC on
     * Quiet ([com.jarvis.client.face.RestingFace]): the focus buddy shows.
     * Only TalkBack's words use it (FaceView's `focusQuiet`).
     */
    val faceFocusQuiet: StateFlow<Boolean> = _faceFocusQuiet.asStateFlow()

    private val _faceSerious = MutableStateFlow(false)

    /**
     * A serious moment: a crisis answer is being given or spoken
     * (docs/JARVIS-API.md section 38.1, the `wellbeing` event). The animal
     * faces hold a calm, plain, neutral pose while this is true (FaceView's
     * `serious`); the mouth still follows the voice. Set by the event only -
     * true on `{"serious": true}`, false on `{"serious": false}` - with a
     * safety net: [SERIOUS_NET_MS] after the last true with no false, it
     * ends by itself, so a missed frame can never leave the face neutral for
     * good. A reconnect keeps what it had (section 38.1).
     */
    val faceSerious: StateFlow<Boolean> = _faceSerious.asStateFlow()
    private var seriousNet: Job? = null

    /** The serious moment's safety net: 600 s + 300 s (section 38.1). */
    private const val SERIOUS_NET_MS = 900_000L

    /** Where the phone keeps its copy of the sky settings (SkySettings.encode). */
    private const val SKY_PREFS = "jarvis_sky"
    private const val SKY_KEY = "stored"

    /**
     * When the link was cut - down, or up but stale - for the face; 0 while
     * it is healthy. Set from [linkDownSince] when that is earlier (the drop
     * itself), else from the moment the face job first saw it. Only the face
     * job touches it.
     */
    private var faceCutSince = 0L

    // Written under the lock in startStream/stopStream (two threads - the
    // network callback and the UI - can call them at once) and read from others.
    @Volatile private var streamJob: Job? = null
    @Volatile private var watchdog: Job? = null
    @Volatile private var faceJob: Job? = null
    private var widgetJob: Job? = null

    /** Keeps [com.jarvis.client.service.PhoneAlarms]'s copy matching the PC. */
    private var phoneAlarmJob: Job? = null
    private var boardJob: Job? = null
    private var calendarWidgetJob: Job? = null
    private var habitsWidgetJob: Job? = null
    private var glassWidgetJob: Job? = null

    /**
     * The queue's own safety net - [QueueBeat]'s collector.
     *
     * Beside `widgetJob` because it exists for the same reason: every Android
     * surface reads [_pending], and a missed `approval` event used to leave a
     * decided card on the home screen, in the notification drawer and on Home
     * until something else happened to re-read. Held so a restart replaces it
     * rather than stacking a second one.
     */
    private var queueBeat: Job? = null

    /** The forced restart in flight, so two taps on Reconnect do not stack. */
    @Volatile private var restartJob: Job? = null

    @Volatile private var lastFrameAt = 0L

    /**
     * Whether the approval queue has actually been re-read since the connection
     * now open was opened.
     *
     * The watchdog's un-stale branch used to fire on "connected and stale"
     * alone. [onOpen] sets CONNECTED on its first line but only clears
     * staleness after four sequential HTTP calls, so during a slow refresh the
     * watchdog could open the gate over the queue cached from *before* the
     * disconnect. Cleared again whenever a refresh fails, so a queue that could
     * not be confirmed never counts as confirmed.
     */
    @Volatile private var refreshedSinceOpen = false

    /**
     * Whether this connection has already had its one full refresh.
     *
     * EventStream announces the connect as `Open(null)` and then the hello frame
     * as `Open(hello)`, and both land in [onOpen] — so every single connect ran
     * `refreshAll` twice, eight HTTP requests to learn one state.
     */
    @Volatile private var openRefreshDone = false

    /** The newest resume point not yet written to disk. See [noteResumePoint]. */
    @Volatile private var resumePointPending: String? = null
    @Volatile private var resumePointWrittenAt = 0L

    @Synchronized
    fun initialize(context: Context) {
        if (started) return
        val app = context.applicationContext

        // Built as LOCALS first, then published to the lateinit fields.
        //
        // Not style. The previous version assigned `chat = ChatSession(api)`
        // two lines above `api = JarvisApi(...)`, and because `api` is
        // lateinit the compiler had nothing to say about it — so every cold
        // start threw UninitializedPropertyAccessException out of the first
        // line of onCreate and the app closed before it drew anything.
        // Locals make the compiler enforce the order, so the whole class of
        // bug cannot come back the next time something is inserted here.
        val clientSettings = ClientSettings(app)
        com.jarvis.client.ui.Haptics.init(app) { clientSettings.hapticLevel.value }
        val tokenStore = TokenStore(app)
        val modelsStore = ModelsCacheStore(app)
        val jarvisApi = JarvisApi(clientSettings, tokenStore)
        // A temporary chat only on a PC that says it has one (docs/JARVIS-API.md
        // section 18.1): read from the last handshake, when it is asked.
        val chatSession = ChatSession(
            jarvisApi,
            onPhoneAnswer = { question, answer, picture -> keepPhoneChat(question, answer, picture) },
            canTemporary = { can(com.jarvis.client.net.TemporaryChat.CAPABILITY) },
            canPrivate = { can(com.jarvis.client.net.TemporaryChat.PRIVATE_CAPABILITY) },
            // "A new conversation starts after ..." (Settings, this phone only):
            // read at the moment the decision is made, so a change takes effect
            // with the next question - and a missing or unreadable choice reads
            // as 30 minutes, never as "never" (ChatHistory.idleNewMsFor).
            idleWaitMs = { com.jarvis.client.net.ChatHistory.idleNewMsFor(clientSettings.idleNewChoice.value) },
            // An answer that left a NOTE waiting on its card (2026-11-02): the
            // chat says "Waiting for your approval." and, until this existed,
            // went on saying it after the note was filed. Followed on the
            // runtime's own scope below, so leaving Home does not lose it.
            onNoteWaiting = { job, question, waiting -> followNoteAnswer(job, question, waiting) },
            // A new or different chat: the old "heard" line goes with the old one.
            // So does what the phone's own model remembers of it.
            onOtherChat = {
                if (::voice.isInitialized) voice.clearTranscript()
                phoneFallbackHolder?.forget()
            },
        )
        // The link check is a lambda, not a value: it is read at the moment
        // "hey Atlas" ON is asked for, and `actionBlocker` reads the flows.
        val voiceSession = VoiceSession(
            app,
            jarvisApi,
            scope,
            linkBlocker = { actionBlocker() },
            // For "private answers stay on screen": tools that ran (the `step`
            // event), and whether the stream could have told us.
            toolWatch = {
                com.jarvis.client.voice.PrivateAloud.Watch(
                    runs = toolRuns,
                    drops = streamOpens,
                    live = _link.value == LinkState.CONNECTED && !_stale.value,
                    privateRuns = privateToolRuns,
                    screenRuns = screenReads,
                )
            },
            // "Say 'One moment' if I'm kept waiting" (Checks), read when a
            // tool starts during a spoken question.
            // Slow Live answers (2026-12-26): the PC's choice, from Live's status,
            // and the errand that a moved answer becomes.
            liveSlow = { com.jarvis.client.voice.LiveErrands.slowOf(_liveStatus.value) },
            liveErrandsWorking = {
                ((_liveStatus.value?.get("errands") as? JsonObject)?.get("working") as? JsonPrimitive)
                    ?.takeIf { !it.isString }?.content?.toIntOrNull() ?: 0
            },
            onLiveSlowMove = { question, quiet -> scope.launch { liveErrandStart(question, quiet) } },
            oneMoment = { clientSettings.oneMoment.value },
            // "Play a short sound when I finish speaking" (Checks), read
            // each time the "I heard you" sound would play.
            heardSoundOn = { clientSettings.heardSound.value },
            tidySpeechOn = { clientSettings.tidySpeech.value },
            // "Mic button while Atlas is busy" ([MicPress]), the PC's value.
            micPress = { clientSettings.micPress.value },
            chatBusy = { chat.streaming.value || followUps.state.value.running },
            onQueued = { words, spoken, stopsBefore -> addSpokenFollowUp(words, spoken, stopsBefore) },
            stopCount = { followUps.stops },
            onTurnEnded = { missing -> afterVoiceTurn(missing) },
            // "Read out answers that use what Atlas remembers" (Settings,
            // Voice) - the owner's setting of 2026-11-05, this phone's own
            // and OFF by default. Read per sentence, so a switch changed
            // mid-answer applies at the next sentence, and only ever used for
            // a mic-press question asked while the phone was unlocked.
            memoryAloudOn = { clientSettings.readMemoriesAloud.value },
            // Where the owner cut a spoken answer off: sent once, with the
            // next question (typed or spoken), as `interrupted`.
            onCutOff = { said -> chatSession.cutOff.cut(said, android.os.SystemClock.elapsedRealtime()) },
            // "Open a chat" while Floating Atlas is up (JARVIS-API §56).
            // Gated here, not in VoiceSession, on the setting being
            // anything but OFF: the phrase always still reaches the model
            // like any other sentence (see the constructor param's own
            // doc) - this only decides whether it ALSO pops the app to the
            // front, which nobody who never turned Floating Atlas on
            // should see happen out of nowhere.
            onOpenChatPhrase = {
                if (clientSettings.floatingAvatar.value != com.jarvis.client.data.FloatingAvatarMode.OFF) {
                    val intent = android.content.Intent(app, MainActivity::class.java)
                        .setAction(MainActivity.ACTION_START_VOICE)
                        .addFlags(
                            android.content.Intent.FLAG_ACTIVITY_NEW_TASK or
                                android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP,
                        )
                    runCatching { app.startActivity(intent) }
                }
            },
            // "Turn on/off hands-free" said in Atlas Live (2026-11-04): the
            // phone answers it, the same parser the typed chat uses, so the two
            // surfaces cannot say different things about one switch.
            onHandsfreeCommand = { asked -> handsfreeCommand(asked) },
            // "stop reading remembered answers out loud" / "read everything out
            // loud" / the state question, said in Atlas Live or by "hey
            // Atlas" (the owner's decision of 2026-11-07): the switch is this
            // phone's own, so the phone changes it - the same parser the typed
            // box uses, so the two surfaces cannot disagree.
            onReadMemoriesCommand = { change -> readMemoriesCommand(change) },
            // "Listen while my PC is off" (2026-12-13): this phone's own switch.
            onWakeAwayCommand = { change -> wakeAwayCommand(change) },
            // Quick phrase "Stop" for a ringing alarm (2026-12-15): this phone's own switch.
            onQuickStopCommand = { change -> quickStopCommand(change) },
            onPhoneUpdateCommand = { words -> startPhoneUpdate(words) },
            // "update Atlas" with no device named (2026-12-26): the owner's setting.
            onUpdateAtlasCommand = { words -> updateAtlasWords(words) },
            onScreenTaskCommand = { words ->
                phoneExtrasCommand(words) ?: startScreenTask(words, screenAsks = false)
            },
            onScreenAsk = { words -> screenAskSpoken(words) },
            onStatusAnswered = { s ->
                settings.wakeLastOn = s.wakeWordOn
                settings.wakeLastThreshold = com.jarvis.client.voice.WakeRules.threshold(s)
            },
            // "turn on the phone's model" / "turn off local AI" / the state
            // question, said in Atlas Live (2026-12-12): the switch is this
            // phone's own, so the phone changes it - the same parser the typed
            // box uses, so the two surfaces cannot disagree.
            onLocalAiCommand = { change -> localAiCommand(change) },
            // "How far is the download?" about this phone's own downloads.
            onDownloadAsk = { words -> downloadStatusAnswer(words) },
            // "Help me choose a model for my phone", "test my phone model": the
            // same handler the typed box uses, so a model answer never reaches it.
            onPhoneModelCommand = { words -> phoneModelAnswer(words) },
            onConnectedHelpCommand = { asked -> connectedHelpCommand(asked) },
            phoneHearing = phoneHearing,
            // Atlas Live (voice/LiveRules.kt): lowered, not paused, while
            // the PC checks another voice; no tap buttons while a card of
            // THIS session waits (LiveRules.cardInSession - an older card
            // used to hide them for good); every reply that is about Live,
            // not a question; and the first sound of a Live answer.
            liveOn = { liveOnHere() },
            bargeStyle = { clientSettings.liveBargeStyle.value },
            cardShown = { liveCardHolds() },
            onLive = { heard -> onLiveReply(heard) },
            onLiveSound = { liveAnswerSounded() },
            onLiveSideTalk = { liveSideTalk() },
        ) { text, live, unverified, onRoute, onStatus, onDelta ->
            // The value `send` returns, not the shared flow read afterwards.
            // There is one `_reply`, so a typed message sent mid-answer would
            // cancel the spoken one and leave its own partial reply in there —
            // and Atlas would say it aloud as the answer to the question that
            // was spoken. `onDelta` is this same call's own local callback,
            // not a subscription to that shared flow - see ChatSession.send's
            // own doc for why that distinction is the whole point. `onRoute`
            // is the same kind of callback, for the answer's header.
            // Tagged "voice": this is the transcript the PC's speech route
            // gave back (chat history, docs/JARVIS-API.md section 18).
            // `onStatus`: a card this spoken question waits on is said aloud,
            // and then how it ended (voice/CardVoice.kt).
            // "Start a private chat", said with the talk button: this phone's own
            // switch, as when typed. Not in Atlas Live, which has no Incognito.
            if (!live && !unverified && com.jarvis.client.net.TemporaryChat.asksToStart(text)) {
                if (chat.temporary.value) com.jarvis.client.net.TemporaryChat.ALREADY
                else setTemporaryChat(true)
            } else {
                chatSession.send(
                    text, onDelta, onRoute = onRoute,
                    provenance = if (unverified) {
                        com.jarvis.client.net.Provenance.VOICE_UNVERIFIED
                    } else {
                        com.jarvis.client.net.Provenance.VOICE
                    },
                    onStatus = onStatus,
                    // Said in Atlas Live: `live: true` on the message.
                    live = live,
                )?.takeIf { it.isNotBlank() }
            }
        }

        settings = clientSettings
        // Atlas shows in Android Auto only while its switch is on.
        clientSettings.onExtraChanged = { switch, on ->
            if (switch == com.jarvis.client.data.PhoneExtras.Switch.CAR_AUTO) {
                com.jarvis.client.service.CarMediaService.setListed(app, on)
            }
        }
        com.jarvis.client.service.CarMediaService.setListed(
            app, clientSettings.extraOn(com.jarvis.client.data.PhoneExtras.Switch.CAR_AUTO),
        )
        appContext = app
        // Read the to-send list now, so nothing added later can overwrite it.
        phoneSync.load()
        // The phone's Offline switch: where its choice is stored, before any
        // internet client can be asked to connect (offline/PhoneOffline.kt).
        com.jarvis.client.offline.PhoneOfflineAndroid.remember(app)
        tokens = tokenStore
        api = jarvisApi
        appearance = AppearanceStore(app)
        menus = com.jarvis.client.data.MenuPrefs(app)
        modelsCacheStore = modelsStore
        // Read once, at startup - so a cold start with Atlas off has
        // something to paint at once instead of a blank screen while the
        // first live read times out. Never re-read after this except as a
        // side effect of a live read succeeding, in refreshModels().
        _modelsCache.value = modelsStore.load(clientSettings.host.value)
        updates = UpdateChecker(clientSettings) { pcOfflineMode() }
        // The update file of a version that is now installed is just 40 MB.
        scope.launch(Dispatchers.IO) { runCatching { UpdateChecker.sweepInstalledDownload(app) } }
        chat = chatSession
        voice = voiceSession
        // Atlas Live: a call ringing or starting while Atlas talks takes
        // the audio focus - Atlas stops, and Live pauses for the call.
        voiceSession.speaker.onFocusLost = { liveFocusLost() }
        // A question that starts ends a read-aloud that is still playing (the
        // review's F1, 2026-10-27): the recorder has no echo canceller, so the
        // clip would enter the question as Atlas's own voice. Guarded, because
        // `Speaker.stop()` stops WHICHEVER path is playing - this must never
        // cut the voice path's own speech.
        voiceSession.onQuestionStarting = { if (readingAloud.value) stopReadingAloud() }
        stream = EventStream(
            jarvisApi,
            pace = { wantedPace() },
            retryCap = {
                com.jarvis.client.net.BatteryRules.retryCapMs(
                    settings.offlineRetry.value, _inSight.value, _charging.value,
                )
            },
            waitFor = { waitToReconnect(it) },
        )
        com.jarvis.client.service.BatteryWatch.start(app, scope)
        com.jarvis.client.service.BatteryWatch.checkSetup(app)
        watchPace(app)
        started = true

        // "Record call" (2026-11-04; the frozen contract of that day). The
        // reply's `X-Jarvis-Route` may carry `"call_record": {"action": "arm"}`
        // (or `"stop"`), which ChatSession reads into its own flow
        // (net/CallRecordWire.kt). Applied ONCE, here, on the runtime's own
        // scope - so a reply that arrives as the screen turns does not lose
        // the owner's instruction, and so a second collector cannot arm twice.
        // The recorder's own words are never touched: this starts a service.
        scope.launch {
            chatSession.callRecordDirective.collect { event ->
                if (event == null) return@collect
                chatSession.consumeCallRecordDirective()
                com.jarvis.client.call.CallRecordNow.onDirective(event, app)
            }
        }

        // Directions and default apps by chat or Live (DefaultAppsRoute):
        // applied once, here, so a Live answer with the screen off still works.
        scope.launch {
            chatSession.defaultAppsRequest.collect { request ->
                if (request == null) return@collect
                chatSession.consumeDefaultAppsRequest()
                com.jarvis.client.service.PhoneDefaultApps.run(app, request)?.let(::setNotice)
            }
        }

        // The sun, moon and weather behind the animals (SkySettings): this
        // phone's last copy first, so the sky shows at once and while the PC
        // cannot be reached; then the PC's, every POLL_MS while connected.
        com.jarvis.client.face.SkyNow.stored = com.jarvis.client.net.SkySettings.decode(
            runCatching { app.getSharedPreferences(SKY_PREFS, Context.MODE_PRIVATE).getString(SKY_KEY, null) }
                .getOrNull(),
        )
        // Messages kept for the PC while it was off (offline/PcWait.kt): read
        // the list now that the storage is known, and hand it over each time
        // the link comes back and is fresh.
        pcWait.load()
        phoneSync.load()
        scope.launch {
            combine(_link, _stale) { link, stale -> link == LinkState.CONNECTED && !stale }
                .distinctUntilChanged()
                .collect { live ->
                    if (live) {
                        // Reminders and notes first; then the waiting messages.
                        kickPhoneSync()
                        kickPcWait()
                    }
                }
        }
        // A reminder or list item added on the phone while the PC is here.
        scope.launch {
            com.jarvis.client.offline.MyDayAndroid.changes.collect {
                kickPhoneSync()
                // One deleted here must ring from the PC's copy again.
                _scheduleTick.update { it + 1 }
            }
        }
        // "Send them by themselves" turned on while the PC is reachable: go now.
        scope.launch {
            com.jarvis.client.offline.PcWaitSettings.changes.collect {
                kickPhoneSync()
                kickPcWait()
            }
        }
        scope.launch {
            _link.collectLatest { link ->
                if (link != LinkState.CONNECTED) return@collectLatest
                while (true) {
                    runCatching { sky() }
                    delay(com.jarvis.client.net.SkySettings.POLL_MS)
                }
            }
        }
        // Phone quiet hours (PhoneQuiet): this phone's last copy of the PC's
        // window first, so it holds while the PC cannot be reached; then the
        // PC's own, every POLL_MS while connected.
        phoneQuietWindow = com.jarvis.client.net.PhoneQuiet.decode(
            runCatching {
                app.getSharedPreferences(com.jarvis.client.net.PhoneQuiet.PREFS, Context.MODE_PRIVATE)
                    .getString(com.jarvis.client.net.PhoneQuiet.KEY, null)
            }.getOrNull(),
        )
        scope.launch {
            _link.collectLatest { link ->
                if (link != LinkState.CONNECTED) return@collectLatest
                while (true) {
                    runCatching { limits() }
                    delay(com.jarvis.client.net.PhoneQuiet.POLL_MS)
                }
            }
        }
        // The shared animal switches (AnimalOptions) for the faces: the new
        // behaviours (face.AnimalNow) and the seasonal touches (SeasonNow),
        // whenever they arrive - this phone's copy first, then the PC's. The
        // PC's defaults until either has been heard - not counted as a read
        // (AnimalNow.reads), so a face opened before the real ones arrive
        // still takes them at once.
        scope.launch {
            appearance.animal.collect { shared ->
                val values = (shared ?: com.jarvis.client.net.AnimalOptions.Shared()).values
                com.jarvis.client.face.AnimalNow.apply(values, stored = shared != null)
                com.jarvis.client.face.SeasonNow.on = values["seasonal"] == true
                val extras = com.jarvis.client.face.FaceExtras.of(shared?.extras)
                com.jarvis.client.face.ExtrasNow.apply(extras)
                // "Hang out" is off again: a "Turn off" pressed on this phone
                // is spent, so asking for it again brings the face back here.
                if (extras != null && !extras.on("hang")) settings.setHangClosed(false)
            }
        }

        // The "PC disconnected" warning (offline/PcDown.kt): up after a short
        // wait, and kept up until the link is connected and trusted again.
        scope.launch {
            combine(_link, _stale) { link, stale ->
                isPaired() && !phoneOnlyNow() &&
                    com.jarvis.client.offline.PcDown.isDown(
                        com.jarvis.client.offline.PcDown.now.value.shown, link, stale,
                    )
            }.distinctUntilChanged().collectLatest { down ->
                if (!down) {
                    com.jarvis.client.offline.PcDown.back()
                } else {
                    com.jarvis.client.offline.PcDown.began(System.currentTimeMillis())
                    delay(com.jarvis.client.offline.PcDown.WAIT_MS)
                    com.jarvis.client.offline.PcDown.announce()
                    appContext?.let { com.jarvis.client.ui.PcDownLook.buzz(it) }
                }
            }
        }

        // "Follow the day and weather" while the PC cannot be reached: by this
        // phone's own clock, not by the weather it last heard of.
        scope.launch {
            _link.collect { com.jarvis.client.face.ExtrasNow.alone = it != LinkState.CONNECTED }
        }

        // "Watch a video together": this phone says where its video is, only
        // while the PC follows one here.
        scope.launch {
            _watchAlong.map { it?.wantsClock == true }.distinctUntilChanged()
                .collectLatest { if (it) sayWhereTheVideoIs() }
        }
        // ...and, after a one-sentence request's yes, takes its own steps once.
        scope.launch {
            _watchAlong.map { it?.phoneSteps == true }.distinctUntilChanged()
                .collect { if (it) takeWatchSteps() }
        }

        // "Watch with me" on the face too (FaceExtras.kt): the PC's or this
        // phone's own. The plain sign is what says it; this is only extra.
        scope.launch {
            kotlinx.coroutines.flow.combine(_screenWatch, com.jarvis.client.net.ScreenWatch.state) { pc, phone -> pc to phone }
                .collectLatest { (pc, phone) ->
                    fun has(k: String) = (pc?.get(k) as? JsonPrimitive)?.content == "true"
                    do {
                        com.jarvis.client.face.ExtrasNow.watching(
                            pcOn = has("on"), pcPaused = (pc?.get("state") as? JsonPrimitive)?.content == "paused",
                            pcEnding = has("ending_soon"),
                            phoneLeftMs = if (phone.on) phone.endsAt - com.jarvis.client.net.ScreenWatch.clock() else null,
                        )
                        if (phone.on) delay(5_000L)
                    } while (phone.on)
                }
        }
        // The places, holidays and clothes, read once in the background.
        com.jarvis.client.face.SceneStage.load(app)
        com.jarvis.client.platform.MusicEar.start(app)

        // Inbox tidy (docs/JARVIS-API.md section 95): the newest tidy still
        // open to Undo, read every POLL_MS while connected - a tiny read of
        // counts and words, never a sender or a subject. The clock ticks even
        // while the link is down, so an Undo whose ten minutes are up goes.
        //
        // Only while the app is in sight (2026-12-12, battery check): the Undo
        // strip is drawn on Home and nowhere else, and EventService keeps this
        // runtime alive all day, so the read used to run every 20 seconds with
        // the phone in a pocket. It starts again, at once, the moment the app
        // is back in sight - and that first pass also moves the clock, so an
        // Undo whose ten minutes ran out while the app was away goes at once.
        scope.launch {
            _inSight.collectLatest { seen ->
                if (!seen) return@collectLatest
                while (true) {
                    if (_link.value == LinkState.CONNECTED) {
                        runCatching { refreshInboxTidy() }
                    } else {
                        _inboxTidyClock.value = SystemClock.elapsedRealtime()
                    }
                    delay(InboxTidy.POLL_MS)
                }
            }
        }

        // Is the PC's own local model running? (2026-10-13.) One small read of
        // `/api/status` every POLL_MS while connected, so the line Home draws
        // from it appears within a minute and a half of a lane dying and clears
        // itself as quickly when it comes back - without the owner asking
        // anything. It used to be read only when something else happened to
        // call refreshStatus(), which on a quiet PC is nothing at all: both of
        // his lanes were dead for about five hours that way.
        // Skipped while the link is down - a PC that cannot be reached has no
        // opinion on its own model, and the link line is already saying so.
        //
        // Only while the app is in sight (2026-12-22): Home and Settings are the
        // only places that draw it, and with the app closed these two reads were
        // up to 1,920 requests a day. Back in sight, both are read at once.
        scope.launch {
            _inSight.collectLatest { seen ->
                if (!seen) return@collectLatest
                while (true) {
                    runCatching { refreshModelState() }
                    // And the lane the PC's chat uses, on the SAME beat - so the one
                    // action beside that line can be offered (the owner's decision of
                    // 2026-10-13), and so the phone can say what Atlas did about a
                    // dead lane by itself (the owner's decision of 2026-10-14:
                    // "Also restart the lane automatically when it dies").
                    //
                    // Read whether or not the line is drawn. It used to be read only
                    // while the line was up, which is exactly when "the model went
                    // down and Atlas started it again" can never be said: that is
                    // news about a lane that has just come BACK. It is one more small
                    // read of one route on a beat that already exists, not a second
                    // timer.
                    runCatching { refreshModelLane() }
                    delay(com.jarvis.client.ModelWords.POLL_MS)
                }
            }
        }

        // The "Loading the ... preset" line above Home's chat box: one small
        // read of the PC's own list of what it is working on.
        //
        // Only while the app is in sight (2026-12-12, battery check). This was
        // a read every 4 seconds, all day, because EventService keeps the
        // runtime alive in the background - about 21,000 requests a day for a
        // line nobody could see, and a phone radio that never got to rest.
        // Out of sight the line is cleared (an old reading is never shown);
        // back in sight it is read again at once.
        //
        // The live activity panel's run is tracked beside it: from when the PC
        // says it is busy to when it goes quiet again (ActivityPanel.nextRun).
        scope.launch {
            _activity.collect { a ->
                _panelRun.update {
                    com.jarvis.client.net.ActivityPanel.nextRun(it, a, System.currentTimeMillis())
                }
            }
        }
        scope.launch {
            _inSight.collectLatest { seen ->
                if (!seen) {
                    _presetLoading.value = null
                    // The task progress and the activity list come from the same read, so they go too.
                    _taskProgress.value = com.jarvis.client.net.TaskProgress.Reading.EMPTY
                    _taskNow.value = emptyList()
                    return@collectLatest
                }
                while (true) {
                    runCatching { refreshPresetLoading() }
                    delay(PresetLoading.POLL_MS)
                }
            }
        }

        // Haptic cues (ui/Haptics.kt): listening start/stop, a new approval card
        // while the app is open, and a spoken-turn notice (the one place a voice
        // problem is reported). Approve/deny buzz in ApprovalCard itself.
        scope.launch {
            var lastPhase = voice.phase.value
            voice.phase.collect { now ->
                if (now == VoiceSession.Phase.CAPTURING && lastPhase != VoiceSession.Phase.CAPTURING) {
                    com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.LISTENING_START)
                } else if (lastPhase == VoiceSession.Phase.CAPTURING && now != VoiceSession.Phase.CAPTURING) {
                    com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.LISTENING_STOP)
                }
                lastPhase = now
            }
        }
        scope.launch {
            var seen = _pending.value.map { it.id }.toSet()
            _pending.collect { items ->
                val ids = items.map { it.id }.toSet()
                val newInterrupts = items.filter { it.id !in seen }.map { it.shouldInterrupt }
                if (com.jarvis.client.ui.Haptics.appVisible &&
                    com.jarvis.client.service.ApprovalNotificationPolicy.arrivalNeedsHaptic(
                        newInterrupts,
                        com.jarvis.client.service.ApprovalNotifier.loudChannelVibrates(app),
                    )
                ) {
                    com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.APPROVAL_NEEDED)
                }
                seen = ids
            }
        }
        scope.launch {
            var hadNotice = voice.notice.value != null
            voice.notice.collect { n ->
                if (n != null && !hadNotice) com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.ERROR)
                hadNotice = n != null
            }
        }

        faceJob = scope.launch {
            // `_stale` is in the combine: a stale link is as cut as a dropped
            // one (rule 4 blocks acting on it), and the face has to hear
            // about it and about its end.
            combine(_link, _activity, _power, _pending, _attention) { _, _, _, _, _ -> }
                .combine(voice.phase) { _, _ -> }
                .combine(_stale) { _, _ -> }
                .combine(_powerWhy) { _, _ -> }
                // "Doze in quiet hours": the PC's dozing flag rides in the
                // shared animal values (AnimalOptions.DOZING).
                .combine(appearance.animal) { _, _ -> }
                .collectLatest {
                    val wait = publishFace()
                    if (wait > 0L) {
                        // Re-evaluate once the grace is up, so a reconnect that
                        // does not come back does eventually show as offline.
                        // collectLatest cancels this the moment anything
                        // changes, so a reconnect that succeeds never reaches it.
                        delay(wait)
                        publishFace()
                    }
                }
        }

        // The home-screen widgets have no collector of their own —
        // GlanceAppWidget draws once when asked and then goes back to being
        // inert, so something on this side has to ask again every time the
        // state they show could have changed. `updateAll` re-runs
        // provideGlance and pushes the new RemoteViews to every placed
        // instance; combine, not two separate collectors, so a pending item
        // arriving in the same tick as a link change still resolves to one
        // redraw.
        //
        // BOTH widgets, not just the approvals one. QuickLinkWidget renders
        // `link` and has `updatePeriodMillis="0"`, so when it was left out of
        // this loop nothing ever asked it to redraw: it froze on whatever it
        // showed when the launcher first drew it.
        //
        // `_stale` is in the combine, and leaving it out was a real bug rather
        // than an omission of taste: [ApprovalWidget] computes its `live` from
        // `stale.value` AND `link.value`, so a `_stale` transition that reaches
        // no collector changes what the widget WOULD draw without redrawing it.
        // Both directions were wrong, and both are the ordinary path:
        //
        //  - Connecting. `onOpen` sets `_link = CONNECTED` (redraw, `_stale`
        //    still true), then `refreshAll()` assigns `_pending` (redraw,
        //    `_stale` STILL true), and only then clears `_stale` - which
        //    emitted nothing. The last frame the launcher ever got was the one
        //    taken while `live` was false, so a real queue rendered
        //    "Approvals pending — desktop unreachable", with no Deny button, on
        //    a healthy link, indefinitely. With an empty queue it was worse:
        //    re-assigning `emptyList()` is conflated away by StateFlow, so the
        //    widget sat on "Not checked yet" for ever.
        //  - Going stale. The watchdog sets `_stale = true` and deliberately
        //    leaves `_link` CONNECTED, so nothing redrew and the widget kept
        //    offering a Deny that `decisionBlocker` would refuse, explaining
        //    itself only in an in-app notice nobody is looking at - which is
        //    the exact failure ApprovalWidget's own comment claims to prevent.
        // The phone's own alarms (2026-12-24): read the schedule again when
        // the link comes back and after every change, and set them from it.
        phoneAlarmJob?.cancel()
        phoneAlarmJob = scope.launch {
            combine(_link, _stale, _scheduleTick) { link, stale, tick ->
                (link == LinkState.CONNECTED && !stale) to tick
            }.collectLatest { (live, _) ->
                if (!live) return@collectLatest
                delay(PHONE_ALARM_SETTLE_MS)
                (schedule() as? ApiResult.Ok)
                    ?.let { com.jarvis.client.net.Schedule.parse(it.value) }
                    ?.let { view ->
                        val elsewhere = rungHere(
                            app,
                            view.jobs.flatMap { job -> (listOfNotNull(job.due) + job.later).map { job.id to it } },
                        )
                        runCatching { com.jarvis.client.service.PhoneAlarms.sync(app, view, elsewhere) }
                    }
                // The "Coming up soon" nudge reads a saved copy of that list,
                // which only its screen wrote: a deleted or moved item could
                // still be announced. Refreshed here once the screen made one.
                if (com.jarvis.client.data.UpcomingCache.load(app) != null) {
                    (upcoming() as? ApiResult.Ok)
                        ?.let { com.jarvis.client.net.Upcoming.parse(it.value) }
                        ?.let { com.jarvis.client.data.UpcomingCache.save(app, it) }
                }
            }
        }
        widgetJob = scope.launch {
            // `settings.security` is in this combine for the same reason
            // `boardJob` below has it, and it was the one thing missing here
            // (2026-10-07 bug audit, stream C finding C1). `ApprovalWidget`
            // reads App lock and "Hide memory lists" at DRAW time, so a card
            // already on the home screen kept its full notice title and body -
            // and a one-tap Deny - until something else happened to redraw it.
            // Switching either setting on redraws it now.
            combine(_pending, _link, _stale) { _, _, _ -> }
                .combine(settings.security) { _, _ -> }
                .collect {
                    ApprovalWidget().updateAll(app)
                    QuickLinkWidget().updateAll(app)
                    com.jarvis.client.widget.CountsWidget().updateAll(app)
                }
        }
        // The safety net under that doorbell (the owner's report of
        // 2026-10-29). `widgetJob` above only redraws when `_pending` CHANGES,
        // and the only thing that used to change it was the PC's `approval`
        // event - so one missed event, one pump that is not running, or one
        // backend restart left a decided card on the home screen with a Deny
        // that could only say "no longer waiting". One re-read of the queue,
        // every 30 seconds, and only while a card is actually waiting on a link
        // that can answer (QueueBeat.due) - which is the desktop's own
        // safety-net read, not a new poller for a card already on screen.
        //
        // AND THE HALF THAT FINDS A CARD (2026-11-28): `due` cannot see a card
        // the phone never received, because it counts `pending`. So the same
        // beat also takes a discovery read once a minute while the link is up
        // (QueueBeat.discover) - the owner's "all cards on pc should also be
        // duplicated on the atlas android app", after a `price_radar_enable`
        // card expired unseen although this phone could approve it with one
        // tap. Nothing is started or woken: it is one GET of the route every
        // surface already reads, on a runtime the OS already has alive.
        //
        // Every surface follows from it without a line of its own. A shorter
        // queue emits `_pending`, which is what widgetJob redraws the widgets
        // from and what EventService's own watcher resyncs the notification
        // drawer from - so the card leaves the home screen, the drawer and the
        // in-app list together, in one beat. A card ARRIVING does the same in
        // reverse: it appears on every surface in the pass that discovers it.
        queueBeat?.cancel()
        queueBeat = scope.launch {
            while (true) {
                delay(QueueBeat.EVERY_MS)
                val connected = _link.value == LinkState.CONNECTED
                if (QueueBeat.due(
                        waiting = _pending.value.size,
                        connected = connected,
                    ) ||
                    // ...and the half that FINDS a card rather than correcting
                    // one (2026-11-28). `due` reads `waiting` from `_pending`,
                    // so it is silent for the one case this beat exists to
                    // survive: a missed `approval` event means no card arrived,
                    // which means `waiting` is 0, which means no read. A
                    // `price_radar_enable` card lapsed that way on 2026-11-28
                    // with `decided_by: null` - and it is a one-tap approve on
                    // this phone, so nothing about the card was unrenderable.
                    // Discovery is one GET a minute, only while this runtime is
                    // already running and the link is CONNECTED, so it wakes
                    // nothing and starts nothing.
                    QueueBeat.discover(
                        connected = connected,
                        idleForMs = System.currentTimeMillis() - lastQueueReadAt,
                    )
                ) {
                    refreshPending()
                }
            }
        }
        // "Atlas widget" 1-3 (docs/JARVIS-API.md section 86): redrawn - and
        // so read again from the PC - when the link comes or goes stale, when
        // a timer or reminder changes, when the saved widgets change here,
        // when a slot is given another widget, or when App lock or "Hide
        // memory lists" changes (so the words hide, and the buttons turn into
        // "open Atlas", at once - not up to 30 minutes later). Never on a
        // clock of its own beyond the launcher's half-hourly update.
        boardJob?.cancel()
        boardJob = scope.launch {
            combine(_link, _stale, _scheduleTick, _widgetsTick, settings.homeWidgets) { _, _, _, _, _ -> }
                .combine(settings.security) { _, _ -> }
                .collect { com.jarvis.client.widget.JarvisBoardWidgets.updateAll(app) }
        }
        // Notification styles (2026-10-30): read from the PC when the link
        // comes or goes and after any change made here. The notifiers apply
        // them from [notificationStyles] at post time, so the book has to be
        // the PC's current one rather than whatever the last screen saw.
        scope.launch {
            combine(_link, _stylesTick) { _, _ -> }.collect { refreshNotificationStyles() }
        }
        // The calendar widget (2026-10-29): the sixth, and the only one that
        // shows today's plan. Redrawn when the link comes or goes stale, when
        // the calendar changes here or on the PC ([calendarTick]), and when App
        // lock or "Hide memory lists" changes - the home screen is public, so a
        // title already drawn there has to go the moment either switch goes on,
        // not up to 30 minutes later. `_stale` is in the combine for the reason
        // ApprovalWidget's is: a stale transition that reaches no collector
        // changes what the widget WOULD draw without redrawing it.
        //
        // With the app closed, only the launcher's half-hourly tick redraws it
        // (widget_calendar_info.xml's updatePeriodMillis), so just after
        // midnight it can still say yesterday for up to half an hour. Fixing
        // that needs an AlarmManager wake-up, which is not in this slice; the
        // widget's own comment says so rather than letting it be discovered.
        calendarWidgetJob?.cancel()
        calendarWidgetJob = scope.launch {
            combine(_link, _stale, _calendarTick) { _, _, _ -> }
                .combine(settings.security) { _, _ -> }
                .collect {
                    com.jarvis.client.widget.WidgetRedraw.bump()
                    com.jarvis.client.widget.CalendarWidget().updateAll(app)
                    // Its "events today" comes from the same calendar.
                    com.jarvis.client.widget.CountsWidget().updateAll(app)
                }
        }
        // The Habits widget (Streak step 2): redrawn when the link, a habit change made here
        // ([lifeLogTick]) or the two privacy switches change - the home screen is public, so a
        // habit name already drawn there goes the moment either switch goes on.
        habitsWidgetJob?.cancel()
        habitsWidgetJob = scope.launch {
            combine(_link, _stale, _lifeLogTick) { _, _, _ -> }
                .combine(settings.security) { _, _ -> }
                .collect {
                    com.jarvis.client.widget.WidgetRedraw.bump()
                    com.jarvis.client.widget.HabitsWidget().updateAll(app)
                }
        }
        // The glass look (2026-12-19, WidgetGlass): every widget reads it when
        // it draws, and nothing else redraws them when it changes, so a change
        // of the look - or of the theme, since High Contrast keeps them solid -
        // redraws all of them once. The first value is what they already show.
        // Steps under answers: a new question of this phone's starts its
        // own list; the end of its answer shows anything still running as done.
        answerStepsJob?.cancel()
        answerStepsJob = scope.launch {
            chat.streaming.drop(1).collect { on ->
                if (on) {
                    _answerSteps.value = emptyList()
                    _jobCard.value = null
                    hideOffer()
                    offerBefore = chat.history.value.lastOrNull()
                } else {
                    _answerSteps.update { com.jarvis.client.net.AnswerSteps.finish(it) }
                    _jobCard.update { it?.copy(done = true) }
                    offerAfterAnswer()
                }
            }
        }
        // Another chat, or a new one: what was brought up belonged to the old one.
        offerChatJob?.cancel()
        offerChatJob = scope.launch {
            chat.history.collect {
                if (_offer.value != null && chat.conversationIdNow() != offerConversation) hideOffer()
            }
        }
        glassWidgetJob?.cancel()
        glassWidgetJob = scope.launch {
            combine(appearance.look, appearance.chrome) { look, theme -> Triple(look.glass, look.glassLevel, theme.id) }
                .distinctUntilChanged()
                .drop(1)
                .collect {
                    com.jarvis.client.widget.WidgetRedraw.bump()
                    runCatching { ApprovalWidget().updateAll(app) }
                    runCatching { QuickLinkWidget().updateAll(app) }
                    runCatching { com.jarvis.client.widget.CalendarWidget().updateAll(app) }
                    runCatching { com.jarvis.client.widget.HabitsWidget().updateAll(app) }
                    runCatching { com.jarvis.client.widget.CountsWidget().updateAll(app) }
                    com.jarvis.client.widget.JarvisBoardWidgets.updateAll(app)
                }
        }
        // "Reading phone notifications": turning it off is immediate, so
        // whenever the switch reads as off - pressed here, or learned from
        // the PC - nothing captured stays on this phone (audit A3). Also
        // runs once at start: an off switch never has rows behind it.
        // Brain -> Model's remembered list belongs to one PC: when the phone is
        // pointed at another, what was kept for the old one stops showing.
        scope.launch {
            settings.host.collect { h -> _modelsCache.value = modelsCacheStore.load(h) }
        }
        scope.launch {
            settings.phoneNotifications.collect { on ->
                if (!on) runCatching { com.jarvis.client.data.CapturedNotifications(app).clear() }
            }
        }
    }

    /** True once there is somewhere to talk to and something to talk with. */
    fun isPaired(): Boolean =
        started && !settings.baseUrl().isNullOrEmpty() && tokens.hasToken()

    /**
     * M12: notification CONTENT is redacted when App lock/private lists say so,
     * or when the phone's own lock screen is not secure. One rule for every
     * notifier, so a swipe-only lock screen cannot show a reminder or an
     * approval body in the clear. If the context is absent, redact.
     */
    private fun notificationsLocked(security: com.jarvis.client.data.Security): Boolean =
        com.jarvis.client.data.SecurityRules.notificationsLocked(
            security,
            appContext?.let { com.jarvis.client.platform.DeviceSecure.isSecure(it) } ?: false,
        )

    // -------------------------------------------------------- handshake ----

    /**
     * `GET /api/version` first, on every launch and after every reconnect.
     * Branch on capabilities, never on version numbers.
     */
    suspend fun handshake(): ApiResult<VersionInfo> {
        val result = api.version()
        when (result) {
            is ApiResult.Ok -> {
                _version.value = result.value
                _powerWhy.value = result.value.powerWhy()
                val heardLockdown = com.jarvis.client.net.AsksFirst.lockdownFrom(
                    result.value.detail("lockdown"),
                )
                heardLockdown?.let(::noteLockdownForCloud)
                _lockdown.value = heardLockdown ?: false
                _notice.value = null
                // A new handshake may be a different (or upgraded) server:
                // ask it about the appearance route afresh.
                appearanceRoute = null
                phoneOlderByHello = com.jarvis.client.net.VersionMatch
                    .unknownCapabilities(result.value.capabilities.keys).isNotEmpty()
                scope.launch { checkVersionMatch() }
                scope.launch { readTrusted() }
            }
            is ApiResult.Failed -> _notice.value = describe(result.error, handshake = true)
        }
        return result
    }

    // ----------------------------------------------- phone and PC match ----

    @Volatile private var phoneOlderByHello = false
    /** Sticky until the app restarts: the card that showed it may be answered. */
    @Volatile private var phoneOlderByCard = false
    @Volatile private var pcOlder = false
    private val _versionNotice = MutableStateFlow<String?>(null)

    /** "This phone is older than your PC" and the like, until dismissed. */
    val versionNotice: StateFlow<String?> = _versionNotice.asStateFlow()

    private fun versionSide() = com.jarvis.client.net.VersionMatch.side(
        phoneOlder = phoneOlderByHello || phoneOlderByCard,
        pcOlder = pcOlder,
    )

    /** What was dismissed: the same mismatch stays quiet, an updated app asks again. */
    private fun versionDismissKey() = "${versionSide()}|${BuildConfig.VERSION_NAME}"

    /**
     * Tells the PC what this app can call and hears whether the PC is older
     * ([com.jarvis.client.net.VersionMatch]). A PC with no such route is older.
     * Any other failure leaves what was known.
     */
    private suspend fun checkVersionMatch() {
        when (val r = api.versionMatch(phoneOlderByHello || phoneOlderByCard)) {
            is ApiResult.Ok -> {
                com.jarvis.client.net.VersionMatch.pcOlder(r.value)?.let { pcOlder = it }
                // The PC answered and the two agree: a later mismatch is new.
                if (versionSide() == com.jarvis.client.net.VersionMatch.Side.SAME) {
                    settings.dismissedVersionNotice = null
                }
            }
            is ApiResult.Failed -> if (r.error == ApiError.NotFound) pcOlder = true
        }
        publishVersionNotice()
    }

    private fun publishVersionNotice() {
        val words = com.jarvis.client.net.VersionMatch.words(versionSide())
        _versionNotice.value =
            words?.takeIf { settings.dismissedVersionNotice != versionDismissKey() }
    }

    fun dismissVersionNotice() {
        settings.dismissedVersionNotice = versionDismissKey()
        _versionNotice.value = null
    }

    /**
     * A failure in the plain words both apps use (PlainErrors, from
     * tools/gen_plain_error_cases.py): what happened, then what to do - never
     * a raw error, an exception's text or a status number. The fix button and
     * the scrubbed technical detail are kept in [problem] for Home's notice.
     * [handshake]: `GET /api/version`, where a 404 means "not Atlas at all".
     */
    internal fun describe(e: ApiError, handshake: Boolean = false): String {
        if (e == ApiError.AlreadyHandled) return "Already handled elsewhere."
        val plain = forLink(com.jarvis.client.net.PlainErrors.forApiError(e, handshake))
        // A refused key whose 401 said why (docs/PAIRING-DESIGN.md §5.3):
        // that sentence instead of the general one. Otherwise unchanged.
        val why = if (e == ApiError.BadToken) com.jarvis.client.net.KeyRefusal.words() else null
        val shown = if (why != null) plain.copy(says = why, fix = "") else plain
        _problem.value = shown
        return shown.text
    }

    /**
     * The same plain words as [describe], for a screen that shows them itself.
     * It does NOT touch [problem]: a screen reading a failure of its own must
     * not take the button and Details away from the notice on Home.
     */
    fun noticeFor(e: ApiError): String =
        if (e == ApiError.AlreadyHandled) "Already handled elsewhere."
        else forLink(com.jarvis.client.net.PlainErrors.forApiError(e)).text

    /**
     * With no link, "took too long, restart Atlas on the PC" is wrong: the PC
     * simply can't be reached (the Brain screen, field test of 2027-01-02).
     */
    private fun forLink(p: com.jarvis.client.net.PlainErrors.Shown): com.jarvis.client.net.PlainErrors.Shown =
        if (p.kind == "timeout" && _link.value != LinkState.CONNECTED) {
            com.jarvis.client.net.PlainErrors.shown("pc_unreachable", "", p.details)
        } else {
            p
        }

    /**
     * A failure already put into plain words (a failed question, from
     * ChatSession): the notice says it, and Home shows its button and Details.
     */
    fun setProblem(shown: com.jarvis.client.net.PlainErrors.Shown) {
        _problem.value = shown
        _notice.value = shown.text
    }

    /**
     * Whether the backend reports a capability.
     *
     * §2: a capability that is false means **hide the UI for it**, not show a
     * button that 404s. Absent is also false — a server that predates a feature
     * does not report it at all.
     */
    fun can(name: String): Boolean = _version.value?.can(name) ?: false

    fun clearNotice() { _notice.value = null }

    /**
     * Takes the notice down only if it still reads [text] (and its plain-words
     * problem with it), so a stale chat failure goes once a later question
     * starts while any newer notice stays (field test 2026-12-18, finding 15).
     */
    fun clearNoticeIf(text: String) {
        if (_notice.value != text) return
        _notice.value = null
        if (_problem.value?.text == text) _problem.value = null
    }

    /** For failures the UI has no other place to put. */
    fun setNotice(text: String) { _notice.value = text }

    /**
     * Puts [text] up and takes it back down after [UNDO_NOTICE_TIMEOUT_MS],
     * unless something else replaced it in the meantime.
     *
     * Only an approved card's undo sentence ([undoNoticeFor]) comes through
     * here. Error and problem notices deliberately do not: a failure the
     * owner has not read yet stays until it is dismissed or replaced, exactly
     * as it did before 2026-11-13.
     *
     * Re-setting the same sentence restarts the 15 seconds - the owner has
     * just answered another card and is owed a full read of its sentence.
     *
     * Returns the timer so a JVM test can join it and know the clear has
     * happened; the app ignores the return value.
     */
    internal fun showUndoNotice(text: String): Job {
        _notice.value = text
        undoNoticeTimer?.cancel()
        val timer = scope.launch {
            undoNoticeWait(UNDO_NOTICE_TIMEOUT_MS)
            // Only a notice that is STILL this sentence is cleared, so an
            // older timer can never wipe a newer, different one. compareAndSet
            // makes that check and the clear one atomic step.
            _notice.compareAndSet(text, null)
        }
        undoNoticeTimer = timer
        return timer
    }

    // ----------------------------------------------------------- stream ----

    /**
     * @param force true only for a reconnect the owner asked for by tapping,
     *   or one of the two automatic cases that replace a connection known to
     *   be dead: coming back to a link that is catching up (MainActivity's
     *   onResume) and a change of network ([reconnectForNetworkChange],
     *   which waits for the network to settle). Every other automatic caller
     *   must leave it false: the early return when a stream is already
     *   running is what stops the retry paths stacking connections.
     */
    // @Synchronized: the check of streamJob and its later assignment must be one
    // step, or two concurrent callers could each open a stream. It never waits
    // for anything (it only launches), so holding the lock is brief.
    @Synchronized
    fun startStream(force: Boolean = false) {
        if (!started) return
        val running = streamJob
        if (running?.isActive == true) {
            // On a half-open socket the job stays "active" until OkHttp's 90s
            // read timeout recycles it, so the Reconnect button did nothing at
            // all for up to a minute and a half — the tap hit this early return
            // and the user had no way to tell the button from a dead one. A
            // reconnect the owner asked for replaces the job instead.
            if (!force || restartJob?.isActive == true) return
            Log.i(TAG, "reconnect asked for; replacing the running stream")
            streamJob = null
            watchdog?.cancel(); watchdog = null
            _link.value = LinkState.RECONNECTING
            _stale.value = true
            refreshedSinceOpen = false
            openRefreshDone = false
            restartJob = scope.launch {
                // cancelAndJoin, not cancel(). Cancelling and dropping the
                // handle in the same breath — which is what stopStream does —
                // leaves the old collector alive for a moment beside the new
                // one, both writing `lastEventId`, and that is how the
                // persisted resume point goes backwards.
                running.cancelAndJoin()
                // Released before re-entering, or the guard below would see a
                // restart in flight and refuse to start the replacement.
                synchronized(JarvisRuntime) {
                    restartJob = null
                    startStream()
                }
            }
            return
        }
        // A forced restart is already tearing the old stream down and will start
        // the new one itself; an automatic caller landing in that window would
        // otherwise open a second connection beside it.
        if (restartJob?.isActive == true) return
        if (linkDownSince == 0L) linkDownSince = System.currentTimeMillis()
        _link.value = LinkState.RECONNECTING
        saveQueuedForPc()
        // A new connection has confirmed nothing and refreshed nothing yet.
        refreshedSinceOpen = false
        openRefreshDone = false

        streamJob = scope.launch {
            stream.connect(
                lastEventId = settings.lastEventId,
                onResumePoint = { noteResumePoint(it) },
            )
                // Stamped HERE, upstream of `flowOn`'s buffer, so the clock the
                // watchdog reads advances when a frame ARRIVES rather than when
                // the collector gets round to it. The collector suspends for
                // tens of seconds inside onOpen -> refreshAll (four HTTP calls)
                // and onEvent -> refreshPending; stamping below the buffer meant
                // every keepalive that arrived during that work went uncounted,
                // and the 70s watchdog declared a perfectly healthy stream stale
                // and refused every approval on it.
                .onEach { lastFrameAt = SystemClock.elapsedRealtime() }
                // The one blocking socket in the app, and it was on the CPU
                // pool. Dispatchers.Default is sized to the core count — two on
                // a small phone — and this parks one of those threads on a
                // socket for the life of the connection, up to an hour, while
                // voice turns and the face collector contend for what is left.
                // Every other call in this app already uses Dispatchers.IO.
                .flowOn(Dispatchers.IO)
                .collect { signal ->
                when (signal) {
                    is EventStream.Signal.Open -> onOpen(signal.hello)
                    is EventStream.Signal.Event -> onEvent(signal.event)
                    // Nothing to do beyond the stamp in `onEach` above, which
                    // is the entire point of it arriving.
                    EventStream.Signal.Alive -> Unit
                    is EventStream.Signal.Down -> {
                        if (linkDownSince == 0L) linkDownSince = System.currentTimeMillis()
                        _link.value =
                            if (signal.attempt == 0) LinkState.RECONNECTING else LinkState.OFFLINE
                        _linkDetail.value = signal.reason
                        _stale.value = true
                        // This connection is over, so the next Open is a new one
                        // and owes us its own refresh before the watchdog may
                        // clear staleness or a second refreshAll may run.
                        refreshedSinceOpen = false
                        openRefreshDone = false
                        flushResumePoint()
                    }
                }
            }
        }

        // A stream that died on its own leaves its watchdog running; without this
        // the next start put a second one beside it (bug audit 2026-09-29).
        watchdog?.cancel()
        watchdog = scope.launch {
            val reach = com.jarvis.client.net.ReachNotice.Watch()
            while (true) {
                delay(WATCHDOG_TICK_MS)
                // "Your PC isn't answering" goes once the PC is answering again
                // (seen on a real phone: it stayed up beside "Connected").
                val shown = _notice.value
                if (shown != null && reach.answeredSince(
                        shown, SystemClock.elapsedRealtime(), lastFrameAt,
                        live = _link.value == LinkState.CONNECTED && !_stale.value,
                    )
                ) {
                    clearNoticeIf(shown)
                }
                // elapsedRealtime, not wall clock. An NTP correction or a
                // manual date change backwards made `since` negative, so
                // `since` being over the gap was false and a genuinely dead
                // half-open socket was never marked stale — which silently
                // re-enabled the approval buttons this gate exists to hold.
                val since = SystemClock.elapsedRealtime() - lastFrameAt
                if (_link.value == LinkState.CONNECTED && since > com.jarvis.client.net.LinkPace.gapMs(stream.agreedPace)) {
                    // This marks the link stale; it does not repair it. The
                    // repair is the 90s read timeout on `streamClient` — before
                    // that existed this branch was the whole response to a
                    // half-open socket, and it was not a response at all: the
                    // approvals were refused, the socket was left parked, no
                    // reconnect was attempted, and the only line that clears
                    // staleness needs a frame that was never coming. The gate
                    // held shut for ever on a link nothing was trying to fix.
                    //
                    // The two are deliberately staggered: 70s here so the owner
                    // is told the link is doubtful before anything is torn
                    // down, 90s there so the socket recycles shortly after.
                    Log.w(TAG, "no frame for ${since}ms; treating the link as stale")
                    _stale.value = true
                    _linkDetail.value = "No keepalive for ${since / 1000}s"
                    // Every OTHER place in this file that sets `_stale = true`
                    // pairs it with this - except, until now, here. Without it,
                    // a queue refreshed long ago (before this gap even started)
                    // was enough to satisfy the branch below the moment a bare
                    // keepalive slipped through, with the pending list never
                    // re-read at all. `EventStream.Signal.Alive` only stamps
                    // `lastFrameAt` (see `onEach` above `.collect` in
                    // `startStream`) - it proves the socket delivered a byte, not
                    // that any approval-resolving event survived the gap it just
                    // came out of.
                    refreshedSinceOpen = false
                } else if (_link.value == LinkState.CONNECTED && _stale.value && lastFrameAt != 0L) {
                    // And back again. Staleness used to be a one-way door: the
                    // only `_stale = false` in this file, before this branch
                    // existed, was in onOpen - so a link the watchdog had
                    // given up on stayed condemned until the stream was torn
                    // down and rebuilt.
                    //
                    // `refreshedSinceOpen` is still the load-bearing test: it
                    // only opens the gate once `refreshPending` has actually
                    // run since the gap was declared, which a real
                    // `"approval"` event forces via `onEvent` but a bare
                    // keepalive never does (see the comment on the branch
                    // above). The line that USED to sit here read exactly
                    // that flag and stopped, on the reasoning that the 90s
                    // hard read timeout on `streamClient` would force a real
                    // reconnect within twenty more seconds either way.
                    //
                    // It does not, in the one case that matters most: a
                    // socket that keeps answering. OkHttp's read timeout
                    // measures the gap since the last byte, so it only ever
                    // fires after a TRUE 90s silence - and a link whose
                    // keepalives merely slowed to 75s, or arrive on schedule
                    // again the moment the gap crosses 70s, never produces
                    // one. `EventStream.Signal.Down` never arrives,
                    // `onOpen` never re-runs, and `refreshedSinceOpen` never
                    // becomes true on its own. Reproduced by tracing the
                    // state machine by hand, not on a device: a link that
                    // recovers by resuming its OWN keepalive schedule,
                    // without ever going the full 90s silent, stayed
                    // condemned until an unrelated approval event happened
                    // to arrive - which, on a quiet night, could be never.
                    //
                    // So this branch now asks directly rather than waiting to
                    // be handed the answer. `refreshPending` is a plain GET;
                    // it needs the phone's normal network path, not this
                    // specific SSE socket, so it can succeed even seconds
                    // before the stream itself would notice anything. Called
                    // in this coroutine rather than `scope.launch`, so it
                    // naturally serialises against the next tick instead of
                    // risking two overlapping refreshes.
                    if (refreshedSinceOpen) {
                        Log.i(TAG, "keepalives resumed after ${since}ms; link is live again")
                        _stale.value = false
                        _linkDetail.value = null
                    } else if (since <= com.jarvis.client.net.LinkPace.gapMs(stream.agreedPace)) {
                        Log.i(TAG, "stale link still connected; asking directly rather than waiting")
                        refreshPending()
                        // `refreshPending` sets `refreshedSinceOpen` itself on
                        // success (and leaves it false, with its own notice,
                        // on failure) - open the gate now rather than making
                        // the owner wait for a tick that would only re-read
                        // the same flag.
                        if (refreshedSinceOpen) {
                            _stale.value = false
                            _linkDetail.value = null
                        }
                    }
                    // `since` being over the gap here (stale, and still no
                    // frame within the gap) is deliberately left to the
                    // branch above: it re-declares staleness on the next
                    // tick, which is a no-op beyond re-logging, and asking
                    // again here would just be a second attempt at a request
                    // already timing out.
                }
            }
        }
    }

    /** A reconnect waiting for the network to settle ([reconnectForNetworkChange]). */
    @Volatile private var networkReconnect: Job? = null

    /**
     * The phone's network changed - Wi-Fi to mobile data, Tailscale or
     * Meshnet switched on or off - so the connection the stream holds is
     * very likely dead, and replacing it now beats noticing ~70 seconds of
     * silence plus up to 30 seconds of back-off later (phone walk-through,
     * 2026-09-27). Called by [com.jarvis.client.platform.NetworkWatch].
     *
     * Waits [NETWORK_SETTLE_MS] first, and a second change inside that wait
     * starts the wait again: leaving the house hands Wi-Fi to mobile data
     * and the VPN re-attaches a moment later, and one reconnect after the
     * last of those is enough - so a network that flaps cannot turn into a
     * reconnect loop, and the last change is never dropped.
     *
     * Only while the link is meant to be running: a stream that was stopped
     * is never started from here. It approves nothing: a replaced stream
     * starts stale, and acting stays blocked until it is trusted again
     * (rule 4).
     */
    fun reconnectForNetworkChange() {
        if (!started) return
        networkReconnect?.cancel()
        networkReconnect = scope.launch(Dispatchers.Main) {
            delay(NETWORK_SETTLE_MS)
            if (streamJob?.isActive != true) return@launch
            Log.i(TAG, "the phone's network changed; reconnecting now")
            startStream(force = true)
        }
    }

    private val _vpnUp = MutableStateFlow<Boolean?>(null)

    /**
     * Whether this phone's default network is a VPN (Tailscale and NordVPN
     * Meshnet both are): true, false, or null when not known - no network,
     * or the watch is not running. For [LinkWords.vpnOffLine] only; nothing
     * is decided on it.
     */
    val vpnUp: StateFlow<Boolean?> = _vpnUp.asStateFlow()

    fun noteVpn(up: Boolean?) { _vpnUp.value = up }

    @Synchronized
    fun stopStream() {
        networkReconnect?.cancel(); networkReconnect = null
        restartJob?.cancel(); restartJob = null
        streamJob?.cancel(); streamJob = null
        watchdog?.cancel(); watchdog = null
        // Whatever the coalescing in noteResumePoint was still holding back, or
        // stopping the service would throw away the last few events' progress.
        flushResumePoint()
        if (linkDownSince == 0L) linkDownSince = System.currentTimeMillis()
        _link.value = LinkState.OFFLINE
        saveQueuedForPc()
        _stale.value = true
        refreshedSinceOpen = false
        openRefreshDone = false
    }

    /**
     * Remembers the resume point without writing it every time.
     *
     * Called once per event, from the stream thread, and the setter it feeds
     * writes SharedPreferences. A replay after time offline delivers hundreds of
     * events in a burst, which queued hundreds of `apply()` writes off that
     * thread. So only the newest id is kept and it is written at most once per
     * [RESUME_WRITE_GAP_MS]; the remainder is flushed when the connection ends.
     * Losing a second of progress to a process kill costs a short replay, and a
     * replayed event is only a doorbell — the refresh it rings for is
     * idempotent, so re-delivery is harmless where a skipped id is not.
     */
    private fun noteResumePoint(id: String) {
        resumePointPending = id
        val now = SystemClock.elapsedRealtime()
        if (now - resumePointWrittenAt >= RESUME_WRITE_GAP_MS) {
            resumePointWrittenAt = now
            flushResumePoint()
        }
    }

    private fun flushResumePoint() {
        val id = resumePointPending ?: return
        resumePointPending = null
        settings.lastEventId = id
    }

    /**
     * `step` events that said a tool ran, and how many times the stream has
     * (re)opened - read by the voice loop's private-answer rule
     * ([com.jarvis.client.voice.PrivateAloud.Watch]). Counters only.
     */
    @Volatile private var toolRuns = 0L

    /** Of [toolRuns], the ones whose tool is not on PrivateAloud.READ_ALOUD_TOOLS. */
    @Volatile private var privateToolRuns = 0L

    /** Of [toolRuns], the ones that were the screen being read (`read_screen`, owner 2026-09-28). */
    @Volatile private var screenReads = 0L
    @Volatile private var streamOpens = 0L

    /**
     * The newest event id the PC had when this connection opened
     * (`hello.latest`): every event at or below it is the PC replaying what
     * this phone missed (AnimalNow.isReplay), above it is live. -1 until
     * this connection's hello, or from a PC that does not send it. Read so
     * the animal's moments - a fact's nod, a long answer's glow, the focus
     * stretch - play for what happens now, never for a replay after a
     * reconnect or a restart.
     */
    @Volatile private var replayUpTo = -1L

    private suspend fun onOpen(hello: com.jarvis.client.net.HelloPayload?) {
        refreshMicPress()
        // The connect (no hello yet) forgets the last connection's replay
        // point; the hello, the first frame, brings this one's.
        replayUpTo = hello?.latest ?: -1L
        // A (re)connect: step events may have been missed since the last one.
        streamOpens += 1
        _link.value = LinkState.CONNECTED
        linkDownSince = 0L
        _linkDetail.value = null
        // A command may have been left while the phone was away.
        scope.launch { applyUiCommands() }

        // The PC's program restarted since the last hello: its event numbers
        // start again, so the old resume point means nothing (and changes made
        // around the restart would be missed quietly).
        val pcRestarted = com.jarvis.client.net.PcRestart.restarted(settings.lastPcBoot, hello?.boot)
        hello?.boot?.let { settings.lastPcBoot = it }
        if (hello?.stale == true || pcRestarted) {
            // We fell off the back of the 512-event ring buffer. Not caught up:
            // re-fetch everything and do NOT replay. Dropping the resume point
            // is deliberate — keeping it would invite a later attempt to
            // continue from an id the server no longer has.
            Log.i(TAG, "resumed stale; re-fetching all state")
            // The held-back id goes too. Otherwise the next flush writes it
            // straight back and resurrects the resume point this branch exists
            // to forget.
            resumePointPending = null
            settings.clearResumePoint()
            // A focus session's "ended" may be among what was missed: the
            // animal's focus buddy must not stay on for good.
            com.jarvis.client.face.AnimalNow.focusUnknown()
        }

        // A client that connects mid-turn has no other way to learn what Atlas
        // is doing, so take it from hello rather than assuming idle.
        hello?.activity?.let { _activity.value = Activity.from(it) }
        hello?.power?.let { _power.value = it }

        // At most one refresh per connection. EventStream emits Open twice —
        // once on connect, once when the hello frame lands — and both used to
        // run the full refresh, so a single connect cost eight HTTP requests.
        // The connect-time one already reads state from after the socket opened,
        // which is everything the second would fetch, the stale-resume case
        // above included.
        if (openRefreshDone) return
        openRefreshDone = true

        refreshAll()
        scope.launch { rereadAfterReconnect() }
        scope.launch { sayIfPcOutOfStep() }
        // Only open the gate if the queue was actually re-read: refreshPending
        // clears this flag when the fetch failed, and approving against a queue
        // that could not be confirmed is the exact hazard the gate is for.
        if (refreshedSinceOpen) _stale.value = false
    }

    /**
     * An event says *something changed*, not *here is the state*. So every one
     * of these re-fetches the real endpoint; the bus is a doorbell.
     */
    private suspend fun onEvent(event: SseEvent) {
        // Part of the PC's replay of what this phone missed (see replayUpTo).
        val replayed = com.jarvis.client.face.AnimalNow.isReplay(event.id, replayUpTo)
        when (event.kind) {
            "approval" -> {
                val phoneCardBefore = com.jarvis.client.net.PhoneNotifications
                    .cardWaiting(_pending.value.map { it.action })
                refreshPending()
                // A note from this phone was waiting on a card: ask how it went.
                if (phoneSync.state.value.items.any { it.waiting }) kickPhoneSync()
                // A second-card switch waiting on a card has no event of its
                // own (docs/JARVIS-API.md section 12: "re-read it after a
                // card is decided"). A decided card changes the queue, and
                // this is the doorbell for that, so the switches are asked
                // again - only while one of them is waiting.
                val sc = _secondCard.value
                if (sc is SecondCard.Read.Loaded && sc.status.pending.isNotEmpty()) {
                    recheckSecondCardAfterDecision(sc.status.pending)
                }
                // The big model's switches work the same way
                // (docs/JARVIS-API.md section 14: "read GET /api/big-model
                // again after a card is decided").
                val bm = _bigModel.value
                if (bm is BigModel.Read.Loaded<BigModel.Status> && bm.value.pending.isNotEmpty()) {
                    recheckBigModelAfterDecision(bm.value.pending)
                }
                // A setup's step whose card was up: a decided card is the
                // moment it is done (or refused). There is no event for it.
                val hw = _hardware.value
                if (hw is Hardware.Read.Loaded && hw.status.applying != null) {
                    scope.launch { refreshHardware() }
                }
                // A work setup's step whose card was up: a decided card is the
                // moment the model is really switched, and whether the setup's
                // model is the running one changes with it. No event for it.
                val ws = _workSetups.value
                if (ws is WorkSetups.Read.Loaded && ws.status.chosen != null) {
                    scope.launch { refreshWorkSetups() }
                }
                // A preset's apply card was up: the decided card is when the
                // switch/lane really happened, and the chosen id changes with
                // it. Re-read only when the preset contract was already loaded,
                // so an older PC is not asked for a shape it does not have.
                if (_focusPresets.value is FocusPresets.Read.Loaded) {
                    scope.launch { refreshFocusPresets() }
                }
                // And the voice cards: "hey Atlas" ON and a voice training.
                // Neither has an event of its own either, so without this the
                // Checks screen said "Waiting" over a card already decided.
                if (voice.answered.value && voice.status.value.cardWaiting) {
                    recheckVoiceAfterDecision()
                }
                // A custom-voice card (add, switch, the better voice): the PC
                // rings `voices` when one ends, and this is the belt to that
                // pair of braces - a PC whose event list drops `voices`
                // would otherwise leave "Waiting" on the Voices screen.
                val cv = customVoiceStatus()
                if (cv != null && (cv.pending != null || cv.better.pending)) refreshCustomVoices()
                // "Read phone notifications" has no event of its own either:
                // when its card leaves the queue (decided on the PC or here),
                // the switch is read again, so the listener's cached copy
                // follows it without the settings page being open (audit A2).
                val phoneCardNow = com.jarvis.client.net.PhoneNotifications
                    .cardWaiting(_pending.value.map { it.action })
                if (phoneCardBefore && !phoneCardNow) {
                    scope.launch { runCatching { phoneNotificationsSettings() } }
                }
            }
            // The PC's voice changed - a picker in either app, a speed change,
            // a personality applying its voice, or a voice deleted (`{"what",
            // "outcome"}` - a doorbell, never a name or words). The one setting
            // is read again EVERY time, not only once the Voices screen has
            // asked (2026-10-28): the Live screen named the voice it was
            // speaking in from this same read (until the owner removed that
            // line on 2026-11-02), so a change made on the desktop still has to
            // reach a phone that never opened that screen. It is one cheap GET
            // that loads no model and starts nothing (`GET /api/voice/voices`).
            "voices" -> refreshCustomVoices()
            // A deep question finished (`{"id", "state"}` only - a doorbell,
            // never the question or the answer). The list is re-read for the
            // answer, and the switches for the speed it measured.
            "deep" -> {
                // A long answer ready: the animal's glow (a doorbell only) -
                // not for a replayed one.
                com.jarvis.client.face.AnimalNow.deepEvent(event.data, replayed)
                refreshDeep()
                refreshBigModel()
            }
            "attention" -> refreshAttention()
            // A page is waiting for the owner (backend jarvis_handoff.py) -
            // a tab of Atlas's own browser has no other way to tell this
            // phone. A doorbell: the status is read again and alerts from that.
            "handoff" -> scope.launch { api.chatbotStatus(null).onOk { noteHandoff(it) } }
            // A background job changed (`backend/jarvis_jobs.py`'s `_emit`,
            // 2026-11-16): `{id, state, progress, label, note, tainted}` - a
            // label and a state, never the result and never the params. This
            // used to fall to "unhandled event kind", which is why a job that
            // finished while the owner was away waited in the Work pane for
            // him to open it. The handler keeps that pane current AND, on a
            // terminal state, posts one notification saying what ended - never
            // what it found.
            "job" -> onJobEvent(event)
            // A Live errand started or ended (2026-12-19, LiveErrands): `{id,
            // state, device}` - never the question and never the answer.
            com.jarvis.client.voice.LiveErrands.EVENT -> onLiveErrandEvent(event)
            // An answer ended with things to pick from (2026-12-22): told only
            // while the app is not in sight, and taken back once answered.
            com.jarvis.client.service.ChoiceNotifier.EVENT -> {
                val waiting = com.jarvis.client.service.ChoiceNotifier.waiting(event.data)
                val app = appContext
                when {
                    app == null || waiting == null -> Unit
                    waiting == 0 -> com.jarvis.client.service.ChoiceNotifier.cancel(app)
                    !replayed && !com.jarvis.client.ui.Haptics.appVisible ->
                        com.jarvis.client.service.ChoiceNotifier.post(app, waiting)
                }
            }
            "activity" -> {
                // The one field read straight off an event rather than
                // re-fetched: the progress line is ephemeral and travels on
                // the doorbell itself. Absent means nothing to say, so the
                // line clears - a stale "Step 2/3" under an idle face would
                // be worse than none.
                // `value.detail`, where the bus puts it - see ActivityEvent.
                // This read `activity_detail`, which no backend sends.
                _activityDetail.value = ActivityEvent.detail(event.data, ACTIVITY_DETAIL_MAX)
                // A device step ("Step 2/5: a click on the phone") is one line
                // of the live activity panel.
                notePanel(
                    com.jarvis.client.net.ActivityPanel.fromActivity(
                        _activityDetail.value, System.currentTimeMillis(),
                    ),
                )
                // A chatbot conversation has no event of its own; its progress
                // rides on this line ("Talking to Gemini: message 3 of 5.").
                // Start watching it - even one started on the desktop - so the
                // ongoing notification and Brain's card keep up.
                if (com.jarvis.client.net.Chatbot.isChatbotActivity(_activityDetail.value)) {
                    watchChatbot()
                }
                // A customer-support chat's progress rides on the same line
                // ("Chat with Groupon: message 2 of 15.").
                if (com.jarvis.client.net.Support.isSupportActivity(_activityDetail.value)) {
                    watchSupport()
                }
                refreshStatus()
            }
            "mic_press" -> refreshMicPress()
            "power", "persona" -> {
                refreshStatus()
                // Who put the PC in this mode can change while the mode
                // does not (a focus session's Quiet, then the owner's own).
                if (event.kind == "power") refreshPowerWhy()
            }
            // The Anti-Slop filter was changed somewhere else - chat, the
            // desktop card, another phone. One `antislop` frame carrying the
            // whole state, but a doorbell like the rest: the Settings plate
            // reads the route again, and nothing is fetched while that plate
            // is not open.
            com.jarvis.client.net.Antislop.EVENT -> _antislopTick.update { it + 1 }
            // A smart memory switch was changed somewhere else - chat, Live,
            // the desktop's Learning card. A doorbell: the plate re-reads.
            com.jarvis.client.net.SmartMemory.EVENT -> _smartMemoryTick.update { it + 1 }
            // How Atlas talks was changed somewhere else: a personality
            // switched from the PC's Settings page, the HUD's Presets menu or
            // the chat sentence, the manner word, humour, the voice-sync
            // switch or a dial. One `manner` frame, a doorbell like the rest:
            // the Mind plate reads `GET /api/manner` again, so the preset it
            // marks as "in use" is the PC's own answer and never a local
            // guess. One quiet read here too (2026-12-12), so the phone's own
            // small model learns the new personality even when the plate is
            // closed ([rememberPersona]).
            com.jarvis.client.net.Manner.EVENT -> _mannerTick.update { it + 1 }
                .also { scope.launch { runCatching { manner() } } }
            // The brief covers these; the Watches plate on Mind reads its
            // lists again, as the desktop's Brain does.
            "finding" -> _watchTick.update { it + 1 }
            // A model download publishes progress here: one line (percent,
            // reconnecting, stopped) with Continue after it stopped, which is
            // the same carded Install (net/ModelDownload.kt). The LIST is
            // re-read too: an install finishing, or a switch or rollback made
            // on the desktop, should change what the phone's own picker shows.
            "model" -> {
                _modelDownload.update { com.jarvis.client.net.ModelDownload.next(it, event.data) }
                refreshModels()
            }
            "voice" -> Unit
            // Announced as Signal.Open, and EventStream then falls through and
            // emits it as a generic event too - so this arrives on every
            // connect and was logging "unhandled event kind 'hello'" each
            // time. The Open carries the payload; there is nothing to do here.
            "hello" -> Unit
            // The memory extractor runs on its own once a conversation goes
            // quiet (and a "Remember:" makes a card at once), so the review
            // queue fills without anyone asking. The event carries no fact
            // text - it is a doorbell - so the queue itself is re-read, and
            // the Brain screen's cards (one card, one decision, each) show
            // what arrived. This used to be ignored, with a comment saying
            // reviewing memory was desk work; the phone has had review cards
            // since, and they sat stale until something else refreshed them.
            "proposal" -> refreshMemoryQueue()
            // Facts saved WITHOUT a card (automatic learning,
            // docs/JARVIS-API.md section 19): `{"ids": [...]}` only, never
            // the text - a doorbell like the rest. The list on Mind reads
            // itself again, and a quiet line counts them. Never a
            // notification: nothing here reaches ApprovalNotifier.
            com.jarvis.client.net.AutoLearn.EVENT -> onMemorySaved(event.data, replayed)
            // A quote went out (2026-12-12, `jarvis_quotes.py`): the words
            // travel on the event, because a quote is the one thing the PC
            // sends for this phone to show and nothing else to read. Never on
            // a replay - a reconnect must not post yesterday's quote again.
            com.jarvis.client.net.Quotes.EVENT -> if (!replayed) onQuoteEvent(event.data)
            com.jarvis.client.net.DayCounters.EVENT -> if (!replayed) onCounterEvent(event.data)
            // A mode started, stopped or changed, here or on the PC
            // (`{"changed": true}` only - a doorbell): read them again.
            com.jarvis.client.net.Modes.EVENT -> scope.launch { refreshModes() }
            // A timer, alarm or reminder went off on the PC, or Coming up
            // changed (`{"id", "kind", "state"}` only - a doorbell, never the
            // words). The list on Mind reads itself again; a job that went
            // off is read by id and shown as a notification.
            com.jarvis.client.net.Schedule.EVENT -> {
                // A to-do ticked off: the face's small cheer (2026-12-12) - not
                // for a replayed one.
                com.jarvis.client.face.AnimalNow.scheduleEvent(event.data, replayed)
                onScheduleEvent(event.data, event.id)
            }
            // An event was added, changed or deleted on the PC, or the
            // calendar's own switch was flipped there (`{"id", "state"}` only
            // - a doorbell, never a title). The calendar screen, the Brain row
            // and the home-screen widget read themselves again.
            com.jarvis.client.net.Calendar.EVENT -> _calendarTick.update { it + 1 }
            // Chat asked for a screen to be rearranged (`{"changed": true}` and
            // nothing else - a doorbell). The phone reads what is waiting for
            // IT and applies it through its own layout rules, never while the
            // link is stale (rule 4).
            com.jarvis.client.net.ChatLayout.EVENT -> scope.launch { applyUiCommands() }
            // "Ring my phone" (2026-09-28): `{"id", "state", "at", "until",
            // "seconds"}` and no words. Rings on the alarm channel, never for
            // a stale or replayed event (net/FindPhone.kt).
            com.jarvis.client.net.FindPhone.EVENT -> onRingPhone(event.data)
            com.jarvis.client.net.PhoneAppUpdate.EVENT -> onPhoneUpdateOffer(event.data)
            // Lockdown turned on or off (`{"on": bool}`, 2026-09-28): Home's
            // line follows it; "What asks first" reads itself again when shown.
            "lockdown" -> com.jarvis.client.net.AsksFirst.lockdownFrom(event.data as? JsonObject)
                ?.let { _lockdown.value = it; noteLockdownForCloud(it) }
            "trusted" -> _trusted.value =
                com.jarvis.client.net.AsksFirst.trustedFrom(event.data as? JsonObject)
            // A focus session started, changed (locked on, a drift began or
            // ended, paused...) or ended (`{"state"}` only, or a callout's
            // number - a doorbell, never what was in front). Mind's "Focus
            // session" reads itself again. The spoken line is the PC's
            // alone: the phone is refused it, and does not ask.
            "focus" -> {
                // The animal's focus buddy, and its stretch as a session ends
                // (not for a replayed end).
                com.jarvis.client.face.AnimalNow.focusEvent(event.data, replayed)
                _focusTick.update { it + 1 }
            }
            // A video watched together (no caption, title or link in it): a
            // moment is a small move of the face; anything else is a doorbell.
            com.jarvis.client.net.WatchAlong.EVENT -> {
                val data = event.data as? JsonObject
                if (!replayed && com.jarvis.client.net.WatchAlong.finished(data) &&
                    _watchAlong.value?.where == "phone"
                ) {
                    appContext?.let { com.jarvis.client.service.WatchSteps.sayFinished(it) }
                }
                // While you watch together the face watches too, instead of moving to music.
                (data?.get("on") as? JsonPrimitive)?.booleanOrNull?.let { com.jarvis.client.face.MusicNow.video = it }
                val react = com.jarvis.client.net.WatchAlong.reaction(data).takeUnless { replayed }
                if (react != null) {
                    val (kind, level) = com.jarvis.client.net.WatchAlong.kindAndLevel(data)
                    com.jarvis.client.face.AnimalNow.videoMoment(react, kind, level)
                } else if ((data?.get("state") as? JsonPrimitive)?.content != "moment") {
                    // Paused, skipped, stopped or a switch changed: the face lets go of the last one.
                    com.jarvis.client.face.AnimalNow.videoChanged()
                    scope.launch { refreshWatchAlong() }
                }
            }
            // Atlas's answer was a joke, good news or a kind word on a hard day
            // (one word, nothing of the chat): a small move of the face.
            com.jarvis.client.net.ChatReact.EVENT -> com.jarvis.client.face.AnimalNow.chatEvent(event.data, replayed)
            // The PC started, paused, extended or ended "Watch with me"
            // (the event IS the status: `{on, state, left_s, ...}`, never a
            // word from the screen). Home's sign follows it. An event that
            // is not that shape is a doorbell: the status is read again.
            com.jarvis.client.net.ScreenRules.EVENT -> {
                val status = (event.data as? JsonObject)?.takeIf { it.containsKey("state") }
                if (status != null) _screenWatch.value = status else scope.launch { refreshScreenWatch() }
            }
            // Mini agents at work: names, states and fixed phrases only. Memory
            // for the face to read when it is on screen; nothing is fetched and
            // nothing is drawn here, so a phone in a pocket does no more for it.
            com.jarvis.client.net.MiniAgents.EVENT -> if (!replayed) {
                com.jarvis.client.net.MiniAgents.shown(event.data)?.let { com.jarvis.client.face.ExtrasNow.agents(it.list, it.keepMs) }
            }
            // Atlas Live changed (`{"state", "device", "paused", "muted"...}`
            // only - a doorbell, never anything said): read it again.
            "live" -> liveRead()
            // Face and bindings changed on another device. Each device renders
            // its own face and the server is only the sync channel, so this
            // just re-reads the shared document; nothing here redraws
            // anything directly.
            "appearance" -> refreshAppearance()
            // The sun, moon or weather changed on the PC (a change made on
            // the desktop, or asked of Atlas; `{"changed": true}` only - a
            // doorbell, never the town or the weather): read them again so
            // the face and Appearance show it now, not at the next poll.
            "sky" -> runCatching { sky() }
            // One step of the tool loop - asking the model, a tool starting,
            // finishing or refused - kept for Mind's "What Atlas is doing".
            // It used to fall through to "unhandled" below.
            "step" -> {
                // Counted for "private answers stay on screen": an answer a
                // tool helped write is not read aloud (PrivateAloud).
                if (com.jarvis.client.voice.PrivateAloud.isToolRun(event.data)) toolRuns += 1
                // ...unless the tool is web search or home status (owner, 2026-09-27).
                if (com.jarvis.client.voice.PrivateAloud.isPrivateToolRun(event.data)) privateToolRuns += 1
                // ...and an answer about the screen, which "Hey Atlas" under
                // "Only trust the talk button" keeps on screen (owner, 2026-09-28).
                if (com.jarvis.client.voice.PrivateAloud.isScreenRead(event.data)) screenReads += 1
                // A tool starting during a spoken question: "One moment."
                // (once per question, before the answer makes a sound).
                if (com.jarvis.client.voice.VoiceFlow.isToolStart(event.data) && started) {
                    voice.toolStarted()
                }
                val line = com.jarvis.client.net.Steps.Line(
                    com.jarvis.client.net.Steps.clock(System.currentTimeMillis()),
                    com.jarvis.client.net.Steps.text(event.data),
                )
                _steps.update { com.jarvis.client.net.Steps.append(it, line) }
                if (::chat.isInitialized && chat.streaming.value) {
                    _answerSteps.update { com.jarvis.client.net.AnswerSteps.add(it, event.data) }
                    chat.noteStep(com.jarvis.client.net.Steps.headline(event.data))
                }
                notePanel(com.jarvis.client.net.ActivityPanel.fromStep(event.data, System.currentTimeMillis()))
            }
            // A serious moment starts or ends (section 38.1): one boolean,
            // never a word. A second true while one is open just restarts
            // the safety net.
            "wellbeing" -> {
                // A JSON true or false only - never the string "true", as
                // the desktop (typeof ... === "boolean").
                val serious = ((event.data as? JsonObject)?.get("serious") as? JsonPrimitive)
                    ?.takeIf { !it.isString }?.content?.toBooleanStrictOrNull()
                if (serious != null) onSerious(serious)
            }
            // A card the PC wants read out, something it wants this phone to do,
            // or its own receipt for a text this phone sent (net/Handsfree.kt,
            // docs/JARVIS-API.md section 191; the owner's request of
            // 2026-11-04). All three are accepted only while the PC itself says
            // the mode is armed: an event that arrives with the mode off would
            // otherwise sit in the flow until the owner turned it on, and be
            // read out minutes later as if the card had just been raised. An
            // unknown `kind` inside a `phone_command` is NOT dropped - the
            // service owes the PC a result saying this phone cannot do it.
            // "Read my texts", asked on either app (jarvis_texts.py). Answered
            // only while the switch here is on; see [answerTextsRequest].
            com.jarvis.client.net.PhoneTexts.EVENT -> answerTextsRequest(event.data)

            // An approved close (net/CloseApps.kt). See [onCloseApps].
            com.jarvis.client.net.CloseApps.EVENT -> onCloseApps(event.data)

            com.jarvis.client.net.Handsfree.EVENT_CARD,
            com.jarvis.client.net.Handsfree.EVENT_COMMAND,
            com.jarvis.client.net.Handsfree.EVENT_RESULT,
            -> {
                // The last read can be minutes old - the mode may have been
                // turned on from the PC, or the card this phone's own ON left
                // waiting may have just been approved - so the card is not
                // dropped on a stale answer: ask the PC once, then decide. A
                // PC that answered 404 for the feature is NOT asked again
                // (nothing there would send these events), and a read that
                // fails keeps what was known, so an unarmed mode still drops
                // the card exactly as before.
                if (_handsfree.value?.enabled != true && !_handsfreeMissing.value) {
                    runCatching { refreshHandsfree() }
                }
                if (_handsfree.value?.enabled != true) {
                    Log.i(TAG, "ignored ${event.kind}: hands-free is not armed on this phone")
                } else if (!handsfreeServiceOn) {
                    // Armed on the PC, but Android has not let the service run
                    // here (Atlas is in the background). Not kept for later.
                    Log.i(TAG, "ignored ${event.kind}: hands-free is not running on this phone")
                } else {
                    when (val arrived =
                        com.jarvis.client.net.Handsfree.arrival(event.kind, event.data)) {
                        is com.jarvis.client.net.Handsfree.Arrival.CardArrived ->
                            _handsfreeCard.value = arrived.card
                        is com.jarvis.client.net.Handsfree.Arrival.CommandArrived ->
                            _handsfreeCommand.value = arrived.command
                        is com.jarvis.client.net.Handsfree.Arrival.ResultArrived ->
                            _handsfreeResult.value = arrived.result
                        null -> Log.d(TAG, "a malformed ${event.kind}")
                    }
                }
            }
            else -> Log.d(TAG, "unhandled event kind '${event.kind}'")
        }
    }

    private fun onSerious(serious: Boolean) {
        seriousNet?.cancel()
        seriousNet = null
        _faceSerious.value = serious
        if (serious) {
            seriousNet = scope.launch {
                delay(SERIOUS_NET_MS)
                _faceSerious.value = false
            }
        }
    }

    suspend fun refreshAll() {
        handshake()
        refreshStatus()
        refreshPending()
        refreshAttention()
        // One small read, so chat knows whether a picture can be offered.
        refreshSecondCard()
        // And one more, so chat can say where a `#log` line will be filed.
        noteTargets()
        // The "read phone notifications" switch, so a change made on the PC
        // (or a card approved there) reaches this phone on reconnect, not
        // only when its settings page opens (audit A2). Its own failure,
        // including a PC without the route, changes nothing.
        runCatching { phoneNotificationsSettings() }
        // Whether the PC is watching its own screen, for Home's sign.
        runCatching { refreshScreenWatch() }
        // Hands-free (the owner's request of 2026-11-04): armed or not, and
        // whether this PC has it at all. Read on every open so a mode turned
        // off on the PC stops this phone's service at the next reconnect rather
        // than at the next time the Settings row is opened.
        runCatching { refreshHandsfree() }
        // Atlas Live's session too (field test 2026-12-18, finding 9): a
        // "live" event sent while the link was down is lost, so the phone kept
        // an old "off" and offered Start while the PC had Live on.
        runCatching { liveRead() }
        // ...and a video being watched together, so its sign is never missed.
        runCatching { refreshWatchAlong() }
        // The mode that is on, which may have changed on the PC while apart.
        runCatching { refreshModes() }
        // The face and colours too: an "appearance" event sent while apart is lost.
        runCatching { refreshAppearance() }
    }

    /**
     * Everything else this phone shows that may have changed while it was away
     * (sync design 2026-12-25). Only READS: the ticks make open screens and
     * widgets fetch their own lists again. Nothing is sent, replayed or run.
     * A new list on a screen adds its tick here.
     */
    private suspend fun rereadAfterReconnect() {
        listOf(
            _scheduleTick, _calendarTick, _goalsTick, _lifeLogTick, _projectsTick,
            _workoutTick, _decksTick, _focusTick, _briefingTick, _chatbotTick,
            _supportTick, _widgetsTick, _historyTick, _autoTick, _profileTick,
            _sharedTick, _aboutTick, _topicsTick, _mannerTick, _antislopTick,
            _smartMemoryTick, _backupTick, _watchTick,
        ).forEach { tick -> tick.update { it + 1 } }
        runCatching { refreshModels() }
        runCatching { refreshMemoryQueue() }
    }

    private val _historyTick = MutableStateFlow(0)

    /** Goes up on every reconnect, so History reads its list again. */
    val historyTick: StateFlow<Int> = _historyTick.asStateFlow()

    /** Reads whether the PC is watching its screen. A PC without the route changes nothing. */
    suspend fun refreshScreenWatch() {
        api.screenWatch().onOk { _screenWatch.value = it }
    }

    /**
     * "Stop watching" on the sign: ends the PC's Watch with me. **Never held
     * on a stale link and never a card**, like Stop and Stop everything -
     * ending it only ever makes Atlas look at less. The status is read
     * again afterwards, so the sign follows the PC's own answer.
     */
    suspend fun stopScreenWatch(): String? {
        val result = api.stopScreenWatch()
        refreshScreenWatch()
        // A failed stop says so (the sign stays as the PC last said it), and a
        // success says nothing. The words are ScreenPlateText.STOP_FAILED.
        return if (result is ApiResult.Failed) com.jarvis.client.net.ScreenPlateText.STOP_FAILED else null
    }

    /**
     * Reads only [_powerWhy] again. Not [handshake]: that also forgets the
     * appearance route and clears the notice, which a power change has no
     * business doing. A failed read keeps what was known.
     */
    private suspend fun refreshPowerWhy() {
        api.version().onOk { _powerWhy.value = it.powerWhy() }
    }

    suspend fun refreshStatus() {
        api.status().onOk { s ->
            _status.value = s
            s.activity?.let { _activity.value = Activity.from(it) }
            s.power?.let { _power.value = it }
            // Only ever SET from status, never cleared by it: a status poll
            // that omits the field says nothing about whether a step is
            // running, whereas the activity event above is authoritative.
            s.activityDetail?.takeIf { it.isNotBlank() }?.let {
                _activityDetail.value = it.take(ACTIVITY_DETAIL_MAX)
                notePanel(
                    com.jarvis.client.net.ActivityPanel.fromActivity(
                        _activityDetail.value, System.currentTimeMillis(),
                    ),
                )
            }
            // Idle means no step is running, whatever the last event said.
            if (_activity.value == Activity.IDLE) _activityDetail.value = null
        }
    }

    /**
     * Re-reads one thing from `/api/status`: whether the PC's local model is
     * running. Called on the quiet [com.jarvis.client.ModelWords.POLL_MS]
     * beat, and never while the link is down - a PC that cannot be reached has
     * no opinion on its own model, and the link line is already saying so.
     *
     * This is the whole of the phone's half of the 2026-10-13 fix. Both of the
     * owner's lanes were dead for about five hours with the app looking
     * normally connected, because nothing ever asked again; the fact was in
     * `/api/status` the whole time. A read that failed changes nothing -
     * `onOk` does not fire - so the warning can only ever come from the PC's
     * own word, never from this phone failing to reach it.
     *
     * Only the one field is taken. The rest of this answer is the old
     * OpenJarvis agent's (`lane`, `model`, `activity`), which this PC never
     * runs, and overwriting what [refreshStatus] has with those blanks would
     * lose the state word the face is driven by for nothing.
     */
    suspend fun refreshModelState() {
        if (_link.value != LinkState.CONNECTED) return
        api.status().onOk { s -> _status.value = _status.value?.copy(ollama = s.ollama, ollamaState = s.ollamaState) ?: s }
    }

    /**
     * Ask the PC to start the model lane that is down, then watch until it
     * answers or the PC gives up - the phone's half of the owner's decision of
     * 2026-10-13 ([com.jarvis.client.net.ModelLane]).
     *
     * THE ONE ACTION RUNS THE OWNER'S OWN WINDOWS TASK, and the PC is what runs
     * it: this sends an empty body and nothing else. There is no command line
     * here, no `ollama serve`, and no lane name - the backend looks the task up
     * on that PC, by the half of its name a rename does not touch.
     *
     * A 202 IS NOT SUCCESS. The PC says "starting" and watches the lane; this
     * then re-reads [com.jarvis.client.net.ModelLane.PATH] on
     * [com.jarvis.client.net.ModelLane.WATCH_MS] until it settles, up to
     * [com.jarvis.client.net.ModelLane.WATCH_LIMIT_MS]. Only the lane really
     * answering turns it into "up", and only that (or the PC's own `ollama`
     * field) clears the warning. **A button that reports success and changes
     * nothing is the failure this exists to prevent**, so a start that does not
     * come up leaves [laneFailure] set with the PC's own sentence and the
     * standing line untouched.
     *
     * A lane that answers now is nothing to do: the PC starts nothing, and this
     * says so rather than waiting ninety seconds for an answer already in hand.
     */
    suspend fun startModelLane() {
        if (_laneStarting.value) return
        _laneStarting.value = true
        _laneFailure.value = null
        try {
            val first = when (val asked = api.startModelLane()) {
                is ApiResult.Ok -> asked.value
                is ApiResult.Failed -> {
                    // The press itself did not land, or the PC refused it. The
                    // refusal's own sentence is already in the failure path for
                    // a 404/503; anything else gets the plain sentence.
                    _laneFailure.value = com.jarvis.client.net.ModelLane
                        .failureWords(null, com.jarvis.client.net.ModelLane.UNREACHED)
                    _modelLane.value = null
                    return
                }
            }
            _modelLane.value = first
            if (com.jarvis.client.net.ModelLane.isUp(first)) {
                // Already answering: nothing was started, and there is nothing
                // to wait for.
                refreshStatus()
                return
            }
            if (first.ok.not() || first.error.isNotEmpty()) {
                _laneFailure.value = com.jarvis.client.net.ModelLane.failureWords(first)
                return
            }
            var waited = 0L
            while (waited < com.jarvis.client.net.ModelLane.WATCH_LIMIT_MS) {
                delay(com.jarvis.client.net.ModelLane.WATCH_MS)
                waited += com.jarvis.client.net.ModelLane.WATCH_MS
                val next = when (val read = api.modelLane()) {
                    is ApiResult.Ok -> read.value
                    // A read that did not land says nothing about the lane.
                    // Keep asking; the limit below is what ends this.
                    is ApiResult.Failed -> continue
                }
                _modelLane.value = next
                if (com.jarvis.client.net.ModelLane.isUp(next)) {
                    _laneFailure.value = null
                    // The PC's own verdict, so the standing line clears from it
                    // rather than from this phone's opinion.
                    refreshStatus()
                    return
                }
                if (next.state == com.jarvis.client.net.ModelLane.DOWN && !next.canStart) {
                    // The PC has given its verdict: it did not come up. Said in
                    // the PC's own words, and the warning stays standing.
                    _laneFailure.value = com.jarvis.client.net.ModelLane
                        .failureWords(next, com.jarvis.client.net.ModelLane.UNSETTLED)
                    refreshStatus()
                    return
                }
            }
            // Out of time before the PC gave a verdict: never read as "up".
            _laneFailure.value = com.jarvis.client.net.ModelLane.UNSETTLED
            refreshStatus()
        } finally {
            _laneStarting.value = false
        }
    }

    /**
     * Reads the lane the PC's chat uses, for the standing model line's one
     * action AND for what Atlas did about a dead lane by itself. Called on the
     * same beat as `/api/status`, whether or not that line is drawn: the PC's
     * own `auto_note` is news about a lane that has come BACK, which is exactly
     * when the line has cleared. A read that fails leaves what was last known: a
     * failure is not evidence about the lane.
     */
    suspend fun refreshModelLane() {
        if (_link.value != LinkState.CONNECTED) return
        api.modelLane().onOk { _modelLane.value = it }
    }

    /**
     * Turns the PC's automatic restarting of a dead model lane off, or back on
     * (the owner's decision of 2026-10-14: "Also restart the lane automatically
     * when it dies" - and this is how he takes it back, because a dead process
     * cannot say whether it crashed or was stopped on purpose).
     *
     * Both directions are immediate and neither raises a card: OFF only narrows
     * what Atlas does, and ON is the same action the Start button beside it
     * takes in the same second. The phone never changes its own words to claim
     * a change: only the PC's own answer is kept, and a refusal is said plainly
     * in [laneAutoFailure] with the switch exactly as it was.
     */
    suspend fun setLaneAuto(on: Boolean) {
        if (_laneAutoBusy.value) return
        _laneAutoBusy.value = true
        _laneAutoFailure.value = null
        try {
            when (val asked = api.setModelLaneAuto(on)) {
                is ApiResult.Ok -> {
                    // The PC's own answer is the new reading, so the row is
                    // drawn from what really happened rather than from what was
                    // asked for.
                    _modelLane.value = asked.value
                    if (asked.value.ok.not() || asked.value.error.isNotEmpty()) {
                        // A refusal carries the PC's own plain sentence and the
                        // switch is left exactly as it was.
                        _laneAutoFailure.value = com.jarvis.client.net.ModelLane
                            .failureWords(asked.value,
                                com.jarvis.client.net.ModelLane.AUTO_UNREACHED)
                    }
                }
                is ApiResult.Failed -> {
                    _laneAutoFailure.value =
                        if (asked.error == ApiError.NotFound) {
                            com.jarvis.client.net.ModelLane.MISSING
                        } else {
                            com.jarvis.client.net.ModelLane.autoFailureWords("")
                        }
                }
            }
        } finally {
            _laneAutoBusy.value = false
        }
    }

    /**
     * Re-reads the model list, on a backend that has one. On any other it is
     * cleared, so the picker hides rather than showing a stale list.
     *
     * A live success also writes [modelsCache] to disk
     * (`docs/OFFLINE-MODELS-DESIGN-2026-09-27.md`), so the next cold start -
     * or the very next failure - has something to replay. A failure clears
     * [models] rather than leaving the last good answer sitting there
     * unlabelled: `BrainScreen.kt`'s `ModelsPlate` reads [models] together
     * with [modelsCache] through [com.jarvis.client.net.modelsView], and
     * that function's whole contract is that a null [models] means "fall
     * back to the cache, and say plainly it is old" - a stale value left in
     * [models] itself would draw as though it were still live. The on-disk
     * cache is never touched by a failure either way: only a fresh success
     * is ever worth keeping, never re-read specially, per the design doc's
     * "never fetched specially" rule.
     */
    suspend fun refreshModels() {
        if (version.value?.can("models") != true) {
            _models.value = null
            return
        }
        when (val result = api.models()) {
            is ApiResult.Ok -> {
                _models.value = result.value
                val cached = CachedModels.from(result.value, System.currentTimeMillis())
                modelsCacheStore.save(cached, settings.host.value)
                _modelsCache.value = cached
            }
            is ApiResult.Failed -> _models.value = null
        }
    }

    /**
     * Asks the desktop to make [ref] the active model.
     *
     * Since the owner's manual-click rule (2026-11-09) a model picked in this
     * app's own list switches AT ONCE and raises no card; only an older PC, or
     * the chat road, still raises `switch_model`. So this records a waiting
     * request only when a card actually appeared - a 2xx alone is not a promise
     * of one, and a line claiming one would be a promise that is not kept.
     */
    suspend fun switchModel(ref: String): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val waitingBefore = _pending.value.map { it.id }.toSet()
        val result = api.switchModel(ref)
        when (result) {
            is ApiResult.Ok -> {
                refreshPending()
                refreshModels()
                // Only say "waiting for your approval" when a card really
                // appeared: the uncarded switch (claim C139, 2026-11-09)
                // raises none, and a line claiming one would be false.
                if (_pending.value.any { it.id !in waitingBefore }) {
                    noteModelRequest(install = false, ref = ref, waitingBefore = waitingBefore)
                }
            }
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
        return result
    }

    /**
     * Records a switch or install that raised a card, for the Mind screen's
     * "Waiting for your approval" line.
     *
     * The POST answers with no id, so the card is found by difference: the
     * one waiting now that was not waiting before the ask. If that is not
     * exactly one card - the re-read failed, or something else arrived at
     * the same moment - [ModelRequest.cardId] is null and Home is opened
     * without scrolling to a particular card. Either way the id is only
     * used to scroll; nothing is ever decided from here.
     */
    private fun noteModelRequest(install: Boolean, ref: String, waitingBefore: Set<String>) {
        val fresh = _pending.value.filter { it.id !in waitingBefore }
        val request = ModelRequest(
            install = install,
            ref = ref.trim(),
            cardId = fresh.singleOrNull()?.id,
            atMs = System.currentTimeMillis(),
        )
        _brain.update { it.copy(modelRequest = request) }
    }

    /** Back to the previous model. Tier `auto` on the server - never waits. */
    suspend fun rollbackModel(): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val result = api.rollbackModel()
        when (result) {
            is ApiResult.Ok -> refreshModels()
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
        return result
    }

    /**
     * Asks the desktop to download and install [ref].
     *
     * The phone-side half of CLAUDE.md's 2026-09-20 amendment: install joins
     * switch as tier `ask`, so this is the exact same shape as
     * [switchModel] - a 2xx means a decision card was raised, not that
     * anything downloaded. `ref` is typed in by the owner; there is no
     * on-phone browsing of what is installABLE, only of what already IS
     * ([refreshModels]).
     *
     * Deliberately does NOT call [refreshModels] on success, unlike
     * [switchModel] - nothing about the installed list has changed yet, only
     * a pending decision has appeared, and that decision has to be approved
     * (very possibly on the desktop, since a fresh download is exactly the
     * kind of six-to-ten-second wait worth watching) before anything is
     * different. The list catches up on its own: the `"model"` SSE event
     * already re-reads it once the desktop actually finishes, same as it
     * does for a switch made from the desktop's own Brain window.
     */
    suspend fun installModel(ref: String): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        // A blank ref is a UI bug, not a user error worth its own message -
        // the caller (ModelsPlate) disables Install until something is
        // typed, the same way it already disables Use/Roll back. Trimmed
        // rather than validated further: what counts as a real model name
        // is the desktop's call, not this app's to second-guess.
        val waitingBefore = _pending.value.map { it.id }.toSet()
        val result = api.installModel(ref.trim())
        when (result) {
            is ApiResult.Ok -> {
                refreshPending()
                // In the Model plate, with a way to reach the card, rather than
                // the shared notice it used to set. That notice said "approve
                // it" without saying where, and the card is on Home, not on
                // the screen the owner was looking at.
                noteModelRequest(install = true, ref = ref, waitingBefore = waitingBefore)
            }
            // describeDraft, not describe: a 404 here almost certainly means a
            // desktop old enough to predate this route, and describe's own
            // wording for that - "not an Atlas server" - reads as the
            // connection being hijacked. amendPending and pauseTask already
            // draw this distinction for the same reason; install missed it
            // because it was written by copying switchModel/rollbackModel,
            // neither of which is new enough on the server to ever 404 this
            // way in practice.
            is ApiResult.Failed -> _notice.value = describeDraft(result.error)
        }
        return result
    }

    // ------------------------------------------------------ second card ----

    /**
     * Re-reads `/api/second-card`. A failed read replaces what was there:
     * the plate then says it could not ask, rather than showing switches the
     * PC may no longer agree with - and chat stops offering a picture.
     */
    suspend fun refreshSecondCard() {
        _secondCard.value = SecondCard.readOf(api.secondCard())
    }

    /**
     * Re-reads the switches after an approval was decided while one of their
     * cards [waiting] - at once, then twice more a little later if the PC
     * still says it waits. The PC writes the switch when its own wait for the
     * card returns, which can land just after the event that woke this, so
     * one read alone could leave the plate on "Waiting" over a card already
     * answered. Stops as soon as any of those cards is no longer waiting.
     * Launched, so the event loop is not held up.
     */
    private fun recheckSecondCardAfterDecision(waiting: List<String>) {
        scope.launch {
            for (wait in SECOND_CARD_RECHECK_MS) {
                delay(wait)
                refreshSecondCard()
                val now = (_secondCard.value as? SecondCard.Read.Loaded)?.status?.pending ?: return@launch
                if (!now.containsAll(waiting)) return@launch
            }
        }
    }

    /**
     * Turns one second-card switch off, or asks for it to be turned on, then
     * asks the PC what actually happened - the same shape as the wake word
     * ([com.jarvis.client.voice.VoiceSession.setWakeWord]).
     *
     * ON raises one approval card on the PC (`second_card_enable`, tier
     * `ask`), so a success means "a card is up", never "it is on"; the card
     * is decided on the PC or in this phone's approval list, one at a time,
     * like any other. OFF is immediate. Either way the reply is not trusted
     * for the state: [refreshSecondCard] decides what the plate shows.
     *
     * Refused while the link is down or stale ([actionBlocker], rule 4).
     *
     * @param feature a feature id, or [SecondCard.MASTER] for the main switch.
     * @return a sentence to show, or null when the plate already says it.
     */
    suspend fun setSecondCard(feature: String, enabled: Boolean): String? {
        actionBlocker()?.let { return it }
        val result = api.setSecondCard(feature, enabled)
        // The card should appear in this phone's approvals too.
        if (enabled && result is ApiResult.Ok) refreshPending()
        refreshSecondCard()
        return SecondCard.replyLine(result)
    }

    /**
     * "Everyday chat runs on" (2026-10-05): pin everyday chat to one graphics
     * card, or go back to leaving it to Ollama. Pinning ([SecondCard.CHAT_PIN]
     * with a card id) raises one approval card - the card should appear in
     * this phone's approvals too, the same as [setSecondCard]'s own ON -
     * and changes nothing until it is approved. [SecondCard.CHAT_LEAVE] is
     * immediate.
     */
    suspend fun setChatCard(action: String, card: String?): String? {
        actionBlocker()?.let { return it }
        val result = api.setChatCard(action, card)
        if (action == SecondCard.CHAT_PIN && result is ApiResult.Ok) refreshPending()
        refreshSecondCard()
        return SecondCard.replyLine(result)
    }

    /**
     * Moving one of the second card's own switches onto a third, capable
     * graphics card, or moving it back off (2026-09-28). `assign` a feature
     * id raises one approval card (the card should appear in this phone's
     * approvals too, the same as [setSecondCard]'s own ON); `assign = null`
     * unassigns at once.
     */
    suspend fun setThirdCard(assign: String?): String? {
        actionBlocker()?.let { return it }
        val result = api.setThirdCard(assign)
        if (assign != null && result is ApiResult.Ok) refreshPending()
        refreshSecondCard()
        return SecondCard.replyLine(result)
    }

    /**
     * "When to suggest the bigger model" (2026-09-27): one signal on or off.
     * NO approval card either way - it only changes whether Atlas may
     * OFFER [SecondCard.COMBINED] on its own, never what it may do without
     * a person's yes, so there is no [refreshPending] here, unlike
     * [setSecondCard]. Refused while the link is down or stale
     * ([actionBlocker], rule 4) all the same.
     *
     * @param signal `"struggle"` or `"correction"`.
     * @return a sentence to show, or null when the plate already says it.
     */
    suspend fun setSecondCardSuggest(signal: String, enabled: Boolean): String? {
        actionBlocker()?.let { return it }
        val result = api.setSecondCardSuggest(signal, enabled)
        refreshSecondCard()
        return SecondCard.replyLine(result)
    }

    // -------------------------------------------------------- big model ----

    /**
     * Re-reads `/api/big-model`. A failed read replaces what was there: the
     * plate then says it could not ask, rather than showing switches the PC
     * may no longer agree with.
     */
    suspend fun refreshBigModel() {
        _bigModel.value = BigModel.readOf(api.bigModel())
    }

    /** [recheckSecondCardAfterDecision], for the big model's switches. */
    private fun recheckBigModelAfterDecision(waiting: List<String>) {
        scope.launch {
            for (wait in SECOND_CARD_RECHECK_MS) {
                delay(wait)
                refreshBigModel()
                val now = (_bigModel.value as? BigModel.Read.Loaded<BigModel.Status>)?.value?.pending
                    ?: return@launch
                if (!now.containsAll(waiting)) return@launch
            }
        }
    }

    /**
     * [recheckSecondCardAfterDecision], for the voice cards (the wake word's
     * and voice training's): re-reads `/api/voice/status` at once, then twice
     * more a little later while it still says a card waits. The PC records
     * the outcome when its own wait for the card returns, which can land
     * just after the event that woke this.
     */
    private fun recheckVoiceAfterDecision() {
        scope.launch {
            for (wait in SECOND_CARD_RECHECK_MS) {
                delay(wait)
                voice.refreshStatus()
                if (!voice.answered.value || !voice.status.value.cardWaiting) return@launch
            }
        }
    }

    /**
     * Turns one big-model switch off, or asks for it to be turned on, then
     * asks the PC what actually happened - the same shape as [setSecondCard].
     *
     * ON raises one approval card on the PC (`big_model_enable`, tier `ask`),
     * so a success means "a card is up", never "it is on"; the card is
     * decided on the PC or in this phone's approval list, one at a time. OFF
     * is immediate. Either way [refreshBigModel] decides what the plate shows.
     *
     * Refused while the link is down or stale ([actionBlocker], rule 4).
     *
     * @param switch [BigModel.MASTER], [BigModel.WIKI] or [BigModel.DEEP].
     * @return a sentence to show, or null when the plate already says it.
     */
    suspend fun setBigModel(switch: String, enabled: Boolean): String? {
        actionBlocker()?.let { return it }
        val result = api.setBigModel(switch, enabled)
        // The card should appear in this phone's approvals too.
        if (enabled && result is ApiResult.Ok) refreshPending()
        refreshBigModel()
        // Turning the deep-questions switch changes whether a question can be asked.
        refreshDeep()
        return BigModel.replyLine(result)
    }

    // --------------------------------------------------------- PC help ----

    /**
     * Reads `/api/pc/help` once ([PcHelp]). Nothing is kept here: the answer
     * can name programs on the PC, so the screen that asked holds it and
     * drops it when it closes. A read, so not held on a stale link.
     */
    suspend fun pcHelp(): PcHelp.Read = PcHelp.readOf(api.pcHelp())

    // -------------------------------------------------------- job list -----

    /**
     * Reads `/api/tasks` ([Tasks]): work that outlives one chat turn. Counted
     * only - ids, states, step counts and tool names, never a title or a
     * step's text. The screen that asked holds the answer, like PC help: the
     * list is small and there is nothing in it worth keeping in memory.
     */
    suspend fun tasks(): Tasks.Read = Tasks.readOf(api.tasks())

    /**
     * Steers one job: pause, resume, cancel or retry ([Tasks.ACTS]).
     *
     * **Approves nothing.** Resume puts the job back in the queue and Retry
     * tries an interrupted step again; every step still raises its own
     * approval card when its turn comes, through the same gate as any ordinary
     * tool call. The screen must never report the job as paused or resumed on
     * a click - only when a later read says so.
     */
    suspend fun taskAct(id: String, act: String): ApiResult<JsonObject> {
        // Rule 4 is about actions: resume/retry put work back in the PC's queue
        // and cancel ends it. The screens grey these buttons, but a disabled
        // button is a courtesy, not a gate - the same reason [cancelJob] holds
        // it. (The 2026-10-24 round-2 audit, M6.)
        actionBlocker()?.let { return ApiResult.Failed(ApiError.Unreachable(it)) }
        return api.taskAct(id, act)
    }

    /**
     * Answers a question a job stopped on. **Approves nothing**: the answer
     * goes into the job list, and whatever the job does next still raises its
     * own approval card when its turn comes. A blank answer is refused before
     * anything is sent.
     */
    suspend fun taskAnswer(id: String, answer: String): ApiResult<JsonObject> {
        // An answer moves the job on - an action, so the same rule-4 gate.
        actionBlocker()?.let { return ApiResult.Failed(ApiError.Unreachable(it)) }
        return api.taskAnswer(id, answer)
    }

    // ------------------------------------------------- big coding model ----

    /** Reads `/api/big-coder` ([com.jarvis.client.net.BigCoder]). A read, so not held on a stale link. */
    suspend fun bigCoder(): ApiResult<JsonObject> = api.bigCoder()

    /**
     * Asks the PC to turn the big coding model ON (ONE approval card there,
     * nothing changes before a yes) or OFF (at once). ON is held on a stale
     * link ([actionBlocker]) because it raises a card; OFF only ever tightens,
     * so it is never held - the desktop's rule too. Answers the PC's own
     * sentence.
     */
    suspend fun setBigCoder(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        val (code, body) = api.setBigCoder(on)
        if (code == 0) return com.jarvis.client.net.BigCoder.NOT_NOW
        if (code == 404) return com.jarvis.client.net.BigCoder.OLD_PC
        if (code == 401 || code == 403) return noticeFor(com.jarvis.client.net.ApiError.BadToken)
        return com.jarvis.client.net.BigCoder.said(body, on)
    }

    // -------------------------------------------------------- tutorials ----

    /**
     * Reads `/api/tutorials` once ([Tutorials]): one catalogue for both apps and
     * where the owner has read to. Nothing is kept here - the screen that asked
     * holds it and drops it when it closes. A read, so not held on a stale link.
     */
    suspend fun tutorials(): Tutorials.Read = Tutorials.readOf(api.tutorials())

    /**
     * Reads `/api/faq` once: the questions and answers, in the PC's own order.
     * A read, so not held on a stale link.
     */
    suspend fun faq(): List<Tutorials.Question>? =
        when (val answer = api.faq()) {
            is ApiResult.Ok -> Tutorials.parseFaq(answer.value)
            is ApiResult.Failed -> null
        }

    /**
     * Reads `/api/recent-changes` once ([WhatsNew]): what changed in the PC's
     * Atlas, in the PC's own words. A read, so not held on a stale link.
     */
    /**
     * A question waiting to be put in the message box ("Ask Atlas about this"
     * on the change log). The activity takes it; nothing is sent.
     */
    val askInChat = MutableStateFlow<String?>(null)

    // ------------------------------------------------------ share a copy ----
    // docs/DESIGN-SEND-A-COPY.md; shapes and words in [ShareCopy]. Atlas
    // sends nothing - the PC only writes the words and keeps pasted replies.

    /** A read of exactly what would leave: never held. */
    suspend fun sharePreview(kind: ShareCopy.Kind, id: String): ApiResult<JsonObject> =
        api.sharePreview(kind, id)

    suspend fun shareReplies(kind: ShareCopy.Kind, id: String): ApiResult<JsonObject> =
        api.shareReplies(kind, id)

    /** Keeps one pasted reply; the sentence to show when it could not. Held on
     *  a stale link, like every change (rule 4). */
    suspend fun shareReplyAdd(kind: ShareCopy.Kind, id: String, from: String, text: String): String? {
        actionBlocker()?.let { return it }
        return shareSaid(api.shareReplyAdd(kind, id, from, text))
    }

    /** Deletes one pasted reply; null when it went. */
    suspend fun shareReplyDelete(replyId: String): String? {
        actionBlocker()?.let { return it }
        return shareSaid(api.shareReplyDelete(replyId))
    }

    private fun shareSaid(r: ApiResult<JsonObject>): String? = when (r) {
        is ApiResult.Ok -> ShareCopy.refusal(r.value)
        is ApiResult.Failed -> if (r.error == ApiError.NotFound) ShareCopy.OLDER_PC else noticeFor(r.error)
    }

    /**
     * "Ask Atlas about this": the pasted reply, waiting to be attached to the
     * message box as a FILE, so the model reads it as material and never as
     * instructions. The activity takes it; nothing is sent.
     */
    val shareAttach = MutableStateFlow<AttachFile.Ready?>(null)

    /** Null when the reply is waiting in the message box, else why not. */
    fun askAboutReply(reply: ShareCopy.Reply): String? {
        val name = ShareCopy.fileName("Reply from ${reply.from.ifEmpty { "someone" }}")
        return when (val got = AttachFile.picked(
            ShareCopy.replyAsFile(reply).toByteArray(), name, "text/plain")) {
            is AttachFile.Picked.Ok -> {
                shareAttach.value = got.file
                null
            }
            is AttachFile.Picked.Refused -> got.why
        }
    }

    suspend fun whatsNew(): WhatsNew.Shown =
        when (val answer = api.recentChanges()) {
            is ApiResult.Ok -> WhatsNew.parse(answer.value)
            is ApiResult.Failed -> WhatsNew.failed(answer.error)
        }

    /**
     * Records where the owner has read to ([Tutorials.progressBody]). NO card
     * and NOT held while the event stream is stale: this is the owner marking
     * their own reading and it acts on nothing. Answers whether the PC took it,
     * so the screen can say so rather than pretending.
     */
    suspend fun markTutorial(id: String, at: Int, state: String = "in_progress"): Boolean {
        val body = Tutorials.progressBody(id, at, state).toString()
        return api.markTutorial(body) is ApiResult.Ok
    }

    // --------------------------------------------------------- hardware ----

    /** A hardware read must end: the card cannot sit at "Asking your PC…" forever. */
    private const val HARDWARE_READ_TIMEOUT_MS = 25_000L

    /** Re-reads `/api/hardware`. Reads only; a failed read is said in words. */
    suspend fun refreshHardware() {
        val result = withTimeoutOrNull(HARDWARE_READ_TIMEOUT_MS) { api.hardware() }
        _hardware.value = if (result == null) {
            Hardware.Read.Failed(Hardware.DID_NOT_ANSWER)
        } else {
            Hardware.readOf(result)
        }
    }

    /**
     * Chooses a setup, or forgets the choice ([preset] null). Choosing changes
     * no model and no setting on the PC: it lists the steps. Choosing is held
     * on a stale link ([actionBlocker], rule 4); forgetting is not - it only
     * narrows what runs.
     */
    suspend fun chooseHardware(preset: String?): String {
        if (preset != null) actionBlocker()?.let { return it }
        val result = api.hardwarePost(Hardware.APPLY_PATH, Hardware.applyBody(preset))
        refreshHardware()
        return Hardware.replyLine(result)
    }

    /**
     * Asks for ONE step of the chosen setup, by its id. The route and body are
     * read from a fresh `GET /api/hardware` ([Hardware.stepRequest]) - never
     * made up here - and the PC raises that step's own approval card, decided
     * on the PC or in this phone's approvals like any other. Only the next
     * step can be asked for; nothing is approved in bulk.
     */
    suspend fun hardwareStep(stepId: String): String {
        actionBlocker()?.let { return it }
        refreshHardware()
        val status = (_hardware.value as? Hardware.Read.Loaded)?.status
            ?: return Hardware.readLine(_hardware.value) ?: Hardware.UPDATE
        return when (val ask = Hardware.stepRequest(status, stepId)) {
            is Hardware.StepAsk.No -> ask.reason
            is Hardware.StepAsk.Post -> {
                val result = api.hardwarePost(ask.route, ask.body)
                // The card should appear in this phone's approvals too.
                if (result is ApiResult.Ok) refreshPending()
                if (ask.route == SecondCard.PATH) refreshSecondCard()
                refreshHardware()
                Hardware.replyLine(result)
            }
        }
    }

    /** Asks the PC to measure the setup's models (it loads each once). */
    suspend fun measureHardware(): String {
        actionBlocker()?.let { return it }
        val result = api.hardwarePost(Hardware.MEASURE_PATH, "{}")
        refreshHardware()
        return Hardware.replyLine(result)
    }

    // ------------------------------------------------------- work setups ----

    /** Re-reads `/api/work`. Reads only; a failed read is said in words. */
    suspend fun refreshWorkSetups() {
        _workSetups.value = WorkSetups.readOf(api.workSetups())
    }

    /**
     * Chooses a work setup, or forgets the choice ([id] null). Choosing changes
     * no model and no setting on the PC: it remembers the preference and lists
     * the one step that would switch a model. Held on a stale link (rule 4);
     * forgetting is not - it only narrows what runs.
     */
    suspend fun chooseWorkSetup(id: String?): String {
        if (id != null) actionBlocker()?.let { return it }
        val result = api.workPost(WorkSetups.CHOOSE_PATH, WorkSetups.chooseBody(id))
        refreshWorkSetups()
        return WorkSetups.replyLine(result)
    }

    /**
     * Asks for the ONE step a chosen setup needs - the model switch - and
     * nothing else. The route and body are read from the PC's own answer
     * ([WorkSetups.stepRequest]) and posted through the existing switch path,
     * so the card it raises is the card the owner already knows. There is no
     * "do them all" and no download from here.
     */
    suspend fun workSetupStep(id: String): String {
        actionBlocker()?.let { return it }
        refreshWorkSetups()
        val status = (_workSetups.value as? WorkSetups.Read.Loaded)?.status
            ?: return WorkSetups.readLine(_workSetups.value) ?: WorkSetups.UPDATE
        val setup = status.setup(id)
            ?: return "That work setup is not there any more. Open it again."
        return when (val ask = WorkSetups.stepRequest(status, setup)) {
            is WorkSetups.StepAsk.No -> ask.reason
            is WorkSetups.StepAsk.Post -> {
                val result = api.hardwarePost(ask.route, ask.body)
                if (result is ApiResult.Ok) refreshPending()
                refreshHardware()
                refreshWorkSetups()
                Hardware.replyLine(result)
            }
        }
    }

    // ------------------------------------------------------- focus presets ----
    // The owner's decision of 2026-10-18: the focus presets from ONE backend
    // contract (net/FocusPresets.kt, backend/fixtures/work_presets.json).
    // Reading never changes anything; using a local preset posts the contract's
    // single apply action and switches at once with NO card (the owner's own
    // reversible click, 2026-11-09; every row since 2026-11-16, the heavy ones
    // included). The Cloud row is the ONE preset whose own pick still raises a
    // card, and the PC sends it as a separate `cloud_preset` row that this list
    // does not draw. Never name a preset here: the old comment named Coding and
    // Cloud and drifted from the PC, which is exactly why the plate's sentence
    // is now the data-free constant net/FocusPresets.HOW_PICKING_WORKS.
    //
    // A PRESS OUTLIVES THE SCREEN (owner report 2026-11-21). The owner tapped a
    // heavy preset, moved to another menu, and the phone's half of the request
    // died with the composition while the PC went on loading - so the list came
    // back pressable and could say "Chosen - not running now" over a model that
    // WAS being prepared. The press now runs on [scope] ([useFocusPresetNow]),
    // its id is published while it waits ([presetApplying]) and its sentence is
    // kept after it ([presetNotice]); the plate owns none of that. After a 200
    // the phone re-reads `/api/work` every [PRESET_POLL_INTERVAL_MS] until the
    // PC's own lane says the pressed preset is running ([awaitPresetRunning]),
    // for at most [PRESET_POLL_CAP_MS], and it never re-posts the apply while
    // it waits.

    /**
     * How often the phone re-reads `/api/work` while the PC prepares a preset,
     * and how long it keeps asking before saying it could not confirm. The
     * heavy loads the owner measured on his Pixel on 2026-11-21 took 55-66 s,
     * so the cap is comfortably past them; a load that outlives it is not
     * re-posted and not guessed at - the notice says it could not confirm and
     * the row keeps saying whatever the PC's own lane says.
     */
    internal const val PRESET_POLL_INTERVAL_MS = 2_000L
    internal const val PRESET_POLL_CAP_MS = 120_000L

    /**
     * Where one preset press gets its answers: the real PC through [api] in
     * production, a fake in a JVM test. It exists for the same reason
     * [undoNoticeWait] does - the whole press must be provable on a plain
     * computer, with no Android device and no desktop behind it. [blocker] is
     * here too so the stale-link rule can be exercised without touching the
     * private link state the app really uses.
     */
    internal interface PresetIo {
        /** The app's existing stale/link check ([actionBlocker]); a fake answers null or a sentence. */
        fun blocker(): String?

        /** One `GET /api/work`, parsed. */
        suspend fun read(): FocusPresets.Read

        /** The contract's ONE apply action, posted once per press. */
        suspend fun apply(route: String, body: String): ApiResult<Pair<Int, JsonObject?>>

        /** The reads that follow an answer: the approval queue and the hardware card. */
        suspend fun afterApply()
    }

    private val livePresetIo: PresetIo = object : PresetIo {
        override fun blocker(): String? = actionBlocker()

        override suspend fun read(): FocusPresets.Read = FocusPresets.readOf(api.focusPresets())

        override suspend fun apply(
            route: String,
            body: String,
        ): ApiResult<Pair<Int, JsonObject?>> = api.focusPresetApply(route, body)

        override suspend fun afterApply() {
            refreshPending()
            refreshHardware()
        }
    }

    /** The press's outside world; production is [livePresetIo]. A JVM test installs its own. */
    internal var presetIo: PresetIo = livePresetIo

    /**
     * The wait between the reads that follow an apply. Production waits for
     * real; a JVM test replaces it with a virtual clock so the two-minute cap
     * is driven without sleeping it - the same seam shape as [undoNoticeWait].
     */
    internal var presetPollWait: suspend (Long) -> Unit = { delay(it) }

    /**
     * One press at a time: a second tap while a preset is loading is refused
     * with [FocusPresets.ALREADY_APPLYING] before anything is posted. The
     * button is disabled by the same [presetApplying] state, but a queued
     * second tap from a screen that has not redrawn yet reaches here too.
     */
    private val presetApplyLock = Mutex()

    /** Test only: put the seams and the two flows back after a failing test. */
    internal fun resetPresetApplyState() {
        presetIo = livePresetIo
        presetPollWait = { delay(it) }
        _presetApplying.value = null
        _presetNotice.value = null
    }

    /** Re-reads the preset contract. Reads only; a failed read is said in words. */
    suspend fun refreshFocusPresets() {
        readPresetsNow()
    }

    /**
     * Uses the preset [id] from the app's own long-lived [scope].
     *
     * The screen calls THIS, never the suspend form: [scope] outlives the
     * composition, so moving to another menu or another part of the map cannot
     * cancel the press, and [presetApplying] keeps the row saying
     * [FocusPresets.PENDING] when the owner comes back. Returns the job so a
     * caller that wants to know the press ended (a JVM test) can join it; the
     * plate ignores it.
     */
    fun useFocusPresetNow(id: String, context: Int? = null): Job =
        scope.launch { applyFocusPreset(id, context) }

    /**
     * Sets the preset the PC loads when Atlas starts, or clears it when [id] is
     * null ([StartupPreset]). Setting raises the PC's one card, so it is held on
     * a stale link (rule 4); clearing is a tightening and never is. The preset
     * list is read again afterwards so the "Now:" line shows the PC's value.
     */
    /**
     * The start-up preset press, held here for the same reason as
     * [presetApplying]: setting one raises the PC's card, and the plate's own
     * `remember` would forget the press if the owner moved to another screen
     * (the rule PresetApplyTest pins on the whole plate). [startupPresetBusy]
     * is true for the whole press; [startupPresetNotice] keeps its sentence.
     */
    private val _startupPresetBusy = MutableStateFlow(false)
    val startupPresetBusy: StateFlow<Boolean> = _startupPresetBusy.asStateFlow()
    private val _startupPresetNotice = MutableStateFlow<String?>(null)
    val startupPresetNotice: StateFlow<String?> = _startupPresetNotice.asStateFlow()

    /** [setStartupPreset] on [scope], so leaving the screen does not cancel it. */
    fun setStartupPresetNow(id: String?) {
        if (_startupPresetBusy.value) return
        _startupPresetBusy.value = true
        _startupPresetNotice.value = if (id != null) com.jarvis.client.net.StartupPreset.ASKED else null
        scope.launch {
            try {
                _startupPresetNotice.value = setStartupPreset(id)
            } finally {
                _startupPresetBusy.value = false
            }
        }
    }

    suspend fun setStartupPreset(id: String?): String {
        if (id != null) actionBlocker()?.let { return it }
        val (code, body) = api.startupPreset(id)
        val said = if (code == 401 || code == 403) {
            noticeFor(com.jarvis.client.net.ApiError.BadToken)
        } else {
            com.jarvis.client.net.StartupPreset.said(code, body)
        }
        if (code != 0) runCatching { readPresetsNow() }
        return said
    }

    /**
     * [useFocusPresetNow] for a caller that has its own coroutine: the same
     * press, awaited. Kept for tests and direct callers; the plate uses the
     * non-suspending form because a screen's own scope is exactly what used to
     * cancel the press (owner report 2026-11-21).
     */
    suspend fun useFocusPreset(id: String): String = applyFocusPreset(id)

    /**
     * The ONE preset press: the contract's apply action, posted once, then the
     * wait for the PC to report the pressed preset's lane active
     * ([awaitPresetRunning]). Nothing is posted while waiting.
     *
     * [presetApplying] is set before the first suspension and cleared in
     * [finally], so a stale link, a failed read, a refused POST, a timed-out
     * wait and a success all end with a pressable button and a readable
     * sentence in [presetNotice].
     */
    private suspend fun applyFocusPreset(id: String, context: Int? = null): String {
        if (!presetApplyLock.tryLock()) return FocusPresets.ALREADY_APPLYING
        _presetApplying.value = id
        _presetNotice.value = null
        _presetNoticeId.value = id
        try {
            val said = postPresetAndWatch(id, context)
            _presetNotice.value = said
            return said
        } finally {
            _presetApplying.value = null
            presetApplyLock.unlock()
        }
    }

    /**
     * Re-reads `/api/work` through [presetIo] and keeps the answer in
     * [focusPresets] for the screens. The returned value is the one the caller
     * checks, so a concurrent screen refresh cannot change what was read.
     */
    private suspend fun readPresetsNow(): FocusPresets.Read =
        presetIo.read().also { _focusPresets.value = it }

    /**
     * Posts the one apply action the contract names (never a route invented
     * here) and, on a 200, waits for the PC to say the pressed preset is the
     * one running. Held on a stale link (rule 4); a pending preset is never
     * posted. Every row this list offers is a local preset and switches at
     * once with no card, heavy or not; only the Cloud row answers with a card
     * asked for, and this list does not offer it.
     */
    private suspend fun postPresetAndWatch(id: String, context: Int? = null): String {
        presetIo.blocker()?.let { return it }
        val view = (readPresetsNow() as? FocusPresets.Read.Loaded)?.view
            ?: return FocusPresets.UPDATE
        val preset = view.preset(id)
            ?: return "That preset is not there any more. Open it again."
        FocusPresets.blocker(view, preset, stale = false, linkUp = true)
            ?.let { return it }
        val route = FocusPresets.applyRoute(preset) ?: return FocusPresets.APPLY_UNPUBLISHED
        return when (val result = presetIo.apply(route, FocusPresets.applyBody(preset, context).toString())) {
            is ApiResult.Ok -> {
                val (code, body) = result.value
                if (code == 200) {
                    val running = awaitPresetRunning(preset)
                    presetIo.afterApply()
                    if (running) {
                        // The PC's own sentence wins when it sent one; otherwise
                        // this says only what the re-reads proved - its lane.
                        FocusPresets.applyWords(body) ?: FocusPresets.APPLIED
                    } else {
                        FocusPresets.COULD_NOT_CONFIRM
                    }
                } else {
                    // 202 is the PC's card; any other code is its refusal.
                    // Either way it is an answer, not a switch, so the queue
                    // and the card are re-read as they were before.
                    presetIo.afterApply()
                    FocusPresets.replyLine(code, body)
                }
            }
            is ApiResult.Failed -> when (result.error) {
                ApiError.BadToken -> com.jarvis.client.net.KeyRefusal.words()
                    ?: "Your PC did not accept this phone's key any more. Pair again."
                else -> "Not changed. " + describe(result.error)
            }
        }
    }

    /**
     * True when the PC's own answer, freshly read, says [preset] is the saved
     * pick AND its lane is the lane its chat is on now. [FocusPresets.chosenNotRunning]
     * is the authority - the same rule the row's mark uses, so the phone
     * confirms only what it can also draw - and the two extra clauses add
     * only that the answer still carries the row and names it.
     */
    private fun presetRunning(view: FocusPresets.View, preset: FocusPresets.Preset): Boolean =
        view.preset(preset.id) != null &&
            view.chosen == preset.id &&
            !FocusPresets.chosenNotRunning(view)

    /**
     * `GET /api/docker/containers` - the containers on Atlas's OWN list on the
     * PC, their state, and the PC's own sentences for the screen
     * (`backend/jarvis_docker.py`; docs/DOCKER-INTEGRATION-DESIGN.md). A read:
     * it starts nothing and changes nothing.
     */
    suspend fun dockerContainers(): ApiResult<JsonObject> = api.dockerContainers()

    /**
     * One start or stop of a container Atlas itself uses on the PC.
     *
     * A START or a STOP is held on a stale link (rule 4; the design note gives a
     * container no exception). A start raises ONE approval card on the PC -
     * nothing is started until a person approves it.
     *
     * @return the sentence to show under the row.
     */
    suspend fun dockerService(service: String, action: String): String {
        val body = com.jarvis.client.net.Docker.body(service, action)
            ?: return "That is not a start or a stop."
        actionBlocker()?.let { return it }
        return sendDocker(body)
    }

    /**
     * "Start web search by itself". ON raises ONE card and is held on a stale
     * link; OFF is immediate and never held.
     */
    suspend fun dockerAutoStart(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return sendDocker(com.jarvis.client.net.Docker.autoBody(on))
    }

    private suspend fun sendDocker(body: String): String =
        when (val r = writeNoticingCards { api.setDockerService(body) }) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused ->
                    "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done -> o.said
                    ?: com.jarvis.client.net.Docker.ASKING
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    o.said ?: com.jarvis.client.net.Docker.WAITING
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }

    /**
     * Re-reads `/api/work` every [PRESET_POLL_INTERVAL_MS] until the PC reports
     * [preset]'s lane active ([presetRunning]) or [PRESET_POLL_CAP_MS] passes.
     * A failed read is not a reason to post anything again: it counts as "not
     * yet", and the wait either ends in the PC's own answer or honestly says it
     * could not confirm. The caller re-reads nothing more on a match - the read
     * that saw it is the one already in [focusPresets].
     */
    private suspend fun awaitPresetRunning(preset: FocusPresets.Preset): Boolean {
        var waited = 0L
        while (true) {
            val view = (readPresetsNow() as? FocusPresets.Read.Loaded)?.view
            if (view != null && presetRunning(view, preset)) return true
            if (waited >= PRESET_POLL_CAP_MS) return false
            presetPollWait(PRESET_POLL_INTERVAL_MS)
            waited += PRESET_POLL_INTERVAL_MS
        }
    }

    // ------------------------------------------------------- web search ----
    // The owner's decisions of 2026-09-25 - see [com.jarvis.client.net.WebSearch]
    // and ui/screens/WebSearchPlate.kt. The phone chooses the provider, sets
    // the SearXNG address, turns "Ask before every web search" on or off (off
    // raises ONE approval card on the PC) and runs a test search. It never
    // takes an Exa, Tavily, Brave or DeepSeek key: those are typed on the PC only.

    /** `GET /api/search`. A read: never held. */
    suspend fun webSearch(): ApiResult<JsonObject> = api.webSearch()

    // ------------------------------------------------------- prompt coach ----
    // docs/PROMPT-COACH-DESIGN.md; docs/JARVIS-API.md section 119; see
    // [com.jarvis.client.net.PromptCoach], ui/screens/PromptCoachPlate.kt (the
    // switch) and ui/screens/PromptCoachBar.kt (the chat bar's button and the
    // advice panel it opens).
    //
    // ONE change, off by default: the master switch for the "Coach this"
    // button. Neither direction raises an approval card - the coach reads only
    // words the chat is about to send to the same local model, takes no action
    // and opens no way out of the PC.
    //
    // [coach] is the READ half: it reads the words in the box and returns
    // advice, sends nothing, and keeps nothing. It is deliberately NOT held on
    // a stale link the way the switch is ([actionBlocker], rule 4). Rule 4 is
    // about ACTING - "blocks acting when the event stream is stale" - and a
    // critique acts on nothing: it raises no card, touches no file, runs no
    // tool, and the owner cannot mistake it for something done, because the
    // only two things that can follow it are the two buttons that send, and
    // those go down the chat's own path. Held there, a stale stream would take
    // the button away for no reason the owner could see.

    /** `GET /api/prompt/coach`. A read: never held. */
    suspend fun promptCoach(): ApiResult<JsonObject> = api.promptCoach()

    // ---------------------------------------- search everywhere ----
    // 2026-12-13, backend jarvis_search_everywhere.py: which of the owner's own
    // places one "search everywhere for ..." looks in. The read is never held;
    // a change is held on a stale link like every change (rule 4), and raises
    // no card in either direction.

    /** `GET /api/search-everywhere`. A read: never held. */
    suspend fun searchEverywhere(): ApiResult<JsonObject> = api.searchEverywhere()

    /** "Search my stuff" ([com.jarvis.client.net.UnifiedSearch]). Shown only. */
    suspend fun findMyStuff(
        query: String,
        deep: Boolean,
        sinceDays: Int,
        hideLists: Boolean,
    ): com.jarvis.client.net.UnifiedSearch.Answer {
        val words = com.jarvis.client.net.UnifiedSearch
        val since = if (sinceDays > 0) System.currentTimeMillis() / 1000 - sinceDays * 86_400L else 0L
        return when (val r = api.findMyStuff(words.body(query, deep, since, hideLists))) {
            is ApiResult.Ok -> words.parse(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.UnifiedSearch.Answer(
                emptyList(),
                emptyList(),
                if (com.jarvis.client.net.SearchEverywhere.missing(r.error)) words.MISSING else describe(r.error),
            )
        }
    }

    suspend fun findSettings(): ApiResult<JsonObject> = api.findSettings()

    /** @return the sentence to show under the switch. */
    suspend fun setChatsByMeaning(on: Boolean): String {
        actionBlocker()?.let { return it }
        return when (val r = api.setChatsByMeaning(on)) {
            is ApiResult.Ok -> (r.value["said"] as? kotlinx.serialization.json.JsonPrimitive)?.content.orEmpty()
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * ONE place on or off. [writeNoticingCards] so the screen never says
     * "done" over a card that did turn up while the request was out.
     * @return the sentence to show under the switches.
     */
    suspend fun setSearchEverywhere(source: String, label: String, on: Boolean): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setSearchEverywhere(source, on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.SearchEverywhere.said(label, on, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.SearchEverywhere.missing(r.error)) {
                    com.jarvis.client.net.SearchEverywhere.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ---------------------------------------- reading new things ----
    // 2026-12-26, backend jarvis_reading_log.py: what Atlas reads in the
    // background. The read is never held; a change is held on a stale link like
    // every change (rule 4), and raises no card.

    /** `GET /api/reading`. A read: never held. */
    suspend fun reading(): ApiResult<JsonObject> = api.reading()

    /** `GET /api/chat-notes`. A read: never held. */
    suspend fun sourceNotes(path: String): ApiResult<JsonObject> = api.sourceNotes(path)

    /** ONE note changed. @return the sentence to show. */
    suspend fun changeSourceNote(path: String, body: String): String =
        readingWrite { api.changeSourceNote(path, body) }

    /** ONE change (a body from [com.jarvis.client.net.ReadingNew]). @return the sentence to show. */
    suspend fun changeReading(body: String): String = readingWrite { api.changeReading(body) }

    private suspend fun readingWrite(
        call: suspend () -> ApiResult<com.jarvis.client.net.DesktopWrite.Outcome>,
    ): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { call() }) {
            is ApiResult.Ok -> com.jarvis.client.net.ReadingNew.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.ReadingNew.missing(r.error)) {
                    com.jarvis.client.net.ReadingNew.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ---------------------------------------- routines you say once ----
    // 2026-12-13, backend jarvis_routines.py: the routines the owner saved by
    // chat or Atlas Live and the "Run routines by name" switch. The read is
    // never held; a change is held on a stale link like every change (rule 4),
    // and raises no card. Nothing here saves a routine.

    /** `GET /api/routines`. A read: never held. */
    suspend fun routines(): ApiResult<JsonObject> = api.routines()

    /** "Run routines by name" on or off. @return the sentence to show. */
    suspend fun setRoutinesEnabled(on: Boolean): String = routinesChange(
        if (on) "Routines are on." else "Routines are off. Your routines are kept.",
    ) { api.setRoutines(com.jarvis.client.net.Routines.enabledBody(on)) }

    /** ONE routine deleted. @return the sentence to show. */
    suspend fun deleteRoutine(name: String): String = routinesChange(
        "Deleted the \"$name\" routine.",
    ) { api.setRoutines(com.jarvis.client.net.Routines.deleteBody(name)) }

    /**
     * [writeNoticingCards] so the screen never says "done" over a card that
     * did turn up while the request was out.
     */
    private suspend fun routinesChange(
        fallback: String,
        send: suspend () -> ApiResult<com.jarvis.client.net.DesktopWrite.Outcome>,
    ): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { send() }) {
            is ApiResult.Ok -> com.jarvis.client.net.Routines.said(fallback, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.Routines.missing(r.error)) {
                    com.jarvis.client.net.Routines.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ------------------------------------------- how full is this chat ----
    // 2026-12-13, backend jarvis_chat_fullness.py: the switch for the line
    // under the chat. The read is never held; a change is held on a stale
    // link like every change (rule 4), and raises no card.

    /** `GET /api/chat-fullness`. A read: never held. */
    suspend fun chatFullness(): ApiResult<JsonObject> = api.chatFullness()

    // "How Atlas is doing" ([com.jarvis.client.net.VoiceStats]). The read is
    // never held; the delete is, like every change (rule 4).

    /** The page, or why there is none: (view, sentence). */
    suspend fun voiceStats(): Pair<com.jarvis.client.net.VoiceStats.View?, String?> =
        when (val r = api.voiceStats()) {
            is ApiResult.Ok -> com.jarvis.client.net.VoiceStats.parse(r.value)
                ?.let { it to null } ?: (null to com.jarvis.client.net.VoiceStats.MISSING)
            is ApiResult.Failed -> null to
                (com.jarvis.client.net.VoiceStats.PC_OFF + " " + describe(r.error))
        }

    /** The usage history switch, or null if the PC cannot be asked. */
    suspend fun usageRecording(): com.jarvis.client.net.VoiceStats.Recording? =
        (api.voiceStats() as? ApiResult.Ok)?.let { com.jarvis.client.net.VoiceStats.recording(it.value) }

    /** Turn the usage history on (one card) or off (at once). @return the sentence to show. */
    suspend fun setUsageRecording(on: Boolean): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setVoiceRecording(on) }) {
            is ApiResult.Ok ->
                if (on) com.jarvis.client.net.VoiceStats.WAITING else com.jarvis.client.net.VoiceStats.OFF
            is ApiResult.Failed -> "Nothing was changed. " + describe(r.error)
        }
    }

    /** Delete the timing history. @return the sentence to show. */
    suspend fun deleteVoiceStats(): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.deleteVoiceStats() }) {
            is ApiResult.Ok -> "The timing history is deleted."
            is ApiResult.Failed -> "Not deleted. " + describe(r.error)
        }
    }

    /** "Show how full the chat is" on or off. @return the sentence to show. */
    suspend fun setChatFullnessEnabled(on: Boolean): String {
        actionBlocker()?.let { return it }
        val fallback = if (on) "The chat fullness line is on." else "The chat fullness line is off."
        return when (val r = writeNoticingCards { api.setChatFullness(com.jarvis.client.net.ChatFullness.enabledBody(on)) }) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatFullness.said(fallback, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.ChatFullness.missing(r.error)) {
                    com.jarvis.client.net.ChatFullness.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ---------------------------------------- the setup questionnaire ----
    // JARVIS-API.md section 147. BOTH calls here are READS on the PC: the
    // reading, and the plan - which writes nothing and raises no card - so
    // neither is held on a stale link (rule 4 holds ACTING). The phone never
    // applies anything and never records where the card is: the apply works
    // through the PC's existing setters one at a time, several of those changes
    // are PC-only, and `POST /api/setup/progress` is the card's own state
    // (docs/ARCHITECTURE.md section 8).

    /** `GET /api/setup` - the questions, the values, the progress and last outcomes. */
    suspend fun setupQuestionnaire(): ApiResult<JsonObject> = api.setupQuestionnaire()

    /**
     * `POST /api/setup/plan` - the PC's own READ-ONLY plan. `body` is
     * `SetupQuestionnaire.planBody(...)`, and it carries no `confirm` field at
     * all: nothing here can change a setting.
     */
    suspend fun setupPlan(body: String): ApiResult<JsonObject> = api.setupPlan(body)

    /** `GET /api/welcome` - the welcome setup (JARVIS-API section 275). A read. */
    suspend fun welcome(): ApiResult<JsonObject> = api.welcome()

    /**
     * One welcome-setup step. Held on a stale link like every change sent to
     * the PC ([actionBlocker], rule 4); the reads (check, diagnose) are not.
     * Every download, test and lookup asks on the PC's own approval card.
     */
    suspend fun welcomeStep(path: String, body: String): ApiResult<JsonObject> {
        val reads = setOf(com.jarvis.client.net.WelcomeSetup.CHECK_PATH,
            com.jarvis.client.net.WelcomeSetup.DIAGNOSE_PATH)
        if (path !in reads) {
            actionBlocker()?.let { return ApiResult.Failed(ApiError.Unreachable(it)) }
        }
        return api.welcomePost(path, body)
    }

    /**
     * The prompt coach switch. Held on a stale link like every change sent to
     * the PC ([actionBlocker], rule 4): "at once" means no approval card, not
     * "works while the link is down". Neither direction asks, so nothing here
     * waits for a card - [writeNoticingCards] is still used, so this screen can
     * never say "done" over a card that did turn up while the request was out.
     * @return the sentence to show under the switch.
     */
    suspend fun setPromptCoach(on: Boolean): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setPromptCoach(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.PromptCoach.said(on, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.PromptCoach.missing(r.error)) {
                    com.jarvis.client.net.PromptCoach.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * ONE of the four settings beside the switch (the owner's answers,
     * 2026-10-09): when it speaks up, how blunt it is, what it coaches on,
     * per-platform behaviour. The same route, the same rules and the same link
     * gate as [setPromptCoach] - at once, no card either way.
     *
     * The line it returns is built by the PC's own answer ([PromptCoach.View],
     * which the screen re-reads straight after) rather than from words kept on
     * this side; `view` is the state as last read, so the row's own name is the
     * PC's.
     */
    suspend fun setPromptCoachChoice(
        key: String,
        value: String,
        view: com.jarvis.client.net.PromptCoach.View? = null,
    ): String {
        actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setPromptCoachChoice(key, value) }) {
            is ApiResult.Ok -> com.jarvis.client.net.PromptCoach.saidChoice(key, r.value, view)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.PromptCoach.missing(r.error)) {
                    com.jarvis.client.net.PromptCoach.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * "Coach this": the words in the box, with the last few turns, read for
     * advice. A read - never held on a stale link (see the block above).
     *
     * The PC's own refusal is the PC's own sentence ([PromptCoach.Read.Refused]):
     * "That is too short to coach - write a little more and try again.", "The
     * prompt coach is switched off." (the PC's `OFF_LINE`), "Atlas could not
     * find the model on this PC, so there is nothing to coach with.", or the
     * sentence that says the model stayed silent. None of them is re-worded
     * here, and none of them is a generic failure.
     */
    suspend fun coach(
        text: String,
        history: List<com.jarvis.client.net.PromptCoach.Turn>,
    ): com.jarvis.client.net.PromptCoach.Read =
        when (val r = api.coach(text, history)) {
            is ApiResult.Ok -> com.jarvis.client.net.PromptCoach.classify(r.value.code, r.value.body)
            is ApiResult.Failed -> if (com.jarvis.client.net.PromptCoach.missing(r.error)) {
                com.jarvis.client.net.PromptCoach.Read.Missing
            } else {
                com.jarvis.client.net.PromptCoach.Read.Failed(describe(r.error))
            }
        }

    // ------------------------------------------------ what Atlas can reach ----
    // The Muse audit, 2026-09-25 - see [com.jarvis.client.net.Reach] and
    // ui/screens/ReachPlate.kt. Every way Atlas can reach something outside
    // itself, written by the PC from its settings, never by the model.

    /** `GET /api/reach`. A read: never held. */
    suspend fun reach(): ApiResult<JsonObject> = api.reach()

    // ------------------------------------------------------------- backups -----
    // The owner's decision of 2026-09-27 for the feature, and his question of
    // 2026-10-10 - "a Back up now button on the phone" - answered for real on
    // 2026-10-13. See [com.jarvis.client.net.Backup] and
    // ui/screens/BackupPlate.kt. The ARCHIVE lives on the PC and only on the
    // PC: the phone reads the folder's state, asks the PC to make a backup,
    // and shows the one-time code the PC minted - or, once one recovery code is
    // set up there (2026-12-29), just the result. The PC writes the file. What
    // is still the PC's alone: choosing the folder, restoring, and deleting
    // older copies (docs/ARCHITECTURE.md section 8).

    /**
     * Bumped once a backup has really landed on the PC, so ui/screens/
     * BackupPlate.kt re-reads the folder without the owner pressing Refresh.
     * The same shape `_projectsTick` uses.
     */
    private val _backupTick = MutableStateFlow(0)

    /** Goes up by one after a backup from this phone, so the plate reads itself again. */
    val backupTick: StateFlow<Int> = _backupTick.asStateFlow()

    /**
     * `GET /api/backup/status` - the folder's last segment, how many are kept,
     * when the last backup was made and whether the newest file is complete.
     * A read: never held (rule 4 is about actions, and this is not one).
     */
    suspend fun backupStatus(): ApiResult<JsonObject> = api.backupStatus()

    /** "Free up space": the PC's dry run. A read: never held. */
    suspend fun storagePlan(): ApiResult<JsonObject> = api.storagePlan()

    /** Ask the PC to clear the ticked things: one card. Held on a stale link. */
    suspend fun storageClear(ticked: Set<String>): String {
        actionBlocker()?.let { return it }
        return when (val r = api.storageClear(com.jarvis.client.net.FreeSpace.applyBody(ticked))) {
            is ApiResult.Ok -> com.jarvis.client.net.FreeSpace.answerWords(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.FreeSpace.FAILED
        }
    }

    /** This phone's own temporary files. Nothing is sent anywhere. */
    suspend fun phoneTempBytes(): Long = withContext(Dispatchers.IO) {
        appContext?.cacheDir?.let { com.jarvis.client.net.FreeSpace.phoneBytes(it) } ?: 0L
    }

    suspend fun clearPhoneTemp(): String = withContext(Dispatchers.IO) {
        appContext?.cacheDir?.let { com.jarvis.client.net.FreeSpace.clearPhone(it) }
            ?: com.jarvis.client.net.FreeSpace.FAILED
    }

    /**
     * `GET /api/backup`. A read: never held. Kept for the one line the phone
     * has always supported from it, so an older PC still says something true.
     */
    suspend fun backup(): ApiResult<JsonObject> = api.backup()

    /**
     * `POST /api/backup/prepare` - ask the PC to make a backup.
     *
     * HELD ON A STALE LINK since 2026-12-29. It used to be let through because
     * it wrote nothing, but once one recovery code is set up on the PC this one
     * call WRITES the backup. The phone cannot know from an old read whether a
     * code has been set up since, so it is always held; the older two-step run
     * loses nothing, because its finish press ([commitBackup]) was held already.
     *
     * @return the PC's [com.jarvis.client.net.Backup.Asked] - the backup that
     *   was made, the code to show, or the PC's own sentence for why it would
     *   not start one.
     */
    suspend fun prepareBackup(): com.jarvis.client.net.Backup.Asked {
        actionBlocker()?.let { return com.jarvis.client.net.Backup.Asked.Refused(it) }
        return when (val r = api.backupPrepare()) {
            is ApiResult.Ok -> com.jarvis.client.net.Backup.asked(r.value).also {
                if (it is com.jarvis.client.net.Backup.Asked.Done) _backupTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> com.jarvis.client.net.Backup.Asked.Refused(
                when {
                    com.jarvis.client.net.Backup.missing(r.error) ->
                        com.jarvis.client.net.Backup.MISSING
                    com.jarvis.client.net.Backup.unclear(r.error) ->
                        com.jarvis.client.net.Backup.NO_ANSWER
                    com.jarvis.client.net.Backup.describeRefusal(r.error).isNotBlank() ->
                        com.jarvis.client.net.Backup.describeRefusal(r.error)
                    else -> describe(r.error)
                },
            )
        }
    }

    /**
     * `POST /api/backup/commit {"id","code"}` - the owner says the code is
     * kept, and the PC writes the file. HELD ON A STALE LINK: this is the call
     * that writes into a folder on the PC, and rule 4 holds every action of
     * that shape.
     *
     * Since the owner's 2026-10-24 one-tap decision this is what the phone's
     * own finish button does, and the result is [Backup.Committed] rather than
     * a string so the screen can tell a file that LANDED from a press that
     * wrote nothing - and draw "your PC wrote the backup" only for the first.
     *
     * @return [com.jarvis.client.net.Backup.Committed.Landed] with the sentence
     *   to draw, or [com.jarvis.client.net.Backup.Committed.Refused] with the
     *   PC's own words (this app's fallback only when the PC sent none). Never
     *   an empty sentence on a failure.
     */
    suspend fun commitBackup(id: String, code: String):
        com.jarvis.client.net.Backup.Committed {
        actionBlocker()?.let { return com.jarvis.client.net.Backup.Committed.Refused(it) }
        return when (val r = api.backupCommit(id, code)) {
            is ApiResult.Ok -> {
                val w = com.jarvis.client.net.Backup.written(r.value)
                val said = com.jarvis.client.net.Backup.refusalWords(r.value)
                when {
                    w != null -> {
                        _backupTick.update { n -> n + 1 }
                        val size = w.size?.let { " (${humanSize(it)})" }.orEmpty()
                        val where = w.folder?.let { " in $it" }.orEmpty()
                        com.jarvis.client.net.Backup.Committed.Landed(
                            "Your PC wrote ${w.name}$size$where.")
                    }
                    // `ok: false` with a sentence - the PC's own words.
                    said != null -> com.jarvis.client.net.Backup.Committed.Refused(said)
                    else -> com.jarvis.client.net.Backup.Committed.Refused(
                        com.jarvis.client.net.Backup.RUN_GONE)
                }
            }
            is ApiResult.Failed ->
                com.jarvis.client.net.Backup.Committed.Refused(
                    com.jarvis.client.net.Backup.describeRefusal(r.error).ifBlank {
                        describe(r.error)
                    })
        }
    }

    /**
     * A byte count in words, for the one line under the code.
     */
    private fun humanSize(bytes: Long): String = when {
        bytes >= 1024L * 1024 * 1024 -> "%.1f GB".format(bytes / 1024.0 / 1024.0 / 1024.0)
        bytes >= 1024L * 1024 -> "%.1f MB".format(bytes / 1024.0 / 1024.0)
        bytes >= 1024L -> "%.0f KB".format(bytes / 1024.0)
        else -> "$bytes bytes"
    }

    // ------------------------------------------------------ what asks first ----
    // The owner's decisions of 2026-09-26 - see [com.jarvis.client.net.AsksFirst]
    // and ui/screens/AsksFirstPlate.kt. Stricter from the phone; looser on
    // the PC only.

    /** `GET /api/asks_first`. A read: never held. */
    suspend fun asksFirst(): ApiResult<JsonObject> = api.asksFirst()

    /**
     * "Ask me first" ON for ONE action - the desktop's `set_asks_first` with
     * `ask: true`. Never held on a stale link: it only makes Atlas ask more.
     * @return the sentence to show.
     */
    suspend fun makeAskFirst(action: String): String {
        val r = api.makeAskFirst(action)
        return when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * "Allow, ask or block" (2026-12-19, [com.jarvis.client.net.ActionRules]):
     * one press - "allow", "ask" or "block" - for ONE action. The screen holds
     * the presses that show a card while the link is stale; "block" and a plain
     * "ask" only make Atlas do less, so they are never held.
     * @return the sentence to show.
     */
    suspend fun setActionRule(action: String, choice: String): String {
        val r = api.setActionRule(action, choice)
        return when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.ActionRules.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * FULL GITHUB MODE OFF (2026-11-25): one tap, from either app, no card - it
     * only takes something away, so it is never held on a stale link. The phone
     * never sends ON: turning it on is ONE card plus Windows Hello on the PC,
     * which refuses it from a phone.
     * @return the sentence to show.
     */
    suspend fun turnOffGithubMode(): String {
        val r = api.turnOffGithubMode()
        return when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * One GitHub shortcut row (2026-12-26): off from here, or the plain-words
     * switch either way. @return the sentence to show.
     */
    suspend fun setGithubPref(row: com.jarvis.client.net.AsksFirst.GithubPref): String {
        val body = com.jarvis.client.net.AsksFirst.githubPrefBody(row)
            ?: return com.jarvis.client.net.AsksFirst.GITHUB_PREF_PC_ONLY
        return when (val r = api.githubPrefWrite(body)) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /** Offline mode on (at once) or off (one approval card). @return the sentence to show. */
    suspend fun setOfflineMode(on: Boolean): String {
        if (!on && _stale.value) return "Not sent: the phone has not heard from your PC lately."
        return when (val r = api.setOffline(on)) {
            is ApiResult.Ok -> {
                if (on && r.value is com.jarvis.client.net.DesktopWrite.Outcome.Done) {
                    settings.pcOfflineSeen = true
                }
                com.jarvis.client.net.AsksFirst.said(r.value)
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * Is the PC in offline mode? Asked now, and remembered for when the PC
     * cannot be reached, so the phone's own update check stays quiet too.
     */
    suspend fun pcOfflineMode(): Boolean {
        val r = api.asksFirst()
        if (r is ApiResult.Ok) {
            val on = ((r.value["offline"] as? JsonObject)?.get("on") as? kotlinx.serialization.json.JsonPrimitive)
                ?.content == "true"
            settings.pcOfflineSeen = on
        }
        return settings.pcOfflineSeen
    }

    /**
     * Lockdown ON (2026-09-28) - the desktop's `set_asks_first` with the
     * action "lockdown" and `ask: true`. Never held on a stale link: it only
     * makes Atlas ask more. The phone never turns it off.
     * @return the sentence to show.
     */
    suspend fun turnOnLockdown(): String {
        val r = api.lockdownOn()
        return when (r) {
            is ApiResult.Ok -> {
                if (r.value is com.jarvis.client.net.DesktopWrite.Outcome.Done) {
                    _lockdown.value = true
                    noteLockdownForCloud(true)
                }
                com.jarvis.client.net.AsksFirst.said(r.value)
            }
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * "Notes Atlas keeps about your apps" (2026-12-13): a stricter choice
     * ("offer" or "off"), or Forget on one note. Both at once, never held on
     * a stale link - neither lets Atlas keep more. "auto" goes through
     * [appNotesChoose].
     * @return the sentence to show.
     */
    suspend fun appNotesStricter(mode: String): String {
        if (mode == "auto") return "Not changed. That is not something this phone sends."
        return appNotesSend(com.jarvis.client.net.AsksFirst.appNotesModeBody(mode))
    }

    /**
     * One app-notes choice from the phone's buttons (2026-12-20). "auto" asks
     * the PC for ONE always-checked card, approved here with the phone's own
     * fingerprint or PIN, and is held on a stale link like every loosening
     * (rule 4); the stricter two go straight through [appNotesStricter].
     * @return the sentence to show.
     */
    suspend fun appNotesChoose(mode: String): String {
        if (mode != "auto") return appNotesStricter(mode)
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.AsksFirst.appNotesModeBody(mode)
            ?: return "Not changed. That is not something this phone sends."
        return when (val r = writeNoticingCards { api.appNotesWrite(body) }) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    suspend fun forgetAppNote(id: String): String =
        appNotesSend(com.jarvis.client.net.AsksFirst.appNotesForgetBody(id))

    private suspend fun appNotesSend(body: String?): String {
        if (body == null) return "Not changed. That is not something this phone sends."
        return when (val r = api.appNotesWrite(body)) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * "Reading a website you named" back to "Always ask" (2026-12-12) - the
     * desktop's `set_browser_trust` with mode "ask". Never held on a stale
     * link: it only makes Atlas ask more.
     * @return the sentence to show.
     */
    suspend fun browserAlwaysAsk(): String = when (val r = api.browserAlwaysAsk()) {
        is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
        is ApiResult.Failed ->
            if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                com.jarvis.client.net.AsksFirst.MISSING
            } else {
                "Not changed. " + describe(r.error)
            }
    }

    /**
     * One "Reading a website you named" choice from the phone's buttons
     * (2026-12-20). "ask" is [browserAlwaysAsk]. "app" and "file" ask the PC
     * for ONE always-checked card, approved here with the phone's own
     * fingerprint or PIN, and are held on a stale link like every loosening.
     * @return the sentence to show.
     */
    suspend fun browserChoose(mode: String): String {
        if (mode == "ask") return browserAlwaysAsk()
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.AsksFirst.browserModeBody(mode)
            ?: return "Not changed. That is not something this phone sends."
        return when (val r = writeNoticingCards { api.browserMode(body) }) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * "Playing on your PC" (2026-09-28): `GET /api/media`, the PC's own
     * sentence ("Paused: ..."), or null when it could not be read. A read:
     * never held. What is playing is only shown - never saved or sent on.
     */
    /** File history, one read (net/FileHistory.kt); [query] from [FileHistory] only. */
    suspend fun fileHistoryRead(path: String, query: String): com.jarvis.client.net.FileHistory.Reply =
        api.fileHistoryRead(path, query)

    /**
     * "Put this version back" (net/FileHistory.kt). Held on a stale link like
     * every change (rule 4): the blocker's sentence comes back as a reply with
     * no status, so nothing was sent. Otherwise the PC raises the approval card
     * and this waits for the answer.
     */
    suspend fun fileHistoryRestore(json: String): Pair<String?, com.jarvis.client.net.FileHistory.Reply?> {
        actionBlocker()?.let { return it to null }
        return null to api.fileHistoryRestore(json)
    }

    /** "Searchable recordings and videos", read-only (net/MediaIndex.kt). */
    suspend fun mediaIndex(): ApiResult<JsonObject> = api.mediaIndex()


    suspend fun pcMedia(): String? = when (val r = api.pcMedia()) {
        is ApiResult.Ok -> com.jarvis.client.net.PcMedia.said(r.value)
        is ApiResult.Failed ->
            if (com.jarvis.client.net.PcMedia.missing(r.error)) com.jarvis.client.net.PcMedia.MISSING
            else null
    }

    /**
     * ONE media button: play, pause, next or previous on the PC. No card (the
     * owner's decision of 2026-09-27), but held on a stale link (rule 4), like
     * every change. @return the PC's own sentence, or why not.
     */
    suspend fun pcMediaControl(action: String): String {
        actionBlocker()?.let { return it }
        return when (val r = api.pcMediaControl(action)) {
            is ApiResult.Ok -> com.jarvis.client.net.PcMedia.said(r.value) ?: "Done."
            is ApiResult.Failed ->
                if (com.jarvis.client.net.PcMedia.missing(r.error)) com.jarvis.client.net.PcMedia.MISSING
                else noticeFor(r.error)
        }
    }

    /**
     * The 10-minute timer tile (Quick Settings tiles, docs/JARVIS-API.md
     * section 81.2): ONE plain timer, `POST /api/schedule/add {"kind":
     * "timer", "seconds": 600}` - no card (a plain timer needs none), held on
     * a stale link (rule 4) like every change. @return whether it was set,
     * and the sentence to show.
     */
    suspend fun addTileTimer(): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.data.QuickTiles.timerBody()
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> {
                val (ok, words) = com.jarvis.client.net.Schedule.said(r.value)
                if (ok) {
                    _scheduleTick.update { n -> n + 1 }
                    true to com.jarvis.client.data.QuickTiles.TIMER_SET
                } else {
                    false to words
                }
            }
            is ApiResult.Failed -> false to ("Not set. " + describe(r.error))
        }
    }

    /**
     * Runs [block] on the runtime's own long-lived scope rather than a
     * caller's. For a Quick Settings tile: Android may unbind the tile (and
     * cancel its own scope) the moment the panel closes, which would cut a
     * request off half way.
     */
    fun launchDetached(block: suspend () -> Unit): Job = scope.launch { block() }

    /**
     * "Lights, plugs and fans without a card" - the desktop's
     * `set_lights_without_card`. ON is held on a stale link (rule 4) and
     * raises ONE approval card on the PC; OFF is never held.
     * @return the sentence to show.
     */
    suspend fun setLightsWithoutCard(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        val r = writeNoticingCards { api.setLightsWithoutCard(on) }
        return when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.AsksFirst.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.AsksFirst.missing(r.error)) {
                    com.jarvis.client.net.AsksFirst.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * `GET /api/email/sending` - Mind's "Sending email" line
     * ([com.jarvis.client.net.EmailSending], ui/screens/EmailSendingPlate.kt).
     * A read: never held. There is nothing to change from the phone: the
     * account is set on the PC, and each email is its own approval card.
     */
    suspend fun emailSending(): ApiResult<JsonObject> = api.emailSending()

    /** "Folders Atlas may look in" - `GET /api/folders` ([com.jarvis.client.net.Folders]). */
    suspend fun folders(): ApiResult<JsonObject> = api.folders()

    /**
     * Take ONE folder off "Folders Atlas may look in". At once, never held
     * on a stale link: it only lets Atlas see less (the desktop's
     * `remove_folder`). @return the sentence to show.
     */
    suspend fun removeFolder(path: String): String =
        when (val r = api.removeFolder(path)) {
            is ApiResult.Ok -> com.jarvis.client.net.Folders.said(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.Folders.missing(r.error)) {
                    com.jarvis.client.net.Folders.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }

    // --------------------------------- phone upload and Notion (2026-11-05) ---
    // The owner's ask: send a document, or a Notion export .zip, from this
    // phone and have the PC process it exactly as if it had been dropped into
    // a folder there. The wire and every refusal live in [Upload] and
    // [NotionImport]; this block is the orchestration: read the chosen file
    // twice (once to measure it, once to send it), post the chunks, and keep
    // the screen's progress and outcome here as StateFlows so navigating away
    // does not abandon a transfer.
    //
    // Rule 4: a transfer is a WRITE, so it is held on a stale link
    // ([actionBlocker]) - the screen also disables the button, and this is the
    // half that cannot be forgotten by a later screen.

    /** One file being sent from the phone, for the progress chip. */
    data class UploadNow(
        /** The name shown to the owner - never a path. */
        val name: String,
        /** Chunks actually posted so far. */
        val sent: Int,
        /** Chunks this file makes. Zero while it is still being measured. */
        val total: Int,
        /** True while the PC's approval card is holding the transfer. */
        val waiting: Boolean,
        /** Bytes read by the one measuring pass so far - keeps a big file's chip moving. */
        val read: Long = 0L,
        /** 1-based place in a batch of [count] picks, or 0 for a single file. */
        val index: Int = 0,
        /** How many files the owner picked at once, or 0 for a single file. */
        val count: Int = 0,
        /** True while a dropped send waits to carry on. */
        val reconnecting: Boolean = false,
    )

    private val _uploadNow = MutableStateFlow<UploadNow?>(null)

    /** The transfer in flight, or null when nothing is being sent. */
    val uploadNow: StateFlow<UploadNow?> = _uploadNow.asStateFlow()

    private val _uploadSaid = MutableStateFlow<String?>(null)

    /** The one plain sentence after a document send, or null before one. */
    val uploadSaid: StateFlow<String?> = _uploadSaid.asStateFlow()

    /** The Notion door's own state: vaults to choose from, a plan to confirm, or a sentence. */
    sealed interface NotionNow {
        data class Vaults(
            val vaults: List<NotionImport.Vault>,
            val said: String,
        ) : NotionNow

        /** The dry run's plan, and the upload id and vault id the import will name. */
        data class Plan(
            val upload: String,
            val vault: String,
            val plan: NotionImport.Plan,
        ) : NotionNow

        data class Said(val text: String) : NotionNow
    }

    private val _notionNow = MutableStateFlow<NotionNow?>(null)
    val notionNow: StateFlow<NotionNow?> = _notionNow.asStateFlow()

    private val _notionBusy = MutableStateFlow(false)
    val notionBusy: StateFlow<Boolean> = _notionBusy.asStateFlow()

    /** The first wait between retries while the PC's card is up, and its ceiling. */
    private const val UPLOAD_CARD_PAUSE_MS = 2_000L
    private const val UPLOAD_CARD_PAUSE_MAX_MS = 30_000L

    /**
     * How long the phone pauses before re-posting a chunk the PC answered 409
     * for: 2, 4, 8, 16, then 30 seconds. It never posts the next chunk, and it
     * never stops asking - the PC's own card lives 900 s, and each retry is
     * one 1 MiB slice, so a fast retry loop would cost a quarter of a gigabyte
     * over that window for nothing.
     */
    private fun uploadPause(): suspend () -> Unit {
        var next = UPLOAD_CARD_PAUSE_MS
        return {
            delay(next)
            next = minOf(next * 2, UPLOAD_CARD_PAUSE_MAX_MS)
        }
    }

    /** A transfer this app stopped on purpose, with the sentence to show. */
    private class UploadStopped(val why: String) : Exception(why)

    /**
     * One answered upload call, as [Upload] reads it. A transport failure or a
     * refused pairing token is not an answer: it ends the transfer with the
     * app's own plain sentence ([noticeFor]) instead of being read as a file
     * refusal.
     */
    private fun uploadReply(result: ApiResult<Pair<Int, JsonObject?>>): Upload.Reply =
        when (result) {
            is ApiResult.Ok -> Upload.Reply(result.value.first, result.value.second)
            is ApiResult.Failed ->
                if (result.error == ApiError.NotFound) {
                    // The same honest state a `probe` gives: this PC has no route.
                    Upload.Reply(404, null)
                } else if (result.error is ApiError.Unreachable) {
                    // The PC could not be reached: the one failure a send may
                    // carry on from ([Upload.send]).
                    throw Upload.Dropped(noticeFor(result.error))
                } else {
                    throw UploadStopped(noticeFor(result.error))
                }
        }

    /** The type the PC is told: OUR type for a known extension, the provider's, else octet-stream. */
    private fun wireMime(name: String?, provider: String?, purpose: Upload.Purpose): String =
        if (purpose == Upload.Purpose.NOTION) {
            "application/zip"
        } else {
            // Any extension is accepted on this door (2026-11-13), so
            // `transferKindFor` always answers a kind: a known document or photo
            // keeps its own type, and an unfamiliar file takes the provider's
            // usable type or `application/octet-stream`. The PC decides what a
            // file is from its NAME, never from this field.
            AttachFile.transferKindFor(name, provider).mime
        }

    /**
     * One pass over the chosen file: its real size and SHA-256, or the refusal
     * said through [onRefused]. The stream is opened, read and closed here;
     * only the numbers are kept. [onRead] hears how far the one read has got,
     * so a 2 GiB file shows movement instead of one unchanging sentence.
     */
    private suspend fun measured(
        name: String,
        mime: String?,
        purpose: Upload.Purpose,
        open: () -> InputStream?,
        onRead: (Long) -> Unit = {},
        onRefused: (String) -> Unit,
    ): Upload.Meta? {
        val read = withContext(Dispatchers.IO) {
            try {
                open()?.use { Upload.measure(it, Upload.cap(purpose), onRead) }
                    ?: Upload.Measured.Unreadable
            } catch (e: Exception) {
                Upload.Measured.Unreadable
            }
        }
        when (read) {
            is Upload.Measured.Ok -> return Upload.Meta(
                name = name,
                mime = wireMime(name, mime, purpose),
                size = read.size,
                sha256 = read.sha256,
                purpose = purpose,
            )
            Upload.Measured.Empty -> onRefused(Upload.EMPTY)
            Upload.Measured.Unreadable -> onRefused(Upload.UNREADABLE)
            is Upload.Measured.TooBig -> onRefused(Upload.overCap(purpose))
        }
        return null
    }

    /**
     * Send ONE file (any type, since 2026-11-13) into [into] - a folder from the
     * PC's own list, exactly as `GET /api/folders` returned it. The PC puts it
     * in `From my phone` inside that folder and raises its ONE card; nothing
     * lands before the owner says yes. The outcome is [uploadSaid] when it is
     * over.
     */
    fun startSendDocument(into: String, name: String, mime: String?, open: () -> InputStream?) {
        startSendDocuments(into, listOf(Upload.Queued(name, mime, open)))
    }

    /**
     * Send SEVERAL picked files into [into], one after another (2026-11-23, the
     * owner's "I should be able to send as many files of different kinds as I
     * want to my PC"). Each file is a whole transfer of its own - its own
     * `begin`, its own card on the PC - so nothing about the single-file
     * promise changes; [Upload.sendMany] only decides the order and when to
     * stop. [skipped] counts picks the picker returned but this app refused
     * before a byte was read (the size cap), whose first reason is [firstSkip].
     */
    fun startSendDocuments(
        into: String,
        files: List<Upload.Queued>,
        skipped: Int = 0,
        firstSkip: String? = null,
    ) {
        if (_uploadNow.value != null) {
            _uploadSaid.value = "Another upload is still going - let it finish first."
            return
        }
        if (files.isEmpty()) {
            _uploadSaid.value = if (skipped > 0) {
                Upload.batchSaid(Upload.Batch(emptyList(), 0, null, 0), skipped, firstSkip)
            } else {
                Upload.EMPTY
            }
            return
        }
        actionBlocker()?.let {
            _uploadSaid.value = it
            return
        }
        _uploadSaid.value = null
        _uploadNow.value = UploadNow(files[0].name, 0, 0, false, index = 1, count = files.size)
        scope.launch {
            try {
                val batch = Upload.sendMany(
                    files = files,
                    onEach = { i, f ->
                        _uploadNow.value = UploadNow(
                            f.name, 0, 0, false, index = i + 1, count = files.size,
                        )
                    },
                    upload = { f -> uploadOne(into, f, files.size) },
                )
                _uploadSaid.value = Upload.batchSaid(batch, skipped, firstSkip)
            } finally {
                _uploadNow.value = null
            }
        }
    }

    /**
     * One file of a batch: measure it once, ask the PC, send the chunks, finish.
     * Every sentence a single send used to write straight to [uploadSaid] comes
     * back as the [Upload.Outcome] instead, so [Upload.sendMany] can count it
     * and decide whether the next file may go.
     */
    private suspend fun uploadOne(
        into: String,
        file: Upload.Queued,
        count: Int,
    ): Upload.Outcome {
        val place = _uploadNow.value
        var refused: String? = null
        val meta = measured(
            file.name, file.mime, Upload.Purpose.DOCUMENT, file.open,
            onRead = { bytes ->
                // The chip keeps moving while a 2 GiB file is measured.
                _uploadNow.value = UploadNow(
                    file.name, 0, 0, false, bytes,
                    index = _uploadNow.value?.index ?: 1, count = count,
                )
            },
        ) { why -> refused = why } ?: return Upload.Outcome.Refused(refused ?: Upload.UNREADABLE)
        return try {
            Upload.send(
                meta = meta,
                into = into,
                open = file.open,
                begin = { body -> uploadReply(api.uploadBegin(body)) },
                chunk = { body -> uploadReply(api.uploadChunk(body)) },
                finish = { body -> uploadReply(api.uploadFinish(body)) },
                onProgress = { sent, total ->
                    _uploadNow.value = UploadNow(
                        file.name, sent, total, false,
                        index = _uploadNow.value?.index ?: place?.index ?: 1, count = count,
                    )
                },
                onWaiting = {
                    _uploadNow.value = UploadNow(
                        file.name, 0, 0, true,
                        index = _uploadNow.value?.index ?: place?.index ?: 1, count = count,
                    )
                },
                pause = uploadPause(),
                onDropped = {
                    _uploadNow.value = _uploadNow.value?.copy(reconnecting = true)
                },
                retryPause = { attempt -> delay(Upload.dropPauseMs(attempt)) },
            )
        } catch (e: UploadStopped) {
            Upload.Outcome.Refused(e.why)
        } catch (e: Upload.Dropped) {
            Upload.Outcome.Refused(e.said)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Upload.Outcome.Refused(Upload.STOPPED)
        }
    }

    /** Forget the last document outcome (the screen's Refresh / a new pick). */
    fun clearUploadSaid() {
        _uploadSaid.value = null
    }

    /** `GET /api/notion/vaults`: the vaults the PC already has, by name. A read. */
    fun loadNotionVaults() {
        if (_notionBusy.value) return
        _notionBusy.value = true
        _notionNow.value = null
        scope.launch {
            try {
                when (val r = api.notionVaults()) {
                    is ApiResult.Ok -> {
                        val v = NotionImport.parseVaults(r.value)
                        _notionNow.value = when {
                            v == null -> NotionNow.Said(NotionImport.NOT_HERE)
                            !v.ready || v.vaults.isEmpty() ->
                                NotionNow.Said(v.said.ifBlank { NotionImport.NO_VAULT })
                            else -> NotionNow.Vaults(v.vaults, v.said)
                        }
                    }
                    is ApiResult.Failed ->
                        _notionNow.value = NotionNow.Said(
                            if (Upload.missing(r.error)) NotionImport.NOT_HERE else noticeFor(r.error),
                        )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _notionNow.value = NotionNow.Said(NotionImport.NOT_HERE)
            } finally {
                _notionBusy.value = false
            }
        }
    }

    /**
     * Send the chosen `.zip` into [vault] on the PC, then ask the PC for its
     * dry-run plan ([previewNotion]). Nothing is written into the vault by
     * this step: the zip is staged on the PC, and the import is a second call.
     */
    fun startNotionUpload(
        vault: String,
        name: String,
        mime: String?,
        open: () -> InputStream?,
    ) {
        if (_uploadNow.value != null || _notionBusy.value) {
            _notionNow.value = NotionNow.Said("Another upload is still going - let it finish first.")
            return
        }
        actionBlocker()?.let {
            _notionNow.value = NotionNow.Said(it)
            return
        }
        _notionBusy.value = true
        _notionNow.value = null
        _uploadNow.value = UploadNow(name, 0, 0, false)
        scope.launch {
            try {
                val meta = measured(
                    name, mime, Upload.Purpose.NOTION, open,
                    onRead = { bytes -> _uploadNow.value = UploadNow(name, 0, 0, false, bytes) },
                ) { why ->
                    _notionNow.value = NotionNow.Said(why)
                } ?: return@launch
                val outcome = Upload.send(
                    meta = meta,
                    into = null,
                    open = open,
                    begin = { body -> uploadReply(api.uploadBegin(body)) },
                    chunk = { body -> uploadReply(api.uploadChunk(body)) },
                    finish = { body -> uploadReply(api.uploadFinish(body)) },
                    onProgress = { sent, total ->
                        _uploadNow.value = UploadNow(name, sent, total, false)
                    },
                    onWaiting = { _uploadNow.value = UploadNow(name, 0, 0, true) },
                    pause = uploadPause(),
                )
                when (outcome) {
                    is Upload.Outcome.Uploaded -> previewNotion(vault, outcome.id)
                    is Upload.Outcome.NotHere -> _notionNow.value = NotionNow.Said(Upload.NOT_HERE_NOTION)
                    is Upload.Outcome.Waiting -> _notionNow.value = NotionNow.Said(Upload.SENT_WAITING)
                    is Upload.Outcome.Refused -> _notionNow.value = NotionNow.Said(outcome.why)
                    is Upload.Outcome.Saved ->
                        _notionNow.value = NotionNow.Said(outcome.said.ifBlank { "Your export is on your PC." })
                }
            } catch (e: UploadStopped) {
                _notionNow.value = NotionNow.Said(e.why)
            } catch (e: Upload.Dropped) {
                _notionNow.value = NotionNow.Said(e.said)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _notionNow.value = NotionNow.Said(Upload.STOPPED)
            } finally {
                _uploadNow.value = null
                _notionBusy.value = false
            }
        }
    }

    /** The dry run: plan the import and show it. No card, nothing written into the vault. */
    private suspend fun previewNotion(vault: String, upload: String) {
        when (val r = api.notionPhoneImport(NotionImport.body(upload, vault))) {
            is ApiResult.Ok -> when (val p = NotionImport.readPreview(Upload.Reply(r.value.first, r.value.second))) {
                is NotionImport.Preview.Ready -> _notionNow.value = NotionNow.Plan(upload, vault, p.plan)
                is NotionImport.Preview.Refused -> _notionNow.value = NotionNow.Said(p.why)
                NotionImport.Preview.NotHere -> _notionNow.value = NotionNow.Said(NotionImport.NOT_HERE)
            }
            is ApiResult.Failed ->
                _notionNow.value = NotionNow.Said(
                    if (Upload.missing(r.error)) NotionImport.NOT_HERE else noticeFor(r.error),
                )
        }
    }

    /**
     * The owner pressed "Bring it in": ONE `import_notion_export` card on the
     * PC, then the write. The call waits for the card, so [WAITING] is what the
     * screen says meanwhile; a denied card brings nothing in and returns the
     * PC's own reason.
     */
    fun confirmNotionImport() {
        val state = _notionNow.value as? NotionNow.Plan ?: return
        if (_notionBusy.value) return
        actionBlocker()?.let {
            _notionNow.value = NotionNow.Said(it)
            return
        }
        _notionBusy.value = true
        _notionNow.value = NotionNow.Said(NotionImport.WAITING)
        scope.launch {
            try {
                val r = api.notionPhoneImport(
                    NotionImport.body(state.upload, state.vault, state.plan.digest),
                )
                _notionNow.value = when (r) {
                    is ApiResult.Ok -> {
                        val body = r.value.second
                        val waiting = (body?.get("waiting") as? JsonPrimitive)?.booleanOrNull == true
                        when {
                            body == null -> NotionNow.Said(NotionImport.nothing(""))
                            waiting -> NotionNow.Said(NotionImport.WAITING)
                            else -> NotionImport.refusal(body)?.let { NotionNow.Said(NotionImport.nothing(it)) }
                                ?: NotionNow.Said(NotionImport.imported(body, state.plan))
                        }
                    }
                    is ApiResult.Failed -> NotionNow.Said(
                        if (Upload.missing(r.error)) NotionImport.NOT_HERE else noticeFor(r.error),
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _notionNow.value = NotionNow.Said(NotionImport.nothing(""))
            } finally {
                _notionBusy.value = false
            }
        }
    }

    /** Close the Notion door's chooser / plan without doing anything. */
    fun clearNotion() {
        if (_notionBusy.value) return
        _notionNow.value = null
    }

    /**
     * ONE web search setting, with [body] from [com.jarvis.client.net.WebSearch]'s
     * providerBody / addressBody / askBody / enabledBody. Held on a stale link
     * ([actionBlocker], rule 4). Turning "Ask before every web search" off, or web
     * search back on, raises a card on the PC, which this phone's approvals show too.
     */
    suspend fun setWebSearch(body: String?): String {
        actionBlocker()?.let { return it }
        if (body == null) return "That is not something this screen can change."
        val result = api.webSearchPost(com.jarvis.client.net.WebSearch.SETTINGS_PATH, body)
        if (result is ApiResult.Ok) refreshPending()
        return com.jarvis.client.net.WebSearch.replyLine(result)
    }

    /**
     * One test search for a fixed word through the chosen provider. Held on a
     * stale link. @return whether it worked, and the PC's sentence (with its
     * offer to switch when it did not).
     */
    suspend fun testWebSearch(): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return com.jarvis.client.net.WebSearch.testLine(
            api.webSearchPost(com.jarvis.client.net.WebSearch.TEST_PATH, "{}"),
        )
    }

    // ----------------------------------------------------------- manner ----
    // "How Atlas talks" (the owner's decision of 2026-09-25) - see
    // [com.jarvis.client.net.Manner] and ui/screens/MannerPlate.kt. Warm and
    // brief, or plain: wording only, so no card either way.

    /**
     * `GET /api/manner`. A read: never held. A good answer also tells the
     * phone's own small model which personality the owner picked
     * ([rememberPersona]), so it speaks the same way when the PC is out of
     * reach (2026-12-12).
     */
    suspend fun manner(): ApiResult<JsonObject> = api.manner().also { rememberPersona(it) }

    /**
     * Keeps the PC's active personality - its title and description, the PC's
     * own words - in this app's private preferences, for the phone's model.
     * An answer that names no preset clears it; a failed read changes nothing.
     */
    private fun rememberPersona(result: ApiResult<JsonObject>) {
        val app = appContext ?: return
        val body = (result as? ApiResult.Ok)?.value ?: return
        val view = com.jarvis.client.net.Manner.parse(body) ?: return
        if (!view.hasPersonalities) return
        val active = view.activePersonality
        runCatching {
            com.jarvis.client.localai.SharedPrefsLocalPersona(app).write(
                active?.let { com.jarvis.client.localai.LocalPersona(it.title, it.description) },
            )
        }
    }

    /**
     * ONE change: "warm" or "plain". No approval card either way (it changes
     * only how answers are worded), but held on a stale link like every
     * change sent to the PC ([actionBlocker], rule 4).
     */
    suspend fun confidence(): ApiResult<JsonObject> = api.confidence()

    /** "How sure Atlas is": one change, held on a stale link (rule 4). */
    suspend fun setConfidence(id: String): String {
        actionBlocker()?.let { return it }
        return when (val r = api.confidencePost(com.jarvis.client.net.Confidence.body(id))) {
            is ApiResult.Ok -> com.jarvis.client.net.WebSearch.replyLine(r)
            is ApiResult.Failed -> noticeFor(r.error)
        }
    }

    /** ONE change to the manner. */
    suspend fun setManner(manner: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Manner.body(manner)
            ?: return "That is not one of the two choices."
        return com.jarvis.client.net.Manner.replyLine(api.mannerPost(body), manner)
    }

    /**
     * Goes up by one on every `manner` event, so this screen reads itself
     * again when the personality was switched somewhere else - the PC's own
     * Settings, the HUD's Presets menu, or the chat sentence ("switch to the
     * Classic Butler personality"). The frame carries `{manner, personality,
     * humor, voice_sync, dials}` (`jarvis_manner._publish`), but the event is
     * a doorbell like every other kind ([onEvent]'s own rule): the plate owns
     * its read, so this re-runs the SAME [manner] GET it opens with.
     */
    private val _modelDownload = MutableStateFlow<com.jarvis.client.net.ModelDownload.Line?>(null)

    /** The line about a model download, or null when there is none. */
    val modelDownload: StateFlow<com.jarvis.client.net.ModelDownload.Line?> = _modelDownload.asStateFlow()

    private val _mannerTick = MutableStateFlow(0)

    /** Read by `MannerSection`'s `LaunchedEffect` beside its own re-reads. */
    val mannerTick: StateFlow<Int> = _mannerTick.asStateFlow()

    /**
     * ONE change: switch to a personality preset (`GET /api/manner`'s
     * `personalities`, §27.7). The body is `{"personality": "<id>"}` and
     * nothing else - the SAME one-field write the desktop sends. No card
     * (wording only), held on a stale link like [setManner].
     */
    suspend fun usePersonality(id: String, title: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Manner.personalityBody(id)
            ?: return "That is not one of the PC's personalities."
        return com.jarvis.client.net.Manner.personalityReplyLine(api.mannerPost(body), title)
    }

    // ------------------------------------------------- anti-slop filter ----
    // "Anti-Slop filter" (2026-10-28) - see
    // [com.jarvis.client.net.Antislop] and ui/screens/AntislopPlate.kt. The
    // master switch, the em-dash exemption and the During/After mode, under
    // "How Atlas talks". NO
    // approval card either way: it changes only the wording of an answer, so
    // rule 4's stale-link hold is the only holding that applies - and "at once"
    // means no card, not "works while the link is down", the same reading
    // [setPromptCoach] takes.
    //
    // These three call `api.antislopPost` DIRECTLY, never through
    // [writeNoticingCards]: that wrapper refreshes the approval queue and
    // returns a `DesktopWrite.Outcome`, and this route can never raise a card
    // (the filter only changes the words of an answer). Wrapping it would both
    // be a type mismatch and imply a card this feature must never have.

    /** `GET /api/antislop`. A read: never held. */
    suspend fun antislop(): ApiResult<JsonObject> = api.antislop()

    /**
     * Goes up by one on every `antislop` event, so the Settings plate reads
     * itself again when the filter was changed somewhere else - chat, the
     * desktop card, another phone. The frame carries the whole state
     * (`jarvis_antislop._publish`), but the event is a doorbell like every
     * other kind ([onEvent]'s own rule): the plate owns its read, so this
     * re-runs the SAME [antislop] GET it opens with rather than growing a
     * second way to fill one view. Only an open plate is composed to see it,
     * so nothing is fetched while Settings is closed.
     */
    private val _antislopTick = MutableStateFlow(0)

    /** Read by `AntislopPlate`'s `LaunchedEffect` beside its own re-reads. */
    val antislopTick: StateFlow<Int> = _antislopTick.asStateFlow()

    // "Smart memory" (2026-12-13): five yes/no switches under Settings ->
    // Learning, drawn by ui/screens/SmartMemoryPlate.kt from
    // [com.jarvis.client.net.SmartMemory]. No card either way.

    // Atlas Live's cloud and speak-up options (2026-12-19), drawn by
    // ui/screens/LiveCloudPlate.kt from [com.jarvis.client.net.LiveCloud].

    /** `GET /api/live/cloud`. A read: never held. */
    suspend fun liveCloud(): ApiResult<JsonObject> = api.liveCloud()

    /**
     * ONE Live cloud setting. Held on a stale link ([actionBlocker]) when it
     * is a step toward more cloud; toward less is never held.
     * @return the sentence to show under the settings.
     */
    suspend fun setLiveCloud(setting: String, choice: String, loosens: Boolean): String {
        if (loosens) actionBlocker()?.let { return it }
        return com.jarvis.client.net.LiveCloud.replyLine(
            api.liveCloudPost(com.jarvis.client.net.LiveCloud.body(setting, choice)),
        )
    }

    /** `GET /api/memory/smart`. A read: never held. */
    suspend fun smartMemory(): ApiResult<JsonObject> = api.smartMemory()

    private val _smartMemoryTick = MutableStateFlow(0)

    /** Goes up by one on every `smart_memory` event; read by the plate. */
    val smartMemoryTick: StateFlow<Int> = _smartMemoryTick.asStateFlow()

    /** `GET /api/self_review`. A read: never held. */
    suspend fun selfReview(): ApiResult<JsonObject> = api.selfReview()

    /**
     * ONE self-review action (run, stop, mark, mode). Held on a stale link
     * ([actionBlocker]). @return the sentence to show under the plate.
     */
    suspend fun selfReviewDo(json: String, done: String): String {
        actionBlocker()?.let { return it }
        return com.jarvis.client.net.SelfReview.replyLine(api.selfReviewPost(json), done)
    }

    /**
     * ONE smart memory switch, on or off. Held on a stale link
     * ([actionBlocker]). @return the sentence to show under the switches.
     */
    suspend fun setSmartMemory(id: String, on: Boolean): String {
        actionBlocker()?.let { return it }
        return com.jarvis.client.net.SmartMemory.replyLine(
            api.smartMemoryPost(com.jarvis.client.net.SmartMemory.body(id, on)),
        )
    }

    /**
     * The master switch, on or off. Held on a stale link ([actionBlocker]).
     * @return the sentence to show under the switch.
     */
    suspend fun setAntislop(on: Boolean): String {
        actionBlocker()?.let { return it }
        return com.jarvis.client.net.Antislop.replyLine(
            api.antislopPost(com.jarvis.client.net.Antislop.enabledBody(on)),
            on,
        )
    }

    /**
     * During or After. The same route and the same hold as [setAntislop]:
     * setting the mode never resets the switch, because each change names one
     * field.
     */
    suspend fun setAntislopMode(mode: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Antislop.modeBody(mode)
            ?: return "That is not one of the two modes."
        return com.jarvis.client.net.Antislop.modeReplyLine(
            api.antislopPost(body),
            mode,
        )
    }

    /**
     * The em-dash exemption (2026-10-28): "Allow em-dashes (—)", off by
     * default. One field (`allow_em_dashes`) on the same route and under the
     * same stale-link hold as [setAntislop], so ticking it never resets the
     * switch or the mode - and it is NOT the voiceprint rule, which the PC
     * applies on its own whether this is on or off.
     * @return the sentence to show under the row.
     */
    suspend fun setAntislopEmDashes(on: Boolean): String {
        actionBlocker()?.let { return it }
        return com.jarvis.client.net.Antislop.emDashReplyLine(
            api.antislopPost(com.jarvis.client.net.Antislop.emDashBody(on)),
            on,
        )
    }

    /**
     * Humour, on or off (the owner's decision, 2026-09-27): "a switch in
     * 'How Atlas talks', off to start." No approval card either way, but
     * held on a stale link like [setManner] and every other change sent to
     * the PC ([actionBlocker], rule 4). The SAME `/api/manner` route, so
     * setting this never resets the manner choice.
     */
    suspend fun setHumor(on: Boolean): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Manner.humorBody(on)
        return com.jarvis.client.net.Manner.humorReplyLine(api.mannerPost(body), on)
    }

    /**
     * One personal touch (2026-12-12), e.g. "Match my style": on or off, no
     * approval card either way, held on a stale link like [setHumor]. The
     * SAME `/api/manner` route, so it never resets another setting.
     */
    suspend fun setTouch(id: String, on: Boolean): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Manner.touchBody(id, on)
            ?: return "That is not one of the switches."
        return com.jarvis.client.net.Manner.touchReplyLine(api.mannerPost(body))
    }

    // -------------------------------------------------- write like me ----
    // "Write like me" (jarvis_voiceprint.py) - see
    // [com.jarvis.client.net.WriteLikeMe] and ui/screens/VoiceprintPlate.kt.
    // The samples and the local switch, under "How Atlas talks". NO approval
    // card anywhere: these are local settings, so rule 4's stale-link hold is
    // the only holding that applies. A read is never held; each of the three
    // writes is held on a stale link like every change sent to the PC
    // ([actionBlocker]) and again on the PC.

    /** `GET /api/voiceprint`. A read: never held. */
    suspend fun voiceprint(): ApiResult<JsonObject> = api.voiceprint()

    /** The switch, ONE tap, held on a stale link. */
    suspend fun setVoiceprintEnabled(on: Boolean): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.WriteLikeMe.enabledBody(on).toString()
        return com.jarvis.client.net.WriteLikeMe.enabledLine(api.setVoiceprintEnabled(body), on)
    }

    /** Keep ONE sample the owner wrote; held on a stale link. */
    suspend fun addVoiceprint(text: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.WriteLikeMe.addBody(text)
        return com.jarvis.client.net.WriteLikeMe.addedLine(api.addVoiceprint(body))
    }

    /**
     * Forget ONE sample, after the plate's own "are you sure?"; held on a
     * stale link. `confirm: true` is only ever sent from here, and the PC
     * enforces it again.
     */
    suspend fun forgetVoiceprint(id: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.WriteLikeMe.forgetBody(id)
        return com.jarvis.client.net.WriteLikeMe.forgottenLine(api.forgetVoiceprint(body))
    }

    // ----------------------------------- write like me: guided training ----
    // The guided training under "Write like me" (JARVIS-API section 133, "Kinds
    // of writing, guided training and before/after"): the plan for one kind of
    // writing, two drafts of a fixed task, a pick, a score, learning from an
    // edit, and adding or removing a kind. No approval card anywhere. The read
    // is never held; every change is held on a stale link ([actionBlocker]) and
    // again on the PC. Adding a sample, a kind or an edit is allowed from his paired
    // phone (his decision, 2026-12-10); forgetting and removing a kind stay this-PC-only
    // (audit 2C) and come back as the PC's own sentence.

    /** `GET /api/voiceprint/training`. A read: never held. */
    suspend fun voiceprintTraining(kind: String): ApiResult<JsonObject> = api.voiceprintTraining(kind)

    /** Keep ONE sample under a kind of writing; held on a stale link. */
    suspend fun addVoiceprintTo(text: String, prompt: String, kind: String): com.jarvis.client.net.WriteLikeMe.Outcome =
        voiceprintAction(
            com.jarvis.client.net.WriteLikeMe.SAMPLE_PATH,
            com.jarvis.client.net.WriteLikeMe.addBody(text, prompt, kind),
        )

    /** ONE guided-training change; held on a stale link. */
    suspend fun voiceprintAction(path: String, json: String): com.jarvis.client.net.WriteLikeMe.Outcome {
        actionBlocker()?.let { return com.jarvis.client.net.WriteLikeMe.Outcome(null, it) }
        return com.jarvis.client.net.WriteLikeMe.outcome(api.voiceprintAction(path, json))
    }

    // ------------------------------------------ thinking levels (5.5) ----

    /** `GET /api/thinking`. A read: never held. */
    suspend fun thinking(): ApiResult<JsonObject> = api.thinking()

    /**
     * Changes thinking level for a model/role with no approval card.
     * Held on a stale link like every change sent to the PC ([actionBlocker], rule 4).
     */
    suspend fun setThinking(role: String, level: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Thinking.bodyString(role, level)
        return com.jarvis.client.net.Thinking.replyLine(api.thinkingPost(body), level)
    }

    /**
     * Changes WHEN Atlas thinks - "Only when I ask" or "Always" (the owner's
     * decision of 2026-10-11; [com.jarvis.client.net.Thinking.WHEN_MODES]).
     * One small object, no approval card either way, and it opens no new way
     * out of this PC: it changes how much of one answer's conversation room
     * may be spent on a model already loaded here.
     *
     * Held on a stale link like every other change sent to the PC
     * ([actionBlocker], rule 4).
     */
    suspend fun setThinkingWhen(mode: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.Thinking.whenBodyString(mode)
        return com.jarvis.client.net.Thinking.whenReplyLine(api.thinkingPost(body), mode)
    }

    /**
     * "Think about this one" - ask Atlas to think about the NEXT question,
     * then forget it (the owner's decision of 2026-10-11). It sends NOTHING,
     * holds no card and is never written down: it lights the key beside the
     * chat box, and the question that follows carries `"think": true` to the
     * PC exactly once ([com.jarvis.client.net.ChatSession.setThinkOnce]).
     */
    fun setThinkOnce(on: Boolean) {
        chat.setThinkOnce(on)
    }

    /** Is the one-question "Think" key offered by the PC now connected
     *  (`capabilities.think_per_question`, never a version number)? */
    fun canThinkOnce(): Boolean = can(com.jarvis.client.net.Thinking.CAPABILITY)

    // ------------------------------------------ limits and frequencies ----

    /**
     * `GET /api/limits` - "Limits and how often Atlas does things" on the
     * phone's Settings (the PC's own `jarvis_limits.py` table). The PC answers
     * with this phone's own view, and [com.jarvis.client.net.Limits.offered]
     * filters `pc_only` again. A read: never held on a stale link.
     */
    suspend fun limits(): ApiResult<JsonObject> = api.limits().onOk { body ->
        // Every read of the table carries the quiet-hours rows, so the phone
        // takes its copy of the window from it too (PhoneQuiet): a change made
        // on this card holds on this phone at once, not at the next poll.
        com.jarvis.client.net.PhoneQuiet.fromLimits(body)?.let { keepPhoneQuiet(it) }
        phoneQuietUntilMs = com.jarvis.client.net.PhoneQuiet.quietUntilMs(body)
    }

    /**
     * Phone quiet hours (2026-12-13): the PC's own quiet-hours window, as this
     * phone last heard it - null until it has heard one, which is never quiet
     * ([com.jarvis.client.net.PhoneQuiet]).
     */
    @Volatile private var phoneQuietWindow: com.jarvis.client.net.PhoneQuiet.Window? = null

    /** When "be quiet for an hour" ends, or 0 ([com.jarvis.client.net.PhoneQuiet.quietUntilMs]). */
    @Volatile private var phoneQuietUntilMs = 0L

    /**
     * True while the PC's quiet hours run, on this phone's clock. The
     * notifiers for everyday alerts (reminders, finished jobs, "coming up",
     * a website that needs you) post silently while this is true; a ringing
     * alarm and an approval never ask it.
     */
    fun phoneQuietNow(): Boolean {
        if (System.currentTimeMillis() < phoneQuietUntilMs) return true
        val t = java.time.LocalTime.now()
        return com.jarvis.client.net.PhoneQuiet.inside(phoneQuietWindow, t.hour * 60 + t.minute)
    }

    private fun keepPhoneQuiet(w: com.jarvis.client.net.PhoneQuiet.Window) {
        phoneQuietWindow = w
        runCatching {
            appContext?.getSharedPreferences(com.jarvis.client.net.PhoneQuiet.PREFS, Context.MODE_PRIVATE)?.edit()
                ?.putString(com.jarvis.client.net.PhoneQuiet.KEY, com.jarvis.client.net.PhoneQuiet.encode(w))?.apply()
        }
    }

    /**
     * ONE change to ONE limit - the row's key and its new value
     * ([com.jarvis.client.net.Limits.body]).
     *
     * Held on a stale link like every change sent to the PC ([actionBlocker],
     * rule 4): turning a number UP raises an approval card on the PC, and a
     * card is a decision, not a setting. The PC's OWN sentence is what comes
     * back and is what the plate shows; a change that did not go through ALSO
     * goes into the shared [notice], the way [setMuted]'s failure does, so a
     * refusal is never only a line inside one plate. The screen re-reads the
     * row afterwards, because a 2xx can mean "a card is waiting there" and
     * never means "it is on".
     *
     * BOTH HALVES OF THE ANSWER COME BACK (2026-10-10), not just the sentence:
     * the plate has to be able to say that the save did NOT happen, which is
     * what [com.jarvis.client.net.Limits.Answer.changed] is. This call used to
     * return the sentence alone, so a failed save was drawn exactly like a
     * successful one.
     */
    suspend fun setLimit(key: String, value: JsonElement): com.jarvis.client.net.Limits.Answer {
        actionBlocker()?.let { return com.jarvis.client.net.Limits.Answer(it, changed = false) }
        val answer = com.jarvis.client.net.Limits.answer(
            api.setLimit(com.jarvis.client.net.Limits.body(key, value)),
        )
        if (!answer.changed) _notice.value = answer.sentence
        return answer
    }

    // ---------------------------------------- the interruption budget ----

    /**
     * ONE change to the interruption budget ([com.jarvis.client.net.AttentionSettings.body]):
     * how many times a day Atlas may speak up unasked, or the hour the morning
     * brief arrives - the two numbers the Attention card used to be able to read
     * and not change.
     *
     * Held on a stale link like every change sent to the PC ([actionBlocker],
     * rule 4), exactly as [setLimit] and [setMuted] are: raising the count puts
     * an approval card to the owner on the PC, and a card is a decision, not a
     * setting. The PC's OWN sentence is what comes back and what the plate
     * shows, and anything that did not go through ALSO goes into the shared
     * [notice], so a refusal is never only a line inside one plate.
     *
     * `GET /api/attention` is re-read after EVERY attempt, whatever the answer
     * was - the `LimitsPlate` habit, and for the same reason: a 2xx can mean "a
     * card is waiting there" and never means "it is on", and an out-of-date
     * count or hour on this card would be a number the owner reads and trusts.
     * A read is cheap, never held on a stale link, and this card draws from it.
     */
    suspend fun setAttentionSettings(key: String, value: Int): String {
        actionBlocker()?.let { return it }
        val answer = com.jarvis.client.net.AttentionSettings.answer(
            api.setAttentionLimit(com.jarvis.client.net.AttentionSettings.body(key, value)),
        )
        if (!answer.changed) _notice.value = answer.sentence
        refreshAttention()
        return answer.sentence
    }

    // ------------------------------------------ sun, moon and weather ----

    /**
     * `GET /api/sky` (the owner's decisions of 2026-09-28). A good answer is
     * also kept for the faces ([com.jarvis.client.face.SkyNow]) and in this
     * phone's own settings - only the rounded position and the weather
     * numbers, never the town's name - so the sky keeps moving while the PC
     * cannot be reached. An older PC means nothing is drawn.
     */
    suspend fun sky(): ApiResult<JsonObject> {
        val r = api.sky()
        when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.SkySettings.parse(r.value)?.let { keepSky(it) }
            is ApiResult.Failed -> if (com.jarvis.client.net.SkySettings.missing(r.error)) keepSky(null)
        }
        return r
    }

    private fun keepSky(v: com.jarvis.client.net.SkySettings.View?) {
        val s = com.jarvis.client.net.SkySettings.storedOf(v)
        com.jarvis.client.face.SkyNow.stored = s
        runCatching {
            appContext?.getSharedPreferences(SKY_PREFS, Context.MODE_PRIVATE)?.edit()
                ?.putString(SKY_KEY, com.jarvis.client.net.SkySettings.encode(s))?.apply()
        }
    }

    /**
     * ONE sky change ([com.jarvis.client.net.SkySettings]'s bodies: show on or
     * off, forget the town, a weather source). Adding something is held on a
     * stale link ([actionBlocker], rule 4); hiding, forgetting and "off" never
     * are - they only make Atlas do less. Open-Meteo ON approves nothing
     * here: the PC raises ONE approval card.
     */
    suspend fun setSky(body: String): String {
        if (com.jarvis.client.net.SkySettings.adds(body)) actionBlocker()?.let { return it }
        val r = api.skyPost(body)
        if (r is ApiResult.Ok) {
            (r.value["view"] as? JsonObject)?.let { com.jarvis.client.net.SkySettings.parse(it) }?.let { keepSky(it) }
        }
        return com.jarvis.client.net.SkySettings.replyLine(r)
    }

    // ------------------------------------------------- animal options ----

    /**
     * `GET /api/animal` (the owner's decisions of 2026-09-28, "Animal
     * options"): "Keep the animal still" and the behaviour switches, shared
     * with the desktop. A good answer is kept ([AppearanceStore.setAnimal])
     * for the face, and this phone's old Still is moved to the PC once
     * ([moveOldStill]).
     */
    suspend fun animalOptions(): ApiResult<JsonObject> {
        val r = api.animal()
        if (r is ApiResult.Ok) {
            com.jarvis.client.net.AnimalOptions.parse(r.value)?.let {
                appearance.setAnimal(it.shared)
                moveOldStill(it.shared)
            }
        }
        return r
    }

    /**
     * ONE animal switch. No card either way (cosmetic); turning one ON is
     * held on a stale link ([actionBlocker], rule 4, as the sky's switch is),
     * turning one OFF never is. Returns the PC's sentence, or the plain words
     * of a failure.
     */
    suspend fun setAnimalOption(id: String, on: Boolean): String {
        val body = com.jarvis.client.net.AnimalOptions.body(id, on) ?: return "That is not an animal option."
        if (on) actionBlocker()?.let { return it }
        val r = api.animalPost(body)
        if (r is ApiResult.Ok) {
            (r.value["view"] as? JsonObject)?.let { com.jarvis.client.net.AnimalOptions.parse(it) }?.let {
                appearance.setAnimal(it.shared)
            }
        }
        return com.jarvis.client.net.AnimalOptions.replyLine(r)
    }

    /** `GET /api/face-extras`: the Face studio ([com.jarvis.client.net.FaceStudio]). */
    suspend fun faceStudio(): ApiResult<JsonObject> = api.faceStudio()

    /**
     * ONE change in the Face studio. No card (it is how the face looks); held
     * on a stale link unless it takes something away
     * ([com.jarvis.client.net.FaceStudio.waitsForLink]). Answers the PC's
     * sentence, and the new options when the PC made the change.
     */
    suspend fun setFaceStudio(id: String, value: Any): Pair<String, com.jarvis.client.net.FaceStudio.View?> {
        if (com.jarvis.client.net.FaceStudio.waitsForLink(id, value)) actionBlocker()?.let { return it to null }
        val r = api.faceStudioPost(com.jarvis.client.net.FaceStudio.body(id, value))
        val view = ((r as? ApiResult.Ok)?.value?.get("view") as? JsonObject)?.let { com.jarvis.client.net.FaceStudio.parse(it) }
        // Every face on this phone wears it at once, without waiting for the event.
        if (view != null) {
            appearance.setAnimal((appearance.animal.value ?: com.jarvis.client.net.AnimalOptions.Shared()).copy(extras = view.extras))
        }
        return com.jarvis.client.net.FaceStudio.replyLine(r) to view
    }

    /**
     * This phone's old "Keep the animal still" (`Look.stillAnimal`, kept on
     * the phone only before 2026-09-28) goes to the PC ONCE, and only if it
     * was on - "if either device had Still on, keep it on". Until it lands
     * an old "on" still counts on this phone
     * ([com.jarvis.client.net.AnimalOptions.effectiveStill]); a failure (the
     * PC not reachable, the link catching up) is tried again next time.
     */
    private suspend fun moveOldStill(shared: com.jarvis.client.net.AnimalOptions.Shared) {
        if (appearance.animalMigrated.value) return
        if (!appearance.look.value.stillAnimal || shared.still) {
            appearance.markAnimalMigrated()
            return
        }
        if (actionBlocker() != null) return
        // Only while nobody has chosen anything on the PC yet: a switch
        // changed there since (on the desktop, or by asking Atlas) is newer
        // than this phone's old choice, and wins.
        val now = api.animal()
        if (now !is ApiResult.Ok) return
        if (!com.jarvis.client.net.AnimalOptions.stillMoveNeeded(now.value)) {
            appearance.markAnimalMigrated()
            return
        }
        val r = api.animalPost(com.jarvis.client.net.AnimalOptions.body("still", true) ?: return)
        if (r is ApiResult.Ok) {
            appearance.markAnimalMigrated()
            (r.value["view"] as? JsonObject)?.let { com.jarvis.client.net.AnimalOptions.parse(it) }?.let {
                appearance.setAnimal(it.shared)
            }
        }
    }

    /** Re-reads `/api/deep`. Starts nothing on the PC. */
    suspend fun refreshDeep() {
        _deep.value = BigModel.deepReadOf(api.deep())
    }

    /**
     * "Ask slowly": queues one deep question on the PC. No approval card per
     * question - the switch was approved with one, and a question acts on
     * nothing - but it is still held on a stale or dropped link (rule 4).
     * The list is re-read either way, so the new question shows at once.
     */
    suspend fun askDeep(question: String): BigModel.Asked {
        actionBlocker()?.let { return BigModel.Asked(it, queued = false) }
        val limit = (_deep.value as? BigModel.Read.Loaded<BigModel.Deep>)?.value?.questionChars ?: 4000
        BigModel.askProblem(question, limit)?.let { return BigModel.Asked(it, queued = false) }
        val asked = BigModel.askReply(api.deepAsk(question))
        refreshDeep()
        return asked
    }

    /**
     * Why a picture cannot be sent right now, or null when it can: asks the
     * PC again first, so a Pictures switch turned off since the last read
     * stops the send rather than handing the picture to a model that cannot
     * see it.
     */
    suspend fun pictureBlocker(): String? {
        // No PC, or out of reach, and a model here can see it: this phone answers.
        if (photosAnsweredHere()) return null
        if (phoneOnlyNow()) return com.jarvis.client.localai.PhonePhotos.NEED_MODEL
        actionBlocker()?.let { return it }
        refreshSecondCard()
        val read = _secondCard.value
        // A picture model sees it, or the PC reads the words in it (2026-09-26).
        if (SecondCard.picturesTaken(read)) return null
        val why = com.jarvis.client.net.ChatPicture.notWorkingWhy(read)
        return "The picture was not sent: Pictures on the second graphics card is not " +
            "working right now, and your PC cannot read the words in it" +
            (why?.let { " ($it)" } ?: "") + "."
    }

    /**
     * "Train my voice": sends the owner's recorded clips to the desktop.
     *
     * The same shape as [installModel]: a success means **an approval card
     * was raised**, not that anything changed. The desktop learns the voice
     * only once that card is approved (on the desktop or here, like any
     * other card) and throws the clips away whatever the answer.
     *
     * Blocked while the link is down or stale ([actionBlocker]): sending
     * raises a card, and a card raised against a stream this phone cannot
     * confirm is live is the thing rule 4 is about. The clips are not logged
     * and not kept here - the caller drops them once this says accepted.
     */
    suspend fun sendVoiceTraining(clips: List<ByteArray>): VoiceTraining.SendResult {
        actionBlocker()?.let { return VoiceTraining.SendResult(false, it) }
        // mic=phone: since 2026-09-24 the PC keeps one voice print per
        // microphone, and this is the phone's.
        return when (val result = api.enrollVoice(clips, VoiceTraining.MIC)) {
            is ApiResult.Ok -> {
                val accepted = VoiceTraining.accepted(result.value)
                // The card should appear in this phone's approvals too.
                if (accepted) refreshPending()
                VoiceTraining.SendResult(accepted, VoiceTraining.replyLine(result.value))
            }
            is ApiResult.Failed -> VoiceTraining.SendResult(
                false,
                when (result.error) {
                    // No such route: the PC has not had voice-enroll.patch yet.
                    ApiError.NotFound ->
                        "Your PC does not have voice training yet. Run the patch script on " +
                            "the PC first (backend/README.md, \"Train my voice\")."
                    ApiError.NotAvailable ->
                        "Voice training is not installed on your PC yet."
                    else -> describe(result.error)
                },
            )
        }
    }

    /**
     * "Clear previous voice training" (2026-10-19): ONE more mode on the
     * SAME `/api/voice/enroll` route. ONE `change_own_config` card, and
     * nothing is deleted until it is approved; a 409 means another voice card
     * is already waiting, and a 200 `cleared: false` means nothing was saved
     * (no card). Blocked while the link is down or stale ([actionBlocker]),
     * like every other card-raising voice action. This only asks: the phone
     * never decides and never approves; the card is decided on the PC (or in
     * this phone's own approvals list).
     */
    suspend fun clearVoiceTraining(): VoiceTraining.SendResult {
        actionBlocker()?.let { return VoiceTraining.SendResult(false, it) }
        return when (val result = api.clearVoiceTraining()) {
            is ApiResult.Ok -> {
                val reply = VoiceTraining.clearReply(result.value)
                // The card should appear in this phone's approvals too.
                if (reply.accepted) refreshPending()
                // The PC records the outcome when its own wait for the card
                // returns; re-read the status so the screen shows the real
                // state (untrained, or unchanged on a denial) even if the
                // event lands a moment late.
                recheckVoiceAfterDecision()
                reply
            }
            is ApiResult.Failed -> VoiceTraining.SendResult(
                false,
                when (result.error) {
                    // No such route: a PC older than voice-enroll.patch.
                    ApiError.NotFound ->
                        "Your PC does not have voice training yet. Run the patch script on " +
                            "the PC first (backend/README.md, \"Train my voice\")."
                    ApiError.NotAvailable -> "Voice training is not installed on your PC yet."
                    else -> describe(result.error)
                },
            )
        }
    }

    /**
     * The "someone else" check: another person's clips, scored on the PC
     * against the owner's print and thrown away there. Changes nothing and
     * raises no card, so it is not gated on the link the way a write is -
     * but it is refused outright unless the PC says it understands it
     * ([VoiceTraining.canCheck]): an older PC would read these clips as a
     * training and raise a card to make the other person "the owner".
     */
    suspend fun checkVoiceWithSomeoneElse(clips: List<ByteArray>): VoiceTraining.CheckResult {
        if (!VoiceTraining.canCheck(voice.status.value, voice.answered.value)) {
            return VoiceTraining.CheckResult(
                false,
                "Your PC does not have this check yet. Run the patch script on the PC first.",
            )
        }
        return when (val result = api.calibrateVoice(clips, VoiceTraining.MIC)) {
            is ApiResult.Ok -> VoiceTraining.checkResult(result.value)
            is ApiResult.Failed -> VoiceTraining.CheckResult(false, describe(result.error))
        }
    }

    /**
     * Asks the PC to use a stricter bar for the owner's voice on this
     * phone's microphone. Like [sendVoiceTraining], a success means a card
     * was raised - the bar changes only once it is approved.
     */
    suspend fun proposeVoiceThreshold(value: Double): VoiceTraining.SendResult {
        actionBlocker()?.let { return VoiceTraining.SendResult(false, it) }
        if (!VoiceTraining.canCheck(voice.status.value, voice.answered.value)) {
            return VoiceTraining.SendResult(false, "Your PC does not have this setting yet.")
        }
        return when (val result = api.proposeVoiceThreshold(value, VoiceTraining.MIC)) {
            is ApiResult.Ok -> {
                val accepted = VoiceTraining.accepted(result.value)
                if (accepted) refreshPending()
                VoiceTraining.SendResult(accepted, VoiceTraining.replyLine(result.value))
            }
            is ApiResult.Failed -> VoiceTraining.SendResult(false, describe(result.error))
        }
    }

    // ------------------------------- voice: rounds, the two settings, the test

    private val _voiceSent = MutableStateFlow<VoiceRounds.Plan?>(null)

    /**
     * The training plan this phone last FINISHED sending - sentence numbers
     * only, never audio - so the PC's "round 2, clip 5 was left out" can be
     * turned back into the sentence to read again. Memory only: after a
     * restart the phone honestly does not know, and says only how many.
     */
    val voiceSent: StateFlow<VoiceRounds.Plan?> = _voiceSent.asStateFlow()

    /**
     * Sends round [index] of [plan]. Every round but the last is HELD on the
     * PC (no card, nothing changed); the last carries `finish` and raises ONE
     * card for all of them. An older PC's single round goes the old way
     * ([sendVoiceTraining]).
     *
     * Only the round that raises the card ([VoiceRounds.raisesCard]: the
     * last round, or an older PC's one-shot) is held on a stale or dropped
     * link ([actionBlocker], rule 4), like the desktop. The rounds before it
     * are only held in memory on the PC - no card, nothing changed - so they
     * always go; on a dropped link they simply fail to arrive. Nothing here
     * is logged or kept: the caller drops the round's clips once this says
     * accepted.
     */
    suspend fun sendVoiceRound(plan: VoiceRounds.Plan, index: Int, clips: List<ByteArray>): VoiceRounds.Result {
        if (VoiceRounds.raisesCard(plan, index)) {
            actionBlocker()?.let { return VoiceRounds.Result(false, it) }
        }
        if (plan.kind == VoiceRounds.Kind.SINGLE_OLD) {
            val r = sendVoiceTraining(clips)
            if (r.accepted) _voiceSent.value = plan
            return VoiceRounds.Result(r.accepted, r.message, finished = r.accepted)
        }
        if (!voice.strict.value.rounds) {
            return VoiceRounds.Result(false, "Your PC does not take training in rounds yet. Run the patch script on the PC first.")
        }
        val last = VoiceRounds.isLast(plan, index)
        if (index > 0) {
            // The earlier rounds must still be held: the PC drops them 15
            // minutes after the last, and a round sent after that would
            // start a new training with only itself in it.
            voice.refreshStatus()
            if (!voice.answered.value) {
                return VoiceRounds.Result(
                    false,
                    "Could not ask your PC whether it still holds the earlier rounds. Try again.",
                )
            }
            VoiceRounds.lostRounds(plan, index, voice.strict.value.session)?.let {
                return VoiceRounds.Result(false, it)
            }
        }
        // A long round goes in small parts (VoiceRounds.bodies): one 4 MB
        // request stalled on the owner's private link while the PC saw nothing.
        // The first request that fails or is refused ends the send.
        var sent: ApiResult<VoiceStrict.Answer>? = null
        for (b in VoiceRounds.bodies(plan, index, clips, VoiceTraining.MIC, voice.strict.value.parts)) {
            val r = api.voiceEnroll(b)
            sent = r
            if (r is ApiResult.Failed || (r is ApiResult.Ok && !r.value.accepted)) break
        }
        return when (val result = sent!!) {
            is ApiResult.Ok -> {
                val a = result.value
                if (a.accepted && last) {
                    _voiceSent.value = plan
                    // The card should appear in this phone's approvals too.
                    refreshPending()
                }
                voice.refreshStatus()
                VoiceRounds.Result(
                    accepted = a.accepted,
                    message = when {
                        !a.accepted -> VoiceRounds.otherSessionLine(a)
                            ?: VoiceRounds.sentence(a.error.ifBlank { a.message.ifBlank { "Your PC did not take that round." } })
                        last -> VoiceRounds.finishedLine(a)
                        else -> VoiceRounds.heldLine(a, plan, index)
                    },
                    finished = a.accepted && last,
                    heldElsewhere = a.session != null,
                )
            }
            is ApiResult.Failed -> VoiceRounds.Result(false, describe(result.error))
        }
    }

    /**
     * Cancel: every round the PC is holding is deleted. Never held back on
     * a stale link - it only deletes (like turning the wake word OFF). If
     * the PC cannot be reached, it deletes what it holds after 15 minutes
     * anyway, and the line says so.
     */
    suspend fun cancelVoiceRounds(): String {
        if (!voice.strict.value.rounds) return VoiceRounds.cancelledLine(null)
        return when (val r = api.voiceEnroll(VoiceStrict.CANCEL_BODY)) {
            is ApiResult.Ok -> {
                voice.refreshStatus()
                VoiceRounds.cancelledLine(r.value)
            }
            is ApiResult.Failed ->
                "Cancelled on this phone. Your PC could not be reached; it deletes the rounds it " +
                    "holds by itself after 15 minutes."
        }
    }

    /**
     * Very strict / balanced, and private answers. LOOSENING raises one
     * approval card on the PC and changes nothing until it is approved, so
     * it is held on a stale link; TIGHTENING applies at once and always goes
     * ([StrictVoice.blocker]). The PC's answer is shown as it is, and the
     * status read again so the screen shows what is TRUE, not what was asked.
     */
    suspend fun setVoiceSetting(setting: String, value: String): String {
        StrictVoice.blocker(setting, value, voice.strict.value, actionBlocker())?.let { return it }
        return when (val r = api.voiceEnroll(VoiceStrict.settingBody(setting, value))) {
            is ApiResult.Ok -> {
                if (r.value.pending) refreshPending()
                voice.refreshStatus()
                StrictVoice.answerLine(r.value)
            }
            is ApiResult.Failed -> describe(r.error)
        }
    }

    /**
     * The guided repeat test: the owner's own sentences, judged on the PC at
     * both settings, then thrown away there. No card and nothing changed, so
     * - like the "someone else" check - it is not held on a stale link. Sent
     * in parts the PC will take (80 seconds each), and the counts added up.
     */
    suspend fun measureVoice(clips: List<ByteArray>, seconds: List<Float>, condition: String = "close"): StrictVoice.Tested {
        val strict = voice.strict.value
        if (!strict.measure) return StrictVoice.Tested(false, listOf(StrictVoice.NO_TEST_ON_THIS_PC))
        val parts = mutableListOf<com.jarvis.client.net.VoiceStrict.Measured?>()
        for (range in StrictVoice.batches(seconds, strict.limits.measureMaxClips, strict.limits.maxTotalSeconds)) {
            val body = com.jarvis.client.net.enrollRequestBody(
                clips.slice(range), mic = VoiceTraining.MIC, mode = "measure",
                conditions = List(range.count()) { condition },
            )
            when (val r = api.voiceEnroll(body)) {
                is ApiResult.Ok -> {
                    val a = r.value
                    if (a.error.isNotBlank() || a.measured == null) {
                        return StrictVoice.Tested(false, listOf(VoiceRounds.sentence(a.error.ifBlank { "Your PC could not check them." })))
                    }
                    parts += a.measured
                }
                is ApiResult.Failed -> return StrictVoice.Tested(false, listOf(describe(r.error)))
            }
        }
        voice.refreshStatus()
        val all = StrictVoice.combine(parts) ?: return StrictVoice.Tested(false, listOf("Your PC could not check them."))
        return StrictVoice.Tested(true, StrictVoice.measureLines(all))
    }

    // --------------------------------------------------- custom voices ----

    private val _customVoices = MutableStateFlow<CustomVoices.Read>(CustomVoices.Read.Loading)

    /**
     * `GET /api/voice/voices` - the ONE PC-wide voice (which built-in voice,
     * and how fast), read when the Voices screen opens, by every change the
     * owner makes here, and on the `voices` event. The Live screen named the
     * voice it spoke in from this same read, whichever app changed it, until
     * the owner removed that line on 2026-11-02.
     */
    val customVoices: StateFlow<CustomVoices.Read> = _customVoices.asStateFlow()

    suspend fun refreshCustomVoices() {
        _customVoices.value = CustomVoices.read(api.customVoices())
    }

    private fun customVoiceStatus(): CustomVoices.Status? =
        (_customVoices.value as? CustomVoices.Read.Loaded)?.status

    /**
     * Adds a voice: a recording and exactly what is said in it - the
     * sentence the phone showed, or the words the owner typed for a picked
     * file. The phone never turns the recording into words. ONE card on the
     * PC; nothing is kept until it is approved. Held on a stale link.
     */
    suspend fun addCustomVoice(name: String, clip: ByteArray, transcript: String): CustomVoices.Answer? {
        CustomVoices.blocker(raisesCard = true, linkBlocker = actionBlocker(), status = customVoiceStatus())
            ?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.CREATE_PATH, CustomVoices.createBody(name, clip, transcript))
    }

    /** Switches to a custom voice (a card; held on a stale link) or back to the built-in one (at once, always). */
    suspend fun switchCustomVoice(id: String): CustomVoices.Answer? {
        val card = id != CustomVoices.BUILTIN
        CustomVoices.blocker(raisesCard = card, linkBlocker = actionBlocker(), status = customVoiceStatus())
            ?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.ACTIVE_PATH, CustomVoices.activeBody(id))
    }

    /** Deletes a voice. At once, never held: it only takes something away. The screen asks first. */
    suspend fun deleteCustomVoice(id: String): CustomVoices.Answer? =
        postCustomVoice(CustomVoices.DELETE_PATH, CustomVoices.deleteBody(id))

    /** The better voice: ON is a card (held on a stale link), OFF is at once (never held). */
    /**
     * "Tidy up" one box's words. The PC changes nothing by it, so it is not
     * held on a stale link: the owner sees the new words and can undo.
     */
    suspend fun tidy(text: String, how: String?): com.jarvis.client.net.TidyText.Result {
        return when (val r = api.tidy(text, how)) {
            is ApiResult.Failed -> com.jarvis.client.net.TidyText.Result.No(
                if (r.error == ApiError.NotFound) com.jarvis.client.net.TidyText.OLD_PC else com.jarvis.client.voice.UploadWords.forError(r.error),
            )
            is ApiResult.Ok -> com.jarvis.client.net.TidyText.read(r.value.first, r.value.second)
        }
    }

    /** Tap-to-fix's list: (the list, or null) and why not. A read is never held. */
    suspend fun voiceFixes(): Pair<com.jarvis.client.voice.TapWords.View?, String?> {
        val words = com.jarvis.client.voice.TapWords
        return when (val r = api.voiceFixes()) {
            is ApiResult.Failed ->
                null to if (r.error == ApiError.NotFound) words.OLD_PC else com.jarvis.client.voice.UploadWords.forError(r.error)
            is ApiResult.Ok -> words.read(r.value)?.let { it to null } ?: (null to words.OLD_PC)
        }
    }

    /**
     * One change the owner tapped. Null when the PC saved it, else why not.
     * Held while the link is stale (rule 4); forgetting and switching fixes
     * off only take things away, so they are never held.
     */
    suspend fun voiceFix(body: kotlinx.serialization.json.JsonObject): String? {
        val op = body["op"]?.toString()?.trim('"')
        val takesAway = op == "forget" || (op == "enable" && body["on"]?.toString() == "false")
        if (!takesAway) actionBlocker()?.let { return it }
        return when (val r = api.voiceFix(body)) {
            is ApiResult.Failed ->
                if (r.error == ApiError.NotFound) com.jarvis.client.voice.TapWords.OLD_PC
                else com.jarvis.client.voice.UploadWords.forError(r.error)
            is ApiResult.Ok -> {
                val (code, answer) = r.value
                if (code in 200..299) null
                else answer?.get("error")?.toString()?.trim('"') ?: "Atlas could not do that ($code)."
            }
        }
    }

    suspend fun setBetterVoice(on: Boolean): CustomVoices.Answer? {
        CustomVoices.blocker(raisesCard = on, linkBlocker = actionBlocker(), status = null)
            ?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.BETTER_PATH, CustomVoices.betterBody(on))
    }

    /**
     * How fast every voice on the PC speaks - one of the ids the PC offered.
     * No card either way (it trusts nothing more), but held on a stale link
     * like every change sent to the PC (rule 4).
     */
    suspend fun setVoiceSpeed(id: String): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.SPEED_PATH, CustomVoices.speedBody(id))
    }

    /**
     * Which of Kokoro's own voices the built-in voice uses - one of the ids
     * the PC offered. Same shape as [setVoiceSpeed]: no card either way, but
     * held on a stale link like every change sent to the PC (rule 4).
     */
    suspend fun setVoiceSpeaker(id: String): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.SPEAKER_PATH, CustomVoices.speakerBody(id))
    }

    /** "Voice for my messages" - the same shape as [setVoiceSpeaker]. */
    suspend fun setMyVoice(id: String): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.MINE_PATH, CustomVoices.mineBody(id))
    }

    /**
     * "Hear it" for one built-in voice (2026-09-29): the PC says one fixed
     * line in the voice named [id] and it plays here ([VoiceSession.hearVoiceSample]).
     * It changes nothing - the voice Atlas uses stays as it is - so it is not
     * held on a stale link ("Try it"'s rule). Refused while App lock would ask
     * again, and (in [VoiceSession]) while a question, an answer or Atlas
     * Live has the microphone or the speaker. Returns the words to show.
     */
    suspend fun hearVoice(id: String, label: String, playing: (String) -> Unit): String {
        if (appLockWouldLock(SystemClock.elapsedRealtime(), settings.security.value)) {
            return CustomVoices.HEAR_LOCKED
        }
        return voice.hearVoiceSample(id, label, playing)
    }

    /**
     * "Voice follows the face": with an animal face showing, the built-in
     * voice becomes that animal's. Same shape as [setVoiceSpeaker]: no card
     * either way, but held on a stale link like every change sent to the PC
     * (rule 4), whichever way it is switched.
     */
    suspend fun setVoiceFace(on: Boolean): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.FACE_PATH, CustomVoices.faceBody(on))
    }

    /**
     * The one-time "The panda has its own voice. Use it?" (owner,
     * 2026-09-28): [use] true is "Use it", false "Keep my voice"; the PC
     * remembers the answer per face. Same shape as [setVoiceFace]: no card,
     * held on a stale link (rule 4). Re-reads the voices afterwards, so the
     * question goes away and the switch shows its new state.
     */
    suspend fun answerFaceVoiceOffer(face: String, use: Boolean): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.FACE_OFFER_PATH, CustomVoices.faceOfferBody(face, use))
    }

    /**
     * One animal's own voice, pitch and pace, or "Reset to its own voice" -
     * [json] is [CustomVoices.animalBody] or [CustomVoices.animalResetBody].
     * Same shape as [setVoiceFace]: no card either way, held on a stale link
     * (rule 4). ("Try it" changes nothing: VoiceSession.tryAnimalVoice.)
     */
    suspend fun setVoiceAnimal(json: String): CustomVoices.Answer? {
        actionBlocker()?.let { _customVoiceNote.value = it; return null }
        return postCustomVoice(CustomVoices.ANIMAL_PATH, json)
    }

    private val _customVoiceNote = MutableStateFlow<String?>(null)

    /** The last thing a Voices request came to, in words, for the screen to show. */
    val customVoiceNote: StateFlow<String?> = _customVoiceNote.asStateFlow()

    fun clearCustomVoiceNote() { _customVoiceNote.value = null }

    private suspend fun postCustomVoice(path: String, json: String): CustomVoices.Answer? =
        when (val r = api.customVoicePost(path, json)) {
            is ApiResult.Ok -> {
                val a = r.value
                _customVoiceNote.value = CustomVoices.answerLine(a)
                if (a.pending) refreshPending()
                refreshCustomVoices()
                a
            }
            is ApiResult.Failed -> {
                _customVoiceNote.value = when (r.error) {
                    ApiError.NotFound -> "Your PC does not have custom voices yet. Run the patch script on the PC first."
                    else -> describe(r.error)
                }
                null
            }
        }

    // -------------------------------------------------------- appearance ----

    /**
     * Whether this server answers `/api/appearance`, learnt by asking it:
     * true once it answered, false once it said 404, null until asked (and
     * again after every handshake).
     *
     * Needed because the capability flag alone was never enough. The
     * backend's `/api/version` did not list `appearance` at all (the rebuilt
     * `jarvis_events._capability_probe` had no entry for it until
     * 2026-09-23, and the owner's server may still be older), while
     * `appearance.patch` had added the route - so gating on the flag meant
     * the phone never synced its face with the desktop. Now the flag is
     * trusted when it says yes, and when it is absent the route is tried
     * once and a 404 is taken as "not on this server", the same thing §2's
     * false flag means.
     */
    @Volatile private var appearanceRoute: Boolean? = null

    private fun noteAppearanceRoute(result: ApiResult<*>) {
        when {
            result is ApiResult.Ok -> appearanceRoute = true
            result is ApiResult.Failed && result.error == ApiError.NotFound -> appearanceRoute = false
            // Anything else (unreachable, a 500) says nothing about the route.
        }
    }

    /**
     * Pulls the shared face/bindings document - after pairing, on the
     * `appearance` SSE event, or on demand. A backend known not to have the
     * route (see [appearanceRoute]) is not asked again, and [AppearanceStore]
     * keeps behaving exactly as it did before this existed. Silent on
     * failure - the local store already has a face, and a sync miss is not
     * worth a notice banner on every reconnect.
     */
    suspend fun refreshAppearance() {
        if (!can("appearance") && appearanceRoute == false) return
        val result = api.getAppearance()
        noteAppearanceRoute(result)
        if (result is ApiResult.Ok) {
            appearance.applySyncDocument(org.json.JSONObject(result.value.toString()))
            // The shared animal switches ride along (animal.patch): an old
            // Still of this phone's moves to the PC once they are known.
            appearance.animal.value?.let { moveOldStill(it) }
        }
    }

    /**
     * Whether the last `POST /api/appearance` this phone made actually landed:
     * true once one answered OK, false once one failed, null until one is
     * tried.
     *
     * Not reset by a handshake, unlike [appearanceRoute] - a handshake only
     * re-asks whether the route exists, and this answer is about what a send
     * already did. A send to a backend that has since gone away shows up here
     * the moment the next send fails, which is the honest moment to say so.
     *
     * Read by the Appearance screen, which used to tell the owner the face and
     * colours "are sent to your desktop" whenever the backend had the
     * `appearance` capability - while [pushAppearance] threw the `ApiResult`
     * away, so a dead link or a refused POST still got the claim (UI audit
     * 2026-10-05, finding A1). The words now come from
     * [com.jarvis.client.AppearanceShared], which needs this answer.
     */
    private val _appearanceSent = MutableStateFlow<Boolean?>(null)
    val appearanceSent: StateFlow<Boolean?> = _appearanceSent.asStateFlow()

    /**
     * Pushes this device's face/bindings so the owner's other device picks
     * it up - called after any local change to either. Silent on screen: this
     * is a convenience sync, not a decision, and nothing on this screen acts
     * on it. It is NOT silent about the answer any more - the Appearance
     * screen's own paragraph says whether the desktop has the change, so the
     * owner is never told a send happened that did not (finding A1).
     */
    suspend fun pushAppearance() {
        // No PC at all: the look is this phone's own, so there is nothing to
        // send and nothing to say about a desktop.
        if (phoneOnlyNow()) return
        if (!can("appearance")) {
            // Ask first, without applying what comes back: applying it here
            // would overwrite the change this push is about to send.
            if (appearanceRoute == null) noteAppearanceRoute(api.getAppearance())
            if (appearanceRoute != true) {
                // No route, so nothing was sent. False rather than null: the
                // screen's group has to be able to say the change is on this
                // phone only, and "Not synced: your desktop doesn't support it
                // yet" is the same answer said with the capability it lacks.
                _appearanceSent.value = false
                return
            }
        }
        // Only what was changed on this phone. Nothing changed: nothing to send.
        val doc = appearance.toSyncDocument()
        if (doc.length() == 0) return
        val result = api.postAppearance(doc.toString())
        if (result is ApiResult.Ok) appearance.markSent(doc)
        // The one line that was the whole bug: the result used to be dropped
        // on the floor. `noteAppearanceRoute` still learns whether the route
        // exists; this learns whether the send arrived, which is a different
        // question and the one the owner was being lied to about.
        noteAppearanceRoute(result)
        _appearanceSent.value = result is ApiResult.Ok
        // Each face keeps its own colors, and the PC knows them: after a
        // change of face, read back the ones this face has.
        if (result is ApiResult.Ok && doc.has("face")) refreshAppearance()
    }

    /**
     * [pushAppearance] on the runtime's own scope, for a push that must not
     * die with a screen. The Appearance screen sends the state colours once
     * its Undo window closes, and one way it closes is the screen leaving -
     * including a rotation, which also cancels every scope the activity's
     * composition owns, so a push launched there could be cancelled before
     * it was sent and leave the desktop silently out of step.
     */
    fun pushAppearanceDetached() {
        scope.launch { pushAppearance() }
    }

    suspend fun refreshPending() {
        // One number per read, taken BEFORE the request goes out. A beat's GET
        // can still be in flight when a decision's own refresh starts and
        // lands; without this the older, pre-decision answer arrived last and
        // put the answered card - and its drawer notification - back for up to
        // 30 s, which is exactly the stale card this whole change removes.
        // Only the newest read that has STARTED may write; a superseded
        // response is dropped whole, success or failure (see
        // PendingRefreshOrder for why dropping the failure is safe too).
        val generation = pendingReadOrder.begin()
        // Before the request, not after: a read that fails or is superseded is
        // still a read, and `QueueBeat.discover` bounds its traffic on this.
        lastQueueReadAt = System.currentTimeMillis()
        when (val read = api.pendingRead()) {
            is ApiResult.Ok -> {
                if (!pendingReadOrder.applyIfLatest(generation) { applyQueueRead(read.value) }) {
                    return
                }
                // A card with parts this app cannot show: the PC is newer.
                if (!phoneOlderByCard && read.value.items.any { it.unknownFields.isNotEmpty() }) {
                    phoneOlderByCard = true
                    publishVersionNotice()
                    scope.launch { checkVersionMatch() }
                }
                // The success path's one suspending follow-up. It runs after
                // the guarded write, and only for a read that was applied.
                if (read.value.items.isNotEmpty()) refreshCardPrefs()
            }
            is ApiResult.Failed -> {
                pendingReadOrder.applyIfLatest(generation) {
                    applyQueueReadFailure(read.error)
                }
            }
        }
    }

    /**
     * Everything a successful queue read writes when it is the newest one.
     *
     * Non-suspending on purpose: `PendingRefreshOrder.applyIfLatest` calls this
     * while holding the order lock, so the "still newest" check and the writes
     * it guards are one atomic step. `refreshPending` runs the one suspending
     * follow-up (`refreshCardPrefs`) after that step returns true.
     */
    private fun applyQueueRead(read: PendingRead) {
        val items = read.items
        _pending.value = items
        // A "Forget a time frame" card of this phone's may have been
        // decided (here, or on the PC): the PC's own status says how,
        // and Home leaves a chat that went (the chat audit, 2026-09-28).
        if (forgetRangeChats.isNotEmpty()) {
            scope.launch { forgetRangeRead(com.jarvis.client.net.ForgetRange.PATH) }
        }
        // A row this phone could not read is still a decision waiting
        // on the desktop. Say so, rather than show a shorter list as
        // if it were the whole queue. The rows it COULD read stay
        // decidable: one odd row used to fail the whole read, which
        // left every card stuck behind "Could not re-read what is
        // waiting" (see decodePendingRows).
        val skipped = read.skipped
        if (skipped > 0) {
            Log.w(TAG, "$skipped approval row(s) could not be read")
            _notice.value = if (skipped == 1) {
                "1 waiting approval could not be read on this phone. Open Atlas on the desktop to see it."
            } else {
                "$skipped waiting approvals could not be read on this phone. Open Atlas on the desktop to see them."
            }
        }
        // A model request whose card has been answered - approved,
        // denied or expired - is no longer waiting, so the Mind
        // screen stops saying it is. One whose card could not be
        // identified is dropped by the next refreshBrain instead.
        val waitingOn = _brain.value.modelRequest?.cardId
        if (waitingOn != null && items.none { it.id == waitingOn }) {
            _brain.update { b ->
                if (b.modelRequest?.cardId == waitingOn) b.copy(modelRequest = null) else b
            }
        }
        _absent.value = _absent.value - "approvals"
        // What is on screen is now what the desktop holds. This is the
        // only thing that earns the gate the right to open.
        refreshedSinceOpen = true
    }

    /**
     * Everything a failed queue read writes when it is the newest one.
     *
     * Non-suspending for the same reason as [applyQueueRead]: it runs inside
     * the order lock, so a superseded failure can never mark a newer success
     * stale.
     */
    private fun applyQueueReadFailure(error: ApiError) {
        // Gating switched off on the desktop. An empty approvals list
        // would say "nothing is waiting for you", which is true and
        // deeply misleading: nothing CAN wait, because nothing is
        // asking.
        if (error == ApiError.NotAvailable) {
            _pending.value = emptyList()
            _absent.value = _absent.value + "approvals"
            // Answered, just with "there is no queue here". Nothing is
            // being hidden, so this does not hold the gate shut.
            refreshedSinceOpen = true
        } else {
            // Every other failure used to be swallowed whole: no log, no
            // notice, `_pending` silently keeping its old contents while
            // `_stale` stayed false — so the owner could approve from an
            // arbitrarily old list, and one malformed item turned the
            // whole refresh into a silent no-op. A queue that could not
            // be re-read is precisely what stale means, so say so and let
            // the gate that already reads it do the refusing.
            Log.w(TAG, "could not re-read the approval queue: $error")
            refreshedSinceOpen = false
            _stale.value = true
            _linkDetail.value = "Your PC is not answering, so what is waiting can't be read"
            _notice.value = describe(error)
        }
    }

    suspend fun refreshAttention() {
        // Not every server exposes this; a 404 simply means no budget to show.
        api.attention().onOk { _attention.value = it }
    }

    /**
     * The shelf, the brief and the background work.
     *
     * Fetched on demand rather than kept live: none of it is urgent by design —
     * that is the whole point of a digest — and three more endpoints polled on
     * every event would undo the battery saving the single stream bought.
     */
    suspend fun refreshInbox() {
        inboxReadsInFlight.incrementAndGet()
        _inboxRead.update { it.copy(refreshing = true) }
        try {
            val missing = mutableSetOf<String>()
            // Every failure used to be dropped here except NotAvailable, so a
            // timed-out read left the old list on screen - or, on the first
            // read, an empty one under "Live. Nothing waiting." A failed list
            // keeps its last contents (they are still true as of when they
            // were read) and now says it could not be re-read.
            fun <T> note(key: String, result: ApiResult<T>, apply: (T) -> Unit): SectionRead =
                when (result) {
                    is ApiResult.Ok -> {
                        apply(result.value)
                        SectionRead.Read
                    }
                    is ApiResult.Failed -> {
                        if (result.error == ApiError.NotAvailable) missing += key
                        readOf(result.error)
                    }
                }
            val digest = note("digest", api.digest()) { _digest.value = it }
            val jobs = note("jobs", api.jobs()) { _jobs.value = it }
            // "Activity" (past approvals): read alongside the other three,
            // never merged with them and never with `pending` - it has its
            // own key on every side of this call.
            val activity = note("activity", api.gateHistoryRead()) { _pastApprovals.value = it.items }
            // Only this function's own keys. It used to assign the whole set,
            // so opening the inbox erased the "approvals" flag that refreshPending
            // had set — and the approvals screen went from "there is no approval
            // queue here" to an empty list with no explanation, which the comment
            // in refreshPending calls true and deeply misleading.
            _absent.value = _absent.value - INBOX_KEYS + missing
            _inboxRead.update {
                it.copy(
                    digest = digest,
                    jobs = jobs,
                    activity = activity,
                    fetchedAtMs = System.currentTimeMillis(),
                )
            }
        } finally {
            // In a finally, so leaving the screen mid-read (which cancels the
            // LaunchedEffect that started it) cannot strand "Refreshing…".
            val left = inboxReadsInFlight.decrementAndGet()
            _inboxRead.update { it.copy(refreshing = left > 0) }
        }
    }

    /** Overlapping refreshInbox calls, so the first to finish does not clear "refreshing" early. */
    private val inboxReadsInFlight = java.util.concurrent.atomic.AtomicInteger(0)

    /**
     * "Past approvals" (its own screen now,
     * [com.jarvis.client.ui.screens.ApprovalsScreen]): the history half
     * of `/api/pending`, and nothing else.
     *
     * [refreshInbox] reads the same rows, but alongside the brief and the job
     * list. The screen shows neither, so opening it used to mean extra reads whose answers were thrown away - and a phone owner on a
     * mesh link pays for every one of them. This reads the one list.
     *
     * The same read the Inbox makes, into the same place: [pastApprovals] and the
     * `activity` field of [inboxRead], so the Inbox's own row and this screen can
     * never show two different answers. It only ever READS [JarvisApi.gateHistoryRead]
     * - there is no write, no decision and no new gate action here.
     *
     * It shares [inboxReadsInFlight] rather than keeping a counter of its own:
     * both writes land in the same `inboxRead.refreshing`, so two separate counts
     * would let the first read to finish clear a flag the other had just set.
     */
    suspend fun refreshPastApprovals() {
        inboxReadsInFlight.incrementAndGet()
        _inboxRead.update { it.copy(refreshing = true) }
        try {
            when (val result = api.gateHistoryRead()) {
                is ApiResult.Ok -> {
                    _pastApprovals.value = result.value.items
                    _absent.value = _absent.value - INBOX_ACTIVITY_KEY
                    _inboxRead.update {
                        it.copy(
                            activity = SectionRead.Read,
                            fetchedAtMs = System.currentTimeMillis(),
                        )
                    }
                }
                is ApiResult.Failed -> {
                    val state = readOf(result.error)
                    // The same bookkeeping refreshInbox does for its own keys:
                    // "not on this backend" is remembered, and cleared by the
                    // first read that works.
                    _absent.value = if (state == SectionRead.Absent) {
                        _absent.value + INBOX_ACTIVITY_KEY
                    } else {
                        _absent.value - INBOX_ACTIVITY_KEY
                    }
                    _inboxRead.update { it.copy(activity = state) }
                }
            }
        } finally {
            val left = inboxReadsInFlight.decrementAndGet()
            _inboxRead.update { it.copy(refreshing = left > 0) }
        }
    }

    /** Overlapping refreshBrain calls; same reason as [inboxReadsInFlight]. */
    private val brainReadsInFlight = java.util.concurrent.atomic.AtomicInteger(0)

    /**
     * 404 and 503 mean "not on this backend"; everything else is a failure
     * worth a Retry. Worded by [describe], the same sentences every notice
     * uses - except NotFound, whose notice wording ("not an Atlas server")
     * is about the address as a whole and would be wrong for one route.
     */
    private fun readOf(e: ApiError): SectionRead = when (e) {
        ApiError.NotFound, ApiError.NotAvailable -> SectionRead.Absent
        else -> SectionRead.Failed(describe(e))
    }

    /** The payload and how it came back, from one probe. */
    private fun ApiResult<JsonObject>.asSection(): Pair<JsonObject?, SectionRead> = when (this) {
        is ApiResult.Ok -> value to SectionRead.Read
        is ApiResult.Failed -> null to readOf(error)
    }

    /**
     * The brain screen's data.
     *
     * On demand rather than live, and the reason is the same as the inbox's:
     * none of it changes at the display's rate. The active model changes every
     * few seconds, VRAM samples arrive around 1 Hz, and memory facts and jobs
     * are event-driven. Five more endpoints polled on every event would undo
     * the battery saving the single stream bought, to animate numbers that are
     * not moving.
     *
     * Each probe is independent. A 404 or 503 means that route is absent on
     * this backend, and any other failure means the read did not work; the
     * snapshot records which, per section ([SectionRead]), so the screen can
     * tell "not here" from "could not read" from "still reading".
     */
    suspend fun refreshBrain() {
        brainReadsInFlight.incrementAndGet()
        _brain.update { it.copy(refreshing = true) }
        try {
            // Together, not one after another. This was nine serial round trips
            // - and it ran again after EVERY memory decision, so keeping ten facts
            // cost ninety requests. Each read is independent of the others, so
            // they overlap; the screen still gets one snapshot, stamped once.
            coroutineScope {
                val status = async { refreshStatus() }
                val attention = async { refreshAttention() }
                val jobs = async { api.jobs().onOk { _jobs.value = it } }
                val models = async { refreshModels() }
                val compute = async { api.probe("/api/compute").asSection() }
                val memory = async { api.probe(MemoryCards.PENDING_PATH).asSection() }
                val memoryFault = async { api.memoryFault().asSection() }
                val ledger = async { api.probe("/api/ledger").asSection() }
                val skills = async { api.probe(com.jarvis.client.net.Skills.PATH).asSection() }
                val skillsMenu = async { api.probe(com.jarvis.client.net.Skills.MENU_PATH).let { if (it is ApiResult.Ok) it.value else null } }
                val initiative = async { api.probe("/api/initiative").asSection() }
                val contentRisk = async { api.probe(com.jarvis.client.net.ContentRisk.PATH).asSection() }
                val secondCardRead = async { refreshSecondCard() }
                val bigModelRead = async { refreshBigModel() }
                val hardwareRead = async { refreshHardware() }
                val workRead = async { refreshWorkSetups() }
                val deepRead = async { refreshDeep() }
                val (computeData, computeRead) = compute.await()
                val (memoryData, memoryRead) = memory.await()
                val (faultData, faultRead) = memoryFault.await()
                val (ledgerData, ledgerRead) = ledger.await()
                val (skillsData, skillsRead) = skills.await()
                val skillsMenuData = skillsMenu.await()
                val (initiativeData, initiativeRead) = initiative.await()
                val (riskData, riskRead) = contentRisk.await()
                val now = System.currentTimeMillis()
                _brain.update { prev ->
                    BrainSnapshot(
                        compute = computeData,
                        memory = memoryData,
                        ledger = ledgerData,
                        skills = skillsData,
                        skillsMenu = skillsMenuData,
                        initiative = initiativeData,
                        // The one section that keeps its last answer through a
                        // failed read - see BrainSnapshot.contentRisk. Absent
                        // clears it: a backend with no scanner has no latch.
                        contentRisk = when (riskRead) {
                            is SectionRead.Failed -> prev.contentRisk
                            else -> riskData
                        },
                        contentRiskAtMs = when (riskRead) {
                            SectionRead.Read -> now
                            is SectionRead.Failed -> prev.contentRiskAtMs
                            else -> 0L
                        },
                        fetchedAtMs = now,
                        computeRead = computeRead,
                        memoryRead = memoryRead,
                        memoryFault = faultData,
                        memoryFaultRead = faultRead,
                        ledgerRead = ledgerRead,
                        skillsRead = skillsRead,
                        initiativeRead = initiativeRead,
                        contentRiskRead = riskRead,
                        refreshing = prev.refreshing,
                        // Kept only while its card is known to still be
                        // waiting. One whose card could not be identified
                        // lasts until this next read of the board, and no
                        // longer - better to drop the line than to keep
                        // claiming a card is waiting after it was answered.
                        // `_pending` is read here, inside the update, so a
                        // request noted while these reads were out is checked
                        // against the queue as it is now, not as it was.
                        modelRequest = prev.modelRequest?.takeIf { req ->
                            req.cardId != null && _pending.value.any { it.id == req.cardId }
                        },
                    )
                }
                status.await()
                attention.await()
                jobs.await()
                models.await()
                secondCardRead.await()
                bigModelRead.await()
                hardwareRead.await()
                workRead.await()
                deepRead.await()
            }
        } finally {
            val left = brainReadsInFlight.decrementAndGet()
            _brain.update { it.copy(refreshing = left > 0) }
        }
    }

    /**
     * Just the review queue - all a memory decision can have changed.
     *
     * Leaves [BrainSnapshot.fetchedAtMs] alone. It used to stamp it, which
     * made the screen claim the whole board had just been read when only
     * this one section had.
     */
    suspend fun refreshMemoryQueue() {
        val (memory, read) = api.probe(MemoryCards.PENDING_PATH).asSection()
        _brain.update { it.copy(memory = memory, memoryRead = read) }
    }

    /**
     * Just the content-risk panel - the second reader of that route, on "Past
     * approvals" ([com.jarvis.client.ui.screens.ContentRiskSection]), where the
     * phone draws the desktop's read-only Content risk card. The Brain reads the
     * same route as part of its whole-board refresh; this is for the screen that
     * wants that one answer and nothing else on the board.
     *
     * Leaves [BrainSnapshot.fetchedAtMs] alone, like [refreshMemoryQueue]: only
     * this one section was read, and stamping the board would make Brain claim
     * everything on it had just been read.
     *
     * The keep-on-failure rule is the same one [refreshBrain] applies, written
     * once here so the two readers cannot disagree: a FAILED check keeps the
     * last latch it saw (with its age), because a latch that vanishes because
     * the check failed reads as "nothing is raising the tier" - which the phone
     * does not know. An ABSENT route (404/503: a PC with no scanner) clears it,
     * because that is a fact about the PC, not a failed check.
     */
    suspend fun readToolHistory(): Pair<JsonObject?, SectionRead> =
        api.probe(com.jarvis.client.net.ToolHistory.PATH).asSection()

    suspend fun refreshContentRisk() {
        val (data, read) = api.probe(com.jarvis.client.net.ContentRisk.PATH).asSection()
        val now = System.currentTimeMillis()
        _brain.update { prev ->
            prev.copy(
                contentRisk = when (read) {
                    is SectionRead.Failed -> prev.contentRisk
                    else -> data
                },
                contentRiskAtMs = when (read) {
                    SectionRead.Read -> now
                    is SectionRead.Failed -> prev.contentRiskAtMs
                    else -> 0L
                },
                contentRiskRead = read,
            )
        }
    }

    /**
     * "What did I believe on this date?" - a one-shot read, never held as app
     * state the way [brain] is: the Brain screen asks for exactly one moment
     * and throws the answer away the moment a different one is asked for. A
     * failure is surfaced through the same shared [notice] every other read
     * on this screen uses, rather than a dedicated error field.
     */
    suspend fun memoryAsOf(epochSeconds: Long): ApiResult<JsonObject> {
        val result = api.memoryFacts(epochSeconds)
        if (result is ApiResult.Failed) {
            _notice.value = describe(result.error)
            return result
        }
        // The desktop answers a moment it cannot use with TODAY's facts and
        // no `known_at`. Shown under the typed date, that would be today's
        // memory passed off as the past - so it is refused here instead.
        val body = (result as ApiResult.Ok).value
        val knownAt = (body["known_at"] as? JsonPrimitive)
            ?.takeIf { !it.isString }?.content?.toDoubleOrNull()
        if (knownAt == null) {
            val why = "The desktop answered without using that date, so nothing is shown."
            _notice.value = why
            return ApiResult.Failed(ApiError.Malformed(why))
        }
        return result
    }

    // The Inbox's undo shelf (`/api/undo`, with its revert and its held-message
    // stop) was retired on 2026-12-13: it read a list nothing on the PC filled.
    // Undo now sits under the answer that made the change - see
    // [undoChangeRead] and [undoChangeUndo]. Stopping a held message by its
    // handle is still [cancelHold].

    /**
     * Switch the desktop to Active, Quiet or Standby (`backend/power-mode.patch`).
     *
     * Going quieter always goes through. Waking ("active") is held while the
     * link is stale - rule 4 - because it is the direction that makes Atlas
     * do more. The desktop still decides through its gate (`power_manage`,
     * "auto" in the owner's own config: the safe direction either way). The
     * Power field changes when the desktop's `power` event says so, not here.
     */
    suspend fun setPower(mode: String): ApiResult<Unit> {
        if (mode == "active") {
            actionBlocker()?.let {
                _notice.value = it
                return ApiResult.Failed(ApiError.Unreachable(it))
            }
        }
        return when (val result = api.setPower(mode)) {
            is ApiResult.Ok -> {
                val said = (result.value["message"] as? kotlinx.serialization.json.JsonPrimitive)
                    ?.content
                _notice.value = said ?: "Power mode request sent."
                refreshStatus()
                ApiResult.Ok(Unit)
            }
            is ApiResult.Failed -> {
                _notice.value = if (result.error == ApiError.NotFound) {
                    "This desktop cannot change power mode yet - its backend needs the power-mode patch."
                } else {
                    describe(result.error)
                }
                ApiResult.Failed(result.error)
            }
        }
    }

    suspend fun cancelJob(job: JobRecord): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val result = api.cancelJob(job.id)
        when (result) {
            is ApiResult.Ok -> refreshInbox()
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
        return result
    }

    // ------------------------------------------ Long Fuse's way in and out ----
    // 2026-10-30, backend/jobs-routes.patch; docs/JARVIS-API.md section 169. The
    // desktop's Work tab has had both since that day (brain_create_job /
    // brain_answer_job); these are the phone's half. NOTHING HERE APPROVES
    // ANYTHING: starting sends needs:[] (so the job begins with no
    // capabilities and parks on its first need) and answering is one person's
    // decision about one job's one grant, spent by its next use.

    /**
     * `GET /api/jobs` into the Work pane's own view ([Jobs.Read]): the rows,
     * the pending grants and whether the heartbeat is running.
     *
     * A READ, so it is NOT held on a stale link (rule 4 holds actions). The
     * screen that asked holds the answer and drops it when it closes - nothing
     * is kept here, the same shape [tasks] follows.
     */
    suspend fun jobsRead(): com.jarvis.client.net.Jobs.Read =
        com.jarvis.client.net.Jobs.readOf(api.jobsFeed())

    /**
     * Start ONE background job from the owner's own words.
     *
     * HELD ON A STALE LINK ([actionBlocker], rule 4): a job started against a
     * list that could not be confirmed live risks a second copy of one the
     * owner already has. It approves nothing - the request freezes an EMPTY
     * capability set, so the job parks at its first need and asks there.
     *
     * @return [com.jarvis.client.net.Jobs.Said.Landed] with the line to show,
     *   or [com.jarvis.client.net.Jobs.Said.Refused] with the PC's own
     *   sentence for why nothing was created (this app's only when the PC sent
     *   none, or when the link is down).
     */
    suspend fun startJob(kind: String, text: String): com.jarvis.client.net.Jobs.Said {
        actionBlocker()?.let { return com.jarvis.client.net.Jobs.Said.Refused(it) }
        return when (val result = api.createJob(kind, text)) {
            is ApiResult.Ok -> com.jarvis.client.net.Jobs.startSaid(result.value)
            is ApiResult.Failed -> com.jarvis.client.net.Jobs.startSaid(null, result.error)
        }
    }

    /**
     * Answer the ONE grant a parked job is waiting on - yes or no, for that job
     * only.
     *
     * HELD ON A STALE LINK like every action ([actionBlocker], rule 4):
     * deciding a question that could not be confirmed live risks answering one
     * already answered, or one whose job has finished. The PC's 409s are
     * answers, not transport errors, and keep their own sentence
     * ([com.jarvis.client.net.Jobs.answerSaid]).
     *
     * A **No** stops that job immediately and remembers nothing; an **Allow
     * once** marks the grant and the job carries on at the next background
     * check, because nothing runs inside the request.
     */
    suspend fun answerJob(jobId: String, approved: Boolean): com.jarvis.client.net.Jobs.Said {
        actionBlocker()?.let { return com.jarvis.client.net.Jobs.Said.Refused(it) }
        return when (val result = api.answerJob(jobId, approved)) {
            is ApiResult.Ok -> com.jarvis.client.net.Jobs.answerSaid(result.value)
            is ApiResult.Failed -> com.jarvis.client.net.Jobs.answerSaid(null, result.error)
        }
    }

    /**
     * Stops a message inside its send window.
     *
     * A 409 here means the window closed and it went. Saying anything other
     * than that would be the lie the hold queue exists to avoid, so it is
     * reported plainly rather than as a generic failure.
     *
     * No caller yet: nothing in the API serves a hold handle. See [JarvisApi].
     */
    suspend fun cancelHold(handle: String): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val result = api.cancelHold(handle)
        when (result) {
            is ApiResult.Ok -> {
                _notice.value = "Stopped before it sent."
                refreshInbox()
            }
            is ApiResult.Failed -> {
                _notice.value = if (result.error == ApiError.AlreadyHandled) {
                    "Too late — that message has already gone. There is no unsend."
                } else {
                    describe(result.error)
                }
                refreshInbox()
            }
        }
        return result
    }

    /**
     * Marks the brief read. Marking read is not approving anything in it.
     *
     * A failure is reported like every other call's. It used to be dropped
     * whole - `onOk` with no other branch - so a "Mark read" that did not
     * reach the desktop left the brief exactly as it was, with no word why.
     */
    suspend fun markDigestSeen() {
        when (val result = api.digestSeen()) {
            is ApiResult.Ok -> refreshInbox()
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
    }

    suspend fun setMuted(muted: Boolean) {
        val result = if (muted) api.mute() else api.unmute()
        when (result) {
            is ApiResult.Ok -> refreshAttention()
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
    }

    /**
     * Why a state-changing call that is *not* a decision cannot be made now.
     *
     * Rule 4 blocks acting on a stale stream, and `decisionBlocker` was the
     * only place that read it — so the gate covered one of the write paths and
     * not the rest. `revert` is the call the API doc singles out as "the one
     * state-changing thing a phone may drive", and it went out against an undo
     * shelf that could be hours old; `cancelJob` went out against a job list
     * that could name jobs long finished. Neither is an approval. Both are
     * actions, and rule 4 is about actions.
     *
     * Deliberately not applied to `markDigestSeen` or `setMuted`: marking a
     * brief read is idempotent and claims nothing about the brief, and mute is
     * a setting on this device's relationship with Atlas rather than a
     * verdict on anything Atlas is holding. Refusing those on a stale link
     * would be ceremony, not safety.
     *
     * Turning the wake word ON is NOT in that list any more. It used to be,
     * described as a mere setting, but it raises a `change_own_config`
     * approval card on the desktop - a card-raising action like the second
     * card or a model switch - so [VoiceSession.setWakeWord] holds it here
     * too ([com.jarvis.client.voice.WakeRules.requestBlocker]). Turning it
     * OFF still always goes: it only closes a microphone.
     */
    private val layoutHistory = com.jarvis.client.net.ChatLayout.History()
    private val layoutCommandLock = kotlinx.coroutines.sync.Mutex()
    private val layoutCommandsSeen = LinkedHashSet<String>()

    /**
     * Applies the screen-layout commands chat left for this phone, one answer
     * each. Held on a stale link ([actionBlocker]) - the command simply waits
     * and expires on the PC - and a command id is applied once even if its
     * answer could not be delivered, because "undo" twice would undo twice.
     */
    private suspend fun applyUiCommands() {
        layoutCommandLock.lock()
        try {
            if (actionBlocker() != null) return
            val chat = com.jarvis.client.net.ChatLayout
            val waiting = when (val r = api.uiCommands()) {
                is ApiResult.Ok -> chat.parseCommands(r.value)
                is ApiResult.Failed -> return
            }
            for (cmd in waiting) {
                if (!layoutCommandsSeen.add(cmd.id)) continue
                while (layoutCommandsSeen.size > 200) {
                    layoutCommandsSeen.remove(layoutCommandsSeen.first())
                }
                val before = menus.layout
                val out = when (cmd.verb) {
                    "undo" -> layoutHistory.undo(before)
                    "redo" -> layoutHistory.redo(before)
                    else -> chat.apply(before, cmd).also {
                        if (it.ok && it.layout != before) layoutHistory.record(before, it.layout)
                    }
                }
                if (out.ok && out.layout != before) menus.saveLayout(out.layout)
                api.uiCommandAnswer(chat.answerBody(cmd.id, out.ok, out.said))
            }
        } finally {
            layoutCommandLock.unlock()
        }
    }

    fun actionBlocker(): String? = when {
        // The link is down, not merely catching up: "wait a moment" was
        // wrong for a PC that had been asleep for hours (2026-12-12), so
        // say it isn't answering and what to check (PlainErrors
        // "pc_unreachable", the words both apps use).
        _link.value == LinkState.OFFLINE ->
            com.jarvis.client.net.PlainErrors.shown("pc_unreachable").text
        // Reconnecting, or up but not trusted yet: the plain words both apps
        // use for a link that is catching up (PlainErrors "link_stale").
        _stale.value || _link.value != LinkState.CONNECTED ->
            com.jarvis.client.net.PlainErrors.shown("link_stale").text
        else -> null
    }

    // ----------------------------------------------------------- Story desk ----
    // See story/StoryController.kt. Built on first use, after initialize().

    val story: com.jarvis.client.story.StoryController by lazy {
        com.jarvis.client.story.StoryController(
            context = checkNotNull(appContext),
            wire = object : com.jarvis.client.story.StoryWire {
                override suspend fun call(path: String, body: String?) = api.quizCall(path, body)
                override fun blocked(): String? = actionBlocker()
                override fun describe(error: ApiError): String = this@JarvisRuntime.describe(error)
            },
            scope = scope,
            hidden = { appLockWouldLock(SystemClock.elapsedRealtime(), settings.security.value) },
        )
    }

    // -------------------------------------------------------- decisions ----

    /**
     * Why a decision cannot be taken right now, or null when it can.
     *
     * The stale check is the safety rule, not a nicety: approving against a
     * queue you cannot confirm is live is the hazard the whole gate exists to
     * prevent, and it is exactly what a cached inbox invites.
     *
     * THE STALE ARM IS APPROVE'S ALONE (2026-10-17). The promise is
     * "refusing is never held, approving can be", and holding Deny left the
     * owner unable to say no exactly while the link caught up. A stale deny is
     * safe by construction: an explicit polarity that cannot approve anything,
     * a card that transitions once, a late one refused by the server's own
     * expired / duplicate / no-longer-pending arm, and no standing rule
     * (`_NO_RULE_FROM_DENIAL`). [ApprovalDecisions] is the one rule.
     *
     * Deliberately silent on `needsChoice`: denying a multi-option item needs
     * no option ("refusing is always the safe direction" - see [decide]'s own
     * check, which gates that one on `approve`).
     *
     * @param approve which answer is being asked about. The card greys its two
     *   buttons from two calls, so the polarity has to be a parameter.
     */
    fun decisionBlocker(
        item: PendingItem,
        nowMs: Long = System.currentTimeMillis(),
        approve: Boolean = true,
    ): String? {
        // Being unable to deliver at all is not "held" - it is a link that is
        // gone, and the sentence says so. It applies to both answers, as it
        // always has: a deny cannot reach a PC that is not there either.
        if (_link.value != LinkState.CONNECTED) return LinkWords.DECISION_NOT_CONNECTED
        // "Catching up" is the one state that holds an answer, and it holds
        // APPROVE only.
        if (ApprovalDecisions.heldOnStale(approve, _stale.value)) {
            return LinkWords.DECISION_APPROVE_CATCHING_UP
        }
        if (item.id in _deciding.value) {
            // A double-tap on Approve sent two POSTs: both taps reached here
            // before the first reply came back, and the test below reads
            // `_pending`, which does not change until it has.
            return "That decision is already on its way."
        }
        if (_pending.value.none { it.id == item.id }) {
            return "That request is no longer pending."
        }
        val expiry = item.expiresAtMs
        if (expiry != null && nowMs >= expiry) {
            return "That request expired. Ask the desktop to raise it again."
        }
        // Approve only, never Deny: a yes to something this app cannot show
        // is not a yes (net/VersionMatch.kt).
        if (approve && item.cutOff) return com.jarvis.client.net.CardDetail.CUT_OFF_LINE
        if (approve && item.unknownFields.isNotEmpty()) {
            return com.jarvis.client.net.VersionMatch.CARD_PAUSED
        }
        return null
    }

    /**
     * [decide], on the runtime's own scope.
     *
     * A decision launched from a composable's scope died with the screen: a
     * rotation during the round trip cancelled the coroutine after the POST
     * had landed, the result was dropped, the card sat there looking
     * undecided and a second tap sent it again. This scope outlives every
     * screen, so the answer is always collected and the card always follows.
     */
    fun decideDetached(
        item: PendingItem,
        approve: Boolean,
        signature: SignedApproval.Signature? = null,
    ) {
        scope.launch { decide(item, approve, signature) }
    }

    /**
     * [signature]: a risky approval from a phone with signed approvals on
     * carries the fingerprint-made signature (docs/PAIRING-DESIGN.md §11).
     */
    suspend fun decide(
        item: PendingItem,
        approve: Boolean,
        signature: SignedApproval.Signature? = null,
    ): ApiResult<Unit> {
        // Checked here rather than only in [ApprovalCard]'s `canApprove`: this
        // is the one function that actually sends the decision, the same
        // reason the staleness check lives in [decisionBlocker] and not in
        // each screen. A disabled button is a courtesy, not a gate - this app
        // has paid for skipping that distinction before (the approvals
        // widget's own `connected` check missing the stale case, same shape
        // of bug). No route exists yet that can tell the server which option
        // was meant (`net/ApiModels.kt`'s `needsChoice` doc comment), so
        // approving one at all - from this call, whatever screen, widget, or
        // future surface reaches it - would silently apply whichever plan
        // the server defaults to.
        if (approve && item.needsChoice) {
            val msg = "This proposal offers ${item.options.size} options, and no " +
                "Atlas client can pick one yet. Deny still works."
            _notice.value = msg
            return ApiResult.Failed(ApiError.Unreachable(msg))
        }
        val blocker = decisionBlocker(item, approve = approve)
        if (blocker != null) {
            _notice.value = blocker
            return ApiResult.Failed(ApiError.Unreachable(blocker))
        }
        // Claimed before the POST and released in `finally`, so a screen that
        // goes away mid-flight (cancellation) or a throw cannot leave the id
        // latched and every later attempt at it refused.
        _deciding.update { it + item.id }
        try {
            val result = if (approve) api.approve(item.id, signature) else api.deny(item.id)
            when (result) {
                is ApiResult.Ok -> {
                    refreshPending()
                    // The padlock opens only once the yes has really landed.
                    if (approve) com.jarvis.client.ui.parts.StatusMoments.play(com.jarvis.client.ui.theme.MotionArea.PADLOCK)
                    // An inbox tidy approved here: its Undo strip shows at once.
                    if (approve && item.action == "tidy_inbox") watchInboxTidyQuickly()
                    if (approve) {
                        undoNoticeFor(item)?.let { showUndoNotice(it) }
                    }
                }
                is ApiResult.Failed -> {
                    if (result.error == ApiError.AlreadyHandled) {
                        // Routine when the desktop and the phone are both open -
                        // and since cards stopped expiring (2026-10-28) also
                        // what a 409 means when the request that raised the card
                        // has finished waiting. "Already handled" was untrue for
                        // the second: nothing had been handled, and nothing ran.
                        _notice.value = "That card is not waiting any more — it was answered, " +
                            "or the request that asked has finished. Nothing ran from this tap."
                        refreshPending()
                    } else {
                        // A signature refusal the PC explained is its own
                        // sentence - never "your key was refused", which
                        // would send the owner to the pairing screen.
                        val signedWords = if (approve) {
                            SignedApproval.refusalWords(com.jarvis.client.net.ApprovalRefusal.take())
                        } else {
                            null
                        }
                        _notice.value = signedWords ?: describe(result.error)
                    }
                }
            }
            return result
        } finally {
            _deciding.update { it - item.id }
        }
    }

    private fun undoNoticeFor(item: PendingItem): String? {
        if (item.risk.reversible == "no") return "This cannot be undone."
        return when (item.action) {
            "tidy_inbox" -> "Inbox tidy: 10 minutes to undo."
            "forget_time_frame", "forget_fact" -> "Memory: 10 minutes to undo."
            "reminder_create", "reminder_delete" -> "Reminders: say “cancel that” to undo."
            "model_switch", "model_install" -> "Model: roll back anytime in settings."
            "setting_change", "toggle_feature" -> "Settings: turn back off anytime."
            "write_note", "smart_home_light" -> null
            // A card that only reads has nothing to undo (2026-12-05).
            "calendar_read",
            "email_read",
            "github_inspect",
            "github_read",
            "github_search_run",
            "github_search_run_authenticated",
            "home_read",
            "news_read",
            "notes_search",
            "page_read",
            "phone_notifications_read",
            "read_calendar",
            "read_files_readonly",
            "read_joplin_note",
            "read_logseq_page",
            "read_web_page",
            "read_web_pages",
            "web_archive",
            "research_authenticated",
            "search_the_web",
            "web_research",
            "youtube_captions_read" -> null
            // No line for the rest: "Undo is available" named no action and
            // had no button (the owner's phone, 2026-12-28).
            else -> null
        }
    }

    /**
     * A route this desktop may not have yet is reported as such, not as the
     * generic "wrong address" wording [describe] gives every other 404 -
     * see [JarvisApi.amend] and [JarvisApi.pauseTask]'s own doc comments for
     * why a 404 means something more specific here.
     */
    private fun describeDraft(e: ApiError, amend: Boolean = false): String =
        com.jarvis.client.net.TaskControl.failure(e, amend) ?: describe(e)

    /**
     * A note sent before the first decision on a proposal -
     * AUTONOMY-PROPOSALS.md §3b, matching the desktop's own `amend()`.
     *
     * Deliberately not gated on [decisionBlocker] the way [decide] is: a
     * note is never itself a verdict on anything Atlas is holding, only a
     * message attached to one - the same reasoning that already excuses
     * `markDigestSeen`/`setMuted` from that gate.
     *
     * What the desktop does with it (`backend/task-control.patch`): the note
     * is kept WITH the card, the card itself does not change, and the model
     * reads the note together with the owner's answer. So success says
     * exactly that, and the queue is refreshed in case the card was answered
     * elsewhere meanwhile.
     */
    suspend fun amendPending(id: String, note: String): ApiResult<Unit> {
        val result = api.amend(id, note)
        when (result) {
            is ApiResult.Ok -> {
                _notice.value = com.jarvis.client.net.TaskControl.NOTE_KEPT
                refreshPending()
            }
            is ApiResult.Failed -> _notice.value = describeDraft(result.error, amend = true)
        }
        return result
    }

    /**
     * Pause, resume, stop, or add a note to whatever Atlas is running -
     * AUTONOMY-PROPOSALS.md §3d, served by the desktop's
     * `backend/task-control.patch`. Pause, Stop and the note are never gated
     * on [decisionBlocker]: sending "please stop" is safe to attempt
     * regardless of the event stream's own staleness - the moment you most
     * want Stop is the moment the link is misbehaving - and none of them is
     * a verdict on anything pending.
     *
     * **Resume is the exception, and does not carry on by itself.** The
     * desktop raises one approval card listing the steps that are left and
     * runs them only if that card is approved; being the one control that
     * makes work go again, it is held while the link is stale (rule 4).
     *
     * **This function must never set `_activity` to PAUSED itself.** A
     * request succeeding only means the desktop accepted the HTTP call, not
     * that it actually paused - the honesty rule the desktop's own widget
     * learned the hard way (see `AUTONOMY-PROPOSALS.md` §3d's own account of
     * it). The UI shows Paused only once a real event reports
     * `activity: "paused"`, through the ordinary [Activity.from] path.
     */
    suspend fun pauseTask(): ApiResult<Unit> = runTaskAction { api.pauseTask() }

    suspend fun resumeTask(): ApiResult<Unit> {
        if (_stale.value || _link.value != LinkState.CONNECTED) {
            val blocker = com.jarvis.client.net.TaskControl.RESUME_WHILE_STALE
            _notice.value = blocker
            return ApiResult.Failed(ApiError.Unreachable(blocker))
        }
        val result = runTaskAction { api.resumeTask() }
        if (result is ApiResult.Ok) _notice.value = com.jarvis.client.net.TaskControl.RESUME_ASKED
        return result
    }

    suspend fun stopTask(): ApiResult<Unit> = runTaskAction { api.stopTask() }

    /** Stop ONE mini agent, by its number; the others carry on. */
    suspend fun stopMiniAgent(n: Int): ApiResult<Unit> = runTaskAction { api.stopMiniAgent(n) }

    /**
     * "Stop everything" (the owner's decision of 2026-09-25; the desktop's
     * Alt+Shift+X calls the same route). The phone's own speech stops first,
     * before the PC is asked, so a dead link never keeps Atlas talking; then
     * `POST /api/stop_all`, and the notice says what the PC stopped, in its
     * own words - see [com.jarvis.client.net.StopEverything].
     *
     * **Never gated on [decisionBlocker] or a stale link**, like Stop and
     * Pause: stopping only ever makes Atlas do less. It approves nothing and
     * starts nothing, and neither does the route.
     */
    suspend fun stopEverything(): ApiResult<JsonObject> {
        if (::voice.isInitialized) voice.stopSpeaking()
        // A held look at this phone's screen goes too, before the PC is asked
        // (the owner's decision of 2026-09-28: nothing saved, and Stop means stop).
        com.jarvis.client.net.ScreenLook.drop()
        // ...and this phone's own Watch with me, if it is running.
        com.jarvis.client.net.ScreenWatch.requestStop()
        // ...and a step in another app that is waiting on its card.
        com.jarvis.client.service.AppControlExecutor.stop()
        val result = api.stopEverything()
        // A PC that could not be reached: the plain words and their button
        // (Try again, or Check the connection settings), like every failure.
        val problem = (result as? ApiResult.Failed)?.let {
            com.jarvis.client.net.StopEverything.problem(it.error)
        }
        if (problem != null) _problem.value = problem
        _notice.value = when (result) {
            is ApiResult.Ok -> com.jarvis.client.net.StopEverything.describe(result.value, null)
            is ApiResult.Failed -> com.jarvis.client.net.StopEverything.describe(null, result.error)
        }
        return result
    }

    /**
     * A bare "stop" heard by this phone (2026-12-15): the speech has already
     * stopped; this asks the PC to end the running task and the answer's
     * tools too, but never focus, Live or screen watching
     * ([com.jarvis.client.voice.SpokenStop]). Like Stop everything it is
     * never held on a stale link: it only makes Atlas do less. A notice only
     * when the PC stopped something; a failure is quiet, because the speech,
     * the part the owner can hear, already stopped.
     */
    suspend fun stopSpokenWork() {
        val result = api.stopEverything(com.jarvis.client.voice.SpokenStop.BODY)
        val said = (result as? ApiResult.Ok)?.let { com.jarvis.client.voice.SpokenStop.notice(it.value) }
        if (said != null) _notice.value = said
    }

    suspend fun injectTaskNote(note: String): ApiResult<Unit> =
        runTaskAction { api.injectTaskNote(note) }

    /**
     * Files a note in Logseq, Joplin or Obsidian through the desktop - the owner's own
     * words, no model - and reports how it ended in the shared notice, in the
     * desktop's own words (see [com.jarvis.client.net.NoteCapture]).
     *
     * Not gated on [decisionBlocker]: filing a note is not an answer to
     * anything Atlas is holding, and the write itself goes through the
     * desktop's approval gate under the owner's own rules. If a card is up,
     * this keeps asking on the runtime's own scope - so leaving the screen
     * does not lose the answer - until it is final or [NoteCapture.GIVE_UP_MS]
     * passes, and never says "Filed" before the desktop does.
     */
    suspend fun fileNote(target: String, text: String): ApiResult<Unit> {
        val first = api.captureNote(target, text)
        val job = when (first) {
            is ApiResult.Failed -> {
                _notice.value = com.jarvis.client.net.NoteCapture.failure(first.error)
                    ?: describe(first.error)
                return ApiResult.Failed(first.error)
            }
            is ApiResult.Ok -> first.value
        }
        val said = com.jarvis.client.net.NoteCapture.describe(job, target)
        _notice.value = said.text
        val id = com.jarvis.client.net.NoteCapture.jobId(job)
        if (!said.final && id != null) {
            scope.launch {
                val started = SystemClock.elapsedRealtime()
                // Survives a dropped link and a failed poll or two - see JobFollow.
                val follow = com.jarvis.client.net.JobFollow()
                while (true) {
                    delay(com.jarvis.client.net.NoteCapture.POLL_MS)
                    if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.NoteCapture.GIVE_UP_MS) {
                        _notice.value = com.jarvis.client.net.NoteCapture.GAVE_UP
                        break
                    }
                    if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                    val next = api.noteStatus(id)
                    if (next is ApiResult.Failed) {
                        if (!follow.failed()) continue
                        // One sentence, in [NoteCapture], because a settled
                        // chat line says the same thing when it loses track
                        // of the same job (2026-11-02).
                        _notice.value = com.jarvis.client.net.NoteCapture.lostTrack(describe(next.error))
                        break
                    }
                    follow.answered()
                    val now = com.jarvis.client.net.NoteCapture.describe(
                        (next as ApiResult.Ok).value, target,
                    )
                    if (now.final) {
                        _notice.value = now.text
                        break
                    }
                }
            }
        }
        return ApiResult.Ok(Unit)
    }

    /**
     * A chat answer that was only "Waiting for your approval." because a
     * NOTE's approval card was still up (`note_job` in `X-Jarvis-Route`,
     * 2026-11-02).
     *
     * The fast path files the note the moment the card is approved - the
     * answer above was a 202's own words, not the note's fate - and the chat
     * had no way to learn that, so it went on claiming to wait beside a note
     * that already existed (the owner's report, 2026-11-02). The PC names the
     * capture job; this asks it every [com.jarvis.client.net.NoteCapture.POLL_MS]
     * on the runtime's own scope (so leaving Home does not lose it) and
     * replaces that one line with the PC's own last sentence:
     * "Filed in Obsidian, 2026-11-02.md.", "You said no, so nothing was
     * written.", "Nobody answered the approval card in time, so nothing was
     * written.", or the module's own refusal.
     *
     * A dropped link is not a verdict ([com.jarvis.client.net.JobFollow]): the
     * follow survives a run of failed polls, and only says
     * [com.jarvis.client.net.NoteCapture.lostTrack] after three in a row - or
     * [com.jarvis.client.net.NoteCapture.UNCONFIRMED] when the job outlasts
     * [com.jarvis.client.net.NoteCapture.GIVE_UP_MS]. Both are still settled:
     * a line that cannot be confirmed must not keep claiming to wait either.
     *
     * Never spoken, and never a card: this changes words on screen only.
     */
    private fun followNoteAnswer(jobId: String, question: String, waiting: String) {
        scope.launch {
            val started = SystemClock.elapsedRealtime()
            val follow = com.jarvis.client.net.JobFollow()
            while (true) {
                delay(com.jarvis.client.net.NoteCapture.POLL_MS)
                if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.NoteCapture.GIVE_UP_MS) {
                    chat.settleAnswer(question, waiting, com.jarvis.client.net.NoteCapture.UNCONFIRMED)
                    break
                }
                if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                val next = api.noteStatus(jobId)
                if (next is ApiResult.Failed) {
                    if (!follow.failed()) continue
                    chat.settleAnswer(
                        question, waiting,
                        com.jarvis.client.net.NoteCapture.lostTrack(describe(next.error)),
                    )
                    break
                }
                follow.answered()
                val job = (next as ApiResult.Ok).value
                val settled = com.jarvis.client.net.NoteCapture.settledText(job) ?: continue
                // A note filed after a later yes names its receipt here: offer
                // Undo under the same answer (only if it is still on screen).
                com.jarvis.client.net.UndoChange.idFromJob(job)?.let { chat.offerUndo(waiting, it) }
                chat.settleAnswer(question, waiting, settled)
                break
            }
        }
    }

    /**
     * Which note apps the desktop is set up for, asked fresh each time the
     * quick-note plate opens. A failure is [NoteCapture.Targets.Unknown] with
     * the reason, so the plate shows no button rather than all of them.
     */
    suspend fun noteTargets(): com.jarvis.client.net.NoteCapture.Targets {
        val t = when (val r = api.noteTargets()) {
            is ApiResult.Ok -> com.jarvis.client.net.NoteCapture.targets(r.value)
            is ApiResult.Failed ->
                com.jarvis.client.net.NoteCapture.targetsFailure(r.error, describe(r.error))
        }
        _noteTargets.value = t
        return t
    }

    /**
     * A chat line that starts with `#log`, `#obs`, `#joplin` (and the rest of
     * [com.jarvis.client.net.NoteCapture.PREFIXES]) files the rest as a note
     * instead of asking Atlas - the desktop's quickbar does the same.
     *
     * Asks the desktop which note apps are set up first, then follows the
     * desktop's own decision ([com.jarvis.client.net.NoteCapture.chatNote]):
     * an app the PC says is not set up, or an empty note, is refused here
     * with nothing sent. Otherwise [fileNote] sends it, and reports how it
     * ended in the desktop's words.
     *
     * @return true once the note was accepted (filed, or waiting for its
     *   card), so the caller can clear the chat box; false keeps the words.
     */
    suspend fun fileChatNote(p: com.jarvis.client.net.NoteCapture.Prefixed): Boolean =
        when (val plan = com.jarvis.client.net.NoteCapture.chatNote(p, noteTargets())) {
            is com.jarvis.client.net.NoteCapture.ChatNote.NotFiled -> {
                _notice.value = plan.why
                false
            }
            is com.jarvis.client.net.NoteCapture.ChatNote.File ->
                fileNote(plan.target, plan.text) is ApiResult.Ok
        }

    // ------------------------------------------------------------- wiki ----

    private val _wikiJob =
        MutableStateFlow<Pair<String, com.jarvis.client.net.Wiki.Said>?>(null)

    /**
     * The document this phone last asked to add to the wiki, and how that is
     * going, in the desktop's own words - null until something is asked.
     */
    val wikiJob: StateFlow<Pair<String, com.jarvis.client.net.Wiki.Said>?> =
        _wikiJob.asStateFlow()

    /** `GET /api/wiki` - see [com.jarvis.client.net.Wiki]. */
    suspend fun wiki(): ApiResult<JsonObject> = api.wiki()

    /**
     * "Add to wiki" for one document. The desktop's model reads it, then one
     * approval card is raised - nothing is written until it is answered.
     *
     * Held on a stale or dropped link ([actionBlocker], rule 4): the card it
     * raises should be answered from a queue known to be live. Like
     * [fileNote], the job is followed on the runtime's own scope, so leaving
     * the screen does not lose the answer, and [wikiJob] never says "added"
     * before the desktop does.
     */
    suspend fun addToWiki(source: String): ApiResult<Unit> {
        actionBlocker()?.let {
            _wikiJob.value = source to com.jarvis.client.net.Wiki.Said(it, final = true, done = false)
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val job = when (val first = api.wikiIngest(source)) {
            is ApiResult.Failed -> {
                val text = com.jarvis.client.net.Wiki.failure(first.error) ?: describe(first.error)
                _wikiJob.value = source to com.jarvis.client.net.Wiki.Said(text, final = true, done = false)
                return ApiResult.Failed(first.error)
            }
            is ApiResult.Ok -> first.value
        }
        val said = com.jarvis.client.net.Wiki.describe(job)
        _wikiJob.value = source to said
        val id = com.jarvis.client.net.Wiki.jobId(job)
        if (!said.final && id != null) {
            scope.launch {
                val started = SystemClock.elapsedRealtime()
                // Survives a dropped link and a failed poll or two - see JobFollow.
                val follow = com.jarvis.client.net.JobFollow()
                while (true) {
                    delay(com.jarvis.client.net.Wiki.POLL_MS)
                    if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.Wiki.GIVE_UP_MS) {
                        _wikiJob.value = source to com.jarvis.client.net.Wiki.Said(
                            com.jarvis.client.net.Wiki.GAVE_UP, final = true, done = false,
                        )
                        break
                    }
                    if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                    val next = api.wikiJob(id)
                    if (next is ApiResult.Failed) {
                        if (!follow.failed()) continue
                        _wikiJob.value = source to com.jarvis.client.net.Wiki.Said(
                            "Lost track of it (${describe(next.error)}). Check the approval " +
                                "card on the desktop and the wiki folder.",
                            final = true, done = false,
                        )
                        break
                    }
                    follow.answered()
                    val now = com.jarvis.client.net.Wiki.describe((next as ApiResult.Ok).value)
                    _wikiJob.value = source to now
                    if (now.final) break
                }
            }
        }
        return ApiResult.Ok(Unit)
    }

    // ------------------------------------------------------------ update ----
    // "Update Atlas" (docs/JARVIS-API.md section 226; net/PhoneUpdate.kt).

    /** `GET /api/update/status` - what the PC's update state is, in its own words. */
    suspend fun updateStatus(): ApiResult<JsonObject> = api.updateStatus()

    /** The last half-update sentence said on Home, so a reconnect does not repeat it. */
    @Volatile private var saidOutOfStep: String? = null

    /**
     * On a (re)connect: if the PC says its two halves differ, say it on Home.
     * A read only. An older PC sends no sentence, and nothing is said.
     */
    private suspend fun sayIfPcOutOfStep() {
        val answer = (updateStatus() as? ApiResult.Ok)?.value ?: return
        val words = com.jarvis.client.net.PhoneUpdate.view(answer).outOfStep
        if (words != null && words != saidOutOfStep && _notice.value == null) setNotice(words)
        saidOutOfStep = words
    }

    // ------------------------------------------------------ model status ----
    // "Loaded now" and "Measured results" (docs/JARVIS-API.md 160.1 and 160.2;
    // net/ModelStatus.kt). Reads only: nothing is loaded, switched or measured.

    /** `GET /api/models/resources` - what is loaded on the PC, in its own words. */
    suspend fun modelResources(): ApiResult<JsonObject> = api.modelResources()

    /** `GET /api/models/disk` - what each installed model takes on the PC. */
    suspend fun modelDisk(): ApiResult<JsonObject> = api.modelDisk()

    /**
     * Asks the PC to remove one installed model. A success means an approval
     * card was raised. Held on a stale link, like switch and install.
     */
    suspend fun removeModel(ref: String): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        val result = api.removeModel(ref)
        when (result) {
            is ApiResult.Ok -> refreshPending()
            is ApiResult.Failed -> _notice.value = describeDraft(result.error)
        }
        return result
    }

    /** `GET /api/models/measured` - what benchmarks already measured on the PC. */
    suspend fun modelMeasured(): ApiResult<JsonObject> = api.modelMeasured()

    /** The PC's last "check for new models" answer, or null. */
    suspend fun modelSuggestions(): com.jarvis.client.net.ModelFinder.Found? =
        (api.probe(com.jarvis.client.net.ModelFinder.LIST_PATH) as? ApiResult.Ok)
            ?.let { com.jarvis.client.net.ModelFinder.parse(it.value) }

    /** Asks the PC to look again: it reaches the internet, so held on a stale link. */
    suspend fun checkForModels(): Pair<com.jarvis.client.net.ModelFinder.Found?, String?> {
        actionBlocker()?.let { return null to it }
        val r = api.presetAdvice(com.jarvis.client.net.ModelFinder.CHECK_PATH, "{}")
        val found = com.jarvis.client.net.ModelFinder.parse(r.body)
        if (found != null) return found to null
        val why = (r.body?.get("error") as? kotlinx.serialization.json.JsonPrimitive)?.content
        return null to (why ?: "The PC could not check just now.")
    }

    /**
     * "Preset suggestions" ([com.jarvis.client.net.PresetAdvice]): what the PC
     * would change in its focus presets, from models it has ALREADY measured.
     * Changes nothing, so not held on a stale link.
     */
    suspend fun presetSuggestions(): com.jarvis.client.net.PresetAdvice.Advice =
        com.jarvis.client.net.PresetAdvice.adviceOf(
            api.presetAdvice(com.jarvis.client.net.PresetAdvice.ADVICE_PATH, "{}"),
        )

    /**
     * The owner's opinion on the suggestions ("keep these", "prefer less video
     * memory"): kept on the PC and the suggestions come back revised. It
     * applies nothing, so not held on a stale link.
     */
    suspend fun presetOpinion(text: String): com.jarvis.client.net.PresetAdvice.Advice =
        com.jarvis.client.net.PresetAdvice.adviceOf(
            api.presetAdvice(
                com.jarvis.client.net.PresetAdvice.OPINION_PATH,
                com.jarvis.client.net.PresetAdvice.opinionBody(text),
            ),
        )

    /**
     * Measure ONE model the PC already has. It LOADS that model on the PC for
     * a moment, so a stale link holds it ([actionBlocker]) rather than looking
     * like it worked.
     */
    suspend fun benchmarkModel(ref: String): com.jarvis.client.net.PresetAdvice.Measured {
        actionBlocker()?.let { return com.jarvis.client.net.PresetAdvice.Measured(false, it, "") }
        return com.jarvis.client.net.PresetAdvice.measuredOf(
            api.presetAdvice(
                com.jarvis.client.net.PresetAdvice.BENCHMARK_PATH,
                com.jarvis.client.net.PresetAdvice.benchmarkBody(ref),
            ),
        )
    }

    /** Saves one update choice on the PC. Null when saved, else why not. */
    suspend fun saveUpdateChoice(body: String): String? {
        actionBlocker()?.let { return it }
        return when (val r = api.updateSetting(body)) {
            is ApiResult.Failed -> describe(r.error)
            is ApiResult.Ok -> (r.value["error"] as? kotlinx.serialization.json.JsonPrimitive)?.content
        }
    }

    /**
     * Ask the PC for the update. ONE approval card is raised there; nothing is
     * downloaded or changed before the owner approves it. A stale link is held
     * ([actionBlocker]) so a tap never looks like it worked.
     */
    suspend fun requestUpdate(): com.jarvis.client.net.PhoneUpdate.Said {
        actionBlocker()?.let {
            return com.jarvis.client.net.PhoneUpdate.Said(it, waiting = false)
        }
        return when (val r = api.updateRequest()) {
            is ApiResult.Failed -> com.jarvis.client.net.PhoneUpdate.Said(
                com.jarvis.client.net.PhoneUpdate.failure(r.error) ?: describe(r.error),
                waiting = false,
            )
            is ApiResult.Ok -> com.jarvis.client.net.PhoneUpdate.describe(r.value)
        }
    }

    // --------------------------------------------------------- protection ----
    // "Protected from Atlas" (2026-10-31, .dsh-scratch/PROTECTED-ITEMS-2026-10-31/
    // CONTRACT.md): the PC's owner-editable list of what Atlas may not touch.
    // The phone lists it and can ASK for one entry to be removed; removal is
    // loosening, so the PC raises ONE approval card and this phone never decides
    // it. There is no add path here - adding is the PC's pickers or a chat
    // request that raises the same kind of card.

    private val _protectionLine =
        MutableStateFlow<Pair<String, com.jarvis.client.net.Protected.Said>?>(null)

    /**
     * The entry last asked to be removed (its id), and the PC's answer, in the
     * PC's own words - null until something is removed. The plate shows it only
     * for the entry it belongs to ([Pair.first]) and re-reads the list when it
     * becomes final.
     */
    val protectionLine: StateFlow<Pair<String, com.jarvis.client.net.Protected.Said>?> =
        _protectionLine.asStateFlow()

    /** `GET /api/protection` - what is protected, in the PC's own words. */
    suspend fun protection(): ApiResult<JsonObject> = api.protection()

    /**
     * Ask the PC to remove one protected entry. Held on a stale or dropped link
     * ([actionBlocker], rule 4) - a card raised from a queue nobody can trust is
     * not a decision anyone asked for. The PC raises ONE approval card and the
     * entry stays until it is approved; the phone watches the LIST to see it
     * disappear (the list is the truth - there is no remove-status route in the
     * contract, so a `GET /api/protection` poll is what can be proved).
     *
     * @return true when the request left the phone (the card is up); false when
     *   it was refused before any card, with the sentence in [protectionLine].
     */
    suspend fun removeProtected(id: String): Boolean {
        actionBlocker()?.let {
            _protectionLine.value = id to com.jarvis.client.net.Protected.Said(it, removing = false)
            return false
        }
        val answer = when (val r = api.protectionRemove(id)) {
            is ApiResult.Failed -> {
                val why = com.jarvis.client.net.Protected.failure(r.error) ?: describe(r.error)
                _protectionLine.value = id to com.jarvis.client.net.Protected.Said(why, removing = false)
                return false
            }
            is ApiResult.Ok -> r.value
        }
        val said = com.jarvis.client.net.Protected.describe(answer)
        _protectionLine.value = id to said
        if (!said.removing) return false
        scope.launch {
            val started = SystemClock.elapsedRealtime()
            // The same retry rules as every other followed job: skip while the
            // link is down, tolerate a failed poll or two.
            val follow = com.jarvis.client.net.JobFollow()
            while (true) {
                delay(com.jarvis.client.net.Protected.POLL_MS)
                if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.Protected.GIVE_UP_MS) {
                    _protectionLine.value = id to com.jarvis.client.net.Protected.Said(
                        com.jarvis.client.net.Protected.STILL_THERE, removing = false,
                    )
                    break
                }
                if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                val next = api.protection()
                if (next is ApiResult.Failed) {
                    if (!follow.failed()) continue
                    _protectionLine.value = id to com.jarvis.client.net.Protected.Said(
                        "Lost track of the list (${describe(next.error)}). Refresh it in a moment.",
                        removing = false,
                    )
                    break
                }
                follow.answered()
                val still = com.jarvis.client.net.Protected.view((next as ApiResult.Ok).value)
                    .items.any { it.id == id }
                if (!still) {
                    _protectionLine.value = id to com.jarvis.client.net.Protected.Said(
                        com.jarvis.client.net.Protected.REMOVED, removing = false,
                    )
                    break
                }
            }
        }
        return true
    }


    // ------------------------------------------------------------ notes ----
    // The notes editor (2026-10-31, .dsh-scratch/NOTES-EDITOR-2026-10-31/
    // CONTRACT.md): the whole Obsidian vault, from this phone. The four routes
    // and their shapes are com.jarvis.client.net.Notes' - here are the two
    // reads it draws from and the ONE save, which raises the PC's existing
    // approval card. Nothing on this phone approves, and nothing is drawn
    // until the PC says what happened.

    private val _notesJob =
        MutableStateFlow<Pair<String, com.jarvis.client.net.Notes.Said>?>(null)

    /**
     * The note last asked to be saved (its vault path), and how that is going,
     * in the PC's own words - null until something is saved. The plate shows
     * it only for the note it is on ([Pair.first]), so a save followed while
     * the owner looks at another note cannot put its answer on the wrong one.
     */
    val notesJob: StateFlow<Pair<String, com.jarvis.client.net.Notes.Said>?> =
        _notesJob.asStateFlow()

    /** `GET /api/notes/list` - the vault's notes; never their text. */
    suspend fun notesList(query: String): ApiResult<JsonObject> = api.notesList(query)

    /** `GET /api/notes/read` - one note, and the sha256 an edit must start from. */
    suspend fun notesRead(path: String): ApiResult<JsonObject> = api.notesRead(path)

    /**
     * Save one note's text. The PC raises ONE `edit_vault_note` approval card
     * (tier `ask`, the owner's own card) and answers `waiting`; the file is
     * written only after that card is approved. A stale `expected_sha256`
     * answers `conflict` and writes nothing. This phone never approves the card
     * and never writes the file itself.
     *
     * Held on a stale or dropped link ([actionBlocker], rule 4): a card raised
     * from a queue nobody can trust is not a save anyone asked for. The job is
     * followed on the runtime's own scope, so leaving the screen does not lose
     * the answer, and [notesJob] never says "saved" before the PC does.
     *
     * @return true when the PC took the save request (waiting or already
     *   saved); false when it was refused before any card was raised, with the
     *   sentence in [notesJob].
     */
    suspend fun saveNote(path: String, text: String, expectedSha256: String): Boolean {
        actionBlocker()?.let {
            _notesJob.value = path to com.jarvis.client.net.Notes.Said(it, final = true, saved = false)
            return false
        }
        val first = when (val r = api.notesSave(path, text, expectedSha256)) {
            is ApiResult.Failed -> {
                val why = com.jarvis.client.net.Notes.failure(r.error) ?: describe(r.error)
                _notesJob.value = path to com.jarvis.client.net.Notes.Said(
                    why, final = true, saved = false,
                )
                return false
            }
            is ApiResult.Ok -> r.value
        }
        val said = com.jarvis.client.net.Notes.describe(first)
        _notesJob.value = path to said
        if (said.final) return said.saved
        val id = com.jarvis.client.net.Notes.jobId(first) ?: return true
        scope.launch {
            val started = SystemClock.elapsedRealtime()
            // Survives a dropped link and a failed poll or two - see JobFollow.
            val follow = com.jarvis.client.net.JobFollow()
            while (true) {
                delay(com.jarvis.client.net.Notes.POLL_MS)
                if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.Notes.GIVE_UP_MS) {
                    _notesJob.value = path to com.jarvis.client.net.Notes.Said(
                        com.jarvis.client.net.Notes.GAVE_UP, final = true, saved = false,
                    )
                    break
                }
                if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                val next = api.notesSaveStatus(id)
                if (next is ApiResult.Failed) {
                    if (!follow.failed()) continue
                    _notesJob.value = path to com.jarvis.client.net.Notes.Said(
                        "Lost track of it (${describe(next.error)}). Check the approval card " +
                            "on your PC and the note itself.",
                        final = true, saved = false,
                    )
                    break
                }
                follow.answered()
                val now = com.jarvis.client.net.Notes.describe((next as ApiResult.Ok).value)
                _notesJob.value = path to now
                if (now.final) break
            }
        }
        return true
    }

    private val _notesChange =
        MutableStateFlow<Pair<String, com.jarvis.client.net.Notes.Said>?>(null)

    /**
     * The note last asked to be renamed or moved (its path BEFORE the change),
     * and how that is going in the PC's own words. Its own flow, not [notesJob],
     * so a save line and a rename line can never overwrite each other.
     */
    val notesChange: StateFlow<Pair<String, com.jarvis.client.net.Notes.Said>?> =
        _notesChange.asStateFlow()

    /** Rename ONE note, keeping its links (section 170.10). The same rules as [saveNote]. */
    suspend fun renameNote(path: String, title: String): Boolean =
        changeNote(path) { api.notesRename(path, title) }

    /**
     * Move ONE note into a folder. [createFolder] is true only when the owner
     * ticked "create the folder"; the PC never makes one otherwise.
     */
    suspend fun moveNote(path: String, folder: String, createFolder: Boolean): Boolean =
        changeNote(path) { api.notesMove(path, folder, createFolder) }

    /**
     * Ask the PC for one rename/move and follow its ONE card, exactly as
     * [saveNote] follows a save: held on a stale link (rule 4), never
     * approved here, and never said to be done before the PC says so.
     */
    private suspend fun changeNote(
        path: String,
        ask: suspend () -> ApiResult<JsonObject>,
    ): Boolean {
        actionBlocker()?.let {
            _notesChange.value = path to com.jarvis.client.net.Notes.Said(it, final = true, saved = false)
            return false
        }
        val first = when (val r = ask()) {
            is ApiResult.Failed -> {
                val why = com.jarvis.client.net.Notes.failure(r.error) ?: describe(r.error)
                _notesChange.value = path to com.jarvis.client.net.Notes.Said(why, final = true, saved = false)
                return false
            }
            is ApiResult.Ok -> r.value
        }
        val said = com.jarvis.client.net.Notes.describeChange(first)
        _notesChange.value = path to said
        if (said.final) return said.saved
        val id = com.jarvis.client.net.Notes.jobId(first) ?: return true
        scope.launch {
            val started = SystemClock.elapsedRealtime()
            val follow = com.jarvis.client.net.JobFollow()
            while (true) {
                delay(com.jarvis.client.net.Notes.POLL_MS)
                if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.Notes.GIVE_UP_MS) {
                    _notesChange.value = path to com.jarvis.client.net.Notes.Said(
                        "Still waiting for your approval. " + com.jarvis.client.net.Approvals.WHERE +
                            " Nothing changes until you do.",
                        final = true, saved = false,
                    )
                    break
                }
                if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                val next = api.notesChangeStatus(id)
                if (next is ApiResult.Failed) {
                    if (!follow.failed()) continue
                    _notesChange.value = path to com.jarvis.client.net.Notes.Said(
                        "Lost track of it (${describe(next.error)}). Check the approval card " +
                            "on your PC and the note itself.",
                        final = true, saved = false,
                    )
                    break
                }
                follow.answered()
                val now = com.jarvis.client.net.Notes.describeChange((next as ApiResult.Ok).value)
                _notesChange.value = path to now
                if (now.final) break
            }
        }
        return true
    }

    // ------------------------------------------------------------ watch ----

    private val _watchTick = MutableStateFlow(0)

    /**
     * Goes up by one on every `finding` event, so the Watches plate on Mind
     * reads its two lists again - the desktop's Brain re-reads the same two
     * on that event (`brain.js`, `refreshes.finding`).
     */
    val watchTick: StateFlow<Int> = _watchTick.asStateFlow()

    /** `GET /api/watch` - see [com.jarvis.client.net.Watch]. */
    suspend fun watch(): ApiResult<JsonObject> = api.watch()

    /** `GET /api/watch/report` - a peek; it marks nothing read. */
    suspend fun watchReport(): ApiResult<JsonObject> = api.watchReport()

    /**
     * Watch a GitHub topic. Creating a watch is turning something ON, so it
     * is held while the link is down or stale ([actionBlocker], rule 4). If
     * the PC asks first, its card is answered like any other.
     *
     * @return whether the PC took it (added, or waiting for its card), and
     *   the sentence to show. Not taken leaves the form filled in.
     */
    suspend fun addWatch(
        name: String,
        query: String,
        minStars: String,
        language: String,
        notify: Boolean,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Watch.addBody(name, query, minStars, language, notify)
            ?: return false to "Type a name. Min stars, if you fill it in, must be a whole number."
        return when (val r = writeNoticingCards { api.watchAdd(body) }) {
            is ApiResult.Ok -> (r.value !is com.jarvis.client.net.DesktopWrite.Outcome.Refused) to
                com.jarvis.client.net.Watch.addSaid(name.trim(), r.value)
            is ApiResult.Failed -> false to ("Not added. " +
                (com.jarvis.client.net.Watch.failure(r.error) ?: describe(r.error)))
        }
    }

    /**
     * Forget a topic. Never held on a stale link: it only stops something,
     * the same rule as every OFF on this phone.
     */
    suspend fun removeWatch(name: String): String =
        when (val r = writeNoticingCards { api.watchRemove(name) }) {
            is ApiResult.Ok -> com.jarvis.client.net.Watch.removeSaid(name, r.value)
            is ApiResult.Failed -> "Not forgotten. " +
                (com.jarvis.client.net.Watch.failure(r.error) ?: describe(r.error))
        }

    /**
     * "Mark these read". Not held on a stale link, like the brief's own
     * mark-read ([markDigestSeen]) and like the desktop's: it approves and
     * starts nothing.
     */
    suspend fun markWatchSeen(): String =
        when (val r = writeNoticingCards { api.watchSeen() }) {
            is ApiResult.Ok -> com.jarvis.client.net.Watch.seenSaid(r.value)
            is ApiResult.Failed -> "Not marked read. " +
                (com.jarvis.client.net.Watch.failure(r.error) ?: describe(r.error))
        }

    // --------------------------------------------------- memory counts ----

    /** `GET /api/memory/status` - see [com.jarvis.client.net.MemoryCounts]. Read-only. */
    suspend fun memoryStatus(): ApiResult<JsonObject> =
        api.probe(com.jarvis.client.net.MemoryCounts.STATUS_PATH)

    /** Whether learning is on, off `GET /api/memory/facts?limit=1`. */
    suspend fun memoryLearning(): Boolean? =
        (api.probe(com.jarvis.client.net.MemoryCounts.LEARNING_PATH) as? ApiResult.Ok)
            ?.value?.let { com.jarvis.client.net.MemoryCounts.learning(it) }

    /**
     * The learning switch. ON is held on a stale link (rule 4) and raises an
     * approval card on the PC; OFF is never held - it only narrows what
     * Atlas does. @return the sentence to show under the switch.
     */
    suspend fun setLearning(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setLearning(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryCounts.learningSaid(on, r.value)
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * Read by every notification builder ([com.jarvis.client.service]) to
     * decide `.setLocalOnly(...)` - the cached last-known answer from the
     * PC ([ClientSettings.watchNotifications]), or false (stay on the phone
     * - the safe direction) if [settings] has not been set up yet, which a
     * notification built before [initialize] ever ran should not crash
     * over.
     */
    fun watchNotificationsAllowed(): Boolean =
        if (::settings.isInitialized) settings.watchNotifications.value else false

    /**
     * Is this phone's notification text redacted right now - App lock, "Hide
     * memory lists and chat history", or no secure lock screen? One answer for
     * a notifier that is not built from [JarvisRuntime]'s own paths (the link
     * service's live chip). Redacts - true - until [settings] has been set up,
     * the safe direction, as [notificationsLocked] does with no context.
     */
    fun notificationsLockedNow(): Boolean =
        if (::settings.isInitialized) notificationsLocked(settings.security.value) else true

    // -------------------------------------------- smartwatch notifications ----
    // docs/JARVIS-API.md; see [com.jarvis.client.net.WatchNotify] and
    // ui/screens/WatchNotifyPlate.kt. OFF by default, ON is one approval
    // card. Every successful read or write updates [ClientSettings]'s cache,
    // which the notification builders read - the only reason this route is
    // read at all off the settings screen.

    /**
     * `GET /api/notifications/watch`. Updates the cache on success; leaves
     * it alone on failure (a stale cache is never worse than no cache, and
     * an app briefly offline should not flip every notification local
     * again).
     */
    suspend fun watchNotifySettings(): ApiResult<JsonObject> {
        val r = api.watchNotifySettings()
        if (r is ApiResult.Ok) {
            com.jarvis.client.net.WatchNotify.enabled(r.value)?.let { settings.setWatchNotifications(it) }
        }
        return r
    }

    /**
     * The switch. ON is held on a stale link (rule 4) and raises an
     * approval card on the PC; OFF is never held. @return the sentence to
     * show under the switch.
     */
    suspend fun setWatchNotify(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setWatchNotify(on) }) {
            is ApiResult.Ok -> {
                // Only a real Done (not Waiting) means the PC actually
                // changed it - an ON that is still waiting for its card
                // must not flip the cache early.
                if (r.value is com.jarvis.client.net.DesktopWrite.Outcome.Done) {
                    settings.setWatchNotifications(on)
                }
                com.jarvis.client.net.WatchNotify.said(on, r.value)
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    // ----------------------------------- picture mode for the screen ----
    // docs/JARVIS-API.md section 96.1; see [com.jarvis.client.net.ScreenPicture]
    // and ui/screens/ScreenPicturePlate.kt. OFF by default, ON is one approval
    // card on the PC. Nothing is cached on this phone: the PC decides, and the
    // phone only shows what the PC says (never a guessed speed).

    /** `GET /api/screen/picture`. */
    suspend fun screenPictureSettings(): ApiResult<JsonObject> = api.screenPictureSettings()

    /**
     * The switch. ON is held on a stale link (rule 4) and raises an approval
     * card on the PC; OFF is never held. @return the sentence to show under
     * the switch.
     */
    suspend fun setScreenPicture(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setScreenPicture(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.ScreenPicture.said(on, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.ScreenPicture.missing(r.error)) {
                    com.jarvis.client.net.ScreenPicture.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ----------------------------------- the headless browser (Obscura) ----
    // docs/JARVIS-API.md section 97; see [com.jarvis.client.net.BrowserEngine]
    // and ui/screens/BrowserEnginePlate.kt. OFF by default, ON is one approval
    // card on the PC. Nothing is cached on this phone: the PC decides, and the
    // phone only shows what the PC says. It never runs a browser.

    /** `GET /api/browser/engine`. */
    suspend fun browserEngineSettings(): ApiResult<JsonObject> = api.browserEngineSettings()

    /**
     * The switch. ON is held on a stale link (rule 4) and raises an approval
     * card on the PC; OFF is never held. @return the sentence to show under
     * the switch.
     */
    suspend fun setBrowserEngine(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setBrowserEngine(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.BrowserEngine.said(on, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.BrowserEngine.missing(r.error)) {
                    com.jarvis.client.net.BrowserEngine.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * Which browser Atlas uses by default: "auto", "visible" or "headless".
     * No approval card (both browsers still ask on every plan), but held on a
     * stale link like every change sent to the PC ([actionBlocker], rule 4).
     */
    suspend fun setBrowserEngineMode(mode: String): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.BrowserEngine.modeBody(mode)
            ?: return "That is not one of the three choices."
        return when (val r = writeNoticingCards { api.setBrowserEngineMode(body) }) {
            is ApiResult.Ok -> com.jarvis.client.net.BrowserEngine.saidMode(r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.BrowserEngine.missing(r.error)) {
                    com.jarvis.client.net.BrowserEngine.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /**
     * Ad and tracker blocking, on the same route. [body] is from
     * [com.jarvis.client.net.BrowserEngine]; a change that stops blocking
     * ([loosens]) waits for a fresh link (rule 4), blocking again never does.
     * @return what to say if it did not work, or null.
     */
    suspend fun setAdBlocking(body: String, loosens: Boolean): String? {
        if (loosens) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setBrowserEngineMode(body) }) {
            is ApiResult.Ok -> (r.value as? com.jarvis.client.net.DesktopWrite.Outcome.Refused)?.let { "Not changed. ${it.why}" }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    // ---------------------- the data and maths sandbox ----------------------
    // LM-1C, 2026-10-18; backend/jarvis_sandbox_exec.py and the drop-in folder
    // plugins/ready/sandbox/. This phone only shows what the PC says and asks
    // it to change: it never runs a script and never sees a file or a piece of
    // data. ON is the normal approval card on the PC; OFF is instant.

    /** `GET /api/sandbox`. */
    suspend fun sandboxExecSettings(): ApiResult<JsonObject> = api.sandboxExecSettings()

    /**
     * The switch. ON is held on a stale link (rule 4) and raises an approval
     * card on the PC; OFF is never held. @return the sentence to show under
     * the switch.
     */
    suspend fun setSandboxExec(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setSandboxExec(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.SandboxExec.said(on, r.value)
            is ApiResult.Failed ->
                if (com.jarvis.client.net.SandboxExec.missing(r.error)) {
                    com.jarvis.client.net.SandboxExec.MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    // ---------------------- how long the hand-off stays on offer ----------
    // The owner's decision of 2026-10-08 ("make this a setting for both options
    // with 1 as the default"); backend/jarvis_handoff_mode.py; see
    // [com.jarvis.client.net.Handoff]. This phone shows what the PC says and
    // sends one word: "Stop early" (the default) ends the offer after about a
    // minute and the PC says which window it is stuck on, or "Keep offering it"
    // keeps it for the full 15 minutes. Choosing the second is a loosening, so
    // it raises ONE approval card on the PC with Windows Hello; choosing the
    // first is instant, from either app.

    /** `GET /api/chatbot/handoff_mode`. */
    suspend fun handoffModeSettings(): ApiResult<JsonObject> = api.handoffModeSettings()

    /** `GET /api/tutor-settings`: the Teaching choices ([com.jarvis.client.net.TutorSettings]). */
    suspend fun tutorSettings(): ApiResult<JsonObject> = api.tutorSettings()

    /** `GET /api/coaching`: the push dial and the pause ([com.jarvis.client.net.Coaching]). */
    suspend fun coaching(): ApiResult<JsonObject> = api.coaching()

    /**
     * ONE coaching change - a body [com.jarvis.client.net.Coaching] made (a dial
     * position, a pause or the end of one). No approval card (it only quiets or
     * keeps the owner's own habit and goal nudges), but held on a stale link
     * like every change sent to the PC ([actionBlocker], rule 4).
     * @return the sentence to show under the control.
     */
    suspend fun setCoaching(body: String?): String {
        actionBlocker()?.let { return it }
        if (body == null) return "That is not one of the choices."
        return when (val r = api.setCoaching(body)) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused -> "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done ->
                    o.said ?: com.jarvis.client.net.Coaching.DONE
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    o.said ?: com.jarvis.client.net.Coaching.DONE
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * ONE Teaching choice. No approval card (it only paces a lesson), but held on a
     * stale link like every change sent to the PC ([actionBlocker], rule 4).
     * @return the sentence to show under the choices.
     */
    suspend fun setTutorSetting(
        view: com.jarvis.client.net.TutorSettings.View,
        key: String,
        value: String,
    ): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.TutorSettings.body(view, key, value)
            ?: return "That is not one of the choices."
        return when (val r = api.setTutorSettings(body)) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused -> "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done ->
                    o.said ?: com.jarvis.client.net.TutorSettings.DONE
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    o.said ?: com.jarvis.client.net.TutorSettings.DONE
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    private val _chatTools = MutableStateFlow(com.jarvis.client.net.ChatTools.NONE)

    /** The quiet chat tools the PC says to show ([com.jarvis.client.net.ChatTools]). */
    val chatTools: StateFlow<com.jarvis.client.net.ChatTools> = _chatTools.asStateFlow()

    /** Read the switches again. A read that fails leaves them as they were. */
    suspend fun refreshChatTools() {
        val r = api.answerButtonsSettings()
        if (r is ApiResult.Ok) _chatTools.value = com.jarvis.client.net.ChatTools.from(r.value)
    }

    /** One follow-up's words, sent as the owner's next message. It never cuts an
     *  answer off, and approves nothing: what it leads to raises its own card. */
    fun sayFollowUp(words: String) {
        if (chat.streaming.value) {
            setNotice(com.jarvis.client.net.ChatTools.WAIT)
            return
        }
        chat.keepThisChat()
        scope.launch { chat.pickAnswerButton(words) }
    }

    /**
     * "Side chat from here": the chat Home is in, copied up to [answer] into a
     * new chat ([forkChat]) which Home then carries on. The original is not
     * touched. Says how it went in Home's notice line.
     */
    fun sideChatFrom(answer: String) {
        scope.launch {
            val words = com.jarvis.client.net.ChatTools
            if (chat.streaming.value) return@launch setNotice(words.WAIT)
            val kept = api.historyConversation(chat.conversationIdNow())
            val chatLog = (kept as? ApiResult.Ok)?.let { com.jarvis.client.net.ChatLog.transcript(it.value) }
            val upto = chatLog?.let { words.turnOf(it.turns, answer) }
            if (chatLog == null || upto == null) return@launch setNotice(words.SIDE_NOT_KEPT)
            val made = forkChat(chatLog.id, upto)
            val id = made.id
            if (!made.ok || id == null) return@launch setNotice(made.said)
            setNotice(continueChat(id) ?: words.SIDE_MADE)
        }
    }

    /** `GET /api/answer-buttons`: the answer button choices ([com.jarvis.client.net.AnswerButtonsSettings]). */
    suspend fun answerButtonsSettings(): ApiResult<JsonObject> = api.answerButtonsSettings()

    /** `GET /api/needs-input`: the chats Atlas is waiting on ([com.jarvis.client.net.NeedsInput]). */
    suspend fun needsInput(): ApiResult<JsonObject> = api.needsInput()

    /** `GET /api/outside-log`: what left the PC ([com.jarvis.client.net.OutsideLog]). */
    suspend fun outsideLog(): ApiResult<JsonObject> = api.outsideLog()

    /**
     * ONE answer button choice. No approval card (a button only types an answer), but held on a
     * stale link like every change sent to the PC ([actionBlocker], rule 4).
     * @return the sentence to show under the choices.
     */
    suspend fun setAnswerButtonsSetting(
        view: com.jarvis.client.net.AnswerButtonsSettings.View,
        key: String,
        value: String,
    ): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.AnswerButtonsSettings.body(view, key, value)
            ?: return "That is not one of the choices."
        return when (val r = api.setAnswerButtonsSettings(body)) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused -> "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done ->
                    o.said ?: com.jarvis.client.net.AnswerButtonsSettings.DONE
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    o.said ?: com.jarvis.client.net.AnswerButtonsSettings.DONE
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * The choice. "Keep offering it" is held on a stale link (rule 4) and
     * raises an approval card on the PC; "Stop early" is NEVER held - it only
     * makes Atlas do less (@return the sentence to show under the choices).
     */
    suspend fun setHandoffMode(mode: String): String {
        val body = com.jarvis.client.net.HandoffMode.body(mode)
            ?: return "That is not one of the two choices."
        if (mode != com.jarvis.client.net.HandoffMode.STOP_EARLY) {
            actionBlocker()?.let { return it }
        }
        return when (val r = writeNoticingCards { api.setHandoffMode(body) }) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused ->
                    "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done -> o.said
                    ?: com.jarvis.client.net.HandoffMode.OFF_NOW
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    com.jarvis.client.net.HandoffMode.WAITING_LINE
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    // --------------- what a captcha does about its browser window ---------
    // The owner's decision of 2026-10-09 ("1 by default with the option for 2
    // in the settings of Atlas"); backend/jarvis_handoff_front.py; see
    // [com.jarvis.client.net.HandoffFront]. This phone shows what the PC says
    // and sends one word: "Leave it where it is" (the default) touches no
    // window at all, while "Bring it to the front" raises and activates that
    // one stuck window. Choosing the second is a loosening, so it raises ONE
    // approval card on the PC with Windows Hello; choosing the first is
    // instant, from either app.

    /** `GET /api/chatbot/handoff_front`. */
    suspend fun handoffFrontSettings(): ApiResult<JsonObject> = api.handoffFrontSettings()

    /**
     * The choice. "Bring it to the front" is held on a stale link (rule 4) and
     * raises an approval card on the PC; "Leave it where it is" is NEVER held -
     * it only makes Atlas do less (@return the sentence to show under the
     * choices).
     */
    suspend fun setHandoffFront(mode: String): String {
        val body = com.jarvis.client.net.HandoffFront.body(mode)
            ?: return "That is not one of the two choices."
        if (mode != com.jarvis.client.net.HandoffFront.LEAVE_IN_PLACE) {
            actionBlocker()?.let { return it }
        }
        return when (val r = writeNoticingCards { api.setHandoffFront(body) }) {
            is ApiResult.Ok -> when (val o = r.value) {
                is com.jarvis.client.net.DesktopWrite.Outcome.Refused ->
                    "Not changed. " + o.why
                is com.jarvis.client.net.DesktopWrite.Outcome.Done -> o.said
                    ?: com.jarvis.client.net.HandoffFront.OFF_NOW
                is com.jarvis.client.net.DesktopWrite.Outcome.Waiting ->
                    com.jarvis.client.net.HandoffFront.WAITING_LINE
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    /**
     * Read by [com.jarvis.client.service.PhoneNotificationListenerService]
     * to decide whether to store anything at all - the cached last-known
     * answer from the PC ([ClientSettings.phoneNotifications]), or false
     * (read nothing - the safe direction) if [settings] has not been set
     * up yet.
     */
    fun phoneNotificationsAllowed(): Boolean =
        if (::settings.isInitialized) settings.phoneNotifications.value else false

    @Volatile private var phoneNotificationsCheckedAt = 0L

    /**
     * Called by the listener for a notification that passed every gate:
     * asks the PC for the switch again first (at most once every
     * [PHONE_NOTIFICATIONS_RECHECK_MS]), then runs [store] only if it is
     * still on. So turning it off on the PC stops capture at the next
     * notification, not only once this phone's settings page is opened
     * (audit 06-decisions V3). With no link the last answer stands, as
     * [phoneNotificationsSettings] already says.
     */
    fun storeIfPhoneNotificationsStillOn(store: () -> Unit) {
        if (!started) return
        scope.launch {
            val now = System.currentTimeMillis()
            if (isPaired() && now - phoneNotificationsCheckedAt >= PHONE_NOTIFICATIONS_RECHECK_MS) {
                phoneNotificationsCheckedAt = now
                runCatching { phoneNotificationsSettings() }
            }
            if (phoneNotificationsAllowed()) kotlinx.coroutines.withContext(Dispatchers.IO) {
                store()
                // The switch can go off between the check above and the write
                // landing: the switch-off clear may already have run, and this
                // row would then stay behind. Look again after writing, and
                // clear if it is off now (bug audit 2026-09-29).
                if (!phoneNotificationsAllowed()) {
                    appContext?.let { ctx ->
                        runCatching { com.jarvis.client.data.CapturedNotifications(ctx).clear() }
                    }
                }
            }
        }
    }

    // -------------------------------------------- reading phone notifications ----
    // docs/JARVIS-API.md §61; see [com.jarvis.client.net.PhoneNotifications]
    // and ui/screens/PhoneNotificationsPlate.kt. OFF by default, ON is one
    // approval card. Every successful read or write updates
    // [ClientSettings]'s cache, which the listener service reads - the only
    // reason this route is read at all off the settings screen.

    // -------------------------------------------------- pairing and devices ----
    // docs/PAIRING-DESIGN.md: QR-code pairing (net/Pairing.kt,
    // net/PairingFlow.kt) and Settings -> Devices (net/Devices.kt,
    // ui/screens/DevicesPlate.kt).

    /**
     * The one pairing attempt, for the whole process - so turning the phone
     * does not drop it. Its secrets live in memory only (never saved state).
     */
    val pairing: com.jarvis.client.net.PairingFlow by lazy {
        com.jarvis.client.net.PairingFlow(
            scope = scope,
            transport = object : com.jarvis.client.net.PairTransport {
                override suspend fun post(base: String, path: String, json: String) = api.pairPost(base, path, json)
            },
            wordList = { appContext?.let { com.jarvis.client.data.PairWords.load(it) } },
        )
    }

    /**
     * Tells the PC how full this phone's battery is (battery both ways,
     * 2026-12-12): a whole number and charging or not, nothing else. Quiet on
     * every failure - an unreachable PC, or the owner having switched
     * "Tell this PC how full its battery is" off for this phone (the PC answers
     * 423) - because a battery report is never worth a notice.
     */
    suspend fun reportBattery(context: android.content.Context) {
        if (!isPaired()) return
        val bm = context.getSystemService(android.os.BatteryManager::class.java) ?: return
        val pct = runCatching { bm.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY) }
            .getOrNull()?.takeIf { it in 0..100 } ?: return
        val charging = runCatching { bm.isCharging }.getOrNull() ?: false
        api.devicesPost(
            com.jarvis.client.net.Devices.BATTERY_PATH,
            com.jarvis.client.net.Devices.batteryBody(pct, charging),
        )
    }

    /**
     * The one-button clipboard push, phone to PC (2026-12-12): sends [text]
     * ONLY because the owner pressed the button, to a holding slot on the PC.
     * Nothing is written to the PC's clipboard until a person presses Copy
     * there. @return the sentence to show.
     */
    suspend fun pushClipboard(text: String?): String {
        com.jarvis.client.net.Devices.clipProblem(text)?.let { return it }
        return when (val r = api.devicesPost(
            com.jarvis.client.net.Devices.CLIP_PUSH_PATH,
            com.jarvis.client.net.Devices.clipPushBody(text.orEmpty()),
        )) {
            is ApiResult.Ok -> com.jarvis.client.net.Devices.clipPushSaid(r.value.first, r.value.second)
            is ApiResult.Failed -> "Not sent. " + describe(r.error)
        }
    }

    /** What the PC is holding for this phone (text), or null. A read; never copies anything. */
    suspend fun clipInbox(): String? =
        (api.probe(com.jarvis.client.net.Devices.CLIP_INBOX_PATH) as? ApiResult.Ok)
            ?.let { com.jarvis.client.net.Devices.clipInbox(it.value) }

    /** Forgets what the PC held for this phone (after it was copied or dismissed). */
    suspend fun clearClipInbox() {
        api.devicesPost(
            com.jarvis.client.net.Devices.CLIP_CLEAR_PATH,
            com.jarvis.client.net.Devices.CLIP_CLEAR_BODY,
        )
    }

    /**
     * How full the PC's battery is, in words, or null when it could not be
     * read (including the owner having switched it off for this phone). A read.
     */
    suspend fun pcBatteryLine(): String? =
        (api.probe(com.jarvis.client.net.Devices.PC_BATTERY_PATH) as? ApiResult.Ok)
            ?.let { com.jarvis.client.net.Devices.pcBatteryLine(it.value) }

    /** `GET /api/devices`. A read: not held on a stale link. */
    suspend fun devices(): ApiResult<JsonObject> = api.devices()

    /**
     * Remove ONE device (design §6.4). Immediate and never held on a stale
     * link: it only takes access away, like Forget. @return the sentence to
     * show, and whether the device removed was this phone itself.
     */
    suspend fun removeDevice(device: com.jarvis.client.net.Devices.Device): Pair<String, Boolean> =
        when (val r = api.devicesPost(com.jarvis.client.net.Devices.REMOVE_PATH, com.jarvis.client.net.Devices.removeBody(device.id))) {
            is ApiResult.Ok -> {
                val (code, body) = r.value
                val self = code == 200 && (com.jarvis.client.net.Devices.removedThisPhone(body) || device.thisDevice)
                com.jarvis.client.net.Devices.removeSaid(code, body, device.name) to self
            }
            is ApiResult.Failed -> ("Not removed. " + describe(r.error)) to false
        }

    /**
     * The clean-up's dry run ([com.jarvis.client.net.DeviceCleanup]): what the
     * PC WOULD remove. A read - no card, no write - so never held. Returns the
     * plan, or the sentence that says why there is none.
     */
    suspend fun deviceCleanupPlan(): Pair<com.jarvis.client.net.DeviceCleanup.Plan?, String?> =
        when (val r = api.devicesPost(com.jarvis.client.net.DeviceCleanup.PATH, com.jarvis.client.net.DeviceCleanup.DRY_BODY)) {
            is ApiResult.Ok -> {
                val (code, body) = r.value
                val plan = if (code == 200) com.jarvis.client.net.DeviceCleanup.plan(body) else null
                plan to (if (plan != null) null else com.jarvis.client.net.DeviceCleanup.applied(code, body))
            }
            is ApiResult.Failed -> null to describe(r.error)
        }

    /**
     * The clean-up's confirm: the PC raises its ONE `devices_cleanup` card and
     * removes nothing before the yes. Held on a stale link (rule 4), the same
     * as the desktop's confirm. @return the sentence to show.
     */
    suspend fun deviceCleanupApply(): String {
        actionBlocker()?.let { return it }
        return when (val r = api.devicesPost(com.jarvis.client.net.DeviceCleanup.PATH, com.jarvis.client.net.DeviceCleanup.RUN_BODY)) {
            is ApiResult.Ok -> {
                if (r.value.first == 202) refreshPending()
                com.jarvis.client.net.DeviceCleanup.applied(r.value.first, r.value.second)
            }
            is ApiResult.Failed -> "Nothing was removed. " + describe(r.error)
        }
    }

    /**
     * M10: "Unpair & clear the token" in Settings -> Devices. Reuses the
     * EXISTING `/api/devices/remove` route (the PC's device list is the
     * revoke/rotation surface - no backend route was added), then clears the
     * local Keystore token, the saved address and the event stream.
     *
     * Order matters in the safe direction: the PC is asked FIRST (only while
     * this phone still has its key to authenticate with), and the local secret
     * is cleared afterwards whatever the PC answered. A PC that cannot be
     * reached leaves the token cleared locally and says so; it can still be
     * removed from the PC's own Settings, Devices list.
     *
     * @return the sentence to show and to keep in [notice].
     */
    suspend fun unpairAndClearToken(): String {
        val token = tokens.token()
        val id = com.jarvis.client.net.DeviceKey.idOf(token)
        var removedOnPc = false
        if (id != null) {
            val r = api.devicesPost(
                com.jarvis.client.net.Devices.REMOVE_PATH,
                com.jarvis.client.net.Devices.removeBody(id),
            )
            removedOnPc = r is ApiResult.Ok && r.value.first == 200
        }
        stopStream()
        tokens.clear()
        // Another PC's reminders must not go on ringing here.
        appContext?.let { runCatching { com.jarvis.client.service.PhoneAlarms.clear(it) } }
        // Nor may chats, reminders and messages waiting for it go to another one.
        phoneSync.clear()
        pcWait.clear()
        // And nothing copied from it stays behind: its "Coming up" list and facts.
        appContext?.let { app ->
            runCatching { com.jarvis.client.data.UpcomingCache.clear(app) }
            runCatching { com.jarvis.client.localai.KeyFactsStore(app).clear() }
        }
        settings.setHost("")
        settings.clearResumePoint()
        com.jarvis.client.net.KeyRefusal.clear()
        _pending.value = emptyList()
        phoneOlderByHello = false
        phoneOlderByCard = false
        pcOlder = false
        _versionNotice.value = null
        appContext?.let { com.jarvis.client.service.EventService.stop(it) }
        val said = com.jarvis.client.net.Devices.unpairSaid(removedOnPc)
        _notice.value = said
        _unpaired.value = _unpaired.value + 1
        return said
    }

    /** "Retire for other devices" - stricter, so immediate (design §6.4). @return the sentence to show. */
    suspend fun retireSharedKey(): String =
        when (val r = api.devicesPost(com.jarvis.client.net.Devices.SHARED_PATH, com.jarvis.client.net.Devices.RETIRE_BODY)) {
            is ApiResult.Ok -> com.jarvis.client.net.Devices.retireSaid(r.value.first, r.value.second)
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }

    /**
     * Name ONE device (docs/MULTI-DEVICE-DESIGN.md, the first slice): the
     * owner's own name for a device he already paired, kept beside its key on
     * the PC. Immediate and never held on a stale link, like Remove - a label
     * grants nothing and revokes nothing. An empty [label] clears it, and the
     * device goes back to the name it gave itself at pairing.
     *
     * A label the PC could never accept is refused here first, in the PC's own
     * words, so it never makes the round trip. @return the sentence to show.
     */
    suspend fun renameDevice(device: com.jarvis.client.net.Devices.Device, label: String): String {
        val problem = com.jarvis.client.net.Devices.labelProblem(label)
        if (problem != null) return problem
        return when (val r = api.devicesPost(com.jarvis.client.net.Devices.LABEL_PATH,
            com.jarvis.client.net.Devices.labelBody(device.id, label))) {
            is ApiResult.Ok -> com.jarvis.client.net.Devices.labelSaid(
                r.value.first, r.value.second, device.displayName)
            is ApiResult.Failed -> "Not named. " + describe(r.error)
        }
    }

    // ------------------------------------------------ signed approvals ----
    // docs/PAIRING-DESIGN.md §11; the words and rules are in [SignedApproval].

    /** What this phone knows about its signed approvals. [device] is this phone's id on the PC. */
    data class SignedApprovalRead(val state: SignedApproval.State, val device: String?)

    /**
     * Reads `GET /api/devices` and this phone's Keystore, fresh, or null
     * when the PC could not be read (then an approval takes today's way and
     * the PC says `no_approval_key` if it needed one). A read: not held on a
     * stale link.
     */
    suspend fun signedApprovalRead(): SignedApprovalRead? {
        val r = api.devices()
        if (r !is ApiResult.Ok) return null
        val view = com.jarvis.client.net.Devices.parse(r.value)
        val mine = view.devices.firstOrNull { it.thisDevice }
        return SignedApprovalRead(
            state = SignedApproval.stateOf(view.usesOwnKey, mine?.approvalKey, approvalKeyLocal()),
            device = view.you?.takeIf { view.usesOwnKey },
        )
    }

    // ── The connect card (2026-12-23) ────────────────────────────────────

    /** The PC's waiting connect cards; empty when there is none or it cannot be asked. */
    suspend fun connectCards(): List<com.jarvis.client.net.ConnectAccount.Card> {
        if (actionBlocker() != null) return emptyList()
        val r = api.connectCards()
        return if (r is ApiResult.Ok) com.jarvis.client.net.ConnectAccount.cards(r.value) else emptyList()
    }

    /** A nonce for signing [card], or the sentence saying why not. Held on a stale link. */
    suspend fun connectChallenge(
        card: com.jarvis.client.net.ConnectAccount.Card,
    ): Pair<SignedApproval.ChallengeAnswer.Got?, String> {
        actionBlocker()?.let { return null to it }
        val post = api.connectPost(
            com.jarvis.client.net.ConnectAccount.CHALLENGE_PATH,
            com.jarvis.client.net.ConnectAccount.cardIdBody(card.id),
        )
        if (post !is ApiResult.Ok) return null to describe((post as ApiResult.Failed).error)
        val (code, body) = post.value
        return when (val answer = SignedApproval.challengeAnswer(code, body)) {
            is SignedApproval.ChallengeAnswer.Got ->
                if (answer.wordsSha256.equals(card.wordsSha256(), ignoreCase = true)) answer to ""
                else null to SignedApproval.CARD_CHANGED
            SignedApproval.ChallengeAnswer.NoApprovalKey -> null to SignedApproval.OFFER_WORDS
            SignedApproval.ChallengeAnswer.CardGone -> null to "That card is no longer waiting. Ask again."
            is SignedApproval.ChallengeAnswer.Refused -> null to answer.words
        }
    }

    /**
     * Sends one signed card. @return the PC's sentence, and whether the card is
     * spent (the PC spends it before it writes anything). Nothing typed is
     * logged or kept here.
     */
    suspend fun connectSave(
        card: com.jarvis.client.net.ConnectAccount.Card,
        typed: Map<String, String>,
        signature: SignedApproval.Signature,
    ): Pair<String, Boolean> {
        actionBlocker()?.let { return it to false }
        val post = api.connectPost(
            com.jarvis.client.net.ConnectAccount.SAVE_PATH,
            com.jarvis.client.net.ConnectAccount.saveBody(card, typed, signature),
        )
        if (post !is ApiResult.Ok) return describe((post as ApiResult.Failed).error) to false
        val (code, body) = post.value
        return com.jarvis.client.net.ConnectAccount.saveWords(code, body) to (code == 200)
    }

    /** Says no to one card. Never held: it only drops. */
    suspend fun connectCancel(card: com.jarvis.client.net.ConnectAccount.Card) {
        api.connectPost(
            com.jarvis.client.net.ConnectAccount.CANCEL_PATH,
            com.jarvis.client.net.ConnectAccount.cardIdBody(card.id),
        )
    }

    /** What the Keystore holds, read off the main thread. */
    suspend fun approvalKeyLocal(): SignedApproval.Local =
        kotlinx.coroutines.withContext(Dispatchers.IO) { com.jarvis.client.platform.ApprovalKey.state() }

    /**
     * Step one of a signed approval: asks the PC for a nonce and checks that the
     * card it means is the card this phone showed. Null after putting the reason
     * in the notice.
     */
    suspend fun beginSignedApproval(item: PendingItem): SignedApproval.ChallengeAnswer.Got? {
        decisionBlocker(item, approve = true)?.let {
            _notice.value = it
            return null
        }
        val post = api.approvalPost(SignedApproval.CHALLENGE_PATH, SignedApproval.challengeBody(item.id))
        if (post !is ApiResult.Ok) {
            _notice.value = describe((post as ApiResult.Failed).error)
            return null
        }
        val (code, body) = post.value
        when (val answer = SignedApproval.challengeAnswer(code, body)) {
            is SignedApproval.ChallengeAnswer.Got -> {
                if (SignedApproval.wordsMatch(item, answer.wordsSha256)) return answer
                _notice.value = SignedApproval.CARD_CHANGED
                refreshPending()
            }
            SignedApproval.ChallengeAnswer.NoApprovalKey -> _notice.value = SignedApproval.OFFER_WORDS
            SignedApproval.ChallengeAnswer.CardGone -> {
                _notice.value = "That request is no longer pending."
                refreshPending()
            }
            is SignedApproval.ChallengeAnswer.Refused -> _notice.value = answer.words
        }
        return null
    }

    /**
     * "Turn on signed approvals": makes the key on this phone and sends its
     * public half; the PC then raises ONE card (Windows Hello). Held on a
     * stale link, like every loosening. @return the sentence to show.
     */
    suspend fun turnOnSignedApprovals(): String {
        actionBlocker()?.let { return it }
        val context = appContext ?: return SignedApproval.KEY_NOT_MADE
        val der = try {
            kotlinx.coroutines.withContext(Dispatchers.IO) { com.jarvis.client.platform.ApprovalKey.create(context) }
        } catch (e: Exception) {
            return SignedApproval.KEY_NOT_MADE
        }
        val wordsList = com.jarvis.client.data.PairWords.load(context)
        val words = if (wordsList != null && wordsList.size >= 1296) {
            SignedApproval.wordsForSpki(der, wordsList)
        } else null
        return when (val r = api.approvalPost(SignedApproval.KEY_PATH, SignedApproval.registerBody(der))) {
            is ApiResult.Ok -> {
                val (ok, text) = SignedApproval.registerAnswer(r.value.first, r.value.second, words)
                if (!ok) com.jarvis.client.platform.ApprovalKey.delete()
                text
            }
            is ApiResult.Failed -> {
                com.jarvis.client.platform.ApprovalKey.delete()
                "Not turned on. " + describe(r.error)
            }
        }
    }

    /**
     * "Turn off": deletes this phone's key, so risky approvals from this
     * phone are held until it is turned on again. The PC still lists the
     * phone until it is removed there, and the sentence says so.
     */
    suspend fun turnOffSignedApprovals(): String {
        kotlinx.coroutines.withContext(Dispatchers.IO) { com.jarvis.client.platform.ApprovalKey.delete() }
        return SignedApproval.TURNED_OFF
    }

    /**
     * `GET /api/notifications/phone`. Updates the cache on success; leaves
     * it alone on failure (a stale cache is never worse than no cache, and
     * an app briefly offline should not stop reading notifications it was
     * already allowed to read).
     */
    suspend fun phoneNotificationsSettings(): ApiResult<JsonObject> {
        val r = api.phoneNotificationsSettings()
        if (r is ApiResult.Ok) {
            com.jarvis.client.net.PhoneNotifications.enabled(r.value)?.let { settings.setPhoneNotifications(it) }
        }
        return r
    }

    /**
     * The switch. ON is held on a stale link (rule 4) and raises an
     * approval card on the PC; OFF is never held. @return the sentence to
     * show under the switch.
     */
    suspend fun setPhoneNotifications(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setPhoneNotifications(on) }) {
            is ApiResult.Ok -> {
                // Only a real Done (not Waiting) means the PC actually
                // changed it - an ON that is still waiting for its card
                // must not flip the cache early.
                if (r.value is com.jarvis.client.net.DesktopWrite.Outcome.Done) {
                    settings.setPhoneNotifications(on)
                }
                com.jarvis.client.net.PhoneNotifications.said(on, r.value)
            }
            is ApiResult.Failed -> "Not changed. " + describe(r.error)
        }
    }

    // ----------------------------------------------- automatic learning ----
    // docs/JARVIS-API.md section 19 (2026-09-24) - see
    // [com.jarvis.client.net.AutoLearn] and ui/screens/AutoLearnPlate.kt.
    // The phone reads the list from the PC and keeps none of it.

    private val _autoTick = MutableStateFlow(0)

    /**
     * Goes up by one on every `memory_saved` event, so Mind's "Saved
     * automatically" list reads itself again - the event carries ids only.
     */
    val autoTick: StateFlow<Int> = _autoTick.asStateFlow()

    private val _autoRemembered = MutableStateFlow(0)

    /**
     * How many facts the PC has saved automatically since the owner last
     * looked, for Mind's quiet "Atlas remembered N things" line. A count,
     * never the words: no fact's text reaches a notification or this line.
     */
    val autoRemembered: StateFlow<Int> = _autoRemembered.asStateFlow()

    /** The ids already counted, so an event heard twice is not counted twice. */
    private var autoSeenIds: List<Long> = emptyList()

    private val _autoRememberedIds = MutableStateFlow<List<Long>>(emptyList())

    /**
     * Which facts [autoRemembered] counts, by id - what the line opens
     * (the owner's decision, 2026-09-25): their words are read from the PC
     * only then ([memoryUsed]). Ids only, never the words.
     */
    val autoRememberedIds: StateFlow<List<Long>> = _autoRememberedIds.asStateFlow()

    /** The owner opened the list: the line has said its piece. */
    fun clearAutoRemembered() {
        _autoRemembered.value = 0
        _autoRememberedIds.value = emptyList()
    }

    private fun onMemorySaved(data: kotlinx.serialization.json.JsonElement?, replayed: Boolean = false) {
        val ids = com.jarvis.client.net.AutoLearn.savedIds(data)
        val fresh = synchronized(this) {
            val (added, seen) = com.jarvis.client.net.AutoLearn.fresh(autoSeenIds, ids)
            autoSeenIds = seen
            added
        }
        if (fresh.isNotEmpty()) {
            _autoRemembered.update { it + fresh.size }
            _autoRememberedIds.update { (it + fresh).takeLast(com.jarvis.client.net.MemoryUsed.MAX) }
            // The animal's small nod - never while App lock or "Hide memory
            // lists and chat history" is on (the owner's rule, 2026-09-28),
            // and never for a replayed event.
            val security = settings.security.value
            com.jarvis.client.face.AnimalNow.factSavedIf(security.appLock, security.privateLists, replayed)
        }
        _autoTick.update { it + 1 }
    }

    // --------------------------------- "Used in this answer" (2026-09-25) ----
    // See [com.jarvis.client.net.MemoryUsed]: the words of the few facts an
    // answer used, or that were just saved, read by id when the owner opens
    // the line. Forget beside each is [forgetAutoFact] - one fact, asked
    // first, held on a stale link.

    /** `GET /api/memory/used?ids=` - a read: never held. */
    suspend fun memoryUsed(ids: List<Long>): com.jarvis.client.net.MemoryUsed.Read =
        when (val r = api.memoryUsed(ids)) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryUsed.parse(r.value)
                ?.let { com.jarvis.client.net.MemoryUsed.Read.Shown(it) }
                ?: com.jarvis.client.net.MemoryUsed.Read.Failed(
                    "The desktop sent something this app could not read.",
                )
            is ApiResult.Failed -> if (com.jarvis.client.net.MemoryUsed.missing(r.error)) {
                com.jarvis.client.net.MemoryUsed.Read.Missing
            } else {
                com.jarvis.client.net.MemoryUsed.Read.Failed(describe(r.error))
            }
        }

    // -------------------------------- "People and things" (2026-09-30) ----
    // See [com.jarvis.client.net.Entities] and docs/GALAXY-PANEL-DESIGN.md: a
    // plain list of the names saved facts are linked to, read when Brain shows
    // it. The words behind a name come from [memoryUsed], 20 ids at a time.
    // Nothing is kept on the phone; a read, so never held on a stale link.

    /** `GET /api/memory/entities`. */
    suspend fun memoryEntities(): ApiResult<JsonObject> = api.memoryEntities()

    /**
     * `GET /api/people/dossier?name=` - the read-only dossier shown when a
     * person is tapped in People and things ([com.jarvis.client.net.PeopleDossier],
     * LM-4). The phone is already inside the hidden section that replaces the
     * whole plate while the lists are hidden, so a name cannot be tapped then.
     * A read: never held on a stale link, and nothing is kept on the phone.
     */
    suspend fun peopleDossier(name: String): com.jarvis.client.net.PeopleDossier.Read =
        when (val r = api.peopleDossier(name)) {
            is ApiResult.Ok -> com.jarvis.client.net.PeopleDossier.parse(r.value)
                ?: com.jarvis.client.net.PeopleDossier.Read.Failed(
                    com.jarvis.client.net.PeopleDossier.UNREADABLE,
                )
            is ApiResult.Failed -> if (com.jarvis.client.net.PeopleDossier.missing(r.error)) {
                com.jarvis.client.net.PeopleDossier.Read.Missing
            } else {
                com.jarvis.client.net.PeopleDossier.Read.Failed(describe(r.error))
            }
        }

    // ----------------------------- "Where this came from" (I42/I132, 2026-09-27) ----
    // See [com.jarvis.client.net.ChatSources]: this answer's own reading-tool
    // receipts and its quote check, read by turn_id when the owner opens the
    // line. Fetched once, quietly, as soon as the answer finishes - there is
    // no cheap count to gate it on first (see that object's own docstring).

    /** `GET /api/chat/sources?turn_id=` - a read: never held. */
    suspend fun chatSources(turnId: String?): com.jarvis.client.net.ChatSources.Read =
        when (val r = api.chatSources(turnId)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatSources.parse(r.value)
                ?.let { com.jarvis.client.net.ChatSources.Read.Shown(it) }
                ?: com.jarvis.client.net.ChatSources.Read.Failed(
                    "The desktop sent something this app could not read.",
                )
            is ApiResult.Failed -> if (com.jarvis.client.net.ChatSources.missing(r.error)) {
                com.jarvis.client.net.ChatSources.Read.Missing
            } else {
                com.jarvis.client.net.ChatSources.Read.Failed(describe(r.error))
            }
        }

    /**
     * `GET /api/retrieve?q=...&count=1` - "3 recalled · 2 near" under an
     * answer, and never a word of what was recalled (the owner's decision of
     * 2026-10-08, "Just the number"; [com.jarvis.client.net.RetrieveCount]).
     *
     * A read: never held on a stale link, and **nothing is sent at all**
     * unless the PC's handshake says it has the count-only read - on an
     * older PC the same question would come back with the matched facts,
     * documents and Logseq pages themselves, and the phone must never be
     * sent those. The reply is read as two numbers or dropped entirely.
     */
    suspend fun retrieveCount(question: String?): com.jarvis.client.net.RetrieveCount.Read {
        if (!can(com.jarvis.client.net.RetrieveCount.CAPABILITY)) {
            return com.jarvis.client.net.RetrieveCount.Read.Missing
        }
        return when (val r = api.retrieveCount(question)) {
            is ApiResult.Ok -> com.jarvis.client.net.RetrieveCount.parse(r.value)
                ?.let { com.jarvis.client.net.RetrieveCount.Read.Shown(it) }
                ?: com.jarvis.client.net.RetrieveCount.Read.Missing
            is ApiResult.Failed -> if (com.jarvis.client.net.RetrieveCount.missing(r.error)) {
                com.jarvis.client.net.RetrieveCount.Read.Missing
            } else {
                com.jarvis.client.net.RetrieveCount.Read.Failed(describe(r.error))
            }
        }
    }

    /**
     * `GET /api/chat/table?id=` - the spending table under an answer
     * ([com.jarvis.client.net.Spending]). A read: never held. The result is
     * handed to the screen that draws it and kept nowhere else.
     */
    suspend fun spendingTable(id: String?): com.jarvis.client.net.Spending.Read =
        when (val r = api.chatTable(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.Spending.parseTable(r.value)
                ?.let { com.jarvis.client.net.Spending.Read.Shown(it) }
                ?: com.jarvis.client.net.Spending.Read.Failed(com.jarvis.client.net.Spending.UNREADABLE)
            is ApiResult.Failed -> if (com.jarvis.client.net.Spending.gone(r.error)) {
                com.jarvis.client.net.Spending.Read.Gone(com.jarvis.client.net.Spending.TABLE_GONE)
            } else {
                com.jarvis.client.net.Spending.Read.Failed(describe(r.error))
            }
        }

    /** `GET /api/chat/visual?id=` - the picture card under an answer. A read: never held. */
    suspend fun visualCard(id: String?): com.jarvis.client.net.VisualChat.Read =
        when (val r = api.chatVisual(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.VisualChat.parseCard(r.value)
                ?.let { com.jarvis.client.net.VisualChat.Read.Shown(it) }
                ?: com.jarvis.client.net.VisualChat.Read.Failed(com.jarvis.client.net.VisualChat.UNREADABLE)
            is ApiResult.Failed -> if (r.error == ApiError.NotFound) {
                com.jarvis.client.net.VisualChat.Read.Gone(com.jarvis.client.net.VisualChat.GONE)
            } else {
                com.jarvis.client.net.VisualChat.Read.Failed(describe(r.error))
            }
        }

    /**
     * The card as a file's name, type and words, written by the PC: what the
     * Share and Save buttons hand to Android. The second half is why it failed.
     */
    suspend fun exportVisual(
        visual: JsonObject,
        format: String,
    ): Pair<com.jarvis.client.net.VisualChat.Exported?, String> =
        when (val r = api.exportVisual(com.jarvis.client.net.VisualChat.exportBody(visual, format))) {
            is ApiResult.Ok -> com.jarvis.client.net.VisualChat.parseExport(r.value, format)
                ?.let { it to "" }
                ?: (null to com.jarvis.client.net.VisualChat.NOT_SAVED)
            is ApiResult.Failed -> null to describe(r.error)
        }

    /** `GET /api/spending` - the Brain plate's read-only view. A read: never held. */
    suspend fun spendingView(): ApiResult<JsonObject> = api.spending()

    /**
     * `GET /api/chatbot/money` - the chatbot money limits and the price list,
     * in the PC's own words ([com.jarvis.client.net.Money] reads them). A read:
     * never held, and the phone sends no body to this route. A 503 keeps its
     * own `message` ([JarvisApi.chatbotMoney]), which the plate draws - the PC
     * refuses rather than reporting nothing spent.
     */
    suspend fun chatbotMoney(): ApiResult<JsonObject> = api.chatbotMoney()

    /** `GET /api/retirement/defaults` - the what-if form. A read: never held. */
    suspend fun retirementDefaults(): ApiResult<JsonObject> = api.retirementDefaults()

    /**
     * `POST /api/retirement/run` - works the what-if out on the PC from the
     * typed boxes ([com.jarvis.client.net.Retirement.requestBody]). No card:
     * a calculation on numbers the owner typed. Held on a stale link
     * ([actionBlocker], rule 4) and refused while "Hide memory lists and chat
     * history" is on ([listsHidden]). A busy PC is asked once more after a
     * second. The numbers and the answer are never logged or kept here: the
     * result goes back to the screen and nowhere else.
     */
    suspend fun retirementRun(
        values: Map<String, String>,
        listsHidden: Boolean,
        words: com.jarvis.client.net.Retirement.Words = com.jarvis.client.net.Retirement.Words(),
    ): com.jarvis.client.net.Retirement.Outcome {
        if (com.jarvis.client.net.Retirement.hiddenNow(listsHidden, false)) {
            return com.jarvis.client.net.Retirement.Outcome.Problem(words.hidden)
        }
        actionBlocker()?.let { return com.jarvis.client.net.Retirement.Outcome.Problem(it) }
        val body = com.jarvis.client.net.Retirement.requestBody(values)
        suspend fun once(): com.jarvis.client.net.Retirement.Outcome = when (val r = api.retirementRun(body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Retirement.classify(r.value, words)
            is ApiResult.Failed -> com.jarvis.client.net.Retirement.Outcome.Problem(noticeFor(r.error))
        }
        val first = once()
        if (first is com.jarvis.client.net.Retirement.Outcome.Problem && first.busy) {
            delay(1_000)
            return once()
        }
        return first
    }

    /**
     * Turns a temporary chat on or off on the chat both Home and the voice
     * loop send through ([com.jarvis.client.net.ChatSession.setTemporary]).
     * No card and no hold: it only ever makes Atlas stricter. ON only when
     * the PC says it has one. @return the sentence to show, or null.
     */
    fun setTemporaryChat(on: Boolean): String? {
        _phoneOffer.value = null
        return chat.setTemporary(on).also { if (!on) kickPcWait() }
    }

    /**
     * Starts a new chat INSIDE one project, or leaves the project
     * ([com.jarvis.client.net.ChatSession.setProject]). No card and no hold: it
     * only gives the PC's own project notes to the questions that follow, and
     * a stale link is said in words because nothing could be asked anyway.
     * @return the sentence to show, or null when nothing changed.
     */
    fun setChatProject(pick: com.jarvis.client.net.ChatProject.Pick?): String? {
        if (pick != null) actionBlocker()?.let { return com.jarvis.client.net.ChatProject.UNAVAILABLE }
        return chat.setProject(pick)
    }

    // ------------------------------------------- reminders for promises ----
    // "I'll send Sam the file Friday" (2026-12-13; net/PromiseOffer.kt): the
    // PC reads ONE typed line with plain code and proposes a reminder. Only
    // the owner's tap sets one up - ONE reminder through /api/schedule/add,
    // held on a stale link like "Photo to reminder".

    private val _promiseOffer = MutableStateFlow<com.jarvis.client.net.PromiseOffer.Offer?>(null)

    /** The reminder Atlas offers for the owner's last typed promise, or null. */
    val promiseOffer: StateFlow<com.jarvis.client.net.PromiseOffer.Offer?> = _promiseOffer.asStateFlow()

    /** After a typed question: does it promise something on a day? Never an error. */
    suspend fun considerPromise(message: String) {
        _promiseOffer.value = null
        if (chat.temporary.value) return
        val body = com.jarvis.client.net.PromiseOffer.askBody(message) ?: return
        val r = api.promise(body) as? ApiResult.Ok ?: return
        _promiseOffer.value = com.jarvis.client.net.PromiseOffer.parseOffer(r.value)
    }

    /** "Remind me": ONE reminder, no card, held on a stale link. The sentence is shown as a notice. */
    fun acceptPromiseOffer() {
        val offer = _promiseOffer.value ?: return
        _promiseOffer.value = null
        scope.launch {
            val (ok, said) = addPhotoReminder(offer.title, offer.date, offer.time)
            if (ok) runCatching { api.promise(com.jarvis.client.net.PromiseOffer.answerBody(true)) }
            setNotice(said)
        }
    }

    /** "Not now": every promise offer is quiet for 1, 7, then 30 days. */
    fun declinePromiseOffer() {
        if (_promiseOffer.value == null) return
        _promiseOffer.value = null
        scope.launch {
            val r = api.promise(com.jarvis.client.net.PromiseOffer.answerBody(false)) as? ApiResult.Ok ?: return@launch
            com.jarvis.client.net.PromiseOffer.said(r.value).takeIf { it.isNotEmpty() }?.let { setNotice(it) }
        }
    }

    /** Loose ends, for Coming up: the PC's list. A read. */
    suspend fun looseEnds(): ApiResult<kotlinx.serialization.json.JsonObject> = api.looseEnds()

    /** One change to that list only. Held on a stale link (rule 4). */
    suspend fun changeLooseEnds(
        body: kotlinx.serialization.json.JsonObject,
    ): ApiResult<kotlinx.serialization.json.JsonObject> {
        actionBlocker()?.let { return ApiResult.Failed(ApiError.Unreachable(it)) }
        return api.changeLooseEnds(body.toString())
    }

    /** The switch, for Coming up: null when the PC has no such route or cannot be read. */
    suspend fun promiseStatus(): com.jarvis.client.net.PromiseOffer.Status? =
        (api.promiseStatus() as? ApiResult.Ok)?.let { com.jarvis.client.net.PromiseOffer.parseStatus(it.value) }

    /** Turn the offers on or off. Immediate, no card, not held on a stale link. */
    suspend fun setPromiseOffers(on: Boolean): String =
        when (val r = api.promise(com.jarvis.client.net.PromiseOffer.switchBody(on))) {
            is ApiResult.Ok -> com.jarvis.client.net.PromiseOffer.said(r.value)
            is ApiResult.Failed ->
                if (r.error == ApiError.NotFound) com.jarvis.client.net.PromiseOffer.MISSING else describe(r.error)
        }

    // ------------------------------------------ when Atlas speaks up ----
    // One quiet thing a few seconds after an answer (2026-12-24;
    // net/Offers.kt). The PC decides what, and at most one a day; this phone
    // waits for a real pause, draws it, and in Atlas Live says it.

    private val _offer = MutableStateFlow<com.jarvis.client.net.Offers.Offer?>(null)

    /** The one thing Atlas brings up under the last answer, or null. */
    val offer: StateFlow<com.jarvis.client.net.Offers.Offer?> = _offer.asStateFlow()
    private var offerJob: Job? = null
    private var offerChatJob: Job? = null
    private var offerConversation = ""
    private var offerBefore: com.jarvis.client.net.ChatHistory.Exchange? = null

    /** Home can be seen, words are waiting in its box, a tab has a dot: said by the screen itself. */
    @Volatile var offerSeen = false
    @Volatile var offerTyping = false
    @Volatile var offerDots = false

    private fun hideOffer() {
        offerJob?.cancel()
        _offer.value = null
    }

    /** An answer of this phone's has finished: ask the PC once, after a pause. */
    private fun offerAfterAnswer() {
        offerJob?.cancel()
        if (chat.temporary.value || chat.error.value != null) return
        val conversation = chat.conversationIdNow()
        val o = com.jarvis.client.net.Offers
        offerJob = scope.launch {
            kotlinx.coroutines.delay(if (liveOnHere()) o.LIVE_PAUSE_MS else o.PAUSE_MS)
            // Stopped, or nothing came back: only a finished answer joins the chat.
            if (chat.history.value.lastOrNull() === offerBefore) return@launch
            var tries = 0
            while (true) {
                val live = liveOnHere()
                val step = o.step(
                    sameChat = conversation == chat.conversationIdNow() && !chat.temporary.value,
                    typing = offerSeen && offerTyping,
                    busy = chat.streaming.value || _pending.value.isNotEmpty() || _link.value != LinkState.CONNECTED,
                    seen = offerSeen || live,
                    talking = readingAloud.value || voice.phase.value in OFFER_WAITS,
                    tries = tries,
                )
                if (step == com.jarvis.client.net.Offers.Step.GONE) return@launch
                if (step == com.jarvis.client.net.Offers.Step.ASK) break
                tries++
                kotlinx.coroutines.delay(o.AGAIN_MS)
            }
            val live = liveOnHere()
            val got = api.offers(offerPause(conversation, live)) as? ApiResult.Ok ?: return@launch
            val offer = o.parseOffer(got.value) ?: return@launch
            offerConversation = conversation
            _offer.value = offer
            if (live) voice.sayLine(offer.say)
        }
    }

    private val OFFER_WAITS = setOf(
        com.jarvis.client.voice.VoiceSession.Phase.SPEAKING,
        com.jarvis.client.voice.VoiceSession.Phase.THINKING,
    )

    /** What this phone shows, by id, for [com.jarvis.client.net.Offers.pauseBody]. */
    private fun offerPause(conversation: String, live: Boolean): String {
        val look = appearance.look.value
        val prefs = appContext?.let { com.jarvis.client.data.OffersPrefs.of(it) }
        val chosen = prefs?.chosen().orEmpty()
        val on = buildList {
            if (com.jarvis.client.widget.WidgetGlass.on()) add("glass")
            if (look.tabDots && offerDots) add("tab_dots")
            if (look.jobCard && _jobCard.value != null) add("job_card")
            if (com.jarvis.client.face.Faces.byId(appearance.faceId.value) is com.jarvis.client.face.CritterFace) add("face")
        }
        val off = buildList {
            if (look.glass == com.jarvis.client.data.GlassPref.OFF) add("glass")
            if (!look.tabDots) add("tab_dots")
            if (!look.jobCard) add("job_card")
        }
        return com.jarvis.client.net.Offers.pauseBody(
            conversation, live, on - chosen, off - chosen, tipsOff = prefs?.shown?.value == false,
        )
    }

    /** One of the card's buttons: its words, sent as if the owner had typed them. */
    fun answerOffer(words: String) {
        hideOffer()
        if (liveOnHere()) liveTap(words) else scope.launch { sendTypedChat(words) }
    }

    /** The two switches, for Settings: null when the PC has no such route or cannot be read. */
    suspend fun offersStatus(): com.jarvis.client.net.Offers.Status? =
        (api.offersStatus() as? ApiResult.Ok)?.let { com.jarvis.client.net.Offers.parseStatus(it.value) }

    /** Turn one of them on or off: immediate, no card. What the PC now has, and the sentence to show. */
    suspend fun setOffers(which: String, on: Boolean): Pair<com.jarvis.client.net.Offers.Status?, String> =
        when (val r = api.offers(com.jarvis.client.net.Offers.switchBody(which, on))) {
            is ApiResult.Ok -> com.jarvis.client.net.Offers.parseStatus(r.value) to
                com.jarvis.client.net.PromiseOffer.said(r.value)
            is ApiResult.Failed -> null to
                if (r.error == ApiError.NotFound) com.jarvis.client.net.Offers.MISSING else describe(r.error)
        }

    /** The owner tapped "Chat inside it" on a project offer ([com.jarvis.client.net.ProjectOffer]). */
    fun acceptProjectOffer(): String? = chat.acceptProjectOffer()

    /** "Not now" on a project offer: not offered again in this conversation. */
    fun declineProjectOffer() = chat.declineProjectOffer()

    /** `GET /api/memory/learning` - the two automatic-learning switches. A read: never held. */
    suspend fun autoLearnSettings(): ApiResult<JsonObject> = api.autoLearnSettings()

    /** `GET /api/memory/auto`, one page, newest first. A read: never held. */
    suspend fun autoFacts(
        before: Double? = null,
        limit: Int = com.jarvis.client.net.AutoLearn.PAGE,
    ): ApiResult<JsonObject> = api.autoFacts(before, limit)

    /** `GET /api/memory/auto?quiet=1` (2026-12-13), "Kept quiet" in About you. A read: never held. */
    suspend fun quietFacts(): ApiResult<JsonObject> = api.quietFacts()

    /**
     * `GET /api/memory/fault` - the ONE learning-fault banner (2026-11-09,
     * docs/JARVIS-API.md section 213). A read: never held. It carries the
     * PC's own sentence, a count and times, never a fact's words.
     */
    suspend fun memoryFault(): ApiResult<JsonObject> = api.memoryFault()

    /**
     * "Retry now" on the one learning-fault banner: re-runs the PC's own
     * batch check. It approves nothing, saves nothing and decides no
     * proposal, so it is NOT held on a stale link - a retry that refused
     * because the event stream was catching up would be the one thing the
     * owner cannot do exactly when something is wrong. @return the PC's
     * answer: its fault state now, and the sentence to show.
     */
    suspend fun retryMemoryFault(): com.jarvis.client.net.MemoryFault.Reply =
        when (val r = api.retryMemoryFault()) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryFault.reply(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.MemoryFault.Reply(
                active = null,
                fault = null,
                outcome = com.jarvis.client.net.MemoryFault.retryFailure(r.error)
                    ?: ("Not retried. " + describe(r.error)),
            )
        }

    /**
     * "Learn automatically" or "Also remember sensitive topics
     * automatically" - the same shape as [setLearning]. ON is held on a
     * stale link (rule 4) and raises an approval card on the PC; OFF is never
     * held - it only narrows what Atlas does. @return the sentence to show.
     */
    suspend fun setAutoLearn(which: com.jarvis.client.net.AutoLearn.Which, on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        // OFF withdraws an ON card still waiting (the PC's own rule): approving
        // it later changes nothing. The card stays in the queue until it is
        // answered, so the ones up now are noted, and no longer make the
        // switch read "waiting" ([autoWithdrawn]).
        val up: Set<String> = if (on) emptySet() else com.jarvis.client.net.AutoLearn.cardIds(
            _pending.value.map { it.id to it.action }, which,
        )
        return when (val r = writeNoticingCards { api.setAutoLearn(which, on) }) {
            is ApiResult.Ok -> {
                if (up.isNotEmpty() && r.value is com.jarvis.client.net.DesktopWrite.Outcome.Done) {
                    _autoWithdrawn.update { (it + up).toList().takeLast(50).toSet() }
                }
                com.jarvis.client.net.AutoLearn.said(which, on, r.value)
            }
            is ApiResult.Failed ->
                com.jarvis.client.net.AutoLearn.switchFailure(r.error) ?: ("Not changed. " + describe(r.error))
        }
    }

    private val _autoWithdrawn = MutableStateFlow<Set<String>>(emptySet())

    /**
     * The approval cards an automatic-learning switch's OFF withdrew while
     * they waited. Still in the queue (the PC cannot take a card back), but
     * approving one changes nothing, so the switch does not read "waiting"
     * for it. Ids only; kept for this run of the app.
     */
    val autoWithdrawn: StateFlow<Set<String>> = _autoWithdrawn.asStateFlow()

    /**
     * Forgets ONE automatically saved fact, after Mind's confirm - or, since
     * 2026-09-25, one fact shown under "Used in this answer" or "Atlas
     * remembered N things" ([com.jarvis.client.net.MemoryUsed]), after the
     * same confirm. Held on a
     * stale link (rule 4), the same as the desktop's Forget
     * (`brain_memory_forget` requires a live link): it cannot be undone, and
     * it acts on a list read over a link that cannot be confirmed live. No
     * such fact (404) counts as gone. @return whether it is gone now, and the
     * sentence to show.
     */
    /** Rewords ONE fact. Held on a stale link like Forget (rule 4). */
    suspend fun rewordFact(id: Long, text: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.editFact(id, text)) {
            is ApiResult.Ok -> {
                _profileTick.update { it + 1 }
                true to "Reworded. The old wording is kept as history."
            }
            is ApiResult.Failed -> false to ("Not reworded. " + describe(r.error))
        }
    }

    suspend fun forgetAutoFact(id: Long): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.forgetFact(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.AutoLearn.forgetSaid(r.value).also { (gone, _) ->
                // A forgotten fact leaves "Always keep in mind" too.
                if (gone) _profileTick.update { it + 1 }
            }
            is ApiResult.Failed -> if (r.error == ApiError.NotFound) {
                true to com.jarvis.client.net.AutoLearn.ALREADY_GONE
            } else {
                false to (com.jarvis.client.net.AutoLearn.forgetFailure(r.error) ?: ("Not forgotten. " + describe(r.error)))
            }
        }
    }

    /**
     * "Erase the words" of ONE automatically saved fact, after Mind's
     * confirm (the owner's decision, 2026-09-24): its words wiped from the
     * PC for good, its dates kept. Held on a stale link (rule 4), exactly
     * like [forgetAutoFact] and the desktop's `brain_memory_erase`: there is
     * no undo at all, and the list it acts on was read over a link that
     * cannot be confirmed live.
     *
     * `alsoDeleteConversation` (2026-09-27): "Also delete the chat it came
     * from" - the confirm's own checkbox, off by default.
     *
     * @return whether the words are gone now (so the row leaves the list),
     * and the sentence to show.
     */
    suspend fun eraseAutoFact(
        id: Long,
        alsoDeleteConversation: Boolean = false,
        /** The chat named in the confirm (the chat audit, 2026-09-28): Home
         *  starts a new conversation if it was in that chat and it went. */
        chatId: String? = null,
        /** The PC said no chat is on record for this fact: said so after. */
        noChatOnRecord: Boolean = false,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.eraseFact(id, alsoDeleteConversation)) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryErase
                .said(r.value, askedChat = alsoDeleteConversation || noChatOnRecord)
                .also { (gone, _) ->
                    // An erased fact leaves "Always keep in mind" too.
                    if (gone) _profileTick.update { it + 1 }
                    if (com.jarvis.client.net.MemoryErase.chatDeleted(r.value)) {
                        if (chatId != null) {
                            chatsGone(listOf(chatId))
                        } else {
                            // The phone did not know which chat the PC would delete
                            // (the lookup was slow or an older PC could not say): ask
                            // whether Home's own chat is still there (the second chat
                            // audit, phone B6).
                            homeChatGoneIfMissing()
                        }
                    }
                }
            is ApiResult.Failed -> false to ("Not erased. " + describe(r.error))
        }
    }

    // ---------------------------------------------------- Topic controls ----
    // docs/JARVIS-API.md section 107 (the owner's request of 2026-09-30) - see
    // [com.jarvis.client.net.Topics] and ui/screens/TopicsPlate.kt. The PC keeps
    // the topics and enforces the modes; the phone keeps nothing of them.

    private val _topicsTick = MutableStateFlow(0)

    /** Goes up by one after a topic change made from this phone, so the plate reads itself again. */
    val topicsTick: StateFlow<Int> = _topicsTick.asStateFlow()

    private val _topicPick = MutableStateFlow<com.jarvis.client.net.Topics.Open?>(null)

    /**
     * "Switch off my work topic" by voice or chat: the answer's route said
     * `open_brain: "topics"`, with the topic id when it named one. Brain's
     * Topics plate opens that topic's four-choice picker (changing nothing)
     * and calls [consumeTopicPick]. Pure navigation.
     */
    val topicPick: StateFlow<com.jarvis.client.net.Topics.Open?> = _topicPick.asStateFlow()

    fun requestTopicPick(open: com.jarvis.client.net.Topics.Open) {
        _topicPick.value = open
    }

    fun consumeTopicPick() {
        _topicPick.value = null
    }

    /**
     * A topic read: the list, a preview, a review batch or "Show them". A
     * read is never held on a stale link (rule 4 holds writes). The status
     * and body come back whole, so a 404 from a PC without the routes reads
     * differently from "that topic is not there any more".
     */
    suspend fun topicsRead(path: String): ApiResult<com.jarvis.client.net.Topics.Reply> = api.topicsCall(path, null)

    /**
     * ONE topic change: `POST` [json] to [path] (a `/api/topics` route).
     * Held on a stale link ([actionBlocker], rule 4), and - while "Hide memory
     * lists and chat history" hides the names ([listsHidden]) - refused for
     * everything but a mode change and the local-model switch
     * ([com.jarvis.client.net.Topics.refusedWhileHidden]), since nothing else
     * can be done without the names or the fact words on screen. A 202 means
     * the PC raised ONE approval card (`topic_loosen`): nothing has changed
     * yet, and the plate reads the list every 2 seconds until it is decided.
     * The topic names in the body are never logged.
     */
    suspend fun topicsWrite(
        path: String,
        json: String,
        listsHidden: Boolean,
    ): com.jarvis.client.net.Topics.Outcome {
        if (listsHidden && com.jarvis.client.net.Topics.refusedWhileHidden(path)) {
            return com.jarvis.client.net.Topics.Outcome.Failed(com.jarvis.client.net.Topics.LISTS_HIDDEN_REFUSAL)
        }
        actionBlocker()?.let { return com.jarvis.client.net.Topics.Outcome.Failed(it) }
        return when (val r = api.topicsCall(path, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Topics.outcome(r.value.code, r.value.body).also {
                if (it !is com.jarvis.client.net.Topics.Outcome.Failed) _topicsTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> com.jarvis.client.net.Topics.Outcome.Failed("Not changed. " + describe(r.error))
        }
    }

    // --------------------------------------------------------- Widgets ----
    // "Widgets you describe" (the owner's choice of 2026-09-28, the SAFE
    // version; docs/JARVIS-API.md section 86) - see
    // [com.jarvis.client.net.JarvisWidgets], ui/screens/WidgetsPlate.kt and
    // widget/JarvisBoardWidget.kt. The PC keeps the widgets; this phone keeps
    // only which one each home-screen slot shows.

    private val _widgetsTick = MutableStateFlow(0)

    /** Goes up when a widget is added or deleted here, so the list and the home screen redraw. */
    val widgetsTick: StateFlow<Int> = _widgetsTick.asStateFlow()

    /** `GET /api/widgets`. A read. */
    suspend fun widgets(): ApiResult<JsonObject> = api.widgets()

    /** `GET /api/widgets/show?id=`: one widget, filled in now. A read. */
    suspend fun widgetShow(id: String): ApiResult<JsonObject> = api.widgetShow(id)

    /**
     * A PREVIEW from the owner's typed words - the PC's model makes a small
     * checked description; nothing is added. Not held on a stale link (it
     * adds nothing), like "Photo to reminder". @return whether a preview was
     * made, and the sentence to show.
     */
    suspend fun widgetDraft(words: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.JarvisWidgets.draftBody(words)
            ?: return false to com.jarvis.client.net.JarvisWidgets.NO_WORDS
        return widgetPost(com.jarvis.client.net.JarvisWidgets.DRAFT_PATH, body, "Not made. ")
    }

    /**
     * Keep ONE preview, exactly as shown - including the look the pickers are
     * showing (2026-11-14). No card. Held on a stale link.
     */
    suspend fun widgetAdd(draft: String, look: com.jarvis.client.net.JarvisWidgets.Look): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (!com.jarvis.client.net.JarvisWidgets.validDraft(draft)) return false to "That preview has expired."
        return widgetPost(
            com.jarvis.client.net.JarvisWidgets.ADD_PATH,
            com.jarvis.client.net.JarvisWidgets.addBody(draft, look), "Not added. ",
        )
    }

    /** Drop ONE preview. Not held: it only drops. */
    suspend fun widgetDiscard(draft: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.JarvisWidgets.validDraft(draft)) return true to "Discarded."
        return widgetPost(
            com.jarvis.client.net.JarvisWidgets.DISCARD_PATH,
            com.jarvis.client.net.JarvisWidgets.idBody("draft", draft), "Not discarded. ",
        )
    }

    /** Delete ONE widget, at once. Held on a stale link, like Coming up's Delete. */
    suspend fun widgetDelete(id: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (!com.jarvis.client.net.JarvisWidgets.validId(id)) return false to "That widget is not there any more."
        return widgetPost(
            com.jarvis.client.net.JarvisWidgets.DELETE_PATH,
            com.jarvis.client.net.JarvisWidgets.idBody("id", id), "Not deleted. ",
        )
    }

    private suspend fun widgetPost(path: String, body: String, failed: String): Pair<Boolean, String> =
        when (val r = api.widgetPost(path, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.JarvisWidgets.said(r.value.first, r.value.second).also {
                _widgetsTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to (failed + describe(r.error))
        }

    // --------------------------------------- Notification styles ----
    // "Notification styles you describe" (the owner's ask of 2026-10-30;
    // docs/JARVIS-API.md section 160) - see
    // [com.jarvis.client.net.NotificationStyle], service/StyledNotification.kt
    // and ui/screens/NotificationStylesPlate.kt. The PC keeps the styles and
    // checks them; the notifiers read [notificationStyles] SYNCHRONOUSLY when
    // they post, and draw the plain notification when it says nothing.

    private val _notificationStyles =
        MutableStateFlow(com.jarvis.client.net.NotificationStyle.Book.EMPTY)

    /** What the PC says is live. Read by [com.jarvis.client.service.StyledNotification]. */
    val notificationStyles: StateFlow<com.jarvis.client.net.NotificationStyle.Book> =
        _notificationStyles.asStateFlow()

    private val _stylesTick = MutableStateFlow(0)

    /** Goes up when a style changes, so the plate reads the list again. */
    val stylesTick: StateFlow<Int> = _stylesTick.asStateFlow()

    /**
     * `GET /api/notification-styles`. A read, so not held on a stale link.
     * Silent on failure: the last book stays, and a notification posted in the
     * meantime uses it or the plain layout.
     */
    suspend fun refreshNotificationStyles() {
        when (val r = api.notificationStyles()) {
            is ApiResult.Ok -> _notificationStyles.value =
                com.jarvis.client.net.NotificationStyle.bookOf(r.value)
            is ApiResult.Failed -> Unit
        }
    }

    /**
     * The same read, handed back whole - the plate uses it to tell "this PC
     * cannot style notifications" (404) from "the link is down".
     */
    suspend fun notificationStyleListing(): ApiResult<kotlinx.serialization.json.JsonObject> {
        // Store what this read returns: the styles plate draws the [notificationStyles]
        // book, and before this it fetched a fresh listing without keeping it - so a
        // preview made after the last link change stayed invisible until the link
        // dropped and came back (field test, 2026-10-30: "No styles yet" on the phone
        // while the PC listed the draft).
        val result = api.notificationStyles()
        if (result is ApiResult.Ok) {
            _notificationStyles.value =
                com.jarvis.client.net.NotificationStyle.bookOf(result.value)
        }
        return result
    }

    /**
     * A PREVIEW from the owner's typed words - the PC's model makes a small
     * checked style; nothing is applied. Not held on a stale link (it adds
     * nothing), like "Photo to reminder". @return whether a preview was made,
     * and the sentence to show.
     */
    suspend fun notificationStyleDraft(words: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.NotificationStyle.draftBody(words)
            ?: return false to com.jarvis.client.net.NotificationStyle.NO_WORDS
        return stylePost(com.jarvis.client.net.NotificationStyle.DRAFT_PATH, body, "Not made. ")
    }

    /** Keep ONE preview, exactly as shown. No card. Held on a stale link. */
    suspend fun notificationStyleAdd(draft: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (!com.jarvis.client.net.NotificationStyle.validDraft(draft)) {
            return false to "That preview has expired."
        }
        return stylePost(
            com.jarvis.client.net.NotificationStyle.ADD_PATH,
            com.jarvis.client.net.NotificationStyle.idBody("draft", draft), "Not added. ",
        )
    }

    /** Drop ONE preview. Not held: it only drops. */
    suspend fun notificationStyleDiscard(draft: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.NotificationStyle.validDraft(draft)) return true to "Discarded."
        return stylePost(
            com.jarvis.client.net.NotificationStyle.DISCARD_PATH,
            com.jarvis.client.net.NotificationStyle.idBody("draft", draft), "Not discarded. ",
        )
    }

    /** Delete ONE style, at once. Held on a stale link, like a widget's Delete. */
    suspend fun notificationStyleDelete(id: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (!com.jarvis.client.net.NotificationStyle.validId(id)) {
            return false to "That style is not there any more."
        }
        return stylePost(
            com.jarvis.client.net.NotificationStyle.DELETE_PATH,
            com.jarvis.client.net.NotificationStyle.idBody("id", id), "Not deleted. ",
        )
    }

    private suspend fun stylePost(path: String, body: String, failed: String): Pair<Boolean, String> =
        when (val r = api.notificationStylePost(path, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.NotificationStyle.said(r.value.first, r.value.second).also {
                // A change here is a change to what the notifiers draw: read the
                // PC's answer back so the next notification uses it, not the
                // book this screen happened to load.
                refreshNotificationStyles()
                _stylesTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to (failed + describe(r.error))
        }

    // ------------------------------------------------------- Coming up ----
    // Timers, alarms, reminders and the to-do list (the owner's decisions of
    // 2026-09-25) - see [com.jarvis.client.net.Schedule] and
    // ui/screens/ComingUpPlate.kt. The PC is the clock: everything goes off
    // there, and this phone hears of it while it is connected.

    private val _scheduleTick = MutableStateFlow(0)

    /**
     * Goes up by one on every `schedule` event and after every change made
     * from this phone, so Mind's "Coming up" reads itself again.
     */
    val scheduleTick: StateFlow<Int> = _scheduleTick.asStateFlow()

    /** The jobs already shown as notifications, by id and when they went off. */
    private val scheduleShown = LinkedHashSet<String>()

    /**
     * The background jobs this phone has already announced, by
     * `Jobs.doneKey` (job id and terminal state).
     *
     * In memory, like [scheduleShown]: a replayed event after a reconnect must
     * not post a second notice. The notification's own TAG is the same key, so
     * even after a process restart a re-announced completion REPLACES its old
     * notice rather than stacking a new one - which is what the PC's durable
     * outbox replay relies on.
     */
    private val jobsShown = LinkedHashSet<String>()

    /** `GET /api/phone/close`, or null when the PC cannot answer. */
    suspend fun closeAppsView(): com.jarvis.client.net.CloseApps.View? =
        (api.probe(com.jarvis.client.net.CloseApps.PATH) as? ApiResult.Ok)
            ?.let { com.jarvis.client.net.CloseApps.view(it.value) }

    /** One change or one close, and the PC's own sentence about it. */
    suspend fun closeAppsChange(body: String): String {
        if (!linkLive()) return com.jarvis.client.net.CloseApps.STALE
        val (status, answer) = api.closeApps(body)
        val said = listOf("said", "error").firstNotNullOfOrNull {
            (answer?.get(it) as? JsonPrimitive)?.takeIf { p -> p.isString }?.content
        }
        return said ?: if (status == 0) "Your PC did not answer." else "Your PC's Atlas cannot do this yet. Update it."
    }

    /** Why this phone will never close [pkg], or null: the fixed list, then
     * banks, password managers and Atlas, then the home screen and keyboard. */
    fun closeRefusal(context: android.content.Context, store: com.jarvis.client.data.AppControlStore, pkg: String): String? {
        com.jarvis.client.net.CloseApps.never(pkg)?.let { return it }
        store.neverRead(pkg, emptySet())?.let { return it }
        val home = android.content.Intent(android.content.Intent.ACTION_MAIN).addCategory(android.content.Intent.CATEGORY_HOME)
        if (context.packageManager.resolveActivity(home, 0)?.activityInfo?.packageName == pkg) return "your home screen"
        val keyboard = android.provider.Settings.Secure.getString(
            context.contentResolver,
            android.provider.Settings.Secure.DEFAULT_INPUT_METHOD,
        )
        if (keyboard?.substringBefore('/') == pkg) return "your keyboard"
        if (android.provider.Telephony.Sms.getDefaultSmsPackage(context) == pkg) return "your messages app"
        val telecom = context.getSystemService(android.telecom.TelecomManager::class.java)
        if (telecom?.defaultDialerPackage == pkg) return "the phone dialer"
        // A part of Android with no icon of its own (Bluetooth, NFC and so on).
        val info = runCatching { context.packageManager.getApplicationInfo(pkg, 0) }.getOrNull()
        if (info == null) return "not installed on this phone"
        val system = info.flags and android.content.pm.ApplicationInfo.FLAG_SYSTEM != 0
        if (system && context.packageManager.getLaunchIntentForPackage(pkg) == null) return "a part of Android"
        return null
    }

    /** The close ids already collected here. */
    private val closesHeard = LinkedHashSet<String>()

    /**
     * An approved close: collect it once from the PC and force-stop only what
     * it names and this phone allows. Nothing runs on a stale link or for an
     * old event; a failure is said in a notification.
     */
    private fun onCloseApps(data: kotlinx.serialization.json.JsonElement?) {
        val ring = com.jarvis.client.net.CloseApps.parseRing(data as? JsonObject) ?: return
        val context = appContext ?: return
        if (!linkLive() || !com.jarvis.client.net.CloseApps.fresh(ring, System.currentTimeMillis() / 1000.0)) return
        val fresh = synchronized(closesHeard) {
            if (closesHeard.size > 100) closesHeard.clear()
            closesHeard.add(ring.id)
        }
        if (!fresh) return
        scope.launch(Dispatchers.IO) {
            val (status, job) = api.closeApps(com.jarvis.client.net.CloseApps.claim(ring.id))
            if (status != 200) return@launch
            val apps = com.jarvis.client.net.CloseApps.apps(job)
            val store = com.jarvis.client.data.AppControlStore(context)
            val refused = apps.associateWith { closeRefusal(context, store, it.packageName) }
            val allowed = apps.filter { refused[it] == null }
            val done = allowed.zip(
                com.jarvis.client.platform.CloseAppsShizuku.forceStop(context, allowed.map { it.packageName }),
            ).toMap()
            val results = apps.map { it to (done[it] ?: com.jarvis.client.net.CloseApps.REFUSED) }
            api.closeApps(com.jarvis.client.net.CloseApps.report(ring.id, results))
            val failed = results.firstOrNull { it.second.isNotEmpty() } ?: return@launch
            com.jarvis.client.service.ScheduleNotifier.post(
                context, ring.id, com.jarvis.client.net.CloseApps.EVENT,
                "Atlas could not close an app", "${failed.first.name}: ${failed.second}",
                "Atlas could not close an app.",
            )
        }
    }

    /** The "ring my phone" ids already rung here - a replayed event never rings twice. */
    private val ringsHeard = LinkedHashSet<String>()

    /**
     * "Ring my phone" (backend jarvis_find_phone.py, 2026-09-28): ring on the
     * alarm channel, even on silent, with Stop, for at most
     * [com.jarvis.client.net.FindPhone.MAX_SECONDS] - only for a fresh event
     * this phone has not rung for before ([com.jarvis.client.net.FindPhone]).
     * A stop from the PC takes that one ringing notification away. Nothing is
     * sent back: it only rings.
     */
    private fun onRingPhone(data: kotlinx.serialization.json.JsonElement?) {
        val ring = com.jarvis.client.net.FindPhone.parse(data as? JsonObject) ?: return
        val context = appContext ?: return
        val tag = com.jarvis.client.net.FindPhone.tag(ring.id)
        if (ring.stop) {
            runCatching { com.jarvis.client.service.ScheduleNotifier.stopRinging(context, tag) }
            return
        }
        // Written at once: a restart must not replay this event and ring again.
        flushResumePoint()
        val fresh = synchronized(ringsHeard) {
            if (ringsHeard.size > 100) ringsHeard.clear()
            ringsHeard.add(ring.id)
        }
        if (!fresh) return
        if (!com.jarvis.client.net.FindPhone.shouldRing(ring, System.currentTimeMillis() / 1000.0)) {
            Log.i(TAG, "a ring_phone event arrived late, so the phone did not ring")
            return
        }
        com.jarvis.client.service.ScheduleNotifier.post(
            context, ring.id, com.jarvis.client.net.FindPhone.EVENT,
            com.jarvis.client.net.FindPhone.TITLE, com.jarvis.client.net.FindPhone.TEXT,
            com.jarvis.client.net.FindPhone.LOCK_SCREEN,
            ring = true,
            key = tag,
            timeoutMs = com.jarvis.client.net.FindPhone.ringMillis(ring),
            // A job on the same schedule: if the PC stops listing it, the ring
            // goes with it rather than ringing on for ever.
            scheduleKind = com.jarvis.client.net.FindPhone.EVENT,
        )
    }

    /** Several changes in a row are one read. */
    private const val PHONE_ALARM_SETTLE_MS = 1_000L

    /** Connected to the PC and its events are fresh. */
    fun linkLive(): Boolean = _link.value == LinkState.CONNECTED && !_stale.value

    /** "Ring on this phone even when my PC is off" - this phone's own switch. */
    fun setPhoneRings(context: android.content.Context, on: Boolean) {
        com.jarvis.client.service.PhoneAlarms.setEnabled(context, on)
        if (on) _scheduleTick.update { it + 1 }
    }

    /** `GET /api/schedule/upcoming`: the PC's ONE Coming-up grouping (PR-S2).
     * A read, never held; the screen caches a successful answer itself. */
    suspend fun upcoming(): ApiResult<JsonObject> = api.scheduleUpcoming()

    /** `GET /api/schedule`. A read: never held. */
    suspend fun schedule(): ApiResult<JsonObject> {
        val r = api.schedule()
        // A read that SUCCEEDED is the only thing that may take a "went off"
        // notification away for a job the PC no longer lists - never a read
        // that failed, which would make a still-true notice vanish because the
        // link blipped (the owner's report of 2026-10-11).
        if (r is ApiResult.Ok) reconcileScheduleNotifications(r.value)
        return r
    }

    /**
     * Takes away every "went off" notification whose job the PC no longer
     * lists AT ALL (the owner's report of 2026-10-11, in its worst form: a job
     * deleted on the PC while the phone still showed it kept ringing for
     * ever, because the PC's `changed` event - the only cancellation this app
     * had - is never sent for a job that no longer exists).
     *
     * Called only with the body of a `GET /api/schedule` that SUCCEEDED. The
     * job ids come from the active jobs, the open to-do items and the ones
     * that went off in the last 24 hours: a job in none of those lists is gone.
     * A read that failed never calls this, so "the job is gone" and "I could
     * not ask" can never be confused.
     *
     * It can only ever touch a schedule notification: [ScheduleNotifier.posted]
     * hands back just the notifications this app posted on its own id that
     * carry a schedule kind, so an approval card, the Atlas link, "Live
     * ended" and a morning briefing's notice are never cancelled. A job
     * merely snoozed, deleted or done while its notification was up is
     * already handled by the `changed` event and by [scheduleAct] - this adds
     * the one case those cannot reach.
     */
    private fun reconcileScheduleNotifications(body: JsonObject) {
        val context = appContext ?: return
        val view = com.jarvis.client.net.Schedule.parse(body) ?: return
        val known = com.jarvis.client.net.Schedule.knownIds(view)
        val gone = com.jarvis.client.net.Schedule.stopsWhenJobGone(
            com.jarvis.client.service.ScheduleNotifier.posted(context), known,
        // The phone's own reminders are never on the PC's list.
        ).filterNot { it.second.startsWith(com.jarvis.client.offline.MyDay.ID_PREFIX) }
        for ((tag, jobId) in gone) {
            Log.i(TAG, "a schedule notification for $jobId is still up, but the PC no longer lists that job: taking it away")
            runCatching { com.jarvis.client.service.ScheduleNotifier.cancel(context, jobId, tag) }
        }
    }

    /**
     * ONE job: pause, resume, delete or done. No card - none of them can make
     * Atlas do more - but held on a stale link (rule 4), like every change,
     * and the desktop's `brain_schedule_act`. @return whether it changed, and
     * the sentence to show.
     */
    suspend fun scheduleEdit(body: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    suspend fun scheduleAct(id: String, action: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.actBody(id, action)
            ?: return false to "That is not something one job can do."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also { (changed, _) ->
                _scheduleTick.update { n -> n + 1 }
                // Snoozed, deleted or done here: its notification - ringing
                // or not - goes at once (bug audit 2026-09-26, #1). The PC's
                // `changed` event does the same, for a change made anywhere.
                if (changed && action in setOf("snooze", "delete", "done")) {
                    appContext?.let { ctx ->
                        // Every notice for this job, a routine's part notices too.
                        runCatching { com.jarvis.client.service.ScheduleNotifier.cancelAll(ctx, id) }
                    }
                }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /**
     * One thing that may differ from what was approved (2026-12-27, backend
     * jarvis_preapproval): one job, one allowance. Making it looser raises a
     * card on the PC; making it stricter takes effect at once. Held on a stale
     * link like every change (rule 4). @return whether it was sent, and the
     * PC's sentence.
     */
    suspend fun scheduleAllow(id: String, key: String, on: Boolean? = null, minutes: Int? = null): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.allowBody(id, key, on, minutes)
            ?: return false to "That is not something one job can do."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /**
     * ONE list item's reason (2026-12-15): the same ONE `edit` with `note` the
     * desktop's editor sends. No card - a note cannot make Atlas do more - but
     * held on a stale link (rule 4), like every change. @return whether it
     * changed, and the sentence to show.
     */
    suspend fun scheduleNote(id: String, note: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.noteBody(id, note)
            ?: return false to "That note is longer than ${com.jarvis.client.net.Schedule.MAX_NOTE} characters - say it more briefly."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /**
     * ONE button of ONE reminder that ASKED a question (2026-11-02).
     *
     * The owner's own request: *"a notification on my Android phone saying 'Did
     * you take your medication?' with a Yes or No button"*. The answer is a
     * LOG, not an approval: no card anywhere, like ticking a to-do item, and the
     * same question may be answered again - so this is held on a stale link
     * (rule 4 refuses a CHANGE on a stale link) but never on an approval.
     *
     * It is only taken with the phone UNLOCKED, because the answer writes a
     * personal record on the PC: the same rule the approval envelope keeps for
     * Approve, without pretending an answer is an approval. The empty phone
     * that is merely asleep counts as locked, which is what the owner asked
     * for - a tap on a locked screen must not write into his journal.
     *
     * [button] is the button's INDEX, never its label: the PC reads the question
     * and its buttons back from its own row, so this call can never name what is
     * written. [step] (2026-11-03) is WHICH PART of a routine the button belongs
     * to - also an index, also never a label - or null for an ordinary
     * reminder's question. [tag] is the notification's own tag when the press
     * came from one, so the notice that was answered is the one taken away (a
     * routine posts one notice per part). @return whether it was kept, and the
     * sentence to show.
     */
    suspend fun scheduleAnswer(
        id: String,
        button: Int,
        step: Int? = null,
        tag: String? = null,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (screenLocked()) return false to ANSWER_NEEDS_UNLOCK
        val body = com.jarvis.client.net.Schedule.answerBody(id, button, step)
            ?: return false to "That is not one button of this reminder."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also { (kept, _) ->
                _scheduleTick.update { n -> n + 1 }
                // Answered here: the notice has done its job and goes. The log
                // is on the PC, where "Just went off" and the reminder's own
                // row still show it - nothing is lost with the notification.
                if (kept) {
                    appContext?.let { ctx ->
                        // The notice that was answered: the one that sent this
                        // press (its own tag), or - answering from the ROW, where
                        // nothing carries a tag - the notice of THAT PART, and
                        // never its neighbour's.
                        val at = tag ?: step?.let {
                            com.jarvis.client.service.ScheduleNotifier.tagForPart(ctx, id, it)
                        }
                        runCatching {
                            com.jarvis.client.service.ScheduleNotifier.cancel(ctx, id, at ?: id)
                        }
                    }
                }
            }
            is ApiResult.Failed -> false to ("Not answered. " + describe(r.error))
        }
    }

    /**
     * One new to-do item, in the owner's words - on a named list when [list]
     * says one ("shopping"). Held on a stale link.
     */
    /**
     * Change how the to-do list carries over (2026-11-02; the owner's choice of
     * both ways, full daily rollover as the default; JARVIS-API section 179).
     *
     * It posts ONE verb and ONE mode to [com.jarvis.client.net.Schedule.ACT_PATH]
     * - the scheduler's own write door for changes that need no card - which is
     * the SAME method a typed or spoken sentence reaches on the PC, so a tap
     * here and "set the to-do list mode to day by day" cannot disagree. It
     * moves no item, deletes nothing and re-stamps no day, so it raises no
     * approval card either way; it is held on a stale link like every write
     * here. The PC's own sentence is returned, never one invented here.
     */
    suspend fun setTodoMode(mode: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.todoModeBody(mode)
            ?: return false to "The to-do list is either daily rollover or day by day."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> {
                _scheduleTick.update { n -> n + 1 }
                // The PC's own sentence, read the same way every other schedule
                // write reads it (Schedule.said), never one invented here.
                true to com.jarvis.client.net.Schedule.said(r.value).second
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    suspend fun addTodo(text: String, list: String? = null): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.todoBody(text, list)
            ?: return false to "Type what to add first (up to ${com.jarvis.client.net.Schedule.MAX_TEXT} characters)."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not added. " + describe(r.error))
        }
    }

    /**
     * Every item on ONE named list, after Coming up's "are you sure?" - the
     * desktop's `brain_schedule_clear_list`. [count] is how many items this
     * phone showed: the PC clears nothing when the list changed since. Never
     * the to-do list. Held on a stale link, like every change.
     */
    suspend fun clearList(name: String, count: Int): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.clearListBody(name, count)
            ?: return false to "That is not one of your lists."
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ACT_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not cleared. " + describe(r.error))
        }
    }

    /**
     * The standby schedule: every day from [start] to [end] ("HH:MM"). The PC
     * sets it up at once, with no card (since 2026-09-26; the answer says the
     * next night) - the desktop's `brain_schedule_add_standby`. Held on a stale
     * link, like every change. @return whether the PC took it, and the
     * sentence to show.
     */
    /**
     * "Photo to reminder" (JARVIS-API.md section 83): the PC reads the dates
     * in one picture - already shrunk, in memory only - and PROPOSES a
     * reminder. Sets nothing up, so it is not held on a stale link. The
     * words that come back are outside text: shown, never sent on, never
     * saved by this app.
     */
    suspend fun scanPhotoForDate(dataUri: String): com.jarvis.client.net.PhotoReminder.Outcome {
        val body = com.jarvis.client.net.PhotoReminder.scanBody(dataUri)
            ?: return com.jarvis.client.net.PhotoReminder.Outcome.Failed(
                com.jarvis.client.net.PhotoReminder.NOT_A_PICTURE,
            )
        return when (val r = api.photoScan(body)) {
            is ApiResult.Ok -> com.jarvis.client.net.PhotoReminder.parse(r.value.first, r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.PhotoReminder.Outcome.Failed(describe(r.error))
        }
    }

    /**
     * The owner's tap on "Add an Atlas reminder": ONE one-off reminder, no
     * card, the date and time read on the PC's clock. Held on a stale link.
     */
    suspend fun addPhotoReminder(what: String, date: String, time: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.PhotoReminder.reminderBody(what, date, time)
            ?: return false to (com.jarvis.client.net.PhotoReminder.problem(what, date, time) ?: "Not set up.")
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not set up. " + describe(r.error))
        }
    }

    // ----------------------------------------------------- Atlas Calendar ----
    // Atlas's OWN calendar (2026-10-29; net/Calendar.kt, ui/screens/
    // CalendarPlate.kt, widget/CalendarWidget.kt; docs/JARVIS-API.md section
    // 163). Events are kept on the PC beside `schedule.db` - not in Android's
    // own calendar provider, so the app asks for no calendar permission, and
    // not in a Google account. Both apps and the home-screen widget read the
    // one list.

    private val _calendarTick = MutableStateFlow(0)

    /**
     * Goes up by one after every change made from this phone, so the calendar
     * screen, the Brain row and the widget read themselves again. A `calendar`
     * event from the PC does the same, so a change made on the PC reaches this
     * phone without a second timer.
     */
    val calendarTick: StateFlow<Int> = _calendarTick.asStateFlow()

    /**
     * `GET /api/calendar?days=N`. A read: never held on a stale link, and a
     * failure leaves whatever the screens showed alone.
     */
    suspend fun calendar(days: Int = com.jarvis.client.net.Calendar.SCREEN_DAYS): ApiResult<JsonObject> =
        api.calendar(days)

    /**
     * One new event - no approval card (it writes one row on the owner's own
     * PC and changes nothing outside it; decision D1 of the 2026-10-29 design),
     * but HELD on a stale link like every other change (rule 4).
     *
     * @return whether the PC took it, and the sentence to show.
     */
    suspend fun calendarAdd(fields: com.jarvis.client.ui.screens.CalendarFields): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val cal = com.jarvis.client.net.Calendar
        val problem = cal.problem(fields.title, fields.date, fields.time, fields.allDay, fields.endDate, fields.endTime)
        if (problem != null) return false to problem
        val body = cal.addBody(
            title = fields.title,
            date = fields.date,
            time = fields.time,
            allDay = fields.allDay,
            endDate = fields.endDate,
            endTime = fields.endTime,
            place = fields.place,
            notes = fields.notes,
            remindMinutes = fields.remind.toIntOrNull(),
            recurrence = fields.recurrence,
        ) ?: return false to "That is not an event yet - check the date and time."
        return when (val r = api.calendarWrite(cal.ADD_PATH, body)) {
            is ApiResult.Ok -> cal.said(r.value).also { (changed, _) ->
                if (changed) _calendarTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not saved. " + describe(r.error))
        }
    }

    /** ONE event changed: its id, and the same fields. Held on a stale link. */
    suspend fun calendarUpdate(
        id: String,
        fields: com.jarvis.client.ui.screens.CalendarFields,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val cal = com.jarvis.client.net.Calendar
        val problem = cal.problem(fields.title, fields.date, fields.time, fields.allDay, fields.endDate, fields.endTime)
        if (problem != null) return false to problem
        val inner = cal.addBody(
            title = fields.title,
            date = fields.date,
            time = fields.time,
            allDay = fields.allDay,
            endDate = fields.endDate,
            endTime = fields.endTime,
            place = fields.place,
            notes = fields.notes,
            remindMinutes = fields.remind.toIntOrNull(),
            recurrence = fields.recurrence,
        ) ?: return false to "That is not an event yet - check the date and time."
        val body = cal.updateBody(id, inner) ?: return false to "That is not one of your events."
        return when (val r = api.calendarWrite(cal.ACT_PATH, body)) {
            is ApiResult.Ok -> cal.said(r.value).also { (changed, _) ->
                if (changed) _calendarTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not saved. " + describe(r.error))
        }
    }

    /**
     * ONE event deleted. Held on a stale link, like every change. Deleting only
     * makes things quieter, so it asks no card - the same argument
     * `/api/schedule/act`'s delete has - but the screen asks "are you sure?"
     * first, because it cannot be undone.
     */
    suspend fun calendarDelete(id: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val cal = com.jarvis.client.net.Calendar
        val body = cal.deleteBody(id) ?: return false to "That is not one of your events."
        return when (val r = api.calendarWrite(cal.ACT_PATH, body)) {
            is ApiResult.Ok -> cal.said(r.value).also { (changed, _) ->
                if (changed) _calendarTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not deleted. " + describe(r.error))
        }
    }

    /**
     * The PC's own ON/OFF switch for the whole calendar. No card either way: it
     * is a preference the owner can change back in one press, the same shape as
     * the Anti-Slop filter and the briefing's senders switch. Held on a stale
     * link like every other change.
     */
    suspend fun calendarSettings(on: Boolean): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val cal = com.jarvis.client.net.Calendar
        return when (val r = api.calendarWrite(cal.SETTINGS_PATH, cal.settingsBody(on))) {
            is ApiResult.Ok -> cal.said(r.value).also { (changed, _) ->
                if (changed) _calendarTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    suspend fun addStandbySchedule(start: String, end: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Schedule.standbyBody(start, end)
            ?: return false to com.jarvis.client.net.Schedule.STANDBY_BAD_TIMES
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not set up. " + describe(r.error))
        }
    }

    /**
     * ONE scheduler job by id - the same read a notification uses to get its
     * words ([com.jarvis.client.net.Schedule.parseOne]). Goals uses this to
     * re-check its own weekly check-in while its card might still be
     * waiting: Goals has no route of its own that hands that state out
     * again once the [acceptGoal] answer that first carried it is gone (see
     * [com.jarvis.client.net.Goals]'s own doc comment). A read: never held.
     */
    suspend fun scheduleJob(id: String): com.jarvis.client.net.Schedule.Job? {
        if (!com.jarvis.client.net.Schedule.validId(id)) return null
        return when (val r = api.scheduleJob(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.parseOne(r.value)
            is ApiResult.Failed -> null
        }
    }

    // -------------------------------------------------------------- Goals ----
    // "Goals: a plan the owner edits, one card per acting step" (the
    // owner's "build it now", 2026-09-27) - see [com.jarvis.client.net.Goals]
    // and ui/screens/GoalsPlate.kt.

    private val _goalsTick = MutableStateFlow(0)

    /**
     * Goes up by one after every change made from this phone, so Brain's
     * "Goals" reads itself again - the same shape as [sharedTick]: there is
     * no push event for a goal changing, so the other app's own edit shows
     * on the next read, Refresh.
     */
    val goalsTick: StateFlow<Int> = _goalsTick.asStateFlow()

    /** `GET /api/goals`. A read: never held. */
    suspend fun goals(): ApiResult<JsonObject> = api.goals()

    /**
     * A new draft, in the owner's own words - with their own plan once they
     * have typed one (or asked Atlas to suggest one first, in ordinary
     * chat, and pasted it in). No card: a draft is content, not action,
     * exactly like an email draft. Held on a stale link (rule 4), like
     * every change. @return whether it was started, the new goal if so, and
     * the sentence to show.
     */
    suspend fun createGoal(
        text: String,
        plan: List<com.jarvis.client.net.Goals.Step>? = null,
    ): Triple<Boolean, com.jarvis.client.net.Goals.Goal?, String> {
        actionBlocker()?.let { return Triple(false, null, it) }
        val result = when (val r = api.goalsWrite(com.jarvis.client.net.Goals.PATH,
            com.jarvis.client.net.Goals.createBody(text, plan))) {
            is ApiResult.Ok -> com.jarvis.client.net.Goals.createdSaid(r.value)
            is ApiResult.Failed -> Triple(false, null, "Not started. " + describe(r.error))
        }
        if (result.first) _goalsTick.update { n -> n + 1 }
        return result
    }

    /**
     * Keeps the owner's edited plan (or the draft exactly as it stood) and
     * starts the weekly check-in - the PC's ONE approval card, the same
     * mechanism a repeating reminder already raises. Held on a stale link;
     * the freshly-raised card is read into [pending] at once, rather than
     * waiting for the next `pending` event, so the Approvals list shows it
     * without a delay. @return whether it was accepted, the accepted goal
     * with its check-in job if so, and the sentence to show.
     */
    suspend fun acceptGoal(
        id: String,
        plan: List<com.jarvis.client.net.Goals.Step>? = null,
    ): Triple<Boolean, com.jarvis.client.net.Goals.Accepted?, String> {
        actionBlocker()?.let { return Triple(false, null, it) }
        if (!com.jarvis.client.net.Goals.validId(id)) return Triple(false, null, "That is not one of your goals.")
        val result = when (val r = api.goalsWrite("/api/goals/$id/accept",
            com.jarvis.client.net.Goals.acceptBody(plan))) {
            is ApiResult.Ok -> com.jarvis.client.net.Goals.acceptedSaid(r.value)
            is ApiResult.Failed -> Triple(false, null, "Not accepted. " + describe(r.error))
        }
        if (result.first) {
            _goalsTick.update { n -> n + 1 }
            refreshPending()
        }
        return result
    }

    /**
     * Marks one step of an active goal done or not - no card, the same
     * shape as ticking off a to-do item. Sent by the step's [stepId] when
     * the PC gave it one, else by [index]. Held on a stale link. @return
     * whether it changed, the updated goal if so, and the sentence to show.
     */
    suspend fun setGoalStep(
        id: String,
        stepId: String,
        index: Int,
        done: Boolean,
    ): Triple<Boolean, com.jarvis.client.net.Goals.Goal?, String> {
        actionBlocker()?.let { return Triple(false, null, it) }
        if (!com.jarvis.client.net.Goals.validId(id)) return Triple(false, null, "That is not one of your goals.")
        val result = when (val r = api.goalsWrite("/api/goals/$id/step",
            com.jarvis.client.net.Goals.stepBody(stepId, index, done))) {
            is ApiResult.Ok -> com.jarvis.client.net.Goals.changedSaid(r.value, doneWord = if (done) "Done." else "Unticked.")
            is ApiResult.Failed -> Triple(false, null, "Not changed. " + describe(r.error))
        }
        if (result.first) _goalsTick.update { n -> n + 1 }
        return result
    }

    /**
     * Stops tracking a goal and deletes its check-in job. No card,
     * immediate - the same rule every "stop tracking this" control in this
     * project follows - and no confirm dialog: the backend's own design
     * requires stopping to be one tap. Held on a stale link, like every
     * change. @return whether it stopped, the stopped goal if so, and the
     * sentence to show.
     */
    suspend fun stopGoal(id: String): Triple<Boolean, com.jarvis.client.net.Goals.Goal?, String> {
        actionBlocker()?.let { return Triple(false, null, it) }
        if (!com.jarvis.client.net.Goals.validId(id)) return Triple(false, null, "That is not one of your goals.")
        val result = when (val r = api.goalsWrite("/api/goals/$id/stop",
            com.jarvis.client.net.Goals.STOP_BODY)) {
            is ApiResult.Ok -> com.jarvis.client.net.Goals.changedSaid(r.value, doneWord = "Stopped.")
            is ApiResult.Failed -> Triple(false, null, "Not changed. " + describe(r.error))
        }
        if (result.first) _goalsTick.update { n -> n + 1 }
        return result
    }

    // ------------------------------------------------- Habits and Mood ----
    // See [com.jarvis.client.net.LifeLog] and ui/screens/HabitsMoodPlate.kt.
    // Cardless: a tick and a mood number are personal logging, and neither
    // store is ever learned from. Every change is held on a stale link.

    private val _lifeLogTick = MutableStateFlow(0)

    /** Goes up by one after every change made from this phone, so both plates read themselves again. */
    val lifeLogTick: StateFlow<Int> = _lifeLogTick.asStateFlow()

    /** `GET /api/habits`. A read: never held. */
    suspend fun habits(): ApiResult<JsonObject> = api.habits()

    /** `GET /api/mood`. A read: never held. */
    suspend fun mood(): ApiResult<JsonObject> = api.mood()

    /** `GET /api/habits/<id>?days=365`. A read: never held. */
    suspend fun habitDays(id: String): ApiResult<JsonObject> =
        if (!com.jarvis.client.net.LifeLog.validHabitId(id)) {
            ApiResult.Failed(com.jarvis.client.net.ApiError.NotFound)
        } else {
            api.habitDays(id)
        }

    /**
     * One habit or mood change: held on a stale link (rule 4), then sent as
     * [path] and [json]. @return whether it worked and the sentence to show -
     * the PC's own refusal sentence as sent.
     */
    private suspend fun lifeLogChange(path: String, json: String, ok: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val result = when (val r = api.goalsWrite(path, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.LifeLog.said(r.value, ok)
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
        if (result.first) _lifeLogTick.update { n -> n + 1 }
        return result
    }

    /** A new habit, in the owner's own words. No card. */
    suspend fun addHabit(text: String): Pair<Boolean, String> =
        lifeLogChange(
            com.jarvis.client.net.LifeLog.HABITS_PATH,
            com.jarvis.client.net.LifeLog.createBody(text),
            "Added.",
        )

    /** Today's tick for one habit. The PC chooses the day. No card. */
    suspend fun tickHabit(id: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.LifeLog.validHabitId(id)) return false to com.jarvis.client.net.LifeLog.ALREADY_GONE
        return lifeLogChange(
            com.jarvis.client.net.LifeLog.tickPath(id),
            com.jarvis.client.net.LifeLog.TICK_BODY,
            "Ticked.",
        )
    }

    /** Takes back today's tick (a mistaken tap). No card. */
    suspend fun untickHabit(id: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.LifeLog.validHabitId(id)) return false to com.jarvis.client.net.LifeLog.ALREADY_GONE
        return lifeLogChange(
            com.jarvis.client.net.LifeLog.untickPath(id),
            com.jarvis.client.net.LifeLog.EMPTY_BODY,
            "Tick taken back.",
        )
    }

    /** Stops tracking a habit; every tick stays. No card, immediate, no confirm dialog. */
    suspend fun stopHabit(id: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.LifeLog.validHabitId(id)) return false to com.jarvis.client.net.LifeLog.ALREADY_GONE
        return lifeLogChange(
            com.jarvis.client.net.LifeLog.stopPath(id),
            com.jarvis.client.net.LifeLog.EMPTY_BODY,
            "Stopped. Every tick stays on your list.",
        )
    }

    /** Today's mood, a whole number from 1 to 5, with optional words. A second entry that day replaces the first. */
    suspend fun logMood(value: Int, words: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.LifeLog.validMood(value)) return false to "A mood entry is a whole number from 1 to 5."
        return lifeLogChange(
            com.jarvis.client.net.LifeLog.MOOD_PATH,
            com.jarvis.client.net.LifeLog.moodBody(value, words),
            "Saved for today.",
        )
    }

    /** Removes today's mood entry. No card, immediate. */
    suspend fun clearMood(): Pair<Boolean, String> =
        lifeLogChange(
            com.jarvis.client.net.LifeLog.MOOD_PATH,
            com.jarvis.client.net.LifeLog.CLEAR_MOOD_BODY,
            "Removed.",
        )

    // ----------------------------------------------------------- Trackers ----
    // See [com.jarvis.client.net.Trackers] and ui/screens/TrackersPlate.kt. The
    // same store chat writes ("log 40 dollars of gas"). Cardless, like Mood:
    // an entry is personal logging. Every change is held on a stale link, and
    // the screen asks "are you sure" before a whole tracker is deleted.

    /** `GET /api/trackers`. A read: never held. */
    suspend fun trackers(): ApiResult<JsonObject> = api.trackers()

    /** ONE tracker change ([com.jarvis.client.net.Trackers]'s bodies), held on a stale link. */
    suspend fun trackerChange(json: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val result = when (val r = api.goalsWrite(com.jarvis.client.net.Trackers.PATH, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Trackers.said(r.value)
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
        if (result.first) _lifeLogTick.update { n -> n + 1 }
        return result
    }

    // ------------------------------------------------------ Workout coach ----
    // See [com.jarvis.client.net.Workout] and ui/screens/WorkoutPlate.kt. Step 1
    // of seven: the owner's own training style and the coach's settings.
    // Cardless: it is personal logging, and the store is never learned from.
    // Every change is held on a stale link.

    private val _workoutTick = MutableStateFlow(0)

    /** Goes up by one after every change made from this phone, so the plate reads itself again. */
    val workoutTick: StateFlow<Int> = _workoutTick.asStateFlow()

    /** `GET /api/workout/profile`. A read: never held. */
    suspend fun workout(): ApiResult<JsonObject> = api.workout()

    private suspend fun workoutChange(json: String, ok: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val result = when (val r = api.goalsWrite(com.jarvis.client.net.Workout.PROFILE_PATH, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Workout.said(r.value, ok)
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
        if (result.first) _workoutTick.update { n -> n + 1 }
        return result
    }

    /** Saves only the fields in [json] (built by [com.jarvis.client.net.Workout.changedBody]). No card. */
    suspend fun saveWorkout(json: String): Pair<Boolean, String> =
        workoutChange(json, "Saved your workout style.")

    /** Forgets the style and puts every setting back to the start. No card, immediate. */
    suspend fun clearWorkout(): Pair<Boolean, String> =
        workoutChange(com.jarvis.client.net.Workout.CLEAR_BODY, "Cleared. Your settings are back to the start.")

    /** `GET /api/workout/log?days=7` (step 2). A read: never held. */
    suspend fun workoutLog(): ApiResult<JsonObject> = api.workoutLog()

    /** `GET /api/workout/progress?days=90` (step 3). A read: never held. */
    suspend fun workoutProgress(): ApiResult<JsonObject> = api.workoutProgress()

    /** `GET /api/workout/ideas` (step 4). A read: never held. The owner decides. */
    suspend fun workoutIdeas(): ApiResult<JsonObject> = api.workoutIdeas()

    private suspend fun workoutLogChange(json: String, ok: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val result = when (val r = api.goalsWrite(com.jarvis.client.net.Workout.LOG_PATH, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Workout.logSaid(r.value, ok)
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
        if (result.first) _workoutTick.update { n -> n + 1 }
        return result
    }

    /** Logs one entry (built by [com.jarvis.client.net.Workout.entryBody]). No card. Held on a stale link. */
    suspend fun logWorkout(json: String): Pair<Boolean, String> = workoutLogChange(json, "Logged.")

    /** Removes one log entry. No card, immediate. Held on a stale link. */
    suspend fun deleteWorkoutEntry(id: Long): Pair<Boolean, String> =
        workoutLogChange(com.jarvis.client.net.Workout.deleteBody(id), "Removed that entry.")

    // --------------------------------------------------------------- Quiz ----
    // "Quiz me on a text" (docs/STUDY-FROM-TEXT-DESIGN.md sections 3 and 11) -
    // see [com.jarvis.client.net.Quiz] and ui/screens/QuizPlate.kt. The open
    // quiz is held HERE, in memory only, so leaving Brain and coming back
    // does not orphan it on the PC. Nothing is written to disk: not the
    // pasted text (it is never kept at all), not the questions, not an
    // answer or a mark.

    private val _quiz = MutableStateFlow<com.jarvis.client.net.Quiz.Session?>(null)

    /** The quiz that is open on the PC, if this phone started one. Process memory only. */
    val quiz: StateFlow<com.jarvis.client.net.Quiz.Session?> = _quiz.asStateFlow()

    /** Drops the open quiz from this phone's memory (it is already gone on the PC, or being stopped). */
    fun forgetQuiz() {
        _quiz.value = null
        _youtubeNote.value = null
    }

    private val _spanishSupported = MutableStateFlow<Boolean?>(null)

    /**
     * Whether the PC's quiz knows Spanish practice: null until a quiz reply has
     * been seen, false when a reply had no "mode" (an older PC, contract C2).
     */
    val spanishSupported: StateFlow<Boolean?> = _spanishSupported.asStateFlow()

    private val _spanishNotice = MutableStateFlow<String?>(null)

    /**
     * The PC's own Spanish crisis-words notice, as it last sent it (never a
     * copy written on this phone). Process memory only.
     */
    val spanishNotice: StateFlow<String?> = _spanishNotice.asStateFlow()

    /** Holds [q] as the open quiz and notes what its reply said about Spanish practice. */
    private fun adoptQuiz(q: com.jarvis.client.net.Quiz.Session) {
        _quiz.value = q
        _spanishSupported.value = q.modeKnown
        q.notice?.let { _spanishNotice.value = it }
    }

    /**
     * Finishes the quiz AND keeps the ticked questions in a deck (contract C2/C3).
     * Nothing is sent until the owner taps "Keep and finish". No card: the owner's
     * own tap is the yes, and the Keep sheet listed every word first. Held on a
     * stale link. On success the quiz is gone here; on a crisis phrase in a back
     * nothing is kept and the quiz stays open (its new state is held); on any
     * failure the quiz stays open. @return the outcome, whose `code` is the PC's
     * error code (a `deck_not_found` makes the caller read the decks again).
     */
    suspend fun keepQuiz(
        deck: String?,
        newDeck: String?,
        cards: List<com.jarvis.client.net.Quiz.KeepCard>,
    ): com.jarvis.client.net.Quiz.Outcome<com.jarvis.client.net.Quiz.Finished> {
        actionBlocker()?.let { return com.jarvis.client.net.Quiz.Outcome(false, null, it) }
        val id = _quiz.value?.id
        if (id == null || !com.jarvis.client.net.Quiz.validId(id)) {
            return com.jarvis.client.net.Quiz.Outcome(
                false, null, com.jarvis.client.net.Quiz.messageFor(com.jarvis.client.net.Quiz.E_NOT_FOUND).orEmpty(),
                gone = true,
            )
        }
        val body = com.jarvis.client.net.Quiz.keepBody(deck, newDeck, cards)
            ?: return com.jarvis.client.net.Quiz.Outcome(
                false, null, com.jarvis.client.net.Quiz.keepMessageFor("nothing_to_keep").orEmpty(),
            )
        val out = when (val r = api.quizCall("/api/quiz/$id/finish", body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quiz.finishedKeepSaid(r.value)
            is ApiResult.Failed -> return com.jarvis.client.net.Quiz.Outcome(false, null, "Not kept. " + describe(r.error))
        }
        val result = out.value
        if (out.ok && result != null) {
            val open = result.quiz
            if (result.crisis != null && open != null) {
                adoptQuiz(open)
            } else {
                _quiz.value = null
                _decksTick.update { n -> n + 1 }
            }
        } else if (out.gone) {
            _quiz.value = null
        }
        return out
    }

    /**
     * Sends the pasted text to the PC and takes the questions it writes. No
     * card: the owner's own words, the local model only. Held on a stale
     * link (rule 4). @return whether it started, and the sentence to show.
     */
    suspend fun startQuiz(
        text: String,
        count: Int = com.jarvis.client.net.Quiz.DEFAULT_COUNT,
        mode: String = com.jarvis.client.net.Quiz.MODE_TEXT,
        level: String = com.jarvis.client.net.Quiz.DEFAULT_LEVEL,
        exercise: String = com.jarvis.client.net.Quiz.DEFAULT_EXERCISE,
        topic: String = "",
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val spanish = mode == com.jarvis.client.net.Quiz.MODE_SPANISH
        // Spanish practice's text is optional: blank means the model writes the sentences.
        val textOk = if (spanish) com.jarvis.client.net.Quiz.validSpanishText(text)
        else com.jarvis.client.net.Quiz.validText(text)
        if (!textOk) {
            return false to (com.jarvis.client.net.Quiz.messageFor(
                if (text.trim().length < com.jarvis.client.net.Quiz.MIN_TEXT) com.jarvis.client.net.Quiz.E_TEXT_SHORT
                else com.jarvis.client.net.Quiz.E_TEXT_LONG,
            ) ?: "That text does not fit.")
        }
        if (!com.jarvis.client.net.Quiz.validCount(count)) {
            return false to (com.jarvis.client.net.Quiz.messageFor(com.jarvis.client.net.Quiz.E_BAD_COUNT) ?: "")
        }
        val body = if (spanish) com.jarvis.client.net.Quiz.startSpanishBody(text, level, exercise, topic, count)
        else com.jarvis.client.net.Quiz.startBody(text, count)
        val out = when (val r = api.quizCall("/api/quiz", body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quiz.startedSaid(r.value)
            is ApiResult.Failed -> return false to ("Not started. " + describe(r.error))
        }
        val q = out.value
        if (out.ok && q != null) {
            _spanishSupported.value = q.modeKnown
            if (spanish && !q.modeKnown) {
                // An older PC ignored "mode" and opened an ordinary quiz: close it
                // again (best effort) and say so; only Text mode is offered from now on.
                if (com.jarvis.client.net.Quiz.validId(q.id)) {
                    api.quizCall("/api/quiz/${q.id}/stop", com.jarvis.client.net.Quiz.EMPTY_BODY)
                }
                return false to com.jarvis.client.net.Quiz.OLD_PC
            }
            adoptQuiz(q)
            return true to ""
        }
        return false to out.said
    }

    /**
     * Reads the open quiz again from the PC (a read: never held). If the PC
     * no longer has it (60 minutes unused, a restart), it is forgotten here
     * too. @return the sentence to show, or null when all is well.
     */
    suspend fun refreshQuiz(): String? {
        val id = _quiz.value?.id ?: return null
        if (!com.jarvis.client.net.Quiz.validId(id)) return null
        return when (val r = api.quizCall("/api/quiz/$id", null)) {
            is ApiResult.Ok -> {
                val out = com.jarvis.client.net.Quiz.readSaid(r.value)
                val q = out.value
                when {
                    out.ok && q != null -> {
                        adoptQuiz(q)
                        null
                    }
                    out.gone -> {
                        _quiz.value = null
                        out.said
                    }
                    else -> out.said
                }
            }
            is ApiResult.Failed -> noticeFor(r.error)
        }
    }

    /**
     * Sends one typed answer to be marked against the passage. No card. Held
     * on a stale link. @return the answer if it was checked (a mark, or for a crisis
     * answer the PC's own help words and no mark - JARVIS-API 98.4), and the
     * sentence to show when it was not. The quiz held here moves on with it.
     */
    suspend fun answerQuiz(n: Int, answer: String): Pair<com.jarvis.client.net.Quiz.Answer?, String> {
        actionBlocker()?.let { return null to it }
        val id = _quiz.value?.id
        if (id == null || !com.jarvis.client.net.Quiz.validId(id)) {
            return null to (com.jarvis.client.net.Quiz.messageFor(com.jarvis.client.net.Quiz.E_NOT_FOUND) ?: "")
        }
        if (!com.jarvis.client.net.Quiz.validAnswer(answer)) {
            return null to (com.jarvis.client.net.Quiz.messageFor(
                if (answer.trim().isEmpty()) com.jarvis.client.net.Quiz.E_ANSWER_EMPTY
                else com.jarvis.client.net.Quiz.E_ANSWER_LONG,
            ) ?: "")
        }
        val out = when (val r = api.quizCall("/api/quiz/$id/answer",
            com.jarvis.client.net.Quiz.answerBody(n, answer))) {
            is ApiResult.Ok -> com.jarvis.client.net.Quiz.answeredSaid(r.value)
            is ApiResult.Failed -> return null to ("Not checked. " + describe(r.error))
        }
        val result = out.value
        if (out.ok && result != null) {
            adoptQuiz(result.quiz)
            return result to ""
        }
        if (out.gone) _quiz.value = null
        return null to out.said
    }

    /**
     * Ends the quiz and takes the short "look at these again" summary. The PC
     * deletes the session. Held on a stale link. @return the summary if it
     * finished, and the sentence to show when it did not.
     */
    suspend fun finishQuiz(): Pair<com.jarvis.client.net.Quiz.Summary?, String> {
        actionBlocker()?.let { return null to it }
        val id = _quiz.value?.id
        if (id == null || !com.jarvis.client.net.Quiz.validId(id)) {
            return null to (com.jarvis.client.net.Quiz.messageFor(com.jarvis.client.net.Quiz.E_NOT_FOUND) ?: "")
        }
        val out = when (val r = api.quizCall("/api/quiz/$id/finish",
            com.jarvis.client.net.Quiz.EMPTY_BODY)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quiz.finishedSaid(r.value)
            is ApiResult.Failed -> return null to ("Not finished. " + describe(r.error))
        }
        val s = out.value
        if (out.ok && s != null) {
            _quiz.value = null
            return s to ""
        }
        if (out.gone) _quiz.value = null
        return null to out.said
    }

    /**
     * Stops the quiz and forgets it: the PC deletes the session. Held on a
     * stale link. @return whether it stopped, and the sentence to show.
     */
    suspend fun stopQuiz(): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val id = _quiz.value?.id
        if (id == null || !com.jarvis.client.net.Quiz.validId(id)) {
            _quiz.value = null
            return true to "Stopped. Nothing was kept."
        }
        val out = when (val r = api.quizCall("/api/quiz/$id/stop",
            com.jarvis.client.net.Quiz.EMPTY_BODY)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quiz.stoppedSaid(r.value)
            is ApiResult.Failed -> return false to ("Not stopped. " + describe(r.error))
        }
        // "Not found" means it is already gone on the PC: that is what stopping wanted.
        if (out.ok || out.gone) {
            _quiz.value = null
            return true to "Stopped. Nothing was kept."
        }
        return false to out.said
    }

    // ------------------------------------------------- Quiz on a video ----
    // "Quiz me on a YouTube video" (docs/STUDY-FROM-TEXT-DESIGN.md section 14,
    // JARVIS-API section 112) - see [com.jarvis.client.net.Youtube] and the block
    // at the foot of ui/screens/QuizPlate.kt. The link is sent ONCE, in the body
    // of the start call, and is not kept here: only the PC's request (whose `link`
    // is the canonical address its card shows) is held, in process memory, while
    // it is open. Nothing is written to disk, logged or put in a notification.

    private val _youtube = MutableStateFlow<com.jarvis.client.net.Youtube.Request?>(null)

    /** The YouTube request that is open on the PC (waiting, fetching or writing). Process memory only. */
    val youtube: StateFlow<com.jarvis.client.net.Youtube.Request?> = _youtube.asStateFlow()

    private val _youtubeAvailable = MutableStateFlow<Boolean?>(null)

    /** Whether the PC has YouTube quizzes: null until a read answered, false on a 404 or 503. */
    val youtubeAvailable: StateFlow<Boolean?> = _youtubeAvailable.asStateFlow()

    private val _youtubeNote = MutableStateFlow<Pair<String, String>?>(null)

    /**
     * For a quiz that covers only the first part of a long video: (the quiz's id,
     * the PC's own sentence). Shown above the questions of that quiz only.
     */
    val youtubeNote: StateFlow<Pair<String, String>?> = _youtubeNote.asStateFlow()

    /** When a state this phone does not know was first seen (uptime ms), else null. */
    private var youtubeUnknownSince: Long? = null

    /** What one poll came to: [done] ends the polling, [said] is the sentence to show (or null). */
    data class YoutubePoll(val done: Boolean, val said: String?)

    /**
     * Reads `GET /api/youtube` (a read: never held on a stale link): whether the
     * PC has the feature, and picks up a request already in flight (for example
     * after the app restarted). It never starts anything.
     */
    suspend fun youtubeCheck() {
        when (val r = api.quizCall(com.jarvis.client.net.Youtube.PATH, null)) {
            is ApiResult.Ok -> {
                val reply = r.value
                if (com.jarvis.client.net.Youtube.missing(reply)) {
                    _youtubeAvailable.value = false
                    return
                }
                val info = reply.body?.let(com.jarvis.client.net.Youtube::parseInfo) ?: return
                _youtubeAvailable.value = info.available
                val latest = info.latest
                if (info.available && _youtube.value == null && latest != null &&
                    com.jarvis.client.net.Youtube.keepPolling(latest.phase)
                ) {
                    _youtube.value = latest
                }
            }
            is ApiResult.Failed -> Unit
        }
    }

    /** Forgets the open request here (it is over, or the PC no longer has it). */
    private fun endYoutube() {
        _youtube.value = null
        youtubeUnknownSince = null
    }

    /**
     * Sends the pasted link to the PC, which raises ONE approval card. Held on a
     * stale link (rule 4). The link goes in the body only and is not kept.
     * @return whether a card is now waiting, and the sentence to show.
     */
    suspend fun startYoutube(link: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        if (!com.jarvis.client.net.Youtube.canStart(link)) return false to "Paste a video link first."
        val body = com.jarvis.client.net.Youtube.startBody(link)
        val out = when (val r = api.quizCall(com.jarvis.client.net.Youtube.QUIZ_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Youtube.startedSaid(r.value)
            is ApiResult.Failed -> return false to ("Not started. " + describe(r.error))
        }
        val req = out.request
        if (out.ok && req != null) {
            youtubeUnknownSince = null
            _youtubeNote.value = null
            _youtube.value = req
            return true to out.said
        }
        return false to out.said
    }

    /**
     * One poll of the open request (a read: never held). On `ready` the quiz
     * opens as the ordinary quiz; on any end the PC's own sentence comes back
     * and the request is forgotten, so the link field is offered again. An
     * unknown state keeps polling, for at most 3 minutes.
     */
    suspend fun pollYoutube(): YoutubePoll {
        val cur = _youtube.value ?: return YoutubePoll(true, null)
        if (!com.jarvis.client.net.Youtube.validId(cur.id)) {
            endYoutube()
            return YoutubePoll(true, null)
        }
        val r = api.quizCall("${com.jarvis.client.net.Youtube.PATH}/${cur.id}", null)
        if (r is ApiResult.Failed) return YoutubePoll(false, noticeFor(r.error))
        val out = com.jarvis.client.net.Youtube.readSaid((r as ApiResult.Ok).value)
        val req = out.request
        if (!out.ok || req == null) {
            // The PC no longer has it, or a ready request had nothing readable in it: over.
            if (out.gone || req != null) {
                endYoutube()
                return YoutubePoll(true, out.said)
            }
            return YoutubePoll(false, out.said)
        }
        when (req.phase) {
            com.jarvis.client.net.Youtube.Phase.READY -> {
                val quiz = req.quiz
                endYoutube()
                if (quiz != null) {
                    adoptQuiz(quiz)
                    val note = com.jarvis.client.net.Youtube.truncatedNote(req)
                    _youtubeNote.value = if (note != null) quiz.id to note else null
                }
                return YoutubePoll(true, null)
            }
            com.jarvis.client.net.Youtube.Phase.ENDED -> {
                endYoutube()
                return YoutubePoll(true, out.said)
            }
            else -> {
                _youtube.value = req
                if (com.jarvis.client.net.Youtube.isKnown(req.state)) {
                    youtubeUnknownSince = null
                } else {
                    val now = android.os.SystemClock.elapsedRealtime()
                    val since = youtubeUnknownSince ?: now
                    youtubeUnknownSince = since
                    if (com.jarvis.client.net.Youtube.giveUpOnUnknown(since, now)) {
                        endYoutube()
                        return YoutubePoll(true, out.said)
                    }
                }
                return YoutubePoll(false, null)
            }
        }
    }

    /**
     * Withdraws the card while it is still waiting. Never held on a stale link
     * (it only ever makes things safer). @return the sentence to show.
     */
    suspend fun cancelYoutube(): String {
        val cur = _youtube.value ?: return ""
        if (!com.jarvis.client.net.Youtube.validId(cur.id)) {
            endYoutube()
            return ""
        }
        return when (val r = api.quizCall("${com.jarvis.client.net.Youtube.PATH}/${cur.id}/cancel", com.jarvis.client.net.Youtube.EMPTY_BODY)) {
            is ApiResult.Ok -> {
                val out = com.jarvis.client.net.Youtube.cancelledSaid(r.value)
                val req = out.request
                when {
                    out.gone -> endYoutube()
                    out.ok && req != null && req.phase == com.jarvis.client.net.Youtube.Phase.ENDED -> endYoutube()
                    out.ok && req != null -> _youtube.value = req
                }
                out.said
            }
            is ApiResult.Failed -> "Not cancelled. " + describe(r.error)
        }
    }

    // ------------------------------------------------ Watch a video together ----
    // docs/WATCH-TOGETHER-DESIGN.md, JARVIS-API section 265 - see
    // [com.jarvis.client.net.WatchAlong]. Process memory only.

    private val _watchAlong = MutableStateFlow<com.jarvis.client.net.WatchAlong.View?>(null)

    /** What is being watched, as the PC last said it; null until it was read. */
    val watchAlong: StateFlow<com.jarvis.client.net.WatchAlong.View?> = _watchAlong.asStateFlow()

    /** Reads `GET /api/watch-along` (a read: never held). A failed read changes nothing. */
    suspend fun refreshWatchAlong() {
        api.quizCall(com.jarvis.client.net.WatchAlong.PATH, null).onOk { reply ->
            com.jarvis.client.net.WatchAlong.read(reply)?.let { _watchAlong.value = it }
        }
    }

    /**
     * ONE thing about the video: a body [com.jarvis.client.net.WatchAlong] made.
     * Everything but Stop is held on a stale link (rule 4). A quiz that comes back
     * opens as the ordinary quiz.
     */
    suspend fun watchAlongDo(body: String): com.jarvis.client.net.WatchAlong.Answer {
        val refuse = if (body == com.jarvis.client.net.WatchAlong.stopBody()) null else actionBlocker()
        if (refuse != null) return com.jarvis.client.net.WatchAlong.Answer(false, refuse, null)
        return when (val r = api.quizCall(com.jarvis.client.net.WatchAlong.PATH, body)) {
            is ApiResult.Ok -> {
                val out = com.jarvis.client.net.WatchAlong.answer(r.value)
                out.view?.let { _watchAlong.value = it }
                out.quiz?.let(::adoptQuiz)
                out
            }
            is ApiResult.Failed -> com.jarvis.client.net.WatchAlong.Answer(false, describe(r.error), null)
        }
    }

    /**
     * The steps of a one-sentence request that only this phone can take. Taken from
     * the PC once, and what really happened is told back. Held on a stale link
     * (rule 4): the PC then says this phone did not answer.
     */
    private suspend fun takeWatchSteps() {
        val context = appContext ?: return
        if (actionBlocker() != null) return
        val path = com.jarvis.client.net.WatchAlong.PATH
        val got = api.quizCall(path, com.jarvis.client.net.WatchAlong.takeStepsBody())
        if (got !is ApiResult.Ok || got.value.code !in 200..299) return
        val steps = com.jarvis.client.net.WatchAlong.steps(got.value.body) ?: return
        val (open, icon) = com.jarvis.client.service.WatchSteps.run(context, steps)
        api.quizCall(path, com.jarvis.client.net.WatchAlong.didBody(open, icon))
        refreshWatchAlong()
    }

    /**
     * While the PC follows a video on THIS phone, tells it where the video is: on a
     * pause, a play or a skip, and every 15 seconds. Ends with the caller's
     * coroutine, so nothing is read when no video is followed here.
     */
    private suspend fun sayWhereTheVideoIs() {
        val context = appContext ?: return
        var sent: com.jarvis.client.net.WatchAlong.Player? = null
        var sentAt = 0L
        while (true) {
            val now = com.jarvis.client.service.WatchClock.read(context)
            val ago = android.os.SystemClock.elapsedRealtime() - sentAt
            if (now != null && com.jarvis.client.net.WatchAlong.worthSaying(sent, ago, now)) {
                val r = api.quizCall(
                    com.jarvis.client.net.WatchAlong.PATH, com.jarvis.client.net.WatchAlong.clockBody(now),
                )
                if (r is ApiResult.Ok) {
                    sent = now
                    sentAt = android.os.SystemClock.elapsedRealtime()
                    // The PC is not following this phone any more: read what it is doing.
                    if (r.value.code !in 200..299) refreshWatchAlong()
                }
            }
            delay(com.jarvis.client.net.WatchAlong.READ_EVERY_MS)
        }
    }

    // ---------------------------------------------------- Cloud quiz grading ----
    // "Grade this better" (docs/STUDY-FROM-TEXT-DESIGN.md section 15, JARVIS-API 113)
    // see [com.jarvis.client.net.QuizCloud].

    private val _quizCloudInfo = MutableStateFlow<com.jarvis.client.net.QuizCloud.Info?>(null)
    val quizCloudInfo: StateFlow<com.jarvis.client.net.QuizCloud.Info?> = _quizCloudInfo.asStateFlow()

    private val _quizCloud = MutableStateFlow<com.jarvis.client.net.QuizCloud.Request?>(null)
    val quizCloud: StateFlow<com.jarvis.client.net.QuizCloud.Request?> = _quizCloud.asStateFlow()

    private var quizCloudUnknownSince: Long? = null

    data class QuizCloudPoll(val done: Boolean, val said: String?)

    suspend fun refreshQuizCloud() {
        when (val r = api.quizCall(com.jarvis.client.net.QuizCloud.PATH, null)) {
            is ApiResult.Ok -> {
                if (!com.jarvis.client.net.QuizCloud.missing(r.value)) {
                    val info = r.value.body?.let(com.jarvis.client.net.QuizCloud::parseInfo)
                    _quizCloudInfo.value = info
                    info?.latest?.let { l ->
                        if (com.jarvis.client.net.QuizCloud.keepPolling(l.phase)) {
                            _quizCloud.value = l
                        }
                    }
                }
            }
            is ApiResult.Failed -> Unit
        }
    }

    private fun endQuizCloud() {
        _quizCloud.value = null
        quizCloudUnknownSince = null
    }

    suspend fun startQuizCloud(quizId: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.QuizCloud.gradeBody(quizId)
        val out = when (val r = api.quizCall(com.jarvis.client.net.QuizCloud.GRADE_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.QuizCloud.requestSaid(r.value, "Not started.")
            is ApiResult.Failed -> return false to ("Not started. " + describe(r.error))
        }
        val req = out.request
        if (out.ok && req != null) {
            quizCloudUnknownSince = null
            _quizCloud.value = req
            return true to out.said
        }
        return false to out.said
    }

    suspend fun pollQuizCloud(): QuizCloudPoll {
        val cur = _quizCloud.value ?: return QuizCloudPoll(true, null)
        if (!com.jarvis.client.net.QuizCloud.validId(cur.id)) {
            endQuizCloud()
            return QuizCloudPoll(true, null)
        }
        val r = api.quizCall("${com.jarvis.client.net.QuizCloud.PATH}/${cur.id}", null)
        if (r is ApiResult.Failed) return QuizCloudPoll(false, noticeFor(r.error))
        val out = com.jarvis.client.net.QuizCloud.requestSaid((r as ApiResult.Ok).value, "Not read.")
        val req = out.request
        if (!out.ok || req == null) {
            if (out.gone || req != null) {
                endQuizCloud()
                return QuizCloudPoll(true, out.said)
            }
            return QuizCloudPoll(false, out.said)
        }
        when (req.phase) {
            com.jarvis.client.net.QuizCloud.Phase.READY -> {
                val quiz = req.quiz
                endQuizCloud()
                if (quiz != null) {
                    adoptQuiz(quiz)
                } else {
                    refreshQuiz()
                }
                return QuizCloudPoll(true, out.said)
            }
            com.jarvis.client.net.QuizCloud.Phase.ENDED -> {
                endQuizCloud()
                return QuizCloudPoll(true, out.said)
            }
            else -> {
                _quizCloud.value = req
                if (com.jarvis.client.net.QuizCloud.isKnown(req.state)) {
                    quizCloudUnknownSince = null
                } else {
                    val now = android.os.SystemClock.elapsedRealtime()
                    val since = quizCloudUnknownSince ?: now
                    quizCloudUnknownSince = since
                    if (com.jarvis.client.net.QuizCloud.giveUpOnUnknown(since, now)) {
                        endQuizCloud()
                        return QuizCloudPoll(true, out.said)
                    }
                }
                return QuizCloudPoll(false, null)
            }
        }
    }

    suspend fun cancelQuizCloud(): String {
        val cur = _quizCloud.value ?: return ""
        if (!com.jarvis.client.net.QuizCloud.validId(cur.id)) {
            endQuizCloud()
            return ""
        }
        val r = api.quizCall("${com.jarvis.client.net.QuizCloud.PATH}/${cur.id}/cancel", com.jarvis.client.net.QuizCloud.EMPTY_BODY)
        if (r is ApiResult.Failed) return noticeFor(r.error)
        val out = com.jarvis.client.net.QuizCloud.requestSaid((r as ApiResult.Ok).value, "Not cancelled.")
        if (out.request != null) {
            if (out.request.phase == com.jarvis.client.net.QuizCloud.Phase.ENDED) endQuizCloud()
            else _quizCloud.value = out.request
        }
        return out.said
    }

    // ------------------------------------------------------- Study decks ----
    // "My study decks" (docs/QUIZ-DECKS-DESIGN.md, contract C1-C6) - see
    // [com.jarvis.client.net.Decks] and ui/screens/DecksPlate.kt. The PC keeps
    // every deck, sealed; this phone keeps NOTHING: no card text in a file,
    // a preference or a database. Every write is held on a stale link (rule 4);
    // reads are not. No approval card: the owner's own tap is the yes.

    private val _decksTick = MutableStateFlow(0)

    /**
     * Goes up by one after every change made from this phone (and after a
     * quiz's Keep), so "My study decks" reads itself again - the same shape as
     * [goalsTick].
     */
    val decksTick: StateFlow<Int> = _decksTick.asStateFlow()

    private suspend fun <T> decksRead(
        path: String?,
        lead: String,
        said: (com.jarvis.client.net.Decks.Reply) -> com.jarvis.client.net.Decks.Outcome<T>,
    ): com.jarvis.client.net.Decks.Outcome<T> {
        if (path == null) return com.jarvis.client.net.Decks.blocked("$lead That is not one of your decks.")
        return when (val r = api.decksCall(path, null)) {
            is ApiResult.Ok -> said(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.Decks.blocked("$lead " + describe(r.error))
        }
    }

    private suspend fun <T> decksWrite(
        path: String?,
        body: String?,
        lead: String,
        said: (com.jarvis.client.net.Decks.Reply) -> com.jarvis.client.net.Decks.Outcome<T>,
    ): com.jarvis.client.net.Decks.Outcome<T> {
        actionBlocker()?.let { return com.jarvis.client.net.Decks.blocked(it) }
        if (path == null || body == null) {
            return com.jarvis.client.net.Decks.blocked("$lead That does not look right.")
        }
        val out = when (val r = api.decksCall(path, body)) {
            is ApiResult.Ok -> said(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.Decks.blocked("$lead " + describe(r.error))
        }
        if (out.ok) _decksTick.update { n -> n + 1 }
        return out
    }

    /** `GET /api/decks`: the deck list, the day's counts and the `line`. A read: never held. */
    suspend fun decksList(): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.DeckList> =
        decksRead("/api/decks", "Not read.", com.jarvis.client.net.Decks::listSaid)

    /** `POST /api/decks`: a new, empty deck. */
    suspend fun decksCreate(name: String): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Deck> {
        val ok = com.jarvis.client.net.Decks.validName(name)
        return decksWrite("/api/decks", if (ok) com.jarvis.client.net.Decks.createBody(name) else null, "Not made.") {
            com.jarvis.client.net.Decks.deckSaid(it, "Not made.")
        }
    }

    /** `POST /api/decks/settings`: "New cards a day", 0 to 20. */
    suspend fun decksSetPerDay(n: Int): com.jarvis.client.net.Decks.Outcome<Int> =
        decksWrite(
            "/api/decks/settings",
            if (com.jarvis.client.net.Decks.validPerDay(n)) com.jarvis.client.net.Decks.settingsBody(n) else null,
            "Not changed.",
            com.jarvis.client.net.Decks::perDaySaid,
        )

    /** `POST /api/decks/{id}/act`: `pause`, `resume` or `delete` (delete after the owner's "are you sure?"). */
    suspend fun decksAct(id: String, op: String): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Acted> =
        decksWrite(
            com.jarvis.client.net.Decks.deckActPath(id), com.jarvis.client.net.Decks.deckActBody(op), "Not changed.",
        ) { com.jarvis.client.net.Decks.actedSaid(it, "Not changed.") }

    /** `POST /api/decks/{id}/act`, `rename`. The desktop's Edit on a deck row does the same. */
    suspend fun decksRename(id: String, name: String): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Acted> =
        decksWrite(
            com.jarvis.client.net.Decks.deckActPath(id),
            if (com.jarvis.client.net.Decks.validName(name)) com.jarvis.client.net.Decks.renameBody(name) else null,
            "Not changed.",
        ) { com.jarvis.client.net.Decks.actedSaid(it, "Not changed.") }

    /** `GET /api/decks/{id}/cards`. A read. */
    suspend fun decksCards(id: String): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.DeckCards> =
        decksRead(com.jarvis.client.net.Decks.cardsPath(id), "Not read.", com.jarvis.client.net.Decks::cardsSaid)

    /** `POST /api/decks/{id}/cards/{cid}/act`, `edit`. */
    suspend fun decksCardEdit(
        id: String,
        cid: String,
        front: String,
        back: String,
    ): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.CardFull> {
        val ok = com.jarvis.client.net.Decks.validFront(front) && com.jarvis.client.net.Decks.validBack(back)
        return decksWrite(
            com.jarvis.client.net.Decks.cardActPath(id, cid),
            if (ok) com.jarvis.client.net.Decks.cardEditBody(front, back) else null,
            "Not saved.",
        ) { com.jarvis.client.net.Decks.cardSaid(it, "Not saved.") }
    }

    /** `POST /api/decks/{id}/cards/{cid}/act`, `delete` (after the owner's "are you sure?"). */
    suspend fun decksCardDelete(id: String, cid: String): com.jarvis.client.net.Decks.Outcome<Unit> =
        decksWrite(
            com.jarvis.client.net.Decks.cardActPath(id, cid), com.jarvis.client.net.Decks.CARD_DELETE_BODY, "Not deleted.",
        ) { com.jarvis.client.net.Decks.deletedSaid(it, "Not deleted.") }

    /** `GET /api/review[?deck=]`: the next card and the state. A read: never held. */
    suspend fun reviewStart(deck: String?): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Review> =
        decksRead(com.jarvis.client.net.Decks.reviewPath(deck), "Not read.", com.jarvis.client.net.Decks::reviewSaid)

    /**
     * `POST /api/review/reveal`: show the back. Required before a rating.
     *
     * [answer] is the owner's typed attempt when they tapped "Mark my answer"
     * (slice 22B): the PC marks it with its own deterministic grader in the
     * same reply ([Reveal.grade]). Null sends none, exactly as before - the
     * text is never sent any other way, and the phone never listens.
     */
    suspend fun reviewReveal(
        card: String,
        answer: String? = null,
    ): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Reveal> =
        decksWrite(
            "/api/review/reveal",
            if (com.jarvis.client.net.Decks.validId(card)) {
                com.jarvis.client.net.Decks.revealBody(card, answer)
            } else {
                null
            },
            "Not shown.",
            com.jarvis.client.net.Decks::revealSaid,
        )

    /** `POST /api/review/rate`: the owner's own rating; the reply carries the next card. */
    suspend fun reviewRate(
        card: String,
        rating: String,
        deck: String?,
    ): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Review> =
        decksWrite(
            "/api/review/rate",
            // [deck]: the scope this screen reviews ("" = every deck), so the PC counts it in that run only.
            if (com.jarvis.client.net.Decks.validId(card)) {
                com.jarvis.client.net.Decks.rateBody(card, rating, deck ?: "")
            } else {
                null
            },
            "Not saved.",
            com.jarvis.client.net.Decks::ratedSaid,
        )

    /** `POST /api/review/more`: "Do 10 more". */
    suspend fun reviewMore(deck: String?): com.jarvis.client.net.Decks.Outcome<com.jarvis.client.net.Decks.Review> =
        decksWrite(
            "/api/review/more",
            if (deck == null || com.jarvis.client.net.Decks.validId(deck)) com.jarvis.client.net.Decks.moreBody(deck) else null,
            "Not changed.",
            com.jarvis.client.net.Decks::reviewSaid,
        )

    /**
     * One Today card (backend jarvis_today.py, 2026-09-28): the owner's own
     * [text], shown from [at] ("HH:MM") on [days] (0 = Monday). The PC sets it
     * up at once, with no card - the desktop's `brain_schedule_add_today`.
     * Held on a stale link, like every change. @return whether the PC took
     * it, and the sentence to show.
     */
    suspend fun addTodayCard(text: String, at: String, days: Set<Int>): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val (body, why) = com.jarvis.client.net.Today.addBody(text, at, days)
        if (body == null) return false to (why ?: com.jarvis.client.net.Today.NO_WORDS)
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Schedule.said(r.value).also {
                _scheduleTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not added. " + describe(r.error))
        }
    }

    // ── The Today board (GTD-2, 2026-10-18; ported 2026-10-31) ─────────────
    // The desktop's `brain_schedule` adds the board to its Coming up answer and
    // `today.js`/`brain.js` draw it at the bottom of the Today page; the phone
    // reads the same route directly ([com.jarvis.client.net.Today]) and draws
    // the same three sections plus the switch. The board's words are withheld
    // by the PC while the private lists are hidden ([hidden]).

    private val _todaySwitch =
        MutableStateFlow<com.jarvis.client.net.Today.SwitchSaid?>(null)

    /**
     * The last said-I'd-do switch answer, in the PC's own words - null until
     * the board is used. It is what the switch's one line shows; the STATE of
     * the switch is the board answer's `unspoken_commitments_enabled`, never
     * this guess.
     */
    val todaySwitch: StateFlow<com.jarvis.client.net.Today.SwitchSaid?> =
        _todaySwitch.asStateFlow()

    /** `GET /api/today/cockpit` - the board (a read: never held on a stale link). */
    suspend fun todayCockpit(hidden: Boolean): ApiResult<JsonObject> = api.todayCockpit(hidden)

    /**
     * The board's said-I'd-do switch. Held on a stale link (rule 4): turning
     * it ON lets Atlas read the owner's own words from recent kept chats, so
     * it is a change like every other - and the PC answers it with ONE
     * `change_own_config` approval card, which this phone NEVER decides.
     *
     * OFF is immediate. ON is `waiting`; while it waits (and only when the
     * private lists are shown - a hidden app never asks for words) the board is
     * re-read until it says the switch is on, so the line becomes the PC's
     * "on" sentence when a person approves it elsewhere. [hidden] is the
     * plate's own private-lists state.
     *
     * @return whether the PC took it (or the card is up), and the sentence to show.
     */
    suspend fun setTodayUnspoken(enabled: Boolean, hidden: Boolean): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val answer = when (val r = api.setTodayUnspoken(enabled)) {
            is ApiResult.Failed -> {
                val said = com.jarvis.client.net.Today.SwitchSaid(
                    com.jarvis.client.net.Today.boardFailure(r.error) ?: describe(r.error),
                    waiting = false,
                    enabled = false,
                )
                _todaySwitch.value = said
                return false to said.text
            }
            is ApiResult.Ok -> r.value
        }
        val said = com.jarvis.client.net.Today.switchSaid(answer)
        _todaySwitch.value = said
        _scheduleTick.update { n -> n + 1 }   // the board's own state may have moved
        if (said.waiting && enabled && !hidden) {
            scope.launch {
                val started = SystemClock.elapsedRealtime()
                val follow = com.jarvis.client.net.JobFollow()
                while (true) {
                    delay(com.jarvis.client.net.Today.POLL_MS)
                    if (SystemClock.elapsedRealtime() - started > com.jarvis.client.net.Today.GIVE_UP_MS) {
                        break
                    }
                    if (!follow.shouldPoll(_link.value == LinkState.CONNECTED)) continue
                    val next = api.todayCockpit(hidden = false)
                    if (next is ApiResult.Failed) {
                        if (!follow.failed()) continue
                        break
                    }
                    follow.answered()
                    val board = com.jarvis.client.net.Today.cockpit((next as ApiResult.Ok).value)
                    if (board != null && board.unspokenEnabled) {
                        _todaySwitch.value = com.jarvis.client.net.Today.SwitchSaid(
                            com.jarvis.client.net.Today.PROPOSALS_TURNED_ON,
                            waiting = false,
                            enabled = true,
                        )
                        _scheduleTick.update { n -> n + 1 }
                        break
                    }
                }
            }
        }
        return true to said.text
    }

    private fun onScheduleEvent(data: kotlinx.serialization.json.JsonElement?, eventId: String? = null) {
        _scheduleTick.update { it + 1 }
        val obj = data as? JsonObject
        if (com.jarvis.client.net.Briefing.isAbout(obj)) {
            _briefingTick.update { it + 1 }
            // A briefing is announced when it is READY, never when its time
            // comes: it takes a moment to put together.
            com.jarvis.client.net.Briefing.readyFrom(obj)?.let { onBriefingReady(it, eventId) }
            return
        }
        // A job changed on the PC - snoozed, deleted or done there, by voice
        // or in Coming up: a notification still showing for it, ringing or
        // not, goes (bug audit 2026-09-26, #1). Never a "tell me when"
        // match's: its job ends the moment it matched to tell only once.
        com.jarvis.client.net.Schedule.changedFrom(obj)?.let { (id, kind) ->
            if (com.jarvis.client.net.Schedule.cancelsOnChange(kind)) {
                appContext?.let { ctx ->
                    // A routine posts one notice per part (2026-11-03), so the
                    // whole job's notices go, not only the one tagged with its id.
                    runCatching { com.jarvis.client.service.ScheduleNotifier.cancelAll(ctx, id) }
                }
            }
            return
        }
        // A "tell me when" matched: it only tells - the alert is read by id,
        // and an urgent one rings until seen.
        com.jarvis.client.net.Schedule.matchedFrom(obj)?.let { (id, urgent) ->
            onTellMeMatched(id, urgent, eventId)
            return
        }
        // A "tell me when" cannot look (2026-09-28): told once per problem by
        // the PC; an ordinary notification, never ringing.
        com.jarvis.client.net.Schedule.brokenFrom(obj)?.let { id ->
            onTellMeBroken(id, eventId)
            return
        }
        val (id, kind) = com.jarvis.client.net.Schedule.firedFrom(obj) ?: return
        // WHICH PART of a routine went off (2026-11-03), or null for an ordinary
        // job. The PC sends it beside the count, and each part is its own
        // notification - its own tag, its own buttons - so part 2 never replaces
        // part 1 on the shade.
        val step = com.jarvis.client.net.Schedule.partFrom(obj)
        val context = appContext ?: return
        // Written at once, not within two seconds: if the process is killed
        // now, a restart must not replay this event and ring it again.
        flushResumePoint()
        val arrived = System.currentTimeMillis()
        scope.launch {
            val job = when (val r = api.scheduleJob(id)) {
                is ApiResult.Ok -> com.jarvis.client.net.Schedule.parseOne(r.value)
                is ApiResult.Failed -> null
            }
            // The part this event is about, when the PC sent one and the row
            // really carries it. A part index this phone cannot see falls back to
            // the ordinary notice rather than to nothing.
            val part = step?.let { s -> job?.steps?.getOrNull(s) }
            // Once per job going off: a replayed event after a reconnect
            // must not ring twice. A job that could not be read is told apart
            // by its event, not taken for every other unreadable firing. Each
            // PART keys itself by its index and the PC's own mark on it.
            val shown = com.jarvis.client.net.Schedule.shownKey(
                id, part?.firedAt ?: job?.firedAt, eventId, arrived,
                if (part != null) "#step$step@" else "@",
            )
            val fresh = synchronized(scheduleShown) {
                if (scheduleShown.size > 500) scheduleShown.clear()
                scheduleShown.add(shown)
            }
            if (!fresh) return@launch
            // The notification's TAG: every ordinary notice keeps the job id it
            // has always had (Snooze and the Answer path cancel by it), and ONE
            // PART's notice carries its own tag, so part 2 never replaces part 1.
            val key = if (part != null) shown else id
            val security = settings.security.value
            // A notification is outside the app: a lock that is ON counts,
            // whether or not the lists were shown a moment ago.
            val locked = notificationsLocked(security)
            val (title, text) = part?.let {
                com.jarvis.client.net.Schedule.partNotification(
                    kind, job, it, step ?: 0,
                    com.jarvis.client.net.Schedule.partCount(job),
                    locked,
                )
            } ?: com.jarvis.client.net.Schedule.notification(
                kind, job, locked, com.jarvis.client.net.Schedule.saidFrom(obj),
            )
            val lockScreen = job?.lockScreen?.takeIf { it.isNotEmpty() }
                ?: com.jarvis.client.net.Schedule.lockScreen(kind)
            // Heard more than ten minutes after it went off (the phone was
            // out of reach, or restarted): a silent "Missed at 07:00." notice,
            // never an alarm ringing as if it were now (the owner, 2026-09-26).
            val late = com.jarvis.client.net.Schedule.heardLate(
                part?.firedAt ?: job?.firedAt, arrived / 1000.0, job?.ageSeconds,
            )
            // The phone's Clock app already rang this one (offline/PhoneSync.kt).
            val firedDue = job?.firedDue
            if (firedDue != null && com.jarvis.client.net.PhoneRing.rungElsewhere(
                    rungHere(context, listOf(id to firedDue)), id, firedDue,
                )
            ) {
                return@launch
            }
            // Did this phone's own alarm already tell the owner (2026-12-24)?
            val verdict = com.jarvis.client.service.PhoneAlarms.pcFired(
                context, id, kind, job?.firedDue,
                part?.firedAt ?: job?.firedAt
                    ?: (obj?.get("fired_at") as? kotlinx.serialization.json.JsonPrimitive)
                        ?.content?.toDoubleOrNull(),
                late,
            )
            if (verdict == com.jarvis.client.net.PhoneRing.PcNotice.SKIP) return@launch
            val again = verdict == com.jarvis.client.net.PhoneRing.PcNotice.UPDATE
            // A part's notice has its own tag, so the phone's own one goes.
            if (again && key != id) com.jarvis.client.service.ScheduleNotifier.cancel(context, id)
            com.jarvis.client.service.ScheduleNotifier.post(
                context, id, kind, title,
                if (late) com.jarvis.client.net.Schedule.missedWords(job?.wentOffAt.orEmpty(), text) else text,
                lockScreen,
                // An alarm keeps ringing until seen (2026-09-25).
                ring = com.jarvis.client.net.Schedule.rings(kind, urgent = false),
                key = key,
                quiet = late,
                // A job "going off": a notification whose job the PC no longer
                // lists at all is taken away by the reconcile pass. A status
                // notice is never on that list, and stays until swiped away.
                scheduleKind = if (kind in com.jarvis.client.net.Schedule.NOTICES) "" else kind,
                // A question's own buttons (2026-11-02), in the owner's words.
                // A late notice is quiet and carries no action - the owner's own
                // decision of 2026-09-26 for a missed one - and an older PC never
                // sends the block at all. A PART's own buttons (2026-11-03) are
                // the block: its question, or the ONE implicit Done.
                ask = if (late) null else (part?.let {
                    com.jarvis.client.net.Schedule.partAsk(it)
                } ?: job?.ask),
                step = if (late) null else step,
                repeats = part == null && job?.repeats == true && job.state == "active",
                again = again,
            )
        }
    }

    /**
     * A "tell me when" matched (backend jarvis_tellme.py): read its alert by
     * id ("An email from Alex arrived." - made on the PC from the owner's own
     * words) and show it; urgent rings until seen. While App lock or "Hide
     * memory lists and chat history" is on, only the generic words. Once per
     * match, even when a reconnect replays the event. It only tells: nothing
     * here acts. Late urgent alerts become a silent "Missed" notice (owner
     * decision 2026-09-30).
     */
    private fun onTellMeMatched(id: String, urgent: Boolean, eventId: String? = null) {
        val context = appContext ?: return
        val kind = com.jarvis.client.net.Schedule.TELLME
        flushResumePoint()
        val arrived = System.currentTimeMillis()
        scope.launch {
            val job = when (val r = api.scheduleJob(id)) {
                is ApiResult.Ok -> com.jarvis.client.net.Schedule.parseOne(r.value)
                is ApiResult.Failed -> null
            }
            val key = com.jarvis.client.net.Schedule.shownKey(id, job?.alertAt, eventId, arrived, "#match@")
            val fresh = synchronized(scheduleShown) {
                if (scheduleShown.size > 500) scheduleShown.clear()
                scheduleShown.add(key)
            }
            if (!fresh) return@launch
            val security = settings.security.value
            val locked = notificationsLocked(security)
            val (title, text) = com.jarvis.client.net.Schedule.notification(kind, job, locked)
            val late = com.jarvis.client.net.Schedule.heardLate(job?.alertAt ?: job?.firedAt, arrived / 1000.0, job?.ageSeconds)
            com.jarvis.client.service.ScheduleNotifier.post(
                context, id, kind, title,
                if (late) com.jarvis.client.net.Schedule.missedWords(job?.wentOffAt.orEmpty(), text) else text,
                com.jarvis.client.net.Schedule.TELLME_LOCK_SCREEN,
                ring = if (late) false else com.jarvis.client.net.Schedule.rings(kind, urgent),
                key = key,
                quiet = late,
                scheduleKind = kind,
            )
        }
    }

    /**
     * A background job changed (2026-11-16, the owner's ask: "can jarvis give
     * me a progress update and send me notifications when I ask on task that
     * takes a while").
     *
     * The PC has published this frame for every change since 2026-11-04
     * (`jarvis_jobs._emit`), and its truthful copy is `{id, state, progress,
     * label, note, tainted}` - a label and a state, never the result, never the
     * params. This phone dropped it. Two things now read it, and neither one
     * reads `note` (which, for a failure, is the PC's error text):
     *
     *   * the Work pane's own rows follow `state` and `progress` in place, so
     *     the percentage moves while it is open without a poll;
     *   * on `done` or `failed`, ONE notification says the job's label and
     *     that it ended. It never carries the answer - tapping it opens the
     *     Work pane, where the answer already is
     *     ([com.jarvis.client.service.ScheduleNotifier.postJobDone]).
     *
     * A `cancelled` job gets no notice: the PC sends none for the job the
     * owner stopped, and the phone keeps that rule rather than inventing one.
     *
     * It posts in the foreground too, exactly as a reminder that goes off does:
     * the scheduled-notification code has no foreground suppression, and this
     * feature does not invent a second policy. Quiet hours are the owner's call
     * and are not applied here.
     */
    private fun onJobEvent(event: SseEvent) {
        val data = event.data as? JsonObject ?: return
        val id = (data["id"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return
        val state = (data["state"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return
        val progress = (data["progress"] as? JsonPrimitive)?.content?.toFloatOrNull()
        // Only a row the pane is already holding: an event for a job this
        // phone has never listed must not invent a row with three fields where
        // the read carries a dozen. The pane's own read fills it when opened.
        if (_jobs.value.any { it.id == id }) {
            _jobs.update { rows ->
                rows.map { row ->
                    if (row.id == id) row.copy(state = state, progress = progress ?: row.progress)
                    else row
                }
            }
        }
        val ended = com.jarvis.client.net.Jobs.ended(data) ?: return
        // A job the owner asked for on the desktop is told there, not here
        // (2026-12-12, Jobs.forThisPhone). The row above still updates.
        if (!com.jarvis.client.net.Jobs.forThisPhone(ended)) return
        val context = appContext ?: return
        // Once per job and state: a replayed event after a reconnect must not
        // post a second notice. The tag is the same key, so even across a
        // restart a re-announcement replaces its own notice.
        val key = com.jarvis.client.net.Jobs.doneKey(ended.id, ended.state)
        val fresh = synchronized(jobsShown) {
            if (jobsShown.size > 500) jobsShown.clear()
            jobsShown.add(key)
        }
        if (!fresh) return
        val (title, text) = com.jarvis.client.net.Jobs.notification(
            ended, locked = notificationsLocked(settings.security.value),
        )
        com.jarvis.client.service.ScheduleNotifier.postJobDone(
            context, ended.id, ended.state, title, text,
            com.jarvis.client.net.Jobs.lockScreen(ended.state),
        )
    }

    // ------------------------------------------------- Atlas Live ----
    // The owner's decision and answers of 2026-09-28 (docs/LIVE-DESIGN.md):
    // a back-and-forth voice conversation the owner starts and stops. The
    // session is the PC's (GET/POST /api/voice/live); the phone's microphone
    // is service/LiveService.kt, its rules voice/LiveRules.kt, its screen
    // ui/screens/LiveScreen.kt (and a strip on Home). While Live is on here,
    // "hey Atlas" listening lets go of the microphone (WakeWordService).

    private val _liveStatus = MutableStateFlow<JsonObject?>(null)

    /** The PC's Live session as last read: fixed words and numbers only. */
    val liveStatus: StateFlow<JsonObject?> = _liveStatus.asStateFlow()

    /** "Heard you - thinking" or "Didn't catch that - say a bit more", for a moment. */
    data class LiveFlash(
        val thinking: Boolean = false,
        val short: Boolean = false,
        val trouble: Boolean = false,
        val sideTalk: Boolean = false,
        val until: Long = 0L,
    )

    private val _liveFlash = MutableStateFlow(LiveFlash())
    val liveFlash: StateFlow<LiveFlash> = _liveFlash.asStateFlow()

    private val _liveMove = MutableStateFlow("")

    private val _liveMic = MutableStateFlow<String?>(null)

    /**
     * Which microphone Live listens through on this phone ("Microphone: your
     * Bluetooth headset (Buds)"), set by LiveService each time it opens one;
     * null while Live is not listening here (the Atlas Live extras).
     */
    val liveMic: StateFlow<String?> = _liveMic.asStateFlow()

    fun liveMicWords(words: String?) {
        _liveMic.value = words
    }

    /** "Live is on your PC - move it here?": the other device's name ("desktop"), or "". */
    val liveMove: StateFlow<String> = _liveMove.asStateFlow()

    /** Why Live could not start, or the microphone stopped - in words - and whether it is "train your voice". */
    data class LiveNotice(val text: String, val needsVoice: Boolean = false)

    private val _liveNotice = MutableStateFlow<LiveNotice?>(null)
    val liveNoticeText: StateFlow<LiveNotice?> = _liveNotice.asStateFlow()

    /**
     * The Live card's microphone banner (LM-3A): null while the microphone is
     * held, or the pure [com.jarvis.client.voice.LiveMicGate] decision when it
     * is not. Set here before anything is sent or started, refined by
     * MainActivity (which alone can ask about a rationale), and re-read on
     * resume and after the owner's own ask. The permission itself is read
     * FRESH every time - Android 17 can auto-revoke it while the app is idle.
     */
    private val _liveMicBlocked =
        MutableStateFlow<com.jarvis.client.voice.LiveMicGate.Decision?>(null)
    val liveMicBlocked: StateFlow<com.jarvis.client.voice.LiveMicGate.Decision?> =
        _liveMicBlocked.asStateFlow()

    /** Is the microphone permission held RIGHT NOW? Never cached from install. */
    fun liveMicGrantedNow(): Boolean =
        appContext?.let { com.jarvis.client.platform.PlatformReadiness.micGranted(it) } ?: false

    /** The Live card's banner, from MainActivity's fresh read (rationale + whether it asked before). */
    fun liveMicBlockedSet(decision: com.jarvis.client.voice.LiveMicGate.Decision?) {
        _liveMicBlocked.value = decision
    }

    /** When the status was last read, and how long ago (by the PC) it had ended then. */
    @Volatile private var liveEndedBase: Pair<Long, Int>? = null

    fun liveNotice(text: String?) {
        _liveNotice.value = text?.let { LiveNotice(it, it.startsWith(com.jarvis.client.voice.LiveRules.NEEDS_VOICE)) }
        liveNoticeJob?.cancel()
        if (text != null) {
            // Never lingers (the review's C8): gone after half a minute.
            liveNoticeJob = scope.launch {
                delay(LIVE_NOTICE_MS)
                _liveNotice.value = null
            }
        }
    }

    @Volatile private var liveNoticeJob: Job? = null
    @Volatile private var liveMoveJob: Job? = null
    @Volatile private var liveWatch: Job? = null

    /** The Live watcher has called the link down ([com.jarvis.client.voice.LiveRules.linkDown]). */
    @Volatile var liveLinkDown: Boolean = false
        private set
    @Volatile private var liveWarnJob: Job? = null
    @Volatile private var liveStopRetry: Job? = null
    @Volatile private var liveCallAsked: Boolean? = null
    @Volatile private var liveCallAskedAt = 0L

    /** The owner pressed "Listen anyway" during a call: not muted again until the call is seen to end. */
    @Volatile private var liveCallOverridden = false

    /** "Resume Live" / "Move it here": the same chat carries on (no new conversation). */
    @Volatile private var liveResuming = false

    /** Is Live on on THIS phone? */
    fun liveOnHere(): Boolean = com.jarvis.client.voice.LiveRules.onHere(_liveStatus.value)

    /**
     * Does a card this phone holds keep Live paused (microphone closed, no
     * tap buttons)? Only one raised in THIS Live session - the PC's own rule
     * (LiveRules.cardInSession; the review's bug 3 and B8: the service never
     * passed it, and every old card hid the tap buttons for good).
     */
    fun liveCardHolds(): Boolean {
        if (!liveOnHere()) return false
        val st = _liveStatus.value
        return _pending.value.any { com.jarvis.client.voice.LiveRules.cardInSession(it.createdAt, st) }
    }

    /** Seconds since Live ended, counted on from the PC's `ended_ago_s`; null when it has not. */
    fun liveEndedAgo(): Int? {
        val base = liveEndedBase ?: return null
        return base.second + ((SystemClock.elapsedRealtime() - base.first) / 1000L).toInt()
    }

    private fun takeLiveStatus(st: JsonObject?) {
        val before = _liveStatus.value
        _liveStatus.value = st
        val ended = (st?.get("state") as? JsonPrimitive)?.content == "ended"
        if (!ended) {
            liveEndedBase = null
            return
        }
        val sameEnd = (before?.get("state") as? JsonPrimitive)?.content == "ended" &&
            before?.get("session") == st?.get("session")
        if (!sameEnd || liveEndedBase == null) {
            val ago = (st?.get("ended_ago_s") as? JsonPrimitive)?.content?.toIntOrNull() ?: 0
            liveEndedBase = SystemClock.elapsedRealtime() to ago
        }
    }

    /** `GET /api/voice/live`. A read: never held. */
    suspend fun liveRead() {
        api.liveStatus().onOk { takeLiveStatus(it) }
    }

    /** The Live screen opened: read the session, and listen again if it is on here. */
    suspend fun liveOpened() {
        liveRead()
        if (liveOnHere()) beginLiveHere()
    }

    /**
     * Start Atlas Live on this phone. No card - the owner's own act - but
     * held on a stale link (rule 4). The PC refuses it until the owner's
     * voice is trained (the voice check runs on every clip), and says so.
     * Null when it started, or why not in words. [resume]: "Resume Live" or
     * "Move it here" - the same chat carries on; otherwise a new Live session
     * is a new chat (docs/LIVE-DESIGN.md section 3.7; the review's C4).
     */
    suspend fun liveStart(
        resume: Boolean = false,
        move: Boolean = false,
        /**
         * A headset press behind the lock screen: the PC is told the phone is
         * locked even where Android says the device is not (Extend Unlock with
         * the headset as a trusted device), so the voice check always runs.
         */
        lockedPress: Boolean = false,
        /** "Start new instead": do not carry on the chat on screen. */
        fresh: Boolean = false,
    ): String? {
        // Said on the Live card: the Start button shows nothing else, so a
        // PC out of reach looked like a dead button (field test, 2027-01-02).
        actionBlocker()?.let { liveNotice(it); return it }
        // BEFORE anything is sent or started (LM-3A): the microphone is read
        // FRESH at every start, so a permission Android 17 auto-revoked after
        // install is caught here exactly like a denial. Nothing is sent to the
        // PC, no LiveService starts, and the Live card shows one sentence and
        // its buttons - the owner's Start tap is the only thing that starts.
        if (!liveMicGrantedNow()) {
            _liveMicBlocked.value = com.jarvis.client.voice.LiveMicGate.decide(
                granted = false, rationale = true, askedBefore = true,
            )
            liveNotice(null)
            return com.jarvis.client.voice.LiveMicGate.NEED
        }
        _liveMicBlocked.value = null
        liveNotice(null)
        // Which chat the session's words go in (the chat audit, 2026-09-28):
        // "Move it here" carries on the OTHER device's chat - the PC's Live
        // status names it - so the same conversation goes on here (it used
        // to carry on whatever chat Home happened to be in); "Resume Live"
        // this phone's own; a new session a new chat. The id goes with Start.
        val rules = com.jarvis.client.voice.LiveRules
        val theirs = if (move) {
            rules.sessionChat((_liveStatus.value?.get("conversation_id") as? JsonPrimitive)?.takeIf { it.isString }?.content)
        } else {
            null
        }
        // A new session in the middle of a chat carries it on (the owner's
        // decision, 2026-12-24); "Start new instead" is beside the line saying so.
        val carry = !fresh && !resume && !move && chat.canCarryIntoLive()
        val temporaryLeft = !resume && !move && chat.temporary.value && chat.history.value.isNotEmpty()
        val cid = when {
            theirs != null -> theirs
            (resume && !move) || carry -> chat.conversationIdNow()
            else -> com.jarvis.client.net.ChatHistory.newConversationId()
        }
        return when (val r = api.liveWrite(rules.startBody(cid, if (lockedPress) true else phoneLockedForVoiceCheck()))) {
            is ApiResult.Ok -> {
                val (code, body) = r.value
                if (code !in 200..299 || body?.get("ok")?.let { (it as? JsonPrimitive)?.content } != "true") {
                    liveError(body, code).also { liveNotice(it) }
                } else {
                    when {
                        theirs != null -> carryOnMoved(theirs)
                        // Home's chat goes when a new Live session starts: say where it went.
                        carry -> chat.noteCarriedIntoLive()
                        !(resume && !move) -> chat.continueFrom(
                            cid,
                            emptyList(),
                            when {
                                temporaryLeft -> com.jarvis.client.net.ChatHistory.LIVE_TEMPORARY_NOTE
                                chat.hasKeptChat() -> com.jarvis.client.net.ChatHistory.LIVE_STARTED_NOTE
                                else -> null
                            },
                        )
                    }
                    (body["status"] as? JsonObject)?.let { takeLiveStatus(it) }
                    clearLiveMove()
                    // The start line only once the microphone service is in
                    // the foreground: Android 14 refuses one started from the
                    // background, and "I'm listening." must not be a promise
                    // nobody keeps (the review's B7).
                    if (beginLiveHere() && awaitLiveListening()) {
                        val say = (body["say"] as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()
                        scope.launch { voice.sayLine(say) }
                        null
                    } else {
                        // WHICH refusal it was (2026-10-17): the service
                        // records it where it was caught, and the PC gets THAT
                        // reason - never a default "owner", which both apps
                        // word "You ended it."
                        val stop = liveRefusal()
                        liveStop(com.jarvis.client.voice.LiveRules.whyOf(stop))
                        com.jarvis.client.voice.LiveRules.stopWords(stop).also { liveNotice(it) }
                    }
                }
            }
            is ApiResult.Failed -> {
                // Field test 2026-12-18, finding 9: over a weak link the
                // start's ANSWER was lost, but the PC had started the session
                // for this phone. The phone said "Could not reach your PC" and
                // offered Start again while the PC said Live was on. Read the
                // PC's Live status (a few tries while the link comes back); if
                // the session is on here, carry on with it instead.
                var on = false
                for (attempt in 0 until LIVE_START_CATCH_UP_TRIES) {
                    if (attempt > 0) kotlinx.coroutines.delay(LIVE_START_CATCH_UP_GAP_MS)
                    val read = api.liveStatus()
                    if (read is ApiResult.Ok) {
                        takeLiveStatus(read.value)
                        on = liveOnHere()
                        break
                    }
                }
                if (on && beginLiveHere() && awaitLiveListening()) {
                    clearLiveMove()
                    null
                } else {
                    liveFailed(r.error).also { liveNotice(it) }
                }
            }
        }
    }

    /** "Start new instead" while Live carries on a chat: that session ends and
     *  a new one starts in a new chat. Why not, in words, or null. */
    suspend fun liveStartNew(): String? {
        liveStop()
        return liveStart(fresh = true)
    }

    /** "Hide memory lists and chat history" is hiding them now - set by MainActivity, read here. */
    @Volatile var privateListsHidden: Boolean = false

    /**
     * "Move it here": Home takes over the other device's Live chat - its
     * kept messages read back from History when there are any (history on,
     * an answer kept), else just its id, so what follows is filed with it.
     */
    private suspend fun carryOnMoved(id: String) {
        // Lists hidden: nothing is read back (the id alone carries on, as with history off).
        val t = if (privateListsHidden) {
            null
        } else {
            (api.historyConversation(id) as? ApiResult.Ok)?.let { com.jarvis.client.net.ChatLog.transcript(it.value) }
        }
        val window = if (t != null && t.continuable) {
            com.jarvis.client.net.ChatHistory.continueWindow(t.turns).window
        } else {
            emptyList()
        }
        chat.continueFrom(
            id,
            window,
            com.jarvis.client.net.ChatHistory.MOVED_HERE,
            readOutside = t != null && t.continuable && t.tainted,
        )
    }

    /**
     * End Atlas Live. Never held, never a card. The microphone closes here
     * first, and the phone shows Live as ended at once; if the PC cannot be
     * reached, the end is sent again in the background until it is (the
     * review's B1 and B2: an End could be lost, and a bad link left the
     * screen saying Live was on).
     */
    suspend fun liveStop(why: String = "owner"): String? {
        endLiveHere()
        voice.endLiveTurn()
        val wasHere = liveOnHere()
        if (wasHere) {
            takeLiveStatus(endedLocally(why))
            // Home says where the session went (the second chat audit).
            chat.noteLiveEnded()
        }
        val body = com.jarvis.client.voice.LiveRules.stopBody(why)
        return when (val r = api.liveWrite(body)) {
            is ApiResult.Ok -> {
                (r.value.second?.get("status") as? JsonObject)?.let { takeLiveStatus(it) }
                null
            }
            is ApiResult.Failed -> {
                liveStopRetry?.cancel()
                liveStopRetry = scope.launch {
                    repeat(LIVE_STOP_RETRIES) {
                        delay(LIVE_STOP_RETRY_MS)
                        val again = api.liveWrite(body)
                        if (again is ApiResult.Ok) {
                            (again.value.second?.get("status") as? JsonObject)?.let { takeLiveStatus(it) }
                            return@launch
                        }
                    }
                }
                "Live has ended on this phone. " + liveFailed(r.error)
            }
        }
    }

    /**
     * Start Live from the Quick Settings tile or "Live ended - Resume"
     * (MainActivity, once the app is unlocked): [liveStart], in the
     * runtime's own scope so a screen change cannot cut it off. Its own
     * rules hold (held on a stale link; the PC refuses it until the owner's
     * voice is trained), and a refusal shows on the Live screen.
     */
    fun liveStartSoon(resume: Boolean = false) {
        scope.launch { liveStart(resume) }
    }

    /** End Live from anywhere that must not wait (the notification, the End Live button): the runtime's own scope. */
    /**
     * Watching a website job (2026-12-20, net/BrowserLive.kt): the PC's one-line
     * status, and a picture only when [picture] is true (Home's Watch view is
     * open). Null when the PC cannot be read. A read: never held on a stale link.
     */
    suspend fun readBrowserLive(picture: Boolean): com.jarvis.client.net.BrowserLive.Status? {
        if (!::api.isInitialized) return null
        val r = api.probe(com.jarvis.client.net.BrowserLive.pathFor(picture))
        return if (r is ApiResult.Ok) com.jarvis.client.net.BrowserLive.parse(r.value) else null
    }

    fun liveEndNow(why: String = "owner") {
        scope.launch { liveStop(why) }
    }

    /** What the phone shows while the PC has not yet answered an End. */
    private fun endedLocally(why: String): JsonObject = kotlinx.serialization.json.buildJsonObject {
        put("state", JsonPrimitive("ended"))
        put("on", JsonPrimitive(false))
        put("ended", JsonPrimitive(why))
        put("ended_device", JsonPrimitive(com.jarvis.client.voice.LiveRules.ME))
        put("ended_ago_s", JsonPrimitive(0))
        put("resumable", JsonPrimitive(false))
        // The phone can word its OWN reasons at once, so the ended screen never
        // sits wordless waiting for the PC - and never says "You ended it." for
        // a stop the owner did not ask for (2026-10-17). App lock and the
        // screen lock are worded by the PC, which answers in a moment.
        com.jarvis.client.voice.LiveRules.stopOf(why)?.let {
            put("ended_words", JsonPrimitive(com.jarvis.client.voice.LiveRules.endedWords(it)))
        }
        _liveStatus.value?.get("session")?.let { put("session", it) }
    }

    /** Mic off / Mic on / Listen anyway: the microphone closes, the session and its time carry on. Never held. */
    suspend fun liveMute(muted: Boolean): String? {
        val st = _liveStatus.value
        if (!muted && (st?.get("muted_why") as? JsonPrimitive)?.content == "call") {
            // "Listen anyway": the owner's word over a call that still reads
            // as on - a stuck in-communication mode must not keep them muted
            // for good (the review's bug 4; the PC's MIC_OVERRIDDEN).
            liveCallOverridden = true
        }
        return livePost(com.jarvis.client.voice.LiveRules.muteBody(muted, "owner"))
    }

    /** "More time". Held on a stale link. */
    suspend fun liveExtend(minutes: Int = 20): String? {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.voice.LiveRules.extendBody(minutes) ?: return "Say 1 to 120 more minutes."
        return livePost(body)
    }

    /** "Not now", "Don't remind me" or back on: only quieter or a reminder, so never held. */
    suspend fun liveVoiceReminder(action: String): String? =
        livePost(com.jarvis.client.voice.LiveRules.reminderBody(action))

    /** "Carry on" after a voice pause. Held on a stale link. */
    suspend fun liveCarryOn(): String? {
        actionBlocker()?.let { return it }
        return livePost(com.jarvis.client.voice.LiveRules.RESUME_BODY)
    }

    private suspend fun livePost(body: String): String? =
        when (val r = api.liveWrite(body)) {
            is ApiResult.Ok -> {
                val (code, json) = r.value
                (json?.get("status") as? JsonObject)?.let { takeLiveStatus(it) }
                if (code in 200..299) null else liveError(json, code)
            }
            is ApiResult.Failed -> liveFailed(r.error)
        }

    /** The PC's own words; never a bare status number (the review's C8). */
    private fun liveError(body: JsonObject?, code: Int): String =
        (body?.get("error") as? JsonPrimitive)?.takeIf { it.isString }?.content
            ?: if (code == 404) LIVE_MISSING else "Your PC said no to that. Try again in a moment."

    private fun liveFailed(error: ApiError): String = when (error) {
        ApiError.NotFound -> LIVE_MISSING
        ApiError.BadToken -> "Your PC did not accept this phone's key. Pair it again."
        else -> "Could not reach your PC. Check the link, then try again."
    }

    // ------------- Atlas Live without voice training (the owner, 2026-12-30) ----

    private val _liveUntrained = MutableStateFlow<Boolean?>(null)

    /** The PC's switch: on, off, or null when it has not answered (or cannot). */
    val liveUntrained: StateFlow<Boolean?> = _liveUntrained.asStateFlow()

    private val _liveUntrainedNotice = MutableStateFlow<String?>(null)
    val liveUntrainedNotice: StateFlow<String?> = _liveUntrainedNotice.asStateFlow()

    /** A read: never held. */
    suspend fun liveUntrainedRead() {
        val r = api.liveWrite(com.jarvis.client.voice.LiveRules.untrainedBody(null))
        if (r is ApiResult.Ok && r.value.first in 200..299) {
            com.jarvis.client.voice.VoiceCheckRule.on(r.value.second)?.let { _liveUntrained.value = it }
        }
    }

    /** ON is held on a stale link and raises ONE card on the PC. OFF is never held. */
    suspend fun setLiveUntrained(on: Boolean) {
        if (on) actionBlocker()?.let { _liveUntrainedNotice.value = it; return }
        when (val r = api.liveWrite(com.jarvis.client.voice.LiveRules.untrainedBody(on))) {
            is ApiResult.Ok -> {
                val (code, body) = r.value
                val said = com.jarvis.client.voice.VoiceCheckRule.words(body)
                if (code !in 200..299) {
                    _liveUntrainedNotice.value = said.ifBlank { liveError(body, code) }
                    return
                }
                // An ON still waiting for its card must never show as on.
                if (com.jarvis.client.voice.VoiceCheckRule.waiting(body)) {
                    refreshPending()
                } else {
                    com.jarvis.client.voice.VoiceCheckRule.on(body)?.let { _liveUntrained.value = it }
                }
                _liveUntrainedNotice.value = said.takeIf { it.isNotBlank() }
            }
            is ApiResult.Failed -> _liveUntrainedNotice.value = liveFailed(r.error)
        }
    }

    // --------------------- the ONE voice-check setting (the owner, 2026-11-03) ----
    // "my voice should only need to be confirmed if i say hi jarvis when the
    // phone is locked ... make this a setting i can change". The RULE is the
    // PC's (backend/jarvis_live.py's voice_check_needed, one function); this
    // phone's copy is voice/VoiceCheckRule.kt, held to the Python side row for
    // row by its JVM test. The setting travels on the EXISTING Live route
    // (`{"do":"voice_check"}`): no value reads it, a value asks - so no new
    // route was added for it.

    private val _voiceCheck = MutableStateFlow<Boolean?>(null)

    /**
     * "Check my voice when my phone is locked", as the PC last answered: true,
     * false, or null when it has not answered (which the switch shows as
     * unknown, never as off).
     */
    val voiceCheck: StateFlow<Boolean?> = _voiceCheck.asStateFlow()

    private val _voiceCheckNotice = MutableStateFlow<String?>(null)

    /** The PC's own sentence after a change (or why not), for under the switch. */
    val voiceCheckNotice: StateFlow<String?> = _voiceCheckNotice.asStateFlow()

    /** Reads the setting through the Live route's own command. A read: never held. */
    suspend fun voiceCheckRead() {
        val r = api.liveWrite(com.jarvis.client.voice.VoiceCheckRule.body(null))
        if (r is ApiResult.Ok) {
            val (_, body) = r.value
            com.jarvis.client.voice.VoiceCheckRule.on(body)?.let { _voiceCheck.value = it }
            _voiceCheckNotice.value = com.jarvis.client.voice.VoiceCheckRule.words(body)
                .takeIf { it.isNotBlank() }
        }
    }

    /**
     * The switch. ON is held on a stale link (rule 4) and raises ONE approval
     * card on the PC - nothing is on until the owner approves it. OFF is never
     * held: it only narrows what Atlas checks.
     *
     * @return the PC's own sentence to show under the switch.
     */
    suspend fun setVoiceCheck(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = api.liveWrite(com.jarvis.client.voice.VoiceCheckRule.body(on))) {
            is ApiResult.Ok -> {
                val (code, body) = r.value
                if (code !in 200..299) {
                    val said = com.jarvis.client.voice.VoiceCheckRule.words(body)
                        .ifBlank { liveError(body, code) }
                    _voiceCheckNotice.value = said
                    return said
                }
                val waiting = com.jarvis.client.voice.VoiceCheckRule.waiting(body)
                // Only a real answer moves the switch: an ON that is still
                // waiting for its card must never show as on.
                if (!waiting) {
                    com.jarvis.client.voice.VoiceCheckRule.on(body)?.let { _voiceCheck.value = it }
                } else {
                    refreshPending()
                }
                val said = com.jarvis.client.voice.VoiceCheckRule.words(body)
                _voiceCheckNotice.value = said.takeIf { it.isNotBlank() }
                said
            }
            is ApiResult.Failed -> {
                val said = liveFailed(r.error)
                _voiceCheckNotice.value = said
                said
            }
        }
    }

    /**
     * A phone or video call began or ended (LiveService reads the audio
     * mode): Live mutes itself for it, and unmutes after - never undoing the
     * owner's own Mic off, and never muting again after "Listen anyway"
     * until the call is seen to end. Asked once, not every loop.
     */
    fun liveCall(onCall: Boolean) {
        if (!onCall) liveCallOverridden = false
        val change = com.jarvis.client.voice.LiveRules.callMuteChange(_liveStatus.value, onCall, liveCallOverridden)
        if (change == null) {
            liveCallAsked = null
            return
        }
        val now = SystemClock.elapsedRealtime()
        if (liveCallAsked == change && now - liveCallAskedAt < LIVE_CALL_ASK_MS) return
        liveCallAsked = change
        liveCallAskedAt = now
        scope.launch { livePost(com.jarvis.client.voice.LiveRules.muteBody(change, "call")) }
    }

    /**
     * This phone lost the audio focus while Live is on here - a call ringing
     * or starting while Atlas talks (the review's B6: the audio mode alone
     * was only read between answers). Atlas stops talking, and Live pauses
     * for the call; the service unmutes it when the call is over.
     */
    private fun liveFocusLost() {
        if (!liveOnHere()) return
        val mode = (appContext?.getSystemService(Context.AUDIO_SERVICE) as? android.media.AudioManager)?.mode ?: return
        val ringing = mode == android.media.AudioManager.MODE_RINGTONE
        if (!ringing && !com.jarvis.client.voice.LiveRules.onCall(mode, voice.speaker.voiceCall)) return
        voice.stopSpeaking()
        liveCall(true)
    }

    /** A Live clip came back: "Heard you - thinking" at once when it was the owner's question. */
    fun liveHeard(heard: com.jarvis.client.net.Heard) {
        if (heard.ok && heard.owner && heard.text.isNotBlank() && heard.live.isNotEmpty()) {
            _liveFlash.value = LiveFlash(thinking = true, until = SystemClock.elapsedRealtime() + LIVE_FLASH_MS)
            voice.heardYou()
        }
    }

    /** Atlas's first sound for a Live answer: "Heard you - thinking" goes (the review's C9). */
    fun liveAnswerSounded() {
        if (_liveFlash.value.thinking) _liveFlash.value = LiveFlash()
    }

    /** A Live answer that was side talk: "(not for Atlas)" on the sign for a moment. */
    fun liveSideTalk() {
        _liveFlash.value = LiveFlash(sideTalk = true, until = SystemClock.elapsedRealtime() + LIVE_FLASH_MS)
    }

    /**
     * "Hey Atlas" to this phone while Live runs on the PC (the review's #2
     * and bug 7: it used to be silently ignored). Said in fixed words, and a
     * notification offers to move Live here; both go after 30 seconds.
     */
    private fun offerLiveMove(device: String) {
        _liveMove.value = device
        val words = com.jarvis.client.voice.LiveRules.SEEN.getValue("elsewhere")
            .replace("{device}", com.jarvis.client.voice.LiveRules.deviceWords(device)) + "."
        scope.launch { voice.sayLine(words) }
        appContext?.let { com.jarvis.client.service.LiveService.showMoveOffer(it, device) }
        liveMoveJob?.cancel()
        liveMoveJob = scope.launch {
            delay(LIVE_MOVE_MS)
            clearLiveMove()
        }
    }

    private fun clearLiveMove() {
        _liveMove.value = ""
        liveMoveJob?.cancel()
        appContext?.let { com.jarvis.client.service.LiveService.clearMoveOffer(it) }
    }

    /**
     * A reply that was about Live, not a question to answer (VoiceSession's
     * `onLive`): "let's talk" started or refused, "that's all", too short,
     * the words could not be made out, a pause, "move it here?". Only fixed
     * lines are said.
     */
    private fun onLiveReply(heard: com.jarvis.client.net.Heard) {
        val rules = com.jarvis.client.voice.LiveRules
        val reply = rules.reply(heard.liveIn())
        val now = SystemClock.elapsedRealtime()
        when (reply.action) {
            com.jarvis.client.voice.LiveRules.Action.START -> {
                // "Hey Atlas, let's talk" while App lock would lock the app
                // (or, under "End Live when: Only when the phone's screen
                // locks", while the screen is locked): ended again at once,
                // and nothing is said.
                liveLockEnd(now)?.let { why ->
                    scope.launch { api.liveWrite(rules.stopBody(why)) }
                    return
                }
                scope.launch {
                    if (chat.canCarryIntoLive()) chat.noteCarriedIntoLive() else chat.startLiveConversation()
                    // Started by voice: the session has no chat yet - this
                    // phone names its chat, once, so "Move it here" on
                    // the PC carries it on (the chat audit, 2026-09-28).
                    val active = api.liveWrite(rules.activeBody(chat.conversationIdNow()))
                    // The PC answers that write with the session's status, so a
                    // second round trip to read it is needed only when it did
                    // not (a field-test speed-up, 2026-12-13).
                    val fresh = ((active as? ApiResult.Ok)?.value?.takeIf { it.first == 200 }
                        ?.second?.get("status") as? JsonObject)
                    if (fresh != null) takeLiveStatus(fresh) else liveRead()
                    // "I'm listening." is made on the PC WHILE the microphone
                    // service starts, and played once Live is listening - the
                    // same order as before, one PC round trip sooner.
                    val timing = com.jarvis.client.voice.WakeTiming.shared
                    var listening = false
                    voice.sayLineAfter(
                        reply.say,
                        ready = {
                            listening = beginLiveHere() && awaitLiveListening()
                            if (listening) timing.listening(SystemClock.elapsedRealtime())
                            listening
                        },
                        onPlaying = {
                            timing.line(SystemClock.elapsedRealtime())
                            timing.summary()?.let { Log.i(com.jarvis.client.voice.WakeTiming.TAG, it) }
                        },
                    )
                    if (!listening) {
                        // Android would not let the microphone service start
                        // (or the microphone stopped): the SPLIT reason goes
                        // to the PC and the notice says the same thing
                        // (2026-10-17) - never a default "owner".
                        val stop = liveRefusal()
                        liveStop(com.jarvis.client.voice.LiveRules.whyOf(stop))
                        val words = com.jarvis.client.voice.LiveRules.stopWords(stop)
                        liveNotice(words)
                        voice.sayLine(words)
                    }
                }
            }
            com.jarvis.client.voice.LiveRules.Action.REFUSED -> {
                val why = heard.reason.ifBlank { "Atlas Live could not start." }
                liveNotice(why)
                // Said aloud, in the PC's fixed words (the review's #7).
                scope.launch { voice.sayLine(why) }
            }
            com.jarvis.client.voice.LiveRules.Action.END -> {
                endLiveHere()
                scope.launch {
                    liveRead()
                    voice.sayLine(reply.say)
                }
            }
            com.jarvis.client.voice.LiveRules.Action.MOVE -> offerLiveMove(heard.liveElsewhere)
            com.jarvis.client.voice.LiveRules.Action.STOP ->
                if (settings.interrupt.value != rules.INTERRUPT_OFF) voice.stopSpeaking()
            com.jarvis.client.voice.LiveRules.Action.SHORT -> {
                _liveFlash.value = LiveFlash(short = true, until = now + LIVE_FLASH_MS)
                scope.launch { voice.sayLine(reply.say) }
            }
            com.jarvis.client.voice.LiveRules.Action.TROUBLE ->
                // The owner's voice, but no words could be made of it: Live
                // carries on (the review's bug 2 - it used to stop the mic).
                _liveFlash.value = LiveFlash(trouble = true, until = now + LIVE_FLASH_MS)
            com.jarvis.client.voice.LiveRules.Action.PAUSE,
            com.jarvis.client.voice.LiveRules.Action.LISTEN,
            -> if (reply.say.isNotEmpty()) scope.launch { voice.sayLine(reply.say) }
            com.jarvis.client.voice.LiveRules.Action.ANSWER -> Unit
            // "In the background, ..." (Live errands, 2026-12-19): started on
            // the PC; Live listens on.
            com.jarvis.client.voice.LiveRules.Action.ERRAND -> scope.launch { liveErrandStart(heard.text) }
        }
    }

    // ------------------------------------------------- Live errands ----
    // 2026-12-19 (voice/LiveErrands.kt; backend/jarvis_live_errands.py): a job
    // asked for in Live keeps running on the PC after the owner stops talking.
    // The phone starts it, says the PC's fixed line and keeps listening. When
    // it ends, the phone puts the answer in its chat under the question and
    // says the PC's fixed "done" line while Live is on here (the answer itself
    // is on screen, so no private-answer rule is stepped round by reading it
    // aloud); when Live is not on here, one notification says it is done.

    /** Errands asked on this phone: id to the owner's words. Memory only. */
    private val liveErrands = java.util.concurrent.ConcurrentHashMap<String, String>()
    private val liveErrandsFetching = java.util.Collections.newSetFromMap(
        java.util.concurrent.ConcurrentHashMap<String, Boolean>(),
    )

    private suspend fun liveErrandStart(text: String, quiet: Boolean = false) {
        val rules = com.jarvis.client.voice.LiveErrands
        val body = rules.startBody(text, chat.conversationIdNow()) ?: return
        actionBlocker()?.let {
            voice.sayLine(rules.SAY.getValue("failed"))
            return
        }
        when (val r = api.liveWrite(body)) {
            is ApiResult.Ok -> {
                val json = r.value.second
                (json?.get("id") as? JsonPrimitive)?.takeIf { it.isString }?.content
                    ?.let { liveErrands[it] = text.trim() }
                val say = (json?.get("say") as? JsonPrimitive)?.takeIf { it.isString }?.content
                // `quiet`: a slow answer moved on its own already said so.
                if (!(quiet && r.value.first == 200)) voice.sayLine(say ?: rules.SAY.getValue("failed"))
            }
            is ApiResult.Failed -> voice.sayLine(rules.SAY.getValue("failed"))
        }
        liveRead()
    }

    private fun onLiveErrandEvent(event: SseEvent) {
        val data = event.data as? JsonObject ?: return
        fun s(k: String) = (data[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
        val id = s("id")
        val state = s("state")
        scope.launch {
            if (id != null && state != null && s("device") == com.jarvis.client.voice.LiveRules.ME &&
                state in com.jarvis.client.voice.LiveErrands.ENDED
            ) {
                if (state == "stopped") liveErrands.remove(id) else liveErrandEnded(id)
            }
            liveRead()
            com.jarvis.client.voice.LiveErrands.toFetch(_liveStatus.value).forEach { liveErrandEnded(it) }
        }
    }

    /** One errand asked on this phone ended: fetch it, show it, say or notify. */
    private suspend fun liveErrandEnded(id: String) {
        val rules = com.jarvis.client.voice.LiveErrands
        if (!liveErrandsFetching.add(id)) return
        try {
            val body = rules.idBody("errand_answer", id) ?: return
            val out = (api.liveWrite(body) as? ApiResult.Ok)?.value?.second ?: return
            fun s(k: String) = (out[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
            if ((out["ok"] as? JsonPrimitive)?.booleanOrNull != true) return
            val state = s("state")
            val text = s("text")
            val here = liveOnHere()
            if (state == "done" && !text.isNullOrBlank()) {
                chat.showErrandAnswer(liveErrands[id] ?: s("question").orEmpty(), text)
                if (here) s("say")?.let { voice.sayLine(it) }
                rules.idBody("errand_heard", id)?.let { api.liveWrite(it) }
            } else if (here && state == "failed") {
                s("say")?.let { voice.sayLine(it) }
            }
            if (!here && (state == "done" || state == "failed")) {
                appContext?.let { context ->
                    val locked = notificationsLocked(settings.security.value)
                    val words = rules.NOTICE.getValue(
                        when {
                            locked && state == "done" -> "locked_done"
                            locked -> "locked_failed"
                            state == "done" -> "done"
                            else -> "failed"
                        },
                    )
                    com.jarvis.client.service.ScheduleNotifier.postErrandDone(
                        context, id, rules.NOTICE.getValue("title"), words,
                        rules.NOTICE.getValue(if (state == "done") "locked_done" else "locked_failed"),
                    )
                }
            }
            liveErrands.remove(id)
        } finally {
            liveErrandsFetching.remove(id)
        }
    }

    /** "Stop errand": every errand still working. Never held - stopping is the safe direction. */
    suspend fun liveErrandStop(): String? =
        when (val r = api.liveWrite(com.jarvis.client.voice.LiveErrands.stopBody())) {
            is ApiResult.Ok -> {
                liveRead()
                (r.value.second?.get("say") as? JsonPrimitive)?.takeIf { it.isString }?.content
            }
            is ApiResult.Failed -> liveFailed(r.error)
        }

    /** A tap button: the owner's own words, TYPED - answered on screen, like any typed question. */
    fun liveTap(words: String) {
        voice.clearLiveChips()
        liveType(words)
    }

    /**
     * The Live screen's text box: a typed question, with a typed answer's
     * rules. It keeps Live open. [shared]: text handed over with "Talk about
     * this in Live" (the Share sheet) - sent as its own message, tagged
     * "shared", right before the typed words (or alone): outside text, like
     * any shared item, so the PC treats the chat as having read it.
     */
    fun liveType(words: String, shared: String? = null) {
        val text = words.trim()
        val held = shared?.takeIf { it.isNotBlank() }
        if (text.isEmpty() && held == null) return
        if (held == null && startPhoneUpdate(text)) return
        if (held == null && phoneModelTyped(text)) return
        if (held == null) {
            downloadStatusAnswer(text)?.let { chat.showPhoneAnswer(text, it); return }
        }
        // This is a typed question too, and it does not go through
        // [sendTypedChat]: a read-aloud of the previous typed answer stops here
        // for the same reason (the review's F2), and the offer is cleared by
        // the same rule, so Home cannot offer to read an answer that is no
        // longer the newest one.
        if (readingAloud.value) stopReadingAloud()
        _readAloud.value = null
        if (::voice.isInitialized) voice.clearTranscript()
        scope.launch {
            // The conversation goes on: the PC's quiet clock starts again
            // (the review's B4 - 90 s of typing used to end Live).
            if (liveOnHere()) api.liveWrite(com.jarvis.client.voice.LiveRules.ACTIVE_BODY)
            chat.send(text, provenance = com.jarvis.client.net.Provenance.TYPED, shared = held)
        }
    }

    // ------------------------------------------- read aloud (TYPED answers)

    private val _readAloud = MutableStateFlow<com.jarvis.client.voice.ReadAloud.Offer?>(null)

    /**
     * The one finished TYPED answer this phone may read aloud, with its
     * fail-closed privacy facts ([com.jarvis.client.voice.ReadAloud.Facts]).
     * Null before any answer, after one with no text, and while a new question
     * is being sent. The desktop HUD already reads typed answers aloud under
     * the owner's 2026-10-16 decision; this is the phone's half of that parity
     * gap, spoken in the PC's chosen voice and never with a new route.
     */
    val readAloud: StateFlow<com.jarvis.client.voice.ReadAloud.Offer?> = _readAloud.asStateFlow()

    private val _readingAloud = MutableStateFlow(false)

    /** True while a read-aloud clip is playing (the control says Stop). */
    val readingAloud: StateFlow<Boolean> = _readingAloud.asStateFlow()

    private val _readAloudUnlocked = MutableStateFlow(false)

    /**
     * True while the phone was UNLOCKED at the last live check: no screen lock
     * and App lock not asking for the fingerprint.
     *
     * This is what the one-off "Read it aloud anyway" action (the owner's
     * decision of 2026-11-06) is drawn against - a control for his own tap on
     * his unlocked phone must not be on screen for a locked one. It is a
     * convenience for the DRAWING only: the tap itself asks the live question
     * again ([readAloudLastAnswer]), so a phone that locked after the answer
     * arrived can never be talked into reading it.
     *
     * Refreshed when a typed answer is recorded, when this screen starts or
     * stops (MainActivity's lifecycle observer), and at the tap. Fail closed:
     * false until something says otherwise, so the one-off is never drawn on
     * the strength of a promise.
     */
    val readAloudUnlocked: StateFlow<Boolean> = _readAloudUnlocked.asStateFlow()

    /** Re-reads the live lock for [readAloudUnlocked]. Cheap; safe to call often. */
    fun refreshReadAloudUnlocked() {
        _readAloudUnlocked.value = !readAloudLockedNow()
    }

    /** The link is down or stale now: nothing new can be fetched (the typed path's `OFFLINE`). */
    private fun readAloudStaleNow(): Boolean =
        _link.value != LinkState.CONNECTED || _stale.value

    /** The tool-run watch the voice path already uses, read the same way. */
    private fun readAloudWatch(): com.jarvis.client.voice.PrivateAloud.Watch =
        com.jarvis.client.voice.PrivateAloud.Watch(
            runs = toolRuns,
            drops = streamOpens,
            live = _link.value == LinkState.CONNECTED && !_stale.value,
            privateRuns = privateToolRuns,
            screenRuns = screenReads,
        )

    private var phoneFallbackHolder: com.jarvis.client.localai.PhoneFallback? = null

    @Synchronized
    private fun phoneFallback(app: Context): com.jarvis.client.localai.PhoneFallback =
        phoneFallbackHolder ?: com.jarvis.client.localai.PhoneFallback(
            newController = {
                com.jarvis.client.localai.LocalAiController(
                    engineFactory = {
                        com.jarvis.client.localai.PhoneEngine(
                            llama = com.jarvis.client.localai.LlamaEngine(),
                            litert = com.jarvis.client.localai.LiteRtEngine(app.cacheDir.path),
                        )
                    },
                    store = com.jarvis.client.localai.ModelStoreAndroid.forApp(app),
                    tier = com.jarvis.client.localai.DeviceTiersAndroid.read(app),
                    settings = com.jarvis.client.localai.LocalAiSettings(
                        com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
                    ),
                    history = com.jarvis.client.localai.BenchmarkAndroid.history(app),
                    memory = com.jarvis.client.localai.BenchmarkAndroid.memory(),
                    persona = { com.jarvis.client.localai.SharedPrefsLocalPersona(app).read() },
                    onModelDeleted = { com.jarvis.client.localai.LiteRtEngine.clearCache(app.cacheDir.path, it) },
                    lowMemory = {
                        settings.freeAiMemory.value &&
                            com.jarvis.client.localai.DeviceTiersAndroid.lowOnMemory(app)
                    },
                )
            },
            scope = scope,
            chat = { chat.conversationIdNow() },
            chosen = { purpose -> com.jarvis.client.phonemodel.PhoneModelChoices(app).get(purpose) },
        ).also { phoneFallbackHolder = it }

    /**
     * The phone's own model, when the question just failed because the PC
     * cannot be reached ([com.jarvis.client.localai.PhoneFallbackPolicy]).
     * Null means "not tried or could not answer": the failure notice stays.
     */
    // ---- The phone model's tool list (offline/PhoneSuggest.kt) -------------

    private val _phoneOffer = MutableStateFlow<com.jarvis.client.offline.PhoneSuggest.Offer?>(null)

    /** What the phone's model suggested doing, waiting for the owner's tap. */
    val phoneOffer: StateFlow<com.jarvis.client.offline.PhoneSuggest.Offer?> = _phoneOffer

    private fun offerPhoneTool(
        tool: com.jarvis.client.offline.PhoneSuggest.Tool?,
        question: String,
        provenance: String,
        incognito: Boolean,
        mayKeep: Boolean,
    ) {
        val app = appContext ?: return
        _phoneOffer.value = tool?.let {
            com.jarvis.client.offline.PhoneSuggest.offer(
                tool = it,
                question = question,
                provenance = provenance,
                now = java.time.LocalTime.now(),
                incognito = incognito,
                toolsOn = com.jarvis.client.offline.PhoneToolsAndroid.settings(app).enabled,
                mayKeep = mayKeep,
            )
        }
    }

    /** The owner's tap on the offered button: the only thing that carries it out. */
    fun confirmPhoneOffer() {
        val app = appContext ?: return
        val offer = _phoneOffer.value ?: return
        _phoneOffer.value = null
        val action = offer.action
        val said = if (action != null) {
            runCatching {
                com.jarvis.client.offline.PhoneToolsAndroid.run(app, action) {
                    if (offer.provenance != com.jarvis.client.net.Provenance.VOICE) rememberForPc(it)
                }
            }.getOrNull()
        } else {
            if (!pairingNow) pcWait.bind(settings.host.value)
            when (pcWait.add(offer.question, offer.provenance)) {
                com.jarvis.client.offline.PcWaitList.Add.ADDED ->
                    com.jarvis.client.offline.PcWaitWords.saved(pcWaitSettings(app).auto)
                com.jarvis.client.offline.PcWaitList.Add.FULL -> com.jarvis.client.offline.PcWaitWords.FULL
                com.jarvis.client.offline.PcWaitList.Add.TOO_LONG -> com.jarvis.client.offline.PcWaitWords.TOO_LONG
                com.jarvis.client.offline.PcWaitList.Add.EMPTY -> null
            }
        }
        said?.let { setNotice(it) }
    }

    fun declinePhoneOffer() {
        _phoneOffer.value = null
    }

    private suspend fun phoneFallbackAnswer(
        question: String,
        picture: String?,
        hasFile: Boolean,
        onTool: (com.jarvis.client.offline.PhoneSuggest.Tool) -> Unit = {},
    ): String? {
        val app = appContext ?: return null
        val on = com.jarvis.client.localai.LocalAiSettings(
            com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
        ).enabled
        val photo = com.jarvis.client.localai.PhonePhotos.bytes(picture)
        if (!com.jarvis.client.localai.PhoneFallbackPolicy.eligible(
                chat.problem.value?.kind, on, picture != null, hasFile,
                photoModel = photo != null && phoneSeesPictures(),
            )
        ) {
            return null
        }
        val system = if (photo == null) {
            phoneSystem(app)
        } else {
            phoneSystem(app) + "\n" + com.jarvis.client.localai.PhonePhotos.SYSTEM_LINE
        }
        return phoneThinking(question) { phoneFallback(app).answer(question, system, photo, onTool) }.first
    }

    // ---- The phone's model helping while the PC IS connected (2026-12-19) ----
    // Option 2 of the owner's on-phone model picks: both switches start off
    // (localai/ConnectedHelp.kt).

    private fun connectedHelp(app: Context) = com.jarvis.client.localai.ConnectedHelpSettings(
        com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
    )

    /** The phone model's instructions, with the owner's pinned facts when a copy is kept. */
    private fun phoneSystem(app: Context): String {
        val facts = if (connectedHelp(app).keyFacts) {
            runCatching { com.jarvis.client.localai.KeyFactsStore(app).load() }.getOrDefault(emptyList())
        } else {
            emptyList()
        }
        return listOf(
            com.jarvis.client.localai.PhoneFallbackWords.system(facts),
            com.jarvis.client.offline.HowYouLikeAndroid.forModel(app),
            com.jarvis.client.offline.PhoneDates.todayLine(java.time.LocalDate.now()),
        ).filter { it.isNotBlank() }.joinToString("\n")
    }

    /** How long this PC usually takes to start answering (in memory only). */
    private val quickTiming = com.jarvis.client.localai.QuickAnswerTiming()

    /**
     * Copies the owner's "Always keep in mind" list to this phone, encrypted,
     * when "Keep my key facts on this phone" is on and the PC is connected - at
     * most every [com.jarvis.client.localai.KeyFactsStore.REFRESH_MILLIS]
     * unless [force]. A read only; a failed read keeps the copy it had.
     */
    fun refreshKeyFacts(force: Boolean = false) {
        val app = appContext ?: return
        if (!connectedHelp(app).keyFacts) return
        if (_link.value != LinkState.CONNECTED || _stale.value) return
        val store = com.jarvis.client.localai.KeyFactsStore(app)
        if (!force && System.currentTimeMillis() - store.savedAt() < com.jarvis.client.localai.KeyFactsStore.REFRESH_MILLIS) return
        scope.launch {
            val r = memoryProfile()
            val profile = when (r) {
                is ApiResult.Ok -> com.jarvis.client.net.MemoryProfile.parse(r.value)
                is ApiResult.Failed -> null
            } ?: return@launch
            // Read the switch again: it may have been turned off while the PC answered.
            if (!connectedHelp(app).keyFacts) return@launch
            store.save(
                com.jarvis.client.localai.KeyFacts.select(
                    profile.facts.map { com.jarvis.client.localai.KeyFacts.Pinned(it.text, it.paused) },
                ),
            )
        }
    }

    /** "Keep my key facts on this phone", from the Local AI screen. Off deletes the copy at once. */
    fun setKeyFacts(on: Boolean) {
        val app = appContext ?: return
        connectedHelp(app).setKeyFacts(on)
        if (on) refreshKeyFacts(force = true) else com.jarvis.client.localai.KeyFactsStore(app).clear()
    }

    /** "Quick answers while your PC is slow", from the Local AI screen. */
    fun setQuickAnswers(on: Boolean) {
        val app = appContext ?: return
        connectedHelp(app).setQuickAnswers(on)
    }

    /** "turn on quick answers" / "keep my key facts on the phone" and the rest, typed or said. */
    fun connectedHelpCommand(asked: com.jarvis.client.localai.ConnectedHelpCommand.Asked): String {
        val c = com.jarvis.client.localai.ConnectedHelpCommand
        val app = appContext ?: return c.stateLine(asked.which, false)
        val settings = connectedHelp(app)
        val on = when (asked.which) {
            com.jarvis.client.localai.ConnectedHelpCommand.Which.FACTS -> settings.keyFacts
            com.jarvis.client.localai.ConnectedHelpCommand.Which.QUICK -> settings.quickAnswers
        }
        return when (asked.change) {
            com.jarvis.client.localai.ConnectedHelpCommand.Change.ASK -> c.stateLine(asked.which, on)
            com.jarvis.client.localai.ConnectedHelpCommand.Change.ON -> when (asked.which) {
                com.jarvis.client.localai.ConnectedHelpCommand.Which.FACTS -> { setKeyFacts(true); c.SAID_FACTS_ON }
                com.jarvis.client.localai.ConnectedHelpCommand.Which.QUICK -> { setQuickAnswers(true); c.SAID_QUICK_ON }
            }
            com.jarvis.client.localai.ConnectedHelpCommand.Change.OFF -> when (asked.which) {
                com.jarvis.client.localai.ConnectedHelpCommand.Which.FACTS -> { setKeyFacts(false); c.SAID_FACTS_OFF }
                com.jarvis.client.localai.ConnectedHelpCommand.Which.QUICK -> { setQuickAnswers(false); c.SAID_QUICK_OFF }
            }
        }
    }

    /** True when the phone is warm or saving battery, so the model should not be started. */
    private fun phoneShouldRest(app: Context): Pair<Boolean, Boolean> {
        val power = app.getSystemService(android.os.PowerManager::class.java) ?: return false to false
        val hot = android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.Q &&
            power.currentThermalStatus >= android.os.PowerManager.THERMAL_STATUS_MODERATE
        return hot to power.isPowerSaveMode
    }

    /**
     * Watches one typed question that went to the PC: records how long the PC
     * took to start answering, and - when quick answers are on and the PC is
     * slower than usual - shows the phone model's short answer in the notice
     * line while the PC keeps working. The PC's answer is untouched.
     */
    private fun watchForQuickAnswer(question: String, quick: Boolean): kotlinx.coroutines.Job = scope.launch {
        val sentAt = System.currentTimeMillis()
        val firstWord = launch {
            chat.reply.first { it.isNotEmpty() }
            quickTiming.record(System.currentTimeMillis() - sentAt)
        }
        if (!quick) return@launch
        val app = appContext ?: return@launch
        kotlinx.coroutines.delay(quickTiming.waitMillis())
        val (hot, saver) = phoneShouldRest(app)
        val silent = chat.streaming.value && chat.reply.value.isEmpty()
        if (!com.jarvis.client.localai.QuickAnswerPolicy.stepIn(silent, hot, saver)) return@launch
        val words = runCatching {
            phoneFallback(app).answerPlain(
                question,
                com.jarvis.client.localai.ConnectedHelpWords.QUICK_SYSTEM +
                    com.jarvis.client.localai.KeyFacts.block(
                        if (connectedHelp(app).keyFacts) com.jarvis.client.localai.KeyFactsStore(app).load() else emptyList(),
                    ) + "\n" + com.jarvis.client.offline.PhoneDates.todayLine(java.time.LocalDate.now()),
                com.jarvis.client.phonemodel.Purpose.QUICK,
            )
        }.getOrNull()?.takeIf { it.isNotBlank() } ?: return@launch
        // Shown only while the PC still has not answered: a quick answer that
        // arrives after the real one would only get in the way.
        if (chat.reply.value.isEmpty() && chat.streaming.value) {
            setNotice(
                com.jarvis.client.offline.PhoneSure.withWarning(
                    question, com.jarvis.client.localai.ConnectedHelpWords.quickLabel(words),
                ),
            )
        }
        firstWord.join()
    }

    /** Keeps the PC's Lockdown for the free cloud's check, which runs when the PC is off. */
    private fun noteLockdownForCloud(on: Boolean) {
        val app = appContext ?: return
        com.jarvis.client.cloud.PhoneCloudAndroid.settings(app).notePcLockdown(on)
    }

    /** The free cloud services a card would name for [question], in order, or null when none may be offered. */
    private fun cloudMayOffer(question: String, hasPicture: Boolean, hasFile: Boolean): List<com.jarvis.client.cloud.CloudRoute>? {
        val app = appContext ?: return null
        // The phone's Offline switch: the cloud is never offered while it is on.
        if (com.jarvis.client.offline.PhoneOfflineAndroid.isOn(app)) return null
        // Words from this phone's screenshots never reach a cloud model (2026-12-27).
        val cloud = com.jarvis.client.cloud.PhoneCloudAndroid
        if (cloud.fromScreenshot(app, question)) return null
        val routes = cloud.cardRoutes(app)
        val ok = com.jarvis.client.cloud.PhoneCloudPolicy.offer(
            on = cloud.settings(app).enabled,
            pcUnreachable = com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable(chat.problem.value?.kind),
            hasPicture = hasPicture,
            hasFile = hasFile,
            question = question,
            anyUsable = routes.isNotEmpty(),
            pcLockdown = cloud.settings(app).pcLockdown,
            incognito = chat.temporary.value,
        )
        return routes.takeIf { ok }
    }

    /**
     * With "Yes for this session" still covering a ready service, asks it now;
     * otherwise puts the card up and a line in the chat that its answer will
     * replace. Never sends without one of the owner's taps.
     */
    private suspend fun cloudOfferOrAnswer(
        question: String,
        routes: List<com.jarvis.client.cloud.CloudRoute>,
        kept: String?,
    ): String {
        val cloud = com.jarvis.client.cloud.PhoneCloudAndroid
        if (appContext?.let { cloud.sessionReady(it) } == true) {
            val line = cloudAnswerLine(question, kept)
            chat.showPhoneAnswer(question, line)
            return line
        }
        val waiting = com.jarvis.client.cloud.CloudWords.WAITING_CARD
        val shown = kept?.let { "$waiting\n\n$it" } ?: waiting
        chat.showPhoneAnswer(question, shown)
        cloud.showCard(question, routes, shown, kept)
        return shown
    }

    /** One approved question to the free cloud, as the line the chat shows. */
    private suspend fun cloudAnswerLine(question: String, kept: String?): String {
        val app = appContext ?: return com.jarvis.client.cloud.CloudWords.ALL_FAILED
        setNotice(com.jarvis.client.cloud.CloudWords.WORKING)
        val result = runCatching { com.jarvis.client.cloud.PhoneCloudAndroid.answer(app, question, chat.temporary.value) }.getOrNull()
        if (_notice.value == com.jarvis.client.cloud.CloudWords.WORKING) _notice.value = null
        val line = when (result) {
            is com.jarvis.client.cloud.PhoneCloudBackup.Result.Answered ->
                "${com.jarvis.client.cloud.CloudWords.answered(result.route, result.before)}\n\n${result.text}"
            is com.jarvis.client.cloud.PhoneCloudBackup.Result.NoAnswer -> result.line
            null -> com.jarvis.client.cloud.CloudWords.ALL_FAILED
        }
        return kept?.let { "$line\n\n$it" } ?: line
    }

    /**
     * The owner tapped "Send once" or "Yes for this session" on the free
     * cloud card ([com.jarvis.client.cloud.PhoneCloudAndroid.ask]).
     */
    fun acceptCloudAsk(forSession: Boolean) {
        val answer = if (forSession) com.jarvis.client.cloud.CloudGrant.Answer.SESSION
        else com.jarvis.client.cloud.CloudGrant.Answer.ONCE
        val held = com.jarvis.client.cloud.PhoneCloudAndroid.answerCard(answer) ?: return
        scope.launch {
            val app = appContext
            val line = if (app != null && phoneOnlyNow()) {
                val (said, result) = cloudAloneAnswer(app, held.question, chat.temporary.value, cloudFirst = false)
                said ?: com.jarvis.client.cloud.PhoneOnlyCloud.noAnswer(result)
            } else {
                cloudAnswerLine(held.question, held.kept)
            }
            chat.settleAnswer(held.question, held.shown, line)
        }
    }

    /**
     * The owner tapped "No": nothing is sent. When the cloud was offered
     * first, the phone's own model answers instead, if it can.
     */
    fun declineCloudAsk() {
        val held = com.jarvis.client.cloud.PhoneCloudAndroid.answerCard(com.jarvis.client.cloud.CloudGrant.Answer.NO)
            ?: return
        if (phoneOnlyNow()) {
            chat.settleAnswer(held.question, held.shown, com.jarvis.client.cloud.PhoneOnlyCloud.NOT_SENT)
            return
        }
        scope.launch {
            // The PC was unreachable when the card went up; the chat's problem
            // line is gone by now, so the phone's switch is asked directly.
            val app = appContext
            val phoneOn = app != null && com.jarvis.client.localai.LocalAiSettings(
                com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
            ).enabled
            // Only when the cloud was offered FIRST: otherwise the phone's
            // model already had its turn before the card went up.
            val phone = if (phoneOn && app != null && com.jarvis.client.cloud.PhoneCloudAndroid.settings(app).cloudFirst) {
                runCatching { phoneFallback(app).answer(held.question, phoneSystem(app)) }.getOrNull()?.takeIf { it.isNotBlank() }
            } else {
                null
            }
            val base = phone ?: com.jarvis.client.cloud.CloudWords.DECLINED
            val line = held.kept?.let { "$base\n\n$it" } ?: base
            chat.settleAnswer(held.question, held.shown, line)
        }
    }

    /** Frees the fallback's model; called as the Local AI screen opens, so two are never loaded. */
    fun releasePhoneFallback() {
        val held = phoneFallbackHolder ?: return
        scope.launch { held.release() }
    }

    /**
     * One TYPED question, with the read-aloud facts recorded. A wrapper for
     * [com.jarvis.client.net.ChatSession.send] so the phone knows which tool
     * runs belonged to THIS answer - the facts the voice path gets from its
     * own utterance reply. The watch is read before the send and after it
     * returns, so a tool run between them fails the gate closed.
     *
     * [attachment] is the one document attached to this question
     * ([com.jarvis.client.net.AttachFile]): read on the PC within this turn,
     * never kept. The bytes are held by the caller only until this returns.
     */
    suspend fun sendTypedChat(
        message: String,
        picture: String? = null,
        provenance: String = com.jarvis.client.net.Provenance.TYPED,
        shared: String? = null,
        attachment: com.jarvis.client.net.AttachFile.Ready? = null,
    ): String? {
        val answer = sendTypedChatNow(message, picture, provenance, shared, attachment)
        afterTypedAnswer(answer)
        return answer
    }

    /**
     * Whether a finished job's notice may carry the Reply box right now
     * ([com.jarvis.client.net.NotificationReply.offered]): never while the
     * notice itself is hidden (App lock, "Hide memory lists", no secure lock).
     */
    fun notificationReplyOffered(): Boolean =
        com.jarvis.client.net.NotificationReply.offered(notificationsLockedNow())

    /**
     * A reply typed into a notice's Reply box (2026-12-12;
     * [com.jarvis.client.net.NotificationReply]). It goes to Atlas as a typed
     * chat message, with the notice's title before it as "shared" context -
     * or joins the follow-up list when Atlas is still answering, because a new
     * send would cut that answer off. Refused, unsent, while the phone or
     * Atlas is locked, and when the link is not live ([live]). Returns the
     * words the notice changes to. It answers no card and approves nothing.
     */
    suspend fun replyFromNotification(raw: CharSequence?, title: String?, live: Boolean): String {
        val reply = com.jarvis.client.net.NotificationReply
        val words = reply.clean(raw) ?: return reply.EMPTY
        if (!::settings.isInitialized || !::chat.isInitialized) return reply.LOCKED
        val appLocked = appLockWouldLock(SystemClock.elapsedRealtime(), settings.security.value)
        if (!reply.sendable(screenLocked(), appLocked, notificationsLockedNow())) return reply.LOCKED
        if (!live) return reply.OFFLINE
        val provenance = reply.provenance(words)
        if (chat.streaming.value) {
            return if (followUps.add(words, provenance) == com.jarvis.client.net.FollowUpQueue.Add.ADDED) {
                kickFollowUps()
                reply.QUEUED
            } else {
                reply.FAILED
            }
        }
        val answer = sendTypedChat(words, provenance = provenance, shared = reply.context(title))
        return if (answer.isNullOrBlank()) reply.FAILED else reply.SENT
    }

    /**
     * Messages typed while an answer was still arriving, waiting their turn
     * ([com.jarvis.client.net.FollowUpQueue]). In memory only.
     */
    val followUps = com.jarvis.client.net.FollowUpQueue()

    /**
     * Questions asked ON THE SIDE while a plan task runs
     * ([com.jarvis.client.net.SideQuestions], 2026-12-15). In memory only.
     */
    val sideQuestions = com.jarvis.client.net.SideQuestions()

    /**
     * Ask [words] as a side question: its own request, on its own coroutine,
     * never cancelling or touching the answer (and plan task) that is running
     * ([com.jarvis.client.net.ChatSession.askOnTheSide]). Returns false - and
     * sends nothing - when the link is not live or a side question is already
     * being answered; the caller then queues the words the ordinary way.
     */
    fun askOnTheSide(words: String, provenance: String): Boolean {
        if (!::chat.isInitialized || _link.value != LinkState.CONNECTED || _stale.value) return false
        val id = sideQuestions.start(words) ?: return false
        if (::voice.isInitialized) voice.clearTranscript()
        scope.launch {
            val out = runCatching {
                chat.askOnTheSide(words, provenance) { soFar -> sideQuestions.update(id, soFar) }
            }.getOrElse { e ->
                // A cancelled scope is the app going away: nothing to show then.
                if (e is kotlinx.coroutines.CancellationException) throw e
                com.jarvis.client.net.SideQuestions.Outcome.Failed(com.jarvis.client.net.SideQuestions.FAILED_PREFIX)
            }
            sideQuestions.finish(id, out)
        }
        return true
    }

    /** The voice draft being recorded in pieces (phone memory only; [com.jarvis.client.voice.VoiceDraft]). */
    val voiceDraft = com.jarvis.client.voice.VoiceDraft()

    /** A queued clip was heard: it joins the list, in the order spoken. */
    private fun addSpokenFollowUp(
        words: String,
        spoken: com.jarvis.client.net.FollowUpQueue.Spoken,
        stopsBefore: Int,
    ) {
        val from = if (spoken.heard.unverifiedVoice) {
            com.jarvis.client.net.Provenance.VOICE_UNVERIFIED
        } else {
            com.jarvis.client.net.Provenance.VOICE
        }
        when (followUps.add(words, from, spoken)) {
            com.jarvis.client.net.FollowUpQueue.Add.ADDED -> {
                // Stop pressed while it was being heard: it waits, as the others do.
                if (followUps.stops != stopsBefore) {
                    followUps.pause(com.jarvis.client.net.FollowUpQueue.Pause.STOPPED)
                } else {
                    kickFollowUps()
                }
            }
            com.jarvis.client.net.FollowUpQueue.Add.FULL ->
                setNotice(com.jarvis.client.net.FollowUpQueue.FULL)
            com.jarvis.client.net.FollowUpQueue.Add.TOO_LONG ->
                setNotice(com.jarvis.client.net.FollowUpQueue.TOO_LONG)
            com.jarvis.client.net.FollowUpQueue.Add.EMPTY -> Unit
        }
    }

    /** A spoken turn ended: send the next waiting message, or hold the list. */
    private fun afterVoiceTurn(answerMissing: Boolean) {
        if (answerMissing) {
            followUps.pause(
                if (chat.error.value != null) com.jarvis.client.net.FollowUpQueue.Pause.FAILED
                else com.jarvis.client.net.FollowUpQueue.Pause.STOPPED,
            )
        } else {
            kickFollowUps()
        }
    }

    /** The mic-button choice, re-read from the PC and remembered here. */
    fun refreshMicPress() {
        if (!::settings.isInitialized) return
        scope.launch {
            api.micPress().onOk {
                settings.setMicPress(com.jarvis.client.voice.MicPress.of(it))
            }
        }
    }

    /** The owner's tap in this phone's Settings. */
    fun setMicPress(mode: com.jarvis.client.voice.MicPress.Mode) {
        scope.launch {
            api.setMicPress(mode.id).onOk { settings.setMicPress(mode) }
            refreshMicPress()
        }
    }

    /** A typed answer just ended: hold the list if it did not end well, else start handing messages over. */
    private fun afterTypedAnswer(answer: String?) {
        if (answer.isNullOrBlank()) {
            // "Send now" cut this answer off: start the list (or leave it to the
            // run [sendFollowUpNow]'s own look already started).
            val s = followUps.state.value
            if ((s.jump && chat.error.value == null) || s.running) {
                kickFollowUps()
                return
            }
            followUps.pause(
                if (chat.error.value != null) com.jarvis.client.net.FollowUpQueue.Pause.FAILED
                else com.jarvis.client.net.FollowUpQueue.Pause.STOPPED,
            )
            return
        }
        if (followUps.beginRun()) scope.launch { drainFollowUps() }
    }

    /** A message joined the list: if nothing is answering and the list is not held, start it. */
    fun kickFollowUps() {
        saveQueuedForPc()
        if (!chat.streaming.value && followUps.beginRun()) scope.launch { drainFollowUps() }
    }

    /** The owner's "Send next" on a held list. Sends nothing unless the app is idle. */
    fun resumeFollowUps() {
        followUps.resume()
        if (!chat.streaming.value && followUps.beginRun()) scope.launch { drainFollowUps() }
    }

    /**
     * The owner's "Send now" on one waiting message (2026-12-15). It goes NEXT:
     * an answer still arriving is stopped (as Stop would) and this message is
     * sent in its place. The others keep their place; a held list stays held
     * after it. One tap, one message.
     */
    private const val SEND_NOW_SETTLE_MS = 500L

    fun sendFollowUpNow(id: Long) {
        if (!followUps.jumpTo(id)) return
        // A reply still being spoken is cut off too: the picked message goes
        // now. A tapped read-aloud the owner asked to keep is not a reply.
        if (!keepReadingNow()) voice.stopSpeaking()
        if (!chat.streaming.value) {
            kickFollowUps()
            return
        }
        setNotice(com.jarvis.client.net.FollowUpQueue.SENDING_NOW)
        chat.cancel()
        // A typed turn's own ending picks the message up (afterTypedAnswer or
        // drainFollowUps). A turn started another way (Live typing) does not
        // drain the list, so look once more after it has settled; beginRun lets
        // only one run start.
        scope.launch {
            kotlinx.coroutines.delay(SEND_NOW_SETTLE_MS)
            if (followUps.state.value.jump) kickFollowUps()
        }
    }

    /**
     * One message at a time, each only after the one before it came back with
     * a real answer. Each message leaves the list as it is handed over and is
     * never put back or sent a second time.
     */
    private suspend fun drainFollowUps() {
        try {
            while (true) {
                // A spoken turn still talking finishes first.
                voice.awaitIdle()
                // A phone with no PC answers them itself.
                if (!phoneOnlyNow() && (_link.value != LinkState.CONNECTED || _stale.value)) {
                    saveQueuedForPc()
                    followUps.pause(com.jarvis.client.net.FollowUpQueue.Pause.OFFLINE)
                    return
                }
                val next = followUps.takeNext() ?: return
                val spoken = next.voice
                val failed = if (spoken != null && !liveOnHere()) {
                    !voice.runQueued(next.text, spoken)
                } else {
                    sendTypedChatNow(next.text, provenance = next.provenance).isNullOrBlank()
                }
                if (failed) {
                    // "Send now" cut this answer off: the picked message goes straight away.
                    if (followUps.state.value.jump && chat.error.value == null) continue
                    followUps.pause(
                        if (chat.error.value != null) com.jarvis.client.net.FollowUpQueue.Pause.FAILED
                        else com.jarvis.client.net.FollowUpQueue.Pause.STOPPED,
                    )
                    return
                }
            }
        } finally {
            followUps.endRun()
        }
    }

    /** What the car reader says to [message], or null when it is not for the car reader. */
    private suspend fun carAnswer(app: Context, message: String): String? {
        val ask = com.jarvis.client.car.CarWords.parse(message) ?: return null
        val car = com.jarvis.client.car.CarSettings(app)
        val words = com.jarvis.client.car.CarCopy
        return when (ask) {
            com.jarvis.client.car.CarWords.Ask.Off -> {
                car.on = false
                words.TURNED_OFF
            }
            com.jarvis.client.car.CarWords.Ask.On -> {
                car.on = true
                if (car.plug == null) words.ON_PICK_PLUG else words.TURNED_ON
            }
            is com.jarvis.client.car.CarWords.Ask.Read -> {
                val plug = car.plug
                when {
                    // Never set up: the sentence goes to Atlas like any other.
                    plug == null && !car.on -> null
                    !car.on -> words.IS_OFF
                    plug == null -> words.PICK_PLUG
                    !com.jarvis.client.car.CarCopy.permitted(app) -> words.NO_PERMISSION
                    else -> {
                        setNotice(words.READING)
                        try {
                            com.jarvis.client.car.CarLink.visit(app, plug, stillOn = { car.on }) { send ->
                                com.jarvis.client.car.CarReport.run(ask, send)
                            } ?: words.NOT_REACHED
                        } catch (e: kotlinx.coroutines.CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            words.NOT_REACHED
                        } finally {
                            if (_notice.value == words.READING) _notice.value = null
                        }
                    }
                }
            }
        }
    }

    private suspend fun sendTypedChatNow(
        message: String,
        picture: String? = null,
        provenance: String = com.jarvis.client.net.Provenance.TYPED,
        shared: String? = null,
        attachment: com.jarvis.client.net.AttachFile.Ready? = null,
        // A message from the kept list (offline/PcWait.kt): it goes to the PC
        // and nowhere else, so the phone's own answers and keeping are skipped.
        fromPcWait: Boolean = false,
    ): String? {
        // A new question owns the one speaker from here (the review's F2,
        // 2026-10-27). Clearing the offer alone stopped NOTHING: the OLD answer
        // kept being read, and Home draws the control only for the answer the
        // runtime holds and only when nothing is streaming - so from Send until
        // the new answer finished there was no way to stop it, and the control
        // then said "Stop" for the answer before this one. Guarded so a typed
        // question sent over a SPOKEN answer does not cut the voice's speech.
        if (readingAloud.value && !keepReadingNow()) stopReadingAloud()
        _readAloud.value = null
        if (::voice.isInitialized) voice.clearTranscript()
        if (!fromPcWait) _phoneOffer.value = null
        // Read now, so switching Incognito mid-send cannot get this one kept.
        val incognito = chat.temporary.value
        // "Start a private chat" is this phone's own switch: the words go nowhere.
        // Only the owner's own typed or spoken words.
        if (!fromPcWait && picture == null && attachment == null && shared == null &&
            (provenance == com.jarvis.client.net.Provenance.TYPED ||
                provenance == com.jarvis.client.net.Provenance.VOICE) &&
            com.jarvis.client.net.TemporaryChat.asksToStart(message)
        ) {
            val line = when {
                incognito -> com.jarvis.client.net.TemporaryChat.ALREADY
                phoneOnlyNow() -> com.jarvis.client.net.TemporaryChat.NEEDS_PC
                else -> setTemporaryChat(true) ?: return null
            }
            setNotice(line)
            return line
        }
        // The car reader add-on (car/): a typed sentence about the car is read
        // by this phone from the plug. Nothing is intercepted until it is set up.
        if (!fromPcWait && provenance == com.jarvis.client.net.Provenance.TYPED &&
            picture == null && attachment == null && shared == null
        ) {
            appContext?.let { carAnswer(it, message) }?.let { line ->
                chat.showPhoneAnswer(message, line)
                return line
            }
        }
        // "How sure are you?" about an answer this phone gave: answered here.
        if (!fromPcWait && picture == null && attachment == null && shared == null) {
            phoneSureAnswer(message)?.let { line ->
                chat.showPhoneAnswer(message, line)
                return line
            }
        }
        // "Just this phone": no PC to try first, so straight to the phone's own answers.
        if (!fromPcWait && phoneOnlyNow()) {
            return phoneOnlyAnswer(message, provenance, picture, attachment != null, incognito, shared)
        }
        // Sentences about the chats this phone keeps are answered here
        // (offline/PhoneChats.kt); nothing is sent.
        if (!fromPcWait && picture == null && attachment == null && shared == null) {
            com.jarvis.client.offline.PhoneChatsCommand.command(message)?.let { asked ->
                phoneChatsCommand(asked)?.let { line ->
                    chat.showPhoneAnswer(message, line)
                    return line
                }
            }
        }
        val start = readAloudWatch()
        var header: String? = null
        // Help while the PC is connected (2026-12-19, both switches off by
        // default): keep the pinned-facts copy fresh, and watch for a slow
        // first word so the phone's model can give a quick labelled answer.
        refreshKeyFacts()
        val watch = if (!fromPcWait && _link.value == LinkState.CONNECTED) {
            val app = appContext
            val quick = app != null && com.jarvis.client.localai.QuickAnswerPolicy.eligible(
                quickOn = connectedHelp(app).quickAnswers,
                localAiOn = com.jarvis.client.localai.LocalAiSettings(
                    com.jarvis.client.localai.SharedPrefsLocalAiFlags(app),
                ).enabled,
                typed = provenance == com.jarvis.client.net.Provenance.TYPED,
                hasPicture = picture != null,
                hasFile = attachment != null,
            )
            // No quick answer to a crisis message: the PC gives its own words.
            watchForQuickAnswer(message, quick && !com.jarvis.client.offline.PhoneCrisis.crisis(message))
        } else {
            null
        }
        // The watch ends with the answer, and also if this send is cancelled
        // or throws, so no quick answer appears for a question that is gone.
        val watchEnd = watch?.let { w ->
            kotlinx.coroutines.currentCoroutineContext()[kotlinx.coroutines.Job]?.invokeOnCompletion { w.cancel() }
        }
        com.jarvis.client.ui.parts.StatusMoments.play(com.jarvis.client.ui.theme.MotionArea.PLANE)
        val answer = chat.send(
            message,
            picture = picture,
            provenance = provenance,
            shared = shared,
            onRoute = { route -> header = route },
            attachment = attachment,
        ).also { watch?.cancel(); watchEnd?.dispose() }
        // Does the question name one of the owner's projects? An offer only
        // (net/ProjectOffer.kt): a question with two buttons, never a switch.
        if (provenance == com.jarvis.client.net.Provenance.TYPED && !answer.isNullOrBlank()) {
            runCatching { chat.considerProject(message) }
        }
        // Does the question promise something on a day? An offer only
        // (net/PromiseOffer.kt): only the owner's tap sets a reminder up.
        // A typed line with no picture, file or shared text only.
        if (provenance == com.jarvis.client.net.Provenance.TYPED && !answer.isNullOrBlank() &&
            picture == null && attachment == null && shared == null
        ) {
            runCatching { considerPromise(message) }
        }
        // The PC could not be reached and the owner has Local AI on: answer
        // with the phone's own small model, labelled as such. Never kept in
        // the conversation sent to the PC, never read aloud through the PC.
        if (answer.isNullOrBlank() && !fromPcWait) {
            // The crisis check (offline/PhoneCrisis.kt) before anything else:
            // the PC's own words, never kept for the PC, never the cloud.
            phoneCrisisAnswer(message, spoken = false)?.let { return it }
            // A timer, alarm, reminder or note the PC could not take: done on
            // the phone itself, by fixed rules and with no model (2026-12-14).
            if (picture == null && attachment == null &&
                com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable(chat.problem.value?.kind)
            ) {
                // Not when the connection broke mid-send: the PC may have done it.
                com.jarvis.client.offline.BrokenSend.instead(
                    chat.problem.value?.kind, message, java.time.LocalDateTime.now(),
                )?.let { line ->
                    chat.showPhoneAnswer(message, line)
                    return line
                }
                val own = provenance == com.jarvis.client.net.Provenance.TYPED ||
                    provenance == com.jarvis.client.net.Provenance.VOICE
                phoneToolAnswer(message, own = own)?.let { line ->
                    chat.showPhoneAnswer(message, line)
                    return line
                }
                phoneSureAnswer(message, pcAway = true)?.let { line ->
                    chat.showPhoneAnswer(message, line)
                    return line
                }
            }
            // Kept for the PC (offline/PcWait.kt) when it surely did not get
            // it. The phone's own model may still give a quick answer now; the
            // PC answers the kept message properly when it is back.
            val kept = keepForPc(message, provenance, picture != null, attachment != null, shared != null, incognito)
            // A job only the PC can do: said plainly, with no model and no cloud.
            if (picture == null && attachment == null &&
                com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable(chat.problem.value?.kind)
            ) {
                com.jarvis.client.offline.PhoneSure.cannot(message)?.let { line ->
                    val shown = kept?.let { "$line\n\n$it" } ?: line
                    chat.showPhoneAnswer(message, shown)
                    return shown
                }
            }
            // The free cloud (cloud/PhoneCloud.kt): offered only for a typed,
            // not-private question with the backup on and a key saved, and
            // sent only after the owner's tap (or their "Yes for this
            // session"). First or after the phone's own model, as they chose.
            val cloudOffer = cloudMayOffer(message, picture != null, attachment != null)
            val cloudFirst = cloudOffer != null && appContext?.let {
                com.jarvis.client.cloud.PhoneCloudAndroid.settings(it).cloudFirst
            } == true
            if (cloudOffer != null && cloudFirst) return cloudOfferOrAnswer(message, cloudOffer, kept)
            var tool: com.jarvis.client.offline.PhoneSuggest.Tool? = null
            phoneFallbackAnswer(message, picture, attachment != null) { tool = it }?.let { labelled ->
                notePhoneAnswer(message)
                if (kept != null && !incognito) {
                    pcWait.noteAnswer(message, labelled.removePrefix(com.jarvis.client.localai.PhoneFallbackWords.PREFIX))
                }
                // Not waiting to be sent: the phone's answer goes to the PC's history.
                // Only when the PC surely never got the question, so it is not kept twice.
                if (!incognito && com.jarvis.client.offline.PcWaitRules.surelyNotArrived(chat.problem.value?.kind) &&
                    pcWait.state.value.items.none { it.text == message.trim() }
                ) {
                    keepChatForPc(message, labelled)
                }
                offerPhoneTool(
                    tool, message, provenance, incognito,
                    mayKeep = kept == null && shared == null &&
                        com.jarvis.client.offline.PcWaitRules.surelyNotArrived(chat.problem.value?.kind) &&
                        com.jarvis.client.offline.PcWaitRules.keeps(provenance, false, false, false),
                )
                val shown = kept?.let { "$labelled\n\n$it" } ?: labelled
                chat.showPhoneAnswer(message, shown, picture = picture != null)
                return shown
            }
            if (cloudOffer != null) return cloudOfferOrAnswer(message, cloudOffer, kept)
            kept?.let { line ->
                chat.showPhoneAnswer(message, line)
                return line
            }
        }
        val now = readAloudWatch()
        // routeOrNull, NOT route: null is "the PC did not say", and the gate must
        // fail CLOSED on it. `route(header)` always answers a Route (SILENT_ROUTE
        // for a missing header), so `route != null` could never be false and the
        // `!hasRoute` branch of ReadAloud.Facts was dead - a fail-open this
        // feature's own decision says must not exist (docs/DECISIONS.md,
        // 2026-10-27). The voice path keeps using route(): it must still speak
        // the answer, it just must not read a private one aloud.
        val route = com.jarvis.client.voice.PrivateAloud.routeOrNull(header)
        val facts = com.jarvis.client.voice.ReadAloud.Facts(
            hasRoute = route != null,
            privateGate = route?.privateGate == true,
            injectedFacts = route?.injectedFacts ?: 0,
            injectedSensitive = route?.injectedSensitive ?: 0,
            toolRan = com.jarvis.client.voice.PrivateAloud.toolRan(start, now),
            toolsKnown = com.jarvis.client.voice.PrivateAloud.toolsKnown(start, now),
            screenRead = com.jarvis.client.voice.PrivateAloud.screenRead(start, now),
            stale = readAloudStaleNow(),
            // A locked phone never speaks: the screen lock, or App lock
            // wanting the fingerprint again (the rule "Hear it" already uses).
            locked = readAloudLockedNow(),
            // The phone's own setting of 2026-11-05, which the owner's
            // decision of 2026-11-06 extended to this typed path: it lifts
            // ONLY the remembered-facts rule, and only when that is the only
            // blocker (ReadAloud.Facts.mayRead).
            phoneMemoryAloud = settings.readMemoriesAloud.value,
        )
        // The same answer the facts were built from: what the one-off action
        // may be drawn against. Never a second lock read that could disagree
        // with `facts.locked`.
        _readAloudUnlocked.value = !facts.locked
        val text = answer?.trim().orEmpty()
        if (text.isNotEmpty()) {
            _readAloud.value = com.jarvis.client.voice.ReadAloud.Offer(text, facts)
            // Keep THIS answer's facts under its own turn id, so its own menu
            // can read THAT answer aloud later (2026-11-07) under the same
            // rules it was built with. Bounded and in memory only.
            com.jarvis.client.voice.PrivateAloud.turnId(header)?.let { id ->
                rememberAnswerOffer(id, com.jarvis.client.voice.ReadAloud.Offer(text, facts))
            }
        }
        return answer
    }

    /** The owner's own message being read now (its words), or null. */
    private val _readingMine = MutableStateFlow<String?>(null)
    val readingMine: StateFlow<String?> = _readingMine.asStateFlow()

    /**
     * "Read aloud" on a long-pressed message of the owner's own, in the voice
     * for their messages. A second press stops. Needs the PC: it hides any
     * password or code first and makes the sound, so with the PC unreachable
     * nothing is read and nothing is sent anywhere else. Returns the sentence
     * to show when it did not read, "" when it did or was stopped.
     */
    suspend fun readMineAloud(text: String): String {
        if (_readingMine.value == text) {
            stopReadingAloud()
            return ""
        }
        if (readAloudLockedNow()) return com.jarvis.client.voice.ReadAloud.LOCKED
        if (readAloudStaleNow()) return com.jarvis.client.voice.ReadAloud.OFFLINE
        if (_readingAloud.value) stopReadingAloud()
        if (voice.speakerBusy()) return com.jarvis.client.voice.ReadAloud.BUSY
        _readingMine.value = text
        try {
            val words = when (val r = api.mineWords(text)) {
                is com.jarvis.client.net.ApiResult.Ok -> r.value
                is com.jarvis.client.net.ApiResult.Failed ->
                    return com.jarvis.client.voice.ReadAloud.CANNOT
            }
            if (_readingMine.value != text) return ""
            val sentences = com.jarvis.client.voice.ReadAloud.sentences(words)
            if (sentences.isEmpty()) return com.jarvis.client.voice.ReadAloud.NOTHING
            _readingAloud.value = true
            return speakAloud(sentences, mine = true)
        } finally {
            if (_readingMine.value == text) _readingMine.value = null
        }
    }

    /**
     * "Read aloud" on the last finished typed answer: the PC synthesises the
     * answer in Atlas's chosen voice ([com.jarvis.client.net.JarvisApi.say],
     * one request per sentence, capped by
     * [com.jarvis.client.voice.ReadAloud.READ_ALOUD_SENTENCE_CAP]) and it plays
     * here. Returns the one sentence to show when it did not speak; "" when it
     * (or was stopped on purpose).
     *
     * [oneOff] is the refusal strip's own "Read it aloud anyway" action (the
     * owner's decision of 2026-11-06): it reads THIS answer once, on this tap,
     * and nothing at all is stored afterwards - it is not a setting and not a
     * standing grant. It is allowed only when the answer's ONLY blockers are
     * remembered non-sensitive facts or a screen read
     * ([com.jarvis.client.voice.ReadAloud.Facts.oneOffAt]), and only while the
     * phone is unlocked and the link is fresh at the tap itself: a lock or a
     * stale link is never overridable, and every other refusal keeps its one
     * line and offers nothing.
     */
    suspend fun readAloudLastAnswer(oneOff: Boolean = false): String {
        val offer = _readAloud.value ?: return com.jarvis.client.voice.ReadAloud.NOTHING
        if (oneOff) {
            // The drawing was a moment ago; the tap is now. Ask the live
            // questions first, and fail closed.
            val lockedNow = readAloudLockedNow()
            _readAloudUnlocked.value = !lockedNow
            if (lockedNow) return com.jarvis.client.voice.ReadAloud.LOCKED
            if (readAloudStaleNow()) return com.jarvis.client.voice.ReadAloud.OFFLINE
            if (!offer.facts.oneOffAt(unlockedNow = true)) {
                return offer.refusal ?: com.jarvis.client.voice.ReadAloud.ON_SCREEN
            }
        } else if (!offer.mayRead) {
            return offer.refusal ?: com.jarvis.client.voice.ReadAloud.ON_SCREEN
        }
        if (_readingAloud.value) return ""
        if (voice.speakerBusy()) return com.jarvis.client.voice.ReadAloud.BUSY
        val sentences = com.jarvis.client.voice.ReadAloud.sentences(offer.text)
        if (sentences.isEmpty()) return com.jarvis.client.voice.ReadAloud.NOTHING
        _readingAloud.value = true
        // Keep it going once this screen is gone (2026-11-15, the owner:
        // "it should continue the read outloud" when he leaves the app, and his
        // answer that a locked phone keeps going too). The service is what stops
        // Android freezing the process mid-sentence; the read itself is still
        // this loop's.
        return speakAloud(sentences)
    }

    /**
     * Say every piece, in order: "" when it finished or was stopped, or the one
     * refusal word when it could not.
     *
     * ONE PLACE FOR BOTH PATHS (2026-11-15). The last-answer read and the
     * per-answer read had the same loop twice; the owner's report - a long note
     * that "will just stop", with "huge gaps between each paragraph" - is fixed
     * here once, for both.
     *
     * PREFETCH. Each piece is one round trip to the PC's say route, so the next
     * piece is asked for while the current one is being spoken. That is what
     * turns the gap between paragraphs into a gap between sentences: the PC
     * synthesises ahead instead of the phone waiting.
     *
     * ONE FAILED PIECE IS NOT A FAILED ANSWER. A dropped request skips that
     * piece and the read carries on; three in a row means the PC or the link is
     * gone, and the read stops with the ordinary refusal rather than quietly
     * skipping half the answer. NoEngine still stops at once: there is nothing to
     * fall back to that would not send the words off this phone.
     */
    private suspend fun speakAloud(pieces: List<String>, mine: Boolean = false): String {
        _readingAloud.value = true
        // Keep it going once this screen is gone (2026-11-15, the owner: "it
        // should continue the read outloud" when he leaves the app, and his
        // answer that a locked phone keeps going too). The service is what stops
        // Android freezing the process mid-sentence; the read itself is this
        // loop's.
        com.jarvis.client.service.ReadAloudService.start(appContext)
        var pending: kotlinx.coroutines.Deferred<com.jarvis.client.net.ApiResult<com.jarvis.client.net.SaidAloud>>? = null
        try {
            // `arm()` first: Speaker's `cancelled` is sticky, so a read after
            // any Stop would otherwise do nothing at all.
            voice.speaker.arm()
            var failures = 0
            for ((index, piece) in pieces.withIndex()) {
                if (!_readingAloud.value) return ""
                val asked = pending ?: scope.async { if (mine) api.say(piece, true) else api.say(piece) }
                pending = if (index + 1 < pieces.size) {
                    scope.async { api.say(pieces[index + 1], mine) }
                } else {
                    null
                }
                when (val said = asked.await()) {
                    is com.jarvis.client.net.ApiResult.Ok -> {
                        failures = 0
                        when (val clip = said.value) {
                            is com.jarvis.client.net.SaidAloud.Audio ->
                                voice.speaker.play(clip.wav)
                            // No engine on the PC: never fall back to the phone's
                            // own network voice for a typed answer - the words stay
                            // on screen, said plainly.
                            is com.jarvis.client.net.SaidAloud.NoEngine ->
                                return com.jarvis.client.voice.ReadAloud.NO_ENGINE
                        }
                    }
                    is com.jarvis.client.net.ApiResult.Failed -> {
                        failures += 1
                        if (failures >= 3) return com.jarvis.client.voice.ReadAloud.CANNOT
                    }
                }
                if (!_readingAloud.value) return ""
            }
            return ""
        } finally {
            pending?.cancel()
            _readingAloud.value = false
            com.jarvis.client.service.ReadAloudService.stop(appContext)
        }
    }

    /** A read-aloud is running and the owner asked for new messages to leave it. */
    private fun keepReadingNow(): Boolean =
        ::settings.isInitialized && settings.keepReading.value && _readingAloud.value

    /** Stop a read-aloud in progress (the control says Stop while speaking). */
    fun stopReadingAloud() {
        _readingMine.value = null
        _readingAloud.value = false
        voice.speaker.stop()
        // ...and with it the service that was keeping the process awake, so no
        // notification is left saying Atlas is reading when it is not.
        com.jarvis.client.service.ReadAloudService.stop(appContext)
    }

    /**
     * Every finished TYPED answer's privacy facts this app run, by turn id -
     * bounded, in memory only, and never on disk (2026-11-07). The per-answer
     * "Read out loud" in that answer's own menu needs the facts its own answer
     * was built with; the newest-only [readAloud] offer cannot serve an older
     * one. An answer from before this run has no entry, and is refused in words
     * ([com.jarvis.client.voice.ReadAloud.OLD_ANSWER]) rather than guessed at.
     */
    private val answerOffers =
        object : LinkedHashMap<String, com.jarvis.client.voice.ReadAloud.Offer>(16, 0.75f, true) {}

    private fun rememberAnswerOffer(
        turnId: String,
        offer: com.jarvis.client.voice.ReadAloud.Offer,
    ) {
        synchronized(answerOffers) {
            answerOffers[turnId] = offer
            while (answerOffers.size > 20) {
                val oldest = answerOffers.keys.firstOrNull() ?: break
                answerOffers.remove(oldest)
            }
        }
    }

    private fun answerOffer(turnId: String?): com.jarvis.client.voice.ReadAloud.Offer? {
        if (turnId.isNullOrEmpty()) return null
        return synchronized(answerOffers) { answerOffers[turnId] }
    }

    /**
     * "Read out loud" in ONE answer's own menu (the owner's ask of 2026-11-07),
     * for THAT answer. Returns "" when it is speaking (or was stopped), and the
     * fixed refusal line otherwise - the same shape [readAloudLastAnswer] has.
     *
     * THE RULES ARE THE SAME ONES, per answer: a locked phone, a stale link and
     * a busy speaker refuse FIRST; then the facts THIS answer was built with
     * ([com.jarvis.client.voice.ReadAloud.Offer.mayRead]) decide - a sensitive
     * saved fact, a private tool, a private answer or an unreadable route keeps
     * it on screen with its own words. Nothing here widens a rule, and an
     * answer whose facts are not kept (an older run) is refused, not guessed.
     */
    suspend fun readAnswerAloud(turnId: String?, text: String): String {
        val wanted = text.trim()
        if (wanted.isEmpty()) return com.jarvis.client.voice.ReadAloud.NOTHING
        if (readAloudLockedNow()) {
            _readAloudUnlocked.value = false
            return com.jarvis.client.voice.ReadAloud.LOCKED
        }
        if (readAloudStaleNow()) return com.jarvis.client.voice.ReadAloud.OFFLINE
        val offer = answerOffer(turnId) ?: return com.jarvis.client.voice.ReadAloud.OLD_ANSWER
        if (offer.text.trim() != wanted) {
            return com.jarvis.client.voice.ReadAloud.OLD_ANSWER
        }
        if (!offer.mayRead) {
            return offer.refusal ?: com.jarvis.client.voice.ReadAloud.ON_SCREEN
        }
        if (_readingAloud.value) return ""
        if (voice.speakerBusy()) return com.jarvis.client.voice.ReadAloud.BUSY
        val sentences = com.jarvis.client.voice.ReadAloud.sentences(offer.text)
        if (sentences.isEmpty()) return com.jarvis.client.voice.ReadAloud.NOTHING
        _readingAloud.value = true
        // The same continuity as the last-answer read: leaving the app, PiP and
        // a locked phone no longer end a read the owner started (2026-11-15).
        return speakAloud(sentences)
    }

    /**
     * True when a read must not START now: the screen is locked, or App lock
     * would ask for the fingerprint again. Asked once, before a read begins -
     * not during one: by the owner's decision of 2026-11-15 a read that has
     * started carries on through HOME, PiP and the lock screen.
     */
    private fun readAloudLockedNow(): Boolean =
        screenLocked() || appLockWouldLock(SystemClock.elapsedRealtime(), settings.security.value)

    /** The microphone service is in the foreground (Android said yes), within a few seconds. */
    private suspend fun awaitLiveListening(): Boolean =
        withTimeoutOrNull(LIVE_LISTEN_WAIT_MS) {
            com.jarvis.client.service.LiveService.listening.first { it }
        } == true

    /** Live is on here: the microphone service and the watcher. False when Android refused the service. */
    private fun beginLiveHere(): Boolean {
        // Defence in depth for the one moment the permission can vanish between
        // the gate above and this call (a revocation mid-flight): the service is
        // never started without it, and the card gets the same sentence.
        if (!liveMicGrantedNow()) {
            _liveMicBlocked.value = com.jarvis.client.voice.LiveMicGate.decide(
                granted = false, rationale = true, askedBefore = true,
            )
            return false
        }
        val started = appContext?.let { com.jarvis.client.service.LiveService.start(it) } ?: false
        watchLive()
        return started
    }

    /**
     * Why this phone's microphone service did not start: the refusal the
     * service recorded where it caught it (the split catch, 2026-10-17), or
     * the generic microphone stop when it did not say. NEVER [LiveRules.
     * LiveStop.OWNER]: this is the reason the PC is told, and both apps word
     * "owner" as "You ended it." - the lie the owner's Pixel 9 showed him.
     */
    private fun liveRefusal(): com.jarvis.client.voice.LiveRules.LiveStop =
        com.jarvis.client.service.LiveService.refusedStop
            ?: com.jarvis.client.voice.LiveRules.LiveStop.MIC_STOPPED

    /**
     * Live is over here: the microphone closes, the watcher stops (unless it
     * is the one asking - [cancelWatch] false), and the end tone plays.
     */
    private fun endLiveHere(cancelWatch: Boolean = true) {
        val was = liveOnHere() || liveWatch?.isActive == true
        appContext?.let { com.jarvis.client.service.LiveService.stop(it) }
        voice.clearLiveChips()
        liveCallAsked = null
        liveCallOverridden = false
        liveWarnJob?.cancel()
        if (cancelWatch) liveWatch?.cancel()
        liveLinkDown = false
        if (was) {
            voice.speaker.playTone(
                com.jarvis.client.voice.HeardSound.samples(com.jarvis.client.voice.LiveRules.END_TONE),
                com.jarvis.client.voice.HeardSound.RATE,
            )
        }
    }

    /**
     * Once a second while Live is on here: the session, the fixed lines when
     * it changed by itself ("Two minutes left...", "Live ended - the time was
     * up."), the link, and App lock. When the link to the PC drops, the phone
     * says so in its own offline voice (the PC's voice cannot reach it); the
     * microphone is closed meanwhile (LiveRules.listen, rule 4). When it
     * comes back with Live still on here, listening starts again and it says
     * "I'm back." (the review's B3); after a long drop it stops trying.
     */
    private fun watchLive() {
        if (liveWatch?.isActive == true) return
        liveWatch = scope.launch {
            var failures = 0
            var wasDown = false
            while (true) {
                delay(if (failures >= LIVE_WATCH_FAILURES) LIVE_WATCH_SLOW_MS else LIVE_WATCH_MS)
                val before = _liveStatus.value
                when (val r = api.liveStatus()) {
                    is ApiResult.Ok -> {
                        failures = 0
                        takeLiveStatus(r.value)
                    }
                    is ApiResult.Failed -> failures += 1
                }
                val now = _liveStatus.value
                val here = com.jarvis.client.voice.LiveRules.onHere(now)
                val down = com.jarvis.client.voice.LiveRules.linkDown(
                    failures, _stale.value, _link.value == LinkState.CONNECTED,
                )
                // The Live microphone reads this: closed while the link is down.
                liveLinkDown = down
                if (down && !wasDown && here) {
                    runCatching { voice.sayOnDevice(com.jarvis.client.voice.LiveRules.LINK_LOST_SAID) }
                }
                if (!down && failures == 0 && wasDown && here) {
                    // Back: listening again (the service may have stopped).
                    appContext?.let { com.jarvis.client.service.LiveService.start(it) }
                    // The PC's quiet clock kept running through the drop, so
                    // after a 20-30 s gap Live could end "because it's quiet"
                    // with the owner never heard (field test 2026-12-18,
                    // finding 1). The drop was not quiet: start it again.
                    runCatching { api.liveWrite(com.jarvis.client.voice.LiveRules.ACTIVE_BODY) }
                    voice.sayLine(com.jarvis.client.voice.LiveRules.LINK_BACK_SAID)
                }
                // Down stays down until a check is answered, not merely "not three yet".
                wasDown = down || (wasDown && failures > 0)
                if (failures >= LIVE_WATCH_FAILURES) {
                    // Nothing is heard meanwhile; the watcher keeps looking,
                    // more slowly, for a while.
                    appContext?.let { com.jarvis.client.service.LiveService.stop(it) }
                    if (failures >= LIVE_WATCH_GIVE_UP) {
                        endLiveHere(cancelWatch = false)
                        break
                    }
                    continue
                }
                if (!here && failures == 0) {
                    val line = com.jarvis.client.voice.LiveRules.transition(before, now)
                    endLiveHere(cancelWatch = false)
                    // "Live ended - Resume" (the Atlas Live extras): after an
                    // end here the PC can resume, for the rest of its 10 minutes.
                    com.jarvis.client.voice.LiveExtras.resumeFor(now)?.let { ms ->
                        val words = (now?.get("ended_words") as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()
                        appContext?.let { com.jarvis.client.service.LiveService.showResume(it, words, ms) }
                    }
                    if (line.isNotEmpty()) voice.sayLine(line)
                    break
                }
                if (here) {
                    // Without voice training the PC hears this phone only while
                    // it keeps saying it is unlocked.
                    if ((now?.get("untrained") as? JsonPrimitive)?.content == "true") {
                        runCatching {
                            api.liveWrite(com.jarvis.client.voice.LiveRules.unlockedBody(screenLocked()))
                        }
                    }
                    val line = com.jarvis.client.voice.LiveRules.transition(before, now)
                    if (line.isNotEmpty()) sayLiveLine(line)
                    val lockEnd = liveLockEnd(SystemClock.elapsedRealtime())
                    if (lockEnd != null) {
                        // In its own job: liveStop ends this watcher.
                        scope.launch { liveStop(lockEnd) }
                        break
                    }
                }
            }
        }
    }

    /**
     * Does a lock end Live on this phone now - "app_lock", "screen_lock" or
     * null ([com.jarvis.client.data.SecurityRules.liveEndsNow], the Security
     * screen's "End Live when"; the owner's decision of 2026-09-28).
     */
    private fun liveLockEnd(nowMs: Long): String? {
        // With no trained voice, the phone's lock is the only thing that says
        // who is holding it, so a lock ends Live whatever "End Live when" says.
        val open = (_liveStatus.value?.get("untrained") as? JsonPrimitive)?.content == "true"
        if (open && screenLocked()) return "screen_lock"
        val security = settings.security.value
        return com.jarvis.client.data.SecurityRules.liveEndsNow(
            security,
            appLockWouldLock = appLockWouldLock(nowMs, security),
            screenLocked = screenLocked(),
        )
    }

    /** The phone's own screen lock is on (a PIN, pattern or password is needed to get in). */
    private fun screenLocked(): Boolean =
        (appContext?.getSystemService(Context.KEYGUARD_SERVICE) as? android.app.KeyguardManager)
            ?.isDeviceLocked == true

    /**
     * This phone's own screen lock, for the ONE voice-check rule (2026-11-03):
     * true or false, or null when this app cannot read it. Null always keeps
     * every check (`voice/VoiceCheckRule.kt`), so a phone that cannot say is a
     * phone that does not silently stop checking - and an older phone sends
     * nothing at all, which the PC reads the same way.
     */
    private fun phoneLockedForVoiceCheck(): Boolean? =
        appContext?.let {
            (it.getSystemService(Context.KEYGUARD_SERVICE) as? android.app.KeyguardManager)
                ?.isDeviceLocked
        }

    /**
     * A fixed line while Live runs. "Two minutes left..." used to be skipped
     * when Atlas was talking (the review's #3): it waits for the answer to
     * end, for up to a minute.
     */
    private suspend fun sayLiveLine(line: String) {
        if (voice.sayLine(line)) return
        liveWarnJob?.cancel()
        liveWarnJob = scope.launch {
            repeat(LIVE_LINE_RETRIES) {
                delay(1000)
                if (!liveOnHere()) return@launch
                if (voice.sayLine(line)) return@launch
            }
        }
    }

    private const val LIVE_MISSING = "This PC's Atlas does not have Atlas Live yet. Run " +
        "scripts\\apply-patches.ps1 on the PC to add it."

    /**
     * What a locked phone says instead of answering a question (2026-11-02).
     *
     * The owner's own rule, said in his words: an answer writes a personal
     * record, so it needs the phone unlocked - the same rule the approval
     * envelope keeps for Approve, without pretending an answer is an approval.
     * One sentence, shown as a toast, because the app is very likely not on
     * screen when a notification's button is pressed.
     */
    const val ANSWER_NEEDS_UNLOCK =
        "Unlock your phone to answer - the answer writes a personal record."
    private const val LIVE_WATCH_MS = 1000L

    /** How often a captured notification asks the PC for its switch again, at most. */
    private const val PHONE_NOTIFICATIONS_RECHECK_MS = 15_000L
    private const val LIVE_WATCH_SLOW_MS = 5000L
    private const val LIVE_WATCH_FAILURES = 10
    private const val LIVE_WATCH_GIVE_UP = 10 + 120 // about ten more minutes, every 5 s
    private const val LIVE_CALL_ASK_MS = 3000L
    private const val LIVE_FLASH_MS = 6000L
    private const val LIVE_NOTICE_MS = 30_000L
    /** Status reads after a Live start whose answer was lost (finding 9, 2026-12-18). */
    private const val LIVE_START_CATCH_UP_TRIES = 3
    private const val LIVE_START_CATCH_UP_GAP_MS = 2_000L
    private const val LIVE_MOVE_MS = 30_000L
    private const val LIVE_STOP_RETRIES = 12
    private const val LIVE_STOP_RETRY_MS = 5000L
    private const val LIVE_LINE_RETRIES = 60
    private const val LIVE_LISTEN_WAIT_MS = 4000L

    /**
     * A "tell me when" cannot look (backend jarvis_tellme.py, 2026-09-28):
     * read its `broken` notice by id and show it - an ordinary notification,
     * never ringing, an urgent watch included (only a real match rings).
     * While App lock or "Hide memory lists and chat history" is on, only the
     * generic words. Once per telling, even when a reconnect replays the event.
     */
    private fun onTellMeBroken(id: String, eventId: String? = null) {
        val context = appContext ?: return
        val kind = com.jarvis.client.net.Schedule.TELLME
        flushResumePoint()
        val arrived = System.currentTimeMillis()
        scope.launch {
            val job = when (val r = api.scheduleJob(id)) {
                is ApiResult.Ok -> com.jarvis.client.net.Schedule.parseOne(r.value)
                is ApiResult.Failed -> null
            }
            val key = com.jarvis.client.net.Schedule.shownKey(id, job?.brokenAt, eventId, arrived, "#broken@")
            val fresh = synchronized(scheduleShown) {
                if (scheduleShown.size > 500) scheduleShown.clear()
                scheduleShown.add(key)
            }
            if (!fresh) return@launch
            val security = settings.security.value
            val locked = notificationsLocked(security)
            val (title, text) = com.jarvis.client.net.Schedule.brokenNotification(job, locked)
            com.jarvis.client.service.ScheduleNotifier.post(
                context, id, kind, title, text, com.jarvis.client.net.Schedule.TELLME_BROKEN_LOCK_SCREEN,
                ring = false,
                key = key,
            )
        }
    }

    // ------------------------------------------------- Focus sessions ----
    // The owner's decision of 2026-09-25 - see [com.jarvis.client.net.Focus]
    // and ui/screens/FocusPlate.kt. A timer plus Quiet; the PC watches which
    // app or site is in front and speaks on the PC only. This phone starts and
    // stops a session and shows the countdown, the counts and the report card.

    private val _focusTick = MutableStateFlow(0)

    /** Goes up on every `focus` event and after every change made from this phone. */
    val focusTick: StateFlow<Int> = _focusTick.asStateFlow()

    /** `GET /api/focus`. A read: never held. */
    suspend fun focus(): ApiResult<JsonObject> = api.focus()

    /**
     * Start a session of [minutes], optionally "on" something. Held on a
     * stale link (rule 4): it makes Atlas watch. No approval card - the
     * owner asked, and the PC reads only which app or site is in front and
     * keeps only counts (docs/JARVIS-API.md section 31).
     */
    suspend fun focusStart(minutes: Int, on: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Focus.startBody(minutes, on)
            ?: return false to com.jarvis.client.net.Focus.BAD_MINUTES
        return focusPost(com.jarvis.client.net.Focus.START_PATH, body)
    }

    /**
     * ONE thing to the running session: pause, resume, extend or stop.
     * Resume and extend are held on a stale link; pause and stop are let
     * through - they only make Atlas do less.
     */
    suspend fun focusAct(action: String): Pair<Boolean, String> {
        if (action in com.jarvis.client.net.Focus.HELD_WHEN_STALE) {
            actionBlocker()?.let { return false to it }
        }
        val body = com.jarvis.client.net.Focus.actBody(action)
            ?: return false to "That is not something the phone can do to a focus session."
        return focusPost(com.jarvis.client.net.Focus.ACT_PATH, body)
    }

    private suspend fun focusPost(path: String, body: String): Pair<Boolean, String> =
        when (val r = api.focusWrite(path, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Focus.said(r.value).also {
                _focusTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }

    // ------------------------------------------ Talk to a chatbot for me ----
    // The owner's decisions of 2026-09-27 and 2026-09-28 - see
    // [com.jarvis.client.net.Chatbot] and ui/screens/ChatbotPlate.kt. Atlas
    // asks an AI chatbot about something for the owner, within limits
    // approved on ONE card on the PC. This phone starts one, shows it, pauses,
    // resumes and stops it, asks for new limits, and keeps an ongoing
    // notification while one is going (service/ChatbotNotifier.kt).

    private val _chatbotTick = MutableStateFlow(0)

    /**
     * Goes up while a conversation is going (every [Chatbot.POLL_MS], from
     * [watchChatbot]) and after every change made from this phone, so Brain's
     * "Talk to a chatbot for me" reads itself again.
     */
    val chatbotTick: StateFlow<Int> = _chatbotTick.asStateFlow()

    /** The last conversation this phone showed or started, so its summary stays after it ends. */
    @Volatile var chatbotLastId: String? = null

    /** The last comparison this phone showed or started ("Ask several and compare"), likewise. */
    @Volatile var chatbotLastCompareId: String? = null

    private var chatbotWatcher: kotlinx.coroutines.Job? = null

    /** `GET /api/chatbot/status` - the one [id] names, or the latest still going. A read. */
    suspend fun chatbotStatus(id: String?): ApiResult<JsonObject> =
        api.chatbotStatus(id).onOk { noteHandoff(it) }

    /** `GET /api/chatbot/status?compare=` - the comparison [id] names. A read. */
    suspend fun chatbotCompareStatus(id: String): ApiResult<JsonObject> = api.chatbotStatus(null, id)

    /**
     * "Ask several and compare": the PC raises ONE approval card listing every
     * chatbot, and nothing is sent before a yes. Held on a stale link (rule 4).
     */
    suspend fun chatbotCompareStart(
        chatbots: List<String>,
        goal: String,
        maxMessages: Int?,
        maxMinutes: Int?,
        never: List<String>,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Chatbot.compareBody(chatbots, goal, maxMessages, maxMinutes, never)
            ?: return false to "That cannot be sent: check the chatbots, the goal and the never-send words."
        return when (val r = api.chatbotWrite(com.jarvis.client.net.Chatbot.COMPARE_START_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Chatbot.said(r.value).also { (ok, _) ->
                if (ok) {
                    val id = (r.value.body?.get("compare") as? kotlinx.serialization.json.JsonPrimitive)
                        ?.takeIf { it.isString }?.content
                    if (id != null) chatbotLastCompareId = id
                    watchChatbot()
                }
                _chatbotTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not started. " + describe(r.error))
        }
    }

    /** Stop the whole comparison. Never held, never a card: it only makes Atlas do less. */
    suspend fun chatbotCompareStop(id: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.Chatbot.compareStopBody(id)
            ?: return false to "That is not a comparison this phone knows."
        return chatbotPost(com.jarvis.client.net.Chatbot.COMPARE_STOP_PATH, body)
    }

    /**
     * Ask the PC for a conversation: it raises ONE approval card, and nothing
     * is sent before a yes. Held on a stale link (rule 4).
     */
    suspend fun chatbotStart(
        chatbot: String,
        goal: String,
        maxMessages: Int?,
        maxMinutes: Int?,
        never: List<String>,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Chatbot.startBody(chatbot, goal, maxMessages, maxMinutes, never)
            ?: return false to "That cannot be sent: check the goal and the never-send words."
        return when (val r = api.chatbotWrite(com.jarvis.client.net.Chatbot.START_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Chatbot.said(r.value).also { (ok, _) ->
                if (ok) {
                    val id = (r.value.body?.get("session") as? kotlinx.serialization.json.JsonPrimitive)
                        ?.takeIf { it.isString }?.content
                    if (id != null) chatbotLastId = id
                    watchChatbot()
                }
                _chatbotTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not started. " + describe(r.error))
        }
    }

    /** Stop one conversation. Never held, never a card: it only makes Atlas do less. */
    suspend fun chatbotStop(id: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.Chatbot.stopBody(id)
            ?: return false to "That is not a conversation this phone knows."
        return chatbotPost(com.jarvis.client.net.Chatbot.STOP_PATH, body)
    }

    /** New limits: a NEW card on the PC. Held on a stale link. */
    suspend fun chatbotLimits(
        id: String,
        maxMessages: Int?,
        maxMinutes: Int?,
        never: List<String>?,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Chatbot.limitsBody(id, maxMessages, maxMinutes, never)
            ?: return false to "That is not a conversation this phone knows."
        return chatbotPost(com.jarvis.client.net.Chatbot.LIMITS_PATH, body)
    }

    /** Pause: the conversation runs as a task, so this is the task's own Pause. Never held. */
    suspend fun chatbotPause(): Pair<Boolean, String> =
        when (val r = pauseTask()) {
            is ApiResult.Ok -> {
                _chatbotTick.update { n -> n + 1 }
                true to "Pausing. The reply on its way is read first, then it stops."
            }
            is ApiResult.Failed -> false to ("Not paused. " + describe(r.error))
        }

    /** Resume: the task's own Resume, which raises its own card on the PC. Held on a stale link. */
    suspend fun chatbotResume(): Pair<Boolean, String> =
        when (val r = resumeTask()) {
            is ApiResult.Ok -> {
                _chatbotTick.update { n -> n + 1 }
                true to com.jarvis.client.net.TaskControl.RESUME_ASKED
            }
            is ApiResult.Failed -> false to ("Not resumed. " + describe(r.error))
        }

    private suspend fun chatbotPost(path: String, body: String): Pair<Boolean, String> =
        when (val r = api.chatbotWrite(path, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Chatbot.said(r.value).also {
                _chatbotTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }

    /**
     * While a conversation is going: read it every [Chatbot.POLL_MS], keep the
     * ongoing notification ("Talking to Gemini, 3 of 5" with Stop) in step,
     * and tick [chatbotTick]. Ends - and takes the notification away - once
     * nothing is going, or after the PC could not be read five times running
     * (a Stop that cannot reach the PC is no use; an activity event or the
     * plate starts it again). One watcher at a time.
     */
    fun watchChatbot() {
        if (chatbotWatcher?.isActive == true) return
        chatbotWatcher = scope.launch {
            var misses = 0
            while (true) {
                val r = api.chatbotStatus(null)
                val ctx = appContext
                if (r is ApiResult.Ok) {
                    misses = 0
                    // "Solve it here": a page waiting for the owner.
                    noteHandoff(r.value)
                    val v = com.jarvis.client.net.Chatbot.parse(r.value)
                    val s = v?.session
                    val c = v?.compare
                    if (s != null && s.live) {
                        chatbotLastId = s.id
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.post(ctx, s)
                    } else if (c != null && c.live) {
                        // "Ask several and compare": the same line, for the whole comparison.
                        chatbotLastCompareId = c.id
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.postCompare(ctx, c)
                    } else {
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.cancel(ctx)
                        _chatbotTick.update { n -> n + 1 }
                        break
                    }
                } else {
                    misses += 1
                    if (misses >= 5) {
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.cancel(ctx)
                        break
                    }
                }
                _chatbotTick.update { n -> n + 1 }
                kotlinx.coroutines.delay(com.jarvis.client.net.Chatbot.POLL_MS)
            }
        }
    }

    // ------------------------------- Chat with customer support for me ----
    // The owner's decisions of 2026-09-28 - see [com.jarvis.client.net.Support]
    // and ui/screens/SupportPlate.kt. Atlas chats with a company's customer
    // support in the owner's name, on the PC; ONE card lists every detail it
    // may give, and every offer gets its own card. This phone starts one,
    // shows it, takes over, resumes (the task's own card) and stops it, and
    // answers a waiting offer with Decline or "Say something else" - never
    // Accept (that is only ever the offer's card). It keeps an ongoing
    // notification while one is going (service/ChatbotNotifier.postSupport).

    private val _supportTick = MutableStateFlow(0)

    /** Goes up while a support chat is going, and after every change from this phone. */
    val supportTick: StateFlow<Int> = _supportTick.asStateFlow()

    /** The last support chat this phone showed or started, so its end stays on screen. */
    @Volatile var supportLastId: String? = null

    private var supportWatcher: kotlinx.coroutines.Job? = null

    /** `GET /api/chatbot/status?support=` - the one [id] names, or the latest going. A read. */
    suspend fun supportStatus(id: String?): ApiResult<JsonObject> =
        api.supportStatus(id).onOk { noteHandoff(it) }

    /** Ask the PC for a support chat: ONE approval card. Held on a stale link (rule 4). */
    suspend fun supportStart(
        company: String,
        address: String?,
        goal: String,
        rows: List<com.jarvis.client.net.Support.Detail>,
        maxMessages: Int?,
        maxMinutes: Int?,
        maxQueueMinutes: Int?,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Support.startBody(company, address, goal, rows, maxMessages,
            maxMinutes, maxQueueMinutes)
            ?: return false to "That cannot be sent: check the company, the goal and the details."
        return when (val r = api.supportWrite(com.jarvis.client.net.Support.START_PATH, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Support.said(r.value).also { (ok, _) ->
                if (ok) {
                    val id = (r.value.body?.get("support") as? kotlinx.serialization.json.JsonPrimitive)
                        ?.takeIf { it.isString }?.content
                    if (id != null) supportLastId = id
                    watchSupport()
                }
                _supportTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not started. " + describe(r.error))
        }
    }

    /** Stop a support chat. Never held, never a card: it only makes Atlas do less. */
    suspend fun supportStop(id: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.Support.idBody(id)
            ?: return false to "That is not a support chat this phone knows."
        return supportPost(com.jarvis.client.net.Support.STOP_PATH, body)
    }

    /** Take over: Atlas stops sending. Never held, never a card. */
    suspend fun supportTakeover(id: String): Pair<Boolean, String> {
        val body = com.jarvis.client.net.Support.idBody(id)
            ?: return false to "That is not a support chat this phone knows."
        return supportPost(com.jarvis.client.net.Support.TAKEOVER_PATH, body)
    }

    /**
     * Decline or "Say something else" (both send words: held on a stale link)
     * or Take over (not held) about the waiting offer. Never accept.
     */
    suspend fun supportAnswer(id: String, offer: Int, choice: String, text: String?): Pair<Boolean, String> {
        if (choice != "takeover") actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Support.answerBody(id, offer, choice, text)
            ?: return false to "That cannot be sent."
        return supportPost(com.jarvis.client.net.Support.ANSWER_PATH, body)
    }

    private suspend fun supportPost(path: String, body: String): Pair<Boolean, String> =
        when (val r = api.supportWrite(path, body)) {
            is ApiResult.Ok -> com.jarvis.client.net.Support.said(r.value).also {
                _supportTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }

    /**
     * While a support chat is going: read it every [Support.POLL_MS], keep the
     * ongoing notification ("Chat with Groupon: offer waiting" with Stop) in
     * step, and tick [supportTick]. Ends - and takes the notification away -
     * once nothing is going, or after five failed reads. One watcher at a time.
     */
    fun watchSupport() {
        if (supportWatcher?.isActive == true) return
        supportWatcher = scope.launch {
            var misses = 0
            while (true) {
                val r = api.supportStatus(null)
                val ctx = appContext
                if (r is ApiResult.Ok) {
                    misses = 0
                    noteHandoff(r.value)
                    val c = com.jarvis.client.net.Support.parse(r.value)?.chat
                    if (c != null && c.live) {
                        supportLastId = c.id
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.postSupport(ctx, c)
                    } else {
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.cancelSupport(ctx)
                        _supportTick.update { n -> n + 1 }
                        break
                    }
                } else {
                    misses += 1
                    if (misses >= 5) {
                        if (ctx != null) com.jarvis.client.service.ChatbotNotifier.cancelSupport(ctx)
                        break
                    }
                }
                _supportTick.update { n -> n + 1 }
                kotlinx.coroutines.delay(com.jarvis.client.net.Support.POLL_MS)
            }
        }
    }

    // ----------------------------------------------------- Solve it here ----
    // The owner's decision of 2026-09-28 - see [com.jarvis.client.net.Handoff],
    // service/HandoffNotifier.kt and ui/screens/HandoffScreen.kt. A chatbot
    // website or a support chat paused at a captcha, a sign-in page or an
    // "unusual activity" page: an alert (site and reason only; generic under
    // App lock), and "Solve it here" - a live picture of that one browser
    // window and the owner's own taps and typing to it, only while Atlas is
    // paused there (the PC checks that on every picture and every input).

    private val _handoffOffer = MutableStateFlow<com.jarvis.client.net.Handoff.Offer?>(null)

    /** The page waiting for the owner, as last read with a chatbot or support status. */
    val handoffOffer: StateFlow<com.jarvis.client.net.Handoff.Offer?> = _handoffOffer.asStateFlow()

    /** The alert already raised, so one pause alerts once. */
    @Volatile private var handoffAlerted: String? = null

    private val _handoffStuck = MutableStateFlow<Pair<String, String>?>(null)

    /**
     * The PC's own line for the window Atlas is stuck on (the owner's setting
     * of 2026-10-08: "Stop early"), read from `handoff.stuck` - or null. Shown
     * on the "Solve it here" screen once the offer has ended that way, so the
     * owner is told plainly which window to solve the puzzle in on the PC.
     */
    val handoffStuck: StateFlow<Pair<String, String>?> = _handoffStuck.asStateFlow()

    private val _handoffOpen = MutableStateFlow(false)

    /**
     * True when a Brain plate's "Solve it here" was tapped and the screen is
     * not open yet: MainActivity opens it and calls [handoffOpened].
     */
    val handoffOpen: StateFlow<Boolean> = _handoffOpen.asStateFlow()

    fun openHandoff() {
        _handoffOpen.value = true
    }

    fun handoffOpened() {
        _handoffOpen.value = false
    }

    /** The hand-off this phone started and has not ended, so a rotation keeps it. */
    @Volatile var handoffActive: String? = null
        private set

    /**
     * A chatbot or support status was read: alert once for a page newly
     * waiting for the owner, take the alert away once nothing waits.
     */
    private fun noteHandoff(status: JsonObject?) {
        val o = com.jarvis.client.net.Handoff.offer(status)
        _handoffOffer.value = o
        // "Stop early" (the owner's setting of 2026-10-08): the PC's own line
        // naming the window it is stuck on, or null. Never invented here.
        _handoffStuck.value = com.jarvis.client.net.Handoff.stuck(status)
        val ctx = appContext ?: return
        if (o == null) {
            if (handoffAlerted != null) com.jarvis.client.service.HandoffNotifier.cancel(ctx)
            handoffAlerted = null
            return
        }
        if (handoffAlerted == o.key) return
        handoffAlerted = o.key
        val locked = notificationsLocked(settings.security.value)
        com.jarvis.client.service.HandoffNotifier.post(ctx, o, locked = locked)
        addHandoffPicture(ctx, o)
        watchHandoff()
    }

    /**
     * The alert is already up with its words; a picture of the check joins it
     * when the PC can give one. Not asked for while the words are hidden.
     */
    private fun addHandoffPicture(ctx: android.content.Context, o: com.jarvis.client.net.Handoff.Offer) {
        val notifier = com.jarvis.client.service.HandoffNotifier
        fun hidden() = notifier.mustHide(ctx, notificationsLocked(settings.security.value))
        if (!com.jarvis.client.net.Handoff.wantsPreview(o, hidden())) return
        scope.launch {
            val r = api.handoffPreview(o)
            if (r !is ApiResult.Ok) return@launch
            val jpeg = com.jarvis.client.net.Handoff.previewJpeg(r.value.code, r.value.body) ?: return@launch
            val picture = notifier.picture(jpeg) ?: return@launch
            // Solved or locked while the picture was on its way: leave the alert be.
            if (handoffAlerted != o.key || hidden()) return@launch
            notifier.post(ctx, o, locked = false, picture = picture)
        }
    }

    private var handoffWatcher: kotlinx.coroutines.Job? = null

    /**
     * While the alert is up: look again now and then, so solving it on the PC
     * takes it away. Stops after the PC could not be read five times running.
     */
    private fun watchHandoff() {
        if (handoffWatcher?.isActive == true) return
        handoffWatcher = scope.launch {
            var misses = 0
            while (handoffAlerted != null && misses < 5) {
                delay(com.jarvis.client.net.Handoff.ALERT_CHECK_MS)
                val r = api.chatbotStatus(null)
                if (r is ApiResult.Ok) {
                    misses = 0
                    noteHandoff(r.value)
                } else {
                    misses++
                }
            }
        }
    }

    /**
     * "Solve it here": start passing that one window on. No card - nothing
     * leaves the owner's own devices - but not on a stale link: the picture
     * would be old and every input held anyway. The hand-off id, or why not.
     */
    suspend fun handoffStart(o: com.jarvis.client.net.Handoff.Offer): Pair<String?, String?> {
        actionBlocker()?.let { return null to it }
        val body = com.jarvis.client.net.Handoff.startBody(o)
            ?: return null to "That is not a page this phone knows."
        return when (val r = api.handoffWrite(com.jarvis.client.net.Handoff.START_PATH, body)) {
            is ApiResult.Ok -> {
                val h = (r.value.body?.get("handoff") as? JsonPrimitive)?.takeIf { it.isString }?.content
                if (r.value.code in 200..299 && com.jarvis.client.net.Handoff.validHid(h)) {
                    handoffActive = h
                    h to null
                } else {
                    null to ((r.value.body?.get("error") as? JsonPrimitive)?.content
                        ?: "Your PC did not start it. Try again.")
                }
            }
            is ApiResult.Failed -> null to describe(r.error)
        }
    }

    /**
     * The picture of a filled-in web form for a "submit this form" card
     * (FormReview). A read: never held. Kept by the card that asked only.
     */
    suspend fun formPicture(id: String): com.jarvis.client.net.FormReview.Answer =
        when (val r = api.formPicture(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.FormReview.answer(r.value.code, r.value.body)
            is ApiResult.Failed ->
                if (r.error is ApiError.NotFound) {
                    com.jarvis.client.net.FormReview.Answer.Gone
                } else {
                    com.jarvis.client.net.FormReview.Answer.Failed(com.jarvis.client.net.FormReview.COULD_NOT_LOAD)
                }
        }

    /** One picture of that window, kept by the screen that asked only. A read: never held. */
    suspend fun handoffFrame(h: String): com.jarvis.client.net.Handoff.Answer =
        when (val r = api.handoffFrame(h)) {
            is ApiResult.Ok -> com.jarvis.client.net.Handoff.answer(r.value.code, r.value.body).also {
                if (it is com.jarvis.client.net.Handoff.Answer.Ended && handoffActive == h) handoffActive = null
            }
            is ApiResult.Failed -> com.jarvis.client.net.Handoff.Answer.Failed(describe(r.error))
        }

    /**
     * One input from the owner (a body made by [com.jarvis.client.net.Handoff]).
     * Held on a stale link (rule 4). Null when it reached the page; else the
     * answer the screen shows.
     */
    suspend fun handoffInput(body: String?): com.jarvis.client.net.Handoff.Answer? {
        com.jarvis.client.net.Handoff.inputHeld(_stale.value || _link.value != LinkState.CONNECTED)?.let {
            return com.jarvis.client.net.Handoff.Answer.Failed(it)
        }
        if (body == null) return com.jarvis.client.net.Handoff.Answer.Failed("That cannot be passed on.")
        return when (val r = api.handoffWrite(com.jarvis.client.net.Handoff.INPUT_PATH, body)) {
            is ApiResult.Ok ->
                if (r.value.code in 200..299) {
                    null
                } else {
                    com.jarvis.client.net.Handoff.answer(r.value.code, r.value.body)
                }
            is ApiResult.Failed -> com.jarvis.client.net.Handoff.Answer.Failed(describe(r.error))
        }
    }

    /**
     * End the hand-off. Never held, never a card; in the runtime's own scope
     * so leaving the screen cannot lose it.
     */
    fun handoffEnd(h: String) {
        if (handoffActive == h) handoffActive = null
        val body = com.jarvis.client.net.Handoff.endBody(h) ?: return
        scope.launch { api.handoffWrite(com.jarvis.client.net.Handoff.END_PATH, body) }
    }

    // ------------------------------------------------ Morning briefing ----
    // The owner's decisions of 2026-09-25 - see [com.jarvis.client.net.Briefing]
    // and ui/screens/BriefingPlate.kt. Put together on the PC without the AI
    // model; this phone shows it, asks for one now, and sets one up.

    private val _briefingTick = MutableStateFlow(0)

    /**
     * Goes up by one on every `schedule` event about a briefing and after
     * every change made from this phone, so Mind's "Morning briefing" reads
     * itself again.
     */
    val briefingTick: StateFlow<Int> = _briefingTick.asStateFlow()

    /** The briefing runs already announced, by id and when they went off. */
    private val briefingShown = LinkedHashSet<String>()

    /** `GET /api/briefing`. A read: never held. */
    suspend fun briefing(): ApiResult<JsonObject> = api.briefing()

    /**
     * "Brief me now": one put together on the PC now. It only reads - no
     * card, nothing changes - so, like every read, it is not held on a stale
     * link (the desktop's `brain_briefing_now` is not either).
     */
    suspend fun briefingNow(): ApiResult<JsonObject> = api.briefingNow()

    /**
     * "What did I miss?" - the briefing's builder on the PC, since the owner
     * last talked to Atlas on either app. A read, like "Brief me now", so
     * not held on a stale link (the desktop's `brain_briefing_now` with
     * `missed`).
     */
    suspend fun briefingMissed(): ApiResult<JsonObject> = api.briefingNow(missed = true)

    /**
     * Set up ONE briefing that repeats. It approves nothing: the PC raises
     * the scheduler's ONE approval card listing the next three times, and
     * nothing is set up before a yes. Held on a stale link (rule 4), like the
     * desktop's `set_briefing`. @return whether it was asked, and the
     * sentence to show.
     */
    suspend fun setBriefing(every: String, at: String, days: Collection<Int>): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val body = com.jarvis.client.net.Briefing.setupBody(every, at, days)
            ?: return false to (if (every == "week") "Pick at least one day and a time." else "Pick a time.")
        return when (val r = api.scheduleWrite(com.jarvis.client.net.Schedule.ADD_PATH, body)) {
            is ApiResult.Ok -> {
                _briefingTick.update { n -> n + 1 }
                _scheduleTick.update { n -> n + 1 }
                val (asked, said) = com.jarvis.client.net.Schedule.said(r.value)
                asked to (if (asked) com.jarvis.client.net.Briefing.ASKED else said)
            }
            is ApiResult.Failed -> false to ("Not set up. " + describe(r.error))
        }
    }

    /**
     * "Show who new emails are from" in the morning briefing - the desktop's
     * `set_briefing_senders`. ON is held on a stale link (rule 4) and raises
     * ONE approval card on the PC; OFF is never held - it only shows less.
     * @return the sentence to show.
     */
    suspend fun setBriefingSenders(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        val r = writeNoticingCards { api.setBriefingSenders(on) }
        _briefingTick.update { n -> n + 1 }
        return when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.Briefing.sendersSaid(on, r.value)
            is ApiResult.Failed ->
                if (r.error == ApiError.NotFound) {
                    com.jarvis.client.net.Briefing.SENDERS_MISSING
                } else {
                    "Not changed. " + describe(r.error)
                }
        }
    }

    /** Stop ONE briefing, at once, no card. Held on a stale link, like every change. */
    suspend fun stopBriefing(id: String): Pair<Boolean, String> =
        scheduleAct(id, "delete").also { _briefingTick.update { n -> n + 1 } }

    private fun onBriefingReady(id: String, eventId: String? = null) {
        // Written at once, like the other three posters in this file (a fired
        // timer, a match, a ring): if the process is killed before the two
        // seconds' coalescing gap closes, a restart must not replay this event
        // and alert the briefing a second time. This was the one poster without
        // it (the 2026-10-24 round-2 audit, L3).
        flushResumePoint()
        val context = appContext ?: return
        val arrived = System.currentTimeMillis()
        scope.launch {
            val job = when (val r = api.scheduleJob(id)) {
                is ApiResult.Ok -> com.jarvis.client.net.Schedule.parseOne(r.value)
                is ApiResult.Failed -> null
            }
            // Once per run: a replayed event after a reconnect must not ring
            // twice - and an unreadable job is told apart by its event.
            val key = com.jarvis.client.net.Schedule.shownKey(id, job?.firedAt, eventId, arrived)
            val fresh = synchronized(briefingShown) {
                if (briefingShown.size > 200) briefingShown.clear()
                briefingShown.add(key)
            }
            if (!fresh) return@launch
            // The fixed words only - on the lock screen AND inside it, whatever
            // the privacy settings: the briefing itself is read in the app.
            val words = com.jarvis.client.net.Briefing.LOCK_SCREEN
            val late = com.jarvis.client.net.Schedule.heardLate(job?.firedAt, arrived / 1000.0, job?.ageSeconds)
            com.jarvis.client.service.ScheduleNotifier.post(
                context, id, com.jarvis.client.net.Briefing.KIND,
                com.jarvis.client.net.Briefing.TITLE,
                if (late) com.jarvis.client.net.Schedule.missedWords(job?.wentOffAt.orEmpty(), words) else words,
                words, openBriefing = true,
                quiet = late,
            )
        }
    }

    /**
     * The overnight-tidy card's "Not now" (since 2026-09-25): tell the PC,
     * which keeps the offer quiet for a day, then a week, then a month
     * (jarvis_backoff.py). Not held on a stale link - it only makes Atlas
     * quieter - and nothing is shown if it fails: the card is dismissed here
     * either way and may simply come back tomorrow, as it did before.
     */
    suspend fun sleepNotNow() {
        if (_link.value != LinkState.CONNECTED) return
        api.setSleepTime(notNow = true)
    }

    // ------------------------------------------ "Always keep in mind" ----
    // The owner's decision of 2026-09-24 - see
    // [com.jarvis.client.net.MemoryProfile] and ui/screens/ProfilePlate.kt.

    private val _profileTick = MutableStateFlow(0)

    /**
     * Goes up by one whenever the list may have changed from this phone - a
     * pin, an unpin, a Forget or an erase - so Mind's "Always keep in mind"
     * reads itself again. There is no event for it (Forget and Erase send
     * none either): the desktop's change shows on the next read, Refresh.
     */
    val profileTick: StateFlow<Int> = _profileTick.asStateFlow()

    private val _pinnedIds = MutableStateFlow<Set<Long>?>(null)

    /**
     * The ids on the list at the last read, or null before one (or on a PC
     * without the list) - what "Saved automatically" reads to say Pin or
     * Unpin. Ids only: the words stay on the PC and in the section drawing
     * them.
     */
    val pinnedIds: StateFlow<Set<Long>?> = _pinnedIds.asStateFlow()

    /** `GET /api/memory/profile`. A read: never held. Notes the ids ([pinnedIds]). */
    suspend fun memoryProfile(): ApiResult<JsonObject> {
        val r = api.memoryProfile()
        _pinnedIds.value = when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryProfile.parse(r.value)?.ids
            is ApiResult.Failed -> if (com.jarvis.client.net.MemoryProfile.missing(r.error)) null else _pinnedIds.value
        }
        return r
    }

    /**
     * Pins (`pinned = true`) or unpins ONE fact on "Always keep in mind". No
     * card and no confirm - the owner's own tap on a fact they can see - but
     * held on a stale link (rule 4), exactly like [forgetAutoFact] and the
     * desktop's `brain_memory_pin`. @return whether the list changed as
     * asked, and the sentence to show.
     */
    suspend fun pinFact(id: Long, pinned: Boolean): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.pinFact(id, pinned)) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryProfile.said(r.value, pinned).also {
                _profileTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    // ------------------------------------------------------- "Between us" ----
    // The owner's decision of 2026-09-27 - see
    // [com.jarvis.client.net.MemoryShared] and ui/screens/SharedPlate.kt.

    private val _sharedTick = MutableStateFlow(0)

    /**
     * Goes up by one whenever the list may have changed from this phone - a
     * tag, an untag or a Forget - so Brain's "Between us" reads itself
     * again. There is no event for it (Forget sends none either): the
     * desktop's change shows on the next read, Refresh.
     */
    val sharedTick: StateFlow<Int> = _sharedTick.asStateFlow()

    private val _sharedIds = MutableStateFlow<Set<Long>?>(null)

    /**
     * The ids on the list at the last read, or null before one (or on a PC
     * without the list) - what "Saved automatically" reads to say "Between
     * us" or "Not between us". Ids only: the words stay on the PC and in
     * the section drawing them.
     */
    val sharedIds: StateFlow<Set<Long>?> = _sharedIds.asStateFlow()

    /** `GET /api/memory/shared`. A read: never held. Notes the ids ([sharedIds]). */
    suspend fun memoryShared(): ApiResult<JsonObject> {
        val r = api.memoryShared()
        _sharedIds.value = when (r) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryShared.parse(r.value)?.ids
            is ApiResult.Failed -> if (com.jarvis.client.net.MemoryShared.missing(r.error)) null else _sharedIds.value
        }
        return r
    }

    /**
     * Tags (`shared = true`) or untags ONE fact "Between us". No card and
     * no confirm - the owner's own tap on a fact they can see - but held
     * on a stale link (rule 4), exactly like [pinFact] and the desktop's
     * `brain_memory_share`. @return whether the list changed as asked, and
     * the sentence to show.
     */
    suspend fun setShared(id: Long, shared: Boolean): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.setShared(id, shared)) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryShared.said(r.value, shared).also {
                _sharedTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    // ---------------------------------------------------------- "About you" ----
    // The owner's choice of 2026-12-06 - see [com.jarvis.client.net.AboutCard]
    // and ui/screens/AboutYouPlate.kt.

    private val _aboutTick = MutableStateFlow(0)

    /**
     * Goes up by one whenever the card may have changed from this phone, so
     * Brain's "About you" reads itself again. There is no event for it: a
     * change made on the desktop shows on the next read, Refresh.
     */
    val aboutTick: StateFlow<Int> = _aboutTick.asStateFlow()

    /** `GET /api/about`. A read: never held. */
    suspend fun aboutCard(): ApiResult<JsonObject> = api.aboutCard()

    /**
     * ONE action on the card ([com.jarvis.client.net.AboutCard] `SWITCH`,
     * `PROPOSE`, `APPROVE`, ...). No approval card - the owner's own tap on a
     * card they can see; nothing on this route sends anything off the PC -
     * but held on a stale link (rule 4), like [setShared]. @return whether it
     * went through, and the sentence to show.
     */
    suspend fun aboutAct(
        action: String,
        enabled: Boolean? = null,
        text: String? = null,
        section: String? = null,
        stillRight: Boolean? = null,
    ): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val json = com.jarvis.client.net.AboutCard.body(action, enabled, text, section, stillRight)
            ?: return false to "Not changed. That needs more than it was given."
        return when (val r = api.aboutAct(json)) {
            is ApiResult.Ok -> {
                val done = com.jarvis.client.net.AboutCard.doneLine(
                    action,
                    madeDraft = com.jarvis.client.net.AboutCard.madeDraft(r.value),
                    enabled = enabled == true,
                    right = stillRight != false,
                )
                com.jarvis.client.net.AboutCard.said(r.value, done).also { (changed, _) ->
                    if (changed) _aboutTick.update { n -> n + 1 }
                    // "Not any more" retires the fact too, so it leaves
                    // "Always keep in mind" with it.
                    if (changed && action == com.jarvis.client.net.AboutCard.CHECK_ANSWER && stillRight == false) {
                        _profileTick.update { n -> n + 1 }
                    }
                }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /**
     * "Use memory only when it helps" (the owner's choice, 2026-12-06): ONE
     * tap on ONE fact under an answer - [com.jarvis.client.net.MemoryFeedback]
     * `WRONG`, `NOT_RELEVANT` or `QUIET`. No approval card (each only makes
     * Atlas say less); held on a stale link like Forget. The question a "not
     * relevant" tap sends is the last one asked in this chat. [on] false is
     * "Bring it up again" on a quiet fact (2026-12-13, [com.jarvis.client.net.KeptQuiet]).
     * @return whether it went through, and the sentence to show.
     */
    suspend fun memoryFeedback(id: Long, kind: String, on: Boolean = true): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val question = if (kind == com.jarvis.client.net.MemoryFeedback.NOT_RELEVANT) {
            chat.thread.value.lastOrNull()?.question
        } else {
            null
        }
        val json = com.jarvis.client.net.MemoryFeedback.body(id, kind, question, on)
            ?: return false to com.jarvis.client.net.MemoryFeedback.NO_QUESTION
        return when (val r = api.memoryFeedback(json)) {
            is ApiResult.Ok -> com.jarvis.client.net.MemoryFeedback.said(r.value, kind).let { said ->
                // Turned back off, the done line is the quiet list's own.
                if (!on && kind == com.jarvis.client.net.MemoryFeedback.QUIET &&
                    said == (true to com.jarvis.client.net.MemoryFeedback.doneLine(kind))
                ) {
                    true to com.jarvis.client.net.KeptQuiet.UNQUIET_DONE
                } else {
                    said
                }
            }.also { (done, _) ->
                // A fact marked wrong leaves "Always keep in mind" too.
                if (done && kind == com.jarvis.client.net.MemoryFeedback.WRONG) {
                    _profileTick.update { it + 1 }
                }
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /**
     * "Save this question as a test" (the owner's choice, 2026-12-08): the
     * yes on an answer already marked wrong. Held on a stale link like every
     * write. @return whether it was saved, and the sentence to show.
     */
    suspend fun saveTestDraft(turnId: String, question: String?, answer: String?): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        val json = com.jarvis.client.net.TestDraft.body(turnId, question, answer)
            ?: return false to com.jarvis.client.net.TestDraft.NO_QUESTION
        return when (val r = api.saveTestDraft(json)) {
            is ApiResult.Ok -> com.jarvis.client.net.TestDraft.said(r.value)
            is ApiResult.Failed -> false to ("Not saved. " + describe(r.error))
        }
    }

    // -------------------------------------------------------- projects ----
    // docs/JARVIS-API.md section 88 (the owner's decision of 2026-09-28) -
    // see [com.jarvis.client.net.Projects] and ui/screens/ProjectsPlate.kt.
    // The phone reads everything from the PC and keeps none of it.

    private val _projectsTick = MutableStateFlow(0)

    /** Goes up by one after a change from this phone, so Brain's Projects reads itself again. */
    val projectsTick: StateFlow<Int> = _projectsTick.asStateFlow()

    private val _projectsLast = MutableStateFlow<com.jarvis.client.net.Projects.Reply?>(null)

    /** The PC's whole answer to the last Projects change - e.g. a new project's id. */
    val projectsLast: StateFlow<com.jarvis.client.net.Projects.Reply?> = _projectsLast.asStateFlow()

    /** A Projects read (a GET of a [com.jarvis.client.net.Projects] path). Never held. */
    suspend fun projectsRead(path: String): ApiResult<com.jarvis.client.net.Projects.Reply> =
        api.projectsCall(path, null)

    /**
     * ONE change to a project, a benchmark or a number. Held on a stale link
     * (rule 4), like the desktop's `projects_write`, except Shareable OFF
     * ([com.jarvis.client.net.Projects.heldOnStale]). The PC decides what
     * asks first (Shareable ON, taking off Atlas's own private mark); when
     * it raised a card, the queue is read at once so the card shows here.
     * [quiet] keeps a private number out of the sentence TalkBack reads out.
     */
    suspend fun projectsWrite(
        action: String,
        path: String?,
        json: String,
        done: String,
        quiet: Boolean = false,
        on: Boolean? = null,
    ): com.jarvis.client.net.Projects.Outcome {
        if (com.jarvis.client.net.Projects.heldOnStale(action, on)) {
            actionBlocker()?.let { return com.jarvis.client.net.Projects.Outcome(false, false, it) }
        }
        val target = path ?: return com.jarvis.client.net.Projects.Outcome(false, false, "Not changed.")
        return when (val r = api.projectsCall(target, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Projects.said(r.value, done, quiet).also {
                if (it.waiting) refreshPending()
                if (it.changed) _projectsTick.update { n -> n + 1 }
                _projectsLast.value = r.value
            }
            is ApiResult.Failed -> com.jarvis.client.net.Projects.Outcome(false, false, "Not changed. " + describe(r.error))
        }
    }

    // ---------------------------------------- activity heatmap and balance ----
    // docs/JARVIS-API.md section 105 (the owner's tick of 2026-09-30) - see
    // [com.jarvis.client.net.Progress] and ui/screens/ProgressPlate.kt. Read
    // when Brain opens and after this phone's own save; nothing is kept, spoken
    // or put in a notification.

    /** The activity heatmap for [weeks] weeks (4..26). A read; never held. */
    suspend fun progressActivity(weeks: Int): ApiResult<com.jarvis.client.net.Progress.Reply> =
        api.progressActivity(weeks)

    /** The balance chart and what can be picked for it. A read; never held. */
    suspend fun progressBalance(): ApiResult<com.jarvis.client.net.Progress.Reply> =
        api.progressBalance()

    /**
     * Saves the balance chart's areas (3 to 8, or none to clear). No card, but
     * held on a stale link (rule 4) and refused while "Hide memory lists and
     * chat history" is on, since the picker's names are hidden then. The PC's
     * own refusal sentence comes back as sent.
     */
    suspend fun progressBalanceSave(json: String): com.jarvis.client.net.Progress.Outcome {
        if (privateListsHidden) {
            return com.jarvis.client.net.Progress.Outcome(false, com.jarvis.client.net.Progress.w("hidden"), null)
        }
        actionBlocker()?.let { return com.jarvis.client.net.Progress.Outcome(false, it, null) }
        return when (val r = api.progressBalanceSave(json)) {
            is ApiResult.Ok -> com.jarvis.client.net.Progress.saved(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.Progress.Outcome(
                false, "Not changed. " + describe(r.error), null,
            )
        }
    }

    // ---------------------------------------------------------------------
    // "Ask for a picture, and keep it" (the owner's decision of 2026-09-27;
    // docs/JARVIS-API.md section 129; [com.jarvis.client.net.Pictures] and
    // ui/screens/PicturesPlate.kt).
    //
    // NOTHING LEAVES THE OWNER'S OWN MACHINES. The prompt is typed on this
    // phone and drawn by a program on the PC; "Save to my phone" writes the
    // picture into THIS phone's own Pictures collection over Tailscale or
    // Meshnet, which is the owner's own device and not a way out of the PC.
    //
    // MAKING ONE NEEDS NO APPROVAL CARD: a picture is a new file in a folder
    // on the PC, from words the owner typed - the same shape as a timer or a
    // note. Drawing one is still held on a stale link (rule 4), because it
    // does write a file.
    //
    // THE SWITCH, THE DRAWING PROGRAM AND THE FOLDER ARE THE PC'S. There is no
    // call from here for any of them, and the backend refuses them from
    // anywhere but the PC.
    // ---------------------------------------------------------------------

    /**
     * The gallery: the folder, its size, the switch and every picture with its
     * own prompt, seed and when it was made. A read; never held, never spoken,
     * never put in a notification.
     */
    suspend fun pictures(): ApiResult<com.jarvis.client.net.Pictures.Reply> = api.pictures()

    /**
     * ONE picture's PNG bytes, for "Save to my phone". Refused while "Hide
     * memory lists and chat history" is on, and the id is checked before
     * anything is sent, so the phone can never ask the PC for another path.
     */
    suspend fun pictureBytes(id: String): ApiResult<ByteArray> {
        com.jarvis.client.net.Pictures.filePath(id)
            ?: return ApiResult.Failed(ApiError.Malformed(com.jarvis.client.net.Pictures.WORDS.getValue("unreadable")))
        if (privateListsHidden) {
            return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.Pictures.WORDS.getValue("hidden_short")),
            )
        }
        return api.pictureBytes(id)
    }

    // ------------------------------------------- send a file to the phone ----
    // The owner's ask of 2026-10-31 and Gemini's bounded ruling Q7
    // (docs/JARVIS-API.md section 172; the shapes are
    // [com.jarvis.client.net.SendFile]). ONE file, ONE approval card on the PC,
    // an opaque id that lasts ten minutes. Since 2026-11-14 it is fetched in
    // 1 MiB pieces up to 2 GiB, and a piece may be retried after a dropped
    // link; the id is consumed only when the LAST piece is served, so
    // `single_use` means one COMPLETED transfer. The phone only LISTS and
    // FETCHES: it never raises or answers that card, and no route here takes or
    // returns a filesystem path.
    //
    // Two local rules from that day's Q2/Q3: the safe two-step save needs room
    // for the cache copy AND the Downloads copy (2.1x the file), measured
    // before the first slice is fetched, and the cache copies are cleaned up
    // promptly once a save has landed or the plate has gone. Q1's receipt
    // (`POST /api/files/ack`) is fired after the whole-file hash and ignored if
    // it fails - the PC's own 60-second grace covers that.

    /**
     * The files the owner already approved for this phone. A READ: never held
     * on a stale link. Refused while the private lists are hidden - a file's
     * name is the owner's words, so the request is not even sent (the route has
     * no `hidden=1`; withholding on this side is what the contract allows).
     */
    suspend fun sendFiles(): ApiResult<com.jarvis.client.net.SendFile.ListReply> {
        if (privateListsHidden) {
            return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.HIDDEN_NAMES),
            )
        }
        return api.sendFiles()
    }

    /**
     * ONE approved file, fetched a slice at a time and checked before it is
     * kept.
     *
     * Before a single slice is asked for, the free space on the volume that
     * holds the app cache is measured: the safe two-step save keeps the whole
     * file in the cache and then copies it into Downloads, so it needs about
     * 2.1x the file's size ([com.jarvis.client.net.SendFile.bytesNeeded]). A
     * phone without the room is refused here, in the app's own plain words
     * ([com.jarvis.client.net.SendFile.spaceWords]) as a
     * [com.jarvis.client.net.SendFile.Fetched.Refused], so nothing is fetched
     * and nothing is left half-written.
     *
     * The pieces are written at their own offsets into an app-private `.part`
     * file under `cacheDir/received` ([com.jarvis.client.net.SendFile.receive]
     * retries the same offset when the link drops). When the last slice has
     * arrived the whole file's sha256 is read back from disk and compared with
     * the PC's own; only then is the part renamed to the file's name, and only
     * then is the PC's receipt fired (`POST /api/files/ack`, Q1). A receipt
     * that fails is ignored: the PC's 60-second grace expires the id anyway,
     * and the verified file is already kept - a lost receipt must never lose
     * the file. Anything short of a verified file - a refusal, a bad hash, a
     * cancellation, a failed write - deletes the part in `finally`, so
     * **nothing partial is ever offered**. The plate then either opens that
     * verified cache file or moves it into Downloads through MediaStore;
     * Downloads is only touched after this returns
     * [com.jarvis.client.net.SendFile.Fetched.Got].
     *
     * THE SAME HOLDS AS BEFORE, plus one: refused while the private lists are
     * hidden (a file's name is the owner's words), and now also held on a stale
     * link BEFORE the first slice is asked for - the fetch ends in a file the
     * owner keeps, so rule 4 treats it as an action ([actionBlocker]). The id
     * is checked against the PC's own shape first, so a path can never be asked
     * for.
     *
     * [sizeBytes] is the list's own `size_bytes`, used only for that space
     * pre-check; 0 means the list did not say, and the check is skipped rather
     * than guessed. [chunkBytes] is the PC's `chunk_bytes` from its list answer
     * (clamped to [com.jarvis.client.net.SendFile.CHUNK_BYTES]); [onProgress]
     * hears bytes written and the PC's whole size after every slice, for the
     * progress line.
     */
    suspend fun downloadFile(
        id: String,
        sizeBytes: Long = 0L,
        chunkBytes: Int = com.jarvis.client.net.SendFile.CHUNK_BYTES,
        onProgress: (com.jarvis.client.net.SendFile.Progress) -> Unit = {},
    ): ApiResult<com.jarvis.client.net.SendFile.Fetched> {
        if (privateListsHidden) {
            return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.HIDDEN_NAMES),
            )
        }
        // Only an id of the PC's own shape, and only a legal slice, may be put
        // on the wire. A filename or a path can never get past this.
        val step = chunkBytes.coerceIn(1, com.jarvis.client.net.SendFile.CHUNK_BYTES)
        com.jarvis.client.net.SendFile.downloadPath(id, 0L, step)
            ?: return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.UNREADABLE),
            )
        // Rule 4: this writes a file the owner keeps, so a stale link refuses
        // before anything is fetched, not after a 2 GiB transfer.
        actionBlocker()?.let { return ApiResult.Failed(ApiError.Malformed(it)) }
        val app = appContext
            ?: return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.SAVE_FAILED),
            )
        // Q2: the safe two-step save keeps the whole file in this cache and
        // then copies it into Downloads, so it needs about 2.1x the file's
        // size. Measured on the volume that holds the cache BEFORE a single
        // slice is asked for: a phone without the room fails cleanly here, in
        // the app's own plain words, instead of filling /data halfway through a
        // 2 GiB file and leaving a broken transfer behind.
        if (sizeBytes > 0L) {
            val free = withContext(Dispatchers.IO) { app.cacheDir.usableSpace }
            if (!com.jarvis.client.net.SendFile.hasRoomFor(sizeBytes, free)) {
                return ApiResult.Ok(
                    com.jarvis.client.net.SendFile.Fetched.Refused(
                        com.jarvis.client.net.SendFile.spaceWords(sizeBytes, free),
                    ),
                )
            }
        }
        val dir = File(app.cacheDir, com.jarvis.client.net.SendFile.RECEIVED_DIR)
        if (!dir.exists() && !dir.mkdirs()) {
            return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.SAVE_FAILED),
            )
        }
        val part = try {
            File.createTempFile("send-", ".part", dir)
        } catch (e: Exception) {
            return ApiResult.Failed(
                ApiError.Malformed(com.jarvis.client.net.SendFile.SAVE_FAILED),
            )
        }
        var kept = false
        try {
            val outcome = withContext(Dispatchers.IO) {
                RandomAccessFile(part, "rw").use { out ->
                    com.jarvis.client.net.SendFile.receive(
                        fetch = { offset, length -> api.downloadChunk(id, offset, length) },
                        write = { offset, bytes ->
                            // Seek, not append: a retried slice lands exactly
                            // where the failed one was going, never after it.
                            out.seek(offset)
                            out.write(bytes)
                        },
                        chunkBytes = step,
                        onProgress = onProgress,
                    )
                }
            }
            val answer: ApiResult<com.jarvis.client.net.SendFile.Fetched> = when (outcome) {
                is com.jarvis.client.net.SendFile.Outcome.Refused -> ApiResult.Ok(
                    com.jarvis.client.net.SendFile.Fetched.Refused(outcome.said),
                )

                is com.jarvis.client.net.SendFile.Outcome.Failed -> ApiResult.Failed(outcome.error)

                is com.jarvis.client.net.SendFile.Outcome.Done -> {
                    // The one check that proves the assembled file is the file
                    // the PC named: read it back and hash it, never trust the
                    // reported size alone.
                    val actual = withContext(Dispatchers.IO) {
                        if (part.length() != outcome.sizeBytes) {
                            null
                        } else {
                            com.jarvis.client.net.SendFile.sha256(part)
                        }
                    }
                    if (actual == null || !actual.equals(outcome.sha256, ignoreCase = true)) {
                        ApiResult.Ok(
                            com.jarvis.client.net.SendFile.Fetched.Refused(
                                com.jarvis.client.net.SendFile.NOT_WHAT_WAS_SENT,
                            ),
                        )
                    } else {
                        val dest = withContext(Dispatchers.IO) {
                            moveIntoReceived(part, dir, outcome.name)
                        }
                        if (dest == null) {
                            ApiResult.Failed(
                                ApiError.Malformed(com.jarvis.client.net.SendFile.SAVE_FAILED),
                            )
                        } else {
                            kept = true
                            // Q1: the receipt, now that the whole file has
                            // verified AND is in place under its own name. It
                            // is fired and ignored - a 404 from a PC older
                            // than the route, a 409, a 5xx or a dropped link
                            // changes nothing the owner sees, the PC's own
                            // 60-second grace expires the id anyway, and the
                            // verified file is already kept. runCatching, not
                            // a bare call, so an error here can never throw
                            // away a file that arrived whole.
                            runCatching { api.ackFile(id) }
                            ApiResult.Ok(
                                com.jarvis.client.net.SendFile.Fetched.Got(
                                    name = outcome.name,
                                    sizeBytes = outcome.sizeBytes,
                                    mime = outcome.mime,
                                    sha256 = actual,
                                    file = dest,
                                ),
                            )
                        }
                    }
                }
            }
            return answer
        } finally {
            if (!kept) part.delete()
        }
    }

    /**
     * Puts a verified `.part` file in place under the name the PC sent (already
     * made safe by [com.jarvis.client.net.SendFile.nameForDisk]). A rename in
     * the same folder is the normal path; a streaming copy is the fallback for
     * the rare file system that refuses it. Returns the file to open/save, or
     * null when neither worked.
     */
    private fun moveIntoReceived(part: File, dir: File, name: String): File? {
        val dest = File(dir, com.jarvis.client.net.SendFile.nameForDisk(name))
        if (dest.exists()) dest.delete()
        if (part.renameTo(dest)) return dest
        return try {
            part.inputStream().use { input ->
                dest.outputStream().use { output -> input.copyTo(output, 64 * 1024) }
            }
            part.delete()
            dest
        } catch (e: Exception) {
            dest.delete()
            null
        }
    }

    /**
     * The received copies already handed to another app's viewer, by absolute
     * path. A sweep must never delete one: Android's viewer re-opens the URI
     * every time the owner returns to it, and the URI is only valid while the
     * file exists. Kept for the life of this process - it is the file the owner
     * is actually watching, not an orphan.
     */
    private val viewerFiles = java.util.concurrent.ConcurrentHashMap.newKeySet<String>()

    /** Remembers the verified copy a viewer was just handed, so no sweep deletes it. */
    fun noteOpenedForViewer(file: File) {
        viewerFiles += file.absolutePath
    }

    /**
     * Deletes the received copies the viewer is not using - the plate calls
     * this when it leaves the screen (Q3: "clean up cache copies promptly"). A
     * file handed to a viewer is kept ([viewerFiles]); everything else in
     * `cacheDir/received`, including a `.part` left by a cancelled download, is
     * removed. Returns how many files went.
     */
    fun sweepReceivedCopies(): Int {
        val app = appContext ?: return 0
        val dir = File(app.cacheDir, com.jarvis.client.net.SendFile.RECEIVED_DIR)
        return com.jarvis.client.net.SendFile.sweepReceived(dir, viewerFiles)
    }

    /**
     * Draws ONE picture from the owner's own words and keeps it on the PC.
     *
     * NO CARD. Held on a stale link, and refused while the private lists are
     * hidden (the gallery's own words are not on screen then, so there is
     * nothing to ask "another" of). The PC's own sentence comes back as sent:
     * a plain "start it on this PC", "nothing is set up yet" or "the switch is
     * off" - never a code, never a blank.
     *
     * THE CARD HANDSHAKE (2026-10-25, the final contract). When the everyday
     * chat is holding the 12 GB card the first request answers **409
     * `needs: "free_card"`** and draws NOTHING. That comes back with
     * [com.jarvis.client.net.PicturesMake.needsConfirm], the PC's own sentence
     * and its minutes; the owner's tap then calls this again with
     * [confirm] true, which sends the SAME words plus `free_card: true` - the
     * one long request (the PC's measured 500.1 s on this machine), and the
     * only place anything is confirmed.
     *
     * [confirm] true is set ONLY by that tap. Both requests run on the API's
     * long client (the first one draws when the everyday chat is not holding
     * the card), and a timeout is NOT retried: the PC may still be drawing the
     * picture ([com.jarvis.client.net.Pictures.TIMED_OUT_MAKE]). A second
     * draw's answer (`409 needs: "drawing"`) is that sentence, as sent, and no
     * retry either. An older PC's `403 pc_only` is shown as
     * [com.jarvis.client.net.PicturesMake.oldPc], never as a bad token.
     */
    suspend fun makePicture(
        prompt: String,
        confirm: Boolean = false,
    ): com.jarvis.client.net.PicturesMake {
        val body = com.jarvis.client.net.Pictures.makeBody(prompt, freeCard = confirm)
            ?: return com.jarvis.client.net.PicturesMake(
                false, com.jarvis.client.net.Pictures.WORDS.getValue("no_words"), null,
            )
        if (privateListsHidden) {
            return com.jarvis.client.net.PicturesMake(
                false, com.jarvis.client.net.Pictures.WORDS.getValue("hidden_short"), null,
            )
        }
        actionBlocker()?.let { return com.jarvis.client.net.PicturesMake(false, it, null) }
        return when (val r = api.makePicture(body)) {
            is ApiResult.Ok -> when (val answer = r.value) {
                is com.jarvis.client.net.PicturesAnswer.NeedsConfirm ->
                    com.jarvis.client.net.PicturesMake(
                        false, answer.said, null,
                        needsConfirm = true, minutes = answer.minutes,
                    )
                // 409 needs: "drawing" - a draw is already running. The PC's own
                // sentence is the whole answer: nothing here retries, because
                // the first draw is still going.
                is com.jarvis.client.net.PicturesAnswer.StillDrawing ->
                    com.jarvis.client.net.PicturesMake(false, answer.said, null)
                // 403 pc_only - a PC still on the rule before 2026-10-24. Its
                // sentence, then the phone's line saying it needs the newer
                // Atlas; no retry and no status code.
                is com.jarvis.client.net.PicturesAnswer.OldPc ->
                    com.jarvis.client.net.PicturesMake(false, answer.said, null, oldPc = true)
                is com.jarvis.client.net.PicturesAnswer.Missing ->
                    com.jarvis.client.net.PicturesMake(
                        false, com.jarvis.client.net.Pictures.WORDS.getValue("missing"), null,
                    )
                is com.jarvis.client.net.PicturesAnswer.Refused ->
                    com.jarvis.client.net.PicturesMake(false, answer.said, null)
                is com.jarvis.client.net.PicturesAnswer.Made -> {
                    // The PC's own words ("Drawn in 41.2 seconds and saved as
                    // ..."), and the swap's own sentence after them when the chat
                    // stepped aside. Read as plain strings, never rebuilt here.
                    val words = com.jarvis.client.net.Pictures.madeWords(answer.body)
                    com.jarvis.client.net.PicturesMake(
                        true, words.ifBlank { "Drawn and kept on your PC." },
                        com.jarvis.client.net.Pictures.madeId(answer.body),
                    )
                }
            }
            is ApiResult.Failed -> {
                // A confirm that timed out is not a failure the owner can tap
                // away: the PC may still be drawing and putting the chat back.
                // Pictures.TIMED_OUT_MAKE offers no confirm, so the request can
                // never be sent twice.
                val failure = r.error
                val timedOut = confirm && failure is ApiError.Unreachable &&
                    com.jarvis.client.net.Pictures.gaveUpWaiting(failure.network)
                if (timedOut) {
                    com.jarvis.client.net.Pictures.TIMED_OUT_MAKE
                } else {
                    com.jarvis.client.net.PicturesMake(false, describe(failure), null)
                }
            }
        }
    }

    // ----------------------------------------------- forget a time frame ----
    // docs/JARVIS-API.md section 64 (the owner's decision of 2026-09-28) -
    // see [com.jarvis.client.net.ForgetRange] and ui/screens/ForgetRangePlate.kt.
    // The phone keeps nothing of the list: it reads it from the PC each time.

    private val _forgetRangeTick = MutableStateFlow(0)

    /** Goes up by one after "Forget these" or Undo from this phone, so the plate reads itself again. */
    val forgetRangeTick: StateFlow<Int> = _forgetRangeTick.asStateFlow()

    /** A read: the status, or the list for some days. Never held. Each read
     *  of the status also tells Home when a card of this phone's was
     *  approved ([forgetRangeSaw]). */
    suspend fun forgetRangeRead(path: String): ApiResult<com.jarvis.client.net.ForgetRange.Reply> =
        api.forgetRangeCall(path, null).also { r ->
            if (r is ApiResult.Ok) forgetRangeSaw(r.value)
        }

    /** The chats on the last card this phone raised, until it is decided. */
    @Volatile private var forgetRangeChats: List<String> = emptyList()

    /** When the PC last ended a "forget" before this card was raised: an ending
     *  no newer than this is not this card's answer. */
    @Volatile private var forgetRangeBase: Double = 0.0

    /**
     * "Forget a time frame" approved: the chats it deleted are gone, and if
     * Home was in one of them its words must stop going to the model (the
     * chat audit, 2026-09-28, phone B2). Read from the PC's own status -
     * `last.outcome` "done" - never guessed from the card leaving the queue.
     */
    private fun forgetRangeSaw(reply: com.jarvis.client.net.ForgetRange.Reply) {
        val pending = forgetRangeChats
        if (pending.isEmpty()) return
        // Null while the card still waits (or this was a list, not a
        // status); once it is decided, only "done" removed anything.
        val outcome = com.jarvis.client.net.ForgetRange.decided(reply, forgetRangeBase) ?: return
        forgetRangeChats = emptyList()
        if (outcome == "done") chatsGone(pending)
    }

    /**
     * "Forget these" (`action` "forget": the PC raises ONE approval card
     * listing every item, and changes nothing), the SECOND yes (`action`
     * "confirm": the held id and a literal `yes: true` - the PC forgets the
     * facts and deletes the chats, keeping the 10-minute Undo) or Undo
     * (`action` "undo": no card).
     *
     * Both steps that change something are held on a stale link (rule 4),
     * like the desktop's `forget_range_write` - they act on a list read over a
     * link that cannot be confirmed live. Undo is never held: it only puts
     * back what the owner had a few minutes ago, and holding it could let the
     * ten minutes run out. When a card was raised, the queue is read at once
     * so it shows here.
     */
    suspend fun forgetRangeWrite(action: String, json: String): com.jarvis.client.net.ForgetRange.Outcome {
        val fr = com.jarvis.client.net.ForgetRange
        if (fr.heldOnStale(action)) {
            actionBlocker()?.let { return com.jarvis.client.net.ForgetRange.Outcome(false, false, it) }
        }
        val path = when (action) {
            "undo" -> fr.UNDO_PATH
            "confirm" -> fr.CONFIRM_PATH
            else -> fr.PATH
        }
        // Read before the card is raised, so an older ending cannot be mistaken for its answer.
        val before = if (action == "forget") (api.forgetRangeCall(fr.PATH, null) as? ApiResult.Ok)?.let { fr.lastEndedAt(it.value) } ?: 0.0 else 0.0
        return when (val r = api.forgetRangeCall(path, json)) {
            is ApiResult.Ok -> fr.said(r.value, if (action == "undo") "Put back." else fr.w("waiting")).also {
                if (it.waiting) refreshPending()
                // The chats on the card, for Home once it is approved (the
                // chat audit, 2026-09-28): see [forgetRangeSaw].
                if (action == "forget" && it.waiting) {
                    forgetRangeChats = fr.chatsIn(json)
                    forgetRangeBase = before
                }
                _forgetRangeTick.update { n -> n + 1 }
                // Undo put facts back: "Always keep in mind" reads itself again.
                if (action == "undo" && it.done) _profileTick.update { n -> n + 1 }
            }
            is ApiResult.Failed -> com.jarvis.client.net.ForgetRange.Outcome(false, false, "Not done. " + describe(r.error))
        }
    }

    // -------------------------------------------------- inbox tidy ----
    // docs/JARVIS-API.md section 95 (the owner's decision of 2026-09-28) -
    // see [com.jarvis.client.net.InboxTidy] and the Undo strip on Home
    // (ui/screens/HomeScreen.kt, InboxTidyPlate). The tidy itself is asked
    // for in chat and decided on an ordinary approval card; this only shows
    // the ten minutes of Undo the PC keeps, and sends the tap.

    private val _inboxTidy = MutableStateFlow<InboxTidy.Held?>(null)

    /** The PC's last word on the newest tidy still open to Undo, and when it was read. */
    val inboxTidy: StateFlow<InboxTidy.Held?> = _inboxTidy.asStateFlow()

    private val _inboxTidyClock = MutableStateFlow(0L)

    /** Goes up on every poll, so the strip's minutes run down and an Undo that has run out goes. */
    val inboxTidyClock: StateFlow<Long> = _inboxTidyClock.asStateFlow()

    private val _inboxTidyBusy = MutableStateFlow(false)

    /** True while an Undo is on its way, so a second tap cannot send it twice. */
    val inboxTidyBusy: StateFlow<Boolean> = _inboxTidyBusy.asStateFlow()

    /** [inboxTidyUndo], on the runtime's own scope (the screen may go away mid-flight). */
    fun inboxTidyUndoDetached() {
        scope.launch { inboxTidyUndo() }
    }

    /** Re-reads the status. A failed read changes nothing: the last answer keeps aging. */
    suspend fun refreshInboxTidy() {
        when (val r = api.inboxTidyCall(false)) {
            // A 503 from the status route is the PC hitting a passing error, not
            // "no such feature": like a failed read it changes nothing, so an
            // open Undo strip is not wiped for up to 20 seconds (bug audit
            // 2026-09-29; the desktop already keeps it).
            is ApiResult.Ok -> if (r.value.code != 503) {
                _inboxTidy.value = if (InboxTidy.missing(r.value)) {
                    null
                } else {
                    InboxTidy.Held(InboxTidy.parseStatus(r.value.body), SystemClock.elapsedRealtime())
                }
            }
            is ApiResult.Failed -> Unit
        }
        _inboxTidyClock.value = SystemClock.elapsedRealtime()
    }

    /**
     * Undo the newest tidy - one tap, no card. Held on a stale link (rule 4:
     * it acts on the owner's mailbox). The PC's own sentence says what came
     * back; it is shown as the notice, and the strip re-reads itself.
     */
    suspend fun inboxTidyUndo(): InboxTidy.Outcome {
        if (actionBlocker() != null) return InboxTidy.Outcome(false, InboxTidy.w("stale"))
        // While the lists are hidden the strip says only that the inbox was
        // tidied; Undo waits for the unlock (the strip disables the button
        // too - this is the check that does not depend on the screen).
        if (privateListsHidden) return InboxTidy.Outcome(false, InboxTidy.w("locked"))
        if (!_inboxTidyBusy.compareAndSet(false, true)) {
            return InboxTidy.Outcome(false, "Already on its way.")
        }
        try {
            val out = when (val r = api.inboxTidyCall(true)) {
                is ApiResult.Ok -> InboxTidy.undoOutcome(r.value)
                is ApiResult.Failed -> InboxTidy.Outcome(false, "Not undone. " + describe(r.error))
            }
            _notice.value = out.message
            refreshInboxTidy()
            return out
        } finally {
            _inboxTidyBusy.value = false
        }
    }

    /** A few quick reads right after a tidy card was approved on this phone, so the strip shows at once. */
    private fun watchInboxTidyQuickly() {
        scope.launch {
            repeat(6) {
                delay(3_000L)
                runCatching { refreshInboxTidy() }
            }
        }
    }

    // ------------------------------------------------ undo a change ----
    // docs/JARVIS-API.md section 132: an answer names the changes it made
    // (route key `undo`, the `: jarvis-undo` stream line, or a filed note's
    // `receipt`), and the answer shows Undo for each one still undoable. See
    // [com.jarvis.client.net.UndoChange] and ui/screens/UndoChangePlate.kt.

    /**
     * Reads the named receipts. A read; never held on a stale link, but
     * while "Hide memory lists and chat history" is on it asks nothing and
     * says the rows are hidden (the PC withholds them then anyway).
     */
    suspend fun undoChangeRead(ids: List<String>): com.jarvis.client.net.UndoChange.Read {
        if (privateListsHidden) return com.jarvis.client.net.UndoChange.Read(available = true, hidden = true)
        val path = com.jarvis.client.net.UndoChange.readPath(ids)
            ?: return com.jarvis.client.net.UndoChange.Read(available = false)
        return when (val r = api.receiptsCall(path, post = false)) {
            is ApiResult.Ok -> com.jarvis.client.net.UndoChange.parseRead(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.UndoChange.Read(available = false)
        }
    }

    /**
     * Asks the PC to undo one change - `POST /api/receipts/<id>/undo`. The PC
     * raises its own approval card (`undo_action`) and nothing changes until
     * the owner says yes there; this never answers that card. Held while the
     * link is stale (rule 4) and while the lists are hidden.
     */
    suspend fun undoChangeUndo(id: String): com.jarvis.client.net.UndoChange.Press {
        val uc = com.jarvis.client.net.UndoChange
        if (actionBlocker() != null) return com.jarvis.client.net.UndoChange.Press(false, uc.w("stale"), true)
        if (privateListsHidden) return com.jarvis.client.net.UndoChange.Press(false, uc.w("locked"), true)
        val path = uc.undoPath(id) ?: return com.jarvis.client.net.UndoChange.Press(false, uc.w("gone"), false)
        return when (val r = api.receiptsCall(path, post = true)) {
            is ApiResult.Ok -> uc.pressFor(r.value)
            is ApiResult.Failed -> com.jarvis.client.net.UndoChange.Press(false, "Not asked. " + describe(r.error), true)
        }
    }

    // ---------------------------------------------------- chat history ----
    // docs/JARVIS-API.md section 18 (2026-09-24) - see
    // [com.jarvis.client.net.ChatLog] and ui/screens/HistoryScreen.kt. The
    // phone reads all of it from the PC and keeps none of it.

    /**
     * `GET /api/history`, one page, newest first. A read: never held. [kind]:
     * one kind of conversation ("Live only" and the other filters), or all.
     * [archived]: the archived chats only - the Archived view (the owner's
     * request of 2026-10-29); the live list never includes them.
     */
    suspend fun history(
        before: Long? = null,
        kind: String? = null,
        tag: String? = null,
        archived: Boolean = false,
    ): ApiResult<JsonObject> = api.history(before, kind, tag, archived)

    // ------------------------------------------------ chat tags ----
    // docs/CHAT-TAGS-DESIGN.md section 10. The tag list and each chat's tag
    // live on the PC; the phone keeps none of it. No approval card.

    /**
     * `GET /api/history/tags`: a read, never held on a stale link. Nothing is
     * asked while the private lists are hidden (tag names are the owner's
     * words, hidden along with titles) - null then, and the screen shows no
     * names. A PC without tags comes back as a NotFound failure.
     */
    suspend fun historyTags(): ApiResult<JsonObject>? {
        if (privateListsHidden) return null
        return api.historyTags()
    }

    /**
     * One change to the tag list (add, rename, style, move, delete): [json] is
     * a body from [com.jarvis.client.net.ChatTags]. Held on a stale link
     * (rule 4), and refused while the lists are hidden.
     */
    suspend fun tagsWrite(json: String): com.jarvis.client.net.ChatTags.Write {
        actionBlocker()?.let { return com.jarvis.client.net.ChatTags.Write(false, it) }
        if (privateListsHidden) return com.jarvis.client.net.ChatTags.Write(false, com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        return tagsPost(com.jarvis.client.net.ChatTags.TAGS_PATH, json)
    }

    /**
     * File ONE chat under a tag, or unfile it with null tag (`POST
     * /api/history/tag`). Held on a stale link; refused while the lists are
     * hidden. Nothing about the chat's words is sent - only its id.
     */
    suspend fun fileChat(chatId: String, tagId: Int?): com.jarvis.client.net.ChatTags.Write {
        actionBlocker()?.let { return com.jarvis.client.net.ChatTags.Write(false, it) }
        if (privateListsHidden) return com.jarvis.client.net.ChatTags.Write(false, com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) {
            return com.jarvis.client.net.ChatTags.Write(false, com.jarvis.client.net.ChatTags.errorSentence("not_found"))
        }
        return tagsPost(com.jarvis.client.net.ChatTags.TAG_PATH, com.jarvis.client.net.ChatTags.fileBody(chatId, tagId))
    }

    private suspend fun tagsPost(path: String, json: String): com.jarvis.client.net.ChatTags.Write =
        when (val r = api.tagsPost(path, json)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatTags.write(r.value.first, r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.ChatTags.Write(
                false,
                if (r.error == ApiError.NotFound) com.jarvis.client.net.ChatTags.OLD_PC else "Not changed. " + describe(r.error),
            )
        }

    /**
     * Pin ONE chat to the top of History, or take its pin off (`POST
     * /api/history/pin`, the shared contract of 2026-10-27). Metadata only:
     * no approval card, and only the chat's id and the wanted state are sent -
     * none of its words. Held on a stale link like every other write (rule 4);
     * refused while the lists are hidden, because a pin is a word about the
     * chat's place. The caller moves the row ONLY when [ChatLog.Pin.ok] is
     * true - a refusal says so and leaves it where it was.
     */
    suspend fun pinChat(chatId: String, pinned: Boolean): com.jarvis.client.net.ChatLog.Pin {
        actionBlocker()?.let { return com.jarvis.client.net.ChatLog.Pin(false, said = it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatLog.Pin(false, said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) {
            return com.jarvis.client.net.ChatLog.Pin(false, said = com.jarvis.client.net.ChatLog.PIN_GONE)
        }
        return when (val r = api.historyPin(com.jarvis.client.net.ChatLog.pinBody(chatId, pinned))) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.pinAnswer(r.value.first, r.value.second).let { answer ->
                // The PC may not echo `pinned`; the request that worked stands.
                if (answer.ok) answer.copy(pinned = answer.pinned ?: pinned) else answer
            }
            is ApiResult.Failed -> com.jarvis.client.net.ChatLog.Pin(
                false,
                said = if (r.error == ApiError.NotFound) {
                    // A 404 with no `ok` body is the route missing on an older
                    // PC (the same reading the tags routes get); the contract's
                    // unknown-id 404 arrives as an Ok(404, body) above.
                    com.jarvis.client.net.ChatLog.PIN_OLD_PC
                } else {
                    "The pin was not changed. " + describe(r.error)
                },
            )
        }
    }

    /**
     * "Fork from here" (`POST /api/history/fork`, docs/JARVIS-API.md section
     * 110): a new chat holding turns 0..[upto] of [chatId]. Writes a new chat,
     * so it is held on a stale link (rule 4) and refused while the private
     * lists are hidden. No card. Only the chat's id and the turn's number are
     * sent - none of its words. On success the caller opens the new chat and
     * reads the list again.
     */
    suspend fun forkChat(chatId: String, upto: Int): com.jarvis.client.net.ChatFork.Result {
        actionBlocker()?.let { return com.jarvis.client.net.ChatFork.Result(false, it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatFork.Result(false, com.jarvis.client.net.ChatFork.HIDDEN)
        }
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId) || upto < 0) {
            return com.jarvis.client.net.ChatFork.Result(false, com.jarvis.client.net.ChatFork.errorSentence("bad_request"))
        }
        return when (val r = api.forkPost(com.jarvis.client.net.ChatFork.body(chatId, upto))) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatFork.result(r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.ChatFork.Result(
                false,
                if (r.error == ApiError.NotFound) {
                    com.jarvis.client.net.ChatFork.ERROR_FALLBACK
                } else {
                    "The chat was not forked. " + describe(r.error)
                },
            )
        }
    }

    /**
     * "New section here" (`POST /api/history/mark`, docs/JARVIS-API.md section
     * 106): put a divider above the turn numbered [idx] of [chatId], or take
     * it off. Held on a stale link (rule 4) and refused while the private
     * lists are hidden. No card. Only the chat's id, the turn's number and
     * on/off are sent - none of its words - and nothing here reaches a model.
     */
    suspend fun markSection(chatId: String, idx: Int, on: Boolean): com.jarvis.client.net.ChatMark.Result {
        val words = com.jarvis.client.net.ChatMark
        actionBlocker()?.let { return com.jarvis.client.net.ChatMark.Result(false, it) }
        if (privateListsHidden) return com.jarvis.client.net.ChatMark.Result(false, words.HIDDEN)
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId) || idx < 0) {
            return com.jarvis.client.net.ChatMark.Result(false, words.errorSentence("bad_request"))
        }
        return when (val r = api.markPost(words.body(chatId, idx, on))) {
            is ApiResult.Ok -> words.result(r.value.second, on)
            is ApiResult.Failed -> com.jarvis.client.net.ChatMark.Result(
                false,
                if (r.error == ApiError.NotFound) words.ERROR_FALLBACK else "The section break was not saved. " + describe(r.error),
            )
        }
    }

    /**
     * Pinned messages (docs/JARVIS-API.md section 18.8): the PC's one list of
     * pins from every chat. A read, never held on a stale link. A PC without
     * the route (404, or 501 from an older brain door) reads as
     * [com.jarvis.client.net.MessagePins.NOT_AVAILABLE]; null is "could not
     * read it this time".
     */
    suspend fun messagePins(): com.jarvis.client.net.MessagePins.Listing? =
        when (val r = api.messagePins()) {
            is ApiResult.Ok -> com.jarvis.client.net.MessagePins.listing(r.value)
            is ApiResult.Failed -> when (val e = r.error) {
                ApiError.NotFound -> com.jarvis.client.net.MessagePins.NOT_AVAILABLE
                is ApiError.Server -> if (e.code == 501) com.jarvis.client.net.MessagePins.NOT_AVAILABLE else null
                else -> null
            }
        }

    /**
     * Pin or unpin ONE message on the PC (section 18.8): by its turn number
     * [idx] when History knows it, else by its words [text] (always an Atlas
     * answer - the one Home's menu is on). No card: the owner's own bookmark
     * on a chat already kept. Held on a stale link like every History write.
     * A PC without the route comes back with code "old_pc", so the caller can
     * keep the pin on this phone instead.
     */
    suspend fun pinMessage(
        chatId: String,
        pinned: Boolean,
        idx: Int? = null,
        text: String? = null,
    ): com.jarvis.client.net.MessagePins.Result {
        val words = com.jarvis.client.net.MessagePins
        actionBlocker()?.let { return com.jarvis.client.net.MessagePins.Result(false, it) }
        if (privateListsHidden) return com.jarvis.client.net.MessagePins.Result(false, words.HIDDEN)
        val bad = com.jarvis.client.net.MessagePins.Result(false, words.errorSentence("bad_request", null), code = "bad_request")
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) return bad
        val body = when {
            idx != null -> if (idx < 0) return bad else words.byNumber(chatId, idx, pinned)
            text != null && words.words(text).isNotEmpty() -> words.byWords(chatId, text, pinned)
            else -> return bad
        }
        return when (val r = api.messagePinPost(body)) {
            is ApiResult.Ok ->
                if (r.value.first == 501) {
                    com.jarvis.client.net.MessagePins.Result(false, words.OLD_PC, code = "old_pc")
                } else {
                    words.result(r.value.second, pinned)
                }
            is ApiResult.Failed ->
                if (r.error == ApiError.NotFound) {
                    com.jarvis.client.net.MessagePins.Result(false, words.OLD_PC, code = "old_pc")
                } else {
                    com.jarvis.client.net.MessagePins.Result(false, "That message was not pinned. " + describe(r.error))
                }
        }
    }

    /**
     * `GET /api/history/tags/suggest` (section 104): the "Suggest tags
     * overnight" switch. A read, never held on a stale link, and it shows
     * under hidden lists (it holds no chat words). Null for a PC without it
     * (an older PC answers 404) or an answer that is not one.
     */
    suspend fun tagSuggestState(): com.jarvis.client.net.TagSuggest.State? =
        when (val r = api.tagSuggestState()) {
            is ApiResult.Ok -> com.jarvis.client.net.TagSuggest.state(r.value)
            is ApiResult.Failed -> null
        }

    /**
     * Turn "Suggest tags overnight" on or off (`POST /api/history/tags/suggest`
     * with exactly `{"enabled": bool}`). ON raises ONE approval card on the PC
     * and comes back `pending`: the caller keeps the switch OFF until a later
     * [tagSuggestState] says enabled. OFF is instant. Every write is held on
     * a stale link (rule 4), so both wait for a fresh one.
     */
    suspend fun setTagSuggest(on: Boolean): com.jarvis.client.net.TagSuggest.Write {
        val words = com.jarvis.client.net.TagSuggest
        actionBlocker()?.let { return com.jarvis.client.net.TagSuggest.Write(false, it) }
        return when (val r = api.tagSuggestPost(words.body(on))) {
            is ApiResult.Ok -> words.write(r.value.first, r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.TagSuggest.Write(
                false,
                if (r.error == ApiError.NotFound) words.OLD_PC else "Not changed. " + describe(r.error),
            )
        }
    }

    /**
     * "Pick up where we left off" (a personal touch, 2026-12-12): the last
     * chat to offer on an empty Home, or null. Two reads and nothing else -
     * the touch's switch from `GET /api/manner`, then the newest few rows of
     * `GET /api/history` - and null whenever either fails, the switch is off,
     * or the private lists are hidden (a title is the owner's own words).
     * [skipped] is a chat the owner said "Not now" to.
     */
    suspend fun pickUpOffer(skipped: String?): com.jarvis.client.net.PickUp.Offer? {
        if (privateListsHidden) return null
        val manner = (api.manner() as? ApiResult.Ok)?.value ?: return null
        if (!com.jarvis.client.net.PickUp.on(com.jarvis.client.net.Manner.parse(manner))) return null
        val list = (api.history() as? ApiResult.Ok)?.value ?: return null
        val rows = com.jarvis.client.net.ChatLog.page(list).conversations
        return com.jarvis.client.net.PickUp.pick(
            rows.take(com.jarvis.client.net.PickUp.LIMIT),
            current = homeKeptChatId(),
            skipped = skipped,
            nowSeconds = System.currentTimeMillis() / 1000,
        )
    }

    /** The chat Home is in, when it was kept on the PC (so History can say "this is the one you are in"). */
    fun homeKeptChatId(): String? = if (chat.hasKeptChat()) chat.conversationIdNow() else null

    /** Home's quiet line about the chat itself ([com.jarvis.client.net.ChatSession.chatNote]). */
    val chatNote: StateFlow<String?> get() = chat.chatNote

    /**
     * "Continue this chat" from History (the owner's decision, 2026-09-28):
     * Home carries the conversation on - the same conversation id, the
     * newest kept messages that fit today's re-send limit, its "read outside
     * text" mark carried over by the PC. Null when it was carried on (Home
     * says so), or why not in words. A support record, a chat with another
     * AI or a comparison is never carried on; a temporary chat is never in
     * History to begin with, and turning to a kept chat turns Temporary off.
     */
    /** One branch, merge-back or undo request (JARVIS-API section 18.12),
     *  held like every other History write. */
    suspend fun branchCall(path: String, json: String): com.jarvis.client.net.ChatBranch.Result {
        val words = com.jarvis.client.net.ChatBranch
        actionBlocker()?.let { return words.result(null).copy(said = it) }
        if (privateListsHidden) {
            return words.result(null).copy(said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        return when (val r = api.branchWrite(path, json)) {
            is ApiResult.Ok -> words.result(r.value.second)
            is ApiResult.Failed -> words.result(null).copy(
                said = if (r.error == ApiError.NotFound) words.OLD_PC else describe(r.error),
            )
        }
    }

    /**
     * Home takes over an incognito or cloud branch. Null when it did, else why
     * not. A cloud branch starts an empty chat under the PC's id; the caller
     * puts the words in the box, unsent.
     */
    fun openBranch(mode: String, got: com.jarvis.client.net.ChatBranch.Result): String? {
        val history = com.jarvis.client.net.ChatHistory
        val words = com.jarvis.client.net.ChatBranch
        if (chat.streaming.value) return history.CONTINUE_BUSY
        if (liveOnHere()) return history.CONTINUE_LIVE
        if (mode == words.CLOUD) {
            val id = got.id ?: return words.FAILED
            chat.setTemporary(false)
            return if (chat.continueFrom(id, emptyList(), words.CLOUD_NOTE)) null else words.FAILED
        }
        // Incognito first: an older PC refuses, and nothing is carried into an ordinary chat.
        chat.setTemporary(false)
        chat.setTemporary(true)?.let { said -> if (!chat.temporary.value) return said }
        val window = history.continueWindow(
            got.messages.mapIndexed { i, m ->
                com.jarvis.client.net.ChatLog.Turn(
                    role = m.role, text = m.text, at = null, provenance = m.provenance,
                    readOutside = false, idx = i,
                )
            },
        ).window
        chat.seed(window, words.CAME_WITH_YOU)
        return null
    }

    suspend fun continueChat(id: String): String? {
        val words = com.jarvis.client.net.ChatHistory
        if (chat.streaming.value) return words.CONTINUE_BUSY
        // A Live session files its words in its own chat: another one cannot be
        // carried on under it.
        if (liveOnHere()) return words.CONTINUE_LIVE
        if (!words.validConversationId(id)) return words.CONTINUE_INVALID
        val t = when (val r = api.historyConversation(id)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.transcript(r.value)
                ?: return "Your PC sent something this app could not read."
            is ApiResult.Failed -> return com.jarvis.client.net.ChatLog.failure(r.error) ?: noticeFor(r.error)
        }
        if (!t.continuable) return t.continueWhy ?: com.jarvis.client.net.ChatLog.CONTINUE_WHY.getValue("support")
        val got = words.continueWindow(t.turns)
        val window = got.window
        val lines = mutableListOf(words.continuedLine(t.title))
        if (window.isEmpty()) lines += words.CONTINUED_NOTHING
        if (got.skipped > 0 && window.isNotEmpty()) lines += words.continuedSkipped(got.skipped)
        if (got.trimmed) lines += words.continuedTrimmed(got.trimmedCount)
        if (t.tainted) lines += words.CONTINUED_TAINTED
        if (chat.temporary.value) {
            chat.setTemporary(false)
            lines += words.CONTINUED_TEMPORARY_OFF
        }
        // History off (or unable to keep anything): the chat carries on, but
        // what is said now is not kept (the owner, 2026-09-29).
        words.continuedHistoryLine(t.keeping)?.let { lines += it }
        return if (chat.continueFrom(id, window, lines.joinToString(" "), readOutside = t.tainted)) null else words.CHAT_GONE
    }

    /**
     * Chats deleted from this phone (Delete in History, "Erase the words"
     * with its chat, "Forget a time frame" approved): if Home is in one of
     * them, a new conversation starts and Home says so (the chat audit,
     * 2026-09-28, phone B2).
     */
    fun chatsGone(ids: Collection<String>) {
        if (ids.isNotEmpty()) chat.chatsGone(ids)
    }

    /**
     * After something deleted chats the phone could not name (a shorter
     * "keep for" limit, an erase whose chat the phone did not know): if the
     * chat Home is in was kept and the PC no longer has it, Home starts a new
     * conversation and says so. A read; anything but a clear "not found" leaves Home alone.
     */
    private suspend fun homeChatGoneIfMissing() {
        if (!chat.hasKeptChat()) return
        val cid = chat.conversationIdNow()
        val again = api.historyConversation(cid)
        if (again is ApiResult.Failed && again.error == ApiError.NotFound) chatsGone(listOf(cid))
    }

    /**
     * Which chat a fact came from (`GET /api/memory/fact-chat`), for "Also
     * delete the chat it came from": [Pair.first] false from a PC that
     * cannot say (the checkbox then asks as before, without naming one);
     * [Pair.second] the chat, or null when none is on record.
     */
    suspend fun factChat(id: Long): Pair<Boolean, com.jarvis.client.net.ChatLog.FactChat?> {
        val path = com.jarvis.client.net.ChatLog.factChatPath(id) ?: return false to null
        return when (val r = api.factChat(path)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.factChat(r.value)
            is ApiResult.Failed -> false to null
        }
    }

    /** `GET /api/history/conversation` - one conversation, read-only. */
    suspend fun historyConversation(id: String): ApiResult<JsonObject> = api.historyConversation(id)

    /**
     * "Search what was said" (docs/JARVIS-API.md section 71): a read, never
     * held. The words go to the PC for this one search and are not kept -
     * not here, not there. Null when there is nothing worth sending (fewer
     * than two letters, or too long): the screen then filters titles.
     */
    suspend fun historySearch(query: String, kind: String? = null): ApiResult<JsonObject>? {
        val path = com.jarvis.client.net.ChatLog.searchPath(query, kind = kind) ?: return null
        return api.historySearch(path)
    }

    /**
     * The chat history switch - the same shape as [setLearning]. ON is held
     * on a stale link (rule 4) and raises an approval card on the PC; OFF is
     * never held - it only stops something. @return the sentence to show.
     */
    suspend fun setHistory(on: Boolean): String {
        if (on) actionBlocker()?.let { return it }
        return when (val r = writeNoticingCards { api.setHistory(on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.enableSaid(on, r.value)
            is ApiResult.Failed -> "Not changed. " +
                (com.jarvis.client.net.ChatLog.failure(r.error) ?: describe(r.error))
        }
    }

    /**
     * "Delete conversations older than". Held on a stale link (rule 4), the
     * same as the desktop: a shorter limit deletes at once, cannot be
     * undone, and was chosen from a list this phone may not have seen the
     * latest of. @return the sentence to show.
     */
    suspend fun setHistoryKeepDays(days: Int): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.ChatLog.keepDaysBody(days)
            ?: return "Not changed. Pick Never, 30 days, 90 days or 1 year."
        return when (val r = api.setHistoryKeepDays(body)) {
            is ApiResult.Ok -> {
                // A shorter limit deletes at once: if Home's chat was one of them,
                // its words must stop going to the model (the second chat audit).
                val deleted = (r.value["deleted"] as? JsonPrimitive)?.content?.toLongOrNull() ?: 0L
                if (deleted > 0) homeChatGoneIfMissing()
                com.jarvis.client.net.ChatLog.keepSaid(days, r.value)
            }
            is ApiResult.Failed -> "Not changed. " +
                (com.jarvis.client.net.ChatLog.failure(r.error) ?: describe(r.error))
        }
    }

    /**
     * The undo window for deleting a chat (2026-12-13). Held on a stale link
     * (rule 4), like the retention choice: a shorter window, or Off, deletes
     * for good the chats already waiting. @return the sentence to show.
     */
    suspend fun setHistoryUndoMinutes(minutes: Int): String {
        actionBlocker()?.let { return it }
        val body = com.jarvis.client.net.ChatLog.undoMinutesBody(minutes)
            ?: return "Not changed. Pick 10 minutes, 1 hour or Off."
        return when (val r = api.setHistoryUndoMinutes(body)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.undoSaid(minutes, r.value)
            is ApiResult.Failed -> "Not changed. " +
                (com.jarvis.client.net.ChatLog.failure(r.error) ?: describe(r.error))
        }
    }

    /**
     * Recently deleted (`GET /api/conversations/deleted`, 2026-12-13): a read,
     * never held. Null while the lists are hidden (a title is the owner's
     * words) or when the PC could not answer; [said] then carries why.
     */
    data class DeletedRead(val rows: List<com.jarvis.client.net.ChatLog.Deleted>?, val said: String?)

    suspend fun deletedHistory(): DeletedRead {
        if (privateListsHidden) return DeletedRead(null, com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        return when (val r = api.historyDeleted()) {
            is ApiResult.Ok -> DeletedRead(com.jarvis.client.net.ChatLog.deletedList(r.value), null)
            is ApiResult.Failed -> DeletedRead(
                null,
                if (r.error == ApiError.NotFound) com.jarvis.client.net.ChatLog.RESTORE_OLD_PC
                else (com.jarvis.client.net.ChatLog.failure(r.error) ?: describe(r.error)),
            )
        }
    }

    /**
     * Bring ONE deleted chat back (`POST /api/conversations/restore`,
     * 2026-12-13). Only its id is sent. Held on a stale link like every other
     * write (rule 4), and refused while the lists are hidden. The caller puts
     * the row back ONLY when [com.jarvis.client.net.ChatLog.Restore.ok] is true.
     */
    suspend fun restoreHistory(chatId: String): com.jarvis.client.net.ChatLog.Restore {
        val words = com.jarvis.client.net.ChatLog
        actionBlocker()?.let { return com.jarvis.client.net.ChatLog.Restore(false, said = it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatLog.Restore(false, said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) {
            return com.jarvis.client.net.ChatLog.Restore(false, said = words.ARCHIVE_GONE)
        }
        return when (val r = api.historyRestore(words.restoreBody(chatId))) {
            is ApiResult.Ok -> words.restoreAnswer(r.value.first, r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.ChatLog.Restore(
                false,
                said = if (r.error == ApiError.NotFound) words.RESTORE_OLD_PC
                else "The chat was not brought back. " + describe(r.error),
            )
        }
    }

    /**
     * "Facts this chat taught" (docs/JARVIS-API.md section 79): a read, never
     * held - it changes nothing. History, and so this, is not shown while
     * "Hide memory lists and chat history" hides the lists. An older PC
     * (404/501), no link, or anything odd is `available = false`: Delete then
     * asks exactly as it always did. Forgetting a ticked fact is
     * [forgetAutoFact], one fact per call.
     */
    suspend fun chatFacts(conversationId: String): com.jarvis.client.net.ChatLog.Taught {
        val none = com.jarvis.client.net.ChatLog.Taught(available = false, facts = emptyList())
        val path = com.jarvis.client.net.ChatLog.factsPath(conversationId) ?: return none
        return when (val r = api.conversationFacts(path)) {
            is ApiResult.Ok -> com.jarvis.client.net.ChatLog.taught(r.value)
            is ApiResult.Failed -> none
        }
    }

    /**
     * Asks the PC to delete ONE conversation, after the History screen's
     * confirm. Held on a stale link (rule 4), the same as the desktop's
     * History and its Forget: it cannot be undone, and it acts on a list read
     * over a link that cannot be confirmed live.
     *
     * **Two-phase, always (F6, 2026-11-03; DEF-047).** The request goes to the
     * CARDED route `POST /api/conversations/clear`, naming exactly one
     * conversation id. The PC raises ONE `conversation_clear` approval card
     * naming that conversation, saying it cannot be undone and that the facts
     * it taught are KEPT. A waiting answer is NOT a delete: this returns
     * `gone = false` and says a card is waiting, the row stays, and the queue
     * is read again so the owner can answer the card on this phone as well as
     * on the PC. Nothing here ever deletes in bulk or without that card, and
     * `chatsGone` (which starts a new conversation when Home was in the
     * deleted one) runs only once the PC says the conversation is really gone.
     *
     * A 404 with no `ok` body means this PC has no carded route yet - an older
     * backend. Nothing was deleted, and this phone will NOT fall back to the
     * uncarded delete route: that would delete with no card, which is exactly
     * the defect DEF-047 closed ([com.jarvis.client.net.ChatLog.CLEAR_OLD_PC]).
     *
     * @return whether it is gone now, whether the PC is asking first, and the
     *   sentence to show.
     */
    suspend fun deleteHistory(id: String, forget: List<Long> = emptyList()): com.jarvis.client.net.ChatLog.Delete {
        val words = com.jarvis.client.net.ChatLog
        actionBlocker()?.let {
            return com.jarvis.client.net.ChatLog.Delete(gone = false, waiting = false, said = it)
        }
        return when (val r = api.deleteHistory(id, forget)) {
            is ApiResult.Ok -> words.deleteReply(r.value.first, r.value.second).also { reply ->
                // The chat Home is in, deleted: a new conversation, said on Home.
                if (reply.gone) chatsGone(listOf(id))
                // A card was raised: read the queue again, so it appears on
                // this phone's Home at once - the owner may answer it here.
                if (reply.waiting) runCatching { refreshPending() }
            }
            is ApiResult.Failed -> if (r.error == ApiError.NotFound) {
                // No carded route on this PC. That is NOT "already gone":
                // nothing was deleted, and the uncarded route is never used.
                com.jarvis.client.net.ChatLog.Delete(gone = false, waiting = false, said = words.CLEAR_OLD_PC)
            } else {
                com.jarvis.client.net.ChatLog.Delete(
                    gone = false,
                    waiting = false,
                    said = "Not deleted. " + describe(r.error),
                )
            }
        }
    }

    /**
     * Rename ONE chat (`POST /api/conversations/rename`, 2026-12-12). Only the
     * chat's id and the new name are sent; it changes no message and does not
     * move the chat in the list, so there is no card and no confirm. Held on a
     * stale link like every other write (rule 4), and refused while the lists
     * are hidden, because a title is the owner's words. The caller changes the
     * row ONLY when [com.jarvis.client.net.ChatLog.Rename.ok] is true.
     */
    suspend fun renameHistory(chatId: String, title: String): com.jarvis.client.net.ChatLog.Rename {
        val words = com.jarvis.client.net.ChatLog
        actionBlocker()?.let { return com.jarvis.client.net.ChatLog.Rename(false, said = it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatLog.Rename(false, said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) {
            return com.jarvis.client.net.ChatLog.Rename(false, said = words.ARCHIVE_GONE)
        }
        val clean = words.cleanTitle(title) ?: return com.jarvis.client.net.ChatLog.Rename(false, said = words.RENAME_BAD)
        return when (val r = api.historyRename(words.renameBody(chatId, clean))) {
            is ApiResult.Ok -> words.renameAnswer(r.value.first, r.value.second)
            is ApiResult.Failed -> com.jarvis.client.net.ChatLog.Rename(
                false,
                said = if (r.error == ApiError.NotFound) {
                    // A 404 with no body is the route missing on an older PC;
                    // the contract's own 404 arrives as an Ok(404, body) above.
                    words.RENAME_OLD_PC
                } else {
                    "The chat was not renamed. " + describe(r.error)
                },
            )
        }
    }

    /**
     * Merge ONE chat with one other (`POST /api/conversations/merge`,
     * 2026-12-12): one new chat holds every message and both originals are
     * ARCHIVED, never deleted. [otherId] null undoes the merge that made
     * [chatId] instead (`POST /api/conversations/unmerge`). No approval card -
     * nothing is lost and it can be undone - but held on a stale link (rule 4)
     * and refused while the private lists are hidden, like every History
     * write. The caller reads the list again ONLY when the answer is ok.
     */
    suspend fun mergeHistory(chatId: String, otherId: String?): com.jarvis.client.net.ChatLog.Merge {
        val words = com.jarvis.client.net.ChatLog
        actionBlocker()?.let { return com.jarvis.client.net.ChatLog.Merge(false, said = it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatLog.Merge(false, said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        val ids = listOfNotNull(chatId, otherId)
        if (ids.any { !com.jarvis.client.net.ChatHistory.validConversationId(it) } || chatId == otherId) {
            return com.jarvis.client.net.ChatLog.Merge(false, said = words.ARCHIVE_GONE)
        }
        val refused = if (otherId == null) words.UNMERGE_REFUSED else words.MERGE_REFUSED
        val r = if (otherId == null) {
            api.historyUnmerge(words.unmergeBody(chatId))
        } else {
            api.historyMerge(words.mergeBody(chatId, otherId))
        }
        return when (r) {
            is ApiResult.Ok -> words.mergeAnswer(r.value.first, r.value.second, refused)
            is ApiResult.Failed -> com.jarvis.client.net.ChatLog.Merge(
                false,
                said = if (r.error == ApiError.NotFound) words.MERGE_OLD_PC else "$refused " + describe(r.error),
            )
        }
    }

    /**
     * Archive ONE chat, or bring it back (`POST /api/history/archive`, the
     * archive half of the owner's request of 2026-10-29). REVERSIBLE metadata:
     * no approval card and no confirm - only Delete, which cannot be undone,
     * keeps its confirm - and only the chat's id and the wanted state are sent,
     * never a word of the chat. Held on a stale link like every other write
     * (rule 4), and refused while the lists are hidden, because where a chat is
     * kept is a word about that chat. The caller moves the row ONLY when
     * [com.jarvis.client.net.ChatLog.Archive.ok] is true - a refusal says so and
     * leaves the row exactly where it was.
     */
    suspend fun archiveHistory(chatId: String, archived: Boolean): com.jarvis.client.net.ChatLog.Archive {
        val words = com.jarvis.client.net.ChatLog
        actionBlocker()?.let { return com.jarvis.client.net.ChatLog.Archive(false, said = it) }
        if (privateListsHidden) {
            return com.jarvis.client.net.ChatLog.Archive(false, said = com.jarvis.client.net.ChatTags.FILED_HIDDEN)
        }
        if (!com.jarvis.client.net.ChatHistory.validConversationId(chatId)) {
            return com.jarvis.client.net.ChatLog.Archive(false, said = words.ARCHIVE_GONE)
        }
        return when (val r = api.historyArchive(words.archiveBody(chatId, archived))) {
            is ApiResult.Ok -> words.archiveAnswer(r.value.first, r.value.second).let { answer ->
                // The PC may not echo `archived`; the request that worked stands.
                if (answer.ok) answer.copy(archived = answer.archived ?: archived) else answer
            }
            is ApiResult.Failed -> com.jarvis.client.net.ChatLog.Archive(
                false,
                said = if (r.error == ApiError.NotFound) {
                    // A 404 with no `ok` body is the route missing on an older
                    // PC (the same reading the pin route gets); the contract's
                    // unknown-id 404 arrives as an Ok(404, body) above.
                    words.ARCHIVE_OLD_PC
                } else {
                    "The archive change was not made. " + describe(r.error)
                },
            )
        }
    }

    // ----------------------------------------------------------- skills ----

    /**
     * Removes one skill ([com.jarvis.client.net.Skills]), after the Mind
     * screen's own "are you sure". Not held on a stale link: it only takes
     * something away, the same rule as every OFF here - and the desktop does
     * not hold it either. If the PC raises a card for it, that is said.
     * The list is read again either way.
     *
     * @return the sentence to show under the list.
     */
    suspend fun removeSkill(name: String): String {
        val said = when (val r = writeNoticingCards { api.removeSkill(name) }) {
            is ApiResult.Ok -> com.jarvis.client.net.Skills.removeSaid(name, r.value)
            is ApiResult.Failed -> "Not removed. " +
                (com.jarvis.client.net.Skills.failure(r.error) ?: describe(r.error))
        }
        refreshSkills()
        return said
    }

    /**
     * Checks one add-on by name, or with [add] adds the one just checked
     * ([com.jarvis.client.net.Skills.CHECK_PATH]). The PC asks on its own
     * cards, which are answered on the usual screen; this only waits. Held on
     * a stale link, because both can lead to a card.
     */
    suspend fun checkAddon(source: String, add: Boolean): com.jarvis.client.net.Skills.AddonCheck {
        fun failed(words: String) = com.jarvis.client.net.Skills.AddonCheck(false, words, null)
        actionBlocker()?.let { return failed(it) }
        val path = com.jarvis.client.net.Skills.CHECK_PATH
        val sent = api.goalsWrite(path, com.jarvis.client.net.Skills.checkBody(source, add))
        var out = when (sent) {
            is ApiResult.Ok ->
                if (sent.value.code == 404) return failed("Your PC's Atlas cannot check add-ons yet.")
                else com.jarvis.client.net.Skills.readCheck(sent.value.body)
            is ApiResult.Failed -> return failed(describe(sent.error))
        }
        // A card waits up to 900 s on the PC.
        var tries = 0
        while (out.working && tries < 460) {
            delay(2_000)
            tries += 1
            refreshPending()
            out = when (val r = api.probe(path)) {
                is ApiResult.Ok -> com.jarvis.client.net.Skills.readCheck(r.value)
                is ApiResult.Failed -> return failed(describe(r.error))
            }
        }
        if (add) refreshSkills()
        return out
    }

    /**
     * Turns one skill off or back on ([com.jarvis.client.net.Skills]), the
     * same `POST /api/skills/state` the desktop's Skills card sends. OFF is
     * immediate and deletes nothing; ON makes the PC scan it again and raise
     * ONE approval card, which is said, never answered here. Not held on a
     * stale link for OFF (it only takes something away); ON waits for a card
     * either way. The lists are read again.
     */
    suspend fun setSkillOn(name: String, on: Boolean): String {
        val said = when (val r = writeNoticingCards { api.setSkillOn(name, on) }) {
            is ApiResult.Ok -> com.jarvis.client.net.Skills.stateSaid(name, on, r.value)
            is ApiResult.Failed -> (if (on) "Not turned on. " else "Not turned off. ") +
                (com.jarvis.client.net.Skills.stateFailure(r.error) ?: describe(r.error))
        }
        refreshSkills()
        return said
    }

    // ------------------------------------------------- quote notifications ----
    // docs/JARVIS-API.md "Quote notifications"; net/Quotes.kt and
    // ui/screens/QuotesPlate.kt. The PC keeps the list and chooses when; none
    // of these raise an approval card (a quote changes nothing Atlas can do),
    // and every write is still held on a stale link (rule 4).

    private val quotesShown = LinkedHashSet<String>()

    private fun onQuoteEvent(data: kotlinx.serialization.json.JsonElement?) {
        val sent = com.jarvis.client.net.Quotes.sentFrom(data) ?: return
        val at = ((data as? JsonObject)?.get("at") as? JsonPrimitive)?.content.orEmpty()
        val fresh = synchronized(quotesShown) {
            if (quotesShown.size > 200) quotesShown.clear()
            quotesShown.add(sent.id + "@" + at)
        }
        if (!fresh) return
        val context = appContext ?: return
        com.jarvis.client.service.QuoteNotifier.post(
            context, sent, locked = notificationsLocked(settings.security.value),
        )
    }

    /** Settings, Quotes, read; null when the PC is unreachable or has no quotes route. */
    suspend fun quotesView(): com.jarvis.client.net.Quotes.View? =
        when (val r = api.probe(com.jarvis.client.net.Quotes.PATH)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quotes.read(r.value)
            is ApiResult.Failed -> null
        }

    /** The favourites, as (id, line). */
    suspend fun quoteFavorites(): List<Pair<String, String>> =
        when (val r = api.probe(com.jarvis.client.net.Quotes.FAVORITES_PATH)) {
            is ApiResult.Ok -> com.jarvis.client.net.Quotes.favoritesOf(r.value)
            is ApiResult.Failed -> emptyList()
        }

    /**
     * One write to the quotes routes. Returns (worked, sentence, needsPlan): the
     * third is true when the PC refused to turn quotes on before a frequency was
     * chosen, so the plate opens the "how often?" choice.
     */
    private suspend fun quotesWrite(path: String, json: String, ok: String): Triple<Boolean, String, Boolean> {
        actionBlocker()?.let { return Triple(false, it, false) }
        return when (val r = api.goalsWrite(path, json)) {
            is ApiResult.Ok -> {
                val body = r.value.body
                val worked = r.value.code in 200..299 && body?.get("ok")?.let {
                    (it as? JsonPrimitive)?.content != "false"
                } != false
                Triple(
                    worked,
                    com.jarvis.client.net.Quotes.said(body, if (worked) ok else "Not changed."),
                    com.jarvis.client.net.Quotes.needsPlan(body),
                )
            }
            is ApiResult.Failed -> Triple(false, "Not changed. " + describe(r.error), false)
        }
    }

    suspend fun quotesSetPlan(
        plan: com.jarvis.client.net.Quotes.Plan?,
        enabled: Boolean?,
    ): Triple<Boolean, String, Boolean> =
        quotesWrite(
            com.jarvis.client.net.Quotes.PLAN_PATH,
            com.jarvis.client.net.Quotes.planBody(plan, enabled),
            "Saved.",
        )

    suspend fun quotesImport(text: String): Pair<Boolean, String> =
        quotesWrite(
            com.jarvis.client.net.Quotes.IMPORT_PATH,
            com.jarvis.client.net.Quotes.importBody(text),
            "Added.",
        ).let { it.first to it.second }

    /** Another quote now, from the same no-repeat list. */
    suspend fun quotesAnother(): Pair<Boolean, String> =
        quotesWrite(
            com.jarvis.client.net.Quotes.NEXT_PATH,
            com.jarvis.client.net.Quotes.NEXT_BODY,
            "On its way.",
        ).let { it.first to it.second }

    /** Marks or unmarks a quote as a favourite; null flips the quote sent last. */
    suspend fun quotesFavorite(id: String?): Pair<Boolean, String> {
        if (id != null && !com.jarvis.client.net.Quotes.validId(id)) return false to "That quote is gone."
        return quotesWrite(
            com.jarvis.client.net.Quotes.FAVORITE_PATH,
            com.jarvis.client.net.Quotes.favoriteBody(id),
            com.jarvis.client.net.Quotes.FAVORITED,
        ).let { it.first to it.second }
    }

    /** Removes every quote on the owner's own list (the plate asks "are you sure?" first). */
    suspend fun quotesClear(): Pair<Boolean, String> =
        quotesWrite(
            com.jarvis.client.net.Quotes.CLEAR_PATH,
            com.jarvis.client.net.Quotes.CLEAR_BODY,
            "Your list is empty now.",
        ).let { it.first to it.second }

    // ------------------------------------------------------- day counters ----
    // docs/JARVIS-API.md "Day counters"; net/DayCounters.kt and
    // ui/screens/DayCountersPlate.kt. No approval card (a counter changes
    // nothing Atlas can do); every write is still held on a stale link (rule 4).

    private val countersShown = LinkedHashSet<String>()

    private fun onCounterEvent(data: kotlinx.serialization.json.JsonElement?) {
        val m = com.jarvis.client.net.DayCounters.milestoneFrom(data) ?: return
        val at = ((data as? JsonObject)?.get("at") as? JsonPrimitive)?.content.orEmpty()
        val fresh = synchronized(countersShown) {
            if (countersShown.size > 200) countersShown.clear()
            countersShown.add(m.id + "@" + at)
        }
        if (!fresh) return
        val context = appContext ?: return
        com.jarvis.client.service.CounterNotifier.post(
            context, m, locked = notificationsLocked(settings.security.value),
        )
    }

    /** Brain, Day counters, read; null when the PC is unreachable or has no counters route. */
    suspend fun countersView(): com.jarvis.client.net.DayCounters.View? =
        when (val r = api.probe(com.jarvis.client.net.DayCounters.PATH)) {
            is ApiResult.Ok -> com.jarvis.client.net.DayCounters.read(r.value)
            is ApiResult.Failed -> null
        }

    private suspend fun countersWrite(path: String, json: String, ok: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.goalsWrite(path, json)) {
            is ApiResult.Ok -> {
                val body = r.value.body
                val worked = r.value.code in 200..299 && body?.get("ok")?.let {
                    (it as? JsonPrimitive)?.content != "false"
                } != false
                worked to com.jarvis.client.net.DayCounters.said(body, if (worked) ok else "Not changed.")
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    suspend fun counterCreate(name: String, mode: String, date: String?, milestones: Boolean): Pair<Boolean, String> =
        countersWrite(
            com.jarvis.client.net.DayCounters.PATH,
            com.jarvis.client.net.DayCounters.createBody(name, mode, date, milestones),
            "Started.",
        )

    suspend fun counterReset(id: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.DayCounters.validId(id)) return false to "That counter is gone."
        return countersWrite(
            com.jarvis.client.net.DayCounters.RESET_PATH,
            com.jarvis.client.net.DayCounters.idBody(id),
            "Started again.",
        )
    }

    suspend fun counterMilestones(id: String, on: Boolean): Pair<Boolean, String> {
        if (!com.jarvis.client.net.DayCounters.validId(id)) return false to "That counter is gone."
        return countersWrite(
            com.jarvis.client.net.DayCounters.EDIT_PATH,
            com.jarvis.client.net.DayCounters.milestonesBody(id, on),
            "Saved.",
        )
    }

    suspend fun counterRemove(id: String): Pair<Boolean, String> {
        if (!com.jarvis.client.net.DayCounters.validId(id)) return false to "That counter is gone."
        return countersWrite(
            com.jarvis.client.net.DayCounters.REMOVE_PATH,
            com.jarvis.client.net.DayCounters.idBody(id),
            "Removed.",
        )
    }

    // ------------------------------------------------------------- modes ----
    // docs/JARVIS-API.md "Modes"; net/Modes.kt and ui/screens/ModesScreen.kt.
    // One mode for both apps, kept on the PC. Every write is held on a stale
    // link (rule 4). A mode never makes Atlas ask less or do more.

    private val _modes = MutableStateFlow<com.jarvis.client.net.Modes.View?>(null)

    /** The PC's modes; null until read, or when this PC has no modes route. */
    val modes: StateFlow<com.jarvis.client.net.Modes.View?> = _modes

    suspend fun refreshModes() {
        when (val r = api.probe(com.jarvis.client.net.Modes.PATH)) {
            is ApiResult.Ok -> _modes.value = com.jarvis.client.net.Modes.read(r.value)
            // Unreachable: what was last read stays; the writes are held.
            is ApiResult.Failed -> Unit
        }
    }

    /** One change; the PC's own sentence. */
    suspend fun modesWrite(json: String): Pair<Boolean, String> {
        actionBlocker()?.let { return false to it }
        return when (val r = api.goalsWrite(com.jarvis.client.net.Modes.PATH, json)) {
            is ApiResult.Ok -> {
                val body = r.value.body
                val worked = r.value.code in 200..299 &&
                    (body?.get("ok") as? JsonPrimitive)?.booleanOrNull == true
                com.jarvis.client.net.Modes.read(body)?.let { _modes.value = it }
                worked to com.jarvis.client.net.Modes.said(body, if (worked) "Done." else "Not changed.")
            }
            is ApiResult.Failed -> false to ("Not changed. " + describe(r.error))
        }
    }

    /** The lock list ([com.jarvis.client.net.LockSettings]) as the PC says it, or null when unreadable. */
    suspend fun lockView(): com.jarvis.client.net.LockSettings.View? =
        when (val r = api.lockView()) {
            is ApiResult.Ok -> com.jarvis.client.net.LockSettings.read(r.value)
            is ApiResult.Failed -> null
        }

    /**
     * ASKS the PC to lock or unlock one private file. It never changes anything
     * itself: the PC raises ONE approval card, which is said and never answered
     * here, and makes the change only after a person says yes. Held on a stale
     * link like any other change that adds something (the PC cannot be asked
     * over a link nobody can vouch for).
     *
     * @return the sentence to show under the list.
     */
    suspend fun requestLockChange(file: String, title: String, change: String): String {
        LinkWords.decisionBlocked(_link.value, _stale.value)?.let { return "Not asked. $it" }
        return when (val r = writeNoticingCards { api.requestLockChange(file, change) }) {
            is ApiResult.Ok -> com.jarvis.client.net.LockSettings.said(title, r.value)
            is ApiResult.Failed -> "Nothing changed. " +
                (com.jarvis.client.net.LockSettings.failure(r.error) ?: describe(r.error))
        }
    }

    /** The Roadmap ([com.jarvis.client.net.Roadmap]) as the PC says it, or null when unreadable. */
    suspend fun roadmapView(): com.jarvis.client.net.Roadmap.View? =
        when (val r = api.roadmapView()) {
            is ApiResult.Ok -> com.jarvis.client.net.Roadmap.read(r.value)
            is ApiResult.Failed -> null
        }

    /** What is built and tested, or null when the PC cannot say. */
    suspend fun testingStatus(): com.jarvis.client.net.Roadmap.Status? =
        when (val r = api.testingStatus()) {
            is ApiResult.Ok -> com.jarvis.client.net.Roadmap.readStatus(r.value)
            is ApiResult.Failed -> null
        }

    /** One attachment of one idea, or null when it could not be read. */
    suspend fun roadmapFile(slug: String, name: String): com.jarvis.client.net.Roadmap.File? =
        when (val r = api.roadmapFile(slug, name)) {
            is ApiResult.Ok -> com.jarvis.client.net.Roadmap.readFile(r.value)
            is ApiResult.Failed -> null
        }

    /** Atlas's trash ([com.jarvis.client.net.TrashSettings]) as the PC says it, or null when unreadable. */
    suspend fun trashView(): com.jarvis.client.net.TrashSettings.View? =
        when (val r = api.trashView()) {
            is ApiResult.Ok -> com.jarvis.client.net.TrashSettings.read(r.value)
            is ApiResult.Failed -> null
        }

    /**
     * ONE change to Atlas's trash: [body] comes from [com.jarvis.client.net.TrashSettings]'s
     * builders and nothing else. Deleting for good, emptying and a shorter keep time
     * raise ONE approval card on the PC, which is said and never answered here.
     * Held on a stale link like every other change.
     *
     * @return the sentence to show under the list.
     */
    suspend fun trashChange(body: String): String {
        LinkWords.decisionBlocked(_link.value, _stale.value)?.let { return "Not asked. $it" }
        return when (val r = writeNoticingCards { api.trashChange(body) }) {
            is ApiResult.Ok -> com.jarvis.client.net.TrashSettings.said(r.value)
            is ApiResult.Failed -> "Nothing changed. " +
                (com.jarvis.client.net.TrashSettings.failure(r.error) ?: describe(r.error))
        }
    }

    /** The check-in list ([com.jarvis.client.net.CheckinList]) as the PC says it, or null when unreadable. */
    suspend fun checkinListView(): com.jarvis.client.net.CheckinList.View? =
        when (val r = api.checkinListView()) {
            is ApiResult.Ok -> com.jarvis.client.net.CheckinList.read(r.value)
            is ApiResult.Failed -> null
        }

    /**
     * ONE change to the check-in list. Turning it on only ASKS - the PC raises one
     * approval card, which is said and never answered here. Held on a stale link
     * like every other change from the phone.
     *
     * @return the sentence to show under the card.
     */
    suspend fun changeCheckinList(body: String): String {
        LinkWords.decisionBlocked(_link.value, _stale.value)?.let { return "Not asked. $it" }
        return when (val r = writeNoticingCards { api.changeCheckinList(body) }) {
            is ApiResult.Ok -> com.jarvis.client.net.CheckinList.said(r.value)
            is ApiResult.Failed -> "Nothing changed. " +
                (com.jarvis.client.net.CheckinList.failure(r.error) ?: describe(r.error))
        }
    }

    /** Just the skills lists - all a removal or a switch can have changed. */
    suspend fun refreshSkills() {
        val (skills, read) = api.probe(com.jarvis.client.net.Skills.PATH).asSection()
        val menu = api.probe(com.jarvis.client.net.Skills.MENU_PATH).let { if (it is ApiResult.Ok) it.value else null }
        _brain.update { it.copy(skills = skills, skillsRead = read, skillsMenu = menu) }
    }

    /**
     * Sends one change whose answer's shape is not written down, and counts
     * it as waiting for a card when a new card turned up in the queue while
     * it was out ([com.jarvis.client.net.DesktopWrite.withNewCard]) - so the
     * phone never says "done" over a card it can see.
     */
    private suspend fun writeNoticingCards(
        call: suspend () -> ApiResult<com.jarvis.client.net.DesktopWrite.Outcome>,
    ): ApiResult<com.jarvis.client.net.DesktopWrite.Outcome> {
        val before = _pending.value.map { it.id }.toSet()
        val r = call()
        if (r !is ApiResult.Ok) return r
        refreshPending()
        val newCard = _pending.value.any { it.id !in before }
        return ApiResult.Ok(com.jarvis.client.net.DesktopWrite.withNewCard(r.value, newCard))
    }

    private suspend fun runTaskAction(call: suspend () -> ApiResult<Unit>): ApiResult<Unit> {
        val result = call()
        if (result is ApiResult.Failed) _notice.value = describeDraft(result.error)
        return result
    }

    /**
     * Keeps or discards one fact Atlas proposed to remember. Mirrors
     * [decide]'s own shape - the same "not connected" refusal, since the
     * desktop's `brain_memory_decide` requires a live link before it will
     * act on this queue either - but against `BrainSnapshot.memory` rather
     * than the approval queue, because a proposed fact and a pending
     * approval are different queues with different lifetimes.
     */
    suspend fun decideMemory(id: Long, accept: Boolean): ApiResult<Unit> {
        LinkWords.decisionBlocked(_link.value, _stale.value)?.let { blocker ->
            _notice.value = blocker
            return ApiResult.Failed(ApiError.Unreachable(blocker))
        }
        val result = api.decideMemory(id, accept)
        when (result) {
            // The queue alone. A full refreshBrain here was nine requests per
            // fact kept or discarded, for five sections the decision cannot
            // have touched.
            is ApiResult.Ok -> refreshMemoryQueue()
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
        return result
    }

    /**
     * "Both are true" on a correction card: keep the new fact and the old
     * one (`memory-intake.patch`). Gated exactly like [decideMemory] - it is
     * a decision on the same queue, so it waits for a live link.
     *
     * 409 means the desktop refused the third answer for this card (it has
     * no old fact to keep); 404 that the card was already answered. Either
     * way the card list is re-read so the screen shows the truth, and the
     * owner is told in one plain sentence.
     */
    suspend fun keepBothMemory(id: Long): ApiResult<Unit> {
        LinkWords.decisionBlocked(_link.value, _stale.value)?.let { blocker ->
            _notice.value = blocker
            return ApiResult.Failed(ApiError.Unreachable(blocker))
        }
        val result = api.keepBothMemory(id)
        when (result) {
            is ApiResult.Ok -> refreshMemoryQueue()
            is ApiResult.Failed -> {
                _notice.value = when (result.error) {
                    ApiError.AlreadyHandled ->
                        "The desktop would not keep both for that card. Answer it with Keep or Discard."
                    ApiError.NotFound -> "That card was already answered."
                    else -> describe(result.error)
                }
                refreshMemoryQueue()
            }
        }
        return result
    }

    /**
     * Marks the answer [turnId] right or wrong - or takes the mark back when
     * the owner taps the mark already chosen ([Feedback.nextMark]).
     *
     * Not an approval, and it never changes memory. It is still a write to
     * the desktop that can end in a "stop using this fact?" card, so it
     * follows the same rule as the other writes here: nothing is sent while
     * the link is down or stale ([actionBlocker]).
     *
     * One answer at a time, and a second tap while the first is on its way
     * is ignored rather than queued. If the desktop cannot take marks for
     * this answer (404: it does not know the answer; 503: the feedback
     * module is not installed), the buttons are swapped for one quiet line -
     * no error wall.
     */
    fun markAnswerDetached(turnId: String, tapped: AnswerMark) {
        // On the runtime's own scope, like [decideDetached]: a rotation must
        // not cancel the call between the POST and the state update, which
        // would leave the buttons greyed out as "saving" for good.
        scope.launch { markAnswer(turnId, tapped) }
    }

    suspend fun markAnswer(turnId: String, tapped: AnswerMark): ApiResult<Unit> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        // Check-and-claim in one atomic step. Two quick taps each launch on
        // the multi-threaded runtime scope, and a separate read-then-write
        // let both through - two marks racing, and the screen free to end up
        // showing the one the desktop did not keep.
        var claimed = false
        var current = AnswerMark.NONE
        _answerMark.update { s ->
            val mine = s?.takeIf { it.turnId == turnId }
            if (mine?.busy == true || mine?.unavailable == true) {
                claimed = false
                s
            } else {
                claimed = true
                current = mine?.mark ?: AnswerMark.NONE
                AnswerMarkState(turnId, current, busy = true)
            }
        }
        if (!claimed) return ApiResult.Failed(ApiError.AlreadyHandled)
        val next = Feedback.nextMark(current, tapped)
        val result = api.markAnswer(turnId, next)
        _answerMark.update { s ->
            if (s == null || s.turnId != turnId) {
                s
            } else {
                when (result) {
                    is ApiResult.Ok -> s.copy(mark = next, busy = false)
                    is ApiResult.Failed -> when (result.error) {
                        ApiError.NotFound, ApiError.NotAvailable ->
                            s.copy(busy = false, unavailable = true)
                        else -> s.copy(busy = false)
                    }
                }
            }
        }
        if (result is ApiResult.Failed &&
            result.error != ApiError.NotFound && result.error != ApiError.NotAvailable
        ) {
            _notice.value = "That mark did not reach the desktop. " + describe(result.error)
        }
        return result
    }

    /**
     * The Right/Wrong v2 send (Wave 10, 2026-11-08): the owner's reason and/or
     * their own correction words, from the answer menu's Wrong sheet.
     *
     * [body] is the exact request built by
     * [com.jarvis.client.net.WrongFeedback.request] - the ONE place a v2 body
     * is built - so the shape the sheet shows and the shape posted here cannot
     * drift apart. The SAME rules as [markAnswer] hold: nothing is sent while
     * the link is down or stale, one send per answer at a time, and a PC that
     * cannot take marks (404/503) turns the controls quietly unavailable
     * instead of showing an error wall.
     *
     * The answer is the PC's [MarkReceipt]: `said` is the PC's own receipt
     * sentence for the sheet to show word for word, and `card_raised` says ONE
     * card is waiting on the PC about this mark - the phone never answers or
     * approves it. A mark changes no memory by itself.
     */
    suspend fun markWrong(turnId: String, body: String): ApiResult<MarkReceipt> {
        actionBlocker()?.let {
            _notice.value = it
            return ApiResult.Failed(ApiError.Unreachable(it))
        }
        var claimed = false
        _answerMark.update { s ->
            val mine = s?.takeIf { it.turnId == turnId }
            if (mine?.busy == true || mine?.unavailable == true) {
                claimed = false
                s
            } else {
                claimed = true
                // The sheet can only ever send a WRONG mark, so the state it
                // claims is that, whatever the old mark was: the PC is being
                // told "wrong" again, now with the owner's reason.
                AnswerMarkState(turnId, mine?.mark ?: AnswerMark.NONE, busy = true)
            }
        }
        if (!claimed) return ApiResult.Failed(ApiError.AlreadyHandled)
        val result = api.markAnswerWithFeedback(body)
        _answerMark.update { s ->
            if (s == null || s.turnId != turnId) {
                s
            } else {
                when (result) {
                    is ApiResult.Ok -> s.copy(mark = AnswerMark.WRONG, busy = false)
                    is ApiResult.Failed -> when (result.error) {
                        ApiError.NotFound, ApiError.NotAvailable ->
                            s.copy(busy = false, unavailable = true)
                        else -> s.copy(busy = false)
                    }
                }
            }
        }
        if (result is ApiResult.Failed &&
            result.error != ApiError.NotFound && result.error != ApiError.NotAvailable
        ) {
            _notice.value = "That mark did not reach the desktop. " + describe(result.error)
        }
        return result
    }

    /** Fire-and-forget [syncAnswerMark] on the runtime's own scope, like
     *  [markAnswerDetached]: a rotation must not cancel the read between the
     *  GET and the state update. */
    fun syncAnswerMarkDetached(turnId: String) {
        if (!com.jarvis.client.net.Feedback.isTurnId(turnId)) return
        scope.launch { syncAnswerMark(turnId) }
    }

    /**
     * Re-show what the PC already saved for one answer (Wave 10 Q2.1): reads
     * `GET /api/feedback/mark?turn_id=` and puts BOTH the mark on the answer's
     * buttons and the reason/correction in [answerMarkDetails], so a reopened
     * menu shows the owner's own why instead of an empty sheet.
     *
     * Read-only and quiet: 404/503 (an older PC, or no feedback module) leaves
     * everything as it was - nothing is invented and no notice is raised. It
     * never runs while a mark is in flight for that answer, so a slow GET
     * cannot overwrite a just-tapped mark.
     */
    suspend fun syncAnswerMark(turnId: String): AnswerMarkDetails? {
        if (!com.jarvis.client.net.Feedback.isTurnId(turnId)) return null
        val inFlight = _answerMark.value?.let { it.turnId == turnId && it.busy } == true
        if (inFlight) return null
        return when (val result = api.markState(turnId)) {
            is ApiResult.Ok -> {
                val details = result.value.copy(turnId = turnId)
                _answerMarkDetails.value = details
                _answerMark.update { state ->
                    when {
                        // The answer the menu is about: show the PC's own truth.
                        state != null && state.turnId == turnId ->
                            state.copy(mark = details.mark, busy = false, unavailable = false)
                        // No local state yet (reopened or restored): a real mark
                        // still makes the buttons show it.
                        details.mark != AnswerMark.NONE ->
                            AnswerMarkState(turnId, details.mark)
                        else -> state
                    }
                }
                details
            }
            is ApiResult.Failed -> {
                if (result.error == ApiError.NotFound || result.error == ApiError.NotAvailable) {
                    _answerMark.update { state ->
                        if (state != null && state.turnId == turnId) {
                            state.copy(unavailable = true)
                        } else {
                            state
                        }
                    }
                }
                null
            }
        }
    }

    /**
     * Answers the daily overnight-tidy card (not built yet: "enable" only
     * records the wish, and nothing runs). Same
     * shape as [decideMemory]: a live link is required for the same reason -
     * the desktop's own `/api/memory/sleep_time` handler is behind the same
     * connection this queue is.
     */
    suspend fun setSleepTime(enabled: Boolean? = null, remind: Boolean? = null): ApiResult<Unit> {
        // Turning the overnight tidy OFF only makes Atlas ask less (no more
        // nightly cards), so, like "Not now", it is not held on a stale link
        // (2026-09-28; the desktop's brain_memory_sleep_time agrees). It
        // still needs the PC to be connected at all.
        val offOnly = enabled == false && remind == null
        (if (offOnly && _link.value == LinkState.CONNECTED) null
        else LinkWords.decisionBlocked(_link.value, _stale.value))?.let { blocker ->
            _notice.value = blocker
            return ApiResult.Failed(ApiError.Unreachable(blocker))
        }
        val result = api.setSleepTime(enabled, remind)
        when (result) {
            is ApiResult.Ok -> {
                // What turning the overnight tidy on says (2026-09-28): it
                // only asks, with review cards - the desktop's toast.
                if (enabled == true) _notice.value = com.jarvis.client.net.MemoryWords.OVERNIGHT_ON_SAID
                refreshBrain()
            }
            is ApiResult.Failed -> _notice.value = describe(result.error)
        }
        return result
    }

    // ------------------------------------------------------------ faces ----

    /**
     * The face state, resolved the way the server resolves it.
     *
     * `banked` replaces only a *resting* face: if Atlas is mid-sentence to
     * somebody who asked it something, that is foreground and keeps its own
     * state. The budget governs what Atlas *starts*, never what it is in the
     * middle of.
     */
    fun faceState(): FaceState = _face.value

    /**
     * Works out the face and whether Atlas is out of reach, and publishes
     * both. @return how long until that answer changes by itself (the rest
     * of the reconnect grace), or 0.
     *
     * A cut link - down, or up but stale - shows the STANDBY pose with the
     * offline ring once it has lasted [com.jarvis.client.face.FaceLink.GRACE_MS]
     * (the owner's decision, 2026-09-28; the rules and the reasons are
     * FaceLink's). It used to go to the reversed ERROR motion after the
     * grace and to BANKED after three minutes - which TalkBack read as
     * "notes saved for later", about a PC nobody could hear.
     *
     * The grace itself is kept: a dropped radio on a train is not Atlas
     * going away, and inside it the face holds whatever it was doing while
     * the link bar says "Reconnecting" in words - except an approval face,
     * which goes at once, since its buttons are already blocked (rule 4).
     * Timed from when the link dropped, not from which enum it is in: the
     * stream reports OFFLINE from the second retry onward and is still
     * retrying.
     */
    private fun publishFace(nowMs: Long = System.currentTimeMillis()): Long {
        val cut = _link.value != LinkState.CONNECTED || _stale.value
        if (!cut) {
            faceCutSince = 0L
        } else if (faceCutSince == 0L) {
            val down = linkDownSince
            faceCutSince = if (down != 0L && down < nowMs) down else nowMs
        }
        val shown = com.jarvis.client.face.FaceLink.shown(resolveFace(), faceCutSince, nowMs)
        _faceOffline.value = shown.offline
        _faceFocusQuiet.value = !shown.offline && shown.state == FaceState.IDLE &&
            com.jarvis.client.face.RestingFace.focusQuiet(_power.value, _powerWhy.value)
        _face.value = shown.state
        return if (shown.offline) 0L else com.jarvis.client.face.FaceLink.graceLeftMs(faceCutSince, nowMs)
    }

    /** The face on a healthy link; [publishFace] decides what a cut one shows. */
    private fun resolveFace(): FaceState {
        // This device's own microphone is a fact only this device knows: the
        // server has no idea the mic is open until the utterance arrives, so
        // there is nothing to re-derive and nothing to disagree with. The
        // moment the turn reaches the desktop, the server's `activity` takes
        // over again.
        when (voice.phase.value) {
            VoiceSession.Phase.CAPTURING -> return FaceState.LISTENING
            VoiceSession.Phase.VERIFYING -> return FaceState.THINKING
            VoiceSession.Phase.OFF -> Unit
            // THINKING and SPEAKING are the server's to report once the
            // transcript is in; falling through lets `activity` win.
            else -> Unit
        }
        val act = _activity.value
        val resting = act == Activity.IDLE
        return when {
            // Precedence, highest first: an error, then anything waiting on the
            // human, then what Atlas is doing, then whether it is awake at all.
            //
            // Approval sits above activity and above banked, both deliberately.
            // Above activity because a question for the human outranks Atlas
            // talking to itself. Above banked because banked is the state that
            // exists to be ignored and approval is the state that exists to pull
            // the eye — and they are separate queues, so `banked == true` with
            // something pending is entirely reachable. Ordered the other way
            // round, an approval arriving while banked rendered as a stopped
            // grey disc, on the device most likely to be the only one in the
            // room.
            act == Activity.ERROR -> FaceState.ERROR
            _pending.value.isNotEmpty() -> FaceState.APPROVAL
            act == Activity.LISTENING -> FaceState.LISTENING
            act == Activity.THINKING || act == Activity.WORKING || act == Activity.PAUSED ->
                FaceState.THINKING
            act == Activity.SPEAKING -> FaceState.SPEAKING
            resting && _attention.value.banked -> FaceState.BANKED
            // Quiet is a power mode that suppresses speech, which is what
            // standby renders. Leaving it on IDLE said "ready to talk" about a
            // machine that would not. Except a focus session's Quiet (owner,
            // 2026-09-29): that shows the focus buddy, awake and working
            // beside the owner - see RestingFace. A Quiet set by hand stays
            // asleep.
            // "Doze in quiet hours" (owner, 2026-12-12): the PC says when its
            // quiet hours are on, and the resting face dozes then too.
            resting && com.jarvis.client.face.RestingFace.asleep(
                _power.value, _powerWhy.value, appearance.animal.value?.dozing == true,
            ) -> FaceState.STANDBY
            else -> FaceState.IDLE
        }
    }

    private const val TAG = "JarvisRuntime"

    /** The one key [refreshPastApprovals] owns, inside [INBOX_KEYS]. */
    private const val INBOX_ACTIVITY_KEY = "activity"

    /** The keys refreshInbox owns; it must not touch the rest of the set. */
    private val INBOX_KEYS = setOf("digest", "jobs", INBOX_ACTIVITY_KEY)

    /** How often the coalesced resume point may reach SharedPreferences. */
    private const val RESUME_WRITE_GAP_MS = 2_000L

    private const val PACE_SLOW_AFTER_MS = 60_000L
    private const val WATCHDOG_TICK_MS = 10_000L

    /** How long a change of network settles before the reconnect ([reconnectForNetworkChange]). */
    private const val NETWORK_SETTLE_MS = 1_500L

    /** A status line, not a log: anything longer is cut before it is shown. */
    private const val ACTIVITY_DETAIL_MAX = 200

    /** When to re-read the second-card switches after a decision: see [recheckSecondCardAfterDecision]. */
    private val SECOND_CARD_RECHECK_MS = longArrayOf(0L, 1_500L, 5_000L)

    /** When the link was last lost, or 0 while it is up. */
    @Volatile private var linkDownSince = 0L
}
