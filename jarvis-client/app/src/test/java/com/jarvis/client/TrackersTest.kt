package com.jarvis.client

import com.jarvis.client.net.Goals
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.LifeLog
import com.jarvis.client.net.Trackers
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Trackers" on the phone (2026-12-15; [Trackers]). The answer read here is the
 * one `backend/jarvis_trackers.py` sends - copied from a real run of its view
 * (`backend/test_trackers.py` runs the PC side of the same contract).
 */
class TrackersTest {

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject

    private val answer = """
        {"ok": true, "trackers": [{"key": "gas", "title": "gas", "unit": "$", "entries": 2,
         "recent": [{"id": 2, "value": 10.5, "unit": "$", "day": "2026-09-21", "note": "", "said": "$10.50"},
                    {"id": 1, "value": 40.0, "unit": "$", "day": "2026-09-21", "note": "road trip", "said": "$40"}],
         "month_total": 50.5, "month_count": 2, "month_said": "$50.50"}],
         "limits": {"trackers": 30, "name": 30, "note": 300}, "said": "Logged $10.50 on your gas tracker."}
    """.trimIndent()

    @Test
    fun `the PC's answer reads as trackers with their newest entries`() {
        val v = Trackers.parse(obj(answer))!!
        assertEquals(1, v.trackers.size)
        val gas = v.trackers[0]
        assertEquals("gas", gas.key)
        assertEquals(listOf(2L, 1L), gas.recent.map { it.id })
        assertEquals("road trip", gas.recent[1].note)
        assertEquals(300, v.maxNote)
        assertEquals("This month: $50.50 over 2 entries.", Trackers.monthLine(gas))
    }

    @Test
    fun `an entry line uses the PC's own wording of the amount`() {
        val gas = Trackers.parse(obj(answer))!!.trackers[0]
        assertEquals("2026-09-21: $40 - road trip", Trackers.entryLine(gas.recent[1]))
        assertEquals("2026-09-21: $10.50", Trackers.entryLine(gas.recent[0]))
        val older = Trackers.Entry(3, 7.0, "hours", "2026-09-20", "", "")
        assertEquals("2026-09-20: 7 hours", Trackers.entryLine(older))
    }

    @Test
    fun `an answer that is not the list is not read as one`() {
        assertNull(Trackers.parse(obj("""{"ok": true}""")))
    }

    @Test
    fun `notes hide with the private lists, names and numbers stay`() {
        val hidden = Trackers.hide(Trackers.parse(obj(answer))!!)
        assertTrue(hidden.trackers[0].recent.all { it.note.isEmpty() })
        assertEquals("gas", hidden.trackers[0].title)
        assertEquals("$50.50", hidden.trackers[0].monthSaid)
    }

    @Test
    fun `each change is one body naming what it does`() {
        assertEquals("""{"do":"create","name":"gas","unit":"dollars"}""", Trackers.createBody(" gas ", "dollars"))
        assertEquals("""{"do":"create","name":"sleep"}""", Trackers.createBody("sleep", " "))
        assertEquals("""{"do":"log","name":"gas","value":40.0,"note":"road trip"}""", Trackers.logBody("gas", 40.0, " road trip "))
        assertEquals("""{"do":"log","name":"gas","value":12.5}""", Trackers.logBody("gas", 12.5, ""))
        assertEquals("""{"do":"remove","id":7}""", Trackers.removeBody(7))
        assertEquals("""{"do":"rename","name":"gas","to":"car fuel"}""", Trackers.renameBody("gas", " car fuel "))
        assertEquals("""{"do":"delete","name":"gas"}""", Trackers.deleteBody("gas"))
    }

    @Test
    fun `the number box takes a plain number, a dollar sign or a comma, and nothing else`() {
        assertEquals(40.0, Trackers.amount("40")!!, 0.0)
        assertEquals(1250.5, Trackers.amount(" $1,250.50 ")!!, 0.0)
        assertNull(Trackers.amount("forty"))
        assertNull(Trackers.amount(""))
    }

    @Test
    fun `deleting a tracker asks first and says what goes`() {
        val gas = Trackers.parse(obj(answer))!!.trackers[0]
        assertEquals(
            "Delete your gas tracker and its 2 entries? This cannot be undone.",
            Trackers.deleteQuestion(gas),
        )
    }

    @Test
    fun `a write's answer passes the PC's own sentence on`() {
        assertEquals(true to "Logged $10.50 on your gas tracker.", Trackers.said(Goals.Reply(200, obj(answer))))
        val gone = Goals.Reply(404, obj("""{"ok":false,"error":"That entry is not there any more."}"""))
        assertEquals(false to "That entry is not there any more.", Trackers.said(gone))
        assertEquals(LifeLog.TOO_OLD, Trackers.said(Goals.Reply(404, obj("""{"error":"not found"}"""))).second)
        assertEquals(LifeLog.TOO_OLD, Trackers.said(Goals.Reply(501, null)).second)
        val refused = Trackers.said(Goals.Reply(400, obj("""{"ok":false,"error":"Type the number to log."}""")))
        assertFalse(refused.first)
        assertEquals("Type the number to log.", refused.second)
    }
}
