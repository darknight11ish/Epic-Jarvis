package com.jarvis.client

import com.jarvis.client.net.PhoneTexts
import com.jarvis.client.net.TextMany
import java.io.File
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** One text to many people (2026-12-31). Made-up names and numbers only. */
class TextManyTest {

    private val book = mapOf(
        "+447700900001" to "Alex", "07700 900001" to "Alex", "07700900002" to "Bo",
        "07700900003" to "Cam", "07700900004" to "Cam", "07700900005" to "Dee Jones",
    )

    private fun pick(addresses: List<String>, skip: List<String> = emptyList()) = TextMany.pick(
        addresses.mapIndexed { i, a -> TextMany.SentRow(a, 10_000L - i) },
        skip,
        nameFor = { book[it] },
        skipped = PhoneTexts::skipped,
    )

    @Test
    fun `one phone written two ways is one person`() {
        val got = pick(listOf("+447700900001", "07700 900001"))
        assertEquals(listOf("Alex"), got.people.map { it.name })
    }

    @Test
    fun `short codes, senders, groups and unsaved numbers are left out and shown`() {
        val got = pick(
            listOf("62442", "MYBANK", "07700900002;07700900003", "a@b.co", "07700900099", "07700900002"),
        )
        assertEquals(listOf("Bo"), got.people.map { it.name })
        assertEquals(
            listOf(
                TextMany.WHY_SHORT, TextMany.WHY_BUSINESS, TextMany.WHY_GROUP,
                TextMany.WHY_NOT_NUMBER, TextMany.WHY_UNSAVED,
            ),
            got.leftOut.map { it.why },
        )
    }

    @Test
    fun `a name with two numbers is left out, and the skip list is kept`() {
        val got = pick(listOf("07700900003", "07700900004", "07700900005", "07700900002"), listOf("dee"))
        assertEquals(listOf("Bo"), got.people.map { it.name })
        assertTrue(got.leftOut.any { it.label == "Cam" && it.why == TextMany.WHY_AMBIGUOUS })
        assertTrue(got.leftOut.any { it.label == "Dee Jones" && it.why == TextMany.WHY_SKIPPED })
    }

    @Test
    fun `at most thirty, and the rest are shown`() {
        val got = TextMany.pick(
            (1..40).map { TextMany.SentRow("0770091%04d".format(it), 100L + it) },
            emptyList(),
            nameFor = { "Person $it" },
            skipped = PhoneTexts::skipped,
        )
        assertEquals(TextMany.MAX_PEOPLE, got.people.size)
        assertEquals("Person 07700910040", got.people.first().name)
        assertEquals(10, got.leftOut.count { it.why == TextMany.WHY_OVER })
    }

    @Test
    fun `only a complete request is read`() {
        fun parse(s: String) = TextMany.parse(Json.parseToJsonElement(s))
        val ok = """{"id":"tm-1","text":"Happy New Year","days":7,"expires":100.0,"skip":["Bo"]}"""
        assertEquals("Happy New Year", parse(ok)?.text)
        assertNull(parse(ok.replace("tm-1", "x1")))
        assertNull(parse(ok.replace("\"days\":7", "\"days\":90")))
        assertNull(parse("""{"id":"tm-1","text":" ","days":7,"expires":1}"""))
        assertNull(parse(ok.replace("Happy New Year", "a".repeat(TextMany.MAX_TEXT + 1))))
        assertTrue(TextMany.expired(parse(ok)!!, 101.0))
        assertFalse(TextMany.expired(parse(ok)!!, 99.0))
    }

    @Test
    fun `the reply holds counts only`() {
        val body = TextMany.replyBody("tm-1", TextMany.RECEIPT_DONE, sent = 2, failed = 1)
        assertTrue(body.contains("\"sent\":2"))
        assertFalse(body.contains("name"))
        assertFalse(body.contains("number"))
    }

    // The card cannot be driven on the JVM, so these read its source.
    private fun src(path: String) =
        File("src/main/java/com/jarvis/client/$path").readText()

    @Test
    fun `the card asks for the check before sending and nothing else sends`() {
        val card = src("TextManyActivity.kt")
        assertTrue(card.indexOf("ask(") < card.indexOf("TextManyRun.start("))
        assertTrue(card.contains("BiometricGate.check("))
        assertTrue(card.contains("DeviceSecure.isSecure"))
        assertTrue(card.contains("FLAG_SECURE"))
        assertTrue(card.contains("ShieldApprovalCard()"))
        assertFalse(card.contains("SmsDispatch"))
        assertFalse(src("service/TextManyNotifier.kt").contains("TextManyRun.start"))
        val run = src("service/TextManyRun.kt")
        assertTrue("used is marked before the first send", run.indexOf("used.mark(") < run.indexOf("SmsDispatch.send("))
        assertTrue("a stale link stops the rest", run.contains("JarvisRuntime.stale.value"))
    }
}
