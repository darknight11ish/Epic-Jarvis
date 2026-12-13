package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VisualCards
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Visual cards (2026-12-08 decision, slice 3): the phone checks and lays out
 * a card exactly as the PC and the desktop do, case for case.
 *
 * `contract/visual-cards-cases.json` is written by tools/gen_visual_cases.py
 * from the PC's own checker - byte for byte the desktop's
 * tests/fixtures/visual-cards-cases.json. It holds cards the PC accepts (with
 * the worked answers for row layout, step lines, chart scale and value words)
 * and cards it refuses (a web address, an unknown type, too many points, an
 * arrow to nowhere...).
 */
class VisualCardsTest {

    private val root: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/visual-cards-cases.json")) {
            "contract/visual-cards-cases.json is missing - run tools/gen_visual_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }
    private val accepted = root["accepted"]!!.jsonArray.map { it.jsonObject }
    private val refused = root["refused"]!!.jsonArray.map { it.jsonObject }

    private fun name(case: JsonObject) = case["name"]!!.jsonPrimitive.content

    private fun strings(e: JsonElement): List<String> = e.jsonArray.map { it.jsonPrimitive.content }

    @Test
    fun theWordsAreTheDesktopsWords() {
        val words = root["words"]!!.jsonObject.mapValues { it.value.jsonPrimitive.content }
        assertEquals(words, VisualCards.WORDS)
    }

    @Test
    fun theMenuIsThePcsMenu() {
        val menu = root["menu"]!!.jsonObject
        assertEquals(strings(menu["types"]!!), VisualCards.TYPES)
        assertEquals(strings(menu["chart_kinds"]!!), VisualCards.CHART_KINDS)
        assertEquals(strings(menu["shapes"]!!), VisualCards.SHAPES)
        assertEquals(menu["top_keys"]!!.jsonObject.mapValues { strings(it.value) }, VisualCards.TOP_KEYS)
        assertEquals(menu["required"]!!.jsonObject.mapValues { strings(it.value) }, VisualCards.REQUIRED)
        assertEquals(menu["limits"]!!.jsonObject.mapValues { it.value.jsonPrimitive.double }, VisualCards.LIMITS)
    }

    @Test
    fun everyCardThePcAcceptsIsDrawn() {
        for (case in accepted) {
            val v = VisualCards.check(case["checked"])
            assertNotNull(name(case), v)
            assertEquals(name(case), case["describe"]!!.jsonPrimitive.content, VisualCards.describe(v!!))
        }
    }

    @Test
    fun everyCardThePcRefusesIsLeftOut() {
        for (case in refused) {
            assertNull("${name(case)} (${case["why"]!!.jsonPrimitive.content})", VisualCards.check(case["input"]))
        }
    }

    @Test
    fun theAppFixesNothingItIsSent() {
        // The PC's input before cleaning: the app either draws exactly what the PC would send,
        // or refuses it. It never cleans text itself.
        for (case in accepted) {
            val raw = VisualCards.check(case["input"]) ?: continue
            assertEquals(name(case), VisualCards.check(case["checked"]), raw)
        }
        val messy = accepted.single { name(it) == "text the checker cleans and cuts" }
        assertNull(VisualCards.check(messy["input"]))
        fun flash(front: String) = buildJsonObject {
            put("type", "flashcards")
            put("title", "T")
            put("cards", JsonArray(listOf(buildJsonObject { put("front", front); put("back", "b") })))
        }
        assertNotNull(VisualCards.check(flash("plain words")))
        for (bad in listOf("a\tb", "a  b", " a", "a <b>", "a​b", "see www.example", "x".repeat(121))) {
            assertNull(bad, VisualCards.check(flash(bad)))
        }
        // Sixty emoji are sixty characters, not a hundred and twenty.
        val emoji = "😀".repeat(120)
        assertNotNull(VisualCards.check(flash(emoji)))
        assertNull(VisualCards.check(JsonPrimitive("flashcards")))
        assertNull(VisualCards.check(null))
    }

    @Test
    fun flowchartRowsAndStepsMatchTheWorkedAnswers() {
        for (case in accepted.filter { "flow" in it }) {
            val v = VisualCards.check(case["checked"]) as VisualCards.Flowchart
            val flow = case["flow"]!!.jsonObject
            val got = VisualCards.flowRows(v)
            assertEquals(name(case), flow["rows"]!!.jsonArray.map { strings(it) }, got.rows)
            assertEquals(name(case), strings(flow["order"]!!), got.order)
            for ((id, line) in case["step_lines"]!!.jsonObject) {
                assertEquals(name(case), line.jsonPrimitive.content, VisualCards.stepLine(v, id))
            }
        }
    }

