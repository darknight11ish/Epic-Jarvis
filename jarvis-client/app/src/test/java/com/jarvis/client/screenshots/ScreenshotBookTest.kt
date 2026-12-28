package com.jarvis.client.screenshots

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalTime

class ScreenshotBookTest {

    private val day = 86_400_000L
    private val now = 100 * day

    private fun shot(id: Long, words: String, age: Long = 0, collections: List<String> = emptyList()) =
        Shot(id, "Screenshot_$id.png", now - age * day, 10, words, collections = collections)

    private val receipt = shot(1, "Corner Cafe\nTotal $12.50\nPaid by card", age = 40)
    private val parking = shot(2, "Elm Street Garage\nParking code 4417\nLevel 3", age = 2, collections = listOf("Car"))
    private val party = shot(3, "Birthday party\nSaturday, March 14 at 6 pm\n12 Oak Street", age = 1)

    @Test
    fun `search finds the screenshot and its line`() {
        val got = ScreenshotBook.search(listOf(receipt, parking, party), "parking code", now = now)
        assertEquals(listOf(2L), got.map { it.id })
        assertEquals("Parking code 4417", ScreenshotBook.bestLine(parking.words, "parking code"))
    }

    @Test
    fun `filters by date, kind and collection`() {
        val all = listOf(receipt, parking, party)
        assertEquals(listOf(3L, 2L), ScreenshotBook.search(all, since = Since.WEEK, now = now).map { it.id })
        assertEquals(listOf(1L), ScreenshotBook.search(all, kind = Kind.RECEIPT, now = now).map { it.id })
        assertEquals(listOf(2L), ScreenshotBook.search(all, collection = "Car", now = now).map { it.id })
        assertEquals(listOf("Car" to 1), ScreenshotBook.collections(all))
    }

    @Test
    fun `kinds are told by plain words`() {
        assertTrue(Kind.CODE in ScreenshotBook.kinds(parking))
        assertTrue(Kind.EVENT in ScreenshotBook.kinds(party))
        assertTrue(Kind.PLACE in ScreenshotBook.kinds(party))
        assertFalse(Kind.RECEIPT in ScreenshotBook.kinds(party))
    }

    @Test
    fun `a removed picture drops its words unless it was deleted in Atlas`() {
        val kept = listOf(receipt, parking.copy(pictureGone = true))
        val (stay, todo) = ScreenshotBook.plan(kept, listOf(Found(9, "new.png", now, 10)))
        assertEquals(listOf(2L), stay.map { it.id })
        assertEquals(listOf(9L), todo.map { it.id })
    }

    @Test
    fun `an edited screenshot is read again and keeps its note and collections`() {
        val before = parking.copy(note = "ask at the desk")
        val (stay, todo) = ScreenshotBook.plan(listOf(before), listOf(Found(2, before.name, before.takenAt, 99)))
        assertEquals(listOf(2L), todo.map { it.id })
        val after = ScreenshotBook.merge(stay, listOf(before.copy(size = 99, words = "new words", note = "", collections = emptyList())))
        assertEquals("new words", after.single().words)
        assertEquals("ask at the desk", after.single().note)
        assertEquals(listOf("Car"), after.single().collections)
    }

    @Test
    fun `a date is offered with its time, and past dates are not`() {
        val today = LocalDate.of(2026, 12, 27)
        assertEquals(LocalDate.of(2027, 3, 14) to LocalTime.of(18, 0), ScreenshotDates.find(party.words, today))
        assertEquals(LocalDate.of(2027, 1, 5) to null, ScreenshotDates.find("Due 1/5/2027", today))
        assertNull(ScreenshotDates.find("Ordered 2020-01-05", today))
    }
}
