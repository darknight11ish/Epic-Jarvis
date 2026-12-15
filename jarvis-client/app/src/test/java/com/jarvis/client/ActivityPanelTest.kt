package com.jarvis.client

import com.jarvis.client.data.ActivityPanelMode as M
import com.jarvis.client.net.ActivityPanel
import com.jarvis.client.net.ActivityPanel.Mark
import com.jarvis.client.net.ActivityPanel.State
import com.jarvis.client.net.ActivityPanel.Where
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The live activity panel's feed: built only from what the phone already
 * receives (the `activity` sentence, the `step` event, `GET /api/task`'s
 * `now` list), so it can never show more than the PC sent.
 */
class ActivityPanelTest {

    private fun step(json: String, at: Long) = ActivityPanel.fromStep(Json.parseToJsonElement(json), at)

    // ---- the device sentence, taken apart -------------------------------

    @Test fun the_three_device_sentences_the_pc_sends_are_read() {
        // Word for word what jarvis_ui_control / _browser_control / _android_control send.
        val pc = ActivityPanel.progress("Step 2/5: a click in another program's window")!!
        assertEquals(2, pc.step); assertEquals(5, pc.of); assertEquals("a click", pc.action)
        assertEquals(Where.PC, pc.where)
        assertEquals(Where.BROWSER, ActivityPanel.progress("Step 1/3: typing in the browser")!!.where)
        assertEquals(Where.PHONE, ActivityPanel.progress("Step 3/3: a tap on the phone")!!.where)
        assertEquals("Step 2 of 5: a click", pc.line())
    }

    @Test fun any_other_sentence_is_not_a_device_step() {
        assertNull(ActivityPanel.progress(null))
        assertNull(ActivityPanel.progress(""))
        assertNull(ActivityPanel.progress("Using calculator..."))
        assertNull(ActivityPanel.progress("Talking to Gemini: message 3 of 5."))
        assertNull(ActivityPanel.progress("Step 0/0: a click"))
        assertNull(ActivityPanel.fromActivity("Thinking", 1L))
    }

    @Test fun a_step_past_the_end_is_held_at_the_end_and_an_unknown_ending_keeps_no_place() {
        val p = ActivityPanel.progress("Step 9/4: something new")!!
        assertEquals(4, p.step)
        assertNull(p.where)
        assertEquals("something new", p.action)
    }

    // ---- rows -----------------------------------------------------------

    @Test fun a_tool_start_and_finish_fold_into_one_ticked_row() {
        var log = emptyList<ActivityPanel.Entry>()
        log = ActivityPanel.append(log, step("""{"phase": "model", "round": 1}""", 1))
        log = ActivityPanel.append(log, step("""{"phase": "tool_started", "tool": "web_search"}""", 2))
        val running = ActivityPanel.rows(log, running = true)
        assertEquals(listOf("Using web search"), running.map { it.text })
        assertEquals(Mark.RUNNING, running.single().mark)

        log = ActivityPanel.append(log, step("""{"phase": "tool_finished", "tool": "web_search", "ok": true}""", 3))
        val done = ActivityPanel.rows(log, running = true).single()
        assertEquals("Used web search", done.text)
        assertEquals(Mark.OK, done.mark)
        assertEquals(2L, done.atMs) // the row keeps the time it started
    }

    @Test fun a_failed_or_refused_tool_says_so() {
        val log = listOf(
            step("""{"phase": "tool_started", "tool": "file_read"}""", 1),
            step("""{"phase": "tool_finished", "tool": "file_read", "ok": false}""", 2),
            step("""{"phase": "tool_refused", "tool": "shell_exec"}""", 3),
            step("""{"phase": "tool_refused", "tool": "unknown"}""", 4),
        )
        val rows = ActivityPanel.rows(log, running = true)
        assertEquals(
            listOf("file read failed", "shell exec not allowed", "Asked for a tool Atlas does not have"),
            rows.map { it.text },
        )
        assertEquals(listOf(Mark.FAILED, Mark.REFUSED, Mark.REFUSED), rows.map { it.mark })
    }

