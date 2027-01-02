package com.jarvis.client.voice

import android.content.Context
import android.os.SystemClock
import android.util.Log
import com.jarvis.client.audio.Recorder
import com.jarvis.client.audio.Speaker
import com.jarvis.client.audio.Wav
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.CustomVoices
import com.jarvis.client.net.FlowStatus
import com.jarvis.client.net.SaidAloud
import com.jarvis.client.net.Heard
import com.jarvis.client.net.JarvisApi
import com.jarvis.client.net.VoiceStatus
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.WakeWord
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * One turn of the voice loop: hold, speak, release, hear.
 *
 * Push-to-talk and the wake word are the same transport — both post one
 * complete utterance to the same endpoint and get one answer — so the wake word
 * will be a *trigger* into [begin] rather than a second path through here.
 *
 * The three verdicts are kept apart on purpose, because they are three
 * different things and only one of them is a transcript. See [Heard.Outcome].
 */
class VoiceSession(
    private val context: Context,
    private val api: JarvisApi,
    private val scope: CoroutineScope,
    /**
     * Why a state-changing request cannot go now (the runtime's
     * `actionBlocker()`: a stale or dropped link, rule 4), or null. Read only
     * by [setWakeWord], and only for turning it ON - see
     * [WakeRules.requestBlocker].
     */
    private val linkBlocker: () -> String? = { null },
    /**
     * What the phone knows about tools right now, for "private answers stay
     * on screen" ([PrivateAloud]): how many `step` events said a tool ran,
     * how many times the event stream dropped, and whether it is live. The
     * default knows nothing - so nothing private-looking is read aloud.
     */
    private val toolWatch: () -> PrivateAloud.Watch = { PrivateAloud.Watch(0, 0, live = false) },
    /**
     * "Say 'One moment' if I'm kept waiting" on this phone (ClientSettings,
     * [OneMoment]). Read when a tool starts during a spoken question.
     */
    private val oneMoment: () -> Boolean = { true },
    /**
     * "Play a short sound when I finish speaking" on this phone
     * (ClientSettings, [HeardSound]). Read each time [heardYou] is called.
     */
    private val heardSoundOn: () -> Boolean = { false },
    /** "Tidy what I say" on this phone (ClientSettings). Used only when the PC can. */
    private val tidySpeechOn: () -> Boolean = { false },
    /**
     * What a press does while Atlas is busy ([MicPress]); the PC's one value,
     * as this phone last heard it. Read at the press.
     */
    private val micPress: () -> MicPress.Mode = { MicPress.DEFAULT },
    /** A typed answer is arriving, or the waiting list is handing one over. */
    private val chatBusy: () -> Boolean = { false },
    /** A queued clip was heard: its words join the follow-up list. */
    private val onQueued: (String, com.jarvis.client.net.FollowUpQueue.Spoken, Int) -> Unit = { _, _, _ -> },
    /** How many times Stop has been pressed (read when a queued clip starts). */
    private val stopCount: () -> Int = { 0 },
    /** A voice turn ended on its own; true when its answer did not come. */
    private val onTurnEnded: (Boolean) -> Unit = {},
    /**
     * "Read out answers that use what Atlas remembers" on this phone
     * (ClientSettings, [MemoryAloud]). OFF unless the owner turned it on, and
     * read when a sentence is about to be spoken, so a switch changed
     * mid-answer applies at the next sentence. Only ever consulted for a
     * talk-button question the phone was unlocked for ([PrivateAloud]).
     */
    private val memoryAloudOn: () -> Boolean = { PrivateAloud.MEMORY_ALOUD_DEFAULT },
    /**
     * The owner cut the spoken answer off while [String] was the last
     * sentence they heard (the runtime hands it to ChatSession's `cutOff`,
     * for the next question - docs/JARVIS-API.md section 17, 6).
     */
    private val onCutOff: (String) -> Unit = {},
    /**
     * "Open a chat" (or a close phrasing, [com.jarvis.client.net.OpenChatPhrase])
     * while Floating Atlas is up - brings the real app to the front
     * (`docs/JARVIS-API.md` section 56). Called in ADDITION to sending the
     * turn on as usual, never instead of it: this is not a second grammar
     * that decides what the model sees, only one extra thing the phone does
     * with words the desktop already transcribed and checked.
     */
    private val onOpenChatPhrase: () -> Unit = {},

    /**
     * "Turn on/off hands-free", asked in Atlas Live (2026-11-04): the phone
     * answers this ONE sentence itself and returns the line to say, or null
     * when there is nothing to say. Null as the whole callback means this build
     * has no hands-free, and the sentence then goes to the model like any
     * other - never silently swallowed.
     */
    private val onHandsfreeCommand: (suspend (com.jarvis.client.net.Handsfree.Asked) -> String?)? = null,
    /**
     * "Stop reading remembered answers out loud" / "read everything out loud" /
     * "are you reading everything out loud?", asked by VOICE or in Atlas Live
     * (2026-11-07). The phone's own remembered-answers switch lives in this
     * phone's preferences, so the PC cannot change it - this callback applies
     * the change and returns the line to say. Null as the whole callback means
     * this build cannot answer, and the sentence goes to the model as before.
     * A model ANSWER never reaches this: only the owner's own spoken sentence
     * does, parsed before anything is sent.
     */
    private val onReadMemoriesCommand: (suspend (ReadMemoriesCommand.Change) -> String?)? = null,
    /**
     * "Listen while my PC is off" asked by VOICE or in Live (2026-12-13): this
     * phone's own switch, so the phone applies it and returns the line to say
     * ([WakeAwayCommand]). Null: the sentence goes to the model as before.
     */
    private val onWakeAwayCommand: (suspend (WakeAwayCommand.Change) -> String?)? = null,
    /** "Turn on quick stop" by voice or in Live (2026-12-15, [QuickStop]): this phone's own switch. */
    private val onQuickStopCommand: (suspend (QuickStop.Change) -> String?)? = null,
    /** "Update my phone", spoken: true when the phone has taken it on (nothing is sent). */
    private val onPhoneUpdateCommand: ((String) -> Boolean)? = null,
    /** "update Atlas" with no device named: the line to say, or null when not these words. */
    private val onUpdateAtlasCommand: ((String) -> String?)? = null,
    /**
     * "Open Clock and ..." spoken (screen control, 2026-12-25): the line to
     * say when the phone has taken it on, null for an ordinary question.
     */
    private val onScreenTaskCommand: ((String) -> String?)? = null,
    /** "Read my screen" / "scroll down": see JarvisRuntime.screenAskSpoken. */
    private val onScreenAsk: (suspend (String) -> String?)? = null,
    /**
     * Every status the PC ANSWERED: the phone remembers whether "Hey Atlas"
     * was on and its threshold, for starting while the PC is away
     * ([WakeRules.mayStart]). Never called for an unanswered read.
     */
    private val onStatusAnswered: ((VoiceStatus) -> Unit)? = null,
    /**
     * "Turn on the phone's model" / "turn off local AI" / "is the phone's model
     * on?", asked by voice or in Atlas Live (2026-12-12). The switch is this
     * phone's own, so this callback applies the change and returns the line to
     * say. Null as the whole callback means the sentence goes to the model as
     * before. A model ANSWER never reaches this.
     */
    private val onLocalAiCommand: (suspend (com.jarvis.client.localai.LocalAiCommand.Change) -> String?)? = null,
    /** The answer about this phone's own downloads, or null (modeldl/DownloadStatus.kt). */
    private val onDownloadAsk: ((String) -> String?)? = null,
    /** A sentence about the model on this phone; null when it is not one (phonemodel/). */
    private val onPhoneModelCommand: (suspend (String) -> String?)? = null,
    /** "turn on quick answers" / "keep my key facts on the phone" (2026-12-19): THIS PHONE's switches. */
    private val onConnectedHelpCommand: (suspend (com.jarvis.client.localai.ConnectedHelpCommand.Asked) -> String?)? = null,
    /**
     * Hearing the owner on THIS phone while the PC is off (2026-12-14,
     * `offline/speech`). Null: a clip with the PC away fails as before.
     * Only the talk button on an unlocked phone ever reaches it
     * ([com.jarvis.client.offline.speech.PhoneSpeechRules]).
     */
    private val phoneHearing: com.jarvis.client.offline.speech.PhoneHearing? = null,
    /**
     * Atlas Live is on on this phone (voice.LiveRules): another voice over a
     * reply pauses it or LOWERS it, as [bargeStyle] says, and talking over the
     * first three seconds counts too.
     */
    private val liveOn: () -> Boolean = { false },
    /**
     * "When you talk over Atlas in Live" on this phone ([LiveRules.BARGE_STYLE]):
     * "pause" (the default, the owner's answer of 2026-12-13) or "lower".
     * Read at each onset, so a change applies to the very next interruption.
     */
    private val bargeStyle: () -> String = { LiveRules.BARGE_PAUSE },
    /**
     * An approval card is on this phone's screen now: no tap buttons after
     * a Live answer while it is (LiveRules.chips).
     */
    private val cardShown: () -> Boolean = { false },
    /**
     * A reply that was about Atlas Live and not a question to answer:
     * "let's talk" started or was refused, the owner said "that's all", a
     * clip too short, a pause, "move it here?" (LiveRules.reply). The
     * runtime acts on it; nothing here speaks it.
     */
    private val onLive: (Heard) -> Unit = {},
    /** A Live answer made its first sound ("Heard you - thinking" goes). */
    private val onLiveSound: () -> Unit = {},
    /** A Live answer was side talk: never spoken, "(not for Atlas)" shown. */
    private val onLiveSideTalk: () -> Unit = {},
    /**
     * Slow Live answers (the owner's pick of 2026-12-26, [LiveErrands.slowStep]):
     * the PC's `slow` choice and seconds, how many errands are working now, and
     * the move itself - the runtime asks the same question as an errand
     * (`quiet`: "I'll keep working on it in the background" was already said).
     */
    private val liveSlow: () -> LiveErrands.Slow = { LiveErrands.Slow() },
    private val liveErrandsWorking: () -> Int = { 0 },
    private val onLiveSlowMove: (question: String, quiet: Boolean) -> Unit = { _, _ -> },
    /**
     * Sends a turn and returns the reply, or null if it could not be sent.
     * `onRoute` is called once with the answer's `X-Jarvis-Route` header (or
     * null) before any words; `onStatus` with each `: jarvis-status` word
     * (a card is waiting, and how it ended - [CardVoice]); `onDelta`, zero
     * or more times, with the reply accumulated so far as it streams in -
     * see [ChatSession.send]'s own doc for why these are call-local
     * callbacks and not subscriptions to a shared flow.
     */
    private val chat: suspend (
        String,
        /** Said in Atlas Live: `live: true` on the message (ChatHistory.messages). */
        Boolean,
        /** Nobody checked who spoke (Live with no trained voice). */
        Boolean,
        onRoute: (String?) -> Unit,
        onStatus: (String) -> Unit,
        onDelta: (String) -> Unit,
    ) -> String?,
) {

    enum class Phase {
        /** Nothing happening. */
        OFF,

        /** The microphone is open and the owner is speaking. */
        CAPTURING,

        /**
         * Sent; the PC has the clip and is working on it - finding the speech,
         * checking the voice on the surfaces that check it, and making the
         * words. Not every clip is checked: since 2026-11-02 the phone's mic
         * press is not (the owner's request), while "hey Atlas" and Atlas
         * Live still are. So this phase is drawn with
         * [com.jarvis.client.MicWords.WAITING], which claims no check, never
         * with the old "Checking it's you…".
         */
        VERIFYING,

        /** The transcript is with the model. */
        THINKING,

        /** Atlas is speaking the answer back. */
        SPEAKING,
    }

    val recorder = Recorder(context)
    val speaker = Speaker(context)

    private val _voiceNow = MutableStateFlow(VoiceNow.Source.NONE)

    /**
     * Which voice the last reply on this phone was really spoken in: the PC's
     * (`/api/voice/say`), or this phone's own offline voice when the PC had no
     * engine, or nothing yet. The Live screen drew it until 2026-11-02, so "the
     * voice did not change" could be seen for what it is - a voice the PC is
     * not using, or a PC with no voice at all - instead of looking like Live
     * ignoring the setting (the owner's report of 2026-10-28; the rules are in
     * [VoiceNow]). The owner then removed that line with the microphone line;
     * this value is still recorded, and nothing draws it today.
     */
    val voiceNow: StateFlow<VoiceNow.Source> = _voiceNow.asStateFlow()

    private val turnModel: TurnModel? by lazy {
        runCatching {
            OrtTurnModel.load(context.assets.open("turn/${OrtTurnModel.FILE}").use { it.readBytes() })
        }.getOrNull()
    }

    private val _phase = MutableStateFlow(Phase.OFF)
    val phase: StateFlow<Phase> = _phase.asStateFlow()

    private val _micLevel = MutableStateFlow<Float?>(null)

    /** Raw per-buffer RMS while capturing. The face owns the envelope. */
    val micLevel: StateFlow<Float?> = _micLevel.asStateFlow()

    private val _status = MutableStateFlow(VoiceStatus(available = false))

    /** What the desktop says the voice path can do. Refusing defaults. */
    val status: StateFlow<VoiceStatus> = _status.asStateFlow()

    private val _strict = MutableStateFlow(VoiceStrict.View())

    /**
     * The stricter voice check, from the same `/api/voice/status` read as
     * [status]: very strict or balanced, private answers, training in
     * rounds, the repeat numbers. An older PC's defaults: none of it.
     */
    val strict: StateFlow<VoiceStrict.View> = _strict.asStateFlow()

    private val _answered = MutableStateFlow(false)

    /**
     * Whether `/api/voice/status` has ever actually answered.
     *
     * Kept apart from [status] because the refusing defaults make an
     * unreachable desktop indistinguishable from one that has everything
     * switched off — and for the wake word those two must never be shown the
     * same way. See [WakeWord].
     */
    val answered: StateFlow<Boolean> = _answered.asStateFlow()

    /** The wake word as three states, which is what the UI should read. */
    val wakeWord: StateFlow<WakeWord> = combine(_answered, _status) { a, s ->
        WakeWord.of(a, s)
    }.stateIn(scope, SharingStarted.Eagerly, WakeWord.UNKNOWN)

    private val heardLine =
        HeardLine(scope, _phase.map { it == Phase.OFF }, { SystemClock.elapsedRealtime() })

    /** What the desktop heard, shown so a mis-hearing is visible rather than acted on silently. */
    val transcript: StateFlow<String?> = heardLine.text

    private val _notice = MutableStateFlow<String?>(null)
    val notice: StateFlow<String?> = _notice.asStateFlow()

    private val _speakingText = MutableStateFlow<String?>(null)

    /**
     * The sentence being spoken right now, or null. Read by the barge-in
     * listener ([BargeIn.decide]): while Atlas itself says "stop", its own
     * voice from the speaker must not count as the owner's stop word.
     */
    val speakingText: StateFlow<String?> = _speakingText.asStateFlow()

    private val recentSpeech = RecentSpeech()

    /**
     * The last Atlas Live answer's timing line on this phone ([LiveTiming]):
     * numbers only, null until a Live answer has made a sound (2026-12-19).
     */
    private val _liveTiming = MutableStateFlow<String?>(null)
    val liveTiming: StateFlow<String?> = _liveTiming.asStateFlow()

    private val _liveChips = MutableStateFlow<List<String>>(emptyList())

    /**
     * Atlas Live's tap buttons after a spoken answer that ended with a
     * question (LiveRules.chips) - each is sent as the owner's TYPED words.
     * Empty otherwise, and never while a card is on screen.
     */
    val liveChips: StateFlow<List<String>> = _liveChips.asStateFlow()

    fun clearLiveChips() {
        _liveChips.value = emptyList()
    }

    // -- The voice flow (VoiceFlow.kt; docs/JARVIS-API.md section 17) --------

    /** Interrupting by talking: pause first, decide second. */
    private val interrupt = InterruptFlow()

    /** "One moment.", once per spoken question. */
    private val moment = MomentFlow()

    /**
     * What the PC's `flow` block allows, from the last status read - nothing
     * until it says (an older PC must never be sent a barge-in clip).
     */
    @Volatile private var flow: FlowStatus = FlowStatus()

    /** The "One moment." clip and its key (`flow.moment.key`); only its own key may play it. */
    private val momentClip = MomentClip()

    /** "One moment." while it plays: the reply waits for it, never plays over it. */
    @Volatile private var momentJob: Job? = null

    /** Carries on after [VoiceFlow.WAIT_MAX_MS] paused with no answer from the PC. */
    @Volatile private var pauseTimer: Job? = null

    /** Numbers the clips heard over a reply. */
    private val bargeSeq = java.util.concurrent.atomic.AtomicLong(0)

    private val heardSound: ShortArray by lazy { HeardSound.samples() }

    /** The whole of the last spoken question's answer (Atlas Live's tap buttons). */
    @Volatile private var lastAnswer: String = ""

    /** The last sentence of this turn's answer that started playing (not the fixed private line). */
    @Volatile private var lastPlayed: String? = null

    /**
     * Keep listening after a question (section 17, 5): the answer just spoken
     * ended with a question, and was not cut off. The hands-free listener
     * then records the owner's reply without waiting for "hey Atlas" - the
     * PC opened the same window when it made that sentence's sound, and the
     * owner check still runs on the clip.
     */
    fun askedBack(): Boolean = flow.available && flow.afterQuestion && current?.silenced == false &&
        VoiceFlow.endsWithQuestion(lastPlayed)

    /**
     * "I heard you": the owner's turn has just been cut (the talk button let
     * go, or the end of a "hey Atlas" sentence). A tiny sound of the phone's
     * own; it records and sends nothing. Silent when the owner switched it
     * off ([heardSoundOn]); nothing else about the turn changes.
     */
    fun heardYou() {
        if (!heardSoundOn()) return
        speaker.playTone(heardSound, HeardSound.RATE)
    }

    /**
     * Half a second of speech heard over the reply (the barge-in listener's
     * [SpeechRun]). When the reply may be interrupted - it has been playing
     * for [VoiceFlow.GRACE_MS], the PC can tell the owner's voice, the link
     * is live, and "stop" was not already said - it is PAUSED here and the
     * clip's number returned: the listener then sends about two seconds of
     * that speech to [judgeBargeIn]. Null: nothing paused, send nothing.
     */
    fun bargeOnset(): Long? {
        if (_queueRecording.value) return null
        val turn = current ?: return null
        val allowed = flow.bargeInUsable && linkBlocker() == null && !turn.silenced &&
            _phase.value == Phase.SPEAKING
        val id = bargeSeq.incrementAndGet()
        val grace = if (liveOn()) 0L else VoiceFlow.GRACE_MS
        if (interrupt.onset(SystemClock.elapsedRealtime(), id, allowed, grace) != VoiceFlow.Action.PAUSE) return null
        pauseSpeaking()
        return id
    }

    /**
     * Asks the PC about clip [id] (`source=barge_in`: "should Atlas stop?",
     * never transcribed) and acts on the answer: the owner's voice or "stop"
     * silences the reply for good ([stopSpeaking] - a sentence made ahead is
     * dropped with it); anything else, and no answer, carries on. Held, not
     * sent, on a stale link (rule 4) - the reply then carries on after the
     * wait.
     */
    suspend fun judgeBargeIn(id: Long, wav: ByteArray) {
        val verdict = if (linkBlocker() != null || !flow.bargeInUsable) {
            BargeVerdict(stop = false, available = true, why = "held")
        } else {
            api.bargeIn(wav)
        }
        // The PC cannot tell the owner's voice now: no more clips until its
        // status says otherwise.
        if (!verdict.available) flow = flow.copy(bargeIn = flow.bargeIn.copy(available = false))
        act(interrupt.verdict(id, verdict.stop))
    }

    private fun pauseSpeaking() {
        // Atlas Live: paused at once, or only lowered under "Lower its voice
        // first" (LiveRules.barge) - it stops for good only if the PC says the
        // voice was the owner's, and carries on otherwise.
        if (liveOn() && LiveRules.barge("onset", bargeStyle()) == "duck") speaker.duck(true) else speaker.pause()
        pauseTimer?.cancel()
        pauseTimer = scope.launch {
            delay(VoiceFlow.WAIT_MAX_MS)
            act(interrupt.tick(SystemClock.elapsedRealtime()))
        }
    }

    private fun act(action: VoiceFlow.Action) {
        when (action) {
            VoiceFlow.Action.PAUSE -> pauseSpeaking()
            VoiceFlow.Action.RESUME -> {
                pauseTimer?.cancel()
                speaker.duck(false)
                speaker.resume()
            }
            // Only the PC's answer to a barge-in clip says STOP: the owner's voice.
            VoiceFlow.Action.STOP -> {
                current?.takeIf { !it.silenced }?.cutByOwner = true
                stopSpeaking()
            }
            VoiceFlow.Action.NONE -> Unit
        }
    }

    /**
     * A `step` event said a tool is starting (JarvisRuntime). During a
     * spoken question, before the reply has made a sound, "One moment." is
     * played - once per question, only with this phone's switch on and a
     * clip from the PC. The reply waits for it to end ([playClip]).
     */
    fun toolStarted() {
        val turn = current ?: return
        if (turn.silenced) return
        val now = _phase.value
        if (now != Phase.THINKING && now != Phase.SPEAKING) return
        val f = flow
        // Only the bytes made for the voice the PC is speaking in NOW may
        // play: a clip fetched before the owner changed the speaker is the
        // old voice, and this phone used to play it anyway (2026-11-01).
        val clip = momentClip.playable(f.moment.key, f.momentUsable)
        if (!moment.toolStarted(oneMoment() && f.momentUsable, clip != null) || clip == null) return
        momentJob = scope.launch { speaker.play(clip) }
    }

    /**
     * Fetches the "One moment." clip when the PC's key for it changed, and
     * drops the held one first: a failed, empty or 503 answer then leaves
     * SILENCE, never yesterday's voice. [force] (a spoken turn is starting)
     * fetches even when `flow.moment.ready` is false - the route makes the
     * clip - so the voice the owner has just chosen is heard in this turn.
     */
    private suspend fun refreshMoment(force: Boolean = false) {
        val f = flow
        val key = f.moment.key
        if (!f.momentWanted) {
            momentClip.clear()
            return
        }
        if (!momentClip.missing(key)) return
        // Bytes held for another key, or none: never playable. Drop them
        // before the wait below, so nothing can use them meanwhile.
        momentClip.clear()
        if (!force && !f.moment.ready) return
        val got = (api.voiceMoment() as? ApiResult.Ok)?.value
        momentClip.store(key, got, flow.moment.key)
    }

    /**
     * The `flow` block again, quietly: only this class's own copy changes.
     *
     * Called when a spoken turn starts - push-to-talk, "hey Atlas" and
     * Atlas Live alike ([deliverLiveClip]) - so the clip belongs to the voice
     * the PC is using for THAT turn. Live used to skip this, which is how a
     * clip fetched before the owner changed the voice kept playing.
     */
    private suspend fun refreshFlow() {
        flow = (api.voiceStatus() as? ApiResult.Ok)?.value?.flow ?: FlowStatus()
        refreshMoment(force = true)
        // The PC makes a new voice's clip in about a second. One retry, once,
        // while this turn still has no clip for the current key - never a
        // loop, and silence (not the old voice) if it still does not arrive.
        // A clip that is held but not yet `ready` is already the right voice,
        // so it is not fetched again.
        if (momentClip.missing(flow.moment.key) && flow.momentWanted) {
            delay(MOMENT_RETRY_MS)
            if (momentClip.missing(flow.moment.key)) refreshMoment(force = true)
        }
    }

    /**
     * Every sentence Atlas is saying now or said in the last few seconds
     * ([RecentSpeech.WINDOW_MS]). Read by the barge-in listener alongside
     * [speakingText]: the stop head fires after the quiet that follows a
     * word, when Atlas may already be on its next sentence, so "is the
     * current sentence saying stop" alone missed its own voice.
     */
    fun recentlySpoken(): List<String> = recentSpeech.texts(SystemClock.elapsedRealtime())

    /**
     * Silences the reply being spoken - and nothing else. The turn carries
     * on (the answer still arrives on screen); only the voice stops, for the
     * rest of this turn. The one thing the stop word may do.
     *
     * Also the silence a mic press asks for when it barges in ([MicPress.Mode.STOP],
     * the owner's setting of 2026-11-13): that caller then ALSO cancels the old
     * turn, because the press is a new question rather than a "stop" over an
     * answer still worth finishing. One function either way, so the two cannot
     * drift into different ideas of "silent".
     *
     * "For the rest of this turn" is held by the turn's own
     * [Turn.silenced], not only by the speaker's stop flag. Before, the
     * later sentences still went to the PC's say route one by one (the PC
     * made audio nobody would hear), and when the PC had no voice the
     * phone's own voice refused them - which was then reported as "No
     * offline voice on this phone", a false notice.
     */
    fun stopSpeaking() {
        // Where the owner cut the answer off - the sentence playing now, or
        // the last one heard - goes with the next question (section 17, 6).
        // Only while it was being spoken, and only the first time.
        if (current?.silenced == false && _phase.value == Phase.SPEAKING && flow.available && flow.cutOff) {
            (_speakingText.value ?: lastPlayed)?.let(onCutOff)
        }
        current?.silenced = true
        interrupt.replyEnded()
        moment.stopped()
        pauseTimer?.cancel()
        speaker.stop()
        _speakingText.value = null
    }

    /**
     * "Hey Atlas" said over a reply: the old turn ends NOW, so the new
     * sentence can be sent at once - the way the desktop aborts its old
     * stream when it is interrupted.
     *
     * Before, the listener stopped the voice and then waited for the whole
     * old answer to finish arriving from the model (tens of seconds for a
     * long one) with the face stuck on "speaking", and only then sent what
     * the owner had just said. Now the old turn's speech is stopped and its
     * job cancelled - which cancels its chat stream, and with it the HTTP
     * call (see `ChatSession.send`'s `closer`) - and its own `finally` puts
     * the phase back to OFF as it unwinds. The cut-off answer stays on screen
     * as far as it got; it is not added to the conversation, as any
     * interrupted answer is not.
     *
     * Not suspending, on purpose: the listener calls this and goes straight
     * on recording the owner's next words, and the microphone's buffer holds
     * well under a second - waiting here for the old turn to unwind could
     * lose the start of the sentence. [deliverWakeClip] waits for it instead,
     * when the new clip is ready to go.
     *
     * Nothing is approved, sent or decided here: the new sentence still goes
     * through every check the desktop makes on any "hey Atlas".
     */
    fun interruptForWake() {
        stopSpeaking()
        val running = job ?: return
        interrupted = running
        running.cancel()
    }

    /** The turn [interruptForWake] cancelled, until [deliverWakeClip] has waited for it. */
    @Volatile private var interrupted: Job? = null

    private var job: Job? = null

    /**
     * The job [cancel] just tore down, if it has not actually finished
     * unwinding yet - see [begin]'s own use of it.
     *
     * `job` itself is nulled out synchronously in [cancel], with no `join`,
     * so a re-tap landing right after a cancel sees `job == null` and sails
     * straight through the "still finishing" guard in [begin] - correctly,
     * for the state THAT guard is about (button-vs-button double taps), but
     * `job` going null is not evidence the old turn's hardware is free.
     * `Recorder.record`'s read loop blocks on `AudioRecord.read` between
     * checks of its stop flag, so `job.cancel()` (a cooperative request) does
     * not interrupt an in-flight read - the old `AudioRecord` is not
     * `release()`d until that read returns and the loop notices the flag.
     * Rapid slide-to-cancel-then-retap could race a brand new `AudioRecord`
     * against a hardware handle the platform had not freed yet.
     */
    private var releasing: Job? = null

    /**
     * One turn's identity and its own stop flag.
     *
     * Both used to be shared across turns, and both went wrong on a
     * slip-and-re-press - release the button, press again ~150 ms later:
     *
     * - The stop flag was one instance-wide `releaseRequested`, and [begin]
     *   reset it to false for the new turn. `Recorder.record`'s read loop has no
     *   suspension point, so cancelling the old turn's job cannot interrupt it;
     *   that flag was the only thing that could stop it, and the new turn had
     *   just un-set it. The old microphone stayed open to its 30-second cap.
     * - The phase was written by whichever turn happened to finish last. When
     *   the old loop finally unwound, its `finally` stamped OFF over the NEW
     *   turn's CAPTURING: the face went idle and the button un-armed while the
     *   microphone was still live, and nothing on screen said so.
     *
     * A turn now only ever writes the shared phase while it IS [current] - the
     * same guard `cancel`'s `invokeOnCompletion` already had - and reads its own
     * flag, which nobody else can clear.
     */
    private class Turn {
        @Volatile var releaseRequested = false

        /**
         * The talk button said the finger is STILL DOWN (the owner's report,
         * 2026-11-06: "I'm holding down the mic manual button and ... it keeps
         * cutting me off ... even when I'm still speaking"). Set by
         * [holdStarted] about 400 ms into a press, and never cleared: the
         * capture loop reads it to keep a pause from ending a held sentence
         * ([HoldEndRule]).
         *
         * Only the talk button sets it. "hey Atlas", Atlas Live and
         * handsfree build their own `TurnEnd` in their own services and never
         * come through [begin], so their pause-based end is untouched - there
         * is no held button on any of those paths.
         */
        @Volatile var holdStarted = false

        /** "Stop" was said: nothing more of this turn's reply is spoken. See [stopSpeaking]. */
        @Volatile var silenced = false

        /** The owner's voice stopped this reply (a barge-in the PC confirmed). */
        @Volatile var cutByOwner = false

        /** Where this Live answer's seconds went, on this phone (LiveTiming). */
        @Volatile var timing: LiveTiming? = null

        /** Said in Atlas Live, and what was asked (a second thought joins it: LiveRules.fold). */
        @Volatile var live = false
        @Volatile var question = ""

        /** The PC's fixed "I couldn't answer" line for this Live turn ("" = switch off). */
        @Volatile var failSay = ""

        /** The answer to this turn's question did not come (stopped or failed). */
        @Volatile var replyMissing = false

        /** A queued clip that was slid away: nothing of it is sent. */
        @Volatile var discarded = false

        /** The reply has made a sound: a second thought no longer joins the question. */
        @Volatile var sounded = false

        /** Nobody checked who spoke (Live with no trained voice). */
        @Volatile var unverified = false

        /** Slow Live answers: "Should I keep working on it in the background?" was asked. */
        @Volatile var slowOffered = false

        /**
         * This question came from the phone's own talk button - the mic press,
         * not "hey Atlas" and not Atlas Live. Set by [deliver] from the
         * request's `source`; only the talk button can ever be true.
         */
        @Volatile var talkButton = false

        /**
         * The phone was UNLOCKED at the moment the owner pressed the mic. Read
         * ONCE, at the press ([begin]), and never re-read: the owner's own
         * instruction of 2026-11-05. An answer that arrives after the phone
         * locks still counts as asked on an unlocked phone.
         */
        @Volatile var unlockedAtPress = false
    }

    private var current: Turn? = null

    /** The queued clip being recorded, beside whatever turn is running. */
    @Volatile private var queueTurn: Turn? = null

    private val _queueRecording = MutableStateFlow(false)

    /** The microphone is open for a queued message ([beginQueued]). */
    val queueRecording: StateFlow<Boolean> = _queueRecording.asStateFlow()

    /** Queued clips are sent to the PC one at a time, in the order spoken. */
    private val queueLock = Mutex()

    // The guard the [Turn] doc above promises ("a turn now only ever writes
    // the shared phase while it IS current"), actually applied to every
    // write rather than to one.
    //
    // Only `begin`'s `finally` carried it. Everything in `deliver` and
    // `speakStreamed` wrote `_phase`/`_notice`/the transcript unconditionally,
    // and those run on Dispatchers.Default with long stretches that have no
    // suspension point - so `Job.cancel()` cannot interrupt them. A turn
    // whose `api.utterance` had already returned would run on while the owner
    // slid to cancel and pressed again, then stamp its own OFF and its own
    // "that wasn't you" notice over the NEW turn: button un-armed, face idle,
    // stale notice on screen, and the microphone recording for the turn that
    // is actually live. Verbatim the failure the doc says was eliminated.
    private fun setPhase(t: Turn, phase: Phase) {
        if (current === t) _phase.value = phase
    }

    private fun setNotice(t: Turn, text: String?) {
        if (current === t) _notice.value = text
    }

    private fun setTranscript(t: Turn, text: String?) {
        if (current === t) heardLine.show(text)
    }

    private fun setMicLevel(t: Turn, level: Float?) {
        if (current === t) _micLevel.value = level
    }

    /** Call before offering the button. Never assumes; a failure leaves it hidden. */
    suspend fun refreshStatus() {
        // One read, two halves: the talk button's status as before, and the
        // stricter voice check (VoiceStrict), read field by field so that
        // nothing in it can hide the talk button.
        when (val r = api.voiceStatusRead()) {
            is ApiResult.Ok -> {
                _status.value = r.value.first
                _strict.value = r.value.second
                _answered.value = true
                flow = r.value.first.flow
                runCatching { onStatusAnswered?.invoke(r.value.first) }
                refreshMoment()
            }
            is ApiResult.Failed -> {
                _status.value = VoiceStatus(available = false)
                _strict.value = VoiceStrict.View()
                _answered.value = false
                flow = FlowStatus()
            }
        }
    }

    /**
     * Turns the desktop's wake word off, or asks for it to be turned on, then
     * asks what actually happened.
     *
     * The re-read is not belt and braces. Turning it ON raises an approval
     * card on the desktop (`change_own_config`) and changes nothing until the
     * card is approved, so a 200 means "a card is up", never "it is on".
     * Turning it OFF is immediate. Either way the response is discarded and
     * [refreshStatus] decides - a switch flipped on the strength of the reply
     * would show "off" over a microphone that is still open, or "on" over a
     * card nobody has approved.
     *
     * Turning it ON is held while the link is stale or down, like every
     * other request that raises a card (rule 4); nothing is sent then.
     * Turning it OFF always goes.
     *
     * @return null when the desktop now says what was asked for, or a sentence
     *   to show the owner (including "approve the card").
     */
    suspend fun setWakeWord(enabled: Boolean): String? {
        WakeRules.requestBlocker(enabled, linkBlocker())?.let { return it }
        val sent = api.setWakeWord(enabled)
        refreshStatus()
        if (!_answered.value) {
            return if (sent is ApiResult.Failed) {
                "Could not reach the desktop to change that."
            } else {
                "The change was sent, but the desktop did not say what it is doing now."
            }
        }
        val now = _status.value
        return WakeRules.afterRequest(enabled, now.wakeWordOn, now.listening.wakeWordPending)
    }

    /**
     * One clip the wake-word listener already recorded ([com.jarvis.client.service.WakeWordService]),
     * sent as `source=wake_word` and taken through the same path as a
     * push-to-talk turn from VERIFYING on: the desktop checks the phrase and
     * the voice, transcribes, and the answer is spoken.
     *
     * Returns the desktop's verdict once the whole turn is over (spoken, or
     * refused), so the listener does not hear Atlas's own reply as a new
     * wake word. Null when it was not sent: a push-to-talk turn is running,
     * or the desktop could not be reached.
     */
    suspend fun deliverWakeClip(wav: ByteArray, waitedMs: Long? = null): Heard? {
        // A turn "hey Atlas" just cut off may still be unwinding. It has
        // been cancelled, so this is short; without it the guards below
        // could see it half-finished and drop the owner's new sentence.
        interrupted?.let { old ->
            old.join()
            if (interrupted === old) interrupted = null
        }
        // Atlas Live owns the microphone, even between its turns: a wake clip
        // here would be a second recording beside it, and a training take would
        // pick up whatever either of them is playing (2026-10-24).
        if (liveOn()) return null
        val previous = job
        if (previous != null && !previous.isCompleted) return null
        if (_phase.value != Phase.OFF) return null
        val turn = Turn()
        current = turn
        // Normally already stopped when "hey Atlas" was heard; this is
        // the turn itself starting.
        turnStarting()
        _notice.value = null
        heardLine.clear()
        var verdict: Heard? = null
        val running = scope.launch {
            try {
                verdict = deliver(turn, wav, JarvisApi.SOURCE_WAKE_WORD, waitedMs)
            } finally {
                if (current === turn) {
                    _micLevel.value = null
                    if (_phase.value != Phase.OFF) _phase.value = Phase.OFF
                }
            }
        }
        job = running
        running.join()
        return verdict
    }

    /**
     * One Atlas Live clip (`source=live`), sent by the Live listener
     * (service/LiveService.kt). The PC checks the voice before any words
     * exist, as for every clip. Anything but the owner's question goes to
     * [onLive]; the owner's question is answered and spoken. Returns once it
     * has STARTED (not when the answer ends), so the listener keeps
     * listening: a second thought said before Atlas makes a sound joins the
     * question ([LiveRules.fold]); a new question after it replaces the old
     * answer. Null when it could not be sent.
     */
    suspend fun deliverLiveClip(wav: ByteArray, waitedMs: Long? = null): Heard? {
        // A Live question is a spoken turn too: read the flow and fetch the
        // "One moment." clip for the voice the PC uses NOW. Live used to keep
        // whatever a screen last read, so a voice changed on the PC still
        // played the old clip (the owner's report, 2026-11-01).
        scope.launch { runCatching { refreshFlow() } }
        val clipAt = SystemClock.elapsedRealtime()
        val result = api.utterance(wav, JarvisApi.SOURCE_LIVE, waitedMs)
        val heard = (result as? ApiResult.Ok)?.value
        if (heard == null) {
            liveClipNotSent()
            return null
        }
        val heardAt = SystemClock.elapsedRealtime()
        if (LiveRules.reply(heard.liveIn()).action != LiveRules.Action.ANSWER) {
            onLive(heard)
            return heard
        }
        var text = heard.text.trim()
        val old = current
        val running = job
        if (running != null && !running.isCompleted && old != null && old.live && !old.sounded &&
            old.slowOffered
        ) {
            // The owner's answer to "Should I keep working on it in the background?"
            when (LiveErrands.slowReply(text)) {
                "move" -> {
                    liveSlowMove(old, running, quiet = false)
                    return heard
                }
                "wait" -> {
                    scope.launch { runCatching { sayLine(LiveErrands.SAY.getValue("slow_wait")) } }
                    return heard
                }
            }
        }
        if (running != null && !running.isCompleted) {
            if (old != null && old.live && !old.sounded) text = LiveRules.fold(old.question, text, false)
            stopSpeaking()
            running.cancel()
            running.join()
        }
        _liveChips.value = emptyList()
        val turn = Turn().also {
            it.live = true
            it.failSay = heard.liveFailSay
            it.timing = LiveTiming(waitedMs = waitedMs, clipAt = clipAt, heardAt = heardAt)
        }
        current = turn
        _notice.value = null
        heardLine.clear()
        val launched = scope.launch {
            try {
                answer(turn, heard, text)
            } finally {
                if (current === turn) {
                    _micLevel.value = null
                    if (_phase.value != Phase.OFF) _phase.value = Phase.OFF
                }
            }
        }
        job = launched
        watchSlowAnswer(turn, launched)
        return heard
    }

    /**
     * Slow Live answers (2026-12-26; [LiveErrands.slowStep]): after the PC's
     * seconds with no words of the answer yet, "ask" asks once and "hand_off"
     * moves it. A card on screen is not slowness - the answer is waiting on the
     * owner - so it is looked at again after the card. "said" never acts.
     */
    private fun watchSlowAnswer(turn: Turn, running: Job) {
        scope.launch {
            delay(liveSlow().seconds * 1000L)
            while (running.isActive && current === turn) {
                val slow = liveSlow()
                val card = cardShown()
                val step = LiveErrands.slowStep(
                    slow.choice,
                    slow.seconds.toDouble(),
                    wordsCame = turn.sounded || turn.timing?.wordsAt != null,
                    offered = turn.slowOffered,
                    cardShown = card,
                    working = liveErrandsWorking(),
                    unverified = turn.unverified,
                )
                when (step) {
                    "ask" -> {
                        turn.slowOffered = true
                        runCatching { sayLine(LiveErrands.SAY.getValue("slow_ask")) }
                        return@launch
                    }
                    "hand_off" -> {
                        liveSlowMove(turn, running, quiet = true)
                        runCatching { sayLine(LiveErrands.SAY.getValue("slow_moved")) }
                        return@launch
                    }
                    else -> if (!card) return@launch
                }
                delay(slow.seconds * 1000L)
            }
        }
    }

    /** Lets go of the slow answer [running] and asks the same question as an errand. */
    private fun liveSlowMove(turn: Turn, running: Job, quiet: Boolean) {
        val question = turn.question.trim()
        if (question.isEmpty() || current !== turn || !running.isActive) return
        turn.slowOffered = false
        turn.failSay = ""
        running.cancel()
        onLiveSlowMove(question, quiet)
    }

    private var notSentSaidAt: Long? = null

    /**
     * A Live sentence never reached the PC: say so, in this phone's own voice
     * (the PC's cannot be relied on), and on the screen. Not over an answer
     * that is being spoken - the notice alone then.
     */
    private suspend fun liveClipNotSent() {
        if (!liveOn()) return
        _notice.value = LiveRules.NOT_SENT_SAID
        val now = SystemClock.elapsedRealtime()
        if (_phase.value == Phase.SPEAKING || lineSpeaking || !LiveRules.sayNotSent(now, notSentSaidAt)) return
        notSentSaidAt = now
        runCatching { sayOnDevice(LiveRules.NOT_SENT_SAID) }
    }

    /**
     * "Start working early" (2026-12-14): send the PC a DRAFT of the Live clip
     * while the phone waits to be sure the owner has finished. Nothing comes
     * back to use - the PC answers with no words - and nothing here changes
     * the turn: the real clip still goes through [deliverLiveClip]. A failure
     * costs only the time the draft would have saved.
     */
    suspend fun sendLiveDraft(wav: ByteArray) {
        runCatching { api.utterance(wav, JarvisApi.SOURCE_LIVE_DRAFT) }
    }

    /** Atlas is making a sound the Live microphone can hear right now ([LiveEcho]). */
    val audible: Boolean
        get() {
            val turn = current
            return LiveEcho.audible(
                speakingPhase = _phase.value == Phase.SPEAKING,
                replySounded = turn?.sounded == true,
                replySilenced = turn?.silenced == true,
                lineSpeaking = lineSpeaking,
                momentPlaying = momentJob?.isActive == true,
            )
        }

    /**
     * For a Live window that starts while Atlas is making a sound: did the
     * OWNER's voice stop the reply that was sounding then? Always false for a
     * fixed line ("Okay, I'll wait.") - it cannot be interrupted by voice, so
     * what the microphone heard over it is Atlas.
     */
    fun ownerCutCheck(): () -> Boolean {
        val turn = current?.takeIf { !lineSpeaking && it.sounded && !it.silenced }
        return { turn?.cutByOwner == true }
    }

    /** A fixed line is being said ([sayLine]): the Live listener treats it like Atlas talking. */
    @Volatile var lineSpeaking: Boolean = false
        private set

    /**
     * One FIXED line of Atlas Live's ("I'm listening.", "Two minutes
     * left..."), in the PC's voice - or this phone's own offline voice when
     * the PC says it may. Never anything heard, and not a turn: nothing goes
     * to the model. Not over a reply that is being spoken: false then (the
     * caller may try again when it ends), true when it was said or tried.
     */
    suspend fun sayLine(text: String): Boolean {
        if (text.isBlank()) return true
        if (_phase.value == Phase.SPEAKING) return false
        if (_phase.value == Phase.OFF) speaker.arm()
        // The PC makes the sound first: nothing is heard yet, so the Live
        // microphone must not throw away what the owner says meanwhile.
        val said = api.say(text)
        if (_phase.value == Phase.SPEAKING) return false
        lineSpeaking = true
        try {
            playLine(text, said)
        } finally {
            lineSpeaking = false
        }
        return true
    }

    /**
     * A fixed line in this phone's own voice (the PC is out of reach). Marked as
     * a line being said, like [sayLine], so the Live microphone never sends
     * Atlas's own words back as the owner's (field test 2026-12-21: "Lost the
     * link." arrived in chat as a question).
     */
    suspend fun sayOnDevice(text: String) {
        // As in [sayLine]: a Stop left over from an earlier turn is not about this line.
        if (_phase.value == Phase.OFF) speaker.arm()
        lineSpeaking = true
        try {
            speaker.speakOnDevice(text)
        } finally {
            lineSpeaking = false
        }
    }

    /**
     * [sayLine], but the PC starts making the sound straight away while
     * [ready] runs (Atlas Live starting its microphone), so the line plays
     * as soon as Live is listening instead of one more PC round trip later.
     * Nothing is played when [ready] says no; false then. [onPlaying] runs
     * just before the sound starts (the wake timing log). Like [sayLine],
     * false too when a reply is being spoken.
     *
     * [lineSpeaking] goes up only once [ready] said yes and the sound is
     * made, exactly where [sayLine] raises it, so the Live microphone treats
     * both lines the same way.
     */
    suspend fun sayLineAfter(
        text: String,
        ready: suspend () -> Boolean,
        onPlaying: () -> Unit = {},
    ): Boolean {
        // On the session's own scope, so a Live start that is refused never
        // waits for a slow PC to finish making a sound nobody will hear.
        val sound = if (text.isBlank()) null else scope.async { api.say(text) }
        val ok = try {
            ready()
        } catch (e: Throwable) {
            sound?.cancel()
            throw e
        }
        if (!ok || sound == null) {
            sound?.cancel()
            return ok
        }
        if (_phase.value == Phase.SPEAKING) {
            sound.cancel()
            return false
        }
        if (_phase.value == Phase.OFF) speaker.arm()
        val said = sound.await()
        lineSpeaking = true
        try {
            onPlaying()
            playLine(text, said)
        } finally {
            sound.cancel()
            lineSpeaking = false
        }
        return true
    }

    private suspend fun playLine(text: String, said: ApiResult<SaidAloud>) {
        when (said) {
            is ApiResult.Ok -> when (val out = said.value) {
                is SaidAloud.Audio -> speaker.play(out.wav)
                is SaidAloud.NoEngine -> if (out.fallbackOk) runCatching { speaker.speakOnDevice(text) }
            }
            is ApiResult.Failed -> Unit
        }
    }

    /** Atlas Live: stop the answer being spoken and the one being written (End, a card). */
    fun endLiveTurn() {
        if (current?.live != true) return
        stopSpeaking()
        job?.cancel()
        _liveChips.value = emptyList()
    }

    /**
     * One clip for "Train my voice", through the same [recorder] the talk
     * button uses, so the PC gets exactly the format it checks every other
     * utterance in (16 kHz, 16-bit mono WAV, resampled here).
     *
     * Not a voice turn: nothing is sent, nothing is transcribed, and the
     * phase the face and the talk button read is left alone. Refused while a
     * voice turn holds the microphone, rather than fighting it for the
     * hardware. Capped at [VoiceTraining.MAX_SECONDS], the PC's own limit.
     */
    suspend fun recordTrainingClip(
        stopWhen: () -> Boolean,
        onLevel: (Float) -> Unit,
    ): VoiceTraining.Take {
        // Atlas Live keeps the microphone open between its turns too. A
        // second recorder beside it would hear Atlas's own answer, and that
        // voice would land in the clip sent for the voice print - four of the
        // training sentences start "Hey Atlas", so Live answers them
        // (2026-10-24).
        if (liveOn()) {
            return VoiceTraining.Take.Failed(LiveRules.SEEN.getValue("busy_mic") + ".")
        }
        if (_phase.value != Phase.OFF || job?.isCompleted == false) {
            return VoiceTraining.Take.Failed(
                "The talk button is using the microphone. Try again in a moment.",
            )
        }
        // A "Try it" clip playing would be recorded as the owner's voice.
        turnStarting()
        releasing?.join()
        // It stops by itself once the sentence has been said (field test
        // 2026-12-31: takes left to run to the 10 s cap added up to more than
        // one request may carry). Stop still works.
        val end = VoiceTraining.autoStop()
        return when (
            val r = recorder.record(
                maxSeconds = VoiceTraining.MAX_SECONDS,
                onLevel = onLevel,
                stopWhen = stopWhen,
                onBuffer = { buffer, n, _, _, rate ->
                    VoiceTraining.saidIt(end, Wav.rms(buffer, n), n.toFloat() / rate)
                },
            )
        ) {
            is Recorder.Result.Captured -> VoiceTraining.Take.Captured(r.wav, r.seconds)
            is Recorder.Result.Refused -> VoiceTraining.Take.Failed(
                if (r.why == Recorder.Failure.NoPermission) {
                    "Atlas needs the microphone for this. Tap Allow the microphone below."
                } else {
                    describe(r.why)
                },
                needsPermission = r.why == Recorder.Failure.NoPermission,
            )
        }
    }

    fun clearNotice() { _notice.value = null }

    /** Another message was sent, or another chat is on screen ([HeardLine]). */
    fun clearTranscript() = heardLine.clear()

    /** The app came back into sight ([HeardLine.returned]). */
    fun appReturned() = heardLine.returned()

    /**
     * "Try it" on the Voices screen: the PC says one fixed line in that
     * animal's voice as it is now ([JarvisApi.voiceAnimalTry]), and it plays
     * here - through the same [speaker] as every answer, so a face on screen
     * moves with it too. Only while nothing else is being heard or said: a
     * question in progress always wins, and a question that starts while it
     * plays stops it at once ([turnStarting]), so the microphone never hears
     * it. Changes nothing on the PC, so it is not held on a stale link.
     * [progress] is told when it starts playing; the words to show at the
     * end are returned, always (CustomVoices `TRY_*`, the desktop's words).
     */
    suspend fun tryAnimalVoice(
        face: String,
        name: String,
        progress: (String) -> Unit = {},
    ): String = soundFromPc(
        ask = { api.voiceAnimalTry(face) },
        busy = CustomVoices.TRY_BUSY,
        update = CustomVoices.TRY_UPDATE,
        playing = CustomVoices.tryPlaying(name),
        done = CustomVoices.tryDone(name),
        progress = progress,
    )

    /**
     * "Hear it" on the Voices screen (2026-09-29): the PC says one fixed line
     * in the built-in voice named [voice] ([JarvisApi.voiceSample]), and it
     * plays here, exactly as "Try it" does - never over a question, stopped
     * the moment one starts ([turnStarting]), and never while Atlas Live
     * has the microphone ([voiceBusy]). Changes nothing on the PC (the voice
     * Atlas uses stays as it is), so it is not held on a stale link. [label]
     * is the voice's own words on screen ("American (female) - Bella").
     */
    suspend fun hearVoiceSample(
        voice: String,
        label: String,
        progress: (String) -> Unit = {},
    ): String = soundFromPc(
        ask = { api.voiceSample(voice) },
        busy = CustomVoices.HEAR_BUSY,
        update = CustomVoices.HEAR_UPDATE,
        playing = CustomVoices.hearPlaying(label),
        done = CustomVoices.hearDone(label),
        progress = progress,
    )

    /**
     * The shared body of "Try it" and "Hear it": [ask] the PC for a sound,
     * then play it unless something else is being heard or said. Returns the
     * words to show at the end, always.
     */
    private suspend fun soundFromPc(
        ask: suspend () -> ApiResult<CustomVoices.Tried>,
        busy: String,
        update: String,
        playing: String,
        done: String,
        progress: (String) -> Unit,
    ): String {
        val seen = turnsStarted.get()
        // Another sample already sounding counts as busy too: a second one
        // opened a second AudioTrack over the first, and the first's end
        // cleared the flag that lets a talk-button press cut the second
        // (bug audit 2026-09-29).
        if (voiceBusy() || tryPlaying) return busy
        return when (val r = ask()) {
            is ApiResult.Ok -> when (val t = r.value) {
                is CustomVoices.Tried.Refused -> t.why
                is CustomVoices.Tried.Sound -> playTry(t.wav, seen, busy, playing, done, progress)
            }
            is ApiResult.Failed -> when (r.error) {
                com.jarvis.client.net.ApiError.NotFound -> update
                com.jarvis.client.net.ApiError.BadToken -> "The desktop refused this phone's pairing token."
                else -> "Could not reach your PC to play it."
            }
        }
    }

    /**
     * Plays a "Try it" or "Hear it" clip unless a turn began since [seen] or
     * one is running. [tryPlaying] is raised BEFORE that last look and
     * [turnStarting] bumps [turnsStarted] BEFORE it reads [tryPlaying], so
     * whichever comes second sees the other: either this refuses, or the
     * turn stops the clip ([tryCut] covers a stop that lands before
     * `arm()`, which would otherwise clear it).
     */
    private suspend fun playTry(
        wav: ByteArray,
        seen: Long,
        busy: String,
        playing: String,
        done: String,
        progress: (String) -> Unit,
    ): String {
        // Looked at again here: the PC's answer took time, and another sample
        // may have started meanwhile.
        if (tryPlaying) return busy
        tryCut = false
        tryPlaying = true
        try {
            if (turnsStarted.get() != seen || voiceBusy()) return busy
            speaker.arm()
            if (!tryCut) {
                progress(playing)
                speaker.play(wav)
            }
        } finally {
            tryPlaying = false
        }
        return if (tryCut) CustomVoices.TRY_STOPPED else done
    }

    /**
     * Talking, listening, answering or Atlas Live: what "Try it" and "Hear
     * it" must never play over. (Live keeps the microphone open between
     * turns, so a sample played then would go into the next question.)
     */
    private fun voiceBusy(): Boolean =
        _phase.value != Phase.OFF || job?.isCompleted == false || liveOn()

    /**
     * The same "nothing may play over this" answer, for the one caller outside
     * this class: reading a typed chat answer aloud (the owner's ask,
     * 2026-10-27). True while the microphone belongs to a voice turn, an
     * answer is being spoken, or Atlas Live is on - the phone never plays
     * the read-aloud clip over any of those (one speaker, one track).
     */
    fun speakerBusy(): Boolean = voiceBusy() || tryPlaying

    /**
     * A QUESTION is starting - not a sample being stopped. The read-aloud of a
     * typed answer, if one is playing, stops before the microphone opens: the
     * phone speaks one track at a time, and the clip would be recorded into
     * the question. [com.jarvis.client.JarvisRuntime] installs the stop at
     * startup, because the read lives there; a JVM test leaves it null.
     */
    @Volatile var onQuestionStarting: (() -> Unit)? = null

    /** Bumped by every turn that starts; see [playTry]. */
    private val turnsStarted = java.util.concurrent.atomic.AtomicLong(0)

    /** A "Try it" clip is (about to be) playing. */
    @Volatile private var tryPlaying = false

    /** A turn cut the "Try it" clip short. */
    @Volatile private var tryCut = false

    /**
     * A question is starting - the talk button, "hey Atlas" heard (called
     * by [com.jarvis.client.service.WakeWordService] the moment the phrase
     * is heard, before the rest is recorded), or Train my voice: a "Try it"
     * clip playing stops now, so the microphone does not hear it, and a
     * read-aloud of a typed answer stops too ([onQuestionStarting]). The one
     * speaker belongs to this question from here on.
     */
    fun turnStarting() {
        turnsStarted.incrementAndGet()
        // Before the "Try it" cut below: an ordinary turn has no clip, and a
        // read-aloud must still stop (the review's F1, 2026-10-27).
        onQuestionStarting?.invoke()
        cutTryClip()
    }

    /**
     * The Voices screen was left: a "Try it" or "Hear it" clip still playing
     * stops now instead of running on for its last few seconds over whatever
     * the owner went to (bug audit 2026-09-29). The same clip cut as
     * [turnStarting] - but NOT a question, so a read-aloud started on Home is
     * deliberately left alone ([onQuestionStarting] is not called here).
     */
    fun stopSamples() {
        turnsStarted.incrementAndGet()
        cutTryClip()
    }

    /** Cuts a "Try it"/"Hear it" clip that is playing. A turn also bumps [turnsStarted]. */
    private fun cutTryClip() {
        if (!tryPlaying) return
        tryCut = true
        speaker.stop()
    }

    /**
     * Opens the microphone.
     *
     * @param source `push_to_talk` or `wake_word`. The server refuses a
     *   wake-word capture while the wake word is switched off, and says so —
     *   which is why this is passed through rather than assumed.
     * @param unlockedAtPress the phone was unlocked at the moment of the press
     *   (`KeyguardManager.isDeviceLocked`, read by the caller THERE and never
     *   again). Only the talk button is a press at all, so only this path uses
     *   it; "hey Atlas" and Atlas Live pass nothing and it stays false.
     */
    fun begin(source: String = JarvisApi.SOURCE_PUSH_TO_TALK, unlockedAtPress: Boolean = false) {
        // Atlas Live has the microphone - even while it is closed for a
        // pause: the talk button does not open a second recorder beside it
        // (the Live audit, fit 3). The PC's own words, as on the PC.
        if (liveOn()) {
            _notice.value = LiveRules.SEEN.getValue("busy_mic") + "."
            return
        }
        val previous = job
        // The owner's three-way choice ([MicPress]) for a press while Atlas is
        // busy. Decided in this ONE pass that reads `previous`, so an
        // interrupt cannot race the "still finishing" answer below.
        when (MicPress.decide(
            mode = micPress(),
            turnRunning = previous != null && !previous.isCompleted,
            capturing = _phase.value == Phase.CAPTURING || _queueRecording.value,
            speaking = _phase.value == Phase.SPEAKING,
            chatBusy = chatBusy(),
        )) {
            MicPress.Press.NORMAL -> Unit
            MicPress.Press.QUEUE -> {
                beginQueued(source, unlockedAtPress)
                return
            }
            MicPress.Press.INTERRUPT -> {
                // Silence first, on this thread (the stop word's own function),
                // then drop the old turn the way [interruptForWake] does.
                stopSpeaking()
                previous?.cancel()
            }
            MicPress.Press.REFUSED -> {
                // Not silent: a press that does nothing says why.
                _notice.value = "Still finishing the last one."
                return
            }
        }
        // A fresh flag for this turn rather than resetting a shared one. The old
        // code cleared the instance-wide flag here, and after `cancel()` - which
        // sets `job = null`, so the guard above lets a new turn straight through
        // - the previous loop was often still running and reading that very
        // flag. Clearing it told a recorder that had already been asked to stop
        // to carry on. See [Turn].
        val turn = Turn()
        // The one fact captured at the press, carried on the turn it belongs
        // to and never re-read later (the owner's instruction of 2026-11-05).
        turn.unlockedAtPress = unlockedAtPress
        current = turn
        // A "Try it" clip playing stops before the microphone opens.
        turnStarting()
        _notice.value = null
        heardLine.clear()

        job = scope.launch {
            // Whatever escapes below — a throw from AudioTrack, a cancelled
            // HTTP call — the phase must not be left reading CAPTURING or
            // SPEAKING for ever, because the button and the face both render
            // from it.
            try {
            setPhase(turn, Phase.CAPTURING)
            // The comment above on `previous`/`job` already covers the
            // SOFTWARE half of a rapid cancel-then-retap - the new turn no
            // longer inherits the old one's stop flag. This is the HARDWARE
            // half: `job` going null in [cancel] is not the old `AudioRecord`
            // being released, only a request that it be. Waiting here, not
            // before launching this coroutine, is what lets the button react
            // instantly (CAPTURING above is already visible) while the
            // actual microphone open stays serialised behind whatever is
            // still unwinding - typically well under the time of one audio
            // buffer, per [releasing]'s own doc comment on why `read()`
            // cannot be interrupted any faster than that.
            releasing?.join()
            val captured = capture(turn) { setMicLevel(turn, it) }
            setMicLevel(turn, null)

            when (captured) {
                is Recorder.Result.Refused -> {
                    setPhase(turn, Phase.OFF)
                    setNotice(turn, describe(captured.why))
                }
                is Recorder.Result.Captured -> {
                    // The owner let go: a small "I heard you", and how long
                    // it had been quiet when the clip went (`waited_ms`).
                    heardYou()
                    val waited = runCatching {
                        VoiceFlow.trailingQuietMs(Wav.decode(captured.wav), Wav.rateOf(captured.wav))
                    }.getOrNull()
                    deliver(turn, captured.wav, source, waited)
                }
            }
            } finally {
                // Only if this turn is still the current one - the same guard
                // `cancel()`'s invokeOnCompletion carries, and for the same
                // reason. Unguarded, a turn unwinding late wrote OFF and a null
                // level over a turn that had already started, un-arming the
                // button and idling the face with the microphone open. Checking
                // the phase was not a substitute: the phase it found was the NEW
                // turn's CAPTURING, which is exactly the value it then destroyed.
                if (current === turn) {
                    _micLevel.value = null
                    if (_phase.value != Phase.OFF) _phase.value = Phase.OFF
                    onTurnEnded(turn.replyMissing)
                }
            }
        }
    }

    /** One held or tapped utterance, ended by release or a pause ([TurnEnd]). */
    private suspend fun capture(turn: Turn, onLevel: (Float) -> Unit): Recorder.Result {
        val maxSeconds = status.value.audioIn.maxSeconds.toFloat()
        val stTurn = status.value.turn
        val smartTurn = if (turnModel != null && TurnSettings.useModel(stTurn, true)) {
            SmartTurn(turnModel!!, TurnSettings.threshold(stTurn))
        } else {
            null
        }
        val turnEnd = TurnEnd(
            graceSeconds = 4.0f,
            askAfterSeconds = TurnSettings.askAfterSeconds(stTurn),
            maxPauseSeconds = if (smartTurn != null) {
                TurnSettings.maxPauseSeconds(stTurn)
            } else {
                TurnEnd.PAUSE_WITHOUT_MODEL
            },
            maxSeconds = maxSeconds,
            useModel = smartTurn != null,
        )
        return recorder.record(
            maxSeconds = maxSeconds,
            onLevel = onLevel,
            stopWhen = { turn.releaseRequested },
            onBuffer = { buf, n, samples, count, rate ->
                val seconds = n / rate.toFloat()
                val rms = Wav.rms(buf, n)
                val step = turnEnd.push(rms, seconds)
                // A HELD TALK BUTTON OUTRANKS THE PAUSE (the owner's
                // report, 2026-11-06: "I'm holding down the mic manual
                // button and ... it keeps cutting me off ... even when I'm
                // still speaking"). While the finger is down and has not
                // been released, a pause that would end a tap does not end
                // this capture - the owner is thinking, not finishing -
                // and the Smart Turn model is not asked, because it exists
                // only to end the clip on that pause. A release (or a
                // slide-away, which is [cancel] and sets the same flag)
                // stops exactly as it always did, and a tap never sets
                // `holdStarted`, so tap-to-talk is unchanged. The whole
                // decision is [HoldEndRule], tested off-device.
                //
                // The physical cap still bites, deliberately: this does
                // not touch `Recorder.record`'s own `maxSeconds` read-loop
                // stop, and `TurnEnd` is given that same number, so a held
                // capture ends at the server's cap however long the finger
                // stays down. A finger left on the button can never hold
                // the microphone open past it.
                when (HoldEndRule.move(turn.holdStarted, turn.releaseRequested, step)) {
                    HoldEndRule.Move.STOP -> true
                    HoldEndRule.Move.CONTINUE -> false
                    HoldEndRule.Move.ASK -> {
                        val model = smartTurn
                        if (model == null) {
                            // push() only returns ASK with a model in use;
                            // no model means nothing to ask.
                            false
                        } else {
                            val samples16k = if (rate == Wav.SAMPLE_RATE) {
                                samples.copyOf(count)
                            } else {
                                Wav.resample(samples.copyOf(count), rate)
                            }
                            val finished = runCatching {
                                model.complete(samples16k, samples16k.size)
                            }.getOrDefault(false)
                            // The model's own answer goes through the SAME
                            // rule: a finger that came down while it was
                            // thinking still owns the capture.
                            HoldEndRule.move(
                                turn.holdStarted,
                                turn.releaseRequested,
                                turnEnd.answer(finished),
                            ) == HoldEndRule.Move.STOP
                        }
                    }
                }
            },
        )
    }

    /**
     * Records a message for the follow-up list while the current turn carries
     * on, untouched. Atlas's voice is held while the microphone is open, so it
     * is not on the clip, and carries on after. The clip then goes through the
     * same route and the same checks as any voice message.
     */
    private fun beginQueued(source: String, unlockedAtPress: Boolean) {
        val turn = Turn()
        turn.unlockedAtPress = unlockedAtPress
        queueTurn = turn
        _queueRecording.value = true
        speaker.holdForRecording(true)
        val stopsBefore = stopCount()
        _notice.value = MicPress.RECORDING
        scope.launch {
            var wav: ByteArray? = null
            var waited: Long? = null
            try {
                releasing?.join()
                when (val captured = capture(turn) { if (queueTurn === turn) _micLevel.value = it }) {
                    is Recorder.Result.Refused -> _notice.value = describe(captured.why)
                    is Recorder.Result.Captured -> if (!turn.discarded) {
                        wav = captured.wav
                        waited = runCatching {
                            VoiceFlow.trailingQuietMs(Wav.decode(captured.wav), Wav.rateOf(captured.wav))
                        }.getOrNull()
                    }
                }
            } finally {
                speaker.holdForRecording(false)
                if (queueTurn === turn) {
                    queueTurn = null
                    _queueRecording.value = false
                    _micLevel.value = null
                }
            }
            val clip = wav ?: return@launch
            heardYou()
            queueLock.withLock { queueClip(turn, clip, source, waited, stopsBefore) }
        }
    }

    /** [deliver]'s checks for a queued clip; the words wait instead of being answered now. */
    private suspend fun queueClip(turn: Turn, wav: ByteArray, source: String, waitedMs: Long?, stopsBefore: Int) {
        val result = api.utterance(wav, source, waitedMs)
        if (result is ApiResult.Failed) {
            _notice.value = "Could not reach the desktop to hear that. Nothing was queued."
            return
        }
        val heard = (result as ApiResult.Ok).value
        if (heard.outcome != Heard.Outcome.TRANSCRIBED) {
            _notice.value = heard.message()
            return
        }
        val text = heard.text.trim()
        if (text.isEmpty()) {
            _notice.value = "Nothing came back to send."
            return
        }
        _notice.value = null
        onQueued(
            text,
            com.jarvis.client.net.FollowUpQueue.Spoken(
                heard = heard,
                talkButton = source == JarvisApi.SOURCE_PUSH_TO_TALK && heard.mode == PrivateAloud.QUICK_MESSAGE,
                unlockedAtPress = turn.unlockedAtPress,
            ),
            stopsBefore,
        )
    }

    /** Waits until no voice turn is running. */
    suspend fun awaitIdle() {
        while (true) {
            val running = job ?: return
            if (running.isCompleted) return
            running.join()
        }
    }

    /**
     * A queued message's turn has come: the same answer path a spoken turn
     * takes, so it is read aloud under the same rules. False when its answer
     * did not come (the list then holds).
     */
    suspend fun runQueued(text: String, spoken: com.jarvis.client.net.FollowUpQueue.Spoken): Boolean {
        awaitIdle()
        val turn = Turn()
        turn.talkButton = spoken.talkButton
        turn.unlockedAtPress = spoken.unlockedAtPress
        current = turn
        turnStarting()
        _notice.value = null
        val running = scope.launch {
            try {
                answer(turn, spoken.heard, text)
            } finally {
                if (current === turn && _phase.value != Phase.OFF) _phase.value = Phase.OFF
            }
        }
        job = running
        running.join()
        return !turn.replyMissing && !running.isCancelled
    }

    /**
     * Release of the button. The capture ends and the utterance goes.
     *
     * Also what ends a held capture: while the finger is down a pause may not
     * end it ([holdStarted], [HoldEndRule]), but the release always does.
     */
    fun release() {
        val queued = queueTurn
        if (queued != null) queued.releaseRequested = true else current?.releaseRequested = true
    }

    /**
     * The talk button has become a HOLD: the finger is still down, so no pause
     * may end this capture until it lifts ([HoldEndRule]).
     *
     * Called about 400 ms into the press - before the finger lifts, which is
     * the whole point - so the turn [begin] already created is the one marked.
     * Before that turn exists (a first run still waiting on the microphone
     * permission dialog) there is nothing to mark and this does nothing: the
     * same window [release]/[cancel] already accept, and only a press on a
     * fresh install can land in it.
     */
    fun holdStarted() { (queueTurn ?: current)?.holdStarted = true }

    /**
     * Slide-away, or a second thought. Nothing is sent and nothing is kept.
     *
     * The phase is cleared twice on purpose. Once now, because the button must
     * go idle the instant the finger leaves it and a cancelled HTTP call does
     * not unwind instantly; and once when the coroutine has actually finished,
     * because between those two moments it may still run as far as its next
     * suspension point and write a phase of its own. Without the second write a
     * cancel landing in that window leaves the UI stuck in VERIFYING with
     * nothing on the way back.
     */
    fun cancel() {
        // A queued clip slid away: only it is dropped, not the running turn.
        queueTurn?.let {
            it.discarded = true
            it.releaseRequested = true
            _notice.value = null
            return
        }
        // Its OWN flag, and it stays set. Nothing resets it afterwards, so the
        // recorder this turn is holding still stops even though a new turn may
        // begin before this one has unwound.
        current?.releaseRequested = true
        val running = job
        job = null
        // Also cleared, so the turn being cancelled can no longer write the
        // phase from its `finally` - it is not the current turn any more, and
        // between here and the handler below there is nothing it should say.
        current = null
        speaker.stop()
        _micLevel.value = null
        _phase.value = Phase.OFF
        if (running == null) return
        // Tracked separately from `job`, which is already null above - see
        // [releasing]'s own doc comment. Cleared in the SAME handler that
        // already runs on this job's completion, so nothing new is added
        // beyond remembering which job that handler belongs to.
        releasing = running
        running.invokeOnCompletion {
            if (releasing === running) releasing = null
            // Only if no newer turn has taken over. This handler belongs to the
            // turn being cancelled, and it used to write the shared phase
            // unconditionally — so a dying turn could stamp OFF over a turn
            // that had just started, leaving the button un-armed and the face
            // idle while the microphone was open and nothing on screen said so.
            if (job == null) {
                _micLevel.value = null
                _phase.value = Phase.OFF
            }
        }
        running.cancel()
    }

    /**
     * Dictation into a text box (2026-12-10; [Dictation]). Not a voice turn:
     * it shares only the microphone, so it is refused while a turn is in
     * flight, and it never touches [phase], the transcript or the reply.
     */
    suspend fun dictate(onLevel: (Float) -> Unit, stopWhen: () -> Boolean): Dictated {
        if (!status.value.dictateUsable) {
            return Dictated.Nothing("Dictation needs the newest Atlas on your PC.")
        }
        if (_phase.value != Phase.OFF) {
            return Dictated.Nothing("Atlas is busy with a voice turn. Try again in a moment.")
        }
        return Dictation.run(recorder, api, onLevel, stopWhen, tidy = tidyNow())
    }

    /**
     * One piece of a voice draft ([VoiceDraft]): recorded and kept on the phone,
     * sent nowhere. Same rules as [dictate]: refused while a voice turn is in
     * flight, and it never touches [phase], the transcript or the reply.
     */
    suspend fun recordDraftPiece(
        maxSeconds: Float,
        onLevel: (Float) -> Unit,
        stopWhen: () -> Boolean,
    ): VoiceDraft.Recorded {
        if (!status.value.dictateUsable) {
            return VoiceDraft.Recorded.No("Voice drafts need the newest Atlas on your PC.")
        }
        if (_phase.value != Phase.OFF) {
            return VoiceDraft.Recorded.No("Atlas is busy with a voice turn. Try again in a moment.")
        }
        return when (val got = recorder.record(maxSeconds = maxSeconds, onLevel = onLevel, stopWhen = stopWhen)) {
            is Recorder.Result.Refused -> VoiceDraft.Recorded.No(Dictation.refusal(got.why))
            is Recorder.Result.Captured -> VoiceDraft.Recorded.Got(got.wav, got.seconds)
        }
    }

    /** The whole draft as ONE clip, written down on the PC (the phone never turns speech into words). */
    suspend fun dictateDraft(wav: ByteArray): Dictated {
        if (!status.value.dictateUsable) {
            return Dictated.Nothing("Voice drafts need the newest Atlas on your PC.")
        }
        return Dictation.send(api, wav, tidyNow())
    }

    private fun tidyNow(): Boolean = tidySpeechOn() && status.value.dictate.tidy

    /** Plays one piece back through the phone's speaker. */
    suspend fun playDraftPiece(wav: ByteArray) {
        speaker.arm()
        speaker.play(wav)
    }

    fun stopDraftPlayback() = speaker.stop()

    private suspend fun deliver(turn: Turn, wav: ByteArray, source: String, waitedMs: Long? = null): Heard? {
        setPhase(turn, Phase.VERIFYING)
        // A new question: interrupting starts again with its answer (its own
        // three seconds of grace), and what the PC allows is read again while
        // it checks this one - so the "One moment." clip is here in time.
        interrupt.replyEnded()
        moment.turnEnded()
        lastPlayed = null
        scope.launch { runCatching { refreshFlow() } }
        // The PC is away and the owner chose to be heard on this phone: the
        // clip never goes anywhere (offline/speech/PhoneSpeech.kt).
        phoneHearing?.let { phone ->
            if (!phone.linkUp()) awayTurn(turn, wav, source, phone)?.let { return it.heard }
        }
        val result = api.utterance(wav, source, waitedMs)
        if (source == JarvisApi.SOURCE_WAKE_WORD) {
            // The field test's delay log (`adb logcat -s AtlasWake`): numbers only.
            if (WakeTiming.shared.answered(SystemClock.elapsedRealtime())) {
                WakeTiming.shared.summary()?.let { Log.i(WakeTiming.TAG, it) }
            }
        }
        if (result is ApiResult.Failed) {
            phoneHearing?.let { phone ->
                val kind = com.jarvis.client.net.PlainErrors.forApiError(result.error).kind
                if (com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable(kind)) {
                    awayTurn(turn, wav, source, phone)?.let { return it.heard }
                }
            }
            setPhase(turn, Phase.OFF)
            setNotice(turn, "Could not reach the desktop to hear that.")
            return null
        }
        val heard = (result as ApiResult.Ok).value

        // The phone's mic press, and nothing else: BOTH the request's own
        // `source` and the PC's `mode` must say this clip was the talk
        // button's quick message (`_QuickMessage` - the one clip that runs no
        // voice check). "hey Atlas" and Atlas Live reach here with their own
        // sources and can never be mistaken for it, and a PC that does not
        // say "quick_message" leaves the owner's memory setting of 2026-11-05
        // doing nothing - the conservative direction.
        turn.talkButton = source == JarvisApi.SOURCE_PUSH_TO_TALK &&
            heard.mode == PrivateAloud.QUICK_MESSAGE

        // Atlas Live: "let's talk", "move it here?", and anything on a Live
        // clip that is not a question to answer go to the runtime.
        if (source == JarvisApi.SOURCE_LIVE || heard.live.isNotEmpty() || heard.liveElsewhere.isNotEmpty()) {
            if (LiveRules.reply(heard.liveIn()).action != LiveRules.Action.ANSWER) {
                setPhase(turn, Phase.OFF)
                onLive(heard)
                return heard
            }
            turn.live = source == JarvisApi.SOURCE_LIVE
            if (turn.live) turn.failSay = heard.liveFailSay
        }

        if (source == JarvisApi.SOURCE_WAKE_WORD) {
            when (WakeRules.verdict(heard)) {
                // Not addressed to Atlas (the desktop did not hear "hey
                // Atlas" in it, or not from the owner): dropped without a
                // spoken word, the way the desktop dropped it - but the
                // screen says why (WakeIgnored; field test 2026-12-13).
                WakeRules.Verdict.IGNORE -> {
                    setPhase(turn, Phase.OFF)
                    WakeIgnored.notice(heard)?.let { setNotice(turn, it) }
                    return heard
                }
                // "Hey Atlas." and nothing after it: the listener records
                // the next sentence and sends that.
                WakeRules.Verdict.AWAKE -> {
                    setPhase(turn, Phase.OFF)
                    setNotice(turn, "Listening…")
                    return heard
                }
                // The desktop cannot do this at all right now; the listener
                // stops and shows [Heard.reason].
                WakeRules.Verdict.STOP -> {
                    setPhase(turn, Phase.OFF)
                    setNotice(turn, heard.reason.ifBlank { "The desktop cannot take \"Hey Atlas\" right now." })
                    return heard
                }
                // "Hey Atlas" from the owner, and a command too short to
                // check: the PC's own "say a little more", nothing sent.
                WakeRules.Verdict.TOO_SHORT -> {
                    setPhase(turn, Phase.OFF)
                    setNotice(turn, heard.message())
                    return heard
                }
                WakeRules.Verdict.ANSWER -> Unit
            }
        }

        when (heard.outcome) {
            // All three of these arrive as HTTP 200. A voice that did not match
            // is a normal outcome shown plainly, never a transport error and
            // never retried — retrying a refusal would be a client quietly
            // brute-forcing the owner gate.
            Heard.Outcome.NOT_THE_OWNER,
            Heard.Outcome.NO_ENGINE,
            Heard.Outcome.REFUSED,
            -> {
                setPhase(turn, Phase.OFF)
                setNotice(turn, heard.message())
                return heard
            }
            Heard.Outcome.TRANSCRIBED -> Unit
        }

        val text = heard.text.trim()
        if (text.isEmpty()) {
            // Belt and braces: `ok:true` with nothing in it would read
            // downstream as silence, and acting on silence is acting on
            // nothing at all.
            setPhase(turn, Phase.OFF)
            setNotice(turn, "Nothing came back to send.")
            return heard
        }

        return answer(turn, heard, text)
    }

    /** A turn the phone handled itself while the PC was away; [heard] is always null. */
    private class Away(val heard: Heard? = null)

    /**
     * The PC cannot be reached: hear the clip on this phone, answer it with
     * the phone's own commands, tools and model, and say the answer in the
     * phone's offline voice. Null when this turn is not the phone's to take
     * ([com.jarvis.client.offline.speech.PhoneSpeechRules.Verdict.PC]).
     */
    private suspend fun awayTurn(
        turn: Turn,
        wav: ByteArray,
        source: String,
        phone: com.jarvis.client.offline.speech.PhoneHearing,
    ): Away? {
        val rules = com.jarvis.client.offline.speech.PhoneSpeechRules
        val words = com.jarvis.client.offline.speech.PhoneSpeechWords
        when (rules.verdict(phone.engine, source == JarvisApi.SOURCE_PUSH_TO_TALK, turn.unlockedAtPress, pcAway = true)) {
            com.jarvis.client.offline.speech.PhoneSpeechRules.Verdict.PC -> return null
            com.jarvis.client.offline.speech.PhoneSpeechRules.Verdict.LOCKED -> {
                setPhase(turn, Phase.OFF)
                setNotice(turn, words.LOCKED)
                return Away()
            }
            com.jarvis.client.offline.speech.PhoneSpeechRules.Verdict.PHONE -> Unit
        }
        // This turn speaks, so an OLDER Stop (or a slide to cancel) is over:
        // it used to last, and every answer after it was silent with "No
        // offline voice on this phone". Here and not just before the answer is
        // spoken: a Stop pressed while the phone hears or thinks must hold.
        if (!turn.silenced) speaker.arm()
        setNotice(turn, words.HEARING)
        val heard = runCatching { phone.words(wav) }
            .getOrElse { com.jarvis.client.offline.speech.PhoneHeard.No(words.failed(-1)) }
        val text = when (heard) {
            is com.jarvis.client.offline.speech.PhoneHeard.No -> {
                setPhase(turn, Phase.OFF)
                setNotice(turn, heard.why)
                return Away()
            }
            is com.jarvis.client.offline.speech.PhoneHeard.Words -> heard.text
        }
        turn.question = text
        setTranscript(turn, words.HEARD_PREFIX + text)
        setNotice(turn, null)
        setPhase(turn, Phase.THINKING)
        val line = runCatching { phone.answer(text) }.getOrNull()
        if (line.isNullOrBlank()) {
            setPhase(turn, Phase.OFF)
            setNotice(turn, words.NOTHING_TO_DO)
            return Away()
        }
        if (turn.silenced) {
            setPhase(turn, Phase.OFF)
            return Away()
        }
        setPhase(turn, Phase.SPEAKING)
        // The phone's own voice, offline voices only ([Speaker.speakOnDevice]):
        // the owner asked for the answer read aloud with the PC off, and no
        // text leaves the phone to make the sound.
        val spoke = runCatching { speaker.speakOnDevice(line) }.getOrDefault(false)
        _voiceNow.value = if (spoke) VoiceNow.Source.PHONE else VoiceNow.Source.NONE
        SpokenNotice.afterOnDevice(spoke, stoppedThisTurn = turn.silenced)?.let { setNotice(turn, it) }
        setPhase(turn, Phase.OFF)
        return Away()
    }

    /** The owner's words, checked and transcribed: to the model, and the answer spoken. */
    private suspend fun answer(turn: Turn, heard: Heard, text: String): Heard {
        turn.question = text
        turn.unverified = heard.unverifiedVoice
        setTranscript(turn, text)
        // Live with no trained voice (2026-12-30): nobody checked who spoke, so
        // THIS PHONE acts on none of the words itself - no switch, update,
        // screen task or model command. The words go to the PC, which allows
        // only timers, reminders, to-dos and what asks on a card.
        if (!heard.unverifiedVoice) {
            // "Open a chat" while Floating Atlas is up: bring the real app to
            // the front, alongside the ordinary turn below - see the
            // constructor param's own doc for why this is additive, not a
            // second fast path.
            if (com.jarvis.client.net.OpenChatPhrase.matches(text)) onOpenChatPhrase()
            // "Turn on hands-free" / "turn off hands-free" / "hands-free?"
            // (2026-11-04): answered by the PHONE, not sent to the model. It is one
            // sentence about one switch, and a model round trip for it would make
            // the switch feel broken whenever the model is busy - the same reason
            // "Open a chat" is answered here. A typed chat message goes through the
            // same parser in MainActivity, so the two surfaces cannot drift.
            onHandsfreeCommand?.let { ask ->
                com.jarvis.client.net.Handsfree.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    // The reply is a FIXED line of the app's own, so the phone's
                    // own voice is allowed where the PC has none (sayLine's own
                    // rule) - no card's words are ever synthesised here.
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            // "stop reading remembered answers out loud" / "read everything out
            // loud" / the state question (the owner's decision of 2026-11-07): the
            // switch is THIS PHONE's, so the phone answers it from the same parser
            // the typed box uses. Nothing is sent, so a model can never toggle it.
            onReadMemoriesCommand?.let { ask ->
                ReadMemoriesCommand.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            onWakeAwayCommand?.let { ask ->
                WakeAwayCommand.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            // "update my phone": this phone's own updater; progress shows in chat.
            if (onPhoneUpdateCommand?.invoke(text) == true) {
                setPhase(turn, Phase.THINKING)
                speaker.arm()
                runCatching { sayLine("Checking for a newer version of this phone's app. It shows in the chat.") }
                setPhase(turn, Phase.OFF)
                return heard
            }
            // "update Atlas" with no device named (2026-12-26): the owner's setting.
            onUpdateAtlasCommand?.invoke(text)?.let { line ->
                setPhase(turn, Phase.THINKING)
                speaker.arm()
                runCatching { sayLine(line) }
                setPhase(turn, Phase.OFF)
                return heard
            }
            // "Read my screen", "scroll down" (2026-12-30). A line back ends the
            // turn here; null goes on, with the screen's words held for this
            // question when it was a read.
            onScreenAsk?.invoke(text)?.let { line ->
                setPhase(turn, Phase.THINKING)
                speaker.arm()
                runCatching { sayLine(line) }
                setPhase(turn, Phase.OFF)
                return heard
            }
            // "Open Clock and ..." (2026-12-25): a screen task in a listed app. The
            // phone takes it on; the card still comes before anything is touched.
            onScreenTaskCommand?.invoke(text)?.let { line ->
                setPhase(turn, Phase.THINKING)
                speaker.arm()
                runCatching { sayLine(line) }
                setPhase(turn, Phase.OFF)
                return heard
            }
            onQuickStopCommand?.let { ask ->
                QuickStop.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            // "turn on the phone's model" / "turn off local AI" / the state
            // question (2026-12-12): THIS PHONE's switch, answered from the same
            // parser the typed box uses. Nothing is sent to the model.
            // "Help me choose a model for my phone", "test my phone model"
            // (2026-12-27): answered on this phone; anything else goes on to the PC.
            onPhoneModelCommand?.let { ask ->
                runCatching { ask(text) }.getOrNull()?.takeIf { it.isNotBlank() }?.let { line ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            onDownloadAsk?.invoke(text)?.let { line ->
                setPhase(turn, Phase.THINKING)
                speaker.arm()
                runCatching { sayLine(line) }
                setPhase(turn, Phase.OFF)
                return heard
            }
            onLocalAiCommand?.let { ask ->
                com.jarvis.client.localai.LocalAiCommand.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
            // "turn on quick answers" / "keep my key facts on the phone" and the
            // state questions (2026-12-19): this phone's switches, the same parser
            // the typed box uses, so nothing is sent to the model.
            onConnectedHelpCommand?.let { ask ->
                com.jarvis.client.localai.ConnectedHelpCommand.command(text)?.let { wanted ->
                    setPhase(turn, Phase.THINKING)
                    speaker.arm()
                    val line = runCatching { ask(wanted) }.getOrNull()
                    if (!line.isNullOrBlank()) runCatching { sayLine(line) }
                    setPhase(turn, Phase.OFF)
                    return heard
                }
            }
        }
        setPhase(turn, Phase.THINKING)
        // Armed once, here, for the whole turn - never inside `play`. A reply
        // is spoken sentence by sentence, so clearing the flag per sentence
        // erased a cancel that had arrived during the previous one and Atlas
        // spoke on. See `Speaker.arm`.
        speaker.arm()
        // "One moment." may be said once for this question, if a tool starts
        // before the answer makes a sound (VoiceFlow.kt).
        moment.turnStarted()
        // Atlas Live: and when the first answer is slow (the model loading).
        if (turn.live) {
            scope.launch {
                delay(LIVE_SLOW_MS)
                if (current === turn && !turn.sounded && !turn.silenced) toolStarted()
            }
        }
        // What the phone knows about tools as the question goes: every
        // sentence is checked against it before it is read aloud.
        try {
            speakStreamed(turn, text, heard, toolWatch())
            // Atlas Live: tap buttons after a spoken answer ending with a question.
            if (turn.live && current === turn && !turn.silenced) {
                _liveChips.value = LiveRules.chips(lastAnswer, cardShown())
            }
        } finally {
            moment.turnEnded()
            interrupt.replyEnded()
            pauseTimer?.cancel()
        }
        setPhase(turn, Phase.OFF)
        return heard
    }

    /**
     * Sends the turn and speaks the reply sentence by sentence, as it
     * arrives, rather than waiting for the whole answer - the same
     * sentence-streaming shape the desktop app's quickbar already uses for
     * its own voice turns, ported to this app's plain-text (not SSE/JSON)
     * chunked body.
     *
     * `spokenUpTo`/the queue are turn-local (declared here, not on the
     * instance) on purpose: a second voice turn cannot begin while this one's
     * `job` has not completed (see [begin]'s own guard), so there is never a
     * second call in flight to confuse this one's state with - but keeping
     * them as locals rather than fields makes that true by construction
     * rather than by remembering to reset them.
     */
    private suspend fun speakStreamed(turn: Turn, text: String, heard: Heard, asked: PrivateAloud.Watch) {
        var spokenUpTo = 0
        var spokeAny = false
        val queue = Channel<String>(Channel.UNLIMITED)
        // This answer's X-Jarvis-Route header, read once before any words
        // (on the HTTP thread, hence the atomic).
        val route = java.util.concurrent.atomic.AtomicReference<PrivateAloud.Route?>(null)

        // Speaks whatever lands in the queue, one sentence at a time, in
        // order - concurrently with `chat` below, so the first sentence can
        // be playing while the model is still writing the third. Ends only
        // when the queue is closed AND drained, never merely when it is
        // momentarily empty (a fast model can easily outrun TTS).
        //
        // The NEXT sentence's sound is asked of the PC while the current one
        // plays - one ahead, never more (SpeechAhead) - so there is no
        // silence between sentences while the PC makes the next one.
        //
        // "Private answers stay on screen": for EVERY sentence the phone
        // asks whether this answer may be read aloud (PrivateAloud) - before
        // asking for its sound, and again right before playing it, because a
        // tool can start while the sound is being made. The first time it
        // may not, that sound is dropped, the one line for the REASON is said
        // instead ([PrivateAloud.refusalLine]: the remembered-facts rule has
        // its own sentence since 2026-11-05, every other refusal keeps "It's
        // on your screen."), and nothing more of this answer is read - it
        // stays on the screen as always. "Stop" ([Turn.silenced]) drops a
        // sound made ahead, too, and so does cancelling this job.
        //
        // One refusal read per ask, from ONE tool watch, so the decision and
        // the words come from the same facts: the watch is read once per
        // sentence and past it to every part of the rule.
        val refusalNow: () -> PrivateAloud.Refusal = {
            val now = toolWatch()
            PrivateAloud.refusal(
                privateAloud = heard.privateAloud,
                questionPrivate = heard.questionPrivate,
                route = route.get(),
                toolRan = PrivateAloud.toolRan(asked, now),
                toolsKnown = PrivateAloud.toolsKnown(asked, now),
                memoryAloud = heard.memoryAloud,
                sensitiveAloud = heard.sensitiveAloud,
                screenRead = PrivateAloud.screenRead(asked, now),
                screenAloud = heard.screenAloud,
                // The owner's 2026-11-05 setting, and the two facts captured
                // at the press. Off, not a talk-button question, or a locked
                // phone at the press all leave the rule exactly as it was.
                // Not for a voice nobody checked (Live with no trained voice).
                phoneMemoryAloud = memoryAloudOn() && !heard.unverifiedVoice,
                talkButton = turn.talkButton,
                unlockedAtPress = turn.unlockedAtPress,
            )
        }
        val drainJob = scope.launch {
            SpeechAhead<ApiResult<SaidAloud>>(
                mayRead = { refusalNow() == PrivateAloud.Refusal.NONE },
                stopped = { turn.silenced },
                fetch = { sentence -> api.say(sentence) },
                play = { sentence, said -> playClip(turn, sentence, said) },
                // "I need your OK for that..." and how the card ended: fixed
                // words, said whatever the private-answer rule says.
                fixedLine = { line -> CardVoice.isCardLine(line) },
                // The reason's own words. The phone's memory setting goes with
                // them (the owner's decision of 2026-11-06): when that switch is
                // OFF, the remembered-facts line also names it ("Read them out"
                // in Voice settings), so a refusal he can fix does not read as a
                // dead end. Every other refusal keeps the one fixed sentence.
                privateLine = { PrivateAloud.refusalLine(refusalNow(), memoryAloudOn()) },
            ).speak(queue)
        }

        // A card this question waits on is said aloud, in order with the
        // answer's own sentences (CardVoice): that one is waiting, then how
        // it ended. Called on the reading thread, one word at a time.
        val cardVoice = CardVoice()
        val onStatus: (String) -> Unit = { word ->
            cardVoice.onStatus(word)?.let { line -> queue.trySend(line) }
        }

        try {
            val reply = chat(text, turn.live, heard.unverifiedVoice, { header -> route.set(PrivateAloud.route(header)) }, onStatus) onDelta@{ soFar ->
                turn.timing?.let { t ->
                    if (t.wordsAt == null && soFar.isNotEmpty()) {
                        turn.timing = t.copy(wordsAt = SystemClock.elapsedRealtime())
                    }
                }
                // Atlas Live: nothing is said while the answer could still
                // be the side-talk marker ("[not for me]"), never spoken.
                if (turn.live && LiveRules.couldBeSideTalk(soFar)) return@onDelta
                // Nothing cut yet: the first piece may end at its first
                // comma, so the phone starts speaking sooner (SpeechText).
                val firstPiece = spokenUpTo == 0
                for ((sentence, consumedTo) in SpeechText.findSentences(soFar, spokenUpTo, firstPiece)) {
                    spokenUpTo = consumedTo
                    if (!spokeAny) {
                        spokeAny = true
                        setPhase(turn, Phase.SPEAKING)
                    }
                    SpeechText.stripMarkdownForSpeech(sentence).takeIf { it.isNotBlank() }
                        ?.let { queue.trySend(it) }
                }
            }
            lastAnswer = reply.orEmpty()
            turn.replyMissing = reply.isNullOrBlank()
            val sideTalk = turn.live && LiveRules.isSideTalk(reply)
            if (sideTalk) onLiveSideTalk()
            val remainder = (if (sideTalk) "" else reply.orEmpty())
                .let { if (spokenUpTo <= it.length) it.substring(spokenUpTo) else "" }
                .let(SpeechText::stripMarkdownForSpeech)
                .trim()
            if (remainder.isNotEmpty()) {
                if (!spokeAny) setPhase(turn, Phase.SPEAKING)
                queue.trySend(remainder)
            }
            queue.close()
            drainJob.join()
            // Live could not get an answer (nothing came back, nothing was
            // said): one FIXED line, if the PC's switch is on. Never the reply.
            if (turn.live && !sideTalk && !spokeAny && remainder.isEmpty() &&
                reply.isNullOrBlank() && turn.failSay.isNotBlank() && !turn.silenced
            ) {
                setNotice(turn, turn.failSay)
                runCatching { sayLine(turn.failSay) }
            }
        } finally {
            // A no-op if `join()` above already returned; the real job here is
            // covering the path where `chat` itself threw (a cancellation,
            // most likely) and the queue was never closed - without this the
            // drain coroutine would sit forever waiting for a close that is
            // not coming, alongside a turn that has already ended.
            drainJob.cancel()
        }
    }

    /**
     * The desktop's voice if it has one, this phone's if it does not.
     *
     * A 503 from `/api/voice/say` is an honest answer rather than a failure,
     * and falling back weakens nothing: the text is already here, so speaking
     * it reveals nothing new and skips no check. That asymmetry is the whole
     * reason one of the two voice routes may be missing and the other may not.
     */
    /**
     * Speaks the reply, or says plainly that it cannot.
     *
     * This used to read `(said as? ApiResult.Ok)?.value` and fall through to
     * the handset's default engine whenever that was null - which is null on a
     * *Failed* result too, not only on the 503. So both branches reached an
     * unrestricted `TextToSpeech`, and because the desktop's speech module is
     * not installed, every voice turn took that path. The text being handed
     * over is Atlas's reply, composed from the owner's recalled facts, and on
     * a stock handset the default engine synthesises it over the network.
     *
     * Substituting this device's voice is now the server's call, and it is
     * refused unless the server says otherwise. Silence with the reply on
     * screen is an acceptable outcome; uploading it is not.
     */
    private suspend fun playClip(turn: Turn, text: String, said: ApiResult<SaidAloud>) {
        // Stopped this turn: not spoken. The reply is still on screen; only
        // the voice was told to stop. (After "stop", SpeechAhead does not ask
        // the PC for anything more either.)
        if (turn.silenced) return
        // The reply is about to make a sound: "One moment." is not started
        // after this, and one already playing is let finish first (it is
        // under a second) - never over the reply.
        moment.replyStarted()
        momentJob?.join()
        if (turn.silenced) return
        if (!turn.sounded && turn.live) {
            onLiveSound()
            turn.timing?.let { t ->
                val done = t.copy(soundAt = SystemClock.elapsedRealtime())
                turn.timing = done
                _liveTiming.value = done.line()
                // For the PC's stats page: milliseconds only, never words.
                scope.launch { runCatching { api.voiceTiming(com.jarvis.client.net.VoiceStats.phoneBody(done)) } }
                Log.i(TIMING_TAG, done.logLine())
            }
        }
        turn.sounded = true
        interrupt.replyStarted(SystemClock.elapsedRealtime())
        // Only the answer's own words count as where the owner cut it off -
        // never a fixed line of Atlas's ("It's on your screen.", a card line).
        if (text != PrivateAloud.ON_SCREEN && !CardVoice.isCardLine(text)) lastPlayed = text
        _speakingText.value = text
        recentSpeech.started(text)
        try {
            playNow(turn, text, said)
        } finally {
            _speakingText.value = null
            recentSpeech.ended(SystemClock.elapsedRealtime())
        }
    }

    /** [said] is the PC's `/api/voice/say` answer for [text], asked for ahead of time by [SpeechAhead]. */
    private suspend fun playNow(turn: Turn, text: String, said: ApiResult<SaidAloud>) {
        when (said) {
            is ApiResult.Ok -> when (val out = said.value) {
                is SaidAloud.Audio -> {
                    // The PC made this sound, in the voice both apps show.
                    _voiceNow.value = VoiceNow.Source.PC
                    speaker.play(out.wav)
                }
                is SaidAloud.NoEngine -> {
                    if (!out.fallbackOk) {
                        _voiceNow.value = VoiceNow.Source.NONE
                        setNotice(
                            turn,
                            out.reason
                                ?: "Atlas has no voice on this desktop. The reply is on screen.",
                        )
                        return
                    }
                    val spoke = runCatching { speaker.speakOnDevice(text) }
                        .onFailure { Log.w(TAG, "on-device synthesis failed", it) }
                        .getOrDefault(false)
                    // The phone's own voice is a voice the PC cannot change, so
                    // which one was used is published rather than assumed.
                    _voiceNow.value = VoiceNow.sourceOf(
                        saidOnPc = false, fallbackAllowed = out.fallbackOk, spoke = spoke)
                    // `speakOnDevice` also returns false when it was stopped;
                    // only a real failure is reported as one.
                    SpokenNotice.afterOnDevice(spoke, stoppedThisTurn = turn.silenced)
                        ?.let { setNotice(turn, it) }
                }
            }
            // Deliberately no fallback. `client_fallback_ok` is the only thing
            // that authorises this device to speak the text, and a failure is
            // not that - it carries no permission at all.
            is ApiResult.Failed -> {
                _voiceNow.value = VoiceNow.Source.NONE
                setNotice(
                    turn,
                    "Could not reach the desktop to speak that. The reply is on screen.",
                )
            }
        }
    }

    private fun describe(why: Recorder.Failure): String = when (why) {
        Recorder.Failure.NoPermission ->
            "Atlas needs the microphone for this. Grant it in the platform checks."
        Recorder.Failure.Unavailable ->
            "No microphone available right now."
        Recorder.Failure.TooShort ->
            "Too short to make out. Hold the button while you speak."
        // Call recording, the hands-free answer window or another part of
        // this app holds it (voice/MicOwner.kt): its own sentence, because
        // "no microphone" would be untrue.
        is Recorder.Failure.MicBusy -> why.why
        is Recorder.Failure.Failed -> "The microphone stopped (${why.detail})."
    }

    private companion object {
        const val TAG = "JarvisVoice"
        /** Live's timing line in the log (`adb logcat -s AtlasLiveTiming`): numbers only. */
        const val TIMING_TAG = "AtlasLiveTiming"

        /** A Live answer with no sound after this says "One moment." (under its own switch). */
        const val LIVE_SLOW_MS = 2500L

        /** One retry, this soon after a turn's clip fetch, when no clip for its key came back. */
        const val MOMENT_RETRY_MS = 700L
    }
}

/** The fields of a reply [LiveRules] reads. */
fun Heard.liveIn(): LiveRules.ReplyIn = LiveRules.ReplyIn(
    ok = ok,
    owner = owner,
    available = available,
    text = text,
    live = live,
    liveSay = liveSay,
    liveShort = liveShort,
    liveElsewhere = liveElsewhere,
    stop = stop,
    tooShort = tooShort,
    liveErrand = liveErrand,
)
