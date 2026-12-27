package com.jarvis.client

import com.jarvis.client.net.Hints
import com.jarvis.client.net.Offers
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/** The "?" button's words (the owner's pick, 2026-12-27). */
class HintsTest {

    private fun asset(): String = listOf("src/main/assets/hints.json", "app/src/main/assets/hints.json")
        .map(::File).first { it.isFile }.readText()

    @Test
    fun screensFindTheirHint() {
        val all = Hints.read(asset())
        for (screen in listOf("FEATURES", "MAKE", "BRAIN", "REMINDERS", "CALENDAR", "HISTORY", "SETTINGS", "APPEARANCE", "FACE_STUDIO")) {
            assertNotNull(screen, Hints.forScreen(all, screen))
        }
        assertNull(Hints.forScreen(all, "HOME"))
    }

    @Test
    fun theModeIsReadFromThePcAnswer() {
        fun obj(s: String) = Json.parseToJsonElement(s).jsonObject
        assertEquals("ask", Offers.parseHints(obj("""{"hints":"ask"}""")))
        assertNull(Offers.parseHints(obj("""{"hints":"loud"}""")))
        assertNull(Offers.parseHints(obj("""{}""")))
        assertEquals("""{"hints":"off"}""", Offers.hintsBody(Hints.OFF))
    }
}
