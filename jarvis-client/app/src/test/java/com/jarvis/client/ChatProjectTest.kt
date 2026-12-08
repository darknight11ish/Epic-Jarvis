package com.jarvis.client

import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.ChatProject
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** A phone chat that belongs to one project (net/ChatProject.kt). */
class ChatProjectTest {
    private val a = ChatProject.Pick("a".repeat(32), "Kestrel Trip")

    private fun body(project: String?): JsonObject =
        Json.parseToJsonElement(
            ChatHistory.requestBody(
                window = emptyList(),
                asking = ChatHistory.asking("hello"),
                project = project,
            ),
        ) as JsonObject

    @Test
    fun `an ordinary question carries no project field at all`() {
        assertFalse(body(null).containsKey("project"))
        assertFalse(body("").containsKey("project"))
        assertFalse(body("  ").containsKey("project"))
    }

    @Test
    fun `a project chat sends the project id and nothing else is added`() {
        val with = body(a.id)
        assertEquals(a.id, (with["project"] as kotlinx.serialization.json.JsonPrimitive).content)
        assertEquals(body(null).keys + "project", with.keys)
    }

    @Test
    fun `the note is said only when the PC's header names the same project`() {
        val same = """{"turn_id":"x","project":{"id":"${a.id}","name":"Kestrel Trip"}}"""
        assertEquals("Answered inside the project \"Kestrel Trip\".", ChatProject.noteFor(a, same))
        val other = """{"project":{"id":"${"b".repeat(32)}","name":"Falcon Trip"}}"""
        assertNull(ChatProject.noteFor(a, other))
        assertNull(ChatProject.noteFor(a, """{"turn_id":"x"}"""))
        assertNull(ChatProject.noteFor(a, null))
        assertNull(ChatProject.noteFor(a, "not json"))
    }

    @Test
    fun `no note when no project was sent, even if the header names one`() {
        val header = """{"project":{"id":"${a.id}","name":"Kestrel Trip"}}"""
        assertNull(ChatProject.noteFor(null, header))
    }

    @Test
    fun `the words say what is used and how to leave`() {
        assertTrue(ChatProject.started("X").contains("New conversation"))
        assertTrue(ChatProject.MARKER_LINE.contains("New conversation"))
        assertTrue(ChatProject.INCOGNITO.contains("Incognito"))
    }
}
