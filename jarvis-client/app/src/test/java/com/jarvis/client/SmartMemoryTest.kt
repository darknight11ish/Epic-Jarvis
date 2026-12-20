package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.SmartMemory
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * Smart memory on the phone (2026-12-13; `net/SmartMemory.kt`,
 * `ui/screens/SmartMemoryPlate.kt`; backend `jarvis_smart_memory.py`).
 *
 * The payloads are the shape `jarvis_smart_memory.state()` writes. A change
 * sends ONE switch, and an answer the phone cannot read is never drawn as five
 * switches that are simply off.
 */
class SmartMemoryTest {

    private fun row(id: String, on: Boolean, title: String = id): JsonObject = buildJsonObject {
        put("id", id)
        put("title", title)
        put("detail", "d")
        put("on", on)
        put("default", on)
    }

    private fun state(vararg rows: JsonObject, tidyNote: String? = null): JsonObject =
        buildJsonObject {
            put("ok", true)
            put("switches", buildJsonArray { rows.forEach { add(it) } })
            put("tidy_on", tidyNote == null)
            if (tidyNote != null) put("tidy_note", tidyNote)
        }

    @Test
    fun the_route_and_the_event_are_the_agreed_ones() {
        assertEquals("/api/memory/smart", SmartMemory.PATH)
        assertEquals("smart_memory", SmartMemory.EVENT)
    }

    @Test
    fun the_pcs_switches_are_read_in_its_own_words() {
        val v = SmartMemory.parse(
            state(row("skip_questions", true, "Skip passing questions"), row("quiet_recall", false)),
        )!!
        assertEquals(2, v.switches.size)
        assertEquals("Skip passing questions", v.switches[0].title)
        assertEquals(true, v.switches[0].on)
        assertEquals(false, v.switches[1].on)
        assertNull(v.tidyNote)
        val off = SmartMemory.parse(state(row("worth_cards", true), tidyNote = "The tidy is off."))!!
        assertEquals("The tidy is off.", off.tidyNote)
    }

    @Test
    fun a_change_sends_one_switch_and_its_value_only() {
        val sent = Json.parseToJsonElement(SmartMemory.body("quiet_recall", true)).jsonObject
        assertEquals(setOf("switch", "on"), sent.keys)
        assertEquals("quiet_recall", sent["switch"].toString().trim('"'))
        assertEquals("true", sent["on"].toString())
    }

    @Test
    fun an_unreadable_answer_is_never_drawn_as_off() {
        assertNull(SmartMemory.parse(buildJsonObject { put("available", false) }))
        assertNull(SmartMemory.parse(state()))
        val stringOn = buildJsonObject {
            put("switches", buildJsonArray { add(buildJsonObject { put("id", "x"); put("on", "true") }) })
        }
        assertNull(SmartMemory.parse(stringOn))
    }

    @Test
    fun the_reply_line_is_the_pcs_sentence_or_the_missing_words() {
        val ok = ApiResult.Ok(buildJsonObject { put("said", "Quieter recall is on.") })
        assertEquals("Quieter recall is on.", SmartMemory.replyLine(ok))
        assertEquals(SmartMemory.MISSING, SmartMemory.replyLine(ApiResult.Failed(ApiError.NotFound)))
    }
}
