package com.jarvis.client

import com.jarvis.client.net.Modes
import com.jarvis.client.ui.OpenPlace
import com.jarvis.client.ui.Screen
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Modes (net/Modes.kt): what the phone reads and sends. */
class ModesTest {
    private val answer = Json.parseToJsonElement(
        """
        {"ok": true,
         "active": {"name": "work", "title": "Work", "colour": "green", "layout": "simple", "by_rule": false},
         "modes": [
           {"name": "study", "title": "Study", "about": "slow and plain", "builtin": true, "changed": false,
            "hidden": false, "colour": "blue", "lines": ["answer length: thorough"],
            "values": {"brevity": "thorough", "colour": "blue"}},
           {"name": "work", "title": "Work", "about": "your own", "builtin": false, "changed": false,
            "hidden": true, "colour": "green", "lines": [],
            "values": {"humor": 0, "tools_off": ["email", "web"]}}
         ],
         "removed": [{"name": "trip", "title": "Trip"}],
         "rules": [{"mode": "study", "words": "from 9am to 5pm, use Study mode"}],
         "choices": {"colour": [{"id": "blue", "name": "Blue"}]}}
        """.trimIndent(),
    ).jsonObject

    @Test
    fun the_pc_s_modes_are_read() {
        val v = Modes.read(answer)!!
        assertEquals("Work", v.active!!.title)
        assertEquals("Mode: Work", Modes.chipWords(v))
        assertEquals(listOf("study"), v.shown.map { it.name })
        assertEquals(listOf("work", "trip"), v.gone.map { it.id })
        assertEquals("answer length: thorough", v.shown.first().summary)
        assertEquals("0", v.modes[1].values["humor"])
        assertEquals(listOf("email", "web"), v.modes[1].toolsOff)
        assertNull(Modes.read(Json.parseToJsonElement("""{"ok": true}""").jsonObject))
    }

    @Test
    fun the_editor_sends_only_what_was_chosen() {
        val values = Modes.valuesOf(mapOf("brevity" to "concise", "style" to "", "humor" to "0"), "blue", emptyList())
        assertEquals("""{"brevity":"concise","humor":0,"colour":"blue"}""", values.toString())
    }

    @Test
    fun saving_a_new_mode_needs_a_name_and_a_built_in_keeps_its_own() {
        val v = Modes.read(answer)!!
        val none = Modes.valuesOf(emptyMap(), "", emptyList())
        assertNull(Modes.saveBody(null, "  ", none))
        assertEquals("""{"action":"save","name":"gym","values":{}}""", Modes.saveBody(null, " Gym ", none))
        assertEquals("""{"action":"save","name":"study","values":{}}""", Modes.saveBody(v.modes[0], "other", none))
        assertTrue(Modes.saveBody(v.modes[1], "Lifting", none)!!.contains(""""new_name":"lifting""""))
        assertEquals("""{"action":"start","name":"study"}""", Modes.startBody("study"))
        assertEquals("""{"action":"off"}""", Modes.offBody())
    }

    @Test
    fun only_simple_home_a_mode_turned_on_is_turned_off_again() {
        assertEquals(true to true, Modes.homeStep("simple", simpleNow = false, setByMode = false))
        assertNull(Modes.homeStep("simple", simpleNow = true, setByMode = false))
        assertEquals(false to false, Modes.homeStep("", simpleNow = true, setByMode = true))
        assertNull(Modes.homeStep("", simpleNow = true, setByMode = false))
    }

    @Test
    fun it_is_the_newest_screen_and_can_be_asked_for_by_name() {
        assertEquals(Screen.MODES, Screen.entries.last())
        assertEquals(OpenPlace.Where.Go(Screen.MODES, null), OpenPlace.whereFor("modes"))
    }
}
