package com.jarvis.client

import com.jarvis.client.net.ReplyQuote
import org.junit.Assert.assertEquals
import org.junit.Test

class ReplyQuoteTest {
    @Test
    fun `an answer splits at blank lines`() {
        assertEquals(listOf("One", "- a\n- b"), ReplyQuote.parts("One\n\n- a\n- b\n\n"))
    }

    @Test
    fun `the quote goes above what was already typed`() {
        assertEquals("> a\n> b\n\nwhy?", ReplyQuote.draft("a\nb", "why?"))
    }
}
