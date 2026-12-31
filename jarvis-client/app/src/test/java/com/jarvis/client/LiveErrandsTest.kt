package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.voice.LiveErrands
import com.jarvis.client.voice.LiveRules
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Live errands on the phone (2026-12-19), held to the table both apps share
 * (`src/test/resources/contract/live-errand-cases.json`, written by
 * tools/gen_live_errand_cases.py from backend/jarvis_live_errands.py; the
 * desktop's tests/live-errands.mjs runs the same file through live-errands.js).
 */
class LiveErrandsTest {

    private val table: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/live-errand-cases.json")) {
            "contract/live-errand-cases.json is missing - run python3 tools/gen_live_errand_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }

    private val statuses: JsonObject = table["statuses"]!!.jsonObject

    private fun JsonObject.s(key: String): String = this[key]!!.jsonPrimitive.content

    private fun JsonObject.b(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull ?: false

    private fun strings(o: JsonObject): Map<String, String> = o.mapValues { it.value.jsonPrimitive.content }

    @Test
    fun `the fixed words are the PC's own`() {
        assertEquals(strings(table["say"]!!.jsonObject), LiveErrands.SAY)
        assertEquals(strings(table["seen"]!!.jsonObject), LiveErrands.SEEN)
        assertEquals(strings(table["notice"]!!.jsonObject), LiveErrands.NOTICE)
        assertEquals(table.s("stop_button"), LiveErrands.STOP)
        assertEquals(table.s("event"), LiveErrands.EVENT)
    }

    @Test
    fun `the status line, every case`() {
        for (c in table["work"]!!.jsonArray.map { it.jsonObject }) {
            val w = c["want"]!!.jsonObject
            val want = LiveErrands.Work(w.s("state"), w.s("words"), w.b("stop"))
            val got = LiveErrands.work(
                statuses[c.s("status")] as? JsonObject,
                c.s("me"),
                thinking = c.b("thinking"),
                cardShown = c.b("card_shown"),
            )
            assertEquals(c.s("name"), want, got)
        }
    }

    @Test
    fun `an errand reply is an errand, not an answer, every case`() {
        for (c in table["reply"]!!.jsonArray.map { it.jsonObject }) {
            val got = LiveRules.reply(LiveRules.ReplyIn.of(c["heard"]!!.jsonObject)).action
            assertEquals(c.s("name"), LiveRules.Action.valueOf(c.s("want").uppercase()), got)
        }
    }

    @Test
    fun `the bodies carry only fixed words, a real id and the owner's words`() {
        val start = JarvisJson.parseToJsonElement(
            LiveErrands.startBody("  Research \"budget\" monitors ", "conv-live-0001")!!,
        ).jsonObject
        assertEquals("errand", start.s("do"))
        assertEquals("phone", start.s("device"))
        assertEquals("Research \"budget\" monitors", start.s("text"))
        assertEquals("conv-live-0001", start.s("conversation_id"))
        assertNull(LiveErrands.startBody("   "))
        assertTrue(JarvisJson.parseToJsonElement(LiveErrands.startBody("a b c", "bad id!")!!)
            .jsonObject["conversation_id"] == null)
        assertEquals(LiveErrands.TEXT_MAX,
            JarvisJson.parseToJsonElement(LiveErrands.startBody("a".repeat(5000))!!).jsonObject.s("text").length)
        assertEquals("{\"do\":\"errand_answer\",\"id\":\"0a1b2c3d4e5f\"}",
            LiveErrands.idBody("errand_answer", "0a1b2c3d4e5f"))
        assertEquals("{\"do\":\"errand_heard\",\"id\":\"0a1b2c3d4e5f\"}",
            LiveErrands.idBody("errand_heard", "0a1b2c3d4e5f"))
        assertNull(LiveErrands.idBody("errand_answer", "../etc"))
        assertNull(LiveErrands.idBody("errand_approve", "0a1b2c3d4e5f"))
        assertEquals("{\"do\":\"errand_stop\"}", LiveErrands.stopBody())
        assertEquals("{\"do\":\"errand_stop\",\"id\":\"0a1b2c3d4e5f\"}", LiveErrands.stopBody("0a1b2c3d4e5f"))
    }

    @Test
    fun `only this phone's finished, unshown errands are fetched`() {
        val status = JarvisJson.parseToJsonElement(
            """{"errands":{"items":[
              {"id":"0a1b2c3d4e5f","state":"done","device":"phone","heard":false},
              {"id":"1a1b2c3d4e5f","state":"done","device":"phone","heard":true},
              {"id":"2a1b2c3d4e5f","state":"done","device":"desktop","heard":false},
              {"id":"3a1b2c3d4e5f","state":"working","device":"phone","heard":false},
              {"id":"../etc","state":"done","device":"phone","heard":false}]}}""",
        ).jsonObject
        assertEquals(listOf("0a1b2c3d4e5f"), LiveErrands.toFetch(status, "phone"))
        assertEquals(emptyList<String>(), LiveErrands.toFetch(null, "phone"))
    }

    // ---------------------------------------------- slow Live answers ----

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content

    @Test
    fun `slow answers - the seconds, choices and default are the PC's`() {
        val slow = table["slow"]!!.jsonObject
        assertEquals(slow["seconds"]!!.jsonPrimitive.content.toInt(), LiveErrands.SLOW_SECONDS)
        assertEquals(slow["choices"]!!.jsonArray.map { it.jsonPrimitive.content }, LiveErrands.SLOW_CHOICES)
        assertEquals(slow.s("default"), LiveErrands.SLOW_DEFAULT)
    }

    @Test
    fun `slow answers - when the phone asks or moves, every case`() {
        for (c in table["slow"]!!.jsonObject["step"]!!.jsonArray.map { it.jsonObject }) {
            val got = LiveErrands.slowStep(
                c.str("choice"),
                c["waited_s"]!!.jsonPrimitive.content.toDouble(),
                wordsCame = c.b("words_came"),
                offered = c.b("offered"),
                cardShown = c.b("card_shown"),
                working = c["working"]!!.jsonPrimitive.content.toInt(),
            )
            assertEquals("$c", c.s("want"), got)
        }
    }

    @Test
    fun `no trained voice - a slow answer is never offered or moved`() {
        for (choice in listOf("ask", "hand_off")) {
            assertEquals("none", LiveErrands.slowStep(choice, 999.0, unverified = true))
            assertTrue(LiveErrands.slowStep(choice, 999.0) != "none")
        }
    }

    @Test
    fun `slow answers - the owner's answer to the question, every case`() {
        for (c in table["slow"]!!.jsonObject["reply"]!!.jsonArray.map { it.jsonObject }) {
            assertEquals("${c["text"]}", c.str("want"), LiveErrands.slowReply(c.s("text")))
        }
    }

    @Test
    fun `slow answers - the choice is read from Live's status`() {
        val st = JarvisJson.parseToJsonElement("{\"errands\":{\"slow\":\"hand_off\",\"slow_s\":12}}") as JsonObject
        assertEquals(LiveErrands.Slow("hand_off", 12), LiveErrands.slowOf(st))
        val junk = JarvisJson.parseToJsonElement("{\"errands\":{\"slow\":\"junk\"}}") as JsonObject
        assertEquals(LiveErrands.Slow("ask", 10), LiveErrands.slowOf(junk))
        assertEquals(LiveErrands.Slow("ask", 10), LiveErrands.slowOf(null))
    }
}
