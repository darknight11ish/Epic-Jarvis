package com.jarvis.client

import com.jarvis.client.net.ChatFile
import com.jarvis.client.net.ChatLog
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatFileTest {
    @Test
    fun `the file has the title and who said what`() {
        val chat = ChatLog.Transcript(
            id = "abc", title = "Tea", tainted = false,
            turns = listOf(
                ChatLog.Turn("user", "hello", null, null, false),
                ChatLog.Turn("assistant", "hi", null, null, false),
            ),
        )
        assertEquals(
            "# Tea\n\n_Exported from Atlas History on this phone. 2 messages._\n\n---\n\n" +
                "**You:**\n\nhello\n\n**Atlas:**\n\nhi\n",
            ChatFile.markdown(chat),
        )
    }

    @Test
    fun `a file name never holds a path`() {
        assertEquals("a-b-c (conv1234).md", ChatFile.fileName("a/b:c", "conv-1234"))
        assertEquals("Chat.md", ChatFile.fileName(" .. ", ""))
    }

    @Test
    fun `the warning says the file is not encrypted`() {
        assertTrue("not encrypted" in ChatFile.WARNING)
    }
}
