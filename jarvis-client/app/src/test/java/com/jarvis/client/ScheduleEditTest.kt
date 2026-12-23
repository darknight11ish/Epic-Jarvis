package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Schedule
import com.jarvis.client.net.ScheduleEdit
import java.time.ZoneId
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Edit" in Coming up (2026-12-23): only what changed is sent. */
class ScheduleEditTest {

    private val utc = ZoneId.of("UTC")

    private fun job(text: String): Schedule.Job =
        Schedule.job(JarvisJson.parseToJsonElement(text) as JsonObject)!!

    private val once = job(
        """{"id": "s0000000001", "kind": "reminder", "text": "call Sam", "state": "active", "due": 1798200000}""",
    )
    private val daily = job(
        """{"id": "s0000000002", "kind": "alarm", "text": "wake", "state": "active", "repeats": true,
            "rule": {"every": "day", "at": "07:30"}}""",
    )

    private fun body(o: ScheduleEdit.Outcome): JsonObject =
        JarvisJson.parseToJsonElement((o as ScheduleEdit.Outcome.Send).body) as JsonObject

    private fun words(o: ScheduleEdit.Outcome): String = (o as ScheduleEdit.Outcome.Stop).words

    @Test
    fun `nothing changed sends nothing`() {
        for (j in listOf(once, daily)) {
            assertEquals(
                ScheduleEdit.NOTHING_CHANGED,
                words(ScheduleEdit.change(j, ScheduleEdit.formOf(j, utc), utc)),
            )
        }
    }

    @Test
    fun `only the changed field travels`() {
        val form = ScheduleEdit.formOf(once, utc).copy(time = "9:15")
        assertEquals(setOf("id", "do", "time"), body(ScheduleEdit.change(once, form, utc)).keys)
    }

    @Test
    fun `a bad date is named and nothing is sent`() {
        val form = ScheduleEdit.formOf(once, utc).copy(date = "tomorrow")
        assertEquals(ScheduleEdit.BAD_DATE_TIME, words(ScheduleEdit.change(once, form, utc)))
    }

    @Test
    fun `a repeat change sends the whole rule`() {
        val form = ScheduleEdit.formOf(daily, utc).copy(repeat = ScheduleEdit.Repeat.CUSTOM, days = setOf(4, 0))
        val rule = body(ScheduleEdit.change(daily, form, utc))["repeat"].toString()
        assertEquals("""{"every":"week","days":[0,4],"at":"07:30"}""", rule)
        assertEquals(
            ScheduleEdit.PICK_DAY,
            words(ScheduleEdit.change(daily, form.copy(days = emptySet()), utc)),
        )
    }

    @Test
    fun `waiting and fired rows have no Edit`() {
        assertTrue(ScheduleEdit.canEdit(once))
        assertFalse(ScheduleEdit.canEdit(once.copy(state = "waiting")))
        assertFalse(ScheduleEdit.canEdit(once.copy(kind = "tellme")))
    }
}
