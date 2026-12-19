package com.jarvis.client

import com.jarvis.client.net.BenchChoices
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The benchmark choices box, held to contract/bench-choices.json - the one
 * table the desktop's box (bench-choices.js) and the PC's chat door
 * (backend/test_bench_chat.py) read too. So the phone writes the very
 * sentences the PC is tested to understand.
 */
class BenchChoicesTest {

    private val doc: JsonObject = run {
        val file = listOf(
            java.io.File("../../contract/bench-choices.json"),
            java.io.File("../contract/bench-choices.json"),
            java.io.File("contract/bench-choices.json"),
        ).firstOrNull { it.isFile }
        requireNotNull(file) { "contract/bench-choices.json was not found from ${java.io.File(".").absolutePath}" }
        JarvisJson.parseToJsonElement(file.readText()) as JsonObject
    }

    private fun ints(key: String): List<Int> = doc[key]!!.jsonArray.map { it.jsonPrimitive.int }

    @Test
    fun `the lists are the contract's lists`() {
        val suites = doc["suites"]!!.jsonArray.map { it.jsonObject }
        assertEquals(suites.map { it["id"]!!.jsonPrimitive.content }, BenchChoices.SUITES.map { it.id })
        assertEquals(suites.map { it["label"]!!.jsonPrimitive.content }, BenchChoices.SUITES.map { it.label })
        assertEquals(suites.map { it["word"]!!.jsonPrimitive.content }, BenchChoices.SUITES.map { it.word })
        assertEquals(ints("num_ctx"), BenchChoices.NUM_CTX)
        assertEquals(ints("prefill_tokens"), BenchChoices.PREFILL_TOKENS)
        assertEquals(ints("num_predict"), BenchChoices.NUM_PREDICT)
        assertEquals(ints("repeats"), BenchChoices.REPEATS)
    }

    @Test
    fun `the defaults are today's defaults`() {
        val d = doc["defaults"]!!.jsonObject
        val def = BenchChoices.DEFAULTS
        assertEquals(d["suites"]!!.jsonArray.map { it.jsonPrimitive.content }.toSet(), def.suites)
        assertEquals(d["num_ctx"]!!.jsonPrimitive.int, def.numCtx)
        assertEquals(d["prefill_tokens"]!!.jsonPrimitive.int, def.prefillTokens)
        assertEquals(d["num_predict"]!!.jsonPrimitive.int, def.numPredict)
        assertEquals(d["repeats"]!!.jsonPrimitive.int, def.repeats)
        assertEquals("run the benchmark suites", BenchChoices.sentence(def))
    }

    @Test
    fun `every pinned case writes the same sentence as the desktop`() {
        val cases = doc["cases"]!!.jsonArray.map { it.jsonObject }
        assertTrue("the contract has cases", cases.size >= 5)
        for (case in cases) {
            val o = case["choices"]!!.jsonObject
            val def = BenchChoices.DEFAULTS
            val c = BenchChoices.Choices(
                suites = o["suites"]?.jsonArray?.map { it.jsonPrimitive.content }?.toSet() ?: def.suites,
                numCtx = o["num_ctx"]?.jsonPrimitive?.int ?: def.numCtx,
                prefillTokens = o["prefill_tokens"]?.jsonPrimitive?.int ?: def.prefillTokens,
                numPredict = o["num_predict"]?.jsonPrimitive?.int ?: def.numPredict,
                repeats = o["repeats"]?.jsonPrimitive?.int ?: def.repeats,
            )
            assertEquals(case["sentence"]!!.jsonPrimitive.content, BenchChoices.sentence(c))
            // The PC reads every sentence but the plain default as choices.
            if (case["parsed"] is JsonNull) assertEquals(def, c)
        }
    }

    @Test
    fun `speed dials are said only with speed, and nothing picked says so`() {
        val c = BenchChoices.Choices(suites = setOf("coding"), repeats = 5, prefillTokens = 32768)
        assertEquals("run the coding suite", BenchChoices.sentence(c))
        val none = BenchChoices.Choices(suites = emptySet())
        assertEquals("", BenchChoices.sentence(none))
        assertEquals(BenchChoices.NONE_PICKED, BenchChoices.saidLine(none))
        assertEquals(
            "Atlas will be asked: \"run the speed suite at 48k with 5 repeats\"",
            BenchChoices.saidLine(BenchChoices.Choices(suites = setOf("speed"), numCtx = 49152, repeats = 5)),
        )
    }

    @Test
    fun `a value off the lists falls back, and the size buttons step round`() {
        val odd = BenchChoices.Choices(suites = setOf("speed"), numCtx = 40000, repeats = 42)
        assertEquals("run the speed suite", BenchChoices.sentence(odd))
        assertEquals(8192, BenchChoices.next(BenchChoices.NUM_CTX, 0))
        assertEquals(0, BenchChoices.next(BenchChoices.NUM_CTX, 65536))
        assertEquals(1, BenchChoices.next(BenchChoices.REPEATS, 9))
        assertEquals("Usual for the lane", BenchChoices.sizeLabel(0))
        assertEquals("49,152 tokens", BenchChoices.sizeLabel(49152))
        assertEquals("48k", BenchChoices.sizeWords(49152))
        assertEquals("512-token", BenchChoices.sizeWords(512))
    }
}
