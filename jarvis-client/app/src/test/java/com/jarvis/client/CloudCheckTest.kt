package com.jarvis.client

import com.jarvis.client.net.CloudCheck
import com.jarvis.client.net.CloudOffer
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone's local answer check (2026-12-11): a port of
 * `backend/jarvis_cloud_check.py`, held to the SAME cases as the PC and the
 * desktop (`backend/cloud_check_cases.json`, written from the Python).
 */
class CloudCheckTest {

    private fun repoFile(path: String): File? =
        listOf(File("../../$path"), File("../$path"), File(path)).firstOrNull { it.isFile }

    @Test
    fun `every shared case gives the PC's own verdict`() {
        val file = repoFile("backend/cloud_check_cases.json")
        assertNotNull("backend/cloud_check_cases.json was not found from ${File(".").absolutePath}", file)
        val cases = Json.parseToJsonElement(file!!.readText()).jsonObject["cases"]!!.jsonArray
        assertTrue("the shared case list is empty", cases.size >= 10)
        for (c in cases) {
            val o = c.jsonObject
            val name = o["name"]!!.jsonPrimitive.content
            val v = CloudCheck.verdict(o["answer"]!!.jsonPrimitive.content, o["finish_reason"]!!.jsonPrimitive.content)
            assertEquals("ok: $name", o["ok"]!!.jsonPrimitive.content.toBoolean(), v.ok)
            assertEquals("reason: $name", o["reason"]!!.jsonPrimitive.content, v.reason)
            assertEquals("words: $name", o["words"]!!.jsonPrimitive.content, v.words)
        }
    }

    @Test
    fun `null and blank are a failed answer, never a crash`() {
        assertFalse(CloudCheck.verdict(null).ok)
        assertEquals("empty", CloudCheck.verdict("   ").reason)
    }

    @Test
    fun `the never-sent list and card words are the PC's`() {
        val py = repoFile("backend/jarvis_cloud_check.py")?.readText()
        assertNotNull(py)
        for (item in CloudCheck.NOT_SENT) assertTrue("PC lacks: $item", py!!.contains("\"$item\""))
        assertEquals(6, CloudCheck.NOT_SENT.size)
        assertEquals("This exact text would be sent to the cloud:", CloudCheck.CARD_LABEL)
        assertTrue(CloudCheck.notSentLine().startsWith("Not sent: your saved memory, your earlier messages in this chat, "))
        // The desktop bar and the HUD page say the same card sentence.
        val bar = repoFile("jarvis-desktop/src/index.html")?.readText()
        if (bar != null) assertTrue(bar.contains(CloudCheck.CARD_LABEL))
    }

    @Test
    fun `a held send is read only from a gate-offer header that says show_words true`() {
        assertTrue(CloudOffer.heldFromHeader("""{"gate":"offer","offer":"jarvis-escalate","show_words":true}"""))
        assertFalse(CloudOffer.heldFromHeader("""{"gate":"offer","offer":"jarvis-escalate"}"""))
        assertFalse(CloudOffer.heldFromHeader("""{"gate":"offer","show_words":false}"""))
        assertFalse(CloudOffer.heldFromHeader("""{"gate":"escalate","show_words":true}"""))
        assertFalse(CloudOffer.heldFromHeader(null))
        assertFalse(CloudOffer.heldFromHeader("not json"))
    }

    /**
     * "Think harder and try again" (2026-12-13): the local second try. Same
     * words as the desktop's button, asked with the one-question think field,
     * and offered only under an answer that failed its check.
     */
    @Test
    fun `think harder is the desktop's words and only follows a failed answer`() {
        assertEquals("Think harder and try again", CloudCheck.THINK_AGAIN)
        assertEquals("think", com.jarvis.client.net.Thinking.ONE_SHOT)
        assertFalse(CloudCheck.verdict("").ok)
        assertTrue(CloudCheck.verdict("Paris is the capital of France.").ok)
    }
}
