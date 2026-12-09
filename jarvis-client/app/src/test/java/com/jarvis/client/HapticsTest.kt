package com.jarvis.client

import com.jarvis.client.ui.HapticCue
import com.jarvis.client.ui.HapticLevel
import com.jarvis.client.ui.Haptics
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The haptic language (ui/Haptics.kt): fixed patterns, a level that scales them, and an off switch that wins. */
class HapticsTest {
    @Test fun everyPatternIsWellFormed() {
        for (cue in HapticCue.entries) {
            assertEquals(cue.name, cue.timings.size, cue.strength.size)
            assertEquals("starts with a pause", 0L, cue.timings[0])
            assertTrue(cue.timings.all { it < 200 }) // short buzzes only
        }
    }

    @Test fun levelsScaleStrengthAndNeverReachZeroForABuzz() {
        for (cue in HapticCue.entries) {
            val l = cue.scaled(HapticLevel.LIGHT)
            val s = cue.scaled(HapticLevel.STRONG)
            for (i in l.indices) {
                if (cue.strength[i] == 0) assertEquals(0, l[i]) else {
                    assertTrue(l[i] in 1..s[i]); assertTrue(s[i] <= 255)
                }
            }
        }
    }

    @Test fun offAndSystemSettingsAlwaysWin() {
        assertFalse(Haptics.allowed(HapticLevel.OFF, true, false))
        assertFalse(Haptics.allowed(HapticLevel.NORMAL, false, false))
        assertFalse(Haptics.allowed(HapticLevel.NORMAL, true, true))
        assertTrue(Haptics.allowed(HapticLevel.LIGHT, true, false))
    }

    @Test fun unknownSavedValueFallsBackToNormal() {
        assertEquals(HapticLevel.NORMAL, HapticLevel.from(null))
        assertEquals(HapticLevel.NORMAL, HapticLevel.from("loud"))
        assertEquals(HapticLevel.OFF, HapticLevel.from("off"))
    }
}
