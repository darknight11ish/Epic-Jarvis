package com.jarvis.client

import com.jarvis.client.net.HeadsUp
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class HeadsUpTest {
    private fun read(text: String) = HeadsUp.from(Json.parseToJsonElement(text))

    @Test
    fun aHeadsUpIsShownWithItsOwnTitle() {
        val told = read("""{"kind":"ahead","line":"Heads up: 2 times.","phone":true}""")!!
        assertEquals(HeadsUp.AHEAD_TITLE, told.title)
        assertEquals("Heads up: 2 times.", told.line)
        val off = read("""{"kind":"off_plan","line":"Not in it.","phone":true}""")!!
        assertEquals(HeadsUp.OFF_PLAN_TITLE, off.title)
    }

    @Test
    fun theOwnersSwitchAndAnEmptyLineShowNothing() {
        assertNull(read("""{"kind":"ahead","line":"x","phone":false}"""))
        assertNull(read("""{"kind":"ahead","line":"x"}"""))
        assertNull(read("""{"kind":"ahead","line":"  ","phone":true}"""))
        assertNull(HeadsUp.from(null))
    }
}
