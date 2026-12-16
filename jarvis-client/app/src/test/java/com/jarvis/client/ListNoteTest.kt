package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Schedule
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * A list item's reason, changed on the phone (2026-12-15, Mark's pick "add it
 * to the phone"): the SAME one `edit` with `note` the desktop's Coming up
 * editor sends (brain/schedule.rs `note_body`), tidied the same way, and only
 * offered on a to-do or list item the owner can see.
 */
class ListNoteTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    private val view = Schedule.parse(
        obj(
            """{"available":true,"jobs":[
              {"id":"s0000000001","kind":"timer","text":"pasta","state":"active","left":600,"duration":600}],
              "todo":[
               {"id":"s0000000005","kind":"todo","text":"Veritasium","state":"active",
                "list":"channels","note":"great explainers"},
               {"id":"s0000000006","kind":"todo","text":"buy milk","state":"done"}]}""",
        ),
    )!!

    @Test
    fun theBodyIsOneEditWithTheNoteTidiedToOneLine() {
        assertEquals(
            """{"id":"s0123456789","do":"edit","note":"because Sam liked it"}""",
            Schedule.noteBody("s0123456789", "  because\n Sam  liked it "),
        )
    }

    @Test
    fun anEmptyBoxClearsTheNoteRatherThanBeingRefused() {
        assertEquals(
            """{"id":"s0123456789","do":"edit","note":""}""",
            Schedule.noteBody("s0123456789", "   "),
        )
    }

    @Test
    fun quotesAreEncodedAndALongNoteOrABadIdIsRefused() {
        assertEquals(
            """{"id":"s0123456789","do":"edit","note":"the \"best\" one"}""",
            Schedule.noteBody("s0123456789", "the \"best\" one"),
        )
        assertNull(Schedule.noteBody("s0123456789", "x".repeat(Schedule.MAX_NOTE + 1)))
        assertNull(Schedule.noteBody("all", "because"))
    }

    @Test
    fun theNoteIsReadAndOnlyAnOpenListItemOffersTheButton() {
        val item = view.todo.first { it.id == "s0000000005" }
        assertEquals("great explainers", item.note)
        assertTrue(Schedule.canNote(item))
        assertFalse(Schedule.canNote(view.todo.first { it.id == "s0000000006" }))
        assertFalse(Schedule.canNote(view.jobs.single()))
    }

    @Test
    fun aHiddenListOffersNoNoteBoxAndShowsNoNote() {
        val hidden = Schedule.hide(view)
        hidden.todo.forEach {
            assertFalse(Schedule.canNote(it))
            assertEquals("", it.note)
        }
    }

    @Test
    fun theLimitIsThePcsOwn() {
        assertEquals(300, Schedule.MAX_NOTE)
    }
}
