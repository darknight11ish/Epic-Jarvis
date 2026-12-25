package com.jarvis.client

import com.jarvis.client.net.FaceStudio
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Turned off by hand on this phone, "Hang out" must not read "on". */
class HangClosedSwitchTest {

    private fun option(id: String, value: Any) =
        FaceStudio.Option(id, "hang", "Label", "Detail", "switch", value, emptyList())

    @Test
    fun the_switch_reads_off_only_while_closed_here() {
        val hang = option("hang", true)
        val shown = FaceStudio.shownHere(hang, closedHere = true)
        assertFalse(shown.on)
        assertEquals(FaceStudio.CLOSED_HERE, shown.detail)
        assertTrue(FaceStudio.shownHere(hang, closedHere = false).on)
        assertEquals(option("orb", true), FaceStudio.shownHere(option("orb", true), closedHere = true))
    }
}
