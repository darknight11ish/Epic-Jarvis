package com.jarvis.client

import com.jarvis.client.net.PhoneTexts
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's half of "read my texts" (the owner's decision of 2026-12-26). */
class PhoneTextsTest {

    private fun obj(json: String): JsonObject = Json.parseToJsonElement(json) as JsonObject

    private val request = PhoneTexts.parse(
        obj(
            """{"id":"abc","since":100.0,"limit":2,"contact":"","skip":["Dr. Smith","555 010 3000"],"expires":1000.0}""",
        ),
    )!!

    private fun row(from: String, number: String, at: Double, body: String = "hi") =
        PhoneTexts.Row(from, number, body, at, out = false)

    @Test
    fun `a request without an id is nothing`() {
        assertNull(PhoneTexts.parse(obj("""{"since":1}""")))
    }

    @Test
    fun `skipped people and old texts are left out, newest kept, oldest first`() {
        val rows = listOf(
            row("Mom", "+15550102000", 101.0),
            row("Dr Smith", "+15550109999", 500.0),
            row("Unknown", "+1 (555) 010-3000", 501.0),
            row("Sam", "+15550104000", 300.0),
            row("Alex", "+15550105000", 400.0),
            row("Old", "+15550106000", 90.0),
        )
        assertEquals(listOf("Sam", "Alex"), PhoneTexts.pick(rows, request).map { it.from })
    }

    @Test
    fun `asking about one person keeps only them`() {
        val one = request.copy(contact = "Mom")
        val rows = listOf(row("Mom", "1", 101.0), row("Sam", "2", 102.0))
        assertEquals(listOf("Mom"), PhoneTexts.pick(rows, one).map { it.from })
    }

    @Test
    fun `a first name skips the full name and not a longer word`() {
        assertTrue(PhoneTexts.skipped("Sam Jones", "", listOf("sam")))
        assertFalse(PhoneTexts.skipped("Samantha", "", listOf("sam")))
    }

    @Test
    fun `one-time codes are hidden before sending`() {
        val got = PhoneTexts.pick(
            listOf(row("Bank", "1", 200.0, "Your verification code is 482913")),
            request,
        )
        assertFalse(got[0].body.contains("482913"))
    }

    @Test
    fun `an old request is left alone`() {
        assertFalse(PhoneTexts.stale(request, 1000.0))
        assertTrue(PhoneTexts.stale(request, 1000.0 + PhoneTexts.STALE_SEC + 1))
    }

    @Test
    fun `the answer carries what the PC reads`() {
        val body = obj(PhoneTexts.answerBody("abc", true, "", listOf(row("Mom", "1", 2.0, "a \"b\""))))
        assertEquals("\"abc\"", body["id"].toString())
        assertEquals("true", body["ok"].toString())
        assertTrue(body["messages"].toString().contains("a \\\"b\\\""))
    }

    @Test
    fun `the PC's state reads back`() {
        val state = PhoneTexts.stateOf(obj("""{"ok":true,"skip":["Mom"],"paused":false,"schedule":"every 3 hours"}"""))
        assertEquals(listOf("Checked every 3 hours.", "Left out: Mom."), PhoneTexts.pcLines(state))
    }

    @Test fun aTopicSearchKeepsOnlyTextsThatHoldEveryTopicWord() {
        assertTrue(PhoneTexts.mentions("Your appointments moved", "the appointment"))
        assertFalse(PhoneTexts.mentions("caterpillar", "cat"))
        assertFalse(PhoneTexts.mentions("anything", "the"))
        val request = PhoneTexts.Request("r", 0.0, 30, "", emptyList(), 0.0, "dentist")
        val rows = listOf(
            PhoneTexts.Row("Mom", "5550100", "Dentist is Tuesday", 10.0, false),
            PhoneTexts.Row("Sam", "5550101", "running late", 20.0, false),
        )
        assertEquals(listOf("Mom"), PhoneTexts.pick(rows, request).map { it.from })
        assertTrue(PhoneTexts.answerBody("r", true, "", rows, searched = true).contains("searched"))
        assertFalse(PhoneTexts.answerBody("r", true, "", rows).contains("searched"))
    }

    @Test fun theSearchCopyTakesTheOldestNewTextsFirst() {
        val rows = (1..40).map { PhoneTexts.Row("Sam", "5550101", "note $it", it.toDouble(), false) }
        val request = PhoneTexts.Request("r", 0.0, 30, "", emptyList(), 0.0, oldest = true)
        assertEquals(30, PhoneTexts.pick(rows, request).size)
        assertEquals(1.0, PhoneTexts.pick(rows, request).first().at, 0.0)
        assertEquals(40.0, PhoneTexts.pick(rows, request.copy(oldest = false)).last().at, 0.0)
        assertTrue(PhoneTexts.answerBody("r", true, "", rows, oldest = true).contains("oldest"))
    }
}
