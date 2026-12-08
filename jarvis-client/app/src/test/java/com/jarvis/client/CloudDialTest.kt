package com.jarvis.client

import com.jarvis.client.net.CloudDial
import com.jarvis.client.net.CloudOffer
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CloudDialTest {

    private fun json(text: String) = JarvisJson.parseToJsonElement(text) as JsonObject

    private fun view(mode: String) = CloudDial.parse(
        json(
            """{"mode":"$mode","name":"x","why":"","modes":[
               {"mode":"off","name":"Off","words":"a"},
               {"mode":"ask","name":"Ask every time","words":"b"},
               {"mode":"task","name":"Ask once per task","words":"c"},
               {"mode":"github","name":"Automatic for GitHub code","words":"d"}],
               "sends":[{"at":1.0,"service":"api.deepseek.com","model":"m",
               "what":"a chat question","how":"your yes","chars":20,"words":4}]}""",
        ),
    )!!

    @Test
    fun `the phone offers only tighter positions`() {
        assertEquals(emptyList<String>(), view("off").tighter.map { it.mode })
        assertEquals(listOf("off"), view("ask").tighter.map { it.mode })
        assertEquals(listOf("off", "ask", "task"), view("github").tighter.map { it.mode })
        // A position this app does not know is offered nothing.
        assertEquals(emptyList<String>(), view("always").tighter.map { it.mode })
    }

    @Test
    fun `a send is one line without any message text`() {
        assertEquals(
            "today - api.deepseek.com, m - a chat question - your yes - 4 words",
            CloudDial.sendLine(view("ask").sends.single(), "today"),
        )
    }

    @Test
    fun `only the four positions are ever sent`() {
        assertEquals("""{"mode":"off"}""", CloudDial.body("off"))
        assertNull(CloudDial.body("always"))
        assertNull(CloudDial.parse(json("""{"mode":"ask"}""")))
    }

    @Test
    fun `the offer note is read only beside a real offer`() {
        val offered = """{"gate":"offer","offer":"jarvis-escalate","offer_note":"One yes covers more."}"""
        assertEquals("One yes covers more.", CloudOffer.noteFromHeader(offered))
        assertEquals("", CloudOffer.noteFromHeader("""{"gate":"offer","offer":"x"}"""))
        assertEquals("", CloudOffer.noteFromHeader("""{"gate":"local","offer_note":"no"}"""))
        assertEquals("", CloudOffer.noteFromHeader(null))
    }
}