    @Test fun device_steps_tick_as_the_next_one_arrives() {
        var log = emptyList<ActivityPanel.Entry>()
        for ((i, s) in listOf(
            "Step 1/3: a click in another program's window",
            "Step 2/3: typing in another program's window",
            "Step 3/3: a click in another program's window",
        ).withIndex()) {
            log = ActivityPanel.append(log, ActivityPanel.fromActivity(s, i.toLong())!!)
        }
        val rows = ActivityPanel.rows(log, running = true)
        assertEquals(
            listOf("Step 1 of 3: a click", "Step 2 of 3: typing", "Step 3 of 3: a click"),
            rows.map { it.text },
        )
        assertEquals(listOf(Mark.OK, Mark.OK, Mark.RUNNING), rows.map { it.mark })
        assertTrue(rows.all { it.where == Where.PC })
    }

    @Test fun the_same_step_said_twice_is_one_row() {
        val e = ActivityPanel.fromActivity("Step 1/2: a tap on the phone", 1)!!
        val log = ActivityPanel.append(ActivityPanel.append(emptyList(), e), e.copy(atMs = 2))
        assertEquals(1, log.size)
    }

    @Test fun once_the_run_is_over_nothing_is_drawn_as_still_running() {
        val log = listOf(
            ActivityPanel.fromActivity("Step 1/2: a tap on the phone", 1)!!,
            step("""{"phase": "tool_started", "tool": "control_phone"}""", 2),
        )
        val rows = ActivityPanel.rows(log, running = false)
        assertTrue(rows.none { it.mark == Mark.RUNNING })
    }

    @Test fun writing_the_answer_is_one_row_ticked_once_something_follows() {
        val log = listOf(
            step("""{"phase": "answer"}""", 1),
            step("""{"phase": "answer"}""", 2),
            step("""{"phase": "tool_started", "tool": "calculator"}""", 3),
        )
        val rows = ActivityPanel.rows(log, running = true)
        assertEquals(listOf("Writing the answer", "Using calculator"), rows.map { it.text })
        assertEquals(Mark.OK, rows[0].mark)
    }

    @Test fun the_log_keeps_only_the_newest() {
        var log = emptyList<ActivityPanel.Entry>()
        repeat(ActivityPanel.KEEP + 5) { log = ActivityPanel.append(log, step("""{"phase": "answer"}""", it.toLong())) }
        assertEquals(ActivityPanel.KEEP, log.size)
        assertEquals(5L, log.first().atMs)
    }

    @Test fun the_summary_counts_tools_and_steps_by_device() {
        val log = listOf(
            step("""{"phase": "tool_started", "tool": "web_search"}""", 1),
            step("""{"phase": "tool_finished", "tool": "web_search", "ok": true}""", 2),
            ActivityPanel.fromActivity("Step 1/2: a click in another program's window", 3)!!,
            ActivityPanel.fromActivity("Step 2/2: typing in the browser", 4)!!,
            ActivityPanel.fromActivity("Step 1/1: a tap on the phone", 5)!!,
        )
        assertEquals(
            "Used 1 tool · 2 steps on your PC · 1 step on your phone",
            ActivityPanel.summary(ActivityPanel.rows(log, running = true)),
        )
        assertNull(ActivityPanel.summary(emptyList()))
    }

    @Test fun tool_names_read_as_words() {
        assertEquals("web search", ActivityPanel.toolWords("web_search"))
        assertEquals("a tool", ActivityPanel.toolWords(null))
        assertEquals("a tool Atlas does not have", ActivityPanel.toolWords("unknown"))
    }

    // ---- the run and the chip ------------------------------------------

    @Test fun a_run_starts_when_atlas_gets_busy_and_ends_when_it_goes_quiet() {
        var run: ActivityPanel.Run? = null
        run = ActivityPanel.nextRun(run, Activity.IDLE, 0)
        assertNull(run)
        run = ActivityPanel.nextRun(run, Activity.THINKING, 1_000)
        assertEquals(1_000L, run!!.startedMs)
        run = ActivityPanel.nextRun(run, Activity.WORKING, 2_000)
        assertEquals(1_000L, run!!.startedMs) // the same run
        run = ActivityPanel.nextRun(run, Activity.IDLE, 43_000)
        assertEquals(43_000L, run!!.endedMs)
        run = ActivityPanel.nextRun(run, Activity.WORKING, 50_000)
        assertEquals(50_000L, run!!.startedMs) // a new run
        assertNull(run.endedMs)
        // Listening is the owner talking, not Atlas working.
        assertFalse(ActivityPanel.busy(Activity.LISTENING))
    }

