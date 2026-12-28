package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The pure half of "Write like me": the phone's parser and its wording.
 * Runs on a plain JVM (`./gradlew :app:testDebugUnitTest --tests '*VoiceprintTest*'`).
 *
 * JUnit4 is the app's test dependency (`junit:junit:4.13.2` in app/build.gradle.kts),
 * and the other JVM tests in this folder import `org.junit.Test` / `org.junit.Assert.*`
 * the same way. `parse()` returns a nullable View on purpose (an older PC has no
 * page), so each test that needs the value binds it with `requireNotNull` once.
 */
class WriteLikeMeTest {
    private fun parse(json: String): WriteLikeMe.View? =
        WriteLikeMe.parse(Json.parseToJsonElement(json) as JsonObject)

    // Every fixture is the shape `jarvis_voiceprint.handle_get()` really
    // answers (measured 2026-10-20): samples/count at the top level, the
    // switch and its flags inside "status". A flat fixture would let a switch
    // that always renders OFF pass.
    @Test
    fun a_page_is_rendered_from_the_pc_answer() {
        val view = requireNotNull(parse(
            """{"ok":true,"count":2,
                "status":{"available":true,"enabled":true,"scrubber":true,"samples":2},
                "samples":[{"id":"vp1","text":"Hello [name]","kind":"sample"},
                           {"id":"vp2","text":"Second","kind":"edit"}]}"""
        ))
        assertTrue("the switch reads the PC's own status block", view.enabled)
        assertEquals(2, view.samples.size)
        assertEquals("vp1", view.samples[0].id)
        assertEquals("Hello [name]", view.samples[0].text)
    }

    @Test
    fun the_meter_is_read_and_an_older_pc_draws_none() {
        val view = requireNotNull(parse(
            """{"status":{"available":true},"samples":[],
                "progress":{"next":"Next: 2 more of work emails.","kinds":[
                  {"slug":"work_email","label":"Work emails","samples":1,
                   "line":"2 more and it gets its own style.","fill":0.17},
                  {"nope":true}]}}"""
        ))
        assertEquals(1, view.progress.size)
        assertEquals("Work emails", view.progress[0].label)
        assertEquals(1, view.progress[0].samples)
        assertEquals("Next: 2 more of work emails.", view.next)
        val locked = requireNotNull(parse(
            """{"status":{"available":true},"samples":[],"lock":"Saved samples are scrambled."}"""
        ))
        assertEquals("Saved samples are scrambled.", locked.lock)
        val old = requireNotNull(parse("""{"status":{"available":true},"samples":[]}"""))
        assertTrue(old.progress.isEmpty())
    }

    @Test
    fun an_older_pc_is_null_not_an_empty_page() {
        assertNull(parse("""{"status":{"available":false}}"""))
    }

    @Test
    fun a_malformed_row_is_dropped() {
        val view = requireNotNull(parse(
            """{"status":{"available":true},
                "samples":[{"nope":1},{"id":"vp1","text":"x"}]}"""
        ))
        assertEquals(1, view.samples.size)
    }

    @Test
    fun the_switch_defaults_off() {
        val view = requireNotNull(parse("""{"status":{"available":true},"samples":[]}"""))
        assertEquals(false, view.enabled)
        assertEquals(WriteLikeMe.EMPTY, view.message)
    }

    @Test
    fun sample_guard_refuses_empty_and_over_long() {
        assertNotNull(WriteLikeMe.sampleProblem("  "))
        assertNotNull(WriteLikeMe.sampleProblem("x".repeat(WriteLikeMe.MAX_TEXT + 1)))
        assertNull(WriteLikeMe.sampleProblem("A normal message."))
    }

    @Test
    fun forget_asks_first_and_quotes_the_sample() {
        val ask = WriteLikeMe.forgetAsk(WriteLikeMe.Sample("vp1", "Please send the invoice", "sample"))
        assertTrue(ask.startsWith("Forget this sample?"))
        assertTrue(ask.contains("Please send the invoice"))
        assertTrue(ask.contains("cannot be undone"))
    }

    @Test
    fun one_switch_tap_is_one_boolean_body() {
        assertEquals(WriteLikeMe.enabledBody(true), Json.parseToJsonElement("""{"enabled":true}"""))
        assertEquals(WriteLikeMe.enabledBody(false), Json.parseToJsonElement("""{"enabled":false}"""))
    }

