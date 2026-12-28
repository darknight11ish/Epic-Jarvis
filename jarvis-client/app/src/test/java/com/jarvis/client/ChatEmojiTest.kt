package com.jarvis.client

import com.jarvis.client.net.ChatChunkParser
import com.jarvis.client.net.ChatEmoji
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ChatEmojiTest {
    private val party = "\uD83C\uDF89"
    private val heart = "\u2764\uFE0F"
    private val thumbs = "\uD83D\uDC4D"

    @Test
    fun onlyTheKnownEmojiAreDrawn() {
        val line = ": jarvis-emoji {\"mark\":\"$party\",\"react\":[\"$heart\",\"$thumbs\"]}"
        assertEquals(ChatEmoji.Emoji(party, listOf(heart)), ChatEmoji.fromLine(line))
        assertEquals(
            ChatChunkParser.Result.Emoji(ChatEmoji.Emoji(party, listOf(heart))),
            ChatChunkParser.consume(line),
        )
        assertNull(ChatEmoji.fromLine(": jarvis-buttons {}"))
        assertNull(ChatEmoji.fromLine(": jarvis-emoji nope"))
    }

    @Test
    fun aReactionSendsOneEmojiAndTheChatOnly() {
        assertEquals("{\"conversation_id\":\"abcdefgh\",\"emoji\":\"\"}", ChatEmoji.body("abcdefgh", ""))
    }

    @Test
    fun emojiAreNeverSaid() {
        assertEquals("Well done! That is great.", ChatEmoji.withoutEmoji("Well done $party! That is great $heart."))
        assertEquals("It is 20\u00B0C.", ChatEmoji.withoutEmoji("It is 20\u00B0C."))
    }
}
