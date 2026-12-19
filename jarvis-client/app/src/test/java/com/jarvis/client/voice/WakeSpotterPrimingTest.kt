package com.jarvis.client.voice

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import kotlin.math.exp
import kotlin.random.Random

/**
 * The spotter's start-up priming (4 s of silence through the mel and
 * embedding models) is worked out once per set of models, not on every
 * reset - and starting from the kept copy scores exactly as before.
 */
class WakeSpotterPrimingTest {

    /** Shape-correct stand-in that counts the priming calls. */
    private class CountingModels : WakeModels {
        var bigMelRuns = 0
        var batchRuns = 0

        override fun melspec(samples: FloatArray): Array<FloatArray> {
            if (samples.size > WakeSpotter.MEL_INPUT) bigMelRuns++
            val n = (samples.size - 512) / 160 + 1
            return Array(n) { i ->
                var sum = 0f
                for (k in i * 160 until i * 160 + 512) sum += samples[k]
                FloatArray(WakeSpotter.MEL_BINS) { sum / 512f / 1000f + 0.01f * i % 3 }
            }
        }

        override fun embed(frames: Array<FloatArray>): FloatArray {
            var sum = 0f
            for (f in frames) sum += f[0]
            return FloatArray(WakeSpotter.EMB_SIZE) { sum / frames.size + it * 0.001f }
        }

        override fun embedMany(windows: List<Array<FloatArray>>): List<FloatArray> {
            batchRuns++
            return windows.map { embed(it) }
        }

        override fun score(feats: Array<FloatArray>): Float =
            (1 / (1 + exp(-(feats.last()[0] + feats.first()[1]).toDouble()))).toFloat()

        override fun close() = Unit
    }

    private fun noise(n: Int, seed: Int): ShortArray {
        val r = Random(seed)
        return ShortArray(n) { r.nextInt(-6000, 6000).toShort() }
    }

    @Test
    fun `priming runs once per set of models, however often it resets`() {
        val models = CountingModels()
        val spotter = WakeSpotter(models)
        spotter.feed(noise(16_000, 1))
        repeat(5) { spotter.reset() }
        WakeSpotter(models).reset() // a second listener on the same models (barge-in)
        assertEquals(1, models.bigMelRuns)
        assertEquals(1, models.batchRuns)
    }

    @Test
    fun `a reset from the kept priming scores exactly like a fresh start`() {
        val x = noise(16_000 * 2, 7)
        // Fresh models: priming worked out from scratch.
        val fresh = WakeSpotter(CountingModels()).feed(x)
        // Same models reused after audio went through: priming from the cache.
        val models = CountingModels()
        val spotter = WakeSpotter(models)
        spotter.feed(noise(16_000, 3))
        spotter.reset()
        assertArrayEquals(fresh, spotter.feed(x), 0f)
        assertArrayEquals(fresh, WakeSpotter(models).feed(x), 0f)
    }

    @Test
    fun `the kept priming is not changed by listening`() {
        val models = CountingModels()
        val before = WakeSpotter.primed(models).map { it.copyOf() }
        val spotter = WakeSpotter(models)
        repeat(3) {
            spotter.feed(noise(16_000, 10 + it))
            spotter.reset()
        }
        val after = WakeSpotter.primed(models)
        assertEquals(before.size, after.size)
        for (i in before.indices) assertArrayEquals(before[i], after[i], 0f)
        assertEquals(WakeSpotter.EMB_WINDOW, after.size)
    }
}
