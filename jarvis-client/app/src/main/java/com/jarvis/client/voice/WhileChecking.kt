package com.jarvis.client.voice

import com.jarvis.client.audio.Wav

/**
 * What the owner says while the PC is still checking their "Hey Atlas".
 *
 * WHY (field test, 2026-12-13). "Hey Atlas", a pause, then a question failed
 * every time. The phone cut the "Hey Atlas" clip at the pause, switched its
 * microphone OFF, and waited for the PC (phrase, voice print, words: about a
 * second or two). Only when the PC said "awake, go on" did it switch the
 * microphone back on - so the start of the question, or all of a short one,
 * fell into the time the microphone was off.
 *
 * Now the microphone stays on while the PC checks, and what it hears is held
 * here, in memory only. If the PC answers "awake" it becomes the start of the
 * next clip, which still goes through every check on the PC (the owner's
 * voice included). For any other answer it is dropped unsent. Nothing is
 * spotted, written or turned into words here.
 *
 * Pure Kotlin, so `WhileCheckingTest` holds the rules on a plain JVM.
 */
class WhileChecking(private val capSamples: Int) {
    private var out = ShortArray(minOf(capSamples.coerceAtLeast(0), INITIAL))

    /** Samples held so far. */
    var count = 0
        private set

    /** True once [capSamples] are held; [push] keeps nothing more. */
    val full: Boolean get() = count >= capSamples

    /** Keeps the first [n] samples of [buf] (as many as fit). False once full. */
    fun push(buf: ShortArray, n: Int = buf.size): Boolean {
        val take = minOf(n, buf.size, capSamples - count)
        if (take <= 0) return false
        if (count + take > out.size) {
            out = out.copyOf(minOf(capSamples, maxOf(count + take, out.size * 2)))
        }
        System.arraycopy(buf, 0, out, count, take)
        count += take
        return count < capSamples
    }

    /** Everything held, and the holder emptied. */
    fun take(): ShortArray = out.copyOf(count).also { drop() }

    /** Forgets everything held - the PC did not say "awake". */
    fun drop() {
        out = ShortArray(0)
        count = 0
    }

    companion object {
        private const val INITIAL = 16_000

        /**
         * Plays [audio] (heard while the PC checked) through [end], [chunk]
         * samples at a time, as if it were being heard now - so a question
         * the owner already FINISHED during the check ends the clip at once,
         * instead of the phone waiting the whole "go on" window for speech
         * that has already been said.
         *
         * [ask] is Smart Turn's "finished?" for the first `count` samples,
         * asked when [end] asks; null when the model is not in use.
         *
         * Returns the sample count at which the sentence ended, or -1 when it
         * is still going (keep recording from the microphone).
         */
        fun replay(
            end: TurnEnd,
            audio: ShortArray,
            chunk: Int,
            rate: Int,
            ask: ((Int) -> Boolean)?,
        ): Int {
            if (chunk <= 0 || rate <= 0) return -1
            val seconds = chunk / rate.toFloat()
            val step = ShortArray(chunk)
            var at = 0
            while (at + chunk <= audio.size) {
                System.arraycopy(audio, at, step, 0, chunk)
                at += chunk
                when (end.push(Wav.rms(step, chunk), seconds)) {
                    TurnEnd.Step.END -> return at
                    TurnEnd.Step.ASK -> if (ask != null && end.answer(ask(at)) == TurnEnd.Step.END) return at
                    TurnEnd.Step.LISTEN -> Unit
                }
            }
            return -1
        }
    }
}