    @Test
    fun keep_and_forget_send_only_what_the_tap_means() {
        assertEquals(Json.parseToJsonElement("""{"text":"A message"}"""),
            Json.parseToJsonElement(WriteLikeMe.addBody("A message")))
        assertEquals(Json.parseToJsonElement("""{"id":"vp1","confirm":true}"""),
            Json.parseToJsonElement(WriteLikeMe.forgetBody("vp1")))
    }

    @Test
    fun an_older_pc_is_missing_not_a_broken_page() {
        assertTrue(WriteLikeMe.missing(ApiError.NotFound))
        assertTrue(WriteLikeMe.missing(ApiError.NotAvailable))
        assertTrue(WriteLikeMe.missing(ApiError.Server(501, "not implemented")))
        assertTrue(!WriteLikeMe.missing(ApiError.BadToken))
    }

    @Test
    fun a_tap_says_the_pc_words_when_it_sent_some() {
        val said = Json.parseToJsonElement("""{"ok":true,"message":"Kept."}""") as JsonObject
        assertEquals("Kept.", WriteLikeMe.addedLine(ApiResult.Ok(said)))
        val plain = Json.parseToJsonElement("""{"ok":true}""") as JsonObject
        assertEquals(WriteLikeMe.ON_SAID, WriteLikeMe.enabledLine(ApiResult.Ok(plain), true))
        assertEquals(WriteLikeMe.FORGET_SAID, WriteLikeMe.forgottenLine(ApiResult.Ok(plain)))
        // A refusal's own sentence is shown as the PC wrote it.
        val refused = Json.parseToJsonElement(
            """{"ok":false,"error":"empty","message":"write something first"}"""
        ) as JsonObject
        assertEquals("write something first", WriteLikeMe.addedLine(ApiResult.Ok(refused)))
        // An older PC, and a real failure, in words rather than a number.
        assertEquals(WriteLikeMe.MISSING, WriteLikeMe.addedLine(ApiResult.Failed(ApiError.NotFound)))
        assertTrue(WriteLikeMe.addedLine(ApiResult.Failed(ApiError.BadToken)).isNotBlank())
    }

    // ---------------------------------------------- guided training ----

    private fun obj(json: String): JsonObject = Json.parseToJsonElement(json) as JsonObject

    // The shape `jarvis_voiceprint.training_plan()` answers (2026-12-10).
    private val plan = """{"ok":true,"type":"casual_text","label":"Text messages and chat",
        "samples_of_type":4,"enough":true,"min_samples":3,
        "prompts":[{"index":0,"prompt":"A note to yourself."},{"nope":1}],
        "tasks":[{"index":0,"task":"Text a friend you are late."},{"index":1,"task":"Text a thanks."}],
        "types":[{"slug":"general","label":"Anything else","builtin":true,"samples":0},
                 {"slug":"casual_text","label":"Text messages and chat","builtin":true,"samples":4},
                 {"slug":"x_poetry","label":"Poetry","builtin":false,"samples":1}, 7],
        "summary":{"rounds":2,"voice_picked":2,"line":"You picked Atlas's voice draft 2 of 2 times so far."}}"""

    @Test
    fun a_plan_keeps_only_what_it_can_draw() {
        val p = WriteLikeMe.parsePlan(obj(plan))
        assertEquals("casual_text", p.type)
        assertEquals(1, p.prompts.size)
        assertEquals(2, p.tasks.size)
        assertEquals(3, p.kinds.size)
        assertTrue(p.enough)
        assertTrue("a kind the owner added is not built in", !p.kinds[2].builtin)
        assertEquals(0, WriteLikeMe.parsePlan(JsonObject(emptyMap())).kinds.size)
    }

    @Test
    fun a_kind_reads_with_its_count() {
        assertEquals("Poetry (3)", WriteLikeMe.kindText(WriteLikeMe.Kind("x_poetry", "Poetry", false, 3)))
        assertEquals("Poetry", WriteLikeMe.kindText(WriteLikeMe.Kind("x_poetry", "Poetry", false, 0)))
    }

