package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.TaskBoard
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * One Tasks board, the phone's half (2026-12-12): it reads the PC's four columns
 * and closes ONE finished or stopped item per tap. Closing cancels nothing.
 */
class TaskBoardTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private val answer = """{"ok": true, "task_board": {"total": 3, "unread": ["Background jobs"], "columns": [
        {"key": "working", "title": "Working", "note": "Atlas is on it.", "count": 1, "items": [
          {"id": "plan:t1", "source": "plan", "state": "running", "column": "working",
           "what": "A job with several steps", "state_words": "Running", "where": "The job list",
           "can_close": false, "since": 10, "step": 2, "steps": 5}]},
        {"key": "ready", "title": "Ready for you", "note": "Waiting.", "count": 0, "items": []},
        {"key": "stopped", "title": "Stopped", "note": "Stays.", "count": 0, "items": []},
        {"key": "done", "title": "Done", "note": "Stays.", "count": 32, "items": [
          {"id": "job:j9", "source": "job", "state": "done", "column": "done",
           "what": "A background job", "state_words": "Finished", "where": "Background jobs",
           "can_close": true, "since": 9}]}]}}"""

    @Test
    fun theFourColumnsAreReadInThePcsOwnWords() {
        val v = TaskBoard.read(obj(answer))!!
        assertEquals(listOf("working", "ready", "stopped", "done"), v.columns.map { it.key })
        assertEquals("Ready for you", v.columns[1].title)
        val running = v.columns[0].items.single()
        assertEquals("plan:t1", running.id)
        assertFalse("work that is still going is never closable", running.canClose)
        assertTrue(v.columns[3].items.single().canClose)
        assertEquals(listOf("Background jobs"), v.unread)
        assertEquals("Could not read: Background jobs.", TaskBoard.unreadLine(v))
    }

    @Test
    fun aColumnPastTheLimitCountsTheRestInsteadOfHidingThem() {
        val done = TaskBoard.read(obj(answer))!!.columns[3]
        assertEquals(31, done.older)
        assertEquals(0, TaskBoard.read(obj(answer))!!.columns[0].older)
    }

    @Test
    fun theDetailLineMatchesTheDesktops() {
        val v = TaskBoard.read(obj(answer))!!
        // task-board.js itemDetail: state words, step, percent, "in" where - joined by " · ".
        assertEquals("Running · step 2 of 5 · in The job list", TaskBoard.detail(v.columns[0].items[0]))
        assertEquals("Finished · in Background jobs", TaskBoard.detail(v.columns[3].items[0]))
    }

    @Test
    fun anAnswerWithNoBoardIsNeverDrawnAsEmpty() {
        assertNull(TaskBoard.read(obj("""{"ok": true}""")))
        assertNull(TaskBoard.read(null))
    }

    @Test
    fun closeSendsExactlyTheOneItemsId() {
        val body = obj(TaskBoard.closeBody("job:j9"))
        assertEquals(setOf("close"), body.keys)
        assertEquals("job:j9", body.getValue("close").toString().trim('"'))
    }

    @Test
    fun theWordsAfterACloseAreThePcs() {
        val pc = "Closed. It is off the board; nothing was cancelled or undone."
        assertEquals(pc, TaskBoard.said(DesktopWrite.Outcome.Done(pc)))
        assertTrue(TaskBoard.said(DesktopWrite.Outcome.Refused("That one is still going.")).startsWith("Nothing changed."))
        assertNotNull(TaskBoard.failure(ApiError.NotFound))
        assertNull(TaskBoard.failure(ApiError.BadToken))
    }

    @Test
    fun thePlateIsOnBrainAndListedInItsSection() {
        val root = generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "src/main/java/com/jarvis/client").isDirectory }
        val screens = File(root, "src/main/java/com/jarvis/client/ui/screens")
        assertTrue(File(screens, "BrainScreen.kt").readText().contains("plate(\"task-board\""))
        assertTrue(File(screens, "BrainSections.kt").readText().contains("Plate(\"task-board\""))
    }
}
