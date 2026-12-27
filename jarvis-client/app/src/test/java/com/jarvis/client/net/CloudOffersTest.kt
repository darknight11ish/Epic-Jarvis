package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** When cloud help is offered and why (2026-12-27). */
class CloudOffersTest {

    @Test
    fun theReasonIsReadOnlyOnAnOffer() {
        val header = """{"gate":"offer","offer":"jarvis-escalate","offer_why":"wrong","kind":"second_try"}"""
        assertEquals("wrong", CloudOffer.whyFromHeader(header))
        assertEquals("second_try", CloudOffer.kindFromHeader(header))
        assertNull(CloudOffer.whyFromHeader("""{"gate":"complexity","offer_why":"wrong"}"""))
        assertEquals("second_try", CloudOffer.kindFromHeader("""{"gate":"complexity"}"""))
    }

    @Test
    fun theLineUnderTheAnswerSaysWhy() {
        assertEquals(
            "You said that wasn't right. A cloud model could try your question.",
            CloudOffer.label("wrong", false, null),
        )
        assertEquals(
            "The local answer came back blank. A cloud model could try it.",
            CloudOffer.label(null, false, "The local answer came back blank."),
        )
        assertEquals(CloudOffer.LABEL, CloudOffer.label(null, true, "The local answer came back blank."))
    }

    @Test
    fun theOffersBlockIsReadAndAnOlderPcHasNone() {
        val root = JarvisJson.parseToJsonElement(
            """{"a_day":3,"choices":[0,1,3,5],"paused":[{"kind":"writing","words":"long writing"}],
               "limits":["x"],"news":[],"month":""}""",
        ) as JsonObject
        val offers = CloudHelp.offersOf(root)!!
        assertEquals(3, offers.aDay)
        assertEquals(listOf("writing" to "long writing"), offers.paused)
        assertNull(CloudHelp.offersOf(null))
    }
}

/** The phone's own cloud log lines (2026-12-27): no words in them. */
class PhoneCloudLogTest {
    @Test
    fun aLineSaysWhoAndWhenAndNothingElse() {
        val entry = com.jarvis.client.cloud.PhoneCloudLog.Entry(5L, "Google", true)
        assertEquals("then - sent to Google, free", com.jarvis.client.cloud.PhoneCloudLog.line(entry) { "then" })
        val full = (1..40).fold(emptyList<com.jarvis.client.cloud.PhoneCloudLog.Entry>()) { list, i ->
            com.jarvis.client.cloud.PhoneCloudLog.add(list, entry.copy(at = i.toLong()))
        }
        assertEquals(30, full.size)
        assertEquals(40L, full.last().at)
    }
}