    @Test
    fun the_reveal_and_result_words_match_the_desktop() {
        assertEquals("Good. B was written in your voice.",
            WriteLikeMe.revealLine(obj("""{"voice_is":"b","picked_voice":true}""")))
        assertEquals("A was written in your voice, the other was plain.",
            WriteLikeMe.revealLine(obj("""{"voice_is":"a","picked_voice":false}""")))
        val lines = WriteLikeMe.summaryLines(obj("""{"line":"Early on you picked it 1 of 5 times.",
            "edits":{"count":8,"first_avg_change_pct":61.2,"latest_avg_change_pct":22.4},
            "avg_voice_score":0.8,"avg_plain_score":0.4}"""))
        assertEquals("Early on you picked it 1 of 5 times.", lines[0])
        assertTrue(lines[1].contains("61%") && lines[1].contains("22%"))
        assertTrue(lines[2].contains("1 is a perfect match"))
        assertEquals(0, WriteLikeMe.summaryLines(JsonObject(emptyMap())).size)
    }

    @Test
    fun a_score_is_plain_and_never_invented() {
        assertTrue(WriteLikeMe.scoreLines(obj("""{"score":null,"note":"no voiceprint yet"}"""))[0]
            .contains("no voiceprint"))
        assertTrue(WriteLikeMe.scoreLines(obj("""{"score":0.6,"off":[]}"""))[0].contains("0.60"))
        assertTrue(WriteLikeMe.scoreLines(
            obj("""{"score":0.4,"off":[{"measure":"commas_per_100_words"}]}"""))[1]
            .contains("commas per 100 words"))
        assertTrue(WriteLikeMe.scoreLines(obj("""{"score":0,"leaked_placeholder":true}"""))[1]
            .contains("[name]"))
    }

    @Test
    fun the_style_model_adds_a_line_only_when_it_has_a_number() {
        assertEquals(0, WriteLikeMe.summaryLines(obj("""{"avg_voice_similarity":null}""")).size)
        val lines = WriteLikeMe.summaryLines(obj("""{"avg_voice_similarity":0.9,"avg_plain_similarity":0.6}"""))
        assertTrue(lines.single().contains("Style model") && lines.single().contains("0.90"))
        assertTrue(WriteLikeMe.scoreLines(obj("""{"score":0.6,"off":[],"style_similarity":0.83}"""))[2]
            .contains("0.83"))
        assertEquals(2, WriteLikeMe.scoreLines(obj("""{"score":0.6,"off":[],"style_similarity":null}""")).size)
    }

    @Test
    fun the_noticed_lines_come_from_the_kind_or_the_whole_voiceprint() {
        val body = obj("""{"lines":["whole"],"profiles":[{"slug":"casual_text","lines":["short"]}]}""")
        assertEquals(listOf("short"), WriteLikeMe.noticedLines(body, "casual_text"))
        assertEquals(listOf("whole"), WriteLikeMe.noticedLines(body, "cover_letter"))
        assertEquals(emptyList<String>(), WriteLikeMe.noticedLines(JsonObject(emptyMap()), "x"))
    }

    @Test
    fun each_change_sends_exactly_its_own_fields() {
        assertEquals("""{"type":"casual_text","task":1}""", WriteLikeMe.draftBody("casual_text", 1))
        assertEquals("""{"trial":"tr1","pick":"a"}""", WriteLikeMe.pickBody("tr1", "a"))
        assertEquals("""{"label":"Poetry"}""", WriteLikeMe.addTypeBody("Poetry"))
        assertEquals("""{"slug":"x_poetry","confirm":true}""", WriteLikeMe.removeTypeBody("x_poetry"))
        assertEquals("""{"text":"hi","type":"work_email"}""", WriteLikeMe.scoreBody("hi", "work_email"))
        assertEquals("""{"before":"a","after":"b","register":"casual_text"}""",
            WriteLikeMe.editBody("a", "b", "casual_text"))
        assertEquals("""{"text":"t","prompt":"p","register":"cover_letter"}""",
            WriteLikeMe.addBody("t", "p", "cover_letter"))
        assertEquals("/api/voiceprint/training", WriteLikeMe.trainingPath(""))
        assertEquals("/api/voiceprint/training?type=cover_letter", WriteLikeMe.trainingPath("cover_letter"))
    }

    @Test
    fun a_refusal_reaches_the_screen_as_the_pcs_own_sentence() {
        val no = WriteLikeMe.outcome(ApiResult.Ok(obj(
            """{"ok":false,"error":"not_this_pc","message":"Adding or forgetting your own writing samples is for this PC only, so nothing was changed."}""")))
        assertNull(no.body)
        assertTrue(no.words.orEmpty().contains("this PC only"))
        val yes = WriteLikeMe.outcome(ApiResult.Ok(obj("""{"ok":true,"trial":"tr1"}""")))
        assertNotNull(yes.body)
        assertNull(yes.words)
    }
}