    @Test
    fun chartScaleAndValueWordsMatchTheWorkedAnswers() {
        for (case in accepted.filter { "scale" in it }) {
            val v = VisualCards.check(case["checked"]) as VisualCards.Chart
            val scale = case["scale"]!!.jsonObject
            val got = VisualCards.chartScale(v)
            assertEquals(name(case), scale["lo"]!!.jsonPrimitive.double, got.lo, 0.0)
            assertEquals(name(case), scale["hi"]!!.jsonPrimitive.double, got.hi, 0.0)
            assertEquals(name(case), strings(case["value_words"]!!), v.points.map { VisualCards.valueWords(it.value, v.unit) })
        }
        for (row in root["value_words"]!!.jsonArray.map { it.jsonObject }) {
            val value = row["value"]!!.jsonPrimitive.double
            val unit = row["unit"]!!.jsonPrimitive.content
            assertEquals("$value $unit", row["words"]!!.jsonPrimitive.content, VisualCards.valueWords(value, unit))
        }
    }

    @Test
    fun quizLinesMatchTheWorkedAnswers() {
        val quizzes = accepted.filter { "quiz_lines" in it }
        assertTrue(quizzes.size >= 2)
        for (case in quizzes) {
            val v = VisualCards.check(case["checked"]) as VisualCards.Quiz
            val lines = case["quiz_lines"]!!.jsonArray.map { strings(it) }
            v.questions.forEachIndexed { i, q ->
                q.choices.indices.forEach { j -> assertEquals("${name(case)} $i/$j", lines[i][j], VisualCards.quizLine(q, j)) }
            }
        }
    }

    @Test
    fun aQuizAnswerIsAWholeNumberInsideTheChoices() {
        fun quiz(answer: JsonElement, explain: String? = null, choices: List<String> = listOf("a", "b")) = buildJsonObject {
            put("type", "quiz")
            put("title", "T")
            put("questions", JsonArray(listOf(buildJsonObject {
                put("question", "q")
                put("choices", JsonArray(choices.map { JsonPrimitive(it) }))
                put("answer", answer)
                if (explain != null) put("explain", explain)
            })))
        }
        val ok = VisualCards.check(quiz(JsonPrimitive(1))) as VisualCards.Quiz
        assertEquals(1, ok.questions[0].answer)
        assertEquals("", ok.questions[0].explain)
        assertNotNull(VisualCards.check(quiz(JsonPrimitive(0), explain = "because")))
        for (bad in listOf(JsonPrimitive(2), JsonPrimitive(-1), JsonPrimitive(0.5), JsonPrimitive(1.0),
            JsonPrimitive("0"), JsonPrimitive(true), JsonNull, JsonArray(emptyList()))) {
            assertNull(bad.toString(), VisualCards.check(quiz(bad)))
        }
        assertNull("an empty explanation", VisualCards.check(quiz(JsonPrimitive(0), explain = "")))
        assertNull("a choice twice", VisualCards.check(quiz(JsonPrimitive(0), choices = listOf("a", "A"))))
    }

    @Test
    fun aGuideStepIsSaidWithItsDetail() {
        assertEquals("Boil the water", VisualCards.stepWords(VisualCards.Step("Boil the water", "")))
        assertEquals("Add the tea. One bag.", VisualCards.stepWords(VisualCards.Step("Add the tea", "One bag.")))
        assertEquals("Ready? Pour it.", VisualCards.stepWords(VisualCards.Step("Ready?", "Pour it.")))
        val guide = accepted.single { name(it) == "step-by-step guide with details" }
        val v = VisualCards.check(guide["checked"]) as VisualCards.Steps
        assertEquals("One bag for each cup.", v.steps[1].detail)
        assertNull("an empty detail is not what the PC sends", VisualCards.check(guide["input"]))
    }

    @Test
    fun countsAreFilledIn() {
        assertEquals("Card 2 of 3", VisualCards.fill("card_of", 2, 3))
        assertEquals("Step 1 of 1", VisualCards.fill("step_of", 1, 1))
        assertEquals("Question 2 of 5", VisualCards.fill("question_of", 2, 5))
        assertEquals("You got 3 of 4 right.", VisualCards.fill("score", 3, 4))
        assertTrue(VisualCards.word("unreadable").isNotBlank())
    }
}
