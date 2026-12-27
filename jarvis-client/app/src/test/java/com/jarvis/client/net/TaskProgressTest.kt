package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneOffset
import java.util.Locale

/** [TaskProgress]: the `now` and `history` lists of `GET /api/task`, and the words drawn from them. */
class TaskProgressTest {

    private fun read(json: String) = TaskProgress.parse(Json.parseToJsonElement(json).jsonObject)

    private val full = """
        {"available": true, "running": true, "paused": false, "last_resumed": null,
         "recent": [{"what": "paused"}],
         "now": [
           {"kind": "task", "id": "t-7", "title": "Computer control", "step": 2, "of": 4,
            "percent": 50, "seconds": 75, "seconds_left": 30, "estimated": true, "basis": "steps"},
           {"kind": "job", "title": "Background job", "step": 1, "of": null, "percent": null,
            "seconds": 600, "seconds_left": null, "estimated": false, "stuck": true,
            "note": "No step has moved for 10 minutes."},
           {"kind": "preset", "title": "Loading the \"General\" preset", "seconds": 4}
         ],
         "history": [
           {"id": "t-6", "kind": "task", "tool": "computer", "title": "Computer control",
            "outcome": "stopped", "started": 1765800000, "finished": 1765800125, "seconds": 125,
            "step": 4, "of": 5, "steps_done": 3,
            "lines": [{"step": 1, "words": "Step 1/5: opening the browser", "seconds": 12},
                      {"step": 2, "words": null, "seconds": 40}]},
           {"id": "d-1", "kind": "download", "title": "Downloading a model", "outcome": "done",
            "started": 1765790000, "finished": 1765793900, "seconds": 3900, "of": 1}
         ]}
    """.trimIndent()

    @Test fun a_full_answer_reads_both_lists() {
        val r = read(full)
        assertEquals(3, r.now.size)
        val task = r.now[0]
        assertEquals("task", task.kind)
        assertEquals("t-7", task.id)
        assertEquals(2, task.step)
        assertEquals(4, task.of)
        assertEquals(50.0, task.percent!!, 0.0)
        assertEquals(30.0, task.secondsLeft!!, 0.0)
        assertTrue(task.estimated)
        assertEquals("steps", task.basis)
        assertTrue(r.now[1].stuck)
        assertEquals("No step has moved for 10 minutes.", r.now[1].note)
        assertNull(r.now[1].of)
        assertNull(r.now[1].secondsLeft)

        assertEquals(2, r.history.size)
        val past = r.history[0]
        assertEquals("stopped", past.outcome)
        assertEquals(3, past.stepsDone)
        assertEquals(2, past.lines.size)
        assertNull(past.lines[1].words)
        assertTrue(r.taskRunning)
        assertFalse(r.isEmpty)
    }

    @Test fun an_empty_answer_is_empty_and_runs_nothing() {
        for (json in listOf("""{}""", """{"now": [], "history": []}""", """{"now": null, "history": null}""")) {
            val r = read(json)
            assertTrue(json, r.isEmpty)
            assertFalse(json, r.taskRunning)
        }
    }

    @Test fun an_older_pc_without_history_or_basis_still_reads() {
        val r = read("""{"available": true, "now": [{"kind": "task", "title": "Computer control", "step": 1}]}""")
        assertEquals(1, r.now.size)
        assertTrue(r.history.isEmpty())
        val item = r.now[0]
        assertNull(item.basis)
        assertNull(item.id)
        assertNull(item.of)
        assertNull(item.percent)
        assertNull(item.secondsLeft)
        assertFalse(item.estimated)
        assertFalse(item.stuck)
        assertTrue(r.taskRunning)
    }

    @Test fun odd_rows_and_missing_titles_never_throw() {
        val r = read(
            """{"now": ["not an object", 3, {"title": ""}],
                "history": [{"lines": "not a list"}, {"outcome": "", "lines": [1, {"seconds": "x"}]}]}""",
        )
        assertEquals(1, r.now.size)
        assertEquals(TaskProgress.TITLE_FALLBACK, r.now[0].title)
        assertFalse(r.taskRunning)
        assertEquals(2, r.history.size)
        assertEquals(TaskProgress.PAST_TITLE_FALLBACK, r.history[0].title)
        assertEquals("ended", r.history[1].outcome)
        assertTrue(r.history[0].lines.isEmpty())
        assertEquals(1, r.history[1].lines.size)
        assertNull(r.history[1].lines[0].seconds)
    }

    @Test fun seconds_read_as_plain_words() {
        assertEquals("0 s", TaskProgress.words(-5.0))
        assertEquals("45 s", TaskProgress.words(45.0))
        assertEquals("59 s", TaskProgress.words(59.4))
        assertEquals("1 min", TaskProgress.words(60.0))
        assertEquals("3 min", TaskProgress.words(170.0))
        assertEquals("59 min", TaskProgress.words(59 * 60.0))
        assertEquals("1 h", TaskProgress.words(3599.0))
        assertEquals("1 h 5 min", TaskProgress.words(3900.0))
        assertEquals("2 h", TaskProgress.words(7200.0))
    }

