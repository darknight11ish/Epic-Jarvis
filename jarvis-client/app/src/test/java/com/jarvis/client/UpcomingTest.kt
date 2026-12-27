package com.jarvis.client

import com.jarvis.client.net.Schedule
import com.jarvis.client.net.Upcoming
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone's "Coming up" read and cache (2026-11-30, PR-S2).
 *
 * The PC decides the four groups; these tests prove this app only DRAWS what
 * it was sent, keeps the same document in its own cache for an offline read,
 * and refuses a shape it does not know rather than drawing it as empty.
 */
class UpcomingTest {

    private fun doc(body: String): JsonObject =
        Json.parseToJsonElement(body).jsonObject

    private val sample = """
        {"available":true,"now":1796000000.0,"tz":"America/Los_Angeles",
         "generated_at":"2026-11-30T09:00:00","limit":40,"count":4,"truncated":false,
         "today":[
           {"id":"a","kind":"reminder","text":"ring Alex","state":"active",
            "due_iso":"2026-11-30T11:00:00","due_ts":1796000000.0,"repeats":false,
            "source":"typed","when":"in 2 hours","overdue":false,"next":[]}],
         "tomorrow":[
           {"id":"b","kind":"alarm","text":"wake up","state":"active",
            "due_iso":"2026-12-01T10:00:00","repeats":false,"source":"voice",
            "when":"tomorrow at 10:00","overdue":false,"next":[]}],
         "this_week":[
           {"id":"c","kind":"reminder","text":"water plants","state":"active",
            "due_iso":"2026-12-04T11:00:00","repeats":true,"source":"typed",
            "when":"in 4 days","overdue":false,"next":["Monday 09:00"]}],
         "overdue":[
           {"id":"f","kind":"timer","text":"pasta","state":"active",
            "due_iso":"2026-11-30T08:55:00","repeats":false,"source":"typed",
            "when":"5 minutes ago","overdue":true,"next":[]}]}
    """.trimIndent()

    @Test
    fun `the PC's four groups are drawn as the PC sent them`() {
        val d = Upcoming.parse(doc(sample))
        assertNotNull(d)
        d!!
        assertEquals("a", d.today.single().id)
        assertEquals("b", d.tomorrow.single().id)
        assertEquals("c", d.thisWeek.single().id)
        assertEquals("f", d.overdue.single().id)
        assertTrue(d.overdue.single().overdue)
        assertEquals(listOf("Monday 09:00"), d.thisWeek.single().next)
        assertFalse(d.truncated)
        // Overdue first, the way the PC ordered the groups.
        assertEquals(listOf("f", "a", "b", "c"), d.all.map { it.id })
        assertEquals(4, Upcoming.groups(d).size)
    }

    @Test
    fun `a document that is not available is refused, never drawn as empty`() {
        assertNull(Upcoming.parse(doc("""{"available":false}""")))
        assertNull(Upcoming.parse(doc("""{"error":"RuntimeError"}""")))
    }

    @Test
    fun `the cache round-trips the same groups and rows`() {
        val d = Upcoming.parse(doc(sample))!!
        val savedAt = 1_796_000_123_000L
        val cached = Upcoming.fromCache(Upcoming.toCache(d, savedAt))
        assertNotNull(cached)
        val (at, back) = cached!!
        assertEquals(savedAt, at)
        assertEquals(d.all.map { it.id }, back.all.map { it.id })
        assertEquals(d.today.single().text, back.today.single().text)
        assertEquals(d.tomorrow.single().whenWords, back.tomorrow.single().whenWords)
        assertEquals(d.thisWeek.single().next, back.thisWeek.single().next)
        assertTrue(back.overdue.single().overdue)
    }

    @Test
    fun `an unreadable cache is null, not a crash`() {
        assertNull(Upcoming.fromCache("not json"))
        assertNull(Upcoming.fromCache("""{"doc":{"available":true}}"""))
    }

    @Test
    fun `the offline sentence says WHEN the list was last read`() {
        val savedAt = 1_796_000_123_000L
        val said = Upcoming.cachedSentence(savedAt)
        assertTrue(said, said.startsWith("Showing what I last saw at "))
        assertTrue(said, said.endsWith("."))
        val time = java.text.SimpleDateFormat("HH:mm", java.util.Locale.US)
            .format(java.util.Date(savedAt))
        assertTrue(said, said.contains(time))
    }

    @Test
    fun `the leeway sentence is about a quiet nudge, not an exact alarm`() {
        val said = Upcoming.NUDGE_LEEWAY
        assertTrue(said, said.contains("minute or two late"))
        assertTrue(said, said.contains("never an exact alarm"))
    }

