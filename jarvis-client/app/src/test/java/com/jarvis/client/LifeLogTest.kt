package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Goals
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.LifeLog
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalDate

/**
 * "Habits" and "Mood" on the phone (2026-12-10; docs/JARVIS-API.md section 180;
 * [LifeLog]). The shapes read here are the ones `backend/jarvis_habits.py` and
 * `backend/jarvis_mood.py` send (`backend/test_habits.py` and `test_mood.py` run
 * the PC side of the same contract).
 */
class LifeLogTest {

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject

    private fun source(rel: String): String {
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/$rel"
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, path)
            if (f.isFile) return f.readText()
            dir = dir.parentFile
        }
        error("$path not found above ${System.getProperty("user.dir")}")
    }

    @Test
    fun `a habit id is h and ten lowercase hex digits, and week never passes`() {
        assertTrue(LifeLog.validHabitId("h0123456789"))
        assertTrue(LifeLog.validHabitId("habcdef0123"))
        assertFalse(LifeLog.validHabitId("week"))
        assertFalse(LifeLog.validHabitId("g0123456789"))
        assertFalse(LifeLog.validHabitId("hABCDEF0123"))
        assertFalse(LifeLog.validHabitId("../../x"))
    }

    @Test
    fun `the habit list reads ids, ticks as days, limits - and drops a row with no real id`() {
        val v = LifeLog.parseHabits(
            obj(
                """{"ok":true,"habits":[
                  {"id":"h0123456789","text":"stretch","active":true,"stopped":null,
                   "history":[{"day":"2026-12-09","status":"done"},{"day":"2026-12-08","status":"missed"}]},
                  {"id":"week","text":"x"},
                  {"id":"habcdef0123","text":"walk","active":false,"stopped":1.0,"history":[]}],
                  "limits":{"text":300,"habits":20,"words":200,"days":400}}""",
            ),
        )!!
        assertEquals(2, v.habits.size)
        assertEquals(setOf("2026-12-09"), v.habits[0].doneDays)
        assertTrue(v.habits[0].active)
        assertFalse(v.habits[1].active)
        assertEquals(20, v.maxHabits)
        assertNull(LifeLog.parseHabits(obj("""{"ok":true}""")))
    }

    @Test
    fun `mood keeps whole numbers inside the scale only`() {
        val v = LifeLog.parseMood(
            obj(
                """{"ok":true,"history":[
                  {"day":"2026-12-09","value":4,"words":"ok"},
                  {"day":"2026-12-08","value":9},
                  {"day":"nope","value":3},
                  {"day":"2026-12-07","value":2.5}],
                  "limits":{"min":1,"max":5,"words":200,"days":400}}""",
            ),
        )!!
        assertEquals(listOf(4), v.rows.map { it.value })
        assertEquals("Today: 4 of 5.", LifeLog.moodLine(v.rows[0], v.max))
        assertEquals(LifeLog.MOOD_EMPTY, LifeLog.moodLine(null))
        assertNull(LifeLog.parseMood(obj("""{"ok":true}""")))
    }

    @Test
    fun `the last days end on the day given and run oldest first`() {
        val days = LifeLog.lastDays(LocalDate.of(2026, 12, 10))
        assertEquals(LifeLog.DOTS, days.size)
        assertEquals("2026-12-10", days.last())
        assertEquals("2026-11-27", days.first())
    }

    @Test
    fun `hiding blanks the owner's words and keeps the rows`() {
        val h = LifeLog.hideHabits(
            LifeLog.HabitsView(listOf(LifeLog.Habit("h0123456789", "stretch", true, setOf("2026-12-09"))), 20, 300),
        )
        assertEquals("", h.habits[0].text)
        assertEquals(setOf("2026-12-09"), h.habits[0].doneDays)
        val m = LifeLog.hideMood(LifeLog.MoodView(listOf(LifeLog.MoodRow("2026-12-09", 4, "tired")), 1, 5, 200))
        assertEquals("", m.rows[0].words)
        assertEquals(4, m.rows[0].value)
    }

    @Test
    fun `the bodies the phone sends are the ones the PC reads`() {
        assertEquals("""{"text":"stretch"}""", LifeLog.createBody("  stretch "))
        assertEquals("""{"value":4}""", LifeLog.moodBody(4, "  "))
        assertEquals("""{"value":4,"words":"ok"}""", LifeLog.moodBody(4, " ok "))
        assertEquals("""{"clear":true}""", LifeLog.CLEAR_MOOD_BODY)
        assertEquals("/api/habits/h0123456789/tick", LifeLog.tickPath("h0123456789"))
        assertEquals("/api/habits/h0123456789/untick", LifeLog.untickPath("h0123456789"))
        assertEquals("/api/habits/h0123456789/stop", LifeLog.stopPath("h0123456789"))
        assertTrue(LifeLog.validMood(1) && LifeLog.validMood(5))
        assertFalse(LifeLog.validMood(0) || LifeLog.validMood(6))
    }

    @Test
    fun `the PC's own refusal sentence is passed on as sent`() {
        val refused = Goals.Reply(409, obj("""{"ok":false,"error":"there are already 20 habits - stop one before adding another"}"""))
        assertEquals(
            false to "there are already 20 habits - stop one before adding another",
            LifeLog.said(refused, "Added."),
        )
        assertEquals(true to "Ticked.", LifeLog.said(Goals.Reply(200, obj("""{"ok":true}""")), "Ticked."))
        assertEquals(LifeLog.TOO_OLD, LifeLog.said(Goals.Reply(404, null), "x").second)
        assertEquals(LifeLog.ALREADY_GONE, LifeLog.said(Goals.Reply(404, obj("""{"ok":false,"error":"no such habit"}""")), "x").second)
        assertTrue(LifeLog.missing(ApiError.NotFound))
    }

    @Test
    fun `the mood grid has one cell per day, oldest first, blanks stay blank`() {
        val rows = listOf(LifeLog.MoodRow("2026-12-10", 5, ""), LifeLog.MoodRow("2026-12-08", 1, ""))
        val end = java.time.LocalDate.of(2026, 12, 10)
        assertEquals(listOf(7, 30, 365), LifeLog.MoodRange.values().map { it.days })
        val week = LifeLog.moodGrid(rows, LifeLog.MoodRange.WEEK, end)
        assertEquals(7, week.cells.size)
        assertEquals("2026-12-10", week.cells.last().day)
        assertEquals(5, week.cells.last().value)
        assertEquals(1, week.cells[4].value)
        assertNull(week.cells[5].value)
        assertEquals(4, week.lead) // 2026-12-04 is a Friday: Monday to Thursday are blank
        assertEquals(365, LifeLog.moodGrid(rows, LifeLog.MoodRange.YEAR, end).cells.size)
    }

    @Test
    fun `nothing here computes a score, streak, percentage or average`() {
        for (path in listOf("net/LifeLog.kt", "ui/screens/HabitsMoodPlate.kt")) {
            val code = source(path).lines().filterNot { it.trim().startsWith("*") || it.trim().startsWith("//") || it.trim().startsWith("/*") }
                .joinToString("\n")
            assertFalse(path, Regex("""(val|var|fun)\s+\w*(streak|percent|average|score)""", RegexOption.IGNORE_CASE).containsMatchIn(code))
        }
    }

    @Test
    fun `the plates are on the Brain screen under their own menu ids`() {
        val screen = source("ui/screens/BrainScreen.kt")
        assertTrue(screen.contains("menus.shows(\"brain.work.habits\")"))
        assertTrue(screen.contains("menus.shows(\"brain.work.mood\")"))
        val sections = source("ui/screens/BrainSections.kt")
        assertTrue(sections.contains("Plate(\"habits\", guard = \"brain.work.habits\")"))
        assertTrue(sections.contains("Plate(\"mood\", guard = \"brain.work.mood\")"))
    }

    @Test
    fun `a habit's year of ticks is read as rows and drawn as a grid and a month`() {
        assertEquals("/api/habits/h0123456789?days=365", LifeLog.habitDaysPath("h0123456789"))
        val days = LifeLog.parseHabitDays(
            obj("""{"ok":true,"habit":{"history":[{"day":"2026-12-10","status":"done"},{"day":"2026-12-09","status":"missed"},{"day":"bad"}]}}"""),
        )!!
        assertEquals(mapOf("2026-12-10" to "done", "2026-12-09" to "missed"), days)
        assertNull(LifeLog.parseHabitDays(obj("""{"ok":true}""")))
        val end = LocalDate.of(2026, 12, 11)
        val year = LifeLog.habitYearGrid(days, end)
        assertEquals(365, year.cells.size)
        assertEquals("2026-12-11", year.cells.last().day)
        assertEquals(1, year.ticked) // a missed day is not a tick
        assertTrue(year.lead in 0..6)
        val m = LifeLog.monthCalendar(days, java.time.YearMonth.of(2026, 12), end)
        assertEquals("December 2026", m.title)
        assertEquals(1, m.ticked)
        assertTrue(m.weeks.all { it.size == 7 })
        val flat = m.weeks.flatten().filterNotNull()
        assertEquals(31, flat.size)
        assertEquals("future", flat.first { it.date == 12 }.state)
        assertEquals("missed", flat.first { it.date == 9 }.state)
        assertEquals("done", flat.first { it.date == 10 }.state)
    }

    @Test
    fun `the calendar sends nothing and has no score, streak or percentage`() {
        val code = source("ui/screens/HabitCalendar.kt")
        assertFalse(code.contains("JarvisRuntime.tickHabit"))
        assertFalse(code.contains("JarvisRuntime.untickHabit"))
        assertFalse(code.contains("JarvisRuntime.stopHabit"))
        assertFalse(Regex("""(val|var|fun)\s+\w*(streak|percent|average|score)""", RegexOption.IGNORE_CASE).containsMatchIn(code))
        assertTrue(source("ui/screens/HabitsMoodPlate.kt").contains("HabitCalendar(habit.id"))
    }

    @Test
    fun `pause mode reads ranges, hatches only untouched days and has its own routes`() {
        assertEquals("/api/habits/h0123456789/pause", LifeLog.pausePath("h0123456789"))
        assertEquals("/api/habits/h0123456789/resume", LifeLog.resumePath("h0123456789"))
        assertEquals("""{"days":14}""", LifeLog.pauseBody(14))
        assertEquals("{}", LifeLog.pauseBody(null))
        assertEquals(listOf("1 week", "2 weeks", "1 month", "Until I resume"), LifeLog.PAUSE_CHOICES.map { it.label })
        val body = obj("""{"ok":true,"habit":{"pauses":[{"from":"2026-12-10","to":"2026-12-12"},{"from":"bad","to":""},{"from":"2026-12-14","to":""}]}}""")
        val pauses = LifeLog.parsePauses(body)
        assertEquals(listOf(LifeLog.PauseRange("2026-12-10", "2026-12-12"), LifeLog.PauseRange("2026-12-14", "")), pauses)
        val days = mapOf("2026-12-11" to "done")
        val year = LifeLog.habitYearGrid(days, LocalDate.of(2026, 12, 14), 6, pauses)
        assertEquals(listOf("none", "paused", "done", "paused", "none", "paused"), year.cells.map { it.state })
        assertEquals(1, year.ticked)
        val m = LifeLog.monthCalendar(days, java.time.YearMonth.of(2026, 12), LocalDate.of(2026, 12, 14), pauses)
        assertEquals(3, m.weeks.flatten().filterNotNull().count { it.state == "paused" })
        val v = LifeLog.parseHabits(obj("""{"habits":[{"id":"h0123456789","text":"a","active":true,"paused":true,"paused_until":"2026-12-20","history":[]}]}"""))!!
        assertTrue(v.habits[0].paused)
        assertEquals("Paused until 2026-12-20.", LifeLog.pauseWords(v.habits[0]))
        assertEquals("Paused until you resume it.", LifeLog.pauseWords(v.habits[0].copy(pausedUntil = "")))
    }
}
