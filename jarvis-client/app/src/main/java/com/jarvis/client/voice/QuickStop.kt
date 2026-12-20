package com.jarvis.client.voice

/**
 * Quick phrase "Stop" (2026-12-15, the owner's "Would this be addable to
 * atlas?" about Google Assistant's "Quick phrases"): while an Atlas alarm is
 * RINGING on this phone, saying "stop" - without "Hey Atlas" first - silences
 * it. OFF by default, this phone's own switch.
 *
 * It reuses the stop word that already interrupts Atlas while it talks
 * ([StopHead], [BargeIn]): the same tiny model on the same sound fingerprint
 * the "Hey Atlas" spotter computes anyway. It hears one number, not words, so
 * this is not speech-to-text. What it does is exactly what the ringing
 * notification's own Stop button does (`ScheduleNotifier.stopRinging`):
 * silence and remove that notification, and nothing else. Nothing is sent to
 * the PC and nothing is approved.
 *
 * ARMED ONLY WHILE SOMETHING RINGS. With nothing ringing the stop head is not
 * even scored, so an ordinary "stop" in conversation can do nothing at all.
 * While Atlas itself is talking the existing [BargeIn] rules apply unchanged
 * ("stop" silences Atlas's voice, nothing more).
 *
 * Pure Kotlin: `QuickStopTest` runs it on a plain JVM.
 */
object QuickStop {

    /** What one 80 ms step does while this phone listens for "Hey Atlas". */
    enum class Action { NONE, STOP_RINGING }

    /**
     * The rule, side by side with [BargeIn.decide]:
     *  - the switch is off, or nothing is ringing: nothing;
     *  - Atlas is talking: nothing here ([BargeIn] owns that moment, and its
     *    "stop" silences Atlas only);
     *  - "Hey Atlas" heard in the same step: nothing here - the wake word goes
     *    through every check as it always does;
     *  - otherwise "stop" at or above the threshold silences the ringing.
     */
    fun decide(
        enabled: Boolean,
        ringing: Boolean,
        atlasSpeaking: Boolean,
        stopScore: Float,
        wakeScore: Float,
        stopThreshold: Float,
        wakeThreshold: Float,
    ): Action = when {
        !enabled || !ringing -> Action.NONE
        atlasSpeaking -> Action.NONE
        wakeScore >= wakeThreshold -> Action.NONE
        stopScore >= stopThreshold -> Action.STOP_RINGING
        else -> Action.NONE
    }

    // ---- the words on the Settings switch ---------------------------------

    const val NAME = "Quick phrase: say \"Stop\" to silence a ringing alarm"

    /** Google shows the same warning beside its own quick phrases. */
    const val NOTE =
        "It may also go off by mistake, if a word that sounds like \"stop\" is said nearby " +
            "while an alarm rings. (A timer on this phone chimes once rather than ringing, so " +
            "there is nothing to stop.)"

    fun describe(on: Boolean): String = if (on) {
        "On: while an Atlas alarm, urgent \"tell me when\" or \"ring my phone\" is ringing, say " +
            "\"Stop\" - no \"Hey Atlas\" needed - and it stops, like pressing its Stop button. " +
            "Works while this phone is listening for \"Hey Atlas\". Nothing is sent to your PC."
    } else {
        "Off: a ringing alarm stops with the Stop button on its notification."
    }

    const val TURN_ON = "Let me say \"Stop\""
    const val TURN_OFF = "Only stop with the button"

    // ---- by chat and by voice ---------------------------------------------

    enum class Change { ON, OFF, ASK }

    const val SAID_ON =
        "Quick stop is on: while an Atlas alarm rings on this phone, just say \"Stop\" to " +
            "silence it. It works while this phone is listening for \"Hey Atlas\", and it may " +
            "now and then go off by mistake on a word that sounds like \"stop\"."
    const val SAID_OFF =
        "Quick stop is off: a ringing alarm stops with the Stop button on its notification."

    fun stateLine(on: Boolean): String = if (on) {
        "Yes - while an Atlas alarm rings on this phone, saying \"Stop\" silences it. Say " +
            "\"turn off quick stop\" to change that."
    } else {
        "No - a ringing alarm stops only with its Stop button. Say \"turn on quick stop\" to " +
            "change that."
    }

    private val NAMES = listOf("quick stop", "quick stop phrase", "quick phrases", "quick phrase stop")

