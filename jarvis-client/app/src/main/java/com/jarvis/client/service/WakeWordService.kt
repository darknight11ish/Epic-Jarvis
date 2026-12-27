package com.jarvis.client.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.BatteryManager
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.audio.Wav
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.net.Heard
import com.jarvis.client.ui.HapticCue
import com.jarvis.client.ui.Haptics
import com.jarvis.client.voice.BargeIn
import com.jarvis.client.voice.ListenCost
import com.jarvis.client.voice.LiveRules
import com.jarvis.client.voice.MicNow
import com.jarvis.client.voice.MicOwner
import com.jarvis.client.voice.NearMiss
import com.jarvis.client.voice.SpeechRun
import com.jarvis.client.voice.SpokenStop
import com.jarvis.client.voice.VoiceFlow
import com.jarvis.client.voice.OrtTurnModel
import com.jarvis.client.voice.OrtWakeModels
import com.jarvis.client.voice.QuickStopListener
import com.jarvis.client.voice.SmartTurn
import com.jarvis.client.voice.StopHead
import com.jarvis.client.voice.TurnEnd
import com.jarvis.client.voice.TurnModel
import com.jarvis.client.voice.TurnSettings
import com.jarvis.client.voice.VoiceSession
import com.jarvis.client.voice.WakeClip
import com.jarvis.client.voice.WakeRules
import com.jarvis.client.voice.WakeMic
import com.jarvis.client.voice.WakeStats
import com.jarvis.client.voice.WakeSpotter
import com.jarvis.client.voice.WhileChecking
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Listens for "Hey Atlas" on this phone, while - and only while - the owner
 * has switched it on.
 *
 * WHAT IT DOES. The microphone stays open; every 80 ms the last two seconds go
 * through [WakeSpotter] (the owner's trained "Hey Atlas" head on openWakeWord's
 * front end, on this phone, through ONNX Runtime). Nothing is recorded to disk,
 * nothing is sent, and no words are recognised while it waits: the spotter
 * produces one number, "how much did that sound like "Hey Atlas"". When that
 * number passes the desktop's own threshold, the last
 * [WakeClip.PREROLL_SECONDS] (which hold the phrase) plus everything said after
 * it until a pause become ONE clip, posted to
 * `/api/voice/utterance?source=wake_word` - the same route and path as the
 * talk button. The desktop checks the phrase again, checks the voice is the
 * owner's, and only then turns it into words (docs/WAKE-WORD.md).
 *
 * WHAT IT WILL NOT DO:
 *  - start unless the desktop says its wake word is ON ([WakeRules.mayListen]).
 *    Turning that on is an approval card on the desktop; this service cannot.
 *  - send while the event stream is stale ([WakeRules.mayPost], rule 4),
 *    or while the PC is not answering. Since 2026-12-12 an unanswered status
 *    read no longer STOPS listening ([WakeRules.stopWhileListening]): the
 *    phone keeps listening on its own, sends nothing, says so in the
 *    notification and asks again every minute. Only the PC's own "off" stops it.
 *  - restart itself. START_NOT_STICKY, and it is never started at boot: after
 *    a reboot, or Android closing the app, it is off until switched on again.
 *    (Android would not allow a microphone service to start from the
 *    background anyway.) Since 2026-09-28 a restart leaves ONE quiet
 *    notification if it was on ([com.jarvis.client.data.WakeResume]); its tap
 *    opens the app, and the app starts this service from there.
 *  - run without its notification. Its own foreground-service type is
 *    `microphone` - separate from the event link's `specialUse` service, so
 *    each can stop without the other - and Android shows the microphone
 *    indicator for as long as it runs. That is correct and is not worked
 *    around (WAKE-WORD.md §2).
 *
 * While a voice turn is under way (Jarvis thinking or speaking) it stops
 * recording and does not listen, so Jarvis's own voice from the speaker is
 * never taken for a wake word - UNLESS "interrupt Jarvis while it talks" is
 * on ([BargeIn]; on by default only where the phone has an echo canceller).
 * Then, while Jarvis speaks, it listens through Android's echo canceller
 * (the voice-call microphone, with the reply played as a voice call so the
 * canceller can take it back out) for three things only: "stop", which
 * silences the reply and does nothing else; "Hey Atlas", which silences
 * it and records what follows - sent to the PC and checked exactly like any
 * other "Hey Atlas"; and, since 2026-09-25, half a second of any speech,
 * which PAUSES the reply and sends about two seconds of it to the PC as
 * `source=barge_in` - "was that the owner?", never transcribed - to stop it
 * for good or carry on (voice/VoiceFlow.kt). After an answer that ends with
 * a question, the owner's reply is recorded without waiting for the phrase
 * (the PC keeps the same window open). While the talk button records, it
 * lets go of the microphone entirely.
 */