    @Test fun the_chip_says_one_true_thing_in_a_fixed_order() {
        val running = ActivityPanel.Run(startedMs = 0)
        assertEquals(State.OFFLINE, ActivityPanel.chip(Activity.WORKING, false, 1, running, 1_000).state)
        assertEquals(
            "Waiting for your OK",
            ActivityPanel.chip(Activity.WORKING, true, 1, running, 1_000).text,
        )
        assertEquals(
            "Waiting for your OK (2 cards)",
            ActivityPanel.chip(Activity.WORKING, true, 2, running, 1_000).text,
        )
        assertEquals("Paused", ActivityPanel.chip(Activity.PAUSED, true, 0, running, 1_000).text)
        assertEquals("Working · 0:42", ActivityPanel.chip(Activity.WORKING, true, 0, running, 42_000).text)
    }

    @Test fun after_a_run_the_chip_says_done_or_stopped_for_a_while() {
        val ended = ActivityPanel.Run(startedMs = 0, endedMs = 65_000)
        assertEquals("Done · took 1:05", ActivityPanel.chip(Activity.IDLE, true, 0, ended, 70_000).text)
        assertEquals(
            State.STOPPED,
            ActivityPanel.chip(Activity.IDLE, true, 0, ended.copy(stopped = true), 70_000).state,
        )
        assertEquals(
            "Nothing running",
            ActivityPanel.chip(Activity.IDLE, true, 0, ended, 65_000 + ActivityPanel.DONE_FOR_MS + 1).text,
        )
        assertEquals("Nothing running", ActivityPanel.chip(Activity.IDLE, true, 0, null, 0).text)
    }

    @Test fun elapsed_reads_like_a_clock() {
        assertEquals("0:00", ActivityPanel.elapsed(-5))
        assertEquals("0:42", ActivityPanel.elapsed(42_400))
        assertEquals("12:03", ActivityPanel.elapsed(723_000))
        assertEquals("1:02:03", ActivityPanel.elapsed(3_723_000))
    }

    // ---- the PC's `now` list -------------------------------------------

    @Test fun the_now_list_is_read_in_the_pcs_order_and_words() {
        val items = ActivityPanel.parseNow(
            Json.parseToJsonElement(
                """{"now": [
                  {"kind": "task", "title": "Computer control", "step": 2, "of": 5, "seconds": 42},
                  {"kind": "approval", "title": "Waiting for your OK: Send an email", "seconds": 4},
                  {"kind": "job", "title": "Tidying your notes", "seconds": 600, "stuck": true,
                   "note": "No word from it for 10 min, so it may be stuck. You can cancel it in Work."},
                  {"kind": "answer", "title": ""},
                  "not a row"
                ]}""",
            ).jsonObject,
        )
        assertEquals(3, items.size)
        assertEquals("Computer control · step 2 of 5 · 42 s so far", ActivityPanel.nowLine(items[0]))
        assertEquals("Waiting for your OK: Send an email · 4 s so far", ActivityPanel.nowLine(items[1]))
        assertEquals(
            "Tidying your notes · 10 min 0 s so far · No word from it for 10 min, so it may be stuck. You can cancel it in Work.",
            ActivityPanel.nowLine(items[2]),
        )
    }

    @Test fun no_now_list_means_nothing_listed() {
        assertTrue(ActivityPanel.parseNow(null).isEmpty())
        assertTrue(ActivityPanel.parseNow(Json.parseToJsonElement("{}").jsonObject).isEmpty())
    }

    // ---- opening by itself ---------------------------------------------

    @Test fun driving_a_device_is_only_a_device_step_in_the_run_that_is_going() {
        val run = ActivityPanel.Run(startedMs = 100)
        val toolOnly = listOf(step("""{"phase": "tool_started", "tool": "web_search"}""", 150))
        assertFalse(ActivityPanel.drivingDevice(toolOnly, run))
        val old = listOf(ActivityPanel.fromActivity("Step 1/2: a tap on the phone", 50)!!)
        assertFalse(ActivityPanel.drivingDevice(old, run)) // from an earlier run
        val now = old + ActivityPanel.fromActivity("Step 2/2: a tap on the phone", 150)!!
        assertTrue(ActivityPanel.drivingDevice(now, run))
        assertFalse(ActivityPanel.drivingDevice(now, run.copy(endedMs = 200)))
        assertNotNull(now.last().progress)
    }

