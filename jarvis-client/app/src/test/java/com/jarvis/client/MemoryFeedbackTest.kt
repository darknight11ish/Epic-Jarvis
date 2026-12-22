package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.MemoryFeedback
import com.jarvis.client.net.MemoryShared
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "Use memory only when it helps" on the phone (the owner's choice,
 * 2026-12-06; [MemoryFeedback]). The answers are the ones
 * `backend/rebuilt/jarvis_memory.py` `handle_feedback` sends
 * (backend/test_memory_feedback.py runs them).
 */
class MemoryFeedbackTest {

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject

    private fun reply(code: Int, json: String? = null) =
        MemoryShared.Reply(code, json?.let { obj(it) })

    @Test
    fun theRouteIsTheOneTheDesktopCalls() {
        assertEquals("/api/memory/feedback", MemoryFeedback.PATH)
        val rs = repoFile("jarvis-desktop/src-tauri/src/brain/feedback.rs").readText()
        assertTrue(rs.contains("/api/memory/feedback"))
    }

    @Test
    fun theWordsAreBothAppsWordForWord() {
        assertEquals("Wrong", MemoryFeedback.WRONG_LABEL)
        assertEquals("Not relevant here", MemoryFeedback.NOT_RELEVANT_LABEL)
        assertEquals("Don't bring this up", MemoryFeedback.QUIET_LABEL)
        val js = repoFile("jarvis-desktop/src/memory-used.js").readText()
        for (words in listOf(
            MemoryFeedback.WRONG_LABEL, MemoryFeedback.NOT_RELEVANT_LABEL, MemoryFeedback.QUIET_LABEL,
            MemoryFeedback.WRONG_DONE, MemoryFeedback.NOT_RELEVANT_DONE, MemoryFeedback.QUIET_DONE,
            "\"${MemoryFeedback.UNDO_LABEL}\"", MemoryFeedback.UNDO_DONE, "Updated. Was: ",
        )) {
            assertTrue("the desktop does not say: $words", js.contains(words))
        }
    }

    @Test
    fun oneFactOneKindAndNothingExtra() {
        assertEquals("{\"id\":7,\"kind\":\"wrong\"}", MemoryFeedback.body(7, MemoryFeedback.WRONG, "ignored"))
        assertEquals(
            "{\"id\":7,\"kind\":\"not_relevant\",\"question\":\"what time is my train?\"}",
            MemoryFeedback.body(7, MemoryFeedback.NOT_RELEVANT, "  what time is my train? "),
        )
        assertEquals("{\"id\":7,\"kind\":\"quiet\",\"on\":true}", MemoryFeedback.body(7, MemoryFeedback.QUIET, null))
        assertEquals("{\"id\":7,\"kind\":\"quiet\",\"on\":false}",
            MemoryFeedback.body(7, MemoryFeedback.QUIET, null, on = false))
    }

    @Test
    fun aCorrectionMadeAtOnceSaysWhatItWasAndUndoSendsOneId() {
        assertEquals("{\"id\":7,\"kind\":\"undo_correction\"}",
            MemoryFeedback.body(7, MemoryFeedback.UNDO_CORRECTION, "ignored"))
        assertTrue(MemoryFeedback.isKind(MemoryFeedback.UNDO_CORRECTION))
        assertEquals(true to MemoryFeedback.UNDO_DONE,
            MemoryFeedback.said(reply(200, "{\"ok\":true}"), MemoryFeedback.UNDO_CORRECTION))
        val was = "{\"id\":3,\"text\":\"Owner lives in York\",\"undo\":true}"
        val row = "{\"id\":7,\"text\":\"Owner lives in Leeds\",\"current\":true,\"replaced\":$was}"
        val body = obj("{\"facts\":[$row,{\"id\":8,\"text\":\"Owner likes jazz\",\"current\":true}]}")
        val used = com.jarvis.client.net.MemoryUsed.parse(body)!!.facts
        assertEquals("Updated. Was: Owner lives in York", MemoryFeedback.replacedLine(used[0].replaced!!))
        assertTrue(used[0].replaced!!.undo)
        assertNull(used[1].replaced)
        val listed = com.jarvis.client.net.AutoLearn.page(body).facts
        assertEquals(used[0].replaced, listed[0].replaced)
        assertNull(MemoryFeedback.replaced(obj("{\"id\":3,\"text\":\"\"}")))
    }

    @Test
    fun aTapThatCannotBeSentIsNotSent() {
        assertNull(MemoryFeedback.body(7, MemoryFeedback.NOT_RELEVANT, null))
        assertNull(MemoryFeedback.body(7, MemoryFeedback.NOT_RELEVANT, "   "))
        assertNull(MemoryFeedback.body(7, "erase", "x"))
        assertFalse(MemoryFeedback.isKind("erase"))
        assertTrue(MemoryFeedback.isKind(MemoryFeedback.QUIET))
    }

    @Test
    fun aQuestionWithQuotesIsEscaped() {
        val body = MemoryFeedback.body(1, MemoryFeedback.NOT_RELEVANT, "what's \"the\" time?")!!
        assertEquals("what's \"the\" time?", obj(body)["question"]?.let { (it as kotlinx.serialization.json.JsonPrimitive).content })
    }

    @Test
    fun theAnswersAreReadHonestly() {
        val ok = reply(200, "{\"ok\":true,\"id\":3,\"kind\":\"quiet\",\"changed\":true}")
        assertEquals(true to MemoryFeedback.QUIET_DONE, MemoryFeedback.said(ok, MemoryFeedback.QUIET))
        assertEquals(true to MemoryFeedback.WRONG_DONE, MemoryFeedback.said(ok, MemoryFeedback.WRONG))
        assertEquals(true to MemoryFeedback.NOT_RELEVANT_DONE, MemoryFeedback.said(ok, MemoryFeedback.NOT_RELEVANT))
        val gone = reply(404, "{\"ok\":false,\"reason\":\"no_such_fact\"}")
        assertEquals(true to MemoryFeedback.ALREADY_GONE, MemoryFeedback.said(gone, MemoryFeedback.WRONG))
        // A 404 with no reason, or a 501, is a PC that cannot take the tap at all: never "done".
        assertEquals(false to MemoryFeedback.TOO_OLD, MemoryFeedback.said(reply(404), MemoryFeedback.WRONG))
        assertEquals(false to MemoryFeedback.TOO_OLD, MemoryFeedback.said(reply(501, "{}"), MemoryFeedback.WRONG))
        val stale = reply(409, "{\"ok\":false,\"reason\":\"not_current\",\"error\":\"That fact is no longer in use\"}")
        assertEquals(false to "That fact is no longer in use", MemoryFeedback.said(stale, MemoryFeedback.WRONG))
        assertEquals(false to MemoryFeedback.NOT_RUNNING, MemoryFeedback.said(reply(503), MemoryFeedback.WRONG))
        val refused = reply(200, "{\"ok\":false,\"error\":\"nope\"}")
        assertEquals(false to "Not changed. Nope.", MemoryFeedback.said(refused, MemoryFeedback.WRONG))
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
