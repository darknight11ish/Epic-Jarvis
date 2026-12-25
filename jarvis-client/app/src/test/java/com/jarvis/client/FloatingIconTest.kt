package com.jarvis.client

import com.jarvis.client.data.FLOATING_FPS
import com.jarvis.client.data.FloatingIconSize
import com.jarvis.client.data.FloatingMotion
import com.jarvis.client.data.floatingInSight
import com.jarvis.client.data.floatingMotion
import com.jarvis.client.data.floatingScale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Overlay's small floating icon: its sizes and its motion (2026-12-16). */
class FloatingIconTest {

    @Test
    fun `medium is the default and the size the icon always was`() {
        assertEquals(FloatingIconSize.MEDIUM, FloatingIconSize.fromWire(null))
        assertEquals(FloatingIconSize.MEDIUM, FloatingIconSize.fromWire("nonsense"))
        assertEquals(56, FloatingIconSize.DEFAULT.dp)
    }

    @Test
    fun `sizes grow in order and match the PC's words`() {
        val dps = FloatingIconSize.entries.map { it.dp }
        assertEquals(dps.sorted(), dps)
        assertEquals(listOf("small", "medium", "large", "huge"), FloatingIconSize.entries.map { it.wire })
        // Even the smallest stays a comfortable tap target.
        assertTrue(FloatingIconSize.SMALL.dp >= 40)
    }

    @Test
    fun `bigger and smaller step once and stop at the ends`() {
        assertEquals(FloatingIconSize.LARGE, FloatingIconSize.forChat("bigger", FloatingIconSize.MEDIUM))
        assertEquals(FloatingIconSize.SMALL, FloatingIconSize.forChat("smaller", FloatingIconSize.MEDIUM))
        assertNull(FloatingIconSize.forChat("bigger", FloatingIconSize.HUGE))
        assertNull(FloatingIconSize.forChat("smaller", FloatingIconSize.SMALL))
        assertEquals(FloatingIconSize.HUGE, FloatingIconSize.forChat("huge", FloatingIconSize.SMALL))
        assertNull(FloatingIconSize.forChat("giant", FloatingIconSize.SMALL))
    }

    @Test
    fun `it breathes while listening and pulses while heard or working`() {
        assertEquals(FloatingMotion.BREATHE, floatingMotion(true, true, listening = true, heard = false, working = false))
        assertEquals(FloatingMotion.PULSE, floatingMotion(true, true, listening = true, heard = true, working = false))
        assertEquals(FloatingMotion.PULSE, floatingMotion(true, true, listening = false, heard = false, working = true))
        assertEquals(FloatingMotion.STILL, floatingMotion(true, true, listening = false, heard = false, working = false))
    }

    @Test
    fun `motion off or Android's remove animations keeps it still`() {
        assertEquals(FloatingMotion.STILL, floatingMotion(false, true, listening = true, heard = true, working = true))
        assertEquals(FloatingMotion.STILL, floatingMotion(true, false, listening = true, heard = true, working = true))
    }

    @Test
    fun `motion only shrinks a little so nothing clips`() {
        for (m in FloatingMotion.entries) {
            assertTrue(m.low <= 1f)
            assertTrue(m.low >= 0.8f)
        }
        assertEquals(1f, FloatingMotion.STILL.low)
    }

    @Test
    fun `its size follows the same eased curve, from full size down to low and back`() {
        for (m in listOf(FloatingMotion.BREATHE, FloatingMotion.PULSE)) {
            assertEquals(1f, floatingScale(m, 0), 1e-6f)
            assertEquals(m.low, floatingScale(m, m.periodMs / 2), 1e-5f)
            assertEquals(1f, floatingScale(m, m.periodMs), 1e-5f)
            // Android's own AccelerateDecelerateInterpolator, which drew it before.
            for (ms in 0..m.periodMs / 2 step 50) {
                val x = ms.toDouble() / (m.periodMs / 2)
                val eased = Math.cos((x + 1) * Math.PI) / 2 + 0.5
                assertEquals((1 - (1 - m.low) * eased).toFloat(), floatingScale(m, ms), 1e-5f)
            }
            for (ms in 0..20_000L step 33) assertTrue(floatingScale(m, ms) in (m.low - 1e-4f)..1.0001f)
        }
        assertEquals(1f, floatingScale(FloatingMotion.STILL, 1234), 0f)
    }

    @Test
    fun `it is in sight only on a phone that is awake and unlocked`() {
        assertTrue(floatingInSight(interactive = true, locked = false))
        assertFalse(floatingInSight(interactive = true, locked = true))
        assertFalse(floatingInSight(interactive = false, locked = false))
        assertFalse(floatingInSight(interactive = false, locked = true))
        assertEquals(30, FLOATING_FPS)
    }
}
