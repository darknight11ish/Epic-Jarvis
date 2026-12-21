package com.jarvis.client

import com.jarvis.client.net.DayCounters
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.service.NotificationIds
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Day counters, the phone's half (2026-12-12): reading the PC's answer, the
 * words on the card, the milestone notice, and that the lock screen and a
 * hidden list never show a counter's own name.
 */
class DayCountersTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    // The PC's own answer, copied from backend/jarvis_day_counters.py's status() on 2026-12-12.
    private val answer = """{"ok": true, "today": "2026-12-12", "counters": [
        {"id": "d1", "name": "No soda", "mode": "since", "date": "2026-12-02", "days": 10,
         "said": "No soda: 10 days.", "milestones": true, "runs": [11]},
        {"id": "d2", "name": "Trip", "mode": "until", "date": "2027-01-11", "days": 30,
         "said": "Trip: 30 days to go.", "milestones": true, "runs": []}],
        "file_unreadable": false, "limits": {"counters": 50, "name": 80}}"""

    @Test
    fun readsThePcsAnswer() {
        val v = DayCounters.read(obj(answer))
        assertNotNull(v)
        assertEquals(2, v!!.counters.size)
        assertEquals("No soda", v.counters[0].name)
        assertEquals(listOf(11), v.counters[0].runs)
        assertEquals(50, v.max)
        assertFalse(v.fileUnreadable)
        assertNull(DayCounters.read(obj("""{"ok": true}""")))
    }

    @Test
    fun aBadCounterIsSkippedNotGuessed() {
        val v = DayCounters.read(obj("""{"counters": [{"id": "x", "name": "A", "mode": "since"},
            {"id": "d3", "name": "B", "mode": "sideways"}, {"id": "d4", "name": "C", "mode": "until", "days": 2}]}"""))!!
        assertEquals(listOf("d4"), v.counters.map { it.id })
    }

    @Test
    fun theHeadlineSaysDaysPlainly() {
        val v = DayCounters.read(obj(answer))!!
        assertEquals("10 days" to "since 2026-12-02", DayCounters.headline(v.counters[0]))
        assertEquals("30 days to go" to "until 2027-01-11", DayCounters.headline(v.counters[1]))
        val one = v.counters[0].copy(days = 1)
        assertEquals("1 day", DayCounters.headline(one).first)
        assertEquals("today", DayCounters.headline(v.counters[1].copy(days = 0)).first)
        assertEquals("3 days ago", DayCounters.headline(v.counters[1].copy(days = -3)).first)
        assertEquals("starts in 2 days", DayCounters.headline(v.counters[0].copy(days = -2)).first)
        assertEquals("Earlier runs: 11 days", DayCounters.runsWords(v.counters[0]))
        assertNull(DayCounters.runsWords(v.counters[1]))
    }

    @Test
    fun noJudgingWords() {
        listOf(DayCounters.UNDER, DayCounters.EMPTY, DayCounters.LOCK_SCREEN, DayCounters.REMOVE_ASK).forEach { s ->
            listOf("streak", "great job", "well done", "failed").forEach { bad ->
                assertFalse("\"$s\" says $bad", s.lowercase().contains(bad))
            }
        }
    }

    @Test
    fun theNameStaysOffTheLockScreenAndAHiddenList() {
        val m = DayCounters.milestoneFrom(obj("""{"state": "milestone", "id": "d1", "days": 30,
            "text": "No soda: 30 days today.", "at": 1.0}"""))
        assertNotNull(m)
        assertEquals("No soda: 30 days today.", DayCounters.notification(m!!, locked = false).second)
        assertEquals(DayCounters.LOCK_SCREEN, DayCounters.notification(m, locked = true).second)
        val c = DayCounters.read(obj(answer))!!.counters[0]
        assertEquals(DayCounters.HIDDEN_NAME, DayCounters.nameOf(c, hidden = true))
        assertNull(DayCounters.milestoneFrom(obj("""{"state": "other", "id": "d1", "text": "x"}""")))
        assertNull(DayCounters.milestoneFrom(obj("""{"state": "milestone", "id": "bad", "text": "x"}""")))
    }

    @Test
    fun theBodiesAreWhatThePcReads() {
        assertEquals("""{"name":"no soda","mode":"since","milestones":true}""",
            DayCounters.createBody(" no soda ", "since", "", true))
        assertEquals("""{"name":"trip","mode":"until","date":"2027-06-05","milestones":false}""",
            DayCounters.createBody("trip", "until", "2027-06-05", false))
        assertEquals("""{"id":"d1"}""", DayCounters.idBody("d1"))
        assertEquals("""{"id":"d1","milestones":false}""", DayCounters.milestonesBody("d1", false))
        assertTrue(DayCounters.validId("d12"))
        assertFalse(DayCounters.validId("m1"))
        assertNull(DayCounters.cleanDay("June 5"))
    }

    @Test
    fun theNoticeHasItsOwnNumber() {
        assertEquals(1, NotificationIds.ALL.count { it.second == NotificationIds.COUNTER })
    }
}
