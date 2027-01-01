package com.jarvis.client

import com.jarvis.client.net.MenuCatalog
import com.jarvis.client.ui.parts.ChatTool
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

class ChatToolsTest {

    private fun offered(
        voice: Boolean = true,
        busy: Boolean = false,
        dictate: Boolean = true,
        tidy: Boolean = true,
        hidden: Set<ChatTool> = emptySet(),
    ) = ChatTool.offered(voice, busy, dictate, tidy) { it !in hidden }

    @Test
    fun `all three are offered when the PC can do them`() {
        assertEquals(ChatTool.entries.toList(), offered())
    }

    @Test
    fun `a hidden one is left out`() {
        assertEquals(listOf(ChatTool.DICTATE, ChatTool.TIDY), offered(hidden = setOf(ChatTool.VOICE_DRAFT)))
    }

    @Test
    fun `each keeps its own gate`() {
        assertEquals(listOf(ChatTool.TIDY), offered(dictate = false))
        assertEquals(listOf(ChatTool.DICTATE, ChatTool.VOICE_DRAFT), offered(tidy = false))
        assertEquals(emptyList<ChatTool>(), offered(voice = false))
        assertEquals(emptyList<ChatTool>(), offered(busy = true))
    }

    @Test
    fun `every tool is a menu this phone can hide`() {
        for (tool in ChatTool.entries) {
            val menu = MenuCatalog.MENUS.firstOrNull { it.id == tool.id && it.phone && it.hide }
            assertNotNull(tool.id, menu)
        }
    }
}
