package com.jarvis.client

import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.ReadingNew
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ReadingNewTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    private val view = """{"ok": true,
        "settings": [{"key": "how_often", "label": "How often", "value": "nightly",
            "choices": [{"id": "nightly", "label": "Once a night", "help": "At night."},
                        {"id": "ask", "label": "Only when I ask", "help": ""}]}],
        "sources": [{"id": "photos", "label": "Photos", "things": "photos", "on": true,
            "paused": false, "read": 12, "could_not_read": 1, "older": 3, "last_read": 100.5,
            "leave_out": ["Holidays/Private"]}]}"""

    @Test
    fun thePcsOwnSettingsAndSourcesAreRead() {
        val v = ReadingNew.parse(obj(view))!!
        assertEquals("nightly", v.settings[0].value)
        assertEquals(listOf("nightly", "ask"), v.settings[0].choices.map { it.id })
        assertEquals(listOf("Holidays/Private"), v.sources[0].leaveOut)
        assertEquals(
            "12 photos read, 1 could not be read, 3 read with an older reader, last read today.",
            ReadingNew.sourceLine(v.sources[0]) { "today" },
        )
        assertEquals(
            "Photos is off, so Atlas reads nothing from it.",
            ReadingNew.sourceLine(v.sources[0].copy(on = false)) { "today" },
        )
    }

    @Test
    fun halfARowIsDroppedAndTheProblemIsThePcsOwn() {
        assertNull(ReadingNew.parse(obj("""{"ok": true}""")))
        assertNull(ReadingNew.parse(obj("""{"settings": [{"key": "x", "choices": []}]}""")))
        assertEquals("No key.", ReadingNew.problem(obj("""{"ok": false, "error": "No key."}""")))
        assertNull(ReadingNew.problem(obj(view)))
    }

    @Test
    fun aChangeIsOneThing() {
        assertEquals("""{"setting":"how_often","value":"ask"}""", ReadingNew.settingBody("how_often", "ask"))
        assertEquals("""{"source":"photos","paused":true}""", ReadingNew.pauseBody("photos", true))
        assertEquals("""{"source":"photos","leave_out":"a/b","add":true}""", ReadingNew.leaveOutBody("photos", "a/b", true))
        assertEquals("""{"source":"photos","action":"forget"}""", ReadingNew.actionBody("photos", "forget"))
        assertEquals("Saved.", ReadingNew.said(DesktopWrite.Outcome.Done(null)))
    }

    @Test
    fun topicNotesAreReadAndChangedOneAtATime() {
        val notes = ReadingNew.parseNotes(
            obj(
                """{"ok": true, "topics": [{"topic": "Garden", "lines": [{"id": "a1", "text": "Beds.", "held": true},
                {"id": ""}]}, {"topic": "Empty", "lines": []}]}""",
            ),
        )
        assertEquals(1, notes.topics.size)
        assertEquals(true, notes.topics[0].lines[0].held)
        assertEquals("""{"line":"a1","do":"keep"}""", ReadingNew.noteBody("a1", "keep"))
        assertEquals("""{"line":"a1","do":"edit","text":"x"}""", ReadingNew.noteBody("a1", "edit", "x"))
        assertEquals("""{"source":"chats","on":true}""", ReadingNew.onBody("chats", true))
    }

    @Test
    fun emailNotesHaveTheirOwnPathAndLeaveOutSenders() {
        assertEquals("/api/email-notes", ReadingNew.notesPath("email"))
        assertEquals("/api/chat-notes", ReadingNew.notesPath("chats"))
        assertEquals(null, ReadingNew.notesPath("photos"))
    }

    @Test
    fun theMissingLineMatchesTheDesktop() {
        val js = listOf(File("../../jarvis-desktop/src/reading-new-settings.js"), File("../jarvis-desktop/src/reading-new-settings.js"))
            .firstOrNull { it.exists() } ?: return
        assertTrue(js.readText().contains(ReadingNew.MISSING))
    }
}