    /** Every whole sentence, built from a few patterns so the spellings stay in step. */
    private val PHRASES: Map<String, Change> = buildMap {
        for (n in NAMES) {
            listOf("turn on $n", "switch on $n", "enable $n", "$n on", "start $n", "use $n")
                .forEach { put(it, Change.ON) }
            listOf("turn off $n", "switch off $n", "disable $n", "$n off", "dont use $n",
                "don't use $n", "do not use $n")
                .forEach { put(it, Change.OFF) }
            listOf("is $n on", "is $n turned on", "do i have $n on", "is $n enabled")
                .forEach { put(it, Change.ASK) }
        }
        put("let me say stop to stop an alarm", Change.ON)
        put("let me say stop to silence an alarm", Change.ON)
        put("stop alarms when i say stop", Change.ON)
        put("dont stop alarms when i say stop", Change.OFF)
        put("don't stop alarms when i say stop", Change.OFF)
    }

    private val WAKE = Regex("""^(hey\s+(atlas|jarvis)|atlas|jarvis)\s*[,:;-]?\s*""")

    /** The change one sentence asks for, or null when it is an ordinary sentence. */
    fun command(text: String?): Change? {
        val said = ReadMemoriesCommand.normalise(text?.replace('’', '\''))
        if (said.isEmpty()) return null
        PHRASES[said]?.let { return it }
        val asked = said.replaceFirst(WAKE, "").trim()
        if (asked.isEmpty() || asked == said) return null
        return PHRASES[asked]
    }
}

/**
 * The listener's half of [QuickStop], with no Android in it: one per
 * "Hey Atlas" listening session, called once per microphone buffer.
 *
 * [ringingNow] asks Android which Atlas notifications are ringing - a call
 * into the system, so it is asked at most once every [recheckMs], and only
 * while the switch is on. [enabled] is the switch, read every buffer (a
 * memory read). Times are any monotonic clock (`SystemClock.elapsedRealtime()`
 * on the phone).
 */
class QuickStopListener(
    private val enabled: () -> Boolean,
    private val ringingNow: () -> Boolean,
    private val recheckMs: Long = RECHECK_MS,
    private val quietAfterMs: Long = QUIET_AFTER_MS,
) {
    private var checkedAt: Long? = null
    private var ringing = false
    private var firedAt: Long? = null
    private val stops = ArrayList<Float>(4)

    /**
     * Before the wake spotter is fed: the callback that scores each new
     * window with [score], or null when nothing should be scored - the
     * switch is off, nothing rings, there is no stop model, or a "stop" was
     * just acted on (the model can still hear that same word for about two
     * seconds; see [RecentSpeech.WINDOW_MS]).
     */
    fun begin(now: Long, score: ((Array<FloatArray>) -> Float)?): ((Array<FloatArray>) -> Unit)? {
        stops.clear()
        if (score == null || !enabled()) {
            checkedAt = null
            ringing = false
            return null
        }
        if (firedAt?.let { now - it < quietAfterMs } == true) return null
        val last = checkedAt
        if (last == null || now - last >= recheckMs) {
            ringing = ringingNow()
            checkedAt = now
        }
        if (!ringing) return null
        return { w -> stops.add(score(w)) }
    }

    /**
     * After the spotter: true when what was heard in this buffer should
     * silence the ringing now. [wakes] are the spotter's scores for the same
     * buffer; "Hey Atlas" anywhere in it wins.
     */
    fun end(now: Long, wakes: FloatArray, wakeThreshold: Float, stopThreshold: Float = StopHead.THRESHOLD): Boolean {
        if (stops.isEmpty()) return false
        val wake = wakes.maxOrNull() ?: 0f
        val stop = stops.max()
        stops.clear()
        val action = QuickStop.decide(
            enabled = true,
            ringing = ringing,
            atlasSpeaking = false, // this listener runs only while Atlas is silent
            stopScore = stop,
            wakeScore = wake,
            stopThreshold = stopThreshold,
            wakeThreshold = wakeThreshold,
        )
        if (action != QuickStop.Action.STOP_RINGING) return false
        firedAt = now
        // Asked afresh next time: a new alarm may start at any moment.
        checkedAt = null
        ringing = false
        return true
    }

    companion object {
        /** How often Android is asked what is ringing, while the switch is on. */
        const val RECHECK_MS = 1_000L

        /** After acting on a "stop": the same word is not acted on twice. */
        const val QUIET_AFTER_MS = RecentSpeech.WINDOW_MS
    }
}