    @Test fun the_now_line_says_only_what_the_pc_sent() {
        val r = read(full)
        assertEquals("Computer control - step 2 of 4 - about 30 s left (estimate)", TaskProgress.line(r.now[0]))
        assertEquals("Background job - step 1", TaskProgress.line(r.now[1]))
        assertEquals("Loading the \"General\" preset", TaskProgress.line(r.now[2]))
        // A time left under a second is not promised; a firm one has no "(estimate)".
        val firm = read("""{"now": [{"kind": "task", "title": "Copying", "seconds_left": 90, "estimated": false}]}""")
        assertEquals("Copying - about 2 min left", TaskProgress.line(firm.now[0]))
        val zero = read("""{"now": [{"kind": "task", "title": "Copying", "seconds_left": 0.4, "estimated": true}]}""")
        assertEquals("Copying", TaskProgress.line(zero.now[0]))
    }

    @Test fun the_guess_basis_is_said_plainly() {
        assertEquals("Guessed from the steps done so far.", TaskProgress.basisWords("steps"))
        assertEquals("Guessed from how long this took last time.", TaskProgress.basisWords("last_time"))
        assertNull(TaskProgress.basisWords(null))
        assertNull(TaskProgress.basisWords("something new"))
    }

    @Test fun a_recent_row_says_outcome_length_and_age() {
        val r = read(full)
        val now = 1765800125.0 + 300
        assertEquals("Stopped · took 2 min · 5 min ago", TaskProgress.pastSummary(r.history[0], now))
        assertEquals("Done · took 1 h 5 min · just now", TaskProgress.pastSummary(r.history[1], 1765793900.0 + 10))
        assertEquals("Ended", TaskProgress.pastSummary(read("""{"history": [{}]}""").history[0], now))
    }

    @Test fun see_more_says_how_far_it_got() {
        val r = read(full)
        assertEquals("stopped after step 3 of 5", TaskProgress.reachedWords(r.history[0]))
        assertEquals("the 1 step done", TaskProgress.reachedWords(r.history[1]))
        fun past(json: String) = read("""{"history": [$json]}""").history[0]
        assertEquals("failed at step 2 of 5", TaskProgress.reachedWords(past("""{"outcome": "failed", "step": 2, "of": 5, "steps_done": 1}""")))
        assertEquals("all 5 steps done", TaskProgress.reachedWords(past("""{"outcome": "done", "of": 5, "steps_done": 5}""")))
        assertEquals("paused after step 2", TaskProgress.reachedWords(past("""{"outcome": "paused", "step": 2, "steps_done": 2}""")))
        assertEquals("stopped before the first step", TaskProgress.reachedWords(past("""{"outcome": "stopped", "of": 3, "steps_done": 0}""")))
        assertNull(TaskProgress.reachedWords(past("""{"outcome": "stopped"}""")))
        // A job or a download: the PC knows no steps and sends steps_done 0.
        assertNull(TaskProgress.reachedWords(past("""{"outcome": "stopped", "step": null, "of": null, "steps_done": 0}""")))
    }

    @Test fun step_lines_and_times() {
        val past = read(full).history[0]
        assertEquals("Step 1/5: opening the browser · 12 s", TaskProgress.stepLine(past.lines[0]))
        assertEquals("Step 2 · 40 s", TaskProgress.stepLine(past.lines[1]))
        assertEquals("A step", TaskProgress.stepLine(TaskProgress.StepLine(null, null, null)))
        val times = TaskProgress.timesWords(past, ZoneOffset.UTC, Locale.UK)
        assertEquals("Started 12:00 · finished 12:02", times)
        assertNull(TaskProgress.timesWords(read("""{"history": [{}]}""").history[0], ZoneOffset.UTC, Locale.UK))
    }

    @Test fun home_shows_the_first_item_that_is_not_shown_elsewhere() {
        val only = read("""{"now": [{"kind": "answer", "title": "Thinking"}, {"kind": "preset", "title": "x"},
            {"kind": "approval", "title": "Waiting"}]}""")
        assertNull(TaskProgress.homeItem(only))
        assertEquals("Computer control", TaskProgress.homeItem(read(full))?.title)
    }

    @Test fun a_scheduled_run_is_named_from_the_schedule_or_plainly() {
        val row = read("""{"history": [{"id": "sched_s1_5", "kind": "scheduled", "job": "s1",
            "title": "A scheduled job", "outcome": "done"}]}""").history[0]
        assertEquals("s1", row.job)
        assertEquals("Scheduled: summarize my week",
            TaskProgress.scheduledTitle("  summarize my week "))
        assertEquals("A scheduled job", TaskProgress.scheduledTitle(null))
        assertEquals("A scheduled job", TaskProgress.scheduledTitle(""))
        assertEquals("Newest answer: Busy week.", TaskProgress.answerLine("Busy week."))
        assertNull(TaskProgress.answerLine(" "))
    }

    @Test fun open_my_tasks_is_the_only_route_that_opens_the_tasks_screen() {
        assertEquals("tasks", TaskProgress.openFromRoute("""{"open_brain": "tasks"}"""))
        assertNull(TaskProgress.openFromRoute("""{"open_brain": "projects"}"""))
        assertNull(TaskProgress.openFromRoute("not json"))
        assertNull(TaskProgress.openFromRoute(null))
    }
}
