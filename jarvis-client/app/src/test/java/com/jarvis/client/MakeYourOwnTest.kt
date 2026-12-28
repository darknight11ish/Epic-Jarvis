package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.MakeYourOwn
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "Make your own" - held to `contract/make-cases.json`, which
 * tools/gen_make_your_own.py makes from backend/jarvis_make_your_own.py. The
 * desktop's tests/make-your-own.mjs reads the same file.
 */
class MakeYourOwnTest {

    private val data = MakeYourOwn.read(File("src/main/assets/${MakeYourOwn.ASSET}").readText())

    private val cases = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/make-cases.json")) {
            "contract/make-cases.json is missing - run python3 tools/gen_make_your_own.py"
        }.readText()
        (JarvisJson.parseToJsonElement(text) as JsonObject).getValue("cases").jsonArray
    }

    @Test
    fun `every idea is planned exactly as the PC plans it`() {
        assertTrue(cases.size > 15)
        for (case in cases.map { it.jsonObject }) {
            fun s(key: String) = case.getValue(key).jsonPrimitive.content
            val plan = MakeYourOwn.plan(data, s("idea"))
            val idea = s("idea")
            assertEquals(idea, s("way"), plan.way)
            assertEquals(idea, s("title"), plan.title)
            assertEquals(idea, s("how"), plan.how)
            assertEquals(idea, s("needs"), plan.needs)
            assertEquals(idea, s("example"), plan.example)
            assertEquals(idea, s("box"), plan.box)
            assertEquals(idea, case.getValue("blocked").jsonArray.map { it.jsonPrimitive.content }, plan.blocked)
        }
    }

    @Test
    fun `there is one short label for each of the three examples`() {
        assertEquals(3, data.examples.size)
        assertEquals(data.examples.size, data.chips.size)
        for (key in listOf("line", "intro", "honest", "title", "ask", "show", "send", "send_note")) {
            assertTrue(key, data.label(key).isNotBlank())
        }
    }
}
