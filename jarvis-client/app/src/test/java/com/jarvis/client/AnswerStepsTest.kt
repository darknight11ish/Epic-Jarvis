package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.AnswerSteps
import com.jarvis.client.net.AppSettingRoute
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Steps under answers (2026-12-19): off by default, tool rows by name, the desktop's words. */
class AnswerStepsTest {

    private fun ev(s: String): JsonElement = Json.parseToJsonElement(s)

    private fun fold(vararg events: String): List<AnswerSteps.Row> =
        events.fold(emptyList()) { rows, e -> AnswerSteps.add(rows, ev(e)) }

    @Test
    fun offByDefaultAndReachableByChat() {
        assertFalse(Look().answerSteps)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("answer_steps"))
    }

    @Test
    fun aPlainAnswerHasNoRows() {
        assertTrue(fold("""{"phase":"model","round":1}""", """{"phase":"answer"}""").isEmpty())
    }

    @Test
    fun toolsInOrderAndTheEndTicksTheRest() {
        val rows = fold(
            """{"phase":"model","round":1}""",
            """{"phase":"tool_started","tool":"web_search"}""",
            """{"phase":"tool_finished","tool":"web_search","ok":true}""",
            """{"phase":"tool_refused","tool":"shell"}""",
            """{"phase":"tool_started","tool":"read_file"}""",
            """{"phase":"tool_finished","tool":"read_file","ok":false}""",
            """{"phase":"tool_started","tool":"calendar"}""",
        )
        assertEquals(
            listOf("✓ Used web_search", "✗ shell not allowed", "✗ read_file failed", "✱ Using calendar"),
            AnswerSteps.lines(rows),
        )
        assertEquals("✓ Used calendar", AnswerSteps.lines(AnswerSteps.finish(rows))[3])
    }

    @Test
    fun onlyTheNameIsKept() {
        val rows = fold("""{"phase":"tool_started","tool":"web_search","args":"secret"}""")
        assertFalse(rows.toString().contains("secret"))
    }

    @Test
    fun capped() {
        val rows = (0 until 12).fold(emptyList<AnswerSteps.Row>()) { r, i ->
            AnswerSteps.add(r, ev("""{"phase":"tool_finished","tool":"t$i","ok":true}"""))
        }
        val lines = AnswerSteps.lines(rows)
        assertEquals(AnswerSteps.MOST, lines.size)
        assertEquals("and 5 more", lines.last())
    }

    @Test
    fun theDesktopSaysTheSameWords() {
        val js = File("../../jarvis-desktop/src/answer-steps.js").takeIf { it.exists() }?.readText()
            ?: File("../jarvis-desktop/src/answer-steps.js").readText()
        assertTrue(js.contains("export const STEPS_MOST = ${AnswerSteps.MOST};"))
        for (frag in listOf("Using \${row.tool}", "Used \${row.tool}", "\${row.tool} failed", "\${row.tool} not allowed", "What Atlas did")) {
            assertTrue(frag, js.contains(frag))
        }
        assertTrue(AnswerSteps.line(AnswerSteps.Row("x", AnswerSteps.State.NOW)).startsWith("✱ Using"))
    }
}
