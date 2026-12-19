package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.net.JobRecord
import com.jarvis.client.net.TaskBoard
import com.jarvis.client.net.TaskBoard.Lane
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The task board (2026-12-19): off by default, every job state in a lane, the desktop's lanes. */
class TaskBoardTest {

    private fun job(state: String) = JobRecord(id = state + Math.random(), state = state)

    @Test
    fun offByDefaultAndReachableByChat() {
        assertFalse(Look().taskBoard)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("task_board"))
    }

    @Test
    fun everyJobStateHasALane() {
        val want = mapOf(
            "queued" to Lane.WORKING, "running" to Lane.WORKING,
            "waiting_approval" to Lane.NEEDS, "done" to Lane.DONE,
            "failed" to Lane.STOPPED, "cancelled" to Lane.STOPPED,
        )
        for ((s, l) in want) assertEquals(s, l, TaskBoard.laneOf(s))
        assertEquals(Lane.WORKING, TaskBoard.laneOf(""))
        val py = File("../../backend/jarvis_jobs.py").takeIf { it.exists() } ?: File("../backend/jarvis_jobs.py")
        val states = Regex("""^STATES = \(([^)]*)\)""", RegexOption.MULTILINE).find(py.readText())!!
            .groupValues[1].let { Regex("\"([a-z_]+)\"").findAll(it).map { m -> m.groupValues[1] }.toSet() }
        assertEquals(want.keys, states)
    }

    @Test
    fun countsAndFilter() {
        val jobs = listOf(job("running"), job("queued"), job("waiting_approval"), job("failed"), job("done"))
        val c = TaskBoard.counts(jobs, cards = 2)
        assertEquals(3, c[Lane.NEEDS])
        assertEquals(2, c[Lane.WORKING])
        assertEquals("Needs you 3", TaskBoard.label(Lane.NEEDS, c))
        assertEquals(1, TaskBoard.inLane(jobs, Lane.DONE).size)
        assertEquals(jobs, TaskBoard.inLane(jobs, null))
    }

    @Test
    fun theDesktopHasTheSameLanes() {
        val js = File("../../jarvis-desktop/src/task-board.js").takeIf { it.exists() }
            ?: File("../jarvis-desktop/src/task-board.js")
        val src = js.readText()
        for (l in Lane.entries) assertTrue(l.words, src.contains("\"${l.words}\""))
    }
}
