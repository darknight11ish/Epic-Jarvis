package com.jarvis.client.face

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.log2
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Finding the beat in what the phone plays: the same steps as the desktop's
 * beat.rs, which says how it works, held to it by shared cases
 * (music-beat-cases.json, MusicBeatTest and beat.rs's own tests). Pure: numbers
 * in, a speed and the time of a beat out.
 *
 * What it keeps is eight seconds of one number for each fiftieth of a second
 * (how suddenly it just got louder). No sound can be made from that, it is never
 * written down, and [clear] drops it.
 */
class MusicBeat(private val fps: Float = FPS) {
    /** [ago]: seconds before the newest hop that the last beat fell; [energy]: how lively, 0..1. */
    data class Found(val bpm: Float, val ago: Float, val energy: Float, val sure: Float)

    private val spikes = FloatArray((WINDOW_S * fps).toInt())
    private var n = 0
    private val was = FloatArray(3)
    private var mean = 0f
    private var quiet = 0f
    private var heard = 0f
    private var since = 0f
    private var bpm = 0f
    private var other = 0f
    private var otherLooks = 0
    private var good = 0
    private var bad = 0
    private var on = false
    private var energy = 0.5f
    private var sure = 0f
    private var ago = 0f

    /** Forgets everything heard. */
    fun clear() {
        spikes.fill(0f); was.fill(0f)
        n = 0; mean = 0f; quiet = 0f; heard = 0f; since = 0f; bpm = 0f; other = 0f; otherLooks = 0; good = 0; bad = 0
        on = false; energy = 0.5f; sure = 0f; ago = 0f
    }

    /** One hop: the loudness (RMS) of its low, middle and high parts. True when there is something new to say ([beat]). */
    fun push(bands: FloatArray): Boolean {
        val dt = 1f / fps
        val loud = max(0f, max(bands[0], max(bands[1], bands[2])))
        if (loud < HUSH) {
            quiet += dt
            if (quiet >= HUSH_S && n > 0) {
                val wasOn = on
                clear()
                quiet = HUSH_S
                return wasOn
            }
        } else {
            quiet = 0f
        }
        if (n == 0 && loud < HUSH) return false
        var spike = 0f
        for (i in 0..2) {
            val y = ln(1f + 300f * max(0f, bands[i]))
            spike += WEIGHT[i] * max(0f, y - was[i])
            // Falls slowly, so a wobble inside one note is not a second note.
            was[i] += (y - was[i]) * (if (y > was[i]) 1f else 1f - exp(-dt / 0.05f))
        }
        if (n == 0) spike = 0f
        spikes[n % spikes.size] = spike
        n++
        mean += (spike - mean) * min(1f, max(dt, 1f / n))
        heard += dt; ago += dt; since += dt
        if (since < LOOK_EVERY_S || heard < FIRST_S) return false
        since = 0f
        return look()
    }

    /** The beat now, or null while nothing steady is playing. */
    fun beat(): Found? = if (on) Found(bpm, ago % (60f / bpm), energy, sure) else null

    private fun look(): Boolean {
        val x = line()
        var zero = 0f
        for (v in x) zero += v * v
        zero /= x.size
        if (zero <= 1e-9f) return judge(0f)
        // How alike the line is to itself `lag` hops later, for every lag needed.
        val alike = FloatArray(min((60f / BPM_LOW * fps).toInt() * 4 + 2, x.size * 3 / 4)) { lag ->
            var s = 0f
            for (i in lag until x.size) s += x[i] * x[i - lag]
            s / (x.size - lag) / zero
        }
        fun at(lag: Float): Float? {
            val i = floor(lag).toInt()
            return if (i + 1 < alike.size) alike[i] + (alike[i + 1] - alike[i]) * (lag - i) else null
        }
        fun comb(b: Float): Float {
            var sum = 0f
            var c = 0
            for (k in 1..4) at(k * 60f / b * fps)?.let { sum += it; c++ }
            return if (c > 1) sum / c else 0f
        }
        fun liked(b: Float): Float { val q = log2(b / BPM_LIKELY) / SPREAD; return exp(-0.5f * q * q) }
        var best = 0f
        var score = -Float.MAX_VALUE
        var b = BPM_LOW
        while (b <= BPM_HIGH) {
            val s = comb(b) * liked(b) * (if (bpm > 0f && abs(b / bpm - 1f) < 0.03f) 1.12f else 1f)
            if (s > score) { best = b; score = s }
            b *= 1.006f
        }
        // A slow song's in-between notes are not beats: when every second one
        // stands out clearly, the slower speed is the one people nod to.
        val one = at(60f / best * fps) ?: 0f
        val two = at(120f / best * fps) ?: 0f
        if (best > 128f && one < 0.86f * two) best *= 0.5f
        val sureNow = comb(best)
        if (bpm == 0f || !on || abs(best / bpm - 1f) < 0.04f) {
            val k = if (bpm > 0f && abs(best / bpm - 1f) < 0.04f) 0.5f else 1f
            bpm = if (bpm > 0f) bpm + (best - bpm) * k else best
            otherLooks = 0
        } else {
            // Another speed has to be the best three looks running.
            otherLooks = if (abs(best / other - 1f) < 0.04f) otherLooks + 1 else 1
            other = best
            if (otherLooks >= 3) { bpm = best; otherLooks = 0 }
        }
        phase(x)
        // Lively: quick, and with a good deal of low end moving in it.
        val quick = ((bpm - 66f) / 74f).coerceIn(0f, 1f)
        val punch = (mean * fps / 9f).coerceIn(0f, 1f)
        energy += ((0.10f + 0.60f * quick + 0.30f * punch).coerceIn(0f, 1f) - energy) * 0.3f
        return judge(sureNow)
    }

    /** The spikes oldest first, less what is usual around them, softened a little. */
    private fun line(): FloatArray {
        val have = min(n, spikes.size)
        val raw = FloatArray(have) { min(spikes[(n - have + it) % spikes.size], 8f * mean) }
        val half = (0.4f * fps).toInt()
        var sum = 0f
        for (i in 0 until min(half, have)) sum += raw[i]
        val out = FloatArray(have)
        for (i in 0 until have) {
            if (i + half < have) sum += raw[i + half]
            if (i > half) sum -= raw[i - half - 1]
            val c = min(i + half, have - 1) + 1 - max(i - half, 0)
            out[i] = max(0f, raw[i] - sum / c)
        }
        var m = 0f
        for (v in out) m += v
        m /= have
        return FloatArray(have) { 0.25f * out[max(it - 1, 0)] + 0.5f * out[it] + 0.25f * out[min(it + 1, have - 1)] - m }
    }

    /** Slides a comb of beats along the newest seconds, and nudges the speed to what fits best there. */
    private fun phase(x: FloatArray) {
        val last = x.size - 1
        var best = -Float.MAX_VALUE
        var back0 = 0f
        var to = bpm
        for (i in -4..4) {
            val b = bpm * (1f + 0.004f * i)
            val step = 60f / b * fps
            var back = 0f
            while (back < step) {
                var sum = 0f
                var weight = 0f
                var w = 1f
                var p = back
                while (p <= last - 1f) {
                    val q = last - p
                    val j = floor(q).toInt()
                    sum += w * (x[j] + (x[min(j + 1, last)] - x[j]) * (q - j))
                    weight += w
                    w *= 0.90f
                    p += step
                }
                val s = sum / weight * (1f - 0.01f * abs(i))
                if (s > best) { best = s; back0 = back; to = b }
                back += 0.5f
            }
        }
        // (Half a hop: a rise is seen in the hop after it began.)
        ago = (back0 + 0.5f) / fps
        bpm += (to - bpm) * 0.5f
    }

    private fun judge(s: Float): Boolean {
        sure = s
        val wasOn = on
        // (A very steady one counts double: it starts a second sooner.)
        good = if (s >= SURE_ON) good + (if (s > 0.45f) 2 else 1) else 0
        bad = if (s < SURE_OFF) bad + 1 else 0
        if (!on && good >= LOOKS_ON) on = true
        if (on && bad >= LOOKS_OFF) on = false
        return on || wasOn
    }

    companion object {
        /** Hops a second on the phone: about as often as Android has a new stretch of sound to show. */
        const val FPS = 50f
        private const val WINDOW_S = 8f
        private const val FIRST_S = 4f
        private const val LOOK_EVERY_S = 0.5f
        private const val BPM_LOW = 60f
        private const val BPM_HIGH = 180f
        private const val BPM_LIKELY = 104f
        private const val SPREAD = 0.75f
        private const val SURE_ON = 0.25f
        private const val SURE_OFF = 0.15f
        private const val LOOKS_ON = 4
        private const val LOOKS_OFF = 7
        private const val HUSH = 0.0012f
        private const val HUSH_S = 1.2f
        private val WEIGHT = floatArrayOf(1.3f, 1f, 0.7f)

        /**
         * One stretch of sound as Android's Visualizer hands it over ([bytes]:
         * 8 bits, 128 is silence; [rate]: samples a second) to the loudness of
         * its low, middle and high parts, into [out]. The stretch is read once
         * and not kept.
         */
        fun bands(bytes: ByteArray, rate: Int, out: FloatArray) {
            fun v(i: Int) = ((bytes[i].toInt() and 0xFF) - 128) / 128f
            val r = max(rate, 8_000).toFloat()
            val kLow = 1f - exp(-2f * PI.toFloat() * 150f / r)
            val kMid = 1f - exp(-2f * PI.toFloat() * 2_000f / r)
            // Each stretch stands alone, so the filters start settled on its first sample.
            var low = v(0)
            var mid = low
            var a = 0f
            var b = 0f
            var c = 0f
            for (i in bytes.indices) {
                val s = v(i)
                low += (s - low) * kLow
                mid += (s - mid) * kMid
                a += low * low; b += (mid - low) * (mid - low); c += (s - mid) * (s - mid)
            }
            out[0] = sqrt(a / bytes.size); out[1] = sqrt(b / bytes.size); out[2] = sqrt(c / bytes.size)
        }
    }
}
