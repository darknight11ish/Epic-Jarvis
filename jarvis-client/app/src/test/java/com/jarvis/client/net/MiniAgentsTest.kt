package com.jarvis.client.net

import com.jarvis.client.face.MiniAgent
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [MiniAgents]: what the PC says about each mini agent, and the words and little characters made from it. */
class MiniAgentsTest {
    private fun json(text: String) = Json.parseToJsonElement(text)

    private val running = json(
        """{"active": true, "state": "running", "items": [
            {"n": 1, "name": "Fox", "state": "working", "doing": "working on your files", "tries": 1},
            {"n": 2, "name": "Moth", "state": "needs_you", "doing": "waiting for your yes to read its web pages"},
            {"n": 3, "name": "Sprout", "state": "done", "doing": "finished"}]}""",
    )

    @Test fun each_row_says_its_state_in_words_and_offers_stop_only_while_it_can_help() {
        val rows = MiniAgents.rows(running)
        assertEquals(
            listOf(
                "Fox: working on your files",
                "Moth: needs you, waiting for your yes to read its web pages",
                "Sprout: finished",
            ),
            rows.map { it.line },
        )
        assertEquals(listOf(true, true, false), rows.map { it.canStop })
        assertEquals("""{"agent":2}""", MiniAgents.stopBody(rows[1].n))
    }

    @Test fun a_states_word_is_not_said_twice() {
        fun line(state: String, doing: String) = MiniAgents.Row(1, "Fox", state, doing).line
        assertEquals("Fox: stuck, so it is trying another way", line("stuck", "stuck, so it is trying another way"))
        assertEquals("Fox: waiting for its turn", line("waiting", "waiting for its turn"))
        assertEquals("Fox: working, reading a file", line("working", "reading a file"))
    }

    @Test fun the_face_shows_them_only_once_the_job_has_begun() {
        assertEquals(
            listOf(MiniAgent("fox", "working"), MiniAgent("moth", "needs_you"), MiniAgent("sprout", "done")),
            MiniAgents.shown(running)!!.list,
        )
        assertEquals(MiniAgents.KEEP_MS, MiniAgents.shown(running)!!.keepMs)
        val asking = MiniAgents.shown(json("""{"active": true, "state": "asking", "items": [{"n": 1, "name": "Fox", "state": "waiting"}]}"""))!!
        assertTrue(asking.list.isEmpty())
        val done = MiniAgents.shown(json("""{"active": false, "state": "done", "items": [{"n": 1, "name": "Fox", "state": "done"}]}"""))!!
        assertEquals(1, done.list.size)
        assertEquals(MiniAgents.DONE_MS, done.keepMs)
    }

    @Test fun nothing_is_guessed_from_what_it_does_not_know() {
        assertNull(MiniAgents.shown(null))
        assertNull(MiniAgents.shown(json("""{"items": []}""")))
        assertNull(MiniAgents.shown(json("""[1]""")))
        val odd = json("""{"active": true, "state": "running", "items": [3, {"n": 1}, {"n": 2, "name": "Moth", "state": "dancing"},
            {"n": "x", "name": "Box", "state": "working"}, {"n": 4, "name": "Drop", "state": "working"}]}""")
        assertEquals(listOf("Drop: working"), MiniAgents.rows(odd).map { it.line })
        assertTrue(MiniAgents.rows(json("""{"active": false, "items": [{"n": 1, "name": "Fox", "state": "done"}]}""")).isEmpty())
        val six = (1..6).joinToString { """{"n": $it, "name": "Fox", "state": "working"}""" }
        assertEquals(5, MiniAgents.rows(json("""{"active": true, "items": [$six]}""")).size)
    }

    @Test fun they_arrive_with_the_task_reading_the_plate_already_makes() {
        val task = """{"now": [{"kind": "mini_agents", "title": "The mini agents' job"}], "agents": $running}"""
        val reading = TaskProgress.parse(json(task).jsonObject)
        assertEquals(3, reading.agents.size)
        assertEquals(MiniAgents.KIND, reading.now[0].kind)
        // An older PC sends none.
        assertTrue(TaskProgress.parse(json("{}").jsonObject).agents.isEmpty())
        assertFalse(reading.taskRunning)
    }
}
