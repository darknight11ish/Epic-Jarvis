package com.jarvis.client

import com.jarvis.client.data.UiPrefTable
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PlanSteps
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.int
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The plan preview's step splitter (2026-12-12) against the SAME cases file the
 * desktop's splitter is held to (`contract/plan-steps-cases.json`,
 * `jarvis-desktop/tests/plan-steps.mjs`), so the two apps cut one message into
 * the same steps.
 */
class PlanStepsTest {
    private val cases: JsonObject =
        JarvisJson.parseToJsonElement(repoFile("contract/plan-steps-cases.json").readText()) as JsonObject

    @Test
    fun `every shared case splits the same way on the phone`() {
        val list = cases["cases"] as JsonArray
        assertTrue("the cases file has cases", list.size >= 10)
        for (c in list) {
            val o = c as JsonObject
            val text = (o["text"] as JsonPrimitive).content
            val want = o["steps"]
            val got = PlanSteps.steps(text)
            if (want == null || want is JsonNull) {
                assertNull("\"$text\" is not a plan", got)
            } else {
                assertEquals("\"$text\"", (want as JsonArray).map { (it as JsonPrimitive).content }, got)
            }
        }
    }

    @Test
    fun `the run wording and the limits are the cases file's`() {
        assertEquals((cases["run_intro"] as JsonPrimitive).content, PlanSteps.RUN_INTRO)
        assertEquals((cases["max_steps"] as JsonPrimitive).int, PlanSteps.MAX_STEPS)
        assertEquals((cases["max_chars"] as JsonPrimitive).int, PlanSteps.MAX_CHARS)
    }

    @Test
    fun `Run sends one numbered message, and an emptied step is left out`() {
        assertEquals(
            PlanSteps.RUN_INTRO + "\n1. Check the weather\n2. Email Sam",
            PlanSteps.runText(listOf("Check the weather", "  ", "Email Sam")),
        )
    }

    @Test
    fun `the switches and their route field`() {
        assertEquals(listOf("answer_buttons", "plan_preview", "reference_chips"), UiPrefTable.ROWS.map { it.key })
        assertTrue(UiPrefTable.defaults().values.all { it })
        assertEquals(
            "plan_preview" to false,
            UiPrefTable.fromRoute("""{"ui_pref":{"key":"plan_preview","on":false}}"""),
        )
        assertNull("an unknown key is ignored", UiPrefTable.fromRoute("""{"ui_pref":{"key":"x","on":true}}"""))
        assertNull("a string is not a yes", UiPrefTable.fromRoute("""{"ui_pref":{"key":"plan_preview","on":"true"}}"""))
        assertNull(UiPrefTable.fromRoute("not json"))
        assertNull(UiPrefTable.fromRoute(null))
        assertEquals("Plan preview is off on this phone.", UiPrefTable.notice("plan_preview", false))
    }

    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