    @Test fun the_pill_shows_while_a_run_goes_and_a_minute_after() {
        assertFalse(ActivityPanel.pillShown(null, 0))
        assertTrue(ActivityPanel.pillShown(ActivityPanel.Run(startedMs = 0), 999_999))
        val ended = ActivityPanel.Run(startedMs = 0, endedMs = 10_000)
        assertTrue(ActivityPanel.pillShown(ended, 10_000 + ActivityPanel.PILL_AFTER_MS))
        assertFalse(ActivityPanel.pillShown(ended, 10_001 + ActivityPanel.PILL_AFTER_MS))
    }

    @Test fun a_phone_that_never_chose_opens_the_panel_while_atlas_drives_a_device() {
        assertEquals(com.jarvis.client.data.ActivityPanelMode.DEVICES, com.jarvis.client.data.ActivityPanelMode.fromWire(null))
        assertEquals(com.jarvis.client.data.ActivityPanelMode.DEVICES, com.jarvis.client.data.ActivityPanelMode.fromWire("nonsense"))
        for (m in com.jarvis.client.data.ActivityPanelMode.entries) {
            assertEquals(m, com.jarvis.client.data.ActivityPanelMode.fromWire(m.wire))
            assertFalse("${m.label} says Jarvis", m.label.contains("Jarvis") || m.about.contains("Jarvis"))
        }
    }

    @Test fun the_panel_opens_by_itself_per_the_setting_and_stays_closed_once_closed() {
        val run = ActivityPanel.Run(startedMs = 100)
        val noDevice = listOf(step("""{"phase":"tool_started","tool":"web_search"}""", 150))
        val device = noDevice + ActivityPanel.fromActivity("Step 1/3: a click on the phone", 160)!!
        assertFalse(ActivityPanel.opensItself(M.OFF, device, run, null))
        assertTrue(ActivityPanel.opensItself(M.ALWAYS, noDevice, run, null))
        assertFalse(ActivityPanel.opensItself(M.DEVICES, noDevice, run, null))
        assertTrue(ActivityPanel.opensItself(M.DEVICES, device, run, null))
        assertFalse(ActivityPanel.opensItself(M.DEVICES, device, run, closedFor = 100))
        assertFalse(ActivityPanel.opensItself(M.ALWAYS, device, run.copy(endedMs = 200), null))
    }

    @Test fun a_tap_on_the_circle_opens_the_app_as_before_when_nothing_ran() {
        assertFalse(ActivityPanel.tapOpensPanel(M.ALWAYS, null, 0))
        assertTrue(ActivityPanel.tapOpensPanel(M.DEVICES, ActivityPanel.Run(0), 5))
        assertFalse(ActivityPanel.tapOpensPanel(M.OFF, ActivityPanel.Run(0), 5))
    }

    @Test fun the_current_line_is_the_device_step_or_the_busy_sentence() {
        assertEquals("Step 2 of 5: a click", ActivityPanel.current(com.jarvis.client.Activity.WORKING, "Step 2/5: a click in the browser"))
        assertEquals("Looking it up", ActivityPanel.current(com.jarvis.client.Activity.THINKING, "Looking it up"))
        assertEquals(null, ActivityPanel.current(com.jarvis.client.Activity.IDLE, "Step 2/5: a click in the browser"))
    }

    @Test fun the_panel_over_other_apps_hides_the_steps_behind_app_lock() {
        val chip = ActivityPanel.Chip(State.WORKING, "Working · 0:12")
        val rows = (1..7).map { ActivityPanel.Row(it.toLong(), "Used tool $it", Mark.OK, null) }
        val open = ActivityPanel.overlayLines(chip, "Step 2 of 5: a click", rows, locked = false) { "t$it" }
        assertEquals("Working · 0:12", open[0])
        assertEquals("Step 2 of 5: a click", open[1])
        assertEquals(2 + ActivityPanel.OVERLAY_ROWS, open.size)
        assertEquals("✓ Used tool 7 · t7", open.last())
        val locked = ActivityPanel.overlayLines(chip, "Step 2 of 5: a click", rows, locked = true) { "t$it" }
        assertEquals(listOf("Working · 0:12", ActivityPanel.LOCKED_LINE), locked)
    }
}
