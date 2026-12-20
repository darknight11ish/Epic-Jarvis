package com.jarvis.client

import com.jarvis.client.face.ApprovalLook
import com.jarvis.client.face.Binding
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.CLOCK_SWEEP
import com.jarvis.client.face.CLOCK_TICK
import com.jarvis.client.face.Palette
import com.jarvis.client.face.Params
import com.jarvis.client.face.Pattern
import com.jarvis.client.face.TICK_STEPS
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * [ApprovalLook]: the owner's three ways to show "waiting for your yes"
 * (2026-12-14, "Can you build all 3 options and I can choose which one I
 * want"). The desktop's copy of the same table is checked against this file
 * by `jarvis-desktop/tests/approval-look.mjs`.
 */
class ApprovalLookTest {

    @Test
    fun `the default is the ticking clock, and it is what the shipped colours already show`() {
        assertEquals(ApprovalLook.TICK, ApprovalLook.DEFAULT)
        assertEquals(ApprovalLook.TICK, ApprovalLook.of(Bindings.DEFAULTS))
        assertTrue(ApprovalLook.ticks(Bindings.DEFAULTS.of(FaceState.APPROVAL)))
    }

    @Test
    fun `the three looks, by id`() {
        assertEquals(listOf("tick", "green-approval", "green-listening"), ApprovalLook.entries.map { it.id })
        ApprovalLook.entries.forEach {
            assertEquals(it, ApprovalLook.byId(it.id))
            assertTrue("${it.id} uses real palette colours", Palette.byId.containsKey(it.approvalColour))
            assertTrue("${it.id} uses real palette colours", Palette.byId.containsKey(it.listeningColour))
        }
        assertNull(ApprovalLook.byId("nope"))
    }

    @Test
    fun `picking a look reads back as that look`() {
        ApprovalLook.entries.forEach { look ->
            val b = ApprovalLook.apply(Bindings.DEFAULTS, look)
            assertEquals(look, ApprovalLook.of(b))
            assertEquals(Palette.byId.getValue(look.approvalColour), b.of(FaceState.APPROVAL).color)
            assertEquals(Palette.byId.getValue(look.listeningColour), b.of(FaceState.LISTENING).color)
            assertEquals(look.clock, b.of(FaceState.APPROVAL).params.clock)
            assertNull("listening gets no clock", b.of(FaceState.LISTENING).params.clock)
        }
    }

    @Test
    fun `a look changes only approval and listening, and keeps their patterns`() {
        val b = ApprovalLook.apply(Bindings.DEFAULTS, ApprovalLook.GREEN_APPROVAL)
        FaceState.entries
            .filter { it != FaceState.APPROVAL && it != FaceState.LISTENING }
            .forEach { assertEquals(it.name, Bindings.DEFAULTS.of(it), b.of(it)) }
        assertEquals(Pattern.PULSE, b.of(FaceState.APPROVAL).pattern)
        assertEquals(Pattern.SOLID, b.of(FaceState.LISTENING).pattern)
    }

    @Test
    fun `a pattern that makes its own colours goes back to the default, so the pick shows`() {
        val rainbow = Bindings(
            Bindings.DEFAULTS.byState + (FaceState.LISTENING to Binding(Pattern.RAINBOW, Palette.EMBER_4)),
        )
        val b = ApprovalLook.apply(rainbow, ApprovalLook.GREEN_LISTENING)
        assertEquals(Pattern.SOLID, b.of(FaceState.LISTENING).pattern)
        assertEquals(ApprovalLook.GREEN_LISTENING, ApprovalLook.of(b))
    }

    @Test
    fun `hand-picked colours mark no look, and the owner's params survive a pick`() {
        val mine = Bindings(
            Bindings.DEFAULTS.byState +
                (FaceState.APPROVAL to Binding(Pattern.BREATHE, Palette.byId.getValue("amber-3"), Params(periodS = 3f))) +
                (FaceState.LISTENING to Binding(Pattern.SOLID, Palette.byId.getValue("azure-4"))),
        )
        assertNull(ApprovalLook.of(mine))
        val b = ApprovalLook.apply(mine, ApprovalLook.GREEN_APPROVAL)
        assertEquals(Pattern.BREATHE, b.of(FaceState.APPROVAL).pattern)
        assertEquals(3f, b.of(FaceState.APPROVAL).params.periodS)
        assertEquals(CLOCK_SWEEP, b.of(FaceState.APPROVAL).params.clock)
    }

    @Test
    fun `anything but an explicit sweep ticks`() {
        val a = Bindings.DEFAULTS.of(FaceState.APPROVAL)
        assertTrue(ApprovalLook.ticks(a.copy(params = a.params.copy(clock = CLOCK_TICK))))
        assertFalse(ApprovalLook.ticks(a.copy(params = a.params.copy(clock = CLOCK_SWEEP))))
    }

    @Test
    fun `the ticking clock steps a twelfth a second, snaps, and goes round`() {
        val eps = 1e-5f
        assertEquals(0f, ApprovalLook.tickFrac(0f), eps)
        assertEquals(0f, ApprovalLook.tickFrac(-1f), eps)
        assertEquals(0f, ApprovalLook.tickFrac(Float.NaN), eps)
        assertEquals(1f / 12, ApprovalLook.tickFrac(0.15f), eps)
        assertEquals(1f / 12, ApprovalLook.tickFrac(0.9f), eps)
        assertEquals(2f / 12, ApprovalLook.tickFrac(1.5f), eps)
        val mid = ApprovalLook.tickFrac(1.05f)
        assertTrue("a snap, not a jump: $mid", mid > 1f / 12 && mid < 2f / 12)
        assertEquals(1f, ApprovalLook.tickFrac(11.5f), eps)
        assertEquals(0f, ApprovalLook.tickFrac(12f), eps)
        assertEquals(12, TICK_STEPS)
        var prev = 0f
        var t = 0f
        while (t < 12f) {
            val f = ApprovalLook.tickFrac(t)
            assertTrue("never runs backwards inside a turn (t=$t)", f >= prev - eps && f <= 1f)
            prev = f
            t += 1f / 240
        }
    }
}
