package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** "Did it nearly hear me?" (field test, 2026-12-13): near misses, counted from scores only. */
class NearMissTest {
    private fun run(n: NearMiss, scores: List<Float>, threshold: Float = 0.5f): List<Float> =
        scores.mapNotNull { n.step(it, threshold) }

    @Test
    fun aRunJustUnderTheBarIsOneNearMissWithItsPeak() {
        val got = run(NearMiss(), listOf(0.0f, 0.3f, 0.45f, 0.4f) + List(6) { 0.01f })
        assertEquals(listOf(0.45f), got)
    }

    @Test
    fun aWakeIsNotANearMiss() {
        val got = run(NearMiss(), listOf(0.3f, 0.45f, 0.7f) + List(10) { 0.0f })
        assertEquals(emptyList<Float>(), got)
    }

    @Test
    fun scoresFarUnderTheBarAreNothing() {
        assertEquals(emptyList<Float>(), run(NearMiss(), List(20) { 0.2f }))
    }

    @Test
    fun itEndsOnlyAfterHalfASecondUnder() {
        val n = NearMiss()
        assertNull(n.step(0.4f, 0.5f))
        repeat(NearMiss.QUIET_STEPS - 1) { assertNull(n.step(0.0f, 0.5f)) }
        assertEquals(0.4f, n.step(0.0f, 0.5f))
    }

    @Test
    fun twoSeparateRunsAreTwo() {
        val gap = List(6) { 0.0f }
        assertEquals(listOf(0.3f, 0.4f), run(NearMiss(), listOf(0.3f) + gap + listOf(0.4f) + gap))
    }

    @Test
    fun followsTheBarItIsGiven() {
        // With a bar of 0.8, 0.45 is not "close" (under 0.4 would be nothing either way).
        assertEquals(emptyList<Float>(), run(NearMiss(), listOf(0.35f) + List(6) { 0f }, threshold = 0.8f))
        assertEquals(listOf(0.6f), run(NearMiss(), listOf(0.6f) + List(6) { 0f }, threshold = 0.8f))
    }

    @Test
    fun resetForgetsARunInProgress() {
        val n = NearMiss()
        n.step(0.45f, 0.5f)
        n.reset()
        assertEquals(emptyList<Float>(), run(n, List(10) { 0.0f }))
    }
}
