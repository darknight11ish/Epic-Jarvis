package com.jarvis.client.voice

import kotlin.math.roundToInt

/**
 * Settings, Voice, "Test my microphone" (2026-12-30): about five seconds of
 * quiet, about twelve of talking, then one plain verdict.
 *
 * LOUDNESS ONLY: this sees one number (the RMS) for each short piece of sound,
 * never the sound. The bar is the listener's own ([WakeClip.SteadyNoise]).
 * The desktop has the same rule (mic_test.rs) and the same words
 * (mic-test.js); its tests/mic-test.mjs holds the two equal.
 *
 * Pure: no Android types. `VoiceSession.testMicrophone` runs it through the
 * talk button's recorder and drops the clip that recorder hands back.
 */
object MicTest {
    const val QUIET_SECONDS = 5f
    const val TALK_SECONDS = 12f

    const val TITLE = "Test my microphone"
    const val DETAIL =
        "Takes about 20 seconds: stay quiet first, then talk normally. It compares how loud your " +
            "voice is with how loud the room is. Nothing is kept or sent."

    enum class Part(val words: String) {
        OPENING("Opening the microphone…"),
        QUIET("Stay quiet, so Atlas can hear the room."),
        TALK("Now talk normally, from where you usually are."),
    }

    enum class Verdict(val words: String) {
        TOO_QUIET(
            "Too quiet: Atlas would not hear you. Move closer, speak up, or turn down whatever is " +
                "making noise. Then test again.",
        ),
        ONLY_JUST("Only just: move closer or quieten the room."),
        GOOD("Good: your voice stands out from the room."),

        /** Every sample was exactly zero: Android gives an app that when access is off. */
        SILENT(
            "The microphone gave no sound at all. Check that microphone access is on in Android's " +
                "quick settings, then test again.",
        ),
    }

    /** What to draw while the test runs. */
    data class Now(val part: Part, val secondsLeft: Int = 0, val level: Float = 0f)

    /** How a test ended: one sentence to show. */
    data class Outcome(val words: String, val needsPermission: Boolean = false)

    const val STOPPED = "The microphone stopped before the test finished. Test again."
    const val NEEDS_PERMISSION = "Atlas needs the microphone for this. Tap Allow the microphone below."

    fun secondsLine(seconds: Int): String = if (seconds == 1) "1 second left" else "$seconds seconds left"

    /** The value [part] of the way up the sorted [levels] (0.5 is the median). */
    fun percentile(levels: List<Float>, part: Float): Float {
        if (levels.isEmpty()) return 0f
        return levels.sorted()[(levels.lastIndex * part).roundToInt()]
    }

    /** Would Atlas tell this voice from this room? */
    fun judge(quiet: List<Float>, talking: List<Float>): Verdict {
        if ((quiet + talking).all { it == 0f }) return Verdict.SILENT
        val bar = WakeClip.SteadyNoise.barFor(percentile(quiet, 0.5f))
        val voice = percentile(talking, 0.75f)
        return when {
            voice < bar -> Verdict.TOO_QUIET
            voice < 2f * bar -> Verdict.ONLY_JUST
            else -> Verdict.GOOD
        }
    }

    /** Takes one level per piece of sound and says where the test is. */
    class Meter {
        private val quiet = mutableListOf<Float>()
        private val talking = mutableListOf<Float>()

        /** [atSeconds]: how much sound the test has had, this piece included. */
        fun push(level: Float, atSeconds: Float): Now {
            if (atSeconds <= QUIET_SECONDS) quiet += level else talking += level
            done = atSeconds >= QUIET_SECONDS + TALK_SECONDS
            val part = if (atSeconds < QUIET_SECONDS) Part.QUIET else Part.TALK
            val end = if (part == Part.QUIET) QUIET_SECONDS else QUIET_SECONDS + TALK_SECONDS
            val left = kotlin.math.ceil(end - atSeconds).toInt().coerceAtLeast(0)
            return Now(part, left, (level * 4f).coerceAtMost(1f))
        }

        var done = false
            private set

        fun outcome(): Outcome = Outcome(if (done) judge(quiet, talking).words else STOPPED)
    }
}
