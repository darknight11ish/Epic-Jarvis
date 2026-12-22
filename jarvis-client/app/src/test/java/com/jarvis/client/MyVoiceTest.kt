package com.jarvis.client

import com.jarvis.client.net.CustomVoices
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/** "Voice for my messages": what the PC's `mine` block becomes on the phone. */
class MyVoiceTest {
    private fun parse(json: String) =
        CustomVoices.parse(JarvisJson.parseToJsonElement(json) as JsonObject)

    private val base = """"available":true,"active":"builtin","voices":[]"""

    @Test
    fun `the mine block is read with its choices`() {
        val s = parse(
            """{$base,"mine":{"choice":"same","title":"Voice for my messages","detail":"d",
            "note":"","choices":[{"id":"same","label":"Same as Atlas"},{"id":"bm_george","label":"George"}]}}""",
        )
        val m = assertNotNull(s?.mine).let { s!!.mine!! }
        assertEquals("same", m.choice)
        assertEquals(listOf("same", "bm_george"), m.choices.map { it.id })
    }

    @Test
    fun `an older PC without it shows nothing`() {
        assertNull(parse("{$base}")?.mine)
    }

    @Test
    fun `the change is one voice id`() {
        assertEquals("{\"voice\":\"bm_george\"}", CustomVoices.mineBody("bm_george"))
        assertEquals("/api/read-aloud/mine", CustomVoices.MINE_PATH)
    }
}
