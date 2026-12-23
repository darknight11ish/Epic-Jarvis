package com.jarvis.client

import com.jarvis.client.net.offloadNote
import org.junit.Assert.assertEquals
import org.junit.Test

class OffloadNoteTest {
    private val head = "Only 90% of the model is on the graphics card."

    @Test
    fun `the budget sentence goes when the model fits inside the budget`() {
        assertEquals(head, offloadNote("$head The model needs about 15873 MB and the configured budget is 28672 MB."))
    }

    @Test
    fun `a few percent off the card is not warned about`() {
        assertEquals("", offloadNote("Only 96% of the model is on the graphics card."))
    }

    @Test
    fun `it stays when the model is over budget`() {
        val over = "$head The model needs about 9000 MB and the configured budget is 8192 MB."
        assertEquals(over, offloadNote(over))
        assertEquals(head, offloadNote(head))
    }
}
