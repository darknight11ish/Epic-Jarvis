package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatToolsTest {

    private fun read(json: String) = ChatTools.from(Json.parseToJsonElement(json) as JsonObject)

    @Test
    fun `the PC says which tools show and what each follow-up sends`() {
        val tools = read(
            """{"ok":true,"again":"on","follow":"off","reply":"on","side":"on",
                "follow_ups":[{"id":"shorter","label":"Shorter","send":"shorter words"},{"label":""}]}""",
        )
        assertTrue(tools.again)
        assertFalse(tools.follow)
        assertTrue(tools.side)
        assertEquals(listOf(ChatTools.FollowUp("Shorter", "shorter words")), tools.followUps)
    }

    @Test
    fun `an older PC adds nothing and keeps Edit and Reply to part`() {
        val tools = read("""{"ok":true,"show":"on"}""")
        assertEquals(ChatTools.NONE, tools)
        assertTrue(tools.reply)
        assertFalse(tools.again || tools.follow || tools.side)
    }

    @Test
    fun `a switch that is off stays off`() {
        val tools = read("""{"again":"off","follow":"off","reply":"off","side":"off","follow_ups":[]}""")
        assertFalse(tools.again || tools.follow || tools.reply || tools.side)
    }

    @Test
    fun `reply quotes a long answer only in part`() {
        assertEquals("hi", ChatTools.replyPart("  hi "))
        assertEquals(ChatTools.REPLY_MAX_CHARS + 1, ChatTools.replyPart("a".repeat(900)).length)
    }

    @Test
    fun `a side chat branches at the newest kept answer with those words`() {
        fun turn(role: String, text: String, idx: Int) =
            ChatLog.Turn(role = role, text = text, at = null, provenance = null, readOutside = false, idx = idx)
        val turns = listOf(turn("user", "same words", 0), turn("assistant", "same  words", 1),
            turn("assistant", "same words", 3), turn("assistant", "other", 5))
        assertEquals(3, ChatTools.turnOf(turns, "same words"))
        assertNull(ChatTools.turnOf(turns, "not there"))
        assertNull(ChatTools.turnOf(turns, "  "))
    }
}