    @Test
    fun `only the phone's own alarms use an exact alarm`() {
        // The source pin: no exact-alarm API anywhere but PhoneAlarms.kt (the
        // owner's yes of 2026-12-24: reminders and alarms ring with the PC off).
        val root = java.io.File("src/main/java/com/jarvis/client")
        val banned = listOf("setExactAndAllowWhileIdle", "setExact(", "setAlarmClock(",
                            "AlarmManagerCompat.setExact", "canScheduleExactAlarms")
        root.walkTopDown().filter {
            it.isFile && it.extension == "kt" && it.name != "PhoneAlarms.kt"
        }.forEach { f ->
            val text = f.readText()
            for (b in banned) {
                assertFalse("${f.path} contains $b", text.contains(b))
            }
        }
        // ... and the nudge really is WorkManager's periodic work.
        val nudge = java.io.File("src/main/java/com/jarvis/client/service/UpcomingNudge.kt")
            .readText()
        assertTrue(nudge, nudge.contains("PeriodicWorkRequestBuilder"))
        assertTrue(nudge, nudge.contains("ExistingPeriodicWorkPolicy.KEEP"))
    }

    @Test
    fun `only a job still ahead and nearly due is nudged, and only once`() {
        val d = Upcoming.parse(doc(sample))!!
        val lead = 15L * 60L * 1000L
        val due = Upcoming.dueMillis(d.today.single())!!
        assertEquals(1_796_000_000_000L, due)
        // Ten minutes before: nudged.
        val first = Upcoming.nudgeRows(d, due - 10 * 60_000L, lead, emptySet())
        assertEquals(listOf("a"), first.map { it.id })
        // The same occurrence is not nudged again.
        val seen = first.map(Upcoming::nudgeKey).toSet()
        assertTrue(Upcoming.nudgeRows(d, due - 5 * 60_000L, lead, seen).isEmpty())
        // Too early, due now, and long past: nothing, however old the cache is.
        assertTrue(Upcoming.nudgeRows(d, due - lead - 1, lead, emptySet()).isEmpty())
        assertTrue(Upcoming.nudgeRows(d, due, lead, emptySet()).none { it.id == "a" })
        assertTrue(Upcoming.nudgeRows(d, due + 6 * 3_600_000L, lead, emptySet()).none { it.id == "a" })
    }

    private fun jobs(vararg rows: String): List<Schedule.Job> =
        rows.map { Schedule.job(doc(it))!! }

    @Test
    fun `every job is on the one list once, under the PC's day`() {
        val d = Upcoming.parse(doc("""
            {"available":true,"today":[{"id":"s0000000001","kind":"reminder"}],
             "tomorrow":[{"id":"s0000000002","kind":"alarm"}],"this_week":[],
             "overdue":[{"id":"s0000000003","kind":"alarm","overdue":true,"next_group":"tomorrow"},
                        {"id":"s0000000004","kind":"reminder","overdue":true},
                        {"id":"s0000000005","kind":"reminder","overdue":true},
                        {"id":"s0000000007","kind":"reminder","overdue":true}]}
        """.trimIndent()))!!
        val list = (1..7).map { n ->
            jobs("""{"id":"s000000000$n","kind":"reminder","state":"${if (n == 7) "paused" else "active"}"}""").single()
        }
        // 3 and 5 went off today and repeat; only 3's next day was sent (an older PC sends none).
        val went = list.filter { it.id.endsWith("3") || it.id.endsWith("5") }
        val got = Upcoming.grouped(list, went, d).associate { g -> g.heading to g.jobs.map { it.id.last() } }
        assertEquals(
            mapOf(
                "Overdue" to listOf('4'),
                "Today" to listOf('1'),
                "Tomorrow" to listOf('2', '3'),
                Upcoming.REST to listOf('5', '6', '7'),
            ),
            got,
        )
    }

    @Test
    fun `without the PC's days the jobs are listed with no heading`() {
        val list = jobs("""{"id":"s0000000001","kind":"timer","state":"active"}""")
        assertEquals(listOf(""), Upcoming.grouped(list, emptyList(), null).map { it.heading })
        assertTrue(Upcoming.grouped(emptyList(), emptyList(), null).isEmpty())
    }

    @Test
    fun `there is one Coming up section, and it keeps the copy and the nudge`() {
        val plate = java.io.File("src/main/java/com/jarvis/client/ui/screens/ComingUpPlate.kt").readText()
        assertEquals(1, Regex("""\bSection\(""").findAll(plate).count())
        assertTrue(plate.contains("UpcomingCache.save(context, fresh)"))
        assertTrue(plate.contains("UpcomingCache.load(context)"))
        assertTrue(plate.contains("UpcomingNudge.ensure(context)"))
    }

    @Test
    fun `the cache keeps the PC's timestamp`() {
        val d = Upcoming.parse(doc(sample))!!
        val back = Upcoming.fromCache(Upcoming.toCache(d, 5L))!!.second
        assertEquals(d.today.single().dueTs, back.today.single().dueTs, 0.0)
    }
}
