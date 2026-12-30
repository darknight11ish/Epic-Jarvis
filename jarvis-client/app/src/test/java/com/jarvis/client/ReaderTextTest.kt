package com.jarvis.client

import com.jarvis.client.net.ReaderText
import org.junit.Assert.assertFalse
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Reader's sentence cutting, remembered places and what a note or question carries. */
class ReaderTextTest {

    private fun said(text: String) = ReaderText.split(text).map { it.text }

    @Test
    fun `numbers and short forms do not end a sentence`() {
        for (one in listOf(
            "It cost 3.50 dollars.",
            "We moved to the U.S. in June.",
            "She paid \$1.25 at 6 a.m. on Mondays.",
            "Capt. Lee and Prof. Ito met Mt. Fuji.",
            "Bring one, e.g. the red one.",
        )) {
            assertEquals(listOf(one), said(one))
        }
    }

    @Test
    fun `real sentences part, and lines and paragraphs are kept apart`() {
        assertEquals(listOf("I left.", "She stayed!", "Did he?"), said("I left. She stayed! Did he?"))
        val pieces = ReaderText.split("One\n\nTwo.\nThree.")
        assertEquals(listOf("One", "Two.", "Three."), pieces.map { it.text })
        assertEquals(listOf(true, true, false), pieces.map { it.newParagraph })
    }

    @Test
    fun `every piece knows its place and is short enough`() {
        val text = "word ".repeat(400) + ". Then this."
        val pieces = ReaderText.split(text)
        assertTrue(pieces.size > 1)
        for (p in pieces) {
            assertTrue(p.text.length <= ReaderText.PIECE_CHARS)
            assertEquals(p.text, text.substring(p.start, p.end))
        }
    }

    @Test
    fun `lines with only punctuation say nothing`() {
        assertEquals(listOf("Yes."), said("---\nYes.\n***"))
        assertTrue(ReaderText.split("").isEmpty())
    }

    @Test
    fun `the last twenty places are kept, and the start is no place`() {
        var stored = ""
        for (i in 1..25) stored = ReaderText.remember(stored, "k$i", i)
        val kept = ReaderText.places(stored)
        assertEquals(ReaderText.PLACES, kept.size)
        assertEquals(25, kept["k25"])
        assertEquals(null, kept["k5"])
        assertEquals(null, ReaderText.places(ReaderText.remember(stored, "k25", 0))["k25"])
        assertEquals(ReaderText.key("same words"), ReaderText.key("same words"))
    }

    @Test
    fun `a note quotes the sentence and a question carries what is around it`() {
        assertEquals("\u201cA.\u201d", ReaderText.noteText(" A. ", "  "))
        assertEquals("\u201cA.\u201d\n\nmine", ReaderText.noteText("A.", "mine"))
        val pieces = ReaderText.split((1..10).joinToString(" ") { "S$it." })
        assertEquals("S2. S3. S4. S5. S6. S7. S8.", ReaderText.passage(pieces, 4))
        assertEquals("", ReaderText.passage(pieces, 99))
    }

    @Test
    fun `money and PIN pages are told apart from ordinary ones`() {
        assertTrue(ReaderText.looksMoneyOrPin("Enter your PIN"))
        assertTrue(ReaderText.looksMoneyOrPin("My Bank: available balance"))
        assertFalse(ReaderText.looksMoneyOrPin("A pin on the map by the riverbank"))
    }
}
