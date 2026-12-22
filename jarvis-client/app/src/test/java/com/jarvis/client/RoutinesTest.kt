package com.jarvis.client

import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Routines
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class RoutinesTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    @Test
    fun theRoutinesAndTheSwitchAreReadAsThePcSentThem() {
        val v = Routines.parse(
            obj(
                """{"ok": true, "enabled": true, "routines": [
                {"name": "movie night", "steps": ["turn on quiet hours", "set a timer for 2 hours"]}],
                "max_routines": 20, "max_steps": 6}""",
            ),
        )!!
        assertEquals(true, v.enabled)
        assertEquals("movie night", v.routines[0].name)
        assertEquals("turn on quiet hours, then set a timer for 2 hours", Routines.stepsLine(v.routines[0]))
    }

    @Test
    fun halfARoutineIsDroppedAndNoSwitchIsNotDrawnAsOff() {
        val v = Routines.parse(obj("""{"enabled": false, "routines": [{"name": "x"}, {"steps": []}, {"name": "", "steps": ["a"]}]}"""))!!
        assertTrue(v.routines.isEmpty())
        assertNull(Routines.parse(obj("""{"routines": []}""")))
        assertNull(Routines.parse(obj("""{"enabled": "yes", "routines": []}""")))
    }

    @Test
    fun aChangeIsTheSwitchOrOneDelete() {
        assertEquals("""{"enabled":false}""", Routines.enabledBody(false))
        assertEquals("""{"delete":"movie night"}""", Routines.deleteBody(" movie night "))
        assertEquals("Routines are off.", Routines.said("x", DesktopWrite.Outcome.Done("Routines are off.")))
        assertEquals("x", Routines.said("x", DesktopWrite.Outcome.Done(null)))
    }

    @Test
    fun theMissingLineMatchesTheDesktop() {
        val js = listOf(File("../../jarvis-desktop/src/routines-settings.js"), File("../jarvis-desktop/src/routines-settings.js"))
            .firstOrNull { it.exists() } ?: return
        assertTrue(js.readText().contains(Routines.MISSING))
    }
}
