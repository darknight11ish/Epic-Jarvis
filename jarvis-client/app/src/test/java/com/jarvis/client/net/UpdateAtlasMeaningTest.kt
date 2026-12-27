package com.jarvis.client.net

import com.jarvis.client.net.UpdateAtlasMeaning.Mode
import com.jarvis.client.net.UpdateAtlasMeaning.Route
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateAtlasMeaningTest {
    private val unnamed = listOf(
        "update atlas", "Update Atlas.", "hey atlas, update atlas", "update", "upgrade atlas",
        "please update atlas now", "update atlas to the latest version", "update yourself",
        "update the app", "download the latest",
    )

    @Test
    fun askIsTheDefault() {
        assertEquals(Mode.ASK, Mode.DEFAULT)
        assertEquals(Mode.ASK, Mode.of(null))
        assertEquals(Mode.ASK, Mode.of("nonsense"))
        assertEquals(Mode.BOTH, Mode.of("both"))
        assertEquals(Mode.PC, Mode.of("pc"))
    }

    @Test
    fun unnamedWordsFollowTheSetting() {
        for (text in unnamed) {
            assertTrue(text, UpdateAtlasMeaning.route(text, Mode.ASK) is Route.Ask)
            assertEquals(text, Route.Both, UpdateAtlasMeaning.route(text, Mode.BOTH))
            assertEquals(text, Route.NotOurs, UpdateAtlasMeaning.route(text, Mode.PC))
        }
    }

    @Test
    fun theAskLineStartsNothing() {
        val line = (UpdateAtlasMeaning.route("update atlas", Mode.ASK) as Route.Ask).line
        assertTrue(line.contains("Nothing was started"))
        assertTrue(line.contains("update my phone") && line.contains("update my PC") && line.contains("update both"))
    }

    @Test
    fun namedDevicesAreNeverReRead() {
        for (mode in Mode.entries) {
            for (text in listOf("update my pc", "update the computer", "update my phone", "update atlas on my phone")) {
                assertEquals("$text / $mode", Route.NotOurs, UpdateAtlasMeaning.route(text, mode))
            }
            for (text in listOf("update both", "update everything", "update my phone and my pc", "update atlas on both")) {
                assertEquals("$text / $mode", Route.Both, UpdateAtlasMeaning.route(text, mode))
            }
        }
    }

    @Test
    fun otherSentencesAreNotOurs() {
        for (text in listOf("update my calendar", "what's in the update", "is there an update", "", null)) {
            assertEquals("$text", Route.NotOurs, UpdateAtlasMeaning.route(text, Mode.ASK))
        }
    }

    @Test
    fun theSettingCanBeChangedBySayingIt() {
        assertEquals(Mode.ASK, UpdateAtlasMeaning.setting("when I say update atlas, ask me"))
        assertEquals(Mode.BOTH, UpdateAtlasMeaning.setting("When I say update Atlas, update both"))
        assertEquals(Mode.PC, UpdateAtlasMeaning.setting("when i say update atlas update the pc only"))
        assertEquals(Mode.PC, UpdateAtlasMeaning.setting("set update atlas to pc only"))
        assertEquals(Mode.BOTH, UpdateAtlasMeaning.setting("make update atlas both"))
        assertNull(UpdateAtlasMeaning.setting("update atlas"))
        assertNull(UpdateAtlasMeaning.setting("when I say hello, wave"))
        for (mode in Mode.entries) assertTrue(UpdateAtlasMeaning.setLine(mode).startsWith("Done."))
    }
}