class WakeWordService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var loop: Job? = null

    @Volatile private var running = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        JarvisRuntime.initialize(this)
        ensureChannel(this)
        if (!goForeground(getString(R.string.wake_listening_text))) {
            stopSelf()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            running = false
            _state.value = WakeListen.Off
            // Stopped on purpose (the notification's Stop, the Checks switch,
            // the desktop's wake word going off): no "turn it back on"
            // notice after the next restart.
            forgetWanted(this)
            stopSelf()
            return START_NOT_STICKY
        }
        if (loop == null && _state.value !is WakeListen.Failed) {
            running = true
            sessionStartMs = SystemClock.elapsedRealtime()
            liveSinceMs = sessionStartMs
            sessionStartPct = batteryPct()
            sessionCharged = isCharging()
            _state.value = WakeListen.Starting
            loop = scope.launch {
                try {
                    listen()
                } catch (t: Throwable) {
                    Log.w(TAG, "wake-word listening stopped", t)
                    fail("Listening stopped (${t.javaClass.simpleName}).")
                }
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        _mic.value = null
        finishSession()
        running = false
        loop?.cancel()
        scope.cancel()
        if (_state.value !is WakeListen.Failed) _state.value = WakeListen.Off
        super.onDestroy()
    }

    // ------------------------------------------------------------- counters

    /** Names the microphone Android routed the wake recorder to (words only; changes nothing). */
    private fun publishMic(rec: AudioRecord) {
        _mic.value = runCatching { rec.routedDevice?.type }.getOrNull()
    }

    private var sessionStartMs = 0L
    private var sessionStartPct: Int? = null
    private var sessionCharged = false

    private fun batteryPct(): Int? =
        runCatching {
            getSystemService(BatteryManager::class.java)
                ?.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        }.getOrNull()?.takeIf { it in 0..100 }

    private fun isCharging(): Boolean =
        runCatching { getSystemService(BatteryManager::class.java)?.isCharging }.getOrNull() ?: false

    /** Adds one finished listening session to the counters. Numbers only. */
    private fun finishSession() {
        if (sessionStartMs == 0L) return
        val ms = SystemClock.elapsedRealtime() - sessionStartMs
        sessionStartMs = 0L
        liveSinceMs = 0L
        val charged = sessionCharged || isCharging()
        val start = sessionStartPct
        val end = batteryPct()
        bump { it.onSession(ms, start, end, charged) }
    }

    private fun bump(change: (WakeStats) -> WakeStats) {
        runCatching {
            val st = JarvisRuntime.settings
            st.wakeStats = change(WakeStats.decode(st.wakeStats)).encode()
        }
    }

    // ------------------------------------------------------------- listening

    private suspend fun listen() {
        val voice = JarvisRuntime.voice
        voice.refreshStatus()
        // "Listen while my PC is off" (2026-12-13): with no answer from the PC
        // this may still start, in outage mode, when the owner's switch allows
        // it and "Hey Atlas" was on when the PC last answered.
        val st = JarvisRuntime.settings
        val answeredAtStart = voice.answered.value
        WakeRules.mayStart(answeredAtStart, voice.status.value, st.wakeAway.value, st.wakeLastOn)
            ?.let { return fail(it) }
        if (!hasMicPermission()) {
            return fail("Jarvis needs the microphone for this. Allow it, then switch listening on again.")
        }
        val models = runCatching {
            OrtWakeModels.load(
                asset(ASSET_DIR, OrtWakeModels.MEL_FILE),
                asset(ASSET_DIR, OrtWakeModels.EMB_FILE),
                asset(ASSET_DIR, OrtWakeModels.WAKE_FILE),
            )
        }.getOrElse {
            Log.w(TAG, "wake-word model did not load", it)
            return fail("The wake-word model could not be loaded (${it.javaClass.simpleName}).")
        }
        // Smart Turn: optional. Without it a sentence ends after the old
        // fixed second of quiet, exactly as before.
        val turnModel: TurnModel? = runCatching {
            OrtTurnModel.load(asset(TURN_DIR, OrtTurnModel.FILE))
        }.onFailure {
            Log.w(TAG, "Smart Turn did not load; using the fixed pause", it)
        }.getOrNull()
        // "Stop" while Jarvis talks: optional too. Without it, only "hey
        // Jarvis" can interrupt.
        val stopHead: StopHead? = runCatching {
            StopHead.parse(asset(ASSET_DIR, StopHead.FILE))
        }.onFailure {
            Log.w(TAG, "the stop word did not load", it)
        }.getOrNull()
        // Quick phrase "Stop" (voice/QuickStop.kt): off by default; armed only
        // while an Atlas alarm is ringing, and then does only what its Stop
        // button does.
        val quickStop = QuickStopListener(
            enabled = { st.quickStop.value },
            ringingNow = { ScheduleNotifier.ringingTags(this@WakeWordService).isNotEmpty() },
        )
        try {
            val spotter = WakeSpotter(models)
            // Scores that came close without waking, counted (NearMiss).
            val near = NearMiss()
            // The spotter's own work, one log line a minute (ListenCost).
            val cost = ListenCost()
            val ring = WakeClip.Ring((WakeClip.PREROLL_SECONDS * RATE).toInt())
            var lastCheck = SystemClock.elapsedRealtime()
            // The PC's threshold, held through an outage (WakeRules.heldThreshold).
            // Started while away: the threshold the PC last gave, and outage mode
            // from the first moment, so nothing is sent until it answers.
            var threshold = if (answeredAtStart) WakeRules.threshold(voice.status.value) else st.wakeLastThreshold
            var outage = !answeredAtStart
            var saidResting = false
            // The notification says a "Hey Atlas" was not sent; put back once it could be.
            var saidNotSent = false
            while (running) {
                // The talk button owns the microphone while it records,
                // Jarvis Live while it is on on this phone (LiveService), call
                // recording while it is armed or recording, and the hands-free
                // answer window while it holds it (2026-11-04). Asked of the ONE
                // arbitration point (voice/MicOwner.kt), so a fifth user of the
                // microphone did not have to be remembered in a fifth place.
                // Paused, not stopped: the service keeps its notification and
                // starts listening again the moment the microphone is free.
                // Resting to save battery (the owner's own choice; off by
                // default). Paused like the rest, so no tap is needed after.
                val resting = BatteryWatch.listeningShouldRest()
                if (resting && !saidResting) {
                    goForeground("\"Hey Atlas\" is paused to save battery")
                    // A session with a rest in it would read as using less
                    // battery than listening does, so it is left out of that sum.
                    sessionCharged = true
                }
                saidResting = resting
                if (voice.phase.value == VoiceSession.Phase.CAPTURING ||
                    JarvisRuntime.liveOnHere() ||
                    MicNow.callRecordingHolds() ||
                    // A queued message is being recorded beside a running turn.
                    voice.queueRecording.value ||
                    !MicNow.mayOpen(MicOwner.Use.WAKE).allowed ||
                    resting
                ) {
                    _state.value = WakeListen.Paused
                    delay(if (resting) 2_000 else 200)
                    continue
                }
                val rec = openRecorder() ?: return fail("No microphone available right now.")
                try {
                    rec.startRecording()
                    MicNow.opened(MicOwner.Use.WAKE)
                    publishMic(rec)
                    spotter.reset()
                    near.reset()
                    ring.clear()
                    _state.value = WakeListen.Listening
                    goForeground(if (outage) WakeRules.OUTAGE_LISTENING else getString(R.string.wake_listening_text))
                    val buf = ShortArray(WakeSpotter.CHUNK)
                    while (running && voice.phase.value == VoiceSession.Phase.OFF &&
                        !voice.queueRecording.value &&
                        !JarvisRuntime.liveOnHere() &&
                        !BatteryWatch.listeningShouldRest() &&
                        // Call recording, the talk button or the hands-free
                        // answer window: the recorder is dropped for them on the
                        // next step rather than read through them.
                        !MicNow.callRecordingHolds() &&
                        MicNow.mayOpen(MicOwner.Use.WAKE).allowed
                    ) {
                        if (!readFully(rec, buf)) return fail("The microphone stopped.")
                        ring.push(buf)
                        val stopWindow = quickStop.begin(SystemClock.elapsedRealtime(), stopHead?.let { h -> h::score })
                        val workFrom = System.nanoTime()
                        val scores = spotter.feed(buf, buf.size, stopWindow)
                        cost.add(System.nanoTime() - workFrom, scores.size, SystemClock.elapsedRealtime())
                            ?.let { Log.i(WAKE_LOG, it) }
                        if (quickStop.end(SystemClock.elapsedRealtime(), scores, threshold)) {
                            ScheduleNotifier.stopAllRinging(this@WakeWordService)
                        }
                        if (scores.none { it >= threshold }) {
                            if (saidNotSent && WakeRules.mayPost(
                                    voice.answered.value,
                                    voice.status.value,
                                    JarvisRuntime.stale.value,
                                ) == null
                            ) {
                                saidNotSent = false
                                goForeground(getString(R.string.wake_listening_text))
                            }
                            for (score in scores) {
                                near.step(score, threshold)?.let { best -> noteNearMiss(best, threshold) }
                            }
                            // Every few minutes: is the desktop's switch still on?
                            // Every minute while the PC cannot be reached.
                            if (SystemClock.elapsedRealtime() - lastCheck > WakeRules.checkEveryMs(!outage)) {
                                lastCheck = SystemClock.elapsedRealtime()
                                publishMic(rec)
                                voice.refreshStatus()
                                val answered = voice.answered.value
                                // Only the PC's own "off" stops listening; an
                                // unanswered read keeps listening and sends nothing.
                                WakeRules.stopWhileListening(answered, voice.status.value)
                                    ?.let { return fail(it) }
                                threshold = WakeRules.heldThreshold(answered, voice.status.value, threshold)
                                if (outage == answered) {
                                    outage = !answered
                                    goForeground(
                                        if (outage) WakeRules.OUTAGE_LISTENING else getString(R.string.wake_listening_text),
                                    )
                                }
                            }
                            continue
                        }

                        // Heard it.
                        near.reset()
                        val why = WakeRules.mayPost(
                            voice.answered.value,
                            voice.status.value,
                            JarvisRuntime.stale.value,
                        )
                        bump { it.onHeard() }
                        if (why != null) {
                            bump { it.onNotSent() }
                            // A buzz that says "heard, but not sent", for a phone in a pocket.
                            Haptics.play(HapticCue.ERROR)
                            goForeground(why)
                            saidNotSent = true
                            spotter.reset()
                            continue
                        }
                        // The start of the field test's delay log (WakeTiming).
                        com.jarvis.client.voice.WakeTiming.shared.heard(SystemClock.elapsedRealtime())
                        // An animal's "Try it" playing stops before the rest
                        // of the sentence is recorded.
                        voice.turnStarting()
                        // "I'm listening" by feel: the screen may be off and the
                        // phone in a pocket. A buzz, not a sound, so nothing is
                        // played into the sentence being recorded. Follows the
                        // owner's buzz level, and is silent on a silenced ringer.
                        Haptics.play(HapticCue.LISTENING_START)
                        _state.value = WakeListen.Heard
                        goForeground(getString(R.string.wake_heard_text))
                        var countedThisWake = false
                        var clip: ShortArray? = recordUntilPause(rec, ring.snapshot(), GRACE_SECONDS, turnModel)
                        // The owner's turn is cut: a small "I heard you".
                        voice.heardYou()
                        // Kept on while the PC checks this clip, so a question
                        // after "Hey Atlas." and a pause is not lost (see
                        // WhileChecking): held in memory, nothing spotted, and
                        // dropped unless the PC answers "awake". Still not
                        // recording while Jarvis speaks: its own voice must
                        // not wake it, so the hold ends when a reply starts.
                        // (With barge-in on, the echo-cancelled microphone
                        // listens then instead - see answerListening.)
                        var hold: Hold? = Hold(rec)
                        while (clip != null && running) {
                            val holding = hold
                            hold = null
                            var (verdict, cutIn) = answerListening(clip, models, stopHead, turnModel) {
                                holding?.stop()
                            }
                            val awake = cutIn == null && verdict != null &&
                                WakeRules.verdict(verdict) == WakeRules.Verdict.AWAKE
                            val heardMeanwhile = if (awake) holding?.keep() else holding?.drop()
                            if (holding != null && !awake) runCatching { rec.stop() }
                            if (verdict != null && !countedThisWake) {
                                countedThisWake = true
                                val v = WakeRules.verdict(verdict)
                                val heard = verdict
                                // Answered on the PC's own microphone instead: a
                                // real wake, not a wrong one, so not "ignored".
                                bump { if (heard.otherDevice) it.onOtherDevice() else it.onVerdict(v) }
                            }
                            if (awake && verdict != null) {
                                // "Hey Atlas." and a pause: the next sentence,
                                // from what was said while the PC checked.
                                if (rec.recordingState != AudioRecord.RECORDSTATE_RECORDING) rec.startRecording()
                                val next = recordUntilPause(
                                    rec,
                                    ShortArray(0),
                                    verdict.awakeSeconds.coerceIn(2f, 15f),
                                    turnModel,
                                    heardMeanwhile,
                                )
                                runCatching { rec.stop() }
                                voice.heardYou()
                                val answered = answerListening(next, models, stopHead, turnModel)
                                verdict = answered.first
                                cutIn = answered.second
                            }
                            if (verdict != null && WakeRules.verdict(verdict) == WakeRules.Verdict.STOP) {
                                return fail(verdict.reason.ifBlank { "The desktop stopped taking \"Hey Atlas\"." })
                            }
                            // Jarvis ended its answer with a question: the
                            // owner's reply needs no "Hey Atlas" (the PC
                            // opened the same window when it made that
                            // sentence's sound; its owner check still runs).
                            // Recorded like the sentence after "Hey Atlas."
                            // alone, and sent only if it holds speech.
                            // Only after a clip that reached the PC: one that
                            // was not sent leaves the older answer's question
                            // standing, and this would record again and again.
                            if (verdict != null && cutIn == null && running && voice.askedBack()) {
                                rec.startRecording()
                                val reply = recordUntilPause(
                                    rec,
                                    ShortArray(0),
                                    voice.status.value.wake.awakeSeconds.toFloat().coerceIn(2f, 15f),
                                    turnModel,
                                )
                                runCatching { rec.stop() }
                                if (running && VoiceFlow.trailingQuietMs(reply) != null) {
                                    voice.heardYou()
                                    clip = reply
                                    continue
                                }
                            }
                            // "Hey Atlas" said over the reply: that sentence
                            // is the next clip, through every check again.
                            clip = cutIn
                        }
                        break // reopen: a fresh recorder and a fresh spotter
                    }
                } finally {
                    runCatching { rec.stop() }
                    rec.release()
                    // The microphone is free again (voice/MicOwner.kt): say so,
                    // so the arbitration never believes this path holds a
                    // recorder it has already released.
                    MicNow.closed(MicOwner.Use.WAKE)
                }
                // A voice turn may still be finishing (the talk button's, say);
                // wait for it before listening again - listening for "stop"
                // and "Hey Atlas" meanwhile when barge-in is on.
                val answering = {
                    voice.phase.value != VoiceSession.Phase.OFF &&
                        voice.phase.value != VoiceSession.Phase.CAPTURING &&
                        !voice.queueRecording.value
                }
                if (running && answering() && bargeInOn()) {
                    try {
                        // Voice-call mode starts inside listenWhileAnswering,
                        // once Jarvis actually speaks; ended here either way.
                        var cutIn = listenWhileAnswering(answering, models, stopHead, turnModel)
                        // Short after a "Hey Atlas" cut-in: that cancelled the
                        // old turn. After a "stop", the rest of the answer is
                        // still arriving on screen, silently.
                        while (running && answering()) delay(50)
                        // Handed to the loop above as a fresh clip next time
                        // round would lose it; sent now instead - and a cut-in
                        // over THAT answer is sent too, rather than dropped.
                        while (cutIn != null && running) {
                            cutIn = answerListening(cutIn, models, stopHead, turnModel).second
                        }
                    } finally {
                        voice.speaker.endVoiceCall()
                    }
                }
                while (running && answering()) {
                    delay(100)
                }
            }
        } finally {
            models.close()
            turnModel?.close()
        }
    }

    /**
     * One near miss (NearMiss): counted in WakeStats and written to the
     * phone's own log - `adb logcat -s AtlasWake` - with its best score, so a
     * field test can tell "just under the bar" from "nowhere near". Numbers
     * only; no audio.
     */
    private fun noteNearMiss(best: Float, threshold: Float) {
        bump { it.onNearMiss() }
        Log.i(
            WAKE_LOG,
            "near miss: best score %.2f, the bar is %.2f".format(java.util.Locale.ROOT, best, threshold),
        )
    }

    /**
     * Keeps [rec] (the wake microphone, still recording when this starts)
     * read into a [WhileChecking] while the PC checks a "Hey Atlas" clip.
     * Ends by itself when a reply starts playing, Jarvis Live starts, anything
     * else wants the microphone, or the hold is full, and then stops the
     * recorder; [stop] ends it and leaves the recorder as it
     * is, for the caller. Memory only: nothing spotted, sent or kept unless
     * [keep] hands it to the next clip.
     */
    private inner class Hold(private val rec: AudioRecord) {
        private val held = WhileChecking((HOLD_SECONDS * RATE).toInt())

        @Volatile private var asked = false

        private val job: Job = scope.launch {
            val buf = ShortArray(WakeSpotter.CHUNK)
            var ownEnd = false
            try {
                while (!asked && running) {
                    // A reply playing, the talk button, Jarvis Live or
                    // anything else that wants the microphone: let go of it
                    // now, as the old code did the moment the clip was cut.
                    val phase = JarvisRuntime.voice.phase.value
                    if (held.full ||
                        phase == VoiceSession.Phase.SPEAKING ||
                        phase == VoiceSession.Phase.CAPTURING ||
                        JarvisRuntime.voice.queueRecording.value ||
                        JarvisRuntime.liveOnHere() ||
                        MicNow.callRecordingHolds() ||
                        !MicNow.mayOpen(MicOwner.Use.WAKE).allowed
                    ) {
                        ownEnd = true
                        break
                    }
                    if (!readFully(rec, buf)) break
                    held.push(buf)
                }
            } finally {
                if (ownEnd) runCatching { rec.stop() }
            }
        }

        /** Stops reading (safe to call more than once). */
        suspend fun stop() {
            asked = true
            job.join()
        }

        /** What was said while the PC checked, for the next clip. */
        suspend fun keep(): ShortArray {
            stop()
            return held.take()
        }

        /** Forgets it: the PC did not say "awake". Always returns null. */
        suspend fun drop(): ShortArray? {
            stop()
            held.drop()
            return null
        }
    }

    /**
     * Reads until the owner stops talking. [prefix] is the audio from before
     * the spotter fired, so the clip starts with "Hey Atlas" itself.
     *
     * When the sentence has ended is [TurnEnd]'s call: with Smart Turn
     * ([turnModel], and the PC's `turn.enabled`), a short pause asks the
     * model "finished?" - yes ends the clip at once, no keeps recording for
     * up to two seconds of quiet. Without it, the old fixed second. The
     * model hears sound and answers with one number; nothing here turns
     * speech into words.
     */
    private fun recordUntilPause(
        rec: AudioRecord,
        prefix: ShortArray,
        graceSeconds: Float,
        turnModel: TurnModel?,
        heardWhileChecking: ShortArray? = null,
    ): ShortArray {
        val maxSamples = (MAX_SECONDS * RATE).toInt()
        val early = heardWhileChecking ?: ShortArray(0)
        var out = prefix.copyOf(maxOf(prefix.size + early.size, RATE * 4).coerceAtMost(maxSamples))
        var count = prefix.size.coerceAtMost(maxSamples)
        val settings = JarvisRuntime.voice.status.value.turn
        val turn = if (turnModel != null && TurnSettings.useModel(settings, true)) {
            SmartTurn(turnModel, TurnSettings.threshold(settings))
        } else {
            null
        }
        val end = TurnEnd(
            graceSeconds = graceSeconds,
            askAfterSeconds = TurnSettings.askAfterSeconds(settings),
            maxPauseSeconds = if (turn != null) {
                TurnSettings.maxPauseSeconds(settings)
            } else {
                TurnEnd.PAUSE_WITHOUT_MODEL
            },
            maxSeconds = MAX_SECONDS - WakeClip.PREROLL_SECONDS,
            useModel = turn != null,
        )
        // Said while the PC was checking "Hey Atlas" (WhileChecking): the
        // start of this sentence, heard as if live - and when the owner had
        // already finished it, the clip ends here rather than waiting.
        if (early.isNotEmpty()) {
            val start = count
            val take = minOf(early.size, maxSamples - count)
            System.arraycopy(early, 0, out, count, take)
            count += take
            val held = early.copyOf(take)
            val ended = WhileChecking.replay(
                end,
                held,
                WakeSpotter.CHUNK,
                RATE,
                turn?.let { t ->
                    { n: Int ->
                        runCatching { t.complete(out, start + n) }
                            .onFailure { Log.w(TAG, "Smart Turn failed on this pause", it) }
                            .getOrDefault(false)
                    }
                },
            )
            if (ended >= 0) return out.copyOf(start + ended)
            if (count >= maxSamples) return out.copyOf(count)
        }
        val buf = ShortArray(WakeSpotter.CHUNK)
        while (running && count < maxSamples) {
            if (!readFully(rec, buf)) break
            val take = minOf(buf.size, maxSamples - count)
            if (count + take > out.size) out = out.copyOf(minOf(maxSamples, out.size * 2))
            System.arraycopy(buf, 0, out, count, take)
            count += take
            val step = end.push(Wav.rms(buf, buf.size), WakeSpotter.CHUNK / RATE.toFloat())
            if (step == TurnEnd.Step.END) break
            if (step == TurnEnd.Step.ASK && turn != null) {
                // ~50-100 ms of model; the recorder's own buffer holds
                // several hundred, so nothing said meanwhile is lost.
                val finished = runCatching { turn.complete(out, count) }
                    .onFailure { Log.w(TAG, "Smart Turn failed on this pause", it) }
                    .getOrDefault(false)
                if (end.answer(finished) == TurnEnd.Step.END) break
            }
        }
        return out.copyOf(count)
    }

    /**
     * "Interrupting Jarvis" is "Interrupt by voice" (LiveRules.INTERRUPT;
     * the default only with an echo canceller). "By button only" and
     * "Don't interrupt" both keep this listener off while Jarvis talks, as
     * the old switch's "off" did.
     */
    private fun bargeInOn(): Boolean = JarvisRuntime.settings.interrupt.value == LiveRules.INTERRUPT_VOICE

    /**
     * Sends [clip] as a wake-word clip and waits for the answer. With
     * barge-in on, listens meanwhile (see [listenWhileAnswering]) and
     * returns, as the second value, what the owner said after "Hey Atlas"
     * over the reply - or null. A "Hey Atlas" cancels the old turn
     * ([VoiceSession.interruptForWake]), so the wait for it ends as soon as
     * the owner's next sentence is recorded, not when the old answer would
     * have finished.
     */
    private suspend fun answerListening(
        clip: ShortArray,
        models: OrtWakeModels,
        stopHead: StopHead?,
        turnModel: TurnModel?,
        beforeOtherMic: suspend () -> Unit = {},
    ): Pair<Heard?, ShortArray?> = coroutineScope {
        val voice = JarvisRuntime.voice
        // Rule 4, checked before EVERY post, not only the first clip. The
        // follow-up sentence after "Hey Atlas." and a sentence cut in over
        // a reply both come through here too, and each can be recorded many
        // seconds after the first check - long enough for the link to drop.
        // Nothing is sent; the listener says why and carries on.
        WakeRules.mayPost(voice.answered.value, voice.status.value, JarvisRuntime.stale.value)?.let { why ->
            goForeground(why)
            return@coroutineScope null to null
        }
        val wav = Wav.encode(clip)
        // How long it had been quiet when the clip went (`waited_ms`,
        // docs/JARVIS-API.md section 17): a number for the PC's delay table.
        val waited = VoiceFlow.trailingQuietMs(clip)
        com.jarvis.client.voice.WakeTiming.shared.sent(SystemClock.elapsedRealtime(), waited)
        if (!bargeInOn()) return@coroutineScope voice.deliverWakeClip(wav, waited) to null
        // Voice-call mode is entered by listenWhileAnswering when the reply
        // starts (SPEAKING), not here: the PC may take many seconds to check
        // and answer, and until it speaks there is nothing to cancel the echo
        // of - only the phone's audio switched into call mode for no reason.
        // Ended here in every case (safe when it never started).
        try {
            val turn = async { voice.deliverWakeClip(wav, waited) }
            val cutIn = listenWhileAnswering({ turn.isActive }, models, stopHead, turnModel, beforeOtherMic)
            turn.await() to cutIn
        } finally {
            voice.speaker.endVoiceCall()
        }
    }

    /**
     * While [answering] and Jarvis is SPEAKING: the echo-cancelled
     * microphone, the wake spotter and the stop head on every 80 ms step.
     * "Stop" silences the reply ([VoiceSession.stopSpeaking]) and nothing
     * else. "Hey Atlas" ends the old turn ([VoiceSession.interruptForWake])
     * and returns the clip of what follows, recorded until the owner's
     * pause. Nothing is sent from here.
     */
    private suspend fun listenWhileAnswering(
        answering: () -> Boolean,
        models: OrtWakeModels,
        stopHead: StopHead?,
        turnModel: TurnModel?,
        beforeOtherMic: suspend () -> Unit = {},
    ): ShortArray? {
        val voice = JarvisRuntime.voice
        // Before the reply is spoken, "stop" alone is listened for (2026-12-15):
        // the PC still has the clip, or the answer is being written. Heard, it
        // ends this turn and the PC's running work (see [listenForStopFirst]).
        if (stopHead != null && listenForStopFirst(answering, models, stopHead)) return null
        while (running && answering() && voice.phase.value != VoiceSession.Phase.SPEAKING) delay(50)
        if (!running || !answering()) return null
        // The hold on the wake microphone (Hold) ends before this one opens,
        // so the two are never recording at once.
        beforeOtherMic()
        // Now, and not before: the reply is starting. SPEAKING is set just
        // before the first sentence goes to the PC for its audio, so this
        // normally lands (within one 50 ms check) before that audio comes
        // back and is played - on the voice-call path the echo canceller
        // needs. The caller ends it in its `finally`.
        voice.speaker.beginVoiceCall()
        // NOT CHANGED - needs a real-phone test first (audit T10). The
        // sentence after a "Hey Atlas" cut-in is recorded here, on
        // VOICE_COMMUNICATION: the path Android's echo canceller works on,
        // which is why it is used. But the owner's phone voice print was
        // trained on VOICE_RECOGNITION clips (Recorder.kt, the talk button
        // and "Train my voice"), and the call path adds its own processing -
        // echo cancelling, noise suppression, automatic gain - that the
        // training clips never had. So the PC's voice check may score these
        // sentences lower than an ordinary "Hey Atlas" and refuse more of
        // them. That fails safe (a refusal, never a false pass), and it is a
        // guess until measured: say the same sentence both ways on a real
        // phone and compare the scores the PC reports, before changing the
        // source or training on call-path clips.
        val rec = openRecorder(MediaRecorder.AudioSource.VOICE_COMMUNICATION) ?: return null
        val canceller = runCatching {
            if (AcousticEchoCanceler.isAvailable()) {
                AcousticEchoCanceler.create(rec.audioSessionId)?.also { it.enabled = true }
            } else {
                null
            }
        }.getOrNull()
        try {
            rec.startRecording()
            val spotter = WakeSpotter(models)
            val ring = WakeClip.Ring((WakeClip.PREROLL_SECONDS * RATE).toInt())
            val buf = ShortArray(WakeSpotter.CHUNK)
            val stops = ArrayList<Float>(4)
            // Interrupting by talking (VoiceFlow.kt): loudness only - half a
            // second of speech pauses the reply (when VoiceSession allows it)
            // and about two seconds of it, from where it began, go to the PC
            // to ask "was that the owner?". Never turned into words here or
            // there. "Stop" and "Hey Atlas" below work exactly as before.
            val speech = SpeechRun()
            var judging: Long? = null
            var heard: ShortArray? = null
            var heardCount = 0
            val stepMs = WakeSpotter.CHUNK * 1000L / RATE
            while (running && answering() && voice.phase.value == VoiceSession.Phase.SPEAKING) {
                if (!readFully(rec, buf)) return null
                ring.push(buf)
                val now = SystemClock.elapsedRealtime()
                val event = speech.step(now, Wav.rms(buf, buf.size), stepMs)
                val collecting = heard
                if (collecting != null && heardCount + buf.size <= collecting.size) {
                    System.arraycopy(buf, 0, collecting, heardCount, buf.size)
                    heardCount += buf.size
                }
                when (event) {
                    SpeechRun.Event.ONSET -> voice.bargeOnset()?.let { id ->
                        // From just before the speech began: the ring holds
                        // the last two seconds, this buffer included.
                        val since = (now - (speech.startedAt ?: now) + VoiceFlow.PREROLL_MS)
                        val keep = (since * RATE / 1000L).toInt()
                        val past = ring.snapshot().let { it.copyOfRange(maxOf(0, it.size - keep), it.size) }
                        val room = ((VoiceFlow.CLIP_MS + VoiceFlow.PREROLL_MS + 500L) * RATE / 1000L).toInt()
                        heard = ShortArray(maxOf(room, past.size)).also { System.arraycopy(past, 0, it, 0, past.size) }
                        heardCount = past.size
                        judging = id
                    }
                    SpeechRun.Event.CLIP_DUE -> {
                        val id = judging
                        val clip = heard
                        if (id != null && clip != null) {
                            val wav = Wav.encode(clip.copyOf(heardCount))
                            // Not waited for here: this loop must keep reading
                            // the microphone (its buffer holds under a second).
                            scope.launch { voice.judgeBargeIn(id, wav) }
                        }
                        judging = null
                        heard = null
                        heardCount = 0
                    }
                    SpeechRun.Event.NONE -> Unit
                }
                stops.clear()
                val wakes = spotter.feed(buf, buf.size) { w -> stops.add(stopHead?.score(w) ?: 0f) }
                val wakeThreshold = WakeRules.threshold(voice.status.value)
                // Read once per buffer: the sentences of the last few seconds,
                // not only the one playing now (see BargeIn.decide).
                val recentlySaid = if (stops.any { it >= StopHead.THRESHOLD }) voice.recentlySpoken() else emptyList()
                for (k in wakes.indices) {
                    when (
                        BargeIn.decide(
                            stopScore = stops.getOrElse(k) { 0f },
                            wakeScore = wakes[k],
                            stopThreshold = StopHead.THRESHOLD,
                            wakeThreshold = wakeThreshold,
                            speakingText = voice.speakingText.value,
                            recentlySaid = recentlySaid,
                        )
                    ) {
                        BargeIn.Action.STOP_SPEAKING -> {
                            voice.stopSpeaking()
                            // And whatever the PC is still doing for this
                            // answer: its tools, a running task (2026-12-15).
                            scope.launch { JarvisRuntime.stopSpokenWork() }
                            return null
                        }
                        BargeIn.Action.WAKE -> {
                            // The old turn ends now - speech stopped, its chat
                            // stream cancelled, the face off "speaking" - and
                            // not after the whole old answer has arrived. Not
                            // waited for here: the owner is already talking,
                            // and this microphone's buffer is short.
                            voice.interruptForWake()
                            _state.value = WakeListen.Heard
                            return recordUntilPause(rec, ring.snapshot(), GRACE_SECONDS, turnModel)
                                .also { voice.heardYou() }
                        }
                        BargeIn.Action.NONE -> Unit
                    }
                }
            }
            return null
        } finally {
            runCatching { rec.stop() }
            rec.release()
            runCatching { canceller?.release() }
        }
    }

    /**
     * While the answer is on its way and nothing is spoken yet
     * ([SpokenStop.listensFor]: the PC has the clip, or is writing the
     * answer), listens for "stop" alone on the ordinary microphone - nothing
     * is playing, so there is no echo to cancel. Heard (and not something
     * Atlas itself said in the last few seconds, as [BargeIn.decide] checks),
     * it ends this turn on the phone ([VoiceSession.interruptForWake]: the
     * chat stream is cancelled, the answer so far stays on screen) and asks
     * the PC to stop its running work ([JarvisRuntime.stopSpokenWork]).
     * "Hey Atlas" is not listened for here. Returns true when it stopped;
     * false when the reply started, the turn ended or the microphone could
     * not be had, so the caller carries on as before.
     *
     * Cost: the same front end and stop head the barge-in listener runs, only
     * for the seconds the PC takes to answer.
     */
    private suspend fun listenForStopFirst(
        answering: () -> Boolean,
        models: OrtWakeModels,
        stopHead: StopHead,
    ): Boolean {
        val voice = JarvisRuntime.voice
        if (!running || !answering() || !SpokenStop.listensFor(voice.phase.value)) return false
        val rec = openRecorder() ?: return false
        try {
            rec.startRecording()
            val spotter = WakeSpotter(models)
            val buf = ShortArray(WakeSpotter.CHUNK)
            val stops = ArrayList<Float>(4)
            while (running && answering() && SpokenStop.listensFor(voice.phase.value)) {
                if (!readFully(rec, buf)) return false
                stops.clear()
                spotter.feed(buf, buf.size) { w -> stops.add(stopHead.score(w)) }
                if (stops.none { it >= StopHead.THRESHOLD }) continue
                val said = voice.recentlySpoken()
                val heard = stops.any {
                    BargeIn.decide(
                        stopScore = it,
                        wakeScore = 0f,
                        stopThreshold = StopHead.THRESHOLD,
                        wakeThreshold = Float.MAX_VALUE,
                        speakingText = null,
                        recentlySaid = said,
                    ) == BargeIn.Action.STOP_SPEAKING
                }
                if (heard) {
                    voice.interruptForWake()
                    scope.launch { JarvisRuntime.stopSpokenWork() }
                    return true
                }
            }
            return false
        } finally {
            runCatching { rec.stop() }
            rec.release()
        }
    }

    /**
     * "Floating Jarvis: Bubble" (data/FloatingAvatar.kt): turns this same
     * "Hey Atlas" listening notification into a chat bubble - the floating
     * circle Android draws over other apps - rather than posting a second
     * one.
     *
     * Its OWN `PendingIntent`, deliberately not [open] (this notification's
     * ordinary tap target): [open] is unchanged so tapping the notification
     * itself keeps doing exactly what it always did, for every owner,
     * Floating Jarvis on or off. The bubble's expanded content is a NEW
     * surface, so it gets to open somewhere more useful than "wherever the
     * app happened to be" - Home, ready to talk, the same place a tap on
     * the Overlay avatar reaches ([AvatarOverlayService.openApp]).
     *
     * UPDATED for bug audit 2026-09-27, phone finding #2 (owner's decision,
     * 2026-09-27: build the shortcut). This used to build
     * `NotificationCompat.BubbleMetadata.Builder(PendingIntent, IconCompat)`
     * on the reasoning that it "needs no associated shortcut - unlike the
     * older, messaging-style bubble builder". That reasoning was checked
     * against Android's own current docs (developer.android.com, the
     * bubbles and the people-and-conversations pages, both re-read
     * 2026-09-27) and does not hold: "If an app targets Android 11 (API
     * level 30) or higher, a notification doesn't appear as a bubble unless
     * it meets the conversation requirements" - and a conversation
     * notification's requirements include "the notification is associated
     * with a valid long-lived dynamic or cached sharing shortcut... by
     * calling `setShortcutId()` or `setShortcutInfo()`". That gate applies
     * no matter which `BubbleMetadata.Builder` constructor is used - the
     * `PendingIntent`/`Icon` one was never an exemption from it, only a
     * different way to supply the bubble's own icon and expand-intent when
     * a shortcut is NOT how the app wants to describe them. This app's
     * `minSdk` is 33, so every device it runs on is past that Android-11
     * gate; the old code would never reliably show a bubble on a real
     * phone. [publishBubbleShortcut] now publishes a long-lived dynamic
     * shortcut for "talking to Jarvis" and this function builds
     * `BubbleMetadata` from it via `Builder(shortcutId)` (`@RequiresApi(30)`,
     * fine at `minSdk` 33) - that constructor takes the bubble's icon and
     * expand-intent from the shortcut itself, so they are no longer built
     * here. [goForeground] pairs this with `setShortcutId()` on the
     * notification itself, matching the same id, which androidx's own
     * `BubbleMetadata` doc comment says is checked for a match once both
     * are set.
     *
     * KNOWN REMAINING GAP, left as found rather than routed around: the
     * SAME conversation-requirements page also requires the notification to
     * use `NotificationCompat.MessagingStyle`, unconditionally, not only for
     * apps that look like messaging apps. This notification does not use
     * it - it is a persistent status line ("listening for Hey Atlas..."),
     * not a chat message - and switching it to `MessagingStyle` is a real
     * redesign of what it looks like at all times, on or off Bubble mode,
     * which is outside this narrowly-scoped fix. So even with the shortcut
     * built and wired up correctly, Android may still decline to show this
     * as a bubble on a real Android 11+ phone; a `MessagingStyle` rework -
     * or an explicit owner decision not to do one - is the follow-up this
     * finding still leaves open.
     *
     * Built here and handed to [goForeground]'s own `NotificationCompat.Builder`
     * via `setBubbleMetadata` BEFORE that builder's `build()` runs:
     * `Notification.bubbleMetadata` has no public setter on an
     * already-built `Notification` (Kotlin sees it as a read-only property,
     * backed only by a getter), so it can never be attached after the fact
     * the way this function used to try to. Best-effort and null on
     * failure: a bubble that could not be built leaves the plain "hey
     * Jarvis" notification exactly as it already was, never a crash - the
     * same reasoning `runCatching` is used for everywhere else in this
     * file.
     *
     * Still gated by Android's OWN, separate "Allow bubbles" switch for this
     * app or channel, which nothing here can turn on
     * (`FloatingAvatarPlate.kt` only ever links to it) - so this can run
     * every time and still not show a bubble on a phone that has not also
     * flipped that switch.
     */
    private fun bubbleMetadata(): NotificationCompat.BubbleMetadata? {
        if (!publishBubbleShortcut()) return null
        return runCatching {
            NotificationCompat.BubbleMetadata.Builder(BUBBLE_SHORTCUT_ID)
                .setDesiredHeight(BUBBLE_HEIGHT_DP)
                .setAutoExpandBubble(false)
                .setSuppressNotification(false)
                .build()
        }.onFailure { Log.w(TAG, "could not build bubble metadata", it) }.getOrNull()
    }

    /**
     * The long-lived dynamic shortcut "talking to Jarvis" that
     * [bubbleMetadata] builds the bubble from (bug audit 2026-09-27, phone
     * finding #2). Its icon is the same launcher icon the bubble used to
     * pass directly (`ic_notification` is a status-bar-only mask, wrong
     * shape for a round avatar - see that icon's own file comment); its
     * intent matches the `PendingIntent` the bubble used to open directly:
     * [MainActivity] with [MainActivity.ACTION_START_VOICE].
     *
     * Republished every time [bubbleMetadata] runs (i.e. every
     * [goForeground] call while Bubble mode is on) rather than once ever:
     * that matches Android's own bubbles-guide sample, pushing is cheap and
     * idempotent for one shortcut id, and it means a shortcut lost to a
     * cleared-data or reinstalled app is simply republished the next time
     * Jarvis posts its notification, with nothing here needing to notice
     * that happened.
     *
     * Best-effort, like everywhere else in this file: `false` on failure
     * (a denied permission, the shortcut limit, a locked user) means
     * [bubbleMetadata] builds no bubble at all rather than one pointing at
     * a shortcut that was never actually published - `Builder(shortcutId)`
     * would still construct such a `BubbleMetadata` object without
     * complaint, but androidx's own doc comment for it says plainly no
     * bubble is ever produced from an unpublished shortcut, so returning it
     * here would be a silent no-op dressed up as success.
     */
    private fun publishBubbleShortcut(): Boolean = runCatching {
        val shortcut = ShortcutInfoCompat.Builder(this, BUBBLE_SHORTCUT_ID)
            .setLongLived(true)
            .setShortLabel(getString(R.string.app_name))
            .setIcon(IconCompat.createWithResource(this, R.mipmap.ic_launcher_round))
            .setIntent(
                Intent(this, MainActivity::class.java)
                    .setAction(MainActivity.ACTION_START_VOICE)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            )
            .build()
        // `pushDynamicShortcut` DOES return a real success flag (`boolean`
        // in its own androidx source, confirmed 2026-09-27 - an earlier
        // note here that it "returns Unit" was wrong, and had this call's
        // real answer thrown away behind a hardcoded `true`). `false` means
        // no exception, but no shortcut either - a rate limit or the
        // device's own shortcut-count cap - which is exactly the case this
        // function's own doc comment above says must not build a bubble.
        ShortcutManagerCompat.pushDynamicShortcut(this, shortcut)
    }.onFailure { Log.w(TAG, "could not publish the bubble's shortcut", it) }.getOrDefault(false)

    private fun readFully(rec: AudioRecord, buf: ShortArray): Boolean {
        var got = 0
        while (got < buf.size) {
            val n = rec.read(buf, got, buf.size - got)
            // A negative code, not an exception: a revoked permission or a
            // microphone taken by another app. Stop rather than spin.
            if (n <= 0) return false
            got += n
        }
        return true
    }

    @SuppressLint("MissingPermission") // hasMicPermission() is checked before this is reached
    private fun openRecorder(source: Int = MediaRecorder.AudioSource.VOICE_RECOGNITION): AudioRecord? {
        if (!hasMicPermission()) return null
        val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (min <= 0) return null
        val rec = runCatching {
            AudioRecord(
                // VOICE_RECOGNITION, the same source the talk button uses: the
                // un-processed path a voice-print check wants. Barge-in asks
                // for VOICE_COMMUNICATION instead - the path Android's echo
                // canceller works on - only while Atlas is speaking.
                source,
                RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                maxOf(min, WakeSpotter.CHUNK * 2) * 4,
            )
        }.getOrNull() ?: return null
        if (rec.state != AudioRecord.STATE_INITIALIZED) {
            rec.release()
            return null
        }
        return rec
    }

    private fun hasMicPermission(): Boolean =
        ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED

    private fun asset(dir: String, name: String): ByteArray =
        assets.open("$dir/$name").use { it.readBytes() }

    private fun fail(why: String) {
        running = false
        _state.value = WakeListen.Failed(why)
        stopSelf()
    }

    // ---------------------------------------------------------- notification

    private fun goForeground(text: String): Boolean {
        val stop = PendingIntent.getService(
            this,
            1,
            Intent(this, WakeWordService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val open = PendingIntent.getActivity(
            this,
            2,
            Intent(this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            // Stays on this phone unless the owner turned on "Show
            // notifications on a compatible watch" (Brain, off by default) -
            // Android bridges notifications to a paired device otherwise.
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.wake_listening_title))
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setOngoing(true)
            .setSilent(true)
            .setShowWhen(false)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(open)
            // Stopping is the safe direction, so it may be one tap from the
            // lock screen. (Nothing here can turn listening ON.)
            .addAction(0, getString(R.string.wake_stop), stop)
        // Bubble metadata is set on the BUILDER, before build() - a built
        // Notification has no public setter for it (see bubbleMetadata()'s
        // own doc comment for why this used to fail to compile). setShortcutId
        // here pairs with the same id bubbleMetadata() built the
        // BubbleMetadata from (bug audit 2026-09-27, phone finding #2) -
        // it's how a notification declares the shortcut association Android
        // requires for it to be treated as a conversation at all on API 30+,
        // and androidx's own BubbleMetadata doc comment says the two ids are
        // checked for a match once both are set, so this always matches.
        // KNOWN GAP, flagged rather than guessed at (Opus 5.5 re-check,
        // 2026-09-27): the shortcut publishBubbleShortcut() pushes is
        // `setLongLived(true)` on purpose (Android's own bubble
        // requirement), so it outlives Bubble mode being turned off and
        // likely sits in the launcher's long-press menu after that. Its
        // removal counterpart is a PLATFORM ShortcutManager method added in
        // API 30, not confirmed present on ShortcutManagerCompat as of the
        // androidx.core version this app pins (core-ktx 1.15.0) - calling
        // one that turns out not to exist would trade a cosmetic leftover
        // for a real compile failure, so this is left as a follow-up to
        // verify against a real SDK rather than shipped unverified.
        if (JarvisRuntime.settings.floatingAvatar.value == FloatingAvatarMode.BUBBLE) {
            bubbleMetadata()?.let { builder.setBubbleMetadata(it).setShortcutId(BUBBLE_SHORTCUT_ID) }
        }
        val notification: Notification = builder.build()
        return try {
            ServiceCompat.startForeground(
                this,
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE,
            )
            true
        } catch (e: Exception) {
            // Android 14+ refuses a microphone service started from the
            // background or without the permission. Said, never retried.
            Log.w(TAG, "startForeground refused", e)
            _state.value = WakeListen.Failed(
                "Android did not allow Atlas to listen (${e.javaClass.simpleName}). " +
                    "Open Atlas and switch listening on from there.",
            )
            running = false
            false
        }
    }

    companion object {
        private const val TAG = "JarvisWakeWord"
        const val CHANNEL_ID = "jarvis_wake"
        private const val NOTIFICATION_ID = NotificationIds.WAKE_WORD
        const val ACTION_STOP = "com.jarvis.client.STOP_WAKE_WORD"
        private const val ASSET_DIR = "wakeword"
        /** Smart Turn's model: `assets/turn/`. */
        private const val TURN_DIR = "turn"
        private const val RATE = WakeSpotter.SAMPLE_RATE
        /** How long to wait for words after "Hey Atlas" before sending the phrase alone. */
        private const val GRACE_SECONDS = 3f

        /** The log tag for "Hey Atlas" field-test lines (`adb logcat -s AtlasWake`). */
        private const val WAKE_LOG = "AtlasWake"

        /** The most kept while the PC checks a clip (Hold): a long question's worth. */
        private const val HOLD_SECONDS = 15f
        /** The clip's cap, under the desktop's 30 s. */
        private const val MAX_SECONDS = 17f
        /** The expanded bubble's height, in dp - Android clamps it to a sane range either way. */
        private const val BUBBLE_HEIGHT_DP = 480
        /**
         * The bubble's long-lived conversation shortcut (bug audit
         * 2026-09-27, phone finding #2) - see [publishBubbleShortcut] and
         * [bubbleMetadata]. Kept stable rather than regenerated: Android may
         * cache a long-lived shortcut even after this app stops
         * republishing it, and changing the id would only orphan that copy
         * rather than update it.
         */
        private const val BUBBLE_SHORTCUT_ID = "jarvis_bubble_conversation"

        private val _state = MutableStateFlow<WakeListen>(WakeListen.Off)

        /**
         * When the listening session now running began (`elapsedRealtime`), or
         * 0 while none is. The counters only add a session when it ends, so
         * the Voice plate adds this one's time on top (field test 2026-12-18,
         * finding 14: "Switched on for 0 min" while it had been on 39 min).
         */
        @Volatile
        var liveSinceMs: Long = 0L
            private set

        /** What this phone's listener is doing. The Checks screen reads it. */
        val state: StateFlow<WakeListen> = _state.asStateFlow()

        private val _mic = MutableStateFlow<Int?>(null)

        /** The `AudioDeviceInfo` type the wake recorder is routed to; null while off or unknown ([WakeMic]). */
        val mic: StateFlow<Int?> = _mic.asStateFlow()

        /** Call from the app's own screen only - Android refuses it from the background. */
        fun start(context: Context) {
            if (_state.value is WakeListen.Failed) _state.value = WakeListen.Off
            // The owner switched it on: remembered, so a restart can offer
            // ONE "tap to turn it back on" notice (data/WakeResume.kt) - and
            // that notice, if showing, has done its job.
            runCatching { JarvisRuntime.settings.phoneListeningWanted = true }
            WakeResumeNotifier.cancel(context)
            runCatching {
                ContextCompat.startForegroundService(context, Intent(context, WakeWordService::class.java))
            }.onFailure {
                Log.w(TAG, "could not start", it)
                _state.value = WakeListen.Failed("Android did not allow Atlas to listen (${it.javaClass.simpleName}).")
            }
        }

        fun stop(context: Context) {
            if (_state.value !is WakeListen.Failed) _state.value = WakeListen.Off
            forgetWanted(context)
            runCatching {
                context.startService(Intent(context, WakeWordService::class.java).setAction(ACTION_STOP))
            }
        }

        /** Listening was stopped on purpose: no restart notice, and none showing. */
        private fun forgetWanted(context: Context) {
            runCatching {
                if (JarvisRuntime.isInitialized) JarvisRuntime.settings.phoneListeningWanted = false
            }
            WakeResumeNotifier.cancel(context)
        }

        fun ensureChannel(context: Context) {
            val manager = ContextCompat.getSystemService(context, NotificationManager::class.java) ?: return
            manager.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID,
                    context.getString(R.string.channel_wake_name),
                    // Low: a status line for as long as the microphone is
                    // open, never a sound.
                    NotificationManager.IMPORTANCE_LOW,
                ).apply {
                    description = context.getString(R.string.channel_wake_desc)
                    setShowBadge(false)
                    // "Floating Jarvis: Bubble" (data/FloatingAvatar.kt) turns
                    // this same notification into a bubble - the channel has
                    // to allow it too, or Android drops the bubble metadata
                    // below without a word. Harmless with Floating Jarvis
                    // off: allowing bubbles on a channel does not make one
                    // appear by itself, and Android's own separate per-app
                    // "Allow bubbles" switch (`FloatingAvatarPlate.kt` links
                    // to it) still has the last word.
                    setAllowBubbles(true)
                },
            )
        }
    }
}

/** What the phone's "Hey Atlas" listener is doing. */
sealed interface WakeListen {
    data object Off : WakeListen
    data object Starting : WakeListen
    data object Listening : WakeListen
    /** It heard "Hey Atlas" and is recording or sending the sentence. */
    data object Heard : WakeListen
    /** The talk button has the microphone. */
    data object Paused : WakeListen
    data class Failed(val why: String) : WakeListen

    /** The microphone is (or may be) open. */
    val on: Boolean get() = this != Off && this !is Failed
}
