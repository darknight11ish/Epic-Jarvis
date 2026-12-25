package com.jarvis.client

import com.jarvis.client.face.CritterPose
import com.jarvis.client.face.OrbAway
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/** An animal's orb, put away: what its drawing is handed. */
class OrbAwayTest {
    private val posed = CritterPose.uniforms(CritterPose.pose(FaceState.IDLE, FaceState.IDLE, 12f, 12f, 0f))

    @Test
    fun `left alone while it is held, and on faces with no orb to put away`() {
        assertSame(posed, OrbAway.apply("redpanda", posed, 1f))
        assertSame(posed, OrbAway.apply("monkey", posed, 0f))
        assertSame(posed, OrbAway.apply("knight", posed, 0f))
    }

    @Test
    fun `put away it has no size and no light, and nothing else moves`() {
        val away = OrbAway.apply("redpanda", posed, 0f)
        assertTrue(away.getValue("uOrb")[3] < 0f)
        assertEquals(0f, away.getValue("uOrbGlow")[0], 1e-6f)
        for (i in 0..2) assertEquals(posed.getValue("uOrb")[i], away.getValue("uOrb")[i], 1e-6f)
        assertEquals(posed.keys, away.keys)
    }
}
