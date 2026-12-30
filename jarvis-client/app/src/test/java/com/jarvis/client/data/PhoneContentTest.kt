package com.jarvis.client.data

import com.jarvis.client.offline.MyDay
import com.jarvis.client.offline.PhoneNotes
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's backup carries what the owner made here; a restore only adds. */
class PhoneContentTest {

    private val note = PhoneNotes.Note("buy milk", 1000)
    private val reminder = MyDay.Reminder("phone-a", "call Sam", "2027-01-01", "15:00")
    private val event = MyDay.Event("phone-b", "dentist", "2027-01-05", "14:00")
    private val item = MyDay.Item("phone-c", "shopping", "eggs")
    private val place = PlaceReminder("p1", "buy milk", "shop", 1.0, 2.0, 250, true)
    private val full = PhoneContent(
        listOf(note),
        MyDay.Data(listOf(reminder), listOf(event), listOf(item), MyDay.Briefing(true, "08:00")),
        listOf(place),
    )

    private fun snapshot(content: PhoneContent) = SettingsBackup.snapshot(emptyMap(), "1", 0, content)

    @Test
    fun everythingSurvivesTheRoundTrip() {
        assertEquals(full, SettingsBackup.read(snapshot(full)).content)
        assertEquals("1 note, 2 reminders, 1 calendar entry and 1 list item", full.words())
    }

    @Test
    fun anOlderBackupWithSettingsOnlyStillReads() {
        val old = """{"format":1,"appVersion":"1","createdAtMillis":0,"files":{}}"""
        assertEquals(PhoneContent(), SettingsBackup.read(old.toByteArray()).content)
    }

    @Test
    fun aDamagedOrUnknownSectionRefusesTheWholeBackup() {
        for (content in listOf(""" {"notes":"not json"} """, """ {"secrets":"[]"} """, """ {"notes":5} """, "7")) {
            val json = """{"format":2,"appVersion":"1","createdAtMillis":0,"files":{},"content":$content}"""
            assertTrue(content, runCatching { SettingsBackup.read(json.toByteArray()) }.exceptionOrNull() is InvalidBackupException)
        }
        assertNull(PhoneContent.read(mapOf("notes" to "{}")))
    }

    @Test
    fun aRestoreOnlyAddsAndNeverTwice() {
        val mine = PhoneContent(
            notes = listOf(PhoneNotes.Note("mine", 5)),
            myDay = MyDay.Data(reminders = listOf(reminder.copy(text = "edited since"))),
        )
        val merged = full.mergeInto(mine)
        assertEquals(listOf("mine", "buy milk"), merged.content.notes.map { it.text })
        assertEquals("the phone's own copy wins", "edited since", merged.content.myDay.reminders.single().text)
        assertEquals(full.myDay.briefing, merged.content.myDay.briefing)
        assertEquals("1 note, 1 reminder, 1 calendar entry and 1 list item", merged.added)
        assertEquals(0, merged.didNotFit)
        assertEquals("", full.mergeInto(merged.content).added)
    }

    @Test
    fun whatDoesNotFitIsCountedAndNothingIsDropped() {
        val mine = PhoneContent(notes = (1..PhoneNotes.MAX_NOTES).map { PhoneNotes.Note("n$it", it.toLong()) })
        val merged = full.mergeInto(mine)
        assertEquals(mine.notes, merged.content.notes)
        assertEquals(1, merged.didNotFit)
    }
}
